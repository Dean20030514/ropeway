"""Validator: every field of every record (generated), and the cross-field rules of SPEC.md."""

import copy
import unittest

import _support
from dbb_format import schema, synth


def _roots():
    """(label, root, validate) for both sample directions."""
    d2b = _support.sample_d2b()
    b2d = {"manifest": synth.blender_to_daz_manifest()}
    return [
        ("daz_to_blender", d2b, _support.validate_root),
        ("blender_to_daz", b2d, lambda r, strict=True: schema.validate_manifest(r["manifest"], strict)),
    ]


def _instances():
    """(label, root, validate, record, key path) for the first instance of each record in each sample."""
    out = []
    for label, root, validate in _roots():
        seen = set()
        walk = list(_support.iter_records(root["manifest"], "Manifest", ("manifest",)))
        for oid, obj in root.get("objects", {}).items():
            walk += list(_support.iter_records(obj, "Object", ("objects", oid)))
        for record, keys in walk:
            key = (record, _support.get_path(root, keys).get("type") if record == "Object" else None)
            if key in seen:
                continue
            seen.add(key)
            out.append((label, root, validate, record, keys))
    return out


def _wrong_value(field):
    """A value of the wrong type for `field`."""
    base = field.type.replace("|null", "")
    if base in ("string", "value") or base.startswith("map<"):
        return [{"wrong": True}] if base == "value" else 12345
    return "wrong"


class SampleTest(unittest.TestCase):
    def test_samples_are_valid_in_strict_mode(self):
        for label, root, validate in _roots():
            self.assertEqual(validate(root), [], label)

    def test_samples_use_every_record(self):
        used = {record for _, _, _, record, _ in _instances()}
        self.assertEqual(used, set(schema.RECORDS))


class FieldTest(unittest.TestCase):
    """For every field: missing, wrong type, value outside its list, and unknown neighbours are reported."""

    def _check(self, label, root, validate, keys, mutate, field_name, expect_error=True):
        changed = copy.deepcopy(root)
        mutate(_support.get_path(changed, keys))
        errors = validate(changed)
        where = f"{label} {'/'.join(map(str, keys))}.{field_name}"
        if expect_error:
            self.assertTrue(errors, f"{where}: change not reported")
            self.assertTrue(any(field_name in e for e in errors), f"{where}: errors do not name it: {errors[:3]}")
        else:
            self.assertEqual(errors, [], where)

    def test_fields(self):
        checked = 0
        for label, root, validate, record, keys in _instances():
            target = _support.get_path(root, keys)
            is_figure = target.get("type") == "figure"
            for name, field in schema.RECORDS[record].items():
                with self.subTest(sample=label, record=record, field=name):
                    if field.required == "yes" or (field.required == "figure" and is_figure):
                        self._check(label, root, validate, keys, lambda d, n=name: d.pop(n), name)
                    if field.required == "figure" and not is_figure:
                        figure_value = synth.cube_figure()[name]
                        self._check(
                            label, root, validate, keys,
                            lambda d, n=name, v=figure_value: d.__setitem__(n, v), name,
                        )
                        continue
                    if name not in target:
                        continue
                    self._check(
                        label, root, validate, keys,
                        lambda d, n=name, f=field: d.__setitem__(n, _wrong_value(f)), name,
                    )
                    if field.values:
                        self._check(label, root, validate, keys,
                                    lambda d, n=name: d.__setitem__(n, "not-allowed"), name)
                    checked += 1
            # unknown field: reported in strict mode only
            with self.subTest(sample=label, record=record, field="<unknown>"):
                changed = copy.deepcopy(root)
                _support.get_path(changed, keys)["zz_unknown"] = 1
                self.assertTrue(any("zz_unknown" in e for e in validate(changed, True)))
                self.assertEqual(validate(changed, False), [])
        self.assertGreater(checked, 60)


