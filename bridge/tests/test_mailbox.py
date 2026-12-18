# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The one-click send mailbox (format/SPEC.md "Mailbox", src/dbb_format/mailbox.py)."""

import os
import shutil
import tempfile
import threading
import time
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import mailbox, schema

BLENDER = {"app": "Blender", "app_version": "5.3.0", "plugin_version": "0.0.0-test"}
DAZ = {"app": "DAZ Studio", "app_version": "6.26.2026.30901", "plugin_version": "0.0.0-test"}
RACE_TRIALS = 1000  # rename-based claims lost about half of these on Windows (history.md item 7, 2026-12-05)


def race(root, first, second, trials=RACE_TRIALS):
    """Run first(id) and second(id) at the same moment on a fresh request for Daz, `trials` times.

    Each returns True when it won the request. Returns (both, neither, errors): how many trials both or neither won,
    and the exceptions raised. A claim must be exclusive: exactly one wins every trial.
    """
    inbox = mailbox.inbox_path(root, "daz")
    os.makedirs(inbox, exist_ok=True)
    start, end = threading.Barrier(3), threading.Barrier(3)
    current: dict = {"id": None}
    won: list = [None, None]

    def worker(slot, op):
        while True:
            start.wait()
            if current["id"] is None:
                return
            try:
                won[slot] = bool(op(current["id"]))
            except Exception as e:  # a crash is a defect too: reported, counted as a loss
                won[slot] = e
            end.wait()

    threads = [threading.Thread(target=worker, args=(0, first), daemon=True),
               threading.Thread(target=worker, args=(1, second), daemon=True)]
    for t in threads:
        t.start()
    both = neither = 0
    errors = []
    try:
        for i in range(trials):
            rid = f"20261205T000000-race-{i:05d}"
            with open(mailbox.request_path(root, "daz", rid), "w", encoding="ascii") as f:
                f.write("{}")
            current["id"] = rid
            start.wait()
            end.wait()
            errors += [w for w in won if isinstance(w, Exception)]
            wins = [w is True for w in won]
            both += all(wins)
            neither += not any(wins)
    finally:
        current["id"] = None
        start.wait()
        for t in threads:
            t.join()
    return both, neither, errors


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class MailboxTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="dbb-mailbox-")
        self.manifest = os.path.join(self.root, "pkg", "manifest.json").replace("\\", "/")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def files(self, sub):
        folder = os.path.join(self.root, sub)
        return sorted(os.listdir(folder)) if os.path.isdir(folder) else []

    def test_default_root(self):
        self.assertEqual(mailbox.default_root({"DBB_MAILBOX": self.root}), os.path.abspath(self.root))
        self.assertEqual(mailbox.default_root({}),
                         os.path.join(tempfile.gettempdir(), "DazBlenderBridge", "mailbox"))

    def test_round_trip(self):
        req = mailbox.send_request(self.root, "blender", self.manifest, DAZ, {"subdivision": False})
        self.assertEqual(self.files("to-blender"), [req["id"] + ".json"])  # no .tmp left behind
        self.assertTrue(req["id"].split("-")[1] == "daz")
        paths = mailbox.pending(self.root, "blender")
        self.assertEqual(paths, [mailbox.request_path(self.root, "blender", req["id"])])
        self.assertEqual(mailbox.pending(self.root, "daz"), [])

        self.assertFalse(mailbox.is_claimed(self.root, "blender", req["id"]))
        claimed = mailbox.claim(paths[0])
        self.assertEqual(claimed, paths[0], "the request stays in place while it is handled")
        self.assertEqual(self.files("to-blender"), [req["id"] + ".claim", req["id"] + ".json"])
        self.assertIsNone(mailbox.claim(paths[0]), "a second receiver must lose")
        self.assertEqual(mailbox.pending(self.root, "blender"), [])
        self.assertTrue(mailbox.is_claimed(self.root, "blender", req["id"]))
        got = mailbox.read_claimed(claimed)
        self.assertEqual(got, req)
        self.assertEqual(mailbox.request_id_of(claimed), req["id"])
        self.assertEqual(mailbox.request_id_of(mailbox.marker_path(claimed)), req["id"])
        self.assertFalse(mailbox.withdraw(self.root, "blender", req["id"]), "claimed requests cannot be withdrawn")
        self.assertEqual(self.files("to-blender"), [req["id"] + ".claim", req["id"] + ".json"])

        self.assertIsNone(mailbox.read_reply(self.root, req["id"]))
        mailbox.write_reply(self.root, req["id"], BLENDER, True, "Imported 7 objects", ["w1"], 1.25)
        mailbox.finish(claimed)
        self.assertEqual(self.files("to-blender"), [])
        self.assertTrue(mailbox.is_claimed(self.root, "blender", req["id"]), "a handled request counts as claimed")
        self.assertIsNone(mailbox.claim(paths[0]), "a handled request cannot be claimed again")
        self.assertEqual(self.files("to-blender"), [], "a failed claim leaves no marker")
        reply = mailbox.read_reply(self.root, req["id"])
        self.assertEqual((reply["ok"], reply["message"], reply["warnings"], reply["seconds"]),
                         (True, "Imported 7 objects", ["w1"], 1.25))
        self.assertEqual(self.files("replies"), [], "a read reply is removed")

    def test_manifest_path_normalized(self):
        folder = os.path.join(self.root, "pkg")
        req = mailbox.send_request(self.root, "daz", folder, BLENDER)
        self.assertEqual(req["manifest"], os.path.abspath(folder).replace("\\", "/") + "/manifest.json")
        self.assertTrue(req["id"].split("-")[1] == "blender")

    def test_withdraw_unclaimed(self):
        req = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        path = mailbox.request_path(self.root, "daz", req["id"])
        self.assertTrue(mailbox.withdraw(self.root, "daz", req["id"]))
        self.assertEqual(self.files("to-daz"), [], "the request and the sender's marker are gone")
        self.assertFalse(mailbox.withdraw(self.root, "daz", req["id"]))
        self.assertIsNone(mailbox.claim(path), "a withdrawn request cannot be claimed")
        self.assertEqual(self.files("to-daz"), [])

    def test_marker_left_behind(self):
        # a program that ended between creating a marker and removing it: the request stays claimed (never run twice)
        req = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        path = mailbox.request_path(self.root, "daz", req["id"])
        with open(mailbox.marker_path(path), "w"):
            pass
        self.assertEqual(mailbox.pending(self.root, "daz"), [])
        self.assertIsNone(mailbox.claim(path))
        self.assertFalse(mailbox.withdraw(self.root, "daz", req["id"]))
        self.assertTrue(os.path.exists(path))
        # a marker without its request hides nothing
        other = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        with open(os.path.join(mailbox.inbox_path(self.root, "daz"), "20261205T000000-blender-gone.claim"), "w"):
            pass
        self.assertEqual(mailbox.pending(self.root, "daz"), [mailbox.request_path(self.root, "daz", other["id"])])

    def test_concurrent_claims_are_exclusive(self):
        def claim(rid):
            return mailbox.claim(mailbox.request_path(self.root, "daz", rid)) is not None

        both, neither, errors = race(self.root, claim, claim)
        self.assertEqual((both, neither, errors), (0, 0, []),
                         f"two receivers at once, {RACE_TRIALS} trials: both claimed {both}, neither {neither}")

    def test_claim_and_withdraw_are_exclusive(self):
        def claim(rid):
            return mailbox.claim(mailbox.request_path(self.root, "daz", rid)) is not None

        def withdraw(rid):
            return mailbox.withdraw(self.root, "daz", rid)

        both, neither, errors = race(self.root, claim, withdraw)
        self.assertEqual((both, neither, errors), (0, 0, []),
                         f"a receiver and a withdrawing sender at once, {RACE_TRIALS} trials: both won {both}, "
                         f"neither {neither}")

    def test_wait_withdraws_when_nobody_claims(self):
        req = mailbox.send_request(self.root, "blender", self.manifest, DAZ)
        clock = FakeClock()
        state, reply = mailbox.wait(self.root, "blender", req["id"], claim_timeout=2, reply_timeout=5,
                                    clock=clock, sleep=clock.sleep)
        self.assertEqual((state, reply), ("withdrawn", None))
        self.assertEqual(self.files("to-blender"), [])
        self.assertGreater(clock.t, 2)

    def test_wait_reply_and_no_reply(self):
        req = mailbox.send_request(self.root, "blender", self.manifest, DAZ)
        claimed = mailbox.claim(mailbox.request_path(self.root, "blender", req["id"]))
        clock = FakeClock()
        state, _ = mailbox.wait(self.root, "blender", req["id"], claim_timeout=1, reply_timeout=3,
                                clock=clock, sleep=clock.sleep)
        self.assertEqual(state, "no_reply")
        self.assertTrue(os.path.exists(claimed) and os.path.exists(mailbox.marker_path(claimed)),
                        "a claimed request is the receiver's to remove")

        replied_at = []

        def sleep(s):
            clock.sleep(s)
            if clock.t > 0.5 and not replied_at:
                replied_at.append(clock.t)
                mailbox.write_reply(self.root, req["id"], BLENDER, False, "not a daz_to_blender package")

        clock = FakeClock()
        state, reply = mailbox.wait(self.root, "blender", req["id"], clock=clock, sleep=sleep)
        self.assertEqual(state, "replied")
        self.assertFalse(reply["ok"])

    def test_pending_order_age_and_names(self):
        old = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        new = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        now = time.time()
        os.utime(mailbox.request_path(self.root, "daz", old["id"]), (now - 100, now - 100))
        claimed = mailbox.send_request(self.root, "daz", self.manifest, BLENDER)
        self.assertIsNotNone(mailbox.claim(mailbox.request_path(self.root, "daz", claimed["id"])))
        folder = mailbox.inbox_path(self.root, "daz")
        for junk in ("x.json.tmp", "y.json.claimed", "z.claim", "bad name!.json", "notes.txt"):
            with open(os.path.join(folder, junk), "w") as f:
                f.write("{}")
        ids = [mailbox.request_id_of(p) for p in mailbox.pending(self.root, "daz")]
        self.assertEqual(ids, [old["id"], new["id"]])
        ids = [mailbox.request_id_of(p) for p in mailbox.pending(self.root, "daz", newest_first=True)]
        self.assertEqual(ids, [new["id"], old["id"]])
        ids = [mailbox.request_id_of(p) for p in mailbox.pending(self.root, "daz", max_age_s=50)]
        self.assertEqual(ids, [new["id"]])

    def test_presence(self):
        self.assertEqual(mailbox.listeners(self.root, "blender"), [])
        mailbox.write_presence(self.root, "blender", BLENDER, pid=1234)
        mailbox.write_presence(self.root, "daz", DAZ, pid=99)
        found = mailbox.listeners(self.root, "blender")
        self.assertEqual([p["pid"] for p in found], [1234])
        self.assertEqual([p["pid"] for p in mailbox.listeners(self.root, "daz")], [99])
        # stale: ignored and cleaned up
        self.assertEqual(mailbox.listeners(self.root, "blender", now=time.time() + 25), [])
        self.assertFalse(os.path.exists(mailbox.presence_path(self.root, "blender", 1234)))
        # a listener that does not import packages does not count
        mailbox.write_presence(self.root, "blender", BLENDER, pid=5, actions=["something_else"])
        self.assertEqual(mailbox.listeners(self.root, "blender"), [])
        self.assertTrue(mailbox.remove_presence(self.root, "blender", 5))
        self.assertFalse(mailbox.remove_presence(self.root, "blender", 5))

    def test_other_versions(self):
        # plan item 11.1: the other side's plugin version, named only when it differs from ours
        mailbox.write_presence(self.root, "daz", dict(DAZ, plugin_version="0.1.0"), pid=1)
        found = mailbox.listeners(self.root, "daz")
        self.assertEqual(mailbox.other_versions(found, "0.1.0"), [])
        self.assertEqual(mailbox.other_versions(found, "0.2.0"), ["0.1.0"])
        mailbox.write_presence(self.root, "daz", dict(DAZ, plugin_version="0.3.0"), pid=2)
        mailbox.write_presence(self.root, "daz", dict(DAZ, plugin_version="0.1.0"), pid=3)
        found = mailbox.listeners(self.root, "daz")
        self.assertEqual(mailbox.other_versions(found, "0.1.0"), ["0.3.0"])
        self.assertEqual(mailbox.other_versions(found, "0.2.0"), ["0.1.0", "0.3.0"])
        self.assertEqual(mailbox.other_versions([], "0.1.0"), [])

    def test_utc(self):
        t = 1796476530.592
        self.assertEqual(mailbox.utc(t), "2026-12-05T13:15:30.592Z")
        self.assertAlmostEqual(mailbox.parse_utc(mailbox.utc(t)), t, places=3)
        self.assertAlmostEqual(mailbox.parse_utc("2026-12-05T13:15:30.592Z"), t, places=3)  # JavaScript form
        self.assertTrue(schema.CREATED_PATTERN.match(mailbox.utc()))

    def test_validation(self):
        req = mailbox.new_request(self.manifest, DAZ)
        self.assertEqual(schema.validate_mailbox_message(req, "MailboxRequest"), [])
        bad = [
            ("id", "a/b"),
            ("manifest", "C:/pkg/other.json"),
            ("manifest", "C:\\pkg\\manifest.json"),
            ("manifest", "pkg/manifest.json"),
            ("format_version", "0.1"),  # 0.1 claimed by renaming: its programs must not take part
            ("format_version", "0.3"),
            ("format", "dazblender-exchange"),
            ("action", "run_script"),
            ("created", "2026-12-05 13:00:00"),
            ("options", []),
            ("extra", 1),
        ]
        for key, value in bad:
            changed = dict(req, **{key: value})
            self.assertNotEqual(schema.validate_mailbox_message(changed, "MailboxRequest"), [], f"{key}={value!r}")
        with self.assertRaises(mailbox.MailboxError):
            mailbox._write(os.path.join(self.root, "x.json"), "MailboxRequest", dict(req, id="a b"))
        self.assertFalse(os.path.exists(os.path.join(self.root, "x.json")))
        presence = mailbox.write_presence(self.root, "blender", BLENDER, pid=7)
        self.assertNotEqual(schema.validate_mailbox_message(dict(presence, pid=0), "MailboxPresence"), [])
        with self.assertRaises(ValueError):
            schema.validate_mailbox_message(req, "Manifest")

    def test_invalid_claimed_request_is_reported(self):
        path = os.path.join(mailbox.inbox_path(self.root, "blender"), "20261205T000000-daz-0000.json")
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write('{"format": "dazblender-mailbox"}')
        claimed = mailbox.claim(mailbox.pending(self.root, "blender")[0])
        with self.assertRaises(mailbox.MailboxError):
            mailbox.read_claimed(claimed)
        self.assertEqual(mailbox.request_id_of(claimed), "20261205T000000-daz-0000")


if __name__ == "__main__":
    unittest.main()
