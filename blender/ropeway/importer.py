# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Build Blender objects from a daz_to_blender exchange package (spec/FORMAT.md).

Coordinates arrive in Daz space (cm, Y up) and are converted with dbb_format.axes. Composition math runs in Python
floats (double precision); only finished matrices go to mathutils (single precision).
"""

import json
import math
import time
from collections import Counter, defaultdict

import bpy
import numpy as np
from mathutils import Matrix, Vector

from . import cameras, collide, hair, hdshape, lighting, looks, rig_pair, sent, shading
from .dbb_format import arkit, arrays, axes, drivers, dson, formula, package, pose, shells, sliders
from .dbb_format.pose import bone_frame, channel_map, rotation_mode, translation_map
from .language import some

SHAPE_KEY_LIMIT = 10.0  # Blender's slider range

# geografts (spec/FORMAT.md "Geografts"): mesh attributes the weld node group reads, and its modifier
GRAFT_PAIR = "dbb_graft_pair"  # graft, point: the target vertex a vertex is welded to, -1 for none
GRAFT_WELD = "dbb_graft_weld"  # graft and target, point: welded vertices
GRAFT_HIDDEN = "dbb_graft_hidden"  # target, face: faces a graft hides
GRAFT_MODIFIER = "Daz Geografts"
WELD_DISTANCE_M = 1e-6  # paired vertices are moved exactly onto the target's first
SHELL_MODIFIER = "Daz Shell"
SHELL_HIDDEN = "dbb_shell_hidden_"  # target, face: faces shell n does not draw (spec/FORMAT.md "Shells")
MIN_TRANSPARENT_BOUNCES = 32  # plan item 8.2: Cycles' transparent bounce limit when cutout surfaces are imported
HD_TOLERANCE_CM = 0.001  # plan item 8.3: Blender's top Multires level against Daz's HD points
FIT_TOLERANCE_CM = 0.001  # plan item 12.4: bone centres and rest-shape samples of the figure `fitted_to` names
ATTACHED_ROOT = "fitted_to:"  # id prefix of the stand-in record of a figure already in the scene (not a valid id)


class ImportError_(Exception):
    """Why a package cannot be imported, for the user."""


# ------------------------------------------------------------------ matrices (lists, double precision)

def mat_inverse(m, what):
    """The inverse of the matrix `m` that Daz gives `what`."""
    try:
        return pose.mat_inverse(m)
    except ValueError:  # singular
        raise ImportError_(f"{what} is scaled to 0 in Daz Studio, so the pose cannot be taken over") from None


def to_lists(m):
    return [[float(m[i][j]) for j in range(4)] for i in range(4)]


# ------------------------------------------------------------------ report

class Report:
    def __init__(self, folder):
        self.folder = folder
        self.warnings = []
        self.notes = []  # those of the warnings that only say what was done (note)
        self.objects = {}
        self.timings = {}
        self.pose_deviation_cm = {}
        self.follower_offsets = {}
        self.materials = []
        self.scene = {}  # scene settings the import changed: name -> [before, after]
        self.sliders = {}  # root figure id -> {"sliders", "helper_bones"}
        self.animation = None  # what animation.import_animation keyed (None: the package has none, or not asked)
        self.simulated = []  # without an animation, animation.play_caches' [{object, frames, file}] (root plan item 84)
        self.content_dirs = None  # Manifest.content_dirs (None: a package written before plan item 12.2)
        self.cameras = {}  # Camera record id -> what cameras.build_cameras made (plan item 19.1)
        self.lights = {}  # Light record id -> what lighting.build_lights made (plan item 19.2)
        self.groups = {}  # Group record id -> what groups.add_groups made (root plan item 98)
        self.instances = {}  # Instance record id -> what groups.add_instances made
        self.changing = False  # an update has checked everything and changes figures of the scene now

    def warn(self, text):
        self.warnings.append(text)

    def note(self, text):
        """A warning that asks nothing of the user: what is in Blender is as it should be (root plan item 123)."""
        self.warnings.append(text)
        self.notes.append(text)

    def as_dict(self):
        return {
            "folder": self.folder,
            "objects": self.objects,
            "materials": self.materials,
            "warnings": self.warnings,
            "notes": self.notes,
            "timings": self.timings,
            "pose_deviation_cm": self.pose_deviation_cm,
            "follower_offsets": self.follower_offsets,
            "scene": self.scene,
            "sliders": self.sliders,
            "animation": self.animation,
            "simulated": self.simulated,
            "cameras": self.cameras,
            "lights": self.lights,
            "groups": self.groups,
            "instances": self.instances,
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


def _keep_edges_hard(me, rec, points):
    """Marks the edges sharp that the materials' Smooth and Angle leave hard in Daz Studio (root plan item 138). A mesh
    with SubD has none there, and with one Blender would subdivide it without the graphics card. An attribute made
    for nothing costs playback, so without a hard edge there is none."""
    pairs = np.empty(2 * len(me.edges), dtype=np.int32)
    me.edges.foreach_get("vertices", pairs)
    hard = arrays.hard_edges(points, rec["mesh"]["faces"], rec["mesh"]["face_materials"], rec["materials"], pairs)
    if hard:
        me.attributes.new("sharp_edge", "BOOLEAN", "EDGE").data.foreach_set("value", hard)


def build_mesh_object(rec, name, collection, report, images, rest=None, uv_names=None):
    """Mesh object in the object's rest space (Blender metres). `rest` overrides Mesh.vertices (Daz cm); `uv_names`
    the UV maps its materials read (a shell's are its target's)."""
    m = rec["mesh"]
    verts = rest if rest is not None else m["vertices"]
    # plan items 15.2, 36 and 29.2: foreach_set copies a buffer of the property's own type whole (a list it converts
    # item by item); dbb_format.arrays makes them from the package's arrays (read with buffers=True) without lists
    me = bpy.data.meshes.new(name)
    me.vertices.add(m["vertex_count"])
    me.vertices.foreach_set("co", arrays.blender_points(verts))
    faces = m["faces"]
    loop_verts, starts = arrays.loops(faces)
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
        layer.uv.foreach_set("vector", arrays.uv_loops(uvset["coords"], uvset["face_indices"]))
        if uvset["name"] == m["active_uv_set"]:
            me.uv_layers.active_index = len(made) - 1
            layer.active_render = True

    attr = me.attributes.new("daz_face_group", "INT", "FACE")
    attr.data.foreach_set("value", arrays.face_values(m["face_group_indices"], "i"))

    if uv_names is None:
        uv_names = made
    # each material's area: emission in lm or W is per area (plan item 19.2)
    materials = [bpy.data.materials.new(mat["name"]) for mat in rec["materials"]]
    for mat in materials:  # before the faces name them: Blender clamps an index past the last one
        me.materials.append(mat)
    me.polygons.foreach_set("material_index", arrays.face_values(m["face_materials"], "I"))
    for mat, record, area in zip(materials, rec["materials"], shading.material_areas(me, len(materials))):
        shading.fill_material(mat, record, rec["label"], report, images, uv_names, area=area)
    shading.set_bump_distances(me)
    for mat, record in zip(materials, rec["materials"]):
        looks.note(mat, record, report.folder)
    me.shade_smooth()
    if not (m["subd_viewport_level"] or m["subd_render_level"]):
        _keep_edges_hard(me, rec, verts)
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


def put_shape_key(obj, mo, basis):
    """The Morph record `mo` as the shape key of its name on `obj` (made when missing): `basis` (flat Blender
    coordinates, doubles: array('d') or a float64 array) plus its deltas (arrays.key_coordinates: summed in doubles,
    rounded to float32 once, plan items 15.2 and 29.2). Returns (key, made) and the entry for obj["dbb_morphs"]."""
    keys = obj.data.shape_keys
    kb = keys.key_blocks.get(mo["name"]) if keys else None
    made = kb is None
    if made:
        kb = obj.shape_key_add(name=mo["name"], from_mix=False)
    kb.points.foreach_set("co", arrays.key_coordinates(basis, mo["deltas"]))
    lo = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["min"])))
    hi = max(-SHAPE_KEY_LIMIT, min(SHAPE_KEY_LIMIT, float(mo["max"])))
    if hi <= lo:
        lo, hi = min(lo, 0.0), max(hi, 1.0)
    kb.slider_min, kb.slider_max = lo, hi
    if made:
        kb.value = float(mo["value"])  # since Blender 5.0 a new key starts at 1.0
    return kb, made, morph_meta(mo, len(kb.points))


def morph_meta(mo, count):
    """The entry for the Morph record `mo` in obj["dbb_morphs"] of a mesh with `count` vertices. "value": what it was
    sent at, the shape a displacement bake measures from (bake.py); "sent": the sums of its deltas (sent.py)."""
    return {"name": mo["name"], "label": mo["label"], "group": mo["group"], "kind": mo["kind"],
            "min": float(mo["min"]), "max": float(mo["max"]), "source_url": mo["source_url"] or "",
            "value": float(mo["value"]), "sent": sent.morph_sums(count, mo)}


def add_shape_keys(obj, rec, rest=None):
    morphs = rec["morphs"]
    if not morphs:
        return
    basis = arrays.blender_points(rest if rest is not None else rec["mesh"]["vertices"], double=True)
    obj.shape_key_add(name="Basis", from_mix=False)
    put = {mo["name"]: put_shape_key(obj, mo, basis) for mo in morphs}
    obj["dbb_morphs"] = [entry for _kb, _made, entry in put.values()]
    values = {mo["name"]: mo["value"] for mo in morphs}
    for s in rec.get("sculpts") or []:
        if s["name"] in values:  # Blender may have cut the name of its key
            sent.put_sculpt(obj, s["name"], put[s["name"]][0].name, values[s["name"]], True)


# why a figure without the notes every import makes now (sent.py, store_formulas) is neither updated nor sent back
OLDER = ("an older version of Ropeway imported it, and this one can neither update it nor send it back: send the whole "
         "figure from Daz Studio again, as a new one")

FORMULAS = "dbb_formulas"  # on a figure's mesh object: what its drivers are made from (plan item 14.3), JSON


def store_formulas(obj, rec):
    """Keeps on the mesh object of the figure record `rec` what add_correctives drives it from (spec/FORMAT.md "Slider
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
        for w, idx in arrays.weight_groups(entries):
            vg.add(idx, w, "REPLACE")


# ------------------------------------------------------------------ armatures

def _object_mode(context):
    if context.object and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def activate(context, obj, mode):
    """Make `obj` the only selected object and the active one, in `mode`."""
    _object_mode(context)
    for o in context.view_layer.objects.selected:
        o.select_set(False)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode=mode)


