# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5a acceptance, checks while Daz Studio runs (tools/daz_run.ps1 -Then, outside the MSIX package).

usage: python -I tests/daz/check_item5a.py <run folder>

Daz Studio runs tests/daz/item5a_scene.dsa, which answers cmd-<n>.json files with what Daz Studio reads itself. This
check starts the repository's MCP server on the run's mailbox (<run>/dbmcp-mailbox) and, with the run's job.json:
  mode "main" (DBB_SCRIPTS = DazBlenderBridge's Daz scripts): loads Genesis 9 and a shirt from the user's content
      library (read only), exports them with export_to_blender into <run>/pkg-mcp and compares: the scene (every node's
      and bone's place and every numeric property, morphs included) and the undo list as they were; the package valid
      for DazBlenderBridge's own validator (--strict) and the same as DazBlenderBridge's exportPackage writes when
      called directly; refusals that write nothing; the default folder in Daz Studio's documents folder (removed
      afterwards); the presence busy and fresh while it exports.
  mode "missing" (DBB_SCRIPTS = a folder without them): export_to_blender says DazBlenderBridge is not installed and
      writes nothing (the main run, where it is there, is the negative control). Then, as a control for the main run,
      DazBlenderBridge's exportPackage called directly on the same scene, recording what it adds to the scene.
  mode "cameras" (DBB_SCRIPTS as in main, DazBlenderBridge 0.4.0): two cameras made with create_node, no content;
      all_cameras with nothing selected exports both (result, manifest, validator; the scene and undo list as they
      were), a camera given as a node goes alone, the refusals (nothing selected without all_cameras, all_cameras
      with update) write nothing, and the default folder is named Cameras-<time> (removed afterwards). With job
      "lights" (DazBlenderBridge 32484a5) a point light too, which all_cameras leaves out, and the same for
      all_lights (its package also carries the Iray environment and tone mapping set_environment made; the default folder
      Lights-<time>).
Writes check.json into the run folder and prints one line per check. Exit code 0 = every check passed.
Rules: protocol/SPEC.md D11 (named in each check), with S9.
"""

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

APP_TOOLS = sorted(t["name"] for t in catalog.tools("daz") if t["_runs"] == "app")  # the presence lists these (D1)
FIGURE = "/People/Genesis 9/Genesis 9.duf"
SHIRT = "/People/Genesis 9/Clothing/Daz Originals/Base Clothing/G9 Base Shirt.duf"


class Stop(Exception):
    """A check the later ones depend on failed."""


def items(field):
    """Length of an object file's array field: the list itself, or since DazBlenderBridge's array files (its format
    0.11, 68de911) a Block {"offset", "count"} pointing into objects/<id>.bin, whose count is the number of items."""
    if isinstance(field, dict):
        return field["count"]
    return len(field)


def package(folder):
    """What a package holds, for comparing two: id -> label, type, conform target, vertices, faces, morph names, the
    names of its shape morphs (user dials) and the other morph kinds it has."""
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    out = {}
    for entry in manifest["objects"]:
        with open(os.path.join(folder, entry["file"]), encoding="utf-8") as f:
            rec = json.load(f)
        out[entry["id"]] = {"label": rec["label"], "type": rec["type"], "conform": rec.get("conform_target"),
                            "vertices": rec["mesh"]["vertex_count"], "faces": items(rec["mesh"]["faces"]),
                            "morphs": sorted(m["name"] for m in rec.get("morphs", [])),
                            "shapes": sorted(m["name"] for m in rec.get("morphs", []) if m["kind"] == "shape"),
                            "other_kinds": sorted({m["kind"] for m in rec.get("morphs", []) if m["kind"] != "shape"})}
    return manifest, out


def fingerprint_diff(a, b):
    """Keys whose value changed, keys gone, keys new (a node, bone, property or modifier that was not there)."""
    return {"changed": [[k, a[k], b[k]] for k in sorted(set(a) & set(b)) if a[k] != b[k]],
            "removed": sorted(set(a) - set(b)), "added": {k: b[k] for k in sorted(set(b) - set(a))}}


def added_summary(diff):
    """The new keys: how many, on which nodes, which modifiers, which values."""
    added = diff["added"]
    nodes = sorted({k.split("~")[0] for k in added})
    return {"count": len(added), "nodes": nodes, "modifier_keys": sum("~" in k for k in added),
            "values": sorted({json.dumps(v) for v in added.values()})[:5], "sample": list(added)[:5]}


class Check:
    def __init__(self, run):
        self.run = run
        self.results = []
        self.record: dict[str, Any] = {"calls": []}
        self.n = 0
        with open(os.path.join(run, "daz.pid"), encoding="ascii") as f:
            self.pid = int(f.read().strip())
        with open(os.path.join(run, "job.json"), encoding="ascii") as f:
            self.job = json.load(f)
        self.root = os.path.join(run, "dbmcp-mailbox")
        self.client: Client | None = None

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {json.dumps(detail, ensure_ascii=False)[:600]}"
                                                    if detail != "" else ""), flush=True)
        return ok

    def must(self, name, ok, detail: object = ""):
        if not self.check(name, ok, detail):
            raise Stop(name)

    def wait_until(self, test, timeout, poll=0.1):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def presence(self):
        try:
            with open(os.path.join(self.root, "presence", f"daz-{self.pid}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def leftovers(self):
        found = []
        for sub in ("inbox", "replies", "results"):
            for dirpath, _, files in os.walk(os.path.join(self.root, sub)):
                found += [os.path.relpath(os.path.join(dirpath, f), self.root) for f in files]
        return found

    def daz(self, op, **fields):
        """What Daz Studio reads itself (item5a_scene.dsa)."""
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
        got = self.wait_until(answer, 120)
        if not got:
            raise Stop(f"the scene script did not answer cmd-{self.n} ({op})")
        if not got["ok"]:
            raise Stop(f"the scene script failed on cmd-{self.n} ({op}): {got['error']}")
        return got["value"]

    def tool(self, name, args=None, timeout=90):
        """(result, data or None, text, seconds)."""
        assert self.client
        r, seconds = self.client.tool(name, args or {}, timeout=timeout)
        text = text_of(r)
        self.record["calls"].append({"tool": name, "args": args, "error": r["isError"], "seconds": seconds,
                                     "text": text[:400]})
        data = None
        if not r["isError"]:
            try:
                data = data_of(r)
            except ValueError:
                pass
        return r, data, text, seconds

    def refused(self, args, words, code="invalid_arguments"):
        r, _, text, _ = self.tool("export_to_blender", args)
        return r["isError"] and code in text and words in text, text

    # ------------------------------------------------------------ steps

    def start(self):
        p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 120)
        self.must("presence lists the tools of plan item 5a, export_to_blender among them (rule D1)",
                  p and p["tools"] == APP_TOOLS and "export_to_blender" in p["tools"], p and p["tools"])
        self.client = Client(self.root, open(os.path.join(self.run, "server-stderr.txt"), "ab"))

    def load(self):
        _, d, text, _ = self.tool("load_content", {"path": FIGURE})
        added = (d or {}).get("added") or []
        self.must("load_content: Genesis 9", [a["path"] for a in added] == ["Genesis9"], d or text)
        self.g9 = added[0]["id"]
        _, d, text, _ = self.tool("load_content", {"path": SHIRT, "target": "Genesis9"})
        self.must("load_content: a shirt fitted to it", d and d["added"], d or text)
        self.shirt = d["added"][0]["path"]

    def export(self):
        picked = self.daz("pick_morphs", id=self.g9, count=3)
        self.morphs = picked["names"]
        self.must("the figure has shape morphs to export as shape keys", len(self.morphs) == 3, picked)
        self.daz("select", ids=[self.g9])
        s0, fp0 = self.daz("state"), self.daz("fingerprint")
        folder = os.path.join(self.run, "pkg-mcp").replace("\\", "/")
        stop, seen = threading.Event(), []

        def watch():
            last = None
            while not stop.is_set():
                p = self.presence()
                if p and p.get("updated") != last:
                    last = p.get("updated")
                    seen.append((round(time.monotonic(), 2), last, p.get("busy")))
                time.sleep(0.05)
        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        r, d, text, seconds = self.tool("export_to_blender", {"nodes": ["Genesis9"], "folder": folder,
                                                              "morphs": self.morphs}, timeout=120)
        stop.set()
        watcher.join()
        s1, fp1 = self.daz("state"), self.daz("fingerprint")
        self.record["export"] = {"result": d or text, "seconds": seconds, "presence": seen[:80],
                                 "fingerprint_values": fp0["count"]}
        self.must("export_to_blender writes the package and returns its manifest (rule D11)",
                  d and d["manifest"] == folder + "/manifest.json" and os.path.isfile(d["manifest"]), d or text)
        manifest, mcp = package(folder)
        rows = {o["id"]: o for o in d["objects"]}
        self.check("its result lists what the package holds: objects, vertices, shape keys, format and size "
                   "(rule D11)", sorted(rows) == sorted(mcp) and d["objects_total"] == len(mcp)
                   and all(rows[i]["vertices"] == o["vertices"] and rows[i]["shape_keys"] == len(o["morphs"])
                           for i, o in mcp.items())
                   and d["format_version"] == manifest["format_version"] and d["size_mb"] > 1,
                   {"result": {k: d[k] for k in ("objects_total", "format_version", "bridge_version", "size_mb",
                                                 "seconds", "warnings_total")}, "package": list(mcp)})
        figure = mcp.get("Genesis9", {})
        self.check("Genesis 9 with the shirt fitted to it; its shape morphs are those asked for, every other morph a "
                   "pose-driven corrective DazBlenderBridge adds by design (rule D11)",
                   figure.get("shapes") == sorted(self.morphs)
                   and all(o["other_kinds"] in ([], ["corrective"]) for o in mcp.values())
                   and any(o["conform"] == "Genesis9" and "Shirt" in o["label"] for o in mcp.values()),
                   {i: [o["label"], o["conform"], len(o["morphs"]), o["other_kinds"]] for i, o in mcp.items()})
        diff = fingerprint_diff(fp0["values"], fp1["values"])
        self.record["export"]["scene_added"] = added_summary(diff)
        self.record["export"]["scene_added_keys"] = sorted(diff["added"])
        self.check("the scene is as it was: every node's and bone's place, every numeric property and morph value "
                   "that was there, the selection (rule D11)",
                   not diff["changed"] and not diff["removed"] and s0["selection"] == s1["selection"]
                   and s0["node_count"] == s1["node_count"],
                   {"values": fp0["count"], "changed": diff["changed"][:10], "removed": diff["removed"][:10]})
        # recorded, compared in tests/daz/accept_item5a.py with what DazBlenderBridge's own export adds (mode missing)
        self.check("what the export added to the scene, if anything, is new modifiers at value 0 (Daz Studio's "
                   "auto-follow morphs on fitted items; recorded)",
                   all("~" in k and v == 0 for k, v in diff["added"].items()), added_summary(diff))
        self.check("nothing went into the undo history (rule D11)", s0["undo_caption"] == s1["undo_caption"],
                   [s0["undo_caption"], s1["undo_caption"]])
        busy = [b for _, _, b in seen]
        self.check("the presence stays fresh and shows busy while it exports, within the client's minute "
                   "(rules M6, D11)", True in busy and seconds < 55
                   and self.wait_until(lambda: (q := self.presence()) and q["busy"] is False, 10),
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})
        validate = os.path.join(self.job["bridgeRepo"], "tools", "validate.py")
        v = subprocess.run([sys.executable, "-I", validate, folder, "--strict"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        self.check("DazBlenderBridge's validator accepts the package (--strict)", v.returncode == 0,
                   (v.stdout + v.stderr)[-800:])
        direct = os.path.join(self.run, "pkg-direct").replace("\\", "/")
        r2 = self.daz("bridge_export", folder=direct, ids=[self.g9], morphs=self.morphs)
        _, bridge = package(direct) if r2["ok"] else ({}, {})
        self.record["direct"] = {"seconds": r2["seconds"], "warnings": r2["warnings"][:10]}
        self.check("it holds what DazBlenderBridge's exportPackage writes for the same nodes and morphs: ids, labels, "
                   "fitting, vertices, faces, morph names (rule D11)", r2["ok"] and mcp == bridge,
                   [[i, mcp.get(i), bridge.get(i)] for i in sorted(set(mcp) | set(bridge))
                    if mcp.get(i) != bridge.get(i)][:4])
        self.package = folder

    def refusals(self):
        before = self.daz("state")
        os.makedirs(os.path.join(self.run, "empty"))
        cases = [({"folder": self.run.replace("\\", "/")}, "is not empty"),
                 ({"folder": os.path.join(self.run, "job.json").replace("\\", "/")}, "is a file"),
                 ({"folder": self.run.replace("\\", "/") + "/missing/pkg"}, "does not exist"),
                 ({"folder": "exports/pkg"}, "absolute path"),
                 ({"folder": self.run.replace("\\", "/") + "/../pkg"}, "'..'"),
                 ({"nodes": ["No Such Node"]}, "no node"), ({"sliders": ["No Such Group"]}, "Expressions")]
        wrong = []
        for args, words in cases:
            ok, text = self.refused(args, words)
            if not ok:
                wrong.append({"args": args, "got": text[:300]})
        after = self.daz("state")
        written = [n for n in os.listdir(self.run) if n.startswith("pkg") and n not in ("pkg-mcp", "pkg-direct")]
        self.check("refused before anything is written: a folder with files, a file, a missing parent, a relative "
                   "path, '..', an unknown node or slider group (rule D11)",
                   not wrong and not written and not os.path.exists(self.run + "/missing")
                   and after["undo_caption"] == before["undo_caption"], {"wrong": wrong, "written": written})
        self.daz("select", ids=[])
        ok, text = self.refused({}, "nothing to export")
        self.check("with nothing selected and no nodes it says what to do (rule D11)", ok, text[:300])
        self.daz("select", ids=[self.g9])
        _, d, text, _ = self.tool("export_to_blender", {"folder": os.path.join(self.run, "empty").replace("\\", "/")},
                                  timeout=120)
        self.check("an empty folder is used as it is; the selected figure is the default (rule D11)",
                   d and d["folder"].endswith("/empty") and os.path.isfile(os.path.join(self.run, "empty",
                                                                                        "manifest.json")), d or text)

    def default_folder(self):
        _, d, text, _ = self.tool("export_to_blender", {}, timeout=120)
        folder = (d or {}).get("folder", "")
        parent = os.path.dirname(folder)
        ok = bool(d) and parent.replace("\\", "/").endswith("/DazBlenderMCP/exports") \
            and os.path.basename(folder).startswith("Genesis 9-") and os.path.isfile(os.path.join(folder,
                                                                                                    "manifest.json"))
        self.record["default_folder"] = folder or text
        self.check("without folder the package goes to DazBlenderMCP/exports/<label>-<time> in Daz Studio's "
                   "documents folder (rule D11)", ok, folder or text)
        if ok:  # what this run wrote there, and the exports and DazBlenderMCP folders when nothing else is in them
            shutil.rmtree(folder)
            for empty in (parent, os.path.dirname(parent)):
                if not os.listdir(empty):
                    os.rmdir(empty)
            self.check("the package written to the documents folder is removed again", not os.path.exists(folder),
                       folder)

    def cameras(self):
        made = [("camera", "Cam A", [0, 150, 400]), ("camera", "Cam B", [300, 150, 300])]
        if self.job.get("lights"):  # DazBlenderBridge 32484a5 on: a light is no longer taken as a camera
            made.append(("point_light", "Lamp", [0, 200, 200]))
        for kind, label, position in made:
            _, d, text, _ = self.tool("create_node", {"kind": kind, "label": label, "position": position})
            self.must(f"create_node: {kind} {label}", d, d or text)
        self.exports_all("all_cameras", "cameras", ["Cam A", "Cam B"], "Cameras")
        if self.job.get("lights"):
            # Iray's Environment and Tonemapper Options nodes: Daz Studio makes them at a scene's first Iray render
            # (rule D10), and without them DazBlenderBridge writes no environment and no tone mapping (measured
            # 2026-12-09: null, no warning); set_environment makes both (rule D13)
            _, d, text, _ = self.tool("set_environment", {"mode": "dome_only", "intensity": 2.5, "draw_dome": False})
            self.must("set_environment: the Environment and Tonemapper Options nodes",
                      d and d.get("tonemapper_created") is True, d or text)
            self.exports_all("all_lights", "lights", ["Lamp"], "Lights")

    def exports_all(self, option, kind, labels, prefix):
        """export_to_blender with `option` and nothing selected: every one of `kind` in the scene (by label) and
        nothing else; the scene and undo list as they were; the validator; one given as a node goes alone; the
        refusals write nothing; the default folder <prefix>-<time> (removed afterwards)."""
        other = {"cameras": "lights", "lights": "cameras"}[kind]
        self.daz("select", ids=[])
        s0, fp0 = self.daz("state"), self.daz("fingerprint")
        folder = os.path.join(self.run, "pkg-" + kind).replace("\\", "/")
        _, d, text, seconds = self.tool("export_to_blender", {option: True, "folder": folder}, timeout=120)
        s1, fp1 = self.daz("state"), self.daz("fingerprint")
        self.record[kind] = {"result": d or text, "seconds": seconds}
        manifest = {}
        if d and os.path.isfile(folder + "/manifest.json"):
            with open(folder + "/manifest.json", encoding="utf-8") as f:
                manifest = json.load(f)
        self.check(f"{option} with nothing selected exports every one of the scene's {kind} and nothing else: the "
                   "result lists them, the manifest holds them, no object and none of the other kind (rule D11)",
                   d and sorted(c["label"] for c in d.get(kind, [])) == labels and d["objects_total"] == 0
                   and not d.get(other) and sorted(c["label"] for c in manifest.get(kind, [])) == labels
                   and not manifest.get("objects") and not manifest.get(other),
                   {"result": d or text, "manifest": {k: manifest.get(k) for k in ("cameras", "lights")}})
        if kind == "lights":
            env, tone = manifest.get("environment") or {}, manifest.get("tone_mapping") or {}
            self.record["lights"]["package"] = {k: manifest.get(k) for k in ("environment", "tone_mapping")}
            self.check("the package carries Iray's environment as set_environment set it, and the tone mapping of the "
                       "Tonemapper Options node it made (DazBlenderBridge 32484a5; rule D13)",
                       env.get("mode") == "dome_only" and env.get("intensity") == 2.5 and env.get("draw_dome") is False
                       and tone.get("enabled") is True and tone.get("film_iso", 0) > 0, self.record["lights"]["package"])
        diff = fingerprint_diff(fp0["values"], fp1["values"])
        self.check("the scene is as it was and nothing went into the undo history (rule D11)",
                   not diff["changed"] and not diff["removed"] and not diff["added"]
                   and s0["selection"] == s1["selection"] == [] and s0["undo_caption"] == s1["undo_caption"],
                   {"changed": diff["changed"][:10], "removed": diff["removed"][:10], "added": added_summary(diff)})
        validate = os.path.join(self.job["bridgeRepo"], "tools", "validate.py")
        v = subprocess.run([sys.executable, "-I", validate, folder, "--strict"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=300)
        self.check(f"DazBlenderBridge's validator accepts the {kind} package (--strict)", v.returncode == 0,
                   (v.stdout + v.stderr)[-800:])
        one = os.path.join(self.run, f"pkg-{kind}-one").replace("\\", "/")
        _, d, text, _ = self.tool("export_to_blender", {"nodes": [labels[0]], "folder": one}, timeout=120)
        self.check(f"one of the {kind} given as a node goes alone (rule D11)",
                   d and [c["label"] for c in d.get(kind, [])] == labels[:1] and not d.get(other), d or text)
        refused = os.path.join(self.run, f"pkg-{kind}-refused").replace("\\", "/")
        cases = [({"folder": refused}, "set all_cameras or all_lights"),
                 ({"folder": refused, option: True, "update": "pose"}, "sends no " + kind)]
        wrong = [[args, text[:300]] for args, words in cases for ok, text in [self.refused(args, words)] if not ok]
        self.check(f"refused, writing nothing: nothing selected without all_cameras or all_lights, {option} with "
                   "update (rule D11)", not wrong and not os.path.exists(refused), wrong)
        _, d, text, _ = self.tool("export_to_blender", {option: True}, timeout=120)
        default = (d or {}).get("folder", "")
        parent = os.path.dirname(default)
        ok = bool(d) and parent.replace("\\", "/").endswith("/DazBlenderMCP/exports") \
            and os.path.basename(default).startswith(prefix + "-") \
            and os.path.isfile(os.path.join(default, "manifest.json"))
        self.check(f"with no node the default folder is DazBlenderMCP/exports/{prefix}-<time> in Daz Studio's "
                   "documents folder (rule D11)", ok, default or text)
        if ok:  # what this run wrote there, and the exports and DazBlenderMCP folders when nothing else is in them
            shutil.rmtree(default)
            for empty in (parent, os.path.dirname(parent)):
                if not os.listdir(empty):
                    os.rmdir(empty)
            self.check("the package written to the documents folder is removed again", not os.path.exists(default),
                       default)

    def missing(self):
        before = self.daz("state")
        folder = os.path.join(self.run, "pkg-none").replace("\\", "/")
        self.daz("select", ids=[self.g9])
        r, _, text, _ = self.tool("export_to_blender", {"folder": folder})
        self.check("without DazBlenderBridge's Daz scripts export_to_blender says it is not installed and writes "
                   "nothing (rule D11; the main run, with them, is the negative control)",
                   r["isError"] and "failed" in text and "DazBlenderBridge is not installed" in text
                   and not os.path.exists(folder) and self.daz("state")["undo_caption"] == before["undo_caption"],
                   text[:400])

    def bridge_alone(self):
        """Control for the main run: what DazBlenderBridge's own exportPackage, called directly, adds to the same
        scene (Genesis 9 with the shirt, the same morphs). tests/daz/accept_item5a.py compares the two."""
        _, d, text, _ = self.tool("load_content", {"path": SHIRT, "target": "Genesis9"})
        self.must("load_content: a shirt fitted to it", d and d["added"], d or text)
        picked = self.daz("pick_morphs", id=self.g9, count=3)
        self.daz("select", ids=[self.g9])
        fp0 = self.daz("fingerprint")
        r = self.daz("bridge_export", folder=os.path.join(self.run, "pkg-direct").replace("\\", "/"), ids=[self.g9],
                     morphs=picked["names"])
        fp1 = self.daz("fingerprint")
        diff = fingerprint_diff(fp0["values"], fp1["values"])
        self.record["direct"] = {"ok": r["ok"], "morphs": picked["names"], "seconds": r["seconds"],
                                 "scene_added": added_summary(diff), "scene_added_keys": sorted(diff["added"]),
                                 "changed": diff["changed"][:20], "removed": diff["removed"][:20]}
        self.check("DazBlenderBridge's own exportPackage, called directly, exports the same scene (control; what it "
                   "adds to the scene is recorded)", r["ok"], {"added": added_summary(diff),
                                                               "changed": len(diff["changed"])})

    def main(self):
        try:
            self.start()
            if self.job.get("mode") == "missing":
                _, d, text, _ = self.tool("load_content", {"path": FIGURE})
                self.must("load_content: Genesis 9", d and d["added"], d or text)
                self.g9 = d["added"][0]["id"]
                self.missing()
                self.bridge_alone()
            elif self.job.get("mode") == "cameras":
                self.cameras()
            else:
                for step in (self.load, self.export, self.refusals, self.default_folder):
                    step()
            p = self.wait_until(lambda: (q := self.presence()) and not q["busy"] and q, 30)
            self.check("Daz Studio is not left busy", p, p)
            self.check("mailbox left clean (rule M7)", not self.leftovers(), self.leftovers())
        except Stop as e:
            self.check("later checks skipped", False, str(e))
        except Exception as e:  # a crash of the check is a failed check, with its record kept
            self.check("check ran", False, f"{type(e).__name__}: {e}; presence then: {self.presence()}")
        finally:
            if self.client:
                self.client.close()
            with open(os.path.join(self.run, "stop.json"), "w", encoding="ascii") as f:
                f.write("{}")
            # the driver closes Daz when this check ends: first let the scene script clear the scene (result.json)
            self.wait_until(lambda: os.path.exists(os.path.join(self.run, "result.json")), 60)
        ok = bool(self.results) and all(r["ok"] for r in self.results)
        with open(os.path.join(self.run, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"ok": ok, "checks": self.results, "record": self.record}, f, ensure_ascii=False, indent=1)
        return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
