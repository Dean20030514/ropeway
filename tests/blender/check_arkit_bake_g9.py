"""Plan item 9.3d acceptance on Genesis 9, Blender side: the 52 ARKit shape keys (blender/dbb_bridge/arkit_bake.py).

Imports pkg-sliders of a tests/daz/sliders_g9.dsa export run (check_sliders_g9.Figure; all 52 ARKit names reach a
slider) and bakes:
  - with the user's state (sliders set, bones posed by hand and keyed, a name keyed, names set): the figure ends
    exactly as it was (every member's evaluated vertices, pose channels, names and sliders, action and slot,
    constraints, modifiers), and the Basis and 8 keys equal the figure at Daz's rest pose with those sliders;
  - at rest with every slider at 0: each key at 1 (the others 0) on the copies against the figure with that name at 1
    (0.001 cm), and written for Daz (arkit-bake-<version>.json: the copies' vertices of the Basis and of each key,
    the sliders' own values arkit.own_values gives), with two negative controls compared with another record: the
    eyeBlinkLeft key against eyeBlinkRight's, the Basis against jawOpen's; tests/daz/sliders_g9.dsa (mode "check")
    and tests/daz/check_arkit_bake_g9.py compare with Daz;
  - sums: 8 random combinations of 4 to 12 names on the copies against the figure: recorded only;
  - FBX: Blender's own export and import of the copies and the plain armature: every name on some mesh;
  - Rigify: with a Rigify control rig posed at random the bake equals the one at rest without it (its constraints
    are muted), and the figure ends as it was.

Run: python -I tools/blender_run.py tests/blender/check_arkit_bake_g9.py -- --run work/daz-runs/<export run>
Writes arkit-bake-<version>.json and arkit-bake-<version>/<label>.f32 into the run folder.
"""

import array
import copy as copy_module
import importlib
import json
import math
import os
import random
import sys
import tempfile

import addon_utils
import bpy
from mathutils import Euler, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices  # noqa: E402
from check_sliders_g9 import SKIP_PREFIXES, Figure  # noqa: E402
from dbb_format import arkit  # noqa: E402

SEED = 20261209
TOL_CM = 1e-3
TOL_SAME = 1e-6
SUMS, KEYS_WITH_USER_STATE = 8, 8
CHANNELS = ("location", "rotation_euler", "rotation_quaternion", "rotation_axis_angle", "scale")


def flat(vert_lists):
    out = array.array("f")
    for verts in vert_lists:
        for p in verts:
            out.extend(p)
    return out


