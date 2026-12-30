# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 21.2 acceptance 1 (21.2c), Blender side: the shape back to Daz as a shape preset.

Run: cargo xtask blender-run --version all tests/blender/test_shape_preset_synth.py [-- --daz-preset <.duf>]
No Daz content involved, unless --daz-preset names a shape preset Daz Studio saved (read only; never copied): the
structure of the one written here is then compared with it. The shape figure of test_shape_sliders_synth.py
(synth.shape_figure_package), sent at synth.SHAPE_OWN:
- at the shape sent an export writes no shape preset;
- a random shape v1 (one slider at 0) and a random pose dialled, not applied: the export writes a shape preset with
  the pose, shaped as Daz's own (preset_shape, modifier values only, keys [[0, value]]), every shape slider's own
  value by modifier name, 0 included, equal to Blender's (VALUE_TOL); the pose preset holds no shape slider; the
  manifest validates; Blender notes v1 as Daz's shape, so the next export writes none;
- an animated export writes the shape preset still (one key each) and the animated pose;
- a pose update from Daz at the shape sent back is refused until the shape is applied in Blender, then taken;
- a shape applied in Blender (v2) and exported: the preset holds v2, Daz's shape is the rest shape again (nothing
  noted), a pose update at v2 is taken and one at the shape before is refused;
