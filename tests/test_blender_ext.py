"""The Blender extension without Blender: what it is built from, its manifest, and that its tools match the server's
catalog (rules B1, B5 to B12, with S9 and S11). What needs Blender itself is checked live (tests/blender/)."""

import ast
import os
import py_compile
import re
import shutil
import sys
import tempfile
import tomllib
import types
import unittest

import _support
from dbmcp import __version__, catalog
from dbmcp import server as srv
from dbmcp.mailbox import ToolError

sys.path.insert(0, os.path.join(_support.ROOT, "tools"))
import build_blender_ext  # noqa: E402

EXT = os.path.join(_support.ROOT, "blender", build_blender_ext.EXT_ID)


def source(name):
    with open(os.path.join(EXT, name), encoding="utf-8") as f:
        return f.read()


CONFIRMED = {"export_file", "save_file", "delete_objects"}  # B16 to B18: overwrite or delete after a preview (S16)
CHANGING = {"create_object", "set_properties", "set_keyframes", "rename_items", "set_material", "frame_camera",
            "render_image", "import_daz_package", "export_to_daz", "set_world", "send_to_daz"} | CONFIRMED
ADDING = {"create_object", "render_image", "import_daz_package", "export_to_daz", "send_to_daz"} | CONFIRMED  # not idempotent
DESTRUCTIVE = {"run_blender_python", "export_to_daz", "send_to_daz"} | CONFIRMED  # B5; B14 (and S18) overwrite files in content_dir with replace
BRIDGE_REPO = os.path.join(os.path.dirname(_support.ROOT), "DazBlenderBridge")


def constants(name, text=None):
    """The module-level constants of an extension module, evaluated without importing bpy: they are built from
    literals, earlier constants, tuple() and re.compile()."""
    found = {}
    for node in ast.parse(text if text is not None else source(name)).body:
        if not (isinstance(node, ast.Assign) and all(isinstance(t, ast.Name) for t in node.targets)):
            continue
        try:
            value = eval(compile(ast.Expression(node.value), name, "eval"),  # our own source, not input
                         {"__builtins__": {"tuple": tuple, "len": len}, "re": re}, found)
        except (NameError, AttributeError):
            continue  # built from bpy or other modules
        for t in node.targets:
            found[t.id] = value
    return found


def handler_names(tools_source):
    """The tool names tools.handlers() returns (the presence lists them, M15), read without importing bpy."""
    for node in ast.walk(ast.parse(tools_source)):
        if isinstance(node, ast.FunctionDef) and node.name == "handlers":
            ret = next(n for n in ast.walk(node) if isinstance(n, ast.Return))
            return sorted(k.value for k in ret.value.keys)
    return []


EXPORT_STEPS = ("plan_export", "plan_clothing", "lexists", "write_export", "export_to_daz", "export_clothing")


def export_calls(text):
    """In bridge.py's export_to_daz: the calls that plan, check for existing files and write, in line order (method
    names), read without importing bpy."""
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.FunctionDef) and node.name == "export_to_daz":
            calls = [(c.lineno, c.func.attr) for c in ast.walk(node) if isinstance(c, ast.Call)
                     and isinstance(c.func, ast.Attribute) and c.func.attr in EXPORT_STEPS]
            return [name for _, name in sorted(calls)]
    return []


def import_calls(text):
    """In bridge.py: the operator classes, and the order of the calls to the importer and to push_undo in
    import_daz_package (method names, by line), read without importing bpy."""
    tree = ast.parse(text)
    operators = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)
                 and any(ast.unparse(b).endswith("Operator") for b in n.bases)]
    calls = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "import_daz_package":
            calls = [(c.lineno, c.func.attr) for c in ast.walk(node) if isinstance(c, ast.Call)
                     and isinstance(c.func, ast.Attribute) and c.func.attr in ("import_package", "push_undo")]
    return operators, [name for _, name in sorted(calls)]


BRIDGE_KEY = "bl_ext.user_default.dbb_bridge"  # DazBlenderBridge's module when installed from a zip


