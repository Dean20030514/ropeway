# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Blender extension without Blender: what it is built from, its manifest, that its tools match the server's
catalog (rules B1, B5 to B12, with S9 and S11), and set_modifiers, edit_shader and apply_motion (rules B20 to B22)
run on stand-ins for Blender's objects. What needs Blender itself is checked live (tests/blender/)."""

import ast
import contextlib
import copy
import hashlib
import inspect
import itertools
import json
import math
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import threading
import time
import tomllib
import types
import unittest
from unittest import mock

import _support
from dbmcp import ToolError, __version__, image, mailbox, pyrun, text
import tooldefs

EXT_ID = "dazblender_mcp"
EXT = os.path.join(_support.ROOT, "blender", EXT_ID)
MODULES = ("__init__.py", "pyrun.py")  # what the extension takes from src/dbmcp, besides the mailbox module


def source(name):
    with open(os.path.join(EXT, name), encoding="utf-8") as f:
        return f.read()


# B16 to B18 and B20: overwrite, delete or apply after a preview (S16)
CONFIRMED = {"export_file", "save_file", "delete_objects", "set_modifiers"}
TOKEN_WHEN_APPLYING = {"set_modifiers"}  # B20: only its calls that apply need the token; Claude Code is not asked each time
CHANGING = {"create_object", "set_properties", "set_keyframes", "rename_items", "set_material", "frame_camera",
            "render_image", "import_daz_package", "export_to_daz", "set_world", "send_to_daz", "edit_shader",
            "apply_motion", "wait_for_job"} | CONFIRMED  # rules S17, M17: wait_for_job's cancel stops a render
ADDING = {"create_object", "render_image", "import_daz_package", "export_to_daz", "send_to_daz",
          "edit_shader"} | CONFIRMED  # not idempotent
DESTRUCTIVE = {"run_blender_python", "export_to_daz", "send_to_daz"} | CONFIRMED  # B5; B14 (and S18) overwrite files in content_dir with replace
BRIDGE_REPO = os.path.join(os.path.dirname(_support.ROOT), "bridge")  # DazBlenderBridge, next to mcp\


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


def rust_str_arrays(text):
    """The `pub const NAME: [&str; N] = [...];` of a Rust source (DazBlenderBridge's schema.rs) as tuples, each checked
    against the length it declares."""
    arrays = {}
    for m in re.finditer(r"^pub const (\w+): \[&str; (\d+)\] =\s*\[(.*?)\];", text, re.M | re.S):
        items = tuple(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(3)))
        if len(items) != int(m.group(2)):
            raise ValueError(f"{m.group(1)}: {len(items)} items, {m.group(2)} declared")
        arrays[m.group(1)] = items
    return arrays


def handler_names(tools_source):
    """The tool names tools.handlers() returns (the presence lists them, M15), read without importing bpy."""
    for node in ast.walk(ast.parse(tools_source)):
        if isinstance(node, ast.FunctionDef) and node.name == "handlers":
            ret = next(n for n in ast.walk(node) if isinstance(n, ast.Return))
            return sorted(k.value for k in ret.value.keys)
    return []


