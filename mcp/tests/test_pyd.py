# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format.mailbox, the mailbox in the Blender extension's compiled module, as Python sees it: what crosses between
Python and Rust when it runs tools (tool outcomes, arguments, results, busy states; bridge/tests/test_core.py has the
package transfers), the extension's check of its build, and listen.busy(). These tests play the server by writing
requests and reading replies and presences as spec/MAILBOX.md has them (_support.send, take_reply, listeners). The
mailbox rules themselves are the mailbox crate's tests (crates/mailbox); `cargo xtask check` runs these on this Python
and on Blender's."""

import ast
import json
import os
import subprocess
import sys
import time
import types
import unittest

import _support
import ai
from dbb_format import mailbox


def send(root, tool="get_app_info", arguments=None, pid=4242):
    return _support.send(root, tool, arguments, pid=pid)


class PydTest(unittest.TestCase):
    def setUp(self):
        self.root = _support.mailbox_root(self)

    def test_tool_outcomes(self):
        # rule M15: ToolError gives its code; any other exception is "failed" with its type; unknown tools are refused
        listener = _support.listener(self.root, max_per_tick=10)
        listener.start()
        sent = {name: send(self.root, name) for name in ("fail", "crash", "bad_result", "nope", "get_app_info")}
        self.assertEqual(listener.tick(), 5)
        replies = {name: _support.take_reply(self.root, rid) for name, rid in sent.items()}
        self.assertEqual(replies["fail"]["error"], {"code": "failed", "message": "the fake tool failed"})
        self.assertEqual(replies["crash"]["error"], {"code": "failed", "message": "RuntimeError: boom"})
        self.assertEqual(replies["bad_result"]["error"]["code"], "internal")
        self.assertEqual(replies["nope"]["error"]["code"], "unknown_tool")
        self.assertEqual(replies["get_app_info"]["ok"], True)
        # negative control: without ToolError as the expected failure, it is an ordinary exception
        other = _support.mailbox_root(self)
        plain = mailbox.Listener(other, "daz", _support.DAZ, _support.handlers(), tool_error=KeyError, pid=4242)
        plain.start()
        rid = send(other, "fail")
        plain.tick()
        self.assertEqual(_support.take_reply(other, rid)["error"], {"code": "failed", "message": "ToolError: the fake tool failed"})

    def test_interrupt_releases_the_request(self):
        # rule M7: KeyboardInterrupt in a tool stops the tick; the request is released and has no reply
        def stop(call):
            raise KeyboardInterrupt

        listener = _support.listener(self.root, tools={"stop": stop})
        listener.start()
        rid = send(self.root, "stop")
        with self.assertRaises(KeyboardInterrupt):
            listener.tick()
        self.assertEqual(os.listdir(_support.inbox_path(self.root, "daz", 4242)), [])
        self.assertIsNone(_support.take_reply(self.root, rid))

    def test_values_cross_unchanged(self):
        # rule M12: a call's arguments and a tool's content come through as JSON values; others are refused
        arguments = {"n": 3, "big": 2 ** 63, "x": 0.1, "none": None, "flag": True, "名字": "头发", "list": [1, [2, {}]]}
        seen = {}

        def keep(call):
            seen.update(root=call.root, id=call.id, tool=call.tool, arguments=call.arguments,
                        stop_file=call.stop_file, results=call.results_dir())
            return (ai.text("a"), ai.text(seen["arguments"]["名字"]))

        def odd(call):
            return [{"type": "text", "text": object()}]

        listener = _support.listener(self.root, tools={"keep": keep, "odd": odd}, max_per_tick=10)
        listener.start()
        rid, odd_id = send(self.root, "keep", arguments), send(self.root, "odd")
        listener.tick()
        self.assertEqual(seen["arguments"], arguments)
        self.assertEqual((seen["root"], seen["id"], seen["tool"]), (self.root, rid, "keep"))
        self.assertEqual(seen["stop_file"], os.path.join(_support.inbox_path(self.root, "daz", 4242), rid + ".stop"))
        self.assertTrue(os.path.isdir(seen["results"]))
        self.assertEqual(_support.take_reply(self.root, rid)["content"], [ai.text("a"), ai.text("头发")])
        error = _support.take_reply(self.root, odd_id)["error"]
        self.assertEqual(error["code"], "internal")
        self.assertIn("not JSON serializable", error["message"])

    def test_busy_states(self):
        # rule M13: busy() may return a reason (a dict, its known details kept), True, or something false
        state = [{"kind": "dialog", "title": "Missing Files", "extra": "dropped", "handle": object()}]
        listener = _support.listener(self.root, busy=lambda: state[0])
        listener.start()
        rid = send(self.root)
        self.assertEqual(listener.tick(), 0)
        self.assertEqual(_support.listeners(self.root, "daz")[0]["busy_reason"], {"kind": "dialog", "title": "Missing Files"})
        state[0] = 1
        listener.tick()
        presence = _support.listeners(self.root, "daz")[0]
        self.assertEqual((presence["busy"], presence.get("busy_reason")), (True, None))
        listener.busy = lambda: 1 / 0
        with self.assertRaises(ZeroDivisionError):
            listener.tick()
        listener.busy = None
        self.assertEqual(listener.tick(), 1)
        self.assertTrue(_support.take_reply(self.root, rid)["ok"])

    def test_heartbeat_while_python_runs(self):
        # rule B2: the heartbeat is a thread of the module: it refreshes the presence while a Python tool holds the tick
        seen = []

        def slow(call):
            end = time.monotonic() + 0.6
            while time.monotonic() < end:  # busy in Python, not asleep
                seen.append(_support.listeners(self.root, "daz")[0])
            return [ai.text("done")]

        listener = _support.listener(self.root, tools={"slow": slow}, heartbeat_s=0.1)
        listener.start()
        first = _support.listeners(self.root, "daz")[0]["updated"]
        send(self.root, "slow")
        listener.tick()
        beats = {p["updated"] for p in seen if p["busy"]} - {first}
        self.assertTrue(beats)
        self.assertEqual({str(p["busy_reason"]) for p in seen if p["busy"]}, {str({"kind": "tool", "tool": "slow"})})

    def test_attributes(self):
        listener = _support.listener(self.root, app="blender", pid=77, max_per_tick=3)
        self.assertEqual((listener.root, listener.app, listener.pid, listener.max_per_tick), (self.root, "blender", 77, 3))
        listener.max_per_tick = 5
        self.assertEqual(listener.max_per_tick, 5)
        self.assertEqual(mailbox.Listener(self.root, "daz", _support.DAZ, {}, tool_error=ai.ToolError).pid, os.getpid())
        with self.assertRaises(ValueError):
            mailbox.Listener(self.root, "maya", _support.DAZ, {}, tool_error=ai.ToolError)
        with self.assertRaises(TypeError):
            mailbox.Listener(self.root, "daz", _support.DAZ, {})  # with tools, tool_error is required
        for name in ("ROPEWAY_MAILBOX", "DBMCP_MAILBOX", "DBB_MAILBOX"):  # rule M1, the old names too
            self.assertEqual(mailbox.default_root({name: self.root}), os.path.abspath(self.root))
        self.assertEqual(mailbox.default_root({"DBB_MAILBOX": "elsewhere", "ROPEWAY_MAILBOX": self.root}),
                         os.path.abspath(self.root))
        self.assertTrue(mailbox.default_root({}).endswith(os.path.join(".ropeway", "mailbox")))

    def test_requests_as_the_spec_has_them(self):
        # rule M11: a request as _support.send writes it runs, and without `sender_pid`, its only optional field; without
        # any one of the others (the Request table) it is unreadable and gets an internal error, so the other tests'
        # requests are the spec's
        listener = _support.listener(self.root, max_per_tick=20)
        listener.start()
        rid = send(self.root)
        listener.tick()
        self.assertTrue(_support.take_reply(self.root, rid)["ok"])
        inbox = _support.inbox_path(self.root, "daz", 4242)

        def reply_without(field):
            rid = send(self.root)
            path = os.path.join(inbox, rid + ".json")
            with open(path, encoding="utf-8") as f:
                request = json.load(f)
            del request[field]
            _support.write_json(path, request)
            listener.tick()
            return _support.take_reply(self.root, rid)

        self.assertTrue(reply_without("sender_pid")["ok"])
        for field in ("format", "format_version", "id", "created", "sender", "action", "deadline", "tool", "arguments"):
            with self.subTest(field=field):
                error = reply_without(field)["error"]
                self.assertEqual(error["code"], "internal")
                self.assertIn(field, error["message"])

    def test_build_check(self):
        # the extension does nothing with a loaded module that is not the build installed with it (an update without a
        # restart) or while an extension it replaces is enabled. Its functions, run here with stand-ins for bpy
        dest = _support.assemble_extension(_support.mailbox_root(self))
        path = os.path.join(dest, "__init__.py")
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        names = ("BUILD_FILE", "OLD_EXTENSIONS", "RESTART", "REPLACES")
        functions = ("expected_build", "old_extensions", "_find_problem")
        body = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in functions) or (
            isinstance(n, ast.Assign) and n.targets[0].id in names)]
        self.assertEqual(len(body), len(names) + len(functions))
        addons = {"bl_ext.user_default.ropeway": None, "io_scene_fbx": None}
        ns = {"os": os, "__file__": path, "bpy": types.SimpleNamespace(
            context=types.SimpleNamespace(preferences=types.SimpleNamespace(addons=addons)))}
        exec(compile(ast.Module(body=body, type_ignores=[]), path, "exec"), ns)  # our own source
        expected = ns["expected_build"]()
        self.assertRegex(expected, r"^\d+\.\d+\.\d+-[0-9a-f]{16}$")
        # the module installed with it is that build (in a process of its own: one module per file and process)
        code = "import sys; sys.path.insert(0, sys.argv[1]); import dbb_format; print(dbb_format.BUILD)"
        loaded = subprocess.run([sys.executable, "-I", "-c", code, dest], capture_output=True, text=True, check=True)
        self.assertEqual(loaded.stdout.strip(), expected)

        def problem(build):
            ns["_module"] = types.SimpleNamespace(BUILD=build)
            return ns["_find_problem"]()

        self.assertEqual(problem(expected), (None, ""))
        self.assertEqual(problem("0.1.0-0000000000000000"),
                         (ns["RESTART"], f"compiled module 0.1.0-0000000000000000, installed {expected}"))
        self.assertIsNone(ns["expected_build"](self.root), "no build file: the repository's own module")
        for old, name in (("bl_ext.user_default.dbb_bridge", "Ferry"), ("bl_ext.x.dazblender_mcp", "DazBlenderMCP")):
            addons[old] = None
            self.assertEqual(problem(expected), (ns["REPLACES"], name))
            self.assertEqual(problem("other")[0], ns["RESTART"], "a restart comes first")
            del addons[old]
        self.assertEqual(problem(expected), (None, ""))

    def test_blender_busy_reason(self):
        # rule B2: the Blender extension's listen.busy(), run here with stand-ins for bpy, gives the running job, else
        # the first modal operator that does not only watch a job, as a busy_reason
        path = os.path.join(_support.EXTENSION, "listen.py")
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        wanted = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "busy") or (
            isinstance(n, ast.Assign) and any(getattr(t, "id", None) in ("JOBS", "JOB_WATCHERS") for t in n.targets))]
        self.assertEqual(len(wanted), 3)
        jobs, windows = set(), []
        manager = types.SimpleNamespace(windows=windows)
        bpy = types.SimpleNamespace(app=types.SimpleNamespace(is_job_running=lambda job: job in jobs),
                                    context=types.SimpleNamespace(window_manager=manager))
        namespace = {"bpy": bpy}
        exec(compile(ast.Module(body=wanted, type_ignores=[]), path, "exec"), namespace)  # our own source
        busy = namespace["busy"]

        def window(*names):
            return types.SimpleNamespace(modal_operators=[types.SimpleNamespace(bl_idname=n) for n in names])

        self.assertIsNone(busy())
        windows.append(window("RENDER_OT_render"))  # it only watches a render that ended
        self.assertIsNone(busy())
        windows.append(window("OBJECT_OT_bake", "WM_OT_open_mainfile", "TRANSFORM_OT_translate"))
        self.assertEqual(busy(), {"kind": "modal_operator", "operator": "WM_OT_open_mainfile"})
        jobs.add("OBJECT_BAKE")
        self.assertEqual(busy(), {"kind": "bake"})
        jobs.add("RENDER")
        self.assertEqual(busy(), {"kind": "render"})
        listener = _support.listener(self.root, app="blender", busy=busy)
        listener.start()
        jobs.clear()
        listener.tick()
        self.assertEqual(_support.listeners(self.root, "blender")[0]["busy_reason"],
                         {"kind": "modal_operator", "operator": "WM_OT_open_mainfile"})


if __name__ == "__main__":
    unittest.main()
