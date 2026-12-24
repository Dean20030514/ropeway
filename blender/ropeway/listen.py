# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Blender's end of the mailbox (spec/MAILBOX.md; protocol/SPEC.md rules B1 and B2).

An interactive Blender listens through a persistent timer on its main thread; background Blender (`blender -b`)
never listens by itself, since timers do not run there: `blender -b --command dbmcp` runs `serve()`, a blocking loop.
Blender's Python API is used from its main thread only: the mailbox module's own thread (the heartbeat while a tool
runs, rule B2) only writes the presence file. The mailbox module, mailbox.pyd (plan item 42), is loaded when
listening starts, not when the extension registers: background Blender loads it only for `--command dbmcp`, and a
module that cannot load (blocked by Windows, or the old one of an update without a restart) leaves Blender as it is
and says so in the sidebar.
"""

import argparse
import atexit
import os
import time
import tomllib

import bpy

from . import tools
from .dbmcp import MailboxUnavailable, ToolError, load_mailbox

TICK_S = 0.1  # B2: how often the timer looks at the inbox
SERVE_SLEEP_S = 0.05
JOBS = {"RENDER": "render", "OBJECT_BAKE": "bake"}  # B2: Blender is busy while one of these runs (M13 busy_reason)
# B2: modal operators that only watch one of JOBS. They end at the next input event after the job, so with no mouse
# moving a finished render would look busy for good (measured on 5.2 and 5.3, 2026-12-05); the job check covers them.
JOB_WATCHERS = frozenset({"RENDER_OT_render", "OBJECT_OT_bake", "OBJECT_OT_bake_image"})

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "blender_manifest.toml"), "rb") as _f:
    VERSION = tomllib.load(_f)["version"]

# allow_python: B5, in memory only; problem: why listening could not start (a fixed text the sidebar shows)
state = {"listener": None, "last": "", "allow_python": False, "problem": None}


def program():
    return {"app": "Blender", "app_version": bpy.app.version_string, "plugin_version": VERSION}


def note(text):
    state["last"] = text
    print(f"DazBlenderMCP: {text}")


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
    return state["listener"] is not None


def root():
    return state["listener"].root if state["listener"] is not None else load_mailbox().default_root()


def start(folder=None):
    """Start listening on `folder` (default: M1): write the presence; in an interactive Blender also start the
    timer. Returns the listener, or None when the mailbox module cannot be used (`state["problem"]` says why)."""
    if state["listener"] is not None:
        return state["listener"]
    try:
        mailbox = load_mailbox()
    except MailboxUnavailable as e:
        state["problem"] = e.note
        note(f"not listening: {e}")
        return None
    state["problem"] = None
    listener = mailbox.Listener(folder or mailbox.default_root(), "blender", program(), tools.handlers(),
                                tool_error=ToolError, busy=busy)
    listener.start()
    state["listener"] = listener
    if not bpy.app.background and not bpy.app.timers.is_registered(_tick):
        bpy.app.timers.register(_tick, first_interval=TICK_S, persistent=True)
    note(f"listening on {listener.root} (pid {listener.pid})")
    return listener


def stop():
    """Stop listening: the timer goes, and the presence and the empty inbox are removed (B1)."""
    if bpy.app.timers.is_registered(_tick):
        bpy.app.timers.unregister(_tick)
    listener, state["listener"] = state["listener"], None
    if listener is not None:
        listener.stop()
        note("stopped listening")


def _tick():
    # B2: any error is reported and the timer goes on (an exception would unregister it)
    listener = state["listener"]
    if listener is None:
        return None
    try:
        listener.tick()
    except Exception as e:
        note(f"listener error: {type(e).__name__}: {e}")
    return TICK_S


@bpy.app.handlers.persistent
def on_exit(*_args):
    stop()


@atexit.register
def _at_exit():
    if state["listener"] is not None:
        state["listener"].stop()


def serve(argv):
    """`blender -b [file.blend] --command dbmcp [--max-seconds N] [--allow-python]` (B1): listen in a blocking loop
    until N seconds pass (0: until interrupted). Returns the exit code."""
    parser = argparse.ArgumentParser(prog="blender -b --command dbmcp",
                                     description="Answer DazBlenderMCP requests in background Blender.")
    parser.add_argument("--max-seconds", type=float, default=0.0, help="stop after this long (default: never)")
    parser.add_argument("--allow-python", action="store_true",
                        help="allow run_blender_python for this run (off by default)")
    args = parser.parse_args(argv)
    state["allow_python"] = args.allow_python
    listener = start()
    if listener is None:
        return 1
    print(f"DazBlenderMCP: listening pid={listener.pid}", flush=True)
    end = time.monotonic() + args.max_seconds if args.max_seconds > 0 else None
    try:
        while end is None or time.monotonic() < end:
            try:
                listener.tick()
            except Exception as e:
                note(f"listener error: {type(e).__name__}: {e}")
            time.sleep(SERVE_SLEEP_S)
    except KeyboardInterrupt:
        pass
    finally:
        stop()
    return 0