EXPORT_STEPS = ("plan_cameras", "plan_export", "plan_clothing", "lexists", "write_export", "export_to_daz", "export_clothing")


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
        tools = {t["name"]: t for t in tooldefs.tools("blender")}
        app_tools = sorted(n for n, t in tools.items() if t["_runs"] == "app")
        self.assertEqual(app_tools, handler_names(source("tools.py")))
        # negative control: a tool missing from handlers() shows up
        self.assertNotEqual(app_tools, handler_names(source("tools.py").replace('"capture_viewport": ', '"x": ')))
        self.assertEqual(len(tools), 26)  # with the server's own send_to_daz and wait_for_job (rules S17, S18)
        for name, t in tools.items():
            raw = name == "run_blender_python"
            a = t["annotations"]
            self.assertEqual((a["readOnlyHint"], a["destructiveHint"], a["idempotentHint"], a["openWorldHint"]),
                             (not raw and name not in CHANGING, name in DESTRUCTIVE, not raw and name not in ADDING,
                              False), name)
            # rule S16: the tools that overwrite or delete take a confirm token and ask Claude Code's user each time;
            # rule B20: set_modifiers takes one for the calls that apply, and runs the others at once without asking
            self.assertEqual((t["_confirm"], "confirm" in t["inputSchema"]["properties"]), (name in CONFIRMED,) * 2,
                             name)
            self.assertEqual("_meta" in t, name in CONFIRMED - TOKEN_WHEN_APPLYING, name)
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
        self.assertEqual(tooldefs.check_arguments(schema, {"object": "Cube", "max_items": 5}), [])
        self.assertEqual(tooldefs.check_arguments(schema, {"object": "x" * 256}),
                         ["argument 'object' must have at most 255 characters"])

    def test_extension_limits_match_the_catalog(self):
        # the lists the extension checks against are the ones the schemas offer the model
        props = {t["name"]: t["inputSchema"]["properties"] for t in tooldefs.tools("blender")}
        edit, render, check = constants("edit.py"), constants("render.py"), constants("check.py")
        # rule B7: the kinds create_object makes
        self.assertEqual(edit["KINDS"], tooldefs.BLENDER_KINDS)
        self.assertEqual(props["create_object"]["kind"]["enum"], list(tooldefs.BLENDER_KINDS))
        # negative control: a kind the extension lacks shows up
        self.assertNotEqual(constants("edit.py", source("edit.py").replace('"monkey": "Suzanne"', '"x": "X"'))
                            ["KINDS"], tooldefs.BLENDER_KINDS)
        # rule B9: the kinds of data rename_items renames
        self.assertEqual(tuple(edit["RENAME_KINDS"]), tooldefs.RENAME_KINDS)
        # rule B10: the Principled BSDF inputs set_material sets are its arguments
        self.assertLessEqual(set(edit["SOCKETS"]), set(props["set_material"]))
        # rule B11: the time limit and the engines
        self.assertEqual(render["MAX_SECONDS"], tooldefs.MAX_RENDER_SECONDS)
        self.assertEqual(sorted(render["ENGINES"]), sorted(props["render_image"]["engine"]["enum"]))
        self.assertEqual(sorted(render["FORMATS"]), [".jpeg", ".jpg", ".png"])
        timeout = next(t for t in tooldefs.tools("blender") if t["name"] == "render_image")["_timeout_s"]
        self.assertLess(tooldefs.MAX_RENDER_SECONDS + 10, timeout)  # room to save the file and the preview
        # rules B11, M17 and S17: a Cycles render that becomes a job renders in a child Blender, which stops when
        # wait_for_job's cancel asks; the child gets up to CHILD_EXTRA_S beyond its limit within the call's timeout,
        # and the grace period covers Cycles' batches with room to spare (it stops up to about 37 s after the SIGINT,
        # measured in plan item 63)
        with open(os.path.join(_support.ROOT, "rust", "src", "server.rs"), encoding="utf-8") as f:
            detach = float(re.search(r"pub const DETACH_S: f64 = ([\d.]+);", f.read()).group(1))
        self.assertEqual(render["CHILD_AFTER_S"], detach)
        self.assertLess(tooldefs.MAX_RENDER_SECONDS + render["CHILD_EXTRA_S"] + render["STOP_GRACE_S"], timeout)
        self.assertGreaterEqual(render["STOP_GRACE_S"], 37 + 15)
        render_tool = next(t for t in tooldefs.tools("blender") if t["name"] == "render_image")
        self.assertTrue(render_tool["_stop"])
        self.assertEqual(props["wait_for_job"]["cancel"], {"type": "boolean", "default": False})
        # rule B12: the checks check_scene runs
        self.assertEqual(check["CHECKS"], tooldefs.CHECKS)
        self.assertEqual(props["check_scene"]["checks"]["items"]["enum"], list(tooldefs.CHECKS))
        # rule B19: set_keyframes' interpolations and its limit on keys
        anim = constants("anim.py")
        self.assertEqual(sorted(anim["INTERPOLATIONS"]), sorted(props["set_keyframes"]["interpolation"]["enum"]))
        self.assertEqual(anim["MAX_KEYS"], tooldefs.MAX_KEYS)
        # rule B22: the matches apply_motion takes at most, and the frames it takes
        self.assertEqual(constants("bridge.py")["MAX_BONES"], props["apply_motion"]["bones"]["maxItems"])
        self.assertEqual((props["apply_motion"]["frame_end"]["maximum"], anim["MAX_FRAME"]), (anim["MAX_FRAME"],) * 2)
        self.assertEqual(props["set_keyframes"]["keys"]["items"]["properties"]["frames"]["maxItems"], tooldefs.MAX_KEYS)
        # rule B15: Blender's own HDRIs set_world takes by name (the description lists them)
        world, files = constants("world.py"), constants("files.py")
        self.assertEqual(world["STUDIO_LIGHTS"], tooldefs.STUDIO_LIGHTS)
        self.assertTrue(all(n in next(t for t in tooldefs.tools("blender") if t["name"] == "set_world")["description"]
                            for n in tooldefs.STUDIO_LIGHTS))
        # rules B16 to B18 with S16: the formats export_file writes, and the argument that carries the fingerprint
        self.assertEqual(tuple(files["EXPORTERS"]), tooldefs.EXPORT_FORMATS)
        self.assertEqual(files["CONFIRMED"], "_confirmed")  # the server's (rust/src/server.rs, SPEC.md S16)
        self.assertLessEqual({"filepath", "check_existing", "export_use_gltfpack", "overwrite_textures", "batch_mode",
                              "use_selection", "export_selected_objects", "selected_objects_only"}, files["FIXED"])
        # rules B20 and B21: the ops of set_modifiers and edit_shader, their limits, and the keys an op may have are
        # the ones the schema offers (the server refuses other keys before Blender sees them, S10)
        mods, shader = constants("modifiers.py"), constants("shader.py")
        for tool, key, module, ops, limit in (("set_modifiers", "changes", mods, tooldefs.MODIFIER_OPS,
                                               tooldefs.MAX_MODIFIER_CHANGES),
                                              ("edit_shader", "ops", shader, tooldefs.SHADER_OPS, tooldefs.MAX_SHADER_OPS)):
            schema = props[tool][key]
            self.assertEqual((module["OPS"], module.get("MAX_CHANGES", module.get("MAX_OPS"))), (ops, limit), tool)
            self.assertEqual((schema["items"]["properties"]["op"]["enum"], schema["maxItems"]), (list(ops), limit))
            self.assertEqual(set(module["KEYS"]), set(ops))
            self.assertEqual(set(schema["items"]["properties"]), {"op"}.union(*module["KEYS"].values()), tool)
            self.assertTrue(all(set(module["REQUIRED"][op]) <= set(module["KEYS"][op]) for op in ops), tool)
        # negative control: a key the extension takes and the schema lacks shows up
        more = constants("shader.py", source("shader.py").replace('"add": ("node", "type")',
                                                                  '"add": ("node", "type", "x")'))
        self.assertNotEqual(set(props["edit_shader"]["ops"]["items"]["properties"]),
                            {"op"}.union(*more["KEYS"].values()))

    def test_import_undo(self):
        # rule B13: the importer is called directly and one undo step is pushed after it; no operator wraps it (one
        # crashed Blender 5.3, measured 2026-12-06: bridge.py's docstring). `cargo xtask accept blender 5a` checks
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
        schema = next(t for t in tooldefs.tools("blender") if t["name"] == "import_daz_package")["inputSchema"]
        self.assertEqual(tooldefs.check_arguments(schema, {"manifest": "C:/p/manifest.json", "subdivision": False}), [])
        self.assertNotEqual(tooldefs.check_arguments(schema, {}), [])
        # the importer's options are the schema's, each default true; a failed import puts the timeline (exchange
        # format 0.10) back too, the start before the end (Blender moves the other one when they would cross)
        self.assertEqual(sorted(bridge["IMPORT_OPTIONS"]), sorted(set(schema["properties"]) - {"manifest"}))
        self.assertEqual({schema["properties"][k]["default"] for k in bridge["IMPORT_OPTIONS"]}, {True})
        frames = ("fps", "fps_base", "frame_start", "frame_end", "frame_current")
        timeline = [s for s in bridge["SCENE_SETTINGS"] if s[1] in frames]
        self.assertEqual(timeline, [("render", "fps"), ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"),
                                    ("", "frame_current")])
        swapped = text.replace('("", "frame_start"), ("", "frame_end")', '("", "frame_end"), ("", "frame_start")')
        self.assertNotEqual([s for s in constants("bridge.py", swapped)["SCENE_SETTINGS"] if s[1] in frames],
                            timeline)
        # and what set_camera changes (DazBlenderBridge 0.4.0, its cameras.set_scene_camera: report["scene"] keys)
        self.assertLessEqual({("", "camera"), ("render", "resolution_x"), ("render", "resolution_y"),
                              ("render", "pixel_aspect_x"), ("render", "pixel_aspect_y")},
                             set(bridge["SCENE_SETTINGS"]))
        # and set_world (0.4.0, its lighting.set_world: report["scene"] world, exposure); the fake user it gives the
        # world it replaced is put back by Snapshot (`cargo xtask accept blender 5a` checks it in Blender)
        self.assertLessEqual({("", "world"), ("view_settings", "exposure")}, set(bridge["SCENE_SETTINGS"]))
        self.assertIn("self.world[0].use_fake_user = self.world[1]", text)

    def test_importer_options(self):
        """Rule B13: the call's importer options, each default true, go to the importer; set_camera and set_world
        only to one that takes them (DazBlenderBridge 0.4.0+, its plan items 19.1, 19.2), since an older one refuses
        the keywords."""
        text = source("bridge.py")
        body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "importer_options"]
        bridge = constants("bridge.py")
        namespace = {"inspect": inspect, "IMPORT_OPTIONS": bridge["IMPORT_OPTIONS"],
                     "NEWER_OPTIONS": bridge["NEWER_OPTIONS"]}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        options = namespace["importer_options"]

        def new(folder, context, apply_daz_pose=True, subdivision=True, animation=True, set_timeline=True,
                set_camera=True, set_world=True):
            pass

        def cameras_only(folder, context, apply_daz_pose=True, subdivision=True, animation=True, set_timeline=True,
                         set_camera=True):  # DazBlenderBridge d46cccb-9d8794b
            pass

        def old(folder, context, apply_daz_pose=True, subdivision=True, animation=True, set_timeline=True):
            pass
        self.assertEqual(options({"manifest": "m", "set_camera": False, "animation": False}, new),
                         {"apply_daz_pose": True, "subdivision": True, "animation": False, "set_timeline": True,
                          "set_camera": False, "set_world": True})
        self.assertEqual(options({"set_world": False}, cameras_only),
                         {"apply_daz_pose": True, "subdivision": True, "animation": True, "set_timeline": True,
                          "set_camera": True})
        self.assertEqual(options({"set_camera": False}, old),
                         {"apply_daz_pose": True, "subdivision": True, "animation": True, "set_timeline": True})
        # the import passes them through this function
        self.assertIn("options = importer_options(a, bridge.importer.import_package)", text)

    def test_clothing_options(self):
        """Rule B14: smoothing, face_groups and content_type go to plan_clothing only when given, so an older
        DazBlenderBridge works as before without them; one whose plan_clothing lacks a given one (before 0.4.0, its
        plan item 20) is refused. smoothing false is none, an object changes the exporter's own default. The clothing
        row of the result shows what went into the manifest."""
        text = source("bridge.py")
        body = [n for n in ast.parse(text).body
                if isinstance(n, ast.FunctionDef) and n.name in ("clothing_options", "asset_row")]
        bridge = constants("bridge.py")
        namespace = {"inspect": inspect, "ToolError": ToolError, "NEWER_CLOTHING": bridge["NEWER_CLOTHING"],
                     "tools": types.SimpleNamespace(clip=lambda v, n=200: str(v)[:n]), "shown": lambda p, c: p}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        options, row = namespace["clothing_options"], namespace["asset_row"]
        default = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}

        def new(context, obj, figure, content_dir, package_dir, projection="figure", save_asset=True, author="A",
                smoothing=default, face_groups="figure", content_type="Follower/Wardrobe"):  # DazBlenderBridge 6bf028e
            pass

        def old(context, obj, figure, content_dir, package_dir, projection="figure", save_asset=True, author="A"):
            pass
        for given, expected in (({"figure": "G9", "projection": "dress_loose"}, {}), ({"smoothing": True}, {}),
                                ({"smoothing": False}, {"smoothing": None}),
                                ({"smoothing": {"iterations": 4, "collide": False}},
                                 {"smoothing": dict(default, iterations=4, collide=False)}),
                                ({"face_groups": "blender", "content_type": "Follower/Wardrobe/Shirt"},
                                 {"face_groups": "blender", "content_type": "Follower/Wardrobe/Shirt"})):
            self.assertEqual(options(new, given, "0.4.0"), expected, given)
        self.assertEqual(default["iterations"], 2)  # the exporter's default is not changed
        self.assertEqual(options(old, {"projection": "footwear", "save_clothing": False}, "0.3.0"), {})
        for given, named in (({"smoothing": False}, "smoothing needs"),
                             ({"face_groups": "blender", "content_type": "Follower/Wardrobe"},
                              "face_groups, content_type need")):
            with self.assertRaises(ToolError) as caught:
                options(old, given, "0.3.0")
            self.assertEqual(caught.exception.code, "failed")
            self.assertIn(named + " DazBlenderBridge 0.4.0 or later", str(caught.exception))
            self.assertIn("(version 0.3.0)", str(caught.exception))
        # the export passes them through this function
        self.assertIn("**clothing_options(clothing.plan_clothing, a, exporter.PLUGIN_VERSION)", text)
        asset = {"type": "clothing", "name": "Skirt", "target_label": "Genesis 9", "path": "p.duf",
                 "smoothing": None, "face_groups": "blender", "content_type": "Follower/Wardrobe/Skirt"}
        self.assertEqual(row(asset, "C:/Lib"), {"type": "clothing", "name": "Skirt", "target": "Genesis 9",
                                                "file": "p.duf", "smoothing": None, "face_groups": "blender",
                                                "content_type": "Follower/Wardrobe/Skirt"})
        older = {k: v for k, v in asset.items() if k not in bridge["NEWER_CLOTHING"]}  # DazBlenderBridge 0.3.0
        self.assertEqual(set(row(older, "C:/Lib")), {"type", "name", "target", "file"})
        self.assertNotIn("face_groups", row(dict(asset, type="morph", value=1.0), "C:/Lib"))

    def test_shape_sent(self):
        """Rule B14 (plan item 33): the shape DazBlenderBridge 0.4.0's plan_export wrote (report "shape", its plan item
        21.2c) becomes the result's shape and is noted with its shape_sent once the package is written, so the next
        export does not send it again; an exporter without shape_sent is not asked (a warning says the shape goes
        again), nor is one when no shape went; the shape's own warnings join the export's."""
        text = source("bridge.py")
        body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "shape_sent"]
        namespace = {"MAX_ROWS": 2, "tools": types.SimpleNamespace(clip=lambda v, n=200: str(v)[:n])}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        shape_sent = namespace["shape_sent"]
        noted = []

        class New:  # DazBlenderBridge e410500
            PLUGIN_VERSION = "0.4.0"

            @staticmethod
            def shape_sent(obj, report):
                noted.append((obj, report))
                return len(report["shape"]["sent"])

        report = {"shape": {"sliders": 3, "sent": {"c": 0.123456, "a": 1, "b": 0.0}, "warnings": []}}
        self.assertEqual(shape_sent(New, "Genesis 9", report), ({"sliders": 3, "sent": {"a": 1.0, "b": 0.0}}, []))
        self.assertEqual(noted, [("Genesis 9", report)])
        noted.clear()
        for nothing in ({}, {"shape": {"sliders": 0, "sent": {}, "warnings": ["w"]}}):  # no shape went
            self.assertEqual(shape_sent(New, "Genesis 9", nothing), (None, []))
        self.assertEqual(noted, [])

        class Without:  # an exporter that writes the shape and has no shape_sent
            PLUGIN_VERSION = "0.3.9"
        out, warnings = shape_sent(Without, "Genesis 9", report)
        self.assertEqual(out["sliders"], 3)
        self.assertEqual(warnings, ["DazBlenderBridge 0.3.9 does not note the shape it sent: the next export sends it "
                                    "again"])

        class Failing(New):
            @staticmethod
            def shape_sent(obj, report):
                raise KeyError("dbb_daz_shape")
        out, warnings = shape_sent(Failing, "Genesis 9", report)
        self.assertEqual(out["sliders"], 3)
        self.assertEqual(len(warnings), 1)
        self.assertIn("noting it on the armature failed (KeyError: 'dbb_daz_shape'): the next export sends it again",
                      warnings[0])
        # export_to_daz: the shape's warnings join the plan's (before the pose's, as DazBlenderBridge's own export
        # does), shape_sent runs only after write_export and only for a figure (never for clothing or cameras alone),
        # and its shape goes into the result
        self.assertIn('warnings += (report.get("shape") or {}).get("warnings", [])', text)
        lines = text.splitlines()
        write = next(i for i, s in enumerate(lines) if "exporter.write_export(files, manifest, folder)" in s)
        call = next(i for i, s in enumerate(lines) if "shape_sent(exporter, obj, report) if kind == \"figure\" else (None, [])" in s)
        self.assertLess(write, call)
        self.assertIn('out["shape"] = shape', text)

    def test_export_cameras(self):
        """Rule B14 (plan item 34): `cameras` goes with a figure's changes (plan_export's cameras), or alone (a package
        of cameras only, plan_cameras: a folder and no content directory, only animation and its frames); never with
        clothing. Cameras are camera objects, each once, and an exporter without plan_cameras or plan_export's
        cameras (before DazBlenderBridge 0.4.0, its plan item 19.3) is refused before anything is planned."""
        text = source("bridge.py")
        body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)
                and n.name in ("export_kind", "camera_objects", "camera_support")]
        bridge = constants("bridge.py")
        objects = {"Cam": types.SimpleNamespace(name="Cam", type="CAMERA"),
                   "Cam.001": types.SimpleNamespace(name="Cam.001", type="CAMERA"),
                   "Genesis 9": types.SimpleNamespace(name="Genesis 9", type="ARMATURE")}

        def invalid(message):  # tools.invalid
            return ToolError("invalid_arguments", message)

        def find_object(scene, name):
            if name not in objects:
                raise invalid(f"no object named {name!r}")
            return objects[name]
        namespace = {"inspect": inspect, "ToolError": ToolError, "invalid": invalid,
                     "tools": types.SimpleNamespace(clip=lambda v, n=200: str(v)[:n], find_object=find_object),
                     **{k: bridge[k] for k in ("FIGURE_OPTIONS", "CLOTHING_OPTIONS", "CAMERA_OPTIONS")}}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        kind, objs, support = namespace["export_kind"], namespace["camera_objects"], namespace["camera_support"]
        alone = {"cameras": ["Cam"], "folder": "C:/out/cams"}
        for given in (alone, dict(alone, animation=True, frame_start=1, frame_end=48), dict(alone, content_dir="C:/L"),
                      dict(alone, pose=False, bake_detail=False)):
            self.assertEqual(kind(given), "cameras", given)
        self.assertEqual(kind({"content_dir": "C:/L", "pose": True, "cameras": ["Cam"]}), "figure")
        self.assertEqual(kind({"content_dir": "C:/L", "shape_keys": ["Belly"]}), "figure")
        self.assertEqual(kind({"content_dir": "C:/L", "figure": "Genesis 9"}), "clothing")
        for given, words in ((dict(alone, object="Genesis 9"), "object do not apply to cameras alone"),
                             (dict(alone, replace=True, pose_name="P"), "replace, pose_name do not apply to cameras"),
                             (dict(alone, map_size=1024), "map_size do not apply to cameras alone"),
                             (dict(alone, projection="figure"), "projection do not apply to cameras alone"),
                             (dict(alone, frame_start=1), "frame_start and frame_end apply only with animation"),
                             ({"cameras": ["Cam"]}, "give folder (a new folder for the package): cameras alone"),
                             ({"cameras": ["Cam"], "figure": "Genesis 9", "content_dir": "C:/L"},
                              "cameras do not go with clothing"),
                             ({"pose": True}, "give content_dir"),
                             ({"content_dir": "C:/L"}, "Blender-made mesh as clothing, or cameras)")):
            with self.assertRaises(ToolError) as caught:
                kind(given)
            self.assertEqual(caught.exception.code, "invalid_arguments", given)
            self.assertIn(words, str(caught.exception), given)
        # camera objects, each once; another object is refused
        self.assertEqual([o.name for o in objs(None, ["Cam", "Cam.001", "Cam"])], ["Cam", "Cam.001"])
        with self.assertRaises(ToolError) as caught:
            objs(None, ["Cam", "Genesis 9"])
        self.assertIn("'Genesis 9' is a armature object, not a camera", str(caught.exception))

        class New:  # DazBlenderBridge e410500
            PLUGIN_VERSION = "0.4.0"

            @staticmethod
            def plan_cameras(context, cameras, package_dir, animation=False, frame_start=None, frame_end=None,
                             report=None):
                pass

            @staticmethod
            def plan_export(context, obj, content_dir, package_dir, shape_keys=(), report=None, animation=False,
                            frame_start=None, frame_end=None, cameras=()):
                pass

        class Old:  # before its plan item 19.3
            PLUGIN_VERSION = "0.3.0"

            @staticmethod
            def plan_export(context, obj, content_dir, package_dir, shape_keys=(), report=None):
                pass

        class Half(Old):  # plan_cameras without plan_export's cameras
            plan_cameras = New.plan_cameras
        self.assertIsNone(support(New))
        for exporter in (Old, Half):
            with self.assertRaises(ToolError) as caught:
                support(exporter)
            self.assertEqual(caught.exception.code, "failed")
            self.assertIn("cameras need DazBlenderBridge 0.4.0 or later; its Blender extension here (version 0.3.0) "
                          "sends no cameras", str(caught.exception))
        # the options a package of cameras only passes on are plan_cameras' own
        takes = inspect.signature(New.plan_cameras).parameters
        self.assertLessEqual(set(bridge["CAMERA_OPTIONS"]), set(takes))
        # export_to_daz: the exporter is asked before anything is planned, the cameras go to plan_export with a
        # figure, their warnings join the rest, and the result lists them
        export = next(n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == "export_to_daz")
        code = ast.unparse(export)
        self.assertLess(code.index("camera_support(exporter)"), code.index("edit.need_object_mode()"))
        self.assertLess(code.index("camera_support(exporter)"), code.index("exporter.plan_cameras("))
        self.assertIn("options['cameras'] = cams", code)
        self.assertIn("warnings += report.get('camera_warnings', [])", code)
        self.assertIn("out['cameras'] = ", code)

    def test_camera_and_light_rows(self):
        """Rule B13: a camera or light DazBlenderBridge 0.4.0 made (its report's "cameras" and "lights", by package
        id; a light's "objects" are two for a two-sided one) carries its package id in its row of import_daz_package's
        result, as objects do."""
        text = source("bridge.py")
        lines = text.splitlines()
        first = next(i for i, s in enumerate(lines) if s.strip().startswith("package_ids = "))
        code = textwrap.dedent("\n".join(lines[first:first + 3]))
        report = {"objects": {"fig": {"object": "Genesis 9 Mesh"}}, "cameras": {"Cam_1": {"object": "Cam 1"}},
                  "lights": {"Panel": {"objects": ["Panel", "Panel (back)"], "parent": None, "parent_bone": None}}}
        namespace = {"report": report}
        exec(code, namespace)  # our own source
        self.assertEqual(namespace["package_ids"], {"Genesis 9 Mesh": "fig", "Cam 1": "Cam_1", "Panel": "Panel",
                                                    "Panel (back)": "Panel"})
        namespace = {"report": {"objects": {"fig": {"object": "Genesis 9 Mesh"}}}}  # DazBlenderBridge before 0.4.0
        exec(code, namespace)
        self.assertEqual(namespace["package_ids"], {"Genesis 9 Mesh": "fig"})

    def test_export_checks_before_writing(self):
        # rule B14: DazBlenderBridge's plan_* build the files without writing them; the existing ones are checked
        # (os.path.lexists) before write_export, and export_to_daz / export_clothing, which write at once, are not used
        text = source("bridge.py")
        self.assertEqual(export_calls(text), ["plan_cameras", "plan_clothing", "plan_export", "lexists", "write_export"])
        # negative controls: writing before the check, and the exporter's own writing entry point, show up
        early = text.replace("    # B14: files already in the content directory",
                             "    exporter.write_export(files, manifest, folder)\n"
                             "    # B14: files already in the content directory")
        self.assertEqual(export_calls(early), ["plan_cameras", "plan_clothing", "plan_export", "write_export", "lexists",
                                              "write_export"])
        direct = text.replace("exporter.write_export(files, manifest, folder)", "exporter.export_to_daz(context, obj)")
        self.assertIn("export_to_daz", export_calls(direct))
        # the lists the extension checks against are the ones the schema offers
        bridge = constants("bridge.py")
        props = next(t for t in tooldefs.tools("blender") if t["name"] == "export_to_daz")["inputSchema"]["properties"]
        self.assertEqual((bridge["MAP_SIZES"], bridge["PROJECTIONS"]), (tooldefs.BAKE_SIZES, tooldefs.PROJECTIONS))
        self.assertEqual(props["map_size"]["enum"], list(tooldefs.BAKE_SIZES))
        self.assertEqual(props["projection"]["enum"], list(tooldefs.PROJECTIONS))
        self.assertEqual((props["smoothing"]["properties"]["type"]["enum"], props["face_groups"]["enum"]),
                         (list(bridge["SMOOTHING_TYPES"]), list(bridge["FACE_GROUPS"])))
        self.assertLessEqual(set(bridge["NEWER_CLOTHING"]), set(bridge["CLOTHING_OPTIONS"]))
        self.assertLessEqual(set(bridge["FIGURE_OPTIONS"]) | set(bridge["CLOTHING_OPTIONS"]), set(props))
        check = tooldefs.check_arguments
        schema = {"type": "object", "properties": props, "required": ["content_dir"], "additionalProperties": False}
        self.assertEqual(check(schema, {"content_dir": "C:/Lib", "shape_keys": ["Belly"], "pose": True,
                                        "map_size": 1024, "replace": True}), [])
        for bad in ({"shape_keys": ["Belly"]}, {"content_dir": "C:/Lib", "map_size": 300},
                    {"content_dir": "C:/Lib", "projection": "cape"}, {"content_dir": "C:/Lib", "shape_keys": []},
                    {"content_dir": "C:/Lib", "pose": True, "animation": True, "frame_start": -1},
                    {"content_dir": "C:/Lib", "pose": True, "animation": True, "frame_end": 2.5}):
            self.assertNotEqual(check(schema, bad), [], bad)
        # B14's clothing options (DazBlenderBridge 0.4.0)
        wear = {"content_dir": "C:/Lib", "figure": "Genesis 9"}
        for good in ({"smoothing": False}, {"smoothing": True}, {"smoothing": {}},
                     {"smoothing": {"type": "generic", "iterations": 100, "collide": False, "collision_iterations": 0}},
                     {"face_groups": "blender", "content_type": "Follower/Wardrobe/Outerwear/Top"}):
            self.assertEqual(check(schema, dict(wear, **good)), [], good)
        for bad in ({"smoothing": "off"}, {"smoothing": 0}, {"smoothing": {"iterations": 0}},
                    {"smoothing": {"collision_iterations": 101}}, {"smoothing": {"type": "catmull_clark"}},
                    {"smoothing": {"weight": 0.5}}, {"face_groups": "daz"}, {"content_type": "Prop"},
                    {"content_type": "Follower/Wardrobe/" + "x" * 90}):
            self.assertNotEqual(check(schema, dict(wear, **bad)), [], bad)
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

    def test_custom_property_values(self):
        """Rule B3 (plan item 24): a custom property's value is text from the file: strings cut at 200 characters,
        lists and objects at max_items, at every level, a last entry saying how many more. DazBlenderBridge keeps its
        morphs in one (hundreds of entries, 33 KB of Genesis 9's details before, measured 2026-12-08)."""
        body = [n for n in ast.parse(source("tools.py")).body
                if isinstance(n, ast.FunctionDef) and n.name in ("from_file", "custom_value")]
        namespace: dict = {"clip": lambda s, n=200: s if len(s) <= n else s[:n] + "...[cut]", "json": json,
                           "MAX_VALUE": 1000}
        exec(compile(ast.Module(body=body, type_ignores=[]), "tools.py", "exec"), namespace)  # our own source
        from_file, custom_value = namespace["from_file"], namespace["custom_value"]
        morphs = [{"name": f"m{i}", "label": "x" * 300, "min": 0.0} for i in range(120)]
        got = from_file({"dbb_morphs": morphs, "count": 7, "on": False}, 50)
        self.assertEqual(len(got["dbb_morphs"]), 51)
        self.assertEqual(got["dbb_morphs"][-1], "... 70 more")
        self.assertEqual(got["dbb_morphs"][0], {"name": "m0", "label": "x" * 200 + "...[cut]", "min": 0.0})
        self.assertEqual((got["count"], got["on"]), (7, False))
        self.assertEqual(from_file({f"k{i}": i for i in range(5)}, 3), {"k0": 0, "k1": 1, "k2": 2, "...": "2 more"})
        self.assertEqual(from_file([[1, 2, 3, 4]], 2), [[1, 2, "... 2 more"]])
        self.assertEqual(from_file("short", 1), "short")
        # a list or object still over 1,000 characters once cut is said in a few words; short ones stay whole
        self.assertEqual(custom_value(morphs, 50), "list of 120 entries, not shown: run_blender_python reads it")
        self.assertEqual(custom_value({f"k{i}": "v" * 50 for i in range(30)}, 50),
                         "object of 30 entries, not shown: run_blender_python reads it")
        groups = [f"group{i}" for i in range(60)]
        self.assertEqual(custom_value(groups, 50), groups[:50] + ["... 10 more"])
        self.assertEqual(custom_value("x" * 300, 50), "x" * 200 + "...[cut]")

    def test_update_report(self):
        """Rule B13 (plan item 25): a package of pose or slider updates (DazBlenderBridge 0.3.0) adds `update` and, per
        figure it updated, the importer's `updated` to import_daz_package's result, bounded; a whole package adds
        neither. `updates` tells an update package by its first object file."""
        text = source("bridge.py")
        names = {"updates", "bounded", "updated"}
        body = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name in names]
        self.assertEqual({n.name for n in body}, names)
        namespace: dict = {"os": os, "json": json, "MAX_ROWS": 50,
                           "tools": types.SimpleNamespace(clip=lambda s, n=200: s if len(s) <= n else s[:n] + "...")}
        exec(compile(ast.Module(body=body, type_ignores=[]), "bridge.py", "exec"), namespace)  # our own source
        updated, updates = namespace["updated"], namespace["updates"]

        pose = {"update": "pose", "objects": {
            "genesis9": {"object": "Genesis 9 Mesh", "updated": {"figure": "Genesis 9 Mesh", "armature": "Genesis 9",
                                                                 "set_aside": ["Genesis 9 Action"], "sliders": 3,
                                                                 "bones": 120, "rigify": {"frames": 30}}},
            "shirt": {"object": "Shirt"}}}
        self.assertEqual(updated(pose), {"update": "pose", "updated": [
            {"package_id": "genesis9", "figure": "Genesis 9 Mesh", "armature": "Genesis 9",
             "set_aside": ["Genesis 9 Action"], "sliders": 3, "bones": 120, "rigify": {"frames": 30}}]})
        many = {"update": "sliders", "objects": {"g9": {"updated": {
            "sliders": [f"s{i}" for i in range(80)], "note": "x" * 300, "deep": {"a": {"b": {"c": 1}}}}}}}
        row = updated(many)["updated"][0]
        self.assertEqual((len(row["sliders"]), row["note"], row["deep"]), (50, "x" * 200 + "...", {"a": {"b": "..."}}))
        self.assertEqual(updated({"objects": {"g9": {"object": "Genesis 9 Mesh"}}}), {})

        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "objects"))
            manifest = {"objects": [{"id": "g9", "file": "objects/g9.json"}]}
            self.assertFalse(updates(tmp, manifest))  # no object file: not known to be one
            for record, expected in (({"id": "g9", "update": "pose"}, True), ({"id": "g9", "update": None}, False),
                                     ({"id": "g9"}, False)):
                with open(os.path.join(tmp, "objects", "g9.json"), "w", encoding="utf-8") as f:
                    json.dump(record, f)
                self.assertIs(updates(tmp, manifest), expected, record)
            self.assertFalse(updates(tmp, {"objects": []}))
            self.assertFalse(updates(tmp, {}))

    def test_apply_motion(self):
        """Rule B22 (plan item 51) on stand-ins for DazBlenderBridge's motion module and for Blender: the file, the
        frames, `bones`, the module and the figure are checked before anything changes; `bones` lies over the matches,
        and a refused one takes back what the file brought; preview keys nothing and takes the file back; a failure at
        any step puts back the keys, the poses and the data-blocks, adds no undo step and is `failed`; a success removes
        what the file brought, puts the selection back, pushes one undo step and reports the matches and the keys."""
        bridge_text, tools_text, anim_text = source("bridge.py"), source("tools.py"), source("anim.py")

        def functions(text, names):
            return [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name in names]

        def invalid(message):  # tools.invalid
            return ToolError("invalid_arguments", message)

        class Named:
            def __init__(self, name):
                self.name = name

        def armature(name, bones, kind="ARMATURE"):
            return types.SimpleNamespace(name=name, type=kind, animation_data=None, pose=types.SimpleNamespace(bones=[]),
                                         data=types.SimpleNamespace(bones=[Named(b) for b in bones]))

        figure = armature("Genesis 9", ["hip", "spine1", "spine2", "l_upperarm", "neck1"])
        mesh, cube = armature("Genesis 9 Mesh", [], "MESH"), armature("Cube", [], "MESH")
        rig = armature("Genesis 9 Rig", ["torso"])
        motion_arm = armature("walk", ["mixamorig:Hips", "mixamorig:Spine", "mixamorig:Spine1", "mixamorig:LeftArm",
                                       "mixamorig:Neck"])
        scene = types.SimpleNamespace(objects=[figure, mesh, cube, rig])
        log, state = [], {"loaded": False}

        class Motion:  # DazBlenderBridge's motion module, as its AGENTS.md lists it (its plan item 33)
            class MotionError(Exception):
                pass

            def __init__(self, fail=None):
                self.fail = fail

            def figure_of(self, obj):
                return figure if obj in (figure, mesh, rig) else None

            def load_motion(self, context, path):
                log.append("load")
                state["loaded"] = True
                if self.fail == "load":
                    raise self.MotionError(f"{os.path.basename(path)} has no skeleton")
                return motion_arm, ["the file's warning"]

            def match_bones(self, motion, fig):
                return {"source": "mixamo", "target": "genesis9", "map": {}, "unknown": ["mixamorig:HeadTop_End"],
                        "missing": [], "driven": ["l_metatarsals"]}

            def mapping_of(self, motion, fig):
                return {"mixamorig:Hips": "hip", "mixamorig:Spine": "spine1", "mixamorig:LeftArm": "l_upperarm"}

            def apply_motion(self, context, motion, fig, mapping=None, in_place=False, frame_start=None,
                             frame_end=None):
                log.append(("apply", mapping, in_place, frame_start, frame_end))
                if self.fail == "apply":
                    raise RuntimeError("planted failure")
                return {"warnings": ["a settling warning"], "frames": 30, "first": 1, "last": 30, "bones": 3,
                        "twist_bones": [], "keys": 270, "in_place": in_place, "seconds": 0.1}

        class Snap:  # bridge.Snapshot
            def __init__(self, context):
                log.append("snapshot")
                self.settings = []

            def new_ids(self):
                return ["the motion's armature", "its action"] if state["loaded"] else []

            def restore(self):
                log.append("restore")
                state["loaded"] = False
                return []

            def reselect(self):
                log.append("reselect")

        class Keys:  # bridge.Keys
            def __init__(self, rigs):
                log.append(("keys", [r.name for r in rigs]))

            def restore(self):
                log.append("keys back")
                return []

            def replaced(self, first, last):
                return 4

        anim = dict(constants("anim.py", anim_text))
        exec(compile(ast.Module(body=functions(anim_text, ("is_frame",)), type_ignores=[]), "anim.py", "exec"),
             anim)  # our own source
        shared = {"os": os, "invalid": invalid, "clip": lambda v, n=200: str(v)[:n]}
        exec(compile(ast.Module(body=functions(tools_text, ("absolute",)), type_ignores=[]), "tools.py", "exec"),
             shared)  # our own source

        def find_object(sc, name):
            found = [o for o in sc.objects if o.name == name]
            if not found:
                raise invalid(f"no object named {name!r}")
            return found[0]

        def run(arguments, motion, text=bridge_text):
            """bridge.apply_motion of `text` with `motion` as DazBlenderBridge's module (an exception class: the import
            raises it)."""
            log.clear()
            state["loaded"] = False

            def import_module(name):
                if isinstance(motion, type) and issubclass(motion, Exception):
                    raise motion("No module named 'numpy'", name="numpy")
                if motion is None:
                    raise ModuleNotFoundError(f"No module named {name!r}", name=name)
                return motion
            namespace = dict(constants("bridge.py", text), os=os, time=time, ToolError=ToolError, invalid=invalid)
            namespace.update(
                tools=types.SimpleNamespace(absolute=shared["absolute"], clip=shared["clip"], find_object=find_object,
                                            reply=lambda out: out, push_undo=lambda m: log.append(("undo", m))),
                anim=types.SimpleNamespace(is_frame=anim["is_frame"], MAX_FRAME=anim["MAX_FRAME"]),
                edit=types.SimpleNamespace(need_object_mode=lambda: None, editable=lambda block, what: None),
                importlib=types.SimpleNamespace(import_module=import_module),
                bridge_module=lambda: types.SimpleNamespace(__name__=BRIDGE_KEY,
                                                            exporter=types.SimpleNamespace(PLUGIN_VERSION="0.4.0")),
                Snapshot=Snap, Keys=Keys, pose_of=lambda r: [], put_back=lambda saved: log.append("pose back"),
                bpy=types.SimpleNamespace(context=types.SimpleNamespace(scene=scene),
                                          data=types.SimpleNamespace(batch_remove=lambda ids: log.append(("remove", ids))),
                                          app=types.SimpleNamespace(background=False),
                                          types=types.SimpleNamespace(ID=Named)))
            names = ("motion_module", "motion_file", "motion_frames", "bone_pairs", "motion_figure", "with_bones",
                     "matches", "apply_motion", "bounded")
            exec(compile(ast.Module(body=functions(text, names), type_ignores=[]), "bridge.py", "exec"),
                 namespace)  # our own source
            return namespace["apply_motion"](types.SimpleNamespace(arguments=arguments))

        def refused(arguments, code, words, motion="a working one", text=bridge_text):
            with self.assertRaises(ToolError) as caught:
                run(arguments, Motion() if motion == "a working one" else motion, text)
            self.assertEqual(caught.exception.code, code, arguments)
            self.assertIn(words, str(caught.exception), arguments)
            return str(caught.exception)

        def applied():
            return [e for e in log if isinstance(e, tuple) and e[0] == "apply"]

        with tempfile.TemporaryDirectory() as tmp:
            bvh = os.path.join(tmp, "walk.bvh")
            with open(bvh, "w", encoding="utf-8") as f:
                f.write("HIERARCHY\n")
            good = {"file": bvh, "figure": "Genesis 9"}
            # refused before anything changes: no snapshot taken, nothing read
            for given, words in (({"file": "walk.bvh"}, "absolute path"), ({"file": bvh[:-4] + ".txt"}, "not a .bvh"),
                                 ({"file": os.path.join(tmp, "run.fbx")}, "does not exist"),
                                 ({"frame_start": 10, "frame_end": 5}, "after frame_end"),
                                 ({"frame_start": -1}, "whole frame"), ({"frame_end": 1.5}, "whole frame"),
                                 ({"bones": [["a", "x"], ["a", ""]]}, "given twice"),
                                 ({"bones": [["a"]]}, "[motion bone, figure bone] pairs"),
                                 ({"bones": [["", "hip"]]}, "[motion bone, figure bone] pairs"),
                                 ({"figure": "Cube"}, "is not a figure"), ({"figure": "Nope"}, "no object named")):
                refused(dict(good, **given), "invalid_arguments", words)
                self.assertNotIn("snapshot", log, given)
            # a DazBlenderBridge without the motion module, with one that lacks a name, or one that cannot load
            refused(good, "failed", "lacks load_motion, match_bones, mapping_of, apply_motion", None)
            lacking = types.SimpleNamespace(**{n: object() for n in ("load_motion", "match_bones", "mapping_of",
                                                                     "figure_of", "MotionError")})
            refused(good, "failed", "lacks apply_motion.", lacking)
            refused(good, "failed", "could not be loaded: ModuleNotFoundError", ModuleNotFoundError)
            self.assertEqual(log, [])
            # preview, given a mesh of the figure: its Rigify rig's keys are kept too, nothing is keyed and the file
            # goes again
            out = run(dict(good, figure="Genesis 9 Mesh", preview=True), Motion())
            self.assertEqual(log, ["snapshot", ("keys", ["Genesis 9", "Genesis 9 Rig"]), "load", "restore"])
            self.assertEqual((out["preview"], out["matched_total"], out["unknown"], out["driven"], out["source"],
                              out["warnings"]), (True, 3, ["mixamorig:HeadTop_End"], ["l_metatarsals"], "mixamo",
                                                 ["the file's warning"]))
            # bones over the matches: a figure bone given leaves the motion bone that had it, "" drops a match
            run(dict(good, bones=[["mixamorig:Spine1", "spine1"], ["mixamorig:LeftArm", ""]], in_place=True,
                     frame_start=3), Motion())
            self.assertEqual(applied(), [("apply", {"mixamorig:Hips": "hip", "mixamorig:Spine1": "spine1"}, True, 3,
                                          None)])
            for bones, words in (([["mixamorig:Head", "neck1"]], "no bone 'mixamorig:Head'"),
                                 ([["mixamorig:Neck", "head"]], "has no bone 'head'"),
                                 ([["mixamorig:Neck", "neck1"], ["mixamorig:Spine1", "neck1"]], "more than one")):
                refused(dict(good, bones=bones), "invalid_arguments", words)
                self.assertEqual(log[-1], "restore", bones)  # what the file brought is taken back
                self.assertEqual((applied(), [e for e in log if isinstance(e, tuple) and e[0] == "undo"]), ([], []))
            # a failure while reading or keying puts everything back and adds no undo step
            for fail, words in (("load", "MotionError: walk.bvh has no skeleton"), ("apply", "planted failure")):
                message = refused(good, "failed", words, Motion(fail))
                self.assertTrue(message.endswith("; nothing was changed"), message)
                self.assertEqual([e for e in log if e in ("keys back", "pose back", "restore")],
                                 ["keys back", "pose back", "pose back", "restore"], fail)  # the figure and its rig
                self.assertFalse(any(isinstance(e, tuple) and e[0] == "undo" for e in log), fail)
            # negative control: without putting the keys back, the planted failure leaves them as it made them
            unkept = bridge_text.replace("problems = keys.restore()", "problems = []")
            self.assertNotEqual(unkept, bridge_text)
            refused(good, "failed", "planted failure", Motion("apply"), unkept)
            self.assertNotIn("keys back", log)
            # success: what the file brought goes, the selection comes back, one undo step
            out = run(good, Motion())
            self.assertEqual(log[-3:], [("remove", ["the motion's armature", "its action"]), "reselect",
                                        ("undo", "DazBlenderMCP apply_motion")])
            self.assertNotIn("restore", log)
            self.assertEqual((out["frames"], out["first"], out["last"], out["keys"], out["replaced_keys"],
                              out["warnings"], out["undo"], out["bridge_version"]),
                             (30, 1, 30, 270, 4, ["the file's warning", "a settling warning"],
                              "DazBlenderMCP apply_motion", "0.4.0"))
            # negative control: a preview that keys shows up
            keying = bridge_text.replace('if not a.get("preview"):', "if True:")
            self.assertNotEqual(keying, bridge_text)
            run(dict(good, preview=True), Motion(), keying)
            self.assertNotEqual(applied(), [])

    def test_bridge_lists_match(self):
        # the map sizes and projections are DazBlenderBridge's (bake.SIZES, and PROJECTIONS of its Rust schema, which
        # its dbb_format is built from since its plan item 29.2): read from the sibling repository when it is there
        bake = os.path.join(BRIDGE_REPO, "blender", "dbb_bridge", "bake.py")
        schema = os.path.join(BRIDGE_REPO, "crates", "dbb-format", "src", "schema.rs")
        if not (os.path.isfile(bake) and os.path.isfile(schema)):
            self.skipTest("DazBlenderBridge is not at ..\\bridge")
        with open(bake, encoding="utf-8") as f:
            sizes = constants("bake.py", f.read())["SIZES"]
        with open(schema, encoding="utf-8") as f:
            ferry = rust_str_arrays(f.read())
        self.assertEqual((tuple(sizes), ferry["PROJECTIONS"]), (tooldefs.BAKE_SIZES, tooldefs.PROJECTIONS))
        # B14: its clothing smoothing types and face groups (exchange format 0.12)
        bridge = constants("bridge.py")
        self.assertEqual((ferry["SMOOTHING_TYPES"], ferry["FACE_GROUPS"]),
                         (bridge["SMOOTHING_TYPES"], bridge["FACE_GROUPS"]))

    def test_schemas(self):
        # rules B8 and B10: what the server refuses before the request reaches Blender (S10)
        schemas = {t["name"]: t["inputSchema"] for t in tooldefs.tools("blender")}
        check = tooldefs.check_arguments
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
        self.assertNotEqual(check(schemas["render_image"], {"max_seconds": tooldefs.MAX_RENDER_SECONDS + 1}), [])
        # rules B20 and B21: unknown ops and keys stop at the server; what one op takes is the extension's check
        modifiers, shader = schemas["set_modifiers"], schemas["edit_shader"]
        self.assertEqual(check(modifiers, {"object": "Cube", "confirm": "ab12", "changes": [
            {"op": "add", "type": "SUBSURF", "modifier": "Sub", "settings": {"levels": 2}, "index": 0},
            {"op": "apply", "modifier": "Sub"}]}), [])
        self.assertEqual(check(shader, {"material": "Skin"}), [])
        self.assertEqual(check(shader, {"material": "Skin", "allow_shared": True, "ops": [
            {"op": "add", "node": "M", "type": "ShaderNodeMath"}, {"op": "set_input", "node": "M", "socket": "Value",
                                                                     "value": 0.5},
            {"op": "set_property", "node": "Image Texture", "property": "image", "value": "C:/t.png"},
            {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]}]}), [])
        for schema, bad in ((modifiers, {"object": "Cube"}),
                            (modifiers, {"object": "Cube", "changes": [{"op": "rename", "modifier": "Sub"}]}),
                            (modifiers, {"object": "Cube", "changes": [{"op": "remove", "name": "Sub"}]}),
                            (modifiers, {"object": "Cube", "changes": [{"op": "apply"}] * 33}),
                            (shader, {"material": "Skin", "ops": [{"op": "copy", "node": "M"}]}),
                            (shader, {"material": "Skin", "ops": [{"op": "add", "node": "M", "location": [0, 0]}]}),
                            (shader, {"material": "Skin", "ops": [{"op": "remove", "node": "M"}] * 65}),
                            (shader, {"ops": []})):
            self.assertNotEqual(check(schema, bad), [], bad)

    def test_assembly(self):
        # rule B1: the extension carries copies of the bpy-free modules it imports, imported relatively
        out = tempfile.mkdtemp(prefix="dbmcp-ext-")
        self.addCleanup(shutil.rmtree, out, True)
        dest = _support.assemble_extension(out)  # cargo xtask build-blender-ext (plan item 36)
        self.assertEqual(sorted(os.listdir(os.path.join(dest, "dbmcp"))), sorted(MODULES + ("mailbox.build", "mailbox.pyd")))
        with open(os.path.join(dest, "blender_manifest.toml"), "rb") as f:
            manifest = tomllib.load(f)
        self.assertEqual((manifest["id"], manifest["version"]), (EXT_ID, __version__))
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


