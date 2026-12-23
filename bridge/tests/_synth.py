# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The generated test data (crates/dbb-synth, plan item 29.4) for the Python tests: `import _synth as synth`, then
`synth.<function>(...)` runs `bridge-xtask synth call` and `synth.<CONSTANT>` is read once. Values pass as JSON: a tuple
comes back as a list, and a function that changes its arguments (add_*) leaves them as they were: take its result."""

import builtins
import functools
import json
import os
import random
import subprocess

# the program blender-run and check run from (DBB_XTASK), else the workspace's: `cargo build -p bridge-xtask`
XTASK = os.environ.get("DBB_XTASK") or os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "..", "target", "debug",
    "bridge-xtask" + (".exe" if os.name == "nt" else ""))


def _run(*args, stdin=None):
    if not os.path.isfile(XTASK):
        raise FileNotFoundError(f"{XTASK} is missing: cargo build -p bridge-xtask")
    done = subprocess.run([XTASK, "synth", *args], input=stdin, capture_output=True, encoding="utf-8")
    if done.returncode != 0:
        name, _, message = done.stderr.strip().partition(": ")  # as Python writes an exception
        error = getattr(builtins, name, None)
        known = isinstance(error, type) and issubclass(error, Exception)
        raise error(message) if known else RuntimeError(f"synth {args}: {done.stdout}{done.stderr}")
    return json.loads(done.stdout)


@functools.cache
def _constants():
    return _run("constants")


def _call(name, *args, **kwargs):
    rng = next((a for a in (*args, *kwargs.values()) if isinstance(a, random.Random)), None)
    done = _run("call", name, stdin=json.dumps({
        "args": [None if a is rng else a for a in args],
        "kwargs": {k: None if a is rng else a for k, a in kwargs.items()},
        "rng": None if rng is None else rng.getstate()}))
    if rng is not None:
        version, words, gauss_next = done["rng"]
        rng.setstate((version, tuple(words), gauss_next))
    result = done["result"]
    if name == "ifacialmocap_frame":
        result[0] = result[0].encode("utf-8")  # the frame, as a socket gives it
    return result


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    constants = _constants()
    return constants[name] if name in constants else functools.partial(_call, name)
