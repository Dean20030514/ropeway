# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 22 acceptance, Blender side (protocol/SPEC.md rules B20 and B21, with S16).

usage: python -I tests/blender/accept_item22.py [--versions 5.2,5.3] [--only window,background]

window:     each version in turn, never two at once, with a window opened behind other windows, running
            tests/blender/item22_scene.py (its known scene, saved as item22.blend in the Blender's run folder, and what
            Blender itself does where the checks depend on it: truth.json "probes", kept in the record).
            set_modifiers and edit_shader are called through the server; what they did is read back with
            run_blender_python (switched on by the scene script's test timer, as the user would), and Blender's own
            undo shows what one undo step takes back.
            set_modifiers: add (settings, index), set (numbers, arrays, an object pointer), move, remove in one call;
            ObjectModifiers.move lands where asked, also past modifiers removed in the same call; an Armature
            modifier's object set to a mesh is refused, not reported as set; a change Blender refuses part-way (an
            enum value, a move ObjectModifiers.move refuses, that pointer, a setting or an apply after an apply, an
            apply of a modifier Blender cannot copy that other changes follow) changes nothing, the applied mesh with
            its materials, UV maps and vertex groups included, and pushes no undo step.
            apply: the preview and token of S16 through the real server, the fingerprint Blender works out unchanged
            until the confirmation, Blender's own counts afterwards, one undo; a scene changed after the preview is
            refused; shape keys, a shared mesh and an object outside the view layer are refused before any preview;
            objects hidden with the eye icon or disabled in viewports are refused first or really applied, never
            previewed and then failed.
            edit_shader: the listing as Blender reads it; one patch with several node types, set_input,
            set_property (a Math operation, an image from a PNG the driver writes), a link replacing one, unlink; one
            undo; an op Blender refuses leaves the material untouched, with no copy, node tree or image left and no
            undo step; a shared material only with allow_shared; the Surface warning; all of shader.NODES.
background: the newest version in background mode (`--command dbmcp`): apply's preview, token, refusals and
            rollbacks, a confirmed apply and an edit_shader patch, without a window (no undo there).
Heavy: starts Blender; one run at a time, never in a subagent. Every Blender gets --factory-startup, a temporary
BLENDER_USER_RESOURCES (created before it starts) and its own TEMP/TMP inside the run folder, and the run's own mailbox;
Blender's temp folder, profile, open file and image files are checked to be in the run folder, and so is everything
the driver writes. The user's Blender profile folder and the system temp folder's quit.blend are compared before and
after; Blenders this run did not start are never touched, and those that came or went meanwhile (other sessions) are
notes, not failures. Writes work/blender-runs/item22-<time>/check.json (checks, notes, record). Exit code 0 = every
check passed.

