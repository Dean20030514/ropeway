# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Synth's samples for crates/dbb-format/tests/schema_rules.rs (was tests/test_schema.py from RuleTest.test_18_strands
on, and BlockCheckTest; plan item 29.2). Written by tests/synth_fixtures.py."""

import random

import _support
from dbb_format import synth

# BlockCheckTest.BAD; NaN, infinity and 10 ** 400 are no JSON, so the Rust test builds the same values and the cases
# below carry their index
BAD = (True, False, None, "x", float("inf"), float("-inf"), float("nan"), 10 ** 400, -1, -0.5, 1.5, 2, [], [1.0],
       [1, 2, 3, 4, 5], {"a": 1})


def _update_sample():
    """A pose update (plan item 14.2, rule 26): the animated cube figure and the shirt that follows it."""
    manifest, objects = synth.pose_update_package(*synth.cube_figure_package(sliders=True, animated=True, shirt=True))
    return {"manifest": manifest, "objects": objects}


def _slider_update_sample():
    """A slider update (plan item 14.3, rule 26): the Face sliders of the cube figure and the shirt's Grin."""
    manifest, objects = synth.slider_update_package(synth.cube_slider_family(), [synth.FACE])
    return {"manifest": manifest, "objects": objects}


def _arrays(root):
    """(path, type) of the sample's lists of a type checked as a whole (BlockCheckTest._arrays)."""
    fig = root["objects"]["CubeFigure"]
    mesh = fig["mesh"]
    out = [(("mesh", "vertices"), "vec3"), (("mesh", "faces"), "polygon"),
           (("mesh", "face_group_indices"), "integer"), (("mesh", "face_materials"), "integer"),
           (("mesh", "face_groups"), "string"), (("mesh", "uv_sets", 0, "coords"), "vec2"),
           (("mesh", "uv_sets", 0, "face_indices"), "array<integer>")]
    out += [(("skin", "weights", bone), "weight") for bone in fig["skin"]["weights"]]
    out += [(("morphs", i, "deltas"), "delta") for i, m in enumerate(fig["morphs"]) if m["deltas"]]
    assert mesh["uv_sets"] and out
    return out


def _get(fig, path):
    for k in path:
        fig = fig[k]
    return fig


def _block_cases():
    """BlockCheckTest.test_same_errors_as_item_by_item's 600 changes, drawn from random.Random(1501) as it drew them
    (each on a fresh sample, so nothing carries over): [path, item, index into BAD, how, index inside the item or
    None]. The Rust test makes each change."""
    rnd = random.Random(1501)
    out = []
    for _ in range(600):
        root = _support.sample_d2b()
        fig = root["objects"]["CubeFigure"]
        path, _type = rnd.choice(_arrays(root))
        values = _get(fig, path)
        i = rnd.randrange(len(values))
        bad = rnd.choice(BAD)
        how = rnd.randrange(4)
        inner = None
        if how == 0 or not isinstance(values[i], list) or not values[i]:
            pass
        elif how == 1:
            inner = rnd.randrange(len(values[i]))
        out.append([list(path), i, next(k for k, b in enumerate(BAD) if b is bad), how, inner])
    return out


def samples():
    fam = synth.cube_slider_family()
    pose = synth.pose_update_package(*synth.cube_figure_package(sliders=True, shirt=True))[1]["CubeShirt"]
    d2b = _support.sample_d2b()
    return {
        "d2b": d2b,
        "update": _update_sample(),
        "slider_update": _slider_update_sample(),
        "cube_figure": synth.cube_figure(),
        "box_prop": synth.box_prop(),
        "b2d": synth.blender_to_daz_manifest(),
        "b2d_displacement": synth.blender_to_daz_manifest(displacement=True),
        "b2d_shape": synth.blender_to_daz_manifest(shape=True),
        "b2d_clothing": synth.blender_to_daz_manifest(clothing=True),
        "clothing_asset": synth.clothing_asset(),
        "clothing_asset_saved": synth.clothing_asset(saved=True),
        "clothing_asset_unsaved": synth.clothing_asset(saved=False),
        # test_26_updates: synth.fitted_to_of(sample_d2b()["objects"]["CubeFigure"])
        "fitted_to_of_cube": synth.fitted_to_of(_support.sample_d2b()["objects"]["CubeFigure"]),
        # test_26_slider_updates
        "slider_family_materials": fam["CubeFigure"]["materials"],
        "slider_family_corrective": fam["CubeFigure"]["morphs"][1],
        "pose_update_shirt": pose,
        # test_30_cameras: synth.camera("Shot", synth.look_at([0, 0, 100], [0, 0, 0]))
        "camera_shot": synth.camera("Shot", synth.look_at([0, 0, 100], [0, 0, 0])),
        "node_rotation_order": synth.NODE_ROTATION_ORDER,
        "block_arrays": [[list(path), type_] for path, type_ in _arrays(d2b)],
        "block_cases": _block_cases(),
    }
