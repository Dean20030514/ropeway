# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 17.3 on generated data: the rotation limits Daz exports (Bone.rotation_limits) in Blender.

Run: cargo xtask blender-run --version all tests/blender/test_limits_synth.py
No Daz content involved (crates/dbb-synth, `sliders=True, limits=True`: upper limited on X and Z, lower on Y, upper's
centre moved by the sliders). Daz's model: synth.daz_preset_pose (each rotation clamped after what formulas add).
- The import: a Limit Rotation constraint on each limited bone (local space, the bone's Euler order, the legacy
  behaviour, the axes and signs of the bone's channel map), after the slider rotation and before the centre moves.
- Inside the limits nothing changes: the pose as Daz shows it, and the same with the limits off (1e-6 cm).
- Upper turned past its X limit: Blender shows what Daz shows (upper at the limit, the twist bone and the corrective
  reading the clamped angle); the pose exported to Daz holds the clamped value and loads back to the same.
- Limits off in Blender and Daz: Blender shows the unclamped pose as Daz does.
- Lower turned to 170 degrees about Y (limits -95..50): Blender clamps to 50 as Daz does.
- Negative controls: the limits after the centre moves (upper past its limit: the turn about the moved centre keeps
  its translation), and Blender's newer clamp mode (170 goes to -95, the limit nearest around the circle).
- The sidebar's toggle turns them off and on (from the mesh too); the import option "Use Daz Limits" off imports
  them off; a pose update brings the limits Daz has then (one removed, one changed).
- Clothing sent alone onto the figure in Blender (plan item 12.4): its own bone gets its limits, on or off as the
  figure's are.
"""

import copy
import importlib
import math
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import bone_error, daz_skinned, evaluated_vertices, max_error  # noqa: E402
from dbb_format import package, pose, sliders  # noqa: E402
from test_slider_export_synth import TIP_X, daz_load, preset_values  # noqa: E402

TOL_CM = 1e-4
SAME_CM = 1e-6  # plan item 17.3 (measured 0: a Limit Rotation that clamps nothing leaves the matrix as it was)
UPPER_X = "name://@selection/upper:?rotation/x/value"
LIMIT = "DBB Limits"


def daz_show(fig, own, limits=True):
    """(world matrices, posed vertices, control values, shown channels) Daz shows for the own values `own`."""
    shown, values = synth.daz_preset_pose(fig, own, limits=limits)
    centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
    world = pose.world_matrices(fig["skeleton"], shown, centers=centers)
    _, verts = daz_skinned(fig, world, lambda m: values[m["control"]] if m["control"] else m["value"])
    return world, verts, values, {p["bone"]: p for p in shown}


def write(tmp, name, manifest, objects):
    folder = os.path.join(tmp, name)
    package.write_package(folder, manifest, objects)
    return folder


def main():
    args = _ext.script_args()
    importer = _ext.install()
    exporter = importlib.import_module(_ext.MODULE + ".exporter")
    checks, info = {}, {}
    manifest, objects = synth.cube_figure_package(sliders=True, limits=True)
    fig = objects["CubeFigure"]
    bones = {b["name"]: b for b in fig["skeleton"]}
    own0 = sliders.own_pose(fig["pose"], fig)[0]
    with tempfile.TemporaryDirectory() as tmp:
        src = write(tmp, "from-daz", manifest, objects)
        report = importer.import_package(src, bpy.context)
        arm = bpy.data.objects[report["armatures"]["CubeFigure"]]
        mesh = bpy.data.objects[report["objects"]["CubeFigure"]["object"]]
        key = mesh.data.shape_keys.key_blocks

        # ---- the constraints
        def ours(pb):
            return [c.name for c in pb.constraints if c.name in importer.OUR_ORDER]

        info["upper_constraints"] = ours(arm.pose.bones["upper"])
        checks["limited_bones"] = [pb.name for pb in arm.pose.bones if LIMIT in pb.constraints] == ["lower", "upper"]
        checks["order_upper"] = info["upper_constraints"] == [
            "DBB Slider Rotation", LIMIT, "DBB Slider Centre", "DBB Slider Centre Back"]
        settings = {}
        for name in ("lower", "upper"):
            c, pb = arm.pose.bones[name].constraints[LIMIT], arm.pose.bones[name]
            want = {a: (False, 0.0, 0.0) for a in "xyz"}
            cmap = importer.channel_map(bones[name])
            for axis, (lo, hi) in bones[name]["rotation_limits"].items():
                idx, sign = cmap[axis]
                want["xyz"[idx]] = (True,) + ((lo, hi) if sign > 0 else (-hi, -lo))
            got = {a: (getattr(c, f"use_limit_{a}"), math.degrees(getattr(c, f"min_{a}")),
                       math.degrees(getattr(c, f"max_{a}"))) for a in "xyz"}
            settings[name] = {"got": got, "euler_order": c.euler_order, "rotation_mode": pb.rotation_mode}
            checks[f"settings_{name}"] = (c.owner_space == "LOCAL" and c.use_legacy_behavior
                                          and not c.use_transform_limit and c.euler_order == pb.rotation_mode
                                          and all(got[a][0] == want[a][0] for a in "xyz")
                                          and all(abs(got[a][k] - want[a][k]) < 1e-4
                                                  for a in "xyz" if want[a][0] for k in (1, 2)))
        info["settings"] = settings
        checks["state_on"] = importer.limits_state(arm) is True

        def set_own(own):
            """The user's own values on the bones (Blender: the pose bones' rotations; slider parts stay theirs)."""
            for p in own:
                pb = arm.pose.bones[p["bone"]]
                cmap = importer.channel_map(bones[p["bone"]])
                for a, v in zip("xyz", p["rotation"]):
                    idx, sign = cmap[a]
                    if (p["bone"], "rotation", a) in {(d["bone"], d["channel"], d["axis"])
                                                      for d in fig["driven_channels"]}:
                        continue  # driven: its own part is a constant of its driver (0 here)
                    pb.rotation_euler[idx] = sign * math.radians(v)
            bpy.context.view_layer.update()

        def own_with(**rot):
            out = copy.deepcopy(own0)
            for p in out:
                for a, v in rot.get(p["bone"], {}).items():
                    p["rotation"]["xyz".index(a)] = v
            return out

        def error(own, limits=True):
            world, verts, values, shown = daz_show(fig, own, limits)
            bpy.context.view_layer.update()
            return max(bone_error(arm, fig["skeleton"], world), max_error(evaluated_vertices(mesh), verts)), values, \
                shown

        # ---- inside the limits: as Daz shows it, and the same without the limits
        err, _, _ = error(own0)
        info["as_imported_cm"] = err
        checks["as_imported"] = err < TOL_CM
        on = evaluated_vertices(mesh)
        importer.set_limits(arm, False)
        bpy.context.view_layer.update()
        same = max_error(evaluated_vertices(mesh), on)
        importer.set_limits(arm, True)
        info["inside_limits_on_vs_off_cm"] = same
        checks["inside_limits_unchanged"] = same < SAME_CM

        # ---- upper past its X limit (50): clamped, the twist and the corrective read the clamped angle
        past = own_with(upper={"x": 70.0})
        set_own(past)
        err, values, shown = error(past)
        _, _, unclamped, _ = daz_show(fig, past, limits=False)
        info["upper_past_cm"] = err
        info["upper_past_model"] = {"upper_x": shown["upper"]["rotation"][0], "tip_x": shown["tip"]["rotation"][0],
                                    "bendfix": values["BendFix:Value"], "bendfix_unclamped": unclamped["BendFix:Value"]}
        checks["upper_past"] = err < TOL_CM
        checks["model_clamps"] = (abs(shown["upper"]["rotation"][0] - 50.0) < 1e-9
                                  and abs(shown["tip"]["rotation"][0] - synth.TIP_SCALAR * 50.0) < 1e-9)
        info["bendfix_blender"] = key["BendFix"].value
        checks["corrective_reads_clamped"] = (abs(key["BendFix"].value - values["BendFix:Value"]) < 1e-5
                                              and abs(unclamped["BendFix:Value"] - values["BendFix:Value"]) > 0.05)

        # the pose exported to Daz holds the clamped value and loads back to what Blender shows
        content = os.path.join(tmp, "content")
        os.makedirs(content)
        r = exporter.export_to_daz(bpy.context, mesh, content, os.path.join(tmp, "to-daz"), pose_name="Past")
        urls = preset_values(r["assets"][0]["path"])
        info["exported"] = {"upper_x": urls[UPPER_X], "tip_x": urls[TIP_X], "warnings": r["warnings"]}
        world, verts, _ = daz_load(fig, urls)
        bpy.context.view_layer.update()
        back = max(bone_error(arm, fig["skeleton"], world), max_error(evaluated_vertices(mesh), verts))
        info["exported_back_cm"] = back
        checks["export_clamped"] = abs(urls[UPPER_X] - 50.0) < 1e-4 and abs(urls[TIP_X]) < 1e-4 and back < TOL_CM

        # negative control: the limits after the centre moves
        pb = arm.pose.bones["upper"]
        pb.constraints.move(pb.constraints.find(LIMIT), len(pb.constraints) - 1)
        err, _, _ = error(past)
        info["negative_after_centre_cm"] = err
        checks["negative_after_centre"] = err > 100 * TOL_CM
        importer.order_constraints(pb, (LIMIT,))
        checks["order_restored"] = ours(pb) == info["upper_constraints"]
        # the user's constraint stays after ours when one of ours is made again
        pb.constraints.new("COPY_LOCATION").name = "Mine"
        pb.constraints["Mine"].mute = True
        pb.constraints.remove(pb.constraints[LIMIT])
        importer.add_limits(arm, fig, {"upper"})
        checks["user_constraint_stays_last"] = [c.name for c in pb.constraints] == info["upper_constraints"] + ["Mine"]
        pb.constraints.remove(pb.constraints["Mine"])

        # limits off in Blender and in Daz
        importer.set_limits(arm, False)
        err, _, _ = error(past, limits=False)
        info["limits_off_cm"] = err
        checks["limits_off"] = err < TOL_CM
        importer.set_limits(arm, True)

        # ---- lower to 170 about Y (limits -95..50): Daz and the legacy mode clamp to 50
        far = own_with(lower={"y": 170.0})
        set_own(far)
        err, _, shown = error(far)
        info["lower_170_cm"] = err
        checks["lower_170"] = err < TOL_CM and abs(shown["lower"]["rotation"][1] - 50.0) < 1e-9
        lower = arm.pose.bones["lower"].constraints[LIMIT]
        lower.use_legacy_behavior = False
        err, _, _ = error(far)
        info["negative_new_clamp_mode_cm"] = err
        checks["negative_new_clamp_mode"] = err > 100 * TOL_CM
        lower.use_legacy_behavior = True
        set_own(own0)

        # ---- the sidebar's toggle, from the armature and from the mesh
        states = []
        for obj in (arm, mesh):
            bpy.context.view_layer.objects.active = obj
            for _ in range(2):
                bpy.ops.object.dbb_toggle_limits()
                states.append(importer.limits_state(arm))
        info["toggle_states"] = states
        checks["toggle"] = states == [False, True, False, True]

        # ---- a pose update: Daz turned upper's limits off and changed lower's
        changed = copy.deepcopy(objects)
        for b in changed["CubeFigure"]["skeleton"]:
            if b["name"] == "upper":
                b.pop("rotation_limits")
            elif b["name"] == "lower":
                b["rotation_limits"] = {"y": [-60.0, 60.0]}
        importer.import_package(write(tmp, "update", *synth.pose_update_package(manifest, changed)), bpy.context)
        c = arm.pose.bones["lower"].constraints.get(LIMIT)
        idx = importer.channel_map(bones["lower"])["y"][0]
        info["update_lower"] = None if c is None else [math.degrees(getattr(c, f"min_{'xyz'[idx]}")),
                                                       math.degrees(getattr(c, f"max_{'xyz'[idx]}"))]
        checks["update_limits"] = (LIMIT not in arm.pose.bones["upper"].constraints and c is not None
                                   and all(abs(abs(v) - 60.0) < 1e-4 for v in info["update_lower"]))

        # ---- the import option "Use Daz Limits" off
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o)
        result = bpy.ops.import_scene.dbb_package(filepath=os.path.join(src, "manifest.json"), use_daz_limits=False)
        arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
        info["import_option"] = [str(result), [importer.limits_state(o) for o in arms]]
        checks["import_option_off"] = result == {"FINISHED"} and len(arms) == 1 and importer.limits_state(arms[0]) \
            is False

        # ---- clothing sent alone onto the figure in Blender: its own bone gets its limits, as the figure has them
        m, o = synth.cube_shirt_alone_package()
        o["CubeShirt"] = synth.add_rotation_limits(o["CubeShirt"], {"flap": {"x": [-10.0, 30.0]}})
        shirt_pkg = write(tmp, "shirt-alone", m, o)
        attach = {}
        for figure_on in (True, False):
            for ob in list(bpy.data.objects):
                bpy.data.objects.remove(ob)
            r = importer.import_package(write(tmp, f"figure-{figure_on}", *synth.cube_figure_package(limits=True)),
                                        bpy.context)
            fig_arm = bpy.data.objects[r["armatures"]["CubeFigure"]]
            if not figure_on:
                importer.set_limits(fig_arm, False)
            r = importer.import_package(shirt_pkg, bpy.context)
            flap = fig_arm.pose.bones.get("flap")
            c = flap.constraints.get(LIMIT) if flap is not None else None
            attach[figure_on] = {"attached": "attached_to" in r["objects"]["CubeShirt"], "constraint": c is not None,
                                 "muted": None if c is None else c.mute, "state": importer.limits_state(fig_arm)}
        info["attach"] = attach
        checks["attach_own_bone_limits"] = attach[True] == {"attached": True, "constraint": True, "muted": False,
                                                            "state": True}
        checks["attach_follows_figure_off"] = attach[False] == {"attached": True, "constraint": True,
                                                                "muted": True, "state": False}

    _ext.finish(args, checks, info)


if __name__ == "__main__":
    main()
