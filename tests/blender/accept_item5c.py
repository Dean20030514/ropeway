# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5c acceptance, Blender side (protocol/SPEC.md rule B13, exchange format 0.10's animation).

usage: python -I tests/blender/accept_item5c.py [--package <pkg-anim folder>] [--versions 5.2,5.3] [--bridge <repo>]

Each version in turn, never two at once, as tests/blender/accept_item5a.py runs them (a window behind other windows,
tests/blender/item5a_scene.py installing this repository's extension and DazBlenderBridge's from --bridge into a
throwaway profile, --factory-startup, temporary BLENDER_USER_RESOURCES, TEMP/TMP and mailboxes in the run folder). The
packages are pkg-anim and pkg-still of the newest Daz run of tests/daz/accept_item5c.py, or --package (pkg-still next
to it). The scene's timeline is set to 24 fps, frames 1-250, frame 7 first. Through the server:
  default: the armature is keyed over the package's frames, the scene takes 30 fps, frames 0-29 and frame 12, the
      result gives the animation and the timeline changes, one undo takes it all back;
  set_timeline: false keeps the timeline and re-times the keys to 24 fps; animation: false keys nothing; the package
      without animation changes no timeline;
  an importer that fails after it changed the timeline (a planted failure) leaves the timeline as it was; the same
      failure with DazBlenderBridge's importer called directly leaves it changed (the negative control).
