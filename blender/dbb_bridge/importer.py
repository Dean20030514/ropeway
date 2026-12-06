"""Build Blender objects from a daz_to_blender exchange package (format/SPEC.md, format 0.5).

Coordinates arrive in Daz space (cm, Y up) and are converted with dbb_format.axes. Composition math runs in Python
floats (double precision); only finished matrices go to mathutils (single precision).
"""

import math
import time
from collections import defaultdict

import bpy
from mathutils import Matrix

from . import hair, hdshape, shading
from .dbb_format import axes, dson, formula, package, pose, shells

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


class ImportError_(Exception):
    pass


# ------------------------------------------------------------------ matrices (lists, double precision)

def mat_mul(a, b):
    return pose.mat_mul(a, b)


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


def rest_tail_daz(bone):
    """The rest position (Daz space, cm) of the Blender bone's tail."""
    head, tail, *_ = bone_frame(bone)
    return axes.point_to_daz(tail)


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
        }


# ------------------------------------------------------------------ meshes

def build_mesh_object(rec, name, collection, report, images, rest=None, uv_names=None):
    """Mesh object in the object's rest space (Blender metres). `rest` overrides Mesh.vertices (Daz cm); `uv_names`
    the UV maps its materials read (a shell's are its target's)."""
    m = rec["mesh"]
    verts = rest if rest is not None else m["vertices"]
    flat = []
    for v in verts:
        flat.extend(axes.point_to_blender(v))
    me = bpy.data.meshes.new(name)
    me.vertices.add(m["vertex_count"])
    me.vertices.foreach_set("co", flat)
    faces = m["faces"]
    starts, loop_verts = [], []
    for f in faces:
        starts.append(len(loop_verts))
        loop_verts.extend(f)
    me.loops.add(len(loop_verts))
    me.loops.foreach_set("vertex_index", loop_verts)
    me.polygons.add(len(faces))
    me.polygons.foreach_set("loop_start", starts)
    me.update(calc_edges=True)

    for i, uvset in enumerate(m["uv_sets"]):
        layer = me.uv_layers.new(name=uvset["name"], do_init=False)
        coords = uvset["coords"]
        uv = []
        for fi in uvset["face_indices"]:
            for k in fi:
                uv.extend(coords[k])
        layer.uv.foreach_set("vector", uv)
        if uvset["name"] == m["active_uv_set"]:
            me.uv_layers.active_index = i
            layer.active_render = True

    attr = me.attributes.new("daz_face_group", "INT", "FACE")
    attr.data.foreach_set("value", m["face_group_indices"])

    if uv_names is None:
        uv_names = [u["name"] for u in m["uv_sets"]]
    for mat in rec["materials"]:
        me.materials.append(shading.build_material(mat, rec["label"], report, images, uv_names))
    me.polygons.foreach_set("material_index", m["face_materials"])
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
    # for "Blender to Daz": the topology a morph must keep, and counts that explain a changed mesh
    obj["dbb_topology"] = dson.topology_fingerprint(m["vertex_count"], faces)
    obj["dbb_edge_count"] = len(me.edges)
    obj["dbb_face_count"] = len(faces)
    obj["dbb_loop_count"] = len(loop_verts)
    return obj


