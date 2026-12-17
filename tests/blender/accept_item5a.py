# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Python Blender checks built on plan item 5a's driver still share (plan item 37: the drivers of items 5a
and 5b are `cargo xtask accept blender 5a` and `5b`): a Blender with a window opened behind other windows, running
tests/blender/item5a_scene.py, which installs this repository's extension and DazBlenderBridge's (assembled from the
run's bridge repository) into a throwaway profile, with --factory-startup, a temporary BLENDER_USER_RESOURCES, its own
TEMP/TMP and DBB_MAILBOX inside the run folder; the Tester that reads its scene back with run_blender_python (switched
on by the scene script's test timer, as the user would). Used by tests/blender/accept_item5c.py and accept_item5d.py
and tests/daz/check_item12.py (and the checks built on it) until they are Rust too.

Undo bookkeeping as in accept_item4b.py: run_blender_python pushes an undo step of its own after its code.
"""

import json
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

SCENE = os.path.join(ROOT, "tests", "blender", "item5a_scene.py")
SYSTEM_QUIT = os.path.join(os.environ.get("TEMP", ""), "quit.blend")
BRIDGE = "bl_ext.user_default.dbb_bridge"

# The scene as Blender reads it, short enough for one result (shape keys as a count and a digest of their names).
STATE = r'''
import hashlib
def _digest(names):
    return hashlib.sha1("\n".join(names).encode()).hexdigest()[:12]

def _state():
    s, L = C.scene, C.view_layer
    skip = ("window_managers", "screens", "workspaces")
    out = {"mode": C.mode, "active": L.objects.active.name if L.objects.active else None,
           "selected": sorted(o.name for o in L.objects if o.select_get()), "objects": {},
           "collections": sorted(c.name for c in s.collection.children_recursive),
           "settings": [s.cycles.transparent_max_bounces, s.eevee.use_raytracing],
           "world": [s.world.name if s.world else None, round(s.view_settings.exposure, 4)],
           "data": {p.identifier: len(getattr(D, p.identifier)) for p in D.bl_rna.properties
                    if p.type == "COLLECTION" and p.identifier not in skip}}
    for o in s.objects:
        row = {"type": o.type, "parent": o.parent.name if o.parent else None,
               "collections": sorted(c.name for c in o.users_collection), "modifiers": [m.type for m in o.modifiers]}
        if o.type == "MESH":
            keys = [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
            row.update(vertices=len(o.data.vertices), faces=len(o.data.polygons), shape_keys=len(keys),
                       shape_key_names=_digest(keys), materials=len(o.material_slots))
        if o.type == "ARMATURE":
            row["bones"] = len(o.data.bones)
        out["objects"][o.name] = row
    return out
'''


class Problem(Exception):
    pass


class Tester:
    def __init__(self, run, client, inst, label, package):
        self.run, self.client, self.inst, self.label, self.package = run, client, inst, label, package
        self.manifest = os.path.join(package, "manifest.json")

    def check(self, name, ok, detail: object = ""):
        return self.run.check(f"{self.label}: {name}", ok, detail)

    def group(self, name, fn):
        try:
            fn()
        except Exception as e:  # one broken group does not stop the others
            self.check(f"{name} ran to its end", False, f"{type(e).__name__}: {e}"[:1000])

    def tool(self, name, arguments=None, timeout=180):
        return self.client.tool(name, arguments or {}, timeout)[0]

    def py(self, code):
        r = self.tool("run_blender_python", {"code": code})
        if r.get("isError"):
            raise Problem(f"run_blender_python: {text_of(r)[:800]}")
        return data_of(r)["value"]

    def state(self, undo=0):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE + "\n_state()")

    def after_undo(self, steps):
        """(state, state after `steps` undos), read in one call before its own undo step."""
        return self.py(STATE + "\n_a = _state()\n" + "bpy.ops.ed.undo()\n" * steps + "[_a, _state()]")

    def refused(self, arguments, *words, code="invalid_arguments"):
        r = self.tool("import_daz_package", arguments)
        t = text_of(r)
        return bool(r.get("isError")) and code in t and all(w in t for w in words), t[:400]


    def watch_presence(self, stop, seen):
        last = None
        while not stop.is_set():
            p = self.inst.presence()
            if p and p.get("updated") != last:
                last = p.get("updated")
                seen.append((time.monotonic(), last, p.get("busy")))
            time.sleep(0.05)


class Run(item3.Run):
    def __init__(self, bridge):  # noqa: the parent's would name the folder item3
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item5a-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}
        self.bridge = bridge

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender ignores a profile folder that does not exist
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=temp, TMP=temp, DBB_MAILBOX=os.path.join(folder, "dbb-mailbox"),
                   DBMCP_BRIDGE_REPO=self.bridge)
        cmd = [blender_exe(version), "--factory-startup", "--no-window-focus", "-p", "60", "60", "1100", "700",
               "--python", SCENE, *extra]
        proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                stdout=self.log(os.path.join(folder, "log.txt")), stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return Instance(version, folder, root, proc)

    def finish(self):
        with open(os.path.join(self.dir, "record.json"), "w", encoding="utf-8") as f:
            json.dump(self.record, f, ensure_ascii=False, indent=1, default=str)
        return super().finish()
