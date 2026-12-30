# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""export_file, save_file and delete_objects (spec/SERVER.md rules B16 to B18), run by listen.py on Blender's main
thread inside the context override of B2.

A call that would overwrite a file or delete objects is confirmed in two steps (rule S16): without the `_confirmed`
argument the tool checks everything and answers a preview with a fingerprint of what it would change, and changes
nothing; the server turns that into a one-time token. With `_confirmed` (the fingerprint the server kept), the tool
works out the same fingerprint again and refuses when it differs: the scene or the files changed since the preview.
"""

import hashlib
import json
import os
import shutil
import tempfile
import time

import bpy

from . import ToolError, edit, tools

clip, find_object, invalid = tools.clip, tools.find_object, tools.invalid

CONFIRMED = "_confirmed"  # = server.CONFIRMED
# B16: the file's extension picks the exporter: (operator, its "selected only" option)
EXPORTERS = {".fbx": ("export_scene.fbx", "use_selection"), ".glb": ("export_scene.gltf", "use_selection"),
             ".gltf": ("export_scene.gltf", "use_selection"), ".obj": ("wm.obj_export", "export_selected_objects"),
             ".usd": ("wm.usd_export", "selected_objects_only"), ".usda": ("wm.usd_export", "selected_objects_only"),
             ".usdc": ("wm.usd_export", "selected_objects_only"), ".usdz": ("wm.usd_export", "selected_objects_only")}
# options this tool sets itself, or that would write elsewhere, pick other objects, write several files or run
# another program
FIXED = {"filepath", "directory", "filename", "files", "check_existing", "use_selection", "export_selected_objects",
         "selected_objects_only", "use_visible", "use_renderable", "use_active_collection",
         "use_active_collection_with_nested", "use_active_scene", "collection", "batch_mode", "use_batch_own_dir",
         "export_format", "export_texture_dir", "export_use_gltfpack", "will_save_settings", "ui_tab",
         "overwrite_textures"}
IMAGE_FILES = (".png", ".jpg", ".jpeg", ".webp", ".ktx2", ".exr", ".hdr", ".tif", ".tiff", ".bmp", ".tga")
MAX_LISTED = 50
UNDO_NOTE = ("Undoing a deletion can crash Blender 5.2 and 5.3 in a file that was reopened (Blender bug #167406, "
             "not fixed in 5.2.6 or 5.3.1): save the file first if they may be wanted back.")


def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:32]


def confirm_gate(call, needed, now, preview):
    """S16 on the app's side: a preview reply when `needed` and the call is not confirmed yet, None to go on. A
    confirmed call whose `now` (what the preview's fingerprint was made of) changed since is refused."""
    mark = fingerprint(now)
    given = call.arguments.get(CONFIRMED)
    if given is not None and given != mark:
        raise ToolError("failed", "the scene or the files changed since the preview, so nothing was done: call "
                                  "again without confirm for a new preview")
    if needed and given is None:
        return tools.reply(dict(preview, needs_confirmation=True, fingerprint=mark))
    return None


def stat_of(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_size, st.st_mtime_ns]


def file_row(path):
    st = os.stat(path)
    return {"file": clip(path, tools.MAX_PATH), "size": st.st_size,
            "modified": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(st.st_mtime))}


def new_path(value, extensions, what="file"):
    """B16, B17: an absolute path without '..' in an existing folder, with one of `extensions`."""
    path = tools.absolute(value, what, tools.MAX_PATH)
    ext = os.path.splitext(value)[1].lower()
    if ext not in extensions:
        raise invalid(f"{what} must end in {', '.join(extensions)}")
    if not os.path.isdir(os.path.dirname(path)):
        raise invalid(f"the folder {clip(os.path.dirname(path), tools.MAX_PATH)!r} does not exist")
    if os.path.isdir(path):
        raise invalid(f"{clip(path, tools.MAX_PATH)!r} is a folder")
    return path, ext


def object_id(obj):
    return [obj.name, obj.session_uid]


# ---------------------------------------------------------------- save_file (B17)

