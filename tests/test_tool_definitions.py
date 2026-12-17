# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The tool definitions sent to clients: their size, and that changing the wording never changes an argument.

Every tools/list is read by the model in each session (Codex, Cursor and dsh load all of it), so it has a budget.
tests/tool_schemas.json holds each tool's input schema without its descriptions: a deliberate change to an argument
(a new tool, a new option, another default) updates it with `python -I tests/test_tool_definitions.py --update`.
"""

import json
import os
import re
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # for --update under `python -I`
import _support  # noqa: E402,F401  (puts src/ on sys.path)

import tooldefs

SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tool_schemas.json")
# compact JSON of tools/list for 2025-06-18 and later clients; plan item 8 cut it from 18,374 and 20,611 characters
# (at least 20%, user decision 2026-12-07) to 14,032 and 16,255; plan item 9 allowed 18,000 and 19,000; for plan
# items 11 to 13 the user raised it to 20,000 and 22,000 (2026-12-07: all four clients now load tools on demand); for
# plan items 19 to 22 to 23,000 and 24,000 (2026-12-07, plan answer K). Plan item 24 shortened the descriptions and
# moved what many tools share into the servers' instructions: 21,748 and 23,977 became 19,376 and 22,256. The user
# had that cut measured by what models read (name, description, input schema; user decision 2026-12-08) and the
# budgets set to the result plus room for item 25's new argument. Ferry 0.4.0's cameras (import_daz_package's and
# send_to_blender's set_camera) took 19,652 and 22,264 to 19,740 and 22,405; the user raised the budgets to fit
# (2026-12-09) rather than cut other tools' text, and again for export_to_blender's all_cameras (19,826; 16,376 read).
# Ferry 0.4.0's lights and world (all_lights, set_world) took them to 19,949 and 22,535 (16,499 and 18,952 read); the
# user raised the budgets again (2026-12-09). For plan items 29d and 31-35 the user chose to raise them by what each
# item measures (2026-12-11, plan answer X): item 29d's wait_for_job cancel took Daz to 20,096 (16,645 read); item 31's
# clothing smoothing, face_groups and content_type took Blender to 23,382 (19,799 read). Item 33's shape groups and
# shape switch took Daz to 20,244 (16,793 read, +148) and Blender to 23,495 (19,912 read, +113). Item 34's cameras
# back to Daz (load_from_blender's cameras and set_camera, export_to_daz's cameras) took Daz to 20,548 (17,097 read,
# +304) and Blender to 23,819 (20,236 read, +324). Item 46's wait_for_job cancel (long Cycles renders stop) took
# Blender to 24,011 (20,427 read, +192).
BUDGET = {"daz": 20550, "blender": 24015}
# what models read of each tool: 18,298 and 20,394 before plan item 24, 15,926 and 18,673 after; 18,822 for Blender
# with set_camera
VISIBLE_BUDGET = {"daz": 17100, "blender": 20430}
CLAUDE_CODE_DESCRIPTION_LIMIT = 4096  # Claude Code cuts longer descriptions and searches only this much
# dsh registers these servers with toolLoading: on-demand (plan item 14): its prompt lists each tool by the first line
# of its description, cut to 157 characters and "..." past 160 (deepseek-harness mcp-client tool-loading.ts, 2026-12),
# so a description's first sentence has to fit in 157 and say on its own what the tool does
CATALOG_LINE, CATALOG_CUT = 160, 157
SENTENCE_END = re.compile(r"(?<!e\.g)(?<!i\.e)[.!?](?=\s|$)")


def first_sentence(description):
    found = SENTENCE_END.search(description)
    return description[:found.end()] if found else description


def catalog_text(description):
    """The text of a description dsh's on-demand catalog shows (before the "..." it adds when it cuts)."""
    line = " ".join(description.strip().split("\n", 1)[0].split())
    return line if len(line) <= CATALOG_LINE else line[:CATALOG_CUT]


