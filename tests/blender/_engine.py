# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""A game engine's view of what engine.py writes (plan item 114, spec/ENGINE.md), for its checks: the FBX file read node
by node, its meshes skinned with four-by-four matrices and its correctives driven by the JSON file, all from the files
alone and without the extension's code. Positions are the file's: centimetres, Y up. `check_file` and `check_animation`
compare that with the figure as Blender shows it."""

import json
import math
import os
import re
import struct
import zlib

import bpy
import numpy as np
from io_scene_fbx import parse_fbx
from mathutils import Euler, Matrix, Quaternion

TICKS = 46186158000  # FBX time units in a second (version 7400)
GRID = 4  # squares across a UV tile
STEP = 2  # 8-bit steps a value may be off


def _child(elem, name):
    return next((e for e in elem.elems if e.id == name), None)


def _array(elem, name):
    e = _child(elem, name)
    return np.array(e.props[0]) if e is not None else np.zeros(0)


def _name(elem):
    return elem.props[1].split(b"\0")[0].decode("utf-8")


def _properties(elem):
    p = _child(elem, b"Properties70")
    return {e.props[0].decode(): e.props[4:] for e in p.elems} if p is not None else {}


def _local(place, turn, size):
    r = Euler([math.radians(a) for a in turn], "XYZ").to_matrix().to_4x4()
    return np.array(Matrix.Translation(place) @ r @ Matrix.Diagonal((*size, 1.0)))


class File:
    """`units`, `axes`; `nodes` {name: {"kind", "parent" (a name), "local" (place, turn in degrees, size)}}; `meshes`
    {name: {"verts", "faces", "shapes" {name: (indices, moves)}, "starts" {name: what it is at as the file is opened, 0 to
    1}, "deformer": the name over the shapes, "slots": the material of each face, "skin" [(bone, indices, weights, bind
    matrix)], ...}};
    `curves` {(node or shape id, what, axis): {frame: value}}; `pictures` {material: {property: file}}"""

    def __init__(self, path, fps=30.0):
        root, self.version = parse_fbx.parse(path)
        settings = _properties(_child(root, b"GlobalSettings"))
        self.units = settings["UnitScaleFactor"][0]
        self.axes = tuple(settings[k][0] for k in ("UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis",
                                                   "CoordAxisSign"))
        by_id, up, down = {}, {}, {}
        for e in _child(root, b"Objects").elems:
            by_id[e.props[0]] = e
        for c in _child(root, b"Connections").elems:
            kind, child, parent = c.props[:3]
            up.setdefault(child, []).append((parent, c.props[3].decode() if kind == b"OP" else None))
            down.setdefault(parent, []).append((child, c.props[3].decode() if kind == b"OP" else None))
        below = lambda i, tag: [c for c, _p in down.get(i, ()) if c in by_id and by_id[c].id == tag]  # noqa: E731
        self.takes = [_name(e) for e in by_id.values() if e.id == b"AnimationStack"]
        self.nodes, self.meshes = {}, {}
        models = {i: _name(e) for i, e in by_id.items() if e.id == b"Model"}
        for i, name in models.items():
            p = _properties(by_id[i])
            assert name not in self.nodes, f"two nodes are named {name}"
            self.nodes[name] = {
                "kind": by_id[i].props[2].decode(), "parent": next((models[u] for u, _ in up[i] if u in models), None),
                "local": tuple(tuple(p.get("Lcl " + k, d)) for k, d in (("Translation", (0.0,) * 3), ("Rotation", (0.0,) * 3),
                                                                        ("Scaling", (1.0,) * 3))),
                "custom": sorted(k for k in p if k.startswith("dbb"))}
            for g in below(i, b"Geometry"):
                self.meshes[name] = self._mesh(by_id, below, models, g)
                self.meshes[name]["materials"] = [_name(by_id[m]) for m in below(i, b"Material")]
        self.pictures = {_name(e): {what: _child(by_id[t], b"RelativeFilename").props[0].decode() for t, what in down.get(i, ())
                                    if by_id[t].id == b"Texture"} for i, e in by_id.items() if e.id == b"Material"}
        self.curves = {}
        for i, e in by_id.items():
            if e.id != b"AnimationCurve":
                continue
            for node, axis in up.get(i, ()):
                for target, what in up.get(node, ()):
                    if what is None:
                        continue
                    key = models.get(target) or ("shape", target)
                    frames = [round(t / TICKS * fps) for t in _child(e, b"KeyTime").props[0]]
                    self.curves[key, what, axis[-1]] = dict(zip(frames, _child(e, b"KeyValueFloat").props[0]))
        self.rest = {n: _local(*d["local"]) for n, d in self.nodes.items()}

    @staticmethod
    def _mesh(by_id, below, models, g):
        out = {"verts": _array(by_id[g], b"Vertices").reshape(-1, 3), "shapes": {}, "starts": {},
               "channels": {}, "skin": [], "deformer": None}
        faces, face = [], []
        for v in _array(by_id[g], b"PolygonVertexIndex"):
            face.append(int(v) if v >= 0 else int(~v))
            if v < 0:
                faces.append(face)
                face = []
        out["faces"] = faces
        uv = _child(by_id[g], b"LayerElementUV")
        out["uv"] = _array(uv, b"UV").reshape(-1, 2)[_array(uv, b"UVIndex")] if uv is not None else None
        slots = _child(by_id[g], b"LayerElementMaterial")
        out["slots"] = np.resize(_array(slots, b"Materials"), len(faces)) if slots is not None else None  # one: of all
        for d in below(g, b"Deformer"):
            if by_id[d].props[2] == b"BlendShape":
                out["deformer"] = _name(by_id[d])
            for c in below(d, b"Deformer"):
                e = by_id[c]
                if e.props[2] == b"BlendShapeChannel":
                    shape = by_id[below(c, b"Geometry")[0]]
                    out["shapes"][_name(e)] = (_array(shape, b"Indexes").astype(int), _array(shape, b"Vertices").reshape(-1, 3))
                    out["starts"][_name(e)] = _child(e, b"DeformPercent").props[0] / 100.0
                    out["channels"][_name(e)] = c
                elif e.props[2] == b"Cluster":
                    out["skin"].append((models[below(c, b"Model")[0]], _array(e, b"Indexes").astype(int),
                                        _array(e, b"Weights"), _array(e, b"TransformLink").reshape(4, 4).T))
        return out

    @property
    def bones(self):
        return {n: d["parent"] for n, d in self.nodes.items() if d["kind"] == "LimbNode"}

    def placed(self, locals_=None):
        """{node: its global matrix} with its local ones `locals_` (those it lacks: at rest)"""
        out, locals_ = {}, locals_ or {}

        def of(name):
            if name not in out:
                up = self.nodes[name]["parent"]
                own = locals_.get(name, self.rest[name])
                out[name] = of(up) @ own if up is not None else own
            return out[name]

        for n in self.nodes:
            of(n)
        return out

    def skinned(self, mesh, placed, weights=None):
        """The vertices of `mesh` with its bones at `placed` and its shapes at `weights` ({name: 0 to 1}; those
        it lacks: as the file is opened)"""
        m = self.meshes[mesh]
        v = m["verts"].astype(np.float64).copy()
        for name, w in {**m["starts"], **(weights or {})}.items():
            if w and name in m["shapes"]:
                index, move = m["shapes"][name]
                v[index] += w * move
        v = np.c_[v, np.ones(len(v))] @ self.placed()[mesh].T  # where the mesh stood when it was bound
        out, total = np.zeros((len(v), 3)), np.zeros(len(v))
        for bone, index, weight, bind in m["skin"]:
            to = placed[bone] @ np.linalg.inv(bind)
            out[index] += weight[:, None] * (v[index] @ to[:3].T)
            total[index] += weight
        assert np.abs(total - 1.0).max() < 1e-5, f"{mesh}: weights add up to {total.min()} to {total.max()}"
        return out

    def frame(self, f):
        """({node: local matrix}, {mesh: {shape: weight}}) at the frame `f` of the animation"""
        locals_ = {}
        for n, d in self.nodes.items():
            parts = [[self.curves.get((n, "Lcl " + k, a), {}).get(f, v) for a, v in zip("XYZ", rest)]
                     for k, rest in zip(("Translation", "Rotation", "Scaling"), d["local"])]
            locals_[n] = _local(*parts)
        shapes = {n: {s: self.curves.get((("shape", c), "DeformPercent", "t"), {}).get(f, 100.0 * m["starts"][s]) / 100.0
                      for s, c in m["channels"].items()} for n, m in self.meshes.items()}
        return locals_, shapes


# ------------------------------------------------------------------ the correctives

def bone_turns(file, placed):
    """{bone: how it is turned from its rest, in its own axes} with the bones at `placed`"""
    out = {}
    for b in file.bones:
        up = file.nodes[b]["parent"]
        now = np.linalg.inv(placed[up]) @ placed[b] if up is not None else placed[b]
        out[b] = Matrix(np.linalg.inv(file.rest[b]) @ now).to_quaternion()
    return out


def _curve(keys, x, step):
    if x <= keys[0][0]:
        return keys[0][1]
    for (x0, y0, _in, m0), (x1, y1, m1, _out) in zip(keys, keys[1:]):
        if x < x1:
            if step:
                return y0
            h = x1 - x0
            t = (x - x0) / h
            return ((1 + 2 * t) * (1 - t) ** 2 * y0 + t * (1 - t) ** 2 * h * m0 + t * t * (3 - 2 * t) * y1
                    + t * t * (t - 1) * h * m1)
    return keys[-1][1]


def smallest_euler(q, order):
    """The Euler angles (degrees) of `q` in `order`: of the two sets there are, the one with the smaller sum"""
    m = q.to_matrix()
    a = m.to_euler(order)
    i, j, k = ("XYZ".index(c) for c in order)
    b = a.copy()
    b[i], b[j], b[k] = a[i] + math.pi, math.pi - a[j], a[k] + math.pi
    sets = [[math.degrees(math.remainder(x, math.tau)) for x in e] for e in (a, b)]
    return min(sets, key=lambda e: sum(map(abs, e)))


def corrective_values(data, turns, starts=True):
    """{(mesh, shape): value} of the JSON file `data` with the bones turned by `turns` (`bone_turns`)"""
    angles = {}
    for b in data["bones"]:
        q = Quaternion(b["start"]) @ turns[b["name"]] if starts else turns[b["name"]]
        angles[b["name"]] = smallest_euler(q, b["order"])
    values = {}
    for c in data["controls"]:
        total, product = c["value"], c["factor"]
        for i in c["inputs"]:
            x = values[i["control"]] if "control" in i else i["sign"] * angles[i["bone"]]["xyz".index(i["axis"])]
            y = _curve(i["keys"], x, i.get("step")) if i["op"] == "spline" else x * i["scalar"] + i["addend"]
            if i["op"] == "multiply":
                product *= y
            else:
                total += y
        v = total * product
        values[c["id"]] = min(max(v, c["min"]), c["max"]) if "min" in c else v
    return {(s["mesh"], s["shape"]): values[s["control"]] - s["less"] for s in data["shapes"]}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


# ------------------------------------------------------------------ the pictures

def read_png(path):
    """(height, width, channels) uint8, the first row at the top"""
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    at, packed = 8, b""
    while at < len(data):
        n, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + n]
        if kind == b"IHDR":
            width, height, depth, colour, _c, _f, interlace = struct.unpack(">IIBBBBB", body)
            assert depth == 8 and interlace == 0, (depth, interlace)
            channels = {0: 1, 2: 3, 4: 2, 6: 4}[colour]
        elif kind == b"IDAT":
            packed += body
        at += 12 + n
    raw = np.frombuffer(zlib.decompress(packed), dtype=np.uint8).reshape(height, 1 + width * channels)
    out = np.zeros((height, width * channels), dtype=np.int32)
    before = np.zeros(width * channels, dtype=np.int32)
    for y in range(height):
        f, row = raw[y, 0], raw[y, 1:].astype(np.int32)
        if f == 2:
            row = (row + before) & 255
        elif f:
            for x in range(width * channels):
                a = row[x - channels] if x >= channels else 0
                b, c = before[x], before[x - channels] if x >= channels else 0
                if f == 1:
                    row[x] = (row[x] + a) & 255
                elif f == 3:
                    row[x] = (row[x] + (a + b) // 2) & 255
                else:
                    p = a + b - c
                    row[x] = (row[x] + min((abs(p - a), 0, a), (abs(p - b), 1, b), (abs(p - c), 2, c))[2]) & 255
        out[y] = before = row
    return out.reshape(height, width, channels)


def picture(name, values, data=False):
    """An image of `values` (rows from the bottom, each a list of (r, g, b[, a]) as the picture holds them)"""
    rows = np.array(values, dtype=np.float32)
    h, w = rows.shape[:2]
    image = bpy.data.images.new(name, w, h, alpha=False, is_data=data)
    if rows.shape[2] == 3:
        rows = np.concatenate([rows, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    image.pixels.foreach_set(rows.ravel())
    image.pack()
    return image


class Made:
    """A material and its node tree"""

    def __init__(self, name):
        self.mat = bpy.data.materials.new(name)
        if self.mat.node_tree is None:
            self.mat.use_nodes = True
        self.nodes, self.links = self.mat.node_tree.nodes, self.mat.node_tree.links
        self.nodes.clear()
        self.out = self.node("ShaderNodeOutputMaterial")

    def node(self, kind, **inputs):
        n = self.nodes.new(kind)
        for name, v in inputs.items():
            socket = n.inputs[int(name[1:])] if name[0] == "_" else n.inputs[name.replace("_", " ")]
            if isinstance(v, bpy.types.NodeSocket):
                self.links.new(v, socket)
            else:
                socket.default_value = (*v, 1.0) if isinstance(v, tuple) and len(v) == 3 and socket.type == "RGBA" else v
        return n

    def surface(self, shader):
        self.links.new(shader.outputs[0], self.out.inputs["Surface"])
        return self.mat

    def shader(self, **inputs):
        return self.node("ShaderNodeBsdfPrincipled", **inputs)

    def texture(self, image, uv=None, tiles=None):
        vector = None
        if uv is not None:
            n = self.node("ShaderNodeUVMap")
            n.uv_map = uv
            vector = n.outputs["UV"]
        if tiles is not None:
            vector = self.node("ShaderNodeMapping", Vector=vector or self.node("ShaderNodeTexCoord").outputs["UV"],
                               Scale=(tiles, tiles, 1.0)).outputs["Vector"]
        n = self.node("ShaderNodeTexImage", **({"Vector": vector} if vector is not None else {}))
        n.image = image
        n.interpolation = "Closest"
        return n


def middle(image, square):
    """The pixel in the middle of a square of the UV tile"""
    h, w = image.shape[:2]
    return image[h - 1 - int((square // GRID + 0.5) / GRID * h), int((square % GRID + 0.5) / GRID * w)].tolist()


def near(got, want):
    return len(got) == len(want) and all(abs(g - w) <= STEP for g, w in zip(got, want))


def painted_material(name, record, data, folder, normal=True, flip=False):
    """A Blender material that shows the pictures of `record` (of the .materials.json file `data`, in `folder`) as the
    engine does, with nothing else set. `normal`: with the normal picture; `flip`: its green the wrong way round."""
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out, bsdf = nodes.new("ShaderNodeOutputMaterial"), nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.distribution = "GGX"
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def picture(what):
        node = nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(os.path.join(folder, record[what]), check_existing=False)
        node.image.alpha_mode = "CHANNEL_PACKED"
        if what != "color":
            node.image.colorspace_settings.name = "Non-Color"
        return node

    def channels(node):
        parts = nodes.new("ShaderNodeSeparateColor")
        links.new(node.outputs["Color"], parts.inputs["Color"])
        return dict(zip("rgb", parts.outputs), a=node.outputs["Alpha"])

    def rest_of(socket):
        n = nodes.new("ShaderNodeMath")
        n.operation, n.inputs[0].default_value = "SUBTRACT", 1.0
        links.new(socket, n.inputs[1])
        return n.outputs[0]

    color = picture("color")
    links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
    if record["opacity"] != "opaque":
        links.new(color.outputs["Alpha"], bsdf.inputs["Alpha"])
    mask = channels(picture("mask"))
    for channel, holds in data["mask"].items():
        if holds == "smoothness":
            links.new(rest_of(mask[channel]), bsdf.inputs["Roughness"])
        elif holds in ("roughness", "metallic"):
            links.new(mask[channel], bsdf.inputs[holds.capitalize()])
    if normal and "normal" in record:
        parts = channels(picture("normal"))
        both = nodes.new("ShaderNodeCombineColor")
        for i, c in enumerate("rgb"):
            down = c == "g" and (data["normal"] == "green down") != flip
            links.new(rest_of(parts[c]) if down else parts[c], both.inputs[i])
        n = nodes.new("ShaderNodeNormalMap")
        links.new(both.outputs[0], n.inputs["Color"])
        links.new(n.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def dress(objs, data, fbx, **how):
    """Give the materials of `objs` (read back from the file `fbx`) their pictures (`painted_material`)"""
    made = {}
    for o in objs:
        for slot in getattr(o, "material_slots", ()):
            name = slot.material.get("engine name") or slot.material.name
            record = next((r for r in data["materials"] if r["material"] == name or name.startswith(r["material"] + ".")
                           and name[-3:].isdigit()), None)
            if record is not None:
                if name not in made:
                    made[name] = painted_material(name, record, data, os.path.dirname(fbx), **how)
                    made[name]["engine name"] = record["material"]
                slot.material = made[name]


# ------------------------------------------------------------------ the figure

class Shown:
    """The figure `rig` with only its Armature modifiers, and its animation set aside when `still`; everything put back on
    exit"""

    def __init__(self, rig, objs, still=True):
        self.rig, self.objs, self.still = rig, objs, still

    def blend_as_engines(self):
        """No Preserve Volume from here on"""
        for m, _on, volume in self.modifiers:
            if volume is not None:
                m.use_deform_preserve_volume = False

    def __enter__(self):
        self.modifiers = [(m, m.show_viewport, getattr(m, "use_deform_preserve_volume", None)) for o in self.objs
                          for m in o.modifiers]
        for m, _on, volume in self.modifiers:
            m.show_viewport = volume is not None
        self.pose = {pb.name: pb.matrix_basis.copy() for pb in self.rig.pose.bones}
        self.values = {k: self.rig[k] for k in self.rig.keys() if isinstance(self.rig[k], (int, float))}
        ad = self.rig.animation_data
        self.anim = (ad.action, ad.action_slot) if self.still and ad and ad.action else None
        if self.anim:
            ad.action = None
        return self

    def rest(self, values=None):
        """Daz's rest pose, the sliders at the values they had but for `values` ({property: value})"""
        for pb in self.rig.pose.bones:
            if "dbb_center" in pb.bone:  # Daz's; a helper may hold a turn that is always there (Genesis 9's eyes)
                pb.matrix_basis = Matrix.Identity(4)
        for k, v in {**self.values, **(values or {})}.items():
            self.rig[k] = v
        self.update()

    def update(self):
        self.rig.update_tag()
        bpy.context.view_layer.update()

    def verts(self, to_file):
        """{object name: its vertices} in the file's space"""
        graph = bpy.context.evaluated_depsgraph_get()
        out = {}
        for o in self.objs:
            ev = o.evaluated_get(graph)
            co = np.empty(3 * len(ev.data.vertices), dtype=np.float32)
            ev.data.vertices.foreach_get("co", co)
            m = np.array(to_file @ ev.matrix_world)
            out[o.name] = co.reshape(-1, 3).astype(np.float64) @ m[:3, :3].T + m[:3, 3]
        return out

    def __exit__(self, *_exc):
        for m, on, volume in self.modifiers:
            m.show_viewport = on
            if volume is not None:
                m.use_deform_preserve_volume = volume
        if self.anim:
            self.rig.animation_data.action, self.rig.animation_data.action_slot = self.anim
        for k, v in self.values.items():
            self.rig[k] = v
        for pb in self.rig.pose.bones:
            pb.matrix_basis = self.pose[pb.name]
        self.update()


