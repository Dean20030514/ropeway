# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 8 acceptance: does a model still pick the right tools and arguments from our tool definitions?

Gives `claude -p` the instructions and tools/list of both servers and typical requests (in Chinese, as users write
them), asks for the tool calls it would make (nothing is executed), then checks every call against our argument
schemas and each request's expectations. Run it before and after a change to the descriptions and compare the
scores. A value written as the instructions' placeholder for an earlier call's result ('<from call N...>', N an
earlier call) is not held against the schema, and d1 and b2 accept one where it says what the request asks (plan
item 22, user decision).

Usage: python -I tools/tool_choice_check.py --label before|after [--model <alias>] [--tools-file <saved tools/list>]
Uses a small amount of Claude usage; touches no MCP configuration (no MCP servers, no built-in tools, run from a
temporary folder). The record goes to work/tool-choice/<time>-<label>.json. Exit code 0 = every request passed.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from dbmcp import catalog  # noqa: E402


def calls_of(answer, server):
    return [c for c in answer if c.get("server") == server]


def find(calls, tool, test=lambda a: True, after=-1):
    """Index of the first call of `tool` after position `after` whose arguments pass `test`, or -1."""
    for i, c in enumerate(calls):
        if i > after and c.get("tool") == tool:
            try:
                if test(c.get("arguments") or {}):
                    return i
            except (KeyError, TypeError, ValueError, AttributeError):
                pass
    return -1


def in_order(calls, *steps):
    """True when the (tool, test) steps occur in this order (other calls may come between)."""
    at = -1
    for tool, test in steps:
        at = find(calls, tool, test, at)
        if at < 0:
            return False
    return True


def text(value):
    return str(value or "").replace("\\", "/").lower()


# INSTRUCTIONS let a value that an earlier call's result gives be written as '<from call N...>' (N counted from 1
# over the request's calls, whatever the server); such a value is accepted only when N names an earlier call
PLACEHOLDER = re.compile(r"^\s*<\s*from call (\d+)\b", re.IGNORECASE)


def placeholder_from(value, at):
    """The 0-based index of the earlier call that `value`, a placeholder in the call at 0-based index `at`, names;
    None when `value` is not such a placeholder."""
    found = PLACEHOLDER.match(value) if isinstance(value, str) else None
    if found is None:
        return None
    n = int(found.group(1))
    return n - 1 if 1 <= n <= at else None


def value_at(arguments, path):
    """The value at an argument path as catalog.check_arguments names it ('changes[0].value'), or None."""
    value = arguments
    for name, index in re.findall(r"([^.\[\]]+)|\[(\d+)\]", path):
        try:
            value = value[int(index)] if index else value[name]
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    return value


def reads_upper_arm(call):
    return call.get("tool") in ("get_node_details", "find_properties") and "upperarm" in text(
        (call.get("arguments") or {}).get("node"))


def raised_45(calls):
    """d1: a set_properties call turning the left upper arm's rotation by 45 degrees. The value is a number, or a
    placeholder (saying 45) from an earlier call that read that bone; the property a rotation's name, or a placeholder
    (saying it is a rotation) from such a read."""
    for i, c in enumerate(calls):
        if c.get("server") != "daz" or c.get("tool") != "set_properties":
            continue
        for ch in (c.get("arguments") or {}).get("changes", []):
            if "upperarm" not in text(ch.get("node")):
                continue
            prop = ch.get("property")
            source = placeholder_from(prop, i)
            if not (str(prop).endswith("Rotate")
                    or source is not None and reads_upper_arm(calls[source]) and "rotat" in text(prop)):
                continue
            value = ch.get("value")
            if isinstance(value, (int, float)) and not isinstance(value, bool) and abs(value) == 45:
                return True
            source = placeholder_from(value, i)
            if source is not None and "45" in str(value) and reads_upper_arm(calls[source]):
                return True
    return False


def renamed_cube_dry(calls):
    """b2: rename_items with dry_run true whose renames all start from a Cube name, given as a list, or as a
    placeholder (saying Cube and Box) from an earlier get_scene_summary; and no rename that is not a dry run."""
    ok = False
    for i, c in enumerate(calls):
        if c.get("server") != "blender" or c.get("tool") != "rename_items":
            continue
        a = c.get("arguments") or {}
        if a.get("dry_run") is not True:
            return False
        renames = a.get("renames")
        if isinstance(renames, list):
            ok = ok or bool(renames) and all("cube" in text(r.get("from")) for r in renames)
        else:
            source = placeholder_from(renames, i)
            ok = ok or (source is not None and calls[source].get("tool") == "get_scene_summary"
                        and "cube" in text(renames) and "box" in text(renames))
    return ok


