"""Plan item 8.1 acceptance, Blender side of "a morph across the seam goes back to Daz": imports the rest package of a
tests/daz/export_graft.dsa run, sculpts a bump across each geograft's seam (a shape key of the same name on the
target and on the graft), exports each for Daz and writes what Daz's welded mesh must show into expected.json for
tests/daz/load_graft.dsa and tests/daz/check_load_graft.py.

Run: python -I tools/blender_run.py --version all tests/blender/export_graft_to_daz.py --
         --src work/daz-runs/<time>-Graft/pkg-rest --out work/to-daz-graft
Writes <out>/<tag>/ (tag = 52 or 53 from the Blender version): content/ (a temporary Daz content directory, never
mapped in Daz), pkg-<graft>/ (blender_to_daz packages) and expected.json: per graft the welded mesh's vertex
movements (Daz cm, in the pose the package was exported in) with the shape keys at 1. Checks here: each package has
a morph of the same name for the target and for the graft.
"""

import importlib
import json
import math
import os
import shutil
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import axes, dson, package  # noqa: E402

WORK = os.path.join(_ext.ROOT, "work")
RADIUS_M = 0.03
PUSH_M = Vector((0.003, -0.002, 0.004))  # the bump at its centre (Blender axes, metres)
MOVED_CM = 1e-6


def welded_vertices(host):
    """Vertices of the host's evaluated mesh (geografts welded in, no subdivision), in Daz cm."""
    saved = [m for m in host.modifiers if m.type == "SUBSURF" and m.show_viewport]
    for m in saved:
        m.show_viewport = False
    bpy.context.view_layer.update()
    ev = host.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return [axes.point_to_daz(tuple(ev.matrix_world @ v.co)) for v in me.vertices]
    finally:
        ev.to_mesh_clear()
        for m in saved:
            m.show_viewport = True


def bump(obj, name, centre):
    """A shape key `name` on `obj` moving its vertices near `centre` (object space) by up to PUSH_M."""
    kb = obj.shape_key_add(name=name, from_mix=False)
    n = 0
    for i, v in enumerate(obj.data.vertices):
        w = math.exp(-((v.co - centre).length / RADIUS_M) ** 2)
        if w > 1e-4:
            kb.data[i].co = v.co + PUSH_M * w
            n += 1
    kb.value = 1.0
    return kb, n


def main():
    args = _ext.script_args()
    src, out_root = os.path.abspath(args["src"]), os.path.abspath(args["out"])
    tag = "%d%d" % bpy.app.version[:2]
    out = os.path.join(out_root, tag)
    if os.path.commonpath([out, WORK]) != WORK:
        raise RuntimeError(f"--out must be under {WORK}")
    shutil.rmtree(out, ignore_errors=True)
    content = os.path.join(out, "content")
    os.makedirs(content)
    checks, info = {}, {"tag": tag, "blender": bpy.app.version_string}

    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    report = importer.import_package(src, bpy.context)
    pkg_in = package.read_package(src)
    obj_of = {oid: bpy.data.objects[v["object"]] for oid, v in report["objects"].items()}
    expected = {"tag": tag, "blender": bpy.app.version_string, "content": content.replace("\\", "/"), "packages": []}

    for rec in pkg_in.object_list():
        if rec.get("graft") is None:
            continue
        host_rec = pkg_in.objects[rec["conform_target"]]
        host, graft = obj_of[host_rec["id"]], obj_of[rec["id"]]
        gname = rec["name"]
        pairs = sorted(rec["graft"]["vertex_pairs"])
        centre = host.data.vertices[pairs[len(pairs) // 2][1]].co.copy()
        key_name = f"DBB Seam {gname} {tag}"

        before = welded_vertices(host)
        kh, nh = bump(host, key_name, centre)
        kg, ng = bump(graft, key_name, centre)
        after = welded_vertices(host)
        deltas = {}
        for i, (a, b) in enumerate(zip(before, after)):
            d = [b[k] - a[k] for k in range(3)]
            if max(abs(x) for x in d) > MOVED_CM:
                deltas[str(i)] = d
        paired = {g for g, _ in pairs}
        unpaired = [v for v in range(len(graft.data.vertices)) if v not in paired]
        n_host = len(host.data.vertices)
        info[f"{gname}_moved"] = {"host_key": nh, "graft_key": ng, "welded": len(deltas),
                                  "welded_on_graft_side": sum(1 for i in deltas if int(i) >= n_host)}

        pkg = os.path.join(out, "pkg-" + gname)
        r = exporter.export_to_daz(bpy.context, host, content, pkg, shape_keys=[key_name], export_pose=False)
        manifest = package.read_package(r["package"], strict=True).manifest
        morphs = [a for a in manifest["assets"] if a["type"] == "morph"]
        labels = sorted(a["target_label"] for a in morphs)
        checks[f"{gname}_two_morphs"] = len(morphs) == 2 and len({a["name"] for a in morphs}) == 1 and \
            labels == sorted([host_rec["label"], rec["label"]])
        # the graft's morph holds its own key (not only the paired vertices)
        gasset = next((a for a in morphs if a["target_label"] == rec["label"]), None)
        if gasset:
            written = dson.read_dson(gasset["path"])["modifier_library"][0]["morph"]["deltas"]["values"]
            checks[f"{gname}_graft_morph_own_key"] = any(d[0] not in paired for d in written)
        expected["packages"].append({
            "manifest": os.path.join(pkg, "manifest.json").replace("\\", "/"),
            "host": host_rec["name"], "graft": gname, "morph": morphs[0]["name"] if morphs else None,
            "key": key_name, "value": 1.0, "host_vertices": n_host, "welded_vertices": len(after),
            "graft_unpaired": unpaired, "deltas": deltas,
        })
        # back to the imported state for the next graft
        kh.value = kg.value = 0.0

    checks["two_grafts"] = len(expected["packages"]) == 2
    with open(os.path.join(out, "expected.json"), "w", encoding="ascii") as f:
        json.dump(expected, f)
    info["expected"] = os.path.join(out, "expected.json")
    result = {"ok": all(checks.values()), "checks": checks, "info": info}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


main()
