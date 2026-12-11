# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""DSON morph assets and pose presets, checked against the shapes of files Daz Studio ships (SPEC.md)."""

import gzip
import os
import re
import tempfile
import unittest

import _support
from dbb_format import dson, schema, synth

G9_GEOMETRY = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1"

# Key sets seen in Genesis 9 morph assets and pose presets that Daz Studio ships (2026-12-04, SPEC.md).
DSF_TOP = {"file_version", "asset_info", "modifier_library", "scene"}
ASSET_INFO = {"id", "type", "contributor", "revision", "modified"}
MODIFIER = {"id", "name", "parent", "presentation", "channel", "group", "morph"}
PRESENTATION = {"type", "label", "description", "icon_large", "colors"}
CHANNEL_REQUIRED = {"id", "type", "name", "label", "value", "min", "max", "clamped", "display_as_percent", "step_size"}
BONE_URL = re.compile(r"^name://@selection/[^:/?#]+:\?(rotation|translation|scale)/(x|y|z|general)/value$")
FIGURE_URL = re.compile(r"^name://@selection:\?(rotation|translation|scale)/(x|y|z|general)/value$")
MORPH_URL = re.compile(r"^name://@selection#[A-Za-z0-9_.~%-]+:\?value/value$")


class UrlTest(unittest.TestCase):
    def test_quote_like_daz(self):
        self.assertEqual(dson.quote("/data/Daz 3D/Genesis 9/Base/Genesis9.dsf"),
                         "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf")
        self.assertEqual(dson.split_url(G9_GEOMETRY), ("/data/Daz 3D/Genesis 9/Base/Genesis9.dsf", "Genesis9-1"))

    def test_morph_location(self):
        content = os.path.join("C:", os.sep, "Content")
        path, asset_id = dson.morph_asset_location(content, G9_GEOMETRY, "MyBulge")
        self.assertEqual(path, os.path.join(content, "data", "Daz 3D", "Genesis 9", "Base", "Morphs",
                                            "DazBlenderBridge", "MyBulge.dsf"))
        self.assertEqual(asset_id, "/data/Daz%203D/Genesis%209/Base/Morphs/DazBlenderBridge/MyBulge.dsf")

    def test_bad_names_and_urls(self):
        for name in ("my morph", "../x", "", "a/b", "é"):
            with self.assertRaises(dson.DsonError, msg=name):
                dson.morph_asset_location("C:/c", G9_GEOMETRY, name)
        for author in ("..", "a/b", " lead", "trail."):
            with self.assertRaises(dson.DsonError, msg=author):
                dson.morph_asset_location("C:/c", G9_GEOMETRY, "Ok", author=author)
        for url in ("/data/x.dsf", "/Runtime/x.dsf#a", "/data/x.duf#a", "Genesis9-1"):
            with self.assertRaises(dson.DsonError, msg=url):
                dson.morph_asset_location("C:/c", url, "Ok")

    def test_content_asset_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "People", "My Poses", "Bend.duf")
            self.assertEqual(dson.content_asset_id(tmp, path), "/People/My%20Poses/Bend.duf")
            with self.assertRaises(dson.DsonError):
                dson.content_asset_id(os.path.join(tmp, "People"), os.path.join(tmp, "Other", "x.duf"))

    def test_file_url(self):
        # a Windows path with a drive stays what it is on any system (CI runs on Linux, plan item 16.1)
        self.assertEqual(dson.file_url("C:/Tex/a b.png"), "/C%3A/Tex/a%20b.png")
        self.assertEqual(dson.file_url("C:\\Tex\\sub\\..\\x.png"), "/C%3A/Tex/x.png")
        with tempfile.TemporaryDirectory() as tmp:
            here = os.path.abspath(os.path.join(tmp, "t.png")).replace("\\", "/").lstrip("/")
            self.assertEqual(dson.file_url(os.path.join(tmp, "t.png")), "/" + dson.quote(here))


