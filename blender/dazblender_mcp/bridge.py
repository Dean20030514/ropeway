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
"""

import importlib
import inspect
import json
import os
import sys
import time

import bpy

from . import edit, tools
from .dbmcp.mailbox import ToolError, text

UNDO_NAME = "DazBlenderMCP import_daz_package"
BRIDGE_ID = "dbb_bridge"  # DazBlenderBridge's extension id (its module is bl_ext.<repository>.dbb_bridge)
MAX_ROWS = 50
MAX_WARNINGS = 20
# export_to_daz (the server's catalog offers the same lists: tests/test_blender_ext.py compares them)
MAP_SIZES = (512, 1024, 2048, 4096)  # DazBlenderBridge's bake.SIZES
PROJECTIONS = ("figure", "bodysuit_loose", "bodysuit_tight", "dress_loose", "dress_tight", "footwear", "long_gloves")
FIGURE_OPTIONS = ("shape_keys", "pose", "pose_name", "bake_detail", "map_size", "animation", "frame_start",
                  "frame_end")
# the exporter's options from DazBlenderBridge's plan item 10.2 (its commit b5fbaac) on, passed only when asked for
EXPORT_ANIMATION_OPTIONS = ("animation", "frame_start", "frame_end")
CLOTHING_OPTIONS = ("projection", "save_clothing")
AUTHOR = "DazBlenderBridge"  # the exporter's default author: the folder its files go to under the content directory
# the scene settings DazBlenderBridge's importer may change (its report's "scene"), put back when it fails: (the
# scene's struct, or "" for the scene itself, name). The timeline (exchange format 0.10) goes back start before end:
# Blender moves the end up to a start set past it, and the start down to an end set before it
SCENE_SETTINGS = (("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"),
                  ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"))
# the importer's options from exchange format 0.10 on, passed only to an importer that has them (an older one cannot
# read a package with animation)
ANIMATION_OPTIONS = ("animation", "set_timeline")
SKIP_DATA = {"window_managers", "workspaces", "screens", "scenes", "libraries"}  # never made by an import


def invalid(message):
    return ToolError("invalid_arguments", message)


def _parameters(func):
    """The names a DazBlenderBridge function takes: its options grow from version to version."""
    try:
        return inspect.signature(func).parameters
    except (TypeError, ValueError):
        return {}


def bridge_module():
    """DazBlenderBridge's extension module, which must be enabled in this Blender."""
    for key in bpy.context.preferences.addons.keys():
        if key == BRIDGE_ID or key.endswith("." + BRIDGE_ID):
            module = sys.modules.get(key)
            if module is not None and hasattr(module, "importer"):
                return module
    raise ToolError("failed", "DazBlenderBridge is not enabled in this Blender: import_daz_package and export_to_daz "
                              "use its importer and exporter. "
                              "The user can install and enable the DazBlenderBridge extension (Edit > Preferences > "
                              "Get Extensions or Add-ons) and try again.")


def package_folder(path):
    """B13: an absolute path of a package's manifest.json, or of the folder that holds it."""
    if not os.path.isabs(path):
        raise invalid(f"manifest must be an absolute path: {path!r}")
    if ".." in path.replace("\\", "/").split("/"):
        raise invalid("manifest must not contain '..'")
    path = os.path.normpath(path)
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
        objects = self.layer.objects
        for obj in objects:
            obj.select_set(obj.name in self.selected)
        objects.active = objects.get(self.active) if self.active else None
        return problems


# ---------------------------------------------------------------- the tool

