# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 9a acceptance (protocol/SPEC.md rules B15 to B18, with S9 and S16).

usage: python -I tests/blender/accept_item9a.py [--versions 5.2,5.3] [--only window,background]

window:     each version in turn, with a window opened behind other windows, running tests/blender/item4b_scene.py
            (its known scene, saved as item4b.blend in the Blender's run folder). set_world, export_file, save_file and
            delete_objects are called through the server; what they did is read back with run_blender_python (switched
            on by the scene script's test timer, as the user would) and from the files on disk, and Blender's own undo
            shows what one undo step takes back. Every guard of the confirmation (S16) has a call that it stops.
background: the newest version in background mode (`--command dbmcp`): the four tools without a window.
Heavy: starts Blender; one run at a time, never in a subagent. Every Blender gets --factory-startup, a temporary
BLENDER_USER_RESOURCES and its own TEMP/TMP inside the run folder, and the run's own mailbox; every file it writes is in
the run folder. The user's Blender profile folder and the system temp folder's quit.blend are compared before and
after; Blender processes this run did not start are listed, never touched. Writes
work/blender-runs/item9a-<time>/check.json. Exit code 0 = every check passed.
"""

import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _p in (os.path.join(ROOT, "tests"), os.path.join(ROOT, "tests", "blender"), os.path.join(ROOT, "src")):
    sys.path.insert(0, _p)
import accept_item3 as item3  # noqa: E402
import accept_item4b as item4b  # noqa: E402
from accept_item3 import blender_exe, blender_pids, profile_snapshot  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

CONFIRMED = ("export_file", "save_file", "delete_objects")
WORLD = r'''
def _world():
    w = C.scene.world
    t = w.node_tree
    bg = next(n for n in t.nodes if n.bl_idname == "ShaderNodeBackground")
    env = next((n for n in t.nodes if n.bl_idname == "ShaderNodeTexEnvironment"), None)
    mp = next((n for n in t.nodes if n.bl_idname == "ShaderNodeMapping"), None)
    return {"name": w.name, "nodes": sorted(n.bl_idname for n in t.nodes),
            "color": [round(x, 4) for x in bg.inputs["Color"].default_value[:3]],
            "strength": round(bg.inputs["Strength"].default_value, 4), "linked": bg.inputs["Color"].is_linked,
            "image": bpy.path.abspath(env.image.filepath) if env is not None and env.image else None,
            "turn": round(mp.inputs["Rotation"].default_value[2], 4) if mp is not None else None,
            "camera": w.cycles_visibility.camera, "fake": w.use_fake_user,
            "worlds": sorted(x.name for x in D.worlds)}
'''
OBJECTS = r'''
def _objects():
    return {o.name: {"parent": o.parent.name if o.parent else None,
                     "world": [round(x, 4) + 0.0 for x in o.matrix_world.translation]} for o in C.scene.objects}
'''


def stat_of(path):
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None


class Tester(item4b.Tester):
    def __init__(self, run, client, inst, label):
        super().__init__(run, client, inst, label)
        self.out = os.path.join(inst.folder, "exports")
        os.makedirs(self.out, exist_ok=True)

    def world(self):
        return self.py(WORLD + "\n_world()")

    def objects(self):
        return self.py(OBJECTS + "\n_objects()")

    def selection(self):
        return self.py("[sorted(o.name for o in C.view_layer.objects if o.select_get()), "
                       "C.view_layer.objects.active.name if C.view_layer.objects.active else None]")

    def preview(self, name, arguments):
        """(result, data) of a call without confirm: data has `confirm` when it is a preview."""
        r = self.tool(name, arguments)
        return r, (data_of(r) if not r.get("isError") else {})

    def confirmed(self, name, arguments, token):
        return self.tool(name, dict(arguments, confirm=token))

    # ------------------------------------------------------------ S9 / S16

    def listing(self):
        tools = {t["name"]: t for t in self.client.call("tools/list")["result"]["tools"]}
        names = list(tools)
        self.check("tools/list gives the 20 Blender tools (rule S9)",
                   names == [t["name"] for t in catalog.tools("blender")], names)
        marked = {n: (t.get("_meta"), t["annotations"]["destructiveHint"], "confirm" in t["inputSchema"]["properties"])
                  for n, t in tools.items() if n in CONFIRMED or "_meta" in t}
        self.check("export_file, save_file and delete_objects are destructive, take confirm and ask Claude Code's "
                   "user each time (rule S16)",
                   marked == {n: ({"anthropic/requiresUserInteraction": True}, True, True) for n in CONFIRMED},
                   marked)

    # ------------------------------------------------------------ B15

    def worlds(self):
        start = self.world()
        r = self.tool("set_world", {"color": "#336699", "strength": 0.5})
        d = data_of(r) if not r.get("isError") else {}
        after, _, undone = self.after_world_undo()
        want = [round(item4b.srgb_to_linear(int(h, 16) / 255), 4) for h in ("33", "66", "99")]
        self.check("set_world changes the plain factory world in place: color (sRGB '#336699' made linear) and "
                   "strength (rule B15)", not r.get("isError") and d.get("new_world") is False
                   and after["name"] == start["name"] and item4b.close(after["color"], want)
                   and after["strength"] == 0.5 and after["worlds"] == start["worlds"], [text_of(r)[:300], after])
        self.check("one undo step takes set_world back (rule B15, with B6)", undone == start, item4b.diff(start, undone))
        r = self.tool("set_world", {"hdri": "forest", "rotation_degrees": 90})
        hdri = self.world()
        self.check("set_world loads Blender's own HDRI 'forest' and turns it 90 degrees through a Mapping node "
                   "(rule B15)", not r.get("isError") and hdri["linked"]
                   and os.path.basename(hdri["image"] or "") == "forest.exr"
                   and "studiolights" in (hdri["image"] or "") and abs(hdri["turn"] - 1.5708) < 1e-3
                   and {"ShaderNodeTexEnvironment", "ShaderNodeMapping", "ShaderNodeTexCoord"} <= set(hdri["nodes"]),
                   [text_of(r)[:300], hdri])
        r = self.tool("set_world", {"rotation_degrees": -45, "visible_to_camera": False, "strength": 2})
        turned = self.world()
        self.check("set_world turns the HDRI it shows and hides it from Cycles' camera (rule B15)",
                   not r.get("isError") and abs(turned["turn"] + 0.7854) < 1e-3 and turned["camera"] is False
                   and turned["strength"] == 2 and turned["image"] == hdri["image"], [text_of(r)[:300], turned])
        r = self.tool("set_world", {"color": [0.2, 0.3, 0.4], "visible_to_camera": True})
        plain = self.world()
        self.check("a color takes the HDRI's nodes out again (rule B15)",
                   not r.get("isError") and not plain["linked"] and plain["nodes"] == start["nodes"]
                   and plain["color"] == [0.2, 0.3, 0.4], plain)
        for args, words, what in (
                ({}, ["nothing to set"], "nothing"),
                ({"color": [0, 0, 0], "hdri": "forest"}, ["not both"], "both color and hdri"),
                ({"hdri": os.path.join(self.out, "no-such.exr")}, ["no file"], "an HDRI file that does not exist"),
                ({"hdri": "forest.exr/../x"}, ["absolute"], "a relative HDRI path"),
                ({"rotation_degrees": 10}, ["rotation_degrees"], "a turn while the world shows a color")):
            ok, t = self.refused("set_world", args, *words)
            self.check(f"set_world refuses {what} and changes nothing (rule B15)", ok and self.world() == plain, t)
        # a world with a node setup of its own, then a world shared with another scene
        self.py("_t = C.scene.world.node_tree\n_t.nodes.new('ShaderNodeMath')\nNone")
        custom = self.world()
        ok, t = self.refused("set_world", {"strength": 3}, "node setup of its own", "give color or hdri")
        self.check("set_world refuses to change a custom world without color or hdri, saying why (rule B15)",
                   ok and self.world() == custom, t)
        r = self.tool("set_world", {"color": "#ff0000"})
        d = data_of(r) if not r.get("isError") else {}
        made = self.world()
        kept = self.py(f"[D.worlds[{custom['name']!r}].use_fake_user, "
                       f"'ShaderNodeMath' in [n.bl_idname for n in D.worlds[{custom['name']!r}].node_tree.nodes]]")
        self.check("a custom world is kept with a fake user and the scene gets a new world (rule B15)",
                   not r.get("isError") and d.get("new_world") is True and made["name"] != custom["name"]
                   and kept == [True, True] and any("kept" in n for n in d.get("notes", [])), [text_of(r)[:400], kept])
        self.py("_s = bpy.data.scenes.new('Other Scene')\n_s.world = C.scene.world\nNone")
        ok, t = self.refused("set_world", {"strength": 3}, "shared with scene", "Other Scene")
        self.check("set_world refuses to change a world shared with another scene without color or hdri (rule B15)",
                   ok, t)
        r = self.tool("set_world", {"hdri": "city"})
        d = data_of(r) if not r.get("isError") else {}
        shared = self.py(f"[D.scenes['Other Scene'].world.name, D.worlds[{made['name']!r}].use_fake_user]")
        self.check("with an HDRI the shared world stays with the other scene, without a fake user (rule B15)",
                   not r.get("isError") and d.get("new_world") is True and shared == [made["name"], False],
                   [text_of(r)[:300], shared])
        self.py("bpy.data.scenes.remove(D.scenes['Other Scene'])\nNone")

    def after_world_undo(self):
        return self.py(WORLD + "\n_a = _world()\nbpy.ops.ed.undo()\n[_a, None, _world()]")

    # ------------------------------------------------------------ B16

    def exports(self):
        sel = self.selection()
        fbx = os.path.join(self.out, "rock.fbx")
        r = self.tool("export_file", {"file": fbx, "objects": ["Rock"]})
        d = data_of(r) if not r.get("isError") else {}
        self.check("export_file writes an FBX of the named object, lists the file and puts the selection back "
                   "(rule B16)", not r.get("isError") and d.get("objects") == ["Rock"]
                   and [w["file"] for w in d.get("written", [])] == ["rock.fbx"] and os.path.isfile(fbx)
                   and self.selection() == sel, [text_of(r)[:400], self.selection()])
        for name, written in (("cube.glb", ["cube.glb"]), ("cube.obj", ["cube.mtl", "cube.obj"]),
                              ("cube.usdz", ["cube.usdz"])):
            r = self.tool("export_file", {"file": os.path.join(self.out, name)})
            d = data_of(r) if not r.get("isError") else {}
            self.check(f"export_file writes {name} of the selected object with the files that go with it (rule B16)",
                       not r.get("isError") and d.get("objects") == sel[0]
                       and sorted(w["file"] for w in d.get("written", [])) == written, text_of(r)[:400])
        usd = os.path.join(self.out, "rock.usdc")
        r = self.tool("export_file", {"file": usd, "objects": ["Rock"], "options": {"export_materials": False}})
        self.check("export_file writes USD with an exporter option (rule B16)",
                   not r.get("isError") and os.path.isfile(usd), text_of(r)[:300])
        # a .gltf writes its textures next to it: a second export over the same textures is refused
        self.py("_m = D.materials['Shared Mat']\n_n = _m.node_tree.nodes.new('ShaderNodeTexImage')\n"
                "_n.image = D.images['Abs Tex']\n_m.node_tree.links.new(_n.outputs['Color'], "
                "_m.node_tree.nodes['Principled BSDF'].inputs['Base Color'])\nNone")
        gltf_dir = os.path.join(self.out, "gltf")
        os.makedirs(gltf_dir, exist_ok=True)
        r = self.tool("export_file", {"file": os.path.join(gltf_dir, "rock.gltf"), "objects": ["Rock"]})
        d = data_of(r) if not r.get("isError") else {}
        images = [w["file"] for w in d.get("written", []) if w["file"].lower().endswith((".png", ".jpg"))]
        self.check("a .gltf export writes its .bin and texture next to it (rule B16)",
                   not r.get("isError") and {"rock.gltf", "rock.bin"} <= {w["file"] for w in d.get("written", [])}
                   and len(images) == 1, text_of(r)[:400])
        before = {n: stat_of(os.path.join(gltf_dir, n)) for n in os.listdir(gltf_dir)}
        ok, t = self.refused("export_file", {"file": os.path.join(gltf_dir, "other.gltf"), "objects": ["Rock"]},
                             "exist", "replace", *images)
        self.check("a new .gltf whose texture would overwrite one in its folder is refused, found by a trial export "
                   "(rule B16)", ok and before == {n: stat_of(os.path.join(gltf_dir, n)) for n in os.listdir(gltf_dir)}
                   and not os.path.exists(os.path.join(gltf_dir, "other.gltf")), t)
        # options are checked against the exporter's own properties
        for options, words, what in (({"no_such_option": 1}, ["not an option", "use_mesh_modifiers"], "an unknown "
                                                                                                         "option"),
                                     ({"use_mesh_modifiers": 1}, ["true or false"], "a wrong type"),
                                     ({"axis_up": "UP"}, ["must be one of"], "an enum value it lacks"),
                                     ({"batch_mode": "SCENE"}, ["not accepted"], "batch mode"),
                                     ({"path_mode": "COPY"}, ["COPY"], "copying textures")):
            ok, t = self.refused("export_file", {"file": os.path.join(self.out, "opt.fbx"), "options": options},
                                 *words)
            self.check(f"export_file refuses {what} and writes nothing (rule B16)",
                       ok and not os.path.exists(os.path.join(self.out, "opt.fbx")), t)
        ok, t = self.refused("export_file", {"file": os.path.join(self.out, "x.stl")}, "must end in")
        self.check("export_file refuses a format it does not write (rule B16)", ok, t)
        self.py("D.objects['Mirror'].hide_set(True)\nNone")
        ok, t = self.refused("export_file", {"file": os.path.join(self.out, "m.fbx"), "objects": ["Mirror"]},
                             "hidden")
        self.check("export_file refuses a hidden object (exporters would leave it out) (rule B16)", ok, t)
        self.py("D.objects['Mirror'].hide_set(False)\nNone")
        self.overwrite_export(fbx)

    def overwrite_export(self, fbx):
        args = {"file": fbx, "objects": ["Rock"]}
        first = stat_of(fbx)
        ok, t = self.refused("export_file", args, "exist", "replace")
        self.check("export_file refuses an existing file without replace (rule B16)", ok and stat_of(fbx) == first, t)
        args["replace"] = True
        r, d = self.preview("export_file", args)
        self.check("with replace, export_file only previews: the file it would overwrite and a token (rules B16 and "
                   "S16)", d.get("executed") is False and d.get("confirm")
                   and [w["file"] for w in d.get("preview", {}).get("will_overwrite", [])] == [fbx]
                   and stat_of(fbx) == first, text_of(r)[:400])
        r = self.confirmed("export_file", dict(args, objects=["Rock", "Cube"]), d.get("confirm"))
        self.check("a token for other arguments is refused and nothing is written (rule S16)",
                   r.get("isError") and "参数和预览时不同" in text_of(r) and stat_of(fbx) == first, text_of(r)[:300])
        r, d = self.preview("export_file", args)
        time.sleep(0.05)
        with open(fbx, "ab") as f:  # the target changes after the preview
            f.write(b"\0")
        changed = stat_of(fbx)
        r = self.confirmed("export_file", args, d.get("confirm"))
        self.check("a file that changed after the preview is not overwritten (rule S16)",
                   r.get("isError") and "changed since the preview" in text_of(r) and stat_of(fbx) == changed,
                   text_of(r)[:300])
        r, d = self.preview("export_file", args)
        r = self.confirmed("export_file", args, d.get("confirm"))
        e = data_of(r) if not r.get("isError") else {}
        self.check("confirmed, export_file overwrites the file and says so (rules B16 and S16)",
                   not r.get("isError") and e.get("overwritten") == ["rock.fbx"] and stat_of(fbx) != changed,
                   text_of(r)[:300])
        r = self.confirmed("export_file", args, d.get("confirm"))
        self.check("a used token is refused (rule S16)", r.get("isError") and "已经用过" in text_of(r), text_of(r)[:200])

    # ------------------------------------------------------------ B18

    def deletes(self):
        self.py("D.objects['Rock.001'].parent = D.objects['Rock']\n"
                "_c = D.objects['Plain Ball'].constraints.new('COPY_LOCATION')\n_c.target = D.objects['Rock']\n"
                "_e = D.objects.new('Boss', None)\nC.scene.collection.objects.link(_e)\n_e.location = (2, 2, 2)\n"
                "D.objects['Child'].parent = _e\nD.objects['Child'].matrix_parent_inverse = _e.matrix_world.inverted()\n"
                "None")
        start = self.objects()
        r, d = self.preview("delete_objects", {"objects": ["Rock"]})
        p = d.get("preview", {})
        self.check("delete_objects first previews: the object and its child, the data they alone use, the "
                   "constraint pointing at it, the undo warning; nothing goes (rules B18 and S16)",
                   d.get("executed") is False and d.get("confirm")
                   and sorted(x["name"] for x in p.get("will_delete", [])) == ["Rock", "Rock.001"]
                   and p.get("data_left_unused") == ["Mesh Rock Mesh", "Mesh Rock Mesh B"]
                   and [a["object"] for a in p.get("affected", [])] == ["Plain Ball"]
                   and "#167406" in p.get("note", "") and self.objects() == start, text_of(r)[:600])
        r = self.confirmed("delete_objects", {"objects": ["Rock"], "include_children": True}, d.get("confirm"))
        self.check("a token for other arguments deletes nothing (rule S16)",
                   r.get("isError") and self.objects() == start, text_of(r)[:200])
        r, d = self.preview("delete_objects", {"objects": ["Rock"]})
        r = self.confirmed("delete_objects", {"objects": ["Rock"]}, d.get("confirm"))
        gone, _, back = self.py(OBJECTS + "\n_a = _objects()\nbpy.ops.ed.undo()\n[_a, None, _objects()]")
        self.check("confirmed, delete_objects deletes the object and its child (rule B18)",
                   not r.get("isError") and "Rock" not in gone and "Rock.001" not in gone
                   and set(start) - set(gone) == {"Rock", "Rock.001"}, text_of(r)[:300])
        self.check("one undo step brings them back (rule B18, with B6)", back == start, item4b.diff(start, back))
        r, d = self.preview("delete_objects", {"objects": ["Boss"], "include_children": False})
        self.check("without include_children the preview names the child that stays (rule B18)",
                   d.get("preview", {}).get("children_kept") == ["Child"], text_of(r)[:300])
        r = self.confirmed("delete_objects", {"objects": ["Boss"], "include_children": False}, d.get("confirm"))
        now = self.objects()
        self.check("the child that stays keeps its place in the world, without a parent (rule B18)",
                   not r.get("isError") and "Boss" not in now and now["Child"]["parent"] is None
                   and now["Child"]["world"] == start["Child"]["world"], [text_of(r)[:300], now.get("Child")])
        r, d = self.preview("delete_objects", {"objects": ["Multi Slot"]})
        self.py("D.objects['Scaled Box'].parent = D.objects['Multi Slot']\nNone")  # the scene changes
        before = self.objects()
        r = self.confirmed("delete_objects", {"objects": ["Multi Slot"]}, d.get("confirm"))
        self.check("after the scene changed (a new child) the confirmed call deletes nothing (rule S16)",
                   r.get("isError") and "changed since the preview" in text_of(r) and self.objects() == before,
                   text_of(r)[:300])
        r = self.tool("delete_objects", {"objects": ["Multi Slot"], "confirm": "0123456789abcdef"})
        self.check("a made-up token deletes nothing (rule S16)",
                   r.get("isError") and "无效" in text_of(r) and self.objects() == before, text_of(r)[:200])

    # ------------------------------------------------------------ B17

    def saves(self, truth):
        first = truth["file"]
        target = os.path.join(self.inst.folder, "saved.blend")
        r = self.tool("save_file", {"file": target})
        d = data_of(r) if not r.get("isError") else {}
        self.check("save_file writes a new file at once (Save As: it becomes the open file) (rule B17)",
                   not r.get("isError") and d.get("overwritten") is False and os.path.isfile(target)
                   and os.path.normcase(d.get("open_file", "")) == os.path.normcase(target), text_of(r)[:300])
        copy = os.path.join(self.inst.folder, "copy.blend")
        r = self.tool("save_file", {"file": copy, "copy": True})
        d = data_of(r) if not r.get("isError") else {}
        self.check("with copy, save_file writes a copy and the open file stays (rule B17)",
                   not r.get("isError") and os.path.isfile(copy)
                   and os.path.normcase(d.get("open_file", "")) == os.path.normcase(target), text_of(r)[:300])
        self.py("bpy.ops.object.empty_add()\nNone")  # an unsaved change
        saved = stat_of(target)
        r, d = self.preview("save_file", {})
        p = d.get("preview", {})
        self.check("saving over the open file only previews: the file, unsaved changes, the backup (rules B17 and "
                   "S16)", d.get("executed") is False and p.get("open_file") is True
                   and p.get("unsaved_changes") is True and p.get("backup") == target + "1"
                   and stat_of(target) == saved, text_of(r)[:400])
        time.sleep(0.05)
        self.py("bpy.ops.wm.save_mainfile()\nNone")  # the file changes after the preview
        saved = stat_of(target)
        r = self.confirmed("save_file", {}, d.get("confirm"))
        self.check("a file that changed after the preview is not overwritten (rule S16)",
                   r.get("isError") and "changed since the preview" in text_of(r) and stat_of(target) == saved,
                   text_of(r)[:300])
        old, backup = stat_of(first), stat_of(first + "1")
        r, d = self.preview("save_file", {"file": first})
        r = self.confirmed("save_file", {"file": first}, d.get("confirm"))
        e = data_of(r) if not r.get("isError") else {}
        self.check("confirmed, save_file overwrites an existing file, Blender keeping the old one as .blend1 "
                   "(rule B17)", not r.get("isError") and e.get("overwritten") is True
                   and e.get("backup") == first + "1" and stat_of(first + "1") not in (None, backup)
                   and stat_of(first + "1")[0] == old[0] and stat_of(first) != old, text_of(r)[:300])
        for args, words, what in (({"file": "relative.blend"}, ["absolute"], "a relative path"),
                                  ({"file": os.path.join(self.inst.folder, "x.txt")}, [".blend"], "another extension"),
                                  ({"file": os.path.join(self.inst.folder, "nope", "x.blend")}, ["does not exist"],
                                   "a missing folder")):
            ok, t = self.refused("save_file", args, *words)
            self.check(f"save_file refuses {what} (rule B17)", ok, t)

    # ------------------------------------------------------------ background

    def background(self, truth):
        r = self.tool("set_world", {"color": [0.5, 0.5, 0.5]})
        self.check("without a window set_world works (rule B15)", not r.get("isError"), text_of(r)[:300])
        obj = os.path.join(self.out, "bg.obj")
        r = self.tool("export_file", {"file": obj, "objects": ["Rock"]})
        self.check("without a window export_file writes OBJ (rule B16)",
                   not r.get("isError") and os.path.isfile(obj), text_of(r)[:300])
        r, d = self.preview("delete_objects", {"objects": ["Rock"]})
        r = self.confirmed("delete_objects", {"objects": ["Rock"]}, d.get("confirm"))
        self.check("without a window delete_objects deletes after the preview (rule B18)",
                   not r.get("isError") and "Rock" not in self.objects(), text_of(r)[:300])
        r, d = self.preview("save_file", {})
        r = self.confirmed("save_file", {}, d.get("confirm"))
        self.check("without a window save_file overwrites the open file after the preview (rule B17)",
                   d.get("executed") is False and not r.get("isError") and data_of(r).get("overwritten") is True,
                   text_of(r)[:300])


class Run(item4b.Run):
    def __init__(self):  # noqa: the parent's would name the folder item4b
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item9a-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []

    def window_run(self, version):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item9a")
        try:
            t = Tester(self, client, inst, label)
            t.group("tools/list", t.listing)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            for name, fn in (("set_world", t.worlds), ("export_file", t.exports), ("delete_objects", t.deletes),
                             ("save_file", lambda: t.saves(truth))):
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
                        name="accept_item9a")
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
    before_profile, before_quit = profile_snapshot(), stat_of(item4b.SYSTEM_QUIT)
    others = blender_pids()
    try:
        if "window" in only:
            for v in versions:
                run.window_run(v)
        if "background" in only:
            run.background_phase(versions[-1])
    finally:
        after_profile = profile_snapshot()
        changed = sorted(k for k in set(before_profile) | set(after_profile)
                         if before_profile.get(k) != after_profile.get(k))
        run.check("the user's Blender profile folder is unchanged", not changed, changed[:10])
        run.check("the system temp folder's quit.blend (the user's Recover Last Session) is untouched",
                  stat_of(item4b.SYSTEM_QUIT) == before_quit, item4b.SYSTEM_QUIT)
        still = blender_pids()
        run.check("Blenders this run did not start are still running, untouched", others <= still,
                  f"before {sorted(others)}, after {sorted(still)}")
        code = run.finish()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
