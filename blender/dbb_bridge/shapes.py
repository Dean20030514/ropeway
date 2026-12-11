# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Apply the shape dialled in Blender to the figure's rest pose (plan item 21.2a, format/SPEC.md "Sliders").

A figure from Daz has its rest shape and skeleton measured with its shape sliders at the values it was sent with.
Dialled away from them, the sliders move joint centres through helper bones and add their morphs through shape keys
that take the control's value less its `base` (importer.add_correctives). Applying the shape makes the figure what Daz
would send at the shape dialled now, without Daz:

- the joint centres and bone ends the shape sliders move are measured at the new shape (their controls at the rest
  pose, every pose slider at 0, as the exporter measures them) and the rest bones are rebuilt there, the helper bones
  with them (importer.set_bone_frame, importer.place_helper); no shape control turns a bone (plan item 21.0);
- the rest mesh and every shape key of each mesh the armature deforms take what the morphs with a `base` add between
  the old and the new value, and those bases become the new values: every key stays, with the same deltas;
- the formulas kept on the meshes (importer.store_formulas) and the sliders' values as sent take the new shape, and
  every driver is made again from them (importer.add_correctives, as a slider update does);
- the figure's own scale, which the armature object holds as sent (importer.FIGURE_SCALE_SENT), becomes the new one;
- objects parented to a bone keep where they are.