def without_descriptions(value):
    if isinstance(value, dict):
        return {k: without_descriptions(v) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return [without_descriptions(v) for v in value]
    return value


def schemas():
    return {app: {t["name"]: without_descriptions(t["inputSchema"]) for t in tooldefs.tools(app)}
            for app in tooldefs.APP_NAMES}


def listed(app):
    return json.dumps([tooldefs.public(t) for t in tooldefs.tools(app)], separators=(",", ":"), ensure_ascii=False)


def visible(app):
    """What clients give the model of each tool: name, description and input schema (annotations and the title are
    for the client)."""
    return json.dumps([{k: t[k] for k in ("name", "description", "inputSchema")} for t in tooldefs.tools(app)],
                      separators=(",", ":"), ensure_ascii=False)


# confirming tools (S16) of which only the calls that apply need the preview and the token: the others run at once, so
# Claude Code is not asked before every call (no requiresUserInteraction in _meta; rule B20)
TOKEN_FOR_APPLY = {"set_modifiers"}


def form_problems(t, tools):
    """How the definition `t` differs from what tooldefs.tool() builds from its own fields, with rule S18's `_export`
    naming an app tool of the same server; empty when it has the server's form."""
    problems = []
    ann, schema = t.get("annotations", {}), t.get("inputSchema", {})
    props = dict(schema.get("properties", {}))
    if t.get("_confirm"):
        props.pop("confirm", None)  # tool() adds it
    try:
        rebuilt = tooldefs.tool(t["name"], t["title"], t["description"], props, schema.get("required", ()),
                                read_only=ann.get("readOnlyHint"), destructive=ann.get("destructiveHint"),
                                idempotent=ann.get("idempotentHint"), runs=t.get("_runs"),
                                timeout_s=t.get("_timeout_s"), confirm=t.get("_confirm"), detach=t.get("_detach"),
                                stop=t.get("_stop", False))
    except (KeyError, TypeError, ValueError) as e:
        return [f"cannot rebuild it: {e!r}"]
    if t["name"] in TOKEN_FOR_APPLY:
        rebuilt.pop("_meta", None)
    if "_export" in t:
        rebuilt["_export"] = t["_export"]
        first = next((x for x in tools if x["name"] == t["_export"]), None)
        if first is None or first["_runs"] != "app" or t.get("_runs") != "local":
            problems.append(f"_export {t['_export']!r} must name an app tool of this server, from a local tool")
    if t.get("_runs") not in ("server", "local", "app"):
        problems.append(f"_runs {t.get('_runs')!r} must be server, local or app")
    timeout = t.get("_timeout_s")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
        problems.append(f"_timeout_s {timeout!r} must be a positive number")
    problems += [f"{k} {t.get(k)!r} must be true or false" for k in ("_confirm", "_detach")
                 if not isinstance(t.get(k), bool)]
    problems += [f"{k}: {t.get(k)!r}, where tooldefs.tool() gives {rebuilt.get(k)!r}"
                 for k in sorted(set(t) | set(rebuilt)) if t.get(k) != rebuilt.get(k)]
    return problems


class ToolDefinitionsTest(unittest.TestCase):
    def test_arguments_match_the_snapshot(self):
        with open(SNAPSHOT, encoding="utf-8") as f:
            saved = json.load(f)
        current = schemas()
        for app in tooldefs.APP_NAMES:
            self.assertEqual(list(current[app]), list(saved[app]), f"{app}: tools differ from {SNAPSHOT}")
            for name, schema in current[app].items():
                self.assertEqual(schema, saved[app][name], f"{app}.{name}: arguments differ from the snapshot")

    def test_snapshot_comparison_catches_a_changed_default(self):
        # negative control: the comparison above sees a default that changed and ignores reworded descriptions
        current = schemas()
        changed = json.loads(json.dumps(current))
        changed["daz"]["get_scene_summary"]["properties"]["max_nodes"]["default"] = 201
        self.assertNotEqual(changed, current)
        reworded = tooldefs.tools("daz")
        reworded[3]["inputSchema"]["properties"]["max_nodes"]["description"] = "Anything."
        self.assertEqual(without_descriptions(reworded[3]["inputSchema"]), current["daz"][reworded[3]["name"]])

    def test_files_keep_their_layout(self):
        # plan item 30.4: protocol/tools-<app>.json are the source, edited by hand; dbmcp.exe embeds them. The layout
        # json.dumps(indent=2) writes keeps diffs small, and a duplicate key (json.load keeps the last) shows up here
        for app in tooldefs.APP_NAMES:
            with open(tooldefs.path_of(app), encoding="utf-8", newline="") as f:
                written = f.read()
            data = json.loads(written)
            self.assertEqual(written, tooldefs.text_of(data), f"protocol/tools-{app}.json: lay it out as text_of does")
            self.assertEqual(list(data), ["app", "instructions", "tools"])
            self.assertEqual(data["app"], app)

    def test_definitions_have_the_servers_form(self):
        # what tooldefs.tool() builds and the server relies on (the annotations, additionalProperties, a confirm
        # tool's token and _meta, rule S18's _export), now that nothing builds the files
        for app in tooldefs.APP_NAMES:
            names = [t["name"] for t in tooldefs.tools(app)]
            self.assertEqual(len(names), len(set(names)), f"{app}: a tool name twice")
            for t in tooldefs.tools(app):
                self.assertEqual(form_problems(t, tooldefs.tools(app)), [], f"{app}.{t['name']}")

    def test_form_check_sees_a_broken_definition(self):
        # negative control: each of these hand edits is reported
        tools = tooldefs.tools("blender")
        zap = next(t for t in tools if t["_confirm"] and t["name"] not in TOKEN_FOR_APPLY)
        apply = next(t for t in tools if t["name"] in TOKEN_FOR_APPLY)
        send = next(t for t in tools if "_export" in t)
        edits = [
            (zap, lambda t: t.pop("_meta")),
            (zap, lambda t: t["inputSchema"]["properties"].pop("confirm")),
            (zap, lambda t: t["annotations"].update(readOnlyHint=True)),
            (apply, lambda t: t.update(_meta=dict(tooldefs.ASK_USER))),
            (send, lambda t: t.update(_export="no_such_tool")),
            (tools[0], lambda t: t["inputSchema"].pop("additionalProperties")),
            (tools[0], lambda t: t["annotations"].update(title="Another")),
            (tools[0], lambda t: t.update(_runs="elsewhere")),
            (tools[0], lambda t: t.update(_timeout_s=-1)),
            (tools[0], lambda t: t.update(_detach=1)),
            (tools[0], lambda t: t.update(_extra=1)),
        ]
        for original, edit in edits:
            broken = json.loads(json.dumps(original))
            edit(broken)
            self.assertNotEqual(form_problems(broken, tools), [], broken["name"])

    def test_budget(self):
        for app, limit in BUDGET.items():
            size = len(listed(app))
            self.assertLessEqual(size, limit, f"{app} tools/list is {size} characters, over its budget of {limit}")
            size = len(visible(app))
            self.assertLessEqual(size, VISIBLE_BUDGET[app], f"{app}: models read {size} characters of its tools")
            for t in tooldefs.tools(app):
                self.assertLessEqual(len(t["description"]), CLAUDE_CODE_DESCRIPTION_LIMIT, t["name"])

    def test_first_sentence_fits_the_on_demand_catalog(self):
        long = []
        for app in tooldefs.APP_NAMES:
            for t in tooldefs.tools(app):
                first = first_sentence(t["description"])
                if not (first[:1].isupper() and catalog_text(t["description"]).startswith(first)):
                    long.append(f"{app}.{t['name']} ({len(first)}): {first}")
        self.assertEqual(long, [], "first sentences dsh's on-demand catalog would cut")

    def test_catalog_text_cuts_as_dsh_does(self):
        # negative control: a first sentence of 158 characters is cut (the "..." dsh adds must not pass for its full
        # stop); 157 fits; a description of 160 is shown whole, and only its first line
        head = "Do " + "x" * 153 + "."
        self.assertEqual(len(head), 157)
        self.assertTrue(catalog_text(head + " More words follow here.").startswith(head))
        self.assertFalse(catalog_text("Do x" + head[3:] + " More words follow here.").startswith("Do x" + head[3:]))
        self.assertEqual(catalog_text("Do " + "x" * 156 + "."), "Do " + "x" * 156 + ".")
        self.assertEqual(catalog_text("Short.\nSecond line."), "Short.")
        self.assertEqual(first_sentence("Set a value, e.g. 5. Then more."), "Set a value, e.g. 5.")


def update():
    with open(SNAPSHOT, "w", encoding="utf-8", newline="\n") as f:
        json.dump(schemas(), f, ensure_ascii=False, indent=1)
        f.write("\n")
    print(f"wrote {SNAPSHOT}")


if __name__ == "__main__":
    if sys.argv[1:] == ["--update"]:
        update()
    else:
        unittest.main()
