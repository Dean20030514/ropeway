# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Daz Studio tools: their definitions (protocol/tools-daz.json) and the DAZ Script that runs them
(daz/plugin/scripts/dbmcp_tools.dsa), the script run under Node with stand-ins for Daz Studio's objects
(tests/daz_stub.js). Skipped without Node; the live checks are in tests/daz/."""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from typing import Any

import _support
import tooldefs

SCRIPT = os.path.join(_support.ROOT, "daz", "plugin", "scripts", "dbmcp_tools.dsa")
STUB = os.path.join(_support.TESTS, "daz_stub.js")
NODE = shutil.which("node") or ""
DAZ_TOOLS = ["get_scene_summary", "get_node_details", "find_properties", "capture_viewport", "run_daz_script",
             "search_content", "load_content", "set_properties", "set_keyframes", "set_surface", "create_node",
             "frame_camera", "render_image", "export_to_blender", "load_from_blender", "set_environment", "export_file",
             "save_scene", "delete_nodes", "send_to_blender"]
CONFIRMED = {"export_file", "save_scene", "delete_nodes"}  # S16, D14 to D16
CHANGING = {"load_content", "set_properties", "set_keyframes", "set_surface", "create_node", "frame_camera",
            "render_image", "export_to_blender", "load_from_blender", "set_environment",
            "send_to_blender", "wait_for_job"} | CONFIRMED  # S9, D6 to D19, S18; S17 and M17: its cancel stops a render
# D5; D12 overwrites saved clothing with replace
DESTRUCTIVE = {"run_daz_script", "load_from_blender"} | CONFIRMED
SHOW, PRESET = "DSONCharacterShowLoadDlg", "DSONCharacterLoadAsPreset"


def bone(name, *children, **kw):
    return {"name": name, "cls": "DzBone", "children": list(children), **kw}


def scene():
    """A figure with bones and a hat parented to its head bone, clothing fitted to it, a camera, two lights (a light
    is a camera in Daz Studio), a group with two props of the same name, and an editor node."""
    return {"file": "C:/scenes/test.duf", "needsSave": True, "nodes": [
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure", "selected": True,
         "object": {"vertices": 25182, "materials": 18, "modifiers": [
             {"name": "body_bs_Smile", "props": [{"name": "body_bs_Smile", "label": "Smile", "value": 0.5,
                                                   "path": "Morphs/Expressions"}]},
             {"name": "body_ctrl_Erc", "props": [{"name": "body_ctrl_Erc", "label": "Driven", "value": 0.3,
                                                   "raw": 0}]}]},
         "props": [{"name": "Visible", "cls": "DzBoolProperty", "value": 1, "def": 1},
                   {"name": "XTranslate", "label": "X Translate", "value": 12.5, "min": -10000, "max": 10000}],
         "children": [bone("hip", bone("pelvis"), bone("head", {"name": "Hat", "label": "Hat", "id": 30,
                                                                 "object": {"vertices": 8}}), id=11)]},
        {"name": "Shirt", "label": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9", "object": {},
         "children": [bone("hip", id=21)]},
        {"name": "Camera", "label": "Camera 1", "id": 40, "cls": "DzBasicCamera"},
        {"name": "Spot", "label": "\u805a\u5149\u706f", "id": 50, "cls": "DzSpotLight", "hidden": True},
        {"name": "Sun", "id": 51, "cls": "DzDistantLight"},
        {"name": "Group", "id": 60, "cls": "DzGroupNode", "children": [
            {"name": "Cube", "label": "Cube", "id": 61, "object": {}},
            {"name": "Box", "label": "Cube", "id": 63, "object": {}},
            {"name": "Sub", "id": 64, "cls": "DzGroupNode", "children": [{"name": "Cube", "id": 62, "object": {}}]}]},
        {"name": "Manip", "id": 70, "editor": True},
    ]}


EXPRESSIONS = "Pose Controls/Head/Expressions"


def dial(modifier, label, group, value=0, **kw):
    """A morph dial as Genesis 9 has them: a modifier named after the morph, whose one property is named "Value"."""
    return {"name": modifier, "props": [{"name": "Value", "label": label, "path": group, "value": value, **kw}]}


def morph_scene():
    """Genesis 9 with morph dials (all named "Value", one hidden with a label another has, one labelled in Chinese
    as DAZ汉化 shows it), a bone, a hat parented to a bone, a shirt fitted (parented) to the figure with an
    auto-follow copy of a dial, and a chair that is not a figure."""
    return [
        {"name": "Genesis9", "label": "Genesis 9", "id": 10, "cls": "DzFigure",
         "props": [{"name": "XTranslate", "label": "X Translate", "path": "General/Transforms/Translation",
                    "value": 12.5, "min": -10000, "max": 10000},
                   {"name": "Visible", "cls": "DzBoolProperty", "value": 1, "def": 1, "path": "General/Display"},
                   {"name": "Note", "label": "Smile note", "cls": "DzStringProperty", "value": "x"}],
         "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS, 0.5, max=1, clamped=True),
                                  dial("body_bs_SmileOpen", "Smile Open", EXPRESSIONS),
                                  dial("head_bs_Smile_HD", "Smile", EXPRESSIONS, hidden=True),
                                  dial("body_ctrl_Hunch", "\u9a7c\u80cc", "Actor/Body", 0.2)]},
         "children": [bone("hip", bone("head", {"name": "Hat", "id": 30,
                                                "object": {"modifiers": [dial("Brim", "Brim Width", "Morphs")]}}),
                           id=11, props=[{"name": "XRotate", "label": "Bend", "path": "General/Transforms/Rotation",
                                          "min": -45, "max": 45, "clamped": True}]),
                      {"name": "Shirt", "label": "Shirt", "id": 20, "cls": "DzFigure", "follow": "Genesis9",
                       "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS)]},
                       "children": [bone("hip", id=21)]}]},
        {"name": "Chair", "id": 40, "object": {"modifiers": [dial("body_bs_Smile", "Smile", EXPRESSIONS)]}},
    ]


def surface_scene():
    """A figure with two Iray Uber surfaces (Head's labels in Chinese, as DAZ汉化 shows them) and a prop without
    surfaces. Iray's colours are float colours (linear); Line Preview Color is an 8-bit one (gamma 2.2)."""
    body = [{"name": "Diffuse Color", "label": "Base Color", "cls": "DzFloatColorProperty", "fcolor": [0.5, 0.4, 0.3],
             "map": "C:/tex/body.png"},
            {"name": "Glossy Roughness", "value": 0.5, "min": 0, "max": 1, "clamped": True, "map": None},
            {"name": "Base Mixing", "cls": "DzEnumProperty", "value": 0,
             "items": ["PBR Metallicity/Roughness", "PBR Specular/Glossiness", "Weighted"]},
            {"name": "Thin Walled", "cls": "DzBoolProperty", "value": 0},
            {"name": "SubD Displacement Level", "cls": "DzIntProperty", "value": 0, "min": 0, "max": 12,
             "clamped": True},
            {"name": "Line Preview Color", "cls": "DzColorProperty", "color": [255, 0, 0]},
            {"name": "Normal Map", "value": 1, "max": 10, "map": None},
            {"name": "Overlay", "cls": "DzImageProperty"},
            {"name": "Glossy Color", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1], "hidden": True},
            {"name": "Fixed", "value": 0, "locked": True},
            {"name": "Tags", "cls": "DzStringProperty", "value": "skin"}]
    head = [{"name": "Diffuse Color", "label": "\u57fa\u672c\u989c\u8272", "cls": "DzFloatColorProperty",
             "fcolor": [0.5, 0.4, 0.3]},
            {"name": "Glossy Roughness", "value": 0.6, "min": 0, "max": 1, "clamped": True}]
    return [{"name": "Genesis9", "id": 10, "cls": "DzFigure",
             "object": {"surfaces": [{"name": "Body", "props": body}, {"name": "Head", "label": "\u5934", "props": head}]}},
            {"name": "Cube", "id": 20, "object": {}}]