# ---------------------------------------------------------------- stand-ins for Blender (rules B20 and B21)

UIDS = itertools.count(1)


class Prop:
    """A bpy.types.Property."""

    def __init__(self, identifier, kind, readonly=False, low=-1e9, high=1e9, flag=False, array=False, points_at=None):
        self.identifier, self.type, self.is_readonly, self.is_deprecated = identifier, kind, readonly, False
        self.hard_min, self.hard_max, self.is_enum_flag, self.is_array = low, high, flag, array
        self.subtype, self.length_max = "NONE", 64 if kind == "STRING" else 0
        self.fixed_type = types.SimpleNamespace(identifier=points_at) if points_at else None


class Props(list):
    def get(self, name):
        return next((p for p in self if p.identifier == name), None)


class FakeStruct:
    """bpy.types.bpy_struct: its RNA properties are PROPS."""
    PROPS = Props()

    @property
    def bl_rna(self):
        return types.SimpleNamespace(properties=self.PROPS)

    def is_property_readonly(self, name):
        return False

    def as_pointer(self):
        return id(self)


class FakeID(FakeStruct):
    """bpy.types.ID"""


class FakeImage(FakeID):
    def __init__(self, path):
        self.name, self.filepath, self.users = os.path.basename(path), path, 0


class Blocks(list):
    """bpy.data.objects and the like: `in` takes a name too; what is removed is kept in `removed`."""

    def __init__(self, items=()):
        super().__init__(items)
        self.removed = []

    def __contains__(self, item):
        return any(b is item or getattr(b, "name", None) == item for b in self)

    def remove(self, block, **_):
        self.removed.append(block)
        del self[next(i for i, b in enumerate(self) if b is block)]

    def load(self, path, check_existing=False):  # bpy.data.images
        found = next((i for i in self if i.filepath == path), None) if check_existing else None
        if found is None:
            found = FakeImage(path)
            self.append(found)
        return found


