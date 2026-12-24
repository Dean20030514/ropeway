# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""iFacialMocap live preview on a figure's ARKit names (plan item 9.3c; dbb_format.ifacialmocap).

`start` opens a UDP socket on the app's port, sends the app's start message to the phone and polls the socket from a
Blender timer (no thread): each tick reads every frame waiting, sets the figure's ARKit name properties to the newest
and, while recording, keeps them all. Frames get 1/60-second slots by when they were read (a burst read together is
spread back one slot each), so recorded keys keep the phone's timing, gaps included. `stop` writes the recording as
keys (capture.write_keys), unregisters the timer and closes the socket: nothing is left running. A busy port, a
phone that does not answer or goes quiet, and a figure that is removed are messages, never exceptions; while the phone
is quiet the start message is sent again every second.
"""

import collections
import errno
import ipaddress
import math
import socket
import time

import bpy

from . import capture, importer
from .dbb_format import ifacialmocap

TICK_S = 0.004
QUIET_S = 2.0  # no frame for this long: the phone is reported quiet
ASK_AGAIN_S = 1.0  # while quiet, the start message again this often
MAX_PER_TICK = 2000
BUSY = {errno.EADDRINUSE, errno.EACCES, 10048, 10013}  # WSAEADDRINUSE, WSAEACCES

_state = None
_message = {"text": "", "level": "INFO"}


class _Receiver:
    def __init__(self, rig, sock, phone, port, phone_port):
        self.rig_name, self.sock, self.phone, self.port, self.phone_port = rig.name, sock, phone, port, phone_port
        self.names = set(importer.arkit_layer(rig)["names"])
        self.started = self.last_at = self.asked_at = time.monotonic()
        self.received, self.ignored, self.unknown = 0, 0, set()
        self.recent = collections.deque()
        self.latest = {}
        self.quiet = False
        self.recording: dict | None = None  # {"t0", "previous", "frames": [(slot, values)], "start_frame"}


def _note(text, level="INFO"):
    _message["text"], _message["level"] = text, level
    return text


def message():
    """The receiver's last message: {"text", "level"} ("INFO", "WARNING" or "ERROR")."""
    return dict(_message)


def is_running():
    return _state is not None


def status():
    """What the panel shows while receiving: {"phone", "port", "rig", "received", "fps", "recording", "quiet"}."""
    if _state is None:
        return None
    return {"phone": _state.phone, "port": _state.port, "rig": _state.rig_name, "received": _state.received,
            "fps": len(_state.recent), "quiet": _state.quiet,
            "recording": None if _state.recording is None else len(_state.recording["frames"])}


def latest():
    """The newest frame's ARKit values (all names it carried), for tests and the panel."""
    return dict(_state.latest) if _state else {}


def _ask(state):
    state.asked_at = time.monotonic()
    try:
        state.sock.sendto(ifacialmocap.START.encode("utf-8"), (state.phone, state.phone_port))
        return None
    except OSError as e:
        return f"{e}"


def start(rig, phone, port=ifacialmocap.PORT, phone_port=ifacialmocap.PORT, bind="0.0.0.0"):
    """Receive from the phone at `phone` (an IP address) onto `rig`'s ARKit names. Returns None, or why not."""
    stop(keep_recording=False)
    if not importer.arkit_layer(rig)["names"]:
        return _note(f"{rig.name} has no ARKit names (send its face slider groups from Daz)", "ERROR")
    try:
        address = ipaddress.ip_address(phone.strip())
    except ValueError:
        return _note(f"'{phone}' is not an IP address: type the address iFacialMocap shows on the phone", "ERROR")
    if address.is_global and not bpy.app.online_access:  # a phone on the local network is not the internet
        return _note(f"{address} is on the internet and Blender's Allow Online Access is off (Preferences > System > "
                     f"Network)", "ERROR")
    phone = str(address)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind((bind, port))
    except OSError as e:
        sock.close()
        if e.errno in BUSY or getattr(e, "winerror", None) in BUSY:
            return _note(f"Port {port} is in use: another program receives iFacialMocap (close it, or change the "
                         f"port here and in the app)", "ERROR")
        return _note(f"Cannot listen on port {port}: {e}", "ERROR")
    sock.setblocking(False)
    state = _Receiver(rig, sock, phone, port, phone_port)
    problem = _ask(state)
    if problem:
        sock.close()
        return _note(f"Cannot reach the phone at {phone}: {problem}", "ERROR")
    global _state
    _state = state
    if not bpy.app.timers.is_registered(tick):
        bpy.app.timers.register(tick, first_interval=TICK_S)
    _note(f"Waiting for iFacialMocap at {phone} (port {port})")
    return None


