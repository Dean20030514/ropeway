# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

# blender-run: alone
"""Plan item 9.3c, Blender side: iFacialMocap live on the ARKit names (live.py), from `cargo xtask synth phone`.

Run: cargo xtask blender-run --version all tests/blender/test_ifacialmocap_synth.py   (about 35 s a version)
No Daz content involved, no phone: the cube figure (crates/dbb-synth, `sliders=True`) gets all 52 ARKit names (on
its Smile and Happy sliders, by replacing the extension's arkit.TABLES), and the fake phone, bound to 127.0.0.1 in
a process of its own, answers the receiver's start message with 20 s of frames at 60 fps, silent for 3 s after
13.3 s (a longer stream: -- --seconds 60). Everything binds 127.0.0.1. The test calls the receiver's timer callback
itself (timers do not run in background mode) every 4 ms, as Blender's timer would, and stalls for 50 ms every 2 s (a
burst of 3 frames to read):
  - each tick that read frames: the 52 properties equal the newest frame received, which is one the phone sent, in
    the order sent; frames received = frames sent;
  - two recordings (1.7-8.3 s; 11.7-19.7 s across the silence): as many keys per name as frames received meanwhile,
    the first at the frame the recording started, the values of those frames in order, never closer than 0.4 frames
    (24 fps scene) and the silence kept as a gap;
  - a recording with a clock and a socket of the test's own (root plan item 140: how busy the computer is does not
    count), first with frames up to 3 ms late, then with stalls: every key 0.4 frames after the one before;
  - the silence and the end of the stream: a warning after 2 s, no exception, the start message sent again, and
    "again" when frames come back; a phone that never answers: a warning, no exception;
  - Stop Receiving: no timer, no thread, the port free again;
  - a busy port, an address that is not one, a figure renamed away, a new file: messages, nothing left running.
Negative runs (-- --seconds 12 --mutate scale|slots): frames read at 0.99 of their values fail values_equal_sent;
frames given their tick's slot (bursts not spread back) fail the recordings.
"""

import importlib
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import arkit, package  # noqa: E402

TABLE = {n: (("Smile" if i % 2 else "Happy", 1.0),) for i, n in enumerate(arkit.NAMES)}
FPS = 24
SECONDS = 20.0  # -- --seconds S makes the stream longer or shorter, and the times below with it
PAUSE_AT, PAUSE_FOR = 40 / 60, 3.0  # a fraction of the stream; seconds
RECORDINGS = ((5 / 60, 25 / 60, 100), (35 / 60, 50 / 60, 3000))  # (start, stop: fractions of the stream; scene frame)
STALL_EVERY_S, STALL_S = 2.0, 0.05  # Blender busy drawing now and then: frames wait in the socket and come in a burst
TICK_S = 0.004
TOL_VALUE = 1e-6  # keys hold single precision values
TOL_FRAME = 1e-3  # and single precision frames (2.4e-4 apart near frame 3000)


class Phone:
    """`synth phone` with these options, listening on `port` once made. `frames`: (text, {ARKit name: value}) of each;
    `done`: the thread that waits for its end and leaves in `report` what it did ("sent", "start_messages",
    "error")."""

    def __init__(self, **options):
        with tempfile.TemporaryDirectory() as tmp:
            record = os.path.join(tmp, "frames.json")
            command = [synth.XTASK, "synth", "phone", "--record", record]
            for name, value in options.items():
                command += ["--" + name.replace("_", "-"), str(value)]
            self.process = subprocess.Popen(command, stdout=subprocess.PIPE, encoding="utf-8")
            self.port = json.loads(self.process.stdout.readline())["port"]
            with open(record, encoding="utf-8") as f:
                self.frames = json.load(f)
        self.report = None
        self.done = threading.Thread(target=self._wait)
        self.done.start()

    def _wait(self):
        with self.process:
            self.report = json.loads(self.process.stdout.readline())


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def port_free(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def keys(arm, name):
    from bpy_extras import anim_utils
    ad = arm.animation_data
    if ad is None or ad.action is None:
        return []
    fc = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot).fcurves.find(f'["{name}"]')
    if fc is None:
        return []
    co = [0.0] * (2 * len(fc.keyframe_points))
    fc.keyframe_points.foreach_get("co", co)
    return [(co[2 * i], co[2 * i + 1]) for i in range(len(fc.keyframe_points))]


