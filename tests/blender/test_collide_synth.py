# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 85, Blender side: clothing Daz's mesh smoothing keeps out of the body is kept out of it by a
Shrinkwrap modifier (collide.py, spec/FORMAT.md "Mesh smoothing").

Run: cargo xtask blender-run --version all tests/blender/test_collide_synth.py
No Daz content involved (crates/dbb-synth): the cube figure and its shirt, whose side is moved into the cube.
- Two corners inside the cube end up 0.05 cm outside its surface, at rest and posed; every other point stays exactly
  where it is without the modifier (the negative control has the corners inside). A render shows it so as imported, the
  viewport only once it is turned on there.
- Which object it is kept out of: its figure, another object, the figure already in the scene when the shirt comes
  alone; no modifier without smoothing, without a collision item, with one that was not sent, with the import's option
  off, for an object that plays a vertex cache, or where two objects would wait for each other.
- What a user changed or removed stays through a pose, a new shape and what goes back to Daz Studio, whose files are the
  same as without the modifier.
"""

import copy
import importlib
import math
import os
import sys
import tempfile

import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import package  # noqa: E402

SMOOTHING = {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3}
OFFSET_CM = 0.05
TOL_CM = 1e-4


def dressed(smoothing=SMOOTHING, of="CubeShirt", **kw):
    """The cube figure and its shirt, the two corners of its +X side in the middle ring moved inside. The generated
    cube's faces look inwards, a real body's outwards, and what is inside depends on that; without subdivision the
    distances are those of the flat faces."""
    manifest, objects = synth.cube_figure_package(shirt=True, **kw)
    body = objects["CubeFigure"]["mesh"]
    if signed_volume(body) < 0.0:
        for uv in body["uv_sets"]:
            uv["face_indices"] = [f[::-1] for f in uv["face_indices"]]
        body["faces"] = [f[::-1] for f in body["faces"]]
    body["subd_viewport_level"] = body["subd_render_level"] = 0
    vertices = objects["CubeShirt"]["mesh"]["vertices"]
    for i in sunk(objects):
        vertices[i][0] *= 0.8 / 1.1
        vertices[i][2] *= 0.8 / 1.1
    if smoothing is not None:
        objects[of]["smoothing"] = dict(smoothing)
    return manifest, objects


def signed_volume(mesh):
    """Six times the volume the faces enclose, negative when they look inwards."""
    v = [Vector(p) for p in mesh["vertices"]]
    return sum(v[f[0]].dot(v[f[i]].cross(v[f[i + 1]])) for f in mesh["faces"] for i in range(1, len(f) - 1))


def sunk(objects):
    vertices = objects["CubeShirt"]["mesh"]["vertices"]
    n = len(objects["CubeFigure"]["mesh"]["vertices"])
    middle = sorted({round(v[1], 6) for v in vertices[:n]})[1]  # the ring between the two bones: away from the ends
    return [i for i in range(n) if abs(vertices[i][1] - middle) < 1e-6 and vertices[i][0] > 0.0]


def red_pixels(shirt, body, on):
    """Renders the shirt's +X side, the body behind it red: how many pixels show the body."""
    scene = bpy.context.scene
    for obj, color in ((body, (1.0, 0.0, 0.0, 1.0)), (shirt, (0.0, 0.0, 1.0, 1.0))):
        mat = bpy.data.materials.new("flat")
        nodes = mat.node_tree
        nodes.nodes.clear()
        emission = nodes.nodes.new("ShaderNodeEmission")
        emission.inputs["Color"].default_value = color
        nodes.links.new(emission.outputs[0], nodes.nodes.new("ShaderNodeOutputMaterial").inputs[0])
        for slot in obj.material_slots:
            slot.material = mat
    for obj in scene.objects:
        obj.hide_render = obj not in (shirt, body)
        for m in obj.modifiers:
            m.show_render = {"SUBSURF": False, "SHRINKWRAP": on}.get(m.type, m.show_render)
    camera = bpy.data.objects.new("side", bpy.data.cameras.new("side"))
    camera.data.type, camera.data.ortho_scale = "ORTHO", 0.3
    camera.location, camera.rotation_euler = (1.0, 0.0, 0.1), (math.pi / 2, 0.0, math.pi / 2)
    scene.collection.objects.link(camera)
    scene.camera, scene.render.engine = camera, "CYCLES"
    scene.cycles.samples, scene.cycles.device, scene.cycles.use_denoising = 1, "CPU", False
    scene.view_settings.view_transform = "Raw"
    scene.render.resolution_x = scene.render.resolution_y = 64
    with tempfile.TemporaryDirectory() as tmp:
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = os.path.join(tmp, "side.png")
        bpy.ops.render.render(write_still=True)
        image = bpy.data.images.load(scene.render.filepath)
        pixels = image.pixels[:]
        bpy.data.images.remove(image)
    if not any(pixels[i + 2] > 0.5 for i in range(0, len(pixels), 4)):
        raise RuntimeError("the render does not show the shirt")
    return sum(pixels[i] > 0.5 for i in range(0, len(pixels), 4))


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    tmp = tempfile.mkdtemp(prefix="dbb-collide-")
    count = [0]

    def write(objs):
        count[0] += 1
        folder = os.path.join(tmp, f"package-{count[0]}")
        package.write_package(folder, *objs)
        return folder

    def fresh():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        return _ext.install()

    def load(objs, importer=None, **options):
        importer = importer or fresh()
        r = importer.import_package(write(objs), bpy.context, **options)
        return importer, r, {k: bpy.data.objects[o["object"]] for k, o in r["objects"].items()}

    def keepers(obj):
        return [(m.name, m.target.name if m.target else None) for m in obj.modifiers if m.type == "SHRINKWRAP"]

    def outside(obj, body):
        """How far each vertex of `obj` is from the surface of `body`, in cm, negative inside."""
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        out = []
        for v in evaluated_vertices(obj):  # Daz's axes and centimetres
            p = ev.matrix_world.inverted() @ (Vector((v[0], -v[2], v[1])) / 100.0)
            _ok, at, normal, _i = ev.closest_point_on_mesh(p)
            d = (p - at).length * 100.0
            out.append(-d if (p - at).dot(normal) < 0.0 else d)
        return out

    # --- what it does, at rest and in a pose
    objs = dressed()
    inside = sunk(objs[1])
    info["sunk"] = inside
    importer, r, o = load(objs, apply_daz_pose=False)
    shirt, body = o["CubeShirt"], o["CubeFigure"]
    info["modifiers"] = [(m.name, m.type) for m in shirt.modifiers]
    checks["after_the_armature"] = [m.type for m in shirt.modifiers][:2] == ["ARMATURE", "SHRINKWRAP"]
    checks["in_renders_only"] = [(m.show_render, m.show_viewport) for m in shirt.modifiers][1] == (True, False)
    seen = {on: red_pixels(shirt, body, on) for on in (True, False)}
    info["body seen through the shirt in a render, with and without"] = [seen[True], seen[False]]
    checks["rendered"] = seen[True] < 0.8 * seen[False]  # not 0: the moved corners leave the cube's edges bare
    checks["reported"] = r["objects"]["CubeShirt"].get("collision") == body.name and "collision" not in \
        r["objects"]["CubeFigure"] and not keepers(body) and not keepers(o["Hat"])
    arm = bpy.data.objects[r["armatures"]["CubeFigure"]]
    arm.pose.bones["upper"].rotation_mode = "XYZ"
    keeper = shirt.modifiers[1]
    for pose, x in (("rest", 0.0), ("posed", 0.35)):
        arm.pose.bones["upper"].rotation_euler = (x, 0.0, 0.0)
        keeper.show_viewport = True
        far, points = outside(shirt, body), evaluated_vertices(shirt)
        keeper.show_viewport = False
        without, plain = outside(shirt, body), evaluated_vertices(shirt)
        others = [i for i in range(len(points)) if without[i] > OFFSET_CM + TOL_CM]
        info[pose] = {"with": [far[i] for i in inside], "without": [without[i] for i in inside], "others": len(others)}
        checks[pose + "_pushed_out"] = all(abs(far[i] - OFFSET_CM) < 1e-3 for i in inside)
        checks[pose + "_negative_inside_without"] = all(without[i] < -0.1 for i in inside)
        checks[pose + "_others_stay"] = len(others) >= 6 and all(points[i] == plain[i] for i in others)
    keeper.show_viewport = True
    arm.pose.bones["upper"].rotation_euler = (0.0, 0.0, 0.0)

    # --- which object, and when none
    _, r, o = load(dressed({**SMOOTHING, "collision_item": "Hat"}))
    checks["another_object"] = keepers(o["CubeShirt"]) == [("Daz Collision", o["Hat"].name)]
    none = {
        "no_smoothing": (dressed(None), {}),
        "no_collision_item": (dressed({**SMOOTHING, "collide": False}), {}),
        "not_sent": (dressed({**SMOOTHING, "collision_item": None}), {}),
        "option_off": (dressed(), {"collision": False}),
    }
    for name, (objs, options) in none.items():
        _, r, o = load(objs, **options)
        checks["none_" + name] = not any(keepers(x) for x in o.values()) and not any(
            "kept out" in w for w in r["warnings"])
    objs = dressed({**SMOOTHING, "collision_item": "Hat"})
    objs[1]["Hat"]["smoothing"] = {**SMOOTHING, "collision_item": "CubeShirt"}
    _, r, o = load(objs)
    kept = keepers(o["CubeShirt"]) + keepers(o["Hat"])
    checks["no_circle"] = len(kept) == 1 and sum("is kept out of it" in w for w in r["warnings"]) == 1
    # an object that plays a cache: the cube figure, kept out of its hat
    manifest, objects = synth.add_cube_cache(*synth.cube_figure_package(sliders=True, animated=True))
    objects["CubeFigure"]["smoothing"] = {**SMOOTHING, "collision_item": "Hat"}
    folder = write((manifest, objects))
    synth.write_cube_cache(folder, manifest, objects)
    r = fresh().import_package(folder, bpy.context)
    mods = bpy.data.objects[r["objects"]["CubeFigure"]["object"]].modifiers
    checks["none_with_a_cache"] = mods[0].type == "MESH_CACHE" and "SHRINKWRAP" not in {m.type for m in mods}

    # --- the shirt alone: kept out of the figure in the scene; without one it comes in on its own
    alone = synth.cube_shirt_alone_package()
    alone[1]["CubeShirt"]["smoothing"] = dict(SMOOTHING)
    importer, r, o = load(synth.cube_figure_package())
    body = o["CubeFigure"]
    _, r, o = load(alone, importer)
    checks["alone_to_the_figure_in_the_scene"] = keepers(o["CubeShirt"]) == [("Daz Collision", body.name)]
    _, r, o = load(alone)
    checks["none_alone_without_a_figure"] = not keepers(o["CubeShirt"])

    # --- what the user did stays: a pose, then the whole package again as a new shape
    objs = dressed()
    importer, r, o = load(objs)
    shirt = o["CubeShirt"]
    shirt.modifiers["Daz Collision"].offset = 0.002
    posed = importer.import_package(write(synth.pose_update_package(*dressed(None))), bpy.context)
    done = importer.import_package(write(objs), bpy.context, update_figure=True)
    checks["update_keeps_the_users_value"] = posed.get("update") == "pose" and \
        done.get("update") == "shape" and len(keepers(shirt)) == 1 and \
        abs(shirt.modifiers["Daz Collision"].offset - 0.002) < 1e-7
    shirt.modifiers.remove(shirt.modifiers["Daz Collision"])
    importer.import_package(write(objs), bpy.context, update_figure=True)
    checks["update_does_not_bring_it_back"] = not keepers(shirt)

    # --- back to Daz Studio: a morph of the shirt, and a mesh of the user's own that has the modifier
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    clothing = importlib.import_module(_ext.MODULE + ".clothing")
    content = os.path.join(tmp, "content")
    os.makedirs(os.path.join(content, "data"), exist_ok=True)

    def sent(on):
        _, r, o = load(dressed(), apply_daz_pose=False, collision=on)
        shirt, body = o["CubeShirt"], o["CubeFigure"]
        key = shirt.shape_key_add(name="Mine", from_mix=False)
        for i, p in enumerate(key.data):
            p.co.z += 0.001 * (i % 3)
        key.value = 1.0
        files, _ = exporter.plan_export(bpy.context, shirt, content, os.path.join(tmp, "back"), shape_keys=["Mine"],
                                        export_pose=False)
        for _path, data in files:
            data.pop("asset_info", None)  # when it was written
        own = bpy.data.objects.new("Own", shirt.data.copy())
        bpy.context.scene.collection.objects.link(own)
        for k in [k for k in own.keys() if k.startswith("dbb_")]:
            del own[k]
        own.shape_key_clear()
        if on:
            collide = importlib.import_module(_ext.MODULE + ".collide")
            collide.add(own, body)
        for m in shirt.modifiers[:] + own.modifiers[:]:
            m.show_viewport = True  # the user turned it on
        mesh, _materials = clothing.clothing_mesh(bpy.context, own, body, [], clothing.uber.Pictures(tempfile.gettempdir()))
        shown = [m.show_viewport for m in own.modifiers]
        ev = own.evaluated_get(bpy.context.evaluated_depsgraph_get())
        pushed = [tuple(v.co) for v in ev.data.vertices] != [tuple(v.co) for v in own.data.vertices]
        duf, _source = clothing.dson.prop_duf("/own.duf", "Own", "Own", mesh, _materials, modified="2026-12-29T00:00:00Z")
        return {"morph": [d for _path, d in files], "clothing": duf, "shown": shown, "pushed": pushed}

    on, off = sent(True), sent(False)
    checks["morph_back_is_the_same"] = bool(on["morph"]) and on["morph"] == off["morph"]
    checks["clothing_back_is_the_same"] = on["clothing"] == off["clothing"]
    checks["negative_the_modifier_moves_it"] = on["pushed"] and not off["pushed"] and on["shown"] == [True]

    # saved and opened again it works the same
    _, r, o = load(dressed(), apply_daz_pose=False)
    o["CubeShirt"].modifiers["Daz Collision"].show_viewport = True
    name, want = o["CubeShirt"].name, evaluated_vertices(o["CubeShirt"])
    path = os.path.join(tmp, "saved.blend")
    bpy.ops.wm.save_as_mainfile(filepath=path)
    bpy.ops.wm.open_mainfile(filepath=path)
    checks["saved"] = os.path.isfile(path) and max_error(evaluated_vertices(bpy.data.objects[name]), want) < TOL_CM
    _ext.finish(args, checks, info)


main()
