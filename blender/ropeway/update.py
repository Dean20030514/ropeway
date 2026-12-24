# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Updates of figures already in the scene, without importing them again.

Pose updates (format/SPEC.md "Pose updates", plan item 14.2): the pose, slider values, transform and animation Daz
sends, put onto their armatures. Every figure the package updates is found first (as a figure fitted to one already in
the scene is, by name, asset, vertex count, joint centres and rest-shape samples); when one is missing nothing
changes. Then each armature takes the figure's transform, its bones (and the bones of clothing fitted to it) the pose
as an import gives it, its sliders their values; a Rigify control rig made by this extension gets the pose on its
controls (rigify_rig.match_pose); the animation goes into new actions, the old ones kept.

Slider updates (format/SPEC.md "Slider updates", plan item 14.3): slider groups added to a figure imported without
them, and to the clothing on it. The formulas each mesh was imported with (importer.store_formulas) are merged with
the update's, checked, and the figure's drivers made anew from them.
"""

import time

import bpy
import numpy as np

from . import importer, rigify_rig
from .dbb_format import arkit, formula, sliders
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
    """Every slider of the update that the armature has takes its value (also the value the sidebar resets to), except
    shape sliders: the shape stays what the user set in Blender, the rest shape the one sent first (format/SPEC.md
    "Pose updates", plan item 21.1). Returns how many."""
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
            if c.get("shape") or meta[c["id"]].get("shape"):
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
    their controls hold the user's own part (Genesis 9's twist bones, eyelids, pectorals); the limits are Daz's now
    (importer.add_limits). Returns how many bones."""
    world = {p["bone"]: p["world_matrix"] for p in rec["pose"]}
    order = [b["name"] for b in rec["skeleton"]]
    centers = {}
    own = {}  # fitted figure -> the bones only it has
    for frec in family[1:]:  # bones only a fitted figure has (a skirt's, the tongue of Genesis 9 Mouth)
        posed = {p["bone"]: p["world_matrix"] for p in frec["pose"]}
        for b in frec["skeleton"]:
            if b["name"] not in world:
                world[b["name"]] = posed[b["name"]]
                order.append(b["name"])
                centers[b["name"]] = b["center"]
                own.setdefault(frec["id"], set()).add(b["name"])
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
    importer.add_limits(rig, rec)  # the limits as Daz has them now (plan item 17.3)
    for frec in family[1:]:
        importer.add_limits(rig, frec, own.get(frec["id"], set()) - set(moved))
    importer.apply_pose(rig, rec, world, keep)
    for frec in family:
        chain = importer._fitted_chain(frec, objects)
        try:
            values = importer.control_values(frec, chain)
        except formula.FormulaError as e:
            report.warn(f"{frec['label']}: controls not evaluated: {e}")
            continue
        importer.apply_user_channels(rig, frec, values, chain)
    if rec.get("driven_channels"):  # a fitted figure has none (format/SPEC.md "Controls")
        importer.add_correctives(rig, mesh_obj, rec, report, importer._fitted_chain(rec, objects), driven_only=True)
    return len(keep)


def apply_updates(context, pkg, report, animation=True, set_timeline=True):
    """Puts the package's updates onto the figures they name (see the module). Raises importer.ImportError_ before
    changing anything when a figure is not in the scene. Returns the import report's dict."""
    t0 = time.monotonic()
    objects = dict(pkg.objects)
    ordered = pkg.object_list()
    if ordered[0]["update"] == "sliders":  # one kind per package (rule 26)
        return apply_slider_updates(context, pkg, report)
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
        importer.place_figure(rig, rec)
        entry["updated"]["sliders"] = _set_sliders(rig, family, report)
        entry["updated"]["bones"] = _pose(rig, mesh_obj, rec, family, objects, report)
        _keep_pose(rig, mesh_obj, family)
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


def merge_controls(kept, new, pose=False):
    """Control records by id (format/SPEC.md "Slider updates"): a kept slider stays one; else a slider of `new` comes
    in; else a formula of `new` replaces a kept formula (keeping its own value: what the figure was imported with) or a
    kept constant; else the kept one stays. `pose` (a pose update): only formulas replace kept formulas, with their own
    values (a driven channel's holds the user's part of the new pose), when every control they read is kept."""
    out = {c["id"]: c for c in kept}
    for c in new:
        k = out.get(c["id"])
        if pose:
            if k is not None and k["inputs"] and not k["slider"] and c["inputs"] and not c["slider"] and all(
                    "control" not in inp["source"] or inp["source"]["control"] in out for inp in c["inputs"]):
                out[c["id"]] = c
        elif k is None or (not k["slider"] and c["slider"]):
            out[c["id"]] = c
        elif not k["slider"] and c["inputs"]:
            out[c["id"]] = dict(c, value=k["value"]) if k["inputs"] else c
    return list(out.values())


def _merge_by(kept, new, key):
    out = {key(x): x for x in kept}
    out.update((key(x), x) for x in new)
    return list(out.values())


def _channel_key(d):
    return d["bone"], d["channel"], d["axis"]


