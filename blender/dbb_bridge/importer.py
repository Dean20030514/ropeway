# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build Blender objects from a daz_to_blender exchange package (format/SPEC.md).

Coordinates arrive in Daz space (cm, Y up) and are converted with dbb_format.axes. Composition math runs in Python
floats (double precision); only finished matrices go to mathutils (single precision).
"""

import json
import math
import time
from array import array
from collections import Counter, defaultdict
from itertools import accumulate, chain

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import cameras, hair, hdshape, lighting, shading
from .dbb_format import arkit, axes, dson, formula, package, pose, shells, sliders

MIN_BONE_CM = 0.1  # Blender removes zero-length bones
FOLLOWER_OFFSET_CM = 1e-5
SHAPE_KEY_LIMIT = 10.0  # Blender's slider range

# geografts (format/SPEC.md "Geografts"): mesh attributes the weld node group reads, and its modifier
GRAFT_PAIR = "dbb_graft_pair"  # graft, point: the target vertex a vertex is welded to, -1 for none
GRAFT_WELD = "dbb_graft_weld"  # graft and target, point: welded vertices
GRAFT_HIDDEN = "dbb_graft_hidden"  # target, face: faces a graft hides
GRAFT_MODIFIER = "Daz Geografts"
WELD_DISTANCE_M = 1e-6  # paired vertices are moved exactly onto the target's first
SHELL_MODIFIER = "Daz Shell"
SHELL_HIDDEN = "dbb_shell_hidden_"  # target, face: faces shell n does not draw (format/SPEC.md "Shells")
MIN_TRANSPARENT_BOUNCES = 32  # plan item 8.2: Cycles' transparent bounce limit when cutout surfaces are imported
HD_TOLERANCE_CM = 0.001  # plan item 8.3: Blender's top Multires level against Daz's HD points
FIT_TOLERANCE_CM = 0.001  # plan item 12.4: bone centres and rest-shape samples of the figure `fitted_to` names
ATTACHED_ROOT = "fitted_to:"  # id prefix of the stand-in record of a figure already in the scene (not a valid id)


class ImportError_(Exception):
    pass


# ------------------------------------------------------------------ matrices (lists, double precision)

def mat_inverse(m):
    try:
        return pose.mat_inverse(m)
    except ValueError as e:
        raise ImportError_(str(e)) from None


def to_lists(m):
    return [[float(m[i][j]) for j in range(4)] for i in range(4)]


# ------------------------------------------------------------------ bone frames

def _column(m, k):
    return (m[0][k], m[1][k], m[2][k])


def _neg(v):
    return (-v[0], -v[1], -v[2])


# Daz axis letter -> Blender bone axis letter, by twist axis (the first letter of the rotation order)
_AXIS_MAP = {
    "X": {"X": "Y", "Y": "X", "Z": "Z"},
    "Y": {"X": "X", "Y": "Y", "Z": "Z"},
    "Z": {"X": "X", "Y": "Z", "Z": "Y"},
}


def _twist_sign(bone, cols, t):
    """+1 when the bone's end point lies on the positive side of its twist axis, else -1."""
    c, e = bone["center"], bone["end"]
    d = [e[i] - c[i] for i in range(3)]
    return 1.0 if sum(d[i] * cols[t][i] for i in range(3)) >= 0.0 else -1.0


def bone_frame(bone):
    """Blender rest frame of a Daz bone: the Daz orientation with its twist axis turned onto Blender's bone Y.

    Returns (head, tail, x_axis, y_axis, z_axis) in Blender armature space (metres). With this frame a Blender
    Euler rotation in `rotation_mode(bone)` holds the Daz rotation channels (relabelled axes, some negated:
    `channel_map(bone)`). The tail lies on the twist axis at the length of the Daz bone (centre to end point).
    """
    c, e = bone["center"], bone["end"]
    o = axes.quat_to_matrix(bone["orientation"])
    t = "XYZ".index(bone["rotation_order"][0])
    cols = [_column(o, k) for k in range(3)]
    d = [e[i] - c[i] for i in range(3)]
    s = _twist_sign(bone, cols, t)
    length = max(math.sqrt(sum(v * v for v in d)), MIN_BONE_CM)
    X, Y, Z = cols
    if t == 0:
        xb, yb, zb = (_neg(Y) if s > 0 else Y), (X if s > 0 else _neg(X)), Z
    elif t == 1:
        xb, yb, zb = (X if s > 0 else _neg(X)), (Y if s > 0 else _neg(Y)), Z
    else:
        xb, yb, zb = X, (Z if s > 0 else _neg(Z)), (_neg(Y) if s > 0 else Y)
    xb, yb, zb = (axes.vector_to_blender(v) for v in (xb, yb, zb))
    head = axes.point_to_blender(c)
    tail = tuple(head[i] + yb[i] * length * axes.DAZ_TO_BLENDER_SCALE for i in range(3))
    return head, tail, xb, yb, zb


def rotation_mode(bone):
    amap = _AXIS_MAP[bone["rotation_order"][0]]
    return "".join(amap[a] for a in bone["rotation_order"])


def channel_map(bone):
    """Daz rotation channel -> (Blender Euler index, sign): Daz channel = sign * Blender Euler angle (same unit).

    Follows `bone_frame`: with twist sign s, twist X maps X->+-Y (s), Y->X (-s), Z->Z; twist Y maps X->X (s),
    Y->Y (s), Z->Z; twist Z maps X->X, Y->Z (-s), Z->Y (s).
    """
    o = axes.quat_to_matrix(bone["orientation"])
    t = "XYZ".index(bone["rotation_order"][0])
    s = _twist_sign(bone, [_column(o, k) for k in range(3)], t)
    if t == 0:
        signs = {"X": s, "Y": -s, "Z": 1.0}
    elif t == 1:
        signs = {"X": s, "Y": s, "Z": 1.0}
    else:
        signs = {"X": 1.0, "Y": -s, "Z": s}
    amap = _AXIS_MAP[bone["rotation_order"][0]]
    return {a.lower(): ("XYZ".index(amap[a]), signs[a]) for a in "XYZ"}


def translation_map(bone):
    """3x3 rows: Blender pose location component i (metres, bone rest frame) = sum over Daz axes a of
    row[i][a] * Daz translation channel a (cm, the parent's rest axes, see SPEC "Space and units")."""
    _, _, xb, yb, zb = bone_frame(bone)
    daz_axes = [axes.vector_to_blender(e) for e in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))]
    s = axes.DAZ_TO_BLENDER_SCALE
    return [[s * sum(f[k] * d[k] for k in range(3)) for d in daz_axes] for f in (xb, yb, zb)]


# ------------------------------------------------------------------ report

class Report:
    def __init__(self, folder):
        self.folder = folder
        self.warnings = []
        self.objects = {}
        self.timings = {}
        self.pose_deviation_cm = {}
        self.follower_offsets = {}
        self.materials = []
        self.scene = {}  # scene settings the import changed: name -> [before, after]
        self.sliders = {}  # root figure id -> {"sliders", "helper_bones"}
        self.animation = None  # what animation.import_animation keyed (None: the package has none, or not asked)
        self.content_dirs = None  # Manifest.content_dirs (None: a package written before plan item 12.2)
        self.cameras = {}  # Camera record id -> what cameras.build_cameras made (plan item 19.1)
        self.lights = {}  # Light record id -> what lighting.build_lights made (plan item 19.2)

    def warn(self, text):
        self.warnings.append(text)

    def as_dict(self):
        return {
            "folder": self.folder,
            "objects": self.objects,
            "materials": self.materials,
            "warnings": self.warnings,
            "timings": self.timings,
            "pose_deviation_cm": self.pose_deviation_cm,
            "follower_offsets": self.follower_offsets,
            "scene": self.scene,
            "sliders": self.sliders,
            "animation": self.animation,
            "cameras": self.cameras,
            "lights": self.lights,
        }


# ------------------------------------------------------------------ meshes

MAX_UV_MAPS = 8  # Blender's limit per mesh (uv_layers.new returns None past it)


def _kept_uv_sets(rec, name, report):
    """The UV sets of rec's mesh that get a UV map: all of them, or past Blender's limit the active one and those the
    most faces' materials read (plan item 17.1), in package order."""
    sets = rec["mesh"]["uv_sets"]
    if len(sets) <= MAX_UV_MAPS:
        return sets
    reads = [((mat["properties"].get("UV Set") or {}).get("value")) for mat in rec["materials"]]
    faces = Counter(reads[k] if k < len(reads) else None for k in rec["mesh"]["face_materials"])
    active = rec["mesh"]["active_uv_set"]
    order = sorted(range(len(sets)), key=lambda i: (sets[i]["name"] != active, -faces[sets[i]["name"]], i))
    keep = sorted(order[:MAX_UV_MAPS])
    dropped = [sets[i]["name"] for i in order[MAX_UV_MAPS:]]
    report.warn(f"{name}: {len(sets)} UV sets, Blender keeps {MAX_UV_MAPS}; left out: {', '.join(dropped)}")
    return [sets[i] for i in keep]


def build_mesh_object(rec, name, collection, report, images, rest=None, uv_names=None):
    """Mesh object in the object's rest space (Blender metres). `rest` overrides Mesh.vertices (Daz cm); `uv_names`
    the UV maps its materials read (a shell's are its target's)."""
    m = rec["mesh"]
    verts = rest if rest is not None else m["vertices"]
    # plan item 15.2: foreach_set copies float32 and int32 buffers as they are (a list it converts item by item)
    me = bpy.data.meshes.new(name)
    me.vertices.add(m["vertex_count"])
    me.vertices.foreach_set("co", array("f", axes.points_to_blender_flat(verts)))
    faces = m["faces"]
    starts = array("i", accumulate(map(len, faces), initial=0))
    starts.pop()
    loop_verts = array("i", chain.from_iterable(faces))
    me.loops.add(len(loop_verts))
    me.loops.foreach_set("vertex_index", loop_verts)
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", starts)
    me.update(calc_edges=True)

    made = []
    for uvset in _kept_uv_sets(rec, name, report):
        layer = me.uv_layers.new(name=uvset["name"], do_init=False)
        if layer is None:
            report.warn(f"{name}: UV set {uvset['name']!r} left out (Blender could not add a UV map)")
            continue
        made.append(layer.name)
        coords = uvset["coords"]
        corners = chain.from_iterable(uvset["face_indices"])
        layer.uv.foreach_set("vector", array("f", chain.from_iterable(coords[k] for k in corners)))
        if uvset["name"] == m["active_uv_set"]:
            me.uv_layers.active_index = len(made) - 1
            layer.active_render = True

    attr = me.attributes.new("daz_face_group", "INT", "FACE")
    attr.data.foreach_set("value", array("i", m["face_group_indices"]))

    if uv_names is None:
        uv_names = made
    # each material's area (m^2): emission in lm or W is per area (plan item 19.2)
    face_area = np.empty(len(me.polygons), dtype=np.float64)
    me.polygons.foreach_get("area", face_area)
    areas = np.bincount(np.asarray(m["face_materials"], dtype=np.int64), weights=face_area,
                        minlength=len(rec["materials"])) if len(face_area) else np.zeros(len(rec["materials"]))
    for i, mat in enumerate(rec["materials"]):
        me.materials.append(shading.build_material(mat, rec["label"], report, images, uv_names,
                                                   area=float(areas[i])))
    me.polygons.foreach_set("material_index", array("i", m["face_materials"]))
    shading.set_bump_distances(me)
    me.shade_smooth()
    me.update()

    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    src = rec["source"]
    obj["dbb_id"] = rec["id"]
    obj["dbb_name"] = rec["name"]
    obj["dbb_label"] = rec["label"]
    obj["dbb_asset_url"] = src["asset_url"] or ""
    obj["dbb_geometry_url"] = src["geometry_url"] or ""
    obj["dbb_vertex_count"] = src["vertex_count"]
    obj["dbb_face_groups"] = list(m["face_groups"])
    obj["dbb_package"] = report.folder
    if report.content_dirs is not None:  # Daz Studio's content directories (plan item 12.2), a JSON list
        obj["dbb_content_dirs"] = json.dumps(report.content_dirs)
    # for "Blender to Daz": the topology a morph must keep, and counts that explain a changed mesh
    obj["dbb_topology"] = dson.topology_fingerprint(m["vertex_count"], faces)
    obj["dbb_edge_count"] = len(me.edges)
    obj["dbb_face_count"] = len(faces)
    obj["dbb_loop_count"] = len(loop_verts)
    return obj


def _key_points(kb):
    return getattr(kb, "points", None) or kb.data


