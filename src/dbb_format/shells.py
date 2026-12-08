# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Geometry shells (format/SPEC.md "Shells"): which faces of its target a shell draws.

Standard library only (bundled into the Blender extension).
"""


def drawn_faces(target, shell):
    """Per face of the target Object's mesh: True when the shell draws it, i.e. both the face's material and its face
    group are shown (`shell.materials` entry not null, `shell.face_groups` entry true)."""
    mats, groups = shell["materials"], shell["face_groups"]
    mesh = target["mesh"]
    return [0 <= m < len(mats) and mats[m] is not None and 0 <= g < len(groups) and bool(groups[g])
            for m, g in zip(mesh["face_materials"], mesh["face_group_indices"])]
