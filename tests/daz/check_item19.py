# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19 acceptance, checks while Daz Studio runs (tools/daz_run.ps1 -Then, outside the MSIX package).

usage: python -I tests/daz/check_item19.py <run folder>

Daz Studio runs tests/daz/item19_scene.dsa with the repository's tool script (DBMCP_SCRIPTS) and DBB_SCRIPTS =
DazBlenderBridge's Daz scripts from its repository. This check starts one Blender per version in job.json (default 5.2
and 5.3), at the same time, each with a window opened behind other windows on the run's mailbox (<run>/dbmcp-mailbox),
running tests/blender/item5a_scene.py (this repository's extension and DazBlenderBridge's, assembled from its
repository, in a throwaway profile created before start, --factory-startup, its own TEMP/TMP and DBB_MAILBOX; the
isolation of tests/blender/accept_item5a.py), one Blender server per Blender (use_instance) and the Daz server, which
names each Blender by blender_pid. Content is read from the user's content library (Genesis 9 and DazBlenderBridge's
sim_g9.dsa shirt, the dForce "LVA Shirt"), never written there; every package goes into the run folder. Then:
  a. attaching (rules D11, B13, S18): Genesis 9 alone goes to each Blender with send_to_blender; the shirt is loaded
     fitted to it and goes alone (export.nodes = [the shirt]; to the last Blender as the selection, without nodes):
     without_figure names the shirt and Genesis 9 (export_to_blender's next, called directly, says it attaches only
     to a Genesis 9 already imported), the import's shirt row has attached_to naming the mesh and armature the first
     send made, Blender has no second armature, both sides give the repository's DazBlenderBridge version (0.2.0 or
     later) and the send no note; two undos in Blender take both imports back;
  b. not attachable (rule B13): the shirt sent alone again into that Blender, now without Genesis 9: it comes in on
     its own, without attached_to, with DazBlenderBridge's warning (recorded); one undo takes it back;
  c. simulation (rule D11): sim_g9.dsa's gentle motion keyed on Genesis 9 (30 fps), dForce over a play range of 30
     frames; export_to_blender (and send_to_blender) with simulation but no animation is invalid_arguments and writes
     nothing; send_to_blender with animation and simulation: animation.caches >= 1 and the shirt's cache in the
     package, the shirt plays it in Blender (Mesh Cache first, armature off) with Daz Studio's simulated shape at two
     frames within 0.001 cm and away from its rest shape (as DazBlenderBridge's tests/blender/check_sim_g9.py
     checks); Daz Studio's keys, time, undo history and simulation are as they were;
  d. the user's Blender profile folder and the system temp folder's quit.blend are as they were; Blenders and Daz
     Studios this run did not start are listed before and after: a change there (other sessions) is a note, not a
     failure. The driver checks the content libraries and the Daz profile after Daz closed.
