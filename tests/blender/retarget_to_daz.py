# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 27 acceptance 2, Blender side: motion retargeted onto Genesis 9 and Genesis 8 Female goes back to Daz.

Imports pkg-g9 and then pkg-g8 of a tests/daz/export_retarget.dsa run (check_sliders_g9.Figure: Blender's limits off,
as tests/daz/anim_to_daz_g9.dsa turns Daz's off) and, on each figure, at 30 fps:
  - mixamo: the synthetic Mixamo-named motion (synth.mixamo_skeleton, random_motion: walking, fingers) written as BVH,
    loaded with Load Motion's loader (Blender's BVH importer) and applied (motion.apply_motion, root motion kept);
  - own (Genesis 9): random keys on every posable channel of Genesis 9's own bones and on the hip's location (not on
    a fitted figure's own bones, Genesis 9 Mouth's tongue: the exporter does not send those, history.md 9.2), through
    Blender's BVH exporter; the figure cleared, the BVH applied back: every Daz bone point within 0.001 cm of the original at every
    frame (negative control: against the next frame);
  - from-g9 (Genesis 8 Female): that BVH applied onto Genesis 8 Female;
  - rigify (Genesis 9): the mixamo motion after "Add Rigify Control Rig": the keys moved onto the controls by plan item
    10.4's transfer, its FK measure within 0.001 cm.
Without Rigify, every mapped figure bone turns in the world as the retarget's formula asks, within 0.01 degrees at every
frame, as Blender evaluates the keys: Daz's formulas (Ropeway's drivers) included, such as Genesis 8's metatarsals,
which follow the toes they carry.
Each is exported with Export to Daz (animation on) and every frame recorded as plan item 10.2 records it
(Figure.snapshot: vertices, bone points, morph and driven values). Also the time to retarget 30 s of the motion at
30 fps onto Genesis 9.

Run: cargo xtask blender-run --version all tests/blender/retarget_to_daz.py -- --run work/daz-runs/<export run>
Writes retarget-<g9|g8>-<Blender version>.json and retarget-<Blender version>/ (motions, packages, content directory,
.f32 files) into the run folder; then tests/daz/anim_to_daz_g9.dsa (job.figure) loads them in Daz and
`accept daz-check retarget-to-daz` compares.
"""

import importlib
import json
import math
import os
import random
import shutil
import sys

import addon_utils
import bpy
import mathutils

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import posed_bone_points  # noqa: E402
from check_sliders_g9 import Figure  # noqa: E402
from dbb_format import retarget as RT  # noqa: E402

SEED = 20261217
FPS = 30
OWN_KEYS = (1, 6, 11, 16)
TOL_DEG = 0.01
TOL_CM = 1e-3
NEGATIVE_CM = 10 * TOL_CM
MIN_FRAMES = 12
G38_TWISTS = ["lForearmTwist", "lShldrTwist", "lThighTwist", "rForearmTwist", "rShldrTwist", "rThighTwist"]


def points(fig):
    """Daz bone key -> posed rest centre and end (Daz cm), as Figure.snapshot records them."""
    bpy.context.view_layer.update()
    out = {}
    for name, (key, b) in fig.bones.items():
        head, _, end = posed_bone_points(fig.arm, name, b["end"])
        out[key] = list(head) + list(end)
    return out


def worst(a, b):
    w, where = 0.0, None
    for k, pa in a.items():
        e = max(abs(x - y) for x, y in zip(pa, b[k]))
        if e > w:
            w, where = e, k
    return w, where


def vec_deg(a, b):
    return math.degrees(math.atan2(a.cross(b).length, a.dot(b)))


def as_asked(mo, source, arm, mapping, r):
    """Worst angle (degrees, and where) over the keyed frames between each mapped figure bone's world rotation as
    Blender evaluates the keys (Daz's formulas, Ropeway's drivers, included; limits are off) and the one the retarget's
    formula asks for (motion.Setup.world). A Bend bone whose twist went to its Twist bone: its limb's direction, and
    the Twist's whole turn."""
    setup = mo.Setup(source, arm, mapping)
    bones = arm.data.bones
    twist_of = {bend: tw for bend, tw in RT.twist_pairs(setup.tkind, mapping) if tw in r["twist_bones"]}
    y = mathutils.Vector((0.0, 1.0, 0.0))
    scene = bpy.context.scene
    worst = (0.0, None)
    f_rot = mo._rot(arm.matrix_world)
    for f in range(r["first"], r["last"] + 1):
        scene.frame_set(f)
        m_rot = mo._rot(source.matrix_world)
        for s, t in mapping.items():
            want = setup.world(s, m_rot @ mo._rot(source.pose.bones[s].matrix))
            got = (f_rot @ mo._rot(arm.pose.bones[t].matrix)).normalized()
            if t in twist_of:
                tw = twist_of[t]
                tw_rest = (bones[t].matrix_local.inverted() @ bones[tw].matrix_local).to_quaternion().normalized()
                got_tw = (f_rot @ mo._rot(arm.pose.bones[tw].matrix)).normalized()
                e = max(vec_deg(want @ y, got @ y), mo.angle_deg((want @ tw_rest).rotation_difference(got_tw)))
            else:
                e = mo.angle_deg(want.rotation_difference(got))
            if e > worst[0]:
                worst = (e, f"{t}@{f}")
    return worst


