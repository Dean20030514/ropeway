# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The DazBlenderBridge tools, run by listen.py on Blender's main thread with the enabled DazBlenderBridge
extension's own code:

- import_daz_package (protocol/SPEC.md rule B13, plan item 5a) imports an exchange package with its importer. The
  importer is called directly and one undo step is pushed after it (tools.push_undo). The operators it runs add no
  steps of their own: bpy.ops called from Python pushes none unless asked to. Wrapping the call in an operator of our
  own with the UNDO flag was tried and dropped (measured 2026-12-06, Blender 5.3): run from the listener's timer, such
  an operator around this importer, or DazBlenderBridge's own File > Import operator, crashed Blender in some
  sessions (after the Bridge extension had been disabled and enabled again, or after an earlier undo push), while the
  direct call and one push never did. A failed import takes back every data-block it made and the scene settings it
  changed, and adds no undo step.
- export_to_daz (rule B14, plan item 5b) writes a blender_to_daz package with its exporter: plan_export or
  plan_clothing build the files without writing them, the files already in the content directory are refused unless
  `replace` (the user's decision, 2026-12-06), then write_export writes them. The .blend file does not change.
  Clothing's smoothing, face_groups and content_type go to plan_clothing only when given (clothing_options).

Both need DazBlenderBridge 0.2.0 or later (Ferry 0.2.0 installs its Daz scripts and Blender extension together): its
importer, exporter and errors are called as that version has them.
"""

import importlib
import inspect
import json
import os
import re
import sys
import time

import bpy

from . import edit, tools
from .dbmcp.mailbox import ToolError

invalid = tools.invalid

UNDO_NAME = "DazBlenderMCP import_daz_package"
BRIDGE_ID = "dbb_bridge"  # DazBlenderBridge's extension id (its module is bl_ext.<repository>.dbb_bridge)
BRIDGE_MIN = (0, 2, 0)  # the oldest DazBlenderBridge (its exporter.PLUGIN_VERSION) these tools call
MAX_ROWS = 50
MAX_WARNINGS = 20
# export_to_daz (the server's catalog offers the same lists: tests/test_blender_ext.py compares them)
MAP_SIZES = (512, 1024, 2048, 4096)  # DazBlenderBridge's bake.SIZES
PROJECTIONS = ("figure", "bodysuit_loose", "bodysuit_tight", "dress_loose", "dress_tight", "footwear", "long_gloves")
FIGURE_OPTIONS = ("shape_keys", "pose", "pose_name", "bake_detail", "map_size", "animation", "frame_start",
                  "frame_end")
CLOTHING_OPTIONS = ("projection", "save_clothing", "smoothing", "face_groups", "content_type")
CAMERA_OPTIONS = ("animation", "frame_start", "frame_end")  # what a package of cameras only takes (plan item 34)
# what plan_clothing takes from DazBlenderBridge 0.4.0 on (its plan item 20, exchange format 0.12): looked up in its
# signature, as importer_options does
NEWER_CLOTHING = ("smoothing", "face_groups", "content_type")
SMOOTHING_TYPES = ("base_shape_matching", "generic")
FACE_GROUPS = ("figure", "blender")
AUTHOR = "DazBlenderBridge"  # the exporter's default author: the folder its files go to under the content directory
# the scene settings DazBlenderBridge's importer may change (its report's "scene"), put back when it fails: (the
# scene's struct, or "" for the scene itself, name). The timeline (exchange format 0.10) goes back start before end:
# Blender moves the end up to a start set past it, and the start down to an end set before it. The scene camera and
# render size: set_camera (DazBlenderBridge 0.4.0, its plan item 19.1, cameras.set_scene_camera). The world and
# exposure: set_world (0.4.0, its plan item 19.2, lighting.set_world; Snapshot also puts back the fake user it gives
# the world it replaced)
SCENE_SETTINGS = (("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"),
                  ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"),
                  ("", "camera"), ("render", "resolution_x"), ("render", "resolution_y"), ("render", "pixel_aspect_x"),
                  ("render", "pixel_aspect_y"), ("", "world"), ("view_settings", "exposure"))
# the importer's, each default true; NEWER_OPTIONS only DazBlenderBridge 0.4.0 and later take (importer_options)
IMPORT_OPTIONS = ("apply_daz_pose", "subdivision", "animation", "set_timeline", "set_camera", "set_world")
NEWER_OPTIONS = ("set_camera", "set_world")  # its plan items 19.1 and 19.2
SKIP_DATA = {"window_managers", "workspaces", "screens", "scenes", "libraries"}  # never made by an import


def version_of(text):
    """'0.10' -> (0, 10, 0): a version's leading whole numbers, to compare as numbers; () when it has none."""
    found = re.match(r"\d+(?:\.\d+)*", text) if isinstance(text, str) else None
    if found is None:
        return ()
    parts = tuple(int(p) for p in found.group().split("."))
    return parts + (0,) * (len(BRIDGE_MIN) - len(parts))


def check_version(module):
    """B13, B14: refuse a DazBlenderBridge older than BRIDGE_MIN, or one whose exporter has no version."""
    version = getattr(getattr(module, "exporter", None), "PLUGIN_VERSION", None)
    if version_of(version) < BRIDGE_MIN:
        found = f"is version {version[:40]}" if isinstance(version, str) and version else "has no version"
        raise ToolError("failed", f"DazBlenderBridge's Blender extension here {found}: import_daz_package and "
                                  "export_to_daz need 0.2.0 or later. The user can install Ferry 0.2.0 or later, which "
                                  "installs DazBlenderBridge's Daz scripts and Blender extension together, and try "
                                  "again.")


def bridge_module():
    """DazBlenderBridge's extension module, which must be enabled in this Blender, at BRIDGE_MIN or later."""
    for key in bpy.context.preferences.addons.keys():
        if key == BRIDGE_ID or key.endswith("." + BRIDGE_ID):
            module = sys.modules.get(key)
            if module is not None and hasattr(module, "importer"):
                check_version(module)
                return module
    raise ToolError("failed", "DazBlenderBridge is not enabled in this Blender: import_daz_package and export_to_daz "
                              "use its importer and exporter. "
                              "The user can install and enable the DazBlenderBridge extension (Edit > Preferences > "
                              "Get Extensions or Add-ons) and try again.")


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


def read_manifest(folder, schema):
    """Refuse what the importer would refuse, before anything changes: another format, the other direction, a format
    version this DazBlenderBridge cannot read."""
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise invalid(f"the manifest.json in {folder!r} cannot be read: {e}") from None
    if not isinstance(manifest, dict) or manifest.get("format") != schema.FORMAT:
        raise invalid(f"the manifest.json in {folder!r} is not a DazBlenderBridge exchange package")
    direction = manifest.get("direction")
    if direction != "daz_to_blender":
        raise invalid(f"{folder!r} is a {direction!r} package: only daz_to_blender packages are imported into "
                      "Blender (Daz Studio's Load from Blender reads blender_to_daz ones)")
    version = manifest.get("format_version")
    if not schema.is_compatible(version):
        raise invalid(f"{folder!r} has format version {version!r}; the DazBlenderBridge enabled here reads "
                      f"{schema.FORMAT_VERSION}: export it again with the DazBlenderBridge Daz scripts that match")
    return manifest


def updates(folder, manifest):
    """Whether the package updates figures already in the scene (exchange format 0.11's Object.update: every object
    of the package has it, or none)."""
    try:
        with open(os.path.join(folder, manifest["objects"][0]["file"]), encoding="utf-8") as f:
            return bool(json.load(f).get("update"))
    except (OSError, UnicodeDecodeError, ValueError, LookupError, TypeError, AttributeError):
        return False


def bounded(value, depth=0):
    """A value of DazBlenderBridge's report made fit for a result: text clipped, lists and dicts at most MAX_ROWS
    items, three levels deep."""
    if isinstance(value, str):
        return tools.clip(value)
    if isinstance(value, dict):
        return {str(k): bounded(v, depth + 1) for k, v in list(value.items())[:MAX_ROWS]} if depth < 3 else "..."
    if isinstance(value, (list, tuple)):
        return [bounded(v, depth + 1) for v in value[:MAX_ROWS]] if depth < 3 else "..."
    return value if value is None or isinstance(value, (bool, int, float)) else tools.clip(repr(value))


def updated(report):
    """B13: what an update package (DazBlenderBridge 0.3.0's pose and slider updates, its plan items 14.2 and 14.3)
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



# ---------------------------------------------------------------- taking a failed import back

def _id_collections():
    for prop in bpy.data.bl_rna.properties:
        if prop.type == "COLLECTION" and prop.identifier not in SKIP_DATA:
            yield getattr(bpy.data, prop.identifier)


class Snapshot:
    """What a failed import has to put back: the data-blocks there were, the scene settings, selection and active."""

    def __init__(self, context):
        self.ids = {block.as_pointer() for blocks in _id_collections() for block in blocks}
        scene = context.scene
        self.settings = []
        for owner, name in SCENE_SETTINGS:
            struct = getattr(scene, owner, None) if owner else scene
            if struct is not None and hasattr(struct, name):
                self.settings.append((struct, name, getattr(struct, name)))
        # set_world gives the world it replaces a fake user when nothing else uses it (DazBlenderBridge dbdaea3)
        self.world = (scene.world, scene.world.use_fake_user) if scene.world is not None else None
        layer = context.view_layer
        self.layer = layer
        self.active = layer.objects.active.name if layer.objects.active else None
        self.selected = [o.name for o in layer.objects if o.select_get()]

    def new_ids(self):
        made = {}  # by pointer: some data-blocks are listed by more than one bpy.data collection (measured)
        for blocks in _id_collections():
            for block in blocks:
                pointer = block.as_pointer()
                if pointer not in self.ids and pointer not in made:
                    made[pointer] = block
        return list(made.values())

    def restore(self):
        problems = []
        if bpy.context.mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception as e:
                problems.append(f"mode: {e}")
        made = self.new_ids()
        if made:
            try:
                bpy.data.batch_remove(made)
            except Exception as e:
                problems.append(f"{len(made)} new data-blocks: {e}")
        for struct, name, value in self.settings:
            try:
                setattr(struct, name, value)
            except Exception as e:
                problems.append(f"{name}: {e}")
        if self.world is not None:
            try:
                self.world[0].use_fake_user = self.world[1]
            except Exception as e:
                problems.append(f"world fake user: {e}")
        objects = self.layer.objects
        for obj in objects:
            obj.select_set(obj.name in self.selected)
        objects.active = objects.get(self.active) if self.active else None
        return problems


# ---------------------------------------------------------------- the tool

def _row(obj, package_ids, attached):
    row = {"name": obj.name, "type": obj.type, "package_id": package_ids.get(obj.name),
           "parent": obj.parent.name if obj.parent else None}
    if obj.name in attached:  # sent without its figure and attached to the one already here (Bridge plan item 12.4)
        row["attached_to"] = attached[obj.name]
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


def importer_options(arguments, import_package):
    """The importer's options from the call, each default true. set_camera and set_world go only to an importer that
    takes them: before DazBlenderBridge 0.4.0 (its plan items 19.1, 19.2) it makes no cameras, lights or world and
    refuses the keywords."""
    takes = inspect.signature(import_package).parameters
    return {k: arguments.get(k, True) for k in IMPORT_OPTIONS if k in takes or k not in NEWER_OPTIONS}


def import_daz_package(call):
    a = call.arguments
    t0 = time.monotonic()
    folder = package_folder(a["manifest"])
    bridge = bridge_module()
    schema = importlib.import_module(bridge.__name__ + ".dbb_format.schema")
    manifest = read_manifest(folder, schema)
    edit.need_object_mode()

    options = importer_options(a, bridge.importer.import_package)
    context = bpy.context
    snapshot = Snapshot(context)
    try:
        report = bridge.importer.import_package(folder, context, **options)
        error = None if isinstance(report, dict) else TypeError(f"the importer returned {type(report).__name__}")
    except Exception as e:  # taken back below
        report, error = None, e
    if error is not None:
        problems = snapshot.restore()
        why = tools.clip(f"{type(error).__name__}: {error}", 1000)
        message = "DazBlenderBridge could not import the package: " + why
        if problems:
            message += "; could not put back: " + "; ".join(problems)
        elif updates(folder, manifest) and not isinstance(error, getattr(bridge.importer, "ImportError_", ())):
            # its checks (ImportError_) run before an update changes anything; anything else may come after
            message += ("; new data-blocks and the scene settings were put back, but the figures it updates may be "
                        "partly changed")
        else:
            message += "; nothing was changed"
        raise ToolError("failed", message)

    tools.push_undo(UNDO_NAME)
    made = snapshot.new_ids()
    generator = manifest.get("generator") if isinstance(manifest.get("generator"), dict) else {}
    objects = [b for b in made if isinstance(b, bpy.types.Object)]
    package_ids = {name: pid for kind in ("objects", "cameras", "lights")  # cameras, lights: DazBlenderBridge 0.4.0+
                   for pid, info in report.get(kind, {}).items()
                   for name in (info["objects"] if kind == "lights" else [info["object"]])}  # two-sided: two lights
    attached = {info["object"]: {"figure": info["attached_to"].get("figure"),
                                 "armature": info["attached_to"].get("armature")}
                for info in report.get("objects", {}).values() if isinstance(info.get("attached_to"), dict)}
    collections = [b.name for b in made if isinstance(b, bpy.types.Collection)
                   and b.name in context.scene.collection.children]
    rows = [_row(o, package_ids, attached) for o in objects[:MAX_ROWS]]
    warnings = [tools.clip(w, 300) for w in report.get("warnings", [])]
    sliders = sum(s.get("sliders", 0) for s in report.get("sliders", {}).values() if isinstance(s, dict))
    out = {"folder": folder, "format_version": manifest.get("format_version"),
           "bridge_version": bridge.exporter.PLUGIN_VERSION,
           "generator": {k: tools.clip(v) for k, v in generator.items()},
           "collections": collections, "objects": rows, "objects_total": len(objects),
           "materials": sum(isinstance(b, bpy.types.Material) for b in made),
           "images": sum(isinstance(b, bpy.types.Image) for b in made), "sliders": sliders,
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "scene_changes": report.get("scene", {}), "warnings": warnings[:MAX_WARNINGS],
           "warnings_total": len(warnings), "size_mb": folder_megabytes(folder),
           "seconds": round(time.monotonic() - t0, 2), "undo": None if bpy.app.background else UNDO_NAME}
    out.update(updated(report))
    return tools.reply(out)


# ---------------------------------------------------------------- export_to_daz (rule B14)

def inside(path, folder):
    try:
        return os.path.commonpath([os.path.normcase(path), os.path.normcase(folder)]) == os.path.normcase(folder)
    except ValueError:  # different drives
        return False


def content_folder(path):
    folder = tools.absolute(path, "content_dir")
    if not os.path.isdir(folder):
        raise invalid(f"the content directory {folder!r} does not exist")
    return folder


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
    if content_dir is not None and inside(folder, content_dir):
        raise invalid(f"the package folder {folder!r} is inside the content directory: Daz Studio would list it as "
                      "content; choose a folder outside it")
    return folder


def imported_package(mesh):
    value = mesh.get("dbb_package") if mesh is not None else None
    return os.path.normpath(value) if isinstance(value, str) and value else None


def shown(path, content_dir):
    """A path as the result gives it: relative to the content directory when inside it."""
    if inside(path, content_dir):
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
    the shape keys they drive), as DazBlenderBridge's did before its commit 048b389 (measured 2026-12-06, Blender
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
    """B14: "clothing" (`figure` given), "figure" (a figure's changes) or "cameras" (plan item 34: `cameras` without a
    figure's changes, a package of cameras only); options of another kind, and options that do not go together, are
    refused."""
    wear = "figure" in a
    if wear and "cameras" in a:
        raise invalid("cameras do not go with clothing (figure is given): send them in a call of their own, or with "
                      "the figure's shape_keys or pose")
    if "cameras" in a and not wear and not (a.get("shape_keys") or a.get("pose") or a.get("bake_detail")):
        wrong = [k for k in ("object", "replace") + FIGURE_OPTIONS + CLOTHING_OPTIONS
                 if k in a and k not in CAMERA_OPTIONS and a[k] is not False]
        if wrong:
            raise invalid(f"{', '.join(wrong)} do not apply to cameras alone: give shape_keys, pose: true or "
                          "bake_detail: true to send the figure with them")
        if not a.get("animation") and ("frame_start" in a or "frame_end" in a):
            raise invalid("frame_start and frame_end apply only with animation: true")
        if "folder" not in a:
            raise invalid("give folder (a new folder for the package): cameras alone have no import package to put "
                          "it next to")
        return "cameras"
    if "content_dir" not in a:
        raise invalid("give content_dir: a content directory the Daz server's get_app_info lists (cameras alone "
                      "need none)")
    wrong = [k for k in (FIGURE_OPTIONS if wear else CLOTHING_OPTIONS) if k in a]
    if wrong:
        raise invalid(f"{', '.join(wrong)} " + ("do not apply to clothing (figure is given)" if wear else
                                                 "apply only to clothing: give figure too"))
    if not a.get("animation") and ("frame_start" in a or "frame_end" in a):
        raise invalid("frame_start and frame_end apply only with animation: true")
    if a.get("animation") and not a.get("pose"):
        raise invalid("the animation is sent as the pose preset, one key per frame: give pose: true too")
    if not wear and not (a.get("shape_keys") or a.get("pose") or a.get("bake_detail")):
        raise invalid("nothing to send: give shape_keys, pose: true or bake_detail: true (or figure, to send a "
                      "Blender-made mesh as clothing, or cameras)")
    return "clothing" if wear else "figure"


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


def camera_support(exporter):
    """B14 (plan item 34): an exporter that sends no cameras (before DazBlenderBridge 0.4.0, its plan item 19.3: no
    plan_cameras, a plan_export without `cameras`) is refused before anything is planned."""
    if hasattr(exporter, "plan_cameras") and "cameras" in inspect.signature(exporter.plan_export).parameters:
        return
    raise ToolError("failed", "cameras need DazBlenderBridge 0.4.0 or later; its Blender extension here (version "
                              f"{tools.clip(getattr(exporter, 'PLUGIN_VERSION', '?'), 40)}) sends no cameras. The user "
                              "can install Ferry 0.4.0 or later, which installs DazBlenderBridge's Daz scripts and "
                              "Blender extension together, and try again.")


def clothing_options(plan_clothing, a, version):
    """B14: the keywords for plan_clothing from the call's smoothing, face_groups and content_type. A
    DazBlenderBridge whose plan_clothing does not take one that is given is refused; none given passes none, so the
    exporter's own defaults apply. `smoothing` false is none, true the exporter's default, an object that default with
    the given fields changed."""
    given = [k for k in NEWER_CLOTHING if k in a]
    takes = inspect.signature(plan_clothing).parameters
    missing = [k for k in given if k not in takes]
    if missing:
        raise ToolError("failed", f"{', '.join(missing)} need{'s' if len(missing) == 1 else ''} DazBlenderBridge "
                                  f"0.4.0 or later; its Blender extension here (version {tools.clip(version, 40)}) "
                                  "sends clothing with its own settings only. The user can install Ferry 0.4.0 or "
                                  "later, which installs DazBlenderBridge's Daz scripts and Blender extension "
                                  "together, and try again.")
    out = {k: a[k] for k in given if k != "smoothing"}
    smoothing = a.get("smoothing", True)
    if smoothing is False:
        out["smoothing"] = None
    elif isinstance(smoothing, dict):
        default = takes["smoothing"].default
        out["smoothing"] = dict(default if isinstance(default, dict) else {}, **smoothing)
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
    if asset.get("type") == "clothing":  # what DazBlenderBridge 0.4.0 writes (none before it: left out)
        row.update((k, asset[k]) for k in NEWER_CLOTHING if k in asset)
    return row


def shape_sent(exporter, obj, report):
    """B14 (plan item 33): the shape DazBlenderBridge 0.4.0's plan_export wrote into the package (its plan item 21.2c:
    the shape sliders that differ from what Daz sent) as the result's `shape`, or None when it wrote none, and the
    warnings of noting it: once the package is written its shape_sent notes on the figure's armature that Daz has that
    shape, so the next export does not send it again and Daz's pose updates for it are not refused. An exporter
    without shape_sent is not asked."""
    shape = report.get("shape") or {}
    if not shape.get("sliders"):
        return None, []
    sent = shape.get("sent") or {}
    out = {"sliders": shape["sliders"],
           "sent": {str(k): round(float(v), 4) for k, v in sorted(sent.items())[:MAX_ROWS]}}
    if not hasattr(exporter, "shape_sent"):
        return out, [f"DazBlenderBridge {tools.clip(getattr(exporter, 'PLUGIN_VERSION', '?'))} does not note the shape "
                     "it sent: the next export sends it again"]
    try:
        exporter.shape_sent(obj, report)
    except Exception as e:
        return out, [f"the shape went to Daz, but noting it on the armature failed ({type(e).__name__}: "
                     f"{tools.clip(e, 200)}): the next export sends it again"]
    return out, []


def export_to_daz(call):
    a = call.arguments
    t0 = time.monotonic()
    context = bpy.context
    scene = context.scene
    kind = export_kind(a)
    wear = kind == "clothing"
    content_dir = content_folder(a["content_dir"]) if "content_dir" in a else None
    cams = camera_objects(scene, a["cameras"]) if "cameras" in a else []
    if kind == "cameras":
        obj = None
    elif "object" in a:
        obj = tools.find_object(scene, a["object"])
    else:
        obj = context.view_layer.objects.active
        if obj is None:
            raise invalid("give object, or make an object active in Blender")
    figure = tools.find_object(scene, a["figure"]) if wear else None
    bridge = bridge_module()
    exporter = importlib.import_module(bridge.__name__ + ".exporter")
    clothing = importlib.import_module(bridge.__name__ + ".clothing")
    dson = importlib.import_module(bridge.__name__ + ".dbb_format.dson")
    if cams:
        camera_support(exporter)
    edit.need_object_mode()  # the exporter would switch modes itself; the other tools refuse instead

    # what the exporter raises for what it refuses (anything else is a failure of its own)
    expected = (exporter.ExportError_, clothing.ClothingError, dson.DsonError)

    def parts(o):
        try:
            return exporter.figure_parts(o)[0]
        except expected:
            return None

    report = {}
    try:
        rig = exporter.figure_parts(figure if wear else obj)[1] if kind != "cameras" else None
    except expected:
        rig = None
    pose = pose_of(rig)
    try:
        if kind == "cameras":  # B14 (plan item 34): no content directory, nothing written into one
            folder = package_target(a["folder"], None, "Cameras", content_dir)
            files, manifest = exporter.plan_cameras(context, cams, folder, report=report,
                                                    **{k: a[k] for k in CAMERA_OPTIONS if k in a})
            warnings = []
        elif wear:
            folder = package_target(a.get("folder"), imported_package(parts(figure)), obj.name, content_dir)
            files, manifest, warnings = clothing.plan_clothing(
                context, obj, figure, content_dir, folder, projection=a.get("projection", "figure"),
                save_asset=a.get("save_clothing", True),
                **clothing_options(clothing.plan_clothing, a, exporter.PLUGIN_VERSION))
        else:
            mesh = parts(obj)
            name = (mesh.get("dbb_label") or mesh.name) if mesh is not None else obj.name
            folder = package_target(a.get("folder"), imported_package(mesh), name, content_dir)
            options = {"shape_keys": tuple(a.get("shape_keys", ())), "export_pose": bool(a.get("pose", False)),
                       "bake_detail": bool(a.get("bake_detail", False)), "map_size": a.get("map_size", 2048),
                       "report": report}
            options.update((k, a[k]) for k in ("pose_name", "animation", "frame_start", "frame_end") if k in a)
            if cams:  # keyed over the pose's frames with animation
                options["cameras"] = cams
            files, manifest = exporter.plan_export(context, obj, content_dir, folder, **options)
            warnings = []
            if options["shape_keys"] and not options["bake_detail"] and mesh is not None:
                warnings += [f"{mesh.name}: what is sculpted on {m.name} above the base level is not sent (give "
                             "bake_detail: true)" for m in mesh.modifiers if m.type == "MULTIRES"]
            warnings += (report.get("shape") or {}).get("warnings", [])  # shape sliders a preset cannot name
            warnings += report.get("pose_warnings", [])
            warnings += report.get("bake", {}).get("warnings", [])
        warnings += report.get("camera_warnings", [])  # as DazBlenderBridge's own export adds them: last
    except expected as e:
        raise invalid(f"DazBlenderBridge refused: {tools.clip(e, 1000)}; nothing was written") from None
    except ToolError:
        raise
    except Exception as e:
        raise ToolError("failed", f"DazBlenderBridge could not prepare the export: {type(e).__name__}: "
                                  f"{tools.clip(e, 1000)}; nothing was written") from None
    finally:
        put_back(pose)

    # B14: files already in the content directory are overwritten only with replace (the package's own are new)
    assets = manifest.get("assets", [])
    targets = [path for path, _ in files if inside(path, content_dir)]
    for asset in assets:
        if asset.get("saved_path"):  # the clothing Daz Studio saves: its .duf and its data folder
            targets += [os.path.normpath(asset["saved_path"]),
                        os.path.join(content_dir, "data", AUTHOR, "Clothing", asset["name"])]
    existing = [p for p in dict.fromkeys(targets) if os.path.lexists(p)]
    if existing and not a.get("replace"):
        listed = ", ".join(shown(p, content_dir) for p in existing[:10])
        raise invalid(f"{len(existing)} of the files to write already exist in the content directory ({listed}); "
                      "nothing was written. Pass replace: true to overwrite them, or choose another shape key name, "
                      "pose_name or object name")
    try:
        exporter.write_export(files, manifest, folder)
    except Exception as e:
        raise ToolError("failed", f"DazBlenderBridge could not write the package: {type(e).__name__}: "
                                  f"{tools.clip(e, 1000)} (files it wrote may be in {folder}" +
                                  (f" and in {content_dir})" if content_dir is not None else ")")) from None
    shape, more = shape_sent(exporter, obj, report) if kind == "figure" else (None, [])
    warnings += more

    rows = [asset_row(asset, content_dir) for asset in assets[:MAX_ROWS]]
    warnings = [tools.clip(w, 300) for w in warnings if not (a.get("replace") and str(w).endswith(" is replaced"))]
    out = {"manifest": os.path.join(folder, "manifest.json").replace("\\", "/"), "folder": folder.replace("\\", "/"),
           "content_dir": content_dir.replace("\\", "/") if content_dir is not None else None,
           "format_version": manifest.get("format_version"), "bridge_version": bridge.exporter.PLUGIN_VERSION,
           "kind": kind, "object": obj.name if obj is not None else None,
           "figure": figure.name if figure is not None else None,
           "assets": rows, "assets_total": len(assets), "files_written": len(files),
           "replaced": [shown(p, content_dir) for p in existing[:20]], "replaced_total": len(existing),
           "sliders": report.get("sliders"),
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "warnings": warnings[:MAX_WARNINGS], "warnings_total": len(warnings),
           "seconds": round(time.monotonic() - t0, 2),
           "next": "Daz Studio: load_from_blender with this manifest" +
                   ("" if kind == "cameras" else " (the figure must be in Daz Studio's scene)")}
    if cams:  # B14 (plan item 34): the cameras that went, by the package id Daz Studio's result names them by
        sent = report.get("cameras") or []
        out["cameras"] = [{k: c.get(k) for k in ("id", "name", "label", "animated")} for c in sent[:MAX_ROWS]]
        out["cameras_total"] = len(sent)
    if "bake" in report:
        bake = report["bake"]
        out["bake"] = {"maps": len(bake.get("maps", [])), "level": bake.get("level"), "size": bake.get("size"),
                       "max_cm": round(float(bake.get("max_cm", 0.0)), 4), "seconds": bake.get("seconds")}
    if shape is not None:  # B14: the shape sliders that went (DazBlenderBridge 0.4.0)
        out["shape"] = shape
    return tools.reply(out)