class RuleTest(unittest.TestCase):
    """SPEC.md "Rules across fields", one test per rule."""

    def setUp(self):
        self.root = _support.sample_d2b()
        self.fig = self.root["objects"]["CubeFigure"]
        self.hat = self.root["objects"]["Hat"]

    def assertReported(self, text):
        errors = _support.validate_root(self.root)
        self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")

    def test_1_version(self):
        self.assertTrue(schema.is_compatible(schema.FORMAT_VERSION))
        for bad in ("0.1", "0.3", "1.2", "0", "0.2.0", "x.y", None, 1):
            self.assertFalse(schema.is_compatible(bad), bad)
        self.root["manifest"]["format_version"] = "0.1"
        self.assertReported("format_version")

    def test_1_created(self):
        self.root["manifest"]["created"] = "2026-12-04 10:00"
        self.assertReported("created")

    def test_2_direction(self):
        m = self.root["manifest"]
        m["assets"] = synth.blender_to_daz_manifest()["assets"]
        self.assertReported("must be empty for daz_to_blender")
        self.root = _support.sample_d2b()
        self.root["manifest"]["objects"] = []
        self.root["objects"] = {}
        self.assertReported("at least one object")
        b2d = synth.blender_to_daz_manifest()
        b2d["assets"] = []
        self.assertTrue(any("at least one asset" in e for e in schema.validate_manifest(b2d)))

    def test_3_ids_and_files(self):
        entries = self.root["manifest"]["objects"]
        entries[1]["id"] = "../Hat"
        self.assertReported("may use only")
        self.root = _support.sample_d2b()
        self.root["manifest"]["objects"][1]["id"] = "CubeFigure"
        self.assertReported("duplicate id")
        self.root = _support.sample_d2b()
        self.root["manifest"]["objects"][1]["file"] = "objects/Other.json"
        self.assertReported("must be 'objects/Hat.json'")
        self.root = _support.sample_d2b()
        self.root["objects"]["Hat"]["id"] = "Other"
        self.assertReported("differ from the manifest entry")
        self.root = _support.sample_d2b()
        del self.root["objects"]["Hat"]
        self.assertReported("is missing")

    def test_4_references(self):
        self.hat["parent"] = "Nobody"
        self.assertReported("not an object in the package")
        self.hat["parent"] = "Hat"
        self.assertReported("cannot refer to itself")
        self.hat["parent"] = None
        self.fig["conform_target"] = "Hat"
        self.assertReported("is not a figure")

    def test_5_mesh(self):
        mesh = self.fig["mesh"]
        for mutate, text in (
            (lambda m: m["vertices"].pop(), "vertices"),
            (lambda m: m["faces"][0].__setitem__(0, 99), "out of range"),
            (lambda m: m["face_group_indices"].pop(), "face_group_indices"),
            (lambda m: m["face_materials"].__setitem__(0, 5), "face_materials"),
            (lambda m: m["uv_sets"][0]["face_indices"].pop(), "face_indices"),
            (lambda m: m["uv_sets"][0]["face_indices"][0].pop(), "corners"),
            (lambda m: m["uv_sets"][0]["face_indices"][0].__setitem__(0, 9), "coords"),
            (lambda m: m.__setitem__("active_uv_set", "Missing"), "is not a UV set"),
            (lambda m: m.__setitem__("active_uv_set", None), "null exactly"),
            (lambda m: m["uv_sets"].append(copy.deepcopy(m["uv_sets"][0])), "duplicate UV set"),
        ):
            with self.subTest(text=text):
                saved = copy.deepcopy(mesh)
                mutate(mesh)
                self.assertReported(text)
                self.fig["mesh"] = mesh = saved
        self.fig["source"]["vertex_count"] = 3
        self.assertReported("differs from mesh.vertex_count")

    def test_6_skeleton(self):
        bones = self.fig["skeleton"]
        bones.reverse()
        self.assertReported("is not an earlier bone")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["skeleton"][1]["name"] = "lower"
        self.assertReported("duplicate bone")

    def test_7_skin(self):
        self.fig["skin"]["weights"]["ghost"] = [[0, 1.0]]
        self.assertReported("not a bone")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["skin"]["weights"]["lower"].append([99, 0.5])
        self.assertReported("out of range")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["skin"]["weights"]["lower"][0][1] = 1.5
        self.assertReported("expected weight")

    def test_8_pose(self):
        self.fig["pose"].pop()
        self.assertReported("one entry per bone")
        self.root = _support.sample_d2b()
        fig = self.root["objects"]["CubeFigure"]
        fig["pose"].append(copy.deepcopy(fig["pose"][0]))
        self.assertReported("one entry per bone")

    def test_9_morphs(self):
        morph = self.fig["morphs"][0]
        self.fig["morphs"].append(copy.deepcopy(morph))
        self.assertReported("duplicate morph name")
        self.fig["morphs"].pop()
        morph["min"], morph["max"] = 1.0, 0.0
        self.assertReported("min is greater than max")
        morph["min"], morph["max"] = 0.0, 1.0
        morph["deltas"].append(copy.deepcopy(morph["deltas"][0]))
        self.assertReported("more than once")
        morph["deltas"].pop()
        morph["deltas"].append([99, 0.0, 1.0, 0.0])
        self.assertReported("out of range")

    def test_10_quat_and_mat4(self):
        self.fig["skeleton"][0]["orientation"] = [1.0, 1.0, 0.0, 0.0]
        self.assertReported("not unit length")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["world_matrix"][3] = [0, 0, 1, 1]
        self.assertReported("last row")

    def test_11_image_paths(self):
        props = self.fig["materials"][1]["properties"]
        for good in ("C:/Textures/a.png", "/Volumes/T/a.png", "textures/a.png", "textures/sub/a b.png", None):
            props["Base Color"]["image"] = good
            self.assertEqual(_support.validate_root(self.root), [], good)
        for bad in ("textures/../a.png", "../a.png", "a.png", "textures/", "textures", "C:\\T\\a.png", "",
                    "textures//a.png", "./textures/a.png"):
            with self.subTest(image=bad):
                props["Base Color"]["image"] = bad
                self.assertReported("image")

    def test_numbers_reject_bool_and_nan(self):
        self.fig["morphs"][0]["value"] = True
        self.assertReported("expected number")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["morphs"][0]["value"] = float("nan")
        self.assertReported("expected number")


if __name__ == "__main__":
    unittest.main()
