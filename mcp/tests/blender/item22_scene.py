# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 22 live checks, inside Blender: install the extension into this run's throwaway profile, build a known
scene for set_modifiers and edit_shader, find out what Blender itself does where the checks depend on it, save it,
write truth.json, then listen as a user's Blender would.

Started by `cargo xtask accept blender 22` only (it sets a temporary BLENDER_USER_RESOURCES; this script refuses to
install anywhere else):
  window:     blender --factory-startup --no-window-focus --python item22_scene.py
  background: blender -b --factory-startup --python item22_scene.py --command dbmcp --max-seconds N --allow-python
ROPEWAY_TEST_DIR is this Blender's folder in the run. With a window, a test timer plays the user through trigger files in
that folder: `allow-python` clicks the sidebar switch, `stop` quits Blender.

truth.json "probes": Blender's own behaviour, found on a scratch object before the file is saved (it is removed again):
  move_refused      the first type of MOVE_CANDIDATES that ObjectModifiers.move refuses to put behind a Subdivision
                    modifier, with Blender's message; "Order" has it first in its stack ("Held"), or no such modifier.
  copy_control      object.modifier_copy of a Subdivision modifier in the context the extension uses (an override
                    holding the object): it must copy, or the next probe means nothing.
  uncopyable        the first type of COPY_CANDIDATES (Blender allows one per object) that modifier_copy does not copy;
                    "Phys" has it ("Physics"), or no such modifier.
  armature_pointer  an Armature modifier's object set to a mesh: whether Blender raises, or takes it; then set to an
                    armature.
Rules: protocol/SPEC.md B20 and B21 (named by `cargo xtask accept blender 22`, which checks what this script sets up).
"""

import json
import os
import subprocess
import sys
import traceback

import addon_utils
import bmesh
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

DIR = os.environ["ROPEWAY_TEST_DIR"]
MODULE = "bl_ext.user_default.dazblender_mcp"
# types that may need the original mesh: Blender keeps them above modifiers that make new geometry
MOVE_CANDIDATES = ("SOFT_BODY", "HOOK", "EXPLODE", "MESH_CACHE", "SURFACE_DEFORM", "MESH_DEFORM", "LAPLACIANDEFORM",
                   "CAST", "SMOOTH")
COPY_CANDIDATES = ("COLLISION", "SOFT_BODY", "CLOTH", "DYNAMIC_PAINT")  # one per object


def install():
    """Copy the assembled extension into the throwaway user repository and enable it."""
    user = os.path.normcase(os.path.abspath(bpy.utils.resource_path("USER")))
    throwaway = os.environ.get("BLENDER_USER_RESOURCES")
    if not throwaway or not user.startswith(os.path.normcase(os.path.abspath(throwaway))):
        raise RuntimeError(f"refusing to install outside a throwaway profile: {user}")
    repo = bpy.utils.user_resource("EXTENSIONS", path="user_default", create=True)
    # the repository's extension, assembled by cargo xtask (plan item 36)
    subprocess.run(["cargo", "xtask", "build-blender-ext", "--out", repo], cwd=ROOT, check=True)
    errors = []
    addon_utils.enable(MODULE, default_set=True, handle_error=lambda ex: errors.append(repr(ex)))
    if errors or MODULE not in sys.modules:
        raise RuntimeError(f"enabling {MODULE} failed: {errors}")


def mesh_object(name, size, location, mesh_name=None, materials=(), collection=None):
    """A cube of edge `size` (8 vertices, 6 faces)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    me = bpy.data.meshes.new(mesh_name or name)
    bm.to_mesh(me)
    bm.free()
    for material in materials:
        me.materials.append(material)
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    (collection or bpy.context.scene.collection).objects.link(obj)
    return obj


def modifier(obj, name, kind, **settings):
    md = obj.modifiers.new(name, kind)
    for key, value in settings.items():
        setattr(md, key, value)
    return md


