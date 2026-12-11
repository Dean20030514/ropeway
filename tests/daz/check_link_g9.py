# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 7 acceptance: check a tests/daz/link_g9.dsa run against what tests/blender/link_g9.py expected.

Usage: python -I tests/daz/check_link_g9.py <Daz run folder>   (tests/link_g9.py runs it through daz_run.ps1 -Then)
Per Blender version (5.2, 5.3):
  - Send to Blender reached a listening Blender, which imported the figure and replied (first round through the
    module: state "replied"; second round through the menu script; with job "quick" both rounds through the menu
    script's one-click way, plan item 12.1); nothing is left in Blender's inbox and no reply to Daz is left over;
  - the package lists the two content directories of the run the test gave (plan item 12.2), and Blender, with its
    content directory preference empty, saved the morph and pose into the first that exists;
  - Blender's Send to Daz left one request for Daz; Load from Blender (menu script, no dialog) claimed it, loaded it
    and replied ok; with job "plugin" the DazBlenderBridge plugin did that and the test script ran no Load from Blender;
  - what Daz shows, as in plan item 4: the morph moves every vertex as the shape key did within 0.001 cm, slider label,
    group, limits 0..1 and value carried over, one modifier; every bone within 0.1 degrees and 0.01 cm of Blender's
    pose; every preset channel reached; the only warning is the "not a Daz content directory" one.
Once: the instance's default mailbox is the test mailbox (DBB_MAILBOX from daz_run.ps1), DBMCP_MAILBOX is the run's
scratch folder and DBMCP_LISTEN is 0 (the sibling DazBlenderMCP plugin stays off), and without DBB_MAILBOX the default
would be in the system temp folder (Daz's TEMP), not the instance's; the plugin is listed by Daz and has exactly one
valid presence (job "plugin"), or none at all (otherwise); with nobody listening or
only a stale presence nothing is written ("not_listening"); a presence that never claims gets its request withdrawn;
nothing pending loads nothing; DAZ Script's claim marker is exclusive (a second claim and a withdrawal of a claimed
request fail, a withdrawn request cannot be claimed, nothing is left behind); a request older than a day and a file with another name stay untouched; no content
directory of Daz is under work/ (except job "content", the release's content folder that installed mode maps for the
session); nothing was written into the user's libraries. With job "quick": the plugin's "Send to Blender" action is in
the Bridges group under &File/Send To, and dbb_link.js quietSend() lets the report dialog go only when the export and
Blender's import went through without a warning from the same release.
Exit code 0 = all passed.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src"))
from check_load_g9 import LIBRARIES, OUR_FOLDERS, TOL_DEG, TOL_DELTA_CM, TOL_HEAD_CM, rotation_error_deg  # noqa: E402
from dbb_format.schema import validate_mailbox_message  # noqa: E402

PLUGIN_VERSION = "0.4.0"  # daz/plugin/CMakeLists.txt project(VERSION)
WORK =os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "work")))


def norm(path):
    return os.path.normcase(os.path.abspath(str(path or "").replace("/", os.sep)))


