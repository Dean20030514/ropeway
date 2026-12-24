# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Blender's end of the mailbox (spec/MAILBOX.md; mcp/protocol/SPEC.md rules B1 and B2): one listener for the tool
calls of AI assistants (ai/tools.py) and for the packages Daz Studio's "Send to Blender" asks for (link.py), each with
its switch in the preferences (follow()).

An interactive Blender listens through a persistent timer on its main thread; background Blender (`blender -b`) never
listens by itself, since timers do not run there: `blender -b --command ropeway` runs `serve()`, a blocking loop that
answers tool calls only. Blender's Python API is used from its main thread only: the listener's own thread (the
heartbeat while a tool runs or a package loads, rule B2) only writes the presence file.
"""

import argparse
import atexit
import time

import bpy

from . import exporter, link
from .ai import ToolError, tools
from .dbb_format import mailbox

TICK_S = 0.1  # B2: how often the timer looks at the inboxes
SERVE_SLEEP_S = 0.05
JOBS = {"RENDER": "render", "OBJECT_BAKE": "bake"}  # B2: Blender is busy while one of these runs (M13 busy_reason)
# B2: modal operators that only watch one of JOBS. They end at the next input event after the job, so with no mouse
# moving a finished render would look busy for good (measured on 5.2 and 5.3, 2026-12-05); the job check covers them.
JOB_WATCHERS = frozenset({"RENDER_OT_render", "OBJECT_OT_bake", "OBJECT_OT_bake_image"})

VERSION = exporter.PLUGIN_VERSION

# listener: None while stopped; started: its presence is written; ai, daz: what it serves; error: the last one told;
# allow_python: B5, in memory only
state = {"listener": None, "started": False, "ai": False, "daz": False, "error": None, "allow_python": False}


def note(text):
    print(f"Ropeway: {text}")


def busy():
    """B2: a render or bake job runs, or a modal operator (a transform, a file browser) runs in some window. Returns
    the presence's busy_reason (M13), or None when Blender is free."""
    for job, kind in JOBS.items():
        if bpy.app.is_job_running(job):
            return {"kind": kind}
    for window in bpy.context.window_manager.windows:
        for op in window.modal_operators:
            if op.bl_idname not in JOB_WATCHERS:
                return {"kind": "modal_operator", "operator": op.bl_idname}  # an identifier, never run or obeyed
    return None


def is_listening():
    return state["started"]


def serves_ai():
    return state["started"] and state["ai"]


def serves_daz():
    return state["started"] and state["daz"]


def root():
    return state["listener"].root if state["listener"] is not None else mailbox.default_root()


def follow():
    """Listen for what the preferences say now, or not at all. Background Blender does not listen by itself."""
    if bpy.app.background:
        return
    addon = bpy.context.preferences.addons.get(__package__)
    prefs = addon.preferences if addon else None  # None: enabled for this session only, which has no preferences
    start(ai=prefs is None or prefs.listen_for_ai, daz=prefs is None or prefs.listen_for_daz)


def start(folder=None, ai=True, daz=True):
    """Listen on `folder` (default: M1) for AI assistants' tool calls and Daz Studio's packages, whichever is asked for:
    write the presence; in an interactive Blender also start the timer. A listener that serves something else or
    another folder is stopped first. Returns the listener, or None with neither."""
    listener = state["listener"]
    folder = folder or mailbox.default_root()
    if listener is not None:
        if (listener.root, state["ai"], state["daz"]) == (folder, ai, daz):
            return listener
        stop()
    if not (ai or daz):
        return None
    listener = mailbox.Listener(folder, "blender", link.sender(), tools.handlers() if ai else None, tool_error=ToolError,
                                importer=link.import_request if daz else None, busy=busy)
    state.update(listener=listener, ai=ai, daz=daz)
    _begin()
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=TICK_S, persistent=True)
    return listener


def stop():
    """Stop listening: the timer goes, and the presence and the empty inbox are removed (B1)."""
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    listener, started = state["listener"], state["started"]
    state.update(listener=None, started=False, ai=False, daz=False, error=None)
    if listener is not None:
        listener.stop()
        if started:
            note("stopped listening")


def _begin():
    """Write the presence for the first time. A full or missing folder leaves Blender working: tick() tries again."""
    listener = state["listener"]
    try:
        listener.start()
    except mailbox.MailboxError as e:
        _failed(f"cannot write the mailbox presence: {e}")
        return
    state.update(started=True, error=None)
    what = " and ".join(w for w, on in (("AI assistants", state["ai"]), ("Daz Studio", state["daz"])) if on)
    note(f"listening for {what} on {listener.root} (pid {listener.pid})")


def _failed(text):
    if text != state["error"]:  # told once, not at every tick
        state["error"] = text
        note(text)


def tick():
    """Keep the presence fresh and answer what waits (one request). Returns how many requests were answered. Any error
    is told and the listener goes on (B2)."""
    if state["listener"] is None:
        return 0
    if not state["started"]:
        _begin()
        if not state["started"]:
            return 0
    try:
        done = state["listener"].tick()
    except Exception as e:
        _failed(f"listener error: {type(e).__name__}: {e}")
        return 0
    state["error"] = None
    return done


def _tick():
    tick()
    return TICK_S if state["listener"] is not None else None


@bpy.app.handlers.persistent
def _on_exit(*_args):
    stop()


@atexit.register
def _at_exit():
    if state["listener"] is not None:
        state["listener"].stop()


def serve(argv):
    """`blender -b [file.blend] --command ropeway [--max-seconds N] [--allow-python]` (B1): answer tool calls in a
    blocking loop until N seconds pass (0: until interrupted). Returns the exit code."""
    parser = argparse.ArgumentParser(prog="blender -b --command ropeway",
                                     description="Answer AI assistants' requests in background Blender.")
    parser.add_argument("--max-seconds", type=float, default=0.0, help="stop after this long (default: never)")
    parser.add_argument("--allow-python", action="store_true",
                        help="allow run_blender_python for this run (off by default)")
    args = parser.parse_args(argv)
    state["allow_python"] = args.allow_python
    start(daz=False)
    end = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
    try:
        while end is None or time.monotonic() < end:
            tick()
            time.sleep(SERVE_SLEEP_S)
    except KeyboardInterrupt:
        pass
    finally:
        stop()
    return 0


def _first():
    follow()  # the preferences are loaded by the time the timer runs (B1)
    return None  # once


def register():
    bpy.app.handlers.exit_pre.append(_on_exit)
    if not bpy.app.background:
        bpy.app.timers.register(_first, first_interval=0.5, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_first):
        bpy.app.timers.unregister(_first)
    stop()
    if _on_exit in bpy.app.handlers.exit_pre:
        bpy.app.handlers.exit_pre.remove(_on_exit)