@unittest.skipUnless(NODE, "node not found")
class DazScriptTest(unittest.TestCase):
    def run_tool(self, tool, arguments=None, raw=True, viewport=None, nodes=None, job=None, **extra):
        """`extra`: more of the case (content, settings, documents, render; see tests/daz_stub.js); `job`: keys of
        the job to change (mailbox, resultsDir)."""
        tmp = tempfile.mkdtemp(prefix="dbmcp-dsa-")
        self.addCleanup(shutil.rmtree, tmp, True)
        results = os.path.join(tmp, "results")
        os.mkdir(results)
        case = {"job": {"tool": tool, "argumentsJson": json.dumps(arguments or {}), "resultsDir": results,
                        "outFile": os.path.join(tmp, "out.json"), "appVersion": "6.26.2026.30901",
                        "pluginVersion": "0.1.0", "pid": 4242, "mailbox": "C:/m", "rawScripts": raw, **(job or {})},
                "scene": scene() if nodes is None else {"nodes": nodes}, "viewport": viewport or {}, **extra}
        path = os.path.join(tmp, "case.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(case, f)
        r = subprocess.run([NODE, STUB, SCRIPT, path], capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def ok(self, tool, arguments=None, **kw):
        got = self.run_tool(tool, arguments, **kw)
        self.assertTrue(got["out"]["ok"], got["out"])
        return got

    def text(self, tool, arguments=None, **kw):
        blocks = self.ok(tool, arguments, **kw)["out"]["content"]
        self.assertEqual(blocks[-1]["type"], "text")
        return json.loads(blocks[-1]["text"])

    def error(self, tool, arguments=None, **kw):
        out = self.run_tool(tool, arguments, **kw)["out"]
        self.assertFalse(out["ok"])
        return out["error"]

    def test_script_text(self):
        # rule D3: one ASCII file (DzFile and the DLL's resource) that parses as JavaScript
        with open(SCRIPT, "rb") as f:
            data = f.read()
        self.assertTrue(data.isascii())
        tmp = tempfile.mkdtemp(prefix="dbmcp-dsa-")
        self.addCleanup(shutil.rmtree, tmp, True)
        copy = os.path.join(tmp, "dbmcp_tools.js")
        shutil.copyfile(SCRIPT, copy)
        r = subprocess.run([NODE, "--check", copy], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_app_info(self):
        # rule S15: the content directories search_content searches come from Daz Studio, slashes forward
        info = self.text("get_app_info", raw=False, content={"dirs": ["C:\\Lib", "D:/Other Lib"], "loads": {}})
        self.assertEqual((info["app"], info["pid"], info["scene"], info["raw_script"]),
                         ("DAZ Studio", 4242, "C:/scenes/test.duf", False))
        self.assertEqual(info["content_directories"], ["C:/Lib", "D:/Other Lib"])

    def test_scene_summary(self):
        # rule D3: tree order, bones counted not listed, lights before cameras, editor nodes left out
        s = self.text("get_scene_summary")
        rows = s["nodes"]
        self.assertEqual([r["path"] for r in rows],
                         ["Genesis9", "Genesis9/hip/head/Hat", "Shirt", "Camera", "Spot", "Sun", "Group",
                          "Group/Cube", "Group/Box", "Group/Sub", "Group/Sub/Cube"])
        kinds = {r["path"]: r["kind"] for r in rows}
        self.assertEqual((kinds["Genesis9"], kinds["Genesis9/hip/head/Hat"], kinds["Camera"], kinds["Spot"],
                          kinds["Sun"], kinds["Group"]), ("figure", "prop", "camera", "light", "light", "group"))
        self.assertEqual(s["counts"], {"nodes": 11, "figures": 2, "props": 4, "cameras": 1, "lights": 2, "bones": 4})
        first = rows[0]
        self.assertEqual((first["id"], first["label"], first["bones"], first["selected"]), (10, "Genesis 9", 3, True))
        self.assertNotIn("type", first)  # a figure is a DzFigure (rule S20)
        self.assertEqual(rows[3]["type"], "DzBasicCamera")
        self.assertEqual(rows[2]["fitted_to"], "Genesis9")
        self.assertTrue(rows[4]["hidden"])
        self.assertEqual(rows[4]["label"], "\u805a\u5149\u706f")  # non-ASCII survives the ASCII result file
        self.assertNotIn("hidden", rows[3])
        self.assertEqual((s["selection"], s["primary_selection"]), (["Genesis9"], "Genesis9"))
        self.assertNotIn("truncated", s)  # false flags are left out (rule S20)
        self.assertEqual(s["scene"], {"file": "C:/scenes/test.duf", "needs_save": True, "frame": 0})
        short = self.text("get_scene_summary", {"max_nodes": 3})
        self.assertEqual((len(short["nodes"]), short["truncated"], short["counts"]["nodes"]), (3, True, 11))
        self.assertNotIn("shown", short)

    def test_find_node(self):
        # rule D3: #id, exact path, ancestor/name, name, label; ambiguity is an error
        def path(spec):
            return self.text("get_node_details", {"node": spec, "properties": "none"})["path"]
        self.assertEqual(path("#62"), "Group/Sub/Cube")
        self.assertEqual(path("Group/Cube"), "Group/Cube")
        self.assertEqual(path("Sub/Cube"), "Group/Sub/Cube")
        self.assertEqual(path("Genesis9/Hat"), "Genesis9/hip/head/Hat")
        self.assertEqual(path("Hat"), "Genesis9/hip/head/Hat")
        self.assertEqual(path("Box"), "Group/Box")
        self.assertEqual(path("Genesis 9"), "Genesis9")  # a label, when no name matches
        self.assertEqual(path("\u805a\u5149\u706f"), "Spot")
        e = self.error("get_node_details", {"node": "Cube"})
        self.assertEqual(e["code"], "invalid_arguments")
        self.assertIn("Group/Cube (#61)", e["message"])
        self.assertIn("Group/Sub/Cube (#62)", e["message"])
        self.assertNotIn("Box", e["message"])  # the label "Cube" is not looked at when names match
        self.assertIn("hip", self.error("get_node_details", {"node": "hip"})["message"])  # two figures' hips
        for missing in ("Nope", "#999", "Group/Nope", "Manip"):
            self.assertEqual(self.error("get_node_details", {"node": missing})["code"], "invalid_arguments", missing)
        # clothing fitted to a figure is parented to it in Daz Studio and has bones of the same names (seen live):
        # "figure/bone" is the figure's own bone, the clothing's is named through the clothing
        fitted = [{"name": "G9", "id": 1, "cls": "DzFigure", "children": [
            bone("hip", bone("l_upperarm", id=3), id=2),
            {"name": "Shirt", "id": 4, "cls": "DzFigure", "children": [
                bone("hip", bone("l_upperarm", id=6), id=5),
                {"name": "Patch", "id": 9, "cls": "DzFigure", "children": [bone("l_upperarm", id=10)]}]},
            {"name": "Lashes", "id": 7, "cls": "DzFigure", "children": [bone("head", id=8)]}]}]

        def found(spec):
            return self.text("get_node_details", {"node": spec, "properties": "none"}, nodes=fitted)["id"]
        self.assertEqual((found("G9/l_upperarm"), found("Shirt/l_upperarm"), found("G9/Shirt/l_upperarm")), (3, 6, 6))
        self.assertEqual((found("G9/hip/l_upperarm"), found("G9/Shirt/hip/l_upperarm"), found("Patch/l_upperarm")), (3, 6, 10))
        self.assertEqual(found("G9/head"), 8)  # only the child figure has one: no preference needed
        self.assertIn("3 nodes match", self.error("get_node_details", {"node": "l_upperarm"}, nodes=fitted)["message"])

    def test_node_details(self):
        # rule D3
        d = self.text("get_node_details", {"node": "Genesis9"})
        self.assertEqual((d["name"], d["label"], d["kind"], d["children"], d["bones"], d["selected"]),
                         ("Genesis9", "Genesis 9", "figure", ["hip"], 3, True))
        self.assertEqual(d["object"], {"shapes": 1, "modifiers": 2, "materials": 18, "vertices": 25182})
        # rule S20: no parent, no asset, visible, channels at rest, the total equal to the children listed
        for absent in ("parent", "asset", "visible", "visible_in_render", "channels", "children_total", "fitted_to"):
            self.assertNotIn(absent, d)
        # changed only: the user's own values, not what other properties add (ERC), nor values at their default
        self.assertEqual([(p["name"], p.get("owner")) for p in d["properties"]],
                         [("XTranslate", None), ("body_bs_Smile", "body_bs_Smile")])
        smile = d["properties"][1]
        self.assertEqual((smile["label"], smile["group"], smile["value"], smile["default"]),
                         ("Smile", "Morphs/Expressions", 0.5, 0))
        self.assertEqual(d["properties_total"], 4)
        self.assertNotIn("properties_matched", d)  # as many as are listed
        everything = self.text("get_node_details", {"node": "Genesis9", "properties": "all"})
        self.assertEqual(len(everything["properties"]), 4)
        driven = [p for p in everything["properties"] if p["name"] == "body_ctrl_Erc"][0]
        self.assertEqual((driven["value"], driven["raw"]), (0.3, 0))
        self.assertEqual([p.get("type") for p in everything["properties"]], ["bool", None, None, None])
        found = self.text("get_node_details", {"node": "Genesis9", "properties": "all", "filter": "expressions"})
        self.assertEqual([p["name"] for p in found["properties"]], ["body_bs_Smile"])
        few = self.text("get_node_details", {"node": "Genesis9", "properties": "all", "max_properties": 1})
        self.assertEqual((len(few["properties"]), few["properties_matched"]), (1, 4))
        self.assertNotIn("properties_shown", few)
        shirt = self.text("get_node_details", {"node": "Shirt", "properties": "none"})
        self.assertEqual(shirt["fitted_to"], "Genesis9")
        self.assertNotIn("properties", shirt)

    def test_property_kinds(self):
        # rule D3: enum, bool and color are int properties in Daz Studio; each is reported as itself. A float colour
        # (Iray's) is a color property: it gives its linear value as stored, not the 8-bit one
        props = [{"name": "Mode", "cls": "DzEnumProperty", "value": 2, "def": 0, "items": ["a", "b", "c"]},
                 {"name": "On", "cls": "DzBoolProperty", "value": 0, "def": 1},
                 {"name": "Tint", "cls": "DzColorProperty", "value": 255, "raw": 255, "def": 255, "color": [0, 0, 255]},
                 {"name": "Glow", "cls": "DzFloatColorProperty", "fcolor": [0.5, 0.25, 1], "fdef": [1, 1, 1]},
                 {"name": "Fog", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1], "fdef": [1, 1, 1]},
                 {"name": "Count", "cls": "DzIntProperty", "value": 3, "def": 3, "min": 1, "max": 9, "clamped": True},
                 {"name": "Free", "value": 2, "def": 1, "min": 0, "max": 9},
                 {"name": "Note", "cls": "DzStringProperty", "value": "x" * 300},
                 {"name": "Map", "value": 1, "def": 1, "map": "C:/t/diffuse.png", "locked": True, "hidden": True},
                 # Daz Studio may give a map's path with backslashes: D3 gives forward slashes, as set_surface does
                 {"name": "Bump", "value": 1, "def": 1, "map": "C:\\t\\bump.png"}]
        d = self.text("get_node_details", {"node": "N", "properties": "all"},
                      nodes=[{"name": "N", "id": 1, "props": props}])
        rows = {p["name"]: p for p in d["properties"]}
        self.assertEqual((rows["Mode"]["type"], rows["Mode"]["value"], rows["Mode"]["item"]), ("enum", 2, "c"))
        self.assertEqual((rows["On"]["type"], rows["On"]["value"]), ("bool", False))
        self.assertEqual((rows["Tint"]["type"], rows["Tint"]["value"]), ("color", [0, 0, 255]))
        self.assertEqual((rows["Glow"]["type"], rows["Glow"]["value"]), ("float_color", [0.5, 0.25, 1]))
        self.assertEqual((rows["Count"]["type"], rows["Count"]["min"], rows["Count"]["max"]), ("int", 1, 9))
        # rule S20: the default only when it differs from the value, the limits only when they apply
        self.assertNotIn("default", rows["Count"])
        self.assertEqual((rows["Free"]["value"], rows["Free"]["default"]), (2, 1))
        self.assertNotIn("min", rows["Free"])
        self.assertTrue(rows["Note"]["value"].endswith("...[cut]"))
        self.assertEqual((rows["Map"]["map"], rows["Map"]["locked"], rows["Map"]["hidden"]),
                         ("C:/t/diffuse.png", True, True))
        self.assertEqual(rows["Bump"]["map"], "C:/t/bump.png")
        changed = self.text("get_node_details", {"node": "N"}, nodes=[{"name": "N", "id": 1, "props": props}])
        self.assertEqual([p["name"] for p in changed["properties"]], ["Mode", "On", "Glow", "Free"])

    def test_capture(self):
        # rule D4: scaled to max_size keeping the aspect, JPEG 85 by default, [image, text]
        got = self.ok("capture_viewport", viewport={"width": 2048, "height": 1024, "color": [90, 90, 90]})
        image, info = got["out"]["content"]
        self.assertEqual(image, {"type": "image", "file": "viewport.jpg", "mime_type": "image/jpeg"})
        self.assertEqual([(s["format"], s["quality"], s["width"], s["height"]) for s in got["saved"]],
                         [("JPG", 85, 1024, 512)])
        self.assertTrue(got["saved"][0]["path"].endswith("viewport.jpg"))
        info = json.loads(info["text"])
        self.assertEqual((info["width"], info["height"], info["captured"]), (1024, 512, [2048, 1024]))
        png = self.ok("capture_viewport", {"format": "png", "max_size": 4000},
                      viewport={"width": 800, "height": 600, "color": [0, 0, 30]})
        self.assertEqual(png["out"]["content"][0]["mime_type"], "image/png")
        self.assertEqual([(s["format"], s["width"]) for s in png["saved"]], [("PNG", 800)])  # never scaled up
        self.assertIn("black", self.error("capture_viewport", viewport={"width": 640, "height": 480})["message"])
        e = self.error("capture_viewport", viewport={"width": 1, "height": 1, "isNull": True})
        self.assertEqual(e["code"], "failed")

    def test_raw_script(self):
        # rule D5: value as JSON, print collected, one undo step also on failure, off means disabled
        got = self.ok("run_daz_script", {"code": "print('a', 1); var n = Scene.getNodeList().length; ({n: n})"})
        self.assertEqual(json.loads(got["out"]["content"][0]["text"]), {"value": {"n": 16}, "printed": "a 1"})
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP script"])
        self.assertEqual(got["printed"], [])  # nothing reached Daz Studio's own print
        got = self.ok("run_daz_script", {"code": "[Scene.findNodeByElementID(10), 2]"})
        self.assertEqual(json.loads(got["out"]["content"][0]["text"]),
                         {"value": [{"class": "DzFigure", "name": "Genesis9", "label": "Genesis 9", "id": 10}, 2]})
        got = self.ok("run_daz_script", {"code": "var x = 1"})
        self.assertEqual(json.loads(got["out"]["content"][0]["text"]), {"value": None})
        got = self.ok("run_daz_script", {"code": "'\u00e4' + 'x'.repeat(30000)"})
        value = json.loads(got["out"]["content"][0]["text"])["value"]
        self.assertTrue(value.startswith("\u00e4x") and value.endswith("...[cut]") and len(value) < 20100)
        got = self.run_tool("run_daz_script", {"code": "print('before'); undefinedThing.call()"})
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("undefinedThing", got["out"]["error"]["message"])
        self.assertIn("printed before the error:\nbefore", got["out"]["error"]["message"])
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP script"])
        off = self.run_tool("run_daz_script", {"code": "1"}, raw=False)
        self.assertEqual(off["out"]["error"]["code"], "disabled")
        self.assertEqual(off["undo"], [])

    def test_unknown_tool(self):
        self.assertEqual(self.error("no_such_tool")["code"], "failed")

    def folder(self):
        tmp = tempfile.mkdtemp(prefix="dbmcp-dsa-")
        self.addCleanup(shutil.rmtree, tmp, True)
        return tmp.replace("\\", "/")

    def library(self):
        """Two content directories with a few files (empty: the stand-in loads what the case says), and a file
        outside both."""
        root = self.folder()
        for rel in ("lib/People/Genesis 9/Genesis 9.duf", "lib/People/Genesis 9/Clothing/Jacket.duf",
                    "lib/People/Genesis 9/Poses/Sit.duf", "lib/People/Genesis 9/Broken.duf", "lib/People/Genesis 9/Ty.duf",
                    "lib/People/Genesis 9/x.dsf", "other/Props/Chair.duf", "outside.duf"):
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            open(os.path.join(root, rel), "w").close()
        return root, [root + "/lib", root + "/other"]

    def test_load_content(self):
        # rules D6 and D7: one undo step; the target alone selected; the "new figure or preset?" question answered in
        # advance and the user's own settings put back, also when the load fails
        root, dirs = self.library()
        g9 = dirs[0] + "/People/Genesis 9/Genesis 9.duf"
        sit = dirs[0] + "/People/Genesis 9/Poses/Sit.duf"
        loads = {g9: {"ok": True, "nodes": [{"name": "Genesis9", "label": "Genesis 9 (2)", "cls": "DzFigure",
                                             "object": {}, "children": [bone("hip", bone("pelvis"))]}]},
                 dirs[0] + "/People/Genesis 9/Clothing/Jacket.duf": {
                     "ok": True, "parent": "selection",
                     "nodes": [{"name": "Jacket", "cls": "DzFigure", "object": {}, "children": [bone("hip")]}]},
                 sit: {"ok": True, "apply": {"XTranslate": 5}},
                 dirs[0] + "/People/Genesis 9/Ty.duf": {  # a character swapping an add-on, as seen live
                     "ok": True, "parent": "selection", "nodes": [{"name": "Brows", "cls": "DzFigure"}], "remove": ["Hat"]},
                 dirs[1] + "/Props/Chair.duf": {"ok": True, "nodes": [{"name": "Chair", "object": {}}]},
                 dirs[0] + "/People/Genesis 9/Broken.duf": {"ok": False, "nodes": [{"name": "Half", "object": {}}]}}
        content = {"dirs": dirs, "loads": loads}

        got = self.ok("load_content", {"path": "/People/Genesis 9/Genesis 9.duf"}, content=content)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["file"], [a["label"] for a in r["added"]], r["added_total"], r["target"]),
                         ("/People/Genesis 9/Genesis 9.duf", ["Genesis 9 (2)"], 3, None))
        self.assertNotIn("note", r)
        self.assertNotIn("removed_total", r)
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP load_content"])
        load = got["loads"][0]
        self.assertEqual((load["file"], load["merge"], load["hold"]), (g9, True, True))
        self.assertEqual((load["selection"], load["selected"]), (None, []))  # Genesis9 was selected: not any more
        self.assertEqual(load["settings"], {SHOW: "false", PRESET: "false"})
        self.assertEqual(got["settings"], {})  # absent before, absent after
        self.assertGreater(got["events"], 0)

        got = self.ok("load_content", {"path": "People/Genesis 9/Clothing/Jacket.duf", "target": "Genesis 9"},
                      content=content, settings={SHOW: "true", PRESET: "false"})
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(([a["path"] for a in r["added"]], r["added_total"], r["target"]),
                         (["Genesis9/Jacket"], 2, "Genesis9"))
        load = got["loads"][0]
        self.assertEqual((load["selection"], load["selected"]), ("Genesis9", ["Genesis9"]))
        self.assertEqual(load["settings"], {SHOW: "false", PRESET: "true"})
        self.assertEqual(got["settings"], {SHOW: "true", PRESET: "false"})  # the user's own answers are back

        got = self.ok("load_content", {"path": sit.replace("/", "\\"), "target": "#10"}, content=content)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["file"], r["added"], r["added_total"]), ("/People/Genesis 9/Poses/Sit.duf", [], 0))
        self.assertIn("applied to target", r["note"])
        self.assertEqual([n for n in got["state"] if n["id"] == 10][0]["props"]["XTranslate"], 5)
        r = self.text("load_content", {"path": "/People/Genesis 9/Ty.duf", "target": "Genesis9"}, content=content)
        self.assertEqual(([a["path"] for a in r["added"]], r["added_total"], r["removed_total"]),
                         (["Genesis9/Brows"], 1, 1))  # the hat went
        r = self.text("load_content", {"path": "/Props/Chair.duf"}, content=content)  # the second directory
        self.assertEqual([a["path"] for a in r["added"]], ["Chair"])

        for path, words in [("/People/Genesis 9/x.dsf", ".duf files only"),
                            ("/People/../People/Genesis 9/Genesis 9.duf", "'..'"),
                            (root + "/outside.duf", "not inside a content directory"),
                            ("/People/Nope.duf", "no file"), (dirs[0] + "/People/Nope.duf", "no file")]:
            got = self.run_tool("load_content", {"path": path}, content=content, settings={SHOW: "true"})
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", path)
            self.assertIn(words, got["out"]["error"]["message"], path)
            self.assertEqual((got["loads"], got["undo"], got["settings"]), ([], [], {SHOW: "true"}), path)
        got = self.run_tool("load_content", {"path": "/Props/Chair.duf", "target": "Nope"}, content=content)
        self.assertEqual((got["out"]["error"]["code"], got["loads"]), ("invalid_arguments", []))
        # Daz Studio reports a failed load: the undo step is cancelled (taking back what it added), settings go back
        got = self.run_tool("load_content", {"path": "/People/Genesis 9/Broken.duf"}, content=content,
                            settings={PRESET: "true"})
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertEqual((got["undo"], got["settings"]), (["hold", "cancel"], {PRESET: "true"}))

    def test_set_properties(self):
        # rules D6 and D8: names, then names ignoring case, then labels; every change checked before any is made;
        # limits reported; one undo step, cancelled when a change fails part-way
        props = [{"name": "Mode", "cls": "DzEnumProperty", "value": 0,
                  "items": ["Dome and Scene", "Dome Only", "Sun-Sky Only", "Scene Only"]},
                 {"name": "On", "cls": "DzBoolProperty", "value": 0},
                 {"name": "Tint", "cls": "DzColorProperty", "value": 0, "color": [255, 255, 255]},
                 {"name": "Sky", "cls": "DzFloatColorProperty", "fcolor": [1, 1, 1]},
                 {"name": "Count", "cls": "DzIntProperty", "value": 3, "min": 1, "max": 9, "clamped": True},
                 {"name": "Bend", "label": "弯曲", "value": 0, "min": -135, "max": 20, "clamped": True},
                 {"name": "Free", "value": 0, "min": 0, "max": 1},
                 {"name": "Dial", "alias": True, "value": 0},
                 {"name": "Note", "cls": "DzStringProperty", "value": "x"},
                 {"name": "Fixed", "value": 1, "locked": True},
                 {"name": "Point At", "cls": "DzNumericNodeProperty", "value": 0},
                 {"name": "Twin"}, {"name": "Twin"}, {"name": "Flaky", "broken": True}]
        modifier = {"name": "m", "props": [{"name": "body_bs_Smile", "label": "Smile", "value": 0, "erc": 0.25},
                                           {"name": "Dial", "value": 0}]}
        nodes = [{"name": "N", "id": 1, "props": props, "object": {"modifiers": [modifier]}}]
        changes = [{"node": "N", "property": "Mode", "value": 3},
                   {"node": "N", "property": "on", "value": True},  # a name, ignoring case
                   {"node": "N", "property": "Tint", "value": [10, 20, 30]},
                   {"node": "N", "property": "Count", "value": 12},
                   {"node": "N", "property": "弯曲", "value": -20},  # a label
                   {"node": "N", "property": "Free", "value": 3},  # not clamped: kept as given
                   {"node": "N", "property": "body_bs_Smile", "value": 0.5},  # a morph on the figure's object
                   {"node": "N", "property": "Dial", "value": 0.4},  # the alias gives way
                   {"node": "#1", "property": "Count", "value": 5},
                   {"node": "N", "property": "Sky", "value": [0.5, 0.25, 0]}]  # a float colour: linear
        got = self.ok("set_properties", {"changes": changes}, nodes=nodes)
        rows = json.loads(got["out"]["content"][0]["text"])["changed"]
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP set_properties"])
        # rule D18: a modifier's property is reported as its address, "<modifier>/<name>"
        self.assertEqual([(r["property"], r["before"], r["after"]) for r in rows],
                         [("Mode", 0, 3), ("On", False, True), ("Tint", [255, 255, 255], [10, 20, 30]),
                          ("Count", 3, 9), ("Bend", 0, -20), ("Free", 0, 3), ("m/body_bs_Smile", 0.25, 0.75),
                          ("m/Dial", 0, 0.4), ("Count", 9, 5), ("Sky", [1, 1, 1], [0.5, 0.25, 0])])
        self.assertEqual((rows[0]["item"], rows[4]["label"], rows[6]["raw"]), ("Scene Only", "弯曲", 0.5))
        self.assertEqual((rows[3]["requested"], rows[3]["clamped"], rows[3]["min"], rows[3]["max"]), (12, True, 1, 9))
        self.assertNotIn("clamped", rows[5])
        state = got["state"][0]["props"]
        self.assertEqual((state["Mode"], state["On"], state["Tint"], state["Count"], state["Bend"],
                          state["body_bs_Smile"], state["Dial"], state["Sky"]),
                         (3, 1, [10, 20, 30], 5, -20, 0.5, 0.4, [0.5, 0.25, 0]))
        # a float beyond its limits: Daz Studio would keep the raw value it is given (measured), so the limit is set
        got = self.ok("set_properties", {"changes": [{"node": "N", "property": "Bend", "value": -200}]}, nodes=nodes)
        row = json.loads(got["out"]["content"][0]["text"])["changed"][0]
        self.assertEqual((row["after"], row["requested"], row["clamped"], row["min"], row["max"]),
                         (-135, -200, True, -135, 20))
        self.assertNotIn("raw", row)
        self.assertEqual(got["state"][0]["props"]["Bend"], -135)

        bad = [({"node": "N", "property": "Mode", "value": 4}, "item index: 0 Dome and Scene, 1 Dome Only"),
               ({"node": "N", "property": "Mode", "value": 1.5}, "item index"),
               ({"node": "N", "property": "On", "value": 1}, "true or false"),
               ({"node": "N", "property": "Tint", "value": [1, 2]}, "[r, g, b]"),
               ({"node": "N", "property": "Tint", "value": [1, 2, 256]}, "[r, g, b]"),
               ({"node": "N", "property": "Sky", "value": [10, 20, 30]}, "linear colour [r, g, b], each 0 to 1"),
               ({"node": "N", "property": "Sky", "value": [0.5, 0.5]}, "linear colour"),
               ({"node": "N", "property": "Count", "value": 2.5}, "whole number"),
               ({"node": "N", "property": "Bend", "value": True}, "must be a number"),
               ({"node": "N", "property": "Note", "value": 1}, "DzStringProperty"),
               ({"node": "N", "property": "Point At", "value": 1}, "DzNumericNodeProperty"),
               ({"node": "N", "property": "Fixed", "value": 0}, "locked"),
               ({"node": "N", "property": "Twin", "value": 0}, "2 properties"),
               ({"node": "N", "property": "mod", "value": 0}, "names that contain it: Mode"),
               ({"node": "N", "property": "zzz", "value": 0}, "get_node_details"),
               ({"node": "Nope", "property": "Mode", "value": 0}, "no node")]
        for change, words in bad:
            got = self.run_tool("set_properties", {"changes": [{"node": "N", "property": "Free", "value": 1}, change]},
                                nodes=nodes)
            message = got["out"]["error"]["message"]
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", change)
            self.assertTrue(message.startswith("changes[1]: "), message)
            self.assertIn(words, message)
            self.assertEqual((got["undo"], got["state"][0]["props"]["Free"]), ([], 0), change)  # nothing changed
        got = self.run_tool("set_properties", {"changes": [{"node": "N", "property": "Free", "value": 1},
                                                           {"node": "N", "property": "Flaky", "value": 1}]}, nodes=nodes)
        self.assertEqual((got["out"]["error"]["code"], got["undo"]), ("failed", ["hold", "cancel"]))
        # rule D8: on a keyed property, or at a frame other than 0, Daz Studio keys the current frame: said
        keyed = [{"name": "N", "id": 1, "props": [{"name": "Free", "value": 0, "max": 9, "keys": [[0, 0], [1600, 5]]},
                                                   {"name": "Still", "value": 0, "max": 9}]}]
        for time, still in ((0, None), (480, 3)):
            got = self.ok("set_properties", {"changes": [{"node": "N", "property": "Free", "value": 2},
                                                         {"node": "N", "property": "Still", "value": 1}]},
                          nodes=keyed, timeline={"time": time})
            rows = json.loads(got["out"]["content"][0]["text"])["changed"]
            self.assertEqual([r.get("keyed_frame") for r in rows], [time / 160, still])
            keys = got["state"][0].get("keys", {})
            self.assertIn([time, 2, 2], keys["Free"])
            self.assertEqual(keys.get("Still"), None if time == 0 else [[0, 0, 2], [480, 1, 2]])

    def test_set_keyframes(self):
        # rules D6 and D17: keys at frames (the property's own value, limits applied), removing keys in a range, the
        # timeline first; one undo step
        props = [{"name": "XRotate", "value": 0, "min": -45, "max": 45, "clamped": True},
                 {"name": "YRotate", "value": 0, "min": -180, "max": 180, "keys": [[0, 0], [800, 10], [1600, 20],
                                                                                    [3200, 40]]},
                 {"name": "Visible", "cls": "DzBoolProperty", "value": 1},
                 {"name": "Fixed", "value": 0, "fixed": True}, {"name": "Locked", "value": 0, "locked": True}]
        modifier = {"name": "m", "props": [{"name": "body_bs_Smile", "value": 0, "max": 1, "erc": 0.25}]}
        nodes = [{"name": "N", "id": 1, "props": props, "object": {"modifiers": [modifier]}}]
        args = {"keys": [{"node": "N", "property": "XRotate", "frames": [0, 10, 30], "values": [5, 60, -10]},
                         {"node": "N", "property": "YRotate", "remove": [5, 10]},
                         {"node": "#1", "property": "body_bs_Smile", "frames": [10, 20], "values": [1, 0.5]}],
                "interpolation": "linear"}
        got = self.ok("set_keyframes", args, nodes=nodes)
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP set_keyframes"])
        out = json.loads(got["out"]["content"][0]["text"])
        rows = out["keys"]
        self.assertEqual([(k["frame"], k["before"], k["after"]) for k in rows[0]["keyed"]],
                         [(0, 0, 5), (10, 5, 45), (30, 45, -10)])  # 60 is beyond the limits: 45
        self.assertEqual((rows[0]["keyed"][1]["requested"], rows[0]["min"], rows[0]["max"]), (60, -45, 45))
        self.assertNotIn("requested", rows[0]["keyed"][0])
        self.assertEqual((rows[0]["keys"], rows[0]["frames"]), (3, [0, 30]))
        self.assertEqual((rows[1]["removed"], rows[1]["keys"], rows[1]["frames"]), (2, 2, [0, 20]))
        self.assertNotIn("keyed", rows[1])
        self.assertEqual([(k["frame"], k["after"]) for k in rows[2]["keyed"]], [(10, 1), (20, 0.5)])  # own values
        self.assertEqual((rows[2]["keys"], rows[2]["frames"]), (3, [0, 20]))  # the old value stays as a key at 0
        self.assertNotIn("timeline", out)
        keys = got["state"][0]["keys"]
        self.assertEqual(keys["XRotate"], [[0, 5, 0], [1600, 45, 0], [4800, -10, 0]])  # linear, as asked
        self.assertEqual(keys["YRotate"], [[0, 0, 2], [3200, 40, 2]])
        self.assertEqual(keys["body_bs_Smile"], [[0, 0, 2], [1600, 1, 0], [3200, 0.5, 0]])
        self.assertEqual(got["timeline"]["time"], 0)
        # get_node_details: keyed properties count as changed and give their keys
        details = self.text("get_node_details", {"node": "N"}, nodes=nodes)
        self.assertEqual({p["name"]: (p["keys"], p["frames"]) for p in details["properties"] if "keys" in p},
                         {"YRotate": (4, [0, 20])})
        # removing every key leaves the property without animation, with no key at all (measured, the stub's note);
        # a range without keys removes none
        got = self.ok("set_keyframes", {"keys": [{"node": "N", "property": "YRotate", "remove": [0, 20]},
                                                 {"node": "N", "property": "XRotate", "remove": [0, 99]}]}, nodes=nodes)
        rows = json.loads(got["out"]["content"][0]["text"])["keys"]
        self.assertEqual([(r["removed"], r["keys"]) for r in rows], [(4, 0), (0, 0)])
        self.assertEqual(got["state"][0]["keys"], {"YRotate": []})

    def test_set_keyframes_timeline(self):
        # rule D17: the timeline is set first (keys then fall on the new frames); one undo takes back a play range
        # wider than the new range: the range is widened, the play range set, then the range narrowed
        nodes = [{"name": "N", "id": 1, "props": [{"name": "XRotate", "value": 0, "min": -90, "max": 90}]}]
        old = {"step": 160, "anim": [0, 4800 * 4], "play": [480, 4800 * 3], "time": 0}
        args = {"timeline": {"fps": 24, "range": [0, 48], "frame": 12},
                "keys": [{"node": "N", "property": "XRotate", "frames": [24], "values": [30]}]}
        got = self.ok("set_keyframes", args, nodes=nodes, timeline=old)
        out = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(out["timeline"], {"before": {"fps": 30, "range": [0, 120], "play_range": [3, 90], "frame": 0},
                                           "after": {"fps": 24, "range": [0, 48], "play_range": [0, 48], "frame": 12}})
        self.assertEqual(got["timeline"], {"step": 200, "anim": [0, 9600], "play": [0, 9600], "time": 2400})
        self.assertEqual(got["timelineCalls"], [["anim", 0, 19200], ["play", 0, 9600], ["anim", 0, 9600]])
        self.assertEqual(got["state"][0]["keys"]["XRotate"], [[0, 0, 2], [4800, 30, 2]])  # frame 24 at 24 fps
        self.assertIn("other frames", out["note"])
        self.assertNotIn("warning", out)
        # a play range of its own, inside the range; a frame rate that is not a whole number of ticks
        got = self.ok("set_keyframes", {"timeline": {"fps": 7, "range": [10, 20], "play_range": [12, 15]}},
                      nodes=nodes, timeline=old)
        out = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(got["timeline"]["step"], 686)
        self.assertEqual((out["timeline"]["after"]["range"], out["timeline"]["after"]["play_range"]), ([10, 20], [12, 15]))
        self.assertIn("6.997 fps", out["warning"])
        self.assertEqual(out["keys"], [])

    def test_set_keyframes_checks_first(self):
        # rule D17: every item is checked before anything changes; one bad item changes nothing
        props = [{"name": "XRotate", "value": 0, "min": -90, "max": 90}, {"name": "YRotate", "value": 0},
                 {"name": "Visible", "cls": "DzBoolProperty", "value": 1},
                 {"name": "Fixed", "value": 0, "fixed": True}, {"name": "Locked", "value": 0, "locked": True}]
        nodes = [{"name": "N", "id": 1, "props": props}]
        good = {"node": "N", "property": "XRotate", "frames": [1], "values": [2]}
        bad = [({"node": "N", "property": "Visible", "frames": [1], "values": [1]}, "DzBoolProperty"),
               ({"node": "N", "property": "Fixed", "frames": [1], "values": [1]}, "cannot be animated"),
               ({"node": "N", "property": "Locked", "frames": [1], "values": [1]}, "locked"),
               ({"node": "N", "property": "XRotate", "frames": [1, 2], "values": [1]}, "same length"),
               ({"node": "N", "property": "XRotate", "frames": [1, 1], "values": [1, 2]}, "frame 1 is given twice"),
               ({"node": "N", "property": "XRotate", "frames": [1.5], "values": [1]}, "whole frame"),
               ({"node": "N", "property": "XRotate", "frames": [1], "values": [True]}, "must be a number"),
               ({"node": "N", "property": "XRotate"}, "remove, or both"),
               ({"node": "N", "property": "XRotate", "remove": [5, 2]}, "first not after last"),
               ({"node": "N", "property": "Nope", "frames": [1], "values": [1]}, "no property"),
               ({"node": "#1", "property": "XRotate", "frames": [3], "values": [1]}, "same property as keys[0]")]
        for item, words in bad:
            got = self.run_tool("set_keyframes", {"keys": [good, item]}, nodes=nodes)
            message = got["out"]["error"]["message"]
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", item)
            self.assertTrue(message.startswith("keys[1]"), message)
            self.assertIn(words, message)
            self.assertEqual((got["undo"], got["state"][0].get("keys")), ([], None), item)  # nothing changed
        cases: list[tuple[dict[str, Any], str]] = [
            ({}, "nothing to do"), ({"keys": [good], "interpolation": "bezier"}, "one of tcb"),
            ({"keys": [good], "timeline": {"range": [9, 3]}}, "timeline.range"),
            ({"keys": [good], "timeline": {"fps": 0}}, "timeline.fps"),
            ({"keys": [dict(good, frames=list(range(600)), values=[0] * 600),
                       dict(good, property="YRotate", frames=list(range(401)), values=[0] * 401)]},
             "1001 keys in one call: at most 1000")]
        for args, words in cases:
            if "keys" in args:  # with a new frame rate, which must not be set either
                timeline: dict[str, Any] = {"fps": 24}
                timeline.update(args.get("timeline", {}))
                args = dict(args, timeline=timeline)
            got = self.run_tool("set_keyframes", args, nodes=nodes)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual((got["undo"], got["timeline"]["step"]), ([], 160))  # the timeline too

    def test_create_node(self):
        # rules D6 and D9: named after its kind, unique; photometric spot and point lights; placed at the viewport's
        # camera unless told otherwise; nothing made when an argument is wrong
        got = self.ok("create_node", {"kind": "spot_light", "label": "Key", "position": [10, 150, 200]},
                      nodes=[{"name": "Spotlight", "id": 5, "cls": "DzSpotLight"}])
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP create_node"])
        self.assertEqual((r["created"]["path"], r["created"]["label"], r["created"]["kind"], r["created"]["type"],
                          r["photometric"], r["position"]), ("Spotlight 2", "Key", "light", "DzSpotLight", True,
                                                             [10, 150, 200]))
        made = {n["path"]: n for n in got["state"]}["Spotlight 2"]
        self.assertEqual(made["props"]["Photometric Mode"], 1)
        r = self.text("create_node", {"kind": "camera"}, nodes=[])
        self.assertEqual((r["created"]["path"], r["created"]["label"], r["created"]["type"]),
                         ("Camera", "Camera", "DzBasicCamera"))
        self.assertEqual((r["position"], r["rotation"]), ([0, 150, 400], [-10, 0, 0]))  # the viewport's view
        self.assertNotIn("photometric", r)
        got = self.ok("create_node", {"kind": "point_light", "aim_at": "Hat", "rotation": [0, 45, 0]})
        r = json.loads(got["out"]["content"][0]["text"])
        made = {n["path"]: n for n in got["state"]}["Point Light"]
        self.assertEqual((made["aim"], r["aimed_at"], r["photometric"]), ([0.5, 0.5, 0.5], "Genesis9/hip/head/Hat", True))
        self.assertEqual((r["position"], r["rotation"]), ([0, 150, 400], [0, 45, 0]))
        self.assertNotIn("photometric", self.text("create_node", {"kind": "distant_light"}))
        r = self.text("create_node", {"kind": "null", "label": "Pivot"}, nodes=[])  # an empty node, at the origin
        self.assertEqual((r["created"]["path"], r["created"]["label"], r["created"]["type"], r["position"],
                          r["rotation"]), ("Null", "Pivot", "DzNode", [0, 0, 0], [0, 0, 0]))
        for args, words in [({"kind": "lamp"}, "kind must be one of"), ({"kind": "camera", "position": [1, 2]}, "[x, y, z]"),
                            ({"kind": "camera", "rotation": [1, "a", 3]}, "rotation[1]"),
                            ({"kind": "camera", "aim_at": "Nope"}, "no node"),
                            ({"kind": "null", "aim_at": "Hat"}, "a null cannot aim")]:
            got = self.run_tool("create_node", args)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual(got["undo"], [], args)
            self.assertNotIn("Camera 2", [n["path"] for n in got["state"]])

    def test_frame_camera(self):
        # rules D6 and D9: aimed at the centre of the combined box, framed for the render's aspect ratio; view
        # cameras refused; lights aimed only; the viewport looks through a camera, not a light
        nodes = [{"name": "Fig", "id": 1, "box": [[-50, 0, -10], [50, 170, 10]], "object": {}, "selected": True},
                 {"name": "Ball", "id": 2, "box": [[100, 0, 0], [120, 20, 20]], "object": {}},
                 {"name": "Cam", "id": 3, "cls": "DzBasicCamera", "pos": [0, 100, 500]},
                 {"name": "Spot", "id": 4, "cls": "DzSpotLight", "pos": [200, 300, 200]},
                 {"name": "Empty", "id": 5, "pos": [200, 8, 9]}]
        fixed = {"options": {"renderViewport": False}, "size": [1600, 900]}
        got = self.ok("frame_camera", {"camera": "Cam", "nodes": ["Fig", "Ball"]}, nodes=nodes, render=fixed,
                      viewport={"width": 800, "height": 600})
        r = json.loads(got["out"]["content"][0]["text"])
        cam = {n["path"]: n for n in got["state"]}["Cam"]
        self.assertEqual(cam["aim"], [35, 85, 5])
        self.assertEqual((cam["frame"]["min"], cam["frame"]["max"]), ([-50, 0, -10], [120, 170, 20]))
        self.assertAlmostEqual(cam["frame"]["aspect"], 16 / 9)
        self.assertEqual((got["undo"], got["viewportCamera"]), (["hold", "DazBlenderMCP frame_camera"], "Cam"))
        self.assertEqual((r["size"], r["nodes"], r["viewport_camera"], r["mode"]), ([170, 170, 30], ["Fig", "Ball"],
                                                                                    "Cam", "frame"))
        follows = {"options": {"renderViewport": True}}  # the render takes the viewport's size
        got = self.ok("frame_camera", {"camera": "Cam", "nodes": ["Fig"], "set_viewport": False}, nodes=nodes,
                      render=follows, viewport={"width": 800, "height": 400})
        self.assertEqual({n["path"]: n for n in got["state"]}["Cam"]["frame"]["aspect"], 2)
        self.assertEqual(got["viewportCamera"], "PerspectiveView")
        got = self.ok("frame_camera", {"camera": "Cam"}, nodes=nodes)  # the selection
        self.assertEqual({n["path"]: n for n in got["state"]}["Cam"]["aim"], [0, 85, 0])
        got = self.ok("frame_camera", {"camera": "Cam", "nodes": ["Fig", "Empty"]}, nodes=nodes)  # a point widens it
        self.assertEqual({n["path"]: n for n in got["state"]}["Cam"]["aim"], [75, 85, 0])
        got = self.ok("frame_camera", {"camera": "Spot", "nodes": ["Ball"], "mode": "aim"}, nodes=nodes)
        spot = {n["path"]: n for n in got["state"]}["Spot"]
        self.assertEqual((spot["aim"], "frame" in spot), ([110, 10, 10], False))
        self.assertEqual((got["viewportCamera"], got["undo"]), ("PerspectiveView", ["hold", "DazBlenderMCP frame_camera"]))
        for args, words in [({"nodes": ["Fig"]}, "viewport's own view"),
                            ({"camera": "Spot", "nodes": ["Ball"]}, "use mode aim"),
                            ({"camera": "Fig", "nodes": ["Ball"]}, "not a camera"),
                            ({"camera": "Cam", "nodes": ["Empty", "Spot"]}, "no size to frame"),
                            ({"camera": "Cam", "nodes": ["Nope"]}, "no node")]:
            got = self.run_tool("frame_camera", args, nodes=nodes)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual(got["undo"], [], args)
        unselected = [dict(n, selected=False) for n in nodes]
        self.assertIn("nothing to point at", self.error("frame_camera", {"camera": "Cam"}, nodes=unselected)["message"])

    def test_render_image(self):
        # rule D10: a copy of the render options writes straight to a new file; Max Time and the viewport's camera
        # are set for the render only and put back, also after a failed render; the hold is dropped, not undoable
        tmp = self.folder()
        for d in ("out", "lib"):
            os.mkdir(os.path.join(tmp, d))
        nodes = [{"name": "Cam", "id": 3, "cls": "DzBasicCamera"}, {"name": "Spot", "id": 4, "cls": "DzSpotLight"}]
        base: dict[str, Any] = {"nodes": nodes, "viewport": {"width": 800, "height": 600},
                                "documents": tmp + "/docs",
                "content": {"dirs": [tmp + "/lib"], "loads": {}},
                "render": {"size": [1920, 1080], "options": {"renderViewport": False}}}
        file = tmp + "/out/r.png"
        got = self.ok("render_image", {"file": file, "camera": "Cam", "width": 640, "height": 360, "max_seconds": 12,
                                       "preview_size": 320}, **base)
        image, info = got["out"]["content"]
        self.assertEqual(image, {"type": "image", "file": "render.jpg", "mime_type": "image/jpeg"})
        info = json.loads(info["text"])
        self.assertEqual((info["file"], info["width"], info["height"], info["max_seconds"], info["camera_name"],
                          info["renderer"]), (file, 640, 360, 12, "Cam", "NVIDIA Iray"))
        self.assertEqual(got["renders"], [{"to": 2, "file": file, "current": True, "viewport": False, "size": [640, 360],
                                           "maxTime": 12, "camera": "Cam", "live": False}])
        self.assertEqual((got["maxTime"], got["viewportCamera"], got["optionsChanged"]), (7200, "PerspectiveView", False))
        self.assertEqual(got["undo"], ["hold", "drop"])
        self.assertEqual([(s["format"], s["quality"], s["width"], s["height"]) for s in got["saved"]],
                         [("JPG", 85, 320, 180)])
        self.assertTrue(got["saved"][0]["path"].replace("\\", "/").endswith("/results/render.jpg"))
        self.assertEqual(got["timers"]["made"], 0)  # rule M17: a job that does not say where its marker is

        got = self.ok("render_image", {}, **base)  # defaults: Daz Studio's documents folder, the viewport's camera
        info = json.loads(got["out"]["content"][1]["text"])
        self.assertRegex(info["file"], r"/docs/DazBlenderMCP/renders/render-\d{8}-\d{6}\.png$")
        self.assertEqual((info["width"], info["max_seconds"], info["camera_name"]), (1920, 20, "PerspectiveView"))
        self.assertEqual(got["saved"][0]["width"], 1024)
        self.assertTrue(os.path.exists(info["file"]))
        got = self.ok("render_image", {"file": tmp + "/out/w.jpg", "width": 400},
                      **dict(base, render={"options": {"renderViewport": True}}))  # the viewport's aspect ratio
        self.assertEqual(got["renders"][0]["size"], [400, 300])

        open(tmp + "/out/old.png", "w").close()
        for args, words in [({"file": tmp + "/out/old.png"}, "never overwrites"),
                            ({"file": tmp + "/out/missing/x.png"}, "does not exist"),
                            ({"file": tmp + "/lib/x.png"}, "content directory"),
                            ({"file": "x.png"}, "absolute path"), ({"file": tmp + "/out/../x.png"}, "'..'"),
                            ({"file": tmp + "/out/x.bmp"}, ".png or .jpg"),
                            ({"camera": "Spot"}, "is a light"), ({"camera": "Nope"}, "no node")]:
            got = self.run_tool("render_image", args, **base)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertEqual((got["renders"], got["undo"]), ([], []), args)
        e = self.run_tool("render_image", {}, **dict(base, render={"noMaxTime": True}))["out"]["error"]
        self.assertEqual(e["code"], "failed")
        self.assertIn("NVIDIA Iray", e["message"])
        self.assertEqual(self.error("render_image", {}, **dict(base, render={"rendering": True}))["code"], "busy")
        got = self.run_tool("render_image", {"file": tmp + "/out/f.png", "camera": "Cam"},
                            **dict(base, render={"fail": True}))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertEqual((got["renders"][0]["maxTime"], got["renders"][0]["camera"]), (20, "Cam"))
        self.assertEqual((got["maxTime"], got["viewportCamera"], got["undo"]), (7200, "PerspectiveView", ["hold", "drop"]))

    def test_render_image_stops(self):
        # rules M17 and D10: during the render a timer looks for the request's .stop marker and stops Iray once it is
        # there; the result says stopped (not a failure), with the image Iray wrote; the settings are put back and the
        # marker removed either way; a marker that came before the render means nothing is rendered
        tmp = self.folder()
        os.mkdir(os.path.join(tmp, "out"))
        mailbox_root = tmp + "/m"
        inbox = mailbox_root + "/inbox/daz-4242"
        os.makedirs(inbox)
        os.makedirs(mailbox_root + "/results/r-1")
        marker = inbox + "/r-1.stop"
        job = {"mailbox": mailbox_root, "resultsDir": mailbox_root + "/results/r-1"}
        base: dict[str, Any] = {"nodes": [{"name": "Cam", "id": 3, "cls": "DzBasicCamera"}],
                                "viewport": {"width": 800, "height": 600}, "documents": tmp + "/docs",
                                "content": {"dirs": [], "loads": {}}, "job": job}

        def render(name, **case):
            return self.run_tool("render_image", {"file": f"{tmp}/out/{name}.png", "camera": "Cam", "width": 640,
                                                  "height": 360}, **dict(base, render=dict(size=[1920, 1080], **case)))

        got = render("whole", ticks=3)  # nobody asks: the render as before, its timer started and stopped
        self.assertTrue(got["out"]["ok"], got["out"])
        self.assertNotIn("stopped", json.loads(got["out"]["content"][1]["text"]))
        self.assertEqual(got["timers"], {"made": 1, "started": 1, "stopped": 1, "kills": 0})

        got = render("stopped", ticks=5, stopAt=1, stopFile=marker)
        self.assertTrue(got["out"]["ok"], got["out"])
        image, info = got["out"]["content"]
        self.assertEqual(image["file"], "render.jpg")
        info = json.loads(info["text"])
        self.assertEqual((info["stopped"], info["file"], info["width"], info["max_seconds"], info["camera_name"]),
                         (True, f"{tmp}/out/stopped.png", 640, 20, "Cam"))
        self.assertEqual(got["timers"], {"made": 1, "started": 1, "stopped": 1, "kills": 1})
        self.assertEqual((got["maxTime"], got["viewportCamera"], got["undo"]), (7200, "PerspectiveView", ["hold", "drop"]))
        self.assertFalse(os.path.exists(marker))

        got = render("none", ticks=5, stopAt=0, stopFile=marker, killedNoFile=True)  # Iray wrote nothing
        info = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((len(got["out"]["content"]), info["stopped"], info["file"]), (1, True, None))
        self.assertFalse(os.path.exists(marker))

        open(marker, "w").close()  # asked before the render started
        got = render("early", ticks=5)
        self.assertEqual(json.loads(got["out"]["content"][0]["text"]),
                         {"stopped": True, "file": None, "seconds": 0, "max_seconds": 20, "camera": "Cam",
                          "camera_name": "Cam", "renderer": "NVIDIA Iray"})
        self.assertEqual((got["renders"], got["undo"], got["timers"]["made"]), ([], [], 0))
        self.assertFalse(os.path.exists(marker))

    def test_export_to_blender(self):
        # rule D11: DazBlenderBridge's own exporter writes the package, found through DBB_SCRIPTS or else in a content
        # directory; the folder is new or empty and outside the content directories; slider groups are matched by key;
        # the export runs under a busy cursor, cleared also when it fails; nothing goes into the undo history;
        # animation is passed on (false unless asked for)
        tmp = self.folder()
        lib, scripts, out = tmp + "/lib", tmp + "/scripts", tmp + "/out"
        for d in (lib + "/Scripts/DazBlenderBridge", scripts, out, tmp + "/nolib", tmp + "/noscripts"):
            os.makedirs(d)
        for d in (lib + "/Scripts/DazBlenderBridge", scripts):
            open(d + "/dbb_export.js", "w").close()
        objects = [{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 25182, "morphs": 2, "hd": 0,
                    "bytes": 2 * 1048576},
                   {"id": "shirt", "type": "figure", "label": "Shirt", "vertices": 4000, "morphs": 0, "hd": 1}]
        groups = [{"key": "/Pose Controls/Head/Expressions", "count": 40}, {"key": "/Pose Controls/Hands", "count": 10}]
        bridge = {"groups": groups, "result": {"ok": True, "objects": objects, "warnings": ["w" * 400]}}
        base: dict[str, Any] = {"documents": tmp + "/docs", "content": {"dirs": [lib], "loads": {}}, "bridge": bridge}

        got = self.ok("export_to_blender", {"nodes": ["Genesis 9"], "folder": out + "/pkg/", "morphs": ["Smile"],
                                            "sliders": ["head/EXPRESSIONS"]}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["manifest"], r["folder"], r["format_version"], r["bridge_version"]),
                         (out + "/pkg/manifest.json", out + "/pkg", "0.11", "0.3.0"))
        self.assertIsNone(r["animation"])
        self.assertEqual([(o["id"], o["type"], o["vertices"], o["shape_keys"], o["hd_level"]) for o in r["objects"]],
                         [("genesis9", "figure", 25182, 2, 0), ("shirt", "figure", 4000, 0, 1)])
        self.assertEqual((r["objects_total"], r["sliders"], r["warnings_total"], r["warnings"]),
                         (2, ["/Pose Controls/Head/Expressions"], 1, ["w" * 300 + "...[cut]"]))
        self.assertEqual(r["size_mb"], 2.0)  # what the exporter wrote, its object files included
        self.assertIn("import_daz_package", r["next"])
        calls = got["bridge"]
        self.assertEqual([c["call"] for c in calls], ["require", "sliderGroups", "exportPackage"])
        self.assertEqual(calls[0]["file"], lib + "/Scripts/DazBlenderBridge/dbb_export.js")
        self.assertEqual(got["finds"], [{"path": "/Scripts/DazBlenderBridge/dbb_export.js", "dirTypes": 9}])
        export = calls[2]
        self.assertEqual((export["folder"], export["nodes"], export["morphs"], export["activeMorphs"], export["hd"],
                          export["sliders"], export["busyCursor"]),
                         (out + "/pkg", ["Genesis9"], ["Smile"], False, False, ["/Pose Controls/Head/Expressions"], True))
        self.assertIs(export["animation"], False)
        self.assertIs(export["simulation"], False)
        self.assertEqual((export["poseOnly"], export["slidersOnly"], export["allCameras"], export["allLights"]),
                         (False, False, False, False))
        self.assertNotIn("update", r)
        self.assertNotIn("cameras", r)  # none went out
        self.assertNotIn("lights", r)
        self.assertEqual(r["without_figure"], [])  # the figure went out with its shirt
        self.assertEqual((got["cursor"], got["undo"]), (["set", "clear"], []))

        # animation: asked for, it is passed on and the exporter's summary comes back; simulation (with animation)
        # is passed on too and the summary counts the vertex caches (DazBlenderBridge's plan item 10.3)
        anim = dict(bridge, result=dict(bridge["result"], animation={"fps": 30, "frames": 31, "objects": 2,
                                                                     "caches": 1, "extra": 1}))
        got = self.ok("export_to_blender", {"folder": out + "/anim", "animation": True, "simulation": True},
                      **dict(base, bridge=anim))
        self.assertEqual([(c["call"], c.get("animation"), c.get("simulation")) for c in got["bridge"]],
                         [("require", None, None), ("exportPackage", True, True)])
        self.assertEqual(json.loads(got["out"]["content"][0]["text"])["animation"],
                         {"fps": 30, "frames": 31, "objects": 2, "caches": 1})

        # rule D11: the cameras the exporter wrote (Ferry 0.4.0, DazBlenderBridge's plan item 19.1) are listed
        cams = dict(bridge, result=dict(bridge["result"], cameras=[{"id": "Camera_1", "label": "Camera 1",
                                                                    "animated": 1, "extra": 1}]))
        got = self.ok("export_to_blender", {"folder": out + "/cams"}, **dict(base, bridge=cams))
        self.assertEqual(json.loads(got["out"]["content"][0]["text"])["cameras"],
                         [{"id": "Camera_1", "label": "Camera 1", "animated": True}])

        # clothing given without the figure it is fitted to goes alone: the result names that figure, and the next
        # step says it attaches only to a figure already imported in Blender (DazBlenderBridge's plan item 12.4)
        got = self.ok("export_to_blender", {"nodes": ["Shirt"], "folder": out + "/alone"}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(r["without_figure"], [{"node": "Shirt", "figure": "Genesis9"}])
        self.assertIn("already imported", r["next"])
        self.assertEqual(got["bridge"][-1]["nodes"], ["Shirt"])

        # defaults: the selected nodes, a new folder in Daz Studio's documents folder; DBB_SCRIPTS comes first
        env = {"DBB_SCRIPTS": scripts.replace("/", "\\") + "\\"}
        got = self.ok("export_to_blender", {"active_morphs": True, "hd": True, "sliders": ["all"]}, env=env, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertRegex(r["folder"], r"/docs/DazBlenderMCP/exports/Genesis 9-\d{8}-\d{6}$")
        self.assertTrue(os.path.isfile(r["manifest"]))
        self.assertEqual((got["bridge"][0]["file"], got["finds"]), (scripts + "/dbb_export.js", []))
        export = got["bridge"][2]
        self.assertEqual((export["nodes"], export["morphs"], export["activeMorphs"], export["hd"], export["sliders"]),
                         (["Genesis9"], [], True, True, ["/Pose Controls/Head/Expressions", "/Pose Controls/Hands"]))
        os.mkdir(out + "/empty")
        self.assertEqual(self.text("export_to_blender", {"folder": out + "/empty"}, **base)["folder"], out + "/empty")

        # refused before anything is written: no export, no busy cursor, no folder made
        exports = os.listdir(tmp + "/docs/DazBlenderMCP/exports")
        open(out + "/file.txt", "w").close()
        os.mkdir(out + "/full")
        open(out + "/full/x", "w").close()
        for args, words in [({"folder": out + "/full"}, "is not empty"), ({"folder": out + "/file.txt"}, "is a file"),
                            ({"folder": out + "/missing/pkg"}, "does not exist"), ({"folder": "pkg"}, "absolute path"),
                            ({"folder": out + "/../pkg"}, "'..'"), ({"folder": lib + "/pkg"}, "content directory"),
                            ({"nodes": ["Nope"]}, "no node"), ({"sliders": ["Face"]}, "Head/Expressions, Hands"),
                            ({"simulation": True}, "simulation needs animation")]:
            got = self.run_tool("export_to_blender", args, **base)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertNotIn("exportPackage", [c["call"] for c in got["bridge"]], args)
            self.assertEqual((got["cursor"], got["undo"]), ([], []), args)
        self.assertEqual(os.listdir(tmp + "/docs/DazBlenderMCP/exports"), exports)
        e = self.error("export_to_blender", {}, nodes=[{"name": "Cube", "id": 1, "object": {}}], **base)
        self.assertEqual(e["code"], "invalid_arguments")
        self.assertIn("nothing to export: give nodes, select a figure, prop, camera or light in Daz Studio, or set "
                      "all_cameras or all_lights", e["message"])

        # DazBlenderBridge missing: from the content directories, and from a DBB_SCRIPTS without it
        for extra in ({"content": {"dirs": [tmp + "/nolib"], "loads": {}}}, {"env": {"DBB_SCRIPTS": tmp + "/noscripts"}}):
            got = self.run_tool("export_to_blender", {"folder": out + "/none"}, **dict(base, **extra))
            self.assertEqual(got["out"]["error"]["code"], "failed", extra)
            self.assertIn("DazBlenderBridge is not installed", got["out"]["error"]["message"])
            self.assertEqual((got["bridge"], got["cursor"]), ([], []))
        self.assertFalse(os.path.exists(out + "/none"))

        # the exporter fails: the busy cursor is cleared and the message names the folder
        got = self.run_tool("export_to_blender", {"folder": out + "/bad"}, **dict(base, bridge={"throws": "no mesh"}))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("no mesh", got["out"]["error"]["message"])
        self.assertIn(out + "/bad", got["out"]["error"]["message"])
        self.assertEqual(got["cursor"], ["set", "clear"])
        e = self.error("export_to_blender", {"folder": out + "/nothing"},
                       **dict(base, bridge={"result": {"ok": False, "objects": [], "warnings": ["no figure"]}}))
        self.assertEqual(e["code"], "failed")
        self.assertIn("nothing was exported: no figure", e["message"])

    def test_export_to_blender_update(self):
        # rule D11 (plan item 25): update "pose" or "sliders" has DazBlenderBridge 0.3.0's exporter write pose or slider
        # updates of the same figures already in Blender (poseOnly, slidersOnly); what does not fit an update is
        # refused before anything is exported, and so is an older DazBlenderBridge
        tmp = self.folder()
        lib, out = tmp + "/lib", tmp + "/out"
        for d in (lib + "/Scripts/DazBlenderBridge", out):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_export.js", "w").close()
        groups = [{"key": "/Pose Controls/Head/Expressions", "count": 40}]
        objects = [{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 0, "morphs": 0, "hd": 0,
                    "update": "pose"}]
        bridge = {"groups": groups, "result": {"ok": True, "objects": objects, "warnings": []}}
        base: dict[str, Any] = {"documents": tmp + "/docs", "content": {"dirs": [lib], "loads": {}}, "bridge": bridge}

        # a pose update of the shirt's figure: the shirt is not reported as sent without its figure, the default
        # folder says what the package is, the next step says it updates the figure already in Blender
        got = self.ok("export_to_blender", {"nodes": ["Shirt"], "update": "pose", "animation": True}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        export = got["bridge"][-1]
        self.assertEqual((export["poseOnly"], export["slidersOnly"], export["animation"], export["nodes"]),
                         (True, False, True, ["Shirt"]))
        self.assertEqual((r["update"], r["without_figure"]), ("pose", []))
        self.assertRegex(r["folder"], r"/docs/DazBlenderMCP/exports/Shirt-pose-\d{8}-\d{6}$")
        self.assertIn("poses the same figures already imported", r["next"])
        self.assertEqual((got["cursor"], got["undo"]), (["set", "clear"], []))
        # a slider update adds the groups sliders names
        got = self.ok("export_to_blender", {"folder": out + "/sliders", "update": "sliders",
                                            "sliders": ["Head/Expressions"]}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        export = got["bridge"][-1]
        self.assertEqual((export["poseOnly"], export["slidersOnly"], export["sliders"]),
                         (False, True, ["/Pose Controls/Head/Expressions"]))
        self.assertEqual(r["update"], "sliders")
        self.assertIn("adds the sliders to the same figures", r["next"])

        # refused before anything is exported or written
        for args, words in [({"update": "sliders"}, "needs sliders"),
                            ({"update": "sliders", "sliders": ["all"], "animation": True}, "sends no animation"),
                            ({"update": "pose", "hd": True}, "sends no geometry"),
                            ({"update": "pose", "animation": True, "simulation": True}, "sends no geometry"),
                            ({"update": "pose", "all_cameras": True}, "sends no cameras"),
                            ({"update": "pose", "all_lights": True}, "sends no lights")]:
            got = self.run_tool("export_to_blender", dict(args, folder=out + "/refused"), **base)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertEqual((got["bridge"], got["cursor"]), ([], []), args)
        # DazBlenderBridge older than 0.3.0 has no updates (it would ignore poseOnly and export the whole figure);
        # a whole export still works with it
        for version in ("0.2.0", "0.2.9"):
            got = self.run_tool("export_to_blender", {"folder": out + "/refused", "update": "pose"},
                                **dict(base, bridge=dict(bridge, version=version)))
            self.assertEqual(got["out"]["error"]["code"], "failed", version)
            self.assertIn("update needs DazBlenderBridge 0.3.0 or later; its Daz scripts installed in Daz Studio are "
                          "version " + version + ". The user can install Ferry 0.3.0 or later",
                          got["out"]["error"]["message"])
            self.assertEqual([c["call"] for c in got["bridge"]], ["require"])
        self.assertFalse(os.path.exists(out + "/refused"))
        got = self.ok("export_to_blender", {"folder": out + "/whole"}, **dict(base, bridge=dict(bridge, version="0.2.0")))
        self.assertEqual((got["bridge"][-1]["poseOnly"], got["bridge"][-1]["slidersOnly"]), (False, False))

    def test_export_to_blender_shape_groups(self):
        # rule D11 (plan item 33): sliders also names shape groups (Ferry 0.4.0's shapeGroups, keys "/Actor/...", the
        # leading "/" optional), which "all" leaves out; shapeGroups is asked only when a name needs it; an update
        # "sliders" with a shape group, and a shape group with an exporter without shapeGroups, are refused before
        # anything is exported
        tmp = self.folder()
        lib, out = tmp + "/lib", tmp + "/out"
        for d in (lib + "/Scripts/DazBlenderBridge", out):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_export.js", "w").close()
        groups = [{"key": "/Pose Controls/Head/Expressions", "count": 40}, {"key": "/Pose Controls/Actor/Body", "count": 1}]
        shapes = [{"key": "/Actor/Head/Face", "count": 30, "morphs": 55, "bytes": 7000000, "helpers": 4},
                  {"key": "/Actor/Body", "count": 20, "morphs": 30, "bytes": 4000000, "helpers": 0}]
        objects = [{"id": "genesis9", "type": "figure", "label": "Genesis 9", "vertices": 25182, "morphs": 0, "hd": 0}]
        bridge = {"groups": groups, "shapes": shapes, "version": "0.4.0",
                  "result": {"ok": True, "objects": objects, "warnings": []}}
        base: dict[str, Any] = {"documents": tmp + "/docs", "content": {"dirs": [lib], "loads": {}}, "bridge": bridge}

        got = self.ok("export_to_blender", {"folder": out + "/both", "sliders": ["/actor/head/FACE", "Head/Expressions",
                                                                                "Actor/Head/Face"]}, **base)
        self.assertEqual([c["call"] for c in got["bridge"]], ["require", "sliderGroups", "shapeGroups", "exportPackage"])
        self.assertEqual(got["bridge"][-1]["sliders"], ["/Actor/Head/Face", "/Pose Controls/Head/Expressions"])
        self.assertEqual(json.loads(got["out"]["content"][0]["text"])["sliders"],
                         ["/Actor/Head/Face", "/Pose Controls/Head/Expressions"])
        # written as a shape group's key it is the shape group, else a pose control group of that name comes first
        got = self.ok("export_to_blender", {"folder": out + "/body", "sliders": ["/Actor/Body", "Actor/Body"]}, **base)
        self.assertEqual(got["bridge"][-1]["sliders"], ["/Actor/Body", "/Pose Controls/Actor/Body"])
        # "all" is the pose control groups only, and shapeGroups (which measures every shape key) is not asked
        got = self.ok("export_to_blender", {"folder": out + "/all", "sliders": ["all"]}, **base)
        self.assertEqual([c["call"] for c in got["bridge"]], ["require", "sliderGroups", "exportPackage"])
        self.assertEqual(got["bridge"][-1]["sliders"], ["/Pose Controls/Head/Expressions", "/Pose Controls/Actor/Body"])

        # refused before anything is exported or written
        older = dict(bridge, shapes=False, version="0.3.0")
        for args, code, words, extra in [
                ({"sliders": ["Face"]}, "invalid_arguments", "the figures have Head/Expressions, Actor/Body; shape "
                 "groups (never in \"all\"): /Actor/Head/Face, /Actor/Body", {}),
                ({"sliders": ["/Actor/Legs"]}, "invalid_arguments", "no slider group \"/Actor/Legs\"", {}),
                ({"update": "sliders", "sliders": ["Head/Expressions", "/Actor/Head/Face"]}, "invalid_arguments",
                 "update \"sliders\" cannot add shape groups (/Actor/Head/Face) to a figure already in Blender: send "
                 "the figure whole, without update", {}),
                ({"sliders": ["/Actor/Head/Face"]}, "failed", "shape groups (/Actor/Head/Face) need DazBlenderBridge "
                 "0.4.0 or later; its Daz scripts installed in Daz Studio (version 0.3.0) send none", {"bridge": older}),
                ({"sliders": ["Face"]}, "invalid_arguments", "the figures have Head/Expressions, Actor/Body",
                 {"bridge": older})]:
            got = self.run_tool("export_to_blender", dict(args, folder=out + "/refused"), **dict(base, **extra))
            self.assertEqual(got["out"]["error"]["code"], code, args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertNotIn("exportPackage", [c["call"] for c in got["bridge"]], args)
            self.assertEqual(got["cursor"], [], args)
        self.assertNotIn("shape groups", self.error("export_to_blender", {"folder": out + "/refused", "sliders": ["Face"]},
                                                    **dict(base, bridge=older))["message"])
        self.assertFalse(os.path.exists(out + "/refused"))

    def test_export_to_blender_all_cameras(self):
        # rule D11: all_cameras has DazBlenderBridge's exporter add every camera in the scene (its allCameras, commit
        # f9856ed), also with no node given or selected; an exporter without it (no sceneCameras) is refused before
        # anything is written, as it would export no cameras
        tmp = self.folder()
        lib, out = tmp + "/lib", tmp + "/out"
        for d in (lib + "/Scripts/DazBlenderBridge", out):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_export.js", "w").close()
        cams = [{"id": "Camera_1", "label": "Camera 1", "animated": False}]
        bridge = {"result": {"ok": True, "objects": [], "cameras": cams, "warnings": []}}
        base: dict[str, Any] = {"documents": tmp + "/docs", "content": {"dirs": [lib], "loads": {}}, "bridge": bridge}
        unselected = [{"name": "Cube", "id": 1, "object": {}}]
        got = self.ok("export_to_blender", {"all_cameras": True}, nodes=unselected, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        export = got["bridge"][-1]
        self.assertEqual((export["nodes"], export["allCameras"]), ([], True))
        self.assertRegex(r["folder"], r"/docs/DazBlenderMCP/exports/Cameras-\d{8}-\d{6}$")
        self.assertEqual((r["cameras"], r["objects_total"]), (cams, 0))
        got = self.ok("export_to_blender", {"nodes": ["Genesis9"], "all_cameras": True, "folder": out + "/both"}, **base)
        self.assertEqual((got["bridge"][-1]["nodes"], got["bridge"][-1]["allCameras"]), (["Genesis9"], True))
        # an exporter without sceneCameras (Ferry 0.3.0) would ignore it: refused, nothing written
        got = self.run_tool("export_to_blender", {"all_cameras": True, "folder": out + "/old"},
                            **dict(base, bridge=dict(bridge, cameras=False)))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("all_cameras needs DazBlenderBridge 0.4.0 or later; its Daz scripts installed in Daz Studio "
                      "(version 0.3.0) export no cameras. The user can install Ferry 0.4.0 or later",
                      got["out"]["error"]["message"])
        self.assertEqual([c["call"] for c in got["bridge"]], ["require"])
        self.assertFalse(os.path.exists(out + "/old"))
        # without it nothing selected is still nothing to export, and with the old exporter a whole export works
        self.assertIn("set all_cameras", self.error("export_to_blender", {}, nodes=unselected, **base)["message"])
        got = self.ok("export_to_blender", {"folder": out + "/plain"}, **dict(base, bridge=dict(bridge, cameras=False)))
        self.assertEqual(got["bridge"][-1]["allCameras"], False)

    def test_export_to_blender_all_lights(self):
        # rule D11: all_lights has DazBlenderBridge's exporter add every point, spot and distant light in the scene (its
        # allLights, commit 32484a5), also with no node given or selected; the result lists the lights; an exporter
        # without it (no sceneLights) is refused before anything is written, as it would export no lights
        tmp = self.folder()
        lib, out = tmp + "/lib", tmp + "/out"
        for d in (lib + "/Scripts/DazBlenderBridge", out):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_export.js", "w").close()
        lights = [{"id": "Spot_1", "label": "Spot 1"}, {"id": "Sun", "label": "Sun"}]
        bridge = {"result": {"ok": True, "objects": [], "lights": lights, "warnings": []}}
        base: dict[str, Any] = {"documents": tmp + "/docs", "content": {"dirs": [lib], "loads": {}}, "bridge": bridge}
        unselected = [{"name": "Cube", "id": 1, "object": {}}]
        got = self.ok("export_to_blender", {"all_lights": True}, nodes=unselected, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        export = got["bridge"][-1]
        self.assertEqual((export["nodes"], export["allLights"], export["allCameras"]), ([], True, False))
        self.assertRegex(r["folder"], r"/docs/DazBlenderMCP/exports/Lights-\d{8}-\d{6}$")
        self.assertEqual((r["lights"], r["objects_total"]), (lights, 0))
        self.assertNotIn("cameras", r)
        # both: the folder is named for the cameras
        got = self.ok("export_to_blender", {"all_lights": True, "all_cameras": True}, nodes=unselected, **base)
        self.assertEqual((got["bridge"][-1]["allLights"], got["bridge"][-1]["allCameras"]), (True, True))
        self.assertRegex(json.loads(got["out"]["content"][0]["text"])["folder"], r"/Cameras-\d{8}-\d{6}$")
        got = self.ok("export_to_blender", {"nodes": ["Genesis9"], "all_lights": True, "folder": out + "/both"}, **base)
        self.assertEqual((got["bridge"][-1]["nodes"], got["bridge"][-1]["allLights"]), (["Genesis9"], True))
        # an exporter without sceneLights (before DazBlenderBridge 32484a5) would ignore it: refused, nothing written
        got = self.run_tool("export_to_blender", {"all_lights": True, "folder": out + "/old"},
                            **dict(base, bridge=dict(bridge, lights=False)))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("all_lights needs DazBlenderBridge 0.4.0 or later; its Daz scripts installed in Daz Studio "
                      "(version 0.3.0) export no lights. The user can install Ferry 0.4.0 or later",
                      got["out"]["error"]["message"])
        self.assertEqual([c["call"] for c in got["bridge"]], ["require"])
        self.assertFalse(os.path.exists(out + "/old"))
        # with the old exporter a whole export works, without allLights
        got = self.ok("export_to_blender", {"folder": out + "/plain"}, **dict(base, bridge=dict(bridge, lights=False)))
        self.assertEqual(got["bridge"][-1]["allLights"], False)

    def test_load_from_blender(self):
        # rule D12: DazBlenderBridge's own loader loads the package as one undo step under a busy cursor; the manifest
        # is checked first; saved clothing is overwritten only with replace; a failed load is cancelled
        tmp = self.folder()
        lib, content, other, pkg = tmp + "/lib", tmp + "/content", tmp + "/other", tmp + "/pkg"
        for d in (lib + "/Scripts/DazBlenderBridge", content, other, pkg, tmp + "/nolib", tmp + "/empty"):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_import.js", "w").close()
        saved = content + "/People/Genesis 9/Clothing/DazBlenderBridge/Cape.duf"
        assets = [{"type": "morph", "name": "Belly", "content_dir": other, "path": other + "/data/x/Belly.dsf"},
                  {"type": "pose", "name": "Pose", "content_dir": content + "/", "path": content + "/People/p.duf"},
                  {"type": "displacement", "name": "Map", "content_dir": content, "path": content + "/m.png"},
                  {"type": "clothing", "name": "Cape", "content_dir": content, "path": pkg + "/clothing/Cape.duf",
                   "saved_path": saved}]
        with open(pkg + "/manifest.json", "w", encoding="utf-8") as f:
            json.dump({"format": "dazblender-exchange", "format_version": "0.9", "direction": "blender_to_daz",
                       "assets": assets}, f)
        open(tmp + "/other.json", "w").close()
        result = {"ok": True, "warnings": ["w" * 400],
                  "morphs": [{"name": "Belly", "label": "Belly", "group": "/Morphs/DazBlenderBridge",
                              "figure": "Genesis 9", "value": 0.5, "updated": False, "mapped": False}],
                  "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 300, "sliders": 12, "changed": 40,
                             "unlocked": 1}],
                  "maps": [{"name": "Map", "figure": "Genesis 9", "material": "Body", "file": content + "/m.png",
                            "gamma": 1, "strength": 1, "min": -0.5, "max": 0.5, "subd_level": 1, "render_level": 2,
                            "replaced": None}],
                  "clothing": [{"name": "Cape", "label": "Cape", "figure": "Genesis 9", "vertices": 900, "bones": 80,
                                "template": None, "fit_error": 0.123456789, "saved": saved},
                               # DazBlenderBridge 0.4.0 reads the smoothing and the content type back (D12)
                               {"name": "Skirt", "label": "Skirt", "figure": "Genesis 9", "vertices": 500,
                                "bones": 60, "template": "dress_loose", "fit_error": 0.05, "saved": None,
                                "smoothing": {"enabled": True, "type": "base_shape_matching", "iterations": 2,
                                              "collision_item": "Genesis 9", "collision_iterations": 3,
                                              "interactive_update": False},
                                "content_type": "Follower/Wardrobe/Skirt"},
                               {"name": "Belt", "label": "Belt", "figure": "Genesis 9", "vertices": 40, "bones": 20,
                                "template": None, "fit_error": 0, "saved": None, "smoothing": None,
                                "content_type": None}]}
        # a mapped directory as Daz Studio may give it: backslashes, a trailing one, another case
        mapped = content.upper().replace("/", "\\") + "\\"
        base: dict[str, Any] = {"content": {"dirs": [lib, mapped], "loads": {}}, "bridge": {"load": {"result": result}}}

        got = self.ok("load_from_blender", {"manifest": pkg + "/"}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["manifest"], r["format_version"], r["bridge_version"], r["undo"]),
                         (pkg + "/manifest.json", "0.9", "0.3.0", "DazBlenderMCP load_from_blender"))
        self.assertEqual(r["morphs"], [{"name": "Belly", "label": "Belly", "figure": "Genesis 9", "value": 0.5,
                                        "updated": False, "mapped": False}])
        self.assertEqual((r["poses"][0]["channels"], r["poses"][0]["sliders"], r["maps"][0]["material"],
                          r["maps"][0]["subd_level"]), (300, 12, "Body", 1))
        self.assertEqual((r["clothing"][0]["fit_error_cm"], r["clothing"][0]["saved"]), (0.1235, saved))
        # D12: smoothing and content_type as DazBlenderBridge 0.4.0 read them back; left out with an older one
        self.assertNotIn("smoothing", r["clothing"][0])
        self.assertNotIn("content_type", r["clothing"][0])
        self.assertEqual(r["clothing"][1], {"name": "Skirt", "label": "Skirt", "figure": "Genesis 9", "vertices": 500,
                                            "bones": 60, "fit_error_cm": 0.05, "saved": None,
                                            "smoothing": result["clothing"][1]["smoothing"],
                                            "content_type": "Follower/Wardrobe/Skirt"})
        self.assertEqual((r["clothing"][2]["smoothing"], r["clothing"][2]["content_type"]), (None, None))
        # the content directories the assets use, and whether Daz Studio has them mapped (trailing slash ignored)
        self.assertEqual(r["content_directories"], [{"path": other, "mapped": False}, {"path": content, "mapped": True}])
        self.assertEqual((r["warnings"], r["warnings_total"], r["replaced"]), (["w" * 300 + "...[cut]"], 1, []))
        calls = got["bridge"]
        self.assertEqual([c["call"] for c in calls], ["require", "readManifest", "loadPackage"])
        self.assertEqual(got["finds"], [{"path": "/Scripts/DazBlenderBridge/dbb_import.js", "dirTypes": 9}])
        load = calls[2]
        self.assertEqual((load["manifest"], load["figure"], load["morphs"], load["pose"], load["maps"],
                          load["clothing"], load["busyCursor"], load["undo"]),
                         (pkg + "/manifest.json", None, True, True, True, True, True, ["hold"]))
        self.assertEqual((got["cursor"], got["undo"]), (["set", "clear"], ["hold", "DazBlenderMCP load_from_blender"]))

        # the figure and what to load are passed on; DBB_SCRIPTS comes first
        env = {"DBB_SCRIPTS": tmp + "/lib/Scripts/DazBlenderBridge"}
        got = self.ok("load_from_blender", {"manifest": pkg + "/manifest.json", "figure": "Genesis 9", "pose": False,
                                            "clothing": False}, env=env, **base)
        load = got["bridge"][2]
        self.assertEqual((load["figure"], load["morphs"], load["pose"], load["maps"], load["clothing"], got["finds"]),
                         ("Genesis9", True, False, True, False, []))

        # refused before anything is loaded: no load, no busy cursor, no undo step
        os.makedirs(os.path.dirname(saved))
        open(saved, "w").close()
        bad_read = dict(base, bridge={"load": {"readError": "x has format 0.8; this script reads 0.9"}})
        for args, words, extra in [
                ({"manifest": "pkg/manifest.json"}, "absolute path", {}),
                ({"manifest": pkg + "/../pkg"}, "'..'", {}),
                ({"manifest": tmp + "/missing"}, "does not exist", {}),
                ({"manifest": tmp + "/other.json"}, "is not a manifest.json", {}),
                ({"manifest": tmp + "/empty"}, "no manifest.json", {}),
                ({"manifest": pkg}, "has format 0.8", bad_read),
                ({"manifest": pkg, "figure": "Camera 1"}, "is not a figure", {}),
                ({"manifest": pkg, "figure": "Nope"}, "no node", {}),
                ({"manifest": pkg, "morphs": False, "pose": False, "maps": False, "clothing": False}, "nothing to load",
                 {}),
                ({"manifest": pkg}, "Cape.duf); nothing was loaded. Pass replace: true", {})]:
            got = self.run_tool("load_from_blender", args, **dict(base, **extra))
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertNotIn("loadPackage", [c["call"] for c in got["bridge"]], args)
            self.assertEqual((got["cursor"], got["undo"]), ([], []), args)
        # saved clothing: replace overwrites it (and says so), clothing: false leaves it alone
        r = self.text("load_from_blender", {"manifest": pkg, "replace": True}, **base)
        self.assertEqual(r["replaced"], [saved])
        self.assertEqual(self.text("load_from_blender", {"manifest": pkg, "clothing": False}, **base)["replaced"], [])

        # DazBlenderBridge missing
        got = self.run_tool("load_from_blender", {"manifest": pkg}, **dict(base, content={"dirs": [tmp + "/nolib"]}))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("no Scripts/DazBlenderBridge/dbb_import.js", got["out"]["error"]["message"])
        self.assertEqual((got["bridge"], got["cursor"], got["undo"]), ([], [], []))

        # the loader fails (an asset, or all of it): the undo hold is cancelled, the cursor cleared, the files Daz
        # Studio saved named
        failed = dict(result, ok=False, warnings=["Belly: no figure in the scene matches Genesis 9 (load it first)"])
        for load, words in [({"result": failed}, "no figure in the scene matches"), ({"throws": "boom"}, "boom")]:
            got = self.run_tool("load_from_blender", {"manifest": pkg, "replace": True},
                                **dict(base, bridge={"load": load}))
            self.assertEqual(got["out"]["error"]["code"], "failed", load)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertIn("The scene was put back", got["out"]["error"]["message"])
            self.assertEqual((got["cursor"], got["undo"]), (["set", "clear"], ["hold", "cancel"]))
        self.assertIn("the saved clothing stays in " + saved,
                      self.error("load_from_blender", {"manifest": pkg, "replace": True},
                                 **dict(base, bridge={"load": {"result": failed}}))["message"])

    def test_load_from_blender_shape(self):
        # rule D12 (plan item 33): a shape preset from Blender (Ferry 0.4.0, its plan item 21.2c) is loaded unless
        # shape is false (passed on as the loader's shape), and its rows come back as `shapes`; an older loader's
        # result has no shapes, and the result then has none either
        tmp = self.folder()
        lib, content, pkg = tmp + "/lib", tmp + "/content", tmp + "/pkg"
        for d in (lib + "/Scripts/DazBlenderBridge", content, pkg):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_import.js", "w").close()
        shape = {"type": "shape", "name": "Genesis 9 shape", "content_dir": content,
                 "path": content + "/People/Genesis 9/Shapes/DazBlenderBridge/Genesis 9 shape.duf"}
        pose = {"type": "pose", "name": "Pose", "content_dir": content, "path": content + "/People/p.duf"}
        with open(pkg + "/manifest.json", "w", encoding="utf-8") as f:
            json.dump({"format": "dazblender-exchange", "format_version": "0.12", "direction": "blender_to_daz",
                       "assets": [shape, pose]}, f)
        row = {"name": "Genesis 9 shape", "figure": "Genesis 9", "channels": 0, "sliders": 25, "changed": 3,
               "unlocked": 1}
        result = {"ok": True, "warnings": [], "morphs": [], "shapes": [dict(row, extra=1)],
                  "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 300, "sliders": 12, "changed": 40,
                             "unlocked": 0}], "maps": [], "clothing": []}
        base: dict[str, Any] = {"content": {"dirs": [lib], "loads": {}},
                                "bridge": {"version": "0.4.0", "load": {"result": result}}}

        got = self.ok("load_from_blender", {"manifest": pkg}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(r["shapes"], [row])
        self.assertEqual(list(r).index("shapes") + 1, list(r).index("poses"))  # the shape is loaded first
        self.assertIs(got["bridge"][-1]["shape"], True)
        got = self.ok("load_from_blender", {"manifest": pkg, "shape": False}, **base)
        self.assertIs(got["bridge"][-1]["shape"], False)
        # the shape alone is something to load; with it off too there is nothing
        got = self.ok("load_from_blender", {"manifest": pkg, "pose": False}, **base)
        self.assertEqual([c["call"] for c in got["bridge"]], ["require", "readManifest", "loadPackage"])
        e = self.error("load_from_blender", {"manifest": pkg, "pose": False, "shape": False}, **base)
        self.assertEqual(e["code"], "invalid_arguments")
        self.assertIn("nothing to load: the package has only what morphs, shape, pose, maps, clothing and cameras "
                      "turned off", e["message"])
        # an older loader: no shapes in its result, none in ours
        older = {k: v for k, v in result.items() if k != "shapes"}
        r = self.text("load_from_blender", {"manifest": pkg}, **dict(base, bridge={"load": {"result": older}}))
        self.assertNotIn("shapes", r)
        self.assertEqual(r["poses"][0]["channels"], 300)

    def test_load_from_blender_animation(self):
        # rule D12: an animated package (DazBlenderBridge's plan item 10.2) sets Daz Studio's timeline; the result gives
        # it and each pose's frames, keys and blocked channels; a failed load puts the timeline back too
        tmp = self.folder()
        lib, content, pkg, still = tmp + "/lib", tmp + "/content", tmp + "/pkg", tmp + "/still"
        for d in (lib + "/Scripts/DazBlenderBridge", content, pkg, still):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_import.js", "w").close()
        pose = {"type": "pose", "name": "Pose", "content_dir": content, "path": content + "/People/p.duf"}
        for folder, extra in ((pkg, {"timeline": {"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12}}),
                              (still, {})):
            with open(folder + "/manifest.json", "w", encoding="utf-8") as f:
                json.dump(dict({"format": "dazblender-exchange", "format_version": "0.11",
                                "direction": "blender_to_daz", "assets": [pose]}, **extra), f)
        blocked = [{"channel": "/head:?rotation/y/value", "frame": 7 + i, "frames": 6, "value": 22.0000001,
                    "target": 25.123456, "limited": True} for i in range(12)]
        result = {"ok": True, "warnings": [], "morphs": [], "maps": [], "clothing": [],
                  "timeline": {"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12},
                  "poses": [{"name": "Pose", "figure": "Genesis 9", "channels": 1788, "sliders": 398, "changed": 131,
                             "unlocked": 5, "frames": 30, "keys": 3930, "blocked": blocked}]}
        mine = {"step": 200, "anim": [0, 24000], "play": [200, 4000], "time": 600}  # 24 fps, frames 0-120, 1-20, 3
        bridged = {"step": 160, "anim": [0, 4640], "play": [0, 4640], "time": 1920}  # what the loader sets
        base: dict[str, Any] = {"content": {"dirs": [lib], "loads": {}}, "timeline": mine,
                                "bridge": {"load": {"result": result, "timeline": bridged}}}

        got = self.ok("load_from_blender", {"manifest": pkg}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(r["timeline"], result["timeline"])
        p = r["poses"][0]
        self.assertEqual((p["frames"], p["keys"], p["blocked_total"], len(p["blocked"])), (30, 3930, 12, 10))
        self.assertEqual(p["blocked"][0], {"channel": "/head:?rotation/y/value", "frame": 7, "frames": 6,
                                           "value": 22.0, "target": 25.1235, "limited": True})
        self.assertEqual((got["timeline"], got["undo"]), (bridged, ["hold", "DazBlenderMCP load_from_blender"]))

        # a failed load (an asset, or all of it) puts the timeline back as well
        for load, words in [({"result": dict(result, ok=False, warnings=["Pose: no key at frame 9"])}, "no key"),
                            ({"throws": "boom"}, "boom")]:
            got = self.run_tool("load_from_blender", {"manifest": pkg}, **dict(base, bridge={"load": dict(
                load, timeline=bridged)}))
            self.assertEqual(got["out"]["error"]["code"], "failed", load)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertIn("The scene was put back.", got["out"]["error"]["message"] + ".")
            self.assertEqual((got["timeline"], got["undo"]), (mine, ["hold", "cancel"]), load)

        # a still package, or the pose left out: the loader sets no timeline (its result's is null), and so does the
        # result
        still_result = dict(result, timeline=None, poses=[])
        for args in ({"manifest": still}, {"manifest": pkg, "pose": False}):
            if "pose" in args:  # something besides the pose to load
                with open(pkg + "/manifest.json", encoding="utf-8") as f:
                    m = json.load(f)
                m["assets"].append({"type": "morph", "name": "Belly", "content_dir": content,
                                    "path": content + "/data/Belly.dsf"})
                with open(pkg + "/manifest.json", "w", encoding="utf-8") as f:
                    json.dump(m, f)
            got = self.ok("load_from_blender", args, **dict(base, bridge={"load": {"result": still_result}}))
            self.assertIsNone(json.loads(got["out"]["content"][0]["text"])["timeline"], args)
            self.assertEqual(got["timeline"], mine, args)

    def test_load_from_blender_cameras(self):
        # rule D12 (plan item 34): a package's cameras (DazBlenderBridge 0.4.0, its plan item 19.3), alone or with
        # assets, are loaded unless cameras is false, and set_camera (the loader's `camera`) puts the scene camera into
        # the viewport and its render size into the render settings: outside the undo history, so what they were is
        # read first, given back as scene.before, and put back when the load fails
        tmp = self.folder()
        lib, content, cams, both = tmp + "/lib", tmp + "/content", tmp + "/cams", tmp + "/both"
        for d in (lib + "/Scripts/DazBlenderBridge", content, cams, both):
            os.makedirs(d)
        open(lib + "/Scripts/DazBlenderBridge/dbb_import.js", "w").close()
        camera = {"id": "Cam", "name": "Blender Cam", "active": True, "render_size": [1080, 1920]}
        pose = {"type": "pose", "name": "Pose", "content_dir": content, "path": content + "/People/p.duf"}
        for folder, assets, extra in ((cams, [], {}), (both, [pose], {})):
            with open(folder + "/manifest.json", "w", encoding="utf-8") as f:
                json.dump(dict({"format": "dazblender-exchange", "format_version": "0.12",
                                "direction": "blender_to_daz", "assets": assets, "cameras": [camera]}, **extra), f)
        row = {"id": "Cam", "name": "BlenderCam", "label": "Blender Cam", "created": True, "animated": False,
               "frames": 1, "problems": 0}
        result = {"ok": True, "warnings": [], "morphs": [], "shapes": [], "poses": [], "maps": [], "clothing": [],
                  "cameras": [row], "timeline": None, "scene": {"camera": "BlenderCam", "render_size": [1080, 1920]}}
        # the camera as the loader left it in the scene: Use Local Dimensions on, Point At the figure
        nodes = scene()["nodes"] + [{"name": "BlenderCam", "label": "Blender Cam", "id": 80, "cls": "DzBasicCamera",
                                     "props": [{"name": "Local Dimensions", "cls": "DzBoolProperty", "value": 1},
                                               {"name": "Point At", "cls": "DzNodeProperty", "target": "Genesis9"}]}]
        show = {"camera": "BlenderCam", "size": [1080, 1920], "aspect": [9, 16]}
        base: dict[str, Any] = {"content": {"dirs": [lib], "loads": {}}, "nodes": nodes,
                                "bridge": {"version": "0.4.0", "load": {"result": result, "show": show}}}
        before = {"camera": "Perspective View", "camera_name": "PerspectiveView", "render_size": [1920, 1080],
                  "aspect": [16, 9], "aspect_constrained": True, "constrain_proportions": True, "render_type": 2,
                  "renderer": "NVIDIA Iray"}
        untouched = {"size": [1920, 1080], "aspect": [16, 9], "constrained": True, "constrain": True, "type": 2,
                     "renderer": "NVIDIA Iray", "set": []}

        # cameras alone are something to load; the loader is asked for cameras and the scene camera
        got = self.ok("load_from_blender", {"manifest": cams}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(r["cameras"], [dict(row, local_dimensions=True, point_at="Genesis 9")])
        self.assertEqual(r["scene"], {"camera": "BlenderCam", "render_size": [1080, 1920], "before": before})
        self.assertEqual(r["warnings"], [
            "Blender Cam: Point At turns it toward Genesis 9 in Daz Studio, not where Blender's camera looks",
            "Blender Cam: Use Local Dimensions is on, so Daz Studio renders it at its own Pixel Size (set to "
            "Blender's render size), not the render settings'"])
        load = got["bridge"][-1]
        self.assertEqual((load["cameras"], load["camera"], load["undo"]), (True, True, ["hold"]))
        # a load that went through leaves what the loader set
        self.assertEqual((got["viewportCamera"], got["renderState"]["size"], got["renderState"]["constrain"]),
                         ("BlenderCam", [1080, 1920], False))
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP load_from_blender"])

        # set_camera false: the loader leaves the viewport and the render settings, and the result has no scene
        quiet = dict(result, scene={})
        got = self.ok("load_from_blender", {"manifest": cams, "set_camera": False},
                      **dict(base, bridge={"version": "0.4.0", "load": {"result": quiet, "show": show}}))
        self.assertEqual((got["bridge"][-1]["cameras"], got["bridge"][-1]["camera"]), (True, False))
        self.assertNotIn("scene", json.loads(got["out"]["content"][0]["text"]))
        self.assertEqual((got["viewportCamera"], got["renderState"]), ("PerspectiveView", untouched))

        # cameras false: a package of cameras only has nothing to load; with assets the rest loads without them
        e = self.error("load_from_blender", {"manifest": cams, "cameras": False}, **base)
        self.assertEqual(e["code"], "invalid_arguments")
        self.assertIn("nothing to load: the package has only what morphs, shape, pose, maps, clothing and cameras "
                      "turned off", e["message"])
        got = self.ok("load_from_blender", {"manifest": both, "cameras": False},
                      **dict(base, bridge={"version": "0.4.0", "load": {"result": dict(result, cameras=[], scene={})}}))
        self.assertEqual(got["bridge"][-1]["cameras"], False)
        self.assertEqual((got["viewportCamera"], got["renderState"]), ("PerspectiveView", untouched))

        # a failed load puts the viewport camera and the render settings back, the render type and renderer too
        wild = dict(show, renderType=0, renderer="3Delight")
        for load, words in [({"result": dict(result, ok=False, warnings=["Blender Cam: placed 3 cm off"])},
                             "placed 3 cm off"), ({"throws": "boom"}, "boom")]:
            got = self.run_tool("load_from_blender", {"manifest": both},
                                **dict(base, bridge={"version": "0.4.0", "load": dict(load, show=wild)}))
            self.assertEqual(got["out"]["error"]["code"], "failed", load)
            message = got["out"]["error"]["message"]
            self.assertIn(words, message)
            self.assertIn("The scene was put back, with the viewport camera and the render settings", message)
            self.assertNotIn(" except ", message)
            self.assertEqual(got["undo"], ["hold", "cancel"])
            self.assertEqual(got["viewportCamera"], "PerspectiveView", load)
            self.assertEqual(got["renderState"], dict(untouched, set=["NVIDIA Iray"]), load)

        # an animated camera with the pose left out still has the timeline read first and put back on failure
        mine = {"step": 200, "anim": [0, 24000], "play": [200, 4000], "time": 600}
        bridged = {"step": 160, "anim": [0, 4640], "play": [0, 4640], "time": 1920}
        with open(cams + "/manifest.json", "w", encoding="utf-8") as f:
            json.dump({"format": "dazblender-exchange", "format_version": "0.12", "direction": "blender_to_daz",
                       "assets": [], "cameras": [dict(camera, animation={"frames": 30})],
                       "timeline": {"fps": 30, "start_frame": 0, "frame_count": 30, "current_frame": 12}}, f)
        got = self.run_tool("load_from_blender", {"manifest": cams, "pose": False}, timeline=mine,
                            **dict(base, bridge={"version": "0.4.0",
                                                 "load": {"throws": "boom", "timeline": bridged, "show": show}}))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertEqual((got["timeline"], got["viewportCamera"]), (mine, "PerspectiveView"))

        # DazBlenderBridge's Daz scripts before 0.4.0 load no cameras: refused before anything is loaded
        older = dict(base, bridge={"version": "0.3.0", "load": {"result": result}})
        for manifest, tail in ((cams, "and try again; nothing was loaded"),
                               (both, "and try again, or pass cameras: false; nothing was loaded")):
            got = self.run_tool("load_from_blender", {"manifest": manifest}, **older)
            self.assertEqual(got["out"]["error"]["code"], "failed", manifest)
            self.assertIn("the package has 1 camera, which need DazBlenderBridge 0.4.0 or later",
                          got["out"]["error"]["message"])
            self.assertIn("(version 0.3.0) load no cameras", got["out"]["error"]["message"])
            self.assertTrue(got["out"]["error"]["message"].endswith(tail), got["out"]["error"]["message"])
            self.assertNotIn("loadPackage", [c["call"] for c in got["bridge"]])
            self.assertEqual((got["cursor"], got["undo"]), ([], []))
        self.ok("load_from_blender", {"manifest": both, "cameras": False}, **older)
        # a loader whose result has no cameras: the result says they were not loaded
        r = self.text("load_from_blender", {"manifest": both}, **dict(base, bridge={"version": "0.4.0", "load": {
            "result": {k: v for k, v in result.items() if k not in ("cameras", "scene")}}}))
        self.assertNotIn("cameras", r)
        self.assertIn("the package's 1 camera was not loaded", r["warnings"])

    def test_bridge_version(self):
        # rules D11 and D12: DazBlenderBridge's Daz scripts older than 0.2.0 (their PLUGIN_VERSION compared as
        # numbers, part by part), or without a version, are refused before anything is written or loaded, saying to
        # install Ferry 0.2.0 or later
        tmp = self.folder()
        lib, out, pkg = tmp + "/lib", tmp + "/out", tmp + "/pkg"
        for d in (lib + "/Scripts/DazBlenderBridge", out, pkg):
            os.makedirs(d)
        for name in ("dbb_export.js", "dbb_import.js"):
            open(lib + "/Scripts/DazBlenderBridge/" + name, "w").close()
        with open(pkg + "/manifest.json", "w", encoding="utf-8") as f:
            json.dump({"format": "dazblender-exchange", "format_version": "0.11", "direction": "blender_to_daz",
                       "assets": [{"type": "morph", "name": "Belly", "content_dir": tmp, "path": tmp + "/b.dsf"}]}, f)
        calls = {"export_to_blender": "exportPackage", "load_from_blender": "readManifest"}
        for tool, args in (("export_to_blender", {"folder": out + "/new"}), ("load_from_blender", {"manifest": pkg})):
            module = lib + "/Scripts/DazBlenderBridge/" + ("dbb_export.js" if tool == "export_to_blender"
                                                            else "dbb_import.js")
            for version, words in (("0.1.9", "are version 0.1.9;"), ("0.1.10", "are version 0.1.10;"),
                                   (None, "have no version;"), ("dev", "are version dev;")):
                with self.subTest(tool=tool, version=version):
                    got = self.run_tool(tool, args, content={"dirs": [lib], "loads": {}}, bridge={"version": version})
                    self.assertFalse(got["out"]["ok"])
                    self.assertEqual(got["out"]["error"]["code"], "failed")
                    message = got["out"]["error"]["message"]
                    self.assertIn("the DazBlenderBridge Daz scripts installed in Daz Studio (" + module + ") " + words,
                                  message)
                    self.assertIn("needs 0.2.0 or later. The user can install Ferry 0.2.0 or later, which installs "
                                  "DazBlenderBridge's Daz scripts and Blender extension together", message)
                    self.assertEqual([c["call"] for c in got["bridge"]], ["require"])
                    self.assertEqual((got["cursor"], got["undo"]), ([], []))
                    self.assertFalse(os.path.exists(out + "/new"))
                shutil.rmtree(out + "/new", True)
            # 0.10.0 is newer than 0.2.0 (a string comparison would say older)
            for version in ("0.2.0", "0.2", "0.10.0", "0.3.0-dev", "1.0.0"):
                with self.subTest(tool=tool, version=version):
                    got = self.ok(tool, args, content={"dirs": [lib], "loads": {}}, bridge={"version": version})
                    self.assertIn(calls[tool], [c["call"] for c in got["bridge"]])
                shutil.rmtree(out + "/new", True)

    def test_set_environment(self):
        # rule D13: Iray's Environment Options node, made when the scene has none yet (inside the undo step); the mode
        # by index; the map set with setMap, only from an image file that exists; every argument checked first
        tmp = self.folder()
        hdr = tmp + "/sky.hdr"
        for f in (hdr, tmp + "/sky.txt"):
            open(f, "w").close()
        os.mkdir(tmp + "/dir.hdr")
        got = self.ok("set_environment", {"mode": "dome_only", "hdri": hdr.replace("/", "\\"), "intensity": 2.5,
                                          "rotation_degrees": 90, "draw_dome": True})
        r = json.loads(got["out"]["content"][0]["text"])
        env = {n["path"]: n for n in got["state"]}["Environment Options"]
        self.assertEqual((r["node"], r["id"], r["created"], r["before"], r["undo"]),
                         ("Environment Options", env["id"], True, None, "DazBlenderMCP set_environment"))
        # and Iray's Tonemapper Options, in the same step: without it an export carries no tone mapping
        self.assertIs(r["tonemapper_created"], True)
        self.assertEqual([n["cls"] for n in got["state"]].count("DzTonemapperNode"), 1)
        self.assertEqual(r["after"], {"mode": "dome_only", "mode_label": "Dome Only", "hdri": hdr, "intensity": 2.5,
                                      "rotation_degrees": 90, "draw_dome": True})
        self.assertEqual((env["props"]["Environment Mode"], env["props"]["Draw Dome"], env["maps"]),
                         (1, 1, {"Environment Map": hdr}))
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP set_environment"])
        self.assertNotIn("notes", r)

        # the scene's node is used (the first of two, said); '' removes the map; another renderer is said
        old = {"name": "Environment Options", "id": 80, "cls": "DzEnvironmentNode", "map": "C:/old/sky.hdr"}
        nodes = [old, {"name": "Environment Options 2", "id": 81, "cls": "DzEnvironmentNode"}]
        got = self.ok("set_environment", {"hdri": " ", "intensity": 0, "mode": "scene_only"}, nodes=nodes,
                      render={"renderer": "3Delight", "rendererClass": "Dz3DelightRenderer"})
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["node"], r["id"], r["created"], r["before"]["hdri"], r["before"]["mode"]),
                         ("Environment Options", 80, False, "C:/old/sky.hdr", "dome_and_scene"))
        self.assertEqual((r["after"]["hdri"], r["after"]["intensity"], r["after"]["mode"]), (None, 0, "scene_only"))
        self.assertEqual(r["notes"], ["the scene has 2 environment nodes; the first was set",
                                      "the active renderer is 3Delight: these are Iray's settings"])
        self.assertEqual({n["id"]: n["maps"] for n in got["state"]}[80], {"Environment Map": None})
        # a scene with its Tonemapper Options keeps that one
        tone = {"name": "Tonemapper Options", "id": 82, "cls": "DzTonemapperNode"}
        got = self.ok("set_environment", {"intensity": 3}, nodes=[old, tone])
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertIs(r["tonemapper_created"], False)
        self.assertEqual([n["id"] for n in got["state"] if n["cls"] == "DzTonemapperNode"], [82])
        # a Daz Studio whose scripts cannot make it: the environment is set, and the note says what that means
        got = self.ok("set_environment", {"intensity": 3}, nodes=[old], tonemapper={"noClass": True})
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertIs(r["tonemapper_created"], False)
        self.assertNotIn("DzTonemapperNode", [n["cls"] for n in got["state"]])
        self.assertIn("cannot make Iray's Tonemapper Options node (no DzTonemapperNode): an export carries no tone "
                      "mapping", r["notes"][0])

        for args, words in [({}, "nothing to set"), ({"mode": "dome"}, "mode must be one of dome_and_scene, dome_only"),
                            ({"hdri": "sky.hdr"}, "absolute path"), ({"hdri": tmp + "/../sky.hdr"}, "'..'"),
                            ({"hdri": tmp + "/sky.txt"}, "must be an image file"),
                            ({"hdri": tmp + "/missing.hdr"}, "no file"), ({"hdri": tmp + "/dir.hdr"}, "no file"),
                            ({"intensity": -1}, "must not be negative"), ({"intensity": "1"}, "intensity must be a number"),
                            ({"rotation_degrees": 361}, "from 0 to 360"), ({"draw_dome": 1}, "true or false"),
                            ({"mode": "dome_only", "hdri": tmp + "/missing.hdr"}, "no file")]:
            got = self.run_tool("set_environment", args)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertEqual(got["undo"], [], args)
            self.assertNotIn("Environment Options", [n["path"] for n in got["state"]], args)
            self.assertNotIn("DzTonemapperNode", [n["cls"] for n in got["state"]], args)
        # Daz Studio does not take the image: the step (with the node it made) is cancelled
        got = self.run_tool("set_environment", {"hdri": hdr}, environment={"refuses": True})
        self.assertEqual((got["out"]["error"]["code"], got["undo"]), ("failed", ["hold", "cancel"]))
        self.assertIn("did not take", got["out"]["error"]["message"])
        # a Daz Studio whose scripts cannot make the node: fine while the scene has one
        got = self.run_tool("set_environment", {"draw_dome": True}, environment={"noClass": True})
        self.assertEqual((got["out"]["error"]["code"], got["undo"]), ("failed", []))
        self.assertIn("cannot make Iray's Environment Options node", got["out"]["error"]["message"])
        r = self.text("set_environment", {"draw_dome": True}, nodes=[old], environment={"noClass": True})
        self.assertTrue(r["after"]["draw_dome"])

    def test_export_file(self):
        # rules D14 and S16: FBX or OBJ by the file's extension through Daz Studio's exporter without its dialog; the
        # selected nodes by default (a selected bone stands for its figure); options checked against the exporter's
        # own; existing files only with replace, after a preview, as long as nothing changed since; the selection put
        # back; nothing in the undo history
        tmp = self.folder()
        out, lib = tmp + "/out", tmp + "/lib"
        for d in (out, lib, out + "/d.obj"):
            os.makedirs(d)
        base: dict[str, Any] = {"content": {"dirs": [lib], "loads": {}}}

        def selection(got):
            return [n["path"] for n in got["state"] if n["selected"]], got["primary"]

        got = self.ok("export_file", {"file": out + "/a.obj"}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["file"], r["format"], r["exporter"], r["nodes"], r["node_count"]),
                         (out + "/a.obj", "obj", "DzObjExporter", ["Genesis9"], 1))
        self.assertEqual(([w["file"] for w in r["written"]], r["written_count"], r["overwritten"]),
                         (["a.mtl", "a.obj"], 2, []))
        self.assertEqual(r["options"], {"IncludeParented": True, "SelectedOnly": True, "SelectedRootsOnly": True,
                                        "PrimaryRootOnly": False, "CollectMaps": False})
        export = got["exports"][0]
        self.assertEqual((export["cls"], export["file"], export["selected"], export["primary"]),
                         ("DzObjExporter", out + "/a.obj", ["Genesis9"], "Genesis9"))
        self.assertEqual((export["options"]["RunSilent"], export["options"]["IgnoreInvisible"]), (1, True))
        self.assertEqual((got["undo"], selection(got)), ([], (["Genesis9"], "Genesis9")))
        self.assertNotIn("notes", r)

        # named nodes (the same one twice counts once); the exporter's texture folder is off even when its default is on
        got = self.ok("export_file", {"file": out + "/b.FBX", "nodes": ["Camera", "#61", "Camera 1"],
                                      "options": {"IncludeMorphs": True}}, **base)
        r = json.loads(got["out"]["content"][0]["text"])
        export = got["exports"][0]
        self.assertEqual((r["format"], r["nodes"], [w["file"] for w in r["written"]]),
                         ("fbx", ["Camera", "Group/Cube"], ["b.FBX"]))
        self.assertEqual((export["selected"], export["primary"]), (["Camera", "Cube"], "Camera"))
        self.assertEqual(r["options"], {"IncludeFigures": True, "IncludeProps": True, "IncludeMorphs": True,
                                        "IncludeSelectedOnly": True, "CollectTextures": False,
                                        "GenerateMayaHelperScript": False})
        self.assertEqual((export["options"]["CollectTextures"], export["options"]["RunSilent"]), (False, 1))
        self.assertEqual(selection(got), (["Genesis9"], "Genesis9"))

        # a selected bone (a click on a figure) stands for its figure; hidden nodes are said, differently per format
        rig = [{"name": "G", "id": 1, "cls": "DzFigure", "object": {}, "children": [bone("hip", id=2, selected=True)]},
               {"name": "Lamp", "id": 3, "cls": "DzSpotLight", "hidden": True}]
        got = self.ok("export_file", {"file": out + "/g.obj"}, nodes=rig, **base)
        self.assertEqual((got["exports"][0]["selected"], got["primary"]), (["G"], "hip"))
        for ext, words in ((".obj", "(OBJ leaves hidden nodes out"), (".fbx", "(FBX exports them")):
            r = self.text("export_file", {"file": out + "/lamp" + ext, "nodes": ["Lamp", "G"]}, nodes=rig, **base)
            self.assertEqual(len(r["notes"]), 1, ext)
            self.assertTrue(r["notes"][0].startswith("hidden: Lamp " + words), r["notes"])

        # options of each type; without its .mtl an OBJ does not touch an existing one
        open(out + "/c.mtl", "w").close()
        got = self.ok("export_file", {"file": out + "/c.obj", "options": {
            "WriteMtllib": False, "VertAxis": "Z", "Scale": 2.54, "FloatPrecision": 6, "IncludeParented": False}}, **base)
        self.assertEqual([w["file"] for w in json.loads(got["out"]["content"][0]["text"])["written"]], ["c.obj"])
        o = got["exports"][0]["options"]
        self.assertEqual((o["WriteMtllib"], o["VertAxis"], o["Scale"], o["FloatPrecision"], o["IncludeParented"]),
                         (False, "Z", 2.54, 6, False))

        # overwriting: refused without replace; with it a preview, then the export only with the preview's fingerprint
        args: dict[str, Any] = {"file": out + "/a.obj"}
        got = self.run_tool("export_file", args, **base)
        self.assertEqual(got["out"]["error"]["code"], "invalid_arguments")
        self.assertIn("these files exist (give replace", got["out"]["error"]["message"])
        self.assertIn(out + "/a.mtl", got["out"]["error"]["message"])
        self.assertEqual(got["exports"], [])
        args["replace"] = True
        got = self.ok("export_file", args, **base)
        preview = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((preview["tool"], preview["needs_confirmation"], preview["nodes"], preview["node_count"]),
                         ("export_file", True, ["Genesis9"], 1))
        self.assertEqual([w["file"] for w in preview["will_overwrite"]], [out + "/a.obj", out + "/a.mtl"])
        self.assertEqual(sorted(preview["will_overwrite"][0]), ["file", "modified", "size"])
        self.assertRegex(preview["fingerprint"], r"^[0-9a-f]{16}$")
        self.assertEqual(got["exports"], [])
        got = self.ok("export_file", dict(args, _confirmed=preview["fingerprint"]), **base)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["overwritten"], r["written_count"], len(got["exports"])), (["a.mtl", "a.obj"], 2, 1))
        # the files changed since that preview; a made-up fingerprint; other nodes or options than previewed
        got = self.ok("export_file", args, **base)
        again = json.loads(got["out"]["content"][0]["text"])["fingerprint"]
        self.assertNotEqual(again, preview["fingerprint"])
        for confirmed, extra in ((preview["fingerprint"], {}), ("0" * 16, {}), (again, {"nodes": ["Camera"]}),
                                 (again, {"options": {"Scale": 2}})):
            got = self.run_tool("export_file", dict(args, _confirmed=confirmed, **extra), **base)
            self.assertEqual(got["out"]["error"]["code"], "failed", extra)
            self.assertIn("changed since the preview", got["out"]["error"]["message"])
            self.assertEqual(got["exports"], [], extra)

        usable = ("Options of DzObjExporter: DepthAxis, FloatPrecision, IgnoreInvisible, IncludeParented, LatAxis, "
                  "Scale, VertAxis, WriteMtllib, WriteVN")
        x = out + "/x.obj"
        for args, words in [({"file": out + "/x.abc"}, "file must end in .fbx or .obj"),
                            ({"file": "x.obj"}, "absolute path"), ({"file": out + "/../x.obj"}, "'..'"),
                            ({"file": out + "/missing/x.obj"}, "does not exist"), ({"file": out + "/d.obj"}, "is a folder"),
                            ({"file": lib + "/x.obj"}, "never go into a content directory"),
                            ({"file": x, "options": {"Nope": 1}}, "Nope: not an option of DzObjExporter. " + usable),
                            ({"file": x, "options": {"CollectMaps": True}}, "CollectMaps: set by this tool"),
                            ({"file": x, "options": {"RunSilent": 0}}, "RunSilent: set by this tool"),
                            ({"file": x, "options": {"Preset": "x"}}, "Preset: not accepted (of the text options only"),
                            ({"file": out + "/x.fbx", "options": {"SelectedOnly": True}}, "not an option of DzFbxExporter"),
                            ({"file": x, "options": {"IgnoreInvisible": 1}}, "IgnoreInvisible: must be true or false"),
                            ({"file": x, "options": {"FloatPrecision": 2.5}}, "must be a whole number"),
                            ({"file": x, "options": {"VertAxis": "up"}}, "must be X, Y or Z"),
                            ({"file": x, "options": {"Scale": "2"}}, "Scale: must be a number"),
                            ({"file": x, "options": [1]}, "options must be an object"),
                            ({"file": x, "nodes": ["Genesis9/hip"]}, "is a bone: name its figure"),
                            ({"file": x, "nodes": ["Nope"]}, "no node")]:
            got = self.run_tool("export_file", args, **base)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertEqual((got["exports"], got["undo"]), ([], []), args)
        self.assertFalse(os.path.exists(x))
        e = self.error("export_file", {"file": x}, nodes=[{"name": "Cube", "id": 1, "object": {}}], **base)
        self.assertEqual(e["code"], "invalid_arguments")
        self.assertIn("nothing to export", e["message"])
        # the exporter fails, or Daz Studio has none: the selection is back
        got = self.run_tool("export_file", {"file": x, "nodes": ["Camera"]}, **dict(base, export={"error": 3}))
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("did not write " + json.dumps(x) + " (error 3)", got["out"]["error"]["message"])
        self.assertEqual((got["exports"][0]["selected"], selection(got)), (["Camera"], (["Genesis9"], "Genesis9")))
        e = self.error("export_file", {"file": out + "/x.fbx"}, **dict(base, export={"missing": "DzFbxExporter"}))
        self.assertEqual((e["code"], e["message"]), ("failed", "Daz Studio has no DzFbxExporter"))

    def test_save_scene(self):
        # rules D15 and S16: a new file is saved at once and becomes the scene's file (Save As); overwriting, the open
        # file included, previews what is there and saves only with the preview's fingerprint
        tmp = self.folder()
        out = tmp + "/out"
        os.mkdir(out)
        new = out + "/new.duf"
        got = self.ok("save_scene", {"file": new.replace("/", "\\")})
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["file"], [w["file"] for w in r["written"]], r["overwritten"], r["open_file"],
                          r["unsaved_changes"]),
                         (new, [new, new + ".png", out + "/new.tip.png"], [], new, False))
        self.assertEqual((got["saves"], got["sceneFile"], got["needsSave"], got["undo"]), ([new], new, False, []))

        # where it is: the open file is overwritten only after a preview
        opened = {"file": new, "needsSave": True, "nodes": []}
        got = self.ok("save_scene", {}, scene=opened)
        preview = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((preview["tool"], preview["file"], preview["needs_confirmation"], preview["open_file"],
                          preview["unsaved_changes"]), ("save_scene", new, True, True, True))
        self.assertEqual([w["file"] for w in preview["will_overwrite"]], [new, new + ".png", out + "/new.tip.png"])
        self.assertEqual(got["saves"], [])
        got = self.ok("save_scene", {"_confirmed": preview["fingerprint"]}, scene=opened)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["overwritten"], got["saves"], got["needsSave"]), ([new, new + ".png", out + "/new.tip.png"],
                                                                             [new], False))
        # the files changed since the preview; a fingerprint for another file
        got = self.ok("save_scene", {}, scene=opened)
        fp = json.loads(got["out"]["content"][0]["text"])["fingerprint"]
        for args in ({"_confirmed": preview["fingerprint"]}, {"file": out + "/other.duf", "_confirmed": fp}):
            got = self.run_tool("save_scene", args, scene=opened)
            self.assertEqual(got["out"]["error"]["code"], "failed", args)
            self.assertIn("changed since the preview", got["out"]["error"]["message"])
            self.assertEqual(got["saves"], [], args)

        # another file with only Daz Studio's thumbnail there: previewed too; not the open file
        open(out + "/thumb.duf.png", "w").close()
        got = self.ok("save_scene", {"file": out + "/thumb.duf"}, scene=opened)
        preview = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual(([w["file"] for w in preview["will_overwrite"]], preview["open_file"], got["saves"]),
                         ([out + "/thumb.duf.png"], False, []))

        for args, words, case in [({}, "the scene has never been saved: give file", {"nodes": []}),
                                  ({"file": out + "/x.txt"}, "file must end in .duf", opened),
                                  ({"file": "x.duf"}, "absolute path", opened),
                                  ({"file": out + "/missing/x.duf"}, "does not exist", opened)]:
            got = self.run_tool("save_scene", args, scene=case)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"], args)
            self.assertEqual(got["saves"], [], args)
        # Daz Studio does not save: said, with a hint when it was to overwrite
        e = self.error("save_scene", {"file": out + "/err.duf"}, scene=opened, save={"error": 5})
        self.assertEqual(e["code"], "failed")
        self.assertTrue(e["message"].endswith("(error 5)"), e["message"])
        fp = self.text("save_scene", {}, scene=opened)["fingerprint"]
        e = self.error("save_scene", {"_confirmed": fp}, scene=opened, save={"error": 5})
        self.assertIn("(error 5); it may refuse to overwrite", e["message"])

    def test_delete_nodes(self):
        # rules D16 and S16: always a preview first, of the nodes that go (with everything parented to them) and of what
        # fits to or points at them; then one undo step that deletes only what was previewed
        nodes = scene()["nodes"]
        camera = [n for n in nodes if n["name"] == "Camera"][0]
        camera["props"] = [{"name": "Point At", "cls": "DzNumericNodeProperty", "value": 0, "target": "Genesis9"}]
        nodes.append({"name": "Environment Options", "id": 80, "cls": "DzEnvironmentNode", "sun": "Sun"})
        got = self.ok("delete_nodes", {"nodes": ["Genesis 9"]}, nodes=nodes)
        preview = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((preview["tool"], preview["needs_confirmation"], preview["count"], preview["bones"],
                          preview["viewport_camera"]), ("delete_nodes", True, 2, 3, False))
        self.assertEqual(preview["will_delete"],
                         [{"id": 10, "path": "Genesis9", "label": "Genesis 9", "kind": "figure"},
                          {"id": 30, "path": "Genesis9/hip/head/Hat", "label": "Hat", "kind": "prop"}])
        self.assertEqual(preview["affected"], [{"node": "Shirt", "fitted_to": "Genesis9"},
                                               {"node": "Camera", "property": "Point At", "points_at": "Genesis9"}])
        self.assertIn("One undo in Daz Studio brings them back", preview["note"])
        self.assertEqual((got["removed"], got["undo"]), ([], []))

        got = self.ok("delete_nodes", {"nodes": ["Genesis 9"], "_confirmed": preview["fingerprint"]}, nodes=nodes)
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["deleted"], r["count"], r["affected"], r["undo"]),
                         (preview["will_delete"], 2, preview["affected"], "DazBlenderMCP delete_nodes"))
        self.assertFalse({"tool", "will_delete", "needs_confirmation", "fingerprint"} & set(r))
        self.assertEqual((got["removed"], got["undo"]), (["Genesis9"], ["hold", "DazBlenderMCP delete_nodes"]))
        self.assertFalse({"Genesis9", "Genesis9/hip/head/Hat"} & {n["path"] for n in got["state"]})

        # only what was previewed: a made-up fingerprint, or one for other nodes, deletes nothing
        for args in ({"nodes": ["Genesis9"], "_confirmed": "0" * 16}, {"nodes": ["Hat"], "_confirmed": preview["fingerprint"]}):
            got = self.run_tool("delete_nodes", args, nodes=nodes)
            self.assertEqual(got["out"]["error"]["code"], "failed", args)
            self.assertIn("changed since the preview", got["out"]["error"]["message"])
            self.assertEqual((got["removed"], got["undo"]), ([], []), args)

        # a node inside another named one goes with it; a light the environment's sun points at; the viewport's camera
        fp = self.text("delete_nodes", {"nodes": ["#62", "Group"]}, nodes=nodes)
        self.assertEqual([row["path"] for row in fp["will_delete"]],
                         ["Group", "Group/Cube", "Group/Box", "Group/Sub", "Group/Sub/Cube"])
        got = self.ok("delete_nodes", {"nodes": ["#62", "Group"], "_confirmed": fp["fingerprint"]}, nodes=nodes)
        self.assertEqual(got["removed"], ["Group"])
        sun = self.text("delete_nodes", {"nodes": ["Sun"]}, nodes=nodes)
        self.assertEqual(sun["affected"], [{"node": "Environment Options", "property": "SS Sun Direction",
                                            "points_at": "Sun"}])
        self.assertTrue(self.text("delete_nodes", {"nodes": ["Camera"]}, nodes=nodes,
                                  viewport={"camera": "Camera"})["viewport_camera"])

        for names, words in ((["Genesis9/hip"], "is a bone: delete its figure"), (["Nope"], "no node")):
            got = self.run_tool("delete_nodes", {"nodes": names}, nodes=nodes)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", names)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual((got["removed"], got["undo"]), ([], []))
        # Daz Studio does not delete: the undo step is cancelled
        got = self.run_tool("delete_nodes", {"nodes": ["Genesis9"], "_confirmed": preview["fingerprint"]}, nodes=nodes,
                            remove={"fail": True})
        self.assertEqual(got["out"]["error"]["code"], "failed")
        self.assertIn("did not delete Genesis9; nothing was deleted", got["out"]["error"]["message"])
        self.assertEqual(got["undo"], ["hold", "cancel"])

    def find(self, arguments, nodes=None):
        """find_properties' result, with `rows`: its results (grouped by node, rule S20) as one list, each row with
        its node."""
        r = self.text("find_properties", arguments, nodes=morph_scene() if nodes is None else nodes)
        r["rows"] = [dict(row, node=g["node"]) for g in r.get("results", []) for row in g["properties"]]
        return r

    def test_find_properties(self):
        # rule D18: every word in the label, name or group path; a morph dial ("Value") by its modifier's name; by
        # default every figure with what is parented or fitted to it, bones and other nodes left out
        r = self.find({"query": "smile"})
        self.assertEqual((r["found"], r["searched"], r.get("truncated")), (3, 3, None))  # Genesis9, its hat, the shirt
        # rule S20: the rows of one node together, under it
        self.assertEqual([(g["node"], len(g["properties"])) for g in r["results"]], [("Genesis9", 2), ("Genesis9/Shirt", 1)])
        self.assertNotIn("node", r["results"][0]["properties"][0])
        self.assertEqual([(x["node"], x["property"], x["label"]) for x in r["rows"]],
                         [("Genesis9", "body_bs_Smile/Value", "Smile"), ("Genesis9", "body_bs_SmileOpen/Value", "Smile Open"),
                          ("Genesis9/Shirt", "body_bs_Smile/Value", "Smile")])
        first = r["rows"][0]
        self.assertEqual((first["group"], first["value"], first["default"], first["min"], first["max"]),
                         (EXPRESSIONS, 0.5, 0, 0, 1))
        self.assertNotIn("type", first)  # float goes without saying (rule S20)
        self.assertNotIn("min", r["rows"][1])  # limits only when they apply
        self.assertNotIn("hidden", first)
        self.assertNotIn("note", r)
        # hidden ones on request; the same label on several properties: all listed, never one guessed
        r = self.find({"query": "smile", "include_hidden": True})
        smiles = [(x["node"], x["property"]) for x in r["rows"] if x["label"] == "Smile"]
        self.assertEqual(smiles, [("Genesis9", "body_bs_Smile/Value"), ("Genesis9", "head_bs_Smile_HD/Value"),
                                  ("Genesis9/Shirt", "body_bs_Smile/Value")])
        self.assertTrue(r["rows"][2]["hidden"])
        # words across label and group; a label in Chinese found by its modifier's name; an own property by name
        r = self.find({"query": "Expressions OPEN"})
        self.assertEqual([x["property"] for x in r["rows"]], ["body_bs_SmileOpen/Value"])
        r = self.find({"query": "hunch"})
        self.assertEqual([(x["property"], x["label"]) for x in r["rows"]], [("body_ctrl_Hunch/Value", "\u9a7c\u80cc")])
        r = self.find({"query": "x translation"})
        self.assertEqual([(x["property"], x["value"]) for x in r["rows"]], [("XTranslate", 12.5)])
        r = self.find({"query": "brim"})  # a prop parented to a bone of the figure
        self.assertEqual([(x["node"], x["property"]) for x in r["rows"]], [("Genesis9/hip/head/Hat", "Brim/Value")])
        self.assertEqual(self.find({"query": "note"})["found"], 0)  # numbers only
        # only_changed: not at the default (the property's own value, D3)
        r = self.find({"query": "smile", "only_changed": True})
        self.assertEqual([(x["node"], x["property"]) for x in r["rows"]], [("Genesis9", "body_bs_Smile/Value")])
        # max_results: the total found, and that the list was cut
        r = self.find({"query": "smile", "max_results": 1})
        self.assertEqual((r["found"], len(r["rows"]), r["truncated"]), (3, 1, True))
        self.assertIn("showing 1 of 3", r["note"])
        # node: that node only, bones and other nodes too
        r = self.find({"query": "smile", "node": "Chair"})
        self.assertEqual((r["searched"], [(x["node"], x["property"]) for x in r["rows"]]),
                         (1, [("Chair", "body_bs_Smile/Value")]))
        r = self.find({"query": "bend", "node": "Genesis9/hip"})
        self.assertEqual([(x["node"], x["property"], x["min"], x["max"]) for x in r["rows"]],
                         [("Genesis9/hip", "XRotate", -45, 45)])
        r = self.find({"query": "zzz"})
        self.assertEqual((r["found"], r["rows"]), (0, []))
        self.assertNotIn("results", r)  # an empty list is left out (rule S20)
        self.assertIn("include_hidden", r["note"])
        for args, words in [({"query": "  "}, "no words"), ({"query": "smile", "node": "Nope"}, "no node")]:
            e = self.error("find_properties", args, nodes=morph_scene())
            self.assertEqual(e["code"], "invalid_arguments")
            self.assertIn(words, e["message"])
        # two figures with one path (two roots of one name): given by id, as D3 takes it
        twins = [{"name": "Genesis9", "id": 10, "cls": "DzFigure", "object": {"modifiers": [dial("body_bs_Smile", "Smile", "")]}},
                 {"name": "Genesis9", "id": 90, "cls": "DzFigure", "object": {"modifiers": [dial("body_bs_Smile", "Smile", "")]}}]
        r = self.find({"query": "smile"}, nodes=twins)
        self.assertEqual([x["node"] for x in r["rows"]], ["#10", "#90"])
        # reading only
        got = self.ok("find_properties", {"query": "smile"}, nodes=morph_scene())
        self.assertEqual(got["undo"], [])

    def test_property_address(self):
        # rules D8, D17 and D18: what find_properties gives goes back into set_properties and set_keyframes; the old
        # ways of naming a property keep working; an exact name wins over an address; a name or label several
        # properties have is refused, never guessed
        r = self.find({"query": "smile open"})
        found = r["rows"][0]
        got = self.ok("set_properties", {"changes": [{"node": found["node"], "property": found["property"], "value": 0.8},
                                                     {"node": "Genesis9", "property": "body_ctrl_Hunch/Value", "value": 1}]},
                      nodes=morph_scene())
        rows = json.loads(got["out"]["content"][0]["text"])["changed"]
        self.assertEqual([(x["property"], x["before"], x["after"]) for x in rows],
                         [("body_bs_SmileOpen/Value", 0, 0.8), ("body_ctrl_Hunch/Value", 0.2, 1)])
        mods = got["state"][0]["mods"]
        self.assertEqual((mods["body_bs_SmileOpen/Value"], mods["body_ctrl_Hunch/Value"], mods["body_bs_Smile/Value"],
                          mods["head_bs_Smile_HD/Value"]), (0.8, 1, 0.5, 0))
        shirt = {n["path"]: n for n in got["state"]}["Genesis9/Shirt"]
        self.assertEqual(shirt["mods"]["body_bs_Smile/Value"], 0)  # another node's dial of the same name
        # the old forms: a name, a name ignoring case, a unique label
        got = self.ok("set_properties", {"changes": [{"node": "Genesis9", "property": "xtranslate", "value": 1},
                                                     {"node": "Genesis9", "property": "Smile Open", "value": 0.3}]},
                      nodes=morph_scene())
        self.assertEqual((got["state"][0]["props"]["XTranslate"], got["state"][0]["mods"]["body_bs_SmileOpen/Value"]),
                         (1, 0.3))
        # an exact name wins over the same text as an address
        named = morph_scene()
        named[0]["props"].append({"name": "body_bs_SmileOpen/Value", "value": 0, "max": 9})
        got = self.ok("set_properties", {"changes": [{"node": "Genesis9", "property": "body_bs_SmileOpen/Value",
                                                      "value": 2}]}, nodes=named)
        self.assertEqual((got["state"][0]["props"]["body_bs_SmileOpen/Value"],
                          got["state"][0]["mods"]["body_bs_SmileOpen/Value"]), (2, 0))
        # "Value" alone, or a label two dials share: refused with how to name one
        for spec, words in [("Value", "4 properties of Genesis9 match \"Value\": name a modifier's as <modifier>/<name>, "
                                      "e.g. \"body_bs_Smile/Value\""),
                            ("Smile", "2 properties of Genesis9 match \"Smile\""),
                            ("smil", "names that contain it: Note, body_bs_Smile/Value, body_bs_SmileOpen/Value, "
                                     "head_bs_Smile_HD/Value"),  # by address or label
                            ("body_bs_Smile/value", "no property")]:
            got = self.run_tool("set_properties", {"changes": [{"node": "Genesis9", "property": spec, "value": 1}]},
                                nodes=morph_scene())
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", spec)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual(got["undo"], [], spec)
        # set_keyframes: two dials both named "Value" are two properties; the same address twice is one
        dials = [{"node": "Genesis9", "property": "body_bs_Smile/Value", "frames": [10], "values": [1]},
                 {"node": "Genesis9", "property": "body_bs_SmileOpen/Value", "frames": [10], "values": [0.5]}]
        got = self.ok("set_keyframes", {"keys": dials}, nodes=morph_scene())
        out = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual([x["property"] for x in out["keys"]], ["body_bs_Smile/Value", "body_bs_SmileOpen/Value"])
        keys = got["state"][0]["keys"]
        self.assertEqual((keys["body_bs_Smile/Value"], keys["body_bs_SmileOpen/Value"]),
                         ([[0, 0.5, 2], [1600, 1, 2]], [[0, 0, 2], [1600, 0.5, 2]]))
        e = self.error("set_keyframes", {"keys": [dials[0], dict(dials[0], frames=[20])]}, nodes=morph_scene())
        self.assertIn("keys[1]: the same property as keys[0]", e["message"])

    def surface(self, arguments, nodes=None, **kw):
        return self.run_tool("set_surface", arguments, nodes=surface_scene() if nodes is None else nodes, **kw)

    def test_set_surface_lists(self):
        # rule D19: without properties, the surfaces (by getName(); labels may be translated) with their shown
        # properties, values (colours linear 0-1) and maps; nothing changes and there is no undo step
        got = self.surface({"node": "Genesis9"})
        self.assertTrue(got["out"]["ok"], got["out"])
        self.assertEqual((got["undo"], got["maps"]), ([], []))
        r = json.loads(got["out"]["content"][0]["text"])
        body, head = r["surfaces"]
        self.assertEqual((r["node"], body["name"], body["shader"], body["hidden"], head["name"], head["label"]),
                         ("Genesis9", "Body", "Iray Uber", 1, "Head", "\u5934"))
        self.assertNotIn("label", body)
        self.assertEqual(body["properties"], [
            {"name": "Diffuse Color", "label": "Base Color", "value": [0.5, 0.4, 0.3], "map": "C:/tex/body.png"},
            {"name": "Glossy Roughness", "value": 0.5},
            {"name": "Base Mixing", "value": 0, "item": "PBR Metallicity/Roughness"},
            {"name": "Thin Walled", "value": False},
            {"name": "SubD Displacement Level", "value": 0},
            {"name": "Line Preview Color", "value": [1, 0, 0]},  # 8-bit, given linear
            {"name": "Normal Map", "value": 1},
            {"name": "Overlay", "image": True},
            {"name": "Fixed", "value": 0, "locked": True}])  # the hidden colour and the text are not listed
        self.assertEqual(head["properties"][0]["label"], "\u57fa\u672c\u989c\u8272")
        self.assertNotIn("note", r)
        r = json.loads(self.surface({"node": "Genesis9", "surfaces": ["Head"]})["out"]["content"][0]["text"])
        self.assertEqual([s["name"] for s in r["surfaces"]], ["Head"])
        # a listing larger than the room for it: the first surface whole, the rest counted
        many = [{"name": "Genesis9", "id": 10, "cls": "DzFigure", "object": {"surfaces": [
            {"name": s, "props": [{"name": "Property number %d" % i, "value": 0.25} for i in range(600)]}
            for s in ("A", "B", "C")]}}]
        r = json.loads(self.surface({"node": "Genesis9"}, nodes=many)["out"]["content"][0]["text"])
        self.assertEqual([(len(s.get("properties", [])), s.get("properties_total")) for s in r["surfaces"]],
                         [(600, None), (0, 600), (0, 600)])
        self.assertIn("2 surfaces give only properties_total", r["note"])
        for args, words in [({"node": "Cube"}, "Cube has no surfaces"),
                            ({"node": "Genesis9", "surfaces": ["Body", "Nope"]}, "no surface \"Nope\" on Genesis9; its "
                                                                                 "surfaces: Body, Head")]:
            got = self.surface(args)
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", args)
            self.assertIn(words, got["out"]["error"]["message"])

    def test_set_surface_changes(self):
        # rules D6 and D19: values by type (limits as D8, colours linear 0-1 also on 8-bit ones), maps from files
        # that exist, on the given surfaces or all, as one undo step; before and after per surface and property
        png = self.folder() + "/skin normal.png"
        open(png, "w").close()
        properties = {"Glossy Roughness": 1.5, "Diffuse Color": [1, 0, 0], "Thin Walled": True, "Base Mixing": 2,
                      "SubD Displacement Level": 2, "Line Preview Color": [0.5, 0.5, 0.5],
                      "Normal Map": {"map": png.replace("/", "\\")}, "Overlay": {"map": png}}
        got = self.surface({"node": "Genesis9", "surfaces": ["Body"], "properties": properties})
        self.assertTrue(got["out"]["ok"], got["out"])
        self.assertEqual(got["undo"], ["hold", "DazBlenderMCP set_surface"])
        r = json.loads(got["out"]["content"][0]["text"])
        self.assertEqual((r["node"], r["undo"]), ("Genesis9", "DazBlenderMCP set_surface"))
        rows = {x["property"]: x for x in r["changed"]}
        self.assertEqual({x["surface"] for x in r["changed"]}, {"Body"})
        self.assertEqual((rows["Glossy Roughness"]["before"], rows["Glossy Roughness"]["after"],
                          rows["Glossy Roughness"]["requested"], rows["Glossy Roughness"]["min"],
                          rows["Glossy Roughness"]["max"]), (0.5, 1, 1.5, 0, 1))
        self.assertEqual([(rows[k]["before"], rows[k]["after"]) for k in ("Diffuse Color", "Thin Walled", "Base Mixing",
                                                                         "SubD Displacement Level")],
                         [([0.5, 0.4, 0.3], [1, 0, 0]), (False, True), (0, 2), (0, 2)])
        # Daz Studio's own conversion, gamma 2.2: linear 0.5 is 186 (the sRGB curve would give 188), read as 0.4995
        self.assertEqual(rows["Line Preview Color"]["after"], [0.4995] * 3)
        self.assertEqual((rows["Normal Map"]["map_before"], rows["Normal Map"]["map_after"]), (None, png))
        self.assertEqual((rows["Overlay"]["map_before"], rows["Overlay"]["map_after"]), (None, png))
        self.assertNotIn("keyed_frame", rows["Glossy Roughness"])
        body = got["state"][0]["surfaces"]["Body"]
        self.assertEqual((body["Diffuse Color"]["value"], body["Glossy Roughness"]["value"], body["Thin Walled"],
                          body["Base Mixing"], body["Line Preview Color"], body["Normal Map"]["map"]),
                         ([1, 0, 0], 1, 1, 2, [186, 186, 186], png))
        self.assertEqual(got["state"][0]["surfaces"]["Head"]["Glossy Roughness"], 0.6)  # not given: unchanged
        self.assertEqual(got["maps"], [{"property": "Normal Map", "file": png}, {"property": "Overlay", "file": png}])
        # default: every surface; a map removed with null
        got = self.surface({"node": "Genesis9", "properties": {"Glossy Roughness": 0.2}})
        rows = json.loads(got["out"]["content"][0]["text"])["changed"]
        self.assertEqual([(x["surface"], x["before"], x["after"]) for x in rows], [("Body", 0.5, 0.2), ("Head", 0.6, 0.2)])
        got = self.surface({"node": "Genesis9", "surfaces": ["Body"], "properties": {"Diffuse Color": {"map": None}}})
        row = json.loads(got["out"]["content"][0]["text"])["changed"][0]
        self.assertEqual((row["map_before"], row["map_after"]), ("C:/tex/body.png", None))
        self.assertEqual(got["state"][0]["surfaces"]["Body"]["Diffuse Color"]["map"], None)
        # at a frame other than 0 Daz Studio keys the current frame, as D8 says
        got = self.surface({"node": "Genesis9", "surfaces": ["Body"], "properties": {"Glossy Roughness": 0.3}},
                           timeline={"time": 480})
        self.assertEqual(json.loads(got["out"]["content"][0]["text"])["changed"][0]["keyed_frame"], 3)

    def test_set_surface_refusals(self):
        # rule D19: everything is checked before anything changes; a map file that does not exist is refused before
        # setMap is called (Daz Studio would show a modal message)
        tmp = self.folder()
        png = tmp + "/a.png"
        for f in (png, tmp + "/notes.txt"):
            open(f, "w").close()
        os.mkdir(tmp + "/dir.png")
        before = self.surface({"node": "Genesis9"})["state"][0]["surfaces"]
        bad = [({"Nope": 1}, "no property \"Nope\" on surface Body; set_surface without properties lists them"),
               ({"glossy": 1}, "names that contain it: Glossy Roughness, Glossy Color"),
               ({"Diffuse Color": [1, 0]}, "Body/Diffuse Color: takes a colour [r, g, b], each 0 to 1"),
               ({"Diffuse Color": [255, 0, 0]}, "each 0 to 1"),
               ({"Thin Walled": 1}, "Body/Thin Walled: takes true or false"),
               ({"Base Mixing": 3}, "takes an item index: 0 PBR Metallicity/Roughness, 1 PBR Specular/Glossiness"),
               ({"SubD Displacement Level": 2.5}, "takes a whole number"),
               ({"Normal Map": "1"}, "the value must be a number"),
               ({"Overlay": 1}, "Body/Overlay: an image property"),
               ({"Thin Walled": {"map": png}}, "Body/Thin Walled: takes no map"),
               ({"Normal Map": {"map": png, "gamma": 1}}, "an object value is {\"map\""),
               ({"Normal Map": {"map": 5}}, "map takes an absolute image path, or null"),
               ({"Normal Map": {"map": "a.png"}}, "absolute path"),
               ({"Normal Map": {"map": tmp + "/../a.png"}}, "'..'"),
               ({"Normal Map": {"map": tmp + "/notes.txt"}}, "must be an image file"),
               ({"Normal Map": {"map": tmp + "/missing.png"}}, "no file"),
               ({"Normal Map": {"map": tmp + "/dir.png"}}, "no file"),
               ({"Fixed": 1}, "Body/Fixed: locked"),
               ({"Tags": 1}, "a DzStringProperty, which set_surface cannot set")]
        for props, words in bad:
            props = dict({"Glossy Roughness": 0.1}, **props)  # a good change first: it is not made either
            got = self.surface({"node": "Genesis9", "surfaces": ["Body"], "properties": props})
            self.assertEqual(got["out"]["error"]["code"], "invalid_arguments", props)
            self.assertIn(words, got["out"]["error"]["message"])
            self.assertEqual((got["undo"], got["maps"], got["state"][0]["surfaces"]), ([], [], before), props)
        # every given surface must have every given property: Head has no Thin Walled
        got = self.surface({"node": "Genesis9", "properties": {"Glossy Roughness": 0.1, "Thin Walled": True}})
        self.assertIn("no property \"Thin Walled\" on surface Head", got["out"]["error"]["message"])
        self.assertEqual((got["undo"], got["state"][0]["surfaces"]), ([], before))
        for args in ({"node": "Genesis9", "properties": {}}, {"node": "Genesis9", "properties": [1]}):
            self.assertIn("properties takes 1 to 100", self.surface(args)["out"]["error"]["message"])
        # Daz Studio does not take a colour or a map: the step is cancelled, which takes back what it did
        for prop, value in [({"name": "Tint", "cls": "DzFloatColorProperty", "fcolor": [0, 0, 0], "ignores": True},
                             [1, 1, 1]),
                            ({"name": "Bump", "value": 0, "map": None, "refuses": True}, {"map": png})]:
            nodes = [{"name": "Box", "id": 1, "object": {"surfaces": [{"name": "Default", "props": [
                {"name": "Glossy Roughness", "value": 0.5}, prop]}]}}]
            got = self.surface({"node": "Box", "properties": {"Glossy Roughness": 0.1, prop["name"]: value}},
                               nodes=nodes)
            self.assertEqual((got["out"]["error"]["code"], got["undo"]), ("failed", ["hold", "cancel"]), prop)
            self.assertIn("Default/" + prop["name"] + ": Daz Studio did not take", got["out"]["error"]["message"])


