# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance 3: import one exchange package and write what the scene shows, so the extension the release
installer put into a profile can be compared point by point with the repository's (tests/accept_release.py).

    cargo xtask blender-run --version 5.3 tests/blender/import_dump.py -- --package <folder> --out <prefix>

With ROPEWAY_TEST_INSTALLED=1 (ROPEWAY_BLENDER_PROFILES) the installed extension is used, else the repository's. Writes
<prefix>.json (per mesh object: vertex count, materials, shape keys, offset into the .bin; the frames; whether the
preferences had the extension enabled at start; where the extension was loaded from) and <prefix>.bin (the evaluated
vertex positions, float32, at the scene's start and end frame).
"""

import array
import json
import os
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402


def main():
    args = _ext.script_args()
    work = os.path.join(_ext.ROOT, "work")
    out = os.path.abspath(args["out"])
    if os.path.commonpath([out, work]) != work:
        raise RuntimeError(f"--out must be under {work}")
    enabled_at_start = _ext.ENABLED_AT_START
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    report = importer.import_package(os.path.abspath(args["package"]), bpy.context)
    scene = bpy.context.scene
    frames = sorted({scene.frame_start, scene.frame_end})
    coords = array.array("f")
    objects = {}
    meshes = sorted((o for o in scene.objects if o.type == "MESH"), key=lambda o: o.name)
    for frame in frames:
        scene.frame_set(frame)
        depsgraph = bpy.context.evaluated_depsgraph_get()
        for obj in meshes:
            mesh = obj.evaluated_get(depsgraph).to_mesh()
            flat = [0.0] * (len(mesh.vertices) * 3)
            mesh.vertices.foreach_get("co", flat)
            entry = objects.setdefault(obj.name, {
                "vertices": len(obj.data.vertices),
                "materials": [s.material.name if s.material else None for s in obj.material_slots],
                "shape_keys": [k.name for k in obj.data.shape_keys.key_blocks] if obj.data.shape_keys else [],
                "offsets": {}})
            entry["offsets"][str(frame)] = [len(coords), len(flat)]
            coords.extend(flat)
            obj.evaluated_get(depsgraph).to_mesh_clear()
    with open(out + ".bin", "wb") as f:
        coords.tofile(f)
    module = sys.modules[_ext.MODULE]
    info = {"installed_mode": _ext.INSTALLED_MODE, "enabled_at_start": enabled_at_start,
            "loaded_from": os.path.dirname(module.__file__ or ""), "blender": bpy.app.version_string,
            "frames": frames, "objects": objects, "warnings": report.get("warnings", [])}
    with open(out + ".json", "w", encoding="utf-8") as f:
        json.dump(info, f, indent=1)
    ok = bool(objects) and (enabled_at_start or not _ext.INSTALLED_MODE)
    _ext.write_result(args["result"], {"ok": ok, "objects": len(objects), "values": len(coords),
                                       "enabled_at_start": enabled_at_start, "loaded_from": info["loaded_from"]})


main()
