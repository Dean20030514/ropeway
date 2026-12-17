# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 4b live checks, inside Blender: install the extension into this run's throwaway profile, build a known
scene with planted problems for check_scene, save it, write truth.json, then listen as a user's Blender would.

Started by `cargo xtask accept blender 4b` (xtask/src/accept/blender4b.rs) and the Python drivers built on
tests/blender/accept_item4b.py only (they set a temporary BLENDER_USER_RESOURCES; this script refuses to install
anywhere else):
  window:     blender --factory-startup --no-window-focus --python item4b_scene.py
  background: blender -b --factory-startup --python item4b_scene.py --command dbmcp --max-seconds N --allow-python
DBMCP_TEST_DIR is this Blender's folder in the run. With a window, a test timer plays the user through trigger files in
that folder: `allow-python` clicks the sidebar switch, `stop` quits Blender.
Rules: protocol/SPEC.md B6 to B12 (named by xtask/src/accept/blender4b.rs, which checks what this script sets up).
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

DIR = os.environ["DBMCP_TEST_DIR"]
MODULE = "bl_ext.user_default.dazblender_mcp"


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


def mesh_object(name, make, location, mesh_name=None, material=None):
    bm = bmesh.new()
    make(bm)
    me = bpy.data.meshes.new(mesh_name or name)
    bm.to_mesh(me)
    bm.free()
    obj = bpy.data.objects.new(name, me)
    obj.location = location
    if material is not None:
        me.materials.append(material)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def cube(size):
    return lambda bm: bmesh.ops.create_cube(bm, size=size)


def build_scene():
    """Factory startup (Cube with Material, Camera, Light) plus objects for the tools, and one planted problem of
    each kind check_scene looks for. Every other object is clean, so anything else it reports is a false positive."""
    scene, layer = bpy.context.scene, bpy.context.view_layer
    scene.render.resolution_x, scene.render.resolution_y, scene.render.resolution_percentage = 640, 360, 100
    scene.cycles.device = "CPU"
    scene.cycles.samples = 1000000  # with adaptive sampling off, only the time limit ends a Cycles render (B11)
    scene.cycles.use_adaptive_sampling = False
    shared = bpy.data.materials.new("Shared Mat")
    custom = bpy.data.materials.new("Custom Mat")  # a node setup of its own: Emission on the output (B10)
    tree = custom.node_tree
    for node in list(tree.nodes):
        if node.type == "BSDF_PRINCIPLED":
            tree.nodes.remove(node)
    emission = tree.nodes.new("ShaderNodeEmission")
    output = next(n for n in tree.nodes if n.type == "OUTPUT_MATERIAL")
    tree.links.new(emission.outputs["Emission"], output.inputs["Surface"])

    mesh_object("Plain Ball", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.5),
                (-3.0, 0.0, 0.5))  # no_material
    mesh_object("Scaled Box", cube(1.0), (3.0, 3.0, 0.5), material=shared).scale = (2.0, 2.0, 2.0)  # unapplied_scale
    mesh_object("Mirror", cube(1.0), (-3.0, 3.0, 0.5), material=shared).scale = (-1.0, 1.0, 1.0)  # negative scale
    mesh_object("Rock", cube(0.5), (0.0, 6.0, 0.25), "Rock Mesh", shared)
    mesh_object("Rock.001", cube(0.5), (1.0, 6.0, 0.25), "Rock Mesh B", shared)  # duplicate_names
    mesh_object("Open Plane", lambda bm: bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=1.0),
                (0.0, -3.0, 0.0), material=shared)  # non_manifold: open edges

    def wire(bm):
        a, b = bm.verts.new((0.0, 0.0, 0.0)), bm.verts.new((1.0, 0.0, 0.0))
        bm.edges.new((a, b))
    mesh_object("Wire Thing", wire, (0.0, 4.0, 0.0))  # non_manifold: a wire edge (no faces: needs no material)
    multi = mesh_object("Multi Slot", cube(1.0), (5.0, 0.0, 0.5), material=shared)
    multi.data.materials.append(custom)
    mesh_object("Child", cube(0.5), (1.0, -1.0, 2.0), material=shared)
    bpy.data.meshes.new("Orphan Mesh")  # unused_data
    bpy.data.materials.new("Unused Mat")  # unused_data

    file_output = None
    try:  # a compositor File Output node render_image must keep from writing (B11)
        group = bpy.data.node_groups.new("MCP Compositor", "CompositorNodeTree")
        scene.compositing_node_group = group
        layers = group.nodes.new("CompositorNodeRLayers")
        node = group.nodes.new("CompositorNodeOutputFile")
        folder = os.path.join(DIR, "file-output")
        for attr in ("directory", "base_path"):
            if hasattr(node, attr):
                setattr(node, attr, folder + os.sep)
                break
        group.links.new(layers.outputs["Image"], node.inputs[0])
        scene.render.use_compositing = True
        file_output = folder
    except Exception:
        traceback.print_exc()

    for obj in scene.objects:
        obj.select_set(False)
    main = bpy.data.objects["Cube"]
    main.select_set(True)
    layer.objects.active = main
    layer.update()
    return file_output


def add_images():
    """Image data-blocks that read files (fake users, so unused_data leaves them out): one absolute and present, one
    absolute and missing, one relative and missing. Added after the first save, so '//' means the run folder."""
    present = os.path.join(DIR, "abs_tex.png")
    pixels = bpy.data.images.new("tmp", 4, 4)
    pixels.save_render(present)  # the scene's output format: PNG at factory settings
    bpy.data.images.remove(pixels)
    for name, path in (("Abs Tex", None), ("Missing Tex", os.path.join(DIR, "nope", "missing.png")),
                       ("Missing Rel", "//textures/missing_rel.png")):
        image = bpy.data.images.load(present, check_existing=False)
        image.name = name
        if path:
            image.filepath_raw = path  # no reload: the block keeps its pixels and reads a missing file
        image.use_fake_user = True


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


def unused_before():
    """Data-blocks Blender's factory startup itself leaves without users (5.2 and 5.3: the material 'Dots Stroke'),
    read before anything is planted: check_scene reports them too."""
    found = []
    for kind in ("meshes", "materials", "images", "textures", "node_groups", "actions", "cameras", "lights",
                 "curves", "worlds", "armatures", "fonts"):
        found += [[kind, b.name] for b in getattr(bpy.data, kind) if b.users == 0 and not b.use_fake_user]
    return found


def main():
    try:
        install()
        factory_unused = unused_before()
        file_output = build_scene()
        view = bpy.context.preferences.view  # this throwaway profile only:
        view.use_save_prompt = False  # quit without asking
        view.show_splash = False
        blend = os.path.join(DIR, "item4b.blend")
        bpy.ops.wm.save_as_mainfile(filepath=blend, check_existing=False)
        add_images()
        bpy.ops.wm.save_mainfile(filepath=blend)
        if not bpy.app.background:
            with bpy.context.temp_override(**window_override()):
                bpy.ops.ed.undo_push(message="item4b scene")
            bpy.app.timers.register(test_timer, first_interval=0.5, persistent=True)
        truth = {"pid": os.getpid(), "version": bpy.app.version_string, "file": bpy.data.filepath,
                 "file_output": file_output, "factory_unused": factory_unused,
                 "images": {i.name: [i.source, i.filepath] for i in bpy.data.images}}
        with open(os.path.join(DIR, "truth.json"), "w", encoding="utf-8") as f:
            json.dump(truth, f, ensure_ascii=False, indent=1)
    except Exception:
        done("setup.error", traceback.format_exc())
        raise


main()