Undo bookkeeping as in item 4b: run_blender_python pushes one undo step after its code; a tool call that changes
something one; a preview, a refused or failed call and edit_shader's listing none. after_undo() reads and then undoes
inside one call; state(undo=n) undoes n steps and then reads.
"""

import json
import os
import struct
import subprocess
import sys
import time
import traceback
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
sys.path.append(os.path.join(ROOT, "tools"))  # last: only for build_blender_ext
import accept_item3 as item3  # noqa: E402
import accept_item4b as item4b  # noqa: E402
import build_blender_ext  # noqa: E402
from accept_item3 import Instance, blender_exe, blender_pids, profile_snapshot  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "blender", "item22_scene.py")
EXT = "bl_ext.user_default." + build_blender_ext.EXT_ID  # the extension as item22_scene.py enables it
APPLY = [{"op": "apply", "modifier": "Subdivision"}]
WARNING = "nothing is linked to Surface of 'Material Output': the material renders black"

# ------------------------------------------------------------ set_modifiers' calls

# on "Stack" [Subdivision, Bevel, Mirror]: every op but apply, in one call
STACK_PATCH = [
    {"op": "add", "type": "SOLIDIFY", "modifier": "Shell", "settings": {"thickness": 0.05, "use_even_offset": True},
     "index": 1},
    {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2, "render_levels": 3}},
    {"op": "set", "modifier": "Mirror", "settings": {"use_axis": [True, True, False], "mirror_object": "Target"}},
    {"op": "move", "modifier": "Mirror", "index": 0},
    {"op": "remove", "modifier": "Bevel"},
    {"op": "add", "type": "DISPLACE", "settings": {"strength": 0.2, "direction": "Z"}}]
STACK_WANT = [["Mirror", "MIRROR", True, True, {"use_axis": [True, True, False], "mirror_object": "Target"}],
              ["Subdivision", "SUBSURF", True, True, {"levels": 2, "render_levels": 3,
                                                      "subdivision_type": "CATMULL_CLARK"}],
              ["Shell", "SOLIDIFY", True, True, {"thickness": 0.05, "use_even_offset": True}],
              ["Displace", "DISPLACE", True, True, {"strength": 0.2, "direction": "Z"}]]
# moves, one call after the other: (changes, Blender's order afterwards, the move's from and to)
MOVES = [([{"op": "move", "modifier": "Subdivision", "index": 2}], ["Bevel", "Mirror", "Subdivision"], (0, 2)),
         ([{"op": "move", "modifier": "Subdivision", "index": 1}], ["Bevel", "Subdivision", "Mirror"], (2, 1)),
         ([{"op": "add", "type": "WELD", "modifier": "Weld", "index": 0}, {"op": "remove", "modifier": "Bevel"},
           {"op": "move", "modifier": "Mirror", "index": 1}], ["Weld", "Mirror", "Subdivision"], (2, 1))]
# calls that fail part-way: (what, preview and confirm, object, changes, error code, words of the message)
FAILING = [
    ("an enum value only Blender refuses, after an add with an index, a set and a remove", False, "Stack",
     [{"op": "add", "type": "SOLIDIFY", "modifier": "Shell", "index": 0, "settings": {"thickness": 0.1}},
      {"op": "set", "modifier": "Subdivision", "settings": {"levels": 3}},
      {"op": "remove", "modifier": "Bevel"},
      {"op": "set", "modifier": "Subdivision", "settings": {"subdivision_type": "NOPE"}},
      {"op": "move", "modifier": "Mirror", "index": 0}],
     "invalid_arguments", ["changes[3]", "NOPE"]),
    ("an Armature modifier's object set to a mesh, after a set and an add", False, "Stack",
     [{"op": "set", "modifier": "Mirror", "settings": {"use_axis": [False, False, True]}},
      {"op": "add", "type": "SOLIDIFY", "modifier": "Shell"},
      {"op": "add", "type": "ARMATURE", "modifier": "Arm", "settings": {"object": "Other Mesh"}},
      {"op": "remove", "modifier": "Mirror"}],
     "invalid_arguments", ["changes[2].settings.object"]),
    ("a move ObjectModifiers.move refuses (the probed type behind a Subdivision), after a set", False, "Order",
     [{"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}},
      {"op": "move", "modifier": "Held", "index": 1},
      {"op": "remove", "modifier": "Subdivision"}],
     "invalid_arguments", ["changes[1]", "did not move"]),
    ("a setting Blender refuses after an apply, confirmed", True, "Applied",
     [{"op": "apply", "modifier": "Subdivision"},
      {"op": "set", "modifier": "Bevel", "settings": {"offset_type": "NOPE"}}],
     "invalid_arguments", ["changes[1]", "NOPE"]),
    ("an apply Blender refuses (an Armature modifier without an armature) after an apply, confirmed", True, "Applied",
     [{"op": "apply", "modifier": "Subdivision"}, {"op": "apply", "modifier": "Armature"}],
     "failed", ["changes[1]", "did not apply 'Armature'"]),
    ("an apply of a modifier Blender cannot copy (the probed type) that another change follows, confirmed", True,
     "Phys",
     [{"op": "apply", "modifier": "Physics"}, {"op": "set", "modifier": "Subdivision", "settings": {"levels": 2}}],
     "failed", ["changes[0]", "make this apply the last change"])]

# ------------------------------------------------------------ edit_shader's calls

# on "Paint" (Principled BSDF -> Material Output): 19 ops of every kind
SHADER_PATCH = [
    {"op": "add", "node": "M", "type": "ShaderNodeMath"},
    {"op": "set_property", "node": "M", "property": "operation", "value": "MULTIPLY"},
    {"op": "set_input", "node": "M", "socket": "Value_001", "value": 0.25},
    {"op": "link", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]},
    {"op": "add", "node": "Tex", "type": "ShaderNodeTexImage"},
    {"op": "set_property", "node": "Tex", "property": "image", "value": "@png"},  # the run's PNG
    {"op": "link", "from": ["Tex", "Color"], "to": ["Principled BSDF", "Base Color"]},
    {"op": "add", "node": "Noise", "type": "ShaderNodeTexNoise"},
    {"op": "add", "node": "Ramp", "type": "ShaderNodeValToRGB"},
    {"op": "link", "from": ["Noise", "Fac"], "to": ["Ramp", "Fac"]},
    {"op": "link", "from": ["Ramp", "Color"], "to": ["Principled BSDF", "Base Color"]},  # replaces Tex's
    {"op": "set_input", "node": "Principled BSDF", "socket": "Metallic", "value": 0.75},
    {"op": "set_input", "node": "Principled BSDF", "socket": "Emission Color", "value": "#ff8000"},
    {"op": "add", "node": "Mix", "type": "ShaderNodeMixShader"},
    {"op": "add", "node": "Glossy", "type": "ShaderNodeBsdfGlossy"},
    {"op": "link", "from": ["Principled BSDF", "BSDF"], "to": ["Mix", "Shader"]},
    {"op": "link", "from": ["Glossy", "BSDF"], "to": ["Mix", "Shader_001"]},
    {"op": "link", "from": ["Mix", "Shader"], "to": ["Material Output", "Surface"]},  # replaces the Principled's
    {"op": "unlink", "from": ["M", "Value"], "to": ["Principled BSDF", "Roughness"]}]
# Blender 4.0 merged Glossy into Anisotropic: the Add menu still offers ShaderNodeBsdfGlossy, and nodes.new makes a
# ShaderNodeBsdfAnisotropic for it (measured in 5.3.0, 2026-12-08); the node then reports the type it has
ALIASES = {"ShaderNodeBsdfGlossy": "ShaderNodeBsdfAnisotropic"}
PATCH_NODES = {"Principled BSDF": "ShaderNodeBsdfPrincipled", "Material Output": "ShaderNodeOutputMaterial",
               "M": "ShaderNodeMath", "Tex": "ShaderNodeTexImage", "Noise": "ShaderNodeTexNoise",
               "Ramp": "ShaderNodeValToRGB", "Mix": "ShaderNodeMixShader", "Glossy": ALIASES["ShaderNodeBsdfGlossy"]}
PATCH_LINKS = sorted([["Noise", "Fac", "Ramp", "Fac"], ["Ramp", "Color", "Principled BSDF", "Base Color"],
                      ["Principled BSDF", "BSDF", "Mix", "Shader"], ["Glossy", "BSDF", "Mix", "Shader_001"],
                      ["Mix", "Shader", "Material Output", "Surface"]])
# fails at ops[4] on the copy, after an image was loaded and nodes were added and linked
SHADER_FAILING = [
    {"op": "add", "node": "T2", "type": "ShaderNodeTexImage"},
    {"op": "set_property", "node": "T2", "property": "image", "value": "@png2"},
    {"op": "add", "node": "M2", "type": "ShaderNodeMath"},
    {"op": "link", "from": ["M2", "Value"], "to": ["Principled BSDF", "Roughness"]},
    {"op": "set_property", "node": "M2", "property": "operation", "value": "NOPE"}]
BG_SHADER = SHADER_PATCH[:6]

# ------------------------------------------------------------ what Blender reads (run_blender_python)

# The scene as Blender reads it: every object's stack (a few settings per type) and active modifier, every mesh
# object's mesh (counts, a sum of its coordinates, materials, UV maps, vertex groups and weights, attributes), every
# material's nodes (type, location, input values, a few settings, image) and links, and the data-block names.
STATE = r'''
def _v(x):
    if x is None or isinstance(x, (bool, int, str)):
        return x
    if isinstance(x, float):
        return round(x, 4) + 0.0
    if isinstance(x, bpy.types.ID):
        return x.name
    if isinstance(x, (set, frozenset)):
        return sorted(x)
    try:
        return [_v(y) for y in x]
    except TypeError:
        return str(x)

_KEYS = {"SUBSURF": ("levels", "render_levels", "subdivision_type"), "BEVEL": ("width", "segments", "offset_type"),
         "MIRROR": ("use_axis", "mirror_object"), "SOLIDIFY": ("thickness", "use_even_offset"),
         "DISPLACE": ("strength", "direction"), "ARMATURE": ("object",), "WELD": ("merge_threshold",)}

def _stack(o):
    return [[m.name, m.type, m.show_viewport, m.show_render, {k: _v(getattr(m, k)) for k in _KEYS.get(m.type, ())}]
            for m in o.modifiers]

def _mesh(o):
    me = o.data
    groups = {g.index: g.name for g in o.vertex_groups}
    return {"name": me.name, "users": me.users,
            "counts": [len(me.vertices), len(me.edges), len(me.polygons), len(me.loops)],
            "co": round(sum(v.co.x + 3 * v.co.y + 7 * v.co.z for v in me.vertices), 3) + 0.0,
            "materials": [m.name if m else None for m in me.materials],
            "material_index": sum((i + 1) * p.material_index for i, p in enumerate(me.polygons)),
            "uv": {l.name: round(sum(d.vector[0] + 2 * d.vector[1] for d in l.uv), 3) + 0.0 for l in me.uv_layers},
            "groups": sorted(groups.values()),
            "weights": round(sum((g.group + 1) * (v.index + 1) * g.weight for v in me.vertices for g in v.groups),
                             3) + 0.0,
            "attributes": sorted(a.name for a in me.attributes if not a.name.startswith(".")),
            "shape_keys": len(me.shape_keys.key_blocks) if me.shape_keys else 0}

def _tree(m):
    t = m.node_tree
    if t is None:
        return None
    nodes = {}
    for n in t.nodes:
        inputs = {}
        for s in n.inputs:
            if hasattr(s, "default_value"):
                try:
                    inputs[s.identifier] = _v(s.default_value)
                except Exception:
                    pass
        props = {p: getattr(n, p) for p in ("operation", "blend_type", "data_type") if hasattr(n, p)}
        if getattr(n, "image", None) is not None:
            props["image"] = n.image.name
        nodes[n.name] = {"type": n.bl_idname, "location": [round(n.location[0], 1), round(n.location[1], 1)],
                         "inputs": inputs, "props": props}
    return {"nodes": nodes, "links": sorted([k.from_node.name, k.from_socket.identifier, k.to_node.name,
                                             k.to_socket.identifier] for k in t.links)}

def _state():
    out = {"objects": {}, "materials": {m.name: _tree(m) for m in D.materials}, "meshes": sorted(D.meshes.keys()),
           "images": sorted(i.name for i in D.images if i.source != "VIEWER"),
           "node_groups": sorted(D.node_groups.keys()), "mode": C.mode}
    for o in D.objects:
        row = {"stack": _stack(o), "active_modifier": o.modifiers.active.name if o.modifiers.active else None,
               "slots": [s.material.name if s.material else None for s in o.material_slots]}
        if o.type == "MESH":
            row["mesh"] = _mesh(o)
        out["objects"][o.name] = row
    return out
'''

# the fingerprint the extension works out for an apply (S16), with its own code
FP = r'''
import importlib
_mods = importlib.import_module("%s.modifiers")
_files = importlib.import_module("%s.files")
def _fp(name):
    return _files.fingerprint(_mods.state(D.objects[name]))
''' % (EXT, EXT)

# the material as Blender reads it, for edit_shader's listing
LISTING = r'''
def _listing(name):
    m = D.materials[name]
    t = m.node_tree
    p = t.nodes["Principled BSDF"]
    def _r(x):
        return [round(y, 4) for y in x] if hasattr(x, "__len__") else round(x, 4)
    return {"nodes": [[n.name, n.bl_idname] for n in t.nodes],
            "links": [[k.from_node.name, k.from_socket.name, k.to_node.name, k.to_socket.name] for k in t.links],
            "inputs": {s: _r(p.inputs[s].default_value) for s in ("Base Color", "Roughness", "Metallic")},
            "users": [o.name for o in D.objects if any(s.material == m for s in o.material_slots)]}
'''

# every node type edit_shader's add makes, made with nodes.new in a material that is removed again
NODE_TYPES = r'''
import importlib
_types = list(importlib.import_module("%s.shader").NODES)
_m = D.materials.new("Throwaway Nodes")
_made, _bad = [], {}
for _t in _types:
    try:
        _made.append(_m.node_tree.nodes.new(_t).bl_idname)
    except Exception as _e:
        _bad[_t] = type(_e).__name__ + ": " + str(_e)
D.materials.remove(_m)
{"types": _types, "made": _made, "bad": _bad, "left": [m.name for m in D.materials if m.name.startswith("Throwaway")]}
''' % EXT

# where this Blender writes: its temp folder (autosave, quit.blend), its profile, the open file, image files
PATHS = r'''
[bpy.app.tempdir, bpy.utils.resource_path("USER"), D.filepath, bpy.utils.user_resource("EXTENSIONS"),
 sorted({bpy.path.abspath(i.filepath) for i in D.images if i.source == "FILE" and i.filepath})]
'''


def near(a, b, tolerance=1e-3):
    """Equal, numbers within `tolerance`, through dicts and lists."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(near(a[k], b[k], tolerance) for k in a)
    if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple)):
        return len(a) == len(b) and all(near(x, y, tolerance) for x, y in zip(a, b))
    if (isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool)
            and not isinstance(b, bool)):
        return abs(a - b) <= tolerance
    return a == b


