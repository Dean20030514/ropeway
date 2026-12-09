# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5d acceptance, Blender side (protocol/SPEC.md rule B14, exchange format 0.10's animation).

usage: python -I tests/blender/accept_item5d.py [--package <pkg-anim folder>] [--versions 5.2,5.3] [--bridge <repo>]

Each version in turn, never two at once, as tests/blender/accept_item5b.py runs them (a window behind other windows,
tests/blender/item5a_scene.py installing this repository's extension and DazBlenderBridge's from --bridge into a
throwaway profile, --factory-startup, temporary BLENDER_USER_RESOURCES, TEMP/TMP and mailboxes in the run folder). The
package is a copy of pkg-anim of the newest Daz run of tests/daz/accept_item5c.py (or --package): Genesis 9 with the
animation Daz keyed over frames 0-29, imported with import_daz_package, which sets the scene to 30 fps, frames 0-29
and frame 12. Each Blender sends into its own temporary Daz content directory (<blender>/content, mapped nowhere):
  anim: export_to_daz with pose and animation: the result's animation and the manifest's timeline (30 fps, frames
      0-29, frame 12), one key per frame in the pose preset with the values Daz keyed in plan item 5c, the same files
      as DazBlenderBridge's own plan_export, valid for its validator (--strict); the scene (frame, timeline, pose,
      keys, data-block counts) as it was and no undo step;
  range: frame_start 5 and frame_end 14: the timeline from frame 5, ten frames, the same values as anim's frames 5-14;
  still: the pose without animation: no timeline, the values of anim's frame 12;
  refusals that write nothing: animation without pose, frame_start or frame_end without animation, an empty range,
      a negative frame, a fractional frame, animation for clothing.
What happened is read back with run_blender_python. Writes work/blender-runs/item5d-<time>/check.json, record.json and
handoff.json (the packages of the last version, for tests/daz/accept_item5d.py). Exit code 0 = every check passed.
"""

import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
import accept_item5a as item5a  # noqa: E402
import accept_item5b as item5b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from accept_item4b import diff, stat_or_none  # noqa: E402
from anim_preset import ROUND_TRIP, ROUND_TRIP_TOLERANCE, preset_series, read_preset  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

MESH, ARMATURE = item5b.MESH, item5b.ARMATURE
POSE_ANIM, POSE_RANGE, POSE_STILL = "McAnim", "McAnimRange", "McStill"
PACKAGE = [30, 1.0, 0, 29, 12]  # the 5c package's timeline as the import sets it: fps, fps_base, start, end, current
FPS, FIRST, COUNT, CURRENT = 30, 0, 30, 12
RANGE = (5, 14)


def bridge_format(repo):
    """The exchange format version DazBlenderBridge's Blender side writes (its dbb_format), not one pinned here."""
    with open(os.path.join(repo, "src", "dbb_format", "schema.py"), encoding="utf-8") as f:
        return re.search(r'^FORMAT_VERSION = "([^"]*)"$', f.read(), re.M).group(1)


# accept_item5b.py's state with the timeline and every action's keys (a count and a digest of frame=value per curve)
STATE5D = item5b.STATE + r'''
def _keys5d():
    out = {}
    for a in D.actions:
        vals = []
        for layer in a.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        vals += [f"{fc.data_path}[{fc.array_index}]@{k.co.x!r}={k.co.y!r}" for k in fc.keyframe_points]
        out[a.name] = [len(vals), _digest(vals)]
    return out

def _state5d():
    s = C.scene
    out = _state5b()
    out["timeline"] = [s.render.fps, round(s.render.fps_base, 6), s.frame_start, s.frame_end, s.frame_current,
                       s.frame_subframe, s.use_preview_range]
    out["keys"] = _keys5d()
    return out
'''


def newest_package():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-Item5c", "pkg-anim", "manifest.json")))
    return os.path.dirname(found[-1]) if found else None


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def pose_asset(manifest):
    return next((a for a in manifest.get("assets", []) if a.get("type") == "pose"), {})


