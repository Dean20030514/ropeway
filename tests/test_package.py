# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Reading and writing package folders."""

import json
import os
import tempfile
import unittest

import _support
from dbb_format import package, strands, synth
from dbb_format.package import PackageError


class PackageTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self._tmp.name, "pkg")

    def tearDown(self):
        self._tmp.cleanup()

    def write_sample(self):
        manifest, objects = synth.cube_figure_package()
        package.write_package(self.dir, manifest, objects)
        return manifest, objects

    def test_round_trip(self):
        manifest, objects = self.write_sample()
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "objects"))),
                         ["CubeFigure.bin", "CubeFigure.json", "Hat.bin", "Hat.json"])
        pkg = package.read_package(self.dir, strict=True)
        self.assertEqual(pkg.manifest, manifest)
        self.assertEqual(pkg.objects, objects)
        self.assertEqual([o["id"] for o in pkg.object_list()], ["CubeFigure", "Hat"])

    def test_stick_person_packages(self):
        """The generated Genesis 9 stand-in of plan item 14.1: the person, the person with its shirt, the shirt alone."""
        for i, (manifest, objects) in enumerate((synth.person_package(), synth.person_package(shirt=True),
                                                 synth.person_shirt_alone_package())):
            folder = os.path.join(self._tmp.name, f"person{i}")
            package.write_package(folder, manifest, objects)
            self.assertEqual(package.read_package(folder, strict=True).objects, objects)
        names = {b["name"] for b in synth.person_figure()["skeleton"]}
        self.assertEqual(len(names), 63)
        self.assertLessEqual({"hip", "pelvis", "head", "l_pinky3", "r_thumb3", "r_toes"}, names)
        shirt = synth.person_shirt()
        self.assertEqual({b["name"] for b in shirt["skeleton"]} - names, {"l_cuff"})

    def test_pose_update_packages(self):
        """Plan item 14.2: pose updates of a posed cube figure, of an animated one and of the person with its shirt
        are written, read back strictly and carry no geometry."""
        samples = (synth.pose_update_package(*synth.cube_posed_package(12)),
                   synth.pose_update_package(*synth.cube_figure_package(sliders=True, animated=True, shirt=True)),
                   synth.pose_update_package(*synth.person_package(shirt=True, rotations={"l_forearm": [0, 0, 40]})))
        for i, (manifest, objects) in enumerate(samples):
            folder = os.path.join(self._tmp.name, f"update{i}")
            package.write_package(folder, manifest, objects)
            pkg = package.read_package(folder, strict=True)
            self.assertEqual(pkg.objects, objects)
            self.assertEqual(sorted(objects), sorted(o for o in objects if objects[o]["type"] == "figure"))
            for o in objects.values():
                self.assertEqual((o["update"], o["mesh"]["vertex_count"], o["materials"], o["morphs"]),
                                 ("pose", 0, [], []))
                self.assertEqual(o["update_of"] is None, o["conform_target"] is not None)
        self.assertEqual(sorted(samples[0][1]), ["CubeFigure", "CubeShirt"])
        self.assertIsNotNone(samples[1][0].get("timeline"))
        self.assertIsNone(samples[0][0].get("timeline"))

    def test_slider_update_packages(self):
        """Plan item 14.3: slider updates of the cube figure and its shirt are written, read back strictly and carry
        the expression morphs and controls of the sliders they add, no geometry."""
        fam = synth.cube_slider_family()
        for groups in ([synth.FACE], [synth.EXPRESSIONS], [synth.FACE, synth.EXPRESSIONS]):
            manifest, objects = synth.slider_update_package(fam, groups)
            folder = os.path.join(self._tmp.name, "sliders-" + "-".join(g.rsplit("/", 1)[1] for g in groups))
            package.write_package(folder, manifest, objects)
            self.assertEqual(package.read_package(folder, strict=True).objects, objects)
            fig, shirt = objects["CubeFigure"], objects["CubeShirt"]
            self.assertEqual({c["group"] for c in fig["controls"] if c["slider"]}, set(groups))
            for o in (fig, shirt):
                self.assertEqual((o["update"], o["mesh"]["vertex_count"], o["materials"], o["skin"]["weights"]),
                                 ("sliders", 0, [], {}))
                self.assertEqual(o["source"]["vertex_count"], fam[o["id"]]["mesh"]["vertex_count"])
                self.assertEqual({m["kind"] for m in o["morphs"]}, {"expression"})
            self.assertEqual([m["name"] for m in shirt["morphs"]], ["Grin"])
        # with only the Face sliders the Expressions slider is a constant the Face formulas read
        objects = synth.slider_update_package(fam, [synth.FACE])[1]
        happy = next(c for c in objects["CubeFigure"]["controls"] if c["id"] == "CubeFigure:Happy")
        self.assertEqual((happy["slider"], happy["inputs"], happy["value"]), (False, [], 0.0))
        self.assertEqual([d["control"] for d in objects["CubeFigure"]["offset_channels"]], ["upper:ZRotate"])
        # a split needs the sliders left out at 0: Daz would build them into the rest shape
        with self.assertRaises(ValueError):
            synth.slider_split(synth.cube_slider_family(own={"CubeFigure:Happy": 0.25, "CubeFigure:Smile": 0.0}),
                               [synth.FACE])

    def test_files_are_utf8_json_without_bom_and_lf(self):
        self.write_sample()
        with open(os.path.join(self.dir, "manifest.json"), "rb") as f:
            raw = f.read()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r\n", raw)
        json.loads(raw.decode("utf-8"))

    def test_non_ascii_text_is_escaped(self):
        manifest, objects = synth.cube_figure_package()
        label = "帽子 Hüt 🎩"
        objects["Hat"]["label"] = label
        package.write_package(self.dir, manifest, objects)
        with open(os.path.join(self.dir, "objects", "Hat.json"), "rb") as f:
            raw = f.read()
        self.assertTrue(raw.isascii(), "a writer must escape non-ASCII text")
        self.assertIn(b"\\u5e3d", raw)
        self.assertEqual(package.read_package(self.dir).objects["Hat"]["label"], label)

    def test_reader_accepts_raw_utf8(self):
        self.write_sample()
        path = os.path.join(self.dir, "objects", "Hat.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["label"] = "帽子"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        self.assertEqual(package.read_package(self.dir).objects["Hat"]["label"], "帽子")

    def test_unknown_fields_allowed_unless_strict(self):
        self.write_sample()
        path = os.path.join(self.dir, "objects", "Hat.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["future_field"] = {"x": 1}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        package.read_package(self.dir)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir, strict=True)
        self.assertIn("future_field", str(cm.exception))

    def test_nan_rejected_on_read(self):
        self.write_sample()
        path = os.path.join(self.dir, "objects", "Hat.json")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('"world_matrix":[[1.0,', text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace('"world_matrix":[[1.0,', '"world_matrix":[[NaN,', 1))
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("NaN", str(cm.exception))

    def test_bom_rejected(self):
        self.write_sample()
        path = os.path.join(self.dir, "manifest.json")
        with open(path, "rb") as f:
            raw = f.read()
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + raw)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("byte order mark", str(cm.exception))

    def test_incompatible_version_message(self):
        self.write_sample()
        path = os.path.join(self.dir, "manifest.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["format_version"] = "0.8"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("'0.8' cannot be read", str(cm.exception))

    def test_not_a_package(self):
        os.makedirs(self.dir)
        with open(os.path.join(self.dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump({"hello": 1}, f)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("not an exchange package", str(cm.exception))

    def test_missing_object_file(self):
        self.write_sample()
        os.remove(os.path.join(self.dir, "objects", "Hat.json"))
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("objects/Hat.json is missing", str(cm.exception))

    def test_invalid_package_is_not_written(self):
        manifest, objects = synth.cube_figure_package()
        objects["CubeFigure"]["mesh"]["vertices"].pop()
        with self.assertRaises(PackageError) as cm:
            package.write_package(self.dir, manifest, objects)
        self.assertIn("vertex_count", str(cm.exception))
        self.assertFalse(os.path.exists(self.dir))

    def test_objects_not_in_manifest_are_refused(self):
        manifest, objects = synth.cube_figure_package()
        extra = synth.box_prop()
        extra["id"] = "Extra"
        objects["Extra"] = extra
        with self.assertRaises(PackageError) as cm:
            package.write_package(self.dir, manifest, objects)
        self.assertIn("not listed in the manifest", str(cm.exception))

    def test_nan_refused_on_write(self):
        manifest, objects = synth.cube_figure_package()
        objects["CubeFigure"]["morphs"][0]["value"] = float("inf")
        with self.assertRaises(PackageError):
            package.write_package(self.dir, manifest, objects)

    def test_new_manifest_entries(self):
        manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26", "0.1.0", objects=[synth.box_prop()])
        self.assertEqual(manifest["objects"], [{"id": "Hat", "type": "prop", "file": "objects/Hat.json", "label": "Hat"}])
        self.assertRegex(manifest["created"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")


class StrandsPackageTest(unittest.TestCase):
    """A package's strand file (format/SPEC.md "Strands"; moved here from test_strands.py when dbb_format.strands moved
    to Rust, plan item 29.1)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name
        self.manifest, self.objects = synth.cube_figure_package(hair=True)
        package.write_package(self.dir, self.manifest, self.objects)

    def test_read_back(self):
        synth.write_cube_hair(self.dir, self.objects)
        pkg = package.read_package(self.dir, strict=True)
        counts, materials, points = strands.read(self.dir, pkg.objects["CubeHair"])
        self.assertEqual(len(counts), pkg.objects["CubeHair"]["strands"]["strand_count"])
        self.assertEqual(len(points), 3 * pkg.objects["CubeHair"]["strands"]["point_count"])

    def test_missing_or_truncated_file(self):
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("strands/CubeHair.bin is missing", str(cm.exception))
        path = synth.write_cube_hair(self.dir, self.objects)
        with open(path, "r+b") as f:
            f.truncate(os.path.getsize(path) - 4)
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir)
        self.assertIn("expected", str(cm.exception))

    def test_reader_checks_contents(self):
        synth.write_cube_hair(self.dir, self.objects)
        obj = dict(self.objects["CubeHair"], materials=self.objects["CubeHair"]["materials"][:1])
        with self.assertRaises(strands.StrandsError):
            strands.read(self.dir, obj)  # material 1 out of range with one material


if __name__ == "__main__":
    unittest.main()
