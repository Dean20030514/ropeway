# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the Python checks built on plan item 5b's Blender driver still share (plan item 37: the driver is
`cargo xtask accept blender 5b`): Genesis 9's names after import_daz_package, the shape key and pose code, the scene
state an export must leave as it was, the comparison with DazBlenderBridge's own planner, and the Tester that sends
with export_to_daz into a temporary Daz content directory (<blender>/content, never mapped anywhere). Used by
tests/blender/accept_item5d.py and tests/daz/check_item12.py until they are Rust too.
"""

import json
import os
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item5a as item5a  # noqa: E402
from mcp_client import data_of, text_of  # noqa: E402

BRIDGE = item5a.BRIDGE
MESH, ARMATURE = "Genesis 9 Mesh", "Genesis 9"  # as import_daz_package names Genesis 9 (item 5a's record)
KEY, KEY_VALUE, TOP = "McBelly", 0.7, "McTop"

CONSTANTS = (f"_MESH, _ARM, _KEY, _KEY_VALUE, _TOP, _BRIDGE = {MESH!r}, {ARMATURE!r}, {KEY!r}, {KEY_VALUE!r}, "
             f"{TOP!r}, {BRIDGE!r}\n")

# What an export must leave as it was, on top of accept_item5a.py's state: modifiers and their levels, shape key
# values, the pose and where each object is.
STATE = item5a.STATE + r'''
def _state5b():
    out = _state()
    for o in C.scene.objects:
        row = out["objects"][o.name]
        row["mods"] = [[m.name, m.type, m.show_viewport] + [getattr(m, a, None) for a in
                       ("levels", "sculpt_levels", "render_levels", "total_levels")] for m in o.modifiers]
        row["matrix"] = [round(x, 6) for r in o.matrix_world for x in r]
        # exact values; + 0.0 turns -0.0 into 0.0 (DazBlenderBridge's bake leaves -0.0 where 0.0 was: equal values)
        if o.type == "MESH" and o.data.shape_keys:
            row["key_values"] = _digest([f"{k.name}={k.value + 0.0!r}" for k in o.data.shape_keys.key_blocks])
        if o.type == "ARMATURE":  # every bone's own channels
            chans = [(p.name, [v + 0.0 for v in (*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale)])
                     for p in o.pose.bones]
            row["pose"] = _digest([f"{n}={v!r}" for n, v in chans])
            row["pose_position"] = o.data.pose_position
    return out

# The values behind those digests stay in Blender (a result is cut at 40,000 characters): _keep() before a call,
# _changes() after it lists what differs.
def _values():
    out = {}
    for o in C.scene.objects:
        if o.type == "MESH" and o.data.shape_keys:
            out.update({f"{o.name}/{k.name}": k.value for k in o.data.shape_keys.key_blocks})
        if o.type == "ARMATURE":
            out.update({f"{o.name}:{p.name}": [*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale]
                        for p in o.pose.bones})
    return out

def _keep():
    bpy.app.driver_namespace["dbmcp_test_values"] = _values()

def _changes():
    a, b = bpy.app.driver_namespace.get("dbmcp_test_values", {}), _values()
    return [[k, a.get(k), b.get(k)] for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)][:15]
'''

# A shape key that pushes the front of the belly out (up to 0.4 cm), and a pose of three bones
SHAPE_AND_POSE = r'''
import math
_fig = D.objects[_MESH]
_kb = _fig.shape_key_add(name=_KEY, from_mix=False)
_co = [0.0] * (3 * len(_kb.data))
_kb.data.foreach_get("co", _co)
_band = [i for i in range(len(_kb.data)) if 0.98 < _co[3 * i + 2] < 1.12 and abs(_co[3 * i]) < 0.08]
_front = min(_co[3 * i + 1] for i in _band)
_moved = 0
for _i in _band:
    if _co[3 * _i + 1] < _front + 0.03:  # Blender's -Y is the figure's front
        _co[3 * _i + 1] -= 0.004 * (1.0 - abs(_co[3 * _i]) / 0.08)
        _moved += 1
_kb.data.foreach_set("co", _co)
_kb.value = _KEY_VALUE
_arm = D.objects[_ARM]
_posed = {}
for _name, _axis, _deg in (("head", 0, 12.0), ("spine2", 2, -8.0), ("l_upperarm", 1, 15.0)):
    _pb = _arm.pose.bones[_name]
    if _pb.rotation_mode in ("QUATERNION", "AXIS_ANGLE"):
        raise RuntimeError(f"{_name}: rotation mode {_pb.rotation_mode}")
    _e = _pb.rotation_euler.copy()
    _e[_axis] += math.radians(_deg)
    _pb.rotation_euler = _e
    _posed[_name] = _pb.rotation_mode
C.view_layer.update()
{"moved": _moved, "posed": _posed}
'''

# What DazBlenderBridge's planner builds for the same call, against what the tool wrote: files are paired by their path
# with the package folders and time stamps taken out; DSON compared as JSON, maps byte for byte.
COMPARE = r'''
import json, os, re, sys
from urllib.parse import quote
_dson = sys.modules[_BRIDGE + ".dbb_format.dson"]
def _norm(value, folders):
    text = value if isinstance(value, str) else json.dumps(value, sort_keys=True)
    for f in folders:
        g = f.replace("\\", "/")
        text = text.replace(g, "<pkg>").replace(quote(g.lstrip("/")), "<pkg>")  # dson.file_url quotes the path
    text = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z", "<time>", text)  # asset_info.modified
    return re.sub(r"\d{8}-\d{6}", "<stamp>", text)
def _channels():
    a = D.objects[_ARM]
    return {p.name: [*p.location, *p.rotation_quaternion, *p.rotation_euler, *p.scale] for p in a.pose.bones}
def _drift(before, after):
    """How far DazBlenderBridge's own call moved the pose channels (it puts the pose back through matrices)."""
    worst = max((abs(x - y), n) for n in before for x, y in zip(before[n], after[n]))
    return {"max": worst[0], "bone": worst[1] if worst[0] else None,
            "bones": sum(before[n] != after[n] for n in before)}
