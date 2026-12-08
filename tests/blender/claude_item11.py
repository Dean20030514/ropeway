# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance with Claude Code (one `claude -p`: uses a little Claude quota; heavy: one Blender renders).

usage: python -I tests/blender/claude_item11.py [--version 5.3] [--model <alias>] [--seconds 90]

Starts one Blender in the background (tests/blender/item4b_scene.py with its own throwaway profile, TEMP/TMP and
mailbox, as item 4b), gives `claude -p` only this server, named `blender`, through a temporary MCP config
(--strict-mcp-config, no setting sources, no built-in tools; render_image and wait_for_job allowed) and asks in
Chinese for a Cycles render of --seconds into the run folder, without naming wait_for_job. Passes when Claude Code
called render_image once, got 'running' with a job, then called wait_for_job with that job until it had the result,
and answered with the file, which exists. Touches no MCP client configuration. Writes
work/blender-runs/claude-item11-<time>/check.json and claude.jsonl (the stream-json transcript).
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item4b as item4b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from mcp_client import png_size  # noqa: E402

SERVER = os.path.join(ROOT, "src", "dbmcp_server.py")


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "claude-item11-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []


def transcript(lines):
    """(tool calls in order as {name, input, result, error}, the final result message) of a stream-json run."""
    calls, by_id, final = [], {}, None
    for line in lines:
        try:
            m = json.loads(line)
        except ValueError:
            continue
        if m.get("type") == "assistant":
            for b in m.get("message", {}).get("content", []):
                if b.get("type") == "tool_use":
                    by_id[b["id"]] = {"name": b["name"], "input": b.get("input"), "result": None, "error": None}
                    calls.append(by_id[b["id"]])
        elif m.get("type") == "user":
            content = m.get("message", {}).get("content", [])
            for b in content if isinstance(content, list) else []:
                if b.get("type") == "tool_result" and b.get("tool_use_id") in by_id:
                    c = b.get("content")
                    text = c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or []
                                                                   if x.get("type") == "text")
                    by_id[b["tool_use_id"]].update(result=text, error=b.get("is_error"))
        elif m.get("type") == "result":
            final = m
    return calls, final


def main(argv):
    version = argv[argv.index("--version") + 1] if "--version" in argv else "5.3"
    model = argv[argv.index("--model") + 1] if "--model" in argv else None
    seconds = int(argv[argv.index("--seconds") + 1]) if "--seconds" in argv else 90
    exe = shutil.which("claude")
    if not exe or not os.path.isfile(blender_exe(version)):
        print("needs claude on PATH and Blender", version)
        return 2
    run = Run()
    before_profile, before_quit = profile_snapshot(), item4b.stat_or_none(item4b.SYSTEM_QUIT)
    others = blender_pids()
    try:
        root = os.path.join(run.dir, "mailbox")
        inst = run.launch(version, f"background-{version}", root, background=True,
                          extra=["--command", "dbmcp", "--max-seconds", "900"])
        if not run.ready(inst):
            return 1  # the finally below writes the record
        config = os.path.join(run.dir, "mcp.json")
        with open(config, "w", encoding="utf-8") as f:
            json.dump({"mcpServers": {"blender": {"command": sys.executable,
                                                  "args": ["-I", SERVER, "--app", "blender", "--mailbox", root]}}}, f)
        file = os.path.join(inst.folder, "render-claude.png")
        prompt = (f"用 blender 的 render_image 工具以 Cycles 引擎渲染当前场景，max_seconds 设为 {seconds}，文件存到 "
                  f"{file} 。拿到最终结果后，用一行回答：渲染文件的路径和渲染用了多少秒。")
        cmd = [exe, "-p", prompt, "--output-format", "stream-json", "--verbose", "--mcp-config", config,
               "--strict-mcp-config", "--setting-sources", "", "--tools", "",
               "--allowedTools", "mcp__blender__render_image", "mcp__blender__wait_for_job"]
        cmd += ["--model", model] if model else []
        t = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="dbmcp-claude11-", ignore_cleanup_errors=True) as cwd:
            done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd,
                                  timeout=900)
        took = round(time.monotonic() - t, 1)
        with open(os.path.join(run.dir, "claude.jsonl"), "w", encoding="utf-8") as f:
            f.write(done.stdout)
        calls, final = transcript(done.stdout.splitlines())
        summary = [{"name": c["name"], "input": c["input"], "error": c["error"],
                    "result": (c["result"] or "")[:300]} for c in calls]
        run.check("claude -p ran to its end without an error",
                  done.returncode == 0 and final and not final.get("is_error"),
                  {"exit": done.returncode, "seconds": took, "stderr": done.stderr[-500:],
                   "cost_usd": final and final.get("total_cost_usd")})
        renders = [c for c in calls if c["name"] == "mcp__blender__render_image"]
        waits = [c for c in calls if c["name"] == "mcp__blender__wait_for_job"]
        job = None
        if renders and renders[0]["result"]:
            try:
                job = json.loads(renders[0]["result"]).get("job")
            except ValueError:
                pass
        run.check(f"Claude Code called render_image once, Cycles at {seconds} s, and got 'running' with a job "
                  "(rule S17)",
                  len(renders) == 1 and (renders[0]["input"] or {}).get("max_seconds") == seconds
                  and str((renders[0]["input"] or {}).get("engine", "")).lower() == "cycles" and job, summary)
        last = waits[-1] if waits else None
        run.check("then it called wait_for_job with that job, by itself, until the result came (rule S17)",
                  waits and all((w["input"] or {}).get("job") == job for w in waits)
                  and last["result"] and '"running"' not in last["result"] and "render-claude.png" in last["result"],
                  summary)
        size = png_size(open(file, "rb").read()) if os.path.isfile(file) else None
        answer = (final or {}).get("result", "")
        run.check("the render is on disk and Claude Code's answer names it",
                  size == (640, 360) and "render-claude.png" in answer, {"size": size, "answer": answer[:300]})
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
        code = run.finish()  # ends the background Blender this run started
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
