"""Plan item 9.3b acceptance on Genesis 9: face capture recordings with head rotation (blender/dbb_bridge/capture.py).

Imports pkg-sliders of a tests/daz/sliders_g9.dsa export run (all 52 ARKit names reach a slider) and keys it from
recordings dbb_format.synth makes (one minute at 60 fps, all 52 names, known head angles):
  - head off: the names keyed with the file's values at the rows' times, no bone keys, neck1, neck2 and head as
    before;
  - a fake Rigify constraint on neck1: head rotation left out with a message;
  - axes and signs on the figure's own geometry, one angle at a time (20 degrees), measured on the body mesh: Live
    Link Face yaw turns the nose to the figure's right, pitch raises it, roll tips the top of the head to the figure's
    right; Face Cap x lowers the nose, y turns it to the figure's left, z tips the top to the right. Negative control:
    the yaw with left and right swapped turns the nose the other way;
  - accuracy, with the chest (neck1's parent) and the hip posed by hand: the head's turn relative to the chest
    (chest_pose B_chest^-1)^-1 head_pose B_head^-1, with B the bones' rest matrices) against the recording's head
    rotation in Blender axes, at 40 rows of each file; acceptance 0.5 degrees. Negative controls: shares that do not
    add up to 1 (head 0.1 instead of 0.2), and the rotation left in Daz axes.
Records import times and key counts.

Run: python -I tools/blender_run.py tests/blender/check_facecap_g9.py -- --run work/daz-runs/<export run>
Writes facecap-<Blender version>.json into the run folder.
"""

import importlib
import math
import os
import sys
import tempfile
import time

import bpy
from mathutils import Euler, Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import evaluated_vertices  # noqa: E402
from check_sliders_g9 import Figure  # noqa: E402
from dbb_format import arkit, facecap, synth  # noqa: E402

ROWS, SHORT, SAMPLES = 3600, 300, 40
TOL_DEG = 0.5
TOL_VALUE = 1e-6
SIGN_DEG = 20.0
MOVE_CM = 0.5
D = Matrix(((1.0, 0.0, 0.0), (0.0, 0.0, -1.0), (0.0, 1.0, 0.0)))  # Daz axes to Blender axes
NECK = [b for b, _ in facecap.HEAD_SPLIT]


def rot(m):
    return m.to_3x3().normalized()


def angle_deg(a, b):
    """Angle of the turn from b to a; from the quaternion's vector part, which keeps small angles in single precision
    (its w rounds to 1 below about 0.02 degrees)."""
    q = (a @ b.transposed()).to_quaternion()
    return math.degrees(2.0 * math.atan2(math.sqrt(q.x * q.x + q.y * q.y + q.z * q.z), abs(q.w)))


