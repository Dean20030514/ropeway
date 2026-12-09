# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Searching content directories for .duf files (src/dbmcp/content.py, protocol/SPEC.md rule S15)."""

import gzip
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

import _support  # noqa: F401  (puts src on the path)
from dbmcp import content


def duf(asset_type=None, pad=0):
    info = {"id": "/x.duf", "type": asset_type} if asset_type else {"id": "/x.duf"}
    return json.dumps({"file_version": "0.6.0.0", "asset_info": info, "filler": "x" * pad}).encode()


class ContentTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="dbmcp-content-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def put(self, rel, data=b"", gz=False, base=None):
        path = os.path.join(base or self.root, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(gzip.compress(data) if gz else data)
        return path

    def test_read_type(self):
        # rule S15: the asset type from the first bytes, gzip or plain
        self.assertEqual(content.read_type(self.put("a.duf", duf("preset_pose"))), "preset_pose")
        self.assertEqual(content.read_type(self.put("b.duf", duf("wearable"), gz=True)), "wearable")
        self.assertIsNone(content.read_type(self.put("c.duf", duf())))  # no type: no kind
        self.assertIsNone(content.read_type(self.put("d.duf", b"\x1f\x8bnot gzip at all")))
        self.assertIsNone(content.read_type(os.path.join(self.root, "missing.duf")))
        big = self.put("e.duf", gzip.compress(duf("figure", pad=200000))[:3000])  # a cut gzip stream still has its head
        self.assertEqual(content.read_type(big), "figure")
        self.assertEqual((content.kind_of("preset_pose"), content.kind_of("prop"), content.kind_of("preset_puppeteer"),
                          content.kind_of(None)), ("pose", "prop", "other", None))

    def test_walk(self):
        # rule S15: user-facing .duf files only; Daz Studio's data and Poser's Runtime folders are left out at the top
        for rel in ("People/Genesis 9/Genesis 9.duf", "People/Genesis 9/G9.DUF", "People/x.dsf", "data/a/b.duf",
                    "Runtime/Libraries/c.duf", ".git/d.duf", "Props/.hidden/e.duf", "Props/data/f.duf", "top.duf"):
            self.put(rel)
        self.assertEqual(sorted(content.walk(self.root)),
                         ["/People/Genesis 9/G9.DUF", "/People/Genesis 9/Genesis 9.duf", "/Props/data/f.duf"])
        self.assertEqual(content.walk(os.path.join(self.root, "missing")), [])

    def test_search(self):
        # rule S15: every word in the path, file-name words first, then shorter paths; types read only for hits
        self.put("People/Genesis 9/Poses/Sitting/Sit 01.duf", duf("preset_pose"), gz=True)
        self.put("People/Genesis 9/Poses/Sit.duf", duf("preset_pose"))
        self.put("People/Genesis 9/Genesis 9.duf", duf("figure"))
        self.put("People/Genesis 9/Clothing/Sit Skirt.duf", duf("wearable"))
        other = tempfile.mkdtemp(prefix="dbmcp-content-")
        self.addCleanup(shutil.rmtree, other, True)
        self.put("Props/Chair Sit.duf", duf("prop"), base=other)
        index = content.Index()
        found = index.search([self.root, other], "SIT genesis")
        self.assertEqual([r["path"] for r in found["results"]],
                         ["/People/Genesis 9/Poses/Sit.duf", "/People/Genesis 9/Clothing/Sit Skirt.duf",
                          "/People/Genesis 9/Poses/Sitting/Sit 01.duf"])
        self.assertEqual((found["files_indexed"], found["matched"], found["opened"], found["more"]), (5, 3, 3, False))
        # rule S20: the kind, the type only when the kind does not say it, the directory only when there are several
        self.assertEqual([{k: r[k] for k in r if k != "path"} for r in found["results"]],
                         [{"kind": "pose", "directory": 0}, {"kind": "wearable", "directory": 0},
                          {"kind": "pose", "directory": 0}])
        chairs = index.search([self.root, other], "sit", kind="prop")
        self.assertEqual(chairs["results"], [{"path": "/Props/Chair Sit.duf", "kind": "prop", "directory": 1}])
        self.assertEqual(index.search([other], "chair")["results"], [{"path": "/Props/Chair Sit.duf", "kind": "prop"}])
        # a base figure and a character preset: the kind is the same, loading them is not
        self.assertEqual(index.search([self.root], "genesis", kind="character")["results"],
                         [{"path": "/People/Genesis 9/Genesis 9.duf", "kind": "character", "type": "figure"}])
        self.put("Props/Chair Odd.duf", duf("something_new"), base=other)
        self.put("Props/Chair None.duf", duf(None), base=other)
        self.assertEqual(content.Index().search([other], "chair odd")["results"],  # a new index: the list is kept
                         [{"path": "/Props/Chair Odd.duf", "kind": "other", "type": "something_new"}])
        self.assertEqual(content.Index().search([other], "chair none")["results"],
                         [{"path": "/Props/Chair None.duf", "kind": None, "type": None}])
        first = index.search([self.root, other], "sit", max_results=1)
        self.assertEqual((len(first["results"]), first["more"]), (1, True))
        self.assertEqual(index.search([self.root], "zebra")["results"], [])
        with mock.patch.object(content, "MAX_HEADERS", 2):  # a kind no file has: the opening stops
            capped = index.search([self.root, other], "sit", kind="camera")
        self.assertEqual((capped["opened"], capped["results"], capped["more"]), (2, [], True))

    def test_cache(self):
        # rule S15: the file list is kept for INDEX_TTL_S per set of directories
        now = [0.0]
        index = content.Index(ttl_s=600, clock=lambda: now[0])
        self.put("a.duf")
        self.put("A/a.duf")
        self.assertEqual(index.search([self.root], "a")["files_indexed"], 1)
        self.put("A/b.duf")
        now[0] = 599
        self.assertEqual(index.search([self.root], "a")["files_indexed"], 1)
        now[0] = 601
        self.assertEqual(index.search([self.root], "a")["files_indexed"], 2)
        other = tempfile.mkdtemp(prefix="dbmcp-content-")
        self.addCleanup(shutil.rmtree, other, True)
        self.assertEqual(index.search([self.root, other], "a")["files_indexed"], 2)  # new directories: rebuilt
        self.put("B/c.duf", base=other)
        self.assertEqual(index.search([other], "c")["files_indexed"], 1)


if __name__ == "__main__":
    unittest.main()
