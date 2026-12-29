# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""dbb_format, the compiled module: where its submodules stand, that they hold what is used and nothing else, and the
Python types and exceptions that go in and out. What the functions compute is tested in Rust
(crates/dbb-format/tests); this file tests what only Python sees."""

import array
import ast
import copy
import csv
import glob
import importlib
import inspect
import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest

import _support
import _synth as synth
import dbb_format
from dbb_format import (animation, arkit, arrays, axes, bake, calls, camera, drivers, dson, facecap, formula, hd,
                        ifacialmocap, lights, looks, mailbox, material, package, png, pose, retarget, rotation, schema,
                        shells, sliders, strands, subd)

MODULES = ("axes", "drivers", "formula", "lights", "looks", "png", "retarget", "rotation", "shells", "strands", "subd",
           "schema", "arrays", "hd", "package", "camera", "dson", "pose", "sliders", "arkit", "facecap", "ifacialmocap", "animation",
           "material", "mailbox", "bake", "calls", "engine")

# the exceptions callers catch by name, with their bases
ERRORS = {("formula", "FormulaError"): ValueError, ("package", "PackageError"): Exception,
          ("dson", "DsonError"): ValueError, ("dson", "MorphMismatch"): dson.DsonError,
          ("mailbox", "MailboxError"): Exception}
CUBE = [(0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1), (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)]
# what the extension calls with arguments by keyword, with their names and defaults
SIGNATURES = {
    ("arrays", "blender_points"): "(vertices, double=False)",
    ("dson", "animated_pose_duf"):
        "(asset_id, frames, fps, start_frame, author='DazBlenderBridge', modified=None)",
    ("dson", "morph_dsf"):
        "(asset_id, geometry_url, name, label, group, vertex_count, deltas, min_value=0.0, max_value=1.0, "
        "author='DazBlenderBridge', modified=None)",
    ("dson", "pose_duf"): "(asset_id, bones, figure=None, morphs=None, author='DazBlenderBridge', modified=None)",
    ("dson", "prop_duf"): "(asset_id, name, label, mesh, materials, author='DazBlenderBridge', modified=None)",
    ("dson", "props_duf"): "(asset_id, props, author='DazBlenderBridge', modified=None)",
    ("dson", "shape_duf"): "(asset_id, morphs, author='DazBlenderBridge', modified=None)",
    ("dson", "uber_channels"):
        "(base_color=(0.8, 0.8, 0.8), base_image=None, metallic=0.0, metallic_image=None, roughness=0.5, "
        "roughness_image=None, specular=0.5, normal_image=None, normal_strength=1.0, alpha=1.0, alpha_image=None)",
    ("mailbox", "Listener"):
        "(root, app, program, tools=None, *, tool_error=None, importer=None, pid=None, busy=None, max_per_tick=1, "
        "heartbeat_s=5.0)",
    ("mailbox", "listeners"): "(root, app, clean=True)",
    ("mailbox", "set_aside"): "(root, app, request_id, orphan=False)",
    ("material", "recipe"): "(material, resolve=None)",
    ("package", "new_manifest"):
        "(direction, app, app_version, plugin_version, objects=(), assets=(), created=None)",
    ("package", "read_object"): "(folder, object_id, errors=None, strict=False, buffers=False)",
    ("package", "read_package"): "(folder, strict=False, buffers=False)",
    ("pose", "channels_from_world"):
        "(skeleton, world_by_bone, object_matrix=((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0), "
        "(0.0, 0.0, 0.0, 1.0)), near=None)",
    ("retarget", "bone_map"): "(source_names, target_names, kind=None, leaves=())",
    ("sliders", "merge_controls"): "(kept, new, pose=False)",
}


def sources(*pattern):
    """(path, syntax tree, {local name: the module of dbb_format it stands for}) of the Python files of `pattern`."""
    for path in glob.glob(os.path.join(_support.ROOT, *pattern), recursive=True):
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read(), path)
        alias = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "dbb_format":
                alias.update({a.asname or a.name: a.name for a in node.names if a.name in MODULES})
            elif isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                # name = importlib.import_module(_ext.MODULE + ".dbb_format.mailbox"), sys.modules[... + ...]
                for part in ast.walk(node.value):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str):
                        found = re.fullmatch(r".*\.dbb_format\.(\w+)", part.value)
                        if found:
                            alias[node.targets[0].id] = found.group(1)
        yield path, tree, alias


def extension():
    return sources("blender", "ropeway", "**", "*.py")


class NamesTest(unittest.TestCase):
    """dbb_format holds what the extension or the tests in Blender use, and nothing else (user decision 2026-12-24)."""

    @staticmethod
    def used():
        """({(module, name)} of every use, the ones by an imported name with their files) in the extension and
        tests/blender. `importer.arkit.layer` counts too, so `obj.pose.bones` makes pose's use of a name it does not
        have: only what goes through an imported name can say that a name is missing."""
        every, direct = set(), {}
        for path, tree, alias in [*extension(), *sources("tests", "blender", "*.py")]:
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("dbb_format."):
                    for a in node.names:
                        direct.setdefault((node.module.split(".")[1], a.name), path)
                elif isinstance(node, ast.Attribute):
                    if isinstance(node.value, ast.Name) and node.value.id in alias:
                        direct.setdefault((alias[node.value.id], node.attr), path)
                    elif isinstance(node.value, ast.Attribute) and node.value.attr in MODULES:
                        every.add((node.value.attr, node.attr))
        return every | set(direct), direct

    @staticmethod
    def held():
        return {(m, n) for m in MODULES for n in dir(getattr(dbb_format, m)) if not n.startswith("__")}

    def test_only_what_is_used(self):
        self.assertEqual(sorted(self.held() - self.used()[0]), [],
                         "nothing in blender/ropeway or tests/blender uses these: take them out of crates/dbb-format-py")

    def test_every_used_name_is_there(self):
        held = self.held()
        self.assertEqual({k: v for k, v in self.used()[1].items() if k not in held and k[1] != "__name__"}, {})

    def test_an_unused_name_is_found(self):
        """The guard itself: a name nothing uses is reported."""
        axes.nothing_uses_this = 1
        self.addCleanup(delattr, axes, "nothing_uses_this")
        with self.assertRaisesRegex(AssertionError, "nothing_uses_this"):
            self.test_only_what_is_used()


class KeywordsTest(unittest.TestCase):
    """The arguments the extension gives by keyword, and the defaults it leaves out: one that was renamed fails only when
    that line runs in Blender, a changed default not even then."""

    @staticmethod
    def calls():
        """{(module, name): [(where, keyword)]} of the extension's calls into dbb_format."""
        held, out = NamesTest.held(), {}
        for path, tree, alias in extension():
            names = {a.asname or a.name: (node.module.split(".")[1], a.name) for node in ast.walk(tree)
                     if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("dbb_format.")
                     for a in node.names}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                f = node.func
                called = names.get(getattr(f, "id", None))
                if isinstance(f, ast.Attribute):
                    called = (alias.get(f.value.id) if isinstance(f.value, ast.Name) else getattr(f.value, "attr", None),
                              f.attr)
                if called in held:  # not Blender's own `....drivers.from_existing(src_driver=...)`
                    for k in node.keywords:
                        out.setdefault(called, []).append((f"{path}:{node.lineno}", k.arg))
        return out

    def test_signatures(self):
        for (module, name), signature in SIGNATURES.items():
            with self.subTest(f"{module}.{name}"):
                self.assertEqual(str(inspect.signature(getattr(getattr(dbb_format, module), name))), signature)

    def test_the_table_is_what_the_extension_calls(self):
        self.assertEqual(sorted(self.calls()), sorted(SIGNATURES))

    def test_every_keyword_is_taken(self):
        """Asked of the function itself: the signature shown is written by hand in the binding."""
        for (module, name), uses in self.calls().items():
            for where, keyword in uses:
                try:
                    getattr(getattr(dbb_format, module), name)(**{keyword: None})
                except (TypeError, ValueError) as e:  # an argument that is missing, or None itself
                    self.assertNotIn("unexpected keyword argument", str(e), where)

    def test_the_defaults_a_material_is_exported_with(self):
        """clothing.py gives colour, metallic and roughness alone for a material without nodes."""
        self.assertEqual(dson.uber_channels(), dson.uber_channels(
            base_color=(0.8, 0.8, 0.8), metallic=0.0, roughness=0.5, specular=0.5, normal_strength=1.0, alpha=1.0))


