"""The Daz Studio tools: their definitions (catalog.py) and the DAZ Script that runs them
(daz/plugin/scripts/dbmcp_tools.dsa), the script run under Node with stand-ins for Daz Studio's objects
(tests/daz_stub.js). Skipped without Node; the live checks are in tests/daz/."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest

import _support
from dbmcp import catalog

SCRIPT = os.path.join(_support.ROOT, "daz", "plugin", "scripts", "dbmcp_tools.dsa")
STUB = os.path.join(_support.TESTS, "daz_stub.js")
NODE = shutil.which("node") or ""
DAZ_TOOLS = ["get_scene_summary", "get_node_details", "capture_viewport", "run_daz_script"]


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


@unittest.skipUnless(NODE, "node not found")
class DazScriptTest(unittest.TestCase):
    def run_tool(self, tool, arguments=None, raw=True, viewport=None, nodes=None):
        tmp = tempfile.mkdtemp(prefix="dbmcp-dsa-")
        self.addCleanup(shutil.rmtree, tmp, True)
        results = os.path.join(tmp, "results")
        os.mkdir(results)
        case = {"job": {"tool": tool, "argumentsJson": json.dumps(arguments or {}), "resultsDir": results,
                        "outFile": os.path.join(tmp, "out.json"), "appVersion": "6.26.2026.30901",
                        "pluginVersion": "0.1.0", "pid": 4242, "mailbox": "C:/m", "rawScripts": raw},
                "scene": scene() if nodes is None else {"nodes": nodes}, "viewport": viewport or {}}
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
        info = self.text("get_app_info", raw=False)
        self.assertEqual((info["app"], info["pid"], info["scene"], info["raw_script"]),
                         ("DAZ Studio", 4242, "C:/scenes/test.duf", False))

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
        self.assertEqual((first["id"], first["label"], first["type"], first["bones"], first["selected"]),
                         (10, "Genesis 9", "DzFigure", 3, True))
        self.assertEqual(rows[2]["fitted_to"], "Genesis9")
        self.assertTrue(rows[4]["hidden"])
        self.assertEqual(rows[4]["label"], "\u805a\u5149\u706f")  # non-ASCII survives the ASCII result file
        self.assertNotIn("hidden", rows[3])
        self.assertEqual((s["selection"], s["primary_selection"], s["truncated"]), (["Genesis9"], "Genesis9", False))
        self.assertEqual(s["scene"], {"file": "C:/scenes/test.duf", "needs_save": True, "frame": 0})
        short = self.text("get_scene_summary", {"max_nodes": 3})
        self.assertEqual((short["shown"], short["truncated"], short["counts"]["nodes"]), (3, True, 11))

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

    def test_node_details(self):
        # rule D3
        d = self.text("get_node_details", {"node": "Genesis9"})
        self.assertEqual((d["name"], d["label"], d["kind"], d["parent"], d["children"], d["bones"], d["selected"]),
                         ("Genesis9", "Genesis 9", "figure", None, ["hip"], 3, True))
        self.assertEqual(d["object"], {"shapes": 1, "modifiers": 2, "materials": 18, "vertices": 25182})
        self.assertEqual(d["channels"]["translate"], [0, 0, 0])
        # changed only: the user's own values, not what other properties add (ERC), nor values at their default
        self.assertEqual([(p["name"], p.get("owner")) for p in d["properties"]],
                         [("XTranslate", None), ("body_bs_Smile", "body_bs_Smile")])
        smile = d["properties"][1]
        self.assertEqual((smile["label"], smile["group"], smile["value"], smile["default"]),
                         ("Smile", "Morphs/Expressions", 0.5, 0))
        self.assertEqual((d["properties_total"], d["properties_matched"]), (4, 2))
        everything = self.text("get_node_details", {"node": "Genesis9", "properties": "all"})
        self.assertEqual(len(everything["properties"]), 4)
        driven = [p for p in everything["properties"] if p["name"] == "body_ctrl_Erc"][0]
        self.assertEqual((driven["value"], driven["raw"]), (0.3, 0))
        self.assertEqual([p["type"] for p in everything["properties"]], ["bool", "float", "float", "float"])
        found = self.text("get_node_details", {"node": "Genesis9", "properties": "all", "filter": "expressions"})
        self.assertEqual([p["name"] for p in found["properties"]], ["body_bs_Smile"])
        few = self.text("get_node_details", {"node": "Genesis9", "properties": "all", "max_properties": 1})
        self.assertEqual((few["properties_shown"], few["properties_matched"]), (1, 4))
        shirt = self.text("get_node_details", {"node": "Shirt", "properties": "none"})
        self.assertEqual(shirt["fitted_to"], "Genesis9")
        self.assertNotIn("properties", shirt)

    def test_property_kinds(self):
        # rule D3: enum, bool and color are int properties in Daz Studio; each is reported as itself
        props = [{"name": "Mode", "cls": "DzEnumProperty", "value": 2, "def": 0, "items": ["a", "b", "c"]},
                 {"name": "On", "cls": "DzBoolProperty", "value": 0, "def": 1},
                 {"name": "Tint", "cls": "DzColorProperty", "value": 255, "raw": 255, "def": 255, "color": [0, 0, 255]},
                 {"name": "Glow", "cls": "DzFloatColorProperty", "value": 1, "raw": 9, "def": 1, "color": [9, 9, 9]},
                 {"name": "Count", "cls": "DzIntProperty", "value": 3, "def": 3, "min": 1, "max": 9},
                 {"name": "Note", "cls": "DzStringProperty", "value": "x" * 300},
                 {"name": "Map", "value": 1, "def": 1, "map": "C:/t/diffuse.png", "locked": True, "hidden": True}]
        d = self.text("get_node_details", {"node": "N", "properties": "all"},
                      nodes=[{"name": "N", "id": 1, "props": props}])
        rows = {p["name"]: p for p in d["properties"]}
        self.assertEqual((rows["Mode"]["type"], rows["Mode"]["value"], rows["Mode"]["item"]), ("enum", 2, "c"))
        self.assertEqual((rows["On"]["type"], rows["On"]["value"]), ("bool", False))
        self.assertEqual((rows["Tint"]["type"], rows["Tint"]["value"]), ("color", [0, 0, 255]))
        self.assertEqual((rows["Count"]["type"], rows["Count"]["min"], rows["Count"]["max"]), ("int", 1, 9))
        self.assertTrue(rows["Note"]["value"].endswith("...[cut]"))
        self.assertEqual((rows["Map"]["map"], rows["Map"]["locked"], rows["Map"]["hidden"]),
                         ("C:/t/diffuse.png", True, True))
        changed = self.text("get_node_details", {"node": "N"}, nodes=[{"name": "N", "id": 1, "props": props}])
        self.assertEqual([p["name"] for p in changed["properties"]], ["Mode", "On", "Glow"])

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


class CatalogTest(unittest.TestCase):
    def test_daz_tools(self):
        # rules D4 and D5 (with S9): the Daz tools, their limits, and which one changes the scene
        tools = {t["name"]: t for t in catalog.tools("daz")}
        self.assertEqual(list(tools)[3:], DAZ_TOOLS)
        self.assertEqual([t["name"] for t in catalog.tools("blender")], ["list_instances", "use_instance",
                                                                          "get_app_info"])
        for name, t in tools.items():
            raw = name == "run_daz_script"
            a = t["annotations"]
            self.assertEqual((a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"]), (not raw, raw, not raw))
        size = tools["capture_viewport"]["inputSchema"]["properties"]["max_size"]
        self.assertEqual((size["minimum"], size["maximum"], size["default"]), (256, 1568, 1024))
        self.assertIn("Allow AI Scripts", tools["run_daz_script"]["description"])
        check = catalog.check_arguments
        schema = tools["get_node_details"]["inputSchema"]
        self.assertEqual(check(schema, {"node": "Genesis9", "properties": "all", "max_properties": 5}), [])
        self.assertEqual(check(schema, {"node": ""}), ["argument 'node' must have at least 1 characters"])
        self.assertEqual(check(schema, {"node": "x" * 501}), ["argument 'node' must have at most 500 characters"])
        self.assertEqual(len(check(schema, {"node": "x", "properties": "some"})), 1)
        self.assertEqual(check(tools["capture_viewport"]["inputSchema"], {"max_size": 2000}),
                         ["argument 'max_size' must be at most 1568"])


if __name__ == "__main__":
    unittest.main()