Writes check.json (checks, notes, record) into the run folder and prints one line per check. Exit code 0 = every
check passed.
"""

import json
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item5a as base  # noqa: E402  (puts src/ and tests/ on the path)
from check_item5a import ROOT, Stop  # noqa: E402
import check_item12 as item12  # noqa: E402  (puts tests/blender first: its accept_item5a is the Blender one)

item3, item5a = item12.item3, item12.item5a
diff, stat_or_none = item12.diff, item12.stat_or_none
Client, data_of, text_of = item12.Client, item12.data_of, item12.text_of

FIGURE_NODE = "Genesis9"
# DazBlenderBridge's tests/daz/sim_g9.dsa: the dForce LVA Shirt of "dForce Leather Viking Armor for Genesis 9"
SHIRT = "/People/Genesis 9/Clothing/Daz Originals/dForce Leather Viking Armor for Genesis 9/LVA Shirt.duf"
BRIDGE_LEAST = (0, 2, 0)  # plan item 18: both sides refuse an older DazBlenderBridge
JOB_WAITS = 12  # wait_for_job calls at most for one call answered 'running' (rule S17), 45 s each
PLAY_LAST = 29  # the play range 0-29: sim_g9.dsa's first 30 frames
SIM_FRAMES = PLAY_LAST + 1
CURRENT = 10
PROBE = 20  # the shirt read here before and after the exports: the simulation kept
TRUTH_FRAMES = [15, PLAY_LAST]
TOL_CM = 1e-3  # check_sim_g9.py's tolerance
MOVED_CM = 0.5  # the cached shirt at the last frame is at least this far from its rest shape somewhere
# steps the later ones cannot do without: a failure there stops the run; in any other step it is recorded and the next
# step runs (the simulation part does not need the attaching part to pass)
ESSENTIAL = {"start", "load_figure", "load_shirt", "simulate"}

# In Blender: the shirt's modifiers, the scene's other objects with a Mesh Cache, and at each (frame, file) the
# evaluated shirt without subdivision, world space in Daz cm (DazBlenderBridge's axes, as its _checks.py), written to
# the file, and how far (cm) its evaluated vertices are from the mesh's rest coordinates. The frame and the
# subdivision switches are put back.
SIM_EVAL = r'''
import importlib, json
_axes = importlib.import_module("bl_ext.user_default.dbb_bridge.dbb_format.axes")
_o = D.objects[@OBJECT@]
_s = C.scene
_was = _s.frame_current
_out = {"modifiers": [[m.name, m.type, m.show_viewport, m.show_render] for m in _o.modifiers],
        "others_with_cache": [o.name for o in _s.objects
                              if o is not _o and any(m.type == "MESH_CACHE" for m in o.modifiers)],
        "vertices": len(_o.data.vertices), "frames": {}}
_rest = [tuple(v.co) for v in _o.data.vertices]
_sub = [m for m in _o.modifiers if m.type == "SUBSURF" and m.show_viewport]
for _m in _sub:
    _m.show_viewport = False
try:
    for _f, _path in @FRAMES@:
        _s.frame_set(_f)
        C.view_layer.update()
        _ev = _o.evaluated_get(C.evaluated_depsgraph_get())
        _me = _ev.to_mesh()
        try:
            _mw = _ev.matrix_world
            _flat = [round(c, 6) for v in _me.vertices for c in _axes.point_to_daz(tuple(_mw @ v.co))]
            _moved = max((max(abs(a - b) for a, b in zip(v.co, r)) for v, r in zip(_me.vertices, _rest)), default=0.0)
            _n = len(_me.vertices)
        finally:
            _ev.to_mesh_clear()
        with open(_path, "w", encoding="ascii") as _fh:
            json.dump(_flat, _fh)
        _out["frames"][str(_f)] = {"vertices": _n, "moved_from_rest_cm": _moved / _axes.DAZ_TO_BLENDER_SCALE}
finally:
    for _m in _sub:
        _m.show_viewport = True
    _s.frame_set(_was)
_out
'''


def version_numbers(text):
    """'0.2.0' -> (0, 2, 0) (missing parts 0); None for anything else."""
    m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", str(text or ""))
    return tuple(int(x or 0) for x in m.groups()) if m else None


def bridge_versions(repo):
    """The version DazBlenderBridge's repository names on each side."""
    out = {}
    for rel, pattern in (("daz/Scripts/DazBlenderBridge/dbb_export.js", r'^const PLUGIN_VERSION = "([^"]+)";'),
                         ("blender/dbb_bridge/exporter.py", r'^PLUGIN_VERSION = "([^"]+)"')):
        try:
            with open(os.path.join(repo, *rel.split("/")), encoding="utf-8") as f:
                found = re.search(pattern, f.read(), re.M)
        except OSError:
            found = None
        out[rel] = found.group(1) if found else None
    return out


def daz_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DAZStudio.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.lower().startswith('"dazstudio.exe"')}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def max_error(a, b):
    """Largest coordinate difference of two flat [x, y, z, ...] lists; infinite when their lengths differ."""
    if len(a) != len(b):
        return float("inf")
    return max((abs(x - y) for x, y in zip(a, b)), default=0.0)


def package_record(folder, oid):
    """The object record `oid` of a package, or None."""
    manifest = load(os.path.join(folder, "manifest.json"))
    for entry in manifest.get("objects", []):
        if entry.get("id") == oid:
            return load(os.path.join(folder, *entry["file"].split("/")))
    return None


def package_cache(folder, oid):
    """The vertex cache of object `oid` as the package holds it: its record and the file's size against PC2's."""
    rec = package_record(folder, oid) or {}
    cache = rec.get("cache")
    if not cache:
        return {"cache": None}
    path = os.path.join(folder, *cache["file"].split("/"))
    return {"cache": cache, "bytes": os.path.getsize(path) if os.path.isfile(path) else None,
            "expected_bytes": 32 + 12 * cache["vertex_count"] * cache["frame_count"]}


class Side:
    """One Blender of this check: its instance, its own Blender server (use_instance) and item 5a's Tester."""

    def __init__(self, inst, client, label):
        self.inst, self.client, self.label = inst, client, label
        self.version = inst.version
        self.b = None
        self.s_empty = self.g9_mesh = self.g9_arm = None


