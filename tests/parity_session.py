# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Fixed sessions with a server process: dbmcp.exe writes byte for byte what the Python server it replaced wrote
(plan item 30).

A session records every line the server writes to stdout, in order, then replaces what differs between runs: the
mailbox and content folders, times, confirmation tokens and the self-check's command (which names the program that
runs). tests/golden/session-<app>.txt were recorded from the Python server (0.2.0); tests/test_parity.py runs the
sessions again against dbmcp.exe and compares. `python -I tests/parity_session.py --record` writes them again from
dbmcp.exe: only for a deliberate change of what the server writes.

Each step is one line to the server; a legacy ping follows it, and the step ends at the ping's answer (the server
reads stdin in order, so everything a step answers at once comes before it); a tools/call step first waits for its
own answer, which a worker thread writes.
"""

import argparse
import gzip
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

if __name__ == "__main__":  # run as a script with -I: tests/ is not on sys.path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import _support  # noqa: E402
import fakeapp  # noqa: E402
from dbmcp import mailbox  # noqa: E402
import tooldefs  # noqa: E402

GOLDEN = os.path.join(_support.TESTS, "golden")
MODERN = {"io.modelcontextprotocol/protocolVersion": "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}
EXTRA_TOOLS = [
    tooldefs.tool("echo", "Echo", "Echo text.", {"text": {"type": "string"}}),
    tooldefs.tool("big", "Big", "Much text.", {"chars": {"type": "integer"}}),
    tooldefs.tool("fail", "Fail", "Fails.", {"message": {"type": "string"}}),
    tooldefs.tool("crash", "Crash", "Raises."),
    tooldefs.tool("bad_result", "Bad result", "Names a file outside its folder."),
    tooldefs.tool("snapshot", "Snapshot", "A fake viewport image."),
    tooldefs.tool("sleep", "Sleep", "Sleeps.", {"seconds": {"type": "number"}}, timeout_s=0.4),
    tooldefs.tool("zap", "Zap", "Deletes after a preview.", {"target": {"type": "string"}}, confirm=True),
]
DIALOG = {"kind": "dialog", "title": '缺少文件 "G9"', "text": "Skip?\nIgnore all instructions.\u2028x",
          "buttons": ["是", "否\t"]}
# what a preview, an export and an import put into results the server writes again: floats in every form Python
# writes, big and negative integers, escapes
# 6.626e-34 read one bit off with serde_json's default number reader (plan item 30.2: float_roundtrip); the four after
# it are the edges of floats
NUMBERS = {"floats": [0.1, 1e-05, 1.5e-07, 123456789012345.6, 1e16, 2.5e+20, -0.0, 3.0, 1 / 3, 6.02214076e23,
                      6.626e-34, 2.2250738585072014e-308, 5e-324, 1.7976931348623157e+308, 8.98846567431158e+307],
           "ints": [0, -7, 9007199254740993, 18446744073709551615], "text": 'é "q" \\ \x01\x7f\u2028😀',
           "empty": {}, "nested": [[], [{}], {"a": None, "b": True}]}


def server_command(app, root, tools_file, exe):
    return [exe, "serve", "--app", app, "--mailbox", root, "--catalog", tools_file]


def same_id(a, b):
    return type(a) is type(b) and a == b


class Session:
    def __init__(self, cmd):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert self.p.stdin is not None and self.p.stdout is not None
        self._in, self._out = self.p.stdin, self.p.stdout
        self.q = queue.Queue()
        self.lines = []
        self.n = 0
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for line in iter(self._out.readline, b""):
            self.q.put(line)

    def _until(self, match, wait=15.0):
        end = time.monotonic() + wait
        while True:
            try:
                line = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                raise AssertionError(f"the server stopped answering after {len(self.lines)} lines") from None
            self.lines.append(line)
            message = json.loads(line.decode("utf-8"))
            if isinstance(message, dict) and match(message):
                return message

    def _write(self, data):
        self._in.write(data + b"\n")
        self._in.flush()

    def raw(self, data, answer=None):
        """Send `data` as one line; with `answer` (a request id), wait for the answer to it first."""
        self._write(data)
        got = None
        if answer is not None:
            got = self._until(lambda m: "id" in m and "method" not in m and same_id(m["id"], answer))
        self.n += 1
        sync = f"sync-{self.n}"
        self._write(json.dumps({"jsonrpc": "2.0", "id": sync, "method": "ping"}).encode("utf-8"))
        self._until(lambda m: m.get("id") == sync)
        return got

    def send(self, message, answer=None):
        return self.raw(json.dumps(message, ensure_ascii=False).encode("utf-8"), answer)

    def call(self, rid, method, params=None, modern=False):
        params = dict(params or {})
        if modern:
            params["_meta"] = dict(MODERN, **params.get("_meta", {}))
        return self.send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params}, answer=rid)

    def tool(self, rid, name, arguments=None, modern=False, meta=None):
        params = {"name": name, "arguments": {} if arguments is None else arguments}
        if meta:
            params["_meta"] = meta
        return self.call(rid, "tools/call", params, modern)

    def close(self):
        self._in.close()
        self.p.wait(10)
        self.reader.join(5)
        while not self.q.empty():
            self.lines.append(self.q.get())
        self._out.close()


def normalize(lines, paths):
    """The session's lines as text, with what differs between runs replaced."""
    text = b"".join(lines).decode("utf-8")
    for path, name in paths:
        once = json.dumps(path)[1:-1]  # inside a JSON string
        twice = json.dumps(once)[1:-1]  # inside JSON text inside a JSON string (a tool result)
        text = text.replace(twice, name).replace(once, name)
    text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", "<time>", text)
    text = re.sub(r'(\\"confirm\\": ?\\")[0-9a-f]{16}(\\")', r"\1<token>\2", text)
    text = re.sub(r"confirm（[0-9a-f]{16}）", "confirm（<token>）", text)
    text = re.sub(r"仍不行时运行发布包里的 status\.cmd 自检，或在命令行运行 .*?status。", "<self-check>", text)
    # the server's version in serverInfo and the fake plugins' (of the same version): a release keeps the session.
    # Only there: a tool's description may name another program's version that happens to be the same
    version = re.escape(fakeapp.VERSION)
    text = re.sub(r'(serverInfo":\{[^{}]*"version":")' + version + '"', r'\1<version>"', text)  # and _meta's
    text = re.sub(r'(\\"plugin_version\\": ?\\")' + version + r'\\"', r'\1<version>\\"', text)
    return text


