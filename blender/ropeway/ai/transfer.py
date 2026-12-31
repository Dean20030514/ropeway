# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The tools that move content between Daz Studio and Blender, run by listen.py on Blender's main thread with the
extension's own importer, exporter and motion module (one extension since root plan item 71; until then
it was an extension of its own, looked up by name):

- import_daz_package (spec/SERVER.md rule B13, plan item 5a) imports an exchange package with importer.py. It is
  called directly and one undo step is pushed after it (tools.push_undo). The operators it runs add no steps of their
  own: bpy.ops called from Python pushes none unless asked to. Wrapping the call in an operator of our own with the UNDO
  flag was tried and dropped (measured 2026-12-06, Blender 5.3): run from the listener's timer, such an operator around
  this importer, or the File > Import operator, crashed Blender in some sessions (after the extension had been disabled
  and enabled again, or after an earlier undo push), while the direct call and one push never did. rollback.py takes a
  failed import back, and no undo step is added unless something stayed.
- export_to_daz (rule B14, plan item 5b) writes a blender_to_daz package with exporter.py or clothing.py: plan_export or
  plan_clothing build the files without writing them, the files already in the content directory are refused unless
  `replace` (the user's decision, 2026-12-06), then write_export writes them. The .blend file does not change.
  Clothing's smoothing, face_groups and content_type go to plan_clothing only when given (clothing_options).
  Told to send nothing in particular, it sends what Send to Daz in the sidebar would (own_changes, root plan item 148).
  What it notes as being in Daz Studio, package_not_loaded takes back when the server says that Daz did not load it.
- apply_motion (rule B22, plan item 51) keys a .bvh or .fbx motion onto an imported figure with motion.py: load_motion,
  match_bones and mapping_of, the call's `bones` over the matches, then its apply_motion; the motion's armature and
  whatever else the file brought are removed afterwards, and a failure at any step puts back the keys of the figure and
  its Rigify rigs (Keys), their poses, the data-blocks and the scene settings (rollback.Snapshot).
"""

import json
import os
import time

import bpy

from . import ToolError, anim, edit, tools
from .. import clothing, exporter, link, motion, props, rollback, sculpts, sent
from ..dbb_format import calls, dson, schema
from ..language import some
from ..rigify_rig import channelbag
from ..rollback import Snapshot

invalid = tools.invalid

UNDO_NAME = "Ropeway import_daz_package"
EXPORT_UNDO = "Ropeway export_to_daz"
MAX_ROWS = 50
MAX_WARNINGS = 20
# export_to_daz
FIGURE_OPTIONS = ("shape_keys", "pose", "pose_name", "bake_detail", "map_size", "animation", "frame_start",
                  "frame_end")
CLOTHING_OPTIONS = ("projection", "save_clothing", "smoothing", "face_groups", "content_type")
CAMERA_OPTIONS = ("animation", "frame_start", "frame_end")  # what a package of cameras only takes (plan item 34)
PROP_OPTIONS = ("save_props",)
# what goes to plan_clothing only when given, so that its own defaults apply otherwise (exchange format 0.12)
CLOTHING_DEFAULTED = ("smoothing", "face_groups", "content_type")
SMOOTHING_TYPES = ("base_shape_matching", "generic")
FACE_GROUPS = ("figure", "blender")
# the importer's, each default true
IMPORT_OPTIONS = ("apply_daz_pose", "subdivision", "animation", "set_timeline", "set_camera", "set_world", "match_colors")
UPDATE_OPTIONS = ("update_figure", "update_materials")  # default false (root plan items 83, 100 and 102)

_exports = {}  # the manifest of each export since the file was opened -> what it changed of the marks: (before, noted)


def package_folder(path):
    """B13: an absolute path of a package's manifest.json, or of the folder that holds it."""
    path = tools.absolute(path, "manifest")
    if os.path.isdir(path):
        folder = path
    elif os.path.isfile(path):
        if os.path.basename(path).lower() != "manifest.json":
            raise invalid(f"{path!r} is not a manifest.json: give a package's manifest.json or its folder")
        folder = os.path.dirname(path)
    else:
        raise invalid(f"{path!r} does not exist")
    if not os.path.isfile(os.path.join(folder, "manifest.json")):
        raise invalid(f"there is no manifest.json in {folder!r}: it is not an exchange package")
    return folder


def read_manifest(folder):
    """Refuse what the importer would refuse, before anything changes: another format, the other direction, a format
    version this extension cannot read."""
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as e:  # the last: nested too deep
        raise invalid(f"the manifest.json in {folder!r} cannot be read: {e}") from None
    if not isinstance(manifest, dict) or manifest.get("format") != schema.FORMAT:
        raise invalid(f"the manifest.json in {folder!r} is not a Ropeway exchange package")
    direction = manifest.get("direction")
    if direction != "daz_to_blender":
        raise invalid(f"{folder!r} is a {direction!r} package: only daz_to_blender packages are imported into "
                      "Blender (Daz Studio's Load from Blender reads blender_to_daz ones)")
    version = manifest.get("format_version")
    if not schema.is_compatible(version):
        raise invalid(f"{folder!r} has format version {version!r}; this extension reads {schema.FORMAT_VERSION}: "
                      "export it again with the Daz scripts that match")
    return manifest


def bounded(value, depth=0):
    """A value of a report made fit for a result: text clipped, lists and dicts at most MAX_ROWS
    items, three levels deep; a list further down is how many it holds."""
    if isinstance(value, str):
        return tools.clip(value)
    if isinstance(value, dict):
        return {str(k): bounded(v, depth + 1) for k, v in list(value.items())[:MAX_ROWS]} if depth < 3 else "..."
    if isinstance(value, (list, tuple)):
        return [bounded(v, depth + 1) for v in value[:MAX_ROWS]] if depth < 3 else len(value)
    return value if value is None or isinstance(value, (bool, int, float)) else tools.clip(repr(value))


def updated(report):
    """B13: what an update package (pose and slider updates, Ferry plan items 14.2 and 14.3)
    changed: its kind and, per figure it updated, the report's `updated` (figure, armature, and what it set or added)."""
    kind = report.get("update")
    if kind is None:
        return {}
    rows = [{"package_id": pid, **bounded(info["updated"])} for pid, info in report.get("objects", {}).items()
            if isinstance(info, dict) and isinstance(info.get("updated"), dict)]
    return {"update": tools.clip(str(kind)), "updated": rows[:MAX_ROWS]}


def folder_megabytes(folder):
    total = 0
    for root, _, files in os.walk(folder):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return round(total / 1048576, 1)


# ---------------------------------------------------------------- the tool

def _row(obj, package_ids, attached):
    row = {"name": obj.name, "type": obj.type, "package_id": package_ids.get(obj.name),
           "parent": obj.parent.name if obj.parent else None}
    if obj.name in attached:  # sent without its figure and attached to the one already here (Bridge plan item 12.4)
        row["attached_to"] = attached[obj.name]
    if obj.get("dbb_instance_of"):
        row["instance_of"] = obj["dbb_instance_of"]
    if obj.type == "MESH":
        mesh = obj.data
        keys = mesh.shape_keys.key_blocks if mesh.shape_keys else []
        row.update(vertices=len(mesh.vertices), faces=len(mesh.polygons),
                   shape_keys=max(0, len(keys) - 1),  # without the Basis
                   modifiers=[m.type for m in obj.modifiers][:10])
    elif obj.type == "ARMATURE":
        row["bones"] = len(obj.data.bones)
    elif obj.type == "CURVES":
        row["strands"] = len(obj.data.curves)
    return row


def import_daz_package(call):
    a = call.arguments
    t0 = time.monotonic()
    folder = package_folder(a["manifest"])
    manifest = read_manifest(folder)
    edit.need_object_mode()

    options = {k: a.get(k, k not in UPDATE_OPTIONS) for k in IMPORT_OPTIONS + UPDATE_OPTIONS}
    context = bpy.context
    snapshot = Snapshot(context)
    try:
        report = rollback.import_package(snapshot, folder, context, **options)
    except rollback.Failed as e:
        if not e.clean:  # what stayed can be undone
            tools.push_undo(f"{UNDO_NAME} (failed)")
        raise ToolError("failed", "Ropeway could not import the package: "
                                  f"{tools.clip(e.why, 1000)}; {e.outcome}") from None

    tools.push_undo(UNDO_NAME)
    made = snapshot.new_ids()
    generator = manifest.get("generator") if isinstance(manifest.get("generator"), dict) else {}
    objects = [b for b in made if isinstance(b, bpy.types.Object)]
    package_ids = {name: pid for kind in ("objects", "cameras", "lights", "groups", "instances")
                   for pid, info in report.get(kind, {}).items()
                   for name in (info["objects"] if kind == "lights" else [info["object"]])}  # two-sided: two lights
    attached = {info["object"]: {"figure": info["attached_to"].get("figure"),
                                 "armature": info["attached_to"].get("armature")}
                for info in report.get("objects", {}).values() if isinstance(info.get("attached_to"), dict)}
    # an instance is one row, without the copies that draw it
    objects = [o for o in objects if "dbb_instance_of" not in o or o.name in package_ids]
    collections = [b.name for b in made if isinstance(b, bpy.types.Collection)
                   and b.name in context.scene.collection.children]
    rows = [_row(o, package_ids, attached) for o in objects[:MAX_ROWS]]
    warnings = [tools.clip(w, 300) for w in report.get("warnings", [])]
    sliders = sum(s.get("sliders", 0) for s in report.get("sliders", {}).values() if isinstance(s, dict))
    out = {"folder": folder, "format_version": manifest.get("format_version"),
           "bridge_version": exporter.PLUGIN_VERSION,
           "generator": {k: tools.clip(v) for k, v in generator.items()},
           "collections": collections, "objects": rows, "objects_total": len(objects),
           "materials": sum(isinstance(b, bpy.types.Material) for b in made),
           "images": sum(isinstance(b, bpy.types.Image) for b in made), "sliders": sliders,
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "scene_changes": report.get("scene", {}), "warnings": warnings[:MAX_WARNINGS],
           "warnings_total": len(warnings), "size_mb": folder_megabytes(folder),
           "seconds": round(time.monotonic() - t0, 2), "undo": None if bpy.app.background else UNDO_NAME}
    if report.get("instances"):
        out["instances"] = sum(i["count"] for i in report["instances"].values())
    if report.get("simulated"):  # simulated clothing in a pose, without an animation
        out["simulated"] = [tools.clip(s["object"]) for s in report["simulated"][:MAX_ROWS]]
    out.update(updated(report))
    return tools.reply(out)


# ---------------------------------------------------------------- export_to_daz (rule B14)

def content_folder(path):
    folder = tools.absolute(path, "content_dir")
    if not os.path.isdir(folder):
        raise invalid(f"the content directory {folder!r} does not exist")
    return folder


HOW_TO_SAVE = "give content_dir (one that the Daz server's get_app_info lists)"


def save_target(a, mesh):
    """B14: (the content directory the call saves into, who chose it): `content_dir`, else the one Send to Daz in the
    sidebar saves `mesh`'s figure into, or props (None)."""
    if "content_dir" in a:
        return content_folder(a["content_dir"]), "this call"
    from .. import daz  # it imports the tools

    path, chosen = daz.content_target(daz._prefs(bpy.context), mesh)
    if not path:
        raise invalid(f"there is no content directory to save into: {HOW_TO_SAVE}, or ask the user to choose Daz Content "
                      "Directory in Ropeway's preferences in Blender; nothing was written")
    folder = bpy.path.abspath(path)
    if not os.path.isabs(folder) or not os.path.isdir(folder):
        raise invalid(f"Daz Content Directory in Ropeway's preferences in Blender, {path!r}, does not exist: "
                      f"{HOW_TO_SAVE}, or ask the user to correct it; nothing was written")
    return os.path.normpath(folder), {"preferences": "Blender's preferences",
                                      "package": "the figure's package from Daz Studio"}[chosen]


def package_target(spec, imported_from, name, content_dir):
    """B14: `folder`, a new folder in an existing one or an empty folder; by default to-daz/<name>-<time> in the
    package the figure was imported from. Never inside the content directory."""
    if spec is not None:
        folder = tools.absolute(spec, "folder")
        if os.path.lexists(folder):
            if not os.path.isdir(folder):
                raise invalid(f"{folder!r} is a file, not a folder")
            if os.listdir(folder):
                raise invalid(f"{folder!r} is not empty; export_to_daz never overwrites a package: choose a new folder")
        elif not os.path.isdir(os.path.dirname(folder)):
            raise invalid(f"the folder {os.path.dirname(folder)!r} does not exist")
    else:
        if not imported_from or not os.path.isdir(imported_from):
            raise invalid("give folder (a new folder for the package): " + (
                f"the figure's import package {imported_from!r} is not there to put it in" if imported_from else
                "the figure has no import package to put it next to (was it imported from Daz Studio?)"))
        clean = "".join(c if c.isalnum() or c in " ._-" else "_" for c in name).strip(" .")[:60] or "Figure"
        folder = tools.numbered(os.path.join(imported_from, "to-daz", clean))
    if content_dir is not None and exporter.is_inside(folder, content_dir):
        raise invalid(f"the package folder {folder!r} is inside the content directory: Daz Studio would list it as "
                      "content; choose a folder outside it")
    return folder


def imported_package(mesh):
    value = mesh.get("dbb_package") if mesh is not None else None
    return os.path.normpath(value) if isinstance(value, str) and value else None


def shown(path, content_dir):
    """A path as the result gives it: relative to the content directory when inside it."""
    if content_dir is not None and exporter.is_inside(path, content_dir):
        return os.path.relpath(path, content_dir).replace("\\", "/")
    return path.replace("\\", "/")


POSE_CHANNELS = ("location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale")


def pose_of(arm):
    """Every pose bone's own channels, exactly as they are."""
    if arm is None or arm.type != "ARMATURE":
        return []
    return [(pb, [tuple(getattr(pb, c)) for c in POSE_CHANNELS]) for pb in arm.pose.bones]


def put_back(saved):
    """B14: every pose channel goes back exactly as it was after the exporter, a safety net for its bake: one that
    puts the pose back through each bone's matrix rounds the last digits of the channels it decomposes again (and of
    the shape keys they drive), as the transfer's did before its commit 048b389 (measured 2026-12-06, Blender
    5.2.5 and 5.3.0)."""
    changed = False
    for pb, values in saved:
        for channel, value in zip(POSE_CHANNELS, values):
            if tuple(getattr(pb, channel)) != value:
                setattr(pb, channel, value)
                changed = True
    if changed:
        bpy.context.view_layer.update()


def export_kind(a):
    """B14: "clothing" (`figure` given), "figure" (a figure's changes), "cameras" (plan item 34: `cameras` without a
    figure's changes, a package of cameras only), "props" (`props` given) or "changes" (none of these named: see
    changed_kind); options that do not go together are refused."""
    try:
        return calls.export_kind(a, FIGURE_OPTIONS, CLOTHING_OPTIONS, CAMERA_OPTIONS, PROP_OPTIONS)
    except ValueError as e:
        raise invalid(str(e)) from None


def camera_objects(scene, names):
    """B14 (plan item 34): the camera objects `cameras` names, each once."""
    out = []
    for name in names:
        obj = tools.find_object(scene, name)
        if obj.type != "CAMERA":
            raise invalid(f"{obj.name!r} is a {obj.type.lower()} object, not a camera")
        if obj not in out:
            out.append(obj)
    return out


def prop_objects(scene, names):
    """B14: the meshes made in Blender that `props` names, each once."""
    out = []
    for name in names:
        obj = tools.find_object(scene, name)
        if not props.can_go(obj):
            raise invalid(f"{obj.name!r} " + ("came from Daz Studio" if obj.type == "MESH" else
                                              f"is a {obj.type.lower()} object") + ": only a mesh made in Blender goes as a prop")
        if obj not in out:
            out.append(obj)
    return out


def clothing_options(a):
    """B14: the keywords for plan_clothing from the call's smoothing, face_groups and content_type; none given passes
    none, so its own defaults apply. `smoothing` false is none, true the default, an object that default with the given
    fields changed."""
    out = {k: a[k] for k in CLOTHING_DEFAULTED if k in a and k != "smoothing"}
    smoothing = a.get("smoothing", True)
    if smoothing is False:
        out["smoothing"] = None
    elif isinstance(smoothing, dict):
        out["smoothing"] = dict(clothing.DEFAULT_SMOOTHING, **smoothing)
    return out


def asset_row(asset, content_dir):
    """B14: one asset of the package as the result lists it."""
    row = {"type": asset.get("type"), "name": asset.get("name"), "target": asset.get("target_label"),
           "file": shown(asset.get("path", ""), content_dir)}
    if asset.get("type") == "morph":
        row["value"] = asset.get("value")
    if asset.get("saved_path"):
        row["saved_path"] = shown(asset["saved_path"], content_dir)
    if asset.get("type") == "displacement":
        row["material"] = asset.get("material")
    if asset.get("type") == "clothing":
        row.update((k, asset[k]) for k in CLOTHING_DEFAULTED if k in asset)
    return row


def shape_sent(obj, report):
    """B14 (plan item 33): the shape plan_export wrote into the package (the shape sliders that differ from what Daz
    sent) as the result's `shape`, or None when it wrote none, and the warnings of noting it: once the package is written
    exporter.shape_sent notes on the figure's armature that Daz has that shape, so the next export does not send it again
    and Daz's pose updates for it are not refused."""
    shape = report.get("shape") or {}
    if not shape.get("sliders"):
        return None, []
    went = shape.get("sent") or {}
    out = {"sliders": shape["sliders"],
           "sent": {str(k): round(float(v), 4) for k, v in sorted(went.items())[:MAX_ROWS]}}
    try:
        exporter.shape_sent(obj, report)
    except Exception as e:
        return out, [f"the shape went to Daz, but noting it on the armature failed ({type(e).__name__}: "
                     f"{tools.clip(e, 200)}): the next export sends it again"]
    return out, []


def figures_here(context):
    names = [repr(o.name) for o in clothing.figures(context)]
    return f"for a figure from Daz Studio give object: {some(names)}" if names else \
        "there is no figure from Daz Studio in this scene"


def changed_kind(context, obj):
    """B14 (root plan item 148): what a call that names nothing sends from `obj`: "figure" or "cameras", as Send to Daz
    in the sidebar does. What was made in Blender can go in two ways, and is not guessed."""
    if obj.type == "CAMERA":
        return "cameras"
    if props.can_go(obj):
        raise invalid(f"{obj.name!r} was made in Blender: name figure (the one it is for) to send it as clothing, or name "
                      f"it in props; {figures_here(context)}")
    try:
        exporter.figure_parts(obj)
    except exporter.ExportError_:
        raise invalid(f"{obj.name!r} did not come from Daz Studio; {figures_here(context)}") from None
    return "figure"


def _manifest_key(path):
    return os.path.normcase(os.path.abspath(path))


def note_export(manifest, before):
    """B14: keep what noting this export changed of the marks (sent.marks; `before`: as they were) for as long as the file
    is open, under its manifest."""
    noted = sent.marks(bpy.data.objects)
    changed = [uid for uid in {**before, **noted} if before.get(uid) != noted.get(uid)]
    _exports[_manifest_key(manifest)] = tuple({uid: m[uid] for uid in changed if uid in m} for m in (before, noted))


def package_not_loaded(call):
    """B14 with S18, asked by the server and offered to no client: Daz Studio did not load the package `manifest`, so what
    its export noted as being there goes back (sent.take_back), and the next export sends the same again."""
    noted = _exports.pop(_manifest_key(call.arguments["manifest"]), None)
    if noted is None:
        raise invalid("no export of this session wrote that package, or another file was opened since")
    sent.take_back(bpy.data.objects, *noted)
    return tools.reply({"taken_back": len({**noted[0], **noted[1]})})


@bpy.app.handlers.persistent
def forget(*_args):
    """Another file is opened (panel.py has it called): its objects have numbers of their own."""
    _exports.clear()


def own_changes(context, obj, content_dir, topology=None):
    """B14 (root plan item 148): what Send to Daz in the sidebar would send of the figure `obj` is of: (its options for
    plan_export, the name for a sculpt on the Basis or "", sentences on what stays in Blender and how to send it).
    `topology`: the mesh that is sculpted with Dynamic Topology and what exporter.check_topology_mode says of it."""
    from .. import daz  # it imports the tools

    mesh, arm = exporter.figure_parts(obj)
    welded = exporter.welded_group(mesh)
    d = daz.export_defaults(context, mesh, None)
    unsent = exporter.unsent_keys(mesh)
    keys, left = exporter.keys_at_once(mesh, "", d["bake_detail"], unsent)
    basis_name = sculpts.free_name(welded, content_dir, dson.DEFAULT_AUTHOR) if d["basis_name"] else ""
    cams = daz._selected_cameras(context)
    if topology is not None and topology[0] in welded:
        try:
            exporter.check_mesh(topology[0], d["bake_detail"])
        except dson.MorphMismatch:  # what is sculpted there stays, also what is no shape key: this is why
            left.append(topology[1])
    if not (keys or basis_name or d["export_pose"] or d["bake_detail"] or cams):
        raise invalid("; ".join([f"there is nothing of {mesh.name!r} to send", *left]))
    had = [note["key"] for o in welded if o.data.shape_keys for note in sent.sculpts(o).values()
           if note["key"] in o.data.shape_keys.key_blocks and note["key"] not in unsent]
    if had:
        left.append(f"Sent before and not changed since: {some(dict.fromkeys(had))} (name them in shape_keys to send them "
                    "again)")
    if daz._left_still(context, arm):
        left.append("Only this frame goes: for the animation give pose: true and animation: true")
    others = [o.name for o in clothing.figures(context) if o != arm]
    others += [o.name for o in context.scene.objects if o.type == "MESH" and o not in welded and exporter.from_daz(o)
               and exporter.figure_parts(o)[1] == arm and exporter.unsent_keys(o)]
    if others:
        left.append(f"Not sent, each goes in a call that names it in object: {some(others)}")
    made = [o.name for o in context.scene.objects if o.type == "MESH" and o.visible_get() and props.can_go(o)]
    if made:
        left.append(f"Not sent, made in Blender: {some(made)} (as clothing: object and figure; as props: props and folder)")
    return {"shape_keys": keys, "export_pose": d["export_pose"], "bake_detail": d["bake_detail"], "cameras": cams}, \
        basis_name, left


def export_to_daz(call, topology=None):
    a = call.arguments
    t0 = time.monotonic()
    context = bpy.context
    scene = context.scene
    kind = export_kind(a)
    unnamed = kind == "changes"  # root plan item 148: what the sidebar's Send to Daz would send
    active = context.view_layer.objects.active
    if unnamed and active is not None and active.mode in ("EDIT", "SCULPT"):
        try:
            exporter.check_topology_mode(active)  # known in Sculpt Mode only
        except dson.MorphMismatch as e:
            topology = active, str(e)
        with exporter.edits_in_mesh(context):  # what the user sculpts or edits just now is not in the mesh before
            return export_to_daz(call, topology)
    wear = kind == "clothing"
    cams = camera_objects(scene, a["cameras"]) if "cameras" in a else []
    chosen = prop_objects(scene, a["props"]) if kind == "props" else []
    if kind in ("cameras", "props"):
        obj = None
    elif "object" in a:
        obj = tools.find_object(scene, a["object"])
    else:
        obj = active
        if obj is None:
            raise invalid("give object, or make an object active in Blender" +
                          (f"; {figures_here(context)}" if unnamed else ""))
    figure = tools.find_object(scene, a["figure"]) if wear else None
    if unnamed:
        kind = changed_kind(context, obj)
    if not unnamed:  # Send to Daz works in every mode
        edit.need_object_mode()  # the exporter would switch modes itself; the other tools refuse instead

    # what the exporter raises for what it refuses (anything else is a failure of its own)
    expected = (exporter.ExportError_, clothing.ClothingError, props.PropError, dson.DsonError)

    def parts(o):
        try:
            return exporter.figure_parts(o)[0]
        except expected:
            return None

    if kind == "cameras" or kind == "props" and not a.get("save_props"):  # nothing goes into one: only checked
        content_dir, chosen_by = (content_folder(a["content_dir"]), "this call") if "content_dir" in a else (None, None)
    else:
        content_dir, chosen_by = save_target(a, parts(figure if wear else obj) if obj is not None else None)
    basis_name, not_sent = "", []
    if unnamed and kind == "cameras":
        from .. import daz  # it imports the tools
        cams = [obj] if "object" in a else daz._selected_cameras(context)
        cams_folder = tools.numbered(daz.cameras_package_dir())
        obj, not_sent = None, [f"Only cameras went; {figures_here(context)}"] if clothing.figures(context) else []
    elif unnamed:
        try:
            picked, basis_name, not_sent = own_changes(context, obj, content_dir, topology)
        except expected as e:
            raise invalid(f"Ropeway refused: {tools.clip(e, 1000)}; nothing was written") from None
        cams = picked.pop("cameras")

    report = {}
    try:
        rig = exporter.figure_parts(figure if wear else obj)[1] if obj is not None else None
    except expected:
        rig = None
    # a sculpt on the Basis goes as the shape key it becomes; a call that is refused or fails leaves it as it was
    with sculpts.BasisToKey(exporter.welded_group(parts(obj)) if basis_name else [], basis_name) as moved:
        pose = pose_of(rig)
        try:
            if kind == "cameras":  # B14 (plan item 34): no content directory, nothing written into one
                folder = package_target(a["folder"], None, "Cameras", content_dir) if "folder" in a else \
                    cams_folder
                files, manifest = exporter.plan_cameras(context, cams, folder, report=report,
                                                        **{k: a[k] for k in CAMERA_OPTIONS if k in a})
                warnings = exporter.export_warnings(None, report)
            elif kind == "props":  # B14 (plan item 101)
                folder = package_target(a["folder"], None, "Props", content_dir)
                files, manifest, warnings = props.plan_props(context, chosen, content_dir, folder,
                                                             save_asset=a.get("save_props", False))
            elif wear:
                folder = package_target(a.get("folder"), imported_package(parts(figure)), obj.name, content_dir)
                files, manifest, warnings = clothing.plan_clothing(
                    context, obj, figure, content_dir, folder, projection=a.get("projection", "figure"),
                    save_asset=a.get("save_clothing", True),
                    **clothing_options(a))
            else:
                mesh = parts(obj)
                name = (mesh.get("dbb_label") or mesh.name) if mesh is not None else obj.name
                folder = package_target(a.get("folder"), imported_package(mesh), name, content_dir)
                if not unnamed:
                    picked = {"shape_keys": a.get("shape_keys", ()), "export_pose": bool(a.get("pose", False)),
                              "bake_detail": bool(a.get("bake_detail", False))}
                if moved.objects:
                    exporter.check_mesh(mesh, picked["bake_detail"])
                    picked["shape_keys"] = [*picked["shape_keys"], basis_name]
                options = {**picked, "map_size": a.get("map_size", 2048),
                           "report": report, "waiting": link.waiting_files(link.mailbox_root()),
                           "moved": link.moved_figures()}
                options.update((k, a[k]) for k in ("pose_name", "animation", "frame_start", "frame_end") if k in a)
                if cams:  # keyed over the pose's frames with animation
                    options["cameras"] = cams
                files, manifest = exporter.plan_export(context, obj, content_dir, folder, **options)
                left_out = options["shape_keys"] and not options["bake_detail"]
                warnings = exporter.export_warnings(mesh, report, "give bake_detail: true" if left_out else None)
                warnings += [f"{o.name}: what is sculpted on its Basis is not sent (a call that names nothing to send makes "
                             "a shape key of it and sends that)"
                             for o in (exporter.welded_group(mesh) if mesh is not None else ())
                             if sculpts.on_basis(o) is not None]
                warnings += [f"{o.name}: what was sculpted on the Basis is the shape key {basis_name!r} now"
                             for o in moved.objects]
        except expected as e:
            raise invalid(f"Ropeway refused: {tools.clip(e, 1000)}; nothing was written") from None
        except ToolError:
            raise
        except Exception as e:
            raise ToolError("failed", f"Ropeway could not prepare the export: {type(e).__name__}: "
                                      f"{tools.clip(e, 1000)}; nothing was written") from None
        finally:
            put_back(pose)

        # B14: what this figure or prop saved in the content directory before is overwritten only with replace, or by a
        # call that names nothing (the package's own files are new, and what others saved there is never overwritten)
        assets = manifest.get("assets", [])
        targets = [path for path, _ in files if content_dir is not None and exporter.is_inside(path, content_dir)
                   and os.path.basename(path) != clothing.MARK]
        targets += [os.path.normpath(a["saved_path"]) for a in assets if a["type"] == "clothing" and a["saved_path"]]
        existing = [p for p in dict.fromkeys(targets) if os.path.lexists(p)]
        if existing and not a.get("replace") and not unnamed:
            listed = ", ".join(shown(p, content_dir) for p in existing[:10])
            raise invalid(f"{len(existing)} of the files to write already exist in the content directory ({listed}); "
                          "nothing was written. Pass replace: true to overwrite them, or choose another shape key name, "
                          "pose_name or object name")
        try:
            exporter.write_export(files, manifest, folder)
        except Exception as e:
            raise ToolError("failed", f"Ropeway could not write the package: {type(e).__name__}: "
                                      f"{tools.clip(e, 1000)} (files it wrote may be in {folder}" +
                                      (f" and in {content_dir})" if content_dir is not None else ")")) from None
    before = sent.marks(bpy.data.objects)
    shape, more = shape_sent(obj, report) if kind == "figure" else (None, [])
    warnings += more
    if kind == "figure":
        exporter.note_sent(report)
    props.note_sent(chosen)
    note_export(os.path.join(folder, "manifest.json"), before)
    if moved.objects:
        tools.push_undo(EXPORT_UNDO)

    rows = [asset_row(asset, content_dir) for asset in assets[:MAX_ROWS]]
    warnings = [tools.clip(w, 300) for w in warnings]
    out = {"manifest": os.path.join(folder, "manifest.json").replace("\\", "/"), "folder": folder.replace("\\", "/"),
           "content_dir": content_dir.replace("\\", "/") if content_dir is not None else None,
           "format_version": manifest.get("format_version"), "bridge_version": exporter.PLUGIN_VERSION,
           "kind": kind, "object": obj.name if obj is not None else None,
           "figure": figure.name if figure is not None else None,
           "assets": rows, "assets_total": len(assets), "files_written": len(files),
           "replaced": [shown(p, content_dir) for p in existing[:20]], "replaced_total": len(existing),
           "sliders": report.get("sliders"),
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "warnings": warnings[:MAX_WARNINGS], "warnings_total": len(warnings),
           "seconds": round(time.monotonic() - t0, 2),
           "next": "Daz Studio: load_from_blender with this manifest" +
                   ("" if kind in ("cameras", "props") else " (the figure must be in Daz Studio's scene)")}
    if content_dir is not None:
        out["content_dir_from"] = chosen_by
    if unnamed:  # B14 (root plan item 148): what it chose, and what it left in Blender
        out["sent"] = {} if kind == "cameras" else {
            "shape_keys": options["shape_keys"][:MAX_ROWS], "pose": options["export_pose"],
            "sculpted_detail": bool(report.get("bake", {}).get("maps"))}
        if cams:
            out["sent"]["cameras"] = [o.name for o in cams[:MAX_ROWS]]
        out["not_sent"] = [tools.clip(t, 500) for t in not_sent]
    if cams:  # B14 (plan item 34): the cameras that went, by the package id Daz Studio's result names them by
        went = report.get("cameras") or []
        out["cameras"] = [{k: c.get(k) for k in ("id", "name", "label", "animated")} for c in went[:MAX_ROWS]]
        out["cameras_total"] = len(went)
    if "bake" in report:
        bake = report["bake"]
        out["bake"] = {"maps": len(bake.get("maps", [])), "level": bake.get("level"), "size": bake.get("size"),
                       "max_cm": round(float(bake.get("max_cm", 0.0)), 4), "seconds": bake.get("seconds")}
    if shape is not None:  # B14: the shape sliders that went
        out["shape"] = shape
    return tools.reply(out)


# ---------------------------------------------------------------- apply_motion (rule B22)

MOTION_UNDO = "Ropeway apply_motion"
MOTION_FILES = (".bvh", ".fbx")
MAX_BONES = 200  # = the maxItems of bones in spec/tools-blender.json


def motion_file(path):
    """B22: an absolute path of an existing .bvh or .fbx file."""
    path = tools.absolute(path, "file")
    if os.path.splitext(path)[1].lower() not in MOTION_FILES:
        raise invalid(f"{path!r} is not a .bvh or .fbx file")
    if not os.path.isfile(path):
        raise invalid(f"{path!r} does not exist")
    return path


def motion_frames(a):
    """B22: frame_start and frame_end as given (None: from the motion's keys), the first not after the last."""
    first, last = a.get("frame_start"), a.get("frame_end")
    for name, f in (("frame_start", first), ("frame_end", last)):
        if f is not None and not anim.is_frame(f):
            raise invalid(f"{name} must be a whole frame from 0 to {anim.MAX_FRAME}")
    if first is not None and last is not None and first > last:
        raise invalid(f"frame_start {first} is after frame_end {last}")
    return first, last


def bone_pairs(bones):
    """B22: `bones` ([motion bone, figure bone] pairs, figure "" for none) as {motion bone: figure bone}, each motion
    bone once."""
    if bones is None:
        return {}
    if not isinstance(bones, list) or len(bones) > MAX_BONES or not all(
            isinstance(b, list) and len(b) == 2 and all(isinstance(n, str) for n in b) and b[0] for b in bones):
        raise invalid(f"bones must be a list of at most {MAX_BONES} [motion bone, figure bone] pairs")
    out = {}
    for source, target in bones:
        if source in out:
            raise invalid(f"bones: {source!r} is given twice")
        out[source] = target
    return out


def motion_figure(scene, name):
    """B22: the Daz figure armature `name` stands for (the module's figure_of: itself, a mesh parented to it or a
    Rigify rig that poses it), and the armatures whose keys apply_motion may change: the figure and those rigs."""
    obj = tools.find_object(scene, name)
    figure = motion.figure_of(obj)
    if figure is None:
        raise invalid(f"{obj.name!r} is not a figure Ropeway imported: give its armature, a mesh parented to "
                      "it or its Rigify rig")
    rigs = [figure] + [o for o in scene.objects if o.type == "ARMATURE" and o != figure and motion.figure_of(o) == figure]
    for rig in rigs:
        edit.editable(rig, f"armature {rig.name!r}")
        action = rig.animation_data.action if rig.animation_data else None
        edit.editable(action, f"action {action.name!r}" if action else "")
    return figure, rigs


def with_bones(mapping, bones, motion_bones, figure_bones, figure):
    """B22: the matched {motion bone: figure bone} with `bones` over it: a motion bone given there takes the figure
    bone given ("" for none), and no other motion bone keeps that figure bone. Every name is checked first."""
    if not bones:
        return dict(mapping)
    for source, target in bones.items():
        if source not in motion_bones:
            near = [b for b in motion_bones if source.casefold() in b.casefold()][:10]
            raise invalid(f"bones: the motion has no bone {source!r}" + (f"; similar: {', '.join(near)}" if near else ""))
        if target and target not in figure_bones:
            near = [b for b in figure_bones if target.casefold() in b.casefold()][:10]
            raise invalid(f"bones: {figure!r} has no bone {target!r}" + (f"; similar: {', '.join(near)}" if near else ""))
    given = [t for t in bones.values() if t]
    twice = sorted({t for t in given if given.count(t) > 1})
    if twice:
        raise invalid(f"bones: {', '.join(twice)} is given to more than one motion bone")
    out = {s: t for s, t in mapping.items() if s not in bones and t not in given}
    out.update({s: t for s, t in bones.items() if t})
    return out


class Keys:
    """B22: the F-curves of the armatures apply_motion may key (the figure, its Rigify rigs) as they were, to put back
    when it fails and to count the keys it replaced."""

    def __init__(self, rigs):
        self.saved = []
        for rig in rigs:
            ad = rig.animation_data
            bag = channelbag(rig)
            curves = {(fc.data_path, fc.array_index): (fc.mute, anim.points_of(fc))
                      for fc in (bag.fcurves if bag is not None else ())}
            self.saved.append((rig, ad is not None, ad.action if ad else None, curves))

    def replaced(self, first, last):
        """The keys there were from frame `first` to `last` on curves whose keys there are no longer the same."""
        lo, hi = first - anim.FRAME_TOLERANCE, last + anim.FRAME_TOLERANCE
        total = 0
        for rig, _, _, curves in self.saved:
            for (path, index), (_, points) in curves.items():
                before = [p["co"] for p in points if lo <= p["co"][0] <= hi]
                if before:
                    fc = anim.find_curve(rig, path, index)
                    now = [tuple(kp.co) for kp in fc.keyframe_points if lo <= kp.co[0] <= hi] if fc is not None else []
                    total += len(before) if now != before else 0
        return total

    def restore(self):
        problems = []
        for rig, had_data, action, curves in self.saved:
            try:
                ad = rig.animation_data
                if ad is not None and ad.action is not None and ad.action != action:
                    made = ad.action
                    ad.action = action
                    if made.users == 0:
                        bpy.data.actions.remove(made)
                bag = channelbag(rig)
                for fc in list(bag.fcurves) if bag is not None else []:
                    kept = curves.get((fc.data_path, fc.array_index))
                    if kept is None:
                        bag.fcurves.remove(fc)
                    else:
                        fc.mute = kept[0]
                        anim.put_points(fc, kept[1])
                if not had_data and rig.animation_data is not None:
                    rig.animation_data_clear()
            except Exception as e:
                problems.append(f"the keys of {rig.name}: {type(e).__name__}: {e}")
        return problems


def matches(matched, mapping):
    """B22: the matching for the result: the motion's and the figure's kinds, the bones used (at most MAX_ROWS) and
    their total, the motion bones the module's tables do not know, the canonical bones the motion or the figure lacks,
    and the figure bones Daz's formulas turn, which are never keyed (match_bones)."""
    return {"source": matched.get("source"), "target": matched.get("target"),
            "matched": bounded(mapping), "matched_total": len(mapping),
            "unknown": bounded(list(matched.get("unknown") or [])),
            "missing": bounded(list(matched.get("missing") or [])),
            "driven": bounded(list(matched.get("driven") or []))}


def apply_motion(call):
    a = call.arguments
    t0 = time.monotonic()
    path = motion_file(a["file"])
    first, last = motion_frames(a)
    bones = bone_pairs(a.get("bones"))
    edit.need_object_mode()
    context = bpy.context
    figure, rigs = motion_figure(context.scene, a["figure"])

    snapshot = Snapshot(context)
    keys = Keys(rigs)
    modes = [(pb, pb.rotation_mode) for rig in rigs for pb in rig.pose.bones]
    poses = [pose_of(rig) for rig in rigs]
    report = None
    try:
        arm, warnings = motion.load_motion(context, path)
        loaded = snapshot.new_ids()
        matched = motion.match_bones(arm, figure)
        mapping = with_bones(motion.mapping_of(arm, figure), bones, [b.name for b in arm.data.bones],
                             [b.name for b in figure.data.bones], figure.name)
        if not a.get("preview"):
            report = motion.apply_motion(context, arm, figure, mapping=mapping, in_place=bool(a.get("in_place")),
                                         frame_start=first, frame_end=last)
            if not isinstance(report, dict):
                raise TypeError(f"its apply_motion returned {type(report).__name__}")
    except Exception as e:  # taken back here
        problems = keys.restore()
        for pb, mode in modes:
            if pb.rotation_mode != mode:
                pb.rotation_mode = mode
        for saved in poses:
            put_back(saved)
        problems += snapshot.restore()
        if isinstance(e, ToolError):
            if problems:
                raise ToolError(e.code, f"{e}; could not put back: {'; '.join(problems)}") from None
            raise
        message = "Ropeway could not apply the motion: " + tools.clip(f"{type(e).__name__}: {e}", 1000)
        message += ("; could not put back: " + "; ".join(problems)) if problems else "; nothing was changed"
        raise ToolError("failed", message) from None

    out = {"file": path, "figure": figure.name, "bridge_version": exporter.PLUGIN_VERSION}
    out.update(matches(matched, mapping))
    if report is None:  # preview: nothing keyed, and what the file brought is taken back
        problems = snapshot.restore()
        out.update({"preview": True, "warnings": [tools.clip(w, 300) for w in warnings][:MAX_WARNINGS],
                    "warnings_total": len(warnings), "seconds": round(time.monotonic() - t0, 2)})
        if problems:
            out["not_put_back"] = problems[:MAX_WARNINGS]
        return tools.reply(out)

    if loaded:  # the motion's armature, its action and whatever else the file brought (an FBX's meshes)
        bpy.data.batch_remove(loaded)
    snapshot.reselect()
    warnings = [str(w) for w in list(warnings) + list(report.get("warnings") or [])]
    changed = {name: [before, getattr(struct, name)] for struct, name, before in snapshot.settings
               if not isinstance(before, bpy.types.ID) and getattr(struct, name) != before}
    tools.push_undo(MOTION_UNDO)
    out.update({"frames": report.get("frames"), "first": report.get("first"), "last": report.get("last"),
                "bones": report.get("bones"), "twist_bones": bounded(list(report.get("twist_bones") or [])),
                "keys": report.get("keys"), "in_place": report.get("in_place"), "scene_changes": changed,
                "warnings": [tools.clip(w, 300) for w in warnings][:MAX_WARNINGS], "warnings_total": len(warnings),
                "seconds": round(time.monotonic() - t0, 2), "undo": None if bpy.app.background else MOTION_UNDO})
    if isinstance(report.get("first"), int) and isinstance(report.get("last"), int):
        out["replaced_keys"] = keys.replaced(report["first"], report["last"])
    if isinstance(report.get("rigify"), dict):  # the transfer onto its Rigify rig ran
        out["rigify"] = bounded(report["rigify"])
    return tools.reply(out)