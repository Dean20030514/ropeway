"""One-click send through the mailbox (format/SPEC.md "Mailbox", dbb_format/mailbox.py).

Listening: a persistent timer keeps Blender's presence fresh and imports every package Daz Studio's "Send to Blender"
asks for, the way File > Import does, then replies. Sending: after "Export to Daz" has written a package, a request in
Daz's inbox asks Daz Studio's plugin to load it; without a listening Daz the request waits for "Load from Blender".
Background Blender (blender -b) never listens by itself: tests call start(), handle_next() and stop() directly.
"""

import atexit
import os
import time

import bpy

from . import exporter, importer
from .dbb_format import mailbox

TICK_S = 0.5
REPLY_WAIT_S = 60.0

_state = {"root": None, "started": None, "presence_at": 0.0, "last": "", "handled": 0}
# the last send_to_daz: {"request", "state", "text", "reply"}; the reply file is gone once read, so it is kept here
_sent = {}


def sender():
    return {"app": "Blender", "app_version": bpy.app.version_string, "plugin_version": exporter.PLUGIN_VERSION}


def root_from(prefs):
    """The mailbox folder: the preference when set, else `$DBB_MAILBOX` or the system temp one."""
    custom = getattr(prefs, "mailbox_dir", "") if prefs is not None else ""
    return os.path.abspath(bpy.path.abspath(custom)) if custom else mailbox.default_root()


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
            labels = ", ".join(o["object"] for o in list(result["objects"].values())[:3])
            more = len(result["objects"]) - 3
            ok = True
            message = f"Blender imported {len(result['objects'])} objects: {labels}" + (f" and {more} more" if more > 0 else "")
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

def send_to_daz(root, manifest, options=None, claim_wait_s=mailbox.CLAIM_WAIT_S, reply_wait_s=REPLY_WAIT_S,
                sleep=time.sleep):
    """Ask Daz Studio to load the package at `manifest`. Returns (state, text) for the user.

    state: "loaded" / "failed" (Daz replied), "pending" (no Daz listens, or none claimed it in time: the request
    stays for the plugin or for Load from Blender), "no_reply" (claimed, no reply yet).
    """
    _sent.clear()
    request = mailbox.send_request(root, "daz", manifest, sender(), options)
    _sent.update(request=request, state=None, text="", reply=None)

    def done(state, text, reply=None):
        _sent.update(state=state, text=text, reply=reply)
        return state, text

    rid = request["id"]
    if not mailbox.listeners(root, "daz"):
        return done("pending", "Daz Studio is not listening: in Daz Studio run Load from Blender, "
                               "it loads this package without asking for a file")
    start_t = time.monotonic()
    claimed_t = None
    while True:
        reply = mailbox.read_reply(root, rid)
        if reply is not None:
            return done("loaded" if reply["ok"] else "failed", reply["message"] + (
                f" ({len(reply['warnings'])} warnings: " + "; ".join(reply["warnings"][:3]) + ")"
                if reply["warnings"] else ""), reply)
        now = time.monotonic()
        if claimed_t is None and mailbox.is_claimed(root, "daz", rid):
            claimed_t = now
        if claimed_t is None and now - start_t > claim_wait_s:
            return done("pending", "Daz Studio did not take the package within "
                                   f"{claim_wait_s:.0f} s (busy?); it loads it when it can, or run Load from Blender")
        if claimed_t is not None and now - claimed_t > reply_wait_s:
            return done("no_reply", "Daz Studio took the package but has not answered yet")
        sleep(0.1)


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
