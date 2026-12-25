# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 90, Blender side: what hangs from a figure's bone in Daz (`Object.parent_bone`) hangs from it here.

The cube figure in its pose holds the hat with the bone `upper` and, from another package, a second cube figure: both
are at their Daz places and go with the bone when it turns; so are the hat and a camera on a bone that a shape slider
turns. Animated: the hat is where Daz has it at every frame, with
keys where it moves on the bone, without where it only goes with it; the held figure's own channels for the way back
to Daz stay the same while the bone moves it. Negative controls: a package without `parent_bone` (the hat stays when
the bone turns), the held figure's channels taken relative to the armature, not the bone.

Run: cargo xtask blender-run --version all tests/blender/test_held_synth.py
No Daz content involved (crates/dbb-synth).
"""

import copy
import importlib
import os
import sys
import tempfile

import bpy
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import curves_of  # noqa: E402
from dbb_format import animation, axes, package, pose  # noqa: E402

TOL_M = 1e-5


def off(obj, daz_matrix):
    want = axes.matrix_to_blender(daz_matrix)
    return max(abs(obj.matrix_world[i][j] - want[i][j]) for i in range(3) for j in range(4))


def moved(obj, before):
    return max(abs(obj.matrix_world[i][j] - before[i][j]) for i in range(3) for j in range(4))


def load(importer, manifest, objects):
    with tempfile.TemporaryDirectory() as tmp:
        package.write_package(tmp, manifest, objects)
        r = importer.import_package(tmp, bpy.context)
    return r, bpy.data.objects[r["armatures"]["CubeFigure"]], bpy.data.objects[r["objects"]["Hat"]["object"]]


def with_rider(manifest, objects):
    """A second cube figure, held by the first one's bone `lower`."""
    rider = copy.deepcopy(objects["CubeFigure"])
    rider.update(id="Rider", name="Rider", label="Rider", parent="CubeFigure", parent_bone="lower")
    objects["Rider"] = rider
    manifest["objects"].append({"id": "Rider", "type": "figure", "file": "objects/Rider.json", "label": "Rider"})
    return manifest, objects


def main():
    args = _ext.script_args()
    importer = _ext.install()
    cameras, exporter = (importlib.import_module(f"{_ext.MODULE}.{name}") for name in ("cameras", "exporter"))
    checks, info = {}, {}
    scene = bpy.context.scene

    # still: the hat on the bone `upper`, which the package's pose turns by 30 degrees; a figure on `lower`
    manifest, objects = with_rider(*synth.cube_figure_package())
    objects["Hat"]["parent_bone"] = "upper"
    r, arm, hat = load(importer, manifest, objects)
    rider = bpy.data.objects[r["armatures"]["Rider"]]
    info["warnings"] = r["warnings"]
    checks["on_the_bones"] = [(o.parent, o.parent_type, o.parent_bone) for o in (hat, rider)] == [
        (arm, "BONE", "upper"), (arm, "BONE", "lower")]
    info["placed_m"] = [off(hat, objects["Hat"]["world_matrix"]), off(rider, objects["Rider"]["world_matrix"])]
    checks["placed"] = max(info["placed_m"]) < TOL_M
    before = [o.matrix_world.copy() for o in (hat, rider)]
    channels = Matrix(exporter.figure_matrix(bpy.context, rider))
    arm.pose.bones["lower"].rotation_euler[0] += 0.4
    bpy.context.view_layer.update()
    info["go_with_the_bone_m"] = [moved(o, b) for o, b in zip((hat, rider), before)]
    checks["go_with_the_bone"] = min(info["go_with_the_bone_m"]) > 0.01

    # the way back: the held figure's own channels do not change while the bone moves it
    def change(m):
        return max(abs(m[i][j] - channels[i][j]) for i in range(4) for j in range(4))

    info["held_channels"] = change(Matrix(exporter.figure_matrix(bpy.context, rider)))
    checks["held_channels_stay"] = info["held_channels"] < 1e-4  # cm
    relative = arm.matrix_world.inverted() @ rider.matrix_world
    info["negative_relative_to_the_armature"] = change(Matrix(axes.matrix_to_daz([list(row) for row in relative])))
    checks["negative_relative_to_the_armature"] = info["negative_relative_to_the_armature"] > 0.01

    # negative control: without parent_bone the hat hangs from the figure
    objects["Hat"].pop("parent_bone")
    _, arm, hat = load(importer, manifest, objects)
    before = hat.matrix_world.copy()
    arm.pose.bones["lower"].rotation_euler[0] += 0.4
    bpy.context.view_layer.update()
    checks["negative_on_the_figure"] = hat.parent == arm and hat.parent_type == "OBJECT" and moved(hat, before) < 1e-6

    # still, on a bone that its shape sliders turn too: the sliders' part counts before anything hangs from it
    manifest, objects = synth.cube_figure_package(sliders=True)
    objects["Hat"]["parent_bone"] = "upper"
    cam = synth.camera("Cam", objects["Hat"]["world_matrix"], parent="CubeFigure", parent_bone="upper")
    manifest["cameras"] = [cam]
    r, arm, hat = load(importer, manifest, objects)
    eye = bpy.data.objects[r["cameras"]["Cam"]["object"]]
    want = Matrix(cameras.C.blender_matrix(cam["world_matrix"]))
    info["on_a_slider_bone_m"] = [off(hat, objects["Hat"]["world_matrix"]),
                                  max(abs(eye.matrix_world[i][j] - want[i][j]) for i in range(3) for j in range(4))]
    checks["on_a_slider_bone"] = max(info["on_a_slider_bone_m"]) < TOL_M and eye.parent_bone == "upper"

    # animated: the hat moves on the bone
    manifest, objects = synth.cube_figure_package(sliders=True, animated=True)
    objects["Hat"]["parent_bone"] = "upper"
    frames = animation.frames(manifest["timeline"])

    def worst(hat, worlds):
        out = 0.0
        for f, world in zip(frames, worlds, strict=True):
            scene.frame_set(f)
            out = max(out, off(hat, world))
        return out

    _, arm, hat = load(importer, manifest, objects)
    info["animated_m"] = worst(hat, objects["Hat"]["animation"]["world_matrices"])
    checks["animated"] = info["animated_m"] < TOL_M and bool(curves_of(hat))

    # animated: held still by the bone; its Daz places are where the bone's matrices of each frame take it
    fig = objects["CubeFigure"]
    now = manifest["timeline"]["current_frame"]
    bones = {}
    for f in frames:
        fr = synth.cube_frame(f)
        bones[f] = Matrix(pose.world_matrices(fig["skeleton"], fr["pose"], fr["world"], fr["centers"])["upper"])
    grip = bones[now].inverted() @ Matrix(objects["Hat"]["world_matrix"])
    held = [[list(row) for row in bones[f] @ grip] for f in frames]
    objects["Hat"]["animation"]["world_matrices"] = held
    _, arm, hat = load(importer, manifest, objects)
    info["held_m"] = worst(hat, held)
    checks["held_goes_along"] = info["held_m"] < 5 * TOL_M
    checks["held_has_no_keys"] = not (hat.animation_data and hat.animation_data.action)
    _ext.finish(args, checks, info)


main()