def to_file(rig):
    """World space in Blender (metres, Z up) to the file's (centimetres, Y up), with the figure where it stands upright at
    the origin"""
    loc, rot, _ = rig.matrix_world.decompose()
    place = Matrix.Translation(loc) @ rot.to_matrix().to_4x4()
    y_up = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
    return Matrix.Diagonal((100.0, 100.0, 100.0, 1.0)) @ y_up @ place.inverted()


def bone_matrices(rig, names, to):
    """{bone: its matrix in the file's space as the figure shows it}"""
    ev = rig.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return {n: np.array(to @ ev.matrix_world @ ev.pose.bones[n].matrix) for n in names}


def carried(file, rest, now):
    """{node: global matrix} of the file with each bone moving its skin as the figure's does from `rest` to `now`"""
    placed = file.placed()
    return {n: now[n] @ np.linalg.inv(rest[n]) @ m if n in now else m for n, m in placed.items()}


def names_of(collection):
    return sorted(x.name for x in collection)


def snapshot(context):
    """What an export must leave as it was: every datablock, what is selected, shown and active, every pose, value,
    modifier, constraint and animation"""
    for o in context.view_layer.objects:
        o.update_tag()
    context.view_layer.update()  # a value a driver gives is as old as the last update
    out = {n: names_of(getattr(bpy.data, n)) for n in ("objects", "meshes", "armatures", "scenes", "actions", "shape_keys",
                                                      "materials", "images", "collections", "node_groups", "texts")}
    layer = context.view_layer
    out["active"], out["mode"] = layer.objects.active and layer.objects.active.name, context.mode
    out["selected"] = sorted(o.name for o in layer.objects if o.select_get())
    out["hidden"] = sorted(o.name for o in layer.objects if o.hide_get()), sorted(
        o.name for o in bpy.data.objects if o.hide_viewport)
    out["frame"] = context.scene.name, context.scene.frame_current, context.scene.render.fps
    for o in bpy.data.objects:
        out["object", o.name] = (tuple(map(tuple, o.matrix_world)), o.parent and o.parent.name, o.name in layer.objects,
                                 [(m.name, m.show_viewport, m.show_render) for m in o.modifiers],
                                 {k: o[k] for k in o.keys() if isinstance(o[k], (int, float, str))})
        if o.pose is not None:
            out["pose", o.name] = {pb.name: (tuple(pb.location), tuple(pb.rotation_euler), tuple(pb.rotation_quaternion),
                                             tuple(pb.scale), pb.rotation_mode) for pb in o.pose.bones}
            out["constraints", o.name] = [(pb.name, c.name, c.mute) for pb in o.pose.bones for c in pb.constraints]
            out["pose_position", o.name] = o.data.pose_position
        out["shown_alone", o.name] = o.show_only_shape_key, o.active_shape_key_index
        for x in (o, getattr(o.data, "shape_keys", None)):
            ad = x.animation_data if x is not None else None
            if ad is not None:
                out["animation", x.name] = (ad.action and ad.action.name, ad.action_slot and ad.action_slot.identifier,
                                            ad.use_nla, ad.use_tweak_mode, [(d.data_path, d.array_index, d.mute) for d in ad.drivers],
                                            [(s.name, s.mute, s.active) for t in ad.nla_tracks for s in t.strips])
    for k in bpy.data.shape_keys:
        out["keys", k.name] = [(b.name, b.value if k.animation_data is None else None, b.mute) for b in k.key_blocks]
    return out


