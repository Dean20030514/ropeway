# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9.3b, Blender side: face capture recordings keyed on the ARKit names (capture.py).

Run: cargo xtask blender-run --version all tests/blender/test_facecap_synth.py
No Daz content involved. The cube figure (crates/dbb-synth, `sliders=True`) gets three ARKit names as in
test_arkit_synth.py (jawLeft +1 and jawRight -1 on Smile, jawOpen on Happy). Recordings come from
crates/dbb-synth: a Live Link Face CSV at 60 fps (crossing midnight, quarter frames on odd rows, an unknown column,
eye columns) and a Face Cap TXT, both with all 52 names. In a 24 fps scene the keys land at the rows' own times;
values equal the file's; the sliders' own values follow; keys outside a new import's span stay, keys inside are
replaced; left/right swap and the neutral row; head rotation on a figure without Genesis 9's neck is refused with a
message and leaves the bones alone; on the stick person with Genesis 9's bone names and with Genesis 8's the head
turns as recorded, each bone inside its Daz limits (root plan item 107); refusals for other files and for a figure
without names; the operator.
"""

import importlib
import math
import os
import sys
import tempfile

import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import arkit, facecap, package, sliders  # noqa: E402

TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
ROWS = 150
FPS = 24


def curve(arm, path):
    ad = arm.animation_data
    if ad is None or ad.action is None:
        return None
    from bpy_extras import anim_utils
    return anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves.find(path)


def keys(arm, name):
    fc = curve(arm, f'["{name}"]')
    if fc is None:
        return []
    co = [0.0] * (2 * len(fc.keyframe_points))
    fc.keyframe_points.foreach_get("co", co)
    return [(co[2 * i], co[2 * i + 1]) for i in range(len(fc.keyframe_points))]


def keys_between(arm, name, lo, hi):
    return [k for k in keys(arm, name) if lo - 1e-3 <= k[0] <= hi + 1e-3]


def person_of(tmp, names, upper):
    """A package of the stick person whose neck and head bones have these names and Genesis's limits, the upper neck's
    (degrees about Daz's x, y and z) those of `upper`."""
    old = ("neck1", "neck2", "head")

    def named(x):
        if isinstance(x, dict):
            return {named(k): named(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return [named(v) for v in x]
        return names[old.index(x)] if isinstance(x, str) and x in old else x

    manifest, objects = synth.person_package()
    figure = next(iter(objects))
    objects[figure] = named(objects[figure])
    for b in objects[figure]["skeleton"]:
        if b["name"] in names:
            lims = {names[0]: [(-25, 40), (-22, 22), (-40, 40)], names[1]: upper, names[2]: [(-30, 25), (-22, 22), (-20, 20)]}
            b["rotation_limits"] = {a: [float(x) for x in lims[b["name"]][i]] for i, a in enumerate("xyz")}
    folder = os.path.join(tmp, "person-" + names[0] + "-" + str(upper[0][1]))
    package.write_package(folder, manifest, objects)
    return folder


def shown(importer, arm, names, channels, folder):
    """The channels set on the pose; the Daz angles (degrees) of the bones after their limits."""
    bones = {b["name"]: b for r in package.read_package(folder).object_list() for b in r["skeleton"]}
    for b, (prop, values) in channels.items():
        setattr(arm.pose.bones[b], prop, [v[0] for v in values])
    bpy.context.view_layer.update()
    out = []
    for n in names:
        pb = arm.pose.bones[n]
        local = arm.convert_space(pose_bone=pb, matrix=pb.matrix, from_space="POSE", to_space="LOCAL")
        e, cmap = local.to_euler(pb.rotation_mode), importer.channel_map(bones[n])
        out.append([math.degrees(cmap[a][1] * e[cmap[a][0]]) for a in "xyz"])
    return out


def head_off(capture, arm, names, angles):
    """Degrees between the head's turn relative to the chest and the recorded one."""
    def turn(name):
        pb = arm.pose.bones[name]
        return pb.matrix.to_3x3().normalized() @ pb.bone.matrix_local.to_3x3().normalized().inverted()

    d = capture.DAZ_TO_BLENDER
    want = d @ Matrix(facecap.facecap_rotation(*angles)) @ d.transposed()
    got = turn(arm.data.bones[names[0]].parent.name).inverted() @ turn(names[2])
    return math.degrees((got @ want.transposed()).to_quaternion().angle)


def main():
    args = _ext.script_args()
    importer = _ext.install()
    capture = importlib.import_module(_ext.MODULE + ".capture")
    importer.arkit.TABLES["Genesis9"] = TABLE
    checks, info = {}, {}
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    manifest, objects = synth.cube_figure_package(sliders=True)
    values, head = synth.capture_curves(ROWS)
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(os.path.join(tmp, "pkg"), manifest, objects)
        report = importer.import_package(os.path.join(tmp, "pkg"), bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        targets = importer.arkit_layer(arm)["targets"]
        llf_text, llf_secs = synth.llf_csv(values, head)
        fc_text, fc_secs = synth.facecap_txt(values, head)
        paths = {}
        for name, text in (("take.csv", llf_text), ("take.txt", fc_text), ("bad.csv", "a,b\n1,2\n")):
            paths[name] = os.path.join(tmp, name)
            with open(paths[name], "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

        # ---- Live Link Face at frame 10
        r = capture.import_capture(bpy.context, arm, paths["take.csv"], 10)
        info["llf"] = r
        checks["llf_report"] = (r["format"], r["rows"], r["names"], r["keys"], r["head_bones"]) == (
            "llf", ROWS, 3, 3 * ROWS, [])
        w = r["warnings"]
        checks["llf_warnings"] = len(w) == 3 and synth.CAPTURE_EXTRA in w[0] and "49 names have no slider" in w[1] \
            and "Eye rotation columns are not used" in w[2]
        want_frames = [10 + t * FPS for t in llf_secs]
        worst = [0.0, 0.0]
        for n in TABLE:
            got = keys(arm, n)
            worst[0] = max([worst[0]] + [abs(a[0] - b) for a, b in zip(got, want_frames)] + [len(got) != ROWS])
            worst[1] = max([worst[1]] + [abs(a[1] - b) for a, b in zip(got, values[n])])
        info["llf_key_error"] = worst
        checks["llf_keys_at_row_times"] = worst[0] < 1e-4 and worst[1] < 1e-6
        fc = curve(arm, '["jawOpen"]')
        checks["llf_keys_linear"] = fc is not None and all(k.interpolation == "LINEAR" for k in fc.keyframe_points)
        checks["scene_end_covers"] = scene.frame_end >= want_frames[-1]
        # what the figure shows at a row's time: the file's values, the sliders' own values with them
        played = 0.0
        for k in (1, 77, ROWS - 1):
            f = want_frames[k]
            scene.frame_set(int(f), subframe=f - int(f))
            bpy.context.view_layer.update()
            vals = {n: values[n][k] for n in TABLE}
            played = max([played] + [abs(arm[n] - vals[n]) for n in TABLE] + [
                abs(arm[arkit.own_property(t["id"])] - arkit.own_value(arm[sliders.property_name(t["id"])],
                                                                        t, vals)) for t in targets])
        info["llf_playback_error"] = played
        checks["llf_plays_back"] = played < 1e-5
        checks["no_bone_keys"] = not [c for c in arm.animation_data.action.layers[0].strips[0].channelbags[0].fcurves
                                      if c.data_path.startswith("pose.bones")]

        # ---- Face Cap after it: the Live Link keys stay
        start = int(want_frames[-1]) + 20
        r = capture.import_capture(bpy.context, arm, paths["take.txt"], start)
        info["facecap"] = r
        fc_frames = [start + t * FPS for t in fc_secs]
        got = keys_between(arm, "jawLeft", fc_frames[0], fc_frames[-1])
        checks["facecap_keys"] = r["format"] == "facecap" and len(got) == ROWS and max(
            abs(a[1] - b) for a, b in zip(got, values["jawLeft"])) < 1e-6 and max(
            abs(a[0] - b) for a, b in zip(got, fc_frames)) < 1e-4
        checks["earlier_keys_kept"] = len(keys(arm, "jawLeft")) == 2 * ROWS
        # the same recording again at 10: replaced, not doubled
        capture.import_capture(bpy.context, arm, paths["take.csv"], 10)
        checks["reimport_replaces"] = len(keys(arm, "jawLeft")) == 2 * ROWS

        # ---- left and right swapped; the neutral row
        start = int(fc_frames[-1]) + 20
        capture.import_capture(bpy.context, arm, paths["take.csv"], start, swap_sides=True)
        got = keys_between(arm, "jawLeft", start, start + llf_secs[-1] * FPS)
        checks["swap_sides"] = len(got) == ROWS and max(abs(a[1] - b) for a, b in zip(got, values["jawRight"])) < 1e-6
        start = int(start + llf_secs[-1] * FPS) + 20
        capture.import_capture(bpy.context, arm, paths["take.csv"], start, neutral_row=5)
        got = keys_between(arm, "jawOpen", start, start + llf_secs[-1] * FPS)
        base = values["jawOpen"][4]
        want = [min(1.0, max(0.0, (v - base) / (1.0 - base))) for v in values["jawOpen"]]
        checks["neutral_row"] = len(got) == ROWS and got[4][1] == 0.0 and max(
            abs(a[1] - b) for a, b in zip(got, want)) < 1e-6

        # ---- head rotation without Genesis 9's neck: a message, no bone keys
        r = capture.import_capture(bpy.context, arm, paths["take.txt"], 10, head=True)
        info["head_refused"] = r["warnings"]
        checks["head_needs_neck"] = r["head_bones"] == [] and any("neck1" in x for x in r["warnings"])
        action = arm.animation_data.action
        bone_curves = [c for layer in action.layers for strip in layer.strips for bag in strip.channelbags
                       for c in bag.fcurves if c.data_path.startswith("pose.bones")]
        checks["bones_untouched"] = not bone_curves

        # ---- the neck and head of Genesis 9 and of Genesis 8 and 3 (root plan item 107): the whole turn, every bone
        # inside its Daz limits, what one cannot turn taken over by the others
        neck_limits = {"Genesis 9": [(-27, 24), (-22, 22), (-10, 10)], "Genesis 8": [(-27, 12), (-22, 22), (-10, 10)]}
        turns = {"nod": (45.0, 0.0, 0.0), "back": (-50.0, 0.0, 0.0), "turn": (0.0, 60.0, 0.0),
                 "all": (28.0, 20.0, 10.0)}
        for kind, names in (("Genesis 9", ("neck1", "neck2", "head")), ("Genesis 8", ("neckLower", "neckUpper", "head"))):
            person = person_of(tmp, names, neck_limits[kind])
            report = importer.import_package(person, bpy.context)
            arm2 = bpy.data.objects[next(iter(report["armatures"].values()))]
            for turn, angles in turns.items():
                channels = capture.head_channels(arm2, [facecap.facecap_rotation(*angles)])
                daz = shown(importer, arm2, names, channels, person)
                off = head_off(capture, arm2, names, angles)
                info[f"head_{kind}_{turn}"] = [off] + [[round(x, 2) for x in d] for d in daz]
                checks[f"head_{kind}_{turn}"] = list(channels) == list(names) and off < 1.0
                if turn == "nod":
                    want = (22.0, 12.0, 11.0) if kind == "Genesis 8" else (18.0, 18.0, 9.0)
                    checks[f"head_{kind}_shares"] = max(abs(d[0] - w) for d, w in zip(daz, want)) < 0.01
            # negative control: the shares alone, stopped by the limit
            shares, capture.facecap.head_shares = capture.facecap.head_shares, lambda _t, _l, s: list(s)
            try:
                shown(importer, arm2, names, capture.head_channels(arm2, [facecap.facecap_rotation(45.0, 0, 0)]), person)
                off = head_off(capture, arm2, names, (45.0, 0.0, 0.0))
                checks[f"head_{kind}_negative"] = (off > 5.0) == (kind == "Genesis 8")
                # with the limits off nothing is shared out anew
                capture.facecap.head_shares = shares
                importer.set_limits(arm2, False)
                daz = shown(importer, arm2, names,
                            capture.head_channels(arm2, [facecap.facecap_rotation(45.0, 0, 0)]), person)
                checks[f"head_{kind}_limits_off"] = max(abs(d[0] - w) for d, w in zip(daz, (18, 18, 9))) < 0.01 and \
                    head_off(capture, arm2, names, (45.0, 0.0, 0.0)) < 0.01
            finally:
                capture.facecap.head_shares = shares

        # ---- refusals
        refused = []
        for path, rig in ((paths["bad.csv"], arm),):
            try:
                capture.import_capture(bpy.context, rig, path, 1)
            except ValueError as e:
                refused.append(str(e))
        saved = arm["dbb_arkit"].to_dict()
        del arm["dbb_arkit"]
        try:
            capture.import_capture(bpy.context, arm, paths["take.csv"], 1)
        except ValueError as e:
            refused.append(str(e))
        with bpy.context.temp_override(active_object=arm, object=arm):
            checks["operator_needs_names"] = not bpy.ops.import_anim.dbb_face_capture.poll()
        arm["dbb_arkit"] = saved
        info["refused"] = refused
        checks["refusals"] = len(refused) == 2 and "not a Live Link Face" in refused[0] and "no ARKit names" in \
            refused[1]

        # ---- the operator (File > Import, the sidebar button)
        with bpy.context.temp_override(active_object=arm, object=arm):
            result = bpy.ops.import_anim.dbb_face_capture(filepath=paths["take.txt"], start_frame=5000)
        checks["operator"] = result == {"FINISHED"} and len(keys_between(arm, "jawOpen", 5000, 5000 + 3 * FPS)) \
            == ROWS

    _ext.finish(args, checks, info)


main()
