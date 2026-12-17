# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 34 acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item34.py <run folder>

As tests/daz/check_item25.py: Daz Studio runs tests/daz/item5a_scene.dsa with DBB_SCRIPTS = DazBlenderBridge's Daz
scripts (0.4.0 or later), and this check starts Blender (5.3, or 5.2 with accept_item34.py --blender 5.2) in a throwaway
profile on the same mailbox. Then (rules B14, D12, S18; DazBlenderBridge's plan item 19.3):
  Genesis 9 with a shirt goes to Blender (send_to_blender); Blender gets two cameras of its own;
  the figure and one camera, the scene camera at a landscape render size, go back in one send_to_daz: the export lists
      the camera, Daz Studio loads it with the pose, makes it the viewport's camera and takes its render size, the
      result gives the viewport camera and render settings Daz Studio had before (as read in Daz Studio), and the
      camera's focal length, frame width and place are the package's within DazBlenderBridge's read-back tolerances;
  the other camera alone, at a portrait render size (a package of cameras only, no content directory): the same, and
      `before` is what the first send left;
  a copy of the first package whose pose cannot find its figure fails after the camera was shown: the call is failed,
      the scene is put back, and the viewport camera and every render setting are what they were before it;
  one undo in Daz Studio takes back the camera-only load: the camera it made is gone, the render size stays (rule D12:
      not in the undo history).
Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders). Writes check.json
into the run folder. Exit code 0 = every check passed.
"""

import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item25 as item25  # noqa: E402  (puts src/ and tests/ on the path)
from check_item12 import FIGURE_NODE, diff  # noqa: E402
from check_item5b import UNDO as DAZ_UNDO  # noqa: E402

CM, VALUE = 0.01, 1e-3  # DazBlenderBridge's CAMERA_TOLERANCE (dbb_import.js): place in cm, values relative
WIDE = {"name": "MCP Wide", "lens": 35.0, "loc": (0.6, -3.2, 1.45), "target": (0.0, 0.0, 1.1), "res": (1920, 1080)}
TALL = {"name": "MCP Tall", "lens": 85.0, "loc": (-0.4, -4.5, 1.6), "target": (0.0, 0.0, 1.4), "res": (1080, 1920)}
# Blender code: a camera aimed at a point, made the scene camera, and the scene's render size
CAMERA = r'''
from mathutils import Vector as _V
def _camera(name, lens, loc, target, res):
    S = C.scene
    obj = D.objects.get(name)
    if obj is None:
        data = D.cameras.new(name)
        obj = D.objects.new(name, data)
        S.collection.objects.link(obj)
    obj.data.lens = lens
    obj.location = loc
    obj.rotation_mode = "XYZ"
    obj.rotation_euler = (_V(target) - _V(loc)).to_track_quat("-Z", "Y").to_euler()
    S.camera = obj
    S.render.resolution_x, S.render.resolution_y = res
    S.render.resolution_percentage = 100
    C.view_layer.update()
    return {"name": obj.name, "lens": obj.data.lens, "res": [S.render.resolution_x, S.render.resolution_y]}
'''
STATE_KEYS = ("render_size", "aspect", "aspect_constrained", "constrain_proportions", "render_type", "renderer")


def records(manifest):
    with open(manifest, encoding="utf-8") as f:
        return json.load(f).get("cameras") or []


def before_of(state):
    """Daz Studio's state (item5a_scene.dsa `cameras`) in the form of load_from_blender's scene.before."""
    view = state["viewport"] or {}
    return {"camera": view.get("label"), "camera_name": view.get("name"), "render_size": state["image_size"],
            "aspect": state["aspect"], "aspect_constrained": state["aspect_constrained"],
            "constrain_proportions": state["constrain_proportions"], "render_type": state["render_type"],
            "renderer": state["renderer"]}


def close(a, b):
    """Two numbers (or lists of them) equal within 1e-6: Daz Studio's aspect ratio is a double."""
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        return abs(a - b) < 1e-6
    return a == b


def same_state(a, b):
    return set(a) == set(b) and all(close(a[k], b[k]) for k in a)


def camera_off(rec, cam):
    """How far Daz Studio's camera is from the package's record: (cm, focal length, frame width) differences."""
    if cam is None:
        return None
    cm = max(abs(cam["ws_pos"][i] - rec["world_matrix"][i][3]) for i in range(3))

    def rel(got, want):
        return None if got is None or want is None else abs(got - want) / max(1.0, abs(want))
    return {"cm": round(cm, 5), "focal_length": rel(cam["focal_length"], rec.get("focal_length")),
            "frame_width": rel(cam["frame_width"], rec.get("frame_width"))}


