# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Objects made in Blender to send to Daz Studio as props (root plan item 101), and what must come out there; for
test_props_synth.py and make_props.py. The numbers are worked out here from the mesh Blender shows and its place in the
world, without the extension's code:

  Crate    turned, scaled 1, 1.5, 0.8, a corner cut off, a Bevel modifier, two materials: Wood (a picture packed into
           the .blend) and Iron
  Lid.001  on the Crate, turned in its own way and mirrored (scale -0.5, 0.5, 0.5), a second UV map, Iron and Cloth
           (see through, a normal map from a file)
  Knob     on the Lid, turned by a quaternion: its parents' unequal scales skew it
  Post     on an empty that is on the Crate and is not sent, no material
  Stool    on its own
"""

import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Quaternion

FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
SENT = ("Crate", "Lid.001", "Knob", "Post", "Stool")
PARENTS = {"Crate": None, "Lid.001": "Crate", "Knob": "Lid.001", "Post": "Crate", "Stool": None}


def block(name, size, materials, slots, layers=("Map",), offset=(0.0, 0.0, 0.0)):
    """A box with the corner 6 pulled in (so that no turn or mirroring of it looks the same), its origin at `offset` from
    its middle; every face has the picture's lower left corner on its first corner."""
    me = bpy.data.meshes.new(name)
    v = [((x - 0.5) * size[0] - offset[0], (y - 0.5) * size[1] - offset[1], (z - 0.5) * size[2] - offset[2])
         for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    v[6] = tuple(c * 0.6 for c in v[6])
    me.from_pydata(v, [], FACES)
    for k, layer in enumerate(layers):
        uv = me.uv_layers.new(name=layer)
        for p in me.polygons:
            for corner, li in enumerate(p.loop_indices):
                u, w = ((0, 0), (1, 0), (1, 1), (0, 1))[corner]
                uv.uv[li].vector = (0.1 * p.index + 0.09 * u + 0.01 * k, 0.05 + 0.8 * w)
    for m in materials:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", slots)
    me.update()
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def material(name, **values):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    for key, v in values.items():
        bsdf.inputs[key].default_value = v
    return mat, bsdf


def picture(path, colour, size=8):
    img = bpy.data.images.new("made", size, size)
    img.pixels = [c / 255 for c in (*colour, 255)] * (size * size)
    img.filepath_raw, img.file_format = path, "PNG"
    img.save()
    bpy.data.images.remove(img)
    return bpy.data.images.load(path)


def make(folder):
    """The objects above in the open scene, by name; the pictures' files go into `folder`."""
    os.makedirs(folder, exist_ok=True)
    wood, bsdf = material("Wood", Roughness=0.6)
    tex = wood.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = picture(os.path.join(folder, "wood.png"), (150, 90, 40))
    tex.image.pack()
    os.remove(os.path.join(folder, "wood.png"))  # it is only in the .blend now
    wood.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    iron, _ = material("Iron", Metallic=1.0, Roughness=0.25, **{"Base Color": (0.2, 0.3, 0.5, 1.0)})
    cloth, bsdf = material("Cloth", Roughness=0.9, Alpha=0.5, **{"Base Color": (0.8, 0.1, 0.05, 1.0)})
    tex = cloth.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = picture(os.path.join(folder, "weave.png"), (128, 140, 250))
    tex.image.colorspace_settings.name = "Non-Color"
    normal = cloth.node_tree.nodes.new("ShaderNodeNormalMap")
    cloth.node_tree.links.new(tex.outputs["Color"], normal.inputs["Color"])
    cloth.node_tree.links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])

    crate = block("Crate", (0.5, 0.4, 0.3), (wood, iron), (0, 1, 0, 0, 1, 0), offset=(0.0, 0.0, -0.15))
    crate.location, crate.scale = (0.4, -0.7, 0.9), (1.0, 1.5, 0.8)
    crate.rotation_euler = [math.radians(a) for a in (20, 35, -50)]
    bevel = crate.modifiers.new("Bevel", "BEVEL")
    bevel.width, bevel.segments = 0.02, 2
    bpy.context.view_layer.update()
    lid = block("Lid.001", (0.5, 0.4, 0.05), (iron, cloth), (0, 1, 1, 0, 0, 1), layers=("Other", "Map"),
                offset=(0.25, 0.0, 0.0))
    lid.data.uv_layers.active_index = 1
    lid.parent, lid.matrix_parent_inverse = crate, crate.matrix_world.inverted()
    lid.location, lid.scale, lid.rotation_mode = (0.5, -0.6, 1.3), (-0.5, 0.5, 0.5), "ZYX"
    lid.rotation_euler = [math.radians(a) for a in (-15, 60, 10)]
    knob = block("Knob", (0.06, 0.1, 0.04), (cloth,), (0,) * 6)
    knob.parent, knob.rotation_mode, knob.location = lid, "QUATERNION", (0.1, 0.05, 0.08)
    knob.rotation_quaternion = Quaternion((0.8, 0.3, -0.4, 0.2)).normalized()
    empty = bpy.data.objects.new("Between", None)
    bpy.context.scene.collection.objects.link(empty)
    empty.parent, empty.location, empty.rotation_euler = crate, (0.0, 0.3, 0.1), (0.0, 0.0, math.radians(25))
    post = block("Post", (0.05, 0.05, 0.7), (), (0,) * 6)
    post.parent, post.location = empty, (0.0, 0.0, 0.35)
    stool = block("Stool", (0.3, 0.3, 0.45), (wood,), (0,) * 6, offset=(0.0, 0.0, -0.225))
    stool.matrix_world = Matrix.Translation((-1.2, 0.3, 0.0)) @ Matrix.Rotation(math.radians(200), 4, "Z")
    bpy.context.view_layer.update()
    return {o.name: o for o in (crate, lid, knob, post, stool)}


def daz(points):
    """Metres, Z up -> centimetres, Y up."""
    p = np.asarray(points, dtype=np.float64)
    return np.stack([p[..., 0], p[..., 2], -p[..., 1]], axis=-1) * 100.0


def cycle(corners):
    """The corners of a face, starting at its lowest vertex: programs may start elsewhere."""
    k = min(range(len(corners)), key=lambda i: corners[i][0])
    return corners[k:] + corners[:k]


def expected(objects):
    """{name: {"parent", "origin", "vertices" (both in Daz's world), "faces": [[[vertex, u, v], ...]], "materials": the
    name per face}} of what the viewport shows. A face goes round so that its front is outside in Daz too."""
    out, dg = {}, bpy.context.evaluated_depsgraph_get()
    for name, obj in objects.items():
        ev = obj.evaluated_get(dg)
        me = ev.to_mesh()
        world = np.array(ev.matrix_world, dtype=np.float64)
        co = np.array([v.co for v in me.vertices], dtype=np.float64)
        inside_out = np.linalg.det(world[:3, :3]) < 0.0
        layer = me.uv_layers.active
        faces, materials = [], []
        for p in me.polygons:
            corners = [[me.loops[li].vertex_index, *(round(c, 6) for c in layer.uv[li].vector)] for li in p.loop_indices]
            faces.append(cycle(corners[::-1] if inside_out else corners))
            slot = me.materials[p.material_index] if me.materials else None
            materials.append(slot.name if slot else "Default")
        out[name] = {"parent": PARENTS[name], "origin": daz(world[:3, 3]).tolist(),
                     "vertices": daz(co @ world[:3, :3].T + world[:3, 3]).tolist(), "faces": faces,
                     "materials": materials}
        ev.to_mesh_clear()
    return out
