# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 83 on Genesis 9 (with the G9 Base Shorts and Base Shirt): a figure sent again in five random shapes
takes each (importer.import_package with `update_figure`), on a tests/daz/shape_g9.dsa run in mode "apply" with `baked`.

Twice: with every shape group kept adjustable (pkg-shape, then pkg-v<i>), and with none ticked, as the dialog starts
(pkg-baked, then pkg-baked-v<i>). The one figure in the scene is updated to v0, v1, ... v4 and back to the shape it was
first sent in; each time against a whole import of the same package:
  - rest bones (helpers too) within REST_TOL_CM, and in 3 random poses every vertex and posed bone within SHAPE_TOL_CM;
  - a shape key of the user's own keeps its deltas, and no object, mesh or armature is added;
  - negative control: the figure as first sent is off by centimetres.
With v0 on it: the pose sent in v0 (pkg-pose-v0) puts it where Daz had it (truth-pose-v0.json; vertices that
dual-quaternion skinning blends from bones of different scales apart, as in plan item 21.1), a slider group (pkg-topup-v0)
is added, and on the figure sent before the shirt (pkg-figure) the shirt sent alone in v0 is attached.
Rigify: the rig on the figure, its controls where the Daz bones are at rest, updated to v1: the figure stands as a whole
import without a rig does (RIGIFY_TOL_CM).
Recorded: the seconds an import and an update take, the size of the .blend with and without what sent.py keeps.