class Check(item25.Check):
    def whole(self):
        self.daz("select", ids=[self.g9])
        folder = os.path.join(self.run, "pkg-whole").replace("\\", "/")
        _, d, text, _ = self.long(self.client, "send_to_blender", {"export": {"nodes": [FIGURE_NODE], "folder": folder}})
        self.must("Genesis 9 with its shirt goes to Blender (rule S18)", d and d.get("import"), d or text[:800])
        self.whole_export = d["export"]
        self.mesh, self.rig = self.figure(d["import"])
        self.must("Blender has its mesh and armature", self.mesh and self.rig, [self.mesh, self.rig])

    def camera(self, spec):
        made = self.b.py(CAMERA + f"_camera({spec['name']!r}, {spec['lens']!r}, {spec['loc']!r}, {spec['target']!r}, "
                                  f"{spec['res']!r})")
        self.must(f"Blender: camera {spec['name']} ({spec['lens']:g} mm) is the scene camera at "
                  f"{spec['res'][0]} x {spec['res'][1]}",
                  made and made["name"] == spec["name"] and made["res"] == list(spec["res"]), made)

    def judge(self, n, d, spec, st0, st1):
        """The checks of one send that went through: the export's and the load's camera rows, scene.before against
        what Daz Studio had, and the camera, viewport and render size Daz Studio has now."""
        e, i = d["export"], d["import"]
        rows, loaded = e.get("cameras") or [], i.get("cameras") or []
        self.check(f"send {n}: the export lists the camera it sent (rule B14)",
                   len(rows) == 1 and rows[0].get("label") == spec["name"] and e.get("cameras_total") == 1, rows)
        self.check(f"send {n}: Daz Studio loaded it and DazBlenderBridge's read-back found nothing off (rule D12)",
                   len(loaded) == 1 and loaded[0].get("id") == rows[0].get("id") and not loaded[0].get("problems")
                   and not loaded[0].get("local_dimensions") and not loaded[0].get("point_at"), loaded)
        scene = i.get("scene") or {}
        name = loaded[0].get("name") if loaded else None
        self.check(f"send {n}: the result names the camera put into the viewport and the render size set "
                   f"({spec['res'][0]} x {spec['res'][1]}) (rule D12)",
                   scene.get("camera") == name and scene.get("render_size") == list(spec["res"]), scene)
        before = scene.get("before") or {}
        want = before_of(st0)
        self.check(f"send {n}: scene.before is the viewport camera and the render settings Daz Studio had before the "
                   "call (rule D12)", same_state(before, want), {"before": before, "read": want})
        self.check(f"send {n}: Daz Studio's viewport shows the camera and its render size is Blender's (rule D12)",
                   st1["viewport"] and st1["viewport"]["name"] == name and st1["image_size"] == list(spec["res"]),
                   {"viewport": st1["viewport"], "image_size": st1["image_size"]})
        rec = next((r for r in records(e["manifest"]) if r.get("id") == (rows[0].get("id") if rows else None)), None)
        cam = next((c for c in st1["cameras"] if c["name"] == name), None)
        off = camera_off(rec, cam) if rec else None
        self.record[f"send_{n}"]["camera_off"] = off
        self.check(f"send {n}: the camera's place, focal length and frame width in Daz Studio are the package's, "
                   f"within {CM} cm and {VALUE:g} (DazBlenderBridge's read-back tolerances)",
                   off and off["cm"] <= CM and off["focal_length"] is not None and off["focal_length"] <= VALUE
                   and off["frame_width"] is not None and off["frame_width"] <= VALUE,
                   {"off": off, "record": rec and {k: rec.get(k) for k in ("focal_length", "frame_width",
                                                                            "render_size")}, "daz": cam})
        self.check(f"send {n}: the load is one undo step in Daz Studio (rule D12)", self.daz("state")["undo_caption"]
                   == DAZ_UNDO, self.daz("state")["undo_caption"])

    def with_figure(self):
        self.camera(WIDE)
        content = os.path.join(self.run, "content-1")
        os.makedirs(content)
        folder = os.path.join(self.run, "pkg-figure-camera").replace("\\", "/")
        st0 = self.daz("cameras")
        _, d, text, seconds = self.long(self.bclient, "send_to_daz", {
            "export": {"object": self.mesh, "pose": True, "cameras": [WIDE["name"]],
                       "content_dir": content.replace("\\", "/"), "folder": folder},
            "import": {"figure": FIGURE_NODE}})
        st1 = self.daz("cameras")
        self.record["send_1"] = {"seconds": round(seconds, 1), "result": d or text[:1200], "daz_before": st0,
                                 "daz_after": st1}
        self.must("send 1: send_to_daz sends Genesis 9's pose and a camera back in one call, landscape "
                  "(rules B14, D12, S18)", d and sorted(d) == ["daz_pid", "export", "import"], d or text[:1200])
        self.check("send 1: the pose went with the camera (rule D12)", len(d["import"].get("poses") or []) == 1,
                   d["import"].get("poses"))
        self.judge(1, d, WIDE, st0, st1)
        self.first = d

    def alone(self):
        self.camera(TALL)
        folder = os.path.join(self.run, "pkg-camera-alone").replace("\\", "/")
        st0 = self.daz("cameras")
        _, d, text, seconds = self.long(self.bclient, "send_to_daz", {
            "export": {"cameras": [TALL["name"]], "folder": folder}, "import": {}})
        st1 = self.daz("cameras")
        self.record["send_2"] = {"seconds": round(seconds, 1), "result": d or text[:1200], "daz_before": st0,
                                 "daz_after": st1}
        self.must("send 2: send_to_daz sends a camera alone, portrait: a package of cameras only, no content "
                  "directory (rules B14, D12, S18)", d and sorted(d) == ["daz_pid", "export", "import"],
                  d or text[:1200])
        e, i = d["export"], d["import"]
        self.check("send 2: the export is of kind cameras, with no assets and no files in a content directory "
                   "(rule B14)", e.get("kind") == "cameras" and not e.get("assets") and not e.get("files_written")
                   and not e.get("content_dir"), {k: e.get(k) for k in ("kind", "assets", "files_written",
                                                                       "content_dir")})
        self.check("send 2: the load has nothing but the camera (rule D12)",
                   not any(i.get(k) for k in ("morphs", "poses", "maps", "clothing", "shapes")), i)
        self.judge(2, d, TALL, st0, st1)
        self.check("send 2: scene.before is what send 1 left: the first camera at the landscape size (rule D12)",
                   ((i.get("scene") or {}).get("before") or {}).get("render_size") == list(WIDE["res"]),
                   (i.get("scene") or {}).get("before"))
        self.second = d

    def failed(self):
        """A copy of send 1's package whose pose finds no figure: DazBlenderBridge's loader still loads and shows the
        camera, then reports the failure; the call puts everything back."""
        folder = os.path.join(self.run, "pkg-broken")
        os.makedirs(folder)
        with open(self.first["export"]["manifest"], encoding="utf-8") as f:
            m = json.load(f)
        for a in m.get("assets") or []:
            if a.get("type") == "pose":
                a["target_geometry_url"] = "/data/DazBlenderMCP/none/none.dsf"
                a["target_label"] = "No Such Figure"
        with open(os.path.join(folder, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(m, f, indent=1)
        for sub in ("objects", "loaders"):  # what the package's own files may be (none needed for a pose)
            src = os.path.join(os.path.dirname(self.first["export"]["manifest"]), sub)
            if os.path.isdir(src):
                shutil.copytree(src, os.path.join(folder, sub))
        st0, s0 = self.daz("cameras"), self.daz("state")
        r, _, text, _ = self.long(self.client, "load_from_blender", {"manifest": folder.replace("\\", "/")})
        st1, s1 = self.daz("cameras"), self.daz("state")
        self.record["failed"] = {"text": text[:1500], "daz_before": st0, "daz_after": st1}
        self.check("a load whose pose finds no figure is failed, the scene put back with the viewport camera and the "
                   "render settings, nothing left out (rule D12)",
                   r.get("isError") and "no figure in the scene matches" in text
                   and "The scene was put back, with the viewport camera and the render settings" in text
                   and " except " not in text, text[:1200])
        self.check("after it the viewport camera and every render setting are what they were (rule D12)",
                   same_state(before_of(st1), before_of(st0)), {"before": before_of(st0), "after": before_of(st1)})
        self.check("after it Daz Studio's cameras and undo step are as they were",
                   [c["name"] for c in st1["cameras"]] == [c["name"] for c in st0["cameras"]]
                   and s1["undo_caption"] == s0["undo_caption"],
                   {"cameras": diff(st0["cameras"], st1["cameras"])[:5], "undo": [s0["undo_caption"],
                                                                                  s1["undo_caption"]]})

    def undo(self):
        st0 = self.daz("cameras")
        undone = self.daz("undo")
        st1 = self.daz("cameras")
        name = (self.second["import"].get("cameras") or [{}])[0].get("name")
        self.record["undo"] = {"undone": undone, "daz_before": st0, "daz_after": st1}
        self.check("one undo in Daz Studio takes back the camera-only load: the camera it made is gone (rule D12)",
                   undone.get("undone") == DAZ_UNDO and name in [c["name"] for c in st0["cameras"]]
                   and name not in [c["name"] for c in st1["cameras"]],
                   {"undone": undone, "before": [c["name"] for c in st0["cameras"]],
                    "after": [c["name"] for c in st1["cameras"]]})
        self.check("the render size stays after the undo: it is not in Daz Studio's undo history (rule D12)",
                   st1["image_size"] == st0["image_size"] == list(TALL["res"]),
                   {"before": st0["image_size"], "after": st1["image_size"], "viewport": st1["viewport"]})

    def steps(self):
        self.whole_export = None
        return (self.load, self.whole, self.with_figure, self.alone, self.failed, self.undo, self.quit_blender)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
