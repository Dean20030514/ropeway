"""Plan item 9.3a acceptance, Blender side: ARKit name combinations for tests/daz/sliders_g9.dsa.

Imports pkg-sliders of a tests/daz/sliders_g9.dsa export run (check_sliders_g9.Figure; every pose control group kept
adjustable, so all 52 ARKit names reach a Genesis 9 slider, format/SPEC.md "ARKit names"). Daz is given each
combination as the sliders' own values "Blender to Daz" sends (arkit.own_values: the user's value plus the names,
clamped as Daz clamps an own value) and the user's bone channels, and reproduces it:
  - sign: each name that turns a signed control (jaw and mouth sideways, jaw forward, the eyes' looks) at 1 alone, and
    the jaw's Recess side from its slider; Daz also records what Genesis 9's own formulas make of it (the hidden left
    and right jaw and mouth morphs, the eye bones, the hidden lid controls that read them), for the direction check;
  - native: random names and values (all 52 in one; jawLeft with jawRight and mouthLeft with mouthRight in one; sums
    that clamp in one), half of them with Daz sliders set by the user, half with bones posed by hand; and the left
    names of one side only;
  - zero (regression): every name at 0 with sliders and poses as in plan item 9.1; the same combinations evaluated by
    the figure imported without the layer (the importer before plan item 9.3) give the same vertices and bones;
  - Rigify, after "Add Rigify Control Rig": random control poses and IK/FK switches with random names, half of them
    with sliders set, half with face bones posed by hand.
Negative controls, compared with the record of the combination they vary: the names left out (the user's slider
values alone), and the one-sided combination mirrored left to right.
Plan item 9.2's harness for the send-back: native name combinations exported with "Blender to Daz" (pose only) into
packages of their own, half with sliders set, half with the figure's own bones posed; negative control: a package
exported without the layer (the user's slider values alone).
Also records import times and .blend sizes with and without the layer, and the playback frame rate of a one-minute
capture of all 52 names at 60 fps.

Run: python -I tools/blender_run.py tests/blender/check_arkit_g9.py -- --run work/daz-runs/<export run>
Writes arkit-combos-<Blender version>.json, arkit-<Blender version>/<label>.f32, arkit-roundtrip-<Blender version>.json
and the packages arkit-roundtrip-<Blender version>/<label>/ into the run folder; then tests/daz/sliders_g9.dsa (mode
"check" with the arkit-combos files, mode "roundtrip" with the arkit-roundtrip files) and tests/daz/check_arkit_g9.py
compare with Daz.
"""

import json
import math
import os
import random
import re
import sys
import tempfile
import time

import addon_utils
import bpy
from bpy_extras import anim_utils
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from check_sliders_g9 import SKIP_PREFIXES, Figure, blend_size  # noqa: E402
from dbb_format import arkit  # noqa: E402

NATIVE, RIGIFY, ZERO, ROUNDTRIP = 24, 24, 6, 12
SEED = 20261208
TOL_SAME = 1e-6  # with every name at 0: the figure with the layer against the one without (cm)
TOL_OWN = 1e-6  # the hidden own-value properties against arkit.own_values (drivers evaluate in single precision)
CAPTURE_FPS, CAPTURE_SECONDS, PLAYBACK_FRAMES = 60, 60, 600
EYES = {"Left": "l_eye", "Right": "r_eye"}
SIGNED = re.compile(r"jaw(Left|Right|Forward)|mouth(Left|Right)|eyeLook(Up|Down|In|Out)(Left|Right)")
OPPOSITE = {"Up": "Down", "Down": "Up", "In": "Out", "Out": "In", "Left": "Right", "Right": "Left"}


def mirrored(name):
    """The ARKit name of the other side (eyeBlinkLeft -> eyeBlinkRight); names without a side stay."""
    m = re.fullmatch(r"(.*)(Left|Right)", name)
    return m.group(1) + OPPOSITE[m.group(2)] if m else name