class DeltaTest(unittest.TestCase):
    def test_sparse_and_threshold(self):
        base = [[0, 0, 0], [1, 1, 1], [2, 2, 2]]
        edited = [[0, 0, 0], [1, 1.5, 1], [2, 2, 2 + 1e-7]]
        self.assertEqual(dson.compute_deltas(base, edited), [[1, 0, 0.5, 0]])

    def test_vertex_count_mismatch(self):
        with self.assertRaises(dson.MorphMismatch) as cm:
            dson.compute_deltas([[0, 0, 0]] * 4, [[0, 0, 0]] * 5)
        self.assertIn("5 vertices but the original has 4", str(cm.exception))

    def test_topology_fingerprint(self):
        faces = synth.cube_figure()["mesh"]["faces"]
        fp = dson.topology_fingerprint(12, faces)
        self.assertRegex(fp, r"^[0-9a-f]{40}$")
        self.assertEqual(fp, dson.topology_fingerprint(12, [list(f) for f in faces]))
        # renumbered vertices, another face order, a rotated face start, another count: all differ
        swapped = [[{0: 1, 1: 0}.get(v, v) for v in f] for f in faces]
        self.assertNotEqual(fp, dson.topology_fingerprint(12, swapped))
        self.assertNotEqual(fp, dson.topology_fingerprint(12, faces[::-1]))
        self.assertNotEqual(fp, dson.topology_fingerprint(12, [faces[0][1:] + faces[0][:1]] + faces[1:]))
        self.assertNotEqual(fp, dson.topology_fingerprint(13, faces))
        # a split face with the same flat index list must not collide
        self.assertNotEqual(dson.topology_fingerprint(4, [[0, 1, 2, 3]]),
                            dson.topology_fingerprint(4, [[0, 1], [2, 3]]))


class MorphAssetTest(unittest.TestCase):
    def make(self, **kw):
        args = dict(asset_id="/data/x/Morphs/A/M.dsf", geometry_url=G9_GEOMETRY, name="M", label="My Morph",
                    group="/Morphs/Custom", vertex_count=25182, deltas=[[3, 0.0, 0.1, 0.0]],
                    modified="2026-12-04T00:00:00Z")
        args.update(kw)
        return dson.morph_dsf(**args)

    def test_shape_matches_daz_files(self):
        d = self.make()
        self.assertEqual(set(d), DSF_TOP)
        self.assertEqual(d["file_version"], "0.6.1.0")
        self.assertEqual(set(d["asset_info"]), ASSET_INFO)
        self.assertEqual(d["asset_info"]["type"], "modifier")
        (mod,) = d["modifier_library"]
        self.assertEqual(set(mod), MODIFIER)
        self.assertEqual(mod["parent"], G9_GEOMETRY)
        self.assertEqual(set(mod["presentation"]), PRESENTATION)
        self.assertEqual(mod["presentation"]["type"], "Modifier/Shape")
        self.assertLessEqual(CHANNEL_REQUIRED, set(mod["channel"]))
        self.assertEqual(mod["channel"]["id"], "value")
        self.assertEqual(mod["morph"], {"vertex_count": 25182, "deltas": {"count": 1, "values": [[3, 0.0, 0.1, 0.0]]}})
        # the instance id differs from the library id ("<name>-1", as in Daz's Genesis 9 morphs, rechecked
        # 2026-12-05): the same id twice makes Daz report "Duplicate id" and drop the modifier when merging the file
        self.assertEqual(d["scene"], {"modifiers": [{"id": "M-1", "url": "#M"}]})

    def test_bad_input(self):
        for kw in (dict(name="bad name"), dict(group="Morphs"), dict(deltas=[[25182, 0, 0, 0]]),
                   dict(deltas=[[0, float("nan"), 0, 0]]), dict(min_value=1.0, max_value=0.0)):
            with self.assertRaises(dson.DsonError, msg=kw):
                self.make(**kw)

    def test_write_and_read(self):
        d = self.make()
        with tempfile.TemporaryDirectory() as tmp:
            for compress in (False, True):
                path = os.path.join(tmp, "sub", f"m{int(compress)}.dsf")
                dson.write_dson(path, d, compress=compress)
                with open(path, "rb") as f:
                    self.assertEqual(f.read(2) == b"\x1f\x8b", compress)
                self.assertEqual(dson.read_dson(path), d)
            # gzip output is reproducible (no timestamp)
            with open(os.path.join(tmp, "sub", "m1.dsf"), "rb") as f:
                self.assertEqual(gzip.decompress(f.read()).decode("utf-8")[:16], '{"file_version":')


