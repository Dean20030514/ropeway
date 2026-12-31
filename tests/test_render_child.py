# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Rule B11 with M17 (spec/SERVER.md): render_image's child Blender, outside Blender. These tests wait for real processes,
so `cargo xtask check` runs them beside the others.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import _mailbox
import test_blender_ext as ext
from ai import ToolError, image

FAKE_RENDER = os.path.join(_mailbox.ROOT, "tests", "fakerender.py")
RENDER_STOP_CHECK = "os.path.exists(stop_file) or now >= end"
RENDER_KILL = "                child.kill()\n                killed = True\n"
CHILD_RAISE = "            signal.raise_signal(signal.SIGINT)"
CHILD_RAISE_AT_START = "            if self.wanted:\n                self._raise()\n"
CHILD_SAVE = 'if record["result"] and rendered is not None:'
RENDER_DEVICES = '        command.append(json.dumps(devices, separators=(",", ":")))'
CHILD_DEVICES = "    if devices is not None:\n"


# Under this a render of 20 s was stopped or skipped. No tighter: what takes 1.2 s on an idle computer took up to 2.8 s
# while cargo built beside it (2026-12-17, 2026-12-24), so a bound of 1 or 2 s fails now and then without a fault. Also
# the grace period of every test that is not about ending the child: a child that stops by itself is not ended first.
STOPPED_S = 10.0


class LateClock:
    """render.py's time module for a test of its limit: `jump` s later from 0.5 s after the fake child's render began
    (its FAKE_PHASES file `phases`), so that the limit passes during the render however long the child took to start."""

    sleep = staticmethod(time.sleep)

    def __init__(self, phases, jump):
        self.phases, self.jump, self.began = phases, jump, None

    def monotonic(self):
        now = time.monotonic()
        if self.began is None and os.path.exists(self.phases):
            with open(self.phases, encoding="utf-8") as f:
                self.began = now if "rendering" in f.read().split() else None
        return now + (self.jump if self.began is not None and now - self.began >= 0.5 else 0)


