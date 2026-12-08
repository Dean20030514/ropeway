# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Probe the Blender facts plan item 9.1's slider rig relies on (format/SPEC.md "Sliders").

Run: python -I tools/blender_run.py --version all tests/blender/probe_slider_rig.py
No Daz content involved. Prints one JSON line per fact and reports not ok when one does not hold (measured
2026-12-06: all hold on 5.2.5 and 5.3.0, within 5e-7):
- drivers on an object's custom properties that read other custom properties of the same object (a chain), read by a
  shape key and a pose bone, follow a change in one depsgraph update (no cycle, no lag);
- Copy Rotation (Add, the owner's Euler order) and Copy Location (offset), local to local, add a helper bone's Euler
  angles and location to the owner's channel by channel;
- Copy Transforms local to local, Before Original (Full) from a bone at +d then After Original (Full) from one at -d,
  give T(d) * L * T(-d) (the joint centre moved by d).
"""

import json
import sys

import bpy
from mathutils import Euler, Matrix, Vector

TOL = 1e-5
results = []


def check(name, ok, **info):
    results.append(ok)
    print(json.dumps({"fact": name, "ok": bool(ok), **info}, sort_keys=True))


def new_rig():
    arm = bpy.data.armatures.new("ProbeRig")
    rig = bpy.data.objects.new("ProbeRig", arm)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    ebs = arm.edit_bones
    owner = ebs.new("owner")
    owner.head, owner.tail = (0.1, 0.2, 0.3), (0.1, 0.5, 0.35)
    owner.roll = 0.4
    child = ebs.new("child")
    child.head, child.tail = (0.1, 0.5, 0.35), (0.1, 0.7, 0.4)
    child.parent = owner
    for name in ("twin", "pivot_plus", "pivot_minus"):
        b = ebs.new(name)
        b.head, b.tail = (0.0, 0.0, 0.0), (0.0, 0.0, 0.05)
        b.use_deform = False
    bpy.ops.object.mode_set(mode="OBJECT")
    return rig


def add_prop_driver(rig, name, expr, reads):
    rig[name] = 0.0
    fc = rig.driver_add(f'["{name}"]')
    drv = fc.driver
    drv.type = "SCRIPTED"
    for var_name, prop in reads.items():
        v = drv.variables.new()
        v.name = var_name
        v.type = "SINGLE_PROP"
        v.targets[0].id_type = "OBJECT"
        v.targets[0].id = rig
        v.targets[0].data_path = f'["{prop}"]'
    drv.expression = expr
    return drv


def prop_var(drv, var_name, rig, prop):
    v = drv.variables.new()
    v.name = var_name
    v.type = "SINGLE_PROP"
    v.targets[0].id_type = "OBJECT"
    v.targets[0].id = rig
    v.targets[0].data_path = f'["{prop}"]'


def local_matrix(rig, name):
    """The evaluated bone's transform relative to its rest, in its rest frame (no parent: armature space)."""
    dg = bpy.context.evaluated_depsgraph_get()
    pb = rig.evaluated_get(dg).pose.bones[name]
    bone = rig.data.bones[name]
    return bone.matrix_local.inverted() @ pb.matrix


def max_diff(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4))


def probe_prop_chain():
    rig = new_rig()
    # a mesh with a shape key driven from the end of the chain
    me = bpy.data.meshes.new("ProbeMesh")
    me.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    mesh = bpy.data.objects.new("ProbeMesh", me)
    bpy.context.scene.collection.objects.link(mesh)
    mesh.shape_key_add(name="Basis", from_mix=False)
    kb = mesh.shape_key_add(name="Smile", from_mix=False)
    kb.slider_min, kb.slider_max = -10.0, 10.0  # a key's value, a driven one's too, stays within its slider range
    rig["slider"] = 0.0
    # declared out of order on purpose: the chain is slider -> _c1 -> _c2 -> (_c3, shape key, twin)
    add_prop_driver(rig, "_c3", "c2*3.0", {"c2": "_c2"})
    add_prop_driver(rig, "_c2", "c1+0.25", {"c1": "_c1"})
    add_prop_driver(rig, "_c1", "s*2.0", {"s": "slider"})
    fc = kb.driver_add("value")
    fc.driver.type = "SCRIPTED"
    prop_var(fc.driver, "a", rig, "_c2")
    prop_var(fc.driver, "b", rig, "slider")
    fc.driver.expression = "a-b"
    pb = rig.pose.bones["twin"]
    pb.rotation_mode = "XYZ"
    fc = pb.driver_add("rotation_euler", 2)
    fc.driver.type = "SCRIPTED"
    prop_var(fc.driver, "a", rig, "_c3")
    fc.driver.expression = "a*0.1"
    ok, seen = True, []
    for s in (0.3, -0.7, 0.55, 0.0, 1.0):
        rig["slider"] = s
        rig.update_tag()  # what a change in the UI does; a Python assignment alone tags nothing
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        ev = rig.evaluated_get(dg)
        c1, c2, c3 = 2.0 * s, 2.0 * s + 0.25, (2.0 * s + 0.25) * 3.0
        got = (ev["_c1"], ev["_c2"], ev["_c3"], kb.value, ev.pose.bones["twin"].rotation_euler[2])
        want = (c1, c2, c3, c2 - s, c3 * 0.1)
        seen.append([round(g, 6) for g in got])
        ok = ok and all(abs(g - w) <= TOL for g, w in zip(got, want))
    check("custom property driver chain on one object", ok, values=seen)
    bpy.data.objects.remove(mesh)
    bpy.data.objects.remove(rig)