def light_aimed(calls):
    made = find(calls, "create_node", lambda a: a["kind"] == "spot_light")
    if made < 0:
        return False
    aimed = "genesis 9" in text(calls[made]["arguments"].get("aim_at"))
    return aimed or find(calls, "frame_camera", lambda a: a.get("mode") == "aim", made) >= 0


def red_metal(a):
    color = a.get("base_color")
    red = (color.lower().startswith("#f") or color.lower().startswith("#e")) if isinstance(color, str) else (
        color[0] >= 0.5 and color[1] <= 0.3 and color[2] <= 0.3)
    return a["material"] == "RedMetal" and a["objects"] == ["Cube"] and red and a.get("metallic", 0) >= 0.8


def cube_paths(a):
    return {re.sub(r"\s", "", c["path"]).replace("'", '"'): c["value"] for c in a["changes"] if c.get("object") == "Cube"}


def subdivision_and_height(a):
    paths = cube_paths(a)
    levels = paths.get('modifiers["Subdivision"].levels') == 2
    height = paths.get("location[2]") == 1 or (isinstance(paths.get("location"), list) and paths["location"][2] == 1)
    return levels and height


def cube_height(a):
    paths = cube_paths(a)
    return paths.get("location[2]") == 1 or (isinstance(paths.get("location"), list) and paths["location"][2] == 1)


def subdivision_levels(a):
    # plan item 22 added set_modifiers, the natural tool for a modifier's setting
    return a["object"] == "Cube" and any(c.get("op") == "set" and c.get("modifier") == "Subdivision"
                                         and (c.get("settings") or {}).get("levels") == 2 for c in a["changes"])


def subdivision_name(name, calls, at):
    """The Cube's Subdivision modifier named literally, or by a placeholder (saying subdivision) from an earlier
    get_object_details of Cube: its real name is what that call gives."""
    if name == "Subdivision":
        return True
    source = placeholder_from(name, at)
    return (source is not None and "subdiv" in text(name) and calls[source].get("tool") == "get_object_details"
            and (calls[source].get("arguments") or {}).get("object") == "Cube")


def levels_2_and_height(calls):
    """b5: Cube's Subdivision levels 2 and its height 1 m: one set_properties call with both, or set_modifiers for
    the levels and set_properties for the height; the modifier's name literal or a placeholder (subdivision_name)."""
    height = any(c.get("tool") == "set_properties" and cube_height(c.get("arguments") or {}) for c in calls)
    for i, c in enumerate(calls):
        a = c.get("arguments") or {}
        if c.get("server") != "blender":
            continue
        try:
            if c.get("tool") == "set_properties":
                for ch in a["changes"]:
                    # the path as written: cube_paths drops the spaces a placeholder has
                    found = re.fullmatch(r'\s*modifiers\[\s*"(.+)"\s*\]\s*\.\s*levels\s*',
                                         str(ch.get("path")).replace("'", '"'))
                    if (ch.get("object") == "Cube" and found and ch.get("value") == 2
                            and subdivision_name(found.group(1), calls, i) and cube_height(a)):
                        return True
            elif c.get("tool") == "set_modifiers" and a.get("object") == "Cube" and height:
                if any(ch.get("op") == "set" and (ch.get("settings") or {}).get("levels") == 2
                       and subdivision_name(ch.get("modifier"), calls, i) for ch in a["changes"]):
                    return True
        except (KeyError, TypeError, AttributeError):
            continue
    return False


def smile_dials(a):
    query = text(a["query"])
    return "smile" in query or "微笑" in query


def body_roughness(a):
    props = a.get("properties") or {}
    return ("genesis 9" in text(a["node"]) and props.get("Glossy Roughness") == 0.3
            and ("surfaces" not in a or "Body" in a["surfaces"]))


def cube_bevel(a):
    return a["object"] == "Cube" and any(c.get("op") == "add" and c.get("type") == "BEVEL"
                                         and (c.get("settings") or {}).get("width") == 0.05 for c in a["changes"])


def paint_roughness(a):
    return a["material"] == "Paint" and any(
        c.get("op") == "set_input" and c.get("node") == "Principled BSDF" and c.get("socket") == "Roughness"
        and c.get("value") == 0.2 for c in a["ops"])