def _row(obj, package_ids):
    row = {"name": obj.name, "type": obj.type, "package_id": package_ids.get(obj.name),
           "parent": obj.parent.name if obj.parent else None}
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
    bridge = bridge_module()
    schema = importlib.import_module(bridge.__name__ + ".dbb_format.schema")
    manifest = read_manifest(folder, schema)
    edit.need_object_mode()

    options = {"apply_daz_pose": a.get("apply_daz_pose", True), "subdivision": a.get("subdivision", True)}
    known = _parameters(bridge.importer.import_package)
    options.update((k, a.get(k, True)) for k in ANIMATION_OPTIONS if k in known)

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
        else:
            message += "; nothing was changed"
        raise ToolError("failed", message)

    tools.push_undo(UNDO_NAME)
    made = snapshot.new_ids()
    generator = manifest.get("generator") if isinstance(manifest.get("generator"), dict) else {}
    objects = [b for b in made if isinstance(b, bpy.types.Object)]
    package_ids = {info["object"]: pid for pid, info in report.get("objects", {}).items()}
    collections = [b.name for b in made if isinstance(b, bpy.types.Collection)
                   and b.name in context.scene.collection.children]
    rows = [_row(o, package_ids) for o in objects[:MAX_ROWS]]
    warnings = [tools.clip(w, 300) for w in report.get("warnings", [])]
    sliders = sum(s.get("sliders", 0) for s in report.get("sliders", {}).values() if isinstance(s, dict))
    out = {"folder": folder, "format_version": manifest.get("format_version"),
           "generator": {k: tools.clip(v) for k, v in generator.items()},
           "collections": collections, "objects": rows, "objects_total": len(objects),
           "materials": sum(isinstance(b, bpy.types.Material) for b in made),
           "images": sum(isinstance(b, bpy.types.Image) for b in made), "sliders": sliders,
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "scene_changes": report.get("scene", {}), "warnings": warnings[:MAX_WARNINGS],
           "warnings_total": len(warnings), "size_mb": folder_megabytes(folder),
           "seconds": round(time.monotonic() - t0, 2), "undo": None if bpy.app.background else UNDO_NAME}
    return [text(json.dumps(out, ensure_ascii=False))]


# ---------------------------------------------------------------- export_to_daz (rule B14)

def absolute(path, what):
    """An absolute path without '..', normalized."""
    if not os.path.isabs(path):
        raise invalid(f"{what} must be an absolute path: {path!r}")
    if ".." in path.replace("\\", "/").split("/"):
        raise invalid(f"{what} must not contain '..'")
    return os.path.normpath(path)


def inside(path, folder):
    try:
        return os.path.commonpath([os.path.normcase(path), os.path.normcase(folder)]) == os.path.normcase(folder)
    except ValueError:  # different drives
        return False


def content_folder(path):
    folder = absolute(path, "content_dir")
    if not os.path.isdir(folder):
        raise invalid(f"the content directory {folder!r} does not exist")
    return folder


def package_target(spec, imported_from, name, content_dir):
    """B14: `folder`, a new folder in an existing one or an empty folder; by default to-daz/<name>-<time> in the
    package the figure was imported from. Never inside the content directory."""
    if spec is not None:
        folder = absolute(spec, "folder")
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
        base = os.path.join(imported_from, "to-daz", f"{clean}-{time.strftime('%Y%m%d-%H%M%S')}")
        folder, n = base, 2
        while os.path.lexists(folder):
            folder, n = f"{base}-{n}", n + 1
    if inside(folder, content_dir):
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
    """B14: DazBlenderBridge's bake before its commit d3a0111 put the pose back through each bone's matrix, which
    rounds the last digits of the channels it decomposes again (and of the shape keys they drive; measured 2026-12-06,
    Blender 5.2.5 and 5.3.0); from d3a0111 on it keeps the channels themselves. Either way the channels go back exactly
    as they were, whichever version the user has."""
    changed = False
    for pb, values in saved:
        for channel, value in zip(POSE_CHANNELS, values):
            if tuple(getattr(pb, channel)) != value:
                setattr(pb, channel, value)
                changed = True
    if changed:
        bpy.context.view_layer.update()


