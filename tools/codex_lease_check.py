# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Rule S19 with the real Codex (plan item 21's live check of 2026-12-08, run again for plan item 30): Codex shares
dbmcp.exe through connection leases. A temporary `-c` registration (no config.toml change; the real daz and blender
registrations are turned off for this run) starts dbmcp.exe (DBMCP_EXE, else the debug build) behind a forwarding
proxy that logs every line; two fake Daz Studios listen on a temporary mailbox. Codex lists the instances, picks the
one with the smaller pid and asks it for its info. One `codex exec` (uses Codex quota, about 45k tokens). Record in
work/codex-lease-<time>/; exit 0 = every check passed.

usage: python -I tools/codex_lease_check.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "src")]
from dbmcp import mailbox  # noqa: E402

EXE = os.environ.get("DBMCP_EXE") or os.path.join(ROOT, "build", "rust", "debug", "dbmcp.exe")
PROXY = r'''import json, subprocess, sys, threading, time
exe, log, args = sys.argv[1], sys.argv[2], sys.argv[3:]
p = subprocess.Popen([exe, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
lock = threading.Lock()
f = open(log, "a", encoding="utf-8")
def rec(d, line):
    with lock:
        f.write(json.dumps({"t": time.time(), "dir": d, "line": line.decode("utf-8", "replace")}) + "\n")
        f.flush()
def up():
    for line in sys.stdin.buffer:
        rec(">", line)
        p.stdin.write(line)
        p.stdin.flush()
    rec("eof", b"")
    p.stdin.close()
threading.Thread(target=up, daemon=True).start()
for line in p.stdout:
    rec("<", line)
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()
p.wait()
'''


def main():
    base = tempfile.mkdtemp(prefix="dbmcp-codex-lease-")
    root, log, proxy = os.path.join(base, "mailbox"), os.path.join(base, "proxy.jsonl"), os.path.join(base, "proxy.py")
    os.makedirs(root)
    with open(proxy, "w", encoding="utf-8") as f:
        f.write(PROXY)
    fakes = [subprocess.Popen([sys.executable, "-I", os.path.join(ROOT, "tests", "fakeapp.py"), "--app", "daz",
                               "--root", root, "--max-seconds", "900"], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL) for _ in range(2)]
    pids = sorted(p.pid for p in fakes)
    deadline = time.monotonic() + 30
    while not all(mailbox.is_listening(root, "daz", pid) for pid in pids) and time.monotonic() < deadline:
        time.sleep(0.3)
    result = {"pids": pids, "listening": [mailbox.is_listening(root, "daz", pid) for pid in pids]}
    py = sys.executable
    args = ["-I", proxy, EXE, log, "serve", "--app", "daz", "--mailbox", root]
    toml_args = "[" + ",".join(f"'{a}'" for a in args) + "]"
    prompt = ("Use only the lease_daz MCP server. Call its list_instances tool, then call use_instance to select the "
              "instance with the smaller pid, then call get_app_info. Answer with one line: the pid that get_app_info "
              "returned, and nothing else.")
    last = os.path.join(base, "last.txt")
    codex = shutil.which("codex.cmd") or "codex.cmd"
    cmd = [codex, "exec", "--skip-git-repo-check", "--ephemeral", "-C", base, "-s", "read-only", "-o", last,
           "-c", f"mcp_servers.lease_daz.command='{py}'", "-c", f"mcp_servers.lease_daz.args={toml_args}",
           "-c", 'mcp_servers.lease_daz.default_tools_approval_mode="approve"',
           "-c", "mcp_servers.daz.enabled=false", "-c", "mcp_servers.blender.enabled=false", prompt]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           stdin=subprocess.DEVNULL, timeout=600)
        result["codex_exit"] = r.returncode
        result["codex_tail"] = (r.stdout + r.stderr)[-3000:]
        result["answer"] = open(last, encoding="utf-8").read().strip() if os.path.exists(last) else None
    finally:
        for p in fakes:
            p.kill()
            p.wait(10)
    lines = [json.loads(x) for x in open(log, encoding="utf-8")] if os.path.exists(log) else []
    sent = [json.loads(x["line"]) for x in lines if x["dir"] == ">" and x["line"].strip()]
    got = [json.loads(x["line"]) for x in lines if x["dir"] == "<" and x["line"].strip()]
    methods = [m.get("method") for m in sent]
    result["methods"] = methods
    discover = [m for m in got if "codex/connection-lease" in json.dumps(m.get("result", {}).get("capabilities", {}))]
    opens = [m for m in sent if m.get("method") == "codex/connection/open"]
    lease = opens[0]["params"].get("leaseId") if opens else None
    calls = [m for m in sent if m.get("method") == "tools/call"]
    with_lease = [m for m in calls if lease and lease in json.dumps(m.get("params", {}).get("_meta", {}))]
    infos = {m["id"]: m for m in calls if m["params"].get("name") == "get_app_info"}
    info_pids = []
    for m in got:
        if m.get("id") in infos and "result" in m:
            for block in m["result"].get("content", []):
                try:
                    info_pids.append(json.loads(block.get("text", "")).get("pid"))
                except ValueError:
                    pass
    checks = {
        "both fake Daz Studios listen": all(result["listening"]),
        "server/discover answers with the codex/connection-lease extension": bool(discover),
        "Codex opens a lease": bool(lease),
        "every tools/call carries the lease": bool(calls) and len(with_lease) == len(calls),
        "get_app_info answers from the smaller pid": info_pids == [pids[0]],
        "Codex's answer is that pid": result.get("answer") == str(pids[0]),
    }
    result["calls"] = [m["params"].get("name") for m in calls]
    result["info_pids"] = info_pids
    result["checks"] = checks
    out = os.path.join(ROOT, "work", "codex-lease-" + time.strftime("%Y%m%d-%H%M%S"))
    os.makedirs(out)
    if os.path.exists(log):
        shutil.copyfile(log, os.path.join(out, "proxy.jsonl"))
    with open(os.path.join(out, "result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    shutil.rmtree(base, ignore_errors=True)
    for name, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + name)
    print("methods:", methods)
    print("record:", out)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
