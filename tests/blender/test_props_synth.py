# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Objects made in Blender as props for Daz Studio (spec/FORMAT.md "Props", root plan item 101): the scene files, read
back with this script's own arithmetic, put every vertex, UV and material where Blender shows it (tests/blender/_props.py:
two parent levels, three materials, a mirrored and a skewed one, a packed picture), each at its object's origin; what
does not go is said; saving into the content library, a second time, and the dialog.

Run: cargo xtask blender-run --version all tests/blender/test_props_synth.py
No Daz content involved. In Daz Studio itself: make_props.py and tests/daz/props.dsa.
"""

import importlib
import json
import math
import os
import sys
import tempfile
import traceback
from types import SimpleNamespace
from urllib.parse import unquote

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _props  # noqa: E402
import _synth as synth  # noqa: E402
from _checks import files_under  # noqa: E402
from dbb_format import dson, package, png  # noqa: E402

TOL_CM = 1e-4


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def _tool_error(transfer):
    return sys.modules[transfer.__package__].ToolError


def manifest_of(folder):
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        return json.load(f)


def turn(degrees):
    """Daz's rotation order XYZ: about x first, then y, then z, each about the fixed axis."""
    x, y, z = (math.radians(a) for a in degrees)
    rx = np.array([[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]])
    ry = np.array([[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]])
    rz = np.array([[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]])
    return rz @ ry @ rx


def read_props(path):
    """What Daz Studio would make of a scene file: {label: {"name", "parent", "origin", "vertices", "faces", "materials",
    "channels"}} as _props.expected has it, "channels" {material: {channel id: (value, picture)}}."""
    data = dson.read_dson(path)
    by_id = lambda kind: {x["id"]: x for x in data.get(kind, [])}  # noqa: E731
    geometries, uvs, nodes = by_id("geometry_library"), by_id("uv_set_library"), by_id("node_library")
    placed, out = {}, {}
    value = lambda channels: np.array([c["current_value"] for c in channels])  # noqa: E731
    for inst in data["scene"]["nodes"]:
        node = nodes[inst["url"][1:]]
        assert all(c["value"] == 0 for c in node["center_point"]) and "scale" not in inst, inst
        r, t, up = turn(value(inst["rotation"])), value(inst["translation"]), None
        if "parent" in inst:
            up = inst["parent"][1:]
            pr, pt = placed[up]
            r, t = pr @ r, pr @ t + pt
        placed[inst["id"]] = r, t
        shape = inst["geometries"][0]
        geo = geometries[shape["url"][1:]]
        co = np.array(geo["vertices"]["values"], dtype=np.float64) @ r.T + t
        faces = [list(f[2:]) for f in geo["polylist"]["values"]]
        names = geo["polygon_material_groups"]["values"]
        materials = [names[f[1]] for f in geo["polylist"]["values"]]
        corners = [[[v, None, None] for v in f] for f in faces]
        if geo.get("default_uv_set"):
            uv = uvs[geo["default_uv_set"][1:].replace("%20", " ")]
            values = uv["uvs"]["values"]
            own = {(f, v): i for f, v, i in uv["polygon_vertex_indices"]}
            corners = [[[v, *(round(c, 6) for c in values[own.get((k, v), v)])] for v in f] for k, f in enumerate(faces)]
        channels = {}
        for m in data["scene"]["materials"]:
            if m["geometry"] == "#" + shape["id"]:
                library = by_id("material_library")[unquote(m["url"][1:])]
                channels[m["groups"][0]] = {"diffuse": library["diffuse"]["channel"], **{
                    c["channel"]["id"]: c["channel"] for e in m.get("extra", []) for c in e.get("channels", [])}}
        out[inst.get("label") or node["label"]] = {
            "name": inst["id"], "parent": up, "turn": r, "origin": t.tolist(), "vertices": co.tolist(),
            "faces": [_props.cycle(f) for f in corners], "materials": materials, "channels": channels}
    names = {p["name"]: label for label, p in out.items()}
    for p in out.values():
        p["parent"] = names.get(p["parent"])
    return out


