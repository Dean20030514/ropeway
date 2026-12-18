# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Check dbb_format.pose's (crates/dbb-format/src/pose.rs) scale and inherits_scale rule against a probe_scale.dsa run (live Daz data; the
data stays in work/).

Usage: python -I tests/daz/check_scale.py <run folder>
Exit code 0 = for every pose, pose.world_matrices puts every bone's centre and end within TOL of Daz's, the channels
pose.channels_from_world reads back from Daz's matrices give Daz's matrices again and Daz's own scale values, and
the old rule (every bone inherits its parent's scale) is off by more than 1 cm (negative control).
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))

from dbb_format import axes, pose  # noqa: E402

TOL = 1e-4  # cm


def daz_world(rec):
    """Rest-to-world 4x4 from a record [m11..m34, ox, oy, oz] (Daz: a rest point p goes to M (p - o))."""
    m, o = rec[:12], rec[12:15]
    rows = [[m[4 * r], m[4 * r + 1], m[4 * r + 2]] for r in range(3)]
    return [rows[r] + [m[4 * r + 3] - sum(rows[r][k] * o[k] for k in range(3))] for r in range(3)] + [[0, 0, 0, 1.0]]


def worst(skeleton, model, truth):
    return max((max(abs(x - y) for x, y in zip(axes.transform_point(model[b["name"]], p),
                                                axes.transform_point(truth[b["name"]], p))), b["name"])
               for b in skeleton for p in (b["center"], b["end"]))


def main(run):
    with open(os.path.join(run, "result.json"), encoding="ascii") as f:
        data = json.load(f)
    skeleton = data["skeleton"]
    inheriting = [b["name"] for b in skeleton if b["inherits_scale"]]
    print(f"{len(skeleton)} bones, inherits_scale true: {inheriting}")
    ok = bool(data["ok"]) and len(skeleton) > 100
    for name, rec in data["poses"].items():
        channels = [dict(bone=b["name"], **{k: rec[b["name"]][k] for k in ("rotation", "translation", "scale",
                                                                           "general_scale")}) for b in skeleton]
        truth = {b["name"]: daz_world(rec[b["name"]]["ws"]) for b in skeleton}
        model = worst(skeleton, pose.world_matrices(skeleton, channels), truth)
        old = worst([dict(b, inherits_scale=True) for b in skeleton],
                    pose.world_matrices([dict(b, inherits_scale=True) for b in skeleton], channels), truth)
        back = pose.channels_from_world(skeleton, truth)
        round_trip = worst(skeleton, pose.world_matrices(skeleton, [dict(bone=n, **c) for n, c in back.items()]), truth)
        scale = max(abs(back[b["name"]]["scale"][i] - rec[b["name"]]["scale"][i] * rec[b["name"]]["general_scale"])
                    for b in skeleton for i in range(3))
        passed = model[0] <= TOL and round_trip[0] <= TOL and scale <= 1e-5 and old[0] > 1.0
        ok = ok and passed
        print(f"{name}: model {model[0]:.2e} cm ({model[1]}), round trip {round_trip[0]:.2e} cm, scale channels "
              f"{scale:.1e}, every bone inheriting {old[0]:.2f} cm ({old[1]}) -> {'ok' if passed else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
