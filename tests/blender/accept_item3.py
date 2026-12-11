# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 3 acceptance (protocol/SPEC.md rules B1 to B5, with M13, S9 and S11).

usage: python -I tests/blender/accept_item3.py [--only window,background] [--versions 5.2,5.3]

window:     Blender 5.2 and 5.3 at the same time, each with a window (opened behind other windows, without focus),
            each running tests/blender/item3_scene.py: the server picks each one with use_instance and every tool's
            result is compared with what that Blender read itself (truth.json). Then both quit.
background: the newest Blender in background mode, listening through `--command dbmcp`.
Heavy: starts Blender; one run at a time, never in a subagent. Every Blender gets --factory-startup and a temporary
BLENDER_USER_RESOURCES inside the run folder, and the run's own mailbox (DBMCP_MAILBOX). The user's Blender profile
folder is compared before and after, and Blender processes this run did not start are listed, never touched.
Writes work/blender-runs/item3-<time>/check.json. Exit code 0 = every check passed.
"""

import base64
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "src"))
from dbmcp import pyrun  # noqa: E402
import tooldefs  # noqa: E402
from mcp_client import Client, data_of, jpeg_size, png_pixels, png_size, text_of  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "blender", "item3_scene.py")
BLENDER_ROOT = os.environ.get("DBMCP_BLENDER_ROOT", r"C:\Program Files\Blender Foundation")
PROFILE = os.path.join(os.environ.get("APPDATA", ""), "Blender Foundation", "Blender")
TOOLS = [t["name"] for t in tooldefs.tools("blender")]  # item 4b added tools (accept_item4b.py checks them)
RENDER = ("s = C.scene\ns.render.engine = 'CYCLES'\ns.cycles.device = 'CPU'\ns.cycles.samples = 4096\n"
          "s.cycles.time_limit = 3.0\ns.render.resolution_percentage = 50\n"
          "bpy.ops.render.render('INVOKE_DEFAULT')\n'started'")


def blender_exe(version):
    return os.path.join(BLENDER_ROOT, f"Blender {version}", "blender.exe")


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


def summary_rows(truth):
    """get_scene_summary's objects as the scene script read them: rule S20 gives the data's name only when it is not
    the object's, and leaves out what lean() leaves out."""
    return [pyrun.lean(dict(o, data=None if o["data"] == o["name"] else o["data"])) for o in truth["objects"]]


def blender_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return {int(line.split('","')[1]) for line in out.splitlines() if line.startswith('"blender.exe"')}


def magenta_share(png):
    """Share of the PNG's pixels that are near magenta (the scene script's viewport background), 0.0 if unreadable."""
    decoded = png_pixels(png)
    if not decoded:
        return 0.0
    width, height, rows = decoded
    near = sum(1 for row in rows for r, g, b in row if r > 200 and b > 200 and g < 60)
    return near / float(width * height)


