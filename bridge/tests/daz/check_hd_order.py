# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check dbb_format.subd's vertex order against the meshes Daz Studio subdivided in a probe_hd2.dsa run.

Usage: python -I tests/daz/check_hd_order.py <run folder> [--negative]
The run folder holds base-f.bin and cached-L<n>-f.bin (int32, 4 per facet) from tests/daz/probe_hd2.dsa. For each
level the faces dbb_format.subd.faces_at() predicts must equal Daz's facets exactly. --negative also checks that the
other orientation of the interior edges (and a wrong half-edge order) does not match from level 3 on.
Exit 0 when every level matches (and every negative control fails).
"""
import json
import sys
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from dbb_format import subd  # noqa: E402


def faces_of(run, dump):
    a = array("i")
    a.frombytes((run / dump["f"]).read_bytes())
    return a


def main():
    run = Path(sys.argv[1])
    negative = "--negative" in sys.argv
    res = json.loads((run / "result.json").read_text())
    dumps = res["dumps"]
    base = faces_of(run, dumps["base"])
    faces = [tuple(base[i:i + 4]) for i in range(0, len(base), 4)]
    nv = dumps["base"]["vertices"]
    report = {"base": [nv, len(faces)], "levels": {}}
    ok = True
    for level in (1, 2, 3):
        tag = f"cached-L{level}"
        if tag not in dumps:
            continue
        want = faces_of(run, dumps[tag])
        _, _, vcount = subd.grid(faces, nv, level)
        got = subd.faces_at(faces, nv, level)
        same = sum(1 for a, b in zip(got, want) if a == b)
        match = len(got) == len(want) and same == len(want) and vcount == dumps[tag]["vertices"]
        entry = {"vertices": [vcount, dumps[tag]["vertices"]], "facet_ints_equal": f"{same} of {len(want)}",
                 "match": match}
        if negative and level >= 3:
            # every other orientation rule for the refined levels' edges must give different faces
            for inner in (True, False):
                for halves in (True, False):
                    if (inner, halves) == (subd.INTERIOR_FROM_FACE, subd.HALVES_FROM_MID):
                        continue
                    other = subd.faces_at(faces, nv, level, interior_from_face=inner, halves_from_mid=halves)
                    same_other = list(other) == list(want)
                    entry[f"interior_from_face={inner} halves_from_mid={halves} matches"] = same_other
                    ok = ok and not same_other
        report["levels"][level] = entry
        ok = ok and match
    report["ok"] = ok
    print(json.dumps(report, indent=1))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
