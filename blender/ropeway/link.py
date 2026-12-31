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

import ctypes
import json
import os
import sys
import tempfile
import time

import bpy

from . import again, exporter, importer, picture, rollback, sent
from .ai import tools
from .dbb_format import mailbox
from .language import some

POLL_S = 0.2
SLOW_POLL_S = 3.0
REPLY_WAIT_S = 60.0
UNSENT_S = 24 * 3600.0

UNDO_NAME = "Import from Daz Studio"

_state = {"last": "", "warnings": [], "notes": [], "asks": None, "at_rest": None, "failed": False}
# the last send_to_daz: {"request", "state", "text", "reply"}; the reply file is gone once read, so it is kept here
_sent = {}
# what send_to_daz waits for: request id -> {"root", "manifest", "started", "claimed": when it was seen claimed, "kept":
# it is set aside for Load from Blender, "told": the user knows that it takes long, "claim_wait_s", "marks", "parts"}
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


def lasting_root():
    """Where a package goes whose pictures Daz Studio's scene goes on reading: beside the .blend, or in the user's
    documents while it is not saved."""
    if bpy.data.filepath:
        return os.path.join(os.path.dirname(bpy.data.filepath), "to-daz")
    if os.environ.get(mailbox.ENV):
        return package_root()
    documents = os.path.join(os.path.expanduser("~"), "Documents")
    if sys.platform == "win32":  # it may be another folder (OneDrive)
        found = ctypes.create_unicode_buffer(260)
        if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, found) == 0:  # CSIDL_PERSONAL
            documents = found.value
    return os.path.join(documents, "Ropeway", "to-daz")


def last_message():
    return _state["last"]


def last_warnings():
    """What is not as it should be with what last_message() is about (none after another message)."""
    return list(_state["warnings"])


def last_notes():
    """What else is worth knowing about it, with nothing to do for the user (importer.Report.note)."""
    return list(_state["notes"])


def last_icon():
    """How the sidebar marks last_message()."""
    return "CANCEL" if _state["failed"] else "CHECKMARK"


def asks():
    """The again.Question that came with last_message() while it can still be asked, else None."""
    question = _state["asks"]
    return question if question is not None and question.open() else None


def keep_both():
    """The user has answered asks(): what is in the scene stays."""
    _state.update(asks=None)


def at_rest():
    """What the clothing dialog was to export when last_message() refused it for the figure's pose (daz.py), else None."""
    return _state["at_rest"]


def last_sent():
    """What the last send_to_daz sent and got: {"request", "state", "text", "reply"} ({} before the first)."""
    return dict(_sent)


def show_message(text, warnings=(), notes=(), asks=None, at_rest=None, failed=False):
    """The message, its warnings, its notes, asks() and at_rest() the sidebar shows from now on; the texts go to the
    system console too. `failed`: it says that something could not be done."""
    _state.update(last=text, warnings=list(warnings), notes=list(notes), asks=asks, at_rest=at_rest, failed=failed)
    for line in (text, *warnings, *notes):
        print(f"Ropeway: {line}")


def no_message():
    """No message until the next; how it stands with what was sent to Daz Studio is still shown."""
    _state.update(last="", warnings=[], notes=[], asks=None, at_rest=None, failed=False)


def dismiss():
    """The user has read it: no message until the next. Daz Studio's answer to what was sent is one."""
    no_message()
    if _sent:
        _sent["state"] = None


def forget():
    """No message and nothing to wait for any more: another file is opened, and what they were about is gone."""
    dismiss()
    _sent.clear()
    _waits.clear()
    sent.forget()


# ---------------------------------------------------------------- receiving

def looked(result):
    """How many materials the update with the import result `result` changed."""
    return sum(len(o["updated"].get("materials", {}).get("updated", ())) for o in result["objects"].values()
               if o.get("updated"))


def default_look(context):
    """The import options for the scene's own look, unless a request or the user says otherwise (rule M18): the
    package's world, exposure, camera and render size when the scene has nothing from Daz Studio yet; with the exposure
    the view's colors, unless the preferences say not to."""
    first = not importer.has_daz_content(context.scene)
    addon = context.preferences.addons.get(__package__)
    return {"set_camera": first, "set_world": first,
            "match_colors": bool(getattr(addon and addon.preferences, "match_colors", True))}


