# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 25 acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item25.py <run folder>

As tests/daz/check_item12.py: Daz Studio runs tests/daz/item5a_scene.dsa with DBB_SCRIPTS = DazBlenderBridge's Daz
scripts (0.3.0 or later), and this check starts Blender (5.3, or 5.2 with accept_item25.py --blender 5.2) in a throwaway
profile on the same mailbox. Then (rules D11, B13, S18; DazBlenderBridge's "Pose updates" and "Slider updates"):
  Genesis 9 with a shirt goes to Blender whole (send_to_blender);
  in Daz Studio set_properties poses it (forearm, head, the figure moved), and send_to_blender with update "pose"
      poses the same figure in Blender: no new object, mesh or shape key, the bones and the armature moved, the
      results say what was updated; one undo in Blender puts the pose back; import_daz_package of the same package
      poses it again; the bones then match those of the posed figure sent whole (imported next to it, then undone);
  send_to_blender with update "sliders" adds the expression sliders to it: more sliders and shape keys on the same
      objects; one undo takes them back.
Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders). Writes check.json
into the run folder. Exit code 0 = every check passed.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item12 as item12  # noqa: E402  (puts src/ and tests/ on the path)
from check_item12 import FIGURE_NODE, diff  # noqa: E402

# what a pose update moves in Daz Studio (set_properties): two bones and the figure itself
POSE = [{"node": "Genesis9/l_forearm", "property": "YRotate", "value": 20},
        {"node": "Genesis9/head", "property": "YRotate", "value": 25},
        {"node": FIGURE_NODE, "property": "XTranslate", "value": 30}]
MOVED = ("l_forearm", "head")
ROT, MOVE = 1e-3, 1e-3  # matrix entries: the rotation part, the translation part (metres)
# a Blender armature's world matrix, its bones' pose matrices (armature space) and its sliders, written into a file:
# Genesis 9's bones are more than run_blender_python's value may hold (20,000 characters, rule B5)
READ = r'''
import json as _json
def _pose(name, out):
    r = D.objects[name]
    flat = lambda m: [round(x, 6) for row in m for x in row]
    with open(out, "w", encoding="utf-8") as f:
        _json.dump({"world": flat(r.matrix_world), "bones": {b.name: flat(b.matrix) for b in r.pose.bones},
                    "sliders": len(r.get("dbb_sliders", []))}, f)
    return out
'''


def rig_of(mesh):
    """Blender code giving the armature a mesh of the import is deformed by."""
    return (f"_m = D.objects[{mesh!r}]\n"
            "_r = _m.parent if _m.parent and _m.parent.type == 'ARMATURE' else next("
            "(x.object for x in _m.modifiers if x.type == 'ARMATURE' and x.object), None)\n"
            "_r.name if _r else None\n")


def largest(a, b):
    """The largest difference between two flattened 4x4 matrices' rotation and translation entries."""
    rot = max(abs(a[i] - b[i]) for i in (0, 1, 2, 4, 5, 6, 8, 9, 10))
    move = max(abs(a[i] - b[i]) for i in (3, 7, 11))
    return rot, move


def compare(p, q):
    """(largest rotation difference, largest translation difference, bones only one has) between two poses."""
    rot = move = 0.0
    for name in set(p["bones"]) & set(q["bones"]):
        r, m = largest(p["bones"][name], q["bones"][name])
        rot, move = max(rot, r), max(move, m)
    r, m = largest(p["world"], q["world"])
    return max(rot, r), max(move, m), sorted(set(p["bones"]) ^ set(q["bones"]))


