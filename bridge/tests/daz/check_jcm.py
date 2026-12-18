# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 6 acceptance: compare Blender's corrective and driven-channel values with Daz's for the same poses.

Reads a tests/daz/jcm_g9.dsa run in mode "check" (job.json lists the pose files of tests/blender/check_jcm.py,
ds_values.json holds what Daz computed) and checks every value: |Blender - Daz| <= 0.001 for correctives (shape key
values); driven channels are angles in degrees (or cm) and get 0.001 of their own scale, max(1, |value|).
Needs at least 20 native and 20 Rigify poses per pose file. Negative control: each pose's Blender values against the
Daz values of the next pose must fail.

Run: python -I tests/daz/check_jcm.py work/daz-runs/<check run>   (exit 0 = all within tolerance)
"""

import json
import os
import sys

TOL = 1e-3
MIN_POSES = 20


def compare(blender, daz, driven_ids, shift=0):
    """(worst, where, count, failures) over the poses; `shift` pairs pose i with Daz pose i + shift."""
    worst, where, count, failures = 0.0, None, 0, 0
    n = len(blender)
    for i, p in enumerate(blender):
        d = daz[(i + shift) % n]["values"]
        for cid, v in p["values"].items():
            dv = d.get(cid)
            if dv is None:
                raise ValueError(f"Daz has no value for {cid}")
            scale = max(1.0, abs(dv)) if cid in driven_ids else 1.0
            err = abs(v - dv) / scale
            count += 1
            if err > TOL:
                failures += 1
            if err > worst:
                worst, where = err, (p["label"], cid, v, dv)
    return worst, where, count, failures


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = sys.argv[1]
    with open(os.path.join(run, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    with open(os.path.join(run, "ds_values.json"), encoding="utf-8") as f:
        ds = json.load(f)
    ok = True
    for path in job["poses"]:
        name = os.path.basename(path)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        daz = ds.get(name)
        if not daz or len(daz) != len(data["poses"]):
            print(f"{name}: Daz values missing or incomplete")
            ok = False
            continue
        corr_ids = set()
        for p in data["poses"]:
            corr_ids.update(p["values"])
        driven_ids = set(data["driven_controls"])
        for mode in ("native", "rigify"):
            bl = [p for p in data["poses"] if p["mode"] == mode]
            dz = [d for d in daz if d["mode"] == mode]
            worst, where, count, failures = compare(bl, dz, driven_ids)
            active = sum(1 for cid in corr_ids - driven_ids if max(abs(d["values"][cid]) for d in dz) > 0.05)
            nworst, _, _, _ = compare(bl, dz, driven_ids, shift=1)
            good = len(bl) >= MIN_POSES and worst <= TOL and nworst > TOL
            ok = ok and good
            print(f"{name} {mode}: {len(bl)} poses, {count} values ({len(corr_ids - driven_ids)} correctives, "
                  f"{len(driven_ids)} driven channels), worst {worst:.3g} at {where}, {failures} over {TOL}; "
                  f"{active} correctives reach 0.05 in Daz; negative control (poses shifted): worst {nworst:.3g} "
                  f"-> {'fails as it should' if nworst > TOL else 'PASSES (bad)'} => {'OK' if good else 'FAILED'}")
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