def save_file(call):
    a = call.arguments
    current = bpy.data.filepath
    if "file" in a:
        path = new_path(a["file"], (".blend",))[0]
    elif current:
        path = current
    else:
        raise invalid("the file has never been saved: give file")
    copy = a.get("copy", False)
    is_open = bool(current) and os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(current))
    exists = os.path.lexists(path)
    backup = bpy.context.preferences.filepaths.save_version > 0
    preview = {"tool": "save_file", "will_overwrite": file_row(path) if exists else None, "open_file": is_open,
               "unsaved_changes": bpy.data.is_dirty,
               "backup": clip(path + "1", tools.MAX_PATH) if exists and backup else None}
    gated = confirm_gate(call, exists, {"file": path, "stat": stat_of(path), "current": current, "copy": copy},
                         preview)
    if gated is not None:
        return gated
    start = time.monotonic()
    try:
        result = bpy.ops.wm.save_as_mainfile(filepath=path, copy=copy, check_existing=False)
    except RuntimeError as e:
        raise ToolError("failed", f"Blender did not save {clip(path, tools.MAX_PATH)!r}: {e}") from None
    if "FINISHED" not in result or not os.path.isfile(path):
        raise ToolError("failed", f"Blender did not save {clip(path, tools.MAX_PATH)!r} ({', '.join(result)})")
    out = {"file": clip(path, tools.MAX_PATH), "size": os.path.getsize(path), "overwritten": exists, "copy": copy,
           "open_file": clip(bpy.data.filepath, tools.MAX_PATH),
           "backup": clip(path + "1", tools.MAX_PATH) if exists and os.path.isfile(path + "1") else None,
           "seconds": round(time.monotonic() - start, 2)}
    return tools.reply(out)


# ---------------------------------------------------------------- export_file (B16)

def operator(name):
    module, op = name.split(".")
    return getattr(getattr(bpy.ops, module), op)


def check_options(op_name, options):
    """B16: options are the exporter's own settable properties (booleans, numbers, enums), checked against its RNA."""
    props = operator(op_name).get_rna_type().properties
    usable = sorted(p.identifier for p in props if p.identifier not in FIXED and p.identifier != "rna_type"
                    and not p.identifier.startswith("filter_") and not p.is_hidden
                    and p.type in {"BOOLEAN", "INT", "FLOAT", "ENUM"} and not getattr(p, "is_array", False))
    problems = []
    for name, value in options.items():
        p = props.get(name)
        if p is None or name == "rna_type":
            problems.append(f"{name}: not an option of {op_name}")
        elif name not in usable:
            problems.append(f"{name}: not accepted (paths, names and what this tool sets are refused)")
        elif p.type == "BOOLEAN":
            if not isinstance(value, bool):
                problems.append(f"{name}: must be true or false")
        elif p.type in {"INT", "FLOAT"}:
            kinds = (int,) if p.type == "INT" else (int, float)
            if isinstance(value, bool) or not isinstance(value, kinds):
                problems.append(f"{name}: must be {'an integer' if p.type == 'INT' else 'a number'}")
            elif not p.hard_min <= value <= p.hard_max:
                problems.append(f"{name}: must be from {p.hard_min} to {p.hard_max}")
        else:
            items = [i.identifier for i in p.enum_items]
            values = value if p.is_enum_flag and isinstance(value, list) else [value]
            if (p.is_enum_flag and not isinstance(value, list)) or any(v not in items for v in values):
                problems.append(f"{name}: must be {'a list of ' if p.is_enum_flag else 'one of '}{items}")
    if problems:
        raise invalid("; ".join(problems) + f". Options of {op_name}: " + clip(", ".join(usable), 2000))
    return {k: (set(v) if isinstance(v, list) else v) for k, v in options.items()}