MODIFIER_NAMES = {"SUBSURF": "Subdivision Surface", "MIRROR": "Mirror", "DISPLACE": "Displace", "OCEAN": "Ocean",
                  "DATA_TRANSFER": "Data Transfer", "PARTICLE_SYSTEM": "Particle System"}
COMMON = [Prop("name", "STRING"), Prop("type", "ENUM", readonly=True), Prop("show_viewport", "BOOLEAN"),
          Prop("show_render", "BOOLEAN"), Prop("show_expanded", "BOOLEAN"),
          Prop("execution_time", "FLOAT", readonly=True)]
MODIFIER_PROPS = {  # the settings of the types a stand-in object takes; OCEAN is refused by modifiers.new
    "SUBSURF": ([Prop("levels", "INT", low=0, high=11)], {"levels": 1}),
    "MIRROR": ([Prop("use_axis", "BOOLEAN", array=True), Prop("mirror_object", "POINTER", points_at="Object")],
               {"use_axis": [True, False, False], "mirror_object": None}),
    "DISPLACE": ([Prop("strength", "FLOAT"), Prop("texture", "POINTER", points_at="Texture")],
                 {"strength": 1.0, "texture": None}),
    "DATA_TRANSFER": ([Prop("data_types_verts", "ENUM", flag=True)], {"data_types_verts": set()}),
}


