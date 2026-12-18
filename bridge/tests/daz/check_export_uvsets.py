# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check a tests/daz/export_uvsets.dsa run (plan item 17.1 acceptance) against the library's DSON UV set files (read
only; the data stays in work/).

Usage: python -I tests/daz/check_export_uvsets.py <run folder>
Exit code 0 = in pkg-g3f the figure carries "Base Female" (its default) and "Genevieve 7", the second active, each
giving every corner the UV its DSON file gives it (within TOL), and every material of every object reads a set its mesh
carries; in pkg-mixed Fingernails and Toenails read "Base Female" and both sets still match; pkg-g9's object files are
the bytes of pkg-g9-old's (Laura's surfaces all read the default set); and the negative control holds: the old
exporter's pkg-g3f-old has only the default set, more than 0.01 off the Genevieve 7 DSON on some corner.
"""

import filecmp
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "src"))

from check_uvsets import TOL, dson_corners, find_uv_set, worst  # noqa: E402
from dbb_format import package  # noqa: E402

G3F_VERTICES = 17418


def reads(rec):
    return {m["name"]: (m["properties"].get("UV Set") or {}).get("value") for m in rec["materials"]}


def figure(pkg):
    return next(r for r in pkg.objects.values() if r["type"] == "figure" and r["mesh"]["vertex_count"] == G3F_VERTICES)


def check_sets(tag, rec, truths, fails, notes):
    m = rec["mesh"]
    names = [s["name"] for s in m["uv_sets"]]
    for s in m["uv_sets"]:
        if s["name"] not in truths:
            truths[s["name"]] = dson_corners(find_uv_set({"label": s["name"]}, m["vertex_count"]), m["faces"])
        err = worst(s["coords"], s["face_indices"], truths[s["name"]])
        notes.append(f"{tag}: {rec['label']} {s['name']!r} vs its DSON: max {err:.2e}")
        if err > TOL:
            fails.append(f"{tag}: {rec['label']} {s['name']!r} differs from its DSON file by {err:.3g}")
    return names


def all_read_carried(tag, pkg, fails):
    for rec in pkg.objects.values():
        names = {s["name"] for s in rec["mesh"]["uv_sets"]}
        if not names:
            continue  # no UVs at all (strands, shells' own records)
        missing = {k: v for k, v in reads(rec).items() if v and v not in names}
        if missing:
            fails.append(f"{tag}: {rec['label']}: materials read sets the mesh lacks: {missing}")


def same_objects(a, b):
    """Files under objects/ that differ between packages a and b (or exist in one only)."""
    diff = []
    for root in (a, b):
        other = b if root == a else a
        for dirpath, _dirs, files in os.walk(os.path.join(root, "objects")):
            for f in files:
                rel = os.path.relpath(os.path.join(dirpath, f), root)
                if not os.path.isfile(os.path.join(other, rel)):
                    diff.append(rel)
                elif root == a and not filecmp.cmp(os.path.join(a, rel), os.path.join(b, rel), shallow=False):
                    diff.append(rel)
    return sorted(set(diff))


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        result = json.load(f)
    fails, notes, truths = [], [], {}
    if not result.get("ok"):
        fails.append(f"run errors: {result.get('errors')}; exports ok: "
                     f"{ {k: (v or {}).get('ok') for k, v in result.get('exports', {}).items()} }")
    pkgs = {}
    for name in ("pkg-g3f", "pkg-g3f-old", "pkg-mixed", "pkg-g9", "pkg-g9-old", "pkg-g9-again"):
        try:
            pkgs[name] = package.read_package(os.path.join(run, name))
        except Exception as e:  # noqa: BLE001  (reported as a failure)
            fails.append(f"{name}: {e}")
    if "pkg-g3f" in pkgs:
        fig = figure(pkgs["pkg-g3f"])
        names = check_sets("g3f", fig, truths, fails, notes)
        if names != ["Base Female", "Genevieve 7"] or fig["mesh"]["active_uv_set"] != "Genevieve 7":
            fails.append(f"g3f: sets {names}, active {fig['mesh']['active_uv_set']!r}")
        if set(reads(fig).values()) != {"Genevieve 7"}:
            fails.append(f"g3f: materials read {sorted(set(map(str, reads(fig).values())))}")
        all_read_carried("g3f", pkgs["pkg-g3f"], fails)
    if "pkg-mixed" in pkgs:
        fig = figure(pkgs["pkg-mixed"])
        names = check_sets("mixed", fig, truths, fails, notes)
        r = reads(fig)
        nails = {k: r.get(k) for k in ("Fingernails", "Toenails")}
        if names != ["Base Female", "Genevieve 7"] or fig["mesh"]["active_uv_set"] != "Genevieve 7":
            fails.append(f"mixed: sets {names}, active {fig['mesh']['active_uv_set']!r}")
        if nails != {"Fingernails": "Base Female", "Toenails": "Base Female"}:
            fails.append(f"mixed: nails read {nails}")
        all_read_carried("mixed", pkgs["pkg-mixed"], fails)
    if "pkg-g3f-old" in pkgs and "Genevieve 7" in truths:
        fig = figure(pkgs["pkg-g3f-old"])
        names = [s["name"] for s in fig["mesh"]["uv_sets"]]
        err = worst(fig["mesh"]["uv_sets"][0]["coords"], fig["mesh"]["uv_sets"][0]["face_indices"],
                    truths["Genevieve 7"]) if names else 0.0
        notes.append(f"negative control: the old export's sets {names}; its first against Genevieve 7's DSON: "
                     f"max {err:.3g}")
        if names != ["Base Female"] or err <= 0.01:
            fails.append(f"negative control: old export sets {names}, off by {err:.3g}")
    elif "pkg-g3f-old" in pkgs:
        fails.append("negative control: no Genevieve 7 DSON corners to compare with")
    for name in ("pkg-g9", "pkg-g9-again"):
        if name not in pkgs or "pkg-g9-old" not in pkgs:
            continue
        diff = same_objects(os.path.join(run, name), os.path.join(run, "pkg-g9-old"))
        count = sum(len(files) for _d, _s, files in os.walk(os.path.join(run, name, "objects")))
        notes.append(f"{name}: {count} object files compared with the old exporter's, {len(diff)} differ")
        if diff or not count:
            fails.append(f"{name}: object files differ from the old exporter's: {diff[:10]}")
        all_read_carried(name, pkgs[name], fails)
    ms = {k: (v or {}).get("total_ms") for k, v in result.get("exports", {}).items()}
    notes.append(f"export times (ms): {ms}")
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
