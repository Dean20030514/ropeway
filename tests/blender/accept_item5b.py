# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5b acceptance, Blender side (protocol/SPEC.md rule B14, with S9).

usage: python -I tests/blender/accept_item5b.py [--package <folder>] [--versions 5.2,5.3] [--bridge <repo>]

Each version in turn, never two at once, with a window opened behind other windows, running
tests/blender/item5a_scene.py (it installs this repository's extension and DazBlenderBridge's, assembled from --bridge,
default ..\\DazBlenderBridge, into a throwaway profile). The package that export_to_blender wrote in the newest Daz run of
tests/daz/accept_item5a.py (<run>/pkg-mcp), or --package, is copied into this run's folder first, so the default to-daz
folders land there. Through the server, on Genesis 9 imported with import_daz_package, each Blender sends three packages
into its own temporary Daz content directory (<blender>/content, never mapped anywhere):
  clothing: a tube made around the torso at rest, sent with `figure` (Daz fits it with the Transfer Utility); with
      plan item 31's options it is sent twice more, not saved (smoothing off; its own face group, a content type and
      4 smoothing iterations), and options out of range are refused;
  figure: a shape key (value 0.7) and a pose, sent as a morph and a pose preset; sent again, the files that exist are
      refused and nothing is written, and with replace they are overwritten;
  bake: a bump sculpted on a Multires level, sent as a displacement map.