def key_coordinates(basis, deltas):
    """Flat float32 coordinates of a shape key: `basis` (flat Blender coordinates, a float64 array) plus the Morph
    deltas [vertex, dx, dy, dz] (Daz cm), each axes.vector_to_blender of the delta in metres. Plan item 15.2: the sums
    are the doubles of adding point by point (a vertex appears once, rule 9), rounded to float32 once, as foreach_set
    rounded a list of them; foreach_set copies a float32 array as it is."""
    co = np.array(basis, dtype=np.float64).reshape(-1, 3)
    d = np.array(deltas, dtype=np.float64).reshape(-1, 4)
    if len(d):
        i = d[:, 0].astype(np.intp)
        s = axes.DAZ_TO_BLENDER_SCALE
        co[i, 0] += d[:, 1] * s
        co[i, 1] += -(d[:, 3] * s)
        co[i, 2] += d[:, 2] * s
    return co.astype(np.float32).ravel()


def put_shape_key(obj, mo, basis):
    """The Morph record `mo` as the shape key of its name on `obj` (made when missing): `basis` (flat Blender
    coordinates, float64 array) plus its deltas. Returns (key, made) and the entry for obj["dbb_morphs"]."""
    keys = obj.data.shape_keys
    kb = keys.key_blocks.get(mo["name"]) if keys else None
    made = kb is None
    if made:
        kb = obj.shape_key_add(name=mo["name"], from_mix=False)
    _key_points(kb).foreach_set("co", key_coordinates(basis, mo["deltas"]))
    lo = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["min"])))
    hi = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["max"])))
    if hi <= lo:
        lo, hi = min(lo, 0.0), max(hi, 1.0)
    kb.slider_min, kb.slider_max = lo, hi
    if made:
        kb.value = float(mo["value"])  # since Blender 5.0 a new key starts at 1.0
    # value: what the morph was imported at, the shape a displacement bake measures from (bake.py)
    meta = {"name": mo["name"], "label": mo["label"], "group": mo["group"], "kind": mo["kind"],
            "min": float(mo["min"]), "max": float(mo["max"]), "source_url": mo["source_url"] or "",
            "value": float(mo["value"])}
    return kb, made, meta


def add_shape_keys(obj, rec, rest=None):
    morphs = rec["morphs"]
    if not morphs:
        return
    basis = np.array(axes.points_to_blender_flat(rest if rest is not None else rec["mesh"]["vertices"]))
    obj.shape_key_add(name="Basis", from_mix=False)
    obj["dbb_morphs"] = [put_shape_key(obj, mo, basis)[2] for mo in morphs]


FORMULAS = "dbb_formulas"  # on a figure's mesh object: what its drivers are made from (plan item 14.3), JSON


def store_formulas(obj, rec):
    """Keeps on the mesh object of the figure record `rec` what add_correctives drives it from (format/SPEC.md "Slider
    updates"): controls, morph kinds (and bases), driven channels, offsets, scales, centres and ends (plan item 21.2
    makes the rest skeleton from them), skeleton and pose channels; the record's id and the id of the figure it is
    fitted to (plan item 21.2 drives a fitted figure again from its chain, `_fitted_chain`)."""
    obj[FORMULAS] = json.dumps({
        "id": rec["id"], "conform_target": rec.get("conform_target"),
        "controls": rec.get("controls", []),
        "morphs": [dict({"name": m["name"], "kind": m["kind"], "control": m["control"]},
                        **({"base": m["base"]} if "base" in m else {}))
                   for m in rec["morphs"] if m["kind"] != "shape"],
        "driven_channels": rec.get("driven_channels", []), "offset_channels": rec.get("offset_channels", []),
        "scale_channels": rec.get("scale_channels", []),
        "driven_pivots": rec.get("driven_pivots", []), "skeleton": rec.get("skeleton", []),
        "pose": [{"bone": p["bone"], "rotation": p["rotation"], "translation": p["translation"]}
                 for p in rec.get("pose", [])],
    }, separators=(",", ":"))


def kept_formulas(obj):
    """What store_formulas kept on `obj` (a dict), or None for a mesh imported without it."""
    raw = obj.get(FORMULAS)
    return json.loads(raw) if raw else None


def add_vertex_groups(obj, weights):
    for bone, entries in weights.items():
        vg = obj.vertex_groups.new(name=bone)
        by_weight = defaultdict(list)
        for i, w in entries:
            by_weight[w].append(i)
        for w, idx in by_weight.items():
            vg.add(idx, w, "REPLACE")


# ------------------------------------------------------------------ armatures

def _object_mode(context):
    if context.object and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def _edit_bones(context, arm_obj, add):
    """Run `add(edit_bones)` in edit mode on `arm_obj`."""
    _object_mode(context)
    for o in context.view_layer.objects.selected:
        o.select_set(False)
    context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        add(arm_obj.data.edit_bones)
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")


def set_bone_frame(eb, bone):
    """Put the edit bone `eb` where the Daz bone record `bone` is (bone_frame): head, tail and roll."""
    head, tail, xb, yb, zb = bone_frame(bone)
    eb.head = head
    eb.tail = tail
    m = Matrix(((xb[0], yb[0], zb[0], head[0]),
                (xb[1], yb[1], zb[1], head[1]),
                (xb[2], yb[2], zb[2], head[2]),
                (0.0, 0.0, 0.0, 1.0)))
    length = eb.length
    eb.matrix = m
    eb.length = length


def _add_edit_bone(ebs, bone, parent_name):
    eb = ebs.new(bone["name"])
    set_bone_frame(eb, bone)
    eb.use_connect = False
    eb.use_inherit_rotation = True
    eb.inherit_scale = "FULL"
    eb.use_deform = True
    if parent_name and parent_name in ebs:
        eb.parent = ebs[parent_name]
    return eb


def store_bone_data(arm_obj, b, follower=None):
    """Keep the Daz bone frame on the Blender bone: "Blender to Daz" turns poses back into Daz channels with it."""
    bone = arm_obj.data.bones[b["name"]]
    bone["dbb_label"] = b["label"]
    bone["dbb_center"] = [float(v) for v in b["center"]]
    bone["dbb_orientation"] = [float(v) for v in b["orientation"]]
    bone["dbb_rotation_order"] = b["rotation_order"]
    bone["dbb_inherits_scale"] = bool(b["inherits_scale"])
    bone["dbb_parent"] = b["parent"] or ""
    if follower:
        bone["dbb_follower"] = follower  # a bone of a fitted figure (e.g. the tongue of Genesis 9 Mouth)


def build_armature(context, rec, collection):
    arm = bpy.data.armatures.new(rec["label"])
    arm_obj = bpy.data.objects.new(rec["label"], arm)
    collection.objects.link(arm_obj)
    arm_obj.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
    arm_obj.show_in_front = True

    def add(ebs):
        for b in rec["skeleton"]:
            _add_edit_bone(ebs, b, b["parent"])

    _edit_bones(context, arm_obj, add)
    for b in rec["skeleton"]:
        pb = arm_obj.pose.bones[b["name"]]
        pb.rotation_mode = rotation_mode(b)
        store_bone_data(arm_obj, b)
    arm_obj["dbb_id"] = rec["id"]
    arm_obj["dbb_name"] = rec["name"]
    arm_obj["dbb_label"] = rec["label"]
    arm_obj["dbb_asset_url"] = rec["source"]["asset_url"] or ""
    if rec.get("node"):  # the figure node's channel frame, for animation back to Daz (format/SPEC.md "Animation")
        node = rec["node"]
        arm_obj["dbb_node"] = {"center": [float(v) for v in node["center"]],
                               "orientation": [float(v) for v in node["orientation"]],
                               "rotation_order": str(node["rotation_order"])}
    return arm_obj


def merge_bones(context, arm_obj, follower):
    """Add the follower's bones the armature lacks (e.g. tongue bones of Genesis 9 Mouth)."""
    have = set(arm_obj.data.bones.keys())
    extra = [b for b in follower["skeleton"] if b["name"] not in have]
    if not extra:
        return []

    def add(ebs):
        for b in extra:
            _add_edit_bone(ebs, b, b["parent"])

    _edit_bones(context, arm_obj, add)
    for b in extra:
        arm_obj.pose.bones[b["name"]].rotation_mode = rotation_mode(b)
        store_bone_data(arm_obj, b, follower["id"])
    return [b["name"] for b in extra]


def apply_pose(arm_obj, figure_rec, world_by_bone, order):
    """Set every pose bone so its posed transform equals Daz's (`world_by_bone`: rest-to-world, Daz space)."""
    f_inv = mat_inverse(figure_rec["world_matrix"])
    posed = {}
    bones = arm_obj.data.bones
    for name in order:
        if name not in world_by_bone or name not in bones:
            continue
        a = axes.matrix_to_blender(pose.mat_mul(f_inv, world_by_bone[name]))  # armature space, rest -> posed
        posed[name] = a
        bone = bones[name]
        rest = to_lists(bone.matrix_local)
        parent = bone.parent
        rel = a
        if parent is not None and parent.name in posed:
            rel = pose.mat_mul(mat_inverse(posed[parent.name]), a)
        basis = pose.mat_mul(pose.mat_mul(mat_inverse(rest), rel), rest)
        arm_obj.pose.bones[name].matrix_basis = Matrix(basis)


# ------------------------------------------------------------------ package

def _figure_root(rec, objects):
    seen = set()
    while rec["conform_target"] and rec["conform_target"] in objects and rec["id"] not in seen:
        seen.add(rec["id"])
        rec = objects[rec["conform_target"]]
    return rec


def _fitted_chain(rec, objects):
    """`rec` and the figures it is fitted to, nearest first (format/SPEC.md rule 12: a fitted figure's controls may
    read their bones, which share the root's armature)."""
    chain, seen = [rec], {rec["id"]}
    while chain[-1]["conform_target"] in objects and chain[-1]["conform_target"] not in seen:
        chain.append(objects[chain[-1]["conform_target"]])
        seen.add(chain[-1]["id"])
    return chain


def _by_bone(chain, key):
    """Bone name -> entry of each record's `key` ("skeleton" or "pose"), the nearest record's first."""
    out = {}
    for r in reversed(chain):
        out.update({x["name" if key == "skeleton" else "bone"]: x for x in r[key]})
    return out


def _follower_rest(follower, root, report):
    """Follower rest shape with Daz's follow offsets: a follower bone takes the target bone's transform about the
    follower's own centre, so where the two centres differ Daz moves the weighted vertices by the difference."""
    centers = {b["name"]: b["center"] for b in root["skeleton"]}
    verts = [list(v) for v in follower["mesh"]["vertices"]]
    moved = {}
    for b in follower["skeleton"]:
        if b["name"] not in centers or b["name"] not in follower["skin"]["weights"]:
            continue
        d = [centers[b["name"]][i] - b["center"][i] for i in range(3)]
        if max(abs(x) for x in d) <= FOLLOWER_OFFSET_CM:
            continue
        moved[b["name"]] = max(abs(x) for x in d)
        for i, w in follower["skin"]["weights"][b["name"]]:
            for k in range(3):
                verts[i][k] += w * d[k]
    if moved:
        report.follower_offsets[follower["id"]] = moved
        return verts
    return None


def _drive_from(target_obj, obj, rec, only=None):
    """Shape keys of a fitted object follow the key of the same name on the figure it is fitted to (Daz's
    auto-follow; format/SPEC.md rule 13), except correctives with a control of their own (add_correctives).
    `only`: just these key names, their drivers made anew (a slider update)."""
    if not obj.data.shape_keys or not target_obj.data.shape_keys:
        return 0
    src = target_obj.data.shape_keys
    own = {m["name"] for m in rec["morphs"] if m["control"]}
    n = 0
    for kb in obj.data.shape_keys.key_blocks[1:]:
        if kb.name not in src.key_blocks or kb.name in own or (only is not None and kb.name not in only):
            continue
        if only is not None:
            kb.driver_remove("value")
        # the figure's key can leave the follower's own range: a key below its base (a shape slider) is negative
        kb.slider_min, kb.slider_max = -SHAPE_KEY_LIMIT, SHAPE_KEY_LIMIT
        drv = new_driver(kb, "value").driver
        drv.type = "AVERAGE"
        var = drv.variables.new()
        var.name = "value"
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = "KEY"
        var.targets[0].id = src
        var.targets[0].data_path = f'key_blocks["{kb.name}"].value'
        n += 1
    return n


# ------------------------------------------------------------------ fitted to a figure already in Blender

def _rest_coords(me):
    """Flat rest coordinates (Blender metres) of a mesh: its reference shape key's when it has shape keys."""
    pts = me.shape_keys.reference_key.data if me.shape_keys else me.vertices
    flat = [0.0] * (3 * len(pts))
    pts.foreach_get("co", flat)
    return flat


