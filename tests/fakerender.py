# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A child Blender for render_image's tests (protocol/SPEC.md rule B11) without Blender. Run in its place as
`python <this file> --python-exit-code 9 --python <renderchild.py> -- <file> <record> [<devices>]` (render.py's
command, with python as the program and this file as the copy); it runs renderchild.py on a stand-in for bpy, whose
saved Cycles preferences are CUDA on its first device.

What it imitates of background Blender (measured on 5.2.6 and 5.3.1, 2026-12-17): its own SIGINT handler, which turns
the first SIGINT into a break and ends the process on the second (exit code 2); a render that clears the break when it
starts, runs render_pre, looks at the break only between batches and returns CANCELLED with what it had rendered; and
a Render Result that cannot be saved before its first sample. FAKE_RENDER_S (default 6) is how long a render takes,
FAKE_BATCH_S (0.2) a batch, FAKE_LOAD_S (0) the time to load the file, FAKE_START_S (0) the time the render takes to
start (before it clears the break); FAKE_STUCK=1 never looks at the break; FAKE_CRASH=1 fails before rendering.
FAKE_PHASES, a file, gets a line as the render reaches each phase ("starting", then "rendering" once the break is
cleared and render_pre ran), so a test can time its stop from there: the child's own start takes a varying time.
"""

import os
import runpy
import signal
import sys
import time
import types

state = {"break": False, "sigints": 0, "samples": 0, "finished": False}


def on_sigint(*_args):
    state["sigints"] += 1
    if state["sigints"] > 1:
        os._exit(2)  # Blender: "Blender killed"
    state["break"] = True


class RenderResult:
    def save_render(self, filepath, scene):
        if not state["samples"]:
            raise RuntimeError(f"Error: Image 'Render Result' could not be saved to '{filepath}'\n")
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(f"{'full' if state['finished'] else 'partial'} {state['samples']}")


class CyclesPreferences:
    """Cycles' saved preferences: CUDA on its first device. Like Blender's, a compute device type it does not have is
    a TypeError, and refresh_devices() lists the type's devices and the CPU, each keeping whether it is in use."""

    TYPES = ("NONE", "CUDA", "OPTIX")

    def __init__(self):
        self._type, self.devices = "CUDA", []
        self.refresh_devices()
        self.devices[0].use = True

    @property
    def compute_device_type(self):
        return self._type

    @compute_device_type.setter
    def compute_device_type(self, value):
        if value not in self.TYPES:
            raise TypeError(f'bpy_struct: item.attr = val: enum "{value}" not found in {self.TYPES}')
        self._type = value

    def refresh_devices(self):
        use = {d.id: d.use for d in self.devices}
        ids = ([] if self._type == "NONE" else [f"{self._type}_GPU0", f"{self._type}_GPU1"]) + ["CPU"]
        self.devices = [types.SimpleNamespace(id=i, use=use.get(i, False)) for i in ids]


handlers = types.SimpleNamespace(render_pre=[])
scene = types.SimpleNamespace(name="Scene")
preferences = types.SimpleNamespace(addons={"cycles": types.SimpleNamespace(preferences=CyclesPreferences())})


def phase(name):
    path = os.environ.get("FAKE_PHASES")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(name + "\n")


def render():
    if os.environ.get("FAKE_CRASH") == "1":
        raise RuntimeError("Error: the fake render failed")
    phase("starting")
    time.sleep(float(os.environ.get("FAKE_START_S", "0")))  # the render prepares, then clears the break
    state["break"] = False
    for handler in handlers.render_pre:
        handler(scene)
    phase("rendering")
    end = time.monotonic() + float(os.environ.get("FAKE_RENDER_S", "6"))
    batch = float(os.environ.get("FAKE_BATCH_S", "0.2"))
    while time.monotonic() < end:
        time.sleep(batch)
        if state["break"] and os.environ.get("FAKE_STUCK") != "1":
            return {"CANCELLED"}
        state["samples"] += 1
    state["finished"] = True
    return {"FINISHED"}


def main():
    signal.signal(signal.SIGINT, on_sigint)
    images = {"Render Result": RenderResult()}
    sys.modules["bpy"] = types.SimpleNamespace(
        app=types.SimpleNamespace(handlers=handlers), context=types.SimpleNamespace(scene=scene, preferences=preferences),
        ops=types.SimpleNamespace(render=types.SimpleNamespace(render=render)),
        data=types.SimpleNamespace(images=images))
    time.sleep(float(os.environ.get("FAKE_LOAD_S", "0")))
    argv = sys.argv
    script = argv[argv.index("--python") + 1]
    sys.argv = ["blender", "-b", argv[0], "--python", script, *argv[argv.index("--"):]]
    runpy.run_path(script, run_name="__main__")


if __name__ == "__main__":
    main()