def export_to_daz(call):
    a = call.arguments
    t0 = time.monotonic()
    context = bpy.context
    scene = context.scene
    content_dir = content_folder(a["content_dir"])
    wear = "figure" in a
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
                      "Blender-made mesh as clothing)")
    if "object" in a:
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
    edit.need_object_mode()  # the exporter would switch modes itself; the other tools refuse instead

    # what the exporter raises for what it refuses (anything else is a failure of its own)
    expected: tuple[type[BaseException], ...] = tuple(
        e for e in (getattr(exporter, "ExportError_", None), getattr(clothing, "ClothingError", None),
                    getattr(dson, "DsonError", None)) if isinstance(e, type) and issubclass(e, BaseException))

    def parts(o):
        try:
            return exporter.figure_parts(o)[0]
        except expected:
            return None

    report = {}
    try:
        rig = exporter.figure_parts(figure if wear else obj)[1]
    except expected:
        rig = None
    pose = pose_of(rig)
    try:
        if wear:
            folder = package_target(a.get("folder"), imported_package(parts(figure)), obj.name, content_dir)
            files, manifest, warnings = clothing.plan_clothing(
                context, obj, figure, content_dir, folder, projection=a.get("projection", "figure"),
                save_asset=a.get("save_clothing", True))
        else:
            mesh = parts(obj)
            name = (mesh.get("dbb_label") or mesh.name) if mesh is not None else obj.name
            folder = package_target(a.get("folder"), imported_package(mesh), name, content_dir)
            options = {"shape_keys": tuple(a.get("shape_keys", ())), "export_pose": bool(a.get("pose", False)),
                       "bake_detail": bool(a.get("bake_detail", False)), "map_size": a.get("map_size", 2048),
                       "report": report}
            if "pose_name" in a:
                options["pose_name"] = a["pose_name"]
            if a.get("animation"):
                if not set(EXPORT_ANIMATION_OPTIONS) <= set(_parameters(exporter.plan_export)):
                    raise ToolError("failed", "animation needs DazBlenderBridge's plan item 10.2 (its commit b5fbaac) "
                                              "or later: update its Blender extension and Daz scripts together; "
                                              "nothing was written")
                options.update((k, a[k]) for k in EXPORT_ANIMATION_OPTIONS if k in a)
            files, manifest = exporter.plan_export(context, obj, content_dir, folder, **options)
            warnings = []
            if options["shape_keys"] and not options["bake_detail"] and mesh is not None:
                warnings += [f"{mesh.name}: what is sculpted on {m.name} above the base level is not sent (give "
                             "bake_detail: true)" for m in mesh.modifiers if m.type == "MULTIRES"]
            warnings += report.get("pose_warnings", [])
            warnings += report.get("bake", {}).get("warnings", [])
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
                                  f"{tools.clip(e, 1000)} (files it wrote may be in {folder} and in "
                                  f"{content_dir})") from None

    rows = []
    for asset in assets[:MAX_ROWS]:
        row = {"type": asset.get("type"), "name": asset.get("name"), "target": asset.get("target_label"),
               "file": shown(asset.get("path", ""), content_dir)}
        if asset.get("type") == "morph":
            row["value"] = asset.get("value")
        if asset.get("saved_path"):
            row["saved_path"] = shown(asset["saved_path"], content_dir)
        if asset.get("type") == "displacement":
            row["material"] = asset.get("material")
        rows.append(row)
    warnings = [tools.clip(w, 300) for w in warnings if not (a.get("replace") and str(w).endswith(" is replaced"))]
    out = {"manifest": os.path.join(folder, "manifest.json").replace("\\", "/"), "folder": folder.replace("\\", "/"),
           "content_dir": content_dir.replace("\\", "/"), "format_version": manifest.get("format_version"),
           "kind": "clothing" if wear else "figure", "object": obj.name, "figure": figure.name if figure is not None else None,
           "assets": rows, "assets_total": len(assets), "files_written": len(files),
           "replaced": [shown(p, content_dir) for p in existing[:20]], "replaced_total": len(existing),
           "sliders": report.get("sliders"),
           "animation": report.get("animation") if isinstance(report.get("animation"), dict) else None,
           "warnings": warnings[:MAX_WARNINGS], "warnings_total": len(warnings),
           "seconds": round(time.monotonic() - t0, 2),
           "next": "Daz Studio: load_from_blender with this manifest (the figure must be in Daz Studio's scene)"}
    if "bake" in report:
        bake = report["bake"]
        out["bake"] = {"maps": len(bake.get("maps", [])), "level": bake.get("level"), "size": bake.get("size"),
                       "max_cm": round(float(bake.get("max_cm", 0.0)), 4), "seconds": bake.get("seconds")}
    return [text(json.dumps(out, ensure_ascii=False))]
