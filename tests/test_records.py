# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Mailbox records (protocol/SPEC.md "Records"): rules M3, M5, M11, M12, M13."""

import copy
import unittest
from unittest import mock

import _support
from dbmcp import mailbox, records


def presence():
    return {"format": records.FORMAT, "format_version": records.VERSION, "program": dict(_support.DAZ), "pid": 4242,
            "started": "2026-12-05T10:00:00.000Z", "updated": "2026-12-05T10:00:05.123Z", "busy": False,
            "tools": ["get_app_info"]}


def request():
    return {"format": records.FORMAT, "format_version": records.VERSION, "id": "20261205T100000-0a1b2c3d4e5f",
            "created": "2026-12-05T10:00:00.000Z", "deadline": "2026-12-05T10:00:55.000Z",
            "sender": dict(_support.SERVER), "sender_pid": 77, "tool": "get_app_info", "arguments": {}}


def reply():
    return {"format": records.FORMAT, "format_version": records.VERSION, "id": "20261205T100000-0a1b2c3d4e5f",
            "created": "2026-12-05T10:00:01.000Z", "program": dict(_support.DAZ), "pid": 4242, "ok": True,
            "content": [mailbox.text("hello"), mailbox.image("shot.png")], "error": None, "seconds": 0.25}


class RecordsTest(unittest.TestCase):
    def test_samples_are_valid(self):
        for record, sample in (("Presence", presence()), ("Request", request()), ("Reply", reply())):
            self.assertEqual(records.validate(sample, record), [], record)

    def test_versions_and_unknown_fields(self):
        # rule M3
        self.assertTrue(records.is_readable("0.1"))
        for other in ("0.2", "1.0", "1", "0.1.0", None, 1):
            self.assertFalse(records.is_readable(other), other)
        newer = request()
        newer["format_version"] = "0.2"
        self.assertTrue(any("format_version" in e for e in records.validate(newer, "Request", strict=False)))
        extra = request()
        extra["future_field"] = 1
        self.assertEqual(records.validate(extra, "Request", strict=False), [])
        self.assertTrue(records.validate(extra, "Request", strict=True))
        wrong = request()
        wrong["format"] = "dazblender-mailbox"
        self.assertTrue(records.validate(wrong, "Request", strict=False))

    def test_ids_and_file_names(self):
        # rule M5
        for bad in (".", "..", "", "a/b", "a\\b", "x" * 101, "a b", "é"):
            r = request()
            r["id"] = bad
            self.assertTrue(records.validate(r, "Request"), bad)
        for good in ("a", "A-b_c.d", "x" * 100):
            r = request()
            r["id"] = good
            self.assertEqual(records.validate(r, "Request"), [], good)
        for bad in (".hidden", "../x.png", "a/b.png", "a\\b.png", "", "x" * 101, "C:x.png"):
            self.assertIsNone(records.FILE_PATTERN.match(bad), bad)
        self.assertIsNotNone(records.FILE_PATTERN.match("shot-1.png"))

    def test_ok_and_error_agree(self):
        # rule M11
        r = reply()
        r["error"] = {"code": "failed", "message": "x"}
        self.assertTrue(any("must be null" in e for e in records.validate(r, "Reply")))
        r = reply()
        r["ok"] = False
        self.assertTrue(any("required when ok is false" in e for e in records.validate(r, "Reply")))
        r["error"] = {"code": "failed", "message": "x"}
        self.assertEqual(records.validate(r, "Reply"), [])
        r["error"]["code"] = "explode"
        self.assertTrue(records.validate(r, "Reply"))

    def test_content_blocks(self):
        # rule M12
        bad_blocks = [
            {"type": "text"},
            {"type": "text", "text": "a", "file": "a.png"},
            {"type": "image", "file": "a.png"},
            {"type": "image", "mime_type": "image/png"},
            {"type": "image", "file": "../a.png", "mime_type": "image/png"},
            {"type": "image", "file": "a.gif", "mime_type": "image/gif"},
            {"type": "image", "file": "a.png", "mime_type": "image/png", "text": "x"},
            {"type": "audio", "file": "a.wav"},
        ]
        for block in bad_blocks:
            r = reply()
            r["content"] = [block]
            self.assertTrue(records.validate(r, "Reply"), block)

    def test_busy_reason(self):
        # rule M13: why a program is busy; writers keep to the kinds and limits, readers accept more (M3)
        dialog = {"kind": "dialog", "title": "t" * 200, "text": "x" * 500, "buttons": ["b" * 60] * 10}
        for reason in (dialog, {"kind": "modal_operator", "operator": "TRANSFORM_OT_translate"},
                       {"kind": "tool", "tool": "render_image"}, {"kind": "cursor"}, None):
            p = presence()
            p.update(busy=reason is not None, busy_reason=reason)
            self.assertEqual(records.validate(p, "Presence"), [], reason)
        too_much = [{"kind": "weird"}, dict(dialog, title="t" * 201), dict(dialog, text="x" * 501),
                    dict(dialog, buttons=["b"] * 11), dict(dialog, buttons=["b" * 61]),
                    {"kind": "modal_operator", "operator": "o" * 101}, dict(dialog, extra=1)]
        for reason in too_much:
            p = dict(presence(), busy=True, busy_reason=reason)
            self.assertTrue(records.validate(p, "Presence"), reason)  # a writer must not write it
            self.assertEqual(records.validate(p, "Presence", strict=False), [], reason)  # a reader still reads it
        for broken in ({"title": "no kind"}, "a dialog", {"kind": 3}, dict(dialog, buttons="OK")):
            p = dict(presence(), busy=True, busy_reason=broken)
            self.assertTrue(records.validate(p, "Presence", strict=False), broken)

    def test_busy_reason_needs_no_new_version(self):
        # rule M3: an older reader, whose Presence has no busy_reason, reads a newer program's presence; a newer
        # reader reads an older program's presence, which has none
        newer = dict(presence(), busy=True, busy_reason={"kind": "dialog", "title": "Missing Files"})
        older_fields = {k: v for k, v in records.RECORDS["Presence"].items() if k != "busy_reason"}
        with mock.patch.dict(records.RECORDS, {"Presence": older_fields}):
            self.assertEqual(records.validate(newer, "Presence", strict=False), [])
            self.assertTrue(records.validate(newer, "Presence", strict=True))  # it would not write the field itself
        self.assertNotIn("busy_reason", presence())
        self.assertEqual(records.validate(presence(), "Presence"), [])

    def test_clipping_a_busy_reason(self):
        # rule M13: texts cut to their limits with an ellipsis, at most 10 buttons, only the known details
        reason = mailbox.busy_reason({"kind": "dialog", "title": "t" * 300, "text": "x" * 2000,
                                      "buttons": ["b" * 80] + [f"B{i}" for i in range(14)] + [3],
                                      "class": "DzMessageBox", "operator": None})
        self.assertEqual(reason["title"], "t" * 199 + "…")
        self.assertEqual(reason["text"], "x" * 499 + "…")
        self.assertEqual(len(reason["buttons"]), 10)
        self.assertEqual(reason["buttons"][:2], ["b" * 59 + "…", "B0"])
        self.assertEqual(set(reason), {"kind", "title", "text", "buttons"})
        self.assertEqual(records.validate(dict(presence(), busy=True, busy_reason=reason), "Presence"), [])
        self.assertEqual(mailbox.busy_reason({"kind": "cursor"}), {"kind": "cursor"})
        self.assertEqual(mailbox.busy_reason({"kind": "dialog", "title": "x" * 200})["title"], "x" * 200)
        for nothing in (None, True, "rendering", {}, {"kind": ""}, {"kind": 1}, {"title": "no kind"}):
            self.assertIsNone(mailbox.busy_reason(nothing), nothing)

    def test_base_types(self):
        p = presence()
        p["pid"] = True
        self.assertTrue(records.validate(p, "Presence"))
        p = presence()
        p["pid"] = 0
        self.assertTrue(records.validate(p, "Presence"))
        p = presence()
        p["updated"] = "2026-12-05 10:00:05"
        self.assertTrue(records.validate(p, "Presence"))
        r = request()
        r["arguments"] = []
        self.assertTrue(records.validate(r, "Request"))
        r = copy.deepcopy(reply())
        r["seconds"] = "1"
        self.assertTrue(records.validate(r, "Reply"))


if __name__ == "__main__":
    unittest.main()
