# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 12.3 acceptance, Rigify part: "Add Rigify Control Rig (Daz)" enables Rigify when it is off.

Run: python -I tools/blender_run.py --version all tests/blender/rigify_auto_g9.py -- --pkg <Genesis 9 package>
(heavy; the package is a Daz export of Genesis 9, such as pkg-rest of a tests/daz/jcm_g9.dsa run in work/daz-runs;
read only)
Factory startup with a temporary profile: Rigify starts off. Negative control first: with the auto-enable taken out
(rigify_rig.ensure_rigify replaced by a no-op) the operator refuses with "Rigify is not enabled" and Rigify stays off.
Then the operator as shipped: Rigify on and listed in the preferences (the same as ticking it), the rig generated and
the Daz bones following it, the summary saying this call enabled Rigify; a second call finds it on.
"""

import os
import sys

import addon_utils
import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)


def rigify_on():
    return bool(addon_utils.check("rigify")[1])


def main():
    args = _ext.script_args()
    folder = os.path.abspath(args["pkg"])
    checks, info = {}, {"blender": bpy.app.version_string}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    checks["rigify_off_at_start"] = not rigify_on() and "rigify" not in bpy.context.preferences.addons
    importer = _ext.install()
    rigify_rig = sys.modules[_ext.MODULE + ".rigify_rig"]
    report = importer.import_package(folder, bpy.context, apply_daz_pose=False, animation=False)
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("dbb_id") == "Genesis9"), None)
    checks["figure_imported"] = arm is not None
    info["objects"] = len(report["objects"])
    if arm is None:
        return checks, info
    for o in bpy.context.view_layer.objects.selected:
        o.select_set(False)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)

    # negative control: no auto-enable -> the operator refuses, Rigify stays off
    shipped = rigify_rig.ensure_rigify
    rigify_rig.ensure_rigify = lambda: False
    try:
        try:
            refused = bpy.ops.object.dbb_add_rigify()
        except RuntimeError as e:  # the operator's ERROR report reaches a script as RuntimeError
            refused, info["refusal"] = {"CANCELLED"}, str(e)
    finally:
        rigify_rig.ensure_rigify = shipped
    checks["without_auto_enable_refused"] = refused == {"CANCELLED"} and not rigify_on() \
        and "Rigify is not enabled" in info.get("refusal", "") and not arm.get("dbb_rigify")

    # as shipped: enabled, generated, following
    summary = {}
    real_add = rigify_rig.add_rigify

    def spy(context, daz_rig):  # keeps the summary the operator reports
        summary.update(real_add(context, daz_rig))
        return summary

    rigify_rig.add_rigify = spy
    try:
        r = bpy.ops.object.dbb_add_rigify()
    finally:
        rigify_rig.add_rigify = real_add
    info["summary"] = {k: v for k, v in summary.items() if k != "ik_stretch_off"}
    rig = bpy.data.objects.get(arm.get("dbb_rigify", ""))
    checks["operator_finished"] = r == {"FINISHED"}
    checks["rigify_enabled_by_it"] = rigify_on() and summary.get("rigify_enabled") is True
    checks["listed_like_ticking_it"] = "rigify" in bpy.context.preferences.addons
    checks["rig_generated"] = rig is not None and rig.type == "ARMATURE" and summary.get("rig") == rig.name
    following = [pb.name for pb in arm.pose.bones
                 if any(c.name == rigify_rig.CONSTRAINT and c.target == rig for c in pb.constraints)] if rig else []
    info["following"] = len(following)
    checks["daz_bones_follow"] = len(following) > 0 and summary.get("followed") == len(following)
    checks["second_call_finds_it_on"] = rigify_rig.ensure_rigify() is False
    return checks, info


checks, info = main()
_ext.finish(_ext.script_args(), checks, info)
