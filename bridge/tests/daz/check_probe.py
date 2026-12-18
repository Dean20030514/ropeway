# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check crates/dbb-format/src/rotation.rs against a probe_api.dsa run (live Daz data; the data stays in work/).

Usage: python -I tests/daz/check_probe.py <run folder>
Exit code 0 = every probed bone and the child-position check match within tolerance.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))

from dbb_format import rotation as R  # noqa: E402

TOL = 1e-5


def err(a, b):
    # q and -q are the same rotation
    return min(max(abs(x - y) for x, y in zip(a, b)), max(abs(x + y) for x, y in zip(a, b)))


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        data = json.load(f)["data"]
    failures = 0
    for b in data["posedBones"]:
        if b.get("missing"):
            continue
        local = R.local_rotation(b["channels"], b["rotationOrder"], R.quat_from_daz(b["orientation"]))
        world = R.quat_mul(R.quat_from_daz(b["parentWsRot"]), local)
        e = err(world, R.quat_from_daz(b["wsRot"]))
        failures += e > TOL
        print(f"{b['name']:12s} {b['rotationOrder']} channels {b['channels']}: error {e:.2e}")
    c = data.get("conventions")
    if c:
        q = R.quat_from_daz(c["armWsRot"])
        offset = [a - b for a, b in zip(c["foreOrigin"], c["armOrigin"])]
        pos = [a + b for a, b in zip(c["armWsPos"], R.rotate_vector(q, offset))]
        e = max(abs(a - b) for a, b in zip(pos, c["foreWsPos"]))
        failures += e > 1e-3
        print(f"child position through the parent rotation: error {e:.2e} cm")
        mv = R.rotate_vector(q, (1, 0, 0))
        e = max(abs(a - b) for a, b in zip(mv, c["multVecX"]))
        failures += e > TOL
        print(f"DzQuat.multVec agrees with quat_from_daz: error {e:.2e}")
    print("OK" if not failures else f"{failures} FAILED")
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python -I tests/daz/check_probe.py <run folder>")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