def _differences(a, b, at):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in a.keys() | b.keys() for d in _differences(a.get(k), b.get(k), f"{at} {k}")]
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in _differences(x, y, f"{at} {i}")]
    return [] if a == b else [f"{at}: {a} -> {b}"]


def changed(before, after):
    """What differs between two snapshots, each as text"""
    return sorted(_differences(before, after, ""))


# ------------------------------------------------------------------ the files against the figure

TOL_CM = 2e-3  # single precision, with what a person's size leaves of it
VALUE_TOL = 1e-4
NEGATIVE_CM = 0.1  # a negative control is off by more
POSES = 20


def invisible(mat):
    """Whether nothing of an imported material shows: its opacity, the BSDF's Alpha or the Mix Shader over a Transparent
    BSDF, is a plain 0 (Genesis 8 Male's EyeMoisture)"""
    out = next((n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.is_active_output), None)
    if out is None or not out.inputs["Surface"].links:
        return False
    n = out.inputs["Surface"].links[0].from_node
    if n.bl_idname == "ShaderNodeMixShader":
        under = n.inputs[1].links
        by = n.inputs["Fac"] if under and under[0].from_node.bl_idname == "ShaderNodeBsdfTransparent" else None
    else:
        by = n.inputs.get("Alpha")
    return by is not None and not by.is_linked and by.default_value == 0.0


