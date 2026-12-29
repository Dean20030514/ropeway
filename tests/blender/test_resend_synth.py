# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 83: a figure sent again with another shape updates the one in the scene (resend.update_figures).

Run: cargo xtask blender-run --version all tests/blender/test_resend_synth.py
No Daz content involved: the shape figure with its sleeve and mouth (synth.shape_figure_package), with its shape sliders
and with the shape baked into the rest shape (`baked`: what Daz sends when the shape groups are not ticked).
- A, B: updated to a random shape, the figure is the one a whole import at that shape gives (REST_TOL_CM: rest mesh,
  every shape key, rest bones, helpers included, kept formulas) and shows at random poses what Daz shows (TOL_CM);
  back and forth four times gives the figure as it was; no object, mesh or material more;
- C: saved, opened again and updated: the same;
- D: what the user did stays: a shape key of their own, a sculpt on the Basis, weights, modifiers, materials, a
  constraint, a bone, collections, an action with keys on bones, sliders and a shape key, NLA, sliders and shape keys
  moved, the world, the render size and the camera; an object on a bone goes with it;
- E: a pose, slider groups and clothing sent afterwards fit on, also with a sculpt on the Basis (the last two on the
  cube figure of the other tests);
- F: every refusal leaves the whole file as it was;
- G: a figure from an older version (nothing kept in the .blend): its package gives what Daz sent; without the package
  it is refused unless told to go on, then the sculpt is gone and the shape is right;
- H: one undo step takes the update back;
- I: clothing that is not in the package follows the shape sliders, and is named;
- J (plan item 88): a shape key from Daz the user edited stays when Daz changed that morph, and is named; one they did
  not edit is written again; from an older version without its package every key that differs stays;
- K (plan item 88): a driver of the user's on a shape slider stays;
- L (plan item 88): clothing whose mesh another object uses stays as it is, in the package or not, and is named;
- negative controls: the rest shape not kept, only the reference key moved, the bones not moved, the scales not
  changed: each is off by more than RED.