def _edit_bones(context, arm_obj, add):
    """Run `add(edit_bones)` in edit mode on `arm_obj`, X-Axis Mirror off: it would move their mirrored twins too."""
    mirror, arm_obj.data.use_mirror_x = arm_obj.data.use_mirror_x, False
    try:
        activate(context, arm_obj, "OBJECT")
        # Blender enters edit mode on the view layer's active object and leaves it on the context's, which a caller may
        # have overridden: they have to be the same one
        with context.temp_override(active_object=arm_obj, object=arm_obj):
            bpy.ops.object.mode_set(mode="EDIT")
            try:
                add(arm_obj.data.edit_bones)
            finally:
                bpy.ops.object.mode_set(mode="OBJECT")
    finally:
        arm_obj.data.use_mirror_x = mirror


def reselect(view_layer, selected, active):
    """The selection (names of objects) and the active object (its name or None) put back."""
    objects = view_layer.objects
    for obj in objects:
        obj.select_set(obj.name in selected)
    objects.active = objects.get(active) if active else None


def records(owner, key):
    """The list of records kept on `owner` as `key`, as dicts."""
    return [r.to_dict() for r in owner.get(key, [])]


def basis_coords(obj):
    """Flat coordinates (float64, Blender metres) of the Basis of `obj`, made when it has no shape keys yet."""
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    return rest_coords(obj.data).astype(np.float64)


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
    sent.owner(arm_obj)
    arm_obj["dbb_asset_url"] = rec["source"]["asset_url"] or ""
    if rec.get("node"):  # the figure node's channel frame, for animation back to Daz (spec/FORMAT.md "Animation")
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


def pose_bases(arm_obj, figure_rec, world_by_bone, order):
    """Bone name -> the matrix_basis with which its posed transform equals Daz's (`world_by_bone`: rest-to-world, Daz
    space). Changes nothing."""
    label = figure_rec["label"]
    f_inv = mat_inverse(figure_rec["world_matrix"], label)
    posed, out = {}, {}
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
            rel = pose.mat_mul(mat_inverse(posed[parent.name], f"{label}: {parent.name}"), a)
        out[name] = Matrix(pose.mat_mul(pose.mat_mul(pose.mat_inverse(rest), rel), rest))
    return out


def apply_pose(arm_obj, bases):
    """Pose the bones as `pose_bases` gives them."""
    for name, basis in bases.items():
        arm_obj.pose.bones[name].matrix_basis = basis


# ------------------------------------------------------------------ package

def figure_family(rec, ordered, objects):
    """The figure `rec` and the figures of `ordered` fitted to it, in their order."""
    return [rec] + [r for r in ordered if r is not rec and _figure_root(r, objects) is rec]


def _figure_root(rec, objects):
    seen = set()
    while rec["conform_target"] and rec["conform_target"] in objects and rec["id"] not in seen:
        seen.add(rec["id"])
        rec = objects[rec["conform_target"]]
    return rec


def _fitted_chain(rec, objects):
    """`rec` and the figures it is fitted to, nearest first (spec/FORMAT.md rule 12: a fitted figure's controls may
    read their bones, which share the root's armature)."""
    chain, seen = [rec], {rec["id"]}
    while chain[-1]["conform_target"] in objects and chain[-1]["conform_target"] not in seen:
        chain.append(objects[chain[-1]["conform_target"]])
        seen.add(chain[-1]["id"])
    return chain