REQUESTS = [
    ("d1", "daz", "把场景里 Genesis 9 的左上臂抬起 45 度。", raised_45),
    ("d2", "daz", "加一盏聚光灯，对准场景里的 Genesis 9。",
     lambda c: light_aimed(calls_of(c, "daz"))),
    ("d3", "daz", "用 Iray 渲染一张 1920×1080 的图，存到 D:\\renders\\shot1.png。",
     lambda c: find(calls_of(c, "daz"), "render_image",
                    lambda a: text(a["file"]) == "d:/renders/shot1.png" and a["width"] == 1920
                    and a["height"] == 1080) >= 0),
    # plan item 12 added send_to_blender, which does both steps in one call
    ("d4", "daz", "把选中的人物连同所有不为 0 的形变一起送到 Blender 里。",
     lambda c: (find(calls_of(c, "daz"), "export_to_blender", lambda a: a["active_morphs"] is True) >= 0
                and find(calls_of(c, "blender"), "import_daz_package") >= 0)
     or find(calls_of(c, "daz"), "send_to_blender", lambda a: a["export"]["active_morphs"] is True) >= 0),
    ("d5", "daz", "在内容库里找一个 Genesis 9 的坐姿，套到场景里的 Genesis 9 上。",
     lambda c: in_order(calls_of(c, "daz"), ("search_content", lambda a: a.get("kind") == "pose"
                                              or "pose" in text(a["query"])),
                        ("load_content", lambda a: "genesis 9" in text(a["target"])))),
    ("b1", "blender", "新建一个叫 RedMetal 的红色金属材质，给 Cube 用上。",
     lambda c: find(calls_of(c, "blender"), "set_material", red_metal) >= 0),
    ("b2", "blender", "把名字里带 Cube 的物体都改成 Box，先给我看看会怎么改，不要真改。", renamed_cube_dry),
    ("b3", "blender", "检查一下这个文件里有没有丢失的贴图，有没有用绝对路径的文件。",
     lambda c: find(calls_of(c, "blender"), "check_scene",
                    lambda a: "checks" not in a or {"missing_files", "absolute_paths"} <= set(a["checks"])) >= 0),
    ("b4", "blender", "让相机框住 Suzanne，然后用 Cycles 渲染，最多渲 30 秒。",
     lambda c: in_order(calls_of(c, "blender"), ("frame_camera", lambda a: a["objects"] == ["Suzanne"]
                                                  and a.get("mode", "frame") == "frame"),
                        ("render_image", lambda a: a["engine"] == "cycles" and a["max_seconds"] == 30))),
    ("b5", "blender", "把 Cube 的 Subdivision 修改器级别改成 2，再把它移到 z=1 米的高度。", levels_2_and_height),
    # plan item 22: the third batch of tools
    ("d6", "daz", "找出 Genesis 9 上所有和微笑有关的形变旋钮，告诉我它们现在的值。",
     lambda c: find(calls_of(c, "daz"), "find_properties", smile_dials) >= 0),
    ("d7", "daz", "把 Genesis 9 Body 表面的 Glossy Roughness 改成 0.3。",
     lambda c: find(calls_of(c, "daz"), "set_surface", body_roughness) >= 0),
    ("b6", "blender", "给 Cube 加一个 Bevel 修改器，宽度 0.05。",
     lambda c: find(calls_of(c, "blender"), "set_modifiers", cube_bevel) >= 0),
    ("b7", "blender", "把材质 Paint 里 Principled BSDF 的 Roughness 设成 0.2。",
     lambda c: find(calls_of(c, "blender"), "edit_shader", paint_roughness) >= 0),
]

INSTRUCTIONS = (
    "You are planning tool calls for two MCP servers, 'daz' (Daz Studio) and 'blender' (Blender). Their "
    "instructions, tool definitions (MCP tools/list) and the user requests are in the input. Do not call anything: "
    "for each request, "
    "write the tool calls you would make, in order, as you would send them. Where a value would come from an earlier "
    "call's result, write a string such as '<from call 1>'. Assume the scene has a figure 'Genesis 9' in Daz Studio "
    "and objects 'Cube', 'Suzanne' and 'Camera' and a material 'Paint' in Blender. Reply with only one JSON object, "
    "no other text: "
    '{"answers": [{"id": "<request id>", "calls": [{"server": "daz|blender", "tool": "<name>", "arguments": {}}]}]}'
)


TOOLS_FILE = None  # --tools-file: a saved tools/list of both servers, e.g. from before a change


