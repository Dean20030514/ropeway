"""Daz Studio rotation semantics in standard math (Hamilton quaternions [w, x, y, z], column vectors).

Measured in Daz Studio 6.26 (docs/ai/agents/live-testing.md "Rotation conventions"):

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
