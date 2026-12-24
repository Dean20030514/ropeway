# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Running Python code for run_blender_python (protocol/SPEC.md rule B5), without Blender.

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


# Rule S20: what the read tools' results leave out. Flags at their usual value (false, or true for these), and the
# contents of these keys, which are data however they look.
USUALLY_TRUE = frozenset(("visible", "visible_in_render", "show_viewport", "show_render", "enabled"))
USUALLY_FALSE = frozenset(("selected", "active", "hidden", "hide", "hide_viewport", "hide_render", "locked", "alias",
                           "needs_save", "more", "truncated", "negative", "use_dof"))
AS_IS = frozenset(("value", "default", "custom_properties"))


def lean(value):
    """A read tool's result without what it would say by default (rule S20): keys whose value is null or an empty
    list or object, the flags above at their usual value, and `<name>_total` when it equals the length of the list
    `<name>` beside it. Lists keep every item; the keys in AS_IS keep their value untouched."""
    if isinstance(value, list):
        return [lean(v) for v in value]
    if not isinstance(value, dict):
        return value
    out = {}
    for k, v in value.items():
        if k in AS_IS:
            out[k] = v
            continue
        v = lean(v)
        if v is None or (isinstance(v, (list, dict)) and not v) or (v is True and k in USUALLY_TRUE) \
                or (v is False and k in USUALLY_FALSE):
            continue
        out[k] = v
    for k in [k for k in out if k.endswith("_total")]:
        listed = value.get(k[:-len("_total")])
        if isinstance(listed, list) and out[k] == len(listed):
            del out[k]
    return out


def clip(text, limit=MAX_TEXT):
    text = "" if text is None else str(text)
    return text if len(text) <= limit else text[:limit] + "...[cut]"


def to_data(value, describe=None, depth=0):
    """`value` as JSON data: plain values as they are, lists and dicts item by item (at most MAX_ITEMS each, nested at
    most MAX_DEPTH), what `describe` knows as it says, anything else as its text."""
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
    return clip(str(value), 200)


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
    had unsaved changes; `file` is the file open now ("" for a new one); `listening` whether DazBlenderMCP still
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
        notes.append("DazBlenderMCP stopped listening (factory settings reset the preferences, which turns extensions "
                     "off): the user must enable it again in Blender's Preferences > Add-ons before the next call")
    return notes