def _figure_rig(mesh_obj):
    """The armature a figure mesh imported from Daz deforms with (its own: same dbb_id), or None."""
    for m in mesh_obj.modifiers:
        if m.type == "ARMATURE" and m.object is not None and m.object.get("dbb_id") == mesh_obj.get("dbb_id"):
            return m.object
    return None


def _corrective_shift(mesh_obj):
    """Flat offsets (Blender metres) that take `mesh_obj`'s rest shape to the one a package measures when the morphs
    that read the pose and a shape slider are correctives there, at 0 rather than at their `base`: a package exported
    without the shape groups (format/SPEC.md "Shapes and morphs", "Sliders"; Genesis 9's BaseAnime eye morphs read the
    eyes' rest turn and Base Anime Head). None when the figure has no such morph away from 0 at rest."""
    keys = mesh_obj.data.shape_keys
    kept = kept_formulas(mesh_obj)
    if keys is None or kept is None:
        return None
    controls = {c["id"]: c for c in kept.get("controls", [])}
    memo = {}

    def reads_bone(cid, seen=()):
        if cid not in memo:
            c = controls.get(cid)
            memo[cid] = c is not None and cid not in seen and any(
                "bone" in i["source"] or ("control" in i["source"] and reads_bone(i["source"]["control"], seen + (cid,)))
                for i in c.get("inputs", []))
        return memo[cid]

    shift = None
    for m in kept.get("morphs", []):
        b = float(m.get("base", 0.0))
        kb = keys.key_blocks.get(m["name"])
        if abs(b) < 1e-12 or not m.get("control") or kb is None or kb == keys.reference_key or \
                not reads_bone(m["control"]):
            continue
        n = 3 * len(kb.data)
        a, r = np.empty(n, dtype=np.float32), np.empty(n, dtype=np.float32)
        kb.data.foreach_get("co", a)
        kb.relative_key.data.foreach_get("co", r)
        d = -b * (a.astype(np.float64) - r)
        shift = d if shift is None else shift + d
    return shift


def _fit_problem(mesh_obj, rig, fitted):
    """None when `mesh_obj` and `rig` are the figure `fitted` (Object.fitted_to) names: its bone centres and rest-shape
    samples within FIT_TOLERANCE_CM, its rest shape as imported or as a package exported without its shape groups
    measures it (`_corrective_shift`); else what differs."""
    bones = rig.data.bones
    for name, c in fitted["centers"].items():
        bone = bones.get(name)
        if bone is None or "dbb_center" not in bone:
            return f"no bone {name}"
        if max(abs(a - b) for a, b in zip(bone["dbb_center"], c)) > FIT_TOLERANCE_CM:
            return f"joint {name} moved"
    co = _rest_coords(mesh_obj.data)
    tol = FIT_TOLERANCE_CM * axes.DAZ_TO_BLENDER_SCALE
    want = [(i, axes.point_to_blender((x, y, z))) for i, x, y, z in fitted["samples"]]

    def fits(shift):
        return all(max(abs(co[3 * i + k] + (shift[3 * i + k] if shift is not None else 0.0) - w[k])
                       for k in range(3)) <= tol for i, w in want)

    if fits(None):
        return None
    shift = _corrective_shift(mesh_obj)
    return None if shift is not None and fits(shift) else "another rest shape"


def find_fitted_figure(context, fitted):
    """(figure mesh, armature, None) for the figure of the scene that `fitted` (Object.fitted_to) names (format/SPEC.md
    "Fitted to a figure not in the package"), else (None, None, why not)."""
    named, foreign = [], None
    for obj in context.scene.objects:
        if obj.type != "MESH" or obj.get("dbb_name") != fitted["name"] \
                or (obj.get("dbb_asset_url") or "") != (fitted["asset_url"] or "") \
                or obj.get("dbb_vertex_count") != fitted["vertex_count"] \
                or len(obj.data.vertices) != fitted["vertex_count"]:
            continue
        rig = _figure_rig(obj)
        if rig is not None:
            named.append((obj, rig))
        elif foreign is None:  # deformed by a rig Rigify generated (it marks its data with rig_id), not by Ferry's
            foreign = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None
                            and m.object.type == "ARMATURE" and "rig_id" in m.object.data), None)
    if not named:
        if foreign is not None:
            return None, None, (f"{fitted['label']} in this scene is deformed by the Rigify rig {foreign.name}, not by "
                                f"its Daz bones (a Rigify rig not made by Ferry)")
        return None, None, f"no {fitted['label']} from Daz Studio in this scene"
    fits, why = [], None
    for obj, rig in named:
        problem = _fit_problem(obj, rig, fitted)
        if problem is None:
            fits.append((obj, rig))
        else:
            why = problem
    if not fits:
        if any(DAZ_SHAPE in rig for _obj, rig in named):  # plan item 21.2
            return None, None, (f"{fitted['label']} in this scene has another shape ({why}): its shape was applied in "
                                f"Blender, which Daz Studio does not have, or sent to Daz Studio without being "
                                f"applied in Blender")
        return None, None, (f"{fitted['label']} in this scene has another shape ({why}): changed in Daz Studio since, "
                            f"or exported with other morphs")
    if len(fits) > 1:
        active = context.view_layer.objects.active
        chosen = [f for f in fits if f[0].select_get() or f[1].select_get() or active in f]
        if len(chosen) != 1:
            return None, None, f"{len(fits)} figures {fitted['label']} fit: select the one to attach to"
        fits = chosen
    obj, rig = fits[0]  # Ferry's Rigify rig only poses the Daz bones, which still deform the figure (plan item 14.1)
    return obj, rig, None


def attached_root(rig, mesh_obj, rid):
    """A stand-in record for a figure already in the scene (plan item 12.4), with what the follower code reads of its
    root: the bones of its armature that came from Daz (Bone records from the data import kept on them)."""
    skeleton = []
    for bone in rig.data.bones:
        if "dbb_center" not in bone:
            continue  # a helper bone
        skeleton.append({
            "name": bone.name, "label": bone.get("dbb_label", bone.name), "parent": bone.get("dbb_parent") or None,
            "center": [float(v) for v in bone["dbb_center"]],
            # on the twist axis, on the same side as Daz's end point (bone_frame): what channel_map needs
            "end": list(axes.point_to_daz(tuple(bone.tail_local))),
            "orientation": [float(v) for v in bone["dbb_orientation"]],
            "rotation_order": str(bone["dbb_rotation_order"]),
            "inherits_scale": bool(bone.get("dbb_inherits_scale", True)),
        })
    return {"id": rid, "type": "figure", "label": mesh_obj.get("dbb_label", mesh_obj.name), "conform_target": None,
            "skeleton": skeleton, "pose": [], "morphs": [], "controls": []}


REST_CONTROL = "(fitted_to rest)"  # a control fixed at 0, read in place of a bone the importer does not have


def rest_bone_sources(rec):
    """A figure fitted to a figure that is not in the scene comes in on its own (plan item 12.4): its controls' inputs
    that read that figure's bones (rule 12) read them at rest instead, through a control fixed at 0. Returns how many
    inputs changed."""
    bones = {b["name"] for b in rec["skeleton"]}
    n = 0
    for c in rec.get("controls", []):
        for inp in c["inputs"]:
            if "bone" in inp["source"] and inp["source"]["bone"] not in bones:
                inp["source"] = {"control": REST_CONTROL}
                n += 1
    if n:
        rec["controls"].append({"id": REST_CONTROL, "label": "Rest", "group": "", "value": 0.0, "min": 0.0,
                                "max": 0.0, "clamped": True, "slider": False, "inputs": []})
    return n


def pose_attached_bones(rig, rec, root, names):
    """The bones an attached object added to the figure's armature (`names`, merge_bones) take their own pose relative
    to their parents as Daz has it, whatever the armature's pose. A follower bone's Daz matrix is its figure bone's
    moved by the difference of the two centres (_follower_rest), so a parent of the figure's is measured as the
    figure's, as apply_pose does on a whole import."""
    world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
    own = {b["name"]: b for b in rec["skeleton"]}
    figure = {b["name"]: b["center"] for b in root["skeleton"]}
    for name in names:
        p = own[name]["parent"]
        if p is None or p not in world or name not in world:
            continue
        parent = world[p]
        if p in figure and p not in names:
            parent = pose.mat_mul(parent, pose.translation([own[p]["center"][k] - figure[p][k] for k in range(3)]))
        rel = axes.matrix_to_blender(pose.mat_mul(mat_inverse(parent), world[name]))
        rest = to_lists(rig.data.bones[name].matrix_local)
        rig.pose.bones[name].matrix_basis = Matrix(pose.mat_mul(pose.mat_mul(mat_inverse(rest), rel), rest))


# ------------------------------------------------------------------ geografts

def _set_attribute(me, name, type_, domain, values):
    attr = me.attributes.get(name)
    if attr is None:
        attr = me.attributes.new(name, type_, domain)
    attr.data.foreach_set("value", values)


def _named_attribute(nodes, name, data_type):
    n = nodes.new("GeometryNodeInputNamedAttribute")
    n.data_type = data_type
    n.inputs["Name"].default_value = name
    return n.outputs["Attribute"]


def _active_uv(obj):
    uv = obj.data.uv_layers.active
    return uv.name if uv is not None else None


