# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 119, on the generated cube figure: a figure for Unity or Unreal (engine.py) from a scene that is not
tidy, each case in a scene of its own.

- The scene ends as it was: an NLA strip being tweaked, Pose Mode, a picture that cannot be deleted, no folder for the
  pictures, a mesh called `root`; Bake ARKit Shape Keys (arkit_bake.py) leaves it so too.
- The file has what Blender shows: hidden parts shown again, a geograft's holes without the geograft, the correctives of
  clothes on a hidden body, mirrored props and figures, a shape key shown alone, a slider with a driver, bones turned in
  another order, muted correctives, the animation of an armature at rest.
- What it cannot have is said: modifiers, bones of the user's own, things on the Rigify rig, values set to 0, a formula
  that cannot be worked out, pictures over several tiles, more bones than an engine takes unless told to, what is only in
  collections that are left out.
- Unreal makes one shape of those of one name: those that mean something else have other names there.
- Files another program holds: the message names the right one and the old set stays whole.

Run: cargo xtask blender-run --version all tests/blender/test_engine_edges_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import json
import math
import os
import sys
import tempfile
import traceback
import types

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _engine as E  # noqa: E402
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package, sliders  # noqa: E402

TABLE = {"jawLeft": (("Smile", 1.0),), "jawRight": (("Smile", -1.0),), "jawOpen": (("Happy", 1.0),)}
CASES = []


def case(f):
    CASES.append(f)
    return f


class Cube:
    """The cube figure with a geograft and a shirt, in an empty scene"""

    def __init__(self, tmp, name):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        self.engine = importlib.import_module(_ext.MODULE + ".engine")
        self.importer.arkit.TABLES["Genesis9"] = TABLE
        self.folder = os.path.join(tmp, name)
        source = os.path.join(self.folder, "package")
        package.write_package(source, *synth.cube_figure_package(sliders=True, graft=True, shirt=True))
        r = self.importer.import_package(source, bpy.context)
        self.rig = bpy.data.objects[r["armatures"]["CubeFigure"]]
        self.body, self.cap, self.shirt = (bpy.data.objects[r["objects"][i]["object"]]
                                           for i in ("CubeFigure", "CubeCap", "CubeShirt"))
        bpy.context.view_layer.objects.active = self.body
        self.path = os.path.join(self.folder, "cube.fbx")

    def update(self):
        self.rig.update_tag()
        bpy.context.view_layer.update()

    def key(self):
        pb = self.rig.pose.bones["upper"]
        for f, a in ((1, 5), (4, 60)):
            pb.rotation_euler[0] = math.radians(a)
            pb.keyframe_insert("rotation_euler", frame=f)
        bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, 4

    def held(self, name, bone="tip", scale=(1.0, 1.0, 1.0), parent=None):
        """A pyramid made in Blender in the hand of a bone; its base is one face, all of them look outwards"""
        me = bpy.data.meshes.new(name)
        me.from_pydata([(0, 0, 0), (0.1, 0, 0), (0, 0.2, 0), (0, 0, 0.3)], [], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])
        me.materials.append(bpy.data.materials.new(name))
        o = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(o)
        o.parent, o.parent_type, o.parent_bone = parent or self.rig, "BONE", bone
        o.scale = scale
        bpy.context.view_layer.update()
        return o

    def export(self, **options):
        return self.engine.export(bpy.context, self.rig, self.path, options.pop("target", "UNITY"), **options)

    def quiet(self, info, **options):
        """(the report, whether the scene is as it was)"""
        before = E.snapshot(bpy.context)
        try:
            r = self.export(**options)
        except Exception as e:  # noqa: BLE001
            r = e
            info["raised"] = f"{type(e).__name__}: {e}"
        differs = E.changed(before, E.snapshot(bpy.context))
        if differs:
            info["changed"] = differs[:6]
        return r, not differs


def said(r, *words):
    return isinstance(r, dict) and any(all(w in text for w in words) for text in r["warnings"])


def volume(file, mesh):
    """Six times the volume the faces of a mesh of the file close, below 0 when they look inwards"""
    m = file.meshes[mesh]
    p, total = np.array(m["verts"]), 0.0
    for f in m["faces"]:
        for i in range(1, len(f) - 1):
            total += float(np.dot(p[f[0]], np.cross(p[f[i]], p[f[i + 1]])))
    return total