def bridge_lookup(text, modules):
    """bridge.py's bridge_module() and its version check, run without Blender: their source with stand-ins for bpy (the
    enabled extensions are `modules`' keys) and for sys.modules."""
    names = ("version_of", "check_version", "bridge_module")
    body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name in names]
    preferences = types.SimpleNamespace(addons=dict.fromkeys(modules))
    namespace = dict(constants("bridge.py", text), re=re, ToolError=ToolError,
                     sys=types.SimpleNamespace(modules=modules),
                     bpy=types.SimpleNamespace(context=types.SimpleNamespace(preferences=preferences)))
    exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
    return namespace["bridge_module"]


def bridge_stand_in(version, exporter=True):
    """A DazBlenderBridge extension module whose exporter has PLUGIN_VERSION `version` (None: none)."""
    found = types.SimpleNamespace(**({} if version is None else {"PLUGIN_VERSION": version}))
    return types.SimpleNamespace(__name__=BRIDGE_KEY, importer=object(), **({"exporter": found} if exporter else {}))


class BlenderExtensionTest(unittest.TestCase):
    def test_catalog_matches_the_extension(self):
        # rule S11: the server sends a tool only when the presence lists it; rules B5 and B6 with S9: the raw-Python
        # tool is destructive, the tools that change the file are not read-only, and check_scene is read-only
        tools = {t["name"]: t for t in catalog.tools("blender")}
        app_tools = sorted(n for n, t in tools.items() if t["_runs"] == "app")
        self.assertEqual(app_tools, handler_names(source("tools.py")))
        # negative control: a tool missing from handlers() shows up
        self.assertNotEqual(app_tools, handler_names(source("tools.py").replace('"capture_viewport": ', '"x": ')))
        self.assertEqual(len(tools), 23)  # with the server's own send_to_daz and wait_for_job (rules S17, S18)
        for name, t in tools.items():
            raw = name == "run_blender_python"
            a = t["annotations"]
            self.assertEqual((a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"], a["openWorldHint"]),
                             (not raw and name not in CHANGING, name in DESTRUCTIVE, not raw and name not in ADDING,
                              False), name)
            # rule S16: the tools that overwrite or delete take a confirm token and ask Claude Code's user each time
            self.assertEqual((t["_confirm"], "confirm" in t["inputSchema"]["properties"], "_meta" in t),
                             (name in CONFIRMED,) * 3, name)
        self.assertTrue(tools["check_scene"]["annotations"]["readOnlyHint"])
        # the size of the tool definitions has its budget in test_tool_definitions.py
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

    def test_extension_limits_match_the_catalog(self):
        # the lists the extension checks against are the ones the schemas offer the model
        props = {t["name"]: t["inputSchema"]["properties"] for t in catalog.tools("blender")}
        edit, render, check = constants("edit.py"), constants("render.py"), constants("check.py")
        # rule B7: the kinds create_object makes
        self.assertEqual(edit["KINDS"], catalog.BLENDER_KINDS)
        self.assertEqual(props["create_object"]["kind"]["enum"], list(catalog.BLENDER_KINDS))
        # negative control: a kind the extension lacks shows up
        self.assertNotEqual(constants("edit.py", source("edit.py").replace('"monkey": "Suzanne"', '"x": "X"'))
                            ["KINDS"], catalog.BLENDER_KINDS)
        # rule B9: the kinds of data rename_items renames
        self.assertEqual(tuple(edit["RENAME_KINDS"]), catalog.RENAME_KINDS)
        # rule B10: the Principled BSDF inputs set_material sets are its arguments
        self.assertLessEqual(set(edit["SOCKETS"]), set(props["set_material"]))
        # rule B11: the time limit and the engines
        self.assertEqual(render["MAX_SECONDS"], catalog.MAX_RENDER_SECONDS)
        self.assertEqual(sorted(render["ENGINES"]), sorted(props["render_image"]["engine"]["enum"]))
        self.assertEqual(sorted(render["FORMATS"]), [".jpeg", ".jpg", ".png"])
        timeout = next(t for t in catalog.tools("blender") if t["name"] == "render_image")["_timeout_s"]
        self.assertLess(catalog.MAX_RENDER_SECONDS + 10, timeout)  # room to save the file and the preview
        # rule B12: the checks check_scene runs
        self.assertEqual(check["CHECKS"], catalog.CHECKS)
        self.assertEqual(props["check_scene"]["checks"]["items"]["enum"], list(catalog.CHECKS))
        # rule B19: set_keyframes' interpolations and its limit on keys
        anim = constants("anim.py")
        self.assertEqual(sorted(anim["INTERPOLATIONS"]), sorted(props["set_keyframes"]["interpolation"]["enum"]))
        self.assertEqual(anim["MAX_KEYS"], catalog.MAX_KEYS)
        self.assertEqual(props["set_keyframes"]["keys"]["items"]["properties"]["frames"]["maxItems"], catalog.MAX_KEYS)
        # rule B15: Blender's own HDRIs set_world takes by name (the description lists them)
        world, files = constants("world.py"), constants("files.py")
        self.assertEqual(world["STUDIO_LIGHTS"], catalog.STUDIO_LIGHTS)
        self.assertTrue(all(n in next(t for t in catalog.tools("blender") if t["name"] == "set_world")["description"]
                            for n in catalog.STUDIO_LIGHTS))
        # rules B16 to B18 with S16: the formats export_file writes, and the argument that carries the fingerprint
        self.assertEqual(tuple(files["EXPORTERS"]), catalog.EXPORT_FORMATS)
        self.assertEqual(files["CONFIRMED"], srv.CONFIRMED)
        self.assertLessEqual({"filepath", "check_existing", "export_use_gltfpack", "overwrite_textures", "batch_mode",
                              "use_selection", "export_selected_objects", "selected_objects_only"}, files["FIXED"])

    def test_import_undo(self):
        # rule B13: the importer is called directly and one undo step is pushed after it; no operator wraps it (one
        # crashed Blender 5.3, measured 2026-12-06: bridge.py's docstring). tests/blender/accept_item5a.py checks
        # that one undo takes the import back
        bridge = constants("bridge.py")
        self.assertEqual((bridge["UNDO_NAME"], bridge["BRIDGE_ID"]), ("DazBlenderMCP import_daz_package", "dbb_bridge"))
        text = source("bridge.py")
        self.assertEqual(import_calls(text), ([], ["import_package", "push_undo"]))
        # negative controls: a push before the import, a missing push and a wrapping operator show up
        pushed_first = text.replace("    snapshot = Snapshot(context)\n",
                                    "    snapshot = Snapshot(context)\n    tools.push_undo(UNDO_NAME)\n")
        self.assertEqual(import_calls(pushed_first)[1], ["push_undo", "import_package", "push_undo"])
        self.assertEqual(import_calls(text.replace("    tools.push_undo(UNDO_NAME)\n", ""))[1], ["import_package"])
        wrapped = text + "\n\nclass DBMCP_OT_x(bpy.types.Operator):\n    pass\n"
        self.assertEqual(import_calls(wrapped)[0], ["DBMCP_OT_x"])
        schema = next(t for t in catalog.tools("blender") if t["name"] == "import_daz_package")["inputSchema"]
        self.assertEqual(catalog.check_arguments(schema, {"manifest": "C:/p/manifest.json", "subdivision": False}), [])
        self.assertNotEqual(catalog.check_arguments(schema, {}), [])
        # the importer's options are the schema's, each default true; a failed import puts the timeline (exchange
        # format 0.10) back too, the start before the end (Blender moves the other one when they would cross)
        self.assertEqual(sorted(bridge["IMPORT_OPTIONS"]), sorted(set(schema["properties"]) - {"manifest"}))
        self.assertEqual({schema["properties"][k]["default"] for k in bridge["IMPORT_OPTIONS"]}, {True})
        timeline = [s for s in bridge["SCENE_SETTINGS"] if s[0] in ("", "render")]
        self.assertEqual(timeline, [("render", "fps"), ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"),
                                    ("", "frame_current")])
        swapped = text.replace('("", "frame_start"), ("", "frame_end")', '("", "frame_end"), ("", "frame_start")')
        self.assertNotEqual([s for s in constants("bridge.py", swapped)["SCENE_SETTINGS"] if s[0] == ""],
                            [("", "frame_start"), ("", "frame_end"), ("", "frame_current")])

    def test_export_checks_before_writing(self):
        # rule B14: DazBlenderBridge's plan_* build the files without writing them; the existing ones are checked
        # (os.path.lexists) before write_export, and export_to_daz / export_clothing, which write at once, are not used
        text = source("bridge.py")
        self.assertEqual(export_calls(text), ["plan_clothing", "plan_export", "lexists", "write_export"])
        # negative controls: writing before the check, and the exporter's own writing entry point, show up
        early = text.replace("    # B14: files already in the content directory",
                             "    exporter.write_export(files, manifest, folder)\n"
                             "    # B14: files already in the content directory")
        self.assertEqual(export_calls(early), ["plan_clothing", "plan_export", "write_export", "lexists", "write_export"])
        direct = text.replace("exporter.write_export(files, manifest, folder)", "exporter.export_to_daz(context, obj)")
        self.assertIn("export_to_daz", export_calls(direct))
        # the lists the extension checks against are the ones the schema offers
        bridge = constants("bridge.py")
        props = next(t for t in catalog.tools("blender") if t["name"] == "export_to_daz")["inputSchema"]["properties"]
        self.assertEqual((bridge["MAP_SIZES"], bridge["PROJECTIONS"]), (catalog.BAKE_SIZES, catalog.PROJECTIONS))
        self.assertEqual(props["map_size"]["enum"], list(catalog.BAKE_SIZES))
        self.assertEqual(props["projection"]["enum"], list(catalog.PROJECTIONS))
        self.assertLessEqual(set(bridge["FIGURE_OPTIONS"]) | set(bridge["CLOTHING_OPTIONS"]), set(props))
        check = catalog.check_arguments
        schema = {"type": "object", "properties": props, "required": ["content_dir"], "additionalProperties": False}
        self.assertEqual(check(schema, {"content_dir": "C:/Lib", "shape_keys": ["Belly"], "pose": True,
                                        "map_size": 1024, "replace": True}), [])
        for bad in ({"shape_keys": ["Belly"]}, {"content_dir": "C:/Lib", "map_size": 300},
                    {"content_dir": "C:/Lib", "projection": "cape"}, {"content_dir": "C:/Lib", "shape_keys": []},
                    {"content_dir": "C:/Lib", "pose": True, "animation": True, "frame_start": -1},
                    {"content_dir": "C:/Lib", "pose": True, "animation": True, "frame_end": 2.5}):
            self.assertNotEqual(check(schema, bad), [], bad)
        # the animation options are figure options
        self.assertLessEqual({"animation", "frame_start", "frame_end"}, set(bridge["FIGURE_OPTIONS"]))
        self.assertEqual(check(schema, {"content_dir": "C:/Lib", "pose": True, "animation": True, "frame_start": 0,
                                        "frame_end": 29}), [])
        # animation alone is told to add pose, not that there is nothing to send (measured in plan item 5d's run)
        self.assertLess(text.index("give pose: true too"), text.index("nothing to send"))
        self.assertLess(text.index("apply only with animation: true"), text.index("nothing to send"))

    def test_bridge_version(self):
        """Rules B13 and B14: import_daz_package and export_to_daz refuse a DazBlenderBridge older than Ferry 0.2.0
        (its exporter's PLUGIN_VERSION, compared as numbers) or without a version, as `failed`, sending the user to
        Ferry 0.2.0 or later; 0.2.0 and later are used."""
        text = source("bridge.py")
        for version in ("0.2.0", "0.2", "0.10.0", "0.2.1", "1.0.0"):
            module = bridge_stand_in(version)
            self.assertIs(bridge_lookup(text, {BRIDGE_KEY: module})(), module, version)
        for version, exporter, says in (("0.1.9", True, "is version 0.1.9"), ("0.1.0", True, "is version 0.1.0"),
                                        (None, True, "has no version"), ("", True, "has no version"),
                                        (None, False, "has no version")):
            with self.assertRaises(ToolError, msg=(version, exporter)) as caught:
                bridge_lookup(text, {BRIDGE_KEY: bridge_stand_in(version, exporter)})()
            self.assertEqual(caught.exception.code, "failed")
            self.assertIn(says, caught.exception.message)
            self.assertIn("install Ferry 0.2.0 or later, which installs DazBlenderBridge's Daz scripts and Blender "
                          "extension together", caught.exception.message)
        # without the extension (or with another module of that name) the call says it is not enabled
        for modules in ({}, {BRIDGE_KEY: types.SimpleNamespace(__name__=BRIDGE_KEY)}):
            with self.assertRaises(ToolError) as caught:
                bridge_lookup(text, modules)()
            self.assertIn("DazBlenderBridge is not enabled in this Blender", caught.exception.message)
        # negative control: without the check an old one would be used
        unchecked = text.replace("                check_version(module)\n", "")
        self.assertNotEqual(unchecked, text)
        old = bridge_stand_in("0.1.9")
        self.assertIs(bridge_lookup(unchecked, {BRIDGE_KEY: old})(), old)

    def test_attached_rows(self):
        """Rule B13: an object DazBlenderBridge attached to a figure already in the scene (its report's attached_to,
        its plan item 12.4) carries attached_to in its row of import_daz_package's result; other objects do not."""
        text = source("bridge.py")
        body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "_row"]
        namespace: dict = {}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        row = namespace["_row"]
        mesh = types.SimpleNamespace(vertices=[0] * 8, polygons=[0] * 6, shape_keys=None)
        shirt = types.SimpleNamespace(name="Shirt", type="MESH", parent=None, data=mesh, modifiers=[])
        rig = types.SimpleNamespace(name="Rig", type="ARMATURE", parent=None, data=types.SimpleNamespace(bones=[1]))
        attached = {"Shirt": {"figure": "Genesis 9 Mesh", "armature": "Genesis 9"}}
        got = row(shirt, {"Shirt": "shirt"}, attached)
        self.assertEqual((got["package_id"], got["attached_to"], got["vertices"]),
                         ("shirt", {"figure": "Genesis 9 Mesh", "armature": "Genesis 9"}, 8))
        self.assertNotIn("attached_to", row(rig, {}, attached))
        self.assertNotIn("attached_to", row(shirt, {}, {}))

    def test_bridge_lists_match(self):
        # the map sizes and projections are DazBlenderBridge's (bake.SIZES, schema.PROJECTIONS): read from the sibling
        # repository when it is there
        bake = os.path.join(BRIDGE_REPO, "blender", "dbb_bridge", "bake.py")
        schema = os.path.join(BRIDGE_REPO, "src", "dbb_format", "schema.py")
        if not (os.path.isfile(bake) and os.path.isfile(schema)):
            self.skipTest("DazBlenderBridge is not next to this repository")
        with open(bake, encoding="utf-8") as f:
            sizes = constants("bake.py", f.read())["SIZES"]
        with open(schema, encoding="utf-8") as f:
            projections = constants("schema.py", f.read())["PROJECTIONS"]
        self.assertEqual((tuple(sizes), tuple(projections)), (catalog.BAKE_SIZES, catalog.PROJECTIONS))

    def test_schemas(self):
        # rules B8 and B10: what the server refuses before the request reaches Blender (S10)
        schemas = {t["name"]: t["inputSchema"] for t in catalog.tools("blender")}
        check = catalog.check_arguments
        material = schemas["set_material"]
        for good in ({"material": "Red", "base_color": [1, 0, 0]}, {"material": "Red", "base_color": [1, 0, 0, 0.5]},
                     {"material": "Red", "base_color": "#ff8800", "objects": ["Cube"], "slot": 0}):
            self.assertEqual(check(material, good), [], good)
        for bad in ({"material": "Red", "base_color": "#zz0000"}, {"material": "Red", "base_color": [1, 0]},
                    {"material": "Red", "base_color": [2, 0, 0]}, {"material": "Red", "roughness": 1.5},
                    {"base_color": [1, 0, 0]}):
            self.assertNotEqual(check(material, bad), [], bad)
        create = schemas["create_object"]
        self.assertEqual(check(create, {"kind": "cube", "size": 0.5, "location": [0, 0, 1]}), [])
        self.assertNotEqual(check(create, {"kind": "cube", "size": 0}), [])  # exclusiveMinimum
        self.assertNotEqual(check(create, {"kind": "torus"}), [])
        changes = schemas["set_properties"]
        self.assertEqual(check(changes, {"changes": [{"object": "Cube", "path": "location[2]", "value": 1.5},
                                                     {"path": "render.engine", "value": "CYCLES"},
                                                     {"object": "Cube", "path": "parent", "value": None}]}), [])
        self.assertNotEqual(check(changes, {"changes": [{"object": "Cube", "path": "location"}]}), [])
        self.assertNotEqual(check(changes, {"changes": []}), [])
        self.assertNotEqual(check(schemas["check_scene"], {"checks": ["everything"]}), [])
        self.assertNotEqual(check(schemas["render_image"], {"max_seconds": catalog.MAX_RENDER_SECONDS + 1}), [])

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
