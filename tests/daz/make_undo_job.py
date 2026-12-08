# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write the inputs of tests/daz/undo_clothing.dsa and tests/daz/probe_undo.dsa: blender_to_daz packages (this
repository's format) for Genesis 9 with no Daz content in them:
  pkg        a pose preset (five bones) and clothing, the generated skirt of tests/daz/make_clothing_probe.py, fitted
             to Genesis 9 and not saved as an asset;
  pkg-cloth  the clothing alone;
plus job.json.

Run: python -I tests/daz/make_undo_job.py work/undo-job
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, HERE)

from dbb_format import dson, package  # noqa: E402
from make_clothing_probe import MATERIALS, skirt  # noqa: E402

NAME = "DbbUndoSkirt"
POSE = "DbbUndoPose"
G9_GEOMETRY = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1"
BONES = [  # degrees; channels the preset sets, the test compares them after loading
    {"bone": "l_upperarm", "rotation": [5.0, -10.0, -40.0]},
    {"bone": "r_upperarm", "rotation": [-5.0, 10.0, 40.0]},
    {"bone": "spine2", "rotation": [12.0, 0.0, 3.0]},
    {"bone": "l_thigh", "rotation": [-20.0, 0.0, 6.0]},
    {"bone": "head", "rotation": [8.0, 15.0, 0.0]},
]


def unix(path):
    return path.replace("\\", "/")


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "undo-job"))
    content = os.path.join(out, "content")
    pkg, cloth_pkg = os.path.join(out, "pkg"), os.path.join(out, "pkg-cloth")
    duf = os.path.join(pkg, "clothing", NAME + ".duf")
    mesh = skirt()
    data, _ = dson.prop_duf(dson.file_url(duf), NAME, "DBB Undo Skirt", mesh, MATERIALS)
    dson.write_dson(duf, data)
    pose_path = os.path.join(content, "People", "DazBlenderBridge", POSE + ".duf")
    dson.write_dson(pose_path, dson.pose_duf(dson.file_url(pose_path), BONES))
    clothing = {"type": "clothing", "path": unix(duf), "content_dir": unix(content), "name": NAME,
                "target_geometry_url": G9_GEOMETRY, "target_label": "Genesis 9", "value": None,
                "projection": "figure", "saved_path": None}
    pose = {"type": "pose", "path": unix(pose_path), "content_dir": unix(content), "name": POSE,
            "target_geometry_url": None, "target_label": "Genesis 9", "value": None}
    package.write_package(pkg, package.new_manifest("blender_to_daz", "Blender", "5.3.0", "0.0.0-test",
                                                    assets=[pose, clothing]), {})
    package.write_package(cloth_pkg, package.new_manifest("blender_to_daz", "Blender", "5.3.0", "0.0.0-test",
                                                          assets=[clothing]), {})
    job = {"manifest": unix(os.path.join(pkg, "manifest.json")),
           "clothOnly": unix(os.path.join(cloth_pkg, "manifest.json")), "prop": unix(duf), "name": NAME,
           "vertex_count": len(mesh["vertices"]), "bones": BONES}
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
