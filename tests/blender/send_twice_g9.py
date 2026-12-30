# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 147, live, step 1 of 2: a garment made in Blender goes to Daz Studio twice, by the sidebar's button.

On a posed Genesis 9 as Daz Studio exported it: Send to Daz opens the dialog, whose OK is refused as the figure is posed;
Send at Rest Pose sends it. Then the garment is made a tenth wider and Send to Daz clicked again: no dialog, and it goes at
the rest pose once more. Each package has a folder of its own here, for step 2, which loads them one after the other.

Run: cargo xtask blender-run --version all tests/blender/send_twice_g9.py --
         --src work/daz-runs/<SendDialog run>/a/whole --out work/sent-twice
Writes <out>/<tag>/ (52 or 53) and <out>/job.json for tests/daz/sent_twice.dsa. The mailbox is blender-run's own.
"""

import importlib
import json
import os
import shutil
import sys

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from _layout import dialog_of  # noqa: E402
from make_clothing_g9 import GARMENTS, WORK, body_points, make_garment  # noqa: E402


def main():
    args = _ext.script_args()
    out_root = os.path.abspath(args["out"])
    tag = "%d%d" % bpy.app.version[:2]
    out = os.path.join(out_root, tag)
    if os.path.commonpath([out, WORK]) != WORK:
        raise RuntimeError(f"--out must be under {WORK}")
    shutil.rmtree(out, ignore_errors=True)
    content = os.path.join(out, "content")
    os.makedirs(content)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    daz, link = (importlib.import_module(f"{_ext.MODULE}.{n}") for n in ("daz", "link"))
    bpy.context.preferences.addons[_ext.MODULE].preferences.content_dir = content
    report = importer.import_package(os.path.abspath(args["src"]), bpy.context)
    figure = bpy.data.objects[report["objects"]["Genesis9"]["object"]]
    top = GARMENTS[0]
    obj, _axis = make_garment(top, body_points(figure, top["legs"]), figure)
    for o in bpy.context.selected_objects:
        o.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    dialogs, manifests, said = [], [], []
    real = daz._run

    def run(op, export, *how, **values):
        if how[0] != "INVOKE_DEFAULT":
            return real(op, export, *how, **values)
        # the dialog, with OK as a user leaves it but for the kind of clothing
        dialogs.append(len(manifests))
        _cls, d = dialog_of(daz.DBB_OT_export_clothing, content_type=top["content_type"])
        return real(op, export, "EXEC_DEFAULT", kind=d.kind, content_type=d.content_type, content_dir=d.content_dir,
                    figure=d.figure, package_dir=d.package_dir)

    def click(name):
        """What the button `name` of the sidebar wrote, None when it was refused."""
        folder = os.path.join(out, f"sent-{len(manifests) + 1}")
        figure["dbb_package"] = folder
        try:
            getattr(bpy.ops.export_scene, name)()
        except RuntimeError as e:
            said.append(str(e).strip())
            return
        manifests.append(os.path.join(folder, "to-daz", "manifest.json"))
        with open(manifests[-1], encoding="utf-8") as f:
            said.append([{k: a.get(k) for k in ("type", "name", "content_type", "saved_path")} for a in json.load(f)["assets"]])

    daz._run = run
    try:
        click("dbb_send_to_daz")
        offered = link.at_rest() is not None
        click("dbb_clothing_at_rest")
        for v in obj.data.vertices:
            v.co.x *= 1.1
        click("dbb_send_to_daz")
    finally:
        daz._run = real
    info = {"dialogs": dialogs, "said": said}
    checks = {"asked_once_and_refused": dialogs == [0] and offered and "is posed" in str(said[0]),
              "sent_twice": len(manifests) == 2 and said[1] == said[2] and said[1][0]["content_type"] == top["content_type"],
              "the_pose_is_there": figure.find_armature().data.pose_position == "POSE"}
    job = {"root": out_root.replace("\\", "/"), "name": said[1][0]["name"], "sent": {}}
    with open(os.path.join(out, "sent.json"), "w", encoding="ascii") as f:
        json.dump([m.replace("\\", "/") for m in manifests], f)
    for t in sorted(os.listdir(out_root)):
        if os.path.isfile(os.path.join(out_root, t, "sent.json")):
            with open(os.path.join(out_root, t, "sent.json"), encoding="ascii") as f:
                job["sent"][t] = json.load(f)
    with open(os.path.join(out_root, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    _ext.finish(args, checks, info)


main()
