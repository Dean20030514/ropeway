"""Build Blender objects from a daz_to_blender exchange package (format/SPEC.md, format 0.1).

Coordinates arrive in Daz space (cm, Y up) and are converted with dbb_format.axes. Composition math runs in Python
floats (double precision); only finished matrices go to mathutils (single precision).
"""

import math
import os
import time
from collections import defaultdict

import bpy
from mathutils import Color, Matrix

from .dbb_format import axes, dson, package, pose

MIN_BONE_CM = 0.1  # Blender removes zero-length bones
FOLLOWER_OFFSET_CM = 1e-5
SHAPE_KEY_LIMIT = 10.0  # Blender's slider range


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


def bone_frame(bone):
    """Blender rest frame of a Daz bone: the Daz orientation with its twist axis turned onto Blender's bone Y.

    Returns (head, tail, x_axis, y_axis, z_axis) in Blender armature space (metres). With this frame a Blender
    Euler rotation in `rotation_mode(bone)` holds the Daz rotation channels (relabelled axes, some negated).
    The tail lies on the twist axis at the length of the Daz bone (centre to end point).
    """
    c, e = bone["center"], bone["end"]
    o = axes.quat_to_matrix(bone["orientation"])
    t = "XYZ".index(bone["rotation_order"][0])
    cols = [_column(o, k) for k in range(3)]
    d = [e[i] - c[i] for i in range(3)]
    s = 1.0 if sum(d[i] * cols[t][i] for i in range(3)) >= 0.0 else -1.0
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

    def warn(self, text):
        self.warnings.append(text)

    def as_dict(self):
        return {
            "folder": self.folder,
            "objects": self.objects,
            "warnings": self.warnings,
            "timings": self.timings,
            "pose_deviation_cm": self.pose_deviation_cm,
            "follower_offsets": self.follower_offsets,
        }


# ------------------------------------------------------------------ materials

def _linear_colour(v):
    c = Color((float(v[0]), float(v[1]), float(v[2])))
    convert = getattr(c, "from_rec709_linear_to_scene_linear", None)
    return tuple(convert()) if convert else tuple(c)


def _prop(props, *labels):
    for label in labels:
        if label in props:
            return props[label]
    return None


def _image_node(nt, path, non_color, report, images):
    if not path:
        return None
    if path not in images:
        if not os.path.isfile(path):
            report.warn(f"texture not found: {path}")
            images[path] = None
        else:
            img = bpy.data.images.load(path, check_existing=True)
            if non_color:
                img.colorspace_settings.name = "Non-Color"
            images[path] = img
    if images[path] is None:
        return None
    node = nt.nodes.new("ShaderNodeTexImage")
    node.image = images[path]
    return node


def build_material(rec, owner_label, report, images):
    """A basic Principled BSDF material (plan item 5 replaces this with shader-type based conversion)."""
    mat = bpy.data.materials.new(rec["name"])
    if mat.node_tree is None:
        mat.use_nodes = True
    mat["dbb_shader"] = rec["shader"]
    mat["dbb_owner"] = owner_label
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return mat
    props = rec["properties"]
    links = nt.links

    base = _prop(props, "Base Color", "Diffuse Color")
    if base:
        if isinstance(base["value"], list) and len(base["value"]) == 3:
            bsdf.inputs["Base Color"].default_value = (*_linear_colour(base["value"]), 1.0)
        tex = _image_node(nt, base["image"], False, report, images)
        if tex:
            links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    for socket, labels in (("Roughness", ("Glossy Roughness", "Specular Lobe 1 Roughness")),
                           ("Metallic", ("Metallic Weight", "Metallicity"))):
        p = _prop(props, *labels)
        if p:
            if isinstance(p["value"], (int, float)) and not isinstance(p["value"], bool):
                bsdf.inputs[socket].default_value = max(0.0, min(1.0, float(p["value"])))
            tex = _image_node(nt, p["image"], True, report, images)
            if tex:
                links.new(tex.outputs["Color"], bsdf.inputs[socket])
    normal = _prop(props, "Normal Map")
    if normal and normal["image"]:
        tex = _image_node(nt, normal["image"], True, report, images)
        if tex:
            nm = nt.nodes.new("ShaderNodeNormalMap")
            if isinstance(normal["value"], (int, float)) and not isinstance(normal["value"], bool):
                nm.inputs["Strength"].default_value = float(normal["value"])
            links.new(tex.outputs["Color"], nm.inputs["Color"])
            links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    cutout = _prop(props, "Cutout Opacity")
    if cutout:
        if isinstance(cutout["value"], (int, float)) and not isinstance(cutout["value"], bool):
            bsdf.inputs["Alpha"].default_value = max(0.0, min(1.0, float(cutout["value"])))
        tex = _image_node(nt, cutout["image"], True, report, images)
        if tex:
            links.new(tex.outputs["Color"], bsdf.inputs["Alpha"])
    return mat


# ------------------------------------------------------------------ meshes

def build_mesh_object(rec, name, collection, report, images, rest=None):
    """Mesh object in the object's rest space (Blender metres). `rest` overrides Mesh.vertices (Daz cm)."""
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

    for mat in rec["materials"]:
        me.materials.append(build_material(mat, rec["label"], report, images))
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
        meta.append({"name": mo["name"], "label": mo["label"], "group": mo["group"], "kind": mo["kind"],
                     "min": float(mo["min"]), "max": float(mo["max"]), "source_url": mo["source_url"] or ""})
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


def _drive_from(target_obj, obj):
    """Shape keys of a fitted object follow the target figure's key of the same name (Daz's auto-follow)."""
    if not obj.data.shape_keys or not target_obj.data.shape_keys:
        return 0
    src = target_obj.data.shape_keys
    n = 0
    for kb in obj.data.shape_keys.key_blocks[1:]:
        if kb.name not in src.key_blocks:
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
        else:
            obj = build_mesh_object(rec, rec["label"], collection, report, images)
            add_shape_keys(obj, rec)
            obj.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
        if subdivision and rec["mesh"]["subd_viewport_level"] > 0:
            sub = obj.modifiers.new("Subdivision", "SUBSURF")
            sub.levels = rec["mesh"]["subd_viewport_level"]
            sub.render_levels = max(rec["mesh"]["subd_render_level"], sub.levels)
        made[rec["id"]] = obj
        report.objects[rec["id"]] = {"object": obj.name, "vertices": rec["mesh"]["vertex_count"],
                                     "faces": len(rec["mesh"]["faces"]), "morphs": len(rec["morphs"])}
    report.timings["meshes"] = round(time.monotonic() - t, 3)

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

    # fitted objects follow the figure's shape keys
    for rec in followers:
        root = _figure_root(rec, objects)
        _drive_from(made[root["id"]], made[rec["id"]])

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

    context.view_layer.update()
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    result["collection"] = collection.name
    result["armatures"] = {k: v.name for k, v in rigs.items()}
    return result
