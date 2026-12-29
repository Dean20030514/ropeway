# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""One-click send through the mailbox (spec/MAILBOX.md, dbb_format.mailbox: root plan item 69).

Receiving: import_request() imports the package a request of Daz Studio's "Send to Blender" names, the way File > Import
does; the listener (listen.py) claims the request, calls it and replies. unsent() is the package nobody took, for the
sidebar's Import Sent Package (rule M20). Sending: after "Export to Daz" has written a
package, a request in Daz's inbox asks Daz Studio's plugin to load it; without a listening Daz it is set aside for
"Load from Blender". The buttons send without waiting (plan item 12.3): a timer polls for Daz's answer and the sidebar
shows it, however late it comes (root plan item 118). Background Blender (blender -b) runs no timers: tests call
poll_sent() directly.
"""

import os
import tempfile
import time

import bpy

from . import exporter, importer, picture, resend, rollback
from .ai import tools
from .dbb_format import mailbox
from .language import some

POLL_S = 0.2
SLOW_POLL_S = 3.0
REPLY_WAIT_S = 60.0
UNSENT_S = 24 * 3600.0

UNDO_NAME = "Import from Daz Studio"

_state = {"last": "", "warnings": [], "unsure": None}
# the last send_to_daz: {"request", "state", "text", "reply"}; the reply file is gone once read, so it is kept here
_sent = {}
# what send_to_daz waits for: request id -> {"root", "manifest", "started", "claimed": when it was seen claimed, "kept":
# it is set aside for Load from Blender, "told": the user knows that it takes long, "claim_wait_s", "on_failed"}
_waits = {}


def sender():
    return {"app": "Blender", "app_version": bpy.app.version_string, "plugin_version": exporter.PLUGIN_VERSION}


def mailbox_root():
    """The mailbox folder: `$ROPEWAY_MAILBOX`, else %USERPROFILE%\\.ropeway\\mailbox,
    the folder Daz Studio's side finds too (no preference: a folder set only in Blender left the two programs unable to
    see each other)."""
    return mailbox.default_root()


def package_root():
    """Where a package for Daz Studio goes that belongs to no imported one: the system temp folder, or beside a mailbox
    that the environment moved (tests)."""
    if os.environ.get(mailbox.ENV):
        return os.path.join(os.path.dirname(mailbox_root()), "to-daz")
    return os.path.join(tempfile.gettempdir(), "Ropeway", "to-daz")


def last_message():
    return _state["last"]


def last_warnings():
    """What the package last_message() is about came in with (none after another message)."""
    return list(_state["warnings"])


def unsure():
    """The request last_message() is about when it only failed for what an update would lose (resend.Unsure): the
    sidebar's Update Anyway goes on with it. None after another message."""
    return _state["unsure"]


def last_sent():
    """What the last send_to_daz sent and got: {"request", "state", "text", "reply"} ({} before the first)."""
    return dict(_sent)


def show_message(text, warnings=(), unsure=None):
    """The message, its warnings and unsure() the sidebar shows from now on; the texts go to the system console too."""
    _state.update(last=text, warnings=list(warnings), unsure=unsure)
    for line in (text, *warnings):
        print(f"Ropeway: {line}")


def forget():
    """No message and nothing to wait for any more: another file is opened, and what they were about is gone."""
    _state.update(last="", warnings=[], unsure=None)
    _sent.clear()
    _waits.clear()


# ---------------------------------------------------------------- receiving

def note_unsure(manifest, error, materials=False):
    """File > Import could not update a figure (`error`, rollback.Failed): when it could with what was sculpted lost,
    the sidebar offers that. `materials`: its materials were to be updated too."""
    if isinstance(error.__cause__, resend.Unsure):
        show_message(str(error), unsure={"manifest": manifest, "options": {"update_figure": True,
                                                                           "update_materials": materials}})


def looked(result):
    """How many materials the update with the import result `result` changed."""
    return sum(len(o["updated"].get("materials", {}).get("updated", ())) for o in result["objects"].values()
               if o.get("updated"))