class PoseTest(unittest.TestCase):
    def test_urls_and_keys(self):
        fig = synth.cube_figure()
        d = dson.pose_duf("/People/P/Bend.duf", fig["pose"], figure={"rotation": [0, 90, 0]},
                          morphs={"Stretch": 0.25, "Manic EF 01": 1.0}, modified="2026-12-04T00:00:00Z")
        self.assertEqual(d["file_version"], "0.6.0.0")
        self.assertEqual(set(d["asset_info"]), ASSET_INFO)
        self.assertEqual(d["asset_info"]["type"], "preset_pose")
        anims = d["scene"]["animations"]
        # per bone: 3 rotation + 3 translation + 3 scale + general scale
        self.assertEqual(len(anims), 3 + len(fig["pose"]) * 10 + 2)
        for a in anims:
            self.assertTrue(BONE_URL.match(a["url"]) or FIGURE_URL.match(a["url"]) or MORPH_URL.match(a["url"]),
                            a["url"])
            self.assertEqual(len(a["keys"]), 1)
            self.assertEqual(a["keys"][0][0], 0)
        urls = {a["url"]: a["keys"][0][1] for a in anims}
        self.assertEqual(urls["name://@selection/upper:?rotation/x/value"], 30.0)
        self.assertEqual(urls["name://@selection:?rotation/y/value"], 90)
        self.assertEqual(urls["name://@selection#Stretch:?value/value"], 0.25)
        # encoded as in Genesis 9's own expression presets (People/Genesis 9/Expressions, read 2026-12-06)
        self.assertEqual(urls["name://@selection#Manic%20EF%2001:?value/value"], 1.0)
        self.assertEqual(urls["name://@selection/lower:?scale/general/value"], 1.0)

    def test_bad_input(self):
        with self.assertRaises(dson.DsonError):
            dson.pose_duf("/p.duf", [{"bone": "a:b", "rotation": [0, 0, 0]}])
        with self.assertRaises(dson.DsonError):
            dson.pose_duf("/p.duf", [{"bone": "a", "rotation": [0, float("inf"), 0]}])
        for name in ("", " ", "a:b", "a/b", "a?b", "a#b", "a\nb"):
            with self.assertRaises(dson.DsonError, msg=repr(name)):
                dson.pose_duf("/p.duf", [], morphs={name: 1.0})


class ShapePresetTest(unittest.TestCase):
    """Plan item 21.2c: shaped as the shape presets Daz Studio saves (file_version 0.6.0.0, asset_info type
    preset_shape, scene.animations of modifier values only, keys [[0, value]], 0 values included; read only from
    Genesis 3 Female character shape presets in the user's library, 2026-12-11)."""

    def test_shape(self):
        d = dson.shape_duf("/People/P/Shapes/A/P%20shape.duf", {"Tall": 0.5, "Wide Hips": 0.0, "Size": -0.25},
                           modified="2026-12-11T00:00:00Z")
        self.assertEqual(set(d), {"file_version", "asset_info", "scene"})
        self.assertEqual(d["file_version"], "0.6.0.0")
        self.assertEqual(set(d["asset_info"]), ASSET_INFO)
        self.assertEqual(d["asset_info"]["type"], "preset_shape")
        self.assertEqual(set(d["scene"]), {"animations"})
        anims = d["scene"]["animations"]
        for a in anims:
            self.assertEqual(set(a), {"url", "keys"})
            self.assertTrue(MORPH_URL.match(a["url"]), a["url"])
            self.assertEqual(len(a["keys"]), 1)
            self.assertEqual(a["keys"][0][0], 0)
        self.assertEqual({a["url"]: a["keys"][0][1] for a in anims}, {
            "name://@selection#Tall:?value/value": 0.5, "name://@selection#Wide%20Hips:?value/value": 0.0,
            "name://@selection#Size:?value/value": -0.25})

    def test_bad_input(self):
        with self.assertRaises(dson.DsonError):
            dson.shape_duf("/p.duf", {})
        for name in ("", "a:b", "a#b"):
            with self.assertRaises(dson.DsonError, msg=repr(name)):
                dson.shape_duf("/p.duf", {name: 1.0})
        with self.assertRaises(dson.DsonError):
            dson.shape_duf("/p.duf", {"Tall": float("nan")})