class Tester(item5b.Tester):
    def __init__(self, run, client, inst, label, package):
        super().__init__(run, client, inst, label, package)
        self.series = None  # anim's preset: URL -> value per frame 0-29

    def state(self, undo=0, keep=False):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE5D + ("\n_keep()" if keep else "") + "\n_state5d()")

    def compare(self, planner, ours):
        """accept_item5b's comparison, with the timeline DazBlenderBridge's planner wrote into its manifest."""
        theirs = os.path.join(self.out, "direct-" + os.path.basename(ours))
        return self.py(item5b.COMPARE + "_before = _channels()\n" + planner.replace("@THEIRS@", repr(theirs)) +
                       f"\ndict(_compare(_files, _manifest, {ours!r}, {theirs!r}), "
                       "pose_drift=_drift(_before, _channels()), timeline=_manifest.get('timeline'))")

    def validate(self, folder):
        v = subprocess.run([sys.executable, "-I", os.path.join(self.run.bridge, "tools", "validate.py"), folder,
                            "--strict"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=300)
        return v.returncode, (v.stdout + v.stderr)[-800:]

    # ------------------------------------------------------------ the figure with Daz's animation

    def prepare(self):
        r = self.tool("import_daz_package", {"manifest": self.package}, timeout=240)
        if r.get("isError"):
            raise item5a.Problem(f"import_daz_package: {text_of(r)[:800]}")
        d = data_of(r)
        names = {row["name"]: row["type"] for row in d["objects"]}
        s = self.state()
        self.run.record[self.label + " prepare"] = {"animation": d.get("animation"), "timeline": s["timeline"]}
        self.check("Genesis 9 imported (import_daz_package) with the animation Daz keyed: the armature keyed, the "
                   "scene at 30 fps, frames 0-29, frame 12",
                   names.get(MESH) == "MESH" and names.get(ARMATURE) == "ARMATURE"
                   and (d.get("animation") or {}).get("keys", 0) > 0 and s["timeline"][:5] == PACKAGE,
                   {"animation": d.get("animation"), "timeline": s["timeline"]})

    # ------------------------------------------------------------ the exports

    def anim(self):
        s_before = self.state()
        self.tool("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]})
        s0, w0 = self.state(), self.written()
        d, seconds, seen = self.export({"object": MESH, "content_dir": self.content, "pose": True,
                                        "pose_name": POSE_ANIM, "animation": True})
        s1 = self.state()
        self.run.record[self.label + " anim"] = {"result": d, "seconds": seconds}
        manifest = read_json(d["manifest"])
        pose = pose_asset(manifest)
        timeline = {"fps": FPS, "start_frame": FIRST, "frame_count": COUNT, "current_frame": CURRENT}
        self.check("export_to_daz with animation sends the pose preset keyed at every frame, and the result and the "
                   "manifest give the timeline: 30 fps, frames 0-29, frame 12, the figure's own movement included "
                   "(rule B14; the exchange format DazBlenderBridge writes)",
                   d["kind"] == "figure" and [a["type"] for a in d["assets"]] == ["pose"] and d["files_written"] == 1
                   and str(d["assets"][0]["file"]).endswith(f"/Poses/DazBlenderBridge/{POSE_ANIM}.duf")
                   and d["animation"] == dict(timeline, figure=True) and manifest.get("timeline") == timeline
                   and manifest["format_version"] == d["format_version"] == bridge_format(self.run.bridge),
                   {k: d.get(k) for k in ("assets", "animation", "format_version", "warnings")}
                   | {"timeline": manifest.get("timeline")})
        series = self.series = preset_series(pose["path"], FPS, FIRST, COUNT)
        moving = [u for u, v in series.items() if len(set(v)) > 1]
        holes = [u for u, v in series.items() if None in v]
        back = {u: {f: [w, series.get(u, [None] * COUNT)[f]] for f, w in frames.items()}
                for u, frames in ROUND_TRIP.items()}
        wrong = {u: v for u, v in back.items()
                 if any(g is None or abs(g - w) > ROUND_TRIP_TOLERANCE for w, g in v.values())}
        self.run.record[self.label + " anim"]["preset"] = {"urls": len(series), "moving": len(moving),
                                                          "round_trip": back}
        self.check("the preset has a value at every frame for each of its channels, and those Daz keyed in plan "
                   "item 5c come back with Daz's values at their keys (rule B14)",
                   len(series) > 100 and len(moving) >= 4 and not holes and not wrong,
                   {"urls": len(series), "moving": len(moving), "holes": holes[:5], "wrong": wrong})
        self.check("the scene is as it was: the frame, the timeline, the pose, every key (rule B14)", s1 == s0,
                   diff(s0, s1)[:8])
        # run_blender_python pushes a step after its code: set_properties, s0 and s1 are the three after s_before
        undone = self.state(undo=3)
        self.check("and it adds no undo step: three undos reach the state before the last change (rule B14)",
                   undone == s_before, diff(s_before, undone)[:8])
        busy = [b for _, _, b in seen]
        self.check("an export that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; "
                   "not due for a shorter one)", True in busy or seconds < 5.5,
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})
        cmp = self.compare("_files, _manifest = sys.modules[_BRIDGE + '.exporter'].plan_export(C, D.objects[_MESH], " +
                           repr(self.content) + ", @THEIRS@, shape_keys=(), export_pose=True, pose_name='" +
                           POSE_ANIM + "', bake_detail=False, map_size=2048, report={}, animation=True)",
                           os.path.normpath(d["folder"]))
        self.check("the files and the timeline are what DazBlenderBridge's plan_export builds for the same call "
                   "(rule B14)", cmp["files"] == 1 and not cmp["wrong"] and cmp["assets_same"]
                   and cmp["timeline"] == timeline, cmp)
        code, out = self.validate(d["folder"])
        self.check("DazBlenderBridge's validator accepts the package (--strict)", code == 0, out)
        self.run.record[self.label + " anim"]["new_files"] = sorted(set(self.written()) - set(w0))[:10]
        self.packages["anim"] = d["manifest"]

    def frame_range(self):
        s0 = self.state()
        first, last = RANGE
        d, _, _ = self.export({"object": MESH, "content_dir": self.content, "pose": True, "pose_name": POSE_RANGE,
                               "animation": True, "frame_start": first, "frame_end": last,
                               "folder": os.path.join(self.out, "range")})
        s1 = self.state()
        self.run.record[self.label + " range"] = {"result": d}
        manifest = read_json(d["manifest"])
        pose = pose_asset(manifest)
        count = last - first + 1
        timeline = {"fps": FPS, "start_frame": first, "frame_count": count, "current_frame": CURRENT}
        series = preset_series(pose["path"], FPS, first, count)
        starts = {a["keys"][0][0] for a in read_preset(pose["path"])["scene"]["animations"]}
        full = self.series or {}
        off = [u for u in series if u not in full or any(
            g is None or abs(g - w) > 1e-6 for g, w in zip(series[u], full[u][first:last + 1]))]
        self.check("frame_start 5 and frame_end 14 send frames 5-14: the timeline from frame 5, ten frames, the keys "
                   "from frame 5 on, the values of the whole export's frames 5-14; the scene is as it was (rule B14)",
                   d["animation"] == dict(timeline, figure=True) and manifest.get("timeline") == timeline
                   and starts == {first / FPS} and full and not off and s1 == s0,
                   {"animation": d["animation"], "timeline": manifest.get("timeline"), "starts": sorted(starts),
                    "off": off[:5], "scene": diff(s0, s1)[:6]})
        self.packages["range"] = d["manifest"]

    def still(self):
        s0 = self.state()
        d, _, _ = self.export({"object": MESH, "content_dir": self.content, "pose": True, "pose_name": POSE_STILL,
                               "folder": os.path.join(self.out, "still")})
        s1 = self.state()
        self.run.record[self.label + " still"] = {"result": d}
        manifest = read_json(d["manifest"])
        pose = pose_asset(manifest)
        animations = read_preset(pose["path"])["scene"]["animations"]
        full = self.series or {}
        shared = [a for a in animations if a["url"] in full]
        off = [a["url"] for a in shared if abs(a["keys"][0][1] - full[a["url"]][CURRENT]) > 1e-4]
        self.check("without animation the preset holds the pose at the current frame (anim's frame 12), one key per "
                   "channel, and the manifest no timeline; the result's animation is null (rule B14; the negative "
                   "control of the exports above)",
                   d["animation"] is None and "timeline" not in manifest
                   and all(len(a["keys"]) == 1 for a in animations) and len(shared) > 100 and not off and s1 == s0,
                   {"animation": d["animation"], "timeline": manifest.get("timeline"), "shared": len(shared),
                    "off": off[:5], "scene": diff(s0, s1)[:6]})
        self.packages["still"] = d["manifest"]

    def refusals(self):
        out = lambda name: os.path.join(self.out, name)  # noqa: E731
        base = {"object": MESH, "content_dir": self.content}
        schema = "参数不对"  # the server checks the schema before Blender sees the call
        cases = [(dict(base, animation=True), ["give pose: true too"], "invalid_arguments"),
                 (dict(base, pose=True, frame_start=3), ["frame_start and frame_end apply only with animation"],
                  "invalid_arguments"),
                 (dict(base, pose=True, frame_end=3), ["frame_start and frame_end apply only with animation"],
                  "invalid_arguments"),
                 (dict(base, pose=True, animation=True, frame_start=20, frame_end=10, folder=out("empty")),
                  ["DazBlenderBridge refused", "is empty"], "invalid_arguments"),
                 (dict(base, pose=True, animation=True, frame_start=-1, folder=out("negative")),
                  ["'frame_start' must be at least 0"], schema),
                 (dict(base, pose=True, animation=True, frame_end=2.5, folder=out("fraction")),
                  ["'frame_end' must be a"], schema),
                 ({"object": "Cube", "figure": ARMATURE, "content_dir": self.content, "animation": True},
                  ["do not apply to clothing"], "invalid_arguments")]
        s0, w0 = self.state(), self.written()
        results = [self.refused(a, *w, code=c) for a, w, c in cases]
        s1 = self.state()
        self.check("animation without pose, frames without animation, an empty range and animation for clothing are "
                   "invalid_arguments, a negative or fractional frame the server's argument error, and nothing is "
                   "written (rule B14)",
                   all(ok for ok, _ in results) and self.written() == w0 and s1 == s0,
                   [[t for ok, t in results if not ok][:4], diff(s0, s1)[:6]])


class Run(item5b.Run):
    def __init__(self, bridge):  # noqa: the parent's would name the folder item5b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item5d-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}
        self.bridge = bridge
        self.handoff = None

    def window_run(self, version, package):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        self.record[label + " truth"] = truth
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item5d")
        try:
            tools = {t["name"]: t for t in client.call("tools/list")["result"]["tools"]}
            props = tools.get("export_to_daz", {}).get("inputSchema", {}).get("properties", {})
            self.check(f"{label}: tools/list offers export_to_daz with animation, frame_start and frame_end (rule S9)",
                       list(tools) == [t["name"] for t in catalog.tools("blender")]
                       and {"animation", "frame_start", "frame_end"} <= set(props), sorted(props))
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label, package)
            for name, step in (("prepare", t.prepare), ("anim", t.anim), ("range", t.frame_range),
                               ("still", t.still), ("refusals", t.refusals)):
                t.group(name, step)
            if len(t.packages) == 3:
                self.handoff = {"blender": truth["version"], "content_dir": t.content.replace("\\", "/"),
                                "daz_package": package.replace("\\", "/"), "packages": t.packages,
                                "expect": {"pose": POSE_ANIM, "fps": FPS, "frames": COUNT, "current": CURRENT,
                                           "range": list(RANGE)}}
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
    source = argv[argv.index("--package") + 1] if "--package" in argv else newest_package()
    bridge = argv[argv.index("--bridge") + 1] if "--bridge" in argv else os.path.join(os.path.dirname(ROOT),
                                                                                      "DazBlenderBridge")
    if not source or not os.path.isfile(os.path.join(source, "manifest.json")):
        print("no package: run tests/daz/accept_item5c.py first, or give --package <pkg-anim folder>")
        return 2
    if not os.path.isfile(os.path.join(bridge, "tools", "validate.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    run = Run(os.path.abspath(bridge))
    package = os.path.join(run.dir, "pkg-5c")
    shutil.copytree(os.path.abspath(source), package)
    run.record["package"] = {"source": os.path.abspath(source), "copy": package}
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
    if run.handoff:
        print("packages for tests/daz/accept_item5d.py:", os.path.join(run.dir, "handoff.json"))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
