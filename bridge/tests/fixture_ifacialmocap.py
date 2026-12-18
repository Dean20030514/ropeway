# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/ifacialmocap.rs (was the FrameTest of tests/test_ifacialmocap.py; plan
item 29.3): iFacialMocap frames of synth's curves as the app sends them, and the values sent."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth


def samples():
    values, head = synth.capture_curves(20)
    frames = []
    for version in (2, 1):
        for k in (0, 7, 19):
            data, sent = synth.ifacialmocap_frame(values, k, head, version=version)
            frames.append({"version": version, "k": k, "text": data.decode("utf-8"), "sent": sent})
    return {"values": values, "head": head, "frames": frames, "CAPTURE_EXTRA": synth.CAPTURE_EXTRA}