class ModulesTest(unittest.TestCase):
    def test_registered_where_the_python_modules_were(self):
        self.assertEqual(dbb_format.MODULES, MODULES)
        for name in MODULES:
            module = getattr(dbb_format, name)
            full = f"dbb_format.{name}"
            self.assertEqual(module.__name__, full)
            self.assertIs(sys.modules[full], module, full)
            self.assertIs(importlib.import_module(full), module)
            self.assertFalse(hasattr(module, "__file__"), f"{full} is a Python file, not the Rust module")

    def test_one_file(self):
        """dbb_format is the module `cargo xtask pymodule` built, not a folder left from before plan item 29.4 (one with
        an __init__.py would be imported instead)."""
        src = _support.MODULE
        name = "dbb_format.pyd" if sys.platform == "win32" else "dbb_format.abi3.so"
        self.assertTrue(os.path.samefile(dbb_format.__file__, os.path.join(src, name)), dbb_format.__file__)
        self.assertFalse(os.path.exists(os.path.join(src, "dbb_format")))

    def test_submodule_imports(self):
        from dbb_format.subd import grid  # noqa: PLC0415  (the form the other modules use)
        self.assertIs(grid, subd.grid)
        # every way to import one gives the registered module, relative imports as the extension's files write them too
        inside = {"__name__": "dbb_format.other", "__package__": "dbb_format"}
        exec("from . import package, subd", inside)
        self.assertIs(inside["package"], package)
        self.assertIs(inside["subd"], subd)

    def test_version_default(self):
        """is_compatible's shown default is written out in the binding."""
        self.assertIn(f"own={schema.FORMAT_VERSION!r}", schema.is_compatible.__text_signature__)

    def test_errors(self):
        for (name, error), base in ERRORS.items():
            cls = getattr(getattr(dbb_format, name), error)
            self.assertEqual(cls.__module__, f"dbb_format.{name}")
            self.assertIs(cls.__mro__[1], base, error)

    def test_every_class_names_a_module_that_is_there(self):
        """Python prints it before an error's text. Read from the source: the extension meets only some of them."""
        source = "".join(p.read_text(encoding="utf-8")
                         for p in pathlib.Path(_support.ROOT, "crates", "dbb-format-py", "src").glob("*.rs"))
        errors = re.findall(r"create_exception!\(\s*([\w.]+),\s*(\w+)", source)
        self.assertEqual(len(errors), source.count("create_exception!"))
        self.assertIn(("dbb_format.hd", "HDError"), errors)
        classes = re.findall(r'#\[pyclass\(.*?module = "([\w.]+)"', source)
        named = {m for m, _ in errors} | set(classes)
        self.assertEqual(sorted(named - {f"dbb_format.{m}" for m in MODULES}), [])

    def test_axes(self):
        self.assertEqual(axes.vector_to_blender((1, 2, 3)), (1, -3, 2))
        self.assertIs(type(axes.vector_to_blender((1, 2, 3))[0]), int)
        self.assertIs(type(axes.point_to_blender((1, 2, 3))), tuple)
        self.assertIs(type(axes.matrix_to_blender([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0]])[0]), list)
        with self.assertRaisesRegex(ValueError, "not enough values to unpack"):
            axes.vector_to_blender([1, 2])
        with self.assertRaises(TypeError):
            axes.vector_to_blender(5)

    def test_rotation(self):
        self.assertIs(type(rotation.euler_solutions([[1, 0, 0], [0, 1, 0], [0, 0, 1]], "XYZ")[0]), tuple)
        with self.assertRaisesRegex(ValueError, "unknown rotation order 'XXY'"):
            rotation.euler_solutions([[1, 0, 0], [0, 1, 0], [0, 0, 1]], "XXY")

    def test_shells(self):
        target = {"mesh": {"face_materials": [0, 1], "face_group_indices": [0, 0]}}
        # a material is drawn where its entry is not None (Daz's material index), a face group where it is truthy
        self.assertEqual(shells.drawn_faces(target, {"materials": [0, None], "face_groups": [1]}), [True, False])

    def test_strands(self):
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            record = {"strands": {"file": "strands/x.bin", "strand_count": 1, "point_count": 2}, "materials": []}
            with self.assertRaises(FileNotFoundError) as cm:
                strands.read(d, record)
            self.assertEqual(os.path.normcase(cm.exception.filename),
                             os.path.normcase(os.path.join(d, "strands", "x.bin")))
            os.mkdir(os.path.join(d, "strands"))
            with open(os.path.join(d, "strands", "x.bin"), "wb") as f:
                f.write(b"abc")
            with self.assertRaises(Exception) as cm:
                strands.read(d, record)
            self.assertEqual(type(cm.exception).__name__, "StrandsError")
        counts, materials = array.array("I", [2]), array.array("I", [0])
        points = array.array("f", [0, 0, 0, 0, 100, 0])
        positions, radii = strands.curves(counts, materials, points, [[0.2, 0.1]])
        self.assertEqual((positions.typecode, list(positions)), ("f", [0, 0, 0, 0, 0, 1]))
        self.assertEqual(radii, array.array("f", [0.0001, 0.00005]))
        # bind: `nearest` gets lists of points and triangles, its errors come through
        identity = [[float(i == k) for k in range(4)] for i in range(4)]
        surface = (array.array("f", [0, 0, 0, 1, 0, 0, 0, 1, 0]), array.array("i", [0, 1, 2]), identity)
        asked = []
        found = strands.bind(counts, points, identity, surface, lambda *a: asked.extend(a) or [(0, (0.0, 0.0, 0.0))])
        self.assertEqual(asked, [[[0, 0, 0], [1, 0, 0], [0, 1, 0]], [[0, 1, 2]], [[0, 0, 0]]])
        self.assertEqual([[c.typecode for c in found[0]], [list(c) for c in found[0]]], [["i"] * 3, [[0], [1], [2]]])
        self.assertEqual([(a.typecode, list(a)) for a in found[1:]], [("f", [1, 0, 0]), ("f", [0, 0, 0, 0, 0, 1])])
        with self.assertRaises(ZeroDivisionError):
            strands.bind(counts, points, identity, surface, lambda *a: 1 / 0)

    def test_png(self):
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            path = os.path.join(d, "x.png")
            with self.assertRaises(Exception) as cm:
                png.write_gray16(path, 0, 1, [])
            self.assertEqual(type(cm.exception).__name__, "PNGError")
            with self.assertRaises(FileNotFoundError) as cm:
                png.read_gray16(path)
            self.assertEqual(cm.exception.filename, path)
            self.assertIs(png.write_gray16(path, 1, 1, [7]), path)
            width, height, values = png.read_gray16(path)
            self.assertEqual((width, height, values.typecode, list(values)), (1, 1, "H", [7]))

    def test_subd(self):
        size, table, vertex_count = subd.grid(CUBE, 8, 1)
        self.assertEqual((size, table.typecode, vertex_count), (2, "i", 26))
        self.assertIsInstance(subd.faces_at(CUBE, 8, 1), array.array)
        with self.assertRaises(Exception) as cm:
            subd.grid(CUBE, 8, 5)
        self.assertEqual(type(cm.exception).__name__, "SubdError")

    def test_lights(self):
        self.assertIs(type(lights.sky_ratios(30)[0]), list)
        with self.assertRaises(ValueError):
            lights.blender_light({"kind": "point", "photometric": True, "flux": float("nan"), "color": [1, 1, 1]})

    def test_retarget(self):
        # a bone with children is never a leaf, whatever its name (the binding checks this before the name rules)
        self.assertEqual([retarget.is_leaf("LeftToe_End"), retarget.is_leaf("LeftToe_End", children=1),
                          retarget.is_leaf("LeftToe_End", 0)], [True, False, True])
        mapping = retarget.bone_map(["Hips", "Spine"], list(retarget.TARGETS["genesis9"].values()))
        self.assertEqual(list(mapping), ["source", "target", "map", "unknown", "missing"])
        self.assertIs(type(retarget.source_kind(["Hips"])), tuple)

    def test_control_values(self):
        """What the binding makes of a figure's records: plain Python data, ids as they came, errors as Python's."""
        control = {"id": "a", "slider": True, "value": 0.5, "clamped": False, "min": 0, "max": 1, "inputs": []}
        turned = dict(control, id="b", slider=False, inputs=[
            {"op": "add", "source": {"bone": "hip", "channel": "rotation", "axis": "y"}, "scalar": 2, "addend": 0}])
        rec = {"controls": [control, turned], "pose": [{"bone": "hip", "rotation": [1.0, 3.0, 0.0]}]}
        self.assertEqual(sliders.control_values([rec]), {"a": 0.5, "b": 6.5})
        self.assertEqual(sliders.control_values([dict(rec, controls=[]), rec], roots=["a"]), {"a": 0.5})
        self.assertEqual(sliders.rest_values([rec], {"a": 1}), {"a": 1.0, "b": 0.5})
        with self.assertRaises(KeyError):
            sliders.control_values([dict(rec, pose=[])])
        loop = dict(turned, inputs=[{"op": "add", "source": {"control": "b"}, "scalar": 1, "addend": 0}])
        with self.assertRaises(formula.FormulaError):
            sliders.control_values([dict(rec, controls=[loop])])
        self.assertEqual(sliders.merge_controls([control], [dict(control, value=1.0), turned]), [control, turned])
        self.assertEqual(sliders.merge_controls([control], [turned], pose=True), [control])

    def test_drivers(self):
        """`drivers.plan`: None for nothing to drive, else what importer.add_correctives writes."""
        corrective = {"name": "Bend", "kind": "corrective", "control": "c", "deltas": object()}  # deltas are not read
        control = {"id": "c", "slider": False, "value": 0.0, "clamped": True, "min": 0, "max": 1, "inputs": [
            {"op": "add", "source": {"control": "s"}, "scalar": 2, "addend": 0}]}
        slider = {"id": "s", "slider": True, "value": 0.5, "clamped": False, "min": 0, "max": 1, "inputs": []}
        rec = {"morphs": [corrective], "controls": [control, slider], "skeleton": [], "pose": []}
        self.assertIsNone(drivers.plan([dict(rec, morphs=[])], [], set(), set(), False))
        plan = drivers.plan([rec], [], set(), {"Bend"}, False)
        self.assertEqual(plan, {"problems": [], "figure_scale": None, "hidden": [], "jobs": [
            ("Bend", "value", None, "corrective Bend", "correctives", ("clamp(2.0*a,0.0,1.0)", {"a": ("slider", "s")}))]})
        constant = drivers.plan([dict(rec, controls=[dict(control, inputs=[], value=0.25)])], [], set(), {"Bend"}, False)
        self.assertEqual(constant["jobs"][0][5], 0.25)
        with self.assertRaises(formula.FormulaError):
            drivers.plan([dict(rec, controls=[])], [], set(), {"Bend"}, False)

    def test_bones(self):
        """The bone functions importer.py passes on: tuples and a dict by axis."""
        bone = {"name": "b", "parent": None, "center": [0.0, 0.0, 0.0], "end": [0.0, 10.0, 0.0],
                "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "YXZ", "inherits_scale": True}
        frame = pose.bone_frame(bone)
        self.assertEqual([type(v) for v in frame], [tuple] * 5)
        self.assertEqual(pose.rotation_mode(bone), "YXZ")
        self.assertEqual(pose.channel_map(bone), {"x": (0, 1.0), "y": (1, 1.0), "z": (2, 1.0)})
        self.assertEqual([type(r) for r in pose.translation_map(bone)], [list] * 3)

    def test_schema(self):
        """What the Rust tests (crates/dbb-format/tests/schema*.rs) cannot see: Python types."""
        self.assertFalse(schema.is_compatible(1))  # not a str
        with self.assertRaises(ValueError):
            schema.is_compatible("0.12", "x")
        manifest = dict(package.new_manifest("daz_to_blender", "a", "b", "c"), objects=())
        self.assertIn("objects: expected array<ObjectEntry>", schema.validate_manifest(manifest, True))  # no tuple
        manifest = dict(package.new_manifest("daz_to_blender", "a", "b", "c"), created=True)
        self.assertIn("created: expected string", schema.validate_manifest(manifest, True))  # a bool is no str

    def test_package(self):
        e = package.PackageError("bad", ["a", "b"])
        self.assertEqual((str(e), str(package.PackageError("x"))), ("bad\n  - a\n  - b", "x"))

        class Mine(package.PackageError):
            pass

        self.assertEqual(str(Mine("m", ["q"])), "m\n  - q")
        asset = {"k": 1}
        self.assertIs(package.new_manifest("blender_to_daz", "a", "b", "c", assets=[asset])["assets"][0], asset)
        self.assertIsNone(package.resolve_image("C:/pkg", None))
        manifest, objects = synth.cube_figure_package()
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            missing = os.path.join(d, "none")
            with self.assertRaises(FileNotFoundError) as cm:
                package.read_package(missing)
            self.assertEqual(cm.exception.filename, os.path.join(missing, "manifest.json"))
            folder = os.path.join(d, "pkg")
            package.write_package(folder, manifest, list(objects.values()))  # a list of Objects as well as a dict
            pkg = package.read_package(folder)
            self.assertEqual(pkg.object_list(), [pkg.objects[e["id"]] for e in pkg.manifest["objects"]])
            mesh = pkg.objects["CubeFigure"]["mesh"]
            self.assertEqual((type(pkg.objects), type(mesh["vertices"]), type(mesh["vertices"][0])), (dict, list, list))
            self.assertEqual((type(mesh["vertices"][0][0]), type(mesh["faces"][0][0])), (float, int))
            self.assertIs(type(pkg.objects["CubeFigure"]["morphs"][0]["deltas"][0][0]), int)

    def test_buffers(self):
        """read_package(buffers=True) (plan item 29.2): the array file's arrays as arrays.Buffer, which read as the lists
        the reader gives by default; the arrays functions give from either what the importer made from the lists."""
        manifest, objects = synth.cube_figure_package()
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            folder, again = os.path.join(d, "pkg"), os.path.join(d, "again")
            package.write_package(folder, manifest, objects)
            lists, bufs = package.read_package(folder), package.read_package(folder, buffers=True)
            # written back from Buffers, the package is the same bytes
            package.write_package(again, bufs.manifest, bufs.objects)
            for name in sorted(os.listdir(os.path.join(folder, "objects"))):
                with open(os.path.join(folder, "objects", name), "rb") as a, \
                        open(os.path.join(again, "objects", name), "rb") as b:
                    self.assertEqual(a.read(), b.read(), name)
            one = package.read_object(folder, "CubeFigure", buffers=True)
        rec, plain = bufs.objects["CubeFigure"], lists.objects["CubeFigure"]
        self.assertEqual(one, rec)
        m, pm = rec["mesh"], plain["mesh"]
        uv, puv = m["uv_sets"][0], pm["uv_sets"][0]
        skin = next(iter(rec["skin"]["weights"]))
        pairs = [(m["vertices"], pm["vertices"]), (m["faces"], pm["faces"]),
                 (m["face_group_indices"], pm["face_group_indices"]), (m["face_materials"], pm["face_materials"]),
                 (uv["coords"], puv["coords"]), (uv["face_indices"], puv["face_indices"]),
                 (rec["skin"]["weights"][skin], plain["skin"]["weights"][skin]),
                 (rec["morphs"][0]["deltas"], plain["morphs"][0]["deltas"])]
        for buf, want in pairs:
            self.assertEqual(type(buf).__name__, "Buffer")
            self.assertEqual((len(buf), buf, list(buf), buf[0], buf[-1], buf[1:3]),
                             (len(want), want, want, want[0], want[-1], want[1:3]))
            self.assertFalse(buf != want)
        self.assertEqual((m["vertex_count"], m["face_groups"]), (pm["vertex_count"], pm["face_groups"]))
        self.assertEqual(schema.validate_package_data(bufs.manifest, bufs.objects, True), [])
        with self.assertRaises(TypeError):
            m["vertices"][0] = [0.0, 0.0, 0.0]

        s = axes.DAZ_TO_BLENDER_SCALE
        flat = [c for v in pm["vertices"] for c in axes.point_to_blender(v)]
        corners = [k for f in pm["faces"] for k in f]
        starts = [sum(len(f) for f in pm["faces"][:j]) for j in range(len(pm["faces"]))]
        uvs = [x for k in (k for f in puv["face_indices"] for k in f) for x in puv["coords"][k]]
        basis = array.array("d", flat)
        co = list(flat)  # importer.key_coordinates before plan item 29.2, without numpy
        for i, dx, dy, dz in plain["morphs"][0]["deltas"]:
            co[3 * i], co[3 * i + 1], co[3 * i + 2] = (basis[3 * i] + dx * s, basis[3 * i + 1] + -(dz * s),
                                                      basis[3 * i + 2] + dy * s)
        for src, p in ((m, rec), (pm, plain)):  # a Buffer or the lists: the same buffers
            out = arrays.blender_points(src["vertices"])
            self.assertEqual((out.typecode, out.tobytes()), ("f", array.array("f", flat).tobytes()))
            self.assertEqual(arrays.blender_points(src["vertices"], double=True).tobytes(), basis.tobytes())
            vertex_index, loop_start = arrays.loops(src["faces"])
            self.assertEqual((vertex_index.typecode, list(vertex_index), loop_start.typecode, list(loop_start)),
                             ("I", corners, "I", starts))
            uv_out = arrays.uv_loops(src["uv_sets"][0]["coords"], src["uv_sets"][0]["face_indices"])
            self.assertEqual(uv_out.tobytes(), array.array("f", uvs).tobytes())
            self.assertEqual(arrays.face_values(src["face_group_indices"], "i"), array.array("i", pm["face_group_indices"]))
            self.assertEqual(arrays.face_values(src["face_materials"], "I"), array.array("I", pm["face_materials"]))
            for b in (basis, list(basis)):
                key = arrays.key_coordinates(b, p["morphs"][0]["deltas"])
                self.assertEqual((key.typecode, key.tobytes()), ("f", array.array("f", co).tobytes()))
        # the importer hands topology_fingerprint the mesh's faces as a Buffer (plan item 29.3)
        self.assertEqual(dson.topology_fingerprint(m["vertex_count"], m["faces"]),
                         dson.topology_fingerprint(pm["vertex_count"], pm["faces"]))
        with self.assertRaises(ValueError):
            arrays.face_values([1], "q")
        with self.assertRaises(OverflowError):
            arrays.face_values([2 ** 31], "i")
        with self.assertRaisesRegex(IndexError, "index 9 is out of bounds for axis 0 with size 2"):
            arrays.key_coordinates([0.0] * 6, [[9, 1.0, 0.0, 0.0]])
        with self.assertRaises(IndexError):
            arrays.uv_loops([[0.0, 0.0]], [[0, 1]])

    def test_hd(self):
        out = hd.to_blender([1.0, 2.0, 3.0, 4.0, 5.0, 6.0], [1, 0])
        self.assertEqual((out.typecode, list(out)), ("f", list(array.array("f", [0.04, -0.06, 0.05, 0.01, -0.03, 0.02]))))
        with self.assertRaises(IndexError):
            hd.to_blender([1.0, 2.0, 3.0], [5])
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            with self.assertRaises(FileNotFoundError) as cm:
                hd.read(d, {"hd": {"file": "hd/x.bin", "vertex_count": 2}})
            self.assertEqual(os.path.normcase(cm.exception.filename), os.path.normcase(os.path.join(d, "hd", "x.bin")))

    def test_pose(self):
        self.assertIs(type(pose.IDENTITY[0]), tuple)
        fig = synth.cube_figure()
        world = pose.world_matrices(fig["skeleton"], fig["pose"])
        self.assertEqual(list(world), [b["name"] for b in fig["skeleton"]])
        self.assertEqual((type(world["upper"]), type(world["upper"][0])), (list, list))
        # an object_matrix of None is the identity (the Python module failed on it; nothing passed it)
        self.assertEqual(pose.world_matrices(fig["skeleton"], fig["pose"], None), world)
        got = pose.channels_from_world(fig["skeleton"], world)
        self.assertEqual(list(got["upper"]), ["rotation", "translation", "scale", "general_scale"])
        self.assertEqual(got["upper"]["general_scale"], 1.0)
        self.assertIs(type(pose.translation((1, 2, 3))[0][3]), int)
        self.assertIs(type(pose.mat_inverse(pose.IDENTITY)[0][0]), float)
        with self.assertRaisesRegex(ValueError, "singular"):
            pose.mat_inverse([[0] * 4] * 4)
        # `values` is read with values[cid]: its own exception comes through
        fig = synth.cube_figure(sliders=True)
        with self.assertRaises(KeyError):
            pose.current_centers(fig["skeleton"], fig["driven_pivots"], {})

    def test_camera(self):
        manifest, objects = synth.cube_figure_package()
        manifest, objects = synth.add_cube_cameras(manifest, objects)
        cam = manifest["cameras"][0]
        self.assertIs(type(camera.frame_values(cam)), tuple)
        settings = camera.blender_settings(cam)
        m = camera.blender_matrix(cam["world_matrix"])
        self.assertEqual((type(settings), type(m), type(m[0])), (dict, list, list))
        rec, problems = camera.daz_camera(settings, m, cam["render_size"])
        self.assertEqual((type(rec), problems), (dict, []))
        self.assertIs(type(camera.project(cam, (0.0, 10.0, 0.0))), tuple)
        eye = [r[3] for r in cam["world_matrix"][:3]]
        self.assertIsNone(camera.project(cam, [2 * eye[0], 2 * eye[1] - 10.0, 2 * eye[2]]))  # behind the camera

    def test_sliders(self):
        fig = synth.cube_figure(sliders=True)
        before = copy.deepcopy(fig["pose"])
        got, changed = sliders.own_pose(fig["pose"], fig, {"CubeFigure:Smile": 0.5})
        self.assertEqual((type(got), type(changed)), (list, int))
        self.assertIsNot(got[0], fig["pose"][0])
        self.assertEqual(fig["pose"], before)  # new dicts: the pose given is left as it was
        off = sliders.channel_offsets(fig["offset_channels"], synth.cube_slider_values())
        self.assertIs(type(off[("upper", "rotation")]), list)
        with self.assertRaises(KeyError):  # `values` is read with values[cid]
            sliders.channel_offsets(fig["offset_channels"], {})
        bones = [{"name": "a", "parent": None, "inherits_scale": True}]
        self.assertEqual(sliders.scale_helpers(bones, [{"bone": "a", "control": "s"}]), {"a": (["s"], [])})
        self.assertEqual(sliders.scale_values({"controls": [], "scale_channels": []}), {})
        self.assertIs(type(sliders.own_scale({"scale": [1, 1, 1], "general_scale": 1.0}, (2.0, 1.0))["scale"]), list)

    def test_dson(self):
        g9 = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1"
        self.assertEqual(dson.compute_deltas([(0, 0, 0)], [(0, 1, 0)]), [[0, 0, 1, 0]])
        self.assertIs(type(dson.compute_deltas([(0, 0, 0)], [(0, 1, 0)])[0]), list)
        with self.assertRaises(dson.MorphMismatch):
            dson.compute_deltas([], [(0, 1, 0)])
        # a None given is not the default: the Python module told them apart
        with self.assertRaisesRegex(dson.DsonError, "folder name None"):
            dson.morph_asset_location("C:/c", g9, "Ok", author=None)
        for call in (lambda: dson.uber_channels(specular=None), lambda: dson.compute_deltas([], [], threshold=None)):
            with self.assertRaises(TypeError):
                call()
        self.assertEqual(dson.uber_channels(base_color=(1, 0, 0, 1))["diffuse"]["value"], [1.0, 0.0, 0.0])
        self.assertIs(type(dson.split_faces([[0, 1, 2]])), tuple)
        with tempfile.TemporaryDirectory(prefix="ferry-core-") as d:
            path = pathlib.Path(d) / "sub" / "x.duf"
            dson.write_dson(path, {"a": [1, 2.5, "é"]}, compress=1)  # a path object; any true value compresses
            self.assertEqual(path.read_bytes()[:2], b"\x1f\x8b")
            self.assertEqual(dson.read_dson(path), {"a": [1, 2.5, "é"]})
            with self.assertRaises(FileNotFoundError):
                dson.read_dson(os.path.join(d, "missing.duf"))
            path.write_bytes(b'{"a": 1,}')
            with self.assertRaises(ValueError):
                dson.read_dson(path)

    def test_arkit(self):
        controls = [{"id": "Genesis9:facs_bs_JawOpen", "min": 0.0, "max": 1.0, "clamped": True, "slider": True}]
        self.assertEqual(arkit.layer(controls, "Genesis9")["names"], ["jawOpen"])
        saved = arkit.TABLES["Genesis9"]
        try:  # layer's default table is the figure's in the module's TABLES when it is called
            arkit.TABLES["Genesis9"] = {"jawOpen": (("facs_bs_Other", 1.0),)}
            lay = arkit.layer(controls, "Genesis9")
            self.assertEqual((lay["names"], lay["missing"], len(lay["none"])), ([], ["jawOpen"], 51))
            self.assertIs(lay["approximate"], False)
            self.assertIs(arkit.layer(controls, "Genesis8Male")["approximate"], True)
        finally:
            arkit.TABLES["Genesis9"] = saved
        self.assertEqual({k: len(v) for k, v in arkit.TABLES.items()},
                         {"Genesis9": 52, "Genesis8_1": 52, "Genesis8": 51, "Genesis3": 50})
        with self.assertRaisesRegex(AttributeError, "'list' object has no attribute 'get'"):
            arkit.layer([["jawOpen"]], "Genesis9")
        jaw = {"id": "J", "min": 0, "max": 1, "clamped": True, "terms": [["jawOpen", 1.0]]}
        self.assertIs(type(arkit.own_value(0.5, jaw, {"jawOpen": 1.0})), int)
        self.assertIs(arkit.own_value(0.5, dict(jaw, max=True), {"jawOpen": 1.0}), True)  # the bound that wins, as given
        self.assertIs(arkit.own_values({"J": 0.5}, [dict(jaw, max=True)], {"jawOpen": 1.0})["J"], True)
        with self.assertRaisesRegex(TypeError, "can't multiply sequence"):
            arkit.own_value(0.0, dict(jaw, terms=[["jawOpen", "1"]]), {})

    def test_facecap(self):
        values, head = synth.capture_curves(3)
        cap = facecap.read_capture(synth.llf_csv(values, head)[0])
        swapped = facecap.swap_sides(cap)
        self.assertIs(swapped["names"]["eyeBlinkRight"], cap["names"]["eyeBlinkLeft"])  # the same lists, moved
        self.assertEqual((swapped["times"], swapped["format"]), (cap["times"], cap["format"]))
        self.assertIn("eyeBlinkLeft", cap["names"])  # the capture given is left as it was
        cal = facecap.calibrate(cap, 1)
        self.assertEqual(set(cal["names"]), set(cap["names"]))
        with self.assertRaisesRegex(ValueError, "neutral row 4 is not in the file"):
            facecap.calibrate(cap, 3)
        with self.assertRaises(csv.Error):  # read with Python's csv module's rules: its error
            facecap.read_capture("Timecode,BlendShapeCount,EyeBlinkLeft\n" + "x" * 131073 + "\n")
        with self.assertRaisesRegex(TypeError, "bad operand type for unary -: 'str'"):
            facecap.llf_rotation("1", 0.0, 0.0)
        self.assertIs(type(facecap.llf_rotation(0, 0, 0)), list)

    def test_ifacialmocap(self):
        values, head = synth.capture_curves(2)
        data, sent = synth.ifacialmocap_frame(values, 0, head)
        self.assertIs(type(data), bytes)
        self.assertEqual(ifacialmocap.parse_frame(data)["names"], sent)  # bytes, as a socket gives them
        self.assertEqual(ifacialmocap.parse_frame(bytearray(b"jawOpen&40"))["names"], {"jawOpen": 0.4})
        empty = ifacialmocap.parse_frame(b"\xff\xfe|||")  # not UTF-8: replaced, not refused
        self.assertEqual((empty["names"], empty["head"]), ({}, None))

    def test_animation(self):
        manifest, objects = synth.cube_figure_package(sliders=True, graft=True, animated=True)
        fig, cap = objects["CubeFigure"], objects["CubeCap"]
        chains = {"CubeFigure": [fig], "CubeCap": [cap, fig]}
        count = manifest["timeline"]["frame_count"]
        keys = animation.figure_keys([fig, cap], chains, count)
        self.assertIs(type(keys["driven"]), set)
        self.assertIn(("tip", "rotation", "x"), keys["driven"])
        self.assertIs(type(keys["bones"][("upper", "rotation")]), list)

        class Missing(dict):
            def __getitem__(self, k):
                raise LookupError(f"no chain {k}")

        with self.assertRaisesRegex(LookupError, "no chain CubeFigure"):  # `chains` is read with chains[id]
            animation.figure_keys([fig, cap], Missing(), count)

    def test_material(self):
        M = material
        # the channel classes: built as the Python ones were, equal by type and fields, unhashable
        v = M.Value([1, "0.5", True])
        self.assertEqual(v.v, (1.0, 0.5, 1.0))
        self.assertIs(type(M.Value(2).v), float)
        t = M.Texture("C:/t/a.png", 1)
        self.assertIs(t.data, True)
        p = M.Product((t, v))
        self.assertIs(type(p.factors), list)
        self.assertEqual(M.Sum("ab").terms, ["a", "b"])
        self.assertEqual(M.Mix(t, v, v), M.Mix(M.Texture("C:/t/a.png", True), M.Value((1, 0.5, 1)), v))
        self.assertNotEqual(M.Value(0.5), 0.5)
        self.assertNotEqual(M.OneMinus(t), M.Mono(t, "max"))
        self.assertNotEqual(M.Mono(t, "max"), M.Mono(t, "average"))
        with self.assertRaisesRegex(TypeError, "unhashable type"):  # 'dbb_format.material.Value' (was 'Value')
            hash(v)
        self.assertEqual(type(v).__name__, "Value")
        self.assertEqual(M.Value.__module__, "dbb_format.material")
        # trees go to the crate and back: images and anything that is no channel come back as the same objects
        marker = object()
        tex = M.Texture(marker, False)
        self.assertIs(M._one_minus(tex).x.path, marker)
        self.assertIs(M._times(M.Value(1.0), marker), marker)
        self.assertIsNone(M.constant(marker))
        self.assertIs(type(M._mono(M.Value((0.2, 0.4)), "max")), M.Value)
        with self.assertRaisesRegex(TypeError, "Mono.mode must be a str"):
            M.constant(M.Mono(M.Value(0.5), 3))
        deep = M.Value(0.5)
        for _ in range(500):
            deep = M.OneMinus(deep)
        with self.assertRaises(RecursionError):
            M.constant(deep)
        self.assertEqual(M.describe({"family": 1, "surface": None}), "1/None")
        # recipe: the old dict, resolve called with each true image, what it gives kept (a false answer: no map)
        img = object()
        seen = []

        def resolve(path):
            seen.append(path)
            return img if path == "a.png" else ""

        rec = {"shader": "Iray Uber", "properties": {
            "Base Color": {"value": [1, 1, 1], "image": "a.png"}, "Normal Map": {"value": 1.0, "image": "n.png"},
            "Emission Color": {"value": [1, 1, 1], "image": None}, "Luminance Units": {"value": "W", "image": None}}}
        r = M.recipe(rec, resolve)
        self.assertEqual(list(r), ["family", "surface", "inputs", "specular", "normal", "bump", "uv", "thin_glass",
                                   "thin_walled", "hair", "warnings", "transparent", "emission_per_area"])
        self.assertEqual(seen, ["a.png", "n.png"])
        self.assertIs(r["inputs"]["Base Color"].path, img)
        self.assertIsNone(r["normal"])
        self.assertEqual(r["uv"], {"set": None, "tiles": (1.0, 1.0), "offset": (0.0, 0.0)})
        self.assertIs(type(r["uv"]["tiles"]), tuple)
        self.assertNotIn("emission_per_area", M.recipe({"shader": "Iray Uber"}))
        self.assertEqual(M.recipe(rec)["inputs"]["Base Color"], M.Texture("a.png", False))  # default: the path itself

        class Gone(LookupError):
            pass

        def boom(path):
            raise Gone(path)

        with self.assertRaises(Gone):  # resolve's own error comes out
            M.recipe(rec, boom)
        with self.assertRaisesRegex(TypeError, "string indices must be integers"):
            M.recipe({"shader": "PBRSkin", "properties": {"Diffuse Enable": "on"}})

    def test_bake(self):
        """What bake.py puts into its report: Python numbers, the range an int from 1 m on, and PNG bytes."""
        square = array.array("f", [0, 0, 0, 1, 0, 0, 1, 1, 0, 0, 1, 0])
        quad, uv, material = array.array("i", range(4)), array.array("f", [0, 0, 1, 0, 1, 1, 0, 1]), array.array("i", [2])
        for z, limit in ((1.5, 151), (0.5, 50.1)):
            lifted = array.array("f", [0, 0, z, 1, 0, z, 1, 1, z, 0, 1, z])
            max_cm, tangential_cm, maps, no_area = bake.displacement(lifted, square, quad, uv, material, 4)
            self.assertEqual((max_cm, tangential_cm, no_area), (100 * z, 0.0, []))
            [(index, limit_cm, peak, pixels, data)] = maps
            self.assertEqual((index, limit_cm, type(limit_cm), peak, pixels), (2, limit, type(limit), 100 * z, 16))
            self.assertEqual((type(data), data[:8]), (bytes, b"\x89PNG\r\n\x1a\n"))
        # any shape in C order, read-only too, as numpy's arrays come
        rows = memoryview(bytes(lifted)).cast("f", (4, 3))
        self.assertEqual(bake.displacement(rows, square, quad, uv, material, 4)[2], maps)
        self.assertEqual(bake.displacement(lifted, square, quad, array.array("f", [0] * 8), material, 4)[2:], ([], [2]))
        for wrong in (array.array("d", lifted), list(lifted)):  # numbers of another size, no buffer
            with self.assertRaises((BufferError, TypeError)):
                bake.displacement(wrong, square, quad, uv, material, 4)
        with self.assertRaises(IndexError):
            bake.displacement(lifted, square, array.array("i", [0, 1, 2, 4]), uv, material, 4)

    def test_calls(self):
        """The errors are ValueErrors, which ai/edit.py and ai/transfer.py turn into the tools' own; what export_kind
        refuses is in test_blender_ext.py (test_export_cameras)."""
        self.assertEqual(calls.split_path("a[0].b[2]"), ("a[0]", "b", 2))
        self.assertEqual(calls.split_path("hide_render"), ("", "hide_render", None))
        self.assertEqual(calls.export_kind({"figure": "G9", "content_dir": "C:/L"}, (), (), (), ()), "clothing")
        with self.assertRaisesRegex(ValueError, "does not end in a property name"):
            calls.split_path('["x"]')
        self.assertEqual(calls.own_property('["Smile \\"A\\""]'), 'Smile "A"')  # rule B23
        self.assertIsNone(calls.own_property('data["Smile"]'))
        with self.assertRaisesRegex(ValueError, "give content_dir"):
            calls.export_kind({}, (), (), (), ())

    def test_mailbox(self):
        # what the Python layer adds to crates/mailbox/tests/packages.rs: the arguments and results as Python values,
        # and the errors link.py catches
        M = mailbox
        blender = {"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.0.0-test"}
        daz = {"app": "DAZ Studio", "app_version": "6.26", "plugin_version": "0.0.1-test"}
        root = tempfile.mkdtemp(prefix="dbb-core-mailbox-")
        self.addCleanup(shutil.rmtree, root, True)
        self.assertEqual(M.ENVS, ("ROPEWAY_MAILBOX", "DBMCP_MAILBOX", "DBB_MAILBOX"))
        for name in M.ENVS:
            self.assertEqual(os.path.normcase(M.default_root({name: root})), os.path.normcase(root))
        self.assertEqual(os.path.normcase(M.default_root({"ROPEWAY_MAILBOX": root, "DBB_MAILBOX": "elsewhere"})),
                         os.path.normcase(root))
        home = os.environ["USERPROFILE" if sys.platform == "win32" else "HOME"]
        self.assertEqual(M.default_root({"ROPEWAY_MAILBOX": ""}), os.path.join(home, ".ropeway", "mailbox"))
        with self.assertRaisesRegex(ValueError, r"app must be one of \('daz', 'blender'\), not \"maya\""):
            M.inbox_path(root, "maya")
        with self.assertRaisesRegex(ValueError, "not a request id: "):
            M.request_path(root, "daz", "../x")

        self.assertEqual(M.listeners(root, "daz"), [])
        took, answer = [], (True, "加载了 é", ["w 1"])

        def bring_in(request):
            took.append(request)
            self.assertTrue(M.is_claimed(root, "daz", request["id"]))
            self.assertEqual(M.pending(root, "daz"), [])
            self.assertIsNone(M.read_reply(root, request["id"]))
            return answer

        end = M.Listener(root, "daz", daz, importer=bring_in, pid=4242)
        self.assertIsNone(end.start())
        found = M.listeners(root, "daz")
        self.assertEqual([(p["pid"], p["program"], p["actions"]) for p in found], [(4242, daz, ["import_package"])])
        self.assertEqual((M.other_versions(found, "0.0.0-test"), M.other_versions(found, "0.0.1-test")),
                         (["0.0.1-test"], []))
        self.assertEqual(end.tick(), 0)

        req = M.send_request(root, "daz", root, blender, {"subdivision": False, "name": "é中"})
        self.assertRegex(req["id"], r"^\d{8}T\d{6}-[0-9a-f]{12}$")
        self.assertEqual(req["options"], {"subdivision": False, "name": "é中"})
        self.assertEqual(req["manifest"], root.replace("\\", "/") + "/manifest.json")
        self.assertEqual(M.pending(root, "daz"), [M.request_path(root, "daz", req["id"])])
        self.assertEqual(M.read_message(M.pending(root, "daz")[0], "Request"), req)
        self.assertFalse(M.is_claimed(root, "daz", req["id"]))
        self.assertEqual((end.tick(), took), (1, [req]))
        self.assertEqual(os.listdir(M.inbox_path(root, "daz")), [])
        reply = M.read_reply(root, req["id"], remove=False)
        self.assertEqual((reply["id"], reply["ok"], reply["warnings"], reply["program"], M.reply_text(reply)),
                         (req["id"], True, ["w 1"], daz, "加载了 é"))
        self.assertEqual(M.read_reply(root, req["id"]), reply)
        self.assertIsNone(M.read_reply(root, req["id"]))
        answer = (False, "why not", [])
        req = M.send_request(root, "daz", root, blender)
        self.assertEqual((req["options"], end.tick(), took[1]["id"]), ({}, 1, req["id"]))
        reply = M.read_reply(root, req["id"])
        self.assertEqual((reply["ok"], reply["warnings"], M.reply_text(reply)), (False, [], "why not"))
        end.stop()
        self.assertEqual(M.listeners(root, "daz", clean=False), [])

        afile = os.path.join(root, "a file")
        with open(afile, "w"):
            pass
        with self.assertRaises(M.MailboxError):  # listen.py's start catches MailboxError
            M.Listener(afile, "blender", blender, importer=bring_in).start()
        with self.assertRaisesRegex(M.MailboxError, "program"):  # a presence that is not one is never written
            M.Listener(root, "blender", {"app": 1}, importer=bring_in).start()
        with self.assertRaisesRegex(M.MailboxError, r"gone\.json"):
            M.read_message(os.path.join(root, "gone.json"), "Reply")


if __name__ == "__main__":
    unittest.main()
