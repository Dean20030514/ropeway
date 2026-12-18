# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/arrays.rs (was tests/test_arrays.py; plan item 29.2), built as
test_arrays.py built them."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def _root(manifest, objects):
    return {"manifest": manifest, "objects": objects}


def samples():
    return {
        # RoundTripTest.test_synth_objects_are_stored_exactly: the objects (id -> Object) of each package, in order
        "stored": {
            "cube_figure_package(graft, shell, hair, sliders, animated, shirt)": synth.cube_figure_package(
                graft=True, shell=True, hair=True, sliders=True, animated=True, shirt=True)[1],
            "person_package(shirt)": synth.person_package(shirt=True)[1],
            "cube_shirt_alone_package()": synth.cube_shirt_alone_package()[1],
            "pose_update_package(cube_posed_package(12))": synth.pose_update_package(*synth.cube_posed_package(12))[1],
            "slider_update_package(cube_slider_family(), [FACE, EXPRESSIONS])": synth.slider_update_package(
                synth.cube_slider_family(), [synth.FACE, synth.EXPRESSIONS])[1],
        },
        # test_values_and_shapes and ReadTest: synth.cube_figure_package()
        "cube_figure_package()": _root(*synth.cube_figure_package()),
    }
