"""Rigify control rig for an imported Genesis 9 figure (plan item 6).

Builds a metarig from Rigify's own human metarig fitted to the Daz bones (face, breast and pelvis bones removed, a
fifth torso bone added: Genesis 9 has a pelvis and four spine bones), lets Rigify generate the rig, and adds helper
bones to that rig: DBB-<Daz bone> carries the rest frame of its Daz bone and is parented to the Rigify ORG bone of
the same body part; DBL-<Daz bone> carries the same frame in the Daz hierarchy and copies it. Every Daz bone with a
counterpart takes the pose Rigify gives it relative to its Daz parent (`attach`); the others (twist bones,
metatarsals, pectorals, face, eyes) follow their Daz parents and the importer's drivers. The Daz bones keep deforming
the meshes and the correctives keep reading them, so the correctives behave as in Daz for whatever pose the Rigify
controls make; the sliders' parts are added after the Rigify pose (importer.add_slider_helpers) and carry the
children as in Daz. The limbs start without IK stretch (`stretch_off`).
"""

import importlib

import addon_utils
import bpy
from mathutils import Matrix, Vector

HELPER_PREFIX = "DBB-"
LOCAL_PREFIX = "DBL-"
HELPER_COLLECTION = "DBB Helpers"
CONSTRAINT = "DBB Rigify"
SIDES = (("l_", ".L"), ("r_", ".R"))
FINGERS = (("index", "f_index"), ("mid", "f_middle"), ("ring", "f_ring"), ("pinky", "f_pinky"))
HAND_PARTS = ("palm.", "thumb.", "f_")


class RigifyError(Exception):
    pass


def plan():
    """(layout, follow): metarig bone -> (head, tail) specs, and Daz bone -> generated rig bone it follows.

    A spec is (kind, Daz bone): "c" the bone's head (its Daz centre), "t" its tail; "pelvis", "top", "heel" and
    "heel_tail" are worked out in `_point`.
    """
    layout, follow = {}, {"hip": "torso", "pelvis": "ORG-spine"}
    layout["spine"] = (("pelvis", "spine1"), ("c", "spine1"))
    chain = ["spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head"]
    for i, name in enumerate(chain):
        meta = f"spine.{i + 1:03d}"
        layout[meta] = (("c", name), ("c", chain[i + 1]) if i + 1 < len(chain) else ("top", name))
        follow[name] = "ORG-" + meta
    for p, s in SIDES:
        def add(meta, daz, head, tail):
            layout[meta + s] = (head, tail)
            if daz:
                follow[p + daz] = "ORG-" + meta + s

        add("shoulder", "shoulder", ("c", p + "shoulder"), ("c", p + "upperarm"))
        add("upper_arm", "upperarm", ("c", p + "upperarm"), ("c", p + "forearm"))
        add("forearm", "forearm", ("c", p + "forearm"), ("c", p + "hand"))
        add("hand", "hand", ("c", p + "hand"), ("c", p + "mid1"))
        for k, (daz, meta) in enumerate(FINGERS):
            add(f"palm.{k + 1:02d}", daz + "metacarpal", ("c", f"{p}{daz}metacarpal"), ("c", f"{p}{daz}1"))
        for daz, meta in FINGERS + (("thumb", "thumb"),):
            for j in (1, 2, 3):
                tail = ("c", f"{p}{daz}{j + 1}") if j < 3 else ("t", f"{p}{daz}3")
                add(f"{meta}.{j:02d}", f"{daz}{j}", ("c", f"{p}{daz}{j}"), tail)
        add("thigh", "thigh", ("c", p + "thigh"), ("c", p + "shin"))
        add("shin", "shin", ("c", p + "shin"), ("c", p + "foot"))
        add("foot", "foot", ("c", p + "foot"), ("c", p + "toes"))
        add("toe", "toes", ("c", p + "toes"), ("t", p + "toes"))
        add("heel.02", None, ("heel", p + "foot"), ("heel_tail", p + "foot"))
    return layout, follow


