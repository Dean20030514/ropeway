# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Validator: every field of every record (generated), and the cross-field rules of SPEC.md."""

import copy
import unittest

import _support
from dbb_format import mailbox, schema, synth

SENDER = {"app": "Blender", "app_version": "5.2.3", "plugin_version": "0.1.0"}


def _mailbox_samples():
    """One message of each mailbox record, every optional part filled in."""
    now = mailbox.utc(1796476530.592)
    request = mailbox.new_request("C:/pkg/manifest.json", SENDER, {"apply_daz_pose": True})
    presence = {"format": schema.MAILBOX_FORMAT, "format_version": schema.MAILBOX_VERSION, "program": SENDER,
                "pid": 1234, "started": now, "updated": now, "actions": ["import_package"]}
    reply = {"format": schema.MAILBOX_FORMAT, "format_version": schema.MAILBOX_VERSION, "id": request["id"],
             "created": now, "sender": SENDER, "ok": True, "message": "Blender imported 2 objects",
             "warnings": ["a warning"], "seconds": 1.5}
    return [("MailboxPresence", presence), ("MailboxRequest", request), ("MailboxReply", reply)]


def _update_sample():
    """A pose update (plan item 14.2, rule 26): the animated cube figure and the shirt that follows it."""
    manifest, objects = synth.pose_update_package(*synth.cube_figure_package(sliders=True, animated=True, shirt=True))
    return {"manifest": manifest, "objects": objects}


def _slider_update_sample():
    """A slider update (plan item 14.3, rule 26): the Face sliders of the cube figure and the shirt's Grin."""
    manifest, objects = synth.slider_update_package(synth.cube_slider_family(), [synth.FACE])
    return {"manifest": manifest, "objects": objects}


def _shape_sample():
    """Shape sliders (plan item 21.1): the shape figure and its sleeve."""
    manifest, objects = synth.shape_figure_package()
    return {"manifest": manifest, "objects": objects}


def _roots():
    """(label, root, validate, key, record) for both package directions, a pose update and the mailbox messages."""
    d2b = _support.sample_d2b()
    b2d = {"manifest": synth.blender_to_daz_manifest(displacement=True)}  # the map first: its fields get checked
    cloth = {"manifest": synth.blender_to_daz_manifest(clothing=True)}  # and here the clothing's
    out = [
        ("daz_to_blender", d2b, _support.validate_root, "manifest", "Manifest"),
        ("daz_to_blender pose update", _update_sample(), _support.validate_root, "manifest", "Manifest"),
        ("daz_to_blender slider update", _slider_update_sample(), _support.validate_root, "manifest", "Manifest"),
        ("daz_to_blender shape sliders", _shape_sample(), _support.validate_root, "manifest", "Manifest"),
        ("blender_to_daz", b2d, lambda r, strict=True: schema.validate_manifest(r["manifest"], strict),
         "manifest", "Manifest"),
        ("blender_to_daz clothing", cloth, lambda r, strict=True: schema.validate_manifest(r["manifest"], strict),
         "manifest", "Manifest"),
    ]
    for record, message in _mailbox_samples():
        out.append((record, {"message": message},
                    lambda r, strict=True, rec=record: schema.validate_mailbox_message(r["message"], rec, strict),
                    "message", record))
    return out


