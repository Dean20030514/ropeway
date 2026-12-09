# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check a tests/daz/probe_uvsets.dsa run (plan item 17.1) against the library's DSON UV set files (read only; the
data stays in work/).

Usage: python -I tests/daz/check_uvsets.py <run folder>
Exit code 0 = every UV set the probe dumped (the sets the materials use, and getUVs()' set) gives each facet corner
the UV the set's DSON file gives it (within TOL), every material's getActiveUVSet is the set its "UV Set" property
names, the facets' own uvwIdx belong to getUVs()' set only, the mixed case switched Fingernails and Toenails to
"Base Female", and the negative control holds: the default set's corners differ from the material set's DSON by more
than 0.01 on some corner (what the exporter wrote before plan item 17.1).
"""

import json
import os
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))

from dbb_format import dson  # noqa: E402

TOL = 1e-6
LIBRARIES = ["C:/Users/Public/Documents/My DAZ 3D Library",
             os.path.join(os.path.expanduser("~"), "Documents", "DAZ 3D", "Studio", "My Library")]


def load(run, name):
    with open(os.path.join(run, name), encoding="ascii") as f:
        return json.load(f)


def find_uv_set(dump, vertex_count):
    """The DSON uv_set of a dumped set: from its asset URI (/data/...dsf#id) when Daz gave one, else the file named
    after its label in a "UV Sets" folder of a library whose uv_set has the figure's vertex count (DzUVSet has no
    getAssetUri in DS 6.26, measured 2026-12-08)."""
    uri = dump.get("asset_uri")
    if uri:
        path, _, frag = uri.partition("#")
        for lib in LIBRARIES:
            full = os.path.join(lib, unquote(path).lstrip("/"))
            if os.path.exists(full):
                sets = dson.read_dson(full)["uv_set_library"]
                return next((s for s in sets if s["id"] == unquote(frag)), sets[0])
        raise FileNotFoundError(uri)
    name = dump["label"] + ".dsf"
    for lib in LIBRARIES:
        for root, _dirs, files in os.walk(os.path.join(lib, "data")):
            if name in files and "UV Sets" in root.replace("\\", "/").split("/"):
                for s in dson.read_dson(os.path.join(root, name)).get("uv_set_library", []):
                    if s.get("vertex_count") == vertex_count:
                        return s
    raise FileNotFoundError(dump["label"])


def dson_corners(uv, faces):
    """Corner UVs of every facet from a DSON uv_set, in the facets' corner order."""
    values = uv["uvs"]["values"]
    over = {(p, v): i for p, v, i in uv.get("polygon_vertex_indices", [])}
    return [[values[over.get((p, v), v)] for v in face] for p, face in enumerate(faces)]


def worst(coords, idx_faces, truth):
    return max(abs(coords[i][c] - t[c]) for f, tf in zip(idx_faces, truth) for i, t in zip(f, tf) for c in (0, 1))


def main(run):
    result = load(run, "result.json")
    faces = load(run, "mesh-faces.json")
    info = result["info"]
    fails, notes = [], []
    if not result.get("ok"):
        fails.append(f"probe errors: {result.get('errors')}")
    truth_by_label = {}
    for tag in ("loaded", "mixed"):
        survey = info.get(tag)
        if not survey:
            fails.append(f"{tag}: missing")
            continue
        notes.append(f"{tag}: getUVs() = {survey['get_uvs']!r}; sets: "
                     + ", ".join(f"{s['label']} ({s['values']} values, {s['corners_agreeing_with_facets']}/"
                                 f"{s['corners']} corners as the facets', {s['corner_ms']} ms)" for s in survey["sets"]))
        for s in survey["sets"]:
            if s["is_get_uvs"] and s["corners_agreeing_with_facets"] != s["corners"]:
                fails.append(f"{tag}: the facets' uvwIdx are not getUVs()' set {s['label']!r}")
            if not s.get("file"):
                continue
            dump = load(run, s["file"])
            truth = dson_corners(find_uv_set(dump, s["target_vertices"]), faces)
            truth_by_label[dump["label"]] = truth
            err = worst(dump["coords"], dump["faces"], truth)
            notes.append(f"{tag}: {dump['label']!r} vs its DSON: max {err:.2e}")
            if err > TOL:
                fails.append(f"{tag}: {dump['label']!r} differs from its DSON file by {err:.3g}")
        for m in survey["materials"]:
            if m["active_uv_set"] != m["uv_set_property"]:
                fails.append(f"{tag}: {m['name']}: getActiveUVSet {m['active_uv_set']!r}, "
                             f"property {m['uv_set_property']!r}")
    mixed = info.get("mixed") or {}
    switched = {m["name"]: m["active_uv_set"] for m in mixed.get("materials", []) if m["name"] in ("Fingernails",
                                                                                                   "Toenails")}
    if switched != {"Fingernails": "Base Female", "Toenails": "Base Female"}:
        fails.append(f"mixed: Fingernails/Toenails are {switched}")
    # negative control: getUVs()' corners against the set the materials name
    loaded = info.get("loaded") or {}
    default = next((s for s in loaded.get("sets", []) if s["is_get_uvs"] and s.get("file")), None)
    used = {m["active_uv_set"] for m in loaded.get("materials", [])}
    other = next((label for label in used if default and label != default["label"] and label in truth_by_label), None)
    if default and other:
        dump = load(run, default["file"])
        err = worst(dump["coords"], dump["faces"], truth_by_label[other])
        notes.append(f"negative control: {default['label']!r} against {other!r}'s DSON: max {err:.3g}")
        if err <= 0.01:
            fails.append(f"negative control: {default['label']!r} matches {other!r} ({err:.3g})")
    else:
        fails.append("negative control: no getUVs() set and material set to compare")
    for n in notes:
        print(n)
    for f in fails:
        print("FAIL:", f)
    print("ok" if not fails else f"{len(fails)} failure(s)")
    return 0 if not fails else 1


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