class AnimatedPoseTest(unittest.TestCase):
    """Plan item 10.2 (format/SPEC.md "Animation"): one key per frame at frame / fps, one key for a constant."""

    @staticmethod
    def frames(count, start=0):
        out = []
        for i in range(count):
            f = start + i
            out.append({"bones": [{"bone": "lower", "rotation": [0.0, 10.0 * f, 0.0], "translation": [0.0, 0.0, 0.0],
                                   "scale": [1.0, 1.0, 1.0], "general_scale": 1.0}],
                        "figure": {"rotation": [0.0, 0.0, 0.0], "translation": [2.0 * f, 0.0, 0.0],
                                   "scale": [1.0, 1.0, 1.0], "general_scale": 1.0},
                        "morphs": {"Smile": 0.5 + 1e-9 * f, "Happy": 0.1 * f}})
        return out

    def test_keys(self):
        d = dson.animated_pose_duf("/People/P/Walk.duf", self.frames(4, start=3), 24.0, 3,
                                   modified="2026-12-07T00:00:00Z")
        self.assertEqual(d["asset_info"]["type"], "preset_pose")
        anims = {a["url"]: a["keys"] for a in d["scene"]["animations"]}
        self.assertEqual(len(anims), 10 + 10 + 2)
        times = [3 / 24.0, 4 / 24.0, 5 / 24.0, 6 / 24.0]
        self.assertEqual(anims["name://@selection/lower:?rotation/y/value"],
                         [[t, 10.0 * f] for t, f in zip(times, range(3, 7))])
        self.assertEqual(anims["name://@selection:?translation/x/value"], [[t, 2.0 * f] for t, f in zip(times, range(3, 7))])
        self.assertEqual(anims["name://@selection#Happy:?value/value"][1], [times[1], 0.1 * 4])
        # constant (within CONSTANT_TOLERANCE): one key at the first frame
        self.assertEqual(anims["name://@selection/lower:?rotation/x/value"], [[times[0], 0.0]])
        self.assertEqual(anims["name://@selection#Smile:?value/value"], [[times[0], 0.5 + 3e-9]])
        # the same properties and order as a single pose of the first frame
        single = dson.pose_duf("/p.duf", self.frames(1, start=3)[0]["bones"], self.frames(1, start=3)[0]["figure"],
                               self.frames(1, start=3)[0]["morphs"])
        self.assertEqual([a["url"] for a in d["scene"]["animations"]],
                         [a["url"] for a in single["scene"]["animations"]])

    def test_one_frame(self):
        d = dson.animated_pose_duf("/p.duf", self.frames(1), 30.0, 0)
        self.assertTrue(all(len(a["keys"]) == 1 and a["keys"][0][0] == 0.0 for a in d["scene"]["animations"]))

    def test_bad_input(self):
        with self.assertRaises(dson.DsonError):
            dson.animated_pose_duf("/p.duf", [], 30.0, 0)
        for fps in (0, -24.0, float("nan"), "24"):
            with self.assertRaises(dson.DsonError, msg=repr(fps)):
                dson.animated_pose_duf("/p.duf", self.frames(2), fps, 0)
        frames = self.frames(3)
        del frames[2]["morphs"]["Happy"]
        with self.assertRaises(dson.DsonError):
            dson.animated_pose_duf("/p.duf", frames, 30.0, 0)
        frames = self.frames(3)
        frames[1]["bones"][0]["rotation"][1] = float("nan")
        with self.assertRaises(dson.DsonError):
            dson.animated_pose_duf("/p.duf", frames, 30.0, 0)

    def test_shown_values(self):
        # plan item 17.2: what Daz shows where it differs from the own values, per frame or one for all frames
        shown = self.frames(3)
        own = self.frames(3)
        for i, (s, o) in enumerate(zip(shown, own)):
            s["bones"][0]["rotation"][0] = -3.0  # a constant formula part
            s["bones"][0]["rotation"][2] = 5.0 + i  # a part that changes
            o["bones"][0]["rotation"][2] = 5.0 + (i if i < 2 else 0)  # the same but at the last frame
        got = dson.shown_values(shown, own)
        self.assertEqual(got, {"name://@selection/lower:?rotation/x/value": [-3.0],
                               "name://@selection/lower:?rotation/z/value": [5.0, 6.0, 7.0]})
        # the figure node's channels count too; a pose the same as its own values has none
        own[0]["figure"]["translation"][1] = 1.0
        self.assertIn("name://@selection:?translation/y/value", dson.shown_values(shown[:1], own[:1]))
        self.assertEqual(dson.shown_values(own, own), {})


