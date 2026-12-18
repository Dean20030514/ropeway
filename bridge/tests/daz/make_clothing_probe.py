# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write the inputs of tests/daz/probe_clothing.dsa (plan item 8.4): a generated skirt (no Daz content) as a static
prop `.duf` (dbb_format.dson.prop_duf), the same with bare materials, and as an OBJ, plus job.json.

Run: python -I tests/daz/make_clothing_probe.py work/clothing-probe
"""

import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbb_format import dson  # noqa: E402

SEGMENTS = 32
RINGS = 12  # rows of faces; the last row is the hem


def skirt():
    """A flared tube around Genesis 9's hips (Daz cm, Y up): two face groups, two materials, a UV seam."""
    verts = []
    for r in range(RINGS + 1):
        t = r / RINGS
        y = 104.0 - 42.0 * t
        rx, rz = 16.5 + 8.0 * t, 13.0 + 9.0 * t
        for s in range(SEGMENTS):
            a = 2 * math.pi * s / SEGMENTS
            verts.append([rx * math.sin(a), y, rz * math.cos(a) + 0.5])
    faces, groups, mats, uv_faces = [], [], [], []
    coords = [[s / SEGMENTS, 1.0 - r / RINGS] for r in range(RINGS + 1) for s in range(SEGMENTS + 1)]
    for r in range(RINGS):
        for s in range(SEGMENTS):
            s1 = (s + 1) % SEGMENTS
            faces.append([r * SEGMENTS + s, (r + 1) * SEGMENTS + s, (r + 1) * SEGMENTS + s1, r * SEGMENTS + s1])
            # the seam: the last column takes UV column SEGMENTS, not 0
            c = SEGMENTS + 1
            uv_faces.append([r * c + s, (r + 1) * c + s, (r + 1) * c + s + 1, r * c + s + 1])
            hem = r == RINGS - 1
            groups.append(1 if hem else 0)
            mats.append(1 if hem else 0)
    return {"vertices": verts, "faces": faces, "face_groups": ["Skirt", "Hem"], "face_group_indices": groups,
            "face_materials": mats, "uv": {"name": "Blender UVs", "coords": coords, "face_indices": uv_faces}}


MATERIALS = [
    ("Fabric", dson.uber_channels(base_color=(0.1, 0.2, 0.6), roughness=0.7)),
    ("Trim", dson.uber_channels(base_color=(0.6, 0.1, 0.1), roughness=0.3, metallic=0.2, specular=0.4,
                                alpha=0.9)),
]


def obj_text(mesh, mat_names):
    lines = ["# DazBlenderBridge probe skirt, centimetres, Y up", "o DbbObjSkirt"]
    lines += ["v %.6f %.6f %.6f" % tuple(v) for v in mesh["vertices"]]
    lines += ["vt %.6f %.6f" % tuple(c) for c in mesh["uv"]["coords"]]
    group = mat = None
    for f, fu, g, m in zip(mesh["faces"], mesh["uv"]["face_indices"], mesh["face_group_indices"],
                           mesh["face_materials"]):
        if g != group:
            group = g
            lines.append("g " + mesh["face_groups"][g])
        if m != mat:
            mat = m
            lines.append("usemtl " + mat_names[m])
        lines.append("f " + " ".join(f"{v + 1}/{u + 1}" for v, u in zip(f, fu)))
    return "\n".join(lines) + "\n"


def main():
    out = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "clothing-probe"))
    os.makedirs(out, exist_ok=True)
    mesh = skirt()
    files = {}
    for key, mats in (("full", MATERIALS), ("bare", [(n, {}) for n, _ in MATERIALS])):
        name = "DbbProbeSkirt" if key == "full" else "DbbProbeSkirtBare"
        path = os.path.join(out, name + ".duf")
        data, _ = dson.prop_duf(dson.file_url(path), name, name.replace("Dbb", "DBB "), mesh, mats)
        dson.write_dson(path, data)
        files[key] = path.replace("\\", "/")
    obj = os.path.join(out, "DbbObjSkirt.obj")
    with open(obj, "w", encoding="ascii", newline="\n") as f:
        f.write(obj_text(mesh, [n for n, _ in MATERIALS]))
    job = {"duf": files["full"], "bare": files["bare"], "obj": obj.replace("\\", "/"),
           "vertices": mesh["vertices"][:5] + mesh["vertices"][-2:], "vertex_count": len(mesh["vertices"]),
           "face_count": len(mesh["faces"]), "first_faces": mesh["faces"][:3],
           "uv_count": len(mesh["uv"]["coords"]),
           "template": "/data/DAZ 3D/Genesis 9/Base/Tools/Projection Templates/G9 Dress Loose/G9LooseDressTemplate.dsf",
           "content": os.path.join(out, "content").replace("\\", "/")}
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
