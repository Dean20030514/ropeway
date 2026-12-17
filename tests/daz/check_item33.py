# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 33 acceptance, checks while Daz Studio runs (cargo xtask daz-run --then, outside the MSIX package).

usage: python -I tests/daz/check_item33.py <run folder>

As tests/daz/check_item25.py: Daz Studio runs tests/daz/item5a_scene.dsa with DBB_SCRIPTS = DazBlenderBridge's Daz
scripts (0.4.0 or later), and this check starts Blender (5.3, or 5.2 with accept_item33.py --blender 5.2) in a throwaway
profile on the same mailbox. Then (rules D11, D12, B14, S18; DazBlenderBridge's plan items 21.1 and 21.2c):
  an unknown slider group lists the figure's shape groups; update "sliders" with a shape group is refused;
  Genesis 9 with a shirt goes to Blender with one shape group (send_to_blender, sliders): the armature has its shape
      sliders, and dialling one moves the mesh;
  in Blender two of them that move the mesh are picked; the first is dialled to 1 and send_to_daz sends the figure's
      pose back: the export's result names the shape it sent, the package holds a shape preset, load_from_blender
      lists the shape it loaded and Daz Studio reads every value of the preset (the first slider at 1);
  export_to_daz again, nothing changed: no shape preset (shape_sent noted it on the armature);
  send_to_blender with update "pose" from Daz Studio is refused while the shape is only dialled in Blender, with
      DazBlenderBridge's reason, and Blender is left as it was (Ferry 21.2: Blender's rest shape is not Daz's);
  the shape is applied in Blender (DazBlenderBridge's "Apply Shape to Rest Pose"): the same pose update is taken now
      (Blender knows the shape Daz Studio has, from shape_sent);
  in Blender the first slider goes back to 0 and the second to 1, send_to_daz again: Daz Studio reads the first at 0
      (the preset writes zeros) and the second at 1.
Afterwards Blender quits and the same checks as item 12's run (profile, quit.blend, other Blenders). Writes check.json
into the run folder. Exit code 0 = every check passed.
"""

import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_item25 as item25  # noqa: E402  (puts src/ and tests/ on the path)
from check_item12 import FIGURE_NODE, diff  # noqa: E402
from check_item5b import lookup, pose_values  # noqa: E402

PREFERRED = "/Actor/People/Feminine"  # five character shapes on Genesis 9 that move its mesh and bones (Ferry 21.0)
MOVES = 1e-3  # metres: a shape slider dialled to 1 moves some vertex at least this far
VALUE = 1e-4  # a slider value read back in Daz Studio
# Blender code: the armature's shape sliders, and how far dialling them moves the evaluated mesh (world space)
SHAPES = r'''
def _shape(rig):
    r = D.objects[rig]
    return [{"prop": s["prop"], "id": str(s["id"]), "label": s["label"], "key": s["key"], "value": float(s["value"]),
             "now": float(r[s["prop"]])} for s in r.get("dbb_sliders", []) if s.get("shape")]
def _verts(mesh):
    C.view_layer.update()
    ev = D.objects[mesh].evaluated_get(C.evaluated_depsgraph_get())
    m = ev.to_mesh()
    out = [ev.matrix_world @ v.co for v in m.vertices]
    ev.to_mesh_clear()
    return out
def _set(rig, values):
    r = D.objects[rig]
    for p, v in values.items():
        r[p] = float(v)
    r.update_tag()  # a custom property set from Python tags nothing (Ferry's platform-facts.md)
    C.view_layer.update()
def _moved(a, b):
    return round(max((x - y).length for x, y in zip(a, b)), 6) if a and len(a) == len(b) else None
def _try(rig, mesh, props):
    base = _verts(mesh)
    out = {}
    for p in props:
        old = float(D.objects[rig][p])
        _set(rig, {p: 1.0})
        out[p] = _moved(_verts(mesh), base)
        _set(rig, {p: old})
    return out
'''


def shape_groups(text):
    """The shape group keys an unknown slider group's refusal lists (dbmcp_tools.dsa sliderKeys)."""
    found = re.search(r"shape groups \(never in \W{1,3}all\W{1,3}\): ([^\"}]*)", text)
    return [g.strip() for g in found.group(1).split(", ") if g.strip()] if found else []


APPLY = '''
if C.object and C.object.mode != "OBJECT":
    bpy.ops.object.mode_set(mode="OBJECT")
C.view_layer.objects.active = D.objects[{rig!r}]
sorted(bpy.ops.object.dbb_apply_shape())
'''


def daz_value(values, root, name):
    """What Daz Studio shows for a shape preset's `#name` on the figure: a morph's value, or a property of the figure
    node itself (Genesis 9's character controls, `<character>_figure_ctrl_Character`)."""
    v = lookup(values, root, ("morph", name))
    return values.get(f"{root}/{name}") if v is None else v


def assets(manifest):
    with open(manifest, encoding="utf-8") as f:
        return json.load(f).get("assets") or []


class Check(item25.Check):
    def groups(self):
        folder = os.path.join(self.run, "pkg-none").replace("\\", "/")
        _, _, text, _ = self.long(self.client, "export_to_blender", {"nodes": [FIGURE_NODE], "folder": folder,
                                                                     "sliders": ["No Such Group"]})
        shapes = shape_groups(text)
        self.record["shape_groups"] = shapes
        self.must("an unknown slider group's refusal lists Genesis 9's shape groups (rule D11)", shapes, text[:800])
        self.shape_group = PREFERRED if PREFERRED in shapes else shapes[0]
        folder = os.path.join(self.run, "pkg-refused").replace("\\", "/")
        r, _, text, _ = self.long(self.client, "export_to_blender", {
            "nodes": [FIGURE_NODE], "folder": folder, "update": "sliders", "sliders": [self.shape_group]})
        self.check("update 'sliders' with a shape group is refused before anything is written (rule D11)",
                   r.get("isError") and "invalid_arguments" in text and "cannot add shape groups" in text
                   and not os.path.exists(folder), text[:600])

    def whole(self):
        self.daz("select", ids=[self.g9])
        folder = os.path.join(self.run, "pkg-whole").replace("\\", "/")
        _, d, text, seconds = self.long(self.client, "send_to_blender", {"export": {
            "nodes": [FIGURE_NODE], "folder": folder, "sliders": [self.shape_group]}})
        self.record["whole"] = {"group": self.shape_group, "seconds": round(seconds, 1), "result": d or text[:800]}
        self.must(f"Genesis 9 with its shirt goes to Blender with the shape group {self.shape_group} (rules D11, S18)",
                  d and d.get("import"), d or text[:800])
        self.whole_export = d["export"]
        self.mesh, self.rig = self.figure(d["import"])
        self.must("Blender has its mesh and armature", self.mesh and self.rig, [self.mesh, self.rig])
        self.shapes = self.b.py(SHAPES + f"_shape({self.rig!r})")
        self.must("the armature has the group's shape sliders, at their Daz Studio values",
                  len(self.shapes) >= 2 and all(s["key"].startswith(self.shape_group)
                                                and abs(s["now"] - s["value"]) < 1e-6 for s in self.shapes),
                  self.shapes[:10])

    def dial(self):
        at_zero = [s for s in self.shapes if abs(s["value"]) < 1e-6]
        moved = self.b.py(SHAPES + f"_try({self.rig!r}, {self.mesh!r}, {[s['prop'] for s in at_zero]!r})")
        self.record["dial"] = {s["label"]: moved.get(s["prop"]) for s in at_zero}
        moving = [s for s in at_zero if (moved.get(s["prop"]) or 0) > MOVES]
        self.must("in Blender dialling a shape slider of the group to 1 moves Genesis 9's mesh (two of them at least)",
                  len(moving) >= 2, self.record["dial"])
        self.first, self.second = moving[0], moving[1]
        self.record["picked"] = [self.first["label"], self.second["label"]]

    def set_shape(self, values):
        self.b.py(SHAPES + f"_set({self.rig!r}, {values!r})\n_shape({self.rig!r})")

    def send_back(self, n, want):
        """send_to_daz of the figure's pose with the shape sliders at `want` (slider -> value); the checks of what Daz
        Studio reads. Returns the send's result."""
        content = os.path.join(self.run, f"content-{n}")
        os.makedirs(content)
        folder = os.path.join(self.run, f"pkg-back-{n}").replace("\\", "/")
        fp0 = self.daz("fingerprint")
        _, d, text, seconds = self.long(self.bclient, "send_to_daz", {
            "export": {"object": self.mesh, "pose": True, "content_dir": content.replace("\\", "/"), "folder": folder},
            "import": {"figure": FIGURE_NODE}})
        fp1 = self.daz("fingerprint")
        self.record[f"to_daz_{n}"] = {"seconds": round(seconds, 1), "result": d or text[:800]}
        self.must(f"send {n}: send_to_daz sends the figure's pose and shape back in one call (rules B14, D12, S18)",
                  d and sorted(d) == ["daz_pid", "export", "import"], d or text[:800])
        e, i = d["export"], d["import"]
        shape, rows = e.get("shape") or {}, i.get("shapes") or []
        sent = shape.get("sent") or {}
        self.check(f"send {n}: the export's result names the shape it sent: every shape slider, the dialled ones at "
                   "their Blender values (rule B14)",
                   shape.get("sliders") == len(self.shapes)
                   and all(abs(float(sent.get(s["id"], 0.0)) - v) < 1e-4 for s, v in want),
                   {"shape": shape, "want": {s["id"]: v for s, v in want}})
        kinds = [a.get("type") for a in assets(e["manifest"])]
        preset = next((a for a in assets(e["manifest"]) if a.get("type") == "shape"), None)
        self.check(f"send {n}: the package holds a shape preset, before the pose (DazBlenderBridge 21.2c)",
                   preset and os.path.isfile(preset.get("path", "")) and "pose" in kinds
                   and kinds.index("shape") < kinds.index("pose"), kinds)
        self.record[f"to_daz_{n}"]["shapes"] = rows
        # changed and unlocked (how many controls Ferry's loader found locked or clamped) are recorded, not judged
        self.check(f"send {n}: load_from_blender lists the shape it loaded on Genesis 9 (rule D12)",
                   len(rows) == 1 and rows[0].get("sliders") and rows[0].get("name") and rows[0].get("figure"), rows)
        root = next(r["path"] for r in self.daz("state")["roots"] if r["id"] == self.g9)
        values = pose_values(preset["path"]) if preset else {}
        # name -> [the preset's value, what Daz Studio showed before, after]
        read = {k[1]: [v, daz_value(fp0["values"], root, k[1]), daz_value(fp1["values"], root, k[1])]
                for k, v in values.items() if k[0] == "morph"}
        self.record[f"to_daz_{n}"]["daz_reads"] = read
        off = {k: r for k, r in read.items() if r[2] is None or abs(r[2] - r[0]) > VALUE}
        if off:  # where Daz Studio keeps them, for the record
            self.record[f"to_daz_{n}"]["keys"] = {k: [x for x in fp1["values"] if k in x][:6] for k in off}
        self.check(f"send {n}: Daz Studio reads every value of the shape preset on Genesis 9 (rule D12)",
                   read and not off, {"off": off, "count": len(read)})
        return d

    def back_first(self):
        first = self.first
        self.set_shape({first["prop"]: 1.0})
        self.send_back(1, [(first, 1.0)])

    def again(self):
        content = os.path.join(self.run, "content-again")
        os.makedirs(content)
        folder = os.path.join(self.run, "pkg-again").replace("\\", "/")
        _, e, text, _ = self.long(self.bclient, "export_to_daz", {
            "object": self.mesh, "pose": True, "content_dir": content.replace("\\", "/"), "folder": folder})
        kinds = [a.get("type") for a in assets(e["manifest"])] if e else []
        self.record["again"] = {"result": e or text[:800], "kinds": kinds}
        self.check("export_to_daz again with nothing changed sends no shape preset: the first send noted it on the "
                   "armature (rule B14, DazBlenderBridge's shape_sent)",
                   e and "shape" not in e and "pose" in kinds and "shape" not in kinds, {"kinds": kinds, "e": e})

    def pose_refused(self):
        s0 = self.b.state()
        folder = os.path.join(self.run, "pkg-pose-dialled").replace("\\", "/")
        r, d, text, _ = self.long(self.client, "send_to_blender", {"export": {
            "nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}})
        self.record["pose_refused"] = d or text[:1200]
        s1 = self.b.state()
        self.check("send_to_blender with update 'pose' while the shape is only dialled in Blender is refused with "
                   "DazBlenderBridge's reason, and Blender is left as it was (rules B13, S18)",
                   r.get("isError") and "applied in Blender" in text and s1 == s0, {"text": text[:800],
                                                                                   "state": diff(s0, s1)[:5]})

    def apply(self):
        done = self.b.py(APPLY.format(rig=self.rig))
        self.record["apply"] = done
        self.must("Blender: DazBlenderBridge's Apply Shape to Rest Pose makes the dialled shape the rest shape",
                  done == ["FINISHED"], done)

    def pose_update(self):
        before = self.b.py(SHAPES + f"_shape({self.rig!r})")
        folder = os.path.join(self.run, "pkg-pose").replace("\\", "/")
        _, d, text, seconds = self.long(self.client, "send_to_blender", {"export": {
            "nodes": [FIGURE_NODE], "folder": folder, "update": "pose"}})
        self.record["pose_update"] = {"seconds": round(seconds, 1), "result": d or text[:800], "shapes": before}
        i = (d or {}).get("import") or {}
        updated = i.get("updated") or []
        self.check("send_to_blender with update 'pose' at the shape Blender applied and sent is not refused: it "
                   "updates the same figure (rules D11, B13)",
                   i.get("update") == "pose" and len(updated) == 1 and updated[0].get("armature") == self.rig,
                   d or text[:800])
        after = self.b.py(SHAPES + f"_shape({self.rig!r})")
        self.check("the shape sliders in Blender are as before the pose update",
                   [s["now"] for s in after] == [s["now"] for s in before], diff(before, after)[:5])

    def back_second(self):
        first, second = self.first, self.second
        self.set_shape({first["prop"]: 0.0, second["prop"]: 1.0})
        self.send_back(2, [(first, 0.0), (second, 1.0)])

    def steps(self):
        self.whole_export = None
        return (self.load, self.groups, self.whole, self.dial, self.back_first, self.again, self.pose_refused,
                self.apply, self.pose_update, self.back_second, self.quit_blender)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(Check(sys.argv[1]).main())