def export_objects(scene, layer, names, with_children):
    """B16: the named objects (else the visible selected ones) and their visible children; exporters leave hidden
    objects out even when selected, so a named hidden one is refused and hidden children are only reported."""
    if names:
        found = []
        for name in names:
            obj = find_object(scene, name)
            if obj not in found:
                found.append(obj)
        outside = [o.name for o in found if o.name not in layer.objects]
        if outside:
            raise invalid(f"not in view layer {layer.name!r} (its collection is excluded): {', '.join(outside[:10])}")
        hidden = [o.name for o in found if not o.visible_get(view_layer=layer)]
        if hidden:
            raise invalid(f"hidden, so exporters leave them out: {', '.join(hidden[:10])} (show them first, e.g. "
                          "set_properties hide false)")
    else:
        found = [o for o in layer.objects if o.select_get() and o.visible_get(view_layer=layer)]
        if not found:
            raise invalid("nothing visible is selected: give objects")
    skipped = []
    if with_children:
        for obj in list(found):
            for child in obj.children_recursive:
                if child in found or child in skipped:
                    continue
                if child.name in layer.objects and child.visible_get(view_layer=layer):
                    found.append(child)
                else:
                    skipped.append(child)
    return found, [o.name for o in skipped]


def select_only(layer, objects):
    for obj in layer.objects:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    unselectable = [o.name for o in objects if not o.select_get()]
    if unselectable:
        raise invalid(f"cannot be selected, so not exported (hidden or not selectable?): "
                      f"{', '.join(unselectable[:10])}")


def listing(folder):
    """{relative path: [size, mtime_ns]} of the files in `folder` and its `textures` folder (USD's)."""
    out = {}
    for base in (folder, os.path.join(folder, "textures")):
        if not os.path.isdir(base):
            continue
        for entry in os.scandir(base):
            if entry.is_file():
                st = entry.stat()
                out[os.path.relpath(entry.path, folder)] = [st.st_size, st.st_mtime_ns]
    return out


def run_exporter(op_name, select_option, path, ext, options):
    kwargs: dict = dict(options, filepath=path, check_existing=False, **{select_option: True})
    if op_name == "export_scene.gltf":
        kwargs["export_format"] = "GLB" if ext == ".glb" else "GLTF_SEPARATE"
    try:
        result = operator(op_name)(**kwargs)
    except RuntimeError as e:
        raise ToolError("failed", f"the exporter failed: {clip(str(e), 1000)}") from None
    if "FINISHED" not in result:
        raise ToolError("failed", f"the exporter did not finish ({', '.join(result)})")


def planned_files(op_name, select_option, path, ext, options):
    """B16: the files an export writes that may already exist (USD never overwrites its textures; .usdz, .glb and FBX
    are one file). A .gltf's textures go next to it under names known only by exporting: when that folder has image
    files, a trial export into a temporary folder names them."""
    stem = os.path.splitext(path)[0]
    files = [path]
    if ext == ".obj" and options.get("export_materials", True):
        files.append(stem + ".mtl")
    if ext == ".gltf":
        files.append(stem + ".bin")
        folder = os.path.dirname(path)
        writes_images = (options.get("export_image_format", "AUTO") != "NONE"
                         and not options.get("export_keep_originals", False)
                         and options.get("export_materials", "EXPORT") == "EXPORT")
        if writes_images and any(n.lower().endswith(IMAGE_FILES) for n in os.listdir(folder)):
            trial = tempfile.mkdtemp(prefix="dbmcp-export-")
            try:
                run_exporter(op_name, select_option, os.path.join(trial, os.path.basename(path)), ext, options)
                files += [os.path.join(folder, n) for n in os.listdir(trial)
                          if os.path.join(folder, n) not in files]
            finally:
                shutil.rmtree(trial, ignore_errors=True)
    return files