def expected(parts, importer):
    """[(object, vertex)] of the file's mesh made of `parts`: those the faces that stay use, a welded one as its target's"""
    out = set()
    order = {o.name: i for i, o in enumerate(parts)}
    for o in parts:
        gone = [o.data.attributes[n].data for n in (importer.GRAFT_HIDDEN, "dbb_hidden_faces", "dbb_hidden_faces_render")
                if n in o.data.attributes and o.data.attributes[n].domain == "FACE"]
        pair = o.data.attributes.get(importer.GRAFT_PAIR) if o.get("dbb_graft_target") else None
        clear = {s.slot_index for s in o.material_slots if s.material is not None and invisible(s.material)}
        for p in o.data.polygons:
            if p.material_index in clear or any(g[p.index].value for g in gone):
                continue
            for v in p.vertices:
                to = pair.data[v].value if pair is not None else -1
                out.add((o["dbb_graft_target"].name, to) if to >= 0 else (o.name, v))
    return sorted(out, key=lambda e: (order[e[0]], e[1]))


def key_values(data, parts):
    """{(object, shape): the value of the figure's own shape key now} of the shapes of the JSON file `data`"""
    graph = bpy.context.evaluated_depsgraph_get()
    out = {}
    for s in data["shapes"]:
        for o in parts[s["mesh"]]:
            keys = o.data.shape_keys
            if keys is not None and s["shape"] in keys.key_blocks:
                out[o.name, s["shape"]] = keys.evaluated_get(graph).key_blocks[s["shape"]].value
    return out