def applied_object(mat_a, mat_b):
    """The mesh whose applies and rollbacks are checked: a cube with two materials on alternate faces, two UV maps,
    two vertex groups with weights and a point attribute."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    bmesh.ops.create_cube(bm, size=2.0, calc_uvs=True)
    second = bm.loops.layers.uv.new("Second UV")
    for i, face in enumerate(bm.faces):
        face.material_index = i % 2
        for loop in face.loops:
            u, v = loop[uv].uv
            loop[second].uv = (0.5 * u + 0.25, 0.5 * v)
    me = bpy.data.meshes.new("Applied Mesh")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat_a)
    me.materials.append(mat_b)
    heat = me.attributes.new("heat", "FLOAT", "POINT")
    for i, item in enumerate(heat.data):
        item.value = 0.1 * i
    obj = bpy.data.objects.new("Applied", me)
    obj.location = (0.0, -4.0, 1.0)
    bpy.context.scene.collection.objects.link(obj)
    obj.vertex_groups.new(name="Top").add([v.index for v in me.vertices if v.co.z > 0], 1.0, "REPLACE")
    obj.vertex_groups.new(name="All").add([v.index for v in me.vertices], 0.5, "REPLACE")
    return obj


# ---------------------------------------------------------------- what Blender itself does

def clear(obj):
    for md in list(obj.modifiers):
        obj.modifiers.remove(md)


def copied(obj, name):
    """object.modifier_copy of `name` as the extension calls it: in the 3D viewport's context (with a window) and an
    override holding the object."""
    before = len(obj.modifiers)
    context = {} if bpy.app.background else window_override()
    try:
        with bpy.context.temp_override(**context, object=obj):
            result, raised = sorted(bpy.ops.object.modifier_copy(modifier=name)), None
    except RuntimeError as e:
        result, raised = [], str(e).strip()
    return {"result": result, "raised": raised, "new": len(obj.modifiers) - before}


def probe(rig, other):
    out = {"move_refused": None, "move_tried": {}, "copy_control": None, "uncopyable": None, "copy_tried": {},
           "armature_pointer": None}
    obj = mesh_object("Probe", 1.0, (0.0, 0.0, -10.0))
    me = obj.data
    try:
        for kind in MOVE_CANDIDATES:
            clear(obj)
            modifier(obj, "Subdivision", "SUBSURF")
            try:
                held = obj.modifiers.new("Held", kind)
            except (RuntimeError, TypeError) as e:
                out["move_tried"][kind] = f"not added: {e}"
                continue
            if held is None:
                out["move_tried"][kind] = "not added"
                continue
            names = [m.name for m in obj.modifiers]
            if names.index("Held"):
                try:
                    obj.modifiers.move(names.index("Held"), 0)
                except RuntimeError as e:
                    out["move_tried"][kind] = f"could not go first: {str(e).strip()}"
                    continue
            try:
                obj.modifiers.move(0, 1)  # behind the Subdivision modifier
            except RuntimeError as e:
                message = str(e).strip()
                out["move_tried"][kind] = message
                if [m.name for m in obj.modifiers] == ["Held", "Subdivision"]:
                    out["move_refused"] = {"type": kind, "message": message}
                    break
                continue
            out["move_tried"][kind] = "moved"
        clear(obj)
        modifier(obj, "Subdivision", "SUBSURF")
        out["copy_control"] = copied(obj, "Subdivision")
        if out["copy_control"]["new"] == 1:  # copying works in this context, so a type it does not copy is Blender's
            for kind in COPY_CANDIDATES:
                clear(obj)
                try:
                    made = obj.modifiers.new("Physics", kind)
                except (RuntimeError, TypeError) as e:
                    out["copy_tried"][kind] = f"not added: {e}"
                    continue
                if made is None:
                    out["copy_tried"][kind] = "not added"
                    continue
                got = copied(obj, "Physics")
                out["copy_tried"][kind] = got
                if got["new"] == 0:
                    out["uncopyable"] = dict(got, type=kind)
                    break
        clear(obj)
        arm = obj.modifiers.new("Arm", "ARMATURE")
        try:
            arm.object = other
            raised = None
        except (TypeError, ValueError, AttributeError, RuntimeError) as e:
            raised = f"{type(e).__name__}: {e}"
        out["armature_pointer"] = {"to_mesh_raised": raised,
                                   "to_mesh_object": arm.object.name if arm.object is not None else None}
        arm.object = rig
        out["armature_pointer"]["to_armature_object"] = arm.object.name if arm.object is not None else None
    finally:
        bpy.data.objects.remove(obj)
        bpy.data.meshes.remove(me)
    return out


# ---------------------------------------------------------------- the scene

def build_scene():
    """Factory startup (Cube with Material, Camera, Light) plus one object or material per case of the checks."""
    scene, layer = bpy.context.scene, bpy.context.view_layer
    mat_a, mat_b = bpy.data.materials.new("Mat A"), bpy.data.materials.new("Mat B")
    paint, shared = bpy.data.materials.new("Paint"), bpy.data.materials.new("Shared Paint")
    bpy.data.materials.new("All Nodes").use_fake_user = True  # in no slot: its fake user keeps it

    stack = mesh_object("Stack", 2.0, (0.0, 0.0, 1.0))  # add, set, move, remove, object pointers
    modifier(stack, "Subdivision", "SUBSURF", levels=1, render_levels=2)
    modifier(stack, "Bevel", "BEVEL", width=0.05)
    modifier(stack, "Mirror", "MIRROR")
    target = bpy.data.objects.new("Target", None)
    target.location = (0.0, 4.0, 0.0)
    scene.collection.objects.link(target)
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig"))
    rig.location = (4.0, 0.0, 0.0)
    scene.collection.objects.link(rig)
    other = mesh_object("Other Mesh", 0.5, (-4.0, 0.0, 0.25))

    applied = applied_object(mat_a, mat_b)  # apply, rollbacks
    modifier(applied, "Subdivision", "SUBSURF", levels=1, render_levels=1)
    modifier(applied, "Bevel", "BEVEL", width=0.1, segments=1)
    modifier(applied, "Armature", "ARMATURE")  # no armature object: Blender calls it disabled and does not apply it

    keys = mesh_object("Keys", 1.0, (4.0, -4.0, 0.5))  # apply refused: shape keys
    keys.shape_key_add(name="Basis")
    keys.shape_key_add(name="Smile")
    modifier(keys, "Subdivision", "SUBSURF", levels=1)
    twin = mesh_object("Twin A", 1.0, (-4.0, -4.0, 0.5), "Twin Mesh")  # apply refused: a shared mesh
    modifier(twin, "Subdivision", "SUBSURF", levels=1)
    twin_b = bpy.data.objects.new("Twin B", twin.data)
    twin_b.location = (-4.0, -6.0, 0.5)
    scene.collection.objects.link(twin_b)
    hidden = mesh_object("Hidden", 1.0, (8.0, 0.0, 0.5))  # the eye icon (hide_set): measured
    modifier(hidden, "Subdivision", "SUBSURF", levels=1)
    off = mesh_object("No Viewport", 1.0, (8.0, 2.0, 0.5))  # disabled in viewports (hide_viewport): measured
    modifier(off, "Subdivision", "SUBSURF", levels=1)
    off.hide_viewport = True
    excluded_coll = bpy.data.collections.new("Excluded Coll")  # apply refused: not in the view layer
    scene.collection.children.link(excluded_coll)
    excluded = mesh_object("Excluded", 1.0, (8.0, 4.0, 0.5), collection=excluded_coll)
    modifier(excluded, "Subdivision", "SUBSURF", levels=1)

    mesh_object("Painted", 1.0, (-8.0, 0.0, 0.5), materials=[paint])  # edit_shader on a material of one object
    mesh_object("Share A", 1.0, (-8.0, 2.0, 0.5), materials=[shared])  # and of two
    mesh_object("Share B", 1.0, (-8.0, 4.0, 0.5), materials=[shared])

    found = probe(rig, other)
    order = mesh_object("Order", 1.0, (12.0, 0.0, 0.5))  # a move Blender refuses
    modifier(order, "Subdivision", "SUBSURF", levels=1)
    if found["move_refused"]:
        modifier(order, "Held", found["move_refused"]["type"])
        names = [m.name for m in order.modifiers]
        if names.index("Held"):
            order.modifiers.move(names.index("Held"), 0)
    phys = mesh_object("Phys", 1.0, (12.0, 2.0, 0.5))  # a modifier Blender cannot copy
    if found["uncopyable"]:
        modifier(phys, "Physics", found["uncopyable"]["type"])
    modifier(phys, "Subdivision", "SUBSURF", levels=1)

    layer.update()
    layer.layer_collection.children["Excluded Coll"].exclude = True
    hidden.hide_set(True)  # the eye icon: the object stays in the view layer
    layer.update()
    return found


def window_override():
    window = bpy.context.window_manager.windows[0]
    for area in window.screen.areas:
        if area.type == "VIEW_3D":
            region = next(r for r in area.regions if r.type == "WINDOW")
            return {"window": window, "screen": window.screen, "area": area, "region": region}
    return {"window": window, "screen": window.screen}


def done(name, value=""):
    with open(os.path.join(DIR, name), "w", encoding="utf-8") as f:
        f.write(value)


def test_timer():
    for name in ("allow-python", "stop"):
        trigger = os.path.join(DIR, name)
        if not os.path.exists(trigger):
            continue
        os.remove(trigger)
        try:
            with bpy.context.temp_override(**window_override()):
                if name == "allow-python":
                    bpy.ops.dbmcp.allow_python()  # the sidebar button the user clicks
                    done("allow-python.done")
                else:
                    bpy.ops.wm.quit_blender()
        except Exception:
            done(name + ".error", traceback.format_exc())
    return 0.2


def main():
    try:
        install()
        found = build_scene()
        view = bpy.context.preferences.view  # this throwaway profile only:
        view.use_save_prompt = False  # quit without asking
        view.show_splash = False
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(DIR, "item22.blend"), check_existing=False)
        if not bpy.app.background:
            with bpy.context.temp_override(**window_override()):
                bpy.ops.ed.undo_push(message="item22 scene")
            bpy.app.timers.register(test_timer, first_interval=0.5, persistent=True)
        layer = bpy.context.view_layer
        truth = {"pid": os.getpid(), "version": bpy.app.version_string, "file": bpy.data.filepath, "probes": found,
                 "stacks": {o.name: [m.name for m in o.modifiers] for o in bpy.data.objects if len(o.modifiers)},
                 "in_view_layer": {n: n in layer.objects for n in ("Hidden", "No Viewport", "Excluded")}}
        with open(os.path.join(DIR, "truth.json"), "w", encoding="utf-8") as f:
            json.dump(truth, f, ensure_ascii=False, indent=1)
    except Exception:
        done("setup.error", traceback.format_exc())
        raise


main()
