"""The Euler triple Blender's driver variables read: rotation.channels_near against Blender itself.

Run: python -I tools/blender_run.py --version all tests/blender/test_driver_euler.py
A bone whose rotation a constraint sets (as IK, Rigify or another armature do) away from its own Euler channels:
TRANSFORMS variables (local space, rotation mode Auto, the importer's corrective drivers) read one of the two
Euler triples of that rotation, shifted by whole turns toward the bone's own channels. The pose export must write the
same triple (format/SPEC.md "DSON assets written by Blender to Daz"), else Daz's correctives read other values
(plan item 10.2: a constraint-driven bone 0.5 cm off). 600 random cases in three rotation orders. Negative control:
the model before plan item 10.2 (each triple shifted toward the own channels, the closer one; Blender's thresholds
from before 3.6) disagrees in many of them.
"""

import math
import os
import random
import sys

import bpy
from mathutils import Euler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
from dbb_format import rotation as R  # noqa: E402

TOL_DEG = 0.01  # float32 near gimbal lock: 0.0014 degrees seen at a middle angle of 90.25; other triples differ by
# half and whole turns


def old_model(m, order, near):
    """rotation.channels_near before plan item 10.2."""
    def compat(eul, old):
        eul, d = list(eul), [0.0, 0.0, 0.0]
        for i in range(3):
            d[i] = eul[i] - old[i]
            if d[i] > math.degrees(5.1):
                eul[i] -= math.floor(d[i] / 360.0 + 0.5) * 360.0
            elif d[i] < -math.degrees(5.1):
                eul[i] += math.floor(-d[i] / 360.0 + 0.5) * 360.0
            d[i] = eul[i] - old[i]
        for i in range(3):
            j, k = (i + 1) % 3, (i + 2) % 3
            if abs(d[i]) > math.degrees(3.2) and abs(d[j]) < math.degrees(1.6) and abs(d[k]) < math.degrees(1.6):
                eul[i] += -360.0 if d[i] > 0.0 else 360.0
        return eul

    sols = [compat(s, near) for s in R.euler_solutions(m, order)]
    return min(sols, key=lambda e: sum(abs(e[i] - near[i]) for i in range(3)))


def main():
    args = _ext.script_args()
    rng = random.Random(20261207)
    scene = bpy.context.scene
    data = bpy.data.armatures.new("Probe")
    arm = bpy.data.objects.new("Probe", data)
    scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = data.edit_bones.new("bone")
    eb.head, eb.tail = (0.0, 0.0, 0.0), (0.0, 1.0, 0.0)
    bpy.ops.object.mode_set(mode="OBJECT")
    source = bpy.data.objects.new("Source", None)
    scene.collection.objects.link(source)
    pb = arm.pose.bones["bone"]
    con = pb.constraints.new("COPY_ROTATION")
    con.target, con.owner_space, con.target_space = source, "LOCAL", "WORLD"
    # then an added rotation, as the importer's slider offsets add theirs (Copy Rotation, Add): the reference stays
    # the bone's own channels
    offset = bpy.data.objects.new("Offset", None)
    scene.collection.objects.link(offset)
    add = pb.constraints.new("COPY_ROTATION")
    add.target, add.owner_space, add.target_space, add.mix_mode = offset, "LOCAL", "WORLD", "ADD"
    counts = {"cases": 0, "new_model": 0, "old_model": 0, "offset_in_reference": 0}
    misses = []
    for order in ("XYZ", "YZX", "ZXY"):
        pb.rotation_mode = source.rotation_mode = offset.rotation_mode = order
        arm["read"] = [0.0, 0.0, 0.0]
        arm.animation_data_clear()
        for i in range(3):
            fc = arm.driver_add('["read"]', i)
            fc.keyframe_points.clear()
            drv = fc.driver
            drv.type = "SCRIPTED"
            var = drv.variables.new()
            var.name, var.type = "r", "TRANSFORMS"
            t = var.targets[0]
            t.id, t.bone_target = arm, "bone"
            t.transform_type = "ROT_" + "XYZ"[i]
            t.transform_space = "LOCAL_SPACE"
            t.rotation_mode = "AUTO"
            drv.expression = "r"
        for _ in range(200):
            own = [rng.uniform(-170.0, 170.0) for _ in range(3)]
            turned = [rng.uniform(-180.0, 180.0) for _ in range(3)]
            added = [rng.uniform(-40.0, 40.0) for _ in range(3)]
            pb.rotation_euler = Euler([math.radians(a) for a in own], order)
            source.rotation_euler = Euler([math.radians(a) for a in turned], order)
            offset.rotation_euler = Euler([math.radians(a) for a in added], order)
            arm.update_tag()
            bpy.context.view_layer.update()
            ev = arm.evaluated_get(bpy.context.evaluated_depsgraph_get())
            read = [math.degrees(a) for a in ev["read"]]
            m3 = ev.pose.bones["bone"].matrix.to_3x3().normalized()  # rest is the identity, no parent: local
            m = [[m3[i][j] for j in range(3)] for i in range(3)]
            new = R.channels_near(m, order, own)
            with_offset = R.channels_near(m, order, [a + b for a, b in zip(own, added)])
            if max(abs(a - b) for a, b in zip(read, with_offset)) < TOL_DEG:
                counts["offset_in_reference"] += 1
            counts["cases"] += 1
            if max(abs(a - b) for a, b in zip(read, new)) < TOL_DEG:
                counts["new_model"] += 1
            elif len(misses) < 10:
                misses.append({"order": order, "own": own, "read": read, "model": list(new)})
            if max(abs(a - b) for a, b in zip(read, old_model(m, order, own))) < TOL_DEG:
                counts["old_model"] += 1
    checks = {"model_matches_blender": counts["new_model"] == counts["cases"],
              "negative_old_model_differs": counts["old_model"] < counts["cases"] - 100,
              "negative_offset_in_reference_differs": counts["offset_in_reference"] < counts["cases"]}
    result = {"ok": all(checks.values()), "checks": checks, "info": {"counts": counts, "misses": misses},
              "blender": bpy.app.version_string}
    _ext.write_result(args["result"], result)
    if not result["ok"]:
        raise RuntimeError(f"failed: {[k for k, v in checks.items() if not v]}")


if __name__ == "__main__":
    main()