def _prop_mesh():
    """A pentagon and a quad sharing the edge 1-2; vertex 1 has another UV in the quad (a seam), vertex 2 the same
    UV value under another index."""
    verts = [[0, 0, 0], [2, 0, 0], [2, 2, 0], [1, 3, 0], [0, 2, 0], [4, 0, 0], [4, 2, 0]]
    coords = [[0, 0], [0.5, 0], [0.5, 0.5], [0.25, 0.75], [0, 0.5], [0.6, 0], [1, 0], [1, 0.5], [0.5, 0.5]]
    return {"vertices": verts, "faces": [[0, 1, 2, 3, 4], [1, 5, 6, 2]], "face_groups": ["Shirt"],
            "face_group_indices": [0, 0], "face_materials": [0, 1],
            "uv": {"name": "Blender UVs", "coords": coords, "face_indices": [[0, 1, 2, 3, 4], [5, 6, 7, 8]]}}


class PropTest(unittest.TestCase):
    """Clothing props (format/SPEC.md "DSON assets written by Blender to Daz", static prop): the shape of scene files
    Daz Studio saves with a prop inside, as loaded in Daz Studio 6.26 by tests/daz/probe_clothing.dsa."""

    def make(self, mesh=None, materials=None):
        mats = materials if materials is not None else [
            ("Cloth", dson.uber_channels(base_color=(0.1, 0.2, 0.6), base_image="C:/Tex/cloth col.png",
                                         roughness=0.7, normal_image="C:/Tex/n.png", normal_strength=0.5)),
            ("Trim", dson.uber_channels())]
        return dson.prop_duf("/C%3A/Pkg/clothing/Shirt-1.duf", "Shirt", "Shirt", mesh or _prop_mesh(), mats,
                             modified="2026-12-05T00:00:00Z")

    def test_split_faces(self):
        self.assertEqual(dson.split_faces([[0, 1, 2, 3, 4], [1, 5, 6, 2], [0, 1, 2]]),
                         ([[0, 1, 2], [0, 2, 3], [0, 3, 4], [1, 5, 6, 2], [0, 1, 2]], [0, 0, 0, 1, 2]))
        with self.assertRaises(dson.DsonError):
            dson.split_faces([[0, 1]])

    def test_shape(self):
        d, source = self.make()
        self.assertEqual(source, [0, 0, 0, 1])
        self.assertEqual(set(d), {"file_version", "asset_info", "geometry_library", "node_library",
                                  "material_library", "uv_set_library", "scene"})
        self.assertEqual(d["asset_info"]["type"], "scene_subset")
        (geo,) = d["geometry_library"]
        self.assertEqual(geo["id"], "Shirt-geometry")
        self.assertEqual(geo["vertices"]["count"], 7)
        self.assertEqual(geo["polylist"]["values"],
                         [[0, 0, 0, 1, 2], [0, 0, 0, 2, 3], [0, 0, 0, 3, 4], [0, 1, 1, 5, 6, 2]])
        self.assertEqual(geo["polygon_material_groups"]["values"], ["Cloth", "Trim"])
        self.assertEqual(geo["default_uv_set"], "#Blender%20UVs")
        (node,) = d["node_library"]
        self.assertEqual((node["type"], node["presentation"]["type"]), ("node", "Prop"))
        self.assertEqual([c["value"] for c in node["center_point"]], [2.0, 0.0, 0.0])  # bottom centre of the box
        scene = d["scene"]
        self.assertEqual(scene["nodes"][0]["geometries"][0]["url"], "#Shirt-geometry")
        self.assertEqual([m["groups"] for m in scene["materials"]], [["Cloth"], ["Trim"]])
        self.assertEqual(scene["uvs"][0]["parent"], "#Shirt-geometry-1")

    def test_uv_overrides(self):
        (uv,) = self.make()[0]["uv_set_library"]
        self.assertEqual(uv["vertex_count"], 7)
        # one UV per vertex (its first corner's), then the seam corner's UV as an override; equal values need none
        self.assertEqual(uv["uvs"]["values"][:7], [[0, 0], [0.5, 0], [0.5, 0.5], [0.25, 0.75], [0, 0.5], [1, 0],
                                                    [1, 0.5]])
        self.assertEqual(uv["uvs"]["values"][7:], [[0.6, 0]])
        self.assertEqual(uv["polygon_vertex_indices"], [[3, 1, 7]])

    def test_materials(self):
        d = self.make()[0]
        cloth = d["material_library"][0]
        self.assertEqual(cloth["extra"][0], {"type": "studio/material/uber_iray", "version": "1.1.0.0"})
        self.assertEqual(cloth["diffuse"]["channel"]["value"], [0.1, 0.2, 0.6])
        self.assertEqual(cloth["diffuse"]["channel"]["image_file"], "/C%3A/Tex/cloth%20col.png")
        chans = {c["channel"]["id"]: c["channel"] for c in cloth["extra"][1]["channels"]}
        self.assertEqual(chans["Glossy Roughness"]["value"], 0.7)
        self.assertEqual((chans["Glossy Layered Weight"]["value"], chans["Glossy Reflectivity"]["value"]), (1.0, 0.5))
        self.assertEqual((chans["Normal Map"]["value"], chans["Normal Map"]["image_file"]), (0.5, "/C%3A/Tex/n.png"))
        trim = {c["channel"]["id"] for c in d["material_library"][1]["extra"][1]["channels"]}
        self.assertNotIn("Normal Map", trim)  # only with an image
        inst = d["scene"]["materials"][0]
        self.assertEqual((inst["id"], inst["url"], inst["geometry"]), ("Cloth-1", "#Cloth", "#Shirt-geometry-1"))

    def test_without_uvs(self):
        mesh = _prop_mesh()
        del mesh["uv"]
        d = self.make(mesh)[0]
        self.assertNotIn("uv_set_library", d)
        self.assertNotIn("default_uv_set", d["geometry_library"][0])

    def test_bad_input(self):
        def broken(**changes):
            m = _prop_mesh()
            m.update(changes)
            return m
        for mesh in (broken(faces=[[0, 1, 7]]), broken(faces=[[0, 1, 1]]), broken(face_materials=[0, 2]),
                     broken(face_group_indices=[0]), broken(vertices=[[0, 0, float("nan")]] * 7)):
            with self.assertRaises(dson.DsonError):
                self.make(mesh)
        with self.assertRaises(dson.DsonError):
            self.make(materials=[("Cloth", {}), ("Cloth", {})])
        with self.assertRaises(dson.DsonError):
            dson.prop_duf("/x.duf", "My Shirt", "My Shirt", _prop_mesh(), [("A", {}), ("B", {})])