def evidence(name, figure):
    """What Genesis 9's own formulas show in Daz with `name` at 1 alone, as changes from the neutral record: [{"ids":
    alternative ids, "want": "+" (goes up), "-" (goes down), "0" (stays) or "off" (does not go up)}]
    (docs/调研-2026-12.md 9.3: the jaw and mouth controls drive hidden per-side morphs; the eye controls turn the eye
    bones, X up, Y inwards on the left eye and outwards on the right one, and hidden lid controls read them)."""
    def morph(word, want):
        return {"ids": [f"facs_bs_{word}:Value"], "want": want}

    def rotation(bone, axis, want):
        return {"ids": [f"{bone}:{axis}Rotate"], "want": want}

    def lid(word, want):
        return {"ids": [f"{figure}:facs_ctrl_{word}", f"facs_ctrl_{word}:Value"], "want": want}

    m = re.fullmatch(r"(jaw|mouth)(Left|Right|Forward|Recess)", name)
    if m:
        word = m.group(1).capitalize()
        other = {"Forward": "Recess", "Recess": "Forward"}.get(m.group(2)) or OPPOSITE[m.group(2)]
        return [morph(word + m.group(2), "+"), morph(word + other, "off")]
    m = re.fullmatch(r"eyeLook(Up|Down|In|Out)(Left|Right)", name)
    if m is None:
        raise ValueError(f"not a signed name: {name}")
    direction, side = m.groups()
    eye, other_eye = EYES[side], EYES[OPPOSITE[side]]
    if direction in ("Up", "Down"):
        turn = rotation(eye, "X", "+" if direction == "Up" else "-")
    else:
        turn = rotation(eye, "Y", "+" if (side == "Left") == (direction == "In") else "-")
    return [turn, rotation(other_eye, "X", "0"), rotation(other_eye, "Y", "0"),
            lid(f"EyeLook{direction}{side}", "+"), lid(f"EyeLook{OPPOSITE[direction]}{side}", "off")]


def against(name):
    """Sign records the evidence of `name` must fail on: the opposite direction and, for the eyes, the other eye."""
    if name in ("jawForward", "jawRecess"):
        return ["sign-jawRecess" if name == "jawForward" else "sign-jawForward"]
    m = re.fullmatch(r"(eyeLook)(Up|Down|In|Out)(Left|Right)", name)
    if m:
        return [f"sign-eyeLook{OPPOSITE[m.group(2)]}{m.group(3)}", f"sign-{mirrored(name)}"]
    return [f"sign-{mirrored(name)}"]


