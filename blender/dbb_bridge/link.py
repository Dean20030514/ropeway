# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""One-click send through the mailbox (format/SPEC.md "Mailbox", dbb_format/mailbox.py).

Listening: a persistent timer keeps Blender's presence fresh and imports every package Daz Studio's "Send to Blender"
asks for, the way File > Import does, then replies. Sending: after "Export to Daz" has written a package, a request in
Daz's inbox asks Daz Studio's plugin to load it; without a listening Daz the request waits for "Load from Blender".
The buttons send without waiting (plan item 12.3): a timer polls for Daz's answer and the sidebar shows it.
Background Blender (blender -b) never listens or polls by itself: tests call start(), handle_next(), stop() and
poll_sent() directly.
"""

import atexit
import os
import time

import bpy

from . import exporter, importer
from .dbb_format import mailbox

TICK_S = 0.5
POLL_S = 0.2
REPLY_WAIT_S = 60.0

_state = {"root": None, "started": None, "presence_at": 0.0, "last": "", "handled": 0}
# the last send_to_daz: {"request", "state", "text", "reply"}; the reply file is gone once read, so it is kept here
_sent = {}
# while send_to_daz waits for Daz: {"root", "id", "started", "claimed", "claim_wait_s", "reply_wait_s"}
_wait = {}


def sender():
    return {"app": "Blender", "app_version": bpy.app.version_string, "plugin_version": exporter.PLUGIN_VERSION}


def mailbox_root():
    """The mailbox folder: `$DBB_MAILBOX`, else the system temp one, the folder Daz Studio's side finds too (no
    preference: a folder set only in Blender left the two programs unable to see each other)."""
    return mailbox.default_root()


def is_listening():
    return _state["root"] is not None


def last_message():
    return _state["last"]


def last_sent():
    """What the last send_to_daz sent and got: {"request", "state", "text", "reply"} ({} before the first)."""
    return dict(_sent)


def _note(text):
    _state["last"] = text
    print(f"DazBlenderBridge: {text}")


# ---------------------------------------------------------------- listening

def start(root):
    """Listen on `root`: write the presence now; in an interactive Blender also register the timer."""
    if _state["root"] == root:
        return
    stop()
    os.makedirs(root, exist_ok=True)
    _state.update(root=root, started=mailbox.utc(), presence_at=0.0)
    refresh_presence(force=True)
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=TICK_S, persistent=True)


def stop():
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    if _state["root"] is not None:
        mailbox.remove_presence(_state["root"], "blender")
    _state.update(root=None, started=None)


def refresh_presence(force=False):
    now = time.monotonic()
    if _state["root"] is None or (not force and now - _state["presence_at"] < mailbox.REFRESH_S - 1.0):
        return
    try:
        mailbox.write_presence(_state["root"], "blender", sender(), started=_state["started"])
        _state["presence_at"] = now
    except OSError as e:  # a full or vanished temp folder: keep Blender working
        _note(f"cannot write the mailbox presence: {e}")


def _tick():
    try:
        refresh_presence()
        handle_next()
    except Exception as e:  # never let the timer die
        _note(f"listener error: {type(e).__name__}: {e}")
    return TICK_S


def _window_override():
    """Arguments for context.temp_override: the first window with a 3D view, so operators find their context."""
    wm = bpy.context.window_manager
    for window in getattr(wm, "windows", []):
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                region = next((r for r in area.regions if r.type == "WINDOW"), None)
                return {"window": window, "area": area, "region": region}
        return {"window": window}
    return {}


def handle_next(root=None):
    """Claim and import the oldest pending request for Blender. Returns its reply, or None when there was none."""
    root = root or _state["root"]
    if root is None:
        return None
    for path in mailbox.pending(root, "blender"):
        claimed = mailbox.claim(path)
        if claimed is None:
            continue  # another Blender took it
        request_id = mailbox.request_id_of(claimed)
        t0 = time.monotonic()
        warnings = []
        try:
            request = mailbox.read_claimed(claimed)
            if request["action"] != "import_package":
                raise mailbox.MailboxError(f"unknown action {request['action']!r}")
            folder = os.path.dirname(request["manifest"])
            opts = request["options"]
            override = _window_override()
            with bpy.context.temp_override(**override):
                result = importer.import_package(
                    folder, bpy.context, apply_daz_pose=bool(opts.get("apply_daz_pose", True)),
                    subdivision=bool(opts.get("subdivision", True)), animation=bool(opts.get("animation", True)),
                    set_timeline=bool(opts.get("set_timeline", True)))
                if override:
                    bpy.ops.ed.undo_push(message="Import from Daz Studio")
            made = [o["object"] for o in result["objects"].values()] + \
                [c["object"] for c in (result.get("cameras") or {}).values()]
            labels = ", ".join(made[:3])
            more = len(made) - 3
            ok = True
            done = {"pose": "posed", "sliders": "added sliders to"}.get(result.get("update"), "imported")
            cams = len(result.get("cameras") or {})
            what = " and ".join(([f"{len(result['objects'])} objects"] if result["objects"] or not cams else [])
                                + ([f"{cams} cameras"] if cams else []))
            message = f"Blender {done} {what}: {labels}" + (f" and {more} more" if more > 0 else "")
            warnings = list(result["warnings"])
        except Exception as e:  # the reply says why; the listener goes on
            ok, message = False, f"Blender could not import it: {type(e).__name__}: {e}"
        try:
            reply = mailbox.write_reply(root, request_id, sender(), ok, message, warnings, time.monotonic() - t0)
        finally:
            mailbox.finish(claimed)
        _state["handled"] += 1
        _note(message)
        return reply
    return None


@atexit.register
def _remove_presence_at_exit():
    if _state["root"] is not None:
        mailbox.remove_presence(_state["root"], "blender")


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
        return _settle("loaded" if reply["ok"] else "failed", reply["message"] + (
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
