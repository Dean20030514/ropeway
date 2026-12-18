# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Write the inputs of tests/daz/probe_load.dsa: Genesis 9 morphs (.dsf) and a pose preset (.duf) made by
dbb_format.dson in a temporary content folder under work/ (never mapped in Daz), loader variants, and job.json for
cargo xtask daz-run.

Run: python -I tests/daz/make_load_probe.py <daz_to_blender package with Genesis9> <out folder under work/>
"""

import copy
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))
from dbb_format import dson, package  # noqa: E402

DELTA = [0.5, 1.0, -0.25]


def file_url(path):
    """Absolute file path as Daz logs it for files outside content directories: /C:/... (URL-encoded)."""
    return dson.quote("/" + os.path.abspath(path).replace("\\", "/"))


def main():
    pkg_dir, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    tag = sys.argv[3] if len(sys.argv) > 3 else "A"
    g9 = package.read_package(pkg_dir).objects["Genesis9"]
    content = os.path.join(out, "content")
    url = g9["source"]["geometry_url"]
    n = g9["source"]["vertex_count"]
    deltas = [[i] + DELTA for i in range(0, n, 50)]  # every 50th vertex

    def morph(name):
        path, asset_id = dson.morph_asset_location(content, url, name)
        data = dson.morph_dsf(asset_id, url, name, name, "/Morphs/DazBlenderBridge", n, deltas)
        return path, data

    variants = []
    # A: the morph file itself, its scene instance attached to the selected node
    path, data = morph(f"dbbProbe{tag}A")
    data["scene"]["modifiers"][0]["parent"] = "name://@selection:"
    dson.write_dson(path, data)
    variants.append({"variant": "A instance parent in the .dsf", "morph": f"dbbProbe{tag}A", "open": path})
    # B: the morph file as Daz writes its own; a loader .duf outside the content folder references it by file URL
    for suffix, type_ in (("B1", "scene_subset"), ("B2", "preset_properties")):
        name = f"dbbProbe{tag}{suffix}"
        path, data = morph(name)
        dson.write_dson(path, data)
        loader = os.path.join(out, "loaders", name + ".duf")
        dson.write_dson(loader, {
            "file_version": dson.DUF_FILE_VERSION,
            "asset_info": {"id": file_url(loader), "type": type_, "contributor": {"author": "DazBlenderBridge"}},
            "scene": {"modifiers": [{"id": name + "-1", "url": file_url(path) + "#" + name,
                                     "parent": "name://@selection:"}]},
        })
        variants.append({"variant": f"{suffix} loader .duf ({type_}) with file URL", "morph": name, "open": loader})

    pose_path = os.path.join(content, "People", "Genesis 9", "Poses", "DazBlenderBridge", "dbbProbePose.duf")
    bones = [
        {"bone": "spine2", "rotation": [5.0, -3.0, 2.0]},
        {"bone": "head", "rotation": [-4.0, 6.0, 0.0]},
        {"bone": "hip", "rotation": [0.0, 0.0, 0.0], "translation": [1.0, -2.0, 0.5]},
        {"bone": "l_eye", "rotation": [0.0, 1.0, 0.0]},
    ]
    dson.write_dson(pose_path, dson.pose_duf(dson.content_asset_id(content, pose_path), bones))
    # the B1 morph again with every delta doubled, for the reload check (the probe copies it over the original)
    name = variants[1]["morph"]
    path, data = morph(name)
    for d in data["modifier_library"][0]["morph"]["deltas"]["values"]:
        d[1:] = [2 * x for x in d[1:]]
    new_file = os.path.join(out, "reload", name + ".dsf")
    dson.write_dson(new_file, data)
    job = {"content": content.replace("\\", "/"), "variants": copy.deepcopy(variants),
           "duf": pose_path.replace("\\", "/"), "delta": DELTA, "pose": bones,
           "reload": {"dsf": path.replace("\\", "/"), "newFile": new_file.replace("\\", "/")}}
    for v in job["variants"]:
        v["open"] = v["open"].replace("\\", "/")
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(json.dumps({"variants": [v["variant"] for v in variants], "deltas": len(deltas)}))


main()