# ------------------------------------------------------------------ the scene

@case
def tweak_mode(c, info):
    c.key()
    ad = c.rig.animation_data
    track = ad.nla_tracks.new()
    strip = track.strips.new("walk", 1, ad.action)
    ad.action = None
    ad.nla_tracks.active = track
    strip.select = True
    c.rig.select_set(True)
    ad.use_tweak_mode = True
    assert ad.use_tweak_mode
    r, same = c.quiet(info)
    r2, same2 = c.quiet(info, animation=True)
    return {"exports": isinstance(r, dict) and isinstance(r2, dict), "scene": same and same2 and ad.use_tweak_mode}


@case
def pose_mode(c, info):
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="POSE")
    r, same = c.quiet(info)
    return {"exports": isinstance(r, dict), "scene": same and bpy.context.mode == "POSE"}


@case
def baked(c, info):
    """Bake ARKit Shape Keys, with a strip being tweaked, in Pose Mode and with the armature at rest, a pose by hand"""
    want = importlib.import_module(_ext.MODULE + ".arkit_bake")

    def shapes():
        r = want.bake(bpy.context, c.rig)
        out = {n: [[tuple(p.co) for p in k.points] for k in bpy.data.objects[o].data.shape_keys.key_blocks]
               for n, o in r["objects"].items()}
        coll = bpy.data.collections[r["collection"]]
        for o in list(coll.objects):
            data, kind = o.data, o.type
            bpy.data.objects.remove(o)
            (bpy.data.meshes if kind == "MESH" else bpy.data.armatures).remove(data)
        bpy.data.collections.remove(coll)
        bpy.context.view_layer.update()
        return out

    plain = shapes()
    c.key()
    ad = c.rig.animation_data
    track = ad.nla_tracks.new()
    strip = track.strips.new("walk", 1, ad.action)
    ad.action = None
    ad.nla_tracks.active, strip.select = track, True
    c.rig.select_set(True)
    ad.use_tweak_mode = True
    c.rig.data.pose_position = "REST"
    c.rig["jawLeft"] = 0.3
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="POSE")
    before = E.snapshot(bpy.context)
    got = shapes()
    differs = E.changed(before, E.snapshot(bpy.context))
    info["changed"] = differs[:6]
    return {"scene": not differs and bpy.context.mode == "POSE", "as at rest": all(
        E.off(np.array(plain[n]), np.array(got[n])) < 1e-6 for n in plain)}


@case
def picture_cannot_be_deleted(c, info):
    real, write = os.remove, c.engine._write_fbx

    def held(path, *a, **k):
        if path.endswith((".png", ".tmp")):
            raise PermissionError(13, "held by another program", path)
        return real(path, *a, **k)

    def broken(*_a):
        raise c.engine.EngineError("no space left")

    os.remove, c.engine._write_fbx = held, broken
    try:
        r, same = c.quiet(info, textures=64)
    finally:
        os.remove, c.engine._write_fbx = real, write
    return {"says why": isinstance(r, c.engine.EngineError) and "no space left" in str(r), "scene": same}


@case
def no_folder_for_pictures(c, info):
    with open(os.path.join(c.folder, "Textures"), "w", encoding="ascii") as f:
        f.write("a file")
    r, same = c.quiet(info, textures=64)
    return {"refuses": isinstance(r, c.engine.EngineError) and "Textures" in str(r), "scene": same}


@case
def mesh_called_root(c, info):
    c.shirt.name = "root"
    r, same = c.quiet(info)
    names = [m["name"] for m in r["meshes"]] if isinstance(r, dict) else []
    info["names"] = names
    return {"exports": len(names) == 2, "scene": same and c.shirt.name == "root"}


# ------------------------------------------------------------------ what Blender shows

def _hide_faces(c):
    hidden = importlib.import_module(_ext.MODULE + ".hidden")
    marks = [i == 0 for i in range(len(c.shirt.data.polygons))]
    c.importer._set_attribute(c.shirt.data, hidden.FACES, "BOOLEAN", "FACE", marks)
    hidden._modifier(c.shirt)
    return next(m for m in c.shirt.modifiers if m.name.startswith(hidden.MODIFIER))