class Check(base.Check):
    def __init__(self, run):
        super().__init__(run)
        self.versions = self.job.get("versions") or ["5.2", "5.3"]
        self.bridge_repo = self.job["bridgeRepo"]
        self.blender = item12.Blender(os.path.join(run, "blender"), self.bridge_repo, self.check)
        self.sides = []
        self.notes = []
        self.shirt = self.shirt_pid = self.g9 = self.expected = None
        self.timed_out = False
        self.before = {"profile": item3.profile_snapshot(), "quit": stat_or_none(item5a.SYSTEM_QUIT),
                       "blenders": item3.blender_pids(), "dazes": daz_pids() - {self.pid}}

    def watchdog(self, seconds):
        """Before daz_run.ps1 kills this check (-ThenTimeoutSec), stop the Blenders it started, so none is left
        running; the call waiting on one then fails and the check writes its record."""
        def fire():
            self.timed_out = True
            print(f"FAIL the check ran past {seconds} s: stopping the Blenders it started", flush=True)
            for p in self.blender.procs:
                if p.poll() is None:
                    p.kill()
        self.timed_out = False
        timer = threading.Timer(seconds, fire)
        timer.daemon = True
        timer.start()
        return timer

    def note(self, text):
        """What this run saw but did not cause (other sessions' processes): listed, never a failure."""
        self.notes.append(text)
        print("note " + text, flush=True)

    def daz(self, op, timeout=120, **fields):
        """What Daz Studio reads or does itself (item19_scene.dsa); `timeout` for the answer, in seconds."""
        self.n += 1
        tmp = os.path.join(self.run, f"cmd-{self.n}.tmp")
        with open(tmp, "w", encoding="ascii") as f:
            json.dump(dict(fields, op=op), f)
        os.replace(tmp, os.path.join(self.run, f"cmd-{self.n}.json"))
        path = os.path.join(self.run, f"ack-{self.n}.json")

        def answer():
            try:
                with open(path, encoding="utf-8") as f:
                    return json.load(f)
            except (OSError, ValueError):
                return None
        got = self.wait_until(answer, timeout, 0.25)
        if not got:
            raise Stop(f"the scene script did not answer cmd-{self.n} ({op}) in {timeout} s")
        if not got["ok"]:
            raise Stop(f"the scene script failed on cmd-{self.n} ({op}): {got['error']}")
        return got["value"]

    def long(self, client, name, args, server):
        """(result, data or None, text, seconds) of a call; one answered 'running' is waited for with wait_for_job
        (rule S17)."""
        r, seconds = client.tool(name, args, timeout=120)
        waits = 0
        while not r.get("isError") and waits < JOB_WAITS:
            try:
                running = json.loads(text_of(r))
            except ValueError:
                break
            if not (isinstance(running, dict) and running.get("status") == "running" and running.get("job")):
                break
            r, s = client.tool("wait_for_job", {"job": running["job"]}, timeout=90)
            seconds, waits = seconds + s, waits + 1
        text = text_of(r)
        self.record["calls"].append({"server": server, "tool": name, "args": args, "error": r.get("isError"),
                                     "seconds": round(seconds, 1), "job_waits": waits, "text": text[:400]})
        data = None
        if not r.get("isError"):
            try:
                data = data_of(r)
            except ValueError:
                pass
        return r, data, text, seconds

    def folder(self, name):
        return os.path.join(self.run, name).replace("\\", "/")

    def send(self, side, export, tag):
        """send_to_blender to `side`'s Blender; (result data or None, text)."""
        _, d, text, seconds = self.long(self.client, "send_to_blender",
                                        {"export": export, "blender_pid": side.inst.pid}, "daz")
        self.record.setdefault("sends", {})[f"{tag}, {side.label}"] = {"seconds": round(seconds, 1),
                                                                       "result": d or text[:1500]}
        return d, text

    def sent(self, side, d, text, what):
        """The checks every send of this run has: one call, both steps' results, the Blender asked for; the same
        DazBlenderBridge version on both sides and so no note."""
        self.must(f"{side.label}: send_to_blender sends {what} in one call to the Blender blender_pid names "
                  "(rules S18, S11)", isinstance(d, dict) and isinstance(d.get("export"), dict)
                  and isinstance(d.get("import"), dict) and d.get("blender_pid") == side.inst.pid, d or text[:800])
        e, i = d["export"], d["import"]
        self.check(f"{side.label}: {what}: both sides report the repository's DazBlenderBridge {self.expected}, and "
                   "the send gives no note (rule S18)",
                   e.get("bridge_version") == self.expected and i.get("bridge_version") == self.expected
                   and "note" not in d and set(d) == {"export", "import", "blender_pid"},
                   {"export": e.get("bridge_version"), "import": i.get("bridge_version"), "note": d.get("note"),
                    "keys": sorted(d)})
        return e, i

    def shirt_id_in(self, export):
        """The shirt's package id in an export's objects (the id the shirt-alone export gave it, else by label)."""
        ids = [o["id"] for o in export.get("objects") or []]
        if self.shirt_pid in ids:
            return self.shirt_pid
        found = [o["id"] for o in export.get("objects") or [] if "shirt" in str(o.get("label", "")).lower()]
        return found[0] if len(found) == 1 else None

    # ------------------------------------------------------------ steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("Daz Studio listens; its presence lists the app tools (rule D1)",
                  p and p["tools"] == base.APP_TOOLS, p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))
        names = [t["name"] for t in self.client.call("tools/list")["result"]["tools"]]
        self.check("the daz server offers export_to_blender and send_to_blender (rule S9)",
                   "export_to_blender" in names and "send_to_blender" in names, names)
        _, info, text, _ = self.tool("get_app_info")
        self.record["app_info"] = info or text[:500]
        self.record["content_dirs"] = (info or {}).get("content_directories") or []
        self.must("get_app_info lists the content directories (rule S15; the driver checks nothing was written there)",
                  self.record["content_dirs"], text[:300])
        repo = bridge_versions(self.bridge_repo)
        self.record["bridge_repo_versions"] = repo
        self.expected = repo["daz/Scripts/DazBlenderBridge/dbb_export.js"]
        self.must("DazBlenderBridge's repository names one version on both sides, 0.2.0 or later (plan item 18)",
                  len(set(repo.values())) == 1 and (version_numbers(self.expected) or ()) >= BRIDGE_LEAST, repo)

        insts = [self.blender.launch(v, f"window-{v}", self.root, place=k) for k, v in enumerate(self.versions)]
        ready = [self.blender.ready(inst) for inst in insts]
        if not all(ready):
            raise Stop("a Blender did not start")
        for inst in insts:
            truth = inst.truth()
            label = f"Blender {truth['version']}"
            client = Client(self.root, open(os.path.join(self.run, f"server-blender-{inst.version}-stderr.txt"), "ab"),
                            app="blender", name=f"check_item19-{inst.version}")
            side = Side(inst, client, label)
            self.sides.append(side)
            r, _ = client.tool("use_instance", {"pid": inst.pid})
            self.must(f"{label}: its own blender server picks it with use_instance (rule S11)", not r.get("isError"),
                      text_of(r)[:300])
            self.check(f"{label}: DazBlenderBridge's extension in its throwaway profile is the repository's version",
                       truth.get("bridge_version") == self.expected, truth)
            inst.trigger("allow-python")
            self.must(f"{label}: the sidebar switch turns Python on in Blender for the checks",
                      self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10))
            side.b = item5a.Tester(self.blender, client, inst, label, self.run)
        self.record["blenders"] = {s.label: {"pid": s.inst.pid, "folder": s.inst.folder} for s in self.sides}

    def load_figure(self):
        _, d, text, _ = self.tool("load_content", {"path": base.FIGURE}, timeout=180)
        added = (d or {}).get("added") or []
        self.must("load_content: Genesis 9 alone", [a["path"] for a in added] == [FIGURE_NODE], d or text)
        self.g9 = added[0]["id"]

    def each(self, step, fn):
        """fn(k, side) for every Blender in turn; a failure in one is recorded and the next Blender still runs."""
        for k, side in enumerate(self.sides):
            try:
                fn(k, side)
            except Exception as e:  # Stop included: the failed check itself is already recorded
                what = str(e) if isinstance(e, Stop) else f"{type(e).__name__}: {e}"
                self.check(f"{side.label}: {step}: the rest of it skipped", False, what)

    def send_figure(self):
        """a: Genesis 9 alone to each Blender."""
        def one(_, side):
            side.s_empty = side.b.state()  # the last run_blender_python step before the two imports undone in attach
            d, text = self.send(side, {"nodes": [FIGURE_NODE], "folder": self.folder(f"pkg-g9-{side.version}")},
                                "Genesis 9")
            e, i = self.sent(side, d, text, "Genesis 9 alone")
            rows = i.get("objects") or []
            g9_pid = next((o["id"] for o in e.get("objects") or [] if o["id"] == FIGURE_NODE), None)
            arms = [r["name"] for r in rows if r["type"] == "ARMATURE"]
            meshes = [r["name"] for r in rows if r["type"] == "MESH" and r.get("package_id") == g9_pid]
            self.must(f"{side.label}: Genesis 9 came in with one armature and its mesh (rule B13)",
                      g9_pid and len(arms) == 1 and len(meshes) == 1,
                      {"package_ids": [o["id"] for o in e.get("objects") or []], "armatures": arms, "meshes": meshes})
            side.g9_arm, side.g9_mesh = arms[0], meshes[0]
            self.check(f"{side.label}: a figure sent with what is fitted to it lists nothing in without_figure and "
                       "nothing in its import is attached (rules D11, B13; the control for the shirt's send)",
                       e.get("without_figure") == [] and not [r for r in rows if "attached_to" in r],
                       {"without_figure": e.get("without_figure"),
                        "attached": [r["name"] for r in rows if "attached_to" in r]})
        self.each("sending Genesis 9", one)

    def load_shirt(self):
        _, d, text, _ = self.tool("load_content", {"path": SHIRT, "target": FIGURE_NODE}, timeout=180)
        added = (d or {}).get("added") or []
        shirts = [a for a in added if "shirt" in str(a.get("label", "")).lower()]
        self.must("load_content: the dForce LVA Shirt (sim_g9.dsa's), fitted to Genesis 9",
                  len(shirts) == 1 and shirts[0].get("fitted_to") == FIGURE_NODE, d or text)
        self.shirt = shirts[0]
        self.record["shirt"] = self.shirt

    def export_shirt_alone(self):
        """a: export_to_blender itself, for its next (a send leaves it out)."""
        folder = self.folder("pkg-shirt-direct")
        _, d, text, _ = self.tool("export_to_blender", {"nodes": [self.shirt["path"]], "folder": folder}, timeout=120)
        self.record["shirt_direct"] = d or text[:800]
        self.must("export_to_blender writes the shirt given alone (rule D11)",
                  d and os.path.isfile(d.get("manifest", "")) and d.get("objects_total") == 1, d or text[:800])
        self.shirt_pid = d["objects"][0]["id"]
        want = [{"node": self.shirt["path"], "figure": FIGURE_NODE}]
        self.check("export_to_blender: the shirt given without its figure goes alone, listed in without_figure with "
                   "Genesis 9; next says it attaches only to a Genesis 9 already imported in Blender (rule D11)",
                   d.get("without_figure") == want and "already imported" in d.get("next", ""),
                   {"without_figure": d.get("without_figure"), "next": d.get("next")})
        rec = package_record(folder, self.shirt_pid) or {}
        fitted = rec.get("fitted_to") or {}
        self.check("DazBlenderBridge wrote fitted_to naming Genesis 9 into the shirt's record (its plan item 12.4)",
                   fitted.get("name") == FIGURE_NODE,
                   {"name": fitted.get("name"), "label": fitted.get("label"), "keys": sorted(fitted)[:12]})

    def attach(self):
        """a: the shirt alone to each Blender, which has the Genesis 9 send_figure sent; the last Blender gets it as
        Daz Studio's selection (no nodes), as a user would send it."""
        want = [{"node": self.shirt["path"], "figure": FIGURE_NODE}]

        def one(k, side):
            self.must(f"{side.label}: Genesis 9 is there from its own send", side.g9_arm and side.g9_mesh,
                      [side.g9_mesh, side.g9_arm])
            selected = len(self.sides) > 1 and k == len(self.sides) - 1
            export = {"folder": self.folder(f"pkg-shirt-{side.version}")}
            if selected:
                picked = self.daz("select", ids=[self.shirt["id"]])
                self.must("Daz Studio: only the shirt selected", picked == [self.shirt["path"]], picked)
            else:
                export["nodes"] = [self.shirt["path"]]
            how = "the shirt alone" + (" (selected in Daz Studio, no nodes)" if selected else " (export.nodes)")
            d, text = self.send(side, export, "shirt to attach")
            e, i = self.sent(side, d, text, how)
            rows = i.get("objects") or []
            shirts = [r for r in rows if r["type"] == "MESH" and r.get("package_id") == self.shirt_pid]
            self.check(f"{side.label}: {how}: without_figure names the shirt and Genesis 9 (rule D11)",
                       e.get("without_figure") == want and e.get("objects_total") == 1,
                       {"without_figure": e.get("without_figure"), "objects_total": e.get("objects_total")})
            self.check(f"{side.label}: the shirt is attached to the Genesis 9 the first send made: its row's "
                       "attached_to names that mesh and armature (rule B13)",
                       len(shirts) == 1 and shirts[0].get("attached_to") == {"figure": side.g9_mesh,
                                                                             "armature": side.g9_arm},
                       {"rows": [{k2: r.get(k2) for k2 in ("name", "type", "package_id", "parent", "attached_to")}
                                 for r in rows][:8], "want": {"figure": side.g9_mesh, "armature": side.g9_arm},
                        "warnings": i.get("warnings")})
            after, back = side.b.after_undo(2)
            arms = sorted(n for n, o in after["objects"].items() if o["type"] == "ARMATURE")
            parent = after["objects"].get(shirts[0]["name"], {}).get("parent") if shirts else None
            self.check(f"{side.label}: no second armature: Genesis 9's is the only one in Blender, the shirt is "
                       "parented to it and the import made none (rule B13)",
                       arms == [side.g9_arm] and parent == side.g9_arm
                       and not [r for r in rows if r["type"] == "ARMATURE"],
                       {"armatures": arms, "shirt_parent": parent})
            self.check(f"{side.label}: two undos in Blender take the shirt and Genesis 9 back (rule B13)",
                       back == side.s_empty, diff(side.s_empty, back)[:10])
        self.each("attaching the shirt", one)

    def not_attachable(self):
        """b: the shirt alone into each Blender, which no longer has Genesis 9 (attach undid it)."""
        self.record["not_attachable"] = {}

        def one(_, side):
            b0 = side.b.state()
            arms = sorted(n for n, o in b0["objects"].items() if o["type"] == "ARMATURE")
            self.must(f"{side.label}: the scene has no armature left from attaching (two undos)", not arms, arms)
            d, text = self.send(side, {"nodes": [self.shirt["path"]],
                                       "folder": self.folder(f"pkg-shirt-alone-{side.version}")}, "shirt, no figure")
            e, i = self.sent(side, d, text, "the shirt alone into a scene without Genesis 9")
            rows = i.get("objects") or []
            shirts = [r for r in rows if r["type"] == "MESH" and r.get("package_id") == self.shirt_pid]
            warned = [w for w in i.get("warnings") or [] if "imported on its own, not attached" in w]
            after, back = side.b.after_undo(1)
            self.record["not_attachable"][side.label] = {
                "rows": [{k: r.get(k) for k in ("name", "type", "package_id", "parent", "attached_to", "modifiers")}
                         for r in rows][:10], "warnings": i.get("warnings"),
                "armatures": sorted(n for n, o in after["objects"].items() if o["type"] == "ARMATURE"),
                "without_figure": e.get("without_figure")}
            self.check(f"{side.label}: without Genesis 9 in Blender the shirt comes in on its own: no attached_to, "
                       "DazBlenderBridge's warning (rule B13)",
                       len(shirts) == 1 and "attached_to" not in shirts[0] and warned,
                       {"shirt_rows": len(shirts), "warned": warned[:2],
                        "attached_to": shirts[0].get("attached_to") if shirts else None})
            self.check(f"{side.label}: one undo takes that import back (rule B13)", back == b0, diff(b0, back)[:10])
        self.each("the shirt where it cannot attach", one)

    def simulate(self):
        """c: sim_g9.dsa's motion and dForce over the play range."""
        m = self.daz("motion", id=self.g9, play_last=PLAY_LAST, current=CURRENT)
        seconds = int(self.job.get("simulateSeconds", 900))
        t = time.monotonic()
        s = self.daz("simulate", timeout=seconds + 120, seconds=seconds)
        self.record["motion"], self.record["simulate"] = m, dict(s, wall_seconds=round(time.monotonic() - t, 1))
        self.must(f"Daz Studio: dForce simulated the play range (frames 0-{PLAY_LAST} of sim_g9.dsa's gentle motion) "
                  "and finished", s["finished"] and (s["by_text"] or len(s["items"]) == 3), s)

    def refuse_simulation_alone(self):
        """c: simulation without animation is refused before anything is written."""
        before = self.daz("state")
        wrong = []
        for k, extra in enumerate(({}, {"animation": False})):
            folder = self.folder(f"pkg-refused-{k + 1}")
            r, _, text, _ = self.tool("export_to_blender", dict(extra, nodes=[FIGURE_NODE], simulation=True,
                                                                folder=folder))
            if not (r["isError"] and "invalid_arguments" in text and "simulation needs animation" in text
                    and not os.path.exists(folder)):
                wrong.append({"args": extra, "got": text[:300], "written": os.path.exists(folder)})
        side = self.sides[0]
        b0 = side.b.state()
        folder = self.folder("pkg-refused-send")
        r, _, text, _ = self.long(self.client, "send_to_blender", {
            "export": {"nodes": [FIGURE_NODE], "simulation": True, "folder": folder}, "blender_pid": side.inst.pid},
            "daz")
        b1 = side.b.state()
        after = self.daz("state")
        self.check("export_to_blender with simulation but without animation is invalid_arguments and writes nothing; "
                   f"send_to_blender with it sends nothing to {side.label} (rule D11; the sends below are the "
                   "negative control)",
                   not wrong and r.get("isError") and "simulation needs animation" in text
                   and not os.path.exists(folder) and b1 == b0 and after["undo_caption"] == before["undo_caption"],
                   {"wrong": wrong, "send": text[:300], "blender": diff(b0, b1)[:5],
                    "undo": [before["undo_caption"], after["undo_caption"]]})

    def send_simulation(self):
        """c: Genesis 9 with the simulated shirt, animation and simulation, to each Blender."""
        s0, keys0 = self.daz("state"), self.daz("keys", id=self.g9)
        probe0 = self.daz("cached", id=self.shirt["id"], frames=[PROBE], tag="probe-before")
        truth = self.daz("cached", id=self.shirt["id"], frames=TRUTH_FRAMES, tag="truth")
        self.record["daz_before_sends"] = {"keyed": keys0["count"], "time": keys0["time"], "play": keys0["play"],
                                           "anim": keys0["anim"], "truth": truth["rows"], "probe": probe0["rows"]}
        self.must("Daz Studio's cached geometry of the shirt has its base vertex count at the frames compared",
                  all(r["file"] for r in truth["rows"] + probe0["rows"]), truth["rows"] + probe0["rows"])
        self.record["simulation"] = {}

        def one(_, side):
            folder = self.folder(f"pkg-sim-{side.version}")
            d, text = self.send(side, {"nodes": [FIGURE_NODE], "animation": True, "simulation": True,
                                       "folder": folder}, "simulation")
            e, i = self.sent(side, d, text, "Genesis 9 with the simulated shirt, animation and simulation")
            anim = e.get("animation") or {}
            sid = self.shirt_id_in(e)
            cache = package_cache(folder, sid) if sid else {"cache": None}
            lost = [w for w in e.get("warnings") or [] if "simulation results not exported" in w]
            self.record["simulation"][side.label] = {"export_animation": anim, "shirt_id": sid, "package_cache": cache,
                                                     "export_warnings": e.get("warnings")}
            self.check(f"{side.label}: the export carries the simulation: animation.caches >= 1 over the "
                       f"{SIM_FRAMES} frames of the play range, the shirt's vertex cache in the package, no "
                       "'simulation results not exported' warning (rule D11)",
                       anim.get("caches", 0) >= 1 and anim.get("frames") == SIM_FRAMES and cache.get("cache")
                       and cache["cache"].get("frame_count") == SIM_FRAMES
                       and cache.get("bytes") == cache.get("expected_bytes") and not lost,
                       {"animation": anim, "cache": cache, "lost": lost})
            ia = i.get("animation") or {}
            shirts = [r for r in i.get("objects") or [] if r["type"] == "MESH" and r.get("package_id") == sid]
            name = shirts[0]["name"] if len(shirts) == 1 else None
            played = [c.get("object") for c in ia.get("caches") or []]
            self.check(f"{side.label}: the import plays the shirt's vertex cache: listed in its animation.caches, a "
                       "Mesh Cache modifier first on the shirt (rule B13)",
                       name and name in played and (shirts[0].get("modifiers") or [None])[0] == "MESH_CACHE",
                       {"shirt": name, "played": played, "modifiers": shirts[0].get("modifiers") if shirts else None,
                        "animation": {k: ia.get(k) for k in ("fps", "frames", "first", "last")}})
            if name:
                self.compare_cache(side, name, truth["rows"], ia)
        self.each("sending the simulation", one)
        s1, keys1 = self.daz("state"), self.daz("keys", id=self.g9)
        probe1 = self.daz("cached", id=self.shirt["id"], frames=[PROBE], tag="probe-after")
        same = None
        if probe0["rows"][0]["file"] and probe1["rows"][0]["file"]:
            same = load(os.path.join(self.run, probe0["rows"][0]["file"])) == \
                load(os.path.join(self.run, probe1["rows"][0]["file"]))
        changed = sorted(k for k in set(keys0["keyed"]) | set(keys1["keyed"])
                         if keys0["keyed"].get(k) != keys1["keyed"].get(k))
        self.check("in Daz Studio the exports left every key, the current time, the undo history and the simulated "
                   "shirt as they were (rule D11)",
                   not changed and keys1["time"] == keys0["time"] and s1["undo_caption"] == s0["undo_caption"]
                   and same is True,
                   {"changed_keys": changed[:10], "time": [keys0["time"], keys1["time"]],
                    "undo": [s0["undo_caption"], s1["undo_caption"]], "shirt_at_probe_same": same})

    def compare_cache(self, side, name, truth_rows, animation):
        """c: the shirt in Blender against Daz Studio's cached geometry (DazBlenderBridge's check_sim_g9.py)."""
        first = int(animation.get("first") or 0)  # Blender frame of package frame 0 (set_timeline: the same)
        pairs = [[first + r["frame"], os.path.join(side.inst.folder, f"eval-{r['frame']}.json")] for r in truth_rows]
        got = side.b.py(SIM_EVAL.replace("@OBJECT@", repr(name)).replace("@FRAMES@", repr(pairs)))
        errors = {}
        for row, (_, path) in zip(truth_rows, pairs):
            errors[row["frame"]] = max_error(load(path), load(os.path.join(self.run, row["file"])))
        mods = got["modifiers"]
        armature_off = all(not m[2] and not m[3] for m in mods if m[1] == "ARMATURE")
        moved = got["frames"].get(str(first + PLAY_LAST), {}).get("moved_from_rest_cm", 0.0)
        self.record["simulation"][side.label].update(blender=got, errors_cm=errors)
        self.check(f"{side.label}: the shirt plays its cache (Mesh Cache first, its armature off, no other object with "
                   f"one) with Daz Studio's simulated shape at frames {TRUTH_FRAMES} within {TOL_CM} cm "
                   "(DazBlenderBridge's tests/blender/check_sim_g9.py)",
                   mods and mods[0][1] == "MESH_CACHE" and armature_off and not got["others_with_cache"]
                   and all(err <= TOL_CM for err in errors.values()),
                   {"errors_cm": errors, "modifiers": mods, "others_with_cache": got["others_with_cache"]})
        self.check(f"{side.label}: at frame {PLAY_LAST} the cached shirt is away from its rest shape (more than "
                   f"{MOVED_CM} cm somewhere)", moved > MOVED_CM, {"moved_cm": moved})

    def quit_blenders(self):
        for side in self.sides:
            side.client.close()
            side.client = None
            side.inst.trigger("stop")
        for side in self.sides:
            try:
                code = side.inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{side.label} quits; its quit.blend is in the run's temp folder and its presence is gone",
                       code is not None and os.path.isfile(os.path.join(side.inst.folder, "temp", "quit.blend"))
                       and side.inst.presence() is None, f"exit {code}")

    def user_owned(self):
        """d: what the user owns, and the processes other sessions own (notes)."""
        after = item3.profile_snapshot()
        changed = sorted(k for k in set(self.before["profile"]) | set(after)
                         if self.before["profile"].get(k) != after.get(k))
        ours = sorted(p.pid for p in self.blender.procs)
        blenders, dazes = item3.blender_pids(), daz_pids() - {self.pid}
        others = {"blenders": {"before": sorted(self.before["blenders"]), "after": sorted(blenders - set(ours)),
                               "went": sorted(self.before["blenders"] - blenders),
                               "came": sorted(blenders - self.before["blenders"] - set(ours))},
                  "dazes": {"before": sorted(self.before["dazes"]), "after": sorted(dazes),
                            "went": sorted(self.before["dazes"] - dazes),
                            "came": sorted(dazes - self.before["dazes"])},
                  "ours": {"blenders": ours, "daz": self.pid}}
        self.record["other_processes"] = others
        meanwhile = {k: {"went": v["went"], "came": v["came"]} for k, v in others.items() if k != "ours"}
        self.check("the user's Blender profile folder is unchanged", not changed,
                   {"changed": changed[:10], "other processes meanwhile": meanwhile} if changed else "")
        self.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                   stat_or_none(item5a.SYSTEM_QUIT) == self.before["quit"],
                   "" if stat_or_none(item5a.SYSTEM_QUIT) == self.before["quit"]
                   else {"file": item5a.SYSTEM_QUIT, "other processes meanwhile": meanwhile})
        b = others["blenders"]
        if b["went"] or b["came"]:
            self.note(f"Blenders this run did not start changed meanwhile (other sessions; this run stops only the "
                      f"Blenders it started, pids {ours}): went {b['went']}, came {b['came']}; still running "
                      f"{sorted(set(b['before']) & set(b['after']))}")
        else:
            self.check("Blenders this run did not start are still running, untouched",
                       True, f"pids {b['before']}; this run's {ours}")
        z = others["dazes"]
        if z["went"] or z["came"]:
            self.note(f"Daz Studios this run did not start changed meanwhile (other sessions; this run closes only "
                      f"its own, pid {self.pid}, through the driver): went {z['went']}, came {z['came']}")
        else:
            self.check("no other Daz Studio ran or was closed meanwhile", True, f"this run's {self.pid}")

    def main(self):
        timer = self.watchdog(int(self.job.get("checkSeconds", 3300)))
        try:
            for step in (self.start, self.load_figure, self.send_figure, self.load_shirt, self.export_shirt_alone,
                         self.attach, self.not_attachable, self.simulate, self.refuse_simulation_alone,
                         self.send_simulation, self.quit_blenders):
                try:
                    step()
                except Exception as e:  # Stop included: a failed step's own check is already recorded
                    what = str(e) if isinstance(e, Stop) else f"{type(e).__name__}: {e}"
                    if step.__name__ in ESSENTIAL:
                        raise Stop(f"{step.__name__}: {what}") from None
                    self.check(f"{step.__name__}: the rest of this step skipped", False, what)
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            timer.cancel()
            for c in [s.client for s in self.sides] + [self.client]:
                if c:
                    c.close()
            self.blender.close()  # only the Blenders this check started
            self.check("the check finished within its time (else its watchdog stopped the Blenders it started)",
                       not self.timed_out, self.job.get("checkSeconds", 3300))
            self.user_owned()
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "notes": self.notes, "record": self.record}, f,
                      ensure_ascii=False, indent=1, default=str)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