class CatalogTest(unittest.TestCase):
    def test_daz_tools(self):
        # rules D4, D5 and S9: the Daz tools, their limits, and which ones change the scene
        tools = {t["name"]: t for t in tooldefs.tools("daz")}
        self.assertEqual(list(tools)[3:-1], DAZ_TOOLS)
        self.assertEqual(list(tools)[-1], "wait_for_job")  # rule S17: the server's own, last
        self.assertNotIn("run_daz_script", [t["name"] for t in tooldefs.tools("blender")])
        for name, t in tools.items():
            raw = name == "run_daz_script"
            a = t["annotations"]
            idempotent = not raw and name not in {"load_content", "create_node", "render_image", "export_to_blender",
                                                  "load_from_blender", "send_to_blender"} | CONFIRMED
            self.assertEqual((a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"], a["openWorldHint"]),
                             (not raw and name not in CHANGING, name in DESTRUCTIVE, idempotent, False), name)
            # S16: the tools that overwrite or delete after a preview take a token and make Claude Code ask
            confirm = name in CONFIRMED
            self.assertEqual((t["_confirm"], "confirm" in t["inputSchema"]["properties"], "_meta" in t),
                             (confirm, confirm, confirm), name)
        self.assertEqual(tools["set_environment"]["inputSchema"]["properties"]["mode"]["enum"],
                         list(tooldefs.DAZ_ENV_MODES))
        self.assertEqual(tools["search_content"]["_runs"], "local")
        self.assertEqual(tools["render_image"]["inputSchema"]["properties"]["max_seconds"]["maximum"],
                         tooldefs.MAX_RENDER_SECONDS)
        self.assertLess(tooldefs.MAX_RENDER_SECONDS + 10, tools["render_image"]["_timeout_s"])  # room for Iray to start
        # the size of the tool definitions has its budget in test_tool_definitions.py
        size = tools["capture_viewport"]["inputSchema"]["properties"]["max_size"]
        self.assertEqual((size["minimum"], size["maximum"], size["default"]), (256, 1568, 1024))
        self.assertIn("Allow AI Scripts", tools["run_daz_script"]["description"])
        check = tooldefs.check_arguments
        schema = tools["get_node_details"]["inputSchema"]
        self.assertEqual(check(schema, {"node": "Genesis9", "properties": "all", "max_properties": 5}), [])
        self.assertEqual(check(schema, {"node": ""}), ["argument 'node' must have at least 1 characters"])
        self.assertEqual(check(schema, {"node": "x" * 501}), ["argument 'node' must have at most 500 characters"])
        self.assertEqual(len(check(schema, {"node": "x", "properties": "some"})), 1)
        self.assertEqual(check(tools["capture_viewport"]["inputSchema"], {"max_size": 2000}),
                         ["argument 'max_size' must be at most 1568"])

    def test_nested_arguments(self):
        # rule S10: lists and the objects in them are checked too, each problem named by where it is
        tools = {t["name"]: t for t in tooldefs.tools("daz")}
        check = tooldefs.check_arguments
        changes = tools["set_properties"]["inputSchema"]
        self.assertEqual(check(changes, {"changes": [{"node": "N", "property": "X", "value": v}
                                                     for v in (1, 0.5, True, [1, 2, 3])]}), [])
        self.assertEqual(check(changes, {"changes": []}), ["argument 'changes' must have at least 1 items"])
        self.assertEqual(check(changes, {"changes": [{"node": "N", "property": "X", "value": "1", "extra": 1},
                                                     {"node": ""}, 7]}),
                         ["argument 'changes[0].value' must be a number or boolean or array",
                          "unknown argument 'changes[0].extra'", "missing argument 'changes[1].property'",
                          "missing argument 'changes[1].value'",
                          "argument 'changes[1].node' must have at least 1 characters",
                          "argument 'changes[2]' must be a object"])
        many = check(changes, {"changes": [{"node": 1}] * 50})
        self.assertEqual(len(many), tooldefs.MAX_ERRORS)
        self.assertEqual(check(changes, {"changes": [{"node": "N", "property": "X", "value": 1}] * 101}),
                         ["argument 'changes' must have at most 100 items"])
        create = tools["create_node"]["inputSchema"]
        self.assertEqual(check(create, {"kind": "camera", "position": [1, "a", 3], "rotation": [1, 2]}),
                         ["argument 'position[1]' must be a number", "argument 'rotation' must have at least 3 items"])
        self.assertEqual(check(create, {"kind": "camera", "position": [1, True, 3]}),
                         ["argument 'position[1]' must be a number"])  # a boolean is not a number
        frame = tools["frame_camera"]["inputSchema"]
        self.assertEqual(check(frame, {"nodes": ["a", ""]}), ["argument 'nodes[1]' must have at least 1 characters"])
        search = tools["search_content"]["inputSchema"]
        self.assertEqual(check(search, {"query": "g9", "kind": "pose", "max_results": 5}), [])
        self.assertEqual(len(check(search, {"query": "g9", "kind": "poses"})), 1)

    def test_plugin_tool_names(self):
        # rule M15: the plugin's presence lists exactly the tools the server sends to Daz Studio
        with open(os.path.join(_support.ROOT, "daz", "plugin", "src", "DbmcpPlugin.cpp"), encoding="utf-8") as f:
            source = f.read()
        found = re.search(r"const QStringList &toolNames\(\)\s*\{(.*?)\n\}", source, re.S)
        raw_name = re.search(r'kRawTool\[\] = "(\w+)"', source)
        assert found and raw_name, "toolNames() or kRawTool not found in DbmcpPlugin.cpp"
        body = found.group(1)
        names = re.findall(r'QStringLiteral\("(\w+)"\)', body)
        raw = raw_name.group(1)
        self.assertIn("kRawTool", body)
        app = sorted(t["name"] for t in tooldefs.tools("daz") if t["_runs"] == "app")
        self.assertEqual(sorted(names + [raw]), app)
        self.assertNotIn("search_content", names)


if __name__ == "__main__":
    unittest.main()