def import_request(request, lose_sculpts=False):
    """Rule M18: import the package `request` names; one that fails is taken back (rollback.py). The scene's world,
    exposure, camera and render size become the package's when the scene has nothing from Daz Studio yet, or when the
    request says so, and with the exposure the view's colors, unless the preferences say not to. What else becomes of the
    scene: picture.after_import. `lose_sculpts`: importer.import_package's. Returns what the reply says: (ok, message,
    warnings)."""
    warnings, unsure_of = [], None
    try:
        folder = os.path.dirname(request["manifest"])
        opts = request["options"]
        addon = bpy.context.preferences.addons.get(__package__)
        with bpy.context.temp_override(**tools.override()):
            first = not importer.has_daz_content(bpy.context.scene)
            result = rollback.import_package(
                rollback.Snapshot(bpy.context), folder, bpy.context,
                apply_daz_pose=bool(opts.get("apply_daz_pose", True)), subdivision=bool(opts.get("subdivision", True)),
                animation=bool(opts.get("animation", True)), set_timeline=bool(opts.get("set_timeline", True)),
                set_camera=bool(opts.get("set_camera", first)), set_world=bool(opts.get("set_world", first)),
                match_colors=bool(opts.get("match_colors", getattr(addon and addon.preferences, "match_colors", True))),
                update_figure=bool(opts.get("update_figure", False)),
                update_materials=bool(opts.get("update_materials", False)), lose_sculpts=lose_sculpts)
            notes, more = picture.after_import(bpy.context, result, first, bool(opts.get("replace_scene", False)))
        tools.push_undo(UNDO_NAME)
        made = [o["object"] for o in result["objects"].values()] + \
            [c["object"] for c in (result.get("cameras") or {}).values()] + \
            [x["objects"][0] for x in (result.get("lights") or {}).values()]
        what, labels = importer.what_imported(result), some(made, 3)
        ok = True
        message = {"pose": f"Blender posed {what}: {labels}",
                   "sliders": f"Blender added sliders to {what}: {labels}",
                   "shape": f"Blender updated the shape of {labels}",
                   "materials": f"Blender updated {looked(result)} materials of {labels}",
                   "shape and materials": f"Blender updated the shape and {looked(result)} materials of {labels}"}.get(
            result.get("update"), f"Blender imported {what}: {labels}")
        message = "; ".join([message, *notes])
        warnings = [str(w) for w in result["warnings"]] + more
    except rollback.Failed as e:
        ok, message = False, f"Blender could not import it: {e}"
        if isinstance(e.__cause__, resend.Unsure):
            unsure_of = request
        if not e.clean:  # what stayed can be undone
            tools.push_undo(f"{UNDO_NAME} (failed)")
    except Exception as e:  # the reply says why; the listener goes on
        ok, message = False, f"Blender could not import it: {type(e).__name__}: {e}"
    show_message(f"{message} (warnings: {len(warnings)})" if warnings else message, warnings, unsure_of)
    return ok, message, warnings


def _unsent_path(root):
    return os.path.join(root, "unsent", "blender.json")


def unsent(root):
    """Rule M20: (request, when) of the last package Daz Studio wrote for a Blender that did not take it, None when
    there is none, it is older than a day or its files are gone."""
    path = _unsent_path(root)
    try:
        when = os.path.getmtime(path)
        if not 0 <= time.time() - when < UNSENT_S:
            return None
        request = mailbox.read_message(path, "Request")
    except (OSError, mailbox.MailboxError):
        return None
    return (request, when) if os.path.isfile(request.get("manifest", "")) else None


def forget_unsent(root, manifest):
    """`manifest` is in Blender now: no longer offered."""
    found = unsent(root)
    if found and os.path.normcase(os.path.abspath(found[0]["manifest"])) == os.path.normcase(os.path.abspath(manifest)):
        try:
            os.remove(_unsent_path(root))
        except OSError:
            pass  # offered once more: harmless


# ---------------------------------------------------------------- sending

WAITING_TEXT = "Waiting for Daz Studio to load it"


def send_to_daz(root, manifest, options=None, claim_wait_s=mailbox.CLAIM_WAIT_S, on_failed=None):
    """Ask Daz Studio to load the package at `manifest`. Returns (state, text) for the user, at once: "pending" (no Daz
    listens: it is set aside for Load from Blender, rule M20) or "waiting".

    poll_sent() (a timer in an interactive Blender) goes on looking at it until Daz has loaded it or could not, and
    last_sent(), sent_status() and last_message() say how it stands: "loaded" / "failed" (Daz replied), "pending" (none
    claimed it in time, or it waits for Load from Blender), "no_reply" (claimed, no reply yet). `on_failed()` is called
    when Daz replied that it could not load it, or when a later export writes over the package (give_way).
    """
    request = mailbox.send_request(root, "daz", manifest, sender(), options)
    rid, manifest = request["id"], request["manifest"]
    mailbox.forget_unsent(root, "daz", manifest)  # it is this one now
    _sent.clear()
    _sent.update(request=request, state="waiting", text=WAITING_TEXT, reply=None)
    _waits[rid] = {"root": root, "manifest": manifest, "started": time.monotonic(), "claimed": None, "kept": False,
                   "told": False, "claim_wait_s": claim_wait_s, "on_failed": on_failed}
    if not bpy.app.background and not bpy.app.timers.is_registered(_poll_tick):
        bpy.app.timers.register(_poll_tick, first_interval=POLL_S)
    if not mailbox.listeners(root, "daz") and mailbox.set_aside(root, "daz", rid):
        _waits[rid]["kept"] = True
        return _tell(rid, "pending", "Daz Studio is not listening: open the scene there and run Load from Blender, it "
                                     "offers this package")
    return "waiting", WAITING_TEXT


