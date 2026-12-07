"""The tool definitions sent to clients: their size, and that changing the wording never changes an argument.

Every tools/list is read by the model in each session (Codex, Cursor and dsh load all of it), so it has a budget.
tests/tool_schemas.json holds each tool's input schema without its descriptions: a deliberate change to an argument
(a new tool, a new option, another default) updates it with `python -I tests/test_tool_definitions.py --update`.
"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # for --update under `python -I`
import _support  # noqa: E402,F401  (puts src/ on sys.path)

from dbmcp import catalog

SNAPSHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tool_schemas.json")
# compact JSON of tools/list for 2025-06-18 and later clients; plan item 8 cut it from 18,374 and 20,611 characters
# (at least 20%, user decision 2026-12-07) to 14,032 and 16,255; with plan item 9's tools it stays below where it was
BUDGET = {"daz": 18000, "blender": 19000}
CLAUDE_CODE_DESCRIPTION_LIMIT = 4096  # Claude Code cuts longer descriptions and searches only this much


def without_descriptions(value):
    if isinstance(value, dict):
        return {k: without_descriptions(v) for k, v in value.items() if k != "description"}
    if isinstance(value, list):
        return [without_descriptions(v) for v in value]
    return value


def schemas():
    return {app: {t["name"]: without_descriptions(t["inputSchema"]) for t in catalog.tools(app)}
            for app in catalog.APP_NAMES}


def listed(app):
    return json.dumps([catalog.public(t) for t in catalog.tools(app)], separators=(",", ":"), ensure_ascii=False)


class ToolDefinitionsTest(unittest.TestCase):
    def test_arguments_match_the_snapshot(self):
        with open(SNAPSHOT, encoding="utf-8") as f:
            saved = json.load(f)
        current = schemas()
        for app in catalog.APP_NAMES:
            self.assertEqual(list(current[app]), list(saved[app]), f"{app}: tools differ from {SNAPSHOT}")
            for name, schema in current[app].items():
                self.assertEqual(schema, saved[app][name], f"{app}.{name}: arguments differ from the snapshot")

    def test_snapshot_comparison_catches_a_changed_default(self):
        # negative control: the comparison above sees a default that changed and ignores reworded descriptions
        current = schemas()
        changed = json.loads(json.dumps(current))
        changed["daz"]["get_scene_summary"]["properties"]["max_nodes"]["default"] = 201
        self.assertNotEqual(changed, current)
        reworded = catalog.tools("daz")
        reworded[3]["inputSchema"]["properties"]["max_nodes"]["description"] = "Anything."
        self.assertEqual(without_descriptions(reworded[3]["inputSchema"]), current["daz"][reworded[3]["name"]])

    def test_budget(self):
        for app, limit in BUDGET.items():
            size = len(listed(app))
            self.assertLessEqual(size, limit, f"{app} tools/list is {size} characters, over its budget of {limit}")
            for t in catalog.tools(app):
                self.assertLessEqual(len(t["description"]), CLAUDE_CODE_DESCRIPTION_LIMIT, t["name"])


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