def build_graft_weld(target, grafts):
    """A geometry nodes modifier on `target` that shows Daz's welded mesh (format/SPEC.md "Geografts"): each graft's
    evaluated mesh is joined in, its paired vertices are moved onto the target's and merged with them, and the faces
    the grafts hide are left out. Both objects keep their own vertices, so shape keys and morphs stay Daz's."""
    ng = bpy.data.node_groups.new(f"{GRAFT_MODIFIER} ({target.name})", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    g_in = nodes.new("NodeGroupInput")
    g_out = nodes.new("NodeGroupOutput")
    join = nodes.new("GeometryNodeJoinGeometry")
    target_uv = _active_uv(target)
    # Join Geometry puts the newest link first (measured in Blender 5.2 and 5.3): link the grafts last to first,
    # then the target, so the target's vertices come first and keep their indices
    for graft in reversed(grafts):
        info = nodes.new("GeometryNodeObjectInfo")
        info.transform_space = "RELATIVE"
        info.inputs["Object"].default_value = graft
        # paired vertices where the target's are (Daz draws the target's vertex)
        sample = nodes.new("GeometryNodeSampleIndex")
        sample.data_type = "FLOAT_VECTOR"
        sample.domain = "POINT"
        links.new(g_in.outputs[0], sample.inputs["Geometry"])
        links.new(nodes.new("GeometryNodeInputPosition").outputs[0], sample.inputs["Value"])
        links.new(_named_attribute(nodes, GRAFT_PAIR, "INT"), sample.inputs["Index"])
        move = nodes.new("GeometryNodeSetPosition")
        links.new(info.outputs["Geometry"], move.inputs["Geometry"])
        links.new(_named_attribute(nodes, GRAFT_WELD, "BOOLEAN"), move.inputs["Selection"])
        links.new(sample.outputs["Value"], move.inputs["Position"])
        geometry = move.outputs["Geometry"]
        # materials that read the active UV map find the graft's under the target's name
        graft_uv = _active_uv(graft)
        if target_uv and graft_uv and graft_uv != target_uv:
            store = nodes.new("GeometryNodeStoreNamedAttribute")
            store.data_type = "FLOAT2"
            store.domain = "CORNER"
            store.inputs["Name"].default_value = target_uv
            links.new(geometry, store.inputs["Geometry"])
            links.new(_named_attribute(nodes, graft_uv, "FLOAT_VECTOR"), store.inputs["Value"])
            geometry = store.outputs["Geometry"]
        links.new(geometry, join.inputs[0])
    links.new(g_in.outputs[0], join.inputs[0])
    hide = nodes.new("GeometryNodeDeleteGeometry")
    hide.domain = "FACE"
    hide.mode = "EDGE_FACE"  # keep every vertex: the target's vertex indices stay Daz's
    links.new(join.outputs[0], hide.inputs["Geometry"])
    links.new(_named_attribute(nodes, GRAFT_HIDDEN, "BOOLEAN"), hide.inputs["Selection"])
    weld = nodes.new("GeometryNodeMergeByDistance")
    links.new(hide.outputs[0], weld.inputs["Geometry"])
    links.new(_named_attribute(nodes, GRAFT_WELD, "BOOLEAN"), weld.inputs["Selection"])
    weld.inputs["Distance"].default_value = WELD_DISTANCE_M
    links.new(weld.outputs[0], g_out.inputs[0])
    for i, n in enumerate(nodes):
        n.location = (200.0 * (i % 8), -200.0 * (i // 8))
    mod = target.modifiers.new(GRAFT_MODIFIER, "NODES")
    mod.node_group = ng
    return mod


def setup_grafts(objects, made, report):
    """Mark the welded vertices and hidden faces, weld every geograft into its target and hide the graft object
    (its mesh is drawn as part of the target's). Returns the ids of the grafts."""
    by_target = defaultdict(list)
    for rec in objects.values():
        graft = rec.get("graft") if rec["type"] == "figure" else None
        if graft is None or rec["conform_target"] not in made or rec["id"] not in made:
            continue
        by_target[rec["conform_target"]].append(rec)
    done = []
    for tid, recs in by_target.items():
        target = made[tid]
        tme = target.data
        weld = [False] * len(tme.vertices)
        hidden = [False] * len(tme.polygons)
        objs = []
        for rec in recs:
            obj = made[rec["id"]]
            pair = [-1] * len(obj.data.vertices)
            own_weld = [False] * len(obj.data.vertices)
            for g, t in rec["graft"]["vertex_pairs"]:
                pair[g] = t
                own_weld[g] = True
                weld[t] = True
            for f in rec["graft"]["hidden_faces"]:
                hidden[f] = True
            _set_attribute(obj.data, GRAFT_PAIR, "INT", "POINT", pair)
            _set_attribute(obj.data, GRAFT_WELD, "BOOLEAN", "POINT", own_weld)
            obj["dbb_graft_target"] = target
            obj.hide_set(True)
            obj.hide_render = True
            objs.append(obj)
            done.append(rec["id"])
            report.objects[rec["id"]]["graft"] = {"target": target.name, "pairs": len(rec["graft"]["vertex_pairs"]),
                                                  "hidden_faces": len(rec["graft"]["hidden_faces"])}
        _set_attribute(tme, GRAFT_WELD, "BOOLEAN", "POINT", weld)
        _set_attribute(tme, GRAFT_HIDDEN, "BOOLEAN", "FACE", hidden)
        build_graft_weld(target, objs)
    return done


# ------------------------------------------------------------------ shells

def build_shell(obj, target, shell, hidden_attr):
    """A geometry nodes modifier on the shell's empty object `obj` that draws it as Daz does (format/SPEC.md
    "Shells"): `target` as it is deformed (pose, shape keys, grafts, subdivision), pushed out along its vertex normals
    by the offset, without the faces the target's face attribute `hidden_attr` marks (hidden materials and face
    groups) and the faces of materials the shell does not list (a welded graft's), each shown face with the shell's
    material for its target material."""
    ng = bpy.data.node_groups.new(f"{SHELL_MODIFIER} ({obj.name})", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    nodes.new("NodeGroupInput")
    g_out = nodes.new("NodeGroupOutput")
    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    info.inputs["Object"].default_value = target
    # normals of the whole target mesh, as Daz pushes the whole mesh
    push = nodes.new("GeometryNodeSetPosition")
    links.new(info.outputs["Geometry"], push.inputs["Geometry"])
    scale = nodes.new("ShaderNodeVectorMath")
    scale.operation = "SCALE"
    links.new(nodes.new("GeometryNodeInputNormal").outputs["Normal"], scale.inputs[0])
    scale.inputs["Scale"].default_value = shell["offset"] * axes.DAZ_TO_BLENDER_SCALE
    links.new(scale.outputs["Vector"], push.inputs["Offset"])
    geometry = push.outputs["Geometry"]
    # by material index, not by material: the target's own materials may be replaced (by the user, or a test's mask)
    # without taking the shell away; a welded graft's faces come after the target's materials
    n_target = len(target.data.materials)
    shown = [(k, s) for k, s in enumerate(shell["materials"]) if s is not None and k < n_target]
    index = nodes.new("GeometryNodeInputMaterialIndex")
    selection, keep = {}, None
    for k, _ in shown:
        sel = nodes.new("FunctionNodeCompare")
        sel.data_type = "INT"
        sel.operation = "EQUAL"
        a, b = [s for s in sel.inputs if s.type == "INT"][:2]
        links.new(index.outputs[0], a)
        b.default_value = k
        selection[k] = sel.outputs["Result"]
        if keep is None:
            keep = selection[k]
        else:
            either = nodes.new("FunctionNodeBooleanMath")
            either.operation = "OR"
            links.new(keep, either.inputs[0])
            links.new(selection[k], either.inputs[1])
            keep = either.outputs[0]
    drop = nodes.new("GeometryNodeDeleteGeometry")
    drop.domain = "FACE"
    drop.mode = "EDGE_FACE"  # keep every vertex: vertex i is the target's vertex i, as in Daz
    links.new(geometry, drop.inputs["Geometry"])
    if keep is None:
        drop.inputs["Selection"].default_value = True
    else:
        draw = nodes.new("FunctionNodeBooleanMath")
        draw.operation = "NIMPLY"  # a listed material and not hidden on the target
        links.new(keep, draw.inputs[0])
        links.new(_named_attribute(nodes, hidden_attr, "BOOLEAN"), draw.inputs[1])
        undrawn = nodes.new("FunctionNodeBooleanMath")
        undrawn.operation = "NOT"
        links.new(draw.outputs[0], undrawn.inputs[0])
        links.new(undrawn.outputs[0], drop.inputs["Selection"])
    geometry = drop.outputs["Geometry"]
    for k, s in shown:
        assign = nodes.new("GeometryNodeSetMaterial")
        links.new(geometry, assign.inputs["Geometry"])
        links.new(selection[k], assign.inputs["Selection"])
        assign.inputs["Material"].default_value = obj.data.materials[s]
        geometry = assign.outputs["Geometry"]
    links.new(geometry, g_out.inputs[0])
    for i, n in enumerate(nodes):
        n.location = (200.0 * (i % 8), -200.0 * (i // 8))
    mod = obj.modifiers.new(SHELL_MODIFIER, "NODES")
    mod.node_group = ng
    return mod


def setup_shells(objects, made, report):
    """Give every shell whose target was imported its modifier; warn about the others."""
    for rec in objects.values():
        shell = rec.get("shell")
        if shell is None or rec["id"] not in made:
            continue
        if shell["target"] not in made:
            report.warn(f"{rec['label']}: shell target {shell['target']} not imported; shell not drawn")
            continue
        obj, target = made[rec["id"]], made[shell["target"]]
        drawn = shells.drawn_faces(objects[shell["target"]], shell)
        n = 0
        while f"{SHELL_HIDDEN}{n}" in target.data.attributes:
            n += 1
        _set_attribute(target.data, f"{SHELL_HIDDEN}{n}", "BOOLEAN", "FACE", [not d for d in drawn])
        build_shell(obj, target, shell, f"{SHELL_HIDDEN}{n}")
        obj["dbb_shell_target"] = target
        report.objects[rec["id"]]["shell"] = {
            "target": target.name, "offset_cm": shell["offset"], "drawn_faces": sum(drawn),
            "hidden_materials": sum(1 for s in shell["materials"] if s is None),
            "hidden_face_groups": sum(1 for g in shell["face_groups"] if not g),
        }


DEG = 180.0 / math.pi


def prop_path(name):
    return f'["{bpy.utils.escape_identifier(name)}"]'


def new_driver(owner, path, index=None):
    """owner.driver_add(path[, index]) with no keyframes on its F-curve, so that the property gets the driver's value
    as it is: Blender 5.2 and 5.3 give a new driver two Bezier keys on the identity line, which turn values within
    about 1e-4 of 0 into 0 (measured: 3e-5 gives 0.0; a moved joint centre is often that small)."""
    fc = owner.driver_add(path) if index is None else owner.driver_add(path, index)
    fc.keyframe_points.clear()
    return fc


def _scripted_driver(fcurve, expr, rig, variables, slots=frozenset()):
    """Make `fcurve`'s driver the simple expression `expr` over `variables` (name -> key of
    `formula.plan_drivers`: ("bone", bone, Blender Euler index), ("slider", control id) or ("control", control id), the
    last two custom properties of `rig`; a slider in `slots` is read with its ARKit names added, `arkit_slots`).
    Returns a problem string or None."""
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    for name, key in variables.items():
        var = drv.variables.new()
        var.name = name
        t = var.targets[0]
        if key[0] == "bone":
            var.type = "TRANSFORMS"
            t.id = rig
            t.bone_target = key[1]
            t.transform_type = "ROT_" + "XYZ"[key[2]]
            t.transform_space = "LOCAL_SPACE"  # constraints included (Rigify), parents not
            t.rotation_mode = "AUTO"  # the bone's own Euler order: the Daz channels
        else:
            var.type = "SINGLE_PROP"
            t.id_type = "OBJECT"
            t.id = rig
            if key[0] != "slider":
                t.data_path = prop_path(sliders.hidden_name(key[1]))
            else:
                t.data_path = prop_path(arkit.own_property(key[1]) if key[1] in slots else
                                        sliders.property_name(key[1]))
    drv.expression = expr
    if drv.expression != expr:
        return f"expression cut to {len(drv.expression)} characters"
    if not drv.is_simple_expression:
        return "not a simple expression"
    return None


def read_channels_below(rig):
    """Bone variables of `rig`'s drivers that read a bone at or below one the driver's value poses (Genesis 8's
    metatarsals follow the toes hanging from them) read that bone's own channel (SINGLE_PROP) instead of its transform
    with constraints (LOCAL_SPACE): Blender evaluates such a variable after the bone's whole pose, and so after the
    parent the driver turns, which then lags one evaluation (platform-facts.md "Motion files"). A driver's value poses
    its own bone, the bones a slider helper's constraints add it to, and, through a control property (an
    intermediate), what reads that property. Constraints on the bone read (Rigify) no longer reach those drivers.
    Returns how many variables changed."""
    ad = rig.animation_data
    if ad is None:
        return 0
    fcs = list(ad.drivers)
    added_to = {}  # helper bone -> the bones whose slider constraints add it
    for pb in rig.pose.bones:
        for c in pb.constraints:
            if not c.name.startswith(SLIDER_CONSTRAINT):
                continue
            for sub in ([t.subtarget for t in c.targets] if c.type == "ARMATURE" else [getattr(c, "subtarget", "")]):
                if sub:
                    added_to.setdefault(sub, set()).add(pb.name)
    readers = {}  # control property path of the rig -> driver F-curves reading it
    for fc in fcs:
        for v in fc.driver.variables:
            t = v.targets[0]
            if v.type == "SINGLE_PROP" and t.id == rig and t.data_path.startswith('["'):
                readers.setdefault(t.data_path, []).append(fc)
    memo = {}

    def poses(fc, seen=frozenset()):
        key = (fc.data_path, fc.array_index)
        if key not in memo:
            p, out = fc.data_path, set()
            if p.startswith('pose.bones["'):
                name = p.split('"')[1]
                out = {name} | added_to.get(name, set())
            elif p.startswith('["') and key not in seen:
                for g in readers.get(p, ()):
                    out |= poses(g, seen | {key})
            memo[key] = out
        return memo[key]

    bones, changed = rig.data.bones, 0
    for fc in fcs:
        for v in fc.driver.variables:
            t = v.targets[0]
            if v.type != "TRANSFORMS" or t.id != rig or not t.bone_target or not t.transform_type.startswith("ROT_"):
                continue
            posed = poses(fc)
            b = bones.get(t.bone_target)
            while b is not None and b.name not in posed:
                b = b.parent
            if b is None:
                continue
            path = f'pose.bones["{bpy.utils.escape_identifier(t.bone_target)}"].rotation_euler' \
                   f'[{"XYZ".index(t.transform_type[-1])}]'
            v.type = "SINGLE_PROP"
            t = v.targets[0]
            t.id_type, t.id, t.data_path = "OBJECT", rig, path
            changed += 1
    return changed


# ------------------------------------------------------------------ sliders (format/SPEC.md "Sliders")

SLIDER_HELPERS = "DBB Slider Helpers"  # bone collection (hidden) of the helper bones below
SLIDER_CONSTRAINT = "DBB Slider"  # name prefix of the constraints that add the slider parts


helper_name = sliders.helper_name  # the helper bone that carries a bone's slider parts

LIMITS_CONSTRAINT = "DBB Limits"  # the Limit Rotation constraint with a bone's Daz limits (plan item 17.3)
# Ferry's constraints at the end of a Daz bone's stack (after Rigify's), in this order: the slider parts, then the
# limits (Daz clamps what the user dialled plus what formulas add), then the moved joint centre (a clamp after it
# would keep the translation of the unclamped turn about the moved centre), then on a root bone the figure's scale
# (about the armature's origin, as Daz scales the figure node)
FERRY_ORDER = (f"{SLIDER_CONSTRAINT} Rotation", f"{SLIDER_CONSTRAINT} Location", f"{SLIDER_CONSTRAINT} Scale",
               LIMITS_CONSTRAINT, f"{SLIDER_CONSTRAINT} Centre", f"{SLIDER_CONSTRAINT} Centre Back",
               f"{SLIDER_CONSTRAINT} Figure")


def order_constraints(pb):
    """Ferry's constraints of a pose bone last, in FERRY_ORDER."""
    for name in FERRY_ORDER:
        i = pb.constraints.find(name)
        if i >= 0:
            pb.constraints.move(i, len(pb.constraints) - 1)


def add_limits(rig, rec, names=None):
    """A Limit Rotation constraint on each bone of `rec` (those in `names`, else all) with its Daz limits
    (format/SPEC.md "Limits", plan item 17.3): local space, the bone's Euler order, the legacy behaviour (it clamps
    each Euler angle as a number, as Daz clamps a channel; the newer one clamps to the nearest limit around the
    circle). Drivers read the bones after it, so correctives see the clamped angle as Daz's do. A bone whose limits
    are gone loses its constraint. Rigify's controls get none. Turned off when the armature's limits are off
    (`set_limits`). Returns how many bones have limits."""
    off = limits_state(rig) is False
    count = 0
    for b in rec["skeleton"]:
        if names is not None and b["name"] not in names:
            continue
        pb = rig.pose.bones.get(b["name"])
        if pb is None:
            continue
        lim = b.get("rotation_limits") or {}
        c = pb.constraints.get(LIMITS_CONSTRAINT)
        if not lim:
            if c is not None:
                pb.constraints.remove(c)
            continue
        if c is None:
            c = pb.constraints.new("LIMIT_ROTATION")
            c.name = LIMITS_CONSTRAINT
        c.owner_space = "LOCAL"
        c.use_legacy_behavior = True
        c.use_transform_limit = False
        c.euler_order = pb.rotation_mode if len(pb.rotation_mode) == 3 else "AUTO"
        cmap = channel_map(b)
        for a in "xyz":
            setattr(c, f"use_limit_{a}", False)
        for axis, (lo, hi) in lim.items():
            idx, sign = cmap[axis]
            a = "xyz"[idx]
            lo, hi = (lo, hi) if sign > 0 else (-hi, -lo)
            setattr(c, f"use_limit_{a}", True)
            setattr(c, f"min_{a}", lo / DEG)
            setattr(c, f"max_{a}", hi / DEG)
        c.mute = off
        order_constraints(pb)
        count += 1
    return count


def limits_state(rig):
    """True when the armature's Daz limits are on, False when off, None when it has none."""
    found = [c for pb in rig.pose.bones for c in pb.constraints if c.name == LIMITS_CONSTRAINT]
    return None if not found else any(not c.mute for c in found)


def limits_rig(obj):
    """The Daz armature whose limits `obj` shows (itself, the armature its meshes are parented to, or the Daz armature
    a Rigify rig poses), or None when it has no limits."""
    if obj is not None and obj.get("dbb_figure"):
        obj = bpy.data.objects.get(obj["dbb_figure"])
    for o in (obj, getattr(obj, "parent", None)):
        if o is not None and o.type == "ARMATURE" and limits_state(o) is not None:
            return o
    return None


def set_limits(rig, on):
    """Turn the armature's Daz limits on or off (their constraints muted). Returns how many bones have them."""
    n = 0
    for pb in rig.pose.bones:
        c = pb.constraints.get(LIMITS_CONSTRAINT)
        if c is not None:
            c.mute = not on
            n += 1
    return n


def slider_rig(obj):
    """The armature whose sliders `obj` shows: itself, the armature its meshes are parented to, or the Daz armature a
    Rigify rig poses; None when there is none."""
    for o in (obj, getattr(obj, "parent", None)):
        if o is not None and o.type == "ARMATURE" and o.get("dbb_sliders"):
            return o
    if obj is not None and obj.get("dbb_figure"):
        o = bpy.data.objects.get(obj["dbb_figure"])
        if o is not None and o.get("dbb_sliders"):
            return o
    return None


def add_sliders(rig, recs):
    """The sliders of a figure and its followers as custom properties of the armature object, at 0 until
    `set_slider_values` (so that the HD shape is fitted to the rest shape), shape sliders at their value from the
    start (the rest shape is measured with them there, format/SPEC.md "Sliders"; their default too), listed in
    rig["dbb_sliders"] for the sidebar (`shape` true for shape sliders). Followers read the figure's sliders: one
    property per control id. Returns how many."""
    meta, seen = [], set()
    for rec in recs:
        for c in rec.get("controls", []):
            if not c["slider"] or c["id"] in seen:
                continue
            seen.add(c["id"])
            name = sliders.property_name(c["id"])
            shape = bool(c.get("shape"))
            rig[name] = float(c["value"]) if shape else 0.0
            lo, hi = float(c["min"]), float(c["max"])
            ui = rig.id_properties_ui(name)
            ui.update(default=float(c["value"]) if shape else 0.0, description=f"{c['label']} ({c['group']})")
            if hi > lo:
                ui.update(soft_min=lo, soft_max=hi)
                if c["clamped"]:
                    ui.update(min=lo, max=hi)
            meta.append({"prop": name, "id": c["id"], "label": c["label"], "group": c["group"],
                         "key": sliders.group_key(c["group"]), "value": float(c["value"]), "shape": shape})
    if meta:
        rig["dbb_sliders"] = meta
    return len(meta)


def add_arkit(rig, rec, recs, report):
    """The ARKit names (format/SPEC.md "ARKit names") of the figure `rec` as properties of the armature, 0 to 1, listed
    in rig["dbb_arkit"]. A slider they reach gets a hidden property, driven to its own value with the names added
    (clamped as Daz clamps an own value), which every driver reading the slider reads instead (`arkit_slots`); the
    slider itself stays the user's. `recs`: the figure and its followers (their sliders). Returns how many names."""
    controls, seen = [], set()
    for r in recs:
        for c in r.get("controls", []):
            if c["slider"] and c["id"] not in seen:
                seen.add(c["id"])
                controls.append(c)
    lay = arkit.layer(controls, rec["name"])
    if not lay["names"]:
        return 0
    if lay["missing"]:
        shown = ", ".join(lay["missing"][:6]) + (", ..." if len(lay["missing"]) > 6 else "")
        report.warn(f"{rec['label']}: {len(lay['missing'])} ARKit names have no slider (send their groups from Daz to "
                    f"use them): {shown}")
    for name in lay["names"]:
        rig[name] = 0.0
        rig.id_properties_ui(name).update(default=0.0, min=0.0, max=1.0, soft_min=0.0, soft_max=1.0,
                                          description=f"ARKit {name}")
    for t in lay["targets"]:
        own = arkit.own_property(t["id"])
        rig[own] = float(rig[sliders.property_name(t["id"])])
        drv = new_driver(rig, prop_path(own)).driver
        drv.type = "SCRIPTED"
        variables = [("u", sliders.property_name(t["id"]))] + [(f"a{i}", n) for i, (n, _w) in enumerate(t["terms"])]
        for vname, prop in variables:
            var = drv.variables.new()
            var.name, var.type = vname, "SINGLE_PROP"
            var.targets[0].id_type = "OBJECT"
            var.targets[0].id = rig
            var.targets[0].data_path = prop_path(prop)
        expr = "u" + "".join(f"{'+' if w > 0 else '-'}{'' if abs(w) == 1.0 else formula.num(abs(w)) + '*'}a{i}"
                             for i, (_n, w) in enumerate(t["terms"]))
        if t["clamped"]:
            expr = f"clamp({expr},{formula.num(t['min'])},{formula.num(t['max'])})"
        drv.expression = expr
    rig["dbb_arkit"] = arkit.to_properties(lay)
    return len(lay["names"])


def arkit_layer(rig):
    """The ARKit names and targets `add_arkit` gave `rig` (arkit.layer's form; empty when it has none)."""
    props = rig.get("dbb_arkit")
    return arkit.from_properties(props.to_dict() if props else None)


def arkit_slots(rig):
    """Slider ids whose own value drivers read from the ARKit property `arkit.own_property` (`add_arkit`)."""
    return frozenset(t["id"] for t in arkit_layer(rig)["targets"])


FIGURE_SCALE_SENT = "dbb_figure_scale"  # on a Daz armature: its figure's scale channel value as sent (plan item 21.1)


def figure_deform(rig):
    """The figure scale's part of the armature's pose (its "figure" helper's move, `add_slider_helpers`) as a Matrix,
    or None: every bone's posed matrix is this times what the rest of its pose gives."""
    for b in rig.data.bones:
        if b.parent is None and "dbb_center" in b:
            pb = rig.pose.bones.get(helper_name(b.name, "figure"))
            if pb is not None:
                return pb.matrix @ pb.bone.matrix_local.inverted()
    return None


def place_figure(rig, rec):
    """The armature object at the world matrix of the figure record `rec` (a pose update). When the figure's scale is
    driven (its "figure" helper, `add_correctives`), its own scale is `rec`'s divided by what the scale channel gives
    in `rec` and times what it gave when sent first: the shape stays Blender's (format/SPEC.md "Pose updates")."""
    rig.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
    sent = rig.get(FIGURE_SCALE_SENT)
    cid = next((s["control"] for s in rec.get("scale_channels", []) if s["bone"] is None), None)
    if sent and cid:
        try:
            now = control_values(rec).get(cid)
        except formula.FormulaError:
            now = None
        if now:
            rig.scale = rig.scale * (float(sent) / float(now))


def set_slider_values(rig):
    """Every slider at the value it had in Daz."""
    for s in rig.get("dbb_sliders", []):
        rig[s["prop"]] = s["value"]
    rig.update_tag()


SHAPE_LOCK = "dbb_shape_lock"  # on a Daz armature: the Rigify rig made at its shape as sent (plan item 21.1)


def changed_shapes(rig):
    """Labels of the shape sliders of `rig` not at the value they were sent with."""
    return [s["label"] for s in rig.get("dbb_sliders", [])
            if s.get("shape") and abs(float(rig.get(s["prop"], 0.0)) - float(s["value"])) > 1e-6]


# on a Daz armature: JSON, shape slider id -> value in Daz, when Daz's shape is not the rest shape (set_daz_shape)
DAZ_SHAPE = "dbb_daz_shape"


def daz_shape(rig):
    """Shape slider id -> the value the figure has in Daz: the shape it was sent with, or once a shape was applied in
    Blender (plan item 21.2, `shapes.apply_shape`) or sent back to Daz (21.2c) the one Daz was last known to have."""
    raw = rig.get(DAZ_SHAPE)
    known = json.loads(raw) if raw else {}
    return {str(s["id"]): float(known.get(str(s["id"]), s["value"])) for s in rig.get("dbb_sliders", [])
            if s.get("shape")}


def set_daz_shape(rig, values):
    """Note that the figure has the shape slider values `values` (slider id -> value; the others stay as `daz_shape`
    gives them) in Daz: a shape preset was sent (plan item 21.2c), or a shape applied in Blender keeps what Daz had
    (`shapes.apply_shape`). Kept on `rig` only where it differs from the rest shape (the values sent)."""
    known = daz_shape(rig)
    known.update({str(k): float(v) for k, v in values.items() if str(k) in known})
    rest = {str(s["id"]): float(s["value"]) for s in rig.get("dbb_sliders", []) if s.get("shape")}
    if any(abs(v - rest[k]) > 1e-6 for k, v in known.items()):
        rig[DAZ_SHAPE] = json.dumps(known, separators=(",", ":"))
    elif DAZ_SHAPE in rig:
        del rig[DAZ_SHAPE]


def shapes_not_in_daz(rig):
    """Labels of the shape sliders of `rig` whose value differs from the one the figure has in Daz (`daz_shape`)."""
    daz = daz_shape(rig)
    return [s["label"] for s in rig.get("dbb_sliders", [])
            if s.get("shape") and abs(float(rig.get(s["prop"], 0.0)) - daz[str(s["id"])]) > 1e-6]


def shape_lock(rig):
    """The name of the Rigify rig that locks the shape sliders of `rig` (`lock_shapes`), or None."""
    return rig.get(SHAPE_LOCK) or None if rig is not None else None


def lock_shapes(rig, by):
    """Pin every shape slider of `rig` at its value (a driver that holds it): a Rigify rig `by` was made from the rest
    skeleton, which these sliders would move away from (plan item 21.2 rebuilds both). Returns how many."""
    n = 0
    for s in rig.get("dbb_sliders", []):
        if not s.get("shape"):
            continue
        path = prop_path(s["prop"])
        rig.driver_remove(path)
        drv = new_driver(rig, path).driver
        drv.type = "SCRIPTED"
        drv.expression = formula.num(float(rig.get(s["prop"], s["value"])))
        n += 1
    if n:
        rig[SHAPE_LOCK] = by
    return n


def unlock_shapes(rig):
    """Remove `lock_shapes`'s pins (the Rigify rig is gone). Returns how many."""
    n = 0
    for s in rig.get("dbb_sliders", []):
        if s.get("shape") and rig.driver_remove(prop_path(s["prop"])):
            n += 1
    if SHAPE_LOCK in rig:
        del rig[SHAPE_LOCK]
    return n


def add_slider_helpers(context, rig, recs):
    """Helper bones and constraints for the slider parts of bone channels and joint centres (format/SPEC.md "Sliders",
    rule 14). The user keeps posing the original bones: a bone with offset channels copies its helper's Euler angles
    (Copy Rotation, Add, the bone's Euler order) and location (Copy Location, offset), local to local, which drivers
    set to what the sliders add; a bone whose centre the sliders move is wrapped in its helpers' moves to the new
    centre and back (Copy Transforms, Before then After Original). Measured in tests/blender/probe_slider_rig.py.
    A bone that scale channels scale (or that does not inherit scale under one) multiplies its scale by its "offset"
    helper's (Copy Scale, offset; plan item 21.1, `sliders.scale_helpers`). A root bone of a figure whose scale is a
    scale channel follows its "figure" helper, a bone at the armature's origin that drivers scale (Armature
    constraint, last): the whole skeleton scales about the origin as Daz scales the figure node. Not a driver on the
    armature object: Blender (5.2, 5.3) then re-writes every driven value of the object before its drivers on pose
    bones may have run, at random (DRIVER_UNSHARE; docs/ai/agents/platform-facts.md).
    Rigify's constraint goes before these (rigify_rig.attach). Helpers and constraints a bone has already are kept
    (a slider update adds to them). Returns how many bones have helpers."""
    names, roles = slider_helper_roles(rig, recs)
    if not names:
        return 0
    missing = [(name, role) for name in names for role in roles(name) if helper_name(name, role) not in rig.data.bones]

    def add(ebs):
        coll = rig.data.collections.get(SLIDER_HELPERS) or rig.data.collections.new(SLIDER_HELPERS)
        coll.is_visible = False
        for name, role in missing:
            eb = ebs.new(helper_name(name, role))
            place_helper(eb, ebs[name], role)
            eb.use_deform = False
            coll.assign(eb)

    if missing:
        _edit_bones(context, rig, add)

    for name in names:
        pb = rig.pose.bones[name]
        for role in roles(name):
            rig.pose.bones[helper_name(name, role)].rotation_mode = pb.rotation_mode
        wanted = []
        if name in roles.rot:
            wanted.append(("COPY_ROTATION", "offset", "Rotation", {"mix_mode": "ADD", "euler_order": pb.rotation_mode}))
        if name in roles.loc:
            wanted.append(("COPY_LOCATION", "offset", "Location", {"use_offset": True}))
        if name in roles.scl:  # multiplied (use_add off): the helper's scale is a factor
            wanted.append(("COPY_SCALE", "offset", "Scale", {"use_offset": True, "use_add": False}))
        if name in roles.piv:
            wanted += [("COPY_TRANSFORMS", "pivot+", "Centre", {"mix_mode": "BEFORE_FULL"}),
                       ("COPY_TRANSFORMS", "pivot-", "Centre Back", {"mix_mode": "AFTER_FULL"})]
        if name in roles.fig:
            wanted.append(("ARMATURE", "figure", "Figure", {}))
        for kind, role, label, settings in wanted:
            if pb.constraints.get(f"{SLIDER_CONSTRAINT} {label}") is not None:
                continue
            c = pb.constraints.new(kind)
            c.name = f"{SLIDER_CONSTRAINT} {label}"
            if kind == "ARMATURE":  # the helper's move (pose times rest inverse), applied to the bone as posed
                t = c.targets.new()
                t.target, t.subtarget, t.weight = rig, helper_name(pb.name, role), 1.0
                continue
            c.target, c.subtarget = rig, helper_name(pb.name, role)
            c.owner_space = c.target_space = "LOCAL"
            for k, v in settings.items():
                setattr(c, k, v)
        order_constraints(pb)  # last, in this order, whatever order they came in
    return len(names)


def place_helper(eb, src, role):
    """Put the helper edit bone `eb` of role `role` where it goes for the Daz edit bone `src` (add_slider_helpers):
    at its head along its first quarter, with its roll; a "figure" helper at the origin along Z, whose scale about
    its head is the figure's."""
    if role == "figure":
        eb.head = Vector((0.0, 0.0, 0.0))
        eb.tail = Vector((0.0, 0.0, max((src.tail - src.head).length * 0.25, 0.01)))
        eb.roll = 0.0
    else:
        eb.head = src.head.copy()
        eb.tail = src.head + (src.tail - src.head) * 0.25
        eb.roll = src.roll


class _Roles:
    """The helper roles of a bone (add_slider_helpers): "offset" for offset channels and scales, "pivot+" and "pivot-"
    for moved centres, "figure" for the figure's scale on a root bone."""

    def __init__(self, rot, loc, piv, scl=(), fig=()):
        self.rot, self.loc, self.piv, self.scl, self.fig = rot, loc, piv, set(scl), set(fig)

    def __call__(self, name):
        return (["offset"] if name in self.rot or name in self.loc or name in self.scl else []) + \
            (["pivot+", "pivot-"] if name in self.piv else []) + (["figure"] if name in self.fig else [])


def rig_bones(rig):
    """The Daz bones of `rig` as `sliders.scale_helpers` takes them (name, parent, inherits_scale), helpers left out."""
    out = []
    for b in rig.data.bones:
        if "dbb_center" not in b:
            continue
        parent = b.get("dbb_parent") or None
        out.append({"name": b.name, "parent": parent, "inherits_scale": bool(b.get("dbb_inherits_scale", True))})
    return out


def scale_helpers(rig, recs):
    """Bone name -> (factors, divisors) of the bones of `rig` the scale channels of `recs` give a scale helper
    (`sliders.scale_helpers`), followers' bones included."""
    channels = [s for rec in recs for s in rec.get("scale_channels", [])]
    return sliders.scale_helpers(rig_bones(rig), channels) if channels else {}


def owned_scale_helpers(rig, chain):
    """`scale_helpers` of the bones the figure `chain[0]` owns, from the scale channels of `chain` (`_fitted_chain`):
    its skeleton's bones, for a fitted figure those the figures it is fitted to lack (theirs follow them). A fitted
    figure's own bone under a bone its figure scales divides by that scale (Genesis 9 Mouth's tongue, plan item 21.1);
    each helper is made from one figure's controls, as the last driver made on it would win."""
    channels = [s for r in chain for s in r.get("scale_channels", [])]
    if not channels:
        return {}
    theirs = {b["name"] for r in chain[1:] for b in r["skeleton"]}
    own = {b["name"] for b in chain[0]["skeleton"]} - theirs
    return {n: e for n, e in sliders.scale_helpers(rig_bones(rig), channels).items() if n in own}


def _chain_controls(chain):
    """Control id -> Control of a figure and the figures it is fitted to, the nearest figure's first."""
    out = {}
    for r in reversed(chain):
        out.update({c["id"]: c for c in r.get("controls", [])})
    return out


def slider_helper_roles(rig, recs):
    """(names, roles): the bones of `rig` that the offsets, centres and scales of `recs` give helpers, and
    roles(name). Bone ends (`point` "end") give none: they are kept for plan item 21.2."""
    rot, loc, piv = set(), set(), set()
    for rec in recs:
        for d in rec.get("offset_channels", []):
            (rot if d["channel"] == "rotation" else loc).add(d["bone"])
        for p in rec.get("driven_pivots", []):
            if p.get("point", "center") == "center":
                piv.add(p["bone"])
    scl = set(scale_helpers(rig, recs))
    fig = set()
    if any(s["bone"] is None for rec in recs for s in rec.get("scale_channels", [])):
        fig = {b["name"] for b in rig_bones(rig) if b["parent"] is None}
    return [n for n in rig.data.bones.keys() if n in rot | loc | piv | scl | fig], _Roles(rot, loc, piv, scl, fig)


def control_values(rec, chain=None, roots=None):
    """Every control's value in the package's pose (bone sources read from its rotation channels; a fitted figure's
    also from the figures it is fitted to, `chain` as `_fitted_chain` gives it). With `roots` (ids): those and what
    they read, also controls of the figures it is fitted to (`_chain_controls`)."""
    rot = {b: p["rotation"] for b, p in _by_bone(chain or [rec], "pose").items()}
    controls = _chain_controls(chain or [rec]) if roots else {c["id"]: c for c in rec.get("controls", [])}
    return formula.evaluate(controls, lambda s: rot[s["bone"]]["xyz".index(s["axis"])]
                            if s["channel"] == "rotation" else 0.0, roots=roots)


def apply_user_channels(rig, rec, values, chain=None):
    """After apply_pose: the bones with slider parts keep only the user's part on their own channels (the package's
    channels minus what the sliders add); the helpers add the rest. `values`: control values (`control_values`). A
    bone without a helper keeps the whole value (a pose update for a figure imported before its constant offsets,
    plan item 17.2). A bone with a scale helper (`owned_scale_helpers`, `chain` as `_fitted_chain` gives it) keeps its
    scale divided by what the helper gives at `values`, so that it shows the scale sent there (plan item 21.1)."""
    offsets = {k: v for k, v in sliders.channel_offsets(rec.get("offset_channels", []), values).items()
               if helper_name(k[0], "offset") in rig.pose.bones}
    owned = owned_scale_helpers(rig, chain or [rec])
    need = {cid for f, d in owned.values() for cid in f + d} - set(values)
    if need:  # the scales of the figure it is fitted to
        values = dict(values, **control_values(rec, chain, roots=sorted(need)))
    for name, entry in owned.items():
        pb = rig.pose.bones.get(name)
        if pb is not None and helper_name(name, "offset") in rig.pose.bones:
            pb.scale = pb.scale / sliders.helper_scale(entry, values)
    names = {b for b, _ in offsets} | {p["bone"] for p in rec.get("driven_pivots", [])
                                       if p.get("point", "center") == "center"}
    skeleton = {b["name"]: b for b in rec["skeleton"]}
    posed = {p["bone"]: p for p in rec["pose"]}
    for name in names:
        pb = rig.pose.bones.get(name)
        if pb is None or name not in skeleton or name not in posed:
            continue
        zero = [0.0, 0.0, 0.0]
        rot = [a - b for a, b in zip(posed[name]["rotation"], offsets.get((name, "rotation"), zero))]
        tr = [a - b for a, b in zip(posed[name]["translation"], offsets.get((name, "translation"), zero))]
        euler = [0.0, 0.0, 0.0]
        for k, (idx, sign) in enumerate(channel_map(skeleton[name])[a] for a in "xyz"):
            euler[idx] = sign * rot[k] / DEG
        tmap = translation_map(skeleton[name])
        pb.rotation_euler = euler
        pb.location = [sum(tmap[i][k] * tr[k] for k in range(3)) for i in range(3)]


def add_correctives(rig, mesh_obj, rec, report, chain=None, driven_only=False, rebuild=False):
    """Drivers for what the figure's controls drive (format/SPEC.md "Controls", "Sliders"): the shape keys of its
    correctives and expression morphs, its driven bone channels, and on the helper bones (`add_slider_helpers`) the
    slider parts of its channels and its moved joint centres. A control too long to inline (or read by a spline) gets
    a hidden property of the armature with a driver of its own (formula.plan_drivers). A fitted figure's bone sources
    may name bones of the figures it is fitted to (`chain`, as `_fitted_chain` gives it). Returns counts.
    `driven_only` (a pose update, plan item 14.2): only the driven bone channels, their drivers (and the hidden
    properties they read) made anew, as a driven channel's control holds the user's own part as a constant.
    `rebuild` (a slider update, plan item 14.3): every driver made anew, the old ones removed first."""
    counts = dict.fromkeys(("correctives", "expressions", "constants", "channels", "offsets", "pivots", "scales",
                            "intermediates", "channel_reads"), 0)
    fresh = driven_only or rebuild  # drivers the import made are there: remove them first
    controls = {c["id"]: c for c in rec.get("controls", [])}
    keyed = [m for m in rec["morphs"] if m["kind"] in ("corrective", "expression") and m["control"]]
    driven = rec.get("driven_channels", [])
    offsets = rec.get("offset_channels", [])
    pivots = [p for p in rec.get("driven_pivots", []) if p.get("point", "center") == "center"]  # ends: plan 21.2
    scales = rec.get("scale_channels", [])
    owned = owned_scale_helpers(rig, chain or [rec])
    if driven_only:
        keyed, offsets, pivots, scales, owned = [], [], [], [], {}
    if not (keyed or driven or offsets or pivots or scales or owned):
        return counts
    scale_ids = sorted({cid for f, d in owned.values() for cid in f + d})
    if set(scale_ids) - set(controls):  # a fitted figure's own bones divide by its figure's scales
        controls = _chain_controls(chain or [rec])
    bones = _by_bone(chain or [rec], "skeleton")
    try:
        folded = formula.fold(controls, [m["control"] for m in keyed] +
                              [d["control"] for d in driven + offsets + pivots + scales] + scale_ids,
                              sliders.slider_ids(controls.values()))
    except formula.FormulaError as e:
        report.warn(f"{rec['label']}: controls not driven: {e}")
        return counts
    maps = {}

    def keyof(src):
        if "slider" in src:
            return ("slider", src["slider"]), 1.0
        bone = src["bone"]
        if bone not in maps:
            maps[bone] = channel_map(bones[bone])
        idx, sign = maps[bone][src["axis"]]
        return ("bone", bone, idx), sign * DEG

    # jobs: (node of `folded`, (what to drive, data path, index or None), label, count); channels are sum nodes in
    # Blender units
    jobs = []
    keys = mesh_obj.data.shape_keys
    for m in keyed:
        kb = keys.key_blocks.get(m["name"]) if keys else None
        if kb is None:
            continue
        nid = m["control"]
        if m.get("base"):  # in the rest shape at its base (a shape slider's morph, format/SPEC.md "Sliders")
            nid = ("key", m["name"])
            folded[nid] = formula.sum_node(folded, [(1.0, m["control"])], -float(m["base"]))
        jobs.append((nid, (kb, "value", None), f"{m['kind']} {m['name']}", m["kind"] + "s"))
    # scales (plan item 21.1): each helper's from the scale controls, the figure's on its root bones' "figure" helpers
    for name, (factors, divisors) in owned.items():
        owner = rig.pose.bones.get(helper_name(name, "offset"))
        if owner is None:
            continue
        nid = ("scale", name)
        try:
            folded[nid] = formula.product_node(folded, factors, divisors)
        except formula.FormulaError as e:
            report.warn(f"{rec['label']}: {name} scale not driven: {e}")
            continue
        for i in range(3):
            jobs.append((nid, (owner, "scale", i), f"{name} scale", "scales" if i == 0 else None))
    figure_scale = next((s["control"] for s in scales if s["bone"] is None), None)
    if figure_scale is not None:
        # the armature object holds the scale as sent: the helpers scale by the control's value over that
        sent = control_values(rec, chain).get(figure_scale) or 0.0
        helpers = [rig.pose.bones.get(helper_name(b["name"], "figure")) for b in rig_bones(rig) if b["parent"] is None]
        helpers = [pb for pb in helpers if pb is not None]
        if abs(sent) > 1e-9 and helpers:
            rig[FIGURE_SCALE_SENT] = float(sent)
            node = formula.product_node(folded, [figure_scale])
            folded[("scale", None)] = node / sent if isinstance(node, float) else dict(node, factor=node["factor"] / sent)
            for k, owner in enumerate(helpers):
                for i in range(3):
                    jobs.append((("scale", None), (owner, "scale", i), "figure scale",
                                 "scales" if i == 0 and k == 0 else None))
        elif helpers:
            report.warn(f"{rec['label']}: the figure's scale is 0 and is not driven")
    posed = {p["bone"]: p for p in rec["pose"]}
    by = defaultdict(dict)  # (kind, bone, channel) -> Daz axis -> control id
    for kind, items in (("driven", driven), ("offset", offsets)):
        for d in items:
            by[(kind, d["bone"], d["channel"])][d["axis"]] = d["control"]
    for p in pivots:
        by[("pivot", p["bone"], "centre")][p["axis"]] = p["control"]
    for (kind, bone, channel), axes_ in by.items():
        owner = rig.pose.bones.get(bone if kind == "driven" else helper_name(bone, "offset" if kind == "offset"
                                                                             else "pivot+"))
        if owner is None or bone not in bones:
            continue
        label, count = f"{bone} {kind} {channel}", {"driven": "channels", "offset": "offsets"}.get(kind, "pivots")
        if channel == "rotation":
            cmap = channel_map(bones[bone])
            for axis, cid in axes_.items():
                idx, sign = cmap[axis]
                nid = (kind, bone, "rotation", idx)
                folded[nid] = formula.sum_node(folded, [(sign / DEG, cid)])
                jobs.append((nid, (owner, "rotation_euler", idx), f"{label} {axis}", count))
            continue
        # a Blender location component mixes the Daz axes: driven translations keep their other axes' current
        # values, a centre moved by d = (control - centre) on its axes moves there (pivot+) and back (pivot-)
        tmap = translation_map(bones[bone])
        for i in range(3):
            terms = [(tmap[i][k], axes_[a]) for k, a in enumerate("xyz") if a in axes_ and abs(tmap[i][k]) >= 1e-12]
            if not terms:
                continue
            constant = 0.0
            if kind == "driven":
                constant = sum(tmap[i][k] * posed[bone]["translation"][k] for k, a in enumerate("xyz")
                               if a not in axes_)
            elif kind == "pivot":
                constant = -sum(tmap[i][k] * bones[bone]["center"][k] for k, a in enumerate("xyz") if a in axes_)
            nid = (kind, bone, "location", i)
            folded[nid] = formula.sum_node(folded, terms, constant)
            jobs.append((nid, (owner, "location", i), f"{label} (Blender {'XYZ'[i]})", count))
            if kind == "pivot":
                back = rig.pose.bones.get(helper_name(bone, "pivot-"))
                if back is not None:
                    nid = ("pivot-", bone, "location", i)
                    folded[nid] = formula.sum_node(folded, [(-s, c) for s, c in terms], -constant)
                    jobs.append((nid, (back, "location", i), f"{label} back (Blender {'XYZ'[i]})", None))

    try:
        drivers, cut = formula.plan_drivers(folded, [j[0] for j in jobs], keyof)
    except formula.FormulaError:
        drivers, cut = {}, []  # plan one at a time and leave out what cannot be driven
        for j in jobs:
            try:
                d, c = formula.plan_drivers(folded, [j[0]], keyof)
            except formula.FormulaError as e:
                report.warn(f"{rec['label']}: {j[2]} not driven: {e}")
                continue
            drivers.update(d)
            cut.extend(x for x in c if x not in cut)

    made = {fc.data_path for fc in rig.animation_data.drivers} if rig.animation_data else set()
    slots = arkit_slots(rig)
    for cid in cut:
        path = prop_path(sliders.hidden_name(cid))
        if path in made and not fresh:  # another object of the figure reads the same control
            continue
        if fresh:
            rig.driver_remove(path)
        rig[sliders.hidden_name(cid)] = 0.0
        expr, variables = drivers[cid]
        problem = _scripted_driver(new_driver(rig, path), expr, rig, variables, slots)
        if problem:
            report.warn(f"{rec['label']}: control {cid}: {problem}")
        made.add(path)
        counts["intermediates"] += 1
    for nid, (owner, path, index), label, count in jobs:
        if nid not in drivers:
            continue
        if fresh:
            if index is None:
                owner.driver_remove(path)
            else:
                owner.driver_remove(path, index)
        node = folded[nid]
        if isinstance(node, float):
            if index is None:
                owner.value = node
                counts["constants"] += 1
            else:
                getattr(owner, path)[index] = node
            continue
        expr, variables = drivers[nid]
        problem = _scripted_driver(new_driver(owner, path, index), expr, rig, variables, slots)
        if problem:
            report.warn(f"{rec['label']}: {label}: {problem}")
        if path == "value":  # a key's value stays within its slider range, a driven one's too
            owner.slider_min, owner.slider_max = -SHAPE_KEY_LIMIT, SHAPE_KEY_LIMIT
        if count:
            counts[count] += 1
    counts["channel_reads"] = read_channels_below(rig)
    return counts


def what_imported(result):
    """'N objects and M cameras and K lights' for an import's result (the objects left out when only cameras or
    lights came)."""
    cams = len(result.get("cameras") or {})
    lights = len(result.get("lights") or {})
    parts = [f"{len(result['objects'])} objects"] if result["objects"] or not (cams or lights) else []
    return " and ".join(parts + ([f"{cams} cameras"] if cams else []) + ([f"{lights} lights"] if lights else []))


def import_package(folder, context, apply_daz_pose=True, subdivision=True, animation=True, set_timeline=True,
                   set_camera=True, set_world=True):
    """Import every object, camera and light of the package into a new collection. Returns the report as a dict.

    `set_camera`: make the package's active camera (else its first) the scene's camera, at its render size (plan item
    19.1, format/SPEC.md "Cameras"; the result's "cameras" lists the cameras made). The lights come in always (the
    result's "lights" lists them); `set_world`: the scene's world from the package's Iray environment and its view
    exposure from Iray's tone mapper (plan item 19.2, format/SPEC.md "Lights and environment"; the result's "scene"
    has "world" and "exposure" when they changed).

    `animation`: key the package's animation when it has one (format/SPEC.md "Animation"; the Daz pose is then applied
    whatever `apply_daz_pose` says); `set_timeline`: give the scene the package's frame rate, frame range and current
    frame (else the keys are re-timed to the scene's frame rate). A package of pose updates (format/SPEC.md "Pose
    updates") poses the figures already in the scene instead (update.apply_updates; its result has "update")."""
    t0 = time.monotonic()
    report = Report(folder)
    pkg = package.read_package(folder)
    if pkg.manifest["direction"] != "daz_to_blender":
        raise ImportError_(f"{folder}: not a daz_to_blender package")
    if pkg.manifest.get("content_dirs") is not None:
        report.content_dirs = list(pkg.manifest["content_dirs"])
    objects = dict(pkg.objects)
    ordered = pkg.object_list()
    if any(r.get("update") for r in ordered):  # plan items 14.2, 14.3: the pose or sliders of figures in the scene
        from . import update  # it imports this module
        return update.apply_updates(context, pkg, report, animation, set_timeline)
    # plan item 12.4: a figure fitted to a figure already in the scene follows it as if both had come in this package
    # (its record then names a stand-in for that figure as its conform_target); else it comes in on its own
    attached = {}  # record id -> (figure mesh, armature)
    for rec in ordered:
        fitted = rec.get("fitted_to") if rec["type"] == "figure" else None
        if fitted is None:
            continue
        mesh_obj, rig, why = find_fitted_figure(context, fitted)
        if mesh_obj is not None and any(b["name"] not in rig.data.bones for b in rec["skeleton"]) and \
                (not rig.visible_get() or rig.hide_select):  # merge_bones edits the armature
            mesh_obj, why = None, f"{rig.name} is hidden and {rec['label']} brings bones of its own"
        if mesh_obj is not None and rig is not None:  # sliders stay the figure's (add_sliders, add_slider_helpers)
            have = {str(s["id"]) for s in rig.get("dbb_sliders", [])}
            missing = sorted({c["id"] for c in rec.get("controls", []) if c["slider"]} - have)
            if missing:
                mesh_obj, why = None, (f"{rig.name} has no slider {missing[0]}"
                                       f"{f' and {len(missing) - 1} more' if len(missing) > 1 else ''}: send "
                                       f"{fitted['label']} again with the same slider groups")
            elif rec.get("offset_channels") or rec.get("driven_pivots"):
                mesh_obj, why = None, f"sliders move bones of {rec['label']}'s own"
        if mesh_obj is None or rig is None:
            report.warn(f"{rec['label']}: imported on its own, not attached ({why})")
            n = rest_bone_sources(rec)
            if n:
                report.warn(f"{rec['label']}: {n} control inputs read bones of {fitted['label']}; they stay at rest")
            continue
        control_rig = bpy.data.objects.get(rig.get("dbb_rigify") or "")
        own = [b["name"] for b in rec["skeleton"] if b["name"] not in rig.data.bones]
        if control_rig is not None and own:
            report.warn(f"{rec['label']}: its own bones ({', '.join(own[:6])}{' ...' if len(own) > 6 else ''}) "
                        f"follow the Daz bones; the Rigify rig {control_rig.name} has no controls for them")
        rid = ATTACHED_ROOT + rig.name
        objects.setdefault(rid, attached_root(rig, mesh_obj, rid))
        rec["conform_target"] = rid
        attached[rec["id"]] = (mesh_obj, rig)
    camera_recs = pkg.manifest.get("cameras") or []
    light_recs = pkg.manifest.get("lights") or []
    animated = animation and pkg.manifest.get("timeline") is not None and (any(
        r.get("animation") or r.get("cache") for r in ordered) or any(c.get("animation") for c in camera_recs))
    if animated and not apply_daz_pose:
        report.warn("the Daz pose is applied: the animation starts from it")
        apply_daz_pose = True
    report.timings["read"] = round(time.monotonic() - t0, 3)

    _object_mode(context)
    firsts = ordered or camera_recs or light_recs
    collection = bpy.data.collections.new(firsts[0]["label"] if firsts else lighting.WORLD_NAME)
    context.scene.collection.children.link(collection)
    images = {}
    rigs = {}  # root figure id -> armature object (a stand-in's: the armature already in the scene)
    made = {}  # object id -> mesh object
    for mesh_obj, rig in attached.values():
        rigs[ATTACHED_ROOT + rig.name] = rig
        made[ATTACHED_ROOT + rig.name] = mesh_obj

    t = time.monotonic()
    roots = [r for r in ordered if r["type"] == "figure" and _figure_root(r, objects) is r]
    for rec in roots:
        rigs[rec["id"]] = build_armature(context, rec, collection)
    followers = [r for r in ordered if r["type"] == "figure" and _figure_root(r, objects) is not r]
    extra_bones = defaultdict(dict)  # root id -> bone name -> follower record
    for rec in followers:
        root = _figure_root(rec, objects)
        for name in merge_bones(context, rigs[root["id"]], rec):
            extra_bones[root["id"]][name] = rec
    family = {r["id"]: [r] + [f for f in followers if _figure_root(f, objects) is r] for r in roots}
    for rec in roots:  # sliders at 0 until the end (HD shapes are fitted to the rest shape)
        report.sliders[rec["id"]] = {"sliders": add_sliders(rigs[rec["id"]], family[rec["id"]]),
                                     "helper_bones": add_slider_helpers(context, rigs[rec["id"]], family[rec["id"]]),
                                     "arkit": add_arkit(rigs[rec["id"]], rec, family[rec["id"]], report)}
        add_limits(rigs[rec["id"]], rec)
    for rec in followers:  # the bones a fitted figure brings (Genesis 9 Mouth's tongue)
        root = _figure_root(rec, objects)
        add_limits(rigs[root["id"]], rec, {n for n, f in extra_bones[root["id"]].items() if f is rec})
    report.timings["armatures"] = round(time.monotonic() - t, 3)

    t = time.monotonic()
    strand_objects = {}  # object id -> (curves object, point counts, points)
    for rec in ordered:
        if rec["type"] == "figure":
            root = _figure_root(rec, objects)
            rig = rigs[root["id"]]
            rest = _follower_rest(rec, root, report) if root is not rec else None
            into = collection
            if rec["id"] in attached:  # into the figure's collection
                into = next(iter(attached[rec["id"]][0].users_collection), context.scene.collection)
            obj = build_mesh_object(rec, rec["label"] + (" Mesh" if root is rec else ""), into, report, images,
                                    rest)
            add_shape_keys(obj, rec, rest)
            add_vertex_groups(obj, rec["skin"]["weights"])
            mod = obj.modifiers.new("Armature", "ARMATURE")
            mod.object = rig
            mod.use_deform_preserve_volume = rec["skin"]["method"] != "linear"
            if rec["skin"]["method"] == "blended":
                report.warn(f"{rec['label']}: blended skinning approximated with dual quaternions")
            obj.parent = rig
            obj.matrix_parent_inverse = Matrix.Identity(4)
            obj.matrix_basis = Matrix.Identity(4)
        elif rec.get("strands") is not None:
            obj, counts, pts = hair.build_strands_object(rec, folder, collection, report, images)
            strand_objects[rec["id"]] = (obj, counts, pts)
        else:
            shell_target = objects.get((rec.get("shell") or {}).get("target"))
            uv_names = [u["name"] for u in shell_target["mesh"]["uv_sets"]] if shell_target else None
            obj = build_mesh_object(rec, rec["label"], collection, report, images, uv_names=uv_names)
            add_shape_keys(obj, rec)
            obj.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
        made[rec["id"]] = obj
        report.objects[rec["id"]] = {"object": obj.name, "vertices": rec["mesh"]["vertex_count"],
                                     "faces": len(rec["mesh"]["faces"]), "morphs": len(rec["morphs"])}
    report.timings["meshes"] = round(time.monotonic() - t, 3)

    # geografts are drawn as part of their target, which subdivides the welded mesh
    grafts = set(setup_grafts(objects, made, report))
    # HD shapes go on a Multires modifier in place of the Subdivision Surface one, put on at the end (at rest)
    strand_surfaces = {r["strands"]["surface"] for r in ordered if r.get("strands") is not None}
    hd_objects = []
    t = time.monotonic()
    for rec in ordered:
        obj = made[rec["id"]]
        if subdivision and rec.get("hd") is not None and rec["id"] not in grafts:
            why = hdshape.can_carry(obj) or ("strands are bound to it" if rec["id"] in strand_surfaces else None)
            if why is None:
                hdshape.add_modifier(context, obj, rec, rec["mesh"]["subd_viewport_level"])
                hd_objects.append(rec)
                continue
            report.warn(f"{rec['label']}: HD shape not used ({why}); subdivided without its detail")
        if subdivision and rec["mesh"]["subd_viewport_level"] > 0 and rec["id"] not in grafts:
            sub = obj.modifiers.new("Subdivision", "SUBSURF")
            sub.levels = rec["mesh"]["subd_viewport_level"]
            sub.render_levels = max(rec["mesh"]["subd_render_level"], sub.levels)
    report.timings["hd_subdivide"] = round(time.monotonic() - t, 3)
    # shells draw their target as it ends up (welded, subdivided)
    setup_shells(objects, made, report)
    # strands are bound to their surface now, while it is at rest (no pose applied yet, no pose-driven shape keys)
    t = time.monotonic()
    hair.setup_strands(objects, made, strand_objects, report)
    report.timings["strands"] = round(time.monotonic() - t, 3)
    # cutout surfaces stack up (hair cards, lashes): Cycles shows black where a ray passes more of them than its
    # transparent bounce limit allows (Blender's default is 8)
    cycles = getattr(context.scene, "cycles", None)
    if cycles is not None and any(m["transparent"] for m in report.materials) and \
            cycles.transparent_max_bounces < MIN_TRANSPARENT_BOUNCES:
        report.scene["cycles_transparent_max_bounces"] = [cycles.transparent_max_bounces, MIN_TRANSPARENT_BOUNCES]
        cycles.transparent_max_bounces = MIN_TRANSPARENT_BOUNCES
    # strands: without ray tracing EEVEE lights every strand of a dense lock by the whole world, as if no other strand
    # were in the way (the G8F Strand-Based Hair Mohawk came out flat and 4.5-5.4x as bright as in Iray; with
    # screen-space ray tracing, Blender's default method, 1.5-2.2); figures too (plan item 18.2): without it EEVEE's
    # specular layers and the light between eyelids, lashes and eyes have no occlusion
    eevee = getattr(context.scene, "eevee", None)
    figures = any(rec["type"] == "figure" for rec in ordered)
    if (strand_objects or figures) and eevee is not None and hasattr(eevee, "use_raytracing") and \
            not eevee.use_raytracing:
        report.scene["eevee_use_raytracing"] = [False, True]
        eevee.use_raytracing = True

    # parents (props, and figures parented to another object without being fitted to it)
    for rec in ordered:
        obj = made[rec["id"]]
        holder = rigs.get(rec["id"])
        child = holder or obj
        if rec["type"] == "figure" and _figure_root(rec, objects) is not rec:
            continue
        pid = rec["parent"]
        if not pid or pid not in made:
            continue
        proot = _figure_root(objects[pid], objects) if objects[pid]["type"] == "figure" else objects[pid]
        target = rigs.get(proot["id"]) or made[pid]
        world = child.matrix_world.copy()
        child.parent = target
        child.matrix_world = world

    # fitted objects follow the shape keys of the figure they are fitted to (a geograft on clothing follows the
    # clothing, which follows the body)
    for rec in followers:
        _drive_from(made[rec["conform_target"]], made[rec["id"]], rec)
    for rid, (mesh_obj, rig) in attached.items():
        rec = objects[rid]
        keys = mesh_obj.data.shape_keys
        lost = [m["name"] for m in rec["morphs"] if m["kind"] != "shape" and m["control"] is None
                and (keys is None or m["name"] not in keys.key_blocks)]
        if lost:
            report.warn(f"{rec['label']}: {mesh_obj.name} has no shape key to follow for {', '.join(lost[:5])}"
                        + (f" and {len(lost) - 5} more" if len(lost) > 5 else ""))
        report.objects[rid]["attached_to"] = {"figure": mesh_obj.name, "armature": rig.name}

    t = time.monotonic()
    values = {}  # figure id -> control values in the package's pose (sliders at their values)
    for rec in roots + followers:
        if rec["id"] in attached:  # its armature keeps its own pose (pose_attached_bones)
            continue
        try:
            values[rec["id"]] = control_values(rec, _fitted_chain(rec, objects))
        except formula.FormulaError as e:
            report.warn(f"{rec['label']}: controls not evaluated: {e}")
            values[rec["id"]] = None
    for rec in roots:
        rig = rigs[rec["id"]]
        world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
        centers = pose.current_centers(rec["skeleton"], rec.get("driven_pivots", []), values[rec["id"]]) \
            if rec.get("driven_pivots") and values[rec["id"]] is not None else None
        dev = pose.deviation(rec["skeleton"], rec["pose"], rec["world_matrix"], centers)
        report.pose_deviation_cm[rec["id"]] = max(dev.values()) if dev else 0.0
        order = [b["name"] for b in rec["skeleton"]]
        for name, frec in extra_bones[rec["id"]].items():
            world[name] = next(p["world_matrix"] for p in frec["pose"] if p["bone"] == name)
            order.append(name)
        if apply_daz_pose:
            apply_pose(rig, rec, world, order)
            for frec in family[rec["id"]]:  # bones with slider parts: the user's part on their channels
                if values[frec["id"]] is not None:
                    apply_user_channels(rig, frec, values[frec["id"]], _fitted_chain(frec, objects))
    if apply_daz_pose:
        for rid, (_mesh, rig) in attached.items():
            root = objects[ATTACHED_ROOT + rig.name]
            names = [n for n, frec in extra_bones[root["id"]].items() if frec["id"] == rid]
            pose_attached_bones(rig, objects[rid], root, names)
    report.timings["pose"] = round(time.monotonic() - t, 3)

    def holder_of(rid):  # the Blender object a package object is held by: its armature for a figure
        if rid not in made or rid not in objects:
            return None
        root = _figure_root(objects[rid], objects) if objects[rid]["type"] == "figure" else objects[rid]
        return rigs.get(root["id"]) or made[rid]
    cams = cameras.build_cameras(context, pkg.manifest, collection, holder_of, report)
    if set_camera:
        cameras.set_scene_camera(context, pkg.manifest, cams, report)
    made_lights = lighting.build_lights(context, pkg.manifest, collection, holder_of, report)
    if set_world:
        lighting.set_world(context, pkg.manifest, made_lights, report)

    t = time.monotonic()
    for rec in roots + followers:
        # a fitted figure's own correctives read its bones, which are the figure's bones of the same name
        rig = rigs[_figure_root(rec, objects)["id"]]
        report.objects[rec["id"]]["drivers"] = add_correctives(rig, made[rec["id"]], rec, report,
                                                               _fitted_chain(rec, objects))
        store_formulas(made[rec["id"]], rec)  # a slider update adds to them (plan item 14.3)
    report.timings["drivers"] = round(time.monotonic() - t, 3)

    t = time.monotonic()
    for rec in hd_objects:
        root = _figure_root(rec, objects) if rec["type"] == "figure" else None
        rig = rigs[root["id"]] if root else None
        result = hdshape.reshape(context, made[rec["id"]], rec, folder, rig)
        report.objects[rec["id"]]["hd"] = result
        if not result["max_error_cm"] <= HD_TOLERANCE_CM:
            report.warn(f"{rec['label']}: HD shape off by up to {result['max_error_cm']:.6f} cm")
    report.timings["hd"] = round(time.monotonic() - t, 3)

    new_rigs = {r["id"]: rigs[r["id"]] for r in roots}  # a figure already in the scene keeps its sliders' values
    for rig in new_rigs.values():
        set_slider_values(rig)
    if animated:
        from . import animation as anim  # it imports this module
        t = time.monotonic()
        report.animation = anim.import_animation(context, pkg.manifest, objects, ordered, new_rigs, made, family,
                                                 roots, report, set_timeline, folder=folder, grafts=grafts,
                                                 cameras=cams)
        report.timings["animation"] = round(time.monotonic() - t, 3)
    if attached and not collection.objects and not collection.children:
        # everything went to figures already in the scene: no empty collection
        bpy.data.collections.remove(collection)
        collection = next(iter(next(iter(attached.values()))[0].users_collection), context.scene.collection)
    context.view_layer.update()
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    result["collection"] = collection.name
    result["armatures"] = {k: v.name for k, v in new_rigs.items()}
    return result