def probe_offsets_and_pivot():
    rig = new_rig()
    pbs = rig.pose.bones
    worst = {}
    for order in ("XYZ", "YZX", "ZXY", "XZY"):
        owner, twin = pbs["owner"], pbs["twin"]
        for c in list(owner.constraints):
            owner.constraints.remove(c)
        for pb in (owner, twin, pbs["pivot_plus"], pbs["pivot_minus"]):
            pb.rotation_mode = order
            pb.location = (0.0, 0.0, 0.0)
            pb.rotation_euler = (0.0, 0.0, 0.0)
        user = Euler((0.3, -0.5, 0.8), order)
        extra = Euler((-0.2, 0.15, 0.35), order)
        owner.rotation_euler = user
        owner.location = (0.01, -0.02, 0.03)
        twin.rotation_euler = extra
        twin.location = (0.004, 0.005, -0.006)
        c = owner.constraints.new("COPY_ROTATION")
        c.target, c.subtarget = rig, "twin"
        c.owner_space = c.target_space = "LOCAL"
        c.mix_mode = "ADD"
        c.euler_order = order
        c = owner.constraints.new("COPY_LOCATION")
        c.target, c.subtarget = rig, "twin"
        c.owner_space = c.target_space = "LOCAL"
        c.use_offset = True
        bpy.context.view_layer.update()
        summed = Euler([user[i] + extra[i] for i in range(3)], order).to_matrix().to_4x4()
        summed.translation = Vector(owner.location) + Vector(twin.location)
        worst.setdefault("offsets", 0.0)
        worst["offsets"] = max(worst["offsets"], max_diff(local_matrix(rig, "owner"), summed))

        d = Vector((0.012, -0.007, 0.02))
        pbs["pivot_plus"].location = d
        pbs["pivot_minus"].location = -d
        c = owner.constraints.new("COPY_TRANSFORMS")
        c.target, c.subtarget = rig, "pivot_plus"
        c.owner_space = c.target_space = "LOCAL"
        c.mix_mode = "BEFORE_FULL"
        c = owner.constraints.new("COPY_TRANSFORMS")
        c.target, c.subtarget = rig, "pivot_minus"
        c.owner_space = c.target_space = "LOCAL"
        c.mix_mode = "AFTER_FULL"
        bpy.context.view_layer.update()
        want = Matrix.Translation(d) @ summed @ Matrix.Translation(-d)
        worst.setdefault("pivot", 0.0)
        worst["pivot"] = max(worst["pivot"], max_diff(local_matrix(rig, "owner"), want))
    check("Copy Rotation Add and Copy Location offset add channel by channel", worst["offsets"] <= TOL,
          max_diff=worst["offsets"])
    check("Copy Transforms before and after give T(d) L T(-d)", worst["pivot"] <= TOL, max_diff=worst["pivot"])
    bpy.data.objects.remove(rig)


print(json.dumps({"blender": bpy.app.version_string}))
probe_prop_chain()
probe_offsets_and_pivot()
args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
if "--result" in args:
    with open(args[args.index("--result") + 1], "w", encoding="utf-8") as f:
        json.dump({"ok": all(results), "blender": bpy.app.version_string}, f)
sys.exit(0 if all(results) else 1)