class Clock:
    """`time` for live.py: the test says how late it is."""

    def __init__(self):
        self.now = 1000.0

    def monotonic(self):
        return self.now


class Wire:
    """The receiver's socket: `waiting` are the datagrams that have arrived."""

    def __init__(self):
        self.waiting = []

    def recvfrom(self, _size):
        if not self.waiting:
            raise BlockingIOError
        return self.waiting.pop(0), ("127.0.0.1", 0)

    def sendto(self, data, _address):
        return len(data)

    def close(self):
        pass


def steady(live, arm, frames, checks, info):
    """20 s at 60 frames a second, read every 4 ms: 10 s in which the frames are up to 3 ms late, and 10 s in which every
    2 s a tick comes 50 ms after the one before."""
    clock, wire, real = Clock(), Wire(), live.time
    live.time = clock
    try:
        assert live.start(arm, "127.0.0.1", free_port(), 9, bind="127.0.0.1") is None
        live._state.sock.close()
        live._state.sock = wire
        scene = bpy.context.scene
        scene.frame_current = 200
        live.start_recording(scene)
        t0, sent, count = clock.now, 0, min(1200, len(frames))
        half = count // 2
        stall = half / 60.0 + STALL_EVERY_S / 2
        while sent < count:
            late = clock.now - t0 >= stall
            stall += STALL_EVERY_S * late
            clock.now += STALL_S if late else TICK_S
            while sent < count and t0 + sent / 60.0 + (sent * 7 % 4 if sent < half else 0) / 1000.0 <= clock.now:
                wire.waiting.append(frames[sent][0].encode("utf-8"))
                sent += 1
            live.tick()
        result = live.stop_recording(scene)
    finally:
        live.stop()
        live.time = real
    got = [kv for kv in keys(arm, "jawOpen") if 200 - 1e-4 <= kv[0] <= result["last_frame"] + 1e-4]
    gaps = [b[0] - a[0] for a, b in zip(got, got[1:])]
    info["steady"] = {"result": result, "keys": len(got), "gaps": [min(gaps), max(gaps)]}
    checks["recording_steady"] = result["frames"] == len(got) == count and got[0][0] == 200.0 and \
        all(abs(g - FPS / 60.0) < TOL_FRAME for g in gaps) and \
        max(abs(kv[1] - f[1]["jawOpen"]) for kv, f in zip(got, frames)) < TOL_VALUE


def tick_for(live, seconds):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        live.tick()
        time.sleep(TICK_S)


