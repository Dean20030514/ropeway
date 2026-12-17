# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The tool definitions for the tests: protocol/tools-<app>.json, the source dbmcp.exe embeds (plan item 30.4), and
what the tests take from them.

Keys starting with "_" are ours and never sent to clients, apart from MCP's own `_meta`: `_runs` is "server" (answered
by the server at once), "local" (answered by the server on a worker thread; it may ask the app something through the
mailbox) or "app" (sent through the mailbox); `_timeout_s` bounds the wait for an app tool's reply; `_confirm` marks a
tool that overwrites or deletes only after a preview and a one-time token (protocol/SPEC.md rule S16); `_detach` false
keeps a call from becoming a job (rule S17); `_export` names the first step of a tool of rule S18.

Descriptions are read by the model in every session and have a budget (rust/tests/tool_definitions.rs): say what the
tool does first (clients search the start of it), then only what the schema cannot say; a default or an enum's values
are in the schema, not repeated in words. The constants below come from the schemas and descriptions, so a test that
compares the Daz tool script or the Blender extension with them compares it with what the server offers.

`check_arguments()` is the reference of the argument check (rule S9's invalid arguments), which the exe's
rust/src/catalog.rs follows word for word.
"""

import copy
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "src") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "src"))

from dbmcp import mailbox  # noqa: E402

APP_NAMES = mailbox.APPS  # display names, also written into presences (M6)


def path_of(app):
    return os.path.join(ROOT, "protocol", f"tools-{app}.json")


def _load(app):
    with open(path_of(app), encoding="utf-8") as f:
        return json.load(f)


_DATA = {app: _load(app) for app in APP_NAMES}


def tools(app):
    """The tool definitions of the server for `app` ("daz" or "blender"), in their order, with our "_" keys."""
    return copy.deepcopy(_DATA[app]["tools"])


def _tool(app, name):
    return next(t for t in _DATA[app]["tools"] if t["name"] == name)


def _props(app, name):
    return _tool(app, name)["inputSchema"]["properties"]


def _listed(app, name, pattern, sep):
    found = re.search(pattern, _tool(app, name)["description"])
    assert found, f"{name}'s description no longer lists them: {pattern}"
    return tuple(found.group(1).split(sep))


DEFAULT_TIMEOUT_S = _tool("daz", "get_app_info")["_timeout_s"]  # S17: the longest wait for a reply past the answer
MAX_RENDER_SECONDS = _props("daz", "render_image")["max_seconds"]["maximum"]  # past about 50 s a call is a job (S17)
MAX_KEYS = _props("blender", "set_keyframes")["keys"]["items"]["properties"]["frames"]["maxItems"]
BLENDER_KINDS = tuple(_props("blender", "create_object")["kind"]["enum"])
RENAME_KINDS = tuple(_props("blender", "rename_items")["renames"]["items"]["properties"]["kind"]["enum"])
CHECKS = tuple(_props("blender", "check_scene")["checks"]["items"]["enum"])
MODIFIER_OPS = tuple(_props("blender", "set_modifiers")["changes"]["items"]["properties"]["op"]["enum"])  # rule B20
MAX_MODIFIER_CHANGES = _props("blender", "set_modifiers")["changes"]["maxItems"]
SHADER_OPS = tuple(_props("blender", "edit_shader")["ops"]["items"]["properties"]["op"]["enum"])  # rule B21
MAX_SHADER_OPS = _props("blender", "edit_shader")["ops"]["maxItems"]
BAKE_SIZES = tuple(_props("blender", "export_to_daz")["map_size"]["enum"])  # DazBlenderBridge's displacement maps
PROJECTIONS = tuple(_props("blender", "export_to_daz")["projection"]["enum"])
DAZ_ENV_MODES = tuple(_props("daz", "set_environment")["mode"]["enum"])  # Iray's Environment Mode, in order
STUDIO_LIGHTS = _listed("blender", "set_world", r"Blender's own: ([a-z, ]+)\.", ", ")  # Blender's HDRIs
EXPORT_FORMATS = _listed("blender", "export_file", r"picks the format: ([.a-z ]+)\.", " ")

MAX_ERRORS = 20
TYPE_TESTS = {
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


def check_arguments(schema, arguments, prefix=""):
    """Problems with `arguments` against the subset of JSON Schema our tools use (types, a list of types, enum,
    minimum/exclusiveMinimum/maximum, minLength/maxLength/pattern, minItems/maxItems, items, nested objects); empty
    when valid. Nested values are named like 'changes[0].node', and all of them after `prefix` ('export.')."""
    if not isinstance(arguments, dict):
        return ["arguments must be an object"]
    errors = []
    _check_object(schema, arguments, prefix, errors)
    return errors[:MAX_ERRORS]


def _check_object(schema, value, path, errors):
    props = schema.get("properties", {})
    for name in schema.get("required", ()):
        if name not in value:
            errors.append(f"missing argument {path + name!r}")
    for name, item in value.items():
        spec = props.get(name)
        if spec is None:
            if schema.get("additionalProperties", True) is False:
                errors.append(f"unknown argument {path + name!r}")
            continue
        _check_value(spec, item, path + name, errors)


def _check_value(spec, value, where, errors):
    kind = spec.get("type")
    kinds = kind if isinstance(kind, list) else [kind] if kind else []
    if kinds and not any(k in TYPE_TESTS and TYPE_TESTS[k](value) for k in kinds):
        errors.append(f"argument {where!r} must be a {' or '.join(kinds)}")
        return
    if "enum" in spec and value not in spec["enum"]:
        errors.append(f"argument {where!r} must be one of {spec['enum']}")
    if TYPE_TESTS["number"](value):
        if "minimum" in spec and value < spec["minimum"]:
            errors.append(f"argument {where!r} must be at least {spec['minimum']}")
        if "exclusiveMinimum" in spec and value <= spec["exclusiveMinimum"]:
            errors.append(f"argument {where!r} must be more than {spec['exclusiveMinimum']}")
        if "maximum" in spec and value > spec["maximum"]:
            errors.append(f"argument {where!r} must be at most {spec['maximum']}")
    if isinstance(value, str):
        if "minLength" in spec and len(value) < spec["minLength"]:
            errors.append(f"argument {where!r} must have at least {spec['minLength']} characters")
        if "maxLength" in spec and len(value) > spec["maxLength"]:
            errors.append(f"argument {where!r} must have at most {spec['maxLength']} characters")
        elif "pattern" in spec and not re.search(spec["pattern"], value):
            errors.append(f"argument {where!r} must match {spec['pattern']}")
    if isinstance(value, list):
        if "minItems" in spec and len(value) < spec["minItems"]:
            errors.append(f"argument {where!r} must have at least {spec['minItems']} items")
        if "maxItems" in spec and len(value) > spec["maxItems"]:
            errors.append(f"argument {where!r} must have at most {spec['maxItems']} items")
        elif "items" in spec:
            for i, item in enumerate(value):
                _check_value(spec["items"], item, f"{where}[{i}]", errors)
    if isinstance(value, dict) and ("properties" in spec or "required" in spec):
        _check_object(spec, value, where + ".", errors)