def check_round(k, rounds, measured, run_out, plugin, checks, info, quick=False):
    rec, meas = rounds[k], measured[k] if k < len(measured) else {}
    version = (rec.get("blender") or {}).get("version", "")
    tag = "".join(version.split(".")[:2]) or f"r{k}"
    p = f"{tag}_"
    info[p + "blender"] = rec.get("blender")
    path = os.path.join(run_out, tag, "expected.json")
    checks[p + "expected_written"] = os.path.isfile(path)
    if not os.path.isfile(path):
        return tag
    with open(path, encoding="ascii") as f:
        expected = json.load(f)

    # Daz -> Blender
    checks[p + "exported"] = rec.get("exported") is True
    if quick:  # the one-click item's way (plan item 12.1); a dialog would have closed Daz before result.json
        info[p + "quick_send"] = {"execute": rec.get("quickSend"), "folder": rec.get("folder"), "ms": rec.get("sendMs")}
        checks[p + "quick_send"] = rec.get("quickSend") == "true"
    elif k == 0:
        send = rec.get("send") or {}
        reply = send.get("reply") or {}
        info[p + "send"] = {"state": send.get("state"), "message": reply.get("message"), "ms": rec.get("sendMs")}
        checks[p + "send_replied"] = send.get("state") == "replied" and reply.get("ok") is True \
            and "imported" in reply.get("message", "")
    else:
        info[p + "menu_send"] = {"execute": rec.get("menuSend"), "ms": rec.get("sendMs")}
        checks[p + "menu_send"] = rec.get("menuSend") == "true"
    # plan item 12.2: the package lists the run's folders (a missing one, then Blender's), and Blender, its preference
    # empty, saved into the first that exists
    dirs = rec.get("contentDirs") or []
    info[p + "content_dirs"] = {"listed": rec.get("listedDirs"), "blender_saved_into": expected.get("content")}
    checks[p + "content_dirs_listed"] = len(dirs) == 2 and rec.get("listedDirs") == dirs \
        and all(norm(d).startswith(WORK) for d in dirs)
    checks[p + "saved_into_first_existing"] = len(dirs) == 2 and norm(expected.get("content")) == norm(dirs[1]) \
        and expected.get("content_from") == "package"
    checks[p + "blender_inbox_empty"] = rec.get("toBlenderLeft") == []
    earlier = {r["request"]["id"] + ".json" for r in rounds[:k] if r.get("request")}
    checks[p + "blender_reply_taken"] = set(rec.get("repliesLeft", ["?"])) <= earlier

    # Blender -> Daz
    request = rec.get("request") or {}
    checks[p + "request_from_blender"] = request.get("id") == expected["request_id"] \
        and norm(request.get("manifest")) == norm(expected["manifest"])
    reply = rec.get("reply") or {}
    info[p + "daz_reply"] = {k2: reply.get(k2) for k2 in ("ok", "message", "seconds")}
    info[p + "load_ms"] = rec.get("loadMs")
    # Blender's Send to Daz: answered at once by the plugin ("loaded"), or left waiting for Load from Blender
    info[p + "send_state"] = expected.get("send_state")
    checks[p + "send_state"] = expected.get("send_state") == ("loaded" if plugin else "pending")
    if plugin:  # the plugin loaded it: this script never ran Load from Blender (its log lines: tests/link_g9.py)
        checks[p + "not_loaded_by_test"] = "menuExecute" not in rec
    else:
        checks[p + "menu_load"] = rec.get("menuExecute") == "true"
    checks[p + "daz_replied"] = reply.get("ok") is True and reply.get("id") == expected["request_id"] \
        and expected["morph"]["label"] in reply.get("message", "")
    checks[p + "daz_inbox_cleared"] = not any(n.startswith(expected["request_id"]) for n in rec.get("toDazLeft", ["?"]))

    # what Daz shows (plan item 4's criteria)
    em = expected["morph"]
    morph = next((m for m in rec.get("morphs", []) if m["name"] == em["name"]), None)
    checks[p + "morph_loaded"] = morph is not None and morph["found"]
    if morph is None or not morph["found"]:
        return tag
    got = {d[0]: d[1:] for d in meas.get("deltas", {}).get(em["name"], [])}
    want = {int(i): d for i, d in em["deltas"].items()}
    worst = max(max(abs(a - b) for a, b in zip(got.get(i, (0, 0, 0)), want.get(i, (0, 0, 0))))
                for i in set(got) | set(want))
    info[p + "delta_error_cm"] = worst
    info[p + "moved_vertices"] = [len(got), len(want)]
    checks[p + "morph_deltas"] = worst <= TOL_DELTA_CM and morph["vertexCount"] == em["vertex_count"]
    info[p + "slider"] = {x: morph[x] for x in ("label", "group", "min", "max", "value")}
    checks[p + "slider"] = (morph["label"] == em["label"] and morph["group"] == em["group"]
                            and morph["min"] == 0 and morph["max"] == 1 and abs(morph["value"] - em["value"]) < 1e-6)
    after = next((m for m in rec.get("afterMenu", []) if m["name"] == em["name"]), {})
    checks[p + "one_modifier"] = after.get("modifiers") == 1 and after.get("deltas") == len(want)

    rot = head = 0.0
    worst_bone = None
    posed = meas.get("posed") or {}
    for name, b in expected["pose"]["bones"].items():
        d = posed.get(name)
        if d is None:
            checks[f"{p}bone_{name}_present"] = False
            continue
        e = rotation_error_deg(d["W"], b["W"])
        if e > rot:
            rot, worst_bone = e, name
        head = max(head, max(abs(x - y) for x, y in zip(d["head"], b["head"])))
    info[p + "pose"] = {"bones": len(expected["pose"]["bones"]), "rotation_error_deg": rot, "worst_bone": worst_bone,
                        "head_error_cm": head}
    checks[p + "pose_rotations"] = bool(posed) and rot <= TOL_DEG
    checks[p + "pose_heads"] = bool(posed) and head <= TOL_HEAD_CM
    ch = rec.get("channels", {})
    info[p + "channels"] = ch
    checks[p + "channels_reached"] = ch.get("missing") == 0 and not ch.get("off")
    warnings = reply.get("warnings", [])
    info[p + "warnings"] = warnings
    checks[p + "warnings"] = len(warnings) == 1 and "is not a Daz content directory" in warnings[0]
    return tag


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        result = json.load(f)
    with open(os.path.join(run, "measured.json"), encoding="ascii") as f:
        measured = json.load(f)
    with open(os.path.join(run, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    checks, info = {}, {}
    checks["daz_steps"] = result["ok"]
    if result["errors"]:
        info["errors"] = result["errors"]
    info["timings_ms"] = result.get("timings")

    plugin = bool(job.get("plugin"))
    quick = bool(job.get("quick"))
    info["plugin_mode"] = plugin
    info["quick_mode"] = quick
    rounds = result.get("rounds", [])
    tags = [check_round(k, rounds, measured.get("rounds", []), job["out"], plugin, checks, info, quick)
            for k in range(len(rounds))]
    checks["both_blenders"] = sorted(tags) == ["52", "53"]

    if quick:  # plan item 12.1: the plugin's one-click item, and when the report dialog is left out
        action = result["info"].get("quickAction")
        info["quick_action"] = action
        checks["quick_action"] = action == {"text": "Send to Blender", "group": "Bridges", "menu": "&File/Send To"}
        quiet = result["info"].get("quietSend") or {}
        info["quiet_send"] = quiet
        checks["quiet_only_when_all_went_through"] = quiet.get("good") is True and len(quiet) == 9 \
            and all(v is False for key, v in quiet.items() if key != "good")

    # the plugin: listed by Daz, and announcing itself in the test mailbox only when the job wants it
    pl = result["info"].get("plugin") or {}
    info["plugin"] = pl
    presence = pl.get("presence") or []
    if plugin:
        checks["plugin_loaded"] = pl.get("version", "").startswith(PLUGIN_VERSION)
        checks["plugin_presence"] = len(presence) == 1 \
            and not validate_mailbox_message(presence[0], "MailboxPresence") \
            and presence[0]["program"] == {"app": "DAZ Studio", "app_version": presence[0]["program"]["app_version"],
                                           "plugin_version": PLUGIN_VERSION} \
            and presence[0]["actions"] == ["import_package"]
    else:
        checks["plugin_silent"] = presence == []

    # daz_run.ps1 points DBB_MAILBOX at the test mailbox, so the instance's default is never the shared one
    paths = result["info"].get("paths") or {}
    info["paths"] = paths
    checks["default_is_test_mailbox"] = bool(paths.get("envMailbox")) \
        and norm(paths["envMailbox"]) == norm(job["mailbox"]) \
        and norm(paths.get("defaultRoot")) == norm(job["mailbox"]) and norm(paths.get("root")) == norm(job["mailbox"])
    # and keeps the sibling DazBlenderMCP's plugin (if installed) off the user's MCP mailbox and from listening
    checks["sibling_mcp_plugin_off"] = paths.get("envDbmcpListen") == "0" \
        and norm(paths.get("envDbmcpMailbox")) == norm(os.path.join(run, "dbmcp-mailbox"))
    # without DBB_MAILBOX the default is under the system temp folder (Blender's too), not this instance's temp folder
    checks["fallback_in_system_temp"] = bool(paths.get("envTemp")) \
        and norm(paths.get("systemTemp")) == norm(paths["envTemp"]) \
        and norm(paths.get("appTemp")) != norm(paths.get("systemTemp"))

    # refusals and edge cases
    ri = result["info"]
    for key, state in (("notListening", "not_listening"), ("stalePresence", "not_listening")):
        v = ri.get(key) or {}
        info[key] = v
        checks[key] = v.get("state") == state and v.get("written") == []
    silent = ri.get("silentListener") or {}
    info["silentListener"] = silent
    checks["silent_listener_withdrawn"] = silent.get("state") == "withdrawn" and silent.get("left") == [] \
        and 3000 <= silent.get("ms", 0) < 10000
    checks["nothing_pending"] = ri.get("nothingPending") is True
    # DAZ Script's claim: one marker, exclusive; withdrawal by the same marker; nothing left behind
    cm = ri.get("claimMarker") or {}
    info["claimMarker"] = cm
    a = (cm.get("ids") or ["?"])[0]
    checks["daz_script_claim_marker"] = cm.get("first") is True and cm.get("second") is None \
        and cm.get("whileClaimed") == [a + ".claim", a + ".json"] and cm.get("hidden") is True \
        and cm.get("claimedCounts") is True and cm.get("withdrawClaimed") is False and cm.get("afterFinish") == [] \
        and cm.get("unclaimedCounts") is False and cm.get("withdrawUnclaimed") is True \
        and cm.get("claimWithdrawn") is None and cm.get("left") == []
    after = ri.get("mailboxAfter") or {}
    info["mailbox_after"] = after
    seeded = [os.path.basename(s) for s in job.get("seeded", [])]
    checks["old_and_foreign_untouched"] = bool(seeded) and after.get("toDaz") == sorted(seeded) \
        and all(os.path.isfile(s) for s in job["seeded"])
    # Daz's replies stay for the check, unless Blender's Send to Daz read (and removed) them as the plugin answered
    replies = [] if plugin else sorted(r["request"]["id"] + ".json" for r in rounds if r.get("request"))
    # while Daz still runs, only the plugin's own presence may be there (tests/link_g9.py checks it goes on exit)
    own = [f"daz-{presence[0]['pid']}.json"] if plugin and len(presence) == 1 else []
    checks["mailbox_clean"] = after.get("toBlender") == [] and after.get("presence") == own \
        and after.get("replies") == replies

    dirs = ri.get("contentDirs", [])
    # installed mode (tests/link_g9.py --installed) maps the release's content folder for this session on purpose
    mapped = norm(job["content"]) if job.get("content") else None
    checks["work_not_a_content_dir"] = bool(dirs) and not any(
        norm(d).startswith(WORK) and norm(d) != mapped for d in dirs)
    # plan item 12.2: without a test's own folders a package lists Daz's content directories, in Daz's order
    listed = ri.get("packageContentDirs")
    checks["package_lists_daz_content_dirs"] = bool(dirs) and listed == [
        d.replace("\\", "/").rstrip("/") for d in dirs]
    written = [os.path.join(lib, f) for lib in LIBRARIES for f in OUR_FOLDERS if os.path.exists(os.path.join(lib, f))]
    checks["libraries_untouched"] = not written
    if written:
        info["written_into_libraries"] = written
    print(json.dumps({"checks": checks, "info": info}, indent=1))
    failed = [k for k, v in checks.items() if not v]
    print("FAILED: " + ", ".join(failed) if failed else "all passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