class RenderChildTest(unittest.TestCase):
    """Rule B11 with M17: render_image's child Blender (render.py's render_in_child and renderchild.py), with
    tests/fakerender.py in Blender's place. Blender itself is checked live."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dbmcp-render-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def module(self, render_text=None, child_text=None, cycles=None, app=None, trusting=False, drivers=(),
               **constants):
        """render.py's functions, run with python in Blender's place; `child_text` replaces renderchild.py; `cycles`,
        this session's Cycles preferences (none: no Cycles add-on). What says whether the session runs a file's
        scripts: `app` adds to bpy.app, `trusting` is the preference, `drivers` those in use. Blender's own switches
        are left out of the command, which python would refuse, and kept in ns["switches"]."""
        addons = {} if cycles is None else {"cycles": types.SimpleNamespace(preferences=cycles)}
        app = dict({"autoexec_fail": False, "autoexec_fail_quiet": False, "autoexec_override": None}, **(app or {}))
        used = types.SimpleNamespace(animation_data=types.SimpleNamespace(drivers=drivers))
        ns = {"os": os, "time": time, "json": json, "shutil": shutil, "subprocess": subprocess,
              "__file__": os.path.join(ext.EXT, "render.py"),
              "bpy": types.SimpleNamespace(
                  app=types.SimpleNamespace(binary_path=sys.executable, **app),
                  context=types.SimpleNamespace(
                      preferences=types.SimpleNamespace(
                          addons=addons, filepaths=types.SimpleNamespace(use_scripts_auto_execute=trusting)),
                      evaluated_depsgraph_get=lambda: types.SimpleNamespace(
                          ids=[types.SimpleNamespace(), types.SimpleNamespace(animation_data=None), used]))),
              "tools": types.SimpleNamespace(invalid=lambda m: ToolError("invalid_arguments", m)),
              "ToolError": ToolError, "image": image}
        ext.run_module("render.py", ns, {"render.py": render_text} if render_text else {})
        ns.update(dict(STOP_GRACE_S=STOPPED_S), **constants)
        supervise, ns["switches"] = ns["supervise"], []

        def run_python(command, *rest):
            head = command[:command.index("--python-exit-code")]
            ns["switches"] += [x for x in head if x.endswith("-autoexec")]
            return supervise([x for x in command if x not in ns["switches"]], *rest)
        ns["supervise"] = run_python
        if child_text is not None:
            ns["CHILD"] = os.path.join(self.tmp, f"renderchild-{len(os.listdir(self.tmp))}.py")
            with open(ns["CHILD"], "w", encoding="utf-8") as f:
                f.write(child_text)
        return ns

    def render(self, ns, stop_after=None, max_seconds=60, stop_at=None, **fake):
        """One render_in_child; the marker appears `stop_after` seconds in, or with `stop_at` that long after the fake
        child reached that phase (tests/fakerender.py's "starting", "rendering"): the child's start takes from about
        0.5 s to well over 1 s, so a stop timed from here can come before the phase it is about (measured 2026-12-17,
        one run in three under load). since_stop: seconds from the marker to the end. `fake`: fakerender.py's FAKE_*."""
        n = len(os.listdir(self.tmp))
        root = os.path.join(self.tmp, f"mailbox-{n}")
        folder = os.path.join(root, "results", "r1")
        os.makedirs(folder)
        inbox = _mailbox.inbox_path(root, "blender", os.getpid())
        os.makedirs(inbox)
        marker = os.path.join(inbox, "r1.stop")
        call = types.SimpleNamespace(root=root, id="r1", results_dir=lambda: folder, stop_file=marker)
        copy = os.path.join(folder, "scene.blend")  # python runs it: fakerender.py stands in for the copy
        shutil.copy(FAKE_RENDER, copy)
        stopped_at, done, waiter = [], threading.Event(), None

        def stop():
            stopped_at.append(time.monotonic())
            open(marker, "w").close()
        if stop_at is not None:
            fake["phases"] = phases = os.path.join(self.tmp, f"phases-{n}.txt")

            def reached():
                try:
                    with open(phases, encoding="utf-8") as f:
                        return stop_at in f.read().split()
                except OSError:
                    return False

            def stop_later():
                while not done.is_set() and not reached():
                    done.wait(0.01)
                if not done.wait(stop_after):  # the render ended first (a failed child): no marker
                    stop()
            waiter = threading.Thread(target=stop_later)
            waiter.start()
        elif stop_after == 0:
            stop()
        elif stop_after is not None:
            timer = threading.Timer(stop_after, stop)
            timer.start()
            self.addCleanup(timer.cancel)
        file, notes = os.path.join(self.tmp, f"render-{n}.png"), []
        with mock.patch.dict(os.environ, {f"FAKE_{k.upper()}": str(v) for k, v in fake.items()}):
            t0 = time.monotonic()
            stopped, seconds = ns["render_in_child"](call, copy, file, max_seconds, notes)
        end = time.monotonic()
        if waiter:
            done.set()
            waiter.join()
        elif stop_after is not None and stop_after > 0:
            timer.join()
        content, record = None, {}
        if os.path.isfile(file):
            with open(file, encoding="utf-8") as f:
                content = f.read().split()[0]
        if os.path.isfile(os.path.join(folder, "child.json")):
            with open(os.path.join(folder, "child.json"), encoding="utf-8") as f:
                record = json.load(f)
        return types.SimpleNamespace(stopped=stopped, seconds=seconds, notes=notes, file=content, elapsed=end - t0,
                                     since_stop=end - stopped_at[0] if stopped_at else None,
                                     left=sorted(os.listdir(folder)), marker=os.path.exists(marker), record=record)

    def assert_clean(self, got):
        # B11: the copy and the child's temporary folder go; M17: so does the marker
        self.assertFalse({"scene.blend", "tmp"} & set(got.left), got.left)
        self.assertIn("child.log", got.left)
        self.assertFalse(got.marker)

    def test_a_render_that_finishes(self):
        got = self.render(self.module(), render_s=0.6)
        self.assertEqual((got.stopped, got.file, got.notes), (False, "full", []))
        self.assert_clean(got)

    def test_scripts_run_as_in_the_open_session(self):
        # rule B11: the child loads a copy from another folder and reads the saved preferences, so a rig whose drivers
        # the user allowed for this session only would render unposed: the child is told what holds here, and never
        # allowed what the session blocks. Blender 5.3 says it (bpy.app.autoexec); on 5.2 it follows from the rest
        def driver(kind="SCRIPTED", simple=False, mute=False):
            return types.SimpleNamespace(mute=mute, driver=types.SimpleNamespace(type=kind, is_simple_expression=simple,
                                                                                 is_valid=True))
        # a real child for one of each: it is given the switch that says so, and renders
        for want, switch, given in ((True, "--enable-autoexec", dict(app={"autoexec": True})),
                                    (False, "--disable-autoexec", dict(app={"autoexec": False}, trusting=True))):
            ns = self.module(**given)
            self.assertIs(ns["scripts_allowed"](), want, given)
            got = self.render(ns, render_s=0.1)
            self.assertEqual((ns["switches"], got.file), ([switch], "full"), given)
        for want, given in ((False, dict()),
                            (True, dict(trusting=True)),
                            (False, dict(trusting=True, app={"autoexec_fail": True})),
                            (False, dict(trusting=True, app={"autoexec_fail_quiet": True})),
                            (True, dict(app={"autoexec_override": True})),
                            (False, dict(app={"autoexec_override": False}, trusting=True)),
                            (True, dict(drivers=[driver(simple=True), driver()])),  # it ran, and nothing was blocked
                            (False, dict(drivers=[driver("AVERAGE"), driver(simple=True), driver(mute=True)])),
                            (False, dict(drivers=[driver()], app={"autoexec_fail": True}))):
            self.assertIs(self.module(**given)["scripts_allowed"](), want, given)

    def test_a_stop_saves_what_was_rendered(self):
        # rules B11 and M17: the marker, 0.5 s into the render, makes the child raise one SIGINT; the render stops at
        # its next check, and what it had rendered is saved, before the grace period ends: no note says otherwise
        with open(os.path.join(ext.EXT, "renderchild.py"), encoding="utf-8") as f:
            child = f.read()
        render = ext.source("render.py")
        got = self.render(self.module(), stop_at="rendering", stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file, got.notes), (True, "partial", []))
        self.assertLess(got.since_stop, STOPPED_S)
        self.assert_clean(got)
        # negative controls: a parent that never looks at the marker renders to the end; a child that never raises
        # SIGINT is ended after the grace period, with nothing saved; one that saves only finished renders saves nothing
        # (the stop in the render, as above: one before it would save nothing either way)
        self.assertIn(RENDER_STOP_CHECK, render)
        got = self.render(self.module(render.replace(RENDER_STOP_CHECK, "now >= end")), stop_after=0.5, render_s=2)
        self.assertEqual((got.stopped, got.file), (False, "full"))
        self.assertIn(CHILD_RAISE, child)
        got = self.render(self.module(child_text=child.replace(CHILD_RAISE, "            pass"), STOP_GRACE_S=1.0),
                          stop_at="rendering", stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        self.assertIn("had not stopped", got.notes[0])
        self.assertIn(CHILD_SAVE, child)
        got = self.render(self.module(child_text=child.replace(CHILD_SAVE, CHILD_SAVE.replace(
            'record["result"]', '"FINISHED" in record["result"]'))), stop_at="rendering", stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))

    def test_a_stop_as_the_render_starts(self):
        # rule B11: the render clears a break raised before it starts, so a stop that comes while it starts (0.3 s
        # into its 1.5 s start) is raised from render_pre: the render stops before its first sample, with nothing to
        # save, by itself before the grace period would end it
        with open(os.path.join(ext.EXT, "renderchild.py"), encoding="utf-8") as f:
            child = f.read()
        got = self.render(self.module(), stop_at="starting", stop_after=0.3, start_s=1.5, render_s=20)
        self.assertEqual((got.stopped, got.file, got.notes), (True, None, []))
        self.assertLess(got.since_stop, STOPPED_S)
        self.assert_clean(got)
        # negative control: without the raise from render_pre the stop is lost and the render runs to its end
        self.assertIn(CHILD_RAISE_AT_START, child)
        got = self.render(self.module(child_text=child.replace(CHILD_RAISE_AT_START, "")),
                          stop_at="starting", stop_after=0.3, start_s=1.5, render_s=1)
        self.assertEqual((got.stopped, got.file), (False, "full"))

    def test_a_stop_before_the_render_renders_nothing(self):
        # rule B11: a stop while the child loads the copy skips the render (or, if renderchild.py's stdin thread reads
        # it a moment late, stops it from render_pre): nothing is rendered either way
        got = self.render(self.module(), stop_after=0, load_s=1, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        self.assertLess(got.elapsed, STOPPED_S)
        self.assert_clean(got)

    def test_a_child_that_does_not_stop_is_ended(self):
        # rule B11: the child is ended once the grace period (1 s) after the stop has passed
        render = ext.source("render.py")
        got = self.render(self.module(STOP_GRACE_S=1.0), stop_at="rendering", stop_after=0.3, stuck=1, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        self.assertIn("had not stopped 1 s after it was asked to and was ended", got.notes[0])
        self.assertGreaterEqual(got.since_stop, 1.0)
        self.assertLess(got.since_stop, STOPPED_S)
        self.assert_clean(got)
        # negative control: a parent that never ends it waits for the render's own end
        self.assertIn(RENDER_KILL, render)
        got = self.render(self.module(render.replace(RENDER_KILL, "                pass\n"), STOP_GRACE_S=1.0),
                          stop_at="rendering", stop_after=0.3, stuck=1, render_s=3)
        self.assertEqual((got.stopped, got.file), (False, "full"))
        self.assertGreater(got.elapsed, 3)

    def test_a_render_past_its_limit_is_stopped(self):
        # rule B11: 240 s past max_seconds the child is asked to stop, and what it had rendered is saved
        def render(jump, render_s):
            phases = os.path.join(self.tmp, f"limit-{jump}.txt")
            ns = self.module()
            ns["time"] = LateClock(phases, jump)
            return self.render(ns, max_seconds=60, phases=phases, render_s=render_s)
        got = render(60 + 240, 20)
        self.assertEqual((got.stopped, got.file), (True, "partial"))
        self.assertEqual(got.notes, ["the render ran 240 s past max_seconds and was stopped"])
        self.assert_clean(got)
        # negative control: one that ends 30 s before that limit is not asked to stop
        got = render(60 + 240 - 30, 1)
        self.assertEqual((got.stopped, got.file, got.notes), (False, "full", []))

    def test_the_sessions_cycles_devices(self):
        # rule B11: the child reads the saved preferences only (measured on 5.2.6 and 5.3.1, 2026-12-18), so it is
        # given this session's Cycles device type and devices; fakerender.py's saved ones are CUDA on its first device
        session = types.SimpleNamespace(compute_device_type="OPTIX", devices=[
            types.SimpleNamespace(id="OPTIX_GPU1", use=True), types.SimpleNamespace(id="OPTIX_GPU0", use=False),
            types.SimpleNamespace(id="CPU", use=True)])
        saved = {"type": "CUDA", "use": ["CUDA_GPU0"]}
        got = self.render(self.module(cycles=session), render_s=0.3)
        self.assertEqual((got.stopped, got.file, got.notes), (False, "full", []))
        self.assertEqual(got.record["devices"], {"type": "OPTIX", "use": ["CPU", "OPTIX_GPU1"]})
        self.assert_clean(got)
        # without the Cycles add-on in this session nothing is given: the saved ones
        got = self.render(self.module(), render_s=0.3)
        self.assertEqual((got.file, got.notes, got.record["devices"]), ("full", [], saved))
        # a type the child's Blender does not have: it renders on the saved ones, and says so
        got = self.render(self.module(cycles=types.SimpleNamespace(compute_device_type="HIP", devices=[])),
                          render_s=0.3)
        self.assertEqual((got.file, got.record["devices"]), ("full", saved))
        self.assertIn("rendered on the saved Cycles devices", got.notes[0])
        self.assertIn('enum "HIP" not found', got.notes[0])
        # negative controls: a parent that does not give them, a child that does not use them: the saved ones
        render, child = ext.source("render.py"), ext.source("renderchild.py")
        self.assertIn(RENDER_DEVICES, render)
        got = self.render(self.module(render.replace(RENDER_DEVICES, "        pass"), cycles=session), render_s=0.3)
        self.assertEqual(got.record["devices"], saved)
        self.assertIn(CHILD_DEVICES, child)
        got = self.render(self.module(child_text=child.replace(CHILD_DEVICES, "    if False:\n"), cycles=session),
                          render_s=0.3)
        self.assertEqual(got.record["devices"], saved)

    def test_a_child_that_fails(self):
        # rule B11: a child that ends without the file is a failure, with the end of its output
        with self.assertRaises(ToolError) as caught:
            self.render(self.module(), crash=1)
        self.assertEqual(caught.exception.code, "failed")
        self.assertIn("the fake render failed", caught.exception.message)

    def test_a_child_whose_parent_goes_ends(self):
        # rule B11: the child ends when its stdin closes
        record = os.path.join(self.tmp, "record.json")
        with mock.patch.dict(os.environ, {"FAKE_RENDER_S": "20"}):
            child = subprocess.Popen([sys.executable, FAKE_RENDER, "--python", os.path.join(ext.EXT, "renderchild.py"),
                                      "--", os.path.join(self.tmp, "x.png"), record], stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        child.stdin.close()
        self.assertEqual(child.wait(timeout=5), 4)
        self.assertFalse(os.path.exists(record))


if __name__ == "__main__":
    unittest.main()
