# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 15 (performance and package size), Blender side: import a tests/daz/perf_g9.dsa package and measure.

Run: python -I tools/blender_run.py --version all tests/blender/check_perf_g9.py -- --run work/daz-runs/<time>-Perf
     [--label before|after] [--before <run>/perf-before-{version}.json] [--accept 1] [--nudge 1]
Imports pkg-perf-1 three times into an empty scene (the timings of each, the fastest kept) and fingerprints what the
last import made: SHA-256 of the exact bytes (float32 as Blender stores them) of every mesh's vertices, edges, faces,
UVs, shape keys, vertex weights, drivers and custom properties, every armature's bones, pose and constraints. Writes
perf-<label>-<version>.json into the run folder.
With --before: the fingerprint must equal the earlier one part by part (plan item 15: "导入结果与改前逐值相同");
--accept 1 adds item 15's numbers (the exchange data, manifest and objects/ without the textures Daz made, under 1/3:
user decision 2026-12-08, history.md "已答复" 19; reading at most 0.5 s, the whole import 40% faster; the Daz write time
is checked from result.json: at most 2 s).
"""

import ctypes
import hashlib
import json
import os
import sys
from array import array
from ctypes import wintypes

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import folder_size  # noqa: E402

RUNS = 3


class _Memory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                       "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                       "PagefileUsage", "PeakPagefileUsage")]


def exchange_size(folder):
    """Bytes of a package's exchange data: manifest.json and objects/ (object and array files), not its textures."""
    return os.path.getsize(os.path.join(folder, "manifest.json")) + folder_size(os.path.join(folder, "objects"))


def memory_mb():
    """(working set, peak working set) of this process in MB."""
    m = _Memory()
    m.cb = ctypes.sizeof(m)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Memory), wintypes.DWORD]
    k.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    if not k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb):
        return None, None
    return round(m.WorkingSetSize / 2 ** 20, 1), round(m.PeakWorkingSetSize / 2 ** 20, 1)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def sha(data):
    if isinstance(data, array):
        data = data.tobytes()
    elif not isinstance(data, bytes):
        data = json.dumps(data, sort_keys=True, default=str).encode()
    return hashlib.sha256(data).hexdigest()[:24]


def floats(seq, attr, n):
    a = array("f", bytes(4 * n))
    seq.foreach_get(attr, a)
    return a


def ints(seq, attr, n):
    a = array("i", bytes(4 * n))
    seq.foreach_get(attr, a)
    return a


def plain(v):
    """An IDProperty value as plain Python (groups, also inside lists, to dicts; arrays to lists)."""
    if hasattr(v, "to_dict"):
        return v.to_dict()
    if hasattr(v, "to_list"):
        return v.to_list()
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    return v


def props(idb):
    """Custom properties as plain values."""
    out = {}
    for k in sorted(idb.keys()):
        out[k] = plain(idb[k])
    if "dbb_package" in out:  # the run folder differs between the runs compared
        out["dbb_package"] = os.path.basename(out["dbb_package"])
    return out


def drivers(idb):
    ad = getattr(idb, "animation_data", None)
    if ad is None:
        return []
    out = []
    for fc in ad.drivers:
        d = fc.driver
        out.append([fc.data_path, fc.array_index, d.type, d.expression, d.use_self,
                    [[v.name, v.type, [[t.id.name if t.id else None, t.data_path, t.bone_target, t.transform_type,
                                        t.transform_space, t.rotation_mode] for t in v.targets]]
                     for v in d.variables],
                    [list(p.co) for p in fc.keyframe_points], [m.type for m in fc.modifiers]])
    return sorted(out, key=lambda x: (x[0], x[1]))


def mesh_print(o):
    me = o.data
    nv, ne, nf, nl = len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)
    p = {"co": sha(floats(me.vertices, "co", 3 * nv)), "edges": sha(ints(me.edges, "vertices", 2 * ne)),
         "faces": sha(ints(me.polygons, "loop_total", nf) + ints(me.loops, "vertex_index", nl)),
         "smooth_material": sha([list(ints(me.polygons, "material_index", nf)),
                                 [f.use_smooth for f in me.polygons]]),
         "uv": {uv.name: sha(floats(uv.data, "uv", 2 * nl)) for uv in me.uv_layers},
         "materials": [m.name if m else None for m in me.materials],
         "groups": sha([[g.name for g in o.vertex_groups],
                        [[(e.group, e.weight) for e in v.groups] for v in me.vertices]]),
         "object": sha([[list(r) for r in o.matrix_world], o.parent.name if o.parent else None, o.parent_type,
                        [[m.type, m.name, getattr(getattr(m, "object", None), "name", None)] for m in o.modifiers]]),
         "props": {k: sha(v) for k, v in props(o).items()}, "data_props": sha(props(me)), "drivers": sha(drivers(o))}
    keys = me.shape_keys
    if keys is not None:
        p["keys"] = {kb.name: sha(floats(kb.data, "co", 3 * nv)) for kb in keys.key_blocks}
        p["key_settings"] = sha([[kb.name, kb.value, kb.slider_min, kb.slider_max, kb.mute, kb.vertex_group,
                                  kb.relative_key.name, kb.interpolation] for kb in keys.key_blocks])
        p["key_drivers"] = sha(drivers(keys))
        p["key_props"] = sha(props(keys))
    return p


