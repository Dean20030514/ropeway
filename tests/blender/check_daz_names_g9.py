# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 142 acceptance: Genesis 9 with every expression slider goes back to Daz Studio without them.

--run <run folder of tests/daz/sliders_g9.dsa in mode "export">: imports pkg-sliders and clicks Send to Daz. No morph
goes: not one of the figure's own, though many have a '-' or a space in their names, which files of ours cannot have. Then
one of those is turned up to 1 and a new shape key is sculpted: exactly that one goes, and nothing the second time.
Negative control: with the comparison from before, by our file name alone, Daz's own morphs would go.

Run: cargo xtask blender-run --version all tests/blender/check_daz_names_g9.py -- --run work/daz-runs/<export run>
Works on the user's own Daz content as Daz sent it: only names and numbers are printed.
"""

import importlib
import json
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402

args = _ext.script_args()
RUN = os.path.abspath(args["run"])
NEW = "Bump"

checks, info = {}, {}
importer = _ext.install()
exporter, daz, link = (importlib.import_module(f"{_ext.MODULE}.{n}") for n in ("exporter", "daz", "link"))


def click(mesh):
    """Send to Daz clicked with `mesh` active: the names of the morphs in the package."""
    sent, said, real = [], [], (link.send_to_daz, daz._say)

    def send(_root, manifest, **_k):
        with open(manifest, encoding="utf-8") as f:
            sent.append(json.load(f)["assets"])
        return "pending", "It waits."
    link.send_to_daz = send
    daz._say = lambda _op, level, text, _warnings=(): said.append(f"{level}: {text}"[:200])
    bpy.context.view_layer.objects.active = mesh
    try:
        bpy.ops.export_scene.dbb_send_to_daz()
    finally:
        link.send_to_daz, daz._say = real
    info.setdefault("said", []).append(said)
    return [a["name"] for a in sent[0] if a["type"] == "morph"] if sent else None


with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as content:
    importer.import_package(os.path.join(RUN, "pkg-sliders"), bpy.context)
    bpy.context.preferences.addons[_ext.MODULE].preferences.content_dir = content
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name") == "Genesis9")
    keys = mesh.data.shape_keys.key_blocks
    own = exporter.daz_morph_names(mesh)
    odd = sorted(n for n in own if exporter.safe_name(n) != n and n in keys and exporter.moves(mesh, n))
    info["daz_morphs"], info["with_other_characters"], info["some"] = len(own), len(odd), odd[:4]
    checks["there_are_such_names"] = len(odd) > 10
    mesh.active_shape_key_index = 0
    checks["none_of_daz_goes"] = click(mesh) == []
    keys[odd[0]].value = 1.0
    key = mesh.shape_key_add(name=NEW, from_mix=False)
    for i in range(50):
        key.points[i].co.z += 0.01
    mesh.active_shape_key_index = 0
    checks["just_the_new_one_goes"] = click(mesh) == [NEW]
    of_daz = exporter.of_daz
    exporter.of_daz = lambda name, names: exporter.safe_name(name) in names
    try:
        before = exporter.sendable_keys(mesh)
    finally:
        exporter.of_daz = of_daz
    info["would_have_gone"] = len(before)
    checks["before_they_went"] = set(odd) <= set(before)
_ext.finish(args, checks, info)