def give_way(manifest):
    """The package at `manifest` is about to be written again: one sent before that Daz Studio has not taken is no longer
    offered, and what its export noted as being in Daz goes back, so that the next has it."""
    for rid, w in list(_waits.items()):
        if os.path.normcase(os.path.abspath(w["manifest"])) != os.path.normcase(os.path.abspath(manifest)):
            continue
        if not w["kept"] and not mailbox.set_aside(w["root"], "daz", rid):
            continue  # Daz Studio is loading it
        mailbox.forget_unsent(w["root"], "daz", manifest)
        del _waits[rid]
        if w["on_failed"]:
            w["on_failed"]()


def poll_sent():
    """One look at what send_to_daz waits for: the (state, text) of what came of one, None when nothing is new."""
    news = None
    for rid, w in list(_waits.items()):
        try:
            news = _look(rid, w) or news
        except (OSError, mailbox.MailboxError) as e:  # an unreadable reply: say so instead of looking forever
            del _waits[rid]
            news = _tell(rid, "failed", f"cannot read Daz Studio's answer: {type(e).__name__}: {e}")
    return news


def _look(rid, w):
    root = w["root"]
    there = w["kept"] and _is_kept(root, rid)
    reply = mailbox.read_reply(root, rid)
    if reply is not None:
        text, warnings = mailbox.reply_text(reply), reply["warnings"]
        if warnings:
            text = f"{text} ({len(warnings)} warnings: {'; '.join(warnings[:3])})"
        if not reply["ok"] and _is_kept(root, rid):  # its figure is not in the scene: Load from Blender offers it
            w["kept"] = True
            return _tell(rid, "pending", text, reply)
        del _waits[rid]
        if reply["ok"]:
            mailbox.forget_unsent(root, "daz", w["manifest"])
        elif w["on_failed"]:
            w["on_failed"]()
        return _tell(rid, "loaded" if reply["ok"] else "failed", text, reply)
    if w["kept"]:
        if not there:  # nobody loaded it: too old
            del _waits[rid]
        return None
    now = time.monotonic()
    if w["claimed"] is None and mailbox.is_claimed(root, "daz", rid):
        w.update(claimed=now, told=False)
    if not mailbox.listeners(root, "daz", clean=False) and mailbox.set_aside(root, "daz", rid, orphan=True):
        w["kept"] = True
        return _tell(rid, "pending", "Daz Studio was closed before it loaded the package: open the scene there and run "
                                     "Load from Blender, it offers this package")
    if w["told"]:
        return None
    if w["claimed"] is None and now - w["started"] > w["claim_wait_s"]:
        w["told"] = True
        return _tell(rid, "pending", f"Daz Studio did not take the package within {w['claim_wait_s']:.0f} s (busy?); it "
                                     "loads it when it can, or run Load from Blender")
    if w["claimed"] is not None and now - w["claimed"] > REPLY_WAIT_S:
        w["told"] = True
        return _tell(rid, "no_reply", "Daz Studio took the package but has not answered yet")
    return None


def _is_kept(root, rid):
    return os.path.isfile(os.path.join(root, "unsent", "daz", f"{rid}.json"))


def _tell(rid, state, text, reply=None):
    if _sent["request"]["id"] == rid:  # not about one before the last
        _sent.update(state=state, text=text, reply=reply)
    show_message(f"Send to Daz: {text}")
    return state, text


def _poll_tick():
    """The timer behind the sends: looks until Daz answered each (slowly once the user was told how it stands), and
    redraws the sidebar at news."""
    if poll_sent() is not None:
        for window in getattr(bpy.context.window_manager, "windows", []):
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()
    if not _waits:
        return None
    return SLOW_POLL_S if all(w["kept"] or w["told"] for w in _waits.values()) else POLL_S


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