def add_shape_keys(obj, rec, rest=None):
    morphs = rec["morphs"]
    if not morphs:
        return
    verts = rest if rest is not None else rec["mesh"]["vertices"]
    basis = []
    for v in verts:
        basis.extend(axes.point_to_blender(v))
    obj.shape_key_add(name="Basis", from_mix=False)
    meta = []
    s = axes.DAZ_TO_BLENDER_SCALE
    for mo in morphs:
        kb = obj.shape_key_add(name=mo["name"], from_mix=False)
        co = list(basis)
        for i, dx, dy, dz in mo["deltas"]:
            bx, by, bz = axes.vector_to_blender((dx * s, dy * s, dz * s))
            co[i * 3] += bx
            co[i * 3 + 1] += by
            co[i * 3 + 2] += bz
        points = getattr(kb, "points", None) or kb.data
        points.foreach_set("co", co)
        lo = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["min"])))
        hi = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["max"])))
        if hi <= lo:
            lo, hi = min(lo, 0.0), max(hi, 1.0)
        kb.slider_min, kb.slider_max = lo, hi
        kb.value = float(mo["value"])  # since Blender 5.0 a new key starts at 1.0
        # value: what the morph was imported at, the shape a displacement bake measures from (bake.py)
        meta.append({"name": mo["name"], "label": mo["label"], "group": mo["group"], "kind": mo["kind"],
                     "min": float(mo["min"]), "max": float(mo["max"]), "source_url": mo["source_url"] or "",
                     "value": float(mo["value"])})
    obj["dbb_morphs"] = meta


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


def _add_edit_bone(ebs, bone, parent_name):
    head, tail, xb, yb, zb = bone_frame(bone)
    eb = ebs.new(bone["name"])
    eb.head = head
    eb.tail = tail
    m = Matrix(((xb[0], yb[0], zb[0], head[0]),
                (xb[1], yb[1], zb[1], head[1]),
                (xb[2], yb[2], zb[2], head[2]),
                (0.0, 0.0, 0.0, 1.0)))
    length = eb.length
    eb.matrix = m
    eb.length = length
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
        a = axes.matrix_to_blender(mat_mul(f_inv, world_by_bone[name]))  # armature space, rest -> posed
        posed[name] = a
        bone = bones[name]
        rest = to_lists(bone.matrix_local)
        parent = bone.parent
        rel = a
        if parent is not None and parent.name in posed:
            rel = mat_mul(mat_inverse(posed[parent.name]), a)
        basis = mat_mul(mat_mul(mat_inverse(rest), rel), rest)
        arm_obj.pose.bones[name].matrix_basis = Matrix(basis)


# ------------------------------------------------------------------ package

def _figure_root(rec, objects):
    seen = set()
    while rec["conform_target"] and rec["conform_target"] in objects and rec["id"] not in seen:
        seen.add(rec["id"])
        rec = objects[rec["conform_target"]]
    return rec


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


def _drive_from(target_obj, obj, rec):
    """Shape keys of a fitted object follow the key of the same name on the figure it is fitted to (Daz's
    auto-follow; format/SPEC.md rule 13), except correctives with a control of their own (add_correctives)."""
    if not obj.data.shape_keys or not target_obj.data.shape_keys:
        return 0
    src = target_obj.data.shape_keys
    own = {m["name"] for m in rec["morphs"] if m["control"]}
    n = 0
    for kb in obj.data.shape_keys.key_blocks[1:]:
        if kb.name not in src.key_blocks or kb.name in own:
            continue
        fc = kb.driver_add("value")
        drv = fc.driver
        drv.type = "AVERAGE"
        var = drv.variables.new()
        var.name = "value"
        var.type = "SINGLE_PROP"
        var.targets[0].id_type = "KEY"
        var.targets[0].id = src
        var.targets[0].data_path = f'key_blocks["{kb.name}"].value'
        n += 1
    return n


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


def _var_name(i):
    letters = "abcdefghijklmnopqrstuvwxyz"
    return letters[i] if i < len(letters) else f"v{i}"


def _scripted_driver(fcurve, expr, rig, bone_vars):
    """Make `fcurve`'s driver the simple expression `expr` over bone rotation variables
    (`bone_vars`: name -> (bone, Blender Euler index)). Returns a problem string or None."""
    drv = fcurve.driver
    drv.type = "SCRIPTED"
    for name, (bone, idx) in bone_vars.items():
        var = drv.variables.new()
        var.name = name
        var.type = "TRANSFORMS"
        t = var.targets[0]
        t.id = rig
        t.bone_target = bone
        t.transform_type = "ROT_" + "XYZ"[idx]
        t.transform_space = "LOCAL_SPACE"  # constraints included (Rigify), parents not
        t.rotation_mode = "AUTO"  # the bone's own Euler order: the Daz channels
    drv.expression = expr
    if drv.expression != expr:
        return f"expression cut to {len(drv.expression)} characters"
    if not drv.is_simple_expression:
        return "not a simple expression"
    return None