def blender_unique(name, taken):
    """How Blender names a modifier whose name is taken (BLI_uniquename): the stem with the first free number after
    the one the name ends in."""
    if name not in taken:
        return name
    stem, number = re.fullmatch(r"(.*?)(?:\.(\d+))?", name).groups()
    n = int(number or 0) + 1
    while f"{stem}.{n:03d}" in taken:
        n += 1
    return f"{stem}.{n:03d}"


class FakeModifier(FakeStruct):
    def __init__(self, name, kind):
        self.name, self.type, self.show_viewport, self.show_render = name, kind, True, True
        self.show_expanded, self.execution_time = True, 0.25
        props, values = MODIFIER_PROPS[kind]
        self.PROPS = Props(COMMON + props)
        for key, value in values.items():
            setattr(self, key, copy.copy(value))


class FakeModifiers(list):
    def __init__(self, items):
        super().__init__(items)
        self.active = items[0] if items else None

    def get(self, name):
        return next((m for m in self if m.name == name), None)

    def new(self, name, type):
        if type not in MODIFIER_PROPS:
            raise RuntimeError(f"Error: modifier type {type} cannot be added to this object")
        md = FakeModifier(blender_unique(name, {m.name for m in self}), type)
        self.append(md)
        self.active = md
        return md

    def remove(self, md):
        del self[next(i for i, m in enumerate(self) if m is md)]

    def move(self, start, target):
        self.insert(target, self.pop(start))


class FakeMesh(FakeID):
    def __init__(self, world, name, shape_keys=0):
        self.world, self.name, self.session_uid = world, name, next(UIDS)
        self.vertices, self.edges, self.polygons = [0] * 8, [0] * 12, [0] * 6
        self.shape_keys = types.SimpleNamespace(key_blocks=[0] * shape_keys) if shape_keys else None
        self.library = self.override_library = None
        self.users, self.use_fake_user = 1, False

    def copy(self):
        twin = FakeMesh(self.world, self.name + ".001")
        twin.vertices, twin.edges, twin.polygons = list(self.vertices), list(self.edges), list(self.polygons)
        twin.users = 0
        self.world.data.meshes.append(twin)
        return twin

    def user_remap(self, other):
        for obj in self.world.data.objects:
            if obj.data is self:
                obj.data = other


class FakeObject(FakeID):
    def __init__(self, name, kind, data, modifiers=()):
        self.name, self.type, self.data, self.library, self.session_uid = name, kind, data, None, next(UIDS)
        self.modifiers = FakeModifiers([FakeModifier(n, k) for n, k in modifiers])
        self.material_slots = []


SOCKETS = {"VALUE": ("FLOAT", False), "RGBA": ("FLOAT", True), "VECTOR": ("FLOAT", True), "SHADER": (None, False)}


class FakeSocket(FakeStruct):
    def __init__(self, node, name, kind, value, identifier=None):
        self.node, self.name, self.type, self.identifier = node, name, kind, identifier or name
        self.default_value, self.enabled = copy.copy(value), True
        prop, array = SOCKETS[kind]
        self.PROPS = Props([Prop("default_value", prop, array=array)] if prop else [])

    @property
    def links(self):
        return [k for k in self.node.tree.links if k.to_socket is self or k.from_socket is self]

    @property
    def is_linked(self):
        return bool(self.links)


class Sockets(list):
    def get(self, name):
        return next((s for s in self if s.name == name), None)


NODE_KINDS = {  # bl_idname: (default name, inputs, outputs, own properties and their values)
    "ShaderNodeBsdfPrincipled": ("Principled BSDF", [("Base Color", "RGBA", [0.8, 0.8, 0.8, 1.0]),
                                                     ("Roughness", "VALUE", 0.5), ("Metallic", "VALUE", 0.0)],
                                 [("BSDF", "SHADER", None)], {}),
    "ShaderNodeOutputMaterial": ("Material Output", [("Surface", "SHADER", None), ("Volume", "SHADER", None)], [],
                                 {}),
    "ShaderNodeMath": ("Math", [("Value", "VALUE", 0.5), ("Value", "VALUE", 0.5, "Value_001"),
                                ("Value", "VALUE", 0.5, "Value_002")], [("Value", "VALUE", 0.0)],
                       {"operation": (Prop("operation", "ENUM"), "ADD")}),
    "ShaderNodeTexImage": ("Image Texture", [("Vector", "VECTOR", [0.0, 0.0, 0.0])],
                           [("Color", "RGBA", [0.0, 0.0, 0.0, 1.0]), ("Alpha", "VALUE", 1.0)],
                           {"image": (Prop("image", "POINTER", points_at="Image"), None)}),
    "ShaderNodeScript": ("Script", [], [("Color", "RGBA", [0.0, 0.0, 0.0, 1.0])],
                         {"bytecode": (Prop("bytecode", "STRING"), "")}),
}
NODE_COMMON = [Prop("name", "STRING"), Prop("label", "STRING"), Prop("location", "FLOAT", array=True)]


class FakeNode(FakeStruct):
    def __init__(self, tree, idname, name):
        _, inputs, outputs, own = NODE_KINDS[idname]
        self.tree, self.bl_idname, self.name, self.label = tree, idname, name, ""
        self.location, self.is_active_output = [0.0, 0.0], True
        self.inputs = Sockets(FakeSocket(self, *spec) for spec in inputs)
        self.outputs = Sockets(FakeSocket(self, *spec) for spec in outputs)
        self.PROPS = Props(NODE_COMMON + [prop for prop, _ in own.values()])
        for key, (_, value) in own.items():
            setattr(self, key, value)


class FakeLink:
    def __init__(self, out, into):
        self.from_socket, self.to_socket, self.from_node, self.to_node = out, into, out.node, into.node
        self.is_muted, self.is_valid = False, True


class FakeNodes(list):
    def __init__(self, tree):
        super().__init__()
        self.tree = tree

    def new(self, idname):
        if idname not in NODE_KINDS:
            raise RuntimeError(f"Node type {idname} undefined")
        base = name = NODE_KINDS[idname][0]
        n = 1
        while any(x.name == name for x in self):
            name, n = f"{base}.{n:03d}", n + 1
        node = FakeNode(self.tree, idname, name)
        self.append(node)
        self.tree.log.append(("new", idname))
        return node

    def remove(self, node):
        for link in [k for k in self.tree.links if k.from_node is node or k.to_node is node]:
            self.tree.links.remove(link)
        del self[next(i for i, n in enumerate(self) if n is node)]
        self.tree.log.append(("remove", node.name))


class FakeLinks(list):
    def __init__(self, tree):
        super().__init__()
        self.tree = tree

    def new(self, out, into):
        link = FakeLink(out, into)
        self.append(link)
        self.tree.log.append(("link", out.node.name, into.node.name))
        return link

    def remove(self, link):
        del self[next(i for i, k in enumerate(self) if k is link)]
        self.tree.log.append(("unlink", link.from_node.name, link.to_node.name))


class FakeTree:
    """A node tree; `log` lists every change made to it."""

    def __init__(self):
        self.log, self.nodes, self.links = [], FakeNodes(self), FakeLinks(self)


class FakeMaterial(FakeID):
    def __init__(self, world, name, tree):
        self.world, self.name, self.node_tree = world, name, tree
        self.library = self.override_library = None

    def copy(self):  # Material.copy(): the node tree with its names; images are shared, not copied
        tree = copy.deepcopy(self.node_tree, {id(i): i for i in self.world.data.images})
        tree.log = []
        twin = FakeMaterial(self.world, self.name + ".001", tree)
        self.world.data.materials.append(twin)
        return twin