Each is compared with what DazBlenderBridge's own plan_export or plan_clothing builds for the same call: the same files
with the same data, apart from the package folder and time stamps. Refusals (paths, folders, options, objects, shape
keys, what DazBlenderBridge refuses, Edit Mode, a disabled DazBlenderBridge) write nothing; no export changes the scene
(objects, modifiers and their levels, shape key values, the pose, data-block counts) or adds an undo step. What happened
is read back with run_blender_python (switched on by the scene script's test timer, as the user would). Heavy: one
Blender at a time, never in a subagent; same isolation as accept_item5a.py. Writes
work/blender-runs/item5b-<time>/check.json, record.json and handoff.json (the packages of the last version, for
tests/daz/accept_item5b.py). Exit code 0 = every check passed.
"""

import glob
import json
import os
import shutil
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
import accept_item5a as item5a  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from accept_item4b import diff, stat_or_none  # noqa: E402
import tooldefs  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

BRIDGE = item5a.BRIDGE
SYSTEM_QUIT = item5a.SYSTEM_QUIT
MESH, ARMATURE = "Genesis 9 Mesh", "Genesis 9"  # as import_daz_package names Genesis 9 (accept_item5a.py's record)
KEY, KEY_VALUE, POSE_NAME, TOP = "McBelly", 0.7, "McPose", "McTop"
MAP_SIZE = 512
# plan item 31: the clothing options (DazBlenderBridge 0.4.0) and what each package's clothing asset must then hold
OPTION_FIELDS = ("smoothing", "face_groups", "content_type")
SMOOTHING = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
DEFAULTS = {"smoothing": SMOOTHING, "face_groups": "figure", "content_type": "Follower/Wardrobe"}
SHIRT = "Follower/Wardrobe/Shirt"
OPTION_CASES = {"clothing_plain": {"smoothing": False},
                "clothing_groups": {"face_groups": "blender", "content_type": SHIRT, "smoothing": {"iterations": 4}}}
OPTION_EXPECT = {"clothing_plain": dict(DEFAULTS, smoothing=None),
                 "clothing_groups": {"smoothing": dict(SMOOTHING, iterations=4), "face_groups": "blender",
                                     "content_type": SHIRT}}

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

# A tube around the torso at rest, 0.8 cm off the body (after DazBlenderBridge's tests/blender/make_clothing_g9.py)
MAKE_TOP = r'''
import math, re
_fig = D.objects[_MESH]
_torso = re.compile(r"^(hip|pelvis|abdomen\w*|spine\w*|chest\w*|[lr]_pectoral\w*|[lr]_shoulder\w*)$")
_names = {g.index: g.name for g in _fig.vertex_groups}
_pts = [v.co.copy() for v in _fig.data.vertices
        if v.groups and _torso.match(_names[max(v.groups, key=lambda g: g.weight).group])]
_S, _R, _top, _bottom = 24, 9, 1.20, 1.04
_step = (_top - _bottom) / (_R - 1)
_near = [p for p in _pts if _bottom - _step <= p.z <= _top + _step]
_cx = (min(p.x for p in _near) + max(p.x for p in _near)) / 2
_cy = (min(p.y for p in _near) + max(p.y for p in _near)) / 2
_verts = []
for _k in range(_R):
    _z = _top - _step * _k
    _r = [0.0] * _S
    for p in _near:
        if abs(p.z - _z) <= _step:
            _s = int((math.atan2(p.y - _cy, p.x - _cx) + math.pi) / (2 * math.pi) * _S) % _S
            _r[_s] = max(_r[_s], math.hypot(p.x - _cx, p.y - _cy))
    _w = max(_r)
    _r = [x or _w for x in _r]
    _r = [max(_r[s - 1], _r[s], _r[(s + 1) % _S]) + 0.008 for s in range(_S)]
    for _s in range(_S):
        _a = -math.pi + (_s + 0.5) * 2 * math.pi / _S
        _verts.append((_cx + _r[_s] * math.cos(_a), _cy + _r[_s] * math.sin(_a), _z))
_faces = [(k * _S + (s + 1) % _S, k * _S + s, (k + 1) * _S + s, (k + 1) * _S + (s + 1) % _S)
          for k in range(_R - 1) for s in range(_S)]  # outward
_me = D.meshes.new(_TOP)
_me.from_pydata(_verts, [], _faces)
_uv = _me.uv_layers.new(name="Tube")
for _poly in _me.polygons:
    _s0 = _poly.index % _S
    for _li in _poly.loop_indices:
        _v = _me.loops[_li].vertex_index
        _s, _k = _v % _S, _v // _S
        if _s0 == _S - 1 and _s == 0:
            _s = _S
        _uv.uv[_li].vector = (_s / _S, 1.0 - _k / (_R - 1))
_mat = D.materials.new("McTopFabric")
_me.materials.append(_mat)
_me.update()
_obj = D.objects.new(_TOP, _me)
C.scene.collection.objects.link(_obj)
_obj.matrix_world = _fig.matrix_world.copy()
C.view_layer.update()
{"vertices": len(_me.vertices), "faces": len(_me.polygons), "body_points": len(_near)}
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

# A bump of 0.3 cm on the upper back on a new Multires level, sculpted at rest with the new shape key off
SCULPT = r'''
_fig = D.objects[_MESH]
_arm = _fig.parent
_kb = _fig.data.shape_keys.key_blocks[_KEY]
_kv, _kb.value = _kb.value, 0.0
_pp, _arm.data.pose_position = _arm.data.pose_position, "REST"
_shown = None
try:
    with C.temp_override(object=_fig, active_object=_fig, selected_objects=[_fig], selected_editable_objects=[_fig]):
        bpy.ops.object.modifier_add(type="MULTIRES")
        _mod = next(m for m in _fig.modifiers if m.type == "MULTIRES")
        bpy.ops.object.multires_subdivide(modifier=_mod.name, mode="CATMULL_CLARK")
    _shown = [m.show_viewport for m in _fig.modifiers]
    for _m in _fig.modifiers:
        _m.show_viewport = _m.type in ("ARMATURE", "MULTIRES")
    _mod.levels = _mod.total_levels
    _dg = C.evaluated_depsgraph_get()
    _dg.update()
    _ev = _fig.evaluated_get(_dg)
    _me = _ev.to_mesh()
    _co = [v.co.copy() for v in _me.vertices]
    _no = [v.normal.copy() for v in _me.vertices]
    _ev.to_mesh_clear()
    _band = [i for i, c in enumerate(_co) if 1.25 < c.z < 1.35 and abs(c.x) < 0.04]
    _centre = _co[max(_band, key=lambda i: _co[i].y)]  # Blender's +Y is the figure's back
    _target, _bumped = [], 0
    for _c, _n in zip(_co, _no):
        _d = (_c - _centre).length
        _h = 0.003 * (1.0 - _d / 0.06) ** 2 if _d < 0.06 else 0.0
        _bumped += _h > 0.0
        _target.append(_c + _n * _h)
    _tm = D.meshes.new("McSculptTarget")
    _tm.vertices.add(len(_target))
    _tm.vertices.foreach_set("co", [x for p in _target for x in p])
    _src = D.objects.new("McSculptTarget", _tm)
    C.scene.collection.objects.link(_src)
    try:
        with C.temp_override(object=_fig, active_object=_fig, selected_objects=[_fig, _src],
                             selected_editable_objects=[_fig, _src]):
            bpy.ops.object.multires_reshape(modifier=_mod.name)
    finally:
        D.objects.remove(_src)
        D.meshes.remove(_tm)
finally:
    if _shown is not None:
        for _m, _s in zip(_fig.modifiers, _shown):
            _m.show_viewport = _s
    _arm.data.pose_position = _pp
    _kb.value = _kv
C.view_layer.update()
{"bumped": _bumped, "levels": _mod.total_levels, "vertices": len(_co),
 "stack": [m.type for m in _fig.modifiers]}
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


def read_manifest(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def newest_package():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-Item5a", "pkg-mcp", "manifest.json")))
    return os.path.dirname(found[-1]) if found else None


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

    # ------------------------------------------------------------ the figure and the clothing mesh

    def prepare(self):
        r = self.tool("import_daz_package", {"manifest": self.package}, timeout=240)
        if r.get("isError"):
            raise item5a.Problem(f"import_daz_package: {text_of(r)[:800]}")
        names = {row["name"]: row["type"] for row in data_of(r)["objects"]}
        top = self.py(MAKE_TOP)
        self.run.record[self.label + " prepare"] = {"top": top}
        self.check("Genesis 9 imported (import_daz_package) and a tube made around its torso",
                   names.get(MESH) == "MESH" and names.get(ARMATURE) == "ARMATURE" and top["faces"] == 8 * 24,
                   {"objects": len(names), "top": top})

    # ------------------------------------------------------------ the three exports

    def clothing(self):
        s0, w0 = self.state(), self.written()
        d, seconds, _ = self.export({"object": TOP, "figure": ARMATURE, "content_dir": self.content})
        s1 = self.state()
        self.run.record[self.label + " clothing"] = {"result": d, "seconds": seconds}
        asset = d["assets"][0] if d["assets"] else {}
        default = os.path.join(self.package, "to-daz").replace("\\", "/") + "/" + TOP + "-"
        self.check("export_to_daz with figure sends the mesh as clothing: one clothing asset, saved under People/ in "
                   "the content directory, the package in to-daz/<name>-<time> next to the figure's import (rule B14)",
                   d["kind"] == "clothing" and d["object"] == TOP and d["figure"] == ARMATURE
                   and [a["type"] for a in d["assets"]] == ["clothing"] and d["files_written"] == 1
                   and str(asset.get("saved_path", "")).startswith("People/")
                   and str(asset.get("saved_path", "")).endswith(f"/{TOP}.duf")
                   and d["folder"].startswith(default) and os.path.isfile(d["manifest"]),
                   {k: d.get(k) for k in ("kind", "folder", "assets", "files_written", "warnings")})
        new = sorted(set(self.written()) - set(w0))
        self.check("it wrote only the package (the clothing is saved by Daz Studio when loaded) (rule B14)",
                   all(p.startswith(os.path.normpath(d["folder"])) for p in new) and len(new) >= 2, new[:10])
        cmp = self.compare("_files, _manifest, _w = sys.modules[_BRIDGE + '.clothing'].plan_clothing(C, D.objects[_TOP], "
                           "D.objects[_ARM], " + repr(self.content) + ", @THEIRS@, projection='figure', "
                           "save_asset=True)", os.path.normpath(d["folder"]))
        self.check("the package holds what DazBlenderBridge's plan_clothing builds for the same call (rule B14)",
                   cmp["files"] == 1 and not cmp["wrong"] and cmp["assets_same"]
                   and cmp["direction"] == "blender_to_daz", cmp)
        self.check("the scene is as it was (rule B14)", s1 == s0, diff(s0, s1)[:8])
        self.packages["clothing"] = d["manifest"]
        asset = read_manifest(d["manifest"])["assets"][0]
        self.check("without the clothing options the package has DazBlenderBridge's own defaults (rule B14)",
                   {k: asset.get(k) for k in OPTION_FIELDS} == DEFAULTS, {k: asset.get(k) for k in OPTION_FIELDS})

    def clothing_options(self):
        """Plan item 31: smoothing off; and the item's own face group kept, a content type, one smoothing field
        changed. Each package as DazBlenderBridge's plan_clothing builds it with the same options; the clothing is not
        saved, so Daz Studio can load both after the first."""
        s0 = self.state()
        for name, options in OPTION_CASES.items():
            folder = os.path.join(self.out, name)
            d, seconds, _ = self.export(dict({"object": TOP, "figure": ARMATURE, "content_dir": self.content,
                                              "folder": folder, "save_clothing": False}, **options))
            self.run.record[f"{self.label} {name}"] = {"result": d, "seconds": seconds}
            expected = OPTION_EXPECT[name]
            asset = read_manifest(d["manifest"])["assets"][0]
            row = d["assets"][0] if d["assets"] else {}
            self.check(f"export_to_daz with {json.dumps(options)} writes them into the clothing asset and its result "
                       "row (rule B14)",
                       {k: asset.get(k) for k in OPTION_FIELDS} == expected
                       and {k: row.get(k) for k in OPTION_FIELDS} == expected and "saved_path" not in row,
                       {"asset": {k: asset.get(k) for k in OPTION_FIELDS}, "row": row})
            cmp = self.compare("_files, _manifest, _w = sys.modules[_BRIDGE + '.clothing'].plan_clothing(C, "
                               "D.objects[_TOP], D.objects[_ARM], " + repr(self.content) + ", @THEIRS@, "
                               "projection='figure', save_asset=False, " +
                               ", ".join(f"{k}={v!r}" for k, v in expected.items()) + ")", os.path.normpath(folder))
            self.check(f"{name}: the package holds what DazBlenderBridge's plan_clothing builds with the same "
                       "options (rule B14)", cmp["files"] == 1 and not cmp["wrong"] and cmp["assets_same"], cmp)
            self.packages[name] = d["manifest"]
        base = {"object": TOP, "figure": ARMATURE, "content_dir": self.content}
        out = lambda name: os.path.join(self.out, name)  # noqa: E731
        cases = [(dict(base, folder=out("no-collisions"), smoothing={"collision_iterations": 0}),
                  ["DazBlenderBridge refused", "collision_iterations"]),
                 (dict(base, folder=out("bad-type"), content_type="Follower/Wardrobe/Bad_Type"),
                  ["DazBlenderBridge refused", "content_type"]),
                 (dict(base, content_type="Prop"), ["must match"]),
                 (dict(base, smoothing={"iterations": 0}), ["must be at least 1"]),
                 ({"object": MESH, "content_dir": self.content, "pose": True, "smoothing": False},
                  ["apply only to clothing"])]
        w0 = self.written()
        # the schema's limits are the server's own refusal (rule S10), before Blender is asked
        results = [self.refused(a, *w, code="参数不对" if "must" in w[0] else "invalid_arguments") for a, w in cases]
        s1 = self.state()
        self.check("clothing options out of range, or on a figure's changes, are refused and write nothing (rules "
                   "B14, S10)", all(ok for ok, _ in results) and self.written() == w0 and s1 == s0,
                   [[t for ok, t in results if not ok][:4], diff(s0, s1)[:6]])

    def figure(self):
        made = self.py(SHAPE_AND_POSE)
        self.run.record[self.label + " shape and pose"] = made
        s_before = self.state()
        self.tool("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]})
        s0, w0 = self.state(), self.written()
        args = {"object": MESH, "content_dir": self.content, "shape_keys": [KEY], "pose": True,
                "pose_name": POSE_NAME}
        d, seconds, _ = self.export(args)
        s1 = self.state()
        self.run.record[self.label + " figure"] = {"result": d, "seconds": seconds}
        kinds = {a["type"]: a for a in d["assets"]}
        morph, pose = kinds.get("morph", {}), kinds.get("pose", {})
        self.check("export_to_daz sends the shape key as a morph with its value and the pose as a pose preset, both "
                   "into the content directory (rule B14)",
                   d["kind"] == "figure" and sorted(kinds) == ["morph", "pose"] and len(d["assets"]) == 2
                   and morph.get("name") == KEY and abs(morph.get("value", 0) - KEY_VALUE) < 1e-6
                   and str(morph.get("file", "")).startswith("data/")
                   and str(morph.get("file", "")).endswith(f"/Morphs/DazBlenderBridge/{KEY}.dsf")
                   and str(pose.get("file", "")).startswith("People/")
                   and str(pose.get("file", "")).endswith(f"/Poses/DazBlenderBridge/{POSE_NAME}.duf")
                   and d["files_written"] == 2 and d["replaced"] == [] and made["moved"] > 50,
                   {k: d.get(k) for k in ("assets", "files_written", "replaced", "sliders", "warnings")})
        self.check("the scene is as it was: the shape key's value, the pose, the modifiers (rule B14)", s1 == s0,
                   diff(s0, s1)[:8])
        # run_blender_python pushes a step after its code: set_properties, s0 and s1 are the three after s_before
        back = self.state(undo=3)
        self.check("and it adds no undo step: three undos reach the state before the last change (rule B14)",
                   back == s_before, diff(s_before, back)[:8])
        cmp = self.compare("_files, _manifest = sys.modules[_BRIDGE + '.exporter'].plan_export(C, D.objects[_MESH], " +
                           repr(self.content) + ", @THEIRS@, shape_keys=(_KEY,), export_pose=True, "
                           "pose_name='" + POSE_NAME + "', bake_detail=False, map_size=2048, report={})",
                           os.path.normpath(d["folder"]))
        self.check("the files hold what DazBlenderBridge's plan_export builds for the same call (rule B14)",
                   cmp["files"] == 2 and not cmp["wrong"] and cmp["assets_same"], cmp)
        self.packages["figure"] = d["manifest"]

        # the same files again: refused, listed, nothing written; with replace, overwritten
        w1 = self.written()
        again = self.refused(dict(args, folder=os.path.join(self.out, "again")), "2 of the files to write already exist",
                             f"{KEY}.dsf", "replace: true")
        self.check("files that exist in the content directory are refused, listed, and nothing is written (rule B14)",
                   again[0] and self.written() == w1 and not os.path.exists(os.path.join(self.out, "again")), again[1])
        d2, _, _ = self.export(dict(args, replace=True, folder=os.path.join(self.out, "replace")))
        self.check("with replace: true they are overwritten and listed as replaced (rule B14)",
                   d2["replaced_total"] == 2 and d2["files_written"] == 2
                   and not any(w.endswith(" is replaced") for w in d2["warnings"])
                   and set(self.written()) - set(w1) and self.written() != w1,
                   {k: d2.get(k) for k in ("replaced", "replaced_total", "warnings")})
        self.run.record[self.label + " figure"]["new_files"] = sorted(set(w1) - set(w0))[:20]

    def bake(self):
        sculpt = self.py(SCULPT)
        self.run.record[self.label + " sculpt"] = sculpt
        no = self.refused({"object": MESH, "content_dir": self.content, "shape_keys": [KEY],
                           "folder": os.path.join(self.out, "no-bake")}, "DazBlenderBridge refused", "Multiresolution")
        s0, w0 = self.state(keep=True), self.written()
        d, seconds, seen = self.export({"object": MESH, "content_dir": self.content, "bake_detail": True,
                                        "map_size": MAP_SIZE})
        s1 = self.state()
        moved = self.changes() if s1 != s0 else []
        self.run.record[self.label + " bake"] = {"result": d, "seconds": seconds, "presence": seen[:50]}
        bake = d.get("bake") or {}
        maps = [a for a in d["assets"] if a["type"] == "displacement"]
        self.check("shape keys with sculpting on a Multires level are refused unless the detail is baked: "
                   "DazBlenderBridge's own refusal, as invalid_arguments (rule B14)", no[0], no[1])
        self.check("bake_detail sends the sculpted bump as displacement maps of map_size pixels (rule B14)",
                   sculpt["bumped"] > 20 and sculpt["levels"] == 1 and maps and len(maps) == len(d["assets"])
                   and bake.get("maps") == len(maps) and bake.get("size") == MAP_SIZE and bake.get("level") == 1
                   and 0.2 < bake.get("max_cm", 0) < 0.4
                   and all(str(a["file"]).startswith("Runtime/Textures/DazBlenderBridge/") for a in maps),
                   {"sculpt": sculpt, "bake": bake, "maps": maps, "warnings": d["warnings"]})
        cmp = self.compare("_files, _manifest = sys.modules[_BRIDGE + '.exporter'].plan_export(C, D.objects[_MESH], " +
                           repr(self.content) + ", @THEIRS@, shape_keys=(), export_pose=False, bake_detail=True, "
                           f"map_size={MAP_SIZE}, report={{}})", os.path.normpath(d["folder"]))
        self.check("the maps are byte for byte what DazBlenderBridge's plan_export bakes for the same call (rule B14)",
                   cmp["files"] == len(maps) and not cmp["wrong"] and cmp["assets_same"], cmp)
        self.check("the scene is as it was: Multires levels, shown modifiers, shape key values and the pose the bake "
                   "changes for a moment, exactly (rule B14)", s1 == s0, [diff(s0, s1)[:8], moved])
        busy = [b for _, _, b in seen]
        self.check("an export that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; "
                   "not due for a shorter one)", True in busy or seconds < 5.5,
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})
        self.packages["bake"] = d["manifest"]
        self.written_by_bake = sorted(set(self.written()) - set(w0))

    # ------------------------------------------------------------ refusals

    def refusals(self):
        out = lambda name: os.path.join(self.out, name)  # noqa: E731
        base = {"object": MESH, "content_dir": self.content, "pose": True}
        cases = [(dict(base, content_dir="content"), ["absolute path"]),
                 (dict(base, content_dir=self.content + "/../content"), ["'..'"]),
                 (dict(base, content_dir=self.content + "/missing"), ["does not exist"]),
                 (dict(base, folder=os.path.join(self.content, "pkg")), ["inside the content directory"]),
                 (dict(base, folder=self.inst.folder), ["is not empty"]),
                 (dict(base, folder=os.path.join(self.inst.folder, "log.txt")), ["is a file"]),
                 (dict(base, folder="out/pkg"), ["absolute path"]),
                 (dict(base, folder=out("missing") + "/pkg"), ["does not exist"]),
                 ({"object": "Cube", "content_dir": self.content, "shape_keys": ["Key 1"], "folder": out("cube")},
                  ["DazBlenderBridge refused", "not imported from Daz"]),
                 ({"object": MESH, "content_dir": self.content, "shape_keys": ["No Such Key"], "folder": out("key")},
                  ["DazBlenderBridge refused", "no shape key"]),
                 ({"object": MESH, "content_dir": self.content}, ["nothing to send"]),
                 (dict(base, figure=ARMATURE), ["do not apply to clothing"]),
                 ({"object": TOP, "content_dir": self.content, "projection": "dress_loose"},
                  ["apply only to clothing"]),
                 ({"object": TOP, "figure": ARMATURE, "content_dir": self.content, "folder": out("posed")},
                  ["DazBlenderBridge refused", "is posed"])]  # the figure holds the pose from figure()
        s0, w0 = self.state(), self.written()
        results = [self.refused(a, *w) for a, w in cases]
        s1 = self.state()
        self.check("bad paths, folders, options, objects and shape keys, and what DazBlenderBridge refuses, are "
                   "invalid_arguments and write nothing (rule B14)",
                   all(ok for ok, _ in results) and self.written() == w0 and s1 == s0,
                   [[t for ok, t in results if not ok][:4], diff(s0, s1)[:6]])
        mode = self.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode")
        r = self.refused(base, "Object Mode", code="failed")
        mode2 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode")
        self.check("in Edit Mode the export is refused with a clear reason (rule B14)",
                   mode == "EDIT_MESH" and r[0] and mode2 == "OBJECT", [mode, r, mode2])

    def bridge_off(self):
        off = self.py(f"import addon_utils\naddon_utils.disable('{BRIDGE}', default_set=True)\n"
                      f"'{BRIDGE}' in C.preferences.addons")
        w0 = self.written()
        r = self.refused({"object": MESH, "content_dir": self.content, "pose": True},
                         "DazBlenderBridge is not enabled", code="failed")
        on = self.py(f"import addon_utils\naddon_utils.enable('{BRIDGE}', default_set=True)\n"
                     f"'{BRIDGE}' in C.preferences.addons")
        self.check("without the DazBlenderBridge extension the export says so and writes nothing (rule B14; the "
                   "exports above, with it, are the negative control)",
                   off is False and r[0] and on is True and self.written() == w0, [off, r, on])


class Run(item5a.Run):
    def __init__(self, bridge):  # noqa: the parent's would name the folder item5a
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item5b-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}
        self.bridge = bridge
        self.handoff = None

    def window_run(self, version, package):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        self.record[label + " truth"] = truth
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item5b")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check(f"{label}: tools/list gives the catalog's Blender tools, export_to_daz among them (rule S9)",
                       names == [t["name"] for t in tooldefs.tools("blender")] and "export_to_daz" in names, names)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label, package)
            for name, step in (("prepare", t.prepare), ("clothing", t.clothing),
                               ("clothing options", t.clothing_options), ("figure", t.figure),
                               ("refusals", t.refusals), ("bake", t.bake), ("DazBlenderBridge disabled", t.bridge_off)):
                t.group(name, step)
            if len(t.packages) == 3 + len(OPTION_CASES):
                self.handoff = {"blender": truth["version"], "content_dir": t.content.replace("\\", "/"),
                                "daz_package": package.replace("\\", "/"), "packages": t.packages,
                                "expect": {"morph": KEY, "value": KEY_VALUE, "pose": POSE_NAME, "clothing": TOP,
                                           "options": OPTION_EXPECT}}
            inst.trigger("stop")
            try:
                code = inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{label} quits; its quit.blend is in the run's temp folder", code is not None
                       and os.path.isfile(os.path.join(inst.folder, "temp", "quit.blend"))
                       and inst.presence() is None, f"exit {code}")
        finally:
            client.close()

    def finish(self):
        if self.handoff:
            with open(os.path.join(self.dir, "handoff.json"), "w", encoding="utf-8") as f:
                json.dump(self.handoff, f, ensure_ascii=False, indent=1)
        return super().finish()


def main(argv):
    versions = ["5.2", "5.3"]
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    source = argv[argv.index("--package") + 1] if "--package" in argv else newest_package()
    bridge = argv[argv.index("--bridge") + 1] if "--bridge" in argv else os.path.join(os.path.dirname(ROOT),
                                                                                      "DazBlenderBridge")
    if not source or not os.path.isfile(os.path.join(source, "manifest.json")):
        print("no package: run tests/daz/accept_item5a.py first, or give --package <folder>")
        return 2
    if not os.path.isfile(os.path.join(bridge, "tools", "build_blender_ext.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    run = Run(os.path.abspath(bridge))
    package = os.path.join(run.dir, "pkg-5a")
    shutil.copytree(os.path.abspath(source), package)
    run.record["package"] = {"source": os.path.abspath(source), "copy": package}
    print("package:", package, flush=True)
    before_profile, before_quit = profile_snapshot(), stat_or_none(SYSTEM_QUIT)
    others = blender_pids()
    try:
        for v in versions:  # one at a time
            run.window_run(v, package)
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  stat_or_none(SYSTEM_QUIT) == before_quit, SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    if run.handoff:
        print("packages for tests/daz/accept_item5b.py:", os.path.join(run.dir, "handoff.json"))
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
