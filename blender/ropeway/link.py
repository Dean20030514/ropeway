# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""One-click send through the mailbox (spec/MAILBOX.md, dbb_format.mailbox: root plan item 69).

Receiving: import_request() imports the package a request of Daz Studio's "Send to Blender" names, the way File > Import
does; the listener (listen.py) claims the request, calls it and replies. Sending: after "Export to Daz" has written a
package, a request in Daz's inbox asks Daz Studio's plugin to load it; without a listening Daz the request waits for
"Load from Blender". The buttons send without waiting (plan item 12.3): a timer polls for Daz's answer and the sidebar
shows it. Background Blender (blender -b) runs no timers: tests call poll_sent() directly.
"""

import os
import tempfile
import time

import bpy

from . import exporter, importer, rollback
from .ai import tools
from .dbb_format import mailbox

POLL_S = 0.2
REPLY_WAIT_S = 60.0

UNDO_NAME = "Import from Daz Studio"

_state = {"last": "", "warnings": []}
# the last send_to_daz: {"request", "state", "text", "reply"}; the reply file is gone once read, so it is kept here
_sent = {}
# while send_to_daz waits for Daz: {"root", "id", "started", "claimed", "claim_wait_s", "reply_wait_s"}
_wait = {}


def sender():
    return {"app": "Blender", "app_version": bpy.app.version_string, "plugin_version": exporter.PLUGIN_VERSION}


def mailbox_root():
    """The mailbox folder: `$ROPEWAY_MAILBOX` (or its old name `$DBB_MAILBOX`), else %USERPROFILE%\\.ropeway\\mailbox,
    the folder Daz Studio's side finds too (no preference: a folder set only in Blender left the two programs unable to
    see each other)."""
    return mailbox.default_root()


def package_root():
    """Where a package for Daz Studio goes that belongs to no imported one: the system temp folder, or beside a mailbox
    that the environment moved (tests)."""
    if any(os.environ.get(name) for name in mailbox.ENVS):
        return os.path.join(os.path.dirname(mailbox_root()), "to-daz")
    return os.path.join(tempfile.gettempdir(), "Ropeway", "to-daz")


def last_message():
    return _state["last"]


def last_warnings():
    """What the package last_message() is about came in with (none after another message)."""
    return list(_state["warnings"])


def last_sent():
    """What the last send_to_daz sent and got: {"request", "state", "text", "reply"} ({} before the first)."""
    return dict(_sent)


def _note(text, warnings=()):
    _state.update(last=text, warnings=list(warnings))
    for line in (text, *warnings):
        print(f"Ropeway: {line}")


# ---------------------------------------------------------------- receiving

def import_request(request):
    """Rule M18: import the package `request` names; one that fails is taken back (rollback.py). Returns what the
    reply says: (ok, message, warnings)."""
    warnings = []
    try:
        folder = os.path.dirname(request["manifest"])
        opts = request["options"]
        with bpy.context.temp_override(**tools.override()):
            result = rollback.import_package(
                rollback.Snapshot(bpy.context), folder, bpy.context,
                apply_daz_pose=bool(opts.get("apply_daz_pose", True)), subdivision=bool(opts.get("subdivision", True)),
                animation=bool(opts.get("animation", True)), set_timeline=bool(opts.get("set_timeline", True)))
        tools.push_undo(UNDO_NAME)
        made = [o["object"] for o in result["objects"].values()] + \
            [c["object"] for c in (result.get("cameras") or {}).values()] + \
            [x["objects"][0] for x in (result.get("lights") or {}).values()]
        labels = ", ".join(made[:3])
        more = len(made) - 3
        ok = True
        done = {"pose": "posed", "sliders": "added sliders to"}.get(result.get("update"), "imported")
        message = f"Blender {done} {importer.what_imported(result)}: {labels}" + (f" and {more} more" if more > 0 else "")
        warnings = [str(w) for w in result["warnings"]]
    except rollback.Failed as e:
        ok, message = False, f"Blender could not import it: {e}"
        if not e.clean:  # what stayed can be undone
            tools.push_undo(f"{UNDO_NAME} (failed)")
    except Exception as e:  # the reply says why; the listener goes on
        ok, message = False, f"Blender could not import it: {type(e).__name__}: {e}"
    count = f" ({len(warnings)} warning{'' if len(warnings) == 1 else 's'})" if warnings else ""
    _note(message + count, warnings)
    return ok, message, warnings


# ---------------------------------------------------------------- sending

WAITING_TEXT = "Waiting for Daz Studio to load it"


def send_to_daz(root, manifest, options=None, claim_wait_s=mailbox.CLAIM_WAIT_S, reply_wait_s=REPLY_WAIT_S,
                sleep=time.sleep, wait=True):
    """Ask Daz Studio to load the package at `manifest`. Returns (state, text) for the user.

    state: "loaded" / "failed" (Daz replied), "pending" (no Daz listens, or none claimed it in time: the request
    stays for the plugin or for Load from Blender), "no_reply" (claimed, no reply yet).
    wait=False (the buttons): returns at once, "waiting" while a listening Daz has not answered; poll_sent() (a timer
    in an interactive Blender) settles it, and last_sent(), sent_status() and last_message() then say how.
    """
    _stop_polling()
    _sent.clear()
    _wait.clear()
    request = mailbox.send_request(root, "daz", manifest, sender(), options)
    _sent.update(request=request, state=None, text="", reply=None)
    if not mailbox.listeners(root, "daz"):
        return _settle("pending", "Daz Studio is not listening: in Daz Studio run Load from Blender, "
                                  "it loads this package without asking for a file")
    _wait.update(root=root, id=request["id"], started=time.monotonic(), claimed=None, claim_wait_s=claim_wait_s,
                 reply_wait_s=reply_wait_s)
    if not wait:
        _sent.update(state="waiting", text=WAITING_TEXT)
        if not bpy.app.background:
            bpy.app.timers.register(_poll_tick, first_interval=POLL_S)
        return "waiting", WAITING_TEXT
    while True:
        settled = poll_sent()
        if settled is not None:
            return settled
        sleep(0.1)


def poll_sent():
    """One look at the request send_to_daz waits on: its (state, text) once Daz answered or the wait ran out, else
    None (also when nothing waits)."""
    if not _wait:
        return None
    root, rid = _wait["root"], _wait["id"]
    reply = mailbox.read_reply(root, rid)
    if reply is not None:
        return _settle("loaded" if reply["ok"] else "failed", mailbox.reply_text(reply) + (
            f" ({len(reply['warnings'])} warnings: " + "; ".join(reply["warnings"][:3]) + ")"
            if reply["warnings"] else ""), reply)
    now = time.monotonic()
    if _wait["claimed"] is None and mailbox.is_claimed(root, "daz", rid):
        _wait["claimed"] = now
    if _wait["claimed"] is None and now - _wait["started"] > _wait["claim_wait_s"]:
        return _settle("pending", "Daz Studio did not take the package within "
                                  f"{_wait['claim_wait_s']:.0f} s (busy?); it loads it when it can, or run Load from "
                                  "Blender")
    if _wait["claimed"] is not None and now - _wait["claimed"] > _wait["reply_wait_s"]:
        return _settle("no_reply", "Daz Studio took the package but has not answered yet")
    return None


def _settle(state, text, reply=None):
    _wait.clear()
    _sent.update(state=state, text=text, reply=reply)
    _note(f"Send to Daz: {text}")
    return state, text


def _poll_tick():
    """The timer behind a send that did not wait: polls until Daz answered, then redraws the sidebar and stops."""
    try:
        settled = poll_sent()
    except Exception as e:  # an unreadable reply: say so instead of polling forever
        settled = _settle("failed", f"cannot read Daz Studio's answer: {type(e).__name__}: {e}")
    if settled is None and _wait:
        return POLL_S
    for window in getattr(bpy.context.window_manager, "windows", []):
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()
    return None


def _stop_polling():
    if bpy.app.timers.is_registered(_poll_tick):
        bpy.app.timers.unregister(_poll_tick)


def sent_status():
    """(text, icon) about the last send to Daz Studio for the sidebar, or None before the first."""
    state = _sent.get("state")
    if not state:
        return None
    icon = {"waiting": "TIME", "loaded": "CHECKMARK", "failed": "ERROR"}.get(state, "INFO")
    return _sent["text"], icon


def daz_status(root):
    """A line about Daz Studio's side, for the panel."""
    found = mailbox.listeners(root, "daz", clean=False)
    if found:
        program = found[0]["program"]
        return f"Daz Studio {program['app_version']} is listening (plugin {program['plugin_version']})"
    return "Daz Studio is not listening (Load from Blender picks up what is sent)"


def daz_versions_differ(root):
    """The listening Daz Studio plugin versions that differ from this extension's (plan item 11.1), else []."""
    return mailbox.other_versions(mailbox.listeners(root, "daz", clean=False), exporter.PLUGIN_VERSION)