def _follower_rest(follower, root, report):
    """Follower rest shape with Daz's follow offsets: a follower bone takes the target bone's transform about the
    follower's own centre, so where the two centres differ Daz moves the weighted vertices by the difference."""
    found = arrays.follower_rest(follower, root)
    if found is None:
        return None
    verts, report.follower_offsets[follower["id"]] = found
    return verts


def _drive_from(target_obj, obj, rec, only=None):
    """Shape keys of a fitted object follow the key of the same name on the figure it is fitted to (Daz's
    auto-follow; spec/FORMAT.md rule 13), except correctives with a control of their own (add_correctives). A sculpt
    of the user's may have another name there (sent.sculpts). `only`: just these key names, their drivers made anew (a
    slider update)."""
    if not obj.data.shape_keys or not target_obj.data.shape_keys:
        return 0
    src = target_obj.data.shape_keys
    own = {m["name"] for m in rec["morphs"] if m["control"]}
    theirs = {name: s["key"] for name, s in sent.sculpts(target_obj).items()}
    n = 0
    for kb in obj.data.shape_keys.key_blocks[1:]:
        source = kb.name if kb.name in src.key_blocks else theirs.get(kb.name)
        if source is None or source not in src.key_blocks or kb.name in own or (only is not None and kb.name not in only):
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
        var.targets[0].data_path = src.key_blocks[source].path_from_id("value")
        n += 1
    return n


# ------------------------------------------------------------------ fitted to a figure already in Blender

def rest_coords(me):
    """Flat rest coordinates (float32, Blender metres) of a mesh: its reference shape key's when it has shape keys."""
    pts = me.shape_keys.reference_key.points if me.shape_keys else me.vertices
    flat = np.empty(3 * len(pts), dtype=np.float32)
    pts.foreach_get("co", flat)
    return flat


def move_mesh(obj, shift):
    """Add `shift` (flat, Blender metres) to the mesh of `obj` and to every shape key: each keeps its delta."""
    me, keys = obj.data, obj.data.shape_keys
    if keys is None:
        me.vertices.foreach_set("co", (rest_coords(me) + shift).astype(np.float32))
    else:
        for kb in keys.key_blocks:
            points = np.empty(3 * len(kb.points), dtype=np.float32)
            kb.points.foreach_get("co", points)
            kb.points.foreach_set("co", (points.astype(np.float64) + shift).astype(np.float32))
        me.vertices.foreach_set("co", rest_coords(me))
    me.update()


def _figure_rig(mesh_obj):
    """The armature a figure mesh imported from Daz deforms with (its own: same dbb_id), or None."""
    for m in mesh_obj.modifiers:
        if m.type == "ARMATURE" and m.object is not None and m.object.get("dbb_id") == mesh_obj.get("dbb_id"):
            return m.object
    return None


