# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12.2, Blender's end, on the generated cube figure: "Blender to Daz" saves into the package's first
existing content directory when the preference is empty, without a dialog.

Run: cargo xtask blender-run --version all tests/blender/test_content_dirs_synth.py
No Daz content and no Daz Studio; every folder is a temporary one. Checks:
  - the import keeps Manifest.content_dirs on the figure; with the preference empty the export starts from the first
    listed folder that exists (a missing one listed first), and the preference, once set, wins;
  - Send to Daz then writes the morph and the pose there without a dialog and sends the request; the report names the
    folder; the sidebar line says where it saves;
  - negative controls: a package without content_dirs (written before 12.2), or one whose folders are all missing,
    gives no content directory, so Send to Daz writes and sends nothing (it opens the dialog instead);
  - tests/blender/_ext.py refuses to write outside work/ and the temp folder.
"""

import importlib
import json
import os
import shutil
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import files_under  # noqa: E402
from dbb_format import package  # noqa: E402


def write_cube(folder, content_dirs):
    manifest, objects = synth.cube_figure_package()
    if content_dirs is not None:
        manifest["content_dirs"] = [d.replace("\\", "/") for d in content_dirs]
    package.write_package(folder, manifest, objects)


def import_cube(importer, folder):
    before = set(bpy.data.objects)
    importer.import_package(folder, bpy.context)
    return next(o for o in bpy.data.objects if o not in before and o.type == "MESH" and o.get("dbb_id") == "CubeFigure")


def make_active(mesh, key):
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = mesh
    mesh.select_set(True)
    if mesh.data.shape_keys is None or key not in mesh.data.shape_keys.key_blocks:
        kb = mesh.shape_key_add(name=key, from_mix=False)
        points = getattr(kb, "points", None) or kb.data
        points[8].co.z += 0.02
    mesh.active_shape_key_index = list(mesh.data.shape_keys.key_blocks).index(mesh.data.shape_keys.key_blocks[key])


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    work = tempfile.mkdtemp(prefix="dbb-content-")
    try:
        lib_a, lib_b, missing = (os.path.join(work, n) for n in ("Library A", "Library B", "missing"))
        os.makedirs(lib_a)
        os.makedirs(lib_b)
        os.environ["ROPEWAY_MAILBOX"] = os.path.join(work, "mailbox")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        addon = importlib.import_module(_ext.MODULE + ".daz")
        mb = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox")
        prefs = bpy.context.preferences.addons[_ext.MODULE].preferences
        prefs.content_dir = ""
        root = mb.default_root()

        def waiting():
            """What was sent, set aside for Load from Blender: no Daz listens (rule M20)."""
            folder = os.path.join(root, "unsent", "daz")
            return [os.path.join(folder, n) for n in os.listdir(folder)] if os.path.isdir(folder) else []

        # the guard every test gets from _ext.install(): nothing outside work/ and the temp folder
        exporter = importlib.import_module(_ext.MODULE + ".exporter")
        probe = os.path.join(_ext.ROOT, "guard-probe")
        try:
            exporter.write_export([(os.path.join(probe, "x.png"), b"x")], synth.blender_to_daz_manifest(), probe)
            refused = False
        except RuntimeError as e:
            refused = "refuses to write outside" in str(e)
        checks["writes_outside_work_refused"] = refused and not os.path.exists(probe)

        # a package that lists a missing folder, then two that exist
        pkg = os.path.join(work, "pkg")
        write_cube(pkg, [missing, lib_a, lib_b])
        mesh = import_cube(importer, pkg)
        checks["content_dirs_kept"] = json.loads(mesh.get("dbb_content_dirs") or "null") == \
            [d.replace("\\", "/") for d in (missing, lib_a, lib_b)]
        d = addon.export_defaults(bpy.context, mesh, prefs)
        info["defaults"] = {"content_dir": d["content_dir"], "from": d["content_from"]}
        checks["first_existing_listed"] = d["content_from"] == "package" \
            and os.path.normcase(d["content_dir"]) == os.path.normcase(lib_a.replace("\\", "/"))
        prefs.content_dir = lib_b
        d = addon.export_defaults(bpy.context, mesh, prefs)
        checks["preference_wins"] = d["content_from"] == "preferences" and d["content_dir"] == lib_b
        prefs.content_dir = ""

        # Send to Daz: no dialog, saved into Library A, the request waits for Daz
        make_active(mesh, "Lift")
        checks["sidebar_says_where"] = os.path.normcase(addon._send_target(bpy.context, prefs) or "") \
            == os.path.normcase(lib_a.replace("\\", "/"))
        r = bpy.ops.export_scene.dbb_send_to_daz()
        sent = waiting()
        req = mb.read_message(sent[0], "Request") if sent else None
        written = files_under(lib_a)
        info["send"] = {"result": sorted(r), "library_a": written, "library_b": files_under(lib_b),
                        "request": req and req["manifest"], "remembered": prefs.content_dir}
        checks["sent_without_dialog"] = r == {"FINISHED"} and len(sent) == 1 and any(f.endswith(".dsf") for f in written) \
            and any(f.endswith(".duf") for f in written) and files_under(lib_b) == []
        assets = []
        if req:
            with open(req["manifest"], encoding="utf-8") as f:
                assets = json.load(f)["assets"]
        in_a = os.path.normcase(lib_a) + os.sep
        checks["assets_in_first_existing"] = bool(assets) and all(
            os.path.normcase(os.path.abspath(a["path"])).startswith(in_a) for a in assets)
        checks["one_click_leaves_the_preference"] = prefs.content_dir == ""

        # negative controls: no content_dirs (an older package) or none existing -> nothing written, nothing sent
        for case, dirs in (("absent", None), ("all_missing", [missing])):
            prefs.content_dir = ""
            for p in waiting():
                os.remove(p)
            folder = os.path.join(work, "pkg-" + case)
            write_cube(folder, dirs)
            other = import_cube(importer, folder)
            d = addon.export_defaults(bpy.context, other, prefs)
            make_active(other, "Lift")
            before = (files_under(lib_a), files_under(lib_b))
            try:
                r = bpy.ops.export_scene.dbb_send_to_daz()
            except RuntimeError as e:  # the dialog cannot open in background Blender
                r = {"error: " + str(e).strip()}
            info[case] = {"defaults": [d["content_dir"], d["content_from"]], "result": sorted(r),
                          "sidebar": addon._send_target(bpy.context, prefs)}
            checks[f"{case}_writes_nothing"] = d["content_dir"] == "" and d["content_from"] == "" \
                and waiting() == [] and (files_under(lib_a), files_under(lib_b)) == before \
                and not os.path.exists(os.path.join(folder, "to-daz")) and prefs.content_dir == "" \
                and addon._send_target(bpy.context, prefs) == ""
    finally:
        shutil.rmtree(work, ignore_errors=True)
    _ext.finish(args, checks, info)


main()
