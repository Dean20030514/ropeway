# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Conversions between Daz Studio space (cm, Y up, facing +Z) and Blender space (m, Z up, facing -Y).

A Daz vector (x, y, z) is the Blender vector (x, -z, y); lengths are divided by 100. The axis change is the proper
rotation C = [[1, 0, 0], [0, 0, -1], [0, 1, 0]] (90 degrees about X), so handedness is kept.
"""

DAZ_TO_BLENDER_SCALE = 0.01
BLENDER_TO_DAZ_SCALE = 100.0

_C = ((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0))
_CT = ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, -1.0, 0.0))


def vector_to_blender(v):
    """Direction or offset without unit change (e.g. a normal)."""
    x, y, z = v
    return (x, -z, y)


def vector_to_daz(v):
    x, y, z = v
    return (x, z, -y)


def point_to_blender(p):
    """Position or offset in cm to metres."""
    x, y, z = p
    s = DAZ_TO_BLENDER_SCALE
    return (x * s, -z * s, y * s)


def point_to_daz(p):
    x, y, z = p
    s = BLENDER_TO_DAZ_SCALE
    return (x * s, z * s, -y * s)


def points_to_blender_flat(points):
    """point_to_blender of every point, flattened: [x0, y0, z0, x1, ...] (the same doubles, one call in all)."""
    s = DAZ_TO_BLENDER_SCALE
    return [c for x, y, z in points for c in (x * s, -z * s, y * s)]


def quat_to_blender(q):
    """Quaternion [w, x, y, z]: the rotation axis changes like a vector."""
    w, x, y, z = q
    return (w, x, -z, y)


def quat_to_daz(q):
    w, x, y, z = q
    return (w, x, z, -y)


def _mul3(a, b):
    return tuple(tuple(sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)) for i in range(3))


def _convert_matrix(m, c, ct, scale):
    r = tuple(tuple(m[i][j] for j in range(3)) for i in range(3))
    r2 = _mul3(_mul3(c, r), ct)
    t = (m[0][3], m[1][3], m[2][3])
    t2 = tuple(sum(c[i][k] * t[k] for k in range(3)) * scale for i in range(3))
    return [
        [r2[0][0], r2[0][1], r2[0][2], t2[0]],
        [r2[1][0], r2[1][1], r2[1][2], t2[1]],
        [r2[2][0], r2[2][1], r2[2][2], t2[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def matrix_to_blender(m):
    """4x4 row-major transform (column vectors) from Daz space to Blender space."""
    return _convert_matrix(m, _C, _CT, DAZ_TO_BLENDER_SCALE)


def matrix_to_daz(m):
    return _convert_matrix(m, _CT, _C, BLENDER_TO_DAZ_SCALE)


def transform_point(m, p):
    """Apply a 4x4 row-major matrix to a point."""
    return tuple(m[i][0] * p[0] + m[i][1] * p[1] + m[i][2] * p[2] + m[i][3] for i in range(3))


def quat_to_matrix(q):
    """Unit quaternion [w, x, y, z] to a 4x4 rotation matrix (row-major, column vectors)."""
    w, x, y, z = q
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y), 0.0],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x), 0.0],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]