def _compare(files, manifest, ours, theirs):
    folders = [ours, theirs]
    with open(os.path.join(ours, "manifest.json"), encoding="utf-8") as f:
        mine = json.load(f)
    where = {_norm(a["path"], folders): a["path"] for a in mine["assets"]}
    wrong = []
    for path, data in files:
        got = where.get(_norm(path.replace("\\", "/"), folders))
        if got is None or not os.path.isfile(got):
            wrong.append(["missing", path])
        elif isinstance(data, bytes):
            with open(got, "rb") as f:
                if f.read() != data:
                    wrong.append(["bytes differ", got])
        elif _norm(_dson.read_dson(got), folders) != _norm(data, folders):
            wrong.append(["data differs", got])
    return {"files": len(files), "wrong": wrong[:5],
            "assets_same": _norm(manifest["assets"], folders) == _norm(mine["assets"], folders),
            "direction": mine.get("direction")}
'''


def snapshot(*folders):
    """Every file under the folders with its size and modification time: what a refused call must not touch."""
    out = {}
    for folder in folders:
        for dirpath, _, names in os.walk(folder):
            for n in names:
                p = os.path.join(dirpath, n)
                st = os.stat(p)
                out[p] = (st.st_size, st.st_mtime_ns)
    return out


class Tester(item5a.Tester):
    def __init__(self, run, client, inst, label, package):
        super().__init__(run, client, inst, label, package)
        self.content = os.path.join(inst.folder, "content")  # this Blender's temporary Daz content directory
        self.out = os.path.join(inst.folder, "out")  # explicit package folders
        os.makedirs(self.content)
        os.makedirs(self.out)
        self.packages = {}

    def py(self, code):
        return super().py(CONSTANTS + code)

    def state(self, undo=0, keep=False):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE + ("\n_keep()" if keep else "") + "\n_state5b()")

    def changes(self):
        """Shape key values and pose channels that differ from the last state(keep=True)."""
        return self.py(STATE + "\n_changes()")

    def written(self):
        return snapshot(self.content, self.out, os.path.join(self.package, "to-daz"))

    def refused(self, arguments, *words, code="invalid_arguments"):
        r = self.tool("export_to_daz", arguments)
        t = text_of(r)
        return bool(r.get("isError")) and code in t and all(w in t for w in words), t[:400]

    def export(self, arguments, timeout=240):
        """(result data, seconds, presence updates seen while it ran)."""
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        t = time.monotonic()
        r = self.tool("export_to_daz", arguments, timeout)
        seconds = round(time.monotonic() - t, 2)
        stop.set()
        watcher.join()
        if r.get("isError"):
            raise item5a.Problem(f"export_to_daz {arguments}: {text_of(r)[:800]}")
        return data_of(r), seconds, seen

    def compare(self, planner, ours):
        """DazBlenderBridge's planner called directly with the same arguments, into a folder never written."""
        theirs = os.path.join(self.out, "direct-" + os.path.basename(ours))
        return self.py(COMPARE + "_before = _channels()\n" + planner.replace("@THEIRS@", repr(theirs)) +
                       f"\ndict(_compare(_files, _manifest, {ours!r}, {theirs!r}), "
                       "pose_drift=_drift(_before, _channels()))")


class Run(item5a.Run):
    """A run that leaves a handoff.json for the Daz side (tests/blender/accept_item5d.py's)."""

    def finish(self):
        if self.handoff:
            with open(os.path.join(self.dir, "handoff.json"), "w", encoding="utf-8") as f:
                json.dump(self.handoff, f, ensure_ascii=False, indent=1)
        return super().finish()