def _faces(c, name, **options):
    return len(E.File(c.export(**options)["path"]).meshes[name]["faces"])


@case
def hidden_parts_shown(c, info):
    whole = _faces(c, c.shirt.name)
    m = _hide_faces(c)
    less = _faces(c, c.shirt.name)
    m.show_viewport = m.show_render = False
    again = _faces(c, c.shirt.name)
    c.shirt.modifiers.remove(m)
    gone = _faces(c, c.shirt.name)
    info["faces"] = [whole, less, again, gone]
    return {"hidden ones stay out": less == whole - 1, "shown again are in": again == whole and gone == whole}


@case
def graft_removed(c, info):
    m = E.File(c.export()["path"]).meshes[c.body.name]
    bare = len(c.body.data.polygons)
    bpy.data.objects.remove(c.cap)
    for mod in list(c.body.modifiers):
        if mod.type == "NODES":
            c.body.modifiers.remove(mod)
    c.update()
    now = _faces(c, c.body.name)
    info["faces"] = [len(m["faces"]), bare, now]
    return {"no hole": now == bare}


@case
def clothes_only(c, info):
    r = c.export()
    want = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name]
    c.body.hide_set(True)
    r, same = c.quiet(info)
    got = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name] if isinstance(r, dict) else None
    info["shapes"] = [want, got]
    return {"means something": bool(want), "its correctives": got == want, "scene": same}


@case
def mirrored_prop(c, info):
    c.held("Plain"), c.held("Mirrored", scale=(-1.0, 1.0, 1.0))
    r = c.export()
    file = E.File(r["path"])
    info["volume"] = {n: volume(file, n) for n in ("Plain", "Mirrored")}
    return {"plain looks outwards": info["volume"]["Plain"] > 0, "mirrored looks outwards": info["volume"]["Mirrored"] > 0}


@case
def mirrored_figure(c, info):
    c.held("Plain")
    c.rig.scale = (-1.0, 1.0, 1.0)
    c.update()
    r, same = c.quiet(info)
    if not isinstance(r, dict):
        return {"refuses": isinstance(r, c.engine.EngineError) and "mirrored" in str(r), "scene": same}
    file = E.File(r["path"])
    top = max(p[1] for p in file.meshes[c.body.name]["verts"])
    info["file"] = {"volume": volume(file, "Plain"), "top": top}
    return {"upright and outwards": top > 1.0 and info["file"]["volume"] > 0, "scene": same}


@case
def shape_key_alone(c, info):
    want = E.File(c.export()["path"]).meshes[c.body.name]
    keys = c.body.data.shape_keys.key_blocks
    c.body.active_shape_key_index = next(i for i, k in enumerate(keys) if i and any(
        (a.co - b.co).length > 1e-4 for a, b in zip(k.points, keys[0].points)))
    c.body.show_only_shape_key = True
    c.update()
    r, same = c.quiet(info)
    got = E.File(r["path"]).meshes[c.body.name]
    info["shapes"] = [sorted(want["shapes"]), sorted(got["shapes"])]
    info["off_cm"] = E.off(np.array(want["verts"]), np.array(got["verts"]))
    return {"as without it": set(got["shapes"]) == set(want["shapes"]) and info["off_cm"] < E.TOL_CM,
            "scene": same and c.body.show_only_shape_key}


@case
def slider_with_a_driver(c, info):
    want = E.File(c.export()["path"]).meshes[c.body.name]
    d = c.rig.driver_add('["jawOpen"]').driver
    d.expression = "0.7"
    c.update()
    r, same = c.quiet(info)
    got = E.File(r["path"]).meshes[c.body.name]
    info["shapes"] = [sorted(want["shapes"]), sorted(got["shapes"])]
    return {"as without it": set(got["shapes"]) == set(want["shapes"]) and
            E.off(np.array(want["verts"]), np.array(got["verts"])) < E.TOL_CM, "scene": same}


@case
def other_rotation_mode(c, info):
    want = {b["name"]: b["order"] for b in E.load(c.export()["correctives"])["bones"]}
    for i, n in enumerate(want):
        c.rig.pose.bones[n].rotation_mode = ("QUATERNION", "ZYX")[i % 2]
    r, same = c.quiet(info)
    got = {b["name"]: b["order"] for b in E.load(r["correctives"])["bones"]}
    info["orders"] = [want, got]
    return {"means something": bool(want), "Daz's order": got == want, "scene": same}


