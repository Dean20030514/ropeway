# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/sliders.rs (was tests/test_sliders.py; plan item 29.3), built as
test_sliders.py built them."""

import copy

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def samples():
    fig = synth.cube_figure(sliders=True)
    return {
        "cube_figure()": synth.cube_figure(),
        "cube_figure(sliders=True)": fig,
        # test_sliders.py's _with_constant(synth.cube_figure(sliders=True))
        "add_constant_offset(cube_figure(sliders=True))": synth.add_constant_offset(copy.deepcopy(fig)),
        "cube_slider_values()": synth.cube_slider_values(),
        "constants": {"SMILE": synth.SMILE, "HAPPY": synth.HAPPY, "UPPER_X": synth.UPPER_X,
                      "TIP_SCALAR": synth.TIP_SCALAR, "CONSTANT_Y": synth.CONSTANT_Y},
    }