def bone_fcurves(arm):
    ad = arm.animation_data
    if ad is None or ad.action is None:
        return []
    return [c for layer in ad.action.layers for strip in layer.strips for bag in strip.channelbags
            for c in bag.fcurves if c.data_path.startswith("pose.bones")]


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    checks, info = {}, {"blender": bpy.app.version_string}
    fig = Figure(run, "pkg-sliders")
    capture = importlib.import_module(_ext.MODULE + ".capture")
    arm = fig.arm
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    info["scene_fps"] = fps
    names = fig.importer.arkit_layer(arm)["names"]
    checks["all_52_names"] = sorted(names) == sorted(arkit.NAMES)
    chest = arm.data.bones["neck1"].parent.name
    info["chest"] = chest
    info["neck_constraints"] = {b: [c.name for c in arm.pose.bones[b].constraints] for b in NECK}

    def frame(f):
        scene.frame_set(int(math.floor(f)), subframe=f - math.floor(f))
        bpy.context.view_layer.update()

    def relative():
        """The head's turn relative to the chest, in armature (Blender) axes."""
        pc, ph = arm.pose.bones[chest], arm.pose.bones["head"]
        c = rot(pc.matrix) @ rot(pc.bone.matrix_local).inverted()
        h = rot(ph.matrix) @ rot(ph.bone.matrix_local).inverted()
        return c.inverted() @ h

    values, head = synth.capture_curves(ROWS, seed=11)
    zero = {n: [0.0] * 3 for n in arkit.NAMES}
    with tempfile.TemporaryDirectory() as tmp:
        def write(name, text):
            path = os.path.join(tmp, name)
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            return path

        llf_text, llf_secs = synth.llf_csv(values, head)
        fc_text, fc_secs = synth.facecap_txt(values, head)
        llf, fc = write("take.csv", llf_text), write("take.txt", fc_text)

        # ---- the figure's sides and the rest geometry (Daz cm: +X the figure's left, +Y up, +Z forward)
        frame(1)
        rest = evaluated_vertices(fig.mesh)
        top_y = max(v[1] for v in rest)
        head_part = [i for i, v in enumerate(rest) if v[1] > top_y - 25.0]
        nose = max(head_part, key=lambda i: rest[i][2])
        top = max(head_part, key=lambda i: rest[i][1])
        l_hand, r_hand = arm.pose.bones["l_hand"].head, arm.pose.bones["r_hand"].head
        info["hands_blender_x"] = [round(l_hand.x, 4), round(r_hand.x, 4)]
        checks["figure_left_is_plus_x"] = l_hand.x > 0.0 > r_hand.x
        info["nose_top_cm"] = [[round(x, 2) for x in rest[nose]], [round(x, 2) for x in rest[top]]]
        checks["nose_forward"] = rest[nose][2] > 5.0 and abs(rest[nose][0]) < 1.0

        # ---- head off: names only
        basis = {b: arm.pose.bones[b].matrix_basis.copy() for b in NECK}
        t = time.perf_counter()
        r = capture.import_capture(bpy.context, arm, llf, 1)
        info["llf_names_only"] = dict(r, seconds=round(time.perf_counter() - t, 2))
        checks["names_only_report"] = (r["rows"], r["names"], r["keys"], r["head_bones"]) == (ROWS, 52, 52 * ROWS, [])
        checks["head_off_no_bone_keys"] = not bone_fcurves(arm)
        worst_value, moved = 0.0, 0.0
        for k in range(0, ROWS, ROWS // 8):
            frame(1 + llf_secs[k] * fps)
            worst_value = max([worst_value] + [abs(arm[n] - values[n][k]) for n in arkit.NAMES])
            moved = max([moved] + [max(abs(x - y) for x, y in zip(sum(map(list, arm.pose.bones[b].matrix_basis), []),
                                                                   sum(map(list, basis[b]), [])))
                                   for b in NECK])
        info["names_value_error"], info["head_off_basis_change"] = worst_value, moved
        checks["names_values"] = worst_value < TOL_VALUE
        checks["head_off_bones_still"] = moved == 0.0

        # ---- a Rigify rig on the neck: left out with a message
        fake = arm.pose.bones["neck1"].constraints.new("COPY_TRANSFORMS")
        fake.name = capture.rigify_rig.CONSTRAINT
        r = capture.import_capture(bpy.context, arm, write("three.csv", synth.llf_csv(zero, [(10.0, 0.0, 0.0)] * 3)[0]),
                                   1, head=True)
        arm.pose.bones["neck1"].constraints.remove(fake)
        checks["rigify_left_out"] = r["head_bones"] == [] and any("Rigify" in w for w in r["warnings"]) and \
            not bone_fcurves(arm)

        # ---- axes and signs on the body mesh
        def moved_by(kind, angles, swap=False):
            text = (synth.llf_csv if kind == "llf" else synth.facecap_txt)(zero, [angles] * 3)[0]
            path = write(f"sign.{'csv' if kind == 'llf' else 'txt'}", text)
            capture.import_capture(bpy.context, arm, path, 1, swap_sides=swap, head=True)
            frame(1)
            now = evaluated_vertices(fig.mesh)
            return [now[nose][i] - rest[nose][i] for i in range(3)], [now[top][i] - rest[top][i] for i in range(3)]

        a = SIGN_DEG
        signs = {}
        for label, kind, angles, part, axis, sign in (
                ("llf yaw: nose to the figure's right", "llf", (a, 0, 0), 0, 0, -1),
                ("llf pitch: nose up", "llf", (0, a, 0), 0, 1, 1),
                ("llf roll: top to the figure's right", "llf", (0, 0, a), 1, 0, -1),
                ("facecap x: nose down", "facecap", (a, 0, 0), 0, 1, -1),
                ("facecap y: nose to the figure's left", "facecap", (0, a, 0), 0, 0, 1),
                ("facecap z: top to the figure's right", "facecap", (0, 0, a), 1, 0, -1)):
            d = moved_by(kind, angles)[part]
            signs[label] = {"moved_cm": [round(x, 3) for x in d], "ok": sign * d[axis] > MOVE_CM}
        info["signs"] = signs
        checks["axes_and_signs"] = all(s["ok"] for s in signs.values())
        d = moved_by("llf", (a, 0, 0), swap=True)[0]
        info["sign_negative_swapped_yaw_cm"] = [round(x, 3) for x in d]
        checks["sign_check_sees_a_flip"] = not (-d[0] > MOVE_CM)

        # ---- accuracy with the chest and the hip posed
        arm.pose.bones[chest].matrix_basis = Euler((math.radians(12), math.radians(-18), math.radians(9))).to_matrix() \
            .to_4x4()
        arm.pose.bones["hip"].matrix_basis = Euler((math.radians(-7), math.radians(25), math.radians(4))).to_matrix() \
            .to_4x4()

        def accuracy(secs, convention):
            worst = 0.0
            for k in range(0, len(secs), max(1, len(secs) // SAMPLES)):
                frame(1 + secs[k] * fps)
                want = D @ Matrix(convention(k)) @ D.transposed()
                worst = max(worst, angle_deg(relative(), want))
            return worst

        def llf_rotation(k):
            return facecap.llf_rotation(*[math.radians(x) for x in head[k]])

        def fc_rotation(k):
            return facecap.facecap_rotation(*head[k])

        result = {}
        for kind, path, secs, convention in (("llf", llf, llf_secs, llf_rotation), ("facecap", fc, fc_secs,
                                                                                       fc_rotation)):
            t = time.perf_counter()
            r = capture.import_capture(bpy.context, arm, path, 1, head=True)
            seconds = time.perf_counter() - t
            err = accuracy(secs, convention)
            result[kind] = {"seconds": round(seconds, 2), "keys": r["keys"], "head_bones": r["head_bones"],
                            "max_error_deg": err, "warnings": r["warnings"]}
            checks[f"{kind}_head_bones"] = r["head_bones"] == NECK
            checks[f"{kind}_head_accuracy"] = err <= TOL_DEG
        info["accuracy"] = result
        info["neck_rotation_modes"] = {b: arm.pose.bones[b].rotation_mode for b in NECK}

        # ---- negative controls on a shorter take
        short_values, short_head = synth.capture_curves(SHORT, seed=12)
        short_text, short_secs = synth.llf_csv(short_values, short_head)
        short = write("short.csv", short_text)

        def short_rotation(k):
            return facecap.llf_rotation(*[math.radians(x) for x in short_head[k]])

        capture.import_capture(bpy.context, arm, short, 1, head=True)
        base = accuracy(short_secs, short_rotation)
        saved_split, saved_axes = capture.facecap.HEAD_SPLIT, capture.DAZ_TO_BLENDER
        try:
            capture.facecap.HEAD_SPLIT = (("neck1", 0.4), ("neck2", 0.4), ("head", 0.1))
            capture.import_capture(bpy.context, arm, short, 1, head=True)
            shares = accuracy(short_secs, short_rotation)
        finally:
            capture.facecap.HEAD_SPLIT = saved_split
        try:
            setattr(capture, "DAZ_TO_BLENDER", Matrix.Identity(3))
            capture.import_capture(bpy.context, arm, short, 1, head=True)
            axes = accuracy(short_secs, short_rotation)
        finally:
            setattr(capture, "DAZ_TO_BLENDER", saved_axes)
        info["negative_deg"] = {"right": base, "shares_0.9": shares, "daz_axes": axes}
        checks["short_take_accurate"] = base <= TOL_DEG
        checks["negative_shares_fail"] = shares > TOL_DEG
        checks["negative_axes_fail"] = axes > TOL_DEG

    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(os.path.join(run, f"facecap-{version}.json"), result)
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
