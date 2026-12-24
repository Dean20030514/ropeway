# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The tool definitions for the tests: spec/tools-<app>.json, the source ropeway.exe embeds (plan item 30.4), and
what the tests take from them.

Keys starting with "_" are ours and never sent to clients, apart from MCP's own `_meta`: `_runs` is "server" (answered
by the server at once), "local" (answered by the server on a worker thread; it may ask the app something through the
mailbox) or "app" (sent through the mailbox); `_timeout_s` bounds the wait for an app tool's reply; `_confirm` marks a
tool that overwrites or deletes only after a preview and a one-time token (spec/SERVER.md rule S16); `_detach` false
keeps a call from becoming a job (rule S17); `_export` names the first step of a tool of rule S18.

Descriptions are read by the model in every session and have a budget (crates/ropeway/tests/tool_definitions.rs): say what the
tool does first (clients search the start of it), then only what the schema cannot say; a default or an enum's values
are in the schema, not repeated in words. The constants below come from the schemas and descriptions, so a test that
compares the Blender extension with them compares it with what the server offers (the Daz tool script's tests,
crates/ropeway/tests/daz_tools.rs, use the server's own catalog).
"""

import copy
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_NAMES = {"daz": "DAZ Studio", "blender": "Blender"}  # display names, also written into presences (M6)


def path_of(app):
    return os.path.join(ROOT, "spec", f"tools-{app}.json")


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


MAX_RENDER_SECONDS = _props("daz", "render_image")["max_seconds"]["maximum"]  # past about 50 s a call is a job (S17)
MAX_KEYS = _props("blender", "set_keyframes")["keys"]["items"]["properties"]["frames"]["maxItems"]
BLENDER_KINDS = tuple(_props("blender", "create_object")["kind"]["enum"])
RENAME_KINDS = tuple(_props("blender", "rename_items")["renames"]["items"]["properties"]["kind"]["enum"])
CHECKS = tuple(_props("blender", "check_scene")["checks"]["items"]["enum"])
MODIFIER_OPS = tuple(_props("blender", "set_modifiers")["changes"]["items"]["properties"]["op"]["enum"])  # rule B20
MAX_MODIFIER_CHANGES = _props("blender", "set_modifiers")["changes"]["maxItems"]
SHADER_OPS = tuple(_props("blender", "edit_shader")["ops"]["items"]["properties"]["op"]["enum"])  # rule B21
MAX_SHADER_OPS = _props("blender", "edit_shader")["ops"]["maxItems"]
BAKE_SIZES = tuple(_props("blender", "export_to_daz")["map_size"]["enum"])  # the transfer's displacement maps
PROJECTIONS = tuple(_props("blender", "export_to_daz")["projection"]["enum"])
STUDIO_LIGHTS = _listed("blender", "set_world", r"Blender's own: ([a-z, ]+)\.", ", ")  # Blender's HDRIs
EXPORT_FORMATS = _listed("blender", "export_file", r"picks the format: ([.a-z ]+)\.", " ")
