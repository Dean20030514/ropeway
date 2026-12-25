# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 96 acceptance, Blender side: Genesis 9 sculpted in Blender, sent to Daz Studio and back.

--run <run folder of tests/daz/sculpt_g9.dsa in mode "send">: imports pkg-worn, sculpts two shape keys with Chinese names
  and the Basis, sends all three as a user would and keeps the .blend; writes back-<version>/combo.json (what the mode
  "back" takes: the packages, the morphs' names and labels, every vertex of the body);
--run <...> --back <run folder of the mode "back">: opens that .blend and takes what Daz sent then. A pose update finds
  the figure and shows what Daz shows, with the sculpt dialled in Daz at its new value there; so do the ones after the
  sculpts were loaded again and the scene opened again; sliders are added; the shirt sent alone and the figure's new
  shape (Update Shape) follow the sculpts; the figure with a body shape Blender has not is refused (negative control);
  the whole figure in an empty scene shows what Daz shows.

Run: cargo xtask blender-run --version all tests/blender/check_sculpt_g9.py -- --run <run> [--back <run>]
Works on the user's own Daz content as Daz sent it: only numbers leave the run folders.
"""

import importlib
import json
import os
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts tests/ on sys.path)
from _checks import chunk, evaluated_vertices, max_error  # noqa: E402

TOL_CM = 0.02
BELLY, HIP, BASIS = "肚子", "胯部", "Sculpt"


def bump(mesh, points, group, metres):
    """Push `points` out by up to `metres` where the vertex group holds the skin."""
    index = mesh.vertex_groups[group].index
    for v in mesh.data.vertices:
        w = next((g.weight for g in v.groups if g.group == index), 0.0)
        if w:
            points[v.index].co = points[v.index].co + v.normal * metres * w


def named(name):
    """The body, or the shirt."""
    return next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id") and
                ("Shirt" in o["dbb_name"] if name == "shirt" else o["dbb_name"] == "Genesis9"))


def off(folder, name):
    """The largest distance of the body and the shirt from what Daz showed in `folder`."""
    with open(folder + ".truth.json", encoding="ascii") as f:
        truth = json.load(f)["vertices"]
    out = {}
    for part in name.split("+"):
        o = named(part)
        got, want = evaluated_vertices(o), chunk(truth[o["dbb_name"]])
        assert len(got) == len(want), (part, len(got), len(want))
        out[part] = max_error(got, want)
    return out


def sculpt(run, folder, version, info):
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    info["warnings"] = importer.import_package(os.path.join(run, "pkg-worn"), bpy.context)["warnings"][:8]
    info["worn"] = off(os.path.join(run, "pkg-worn"), "body+shirt")
    mesh = named("body")
    for name, group, metres, value in ((BELLY, "spine2", 0.02, 0.7), (HIP, "pelvis", 0.015, 0.5)):
        kb = mesh.shape_key_add(name=name, from_mix=False)
        bump(mesh, kb.points, group, metres)
        kb.value = value
    keys = mesh.data.shape_keys
    if keys.reference_key.points[0].co != mesh.data.vertices[0].co:
        raise RuntimeError("the mesh is not its Basis")
    before = [p.co.copy() for p in keys.reference_key.points]
    bump(mesh, keys.reference_key.points, "l_upperarm", 0.01)
    moved = [p.co - b for p, b in zip(keys.reference_key.points, before)]  # Blender takes the other keys along
    for kb in keys.key_blocks[1:]:
        for i, m in enumerate(moved):
            if m.length:
                kb.points[i].co += m
    for v, p in zip(mesh.data.vertices, keys.reference_key.points):
        v.co = p.co
    content = os.path.join(folder, "content")
    os.makedirs(content)
    manifests, morphs = [], []
    for label, options in (("a", {"shape_keys": [BELLY], "basis_name": BASIS}),
                           ("b", {"shape_keys": [HIP], "group": "/Body/My Sculpts"})):
        r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(folder, label), export_pose=False, **options)
        manifests.append(os.path.join(r["package"], "manifest.json").replace("\\", "/"))
        morphs += [[a["name"], k] for a, k in zip(r["assets"], options["shape_keys"] + [BASIS])]
    info["morphs"] = morphs
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(folder, "sculpted.blend"))
    with open(os.path.join(folder, "combo.json"), "w", encoding="ascii") as f:
        json.dump({"tag": version, "manifests": manifests, "morphs": morphs,
                   "vertices": [round(c, 5) for p in evaluated_vertices(mesh) for c in p]}, f)
    return {"three_morphs": len({m[0] for m in morphs}) == 3 and max(info["worn"].values()) <= TOL_CM}


def check(folder, back, version, info):
    checks, found = {}, info.setdefault("off_cm", {})

    def opened():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        bpy.ops.wm.open_mainfile(filepath=os.path.join(folder, "sculpted.blend"))
        return importer

    def take(importer, name, **options):
        r = importer.import_package(f"{back}/{version}-{name}", bpy.context, **options)
        info[name] = r["warnings"][:6]
        return r

    def value(key):
        return round(named("body").data.shape_keys.key_blocks[key].value, 5)

    def fits(label, name, parts="body"):
        found[label] = off(f"{back}/{version}-{name}", parts)
        checks[label] = max(found[label].values()) <= TOL_CM

    importer = opened()
    try:
        take(importer, "other")
        info["other"] = "taken"
    except importer.ImportError_ as e:
        info["other"] = str(e)
    checks["another_body_is_refused"] = "another shape" in info["other"]
    found["not_posed"] = off(f"{back}/{version}-pose", "body")  # negative control
    checks["posed_elsewhere"] = found["not_posed"]["body"] > 1.0
    for name in ("pose", "reopened", "again"):
        importer = opened()
        checks[name + "_updates"] = take(importer, name)["update"] == "pose"
        checks[name + "_value"] = value(BELLY) == 0.4 and value(HIP) == 0.5 and value(BASIS) == 1.0
        fits(name, name)
    sliders = len(named("body").parent["dbb_sliders"])
    take(importer, "topup")
    checks["sliders_added"] = len(named("body").parent["dbb_sliders"]) > sliders
    fits("topup", "pose")

    bpy.data.objects.remove(named("shirt"))
    take(importer, "shirt")
    fits("shirt", "pose", "body+shirt")

    importer = opened()
    before = set(named("body").data.shape_keys.key_blocks.keys())
    take(importer, "shaped", update_figure=True)
    new = set(named("body").data.shape_keys.key_blocks.keys()) - before
    info["new_keys"] = sorted(new)[:12]  # the new body's own joint corrections
    checks["no_key_twice"] = value(BELLY) == 0.4 and all("_cbs_" in n for n in new)
    take(importer, "shaped-pose")
    fits("shaped", "shaped-pose", "body+shirt")

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    take(importer, "shaped")
    fits("empty_scene", "shaped", "body+shirt")
    return checks


def main():
    args = _ext.script_args()
    version = f"{bpy.app.version[0]}.{bpy.app.version[1]}"
    run, info = os.path.abspath(args["run"]), {}
    folder = os.path.join(run, "back-" + version)
    if args.get("back"):
        checks = check(folder, os.path.abspath(args["back"]).replace("\\", "/"), version, info)
    else:
        shutil.rmtree(folder, ignore_errors=True)
        checks = sculpt(run, folder, version, info)
    _ext.finish(args, checks, info)


main()