def pick(verts, where):
    return np.array([verts[o][i] for o, i in where])


def off(a, b, only=slice(None)):
    return float(np.abs(a - b)[only].max())


def alike(file, mesh, rest):
    """Whether the bones of each vertex stand alike at rest (`rest` {bone: matrix}) against Daz's own"""
    m = file.meshes[mesh]
    first, same = {}, np.ones(len(m["verts"]), dtype=bool)
    for bone, index, _w, _bind in m["skin"]:
        for v in index.tolist():
            same[v] &= np.abs(first.setdefault(v, rest[bone]) - rest[bone]).max() < 1e-4
    return same


def read_back(path):
    """The file at `path` as Blender's own importer gives it (root plan item 151: that is how the ARKit shape keys get into
    Blender itself, for other programs): {mesh: (its shape keys but Basis, {"" and each of them: the vertices with that key at
    1 and the others at 0})}, in the file's space"""
    d, layer = bpy.data, bpy.context.view_layer
    kept = [(c, set(c)) for c in (d.objects, d.meshes, d.armatures, d.actions, d.materials, d.images)]
    active, selected = layer.objects.active, [o for o in layer.objects if o.select_get()]
    mine = list(bpy.data.objects)
    names = [o.name for o in mine]
    for i, o in enumerate(mine):
        o.name = f"~{i}"  # else the file's meshes get other names than they have there
    bpy.ops.wm.fbx_import(filepath=path)
    new = [o for o in bpy.data.objects if o not in mine]
    to = Matrix.Diagonal((100.0, 100.0, 100.0, 1.0)) @ Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))
    out = {}
    for o in (o for o in new if o.type == "MESH"):
        keys = list(o.data.shape_keys.key_blocks)[1:] if o.data.shape_keys else []
        shown = {}
        with Shown(o.find_armature(), [o]) as figure:
            for name in ("", *(k.name for k in keys)):
                for k in keys:
                    k.value = float(k.name == name)
                figure.update()
                shown[name] = figure.verts(to)[o.name]
        out[o.name] = [k.name for k in keys], shown
    for collection, before in kept:
        for data in set(collection) - before:
            collection.remove(data)
    for o, name in zip(mine, names):
        o.name = name
    for o in selected:
        o.select_set(True)
    layer.objects.active = active
    return out


