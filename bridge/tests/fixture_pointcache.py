# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/pointcache.rs (was tests/test_pointcache.py; plan item 29.2), built as
test_pointcache.py built them."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import animation, synth


def _root(manifest, objects):
    return {"manifest": manifest, "objects": objects}


def samples():
    manifest, objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
    # synth.cube_cache_points(timeline) without its last step: the Daz-space points it hands to pointcache.from_daz
    flat = []
    for f in animation.frames(manifest["timeline"]):
        for p in synth.cube_cache_object_points(f):
            flat.extend(p)
    last = synth.ANIM_START + synth.ANIM_FRAMES - 1
    return {
        "ANIM_START": synth.ANIM_START,
        "ANIM_FRAMES": synth.ANIM_FRAMES,
        # RuleTest and PackageTest: synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
        "add_cube_cache(cube_figure_package(sliders, animated))": _root(manifest, objects),
        # RuleTest.test_rule_23: the package whose hair gets a cache record
        "cube_figure_package(hair, sliders, animated)": _root(
            *synth.cube_figure_package(hair=True, sliders=True, animated=True)),
        # RuleTest.test_only_daz_to_blender
        "blender_to_daz_manifest()[assets]": synth.blender_to_daz_manifest()["assets"],
        # synth.write_cube_cache(folder, manifest, objects)
        "cube_cache_points(timeline) in Daz space": flat,
        # PackageTest.test_read_back's want
        "cube_cache_object_points(ANIM_START + ANIM_FRAMES - 1)": synth.cube_cache_object_points(last),
    }