def run_module(name, namespace, texts):
    """An extension module run without Blender: its imports left out, the modules it uses given in `namespace`;
    `texts` may replace its source (negative controls)."""
    tree = ast.parse(texts.get(name) or source(name))
    body = [n for n in tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
    exec(compile(ast.Module(body=body, type_ignores=[]), name, "exec"), namespace)  # our own source
    return types.SimpleNamespace(**{k: v for k, v in namespace.items() if not k.startswith("__")})


class World:
    """Stand-ins for Blender (bpy, a scene, objects, materials) with the extension's tools, edit, files, modifiers
    and shader modules run on them, so that set_modifiers and edit_shader can be called without Blender."""

    def __init__(self, texts=None):
        self.current, self.failing = None, set()  # the object of temp_override; modifiers modifier_apply refuses
        self.data = types.SimpleNamespace(objects=Blocks(), materials=Blocks(), images=Blocks(), meshes=Blocks(),
                                          filepath="")
        self.scene = types.SimpleNamespace(name="Scene", objects=Blocks())
        self.layer = types.SimpleNamespace(name="ViewLayer", objects=Blocks(), update=lambda: None)
        enum = [types.SimpleNamespace(identifier=k, name=n) for k, n in MODIFIER_NAMES.items()]
        rna = types.SimpleNamespace
        self.bpy = types.SimpleNamespace(
            types=rna(ID=FakeID, bpy_struct=FakeStruct, Image=FakeImage,
                      Node=rna(bl_rna=rna(properties=Props(NODE_COMMON))),
                      Modifier=rna(bl_rna=rna(properties={"type": rna(enum_items=enum)}))),
            data=self.data, app=rna(background=True), path=rna(abspath=lambda p: p),
            context=rna(mode="OBJECT", scene=self.scene, view_layer=self.layer, temp_override=self.override,
                        window_manager=rna(windows=[])),
            ops=rna(object=rna(modifier_apply=self.modifier_apply, modifier_copy=self.modifier_copy)))
        base = {"bpy": self.bpy, "ToolError": ToolError, "os": os, "re": re, "json": json, "time": time, "math": math,
                "hashlib": hashlib, "contextlib": contextlib, "shutil": shutil, "tempfile": tempfile}
        texts = texts or {}
        self.tools = run_module("tools.py", dict(base, pyrun=pyrun, image=image, text=text), texts)
        self.edit = run_module("edit.py", dict(base, tools=self.tools), texts)
        self.files = run_module("files.py", dict(base, tools=self.tools, edit=self.edit), texts)
        self.modifiers = run_module("modifiers.py", dict(base, tools=self.tools, edit=self.edit, files=self.files),
                                    texts)
        self.shader = run_module("shader.py", dict(base, tools=self.tools, edit=self.edit, modifiers=self.modifiers),
                                 texts)

    def override(self, **kw):
        self.current = kw.get("object")
        return contextlib.nullcontext()

    def modifier_apply(self, modifier):
        obj = self.current
        md = obj.modifiers.get(modifier)
        if md is None or modifier in self.failing:
            raise RuntimeError("Error: Modifier returned error, skipping apply")
        mesh = obj.data
        mesh.vertices, mesh.polygons = mesh.vertices * 4, mesh.polygons * 4
        obj.modifiers.remove(md)
        return {"FINISHED"}

    def modifier_copy(self, modifier):
        obj = self.current
        md = obj.modifiers.get(modifier)
        twin = FakeModifier(blender_unique(md.name, {m.name for m in obj.modifiers}), md.type)
        twin.__dict__.update({k: copy.copy(v) for k, v in md.__dict__.items() if k != "name"})
        obj.modifiers.insert(next(i for i, m in enumerate(obj.modifiers) if m is md) + 1, twin)
        obj.modifiers.active = twin
        return {"FINISHED"}

    def add(self, obj):
        for blocks in (self.data.objects, self.scene.objects, self.layer.objects):
            blocks.append(obj)
        return obj

    def cube(self, shape_keys=0):
        """Cube (a mesh with Subdivision and Mirror), and an Empty."""
        mesh = FakeMesh(self, "Cube", shape_keys)
        self.data.meshes.append(mesh)
        self.add(FakeObject("Empty", "EMPTY", None))
        return self.add(FakeObject("Cube", "MESH", mesh, [("Subdivision", "SUBSURF"), ("Mirror", "MIRROR")]))

    def material(self, name="Skin", users=1):
        """A material whose Principled BSDF feeds its Material Output, in a slot of `users` objects."""
        tree = FakeTree()
        bsdf = tree.nodes.new("ShaderNodeBsdfPrincipled")
        output = tree.nodes.new("ShaderNodeOutputMaterial")
        tree.links.new(bsdf.outputs.get("BSDF"), output.inputs.get("Surface"))
        tree.log.clear()
        material = FakeMaterial(self, name, tree)
        self.data.materials.append(material)
        for i in range(users):
            self.add(FakeObject(f"Body{i}", "MESH", None)).material_slots = [types.SimpleNamespace(material=material)]
        return material


def reply(blocks):
    return json.loads(blocks[0]["text"])


def stack(obj):
    return [(m.name, m.type, m.show_viewport, m.show_render) for m in obj.modifiers]


MODIFIERS_APPLY_CHECK = '''    if mesh.shape_keys is not None:
        raise invalid(f"mesh {mesh.name!r} of {obj.name!r} has {len(mesh.shape_keys.key_blocks)} shape keys (figures "
                      "from Daz Studio always do): Blender cannot apply modifiers to a mesh with shape keys, so "
                      "nothing was changed")
'''
SHADER_TRIAL = "            Patch(trial.node_tree, images).run(ops)\n"


class ModifierToolTest(unittest.TestCase):
    """Rule B20: set_modifiers on stand-ins for Blender's objects. Blender itself (modifier_apply, modifier_copy,
    user_remap and undo) is checked live."""

    def call(self, world, changes, **extra):
        return reply(world.modifiers.set_modifiers(types.SimpleNamespace(
            arguments=dict({"object": "Cube", "changes": changes}, **extra))))

    def refused(self, world, changes, says, code="invalid_arguments", **extra):
        cube = next(o for o in world.data.objects if o.name == "Cube")
        before = stack(cube)
        with self.assertRaises(ToolError, msg=changes) as caught:
            self.call(world, changes, **extra)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        self.assertIn(says, caught.exception.message)
        self.assertEqual(stack(cube), before, changes)
        return caught.exception

    def test_changes_are_checked_first(self):
        # rule B20: an unknown op or key, a missing key, an unknown type or modifier, a name in use, an index past
        # the end and a setting Blender would refuse are refused before anything changes
        world = World()
        cube = world.cube()
        for changes, says in (
                ([{"op": "rename", "modifier": "Mirror"}], "op must be one of add, set, remove, move, apply"),
                ([{"op": "remove", "modifier": "Mirror", "index": 0}], "remove does not take index"),
                ([{"op": "move", "modifier": "Mirror"}], "move needs index"),
                ([{"op": "add", "type": "TORUS"}], "unknown modifier type 'TORUS'; types: DATA_TRANSFER, DISPLACE"),
                ([{"op": "add", "type": "PARTICLE_SYSTEM"}], "Particles tab"),
                ([{"op": "add", "type": "SUBSURF", "modifier": "Mirror"}], "already has a modifier named 'Mirror'"),
                ([{"op": "remove", "modifier": "Mirror"}, {"op": "add", "type": "MIRROR", "modifier": "Mirror"}],
                 "'Mirror' is removed earlier in this call"),
                ([{"op": "set", "modifier": "Bevel", "settings": {"width": 1}}], "has no modifier named 'Bevel'"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {}}], "(at least one)"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {"levels": 99}}], "must be from 0 to 11"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {"levels": 1.5}}], "takes a whole number"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {"lvls": 2}}], "has no property 'lvls'"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {"execution_time": 1.0}}], "is read-only"),
                ([{"op": "set", "modifier": "Subdivision", "settings": {"name": "Sub"}}], "the name is how"),
                ([{"op": "set", "modifier": "Mirror", "settings": {"use_axis": [True]}}], "takes a list of 3"),
                ([{"op": "set", "modifier": "Mirror", "settings": {"mirror_object": "Cube"}}], "'Cube' itself"),
                ([{"op": "set", "modifier": "Mirror", "settings": {"mirror_object": "Nobody"}}], "no object named"),
                ([{"op": "move", "modifier": "Mirror", "index": 2}], "index 2 is past the end (2 modifiers"),
                ([{"op": "apply", "modifier": "Mirror"}, {"op": "set", "modifier": "Mirror",
                                                          "settings": {"use_axis": [1, 0, 0]}}],
                 "(removed or applied earlier in this call)")):
            self.refused(world, changes, says)
        self.assertEqual(world.data.meshes, [cube.data])  # no copy left behind

    def test_changes_in_order(self):
        # rule B20: changes run in order, each seeing the stack the ones before it left; settings report before and
        # after, an object pointer takes a name; no apply, so no confirmation is needed and nothing is asked
        world = World()
        cube = world.cube()
        out = self.call(world, [
            {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}},
            {"op": "add", "type": "MIRROR", "modifier": "M2", "index": 0,
             "settings": {"mirror_object": "Empty", "use_axis": [False, True, False]}},
            {"op": "move", "modifier": "Subdivision", "index": 2},
            {"op": "remove", "modifier": "Mirror"},
            {"op": "add", "type": "DATA_TRANSFER", "settings": {"data_types_verts": ["VGROUP_WEIGHTS"]}}])
        self.assertNotIn("needs_confirmation", out)
        self.assertEqual([r["name"] for r in out["before"]], ["Subdivision", "Mirror"])
        self.assertEqual([r["name"] for r in out["after"]], ["M2", "Subdivision", "Data Transfer"])
        self.assertEqual([m.name for m in cube.modifiers], ["M2", "Subdivision", "Data Transfer"])
        self.assertEqual(out["changes"][0]["settings"], {"levels": {"before": 1, "after": 2}})
        self.assertEqual(out["changes"][1]["settings"], {"mirror_object": "Empty", "use_axis": [False, True, False]})
        self.assertEqual((out["changes"][2]["from"], out["changes"][2]["to"]), (1, 2))
        self.assertEqual(cube.modifiers.get("Data Transfer").data_types_verts, {"VGROUP_WEIGHTS"})

    def test_a_failure_puts_everything_back(self):
        # rule B20: a change Blender refuses part-way takes back the ones before it, in reverse: settings, a
        # removed modifier switched off, a move, an added modifier
        for last in ({"op": "add", "type": "DISPLACE", "settings": {"texture": "Tex"}},  # a pointer to a texture
                     {"op": "add", "type": "OCEAN"}):  # a type Blender has that this object cannot take
            world = World()
            cube = world.cube()
            before = stack(cube)
            error = self.refused(world, [{"op": "set", "modifier": "Subdivision", "settings": {"levels": 3}},
                                         {"op": "add", "type": "SUBSURF", "modifier": "Sub2", "index": 0},
                                         {"op": "move", "modifier": "Mirror", "index": 0},
                                         {"op": "remove", "modifier": "Subdivision"}, last],
                                 "only objects" if last["type"] == "DISPLACE" else "Blender cannot add")
            self.assertIn("changes[4]", error.message)
            self.assertEqual((stack(cube), cube.modifiers.get("Subdivision").levels), (before, 1))

    def test_apply_needs_confirmation(self):
        # rule B20 with S16: a call that applies answers a preview with a fingerprint and changes nothing; the same
        # call with that fingerprint applies; a scene that changed since is refused
        world = World()
        cube = world.cube()
        changes = [{"op": "apply", "modifier": "Subdivision"}]
        preview = self.call(world, changes)
        self.assertEqual((preview["needs_confirmation"], preview["tool"], preview["vertices"]), (True, "set_modifiers", 8))
        self.assertEqual(preview["will_apply"], [{"modifier": "Subdivision", "type": "SUBSURF", "first": True}])
        self.assertEqual((len(cube.modifiers), len(cube.data.vertices)), (2, 8))
        cube.modifiers.get("Subdivision").levels = 2  # the user changes it after the preview
        self.refused(world, changes, "changed since the preview", "failed", _confirmed=preview["fingerprint"])
        cube.modifiers.get("Subdivision").show_expanded = False  # the panel's own state is not part of it
        preview = self.call(world, changes)
        cube.modifiers.get("Subdivision").show_expanded = True
        out = self.call(world, changes, _confirmed=preview["fingerprint"])
        self.assertEqual(out["changes"], [{"op": "apply", "modifier": "Subdivision", "type": "SUBSURF",
                                           "vertices": [8, 32], "faces": [6, 24]}])
        self.assertEqual(([m.name for m in cube.modifiers], out["mesh"]["vertices"]), (["Mirror"], [8, 32]))
        # an apply that is not first says so; a call without apply after one with it needs no confirmation
        preview = self.call(world, [{"op": "add", "type": "SUBSURF", "index": 0}, {"op": "apply", "modifier": "Mirror"}])
        self.assertEqual(preview["will_apply"], [{"modifier": "Mirror", "type": "MIRROR", "first": False}])
        self.assertNotIn("needs_confirmation", self.call(world, [{"op": "remove", "modifier": "Mirror"}]))

    def test_names_next_to_a_kept_copy(self):
        # rule B20: an apply that other changes follow keeps a copy of the modifier, named as Blender names it
        # (Mirror.001), until the call ends: an add without a name gets the next free name, and an add that
        # names the copy's name is refused before anything changes
        world = World()
        cube = world.cube()
        changes = [{"op": "apply", "modifier": "Mirror"}, {"op": "add", "type": "MIRROR"},
                   {"op": "add", "type": "MIRROR"}]
        preview = self.call(world, changes)
        out = self.call(world, changes, _confirmed=preview["fingerprint"])
        self.assertEqual([c.get("modifier") for c in out["changes"]], ["Mirror", "Mirror", "Mirror.002"])
        self.assertEqual([m.name for m in cube.modifiers], ["Subdivision", "Mirror", "Mirror.002"])
        world = World()
        world.cube()
        self.refused(world, [{"op": "apply", "modifier": "Mirror"},
                             {"op": "add", "type": "MIRROR", "modifier": "Mirror.001"}],
                     "is taken until the call ends by the copy an earlier apply keeps")

    def test_apply_refusals(self):
        # rule B20: shape keys (every figure from Daz Studio has them), a mesh shared with another object or linked
        # from a library, and an object that is not a mesh are refused before any preview, saying why
        world = World()
        world.cube(shape_keys=3)
        self.refused(world, [{"op": "apply", "modifier": "Mirror"}], "has 3 shape keys (figures from Daz Studio")
        world = World()
        cube = world.cube()
        world.add(FakeObject("Twin", "MESH", cube.data))
        self.refused(world, [{"op": "apply", "modifier": "Mirror"}], "is shared with Twin")
        world = World()
        cube = world.cube()
        cube.data.library = types.SimpleNamespace(filepath="C:/lib.blend")
        self.refused(world, [{"op": "apply", "modifier": "Mirror"}], "is linked from C:/lib.blend")
        world = World()
        cube = world.cube()
        cube.type = "CURVE"
        self.refused(world, [{"op": "apply", "modifier": "Mirror"}], "is a curve: apply works on meshes here")
        # negative control: without the shape-key check the call goes on to its preview
        text = source("modifiers.py")
        self.assertIn(MODIFIERS_APPLY_CHECK, text)
        world = World({"modifiers.py": text.replace(MODIFIERS_APPLY_CHECK, "")})
        world.cube(shape_keys=3)
        self.assertTrue(self.call(world, [{"op": "apply", "modifier": "Mirror"}])["needs_confirmation"])

    def test_a_failure_after_an_apply_puts_the_mesh_back(self):
        # rule B20: an apply that other changes follow keeps a copy of the mesh and of the modifier; when a later
        # change fails, both come back under their names, and the applied mesh goes
        for changes in ([{"op": "apply", "modifier": "Subdivision"},
                         {"op": "add", "type": "DISPLACE", "settings": {"texture": "Tex"}}],
                        [{"op": "apply", "modifier": "Subdivision"}, {"op": "apply", "modifier": "Mirror"}]):
            world = World()
            cube = world.cube()
            mesh, before = cube.data, stack(cube)
            world.failing = {"Mirror"}
            preview = self.call(world, changes)
            self.refused(world, changes, "changes[1]", "invalid_arguments" if changes[1]["op"] == "add" else "failed",
                         _confirmed=preview["fingerprint"])
            self.assertEqual((stack(cube), cube.data.name, len(cube.data.vertices)), (before, "Cube", 8))
            self.assertIn(mesh, world.data.meshes.removed)  # the applied one
            self.assertEqual([m.name for m in world.data.meshes], ["Cube"])
        # both applied: the copies go, and so does the mesh kept for a failure
        world = World()
        cube = world.cube()
        changes = [{"op": "apply", "modifier": "Subdivision"}, {"op": "apply", "modifier": "Mirror"}]
        out = self.call(world, changes, _confirmed=self.call(world, changes)["fingerprint"])
        self.assertEqual((stack(cube), out["mesh"]["vertices"], [m.name for m in world.data.meshes]),
                         ([], [8, 128], ["Cube"]))