class BlenderToDazFlowTest(unittest.TestCase):
    """The way back with the generated figure: edited vertices -> .dsf in a content dir -> blender_to_daz manifest."""

    def test_flow(self):
        fig = synth.cube_figure()
        base = fig["mesh"]["vertices"]
        edited = [list(v) for v in base]
        edited[11][2] += 2.5
        with tempfile.TemporaryDirectory() as content:
            path, asset_id = dson.morph_asset_location(content, fig["source"]["geometry_url"], "Bulge")
            deltas = dson.compute_deltas(base, edited)
            dsf = dson.morph_dsf(asset_id, fig["source"]["geometry_url"], "Bulge", "Bulge", "/Morphs/Tests",
                                 fig["source"]["vertex_count"], deltas)
            dson.write_dson(path, dsf, compress=True)
            loaded = dson.read_dson(path)
            self.assertEqual(loaded["modifier_library"][0]["morph"]["deltas"]["values"], [[11, 0.0, 0.0, 2.5]])
            content_posix = content.replace(os.sep, "/")
            manifest = synth.blender_to_daz_manifest(content_posix)
            manifest["assets"][0]["path"] = path.replace(os.sep, "/")
            self.assertEqual(schema.validate_manifest(manifest), [])
            self.assertTrue(manifest["assets"][0]["path"].endswith(
                "/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf"))


if __name__ == "__main__":
    unittest.main()