def _point(spec, bones):
    """A metarig point (Daz armature space) from a spec of `plan`."""
    kind, name = spec
    b = bones[name]
    if kind == "c":
        return b.head_local.copy()
    if kind == "t":
        return b.tail_local.copy()
    if kind == "pelvis":  # below the first spine bone, at the height of the hip joints
        return Vector((b.head_local.x, b.head_local.y, bones["l_thigh"].head_local.z))
    if kind == "top":  # the head bone is short in Genesis 9: give the head control a head's size
        neck = (b.head_local - bones["neck1"].head_local).length
        return b.head_local + Vector((0.0, 0.0, max(b.length, 1.2 * neck)))
    if kind in ("heel", "heel_tail"):  # under the heel, across the foot, from the inside out (Rigify's own layout)
        toes = bones[name.replace("foot", "toes")]
        ankle = b.head_local
        width = 0.35 * (toes.head_local - ankle).length
        outward = 1.0 if ankle.x >= 0.0 else -1.0
        floor = min(toes.head_local.z, toes.tail_local.z)
        x = ankle.x + (outward if kind == "heel_tail" else -outward) * width
        return Vector((x, ankle.y + 0.4 * width, floor))
    raise RigifyError(f"unknown point kind {kind!r}")


def _frame(direction, normal):
    e1 = direction.normalized()
    e2 = (normal - e1 * normal.dot(e1)).normalized()
    return Matrix((e1, e2, e1.cross(e2))).transposed()


def check(daz_rig):
    """Problems that stop `add_rigify` (empty list: none)."""
    problems = []
    if not addon_utils.check("rigify")[1]:
        problems.append("Rigify is not enabled (Edit > Preferences > Add-ons > Rigify)")
    if daz_rig is None or daz_rig.type != "ARMATURE":
        return problems + ["select the armature of a figure imported from Daz"]
    if daz_rig.get("dbb_rigify") and bpy.data.objects.get(daz_rig["dbb_rigify"]):
        problems.append(f"{daz_rig.name} already has the Rigify rig {daz_rig['dbb_rigify']}")
    layout, follow = plan()
    names = set(follow) | {spec[1] for head_tail in layout.values() for spec in head_tail}
    missing = sorted(n for n in names if n not in daz_rig.data.bones)
    if missing:
        problems.append(f"{daz_rig.name} is not a Genesis 9 armature (missing {', '.join(missing[:6])}"
                        f"{' ...' if len(missing) > 6 else ''})")
    return problems


def _activate(context, obj, mode):
    if context.object and context.object.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")
    for o in context.view_layer.objects.selected:
        o.select_set(False)
    context.view_layer.objects.active = obj
    obj.select_set(True)
    if mode != "OBJECT":
        bpy.ops.object.mode_set(mode=mode)


def build_metarig(context, daz_rig, collection):
    """Rigify's human metarig fitted to the Genesis 9 bones of `daz_rig` (same object transform)."""
    layout, _ = plan()
    bones = daz_rig.data.bones
    _activate(context, daz_rig, "OBJECT")
    bpy.ops.object.armature_human_metarig_add()
    meta = context.view_layer.objects.active
    if meta is daz_rig or meta.type != "ARMATURE":
        raise RigifyError("Rigify did not add its human metarig")
    meta.name = f"{daz_rig.name} metarig"
    for c in list(meta.users_collection):
        c.objects.unlink(meta)
    collection.objects.link(meta)
    meta.matrix_world = daz_rig.matrix_world.copy()
    _activate(context, meta, "EDIT")
    try:
        ebs = meta.data.edit_bones
        # Genesis 9 has five torso bones: shift neck and head down the names and add one
        for old, new in (("spine.006", "spine.007"), ("spine.005", "spine.006"), ("spine.004", "spine.005")):
            ebs[old].name = new
        torso = ebs.new("spine.004")
        torso.head, torso.tail = ebs["spine.003"].tail.copy(), ebs["spine.005"].head.copy()
        torso.roll = ebs["spine.003"].roll
        torso.parent = ebs["spine.003"]
        torso.use_connect = True
        if "Torso" in meta.data.collections:
            meta.data.collections["Torso"].assign(torso)
        ebs["spine.005"].parent = torso
        for s in (".L", ".R"):
            ebs["shoulder" + s].parent = torso
        for eb in list(ebs):  # face, breasts, pelvis controls: no Genesis 9 counterpart here
            if eb.name not in layout:
                ebs.remove(eb)
        missing = [n for n in layout if n not in ebs]
        if missing:
            raise RigifyError(f"Rigify's human metarig has no bone {', '.join(missing)}")

        template = {eb.name: (eb.tail - eb.head, eb.z_axis.copy(), eb.use_connect) for eb in ebs}
        targets = {n: (_point(h, bones), _point(t, bones)) for n, (h, t) in layout.items()}
        hands = {}
        for s in (".L", ".R"):
            t_dir = template["hand" + s][0]
            t_normal = (ebs["palm.01" + s].tail - ebs["hand" + s].head).cross(
                ebs["palm.04" + s].tail - ebs["hand" + s].head)
            g_head, g_tail = targets["hand" + s]
            g_normal = (targets["palm.01" + s][1] - g_head).cross(targets["palm.04" + s][1] - g_head)
            hands[s] = _frame(g_tail - g_head, g_normal) @ _frame(t_dir, t_normal).transposed()
        for eb in ebs:
            eb.use_connect = False
        for name, (head, tail) in targets.items():
            eb = ebs[name]
            eb.head, eb.tail = head, tail
            t_dir, t_z, _ = template[name]
            if name.startswith(HAND_PARTS):
                z = hands[name[-2:]] @ t_z
            else:
                z = t_dir.rotation_difference(tail - head) @ t_z
            eb.align_roll(z)
        for name, (_, _, connected) in template.items():
            eb = ebs[name]
            if connected and eb.parent is not None and (eb.head - eb.parent.tail).length < 1e-6:
                eb.use_connect = True
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    return meta


