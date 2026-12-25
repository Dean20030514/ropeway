# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Give the materials of a figure in the scene, and of what it wears, the look they have in Daz Studio now (plan item 100).

Every material from Daz Studio keeps what it was built as (NOTE: its nodes, their settings and values, how they are
linked) and which Daz material it was built from. An update then changes, in place, only the materials that Daz changed
and nobody edited in Blender since; an edited one stays and is named. So names, what a material is assigned to and what
else uses it stay too. A record rather than a checksum: a later Blender gives old nodes new inputs, which are no edit.

A material from before has no record: it is built once more from the package it came in, to compare it with. When that
is gone, or this version builds materials another way, it counts as edited.
"""

import hashlib
import json
import os
import zlib

import bpy

from . import shading
from .dbb_format import material as M
from .dbb_format import package

NOTE = "dbb_sent"  # on a material: zlib of the JSON {"daz": digest(...), "built": state(...)}
SETTINGS = ("thickness_mode", "use_raytrace_refraction", "surface_render_method")  # of a material, that a recipe sets
LAYOUT = {"name", "label", "location", "location_absolute", "width", "height", "select", "hide", "parent", "color",
          "use_custom_color", "show_options", "show_preview", "show_texture", "warning_propagation"}  # not the look
CLOSE = 1e-5  # values this close, for their size, are the same


# ------------------------------------------------------------------ what a material is

def _plain(v):
    """The value of a setting or an input as JSON holds it."""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, bpy.types.Image):
        packed = v.packed_file
        path = os.path.normcase(os.path.abspath(bpy.path.abspath(v.filepath, library=v.library))) if v.filepath else ""
        size = packed.size if packed is not None else os.path.getsize(path) if os.path.isfile(path) else 0
        return {"file": path, "space": v.colorspace_settings.name, "alpha": v.alpha_mode, "size": size,
                "packed": packed is not None, "painted": v.is_dirty or v.source != "FILE"}
    if isinstance(v, bpy.types.ID):
        return v.name
    try:
        return [_plain(x) for x in v]
    except TypeError:
        return None


def _settings(struct, deep=True):
    """The settings of a node that the user can change; `deep`: with those of its texture mapping and the like."""
    out = {}
    for p in struct.bl_rna.properties:
        if p.identifier in LAYOUT or p.identifier == "rna_type" or p.type == "COLLECTION":
            continue
        inner = p.type == "POINTER" and not isinstance(getattr(struct, p.identifier), (bpy.types.ID, type(None)))
        if inner and deep:
            out[p.identifier] = _settings(getattr(struct, p.identifier), False)
        elif not inner and not p.is_readonly:
            out[p.identifier] = _plain(getattr(struct, p.identifier))
    return out


def state(mat):
    """What the material `mat` is made of, as plain values: its settings and its nodes, each with its type, settings and
    inputs: identifier -> a value, or {"from": [index of a node, identifier of its output]}."""
    nt = mat.node_tree
    nodes = list(nt.nodes) if nt is not None else []
    index = {n.name: i for i, n in enumerate(nodes)}
    out = []
    for n in nodes:
        ins = {s.identifier: _plain(s.default_value) for s in n.inputs if hasattr(s, "default_value")}
        if not ins:  # a Value or RGB node has its value on its output
            ins = {"> " + s.identifier: _plain(s.default_value) for s in n.outputs if hasattr(s, "default_value")}
        out.append({"type": n.bl_idname, "set": _settings(n), "in": ins})
    for link in nt.links if nt is not None else ():
        out[index[link.to_node.name]]["in"][link.to_socket.identifier] = {
            "from": [index[link.from_node.name], link.from_socket.identifier]}
    return {"set": {k: _plain(getattr(mat, k)) for k in SETTINGS if hasattr(mat, k)}, "nodes": out}


def _alike(a, b):
    """Whether two values of states are the same; keys only one of them has do not count (another Blender's)."""
    if isinstance(a, dict) and isinstance(b, dict):
        if "file" in a and "file" in b:
            if b["painted"] or a["space"] != b["space"] or a["alpha"] != b["alpha"]:
                return False
            if b["packed"] and a["size"] != b["size"]:  # painted, then packed
                return False
            return a["file"] == b["file"] or (a["size"] == b["size"] and os.path.basename(a["file"]) ==
                                                os.path.basename(b["file"]))
        return all(_alike(v, b[k]) for k, v in a.items() if k in b)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(_alike, a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= CLOSE * max(1.0, abs(a), abs(b))
    return a == b


def _fresh(idname, identifier):
    """The value of an input of a new node (an input that an older Blender did not have)."""
    tree = bpy.data.node_groups.new("Ropeway", "ShaderNodeTree")
    try:
        node = tree.nodes.new(idname)
        return next((_plain(s.default_value) for s in node.inputs
                     if s.identifier == identifier and hasattr(s, "default_value")), None)
    finally:
        bpy.data.node_groups.remove(tree)


def same(was, now):
    """Whether the state `now` is what was built, `was`. Nodes are told by their place in the tree, not by name: a
    node's name depends on the language Blender runs in."""
    a, b = was["nodes"], now["nodes"]
    if not _alike(was["set"], now["set"]) or sorted(n["type"] for n in a) != sorted(n["type"] for n in b):
        return False

    def linked(v):
        return isinstance(v, dict) and "from" in v

    def ends(nodes):  # what no other node reads: the output, and anything left loose
        read = {v["from"][0] for n in nodes for v in n["in"].values() if linked(v)}
        return sorted((i for i in range(len(nodes)) if i not in read), key=lambda i: (nodes[i]["type"], i))

    pairs, back = {}, {}
    todo = list(zip(ends(a), ends(b)))
    while todo:
        i, j = todo.pop()
        if i in pairs or j in back:
            if pairs.get(i) != j or back.get(j) != i:
                return False
            continue
        pairs[i], back[j] = j, i
        x, y = a[i], b[j]
        if x["type"] != y["type"] or not _alike(x["set"], y["set"]):
            return False
        for key, v in x["in"].items():
            w = y["in"].get(key)
            if linked(v) != linked(w):
                return False
            if linked(v):
                if v["from"][1] != w["from"][1]:
                    return False
                todo.append((v["from"][0], w["from"][0]))
            elif key in y["in"] and not _alike(v, w):
                return False
        for key in y["in"].keys() - x["in"].keys():
            if linked(y["in"][key]) or not _alike(_fresh(y["type"], key), y["in"][key]):
                return False
    return len(pairs) == len(a)


# ------------------------------------------------------------------ what it came from

def digest(rec, folder):
    """What tells the Material record `rec` of the package in `folder` from another look: its shader and properties, a
    library's image by where it is, one that is in the package (written anew by every export) by what is in it."""
    props = {}
    for label, v in rec["properties"].items():
        image = v.get("image")
        if image:
            path = package.resolve_image(folder, image)
            if os.path.isabs(image):
                image = os.path.normcase(os.path.normpath(image))
            elif path and os.path.isfile(path):
                with open(path, "rb") as f:
                    image = hashlib.sha256(f.read()).hexdigest()
        props[label] = [v["value"], image]
    text = json.dumps([rec["shader"], props], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:32]


def note(mat, rec, folder):
    """Keep on `mat`, just built from the record `rec`, what it is; once all that depends on its mesh is set."""
    if NOTE in mat:  # bytes written over bytes end at their first zero (Blender 5.2.6, 5.3.1)
        del mat[NOTE]
    text = json.dumps({"daz": digest(rec, folder), "built": state(mat)}, separators=(",", ":"))
    mat[NOTE] = zlib.compress(text.encode("utf-8", "surrogatepass"))


def noted(mat):
    """What note() kept on `mat`, or None."""
    raw = mat.get(NOTE)
    try:
        return json.loads(zlib.decompress(raw).decode("utf-8", "surrogatepass")) if isinstance(raw, bytes) else None
    except (zlib.error, ValueError):
        return None


def _animated(mat):
    return any(x is not None and x.animation_data is not None and
               (x.animation_data.action is not None or len(x.animation_data.drivers) or len(x.animation_data.nla_tracks))
               for x in (mat, mat.node_tree))


# ------------------------------------------------------------------ an update

class Update:
    """The materials of one figure and what it wears: plan() what changes, without changing anything, then apply()."""

    def __init__(self, folder, report):
        self.folder, self.report = folder, report
        self.jobs = []  # {"object", "slot", "material", "record", ...}: to be built again
        self.kept = {"edited": [], "unknown": [], "other": [], "linked": []}  # why -> "object / material"
        self.images = {}
        self.seen = set()

    def plan(self, obj, rec, old=None, uv_names=None, strands=False):
        """Compare the materials of the object `obj` in the scene with those of its record `rec`. `old`: gives
        (package folder, the record `obj` came with) or None; `uv_names`: the UV maps its textures read."""
        if uv_names is None:
            uv_names = [] if strands else [u.name for u in obj.data.uv_layers]
        slots, owner = [], obj.get("dbb_label") or rec["label"]  # the label it was imported with
        for slot in obj.material_slots:
            own = slot.material is not None and slot.material.get("dbb_owner") == owner
            slots.append(slot.material.get("dbb_material") if own else None)
        for k, m in enumerate(rec["materials"]):
            name = f"{rec['label']} / {m['name']}"
            i = k if k < len(slots) and slots[k] == m["name"] else \
                slots.index(m["name"]) if m["name"] in slots else None
            if i is None:
                self.kept["other"].append(name)
                continue
            mat = obj.material_slots[i].material
            if mat in self.seen:
                continue
            self.seen.add(mat)
            job = {"object": obj, "slot": i, "material": mat, "record": m, "label": mat["dbb_owner"],
                   "strands": strands, "uv_names": uv_names}
            was, now, touched = noted(mat), digest(m, self.folder), "edited"
            if was is None:
                was, touched = self._before(job, old() if old is not None else None), "unknown"
            edited = was is None or _animated(mat) or not same(was["built"], state(mat))
            changed = was is None or was["daz"] != now
            if not edited:
                self._share(mat)
            if changed and (mat.library or mat.override_library):
                self.kept["linked"].append(name)
            elif changed and edited:
                self.kept[touched].append(name)
            elif changed:
                self.jobs.append(job)

    def _share(self, mat):
        """The pictures of an untouched material need not be loaded again; those in a package may be others now."""
        from . import exporter  # it imports importer.py, which imports this module
        for n in mat.node_tree.nodes:
            img = getattr(n, "image", None)
            path = os.path.normpath(bpy.path.abspath(img.filepath)) if img is not None and img.filepath else ""
            if path and not exporter.is_inside(path, self.folder):
                key = (os.path.normcase(path), img.colorspace_settings.name == "Non-Color")
                self.images.setdefault(key, img)

    def _before(self, job, old):
        """What note() would have kept on the material of `job` when it came in, or None."""
        if old is None or job["material"].get("dbb_recipe") != M.RECIPE_VERSION:
            return None
        folder, rec = old
        m = next((m for m in rec["materials"] if m["name"] == job["record"]["name"]), None)
        if m is None:
            return None
        images = set(bpy.data.images)
        mat = bpy.data.materials.new(m["name"])
        try:
            self._build(job, mat, m, type(self.report)(folder), {})
            return {"daz": digest(m, folder), "built": state(mat)}
        finally:
            bpy.data.materials.remove(mat)
            for img in set(bpy.data.images) - images:
                bpy.data.images.remove(img)

    @staticmethod
    def _build(job, mat, m, report, images):
        data = job["object"].data
        area = None if job["strands"] else shading.material_areas(data, len(data.materials))[job["slot"]]
        shading.fill_material(mat, m, job["label"], report, images, job["uv_names"], job["strands"], area)
        if not job["strands"]:
            shading.set_bump_distances(data, {job["slot"]: mat})

    def apply(self):
        """Build the planned materials again in place. Returns {"updated": names, "kept": names}."""
        before = {n.image for job in self.jobs for n in job["material"].node_tree.nodes if getattr(n, "image", None)}
        for job in self.jobs:
            self._build(job, job["material"], job["record"], self.report, self.images)
            note(job["material"], job["record"], self.folder)
        for img in before:
            if not img.users:
                bpy.data.images.remove(img)
        return {"updated": [j["material"].name for j in self.jobs],
                "kept": sorted(n for names in self.kept.values() for n in names)}