class Check(item12.Check):
    def figure(self, data):
        """The import's Genesis 9 mesh (the package object that is a figure without a target) and its armature."""
        rows = data.get("objects") or []
        ids = [o["id"] for o in (self.whole_export or {}).get("objects", []) if o.get("label") == "Genesis 9"]
        mesh = next((r["name"] for r in rows if r.get("type") == "MESH" and r.get("package_id") in ids), None)
        return mesh, (self.b.py(rig_of(mesh)) if mesh else None)

    def undo_send(self, reads):
        """(state, state after undoing the last send): each run_blender_python call since the send (
eads) is an
        undo step of its own (rule B5) and is undone first."""
        return self.b.after_undo(reads + 1)

    def pose(self, rig):
        self.poses = getattr(self, "poses", 0) + 1
        out = os.path.join(self.run, f"pose-{self.poses}.json").replace("\\", "/")
        with open(self.b.py(READ + f"_pose({rig!r}, {out!r})"), encoding="utf-8") as f:
            return json.load(f)

    def whole(self):
        self.daz("select", ids=[self.g9])
        folder = os.path.join(self.run, "pkg-whole").replace("\\", "/")
        _, d, text, _ = self.long(self.client, "send_to_blender", {"export": {"nodes": [FIGURE_NODE], "folder": folder}})
        self.must("Genesis 9 with its shirt goes to Blender whole (rule S18)", d and d.get("import"), d or text[:800])
        self.whole_export = d["export"]
        self.mesh, self.rig = self.figure(d["import"])
        self.must("Blender has its mesh and armature", self.mesh and self.rig, [self.mesh, self.rig])
        self.state0, self.pose0 = self.b.state(), self.pose(self.rig)
        self.record["whole"] = {"mesh": self.mesh, "rig": self.rig, "export": item12.pick(d["export"], item12.EXPORT_SAME)}

    def pose_update(self):
        _, d, text, _ = self.long(self.client, "set_properties", {"changes": POSE})
        self.must("Daz Studio: set_properties poses Genesis 9 (forearm, head) and moves it", d, d or text[:600])
        folder = os.path.join(self.run, "pkg-pose").replace("\\", "/")
        _, d, text, seconds = self.long(self.client, "send_to_blender", {"export": {
            "nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}})
        self.record["pose_update"] = {"seconds": round(seconds, 1), "result": d or text[:800]}
        self.must("send_to_blender with update 'pose' sends the pose to the same figure in Blender (rules D11, S18)",
                  d and d.get("import"), d or text[:800])
        e, i = d["export"], d["import"]
        updated = i.get("updated") or []
        self.check("the results say it is a pose update of that figure: the export's update, the import's update and "
                   "updated naming its mesh and armature (rules D11, B13)",
                   e.get("update") == "pose" and i.get("update") == "pose" and len(updated) == 1
                   and updated[0].get("figure") == self.mesh and updated[0].get("armature") == self.rig,
                   {"export": e.get("update"), "import": i.get("update"), "updated": updated})
        s1, p1 = self.b.state(), self.pose(self.rig)
        self.check("no new object, mesh, vertex, shape key or material in Blender: the same objects as before",
                   s1["objects"] == self.state0["objects"], diff(self.state0["objects"], s1["objects"])[:10])
        moved = {b: largest(self.pose0["bones"][b], p1["bones"][b])[0] for b in MOVED}
        world = largest(self.pose0["world"], p1["world"])[1]
        self.check("the forearm and the head turned and the armature moved about 30 cm, as in Daz Studio",
                   all(v > 0.1 for v in moved.values()) and 0.25 < world < 0.35, {"bones": moved, "world": world})
        after, back = self.undo_send(2)  # state, pose
        p_back = self.pose(self.rig)
        rot, move, odd = compare(p_back, self.pose0)
        self.check("one undo in Blender puts the pose and the armature back (rule B13)",
                   back == self.state0 and rot < ROT and move < MOVE and not odd,
                   {"rot": rot, "move": move, "odd": odd[:5], "state": diff(self.state0, back)[:5]})
        _, i2, text, _ = self.long(self.bclient, "import_daz_package", {"manifest": e["manifest"]})
        p2 = self.pose(self.rig)
        rot, move, odd = compare(p2, p1)
        self.check("import_daz_package of the same package poses it again, as the send did (rule B13)",
                   i2 and i2.get("update") == "pose" and rot < ROT and move < MOVE and not odd,
                   {"rot": rot, "move": move, "odd": odd[:5], "result": (i2 or text[:400]) if not i2 else None})
        self.pose1 = p1
        self.state1 = self.b.state()

    def same_as_whole(self):
        folder = os.path.join(self.run, "pkg-posed").replace("\\", "/")
        _, d, text, _ = self.long(self.client, "send_to_blender", {"export": {"nodes": [FIGURE_NODE], "folder": folder}})
        self.must("the posed Genesis 9 goes to Blender whole, next to the updated one", d and d.get("import"),
                  d or text[:800])
        mesh, rig = self.figure(d["import"])
        rot, move, odd = compare(self.pose(rig), self.pose1) if rig else (None, None, None)
        self.record["same_as_whole"] = {"mesh": mesh, "rig": rig, "rot": rot, "move": move}
        self.check("the updated figure's bones and armature match the posed figure sent whole (DazBlenderBridge's "
                   "'Pose updates')", rig and rot < ROT and move < MOVE and not odd,
                   {"rig": rig, "rot": rot, "move": move, "odd": (odd or [])[:5]})
        _, back = self.undo_send(2)  # rig_of, pose
        self.check("one undo takes the whole one back", back == self.state1, diff(self.state1, back)[:10])

    def sliders_update(self):
        folder = os.path.join(self.run, "pkg-sliders").replace("\\", "/")
        # the figure's slider groups, as an unknown one lists them (before anything is written)
        _, _, text, _ = self.long(self.client, "export_to_blender", {"nodes": [FIGURE_NODE], "folder": folder,
                                                                     "sliders": ["No Such Group"]})
        found = re.search(r"the figures have (.*)", text)
        groups = [g.strip().rstrip("\"'}") for g in found.group(1).split(",")] if found else []
        expressions = [g for g in groups if "Expressions" in g][:1]
        self.must("Genesis 9 has an expressions slider group", expressions, text[:600])
        s0, p0 = self.b.state(), self.pose(self.rig)
        _, d, text, seconds = self.long(self.client, "send_to_blender", {"export": {
            "nodes": [FIGURE_NODE], "folder": folder, "update": "sliders", "sliders": expressions}})
        self.record["sliders_update"] = {"group": expressions, "seconds": round(seconds, 1), "result": d or text[:800]}
        self.must("send_to_blender with update 'sliders' adds the expression sliders to the same figure (rules D11, "
                  "S18)", d and d.get("import"), d or text[:800])
        e, i = d["export"], d["import"]
        updated = i.get("updated") or []
        s1, p1 = self.b.state(), self.pose(self.rig)
        keys0, keys1 = s0["objects"][self.mesh].get("shape_keys"), s1["objects"][self.mesh].get("shape_keys")
        self.check("the results say it is a slider update naming the new sliders (rules D11, B13)",
                   e.get("update") == "sliders" and i.get("update") == "sliders" and len(updated) == 1
                   and updated[0].get("armature") == self.rig and updated[0].get("sliders"),
                   {"export": e.get("update"), "import": i.get("update"), "updated": updated})
        self.check("Blender: the same objects, the armature has more sliders and the mesh more shape keys",
                   sorted(s1["objects"]) == sorted(s0["objects"]) and p1["sliders"] > p0["sliders"]
                   and keys1 > keys0, {"sliders": [p0["sliders"], p1["sliders"]], "shape_keys": [keys0, keys1]})
        _, back = self.undo_send(2)  # state, pose
        self.check("one undo takes the sliders back (rule B13)",
                   back == s0 and self.pose(self.rig)["sliders"] == p0["sliders"], diff(s0, back)[:10])

    def steps(self):
        self.whole_export = None
        return self.load, self.whole, self.pose_update, self.same_as_whole, self.sliders_update, self.quit_blender


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
