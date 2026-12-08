# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The mailbox (protocol/SPEC.md "Mailbox"), both ends: rules M1, M2, M4, M6 to M10, M11 to M16."""

import ast
import base64
import json
import os
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

import _support
import fakeapp
from dbmcp import mailbox, records


def send(root, tool="get_app_info", arguments=None, pid=4242, timeout_s=30.0):
    return mailbox.send(root, "daz", pid, tool, arguments or {}, _support.SERVER, timeout_s)


def take(test, root, request_id):
    reply = mailbox.take_reply(root, request_id)
    test.assertIsNotNone(reply)
    return reply


def race_problems(root, claim):
    """Two receivers list the same inbox, then both try to claim every request. Problems found, as strings."""
    paths = [mailbox.request_path(root, "daz", 4242, send(root)["id"]) for _ in range(5)]
    seen_a = list(paths)
    seen_b = list(paths)
    wins = {p: 0 for p in paths}
    for a, b in zip(seen_a, seen_b):
        for path in (a, b):
            if claim(path) is not None:
                wins[path] += 1
    return [f"{os.path.basename(p)} claimed {n} times" for p, n in wins.items() if n != 1]


def nonexclusive_claim(path):
    """A broken claim for the negative control: writes the marker without O_EXCL, so every receiver gets it."""
    with open(mailbox.marker_path(path), "wb"):
        pass
    return path