def figure_without_layer(run):
    """pkg-sliders imported as before plan item 9.3 (importer.add_arkit left out)."""
    install, patched = _ext.install, {}

    def install_without():
        imp = install()
        patched["module"], patched["add_arkit"] = imp, imp.add_arkit
        setattr(imp, "add_arkit", lambda rig, rec, recs, report: 0)
        return imp

    _ext.install = install_without
    try:
        return Figure(run, "pkg-sliders")
    finally:
        _ext.install = install
        if patched:
            setattr(patched["module"], "add_arkit", patched["add_arkit"])


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"arkit-{version}")
    rt_dir = os.path.join(run, f"arkit-roundtrip-{version}")
    content = os.path.join(rt_dir, "content")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(content, exist_ok=True)
    checks, info, entries, rt_entries = {}, {"blender": bpy.app.version_string}, [], []

    def zero_state(fig, k):
        """Zero combination k: sliders and (odd k) bones posed by hand, from a generator of its own."""
        rng = random.Random(SEED * 10 + k)
        fig.reset_pose()
        values = fig.pick(rng, rng.randint(8, 16), body=2)
        fig.set_sliders(values)
        posed = fig.pose_by_hand(rng, rng.sample(fig.slider_bones, min(8, len(fig.slider_bones)))) if k % 2 else None
        return values, posed

    # ---- the importer before plan item 9.3, for the regression
    old = figure_without_layer(run)
    info["import_without_layer"] = {"seconds": round(old.seconds, 2), "arkit": old.report["sliders"],
                                    "props": "dbb_arkit" in old.arm}
    checks["without_layer_has_no_names"] = "dbb_arkit" not in old.arm and not any(n in old.arm for n in arkit.NAMES)
    info["blend_bytes"] = {"without layer": blend_size(os.path.join(run, f"arkit-old-{version}.blend"))}
    before = []
    with tempfile.TemporaryDirectory() as tmp:
        for k in range(ZERO):
            _, posed = zero_state(old, k)
            e, verts = old.snapshot(tmp, f"old-{k}", "zero", posed=posed)
            before.append((verts, e["bones"]))
    del old

    # ---- the figure with the layer
    fig = Figure(run, "pkg-sliders")
    rep, root = fig.report, fig.root["id"]
    lay = fig.importer.arkit_layer(fig.arm)
    names, targets = lay["names"], lay["targets"]
    missing = [w for w in rep["warnings"] if "ARKit names have no slider" in w]
    info["import"] = {"seconds": round(fig.seconds, 2), "sliders": rep["sliders"], "timings": rep["timings"],
                      "missing_warnings": missing, "targets": len(targets)}
    info["blend_bytes"]["with layer"] = blend_size(os.path.join(run, f"arkit-new-{version}.blend"))
    checks["all_52_names"] = rep["sliders"][root]["arkit"] == 52 and sorted(names) == sorted(arkit.NAMES) \
        and not missing and len(targets) == 46
    checks["names_are_properties"] = all(abs(fig.arm[n]) == 0.0 for n in arkit.NAMES) and all(
        arkit.own_property(t["id"]) in fig.arm for t in targets)
    slider_ids = {s["id"] for s in fig.sliders}
    checks["targets_are_sliders"] = all(t["id"] in slider_ids for t in targets)
    jaw_forward = next(t["id"] for t in targets if any(n == "jawForward" for n, _ in t["terms"]))
    own_errors = []

    def set_arkit(values):
        for n in names:
            fig.arm[n] = float(values.get(n, 0.0))
        fig.arm.update_tag()

    def clamped(user, values):
        out = []
        for t in targets:
            raw = user.get(t["id"], 0.0) + sum(w * values.get(n, 0.0) for n, w in t["terms"])
            if t["clamped"] and not t["min"] <= raw <= t["max"]:
                out.append(t["id"])
        return out

    def snap(label, mode, values, posed=None, daz=None, expect="pass", user_set=False, folder=out_dir, into=entries):
        e, verts = fig.snapshot(folder, label, mode, daz=daz, expect=expect, posed=posed)
        user = e["sliders"]
        e["sliders"] = arkit.own_values(user, targets, values)
        e["arkit"] = {n: v for n, v in values.items() if v}
        e["clamped"] = clamped(user, values)
        e["user_set"] = user_set
        if expect == "pass":
            own_errors.append(max(abs(float(fig.arm[arkit.own_property(t["id"])]) - e["sliders"][t["id"]])
                                  for t in targets))
        into.append(e)
        return e, verts

    # ---- regression: every name at 0
    worst = [0.0, 0.0]
    for k in range(ZERO):
        set_arkit({})
        values, posed = zero_state(fig, k)
        e, verts = snap(f"zero-{k:02d}" + ("-posed" if posed else ""), "zero", {}, posed, user_set=True)
        old_verts, old_bones = before[k]
        worst[0] = max(worst[0], max(abs(a - b) for a, b in zip(verts, old_verts)) if len(verts) == len(old_verts)
                       else math.inf)
        worst[1] = max([worst[1]] + [max(abs(a - b) for a, b in zip(p, old_bones[key])) if key in old_bones
                                     else math.inf for key, p in e["bones"].items()])
    info["zero_vs_without_layer_cm"] = {"vertices": worst[0], "bones": worst[1]}
    checks["zero_same_as_without_layer"] = max(worst) <= TOL_SAME

    # ---- sign: one signed name at 1 alone, and the jaw's Recess side from its slider
    rng = random.Random(SEED)
    signed = [n for n in names if SIGNED.fullmatch(n)]
    info["signed_names"] = signed
    checks["13_signed_names"] = len(signed) == 13
    sign_entries = []
    for name in ["neutral"] + signed + ["jawRecess"]:  # neutral: what the evidence is measured from
        fig.reset_pose()
        fig.set_sliders({jaw_forward: -1.0} if name == "jawRecess" else {})
        values = {name: 1.0} if name in signed else {}
        set_arkit(values)
        e, _ = snap(f"sign-{name}", "sign", values, user_set=name == "jawRecess")
        if name != "neutral":
            e["evidence"] = evidence(name, fig.root["name"])
            e["against"] = against(name)
        sign_entries.append(e)
    record = sorted({i for e in sign_entries for ev in e.get("evidence", []) for i in ev["ids"]})
    for e in sign_entries:  # every sign record holds every id, so that evidence can be read on the others
        e["record"] = record

    # ---- native combinations
    posed_count = user_count = 0
    for k in range(NATIVE):
        fig.reset_pose()
        user = fig.pick(rng, rng.randint(8, 16), body=2) if k % 2 == 0 else {}
        if k == 0:
            values = {n: rng.uniform(0.0, 1.0) for n in names}
        else:
            values = {n: rng.uniform(0.2, 1.0) for n in rng.sample(names, rng.randint(6, 20))}
        if k == 1:
            values.update({n: rng.uniform(0.3, 1.0) for n in ("jawLeft", "jawRight", "mouthLeft", "mouthRight")})
        if k == 2:  # sums that clamp, both ways
            for t in rng.sample([t for t in targets if t["clamped"]], 6):
                n, w = t["terms"][0]
                values[n] = rng.uniform(0.6, 1.0)
                user[t["id"]] = w * rng.uniform(0.6, 0.9) * (t["max"] if w > 0 else -t["min"])
        fig.set_sliders(user)
        set_arkit(values)
        posed = None
        if (k // 2) % 2 == 0:
            posed = fig.pose_by_hand(rng, rng.sample(fig.slider_bones, min(8, len(fig.slider_bones))))
            posed_count += 1
        user_count += bool(user)
        label = f"native-{k:02d}" + ("-posed" if posed else "")
        snap(label, "native", values, posed, user_set=bool(user))
        if k == 0:  # negative control: the names left out (the user's sliders and pose alone)
            set_arkit({})
            snap(label + "-without-names", "native", {}, posed, daz=label, expect="fail", user_set=bool(user))
    # one side only (the mirror's subject), at rest
    fig.reset_pose()
    fig.set_sliders({})
    left = {n: rng.uniform(0.6, 1.0) for n in names if n.endswith("Left")}
    set_arkit(left)
    snap("native-left", "native", left)
    # negative controls: the left names mirrored to the right; the names left out of combination 0
    mirror = {mirrored(n): v for n, v in left.items()}
    set_arkit(mirror)
    snap("native-left-mirrored", "native", mirror, daz="native-left", expect="fail")
    info["native"] = {"combinations": NATIVE, "posed_by_hand": posed_count, "sliders_set": user_count}

    # ---- a one-minute capture of all 52 names at 60 fps: playback frame rate
    fig.reset_pose()
    fig.set_sliders({})
    set_arkit({})
    frames = CAPTURE_FPS * CAPTURE_SECONDS
    scene = bpy.context.scene
    scene.render.fps, scene.frame_start, scene.frame_end = CAPTURE_FPS, 1, frames
    t = time.perf_counter()
    for n in names:
        fig.arm.keyframe_insert(fig.importer.prop_path(n), frame=1)
    ad = fig.arm.animation_data
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    waves = {n: (rng.uniform(20, 120), rng.uniform(0, 2 * math.pi)) for n in names}

    def captured(n, f):
        period, phase = waves[n]
        return 0.5 + 0.5 * math.sin(2 * math.pi * f / period + phase)

    for n in names:
        fc = bag.fcurves.find(fig.importer.prop_path(n))
        fc.keyframe_points.add(frames - 1)
        co = []
        for f in range(1, frames + 1):
            co += [float(f), captured(n, f)]
        fc.keyframe_points.foreach_set("co", co)
        fc.update()
    keyed = time.perf_counter() - t
    t = time.perf_counter()
    for f in range(1, PLAYBACK_FRAMES + 1):
        scene.frame_set(f)
    playback = PLAYBACK_FRAMES / (time.perf_counter() - t)
    played = 0.0  # the names and the sliders they reach follow the capture during playback
    for f in (PLAYBACK_FRAMES // 2, frames):
        scene.frame_set(f)
        bpy.context.view_layer.update()
        vals = {n: captured(n, f) for n in names}
        played = max([played] + [abs(float(fig.arm[n]) - vals[n]) for n in names]
                     + [abs(float(fig.arm[arkit.own_property(tg["id"])]) - arkit.own_value(0.0, tg, vals))
                        for tg in targets])
    info["capture"] = {"names": len(names), "frames": frames, "keyframes": len(names) * frames,
                       "keying_seconds": round(keyed, 2), "playback_fps": round(playback, 2),
                       "playback_error": played}
    checks["capture_plays_back"] = played <= 1e-6
    fig.reset_pose()
    set_arkit({})
    scene.frame_set(1)

    # ---- send-back: each combination exported with "Blender to Daz" into a package of its own
    own_bones = [n for n in fig.slider_bones if fig.bones[n][0].startswith(root + "/")]
    exporter = fig.exporter

    def export_and_snapshot(label, values, posed=None, expect="pass", user_set=False):
        r = exporter.export_to_daz(bpy.context, fig.mesh, content, os.path.join(rt_dir, label), pose_name=label)
        e, _ = snap(label, "native", values, posed, expect=expect, user_set=user_set, folder=rt_dir, into=rt_entries)
        e["manifest"] = os.path.join(r["package"], "manifest.json").replace("\\", "/")
        e["export"] = {"sliders": r.get("sliders"), "warnings": r["warnings"][:10]}
        return e

    rt_posed = rt_user = 0
    last = {}
    for k in range(ROUNDTRIP):
        fig.reset_pose()
        user = fig.pick(rng, rng.randint(8, 16), body=2) if k % 2 == 0 else {}
        values = {n: rng.uniform(0.2, 1.0) for n in rng.sample(names, rng.randint(6, 20))}
        if k == 0:
            values.update({n: rng.uniform(0.3, 1.0) for n in ("jawLeft", "jawRight", "eyeLookInLeft",
                                                               "eyeLookOutLeft")})
        fig.set_sliders(user)
        set_arkit(values)
        posed = None
        if (k // 2) % 2 == 0:
            posed = fig.pose_by_hand(rng, rng.sample(own_bones, min(8, len(own_bones))))
            rt_posed += 1
        rt_user += bool(user)
        export_and_snapshot(f"roundtrip-{k:02d}" + ("-posed" if posed else ""), values, posed, user_set=bool(user))
        last = {"values": values, "posed": posed, "user_set": bool(user)}
    # negative control (the last combination as it stands): the package written without the layer carries the
    # user's slider values alone
    saved = fig.arm["dbb_arkit"].to_dict()
    del fig.arm["dbb_arkit"]
    try:
        export_and_snapshot("roundtrip-without-layer", last["values"], last["posed"], expect="fail",
                                  user_set=last["user_set"])
    finally:
        fig.arm["dbb_arkit"] = saved
    info["roundtrip"] = {"combinations": ROUNDTRIP, "posed_by_hand": rt_posed, "sliders_set": rt_user}
    n_sliders = len(fig.sliders)
    checks["roundtrip_every_slider_in_every_preset"] = all(
        e["export"]["sliders"] == n_sliders and not e["export"]["warnings"] for e in rt_entries)
    checks["roundtrip_12_half_posed_half_sliders"] = sum(e["expect"] == "pass" for e in rt_entries) >= 12 \
        and rt_posed >= 6 and rt_user >= 6

    # ---- Rigify
    fig.reset_pose()
    fig.set_sliders({})
    set_arkit({})
    addon_utils.enable("rigify", default_set=True)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    result = rigify_rig.add_rigify(bpy.context, fig.arm)
    info["rigify"] = {k: v for k, v in result.items() if k != "ik_stretch_off"}
    rig = bpy.data.objects[result["rig"]]
    _, follow = rigify_rig.plan()
    controls = [pb for pb in rig.pose.bones if not pb.name.startswith(SKIP_PREFIXES)]
    switches = [pb for pb in rig.pose.bones if "IK_FK" in pb]
    rest = {pb.name: pb.matrix_basis.copy() for pb in controls}
    face = [n for n in fig.slider_bones if n not in follow]
    rig_posed = rig_user = 0
    for k in range(RIGIFY):
        fig.reset_pose()
        amp = (10, 20, 30)[k % 3]
        for pb in controls:
            rot = Euler([math.radians(rng.uniform(-amp, amp)) for _ in range(3)]).to_quaternion()
            loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
            pb.matrix_basis = rest[pb.name] @ Matrix.LocRotScale(loc, rot, None)
        for pb in switches:
            pb["IK_FK"] = float(rng.random() < 0.5)
        user = fig.pick(rng, rng.randint(8, 16), body=3) if k % 2 == 0 else {}
        values = {n: rng.uniform(0.2, 1.0) for n in rng.sample(names, rng.randint(6, 20))}
        fig.set_sliders(user)
        set_arkit(values)
        posed = None
        if (k // 2) % 2 == 0 and face:
            posed = fig.pose_by_hand(rng, rng.sample(face, min(8, len(face))))
            rig_posed += 1
        rig_user += bool(user)
        snap(f"rigify-{k:02d}-amp{amp}" + ("-posed" if posed else ""), "rigify", values, posed, user_set=bool(user))
    info["rigify_combinations"] = {"combinations": RIGIFY, "posed_by_hand": rig_posed, "sliders_set": rig_user}

    passing = [e for e in entries if e["expect"] == "pass"]
    checks["native_20_half_posed_half_sliders"] = sum(e["mode"] == "native" for e in passing) >= 20 \
        and posed_count >= 10 and user_count >= 10
    checks["rigify_20_half_posed_half_sliders"] = sum(e["mode"] == "rigify" for e in passing) >= 20 \
        and rig_posed >= 10 and rig_user >= 10
    checks["jaw_and_mouth_both_sides"] = any({"jawLeft", "jawRight", "mouthLeft", "mouthRight"} <= set(e["arkit"])
                                             for e in passing)
    checks["sums_clamp"] = sum(len(e["clamped"]) for e in passing) >= 4
    info["own_value_error"] = max(own_errors)
    checks["own_values_as_daz_sums"] = max(own_errors) <= TOL_OWN

    for kind, items, name in (("arkit", entries, f"arkit-combos-{version}.json"),
                              ("roundtrip", rt_entries, f"arkit-roundtrip-{version}.json")):
        path = os.path.join(run, name)
        with open(path, "w", encoding="ascii") as f:
            json.dump({"kind": kind, "arkit": True, "run": run, "blender": bpy.app.version_string,
                       "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                       "offsets": fig.offsets, "driven": fig.driven,
                       "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                       "combos": items, "info": info, "checks": checks}, f)
        info.setdefault("written", []).append(path)
    result = {"ok": all(checks.values()), "checks": checks, "info": info, "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


if __name__ == "__main__":
    main()