@case
def muted_corrective(c, info):
    r = c.export()
    shape = next(s for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name)["shape"]
    c.shirt.data.shape_keys.key_blocks[shape].mute = True
    r, same = c.quiet(info)
    got = [s["shape"] for s in E.load(r["correctives"])["shapes"] if s["mesh"] == c.shirt.name]
    info["shapes"] = [shape, got]
    return {"left out": shape not in got and shape not in E.File(r["path"]).meshes[c.shirt.name]["shapes"], "scene": same}


@case
def armature_at_rest(c, info):
    c.key()
    c.rig.data.pose_position = "REST"
    r, same = c.quiet(info, animation=True)
    file = E.File(r["path"], 24.0)
    moving = [n for (n, *_), v in file.curves.items() if n == "upper" and max(v.values()) - min(v.values()) > 1.0]
    info["moving"] = moving
    return {"moves": bool(moving), "scene": same and c.rig.data.pose_position == "REST"}


# ------------------------------------------------------------------ what the file cannot have

@case
def modifiers(c, info):
    prop = c.held("Half")
    prop.modifiers.new("Mirror", "MIRROR")
    c.shirt.modifiers.new("Thick", "SOLIDIFY")
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    triangles = {m["name"]: m["triangles"] for m in r["meshes"]}
    # four faces and their mirror images; Blender has the one on the mirror's plane once
    return {"props have theirs": triangles["Half"] == 7 and not said(r, "Half"),
            "clothes: said": said(r, c.shirt.name), "own ones are not": not said(r, c.body.name), "scene": same}


@case
def bones_of_the_users(c, info):
    bpy.context.view_layer.objects.active = c.rig
    bpy.ops.object.mode_set(mode="EDIT")
    b = c.rig.data.edit_bones.new("skirt")
    b.head, b.tail, b.parent = (0, 0, 0), (0, 0, 0.1), c.rig.data.edit_bones["upper"]
    bpy.ops.object.mode_set(mode="OBJECT")
    c.shirt.vertex_groups.new(name="skirt").add([0, 1], 1.0, "REPLACE")
    c.held("Chain", bone="skirt")
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    return {"named": said(r, "skirt", c.shirt.name) and said(r, "skirt", "Chain") and not said(r, "no bone", "Chain"),
            "scene": same}


@case
def on_the_rigify_rig(c, info):
    data = bpy.data.armatures.new("Controls")
    controls = bpy.data.objects.new("Controls", data)
    bpy.context.scene.collection.objects.link(controls)
    bpy.context.view_layer.objects.active = controls
    bpy.ops.object.mode_set(mode="EDIT")
    b = data.edit_bones.new("hand_fk.L")
    b.head, b.tail = (0, 0, 0), (0, 0, 0.1)
    bpy.ops.object.mode_set(mode="OBJECT")
    con = c.rig.pose.bones["tip"].constraints.new("COPY_TRANSFORMS")
    con.name, con.target, con.subtarget = "DBB Rigify", controls, "hand_fk.L"
    controls["dbb_figure"], c.rig["dbb_rigify"] = c.rig.name, controls.name
    c.held("Sword", bone="hand_fk.L", parent=controls)
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    return {"named": said(r, "Sword"), "scene": same}


@case
def left_out_collections(c, info):
    scene = bpy.context.scene.collection
    excluded, unseen = (bpy.data.collections.new(n) for n in ("Excluded", "Unseen"))
    c.held("Cup"), c.held("Ring")
    for coll, objs in ((excluded, (c.shirt, bpy.data.objects["Cup"])), (unseen, (bpy.data.objects["Ring"],))):
        scene.children.link(coll)
        for o in objs:
            for old in o.users_collection:
                old.objects.unlink(o)
            coll.objects.link(o)
    before = c.export(textures=0)
    bpy.context.view_layer.layer_collection.children["Excluded"].exclude = True
    unseen.hide_viewport = True
    c.update()
    r, same = c.quiet(info)
    info["warnings"], info["meshes"] = r["warnings"], [m["name"] for m in r["meshes"]]
    for o in (c.cap,):  # the geograft is part of the body wherever it is
        for old in o.users_collection:
            old.objects.unlink(o)
        excluded.objects.link(o)
    c.update()
    again, same2 = c.quiet(info)
    triangles = [next(m["triangles"] for m in x["meshes"] if m["name"] == c.body.name) for x in (before, again)]
    info["triangles"] = triangles
    return {"named": all(said(r, "Hidden", n) for n in (c.shirt.name, "Cup", "Ring")), "not in the file": info["meshes"] == [
        c.body.name], "a geograft stays": triangles[0] == triangles[1], "scene": same and same2}


