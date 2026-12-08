# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Mailbox records (protocol/SPEC.md "Records") and their checks.

The tables in SPEC.md and RECORDS here must say the same thing (tests/test_spec_sync.py).
Standard library only; also runs inside Blender (Python 3.13).
"""

import re

FORMAT = "dazblender-mcp-mailbox"
VERSION = "0.1"
ID_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
FILE_PATTERN = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}$")
TIME_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$")
VERSION_PATTERN = re.compile(r"^(\d+)\.(\d+)$")
# M13: what a presence's busy_reason may say. Writers use only these kinds and stay within the limits (characters);
# readers accept any kind and longer texts, so a newer program's presence stays readable (M3).
BUSY_KINDS = ("dialog", "popup", "cursor", "progress", "render", "loading", "tool", "modal_operator", "bake")
BUSY_LIMITS = {"title": 200, "text": 500, "operator": 100, "tool": 100}
MAX_BUTTONS = 10
MAX_BUTTON_CHARS = 60


class F:
    """One field: its type, whether it is required ("yes"/"no") and its allowed values (empty = any)."""

    __slots__ = ("type", "required", "values")

    def __init__(self, type_, required="yes", values=()):
        self.type = type_
        self.required = required
        self.values = tuple(values)


def _header():
    return {"format": F("string", values=(FORMAT,)), "format_version": F("string")}


RECORDS = {
    "Program": {
        "app": F("string", values=("DAZ Studio", "Blender", "DazBlenderMCP")),
        "app_version": F("string"),
        "plugin_version": F("string"),
    },
    "Presence": {
        **_header(),
        "program": F("Program"),
        "pid": F("integer"),
        "started": F("time"),
        "updated": F("time"),
        "busy": F("boolean"),
        "busy_reason": F("BusyReason|null", "no"),
        "tools": F("array<string>"),
    },
    "BusyReason": {
        "kind": F("string"),
        "title": F("string", "no"),
        "text": F("string", "no"),
        "buttons": F("array<string>", "no"),
        "operator": F("string", "no"),
        "tool": F("string", "no"),
    },
    "Request": {
        **_header(),
        "id": F("id"),
        "created": F("time"),
        "deadline": F("time"),
        "sender": F("Program"),
        "sender_pid": F("integer"),
        "tool": F("string"),
        "arguments": F("object"),
    },
    "Reply": {
        **_header(),
        "id": F("id"),
        "created": F("time"),
        "program": F("Program"),
        "pid": F("integer"),
        "ok": F("boolean"),
        "content": F("array<Content>"),
        "error": F("Error|null"),
        "seconds": F("number"),
    },
    "Content": {
        "type": F("string", values=("text", "image")),
        "text": F("string", "no"),
        "file": F("string", "no"),
        "mime_type": F("string", "no", values=("image/png", "image/jpeg")),
    },
    "Error": {
        "code": F("string", values=("unknown_tool", "invalid_arguments", "disabled", "busy", "failed", "internal")),
        "message": F("string"),
    },
}
MESSAGES = ("Presence", "Request", "Reply")


def is_readable(version):
    """M3: a reader of VERSION reads the same MAJOR.MINOR while MAJOR is 0, the same MAJOR afterwards."""
    mine = VERSION_PATTERN.match(VERSION)
    theirs = VERSION_PATTERN.match(version) if isinstance(version, str) else None
    if mine is None or theirs is None:
        return False
    if mine.group(1) != theirs.group(1):
        return False
    return mine.group(1) != "0" or mine.group(2) == theirs.group(2)


def _check_value(value, type_, where, errors, strict):
    if type_.endswith("|null"):
        if value is None:
            return
        type_ = type_[: -len("|null")]
    if type_.startswith("array<"):
        if not isinstance(value, list):
            errors.append(f"{where}: expected an array")
            return
        inner = type_[len("array<"):-1]
        for i, item in enumerate(value):
            _check_value(item, inner, f"{where}[{i}]", errors, strict)
        return
    if type_ in RECORDS:
        _check_record(value, type_, where, errors, strict)
        return
    ok = {
        "string": isinstance(value, str),
        "integer": isinstance(value, int) and not isinstance(value, bool),
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
        "boolean": isinstance(value, bool),
        "time": isinstance(value, str) and TIME_PATTERN.match(value) is not None,
        "id": isinstance(value, str) and ID_PATTERN.match(value) is not None and value not in (".", ".."),
        "object": isinstance(value, dict),
    }.get(type_)
    if ok is None:
        raise ValueError(f"unknown type {type_}")
    if not ok:
        errors.append(f"{where}: expected {type_}, got {value!r:.80}")


def _check_record(value, record, where, errors, strict):
    if not isinstance(value, dict):
        errors.append(f"{where}: expected a {record} object")
        return
    before = len(errors)
    fields = RECORDS[record]
    for name, field in fields.items():
        path = f"{where}.{name}" if where else name
        if name not in value:
            if field.required == "yes":
                errors.append(f"{path}: missing")
            continue
        _check_value(value[name], field.type, path, errors, strict)
        if field.values and value[name] not in field.values:
            errors.append(f"{path}: {value[name]!r:.80} is not one of {', '.join(field.values)}")
    if strict:
        for name in value:
            if name not in fields:
                errors.append(f"{where}.{name}: unknown field" if where else f"{name}: unknown field")
    if record == "Content" and not errors:
        _check_content(value, where, errors)
    if record == "BusyReason" and strict and len(errors) == before:
        _check_busy_reason(value, where, errors)


def _check_busy_reason(value, where, errors):
    # M13, writers only: a known kind and texts within their limits
    if value["kind"] not in BUSY_KINDS:
        errors.append(f"{where}.kind: {value['kind']!r:.80} is not one of {', '.join(BUSY_KINDS)}")
    for name, limit in BUSY_LIMITS.items():
        if name in value and len(value[name]) > limit:
            errors.append(f"{where}.{name}: longer than {limit} characters")
    buttons = value.get("buttons", [])
    if len(buttons) > MAX_BUTTONS:
        errors.append(f"{where}.buttons: more than {MAX_BUTTONS}")
    if any(len(b) > MAX_BUTTON_CHARS for b in buttons):
        errors.append(f"{where}.buttons: a button longer than {MAX_BUTTON_CHARS} characters")


def _check_content(value, where, errors):
    # M12: a text block carries text; an image block names a file in its results folder and its type
    if value["type"] == "text":
        if "text" not in value or "file" in value:
            errors.append(f"{where}: a text block has text and no file")
    else:
        if "file" not in value or "mime_type" not in value or "text" in value:
            errors.append(f"{where}: an image block has file and mime_type and no text")
        elif not FILE_PATTERN.match(value["file"]):
            errors.append(f"{where}.file: {value['file']!r:.80} is not a plain file name")


def validate(message, record, strict=True):
    """Problems with `message` as `record` (one of MESSAGES), as strings; empty when valid.

    `strict` (writers) also rejects unknown fields; readers pass False so newer minor versions stay readable.
    """
    if record not in MESSAGES:
        raise ValueError(f"not a message record: {record}")
    errors = []
    _check_record(message, record, "", errors, strict)
    if errors:
        return errors
    if not is_readable(message["format_version"]):
        errors.append(f"format_version: {message['format_version']!r} is not readable by {VERSION}")
    if record == "Reply":
        # M11: ok and error agree
        if message["ok"] and message["error"] is not None:
            errors.append("error: must be null when ok is true")
        if not message["ok"] and message["error"] is None:
            errors.append("error: required when ok is false")
    if record == "Presence" and message["pid"] <= 0:
        errors.append("pid: must be positive")
    return errors
