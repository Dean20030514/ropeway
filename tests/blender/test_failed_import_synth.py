# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 75.5 on generated data: an import that fails part-way leaves Blender as it was, on all three ways in (Daz
Studio's Send to Blender, File > Import, the AI tool import_daz_package). Failures are planted before, between and
after the importer's steps; what must come back: every data-block, the armature a shirt sent alone is attached to (its
bones, limits, poses, drivers and properties, spec/FORMAT.md "Fitted to a figure not in the package"), the scene
settings, the selection, the active object and the mode. Negative control: without the taking back, each differs. An
update (plan item 88) says "nothing was changed" only when it was refused before its first change, whatever stopped it.

Run: cargo xtask blender-run --version all tests/blender/test_failed_import_synth.py
No Daz content involved (crates/dbb-synth). That one more undo then takes back the user's own last step needs a window:
cargo xtask accept blender 5a.
"""

import importlib
import os
import shutil
import sys
import tempfile
import types

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

DATA = ("objects", "meshes", "armatures", "shape_keys", "materials", "node_groups", "images", "collections", "worlds",
        "actions", "cameras", "lights", "hair_curves")


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def numbers(values):
    return [round(float(v), 5) + 0.0 for v in values]


def matrix(m):
    return numbers(v for row in m for v in row)


def drivers(block):
    ad = getattr(block, "animation_data", None)
    if ad is None:
        return None
    return sorted([fc.data_path, fc.array_index, fc.driver.expression,
                   [[v.name, v.type] + [[t.id.name if t.id else None, t.data_path, t.bone_target, t.transform_type,
                                         t.transform_space, t.rotation_mode] for t in v.targets]
                    for v in fc.driver.variables]] for fc in ad.drivers)


def constraint(c):
    out = [c.name, c.type, c.mute]
    if c.type == "LIMIT_ROTATION":
        out += numbers((c.min_x, c.max_x, c.min_y, c.max_y, c.min_z, c.max_z)) + [c.owner_space, c.euler_order]
    return out


def look(obj):
    out = {"matrix": matrix(obj.matrix_world), "parent": obj.parent and obj.parent.name, "data": obj.data and obj.data.name,
           "collections": sorted(c.name for c in obj.users_collection), "hidden": [obj.hide_get(), obj.hide_render],
           "modifiers": [[m.name, m.type] for m in obj.modifiers],
           "properties": {k: str(obj[k]) for k in sorted(obj.keys())}, "drivers": drivers(obj)}
    if obj.type == "MESH":
        keys = obj.data.shape_keys
        out["mesh"] = [len(obj.data.vertices), sorted(a.name for a in obj.data.attributes),
                       [m and m.name for m in obj.data.materials],
                       [[k.name, round(k.value, 6)] for k in keys.key_blocks] if keys else None,
                       drivers(keys) if keys else None]
    if obj.type == "ARMATURE":
        out["bones"] = {b.name: [matrix(b.matrix_local), round(b.length, 5), b.parent and b.parent.name, b.use_deform,
                                 b.hide, sorted(c.name for c in b.collections), sorted(b.keys())] for b in obj.data.bones}
        out["pose"] = {pb.name: [matrix(pb.matrix_basis), pb.rotation_mode, [constraint(c) for c in pb.constraints]]
                       for pb in obj.pose.bones}
    return out


def state():
    """What a failed import must not change, by name."""
    context, scene = bpy.context, bpy.context.scene
    context.view_layer.update()
    active = context.view_layer.objects.active
    render, view = scene.render, scene.view_settings
    out = {"data": {n: sorted([b.name, b.session_uid, b.users, b.use_fake_user] for b in getattr(bpy.data, n))
                    for n in DATA},
           "objects": {o.name: look(o) for o in scene.objects},
           "selected": sorted(o.name for o in context.view_layer.objects if o.select_get()),
           "active": active and active.name, "mode": context.mode,
           "scene": [scene.camera and scene.camera.name, scene.world and scene.world.name, scene.frame_start,
                     scene.frame_end, scene.frame_current, render.fps, round(render.fps_base, 6), render.resolution_x,
                     render.resolution_y, round(render.pixel_aspect_x, 6), round(render.pixel_aspect_y, 6),
                     round(view.exposure, 6), scene.eevee.use_raytracing],
           "children": sorted(c.name for c in scene.collection.children)}
    if getattr(scene, "cycles", None) is not None:
        out["scene"].append(scene.cycles.transparent_max_bounces)
    return out


def differences(a, b, path=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b)) for d in differences(a.get(k), b.get(k), f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{path}/{i}")]
    return [] if a == b else [f"{path}: {str(a)[:120]} -> {str(b)[:120]}"]


class Planted:
    """`name` of `where` (a module) replaced by one that fails with `error`: `before` it runs, else right after call
    number `call`."""

    def __init__(self, where, name, call=1, before=False, error=RuntimeError):
        self.where, self.name, self.call, self.before, self.calls = where, name, call, before, 0
        self.error = error

    def __enter__(self):
        self.real = getattr(self.where, self.name)

        def fail(*a, **k):
            self.calls += 1
            if self.before:
                raise self.error("planted failure")
            out = self.real(*a, **k)
            if self.calls == self.call:
                raise self.error("planted failure")
            return out

        setattr(self.where, self.name, fail)
        return self

    def __exit__(self, *_exc):
        setattr(self.where, self.name, self.real)


def by_link(manifest):
    ok, message, _warnings = module("link").import_request({"manifest": manifest, "options": {}})
    return None if ok else message


def by_menu(manifest):
    try:
        done = bpy.ops.import_scene.dbb_package(filepath=manifest)
    except RuntimeError as e:  # an ERROR report of a cancelled operator
        return str(e)
    return None if done == {"FINISHED"} else str(done)


def by_tool(manifest):
    tools = module("ai")
    try:
        module("ai.transfer").import_daz_package(types.SimpleNamespace(arguments={"manifest": manifest}))
    except tools.ToolError as e:
        return str(e)
    except Exception as e:  # the taking back itself failed (view_layer.objects held None after a removal)
        return f"not a refusal of the tool: {type(e).__name__}: {e}"
    return None


WAYS = {"link": by_link, "menu": by_menu, "tool": by_tool}


def shirt_package():
    """The shirt sent alone, changing all it can on the figure's armature: a bone with limits, and a control another
    one reads through a spline, which gets a hidden property of the armature with a driver (importer.add_correctives)."""
    manifest, objects = synth.cube_shirt_alone_package()
    shirt = synth.add_rotation_limits(objects["CubeShirt"], {"flap": {"x": [-10.0, 30.0]}})
    fix = shirt["controls"][0]
    tip = fix["inputs"][0]
    shirt["controls"].insert(0, dict(fix, id="TipSum:Value", label="Tip Sum", min=-1000.0, max=1000.0, clamped=False,
                                     inputs=[{"op": "add", "source": tip["source"], "scalar": 1.0, "addend": 0.0}]))
    tip["source"] = {"control": "TipSum:Value"}
    objects["CubeShirt"] = shirt
    return manifest, objects


def user_scene(figure=None):
    """A scene with the user's own things: a cube with a material, a camera, a world, their frame range; with `figure`
    (a package folder) that figure too, posed, with a driver of theirs that reads a bone below the one it moves
    (importer.read_channels_below changes how). The cube is active and selected."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    importer = _ext.install()
    scene = bpy.context.scene
    rig = None
    if figure:
        r = importer.import_package(figure, bpy.context)
        rig = bpy.data.objects[r["armatures"]["CubeFigure"]]
        rig.pose.bones["upper"].rotation_euler[0] = 0.3
        driver = rig.pose.bones["upper"].driver_add("rotation_euler", 2).driver
        driver.type, var = "AVERAGE", driver.variables.new()
        var.name, var.type = "tip", "TRANSFORMS"
        target = var.targets[0]
        target.id, target.bone_target, target.transform_type, target.transform_space = rig, "tip", "ROT_Z", "LOCAL_SPACE"
    me = bpy.data.meshes.new("Mine")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    me.materials.append(bpy.data.materials.new("My Material"))
    mine = bpy.data.objects.new("Mine", me)
    scene.collection.objects.link(mine)
    cam = bpy.data.objects.new("My Camera", bpy.data.cameras.new("My Camera"))
    scene.collection.objects.link(cam)
    scene.camera, scene.world = cam, bpy.data.worlds.new("My World")
    scene.frame_start, scene.frame_end, scene.frame_current = 5, 60, 17
    scene.render.resolution_x, scene.render.resolution_y = 640, 480
    bpy.context.view_layer.update()
    for o in scene.objects:
        o.select_set(o == mine)
    bpy.context.view_layer.objects.active = mine
    bpy.context.view_layer.update()
    return importer, rig


