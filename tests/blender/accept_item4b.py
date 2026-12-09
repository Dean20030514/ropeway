# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 4b acceptance (protocol/SPEC.md rules B2 and B6 to B12, with S9).

usage: python -I tests/blender/accept_item4b.py [--versions 5.2,5.3] [--only window,background]

window:     each version in turn, never two at once, with a window opened behind other windows, running
            tests/blender/item4b_scene.py. The seven tools of item 4b are called through the server; what they did is
            read back with run_blender_python (switched on by the scene script's test timer, as the user would), and
            Blender's own undo (bpy.ops.ed.undo) shows what one undo step takes back. Then Blender quits.
background: the newest version in background mode (`--command dbmcp`): the tools without a window.
Heavy: starts Blender and renders; one run at a time, never in a subagent. Every Blender gets --factory-startup, a
temporary BLENDER_USER_RESOURCES and its own TEMP/TMP inside the run folder, and the run's own mailbox. The user's
Blender profile folder and the system temp folder's quit.blend are compared before and after; Blender processes this
run did not start are listed, never touched. Writes work/blender-runs/item4b-<time>/check.json. Exit code 0 = every
check passed.

Undo bookkeeping: run_blender_python pushes an undo step of its own after its code, so a read is one step, a tool call
one step, and a failed call none. after_undo() reads the state and then undoes inside one call, before its own step.
"""

import base64
import json
import os
import subprocess
import sys
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
from accept_item3 import Instance, blender_exe, blender_pids, profile_snapshot  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, jpeg_size, png_size, text_of  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "blender", "item4b_scene.py")
SYSTEM_QUIT = os.path.join(os.environ.get("TEMP", ""), "quit.blend")
LIGHT_POWER = {"point_light": ("POINT", 10.0), "sun_light": ("SUN", 1.0), "spot_light": ("SPOT", 10.0),
               "area_light": ("AREA", 10.0)}
MESH_KINDS = ("cube", "uv_sphere", "ico_sphere", "cylinder", "cone", "plane", "monkey")
# what item4b_scene.py plants; anything else check_scene reports is a false positive
EXPECTED_CHECKS = {
    "unused_data": [["materials", "Unused Mat"], ["meshes", "Orphan Mesh"]],
    "no_material": ["Plain Ball"],
    "missing_files": [["images", "Missing Rel"], ["images", "Missing Tex"]],
    "absolute_paths": [["images", "Abs Tex"], ["images", "Missing Tex"]],
    "unapplied_scale": ["Mirror", "Scaled Box"],
    "duplicate_names": [["objects", "Rock.001"]],
    "non_manifold": ["Open Plane", "Wire Thing"],
}

# The scene as Blender reads it, for comparing before and after (planted orphans left out: whether Blender's undo
# keeps blocks with no users is not what these checks are about).
STATE = r'''
def _r(v):
    return [round(x, 4) + 0.0 for x in v]

def _state():
    s, L = C.scene, C.view_layer
    out = {"objects": {}, "materials": {}, "scene_camera": s.camera.name if s.camera else None,
           "active": L.objects.active.name if L.objects.active else None, "mode": C.mode}
    for o in s.objects:
        out["objects"][o.name] = {
            "type": o.type, "data": o.data.name if o.data else None, "world": _r(o.matrix_world.translation),
            "rotation": _r(o.matrix_world.to_euler()), "scale": _r(o.scale),
            "parent": o.parent.name if o.parent else None, "hide": o.hide_get(), "hide_render": o.hide_render,
            "materials": [m.material.name if m.material else None for m in o.material_slots],
            "selected": o.select_get()}
    for m in D.materials:
        if m.name == "Unused Mat":
            continue
        p = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.node_tree else None
        out["materials"][m.name] = {
            "users": m.users, "nodes": len(m.node_tree.nodes) if m.node_tree else 0,
            "base_color": _r(p.inputs["Base Color"].default_value) if p else None,
            "roughness": round(p.inputs["Roughness"].default_value, 4) if p else None,
            "emission_strength": round(p.inputs["Emission Strength"].default_value, 4) if p else None,
            "diffuse_color": _r(m.diffuse_color)}
    out["meshes"] = sorted(k for k in D.meshes.keys() if k != "Orphan Mesh")
    for kind in ("cameras", "lights", "collections"):
        out[kind] = sorted(getattr(D, kind).keys())
    out["images"] = sorted(i.name for i in D.images if i.source != "VIEWER")
    out["energy"] = {l.name: round(l.energy, 4) for l in D.lights}
    out["lens"] = {c.name: round(c.lens, 4) for c in D.cameras}
    r, i = s.render, s.render.image_settings
    out["render"] = {"engine": r.engine, "res": [r.resolution_x, r.resolution_y, r.resolution_percentage],
                     "format": [i.file_format, i.color_mode, i.color_depth, i.quality],
                     "compositing": r.use_compositing, "sequencer": r.use_sequencer,
                     "cycles": [round(s.cycles.time_limit, 3), s.cycles.samples], "eevee": s.eevee.taa_render_samples}
    return out
'''

# what Blender's Add menu makes, at its defaults (removed again in the same call)
ADD_MENU = r'''
_out = {}
for _kind, _op in (("cube", bpy.ops.mesh.primitive_cube_add), ("uv_sphere", bpy.ops.mesh.primitive_uv_sphere_add),
                   ("ico_sphere", bpy.ops.mesh.primitive_ico_sphere_add),
                   ("cylinder", bpy.ops.mesh.primitive_cylinder_add), ("cone", bpy.ops.mesh.primitive_cone_add),
                   ("plane", bpy.ops.mesh.primitive_plane_add), ("monkey", bpy.ops.mesh.primitive_monkey_add)):
    _op(location=(0, 0, -20))
    C.view_layer.update()
    _o = C.active_object
    _me = _o.data
    _out[_kind] = [len(_me.vertices), len(_me.polygons), [round(x, 4) for x in _o.dimensions], sorted(_me.uv_layers.keys())]
    D.objects.remove(_o)
    D.meshes.remove(_me)
_out
'''

SHAPES = ("{n: [len(D.objects[n].data.vertices), len(D.objects[n].data.polygons), "
          "[round(x, 4) for x in D.objects[n].dimensions], sorted(D.objects[n].data.uv_layers.keys())] "
          "for n in %s}")

AIM = r'''
import mathutils
def _aim(name, target):
    o, t = D.objects[name], D.objects[target]
    corners = [t.matrix_world @ mathutils.Vector(c) for c in t.bound_box]
    centre = sum(corners, mathutils.Vector()) / 8
    forward = o.matrix_world.to_3x3().normalized() @ mathutils.Vector((0, 0, -1))
    return round(forward.normalized().dot((centre - o.matrix_world.translation).normalized()), 6)
'''

FRAMED = r'''
import mathutils
from bpy_extras.object_utils import world_to_camera_view
def _framed(camera, names):
    cam = D.objects[camera]
    pts = [world_to_camera_view(C.scene, cam, D.objects[n].matrix_world @ mathutils.Vector(c))
           for n in names for c in D.objects[n].bound_box]
    return {"x": [round(min(p.x for p in pts), 4), round(max(p.x for p in pts), 4)],
            "y": [round(min(p.y for p in pts), 4), round(max(p.y for p in pts), 4)],
            "z_min": round(min(p.z for p in pts), 4),
            "views": [a.spaces.active.region_3d.view_perspective for a in C.screen.areas if a.type == "VIEW_3D"]
                     if C.screen else []}
'''


def srgb_to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def diff(a, b, path=""):
    """Where two states differ, as short lines."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b), key=str):
            if k not in a or k not in b:
                out.append(f"{path}{k}: {'only after' if k not in a else 'only before'}")
            else:
                out += diff(a[k], b[k], f"{path}{k}.")
        return out
    return [] if a == b else [f"{path[:-1]}: {a!r} -> {b!r}"]


def keys(items):
    return sorted([i["kind"], i["name"]] if "kind" in i else i["object"] for i in items)


def close(a, b, tolerance=1e-3):
    return len(a) == len(b) and all(abs(x - y) <= tolerance for x, y in zip(a, b))


class Problem(Exception):
    pass


class Tester:
    """The checks against one Blender, through one client."""

    def __init__(self, run, client, inst, label):
        self.run, self.client, self.inst, self.label = run, client, inst, label

    def check(self, name, ok, detail: object = ""):
        return self.run.check(f"{self.label}: {name}", ok, detail)

    def group(self, name, fn):
        try:
            fn()
        except Exception as e:  # one broken group does not stop the others
            self.check(f"{name} ran to its end", False, f"{type(e).__name__}: {e}"[:1000])

    def tool(self, name, arguments=None, timeout=120):
        return self.client.tool(name, arguments or {}, timeout)[0]

    def data(self, name, arguments=None, timeout=120):
        r = self.tool(name, arguments, timeout)
        if r.get("isError"):
            raise Problem(f"{name} {arguments}: {text_of(r)[:600]}")
        return data_of(r)

    def py(self, code):
        r = self.tool("run_blender_python", {"code": code})
        if r.get("isError"):
            raise Problem(f"run_blender_python: {text_of(r)[:800]}")
        return data_of(r)["value"]

    def state(self, undo=0):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE + "\n_state()")

    def after_undo(self, steps, setup="", expression="None"):
        """(state, value of `expression`, state after `steps` undos), read in one call before its own undo step."""
        return self.py(STATE + setup + "\n_a = _state()\n_x = " + expression + "\n" + "bpy.ops.ed.undo()\n" * steps
                       + "[_a, _x, _state()]")

    def refused(self, name, arguments, *words, code="invalid_arguments"):
        r = self.tool(name, arguments)
        t = text_of(r)
        return bool(r.get("isError")) and code in t and all(w in t for w in words), t[:300]

    # ------------------------------------------------------------ B12

    def check_scene(self, truth):
        r = self.tool("check_scene")
        d = data_of(r) if not r.get("isError") else {}
        checks = d.get("checks", {})
        # rule S20: a check that found nothing gives only its count, a list not cut no "more"
        got = {name: keys(c.get("items", [])) for name, c in checks.items()}
        want = dict(EXPECTED_CHECKS, unused_data=sorted(EXPECTED_CHECKS["unused_data"] + truth["factory_unused"]))
        self.check("check_scene finds each planted problem and what Blender's startup file leaves unused, nothing "
                   "else (rule B12)", got == want and truth["factory_unused"], [diff(want, got)[:10],
                                                                                truth["factory_unused"]])
        rows = {name: {(i.get("object") or i.get("name")): i for i in c.get("items", [])}
                for name, c in checks.items()}
        counted = all(c["count"] == len(c.get("items", [])) and "more" not in c for c in checks.values())
        detail_ok = (rows["unapplied_scale"]["Mirror"].get("negative") is True
                     and "negative" not in rows["unapplied_scale"]["Scaled Box"]
                     and rows["non_manifold"]["Open Plane"]["open_edges"] == 4
                     and rows["non_manifold"]["Wire Thing"]["wire_edges"] == 1
                     and rows["missing_files"]["Missing Rel"]["path"] == "//textures/missing_rel.png"
                     and rows["no_material"]["Plain Ball"]["slots"] == 0) if got == want else False
        self.check("check_scene's counts and details: negative scale, open and wire edges, paths as stored "
                   "(rule B12)", counted and detail_ok, {k: rows.get(k) for k in ("unapplied_scale", "non_manifold")})
        r = self.tool("check_scene", {"checks": ["unapplied_scale"], "max_items": 1})
        d = data_of(r) if not r.get("isError") else {}
        c = d.get("checks", {})
        self.check("check_scene runs only the checks asked for and cuts lists at max_items (rule B12)",
                   list(c) == ["unapplied_scale"] and c["unapplied_scale"]["count"] == 2
                   and len(c["unapplied_scale"]["items"]) == 1 and c["unapplied_scale"]["more"] is True, c)

    def check_scene_reads_only(self):
        before = self.state()
        self.tool("check_scene")
        after = self.state()
        self.check("check_scene changes nothing (rule B12)", before == after, diff(before, after)[:8])

    # ------------------------------------------------------------ B6, B7

    def create(self):
        s0 = self.state()
        d = self.data("create_object", {"kind": "cube", "name": "MCP Box", "location": [0, 3, 1], "size": 1})
        after, _, back = self.after_undo(1)
        box = after["objects"].get("MCP Box", {})
        selected = sorted(n for n, o in after["objects"].items() if o["selected"])
        self.check("create_object adds a cube of the size asked where asked, alone selected and active, as Blender "
                   "reads it (rule B7)",
                   d["name"] == "MCP Box" and d["dimensions"] == [1.0, 1.0, 1.0]
                   and d["bounding_box"] == {"min": [-0.5, 2.5, 0.5], "max": [0.5, 3.5, 1.5]}
                   and box.get("world") == [0.0, 3.0, 1.0] and box.get("data") == "MCP Box"
                   and selected == ["MCP Box"] and after["active"] == "MCP Box" and "MCP Box" in after["meshes"],
                   {"tool": d, "blender": box, "selected": selected})
        self.check("one undo takes create_object back (rule B6)", back == s0, diff(s0, back)[:8])

        menu = self.py(ADD_MENU)
        s0 = self.state()
        made = {}
        for i, kind in enumerate(catalog.BLENDER_KINDS):
            made[kind] = self.data("create_object", {"kind": kind, "location": [3.0 * i - 18.0, -10.0, 1.0]})
        names = [made[k]["name"] for k in MESH_KINDS]
        after, shapes, back = self.after_undo(len(made), expression=SHAPES % json.dumps(names))
        problems = []
        for kind, d in made.items():
            o = after["objects"].get(d["name"], {})
            want_type = "MESH" if kind in MESH_KINDS else kind.split("_")[-1].upper()
            if d["type"] != want_type or o.get("type") != want_type:
                problems.append(f"{kind}: type {d['type']} / {o.get('type')}")
            if kind in LIGHT_POWER and (d["light"]["type"], d["light"]["energy"]) != LIGHT_POWER[kind]:
                problems.append(f"{kind}: light {d['light']}")
            if kind == "camera" and d["camera"]["lens"] != 50.0:
                problems.append(f"camera lens {d['camera']}")
            if kind in MESH_KINDS:
                ours, theirs = shapes[d["name"]], menu[kind]
                if ours[0:2] != theirs[0:2] or ours[3] != theirs[3] or not close(ours[2], theirs[2]):
                    problems.append(f"{kind}: ours {ours} vs Add menu {theirs}")
        taken = [k for k in ("cube", "camera") if not any("was taken" in n for n in made[k].get("notes", []))]
        self.check("create_object makes every kind as the Add menu does: mesh counts, size, UV map, light power, "
                   "lens (rule B7)", not problems, problems[:8])
        self.check("a name in use gets Blender's suffix, and the result says so (rule B7)",
                   made["cube"]["name"] == "Cube.001" and not taken, [made["cube"]["name"], taken])
        self.check(f"{len(made)} undos take back {len(made)} create_object calls (rule B6)", back == s0,
                   diff(s0, back)[:8])

        s0 = self.state()
        cam = self.data("create_object", {"kind": "camera", "name": "MCP Cam", "location": [0, -8, 3],
                                          "aim_at": "Cube", "lens": 35})
        empty = self.data("create_object", {"kind": "empty", "name": "MCP Empty", "location": [2, 2, 2],
                                            "parent": "Cube", "size": 1})
        lamp = self.data("create_object", {"kind": "point_light", "name": "MCP Lamp", "location": [0, 0, 5],
                                           "energy": 250, "color": [1, 0.5, 0.25]})
        after, aim, back = self.after_undo(3, AIM, '_aim("MCP Cam", "Cube")')
        e = after["objects"].get("MCP Empty", {})
        self.check("create_object's aim_at, parent (keeping the world position), energy, colour and lens "
                   "(rule B7)",
                   aim > 0.9999 and after["lens"].get("MCP Cam") == 35.0 and e.get("parent") == "Cube"
                   and e.get("world") == [2.0, 2.0, 2.0] and empty["parent"] == "Cube"
                   and after["energy"].get("MCP Lamp") == 250.0 and lamp["light"]["color"] == [1.0, 0.5, 0.25]
                   and cam["camera"]["lens"] == 35.0,
                   {"aim": aim, "empty": e, "lamp": lamp.get("light")})
        self.check("undo takes them back (rule B6)", back == s0, diff(s0, back)[:8])
        cases = [({"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}, ["cameras, lights and empties"]),
                 ({"kind": "cube", "energy": 5}, ["energy is only for"]),
                 ({"kind": "camera", "parent": "No Such"}, ["no object named"]),
                 ({"kind": "camera", "collection": "Nope"}, ["no collection named"])]
        results = [self.refused("create_object", a, *w) for a, w in cases]
        now = self.state()
        self.check("create_object refuses bad arguments clearly and adds nothing (rules B6 and B7)",
                   all(ok for ok, _ in results) and now == s0, [t for ok, t in results if not ok][:4])

    # ------------------------------------------------------------ B8

    def properties(self):
        s0 = self.state()
        changes = [{"object": "Cube", "path": "location[2]", "value": 1.5},
                   {"object": "Cube", "path": "rotation_euler", "value": [0, 0, 0.5]},
                   {"path": "render.resolution_x", "value": 800},
                   {"object": "Light", "path": "data.energy", "value": 500},
                   {"path": "render.engine", "value": "CYCLES"},
                   {"object": "Cube", "path": "hide_render", "value": True},
                   {"object": "Child", "path": "parent", "value": "Cube"},
                   {"object": "Plain Ball", "path": "hide", "value": True},
                   {"object": "Camera", "path": "data.lens", "value": 0.5}]
        d = self.data("set_properties", {"changes": changes})["changes"]
        after, _, back = self.after_undo(1)
        o = after["objects"]
        want = [(0.0, 1.5), ([0.0, 0.0, 0.0], [0.0, 0.0, 0.5]), (s0["render"]["res"][0], 800),
                (s0["energy"]["Light"], 500.0), (s0["render"]["engine"], "CYCLES"), (False, True), (None, "Cube"),
                (False, True), (s0["lens"]["Camera"], 1.0)]
        got = [(c["before"], c["after"]) for c in d]
        blender = (o["Cube"]["world"][2] == 1.5 and o["Cube"]["rotation"] == [0.0, 0.0, 0.5]
                   and after["render"]["res"][0] == 800 and after["energy"]["Light"] == 500.0
                   and after["render"]["engine"] == "CYCLES" and o["Cube"]["hide_render"] is True
                   and o["Child"]["parent"] == "Cube" and o["Child"]["world"] == s0["objects"]["Child"]["world"]
                   and o["Plain Ball"]["hide"] is True and after["lens"]["Camera"] == 1.0)
        self.check("set_properties sets numbers, array items, arrays, enums, booleans, parent and hide, each "
                   "reported before and after as Blender reads it (rule B8)", got == want and blender,
                   {"tool": got, "want": want, "blender_ok": blender})
        self.check("set_properties gives units, degrees for rotations, and Blender's limits when it clamps "
                   "(rule B8)",
                   d[0]["unit"] == "LENGTH" and d[1]["after_degrees"] == [0.0, 0.0, 28.6479]
                   and d[8].get("clamped") is True and d[8].get("requested") == 0.5 and d[8].get("min") == 1.0,
                   [d[0], d[1], d[8]])
        self.check("one undo takes all of set_properties back (rule B6)", back == s0, diff(s0, back)[:8])
        cases = [({"object": "Cube", "path": "name", "value": "X"}, ["rename_items"]),
                 ({"object": "Cube", "path": "data", "value": "X"}, ["pointer"]),
                 ({"object": "Cube", "path": "matrix_world", "value": [1]}, ["matrix"]),
                 ({"object": "Cube", "path": "type", "value": "MESH"}, ["read-only"]),
                 ({"object": "Cube", "path": "display_type", "value": "NOPE"}, ["NOPE", "not found in", "WIRE"]),
                 ({"object": "Cube", "path": "location", "value": [1, 2]}, ["list of 3"]),
                 ({"object": "Cube", "path": "nope_prop", "value": 1}, ["has no property"]),
                 ({"object": "Child", "path": "parent", "value": "Child"}, ["one of its children"]),
                 ({"object": "Cube", "path": "location[7]", "value": 1}, ["out of range"])]
        results = [self.refused("set_properties", {"changes": [c]}, *w) for c, w in cases]
        now = self.state()
        self.check("set_properties refuses strings, pointers, matrices, read-only properties, unknown enum values "
                   "(listing the valid ones), wrong lengths, cycles; nothing changes (rules B6 and B8)",
                   all(ok for ok, _ in results) and now == s0, [t for ok, t in results if not ok][:4])

    # ------------------------------------------------------------ B9

    def renames(self):
        s0 = self.state()
        renames = [{"from": "Cube", "to": "Hero Box"}, {"kind": "material", "from": "Shared Mat", "to": "Paint"}]
        dry = self.data("rename_items", {"renames": renames, "dry_run": True})
        s1 = self.state()
        self.check("rename_items dry_run reports what would change and changes nothing (rule B9)",
                   [r["status"] for r in dry["renames"]] == ["would_rename"] * 2 and dry["renamed"] == 0
                   and s1 == s0, [dry, diff(s0, s1)[:4]])
        d = self.data("rename_items", {"renames": renames})
        after, _, back = self.after_undo(1)
        self.check("rename_items renames objects and materials as the dry run said (rule B9)",
                   d["renamed"] == 2 and "Hero Box" in after["objects"] and "Cube" not in after["objects"]
                   and "Paint" in after["materials"] and "Shared Mat" not in after["materials"]
                   and [r["status"] for r in d["renames"]] == ["renamed"] * 2, d)
        self.check("one undo takes the renames back (rule B6)", back == s0, diff(s0, back)[:8])
        cases = [([{"from": "Cube", "to": "Camera"}], ["already named"]),
                 ([{"from": "Cub", "to": "X"}], ["no object named", "Cube"]),
                 ([{"from": "Cube", "to": "A"}, {"from": "Cube", "to": "B"}], ["renamed twice"]),
                 ([{"from": "Cube", "to": "A"}, {"from": "Light", "to": "A"}], ["two renames give"]),
                 ([{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}], ["already named"]),
                 ([{"kind": "material", "from": "Nope Mat", "to": "X"}], ["no material named"])]
        results = [self.refused("rename_items", {"renames": r}, *w) for r, w in cases]
        now = self.state()
        self.check("rename_items refuses names in use, unknown names (with similar ones), duplicates; nothing is "
                   "renamed (rules B6 and B9)", all(ok for ok, _ in results) and now == s0,
                   [t for ok, t in results if not ok][:4])

    # ------------------------------------------------------------ B10

    def materials(self):
        s0 = self.state()
        args = {"material": "MCP Blue", "base_color": "#3366ff", "roughness": 0.3, "objects": ["Cube", "Plain Ball"]}
        d1 = self.data("set_material", args)
        s1 = self.state()
        d2 = self.data("set_material", args)
        after, _, back = self.after_undo(3)
        blue = [round(srgb_to_linear(v / 255.0), 4) for v in (0x33, 0x66, 0xFF)] + [1.0]
        m = s1["materials"].get("MCP Blue", {})
        self.check("set_material creates a Principled material ('#rrggbb' as sRGB) and puts it in the one slot, or "
                   "a new slot, as Blender reads it (rule B10)",
                   d1["created"] is True and m.get("base_color") == blue and m.get("roughness") == 0.3
                   and m.get("diffuse_color") == blue
                   and [(a["object"], a["action"], a["previous"]) for a in d1["assigned"]]
                   == [("Cube", "replaced", "Material"), ("Plain Ball", "added", None)]
                   and s1["objects"]["Cube"]["materials"] == ["MCP Blue"]
                   and s1["objects"]["Plain Ball"]["materials"] == ["MCP Blue"], [d1, m])
        self.check("the same set_material again adds no node and no slot (rule B10)",
                   d2["created"] is False and [a["action"] for a in d2["assigned"]] == ["already_assigned"] * 2
                   and after["materials"]["MCP Blue"]["nodes"] == m.get("nodes")
                   and after["objects"]["Cube"]["materials"] == ["MCP Blue"]
                   and after["objects"]["Plain Ball"]["materials"] == ["MCP Blue"], d2)
        self.check("undo takes set_material back, the material too (rule B6)", back == s0, diff(s0, back)[:8])

        s0 = self.state()
        glow = self.data("set_material", {"material": "Glow", "emission_color": [1, 0.5, 0]})
        slot = self.data("set_material", {"material": "Custom Mat", "objects": ["Multi Slot"], "slot": 0})
        after, _, back = self.after_undo(2)
        self.check("an emission colour with strength 0 gets strength 1 and a note; a material of its own setup is "
                   "assigned into the slot asked (rule B10)",
                   glow["changed"].get("emission_strength", {}).get("after") == 1.0 and glow.get("notes")
                   and after["materials"]["Glow"]["emission_strength"] == 1.0
                   and after["objects"]["Multi Slot"]["materials"] == ["Custom Mat", "Custom Mat"]
                   and slot["assigned"][0]["previous"] == "Shared Mat", [glow, slot])
        self.check("undo takes them back (rule B6)", back == s0, diff(s0, back)[:8])
        cases = [({"material": "Shared Mat", "objects": ["Multi Slot"]}, ["give slot"]),
                 ({"material": "Shared Mat", "objects": ["Multi Slot"], "slot": 5}, ["does not exist"]),
                 ({"material": "Custom Mat", "base_color": [1, 0, 0]}, ["its own node setup"]),
                 ({"material": "Fresh", "objects": ["Light"]}, ["has no materials"]),
                 ({"material": "Fresh", "base_color": [1, 0, 0, 0.5], "alpha": 0.5}, ["not both"])]
        results = [self.refused("set_material", a, *w) for a, w in cases]
        now = self.state()
        self.check("set_material refuses unclear slots, custom node setups, objects without materials; nothing "
                   "changes and no material is left behind (rules B6 and B10)",
                   all(ok for ok, _ in results) and now == s0, [t for ok, t in results if not ok][:4])

    def framing(self):
        s0 = self.state()
        d = self.data("frame_camera", {"camera": "Camera", "objects": ["Cube", "Scaled Box"]})
        after, framed, back = self.after_undo(1, FRAMED, '_framed("Camera", ["Cube", "Scaled Box"])')
        span = max(framed["x"][1] - framed["x"][0], framed["y"][1] - framed["y"][0])
        inside = framed["x"][0] >= 0 and framed["y"][0] >= 0 and framed["x"][1] <= 1 and framed["y"][1] <= 1
        self.check("frame_camera frames the objects: all in view, filling it, at the render's aspect (rule B10)",
                   inside and span > 0.8 and framed["z_min"] > 0 and d["mode"] == "frame",
                   {"framed": framed, "span": span})
        self.check("frame_camera makes it the scene camera and the viewport looks through it (rule B10)",
                   after["scene_camera"] == "Camera" and "CAMERA" in framed["views"]
                   and d["viewport_looks_through"] is True, framed["views"])
        self.check("one undo takes the camera move back (rule B6)", back == s0, diff(s0, back)[:8])
        s0 = self.state()
        d = self.data("frame_camera", {"camera": "Light", "objects": ["Cube"]})
        after, aim, back = self.after_undo(1, AIM, '_aim("Light", "Cube")')
        self.check("frame_camera aims a light (mode aim) without making it the scene camera (rule B10)",
                   d["mode"] == "aim" and aim > 0.9999 and after["scene_camera"] == s0["scene_camera"], [d, aim])
        self.check("undo takes the aim back (rule B6)", back == s0, diff(s0, back)[:8])
        cases = [({"camera": "Light", "objects": ["Cube"], "mode": "frame"}, ["only mode aim"]),
                 ({"camera": "Cube", "objects": ["Light"]}, ["give a camera"]),
                 ({"camera": "Light", "objects": ["Cube"], "set_scene_camera": True}, ["only a camera"])]
        results = [self.refused("frame_camera", a, *w) for a, w in cases]
        now = self.state()
        self.check("frame_camera refuses what it cannot do; nothing moves (rules B6 and B10)",
                   all(ok for ok, _ in results) and now == s0, [t for ok, t in results if not ok][:4])

    # ------------------------------------------------------------ B6: failed calls, Object Mode

    def failures(self):
        s_before = self.state()
        self.data("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]})
        s1 = self.state()
        cases = [("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [5, 5, 5]},
                                                 {"path": "render.engine", "value": "NOPE"}]}, ["NOPE"]),
                 ("create_object", {"kind": "cube", "aim_at": "Cube", "location": [0, 5, 0]}, []),
                 ("rename_items", {"renames": [{"from": "Light", "to": "L2"}, {"from": "Cube", "to": "Camera"}]}, []),
                 ("set_material", {"material": "Fresh Mat", "base_color": [1, 0, 0],
                                   "objects": ["Cube", "Multi Slot"]}, ["give slot"]),
                 ("frame_camera", {"camera": "Light", "mode": "frame", "objects": ["Cube"]}, [])]
        results = [self.refused(n, a, *w) for n, a, w in cases]
        s2 = self.state()
        back = self.state(undo=3)
        self.check("a call that fails part-way takes back what it did: nothing changes (rule B6)",
                   all(ok for ok, _ in results) and s2 == s1, [[t for ok, t in results if not ok][:3],
                                                               diff(s1, s2)[:6]])
        self.check("failed calls leave no undo step: three undos reach the state before the last change (rule B6)",
                   back == s_before, diff(s_before, back)[:8])
        mode = self.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode")
        r1 = self.refused("create_object", {"kind": "cube"}, "Object Mode", code="failed")
        r2 = self.refused("set_material", {"material": "X", "objects": ["Cube"]}, "Object Mode", code="failed")
        mode2 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode")
        self.check("in Edit Mode the tools refuse with a clear reason (rule B6)",
                   mode == "EDIT_MESH" and r1[0] and r2[0] and mode2 == "OBJECT", [mode, r1, r2, mode2])

    # ------------------------------------------------------------ B11, B2

    def watch_presence(self, stop, seen):
        last = None
        while not stop.is_set():
            p = self.inst.presence()
            if p and p.get("updated") != last:
                last = p.get("updated")
                seen.append((time.monotonic(), last, p.get("busy")))
            time.sleep(0.1)

    def render(self, truth):
        folder = self.inst.folder
        s0 = self.state()
        eevee = os.path.join(folder, "render-eevee.png")
        r = self.tool("render_image", {"file": eevee, "engine": "eevee", "width": 320, "samples": 4,
                                       "camera": "Camera"})
        images = [b for b in r.get("content", []) if b["type"] == "image"]
        d = data_of(r) if not r.get("isError") else {}
        size = png_size(open(eevee, "rb").read()) if os.path.isfile(eevee) else None
        preview = jpeg_size(base64.b64decode(images[0]["data"])) if images else None
        s1 = self.state()
        self.check("render_image renders EEVEE into a new PNG at the size asked, keeping the aspect ratio, with a "
                   "preview of the same picture (rule B11)",
                   size == (320, 180) and d.get("width") == 320 and d.get("height") == 180
                   and preview is not None and list(preview) == d.get("preview") and d.get("engine") == "BLENDER_EEVEE"
                   and d.get("samples") == 4, [size, preview, d or text_of(r)[:400]])
        compositor = truth.get("file_output")
        written = os.listdir(compositor) if compositor and os.path.isdir(compositor) else []
        self.check("the compositor's File Output node wrote nothing: render_image turned the compositor off and "
                   "said so (rule B11)",
                   compositor is not None and not written and any("compositor" in n for n in d.get("notes", [])),
                   [compositor, written, d.get("notes")])
        self.check("the scene's render settings and camera are as before (rule B11)", s1 == s0, diff(s0, s1)[:8])

        cycles = os.path.join(folder, "render-cycles.jpg")
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        t0 = time.monotonic()
        r = self.tool("render_image", {"file": cycles, "engine": "cycles", "max_seconds": 8})
        t1 = time.monotonic()
        stop.set()
        watcher.join(2)
        d = data_of(r) if not r.get("isError") else {}
        size = jpeg_size(open(cycles, "rb").read()) if os.path.isfile(cycles) else None
        during = [s for s in seen if t0 <= s[0] <= t1]
        gaps = [round(b[0] - a[0], 2) for a, b in zip(seen, seen[1:]) if a[0] >= t0 - 6 and b[0] <= t1 + 1]
        self.check("render_image stops Cycles at max_seconds and writes a JPEG at the scene's size (rule B11)",
                   size == (640, 360) and d.get("max_seconds") == 8 and 6 <= d.get("seconds", 0) <= 30
                   and d.get("samples") == 1000000, [size, d or text_of(r)[:400]])
        self.check("during the render the presence stays fresh and says busy (rule B2)",
                   any(b for _, _, b in during) and gaps and max(gaps) < 7.5,
                   {"seconds": round(t1 - t0, 1), "beats": len(during), "gaps": gaps})
        s2 = self.state()
        self.check("after Cycles the render settings are as before, time limit and samples included (rule B11)",
                   s2 == s0, diff(s0, s2)[:8])

        mtime = os.stat(eevee).st_mtime_ns
        cases = [({"file": eevee}, ["never overwrites"]), ({"file": "render.png"}, ["absolute"]),
                 ({"file": os.path.join(folder, "..", "x.png")}, ["'..'"]),
                 ({"file": os.path.join(folder, "nope", "x.png")}, ["does not exist"]),
                 ({"file": os.path.join(folder, "x.bmp")}, [".png"]),
                 ({"file": os.path.join(folder, "x.png"), "camera": "Cube"}, ["not a camera"])]
        results = [self.refused("render_image", a, *w) for a, w in cases]
        self.check("render_image refuses an existing file, relative paths, '..', missing folders, other formats "
                   "and non-cameras (rule B11)",
                   all(ok for ok, _ in results) and os.stat(eevee).st_mtime_ns == mtime
                   and not os.path.exists(os.path.join(folder, "x.png")), [t for ok, t in results if not ok][:4])
        d = self.data("render_image", {"engine": "workbench", "samples": 8})
        renders = os.path.join(folder, "renders")
        self.check("without file the image goes to renders/ next to the .blend; Workbench ignores samples with a "
                   "note (rule B11)",
                   os.path.normcase(os.path.dirname(d["file"])) == os.path.normcase(renders)
                   and os.path.isfile(d["file"]) and d["samples"] is None and d.get("notes"), d)

    # ------------------------------------------------------------ background mode

    def background(self, truth):
        self.check_scene(truth)
        d = self.data("create_object", {"kind": "camera", "name": "BG Cam", "location": [6, -6, 4]})
        f = self.data("frame_camera", {"camera": "BG Cam", "objects": ["Cube"]})
        state = self.state()
        self.check("without a window create_object and frame_camera work, and no viewport is touched (rules B7 and "
                   "B10)", d["name"] == "BG Cam" and "BG Cam" in state["objects"]
                   and state["scene_camera"] == "BG Cam" and f["viewport_looks_through"] is False, [d, f])
        out = os.path.join(self.inst.folder, "render-background.png")
        r = self.tool("render_image", {"file": out, "engine": "workbench", "width": 200})
        size = png_size(open(out, "rb").read()) if os.path.isfile(out) else None
        self.check("without a window render_image renders (rule B11)",
                   not r.get("isError") and size == (200, round(200 * 360 / 640)), [size, text_of(r)[:300]])


class Run(item3.Run):
    def __init__(self):  # noqa: the parent's would name the folder item3
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item4b-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender ignores a profile folder that does not exist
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

    def window_run(self, version):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item4b")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check(f"{label}: tools/list gives the 14 Blender tools (rule S9)",
                       names == [t["name"] for t in catalog.tools("blender")], names)
            t = Tester(self, client, inst, label)
            t.group("check_scene", lambda: t.check_scene(truth))
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            for name, fn in (("check_scene read-only", t.check_scene_reads_only), ("create_object", t.create),
                             ("set_properties", t.properties), ("rename_items", t.renames),
                             ("set_material", t.materials), ("frame_camera", t.framing),
                             ("failed calls", t.failures), ("render_image", lambda: t.render(truth))):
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
                           extra=["--command", "dbmcp", "--max-seconds", "45", "--allow-python"])
        if not self.ready(inst):
            return
        truth = inst.truth()
        client = Client(root, self.log(os.path.join(self.dir, "server-background.txt")), app="blender",
                        name="accept_item4b")
        try:
            t = Tester(self, client, inst, f"background Blender {truth['version']}")
            t.group("background", lambda: t.background(truth))
        finally:
            client.close()
        try:
            code = inst.proc.wait(90)
        except subprocess.TimeoutExpired:
            code = None
        self.check(f"background Blender {version} stops after --max-seconds and removes its presence (rule B1)",
                   code == 0 and inst.presence() is None, f"exit {code}")


def stat_or_none(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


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
    before_profile, before_quit = profile_snapshot(), stat_or_none(SYSTEM_QUIT)
    others = blender_pids()
    try:
        if "window" in only:
            for v in versions:  # one at a time: each renders
                run.window_run(v)
        if "background" in only:
            run.background_phase(versions[-1])
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  stat_or_none(SYSTEM_QUIT) == before_quit, SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
