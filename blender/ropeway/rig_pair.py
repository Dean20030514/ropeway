# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Which Rigify rig belongs to which imported figure (root plan item 117)."""

import bpy

RIGIFY = "DBB Rigify"  # the constraints by which the bones of a Daz armature follow its Rigify rig (rigify_rig.attach)


def followed(rig):
    """The object that the Rigify constraints of the armature `rig` target, or None."""
    return next((c.target for pb in rig.pose.bones for c in pb.constraints
                 if c.name.startswith(RIGIFY) and c.target is not None), None)


def rigged_figure(control):
    """The Daz armature that the Rigify rig `control` was made for, or None. The constraints say it, which follow a new
    name and a copy of the two together; where a copy of the figure alone follows the same rig, the name noted on the
    rig decides, then the first by name (Blender names a copy after its original)."""
    found = [o for o in bpy.data.objects if o.type == "ARMATURE" and o != control and followed(o) == control
             and o.users_scene]
    return next((o for o in found if o.name == control.get("dbb_figure")), found[0] if found else None)


def control_rig(rig):
    """The Rigify rig that `rigify_rig.add_rigify` made for the Daz armature `rig`, or None. Only one that is in a scene:
    deleted in the 3D viewport it stays in the file, where Rigify's metarig holds it."""
    control = followed(rig) if rig is not None and rig.type == "ARMATURE" else None
    return control if control is not None and control.users_scene and rigged_figure(control) == rig else None
