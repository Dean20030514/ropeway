# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 13 acceptance, Blender side (protocol/SPEC.md rule B19, with B3, B6, B8).

usage: python -I tests/blender/accept_item13.py [--versions 5.2,5.3] [--only window,background]

window:     each version in turn, never two at once, with a window opened behind other windows, running
            tests/blender/item4b_scene.py. run_blender_python (switched on by the scene script's test timer, as the
            user would) adds an armature "Rig" with a bone "hand.L" and a mesh "Face" with shape keys; set_keyframes
            then keys, at 24 fps over frames 1 to 48 with the current frame 10, linear: the Cube's location and
            hide_render, the bone's rotation_quaternion and one rotation_euler item, the shape key "Smile" and the
            camera's lens (below its limit). Read back through bpy: each data-block's own action and slot, the
            F-curves' keys and interpolation, the values at the current frame. get_object_details reports the
            animation; remove deletes keys, and an F-curve left without any; one undo takes each call back; a call
            that fails part-way changes nothing and pushes no undo step; bad items are refused; Pose Mode works (and
            new keys are Bezier without interpolation), Edit Mode is refused.
background: the newest version in background mode (`--command dbmcp`): keys and the timeline without a window.
Heavy: starts Blender; one run at a time, never in a subagent. Same isolation as item 4b (--factory-startup, temporary
BLENDER_USER_RESOURCES and TEMP/TMP, the run's own mailbox; the user's profile and quit.blend compared before and
after). Writes work/blender-runs/item13-<time>/check.json. Exit 0 = all passed.

