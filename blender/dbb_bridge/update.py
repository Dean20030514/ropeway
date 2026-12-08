"""Pose updates (format/SPEC.md "Pose updates", plan item 14.2): the pose, slider values, transform and animation Daz
sends for figures already in the scene, put onto their armatures without importing anything.

Every figure the package updates is found first (as a figure fitted to one already in the scene is, by name, asset,
vertex count, joint centres and rest-shape samples); when one is missing nothing changes. Then each armature takes the
figure's transform, its bones (and the bones of clothing fitted to it) the pose as an import gives it, its sliders
their values; a Rigify control rig made by this extension gets the pose on its controls (rigify_rig.match_pose); the
animation goes into new actions, the old ones kept.
"""

import time

import bpy
from mathutils import Matrix

from . import importer, rigify_rig
from .dbb_format import axes, formula, sliders
from .dbb_format import animation as A

SHOWN = 8  # names listed in a warning


def _shown(names):
    return ", ".join(names[:SHOWN]) + (", ..." if len(names) > SHOWN else "")


def _missing(report, label, what, names, where):
    if names:
        report.warn(f"{label}: {len(names)} {what} not in {where}, left out: {_shown(names)}")


def _set_aside(id_data, what, report):
    """Takes away the action `id_data` plays (kept with a fake user), so the update shows; `what` names it in the
    warning. Returns the action's name or None."""
    ad = id_data.animation_data
    if ad is None or ad.action is None:
        return None
    action = ad.action
    action.use_fake_user = True
    ad.action = None
    report.warn(f"{what}: the action {action.name} is set aside (kept) so that what Daz Studio sent shows")
    return action.name


def _meshes(rig):
    """The meshes `rig` deforms (the figure and the clothing on it)."""
    return [o for o in bpy.data.objects if o.type == "MESH" and any(
        m.type == "ARMATURE" and m.object is rig for m in o.modifiers)]


def _new_action(obj, name):
    """A new action with a slot of its own for `obj`; the one it had is kept (fake user). Returns (new, old name)."""
    ad = obj.animation_data or obj.animation_data_create()
    old = ad.action
    if old is not None:
        old.use_fake_user = True
    action = bpy.data.actions.new(name)
    slot = action.slots.new(id_type="OBJECT", name=obj.name)
    ad.action = action
    ad.action_slot = slot
    return action, old.name if old is not None else None


def _family(rec, ordered, objects):
    return [rec] + [r for r in ordered if r is not rec and importer._figure_root(r, objects) is rec]


def _set_sliders(rig, family, report):
    """Every slider of the update that the armature has takes its value (also the value the sidebar resets to).
    Returns how many."""
    meta = {s["id"]: s for s in rig.get("dbb_sliders", [])}
    done, lost, seen = 0, [], set()
    for rec in family:
        for c in rec["controls"]:
            if not c["slider"] or c["id"] in seen:
                continue
            seen.add(c["id"])
            name = sliders.property_name(c["id"])
            if name not in rig or c["id"] not in meta:
                lost.append(c["id"])
                continue
            rig[name] = float(c["value"])
            meta[c["id"]]["value"] = float(c["value"])
            done += 1
    _missing(report, family[0]["label"], "sliders", lost, rig.name)
    rig.update_tag()
    return done


def _pose(rig, mesh_obj, rec, family, objects, report):
    """The figure's bones and the bones the figures fitted to it add take the update's pose, as an import poses them
    (importer.apply_pose, then the user's part on bones with slider parts); the driven channels are driven anew, as
    their controls hold the user's own part (Genesis 9's twist bones, eyelids, pectorals). Returns how many bones."""
    world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
    order = [b["name"] for b in rec["skeleton"]]
    centers = {}
    for frec in family[1:]:  # bones only a fitted figure has (a skirt's, the tongue of Genesis 9 Mouth)
        posed = {p["bone"]: p["world_matrix"] for p in frec["pose"]}
        for b in frec["skeleton"]:
            if b["name"] not in world:
                world[b["name"]] = posed[b["name"]]
                order.append(b["name"])
                centers[b["name"]] = b["center"]
    bones = rig.data.bones
    lost = [n for n in order if n not in bones]
    # a fitted figure's own bone must still be the one the armature has (the figure's own were matched already);
    # a centre its controls move is measured where they put it (Genesis 9 Mouth's tongue follows a toe corrective)
    pivoted = {p["bone"] for frec in family[1:] for p in frec.get("driven_pivots", [])}
    moved = [n for n, c in centers.items() if n in bones and n not in pivoted and "dbb_center" in bones[n] and max(
        abs(a - b) for a, b in zip(bones[n]["dbb_center"], c)) > importer.FIT_TOLERANCE_CM]
    _missing(report, rec["label"], "bones", lost, rig.name)
    if moved:
        report.warn(f"{rec['label']}: {len(moved)} bones of clothing have other joint centres in {rig.name}, left "
                    f"out (send the clothing whole again): {_shown(moved)}")
    keep = [n for n in order if n in bones and n not in moved]
    importer.apply_pose(rig, rec, world, keep)
    for frec in family:
        try:
            values = importer.control_values(frec, importer._fitted_chain(frec, objects))
        except formula.FormulaError as e:
            report.warn(f"{frec['label']}: controls not evaluated: {e}")
            continue
        importer.apply_user_channels(rig, frec, values)
    if rec.get("driven_channels"):  # a fitted figure has none (format/SPEC.md "Controls")
        importer.add_correctives(rig, mesh_obj, rec, report, importer._fitted_chain(rec, objects), driven_only=True)
    return len(keep)