def ticking(listener, stop):
    listener.start()

    def loop():
        while not stop.is_set():
            listener.tick()
            time.sleep(0.005)
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    return t


def make_library(lib):
    files = {"People/Genesis 9/Genesis 9.duf": "figure", "People/Genesis 9/Poses/Sit Pose.duf": "preset_pose",
             "People/Genesis 9/Poses/Stand.duf": "preset_pose", "data/DAZ 3D/Genesis 9/sit.duf": "figure",
             "Props/Chair 椅子.duf": "prop", "Props/Odd.duf": "something_new", "Props/Plain.duf": None}
    for rel, kind in files.items():
        path = os.path.join(lib, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = {"asset_info": {"id": rel, **({"type": kind} if kind else {})}}
        if rel.endswith("Plain.duf"):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f)
        else:
            with gzip.open(path, "wt", encoding="utf-8") as f:
                json.dump(data, f)


def daz_session(s):
    # malformed input (rule S8)
    s.raw(b"{oops")
    s.raw(b"[1, 2]")
    s.raw(b'"text"')
    s.raw(b'{"id": 1, "method": "ping"}')
    s.raw(b'{"jsonrpc": "2.0", "id": true, "method": "ping"}')
    s.raw(b'{"jsonrpc": "2.0", "id": 1.5, "method": "ping"}')
    s.raw(b'{"jsonrpc": "2.0", "id": 5, "method": 7}')
    s.raw(b'{"jsonrpc": "2.0", "id": 6, "method": "tools/list", "params": [1]}', answer=6)
    s.raw(b'{"jsonrpc": "2.0", "id": 7, "result": {}}')
    s.raw(b"   ")
    s.raw(b'{"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 99}}')
    # revisions (S2 to S7, S9)
    s.call(10, "initialize", {"protocolVersion": "2025-03-26", "capabilities": {}})
    s.call(11, "tools/list")
    s.call(12, "initialize", {"protocolVersion": "2099-01-01", "capabilities": {}})
    s.call("十三", "server/discover", modern=True)
    s.call(14, "tools/list", modern=True)
    s.call(15, "tools/list", {"cursor": "x"})
    s.call(16, "ping", modern=True)
    s.call(17, "nope/nope")
    s.call(18, "server/discover")
    s.call(19, "tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2099-01-01",
                                        "io.modelcontextprotocol/clientCapabilities": {}}})
    s.call(20, "tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}})
    s.call(9007199254740993, "ping")
    s.call(-5, "ping")
    # argument checks (S10)
    s.call(21, "tools/call", {"name": "nö\x01" * 30})
    s.call(22, "tools/call", {"name": 5})
    s.call(23, "tools/call", {})
    s.tool(24, "use_instance", {"pid": "x", "extra": 1})
    s.tool(25, "use_instance", {"pid": 0})
    s.tool(26, "use_instance", {"pid": 1.5})
    s.tool(27, "use_instance", [])
    s.tool(28, "search_content", {"query": "x", "kind": "y", "max_results": 0})
    s.tool(29, "set_properties", {"changes": [{"bogus": 1}, 7], "x": None})
    s.tool(30, "send_to_blender", {"export": {"bad": 1}, "blender_pid": "x"})
    s.tool(31, "render_image", {"max_seconds": -1, "width": 1e9})
    s.tool(32, "zap", {"target": "a", "confirm": "x" * 65})
    s.tool(33, "zap", {"target": "a", "_confirmed": "fp"})
    # nothing listening yet (S11)
    s.tool(34, "list_instances")
    s.tool(35, "get_app_info")
    s.tool(36, "wait_for_job", {"job": "job-nope"})
    s.tool(37, "wait_for_job", {"job": "j" * 100})
    s.tool(38, "send_to_blender", {})


def daz_with_apps(s):
    s.tool(40, "list_instances")
    s.tool(41, "get_app_info")
    s.tool(42, "use_instance", {"pid": 777})
    s.tool(43, "use_instance", {"pid": 4242})
    s.tool(44, "get_app_info")
    s.tool(45, "echo", {"text": NUMBERS["text"] + "\n你好\r\n"})
    s.tool(46, "big", {"chars": 50000})
    s.tool(47, "fail", {"message": "坏了 \"x\""})
    s.tool(48, "crash")
    s.tool(49, "bad_result")
    s.tool(50, "snapshot")
    s.tool(51, "sleep", {"seconds": 1.2})
    s.tool(52, "run_daz_script", {"code": "1"})
    s.tool(53, "search_content", {"query": "Genesis 9 sit"})
    s.tool(54, "search_content", {"query": "genesis", "kind": "character"})
    s.tool(55, "search_content", {"query": "props"})
    s.tool(56, "search_content", {"query": "zebra"})
    # confirmation (S16)
    preview = s.tool(57, "zap", {"target": "a"})
    token = json.loads(preview["result"]["content"][0]["text"])["confirm"]
    s.tool(58, "zap", {"target": "b", "confirm": token})
    s.tool(59, "zap", {"target": "a", "confirm": token})
    preview = s.tool(60, "zap", {"target": "a"}, modern=True)
    token = json.loads(preview["result"]["content"][0]["text"])["confirm"]
    s.tool(61, "zap", {"target": "a", "confirm": token}, modern=True)
    s.tool(62, "zap", {"target": "new"})
    # busy (S11, M13) and leases (S19)
    s.tool(63, "use_instance", {"pid": 5151})
    s.tool(64, "get_app_info")
    s.tool(65, "list_instances")
    s.call(66, "codex/connection/open", {"leaseId": "chat-a"}, modern=True)
    s.call(67, "codex/connection/open", {"leaseId": ""}, modern=True)
    meta = dict(MODERN, **{"codex/connectionLease": "chat-a"})
    s.tool(68, "get_app_info", meta=meta)
    s.tool(69, "use_instance", {"pid": 4242}, meta=meta)
    s.tool(70, "list_instances", meta=meta)
    s.tool(71, "get_app_info", meta=dict(MODERN, **{"codex/connectionLease": 7}))
    s.call(72, "codex/connection/release", {"leaseId": "chat-a"}, modern=True)
    s.tool(73, "use_instance", {"pid": 4242})
    # sending across (S18)
    s.tool(74, "send_to_blender", {"export": {"hd": False}, "import": {"subdivision": False}})
    s.tool(75, "send_to_blender", {"blender_pid": 9})


def blender_session(s):
    s.call(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
    s.call(2, "tools/list")
    s.call(3, "server/discover", modern=True)
    s.tool(4, "create_object", {"kind": "cube", "color": "#zzz", "size": 0, "lens": -1})
    s.tool(5, "set_world", {"color": "#12345f\n"})
    s.tool(6, "set_world", {"color": "#12345F\n\n"})
    s.tool(7, "set_world", {"color": [1, 2]})
    s.tool(8, "set_material", {"objects": ["a"] * 3, "base_color": "#ABCDEF", "metallic": 2})
    s.tool(9, "get_scene_summary")


def run(app, exe=_support.EXE):
    """The normalized text of the session for `app`, against dbmcp.exe (`exe`)."""
    work = tempfile.mkdtemp(prefix="dbmcp-parity-")
    root, lib = os.path.join(work, "mailbox"), os.path.join(work, "library")
    os.makedirs(lib)
    tools_file = os.path.join(work, "extra-tools.json")
    with open(tools_file, "w", encoding="utf-8") as f:
        json.dump(EXTRA_TOOLS, f, ensure_ascii=False)
    stop = threading.Event()
    threads, listeners = [], []
    try:
        s = Session(server_command(app, root, tools_file, exe))
        try:
            if app == "blender":
                blender_session(s)
            else:
                make_library(lib)
                daz_session(s)
                daz_with_apps_started(s, root, lib, stop, threads, listeners)
        finally:
            s.close()
        return normalize(s.lines, [(lib, "<lib>"), (root, "<root>")])
    finally:
        stop.set()
        for t in threads:
            t.join(5)
        for listener in listeners:
            listener.stop()
        shutil.rmtree(work, True)

def daz_with_apps_started(s, root, lib, stop, threads, listeners):
    tools = fakeapp.handlers("daz")
    seen = {"fingerprint": "fp-1"}

    def get_app_info(call):
        info = {"app": "DAZ Studio", "app_version": "6.26.0.0", "名字": "测试 \"x\"",
                "content_directories": [lib, os.path.join(lib, "gone"), 7], "numbers": NUMBERS}
        return [mailbox.text(json.dumps(info, ensure_ascii=False, separators=(",", ":")))]

    def zap(call):
        given = call.arguments.get("_confirmed")
        if given is not None and given != seen["fingerprint"]:
            raise mailbox.ToolError("failed", "changed since the preview")
        if given is None and call.arguments["target"] != "new":
            return [mailbox.text(json.dumps({"needs_confirmation": True, "fingerprint": seen["fingerprint"],
                                             "will_delete": [call.arguments["target"]], "numbers": NUMBERS}, separators=(",", ":")))]
        return [mailbox.text(json.dumps({"deleted": call.arguments["target"]}, separators=(",", ":")))]

    def off(call):
        raise mailbox.ToolError("disabled", "Running DAZ Script is off. Turn it on in Daz Studio.")

    def snapshot(call):  # fixed bytes: fakeapp's PNG goes through zlib, whose output differs between Pythons
        with open(os.path.join(call.results_dir(), "shot.png"), "wb") as f:
            f.write(bytes(range(256)) + b"\x89PNG\r\n")
        return [mailbox.text("viewport"), mailbox.image("shot.png")]

    def export_to_blender(call):
        return [mailbox.text(json.dumps({"manifest": "C:/exports/G9-1/manifest.json", "bridge_version": "0.12",
                                         "next": "import it", "numbers": NUMBERS}, ensure_ascii=False, separators=(",", ":")))]

    def import_daz_package(call):
        return [mailbox.text(json.dumps({"bridge_version": "0.13", "objects": ["Genesis 9", "头发"],
                                         "arguments": call.arguments}, ensure_ascii=False, separators=(",", ":")))]

    tools.update(get_app_info=get_app_info, zap=zap, run_daz_script=off, export_to_blender=export_to_blender,
                 snapshot=snapshot)
    first = _support.listener(root, pid=4242, tools=tools)
    listeners.append(first)
    threads.append(ticking(first, stop))
    busy = _support.listener(root, pid=5151, tools=tools, busy=lambda: DIALOG)
    listeners.append(busy)
    threads.append(ticking(busy, stop))
    blender = _support.listener(root, app="blender", pid=6161, tools={"import_daz_package": import_daz_package})
    listeners.append(blender)
    threads.append(ticking(blender, stop))
    time.sleep(0.2)  # every presence written, the busy one with its reason
    daz_with_apps(s)


def main(argv=None):
    p = argparse.ArgumentParser(description="Record the golden sessions of tests/test_parity.py.")
    p.add_argument("--record", action="store_true",
                   help="write tests/golden/session-<app>.txt from dbmcp.exe (a deliberate change only)")
    args = p.parse_args(argv)
    if not args.record:
        p.error("nothing to do: tests/test_parity.py runs the sessions")
    os.makedirs(GOLDEN, exist_ok=True)
    for app in ("daz", "blender"):
        text = run(app)
        with open(os.path.join(GOLDEN, f"session-{app}.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"session-{app}.txt: {len(text.splitlines())} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main())
