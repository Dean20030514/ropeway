# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Running Python code for run_blender_python (spec/SERVER.md rule B5), without Blender.

`run()` executes code in a namespace the caller gives, collects what it prints, and returns the value of its last
expression as JSON text; a failure raises CodeError with the line and what was printed before it. Blender's own types
are turned into data by a `describe` function the Blender side passes in. Standard library only; also runs inside
Blender (Python 3.13).
"""

import ast
import contextlib
import io
import json
import math
import traceback

MAX_TEXT = 20000  # a value or printed output, as for run_daz_script (rule D5)
MAX_ITEMS = 1000  # items listed from one list or dict of a value
MAX_DEPTH = 8
FILENAME = "<dbmcp>"
NOT_MINE = object()  # what `describe` returns for a value it does not know


class CodeError(Exception):
    """The code failed: `message` names the exception, `line` is its line in the code (or None), `printed` is what
    it printed before."""

    def __init__(self, message, line, printed):
        super().__init__(message)
        self.message = message
        self.line = line
        self.printed = printed

    def text(self, limit=MAX_TEXT):
        where = f" (line {self.line})" if self.line else ""
        before = f"\nprinted before the error:\n{clip(self.printed, limit)}" if self.printed else ""
        return clip(self.message, 2000) + where + before


def clip(text, limit=MAX_TEXT):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit] + "...[cut]"


def to_data(value, describe=None, depth=0):
    """`value` as JSON data: plain values as they are, lists and dicts item by item (at most MAX_ITEMS each, nested at
    most MAX_DEPTH), numpy's arrays and numbers as theirs, what `describe` knows as it says, anything else as its
    text."""
    if value is None or isinstance(value, (bool, int, str)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if describe is not None:
        described = describe(value)
        if described is not NOT_MINE:
            return described
    if depth >= MAX_DEPTH:
        return clip(repr(value), 200)
    if isinstance(value, dict):
        out = {}
        for i, (k, v) in enumerate(value.items()):
            if i == MAX_ITEMS:
                out["..."] = f"{len(value) - MAX_ITEMS} more"
                break
            out[k if isinstance(k, str) else str(k)] = to_data(v, describe, depth + 1)
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        items = list(value)
        out = [to_data(v, describe, depth + 1) for v in items[:MAX_ITEMS]]
        if len(items) > MAX_ITEMS:
            out.append(f"... {len(items) - MAX_ITEMS} more")
        return out
    if hasattr(value, "tolist") and not isinstance(value, type):
        try:
            if getattr(value, "ndim", 0):
                return _array(value, describe, depth)
            data = value.tolist()
        except Exception:  # not numpy's after all: its text says what it is
            data = value
        if data is not value:
            return to_data(data, describe, depth + 1)
    return clip(str(value), 200)


def _array(value, describe, depth):
    """numpy's array as nested lists, cut before `tolist()`, which makes a Python object of every number: at most
    MAX_ITEMS along each axis, as of a list, and no more along the outer ones than MAX_TEXT characters can hold. Each
    list that was cut ends in how many more there are."""
    kept, inside = [], 1
    for n in reversed(value.shape):
        kept.insert(0, min(n, MAX_ITEMS, MAX_TEXT // inside + 1))
        inside *= max(1, kept[0])

    def rows(items, axis):
        if axis == len(kept):
            return to_data(items, describe, depth + axis)
        out, more = [rows(x, axis + 1) for x in items], value.shape[axis] - kept[axis]
        return [*out, f"... {more} more"] if more else out
    cuts = tuple(map(slice, kept))
    return rows(value[cuts if len(cuts) > 1 else cuts[0]].tolist(), 0)  # a memoryview has these too, but takes no tuple


def value_json(value, describe=None, limit=MAX_TEXT):
    """The JSON text of a code's value; JSON longer than `limit` becomes a cut string."""
    if value is None:
        return "null"
    if isinstance(value, str):
        return json.dumps(clip(value, limit), ensure_ascii=False)
    try:
        text = json.dumps(to_data(value, describe), ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError):
        text = json.dumps(clip(str(value), limit), ensure_ascii=False)
    return text if len(text) <= limit else json.dumps(clip(text, limit), ensure_ascii=False)


def _line_of(error):
    """The line in the user's code where `error` was raised, or None."""
    line = None
    for frame in traceback.extract_tb(error.__traceback__):
        if frame.filename == FILENAME:
            line = frame.lineno
    if line is None and isinstance(error, SyntaxError) and error.filename == FILENAME:
        line = error.lineno
    return line


def run(code, namespace, describe=None, limit=MAX_TEXT):
    """Run `code` in `namespace`. Returns (value JSON text, printed text); raises CodeError.

    The value is that of the code's last statement when it is an expression, else null. Output written to
    `sys.stdout` (print included) is collected, not shown. Every exception of the code, SystemExit and
    KeyboardInterrupt included, becomes a CodeError: it never reaches the host program.
    """
    printed = io.StringIO()
    try:
        tree = ast.parse(code, FILENAME, "exec")
    except SyntaxError as e:
        raise CodeError(f"SyntaxError: {e.msg}", e.lineno, "") from None
    last = None
    if tree.body and isinstance(tree.body[-1], ast.Expr):
        last = ast.Expression(tree.body.pop().value)
    try:
        with contextlib.redirect_stdout(printed):
            exec(compile(tree, FILENAME, "exec"), namespace)
            value = eval(compile(last, FILENAME, "eval"), namespace) if last is not None else None
    except BaseException as e:  # noqa: B036 - the code's sys.exit() must not end Blender
        raise CodeError(f"{type(e).__name__}: {e}", _line_of(e), printed.getvalue()) from None
    return value_json(value, describe, limit), clip(printed.getvalue(), limit)


def load_notes(dirty, file, listening):
    """Rule B5 (plan item 29c): what the result says when the code loaded a file (read_homefile,
    read_factory_settings, open_mainfile, revert_mainfile). `dirty` holds, per load, whether the file open before it
    had unsaved changes; `file` is the file open now ("" for a new one); `listening` whether Ropeway still
    listens. Measured 2026-12-11 on Blender 5.2.5 and 5.3.1: the loads asked nothing, and factory settings turned the
    extension off. Empty when the code loaded nothing."""
    if not dirty:
        return []
    now = f'the file "{clip(file, 500)}"' if file else "a new, unsaved file"  # a Windows path has no '"'
    lost = ("the file open before had unsaved changes, which are lost" if any(dirty)
            else "the file open before had no unsaved changes")
    notes = [f"the code loaded another file: Blender now has {now} open, not the scene of the previous calls",
             f"{lost}; loading a file empties Blender's undo history, so this cannot be undone"]
    if not listening:
        notes.append("Ropeway stopped listening (factory settings reset the preferences, which turns extensions "
                     "off): the user must enable it again in Blender's Preferences > Add-ons before the next call")
    return notes