Scales stay on the helper bones (Blender's rest bones hold none), as in a figure Daz sends (format/SPEC.md: the rest
shape holds no scale). With Ferry's Rigify rig (plan item 21.2b) its shape lock comes off first (the panel's Unlock
Shape); applying then bakes the pose it gives the Daz bones onto their own channels at every frame of its action
(rigify_rig.bake_to_daz), applies the shape, generates the Rigify rig again in place from the new rest bones
(rigify_rig.rebuild), puts the baked animation back onto its controls (transfer_animation, plan item 10.4; a pose
alone: match_pose) and locks the shape again. One undo step (the operator) takes it back.
"""

import bpy
import numpy as np

from . import importer, rigify_rig
from .dbb_format import axes, formula, pose


class ShapeError(Exception):
    """Why the shape cannot be applied; `changed` False: nothing was changed (else Edit > Undo takes it back)."""

    def __init__(self, message, changed=False):
        super().__init__(message)
        self.changed = changed


TOLERANCE = 1e-6  # a shape slider within this of its rest value is at the rest shape


def shape_values(rig):
    """(Shape slider id -> value now, id -> the value the rest shape was measured at)."""
    now, rest = {}, {}
    for s in rig.get("dbb_sliders", []):
        if s.get("shape"):
            now[str(s["id"])] = float(rig.get(s["prop"], s["value"]))
            rest[str(s["id"])] = float(s["value"])
    return now, rest


def why_not(rig):
    """Why the shape of `rig` cannot be applied now (a short reason), or None. Cheap: the panel asks on every redraw."""
    now, rest = shape_values(rig)
    if not now:
        return "The figure has no shape sliders (send it from Daz Studio with a shape group)"
    if all(abs(now[k] - rest[k]) <= TOLERANCE for k in now):
        return "The shape sliders are at the rest shape already"
    locked = importer.shape_lock(rig)
    if locked:
        return f"The shape is locked by the Rigify rig {locked}: Unlock Shape first"
    return None


def _members(rig):
    """[(mesh object, kept formulas)] of the meshes `rig` deforms that kept their formulas, the figure's first and each
    fitted figure after the one it is fitted to; each kept dict gets its id, label and conform_target (one fitted to
    a figure the record does not name, or imported before conform_target was kept, is the armature's figure's)."""
    root = rig.get("dbb_id")
    found = []
    for o in bpy.data.objects:
        if o.type != "MESH" or not any(m.type == "ARMATURE" and m.object is rig for m in o.modifiers):
            continue
        kept = importer.kept_formulas(o)
        if kept is None:
            continue
        kept["id"] = kept.get("id") or o.get("dbb_id")
        kept["label"] = o.get("dbb_label") or o.name
        found.append((o, kept))
    ids = [k["id"] for _o, k in found]
    twice = sorted({i for i in ids if ids.count(i) > 1})
    if twice:
        raise ShapeError(f"{rig.name} deforms two meshes from the same Daz object ({twice[0]}): delete the copy, or "
                         f"take its Armature modifier off")
    if root not in ids:
        raise ShapeError(f"{rig.name}: its figure's mesh, with the formulas it was imported with, is not in the scene")
    for _o, k in found:
        if k["id"] == root:
            k["conform_target"] = None
        elif k.get("conform_target") not in ids:
            k["conform_target"] = root
    by_id = {k["id"]: k for _o, k in found}
    return sorted(found, key=lambda m: len(importer._fitted_chain(m[1], by_id))), by_id


def _rest_values(chain, shape):
    """Control id -> value at the rest pose with the shape sliders at `shape` and every other slider at 0: where the
    exporter measures the rest shape, centres, ends and bases (format/SPEC.md "Sliders"). A bone a control reads shows
    there what its formulas give its channels on top of the own value 0 (`offset_channels`: Genesis 9's eyes turn 3
    degrees about Y, which its BaseAnime eye morphs read; `driven_channels`), worked out until it settles."""
    controls, channels, driven = {}, {}, set()
    for k in reversed(chain):  # the nearest record's last, so its own win
        controls.update({c["id"]: c for c in k["controls"]})
        for key in ("offset_channels", "driven_channels"):
            channels.update({(d["bone"], d["channel"], d["axis"]): d["control"] for d in k.get(key, [])})
        driven.update(d["control"] for d in k.get("driven_channels", []))
    own = {cid: float(shape.get(cid, 0.0)) for cid, c in controls.items() if c.get("slider")}
    # a driven channel's control `value` is the user's part as exported: 0 at the rest pose
    own.update({cid: 0.0 for cid in driven if cid in controls and not controls[cid].get("slider")})
    channels = {key: cid for key, cid in channels.items() if key[1] == "rotation" and cid in controls}
    shown = {}

    def read(src):
        return shown.get((src.get("bone"), src.get("channel", "rotation"), src.get("axis")), 0.0)

    for _ in range(len(channels) + 2):  # Daz's formulas have no cycles: each pass settles one more link
        values = formula.evaluate(controls, read, own)
        now = {key: float(values[cid]) for key, cid in channels.items()}
        if all(abs(v - shown.get(key, 0.0)) <= 1e-9 for key, v in now.items()):
            return values
        shown = now
    raise formula.FormulaError("the rest pose's bone channels do not settle")


def _twist_axis(bone):
    return importer.bone_frame(bone)[3]


def plan(rig):
    """What applying the shape of `rig` changes, worked out without changing anything: a dict with "members"
    ([(mesh object, kept formulas)]), "by_id", "shape" (the shape slider values now), "bones" (bone name -> its record
    at the new shape, for the bones whose centre or end moves), "owner" (bone name -> (id of the record whose pivots
    move it, its centre before)), "bases" (member id -> morph name -> (old, new)). Raises ShapeError."""
    why = why_not(rig)
    if why:
        raise ShapeError(f"{rig.name}: {why}")
    if not rig.visible_get() or rig.hide_select:
        raise ShapeError(f"{rig.name} is hidden or cannot be selected: its rest bones are edited, show it first")
    members, by_id = _members(rig)
    shape, _rest = shape_values(rig)
    values = {}
    for _o, k in members:
        try:
            values[k["id"]] = _rest_values(importer._fitted_chain(k, by_id), shape)
        except formula.FormulaError as e:
            raise ShapeError(f"{k['label']}: controls not evaluated: {e}") from None

    have = rig.data.bones
    bones, owner = {}, {}
    for _o, k in members:
        skeleton = {b["name"]: b for b in k["skeleton"]}
        pivots = [p for p in k.get("driven_pivots", []) if p["bone"] in skeleton]
        moved = {point: pose.current_centers(k["skeleton"], pivots, values[k["id"]], point)
                 for point in ("center", "end")}
        for name in set(moved["center"]) | set(moved["end"]):
            if name in bones or name not in have or "dbb_center" not in have[name]:
                continue  # the figure's own pivots first; a bone left out of the armature is not drawn
            b = skeleton[name]
            new = dict(b, center=moved["center"].get(name, b["center"]), end=moved["end"].get(name, b["end"]))
            if max(abs(float(x) - float(y)) for x, y in zip(new["center"] + new["end"], b["center"] + b["end"])) <= 0:
                continue
            if sum(a * c for a, c in zip(_twist_axis(b), _twist_axis(new))) < 0.0:
                raise ShapeError(f"{k['label']}: at this shape the end of {name} passes its joint centre, which turns "
                                 f"the bone around; nothing changed")
            bones[name], owner[name] = new, (k["id"], [float(v) for v in b["center"]])

    bases = {}
    for _o, k in members:
        chain = importer._fitted_chain(k, by_id)
        mine = bases[k["id"]] = {}
        for m in k["morphs"]:
            if "base" not in m:
                continue
            if m["control"]:
                new = values[k["id"]].get(m["control"])
            else:  # it follows the key of the same name of the figure it is fitted to, with that key's base
                new = next((bases[t["id"]][m["name"]][1] for t in chain[1:]
                            if m["name"] in bases.get(t["id"], {})), None)
            if new is not None:
                mine[m["name"]] = (float(m["base"]), float(new))
    return {"members": members, "by_id": by_id, "shape": shape, "bones": bones, "owner": owner, "bases": bases}


def _coords(kb):
    pts = importer._key_points(kb)
    a = np.empty(3 * len(pts), dtype=np.float32)
    pts.foreach_get("co", a)
    return a.astype(np.float64)


def shift_rest(obj, bases):
    """Add to the rest mesh and every shape key of `obj` what its keys `bases` (name -> (old base, new base)) add
    between the two: its rest shape at the new bases, each key's delta kept. Returns the largest move (cm)."""
    keys = obj.data.shape_keys
    if keys is None or not bases:
        return 0.0
    shift = None
    for name, (old, new) in bases.items():
        kb = keys.key_blocks.get(name)
        if kb is None or kb == keys.reference_key or new == old:
            continue
        delta = _coords(kb) - _coords(kb.relative_key)
        shift = (new - old) * delta if shift is None else shift + (new - old) * delta
    if shift is None or not shift.any():
        return 0.0
    for kb in keys.key_blocks:
        importer._key_points(kb).foreach_set("co", (_coords(kb) + shift).astype(np.float32))
    obj.data.vertices.foreach_set("co", _coords(keys.reference_key).astype(np.float32))
    obj.data.update()
    return float(np.abs(shift).max()) / axes.DAZ_TO_BLENDER_SCALE