def stop(keep_recording=True):
    """Stop receiving; a recording under way becomes keys unless `keep_recording` is False. Returns the recording's
    result (see `stop_recording`) or None."""
    global _state
    result = None
    if _state is not None and _state.recording is not None and keep_recording:
        result = stop_recording()
    if bpy.app.timers.is_registered(tick):
        bpy.app.timers.unregister(tick)
    if _state is not None:
        _state.sock.close()
        received = _state.received
        _state = None
        if result is None:
            _note(f"Stopped receiving ({received} frames)")
    return result


def _redraw():
    wm = bpy.context.window_manager
    for window in (wm.windows if wm else []):
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def tick():
    """Timer callback: read the frames waiting, show the newest, keep them when recording."""
    state = _state
    if state is None:
        return None
    rig = bpy.data.objects.get(state.rig_name)
    if rig is None or not importer.arkit_layer(rig)["names"]:
        stop(keep_recording=False)
        _note(f"{state.rig_name} is gone: stopped receiving", "WARNING")
        return None
    frames = []
    for _ in range(MAX_PER_TICK):
        try:
            data, addr = state.sock.recvfrom(ifacialmocap.MAX_DATAGRAM)
        except BlockingIOError:
            break
        except ConnectionResetError:  # Windows: an earlier start message found no app listening
            continue
        except OSError as e:
            stop()
            _note(f"Receiving stopped: {e}", "ERROR")
            return None
        if addr[0] != state.phone:
            state.ignored += 1
            continue
        frame = ifacialmocap.parse_frame(data)
        state.unknown.update(frame["unknown"])
        if frame["names"]:
            frames.append(frame["names"])
    now = time.monotonic()
    if frames:
        state.received += len(frames)
        state.last_at = now
        state.recent.extend([now] * len(frames))
        if state.quiet:
            state.quiet = False
            _note(f"Receiving from {state.phone} again")
        elif state.received == len(frames):
            _note(f"Receiving from {state.phone}")
        state.latest = frames[-1]
        for n, v in state.latest.items():
            if n in state.names:
                rig[n] = v
        rig.update_tag()
        rec = state.recording
        if rec is not None:
            for s, f in zip(ifacialmocap.slots(rec["previous"], len(frames), now - rec["t0"]), frames):
                rec["frames"].append((s, f))
                rec["previous"] = s
        _redraw()
    while state.recent and state.recent[0] < now - 1.0:
        state.recent.popleft()
    if now - state.last_at > QUIET_S:
        if not state.quiet:
            state.quiet = True
            if state.received == 0:
                _note(f"No frames from {state.phone} since the start: is iFacialMocap open, on the same network, and is "
                      f"this computer's firewall letting port {state.port} in?", "WARNING")
            else:
                _note(f"No frames from {state.phone} for {QUIET_S:g} s: is iFacialMocap still open, and on the same "
                      f"network?", "WARNING")
            _redraw()
        if now - state.asked_at > ASK_AGAIN_S:
            _ask(state)
    return TICK_S


def start_recording(scene):
    """Keep every frame from now on; the first becomes a key at the scene's current frame."""
    if _state is None:
        return _note("Not receiving: start receiving first", "ERROR")
    _state.recording = {"t0": time.monotonic(), "previous": None, "frames": [], "start_frame": scene.frame_current}
    _note("Recording")
    return None


def stop_recording(scene=None):
    """Write the recorded frames as keys on the ARKit names. Returns {"frames", "names", "keys", "first_frame",
    "last_frame"} or None when nothing was recorded."""
    if _state is None or _state.recording is None:
        return None
    rec, _state.recording = _state.recording, None
    rig = bpy.data.objects.get(_state.rig_name)
    if rig is None or not rec["frames"]:
        _note("Nothing recorded", "WARNING")
        return None
    scene = scene or bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    first = rec["frames"][0][0]
    frames = [rec["start_frame"] + (s - first) * fps / ifacialmocap.RATE for s, _ in rec["frames"]]
    names = sorted({n for _, f in rec["frames"] for n in f if n in _state.names})
    keys = 0
    for n in names:
        values, last = [], None
        for _, f in rec["frames"]:
            last = f.get(n, last)
            values.append(0.0 if last is None else last)
        keys += capture.write_keys(rig, importer.prop_path(n), -1, frames, values)
    if frames[-1] > scene.frame_end:
        scene.frame_end = math.ceil(frames[-1])
    result = {"frames": len(frames), "names": len(names), "keys": keys, "first_frame": frames[0],
              "last_frame": frames[-1]}
    _note(f"Recorded {len(frames)} frames of {len(names)} ARKit names, frames {frames[0]:g} to {frames[-1]:g}")
    return result
