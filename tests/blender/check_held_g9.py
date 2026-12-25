# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 90 acceptance, Blender side: the packages of a tests/daz/held_g9.dsa run, two boxes in the right hand
of a posed Genesis 9 whose body shape scales bones.

Run: cargo xtask blender-run --version all tests/blender/check_held_g9.py -- --run work/daz-runs/<time>-Held
Checks (every vertex against what Daz showed: the boxes within 0.001 cm; the figure's meshes, whose bones the shape
scales, within 0.005 cm, without those that dual-quaternion skinning blends from bones of different scales, as in
resend_shape_g9.py):
  1. each pose imported: the boxes hang from the bone r_hand and are where Daz has them, with the channels Daz has
     (exporter.figure_matrix, the way back);
  2. the second pose sent alone onto the first: the boxes go with the hand;
  3. Add Rigify Control Rig in either pose: figure and boxes stay where they are;
  4. the motion at every frame, before and after Add Rigify Control Rig takes it along; the box that only goes with the
     hand has no keys, the one that turns in it has;
  5. (root plan item 95) a second Genesis 9 in the first one's hand with a box in its own: the same whether the holder
     was selected first or last, whole and as a pose update of both, every vertex of both bodies and the boxes.
Negative controls: without `parent_bone` the second pose leaves the boxes behind; a control rig not put in the figure's
pose is off by more than 10 times the tolerance.
Writes held-check-<version>.json into the run folder.
"""

import os
import shutil
import sys
import tempfile
import types

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, curves_of, evaluated_vertices, max_error  # noqa: E402
from _support import load_json  # noqa: E402
from check_shape_g9 import Figure  # noqa: E402
from dbb_format import package, pose  # noqa: E402

TOL_CM = 1e-3
FIGURE_TOL_CM = 5e-3  # measured: 0.0018 at most
NEGATIVE = 10 * TOL_CM
BOXES = ("HeldStill", "HeldTurning")


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz, truth = load_json(os.path.join(run, "result.json")), load_json(os.path.join(run, "truth.json"))
    version = bpy.app.version_string
    checks, info = {"daz_run": bool(daz["ok"])}, {"blender": version, "daz": daz["info"]}
    ext = {}

    def fresh(folder):
        """(armature, name -> object) of a package imported into an empty file."""
        bpy.ops.wm.read_factory_settings(use_empty=True)
        ext["importer"] = _ext.install()
        addon_utils.enable("rigify", default_set=True)  # Rigify registers only as a listed add-on (temporary profile)
        ext.update({n: sys.modules[f"{_ext.MODULE}.{n}"] for n in ("exporter", "rigify_rig")})
        r = ext["importer"].import_package(folder, bpy.context, subdivision=False, collision=False)
        arm = bpy.data.objects[next(iter(r["armatures"].values()))]
        return arm, {o["dbb_name"]: o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name")}

    def close(errors):
        return errors[0] < FIGURE_TOL_CM and errors[1] < TOL_CM

    def off(objects, seen):
        """[largest error (cm) of the figure's meshes, of the boxes] against what Daz showed."""
        family = {n: chunk(v) for n, v in seen["figure"].items() if n in objects}
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("dbb_id"))
        mixed = Figure.mixed(types.SimpleNamespace(arm=arm, objects=[(n, objects[n]) for n in family]))
        figure = 0.0
        for n, want in family.items():
            skip = set(mixed.get(n, ()))
            got = evaluated_vertices(objects[n])
            figure = max(figure, max_error([p for i, p in enumerate(got) if i not in skip],
                                           [p for i, p in enumerate(want) if i not in skip]))
        return [figure, max(max_error(evaluated_vertices(objects[n]), chunk(seen["boxes"][n]["vertices"])) for n in BOXES)]

    def channels_off(folder, objects, seen):
        """The largest difference of a box's own matrix (cm and factors) from the one its Daz channels give."""
        worst = 0.0
        for rec in package.read_package(folder).object_list():
            if rec["name"] not in BOXES:
                continue
            node, c = rec["node"], seen["boxes"][rec["name"]]["channels"]
            bone = {"name": "box", "parent": None, "center": node["center"], "orientation": node["orientation"],
                    "rotation_order": node["rotation_order"], "inherits_scale": True}
            row = {"bone": "box", "rotation": [c["XRot"], c["YRot"], c["ZRot"]],
                   "translation": [c["XPos"], c["YPos"], c["ZPos"]], "scale": [c["XScale"], c["YScale"], c["ZScale"]],
                   "general_scale": c["Scale"]}
            unit = [[float(i == j) for j in range(4)] for i in range(4)]
            want = pose.world_matrices([bone], [row], unit)["box"]
            got = ext["exporter"].figure_matrix(bpy.context, objects[rec["name"]])
            worst = max(worst, max(abs(got[i][j] - want[i][j]) for i in range(3) for j in range(4)))
        return worst

    def add_rigify(arm):
        bpy.context.view_layer.objects.active = arm
        for o in bpy.context.view_layer.objects:
            o.select_set(o is arm)
        return bpy.ops.object.dbb_add_rigify() == {"FINISHED"}

    # 1 and 3
    for name in ("pose1", "pose2"):
        folder, seen = os.path.join(run, f"pkg-{name}"), truth["poses"][name]
        arm, objects = fresh(folder)
        checks[f"{name}_on_the_hand"] = all((objects[n].parent, objects[n].parent_type, objects[n].parent_bone) ==
                                            (arm, "BONE", "r_hand") for n in BOXES)
        info[name] = {"off_cm": off(objects, seen), "channels": channels_off(folder, objects, seen)}
        checks[name] = close(info[name]["off_cm"]) and info[name]["channels"] < TOL_CM
        checks[f"{name}_rigify"] = add_rigify(arm)
        info[name]["rigify_off_cm"] = off(objects, seen)
        checks[f"{name}_rigify_stays"] = close(info[name]["rigify_off_cm"])
    _arm, objects = fresh(os.path.join(run, "pkg-pose2"))
    real, ext["rigify_rig"].is_posed = ext["rigify_rig"].is_posed, lambda rig: False
    add_rigify(_arm)
    ext["rigify_rig"].is_posed = real
    info["negative_not_put_in_the_pose"] = off(objects, truth["poses"]["pose2"])
    checks["negative_not_put_in_the_pose"] = min(info["negative_not_put_in_the_pose"]) > NEGATIVE

    # 2
    def then_pose2(folder):
        _arm, objects = fresh(folder)
        ext["importer"].import_package(os.path.join(run, "pkg-pose2-only"), bpy.context)
        return off(objects, truth["poses"]["pose2"])

    info["then_pose2"] = then_pose2(os.path.join(run, "pkg-pose1"))
    checks["then_pose2"] = close(info["then_pose2"])
    with tempfile.TemporaryDirectory() as tmp:
        loose = os.path.join(tmp, "pkg")
        shutil.copytree(os.path.join(run, "pkg-pose1"), loose)
        for entry in load_json(os.path.join(loose, "manifest.json"))["objects"]:
            path = os.path.join(loose, entry["file"])
            rec = load_json(path)
            if rec.pop("parent_bone", None):
                _ext.write_result(path, rec)
        info["negative_not_on_the_bone"] = then_pose2(loose)
    checks["negative_not_on_the_bone"] = info["negative_not_on_the_bone"][0] < FIGURE_TOL_CM and \
        info["negative_not_on_the_bone"][1] > 1.0

    # 4
    arm, objects = fresh(os.path.join(run, "pkg-anim"))
    first = bpy.context.scene.frame_start

    def worst():
        out = [0.0, 0.0]
        for f, seen in enumerate(truth["frames"]):
            bpy.context.scene.frame_set(first + f)
            out = [max(a, b) for a, b in zip(out, off(objects, seen))]
        return out

    info["anim_frames"] = [first, bpy.context.scene.frame_end, len(truth["frames"])]
    info["anim_off_cm"] = worst()
    checks["anim"] = close(info["anim_off_cm"]) and info["anim_frames"][1] - first + 1 == len(truth["frames"])
    keys = [len(curves_of(objects[n])) for n in BOXES]
    info["anim_box_curves"] = keys
    checks["anim_only_the_turning_box_has_keys"] = keys[0] == 0 and keys[1] > 0
    checks["anim_rigify"] = add_rigify(arm)
    info["anim_rigify_off_cm"] = worst()
    checks["anim_rigify_stays"] = close(info["anim_rigify_off_cm"])

    # 5
    def off_order(meshes, seen):
        """[largest error (cm) of the two bodies, of the boxes]; `meshes` package id -> (label, mesh object)."""
        out = [0.0, 0.0]
        for label, obj in meshes:
            box = label not in seen["figures"]
            want = chunk(seen["boxes"][obj["dbb_name"]] if box else seen["figures"][label])
            arm = next((m.object for m in obj.modifiers if m.type == "ARMATURE"), None)
            skip = set() if box else set(Figure.mixed(types.SimpleNamespace(arm=arm, objects=[(0, obj)])).get(0, ()))
            got = evaluated_vertices(obj)
            out[box] = max(out[box], max_error([p for i, p in enumerate(got) if i not in skip],
                                               [p for i, p in enumerate(want) if i not in skip]))
        return out

    for name in ("first", "last"):
        folder = os.path.join(run, f"pkg-{name}")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        importer = _ext.install()
        r = importer.import_package(folder, bpy.context, subdivision=False, collision=False)
        recs = [(rec, bpy.data.objects[r["objects"][rec["id"]]["object"]])
                for rec in package.read_package(folder).object_list() if rec["parent"] or rec["id"] == "Genesis9"]
        meshes = [(rec["label"], obj) for rec, obj in recs if not rec["conform_target"]]
        info[f"order_{name}"] = {"objects": [label for label, _obj in meshes], "off_cm": off_order(meshes, truth["order"][0])}
        checks[f"order_{name}"] = len(meshes) == 5 and close(info[f"order_{name}"]["off_cm"])
        importer.import_package(os.path.join(run, f"pkg-{name}-only"), bpy.context)
        info[f"order_{name}"]["then_cm"] = off_order(meshes, truth["order"][1])
        checks[f"order_{name}_then"] = close(info[f"order_{name}"]["then_cm"])
    _ext.finish(args, checks, info, os.path.join(run, f"held-check-{'.'.join(version.split('.')[:2])}.json"))


main()