def armature_print(o):
    bones = o.data.bones
    pose = o.pose.bones
    return {"bones": sha([[b.name, b.parent.name if b.parent else None, list(b.head_local), list(b.tail_local),
                           [list(r) for r in b.matrix_local], b.use_deform, b.use_connect, b.inherit_scale]
                          for b in bones]),
            "pose": sha([[pb.name, pb.rotation_mode, list(pb.location), list(pb.rotation_quaternion),
                          list(pb.rotation_euler), list(pb.scale), list(pb.lock_rotation),
                          [[c.type, c.name, c.influence, getattr(getattr(c, "target", None), "name", None),
                            getattr(c, "subtarget", None), c.mute] for c in pb.constraints]] for pb in pose]),
            "object": sha([[list(r) for r in o.matrix_world], o.parent.name if o.parent else None]),
            "props": {k: sha(v) for k, v in props(o).items()}, "data_props": sha(props(o.data)), "drivers": sha(drivers(o)),
            "bone_props": sha([[pb.name, props(pb)] for pb in pose])}


def fingerprint():
    out = {}
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.type == "MESH":
            out[o.name] = mesh_print(o)
        elif o.type == "ARMATURE":
            out[o.name] = armature_print(o)
        else:
            out[o.name] = {"type": o.type, "object": sha([[list(r) for r in o.matrix_world]])}
    out["_materials"] = sha(sorted(m.name for m in bpy.data.materials))
    out["_images"] = sha(sorted([i.name, os.path.basename(i.filepath)] for i in bpy.data.images))
    return out


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            out += differences(a.get(k), b.get(k), f"{path}/{k}")
        return out
    return [] if a == b else [path]


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    label = args.get("label", "before")
    version = ".".join(str(n) for n in bpy.app.version)
    daz = load(os.path.join(run, "result.json"))
    folder = os.path.join(run, "pkg-perf-1")
    checks, info = {}, {"blender": bpy.app.version_string, "label": label, "package": folder,
                        "package_bytes": folder_size(folder), "exchange_bytes": exchange_size(folder),
                        "daz": {k: {"timings": v["timings"], "bytes": v["bytes"]}
                                for k, v in daz["exports"].items() if v},
                        "sliders": daz["info"].get("sliders")}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"]
    info["imports"] = []
    importer = None
    for _ in range(RUNS):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install() if importer is None else importer
        before = memory_mb()
        r = importer.import_package(folder, bpy.context)
        after = memory_mb()
        info["imports"].append({"timings": r["timings"], "warnings": len(r["warnings"]),
                                "memory_mb": {"before": before[0], "after": after[0], "peak": after[1]}})
    best = {k: min(x["timings"][k] for x in info["imports"]) for k in info["imports"][0]["timings"]}
    info["best_timings"] = best
    if args.get("nudge") == "1":  # negative control: one vertex 1e-6 m off must make same_result fail
        me = next(o for o in sorted(bpy.data.objects, key=lambda x: x.name) if o.type == "MESH").data
        me.vertices[0].co.x += 1e-6
    info["fingerprint"] = fingerprint()
    checks["imported"] = any(o.type == "ARMATURE" for o in bpy.data.objects)
    if args.get("before"):
        prev = load(args["before"].format(version=version))["info"]
        diff = differences(prev["fingerprint"], info["fingerprint"])
        info["differences"] = diff[:40]
        prev_exchange = prev.get("exchange_bytes") or exchange_size(prev["package"])
        info["compared_to"] = {"package_bytes": prev["package_bytes"], "exchange_bytes": prev_exchange,
                               "best_timings": prev["best_timings"],
                               "size_ratio": info["exchange_bytes"] / prev_exchange,
                               "total_ratio": best["total"] / prev["best_timings"]["total"]}
        checks["same_result"] = not diff
        if args.get("accept") == "1":
            write = max(v["timings"]["write"] for v in info["daz"].values()) / 1000
            info["accept"] = {"size_ratio": info["compared_to"]["size_ratio"], "read_s": best["read"],
                              "total_ratio": info["compared_to"]["total_ratio"], "daz_write_s": write}
            checks["size_under_a_third"] = info["compared_to"]["size_ratio"] < 1 / 3
            checks["read_at_most_0_5_s"] = best["read"] <= 0.5
            checks["import_40_percent_faster"] = info["compared_to"]["total_ratio"] <= 0.6
            checks["daz_write_at_most_2_s"] = write <= 2
    _ext.finish(args, checks, info, os.path.join(run, f"perf-{label}-{version}.json"))


main()
