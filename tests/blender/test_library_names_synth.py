# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 131 on generated data: what "Blender to Daz" saves in a content directory (morphs, poses, shapes,
clothing, props) replaces only what the same figure or prop of the same project saved there. Another project's file stays
as it is, to the byte, and the new one gets a number, which is said once; what a package that waits for Daz Studio needs
stays too. Where a package goes that Daz Studio's scene goes on reading.

Run: cargo xtask blender-run --version all tests/blender/test_library_names_synth.py
No Daz content involved (crates/dbb-synth); the library is a temporary folder.
"""

import importlib
import os
import re
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import dson, package  # noqa: E402

KEY = "Lift"


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def files_under(folder):
    """{path: content} of what is under `folder`, without the second each file was written in."""
    out = {}
    for d, _, names in os.walk(folder):
        for n in names:
            path = os.path.join(d, n)
            with open(path, "rb") as f:
                out[os.path.relpath(path, folder).replace("\\", "/")] = re.sub(rb'"modified":"[^"]*"', b"", f.read())
    return out


def project(src):
    """A new project with the figure from Daz: (mesh, armature)."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    report = _ext.install().import_package(src, bpy.context)
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    key = mesh.shape_key_add(name=KEY, from_mix=False)
    key.points[8].co.z += 0.02
    arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
    arm.data.pose_position = "REST"
    bpy.context.view_layer.update()
    return mesh, arm


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory() as tmp:
        src, lib = os.path.join(tmp, "from-daz"), os.path.join(tmp, "library")
        package.write_package(src, *synth.cube_figure_package())
        os.makedirs(lib)
        count = iter(range(100))

        def send(mesh, arm, **options):
            """Everything that is saved: ({kind: the name in the library}, warnings about names)."""
            exporter, clothing, props = (module(n) for n in ("exporter", "clothing", "props"))
            folder = os.path.join(tmp, f"pkg-{next(count)}")
            r = exporter.export_to_daz(bpy.context, mesh, lib, folder, shape_keys=[KEY], **options)
            got = {a["type"]: os.path.basename(a["path"]) for a in r["assets"]}
            warnings = list(r["warnings"])
            for what, obj in (("clothing", bpy.data.objects["Skirt"]), ("prop", bpy.data.objects["Crate"])):
                more = (clothing.export_clothing(bpy.context, obj, arm, lib, folder + what) if what == "clothing" else
                        props.export_props(bpy.context, [obj], lib, folder + what, save_asset=True))
                (asset,) = more["assets"]
                got[what] = os.path.basename(asset["saved_path"])
                warnings += more["warnings"]
            return got, [w for w in warnings if "library" in w]

        def meshes():
            for name in ("Skirt", "Crate"):
                _props.block(name, (0.1, 0.1, 0.1), (), (0,) * 6)

        first = {"morph": "Lift.dsf", "pose": "Cube_Figure_pose.duf", "clothing": "Skirt.duf", "prop": "Crate.duf"}
        second = {k: v.replace(".", "_2.") for k, v in first.items()}
        mesh, arm = project(src)
        meshes()
        got = send(mesh, arm)
        info["first"] = got
        checks["plain_names"] = got == (first, [])
        saved = files_under(lib)
        checks["signed"] = {module("exporter").signer(os.path.join(lib, p)) for p in saved if "Props" not in p} == {
            module("sent").owner(arm)}

        # the same figure again, also from the .blend opened again: its own files are written over, without a word
        blend = os.path.join(tmp, "one.blend")
        names = mesh.name, arm.name
        bpy.ops.wm.save_as_mainfile(filepath=blend)
        bpy.ops.wm.open_mainfile(filepath=blend)
        mesh, arm = (bpy.data.objects[n] for n in names)
        mesh.data.shape_keys.key_blocks[KEY].points[8].co.z += 0.02
        got = send(mesh, arm)
        now = files_under(lib)
        info["again"] = got
        checks["its_own_are_replaced"] = got == (first, []) and sorted(now) == sorted(saved) and [
            p for p in now if now[p] != saved[p]] == [p for p in now if p.endswith("Lift.dsf")]

        # another project, with things of the same names
        mesh, arm = project(src)
        meshes()
        got = send(mesh, arm)
        info["other_project"] = got
        checks["others_stay_to_the_byte"] = {p: b for p, b in files_under(lib).items() if p in now} == now
        checks["another_name"] = got[0] == second and len(got[1]) == 4 and any(
            w == "Shape key 'Lift': Daz's library has Lift from another figure or project, which stays as it is; this one is "
                 "saved as Lift_2" for w in got[1])
        say = module("language").chinese
        checks["said_in_chinese"] = all("内容库" in say(w) and "Daz's library" not in say(w) for w in got[1])
        data = dson.read_dson(next(os.path.join(lib, p) for p in files_under(lib) if p.endswith("/Lift_2.dsf")))
        checks["named_so_in_daz"] = data["modifier_library"][0]["name"] == "Lift_2"
        got = send(mesh, arm)
        checks["said_once"] = got == (second, [])
        # Daz Studio has it under that name, also when the first one is gone
        for p in now:
            os.remove(os.path.join(lib, p))
        got = send(mesh, arm)
        info["the_first_gone"] = got
        checks["keeps_the_name_daz_has"] = got[0]["morph"] == "Lift_2.dsf" and got[1] == []

        # a copy of a figure or a prop is another one
        sent = module("sent")
        copy = arm.copy()
        ids = [sent.owner(arm), sent.owner(copy), sent.owner(arm)]
        checks["a_copy_is_another"] = ids[0] == ids[2] != ids[1]
        was = arm.name
        arm.name = "Renamed"
        checks["renamed_is_the_same"] = sent.owner(arm) == ids[0]
        # with a copy beside it that has not got its own yet: the number Blender gave the copy tells them apart
        again = arm.copy()
        arm.name = "Renamed to something longer than the copy"
        info["copies"] = again.name, sent.is_copy(again), sent.is_copy(arm)
        checks["the_copy_is_the_one_with_the_number"] = sent.is_copy(again) and not sent.is_copy(arm)
        numbered = _props.block("Box.001", (0.1, 0.1, 0.1), (), (0,) * 6)
        sent.owner(numbered)
        twin = numbered.copy()  # Box.002
        numbered.name = "Renamed too, and longer"
        checks["also_when_it_had_one_itself"] = sent.is_copy(twin) and not sent.is_copy(numbered)
        arm.name = was
        # two props saved at once, when the library has the first one's name from somebody else
        shelf = os.path.join(tmp, "shelf")
        os.makedirs(shelf)
        props = module("props")
        _props.block("Mug", (0.1, 0.1, 0.1), (), (0,) * 6)
        props.export_props(bpy.context, [bpy.data.objects["Mug"]], shelf, os.path.join(tmp, "mug"), save_asset=True)
        bpy.data.objects["Mug"].name = "Old mug"
        for name in ("Mug", "Mug_2"):
            _props.block(name, (0.1, 0.1, 0.1), (), (0,) * 6)
        r = props.export_props(bpy.context, [bpy.data.objects[n] for n in ("Mug", "Mug_2")], shelf,
                               os.path.join(tmp, "mugs"), save_asset=True)
        saved_as = {a["target_label"]: os.path.basename(a["saved_path"]) for a in r["assets"]}
        info["mugs"] = saved_as, sorted(files_under(shelf)), r["warnings"]
        checks["each_prop_has_a_file"] = saved_as == {"Mug": "Mug_2.duf", "Mug_2": "Mug_2_2.duf"} and len(
            files_under(shelf)) == 3
        checks["said_of_the_one_in_the_way"] = [w for w in r["warnings"] if "library" in w] == [
            "Mug: Daz's library has Mug from another figure or project, which stays as it is; this one is saved as Mug_2"]
        # the file is saved: its figure keeps the id (the import gave it, so the first save has it)
        mesh, arm = project(src)
        checks["given_by_the_import"] = arm.get(sent.OWNER, "").endswith(" " + was)

        # linked from another file (plan item 156): one of this file's with the same name is another one, and one that was
        # never sent there is the same one each time, by its file and its name
        stock = os.path.join(tmp, "stock.blend")
        mesh, arm = project(src)
        _props.block("Barrel", (0.1, 0.1, 0.1), (), (0,) * 6)
        names, theirs = (mesh.name, arm.name), sent.owner(arm)
        bpy.ops.wm.save_as_mainfile(filepath=stock)
        for order in ("linked last", "linked first"):
            if order == "linked last":
                mesh, arm = project(src)
            else:
                bpy.ops.wm.read_factory_settings(use_empty=True)
                _ext.install()
            with bpy.data.libraries.load(stock, link=True) as (_there, here):
                here.objects = [*names, "Barrel"]
            linked = here.objects[1]
            if order == "linked first":
                report = _ext.install().import_package(src, bpy.context)
                arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
                arm.name = names[1]
            sent = module("sent")
            was = sent.owner(arm)
            info[order] = [(o.name, o.library is not None, str(o.get(sent.OWNER))) for o in (arm, linked)]
            checks[f"one_of_the_same_name_{order}"] = arm.name == linked.name and was != theirs and \
                [sent.owner(o) for o in (arm, linked, arm)] == [was, theirs, was] and not sent.is_copy(arm)
        barrel = here.objects[2]
        bpy.context.scene.collection.objects.link(barrel)
        shelf = os.path.join(tmp, "shelf 2")
        os.makedirs(shelf)
        sends = [module("props").export_props(bpy.context, [barrel], shelf, os.path.join(tmp, f"barrel {i}"),
                                              save_asset=True) for i in range(2)]
        ids = {a["owner"] for r in sends for a in r["assets"]}
        info["barrel"] = sorted(ids), sorted(files_under(shelf)), [r["warnings"] for r in sends]
        checks["a_linked_prop_is_the_same_one"] = len(ids) == 1 and len(files_under(shelf)) == 1 and \
            {module("exporter").signer(os.path.join(shelf, p)) for p in files_under(shelf)} == ids
        bpy.context.scene.collection.objects.unlink(barrel)
        mesh, arm = project(src)

        # what a waiting package needs stays: an animation does not write over its pose
        exporter = module("exporter")
        r = exporter.export_to_daz(bpy.context, mesh, lib, os.path.join(tmp, "pose"), pose_name="Walk")
        pose = os.path.normcase(os.path.normpath(r["assets"][-1]["path"]))
        names = []
        for animation, waiting in ((False, {pose: "pose"}), (True, {pose: "pose"}), (True, {})):
            files, manifest = exporter.plan_export(bpy.context, mesh, lib, os.path.join(tmp, "pose2"), pose_name="Walk",
                                                   animation=animation, frame_start=1, frame_end=3, waiting=waiting)
            names.append(manifest["assets"][-1]["name"])
        info["waiting"] = names
        checks["what_waits_keeps_its_pose"] = names == ["Walk", "Walk_2", "Walk"]

        # where a package goes that Daz Studio's scene goes on reading
        link = module("link")
        unsaved = link.lasting_root()
        moved = os.environ.pop("ROPEWAY_MAILBOX")
        documents = link.lasting_root()
        os.environ["ROPEWAY_MAILBOX"] = moved
        bpy.ops.wm.save_as_mainfile(filepath=blend)
        info["places"] = unsaved, documents, module("daz").props_package_dir()
        checks["not_in_the_temp_folder"] = unsaved == link.package_root() and not _ext.may_write(documents) and \
            os.path.isdir(os.path.dirname(os.path.dirname(documents))) and documents.endswith(
                os.path.join("Ropeway", "to-daz"))
        checks["beside_the_blend"] = module("daz").props_package_dir() == os.path.join(tmp, "to-daz", "props")
        bpy.ops.wm.read_factory_settings(use_empty=True)  # lets go of the .blend's folder
    _ext.finish(args, checks, info)


main()
