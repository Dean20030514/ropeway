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
MORPH_URL = re.compile(r"^name://@selection#[A-Za-z0-9_]+:\?value/value$")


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
                          morphs={"Stretch": 0.25}, modified="2026-12-04T00:00:00Z")
        self.assertEqual(d["file_version"], "0.6.0.0")
        self.assertEqual(set(d["asset_info"]), ASSET_INFO)
        self.assertEqual(d["asset_info"]["type"], "preset_pose")
        anims = d["scene"]["animations"]
        # per bone: 3 rotation + 3 translation + 3 scale + general scale
        self.assertEqual(len(anims), 3 + len(fig["pose"]) * 10 + 1)
        for a in anims:
            self.assertTrue(BONE_URL.match(a["url"]) or FIGURE_URL.match(a["url"]) or MORPH_URL.match(a["url"]),
                            a["url"])
            self.assertEqual(len(a["keys"]), 1)
            self.assertEqual(a["keys"][0][0], 0)
        urls = {a["url"]: a["keys"][0][1] for a in anims}
        self.assertEqual(urls["name://@selection/upper:?rotation/x/value"], 30.0)
        self.assertEqual(urls["name://@selection:?rotation/y/value"], 90)
        self.assertEqual(urls["name://@selection#Stretch:?value/value"], 0.25)
        self.assertEqual(urls["name://@selection/lower:?scale/general/value"], 1.0)

    def test_bad_input(self):
        with self.assertRaises(dson.DsonError):
            dson.pose_duf("/p.duf", [{"bone": "a:b", "rotation": [0, 0, 0]}])
        with self.assertRaises(dson.DsonError):
            dson.pose_duf("/p.duf", [{"bone": "a", "rotation": [0, float("inf"), 0]}])
        with self.assertRaises(dson.DsonError):
            dson.pose_duf("/p.duf", [], morphs={"bad name": 1.0})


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
