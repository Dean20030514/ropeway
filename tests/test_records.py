"""Mailbox records (protocol/SPEC.md "Records"): rules M3, M5, M11, M12."""

import copy
import unittest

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