def lost_shape_keys(objects, ext, op_name, options):
    """B16: the meshes whose shape keys the file will not hold and a note on them, or None: the exporters drop them silently.
    Measured on 5.2 and 5.3: FBX when it applies any modifier (an Armature modifier becomes a skin instead), glTF when
    the modifiers it applies change the mesh's vertices, .obj always, USD never."""
    props = operator(op_name).get_rna_type().properties

    def on(name):
        p = props[name]
        return options.get(name, p.default_flag if p.type == "ENUM" and p.is_enum_flag else p.default)

    def fbx(obj):
        mods = [m for m in obj.modifiers if (m.show_render or m.show_viewport)
                and not (m.type == "ARMATURE" and "ARMATURE" in on("object_types"))]
        if on("use_subsurf"):  # one of these is written as a subdivision instead
            own = [m for m in mods if m.type == "SUBSURF" and m.subdivision_type == "CATMULL_CLARK"]
            mods = [m for m in mods if m not in own[:1]]
        return bool(mods)

    def gltf(obj):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        ev = obj.evaluated_get(depsgraph)
        try:
            return ev.to_mesh(preserve_all_data_layers=True, depsgraph=depsgraph).shape_keys is None
        finally:
            ev.to_mesh_clear()

    drops, how = None, None
    if ext == ".obj":
        drops = lambda _obj: True  # noqa: E731
    elif ext == ".fbx" and on("use_mesh_modifiers"):
        drops, how = fbx, "use_mesh_modifiers"
    elif op_name == "export_scene.gltf" and on("export_apply"):
        drops, how = gltf, "export_apply"
    lost = [o.name for o in objects if drops and o.type == "MESH" and o.data.shape_keys
            and len(o.data.shape_keys.key_blocks) > 1 and drops(o)]
    if not lost:
        return None
    names = ", ".join(lost[:10]) + (f" and {len(lost) - 10} more" if len(lost) > 10 else "")
    return lost, f"the file does not hold the shape keys of {names}: " + (
        f"applying modifiers drops them ({how} false keeps them and leaves the modifiers out)" if how else
        "an .obj has none")


def export_file(call):
    a = call.arguments
    path, ext = new_path(a["file"], tuple(EXPORTERS))
    op_name, select_option = EXPORTERS[ext]
    options = check_options(op_name, a.get("options", {}))
    if options.get("path_mode") == "COPY" and not (ext == ".fbx" and options.get("embed_textures")):
        raise invalid("path_mode COPY copies textures next to the file, which this tool does not allow (FBX: with "
                      "embed_textures they go inside it)")
    scene, layer = bpy.context.scene, bpy.context.view_layer
    objects, skipped = export_objects(scene, layer, a.get("objects"), a.get("include_children", True))
    selected = {o.as_pointer() for o in layer.objects if o.select_get()}
    active = layer.objects.active
    try:
        select_only(layer, objects)
        files = planned_files(op_name, select_option, path, ext, options)
        existing = [f for f in files if os.path.lexists(f)]
        if existing and not a.get("replace", False):
            raise invalid("these files exist (give replace to overwrite them, after a preview): "
                          + ", ".join(clip(f, tools.MAX_PATH) for f in existing[:10]))
        names = [o.name for o in objects]
        preview = {"tool": "export_file", "file": clip(path, tools.MAX_PATH), "objects": names[:MAX_LISTED],
                   "object_count": len(names), "will_overwrite": [file_row(f) for f in existing[:20]],
                   "overwrite_count": len(existing)}
        lost, lost_note = lost_shape_keys(objects, ext, op_name, options) or ([], None)
        if lost:
            preview.update(note=lost_note, shape_keys_lost=[clip(n) for n in lost[:MAX_LISTED]])  # the form lists them
        now = {"files": {f: stat_of(f) for f in files}, "objects": [object_id(o) for o in objects],
               "options": a.get("options", {}), "file": path}
        gated = confirm_gate(call, bool(existing), now, preview)
        if gated is not None:
            return gated
        folder = os.path.dirname(path)
        before = listing(folder)
        start = time.monotonic()
        run_exporter(op_name, select_option, path, ext, options)
        seconds = round(time.monotonic() - start, 2)
        after = listing(folder)
    finally:
        for obj in layer.objects:
            obj.select_set(obj.as_pointer() in selected)
        layer.objects.active = active
    written = sorted(n for n, st in after.items() if before.get(n) != st)
    out = {"file": clip(path, tools.MAX_PATH), "format": ext[1:], "exporter": op_name, "objects": names[:MAX_LISTED],
           "object_count": len(names), "written": [{"file": n, "size": after[n][0]} for n in written[:MAX_LISTED]],
           "written_count": len(written), "overwritten": [n for n in written if n in before][:MAX_LISTED],
           "seconds": seconds}
    notes = []
    if lost_note:
        notes.append(lost_note)
    if skipped:
        notes.append("hidden children were not exported: " + ", ".join(skipped[:10]))
    kept = sorted(n for n in after if n.startswith("textures" + os.sep) and n not in written and n in before)
    if ext in (".usd", ".usda", ".usdc") and kept:
        notes.append("textures that already existed in textures/ were kept, not rewritten: " + ", ".join(kept[:10]))
    if notes:
        out["notes"] = notes
    return tools.reply(out)