def check_read_back(tag, path, rest, moves, checks, info):
    """What Blender's importer makes of the file against the figure: `rest` {mesh: vertices}, `moves` {ARKit name: {mesh:
    how far the name moves them}}, a mesh that stays where it is left out"""
    back = read_back(path)
    checks[f"{tag}: read back: meshes"] = set(back) == set(rest)
    if not checks[f"{tag}: read back: meshes"]:
        info[f"{tag}: read back: meshes"] = [sorted(back), sorted(rest)]
        return
    checks[f"{tag}: read back: names"] = all({n for n in moves if m in moves[n]} <= set(keys) for m, (keys, _) in back.items())
    found = [(n, m) for n in moves for m in moves[n] if n in back[m][1]]
    move = {(n, m): back[m][1][n] - back[m][1][""] for n, m in found}
    errors = {"rest": max(off(back[m][1][""], rest[m]) for m in rest)}
    for n, m in found:
        errors[n] = max(errors.get(n, 0.0), off(move[n, m], moves[n][m]))
    # how far each key is from every other name's shape, at the least: 0 where a figure has one shape for two names
    others = [max(off(move[k], moves[n][k[1]]) if k[1] in moves[n] else off(move[k], 0.0) for k in found if k[0] == other)
              for n in moves for other in moves if other != n and any(k[0] == other for k in found)]
    info[f"{tag}: read back, cm"] = {"names": len(errors) - 1, "worst": round(max(errors.values()), 6),
                                     "another name's, least": round(min(others, default=0.0), 6)}
    checks[f"{tag}: read back: as the figure"] = max(errors.values()) < TOL_CM