@case
def one_name_two_meanings(c, info):
    """The shirt's corrective gets the name of one of the body's that follows something else, in other case"""
    def shapes(r, mesh):
        return {s["shape"]: (s["control"], round(s["less"], 6)) for s in E.load(r["correctives"])["shapes"] if s["mesh"] == mesh}

    first = c.export()
    body, shirt = shapes(first, c.body.name), shapes(first, c.shirt.name)
    info["correctives"] = [body, shirt]
    ours, theirs = next((a, b) for a in body if a not in shirt for b in shirt if b not in body)
    c.shirt.data.shape_keys.key_blocks[theirs].name = ours.upper()
    kept = json.loads(c.shirt[c.importer.FORMULAS])
    for m in kept["morphs"]:
        if m["name"] == theirs:
            m["name"] = ours.upper()
    c.shirt[c.importer.FORMULAS] = json.dumps(kept)
    c.update()
    out = {}
    for target in ("UNITY", "UNREAL"):
        r = c.export(target=target)
        out[target] = {n: sorted(E.File(r["path"]).meshes[n]["shapes"]) for n in (c.body.name, c.shirt.name)}
        meaning = {}
        for mesh in (c.body.name, c.shirt.name):
            for name, what in shapes(r, mesh).items():
                meaning.setdefault(name.lower(), set()).add(what)
        out[target, "clash"] = [n for n, whats in meaning.items() if len(whats) > 1]
    info["shapes"] = {str(k): v for k, v in out.items()}
    names = {n for its in (out["UNREAL"][c.body.name], out["UNREAL"][c.shirt.name]) for n in its}
    return {"means something": bool(out["UNITY", "clash"]), "Unreal: names of their own": not out["UNREAL", "clash"],
            "Unreal: ARKit names stay": {"jawLeft", "jawOpen"} <= set(out["UNREAL"][c.shirt.name]) & set(out["UNREAL"][c.body.name]),
            "Unity: names as they are": ours.upper() in out["UNITY"][c.shirt.name] and ours.upper() not in names}


@case
def values_set_to_0(c, info):
    c.rig["jawLeft"] = 0.4
    c.update()
    r, same = c.quiet(info)
    info["warnings"] = r["warnings"]
    still = said(r, "jawLeft")
    c.rig["jawLeft"] = 0.0
    c.key()
    happy = sliders.property_name("CubeFigure:Happy")
    for name in ("jawLeft", happy):
        for f, v in ((1, 0.0), (4, 1.0)):
            c.rig[name] = v
            c.rig.keyframe_insert(f'["{name}"]', frame=f)
    r = c.export(animation=True)
    info["animated"] = r["warnings"]
    return {"said": still, "animated without its shape: said": said(r, "Happy"),
            "animated with its shape: not said": not said(r, "jawLeft"), "scene": same}


@case
def formula_that_cannot_be(c, info):
    real = c.engine.engine.driven

    def cycle(chains, fixed):
        raise importlib.import_module(_ext.MODULE + ".dbb_format.formula").FormulaError("cycle through control X")

    c.engine.engine = types.SimpleNamespace(**{k: getattr(c.engine.engine, k) for k in dir(c.engine.engine) if k[0] != "_"})
    c.engine.engine.driven = cycle
    r, same = c.quiet(info)
    c.engine.engine.driven = real
    return {"the rest is there": isinstance(r, dict) and said(r, "cycle through"), "scene": same}