def apart(got, want):
    """What differs: {name: what}."""
    out = {}
    for name, w in want.items():
        g = got.get(name)
        if g is None:
            out[name] = "missing"
        elif g["parent"] != w["parent"]:
            out[name] = f"in {g['parent']}"
        elif len(g["vertices"]) != len(w["vertices"]) or np.abs(np.subtract(g["vertices"], w["vertices"])).max() > TOL_CM:
            out[name] = "vertices"
        elif np.abs(np.subtract(g["origin"], w["origin"])).max() > TOL_CM:
            out[name] = "origin"
        elif [[c[0] for c in f] for f in g["faces"]] != [[c[0] for c in f] for f in w["faces"]]:
            out[name] = "faces"
        elif np.abs(np.subtract([c[1:] for f in g["faces"] for c in f], [c[1:] for f in w["faces"] for c in f])).max() > 2e-6:
            out[name] = "uvs"
        elif g["materials"] != w["materials"]:
            out[name] = "materials"
    return {**out, **{name: "too many" for name in got if name not in want}}


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="props_")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    props, clothing, language = module("props"), module("clothing"), module("language")
    lib = os.path.join(tmp, "library")
    os.makedirs(lib)
    objects = _props.make(os.path.join(tmp, "pictures"))
    everything = list(objects.values())
    owners = {}  # the name of an object -> which one it is, as the package says

    def together():  # a package that is not saved
        pkg = os.path.join(tmp, "pkg")
        between = bpy.data.objects["Between"]
        r = props.export_props(bpy.context, [*everything, between], "", pkg)
        info["warnings"] = r["warnings"]
        paths = sorted({a["path"] for a in r["assets"]})
        got = [read_props(p) for p in paths]
        want = _props.expected(objects)
        checks["two_files"] = [sorted(g) for g in got] == [["Crate", "Knob", "Lid.001", "Post"], ["Stool"]] and all(
            os.path.dirname(p).replace("\\", "/") == pkg.replace("\\", "/") + "/props" for p in paths)
        got = {**got[0], **got[1]}
        info["apart"] = apart(got, want)
        checks["as_blender_shows_them"] = info["apart"] == {}
        # negative control: each kind of difference is seen
        wrong = {"Crate": dict(want["Crate"], vertices=[[x + 1e-3, y, z] for x, y, z in want["Crate"]["vertices"]]),
                 "Lid.001": dict(want["Lid.001"], faces=[_props.cycle(f[::-1]) for f in want["Lid.001"]["faces"]]),
                 "Knob": dict(want["Knob"], origin=want["Crate"]["origin"]), "Post": dict(want["Post"], parent="Knob"),
                 "Stool": dict(want["Stool"], faces=[[[v, u, 1 - w] for v, u, w in f] for f in want["Stool"]["faces"]])}
        checks["differences_are_seen"] = apart(got, wrong) == {
            "Crate": "vertices", "Lid.001": "faces", "Knob": "origin", "Post": "in Crate", "Stool": "uvs"}
        checks["names_and_labels"] = [(a["type"], a["name"], a["target_label"], a["content_dir"], a["saved_path"])
                                      for a in r["assets"]] == [("prop", n, l, "", None) for n, l in (
                                          ("Crate", "Crate"), ("Lid_001", "Lid.001"), ("Post", "Post"),
                                          ("Knob", "Knob"), ("Stool", "Stool"))]
        channel = lambda name, mat, key: got[name]["channels"][mat].get(key, {})  # noqa: E731
        value = lambda c: c.get("current_value", c.get("value"))  # noqa: E731
        wood, cloth = channel("Crate", "Wood", "diffuse"), channel("Lid.001", "Cloth", "Normal Map")
        info["wood"], info["cloth"] = wood, cloth
        image = lambda c: unquote(c.get("image_file") or "").lstrip("/")  # noqa: E731
        checks["packed_picture_goes_along"] = os.path.isfile(image(wood)) and "/pkg/props/textures/" in image(wood)
        checks["picture_with_a_file_stays"] = image(cloth).endswith("/pictures/weave.png")
        near = lambda a, b: np.abs(np.subtract(a, b)).max() < 1e-6  # noqa: E731
        checks["values"] = near(value(channel("Crate", "Iron", "Metallic Weight")), 1.0) and near(
            value(channel("Crate", "Iron", "Glossy Roughness")), 0.25) and near(
            value(channel("Lid.001", "Cloth", "Cutout Opacity")), 0.5) and near(
            value(channel("Knob", "Cloth", "Glossy Roughness")), 0.9) and near(
            value(channel("Crate", "Iron", "diffuse")), (0.481157, 0.578533, 0.729740)) and list(got["Post"]["channels"]) == ["Default"]
        checks["what_does_not_go_is_said"] = sorted(r["warnings"]) == [
            "Between is not a mesh: not sent", "Lid.001: only the active UV map (Map) is sent"]
        manifest = manifest_of(pkg)
        checks["package"] = manifest["direction"] == "blender_to_daz" and manifest["assets"] == r["assets"]
        checks["sent"] = props.sent_before(everything) == everything
        # each says which object it is, its children too (root plan item 149)
        owners.update({a["target_label"]: a["owner"] for a in manifest["assets"]})
        checks["each_has_its_owner"] = len(set(owners.values())) == 5 and all(
            len(v) == 32 and objects[k]["dbb_owner"].split(" ")[0] == v for k, v in owners.items())

    def alone():  # the lid without the crate, a second time, saved
        pkg = os.path.join(tmp, "pkg2")
        lid = objects["Lid.001"]
        r = props.export_props(bpy.context, [lid], lib, pkg, save_asset=True)
        info["alone"] = r["warnings"], r["assets"]
        asset = r["assets"][0]
        want = {"Lid.001": dict(_props.expected({"Lid.001": lid})["Lid.001"], parent=None)}
        checks["stands_on_its_own"] = apart(read_props(asset["path"]), want) == {} and any(
            w == "Lid.001: Crate, its parent, is not sent; in Daz it stands where it is, on its own" for w in r["warnings"])
        checks["a_second_time_is_the_same_one"] = asset["owner"] == owners["Lid.001"] and not any(
            "before" in w for w in r["warnings"])
        checks["saved"] = asset["saved_path"] == lib.replace("\\", "/") + "/Props/DazBlenderBridge/Lid_001.duf" and \
            asset["content_dir"] == lib.replace("\\", "/") and apart(read_props(asset["saved_path"]), want) == {} and \
            dson.read_dson(asset["saved_path"])["asset_info"]["id"] == "/Props/DazBlenderBridge/Lid_001.duf"
        r = props.export_props(bpy.context, [objects["Stool"]], lib, os.path.join(tmp, "pkg3"), save_asset=True)
        info["library"] = [p[len(lib) + 1:].replace("\\", "/") for p in files_under(lib)]
        wood = unquote(read_props(r["assets"][0]["path"])["Stool"]["channels"]["Wood"]["diffuse"]["image_file"]).lstrip("/")
        checks["pictures_saved_with_it"] = os.path.isfile(wood) and wood.startswith(
            lib.replace("\\", "/") + "/Runtime/Textures/DazBlenderBridge/Stool/") and len(info["library"]) == 3
        again = props.plan_props(bpy.context, [objects["Stool"]], lib, os.path.join(tmp, "pkg4"), save_asset=True)
        checks["saved_again_under_its_name"] = again[1]["assets"][0]["saved_path"].endswith("/Stool.duf") and not any(
            "library" in w for w in again[2])  # another one's stays: test_library_names_synth.py

    def names():  # A.b and A b, and case; a copy is not the one that was sent
        a, b, c = (_props.block(n, (0.1, 0.1, 0.1), (), (0,) * 6) for n in ("A.b", "A b", "a_B"))
        r = props.export_props(bpy.context, [a, b, c], "", os.path.join(tmp, "pkg5"))
        checks["names_differ"] = len({x["name"].lower() for x in r["assets"]}) == 3 == len({x["path"].lower() for x in r["assets"]})
        copy = a.copy()
        checks["a_copy_is_new"] = props.sent_before([a, copy]) == [a]
        bpy.context.scene.collection.objects.link(copy)
        a_id = {x["target_label"]: x["owner"] for x in r["assets"]}["A.b"]
        a.name = "Renamed"
        r = props.export_props(bpy.context, [a, copy], "", os.path.join(tmp, "pkg6"))
        got = {x["target_label"]: x["owner"] for x in r["assets"]}
        checks["renamed_it_is_the_same_one_a_copy_is_not"] = got["Renamed"] == a_id != got[copy.name]

    def refused():
        def message(objs, *more, **options):
            try:
                props.export_props(bpy.context, objs, *(more or ("", os.path.join(tmp, "none"))), **options)
            except (props.PropError, clothing.ClothingError, module("exporter").ExportError_) as e:
                return str(e)
            return None
        empty = bpy.data.objects.new("Nothing", bpy.data.meshes.new("Nothing"))
        bpy.context.scene.collection.objects.link(empty)
        far = _props.block("Far", (0.1, 0.1, 0.1), (), (0,) * 6)
        far.data.vertices[0].co.x = float("nan")
        off = _props.block("Off", (0.1, 0.1, 0.1), (), (0,) * 6)
        off.hide_viewport = True
        info["refused"] = [message([bpy.data.objects["Between"]]), message([empty]), message([far]), message([off]),
                           message([objects["Stool"]], "", os.path.join(tmp, "none"), save_asset=True),
                           message([objects["Stool"]], "", "")]
        checks["refused"] = all(info["refused"]) and info["refused"][1] == "Nothing has no faces" and \
            info["refused"][2] == "Far has a vertex at an invalid position" and \
            info["refused"][3].startswith("Off is not shown") and not os.path.exists(os.path.join(tmp, "none"))
        say = language.chinese
        checks["in_chinese"] = all(any("一" <= ch <= "鿿" for ch in say(m)) for m in (
            *info["refused"], *info["warnings"], *info["alone"][0]))
        for o in (empty, far, off):
            bpy.data.objects.remove(o)

    def materials():  # what Daz does not get of a material is said by name
        m, bsdf = _props.material("Fancy", **{"Coat Weight": 0.5, "Transmission Weight": 1.0})
        nodes, links = m.node_tree.nodes, m.node_tree.links
        ramp = nodes.new("ShaderNodeValToRGB")
        links.new(nodes.new("ShaderNodeTexNoise").outputs[0], ramp.inputs[0])
        links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        ball = _props.block("Ball", (0.1, 0.1, 0.1), (m, _props.material("Plain")[0]), (0, 1) * 3)
        _files, _manifest, warnings = props.plan_props(bpy.context, [ball], "", os.path.join(tmp, "pkg6"))
        info["fancy"] = warnings
        checks["left_behind_is_named"] = warnings == ["Fancy: Daz does not get transmission (glass), coat, what nodes "
                                                      "make of Base Color"]
        m, bsdf = _props.material("Glowing", **{"Emission Strength": 2.0, "Emission Color": (1.0, 0.5, 0.2, 1.0)})
        nodes, links = m.node_tree.nodes, m.node_tree.links
        tex, moved, lift = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeMapping"), nodes.new("ShaderNodeDisplacement")
        tex.image = bpy.data.images["wood.png"]
        links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(moved.outputs["Vector"], tex.inputs["Vector"])
        links.new(lift.outputs[0], next(n for n in nodes if n.type == "OUTPUT_MATERIAL").inputs["Displacement"])
        sign = _props.block("Sign", (0.1, 0.1, 0.1), (m,), (0,) * 6)
        said = lambda: props.plan_props(bpy.context, [sign], "", os.path.join(tmp, "pkg6"))[2]  # noqa: E731
        moved.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
        still = said()
        moved.inputs["Scale"].default_value = (2.0, 1.0, 1.0)
        info["glowing"] = still, said()
        checks["more_left_behind"] = still == ["Glowing: Daz does not get displacement, emission"] and said() == [
            "Glowing: Daz does not get displacement, emission, the tiling, moving or turning of its pictures"]
        checks["left_behind_in_chinese"] = "Fancy" in language.chinese(warnings[0]) and "涂层" in language.chinese(warnings[0])

    def opacity():  # an opacity kept in a colour picture: Daz gets a grey one of it (root plan item 133)
        size = 4
        def picture(name, alpha, **options):
            img = bpy.data.images.new(name, size, size, alpha=options.pop("with_alpha", True))
            px = np.full((size * size, 4), 0.25, dtype=np.float32)
            px[:, 3] = alpha
            img.pixels.foreach_set(px.reshape(-1))
            for k, v in options.items():
                setattr(img, k, v)
            return img
        steps = np.arange(size * size) * 17  # bottom row first, as Blender counts
        def made(name, img, output="Alpha", **values):
            m, bsdf = _props.material(name, **values)
            tex = m.node_tree.nodes.new("ShaderNodeTexImage")
            tex.image = img
            m.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
            m.node_tree.links.new(tex.outputs[output], bsdf.inputs["Alpha"])
            return m
        leaf = picture("Leaf", steps / 255.0)
        several = [made("Leaf", leaf), made("Leaf again", leaf), made("Solid", picture("Solid", 1.0)),
                   made("Half", picture("Half", 128 / 255.0)), made("No alpha", picture("Plain", 0.3, with_alpha=False)),
                   made("Ignored", picture("Ignored", steps / 255.0, alpha_mode="NONE")), made("Mask", leaf, "Color")]
        objs = [_props.block(m.name, (0.1, 0.1, 0.1), (m,), (0,) * 6) for m in several]
        files, manifest, warnings = props.plan_props(bpy.context, objs, "", os.path.join(tmp, "pkg8"))
        r = props.export_props(bpy.context, objs, "", os.path.join(tmp, "pkg8"))
        got = {}
        for a in r["assets"]:
            for c in read_props(a["path"]).values():
                for name, channels in c["channels"].items():
                    cut = channels["Cutout Opacity"]
                    got[name] = round(cut.get("current_value", cut["value"]), 6), (cut.get("image_file") or "").rsplit("/", 1)[-1], channels["diffuse"].get("image_file")
        info["opacity"] = got, warnings
        grey = got["Leaf"][1]
        checks["a_grey_picture_of_it"] = got["Leaf"][0] == 1.0 and grey.startswith("Leaf_alpha_") and got["Leaf again"] == got["Leaf"]
        checks["not_the_colours"] = got["Leaf"][2] is not None and grey not in got["Leaf"][2]
        path = next((p for p, _ in files if p.endswith(grey)), None) if grey else None
        width, height, values = png.read_gray16(path) if path else (0, 0, [])
        checks["as_it_is_the_right_way_up"] = (width, height) == (size, size) and [round(v / 257) for v in values] == \
            steps.reshape(size, size)[::-1].reshape(-1).tolist()
        checks["the_same_all_over_needs_none"] = [got[n][:2] for n in ("Solid", "Half", "No alpha", "Ignored")] == [
            (1.0, ""), (round(128 / 255.0, 6), ""), (1.0, ""), (1.0, "")]
        checks["a_mask_of_its_own_as_it_is"] = got["Mask"][1] == got["Mask"][2].rsplit("/", 1)[-1] and \
            "_alpha_" not in got["Mask"][1]
        checks["nothing_to_say"] = warnings == []
        gone = made("Gone", None)
        tex = next(n for n in gone.node_tree.nodes if n.type == "TEX_IMAGE")
        tex.image = bpy.data.images.new("Gone", 4, 4)
        tex.image.source, tex.image.filepath = "FILE", os.path.join(tmp, "gone.png")
        obj = _props.block("Gone", (0.1, 0.1, 0.1), (gone,), (0,) * 6)
        info["gone"] = props.plan_props(bpy.context, [obj], "", os.path.join(tmp, "pkg9"))[2]
        checks["a_missing_one_is_said"] = any(w.startswith("Gone Alpha: image Gone is missing (") for w in info["gone"])

    def set_material():  # a material that only geometry nodes give (root plan item 133)
        old, new = _props.material("Old")[0], _props.material("Given")[0]
        obj = _props.block("Painted", (0.1, 0.1, 0.1), (old,), (0,) * 6)
        tree = bpy.data.node_groups.new("Paint", "GeometryNodeTree")
        for way in ("INPUT", "OUTPUT"):
            tree.interface.new_socket("Geometry", in_out=way, socket_type="NodeSocketGeometry")
        enter, leave, paint = (tree.nodes.new(t) for t in ("NodeGroupInput", "NodeGroupOutput", "GeometryNodeSetMaterial"))
        paint.inputs["Material"].default_value = new
        tree.links.new(enter.outputs[0], paint.inputs["Geometry"])
        tree.links.new(paint.outputs[0], leave.inputs[0])
        r = props.export_props(bpy.context, [obj], "", os.path.join(tmp, "pkg10"))
        before = set(read_props(r["assets"][0]["path"])["Painted"]["materials"])
        obj.modifiers.new("Nodes", "NODES").node_group = tree
        r = props.export_props(bpy.context, [obj], "", os.path.join(tmp, "pkg11"))
        after = set(read_props(r["assets"][0]["path"])["Painted"]["materials"])
        info["set_material"] = sorted(before), sorted(after)
        checks["the_material_nodes_give"] = (before, after) == ({"Old"}, {"Given"})

    def instances():  # geometry nodes that leave instances
        obj = _props.block("Many", (0.1, 0.1, 0.1), (), (0,) * 6)
        tree = bpy.data.node_groups.new("Many", "GeometryNodeTree")
        tree.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        tree.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        n = tree.nodes
        enter, leave, on, join, cube = (n.new(t) for t in ("NodeGroupInput", "NodeGroupOutput",
                                                            "GeometryNodeInstanceOnPoints", "GeometryNodeJoinGeometry",
                                                            "GeometryNodeMeshCube"))
        tree.links.new(enter.outputs[0], on.inputs["Points"])
        tree.links.new(cube.outputs[0], on.inputs["Instance"])
        tree.links.new(on.outputs[0], join.inputs[0])
        tree.links.new(enter.outputs[0], join.inputs[0])
        tree.links.new(join.outputs[0], leave.inputs[0])
        obj.modifiers.new("Nodes", "NODES").node_group = tree
        folder = os.path.join(tmp, "pkg7")
        said = lambda: [w for w in props.plan_props(bpy.context, [obj], "", folder)[2] if "instances" in w]  # noqa: E731
        checks["instances_are_said"] = len(said()) == 1
        real = n.new("GeometryNodeRealizeInstances")
        tree.links.new(join.outputs[0], real.inputs[0])
        tree.links.new(real.outputs[0], leave.inputs[0])
        bpy.context.view_layer.update()
        checks["realized_ones_go"] = said() == []

    def mirrored():  # one that its own scale mirrors stands in Daz as it is turned here
        far = 0.0
        for k, scale in enumerate(((1, -2, 1), (1, 1, -1), (-1, -1, 1), (-1, 1, 1))):
            obj = _props.block(f"Mirror{k}", (0.1, 0.2, 0.3), (), (0,) * 6)
            obj.rotation_euler, obj.scale = (0.3, -0.8, 1.9), scale
            r = props.export_props(bpy.context, [obj], "", os.path.join(tmp, f"mirror{k}"))
            got = read_props(r["assets"][0]["path"])[obj.name]
            here = np.array(obj.rotation_euler.to_matrix()) @ (0.3, 0.5, 0.7)
            far = max(far, np.abs(got["turn"] @ _props.daz((0.3, 0.5, 0.7)) - _props.daz(here)).max())
        info["turned"] = float(far)
        checks["turned_as_it_is"] = bool(far < 1e-3)

    def dialog():
        def select(*objs):
            for o in bpy.context.view_layer.objects:
                o.select_set(o in objs)
            bpy.context.view_layer.objects.active = objs[0]
        select(objects["Stool"], objects["Post"])
        folder = os.path.join(tmp, "pkg8")
        done = bpy.ops.export_scene.dbb_clothing_to_daz(kind="prop", package_dir=folder, send=False)
        manifest = manifest_of(folder)
        checks["dialog_sends_the_selected"] = done == {"FINISHED"} and [a["target_label"] for a in manifest["assets"]] == [
            "Stool", "Post"] and not manifest["assets"][0]["content_dir"]
        folder = os.path.join(tmp, "pkg9")
        done = bpy.ops.export_scene.dbb_clothing_to_daz(kind="prop", package_dir=folder, content_dir=lib, save_prop=True,
                                                        send=False)
        checks["dialog_saves"] = done == {"FINISHED"} and os.path.isfile(
            manifest_of(folder)["assets"][1]["saved_path"])
        # what the dialog begins with: clothing for a figure, a prop without one or when it was one before
        Dialog = sys.modules[_ext.MODULE + ".daz"].DBB_OT_export_clothing  # noqa: N806

        class Filled:  # an operator as invoke() sees it
            figure, figures = "", ["not asked: the scene has none"]
            start_from = lambda self, values: self.__dict__.update(values)  # noqa: E731
            start_dir = lambda self, _dir: None  # noqa: E731
        context = SimpleNamespace(active_object=None, scene=bpy.context.scene, preferences=bpy.context.preferences,
                                  view_layer=bpy.context.view_layer, selected_objects=[], window_manager=SimpleNamespace(
                                      invoke_props_dialog=lambda _op, **_k: None))

        def begins(name):
            context.active_object, op = bpy.data.objects[name], Filled()
            Dialog.invoke(op, context, None)
            return op.kind
        scarf = _props.block("Scarf", (0.1, 0.1, 0.1), (), (0,) * 6)
        kinds = [begins("Scarf")]
        # an object from Daz is not a prop
        manifest, records = synth.cube_figure_package()
        package.write_package(os.path.join(tmp, "in"), manifest, records)
        importer.import_package(os.path.join(tmp, "in"), bpy.context)
        cube = next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_id"))
        kinds += [begins("Scarf"), begins("Stool")]
        info["kinds"] = kinds, scarf.name
        checks["dialog_begins_with"] = kinds == ["prop", "clothing", "prop"]
        checks["daz_objects_stay"] = not props.can_go(cube) and props.can_go(objects["Stool"])

    def assistant():  # the AI tool (rule B14 of spec/SERVER.md)
        transfer = importlib.import_module(_ext.MODULE + ".ai.transfer")
        call = lambda **a: json.loads(transfer.export_to_daz(SimpleNamespace(arguments=a))[0]["text"])  # noqa: E731
        folder = os.path.join(tmp, "ai")
        r = call(props=["Crate", "Lid.001"], folder=folder)
        info["assistant"] = r
        new = _props.block("New", (0.1, 0.1, 0.1), (), (0,) * 6)
        for k in (0, 1):
            info[f"new{k}"] = call(props=["New"], folder=os.path.join(tmp, f"new{k}"))["warnings"]
        checks["assistant_notes_it"] = props.sent_before([new]) == [new] and info["new0"] == [] == info["new1"]
        checks["assistant"] = r["kind"] == "props" and r["content_dir"] is None and [
            (a["type"], a["name"], a["target"]) for a in r["assets"]] == [("prop", "Crate", "Crate"), (
                "prop", "Lid_001", "Lid.001")] and manifest_of(folder)["assets"][1]["name"] == "Lid_001" and not r[
            "next"].endswith("scene)") and not any("before" in w for w in r["warnings"])

        def refusal(**a):
            try:
                call(**a)
            except _tool_error(transfer) as e:
                return str(e)
            return None
        kept = {"props": ["Stool"], "content_dir": lib, "save_props": True}
        no = refusal(folder=os.path.join(tmp, "ai2"), **kept)
        checks["assistant_does_not_overwrite"] = "already exist in the content directory (Props/DazBlenderBridge/Stool.duf" in (
            no or "") and not os.path.exists(os.path.join(tmp, "ai2"))
        r = call(folder=os.path.join(tmp, "ai3"), replace=True, **kept)
        info["replaced"] = r["replaced"], r["warnings"]
        checks["assistant_replaces"] = "Props/DazBlenderBridge/Stool.duf" in r["replaced"] and r["assets"][0][
            "saved_path"] == "Props/DazBlenderBridge/Stool.duf" and not any("replaced" in w for w in r["warnings"])
        no = refusal(props=["Between"], folder=os.path.join(tmp, "ai4"))
        checks["assistant_refuses_others"] = "'Between' is a empty object: only a mesh made in Blender goes as a prop" in (no or "")

    for step in (together, alone, names, refused, materials, opacity, set_material, instances, mirrored, assistant, dialog):
        try:
            step()
        except Exception:
            info[step.__name__ + "_error"] = traceback.format_exc()
            checks[step.__name__ + "_ran"] = False
    _ext.finish(args, checks, info)


main()
