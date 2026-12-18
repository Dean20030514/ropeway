# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/pose.rs (was tests/test_pose.py; plan item 29.3), built as
test_pose.py built them."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def samples():
    return {
        # PoseTest.test_synthetic_figure_matches_its_world_matrices, test_deviation_reports_a_wrong_world_matrix
        "cube_figure()": synth.cube_figure(),
        # PivotTest.test_synthetic_sliders_figure
        "cube_figure(sliders=True)": synth.cube_figure(sliders=True),
        "cube_slider_values()": synth.cube_slider_values(),
        "cube_slider_values(own 0)": synth.cube_slider_values({"CubeFigure:Smile": 0.0, "CubeFigure:Happy": 0.0}),
    }