What happened is read back with run_blender_python. Writes work/blender-runs/item5c-<time>/check.json. Exit code 0 =
every check passed.
"""

import glob
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
import accept_item5a as item5a  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from accept_item4b import diff, stat_or_none  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

BRIDGE = item5a.BRIDGE
TIMELINE_KEYS = ("fps", "fps_base", "frame_start", "frame_end", "frame_current")
FIRST = [24, 1.0, 1, 250, 7]  # the scene's timeline before each import: fps, fps_base, start, end, current
PACKAGE = [30, 1.0, 0, 29, 12]  # what the package's timeline makes of it (tests/daz/check_item5c.py)

# STATE (accept_item5a) with the timeline and the keys: every action's keys, and the new armatures' first and last
STATE5C = item5a.STATE + r'''
def _keys(action):
    frames = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    frames += [k.co.x for k in fc.keyframe_points]
    return frames

def _state5c():
    s = C.scene
    out = _state()
    out["timeline"] = [s.render.fps, round(s.render.fps_base, 6), s.frame_start, s.frame_end, s.frame_current]
    out["actions"] = {a.name: len(_keys(a)) for a in D.actions}
    out["armature_keys"] = {}
    for o in s.objects:
        if o.type == "ARMATURE" and o.animation_data and o.animation_data.action:
            f = _keys(o.animation_data.action)
            out["armature_keys"][o.name] = [len(f), round(min(f), 4), round(max(f), 4)] if f else [0]
    return out
'''
SET_FIRST = ("s = C.scene\ns.render.fps, s.render.fps_base = 24, 1.0\ns.frame_start, s.frame_end = 1, 250\n"
             "s.frame_current = 7\n[s.render.fps, s.frame_start, s.frame_end, s.frame_current]")


def newest_packages():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-Item5c", "pkg-anim", "manifest.json")))
    return os.path.dirname(found[-1]) if found else None


class Tester(item5a.Tester):
    def __init__(self, run, client, inst, label, package):
        super().__init__(run, client, inst, label, package)
        self.still = os.path.join(os.path.dirname(package), "pkg-still")

    def state5c(self):
        return self.py(STATE5C + "\n_state5c()")

    def import_and_undo(self, arguments):
        """(state before, the result, state after, state after one undo); the timeline set to FIRST first."""
        self.py(SET_FIRST)
        s0 = self.state5c()
        r = self.tool("import_daz_package", arguments)
        if r.get("isError"):
            raise item5a.Problem(f"import_daz_package {arguments}: {text_of(r)[:800]}")
        after, back = self.py(STATE5C + "\n_a = _state5c()\nbpy.ops.ed.undo()\n[_a, _state5c()]")
        return s0, data_of(r), after, back

    def new_keys(self, before, after):
        return {k: v for k, v in after["actions"].items() if k not in before["actions"]}

    def default(self):
        s0, d, after, back = self.import_and_undo({"manifest": self.package})
        self.run.record[self.label + " default"] = {"result": d, "timeline": after["timeline"],
                                                   "armature_keys": after["armature_keys"]}
        anim = d.get("animation") or {}
        self.check("import_daz_package keys the package's animation and says so: 30 fps, 30 frames, frames 0 to 29, "
                   "its keys (rule B13)",
                   s0["timeline"] == FIRST and anim.get("fps") == 30 and anim.get("frames") == 30
                   and anim.get("first") == 0 and anim.get("last") == 29 and anim.get("keys", 0) > 0, anim)
        arm = list(after["armature_keys"].values())
        self.check("the figure's armature has keys from frame 0 to 29 (rule B13)",
                   len(arm) >= 1 and all(a[0] > 0 and a[1:] == [0, 29] for a in arm), after["armature_keys"])
        want = {k: [b, a] for k, b, a in zip(TIMELINE_KEYS, FIRST, PACKAGE) if b != a}
        got = {k: v for k, v in d["scene_changes"].items() if k in TIMELINE_KEYS}
        self.check("the scene takes the package's frame rate, frame range and current frame, and the result lists "
                   "them among the scene changes, before and after (rule B13)",
                   after["timeline"] == PACKAGE and got == want, {"timeline": after["timeline"], "changes": got})
        self.check("one undo takes the import back, the frame rate, frame range and current frame included "
                   "(rule B13)", back == s0, diff(s0, back)[:10])

    def keep_timeline(self):
        s0, d, after, back = self.import_and_undo({"manifest": self.package, "set_timeline": False})
        anim = d.get("animation") or {}
        arm = list(after["armature_keys"].values())
        last = round(29 * 24 / 30, 4)
        self.run.record[self.label + " set_timeline false"] = {"result": d, "armature_keys": after["armature_keys"]}
        self.check("set_timeline: false keeps the scene's timeline and re-times the keys to its 24 fps: frames 0 to "
                   f"{last} (rule B13)",
                   after["timeline"] == FIRST and not set(d["scene_changes"]) & set(TIMELINE_KEYS)
                   and anim.get("keys", 0) > 0 and abs(anim.get("last", 0) - last) < 1e-6 and arm
                   and all(a[0] > 0 and a[1] == 0 and abs(a[2] - last) < 1e-3 for a in arm),
                   {"timeline": after["timeline"], "changes": d["scene_changes"], "animation": anim,
                    "armature_keys": after["armature_keys"]})
        self.check("and one undo takes it back (rule B13)", back == s0, diff(s0, back)[:10])

    def no_animation(self):
        s0, d, after, back = self.import_and_undo({"manifest": self.package, "animation": False})
        self.check("animation: false keys nothing and keeps the timeline; the result's animation is null (rule B13; "
                   "the default import is the negative control)",
                   d["animation"] is None and after["timeline"] == FIRST and not self.new_keys(s0, after)
                   and not after["armature_keys"] and not set(d["scene_changes"]) & set(TIMELINE_KEYS),
                   {"animation": d["animation"], "timeline": after["timeline"], "new_actions": self.new_keys(s0, after),
                    "changes": d["scene_changes"]})
        self.check("and one undo takes it back (rule B13)", back == s0, diff(s0, back)[:10])
        s0, d, after, back = self.import_and_undo({"manifest": self.still})
        self.check("a package without animation keys nothing and keeps the timeline (rule B13)",
                   d["animation"] is None and after["timeline"] == FIRST and not self.new_keys(s0, after)
                   and back == s0, {"animation": d["animation"], "timeline": after["timeline"],
                                    "undo": diff(s0, back)[:6]})

    def failure(self):
        # planted: DazBlenderBridge's importer fails after it changed the timeline and keyed the armature
        planted = self.py(f"import sys\n_an = sys.modules['{BRIDGE}.animation']\n_an._dbmcp_saved = _an.key_objects\n"
                          "def _boom(*a, **k):\n    raise RuntimeError('planted failure')\n"
                          "_an.key_objects = _boom\nTrue")
        self.py(SET_FIRST)
        s1 = self.state5c()
        failed = self.refused({"manifest": self.package}, "planted failure", "nothing was changed", code="failed")
        s2 = self.state5c()
        self.check("an importer that fails after it changed the timeline leaves it as it was, and nothing else behind "
                   "(rule B13)", planted is True and failed[0] and s2 == s1 and s2["timeline"] == FIRST,
                   [failed[1], diff(s1, s2)[:8]])
        # negative control: the same failure with DazBlenderBridge's importer called directly
        direct = self.py(f"import sys\ntry:\n    sys.modules['{BRIDGE}.importer'].import_package({self.package!r}, C)\n"
                         "    _r = 'no failure'\nexcept Exception as e:\n    _r = str(e)\n"
                         "s = C.scene\n[_r, [s.render.fps, round(s.render.fps_base, 6), s.frame_start, s.frame_end, "
                         "s.frame_current]]")
        self.check("the same failure with DazBlenderBridge's importer called directly leaves the timeline changed "
                   "(the negative control: the tool is what puts it back)",
                   "planted failure" in direct[0] and direct[1] == PACKAGE, direct)
        self.py(f"import sys\n_an = sys.modules['{BRIDGE}.animation']\n_an.key_objects = _an._dbmcp_saved\n"
                "del _an._dbmcp_saved\nTrue")


class Run(item5a.Run):
    def __init__(self, bridge):  # noqa: the parent's would name the folder item5a
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item5c-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}
        self.bridge = bridge

    def window_run(self, version, package):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        self.record[label + " truth"] = truth
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item5c")
        try:
            tools = {t["name"]: t for t in client.call("tools/list")["result"]["tools"]}
            props = tools.get("import_daz_package", {}).get("inputSchema", {}).get("properties", {})
            self.check(f"{label}: tools/list offers import_daz_package with animation and set_timeline (rule S9)",
                       list(tools) == [t["name"] for t in catalog.tools("blender")]
                       and {"animation", "set_timeline"} <= set(props), sorted(props))
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label, package)
            t.group("default import", t.default)
            t.group("set_timeline false", t.keep_timeline)
            t.group("animation false and a package without it", t.no_animation)
            t.group("a failed import", t.failure)  # last: the direct call leaves its half-import behind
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


def main(argv):
    versions = ["5.2", "5.3"]
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    package = argv[argv.index("--package") + 1] if "--package" in argv else newest_packages()
    bridge = argv[argv.index("--bridge") + 1] if "--bridge" in argv else os.path.join(os.path.dirname(ROOT),
                                                                                      "DazBlenderBridge")
    if not package or not all(os.path.isfile(os.path.join(p, "manifest.json"))
                              for p in (package, os.path.join(os.path.dirname(package), "pkg-still"))):
        print("no packages: run tests/daz/accept_item5c.py first, or give --package <pkg-anim folder> (with pkg-still "
              "next to it)")
        return 2
    if not os.path.isfile(os.path.join(bridge, "tools", "build_blender_ext.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    package = os.path.abspath(package)
    run = Run(os.path.abspath(bridge))
    run.record["package"] = package
    print("package:", package, flush=True)
    before_profile, before_quit = profile_snapshot(), stat_or_none(item5a.SYSTEM_QUIT)
    others = blender_pids()
    try:
        for v in versions:  # one at a time
            run.window_run(v, package)
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  stat_or_none(item5a.SYSTEM_QUIT) == before_quit, item5a.SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
