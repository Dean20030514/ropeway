# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The child Blender of render_image (protocol/SPEC.md rule B11), never imported by the extension:
`blender -b <copy.blend> --python renderchild.py -- <file> <record>`.

It renders the copy's scene as saved (render.py set the settings first), saves Render Result at <file> and writes
<record>, a JSON object. A line "stop" on stdin stops the render: one SIGINT, which background Blender's own handler
turns into a break, so the render returns CANCELLED at Cycles' next check and what it had rendered is saved (measured
on 5.2.6 and 5.3.1, 2026-12-17: up to about 30 s later, the end of Cycles' current batch). A second SIGINT would end
the process, so it is raised once. The render clears a break raised before it starts, so a stop that comes first is
raised from render_pre; one before the render skips it. End of stdin (the parent is gone) ends the process.
"""

import json
import os
import signal
import sys
import threading
import time

import bpy

ORPHANED = 4  # exit code when the parent Blender went away


class Stopper:
    def __init__(self):
        self.lock = threading.Lock()
        self.wanted = False
        self.rendering = False
        self.raised = False

    def _raise(self):
        if not self.raised:
            self.raised = True
            signal.raise_signal(signal.SIGINT)

    def ask(self):
        with self.lock:
            self.wanted = True
            if self.rendering:
                self._raise()

    def started(self, *_args):
        """render_pre: the render has cleared any earlier break."""
        with self.lock:
            self.rendering = True
            if self.wanted:
                self._raise()

    def ended(self):
        with self.lock:
            self.rendering = False


def listen(stopper, stdin):
    for line in stdin:
        if line.strip() == "stop":
            stopper.ask()
    os._exit(ORPHANED)


def write_record(path, record):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(record, f)
    os.replace(path + ".tmp", path)


def main(argv):
    file, record_path = argv[argv.index("--") + 1:][:2]
    stopper = Stopper()
    threading.Thread(target=listen, args=(stopper, sys.stdin), daemon=True).start()
    bpy.app.handlers.render_pre.append(stopper.started)
    record = {"result": [], "seconds": 0, "saved": False}
    t0 = time.monotonic()
    if not stopper.wanted:
        record["result"] = sorted(bpy.ops.render.render())
    stopper.ended()
    record["seconds"] = round(time.monotonic() - t0, 2)
    record["stopped"] = stopper.wanted
    rendered = bpy.data.images.get("Render Result")
    if record["result"] and rendered is not None:
        try:
            rendered.save_render(filepath=file, scene=bpy.context.scene)
            record["saved"] = os.path.isfile(file)
        except RuntimeError as e:  # a render stopped before its first sample has no pixels to save
            record["error"] = str(e).strip()
    write_record(record_path, record)


if __name__ == "__main__":
    main(sys.argv)