def _corrective_shift(mesh_obj):
    """Flat offsets (Blender metres) that take `mesh_obj`'s rest shape to the one a package measures when the morphs
    that read the pose and a shape slider are correctives there, at 0 rather than at their `base`: a package exported
    without the shape groups (spec/FORMAT.md "Shapes and morphs", "Sliders"; Genesis 9's BaseAnime eye morphs read the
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
        n = 3 * len(kb.points)
        a, r = np.empty(n, dtype=np.float32), np.empty(n, dtype=np.float32)
        kb.points.foreach_get("co", a)
        kb.relative_key.points.foreach_get("co", r)
        d = -b * (a.astype(np.float64) - r)
        shift = d if shift is None else shift + d
    return shift


def _fit_problem(mesh_obj, rig, fitted):
    """None when `mesh_obj` and `rig` are the figure `fitted` (Object.fitted_to) names: its bone centres and rest-shape
    samples within FIT_TOLERANCE_CM, its rest shape as Daz sent it (sent.py: what was sculpted on the Basis since is
    the user's) or as a package exported without its shape groups measures it (`_corrective_shift`); else what
    differs."""
    bones = rig.data.bones
    for name, c in fitted["centers"].items():
        bone = bones.get(name)
        if bone is None or "dbb_center" not in bone:
            return f"no bone {name}"
        if max(abs(a - b) for a, b in zip(bone["dbb_center"], c)) > FIT_TOLERANCE_CM:
            return f"joint {name} moved"
    co = sent.rest(mesh_obj.data)
    if co is None:  # imported before it was kept
        co = rest_coords(mesh_obj.data)
    tol = FIT_TOLERANCE_CM * axes.DAZ_TO_BLENDER_SCALE
    want = [(i, axes.point_to_blender((x, y, z))) for i, x, y, z in fitted["samples"]]

    def fits(shift):
        return all(max(abs(co[3 * i + k] + (shift[3 * i + k] if shift is not None else 0.0) - w[k])
                       for k in range(3)) <= tol for i, w in want)

    if fits(None):
        return None
    shift = _corrective_shift(mesh_obj)
    return None if shift is not None and fits(shift) else "another rest shape"


def named_figures(context, label, name, asset_url, vertex_count=None):
    """([(figure mesh, armature)], None) of the figures of the scene from the Daz figure `name` of the asset `asset_url`
    (with `vertex_count`: whose meshes have that many vertices, as sent and now), else ([], why there is none)."""
    named, foreign = [], None
    for obj in context.scene.objects:
        if obj.type != "MESH" or obj.get("dbb_name") != name or (obj.get("dbb_asset_url") or "") != (asset_url or ""):
            continue
        if vertex_count is not None and not obj.get("dbb_vertex_count") == vertex_count == len(obj.data.vertices):
            continue
        rig = _figure_rig(obj)
        if rig is not None:
            named.append((obj, rig))
        elif foreign is None:  # deformed by a rig Rigify generated (it marks its data with rig_id), not by Ropeway's
            foreign = next((m.object for m in obj.modifiers if m.type == "ARMATURE" and m.object is not None
                            and m.object.type == "ARMATURE" and "rig_id" in m.object.data), None)
    if named:
        return named, None
    if foreign is not None:
        return [], (f"{label} in this scene is deformed by the Rigify rig {foreign.name}, not by its Daz bones (a "
                    f"Rigify rig not made by Ropeway)")
    return [], f"no {label} from Daz Studio in this scene"


def find_fitted_figure(context, fitted):
    """(figure mesh, armature, None) for the figure of the scene that `fitted` (Object.fitted_to) names (spec/FORMAT.md
    "Fitted to a figure not in the package"), else (None, None, why not)."""
    named, why = named_figures(context, fitted["label"], fitted["name"], fitted["asset_url"], fitted["vertex_count"])
    if not named:
        return None, None, why
    problems = [_fit_problem(obj, rig, fitted) for obj, rig in named]
    meant = [i for i, (obj, _rig) in enumerate(named) if obj.get("dbb_label") == fitted["label"]]
    if len(meant) == 1 and problems[meant[0]] is not None:  # it is this one, and never another that has the shape
        named, problems = [named[meant[0]]], [problems[meant[0]]]
    fits = [figure for figure, problem in zip(named, problems) if problem is None]
    if not fits:
        why = problems[-1]
        if any(DAZ_SHAPE in rig for _obj, rig in named):  # plan item 21.2
            return None, None, (f"{fitted['label']} in this scene has another shape ({why}): its shape was applied in "
                                f"Blender, which Daz Studio does not have, or sent to Daz Studio without being "
                                f"applied in Blender")
        return None, None, (f"{fitted['label']} in this scene has another shape ({why}): changed in Daz Studio since, "
                            f"or exported with other morphs")
    if len(fits) > 1:
        chosen = meant_figures(context, fits, fitted["label"])
        if len(chosen) != 1:
            return None, None, f"{len(fits)} figures {fitted['label']} fit: select the one to attach to"
        fits = chosen
    obj, rig = fits[0]  # Ropeway's Rigify rig only poses the Daz bones, which still deform the figure (plan item 14.1)
    return obj, rig, None


def meant_figures(context, figures, label):
    """Those of `figures` ((figure mesh, armature) pairs) that one called `label` in Daz Studio can be: the only one that
    had this label when it was imported ("Genesis 9 (2)"), else those the user has selected or active."""
    same = [f for f in figures if f[0].get("dbb_label") == label]
    if len(same) == 1:
        return same
    active = context.view_layer.objects.active
    return [f for f in figures if f[0].select_get() or f[1].select_get() or active in f]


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
        rel = axes.matrix_to_blender(pose.mat_mul(mat_inverse(parent, f"{rec['label']}: {p}"), world[name]))
        rest = to_lists(rig.data.bones[name].matrix_local)
        rig.pose.bones[name].matrix_basis = Matrix(pose.mat_mul(pose.mat_mul(pose.mat_inverse(rest), rel), rest))


# ------------------------------------------------------------------ geografts

def _set_attribute(me, name, type_, domain, values):
    attr = me.attributes.get(name)
    if attr is None:
        attr = me.attributes.new(name, type_, domain)
    attr.data.foreach_set("value", values)


def _active_uv(obj):
    uv = obj.data.uv_layers.active
    return uv.name if uv is not None else None


def build_graft_weld(target, grafts):
    """A geometry nodes modifier on `target` that shows Daz's welded mesh (spec/FORMAT.md "Geografts"): each graft's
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
        links.new(shading.named_attribute(nodes, GRAFT_PAIR, "INT"), sample.inputs["Index"])
        move = nodes.new("GeometryNodeSetPosition")
        links.new(info.outputs["Geometry"], move.inputs["Geometry"])
        links.new(shading.named_attribute(nodes, GRAFT_WELD, "BOOLEAN"), move.inputs["Selection"])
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
            links.new(shading.named_attribute(nodes, graft_uv, "FLOAT_VECTOR"), store.inputs["Value"])
            geometry = store.outputs["Geometry"]
        links.new(geometry, join.inputs[0])
    links.new(g_in.outputs[0], join.inputs[0])
    hide = nodes.new("GeometryNodeDeleteGeometry")
    hide.domain = "FACE"
    hide.mode = "EDGE_FACE"  # keep every vertex: the target's vertex indices stay Daz's
    links.new(join.outputs[0], hide.inputs["Geometry"])
    links.new(shading.named_attribute(nodes, GRAFT_HIDDEN, "BOOLEAN"), hide.inputs["Selection"])
    weld = nodes.new("GeometryNodeMergeByDistance")
    links.new(hide.outputs[0], weld.inputs["Geometry"])
    links.new(shading.named_attribute(nodes, GRAFT_WELD, "BOOLEAN"), weld.inputs["Selection"])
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
    """A geometry nodes modifier on the shell's empty object `obj` that draws it as Daz does (spec/FORMAT.md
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
        links.new(shading.named_attribute(nodes, hidden_attr, "BOOLEAN"), draw.inputs[1])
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
    `drivers.plan`: ("bone", bone, Blender Euler index), ("slider", control id) or ("control", control id), the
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


# ------------------------------------------------------------------ sliders (spec/FORMAT.md "Sliders")

SLIDER_HELPERS = "DBB Slider Helpers"  # bone collection (hidden) of the helper bones below
SLIDER_CONSTRAINT = "DBB Slider"  # name prefix of the constraints that add the slider parts


helper_name = sliders.helper_name  # the helper bone that carries a bone's slider parts

LIMITS_CONSTRAINT = "DBB Limits"  # the Limit Rotation constraint with a bone's Daz limits (plan item 17.3)
# Ropeway's constraints on a Daz bone (after Rigify's; what the user adds later goes after them), in this order: the slider parts, then the
# limits (Daz clamps what the user dialled plus what formulas add), then the moved joint centre (a clamp after it
# would keep the translation of the unclamped turn about the moved centre), then on a root bone the figure's scale
# (about the armature's origin, as Daz scales the figure node)
OUR_ORDER = (f"{SLIDER_CONSTRAINT} Rotation", f"{SLIDER_CONSTRAINT} Location", f"{SLIDER_CONSTRAINT} Scale",
               LIMITS_CONSTRAINT, f"{SLIDER_CONSTRAINT} Centre", f"{SLIDER_CONSTRAINT} Centre Back",
               f"{SLIDER_CONSTRAINT} Figure")


def order_constraints(pb, made):
    """Ropeway's constraints of a pose bone last, in OUR_ORDER, but those of the user stay after those they were after.
    `made`: the names of the ones just added; without any, nothing moves."""
    if not made:
        return
    names = [c.name for c in pb.constraints]
    old = [i for i, n in enumerate(names) if n in OUR_ORDER and n not in made]
    after = [n for n in names[old[-1]:] if n not in OUR_ORDER] if old else []
    for name in (*OUR_ORDER, *after):
        i = pb.constraints.find(name)
        if i >= 0:
            pb.constraints.move(i, len(pb.constraints) - 1)


def add_limits(rig, rec, names=None):
    """A Limit Rotation constraint on each bone of `rec` (those in `names`, else all) with its Daz limits
    (spec/FORMAT.md "Limits", plan item 17.3): local space, the bone's Euler order, the legacy behaviour (it clamps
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
        made = c is None
        if made:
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
        order_constraints(pb, (LIMITS_CONSTRAINT,) if made else ())
        count += 1
    return count


def limits_state(rig):
    """True when the armature's Daz limits are on, False when off, None when it has none."""
    found = [c for pb in rig.pose.bones for c in pb.constraints if c.name == LIMITS_CONSTRAINT]
    return None if not found else any(not c.mute for c in found)


def daz_rig(obj, wanted):
    """The Daz armature `obj` stands for (itself, the armature its mesh is parented to, or the one a Rigify rig poses)
    when `wanted(armature)`, else None."""
    if obj is not None and obj.get("dbb_figure"):
        obj = rig_pair.rigged_figure(obj)
    return next((o for o in (obj, getattr(obj, "parent", None))
                 if o is not None and o.type == "ARMATURE" and wanted(o)), None)


def from_daz(obj):
    """Whether `obj` is something from Daz Studio: a figure, a prop, a group, a camera or a light."""
    return any(k in obj for k in ("dbb_id", "dbb_camera", "dbb_light"))


def has_daz_content(scene):
    """Whether something from Daz Studio is in `scene`."""
    return any(map(from_daz, scene.objects))


def deformed_meshes(rig):
    """The meshes `rig` deforms: the figure and what it wears."""
    return [o for o in bpy.data.objects if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object == rig for m in o.modifiers)]


