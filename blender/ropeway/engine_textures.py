# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The materials of a figure as pictures for a game engine (root plan item 115, spec/ENGINE.md "The pictures").

An engine cannot read what an imported material is made of: layers of gloss, tiled detail, a body spread over several UV
tiles. Cycles paints what each surface shows into one set of pictures: base colour with the opacity, normal, and a mask
with roughness and metal in the channels the engine takes them from. Materials that lie side by side on one UV tile share a
set. Copies are painted, in a scene of their own; the user's materials and pictures stay as they are.
"""

import collections
import json
import math
import os

import bpy
import numpy as np

from . import sculpts, shading
from .dbb_format import engine
from .language import some

SIZES = (2048, 4096)
PLAIN = 8  # pixels across a picture of one value
SEVERAL = 512  # ... and of a few values side by side
PIXELS = 4096 * 4096  # painted at once at most: Blender needs some 50 bytes for each meanwhile
UV_MAPS = 8  # Blender's limit on a mesh
PAINT, DRAWN = "Ropeway paint", "Ropeway drawn"  # the UV map painted in, and the one the figure's materials read
FOLDER = "Textures"  # beside the file: Unity looks for a model's pictures in a folder of this name only
OPAQUE, CUTOUT, BLEND = range(3)
OPACITY = ("opaque", "cutout", "blend")
NAMES = {"UNITY": {"color": "BaseMap", "mask": "MaskMap", "normal": "Normal"},
         "UNREAL": {"color": "BaseColor", "mask": "ORM", "normal": "Normal"}}
MASK = {"UNITY": {"r": "metallic", "g": "occlusion (1)", "b": "detail (1)", "a": "smoothness"},
        "UNREAL": {"r": "occlusion (1)", "g": "roughness", "b": "metallic"}}
GREEN = {"UNITY": "POS_Y", "UNREAL": "NEG_Y"}
NAME_BYTES = 255  # Blender's limit on a material's name
UV_READERS = {"ShaderNodeUVMap", "ShaderNodeNormalMap", "ShaderNodeTangent"}
# What a picture does not have as Blender shows it: the painted mesh has UV maps only and other bounds, and a picture has no
# side one looks from. Textures of the second kind read Generated when nothing is linked to them.
MISREAD = {"ShaderNodeVertexColor", "ShaderNodeAttribute", "ShaderNodeFresnel", "ShaderNodeLayerWeight"}
GENERATED = {"ShaderNodeTexNoise", "ShaderNodeTexVoronoi", "ShaderNodeTexWave", "ShaderNodeTexMagic", "ShaderNodeTexGradient",
             "ShaderNodeTexChecker", "ShaderNodeTexBrick", "ShaderNodeTexGabor"}
COORDINATES = {"Generated", "Object", "Camera", "Window", "Reflection"}

# What a surface shows; each a value or a socket of its node tree. `normal`: None for the mesh's own. `gloss`: whether it is
# a layer of gloss alone (True), a base without any (False) or both (None). `glass`: what is behind it shines through.
Look = collections.namedtuple("Look", "color roughness metallic opacity normal gloss glass glows")
HOLE = Look((1.0, 1.0, 1.0), 1.0, 0.0, 0.0, None, False, False, False)


class EngineError(ValueError):
    pass


class Unpaintable(Exception):
    pass


# ------------------------------------------------------------------ the files

def _try(what, *paths):
    try:
        what(*paths)
    except OSError:
        pass


class Files:
    """The files of an export. Each is written beside its place under a name that ends in .tmp, which Unity does not import;
    `keep` gives all of them their places, `remove` takes away what is left."""

    def __init__(self):
        self.parts, self.folders = [], []

    def folder(self, path):
        """Make the folder `path` if there is none; `remove` takes it away again when nothing is in it"""
        if not os.path.isdir(path):
            try:
                os.makedirs(path)
            except OSError as e:
                raise EngineError(f"{path} cannot be written: {e.strerror}") from None
            self.folders.append(path)

    def part(self, path):
        """Where to write what goes to `path`"""
        self.parts.append((f"{path}.tmp", path))
        return self.parts[-1][0]

    def write_json(self, path, data, **how):
        try:
            with open(self.part(path), "w", encoding="utf-8", newline="\n") as f:
                json.dump(data, f, indent=1, **how)
        except OSError as e:
            raise EngineError(f"{path} cannot be written: {e.strerror}") from None

    def keep(self):
        """All take the places of those that were there, or, when one cannot, none does"""
        done = []
        try:
            for part, path in self.parts:
                old = f"{path}.old.tmp" if os.path.exists(path) else None
                if old is not None:
                    os.replace(path, old)
                done.append((path, old))
                os.replace(part, path)
        except OSError as e:
            for to, old in reversed(done):
                _try(os.remove, to) if old is None else _try(os.replace, old, to)
            raise EngineError(f"{path} cannot be written: {e.strerror}") from None
        for _path, old in done:
            if old is not None:
                _try(os.remove, old)

    def remove(self):
        for part, _path in self.parts:
            _try(os.remove, part)
        for folder in self.folders:
            _try(os.rmdir, folder)


def _same(path):
    """The path `path` as every other way to write it"""
    return os.path.normcase(os.path.normpath(path))


def companion(path):
    """Where the JSON file on the pictures of the FBX file `path` goes"""
    return os.path.splitext(path)[0] + ".materials.json"


class Earlier:
    """The pictures that earlier exports into the folder of the FBX file `path` wrote, as their .materials.json files list
    them: `own`, those of the export this one replaces (None: there is none), and `others`, those of all the other files,
    in small letters; `unread`: what cannot be read of it, which may list any"""

    def __init__(self, path):
        self.companion, self.own, self.others, self.unread = companion(path), None, set(), []
        folder = os.path.dirname(path)
        try:
            names = os.listdir(folder)
        except OSError:
            names = []
            self.unread.append(os.path.basename(folder))
        for name in names:
            if not name.lower().endswith(".materials.json"):
                continue
            file = os.path.join(folder, name)
            try:
                with open(file, encoding="utf-8") as f:
                    listed = engine.listed_pictures(f.read())
            except (OSError, ValueError):
                self.unread.append(name)
                continue
            if _same(file) == _same(self.companion):
                self.own = listed
            else:
                self.others.update(n.lower() for n in listed or ())

    def clear(self, files):
        """Delete what the replaced export wrote and this one, whose Files are `files`, did not: (the names, whether it left
        some because of `unread`). What another file lists stays, and what a picture in Blender shows."""
        kept = {_same(path) for _part, path in files.parts} | {_same(_file(i)) for i in bpy.data.images}
        folder, gone = os.path.join(os.path.dirname(self.companion), FOLDER), []
        old = [os.path.join(folder, n) for n in dict.fromkeys(self.own or ()) if n.lower() not in self.others]
        old = [path for path in [*old, self.companion] if _same(path) not in kept and os.path.isfile(path)]
        if self.unread:
            mine = os.path.normcase(os.path.basename(self.companion)) in map(os.path.normcase, self.unread)
            return [], mine or self.own is not None and bool(old)
        for path in old if self.own is not None else ():
            try:
                os.remove(path)
            except OSError:
                continue
            gone.append(os.path.basename(path))
        return gone, False


def _file(image):
    """The file `image` is read from (the first of one for each UV tile), whether it is there or not"""
    path = bpy.path.abspath(image.filepath, library=image.library)
    if image.source == "TILED":
        path = path.replace("<UDIM>", str(image.tiles[0].number))
    return path


def _link(socket):
    return next((link for link in socket.links if not link.is_muted), None) if socket.is_linked else None


def _fixed(v):
    return isinstance(v, (float, tuple))


# ------------------------------------------------------------------ what a material shows

def _output(tree):
    """The node of `tree` Cycles takes the surface from"""
    outputs = [n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial" and n.target in {"ALL", "CYCLES"}]
    return next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)


def _reached(mat):
    """{node: the names of its outputs that are read} of the nodes the surface of `mat` is made of, in groups too"""
    out = _output(mat.node_tree) if mat is not None and mat.node_tree is not None else None
    found, seen = {}, set()
    waiting = [(out.inputs["Surface"], ())] if out is not None else []  # (an input, the groups it is in)
    while waiting:
        socket, groups = waiting.pop()
        link = _link(socket)
        if link is None:
            continue
        node, source = link.from_node, link.from_socket
        if (groups, node, source.identifier) in seen:
            continue
        seen.add((groups, node, source.identifier))
        if node.mute:
            waiting += [(x.from_socket, groups) for x in node.internal_links if x.to_socket == source]
        elif node.bl_idname == "ShaderNodeGroup":
            inside = node.node_tree.nodes if node.node_tree is not None else ()
            waiting += [(s, (*groups, node)) for n in inside if n.bl_idname == "NodeGroupOutput" and n.is_active_output
                        for s in n.inputs if s.identifier == source.identifier]
        elif node.bl_idname == "NodeGroupInput":
            waiting += [(s, groups[:-1]) for g in groups[-1:] for s in g.inputs if s.identifier == source.identifier]
        else:
            found.setdefault(node, set()).add(source.name)
            waiting += [(s, groups) for s in node.inputs if s.enabled]
    return found


def _misread(mat):
    """What the surface of `mat` is made of that a picture does not have as Blender shows it"""
    out = set()
    for n, read in _reached(mat).items():
        if n.bl_idname in MISREAD:
            out.add(n.bl_label)
        elif n.bl_idname == "ShaderNodeTexCoord":
            out |= read & COORDINATES
        elif n.bl_idname in GENERATED and n.inputs["Vector"].enabled and _link(n.inputs["Vector"]) is None:
            out.add("Generated")
    return sorted(out)


class _Reader(shading.Builder):
    """What the surface of `mat`, a copy, shows (`look`), and the nodes that show it to the painter"""

    def __init__(self, mat):
        super().__init__(mat, None, {}, "", ())
        self.y = -4000
        self.out = _output(self.nt)
        if self.out is None:
            raise Unpaintable(bpy.types.ShaderNodeOutputMaterial.bl_rna.name)
        self.look = self.surface(self.out.inputs["Surface"])
        for link in list(self.out.inputs["Displacement"].links):
            self.nt.links.remove(link)
        self.emission = self.node("ShaderNodeEmission", 0)
        self.bare = self.node("ShaderNodeBsdfDiffuse", 0)
        self.picture = self.node("ShaderNodeTexImage", 0)
        self.nt.nodes.active = self.picture

    # -- values: a number, a tuple or a socket

    @staticmethod
    def value(socket):
        link = _link(socket)
        if link is not None:
            return link.from_socket
        v = socket.default_value
        return float(v) if isinstance(v, (float, int)) else tuple(v)[:3]

    def times(self, a, b):
        for x, y in ((a, b), (b, a)):
            if x == 1.0:
                return y
            if x == 0.0:
                return 0.0
        return a * b if _fixed(a) and _fixed(b) else self._mul(a, b, False)

    def rest_of(self, a):
        """1 - a"""
        if _fixed(a):
            return 1.0 - a
        n = self.node("ShaderNodeMath", 2)
        n.operation = "SUBTRACT"
        n.inputs[0].default_value = 1.0
        self.link(a, n.inputs[1])
        return n.outputs[0]

    def mix(self, a, b, fac, colour=False):
        if a == b or fac == 0.0:
            return a
        if fac == 1.0:
            return b
        if _fixed(a) and _fixed(b) and _fixed(fac):
            return tuple(x + (y - x) * fac for x, y in zip(a, b)) if colour else a + (b - a) * fac
        n = self.node("ShaderNodeMix", 2)
        n.data_type, kind = ("RGBA", "RGBA") if colour else ("FLOAT", "VALUE")
        for name, type_, v in (("Factor", "VALUE", fac), ("A", kind, a), ("B", kind, b)):
            self.set_or_link(shading._find_input(n, name, type_), v)
        return shading._find_output(n, kind)

    # -- surfaces

    def surface(self, socket):
        link = _link(socket)
        if link is None:
            return HOLE._replace(color=(0.0, 0.0, 0.0), opacity=1.0)
        node = link.from_node
        kind = node.bl_idname

        def of(name):
            return self.value(node.inputs[name])

        def normal():
            into = _link(node.inputs["Normal"])
            return into.from_socket if into is not None else None

        if kind == "NodeReroute":
            return self.surface(node.inputs[0])
        if kind == "ShaderNodeBsdfPrincipled":
            if of("Alpha") == 0.0:
                return HOLE
            through = of("Transmission Weight")
            glows = of("Emission Strength") != 0.0 and of("Emission Color") != (0.0, 0.0, 0.0)
            return Look(of("Base Color"), of("Roughness"), of("Metallic"), self.times(of("Alpha"), self.rest_of(through)),
                        normal(), None, through != 0.0, glows)
        if kind in {"ShaderNodeBsdfDiffuse", "ShaderNodeBsdfTranslucent", "ShaderNodeSubsurfaceScattering"}:
            return Look(of("Color"), 1.0, 0.0, 1.0, normal(), False, False, False)
        if kind == "ShaderNodeBsdfAnisotropic":
            return Look(of("Color"), of("Roughness"), 1.0, 1.0, normal(), True, False, False)
        if kind in {"ShaderNodeBsdfGlass", "ShaderNodeBsdfRefraction"}:
            return Look(of("Color"), of("Roughness"), 0.0, 0.0, normal(), None, True, False)
        if kind == "ShaderNodeBsdfTransparent":
            return HOLE
        if kind == "ShaderNodeEmission":
            return Look(of("Color"), 1.0, 0.0, 1.0, None, False, False, True)
        if kind == "ShaderNodeMixShader":
            return self.layered(self.surface(node.inputs[1]), self.surface(node.inputs[2]), of("Fac"))
        if kind == "ShaderNodeAddShader":
            return self.added(self.surface(node.inputs[0]), self.surface(node.inputs[1]))
        raise Unpaintable(node.label or node.name)

    def layered(self, a, b, fac):
        """`b` over `a` by `fac`"""
        if fac == 0.0:
            return a
        if fac == 1.0:
            return b
        shared = {"opacity": self.mix(a.opacity, b.opacity, fac), "glass": a.glass or b.glass, "glows": a.glows or b.glows}
        if a.opacity == 0.0 or b.opacity == 0.0:  # only one of them has anything to show
            return (b if a.opacity == 0.0 else a)._replace(**shared)
        for base, layer, by in ((a, b, fac), (b, a, self.rest_of(fac))):
            if layer.gloss and not base.gloss:  # an engine's surface has one gloss: a base without any takes the layer's
                rough = layer.roughness if base.gloss is False else self.mix(base.roughness, layer.roughness, by)
                return base._replace(roughness=rough, gloss=None, **shared)
        return Look(self.mix(a.color, b.color, fac, True), self.mix(a.roughness, b.roughness, fac),
                    self.mix(a.metallic, b.metallic, fac), normal=a.normal if a.normal is not None else b.normal,
                    gloss=a.gloss if a.gloss == b.gloss else None, **shared)

    @staticmethod
    def added(a, b):
        """Both at once: a glow on a surface, or gloss on what one looks through"""
        shared = {"glass": a.glass or b.glass, "glows": a.glows or b.glows}
        for x, y in ((a, b), (b, a)):
            if x is HOLE:
                return y._replace(**dict(shared, opacity=0.0, glass=True))
            if x.glows and not y.glows:
                return y._replace(**shared)
            if x.gloss and not y.gloss:
                return y._replace(roughness=x.roughness, gloss=None, **shared)
        return a._replace(**shared)

    @property
    def kind(self):
        if _fixed(self.look.opacity):
            return OPAQUE if self.look.opacity > 0.999 else BLEND
        return BLEND if self.look.glass else CUTOUT

    # -- for the painter

    def show(self, what, image):
        """Have the surface shine in its colour ("color"), or in its opacity, roughness and metal as red, green and blue
        ("mask"), or stand bare with its normal ("normal"), and paint that into `image`"""
        look, shown = self.look, self.emission
        if what == "normal":
            shown = self.bare
            if look.normal is not None:
                self.link(look.normal, shown.inputs["Normal"])
        elif what == "color":
            self.set_or_link(shown.inputs["Color"], look.color)
        else:
            n = self.node("ShaderNodeCombineColor", 1)
            for i, v in enumerate((look.opacity, look.roughness, look.metallic)):
                self.set_or_link(n.inputs[i], v)
            self.link(n.outputs[0], shown.inputs["Color"])
        self.link(shown.outputs[0], self.out.inputs["Surface"])
        self.picture.image = image


def _nodes(tree, seen=None):
    """The nodes of `tree` and of the groups in it"""
    seen = set() if seen is None else seen
    if tree is None or tree in seen:
        return
    seen.add(tree)
    for n in tree.nodes:
        yield n
        if n.bl_idname == "ShaderNodeGroup":
            yield from _nodes(n.node_tree, seen)


def _size(image):
    """Its width and height; one Blender has not loaded is not kept in memory for it"""
    loaded = image.has_data
    size = tuple(image.size)
    if not loaded and not image.is_dirty and image.packed_file is None:
        image.buffers_free()
    return size


def _area(size):
    return size[0] * size[1]


def largest(materials):
    """(width, height) of the largest picture the node trees of `materials` read"""
    images = {n.image for m in materials if m is not None for n in _nodes(m.node_tree)
              if n.bl_idname == "ShaderNodeTexImage" and n.image is not None}
    return max((_size(i) for i in images), key=_area, default=(0, 0))


def lost_pictures(materials):
    """The names of the pictures the surfaces of `materials` read: (those whose file is gone, those that Blender has all the
    same: in the .blend file, or in memory only)"""
    images = {n.image for m in materials for n in _reached(m) if n.bl_idname == "ShaderNodeTexImage" and n.image is not None}
    gone = {i for i in images if not _area(_size(i))}
    return sorted(i.name for i in gone), sorted(i.name for i in images - gone if not os.path.isfile(_file(i)))


def _moves(mat):
    """Whether a driver or an animation changes a node of `mat`"""
    trees = {mat.node_tree, *(n.node_tree for n in _nodes(mat.node_tree) if n.bl_idname == "ShaderNodeGroup")} - {None}
    found = [t.animation_data for t in trees if t.animation_data is not None]
    return any(ad.action is not None or len(ad.drivers) or len(ad.nla_tracks) for ad in found)


def unseen(materials):
    """Those of `materials` that show nothing: their opacity is 0 whatever the place and the frame, and they are no glass"""
    out = set()
    for mat in set(materials) - {None}:
        if mat.node_tree is None or _moves(mat):
            continue
        copy = mat.copy()
        try:
            look = _Reader(copy).look
            if look.opacity == 0.0 and not look.glass:
                out.add(mat)
        except Unpaintable:
            pass
        finally:
            bpy.data.materials.remove(copy)
    return out


def _detail(mat, limit):
    """(how many pixels across a UV tile the finest picture of `mat` has, whether every tile shows the same: its patterns fit
    one a whole number of times, and no picture has another for each)"""
    finest, whole = 0, True
    for n in _nodes(mat.node_tree):
        if n.bl_idname == "ShaderNodeTexImage" and n.image is not None:
            whole = whole and n.image.source != "TILED"
            into, times = _link(n.inputs["Vector"]), 1.0
            if into is not None and into.from_node.bl_idname == "ShaderNodeMapping":
                scale = into.from_node.inputs["Scale"].default_value
                times = max(abs(scale[0]), abs(scale[1]))
                whole = whole and all(abs(x - round(x)) < 1e-4 for x in scale[:2])
            finest = max(finest, max(_size(n.image)) * times)
        elif n.bl_idname.startswith("ShaderNodeTex") and n.bl_idname not in {"ShaderNodeTexCoord", "ShaderNodeTexImage"}:
            finest = max(finest, limit)
    return finest, whole


# ------------------------------------------------------------------ painting

def _corners(sizes, faces):
    """The corners of `faces`, in order, of a mesh whose faces have `sizes` corners"""
    starts, counts = np.cumsum(sizes) - sizes, sizes[faces]
    return np.repeat(starts[faces] - (np.cumsum(counts) - counts), counts) + np.arange(counts.sum())


def _uv_areas(uv, sizes, slots, count):
    """The area in the UV map of the faces of each material"""
    starts = np.cumsum(sizes) - sizes
    follows = np.arange(1, len(uv) + 1)
    follows[starts + sizes - 1] = starts
    uv = uv.astype(np.float64)
    cross = uv[:, 0] * uv[follows, 1] - uv[follows, 0] * uv[:, 1]
    return np.bincount(slots, weights=np.abs(np.add.reduceat(cross, starts)) / 2.0, minlength=count)


def _encoded(colour):
    """A colour as a picture holds it (sRGB)"""
    c = np.clip(np.array(colour, dtype=np.float32), 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1.0 / 2.4) - 0.055)


def _pixels(image):
    p = np.empty(4 * image.size[0] * image.size[1], dtype=np.float32)
    image.pixels.foreach_get(p)
    return p.reshape(-1, 4)


class _Set:
    """The pictures of the materials `slots` of a mesh, largest first; `looks`: what each shows"""

    def __init__(self, slots, readers, details, limit):
        self.slots, self.kind = slots, readers[slots[0]].kind
        looks = [readers[m].look for m in slots]

        def one(*fields):
            values = [tuple(getattr(look, f) for f in fields) for look in looks]
            return values[0] if all(map(_fixed, values[0])) and values.count(values[0]) == len(values) else None

        self.color, self.opacity, self.mask = one("color"), one("opacity"), one("roughness", "metallic")  # None: painted
        self.bare = all(look.normal is None for look in looks)
        detail = max([SEVERAL, *(details[m] for m in slots)])
        self.size = min(limit, 1 << math.ceil(math.log2(detail) - 1e-6))
        self.samples = min(16, math.ceil(detail / self.size - 1e-6) ** 2)
        self.files = {}

    def painted(self, what):
        if what == "normal":
            return not self.bare
        return self.color is None if what == "color" else self.mask is None or self.opacity is None


class Materials:
    """The materials of a file, each under a name no other has: `copies` (engine._Copies) holds them and takes them away
    again"""

    def __init__(self, copies, target):
        self.copies, self.target = copies, target
        self.called, self.kept = set(), {}  # the names of the file's materials; {a material that is not painted: its copy}

    def free_material(self, name):
        """What the file calls one more material of the name `name`. Unreal has `_` for a dot, and takes two materials whose
        names are then the same for one or, as 5.9 does, gives the second a name of its own making."""
        n = 1
        while True:
            out = engine.name_in_file(name, n, self.target == "UNREAL", NAME_BYTES)
            if out.replace(".", "_").lower() not in self.called:
                self.called.add(out.replace(".", "_").lower())
                return out
            n += 1

    def unpainted(self, mat, name):
        """What the file has for the user's material `mat`, whose name is `name`, where it is not painted: a copy, as the
        name may be that of another one of the file by now"""
        if mat is not None and mat not in self.kept:
            copy = self.kept[mat] = mat.copy()
            self.copies.data.append((bpy.data.materials, copy))
            copy.name = self.copies.named(bpy.data.materials, self.free_material(name))
        return self.kept.get(mat)


class Painter(Materials):
    """Paints the materials of the meshes of a file. `files`: the Files the pictures go to; `others`: the pictures of other
    exports in the folder (Earlier). `remove` takes away what it needed."""

    def __init__(self, copies, files, target, size, path, others):
        super().__init__(copies, target)
        self.files, self.limit, self.path = files, size, path
        self.others = others
        self.stem = os.path.splitext(os.path.basename(path))[0]
        self.folder = os.path.join(os.path.dirname(path), FOLDER)
        self.records, self.taken, self.data = [], set(), []
        self.largest = (0, 0)
        self.unread, self.unplaced, self.stepped, self.glowing, self.misread = [], [], [], [], {}
        files.folder(self.folder)
        self.scene = bpy.data.scenes.new("Ropeway paint")
        try:
            self.scene.render.engine = "CYCLES"
        except TypeError:
            self.remove()
            raise EngineError("Blender's Cycles add-on is off: turn on Render: Cycles Render Engine in the preferences") from None
        self.scene.cycles.device = "CPU"
        self.scene.cycles.use_adaptive_sampling = self.scene.cycles.use_denoising = False

    def new(self, collection, *args, **kwargs):
        data = collection.new(*args, **kwargs)
        self.data.append((collection, data))
        return data

    def free(self, since=0):
        while len(self.data) > since:
            collection, data = self.data.pop()
            collection.remove(data)

    # -- a mesh of the file

    def paint(self, name, joined, points):
        """Paint the materials of `joined` (engine._Joined), whose vertices are at `points` in metres, and give it the new
        ones and the UVs they are laid out in"""
        count, was = len(joined.materials), joined.materials
        names = [self.copies.name_of(mat) if mat is not None else None for mat in was]
        sizes, slots = joined.sizes.astype(np.int64), joined.slots.astype(np.int64)
        areas, faces = _uv_areas(joined.uv, sizes, slots, count), np.bincount(slots, minlength=count)
        readers, uv_names = {}, []
        for m, mat in enumerate(was):
            if mat is None or mat.node_tree is None:
                continue
            if areas[m] < 1e-9:
                self.unplaced.append(names[m])
                continue
            copy = mat.copy()
            self.data.append((bpy.data.materials, copy))
            read = sorted({n.uv_map for n in _nodes(mat.node_tree) if n.bl_idname in UV_READERS and n.uv_map} - set(uv_names))
            try:
                if len(uv_names) + len(read) > UV_MAPS - 2:
                    raise Unpaintable(read[-1])
                readers[m] = _Reader(copy)
                uv_names += read
            except Unpaintable as e:
                self.unread.append(f"{names[m]} ({e})")
                continue
            unlike = _misread(mat)
            if unlike:
                self.misread[names[m]] = f"{names[m]} ({', '.join(unlike)})"
        if not readers:
            self.free()
            joined.materials = [self.unpainted(mat, name) for mat, name in zip(was, names)]
            return
        tiles = engine.tiles(joined.uv.astype(np.float32).ravel(), sizes.astype(np.uint32), slots.astype(np.uint32),
                             [readers[m].kind if m in readers else 3 + m for m in range(count)])
        details = {}
        for m, r in readers.items():
            details[m], whole = _detail(was[m], self.limit)
            if (tiles["repeats"][m] or tiles["several"][m]) and not whole:
                self.stepped.append(names[m])
            if r.look.glows:
                self.glowing.append(names[m])
        shared = {}
        for m in sorted(readers, key=lambda m: -faces[m]):
            shared.setdefault(tiles["pictures"][m], []).append(m)
        sets = [_Set(its, readers, details, self.limit) for its in shared.values()]
        for s in sets:
            s.name = self.free_name(names[s.slots[0]])
        o = self.mesh(name, joined, points, tiles, uv_names)
        self.run(o, readers, sets)
        self.free()

        rest = [m for m in range(count) if m not in readers]
        to = np.zeros(count, dtype=joined.slots.dtype)
        for i, its in enumerate([*(s.slots for s in sets), *([m] for m in rest)]):
            to[its] = i
        joined.materials = [*(self.material(name, s, names) for s in sets), *(self.unpainted(was[m], names[m]) for m in rest)]
        joined.slots = to[slots]
        joined.uv = np.asarray(tiles["uv"], dtype=np.float32).reshape(-1, 2)

    def mesh(self, name, joined, points, tiles, uv_names):
        """The mesh that is painted: a face lies in PAINT once for each tile it reaches into"""
        faces = np.asarray(tiles["faces"], dtype=np.int64)
        moves = np.asarray(tiles["moves"], dtype=np.float32).reshape(-1, 2)
        corners, sizes = _corners(joined.sizes.astype(np.int64), faces), joined.sizes.astype(np.int64)[faces]
        me = self.new(bpy.data.meshes, name)
        me.vertices.add(len(points))
        me.vertices.foreach_set("co", points.astype(np.float32).ravel())
        me.loops.add(len(corners))
        me.loops.foreach_set("vertex_index", joined.corners[corners].astype(np.int32))
        me.polygons.add(len(faces))
        me.polygons.foreach_set("loop_start", (np.cumsum(sizes) - sizes).astype(np.int32))
        me.update(calc_edges=True)
        me.polygons.foreach_set("use_smooth", joined.smooth[faces])
        for _ in joined.materials:
            me.materials.append(None)
        me.polygons.foreach_set("material_index", joined.slots[faces].astype(np.int32))
        joined.mark_sharp(me)
        uv = np.asarray(tiles["uv"], dtype=np.float32).reshape(-1, 2)[corners] + np.repeat(moves, sizes, axis=0)
        for layer, at in ((PAINT, uv), (DRAWN, joined.uv[corners]), *((n, joined.uv_map(n)[corners]) for n in uv_names)):
            me.uv_layers.new(name=layer, do_init=False).uv.foreach_set("vector", at.ravel())
        # The pixels are painted where the operator is told to (PAINT). Blender takes the directions of a normal from the
        # active map, and whatever names no map, in a group too, reads the one that is rendered.
        me.uv_layers[PAINT].active = me.uv_layers[DRAWN].active_render = True
        o = self.new(bpy.data.objects, name, me)
        self.scene.collection.objects.link(o)
        return o

    def run(self, o, readers, sets):
        """Paint `sets` and write their pictures"""
        idle = self.new(bpy.data.materials, "Ropeway idle")  # on the faces that are not painted
        if idle.node_tree is None:
            idle.use_nodes = True
        node = idle.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = self.new(bpy.data.images, "Ropeway idle", PLAIN, PLAIN)
        idle.node_tree.nodes.active = node
        waiting = sorted(sets, key=lambda s: (s.samples, s.size))
        while waiting:
            batch, pixels = [], 0
            while waiting and (not batch or waiting[0].samples == batch[0].samples and
                               pixels + waiting[0].size ** 2 <= PIXELS):
                batch.append(waiting.pop(0))
                pixels += batch[-1].size ** 2
            since = len(self.data)
            color, mask = self.painted(o, readers, batch, "color", idle), self.painted(o, readers, batch, "mask", idle)
            for i, s in enumerate(batch):
                self.compose(s, color.get(i), mask.get(i))
            self.free(since)
            for i, image in self.painted(o, readers, batch, "normal", idle).items():
                self.write(batch[i], "normal", image)
            self.free(since)

    def painted(self, o, readers, batch, what, idle):
        """{index in `batch`: the image `what` of it is painted into}, of those that need it"""
        images = {}
        materials = [idle] * len(o.data.materials)
        for i, s in enumerate(batch):
            if s.painted(what):
                images[i] = self.new(bpy.data.images, s.name, s.size, s.size, alpha=False, is_data=what != "color")
                for m in s.slots:
                    readers[m].show(what, images[i])
                    materials[m] = readers[m].mat
        if not images:
            return images
        for m, mat in enumerate(materials):
            o.data.materials[m] = mat
        self.scene.cycles.samples = batch[0].samples
        layer = self.scene.view_layers[0]
        layer.objects.active = o
        o.select_set(True, view_layer=layer)
        kind = {"type": "EMIT"} if what != "normal" else {
            "type": "NORMAL", "normal_space": "TANGENT", "normal_r": "POS_X", "normal_g": GREEN[self.target], "normal_b": "POS_Z"}
        with bpy.context.temp_override(scene=self.scene, view_layer=layer, active_object=o, object=o, selected_objects=[o]):
            try:
                bpy.ops.object.bake(margin=max(i.size[0] for i in images.values()) // 128, margin_type="EXTEND",
                                    use_selected_to_active=False, target="IMAGE_TEXTURES", save_mode="INTERNAL", use_clear=True,
                                    uv_layer=PAINT, **kind)
            except RuntimeError as e:
                raise EngineError(f"Cycles could not paint the pictures: {str(e).strip()}") from None
        return images

    # -- the pictures

    def compose(self, s, color, painted):
        """Write the colour and the mask of the set `s`: what was painted, or its one value, in the engine's channels"""
        found = _pixels(painted) if painted is not None else None
        if color is not None and s.kind == OPAQUE:
            self.write(s, "color", color)
        else:
            size = s.size if color is not None or s.opacity is None else PLAIN
            p = np.ones((size * size, 4), dtype=np.float32)
            p[:, :3] = _pixels(color)[:, :3] if color is not None else _encoded(s.color[0])
            if s.kind != OPAQUE:
                p[:, 3] = found[:, 0] if s.opacity is None else s.opacity[0]
            self.write_pixels(s, "color", p, size, s.kind != OPAQUE)
        size = s.size if s.mask is None else PLAIN
        rough, metal = (found[:, 1], found[:, 2]) if s.mask is None else (np.full(size * size, v, np.float32) for v in s.mask)
        one = np.ones(size * size, dtype=np.float32)
        channels = (metal, one, one, 1.0 - rough) if self.target == "UNITY" else (one, rough, metal, one)
        self.write_pixels(s, "mask", np.stack(channels, axis=1), size, self.target == "UNITY")

    def write_pixels(self, s, what, pixels, size, alpha):
        since = len(self.data)
        image = self.new(bpy.data.images, s.name, size, size, alpha=alpha, is_data=what != "color")
        image.alpha_mode = "CHANNEL_PACKED"
        image.pixels.foreach_set(pixels.ravel())
        self.write(s, what, image)
        self.free(since)

    def write(self, s, what, image):
        to = os.path.join(self.folder, f"{s.name}_{NAMES[self.target][what]}.png")
        image.file_format = "PNG"
        try:
            image.save(filepath=self.files.part(to), save_copy=True)
        except RuntimeError as e:
            raise EngineError(f"{to} cannot be written: {str(e).strip()}") from None
        s.files[what] = to
        self.largest = max(self.largest, tuple(image.size), key=_area)

    def free_name(self, name):
        """A name for the files of a set that no other of this file has, nor one of another export in the folder"""
        base = sculpts.safe_name(f"{self.stem}_{name}")
        out, n = base, 2
        while out.lower() in self.taken or any(f"{out}_{x}.png".lower() in self.others for x in NAMES[self.target].values()):
            out, n = f"{base}_{n}", n + 1
        self.taken.add(out.lower())
        return out

    def unpainted(self, mat, name):
        self.largest = max(self.largest, largest([mat]), key=_area)
        return super().unpainted(mat, name)

    def material(self, mesh, s, names):
        """The new material of the set `s`, with links to its colour and normal in the file: the ones both engines follow"""
        name = self.free_material(names[s.slots[0]])
        mat = bpy.data.materials.new(self.copies.named(bpy.data.materials, name))
        self.copies.data.append((bpy.data.materials, mat))
        if mat.node_tree is None:
            mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        out, bsdf = nt.nodes.new("ShaderNodeOutputMaterial"), nt.nodes.new("ShaderNodeBsdfPrincipled")
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        for what in ("color", "normal"):
            if what in s.files:
                node = nt.nodes.new("ShaderNodeTexImage")
                node.image = bpy.data.images.new(os.path.basename(s.files[what]), 1, 1, is_data=what != "color")
                self.copies.data.append((bpy.data.images, node.image))
                node.image.source = "FILE"
                node.image.filepath_raw = s.files[what]
                socket = bsdf.inputs["Base Color"]
                if what == "normal":
                    normal = nt.nodes.new("ShaderNodeNormalMap")
                    nt.links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
                    socket = normal.inputs["Color"]
                nt.links.new(node.outputs["Color"], socket)
        if s.kind == BLEND:
            bsdf.inputs["Alpha"].default_value = s.opacity[0] if s.opacity is not None else 0.5
        if s.mask is not None:
            bsdf.inputs["Roughness"].default_value, bsdf.inputs["Metallic"].default_value = s.mask
        self.records.append({"material": name, "mesh": mesh, "of": [names[m] for m in s.slots], "opacity": OPACITY[s.kind],
                             **{what: f"{FOLDER}/{os.path.basename(f)}" for what, f in s.files.items()}})
        return mat

    # -- the end

    def warnings(self):
        texts = ((self.unread, "Not painted, as they have nodes that cannot be: {}"),
                 (self.unplaced, "Not painted, as their faces have no place in the UV map: {}"),
                 (self.stepped, "They do not look the same on every UV tile their faces lie on, which one picture cannot show, so "
                                "parts of them are wrong: {}"),
                 (self.glowing, "Their glow is not in the pictures: {}"),
                 (self.misread.values(), "Painted, but not as Blender shows them, for they read what no picture has: {}"))
        return [text.format(some(names)) for names, text in texts if names]

    def write_companion(self):
        self.files.write_json(companion(self.path), {
            "format": "ropeway-engine-materials", "version": 1, "fbx": os.path.basename(self.path),
            "engine": self.target.lower(), "mask": MASK[self.target],
            "normal": "green up" if GREEN[self.target] == "POS_Y" else "green down", "materials": self.records},
            ensure_ascii=False)

    def remove(self):
        self.free()
        bpy.data.scenes.remove(self.scene)