def _pivot_key(d):
    return d["bone"], d["axis"], d.get("point", "center")


def merge_formulas(kept, rec):
    """The formulas kept on a mesh (importer.kept_formulas) with those of the slider update `rec` merged in, as a record
    add_correctives reads (with rec's id, name, label and conform_target). The kept scale channels and bone ends stay
    (a slider update has none, rule 26)."""
    out = dict(kept)
    out["controls"] = merge_controls(kept["controls"], rec["controls"])
    out["morphs"] = _merge_by(kept["morphs"], [dict({"name": m["name"], "kind": m["kind"], "control": m["control"]},
                                                    **({"base": m["base"]} if "base" in m else {}))
                                               for m in rec["morphs"]], lambda m: m["name"])
    for k in ("driven_channels", "offset_channels"):
        out[k] = _merge_by(kept[k], rec[k], _channel_key)
    out["driven_pivots"] = _merge_by(kept["driven_pivots"], rec["driven_pivots"], _pivot_key)
    out.update(id=rec["id"], name=rec["name"], label=rec["label"], conform_target=rec["conform_target"])
    return out


def _keep_pose(rig, mesh_obj, family):
    """After a pose update: the formulas kept on the meshes of the figure and its clothing (importer.store_formulas)
    take the update's pose and its formulas' own values, which the driven channels now have."""
    for rec in family:
        obj = mesh_obj if rec is family[0] else _member_mesh(rig, rec, by_count=False)
        kept = importer.kept_formulas(obj) if obj is not None else None
        if kept is None:
            continue
        kept["controls"] = merge_controls(kept["controls"], rec["controls"], pose=True)
        kept["pose"] = rec["pose"]
        importer.store_formulas(obj, kept)


def _member_mesh(rig, rec, by_count=True):
    """The mesh of a figure fitted to the figure of `rig` that the update record `rec` names (by name, asset and, with
    `by_count`, vertex count; a pose update has none), or None when there is not exactly one."""
    found = [o for o in _meshes(rig) if o.get("dbb_name") == rec["name"]
             and (o.get("dbb_asset_url") or "") == (rec["source"]["asset_url"] or "")
             and (not by_count or o.get("dbb_vertex_count") == rec["source"]["vertex_count"] == len(o.data.vertices))]
    return found[0] if len(found) == 1 else None


def _formula_problem(rig, members):
    """Why the merged formulas cannot be driven on `rig` (a control or bone they read is missing), or None.
    `members`: (update record, mesh object, merged record), the figure first."""
    bones = rig.data.bones
    have = {str(s["id"]) for s in rig.get("dbb_sliders", [])}
    figure_sliders = {c["id"] for c in members[0][2]["controls"] if c["slider"]} | have
    for rec, obj, merged in members:
        label = f"{rec['label']} ({obj.name})"
        controls = {c["id"]: c for c in merged["controls"]}
        try:
            formula.order(controls)
        except formula.FormulaError as e:
            return f"{label}: {e}"
        for c in merged["controls"]:
            if c["slider"] and c["id"] not in figure_sliders:
                return f"{label}: the slider {c['id']} is not one of {rig.name}'s"
            for inp in c["inputs"]:
                b = inp["source"].get("bone")
                if b is not None and b not in bones:
                    return f"{label}: {c['id']} reads the bone {b}, which {rig.name} does not have"
        for k in ("driven_channels", "offset_channels", "driven_pivots"):
            for d in merged[k]:
                if d["bone"] not in bones:
                    return f"{label}: {rig.name} has no bone {d['bone']}"
                if d["control"] not in controls:
                    return f"{label}: no control {d['control']}"
        for m in merged["morphs"]:
            if m["control"] and m["control"] not in controls:
                return f"{label}: no control {m['control']} for {m['name']}"
    return None


def _add_new_sliders(rig, recs):
    """Properties for the sliders of `recs` that `rig` does not have yet, listed after its own in rig["dbb_sliders"];
    returns their Control records."""
    old = [s.to_dict() if hasattr(s, "to_dict") else dict(s) for s in rig.get("dbb_sliders", [])]
    have = {str(s["id"]) for s in old}
    new, seen = [], set(have)
    for rec in recs:
        for c in rec["controls"]:
            if c["slider"] and c["id"] not in seen:
                seen.add(c["id"])
                new.append(c)
    if new:
        importer.add_sliders(rig, [{"controls": new}])  # lists only these
        rig["dbb_sliders"] = old + [s.to_dict() for s in rig["dbb_sliders"]]
    return new


def _remake_arkit(rig, rec, recs, report):
    """The ARKit names made again for the figure's sliders now (a new slider may be one they reach), with the values
    the user gave them. Returns how many names."""
    old = importer.arkit_layer(rig)
    values = {n: float(rig[n]) for n in old["names"] if n in rig}
    for t in old["targets"]:
        rig.driver_remove(importer.prop_path(arkit.own_property(t["id"])))
    n = importer.add_arkit(rig, rec, recs, report)
    for name, v in values.items():
        if name in rig:
            rig[name] = v
    return n