def main():
    args = _ext.script_args()
    importer = _ext.install()
    live = importlib.import_module(_ext.MODULE + ".live")
    importer.arkit.TABLES["Genesis9"] = TABLE
    seconds = float(args.get("seconds", SECONDS))
    mutate = args.get("mutate")
    fmt = live.ifacialmocap
    if mutate == "scale":
        parse = fmt.parse_frame

        def scaled(data):
            f = parse(data)
            f["names"] = {n: v * 0.99 for n, v in f["names"].items()}
            return f
        fmt.parse_frame = scaled
    elif mutate == "slots":
        fmt.slots = lambda previous, count, now: [round(now * fmt.RATE)] * count
    checks, info = {}, {"mutate": mutate, "seconds": seconds}
    scene = bpy.context.scene
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    threads = threading.active_count()
    manifest, objects = synth.cube_figure_package(sliders=True)
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(os.path.join(tmp, "pkg"), manifest, objects)
        report = importer.import_package(os.path.join(tmp, "pkg"), bpy.context)
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    checks["all_52_names"] = sorted(importer.arkit_layer(arm)["names"]) == sorted(arkit.NAMES)

    def start_op(**kw):
        with bpy.context.temp_override(active_object=arm, object=arm):
            try:
                return bpy.ops.anim.dbb_face_live_start(bind="127.0.0.1", **kw), None
            except RuntimeError as e:  # an operator's ERROR report
                return {"CANCELLED"}, str(e)

    # ---- the stream from the fake phone
    pc_port = free_port()
    phone = Phone(port=0, pc_port=pc_port, seconds=seconds, fps=60, pause_at=PAUSE_AT * seconds, pause_for=PAUSE_FOR,
                  wait=10.0)
    lookup = {tuple(sent[n] for n in arkit.NAMES): k for k, (_, sent) in enumerate(phone.frames)}
    scene.dbb_ifm_phone, scene.dbb_ifm_port = "127.0.0.1", pc_port
    result, _ = start_op(phone_port=phone.port)
    checks["started"] = result == {"FINISHED"} and live.is_running() and bpy.app.timers.is_registered(live.tick)
    t0 = time.perf_counter()
    seen, prev_k, worst, out_of_order, unknown_frames, stalls = 0, -1, 0.0, 0, 0, 0

    def stream_time(fraction):  # a time of the phone's schedule: after the silence, later by its length
        t = fraction * seconds
        return t + PAUSE_FOR if t >= PAUSE_AT * seconds else t
    recordings, active, messages = [], None, []
    done_at = None
    while True:
        live.tick()
        now = time.perf_counter() - t0
        s = live.status()
        if s is None:
            break
        if s["received"] > seen:
            seen = s["received"]
            last = live.latest()
            k = lookup.get(tuple(last.get(n) for n in arkit.NAMES))
            if k is None:
                unknown_frames += 1
            else:
                out_of_order += k <= prev_k
                prev_k = k
                if active is not None:
                    active["last_k"] = k
            worst = max([worst] + [abs(arm[n] - last[n]) for n in arkit.NAMES])
        msg = live.message()
        if not messages or messages[-1] != msg:
            messages.append(msg)
        if len(recordings) < len(RECORDINGS):
            a, b, frame = RECORDINGS[len(recordings)]
            if active is None and now >= stream_time(a):
                scene.frame_current = frame
                live.start_recording(scene)
                active = {"start_frame": frame, "received": s["received"], "first_k": prev_k + 1, "last_k": None}
            elif active is not None and now >= stream_time(b):
                active["result"] = live.stop_recording(scene)
                active["count"] = s["received"] - active["received"]
                recordings.append(active)
                active = None
        if not phone.done.is_alive() and done_at is None:
            done_at = now
        if done_at is not None and now - done_at > 2.5:  # the end of the stream: quiet, asked again
            break
        if now >= (stalls + 1) * STALL_EVERY_S:
            stalls += 1
            # with the tick's own wait 50 ms, three frame times: 5 ms more and the newest frame waiting is sometimes over
            # half a slot old, which skips a slot (a pause of the main thread does that: platform-facts.md)
            time.sleep(STALL_S - TICK_S)
        time.sleep(TICK_S)
    phone.done.join()
    sent, start_messages, error = (phone.report[k] for k in ("sent", "start_messages", "error"))
    info["phone"] = {"sent": len(sent), "start_messages": start_messages, "error": error,
                     "last_send_s": round(sent[-1][0], 3) if sent else None}
    info["received"] = seen
    info["value_error"], info["out_of_order"], info["unknown_frames"] = worst, out_of_order, unknown_frames
    info["stalls"] = stalls
    checks["phone_ok"] = error is None and len(sent) == round(seconds * 60)
    checks["values_equal_sent"] = seen > 0 and worst == 0.0 and unknown_frames == 0 and out_of_order == 0
    checks["every_frame_received"] = seen == len(sent)
    checks["asked_again_when_quiet"] = start_messages >= 2

    # recordings: one key per frame received, the frames' values, the phone's timing
    rec_info = []
    for r in recordings:
        res = r["result"] or {}
        lo, hi = res.get("first_frame", 0.0), res.get("last_frame", -1.0)
        got = [kv for kv in keys(arm, "jawOpen") if lo - 1e-4 <= kv[0] <= hi + 1e-4]
        ks = list(range(r["first_k"], r["last_k"] + 1)) if r["last_k"] is not None else []
        want = [phone.frames[k][1]["jawOpen"] for k in ks]
        gaps = [b[0] - a[0] for a, b in zip(got, got[1:])]
        rec_info.append({"result": res, "count": r["count"], "keys": len(got), "frames_k": len(ks),
                         "value_error": max([abs(a[1] - b) for a, b in zip(got, want)] or [1.0]),
                         "gap_min": min(gaps or [0.0]), "gap_max": max(gaps or [0.0])})
    info["recordings"] = rec_info
    step = FPS / 60.0
    checks["recordings"] = len(rec_info) == 2 and all(
        x["count"] > 0 and x["keys"] == x["count"] == x["frames_k"] == x["result"].get("frames") and
        x["result"].get("names") == 52 and x["value_error"] < TOL_VALUE and abs(x["gap_min"] - step) < TOL_FRAME
        for x in rec_info)
    checks["recordings_start_at_frame"] = [x["result"].get("first_frame") for x in rec_info] == \
        [float(f) for _, _, f in RECORDINGS]
    checks["silence_kept_as_gap"] = len(rec_info) == 2 and abs(rec_info[1]["gap_max"] - (PAUSE_FOR * FPS + step)) < \
        0.2 * FPS
    texts = [m["text"] for m in messages]
    info["messages"] = texts
    quiet = [m for m in messages if m["level"] == "WARNING" and "No frames" in m["text"]]
    checks["silence_warned"] = len(quiet) >= 2 and any("again" in t for t in texts)

    # ---- Stop Receiving: nothing left
    with bpy.context.temp_override(active_object=arm, object=arm):
        result = bpy.ops.anim.dbb_face_live_stop()
    checks["stopped"] = result == {"FINISHED"} and not live.is_running() and not bpy.app.timers.is_registered(
        live.tick) and port_free(pc_port) and threading.active_count() == threads

    steady(live, arm, phone.frames, checks, info)

    # ---- a phone that never answers
    dead = free_port()
    checks["no_phone_start"] = live.start(arm, "127.0.0.1", pc_port, dead, bind="127.0.0.1") is None
    tick_for(live, 2.3)
    info["no_phone"] = live.message()
    checks["no_phone_warned"] = live.is_running() and live.message()["level"] == "WARNING" and \
        "since the start" in live.message()["text"]
    live.stop()

    # ---- refusals: a busy port, not an address
    busy = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    busy.bind(("127.0.0.1", pc_port))
    result, error = start_op(phone_port=dead)
    busy.close()
    info["busy"] = error
    checks["busy_port"] = result == {"CANCELLED"} and "in use" in (error or "") and not live.is_running() and \
        not bpy.app.timers.is_registered(live.tick)
    problem = live.start(arm, "phone.local", pc_port, dead, bind="127.0.0.1")
    checks["not_an_address"] = problem is not None and "not an IP address" in problem and not live.is_running()
    info["online_access"] = bpy.app.online_access
    if not bpy.app.online_access:  # (with it on, start would send to that address: never in a test)
        problem = live.start(arm, "8.8.8.8", pc_port, dead, bind="127.0.0.1")  # refused before any socket
        checks["internet_needs_online_access"] = problem is not None and "Allow Online Access" in problem and \
            not live.is_running()

    # ---- the figure renamed away while receiving
    live.start(arm, "127.0.0.1", pc_port, dead, bind="127.0.0.1")
    name = arm.name
    arm.name = "Somebody Else"
    live.tick()
    checks["figure_gone"] = not live.is_running() and "is gone" in live.message()["text"] and port_free(pc_port)
    arm.name = name

    # ---- a new file while receiving
    live.start(arm, "127.0.0.1", pc_port, dead, bind="127.0.0.1")
    bpy.ops.wm.read_homefile(use_empty=True)
    checks["new_file_stops"] = not live.is_running() and port_free(pc_port) and not bpy.app.timers.is_registered(
        live.tick)

    _ext.finish(args, checks, info)


main()