def tiny_png(path, rgb):
    """A 2 x 2 RGBA PNG (one pixel `rgb`, three white), written with zlib and struct."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)
    rows = b"\0" + bytes([*rgb, 255, 255, 255, 255, 255]) + b"\0" + bytes([255] * 8)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(data)


def inside(path, folder):
    return os.path.normcase(os.path.abspath(path)).startswith(os.path.normcase(os.path.abspath(folder)) + os.sep)


class Tester(item4b.Tester):
    def __init__(self, run, client, inst, label, truth, window):
        super().__init__(run, client, inst, label)
        self.truth, self.window = truth, window
        self.probes = truth.get("probes") or {}
        self.png, self.png2 = os.path.join(inst.folder, "tiny.png"), os.path.join(inst.folder, "tiny2.png")
        tiny_png(self.png, (255, 0, 0))
        tiny_png(self.png2, (0, 0, 255))

    def keep(self, key, value):
        self.run.record.setdefault(self.label, {})[key] = value

    def group(self, name, fn):
        """As the parent's, with where it broke: the last frames of the traceback go into the detail."""
        try:
            fn()
        except Exception as e:  # one broken group does not stop the others
            where = " | ".join(f"{f.name}:{f.lineno} {f.line}" for f in traceback.extract_tb(e.__traceback__)[-3:])
            self.check(f"{name} ran to its end", False, f"{type(e).__name__}: {e} ({where})"[:1500])

    def ops(self, ops):
        """`ops` with the run's PNGs for '@png' and '@png2'."""
        files = {"@png": self.png, "@png2": self.png2}
        return [dict(op, value=files[op["value"]]) if isinstance(op.get("value"), str) and op["value"] in files
                else op for op in ops]

    def big(self, code, expression):
        """The value of `expression` after `code`, written by Blender to a file in the run folder and read here: a
        whole-scene state is longer than run_blender_python's 20,000-character cap (rule B5), which would hand back
        a cut string instead (two cut strings could even compare equal)."""
        self._big = getattr(self, "_big", 0) + 1
        path = os.path.join(self.inst.folder, f"value-{self._big}.json").replace("\\", "/")
        self.py(code + "\nimport json as _json\n"
                f"with open({path!r}, 'w', encoding='utf-8') as _f:\n    _json.dump({expression}, _f, default=str)\n"
                "None")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def state(self, undo=0):
        return self.big("bpy.ops.ed.undo()\n" * undo + STATE, "_state()")

    def after_undo(self, steps, setup="", expression="None"):
        """(state, value of `expression`, state after `steps` undos), read in one call before its own undo step."""
        return self.big(STATE + setup + "\n_a = _state()\n_x = " + expression + "\n" + "bpy.ops.ed.undo()\n" * steps,
                        "[_a, _x, _state()]")

    def preview(self, name, arguments):
        """(result, data) of a call without confirm: data has `confirm` when it is a preview."""
        r = self.tool(name, arguments)
        return r, (data_of(r) if not r.get("isError") else {})

    def confirmed(self, name, arguments, token):
        return self.tool(name, dict(arguments, confirm=token))

    def attempt(self, arguments, confirm):
        """set_modifiers once, or previewed and then confirmed: (the last result, whether it changed the scene, the
        preview's data or None)."""
        if not confirm:
            r = self.tool("set_modifiers", arguments)
            return r, not r.get("isError"), None
        r, d = self.preview("set_modifiers", arguments)
        if not d.get("confirm"):
            return r, not r.get("isError") and d.get("executed") is not False, d
        r = self.confirmed("set_modifiers", arguments, d["confirm"])
        return r, not r.get("isError"), d

    # ------------------------------------------------------------ S9, S16

    def listing(self):
        tools = {t["name"]: t for t in self.client.call("tools/list")["result"]["tools"]}
        self.check("tools/list gives the Blender tools in the catalog's order, set_modifiers and edit_shader among "
                   "them (rule S9)", list(tools) == [t["name"] for t in catalog.tools("blender")]
                   and {"set_modifiers", "edit_shader"} <= set(tools), list(tools))
        sm, es = tools.get("set_modifiers", {}), tools.get("edit_shader", {})
        self.check("set_modifiers takes confirm and is destructive, without requiresUserInteraction (only a call "
                   "that applies previews); edit_shader takes no confirm (rule S16)",
                   "confirm" in sm.get("inputSchema", {}).get("properties", {}) and "_meta" not in sm
                   and sm.get("annotations", {}).get("destructiveHint") is True
                   and "confirm" not in es.get("inputSchema", {}).get("properties", {})
                   and es.get("annotations", {}).get("readOnlyHint") is False,
                   {"set_modifiers": [sm.get("annotations"), sm.get("_meta")], "edit_shader": es.get("annotations")})

    # ------------------------------------------------------------ B20 without apply

    def stack_patch(self):
        s0 = self.state()
        d = self.data("set_modifiers", {"object": "Stack", "changes": STACK_PATCH})
        after, _, back = self.after_undo(1)
        got = after["objects"]["Stack"]["stack"]
        self.check("set_modifiers adds with settings and an index, sets numbers, an array and an object pointer, "
                   "moves and removes, in order, as Blender then reads the stack (rule B20)", near(got, STACK_WANT),
                   item4b.diff({"stack": STACK_WANT}, {"stack": got})[:8])
        c = d.get("changes", [])
        self.check("the result gives the stack before and after, an add's settings, a set's before and after, a "
                   "move's from and to (rule B20)",
                   [r["name"] for r in d.get("before", [])] == ["Subdivision", "Bevel", "Mirror"]
                   and [r["name"] for r in d.get("after", [])] == [x[0] for x in STACK_WANT] and len(c) == 6
                   and near(c[0], {"op": "add", "modifier": "Shell", "type": "SOLIDIFY",
                                   "settings": {"thickness": 0.05, "use_even_offset": True}})
                   and near(c[1].get("settings"), {"levels": {"before": 1, "after": 2},
                                                    "render_levels": {"before": 2, "after": 3}})
                   and c[2].get("settings") == {"use_axis": {"before": [True, False, False],
                                                             "after": [True, True, False]},
                                                "mirror_object": {"before": None, "after": "Target"}}
                   and c[3] == {"op": "move", "modifier": "Mirror", "from": 3, "to": 0}
                   and c[4] == {"op": "remove", "modifier": "Bevel", "type": "BEVEL"}
                   and near(c[5], {"op": "add", "modifier": "Displace", "type": "DISPLACE",
                                   "settings": {"strength": 0.2, "direction": "Z"}}), d)
        self.check("one undo takes the whole call back (rule B20, with B6)", back == s0, item4b.diff(s0, back)[:8])

    def moves(self):
        s0 = self.state()
        problems = []
        for changes, want, (start, end) in MOVES:
            d = self.data("set_modifiers", {"object": "Stack", "changes": changes})
            order = self.py("[m.name for m in D.objects['Stack'].modifiers]")
            move = next((c for c in d.get("changes", []) if c.get("op") == "move"), {})
            if order != want or (move.get("from"), move.get("to")) != (start, end) \
                    or [r["name"] for r in d.get("after", [])] != want:
                problems.append({"changes": changes, "blender": order, "want": want, "result": move})
        back = self.state(undo=2 * len(MOVES))
        self.check("ObjectModifiers.move puts the modifier at the index asked: to the end, back up, and among "
                   "modifiers a remove in the same call takes out (rule B20)", not problems, problems)
        self.check(f"{len(MOVES)} undos take the {len(MOVES)} calls back (rule B20, with B6)", back == s0,
                   item4b.diff(s0, back)[:8])

    def pointers(self):
        s0 = self.state()
        d = self.data("set_modifiers", {"object": "Stack", "changes": [
            {"op": "add", "type": "ARMATURE", "modifier": "Arm", "settings": {"object": "Rig"}}]})
        after, _, back = self.after_undo(1)
        arm = after["objects"]["Stack"]["stack"][-1]
        self.check("an Armature modifier's object takes an armature by its name (rule B20)",
                   arm == ["Arm", "ARMATURE", True, True, {"object": "Rig"}]
                   and (d.get("changes") or [{}])[0].get("settings") == {"object": "Rig"}, [arm, d.get("changes")])
        self.check("one undo takes it back (rule B20, with B6)", back == s0, item4b.diff(s0, back)[:8])
        args = {"object": "Stack", "changes": [{"op": "add", "type": "ARMATURE", "modifier": "Arm",
                                                "settings": {"object": "Other Mesh"}}]}
        ok, t = self.refused("set_modifiers", args, "changes[0].settings.object")
        now = self.state()
        blender = self.probes.get("armature_pointer")
        self.keep("armature object set to a mesh", {"tool": t, "blender alone": blender})
        self.check("an Armature modifier's object set to a mesh is refused, not reported as set, and no modifier is "
                   "left (what Blender alone does is in the record) (rule B20)", ok and now == s0,
                   [t, blender, item4b.diff(s0, now)[:4]])

    def failures(self):
        """Calls that fail part-way: each changes nothing (the whole scene compared), and none pushes an undo step."""
        s_before = self.state()
        self.data("set_modifiers", {"object": "Stack", "changes": [{"op": "set", "modifier": "Subdivision",
                                                                      "settings": {"levels": 2}}]})
        s1 = self.state()
        steps = 2  # the change and the read above
        found = {"Order": self.probes.get("move_refused"), "Phys": self.probes.get("uncopyable")}
        for what, confirm, obj, changes, code, words in FAILING:
            if obj in found and not found[obj]:
                # Blender 5.2.5 and 5.3.0 copied every type tried (measured 2026-12-08): the path is then not there
                self.run.note(f"{self.label}: {what}: skipped, this Blender has no such modifier type "
                              f"(truth.json probes: {json.dumps(self.probes)[:400]})")
                continue
            r, changed, d = self.attempt({"object": obj, "changes": changes}, confirm)
            t = text_of(r)
            if changed:  # it should not have: take it back so that the checks after this one see the scene as it was
                self.py("bpy.ops.ed.undo()\nNone" if self.window else "None")
                steps += 2
            now = self.state()
            steps += 1
            self.keep(f"refused: {obj}, {words[0]}", t[:600])
            ok = (not changed and bool(r.get("isError")) and code in t and all(w in t for w in words)
                  and (not confirm or bool((d or {}).get("confirm"))))
            self.check(f"{what}: refused, and the whole scene is as before (stack, settings, active modifier, the "
                       "mesh with its materials, UV maps, vertex groups and attributes, no mesh left over) (rule B20)",
                       ok and now == s1, [t[:400], item4b.diff(s1, now)[:6]])
        if self.window:
            back = self.state(undo=steps)
            self.check("the refused calls pushed no undo step: undoing the reads and the one change before them "
                       "reaches the state before that change (rule B20, with B6)", back == s_before,
                       item4b.diff(s_before, back)[:8])

    # ------------------------------------------------------------ B20 apply, with S16

    def applied(self, s0, after, e):
        """Whether `after` and the result `e` show Applied's Subdivision applied to the mesh of `s0`."""
        a, b = s0["objects"]["Applied"]["mesh"], after["objects"]["Applied"]["mesh"]
        return (b["counts"][0] == 26 and b["counts"][2] == 24
                and [x[0] for x in after["objects"]["Applied"]["stack"]] == ["Bevel", "Armature"]
                and (b["name"], b["materials"], sorted(b["uv"]), b["groups"], b["users"])
                == (a["name"], a["materials"], sorted(a["uv"]), a["groups"], a["users"])
                and "heat" in b["attributes"] and after["meshes"] == s0["meshes"]
                and e.get("changes") == [{"op": "apply", "modifier": "Subdivision", "type": "SUBSURF",
                                          "vertices": [8, 26], "faces": [6, 24]}]
                and e.get("mesh") == {"name": "Applied Mesh", "vertices": [8, 26], "faces": [6, 24]}
                and "notes" not in e)

    def applies(self):
        args = {"object": "Applied", "changes": APPLY}
        s0 = self.state()
        fp0 = self.py(FP + "\n_fp('Applied')")
        r, d = self.preview("set_modifiers", args)
        time.sleep(1.5)  # the window redraws meanwhile, as while the user reads the preview
        fp1 = self.py(FP + "\n_fp('Applied')")
        s1 = self.state()
        p = d.get("preview", {})
        self.check("a call that applies only previews, through the server: the object, its mesh's name, vertices and "
                   "faces, the modifier and that it is first, a token; nothing changes (rules B20 and S16)",
                   d.get("executed") is False and bool(d.get("confirm")) and p.get("tool") == "set_modifiers"
                   and p.get("object") == "Applied" and p.get("mesh") == "Applied Mesh"
                   and (p.get("vertices"), p.get("faces")) == (8, 6)
                   and p.get("will_apply") == [{"modifier": "Subdivision", "type": "SUBSURF", "first": True}]
                   and "fingerprint" not in p and s1 == s0, [text_of(r)[:600], item4b.diff(s0, s1)[:4]])
        self.check("the fingerprint the extension works out is the same before the preview and after it, the window "
                   "having redrawn, while nothing changed (rule S16)", isinstance(fp0, str) and fp0 == fp1, [fp0, fp1])
        r = self.confirmed("set_modifiers", args, d.get("confirm"))
        e = data_of(r) if not r.get("isError") else {}
        after, _, back = self.after_undo(1)
        self.check("confirmed, Blender applies it: 8 vertices and 6 faces become 26 and 24, the modifier is gone, the "
                   "mesh keeps its name, materials, UV maps, vertex groups and attribute; no other mesh appears; the "
                   "result says so (rule B20)", not r.get("isError") and self.applied(s0, after, e),
                   [text_of(r)[:600], item4b.diff(s0, after)[:8]])
        self.check("one undo takes the apply back: the mesh and the stack (rule B20, with B6)", back == s0,
                   item4b.diff(s0, back)[:8])
        # an apply that is not first: Blender applies it to the mesh without the modifiers above it, and says so
        args = {"object": "Applied", "changes": [{"op": "apply", "modifier": "Bevel"}]}
        r, d = self.preview("set_modifiers", args)
        r = self.confirmed("set_modifiers", args, d.get("confirm"))
        e = data_of(r) if not r.get("isError") else {}
        after, _, back = self.after_undo(1)
        m = after["objects"]["Applied"]
        self.check("an apply that is not first previews first false and, confirmed, writes Bevel into the mesh as "
                   "Blender then counts it, with a note (rule B20)",
                   (d.get("preview", {}).get("will_apply") or [{}])[0].get("first") is False and not r.get("isError")
                   and [x[0] for x in m["stack"]] == ["Subdivision", "Armature"]
                   and m["mesh"]["counts"][0] == (e.get("mesh") or {}).get("vertices", [0, -1])[1] != 8
                   and m["mesh"]["counts"][2] == (e.get("mesh") or {}).get("faces", [0, -1])[1]
                   and any("was not first" in n for n in e.get("notes", [])), [text_of(r)[:600], m["mesh"]["counts"]])
        self.check("one undo takes it back (rule B20, with B6)", back == s0, item4b.diff(s0, back)[:8])

    def apply_refused(self):
        s0 = self.state()
        for name, what, words in (("Keys", "a mesh with shape keys", ["shape keys"]),
                                  ("Twin A", "a mesh another object uses too", ["shared with Twin B"]),
                                  ("Excluded", "an object whose collection is excluded from the view layer",
                                   ["not in view layer"])):
            ok, t = self.refused("set_modifiers", {"object": name, "changes": APPLY}, *words)
            self.check(f"apply on {what} is invalid_arguments before any preview, saying why (rule B20)", ok, t)
        now = self.state()
        self.check("nothing changed (rule B20)", now == s0, item4b.diff(s0, now)[:6])

    def changed(self):
        """A scene changed between the preview and the confirmation: the confirmed call applies nothing."""
        args = {"object": "Applied", "changes": APPLY}
        active = self.state()["objects"]["Applied"]["active_modifier"]
        o = "_o = D.objects['Applied']\n"
        for what, change, restore in (
                ("a setting of the modifier", o + "_o.modifiers['Subdivision'].levels = 2",
                 o + "_o.modifiers['Subdivision'].levels = 1"),
                ("a modifier added to the stack", o + "_o.modifiers.new('Extra', 'SMOOTH')",
                 o + f"_o.modifiers.remove(_o.modifiers['Extra'])\n_o.modifiers.active = _o.modifiers[{active!r}]")):
            r, d = self.preview("set_modifiers", args)
            self.py(change + "\nNone")
            before = self.state()
            r = self.confirmed("set_modifiers", args, d.get("confirm"))
            now = self.state()
            if not r.get("isError"):  # applied after all: undo the read above and the apply before restoring
                self.py("bpy.ops.ed.undo()\n" * 2 + "None" if self.window else "None")
            self.py(restore + "\nNone")
            self.check(f"after the preview the user changed {what}: the confirmed call applies nothing (rules B20 and "
                       "S16)", bool(d.get("confirm")) and r.get("isError") and "changed since the preview" in text_of(r)
                       and now == before, [text_of(r)[:300], item4b.diff(before, now)[:4]])

    def hidden(self):
        """Measured: Blender may or may not apply a modifier of a hidden object. Refused before the preview, or applied
        for real; a preview that then fails is the defect (SPEC.md B20: what cannot be applied is refused first)."""
        for name, how in (("Hidden", "hidden with the eye icon (hide_set)"),
                          ("No Viewport", "disabled in viewports (hide_viewport)")):
            args = {"object": name, "changes": APPLY}
            s0 = self.state()
            r, d = self.preview("set_modifiers", args)
            if r.get("isError"):
                outcome = "refused before the preview"
                now = self.state()
                ok, detail = "invalid_arguments" in text_of(r) and now == s0, text_of(r)[:300]
            elif not d.get("confirm"):
                outcome, ok, detail = "neither refused nor previewed", False, text_of(r)[:300]
            else:
                r = self.confirmed("set_modifiers", args, d["confirm"])
                if r.get("isError"):
                    now = self.state()
                    outcome, ok = "previewed, then failed when confirmed", False
                    detail = [text_of(r)[:300], item4b.diff(s0, now)[:4]]
                else:
                    e = data_of(r)
                    after, _, back = self.after_undo(1)
                    m, m0 = after["objects"][name], s0["objects"][name]
                    outcome = "applied"
                    ok = ([x[0] for x in m["stack"]] == [] and m["mesh"]["counts"][0] != m0["mesh"]["counts"][0]
                          and [m["mesh"]["counts"][0], m["mesh"]["counts"][2]]
                          == [(e.get("mesh") or {}).get("vertices", [0, -1])[1],
                              (e.get("mesh") or {}).get("faces", [0, -1])[1]] and back == s0)
                    detail = [e.get("mesh"), m["mesh"]["counts"], item4b.diff(s0, back)[:4]]
            self.keep(f"apply on {name}", outcome)
            self.check(f"apply on an object {how} is refused before any preview, or applied as Blender then counts it "
                       "(one undo takes it back); never previewed and then failed (rule B20)", ok, [outcome, detail])

    # ------------------------------------------------------------ B21

    def shader_listing(self):
        d = self.data("edit_shader", {"material": "Paint"})
        blender = self.py(LISTING + "\n_listing('Paint')")
        bsdf = next((n for n in d.get("nodes", []) if n.get("name") == "Principled BSDF"), {})
        self.check("edit_shader lists a material as Blender reads it: nodes and types, links, the Principled BSDF's "
                   "input values, the objects using it; no warning (rule B21)",
                   [[n["name"], n["type"]] for n in d.get("nodes", [])] == blender["nodes"]
                   and [[k["from"][0], k["from"][1], k["to"][0], k["to"][1]] for k in d.get("links", [])]
                   == blender["links"] == [["Principled BSDF", "BSDF", "Material Output", "Surface"]]
                   and near({s: bsdf.get("inputs", {}).get(s) for s in blender["inputs"]}, blender["inputs"])
                   and d.get("users") == blender["users"] == ["Painted"] and d.get("users_total") == 1
                   and d.get("nodes_total") == len(blender["nodes"]) and d.get("links_total") == 1
                   and "notes" not in d, [d, blender])

    def shader_patch(self):
        s0 = self.state()
        d = self.data("edit_shader", {"material": "Paint", "ops": self.ops(SHADER_PATCH)})
        image = ("[list(D.images['tiny.png'].size), bpy.path.abspath(D.images['tiny.png'].filepath)] "
                 "if 'tiny.png' in D.images else None")
        after, picture, back = self.after_undo(1, expression=image)
        t = after["materials"]["Paint"]
        n = t["nodes"]
        orange = [1.0, round(item4b.srgb_to_linear(0x80 / 255), 4), 0.0, 1.0]
        self.check("edit_shader adds nodes of six types, sets a Math operation, inputs, a colour and an image from a "
                   "file, links (one replacing a link twice), unlinks, as Blender then reads the material (rule B21)",
                   {k: v["type"] for k, v in n.items()} == PATCH_NODES and t["links"] == PATCH_LINKS
                   and n["M"]["props"].get("operation") == "MULTIPLY" and near(n["M"]["inputs"].get("Value_001"), 0.25)
                   and n["Tex"]["props"].get("image") == "tiny.png"
                   and near(n["Principled BSDF"]["inputs"].get("Metallic"), 0.75)
                   and near(n["Principled BSDF"]["inputs"].get("Emission Color"), orange)
                   and picture is not None and picture[0] == [2, 2]
                   and os.path.normcase(picture[1]) == os.path.normcase(self.png)
                   if set(n) == set(PATCH_NODES) else False,
                   [item4b.diff({"nodes": PATCH_NODES, "links": PATCH_LINKS},
                                {"nodes": {k: v["type"] for k, v in n.items()}, "links": t["links"]})[:8], picture])
        rows = d.get("ops", [])
        self.check("the result gives each op: before and after of sets, the image with its file, the links each link "
                   "replaced, the link unlink removed; totals; no warning (rule B21)",
                   len(rows) == len(SHADER_PATCH)
                   and (rows[1].get("before"), rows[1].get("after")) == ("ADD", "MULTIPLY")
                   and (rows[2].get("socket"), rows[2].get("before"), rows[2].get("after")) == ("Value_001", 0.5, 0.25)
                   and (rows[5].get("after") or {}).get("image") == "tiny.png"
                   and os.path.normcase((rows[5].get("after") or {}).get("file", "")) == os.path.normcase(self.png)
                   and rows[10].get("replaced") == [["Tex", "Color"]]
                   and rows[17].get("replaced") == [["Principled BSDF", "BSDF"]]
                   and rows[18] == {"op": "unlink", "removed": [{"from": ["M", "Value"],
                                                                 "to": ["Principled BSDF", "Roughness"]}]}
                   and d.get("nodes_total") == 8 and d.get("links_total") == 5 and "notes" not in d, d)
        self.check("one undo takes the patch back: nodes, links, values, and the image is gone (rule B21, with B6)",
                   back == s0 and "tiny.png" not in back["images"], item4b.diff(s0, back)[:8])

    def shader_failure(self):
        s_before = self.state()
        self.data("edit_shader", {"material": "Paint", "ops": [
            {"op": "set_input", "node": "Principled BSDF", "socket": "Metallic", "value": 0.3}]})
        s1 = self.state()
        ok, t = self.refused("edit_shader", {"material": "Paint", "ops": self.ops(SHADER_FAILING)}, "ops[4]", "NOPE")
        s2 = self.state()
        self.keep("edit_shader refused", t)
        self.check("an op Blender refuses (a Math operation it lacks) after an image was loaded and nodes were added "
                   "and linked: refused, the material untouched, no copy of it, node tree or image left (rule B21)",
                   ok and s2 == s1 and "tiny2.png" not in s2["images"]
                   and not any(m.startswith("Paint.") for m in s2["materials"]),
                   [t, item4b.diff(s1, s2)[:6]])
        if self.window:
            back = self.state(undo=3)
            self.check("the refused call pushed no undo step: three undos reach the state before the change before it "
                       "(rule B21, with B6)", back == s_before, item4b.diff(s_before, back)[:8])

    def shader_shared(self):
        s0 = self.state()
        ops = [{"op": "set_input", "node": "Principled BSDF", "socket": "Roughness", "value": 0.1}]
        listed = self.data("edit_shader", {"material": "Shared Paint"})
        ok, t = self.refused("edit_shader", {"material": "Shared Paint", "ops": ops}, "used by 2 objects", "Share A",
                             "Share B", "allow_shared")
        s1 = self.state()
        self.check("a material in slots of two objects is listed with both, and changed only with allow_shared: "
                   "refused without, nothing changes (rule B21)",
                   listed.get("users") == ["Share A", "Share B"] and listed.get("users_total") == 2 and ok and s1 == s0,
                   [t, listed.get("users"), item4b.diff(s0, s1)[:4]])
        d = self.data("edit_shader", {"material": "Shared Paint", "ops": ops, "allow_shared": True})
        seen = self.py("[round(D.objects[n].material_slots[0].material.node_tree.nodes['Principled BSDF']"
                       ".inputs['Roughness'].default_value, 4) for n in ('Share A', 'Share B')]")
        after, _, back = self.after_undo(2)  # the read above and the change
        self.check("with allow_shared it changes for both objects, and the result says so (rule B21)",
                   seen == [0.1, 0.1] and d.get("notes") == ["used by 2 objects, which all changed: Share A, Share B"],
                   [seen, d.get("notes")])
        self.check("one undo takes it back (rule B21, with B6)", back == s0, item4b.diff(s0, back)[:8])

    def surface(self):
        s0 = self.state()
        d = self.data("edit_shader", {"material": "Paint", "ops": [{"op": "unlink", "to": ["Material Output",
                                                                                             "Surface"]}]})
        listed = self.data("edit_shader", {"material": "Paint"})
        after, _, back = self.after_undo(1)
        self.check("unlinking Surface is done with a warning, not refused, and the listing warns too (rule B21)",
                   WARNING in d.get("notes", []) and WARNING in listed.get("notes", [])
                   and (d.get("ops") or [{}])[0].get("removed") == [{"from": ["Principled BSDF", "BSDF"],
                                                                     "to": ["Material Output", "Surface"]}]
                   and not any(k[2] == "Material Output" for k in after["materials"]["Paint"]["links"]),
                   [d, listed.get("notes")])
        self.check("the listing pushed no undo step: one undo takes the unlink back (rule B21, with B6)", back == s0,
                   item4b.diff(s0, back)[:8])

    def node_types(self):
        direct = self.py(NODE_TYPES)
        types = direct["types"]
        self.keep("shader.NODES made with nodes.new", {"count": len(types), "bad": direct["bad"]})
        differ = {t: m for t, m in zip(types, direct["made"]) if t != m}
        self.check("this Blender makes each of the extension's 45 shader node types with nodes.new, in a throwaway "
                   "material removed again, a known alias aside (rule B21)",
                   len(types) == 45 and len(direct["made"]) == 45 and all(ALIASES.get(t) == m for t, m in differ.items())
                   and not direct["bad"] and not direct["left"],
                   {"count": len(types), "differ": differ, "bad": direct["bad"], "left": direct["left"]})
        s0 = self.state()
        ops = [{"op": "add", "node": f"N{i:02d}", "type": kind} for i, kind in enumerate(types)]
        d = self.data("edit_shader", {"material": "All Nodes", "ops": ops})
        after, _, back = self.after_undo(1)
        added = {k: v["type"] for k, v in after["materials"]["All Nodes"]["nodes"].items()
                 if len(k) == 3 and k[0] == "N" and k[1:].isdigit()}
        made = [ALIASES.get(kind, kind) for kind in types]
        self.check("edit_shader adds all of them to one material in one call, each under its name, a known alias "
                   "reported as the type it makes (rule B21)",
                   [r.get("type") for r in d.get("ops", [])] == made
                   and added == {f"N{i:02d}": kind for i, kind in enumerate(made)},
                   item4b.diff({f"N{i:02d}": kind for i, kind in enumerate(made)}, added)[:8])
        self.check("one undo takes them back (rule B21, with B6)", back == s0, item4b.diff(s0, back)[:8])

    # ------------------------------------------------------------ isolation

    def paths(self):
        got = self.py(PATHS)
        found = [p for p in got[:4] if p] + list(got[4])
        outside = [p for p in found if not inside(p, self.run.dir)]
        outside += [p for p in (self.png, self.png2, self.inst.root) if not inside(p, self.run.dir)]
        self.keep("paths", got)
        self.check("Blender's temp folder (autosave, quit.blend), its profile, the open file, every image file, the "
                   "driver's PNGs and the mailbox are inside the run folder", len(found) >= 4 and not outside,
                   {"outside": outside, "paths": got})

    # ------------------------------------------------------------ background mode

    def background_apply(self):
        args = {"object": "Applied", "changes": APPLY}
        s0 = self.state()
        r, d = self.preview("set_modifiers", args)
        s1 = self.state()
        self.check("without a window a call that applies previews with a token and changes nothing (rules B20 and "
                   "S16)", d.get("executed") is False and bool(d.get("confirm")) and s1 == s0, text_of(r)[:400])
        r = self.confirmed("set_modifiers", args, d.get("confirm"))
        e = data_of(r) if not r.get("isError") else {}
        after = self.state()
        self.check("without a window the confirmed apply works: 26 vertices and 24 faces, the modifier gone, the "
                   "mesh's name, materials, UV maps and vertex groups kept, no other mesh (rule B20)",
                   not r.get("isError") and self.applied(s0, after, e), [text_of(r)[:600], item4b.diff(s0, after)[:8]])

    def background_shader(self):
        d = self.data("edit_shader", {"material": "Paint", "ops": self.ops(BG_SHADER)})
        t = self.state()["materials"]["Paint"]
        self.check("without a window edit_shader patches: a Math node set to multiply feeding Roughness, an image "
                   "texture with the run's PNG (rule B21)",
                   t["nodes"].get("M", {}).get("props", {}).get("operation") == "MULTIPLY"
                   and ["M", "Value", "Principled BSDF", "Roughness"] in t["links"]
                   and t["nodes"].get("Tex", {}).get("props", {}).get("image") == "tiny.png"
                   and len(d.get("ops", [])) == len(BG_SHADER), [d, t["links"]])


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item22-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.notes, self.record = [], {}

    def note(self, text):
        """What this run saw but did not cause (other sessions' Blenders): listed, never a failure."""
        self.notes.append(text)
        print("note " + text, flush=True)

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        """Item 4b's, with this item's scene script."""
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender 5.2.5 and 5.3.0 ignore a profile folder that does not exist
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=temp, TMP=temp)
        if background:
            cmd = [blender_exe(version), "-b", "--factory-startup", "--python", SCENE, *extra]
        else:
            cmd = [blender_exe(version), "--factory-startup", "--no-window-focus", "-p", "60", "60", "1100", "700",
                   "--python", SCENE, *extra]
        proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                stdout=self.log(os.path.join(folder, "log.txt")), stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return Instance(version, folder, root, proc)

    def started(self, inst, label):
        truth = inst.truth()
        self.record[label] = {"probes": truth.get("probes"), "stacks": truth.get("stacks"),
                              "in_view_layer": truth.get("in_view_layer")}
        return truth

    def window_run(self, version):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        label = f"Blender {inst.truth()['version']}"
        truth = self.started(inst, label)
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item22")
        try:
            t = Tester(self, client, inst, label, truth, window=True)
            t.group("tools/list", t.listing)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            # hidden objects last: what Blender does with them is not known before this run
            for name, fn in (("set_modifiers", t.stack_patch), ("moves", t.moves), ("object pointers", t.pointers),
                             ("failed changes", t.failures), ("apply", t.applies), ("apply refused", t.apply_refused),
                             ("changed scene", t.changed), ("edit_shader listing", t.shader_listing),
                             ("edit_shader patch", t.shader_patch), ("edit_shader failure", t.shader_failure),
                             ("edit_shader shared", t.shader_shared), ("Surface warning", t.surface),
                             ("node types", t.node_types), ("paths", t.paths), ("hidden objects", t.hidden)):
                t.group(name, fn)
            inst.trigger("stop")
            try:
                code = inst.proc.wait(60)
            except subprocess.TimeoutExpired:
                code = None
            self.check(f"{label} quits; its quit.blend is in the run's temp folder", code is not None
                       and os.path.isfile(os.path.join(inst.folder, "temp", "quit.blend"))
                       and inst.presence() is None, f"exit {code}")
        finally:
            client.close()

    def background_phase(self, version):
        root = os.path.join(self.dir, "mailbox-background")
        inst = self.launch(version, f"background-{version}", root, background=True,
                           extra=["--command", "dbmcp", "--max-seconds", "90", "--allow-python"])
        if not self.ready(inst):
            return
        label = f"background Blender {inst.truth()['version']}"
        truth = self.started(inst, label)
        client = Client(root, self.log(os.path.join(self.dir, "server-background.txt")), app="blender",
                        name="accept_item22")
        try:
            t = Tester(self, client, inst, label, truth, window=False)
            for name, fn in (("paths", t.paths), ("apply refused", t.apply_refused), ("changed scene", t.changed),
                             ("failed changes", t.failures), ("apply", t.background_apply),
                             ("edit_shader failure", t.shader_failure), ("edit_shader", t.background_shader)):
                t.group(name, fn)
        finally:
            client.close()
        try:
            code = inst.proc.wait(120)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"background Blender {version} stops after --max-seconds and removes its presence (rule B1)",
                   code == 0 and inst.presence() is None, f"exit {code}")

    def user_owned(self, before):
        """The user's profile and quit.blend; other sessions' Blenders coming or going are notes."""
        ours = sorted(p.pid for p in self.procs)
        now = blender_pids()
        went, came = sorted(before["blenders"] - now), sorted(now - before["blenders"] - set(ours))
        meanwhile = {"went": went, "came": came}
        self.record["other_blenders"] = {"before": sorted(before["blenders"]), "after": sorted(now - set(ours)),
                                         "ours": ours, **meanwhile}
        after = profile_snapshot()
        changed = sorted(k for k in set(before["profile"]) | set(after) if before["profile"].get(k) != after.get(k))
        self.check("the user's Blender profile folder is unchanged", not changed,
                   {"changed": changed[:10], "other Blenders meanwhile": meanwhile} if changed else "")
        quit_now = item4b.stat_or_none(item4b.SYSTEM_QUIT)
        self.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                   quit_now == before["quit"],
                   "" if quit_now == before["quit"]
                   else {"file": item4b.SYSTEM_QUIT, "other Blenders meanwhile": meanwhile})
        if went or came:
            self.note(f"Blenders this run did not start changed meanwhile (other sessions; this run stops only the "
                      f"Blenders it started, pids {ours}): went {went}, came {came}; still running "
                      f"{sorted(before['blenders'] & now)}")
        else:
            self.check("Blenders this run did not start are still running, untouched", True,
                       f"pids {sorted(before['blenders'])}; this run's {ours}")

    def finish(self):
        for p in self.procs:
            if p.poll() is None:  # only processes this run started
                p.kill()
        for f in self.logs:
            f.close()
        failed = [r for r in self.results if not r["ok"]]
        with open(os.path.join(self.dir, "check.json"), "w", encoding="utf-8") as f:
            json.dump({"results": self.results, "failed": len(failed), "notes": self.notes, "record": self.record}, f,
                      ensure_ascii=False, indent=1, default=str)
        print(f"{len(self.results) - len(failed)} passed, {len(failed)} failed"
              + (f", {len(self.notes)} note(s) about other sessions" if self.notes else "") + f"; {self.dir}")
        return 1 if failed else 0


def main(argv):
    only = {"window", "background"}
    versions = ["5.2", "5.3"]
    if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    run = Run()
    before = {"profile": profile_snapshot(), "quit": item4b.stat_or_none(item4b.SYSTEM_QUIT),
              "blenders": blender_pids()}
    try:
        if "window" in only:
            for v in versions:  # one at a time
                run.window_run(v)
        if "background" in only:
            run.background_phase(versions[-1])
    finally:
        run.user_owned(before)
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