def unfinished(e):
    """The warning for an import that is in the scene, when something that follows it failed with `e`."""
    return f"It is in the scene, but not all that follows an import was done: {type(e).__name__}: {e}"


def _removed(names):
    """What to say of the objects again.Question.remove names: (sentences for the message, warnings, notes)."""
    figures, gone, changed, new = names
    done = [f"{some(figures)}, which came in beside it, is deleted"]
    if gone:
        done.append(f"so are the cameras, lights and props that were there already: {some(gone)}")
    return done, [f"Changed since they came in, so they stay: {some(changed)}"] if changed else [], \
        [f"New in this package, so they stay: {some(new)}"] if new else []


def import_request(request):
    """Rule M18: import the package `request` names; one that fails is taken back (rollback.py). The scene's look:
    default_look; what else becomes of the scene: picture.after_import.
    `request` of an again.Question ("again"): the figures it is about are updated, and the ones that came in deleted.
    Returns what the reply says: (ok, message, warnings); the notes stay in Blender (last_notes)."""
    warnings, notes, question = [], [], request.get("again")
    if question is not None and (not question.open() or question.changed(bpy.context)):
        message = f"{question.new} was changed since it came in, so nothing was done: both figures stay"
        show_message(message, failed=True)
        return False, message, []
    try:
        folder = os.path.dirname(request["manifest"])
        opts = request["options"]
        with bpy.context.temp_override(**tools.override()):
            first = not importer.has_daz_content(bpy.context.scene)
            look = {k: bool(opts.get(k, v)) for k, v in default_look(bpy.context).items()}
            snapshot = rollback.Snapshot(bpy.context)
            result = rollback.import_package(
                snapshot, folder, bpy.context,
                apply_daz_pose=bool(opts.get("apply_daz_pose", True)), subdivision=bool(opts.get("subdivision", True)),
                animation=bool(opts.get("animation", True)), set_timeline=bool(opts.get("set_timeline", True)),
                **look, update_figure=bool(opts.get("update_figure", False)),
                update_materials=bool(opts.get("update_materials", False)),
                onto=question.onto() if question is not None else None)
            done, more, beside = [], [], []
            try:
                done, more = picture.after_import(bpy.context, result, first, bool(opts.get("replace_scene", False)))
                if question is not None:
                    said, warned, beside = _removed(question.remove(bpy.context))
                    done, more = [*done, *said], [*more, *warned]
                question = again.ask(bpy.context, snapshot, folder, result)
            except Exception as e:  # it is in the scene all the same, and one step takes it back
                question = None
                more.append(unfinished(e))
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
        message = "; ".join([message, *done])
        warnings, notes = importer.two_kinds(result)
        warnings, notes = warnings + more, notes + beside
    except rollback.Failed as e:
        ok, message = False, f"Blender could not import it: {e}"
        if not e.clean:  # what stayed can be undone
            tools.push_undo(f"{UNDO_NAME} (failed)")
    except Exception as e:  # the reply says why; the listener goes on
        ok, message = False, f"Blender could not import it: {type(e).__name__}: {e}"
    show_message(message, warnings, notes, question, failed=not ok)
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


def _to_load(root):
    """The manifest of each package Blender sent that Daz Studio has still to load or is loading (rules M18 and M20)."""
    out = []
    for folder in (mailbox.inbox_path(root, "daz"), os.path.join(root, "unsent", "daz")):
        for name in os.listdir(folder) if os.path.isdir(folder) else ():
            path = os.path.join(folder, name)
            try:
                if name.endswith(".json") and time.time() - os.path.getmtime(path) < UNSENT_S:
                    out.append(mailbox.read_message(path, "Request")["manifest"])
            except (OSError, KeyError, mailbox.MailboxError):
                pass  # loaded meanwhile, or nothing Daz Studio could read either
    return out


def _plain(path):
    return os.path.normcase(os.path.abspath(path))


