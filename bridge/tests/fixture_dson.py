# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""synth's samples for crates/dbb-format/tests/dson.rs (was tests/test_dson.py; plan item 29.3), built as
test_dson.py built them."""

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import synth

# BlenderToDazFlowTest makes its manifest for a temporary content directory: the test puts that folder's path where
# this stands
CONTENT = "@CONTENT@"


def samples():
    return {
        # DeltaTest.test_topology_fingerprint, PoseTest.test_urls_and_keys, BlenderToDazFlowTest
        "cube_figure()": synth.cube_figure(),
        "blender_to_daz_manifest(content)": synth.blender_to_daz_manifest(CONTENT),
    }