class ShaderToolTest(unittest.TestCase):
    """Rule B21: edit_shader on stand-ins for a material's node tree. Blender itself (Material.copy, the nodes'
    sockets and undo) is checked live."""

    def call(self, world, ops=None, material="Skin", **extra):
        args = dict({"material": material}, **extra)
        if ops is not None:
            args["ops"] = ops
        return reply(world.shader.edit_shader(types.SimpleNamespace(arguments=args)))

    def refused(self, world, ops, says, code="invalid_arguments", **extra):
        with self.assertRaises(ToolError, msg=ops) as caught:
            self.call(world, ops, **extra)
        self.assertEqual(caught.exception.code, code, caught.exception.message)
        self.assertIn(says, caught.exception.message)
        return caught.exception

    def test_allow_list(self):
        # rule B21: add makes only common shader nodes (about 40): no node groups, scripts (OSL), IES files or the
        # outputs of worlds, lights and AOVs
        nodes = constants("shader.py")["NODES"]
        self.assertTrue(40 <= len(nodes) <= 50 and len(set(nodes)) == len(nodes), len(nodes))
        self.assertTrue(all(n.startswith("ShaderNode") for n in nodes))
        self.assertLessEqual({"ShaderNodeBsdfPrincipled", "ShaderNodeTexImage", "ShaderNodeMath", "ShaderNodeMix",
                              "ShaderNodeVectorMath", "ShaderNodeMapping", "ShaderNodeTexCoord", "ShaderNodeNormalMap",
                              "ShaderNodeOutputMaterial", "ShaderNodeMixShader", "ShaderNodeEmission"}, set(nodes))
        self.assertFalse({"ShaderNodeScript", "ShaderNodeGroup", "ShaderNodeTexIES", "ShaderNodeOutputWorld",
                          "ShaderNodeOutputLight", "ShaderNodeOutputAOV"} & set(nodes))
        # each is in the Add menu of the Blender 5.2 and 5.3 installed here (their own scripts, read only)
        menus = [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Blender Foundation",
                              f"Blender {v}", v, "scripts", "startup", "bl_ui", "node_add_menu_shader.py")
                 for v in ("5.2", "5.3")]
        menus = [m for m in menus if os.path.isfile(m)]
        if not menus:
            self.skipTest("Blender 5.2 and 5.3 are not installed here")
        for menu in menus:
            with open(menu, encoding="utf-8") as f:
                offered = set(re.findall(r'"(ShaderNode\w+)"', f.read()))
            self.assertEqual(sorted(set(nodes) - offered), [], menu)

    def test_ops_are_checked_first(self):
        # rule B21: an unknown op or key, a missing key, a node add may not make, a [node, socket] that is not one
        # and an image that is no file are refused before anything is tried
        world = World()
        world.material()
        folder = tempfile.mkdtemp(prefix="dbmcp-shader-")
        self.addCleanup(shutil.rmtree, folder, True)
        for ops, says in (
                ([{"op": "copy", "node": "Math"}], "op must be one of add, remove, set_input"),
                ([{"op": "add", "node": "M", "type": "ShaderNodeMath", "location": [0, 0]}], "add does not take location"),
                ([{"op": "set_input", "node": "Math", "socket": "Value"}], "set_input needs value"),
                ([{"op": "unlink"}], "unlink needs from, to or both"),
                ([{"op": "add", "node": "S", "type": "ShaderNodeScript"}],
                 "'ShaderNodeScript' is not a node this tool adds; it adds: ShaderNodeBsdfPrincipled"),
                ([{"op": "add", "node": "x" * 64, "type": "ShaderNodeMath"}], "at most 63 bytes"),
                ([{"op": "link", "from": ["Math"], "to": ["Principled BSDF", "Roughness"]}], "from is [node, socket]"),
                ([{"op": "set_property", "node": "Image Texture", "property": "image", "value": "t.png"}],
                 "must be an absolute path"),
                ([{"op": "set_property", "node": "Image Texture", "property": "image",
                   "value": os.path.join(folder, "none.png")}], "no file")):
            self.refused(world, ops, says)
        self.assertEqual((world.data.materials.removed, world.data.materials[0].node_tree.log), ([], []))

    def test_ops_are_tried_on_a_copy_first(self):
        # rule B21: a failing op leaves the material's own tree untouched (not even changed and put back): the ops
        # ran on a copy, which is removed
        world = World()
        skin = world.material()
        ops = [{"op": "add", "node": "M", "type": "ShaderNodeMath"},
               {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]},
               {"op": "set_input", "node": "M", "socket": "Factor", "value": 1}]
        self.refused(world, ops, "ops[2]: 'M' has no input 'Factor'; its inputs: Value, Value_001, Value_002")
        self.assertEqual(skin.node_tree.log, [])
        self.assertEqual([m.name for m in world.data.materials.removed], ["Skin.001"])
        self.assertEqual([m.name for m in world.data.materials], ["Skin"])
        # negative control: without the run on the copy the material's tree is changed (and put back)
        text = source("shader.py")
        self.assertIn(SHADER_TRIAL, text)
        world = World({"shader.py": text.replace(SHADER_TRIAL, "            pass\n")})
        skin = world.material()
        self.refused(world, ops, "worked on a copy of the material but not on it", "failed")
        self.assertNotEqual(skin.node_tree.log, [])
        self.assertEqual([n.name for n in skin.node_tree.nodes], ["Principled BSDF", "Material Output"])

    def test_patch(self):
        # rule B21: ops made on the material after the copy took them: nodes added and named, inputs and properties
        # set (before and after), links replaced, an image loaded once; a material output left without a surface
        # is a warning, not a refusal
        world = World()
        skin = world.material()
        folder = tempfile.mkdtemp(prefix="dbmcp-shader-")
        self.addCleanup(shutil.rmtree, folder, True)
        texture = os.path.join(folder, "skin.png")
        with open(texture, "wb") as f:
            f.write(b"png")
        out = self.call(world, [
            {"op": "add", "node": "M", "type": "ShaderNodeMath"},
            {"op": "set_property", "node": "M", "property": "operation", "value": "MULTIPLY"},
            {"op": "set_input", "node": "M", "socket": "Value_001", "value": 0.25},
            {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]},
            {"op": "set_input", "node": "Principled BSDF", "socket": "Base Color", "value": "#ff0000"},
            {"op": "add", "node": "Tex", "type": "ShaderNodeTexImage"},
            {"op": "set_property", "node": "Tex", "property": "image", "value": texture},
            {"op": "link", "from": ["Tex", "Alpha"], "to": ["M", "Value"]}])
        rows = out["ops"]
        self.assertEqual(rows[0], {"op": "add", "node": "M", "type": "ShaderNodeMath"})
        self.assertEqual((rows[1]["before"], rows[1]["after"]), ("ADD", "MULTIPLY"))
        self.assertEqual((rows[2]["socket"], rows[2]["before"], rows[2]["after"]), ("Value_001", 0.5, 0.25))
        self.assertEqual(rows[4]["after"], [1.0, 0.0, 0.0, 1.0])
        self.assertEqual(rows[6]["after"], {"image": "skin.png", "file": texture})
        self.assertNotIn("notes", out)
        tree = skin.node_tree
        self.assertEqual([n.name for n in tree.nodes], ["Principled BSDF", "Material Output", "M", "Tex"])
        self.assertEqual(sorted((k.from_node.name, k.to_node.name) for k in tree.links),
                         [("M", "Principled BSDF"), ("Principled BSDF", "Material Output"), ("Tex", "M")])
        self.assertEqual(len(world.data.images), 1)
        # a socket the node's settings switch off, a shader output into a value and a loop are refused
        tree.nodes[2].inputs[2].enabled = False
        self.refused(world, [{"op": "set_input", "node": "M", "socket": "Value_002", "value": 1}],
                     "input 'Value_002' of 'M' is not available with the node's settings")
        self.refused(world, [{"op": "link", "from": ["Principled BSDF", "BSDF"], "to": ["M", "Value_001"]}],
                     "is a shader output")
        self.refused(world, [{"op": "link", "from": ["M", "Value"], "to": ["Tex", "Vector"]}], "would make a loop")
        # an OSL script node already in the material keeps its code
        tree.nodes.new("ShaderNodeScript")
        self.refused(world, [{"op": "set_property", "node": "Script", "property": "bytecode", "value": "shader x"}],
                     "'Script' is a ShaderNodeScript: its settings are not set here")
        guard = "        if node.bl_idname in NO_PROPERTIES:\n"
        self.assertIn(guard, source("shader.py"))  # negative control: without the guard the code is set
        unguarded = World({"shader.py": source("shader.py").replace(guard, "        if False:\n")})
        unguarded.material().node_tree.nodes.new("ShaderNodeScript")
        self.call(unguarded, [{"op": "set_property", "node": "Script", "property": "bytecode", "value": "shader x"}])
        self.assertEqual(unguarded.data.materials[0].node_tree.nodes[2].bytecode, "shader x")
        out = self.call(world, [{"op": "remove", "node": "Principled BSDF"}])
        self.assertEqual(out["ops"], [{"op": "remove", "node": "Principled BSDF", "links_removed": 2}])
        self.assertEqual(out["notes"], ["nothing is linked to Surface of 'Material Output': the material renders black"])
        self.assertNotIn("Principled BSDF", [n.name for n in tree.nodes])

    def test_shared_and_linked_materials(self):
        # rule B21: a material of several objects changes only with allow_shared; one linked from a library never;
        # either can be read
        world = World()
        skin = world.material(users=2)
        ops = [{"op": "set_input", "node": "Principled BSDF", "socket": "Metallic", "value": 1}]
        self.refused(world, ops, "is used by 2 objects (Body0, Body1): give allow_shared true")
        out = self.call(world, ops, allow_shared=True)
        self.assertEqual(out["notes"], ["used by 2 objects, which all changed: Body0, Body1"])
        listed = self.call(world)
        self.assertEqual((listed["users"], listed["nodes_total"], listed["links_total"]), (["Body0", "Body1"], 2, 1))
        bsdf = listed["nodes"][0]
        self.assertEqual((bsdf["name"], bsdf["type"], bsdf["inputs"]),
                         ("Principled BSDF", "ShaderNodeBsdfPrincipled",
                          {"Base Color": [0.8, 0.8, 0.8, 1.0], "Roughness": 0.5, "Metallic": 1.0}))
        self.assertEqual(listed["links"], [{"from": ["Principled BSDF", "BSDF"], "to": ["Material Output", "Surface"]}])
        skin.library = types.SimpleNamespace(filepath="C:/lib.blend")
        self.refused(world, ops, "is linked from C:/lib.blend", allow_shared=True)
        self.assertEqual(self.call(world)["library"], "C:/lib.blend")
        self.refused(world, ops, "no material named 'Hair'", material="Hair")


class RawPythonTest(unittest.TestCase):
    """Rule B5 (plan item 29c): run_blender_python on stand-ins says when the code loaded a file. What the loads do
    to Blender (the scene, the undo history, factory settings turning the extension off) was measured live and is
    checked by `cargo xtask accept blender 29`."""

    def world(self, texts=None):
        world = World(texts)
        world.bpy.app.handlers = types.SimpleNamespace(load_pre=[], persistent=lambda f: f)
        world.data.is_dirty = True
        world.listening = True
        world.tools.run_blender_python.__globals__["_listen"] = lambda: types.SimpleNamespace(
            state={"allow_python": True}, is_listening=lambda: world.listening, note=lambda _text: None)

        def load(file="", factory=False):  # Blender runs load_pre, then replaces the file
            for handler in list(world.bpy.app.handlers.load_pre):
                handler(None)
            world.data.filepath, world.data.is_dirty = file, False
            if factory:
                world.listening = False

        world.bpy.ops.wm = types.SimpleNamespace(
            read_homefile=lambda: load(), read_factory_settings=lambda: load(factory=True),
            open_mainfile=lambda filepath: load(filepath))
        return world

    def run_code(self, world, code):
        return reply(world.tools.run_blender_python(types.SimpleNamespace(arguments={"code": code})))

    def test_results_are_compact_json(self):
        # rule S13: no space after , and : in a result's JSON (test_pyrun checks the code's value); text keeps its own
        world = self.world()
        self.assertEqual(world.tools.reply({"a": [1, "x, y: z"], "b": {"c": None}}),
                         [{"type": "text", "text": '{"a":[1,"x, y: z"],"b":{"c":null}}'}])

    def test_a_load_is_told(self):
        world = self.world()
        self.assertEqual(self.run_code(world, "x = 1\nx + 1"), {"value": 2})  # nothing loaded: as before
        out = self.run_code(world, "bpy.ops.wm.open_mainfile(filepath='C:/b.blend')\n'done'")
        self.assertEqual(out["value"], "done")
        self.assertIn('Blender now has the file "C:/b.blend" open', out["notes"][0])
        self.assertIn("had unsaved changes, which are lost", out["notes"][1])
        out = self.run_code(world, "bpy.ops.wm.read_homefile()")  # b.blend was just opened: nothing unsaved
        self.assertIn("a new, unsaved file", out["notes"][0])
        self.assertIn("had no unsaved changes", out["notes"][1])
        self.assertEqual(len(out["notes"]), 2)
        out = self.run_code(world, "bpy.ops.wm.read_factory_settings()")
        self.assertIn("enable it again in Blender's Preferences > Add-ons", out["notes"][2])
        self.assertEqual(world.bpy.app.handlers.load_pre, [])  # the watcher is gone after every call

    def test_a_failure_after_a_load_is_told_too(self):
        world = self.world()
        with self.assertRaises(ToolError) as caught:
            self.run_code(world, "bpy.ops.wm.open_mainfile(filepath='C:/b.blend')\nraise RuntimeError('boom')")
        self.assertEqual(caught.exception.code, "failed")
        self.assertIn("RuntimeError: boom (line 2)", caught.exception.message)
        self.assertIn('Blender now has the file "C:/b.blend" open', caught.exception.message)
        self.assertEqual(world.bpy.app.handlers.load_pre, [])


class ViewportTest(unittest.TestCase):
    """Rule B4: which 3D viewport capture_viewport takes (tools.py's view3d) on stand-ins. What it draws is checked by
    `cargo xtask accept blender 3`."""

    @staticmethod
    def screen(*areas, temporary=False):
        """A screen with areas of (type, width, region types); a region is told by its number in the area."""
        rna = types.SimpleNamespace
        return rna(is_temporary=temporary, areas=[
            rna(type=kind, width=width, height=100, regions=[rna(type=r, number=i) for i, r in enumerate(regions)])
            for kind, width, regions in areas])

    def found(self, shown, others=(), background=False, texts=None):
        """(which window or None, the area's width, the region's number) for windows showing the screens `shown` in a
        file that has `others` too."""
        world, rna = World(texts), types.SimpleNamespace
        windows = [rna(screen=s) for s in shown]
        world.bpy.context.window_manager = rna(windows=windows)
        world.data.screens, world.bpy.app.background = [*shown, *others], background
        got = world.tools.view3d()
        return got and (windows.index(got[0]) if got[0] is not None else None, got[1].width, got[2].number)

    def test_the_largest_viewport_of_the_windows(self):
        one = ("HEADER", "WINDOW")
        small, big = self.screen(("VIEW_3D", 300, one), ("OUTLINER", 900, one)), self.screen(("VIEW_3D", 500, one))
        render = self.screen(("VIEW_3D", 800, one), temporary=True)
        for background in (False, True):  # a window's viewport comes before a larger one no window shows
            self.assertEqual(self.found([small, big, render], [self.screen(("VIEW_3D", 700, one))], background), (1, 500, 1))

    def test_background_mode_takes_a_screen_no_window_shows(self):
        shown = self.screen(("NODE_EDITOR", 900, ("WINDOW",)))
        others = [self.screen(("VIEW_3D", 300, ("WINDOW",))), self.screen(("VIEW_3D", 700, ("WINDOW",))),
                  self.screen(("VIEW_3D", 800, ("WINDOW",)), temporary=True)]
        self.assertEqual(self.found([shown], others, background=True), (None, 700, 0))
        self.assertIsNone(self.found([shown], others))  # with windows, nothing draws those
        self.assertIsNone(self.found([shown], background=True))

    def test_a_quad_view_gives_the_region_region_3d_belongs_to(self):
        quad = self.screen(("VIEW_3D", 500, ("HEADER", "WINDOW", "WINDOW", "WINDOW", "WINDOW")))
        self.assertEqual(self.found([quad]), (0, 500, 4))
        # negative control: the first of the four is another view's
        text = source("tools.py")
        self.assertIn("regions[-1]", text)
        self.assertEqual(self.found([quad], texts={"tools.py": text.replace("regions[-1]", "regions[0]")}), (0, 500, 1))

