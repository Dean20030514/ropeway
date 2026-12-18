# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/animation.rs (was tests/test_animation.py; plan item 29.3), built as
test_animation.py built them: the cube figure package with sliders, the cap graft and the animation, and what Daz
shows at each of its frames."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def samples():
    manifest, objects = synth.cube_figure_package(sliders=True, graft=True, animated=True)
    timeline = manifest["timeline"]
    first = timeline["start_frame"]
    frames = range(first, first + timeline["frame_count"])
    return {
        "timeline": timeline,
        "objects": objects,
        # synth.cube_frame(f) of each frame: world, pose, own, stretch, values, centers, hat
        "frames": [synth.cube_frame(f) for f in frames],
        # synth._anim_t(f): -1 at the first frame, 0 at ANIM_CURRENT, 1 at the last
        "anim_t": [synth._anim_t(f) for f in frames],
        "constants": {"UPPER_X": synth.UPPER_X, "ANIM_START": synth.ANIM_START, "ANIM_CURRENT": synth.ANIM_CURRENT},
    }
