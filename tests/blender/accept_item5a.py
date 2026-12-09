# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 5a acceptance, Blender side (protocol/SPEC.md rule B13, with S9).

usage: python -I tests/blender/accept_item5a.py [--package <folder>] [--versions 5.2,5.3] [--bridge <repo>]

Each version in turn, never two at once, with a window opened behind other windows, running
tests/blender/item5a_scene.py, which installs this repository's extension and DazBlenderBridge's (assembled from
--bridge, default ..\\DazBlenderBridge) into a throwaway profile. The package is the one export_to_blender wrote in the
newest Daz run of tests/daz/accept_item5a.py (<run>/pkg-mcp), or --package. Through the server: refusals change nothing
and add no undo step; Edit Mode and a disabled DazBlenderBridge are refused; the import makes what the package holds, as
DazBlenderBridge's importer does with its defaults, and one undo takes all of it back; an importer that fails part-way
(a planted failure) leaves nothing behind. Cameras (DazBlenderBridge 0.4.0, its plan item 19.1; skipped with an older
--bridge): a package of two cameras, written with --bridge's own dbb_format, makes camera rows with their package ids,
the active one the scene camera at its render size (set_camera false leaves the scene camera alone), one undo takes it
back, and an importer that fails after setting the scene camera leaves the scene camera, render size and pixel aspect
as they were (negative control: with the scene settings list as it was before, they stay changed). Lights and world
(DazBlenderBridge 0.4.0, its plan item 19.2 and commit dbdaea3; skipped with an older --bridge): its cube figure with
four lights, Iray's environment and tone mapper; light rows with their package ids, set_world (default true) makes a
new world the scene's and sets the exposure, the world it replaced keeping a fake user, set_world false leaves both,
one undo takes it back, and an importer that fails after setting the world leaves the world, its fake user and the
exposure as they were (negative control: with the scene settings list as it was before, the scene loses its world).
What happened is
read back with run_blender_python (switched on by the scene
script's test timer, as the user would). Heavy: one Blender at a time, never in a subagent. Every Blender gets
--factory-startup, a temporary BLENDER_USER_RESOURCES, its own TEMP/TMP and DBB_MAILBOX inside the run folder, and the
run's own mailbox. The user's Blender profile folder and the system temp folder's quit.blend are compared before and
after; Blender processes this run did not start are listed, never touched. Writes
work/blender-runs/item5a-<time>/check.json. Exit code 0 = every check passed.

Undo bookkeeping as in accept_item4b.py: run_blender_python pushes an undo step of its own after its code.
"""

import glob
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
from accept_item4b import diff, stat_or_none  # noqa: E402
from dbmcp import catalog  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

SCENE = os.path.join(ROOT, "tests", "blender", "item5a_scene.py")
SYSTEM_QUIT = os.path.join(os.environ.get("TEMP", ""), "quit.blend")
BRIDGE = "bl_ext.user_default.dbb_bridge"
UNDO_NAME = "DazBlenderMCP import_daz_package"

# The scene as Blender reads it, short enough for one result (shape keys as a count and a digest of their names).
STATE = r'''
import hashlib
def _digest(names):
    return hashlib.sha1("\n".join(names).encode()).hexdigest()[:12]

def _state():
    s, L = C.scene, C.view_layer
    skip = ("window_managers", "screens", "workspaces")
    out = {"mode": C.mode, "active": L.objects.active.name if L.objects.active else None,
           "selected": sorted(o.name for o in L.objects if o.select_get()), "objects": {},
           "collections": sorted(c.name for c in s.collection.children_recursive),
           "settings": [s.cycles.transparent_max_bounces, s.eevee.use_raytracing],
           "world": [s.world.name if s.world else None, round(s.view_settings.exposure, 4)],
           "data": {p.identifier: len(getattr(D, p.identifier)) for p in D.bl_rna.properties
                    if p.type == "COLLECTION" and p.identifier not in skip}}
    for o in s.objects:
        row = {"type": o.type, "parent": o.parent.name if o.parent else None,
               "collections": sorted(c.name for c in o.users_collection), "modifiers": [m.type for m in o.modifiers]}
        if o.type == "MESH":
            keys = [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
            row.update(vertices=len(o.data.vertices), faces=len(o.data.polygons), shape_keys=len(keys),
                       shape_key_names=_digest(keys), materials=len(o.material_slots))
        if o.type == "ARMATURE":
            row["bones"] = len(o.data.bones)
        out["objects"][o.name] = row
    return out
'''

# the scene camera and render size, which set_camera changes (DazBlenderBridge's cameras.set_scene_camera)
CAMERA = ("[C.scene.camera.name if C.scene.camera else None, C.scene.render.resolution_x, C.scene.render.resolution_y, "
          "round(C.scene.render.pixel_aspect_x, 3), round(C.scene.render.pixel_aspect_y, 3)]")
# bridge.py's SCENE_SETTINGS before the cameras: the negative control puts it back for one failed import
OLD_SETTINGS = ('(("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"), '
                '("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"))')
# the scene's world, view exposure and the worlds with a fake user, which set_world changes (DazBlenderBridge's
# lighting.set_world)
WORLD = ("[C.scene.world.name if C.scene.world else None, round(C.scene.view_settings.exposure, 4), "
         "sorted(w.name for w in D.worlds if w.use_fake_user)]")
# bridge.py's SCENE_SETTINGS with the cameras, before the lights: the lights' negative control
CAMERA_SETTINGS = OLD_SETTINGS[:-1] + (', ("", "camera"), ("render", "resolution_x"), ("render", "resolution_y"), '
                                       '("render", "pixel_aspect_x"), ("render", "pixel_aspect_y"))')


def package_objects(folder):
    """The package's objects as its files say: id -> (type, label, vertex count, morph count)."""
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    out = {}
    for entry in manifest["objects"]:
        with open(os.path.join(folder, entry["file"]), encoding="utf-8") as f:
            rec = json.load(f)
        out[entry["id"]] = (rec["type"], rec["label"], rec["mesh"]["vertex_count"], len(rec.get("morphs", [])))
    return manifest, out


def newest_package():
    found = sorted(glob.glob(os.path.join(ROOT, "work", "daz-runs", "*-Item5a", "pkg-mcp", "manifest.json")))
    return os.path.dirname(found[-1]) if found else None


class Problem(Exception):
    pass


class Tester:
    def __init__(self, run, client, inst, label, package):
        self.run, self.client, self.inst, self.label, self.package = run, client, inst, label, package
        self.manifest = os.path.join(package, "manifest.json")

    def check(self, name, ok, detail: object = ""):
        return self.run.check(f"{self.label}: {name}", ok, detail)

    def group(self, name, fn):
        try:
            fn()
        except Exception as e:  # one broken group does not stop the others
            self.check(f"{name} ran to its end", False, f"{type(e).__name__}: {e}"[:1000])

    def tool(self, name, arguments=None, timeout=180):
        return self.client.tool(name, arguments or {}, timeout)[0]

    def py(self, code):
        r = self.tool("run_blender_python", {"code": code})
        if r.get("isError"):
            raise Problem(f"run_blender_python: {text_of(r)[:800]}")
        return data_of(r)["value"]

    def state(self, undo=0):
        return self.py("bpy.ops.ed.undo()\n" * undo + STATE + "\n_state()")

    def after_undo(self, steps):
        """(state, state after `steps` undos), read in one call before its own undo step."""
        return self.py(STATE + "\n_a = _state()\n" + "bpy.ops.ed.undo()\n" * steps + "[_a, _state()]")

    def refused(self, arguments, *words, code="invalid_arguments"):
        r = self.tool("import_daz_package", arguments)
        t = text_of(r)
        return bool(r.get("isError")) and code in t and all(w in t for w in words), t[:400]

    def bad_copies(self):
        """Manifests that must be refused before anything changes, written into this Blender's run folder."""
        with open(self.manifest, encoding="utf-8") as f:
            manifest = json.load(f)
        out = {}
        for name, change in (("other-direction", {"direction": "blender_to_daz"}),
                             ("other-version", {"format_version": "9.9"}), ("other-format", {"format": "something"})):
            folder = os.path.join(self.inst.folder, name)
            os.makedirs(folder)
            with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump(dict(manifest, **change), f)
            out[name] = folder
        folder = os.path.join(self.inst.folder, "broken-json")
        os.makedirs(folder)
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
            f.write("{")
        out["broken-json"] = folder
        return out

    # ------------------------------------------------------------ refusals and failures

    def refusals(self):
        copies = self.bad_copies()
        one_object = os.path.join(self.package, json.load(open(self.manifest, encoding="utf-8"))["objects"][0]["file"])
        # planted: DazBlenderBridge's importer fails after it has made the armature and the first mesh
        planted = self.py(f"import sys\n_imp = sys.modules['{BRIDGE}.importer']\n"
                          "_imp._dbmcp_saved = _imp.add_vertex_groups\n"
                          "def _boom(*a, **k):\n    raise RuntimeError('planted failure')\n"
                          "_imp.add_vertex_groups = _boom\nTrue")
        s_before = self.state()
        self.tool("set_properties", {"changes": [{"object": "Cube", "path": "location", "value": [1, 1, 1]}]})
        s1 = self.state()
        cases = [({"manifest": "pkg/manifest.json"}, ["absolute path"]),
                 ({"manifest": self.package + "/../x/manifest.json"}, ["'..'"]),
                 ({"manifest": os.path.join(self.package, "nope.json")}, ["does not exist"]),
                 ({"manifest": one_object}, ["is not a manifest.json"]),
                 ({"manifest": os.path.join(self.package, "objects")}, ["no manifest.json"]),
                 ({"manifest": copies["other-direction"]}, ["blender_to_daz"]),
                 ({"manifest": copies["other-version"]}, ["format version", "9.9"]),
                 ({"manifest": copies["other-format"]}, ["not a DazBlenderBridge exchange package"]),
                 ({"manifest": copies["broken-json"]}, ["cannot be read"])]
        results = [self.refused(a, *w) for a, w in cases]
        s2 = self.state()
        self.check("bad paths and manifests are refused as invalid_arguments and change nothing (rule B13)",
                   planted is True and all(ok for ok, _ in results) and s2 == s1,
                   [[t for ok, t in results if not ok][:3], diff(s1, s2)[:6]])
        failed = self.refused({"manifest": self.manifest}, "planted failure", "nothing was changed", code="failed")
        s3 = self.state()
        self.check("an importer that fails part-way leaves nothing behind: no new data-blocks, the scene settings, "
                   "selection and active object as they were (rule B13)", failed[0] and s3 == s1,
                   [failed[1], diff(s1, s3)[:8]])
        back = self.state(undo=4)
        self.check("refused and failed imports add no undo step: four undos reach the state before the last change "
                   "(rule B13)", back == s_before, diff(s_before, back)[:8])
        self.py(f"import sys\n_imp = sys.modules['{BRIDGE}.importer']\n_imp.add_vertex_groups = _imp._dbmcp_saved\n"
                "del _imp._dbmcp_saved\nTrue")

        mode = self.py("C.view_layer.objects.active = D.objects['Cube']\nbpy.ops.object.mode_set(mode='EDIT')\nC.mode")
        r = self.refused({"manifest": self.manifest}, "Object Mode", code="failed")
        mode2 = self.py("bpy.ops.object.mode_set(mode='OBJECT')\nC.mode")
        self.check("in Edit Mode the import is refused with a clear reason (rule B13)",
                   mode == "EDIT_MESH" and r[0] and mode2 == "OBJECT", [mode, r, mode2])

    def bridge_off(self):
        """Last: after the Bridge extension was disabled and enabled again, an import through an operator crashed
        Blender 5.3 (measured 2026-12-06, bridge.py's docstring)."""
        off = self.py(f"import addon_utils\naddon_utils.disable('{BRIDGE}', default_set=True)\n"
                      f"'{BRIDGE}' in C.preferences.addons")
        r = self.refused({"manifest": self.manifest}, "DazBlenderBridge is not enabled", code="failed")
        on = self.py(f"import addon_utils\naddon_utils.enable('{BRIDGE}', default_set=True)\n"
                     f"'{BRIDGE}' in C.preferences.addons")
        self.check("without the DazBlenderBridge extension the import says so (rule B13; the import below, with it "
                   "enabled again, is the negative control)", off is False and r[0] and on is True, [off, r, on])

    # ------------------------------------------------------------ the import

    def watch_presence(self, stop, seen):
        last = None
        while not stop.is_set():
            p = self.inst.presence()
            if p and p.get("updated") != last:
                last = p.get("updated")
                seen.append((time.monotonic(), last, p.get("busy")))
            time.sleep(0.05)

    def imports(self):
        manifest, objects = package_objects(self.package)
        s0 = self.state()
        stop, seen = threading.Event(), []
        watcher = threading.Thread(target=self.watch_presence, args=(stop, seen), daemon=True)
        watcher.start()
        t = time.monotonic()
        r = self.tool("import_daz_package", {"manifest": self.package})  # the folder works as well as the file
        seconds = round(time.monotonic() - t, 2)
        stop.set()
        watcher.join()
        if r.get("isError"):
            raise Problem(f"import_daz_package: {text_of(r)[:800]}")
        d = data_of(r)
        after, back = self.after_undo(1)
        self.run.record[self.label] = {"result": d, "seconds": seconds, "presence": seen[:50]}
        rows = {row["package_id"]: row for row in d["objects"] if row["package_id"]}
        made = {pid: (row["type"], row.get("vertices"), row.get("shape_keys")) for pid, row in rows.items()}
        want = {pid: ("MESH", v, m) for pid, (_, _, v, m) in objects.items()}
        self.check("import_daz_package makes one mesh per package object with the package's vertex and morph counts "
                   "(rule B13)", made == want, diff(want, made)[:10])
        armatures = [row for row in d["objects"] if row["type"] == "ARMATURE"]
        figures = [pid for pid, o in objects.items() if o[0] == "figure"]
        new = sorted(set(after["objects"]) - set(s0["objects"]))
        self.check("and an armature for the figure, in one new collection, as its result says (rule B13)",
                   (len(armatures) >= 1 if figures else not armatures) and len(d["collections"]) == 1
                   and d["objects_total"] == len(new) and sorted(r["name"] for r in d["objects"]) == new
                   and after["collections"] == sorted(s0["collections"] + d["collections"]),
                   {"collections": d["collections"], "armatures": [a["name"] for a in armatures], "new": new[:20]})
        # where STATE has them; the world and exposure: set_world (DazBlenderBridge 0.4.0, a package with Iray's
        # environment and tone mapper)
        where = {"cycles_transparent_max_bounces": ("settings", 0), "eevee_use_raytracing": ("settings", 1),
                 "world": ("world", 0), "exposure": ("world", 1)}
        changes = d["scene_changes"]

        def rounded(pair):
            return [round(x, 4) if isinstance(x, float) else x for x in pair]
        settings_ok = set(changes) <= set(where) and all(
            [s0[where[k][0]][where[k][1]], after[where[k][0]][where[k][1]]] == rounded(v) for k, v in changes.items())
        self.check("the result gives the package's format version, its size, the scene settings changed as they were "
                   "before and after, and the undo step's name (rule B13)",
                   d["format_version"] == manifest["format_version"] and d["size_mb"] > 0 and settings_ok
                   and d["undo"] == UNDO_NAME and d["folder"] == os.path.normpath(self.package),
                   {k: d[k] for k in ("format_version", "size_mb", "undo", "scene_changes", "warnings_total")})
        self.check("one undo takes the whole import back, scene settings included (rule B13)", back == s0,
                   diff(s0, back)[:10])
        busy = [b for _, _, b in seen]
        self.check("an import that holds Blender longer than 5 s has the presence rewritten, marked busy (rule B2; not "
                   "due for a shorter one)", True in busy or seconds < 5.5,
                   {"seconds": seconds, "updates": len(seen), "busy_seen": True in busy})

        # DazBlenderBridge's importer called as its File > Import > Daz Exchange Package calls it (its defaults) makes
        # the same objects. Not through that operator: run from a timer it crashed Blender 5.3 in some sessions
        # (measured 2026-12-06, bridge.py's docstring)
        op = self.py(STATE + f"\nimport sys\n_b = _state()\nsys.modules['{BRIDGE}.importer'].import_package("
                     f"{self.package!r}, C)\n_a = _state()\nbpy.ops.ed.undo_push(message='direct')\nbpy.ops.ed.undo()\n"
                     "{k: v for k, v in _a['objects'].items() if k not in _b['objects']}")
        ours = {k: v for k, v in after["objects"].items() if k not in s0["objects"]}
        self.check("the objects are those DazBlenderBridge's importer makes with its own defaults: names, types, "
                   "parents, vertices, shape keys and modifiers (rule B13)", op == ours, diff(ours, op)[:10])

    # ------------------------------------------------------------ cameras (DazBlenderBridge 0.4.0)

    def camera_package(self, folder):
        """Two cameras, the second active, written with --bridge's dbb_format; False when it predates cameras."""
        src = os.path.join(self.run.bridge, "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        from dbb_format import package, synth
        if not hasattr(synth, "camera"):
            return False
        manifest, _ = synth.cube_figure_package()
        manifest["objects"] = []
        manifest["cameras"] = [
            synth.camera("Cam_A", synth.look_at([0.0, 160.0, 400.0], [0.0, 100.0, 0.0]), size=(640, 360)),
            synth.camera("Cam_B", synth.look_at([300.0, 150.0, 300.0], [0.0, 100.0, 0.0]), size=(500, 500),
                         active=True)]
        package.write_package(folder, manifest, {})
        return True

    def camera_import(self, arguments):
        """(result, [state, camera] after the import, the same after one undo), read in one call."""
        r = self.tool("import_daz_package", arguments)
        if r.get("isError"):
            raise Problem(f"import_daz_package: {text_of(r)[:800]}")
        after, back = self.py(STATE + f"\n_a = [_state(), {CAMERA}]\nbpy.ops.ed.undo()\n[_a, [_state(), {CAMERA}]]")
        return data_of(r), after, back

    def cameras(self):
        folder = os.path.join(self.inst.folder, "cameras")
        if not self.camera_package(folder):
            self.run.record[self.label + " cameras"] = f"skipped: {self.run.bridge} predates cameras (its plan item 19.1)"
            print(f"{self.label}: cameras skipped, DazBlenderBridge at {self.run.bridge} has none", flush=True)
            return
        cam0 = self.py(f"C.scene.render.pixel_aspect_x = 2.0\n{CAMERA}")  # so that the importer's 1.0 is a change
        s0 = self.state()
        d, (s1, cam1), (back, cam_back) = self.camera_import({"manifest": folder})
        self.run.record[self.label + " cameras"] = {"result": d, "before": cam0, "after": cam1}
        rows = {row["package_id"]: row["name"] for row in d["objects"] if row["type"] == "CAMERA"}
        self.check("a package of cameras alone makes a camera per record, each row with its package id (rule B13)",
                   rows == {"Cam_A": "Cam A", "Cam_B": "Cam B"} and d["objects_total"] == 2, d["objects"])
        changes = d["scene_changes"]
        self.check("set_camera (default true) makes the active camera the scene camera at its render size, and the "
                   "result gives those scene settings before and after (rule B13)",
                   cam1 == ["Cam B", 500, 500, 1.0, 1.0] and changes.get("camera") == [cam0[0], "Cam B"]
                   and changes.get("resolution_x") == [cam0[1], 500] and changes.get("resolution_y") == [cam0[2], 500]
                   and changes.get("pixel_aspect_x") == [2.0, 1.0], {"camera": cam1, "scene_changes": changes})
        self.check("one undo takes the cameras and the scene camera and render size back (rule B13)",
                   back == s0 and cam_back == cam0, [cam_back, diff(s0, back)[:6]])
        d, (s2, cam2), (back, cam_back) = self.camera_import({"manifest": folder, "set_camera": False})
        self.check("set_camera false makes the cameras and leaves the scene camera and render size alone (rule B13)",
                   cam2 == cam0 and not {"camera", "resolution_x", "resolution_y"} & set(d["scene_changes"])
                   and sorted(r["name"] for r in d["objects"]) == ["Cam A", "Cam B"]
                   and back == s0 and cam_back == cam0, {"camera": cam2, "scene_changes": d["scene_changes"]})

        # planted: the importer fails right after it set the scene camera
        self.py(f"import sys\n_c = sys.modules['{BRIDGE}.cameras']\n_c._dbmcp_saved = _c.set_scene_camera\n"
                f"def _boom(*a, **k):\n    m = sys.modules['{BRIDGE}.cameras']\n    m._dbmcp_saved(*a, **k)\n"
                "    raise RuntimeError('planted after the scene camera')\n_c.set_scene_camera = _boom\nTrue")
        try:
            s3 = self.state()
            failed = self.refused({"manifest": folder}, "planted after the scene camera", "nothing was changed",
                                  code="failed")
            s4, cam4 = self.py(STATE + f"\n[_state(), {CAMERA}]")
            self.check("an importer that fails after setting the scene camera leaves the scene camera, render size "
                       "and pixel aspect as they were, and no camera (rule B13)",
                       failed[0] and s4 == s3 and cam4 == cam0, [failed[1], cam4, diff(s3, s4)[:6]])
            # negative control: with bridge.py's scene settings as they were before the cameras, they stay changed
            ours = "next(m for n, m in sys.modules.items() if n.endswith('.dazblender_mcp.bridge'))"
            self.py(f"import sys\n_m = {ours}\n_m._dbmcp_saved = _m.SCENE_SETTINGS\n"
                    f"_m.SCENE_SETTINGS = {OLD_SETTINGS}\nTrue")
            try:
                failed = self.refused({"manifest": folder}, "planted after the scene camera", code="failed")
                cam5 = self.py(CAMERA)
            finally:
                self.py(f"import sys\n_m = {ours}\n_m.SCENE_SETTINGS = _m._dbmcp_saved\ndel _m._dbmcp_saved\nTrue")
            self.check("negative control: with the scene settings list as it was before, that failure leaves the "
                       "render size changed", failed[0] and cam5 != cam0, [failed[1], cam5])
        finally:
            self.py(f"import sys\n_c = sys.modules['{BRIDGE}.cameras']\n_c.set_scene_camera = _c._dbmcp_saved\n"
                    f"del _c._dbmcp_saved\n_r = C.scene.render\nC.scene.camera = D.objects.get({cam0[0]!r})\n"
                    f"_r.resolution_x, _r.resolution_y = {cam0[1]}, {cam0[2]}\n"
                    f"_r.pixel_aspect_x, _r.pixel_aspect_y = 1.0, 1.0\n{CAMERA}")

    # ------------------------------------------------------------ lights and world (DazBlenderBridge 0.4.0)

    def light_package(self, folder):
        """The cube figure with DazBlenderBridge's four test lights, Iray's environment and tone mapper, written with
        --bridge's dbb_format; False when it predates lights."""
        src = os.path.join(self.run.bridge, "src")
        if src not in sys.path:
            sys.path.insert(0, src)
        from dbb_format import package, synth
        if not hasattr(synth, "add_cube_lights"):
            return False
        manifest, objects = synth.add_cube_lights(*synth.cube_figure_package())
        package.write_package(folder, manifest, objects)
        return True

    def light_import(self, arguments):
        """(result, [state, world] after the import, the same after one undo), read in one call."""
        r = self.tool("import_daz_package", arguments)
        if r.get("isError"):
            raise Problem(f"import_daz_package: {text_of(r)[:800]}")
        after, back = self.py(STATE + f"\n_a = [_state(), {WORLD}]\nbpy.ops.ed.undo()\n[_a, [_state(), {WORLD}]]")
        return data_of(r), after, back

    def lights(self):
        folder = os.path.join(self.inst.folder, "lights")
        if not self.light_package(folder):
            self.run.record[self.label + " lights"] = f"skipped: {self.run.bridge} predates lights (its plan item 19.2)"
            print(f"{self.label}: lights skipped, DazBlenderBridge at {self.run.bridge} has none", flush=True)
            return
        w0, s0 = self.py(WORLD), self.state()
        d, (s1, w1), (back, w_back) = self.light_import({"manifest": folder})
        self.run.record[self.label + " lights"] = {"result": d, "before": w0, "after": w1}
        ids = {row["name"]: row["package_id"] for row in d["objects"] if row["type"] == "LIGHT"}
        self.check("the package's lights come in, each row with its light record's package id, both lights of a "
                   "two-sided one (rule B13)",
                   ids == {"Key": "Key", "Panel": "Panel", "Panel (back)": "Panel", "Bulb": "Bulb", "Sun": "Sun"}, ids)
        changes = d["scene_changes"]
        self.check("set_world (default true) makes a new Daz Environment world the scene's and sets the exposure, the "
                   "result giving both before and after; the world it replaced keeps a fake user (rule B13)",
                   w1[0] == "Daz Environment" and changes.get("world") == [w0[0], "Daz Environment"]
                   and bool(changes.get("exposure")) and round(changes["exposure"][1], 4) == w1[1]
                   and w1[2] == sorted(set(w0[2]) | {w0[0]}), {"world": w1, "scene_changes": changes})
        self.check("one undo takes the lights, the world and the exposure back (rule B13)",
                   back == s0 and w_back == w0, [w_back, diff(s0, back)[:6]])
        d, (s2, w2), (back, w_back) = self.light_import({"manifest": folder, "set_world": False})
        self.check("set_world false brings the lights and leaves the world and exposure alone (rule B13)",
                   w2 == w0 and not {"world", "exposure"} & set(d["scene_changes"])
                   and sum(r["type"] == "LIGHT" for r in d["objects"]) == 5 and back == s0 and w_back == w0,
                   {"world": w2, "scene_changes": d["scene_changes"]})

        # planted: the importer fails right after it set the world
        self.py(f"import sys\n_l = sys.modules['{BRIDGE}.lighting']\n_l._dbmcp_saved = _l.set_world\n"
                f"def _boom(*a, **k):\n    m = sys.modules['{BRIDGE}.lighting']\n    m._dbmcp_saved(*a, **k)\n"
                "    raise RuntimeError('planted after the world')\n_l.set_world = _boom\nTrue")
        try:
            s3 = self.state()
            failed = self.refused({"manifest": folder}, "planted after the world", "nothing was changed",
                                  code="failed")
            s4, w4 = self.py(STATE + f"\n[_state(), {WORLD}]")
            self.check("an importer that fails after setting the world leaves the world, its fake user and the "
                       "exposure as they were, and no light (rule B13)",
                       failed[0] and s4 == s3 and w4 == w0, [failed[1], w4, diff(s3, s4)[:6]])
            # negative control: with bridge.py's scene settings as they were before the lights, the world is lost
            ours = "next(m for n, m in sys.modules.items() if n.endswith('.dazblender_mcp.bridge'))"
            self.py(f"import sys\n_m = {ours}\n_m._dbmcp_saved = _m.SCENE_SETTINGS\n"
                    f"_m.SCENE_SETTINGS = {CAMERA_SETTINGS}\nTrue")
            try:
                failed = self.refused({"manifest": folder}, "planted after the world", code="failed")
                w5 = self.py(WORLD)
            finally:
                self.py(f"import sys\n_m = {ours}\n_m.SCENE_SETTINGS = _m._dbmcp_saved\ndel _m._dbmcp_saved\nTrue")
            self.check("negative control: with the scene settings list as it was before, that failure leaves the "
                       "scene without its world", failed[0] and w5[0] != w0[0], [failed[1], w5])
        finally:
            self.py(f"import sys\n_l = sys.modules['{BRIDGE}.lighting']\n_l.set_world = _l._dbmcp_saved\n"
                    f"del _l._dbmcp_saved\nC.scene.world = D.worlds.get({w0[0]!r})\n"
                    f"C.scene.view_settings.exposure = {w0[1]!r}\n"
                    f"for _w in D.worlds:\n    _w.use_fake_user = _w.name in {w0[2]!r}\n{WORLD}")


class Run(item3.Run):
    def __init__(self, bridge):  # noqa: the parent's would name the folder item3
        self.dir = os.path.join(ROOT, "work", "blender-runs", "item5a-" + time.strftime("%Y%m%d-%H%M%S"))
        os.makedirs(self.dir)
        self.results, self.procs, self.logs = [], [], []
        self.record = {}
        self.bridge = bridge

    def launch(self, version, tag, root, background=False, extra=(), place=0):
        folder = os.path.join(self.dir, tag)
        temp = os.path.join(folder, "temp")
        os.makedirs(temp)
        os.makedirs(os.path.join(folder, "user"))  # Blender ignores a profile folder that does not exist
        env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(folder, "user"), DBMCP_MAILBOX=root,
                   DBMCP_TEST_DIR=folder, TEMP=temp, TMP=temp, DBB_MAILBOX=os.path.join(folder, "dbb-mailbox"),
                   DBMCP_BRIDGE_REPO=self.bridge)
        cmd = [blender_exe(version), "--factory-startup", "--no-window-focus", "-p", "60", "60", "1100", "700",
               "--python", SCENE, *extra]
        proc = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                                stdout=self.log(os.path.join(folder, "log.txt")), stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return Instance(version, folder, root, proc)

    def window_run(self, version, package):
        root = os.path.join(self.dir, f"mailbox-{version}")
        inst = self.launch(version, f"window-{version}", root)
        if not self.ready(inst):
            return
        truth = inst.truth()
        label = f"Blender {truth['version']}"
        self.record[label + " truth"] = truth
        client = Client(root, self.log(os.path.join(self.dir, f"server-{version}.txt")), app="blender",
                        name="accept_item5a")
        try:
            names = [t["name"] for t in client.call("tools/list")["result"]["tools"]]
            self.check(f"{label}: tools/list gives the catalog's Blender tools, import_daz_package among them (rule S9)",
                       names == [t["name"] for t in catalog.tools("blender")] and "import_daz_package" in names, names)
            inst.trigger("allow-python")
            if not self.wait_until(lambda: os.path.exists(inst.file("allow-python.done")), 10):
                self.check(f"{label}: the sidebar switch turns Python on for the checks", False)
                return
            t = Tester(self, client, inst, label, package)
            t.group("refusals and failures", t.refusals)
            t.group("import", t.imports)
            t.group("cameras", t.cameras)
            t.group("lights", t.lights)
            t.group("DazBlenderBridge disabled", t.bridge_off)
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

    def finish(self):
        with open(os.path.join(self.dir, "record.json"), "w", encoding="utf-8") as f:
            json.dump(self.record, f, ensure_ascii=False, indent=1, default=str)
        return super().finish()


def main(argv):
    versions = ["5.2", "5.3"]
    if "--versions" in argv:
        versions = argv[argv.index("--versions") + 1].split(",")
    package = argv[argv.index("--package") + 1] if "--package" in argv else newest_package()
    bridge = argv[argv.index("--bridge") + 1] if "--bridge" in argv else os.path.join(os.path.dirname(ROOT),
                                                                                      "DazBlenderBridge")
    if not package or not os.path.isfile(os.path.join(package, "manifest.json")):
        print("no package: run tests/daz/accept_item5a.py first, or give --package <folder>")
        return 2
    if not os.path.isfile(os.path.join(bridge, "tools", "build_blender_ext.py")):
        print(f"DazBlenderBridge not found at {bridge}: give --bridge <repository>")
        return 2
    missing = [v for v in versions if not os.path.isfile(blender_exe(v))]
    if missing:
        print(f"Blender {', '.join(missing)} not found under {item3.BLENDER_ROOT}")
        return 2
    package = os.path.abspath(package)
    run = Run(os.path.abspath(bridge))
    run.record["package"] = package
    print("package:", package, flush=True)
    before_profile, before_quit = profile_snapshot(), stat_or_none(SYSTEM_QUIT)
    others = blender_pids()
    try:
        for v in versions:  # one at a time
            run.window_run(v, package)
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
