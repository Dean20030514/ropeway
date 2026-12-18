# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/hd.rs (was tests/test_hd.py; plan item 29.2), built as test_hd.py built
them."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def _root(manifest, objects):
    return {"manifest": manifest, "objects": objects}


def samples():
    manifest, objects = synth.cube_figure_package(hd_level=2)
    return {
        # FileTest.test_vertex_count_follows_the_levels
        "cube_figure()": synth.cube_figure(),
        # RuleTest and PackageTest
        "cube_figure_package(hd_level=2)": _root(manifest, objects),
        # RuleTest.test_rule_19: the package whose paint shell gets an HD record
        "cube_figure_package(shell=True)": _root(*synth.cube_figure_package(shell=True)),
        # synth.write_cube_hd(folder, objects): the points it hands to hd.write
        "cube_hd_points(level)": synth.cube_hd_points(objects["CubeFigure"]["hd"]["level"]),
    }