def _bone_children(rig):
    """[(object, the matrix its bone parent gives it now, its matrix_basis, its parent inverse)] of the objects
    parented to a bone of `rig`."""
    out = []
    for o in bpy.data.objects:
        if rig is not None and o.parent is rig and o.parent_type == "BONE" and o.parent_bone in rig.data.bones:
            try:
                out.append((o, o.matrix_world @ (o.matrix_parent_inverse @ o.matrix_basis).inverted(),
                            o.matrix_basis.copy(), o.matrix_parent_inverse.copy()))
            except ValueError:  # a zero scale: it stays as it is
                continue
    return out


def _keep_children(view_layer, held):
    """Put each object of `held` (`_bone_children`) where it was, though its bone's rest (and tail) moved, or Rigify
    moved it when it generated its parent again."""
    for o, _before, basis, inverse in held:
        o.matrix_basis, o.matrix_parent_inverse = basis, inverse
    view_layer.update()
    for o, before, basis, inverse in held:
        now = o.matrix_world @ (inverse @ basis).inverted()
        o.matrix_parent_inverse = now.inverted() @ before @ inverse


def _edit(ebs, bones):
    for name, bone in bones.items():
        eb = ebs.get(name)
        if eb is None:
            continue
        importer.set_bone_frame(eb, bone)
        for role in ("offset", "pivot+", "pivot-", "figure"):
            helper = ebs.get(importer.helper_name(name, role))
            if helper is not None:
                importer.place_helper(helper, eb, role)


def _scale_curves(rig, k):
    """Scale the keys of the armature object's scale F-curves by `k` (an animated figure's world, as imported)."""
    ad = rig.animation_data
    if ad is None or ad.action is None:
        return 0
    from bpy_extras import anim_utils
    bag = anim_utils.action_get_channelbag_for_slot(ad.action, ad.action_slot)
    n = 0
    for fc in (bag.fcurves if bag else []):
        if fc.data_path != "scale":
            continue
        for kp in fc.keyframe_points:
            kp.co[1] *= k
            kp.handle_left[1] *= k
            kp.handle_right[1] *= k
        fc.update()
        n += 1
    return n


