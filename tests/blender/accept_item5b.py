# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What tests/daz/check_item12.py still imports from plan item 5b's Blender driver (plan item 37: the driver is
`cargo xtask accept blender 5b`, xtask/src/accept/blender5b.rs): Genesis 9's names after import_daz_package and the
shape key and pose code. This file goes with check_item12.py.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item5a as item5a  # noqa: E402

BRIDGE = item5a.BRIDGE
MESH, ARMATURE = "Genesis 9 Mesh", "Genesis 9"  # as import_daz_package names Genesis 9 (item 5a's record)
KEY, KEY_VALUE, TOP = "McBelly", 0.7, "McTop"

CONSTANTS = (f"_MESH, _ARM, _KEY, _KEY_VALUE, _TOP, _BRIDGE = {MESH!r}, {ARMATURE!r}, {KEY!r}, {KEY_VALUE!r}, "
             f"{TOP!r}, {BRIDGE!r}\n")

# A shape key that pushes the front of the belly out (up to 0.4 cm), and a pose of three bones
SHAPE_AND_POSE = r'''
import math
_fig = D.objects[_MESH]
_kb = _fig.shape_key_add(name=_KEY, from_mix=False)
_co = [0.0] * (3 * len(_kb.data))
_kb.data.foreach_get("co", _co)
_band = [i for i in range(len(_kb.data)) if 0.98 < _co[3 * i + 2] < 1.12 and abs(_co[3 * i]) < 0.08]
_front = min(_co[3 * i + 1] for i in _band)
_moved = 0
for _i in _band:
    if _co[3 * _i + 1] < _front + 0.03:  # Blender's -Y is the figure's front
        _co[3 * _i + 1] -= 0.004 * (1.0 - abs(_co[3 * _i]) / 0.08)
        _moved += 1
_kb.data.foreach_set("co", _co)
_kb.value = _KEY_VALUE
_arm = D.objects[_ARM]
_posed = {}
for _name, _axis, _deg in (("head", 0, 12.0), ("spine2", 2, -8.0), ("l_upperarm", 1, 15.0)):
    _pb = _arm.pose.bones[_name]
    if _pb.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
        raise RuntimeError(f"{_name}: rotation mode {_pb.rotation_mode}")
    _e = _pb.rotation_euler.copy()
    _e[_axis] += math.radians(_deg)
    _pb.rotation_euler = _e
    _posed[_name] = _pb.rotation_mode
C.view_layer.update()
{"moved": _moved, "posed": _posed}
'''