def check_file(engine, importer, rig, parts, target, options, folder, checks, info, poser):
    """Export `rig` for `target` and compare the files with the figure. `parts` {mesh: [its objects]}; `poser(i)` puts the
    i-th random pose on the figure"""
    tag = f"{rig.name} {target}"
    path = os.path.join(folder, f"{target.title()} Figure.fbx")
    before = snapshot(bpy.context)
    r = engine.export(bpy.context, rig, path, target, **options)
    differs = changed(before, snapshot(bpy.context))
    checks[f"{tag}: scene unchanged"] = not differs
    if differs:
        info[f"{tag}: changed"] = differs[:8]
    file, data = File(path), load(r["correctives"])
    objs = [o for its in parts.values() for o in its]
    where = {m: expected(its, importer) for m, its in parts.items()}
    to = to_file(rig)
    own = [b.name for b in rig.data.bones if "dbb_center" in b]

    checks[f"{tag}: centimetres, Y up"] = file.units == 1.0 and file.axes[:2] == (1, 1)
    checks[f"{tag}: nodes"] = set(file.nodes) == {"root", *own, *parts} and file.nodes["root"]["parent"] is None
    parents = {n: file.nodes[n]["parent"] for n in own}
    want = {}
    for n in own:
        up = rig.data.bones[n].parent
        while up is not None and up.name not in own:
            up = up.parent
        want[n] = up.name if up is not None else "root"
    checks[f"{tag}: bone parents"] = parents == want
    turns = file.nodes["root"]["local"][1]
    checks[f"{tag}: root's turn"] = max(map(abs, turns)) < 1e-4 if target == "UNITY" else abs(turns[0] + 90.0) < 1e-4
    checks[f"{tag}: no scale, no custom properties"] = all(
        max(abs(s - 1.0) for s in d["local"][2]) < 1e-5 and not d["custom"] for d in file.nodes.values())
    named = (lambda n: n) if target == "UNITY" else lambda n: re.sub(r"""[ "',/.:|&!~@#(){}\[\]=;^%$`\n\r\t\\*?<>]""", "_", n)
    checks[f"{tag}: materials"] = all(
        set(file.meshes[m]["materials"]) == {named(s.material.name) for o in its for s in o.material_slots if not invisible(
            s.material) and any(p.material_index == s.slot_index for p in o.data.polygons)} for m, its in parts.items())
    checks[f"{tag}: report"] = [m["name"] for m in r["meshes"]] == list(file.meshes) and all(
        m["triangles"] == sum(len(f) - 2 for f in file.meshes[m["name"]]["faces"]) and
        set(m["shapes"]) == set(file.meshes[m["name"]]["shapes"]) for m in r["meshes"])

    rows = [s.to_dict() for s in rig["dbb_sliders"]]
    names = list(importer.arkit_layer(rig)["names"])
    zero = {**{s["prop"]: 0.0 for s in rows if not s["shape"]}, **dict.fromkeys(names, 0.0)}
    errors = {}
    with Shown(rig, objs) as shown:
        shown.rest(zero)
        rest, rest_bones = shown.verts(to), bone_matrices(rig, own, to)
        resting = key_values(data, parts)
        got = {m: file.skinned(m, file.placed()) for m in file.meshes}
        checks[f"{tag}: vertices"] = all(len(got[m]) == len(where[m]) for m in parts)
        if not checks[f"{tag}: vertices"]:
            info[f"{tag}: vertices"] = {m: (len(got[m]), len(where[m])) for m in parts}
            return r, file, data
        errors["rest"] = max(off(got[m], pick(rest, where[m])) for m in parts)
        bound = max(off(bind, file.placed()[bone]) for m in file.meshes.values() for bone, _i, _w, bind in m["skin"])
        checks[f"{tag}: bound at rest"] = bound < TOL_CM

        # what each ARKit name moves; the shape keys there are
        shapes, moves = {m: set() for m in parts}, {n: {} for n in names}
        for n in names:
            shown.rest({**zero, n: 1.0})
            now = shown.verts(to)
            for m in parts:
                moved = pick(now, where[m]) - pick(rest, where[m])
                if np.abs(moved).max() > 1e-3:
                    shapes[m].add(n)
                    moves[n][m] = moved
                    if n in file.meshes[m]["shapes"]:
                        errors[n] = max(errors.get(n, 0.0),
                                        off(file.skinned(m, file.placed(), {n: 1.0}) - got[m], moved))
        for s in data["shapes"]:
            shapes[s["mesh"]].add(s["shape"])
        checks[f"{tag}: shape keys"] = all(shapes[m] == set(file.meshes[m]["shapes"]) for m in parts)
        if not checks[f"{tag}: shape keys"]:
            info[f"{tag}: shape keys"] = {m: [sorted(shapes[m]), sorted(file.meshes[m]["shapes"])] for m in parts}

        # poses: the bones carry the skin as the figure's do, the JSON file gives the correctives
        shown.blend_as_engines()
        frames = {n: np.array(rig.matrix_world @ rig.data.bones[n].matrix_local) for n in own}
        to_np = np.array(to)
        even = {m: alike(file, m, {n: rest_bones[n] @ np.linalg.inv(to_np @ frames[n]) for n in own}) for m in parts}
        info[f"{tag}: vertices between bones a shape moves apart"] = {m: int((~e).sum()) for m, e in even.items()}
        worst = {"between": 0.0, "poses": 0.0, "values": 0.0, "without the correctives": 0.0, "without start": 0.0}
        for i in range(POSES):
            shown.rest(zero)
            poser(i)
            shown.update()
            now = shown.verts(to)
            placed = carried(file, rest_bones, bone_matrices(rig, own, to))
            turned = bone_turns(file, placed)
            values = corrective_values(data, turned)
            for (o, key), live in key_values(data, parts).items():
                mesh = next(m for m, its in parts.items() if any(x.name == o for x in its))
                worst["values"] = max(worst["values"], abs(live - resting[o, key] - values[mesh, key]))
            for how, its in (("poses", values), ("without the correctives", {}),
                             ("without start", corrective_values(data, turned, starts=False))):
                for m in parts:
                    weights = {s: v for (mesh, s), v in its.items() if mesh == m}
                    got, want = file.skinned(m, placed, weights), pick(now, where[m])
                    worst[how] = max(worst[how], off(got, want, even[m]))
                    if how == "poses" and not even[m].all():
                        worst["between"] = max(worst["between"], off(got, want, ~even[m]))
        errors["poses"] = worst["poses"]
        info[f"{tag}: poses"] = worst
        checks[f"{tag}: correctives count"] = bool(data["shapes"]) and worst["without the correctives"] > NEGATIVE_CM
        checks[f"{tag}: values"] = worst["values"] < VALUE_TOL
    info[f"{tag}: errors, cm"] = {k: round(v, 6) for k, v in errors.items()}
    checks[f"{tag}: as the figure"] = max(errors.values()) < TOL_CM
    check_read_back(tag, path, {m: pick(rest, where[m]) for m in parts}, moves, checks, info)
    return r, file, data