CACHE_MODIFIER = "Daz Simulation"  # the Mesh Cache modifier that shows what dForce made (animation.play_caches)


def warn_drapes(rig, label, report):
    """After an update of the figure of `rig`: what it wears that still shows the simulated shape it came with."""
    names = sorted(o.name for o in deformed_meshes(rig) if any(
        m.type == "MESH_CACHE" and m.name.startswith(CACHE_MODIFIER) and m.show_viewport for m in o.modifiers))
    if names:
        report.warn(f"{label}: still in the simulated shape sent before, which does not follow the figure: {some(names)}")


def limits_rig(obj):
    """The Daz armature whose limits `obj` shows (daz_rig), or None when it has no limits."""
    return daz_rig(obj, lambda o: limits_state(o) is not None)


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
    """The Daz armature whose sliders `obj` shows (daz_rig), or None when it has none."""
    return daz_rig(obj, lambda o: o.get("dbb_sliders"))


def add_sliders(rig, recs):
    """The sliders of a figure and its followers as custom properties of the armature object, at 0 until
    `set_slider_values` (so that the HD shape is fitted to the rest shape), shape sliders at their value from the
    start (the rest shape is measured with them there, spec/FORMAT.md "Sliders"; their default too), listed in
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
    """The ARKit names (spec/FORMAT.md "ARKit names") of the figure `rec` as properties of the armature, 0 to 1, listed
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
        report.note(f"{rec['label']}: {len(lay['missing'])} ARKit names have no slider (send their groups from Daz to "
                    f"use them): {some(lay['missing'])}")
    if lay["none"]:
        report.note(f"{rec['label']}: {len(lay['none'])} ARKit names have no counterpart on this figure: "
                    f"{some(lay['none'])}")
    if lay["approximate"]:
        report.note(f"{rec['label']}: its {len(lay['names'])} ARKit names move the figure's own face controls, which "
                    f"only come close to ARKit's shapes, and a control for both sides moves both")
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


def held_from_daz(rig):
    """Whether what the armature object hangs on came from Daz."""
    return rig.parent is not None and bool(rig.parent.get("dbb_id"))


def figure_transform(context, rig):
    """The transform of the armature object `rig` relative to its parent object, or to the bone of it that holds it, when
    that came from Daz, else its place in the world."""
    dg = context.evaluated_depsgraph_get()
    m = rig.evaluated_get(dg).matrix_world
    if not held_from_daz(rig):
        return m.copy()
    holder = rig.parent.evaluated_get(dg)
    above = holder.matrix_world
    bone = holder.pose.bones.get(rig.parent_bone) if rig.parent_type == "BONE" else None
    if bone is not None:
        above = above @ bone.matrix @ bone.bone.matrix_local.inverted()  # the bone's turn and move from its rest
    return above.inverted() @ m


def place_of(context, rig):
    """Where the figure `rig` stands, as sent.PLACE has it: what from Daz holds it, and its figure_transform without the
    scale Daz gives it (sent.scales), which changes with its shape."""
    m = figure_transform(context, rig)
    noted = sent.scales(rig)
    if noted is not None:
        m = m @ Matrix.Diagonal((*(1.0 / (v or 1.0) for v in noted["figure"]), 1.0))
    held = [str(rig.parent["dbb_id"]), rig.parent_bone if rig.parent_type == "BONE" else ""] if held_from_daz(rig) else []
    return json.dumps({"held": held, "matrix": [v for row in to_lists(m)[:3] for v in row]}, separators=(",", ":"))


def moved_in_blender(context, rig, unanswered=False):
    """Whether the figure `rig` stands elsewhere than Daz Studio last had it (sent.PLACE), by more than single precision
    does (0.002 cm); `unanswered`: it was moved in a package Daz Studio has still to load, so it does in any case. Not when
    that is not known, or when something else from Daz holds it now."""
    if sent.PLACE not in rig:
        return False
    was, now = json.loads(rig[sent.PLACE]), json.loads(place_of(context, rig))
    return was["held"] == now["held"] and (unanswered or any(
        abs(a - b) > (2e-5 if i % 4 == 3 else 1e-5) for i, (a, b) in enumerate(zip(was["matrix"], now["matrix"]))))


def place_figure(rig, rec):
    """The armature object at the world matrix of the figure record `rec` (a pose update). When the figure's scale is
    driven (its "figure" helper, `add_correctives`), its own scale is `rec`'s divided by what the scale channel gives
    in `rec` and times what it gave when sent first: the shape stays Blender's (spec/FORMAT.md "Pose updates").
    Returns the figure's scale put on it (x, y, z, in the world)."""
    rig.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
    scale = figure_scale(rec)
    sent_scale = rig.get(FIGURE_SCALE_SENT)
    cid = next((s["control"] for s in rec.get("scale_channels", []) if s["bone"] is None), None)
    if sent_scale and cid:
        try:
            now = control_values(rec).get(cid)
        except formula.FormulaError:
            now = None
        if now:
            k = float(sent_scale) / float(now)
            rig.scale = rig.scale * k
            scale = tuple(v * k for v in scale)
    return scale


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
DAZ_SHAPE = sent.DAZ_SHAPE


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
    """Helper bones and constraints for the slider parts of bone channels and joint centres (spec/FORMAT.md "Sliders",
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
        made = []
        for kind, role, label, settings in wanted:
            if pb.constraints.get(f"{SLIDER_CONSTRAINT} {label}") is not None:
                continue
            c = pb.constraints.new(kind)
            c.name = f"{SLIDER_CONSTRAINT} {label}"
            made.append(c.name)
            if kind == "ARMATURE":  # the helper's move (pose times rest inverse), applied to the bone as posed
                t = c.targets.new()
                t.target, t.subtarget, t.weight = rig, helper_name(pb.name, role), 1.0
                continue
            c.target, c.subtarget = rig, helper_name(pb.name, role)
            c.owner_space = c.target_space = "LOCAL"
            for k, v in settings.items():
                setattr(c, k, v)
        order_constraints(pb, made)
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
    return drivers.owned_scale_helpers(chain, rig_bones(rig))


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
    they read, also controls of the figures it is fitted to."""
    return sliders.control_values(chain or [rec], roots)


