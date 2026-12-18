# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/facecap.rs (was tests/test_facecap.py; plan item 29.3), built as
test_facecap.py built them: Live Link Face CSV and Face Cap TXT recordings of synth's curves, with what they hold."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import arkit, synth


def recording(values, head, **kw):
    text, secs = synth.llf_csv(values, head, **kw)
    return {"text": text, "secs": secs}


def samples():
    values, head = synth.capture_curves(130)
    fc_text, fc_secs = synth.facecap_txt(values, head)
    small = synth.capture_curves(3)[0]
    # test_axes_through_files: one 20 degree angle at a time, every row the same
    one_angle = [[tuple(20.0 if j == k else 0.0 for j in range(3))] * 3 for k in range(3)]
    values40, head40 = synth.capture_curves(40)
    return {
        "values": values,
        "head": head,
        "llf": recording(values, head),  # crosses midnight, quarter frames on odd rows
        "llf_30": recording(values, head, rate=30, start=(10, 0, 0, 3)),
        "facecap": {"text": fc_text, "secs": fc_secs},
        "llf_one_angle": [synth.llf_csv(small, h)[0] for h in one_angle],
        "facecap_one_angle": [synth.facecap_txt(small, h)[0] for h in one_angle],
        "llf_40": synth.llf_csv(values40, head40)[0],
        "llf_yaw_roll": synth.llf_csv(small, [(20.0, 0.0, 15.0)] * 3)[0],
        "LLF_COLUMNS": synth.LLF_COLUMNS,
        "facecap_names": [synth.facecap_name(n) for n in arkit.NAMES],
        "CAPTURE_EXTRA": synth.CAPTURE_EXTRA,
    }