def apply_shape(context, rig):
    """Make the shape the sliders of `rig` give now the figure's rest shape (see the module). Raises ShapeError before
    changing anything (or, `changed`, when the Rigify rig could not be made again). Returns a summary: "bones" (rest
    bones moved), "meshes" (mesh name -> largest move of its rest shape, cm), "drivers" (record id ->
    add_correctives' counts), "figure_scale" ([old, new] or None), "warnings"; with a Rigify rig also "baked"
    (rigify_rig.bake_to_daz), "rigify" (rigify_rig.rebuild) and "animation" (transfer_animation's or match_pose's
    report)."""
    p = plan(rig)
    control = rigify_rig.control_rig(rig)
    if control is not None:
        try:
            rigify_rig.check_rebuild(context, rig)
        except rigify_rig.RigifyError as e:
            raise ShapeError(f"{rig.name}: {e}") from None
    importer._object_mode(context)
    view_layer = context.view_layer
    selected = [o for o in view_layer.objects.selected]
    active = view_layer.objects.active
    view_layer.update()
    held = _bone_children(rig) + _bone_children(control)
    baked = rigify_rig.bake_to_daz(context, rig) if control is not None else None
    out = _apply(context, rig, p)
    if control is not None:
        out["baked"] = baked
        try:
            out["rigify"] = rigify_rig.rebuild(context, rig)
            if baked["frames"]:
                out["animation"] = rigify_rig.transfer_animation(context, rig, *baked["frames"])
            else:
                out["animation"] = rigify_rig.match_pose(context, rig)
        except rigify_rig.RigifyError as e:
            raise ShapeError(f"{rig.name}: the shape was applied, but the Rigify rig {control.name} was not made "
                             f"again ({e}): Edit > Undo takes it back", changed=True) from None
        importer.lock_shapes(rig, control.name)
        importer._object_mode(context)
    view_layer.update()
    _keep_children(view_layer, held)
    for o in view_layer.objects.selected:
        o.select_set(False)
    for o in selected:
        if o.name in view_layer.objects:
            o.select_set(True)
    view_layer.objects.active = active
    view_layer.update()
    return out


def _apply(context, rig, p):
    """apply_shape's own part: rest meshes, rest bones, kept formulas, sliders, drivers and the figure's scale."""
    view_layer = context.view_layer
    old_scale = rig.get(importer.FIGURE_SCALE_SENT)
    daz = importer.daz_shape(rig)  # what Daz has: the shape sent, until the shape goes back to it (plan item 21.2c)

    meshes = {o.name: shift_rest(o, p["bases"][k["id"]]) for o, k in p["members"]}
    if p["bones"]:
        mirror = rig.data.use_mirror_x
        rig.data.use_mirror_x = False  # edit bones would move their mirrored twins too
        try:
            importer._edit_bones(context, rig, lambda ebs: _edit(ebs, p["bones"]))
        finally:
            rig.data.use_mirror_x = mirror
        for name, bone in p["bones"].items():
            rig.data.bones[name]["dbb_center"] = [float(v) for v in bone["center"]]

    # the kept formulas at the new shape: skeletons (a fitted figure's copy of a moved bone too, where it was the
    # figure's), bases, the shape sliders' own values
    shape = p["shape"]
    for _o, k in p["members"]:
        for b in k["skeleton"]:
            new = p["bones"].get(b["name"])
            if new is None:
                continue
            oid, was = p["owner"][b["name"]]
            same = oid == k["id"] or max(abs(float(x) - y) for x, y in zip(
                b["center"], was)) <= importer.FIT_TOLERANCE_CM
            if same:
                b["center"], b["end"] = list(new["center"]), list(new["end"])
        for m in k["morphs"]:
            if m["name"] in p["bases"][k["id"]]:
                m["base"] = p["bases"][k["id"]][m["name"]][1]
        for c in k["controls"]:
            if c.get("slider") and c["id"] in shape:
                c["value"] = shape[c["id"]]
    meta = [s.to_dict() if hasattr(s, "to_dict") else dict(s) for s in rig.get("dbb_sliders", [])]
    for s in meta:
        if s.get("shape") and str(s["id"]) in shape:
            s["value"] = shape[str(s["id"])]
            rig.id_properties_ui(s["prop"]).update(default=s["value"])
    rig["dbb_sliders"] = meta
    importer.set_daz_shape(rig, daz)

    report = importer.Report(None)
    drivers = {}
    for o, k in p["members"]:
        drivers[k["id"]] = importer.add_correctives(rig, o, k, report, importer._fitted_chain(k, p["by_id"]),
                                                    rebuild=True)
        importer.store_formulas(o, k)
    new_scale = rig.get(importer.FIGURE_SCALE_SENT)
    figure_scale = None
    if old_scale and new_scale and float(new_scale) != float(old_scale):
        k = float(new_scale) / float(old_scale)
        rig.scale = rig.scale * k
        _scale_curves(rig, k)
        figure_scale = [float(old_scale), float(new_scale)]
    rig.update_tag()
    view_layer.update()
    return {"bones": len(p["bones"]), "meshes": meshes, "drivers": drivers, "figure_scale": figure_scale,
            "shape": dict(shape), "warnings": report.warnings}
