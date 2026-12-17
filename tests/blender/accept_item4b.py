# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Python Blender drivers built on item 4b's (accept_item5c.py, 5d and tests/daz/check_item12.py) still
share: the Tester that calls a tool and reads the scene back, the Run that starts Blender on
tests/blender/item4b_scene.py, diff() and the system temp folder's quit.blend. Item 4b's own checks are now
`cargo xtask accept blender 4b` (xtask/src/accept/blender4b.rs, plan item 37); this file goes with the last Python
driver that imports it.

Undo bookkeeping: run_blender_python pushes an undo step of its own after its code, so a read is one step, a tool call
one step, and a failed call none. after_undo() reads the state and then undoes inside one call, before its own step.
"""

import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
from accept_item3 import Instance, blender_exe  # noqa: E402
from mcp_client import data_of, text_of  # noqa: E402


SCENE = os.path.join(ROOT, "tests", "blender", "item4b_scene.py")
SYSTEM_QUIT = os.path.join(os.environ.get("TEMP", ""), "quit.blend")


# The scene as Blender reads it, for comparing before and after (planted orphans left out: whether Blender's undo
# keeps blocks with no users is not what these checks are about).
STATE = r'''
def _r(v):
    return [round(x, 4) + 0.0 for x in v]

def _state():
    s, L = C.scene, C.view_layer
    out = {"objects": {}, "materials": {}, "scene_camera": s.camera.name if s.camera else None,
           "active": L.objects.active.name if L.objects.active else None, "mode": C.mode}
    for o in s.objects:
        out["objects"][o.name] = {
            "type": o.type, "data": o.data.name if o.data else None, "world": _r(o.matrix_world.translation),
            "rotation": _r(o.matrix_world.to_euler()), "scale": _r(o.scale),
            "parent": o.parent.name if o.parent else None, "hide": o.hide_get(), "hide_render": o.hide_render,
            "materials": [m.material.name if m.material else None for m in o.material_slots],
            "selected": o.select_get()}
    for m in D.materials:
        if m.name == "Unused Mat":
            continue
        p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.node_tree else None
        out["materials"][m.name] = {
            "users": m.users, "nodes": len(m.node_tree.nodes) if m.node_tree else 0,
            "base_color": _r(p.inputs["Base Color"].default_value) if p else None,
            "roughness": round(p.inputs["Roughness"].default_value, 4) if p else None,
            "emission_strength": round(p.inputs["Emission Strength"].default_value, 4) if p else None,
            "diffuse_color": _r(m.diffuse_color)}
    out["meshes"] = sorted(k for k in D.meshes.keys() if k != "Orphan Mesh")
    for kind in ("cameras", "lights", "collections"):
        out[kind] = sorted(getattr(D, kind).keys())
    out["images"] = sorted(i.name for i in D.images if i.source != "VIEWER")
    out["energy"] = {l.name: round(l.energy, 4) for l in D.lights}
    out["lens"] = {c.name: round(c.lens, 4) for c in D.cameras}
    r, i = s.render, s.render.image_settings
    out["render"] = {"engine": r.engine, "res": [r.resolution_x, r.resolution_y, r.resolution_percentage],
                     "format": [i.file_format, i.color_mode, i.color_depth, i.quality],
                     "compositing": r.use_compositing, "sequencer": r.use_sequencer,
                     "cycles": [round(s.cycles.time_limit, 3), s.cycles.samples], "eevee": s.eevee.taa_render_samples}
    return out
'''


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def diff(a, b, path=""):
    """Where two states differ, as short lines."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}{k}: {'only after' if k not in a else 'only before'}")
            else:
                out += diff(a[k], b[k], f"{path}{k}.")
        return out
    return [] if a == b else [f"{path[:-1]}: {a!r} -> {b!r}"]


def close(a, b, tolerance=1e-3):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


class Problem(Exception):
    pass


class Tester:
    """The checks against one Blender, through one client."""

    def __init__(self, run, client, inst, label):
        self.run, self.client, self.inst, self.label = run, client, inst, label

    def check(self, name, ok, detail: object = ""):
        return self.run.check(f"{self.label}: {name}", ok, detail)

    def group(self, name, fn):
        try:
            fn()
        except Exception as e:  # one broken group does not stop the others
            self.check(f"{name} ran to its end", False, f"{type(e).__name__}: {e}"[:1000])

    def tool(self, name, arguments=None, timeout=120):
        return self.client.tool(name, arguments or {}, timeout)[0]

    def data(self, name, arguments=None, timeout=120):
        r = self.tool(name, arguments, timeout)
        if r.get("isError"):
            raise Problem(f"{name} {arguments}: {text_of(r)[:600]}")
        return data_of(r)

    def py(self, code):
        r = self.tool("run_blender_python", {"code": code})
        if r.get("isError"):
            raise Problem(f"run_blender_python: {text_of(r)[:800]}")
        return data_of(r)["value"]

    def state(self, undo=0):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE + "\n_state()")

    def after_undo(self, steps, setup="", expression="None"):
        """(state, value of `expression`, state after `steps` undos), read in one call before its own undo step."""
        return self.py(STATE + setup + "\n_a = _state()\n_x = " + expression + "\n" + "bpy.ops.ed.undo()\n" * steps
                       + "[_a, _x, _state()]")

    def refused(self, name, arguments, *words, code="invalid_arguments"):
        r = self.tool(name, arguments)
        t = text_of(r)
        return bool(r.get("isError")) and code in t and all(w in t for w in words), t[:300]


class Run(item3.Run):
    def __init__(self):  # noqa: the parent's would name the folder item3
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item4b-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender ignores a profile folder that does not exist
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=temp, TMP=temp)
        if background:
            cmd = [blender_exe(version), "-b", "--factory-startup", "--python", SCENE, *extra]
        else:
            cmd = [blender_exe(version), "--factory-startup", "--no-window-focus", "-p", "60", "60", "1100", "700",
                   "--python", SCENE, *extra]
        proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                stdout=self.log(os.path.join(folder, "log.txt")), stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return Instance(version, folder, root, proc)


def stat_or_none(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None