# ---------------------------------------------------------------- delete_objects (B18)

def pointers_to(owner, doomed):
    """Names of `owner`'s object pointer properties (a modifier's, a constraint's) that point at a doomed object."""
    found = []
    for p in owner.bl_rna.properties:
        if p.type == "POINTER" and getattr(p.fixed_type, "identifier", "") == "Object":
            target = getattr(owner, p.identifier, None)
            if target is not None and target.as_pointer() in doomed:
                found.append(target.name)
    return found


def delete_objects(call):
    a = call.arguments
    edit.need_object_mode()
    scene = bpy.context.scene
    targets = []
    for name in a["objects"]:
        obj = find_object(scene, name)
        edit.editable(obj, f"object {obj.name!r}")
        if obj not in targets:
            targets.append(obj)
    with_children = a.get("include_children", True)
    doomed = list(targets)
    if with_children:
        for obj in targets:
            for child in obj.children_recursive:
                if child not in doomed:
                    edit.editable(child, f"child {child.name!r} of {obj.name!r}")
                    doomed.append(child)
    gone = {o.as_pointer() for o in doomed}
    kept_children = [c for o in doomed for c in o.children if c.as_pointer() not in gone]
    unused = []
    for data in {o.data for o in doomed if o.data is not None}:
        users = sum(1 for o in doomed if o.data == data)
        if data.users <= users:  # a fake user, with which the saved file keeps the data, counts among them
            unused.append(f"{type(data).__name__} {data.name}")
    affected = []
    for obj in bpy.data.objects:
        if obj.as_pointer() in gone:
            continue
        found = [({"modifier": m.name}, m) for m in obj.modifiers]
        found += [({"constraint": c.name}, c) for c in obj.constraints]
        if obj.pose is not None:
            found += [({"bone": b.name, "constraint": c.name}, c) for b in obj.pose.bones for c in b.constraints]
        for row, owner in found:
            names = pointers_to(owner, gone)
            if names:
                affected.append({"object": obj.name, **row, "points_at": names})
    others = sorted({s.name for o in doomed for s in o.users_scene if s != scene})
    rows = [{"name": o.name, "type": o.type, "parent": o.parent.name if o.parent else None} for o in doomed]
    lists = {"children_kept": [c.name for c in kept_children], "data_left_unused": sorted(unused), "affected": affected}
    preview = {"tool": "delete_objects", "will_delete": rows[:MAX_LISTED], "count": len(rows),
               **{key: items[:MAX_LISTED] for key, items in lists.items()},
               **{f"{key}_total": len(items) for key, items in lists.items() if len(items) > MAX_LISTED},
               "scene_camera": scene.camera is not None and scene.camera.as_pointer() in gone,
               "also_in_scenes": others, "note": UNDO_NOTE}
    now = {"file": bpy.data.filepath, "scene": scene.name, "doomed": [object_id(o) for o in doomed],
           "kept": [object_id(c) for c in kept_children]}
    gated = confirm_gate(call, True, now, preview)
    if gated is not None:
        return gated
    for child in kept_children:  # they stay where they are in the world
        world = child.matrix_world.copy()
        child.parent = None
        child.matrix_world = world
    deleted = []
    for obj in reversed(doomed):  # children first
        name = obj.name
        try:
            bpy.data.objects.remove(obj, do_unlink=True)
        except Exception as e:
            raise ToolError("failed", f"deleting {name!r} failed after {len(deleted)} were deleted "
                                      f"({', '.join(deleted[:10])}): {e}; Blender's undo may bring them back") from None
        deleted.append(name)
    out = dict(preview, deleted=list(reversed(deleted))[:MAX_LISTED], count=len(deleted))
    for key in ("tool", "will_delete"):
        out.pop(key)
    return edit.done("delete_objects", out)
