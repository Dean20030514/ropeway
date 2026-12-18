# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Posed bone transforms from Daz rotation, translation and scale channels (format/SPEC.md "Space and units").

A bone's posed transform maps rest-space points (figure space at the rest shape) to posed world positions:

    W_bone = W_parent * T(center + translation) * L * S * T(-center)

with W_parent the parent bone's transform (identity for root bones), L the local rotation `O R O^-1`
(rotation.local_rotation) and S the scale `O diag(scale * general_scale) O^-1`. A bone that does not inherit scale
(`inherits_scale` false: every Genesis 9 bone but the hip) keeps where this puts its centre, but its linear part is the
rotation of W_parent's (polar decomposition) times L * S: the parent's scale moves it without scaling it. The figure's
own transform (`Object.world_matrix`, its scale included) then applies to every bone: a figure scaled to 0.9 keeps every
Genesis 9 bone at world scale 0.9 (measured in Daz Studio 6.26, 2026-12-11, tests/daz/probe_shape_baked.dsa). This is
what `BonePose.world_matrix` holds as Daz evaluates it; `deviation` compares the two.
`channels_from_world` goes the other way ("Blender to Daz" pose presets).
"""

import math

from . import axes, rotation

IDENTITY = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def translation(t):
    return [[1.0, 0.0, 0.0, t[0]], [0.0, 1.0, 0.0, t[1]], [0.0, 0.0, 1.0, t[2]], [0.0, 0.0, 0.0, 1.0]]


def mat_inverse(m):
    """General 4x4 inverse (Gauss-Jordan with partial pivoting)."""
    a = [[float(v) for v in row] + [1.0 if i == j else 0.0 for j in range(4)] for i, row in enumerate(m)]
    for col in range(4):
        piv = max(range(col, 4), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-15:
            raise ValueError("singular matrix")
        a[col], a[piv] = a[piv], a[col]
        p = a[col][col]
        a[col] = [v / p for v in a[col]]
        for r in range(4):
            if r != col and a[r][col] != 0.0:
                f = a[r][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    return [row[4:] for row in a]


def rigid_inverse(m):
    """Inverse of a rotation + translation matrix."""
    r = [[m[j][i] for j in range(3)] for i in range(3)]
    t = [-sum(r[i][k] * m[k][3] for k in range(3)) for i in range(3)]
    return [r[0] + [t[0]], r[1] + [t[1]], r[2] + [t[2]], [0.0, 0.0, 0.0, 1.0]]


def _scale_matrix(orientation, s):
    o = axes.quat_to_matrix(orientation)
    oi = axes.quat_to_matrix(rotation.quat_conj(orientation))
    d = [[s[0], 0.0, 0.0, 0.0], [0.0, s[1], 0.0, 0.0], [0.0, 0.0, s[2], 0.0], [0.0, 0.0, 0.0, 1.0]]
    return mat_mul(mat_mul(o, d), oi)


def local_matrix(bone, bone_pose, center=None):
    """T(center + translation) * L * S * T(-center) for one bone (its transform relative to its parent's); `center`
    replaces `Bone.center` (a centre that sliders moved, format/SPEC.md "Sliders")."""
    c = bone["center"] if center is None else center
    t = bone_pose["translation"]
    q = rotation.local_rotation(bone_pose["rotation"], bone["rotation_order"], bone["orientation"])
    m = mat_mul(translation([c[i] + t[i] for i in range(3)]), axes.quat_to_matrix(q))
    g = bone_pose["general_scale"]
    s = [v * g for v in bone_pose["scale"]]
    if any(abs(v - 1.0) > 1e-12 for v in s):
        m = mat_mul(m, _scale_matrix(bone["orientation"], s))
    return mat_mul(m, translation([-v for v in c]))


def _linear(m):
    return [[float(m[i][j]) for j in range(3)] for i in range(3)]


def _inverse_transpose3(a):
    det = (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1]) - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
           + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    if abs(det) < 1e-15:
        raise ValueError("singular matrix")
    return [[(a[(i + 1) % 3][(j + 1) % 3] * a[(i + 2) % 3][(j + 2) % 3]
              - a[(i + 1) % 3][(j + 2) % 3] * a[(i + 2) % 3][(j + 1) % 3]) / det for j in range(3)] for i in range(3)]


def _scale_free(m):
    """The rotation of a 4x4 matrix's linear part (polar decomposition M = R P, P symmetric), or None when that part
    is a rotation already (no scale to take out)."""
    a = _linear(m)
    if max(abs(sum(a[k][i] * a[k][j] for k in range(3)) - (1.0 if i == j else 0.0))
           for i in range(3) for j in range(3)) < 1e-12:
        return None
    r = a
    for _ in range(100):  # Newton's polar iteration: R <- (R + R^-T) / 2
        it = _inverse_transpose3(r)
        nxt = [[0.5 * (r[i][j] + it[i][j]) for j in range(3)] for i in range(3)]
        step = max(abs(nxt[i][j] - r[i][j]) for i in range(3) for j in range(3))
        r = nxt
        if step < 1e-15:
            break
    return r


def _with_linear(a, point, image):
    """The 4x4 matrix with linear part `a` that maps `point` to `image`."""
    off = [image[i] - sum(a[i][k] * point[k] for k in range(3)) for i in range(3)]
    return [a[0] + [off[0]], a[1] + [off[1]], a[2] + [off[2]], [0.0, 0.0, 0.0, 1.0]]


def compose(bone, parent, local, center=None):
    """The bone's transform from its parent's and its local one (`local_matrix`): parent * local, or for a bone that
    does not inherit scale the same centre with the parent's rotation in place of its linear part (measured in Daz
    Studio 6.26 on Genesis 9, 2026-12-06: within 2.7e-5 cm with scaled parents, full inheritance up to 17.7 cm off)."""
    full = mat_mul(parent, local)
    if bone.get("inherits_scale", True):
        return full
    rot = _scale_free(parent)
    if rot is None:
        return full
    c = bone["center"] if center is None else center
    lin = _linear(local)
    a = [[sum(rot[i][k] * lin[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    return _with_linear(a, c, axes.transform_point(full, c))


def world_matrices(skeleton, pose, object_matrix=IDENTITY, centers=None):
    """Bone name -> posed rest-to-world matrix computed from the channels. `skeleton` lists parents first; `centers`
    (bone name -> centre) replaces `Bone.center` where sliders moved it (`current_centers`)."""
    by_bone = {p["bone"]: p for p in pose}
    centers = centers or {}
    out = {}
    for bone in skeleton:
        parent = out[bone["parent"]] if bone["parent"] is not None else IDENTITY
        c = centers.get(bone["name"])
        out[bone["name"]] = compose(bone, parent, local_matrix(bone, by_bone[bone["name"]], c), c)
    if object_matrix is not IDENTITY:
        out = {k: mat_mul(object_matrix, v) for k, v in out.items()}
    return out


def local_from_world(bone, parent, world):
    """Inverse of `compose`: the local transform (`local_matrix` with `Bone.center`) that puts the bone at `world`."""
    rot = None if bone.get("inherits_scale", True) else _scale_free(parent)
    if rot is None:
        return mat_mul(mat_inverse(parent), world)
    c = bone["center"]
    moved = axes.transform_point(mat_inverse(parent), axes.transform_point(world, c))  # center + translation
    w = _linear(world)
    a = [[sum(rot[k][i] * w[k][j] for k in range(3)) for j in range(3)] for i in range(3)]  # rot^T * w
    return _with_linear(a, c, moved)


def current_centers(skeleton, driven_pivots, values, point="center"):
    """Bone name -> joint centre (`point` "end": bone end) as `values` (control id -> value) put it, for the bones of
    `driven_pivots` (format/SPEC.md "Sliders"); other bones keep `Bone.center` (`Bone.end`). Ends move no vertex."""
    by_name = {b["name"]: b for b in skeleton}
    out = {}
    for p in driven_pivots:
        if p.get("point", "center") != point:
            continue
        c = out.setdefault(p["bone"], [float(v) for v in by_name[p["bone"]][point]])
        c["xyz".index(p["axis"])] = float(values[p["control"]])
    return out


def channels_from_local(bone, local, near=None):
    """Inverse of `local_matrix`: the channels of one bone (BonePose fields without `bone` and `world_matrix`).

    The translation is where the joint centre moved; the scale is per axis of the bone orientation with
    `general_scale` 1. Raises ValueError for mirrored (negative) or sheared transforms that channels cannot hold.
    A rotation has two channel triples: without `near` the one with the middle angle within [-90, 90], with `near`
    (rotation channels) the one Blender's drivers read for a bone whose Euler channels are `near`
    (`rotation.channels_near`).
    """
    c = bone["center"]
    moved = axes.transform_point(local, c)
    t = [moved[i] - c[i] for i in range(3)]
    o = axes.quat_to_matrix(bone["orientation"])
    m3 = [[local[i][j] for j in range(3)] for i in range(3)]
    # K = O^-1 M O = R S with S diagonal: column norms of K are the scales
    k = [[sum(o[a][i] * m3[a][b] * o[b][j] for a in range(3) for b in range(3)) for j in range(3)] for i in range(3)]
    s = [math.sqrt(sum(k[i][j] ** 2 for i in range(3))) for j in range(3)]
    if min(s) < 1e-12:
        raise ValueError(f"{bone['name']}: zero scale")
    r = [[k[i][j] / s[j] for j in range(3)] for i in range(3)]
    det = (r[0][0] * (r[1][1] * r[2][2] - r[1][2] * r[2][1]) - r[0][1] * (r[1][0] * r[2][2] - r[1][2] * r[2][0])
           + r[0][2] * (r[1][0] * r[2][1] - r[1][1] * r[2][0]))
    shear = max(abs(sum(r[a][i] * r[a][j] for a in range(3))) for i in range(3) for j in range(i + 1, 3))
    if det < 0.0 or shear > 1e-4:
        raise ValueError(f"{bone['name']}: the transform is mirrored or sheared; Daz channels cannot hold it")
    if near is None:
        rot = rotation.channels_from_matrix(r, bone["rotation_order"])
    else:
        rot = rotation.channels_near(r, bone["rotation_order"], near)
    return {"rotation": [_clean(v) for v in rot], "translation": [_clean(v) for v in t],
            "scale": [_clean(v) for v in s], "general_scale": 1.0}


def _clean(v, eps=1e-9):
    """Drop float noise around round values (0, 1) so written presets stay readable."""
    r = round(v)
    return float(r) if abs(v - r) < eps else v


def channels_from_world(skeleton, world_by_bone, object_matrix=IDENTITY, near=None):
    """Bone name -> channels (see `channels_from_local`) that reproduce rest-to-world matrices; bones missing
    from `world_by_bone` keep their rest transform. `skeleton` lists parents first. `near`: bone name -> rotation
    channels to pick each rotation's solution by (see `channels_from_local`)."""
    out = {}
    world = {}
    near = near or {}
    to_figure = None if object_matrix is IDENTITY else mat_inverse(object_matrix)
    for bone in skeleton:
        parent = world[bone["parent"]] if bone["parent"] is not None else IDENTITY
        w = world_by_bone.get(bone["name"])
        if w is not None and to_figure is not None:
            w = mat_mul(to_figure, w)
        if w is None:
            w = compose(bone, parent, IDENTITY)
        world[bone["name"]] = w
        out[bone["name"]] = channels_from_local(bone, local_from_world(bone, parent, w), near.get(bone["name"]))
    return out


def deviation(skeleton, pose, object_matrix=IDENTITY, centers=None):
    """Bone name -> largest distance (cm) between the channel model and `BonePose.world_matrix`, at the bone's
    center and end. Small values mean the channels alone reproduce Daz's pose. `centers`: see `world_matrices`."""
    model = world_matrices(skeleton, pose, object_matrix, centers)
    by_bone = {p["bone"]: p for p in pose}
    out = {}
    for bone in skeleton:
        a = model[bone["name"]]
        b = by_bone[bone["name"]]["world_matrix"]
        worst = 0.0
        for p in (bone["center"], bone["end"]):
            pa = axes.transform_point(a, p)
            pb = axes.transform_point(b, p)
            worst = max(worst, max(abs(x - y) for x, y in zip(pa, pb)))
        out[bone["name"]] = worst
    return out
