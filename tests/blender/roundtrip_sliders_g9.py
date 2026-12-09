# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.2 acceptance, Blender side: slider values and poses set in Blender go back to Daz.

Imports pkg-sliders of a tests/daz/sliders_g9.dsa export run (check_sliders_g9.Figure) and makes the combinations Daz
is asked to reproduce:
  - native: random slider values (an expression preset, a viseme, the tongue, body controls; negative values; one
    combination with every slider set), half of them with bones the sliders drive posed by hand;
  - Rigify, after "Add Rigify Control Rig": random control poses and IK/FK switches with body sliders in every
    combination, half of them with face bones posed by hand.
Bones posed by hand are the figure's own: a fitted figure's bones (Genesis 9 Mouth's tongue) are not in the pose
preset (format/SPEC.md "DSON assets written by Blender to Daz"); the sliders still move them. For each combination it
exports the pose with "Blender to Daz" (exporter.export_to_daz, pose only: the preset carries the sliders' own values)
into a package of its own and records what Blender evaluates (vertices, bone points, the sliders' own values, morph
and driven channel values). Negative controls, each with its own package and Daz record: a large joint-centre move
exported with the channels measured about the rest centres (the exporter before plan item 9.2), and a preset without
the slider values after a combination with other ones. Plan item 17.2: Daz also loads every preset as a double click
does (sliders_g9.dsa); a preset of the values Blender shows (the exporter before plan item 17.2: Genesis 9's eyes and
twist bones get their formulas twice) passes through Load from Blender's loader, which corrects it, and fails loaded
directly ("expect_direct").

Run: python -I tools/blender_run.py tests/blender/roundtrip_sliders_g9.py -- --run work/daz-runs/<export run>
Writes roundtrip-combos-<Blender version>.json, roundtrip-<Blender version>/<label>.f32 and the packages
roundtrip-<Blender version>/<label>/ (their content directory: roundtrip-<Blender version>/content) into the run
folder; then tests/daz/sliders_g9.dsa (mode "roundtrip") and tests/daz/check_sliders_g9.py compare with Daz.
"""

import json
import math
import os
import random
import sys
import time

import addon_utils
import bpy
from mathutils import Euler, Matrix, Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from check_sliders_g9 import SKIP_PREFIXES, Figure  # noqa: E402

NATIVE, RIGIFY = 24, 24
SEED = 20261207


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    out_dir = os.path.join(run, f"roundtrip-{version}")
    content = os.path.join(out_dir, "content")
    os.makedirs(content, exist_ok=True)
    checks, info, entries = {}, {"blender": bpy.app.version_string}, []
    rng = random.Random(SEED)

    fig = Figure(run, "pkg-sliders")
    exporter = fig.exporter
    root = fig.root["id"] + "/"
    own_bones = [n for n in fig.slider_bones if fig.bones[n][0].startswith(root)]
    info["slider_bones"] = {"all": len(fig.slider_bones), "figure's own": len(own_bones)}
    export_seconds = []

    def export_and_snapshot(label, mode, posed=None, expect="pass", expect_direct=None):
        t = time.monotonic()
        r = exporter.export_to_daz(bpy.context, fig.mesh, content, os.path.join(out_dir, label), pose_name=label)
        export_seconds.append(time.monotonic() - t)
        e, _ = fig.snapshot(out_dir, label, mode, expect=expect, posed=posed)
        e["expect_direct"] = expect_direct or expect
        e["manifest"] = os.path.join(r["package"], "manifest.json").replace("\\", "/")
        e["export"] = {"sliders": r.get("sliders"), "warnings": r["warnings"][:10]}
        entries.append(e)
        return r

    # ---- native combinations
    native_posed = 0
    for k in range(NATIVE):
        fig.reset_pose()
        if k == 0:
            values = {s["id"]: rng.uniform(*fig.ranges[s["id"]]) * 0.3 for s in fig.sliders if s["id"] in fig.ranges}
        else:
            values = fig.pick(rng, rng.randint(8, 16), body=2)
        fig.set_sliders(values)
        posed = None
        if k % 2 == 1:
            posed = fig.pose_by_hand(rng, rng.sample(own_bones, min(8, len(own_bones))))
            native_posed += 1
        export_and_snapshot(f"native-{k:02d}" + ("-posed" if posed else ""), "native", posed)

    # the expression slider that moves a joint centre of the figure's own bones most, at its maximum, with the bones
    # it moves most posed by hand; exported right and (negative control) about the rest centres
    fig.reset_pose()

    def moves(slider):
        fig.set_sliders({slider["id"]: fig.ranges[slider["id"]][1]})
        bpy.context.view_layer.update()
        got = exporter.moved_centres(bpy.context, fig.arm)
        return {n: math.dist(c, list(fig.arm.data.bones[n]["dbb_center"])) for n, c in got.items() if n in own_bones}

    best = (-1.0, None, {})
    for s in fig.sliders:
        if s["key"].endswith("/Expressions") and s["id"] in fig.ranges:
            m = moves(s)
            top = max(m.values(), default=0.0)
            if top > best[0]:
                best = (top, s, m)
    _, pivot_slider, moved = best
    if pivot_slider is None:
        raise RuntimeError("no expression slider")
    fig.set_sliders({pivot_slider["id"]: fig.ranges[pivot_slider["id"]][1]})
    pivot_bones = sorted((n for n in moved if moved[n] > 1e-4), key=lambda n: -moved[n])[:8]
    posed = fig.pose_by_hand(rng, pivot_bones or rng.sample(own_bones, min(8, len(own_bones))))
    export_and_snapshot("native-pivot", "native", posed)
    saved = exporter.moved_centres
    exporter.moved_centres = lambda context, arm: {}
    try:
        export_and_snapshot("native-pivot-rest-centres", "native", posed, expect="fail")
    finally:
        exporter.moved_centres = saved
    # negative control: other slider values without the sliders in the preset (Daz keeps the previous ones)
    fig.reset_pose()
    fig.set_sliders(fig.pick(rng, 12, body=2))
    saved = exporter.slider_values
    exporter.slider_values = lambda arm: ({}, [])
    try:
        export_and_snapshot("native-no-slider-values", "native", expect="fail")
    finally:
        exporter.slider_values = saved
    # negative control for the double click (plan item 17.2): a preset of what Blender shows
    fig.reset_pose()
    fig.set_sliders(fig.pick(rng, 12, body=2))
    posed = fig.pose_by_hand(rng, rng.sample(own_bones, min(8, len(own_bones))))
    saved = exporter.own_channels
    exporter.own_channels = lambda arm, formulas, shown: (shown, None)
    try:
        export_and_snapshot("native-shown-values", "native", posed, expect_direct="fail")
    finally:
        exporter.own_channels = saved
    info["native"] = {"combinations": NATIVE, "posed_by_hand": native_posed, "pivot_slider": pivot_slider["id"],
                      "pivot_moves_cm": {n: round(moved[n], 4) for n in pivot_bones}}

    # ---- Rigify
    fig.reset_pose()
    fig.set_sliders({})
    addon_utils.enable("rigify", default_set=True)
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    result = rigify_rig.add_rigify(bpy.context, fig.arm)
    info["rigify"] = {k: v for k, v in result.items() if k != "ik_stretch_off"}
    rig = bpy.data.objects[result["rig"]]
    _, follow = rigify_rig.plan()
    controls = [pb for pb in rig.pose.bones if not pb.name.startswith(SKIP_PREFIXES)]
    switches = [pb for pb in rig.pose.bones if "IK_FK" in pb]
    rest = {pb.name: pb.matrix_basis.copy() for pb in controls}
    face = [n for n in own_bones if n not in follow]
    info["rigify_face_bones"] = len(face)
    rigify_posed = 0
    for k in range(RIGIFY):
        fig.reset_pose()
        amp = (10, 20, 30)[k % 3]
        for pb in controls:
            rot = Euler([math.radians(rng.uniform(-amp, amp)) for _ in range(3)]).to_quaternion()
            loc = Vector([rng.uniform(-0.05, 0.05) for _ in range(3)]) if "_ik" in pb.name else Vector()
            pb.matrix_basis = rest[pb.name] @ Matrix.LocRotScale(loc, rot, None)
        for pb in switches:
            pb["IK_FK"] = float(rng.random() < 0.5)
        fig.set_sliders(fig.pick(rng, rng.randint(8, 16), body=3))
        posed = None
        if k % 2 == 0 and face:
            posed = fig.pose_by_hand(rng, rng.sample(face, min(8, len(face))))
            rigify_posed += 1
        export_and_snapshot(f"rigify-{k:02d}-amp{amp}" + ("-posed" if posed else ""), "rigify", posed)

    passing = [e for e in entries if e["expect"] == "pass"]
    checks["native_20_combinations_half_posed"] = sum(e["mode"] == "native" for e in passing) >= 20 \
        and native_posed >= 10
    checks["rigify_20_combinations_half_posed"] = sum(e["mode"] == "rigify" for e in passing) >= 20 \
        and rigify_posed >= 10
    n_sliders = len(fig.sliders)
    checks["every_slider_in_every_preset"] = all(e["export"]["sliders"] == n_sliders and not e["export"]["warnings"]
                                                 for e in passing)
    info["slider_count"] = n_sliders
    info["export_seconds"] = {"min": round(min(export_seconds), 3), "max": round(max(export_seconds), 3)}

    path = os.path.join(run, f"roundtrip-combos-{version}.json")
    with open(path, "w", encoding="ascii") as f:
        json.dump({"kind": "roundtrip", "run": run, "blender": bpy.app.version_string,
                   "objects": [[oid, len(o.data.vertices)] for oid, o in fig.objects],
                   "offsets": fig.offsets, "driven": fig.driven,
                   "driven_controls": sorted({cid for _, _, cid in fig.driven_rotations}),
                   "combos": entries, "info": info, "checks": checks}, f)
    info["written"] = path
    _ext.finish(args, checks, info)


main()