FAKE_RENDER = os.path.join(_support.ROOT, "tests", "fakerender.py")
RENDER_STOP_CHECK = "os.path.exists(stop_file) or now >= end"
RENDER_KILL = "                child.kill()\n                killed = True\n"
CHILD_RAISE = "            signal.raise_signal(signal.SIGINT)"
CHILD_RAISE_AT_START = "            if self.wanted:\n                self._raise()\n"
CHILD_SAVE = 'if record["result"] and rendered is not None:'
RENDER_DEVICES = '        command.append(json.dumps(devices, separators=(",", ":")))'
CHILD_DEVICES = "    if devices is not None:\n"


class RenderChildTest(unittest.TestCase):
    """Rule B11 with M17: render_image's child Blender (render.py's render_in_child and renderchild.py), with
    tests/fakerender.py in Blender's place. Blender itself is checked live."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="dbmcp-render-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def module(self, render_text=None, child_text=None, cycles=None, **constants):
        """render.py's functions, run with python in Blender's place; `child_text` replaces renderchild.py; `cycles`,
        this session's Cycles preferences (none: no Cycles add-on)."""
        addons = {} if cycles is None else {"cycles": types.SimpleNamespace(preferences=cycles)}
        ns = {"os": os, "time": time, "json": json, "shutil": shutil, "subprocess": subprocess,
              "__file__": os.path.join(EXT, "render.py"),
              "bpy": types.SimpleNamespace(app=types.SimpleNamespace(binary_path=sys.executable),
                                           context=types.SimpleNamespace(
                                               preferences=types.SimpleNamespace(addons=addons))),
              "tools": types.SimpleNamespace(invalid=lambda m: ToolError("invalid_arguments", m)),
              "ToolError": ToolError, "image": image}
        run_module("render.py", ns, {"render.py": render_text} if render_text else {})
        ns.update(dict(STOP_GRACE_S=2.0), **constants)
        if child_text is not None:
            ns["CHILD"] = os.path.join(self.tmp, f"renderchild-{len(os.listdir(self.tmp))}.py")
            with open(ns["CHILD"], "w", encoding="utf-8") as f:
                f.write(child_text)
        return ns

    def render(self, ns, stop_after=None, max_seconds=60, stop_at=None, **fake):
        """One render_in_child; the marker appears `stop_after` seconds in, or with `stop_at` that long after the fake
        child reached that phase (tests/fakerender.py's "starting", "rendering"): the child's start takes from about
        0.5 s to well over 1 s, so a stop timed from here can come before the phase it is about (measured 2026-12-17,
        one run in three under load). since_stop: seconds from the marker to the end. `fake`: fakerender.py's FAKE_*."""
        n = len(os.listdir(self.tmp))
        root = os.path.join(self.tmp, f"mailbox-{n}")
        folder = os.path.join(root, "results", "r1")
        os.makedirs(folder)
        inbox = _support.inbox_path(root, "blender", os.getpid())
        os.makedirs(inbox)
        marker = os.path.join(inbox, "r1.stop")
        call = types.SimpleNamespace(root=root, id="r1", results_dir=lambda: folder, stop_file=marker)
        copy = os.path.join(folder, "scene.blend")  # python runs it: fakerender.py stands in for the copy
        shutil.copy(FAKE_RENDER, copy)
        stopped_at, done, waiter = [], threading.Event(), None

        def stop():
            stopped_at.append(time.monotonic())
            open(marker, "w").close()
        if stop_at is not None:
            fake["phases"] = phases = os.path.join(self.tmp, f"phases-{n}.txt")

            def reached():
                try:
                    with open(phases, encoding="utf-8") as f:
                        return stop_at in f.read().split()
                except OSError:
                    return False

            def stop_later():
                while not done.is_set() and not reached():
                    done.wait(0.01)
                if not done.wait(stop_after):  # the render ended first (a failed child): no marker
                    stop()
            waiter = threading.Thread(target=stop_later)
            waiter.start()
        elif stop_after == 0:
            stop()
        elif stop_after is not None:
            timer = threading.Timer(stop_after, stop)
            timer.start()
            self.addCleanup(timer.cancel)
        file, notes = os.path.join(self.tmp, f"render-{n}.png"), []
        with mock.patch.dict(os.environ, {f"FAKE_{k.upper()}": str(v) for k, v in fake.items()}):
            t0 = time.monotonic()
            stopped, seconds = ns["render_in_child"](call, copy, file, max_seconds, notes)
        end = time.monotonic()
        if waiter:
            done.set()
            waiter.join()
        elif stop_after is not None and stop_after > 0:
            timer.join()
        content, record = None, {}
        if os.path.isfile(file):
            with open(file, encoding="utf-8") as f:
                content = f.read().split()[0]
        if os.path.isfile(os.path.join(folder, "child.json")):
            with open(os.path.join(folder, "child.json"), encoding="utf-8") as f:
                record = json.load(f)
        return types.SimpleNamespace(stopped=stopped, seconds=seconds, notes=notes, file=content, elapsed=end - t0,
                                     since_stop=end - stopped_at[0] if stopped_at else None,
                                     left=sorted(os.listdir(folder)), marker=os.path.exists(marker), record=record)

    def assert_clean(self, got):
        # B11: the copy and the child's temporary folder go; M17: so does the marker
        self.assertFalse({"scene.blend", "tmp"} & set(got.left), got.left)
        self.assertIn("child.log", got.left)
        self.assertFalse(got.marker)

    def test_a_render_that_finishes(self):
        got = self.render(self.module(), render_s=0.6)
        self.assertEqual((got.stopped, got.file, got.notes), (False, "full", []))
        self.assert_clean(got)

    def test_a_stop_saves_what_was_rendered(self):
        # rules B11 and M17: the marker, 0.5 s into the render, makes the child raise one SIGINT; the render stops at
        # its next check, and what it had rendered is saved, within 1 s, long before the grace period (2 s) ends
        with open(os.path.join(EXT, "renderchild.py"), encoding="utf-8") as f:
            child = f.read()
        render = source("render.py")
        got = self.render(self.module(), stop_at="rendering", stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file, got.notes), (True, "partial", []))
        self.assertLess(got.since_stop, 1.0)
        self.assert_clean(got)
        # negative controls: a parent that never looks at the marker renders to the end; a child that never raises
        # SIGINT is ended after the grace period, with nothing saved; one that saves only finished renders saves nothing
        # (the stop in the render, as above: one before it would save nothing either way)
        self.assertIn(RENDER_STOP_CHECK, render)
        got = self.render(self.module(render.replace(RENDER_STOP_CHECK, "now >= end")), stop_after=0.5, render_s=2)
        self.assertEqual((got.stopped, got.file), (False, "full"))
        self.assertIn(CHILD_RAISE, child)
        got = self.render(self.module(child_text=child.replace(CHILD_RAISE, "            pass")), stop_at="rendering",
                          stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        self.assertIn("had not stopped", got.notes[0])
        self.assertIn(CHILD_SAVE, child)
        got = self.render(self.module(child_text=child.replace(CHILD_SAVE, CHILD_SAVE.replace(
            'record["result"]', '"FINISHED" in record["result"]'))), stop_at="rendering", stop_after=0.5, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))

    def test_a_stop_as_the_render_starts(self):
        # rule B11: the render clears a break raised before it starts, so a stop that comes while it starts (0.3 s
        # into its 1.5 s start) is raised from render_pre: the render stops before its first sample, with nothing to
        # save, by itself before the grace period (2 s) would end it
        with open(os.path.join(EXT, "renderchild.py"), encoding="utf-8") as f:
            child = f.read()
        got = self.render(self.module(), stop_at="starting", stop_after=0.3, start_s=1.5, render_s=20)
        self.assertEqual((got.stopped, got.file, got.notes), (True, None, []))
        self.assertLess(got.since_stop, 2.0)
        self.assert_clean(got)
        # negative control: without the raise from render_pre the stop is lost and the render runs to its end
        self.assertIn(CHILD_RAISE_AT_START, child)
        got = self.render(self.module(child_text=child.replace(CHILD_RAISE_AT_START, ""), STOP_GRACE_S=5.0),
                          stop_at="starting", stop_after=0.3, start_s=1.5, render_s=1)
        self.assertEqual((got.stopped, got.file), (False, "full"))

    def test_a_stop_before_the_render_renders_nothing(self):
        # rule B11: a stop while the child loads the copy skips the render (or, if renderchild.py's stdin thread reads
        # it a moment late, stops it from render_pre): nothing is rendered either way
        got = self.render(self.module(), stop_after=0, load_s=1, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        # the render alone takes 20 s; measured 1.2 s idle and up to 2.6 s during cargo xtask check (2026-12-17), so
        # the bound only tells a skipped render from one that ran
        self.assertLess(got.elapsed, 10)
        self.assert_clean(got)

    def test_a_child_that_does_not_stop_is_ended(self):
        # rule B11: the child is ended once the grace period (1 s) after the stop has passed
        render = source("render.py")
        got = self.render(self.module(STOP_GRACE_S=1.0), stop_at="rendering", stop_after=0.3, stuck=1, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, None))
        self.assertIn("had not stopped 1 s after it was asked to and was ended", got.notes[0])
        self.assertLess(got.since_stop, 2.0)
        self.assert_clean(got)
        # negative control: a parent that never ends it waits for the render's own end
        self.assertIn(RENDER_KILL, render)
        got = self.render(self.module(render.replace(RENDER_KILL, "                pass\n"), STOP_GRACE_S=1.0),
                          stop_at="rendering", stop_after=0.3, stuck=1, render_s=3)
        self.assertEqual((got.stopped, got.file), (False, "full"))
        self.assertGreater(got.elapsed, 3)

    def test_a_render_past_its_limit_is_stopped(self):
        # rule B11: 240 s past max_seconds (here 0) the child is asked to stop
        got = self.render(self.module(CHILD_EXTRA_S=0), max_seconds=1, render_s=20)
        self.assertEqual((got.stopped, got.file), (True, "partial"))
        self.assertIn("ran 0 s past max_seconds", got.notes[0])
        self.assert_clean(got)

    def test_the_sessions_cycles_devices(self):
        # rule B11: the child reads the saved preferences only (measured on 5.2.6 and 5.3.1, 2026-12-18), so it is
        # given this session's Cycles device type and devices; fakerender.py's saved ones are CUDA on its first device
        session = types.SimpleNamespace(compute_device_type="OPTIX", devices=[
            types.SimpleNamespace(id="OPTIX_GPU1", use=True), types.SimpleNamespace(id="OPTIX_GPU0", use=False),
            types.SimpleNamespace(id="CPU", use=True)])
        saved = {"type": "CUDA", "use": ["CUDA_GPU0"]}
        got = self.render(self.module(cycles=session), render_s=0.3)
        self.assertEqual((got.stopped, got.file, got.notes), (False, "full", []))
        self.assertEqual(got.record["devices"], {"type": "OPTIX", "use": ["CPU", "OPTIX_GPU1"]})
        self.assert_clean(got)
        # without the Cycles add-on in this session nothing is given: the saved ones
        got = self.render(self.module(), render_s=0.3)
        self.assertEqual((got.file, got.notes, got.record["devices"]), ("full", [], saved))
        # a type the child's Blender does not have: it renders on the saved ones, and says so
        got = self.render(self.module(cycles=types.SimpleNamespace(compute_device_type="HIP", devices=[])),
                          render_s=0.3)
        self.assertEqual((got.file, got.record["devices"]), ("full", saved))
        self.assertIn("rendered on the saved Cycles devices", got.notes[0])
        self.assertIn('enum "HIP" not found', got.notes[0])
        # negative controls: a parent that does not give them, a child that does not use them: the saved ones
        render, child = source("render.py"), source("renderchild.py")
        self.assertIn(RENDER_DEVICES, render)
        got = self.render(self.module(render.replace(RENDER_DEVICES, "        pass"), cycles=session), render_s=0.3)
        self.assertEqual(got.record["devices"], saved)
        self.assertIn(CHILD_DEVICES, child)
        got = self.render(self.module(child_text=child.replace(CHILD_DEVICES, "    if False:\n"), cycles=session),
                          render_s=0.3)
        self.assertEqual(got.record["devices"], saved)

    def test_a_child_that_fails(self):
        # rule B11: a child that ends without the file is a failure, with the end of its output
        with self.assertRaises(ToolError) as caught:
            self.render(self.module(), crash=1)
        self.assertEqual(caught.exception.code, "failed")
        self.assertIn("the fake render failed", caught.exception.message)

    def test_a_child_whose_parent_goes_ends(self):
        # rule B11: the child ends when its stdin closes
        record = os.path.join(self.tmp, "record.json")
        with mock.patch.dict(os.environ, {"FAKE_RENDER_S": "20"}):
            child = subprocess.Popen([sys.executable, FAKE_RENDER, "--python", os.path.join(EXT, "renderchild.py"),
                                      "--", os.path.join(self.tmp, "x.png"), record], stdin=subprocess.PIPE,
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
        child.stdin.close()
        self.assertEqual(child.wait(timeout=5), 4)
        self.assertFalse(os.path.exists(record))


if __name__ == "__main__":
    unittest.main()