- a shape slider a preset cannot name is left out with a warning and keeps Daz's value in what Blender notes;
- negative control: the comparison with one value of the preset changed is off.
"""

import importlib
import json
import math
import os
import random
import re
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import dson, package, schema, sliders  # noqa: E402

VALUE_TOL = 1e-9
SHAPES = (synth.TALL, synth.HEAD_SIZE, synth.SIZE)
BONES = ("hip", "spine", "head", "jaw", "eye")
OWNER = "ropeway_owner"  # Ropeway's own mark in what it saves, not in Daz's files (root plan item 131)
MODIFIER_URL = re.compile(r"^name://@selection#([^:/?#]+):\?value/value$")


def signature(duf):
    """What a preset's structure is, apart from its values and names: its keys at every level and its URLs' form."""
    anims = duf.get("scene", {}).get("animations", [])
    return {"top": sorted(duf), "asset_info": sorted(set(duf.get("asset_info", {})) - {OWNER}),
            "contributor": sorted(duf.get("asset_info", {}).get("contributor", {})),
            "type": duf.get("asset_info", {}).get("type"), "file_version": duf.get("file_version"),
            "scene": sorted(duf.get("scene", {})), "entry": sorted({k for a in anims for k in a}),
            "urls": sorted({"modifier" if MODIFIER_URL.match(a["url"]) else a["url"] for a in anims}),
            "keys": sorted({(len(a["keys"]), a["keys"][0][0], len(a["keys"][0])) for a in anims})}


def preset_values(duf):
    out = {}
    for a in duf["scene"]["animations"]:
        m = MODIFIER_URL.match(a["url"])
        out[dson.unquote(m.group(1)) if m else a["url"]] = [k[1] for k in a["keys"]]
    return out


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    checks, info = {}, {}
    seed = int(args.get("seed", 2123))
    rng = random.Random(seed)
    props = {cid: sliders.property_name(cid) for cid in SHAPES}
    names = {cid: sliders.modifier_name(cid, "ShapeFigure") for cid in SHAPES}
    tmp = tempfile.mkdtemp(prefix="dbb-shape-preset-")
    content = os.path.join(tmp, "content")
    os.makedirs(content)
    runs = [0]

    folder = os.path.join(tmp, "sent")
    package.write_package(folder, *synth.shape_figure_package())
    r = importer.import_package(folder, bpy.context)
    arm = bpy.data.objects[r["armatures"]["ShapeFigure"]]
    mesh = bpy.data.objects[r["objects"]["ShapeFigure"]["object"]]

    def random_shape():
        return {c: rng.uniform(-1.0, 1.0) for c in SHAPES}

    def dial(shape, pose_too=True):
        for cid, v in shape.items():
            arm[props[cid]] = v
        if pose_too:
            for b in BONES:
                arm.pose.bones[b].rotation_euler = [math.radians(rng.uniform(-25.0, 25.0)) for _ in range(3)]
        arm.update_tag()
        bpy.context.view_layer.update()

    def export(**kw):
        runs[0] += 1
        out = os.path.join(tmp, f"pkg-{runs[0]}")
        r = exporter.export_to_daz(bpy.context, mesh, content, out, pose_name=f"Pose {runs[0]}", **kw)
        with open(os.path.join(out, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        r["manifest_errors"] = schema.validate_manifest(manifest)
        r["by_type"] = {a["type"]: a for a in manifest["assets"]}
        r["order"] = [a["type"] for a in manifest["assets"]]
        return r

    def value_error(values, shape):
        """Largest difference between a shape preset's values and `shape` (slider id -> value); inf when a slider
        is missing or the preset holds anything else."""
        want = {names[c]: v for c, v in shape.items()}
        if set(values) != set(want) or any(len(v) != 1 for v in values.values()):
            return float("inf")
        return max(abs(values[n][0] - w) for n, w in want.items())

    def update(shape, name):
        upd = os.path.join(tmp, name)
        package.write_package(upd, *synth.pose_update_package(*synth.shape_figure_package(shape, synth.SHAPE_USER)))
        try:
            return importer.import_package(upd, bpy.context).get("update") or "imported"
        except importer.ImportError_ as e:
            return str(e)

    def apply():
        with bpy.context.temp_override(active_object=arm, object=arm):
            return bpy.ops.object.dbb_apply_shape()

    # A: the shape Daz has: no shape preset
    r = export()
    checks["no_shape_at_shape_sent"] = r["order"] == ["pose"] and r["shape"]["sliders"] == 0

    # B: v1 dialled, one slider at 0: the shape preset first, then the pose
    v1 = random_shape()
    v1[synth.HEAD_SIZE] = 0.0
    dial(v1)
    r = export()
    info["b_order"], info["b_warnings"] = r["order"], r["warnings"]
    checks["b_manifest_valid"] = not r["manifest_errors"]
    checks["b_shape_then_pose"] = r["order"] == ["shape", "pose"]
    shape_asset = r["by_type"].get("shape", {})
    checks["b_shape_asset"] = shape_asset.get("target_label") == mesh.get("dbb_label") and \
        shape_asset.get("path", "").endswith(".duf") and "/Shapes/" in shape_asset.get("path", "")
    duf = dson.read_dson(shape_asset["path"])
    info["signature"] = signature(duf)
    checks["b_whose_it_is"] = OWNER in duf["asset_info"]
    checks["b_daz_shape_preset_form"] = info["signature"] == {
        "top": ["asset_info", "file_version", "scene"], "asset_info": ["contributor", "id", "modified", "revision",
                                                                       "type"],
        "contributor": ["author", "email", "website"], "type": "preset_shape", "file_version": "0.6.0.0",
        "scene": ["animations"], "entry": ["keys", "url"], "urls": ["modifier"], "keys": [(1, 0, 2)]}
    if args.get("daz-preset"):
        daz_sig = signature(dson.read_dson(args["daz-preset"]))
        info["daz_signature"] = daz_sig
        checks["b_same_form_as_daz"] = daz_sig == info["signature"]
    values = preset_values(duf)
    info["b_values"], info["b_error"] = values, value_error(values, v1)
    checks["b_every_shape_slider_as_blender"] = info["b_error"] < VALUE_TOL
    checks["b_zero_written"] = values.get(names[synth.HEAD_SIZE]) == [0.0]
    wrong = dict(values)
    wrong[names[synth.TALL]] = [values[names[synth.TALL]][0] + 0.01]
    info["negative_one_value_off"] = value_error(wrong, v1)
    checks["negative_one_value_off"] = info["negative_one_value_off"] > 1e-3
    pose_urls = set(preset_values(dson.read_dson(r["by_type"]["pose"]["path"])))
    checks["b_pose_without_shape_sliders"] = not pose_urls & set(names.values())
    checks["b_no_shape_warning"] = not any("shape" in w.lower() for w in r["warnings"])
    checks["b_noted_as_daz_shape"] = all(abs(importer.daz_shape(arm)[c] - v) < VALUE_TOL for c, v in v1.items()) \
        and importer.shapes_not_in_daz(arm) == []

    # C: nothing changed since: none again
    r = export()
    checks["c_none_again"] = r["order"] == ["pose"]

    # D: an animated export: the shape preset still, static; the pose animated
    v1b = random_shape()
    dial(v1b)
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 3
    for f, angle in ((1, 0.0), (3, 30.0)):
        arm.pose.bones["spine"].rotation_euler[0] = math.radians(angle)
        arm.pose.bones["spine"].keyframe_insert("rotation_euler", index=0, frame=f)
    r = export(animation=True)
    checks["d_manifest_valid"] = not r["manifest_errors"]
    values = preset_values(dson.read_dson(r["by_type"]["shape"]["path"])) if "shape" in r["by_type"] else {}
    info["d_error"] = value_error(values, v1b)
    checks["d_static_shape_with_animation"] = info["d_error"] < VALUE_TOL and r["order"] == ["shape", "pose"]
    checks["d_pose_animated"] = r.get("animation", {}).get("frame_count") == 3
    arm.animation_data_clear()
    scene.frame_set(1)

    # E: Daz has v1b, Blender's rest is still the shape sent: a pose update from Daz waits for Apply
    info["e_update_before_apply"] = update(v1b, "update-v1b")
    checks["e_update_refused_until_applied"] = "without being applied" in info["e_update_before_apply"]
    checks["e_apply_finished"] = apply() == {"FINISHED"}
    checks["e_nothing_noted_after_apply"] = importer.DAZ_SHAPE not in arm and exporter.shape_values(arm) == ({}, {}, [])
    info["e_update_after_apply"] = update(v1b, "update-v1b-2")
    checks["e_update_taken_after_apply"] = info["e_update_after_apply"] == "pose"

    # F: v2 applied in Blender (Daz has v1b), then exported: Daz's shape is the rest shape again
    v2 = random_shape()
    dial(v2, pose_too=False)
    checks["f_apply_finished"] = apply() == {"FINISHED"}
    checks["f_daz_shape_noted"] = all(abs(importer.daz_shape(arm)[c] - v) < VALUE_TOL for c, v in v1b.items())
    r = export()
    values = preset_values(dson.read_dson(r["by_type"]["shape"]["path"])) if "shape" in r["by_type"] else {}
    info["f_error"] = value_error(values, v2)
    checks["f_applied_shape_sent"] = info["f_error"] < VALUE_TOL
    checks["f_nothing_noted"] = importer.DAZ_SHAPE not in arm
    info["f_update_v2"] = update(v2, "update-v2")
    checks["f_update_at_v2_taken"] = info["f_update_v2"] == "pose"
    info["f_update_v1b"] = update(v1b, "update-v1b-3")
    checks["f_update_at_old_shape_refused"] = "another shape" in info["f_update_v1b"]

    # G: a shape slider no preset can name: left out, Daz's value kept in what Blender notes
    v3 = random_shape()
    dial(v3, pose_too=False)
    saved = exporter.sliders.modifier_name
    exporter.sliders.modifier_name = lambda cid, fig: None if cid == synth.HEAD_SIZE else saved(cid, fig)
    try:
        r = export()
    finally:
        exporter.sliders.modifier_name = saved
    values = preset_values(dson.read_dson(r["by_type"]["shape"]["path"])) if "shape" in r["by_type"] else {}
    info["g_values"], info["g_warnings"] = values, r["warnings"]
    checks["g_unnamed_left_out"] = names[synth.HEAD_SIZE] not in values and \
        value_error(values, {c: v3[c] for c in (synth.TALL, synth.SIZE)}) < VALUE_TOL
    checks["g_warned"] = any("cannot be named in a Daz shape preset" in w for w in r["warnings"])
    daz = importer.daz_shape(arm)
    checks["g_daz_value_kept"] = abs(daz[synth.HEAD_SIZE] - v2[synth.HEAD_SIZE]) < VALUE_TOL and all(
        abs(daz[c] - v3[c]) < VALUE_TOL for c in (synth.TALL, synth.SIZE))

    info["seed"] = seed
    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