def check_animation(engine, importer, rig, parts, target, folder, checks, info):
    tag = f"{rig.name} {target} animation"
    others = {s["prop"]: rig[s["prop"]] for s in rig["dbb_sliders"] if not s["shape"]}
    for n in others:  # in the file as the bones they turn, without their shapes
        rig[n] = 0.0
    try:
        _check_animation(engine, importer, rig, parts, target, folder, checks, info, tag)
    finally:
        for n, v in others.items():
            rig[n] = v
        rig.update_tag()
        bpy.context.view_layer.update()


def _check_animation(engine, importer, rig, parts, target, folder, checks, info, tag):
    path = os.path.join(folder, f"{target} moves.fbx")
    before = snapshot(bpy.context)
    r = engine.export(bpy.context, rig, path, target, animation=True)
    differs = changed(before, snapshot(bpy.context))
    checks[f"{tag}: scene unchanged"] = not differs
    if differs:
        info[f"{tag}: changed"] = differs[:8]
    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    file = File(path, fps)
    first, last = scene.frame_start, scene.frame_end
    checks[f"{tag}: one take, every frame"] = len(file.takes) == 1 and r["frames"] == last - first + 1 and all(
        len(c) == r["frames"] for c in file.curves.values() if len(c) > 1)
    still = File(os.path.join(folder, f"{target.title()} Figure.fbx"))
    checks[f"{tag}: at rest without the take"] = file.nodes.keys() == still.nodes.keys() and max(
        off(file.rest[n], still.rest[n]) for n in still.nodes) < TOL_CM
    checks[f"{tag}: root's turn"] = off(file.rest["root"], still.rest["root"]) < 1e-6
    checks[f"{tag}: something moves"] = any(len(set(c.values())) > 1 for (n, *_), c in file.curves.items() if n in file.bones)
    objs = [o for its in parts.values() for o in its]
    where = {m: expected(its, importer) for m, its in parts.items()}
    names = set(importer.arkit_layer(rig)["names"])
    # a name is a straight move in the file and turns bones on the figure: its values are compared, the figure without
    curves = [fc for fc in importer_curves(rig) if fc.data_path in {importer.prop_path(n) for n in names}]
    keyed = {n: fc for n in names for fc in curves if fc.data_path == importer.prop_path(n)}
    checks[f"{tag}: names keyed"] = bool(keyed) == bool(names)  # a figure that came without expressions has none
    kept, at = {n: rig[n] for n in names}, scene.frame_current
    worst, drift, shift = 0.0, 0.0, min(min(c) for c in file.curves.values()) - first
    try:
        for fc in curves:
            fc.mute = True
            fc.id_data.update_tag()  # else Blender goes on with the curve it copied
        for n in names:
            rig[n] = 0.0
        rig.update_tag()
        with Shown(rig, objs, still=False) as shown:
            shown.blend_as_engines()
            start = None
            for f in range(first, last + 1):
                scene.frame_set(f)
                start = start or to_file(rig)
                now = shown.verts(start)
                locals_, weights = file.frame(f + shift)
                for m in parts:
                    for n in names & set(weights[m]):
                        value = keyed[n].evaluate(f) if n in keyed else kept[n]
                        drift = max(drift, abs(weights[m].pop(n) - value))
                    worst = max(worst, off(file.skinned(m, file.placed(locals_), weights[m]), pick(now, where[m])))
    finally:
        for fc in curves:
            fc.mute = False
            fc.id_data.update_tag()
        for n, v in kept.items():
            rig[n] = v
        scene.frame_set(at)
    info[f"{tag}: error, cm"] = worst
    checks[f"{tag}: as the figure"], checks[f"{tag}: names"] = worst < 5 * TOL_CM, drift < VALUE_TOL


def importer_curves(rig):
    from bpy_extras import anim_utils
    ad = rig.animation_data
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot) if ad and ad.action else None
    return list(bag.fcurves) if bag else []