class Instance:
    def __init__(self, version, folder, root, proc):
        self.version, self.folder, self.root, self.proc = version, folder, root, proc

    @property
    def pid(self):
        return self.proc.pid

    def file(self, name):
        return os.path.join(self.folder, name)

    def truth(self):
        with open(self.file("truth.json"), encoding="utf-8") as f:
            return json.load(f)

    def presence(self):
        try:
            with open(os.path.join(self.root, "presence", f"blender-{self.pid}.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def trigger(self, name):
        open(self.file(name), "w").close()


class Run:
    def __init__(self):
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item3-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results = []
        self.procs = []
        self.logs = []

    def check(self, name, ok, detail: object = ""):
        self.results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
        return ok

    @staticmethod
    def wait_until(test, timeout, poll=0.1):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            value = test()
            if value:
                return value
            time.sleep(poll)
        return None

    def log(self, path):
        f = open(path, "ab")
        self.logs.append(f)
        return f

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender ignores a profile folder that does not exist
        # TEMP/TMP too: Blender saves quit.blend (last-session recovery) and autosaves into the system temp folder,
        # where they would replace the user's own
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=temp, TMP=temp)
        if background:
            cmd = [blender_exe(version), "-b", "--factory-startup", "--python", SCENE, *extra]
        else:
            cmd = [blender_exe(version), "--factory-startup", "--no-window-focus",
                   "-p", str(60 + 80 * place), str(60 + 60 * place), "1100", "700", "--python", SCENE, *extra]
        proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=self.log(os.path.join(folder, "log.txt")),
                                stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return Instance(version, folder, root, proc)

    def ready(self, inst, timeout=120):
        def state():
            if os.path.exists(inst.file("setup.error")):
                return "error"
            if inst.proc.poll() is not None:
                return "exited"
            if os.path.exists(inst.file("truth.json")) and inst.presence():
                return "ready"
            return None
        got = self.wait_until(state, timeout, 0.25)
        detail = got or "timeout"
        if got == "error":
            with open(inst.file("setup.error"), encoding="utf-8") as f:
                detail = f.read()[-1500:]
        return self.check(f"Blender {inst.version} starts, installs the extension and listens (rule B1)",
                          got == "ready", detail if got != "ready" else f"pid {inst.pid}")

    # ------------------------------------------------------------ one Blender with a window

    def details_problems(self, client, truth):
        problems = []
        for name, t in truth["details"].items():
            r, _ = client.tool("get_object_details", {"object": name})
            if r.get("isError"):
                problems.append(f"{name}: {text_of(r)[:300]}")
                continue
            d = data_of(r)
            tr = d["transform"]
            rotation = tr.get("rotation_quaternion") if t["rotation_mode"] == "QUATERNION" else tr.get("rotation_euler")
            # rule S20: what is null, empty or a flag at its usual value is left out; compared as it leaves them
            got = {"type": d["type"], "data": d.get("data"), "parent": d.get("parent"),
                   "children": sorted(d.get("children", [])), "collections": d.get("collections"),
                   "visible": d.get("visible"), "hide": d.get("hide"), "hide_render": d.get("hide_render"),
                   "selected": d.get("selected"), "active": d.get("active"),
                   "location": tr["location"], "rotation_mode": tr["rotation_mode"], "rotation": rotation,
                   "scale": tr["scale"], "dimensions": tr["dimensions"], "world_location": d["world"]["location"],
                   "modifiers": [[m["name"], m["type"]] for m in d.get("modifiers", [])],
                   "materials": d.get("materials")}
            want = {k: t[k] for k in got}
            want["children"] = sorted(want["children"])
            if "mesh" in t:
                m = d.get("mesh", {})
                got["mesh"] = {"vertices": m.get("vertices"), "edges": m.get("edges"), "faces": m.get("faces"),
                               "shape_keys": m.get("shape_keys"), "vertex_groups": m.get("vertex_groups")}
                want["mesh"] = t["mesh"]
            if "camera" in t:
                c = d.get("camera", {})
                got["camera"] = {"lens": c.get("lens"), "use_dof": c.get("use_dof"), "focus_object": c.get("focus_object")}
                want["camera"] = t["camera"]
            if "light" in t:
                li = d.get("light", {})
                got["light"] = {"type": li.get("type"), "energy": li.get("energy"), "color": li.get("color")}
                want["light"] = t["light"]
            if "text" in t:
                got["text"] = d.get("text", {}).get("body")
                want["text"] = t["text"]
            for key in got:
                if pyrun.lean({key: got[key]}) != pyrun.lean({key: want[key]}):
                    problems.append(f"{name}.{key}: tool {got[key]!r} vs Blender {want[key]!r}")
            if name == "Cube":
                custom = d["custom_properties"]
                expect = {"note": truth["injection"], "count": 7, "long_note": truth["long_note"][:200] + "...[cut]"}
                if custom != expect:
                    problems.append(f"Cube.custom_properties: {custom!r}")
        return problems

    def capture_checks(self, client, inst):
        r, s = client.tool("capture_viewport")
        images = [b for b in r.get("content", []) if b["type"] == "image"]
        ok = not r.get("isError") and len(images) == 1 and images[0]["mimeType"] == "image/jpeg"
        detail = text_of(r)[:500]
        if ok:
            data = base64.b64decode(images[0]["data"])
            with open(inst.file("viewport.jpg"), "wb") as f:
                f.write(data)
            info = data_of(r)
            size = jpeg_size(data)
            ok = size == (info["width"], info["height"]) and max(size) <= 1024 and info["view"] in (
                "PERSP", "ORTHO", "CAMERA") and info["captured"][0] >= size[0]
            detail = f"{info}, {s} s"
        self.check(f"Blender {inst.version}: capture_viewport returns a JPEG of the 3D viewport (rule B4)", ok, detail)
        r, _ = client.tool("capture_viewport", {"format": "png", "max_size": 256})
        images = [b for b in r.get("content", []) if b["type"] == "image"]
        data = base64.b64decode(images[0]["data"]) if images else b""
        with open(inst.file("viewport.png"), "wb") as f:
            f.write(data)
        size, share = png_size(data), magenta_share(data)
        # the scene script paints every viewport's background flat magenta: a capture of something else
        # (a splash or a window over the viewport, a black frame) has little or none of it
        self.check(f"Blender {inst.version}: capture_viewport as PNG, scaled to max_size, shows the viewport "
                   "(rule B4)", size is not None and max(size) <= 256 and share >= 0.3,
                   f"{size}, magenta {share:.2f}" if size else text_of(r)[:300])

    def python_checks(self, client, inst, truth):
        v = inst.version
        r, _ = client.tool("run_blender_python", {"code": "1"})
        self.check(f"Blender {v}: run_blender_python is refused while off (rule B5)",
                   r.get("isError") and "没有开启" in text_of(r), text_of(r)[:300])
        inst.trigger("allow-python")
        clicked = self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10)
        r, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: the sidebar switch turns it on (rule B5)",
                   clicked and data_of(r)["raw_script"] is True, text_of(r)[:300])

        r, _ = client.tool("run_blender_python", {
            "code": "print('hi', C.active_object.name)\n[o.name for o in C.scene.objects]"})
        out = data_of(r) if not r.get("isError") else {}
        self.check(f"Blender {v}: Python runs in the 3D viewport's context; value and print come back (rules B2 "
                   "and B5)", out.get("value") == truth["scene_order"] and out.get("printed") == "hi Cube\n",
                   text_of(r)[:500])
        r, _ = client.tool("run_blender_python", {"code": "bpy.ops.mesh.primitive_monkey_add()\nC.active_object.name"})
        added = not r.get("isError") and data_of(r)["value"] == "Suzanne"
        r, _ = client.tool("run_blender_python", {"code": "bpy.ops.ed.undo()\n[o.name for o in C.scene.objects]"})
        after = data_of(r).get("value") if not r.get("isError") else text_of(r)[:300]
        self.check(f"Blender {v}: what a call did is one undo step (rule B5)",
                   added and after == truth["scene_order"], after)
        r, _ = client.tool("run_blender_python", {"code": "print('before')\nx = 1\nraise RuntimeError('boom')"})
        t = text_of(r)
        self.check(f"Blender {v}: a failing call names the error, its line and what it printed (rule B5)",
                   r.get("isError") and "RuntimeError: boom" in t and "(line 3)" in t and "before" in t, t[:400])
        r, _ = client.tool("run_blender_python", {"code": "import sys\nsys.exit(0)"})
        r2, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: sys.exit() in the code does not end Blender (rule B5)",
                   r.get("isError") and "SystemExit" in text_of(r) and not r2.get("isError"), text_of(r)[:300])

        r, _ = client.tool("run_blender_python", {"code": RENDER})
        r2, _ = client.tool("get_app_info")
        busy_now = r2.get("isError") and "正忙" in text_of(r2)
        idle = self.wait_until(lambda: (inst.presence() or {}).get("busy") is False, 60, 0.25)
        r3, _ = client.tool("get_app_info")
        status = "" if idle else self.status(inst)
        self.check(f"Blender {v}: a render a tool started shows as busy at once, then Blender answers again "
                   "(rules B2 and M13)", not r.get("isError") and busy_now and idle and not r3.get("isError"),
                   f"{text_of(r)[:100]} / {text_of(r2)[:200]} / idle {bool(idle)} {status}")

    def status(self, inst):
        """What makes Blender busy, read by the scene script's test timer (for a failed check's detail)."""
        inst.trigger("status")
        if self.wait_until(lambda: os.path.exists(inst.file("status.json")), 5):
            with open(inst.file("status.json"), encoding="utf-8") as f:
                return f.read()
        return "(no status)"

    def instance_checks(self, client, inst):
        v = inst.version
        truth = inst.truth()
        r, _ = client.tool("use_instance", {"pid": inst.pid})
        r, _ = client.tool("get_app_info")
        info = data_of(r) if not r.get("isError") else {}
        self.check(f"Blender {v}: get_app_info through use_instance (rules S11 and B1)",
                   info.get("pid") == inst.pid and info.get("app_version") == truth["version"]
                   and info.get("file") == truth["file"] and info.get("raw_script") is False
                   and info.get("background") is False
                   and os.path.normcase(info.get("mailbox", "")) == os.path.normcase(inst.root), info)

        r, _ = client.tool("get_scene_summary")
        s = data_of(r) if not r.get("isError") else {}
        rows = summary_rows(truth)
        self.check(f"Blender {v}: scene summary lists the objects in tree order as Blender reads them (rules B3 and "
                   "S20)", s.get("objects") == rows, text_of(r)[:600] if s.get("objects") != rows else
                   f"{len(truth['objects'])} objects")
        sc = s.get("scene", {})
        got = [s.get("file"), sc.get("name"), sc.get("frame"), sc.get("render_engine"), sc.get("resolution"),
               sc.get("camera"), s.get("active_object"), sorted(s.get("selected", [])), s.get("counts", {}).get("objects")]
        want = [truth["file"], truth["scene"]["name"], truth["scene"]["frame"], truth["scene"]["render_engine"],
                truth["scene"]["resolution"], truth["scene"]["camera"], truth["active"], truth["selected"],
                len(truth["objects"])]
        self.check(f"Blender {v}: scene summary's file, scene, active object and selection (rule B3)", got == want,
                   f"{got} vs {want}")
        r, _ = client.tool("get_scene_summary", {"max_objects": 2})
        s = data_of(r)
        self.check(f"Blender {v}: max_objects cuts the list and says so (rule B3)",
                   len(s["objects"]) == 2 and "shown" not in s and s["truncated"] is True)

        problems = self.details_problems(client, truth)
        self.check(f"Blender {v}: object details match Blender's own reading (rule B3)", not problems,
                   problems[:10] or f"{len(truth['details'])} objects")
        r, _ = client.tool("get_object_details", {"object": "rig root"})
        self.check(f"Blender {v}: a unique case-insensitive name finds the object (rule B3)",
                   not r.get("isError") and data_of(r)["name"] == "Rig Root")
        r, _ = client.tool("get_object_details", {"object": "cube"})
        t = text_of(r)
        self.check(f"Blender {v}: an ambiguous name lists its candidates (rule B3)",
                   r.get("isError") and "invalid_arguments" in t and "Cube" in t and "CUBE" in t, t[:300])
        r, _ = client.tool("get_object_details", {"object": "Orphan"})
        r2, _ = client.tool("get_object_details", {"object": "No Such Thing"})
        self.check(f"Blender {v}: unknown names and objects outside the scene give clear errors (rule B3)",
                   r.get("isError") and "not in this scene" in text_of(r) and r2.get("isError")
                   and "no object named" in text_of(r2), f"{text_of(r)[:200]} / {text_of(r2)[:200]}")

        self.capture_checks(client, inst)

        inst.trigger("modal")
        started = self.wait_until(lambda: os.path.exists(inst.file("modal.started")), 10)
        busy = self.wait_until(lambda: (inst.presence() or {}).get("busy"), 3, 0.05)
        reason = (inst.presence() or {}).get("busy_reason")
        r, _ = client.tool("get_app_info")
        refused = r.get("isError") and "正忙" in text_of(r)
        idle = self.wait_until(lambda: (inst.presence() or {}).get("busy") is False, 10, 0.1)
        r2, _ = client.tool("get_app_info")
        self.check(f"Blender {v}: a modal operator makes Blender busy, and it answers again afterwards (rules B2 and "
                   "M13)", started and busy and refused and idle and not r2.get("isError"),
                   f"started {bool(started)}, busy {bool(busy)}, refused {bool(refused)}, idle {bool(idle)}")
        # plan item 21: the presence and the refusal name the operator (item3_scene.py's dbmcp_test.hold; Blender
        # gives a running operator's bl_idname in its C form)
        names = ("DBMCP_TEST_OT_hold", "dbmcp_test.hold")
        self.check(f"Blender {v}: the presence and the refusal name the modal operator (rules B2 and M13)",
                   isinstance(reason, dict) and reason.get("kind") == "modal_operator"
                   and reason.get("operator") in names and f'"{reason.get("operator")}"' in text_of(r),
                   f"{reason}; {text_of(r)[:300]}")

        self.python_checks(client, inst, truth)

    def window_phase(self, versions):
        root = os.path.join(self.dir, "mailbox")
        insts = [self.launch(v, f"window-{v}", root, place=i) for i, v in enumerate(versions)]
        if not all([self.ready(i) for i in insts]):
            return
        client = Client(root, self.log(os.path.join(self.dir, "server-window.txt")), app="blender", name="accept_item3")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check("tools/list gives the Blender tools in the catalog's order (rule S9)",
                       names == TOOLS, names)
            r, _ = client.tool("list_instances")
            rows = data_of(r)
            self.check("list_instances lists every Blender with its version (rule S11)",
                       sorted((x["pid"], x["app_version"]) for x in rows)
                       == sorted((i.pid, i.truth()["version"]) for i in insts), rows)
            if len(insts) > 1:
                r, _ = client.tool("get_app_info")
                self.check("with two Blenders and no choice the call asks for use_instance (rule S11)",
                           r.get("isError") and "use_instance" in text_of(r), text_of(r)[:300])
            for inst in insts:
                self.instance_checks(client, inst)
            for inst in insts:
                inst.trigger("stop")
            for inst in insts:
                try:
                    code = inst.proc.wait(60)
                except subprocess.TimeoutExpired:
                    code = None
                inbox = os.path.join(root, "inbox", f"blender-{inst.pid}")
                self.check(f"Blender {inst.version} quits and removes its presence and inbox (rule B1)",
                           code is not None and inst.presence() is None and not os.path.exists(inbox),
                           f"exit {code}")
            r, s = client.tool("get_app_info")
            fresh = Client(root, self.log(os.path.join(self.dir, "server-window.txt")), app="blender")
            try:
                r2, s2 = fresh.tool("get_app_info")
            finally:
                fresh.close()
            self.check("with no Blender open a call fails clearly within seconds, for a client that chose one and "
                       "for a new one (rule S11)",
                       r.get("isError") and "已不在监听" in text_of(r) and s < 5
                       and r2.get("isError") and "没有找到正在监听" in text_of(r2) and s2 < 5,
                       f"{s} s: {text_of(r)[:150]} / {s2} s: {text_of(r2)[:150]}")
            left = [os.path.join(d, f) for sub in ("inbox", "replies", "results")
                    for d, _, files in os.walk(os.path.join(root, sub)) for f in files]
            self.check("nothing is left in the mailbox (rules M7 and M12)", not left, left[:10])
        finally:
            client.close()

    def background_phase(self, version):
        root = os.path.join(self.dir, "mailbox-background")
        inst = self.launch(version, f"background-{version}", root, background=True,
                           extra=["--command", "dbmcp", "--max-seconds", "45", "--allow-python"])
        if not self.ready(inst):
            return
        truth = inst.truth()
        client = Client(root, self.log(os.path.join(self.dir, "server-background.txt")), app="blender",
                        name="accept_item3")
        try:
            r, _ = client.tool("get_app_info")
            info = data_of(r) if not r.get("isError") else {}
            self.check(f"background Blender {version} listens through --command dbmcp, Python allowed on its command "
                       "line (rules B1 and B5)", info.get("background") is True and info.get("raw_script") is True,
                       info)
            r, _ = client.tool("get_scene_summary")
            self.check(f"background Blender {version}: scene summary as Blender reads it (rules B3 and S20)",
                       not r.get("isError") and data_of(r)["objects"] == summary_rows(truth), text_of(r)[:600])
            r, _ = client.tool("capture_viewport")
            self.check(f"background Blender {version}: capture_viewport fails clearly (rule B4)",
                       r.get("isError") and "background" in text_of(r), text_of(r)[:300])
            r, _ = client.tool("run_blender_python", {
                "code": "bpy.ops.mesh.primitive_monkey_add()\n[o.name for o in C.scene.objects]"})
            self.check(f"background Blender {version}: Python runs without a window (rule B5)",
                       not r.get("isError") and sorted(data_of(r)["value"]) == sorted(truth["scene_order"] + ["Suzanne"]),
                       text_of(r)[:300])
        finally:
            client.close()
        try:
            code = inst.proc.wait(90)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"background Blender {version} stops after --max-seconds and removes its presence (rule B1)",
                   code == 0 and inst.presence() is None, f"exit {code}")

    def finish(self):
        for p in self.procs:
            if p.poll() is None:  # only processes this run started
                p.kill()
        for f in self.logs:
            f.close()
        failed = [r for r in self.results if not r["ok"]]
        with open(os.path.join(self.dir, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"results": self.results, "failed": len(failed)}, f, ensure_ascii=False, indent=1)
        print(f"{len(self.results) - len(failed)} passed, {len(failed)} failed; {self.dir}")
        return 1 if failed else 0


def main(argv):
    only = {"window", "background"}
    versions = ["5.2", "5.3"]
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {BLENDER_ROOT}")
        return 2
    run = Run()
    before_profile = profile_snapshot()
    others = blender_pids()
    try:
        if "window" in only:
            run.window_phase(versions)
        if "background" in only:
            run.background_phase(versions[-1])
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