Undo bookkeeping as in item 4b: run_blender_python pushes one undo step after its code, a tool call that changes
something one, a failed call and a read-only tool none; anim_undo() reads and then undoes inside one call.
"""

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item4b as item4b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client  # noqa: E402

QUAT = 'pose.bones["hand.L"].rotation_quaternion'
EULER = 'pose.bones["hand.L"].rotation_euler'
SMILE = 'data.shape_keys.key_blocks["Smile"].value'

SETUP_FACE = r'''
_me = D.meshes.new("Face")
_me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
_face = D.objects.new("Face", _me)
C.scene.collection.objects.link(_face)
_face.shape_key_add(name="Basis")
_face.shape_key_add(name="Smile")
'''

SETUP_RIG = r'''
_rig = D.objects.new("Rig", D.armatures.new("Rig"))
C.scene.collection.objects.link(_rig)
C.view_layer.objects.active = _rig
bpy.ops.object.mode_set(mode="EDIT")
_b = _rig.data.edit_bones.new("hand.L")
_b.head, _b.tail = (0, 0, 0), (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
C.view_layer.objects.active = D.objects["Cube"]
'''

# The animation as Blender reads it: per data-block its action, slot and F-curves "path[index]": [[frame, value,
# interpolation]], the timeline, the values at the current frame
ANIM = r'''
from bpy_extras import anim_utils

def _curves(idb):
    ad = idb.animation_data if idb is not None else None
    if ad is None or ad.action is None:
        return None
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    curves = {}
    for fc in (bag.fcurves if bag is not None else []):
        curves[f"{fc.data_path}[{fc.array_index}]"] = [[round(k.co[0], 3), round(k.co[1], 4), k.interpolation]
                                                      for k in fc.keyframe_points]
    return {"action": ad.action.name, "slot": ad.action_slot.identifier if ad.action_slot else None,
            "curves": curves}

def _anim():
    s = C.scene
    face, cam = D.objects.get("Face"), D.objects["Camera"].data
    return {"timeline": [s.render.fps, round(s.render.fps_base, 4), s.frame_start, s.frame_end],
            "frame": s.frame_current,
            "anim": {"Cube": _curves(D.objects["Cube"]), "Rig": _curves(D.objects.get("Rig")),
                     "Face key": _curves(face.data.shape_keys if face else None), "Camera data": _curves(cam)},
            "actions": sorted(a.name for a in D.actions),
            "values": {"cube": [round(x, 4) for x in D.objects["Cube"].location],
                       "smile": round(face.data.shape_keys.key_blocks["Smile"].value, 4) if face else None,
                       "lens": round(cam.lens, 4), "hide_render": D.objects["Cube"].hide_render},
            "mode": C.mode}
'''

FIRST = {"timeline": {"fps": 24, "range": [1, 48], "frame": 10}, "interpolation": "linear",
         "keys": [{"object": "Cube", "path": "location", "frames": [1, 24, 48],
                   "values": [[0, 0, 0], [0, 0, 2], [1, 0, 2]]},
                  {"object": "Cube", "path": "hide_render", "frames": [1, 24], "values": [False, True]},
                  {"object": "Rig", "path": QUAT, "frames": [1, 24], "values": [[1, 0, 0, 0], [0.7071, 0.7071, 0, 0]]},
                  {"object": "Rig", "path": EULER + "[2]", "frames": [24], "values": [0.5]},
                  {"object": "Face", "path": SMILE, "frames": [1, 24], "values": [0, 1]},
                  {"object": "Camera", "path": "data.lens", "frames": [1], "values": [0.5]}]}


def lin(points):
    return [[float(f), float(v), "LINEAR"] for f, v in points]


# what FIRST leaves, per data-block: its slot's prefix (the ID type) and its F-curves
WANT = {"Cube": ("OB", {"location[0]": lin([(1, 0), (24, 0), (48, 1)]), "location[1]": lin([(1, 0), (24, 0), (48, 0)]),
                        "location[2]": lin([(1, 0), (24, 2), (48, 2)]), "hide_render[0]": lin([(1, 0), (24, 1)])}),
        "Rig": ("OB", {f"{QUAT}[0]": lin([(1, 1), (24, 0.7071)]), f"{QUAT}[1]": lin([(1, 0), (24, 0.7071)]),
                       f"{QUAT}[2]": lin([(1, 0), (24, 0)]), f"{QUAT}[3]": lin([(1, 0), (24, 0)]),
                       f"{EULER}[2]": lin([(24, 0.5)])}),
        "Face key": ("KE", {'key_blocks["Smile"].value[0]': lin([(1, 0), (24, 1)])}),
        "Camera data": ("CA", {"lens[0]": lin([(1, 1)])})}


def near(a, b, tolerance=1e-3):
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(near(x, y, tolerance) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) <= tolerance
    return a == b


def same_anim(a, b):
    """Two _anim() reads agree on the animation, actions, timeline (current frame left out) and values."""
    return all(a[k] == b[k] for k in ("anim", "actions", "timeline", "values"))


class Tester(item4b.Tester):
    def anim(self):
        return self.py(ANIM + "\n_anim()")

    def anim_undo(self, steps):
        """[_anim() now, _anim() after `steps` undos], read in one call before its own undo step."""
        return self.py(ANIM + "\n_a = _anim()\n" + "bpy.ops.ed.undo()\n" * steps + "[_a, _anim()]")

    def keyframes(self):
        self.py(SETUP_FACE + SETUP_RIG)
        a0 = self.anim()
        d = self.data("set_keyframes", FIRST)
        a1 = self.anim()
        self.run.record[self.label] = {"start": a0, "first": {"result": d, "blender": a1}}
        got = {name: (c["slot"][:2], c["curves"]) if c else None for name, c in a1["anim"].items()}
        self.check("set_keyframes puts each property's keys on its own data-block's action and slot, linear, at the "
                   "frames and values asked; the lens at its limit (rule B19)",
                   all(got[n] and got[n][0] == slot and near(got[n][1], curves) for n, (slot, curves) in WANT.items()),
                   item4b.diff({n: [s, c] for n, (s, c) in WANT.items()},
                               {n: list(g) if g else None for n, g in got.items()})[:10])
        self.check("the timeline: 24 fps, frames 1 to 48, at frame 10, the values there (rule B19)",
                   a1["timeline"] == [24, 1.0, 1, 48] and a1["frame"] == 10
                   and near(a1["values"]["cube"], [0, 0, round(2 * 9 / 23, 4)])
                   and near(a1["values"]["smile"], round(9 / 23, 4)), [a1["timeline"], a1["frame"], a1["values"]])
        rows = d.get("keys", [])
        ok = len(rows) == 6
        if ok:
            loc, hide, quat, euler, smile, lens = rows
            ok = (loc["keys"] == 9 and loc["frames"] == [1, 48] and loc["unit"] == "LENGTH"
                  and near([k["after"] for k in loc["keyed"]], [[0, 0, 0], [0, 0, 2], [1, 0, 2]])
                  and hide["keys"] == 2 and [k["after"] for k in hide["keyed"]] == [False, True]
                  and quat["keys"] == 8 and near(quat["keyed"][1]["after"], [0.7071, 0.7071, 0, 0])
                  and euler["keys"] == 1 and near(euler["keyed"][0].get("after_degrees"), 28.6479)
                  and smile["keys"] == 2 and smile["frames"] == [1, 24]
                  and lens["keyed"][0].get("requested") == 0.5 and near(lens["keyed"][0]["after"], 1.0))
        self.check("the result gives per item its keys, frames, unit, the values keyed, degrees for rotations and the "
                   "value asked when a limit changed it (rule B19)", ok, rows)
        self.check("the result gives the timeline before and after (rule B19)",
                   d.get("timeline", {}).get("after") == {"fps": 24, "range": [1, 48], "frame": 10}
                   and d["timeline"]["before"]["range"] == a0["timeline"][2:], d.get("timeline"))
        self.details()
        self.remove(a1)
        a2, back = self.anim_undo(4)  # the two reads of remove(), the read above, set_keyframes
        self.run.record[self.label]["frame_after_undo"] = [a0["frame"], a2["frame"], back["frame"]]
        self.check("undo takes the first call back: no action, no key, the timeline and values as before (rule B6; "
                   "the current frame is recorded, not compared)", same_anim(a0, back),
                   item4b.diff({k: a0[k] for k in ("anim", "actions", "timeline", "values")},
                               {k: back[k] for k in ("anim", "actions", "timeline", "values")})[:10])

    def details(self):
        out = {}
        for name in ("Cube", "Rig", "Face", "Camera"):
            out[name] = self.data("get_object_details", {"object": name})
        cube, rig = out["Cube"].get("animation") or {}, out["Rig"].get("animation") or {}
        face = out["Face"].get("mesh", {}).get("shape_keys_animation") or {}
        cam = out["Camera"].get("camera", {}).get("animation") or {}
        # rule S20: a total equal to the curves listed is left out
        for a in (cube, rig):
            a.setdefault("curves_total", len(a.get("curves", [])))
        self.check("get_object_details reports the animation: the object's (bones included), the shape keys' and the "
                   "camera data's action, keys and frames (rule B3)",
                   cube.get("keys") == 11 and cube.get("frames") == [1, 48] and cube["curves_total"] == 4
                   and cube.get("drivers") == 0 and cube.get("action")
                   and rig.get("keys") == 9 and rig["curves_total"] == 5
                   and face.get("keys") == 2 and face.get("frames") == [1, 24]
                   and cam.get("keys") == 1 and cam.get("frames") == [1, 1],
                   {"Cube": cube, "Rig": rig, "Face": face, "Camera": cam})

    def remove(self, a1):
        d = self.data("set_keyframes", {"keys": [{"object": "Cube", "path": "location", "remove": [20, 48]}]})
        a2, back = self.anim_undo(1)
        row = (d.get("keys") or [{}])[0]
        cube = (a2["anim"]["Cube"] or {}).get("curves", {})
        self.check("remove [20, 48] deletes the location keys at frames 24 and 48 (rule B19)",
                   row.get("removed") == 6 and row.get("keys") == 3 and row.get("frames") == [1, 1]
                   and all(near(cube.get(f"location[{i}]"), lin([(1, 0)])) for i in range(3))
                   and cube.get("hide_render[0]") == a1["anim"]["Cube"]["curves"]["hide_render[0]"],
                   {"result": row, "blender": cube})
        self.check("one undo puts them back (rule B6)", same_anim(a1, back), item4b.diff(a1["anim"], back["anim"])[:6])
        d = self.data("set_keyframes", {"keys": [{"object": "Face", "path": SMILE, "remove": [0, 100]}]})
        a3, back = self.anim_undo(1)
        row = (d.get("keys") or [{}])[0]
        self.check("remove over every key deletes the shape key's F-curve too, keeping its action (rule B19)",
                   row.get("removed") == 2 and row.get("keys") == 0 and "frames" not in row
                   and a3["anim"]["Face key"] and a3["anim"]["Face key"]["curves"] == {},
                   {"result": row, "blender": a3["anim"]["Face key"]})
        self.check("one undo puts the F-curve back (rule B6)", same_anim(a1, back),
                   item4b.diff(a1["anim"], back["anim"])[:6])

    def failures(self):
        enums = self.py("[p.identifier for p in D.objects['Cube'].bl_rna.properties if p.type == 'ENUM' and "
                        "p.is_animatable and not p.is_readonly and not p.is_enum_flag]")
        s_before = self.anim()
        self.data("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]})
        s1 = self.anim()
        bad = {"timeline": {"fps": 12, "range": [1, 5], "frame": 3},
               "keys": [{"object": "Cube", "path": "location", "frames": [1, 24], "values": [[0, 0, 0], [0, 0, 3]]},
                        {"object": "Face", "path": SMILE, "frames": [1], "values": [1]},
                        {"object": "Cube", "path": enums[0] if enums else "display_type", "frames": [1],
                         "values": ["NOPE"]}]}
        failed = self.refused("set_keyframes", bad, "NOPE")
        s2 = self.anim()
        back = self.py(ANIM + "\n" + "bpy.ops.ed.undo()\n" * 3 + "_anim()")
        self.check("a call that fails part-way (an enum value Blender refuses, after keys and the timeline went in) "
                   "puts the keys, F-curves, new actions, values and timeline back (rule B19)",
                   enums and failed[0] and same_anim(s1, s2) and s2["frame"] == s1["frame"],
                   {"enum": enums[:1], "error": failed[1], "diff": item4b.diff(s1, s2)[:8]})
        self.check("it leaves no undo step: three undos reach the state before set_properties (rule B6)",
                   same_anim(s_before, back), item4b.diff(s_before["values"], back["values"]))
        now = self.anim()
        cases = [({"keys": [{"object": "Cube", "path": "parent", "frames": [1], "values": ["Camera"]}]},
                  ["cannot be keyed"]),
                 ({"keys": [{"object": "Cube", "path": "hide", "frames": [1], "values": [True]}]}, ["cannot be keyed"]),
                 ({"keys": [{"object": "Cube", "path": "location", "frames": [1, 1],
                             "values": [[0, 0, 0], [0, 0, 1]]}]}, ["given twice"]),
                 ({"keys": [{"object": "Cube", "path": "location", "frames": [1], "values": [[0, 0, 0]]},
                            {"object": "Cube", "path": "location[0]", "frames": [2], "values": [1]}]},
                  ["the same property as keys[0]"]),
                 ({"keys": [{"object": "Cube", "path": "location", "frames": [1], "values": [[0, 0]]}]},
                  ["list of 3"]),
                 ({"keys": [{"object": "Cube", "path": "location", "remove": [5, 2]}]}, ["remove takes"]),
                 ({"timeline": {"fps": 24, "range": [9, 3]}}, ["timeline.range"]),
                 ({"timeline": {"fps": 24}, "keys": [{"object": "No Such", "path": "location", "remove": [0, 1]}]},
                  ["no object named"])]
        results = [self.refused("set_keyframes", a, *w) for a, w in cases]
        after = self.anim()
        self.check("set_keyframes refuses parent and hide, a frame twice, a property twice, wrong lengths, reversed "
                   "ranges and unknown objects; nothing changes (rules B19, B6)",
                   all(ok for ok, _ in results) and same_anim(now, after) and now["frame"] == after["frame"],
                   [t for ok, t in results if not ok][:4])

    def modes(self):
        mode = self.py("C.view_layer.objects.active = D.objects['Rig']\nbpy.ops.object.mode_set(mode='POSE')\nC.mode")
        r = self.tool("set_keyframes", {"keys": [{"object": "Rig", "path": 'pose.bones["hand.L"].location',
                                                  "frames": [5], "values": [[0, 0.5, 0]]}]})
        got = self.anim()
        curve = ((got["anim"]["Rig"] or {}).get("curves") or {}).get('pose.bones["hand.L"].location[1]')
        self.check("in Pose Mode set_keyframes keys a bone, Bezier without interpolation given (rule B19)",
                   mode == "POSE" and not r.get("isError") and got["mode"] == "POSE"
                   and near(curve, [[5.0, 0.5, "BEZIER"]]), [mode, curve])
        mode2 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.view_layer.objects.active = D.objects['Cube']\n"
                        "bpy.ops.object.mode_set(mode='EDIT')\nC.mode")
        refused = self.refused("set_keyframes", {"keys": [{"object": "Cube", "path": "location", "frames": [1],
                                                           "values": [[0, 0, 0]]}]}, "Object or Pose Mode",
                               code="failed")
        mode3 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode")
        self.check("in Edit Mode set_keyframes refuses with a clear reason (rule B19)",
                   mode2 == "EDIT_MESH" and refused[0] and mode3 == "OBJECT", [mode2, refused, mode3])

    def background_keys(self):
        self.py(SETUP_FACE)
        d = self.data("set_keyframes", {"timeline": {"fps": 25, "range": [0, 50], "frame": 25}, "interpolation": "constant",
                                        "keys": [{"object": "Cube", "path": "location", "frames": [0, 50],
                                                  "values": [[0, 0, 0], [0, 0, 5]]},
                                                 {"object": "Face", "path": SMILE, "frames": [0, 50], "values": [0, 1]}]})
        a = self.anim()
        cube = (a["anim"]["Cube"] or {}).get("curves", {})
        self.check("without a window set_keyframes keys and sets the timeline; constant keys hold their value "
                   "(rule B19)",
                   a["timeline"] == [25, 1.0, 0, 50] and a["frame"] == 25
                   and near(cube.get("location[2]"), [[0.0, 0.0, "CONSTANT"], [50.0, 5.0, "CONSTANT"]])
                   and near(a["values"]["cube"][2], 0) and near(a["values"]["smile"], 0)
                   and [r.get("keys") for r in d.get("keys", [])] == [6, 2], [a, d])


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item13-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}

    def window_run(self, version):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item13")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check(f"{label}: tools/list gives the Blender tools, set_keyframes among them (rule S9)",
                       names == [t["name"] for t in catalog.tools("blender")] and "set_keyframes" in names, names)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label)
            for name, fn in (("keyframes", t.keyframes), ("failed calls", t.failures), ("modes", t.modes)):
                t.group(name, fn)
            inst.trigger("stop")
            try:
                code = inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{label} quits; its quit.blend is in the run's temp folder", code is not None
                       and os.path.isfile(os.path.join(inst.folder, "temp", "quit.blend"))
                       and inst.presence() is None, f"exit {code}")
        finally:
            client.close()

    def background_phase(self, version):
        root = os.path.join(self.dir, "mailbox-background")
        inst = self.launch(version, f"background-{version}", root, background=True,
                           extra=["--command", "dbmcp", "--max-seconds", "45", "--allow-python"])
        if not self.ready(inst):
            return
        truth = inst.truth()
        client = Client(root, self.log(os.path.join(self.dir, "server-background.txt")), app="blender",
                        name="accept_item13")
        try:
            t = Tester(self, client, inst, f"background Blender {truth['version']}")
            t.group("background", t.background_keys)
        finally:
            client.close()
        try:
            code = inst.proc.wait(90)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"background Blender {version} stops after --max-seconds and removes its presence (rule B1)",
                   code == 0 and inst.presence() is None, f"exit {code}")

    def finish(self):
        with open(os.path.join(self.dir, "record.json"), "w", encoding="utf-8") as f:
            json.dump(self.record, f, ensure_ascii=False, indent=1, default=str)
        return super().finish()


def main(argv):
    only = {"window", "background"}
    versions = ["5.2", "5.3"]
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found")
        return 2
    run = Run()
    before_profile, before_quit = profile_snapshot(), item4b.stat_or_none(item4b.SYSTEM_QUIT)
    others = blender_pids()
    try:
        if "window" in only:
            for v in versions:  # one at a time
                run.window_run(v)
        if "background" in only:
            run.background_phase(versions[-1])
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  item4b.stat_or_none(item4b.SYSTEM_QUIT) == before_quit, item4b.SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
