"""import_daz_package (protocol/SPEC.md rule B13, plan item 5a): import a DazBlenderBridge exchange package with the
DazBlenderBridge extension's own importer, run by listen.py on Blender's main thread.

The importer is called directly and one undo step is pushed after it (tools.push_undo). The operators it runs add no
steps of their own: bpy.ops called from Python pushes none unless asked to. Wrapping the call in an operator of our
own with the UNDO flag was tried and dropped (measured 2026-12-06, Blender 5.3): run from the listener's timer, such
an operator around this importer, or DazBlenderBridge's own File > Import operator, crashed Blender in some sessions
(after the Bridge extension had been disabled and enabled again, or after an earlier undo push), while the direct call
and one push never did. A failed import takes back every data-block it made and the scene settings it changed, and
adds no undo step.
"""

import importlib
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
# the scene settings DazBlenderBridge's importer may change (its report's "scene"), put back when it fails
SCENE_SETTINGS = (("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"))
SKIP_DATA = {"window_managers", "workspaces", "screens", "scenes", "libraries"}  # never made by an import


def invalid(message):
    return ToolError("invalid_arguments", message)


def bridge_module():
    """DazBlenderBridge's extension module, which must be enabled in this Blender."""
    for key in bpy.context.preferences.addons.keys():
        if key == BRIDGE_ID or key.endswith("." + BRIDGE_ID):
            module = sys.modules.get(key)
            if module is not None and hasattr(module, "importer"):
                return module
    raise ToolError("failed", "DazBlenderBridge is not enabled in this Blender: import_daz_package uses its importer. "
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
            struct = getattr(scene, owner, None)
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

    context = bpy.context
    snapshot = Snapshot(context)
    try:
        report = bridge.importer.import_package(folder, context, apply_daz_pose=a.get("apply_daz_pose", True),
                                                subdivision=a.get("subdivision", True))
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
           "scene_changes": report.get("scene", {}), "warnings": warnings[:MAX_WARNINGS],
           "warnings_total": len(warnings), "size_mb": folder_megabytes(folder),
           "seconds": round(time.monotonic() - t0, 2), "undo": None if bpy.app.background else UNDO_NAME}
    return [text(json.dumps(out, ensure_ascii=False))]
