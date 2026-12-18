# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Writes what synth makes, as JSON, for the Rust tests in crates/dbb-format/tests (plan item 29.2): synth stays Python
until plan item 29.4, which deletes this file and the tests/fixture_*.py it reads.

  python -I tests/synth_fixtures.py [<group> ...] [--out <folder>]

Each tests/fixture_<group>.py has samples() -> a dict of JSON values (tuples become lists, keys must be strings, no
NaN or infinity); it is written to <folder>/<group>.json (default target/synth-fixtures in the Cargo workspace, the
repository root above bridge (root plan item 56), which the Rust tests read).
cargo xtask check runs this before cargo test; run it yourself before `cargo test -p dbb-format`. Needs the compiled
module (cargo xtask pymodule). Exit code 0 = every group written, 1 = a group failed (the others are still written)."""

import glob
import importlib
import json
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "tests"))


def groups():
    return sorted(os.path.basename(p)[len("fixture_"):-3] for p in glob.glob(os.path.join(ROOT, "tests", "fixture_*.py")))


def write(group, out):
    samples = importlib.import_module(f"fixture_{group}").samples()
    text = json.dumps(samples, separators=(",", ":"), allow_nan=False, ensure_ascii=False)
    path = os.path.join(out, group + ".json")
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(path + ".tmp", path)
    return path, len(text)


def main(argv):
    out = os.path.join(os.path.dirname(ROOT), "target", "synth-fixtures")
    if "--out" in argv:
        i = argv.index("--out")
        out = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    known = groups()
    unknown = [g for g in argv if g not in known]
    if unknown:
        print(f"unknown group(s) {unknown}; known: {known}")
        return 2
    os.makedirs(out, exist_ok=True)
    failed = []
    for group in argv or known:
        try:
            path, size = write(group, out)
            print(f"wrote {path} ({size} bytes)")
        except Exception:  # noqa: BLE001  (report every group, then fail)
            traceback.print_exc()
            failed.append(group)
    if failed:
        print(f"FAILED: {failed}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