def free_folder(folder):
    """The folder for a new package: `folder`, or one beside it with a number while a package that Daz Studio has still
    to load is there. That package stays whole, whatever becomes of the new one."""
    used = {_plain(os.path.dirname(manifest)) for manifest in _to_load(mailbox_root())}
    out, n = folder, 1
    while _plain(out) in used or n > 1 and not _is_ours(out):
        n += 1
        out = f"{folder}-{n}"
    return out


def _is_ours(folder):
    """Whether a package may be written to `folder`: one is there, or nothing."""
    return not os.path.lexists(folder) or os.path.isdir(folder) and (
        os.path.isfile(os.path.join(folder, "manifest.json")) or not os.listdir(folder))


def waiting_files(root):
    """{path: "shape", "pose" or "animation"} of the presets that packages Daz Studio has still to load need: they are in
    the content library, where the next export would write the same names (exporter.plan_export)."""
    out = {}
    for manifest in _to_load(root):
        try:
            with open(manifest, encoding="utf-8") as f:
                package = json.load(f)
            pose = "animation" if package.get("timeline") else "pose"
            out.update((os.path.normcase(os.path.normpath(a["path"])), "shape" if a["type"] == "shape" else pose)
                       for a in package["assets"] if a["type"] in ("shape", "pose"))
        except (OSError, ValueError, KeyError):
            pass  # its files are gone
    return out


def moved_figures():
    """The session_uid of each armature that a package Daz Studio has still to load moves as a whole. The next pose moves
    it too: its package may take that one's place, and its preset is written over that one's."""
    return {uid for w in _waits.values() for before, noted in w["marks"] for uid, m in noted.items()
            if m.get(sent.PLACE) != before.get(uid, {}).get(sent.PLACE)}


def parts(result):
    """What the package of an export's `result` puts into Daz Studio, to tell whether a later one has all of it again
    (send_to_daz). Two shapes are never the same: one says only what differs from the last."""
    who, animated = result.get("owner"), bool(result.get("animation"))

    def what(a):
        return {"pose": animated, "shape": a["path"], "displacement": a.get("material"),
                "prop": a.get("owner") or a["target_label"]}.get(a["type"], a["name"])
    return frozenset({(a["type"], who, a["target_geometry_url"], what(a)) for a in result["assets"]}
                     | {("camera", c.get("owner") or c["id"], c["animated"]) for c in result.get("cameras", ())})


def send_to_daz(root, manifest, options=None, claim_wait_s=mailbox.CLAIM_WAIT_S, marks=None, parts=frozenset()):
    """Ask Daz Studio to load the package at `manifest`. Returns (state, text) for the user, at once: "pending" (no Daz
    listens: it is set aside for Load from Blender, rule M20) or "waiting".

    poll_sent() (a timer in an interactive Blender) goes on looking at it until Daz has loaded it or could not, and
    last_sent(), sent_status() and last_message() say how it stands: "loaded" / "failed" (Daz replied), "pending" (none
    claimed it in time, or it waits for Load from Blender), "no_reply" (claimed, no reply yet). `marks`: what the export
    noted as being in Daz (sent.marks before and after it), which goes back when Daz does not get it. An earlier package
    all of whose `parts` are in this one waits no longer.
    """
    request = mailbox.send_request(root, "daz", manifest, sender(), options)
    rid, manifest = request["id"], request["manifest"]
    marks = [marks] if marks else []
    for old, w in list(_waits.items()):
        if w["parts"] and w["parts"] <= parts and _withdraw(old, w):
            del _waits[old]
            marks = [*w["marks"], *marks]
    _sent.clear()
    _sent.update(request=request, state="waiting", text=WAITING_TEXT, reply=None)
    _waits[rid] = {"root": root, "manifest": manifest, "started": time.monotonic(), "claimed": None, "kept": False,
                   "told": False, "claim_wait_s": claim_wait_s, "marks": marks, "parts": parts}
    if not bpy.app.background and not bpy.app.timers.is_registered(_poll_tick):
        bpy.app.timers.register(_poll_tick, first_interval=POLL_S)
    if not mailbox.listeners(root, "daz") and mailbox.set_aside(root, "daz", rid):
        _waits[rid]["kept"] = True
        return _tell(rid, "pending", "Daz Studio is not listening: open the scene there and run Load from Blender, it "
                                     "offers this package")
    return "waiting", WAITING_TEXT


