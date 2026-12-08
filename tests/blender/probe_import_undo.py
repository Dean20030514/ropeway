# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Probe (plan item 15.4): how much memory the undo step after an import takes, and what it holds.

Run: python -I tools/blender_run.py --version all tests/blender/probe_import_undo.py -- --run <perf run folder>
Imports the run's pkg-perf-1 (tests/daz/perf_g9.dsa) into an empty scene, then pushes the undo step the import
operator and the mailbox push (link.py) make, then a second one with nothing changed. The working set and its peak
after each, and the bytes of what the import made (shape keys as Blender stores them: 12 bytes a vertex a key; mesh
positions, corners, faces, UVs, vertex weights) go into probe-undo-<version>.json in the run folder.
"""

import ctypes
import os
import sys
import time
from ctypes import wintypes

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402


class _Memory(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
        (n, ctypes.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                                       "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
                                       "PagefileUsage", "PeakPagefileUsage")]


def memory_mb():
    """Working set, its peak and private bytes (pagefile usage) of this process in MB."""
    m = _Memory()
    m.cb = ctypes.sizeof(m)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Memory), wintypes.DWORD]
    k.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    if not k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(m), m.cb):
        return None
    return {"ws": round(m.WorkingSetSize / 2 ** 20, 1), "peak": round(m.PeakWorkingSetSize / 2 ** 20, 1),
            "private": round(m.PagefileUsage / 2 ** 20, 1)}


def data_mb():
    keys = positions = corners = uvs = weights = 0
    for me in bpy.data.meshes:
        nv, nl, nf = len(me.vertices), len(me.loops), len(me.polygons)
        positions += 12 * nv
        corners += 4 * nl + 4 * nf
        uvs += 8 * nl * len(me.uv_layers)
        if me.shape_keys is not None:
            keys += 12 * nv * len(me.shape_keys.key_blocks)
    for o in bpy.data.objects:
        if o.type == "MESH":
            weights += 8 * sum(len(v.groups) for v in o.data.vertices)
    mb = 2 ** 20
    return {"shape_keys": round(keys / mb, 1), "positions": round(positions / mb, 1), "corners": round(corners / mb, 1),
            "uvs": round(uvs / mb, 1), "weights": round(weights / mb, 1)}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    folder = os.path.join(run, "pkg-perf-1")
    version = ".".join(str(n) for n in bpy.app.version)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    info = {"blender": bpy.app.version_string, "package": folder,
            "undo_steps": bpy.context.preferences.edit.undo_steps,
            "undo_memory_limit": bpy.context.preferences.edit.undo_memory_limit,
            "global_undo": bpy.context.preferences.edit.use_global_undo}
    bpy.ops.ed.undo_push(message="empty")
    info["start"] = memory_mb()
    t = time.perf_counter()
    r = importer.import_package(folder, bpy.context)
    info["import_s"] = round(time.perf_counter() - t, 3)
    info["after_import"] = memory_mb()
    t = time.perf_counter()
    pushed = str(bpy.ops.ed.undo_push(message="Import from Daz Studio"))
    info["push_s"] = round(time.perf_counter() - t, 3)
    info["after_push"] = memory_mb()
    bpy.ops.ed.undo_push(message="nothing changed")
    info["after_second_push"] = memory_mb()
    info["data_mb"] = data_mb()
    info["objects"] = len(r["objects"])
    checks = {"imported": any(o.type == "ARMATURE" for o in bpy.data.objects), "pushed": pushed == "{'FINISHED'}"}
    _ext.finish(args, checks, info, os.path.join(run, f"probe-undo-{version}.json"))


main()
