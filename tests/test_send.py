# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""send_to_blender and send_to_daz: one call exports in one app and imports in the other (protocol/SPEC.md S18).

A fake Daz Studio and a fake Blender listen on one mailbox; their export and import tools record the requests they
get, so a composite call can be compared with the two separate calls it stands for.
"""

import json
import os
import time
import unittest

import _support
from dbmcp import mailbox
from test_server import Harness, text_of

DAZ_PID, BLENDER_PID = 4242, 5252
MANIFEST = "C:/exports/G9-1/manifest.json"


def recorder(answer):
    """A fake tool that keeps each request it gets, as read from its inbox, and answers `answer(call)`."""
    seen = []

    def handler(call):
        inbox = os.path.join(call.root, "inbox")
        path = next(p for p in (os.path.join(inbox, box, call.id + ".json") for box in os.listdir(inbox))
                    if os.path.isfile(p))
        with open(path, encoding="utf-8") as f:
            seen.append(json.load(f))
        return answer(call)
    return handler, seen


def exported(call):
    return [mailbox.text(json.dumps({"manifest": MANIFEST, "folder": MANIFEST[:-14], "assets": 2,
                                     "next": "Blender: import_daz_package with this manifest"}))]


def imported(call):
    return [mailbox.text(json.dumps({"objects": ["Genesis 9", "Genesis 9 Mesh"], "collection": "G9"}))]


def failing(code, message):
    def handler(call):
        raise mailbox.ToolError(code, message)
    return handler


def same_request(a, b):
    """Two requests are the same but for their id and times (the deadline as far after its creation) and the sending
    process, which the tests check on their own (SendTest.sender)."""
    span = [mailbox.parse_utc(r["deadline"]) - mailbox.parse_utc(r["created"]) for r in (a, b)]
    strip = ("id", "created", "deadline", "sender_pid")
    return ({k: v for k, v in a.items() if k not in strip} == {k: v for k, v in b.items() if k not in strip}
            and abs(span[0] - span[1]) < 0.5)


class SendTest(unittest.TestCase):
    def setUp(self):
        self.daz = Harness(self)
        self.blender = Harness(self, app="blender", root=self.daz.root)

    def sender(self, harness):
        """The process that sends the requests of `harness`'s server: dbmcp.exe's own (plan item 30), else this one."""
        return harness.server.proc.pid if _support.EXE else os.getpid()

    def apps(self, daz=None, blender=None, blender_pid=BLENDER_PID, **kw):
        self.daz.app(pid=DAZ_PID, tools=daz)
        if blender is not None:
            self.blender.app(pid=blender_pid, tools=blender, app="blender", **kw)

    def test_send_to_blender_is_the_two_calls(self):
        # rule S18: the requests are those of the separate calls, word for word; one result for both steps
        export, sent = recorder(exported)
        load, got = recorder(imported)
        self.apps({"export_to_blender": export}, {"import_daz_package": load})
        args = {"export": {"nodes": ["Genesis 9"], "animation": True}, "import": {"subdivision": False}}
        r = self.daz.tool("send_to_blender", args, rid=1)
        self.assertFalse(r["result"]["isError"], text_of(r))
        data = json.loads(text_of(r))
        self.assertEqual(data["export"]["manifest"], MANIFEST)
        self.assertNotIn("next", data["export"])  # the second step is done: no hint to do it by hand
        self.assertEqual(data["import"]["collection"], "G9")
        self.assertEqual(data["blender_pid"], BLENDER_PID)
        self.assertNotIn("note", data)  # no versions to compare
        self.daz.tool("export_to_blender", args["export"], rid=2)
        self.blender.tool("import_daz_package", {"manifest": MANIFEST, "subdivision": False}, rid=3)
        self.assertEqual(len(sent), 2)
        self.assertEqual(len(got), 2)
        self.assertTrue(same_request(sent[0], sent[1]), (sent[0], sent[1]))
        self.assertTrue(same_request(got[0], got[1]), (got[0], got[1]))
        # both steps come from the Daz server; the direct call to Blender from the Blender server
        self.assertEqual([r["sender_pid"] for r in (sent[0], sent[1], got[0], got[1])],
                         [self.sender(self.daz)] * 3 + [self.sender(self.blender)])
        self.assertEqual(got[0]["arguments"], {"manifest": MANIFEST, "subdivision": False})

    def test_send_to_daz_is_the_two_calls(self):
        # rule S18, the other way
        export, sent = recorder(exported)
        load, got = recorder(imported)
        self.daz.app(pid=DAZ_PID, tools={"load_from_blender": load})
        self.blender.app(pid=BLENDER_PID, tools={"export_to_daz": export}, app="blender")
        args = {"export": {"object": "Genesis 9", "shape_keys": ["Smile"], "content_dir": "C:/Daz/Mine"},
                "import": {"figure": "Genesis9"}}
        r = self.blender.tool("send_to_daz", args, rid=1)
        self.assertFalse(r["result"]["isError"], text_of(r))
        self.assertEqual(json.loads(text_of(r))["daz_pid"], DAZ_PID)
        self.blender.tool("export_to_daz", args["export"], rid=2)
        self.daz.tool("load_from_blender", {"manifest": MANIFEST, "figure": "Genesis9"}, rid=3)
        self.assertTrue(same_request(sent[0], sent[1]), (sent[0], sent[1]))
        self.assertTrue(same_request(got[0], got[1]), (got[0], got[1]))
        self.assertEqual([r["sender_pid"] for r in (sent[0], sent[1], got[0], got[1])],
                         [self.sender(self.blender)] * 3 + [self.sender(self.daz)])

    @staticmethod
    def versioned(version, **data):
        """A fake tool answering `data` with DazBlenderBridge's version `version`."""
        return lambda call: [mailbox.text(json.dumps(dict(data, bridge_version=version)))]

    def test_different_bridge_versions(self):
        # rule S18: when both steps name DazBlenderBridge's version and they differ, the result tells the user to
        # install both sides from one Ferry release
        self.apps({"export_to_blender": self.versioned("0.2.0", manifest=MANIFEST)},
                  {"import_daz_package": self.versioned("0.3.0", collection="G9")})
        r = self.daz.tool("send_to_blender", {}, rid=1)
        self.assertFalse(r["result"]["isError"], text_of(r))
        data = json.loads(text_of(r))
        self.assertIn("0.2.0", data["note"])
        self.assertIn("0.3.0", data["note"])
        self.assertIn("Ferry", data["note"])

    def test_same_bridge_version_gives_no_note(self):
        # rule S18: the same version on both sides adds nothing (the other way round, send_to_daz)
        self.daz.app(pid=DAZ_PID, tools={"load_from_blender": self.versioned("0.2.0", morphs=[])})
        self.blender.app(pid=BLENDER_PID, tools={"export_to_daz": self.versioned("0.2.0", manifest=MANIFEST)},
                         app="blender")
        r = self.blender.tool("send_to_daz", {"export": {"shape_keys": ["Smile"], "content_dir": "C:/Daz/Mine"}},
                              rid=1)
        self.assertFalse(r["result"]["isError"], text_of(r))
        self.assertNotIn("note", json.loads(text_of(r)))

    def test_the_other_app_is_checked_before_exporting(self):
        # rule S18: no other app, several without a pid, a pid that is not listening, a busy one, one without the
        # import tool: refused before the first step, which never runs
        export, sent = recorder(exported)
        self.apps({"export_to_blender": export})
        cases = [("没有找到正在监听的 Blender", {}),
                 ("pid 7777", {"blender_pid": 7777})]
        load, got = recorder(imported)
        for words, extra in cases:
            r = self.daz.tool("send_to_blender", dict({"export": {}}, **extra), rid=words)
            self.assertTrue(r["result"]["isError"], text_of(r))
            self.assertIn(words, text_of(r))
            self.assertIn("没有导出", text_of(r))
        self.blender.app(pid=BLENDER_PID, tools={"import_daz_package": load}, app="blender")
        self.blender.app(pid=6262, tools={"import_daz_package": load}, app="blender")
        r = self.daz.tool("send_to_blender", {"export": {}}, rid="several")
        self.assertTrue(r["result"]["isError"])
        self.assertIn("blender_pid", text_of(r))
        self.assertIn(str(BLENDER_PID), text_of(r))
        self.assertEqual(sent, [])
        r = self.daz.tool("send_to_blender", {"export": {}, "blender_pid": 6262}, rid="chosen")
        self.assertFalse(r["result"]["isError"], text_of(r))
        self.assertEqual(json.loads(text_of(r))["blender_pid"], 6262)

    def test_busy_or_old_other_app(self):
        # rule S18 (with M13 and S11): a busy Blender, or one whose plugin lacks the import tool
        export, sent = recorder(exported)
        self.apps({"export_to_blender": export}, {"import_daz_package": imported}, busy=lambda: "rendering")
        end = time.monotonic() + 3
        while not all(p["busy"] for p in mailbox.listeners(self.daz.root, "blender")) and time.monotonic() < end:
            time.sleep(0.01)  # the fake Blender's next tick writes busy into its presence
        r = self.daz.tool("send_to_blender", {"export": {}}, rid=1)
        self.assertIn("正忙", text_of(r))
        self.assertTrue(r["result"]["isError"])
        self.blender.app(pid=6262, tools={"get_app_info": imported}, app="blender")
        r = self.daz.tool("send_to_blender", {"export": {}, "blender_pid": 6262}, rid=2)
        self.assertIn("import_daz_package", text_of(r))
        self.assertTrue(r["result"]["isError"])
        self.assertEqual(sent, [])

    def test_busy_other_app_says_why(self):
        # rule S18 (with M13): the other app's busy_reason is in the refusal, and nothing is exported
        export, sent = recorder(exported)
        reason = {"kind": "modal_operator", "operator": "WM_OT_open_mainfile"}
        self.apps({"export_to_blender": export}, {"import_daz_package": imported}, busy=lambda: reason)
        end = time.monotonic() + 3
        while not all(p["busy"] for p in mailbox.listeners(self.daz.root, "blender")) and time.monotonic() < end:
            time.sleep(0.01)
        t = text_of(self.daz.tool("send_to_blender", {"export": {}}, rid=1))
        for words in ("Blender（pid 5252） 正忙", '"WM_OT_open_mainfile"', "在 Blender 里完成或取消", "没有导出"):
            self.assertIn(words, t)
        self.assertEqual(sent, [])

    def test_arguments_are_checked_against_the_tools(self):
        # rule S18 (with S10): each group by its own tool's schema, named export.<key> / import.<key>; nothing sent
        export, sent = recorder(exported)
        self.apps({"export_to_blender": export}, {"import_daz_package": imported})
        r = self.daz.tool("send_to_blender", {"export": {"nodes": "Genesis 9", "colour": 1},
                                              "import": {"subdivision": "yes"}}, rid=1)
        self.assertTrue(r["result"]["isError"])
        for words in ("export.nodes", "export.colour", "import.subdivision"):
            self.assertIn(words, text_of(r))
        r = self.daz.tool("send_to_blender", {"export": {}, "import": {"manifest": "C:/x"}}, rid=2)
        self.assertIn("import.manifest", text_of(r))  # the server fills it in from the first step
        self.assertEqual(sent, [])

    def test_a_failed_step(self):
        # rule S18: the first step fails: nothing goes to Blender; the second fails: the package and how to retry
        load, got = recorder(imported)
        self.apps({"export_to_blender": failing("failed", "DazBlenderBridge's scripts are missing")},
                  {"import_daz_package": load})
        r = self.daz.tool("send_to_blender", {"export": {}}, rid=1)
        self.assertTrue(r["result"]["isError"])
        self.assertIn("第一步", text_of(r))
        self.assertIn("DazBlenderBridge's scripts are missing", text_of(r))
        self.assertEqual(got, [])
        self.daz.app(pid=4343, tools={"export_to_blender": exported})
        self.assertFalse(self.daz.tool("use_instance", {"pid": 4343}, rid="use")["result"]["isError"])
        self.blender.app(pid=6262, tools={"import_daz_package": failing("failed", "not in Object Mode")},
                         app="blender")
        r = self.daz.tool("send_to_blender", {"export": {}, "blender_pid": 6262}, rid=2)
        self.assertTrue(r["result"]["isError"])
        for words in ("第二步", "not in Object Mode", MANIFEST, "import_daz_package"):
            self.assertIn(words, text_of(r))

    def test_a_long_send_becomes_a_job(self):
        # rule S18 with S17: a send still running after detach_s is answered with a job; wait_for_job gives the
        # result of both steps
        def slow(call):
            time.sleep(1.0)
            return imported(call)
        self.apps({"export_to_blender": exported}, {"import_daz_package": slow})
        self.daz.server.detach_s = 0.3
        r = self.daz.tool("send_to_blender", {"export": {}}, rid=1)
        running = json.loads(text_of(r))
        self.assertEqual((running.get("status"), running.get("tool")), ("running", "send_to_blender"), running)
        r = self.daz.tool("wait_for_job", {"job": running["job"], "wait_s": 5}, rid=2)
        self.assertFalse(r["result"]["isError"], text_of(r))
        data = json.loads(text_of(r))
        self.assertEqual((data["export"]["manifest"], data["import"]["collection"], data["blender_pid"]),
                         (MANIFEST, "G9", BLENDER_PID))

    def test_an_export_without_a_manifest(self):
        # rule S18: the first step's result must name the package
        self.apps({"export_to_blender": lambda call: [mailbox.text("done")]}, {"import_daz_package": imported})
        r = self.daz.tool("send_to_blender", {"export": {}}, rid=1)
        self.assertTrue(r["result"]["isError"])
        self.assertIn("manifest", text_of(r))


if __name__ == "__main__":
    unittest.main()
