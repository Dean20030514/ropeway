"""Posed bone transforms from Daz rotation, translation and scale channels (format/SPEC.md "Space and units").

A bone's posed transform maps rest-space points (figure space at the rest shape) to posed world positions:

    W_bone = W_parent * T(center + translation) * L * S * T(-center)

with W_parent the parent bone's transform (the figure's `Object.world_matrix` for root bones), L the local rotation
`O R O^-1` (rotation.local_rotation) and S the scale `O diag(scale * general_scale) O^-1`. This is what
`BonePose.world_matrix` holds as Daz evaluates it; `deviation` compares the two.
"""

from . import axes, rotation

IDENTITY = ((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), (0.0, 0.0, 0.0, 1.0))


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def translation(t):
    return [[1.0, 0.0, 0.0, t[0]], [0.0, 1.0, 0.0, t[1]], [0.0, 0.0, 1.0, t[2]], [0.0, 0.0, 0.0, 1.0]]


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


def local_matrix(bone, bone_pose):
    """T(center + translation) * L * S * T(-center) for one bone (its transform relative to its parent's)."""
    c = bone["center"]
    t = bone_pose["translation"]
    q = rotation.local_rotation(bone_pose["rotation"], bone["rotation_order"], bone["orientation"])
    m = mat_mul(translation([c[i] + t[i] for i in range(3)]), axes.quat_to_matrix(q))
    g = bone_pose["general_scale"]
    s = [v * g for v in bone_pose["scale"]]
    if any(abs(v - 1.0) > 1e-12 for v in s):
        m = mat_mul(m, _scale_matrix(bone["orientation"], s))
    return mat_mul(m, translation([-v for v in c]))


def world_matrices(skeleton, pose, object_matrix=IDENTITY):
    """Bone name -> posed rest-to-world matrix computed from the channels. `skeleton` lists parents first."""
    by_bone = {p["bone"]: p for p in pose}
    out = {}
    for bone in skeleton:
        parent = out[bone["parent"]] if bone["parent"] is not None else object_matrix
        out[bone["name"]] = mat_mul(parent, local_matrix(bone, by_bone[bone["name"]]))
    return out


def deviation(skeleton, pose, object_matrix=IDENTITY):
    """Bone name -> largest distance (cm) between the channel model and `BonePose.world_matrix`, at the bone's
    center and end. Small values mean the channels alone reproduce Daz's pose."""
    model = world_matrices(skeleton, pose, object_matrix)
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