Run: cargo xtask blender-run --version all tests/blender/resend_shape_g9.py -- --run work/daz-runs/<apply run>
(set ROPEWAY_BLENDER_TIMEOUT=2400). Writes resend-check-<version>.json into the run folder.
"""

import importlib
import json
import os
import random
import sys
import time

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _checks import blend_size, evaluated_vertices, max_error  # noqa: E402
from apply_shape_g9 import REST_TOL_CM, rest_error, rest_points  # noqa: E402
from check_shape_g9 import SHAPE_TOL_CM, Figure, bone_errors, daz_vertices, errors, random_pose  # noqa: E402

RIGIFY_TOL_CM = 0.02
AMPLITUDES = (15.0, 25.0, 35.0)
SEED = 83


def counts():
    return {n: sum(x.users > 0 for x in getattr(bpy.data, n)) for n in ("objects", "meshes", "armatures", "materials")}


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    version = bpy.app.version_string
    with open(os.path.join(run, "result.json"), encoding="utf-8") as f:
        daz = json.load(f)
    count = len(daz["info"].get("shapes") or [])
    checks, info = {"shapes_from_daz": count == 5}, {"blender": version}
    poses = []

    def shown(fig, shape=None):
        """Its rest bones, and the vertices and bones in every pose."""
        rest, posed = rest_points(fig.arm), []
        for rot in poses:
            fig.put(shape, rot)
            posed.append((fig.vertices(), fig.bones()))
        fig.put(shape, {})
        return rest, posed

    def apart(a, b):
        return {"rest_cm": rest_error(a[0], b[0]),
                "posed_cm": max(max(errors(x[0], y[0]).values()) for x, y in zip(a[1], b[1])),
                "posed_bones_cm": max(bone_errors(x[1], y[1]) for x, y in zip(a[1], b[1]))}

    def update(fig, name, **options):
        t = time.monotonic()
        r = fig.importer.import_package(os.path.join(run, name), bpy.context, subdivision=False, update_figure=True,
                                        **options)
        return r, round(time.monotonic() - t, 2)

    truth_v0_shirt = None
    for kind, start, prefix in (("sliders", "pkg-shape", "pkg-v"), ("baked", "pkg-baked", "pkg-baked-v")):
        names = [f"{prefix}{i}" for i in range(count)] + [start]
        want, sent, skel, seconds = {}, {}, {}, {}
        for name in names:
            truth = Figure(run, name)
            if not poses:
                rng = random.Random(SEED)
                poses += [random_pose(rng, a, truth.skel) for a in AMPLITUDES]
            want[name], sent[name], skel[name] = shown(truth), dict(truth.sent), truth.skel
            seconds[name] = truth.seconds
            if name == "pkg-v0":
                shirt_id = next(oid for oid, _ in truth.objects if "Shirt" in oid)
                truth_v0_shirt = want[name][1][1][0][shirt_id]
        fig = Figure(run, start)
        key = fig.mesh.shape_key_add(name="Mine", from_mix=False)
        key.value = 0.0  # Blender 5 makes it at 1
        for v in range(0, len(key.data), 7):
            key.data[v].co.z += 0.01
        basis = fig.mesh.data.shape_keys.reference_key

        def mine():
            """The largest change (cm) of the deltas of the user's own shape key."""
            return max(abs((k.co - b.co).z * 100.0 - (0.0 if i % 7 else 1.0))
                       for i, (k, b) in enumerate(zip(key.data, basis.data)))

        had, rows = counts(), []
        first = shown(fig)
        for name in names:
            r, took = update(fig, name)
            fig.skel = skel[name]
            row = dict(apart(shown(fig, sent[name]), want[name]), name=name, update=r.get("update"), update_s=took,
                       import_s=seconds[name], mine_cm=mine(), counts=counts() == had, warnings=r["warnings"][:6],
                       timings=r["timings"])
            rows.append(row)
            print(row)
        info[kind] = rows
        info[kind + "_not_updated"] = apart(first, want[names[0]])
        checks[kind + "_updated"] = all(r["update"] == "shape" for r in rows)
        checks[kind + "_rest_as_imported"] = all(r["rest_cm"][0] < REST_TOL_CM for r in rows)
        checks[kind + "_posed_as_imported"] = all(max(r["posed_cm"], r["posed_bones_cm"]) < SHAPE_TOL_CM for r in rows)
        checks[kind + "_mine_kept"] = all(r["mine_cm"] < 1e-4 and r["counts"] for r in rows)
        checks[kind + "_negative_not_updated"] = info[kind + "_not_updated"]["posed_cm"] > 1.0 and \
            info[kind + "_not_updated"]["rest_cm"][0] > 0.5
        sizes = {"kept": blend_size(os.path.join(run, "resend.blend"))}
        for _oid, o in fig.objects:
            for name in (fig.importer.sent.REST, fig.importer.sent.HD_REST):
                if name in o.data:
                    del o.data[name]
        sizes["without"] = blend_size(os.path.join(run, "resend.blend"))
        info[kind + "_blend_bytes"] = sizes

        # with a Rigify rig, its controls at rest; baked proportions are scales of the Daz bones, which a new rig's
        # controls do not have until they are put where the bones are (rigify_rig.match_pose)
        truth = Figure(run, names[1])
        truth.put(None, {})
        rest = truth.vertices()
        fig = Figure(run, start)
        fig.put(None, {})
        addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
        rigify_rig = importlib.import_module(f"{_ext.MODULE}.rigify_rig")
        rigify_rig.add_rigify(bpy.context, fig.arm)
        rigify_rig.match_pose(bpy.context, fig.arm)
        r, took = update(fig, names[1])
        fig.set_shape(sent[names[1]])
        off = errors(fig.vertices(), rest)
        info[kind + "_rigify"] = {"update_s": took, "off_cm": off, "warnings": r["warnings"][:6],
                                  "updated": r["objects"][fig.root["id"]]["updated"]["rigify"]}
        checks[kind + "_rigify_at_rest"] = max(off.values()) < RIGIFY_TOL_CM

    # ---- what is sent afterwards, with v0 on the figure
    fig = Figure(run, "pkg-shape")
    update(fig, "pkg-v0")
    r = fig.importer.import_package(os.path.join(run, "pkg-pose-v0"), bpy.context, subdivision=False)
    truth = daz_vertices(os.path.join(run, "truth-pose-v0.json"))
    got, mixed = fig.vertices(), fig.mixed()
    off = {False: 0.0, True: 0.0}
    for oid, verts in got.items():
        skip = set(mixed.get(oid, ()))
        for j, (p, q) in enumerate(zip(verts, truth[oid])):
            off[j in skip] = max(off[j in skip], max(abs(x - y) for x, y in zip(p, q)))
    info["pose_after"] = {"update": r.get("update"), "off_cm": off[False], "mixed_cm": off[True], "warnings": r["warnings"]}
    checks["pose_after"] = r.get("update") == "pose" and off[False] < SHAPE_TOL_CM
    r = fig.importer.import_package(os.path.join(run, "pkg-topup-v0"), bpy.context, subdivision=False)
    info["topup_after"] = {"update": r.get("update"), "warnings": r["warnings"][:6]}
    checks["topup_after"] = r.get("update") == "sliders"
    base = Figure(run, "pkg-figure")
    r, _took = update(base, "pkg-v0")
    info["figure_without_shirt"] = r["warnings"][:6]
    r = base.importer.import_package(os.path.join(run, "pkg-attach-v0"), bpy.context, subdivision=False)
    e = r["objects"].get(shirt_id, {})
    base.set_shape({})  # Figure's shape values are those of pkg-figure
    v0 = daz["info"]["shapes"][0]
    base.put({**base.sent, **v0}, poses[1])
    shirt = evaluated_vertices(bpy.data.objects[e["object"]]) if e else []
    off_cm = max_error(shirt, truth_v0_shirt) if len(shirt) == len(truth_v0_shirt) else float("inf")
    info["attach_after"] = {"attached_to": e.get("attached_to"), "off_cm": off_cm, "warnings": r["warnings"][:6]}
    checks["attach_after"] = bool(e.get("attached_to")) and off_cm < SHAPE_TOL_CM
    _ext.finish(args, checks, info, os.path.join(run, f"resend-check-{version}.json"))


if __name__ == "__main__":
    main()