def add_correctives(rig, mesh_obj, rec, report):
    """Drivers for the figure's pose-driven correctives (shape keys) and driven bone channels
    (format/SPEC.md "Controls"). Returns {"correctives", "constants", "channels"} counts."""
    counts = {"correctives": 0, "constants": 0, "channels": 0}
    controls = {c["id"]: c for c in rec.get("controls", [])}
    morphs = [m for m in rec["morphs"] if m["kind"] == "corrective" and m["control"]]
    driven = rec.get("driven_channels", [])
    if not morphs and not driven:
        return counts
    bones = {b["name"]: b for b in rec["skeleton"]}
    maps = {}
    try:
        folded = formula.fold(controls, [m["control"] for m in morphs] + [d["control"] for d in driven])
    except formula.FormulaError as e:
        report.warn(f"{rec['label']}: correctives not driven: {e}")
        return counts

    def expression(cid, limit=formula.EXPRESSION_LIMIT, names=None):
        """(expression, variables) for control `cid`; `names` ((bone, index) -> letter) is shared to build one
        expression from several parts."""
        names = {} if names is None else names

        def var_of(src):
            bone = src["bone"]
            if bone not in maps:
                maps[bone] = channel_map(bones[bone])
            idx, sign = maps[bone][src["axis"]]
            key = (bone, idx)
            if key not in names:
                names[key] = _var_name(len(names))
            return names[key], sign * DEG

        expr = formula.driver_expression(folded, cid, var_of, limit)
        return expr, {name: key for key, name in names.items()}

    keys = mesh_obj.data.shape_keys
    for m in morphs:
        kb = keys.key_blocks.get(m["name"]) if keys else None
        if kb is None:
            continue
        node = folded[m["control"]]
        if isinstance(node, float):
            kb.value = node
            counts["constants"] += 1
            continue
        try:
            expr, bone_vars = expression(m["control"])
        except formula.FormulaError as e:
            report.warn(f"{rec['label']}: corrective {m['name']} not driven: {e}")
            continue
        problem = _scripted_driver(kb.driver_add("value"), expr, rig, bone_vars)
        if problem:
            report.warn(f"{rec['label']}: corrective {m['name']}: {problem}")
        counts["correctives"] += 1

    posed = {p["bone"]: p for p in rec["pose"]}
    by_bone = defaultdict(dict)
    for d in driven:
        by_bone[(d["bone"], d["channel"])][d["axis"]] = d["control"]
    for (bone, channel), axes_ in by_bone.items():
        pb = rig.pose.bones.get(bone)
        if pb is None or bone not in bones:
            continue
        if channel == "rotation":
            cmap = channel_map(bones[bone])
            for axis, cid in axes_.items():
                idx, sign = cmap[axis]
                factor = formula.num(sign / DEG, formula.DIGITS)
                try:
                    expr, bone_vars = expression(cid, formula.EXPRESSION_LIMIT - len(factor) - 1)
                except formula.FormulaError as e:
                    report.warn(f"{rec['label']}: {bone} {channel} {axis} not driven: {e}")
                    continue
                problem = _scripted_driver(pb.driver_add("rotation_euler", idx), f"{formula.atom(expr)}*{factor}",
                                           rig, bone_vars)
                if problem:
                    report.warn(f"{rec['label']}: {bone} {channel} {axis}: {problem}")
                counts["channels"] += 1
            continue
        # translation: each Blender location component mixes the Daz axes; undriven axes keep their current value
        tmap = translation_map(bones[bone])
        current = dict(zip("xyz", posed[bone]["translation"]))
        for i in range(3):
            used = [(axis, tmap[i][k]) for k, axis in enumerate("xyz") if abs(tmap[i][k]) >= 1e-12]
            parts = [a for a, _ in used if a in axes_]
            if not parts:
                continue
            names, terms = {}, []
            try:
                for axis, coef in used:
                    if axis in axes_:
                        expr, _ = expression(axes_[axis], formula.EXPRESSION_LIMIT // len(parts) - 20, names)
                        terms.append(f"{formula.num(coef, formula.DIGITS)}*{formula.atom(expr)}")
                    elif current[axis]:
                        terms.append(formula.num(coef * current[axis], formula.DIGITS))
            except formula.FormulaError as e:
                report.warn(f"{rec['label']}: {bone} translation (Blender {'XYZ'[i]}) not driven: {e}")
                continue
            problem = _scripted_driver(pb.driver_add("location", i), "+".join(terms), rig,
                                       {name: key for key, name in names.items()})
            if problem:
                report.warn(f"{rec['label']}: {bone} translation (Blender {'XYZ'[i]}): {problem}")
            counts["channels"] += 1
    return counts


def import_package(folder, context, apply_daz_pose=True, subdivision=True):
    """Import every object of the package into a new collection. Returns the report as a dict."""
    t0 = time.monotonic()
    report = Report(folder)
    pkg = package.read_package(folder)
    if pkg.manifest["direction"] != "daz_to_blender":
        raise ImportError_(f"{folder}: not a daz_to_blender package")
    objects = pkg.objects
    ordered = pkg.object_list()
    report.timings["read"] = round(time.monotonic() - t0, 3)

    _object_mode(context)
    collection = bpy.data.collections.new(ordered[0]["label"])
    context.scene.collection.children.link(collection)
    images = {}
    rigs = {}  # root figure id -> armature object
    made = {}  # object id -> mesh object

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
    report.timings["armatures"] = round(time.monotonic() - t, 3)

    t = time.monotonic()
    strand_objects = {}  # object id -> (curves object, point counts, points)
    for rec in ordered:
        if rec["type"] == "figure":
            root = _figure_root(rec, objects)
            rig = rigs[root["id"]]
            rest = _follower_rest(rec, root, report) if root is not rec else None
            obj = build_mesh_object(rec, rec["label"] + (" Mesh" if root is rec else ""), collection, report,
                                    images, rest)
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
    # screen-space ray tracing, Blender's default method, 1.5-2.2)
    eevee = getattr(context.scene, "eevee", None)
    if strand_objects and eevee is not None and hasattr(eevee, "use_raytracing") and not eevee.use_raytracing:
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

    t = time.monotonic()
    for rec in roots:
        rig = rigs[rec["id"]]
        world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
        dev = pose.deviation(rec["skeleton"], rec["pose"], rec["world_matrix"])
        report.pose_deviation_cm[rec["id"]] = max(dev.values()) if dev else 0.0
        order = [b["name"] for b in rec["skeleton"]]
        for name, frec in extra_bones[rec["id"]].items():
            world[name] = next(p["world_matrix"] for p in frec["pose"] if p["bone"] == name)
            order.append(name)
        if apply_daz_pose:
            apply_pose(rig, rec, world, order)
    report.timings["pose"] = round(time.monotonic() - t, 3)

    t = time.monotonic()
    for rec in roots + followers:
        # a fitted figure's own correctives read its bones, which are the figure's bones of the same name
        rig = rigs[_figure_root(rec, objects)["id"]]
        report.objects[rec["id"]]["drivers"] = add_correctives(rig, made[rec["id"]], rec, report)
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

    context.view_layer.update()
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    result["collection"] = collection.name
    result["armatures"] = {k: v.name for k, v in rigs.items()}
    return result