def claim_withdraw_problems(root, claim, withdraw, n=200):
    """A receiver claims and a sender withdraws the same requests at the same time, on two threads (M7, M9).
    Problems: requests both sides won, or neither."""
    ids = [send(root)["id"] for _ in range(n)]
    ran, withdrawn = set(), set()
    barrier = threading.Barrier(2)

    def receiver():
        barrier.wait()
        for rid in ids:
            path = mailbox.request_path(root, "daz", 4242, rid)
            if claim(path) is not None:
                ran.add(rid)
                mailbox.release(path)

    def sender():
        barrier.wait()
        for rid in ids:
            if withdraw(root, "daz", 4242, rid):
                withdrawn.add(rid)

    threads = [threading.Thread(target=receiver), threading.Thread(target=sender)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    problems = [f"{rid}: ran and withdrawn" for rid in sorted(ran & withdrawn)]
    problems += [f"{rid}: neither" for rid in sorted(set(ids) - ran - withdrawn)]
    return problems


def unclaimed_problems(root, withdraw):
    """Send to a listener that never claims; after the claim wait the request must be withdrawn (M9)."""
    listener = _support.listener(root)
    listener.start()
    request = send(root)
    with mock.patch.object(mailbox, "withdraw", withdraw):
        state, _ = mailbox.wait(root, "daz", 4242, request["id"], timeout_s=0.6, claim_timeout=0.2, poll=0.02)
    problems = []
    if state != "unclaimed":
        problems.append(f"state {state}")
    if os.path.exists(mailbox.request_path(root, "daz", 4242, request["id"])):
        problems.append("request still in the inbox")
    return problems


class MailboxTest(unittest.TestCase):
    def setUp(self):
        self.root = _support.mailbox_root(self)

    def test_default_root(self):
        # rule M1
        self.assertEqual(mailbox.default_root({mailbox.ENV: self.root}), os.path.abspath(self.root))
        default = mailbox.default_root({})
        self.assertEqual(default, os.path.join(os.path.expanduser("~"), ".dazblendermcp", "mailbox"))
        self.assertFalse(default.lower().startswith(tempfile.gettempdir().lower()))
        self.assertNotIn("appdata", default.lower())

    def test_write_renames_and_retries(self):
        # rule M2
        path = os.path.join(self.root, "replies", "x.json")
        message = _support_reply("x")
        mailbox.write_message(path, "Reply", message)
        self.assertEqual(os.listdir(os.path.dirname(path)), ["x.json"])
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(src)
            if len(calls) <= 2:
                raise PermissionError(32, "sharing violation")
            return real(src, dst)

        with mock.patch.object(os, "replace", flaky):
            mailbox.write_message(path, "Reply", message)
        self.assertEqual(len(calls), 3)
        # negative control: without retries the same sharing violation is an error
        calls.clear()
        with mock.patch.object(os, "replace", flaky), mock.patch.object(mailbox, "RETRY_DELAYS", ()):
            with self.assertRaises(PermissionError):
                mailbox.write_message(path, "Reply", message)
        with self.assertRaises(mailbox.MailboxError):
            bad = dict(message, ok="yes")
            mailbox.write_message(path, "Reply", bad)

    def test_reader_rejects_bom_and_bad_json(self):
        # rule M3
        path = os.path.join(self.root, "x.json")
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + json.dumps(_support_reply("x")).encode())
        with self.assertRaises(mailbox.MailboxError):
            mailbox.read_message(path, "Reply")
        with open(path, "wb") as f:
            f.write(b"{not json")
        with self.assertRaises(mailbox.MailboxError):
            mailbox.read_message(path, "Reply")

    def test_layout(self):
        # rule M4
        listener = _support.listener(self.root)
        listener.start()
        request = send(self.root)
        self.assertTrue(os.path.isfile(os.path.join(self.root, "presence", "daz-4242.json")))
        self.assertTrue(os.path.isfile(os.path.join(self.root, "inbox", "daz-4242", request["id"] + ".json")))
        listener.tick()
        self.assertTrue(os.path.isfile(os.path.join(self.root, "replies", request["id"] + ".json")))
        self.assertEqual(os.listdir(os.path.join(self.root, "inbox", "daz-4242")), [])

    def test_presence(self):
        # rule M6
        now = time.time()
        listener = _support.listener(self.root)
        listener.start(now)
        self.assertEqual([p["pid"] for p in mailbox.listeners(self.root, "daz", now)], [4242])
        self.assertEqual(mailbox.listeners(self.root, "blender", now), [])
        self.assertEqual(mailbox.listeners(self.root, "daz", now + mailbox.STALE_S - 1, clean=False)[0]["pid"], 4242)
        # stale: ignored and removed
        self.assertEqual(mailbox.listeners(self.root, "daz", now + mailbox.STALE_S + 1), [])
        self.assertFalse(os.path.exists(mailbox.presence_path(self.root, "daz", 4242)))
        # the listener rewrites it when due, and when busy changes
        listener.tick(now + mailbox.REFRESH_S)
        self.assertTrue(os.path.exists(mailbox.presence_path(self.root, "daz", 4242)))
        busy = [True]
        listener.busy = lambda: busy[0]
        listener.tick(now + mailbox.REFRESH_S + 0.1)
        self.assertTrue(mailbox.listeners(self.root, "daz", now + 6)[0]["busy"])
        # a file name that does not match its pid is ignored
        p = mailbox.read_message(mailbox.presence_path(self.root, "daz", 4242), "Presence")
        mailbox.write_message(mailbox.presence_path(self.root, "daz", 99), "Presence", p)
        self.assertEqual([x["pid"] for x in mailbox.listeners(self.root, "daz", now + 6, clean=False)], [4242])
        # stopping removes the presence and the empty inbox
        listener.stop()
        self.assertFalse(os.path.exists(mailbox.presence_path(self.root, "daz", 4242)))
        self.assertFalse(os.path.exists(mailbox.inbox_path(self.root, "daz", 4242)))

    def test_claim_race(self):
        # rule M7: two receivers on one inbox, exactly one claim per request
        self.assertEqual(race_problems(self.root, mailbox.claim), [])
        # negative control: a marker written without O_EXCL lets both receivers take every request
        other = _support.mailbox_root(self)
        self.assertEqual(len(race_problems(other, nonexclusive_claim)), 5)

    def test_claim_and_withdraw_race(self):
        # rules M7 and M9: a claim racing a withdrawal has exactly one winner
        self.assertEqual(claim_withdraw_problems(self.root, mailbox.claim, mailbox.withdraw), [])
        # negative control: a claim that does not exclude lets requests run that the sender reports as withdrawn
        other = _support.mailbox_root(self)
        problems = claim_withdraw_problems(other, nonexclusive_claim, lambda *a: True, n=20)
        self.assertEqual(len(problems), 20)

    def test_claim_race_threads(self):
        # rule M7, concurrently: 40 requests, two listeners ticking at once, every handler runs exactly once
        calls = []
        lock = threading.Lock()

        def get_app_info(call):
            with lock:
                calls.append(call.id)
            return [mailbox.text("ok")]

        a = _support.listener(self.root, tools={"get_app_info": get_app_info}, max_per_tick=100)
        b = _support.listener(self.root, tools={"get_app_info": get_app_info}, max_per_tick=100)
        a.start()
        b.start()
        ids = [send(self.root)["id"] for _ in range(40)]
        errors = []

        def run(receiver):
            try:
                for _ in range(5):
                    receiver.tick()
            except Exception as e:  # a failure inside a thread must fail the test
                errors.append(e)

        threads = [threading.Thread(target=run, args=(r,)) for r in (a, b)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(sorted(calls), sorted(ids))

    def test_claim_is_exclusive(self):
        # rule M7
        request = send(self.root)
        path = mailbox.request_path(self.root, "daz", 4242, request["id"])
        self.assertEqual(mailbox.claim(path), path)
        self.assertIsNone(mailbox.claim(path))
        self.assertFalse(mailbox.withdraw(self.root, "daz", 4242, request["id"]))
        listener = _support.listener(self.root)
        self.assertEqual(listener.pending(), [])
        mailbox.release(path)
        self.assertEqual(os.listdir(mailbox.inbox_path(self.root, "daz", 4242)), [])
        # withdrawn first: a receiver that listed it earlier gets nothing
        again = send(self.root)
        p2 = mailbox.request_path(self.root, "daz", 4242, again["id"])
        self.assertTrue(mailbox.withdraw(self.root, "daz", 4242, again["id"]))
        self.assertIsNone(mailbox.claim(p2))
        self.assertEqual(os.listdir(mailbox.inbox_path(self.root, "daz", 4242)), [])

    def test_send_goes_to_one_inbox(self):
        # rule M8
        request = send(self.root, timeout_s=12)
        self.assertEqual(os.listdir(mailbox.inbox_path(self.root, "daz", 4242)), [request["id"] + ".json"])
        self.assertAlmostEqual(mailbox.parse_utc(request["deadline"]) - mailbox.parse_utc(request["created"]), 12, 2)
        self.assertEqual(records.validate(request, "Request"), [])

    def test_unclaimed_request_is_withdrawn(self):
        # rule M9
        self.assertEqual(unclaimed_problems(self.root, mailbox.withdraw), [])
        # negative control: a sender that does not withdraw leaves the request behind and reports a timeout
        other = _support.mailbox_root(self)
        problems = unclaimed_problems(other, lambda *a: False)
        self.assertIn("request still in the inbox", problems)

    def test_cancel_and_gone_withdraw(self):
        # rule M9
        listener = _support.listener(self.root)
        listener.start()
        request = send(self.root)
        state, _ = mailbox.wait(self.root, "daz", 4242, request["id"], 5, cancelled=lambda: True, poll=0.01)
        self.assertEqual(state, "cancelled")
        self.assertFalse(os.path.exists(mailbox.request_path(self.root, "daz", 4242, request["id"])))
        request = send(self.root)
        listener.stop()
        with mock.patch.object(mailbox, "GONE_CHECK_S", 0.05):
            t0 = time.monotonic()
            state, _ = mailbox.wait(self.root, "daz", 4242, request["id"], 5, poll=0.01)
        self.assertEqual(state, "gone")
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertFalse(os.path.exists(mailbox.request_path(self.root, "daz", 4242, request["id"])))
        # a reply that already came wins over a claim that is gone
        request = send(self.root)
        mailbox.claim(mailbox.request_path(self.root, "daz", 4242, request["id"]))
        mailbox.write_message(mailbox.reply_path(self.root, request["id"]), "Reply", _support_reply(request["id"]))
        state, reply = mailbox.wait(self.root, "daz", 4242, request["id"], 5, poll=0.01)
        self.assertEqual(state, "replied")

    def test_deadline(self):
        # rule M10: the receiver drops an expired request without running it; the sender times out on a silent claim
        ran = []
        listener = _support.listener(self.root, tools={"get_app_info": lambda call: ran.append(1) or []})
        listener.start()
        request = send(self.root, timeout_s=-1)
        listener.tick()
        self.assertEqual(ran, [])
        self.assertIsNone(mailbox.take_reply(self.root, request["id"]))
        self.assertEqual(os.listdir(mailbox.inbox_path(self.root, "daz", 4242)), [])
        request = send(self.root)
        mailbox.claim(mailbox.request_path(self.root, "daz", 4242, request["id"]))
        state, _ = mailbox.wait(self.root, "daz", 4242, request["id"], timeout_s=0.3, poll=0.02)
        self.assertEqual(state, "timeout")

    def test_replies(self):
        # rule M11
        listener = _support.listener(self.root)
        listener.start()
        request = send(self.root)
        order = []
        real_write = mailbox.write_message
        real_remove = mailbox._remove

        def write(path, record, message):
            order.append(("write", record))
            return real_write(path, record, message)

        def remove(path):
            order.append(("remove", os.path.basename(path)))
            return real_remove(path)

        with mock.patch.object(mailbox, "write_message", write), mock.patch.object(mailbox, "_remove", remove):
            listener.tick()
        self.assertEqual(order, [("write", "Reply"), ("remove", request["id"] + ".json"),
                                 ("remove", request["id"] + ".claim")])
        reply = take(self, self.root, request["id"])
        self.assertTrue(reply["ok"])
        self.assertIsNone(reply["error"])
        self.assertEqual(json.loads(reply["content"][0]["text"])["app"], "DAZ Studio")
        # an unreadable request, and one whose id does not match its file name, get an internal error
        inbox = mailbox.inbox_path(self.root, "daz", 4242)
        with open(os.path.join(inbox, "broken.json"), "wb") as f:
            f.write(b"{")
        other = send(self.root)
        os.rename(os.path.join(inbox, other["id"] + ".json"), os.path.join(inbox, "renamed.json"))
        listener.max_per_tick = 10
        listener.tick()
        for rid in ("broken", "renamed"):
            r = take(self, self.root, rid)
            self.assertFalse(r["ok"])
            self.assertEqual(r["error"]["code"], "internal")

    def test_image_results(self):
        # rule M12
        listener = _support.listener(self.root)
        listener.start()
        request = send(self.root, "snapshot")
        listener.tick()
        reply = take(self, self.root, request["id"])
        self.assertEqual([c["type"] for c in reply["content"]], ["text", "image"])
        data = mailbox.read_result(self.root, request["id"], reply["content"][1]["file"])
        self.assertEqual(data, fakeapp.tiny_png())
        self.assertEqual(base64.b64decode(base64.b64encode(data)), data)
        for bad in ("../outside.png", "..", ".hidden", "sub/a.png", os.path.join(self.root, "x.png")):
            with self.assertRaises(mailbox.MailboxError, msg=bad):
                mailbox.result_path(self.root, request["id"], bad)
        with self.assertRaises(mailbox.MailboxError):
            mailbox.read_result(self.root, request["id"], "shot.png", max_bytes=10)
        with self.assertRaises(mailbox.MailboxError):
            mailbox.read_result(self.root, request["id"], "missing.png")
        mailbox.remove_results(self.root, request["id"])
        self.assertFalse(os.path.exists(mailbox.results_dir(self.root, request["id"])))

    def test_result_symlink_outside_is_refused(self):
        # rule M12: a link inside the results folder that points elsewhere does not resolve into it
        folder = mailbox.results_dir(self.root, "r1")
        os.makedirs(folder)
        outside = os.path.join(self.root, "secret.txt")
        with open(outside, "w") as f:
            f.write("secret")
        try:
            os.symlink(outside, os.path.join(folder, "link.png"))
        except (OSError, NotImplementedError):
            self.skipTest("no permission to create symbolic links here")
        with self.assertRaises(mailbox.MailboxError):
            mailbox.result_path(self.root, "r1", "link.png")

    def test_busy_program_claims_nothing(self):
        # rule M13
        listener = _support.listener(self.root, busy=lambda: True)
        listener.start()
        request = send(self.root)
        self.assertEqual(listener.tick(), 0)
        self.assertTrue(mailbox.listeners(self.root, "daz")[0]["busy"])
        self.assertTrue(os.path.exists(mailbox.request_path(self.root, "daz", 4242, request["id"])))

    def test_presence_says_why_busy(self):
        # rules M6 and M13: busy() may say why; the presence carries the reason, cut to its limits, and is rewritten
        # when the reason changes while busy stays; True alone is busy without a reason; not busy, none
        now = time.time()
        state = [None]
        listener = _support.listener(self.root, busy=lambda: state[0])
        listener.start(now)

        def read(pid=4242):
            return {p["pid"]: p for p in mailbox.listeners(self.root, "daz", now + 1)}[pid]

        self.assertIsNone(read()["busy_reason"])
        request = send(self.root)
        state[0] = {"kind": "dialog", "title": "Missing Files", "text": "x" * 900, "buttons": ["Yes", "No"],
                    "class": "DzMessageBox"}
        self.assertEqual(listener.tick(now + 0.1), 0)
        self.assertEqual(read()["busy_reason"], {"kind": "dialog", "title": "Missing Files",
                                                 "text": "x" * 499 + "…", "buttons": ["Yes", "No"]})
        state[0] = dict(state[0], title="Replace File?")  # still busy, another dialog: written at once (M6)
        listener.tick(now + 0.2)
        self.assertEqual(read()["busy_reason"]["title"], "Replace File?")
        state[0] = True
        listener.tick(now + 0.3)
        self.assertEqual((read()["busy"], read()["busy_reason"]), (True, None))
        self.assertTrue(os.path.exists(mailbox.request_path(self.root, "daz", 4242, request["id"])))  # not claimed
        state[0] = None
        listener.tick(now + 0.4)
        self.assertEqual((read()["busy"], read()["busy_reason"]), (False, None))
        # a program from before busy_reason writes none; its presence is read all the same
        old = {k: v for k, v in listener.presence(now).items() if k != "busy_reason"}
        mailbox.write_message(mailbox.presence_path(self.root, "daz", 77), "Presence", dict(old, pid=77, busy=True))
        self.assertTrue(read(77)["busy"])
        self.assertNotIn("busy_reason", read(77))

    def test_heartbeat_names_the_tool(self):
        # rules B2 and M13: while a tool holds the main thread, the heartbeat's busy presence names that tool
        seen = []

        def slow(call):
            for _ in range(8):
                time.sleep(0.05)
                seen.append(mailbox.read_message(mailbox.presence_path(self.root, "daz", 4242), "Presence"))
            return [mailbox.text("done")]

        listener = _support.listener(self.root, tools={"slow": slow}, heartbeat_s=0.1)
        listener.start()
        request = send(self.root, tool="slow")
        self.assertEqual(listener.tick(), 1)
        take(self, self.root, request["id"])
        reasons = [p["busy_reason"] for p in seen if p["busy"]]
        self.assertTrue(reasons)
        self.assertEqual([r for r in reasons if r != {"kind": "tool", "tool": "slow"}], [])
        self.assertIsNone(mailbox.read_message(mailbox.presence_path(self.root, "daz", 4242), "Presence")
                          ["busy_reason"])

    def test_blender_busy_reason(self):
        # rule B2: the Blender extension's listen.busy(), run here with stand-ins for bpy, gives the running job, else
        # the first modal operator that does not only watch a job, as a busy_reason
        path = os.path.join(_support.ROOT, "blender", "dazblender_mcp", "listen.py")
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        wanted = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name == "busy") or (
            isinstance(n, ast.Assign) and any(getattr(t, "id", None) in ("JOBS", "JOB_WATCHERS") for t in n.targets))]
        self.assertEqual(len(wanted), 3)
        jobs, windows = set(), []
        manager = types.SimpleNamespace(windows=windows)
        bpy = types.SimpleNamespace(app=types.SimpleNamespace(is_job_running=lambda job: job in jobs),
                                    context=types.SimpleNamespace(window_manager=manager))
        namespace = {"bpy": bpy}
        exec(compile(ast.Module(body=wanted, type_ignores=[]), path, "exec"), namespace)  # our own source
        busy = namespace["busy"]

        def window(*names):
            return types.SimpleNamespace(modal_operators=[types.SimpleNamespace(bl_idname=n) for n in names])

        self.assertIsNone(busy())
        windows.append(window("RENDER_OT_render"))  # it only watches a render that ended
        self.assertIsNone(busy())
        windows.append(window("OBJECT_OT_bake", "WM_OT_open_mainfile", "TRANSFORM_OT_translate"))
        self.assertEqual(busy(), {"kind": "modal_operator", "operator": "WM_OT_open_mainfile"})
        jobs.add("OBJECT_BAKE")
        self.assertEqual(busy(), {"kind": "bake"})
        jobs.add("RENDER")
        self.assertEqual(busy(), {"kind": "render"})
        listener = _support.listener(self.root, app="blender", busy=busy)
        listener.start()
        jobs.clear()
        listener.tick()
        self.assertEqual(mailbox.listeners(self.root, "blender")[0]["busy_reason"],
                         {"kind": "modal_operator", "operator": "WM_OT_open_mainfile"})

    def test_tool_that_leaves_the_program_busy(self):
        # rule M13: a tool that started something long (a render) shows as busy before its reply is written
        busy = [False]

        def start_render(call):
            busy[0] = True
            return [mailbox.text("render started")]

        listener = _support.listener(self.root, tools={"render": start_render}, busy=lambda: busy[0])
        listener.start()
        request = send(self.root, tool="render")
        order = []
        real = mailbox.write_message

        def spy(path, record, message):
            order.append((record, message.get("busy")))
            return real(path, record, message)

        with mock.patch.object(mailbox, "write_message", spy):
            self.assertEqual(listener.tick(), 1)
        self.assertEqual(order, [("Presence", True), ("Reply", None)])
        self.assertTrue(mailbox.listeners(self.root, "daz")[0]["busy"])
        take(self, self.root, request["id"])

    def test_long_tool_keeps_the_presence_fresh(self):
        # rule B2: while a tool holds the main thread, a thread rewrites the presence, marked busy; the reply
        # follows a presence that says idle again
        def run(heartbeat_s):
            root = _support.mailbox_root(self)
            seen = []

            def slow(call):
                for _ in range(12):
                    time.sleep(0.05)
                    seen.append(mailbox.read_message(mailbox.presence_path(root, "daz", 4242), "Presence"))
                return [mailbox.text("done")]

            listener = _support.listener(root, tools={"slow": slow}, heartbeat_s=heartbeat_s)
            listener.start()
            first = mailbox.read_message(mailbox.presence_path(root, "daz", 4242), "Presence")["updated"]
            request = send(root, tool="slow")
            self.assertEqual(listener.tick(), 1)
            self.assertEqual(take(self, root, request["id"])["content"], [mailbox.text("done")])
            after = mailbox.read_message(mailbox.presence_path(root, "daz", 4242), "Presence")
            return {p["updated"] for p in seen if p["busy"]} - {first}, after["busy"]

        beats, busy_after = run(0.1)
        self.assertTrue(beats)
        self.assertFalse(busy_after)
        # negative control: without the heartbeat the presence stays as it was while the tool runs
        beats, busy_after = run(None)
        self.assertEqual(beats, set())
        self.assertFalse(busy_after)

    def test_sweep(self):
        # rule M14
        old = time.time() - mailbox.SWEEP_AGE_S - 10
        mailbox.write_message(mailbox.reply_path(self.root, "old"), "Reply", _support_reply("old"))
        mailbox.write_message(mailbox.reply_path(self.root, "new"), "Reply", _support_reply("new"))
        os.makedirs(mailbox.results_dir(self.root, "old"))
        os.makedirs(mailbox.inbox_path(self.root, "daz", 1))
        leftovers = [os.path.join(mailbox.inbox_path(self.root, "daz", 1), n) for n in ("x.json.tmp", "y.json",
                                                                                           "y.claim")]
        for p in leftovers:
            open(p, "wb").close()
        fresh = os.path.join(mailbox.inbox_path(self.root, "daz", 1), "z.json")
        open(fresh, "wb").close()
        for p in [mailbox.reply_path(self.root, "old"), mailbox.results_dir(self.root, "old")] + leftovers:
            os.utime(p, (old, old))
        self.assertEqual(mailbox.sweep(self.root), 5)
        self.assertEqual(os.listdir(mailbox.inbox_path(self.root, "daz", 1)), ["z.json"])
        self.assertEqual(os.listdir(os.path.join(self.root, "replies")), ["new.json"])
        self.assertEqual(os.listdir(os.path.join(self.root, "results")), [])
        # every deadline is shorter than the sweep age, so a request still running (a long render) is never swept
        from dbmcp import catalog
        for app in catalog.APP_NAMES:
            for t in catalog.tools(app):
                self.assertLess(t["_timeout_s"], mailbox.SWEEP_AGE_S, f"{app}.{t['name']}")

    def test_tool_outcomes(self):
        # rule M15
        listener = _support.listener(self.root, max_per_tick=10)
        listener.start()
        sent = {name: send(self.root, name)["id"] for name in ("nope", "fail", "crash", "bad_result")}
        listener.tick()
        codes = {name: take(self, self.root, rid)["error"] for name, rid in sent.items()}
        self.assertEqual(codes["nope"]["code"], "unknown_tool")
        self.assertEqual(codes["fail"]["code"], "failed")
        self.assertEqual(codes["crash"], {"code": "failed", "message": "RuntimeError: boom"})
        self.assertEqual(codes["bad_result"]["code"], "internal")

    def test_requests_carry_no_code(self):
        # rule M16: only the receiver's own tools run; fields a request carries are never executed
        ran = []
        listener = _support.listener(self.root, tools={"get_app_info": lambda call: ran.append(call.arguments) or []})
        listener.start()
        request = send(self.root, "exec", {"code": "import os"})
        listener.tick()
        self.assertEqual(take(self, self.root, request["id"])["error"]["code"], "unknown_tool")
        self.assertEqual(ran, [])

    def test_listener_writes_valid_presence(self):
        listener = _support.listener(self.root)
        listener.start()
        message = mailbox.read_message(mailbox.presence_path(self.root, "daz", 4242), "Presence")
        self.assertEqual(records.validate(message, "Presence"), [])
        self.assertEqual(message["tools"], sorted(fakeapp.handlers()))


def _support_reply(request_id):
    return {"format": records.FORMAT, "format_version": records.VERSION, "id": request_id,
            "created": mailbox.utc(), "program": dict(_support.DAZ), "pid": 4242, "ok": True, "content": [],
            "error": None, "seconds": 0.0}


if __name__ == "__main__":
    unittest.main()