@case
def several_tiles(c, info):
    path = os.path.join(c.folder, "own.1001.png")
    for tile in ("1001", "1002"):
        im = bpy.data.images.new("t", 16, 16)
        im.filepath_raw, im.file_format = path.replace("1001", tile), "PNG"
        im.save()
        bpy.data.images.remove(im)
    mat = bpy.data.materials.new("Tiled")
    mat.use_nodes = True
    n = mat.node_tree.nodes.new("ShaderNodeTexImage")
    n.image = bpy.data.images.load(path)
    n.image.source = "TILED"
    if n.image.tiles.get(1002) is None:
        n.image.tiles.new(1002)
    bsdf = next(x for x in mat.node_tree.nodes if x.bl_idname == "ShaderNodeBsdfPrincipled")
    mat.node_tree.links.new(n.outputs["Color"], bsdf.inputs["Base Color"])
    me = c.shirt.data
    me.materials.clear()
    me.materials.append(mat)
    uv = me.uv_layers.active.uv
    for i, p in enumerate(me.polygons):
        for k, loop in enumerate(p.loop_indices):
            uv[loop].vector = (i % 2 + (0.1, 0.9, 0.9, 0.1)[k % 4], (0.1, 0.1, 0.9, 0.9)[k % 4])
    r, same = c.quiet(info, textures=64)
    info["warnings"] = r["warnings"] if isinstance(r, dict) else None
    return {"said": said(r, "Tiled"), "scene": same}


@case
def many_bones(c, info):
    real = c.engine._weights

    def heavy(*a):
        return dict(real(*a), most=10)

    c.engine._weights = heavy
    try:
        unity, unreal = c.export(), c.export(target="UNREAL")
    finally:
        c.engine._weights = real
    info["warnings"] = [unity["warnings"], unreal["warnings"]]
    return {"Unity: both settings": said(unity, "Rig tab", "Quality"), "Unreal": said(unreal, "Unlimited Bone Influences"),
            "not without need": not said(c.export(target="UNREAL"), "Bone Influences")}


# ------------------------------------------------------------------ files another program holds

def _held_file(c, info, which):
    c.export(textures=64, animation=False)
    held = {"fbx": c.path, "materials": os.path.splitext(c.path)[0] + ".materials.json",
            "correctives": c.engine.companion(c.path),
            "picture": next(e.path for e in os.scandir(os.path.join(c.folder, "Textures")) if e.name.endswith(".png"))}[which]
    files = [os.path.join(d, n) for d, _s, names in os.walk(c.folder) for n in names if "package" not in d]

    def state():
        return {f: open(f, "rb").read() for f in files if os.path.exists(f)}

    c.body.data.vertices[0].co.x += 0.05  # another shape
    for k in c.body.data.shape_keys.key_blocks:
        k.points[0].co.x += 0.05
    import msvcrt
    before = state()
    with open(held, "r+b") as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        try:
            r, same = c.quiet(info, textures=64)
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
    after = state()
    info["changed files"] = sorted(os.path.basename(k) for k in before if before[k] != after.get(k))
    info["left"] = sorted(n for d, _s, names in os.walk(c.folder) for n in names if n.endswith(".tmp"))
    return {"names it": isinstance(r, c.engine.EngineError) and os.path.basename(held) in str(r),
            "the old set stays": not info["changed files"] and not info["left"], "scene": same}


for which in ("fbx", "picture", "materials", "correctives"):
    def held_file(c, info, which=which):
        return _held_file(c, info, which)
    held_file.__name__ = f"held_{which}"
    if sys.platform == "win32":
        case(held_file)


def main():
    checks, info = {}, {}
    only = [n for n in os.environ.get("ROPEWAY_TEST_ONLY", "").split(",") if n]
    with tempfile.TemporaryDirectory(prefix="dbb-edges-", ignore_cleanup_errors=True) as tmp:
        for f in CASES:
            if only and f.__name__ not in only:
                continue
            info[f.__name__] = {}
            try:
                found = f(Cube(tmp, f.__name__), info[f.__name__])
            except Exception:  # noqa: BLE001  (the other cases still say what they find)
                info[f.__name__]["traceback"] = traceback.format_exc()[-900:]
                found = {"runs": False}
            checks.update({f"{f.__name__}: {k}": bool(v) for k, v in found.items()})
    json.dumps(info)
    _ext.finish(_ext.script_args(), checks, info)


main()