def generate(context, meta):
    """Generate the Rigify rig from `meta`; Rigify's own errors come through as RigifyError."""
    _activate(context, meta, "OBJECT")
    gen = importlib.import_module("rigify.generate")
    try:
        gen.generate_rig(context, meta)
    except Exception as e:
        raise RigifyError(f"Rigify could not generate the rig: {e}") from e
    rig = meta.data.rigify_target_rig
    if rig is None:
        raise RigifyError("Rigify generated no rig")
    return rig


def attach(context, daz_rig, rig):
    """Helper bones in `rig` and Copy Transforms on the Daz bones that have a counterpart.

    DBB-<bone> carries the Daz bone's rest frame and moves with the Rigify ORG bone of the same body part. DBL-<bone>
    carries the same frame in the Daz hierarchy (child of DBL-<Daz parent>) and copies DBB-<bone>, so its local
    transform is the pose Rigify gives the bone relative to its Daz parent. The Daz bone copies that local transform
    (one without a followed Daz parent, the hip, copies DBB-<bone> in world space): what the importer's slider
    constraints add to a parent then carries its children as in Daz (Waist Bend bends the spine and the arms and the
    head go with it). Without sliders the Daz bones end up where the DBB- helpers are, as with a world-space copy.
    """
    _, follow = plan()
    bones = daz_rig.data.bones
    parents = {name: (bones[name].parent.name if bones[name].parent and bones[name].parent.name in follow else None)
               for name in follow}
    to_rig = rig.matrix_world.inverted() @ daz_rig.matrix_world
    _activate(context, rig, "EDIT")
    try:
        ebs = rig.data.edit_bones
        coll = rig.data.collections.get(HELPER_COLLECTION) or rig.data.collections.new(HELPER_COLLECTION)
        coll.is_visible = False

        def helper(prefix, b):
            eb = ebs.new(prefix + b.name)
            eb.head = to_rig @ b.head_local
            eb.tail = to_rig @ b.tail_local
            length = eb.length
            eb.matrix = to_rig @ b.matrix_local
            eb.length = length
            eb.use_deform = False
            coll.assign(eb)
            return eb

        for name, target in follow.items():
            if target not in ebs:
                raise RigifyError(f"the generated rig has no bone {target}")
            helper(HELPER_PREFIX, bones[name]).parent = ebs[target]
            # local helpers inherit as the Daz bones do, so that their local transforms mean the same
            eb = helper(LOCAL_PREFIX, bones[name])
            eb.use_inherit_rotation = bones[name].use_inherit_rotation
            eb.inherit_scale = bones[name].inherit_scale
            eb.use_local_location = bones[name].use_local_location
        for name, parent in parents.items():
            if parent:
                ebs[LOCAL_PREFIX + name].parent = ebs[LOCAL_PREFIX + parent]
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    # the wrist's twist turns the forearm, as Rigify's own deform bones do (Daz then spreads it on the twist bones)
    for p, s in SIDES:
        con = rig.pose.bones[HELPER_PREFIX + p + "forearm"].constraints.new("COPY_ROTATION")
        con.name = "DBB wrist twist"
        con.target, con.subtarget = rig, "ORG-hand" + s
        con.use_x = con.use_z = False
        con.euler_order = "YXZ"
        con.owner_space = con.target_space = "LOCAL"
    for name in follow:
        con = rig.pose.bones[LOCAL_PREFIX + name].constraints.new("COPY_TRANSFORMS")
        con.name = CONSTRAINT
        con.target, con.subtarget = rig, HELPER_PREFIX + name
    for name in follow:
        pb = daz_rig.pose.bones[name]
        con = pb.constraints.new("COPY_TRANSFORMS")
        con.name = CONSTRAINT
        if parents[name]:
            con.target, con.subtarget = rig, LOCAL_PREFIX + name
            con.owner_space = con.target_space = "LOCAL"
        else:
            con.target, con.subtarget = rig, HELPER_PREFIX + name
        # first: the importer's slider constraints then add what the sliders add to the pose Rigify makes
        pb.constraints.move(len(pb.constraints) - 1, 0)
    daz_rig["dbb_rigify"] = rig.name
    rig["dbb_figure"] = daz_rig.name
    return len(follow)