def _put_morphs(obj, rec):
    """The update's morphs as shape keys of `obj` (format/SPEC.md "Slider updates"): a key of the same name rewritten,
    else a new one; obj["dbb_morphs"] lists them. Returns (added, rewritten)."""
    if not rec["morphs"]:
        return 0, 0
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    ref = obj.data.shape_keys.reference_key.points
    basis = np.empty(3 * len(ref), dtype=np.float32)
    ref.foreach_get("co", basis)
    basis = basis.astype(np.float64)
    meta = {str(m["name"]): (m.to_dict() if hasattr(m, "to_dict") else dict(m)) for m in obj.get("dbb_morphs", [])}
    added = 0
    for mo in rec["morphs"]:
        _kb, made, meta[mo["name"]] = importer.put_shape_key(obj, mo, basis)
        added += made
    obj["dbb_morphs"] = list(meta.values())
    return added, len(rec["morphs"]) - added


def apply_slider_updates(context, pkg, report):
    """Adds the slider groups of the package's slider updates to the figures they name and the clothing on them (see
    the module). Raises importer.ImportError_ before changing anything when a figure, the formulas it was imported with,
    or a control or bone the merged formulas read is missing. Returns the import report's dict."""
    t0 = time.monotonic()
    objects = dict(pkg.objects)
    ordered = pkg.object_list()
    roots = [r for r in ordered if r["conform_target"] is None]
    plans = []
    for rec in roots:
        mesh_obj, rig, why = importer.find_fitted_figure(context, rec["update_of"])
        if mesh_obj is None:
            raise importer.ImportError_(f"{rec['label']}: {why}. Send the whole figure from Daz Studio first")
        if any(rig is p[2] for p in plans):
            raise importer.ImportError_(f"{rec['label']}: the package updates {rig.name} twice")
        members = []
        for frec in _family(rec, ordered, objects):
            obj = mesh_obj if frec is rec else _member_mesh(rig, frec)
            if obj is None:
                report.warn(f"{frec['label']}: not on {rig.name} in this scene, left out (send it whole)")
                continue
            kept = importer.kept_formulas(obj)
            if kept is None:
                raise importer.ImportError_(f"{frec['label']}: {obj.name} came in without the formulas sliders are "
                                            f"added to (an older version of Ferry). Send the whole figure from Daz "
                                            f"Studio once")
            members.append((frec, obj, merge_formulas(kept, frec)))
        problem = _formula_problem(rig, members)
        if problem:
            raise importer.ImportError_(f"{problem}; nothing changed. Send the whole figure from Daz Studio")
        names, roles = importer.slider_helper_roles(rig, [m for _r, _o, m in members])
        if any(importer.helper_name(n, r) not in rig.data.bones for n in names for r in roles(n)) and \
                (not rig.visible_get() or rig.hide_select):  # add_slider_helpers edits the armature
            raise importer.ImportError_(f"{rec['label']}: new sliders need helper bones on {rig.name}, which is "
                                        f"hidden or cannot be selected; show it and send again")
        plans.append((rec, mesh_obj, rig, members))
    report.timings["read"] = round(time.monotonic() - t0, 3)

    importer._object_mode(context)
    t = time.monotonic()
    out = {}
    for rec, mesh_obj, rig, members in plans:
        merged = [m for _r, _o, m in members]
        entry = {"object": mesh_obj.name, "vertices": 0, "faces": 0, "morphs": 0,
                 "updated": {"figure": mesh_obj.name, "armature": rig.name}}
        added = rewritten = 0
        for frec, obj, _m in members:
            a, r = _put_morphs(obj, frec)
            added, rewritten = added + a, rewritten + r
        new = _add_new_sliders(rig, merged)
        helpers = importer.add_slider_helpers(context, rig, merged)
        arkit_names = _remake_arkit(rig, merged[0], merged, report)
        by_id = {m["id"]: m for m in merged}
        meshes = {m["id"]: obj for _r, obj, m in members}
        drivers = {}
        for frec, obj, m in members:
            drivers[frec["id"]] = importer.add_correctives(rig, obj, m, report, importer._fitted_chain(m, by_id),
                                                           rebuild=True)
            target = meshes.get(m["conform_target"])
            if target is not None:  # a fitted figure's new keys follow the figure's
                importer._drive_from(target, obj, m, only={x["name"] for x in frec["morphs"] if not x["control"]})
            importer.store_formulas(obj, m)
        for c in new:  # the new sliders at their values in Daz; the others keep the user's
            rig[sliders.property_name(c["id"])] = float(c["value"])
        rig.update_tag()
        entry["morphs"] = added + rewritten
        entry["updated"].update(sliders=[c["id"] for c in new], added_keys=added, rewritten_keys=rewritten,
                                helper_bones=helpers, arkit=arkit_names, drivers=drivers)
        out[rec["id"]] = entry
    report.timings["sliders"] = round(time.monotonic() - t, 3)
    context.view_layer.update()
    report.objects.update(out)
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    first = plans[0][1]
    result["collection"] = next(iter(first.users_collection), context.scene.collection).name
    result["armatures"] = {}
    result["update"] = "sliders"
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
