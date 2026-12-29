# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The AI tools on a figure's sliders and ARKit names, and an update of its shape (rules B23 and B13 of spec/SERVER.md,
root plan item 102).

Run: cargo xtask blender-run --version all tests/blender/test_ai_sliders_synth.py
No Daz content involved (crates/dbb-synth, the cube figure with sliders; the ARKit table of test_arkit_synth.py). The
tools' own functions are called with the arguments the server would pass on. Moved vertices are compared with the same
value set as the sidebar sets it; what a refused call leaves is compared with what was there: every property, key, and
the shape. With a real server and Genesis 9: cargo xtask accept blender 102.
"""

import importlib
import json
import os
import shutil
import sys
import tempfile
import traceback
from types import SimpleNamespace

import addon_utils
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices  # noqa: E402
from dbb_format import package  # noqa: E402

TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
SMILE, HAPPY = '["CubeFigure:Smile"]', '["CubeFigure:Happy"]'


def main():
    args = _ext.script_args()
    importer = _ext.install()
    addon_utils.enable("rigify", default_set=True)
    importer.arkit.TABLES["Genesis9"] = TABLE
    ai = {n: importlib.import_module(f"{_ext.MODULE}.ai.{n}") for n in ("tools", "edit", "anim", "transfer")}
    refused = sys.modules[_ext.MODULE + ".ai"].ToolError
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-ai-sliders-")
    src = os.path.join(tmp, "from-daz")
    package.write_package(src, *synth.cube_figure_package(sliders=True))
    report = importer.import_package(src, bpy.context)
    rig = bpy.data.objects[report["armatures"]["CubeFigure"]]
    mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
    other = bpy.data.objects.new("Other", bpy.data.meshes.new("Other"))
    bpy.context.scene.collection.objects.link(other)
    meta = {s["prop"]: dict(s) for s in rig["dbb_sliders"]}
    info["sliders"] = {k: [v["label"], v["group"], v["value"]] for k, v in meta.items()}

    def tool(where, name, **a):
        return json.loads(getattr(ai[where], name)(SimpleNamespace(arguments=a))[0]["text"])

    def details(obj, words=None, **a):
        return tool("tools", "get_object_details", object=obj.name, **({} if words is None else {"sliders": words}), **a)

    def put(obj, path, value):
        return tool("edit", "set_properties", changes=[{"object": obj.name, "path": path, "value": value}])["changes"][0]

    def shape():
        bpy.context.view_layer.update()
        return np.array(evaluated_vertices(mesh))

    def state():
        ad = rig.animation_data
        action = ad.action if ad else None
        bag = ai["anim"].channelbag(rig) if action else None
        return {"values": {k: rig[k] for k in rig.keys() if isinstance(rig[k], (int, float))},
                "action": action.name if action else None, "frame": bpy.context.scene.frame_current,
                "keys": [(fc.data_path, [tuple(k.co) for k in fc.keyframe_points]) for fc in bag.fcurves] if bag else [],
                "shape": shape().round(6).tolist()}

    def refusal(call):
        """Its message, when it changed nothing."""
        before = state()
        try:
            call()
        except refused as e:
            return str(e) if state() == before and e.code == "invalid_arguments" else f"CHANGED: {e}"
        return "TAKEN"

    def finding():
        groups = details(mesh, "")
        info["groups"] = groups
        counts = {}
        for s in meta.values():
            counts[s["key"]] = counts.get(s["key"], 0) + 1
        checks["groups"] = groups["armature"] == rig.name and {g["group"]: g["sliders"] for g in groups["groups"]} == {
            "ARKit": 3, **counts}
        got = details(rig, "smile")
        info["smile"] = got
        ui = rig.id_properties_ui("CubeFigure:Smile").as_dict()
        row = got["sliders"][0]
        checks["found_by_name"] = row["path"] == SMILE and row["label"] == meta["CubeFigure:Smile"]["label"] and (
            row["min"], row["max"], row["default"], row["value"]) == (
                ui["soft_min"], ui["soft_max"], ui["default"], round(rig["CubeFigure:Smile"], 4))
        checks["the_mesh_finds_the_same"] = details(mesh, "smile")["sliders"] == got["sliders"]
        checks["words_in_any_order"] = details(rig, "ARKIT jaw")["sliders"] == details(
            rig, "jaw arkit")["sliders"] and [s["path"] for s in details(rig, "jaw arkit")["sliders"]] == [
                f'["{n}"]' for n in importer.arkit_layer(rig)["names"]]
        last = rig["dbb_sliders"][-1]
        label, last["label"] = last["label"], "Tests"  # the others have the word in their group only
        checks["label_first"] = [s["label"] for s in details(rig, "tests")["sliders"]][0] == "Tests"
        last["label"] = label
        one = details(rig, "arkit", max_items=1)
        checks["cut_at_max_items"] = len(one["sliders"]) == 1 and one["sliders_total"] == 3
        checks["nothing_found"] = details(rig, "zebra").get("sliders") is None and "groups" in details(rig, "zebra")["next"]
        whole = details(rig)
        checks["the_details_count_them"] = whole["sliders_total"] == len(meta) + 3 and "sliders" not in whole and \
            "sliders_total" not in details(other)
        checks["an_object_without"] = refusal(lambda: details(other, "smile")) == "'Other' has no sliders from Daz Studio"

    def setting():
        rest = shape()
        rig["CubeFigure:Smile"] = 0.8  # as the sidebar does
        rig.update_tag()
        want = shape()
        rig["CubeFigure:Smile"] = 0.0
        rig.update_tag()
        zero = shape()
        r = put(mesh, SMILE, 0.8)
        info["set"] = r, float(np.abs(want - rest).max())
        checks["set_moves_it"] = np.abs(shape() - want).max() < 1e-6 < np.abs(zero - want).max() and r == {
            "object": rig.name, "path": SMILE, "before": 0.0, "after": 0.8, "label": meta["CubeFigure:Smile"]["label"]}
        r = put(rig, SMILE, 1)
        checks["a_whole_number_stays_a_float"] = isinstance(rig["CubeFigure:Smile"], float) and r["after"] == 1.0
        r = put(rig, '["jawOpen"]', 0.5)
        moved = shape()
        checks["arkit_moves_it"] = r["after"] == 0.5 and np.abs(moved - want).max() > 1e-4
        put(rig, '["jawOpen"]', 0.0)

    def limits():
        info["refused"] = no = {}
        no["arkit"] = refusal(lambda: put(rig, '["jawOpen"]', 1.2))
        no["text"] = refusal(lambda: put(rig, SMILE, "much"))
        no["yes"] = refusal(lambda: put(rig, SMILE, True))
        no["wrong"] = refusal(lambda: put(rig, '["CubeFigure:Smlie"]', 0.5))
        no["label"] = refusal(lambda: put(rig, '["happy"]', 0.5))
        no["group"] = refusal(lambda: put(rig, '["face"]', 0.5))
        no["own"] = refusal(lambda: put(rig, '["dbb_id"]', 0.5))
        no["hidden"] = refusal(lambda: put(rig, f'["{importer.arkit.own_property("CubeFigure:Smile")}"]', 0.5))
        no["bare"] = refusal(lambda: put(mesh, "smile", 0.5))  # as a property of the object
        no["words"] = refusal(lambda: put(rig, "Cube Smile", 0.5))
        no["bare key"] = refusal(lambda: tool("anim", "set_keyframes", keys=[
            {"object": rig.name, "path": "jawOpen", "frames": [1], "values": [0.5]}]))
        no["bare elsewhere"] = refusal(lambda: put(other, "smile", 0.5))
        no["other"] = refusal(lambda: put(other, SMILE, 0.5))
        no["scene"] = refusal(lambda: tool("edit", "set_properties", changes=[{"path": SMILE, "value": 0.5}]))
        no["second"] = refusal(lambda: tool("edit", "set_properties", changes=[
            {"object": rig.name, "path": SMILE, "value": 0.1}, {"object": rig.name, "path": '["jawOpen"]', "value": 7}]))
        # Blender refuses the second when it is set: the first goes back
        no["later"] = refusal(lambda: tool("edit", "set_properties", changes=[
            {"object": rig.name, "path": SMILE, "value": 0.1},
            {"object": rig.name, "path": "rotation_mode", "value": "SIDEWAYS"}]))
        checks["nothing_changed"] = not [k for k, v in no.items() if v.startswith(("CHANGED", "TAKEN"))]
        checks["written_without_brackets"] = all(f"brackets and quotes: {path} (" in no[k] for k, path in (
            ("bare", SMILE), ("words", SMILE), ("bare key", '["jawOpen"]'))) and "slider" not in no["bare elsewhere"]
        checks["refused"] = f"similar: {SMILE}" in no["group"] and "goes from 0 to 1 in Daz Studio, no further" in no["arkit"] and no["text"].endswith(
            "takes a number") and no["yes"].endswith("takes a number") and f"similar: {SMILE}" in no["wrong"] and \
            f"similar: {HAPPY}" in no["label"] and "has no slider 'dbb_id'" in no["own"] and "has no slider" in no[
                "hidden"] and no["other"].endswith("'Other' has none") and "give object" in no["scene"] and no[
                    "second"].startswith("changes[1]: 'jawOpen'") and "SIDEWAYS" in no["later"]

    def ranges():
        """One that Daz Studio limits is refused beyond, one that it does not is set, with a note."""
        ui = rig.id_properties_ui("CubeFigure:Smile")
        lo, hi = ui.as_dict()["soft_min"], ui.as_dict()["soft_max"]
        saved = ui.as_dict()
        ui.update(min=lo, max=hi)
        tight = refusal(lambda: put(rig, SMILE, hi + 1))
        limited = details(rig, "smile")["sliders"][0].get("limited")
        ui.update(min=-1000.0, max=1000.0)
        ui.clear()
        ui.update(soft_min=lo, soft_max=hi, default=saved["default"], description=saved["description"])
        r = put(rig, SMILE, hi + 1)
        info["ranges"] = tight, limited, r
        checks["limits_of_daz_hold"] = f"goes from {lo:g} to {hi:g}" in tight and limited is True
        checks["beyond_the_usual_range"] = r["after"] == hi + 1 and r["note"] == \
            f"beyond Daz Studio's usual range, {lo:g} to {hi:g}" and "limited" not in details(rig, "smile")["sliders"][0]
        put(rig, SMILE, 0.0)

    def keys():
        scene = bpy.context.scene
        scene.frame_set(1)
        key = lambda **a: tool("anim", "set_keyframes", keys=[{"object": mesh.name, **a}])["keys"][0]  # noqa: E731
        no = refusal(lambda: key(path='["jawOpen"]', frames=[1, 2], values=[0.5, 2.0]))
        checks["a_key_too_far_is_refused"] = no.startswith("keys[0].values[1]: 'jawOpen'") and rig["jawOpen"] == 0.0
        r = key(path=SMILE, frames=[1, 25], values=[0, 0.8])
        info["keyed"] = r
        checks["keyed"] = r["object"] == rig.name and r["keys"] == 2 and r["frames"] == [1.0, 25.0] and [
            (k["frame"], k["after"]) for k in r["keyed"]] == [(1, 0.0), (25, 0.8)] and r["label"] == meta[
                "CubeFigure:Smile"]["label"]
        scene.frame_set(25)
        there = shape()
        rest = rig["CubeFigure:Smile"]
        scene.frame_set(1)
        checks["played"] = abs(rest - 0.8) < 1e-6 and np.abs(there - shape()).max() > 1e-4
        r = put(rig, SMILE, 0.3)
        checks["animated_is_said"] = "it is animated" in r["note"]
        twice = refusal(lambda: tool("anim", "set_keyframes", keys=[
            {"object": o.name, "path": SMILE, "frames": [3], "values": [0.1]} for o in (mesh, rig)]))
        checks["the_same_twice"] = "the same property as keys[0]" in twice
        r = key(path=SMILE, remove=[0, 100])
        checks["removed"] = r["removed"] == 2 and r["keys"] == 0
        # a failure on the way takes the keys and the values back
        insert, count = ai["anim"].find_curve, [0]
        before = state()

        def failing(*a):
            count[0] += 1
            if count[0] == 7:  # once: the taking back asks too
                raise RuntimeError("on the way")
            return insert(*a)
        ai["anim"].find_curve = failing
        try:
            key(path=SMILE, frames=[1, 2, 3, 4], values=[0.1, 0.2, 0.3, 0.4])
            failed = False
        except RuntimeError:
            failed = True
        finally:
            ai["anim"].find_curve = insert
        info["failed_after"] = count[0]
        checks["taken_back"] = failed and state() == before

    def driver():
        fc = rig.driver_add(HAPPY)
        fc.driver.expression = "0.25"
        no = refusal(lambda: put(rig, HAPPY, 0.5))
        rig.driver_remove(HAPPY)
        checks["a_driven_one"] = no.endswith("a driver sets 'CubeFigure:Happy'")

    def linked():
        """A figure linked from another file cannot be changed here."""
        path = os.path.join(tmp, "library.blend")
        name = rig.name
        bpy.data.libraries.write(path, {rig})
        rig.name = "Local"
        with bpy.data.libraries.load(path, link=True) as (there, here):
            here.objects = [name]
        far = here.objects[0]
        bpy.context.scene.collection.objects.link(far)
        before = far["CubeFigure:Smile"]
        for label, call in (("set", lambda: put(far, SMILE, 0.4)), ("keyed", lambda: tool("anim", "set_keyframes", keys=[
                {"object": far.name, "path": SMILE, "frames": [3], "values": [0.1]}])),
                ("removed", lambda: tool("anim", "set_keyframes", keys=[
                    {"object": far.name, "path": SMILE, "remove": [0, 9]}]))):
            said = refusal(call)
            info["linked_" + label] = said
            checks["linked_" + label] = "linked" in said and far["CubeFigure:Smile"] == before
        checks["linked_is_found"] = details(far, "smile")["sliders"][0]["path"] == SMILE
        bpy.data.objects.remove(far)
        rig.name = name

    def shapes():
        """The person's shape sliders, with a Rigify rig that locks them; its own sliders are found through it."""
        folder = os.path.join(tmp, "person")
        package.write_package(folder, *synth.person_shape_package())
        r = importer.import_package(folder, bpy.context)
        person = bpy.data.objects[next(iter(r["armatures"].values()))]
        body = next(s for s in person["dbb_sliders"] if s.get("shape"))
        bpy.context.view_layer.objects.active = person
        rigify = importlib.import_module(_ext.MODULE + ".rigify_rig")
        info["row"] = row = details(person, str(body["id"]).replace("_", " ").replace(":", " "))["sliders"][0]
        checks["a_shape_slider_says_so"] = row.get("shape") is True
        for o in bpy.context.view_layer.objects:
            o.select_set(o == person)
        bpy.ops.object.dbb_add_rigify()
        bpy.ops.object.mode_set(mode="OBJECT")
        control = rigify.control_rig(person)
        path = row["path"]
        before = person[body["prop"]]
        try:
            put(control, path, before + 0.1)
            said = "TAKEN"
        except refused as e:
            said = str(e)
        info["locked"] = said
        checks["a_locked_shape"] = "the shape sliders are locked" in said and "Unlock Shape" in said and person[
            body["prop"]] == before
        checks["found_through_rigify"] = details(control, "")["armature"] == person.name

    def update():
        """update_figure and update_materials (rule B13): the figure in the scene gets the package's shape; without them
        the package comes in as another figure; one whose sculpts would be lost is refused, and the user asked."""
        manifest, objects = synth.cube_figure_package(sliders=True)
        moved = [[x + 1.0, y, z] for x, y, z in objects["CubeFigure"]["mesh"]["vertices"]]
        objects["CubeFigure"]["mesh"]["vertices"] = moved
        folder = os.path.join(tmp, "reshaped")
        package.write_package(folder, manifest, objects)
        sent = lambda **a: tool("transfer", "import_daz_package", manifest=folder, **a)  # noqa: E731
        for o in (rig, mesh):  # the synth figure's own pose and place stay
            o.hide_set(False)
        count = len(bpy.data.objects)
        before = np.array([v.co for v in mesh.data.vertices])
        r = sent(update_figure=True)
        after = np.array([v.co for v in mesh.data.vertices])
        info["update"] = {k: v for k, v in r.items() if k in ("update", "updated", "warnings", "objects_total")}
        checks["updated"] = r["update"] == "shape" and r["updated"][0]["armature"] == rig.name and len(
            bpy.data.objects) == count and np.abs(after - before - (0.01, 0.0, 0.0)).max() < 1e-6
        both = sent(update_figure=True, update_materials=True)
        info["both"] = both["updated"]
        checks["updated_materials"] = both["update"] == "shape and materials" and isinstance(
            both["updated"][0]["keys"]["Cube Figure Mesh"]["rewritten"], int)
        # one from an older version whose package is gone
        link = importlib.import_module(_ext.MODULE + ".link")
        for o in bpy.data.objects:
            if o.type == "MESH":
                for key in [k for k in o.data.keys() if k.startswith("dbb_rest")]:
                    del o.data[key]
                if o.get("dbb_package"):
                    o["dbb_package"] = os.path.join(tmp, "gone")
        shutil.rmtree(src)
        link.show_message("nothing")
        before = np.array([v.co for v in mesh.data.vertices])
        try:
            sent(update_figure=True)
            said = "TAKEN"
        except refused as e:
            said = str(e)
        info["unsure"] = said, link.unsure()
        checks["sculpts_are_the_users"] = "Update Anyway in Blender's sidebar" in said and "nothing was changed" in said and \
            np.array_equal(before, np.array([v.co for v in mesh.data.vertices])) and bool(link.unsure())
        r = sent()
        checks["without_it_another_one"] = r.get("update") is None and r["objects_total"] >= 2

    for step in (finding, setting, limits, ranges, keys, driver, linked, update, shapes):
        try:
            step()
        except Exception:
            info[step.__name__ + "_error"] = traceback.format_exc()
            checks[step.__name__ + "_ran"] = False
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info)


main()