"""

import importlib
import json
import os
import random
import shutil
import sys
import tempfile

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import bone_error, evaluated_vertices, max_error, put_shape_pose  # noqa: E402
from dbb_format import axes, package, sliders  # noqa: E402

TOL_CM = 2e-4  # as test_shape_apply_synth.py: single precision
REST_TOL_CM = 1e-4
RED = 100 * TOL_CM
OBJECTS = ("ShapeFigure", "ShapeSleeve", "ShapeMouth")
BONES = ("hip", "spine", "head", "jaw", "eye")
REST = {"rotation": {b: [0.0, 0.0, 0.0] for b in BONES}, "hip": [0.0, 0.0, 0.0]}


def cm(v):
    return list(axes.point_to_daz(tuple(v)))


def baked(own, user=None):
    """synth.shape_figure_package(own, user) as Daz sends it with the shape groups not ticked: the shape in the rest
    shape, the sliders and what only they drive gone, their values folded into the other formulas. LookTall, whose
    rest value a corrective cannot hold, stays as it is at rest: true while the user does not turn the eye about Y."""
    manifest, objects = synth.shape_figure_package(own, user)
    own = dict(synth.SHAPE_OWN, **(own or {}))
    gone = {"TallShape", "LookTall"}
    for rec in objects.values():
        controls = []
        for c in rec["controls"]:
            if c["id"] in own or c["id"].split(":")[0] in gone or c["id"].endswith((":YOrigin", ":YEnd", ":Scale")):
                continue
            c, inputs = dict(c), []
            for s in c["inputs"]:
                cid = s["source"].get("control")
                if cid not in own:
                    inputs.append(dict(s))
                elif s["op"] == "add":
                    c["value"] += s["scalar"] * own[cid] + s["addend"]
                else:  # it multiplies what the others add
                    k = s["scalar"] * own[cid] + s["addend"]
                    inputs = [dict(i, scalar=i["scalar"] * k, addend=i["addend"] * k) for i in inputs]
            controls.append(dict(c, inputs=inputs))
        rec["controls"] = controls
        ids = {c["id"] for c in controls}
        rec["morphs"] = [dict(m, kind="corrective") for m in rec["morphs"] if m["name"] not in gone]
        rec["offset_channels"] = [d for d in rec["offset_channels"] if d["control"] in ids]
        rec["driven_pivots"], rec["scale_channels"] = [], []
    return manifest, objects


def main():
    args = _ext.script_args()
    importer = _ext.install()
    resend = importlib.import_module(_ext.MODULE + ".resend")
    sent = importlib.import_module(_ext.MODULE + ".sent")
    checks, info = {}, {}
    _manifest, objects = synth.shape_figure_package()
    bones0 = {b["name"]: b for b in objects["ShapeFigure"]["skeleton"]}
    props = {cid: sliders.property_name(cid) for cid in synth.SHAPE_OWN}
    tmp = tempfile.mkdtemp(prefix="dbb-resend-")
    rng = random.Random(83)
    kinds = {"sliders": synth.shape_figure_package, "baked": baked}
    count = [0]

    def write(objs):
        count[0] += 1
        folder = os.path.join(tmp, f"package-{count[0]}")
        package.write_package(folder, *objs)
        return folder

    def figure(r):
        return {"arm": bpy.data.objects[r["armatures"]["ShapeFigure"]], "warnings": r["warnings"],
                "collection": r["collection"],
                "meshes": {oid: bpy.data.objects[r["objects"][oid]["object"]] for oid in OBJECTS
                           if oid in r["objects"]}}

    def load(own, kind="sliders", user=None, label=None):
        objs = kinds[kind](own, user)
        if label:
            objs[1]["ShapeFigure"]["label"] = label
        return figure(importer.import_package(write(objs), bpy.context))

    def update(own, kind="sliders", edit=None, **options):
        objs = kinds[kind](own)
        if edit is not None:
            edit(*objs)
        return importer.import_package(write(objs), bpy.context, update_figure=True, **options)

    def remove(f):
        coll = bpy.data.collections[f["collection"]]
        arms = {o.data for o in coll.objects if o.type == "ARMATURE"}
        for o in list(coll.objects):
            bpy.data.objects.remove(o)
        bpy.data.collections.remove(coll)
        for a in arms:
            bpy.data.armatures.remove(a)

    def fresh_file():
        """Nothing in the file, so that names and counts are those of the test."""
        for block in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.actions, bpy.data.materials,
                      bpy.data.cameras, bpy.data.node_groups):
            for x in list(block):
                block.remove(x)
        for c in list(bpy.data.collections):
            bpy.data.collections.remove(c)

    def sliders_of(kind):
        return props if kind == "sliders" else {}

    def random_pose(kind):
        user = synth.random_shape_pose(rng)
        if kind == "baked":
            user["rotation"]["eye"][1] = 0.0
        return user

    def errors(f, shape, user, rest_shape, kind="sliders"):
        """What `f` shows against pose.py, its bones against the centres and ends of `rest_shape` (its rest)."""
        want, world = synth.shape_daz_vertices(objects, shape, user)
        put_shape_pose(importer, f["arm"], sliders_of(kind), bones0, shape if kind == "sliders" else {}, user)
        got = {oid: evaluated_vertices(o) for oid, o in f["meshes"].items()}
        out = {oid: max_error(got[oid], want[oid]) for oid in got}
        out["bones"] = bone_error(f["arm"], synth.shape_figure(rest_shape)["skeleton"], world, importer)
        return out

    def rest_cm(me):
        """The rest shape kept on the mesh `me`, in Daz cm (flat)."""
        co = sent.rest(me)
        return np.array([c for i in range(0, len(co), 3) for c in cm(co[i:i + 3])])

    def key_state(o):
        ref = o.data.shape_keys.reference_key if o.data.shape_keys else None
        out = {"mesh": [c for p in (ref.data if ref else o.data.vertices) for c in cm(p.co)],
               "vertices": [c for v in o.data.vertices for c in cm(v.co)]}
        for kb in (o.data.shape_keys.key_blocks if ref else []):
            out[f"key {kb.name}"] = [c for p in kb.data for c in cm(p.co)]
        return out

    def drivers_of(id_data):
        ad = id_data.animation_data if id_data else None
        return sorted([fc.data_path, fc.array_index, fc.driver.type,
                       fc.driver.expression if fc.driver.type == "SCRIPTED" else "", len(fc.driver.variables)]
                      for fc in (ad.drivers if ad else []))

    def plain(v):
        return v.to_dict() if hasattr(v, "to_dict") else v.to_list() if hasattr(v, "to_list") else \
            [plain(x) for x in v] if isinstance(v, list) else v

    def props_of(x):
        return sorted((k, str(plain(x[k]))) for k in x.keys())

    def rest_state(f):
        arm, state = f["arm"], {}
        for b in arm.data.bones:
            m = b.matrix_local
            state["bone " + b.name] = cm(b.head_local) + cm(b.tail_local) + [x * 100.0 for x in m.col[2][:3]]
            if "dbb_center" in b:
                state["center " + b.name] = [float(v) for v in b["dbb_center"]]
        for oid, o in f["meshes"].items():
            state.update({f"{oid} {k}": v for k, v in key_state(o).items()})
            state["sent " + oid] = [v * 100.0 for v in sent.rest(o.data)]
            kept = importer.kept_formulas(o)
            state["kept " + oid] = [x for b in kept["skeleton"] for x in b["center"] + b["end"]] + \
                [float(m.get("base", 0.0)) for m in kept["morphs"]] + \
                [float(c["value"]) for c in kept["controls"] if c.get("slider")]
            ids = [sorted(c["id"] for c in kept["controls"]), sorted(m["name"] for m in kept["morphs"]),
                   kept["conform_target"]]
            state["kept ids " + oid + json.dumps(ids)] = []
            keys = o.data.shape_keys
            state["drivers " + oid + json.dumps(drivers_of(keys))] = []
        state["drivers " + json.dumps(drivers_of(arm))] = []
        state["figure scale"] = [float(arm.get(importer.FIGURE_SCALE_SENT, 0.0))]
        state["scales"] = [v for n, s in sorted(sent.scales(arm)["bones"].items()) for v in s] + \
            sent.scales(arm)["figure"]
        state["sliders"] = [float(s["value"]) for s in arm.get("dbb_sliders", [])] + \
            [float(arm[s["prop"]]) for s in arm.get("dbb_sliders", []) if s.get("shape")]
        return state

    def state_error(a, b, skip=()):
        a = {k: v for k, v in a.items() if not k.startswith(tuple(skip))} if skip else a
        b = {k: v for k, v in b.items() if not k.startswith(tuple(skip))} if skip else b
        if sorted(a) != sorted(b):
            return float("inf"), sorted(set(a) ^ set(b))[:5]
        worst, where = 0.0, None
        for k in a:
            if len(a[k]) != len(b[k]):
                return float("inf"), [k]
            e = max((abs(x - y) for x, y in zip(a[k], b[k])), default=0.0)
            if e > worst:
                worst, where = e, k
        return worst, where

    def counts():
        return {n: len(getattr(bpy.data, n)) for n in ("objects", "meshes", "armatures", "materials", "collections",
                                                       "images", "node_groups", "shape_keys", "actions")}

    # -- A, B: the shape, with sliders and baked
    for kind in kinds:
        fresh_file()
        f = load(None, kind)
        checks[f"{kind}_imported"] = not f["warnings"]
        start, before = rest_state(f), counts()
        names = sorted(o.name for o in bpy.data.objects)
        v1 = synth.random_shape(rng)
        r = update(v1, kind)
        checks[f"{kind}_updated"] = r.get("update") == "shape" and not r["warnings"] and r["armatures"] == {}
        info[f"{kind}_warnings"] = r["warnings"]
        checks[f"{kind}_nothing_new"] = counts() == before and sorted(o.name for o in bpy.data.objects) == names
        g = load(v1, kind)
        info[f"{kind}_vs_import"] = state_error(rest_state(f), rest_state(g))
        checks[f"{kind}_as_imported"] = info[f"{kind}_vs_import"][0] < REST_TOL_CM
        scale = max(abs(a - b) for a, b in zip(f["arm"].matrix_world.to_scale(), g["arm"].matrix_world.to_scale()))
        info[f"{kind}_scale"] = scale
        checks[f"{kind}_figure_scale"] = scale < 1e-6
        worst = 0.0
        for _ in range(6):
            worst = max(worst, *errors(f, v1, random_pose(kind), v1, kind).values())
        if kind == "sliders":  # every slider still works from the new rest shape
            for _ in range(4):
                worst = max(worst, *errors(f, synth.random_shape(rng), synth.random_shape_pose(rng), v1).values())
        info[f"{kind}_posed_cm"] = worst
        checks[f"{kind}_as_daz"] = worst < TOL_CM
        remove(g)
        # the update keeps the pose
        user = random_pose(kind)
        put_shape_pose(importer, f["arm"], sliders_of(kind), bones0, v1 if kind == "sliders" else {}, user)
        v2 = synth.random_shape(rng)
        update(v2, kind)
        want, _world = synth.shape_daz_vertices(objects, v2, user)
        info[f"{kind}_pose_kept_cm"] = max(max_error(evaluated_vertices(o), want[oid])
                                           for oid, o in f["meshes"].items())
        checks[f"{kind}_pose_kept"] = info[f"{kind}_pose_kept_cm"] < TOL_CM
        for _ in range(4):
            update(synth.random_shape(rng), kind)
            update(None, kind)
        info[f"{kind}_back"] = state_error(rest_state(f), start)
        checks[f"{kind}_back_and_forth"] = info[f"{kind}_back"][0] < REST_TOL_CM

    # -- C: saved and opened again
    fresh_file()
    f = load(None)
    v1 = synth.random_shape(rng)
    update(v1)
    names = {"arm": f["arm"].name, "meshes": {oid: o.name for oid, o in f["meshes"].items()}}
    at_v1 = rest_state(f)
    blend = os.path.join(tmp, "saved.blend")

    def found():
        return {"arm": bpy.data.objects[names["arm"]], "collection": f["collection"],
                "meshes": {oid: bpy.data.objects[n] for oid, n in names["meshes"].items()}}

    bpy.ops.wm.save_as_mainfile(filepath=blend)
    bpy.ops.wm.open_mainfile(filepath=blend)
    f = found()
    checks["reopened_same"] = state_error(rest_state(f), at_v1)[0] == 0.0
    v2 = synth.random_shape(rng)
    checks["reopened_updated"] = update(v2).get("update") == "shape"
    g = load(v2)
    info["reopened_vs_import"] = state_error(rest_state(f), rest_state(g))
    checks["reopened_as_imported"] = info["reopened_vs_import"][0] < REST_TOL_CM
    remove(g)

    # -- D: what the user did stays
    def make_mine(f):
        """The user's own work on the figure `f`; returns the sculpt on its Basis (flat, metres)."""
        arm, body, sleeve = f["arm"], f["meshes"]["ShapeFigure"], f["meshes"]["ShapeSleeve"]
        r = random.Random(7)
        sculpt = [r.uniform(-0.004, 0.004) if i // 3 < 12 else 0.0 for i in range(3 * len(body.data.vertices))]
        for kb in body.data.shape_keys.key_blocks:  # as Blender's sculpt mode moves the keys that hang on the Basis
            for i, p in enumerate(kb.data):
                p.co = [p.co[a] + sculpt[3 * i + a] for a in range(3)]
        for i, v in enumerate(body.data.vertices):
            v.co = body.data.shape_keys.reference_key.data[i].co
        mine = body.shape_key_add(name="MyKey", from_mix=False)
        for p in mine.data:
            p.co = [c + r.uniform(-0.01, 0.01) for c in p.co]
        mine.value = 0.4
        body.vertex_groups["head"].add([0, 1], 0.25, "ADD")
        body.vertex_groups.new(name="mine").add([3], 0.5, "REPLACE")
        m = body.modifiers.new("Mine", "SMOOTH")
        m.factor, m.iterations, m.vertex_group = 0.3, 4, "mine"
        sleeve.modifiers.new("Thick", "SOLIDIFY").thickness = 0.002
        skin = body.material_slots[0].material
        next(n for n in skin.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Roughness"].default_value = 0.123
        skin.node_tree.nodes.new("ShaderNodeTexNoise").name = "mine"
        body.data.materials.append(bpy.data.materials.new("Mine"))
        body.data.polygons[0].material_index = len(body.data.materials) - 1
        empty = bpy.data.objects.new("Prop", None)
        bpy.context.scene.collection.objects.link(empty)
        empty.parent, empty.parent_type, empty.parent_bone = arm, "BONE", "head"
        empty.location = (0.01, 0.02, 0.03)
        c = arm.pose.bones["jaw"].constraints.new("DAMPED_TRACK")
        c.name, c.target, c.influence = "Mine", empty, 0.0
        extra = bpy.data.collections.new("Mine")
        bpy.context.scene.collection.children.link(extra)
        extra.objects.link(body)
        bpy.context.view_layer.objects.active = arm
        bpy.ops.object.mode_set(mode="EDIT")
        eb = arm.data.edit_bones.new("Handle")
        head = arm.data.edit_bones["head"]
        eb.parent, eb.head, eb.tail = head, head.tail, head.tail + head.vector
        bpy.ops.object.mode_set(mode="OBJECT")
        for frame, k in ((1, 0.0), (10, 1.0)):
            for b in ("spine", "head"):
                arm.pose.bones[b].rotation_euler = [0.3 * k, -0.1 * k, 0.2 * k]
                arm.pose.bones[b].keyframe_insert("rotation_euler", frame=frame)
            mine.value = 0.2 + 0.5 * k
            mine.keyframe_insert("value", frame=frame)
        arm.animation_data.action.name = "Mine"
        track = arm.animation_data.nla_tracks.new()
        track.name = "Mine"
        track.strips.new("Mine", 20, arm.animation_data.action)
        bpy.context.scene.world = bpy.data.worlds.new("Mine")
        bpy.context.scene.render.resolution_x = 777
        bpy.context.scene.view_settings.exposure = 1.25
        bpy.context.scene.frame_set(4)
        return sculpt

    def settings(x, skip=()):
        out = {}
        for p in x.bl_rna.properties:
            if p.identifier in skip or p.identifier == "rna_type":
                continue
            v = getattr(x, p.identifier)
            if p.type == "POINTER":
                v = v.name if v is not None and hasattr(v, "name") else None
            elif p.type == "COLLECTION":
                continue
            elif getattr(p, "is_array", False):
                v = [round(float(y), 9) for y in v] if p.type == "FLOAT" else list(v)
            out[p.identifier] = v if isinstance(v, (int, float, str, bool, list, type(None))) else repr(v)
        return out

    def socket_value(i):
        v = getattr(i, "default_value", None)
        return [float(x) for x in v] if hasattr(v, "__len__") and not isinstance(v, str) else str(v)

    def curves(id_data):
        ad = id_data.animation_data if id_data else None
        if ad is None:
            return None
        out = {"action": ad.action.name if ad.action else None,
               "nla": [(t.name, [(s.name, s.frame_start, s.action.name) for s in t.strips]) for t in ad.nla_tracks]}
        if ad.action:
            from bpy_extras import anim_utils
            bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
            out["curves"] = [(fc.data_path, fc.array_index, [list(kp.co) for kp in fc.keyframe_points])
                             for fc in bag.fcurves]
        return out

    def mine_state(f):
        """What the user did on `f`, item by item (each must be the same after an update)."""
        arm, out = f["arm"], {}
        for oid, o in f["meshes"].items():
            keys = o.data.shape_keys
            for kb in (keys.key_blocks[1:] if keys else []):
                rel = kb.relative_key
                out[f"{oid} key {kb.name}"] = [c for p, q in zip(kb.data, rel.data) for c in (p.co - q.co)]
                out[f"{oid} key {kb.name} is"] = [kb.name, kb.mute, kb.vertex_group, rel.name]
            if keys and "MyKey" in keys.key_blocks:
                out[oid + " MyKey"] = [keys.key_blocks["MyKey"].value]
                out[oid + " key animation"] = curves(keys)
            out[oid + " weights"] = [[(g.group, g.weight) for g in v.groups] for v in o.data.vertices]
            out[oid + " groups"] = [g.name for g in o.vertex_groups]
            out[oid + " modifiers"] = [settings(m, ("execution_time",)) for m in o.modifiers]
            out[oid + " slots"] = [s.material.name for s in o.material_slots]
            out[oid + " faces"] = [p.material_index for p in o.data.polygons]
            out[oid + " uvs"] = [[round(x, 6) for d in uv.data for x in d.uv] for uv in o.data.uv_layers]
            for s in o.material_slots:
                tree = s.material.node_tree
                out[f"{oid} nodes {s.material.name}"] = [
                    [n.name, n.type, [socket_value(i) for i in n.inputs]] for n in (tree.nodes if tree else [])]
            out[oid + " collections"] = sorted(c.name for c in o.users_collection)
            out[oid + " parent"] = [o.parent.name if o.parent else None, o.parent_type]
        out["constraints"] = {pb.name: [(c.name, c.type, c.influence, c.mute) for c in pb.constraints]
                              for pb in arm.pose.bones}
        out["animation"] = curves(arm)
        out["bones"] = sorted(b.name for b in arm.data.bones)
        out["pose"] = {pb.name: [list(pb.rotation_euler), list(pb.location), pb.rotation_mode]
                       for pb in arm.pose.bones if ".dbb_" not in pb.name}  # the helpers' are driven
        s = bpy.context.scene
        out["scene"] = [s.world.name, s.render.resolution_x, s.view_settings.exposure, s.frame_current,
                        s.camera.name if s.camera else None]
        prop = bpy.data.objects["Prop"]
        out["prop"] = [list(prop.location), prop.parent_bone, [list(row) for row in prop.matrix_parent_inverse]]
        out["selected"] = [sorted(o.name for o in bpy.context.selected_objects),
                           bpy.context.view_layer.objects.active.name]
        return out

    def differs(a, b):
        out = []
        for k in sorted(set(a) | set(b)):
            x, y = a.get(k), b.get(k)
            if " key " in k and isinstance(x, list) and x and isinstance(x[0], float) and y:
                if max(abs(p - q) for p, q in zip(x, y)) * 100.0 > REST_TOL_CM:
                    out.append(k)
            elif x != y:
                out.append(k)
        return out

    fresh_file()
    f = load(None)
    sculpt = make_mine(f)
    before, had = mine_state(f), counts()
    body = f["meshes"]["ShapeFigure"]
    mine = np.array(key_state(body)["mesh"]) - rest_cm(body.data)
    handle = f["arm"].data.bones["Handle"].matrix_local.copy()
    head = f["arm"].data.bones["head"].matrix_local.copy()
    prop_on = f["arm"].pose.bones["head"].matrix.inverted() @ f["arm"].matrix_world.inverted() @ \
        bpy.data.objects["Prop"].matrix_world
    v1 = synth.random_shape(rng)
    r = update(v1)
    after = mine_state(f)
    info["mine_changed"] = differs(before, after)
    info["mine_changed_to"] = {k: [[x, y] for x, y in zip(before[k].items(), after[k].items()) if x != y][:4]
                               for k in ("constraints", "pose")}
    checks["mine_kept"] = not info["mine_changed"] and counts() == had
    info["mine_warnings"] = r["warnings"]
    info["sculpt_cm"] = float(np.abs(np.array(key_state(body)["mesh"]) - rest_cm(body.data) - mine).max())
    checks["sculpt_kept"] = info["sculpt_cm"] < REST_TOL_CM and max(abs(v) for v in sculpt) > 0.003 and \
        abs(float(np.abs(mine).max()) - 100.0 * max(abs(v) for v in sculpt)) < REST_TOL_CM
    moved = (f["arm"].data.bones["Handle"].matrix_local.translation - handle.translation) - \
        (f["arm"].data.bones["head"].matrix_local.translation - head.translation)
    info["own_bone_cm"] = moved.length * 100.0
    checks["own_bone_goes_with_its_parent"] = info["own_bone_cm"] < REST_TOL_CM
    bpy.context.view_layer.update()
    on = f["arm"].pose.bones["head"].matrix.inverted() @ f["arm"].matrix_world.inverted() @ \
        bpy.data.objects["Prop"].matrix_world
    # along the bone (Y) it goes with the tail, where Blender hangs a bone's children
    info["prop_on_bone_cm"] = max(abs(on[i][j] - prop_on[i][j]) for i in (0, 2) for j in range(4)) * 100.0
    checks["prop_goes_with_its_bone"] = info["prop_on_bone_cm"] < 1e-3
    # a slider and a shape key the user moved keep their value, and are named
    f["arm"][props[synth.TALL]] = 0.9
    r = update(synth.random_shape(rng))
    checks["moved_slider_kept"] = abs(f["arm"][props[synth.TALL]] - 0.9) < 1e-9 and any(
        "keep their values" in w and "Tall" in w for w in r["warnings"])

    # -- E: what comes afterwards fits, with the sculpt on the Basis too
    user = synth.random_shape_pose(rng)
    v2 = synth.random_shape(rng)
    f["arm"].animation_data.action = body.data.shape_keys.animation_data.action = None
    update(v2)
    f["arm"][props[synth.TALL]] = v2[synth.TALL]
    pose = write(synth.pose_update_package(*synth.shape_figure_package(v2, user)))
    r = importer.import_package(pose, bpy.context)
    checks["pose_after"] = r.get("update") == "pose" and not r["warnings"]
    info["pose_after_warnings"] = r["warnings"]
    fresh_file()
    f = load(None)
    update(v2)
    r = importer.import_package(pose, bpy.context)
    want, world = synth.shape_daz_vertices(objects, v2, user)
    bpy.context.view_layer.update()
    info["pose_after_cm"] = max(max_error(evaluated_vertices(o), want[oid]) for oid, o in f["meshes"].items())
    checks["pose_after_as_daz"] = info["pose_after_cm"] < TOL_CM

    # slider groups and clothing on their own, onto the cube figure of the other tests in another shape
    def reshaped(objs):
        """Generated records `objs` (id -> record) with every rest vertex moved a little."""
        for oid, o in objs.items():
            r = random.Random(oid)
            o["mesh"]["vertices"] = [[x + r.uniform(-0.5, 0.5) for x in v] for v in o["mesh"]["vertices"]]
        return objs

    def push(o, by):
        """Move the first vertices of the mesh `o` and of every shape key by `by` (a sculpt on the Basis)."""
        for kb in o.data.shape_keys.key_blocks:
            for p in kb.data[:4]:
                p.co.x += by
        for v, p in zip(o.data.vertices, o.data.shape_keys.reference_key.data):
            v.co = p.co

    def cube(r):
        return {oid: bpy.data.objects[e["object"]] for oid, e in r["objects"].items()}

    def dialled(arm, meshes):
        out = []
        for happy, smile in ((0.25, 0.5), (0.7, -0.3), (1.0, 1.0)):
            for cid, v in (("CubeFigure:Happy", happy), ("CubeFigure:Smile", smile)):
                arm[sliders.property_name(cid)] = v
            arm.update_tag()
            bpy.context.view_layer.update()
            out += [evaluated_vertices(meshes[oid]) for oid in ("CubeFigure", "CubeShirt")]
        return out

    family = synth.cube_slider_family()
    both = [synth.EXPRESSIONS, synth.FACE]
    fresh_file()
    r = importer.import_package(write(synth.whole_package(reshaped(synth.slider_split(family, both)))), bpy.context)
    want = dialled(bpy.data.objects[r["armatures"]["CubeFigure"]], cube(r))
    fresh_file()
    r = importer.import_package(write(synth.whole_package(synth.slider_split(family, both[:1]))), bpy.context)
    arm, meshes = bpy.data.objects[r["armatures"]["CubeFigure"]], cube(r)
    push(meshes["CubeFigure"], 0.01)
    r = importer.import_package(write(synth.whole_package(reshaped(synth.slider_split(family, both[:1])))), bpy.context,
                                update_figure=True)
    checks["cube_updated"] = r.get("update") == "shape" and not r["warnings"]
    r = importer.import_package(write(synth.slider_update_package(reshaped(synth.cube_slider_family()), both[1:])),
                                bpy.context)
    info["sliders_after_warnings"] = r["warnings"]
    checks["sliders_after"] = r.get("update") == "sliders" and not r["warnings"]
    push(meshes["CubeFigure"], -0.01)
    info["sliders_after_cm"] = max(max_error(a, b) for a, b in zip(dialled(arm, meshes), want))
    checks["sliders_after_as_daz"] = info["sliders_after_cm"] < REST_TOL_CM

    def shirt_after(kept):
        """The shirt sent alone after an update and a sculpt; `kept` False: as if the rest shape were not kept."""
        fresh_file()
        importer.import_package(write(synth.cube_figure_package()), bpy.context)
        manifest, objs = synth.cube_figure_package()
        r = importer.import_package(write((manifest, reshaped(objs))), bpy.context, update_figure=True)
        push(cube(r)["CubeFigure"], 0.01)
        real = sent.rest
        if not kept:
            sent.rest = lambda me, key=sent.REST: None
        try:
            return importer.import_package(write(synth.cube_shirt_alone_package(fig=objs["CubeFigure"])), bpy.context)
        finally:
            sent.rest = real

    r = shirt_after(True)
    info["clothing_after_warnings"] = r["warnings"]
    checks["clothing_after"] = not r["warnings"] and "attached_to" in r["objects"]["CubeShirt"] and \
        sum(o.type == "ARMATURE" for o in bpy.data.objects) == 1
    checks["negative_clothing_after"] = "attached_to" not in shirt_after(False)["objects"]["CubeShirt"]

    # -- F: refusals
    def everything():
        """The whole file, as far as an update could change it."""
        bpy.context.view_layer.update()
        out = {"counts": counts(), "names": sorted(o.name for o in bpy.data.objects),
               "selected": sorted(o.name for o in bpy.context.selected_objects)}
        for o in bpy.data.objects:
            out["object " + o.name] = [[list(row) for row in o.matrix_world], o.hide_get(), o.hide_select,
                                       props_of(o)]
            if o.type == "MESH":
                out["mesh " + o.name] = key_state(o)
                out["values " + o.name] = [(k.name, k.value) for k in o.data.shape_keys.key_blocks] \
                    if o.data.shape_keys else []
                out["props " + o.name] = props_of(o.data)
            if o.type == "ARMATURE":
                out["bones " + o.name] = [[b.name, [list(row) for row in b.matrix_local], b.length,
                                           props_of(b)] for b in o.data.bones]
                out["pose " + o.name] = [[pb.name, [list(row) for row in pb.matrix_basis]] for pb in o.pose.bones]
                for x in (o, *(m.data.shape_keys for m in importer.deformed_meshes(o) if m.data.shape_keys)):
                    out[f"drivers {x.name}"] = drivers_of(x)
        return out

    def refused(label, words, prepare=None, undo=None, **options):
        if prepare is not None:
            prepare()
        state = everything()
        kind = options.pop("kind", "sliders")
        try:
            update(v1, kind, **options)
            info["refused_" + label] = "taken"
        except importer.ImportError_ as e:
            info["refused_" + label] = str(e)
        checks["refused_" + label] = words in info["refused_" + label] and everything() == state
        if undo is not None:
            undo()

    fresh_file()
    refused("nothing_there", "no Shape Figure from Daz Studio in this scene")
    f = load(None)
    body, arm = f["meshes"]["ShapeFigure"], f["arm"]
    g = load(None)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = None
    refused("two_there", "select the one to update")
    g["meshes"]["ShapeFigure"].select_set(True)
    was = rest_state(f)
    update(v1)
    checks["selected_one_updated"] = rest_state(f) == was and state_error(rest_state(g), was)[0] > RED
    # root plan item 111: with Daz's labels to tell them apart, the one of that label, whatever is selected
    remove(g)
    g = load(None, label="Shape Figure (2)")
    f["meshes"]["ShapeFigure"].select_set(True)

    def second(_manifest, objs):
        objs["ShapeFigure"]["label"] = "Shape Figure (2)"
    update(v1, edit=second)
    checks["labelled_one_updated"] = rest_state(f) == was and state_error(rest_state(g), was)[0] > RED
    remove(g)
    refused("hidden", "hidden or cannot be selected", lambda: arm.hide_set(True), lambda: arm.hide_set(False))
    refused("no_select", "hidden or cannot be selected", lambda: setattr(arm, "hide_select", True),
            lambda: setattr(arm, "hide_select", False))
    copy = []

    def share():
        copy.append(arm.copy())
        bpy.context.scene.collection.objects.link(copy[0])

    refused("shared_data", "uses the same data", share, lambda: bpy.data.objects.remove(copy[0]))

    def other_faces(_manifest, objs):
        faces = objs["ShapeFigure"]["mesh"]["faces"]
        faces[0] = faces[0][1:] + faces[0][:1]
        faces[0], faces[1] = faces[1], faces[0]

    refused("other_faces", "the faces or the vertex order", edit=other_faces)

    def turned(_manifest, objs):
        for o in objs.values():
            for b in o["skeleton"]:
                if b["name"] == "spine":
                    b["rotation_order"] = "XYZ"

    refused("other_axes", "other axes, parents or rotation orders", edit=turned)
    refused("sliders_missing", "lacks its", kind="baked")

    def no_tall(_manifest, objs):
        for o in objs.values():
            o["morphs"] = [m for m in o["morphs"] if m["name"] != "TallShape"]

    refused("morph_missing", "lacks its morphs", edit=no_tall)

    def own_key():
        body.shape_key_add(name="BrandNew", from_mix=False)

    def brand_new(_manifest, objs):
        m = next(m for m in objs["ShapeFigure"]["morphs"] if m["name"] == "BendFixTall")
        objs["ShapeFigure"]["morphs"].append(dict(m, name="BrandNew", label="Brand New", control=None, value=0.0,
                                                  kind="shape"))

    refused("key_name_taken", "a shape key of your own", own_key,
            lambda: body.shape_key_remove(body.data.shape_keys.key_blocks["BrandNew"]), edit=brand_new)

    def only_clothes(_manifest, objs):
        for o in objs.values():
            if o["id"] != "ShapeSleeve":
                continue
            o["fitted_to"], o["conform_target"], o["parent"] = synth.fitted_to_of(objs["ShapeFigure"]), None, None
        for oid in ("ShapeFigure", "ShapeMouth"):
            del objs[oid]
        _manifest["objects"] = [e for e in _manifest["objects"] if e.get("id", e) not in ("ShapeFigure", "ShapeMouth")]

    try:
        refused("only_clothes", "has no figure to update", edit=only_clothes)
    except package.PackageError as e:
        info["refused_only_clothes"] = f"not written: {e}"
        checks["refused_only_clothes"] = False

    def twins(manifest, objs):
        objs["Twin"] = dict(objs["ShapeFigure"], id="Twin")
        manifest["objects"].append(dict(manifest["objects"][0], id="Twin", file="objects/Twin.json"))

    refused("two_for_one", "2 figures Shape Figure and this scene only one to update: send one at a time", edit=twins)
    # a morph Daz sends now comes in; one the user deleted stays away
    r = update(v1, edit=brand_new)
    checks["new_morph_added"] = "BrandNew" in body.data.shape_keys.key_blocks and \
        "BrandNew" in r["objects"]["ShapeFigure"]["updated"]["keys"][body.name]["added"]
    body.shape_key_remove(body.data.shape_keys.key_blocks["BrandNew"])
    update(v1, edit=brand_new)
    checks["deleted_key_stays_away"] = "BrandNew" not in body.data.shape_keys.key_blocks

    # -- G: a figure from an older version
    def forget(f):
        for o in f["meshes"].values():
            del o.data[sent.REST]
            o["dbb_morphs"] = [{k: v for k, v in m.items() if k != "sent"} for m in o.get("dbb_morphs", [])]
        del f["arm"][sent.SCALES]

    fresh_file()
    f = load(None)
    forget(f)
    body = f["meshes"]["ShapeFigure"]
    make_mine(f)
    before = mine_state(f)
    folder = body["dbb_package"]
    moved_away = folder + "-gone"
    os.rename(folder, moved_away)
    state = everything()
    try:
        update(v1)
        info["older_without_package"] = "taken"
    except resend.Unsure as e:
        info["older_without_package"] = str(e)
    checks["older_without_package_asks"] = "older version" in info["older_without_package"] and everything() == state
    shutil.copytree(write(synth.shape_figure_package(synth.random_shape(rng))), folder)  # the folder was used again
    try:
        update(v1)
        info["older_with_another_package"] = "taken"
    except resend.Unsure as e:
        info["older_with_another_package"] = str(e)
    checks["older_with_another_package_asks"] = everything() == state
    shutil.rmtree(folder)
    os.rename(moved_away, folder)
    checks["older_with_package"] = update(v1).get("update") == "shape"
    info["older_changed"] = differs(before, mine_state(f))
    checks["older_mine_kept"] = not info["older_changed"]
    g = load(v1)
    new, want = rest_state(f), rest_state(g)
    info["older_bones"] = state_error({k: v for k, v in new.items() if k.startswith(("bone", "center", "sent"))
                                       and "Handle" not in k},
                                      {k: v for k, v in want.items() if k.startswith(("bone", "center", "sent"))})
    checks["older_as_imported"] = info["older_bones"][0] < REST_TOL_CM
    remove(g)
    fresh_file()
    f = load(None)
    forget(f)
    shutil.rmtree(f["meshes"]["ShapeFigure"]["dbb_package"])
    for kb in f["meshes"]["ShapeFigure"].data.shape_keys.key_blocks:  # a sculpt on the Basis that is lost
        kb.data[0].co.x += 0.01
    r = update(v1, lose_sculpts=True)
    g = load(v1)
    info["older_forced"] = state_error(rest_state(f), rest_state(g))
    checks["older_forced_as_imported"] = info["older_forced"][0] < REST_TOL_CM
    remove(g)

    # -- H: one undo step
    fresh_file()
    f = load(None)
    make_mine(f)
    names = {"arm": f["arm"].name, "meshes": {oid: o.name for oid, o in f["meshes"].items()}}
    bpy.ops.ed.undo_push(message="before")
    state = everything()
    update(v1)
    bpy.ops.ed.undo_push(message="Update")
    changed = everything() != state
    bpy.ops.ed.undo()
    f = found()
    again = everything()
    info["undo_differs"] = [k for k in state if again.get(k) != state[k]][:5]
    checks["one_undo_step"] = changed and not info["undo_differs"]

    # -- I: clothing that is not in the package
    fresh_file()
    f = load(None)

    def without_sleeve(manifest, objs):
        del objs["ShapeSleeve"]
        manifest["objects"] = [e for e in manifest["objects"] if e.get("id", e) != "ShapeSleeve"]

    r = update(v1, edit=without_sleeve)
    checks["left_out_named"] = any("not in the package" in w and "Shape Sleeve" in w for w in r["warnings"])
    g = load(v1)
    info["left_out"] = state_error(rest_state(f), rest_state(g))
    checks["left_out_follows_the_sliders"] = info["left_out"][0] < REST_TOL_CM
    worst = max(max(errors(f, synth.random_shape(rng), synth.random_shape_pose(rng), v1).values()) for _ in range(4))
    info["left_out_posed_cm"] = worst
    checks["left_out_as_daz"] = worst < TOL_CM

    # -- J: shape keys from Daz the user edited
    def morphs_changed(bend, look):
        """Daz Studio has two morphs of the figure otherwise now: BendFixTall moves its points 8 to 11 by `bend` cm in Z
        (1.5 before), LookTall 24 to 27 by `look` cm in X (2 before)."""
        def edit(_manifest, objs):
            for m in objs["ShapeFigure"]["morphs"]:
                if m["name"] == "BendFixTall":
                    m["deltas"] = [[i, 0.0, 0.0, bend] for i in range(8, 12)]
                if m["name"] == "LookTall":
                    m["deltas"] = [[i, look, 0.0, 0.0] for i in range(24, 28)]
        return edit

    def edited(older=False):
        """A figure whose BendFixTall the user edited: point 9 half a centimetre along X; its Basis is sculpted too."""
        fresh_file()
        f = load(None)
        if older:
            forget(f)
        body = f["meshes"]["ShapeFigure"]
        push(body, 0.01)
        body.data.shape_keys.key_blocks["BendFixTall"].data[9].co.x += 0.005
        return body

    def moves(body, name, points):
        """What the shape key `name` moves its `points` by, in Daz cm."""
        keys = body.data.shape_keys
        return [cm(keys.key_blocks[name].data[i].co - keys.reference_key.data[i].co) for i in points]

    def close(a, b):
        return max(abs(x - y) for p, q in zip(a, b, strict=True) for x, y in zip(p, q, strict=True)) < REST_TOL_CM

    def said(r):
        """(the keys the warning about edited ones names, the report's "kept", its "rewritten")."""
        words = [w.rsplit(": ", 1)[1] for w in r["warnings"] if "shape keys keep their shape" in w]
        keys = r["objects"]["ShapeFigure"]["updated"]["keys"][body.name]
        return words, keys["kept"], keys["rewritten"]

    mine = [[0.0, 0.0, 1.5], [0.5, 0.0, 1.5], [0.0, 0.0, 1.5], [0.0, 0.0, 1.5]]
    body = edited()
    r = update(v1, edit=morphs_changed(2.5, 3.0))
    info["edited_key"] = [moves(body, "BendFixTall", range(8, 12)), moves(body, "LookTall", (24, 27)), r["warnings"]]
    checks["edited_key_stays"] = close(moves(body, "BendFixTall", range(8, 12)), mine)
    checks["other_key_written_again"] = close(moves(body, "LookTall", (24, 27)), [[3.0, 0.0, 0.0]] * 2)
    checks["edited_key_named"] = said(r) == (["BendFixTall"], ["BendFixTall"], ["LookTall"])
    r = update(v1, edit=morphs_changed(2.5, 3.0))  # nothing new from Daz: nothing to say
    checks["edited_key_said_once"] = said(r) == ([], [], []) and close(moves(body, "BendFixTall", range(8, 12)), mine)
    r = update(v1, edit=morphs_changed(3.5, 3.0))
    checks["edited_key_stays_again"] = said(r) == (["BendFixTall"], ["BendFixTall"], []) and \
        close(moves(body, "BendFixTall", range(8, 12)), mine)
    body = edited(older=True)  # what it came with is in its package
    r = update(v1, edit=morphs_changed(2.5, 3.0))
    checks["older_edited_key_stays"] = said(r) == (["BendFixTall"], ["BendFixTall"], ["LookTall"]) and \
        close(moves(body, "BendFixTall", range(8, 12)), mine)
    body = edited(older=True)  # nobody knows what it came with: Update Anyway
    shutil.rmtree(body["dbb_package"])
    r = update(v1, edit=morphs_changed(2.5, 3.0), lose_sculpts=True)
    info["forced_edited_key"] = [said(r), r["warnings"]]
    checks["forced_edited_key_stays"] = said(r) == (["BendFixTall, LookTall"], ["BendFixTall", "LookTall"], []) and \
        close(moves(body, "BendFixTall", range(8, 12)), mine) and \
        close(moves(body, "LookTall", (24, 27)), [[2.0, 0.0, 0.0]] * 2)

    # -- K: the user's own driver on a shape slider
    fresh_file()
    f = load(None)
    path = importer.prop_path(props[synth.TALL])
    f["arm"].driver_add(path).driver.expression = "0.25"
    update(v1)
    own = f["arm"].animation_data.drivers.find(path)
    checks["own_slider_driver_stays"] = own is not None and own.driver.expression == "0.25"

    # -- L: clothing whose mesh another object uses
    for label, edit in (("shared_sent", None), ("shared_left_out", without_sleeve)):
        fresh_file()
        f = load(None)
        sleeve = f["meshes"]["ShapeSleeve"]
        twin = sleeve.copy()
        bpy.context.scene.collection.objects.link(twin)
        for m in [m for m in twin.modifiers if m.type == "ARMATURE"]:
            twin.modifiers.remove(m)
        was, drivers_were = key_state(sleeve), drivers_of(sleeve.data.shape_keys)
        r = update(v1, edit=edit)
        info[label] = r["warnings"]
        checks[f"{label}_stays"] = key_state(sleeve) == was and drivers_of(sleeve.data.shape_keys) == drivers_were
        checks[f"{label}_named"] = [w for w in r["warnings"] if "Shape Sleeve" in w] == [
            f"Shape Sleeve: not updated (another object uses the mesh of {sleeve.name}: make it single-user first)"]
        now = rest_state(f)
        g = load(v1)
        want = rest_state(g)
        info[f"{label}_figure"] = max(max(abs(x - y) for x, y in zip(now[k], want[k], strict=True))
                                      for k in ("ShapeFigure mesh", "bone head"))
        checks[f"{label}_figure_updated"] = info[f"{label}_figure"] < REST_TOL_CM

    # -- negative controls
    def negative(label, target, name, stand_in, kind="baked"):
        fresh_file()
        n = load(None, kind)
        make_mine(n)
        n["arm"].animation_data_clear()
        body = n["meshes"]["ShapeFigure"]
        sculpt = np.array(key_state(body)["mesh"]) - rest_cm(body.data)
        real = getattr(target, name)
        setattr(target, name, stand_in(real))
        try:
            update(far, kind, lose_sculpts=True)
        finally:
            setattr(target, name, real)
        g = load(far, kind)
        a, b = rest_state(n), rest_state(g)
        out = {"mesh": float(np.abs(np.array(a["ShapeFigure mesh"]) - sculpt - np.array(b["ShapeFigure mesh"])).max()),
               "keys": max((max(abs((x - y) - (p - q)) for x, y, p, q in zip(
                   a[f"ShapeFigure key {k.name}"], a["ShapeFigure mesh"], b[f"ShapeFigure key {k.name}"],
                   b["ShapeFigure mesh"])) for k in g["meshes"]["ShapeFigure"].data.shape_keys.key_blocks[1:])),
               "bones": state_error({k: v for k, v in a.items() if k.startswith("bone") and "Handle" not in k},
                                    {k: v for k, v in b.items() if k.startswith("bone")})[0],
               "scales": 100.0 * max(max(abs(x - y) for x, y in zip(pb.scale, n["arm"].pose.bones[pb.name].scale))
                                     for pb in g["arm"].pose.bones)
               + 100.0 * max(abs(x - y) for x, y in zip(g["arm"].scale, n["arm"].scale))}
        info["negative_" + label] = out
        return out

    def rest_forgotten(mine):
        """The sculpt (cm) an update loses when the rest shape was never kept."""
        fresh_file()
        n = load(None)
        plain = np.array(key_state(n["meshes"]["ShapeFigure"])["mesh"])
        mine(n)
        sculpt = np.array(key_state(n["meshes"]["ShapeFigure"])["mesh"]) - plain
        update(far, lose_sculpts=True)
        g = load(far)
        off = [np.array(key_state(x["meshes"]["ShapeFigure"])["mesh"]) for x in (n, g)]
        info["negative_rest_not_kept"] = float(np.abs(off[0] - sculpt - off[1]).max())
        return info["negative_rest_not_kept"]

    far = {synth.TALL: -0.9, synth.HEAD_SIZE: 0.95, synth.SIZE: -0.6}
    good = negative("none", resend, "SAME", lambda real: real)
    checks["negative_none_is_right"] = max(good.values()) < 2 * REST_TOL_CM
    # neither in the .blend nor from the package: the sculpt is taken for Daz's shape
    package_shape = resend._Packages.shape
    resend._Packages.shape = lambda *_: None
    kept = importer.sent.put_rest
    importer.sent.put_rest = lambda me, points: None
    try:
        checks["negative_rest_not_kept"] = rest_forgotten(make_mine) > RED
    finally:
        resend._Packages.shape, importer.sent.put_rest = package_shape, kept

    def reference_only(real):
        def move(obj, shift):
            keys = obj.data.shape_keys
            held = {kb.name: [p.co.copy() for p in kb.data] for kb in keys.key_blocks[1:]} if keys else {}
            real(obj, shift)
            for name, points in held.items():
                for p, co in zip(keys.key_blocks[name].data, points):
                    p.co = co
        return move

    shapes = resend.shapes
    checks["negative_reference_only"] = negative("reference_only", resend.importer, "move_mesh", reference_only)["keys"] > RED
    checks["negative_bones_not_moved"] = negative("bones_not_moved", shapes, "_edit",
                                                  lambda real: lambda ebs, bones: None)["bones"] > RED
    checks["negative_scales_not_changed"] = negative("scales_not_changed", resend, "_rescale",
                                                     lambda real: lambda rig, old, new: {})["scales"] > RED

    # an update leaves the package's animation out, and says so
    fresh_file()
    still, animated = (write(synth.cube_figure_package(sliders=True, animated=on)) for on in (False, True))
    importer.import_package(still, bpy.context)
    told = [importer.import_package(p, bpy.context, update_figure=True)["warnings"] for p in (still, animated)]
    info["update_animated"] = told
    checks["animation_left_out_is_said"] = [sum("animation is not applied" in w for w in ws) for ws in told] == [0, 1]

    _ext.finish(args, checks, info, *([args["out"]] if "out" in args else []))


if __name__ == "__main__":
    main()