def apply_updates(context, pkg, report, animation=True, set_timeline=True):
    """Puts the package's pose updates onto the figures they name (see the module). Raises importer.ImportError_
    before changing anything when a figure is not in the scene. Returns the import report's dict."""
    t0 = time.monotonic()
    objects = dict(pkg.objects)
    ordered = pkg.object_list()
    roots = [r for r in ordered if r["conform_target"] is None]
    found = {}
    for rec in roots:
        mesh_obj, rig, why = importer.find_fitted_figure(context, rec["update_of"])
        if mesh_obj is None:
            raise importer.ImportError_(f"{rec['label']}: {why}. Send the whole figure from Daz Studio first")
        if any(rig is r for _m, r in found.values()):
            raise importer.ImportError_(f"{rec['label']}: the package updates {rig.name} twice")
        found[rec["id"]] = (mesh_obj, rig)
    animated = animation and pkg.manifest.get("timeline") is not None and any(r.get("animation") for r in ordered)
    report.timings["read"] = round(time.monotonic() - t0, 3)

    importer._object_mode(context)
    t = time.monotonic()
    frames = None
    if animated:
        from . import animation as anim  # it imports importer
        frames = anim.scene_frames(context.scene, pkg.manifest["timeline"], set_timeline, report)
    out = {}
    for rec in roots:
        mesh_obj, rig = found[rec["id"]]
        family = _family(rec, ordered, objects)
        control = bpy.data.objects.get(rig.get("dbb_rigify") or "")
        entry = {"object": mesh_obj.name, "vertices": 0, "faces": 0, "morphs": 0,
                 "updated": {"figure": mesh_obj.name, "armature": rig.name}}
        # an action would hide the pose; the shape keys' would play morphs the update does not carry
        aside = [_set_aside(rig, rig.name, report)] if not animated else []
        aside += [_set_aside(o.data.shape_keys, f"{o.name}'s shape keys", report) for o in _meshes(rig)
                  if o.data.shape_keys is not None]
        entry["updated"]["set_aside"] = [n for n in aside if n]
        rig.matrix_world = Matrix(axes.matrix_to_blender(rec["world_matrix"]))
        entry["updated"]["sliders"] = _set_sliders(rig, family, report)
        entry["updated"]["bones"] = _pose(rig, mesh_obj, rec, family, objects, report)
        context.view_layer.update()
        if animated:
            from . import animation as anim
            action, old = _new_action(rig, f"{rig.name} Daz")
            entry["updated"]["action"], entry["updated"]["previous_action"] = action.name, old
            chains = {r["id"]: importer._fitted_chain(r, objects) for r in family}
            keys = anim.key_figure(rig, family, chains, frames, {}, report) if any(
                r.get("animation") for r in family) else 0
            keys += anim.key_objects({rig: A.world_series(rec, len(frames))}, frames, report)
            timeline = pkg.manifest["timeline"]
            rig["dbb_timeline"] = {"fps": float(timeline["fps"]), "start_frame": timeline["start_frame"],
                                   "frame_count": timeline["frame_count"], "first": frames[0], "last": frames[-1]}
            entry["updated"]["keys"] = keys
            context.scene.frame_set(context.scene.frame_current)
        if control is not None:
            entry["updated"]["rigify"] = _onto_controls(context, rig, control, animated, frames, report)
        out[rec["id"]] = entry
    report.timings["pose"] = round(time.monotonic() - t, 3)
    context.view_layer.update()
    report.objects.update(out)
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    first = found[roots[0]["id"]][0]
    result["collection"] = next(iter(first.users_collection), context.scene.collection).name
    result["armatures"] = {}
    result["update"] = "pose"
    return result


def _onto_controls(context, rig, control, animated, frames, report):
    """The Daz bones' pose (or keys) onto the Rigify rig's controls. Returns a summary."""
    try:
        if animated and any(rigify_rig._bone_of(fc.data_path) in rigify_rig.plan()[1]
                            for fc in rigify_rig._curves(rig)):
            action, old = _new_action(control, f"{control.name} Daz")
            done = rigify_rig.transfer_animation(context, rig, int(round(frames[0])), int(round(frames[-1])))
            return {"action": action.name, "previous_action": old, "frames": done["frames"],
                    "fk_error_cm": done["fk_error_cm"], "fk_error_where": done["fk_error_where"]}
        aside = _set_aside(control, control.name, report)  # its keys would take the controls away from the pose
        done = rigify_rig.match_pose(context, rig)
        return {"fk_error_cm": done["fk_error_cm"], "fk_error_where": done["fk_error_where"],
                "ik_joint_error_cm": done["ik_joint_error_cm"], "set_aside": aside}
    except rigify_rig.RigifyError as e:
        report.warn(f"{control.name}: the pose is on the Daz bones, not on the Rigify controls ({e})")
        return None