def helper_scales(rig, rec, values, chain=None):
    """Bone name -> what its scale helper gives at the control values `values` (`owned_scale_helpers`, `chain` as
    `_fitted_chain` gives it), for the bones of `rig` that have one."""
    owned = owned_scale_helpers(rig, chain or [rec])
    need = {cid for f, d in owned.values() for cid in f + d} - set(values)
    if need:  # the scales of the figure it is fitted to
        values = dict(values, **control_values(rec, chain, roots=sorted(need)))
    return {name: sliders.helper_scale(entry, values) for name, entry in owned.items()
            if name in rig.pose.bones and helper_name(name, "offset") in rig.pose.bones}


def apply_user_channels(rig, rec, values, chain=None):
    """After apply_pose: the bones with slider parts keep only the user's part on their own channels (the package's
    channels minus what the sliders add); the helpers add the rest. `values`: control values (`control_values`). A
    bone without a helper keeps the whole value (a pose update for a figure imported before its constant offsets,
    plan item 17.2). A bone with a scale helper (`owned_scale_helpers`, `chain` as `_fitted_chain` gives it) keeps its
    scale divided by what the helper gives at `values`, so that it shows the scale sent there (plan item 21.1)."""
    offsets = {k: v for k, v in sliders.channel_offsets(rec.get("offset_channels", []), values).items()
               if helper_name(k[0], "offset") in rig.pose.bones}
    for name, by in helper_scales(rig, rec, values, chain).items():
        pb = rig.pose.bones[name]
        pb.scale = pb.scale / by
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


def figure_scale(rec):
    """The scale (x, y, z) of the figure record `rec` in the world, along Blender's axes."""
    return tuple(Matrix(axes.matrix_to_blender(rec["world_matrix"])).to_scale())


def shape_scales(rig, family, objects, values):
    """Bone name -> the scale (x, y, z along its axes in Blender) that the records of `family` (a figure and those
    fitted to it) give its own channel: BonePose's scales, divided by the parent's where the bone does not inherit
    scale (Blender's bones all do) and by what its scale helper adds (`apply_user_channels`). `values`: record id ->
    `control_values`, None for one that could not be evaluated."""
    bones, posed = {}, {}
    for frec in family:
        for b in frec["skeleton"]:
            bones.setdefault(b["name"], b)
        for p in frec["pose"]:
            posed.setdefault(p["bone"], p)

    def passed(name):  # the scale a bone passes on to its children
        out = 1.0
        while name in posed:
            p = posed[name]
            out *= float(p["general_scale"]) * abs(math.prod(p["scale"])) ** (1.0 / 3.0)
            if not bones[name]["inherits_scale"]:
                break
            name = bones[name]["parent"]
        return out

    out = {}
    for name, p in posed.items():
        b = bones[name]
        k = float(p["general_scale"]) / (1.0 if b["inherits_scale"] else passed(b["parent"]) or 1.0)
        scale = [1.0, 1.0, 1.0]
        for a, (idx, _sign) in channel_map(b).items():
            scale[idx] = k * float(p["scale"]["xyz".index(a)])
        out[name] = scale
    for frec in family:
        if values.get(frec["id"]) is None:
            continue
        for name, by in helper_scales(rig, frec, values[frec["id"]], _fitted_chain(frec, objects)).items():
            if name in out:
                out[name] = [v / by for v in out[name]]
    return out


def add_correctives(rig, mesh_obj, rec, report, chain=None, driven_only=False, rebuild=False):
    """Drivers for what the figure's controls drive (spec/FORMAT.md "Controls", "Sliders"): the shape keys of its
    correctives and expression morphs, its driven bone channels, and on the helper bones (`add_slider_helpers`) the
    slider parts of its channels and its moved joint centres. A control too long to inline (or read by a spline) gets
    a hidden property of the armature with a driver of its own (`drivers.plan`). A fitted figure's bone sources
    may name bones of the figures it is fitted to (`chain`, as `_fitted_chain` gives it). Returns counts.
    `driven_only` (a pose update, plan item 14.2): only the driven bone channels, their drivers (and the hidden
    properties they read) made anew, as a driven channel's control holds the user's own part as a constant.
    `rebuild` (a slider update, plan item 14.3): every driver made anew, the old ones removed first."""
    counts = dict.fromkeys(("correctives", "expressions", "constants", "channels", "offsets", "pivots", "scales",
                            "intermediates", "channel_reads"), 0)
    fresh = driven_only or rebuild  # drivers the import made are there: remove them first
    keys = mesh_obj.data.shape_keys
    try:
        plan = drivers.plan(chain or [rec], rig_bones(rig), set(rig.pose.bones.keys()),
                            set(keys.key_blocks.keys()) if keys else set(), driven_only)
    except formula.FormulaError as e:
        report.warn(f"{rec['label']}: controls not driven: {e}")
        return counts
    if plan is None:
        return counts
    for problem in plan["problems"]:
        report.warn(f"{rec['label']}: {problem}")
    if plan["figure_scale"] is not None:
        rig[FIGURE_SCALE_SENT] = plan["figure_scale"]

    made = {fc.data_path for fc in rig.animation_data.drivers} if rig.animation_data else set()
    slots = arkit_slots(rig)
    for cid, (expr, variables) in plan["hidden"]:
        path = prop_path(sliders.hidden_name(cid))
        if path in made and not fresh:  # another object of the figure reads the same control
            continue
        if fresh:
            rig.driver_remove(path)
        rig[sliders.hidden_name(cid)] = 0.0
        problem = _scripted_driver(new_driver(rig, path), expr, rig, variables, slots)
        if problem:
            report.warn(f"{rec['label']}: control {cid}: {problem}")
        made.add(path)
        counts["intermediates"] += 1
    for name, path, index, label, count, to in plan["jobs"]:
        owner = keys.key_blocks[name] if path == "value" else rig.pose.bones[name]
        if fresh:
            if index is None:
                owner.driver_remove(path)
            else:
                owner.driver_remove(path, index)
        if isinstance(to, float):
            if index is None:
                owner.value = to
                counts["constants"] += 1
            else:
                getattr(owner, path)[index] = to
            continue
        expr, variables = to
        problem = _scripted_driver(new_driver(owner, path, index), expr, rig, variables, slots)
        if problem:
            report.warn(f"{rec['label']}: {label}: {problem}")
        if path == "value":  # a key's value stays within its slider range, a driven one's too
            owner.slider_min, owner.slider_max = -SHAPE_KEY_LIMIT, SHAPE_KEY_LIMIT
        if count:
            counts[count] += 1
    counts["channel_reads"] = read_channels_below(rig)
    return counts


def allow_cutouts(context, report):
    """Cutout surfaces stack up (hair cards, lashes): Cycles shows black where a ray passes more of them than its
    transparent bounce limit allows (Blender's default is 8)."""
    cycles = getattr(context.scene, "cycles", None)
    if cycles is not None and any(m["transparent"] for m in report.materials) and \
            cycles.transparent_max_bounces < MIN_TRANSPARENT_BOUNCES:
        report.scene["cycles_transparent_max_bounces"] = [cycles.transparent_max_bounces, MIN_TRANSPARENT_BOUNCES]
        cycles.transparent_max_bounces = MIN_TRANSPARENT_BOUNCES