def worst(a, b):
    return max(abs(x - y) for x, y in zip(a, b)) if len(a) == len(b) else math.inf


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"arkit-bake-{version}")
    os.makedirs(out_dir, exist_ok=True)
    checks, info, entries = {}, {"blender": bpy.app.version_string}, []
    fig = Figure(run, "pkg-sliders")
    bake = importlib.import_module(_ext.MODULE + ".arkit_bake")
    arm = fig.arm
    lay = fig.importer.arkit_layer(arm)
    names, targets = lay["names"], lay["targets"]
    checks["all_52_names"] = sorted(names) == sorted(arkit.NAMES)
    members = bake.members(arm)
    info["members"] = [o.name for o in members]
    checks["members_are_the_figure"] = {o.name for o in members} == {o.name for _, o in fig.objects}
    rng = random.Random(SEED)

    def state():
        bpy.context.view_layer.update()
        ad = arm.animation_data
        return {"verts": flat(evaluated_vertices(o) for _, o in fig.objects),
                "channels": {pb.name: [tuple(getattr(pb, c)) for c in CHANNELS] for pb in arm.pose.bones},
                "props": {k: arm[k] for k in arm.keys() if isinstance(arm[k], (int, float, str))},
                "action": (ad.action.name if ad and ad.action else None,
                           ad.action_slot.identifier if ad and ad.action_slot else None),
                "constraints": [(pb.name, c.name, c.mute) for pb in arm.pose.bones for c in pb.constraints],
                "modifiers": [(o.name, m.name, m.show_viewport) for _, o in fig.objects for m in o.modifiers]}

    def unchanged(before, after):
        out = {k: before[k] == after[k] for k in before if k != "verts"}
        out["verts"] = worst(before["verts"], after["verts"]) == 0.0
        return out

    def at_rest(values):
        """The figure's vertices at Daz's rest pose (pose cleared, no action) with `values` as the names."""
        ad = arm.animation_data
        saved = (ad.action, ad.action_slot) if ad else None
        channels = {pb.name: [tuple(getattr(pb, c)) for c in CHANNELS] for pb in arm.pose.bones}
        saved_names = {n: arm[n] for n in names}
        if ad:
            ad.action = None
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        for n in names:
            arm[n] = float(values.get(n, 0.0))
        arm.update_tag()
        bpy.context.view_layer.update()
        verts = flat(evaluated_vertices(o) for _, o in fig.objects)
        if ad:
            ad.action = saved[0]
            if saved[0] is not None:
                ad.action_slot = saved[1]
        for pb in arm.pose.bones:
            for c, v in zip(CHANNELS, channels[pb.name]):
                setattr(pb, c, v)
        for n, v in saved_names.items():
            arm[n] = v
        arm.update_tag()
        bpy.context.view_layer.update()
        return verts

    def copy_verts(result, values):
        out = []
        for _, o in fig.objects:
            c = bpy.data.objects[result["objects"][o.name]]
            for kb in c.data.shape_keys.key_blocks[1:]:
                kb.value = float(values.get(kb.name, 0.0))
            c.data.update()
        bpy.context.view_layer.update()
        for _, o in fig.objects:
            out.append(evaluated_vertices(bpy.data.objects[result["objects"][o.name]]))
        return flat(out)

    # ---- the user's state: the figure ends as it was; the keys are measured at rest with the user's sliders
    fig.reset_pose()
    user = fig.pick(rng, 12, body=2)
    fig.set_sliders(user)
    posed = fig.pose_by_hand(rng, rng.sample(fig.slider_bones, min(8, len(fig.slider_bones))))
    arm["jawOpen"] = 0.5
    arm.keyframe_insert('["jawOpen"]', frame=11)
    arm["eyeBlinkLeft"] = 0.3
    arm.update_tag()
    before = state()
    r1 = bake.bake(bpy.context, arm)
    info["bake_user_state"] = {k: r1[k] for k in ("collection", "armature", "seconds")}
    same = unchanged(before, state())
    info["user_state_unchanged"] = same
    checks["figure_unchanged"] = all(same.values())
    checks["user_state_was_set"] = bool(posed) and bool(user) and arm.animation_data.action is not None
    errs = {}
    for label, values in [("Basis", {})] + [(n, {n: 1.0}) for n in rng.sample(names, KEYS_WITH_USER_STATE)]:
        errs[label] = worst(copy_verts(r1, values), at_rest(values))
    copy_verts(r1, {})
    info["user_state_keys_cm"] = errs
    checks["user_state_keys"] = max(errs.values()) <= TOL_CM

    # ---- at rest, every slider at 0: the keys Daz checks
    fig.reset_pose()
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    fig.set_sliders({})
    for n in names:
        arm[n] = 0.0
    arm.update_tag()
    r2 = bake.bake(bpy.context, arm)
    info["bake"] = {k: r2[k] for k in ("collection", "armature", "seconds")}
    blender_err = {}

    def write(label, verts):
        with open(os.path.join(out_dir, label + ".f32"), "wb") as f:
            verts.tofile(f)
        return os.path.join(os.path.basename(out_dir), label + ".f32")

    by_label = {}
    for label, values in [("bake-neutral", {})] + [(f"bake-{n}", {n: 1.0}) for n in names]:
        for n in names:
            arm[n] = float(values.get(n, 0.0))
        arm.update_tag()
        e, verts = fig.snapshot(out_dir, label, "bake")
        cverts = copy_verts(r2, values)
        blender_err[label] = worst(cverts, verts)
        e["vertex_file"] = write(label, cverts)
        e["sliders"] = arkit.own_values(e["sliders"], targets, values)
        e["arkit"] = values
        entries.append(e)
        by_label[label] = e
    for n in names:
        arm[n] = 0.0
    arm.update_tag()
    info["key_vs_figure_cm"] = max(blender_err.values())
    info["key_vs_figure_worst"] = max(blender_err, key=blender_err.get)
    checks["keys_equal_figure"] = max(blender_err.values()) <= TOL_CM and len(blender_err) == 53
    for label, daz, values in (("neg-eyeBlinkLeft-as-Right", "bake-eyeBlinkRight", {"eyeBlinkLeft": 1.0}),
                               ("neg-basis-as-jawOpen", "bake-jawOpen", {})):
        e = copy_module.deepcopy(by_label[daz])
        e.update(label=label, daz=daz, expect="fail", vertex_file=write(label, copy_verts(r2, values)))
        entries.append(e)
    copy_verts(r2, {})

    # ---- sums of keys: recorded only
    sums = []
    for k in range(SUMS):
        values = {n: round(rng.uniform(0.2, 1.0), 3) for n in rng.sample(names, rng.randint(4, 12))}
        clamped = [t["id"] for t in targets if t["clamped"] and not t["min"] <= sum(
            w * values.get(n, 0.0) for n, w in t["terms"]) <= t["max"]]
        sums.append({"names": values, "clamped": clamped, "cm": worst(copy_verts(r2, values), at_rest(values))})
    copy_verts(r2, {})
    info["sums"] = sums
    info["sums_max_cm"] = max(s["cm"] for s in sums)

    # ---- FBX: Blender's own export and import
    with tempfile.TemporaryDirectory() as tmp:
        fbx = os.path.join(tmp, "arkit.fbx")
        keep = {r2["armature"]} | set(r2["objects"].values())
        for o in bpy.context.view_layer.objects:
            o.select_set(o.name in keep)
        bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, add_leaf_bones=False)
        info["fbx_bytes"] = os.path.getsize(fbx)
        known = set(bpy.data.objects)
        bpy.ops.wm.fbx_import(filepath=fbx)
        imported = [o for o in bpy.data.objects if o not in known and o.type == "MESH"]
        got = {o.name: [k.name for k in o.data.shape_keys.key_blocks][1:] if o.data.shape_keys else []
               for o in imported}
        for o in [o for o in bpy.data.objects if o not in known]:
            bpy.data.objects.remove(o)
    info["fbx_names_per_mesh"] = {k: len(v) for k, v in got.items()}
    union = {n for v in got.values() for n in v}
    info["fbx_missing"] = sorted(set(names) - union)
    checks["fbx_keeps_all_names"] = len(imported) == len(fig.objects) and union == set(names)

    # ---- Rigify posed at random: the bake is the one at rest
    addon_utils.enable("rigify", default_set=True)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    rig = bpy.data.objects[rigify_rig.add_rigify(bpy.context, arm)["rig"]]
    for pb in rig.pose.bones:
        if not pb.name.startswith(SKIP_PREFIXES):
            pb.matrix_basis = pb.matrix_basis @ Euler([math.radians(rng.uniform(-20, 20)) for _ in range(3)]) \
                .to_matrix().to_4x4()
    bpy.context.view_layer.update()
    before = state()
    r3 = bake.bake(bpy.context, arm)
    same = unchanged(before, state())
    info["rigify_unchanged"] = same
    checks["rigify_figure_unchanged"] = all(same.values())
    diffs = {}
    for label, values in [("Basis", {})] + [(n, {n: 1.0}) for n in rng.sample(names, 10)]:
        diffs[label] = worst(copy_verts(r3, values), copy_verts(r2, values))
    info["rigify_vs_rest_cm"] = diffs
    checks["rigify_bake_is_the_rest_bake"] = max(diffs.values()) <= TOL_SAME

    path = os.path.join(run, f"arkit-bake-{version}.json")
    with open(path, "w", encoding="ascii") as f:
        json.dump({"kind": "bake", "arkit": True, "run": run, "blender": bpy.app.version_string,
                   "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                   "offsets": fig.offsets, "driven": fig.driven,
                   "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                   "combos": entries, "info": info, "checks": checks}, f)
    info["written"] = path
    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
