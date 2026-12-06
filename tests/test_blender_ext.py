"""The Blender extension without Blender: what it is built from, its manifest, and that its tools match the server's
catalog (rules B1 and B5, with S9 and S11). What needs Blender itself is checked live (tests/blender/)."""

import ast
import os
import py_compile
import shutil
import sys
import tempfile
import tomllib
import unittest

import _support
from dbmcp import __version__, catalog

sys.path.insert(0, os.path.join(_support.ROOT, "tools"))
import build_blender_ext  # noqa: E402

EXT = os.path.join(_support.ROOT, "blender", build_blender_ext.EXT_ID)


def source(name):
    with open(os.path.join(EXT, name), encoding="utf-8") as f:
        return f.read()


def handler_names(tools_source):
    """The tool names tools.handlers() returns (the presence lists them, M15), read without importing bpy."""
    for node in ast.walk(ast.parse(tools_source)):
        if isinstance(node, ast.FunctionDef) and node.name == "handlers":
            ret = next(n for n in ast.walk(node) if isinstance(n, ast.Return))
            return sorted(k.value for k in ret.value.keys)
    return []


class BlenderExtensionTest(unittest.TestCase):
    def test_catalog_matches_the_extension(self):
        # rule S11: the server sends a tool only when the presence lists it; rule B5 with S9: only the raw-Python
        # tool is marked as changing the file
        tools = {t["name"]: t for t in catalog.tools("blender")}
        app_tools = sorted(n for n, t in tools.items() if t["_runs"] == "app")
        self.assertEqual(app_tools, handler_names(source("tools.py")))
        # negative control: a tool missing from handlers() shows up
        self.assertNotEqual(app_tools, handler_names(source("tools.py").replace('"capture_viewport": ', '"x": ')))
        for name, t in tools.items():
            raw = name == "run_blender_python"
            a = t["annotations"]
            self.assertEqual((a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"]), (not raw, raw, not raw))
        size = tools["capture_viewport"]["inputSchema"]["properties"]["max_size"]
        self.assertEqual((size["minimum"], size["maximum"], size["default"]), (256, 1568, 1024))
        # the description sends the user to the switch the extension really has (rule B5)
        self.assertIn("3D View sidebar > MCP > Allow AI Python", tools["run_blender_python"]["description"])
        init = source("__init__.py")
        self.assertIn('bl_category = "MCP"', init)
        self.assertIn('bl_label = "Allow AI Python (This Session)"', init)
        schema = tools["get_object_details"]["inputSchema"]
        self.assertEqual(catalog.check_arguments(schema, {"object": "Cube", "max_items": 5}), [])
        self.assertEqual(catalog.check_arguments(schema, {"object": "x" * 256}),
                         ["argument 'object' must have at most 255 characters"])

    def test_assembly(self):
        # rule B1: the extension carries copies of the bpy-free modules it imports, imported relatively
        out = tempfile.mkdtemp(prefix="dbmcp-ext-")
        self.addCleanup(shutil.rmtree, out, True)
        dest = build_blender_ext.assemble(out)
        self.assertEqual(sorted(os.listdir(os.path.join(dest, "dbmcp"))), sorted(build_blender_ext.MODULES))
        with open(os.path.join(dest, "blender_manifest.toml"), "rb") as f:
            manifest = tomllib.load(f)
        self.assertEqual((manifest["id"], manifest["version"]), (build_blender_ext.EXT_ID, __version__))
        self.assertEqual(manifest["blender_version_min"], "5.2.0")
        self.assertEqual(list(manifest["permissions"]), ["files"])  # a mailbox folder, no network
        reason = manifest["permissions"]["files"]
        self.assertTrue(len(reason) <= 64 and not reason.endswith("."), reason)
        for folder, _, files in os.walk(dest):
            for name in files:
                if not name.endswith(".py"):
                    continue
                path = os.path.join(folder, name)
                py_compile.compile(path, cfile=os.path.join(out, "x.pyc"), doraise=True)
                with open(path, encoding="utf-8") as f:
                    tree = ast.parse(f.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("dbmcp"):
                        self.assertGreater(node.level, 0, f"{path}: import dbmcp relatively")
                    if folder.endswith("dbmcp") and isinstance(node, (ast.Import, ast.ImportFrom)):
                        names = [a.name for a in node.names] + [getattr(node, "module", None) or ""]
                        self.assertFalse(any(n.split(".")[0] == "bpy" for n in names), f"{path} imports bpy")


if __name__ == "__main__":
    unittest.main()
