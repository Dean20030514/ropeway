# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 2 acceptance in isolated Daz Studio instances (heavy: starts Daz five times, one after another).

usage: python -I tests/daz/accept_item2.py [--only tools,raw,off,modal,cursor] [--repo-scripts]

Needs the built plugin installed (build/daz-plugin/Release/dsp_DazBlenderMCP.dll copied into
C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins, with the user's approval each time): it refuses to run against another
copy. Each run goes through cargo xtask daz-run (instance Mc<Item2...>, removed afterwards) with tests/daz/item2_scene.dsa
and tests/daz/check_item2.py:
  tools  every read tool through MCP against what Daz reads itself; raw script refused while off
  raw    the switch on: value, print, errors, undo step, an Iray render with a second call meanwhile
  off    DBMCP_LISTEN=0: no presence, nothing claimed
  modal  without -noPrompt, a modal dialog: busy, its title, text and buttons in the presence and the refusal (plan
         item 21), nothing claimed, working again afterwards
  cursor another script pumps events, then holds the busy cursor: a call comes back, then busy, nothing claimed
After each run, with Daz closed: its presence and inbox are gone (rule D2) and an MCP call fails clearly within
seconds; the real profile and DazScriptServer's settings and token file are unchanged; the instance folder and key
are gone. --repo-scripts runs the repository's tool script (DBMCP_SCRIPTS) instead of the DLL's built-in copy (not
for the final acceptance). Writes work/daz-runs/item2-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from check_item2 import Client, text_of  # noqa: E402
from dbmcp import __version__, mailbox  # noqa: E402

BUILT = os.path.join(ROOT, "build", "daz-plugin", "Release", "dsp_DazBlenderMCP.dll")
INSTALLED = r"C:\Program Files\DAZ 3D\DAZStudio6\plugins\dsp_DazBlenderMCP.dll"
SCENE = os.path.join(ROOT, "tests", "daz", "item2_scene.dsa")
CHECK = os.path.join(ROOT, "tests", "daz", "check_item2.py")
DRIVER = ["cargo", "xtask", "daz-run"]  # run with cwd=ROOT (plan item 36)
RUNS = {
    "tools": {"flags": [], "timeout": 300, "then": 300},
    "raw": {"flags": [], "timeout": 300, "then": 400},
    "off": {"flags": ["--no-listen"], "timeout": 300, "then": 200},
    "modal": {"flags": ["--prompts", "--then-at-start"], "timeout": 300, "then": 420},
    "cursor": {"flags": [], "timeout": 300, "then": 200},
}
LOG_LINES = {
    "tools": [f"DazBlenderMCP: plugin {__version__} started", "DazBlenderMCP: listening on",
              "DazBlenderMCP: stopped listening"],
    "raw": ["DazBlenderMCP: listening on", "raw DAZ Script for AI clients turned on"],
    "off": [f"DazBlenderMCP: plugin {__version__} started, not listening (DBMCP_LISTEN=0)"],
    "modal": ["DazBlenderMCP: listening on"],
    "cursor": ["DazBlenderMCP: listening on"],
}


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def run_one(mode, repo_scripts):
    spec = RUNS[mode]
    with tempfile.TemporaryDirectory(prefix="dbmcp-item2-") as tmp:
        job = os.path.join(tmp, "job.json")
        with open(job, "w", encoding="ascii") as f:
            json.dump({"mode": mode, "modalSeconds": 30, "pumpSeconds": 15}, f)
        cmd = [*DRIVER, "--script", SCENE, "--instance", "Item2" + mode.capitalize(),
               "--job", job, "--timeout", str(spec["timeout"]), "--then", CHECK, "--then-timeout", str(spec["then"])]
        cmd += spec["flags"] + (["--repo-scripts"] if repo_scripts else [])
        print(">", " ".join(cmd), flush=True)
        t = time.monotonic()
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = {"mode": mode, "driver_exit": r.returncode, "seconds": round(time.monotonic() - t, 1), "checks": []}
    found = re.search(r"^run folder: (.+)$", r.stdout, re.M)
    if r.returncode == 3 or not found:
        out["driver_output"] = r.stdout[-3000:] + r.stderr[-1000:]
        return out
    run = found.group(1).strip()
    out["run"] = run

    def check(name, ok, detail: object = ""):
        out["checks"].append({"check": name, "ok": bool(ok), "detail": detail})

    summary = json.load(open(os.path.join(run, "summary.json"), encoding="utf-8-sig"))
    out["summary"] = summary
    try:
        inner = json.load(open(os.path.join(run, "check.json"), encoding="utf-8"))
        out["checks"] += inner["checks"]
        out["record"] = inner["record"]
    except OSError:
        check("check_item2.py ran", False, summary.get("thenExit"))
    profile = summary.get("realProfile", {})
    check("real profile and DazScriptServer settings and token unchanged",
          profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
    check("instance folder and key removed", summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
          {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})
    out["new_items"] = summary.get("newItems")
    if mode != "modal":
        check("job script ran", summary.get("doneSeen"), summary.get("scriptLogLine"))
    log = ""
    try:
        with open(os.path.join(run, "daz-log.txt"), encoding="utf-8", errors="replace") as f:
            log = f.read()
    except OSError:
        pass
    killed = "killed" in str(summary.get("closed"))
    wanted = [line for line in LOG_LINES[mode] if not (killed and "stopped listening" in line)]
    check("Daz log lines", all(line in log for line in wanted), [line for line in wanted if line not in log])
    out["log_lines"] = [line for line in log.splitlines() if "DazBlenderMCP" in line][:20]
    root = os.path.join(run, "dbmcp-mailbox")
    pid = summary.get("dazPid")
    presence = os.path.join(root, "presence", f"daz-{pid}.json")
    if mode != "off" and not killed:
        check("presence and empty inbox removed when Daz closed (rule D2)",
              not os.path.exists(presence) and not os.path.isdir(os.path.join(root, "inbox", f"daz-{pid}")))
    if killed and os.path.exists(presence):
        # a Daz Studio that had to be killed (its own dialog, e.g. the welcome, kept it from closing) leaves its
        # presence until that goes stale, 20 s after its last update (M6): until then the server rightly says busy
        try:
            with open(presence, encoding="utf-8") as f:
                updated = mailbox.parse_utc(json.load(f)["updated"])
            out["waited_for_stale_presence_s"] = round(max(0.0, updated + mailbox.STALE_S + 1 - time.time()), 1)
            time.sleep(out["waited_for_stale_presence_s"])
        except (OSError, ValueError, KeyError) as e:
            out["waited_for_stale_presence_s"] = f"{type(e).__name__}: {e}"
    client = Client(root, open(os.path.join(run, "server-after-stderr.txt"), "ab"))
    try:
        r, seconds = client.tool("get_app_info", timeout=30)
    finally:
        client.close()
    check("with Daz closed an MCP call fails clearly within seconds",
          r["isError"] and "没有找到正在监听" in text_of(r) and seconds < 5, f"{text_of(r)} ({seconds} s)")
    return out


def main(argv):
    only = argv[argv.index("--only") + 1].split(",") if "--only" in argv else list(RUNS)
    repo_scripts = "--repo-scripts" in argv
    if any(m not in RUNS for m in only):
        print(__doc__)
        return 2
    if not os.path.isfile(BUILT):
        print("build the plugin first: cargo xtask build-daz-plugin")
        return 2
    if not os.path.isfile(INSTALLED) or digest(INSTALLED) != digest(BUILT):
        print(f"{INSTALLED} is not this build: install it first (needs the user's approval and UAC)")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    record = {"started": started, "repo_scripts": repo_scripts, "plugin_sha256": digest(BUILT), "runs": []}
    for mode in only:
        out = run_one(mode, repo_scripts)
        record["runs"].append(out)
        if out["driver_exit"] == 3:
            print(out["driver_output"])
            return 3
        for c in out["checks"]:
            print(f"[{mode}] " + ("ok   " if c["ok"] else "FAIL ") + c["check"]
                  + ("" if c["ok"] else f": {c['detail']}"), flush=True)
        if not out["checks"]:
            print(f"[{mode}] no checks ran (driver exit {out['driver_exit']}): {out.get('driver_output', '')}")
    path = os.path.join(ROOT, "work", "daz-runs", f"item2-{started}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    ok = all(r["checks"] and all(c["ok"] for c in r["checks"]) for r in record["runs"])
    print("record:", path)
    print("item 2 acceptance:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