def stretch_off(rig):
    """Start the limbs without IK stretch (user decision 2026-12-06): Daz deforms a vertex that blends bones of
    different scale its own way (dual-quaternion skinning; up to 0.51 cm at the shoulders when Rigify stretched the
    arms), and Daz itself has no IK stretch. Sets each limb's "IK Stretch" to 0 (also its default) and makes the IK
    bones' own stretch (Rigify's 0.1, which still lengthens a limb by up to 3.5 % toward a target Rigify keeps within
    1.035 limb lengths) follow that switch, so turning IK Stretch back on gives Rigify's behaviour again.
    Returns the names of the bones holding the switch."""
    drivers = {fc.data_path: fc for fc in (rig.animation_data.drivers if rig.animation_data else [])}
    switches, done = set(), set()
    for pb in rig.pose.bones:
        for con in pb.constraints:
            if con.type != "IK" or con.target is not rig or con.subtarget not in rig.pose.bones:
                continue
            # the IK target's distance limit is what Rigify drives with the limb's IK Stretch
            path = None
            for tcon in rig.pose.bones[con.subtarget].constraints:
                fc = drivers.get(f'pose.bones["{con.subtarget}"].constraints["{tcon.name}"].influence')
                for var in (fc.driver.variables if fc else []):
                    if var.targets[0].data_path.endswith('["IK_Stretch"]'):
                        path = var.targets[0].data_path
            if path is None:
                continue
            switches.add(path.split('"')[1])
            chain, b = [], pb
            while b is not None and len(chain) < (con.chain_count or 1):
                chain.append(b)
                b = b.parent
            for b in chain:
                if b.name in done or b.ik_stretch <= 0.0:
                    continue
                done.add(b.name)
                fc = b.driver_add("ik_stretch")
                fc.keyframe_points.clear()
                drv = fc.driver
                drv.type = "SCRIPTED"
                var = drv.variables.new()
                var.name, var.type = "s", "SINGLE_PROP"
                var.targets[0].id = rig
                var.targets[0].data_path = path
                drv.expression = f"{b.ik_stretch:.6g} * s"
    for name in sorted(switches):
        pb = rig.pose.bones[name]
        pb["IK_Stretch"] = 0.0
        pb.id_properties_ui("IK_Stretch").update(default=0.0)
    return sorted(switches)


def add_rigify(context, daz_rig):
    """Metarig, generated rig and constraints for an imported Genesis 9 armature. Returns a summary dict."""
    problems = check(daz_rig)
    if problems:
        raise RigifyError("; ".join(problems))
    collection = daz_rig.users_collection[0] if daz_rig.users_collection else context.scene.collection
    meta = build_metarig(context, daz_rig, collection)
    rig = generate(context, meta)
    switches = stretch_off(rig)
    count = attach(context, daz_rig, rig)
    meta.hide_set(True)
    _activate(context, rig, "POSE")
    return {"metarig": meta.name, "rig": rig.name, "followed": count, "ik_stretch_off": switches}