def _withdraw(rid, w):
    """Daz Studio shall not get it any more. Whether that is so: it may have taken it."""
    try:
        w["kept"] = w["kept"] or mailbox.set_aside(w["root"], "daz", rid)
        return w["kept"] and mailbox.forget_unsent(w["root"], "daz", w["manifest"]) > 0
    except OSError:
        return False


def _take_back(w):
    """Daz Studio has not got it: what its export noted, and those it took the place of, goes back."""
    for before, noted in reversed(w["marks"]):
        sent.take_back(bpy.data.objects, before, noted)


def saving(saved):
    """The .blend is about to be saved, or has been (`saved`). It says of nothing that it is in Daz Studio while Daz has
    not answered: when it is opened again, nobody waits for the answer."""
    for w in list(_waits.values()) if saved else reversed(list(_waits.values())):
        if saved:
            for before, noted in w["marks"]:
                sent.take_back(bpy.data.objects, noted, before)
        else:
            _take_back(w)


def poll_sent():
    """One look at what send_to_daz waits for: the (state, text) of what came of one, None when nothing is new."""
    news = None
    for rid, w in list(_waits.items()):
        try:
            news = _look(rid, w) or news
        except (OSError, mailbox.MailboxError) as e:  # an unreadable reply: say so instead of looking forever
            del _waits[rid]
            _take_back(w)
            news = _tell(rid, "failed", f"cannot read Daz Studio's answer: {type(e).__name__}: {e}")
    return news


def _look(rid, w):
    root = w["root"]
    there = w["kept"] and _is_kept(root, rid)
    reply = mailbox.read_reply(root, rid)
    if reply is not None:
        text = mailbox.reply_text(reply)
        if not reply["ok"] and _is_kept(root, rid):  # its figure is not in the scene: Load from Blender offers it
            w["kept"] = True
            return _tell(rid, "pending", text, reply)
        del _waits[rid]
        if reply["ok"]:
            mailbox.forget_unsent(root, "daz", w["manifest"])
        else:
            _take_back(w)
        return _tell(rid, "loaded" if reply["ok"] else "failed", text, reply)
    if w["kept"]:
        if there:
            return None
        del _waits[rid]
        _take_back(w)
        return _tell(rid, "failed", "nobody loaded it in Daz Studio within a day: send it again")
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
    """Whether Load from Blender offers it."""
    try:
        return time.time() - os.path.getmtime(os.path.join(root, "unsent", "daz", f"{rid}.json")) < UNSENT_S
    except OSError:
        return False


def _tell(rid, state, text, reply=None):
    last, said = _sent["request"]["id"] == rid, f"Send to Daz: {text}"  # not `last`: about one before the last
    warnings = list(reply["warnings"]) if reply else []
    if last:
        _sent.update(state=state, text=text, reply=reply)
    if asks() is None and at_rest() is None:
        show_message(said, warnings, failed=state == "failed")
        return state, text
    # the sidebar waits for an answer: that stays, with what it is about; sent_status() is the line on the last send
    _state["warnings"] += [*([said] if state == "failed" and not last else []), *warnings]
    _state["notes"] += [said] if state != "failed" and not last else []
    for line in (said, *warnings):
        print(f"Ropeway: {line}")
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
    icon = {"waiting": "TIME", "loaded": "CHECKMARK", "failed": "CANCEL"}.get(state, "INFO")
    return _sent["text"], icon


def daz_listens(root):
    """Whether a Daz Studio takes what is sent right away."""
    return bool(mailbox.listeners(root, "daz", clean=False))


def daz_versions_differ(root):
    """The listening Daz Studio plugin versions that differ from this extension's (plan item 11.1), else []."""
    return mailbox.other_versions(mailbox.listeners(root, "daz", clean=False), exporter.PLUGIN_VERSION)
