# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 17.1 on generated data: every material reads the UV set its "UV Set" property names.

- Two sets: the figure's Skin reads "Default", its Cap reads "Second" (other coordinates and seams, in u 2-3): both UV
  maps are made with the package's corners, each material's textures get a UV Map node for its own set, and the bake's
  corner UVs (bake._evaluate) are each material's own set's, so a displacement map lands in the set Daz reads it with.
- A material naming a set the mesh lacks warns once and falls back to the active UV map.
- Ten sets: Blender keeps 8 (the active one, then those the most faces read), warns about the others, and the
  materials reading kept sets still get their UV Map nodes. Before 17.1 the ninth uv_layers.new() returned None and the
  import failed.

Run: cargo xtask blender-run --version all tests/blender/test_uvsets_synth.py
"""

import copy
import importlib
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

SHIFT_U = 2.0


def write_png(path, rgba, size=8):
    img = bpy.data.images.new(os.path.basename(path), size, size, alpha=True)
    img.pixels.foreach_set(list(rgba) * (size * size))
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def shifted(uvset, name, du):
    s = copy.deepcopy(uvset)
    s["name"] = name
    s["coords"] = [[u + du, v] for u, v in s["coords"]]
    return s


def split(uvset, name, du):
    """Every corner its own coordinate (other seams than `uvset`'s shared ones), shifted by du in u and shrunk."""
    coords, faces = [], []
    for f in uvset["face_indices"]:
        faces.append(list(range(len(coords), len(coords) + len(f))))
        coords += [[du + 0.25 + 0.5 * uvset["coords"][k][0], 0.25 + 0.5 * uvset["coords"][k][1]] for k in f]
    return {"name": name, "coords": coords, "face_indices": faces}


def figure_package(folder, texture, sets, reads, extra_materials=()):
    """The cube figure with UV sets `sets` (the first is its Default) and material i reading reads[i]."""
    manifest, objects = synth.cube_figure_package()
    fig = objects["CubeFigure"]
    fig["mesh"]["uv_sets"] = sets
    fig["mesh"]["active_uv_set"] = sets[0]["name"]
    for mat, name in zip(fig["materials"], reads):
        mat["properties"]["Base Color"] = {"value": [1.0, 1.0, 1.0], "image": texture}
        mat["properties"]["UV Set"] = {"value": name, "image": None}
    fig["materials"] += list(extra_materials)
    package.write_package(folder, manifest, objects)
    return fig


def uv_map_nodes(mat):
    return sorted(n.uv_map for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeUVMap")


def main():
    args = _ext.script_args()
    importer = _ext.install()
    bake = importlib.import_module(_ext.MODULE + ".bake")
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        texture = os.path.join(tmp, "base.png").replace("\\", "/")
        write_png(texture, (0.8, 0.5, 0.4, 1.0))

        # -- two sets, one per material, and a material naming a set the mesh lacks
        default = synth._uv_set("Default", synth.cube_figure()["mesh"]["faces"])
        second = split(default, "Second", SHIFT_U)
        patch = {"name": "Patch", "shader": "Iray Uber", "properties": {
            "Base Color": {"value": [1.0, 1.0, 1.0], "image": texture}, "UV Set": {"value": "Gone", "image": None}}}
        fig = figure_package(os.path.join(tmp, "two"), texture, [default, second], ["Default", "Second"], [patch])
        report = importer.import_package(os.path.join(tmp, "two"), bpy.context)
        obj = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        me = obj.data
        layers = [u.name for u in me.uv_layers]
        info["layers"] = layers
        checks["both_uv_maps"] = layers == ["Default", "Second"]
        checks["active_is_default"] = me.uv_layers.active.name == "Default" and me.uv_layers["Default"].active_render
        want = [second["coords"][k] for f in second["face_indices"] for k in f]
        got = [tuple(d.vector) for d in me.uv_layers["Second"].uv]
        checks["second_corners"] = len(got) == len(want) and all(
            abs(a - b) < 1e-6 for g, w in zip(got, want) for a, b in zip(g, w))
        mats = {m["dbb_material"]: m for m in me.materials}
        info["uv_map_nodes"] = {k: uv_map_nodes(m) for k, m in mats.items()}
        checks["skin_reads_default"] = uv_map_nodes(mats["Skin"]) == ["Default"]
        checks["cap_reads_second"] = uv_map_nodes(mats["Cap"]) == ["Second"]
        checks["patch_has_no_uv_node"] = uv_map_nodes(mats["Patch"]) == []
        checks["dbb_uv_set"] = mats["Skin"].get("dbb_uv_set") == "Default" and \
            mats["Cap"].get("dbb_uv_set") == "Second" and "dbb_uv_set" not in mats["Patch"]
        missing = [w for w in report["warnings"] if "UV set" in w]
        info["uv_warnings"] = missing
        checks["missing_set_warned_once"] = len(missing) == 1 and "'Gone'" in missing[0] and "Patch" in missing[0]

        # the bake reads each material's own set: Cap's corners lie in u >= SHIFT_U, Skin's in [0, 1]
        _points, _quads, uv, mat_index = bake._evaluate(bpy.context, obj)
        cap = mat_index == 1
        skin = mat_index == 0
        info["bake_u"] = {"cap": [float(uv[cap][..., 0].min()), float(uv[cap][..., 0].max())],
                          "skin": [float(uv[skin][..., 0].min()), float(uv[skin][..., 0].max())]}
        checks["bake_cap_in_second"] = bool(cap.any()) and float(uv[cap][..., 0].min()) >= SHIFT_U - 1e-6
        checks["bake_skin_in_default"] = bool(skin.any()) and float(uv[skin][..., 0].max()) <= 1.0 + 1e-6
        bpy.data.objects.remove(obj)

        # -- ten sets: the active one and the most read are kept
        sets = [default] + [shifted(default, f"S{i}", float(i)) for i in range(1, 10)]
        figure_package(os.path.join(tmp, "ten"), texture, sets, ["S9", "S8"])
        report = importer.import_package(os.path.join(tmp, "ten"), bpy.context)
        obj = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        layers = [u.name for u in obj.data.uv_layers]
        info["ten_layers"] = layers
        checks["ten_keeps_eight"] = layers == ["Default", "S1", "S2", "S3", "S4", "S5", "S8", "S9"]
        checks["ten_active_kept"] = obj.data.uv_layers.active.name == "Default"
        left = [w for w in report["warnings"] if "UV sets, Blender keeps" in w]
        info["ten_warnings"] = left
        checks["ten_warned"] = len(left) == 1 and left[0].endswith("left out: S6, S7")
        mats = {m["dbb_material"]: m for m in obj.data.materials}
        checks["ten_nodes"] = uv_map_nodes(mats["Skin"]) == ["S9"] and uv_map_nodes(mats["Cap"]) == ["S8"]
        info["fig_faces"] = len(fig["mesh"]["faces"])

    _ext.finish(args, checks, info)


main()
