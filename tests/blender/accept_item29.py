# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 29 acceptance, Blender side: rule B5's notes after code that loads a file (29c) and rule S21's notes on
a Blender that restarted or listens anew (29a).

usage: python -I tests/blender/accept_item29.py [--versions 5.2,5.3]

Per version, one server and three Blenders with a window, one after the other (opened behind other windows, without
focus), each running tests/blender/item29_scene.py: run_blender_python then runs read_homefile (after a change, so
unsaved changes are lost), read_factory_settings (which turns the extension off; the scene script enables it again)
and open_mainfile. Each next Blender is a new process, so its first call is told the one before stopped listening.
Heavy: starts Blender; one run at a time, never in a subagent. Every Blender gets --factory-startup, a temporary
BLENDER_USER_RESOURCES and TEMP inside the run folder, and the run's own mailbox (DBMCP_MAILBOX). The user's Blender
profile folder is compared before and after; Blender processes this run did not start are listed, never touched.
Writes work/blender-runs/item29-<time>/check.json. Exit code 0 = every check passed.
"""

import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
from mcp_client import Client, data_of, text_of  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "blender", "item29_scene.py")
BLENDER_ROOT = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")
PROFILE = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
GONE = "已不在监听"  # S21: the Blender of the call before stopped listening, another answers
ANEW = "重新开始了监听"  # S21: the same process listens anew


def profile_snapshot():
    found = {}
    for folder, _, files in os.walk(PROFILE):
        for name in files:
            path = os.path.join(folder, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            found[os.path.relpath(path, PROFILE)] = (st.st_size, st.st_mtime_ns)
    return found


def blender_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"blender.exe"')}


class Run:
    def __init__(self, versions):
        self.versions = versions
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item29-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results = []

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
        return ok

    @staticmethod
    def wait_until(test, timeout, poll=0.2):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def presence(self, root, pid):
        try:
            with open(os.path.join(root, "presence", f"blender-{pid}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def trigger(self, folder, name, answer, timeout=10):
        open(os.path.join(folder, name), "w").close()
        got = self.wait_until(lambda: [x for x in (answer, name + ".error")
                                       if os.path.exists(os.path.join(folder, x))], timeout)
        if not got:
            return None
        with open(os.path.join(folder, got[0]), encoding="utf-8") as f:
            text = f.read()
        os.remove(os.path.join(folder, got[0]))
        if got[0].endswith(".error"):
            return {"error": text[-1500:]}
        return json.loads(text) if answer.endswith(".json") else True

    def launch(self, version, tag, root):
        folder = os.path.join(self.dir, f"{version}-{tag}")
        for sub in ("temp", "user"):  # Blender ignores a profile folder that does not exist
            os.makedirs(os.path.join(folder, sub))
        # TEMP/TMP too: Blender saves quit.blend and autosaves there, where they would replace the user's own
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=os.path.join(folder, "temp"), TMP=os.path.join(folder, "temp"))
        exe = os.path.join(BLENDER_ROOT, f"Blender {version}", "blender.exe")
        log = open(os.path.join(folder, "log.txt"), "ab")
        proc = subprocess.Popen([exe, "--factory-startup", "--no-window-focus", "-p", "80", "80", "1000", "650",
                                 "--python", SCENE], env=env, stdin=subprocess.DEVNULL, stdout=log,
                                stderr=subprocess.STDOUT)
        ready = self.wait_until(lambda: proc.poll() is not None or os.path.exists(os.path.join(folder, "setup.error"))
                                or (os.path.exists(os.path.join(folder, "ready")) and self.presence(root, proc.pid)),
                                120)
        ok = bool(ready) and proc.poll() is None and os.path.exists(os.path.join(folder, "ready"))
        self.check(f"Blender {version} ({tag}) starts and listens", ok, f"pid {proc.pid}")
        return folder, proc, ok

    def quit(self, folder, proc):
        if proc.poll() is None:
            open(os.path.join(folder, "stop"), "w").close()
            if self.wait_until(lambda: proc.poll() is not None, 20) is None:
                proc.kill()  # started by this run
        proc.wait(10)

    def python(self, client, code):
        r, _ = client.tool("run_blender_python", {"code": code})
        return r, (data_of(r) if not r.get("isError") else None)

    # ------------------------------------------------------------ one version

    def version(self, v):
        root = os.path.join(self.dir, f"{v}-mailbox")
        os.makedirs(root)
        client = Client(root, open(os.path.join(self.dir, f"{v}-server.log"), "ab"), app="blender")
        try:
            folder, proc, ok = self.launch(v, "homefile", root)
            if ok:
                self.homefile(v, client, root, folder, proc)
            self.quit(folder, proc)
            before = proc.pid
            folder, proc, ok = self.launch(v, "factory", root)
            if ok:
                self.factory(v, client, root, folder, proc, before)
            self.quit(folder, proc)
            before = proc.pid
            folder, proc, ok = self.launch(v, "open", root)
            if ok:
                self.open(v, client, root, folder, proc, before)
            self.quit(folder, proc)
        finally:
            client.close()

    def homefile(self, v, client, root, folder, proc):
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: the first call of a server is told nothing (rule S21)",
                   not r.get("isError") and "注意" not in text_of(r), text_of(r)[-300:])
        self.check(f"Blender {v}: the user turns raw Python on", self.trigger(folder, "allow-python",
                                                                               "allow-python.done") is True)
        started = (self.presence(root, proc.pid) or {}).get("started")
        r, d = self.python(client, "D.objects['First Marker'].location.x = 3.0\n'changed'")
        self.check(f"Blender {v}: code that loads nothing has no notes (rule B5)", d == {"value": "changed"},
                   text_of(r)[:500])
        r, d = self.python(client, "bpy.ops.wm.read_homefile()\n'done'")
        notes = (d or {}).get("notes", [])
        self.check(f"Blender {v}: read_homefile is told: a new file, unsaved changes lost, no undo (rule B5)",
                   d is not None and d.get("value") == "done" and len(notes) == 2
                   and "a new, unsaved file" in notes[0] and "unsaved changes, which are lost" in notes[1]
                   and "cannot be undone" in notes[1], text_of(r)[:1500])
        time.sleep(1.0)
        p = self.presence(root, proc.pid)
        self.check(f"Blender {v}: Blender still listens after read_homefile (rule B2's persistent timer)",
                   p is not None and p.get("started") == started, p)
        r, _ = client.tool("get_scene_summary")
        names = [o["name"] for o in (data_of(r).get("objects", []) if not r.get("isError") else [])]
        self.check(f"Blender {v}: the scene is the startup file's, with no restart note (rules B5, S21)",
                   sorted(names) == ["Camera", "Cube", "Light"] and "注意" not in text_of(r), text_of(r)[-500:])

    def factory(self, v, client, root, folder, proc, before):
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: a new Blender's first call is told the one before stopped listening (rule S21)",
                   GONE in text_of(r) and f"pid {before}" in text_of(r), text_of(r)[-400:])
        self.trigger(folder, "allow-python", "allow-python.done")
        r, d = self.python(client, "bpy.ops.wm.read_factory_settings()\n'done'")
        notes = (d or {}).get("notes", [])
        self.check(f"Blender {v}: read_factory_settings is told, with enabling DazBlenderMCP again (rule B5)",
                   d is not None and d.get("value") == "done" and len(notes) == 3
                   and "had no unsaved changes" in notes[1] and "enable it again" in notes[2], text_of(r)[:1500])
        gone = self.wait_until(lambda: self.presence(root, proc.pid) is None, 5)
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: factory settings turned the extension off: nobody listens (rule B5)",
                   gone and r.get("isError") and "没有找到正在监听的 Blender" in text_of(r), text_of(r)[:300])
        self.check(f"Blender {v}: the user enables DazBlenderMCP again", self.trigger(folder, "enable", "enable.done")
                   is True and self.wait_until(lambda: self.presence(root, proc.pid), 10))
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: the same process listening anew is told once (rule S21)",
                   ANEW in text_of(r) and f"pid {proc.pid}" in text_of(r), text_of(r)[-400:])
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: ... and not again", not r.get("isError") and "注意" not in text_of(r),
                   text_of(r)[-300:])

    def open(self, v, client, root, folder, proc, before):
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: the next new Blender is told too (rule S21)",
                   GONE in text_of(r) and f"pid {before}" in text_of(r), text_of(r)[-400:])
        self.trigger(folder, "allow-python", "allow-python.done")
        started = (self.presence(root, proc.pid) or {}).get("started")
        other = os.path.join(folder, "other.blend")
        r, d = self.python(client, f"bpy.ops.wm.open_mainfile(filepath={other!r})\n'done'")
        notes = (d or {}).get("notes", [])
        self.check(f"Blender {v}: open_mainfile is told with the file now open (rule B5)",
                   d is not None and len(notes) == 2 and f'the file "{other}"' in notes[0]
                   and "had no unsaved changes" in notes[1], text_of(r)[:1500])
        time.sleep(1.0)
        p = self.presence(root, proc.pid)
        r, _ = client.tool("get_scene_summary")
        d = data_of(r) if not r.get("isError") else {}
        self.check(f"Blender {v}: Blender still listens, with the other file's scene (rules B2, B5)",
                   p is not None and p.get("started") == started and d.get("file") == other
                   and "Other Marker" in [o["name"] for o in d.get("objects", [])], text_of(r)[-500:])

    def main(self):
        snapshot = profile_snapshot()
        theirs = blender_pids()
        try:
            for v in self.versions:
                self.version(v)
        finally:
            self.check("the user's Blender profile is untouched", profile_snapshot() == snapshot)
            others = sorted(theirs)
            if others:
                print(f"Blender processes this run did not start (left alone): {others}", flush=True)
            with open(os.path.join(self.dir, "check.json"), "w", encoding="utf-8") as f:
                json.dump({"versions": self.versions, "results": self.results}, f, ensure_ascii=False, indent=1)
        failed = [r for r in self.results if not r["ok"]]
        print(f"{len(self.results) - len(failed)} of {len(self.results)} checks passed; record: {self.dir}")
        return 1 if failed else 0


if __name__ == "__main__":
    args = sys.argv[1:]
    versions = args[args.index("--versions") + 1].split(",") if "--versions" in args else ["5.2", "5.3"]
    sys.exit(Run(versions).main())
