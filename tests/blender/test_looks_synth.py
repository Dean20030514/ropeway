# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 100: a figure sent again gives its materials to the one in the scene (looks.py, resend.py).

Run: cargo xtask blender-run --version all tests/blender/test_looks_synth.py
On generated data (the cube figure with its shirt, shell, geograft and hair; pictures in a "library" and in the package):
  1. changed in Daz only: the material becomes what an import of the package makes, in place: the same data-block, name
     and users, no picture loaded twice; on the figure and on everything it wears;
  2. changed in Blender only, or not at all: nothing happens and nothing is said;
  3. changed in both: it stays and is named. What counts as an edit, and what does not (moved nodes, a renamed node or
     material, a file saved, packed and opened again);
  4. a slot with another material, a material linked from another file, clothing that is not there;
  5. a picture in the package: by its contents, not its name;
  6. a figure from before (no record): compared with the package it came in, and left alone without that;
  7. shape and materials together, what the request answers, and one undo step for all of it.
"""

import importlib
import os
import shutil
import sys
import tempfile
import traceback

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

COLOURS = {("CubeFigure", 0): [0.1, 0.2, 0.7], ("CubeFigure", 1): [0.7, 0.1, 0.1], ("CubeShirt", 0): [0.9, 0.8, 0.1],
           ("CubePaint", 0): [0.3, 0.9, 0.3], ("CubeCap", 0): [0.1, 0.5, 0.9], ("CubeHair", 0): [0.9, 0.9, 0.2]}


def module(name):
    return importlib.import_module(_ext.MODULE + "." + name)


def picture(path, value):
    img = bpy.data.images.new("made", 8, 8)
    img.pixels = [value, value, value, 1.0] * 64
    img.file_format = "PNG"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img.save(filepath=path)
    bpy.data.images.remove(img)
    return path.replace("\\", "/")


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-looks-")
    library = os.path.join(tmp, "library")
    skin = picture(os.path.join(library, "skin.png"), 0.5)
    count = [0]

    def write(colours=(), layered=None, grown=0.0, folder=None):
        """A package of the figure, its materials with `colours` ((object id, index) -> a colour)."""
        manifest, objects = synth.cube_figure_package(graft=True, shell=True, hair=True, shirt=True, sliders=True)
        count[0] += 1
        folder = folder or os.path.join(tmp, f"package-{count[0]}")
        objects["CubeFigure"]["materials"][0]["properties"]["Base Color"]["image"] = skin
        if layered is not None:
            picture(os.path.join(folder, "textures", "layered.png"), layered)
            objects["CubeShirt"]["materials"][0]["properties"]["Base Color"]["image"] = "textures/layered.png"
        for (oid, i), c in dict(colours).items():
            objects[oid]["materials"][i]["properties"].setdefault("Base Color", {"image": None})["value"] = c
        if grown:
            for v in objects["CubeFigure"]["mesh"]["vertices"]:
                v[1] += grown
        package.write_package(folder, manifest, objects)
        synth.write_cube_hair(folder, objects)
        return folder

    def fresh():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        return _ext.install()

    def load(**options):
        importer = fresh()
        r = importer.import_package(write(**options), bpy.context)
        return importer, {k: bpy.data.objects[v["object"]] for k, v in r["objects"].items()}

    def update(importer, folder, **options):
        r = importer.import_package(folder, bpy.context, **{"update_materials": True, **options})
        r["warnings"] = [w for w in r["warnings"] if not w.startswith("texture not found: ")]  # the cap's, by design
        return r

    def changed(r):
        return next(o["updated"]["materials"]["updated"] for o in r["objects"].values() if o.get("updated"))

    def mat(objs, key):
        return objs[key[0]].data.materials[key[1]]

    def node(material, kind):
        return next(n for n in material.node_tree.nodes if n.bl_idname == kind)

    def bsdf(material):
        return node(material, "ShaderNodeBsdfPrincipled")

    def everywhere():  # 1
        importer, objs = load()
        looks = module("looks")
        mats = {k: mat(objs, k) for k in COLOURS}
        other = bpy.data.objects.new("Other", bpy.data.meshes.new("Other"))
        other.data.materials.append(mats["CubeFigure", 0])
        mats["CubeFigure", 1].name = "My Cap"
        names = {k: m.name for k, m in mats.items()}
        everything = lambda: (sorted(m.name for m in bpy.data.materials), sorted(i.name for i in bpy.data.images))  # noqa: E731
        before = everything()
        folder = write(COLOURS)
        r = update(importer, folder)
        info["everywhere"] = r["objects"], r["warnings"]
        checks["all_updated"] = sorted(changed(r)) == sorted(names.values()) and r["update"] == "materials"
        checks["in_place"] = everything() == before and other.data.materials[0] == mats["CubeFigure", 0] and all(
            mat(objs, k) == m and m.name == names[k] for k, m in mats.items())
        checks["nothing_said"] = r["warnings"] == []
        got = {k: looks.state(m) for k, m in mats.items()}
        new = importer.import_package(folder, bpy.context)
        new = {k: bpy.data.objects[v["object"]] for k, v in new["objects"].items()}
        checks["as_an_import_makes_them"] = all(looks.same(looks.state(mat(new, k)), got[k]) for k in COLOURS)
        r = update_selected(importer, folder, objs)  # none of its parts is missing, or taken for the other's
        checks["again_nothing_to_do"] = changed(r) == [] and r["warnings"] == []

    def update_selected(importer, folder, objs):
        """With a second figure of the same name in the scene, the selected one is updated."""
        for o in bpy.context.view_layer.objects:
            o.select_set(o == objs["CubeFigure"].parent)
        bpy.context.view_layer.objects.active = objs["CubeFigure"].parent
        return update(importer, folder)

    def left_alone():  # 2 and 3
        importer, objs = load()
        cap, body = mat(objs, ("CubeFigure", 1)), mat(objs, ("CubeFigure", 0))
        bsdf(cap).inputs["Roughness"].default_value = 0.123
        r = update(importer, write())
        checks["same_in_daz"] = changed(r) == [] and r["warnings"] == [] and \
            abs(bsdf(cap).inputs["Roughness"].default_value - 0.123) < 1e-6
        r = update(importer, write(COLOURS))
        info["both"] = r["warnings"]
        checks["edited_stays"] = cap.name not in changed(r) and body.name in changed(r) and \
            abs(bsdf(cap).inputs["Roughness"].default_value - 0.123) < 1e-6
        checks["edited_is_named"] = len(r["warnings"]) == 1 and "Cube Figure / Cap" in r["warnings"][0] and \
            "Skin" not in r["warnings"][0] and "stay" in r["warnings"][0]

    def edits():  # 3
        def value(m):
            bsdf(m).inputs["Roughness"].default_value += 0.01

        def cut(m):
            m.node_tree.links.remove(bsdf(m).inputs["Base Color"].links[0])

        def added(m):
            m.node_tree.nodes.new("ShaderNodeRGB")

        def between(m):
            n, link = m.node_tree.nodes.new("ShaderNodeGamma"), bsdf(m).inputs["Base Color"].links[0]
            m.node_tree.links.new(link.from_socket, n.inputs[0])
            m.node_tree.links.new(n.outputs[0], bsdf(m).inputs["Base Color"])

        def setting(m):
            node(m, "ShaderNodeTexImage").interpolation = "Closest"

        def mapping(m):
            node(m, "ShaderNodeTexImage").texture_mapping.scale[0] = 2.0

        def muted(m):
            bsdf(m).mute = True

        def replaced(m):
            node(m, "ShaderNodeTexImage").image = bpy.data.images.load(picture(os.path.join(library, "mine.png"), 0.9))

        def painted(m):
            node(m, "ShaderNodeTexImage").image.pixels[0] = 0.9

        def painted_packed(m):
            img = node(m, "ShaderNodeTexImage").image
            img.pixels = [0.1, 0.9, 0.3, 1.0] * 32 + [0.7, 0.2, 0.5, 1.0] * 32
            img.pack()

        def space(m):
            node(m, "ShaderNodeTexImage").image.colorspace_settings.name = "Non-Color"

        def keyed(m):
            bsdf(m).inputs["Roughness"].keyframe_insert("default_value", frame=1)

        def driven(m):
            bsdf(m).inputs["Roughness"].driver_add("default_value")

        def option(m):
            m.use_raytrace_refraction = not m.use_raytrace_refraction

        def moved(m):
            for n in m.node_tree.nodes:
                n.location.x += 100
                n.label = "mine"
                n.name = "My " + n.name
                n.select = True

        def renamed(m):
            m.name = "Body of mine"
            m.diffuse_color = (1, 0, 0, 1)
            m.pass_index = 3

        def packed(_m):
            bpy.ops.file.pack_all()

        kept, given = {}, {}
        for f in (value, cut, added, between, setting, mapping, muted, replaced, painted, painted_packed, space, keyed,
                  driven, option, moved, renamed, packed):
            importer, objs = load()
            m = mat(objs, ("CubeFigure", 0))
            f(m)
            r = update(importer, write({("CubeFigure", 0): [0.1, 0.2, 0.7]}))
            (given if m.name in changed(r) else kept)[f.__name__] = r["warnings"]
        info["edits"] = kept, given
        checks["edits_are_seen"] = sorted(kept) == sorted((
            "value", "cut", "added", "between", "setting", "mapping", "muted", "replaced", "painted", "painted_packed",
            "space", "keyed", "driven", "option")) and all(len(w) == 1 for w in kept.values())
        checks["tidying_is_no_edit"] = sorted(given) == ["moved", "packed", "renamed"] and not any(given.values())

    def reopened():  # 3
        importer, objs = load()
        names = {k: o.name for k, o in objs.items()}
        path = os.path.join(tmp, "deep", "scene.blend")
        os.makedirs(os.path.dirname(path))
        bpy.ops.wm.save_as_mainfile(filepath=path)
        bpy.ops.file.make_paths_relative()
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(tmp, "scene.blend"), relative_remap=True)
        bpy.ops.wm.open_mainfile(filepath=os.path.join(tmp, "scene.blend"))
        objs = {k: bpy.data.objects[n] for k, n in names.items()}
        checks["paths_are_relative"] = node(mat(objs, ("CubeFigure", 0)), "ShaderNodeTexImage").image.filepath[:2] == "//"
        images = len(bpy.data.images)
        r = update(importer, write(COLOURS))
        info["reopened"] = r["warnings"]
        checks["opened_again"] = len(changed(r)) == len(COLOURS) and not r["warnings"] and len(bpy.data.images) == images

    def others():  # 4
        importer, objs = load()
        objs["CubeFigure"].data.materials[1] = mine = bpy.data.materials.new("Mine")
        shirt = objs["CubeShirt"]
        mat(objs, ("CubeHair", 0)).name = "Shared"
        library_file = os.path.join(tmp, "hair.blend")
        bpy.data.libraries.write(library_file, {mat(objs, ("CubeHair", 0))}, fake_user=True)
        with bpy.data.libraries.load(library_file, link=True) as (_src, dst):
            dst.materials = ["Shared"]
        objs["CubeHair"].data.materials[0] = dst.materials[0]
        objs["CubeCap"].data.materials[0] = mat(objs, ("CubePaint", 0))  # of the figure too, but not the cap's
        mat(objs, ("CubePaint", 0))["dbb_material"] = "Point"
        bpy.data.objects.remove(shirt)
        r = update(importer, write(COLOURS))
        info["others"] = r["warnings"], changed(r)
        checks["another_material_stays"] = objs["CubeFigure"].data.materials[1] == mine and any(
            "another material" in w and "Cube Figure / Cap" in w and "Cube Cap / Point" in w for w in r["warnings"])
        checks["linked_stays"] = any("linked from another file" in w and "HairA" in w for w in r["warnings"])
        checks["missing_is_named"] = any("not in this scene" in w and "Shirt" in w for w in r["warnings"])
        checks["three_warnings"] = len(r["warnings"]) == 3 and changed(r) == ["Skin"]

    def layered():  # 5
        importer, objs = load(layered=0.25)
        m = mat(objs, ("CubeShirt", 0))
        img = node(m, "ShaderNodeTexImage").image
        r = update(importer, write(layered=0.25))
        checks["same_picture"] = changed(r) == [] and node(m, "ShaderNodeTexImage").image == img
        name = img.name
        r = update(importer, write(layered=0.75))
        now = node(m, "ShaderNodeTexImage").image
        checks["old_picture_gone"] = name not in [i.name for i in bpy.data.images if i != now]
        checks["other_picture"] = changed(r) == [m.name] and not r["warnings"] and abs(now.pixels[0] - 0.75) < 0.01
        # written into the folder of last time, over the picture that is in use
        r = update(importer, write(layered=0.5, folder=os.path.dirname(os.path.dirname(now.filepath))))
        now = node(m, "ShaderNodeTexImage").image
        checks["picture_written_over"] = changed(r) == [m.name] and abs(now.pixels[0] - 0.5) < 0.01

    def before():  # 6
        for case in ("untouched", "edited", "gone", "other_recipe"):
            importer, objs = load()
            for m in bpy.data.materials:
                del m["dbb_sent"]
            m = mat(objs, ("CubeFigure", 0))
            if case == "edited":
                bsdf(m).inputs["Roughness"].default_value += 0.01
            if case == "gone":
                shutil.rmtree(objs["CubeFigure"]["dbb_package"])
            if case == "other_recipe":
                m["dbb_recipe"] = 1
            blocks = len(bpy.data.materials), len(bpy.data.images)
            r = update(importer, write({("CubeFigure", 0): [0.1, 0.2, 0.7], ("CubeHair", 0): [0.9, 0.9, 0.2]}))
            info["before_" + case] = changed(r), r["warnings"]
            checks["before_" + case] = (len(bpy.data.materials), len(bpy.data.images)) == blocks and {
                "untouched": len(changed(r)) == 2 and not r["warnings"],
                "edited": m.name not in changed(r) and len(changed(r)) == 1 and "Skin" in r["warnings"][0],
                "gone": changed(r) == [] and len(r["warnings"]) == 1 and "older version" in r["warnings"][0],
                "other_recipe": m.name not in changed(r) and len(changed(r)) == 1}[case]
            if case == "untouched":  # it has its record now
                bsdf(m).inputs["Roughness"].default_value += 0.01
                r = update(importer, write({("CubeFigure", 0): [0.1, 0.9, 0.7], ("CubeHair", 0): [0.9, 0.9, 0.2]}))
                checks["noted_since"] = changed(r) == [] and "you edited" in r["warnings"][0]

    def together():  # 7
        importer, objs = load()
        link = module("link")
        body = objs["CubeFigure"]
        z = body.data.vertices[8].co.z
        folder = write(COLOURS, grown=5.0)
        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.ed.undo_push(message="before")
        name, was = body.name, bsdf(mat(objs, ("CubeFigure", 0))).inputs["Roughness"].default_value
        colour = list(bsdf(mat(objs, ("CubeFigure", 1))).inputs["Base Color"].default_value)
        request = {"manifest": os.path.join(folder, "manifest.json"),
                   "options": {"update_figure": True, "update_materials": True}}
        ok, message, warnings = link.import_request(request)
        bpy.ops.ed.undo_push(message="Update")  # link.py does it where there is a window
        info["together"] = message, warnings
        checks["request_answers"] = ok and message == f"Blender updated the shape and {len(COLOURS)} materials of {name}"
        body = bpy.data.objects[name]
        checks["shape_too"] = abs(body.data.vertices[8].co.z - z - 0.05) < 1e-5
        checks["cap_too"] = list(bsdf(body.data.materials[1]).inputs["Base Color"].default_value) != colour
        bpy.ops.ed.undo()
        body = bpy.data.objects[name]
        checks["one_undo"] = abs(body.data.vertices[8].co.z - z) < 1e-6 and \
            list(bsdf(body.data.materials[1]).inputs["Base Color"].default_value) == colour and \
            bsdf(body.data.materials[0]).inputs["Roughness"].default_value == was
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        ok, message, _w = link.import_request(dict(request, options={"update_materials": True}))
        checks["no_figure_refused"] = not ok and "nothing to update" in message and not bpy.data.objects

    for step in (everywhere, left_alone, edits, reopened, others, layered, before, together):
        try:
            step()
        except Exception:
            info[step.__name__ + "_error"] = traceback.format_exc()
            checks[step.__name__ + "_ran"] = False
    shutil.rmtree(tmp, ignore_errors=True)
    _ext.finish(args, checks, info)


main()
