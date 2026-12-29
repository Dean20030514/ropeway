# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tool export_file says whose shape keys the file does not hold (rule B16 of spec/SERVER.md, root plan item 108):
for each format, modifier and option below what it says is compared with what is in the file it wrote. Blender's
exporters drop them without a word.

Run: cargo xtask blender-run --version all tests/blender/test_ai_export_synth.py
No Daz content involved (a cube with an armature).
"""

import importlib
import json
import os
import sys
import tempfile
from types import SimpleNamespace

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)

KEY = "SmileKey"
# (modifier beside the Armature one, shown)
MODIFIERS = ((None, True), ("SUBSURF", True), ("SUBSURF", False), ("COLLISION", True), ("SMOOTH", True),
             ("TRIANGULATE", True))
OPTIONS = {
    ".fbx": ({}, {"use_mesh_modifiers": False}, {"use_subsurf": True}, {"object_types": ["MESH"]}),
    ".glb": ({}, {"export_apply": True}), ".gltf": ({},), ".usda": ({},), ".obj": ({},)}


def scene(modifier, shown):
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    arm = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    arm.data.edit_bones.new("root").tail = (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    cube.vertex_groups.new(name="root").add(range(8), 1.0, "REPLACE")
    cube.modifiers.new("Armature", "ARMATURE").object = arm
    cube.shape_key_add(name="Basis", from_mix=False)
    cube.shape_key_add(name=KEY, from_mix=False).data[0].co.z += 1
    if modifier:
        mod = cube.modifiers.new("Extra", modifier)
        mod.show_viewport = mod.show_render = shown
    return cube, arm


def main():
    args = _ext.script_args()
    _ext.install()
    addon_utils.enable("io_scene_fbx", default_set=True)
    addon_utils.enable("io_scene_gltf2", default_set=True)
    files = importlib.import_module(_ext.MODULE + ".ai.files")
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-ai-export-")

    def export(**a):
        return json.loads(files.export_file(SimpleNamespace(arguments=a, confirm=None))[0]["text"])

    said_and_lost = {}
    for ext, choices in OPTIONS.items():
        for modifier, shown in MODIFIERS:
            for options in choices:
                cube, arm = scene(modifier, shown)
                path = os.path.join(tmp, f"x{len(said_and_lost)}{ext}")
                out = export(file=path, objects=[cube.name, arm.name], options=options)
                with open(path, "rb") as fh:
                    lost = KEY.encode() not in fh.read()
                said = [n for n in out.get("notes", []) if "shape keys" in n and cube.name in n]
                if said:
                    info.setdefault("notes", {})[ext] = said
                said_and_lost[f"{ext} {modifier}{'' if shown else ' hidden'} {options}"] = [bool(said), lost]
    info["said_and_lost"] = said_and_lost
    checks["says_what_is_lost"] = all(said == lost for said, lost in said_and_lost.values())
    checks["some_of_each"] = {False, True} == {lost for _said, lost in said_and_lost.values()}

    # over a file that is there: the preview names them, for the form that asks the user
    cube, arm = scene(None, True)
    path = os.path.join(tmp, "over.obj")
    export(file=path, objects=[cube.name, arm.name])
    preview = export(file=path, objects=[cube.name, arm.name], replace=True)
    checks["preview_names_them"] = preview.get("needs_confirmation") is True and preview["shape_keys_lost"] == [cube.name] \
        and cube.name in preview["note"]

    plain, _arm = scene(None, True)
    plain.shape_key_clear()
    out = export(file=os.path.join(tmp, "plain.obj"), objects=[plain.name])
    checks["nothing_to_say"] = "notes" not in out

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