def two_kinds(result):
    """(warnings, notes) of an import's result, whose `warnings` have both."""
    notes = [str(n) for n in result["notes"]]
    return [w for w in map(str, result["warnings"]) if w not in notes], notes


def what_imported(result):
    """'N objects and M cameras and K lights' for an import's result (the objects left out when only cameras or
    lights came), with its groups and instances: 'N objects with 1 groups, 3 instances of Chair'."""
    objects, cams, lights = (len(result.get(key) or {}) for key in ("objects", "cameras", "lights"))
    parts = [f"{objects} objects"] if objects or not (cams or lights) else []
    what = " and ".join(parts + ([f"{cams} cameras"] if cams else []) + ([f"{lights} lights"] if lights else []))
    counts = defaultdict(int)
    for x in (result.get("instances") or {}).values():
        counts[x["of"]] += x["count"]
    more = [f"{len(result['groups'])} groups"] if result.get("groups") else []
    more += [f"{n} instances of {name}" for name, n in list(counts.items())[:3]]
    if len(counts) > 3:
        more.append(f"instances of {len(counts) - 3} others")
    return f"{what} with {', '.join(more)}" if more else what


def import_package(folder, context, apply_daz_pose=True, subdivision=True, animation=True, set_timeline=True,
                   set_camera=True, set_world=True, match_colors=True, collision=True, update_figure=False,
                   update_materials=False, onto=None):
    """Import every object, camera and light of the package into a new collection. Returns the report as a dict.

    `set_camera`: make the package's active camera (else its first) the scene's camera, at its render size (plan item
    19.1, spec/FORMAT.md "Cameras"; the result's "cameras" lists the cameras made). The lights come in always (the
    result's "lights" lists them); `set_world`: the scene's world from the package's Iray environment and its view
    exposure from Iray's tone mapper (plan item 19.2, spec/FORMAT.md "Lights and environment"; the result's "scene"
    has "world" and "exposure" when they changed); `match_colors`, only with `set_world`: its view transform and curve
    from it too (lighting.match_colors; "view_transform").

    `animation`: key the package's animation when it has one (spec/FORMAT.md "Animation"; the Daz pose is then applied
    whatever `apply_daz_pose` says); `set_timeline`: give the scene the package's frame rate, frame range and current
    frame (else the keys are re-timed to the scene's frame rate). A package of pose updates (spec/FORMAT.md "Pose
    updates") poses the figures already in the scene instead (update.apply_updates; its result has "update").

    `collision`: keep the clothing Daz's mesh smoothing keeps out of the body out of it (collide.py; an object's row in
    the result then has "collision", what it is kept out of).

    `update_figure`: the figures of a whole package give their shape to those already in the scene instead of coming in
    (resend.update_figures; the options above do not matter then). `update_materials`: their materials, those edited in
    Blender left out (plan item 100), with `update_figure` or alone. `onto`: which figures those are, {record id: (figure
    mesh, armature)} (root plan item 125; else the package's names, labels and what is selected say it).

    The result's "again" lists the figures that were in the scene already and came in once more (again.py asks about
    them): the "record" id, the new "armature", the names of the mesh and armature "meant" by the same figure there (None:
    it cannot be told), the "warning" for the user, and what it says where the sidebar can "ask"."""
    t0 = time.monotonic()
    report = Report(folder)
    pkg = package.read_package(folder, buffers=True)  # the arrays as read, for foreach_set (plan item 29.2)
    if pkg.manifest["direction"] != "daz_to_blender":
        raise ImportError_(f"{folder}: not a daz_to_blender package")
    if pkg.manifest.get("content_dirs") is not None:
        report.content_dirs = list(pkg.manifest["content_dirs"])
    objects = dict(pkg.objects)
    ordered = pkg.object_list()
    try:
        if any(r.get("update") for r in ordered):  # plan items 14.2, 14.3: the pose or sliders of figures in the scene
            from . import update  # it imports this module
            return update.apply_updates(context, pkg, report, animation, set_timeline)
        if update_figure or update_materials:  # root plan items 83 and 100
            from . import resend  # it imports this module
            return resend.update_figures(context, pkg, report, update_figure, update_materials, onto)
    except Exception as e:
        e.changed = report.changing  # for rollback.py: figures of the scene may be partly changed
        raise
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
                mesh_obj, why = None, (f"{rig.name} has no slider {some(missing, 1)}: send {fitted['label']} again "
                                       f"with the same slider groups")
            elif rec.get("offset_channels") or rec.get("driven_pivots"):
                mesh_obj, why = None, f"sliders move bones of {rec['label']}'s own"
        if mesh_obj is None or rig is None:
            report.warn(f"{rec['label']}: imported on its own, not attached ({why})")
            n = rest_bone_sources(rec)
            if n:
                report.warn(f"{rec['label']}: {n} control inputs read bones of {fitted['label']}; they stay at rest")
            continue
        control = rig_pair.control_rig(rig)
        own = [b["name"] for b in rec["skeleton"] if b["name"] not in rig.data.bones]
        if control is not None and own:
            report.note(f"{rec['label']}: its own bones ({some(own)}) follow the Daz bones; the Rigify rig "
                        f"{control.name} has no controls for them")
        rid = ATTACHED_ROOT + rig.name
        objects.setdefault(rid, attached_root(rig, mesh_obj, rid))
        rec["conform_target"] = rid
        attached[rec["id"]] = (mesh_obj, rig)
    camera_recs = pkg.manifest.get("cameras") or []
    light_recs = pkg.manifest.get("lights") or []
    from . import animation as anim  # it imports this module
    still = anim.is_still(pkg.manifest, ordered)  # simulated clothing in a pose, no animation: no keys, no timeline
    animated = animation and not still and pkg.manifest.get("timeline") is not None and (any(
        r.get("animation") or r.get("cache") for r in ordered) or any(c.get("animation") for c in camera_recs))
    if animated and not apply_daz_pose:
        report.note("the Daz pose is applied: the animation starts from it")
        apply_daz_pose = True
    report.timings["read"] = round(time.monotonic() - t0, 3)

    _object_mode(context)
    firsts = [g for g in pkg.manifest.get("groups") or [] if not g.get("instanced_only")] or \
        ordered or camera_recs or light_recs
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
    # plan item 99: a figure sent whole again comes in beside the one of before
    twice = {r["id"]: named_figures(context, r["label"], r["name"], r["source"]["asset_url"])[0] for r in roots}
    again = []
    for rec in roots:
        rigs[rec["id"]] = rig = build_armature(context, rec, collection)
        there = twice[rec["id"]]
        if there:
            meant = there if len(there) == 1 else [f for f in there if f[0].get("dbb_label") == rec["label"]]
            said = f"{rec['label']} was in this scene already ({some([r.name for _m, r in there])}): {rig.name} is " \
                   "another one."
            again.append({
                "record": rec["id"], "armature": rig.name, "meant": [o.name for o in meant[0]] if len(meant) == 1 else None,
                "warning": f"{said} To change the one that was there instead, choose \"Pose and animation\" or \"New shape "
                           "or materials\" in Daz Studio's Send to Blender",
                "ask": f"{said} Update the Old One in Blender's sidebar gives the one that was there this shape and these "
                       "materials instead"})
            report.warn(again[-1]["warning"])
    followers = [r for r in ordered if r["type"] == "figure" and _figure_root(r, objects) is not r]
    extra_bones = defaultdict(dict)  # root id -> bone name -> follower record
    for rec in followers:
        root = _figure_root(rec, objects)
        for name in merge_bones(context, rigs[root["id"]], rec):
            extra_bones[root["id"]][name] = rec
    family = {r["id"]: figure_family(r, followers, objects) for r in roots}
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
            sent.put_rest(obj.data, arrays.blender_points(rest if rest is not None else rec["mesh"]["vertices"]))
            add_vertex_groups(obj, rec["skin"]["weights"])
            mod = obj.modifiers.new("Armature", "ARMATURE")
            mod.object = rig
            mod.use_deform_preserve_volume = rec["skin"]["method"] != "linear"
            if rec["skin"]["method"] == "blended":
                report.note(f"{rec['label']}: blended skinning approximated with dual quaternions")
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
    from . import hidden  # it imports this module
    hidden.parts(ordered, objects, made, grafts, strand_surfaces, report)
    report.timings["strands"] = round(time.monotonic() - t, 3)
    allow_cutouts(context, report)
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

    def holder_of(rid):  # the Blender object a package object is held by: its armature for a figure
        if rid not in made or rid not in objects:
            return None
        root = _figure_root(objects[rid], objects) if objects[rid]["type"] == "figure" else objects[rid]
        return rigs.get(root["id"]) or made[rid]

    # parents (props, and figures parented to another object without being fitted to it); what hangs from a bone waits
    # until the figures are posed
    held = []
    for rec in ordered:
        if rec["type"] == "figure" and _figure_root(rec, objects) is not rec or not rec["parent"]:
            continue
        child = rigs.get(rec["id"]) or made[rec["id"]]
        if rec.get("parent_bone"):
            held.append((child, rec))
        else:
            cameras.place(child, rec, holder_of, report, child.matrix_world.copy())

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
            report.warn(f"{rec['label']}: {mesh_obj.name} has no shape key to follow for {some(lost)}")
        report.objects[rid]["attached_to"] = {"figure": mesh_obj.name, "armature": rig.name}

    t = time.monotonic()
    # what hangs from a bone is put where Daz has it while its figure stands in the Daz pose; when that pose is not
    # wanted, it goes with the bones as they are put back at rest
    posed = apply_daz_pose or any(r.get("parent_bone") for r in ordered + camera_recs + light_recs
                                    + (pkg.manifest.get("instances") or []))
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
        order = [b["name"] for b in rec["skeleton"]]
        for name, frec in extra_bones[rec["id"]].items():
            world[name] = next(p["world_matrix"] for p in frec["pose"] if p["bone"] == name)
            order.append(name)
        if posed:
            apply_pose(rig, pose_bases(rig, rec, world, order))
        centers = pose.current_centers(rec["skeleton"], rec.get("driven_pivots", []), values[rec["id"]]) \
            if rec.get("driven_pivots") and values[rec["id"]] is not None else None
        dev = pose.deviation(rec["skeleton"], rec["pose"], rec["world_matrix"], centers)
        report.pose_deviation_cm[rec["id"]] = max(dev.values()) if dev else 0.0
        if posed:
            for frec in family[rec["id"]]:  # bones with slider parts: the user's part on their channels
                if values[frec["id"]] is not None:
                    apply_user_channels(rig, frec, values[frec["id"]], _fitted_chain(frec, objects))
        sent.put_scales(rig, figure_scale(rec), shape_scales(rig, family[rec["id"]], objects, values))
    if apply_daz_pose:
        for rid, (_mesh, rig) in attached.items():
            root = objects[ATTACHED_ROOT + rig.name]
            names = [n for n, frec in extra_bones[root["id"]].items() if frec["id"] == rid]
            pose_attached_bones(rig, objects[rid], root, names)
    report.timings["pose"] = round(time.monotonic() - t, 3)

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
    context.view_layer.update()  # what hangs from a bone needs the pose, the sliders' part of it included
    for child, rec in held:
        cameras.place(child, rec, holder_of, report, child.matrix_world.copy())
    cams = cameras.build_cameras(context, pkg.manifest, collection, holder_of, report)
    if set_camera:
        cameras.set_scene_camera(context, pkg.manifest, cams, report)
    made_lights = lighting.build_lights(context, pkg.manifest, collection, holder_of, report)
    from . import groups  # it imports cameras.py, which imports this module
    empties = groups.add_groups(context, pkg.manifest, objects, collection, holder_of,
                                {**cams, **{rid: objs[0] for rid, objs in made_lights.items()}}, report)
    instances_hang = groups.holders(context, pkg.manifest, holder_of)
    if posed and not apply_daz_pose:
        for rig in new_rigs.values():
            for pb in rig.pose.bones:
                pb.matrix_basis = Matrix.Identity(4)
    if set_world:
        lighting.set_world(context, pkg.manifest, made_lights, report, match_colors)

    wearers = {rid: (rig, objects[ATTACHED_ROOT + rig.name]["skeleton"]) for rid, (_mesh, rig) in attached.items()}
    if still and apply_daz_pose:
        context.view_layer.update()
        report.simulated = anim.play_caches(folder, ordered, made, [float(context.scene.frame_current)], grafts, report,
                                            wearers)
    elif still:
        report.warn("the simulated shape is left out: it belongs to the Daz pose, which is not applied")
    if animated:
        t = time.monotonic()
        report.animation = anim.import_animation(context, pkg.manifest, objects, ordered, new_rigs, made, family,
                                                 roots, report, set_timeline, folder=folder, grafts=grafts,
                                                 made_cameras=cams, attached=wearers)
        report.timings["animation"] = round(time.monotonic() - t, 3)
    if collision:
        collide.add_all(ordered, objects, made, attached, grafts, report)
    t = time.monotonic()
    drawn = groups.add_instances(context, pkg.manifest, {r["id"]: r for r in ordered}, made, new_rigs, empties, grafts,
                                 collection, holder_of, instances_hang, report)
    report.timings["instances"] = round(time.monotonic() - t, 3)
    hidden.things(context, ordered, made, new_rigs, light_recs, made_lights, *drawn, report)
    if attached and not collection.objects and not collection.children:
        # everything went to figures already in the scene: no empty collection
        bpy.data.collections.remove(collection)
        collection = next(iter(next(iter(attached.values()))[0].users_collection), context.scene.collection)
    context.view_layer.update()
    for rig in new_rigs.values():
        rig[sent.PLACE] = place_of(context, rig)
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    result["collection"] = collection.name
    result["armatures"] = {k: v.name for k, v in new_rigs.items()}
    result["again"] = again
    return result
