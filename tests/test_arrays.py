# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Array files: the large arrays of an Object in objects/<id>.bin (format/SPEC.md "Array files"; plan item 15.3)."""

import array
import copy
import json
import os
import struct
import tempfile
import unittest

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import arrays, package, synth
from dbb_format.package import PackageError


def stored(obj):
    """`obj` as a reader gets it back from an array file."""
    rec, data = arrays.encode(obj)
    errors = []
    out = arrays.decode(copy.deepcopy(rec), data, "x", errors)
    assert not errors, errors
    return out


def f32(x):
    return array.array("f", [x])[0]


class RoundTripTest(unittest.TestCase):
    def test_synth_objects_are_stored_exactly(self):
        """Synthetic data uses float32 values where the file stores float32, so tests compare it with what they read."""
        samples = (synth.cube_figure_package(graft=True, shell=True, hair=True, sliders=True, animated=True,
                                             shirt=True),
                   synth.person_package(shirt=True), synth.cube_shirt_alone_package(),
                   synth.pose_update_package(*synth.cube_posed_package(12)),
                   synth.slider_update_package(synth.cube_slider_family(), [synth.FACE, synth.EXPRESSIONS]))
        for manifest, objects in samples:
            for oid, obj in objects.items():
                self.assertEqual(stored(obj), obj, oid)

    def test_values_and_shapes(self):
        _, objects = synth.cube_figure_package()
        obj = copy.deepcopy(objects["CubeFigure"])
        mesh = obj["mesh"]
        mesh["vertices"][0] = [0.1, 1 / 3, -2e-7]  # float64 kept as they are
        mesh["faces"][0] = mesh["faces"][0][:3]  # a triangle among quads
        mesh["uv_sets"][0]["face_indices"][0] = mesh["uv_sets"][0]["face_indices"][0][:3]
        mesh["uv_sets"][0]["coords"][1] = [0.1, 0.7]
        bone = next(iter(obj["skin"]["weights"]))
        obj["skin"]["weights"][bone][0][1] = 0.3
        obj["morphs"][0]["deltas"][0][1:] = [0.1, -1e-3, 2.5]
        obj["morphs"].append(dict(obj["morphs"][0], name="Empty", deltas=[]))
        out = stored(obj)
        self.assertEqual(out["mesh"]["vertices"][0], [0.1, 1 / 3, -2e-7])
        self.assertEqual([len(f) for f in out["mesh"]["faces"]], [len(f) for f in mesh["faces"]])
        self.assertEqual(out["mesh"]["faces"], mesh["faces"])
        self.assertEqual(out["mesh"]["uv_sets"][0]["face_indices"], mesh["uv_sets"][0]["face_indices"])
        self.assertEqual(out["mesh"]["uv_sets"][0]["coords"][1], [f32(0.1), f32(0.7)])
        self.assertEqual(out["skin"]["weights"][bone][0][1], f32(0.3))
        self.assertEqual(out["morphs"][0]["deltas"][0], [obj["morphs"][0]["deltas"][0][0], f32(0.1), f32(-1e-3), 2.5])
        self.assertEqual(out["morphs"][-1]["deltas"], [])
        self.assertIs(type(out["mesh"]["faces"][0][0]), int)
        self.assertIs(type(out["morphs"][0]["deltas"][0][0]), int)
        self.assertIs(type(out["mesh"]["vertices"][0][0]), float)

    def test_layout(self):
        """The bytes are what format/SPEC.md "Array files" says (the Daz writer is read by the same reader)."""
        obj = {"mesh": {"vertices": [[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], "faces": [[0, 1, 0], [1, 0, 1, 0]],
                        "face_group_indices": [0, 7], "face_materials": [1, 2],
                        "uv_sets": [{"name": "UV", "coords": [[0.5, 0.25]], "face_indices": [[0, 0, 0], [0, 0, 0, 0]]}]},
               "skin": {"method": "linear", "weights": {"b": [[1, 0.5]]}},
               "morphs": [{"name": "M", "deltas": [[1, 0.5, -1.0, 2.0]]}]}
        rec, data = arrays.encode(obj)
        mesh = rec["mesh"]
        self.assertEqual(mesh["vertices"], {"offset": 0, "count": 2})
        self.assertEqual(struct.unpack_from("<6d", data, 0), (1.0, 2.0, 3.0, 4.0, 5.0, 6.0))
        self.assertEqual(mesh["faces"], {"offset": 48, "count": 2})
        self.assertEqual(struct.unpack_from("<2I7I", data, 48), (3, 4, 0, 1, 0, 1, 0, 1, 0))
        self.assertEqual(struct.unpack_from("<2I", data, mesh["face_group_indices"]["offset"]), (0, 7))
        self.assertEqual(struct.unpack_from("<2I", data, mesh["face_materials"]["offset"]), (1, 2))
        uv = mesh["uv_sets"][0]
        self.assertEqual(uv["coords"]["count"], 1)
        self.assertEqual(struct.unpack_from("<2f", data, uv["coords"]["offset"]), (0.5, 0.25))
        self.assertEqual(uv["face_indices"]["count"], 2)
        self.assertEqual(struct.unpack_from("<7I", data, uv["face_indices"]["offset"]), (0,) * 7)
        w = rec["skin"]["weights"]["b"]
        self.assertEqual((w["count"], struct.unpack_from("<If", data, w["offset"])), (1, (1, 0.5)))
        d = rec["morphs"][0]["deltas"]
        self.assertEqual((d["count"], struct.unpack_from("<I3f", data, d["offset"])), (1, (1, 0.5, -1.0, 2.0)))
        self.assertEqual(len(data), d["offset"] + 16)
        # every Block starts at a multiple of 4 and the vertices at a multiple of 8, wherever they are
        blocks = [mesh["faces"], mesh["face_group_indices"], mesh["face_materials"], uv["coords"],
                  uv["face_indices"], w, d]
        self.assertTrue(all(b["offset"] % 4 == 0 for b in blocks))
        self.assertEqual(json.loads(json.dumps(rec)), rec)


class ReadTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self._tmp.name, "pkg")
        self.manifest, self.objects = synth.cube_figure_package()
        package.write_package(self.dir, self.manifest, self.objects)
        self.json = os.path.join(self.dir, "objects", "CubeFigure.json")
        self.bin = os.path.join(self.dir, "objects", "CubeFigure.bin")

    def tearDown(self):
        self._tmp.cleanup()

    def edit(self, change):
        with open(self.json, encoding="utf-8") as f:
            rec = json.load(f)
        change(rec)
        with open(self.json, "w", encoding="utf-8") as f:
            json.dump(rec, f)
        return rec

    def edit_bin(self, offset, fmt, *values):
        with open(self.bin, "r+b") as f:
            f.seek(offset)
            f.write(struct.pack(fmt, *values))

    def problem(self, strict=False):
        with self.assertRaises(PackageError) as cm:
            package.read_package(self.dir, strict=strict)
        return str(cm.exception)

    def test_reads_back(self):
        self.assertEqual(package.read_package(self.dir, strict=True).objects, self.objects)
        self.assertEqual(package.read_object(self.dir, "Hat"), self.objects["Hat"])

    def test_inline_array_refused(self):
        self.edit(lambda r: r["mesh"].__setitem__("vertices", self.objects["CubeFigure"]["mesh"]["vertices"]))
        self.assertIn("objects/CubeFigure.mesh.vertices: expected a Block (the array lives in the array file), "
                      "found an array", self.problem())

    def test_block_fields(self):
        cases = (
            (lambda r: r["mesh"]["faces"].pop("count"), "objects/CubeFigure.mesh.faces.count: missing"),
            (lambda r: r["mesh"]["faces"].__setitem__("offset", "8"), "mesh.faces.offset: expected integer"),
            (lambda r: r["morphs"][0]["deltas"].__setitem__("count", -1), "must not be negative"),
            (lambda r: r["mesh"]["face_materials"].__setitem__("offset", r["mesh"]["face_materials"]["offset"] + 2),
             "mesh.face_materials: offset"),
            (lambda r: r["mesh"]["vertices"].__setitem__("offset", 4), "mesh.vertices: offset 4 is not a multiple of 8"),
            (lambda r: r["skin"]["weights"]["upper"].__setitem__("count", 10 ** 6), "run past the end of the array file"),
            (lambda r: r["mesh"]["uv_sets"][0]["face_indices"].__setitem__("count", 1),
             "face_indices: count 1, but mesh.faces has"),
        )
        for change, message in cases:
            with self.subTest(message):
                package.write_package(self.dir, self.manifest, self.objects)
                self.edit(change)
                self.assertIn(message, self.problem())

    def test_unknown_block_field_only_strict(self):
        self.edit(lambda r: r["mesh"]["vertices"].__setitem__("dtype", "f8"))
        package.read_package(self.dir)
        self.assertIn("mesh.vertices.dtype: unknown field", self.problem(strict=True))

    def test_corner_counts_past_the_end(self):
        rec = self.edit(lambda r: None)
        self.edit_bin(rec["mesh"]["faces"]["offset"], "<I", 10 ** 6)
        self.assertIn("objects/CubeFigure.mesh.faces: ", self.problem())
        self.assertIn("run past the end", self.problem())

    def test_values_are_validated(self):
        rec = self.edit(lambda r: None)
        self.edit_bin(0, "<d", float("nan"))
        self.assertIn("objects/CubeFigure.mesh.vertices[0]: expected vec3", self.problem())
        package.write_package(self.dir, self.manifest, self.objects)
        w = rec["skin"]["weights"]["upper"]
        self.edit_bin(w["offset"] + 4 * w["count"], "<f", 1.5)
        self.assertIn("objects/CubeFigure.skin.weights['upper'][0]: expected weight", self.problem())
        package.write_package(self.dir, self.manifest, self.objects)
        self.edit_bin(rec["morphs"][0]["deltas"]["offset"], "<I", 999)
        self.assertIn("morphs[0].deltas: vertex index out of range", self.problem())

    def test_missing_array_file(self):
        os.remove(self.bin)
        self.assertIn("objects/CubeFigure.bin is missing", self.problem())

    def test_read_object_raises_on_a_bad_block(self):
        self.edit(lambda r: r["mesh"]["faces"].__setitem__("count", 10 ** 6))
        with self.assertRaises(PackageError) as cm:
            package.read_object(self.dir, "CubeFigure")
        self.assertIn("invalid array file objects/CubeFigure.bin", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
