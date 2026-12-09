# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz Studio rotation semantics in standard math (Hamilton quaternions [w, x, y, z], column vectors).

Measured in Daz Studio 6.26 (docs/ai/agents/platform-facts.md "Daz Script", rotations):

- A DzQuat rotates vectors as q* v q: it is the conjugate of the Hamilton quaternion for the same rotation.
  `quat_from_daz` converts; DzMatrix3 from getWSTransform() already acts on column vectors.
- A bone's local rotation from its rotation channels (degrees) is O * R * O^-1, where O is the bone orientation
  (Hamilton) and R applies the axis rotations in the order of `rotation_order`, first letter first:
  for "YZX", R = Rx(x) * Rz(z) * Ry(y).
- World rotation = parent world rotation * local rotation.
"""

import math

AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
ORDERS = ("XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX")


def quat_mul(a, b):
    aw, ax, ay, az = a
    bw, bx, by, bz = b
    return (
        aw * bw - ax * bx - ay * by - az * bz,
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
    )


def quat_conj(q):
    w, x, y, z = q
    return (w, -x, -y, -z)


def quat_from_daz(q):
    """DzQuat [w, x, y, z] as Daz reports it -> Hamilton quaternion of the same rotation."""
    return quat_conj(q)


def quat_to_daz(q):
    return quat_conj(q)


def axis_angle_quat(axis, degrees):
    h = math.radians(degrees) / 2.0
    s = math.sin(h)
    x, y, z = AXES[axis]
    return (math.cos(h), x * s, y * s, z * s)


def rotate_vector(q, v):
    """Rotate a vector by a Hamilton quaternion (q v q*)."""
    r = quat_mul(quat_mul(q, (0.0, *v)), quat_conj(q))
    return r[1:]


def channel_rotation(channels, rotation_order):
    """R from rotation channels (x, y, z degrees): the first axis of `rotation_order` is applied first."""
    if rotation_order not in ORDERS:
        raise ValueError(f"unknown rotation order {rotation_order!r}")
    values = dict(zip("XYZ", channels))
    r = (1.0, 0.0, 0.0, 0.0)
    for axis in rotation_order:
        r = quat_mul(axis_angle_quat(axis, values[axis]), r)
    return r


def local_rotation(channels, rotation_order, orientation):
    """Local rotation (Hamilton) of a bone from its channels; `orientation` is Hamilton (Bone.orientation)."""
    r = channel_rotation(channels, rotation_order)
    return quat_mul(quat_mul(orientation, r), quat_conj(orientation))


def channels_from_matrix(r, rotation_order):
    """Inverse of `channel_rotation`: rotation channels (x, y, z degrees) of a 3x3 rotation matrix (rows of a
    column-vector matrix; a 4x4 works too, its last row and column are ignored).

    With `rotation_order` = "ijk" the matrix is R = Rk * Rj * Ri. The middle angle is kept within [-90, 90]; at
    +-90 degrees (gimbal lock) the last axis gets 0 and the first axis takes the whole remaining rotation.
    """
    if rotation_order not in ORDERS:
        raise ValueError(f"unknown rotation order {rotation_order!r}")
    i, j, k = ("XYZ".index(a) for a in rotation_order)
    e = 1.0 if (j - i) % 3 == 1 else -1.0  # +1 for cyclic orders (XYZ, YZX, ZXY)
    s = -e * r[k][i]
    # Near +-90 degrees a matrix's float noise must not grow (plan item 17.4's 9.1 rerun: l_upperarm at 89.88 degrees
    # came to Daz 0.005 degrees off; test_rotation). So the middle angle is atan2 with cos(b) from the same row, not
    # asin(s), which multiplies the noise by 1/cos(b); and the last angle comes from full-size elements given the
    # first (Eigen's EulerAngles), not from elements scaled by cos(b) like the first, so it takes up the first one's
    # noise instead of adding its own. Gimbal lock is told by cos(b), not by s: noise takes s past 1 at 89.99 degrees,
    # and the branch below assumes b is +-90 (an error about cos(b), here at most 1e-6, as Blender's 16 FLT_EPSILON).
    cy = math.hypot(r[k][j], r[k][k])
    b = math.atan2(s, cy)
    if cy > 1e-6:
        a = math.atan2(e * r[k][j], r[k][k])
        sa, ca = math.sin(a), math.cos(a)
        c = math.atan2(sa * r[i][k] - e * ca * r[i][j], ca * r[j][j] - e * sa * r[j][k])
    else:
        a = math.atan2(-e * r[j][k], r[j][j])
        c = 0.0
    values = {rotation_order[0]: a, rotation_order[1]: b, rotation_order[2]: c}
    return tuple(math.degrees(values[axis]) for axis in "XYZ")


def _wrap(deg):
    return (deg + 180.0) % 360.0 - 180.0


def euler_solutions(r, rotation_order):
    """Both channel triples of a rotation matrix: `channels_from_matrix`'s (middle angle within [-90, 90]) and the
    other one (first and last angle turned half a turn, middle angle 180 - b)."""
    first = channels_from_matrix(r, rotation_order)
    v = dict(zip("XYZ", first))
    i, j, k = rotation_order
    other = {i: _wrap(v[i] + 180.0), j: _wrap(180.0 - v[j]), k: _wrap(v[k] + 180.0)}
    return first, tuple(other[a] for a in "XYZ")


def compatible_euler(eul, old):
    """Blender's `compatible_eul` in degrees (since Blender 3.6, !104856: half-turn thresholds): `eul` shifted by
    whole turns toward `old`."""
    eul = list(eul)
    d = [0.0, 0.0, 0.0]
    for i in range(3):
        d[i] = eul[i] - old[i]
        if d[i] > 180.0:
            eul[i] -= math.floor(d[i] / 360.0 + 0.5) * 360.0
        elif d[i] < -180.0:
            eul[i] += math.floor(-d[i] / 360.0 + 0.5) * 360.0
        d[i] = eul[i] - old[i]
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        if abs(d[i]) > 180.0 and abs(d[j]) < 90.0 and abs(d[k]) < 90.0:
            eul[i] += -360.0 if d[i] > 0.0 else 360.0
    return tuple(eul)


def channels_near(r, rotation_order, near):
    """The channels of `r` that Blender's drivers read for a bone whose own Euler channels are `near` (driver
    variables with rotation mode Auto): of the two solutions the one with the smaller sum of absolute angles (a tie
    keeps the first, Blender's `mat3_normalized_to_eulO`), shifted by whole turns toward `near` (`compatible_euler`).
    Measured in Blender 5.2.5 and 5.3.0 against 600 bones turned by a constraint away from their own channels
    (tests/blender/test_driver_euler.py)."""
    first, other = euler_solutions(r, rotation_order)
    best = other if sum(abs(v) for v in first) > sum(abs(v) for v in other) else first
    return compatible_euler(best, near)