def main():
    args = _ext.script_args()
    checks, info = {}, {"messages": {}, "left": {}}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:

        def write(name, made):
            folder = os.path.join(tmp, name)
            package.write_package(folder, *made)
            return folder

        whole = write("whole", synth.cube_figure_package(shirt=True))
        lights = write("lights", synth.add_cube_lights(*synth.cube_figure_package()))
        figure = write("figure", synth.cube_figure_package())
        manifest, objects = synth.cube_figure_package()
        for m in objects["CubeFigure"]["materials"]:
            m["properties"]["Base Color"]["value"] = [0.1, 0.2, 0.7]
        repainted = write("repainted", (manifest, objects))
        alone = write("alone", shirt_package())
        # (label, package, figure in the scene first, module, function, arguments of Planted)
        cases = [("no_file", os.path.join(tmp, "missing"), None, None, None, {}),
                 ("bones_made", whole, None, "importer", "build_armature", {}),
                 ("meshes_made", whole, None, "importer", "setup_grafts", {"before": True}),
                 ("world_set", lights, None, "lighting", "set_world", {}),
                 ("almost_done", whole, None, "importer", "set_slider_values", {}),
                 ("shirt_bones", alone, figure, "importer", "merge_bones", {}),
                 ("shirt_limits", alone, figure, "importer", "add_limits", {}),
                 ("shirt_posed", alone, figure, "importer", "pose_attached_bones", {}),
                 ("shirt_drivers", alone, figure, "importer", "add_correctives", {})]
        for label, folder, first, where, name, how in cases:
            for way, run in WAYS.items():
                if way == "tool" and label == "no_file":
                    continue  # refused before the import (rule B13)
                key = f"{label}_{way}"
                user_scene(first)
                before = state()
                manifest = os.path.join(folder, "manifest.json")
                if where is None:
                    message = run(manifest)
                else:
                    with Planted(module(where), name, **how) as planted:
                        message = run(manifest)
                    checks[f"{key}_reached"] = planted.calls >= 1 and "planted failure" in (message or "")
                left = differences(before, state())
                info["messages"][key], info["left"][key] = message, left[:6]
                checks[f"{key}_leaves_nothing"] = message is not None and left == []
                checks[f"{key}_says_so"] = "nothing was changed" in (message or "")

        # the shirt changes all of that when nothing fails
        importer, rig = user_scene(figure)
        before = look(rig)
        importer.import_package(alone, bpy.context)
        after = look(rig)
        changed = {"bone": after["bones"].keys() - before["bones"].keys() == {"flap"},
                   "limits": len(after["pose"]["flap"][2]) == 1,
                   "hidden property": len(after["properties"].keys() - before["properties"].keys()) == 1,
                   "driver": len(after["drivers"]) == len(before["drivers"]) + 1,
                   "driver variable": not all(d in after["drivers"] for d in before["drivers"])}
        info["shirt_changes"] = changed
        checks["shirt_changes_the_armature"] = all(changed.values())

        # the shirt attaches after the failures as if they had not happened: nothing of theirs is in its way
        importer, rig = user_scene(figure)
        with Planted(importer, "add_correctives"):
            by_link(os.path.join(alone, "manifest.json"))
        r = importer.import_package(alone, bpy.context)
        checks["shirt_attaches_afterwards"] = r["armatures"] == {} and not r["warnings"] and "flap" in rig.data.bones

        # Edit Mode: an import that fails leaves it, a wrong file does not
        for label, plant in (("edit_mode", True), ("edit_mode_no_file", False)):
            importer, _rig = user_scene()
            bpy.ops.object.mode_set(mode="EDIT")
            before = state()
            if plant:
                with Planted(importer, "setup_grafts", before=True):
                    message = by_menu(os.path.join(whole, "manifest.json"))
            else:
                message = by_menu(os.path.join(tmp, "missing", "manifest.json"))
            left = differences(before, state())
            info["left"][label] = left[:6]
            checks[f"{label}_kept"] = message is not None and left == []

        # an update that fails part-way cannot be taken back in full: it says so (spec/SERVER.md B13)
        posed = write("posed", synth.cube_posed_package(0))
        update = write("update", synth.pose_update_package(*synth.cube_posed_package(9)))
        for way, run in WAYS.items():
            user_scene(posed)
            with Planted(module("update"), "_keep_pose"):
                message = run(os.path.join(update, "manifest.json"))
            info["messages"][f"update_{way}"] = message
            checks[f"update_{way}_says_partly"] = "partly changed" in (message or "") \
                and "nothing was changed" not in (message or "")

        # ... also when it is the importer's own kind of refusal that comes too late (plan item 88)
        def failure(folder, options):
            """(message, clean) of an import that fails."""
            rollback = module("rollback")
            try:
                rollback.import_package(rollback.Snapshot(bpy.context), folder, bpy.context, **options)
            except rollback.Failed as e:
                return str(e), e.clean
            return "", None

        family = synth.cube_slider_family()
        few = write("few", synth.whole_package(synth.slider_split(family, [synth.EXPRESSIONS])))
        more = write("more", synth.slider_update_package(family, [synth.FACE]))
        late = {"pose": (posed, update, "update", "_keep_pose", {}),
                "sliders": (few, more, "update", "_put_morphs", {}),
                "shape": (figure, figure, "resend", "_said", {"update_figure": True}),
                "materials": (figure, repainted, "looks", "note", {"update_materials": True})}
        for kind, (first, folder, where, name, options) in late.items():
            user_scene(first)
            with Planted(module(where), name, error=module("importer").ImportError_):
                message, clean = failure(folder, options)
            info["messages"][f"late_{kind}"] = message
            checks[f"late_refusal_{kind}_says_partly"] = message.startswith("planted failure; ") and \
                "partly changed" in message and clean is False

        # an update that cannot be read changed nothing, and one whose pose cannot be worked out is refused: a bone the
        # others hang from, or the figure, scaled to 0 in Daz Studio
        def flat(m):
            """The matrix `m` with its three axes scaled to 0."""
            return [[0.0, 0.0, 0.0, row[3]] for row in m[:3]] + [m[3]]

        def zero(what):
            manifest, objects = synth.pose_update_package(*synth.cube_posed_package(9))
            fig = objects["CubeFigure"]
            if what == "figure":
                fig["world_matrix"] = flat(fig["world_matrix"])
            else:
                row = next(p for p in fig["pose"] if p["bone"] == what)
                row["world_matrix"] = flat(row["world_matrix"])
            return write(f"zero_{what}", (manifest, objects))

        broken = write("broken", synth.cube_figure_package())
        shutil.rmtree(os.path.join(broken, "objects"))
        parent = next(b["parent"] for b in synth.cube_figure()["skeleton"] if b["name"] == "tip")
        said = " is scaled to 0 in Daz Studio, so the pose cannot be taken over; nothing was changed"
        for label, first, folder, words, options in (
                ("broken", figure, broken, "nothing was changed", {"update_figure": True}),
                ("zero_bone", posed, zero(parent), f"Cube Figure: {parent}{said}", {}),
                ("zero_figure", posed, zero("figure"), f"Cube Figure{said}", {})):
            user_scene(first)
            before = state()
            message, clean = failure(folder, options)
            left = differences(before, state())
            info["messages"][f"update_{label}"], info["left"][f"update_{label}"] = message, left[:6]
            checks[f"update_{label}_refused"] = message.endswith(words) and clean is True and left == []

        # negative control: without the taking back, the same failures leave things behind
        def control(label, folder, first, where, name, how):
            user_scene(first)
            before = state()
            with Planted(module(where), name, **how):
                by_link(os.path.join(folder, "manifest.json"))
            left = differences(before, state())
            info["left"][f"control_{label}"] = left[:3]
            checks[f"control_{label}_differs"] = left != []

        rollback = module("rollback")
        real = rollback.Snapshot.restore, rollback._Rig.restore
        rollback.Snapshot.restore = lambda self, rigs=True: []
        try:
            for case in cases[1:]:
                control(*case)
        finally:
            rollback.Snapshot.restore = real[0]
        # nor is taking back the new data-blocks enough where the shirt changed the figure's armature
        rollback._Rig.restore = lambda self, context: None
        try:
            for case in cases:
                if case[0].startswith("shirt"):
                    control(f"{case[0]}_armature", *case[1:])
        finally:
            rollback._Rig.restore = real[1]
    _ext.finish(args, checks, info)


main()