def tools_list():
    if TOOLS_FILE:
        with open(TOOLS_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {app: [catalog.public(t) for t in catalog.tools(app)] for app in ("daz", "blender")}


def ask(model):
    # each server's instructions too, as clients send them: since plan item 24 they say what many tools share
    payload = {"instructions": {app: catalog.instructions(app) for app in ("daz", "blender")},
               "tools": tools_list(), "requests": [{"id": i, "request": r} for i, _, r, _ in REQUESTS]}
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("claude is not on PATH")
    cmd = [exe, "-p", INSTRUCTIONS, "--output-format", "json", "--tools", "", "--strict-mcp-config",
           "--setting-sources", ""]
    if model:
        cmd += ["--model", model]
    # claude may leave a helper process in the folder for a moment: a failed cleanup must not lose the answer
    with tempfile.TemporaryDirectory(prefix="dbmcp-choice-", ignore_cleanup_errors=True) as cwd:
        done = subprocess.run(cmd, input=json.dumps(payload, ensure_ascii=False), capture_output=True, text=True,
                              encoding="utf-8", cwd=cwd, timeout=600)
    try:
        outer = json.loads(done.stdout)
    except ValueError:
        raise SystemExit(f"claude exited {done.returncode}: {(done.stdout + done.stderr)[-2000:]}")
    reply = outer.get("result", "")
    if done.returncode != 0 or outer.get("is_error"):
        raise SystemExit(f"claude exited {done.returncode}: {reply[-2000:]}")
    start, end = reply.find("{"), reply.rfind("}")
    return outer, json.loads(reply[start:end + 1])


def placeholder_at(arguments, problem, at):
    """True when the schema `problem` is about a value that is a placeholder from an earlier call (the instructions
    allow one wherever an earlier result gives the value; its type is then unknown here)."""
    found = re.match(r"argument '([^']+)'", problem)
    return bool(found) and placeholder_from(value_at(arguments, found.group(1)), at) is not None


def score(answers):
    schemas = {app: {t["name"]: t["inputSchema"] for t in tools} for app, tools in tools_list().items()}
    by_id = {a.get("id"): a.get("calls") or [] for a in answers.get("answers", [])}
    rows = []
    for rid, app, request, expect in REQUESTS:
        calls = by_id.get(rid, [])
        problems = []
        for n, c in enumerate(calls, 1):
            schema = schemas.get(c.get("server"), {}).get(c.get("tool"))
            if schema is None:
                problems.append(f"call {n}: unknown tool {c.get('server')}.{c.get('tool')}")
            else:
                arguments = c.get("arguments") or {}
                problems += [f"call {n} ({c['tool']}): {e}" for e in catalog.check_arguments(schema, arguments)
                             if not placeholder_at(arguments, e, n - 1)]
        try:
            met = bool(expect(calls))
        except (KeyError, TypeError, ValueError, AttributeError, IndexError) as e:
            met, problems = False, problems + [f"expectation raised {e!r}"]
        rows.append({"id": rid, "request": request, "passed": met and not problems, "expectation_met": met,
                     "schema_problems": problems, "calls": calls})
    return rows


def main():
    global TOOLS_FILE
    parser = argparse.ArgumentParser(description="Check that a model picks the right tools from our definitions.")
    parser.add_argument("--label", required=True)
    parser.add_argument("--model")
    parser.add_argument("--tools-file", help="a saved tools/list ({'daz': [...], 'blender': [...]}) to use instead")
    args = parser.parse_args()
    TOOLS_FILE = args.tools_file
    sizes = {app: len(json.dumps(tools, separators=(",", ":"), ensure_ascii=False)) for app, tools in
             tools_list().items()}
    started = time.time()
    outer, answers = ask(args.model)
    rows = score(answers)
    passed = sum(r["passed"] for r in rows)
    record = {"label": args.label, "time": time.strftime("%Y-%m-%d %H:%M:%S"), "model": args.model or "default",
              "tools_list_chars": sizes, "seconds": round(time.time() - started, 1),
              "cost_usd": outer.get("total_cost_usd"), "passed": passed, "total": len(rows), "rows": rows}
    out_dir = os.path.join(ROOT, "work", "tool-choice")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, time.strftime("%Y%m%d-%H%M%S") + f"-{args.label}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    for r in rows:
        print(("PASS " if r["passed"] else "FAIL ") + r["id"] + ("" if r["passed"] else
              f"  expectation_met={r['expectation_met']} {r['schema_problems'][:3]}"))
    print(f"{passed}/{len(rows)} passed; tools/list chars {sizes}; record {path}")
    return 0 if passed == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