def remove_motion(motion):
    data = motion.data
    bpy.data.objects.remove(motion)
    if data.users == 0:
        bpy.data.armatures.remove(data)


def write_bvh(path, skeleton, motion):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(synth.bvh_text(skeleton, motion))


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"retarget-{version}")
    shutil.rmtree(out_dir, ignore_errors=True)
    content = os.path.join(out_dir, "content")
    mailbox = os.path.join(out_dir, "mailbox")
    os.makedirs(content)
    os.makedirs(mailbox)
    os.environ["ROPEWAY_MAILBOX"] = mailbox  # link.mailbox_root()
    all_checks, all_info = {}, {"blender": bpy.app.version_string, "written": []}
    rng = random.Random(SEED)
    skeleton = synth.mixamo_skeleton("mixamorig:")
    motion = synth.random_motion(skeleton, rng)
    mixamo_bvh = os.path.join(out_dir, "mixamo.bvh")
    write_bvh(mixamo_bvh, skeleton, motion)
    own_bvh = os.path.join(out_dir, "g9-own.bvh")

    for key in ("g9", "g8"):
        fig = Figure(run, f"pkg-{key}")
        exporter, importer, arm = fig.exporter, fig.importer, fig.arm
        mo = importlib.import_module(_ext.MODULE + ".motion")
        prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
        prefs.content_dir = content
        scene = bpy.context.scene
        scene.render.fps, scene.render.fps_base = FPS, 1.0
        checks: dict = {}
        info: dict = {"import_seconds": round(fig.seconds, 2)}
        entries, scenarios = [], []
        kind = "genesis9" if key == "g9" else "genesis38"

        def clean():
            fig.reset_pose()  # drops the action
            arm.rotation_mode = "XYZ"
            arm.location, arm.rotation_euler, arm.scale = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0)
            scene.frame_start = 1
            bpy.context.view_layer.update()

        def retarget(label, path, **kw):
            """Loads `path` with Load Motion's loader and applies it onto the figure."""
            scene.frame_start = 1
            source, warnings = mo.load_motion(bpy.context, path)
            m = mo.match_bones(source, arm)
            r = mo.apply_motion(bpy.context, source, arm, **kw)
            info[label] = {"load_warnings": warnings, "source": m["source"], "matched": len(m["map"]),
                           "missing": m["missing"], "unknown": m["unknown"][:20], "unknown_count": len(m["unknown"]),
                           "driven": m.get("driven", [])[:20],
                           "report": {k: r.get(k) for k in ("facing_turn_deg", "facing_off_quarter_deg", "scale",
                                                            "hip_heights_cm", "reference_deg", "twist_bones", "bones",
                                                            "keys", "frames", "first", "last", "seconds",
                                                            "settled", "warnings")}}
            if r.get("rigify"):
                info[label]["rigify"] = {k: v for k, v in r["rigify"].items() if k != "keys"}
            elif r["frames"] <= 60:  # the Rigify rig's constraints pose the Daz bones: 10.4's FK measure instead
                deg, where = as_asked(mo, source, arm, mo.mapping_of(source, arm), r)
                info[label]["as_asked_deg"], info[label]["as_asked_where"] = deg, where
                checks[f"{label}_as_asked"] = deg <= TOL_DEG
            remove_motion(source)
            return m, r

        def unsettled(label, path):
            """The negative control of the settling: without it Daz's formulas turn the bones off the motion."""
            clean()
            retarget(label, path, settle=False)
            checks.pop(f"{label}_as_asked", None)
            checks[f"{label}_negative"] = info[label].get("as_asked_deg", 0.0) > TOL_DEG

        def export(label, first, last, current):
            scene.frame_start, scene.frame_end = first, last
            scene.frame_set(current)
            r = exporter.export_to_daz(bpy.context, fig.mesh, content, os.path.join(out_dir, label), pose_name=label,
                                       animation=True)
            manifest = os.path.join(r["package"], "manifest.json")
            with open(manifest, encoding="utf-8") as f:
                timeline = json.load(f).get("timeline")
            sc = {"label": label, "expect": "pass", "manifest": manifest.replace("\\", "/"), "fps": FPS,
                  "first": first, "last": last, "current": current, "timeline": timeline,
                  "report": r.get("animation"), "sliders": r.get("sliders"), "warnings": r["warnings"][:10],
                  "frames": []}
            for f in range(first, last + 1):
                scene.frame_set(f)
                name = f"{label}-f{f:03d}"
                e, _ = fig.snapshot(out_dir, name, label)
                e["sliders"] = {}
                e["frame"] = f
                entries.append(e)
                sc["frames"].append(name)
            sc["ids"] = sorted(entries[-1]["values"])
            sc["own_ids"] = []
            scene.frame_set(current)
            scenarios.append(sc)
            checks[f"{label}_timeline"] = timeline == {"fps": float(FPS), "start_frame": first,
                                                       "frame_count": last - first + 1, "current_frame": current}
            checks[f"{label}_no_warning"] = not r["warnings"]
            checks[f"{label}_frames"] = last - first + 1 >= MIN_FRAMES
            return sc

        # ---- mixamo: the synthetic Mixamo-named walk
        clean()
        m, r = retarget(f"{key}-mixamo", mixamo_bvh)
        twists = G38_TWISTS if kind == "genesis38" else []
        checks[f"{key}_mixamo_matched"] = (m["source"], len(m["map"]), m["missing"], m["unknown"]) == \
            ("mixamo", 52, [], [])
        checks[f"{key}_mixamo_applied"] = r["frames"] == len(motion) and not r["warnings"] and \
            r["facing_turn_deg"] == 0.0 and r["bones"] == 52 + len(twists) and \
            sorted(r["twist_bones"]) == twists
        export(f"{key}-mixamo", r["first"], r["last"], r["first"] + 3)

        if key == "g9":
            # ---- own: Genesis 9's own animation through Blender's BVH exporter and back
            clean()
            free = 0
            main = fig.objects[0][0]  # a fitted figure's own bones (Mouth's tongue) are not sent (history.md 9.2)
            for name, (bkey, b) in fig.bones.items():
                if not bkey.startswith(main + "/"):
                    continue
                pb = arm.pose.bones[name]
                cmap = importer.channel_map(b)
                for a in "xyz":
                    if f"{bkey}/rotation/{a}" in fig.driven_keys:
                        continue
                    idx, sign = cmap[a]
                    for f in OWN_KEYS:
                        pb.rotation_euler[idx] = sign * math.radians(rng.uniform(-20.0, 20.0))
                        pb.keyframe_insert("rotation_euler", index=idx, frame=f)
                    free += 1
            _, hip_b = fig.bones["hip"]
            hip = arm.pose.bones["hip"]
            tmap = importer.translation_map(hip_b)
            for f in OWN_KEYS:
                tr = [rng.uniform(-8.0, 8.0), rng.uniform(-6.0, 2.0), rng.uniform(-8.0, 8.0)]  # Daz cm
                hip.location = [sum(tmap[i][k] * tr[k] for k in range(3)) for i in range(3)]
                hip.keyframe_insert("location", frame=f)
            first, last = OWN_KEYS[0], OWN_KEYS[-1]
            truth = {}
            for f in range(first, last + 1):
                scene.frame_set(f)
                truth[f] = points(fig)
            for o in bpy.context.view_layer.objects:
                o.select_set(o == arm)
            bpy.context.view_layer.objects.active = arm
            bpy.ops.export_anim.bvh(filepath=own_bvh, frame_start=first, frame_end=last)  # metres, Z up
            clean()
            m, r = retarget(f"{key}-own", own_bvh)
            back, nxt = (0.0, None), (math.inf, None)
            for f in range(first, last + 1):
                scene.frame_set(f)
                got = points(fig)
                w = worst(truth[f], got)
                back = max(back, w, key=lambda x: x[0])
                if f + 1 in truth:
                    n = worst(truth[f + 1], got)
                    nxt = min(nxt, n, key=lambda x: x[0])
            info[f"{key}-own"].update({"keyed_channels": free, "back_cm": back[0], "back_where": back[1],
                                       "negative_next_frame_min_cm": nxt[0]})
            need = set(fig.bones) - set(m.get("driven", []))  # every Daz bone a formula does not drive
            checks["g9_own_matched"] = m["source"] == "genesis9" and not m["missing"] and \
                need <= set(m["map"].values())
            checks["g9_own_back"] = r["frames"] == last - first + 1 and back[0] <= TOL_CM
            checks["g9_own_negative_next_frame"] = nxt[0] > NEGATIVE_CM
            export(f"{key}-own", r["first"], r["last"], r["first"] + 5)
            unsettled(f"{key}-own-unsettled", own_bvh)  # the eyes' constant turn

            # ---- time: 30 s at 30 fps
            clean()
            long_bvh = os.path.join(out_dir, "mixamo-30s.bvh")
            write_bvh(long_bvh, skeleton, synth.random_motion(skeleton, rng, frames=30 * FPS))
            r = retarget("g9-time", long_bvh)[1]
            info["time_30s_30fps"] = {"frames": r["frames"], "seconds": round(r["seconds"], 2)}
            checks["g9_time_frames"] = r["frames"] == 30 * FPS
            os.remove(long_bvh)

            # ---- rigify: the mixamo walk onto Ropeway's control rig
            clean()
            addon_utils.enable("rigify", default_set=True)
            rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
            added = rigify_rig.add_rigify(bpy.context, arm)
            if bpy.context.object and bpy.context.object.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            info["rigify_added"] = {k: v for k, v in added.items() if k != "ik_stretch_off"}
            m, r = retarget(f"{key}-rigify", mixamo_bvh)
            rr = r.get("rigify") or {}
            checks["g9_rigify_transfer"] = rr.get("frames") == len(motion) and rr.get("fk_error_cm", 1.0) <= TOL_CM
            export(f"{key}-rigify", r["first"], r["last"], r["first"] + 7)
        else:
            # ---- from-g9: Genesis 9's own BVH onto Genesis 8 Female
            clean()
            m, r = retarget(f"{key}-from-g9", own_bvh)
            checks["g8_from_g9_matched"] = m["source"] == "genesis9" and not m["missing"]
            checks["g8_from_g9_applied"] = r["frames"] == OWN_KEYS[-1] - OWN_KEYS[0] + 1 and not r["warnings"] and \
                sorted(r["twist_bones"]) == G38_TWISTS
            export(f"{key}-from-g9", r["first"], r["last"], r["first"] + 5)
            unsettled(f"{key}-mixamo-unsettled", mixamo_bvh)  # the metatarsals following the toes

        frames_of = {sc["label"]: [e for e in entries if e["mode"] == sc["label"]] for sc in scenarios}

        def moved(a, b):
            return max(max(abs(x - y) for x, y in zip(a["bones"][k], b["bones"][k])) for k in a["bones"])

        mix = frames_of[f"{key}-mixamo"]
        info["mixamo_min_step_cm"] = min(moved(a, b) for a, b in zip(mix, mix[1:]))
        checks[f"{key}_mixamo_moves_every_frame"] = info["mixamo_min_step_cm"] > NEGATIVE_CM
        path = os.path.join(run, f"retarget-{key}-{version}.json")
        with open(path, "w", encoding="ascii") as f:
            json.dump({"kind": "roundtrip", "run": run, "blender": bpy.app.version_string, "figure": key,
                       "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                       "offsets": fig.offsets, "driven": fig.driven,
                       "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                       "scenarios": scenarios, "combos": entries, "info": info, "checks": checks}, f)
        all_info["written"].append(path)
        all_info[key] = info
        all_checks.update(checks)
    _ext.finish(args, all_checks, all_info)


main()
