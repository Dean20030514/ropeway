# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 6 acceptance, checks while Daz Studio runs (tools/daz_run.ps1 -Then, outside the MSIX package).

usage: python -I tests/install/check_item6_daz.py <run folder>

job.json lists the `daz` command each client got from the installer ({"registered": [{"client", "command",
"args"}]}). Each command is started as the client would start it, with DBMCP_MAILBOX set to the run's mailbox
(<run>/dbmcp-mailbox, where the instance's plugin listens), and asked for get_app_info: the answer must come from
this Daz Studio (daz.pid). Then, with job.json's "negative" folders, the package's installer runs once more while
this Daz Studio is open and must skip the Daz step. Writes check.json into the run folder; exit code 0 = every check
passed.
"""

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from mcp_client import Client, data_of, text_of  # noqa: E402

DLL = "dsp_DazBlenderMCP.dll"


def main(run):
    with open(os.path.join(run, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    with open(os.path.join(run, "daz.pid"), encoding="ascii") as f:
        pid = int(f.read().strip())
    root = os.path.join(run, "dbmcp-mailbox")
    checks = []
    for reg in job["registered"]:
        name = f"{reg['client']}: the registered daz command reaches this Daz Studio (pid {pid})"
        try:
            with open(os.path.join(run, f"server-{reg['client']}-stderr.txt"), "ab") as log:
                client = Client(root, log, name="item6-check", cmd=[reg["command"], *reg["args"]])
                try:
                    r, seconds = client.tool("get_app_info", timeout=60)
                finally:
                    client.close()
            info = data_of(r) if not r.get("isError") else {}
            ok = client.server_info.get("name") == "dazblender-mcp-daz" and info.get("pid") == pid
            detail = f"{client.server_info.get('name')}, pid {info.get('pid')}, {seconds} s" if ok else text_of(r)[:500]
        except (OSError, ValueError, KeyError, TimeoutError) as e:
            ok, detail = False, f"{type(e).__name__}: {e}"
        checks.append({"check": name, "ok": ok, "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + f": {detail}", flush=True)
    neg = job.get("negative")
    if neg:  # the package's installer while this Daz Studio runs: the Daz step waits, nothing is copied
        os.makedirs(neg["plugins"], exist_ok=True)
        r = subprocess.run([sys.executable, "-I", neg["install_py"], "install", "--skip", "clients,blender",
                            "--home", neg["home"], "--daz-plugins", neg["plugins"]], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=300)
        out = r.stdout + r.stderr
        ok = (r.returncode == 0 and "DAZ Studio 插件：跳过。DAZ Studio 正开着" in out
              and not os.path.exists(os.path.join(neg["plugins"], DLL)))
        name = "with Daz Studio open the installer skips the Daz step, says why and copies nothing"
        checks.append({"check": name, "ok": ok, "detail": out[-1500:]})
        print(("ok   " if ok else "FAIL ") + name, flush=True)
    with open(os.path.join(run, "check.json"), "w", encoding="utf-8") as f:
        json.dump({"checks": checks}, f, ensure_ascii=False, indent=1)
    return 0 if checks and all(c["ok"] for c in checks) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
