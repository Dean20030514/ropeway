# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 115, on a generated figure: the pictures for Unity and Unreal (engine_textures.py, spec/ENGINE.md).

Run: cargo xtask blender-run --version all tests/blender/test_engine_textures_synth.py
No Daz content involved. The faces of the cube figure get squares of the UV map and materials made here, each with one
thing an import has or a user may add; the PNG files are read by this file's own reader and compared, in 8-bit steps, with
values worked out by hand:
  - a picture's pixels, a body part on another UV tile, a second material on the same tile, which shares its pictures;
  - roughness, metal and opacity in the channels of each engine, and green up or down in the normals;
  - what is cut out by a picture, and what one looks through; two layers of gloss; a hair card's layers;
  - a pattern that repeats over faces larger than a UV tile;
  - a second UV map, and a tangent space of its own; what cannot be painted keeps its material and is named.
The scene stays as it was, also when it fails; pictures that were there stay until the file is whole.
Negative controls: painted where the UVs are, not where the file has them, the tile's picture is empty; without the seams'
extra faces the pattern has holes.
"""

import importlib
import os
import struct
import sys
import tempfile
import zlib

import addon_utils
import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

GRID = 4  # squares across a UV tile
STEP = 2  # 8-bit steps a value may be off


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


def blocks(n, *colours):
    """An n x n picture of four squares: bottom left, bottom right, top left, top right"""
    half = n // 2
    return [[colours[2 * (y >= half) + (x >= half)] for x in range(n)] for y in range(n)]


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


def materials():
    """[(material, UV tile, [squares of the tile])], and what the pictures must show of them"""
    out = []
    red, green, blue, grey = (0.8, 0.2, 0.1), (0.1, 0.7, 0.2), (0.2, 0.3, 0.9), (0.5, 0.5, 0.5)
    m = Made("Skin")
    tilt = m.node("ShaderNodeNormalMap", Color=m.texture(picture("tilt", blocks(8, *[(0.7, 0.6, 0.9)] * 4), True)).outputs[0])
    m.surface(m.shader(Base_Color=m.texture(picture("skin", blocks(64, red, green, blue, grey))).outputs[0], Roughness=0.35,
                       Normal=tilt.outputs[0]))
    out.append((m.mat, (1, 0), [0, 3, 12]))  # squares bottom left, bottom right, top left
    m = Made("Nails")
    m.surface(m.shader(Base_Color=(0.5, 0.25, 0.125), Roughness=0.6, Metallic=1.0, Emission_Strength=2.0))
    out.append((m.mat, (1, 0), [15]))
    m = Made("Lash")
    cut = m.texture(picture("cut", blocks(8, (0, 0, 0), (1, 1, 1), (0, 0, 0), (1, 1, 1)), True))
    m.surface(m.node("ShaderNodeMixShader", Fac=cut.outputs[0], _1=m.node("ShaderNodeBsdfTransparent").outputs[0],
                     _2=m.shader(Base_Color=(0.02, 0.02, 0.02), Roughness=0.8).outputs[0]))
    out.append((m.mat, (0, 0), [4, 7]))
    m = Made("Water")
    gloss = m.shader(Base_Color=(0.0, 0.0, 0.0), Roughness=0.1)
    seen = m.node("ShaderNodeAddShader", _0=m.node("ShaderNodeBsdfTransparent").outputs[0], _1=gloss.outputs[0])
    m.surface(m.node("ShaderNodeMixShader", Fac=0.75, _1=m.shader(Base_Color=(0.5, 0.5, 0.5), Roughness=0.1).outputs[0],
                     _2=seen.outputs[0]))
    out.append((m.mat, (0, 0), [5]))
    m = Made("Two Lobes")
    colour = m.texture(picture("other", blocks(16, blue, red, grey, green)), uv="Second").outputs[0]
    m.surface(m.node("ShaderNodeMixShader", Fac=0.25, _1=m.shader(Base_Color=colour, Roughness=0.6).outputs[0],
                     _2=m.shader(Base_Color=colour, Roughness=0.2).outputs[0]))
    out.append((m.mat, (3, 1), [2]))
    m = Made("Card")
    base = m.node("ShaderNodeMixShader", Fac=0.5, _1=m.node("ShaderNodeBsdfDiffuse", Color=(0.2, 0.1, 0.05)).outputs[0],
                  _2=m.node("ShaderNodeBsdfTranslucent", Color=(0.2, 0.1, 0.05)).outputs[0])
    lobe = m.node("ShaderNodeBsdfAnisotropic", Color=(0.9, 0.9, 0.9), Roughness=0.4)
    m.surface(m.node("ShaderNodeMixShader", Fac=0.3, _1=base.outputs[0], _2=lobe.outputs[0]))
    out.append((m.mat, (5, 0), [2]))
    m = Made("Toon")
    m.surface(m.node("ShaderNodeBsdfToon"))
    out.append((m.mat, (0, 3), [1]))
    return out


def lay_out(body, shirt, made):
    """Give the faces of `body` those materials and squares, and the shirt a pattern over faces larger than a tile; returns
    {material: [(face, square)]}"""
    me, used = body.data, {}
    first, second = me.uv_layers[0], me.uv_layers.new(name="Second", do_init=False)
    first.active_render = True
    me.materials.clear()
    todo = [(k, tile, s) for k, (_m, tile, squares) in enumerate(made) for s in squares]
    for mat, _tile, _squares in made:
        me.materials.append(mat)
    faces = [p for p in me.polygons if p.loop_total == 4]
    assert len(faces) == len(todo), len(faces)
    for i, p in enumerate(faces):
        k, tile, square = todo[i]
        p.material_index = k
        p.use_smooth = False  # over a smooth right angle Blender's painter and its Normal Map node do not agree
        used.setdefault(made[k][0].name, []).append((p.index, square))
        for j, loop in enumerate(p.loop_indices):
            du, dv = ((0, 0), (1, 0), (1, 1), (0, 1))[j]
            at = ((square % GRID + du) / GRID, (square // GRID + dv) / GRID)
            first.uv[loop].vector = (tile[0] + at[0], tile[1] + at[1])
            second.uv[loop].vector = (at[1], at[0])  # turned over: the same square is another part of a picture
    m = Made("Cloth")
    m.surface(m.shader(Base_Color=m.texture(picture("cloth", blocks(16, (0.8, 0.2, 0.1), (0.1, 0.7, 0.2), (0.2, 0.3, 0.9),
                                                                    (0.5, 0.5, 0.5))), tiles=2.0).outputs[0]))
    shirt.data.materials.clear()
    shirt.data.materials.append(m.mat)
    shirt.data.materials.append(made[0][0])  # one the body has too
    for p in shirt.data.polygons:
        p.material_index = p.index == 0
        for j, loop in enumerate(p.loop_indices):
            du, dv = ((0, 0), (1, 0), (1, 1), (0, 1))[j % 4]
            shirt.data.uv_layers[0].uv[loop].vector = (2.5 + 1.5 * du, -1.0 + dv)
    return used


def middle(image, square):
    """The pixel in the middle of a square of the UV tile"""
    h, w = image.shape[:2]
    return image[h - 1 - int((square // GRID + 0.5) / GRID * h), int((square % GRID + 0.5) / GRID * w)].tolist()


def near(got, want):
    return len(got) == len(want) and all(abs(g - w) <= STEP for g, w in zip(got, want))


def check(engine, rig, shirt, target, folder, checks, info):
    path = os.path.join(folder, f"{target.title()} Figure.fbx")
    before = E.snapshot(bpy.context)
    r = engine.export(bpy.context, rig, path, target, arkit=False, correctives=False, textures=2048)
    differs = E.changed(before, E.snapshot(bpy.context))
    checks[f"{target}: scene unchanged"] = not differs
    info[target] = {k: r[k] for k in ("materials", "largest_texture", "warnings", "painting_seconds")}
    if differs:
        info[f"{target}: changed"] = differs[:6]
    data, file = E.load(r["pictures"]), E.File(path)
    worn = [m for m in data["materials"] if m["mesh"] == shirt]
    checks[f"{target}: one material on two meshes"] = sorted(m["of"] for m in worn) == [["Cloth"], ["Skin"]] and sorted(
        m["material"] for m in worn) == ["Cloth", "Skin 2"]
    sets = {name: m for m in data["materials"] if m["mesh"] != shirt or m["of"] == ["Cloth"] for name in m["of"]}
    images = {name: {k: read_png(os.path.join(folder, m[k])) for k in ("color", "mask", "normal") if k in m}
              for name, m in sets.items()}
    info[f"{target} sizes"] = {n: {k: v.shape for k, v in its.items()} for n, its in images.items()}
    at = lambda name, what, square: middle(images[name][what], square)  # noqa: E731
    unity = target == "UNITY"

    def mask(rough, metal):
        return [metal, 255, 255, 255 - rough] if unity else [255, rough, metal]

    checks[f"{target}: one tile, one set"] = sets["Skin"] is sets["Nails"] and sets["Skin"]["material"] == "Skin" and sets[
        "Skin"]["opacity"] == "opaque"
    checks[f"{target}: a picture's pixels"] = [near(at("Skin", "color", s), c) for s, c in (
        (0, [204, 51, 26]), (3, [26, 179, 51]), (12, [51, 77, 230]))] == [True] * 3
    checks[f"{target}: a value"] = near(at("Nails", "color", 15), [188, 137, 99])  # sRGB of 0.5, 0.25, 0.125
    checks[f"{target}: roughness and metal"] = near(at("Skin", "mask", 0), mask(89, 0)) and near(
        at("Nails", "mask", 15), mask(153, 255))
    # (0.7, 0.6, 0.9) is the direction (0.4, 0.2, 0.8), of length 0.9165
    checks[f"{target}: normal"] = near(at("Skin", "normal", 0), [183, 155 if unity else 100, 239]) and near(
        at("Nails", "normal", 15), [128, 128, 255])
    checks[f"{target}: cut out"] = sets["Lash"]["opacity"] == "cutout" and at("Lash", "color", 4)[3] <= STEP and at(
        "Lash", "color", 7)[3] >= 255 - STEP and near(at("Lash", "color", 7)[:3], [39, 39, 39])  # sRGB of 0.02
    checks[f"{target}: glass"] = sets["Water"]["opacity"] == "blend" and near(at("Water", "color", 5)[3:], [64]) and near(
        at("Water", "mask", 5), mask(26, 0)) and sets["Water"] is not sets["Lash"]
    checks[f"{target}: two lobes"] = near(at("Two Lobes", "mask", 2), mask(128, 0))  # a quarter of the way from 0.6 to 0.2
    checks[f"{target}: another UV map"] = near(at("Two Lobes", "color", 2), [128, 128, 128])  # its top left, not bottom right
    checks[f"{target}: hair card"] = near(at("Card", "color", 2)[:3], [124, 89, 63]) and near(at("Card", "mask", 2), mask(102, 0))
    checks[f"{target}: not painted"] = "Toon" not in sets and any("Toon" in w and "Not painted" in w for w in r["warnings"])
    checks[f"{target}: a glow is named"] = any("Nails" in w and "glow" in w for w in r["warnings"])

    # the cloth: twice across a tile, so each quarter of the picture is the whole pattern
    cloth = images["Cloth"]["color"]
    want = np.array([[204, 51, 26], [26, 179, 51], [51, 77, 230], [128, 128, 128]])
    n = cloth.shape[0]
    y, x = np.mgrid[0:n, 0:n]
    index = 2 * (((n - 1 - y) * 4 // n) % 2) + (x * 4 // n) % 2
    checks[f"{target}: a pattern without holes"] = float((np.abs(cloth - want[index]) > STEP).any(axis=2).mean()) < 0.001
    body, worn = (next(m for n, m in file.meshes.items() if mat in m["materials"]) for mat in ("Skin", "Cloth"))
    checks[f"{target}: UVs on one tile"] = body["uv"].min() >= -1e-5 and body["uv"].max() <= 1.00001
    checks[f"{target}: UVs of the pattern whole"] = abs(np.ptp(worn["uv"][:, 0]) - 1.5) < 1e-5
    links = file.pictures
    folder_name = lambda name: links[name]["DiffuseColor"].replace("\\", "/").split("/")[:-1]  # noqa: E731
    checks[f"{target}: linked in the file"] = set(links["Skin"]) == {"DiffuseColor", "NormalMap"} and folder_name(
        "Skin") == ["Textures"] and links["Skin"]["DiffuseColor"].replace("\\", "/") == sets["Skin"]["color"]
    checks[f"{target}: channels are named"] = data["engine"] == target.lower() and data["normal"] == (
        "green up" if unity else "green down") and ("a" in data["mask"]) == unity
    info[f"{target} values"] = {
        "skin": [at("Skin", "color", s) for s in (0, 3, 12)] + [at("Skin", "mask", 0), at("Skin", "normal", 0)],
        "nails": [at("Nails", k, 15) for k in ("color", "mask", "normal")], "lash": [at("Lash", "color", s) for s in (4, 7)],
        "water": [at("Water", k, 5) for k in ("color", "mask")],
        "two lobes": [at("Two Lobes", k, 2) for k in ("color", "mask")],
        "card": [at("Card", k, 2) for k in ("color", "mask")], "links": links}
    return r, data


def main():
    args = _ext.script_args()
    importer = _ext.install()
    engine = importlib.import_module(_ext.MODULE + ".engine")
    textures = importlib.import_module(_ext.MODULE + ".engine_textures")
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        manifest, objects = synth.cube_figure_package(sliders=False, graft=False, shirt=True, shell=False)
        package.write_package(os.path.join(folder, "cube"), manifest, objects)
        report = importer.import_package(os.path.join(folder, "cube"), bpy.context)
        rig = bpy.data.objects[report["armatures"]["CubeFigure"]]
        body, shirt = (bpy.data.objects[report["objects"][i]["object"]] for i in ("CubeFigure", "CubeShirt"))
        info["faces"] = [len(body.data.polygons), len(shirt.data.polygons)]
        for mat in list(bpy.data.materials):  # their names are for those made here
            bpy.data.materials.remove(mat)
        info["laid out"] = lay_out(body, shirt, materials())
        bpy.context.view_layer.update()
        out = os.path.join(folder, "out")
        os.makedirs(out)
        for target in ("UNITY", "UNREAL"):
            check(engine, rig, shirt.name, target, out, checks, info)

        # negative controls: the picture of a tile painted where the figure's UVs are; no face twice
        real = textures.engine.tiles

        def as_laid_out(uv, *rest):
            return dict(real(uv, *rest), uv=uv)

        def once(uv, *rest):
            t = real(uv, *rest)
            faces = np.asarray(t["faces"])
            first = np.unique(faces, return_index=True)[1]
            return dict(t, faces=faces[first], moves=np.asarray(t["moves"]).reshape(-1, 2)[first].ravel())

        for name, fake in (("as laid out", as_laid_out), ("once", once)):
            textures.engine = type("Fake", (), {"tiles": staticmethod(fake)})
            try:
                r = engine.export(bpy.context, rig, os.path.join(out, "wrong.fbx"), "UNITY", False, False, textures=2048)
            finally:
                textures.engine = engine.engine
            sets = {n: m for m in reversed(E.load(r["pictures"])["materials"]) for n in m["of"]}  # the body's last
            image = read_png(os.path.join(out, sets["Skin" if name == "as laid out" else "Cloth"]["color"]))
            if name == "as laid out":
                checks["negative: painted as laid out"] = not near(middle(image, 0), [204, 51, 26])
            else:
                checks["negative: no face twice"] = float((image.sum(axis=2) == 0).mean()) > 0.2

        # it fails: the scene, the pictures that were there and the folder stay
        old = {n: open(os.path.join(out, "Textures", n), "rb").read() for n in os.listdir(os.path.join(out, "Textures"))}
        before = E.snapshot(bpy.context)
        write = engine._write_fbx

        def broken(*_args):
            raise engine.EngineError("no space left")

        engine._write_fbx = broken
        try:
            for path in (os.path.join(out, "Unity Figure.fbx"), os.path.join(folder, "Unity Figure.fbx")):
                try:
                    engine.export(bpy.context, rig, path, "UNREAL", textures=2048)
                    checks["a failed export says so"] = False
                except engine.EngineError as e:
                    checks["a failed export says so"] = "no space left" in str(e)
        finally:
            engine._write_fbx = write
        checks["a failed export changes nothing"] = not E.changed(before, E.snapshot(bpy.context)) and old == {
            n: open(os.path.join(out, "Textures", n), "rb").read() for n in os.listdir(os.path.join(out, "Textures"))
        } and not os.path.exists(os.path.join(folder, "Textures"))
        addon_utils.disable("cycles")
        try:
            engine.export(bpy.context, rig, os.path.join(out, "off.fbx"), "UNITY", textures=2048)
            checks["Cycles off"] = False
        except engine.EngineError as e:
            checks["Cycles off"] = "Cycles add-on is off" in str(e) and not E.changed(before, E.snapshot(bpy.context))
        finally:
            addon_utils.enable("cycles")
    _ext.finish(args, {k: bool(v) for k, v in checks.items()}, info)  # numpy's own bool cannot be written


main()
