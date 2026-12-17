# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 11 acceptance, shared by the Daz and Blender sides: one long render through the server (rule S17).

render_image runs past the 50 s after which the server answers the call with a job; a call meanwhile is told the app
is busy; wait_for_job (first with wait_s 20, then the default 45) gives 'running' again for the same job until the
render ends, then the render's own result, once. The first call carries a progressToken: notifications/progress come every 5 s, rising,
until the call is answered.
"""

import json
import time

from mcp_client import text_of

DETACH_S = 50  # src/dbmcp/server.py DETACH_S
JOB_WAIT_S = 45  # wait_for_job's longest wait_s (its maximum in protocol/tools-daz.json)
FIRST_WAIT_S = 20  # the first wait_for_job ends before a render of 90 s does


def _json(result):
    try:
        value = json.loads(text_of(result))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def long_render(client, check, arguments, busy_probe="get_scene_summary", token="item11-render"):
    """Runs the render as a job and checks rule S17 on the way; returns (final result, record)."""
    t0 = time.monotonic()
    first, first_s = client.tool("render_image", arguments, timeout=120, progress_token=token)
    answered = time.monotonic()
    running = _json(first) or {}
    job = running.get("job")
    record = {"first_s": first_s, "first": running or text_of(first)[:400]}
    check(f"render_image of {arguments.get('max_seconds')} s answers, not as an error, 'running' with a job after "
          f"about {DETACH_S} s (rule S17)",
          not first.get("isError") and running.get("status") == "running" and job
          and running.get("tool") == "render_image" and "wait_for_job" in running.get("next", "")
          and DETACH_S - 1 <= first_s <= DETACH_S + 8, record)
    if not job:
        return None, record
    busy, busy_s = client.tool(busy_probe, {}, timeout=30)
    record["busy"] = {"seconds": busy_s, "text": text_of(busy)[:300]}
    check(f"while the job runs {busy_probe} is told at once that the app is busy (rules M13, S11)",
          busy.get("isError") and "正忙" in text_of(busy) and busy_s < 5, record["busy"])
    waits, result = [], None
    for i in range(8):
        # the first wait is short, so the job is still running: 'running' again; then the default wait
        wait = {"job": job, "wait_s": FIRST_WAIT_S} if i == 0 else {"job": job}
        w, s = client.tool("wait_for_job", wait, timeout=90)
        data = _json(w) or {}
        waits.append({"seconds": s, "wait_s": wait.get("wait_s", JOB_WAIT_S), "status": data.get("status"),
                      "error": w.get("isError")})
        if not w.get("isError") and data.get("status") == "running":
            if data.get("job") != job:
                break
            continue
        result = w
        break
    total = round(time.monotonic() - t0, 1)
    record.update(waits=waits, total_s=total)
    running_again = [w for w in waits if w["status"] == "running"]
    check("wait_for_job answers within its wait_s: 'running' for the same job while the render goes on, then its "
          "result (rule S17)",
          result is not None and not result.get("isError") and waits[0]["status"] == "running"
          and all(w["seconds"] <= w["wait_s"] + 5 for w in waits)
          and all(abs(w["seconds"] - w["wait_s"]) <= 3 for w in running_again), record)
    again, _ = client.tool("wait_for_job", {"job": job}, timeout=30)
    check("the job's result is taken once: asking again is refused (rule S17)",
          again.get("isError") and "没有这个 job" in text_of(again), text_of(again)[:200])
    notes = client.progress(token)
    values = [p["progress"] for _, p in notes]
    limit = arguments.get("max_seconds")
    record["progress"] = {"count": len(notes), "values": values[:20], "message": notes[0][1].get("message") if notes
                          else None}
    check("the call with a progressToken got notifications/progress every 5 s, rising, naming the time limit, and "
          "none after its answer (rule S17)",
          len(notes) >= DETACH_S // 5 - 2 and values == sorted(set(values))
          and all("render_image 已运行" in p.get("message", "") and f"时限 {limit} 秒" in p.get("message", "")
                  for _, p in notes)
          and all(t <= answered + 0.5 for t, _ in notes), record["progress"])
    return result, record