def _instances():
    """(label, root, validate, record, key path) for the first instance of each record in each sample."""
    out = []
    for label, root, validate, top, top_record in _roots():
        seen = set()
        walk = list(_support.iter_records(root[top], top_record, (top,)))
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
        for label, root, validate, _, _ in _roots():
            self.assertEqual(validate(root), [], label)

    def test_samples_use_every_record(self):
        # Block is the form of some arrays inside object files (format/SPEC.md "Array files"); readers replace it
        # before validating, so tests/test_arrays.py checks it
        used = {record for _, _, _, record, _ in _instances()}
        self.assertEqual(used, set(schema.RECORDS) - {"Block"})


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
        for bad in ("0.1", "0.9", "0.10", "0.11", "0.13", "1.12", "0", "0.12.0", "x.y", None, 1):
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
        for key in ("cameras", "lights", "environment"):  # each alone makes a package (tests 30, 31)
            self.root["manifest"].pop(key)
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

    def _fresh(self):
        self.root = _support.sample_d2b()
        self.fig = self.root["objects"]["CubeFigure"]
        return {c["id"]: c for c in self.fig["controls"]}

    def test_12_controls(self):
        controls = self._fresh()
        self.fig["controls"].append(copy.deepcopy(self.fig["controls"][0]))
        self.assertReported("duplicate control id")
        controls = self._fresh()
        controls["CubeFigure:Bend"]["min"] = 2.0
        self.assertReported("min is greater than max")
        cases = [
            (lambda c: c["BendFix:Value"]["inputs"][0]["source"].__setitem__("control", "Nope"), "is not a control"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0]["source"].__setitem__("bone", "nope"), "is not a bone"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0]["source"].pop("axis"), "needs either control"),
            (lambda c: c["BendFix:Value"]["inputs"][0]["source"].__setitem__("bone", "upper"), "has no bone"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0].__setitem__("scalar", 1.0), "spline takes keys"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0].pop("interpolation"), "spline takes keys"),
            (lambda c: c["tip:XRotate"]["inputs"][0].pop("addend"), "add takes scalar"),
            (lambda c: c["tip:XRotate"]["inputs"][0].__setitem__("keys", [[0, 0]]), "add takes scalar"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0].__setitem__("keys", []), "at least one key"),
            (lambda c: c["CubeFigure:Bend"]["inputs"][0]["keys"].reverse(), "x increasing"),
            (lambda c: c["CubeFigure:Master"]["inputs"].append(
                {"op": "add", "source": {"control": "BendFix:Value"}, "scalar": 1.0, "addend": 0.0}), "cycle"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                mutate(self._fresh())
                self.assertReported(text)

    def test_13_morph_control(self):
        self._fresh()
        stretch, fix, grin = self.fig["morphs"][:3]
        stretch["control"] = "BendFix:Value"
        self.assertReported("a shape morph has no control")
        stretch["control"] = None
        fix["control"] = "Nope"
        self.assertReported("is not a control of the object")
        fix["control"] = None
        self.assertReported("needs a control unless")
        # an expression morph's control reads a slider, a corrective's does not
        fix["control"] = "Grin:Value"
        self.assertReported("an expression morph's control reads a slider")
        fix["control"] = "BendFix:Value"
        grin["control"] = "BendFix:Value"
        self.assertReported("an expression morph's control reads a slider")
        grin["control"] = "CubeFigure:Smile"  # a slider itself
        self.assertEqual(_support.validate_root(self.root), [])
        # a fitted figure's corrective or expression morph follows the figure's morph of the same name
        for name in ("BendFix", "Grin"):
            with self.subTest(morph=name):
                self._fresh()
                shirt = copy.deepcopy(self.fig)
                shirt.update(id="Shirt", name="Shirt", label="Shirt", conform_target="CubeFigure", controls=[],
                             driven_channels=[], offset_channels=[], driven_pivots=[], hd=None, animation=None,
                             cache=None)
                morph = next(m for m in self.fig["morphs"] if m["name"] == name)
                shirt["morphs"] = [dict(copy.deepcopy(morph), control=None)]
                self.root["objects"]["Shirt"] = shirt
                self.root["manifest"]["objects"].append(
                    {"id": "Shirt", "type": "figure", "file": "objects/Shirt.json", "label": "Shirt"})
                self.assertEqual(_support.validate_root(self.root), [])
                shirt["morphs"][0]["name"] = "Other"
                self.assertReported("has no morph 'Other' to follow")

    def test_14_driven_channels(self):
        self._fresh()
        channels = self.fig["driven_channels"]
        channels.append(copy.deepcopy(channels[0]))
        self.assertReported("appears twice")
        channels.pop()
        channels[0]["bone"] = "nope"
        self.assertReported("is not a bone")
        channels[0]["bone"] = "tip"
        channels[0]["control"] = "Nope"
        self.assertReported("is not a control")

    def test_14_offset_channels_and_pivots(self):
        cases = [
            (lambda f: f["offset_channels"].append(dict(f["driven_channels"][0])), "appears twice in driven_channels"),
            (lambda f: f["offset_channels"].append(dict(f["offset_channels"][0])), "appears twice"),
            (lambda f: f["offset_channels"][0].__setitem__("bone", "nope"), "is not a bone"),
            (lambda f: f["offset_channels"][0].__setitem__("control", "Nope"), "is not a control"),
            (lambda f: f["offset_channels"][0].__setitem__("control", "tip:XRotate"), "reads no bone"),
            # through others: the slider Happy, which Smile and so upper's offset read, made to read a bone
            (lambda f: next(c for c in f["controls"] if c["id"] == "CubeFigure:Happy")["inputs"].append(
                {"op": "add", "source": {"bone": "lower", "channel": "rotation", "axis": "y"}, "scalar": 1.0,
                 "addend": 0.0}), "reads no bone"),
            (lambda f: f["driven_pivots"].append(dict(f["driven_pivots"][0])), "appears twice"),
            (lambda f: f["driven_pivots"][0].__setitem__("bone", "nope"), "is not a bone"),
            (lambda f: f["driven_pivots"][0].__setitem__("control", "Nope"), "is not a control"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self._fresh()
                mutate(self.fig)
                self.assertReported(text)
        self._fresh()
        self.assertEqual(_support.validate_root(self.root), [])
        # a driven pivot's control may read bones (Genesis 9 Mouth's tongue centres read body_cbs_head_x25p)
        self.fig["driven_pivots"][0]["control"] = "CubeFigure:Bend"
        self.assertEqual(_support.validate_root(self.root), [])

    def test_12_fitted_bone_sources(self):
        # a fitted figure's controls may read the bones of the figure it is fitted to, not others
        self._fresh()
        shirt = copy.deepcopy(self.fig)
        shirt.update(id="Shirt", name="Shirt", label="Shirt", conform_target="CubeFigure", driven_channels=[],
                     offset_channels=[], driven_pivots=[], hd=None, morphs=[], animation=None, cache=None)
        shirt["skeleton"] = [b for b in shirt["skeleton"] if b["name"] != "tip"]
        shirt["pose"] = [p for p in shirt["pose"] if p["bone"] != "tip"]
        shirt["skin"]["weights"].pop("tip", None)
        shirt["controls"] = [{"id": "Shirt:Fix", "label": "Fix", "group": "", "value": 0.0, "min": 0.0, "max": 1.0,
                              "clamped": True, "slider": False,
                              "inputs": [{"op": "add", "source": {"bone": "tip", "channel": "rotation", "axis": "x"},
                                          "scalar": 1.0, "addend": 0.0}]}]
        self.root["objects"]["Shirt"] = shirt
        self.root["manifest"]["objects"].append(
            {"id": "Shirt", "type": "figure", "file": "objects/Shirt.json", "label": "Shirt"})
        self.assertEqual(_support.validate_root(self.root), [])
        shirt["controls"][0]["inputs"][0]["source"]["bone"] = "elbow"
        self.assertReported("'elbow' is not a bone of the object or of the figures it is fitted to")

    def test_16_grafts(self):
        cap = self.root["objects"]["CubeCap"]
        graft = cap["graft"]
        cases = [
            (lambda g, c: c.__setitem__("conform_target", None), "needs a conform_target"),
            (lambda g, c: g["vertex_pairs"][0].pop(), "expected [own vertex, target vertex]"),
            (lambda g, c: g["vertex_pairs"][0].__setitem__(1, -1), "expected [own vertex, target vertex]"),
            (lambda g, c: g["vertex_pairs"][0].__setitem__(0, 5), "vertex 5 out of range"),
            (lambda g, c: g["vertex_pairs"][1].__setitem__(0, 0), "appears in two pairs"),
            (lambda g, c: g["vertex_pairs"][1].__setitem__(1, 8), "appears in two pairs"),
            (lambda g, c: g["vertex_pairs"][0].__setitem__(1, 12), "target vertex 12 out of range"),
            (lambda g, c: g["hidden_faces"].append(1), "distinct"),
            (lambda g, c: g["hidden_faces"].append(-1), "not negative"),
            (lambda g, c: g["hidden_faces"].append(10), "face 10 out of range"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                cap = self.root["objects"]["CubeCap"]
                mutate(cap["graft"], cap)
                self.assertReported(text)
        # a graft's target-side checks use the target's mesh: the cube has 12 vertices and 10 faces
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeCap"]["graft"]["vertex_pairs"][0][1] = 11
        self.root["objects"]["CubeCap"]["graft"]["vertex_pairs"][3][1] = 8
        self.root["objects"]["CubeCap"]["graft"]["hidden_faces"] = [9, 0]
        self.assertEqual(_support.validate_root(self.root), [])
        self.assertEqual(graft["vertex_pairs"][0], [0, 8])

    def test_17_shells(self):
        def as_figure(s, o):
            o.update({k: copy.deepcopy(v) for k, v in synth.cube_figure().items() if k not in ("id", "name")})
            o["shell"] = s

        cases = [
            (lambda s, o: o["mesh"].update(synth.box_prop()["mesh"]) or o["source"].update(vertex_count=8),
             "a shell is a prop without vertices"),
            (as_figure, "a shell is a prop without vertices"),
            (lambda s, o: s.__setitem__("target", "CubePaint"), "a shell cannot copy itself"),
            (lambda s, o: s["materials"].__setitem__(1, 2), "2 out of range (2 materials)"),
            (lambda s, o: s["materials"].__setitem__(0, -1), "-1 out of range"),
            (lambda s, o: s.__setitem__("target", "Nope"), "'Nope' is not an object in the package"),
            (lambda s, o: s["materials"].pop(), "1 entries for 2 materials of 'CubeFigure'"),
            (lambda s, o: s["face_groups"].append(True), "3 entries for 2 face_groups of 'CubeFigure'"),
            (lambda s, o: s.__setitem__("offset", None), "expected number"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                paint = self.root["objects"]["CubePaint"]
                mutate(paint["shell"], paint)
                self.assertReported(text)
        # a shell's target may not be a shell; hidden surfaces and remapped ones are fine
        self.root = _support.sample_d2b()
        other = copy.deepcopy(self.root["objects"]["CubePaint"])
        other.update(id="Paint2", name="Paint2")
        other["shell"]["target"] = "CubePaint"
        other["shell"]["materials"] = [1, 0]
        self.root["objects"]["Paint2"] = other
        self.root["manifest"]["objects"].append({"id": "Paint2", "type": "prop", "file": "objects/Paint2.json",
                                                 "label": "Paint 2"})
        self.assertReported("'CubePaint' is itself a shell")
        other["shell"]["target"] = "CubeFigure"
        self.assertEqual(_support.validate_root(self.root), [])

    def test_18_strands(self):
        def as_figure(s, o):
            o.update({k: copy.deepcopy(v) for k, v in synth.cube_figure().items() if k not in ("id", "name")})
            o["strands"] = s

        cases = [
            (lambda s, o: o["mesh"].update(synth.box_prop()["mesh"]) or o["source"].update(vertex_count=8),
             "strands belong to a prop without vertices that is not a shell"),
            (as_figure, "strands belong to a prop without vertices that is not a shell"),
            (lambda s, o: o.__setitem__("materials", []), "strands need at least one material"),
            (lambda s, o: s.__setitem__("file", "strands/Other.bin"), "must be 'strands/CubeHair.bin'"),
            (lambda s, o: s.__setitem__("strand_count", 0), "0 strands with"),
            (lambda s, o: s.__setitem__("point_count", 21), "11 strands with 21 points"),
            (lambda s, o: s.__setitem__("surface", "CubeHair"), "strands cannot follow their own object"),
            (lambda s, o: s.__setitem__("surface", "Nope"), "'Nope' is not an object in the package"),
            (lambda s, o: s.__setitem__("surface", "CubePaint"), "'CubePaint' has no faces"),
            (lambda s, o: s.__setitem__("strand_count", 1.5), "expected integer"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                hair = self.root["objects"]["CubeHair"]
                mutate(hair["strands"], hair)
                self.assertReported(text)
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeHair"]["strands"]["surface"] = None  # free strands are fine
        self.assertEqual(_support.validate_root(self.root), [])

    def test_20_assets(self):
        cases = [
            (lambda a, m: a.pop("material"), "a displacement asset needs material"),
            (lambda a, m: [a.pop(k) for k in ("displacement_min", "detail_level")],
             "needs displacement_min, detail_level"),
            (lambda a, m: a.__setitem__("target_geometry_url", None), "has a target_geometry_url and value null"),
            (lambda a, m: a.__setitem__("value", 1.0), "has a target_geometry_url and value null"),
            (lambda a, m: a.__setitem__("path", a["path"][:-4] + ".jpg"), "a displacement map is a .png file"),
            (lambda a, m: a.__setitem__("displacement_max", -0.25), "displacement_min must be less than"),
            (lambda a, m: a.__setitem__("detail_level", 0), "detail_level: expected 1 to 12"),
            (lambda a, m: a.__setitem__("detail_level", 13), "detail_level: expected 1 to 12"),
            (lambda a, m: m["assets"][1].__setitem__("material", "Skin"), "material is only for displacement assets"),
            (lambda a, m: m["assets"][2].__setitem__("detail_level", 2),
             "detail_level is only for displacement assets"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                m = synth.blender_to_daz_manifest(displacement=True)
                mutate(m["assets"][0], m)
                errors = schema.validate_manifest(m)
                self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")
        m = synth.blender_to_daz_manifest(displacement=True)
        m["assets"] = m["assets"][:1]  # a package of maps alone is fine
        self.assertEqual(schema.validate_manifest(m), [])

    def test_32_shape(self):
        m = synth.blender_to_daz_manifest(shape=True)
        self.assertEqual(schema.validate_manifest(m), [])
        cases = [
            (lambda a: a.__setitem__("target_geometry_url", "/data/x.dsf#x"), "has target_geometry_url and value null"),
            (lambda a: a.__setitem__("value", 1.0), "has target_geometry_url and value null"),
            (lambda a: a.__setitem__("path", a["path"][:-4] + ".dsf"), "a shape preset is a .duf file"),
            (lambda a: a.__setitem__("material", "Skin"), "material is only for displacement assets"),
            (lambda a: a.__setitem__("shown", {}), "shown is only for pose assets"),
            (lambda a: a.__setitem__("type", "shapes"), "type"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                m = synth.blender_to_daz_manifest(shape=True)
                mutate(m["assets"][0])
                errors = schema.validate_manifest(m)
                self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")

    def test_21_clothing(self):
        cases = [
            (lambda a, m: a.pop("projection"), "a clothing asset needs projection"),
            (lambda a, m: [a.pop(k) for k in ("projection", "saved_path")], "needs projection, saved_path"),
            (lambda a, m: a.__setitem__("target_geometry_url", None), "has a target_geometry_url and value null"),
            (lambda a, m: a.__setitem__("value", 0.0), "has a target_geometry_url and value null"),
            (lambda a, m: a.__setitem__("name", "My Skirt"), "letters, digits and '_' only"),
            (lambda a, m: a.__setitem__("path", a["path"][:-4] + ".obj"), "clothing is a .duf file"),
            (lambda a, m: a.__setitem__("saved_path", "D:/Elsewhere/Skirt.duf"), "inside content_dir"),
            (lambda a, m: a.__setitem__("saved_path", a["content_dir"] + "/../Skirt.duf"), "inside content_dir"),
            (lambda a, m: a.__setitem__("saved_path", a["content_dir"] + "x/Skirt.duf"), "inside content_dir"),
            (lambda a, m: a.__setitem__("saved_path", a["saved_path"][:-4] + ".dsf"), "inside content_dir"),
            (lambda a, m: m["assets"][1].__setitem__("projection", "figure"), "projection is only for clothing"),
            (lambda a, m: m["assets"][2].__setitem__("saved_path", None), "saved_path is only for clothing"),
            (lambda a, m: a.__setitem__("material", "Skin"), "material is only for displacement assets"),
            (lambda a, m: m["assets"][1].__setitem__("smoothing", None), "smoothing is only for clothing"),
            (lambda a, m: m["assets"][2].__setitem__("content_type", "Follower/Wardrobe"),
             "content_type is only for clothing"),
            (lambda a, m: a["smoothing"].__setitem__("iterations", 0), "smoothing.iterations: expected 1 to 100"),
            (lambda a, m: a["smoothing"].__setitem__("collision_iterations", 0), "at least 1 when collide"),
            (lambda a, m: a["smoothing"].__setitem__("collision_iterations", 101), "expected 0 to 100"),
            (lambda a, m: a["smoothing"].__setitem__("type", "laplacian"), "smoothing.type"),
            (lambda a, m: a["smoothing"].pop("collide"), "collide"),
            (lambda a, m: a.__setitem__("face_groups", "none"), "face_groups"),
            (lambda a, m: a.__setitem__("content_type", "Prop"), "content_type: expected Follower/Wardrobe"),
            (lambda a, m: a.__setitem__("content_type", "Follower/Wardrobe/"), "content_type: expected"),
            (lambda a, m: a.__setitem__("content_type", "Follower/Wardrobe/../Prop"), "content_type: expected"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                m = synth.blender_to_daz_manifest(clothing=True)
                mutate(m["assets"][0], m)
                errors = schema.validate_manifest(m)
                self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")
        for saved in (True, False):  # clothing alone, saved or not, is fine
            m = synth.blender_to_daz_manifest(clothing=True)
            m["assets"] = [synth.clothing_asset(saved=saved)]
            self.assertEqual(schema.validate_manifest(m), [])
        a = synth.clothing_asset()  # smoothing null, no collision, no optional fields: fine
        a["smoothing"] = {"type": "generic", "iterations": 1, "collide": False, "collision_iterations": 0}
        m["assets"] = [a]
        self.assertEqual(schema.validate_manifest(m), [])
        for k in ("smoothing", "face_groups", "content_type"):
            a.pop(k)
        a["smoothing"] = None
        self.assertEqual(schema.validate_manifest(m), [])

    def test_22_animation(self):
        def channel(i):
            return lambda r: r["objects"]["CubeFigure"]["animation"]["channels"][i]

        first = channel(0)  # a bone rotation channel, one value per frame
        cases = [
            (lambda r: r["manifest"].pop("timeline"), "the manifest has no timeline"),
            (lambda r: r["manifest"]["timeline"].__setitem__("fps", 0), "timeline.fps: must be positive"),
            (lambda r: r["manifest"]["timeline"].__setitem__("frame_count", 0), "frame_count: must be at least 1"),
            (lambda r: r["objects"]["Hat"]["animation"].__setitem__("world_matrices", []),
             "needs at least one matrix"),
            (lambda r: r["objects"]["Hat"]["animation"]["world_matrices"].pop(), "12 entries for 13 frames"),
            (lambda r: first(r)["values"].pop(), "12 entries for 13 frames"),
            (lambda r: first(r).__setitem__("values", []), "needs at least one value"),
            (lambda r: first(r).__setitem__("control", "CubeFigure:Smile"), "names exactly one of bone, control"),
            (lambda r: [first(r).pop(k) for k in ("bone", "channel", "axis")], "names exactly one of bone, control"),
            (lambda r: first(r).pop("channel"), "a bone channel needs channel"),
            (lambda r: first(r).pop("axis"), "axis goes with every bone channel but general_scale"),
            (lambda r: first(r).__setitem__("channel", "general_scale"),
             "axis goes with every bone channel but general_scale"),
            (lambda r: first(r).__setitem__("bone", "nope"), "'nope' is not a bone of the object"),
            (lambda r: r["objects"]["CubeFigure"]["animation"]["channels"].append(
                {"control": "CubeFigure:Master", "values": [1.0]}), "'CubeFigure:Master' is not a slider"),
            (lambda r: r["objects"]["CubeFigure"]["animation"]["channels"].append(
                {"morph": "BendFix", "values": [1.0]}), "'BendFix' is not a shape morph"),
            (lambda r: r["objects"]["CubeFigure"]["animation"]["channels"].append(
                {"morph": "Stretch", "axis": "x", "values": [1.0]}), "channel and axis go with bone only"),
            (lambda r: r["objects"]["CubeFigure"]["animation"]["channels"].append(copy.deepcopy(first(r))),
             "the same property twice"),
            (lambda r: r["objects"]["Hat"]["animation"]["channels"].append(
                {"control": "CubeFigure:Smile", "values": [1.0]}), "'CubeFigure:Smile' is not a slider"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                mutate(self.root)
                self.assertReported(text)
        # one value for a property the same at every frame, one matrix for an object that does not move
        self.root = _support.sample_d2b()
        anim = self.root["objects"]["CubeFigure"]["animation"]
        anim["channels"][0]["values"] = anim["channels"][0]["values"][:1]
        anim["world_matrices"] = anim["world_matrices"][:1]
        self.assertEqual(_support.validate_root(self.root), [])
        # a timeline alone is fine; so is a package without one
        for obj in self.root["objects"].values():
            obj.pop("animation", None)
            obj.pop("cache", None)
        for cam in self.root["manifest"]["cameras"]:  # rule 30: an animated camera needs the timeline too
            cam.pop("animation", None)
        self.assertEqual(_support.validate_root(self.root), [])
        self.root["manifest"].pop("timeline")
        self.assertEqual(_support.validate_root(self.root), [])

    def test_22_blender_to_daz_timeline(self):
        # plan item 10.2: animated pose presets; Daz's timeline has no negative frames
        m = synth.blender_to_daz_manifest()
        m["timeline"] = {"fps": 24.0, "start_frame": 1, "frame_count": 250, "current_frame": 1}
        self.assertEqual(schema.validate_manifest(m), [])
        m["timeline"]["start_frame"] = 0
        self.assertEqual(schema.validate_manifest(m), [])
        m["timeline"]["start_frame"] = -1
        self.assertTrue(any("timeline.start_frame" in e for e in schema.validate_manifest(m)))
        # Daz writes its own negative frames' timeline as it is (a daz_to_blender package is read, not loaded in Daz)
        self.root["manifest"]["timeline"]["start_frame"] = -1
        self.assertEqual(_support.validate_root(self.root), [])

    def test_28_shown(self):
        # plan item 17.2: what Daz should show where formulas add to a pose preset's own values
        twist, eye = "name://@selection/tip:?rotation/x/value", "name://@selection/l_eye:?rotation/y/value"
        m = synth.blender_to_daz_manifest()
        m["assets"][1]["shown"] = {twist: [-15.0], eye: [-3.0], "name://@selection:?scale/general/value": [1.0]}
        self.assertEqual(schema.validate_manifest(m), [])
        m["timeline"] = {"fps": 24.0, "start_frame": 1, "frame_count": 3, "current_frame": 1}
        m["assets"][1]["shown"][twist] = [-15.0, -14.0, -13.0]  # one per frame, or one for all
        self.assertEqual(schema.validate_manifest(m), [])
        cases = [
            (lambda m: m["assets"][1]["shown"].__setitem__(twist, [-15.0, -14.0]), "expected 1 or 3 values, got 2"),
            (lambda m: m["assets"][1]["shown"].__setitem__(twist, []), "expected 1 or 3 values, got 0"),
            (lambda m: m["assets"][1]["shown"].__setitem__("name://@selection#Smile:?value/value", [1.0]),
             "is not a bone's or the figure's channel URL"),
            (lambda m: m["assets"][1]["shown"].__setitem__("name://@selection/a/b:?rotation/x/value", [1.0]),
             "is not a bone's or the figure's channel URL"),
            (lambda m: m["assets"][0].__setitem__("shown", {twist: [1.0]}), "shown is only for pose assets"),
            (lambda m: m["assets"][1]["shown"].__setitem__(eye, ["x"]), "expected number"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                m = synth.blender_to_daz_manifest()
                m["timeline"] = {"fps": 24.0, "start_frame": 1, "frame_count": 3, "current_frame": 1}
                m["assets"][1]["shown"] = {twist: [-15.0], eye: [-3.0]}
                mutate(m)
                errors = schema.validate_manifest(m)
                self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")
        m = synth.blender_to_daz_manifest()
        m["assets"][1]["shown"] = {twist: [-15.0, -14.0]}  # no timeline: one value
        self.assertTrue(any("expected 1 values, got 2" in e for e in schema.validate_manifest(m)))

    def test_29_rotation_limits(self):
        # plan item 17.3: the rotation channels Daz limits, axis -> [min, max]
        self.root["objects"]["CubeFigure"]["skeleton"][0]["rotation_limits"] = {"x": [-30.0, 60.0], "z": [0, 0]}
        self.assertEqual(_support.validate_root(self.root), [])
        cases = [
            (lambda b: b.__setitem__("rotation_limits", {"w": [0.0, 1.0]}), "not an axis"),
            (lambda b: b.__setitem__("rotation_limits", {"x": [0.0]}), "expected [min, max]"),
            (lambda b: b.__setitem__("rotation_limits", {"x": [0.0, 1.0, 2.0]}), "expected [min, max]"),
            (lambda b: b.__setitem__("rotation_limits", {"y": [10.0, -10.0]}), "min 10.0 is above max -10.0"),
            (lambda b: b.__setitem__("rotation_limits", {"x": ["a", 1.0]}), "expected number"),
            (lambda b: b.__setitem__("rotation_limits", [[0.0, 1.0]]), "expected map"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                mutate(self.root["objects"]["CubeFigure"]["skeleton"][0])
                self.assertReported(text)

    def test_24_content_dirs(self):
        # plan item 12.2: Daz Studio's content directories, for "Blender to Daz" to save into without asking
        cases = [
            (["Daz Library"], "absolute path"),
            (["C:\\Daz Library"], "absolute path"),
            (["C:/Daz Library", "C:/Daz Library"], "listed twice"),
        ]
        for dirs, text in cases:
            with self.subTest(dirs=dirs):
                self.root = _support.sample_d2b()
                self.root["manifest"]["content_dirs"] = dirs
                self.assertReported(text)
        for dirs in ([], "absent"):  # none mapped, and packages written before the field
            self.root = _support.sample_d2b()
            if dirs == "absent":
                self.root["manifest"].pop("content_dirs")
            else:
                self.root["manifest"]["content_dirs"] = dirs
            self.assertEqual(_support.validate_root(self.root), [])
        m = synth.blender_to_daz_manifest()
        m["content_dirs"] = ["C:/Daz Library"]
        self.assertTrue(any("only a daz_to_blender package" in e for e in schema.validate_manifest(m)))

    def test_25_fitted_to(self):
        # plan item 12.4: a figure fitted to a figure the package does not carry
        cases = [
            (lambda s, f: s.__setitem__("conform_target", "CubeFigure"), "conform_target or a graft has no fitted_to"),
            (lambda s, f: s.__setitem__("graft", {"vertex_pairs": [], "hidden_faces": []}),
             "conform_target or a graft has no fitted_to"),
            (lambda s, f: f.__setitem__("vertex_count", 0), "vertex_count: must be at least 1"),
            (lambda s, f: f.__setitem__("centers", {}), "needs at least one bone"),
            (lambda s, f: f.__setitem__("samples", []), "needs at least one vertex"),
            (lambda s, f: f["samples"].reverse(), "ascending, unique and below vertex_count"),
            (lambda s, f: f["samples"].append(list(f["samples"][-1])), "ascending, unique and below vertex_count"),
            (lambda s, f: f["samples"][-1].__setitem__(0, 12), "ascending, unique and below vertex_count"),
            (lambda s, f: s["controls"][0]["inputs"][0]["source"].__setitem__("bone", "elbow"), "'elbow' is not a bone"),
            (lambda s, f: s.pop("fitted_to"), "needs a control unless its object is fitted to a figure"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                shirt = self.root["objects"]["CubeShirt"]
                mutate(shirt, shirt.get("fitted_to"))
                self.assertReported(text)
        # a prop has no fitted_to, and only a daz_to_blender package carries one
        self.root = _support.sample_d2b()
        self.hat = self.root["objects"]["Hat"]
        self.hat["fitted_to"] = self.root["objects"]["CubeShirt"]["fitted_to"]
        self.assertReported("only a figure is fitted to a figure")
        self.root = _support.sample_d2b()
        self.root["manifest"]["direction"] = "blender_to_daz"
        self.root["manifest"]["assets"] = synth.blender_to_daz_manifest()["assets"]
        self.root["manifest"].pop("content_dirs")  # rules 24 and 30 would stop the check at the manifest
        self.root["manifest"].pop("cameras")
        self.assertReported("only a daz_to_blender package carries it")
        # its controls may read the figure's bones (tip is not the shirt's), and its correctives follow that figure's
        self.root = _support.sample_d2b()
        shirt = self.root["objects"]["CubeShirt"]
        self.assertNotIn("tip", [b["name"] for b in shirt["skeleton"]])
        self.assertIsNone(next(m for m in shirt["morphs"] if m["name"] == "BendFix")["control"])
        for value in (None, "absent"):
            self.root = _support.sample_d2b()
            if value is None:
                self.root["objects"]["Hat"]["fitted_to"] = None
            else:
                self.root["objects"]["Hat"].pop("fitted_to", None)
            self.assertEqual(_support.validate_root(self.root), [])

    def test_26_updates(self):
        # plan item 14.2: a pose update carries the pose of figures already in Blender, nothing else
        def weights(f, _s):
            f["skin"]["weights"] = {"hip": [[0, 1.0]]}

        cache = copy.deepcopy(_support.sample_d2b()["objects"]["CubeFigure"]["cache"])
        cases = [
            (lambda f, s: s.pop("update"), "1 of 2 objects are updates; a package with an update holds updates only"),
            (weights, "an update has no vertices, materials, morphs or skin weights"),
            (lambda f, s: f.__setitem__("morphs", copy.deepcopy(synth.cube_figure()["morphs"][:1])),
             "an update has no vertices, materials, morphs or skin weights"),
            (lambda f, s: s.__setitem__("parent", "CubeFigure"), "an update has parent and graft null"),
            (lambda f, s: f.__setitem__("cache", copy.deepcopy(cache)), "cache: an update has none"),
            (lambda f, s: f.__setitem__("update_of", None), "an update has it exactly when its conform_target is null"),
            (lambda f, s: s.__setitem__("update_of", copy.deepcopy(f["update_of"])),
             "an update has it exactly when its conform_target is null"),
            (lambda f, s: f["update_of"].__setitem__("samples", []), "needs at least one vertex"),
            (lambda f, s: f["update_of"].__setitem__("centers", {}), "needs at least one bone"),
            (lambda f, s: f.__setitem__("update", "shape"), "update"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _update_sample()
                self.assertEqual(_support.validate_root(self.root), [])
                mutate(self.root["objects"]["CubeFigure"], self.root["objects"]["CubeShirt"])
                self.assertReported(text)
        # only an update names a figure, only a figure is updated, and only towards Blender
        self.root = _support.sample_d2b()
        self.root["objects"]["Hat"]["update_of"] = synth.fitted_to_of(self.root["objects"]["CubeFigure"])
        self.assertReported("only an update names the figure it updates")
        self.root = _support.sample_d2b()
        self.root["objects"]["Hat"]["update"] = "pose"
        self.assertReported("only a figure is updated")
        self.root = _update_sample()
        self.root["manifest"]["direction"] = "blender_to_daz"
        self.root["manifest"]["assets"] = synth.blender_to_daz_manifest()["assets"]
        self.assertReported("only a daz_to_blender package carries updates")
        # null and absent mean "not an update"
        for value in (None, "absent"):
            self.root = _support.sample_d2b()
            for key in ("update", "update_of"):
                if value is None:
                    self.root["objects"]["Hat"][key] = None
                else:
                    self.root["objects"]["Hat"].pop(key, None)
            self.assertEqual(_support.validate_root(self.root), [])

    def test_26_slider_updates(self):
        # plan item 14.3: a slider update carries the expression morphs and controls of the sliders it adds
        fam = synth.cube_slider_family()
        corrective = copy.deepcopy(fam["CubeFigure"]["morphs"][1])
        pose = synth.pose_update_package(*synth.cube_figure_package(sliders=True, shirt=True))[1]["CubeShirt"]

        def no_sliders(f, _s):
            for c in f["controls"]:
                c["slider"] = False

        cases = [
            (lambda f, s: f.__setitem__("materials", copy.deepcopy(fam["CubeFigure"]["materials"])),
             "an update has no vertices, materials or skin weights"),
            (lambda f, s: s["skin"].__setitem__("weights", {"upper": [[0, 1.0]]}),
             "an update has no vertices, materials or skin weights"),
            (lambda f, s: f["morphs"].append(corrective), "a slider update carries expression morphs only"),
            (lambda f, s: f["source"].__setitem__("vertex_count", 0), "names the vertex count of its mesh"),
            (lambda f, s: f["source"].__setitem__("vertex_count", 10), "vertex"),  # Grin moves vertices 8-11
            (lambda f, s: f.__setitem__("animation", {"world_matrices": [], "channels": []}), "a slider update has none"),
            (no_sliders, "a slider update of a figure has at least one slider"),
            (lambda f, s: s.__setitem__("update_of", copy.deepcopy(f["update_of"])),
             "an update has it exactly when its conform_target is null"),
            (lambda f, s: s.update(pose), "updates of kinds pose, sliders; a package holds one kind"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _slider_update_sample()
                self.assertEqual(_support.validate_root(self.root), [])
                mutate(self.root["objects"]["CubeFigure"], self.root["objects"]["CubeShirt"])
                self.assertReported(text)
        # a fitted figure's update may have no slider of its own (it reads the figure's)
        self.root = _slider_update_sample()
        self.assertFalse(any(c["slider"] for c in self.root["objects"]["CubeShirt"]["controls"]))
        self.assertEqual(_support.validate_root(self.root), [])

    def test_30_cameras(self):
        # plan item 19.1: Daz's cameras, alone or with objects
        def two_active(c, cams):
            cams[1]["active"] = True

        cases = [
            (lambda c, cams: c.__setitem__("parent", "Nobody"), "'Nobody' is not an object in the package"),
            (lambda c, cams: c.__setitem__("id", "Hat"), "duplicate id 'Hat'"),
            (lambda c, cams: cams[1].__setitem__("id", c["id"]), "duplicate id"),
            (lambda c, cams: c.__setitem__("id", "a/b"), "may use only"),
            (lambda c, cams: c.__setitem__("focal_length", 0.0), "focal_length: must be positive"),
            (lambda c, cams: c.__setitem__("frame_width", -36.0), "frame_width: must be positive"),
            (lambda c, cams: c.__setitem__("f_stop", 0.0), "f_stop: must be positive"),
            (lambda c, cams: c.__setitem__("focal_distance", 0.0), "focal_distance: must be positive"),
            (lambda c, cams: c.__setitem__("render_size", [800]), "render_size: expected two integers"),
            (lambda c, cams: c.__setitem__("render_size", [800, 0]), "render_size: expected two integers"),
            (lambda c, cams: c.__setitem__("render_size", [800.0, 450.0]), "expected integer"),
            (lambda c, cams: c.__setitem__("aperture_blades", -1), "aperture_blades: must not be negative"),
            (two_active, "more than one is active"),
            (lambda c, cams: cams[1].__setitem__("parent_bone", "elbow"), "'elbow' is not a bone of 'CubeFigure'"),
            (lambda c, cams: cams[1].__setitem__("parent", "Hat"), "'Hat' is not a figure"),
            (lambda c, cams: cams[1].__setitem__("parent", None), "parent_bone: needs a parent"),
            (lambda c, cams: cams[2]["animation"]["world_matrices"].pop(), "12 entries for 13 frames"),
            (lambda c, cams: cams[2]["animation"]["focal_length"].pop(), "12 entries for 13 frames"),
            (lambda c, cams: cams[2]["animation"].__setitem__("f_stop", [2.8, 2.8]), "2 entries for 13 frames"),
            (lambda c, cams: cams[2]["animation"]["focal_length"].__setitem__(3, 0.0), "values must be positive"),
            (lambda c, cams: c.__setitem__("world_matrix", c["world_matrix"][:3]), "world_matrix: expected mat4"),
            (lambda c, cams: c.__setitem__("lens", 1.0), "unknown field"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                cams = self.root["manifest"]["cameras"]
                self.assertEqual([c["id"] for c in cams], ["Shot", "Follow", "Orbit"])
                mutate(cams[0], cams)
                self.assertReported(text)
        # an animated camera needs the timeline
        self.root = _support.sample_d2b()
        del self.root["manifest"]["timeline"]
        for oid in self.root["objects"]:
            self.root["objects"][oid].pop("animation", None)
            self.root["objects"][oid].pop("cache", None)
        self.assertReported("cameras[2].animation: the manifest has no timeline")
        # cameras alone; none in updates
        self.root = _support.sample_d2b()
        self.root["manifest"]["objects"], self.root["objects"] = [], {}
        for c in self.root["manifest"]["cameras"] + self.root["manifest"]["lights"]:
            c["parent"] = None
            c.pop("parent_bone", None)
        self.assertEqual(_support.validate_root(self.root), [])
        self.root["manifest"]["cameras"] = []
        self.root["manifest"].pop("lights")
        self.root["manifest"].pop("environment")
        self.assertReported("at least one object, camera, light or an environment")
        self.root = _update_sample()
        self.root["manifest"]["cameras"] = [synth.camera("Shot", synth.look_at([0, 0, 100], [0, 0, 0]))]
        self.assertReported("a package with updates holds no cameras")
        self.root = _support.sample_d2b()
        self.root["manifest"]["cameras"][0]["name"] = ""
        self.assertReported("cameras[0].name: must not be empty")
        # towards Daz (plan item 19.3): with assets or alone, never parented (world matrices place them)
        b2d = synth.blender_to_daz_manifest()
        b2d["cameras"] = [synth.camera("Shot", synth.look_at([0, 0, 100], [0, 0, 0]))]
        self.assertEqual(schema.validate_manifest(b2d), [])
        b2d["assets"] = []
        self.assertEqual(schema.validate_manifest(b2d), [])
        b2d["cameras"][0]["parent"] = "Hat"
        self.assertIn("cameras[0].parent: a blender_to_daz camera has none (its world_matrix places it)",
                      schema.validate_manifest(b2d))
        b2d["cameras"] = []
        self.assertIn("assets: blender_to_daz needs at least one asset or camera", schema.validate_manifest(b2d))

    def test_31_lights(self):
        # plan item 19.2: Daz's lights, environment and tone mapping
        def manifest(m, key, value):
            m[key] = value

        cases = [
            (lambda m, ls: ls[0].__setitem__("parent", "Nobody"), "'Nobody' is not an object in the package"),
            (lambda m, ls: ls[1].__setitem__("id", "Shot"), "duplicate id 'Shot'"),
            (lambda m, ls: ls[1].__setitem__("id", "Hat"), "duplicate id 'Hat'"),
            (lambda m, ls: ls[2].__setitem__("id", ls[1]["id"]), "duplicate id"),
            (lambda m, ls: ls[1].__setitem__("id", "a b"), "may use only"),
            (lambda m, ls: ls[0].__setitem__("parent_bone", "elbow"), "'elbow' is not a bone of 'CubeFigure'"),
            (lambda m, ls: ls[0].__setitem__("parent", None), "lights[0].parent_bone: needs a parent"),
            (lambda m, ls: ls[1].__setitem__("flux", -1.0), "lights[1].flux: must not be negative"),
            (lambda m, ls: ls[1].__setitem__("width", -1.0), "lights[1].width: must not be negative"),
            (lambda m, ls: ls[2].__setitem__("temperature", 0.0), "temperature: must be positive"),
            (lambda m, ls: ls[2].__setitem__("color", [1.0, -0.1, 0.0]), "color: channels must not be negative"),
            (lambda m, ls: ls[0].pop("spread_angle"), "lights[0].spread_angle: a spot light needs it"),
            (lambda m, ls: ls[0].__setitem__("spread_angle", 200.0), "spread_angle: expected 0-180 degrees"),
            (lambda m, ls: ls[1].__setitem__("beam_exponent", 4.0), "are for spot lights"),
            (lambda m, ls: ls[1].__setitem__("kind", "area"), "lights[1].kind"),
            (lambda m, ls: ls[1].__setitem__("shape", "box"), "lights[1].shape"),
            (lambda m, ls: ls[1].__setitem__("illumination", "half"), "lights[1].illumination"),
            (lambda m, ls: ls[1].__setitem__("ies", "../x.ies"), "lights[1].ies: a relative path must stay"),
            (lambda m, ls: ls[1].__setitem__("ies", "C:\\x.ies"), "lights[1].ies: must be non-empty and use '/'"),
            (lambda m, ls: m["environment"].__setitem__("map", "sky.hdr"), "environment.map: a relative path"),
            (lambda m, ls: m["environment"].__setitem__("mode", "sky"), "environment.mode"),
            (lambda m, ls: m["environment"].__setitem__("intensity", -1.0), "intensity and tint must not be negative"),
            (lambda m, ls: m["tone_mapping"].__setitem__("shutter_speed", 0.0), "shutter_speed: must be positive"),
            (lambda m, ls: m["tone_mapping"].__setitem__("film_iso", -1.0), "film_iso: must not be negative"),
            (lambda m, ls: manifest(m, "environment", {"mode": "dome_only"}), "environment.intensity"),
            (lambda m, ls: m["environment"]["sun_sky"].__setitem__("latitude", 91.0), "latitude must be within"),
            (lambda m, ls: m["environment"]["sun_sky"].__setitem__("time", 86400.0), "time must be within"),
            (lambda m, ls: m["environment"]["sun_sky"].__setitem__("day", 1.5), "sun_sky.day"),
            (lambda m, ls: m["environment"]["sun_sky"].__setitem__("sun_disk_intensity", -0.5),
             "sun_disk_intensity not negative"),
            (lambda m, ls: ls[1].__setitem__("glow", 1.0), "unknown field"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                m = self.root["manifest"]
                self.assertEqual([x["id"] for x in m["lights"]], ["Key", "Panel", "Bulb", "Sun"])
                mutate(m, m["lights"])
                self.assertReported(text)
        # lights alone make a package; none in updates or towards Daz
        self.root = _support.sample_d2b()
        m = self.root["manifest"]
        m["objects"], self.root["objects"], m["cameras"] = [], {}, []
        for x in m["lights"]:
            x["parent"] = None
            x.pop("parent_bone", None)
        self.assertEqual(_support.validate_root(self.root), [])
        for key, text in (("lights", "holds no lights"), ("environment", "holds no environment"),
                          ("tone_mapping", "holds no tone mapping")):
            with self.subTest(key=key):
                self.root = _update_sample()
                sample = _support.sample_d2b()["manifest"]
                self.root["manifest"][key] = sample[key]
                if key == "lights":
                    for x in sample["lights"]:
                        x["parent"] = None
                        x.pop("parent_bone", None)
                self.assertReported(text)
                b2d = synth.blender_to_daz_manifest()
                b2d[key] = sample[key]
                self.assertTrue(any(f"{key}: only a daz_to_blender package carries it" in e
                                    for e in schema.validate_manifest(b2d)))

    def test_30_look_at(self):
        # synth.look_at: an orthonormal frame at the eye, -Z towards the target, X level without roll
        m = synth.look_at([30.0, 40.0, 120.0], [0.0, 10.0, 0.0], 0.0)
        cols = [[m[r][c] for r in range(3)] for c in range(3)]
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(sum(a * b for a, b in zip(cols[i], cols[j])), 1.0 if i == j else 0.0)
        d = [0.0 - 30.0, 10.0 - 40.0, 0.0 - 120.0]
        n = sum(v * v for v in d) ** 0.5
        for k in range(3):
            self.assertAlmostEqual(-cols[2][k], d[k] / n)
        self.assertAlmostEqual(cols[0][1], 0.0)
        self.assertEqual([m[r][3] for r in range(3)], [30.0, 40.0, 120.0])
        rolled = synth.look_at([30.0, 40.0, 120.0], [0.0, 10.0, 0.0], 90.0)
        for k in range(3):  # 90 degrees: X becomes the old Y
            self.assertAlmostEqual(rolled[k][0], m[k][1])

    def test_node(self):
        self.assertEqual(self.fig["node"]["rotation_order"], synth.NODE_ROTATION_ORDER)
        cases = [
            (lambda n: n.__setitem__("rotation_order", "XXY"), "rotation_order"),
            (lambda n: n.pop("center"), "center"),
            (lambda n: n.__setitem__("orientation", [1.0, 0.0, 0.0]), "orientation"),
        ]
        for mutate, text in cases:
            with self.subTest(text=text):
                self.root = _support.sample_d2b()
                mutate(self.root["objects"]["CubeFigure"]["node"])
                self.assertReported(text)
        for value in (None, "absent"):  # packages written before Object.node
            self.root = _support.sample_d2b()
            if value is None:
                self.root["objects"]["CubeFigure"]["node"] = None
            else:
                self.root["objects"]["CubeFigure"].pop("node")
            self.assertEqual(_support.validate_root(self.root), [])

    def test_numbers_reject_bool_and_nan(self):
        self.fig["morphs"][0]["value"] = True
        self.assertReported("expected number")
        self.root = _support.sample_d2b()
        self.root["objects"]["CubeFigure"]["morphs"][0]["value"] = float("nan")
        self.assertReported("expected number")


class BlockCheckTest(unittest.TestCase):
    """Plan item 15.1: lists checked as a whole give the errors the item-by-item checks give."""

    BAD = (True, False, None, "x", float("inf"), float("-inf"), float("nan"), 10 ** 400, -1, -0.5, 1.5, 2, [], [1.0],
           [1, 2, 3, 4, 5], {"a": 1})

    @staticmethod
    def _arrays(root):
        """(path, type) of the sample's lists of a type checked as a whole."""
        fig = root["objects"]["CubeFigure"]
        mesh = fig["mesh"]
        out = [(("mesh", "vertices"), "vec3"), (("mesh", "faces"), "polygon"),
               (("mesh", "face_group_indices"), "integer"), (("mesh", "face_materials"), "integer"),
               (("mesh", "face_groups"), "string"), (("mesh", "uv_sets", 0, "coords"), "vec2"),
               (("mesh", "uv_sets", 0, "face_indices"), "array<integer>")]
        out += [(("skin", "weights", bone), "weight") for bone in fig["skin"]["weights"]]
        out += [(("morphs", i, "deltas"), "delta") for i, m in enumerate(fig["morphs"]) if m["deltas"]]
        assert mesh["uv_sets"] and out
        return out

    @staticmethod
    def _get(fig, path):
        for k in path:
            fig = fig[k]
        return fig

    @staticmethod
    def _item_by_item(root):
        real = schema._block_ok
        schema._block_ok = lambda values, type_: False
        try:
            return _support.validate_root(root)
        finally:
            schema._block_ok = real

    def test_valid_lists_pass_as_a_whole(self):
        root = _support.sample_d2b()
        fig = root["objects"]["CubeFigure"]
        for path, type_ in self._arrays(root):
            with self.subTest(path=path):
                self.assertTrue(schema._block_ok(self._get(fig, path), type_))
        self.assertEqual(_support.validate_root(root), [])
        self.assertEqual(self._item_by_item(root), [])

    def test_same_errors_as_item_by_item(self):
        import random
        rnd = random.Random(1501)
        reported = 0
        for n in range(600):
            root = _support.sample_d2b()
            fig = root["objects"]["CubeFigure"]
            path, _type = rnd.choice(self._arrays(root))
            values = self._get(fig, path)
            i = rnd.randrange(len(values))
            bad = copy.deepcopy(rnd.choice(self.BAD))
            how = rnd.randrange(4)
            if how == 0 or not isinstance(values[i], list) or not values[i]:
                values[i] = bad
            elif how == 1:
                values[i][rnd.randrange(len(values[i]))] = bad
            elif how == 2:
                values[i].append(bad)
            else:
                values[i].pop()
            with self.subTest(n=n, path=path, how=how, bad=repr(bad)[:20]):
                errors = _support.validate_root(root)
                self.assertEqual(errors, self._item_by_item(root))
                reported += bool(errors)
        self.assertGreater(reported, 400)

    def test_whole_list_ranges(self):
        """The index checks of rules 5, 7 and 9 that look at a whole list first still name the first bad item."""
        cases = (
            (lambda f: f["mesh"]["face_group_indices"].__setitem__(1, -1), ".mesh.face_group_indices[1]: -1 out of"),
            (lambda f: f["mesh"]["face_materials"].__setitem__(2, 9), ".mesh.face_materials[2]: 9 out of range"),
            (lambda f: f["mesh"]["faces"][3].__setitem__(1, 999), ".mesh.faces[3]: vertex index 999 out of range"),
            (lambda f: f["mesh"]["uv_sets"][0]["face_indices"][2].__setitem__(0, -1),
             ".mesh.uv_sets[0].face_indices[2]: index out of range"),
            (lambda f: f["mesh"]["uv_sets"][0]["face_indices"][4].append(0),
             ".mesh.uv_sets[0].face_indices[4]: 5 corners"),
            (lambda f: f["skin"]["weights"]["lower"].append([500, 0.5]), "vertex index 500 out of range"),
            (lambda f: f["morphs"][0]["deltas"].append([500, 0.0, 0.0, 0.0]), ".deltas: vertex index out of range"),
        )
        for mutate, text in cases:
            with self.subTest(text=text):
                root = _support.sample_d2b()
                mutate(root["objects"]["CubeFigure"])
                errors = _support.validate_root(root)
                self.assertTrue(any(text in e for e in errors), f"{text!r} not in {errors}")


if __name__ == "__main__":
    unittest.main()
