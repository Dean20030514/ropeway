# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Give figures already in the scene the shape (root plan item 83) and the materials (plan item 100) they have in Daz
Studio now.

A whole package of a figure sent before (importer.import_package with `update_figure`, `update_materials` or both) then
brings no new objects. The materials: looks.py. The shape: the figure of the same asset, mesh and bones takes it, and
what was done to it in Blender stays. sent.py keeps what Daz sent last, so that the two can be told apart:

- the rest mesh and every shape key move by what changed in Daz: a sculpt on the Basis and the user's own shape keys
  stay on top. A shape key from Daz is written again only when its deltas changed there and it still has those sent
  before: one the user edited stays, with a warning. Its value, and a shape slider's, becomes Daz's unless the user
  moved it;
- the rest bones go to the new joint centres, the user's own bones with the bone they hang from; the scales of the
  figure and of its bones (a character's proportions) change by the same factor in the pose and in the keys;
- the formulas kept on the meshes become the package's, and every driver is made again from them. The pose stays: the
  pose sliders, and what a pose adds to the bones without one, keep what Blender has;
- a Rigify rig is generated again at the new joints and gets its action, pose, constraints and drivers back;
- clothing that is not in the package follows the shape sliders only, as "Apply Shape to Rest Pose" moves it. Clothing
  whose mesh is linked from another file or used by another object stays as it is, with a warning.

The package's pose, animation, HD shapes, props, cameras and lights are left out. Everything is checked
first: when the figure cannot be updated, importer.ImportError_ says why and nothing changed.
"""

import time

import bpy
import numpy as np
from mathutils import Matrix

from . import exporter, importer, looks, rigify_rig, sculpts, sent, shapes, update
from .dbb_format import arrays, axes, drivers, dson, formula, package, sliders
from .dbb_format.pose import channel_map
from .language import some

SAME = 1e-6  # values and scales this close are the same
BINDS = {"SURFACE_DEFORM": "is_bound", "MESH_DEFORM": "is_bound", "LAPLACIANDEFORM": "is_bind",
         "CORRECTIVE_SMOOTH": "is_bind"}  # modifiers that keep the shape they were bound at


class Unsure(importer.ImportError_):
    """A figure from an older version, whose package is gone: what was sculpted on its Basis would be lost
    (`lose_sculpts` goes on without it)."""


# ------------------------------------------------------------------ checked first

def _mesh_problem(obj, rec):
    """Why the mesh of `obj` is not the one of the record `rec`, or None."""
    me, n = obj.data, rec["mesh"]["vertex_count"]
    if len(me.vertices) != n:
        return f"{obj.name} has {len(me.vertices)} vertices, its Daz mesh {n}"
    if dson.topology_fingerprint(n, exporter.mesh_faces(me)) != dson.topology_fingerprint(n, rec["mesh"]["faces"]):
        return f"the faces or the vertex order of {obj.name} are not those of its Daz mesh"
    return None


def _shared(obj):
    """Why the mesh object `obj` cannot be changed alone, or None."""
    if any(x.library or x.override_library for x in (obj, obj.data)):
        return f"{obj.name} is linked from another file"
    if sum(o.data == obj.data for o in bpy.data.objects) > 1:
        return f"another object uses the mesh of {obj.name}: make it single-user first"
    return None


def _bone_problem(rig, rec, kept, own):
    """Why the bones `own` (names) of `rig` cannot take the joints of the record `rec`, or None. `kept`: the formulas
    kept on its mesh."""
    new = {b["name"]: b for b in rec["skeleton"]}
    other = sorted(own ^ set(new) if rec["conform_target"] is None else own - set(new))
    if other:
        return f"its bones are not those of {rig.name}: {some(other)}"
    was = {b["name"]: b for b in kept["skeleton"]}
    turned = []
    for name in sorted(own):
        bone, b = rig.data.bones[name], new[name]
        q, p = [float(v) for v in bone["dbb_orientation"]], b["orientation"]
        sign = -1.0 if sum(x * y for x, y in zip(q, p)) < 0.0 else 1.0
        if (bone.get("dbb_parent") or None) != b["parent"] or bone["dbb_rotation_order"] != b["rotation_order"] or \
                max(abs(x - sign * y) for x, y in zip(q, p)) > 1e-5 or \
                (name in was and channel_map(was[name]) != channel_map(b)):
            turned.append(name)
    return f"bones have other axes, parents or rotation orders in Daz Studio now: {some(turned)}" if turned else None


def _keys(obj):
    return obj.data.shape_keys.key_blocks if obj.data.shape_keys else {}


def _daz_morphs(obj):
    return {str(m["name"]): m for m in importer.records(obj, "dbb_morphs")}


def _morph_problem(obj, rec, figure):
    """Why the shape keys of `obj` cannot take the morphs of the record `rec`, or None. Correctives the shape does not
    use any more may be missing, on what the figure wears (`figure` false) any morph, and always a sculpt of the
    user's (sculpts.py)."""
    keys, ours = _keys(obj), _daz_morphs(obj)
    names = {m["name"] for m in rec["morphs"]}
    theirs = {s["name"] for s in rec.get("sculpts") or []} | set(sent.sculpts(obj))
    clash = sorted(n for n in names if n in keys and n not in ours and n not in theirs)
    if clash:
        return f"{obj.name} has a shape key of your own named like a morph Daz Studio sends now: rename {some(clash)}"
    gone = [m for n, m in ours.items() if n in keys and n not in names]
    if not figure or not gone:
        return None
    lost = [m["label"] for m in gone if m["kind"] != "corrective" and str(m["name"]) not in theirs]
    if lost:
        return f"the package lacks its morphs {some(lost)}: send it with the morphs it was sent with before"
    if not any(m["kind"] == "corrective" for m in rec["morphs"]):
        return "the package has none of its corrective morphs: send it with them"
    return None


class _Packages:
    """The packages figures came in, for what older versions of Ropeway did not keep in the .blend."""

    def __init__(self):
        self.read = {}

    def objects(self, folder):
        """Every record of the package in `folder` by id, {} when there is none any more."""
        if folder not in self.read:
            try:
                self.read[folder] = dict(package.read_package(folder, buffers=True).objects)
            except (package.PackageError, OSError, TypeError):
                self.read[folder] = {}
        return self.read[folder]

    def record(self, obj):
        """(record of `obj`, all records) in its package, or (None, {}) when that is gone or has another object."""
        objects = self.objects(obj.get("dbb_package"))
        rec = objects.get(obj.get("dbb_id"))
        if rec is None or rec["type"] != "figure" or rec["name"] != obj.get("dbb_name") or rec.get("update") or \
                rec["mesh"]["vertex_count"] != len(obj.data.vertices):
            return None, {}
        return rec, objects

    def shape(self, rig, obj, own):
        """The rest shape (float32) `obj` came with, or None when its package is not the one it was made from any more:
        the joints of the bones `own` and half of the vertices must be where it has them."""
        rec, objects = self.record(obj)
        if rec is None:
            return None
        center = {b["name"]: b["center"] for b in rec["skeleton"]}
        if any(n not in center or max(abs(a - float(b)) for a, b in zip(rig.data.bones[n]["dbb_center"], center[n]))
               > importer.FIT_TOLERANCE_CM for n in own):
            return None
        root = importer._figure_root(rec, objects)
        verts = importer._follower_rest(rec, root, importer.Report(None)) if root is not rec else None
        rest = _points(verts if verts is not None else rec["mesh"]["vertices"])
        same = np.abs(rest - importer.rest_coords(obj.data)).reshape(-1, 3).max(axis=1) <= 1e-6
        return rest if same.mean() >= 0.5 else None

    def sums(self, obj):
        """Morph name -> the sums (sent.sums) of its deltas in the package of `obj`. It may have been written again
        since: a shape key with deltas Daz sent at any time was not edited."""
        rec, _objects = self.record(obj)
        return {m["name"]: sent.morph_sums(len(obj.data.vertices), m) for m in rec["morphs"]} if rec else {}

    def scales(self, rig, obj):
        """What sent.scales would have kept on `rig`, the armature of the figure `obj`, or None."""
        rec, objects = self.record(obj)
        if rec is None:
            return None
        family = importer.figure_family(rec, [r for r in objects.values() if r["type"] == "figure"], objects)
        return dict(zip(("figure", "bones"), _scales(rig, family, objects, importer.Report(None))))


def _points(vertices):
    return np.array(arrays.blender_points(vertices), dtype=np.float32)


def _scales(rig, family, objects, report):
    values = {}
    for r in family:
        try:
            values[r["id"]] = importer.control_values(r, importer._fitted_chain(r, objects))
        except formula.FormulaError as e:
            report.warn(f"{r['label']}: controls not evaluated: {e}")
            values[r["id"]] = None
    return importer.figure_scale(family[0]), importer.shape_scales(rig, family, objects, values)


def _new_formulas(kept, rec, target):
    """What importer.store_formulas keeps of the record `rec` on the mesh that has `kept`: `rec`'s formulas and joints
    under the ids the scene knows (`target`: the id of the figure it is fitted to), with the pose Blender has: the
    values of the pose sliders and of the user's part of driven channels, and what a pose without sliders turns the
    bones by (constant rotation offsets)."""
    was = {c["id"]: c for c in kept["controls"]}
    controls = {c["id"]: dict(c) for c in rec.get("controls", [])}

    def turn(d, of):  # an offset that no slider moves
        return d["channel"] == "rotation" and d["control"] in of and not of[d["control"]]["inputs"]

    offsets = [d for d in rec.get("offset_channels", []) if not turn(d, controls)]
    have = {(d["bone"], d["channel"], d["axis"]) for d in offsets}
    for d in kept["offset_channels"]:
        if turn(d, was) and (d["bone"], d["channel"], d["axis"]) not in have:
            offsets.append(d)
            controls[d["control"]] = dict(was[d["control"]])
    driven = {d["control"] for d in rec.get("driven_channels", [])}
    for cid, c in controls.items():
        if cid in was and (cid in driven or (c["slider"] and not c.get("shape"))):
            c["value"] = was[cid]["value"]
    return {"id": kept["id"], "name": rec["name"], "label": rec["label"], "conform_target": target,
            "controls": list(controls.values()), "morphs": rec["morphs"],
            "driven_channels": rec.get("driven_channels", []), "offset_channels": offsets,
            "scale_channels": rec.get("scale_channels", []), "driven_pivots": rec.get("driven_pivots", []),
            "skeleton": rec["skeleton"], "pose": kept["pose"]}


def _find(context, rec, refuse, onto=None):
    """(mesh object, armature) of the figure in the scene the record `rec` is of; else `refuse` is called with why.
    `onto`: importer.import_package's."""
    label = rec["label"]
    if onto is not None:
        return onto[rec["id"]]  # again.py: nothing linked
    named, why = importer.named_figures(context, label, rec["name"], rec["source"]["asset_url"])
    if not named:
        refuse(f"{why}, so there is nothing to update: send the whole figure")
    if len(named) > 1:
        chosen = importer.meant_figures(context, named, label)
        if len(chosen) != 1:
            refuse(f"{len(named)} figures {label} are in this scene: select the one to update")
        named = chosen
    mesh_obj, rig = named[0]
    if any(x.library or x.override_library for x in (mesh_obj, mesh_obj.data, rig, rig.data)):
        refuse(f"{mesh_obj.name} is linked from another file")
    return mesh_obj, rig


def _refuse(rec):
    def refuse(why, error=importer.ImportError_):
        raise error(f"{rec['label']}: {why}")
    return refuse


def _plan(context, rec, family, report, packages, lose_sculpts, onto):
    """What updating the shape of the figure of the record `rec` changes, worked out without changing anything
    (importer.ImportError_ when it cannot be updated)."""
    label, refuse = rec["label"], _refuse(rec)
    mesh_obj, rig = _find(context, rec, refuse, onto)
    if sum(o.data in (rig.data, mesh_obj.data) for o in bpy.data.objects) != 2:
        refuse(f"another object uses the same data as {mesh_obj.name} or {rig.name}: make it single-user first")
    if not rig.visible_get() or rig.hide_select:
        refuse(f"{rig.name} is hidden or cannot be selected: its rest bones are edited, show it first")
    try:
        members, _by_id = shapes._members(rig)
    except shapes.ShapeError as e:
        refuse(str(e))
    alone, whys = set(), {}  # clothing nothing is written to, and what is fitted to it: objects, record id -> why
    for o, k in members:
        why = whys.get(k["conform_target"]) or (_shared(o) if o != mesh_obj else None)
        if why:
            alone.add(o)
            whys[k["id"]] = why
            report.warn(f"{k['label']}: not updated ({why})")
    members = [m for m in members if m[0] not in alone]
    kept_on = {o: k for o, k in members}

    def owned(obj, kept):  # the bones it brought
        return {b.name for b in rig.data.bones if "dbb_center" in b and
                (b.get("dbb_follower") == kept["id"] if obj is not mesh_obj else not b.get("dbb_follower"))}

    pairs, ids = [], {rec["id"]: kept_on[mesh_obj]["id"]}
    for r in family:
        obj = mesh_obj if r is rec else update._member_mesh(rig, r)
        if obj in alone:
            continue
        why = "it is not on the figure in this scene, or has another mesh" if obj is None or obj not in kept_on else \
            _mesh_problem(obj, r) or _bone_problem(rig, r, kept_on[obj], owned(obj, kept_on[obj])) or \
            _morph_problem(obj, r, r is rec)
        if why and r is rec:
            refuse(why)
        if why:
            report.warn(f"{r['label']}: not updated ({why})")
            continue
        ids[r["id"]] = kept_on[obj]["id"]
        pairs.append((r, obj, kept_on[obj]))

    controls = {c["id"]: c for r in family for c in r["controls"] if c["slider"]}
    lost = [s["label"] for s in rig.get("dbb_sliders", []) if str(s["id"]) not in controls]
    if lost:
        refuse(f"the package lacks its sliders {some(lost)}: tick the same groups in Daz Studio")

    meshes = []
    for r, obj, kept in pairs:
        old = sent.rest(obj.data)
        if old is None:
            old = packages.shape(rig, obj, owned(obj, kept))
            if old is None and not lose_sculpts:
                refuse(f"it came from an older version of Ropeway, and the package it came in "
                       f"({obj.get('dbb_package')}) is gone or was written again since, so what was sculpted on the "
                       f"Basis of {obj.name} cannot be kept (shape keys can). Update Anyway in Blender's sidebar goes "
                       "on without it", Unsure)
            old = importer.rest_coords(obj.data) if old is None else old
        ours = _daz_morphs(obj)
        sums = {n: m["sent"] for n, m in ours.items() if isinstance(m.get("sent"), list)}
        if len(sums) < len(ours):  # from an older version
            sums = {**packages.sums(obj), **sums}
        verts = importer._follower_rest(r, rec, report) if r is not rec else None
        target = ids.get(r["conform_target"], ids[rec["id"]]) if r is not rec else None
        meshes.append({"record": r, "object": obj, "kept": kept, "old": old, "sums": sums,
                       "new": _points(verts if verts is not None else r["mesh"]["vertices"]),
                       "formulas": _new_formulas(kept, r, target)})
    problem = update._formula_problem(rig, [(m["record"], m["object"], m["formulas"]) for m in meshes])
    if problem:
        refuse(problem)

    control = rigify_rig.control_rig(rig)
    if control is not None:
        try:
            rigify_rig.check_rebuild(context, rig)
        except rigify_rig.RigifyError as e:
            refuse(str(e))
    noted = sent.scales(rig) or packages.scales(rig, mesh_obj) or \
        {"figure": list(rig.matrix_world.to_scale()), "bones": {pb.name: list(pb.scale) for pb in rig.pose.bones}}
    daz = importer.daz_shape(rig)
    now = {str(s["id"]): float(rig.get(s["prop"], s["value"])) for s in rig.get("dbb_sliders", [])}
    return {"rig": rig, "control": control, "meshes": meshes, "family": [m["record"] for m in meshes],
            "left": [m for m in members if m[0] not in {p[1] for p in pairs}], "alone": alone, "scales": noted,
            "shape": {cid: float(controls[cid]["value"]) for cid in daz},
            "yours": {cid: now[cid] for cid, v in daz.items() if abs(now[cid] - v) > shapes.TOLERANCE},
            "applied": importer.DAZ_SHAPE in rig}


# ------------------------------------------------------------------ then changed

def _drop_drivers(rig, members):
    """Remove the drivers importer.add_correctives made from the kept formulas of `members`, with the hidden properties
    they read; the helper bones they drove go to rest. Those of the user stay."""
    by_id = {k["id"]: k for _o, k in members}
    for obj, k in members:
        keys = _keys(obj)
        try:
            plan = drivers.plan(importer._fitted_chain(k, by_id), importer.rig_bones(rig), set(rig.pose.bones.keys()),
                                set(keys.keys()), False)
        except formula.FormulaError:  # it was not driven then
            continue
        for cid, _of in plan["hidden"] if plan else ():
            name = sliders.hidden_name(cid)
            if name in rig:
                rig.driver_remove(importer.prop_path(name))
                del rig[name]
        for name, path, index, *_rest in plan["jobs"] if plan else ():
            if path == "value":
                keys[name].driver_remove(path)
                continue
            pb = rig.pose.bones[name]
            if index is None:
                pb.driver_remove(path)
            else:
                pb.driver_remove(path, index)
            if "dbb_center" not in pb.bone:
                pb.matrix_basis = Matrix.Identity(4)


def _change(kb, basis, old, new):
    """What to do with the shape key `kb` from Daz, `basis` the reference shape: its deltas have the sums `new` in Daz
    now and had `old` when they came last (None: not known). "rewritten", "kept" (the user edited it, or that cannot be
    told) or None: nothing."""
    count = len(kb.points)
    if old is not None and sent.same(old, new, count):
        return None  # Daz did not change it
    points = np.empty(3 * count, dtype=np.float32)
    kb.points.foreach_get("co", points)
    now = sent.sums(points - basis)
    if sent.same(now, new, count):
        return None
    return "rewritten" if old is not None and sent.same(now, old, count) else "kept"


def _put_keys(obj, rec, sums):
    """The morphs of the record `rec` on the shape keys of `obj`, whose Basis has its new shape: a key Daz changed is
    written again unless the user edited it (`sums`: name -> the sums of the deltas it came with), a new one added, one
    the user deleted left out, one the shape does not use any more at 0. A sculpt of the user's (sculpts.py) stays as it
    is, at the value Daz has it at. Returns their names: {"rewritten", "kept", "added", "unused", "yours" (keys whose
    value the user had set)}."""
    out = {"rewritten": [], "kept": [], "added": [], "unused": [], "yours": []}
    theirs = {s["name"] for s in rec.get("sculpts") or []}
    noted = sent.sculpts(obj)
    if not rec["morphs"] and not _keys(obj):
        return out
    basis = importer.basis_coords(obj)
    ad = obj.data.shape_keys.animation_data
    driven = {fc.data_path for fc in ad.drivers} if ad is not None else set()
    meta = _daz_morphs(obj)
    for mo in rec["morphs"]:
        name, was = mo["name"], meta.get(mo["name"])
        if name in theirs and was is None and (name in noted or sculpts.shape_key(obj, name) is not None):
            continue  # a shape key of the user's
        kb = _keys(obj).get(name)
        if was is not None and kb is None:
            continue
        entry = importer.morph_meta(mo, len(obj.data.vertices))
        change = "added" if kb is None else _change(kb, basis, sums.get(name), entry["sent"])
        if change:
            out[change].append(name)
        if change in ("added", "rewritten"):
            kb, _made, entry = importer.put_shape_key(obj, mo, basis)
        if change == "added" and name in theirs:
            sent.put_sculpt(obj, name, name, mo["value"], True)
        if was is not None and mo["kind"] == "shape" and kb.path_from_id("value") not in driven:
            if abs(kb.value - float(was.get("value") or 0.0)) <= SAME:
                kb.value = float(mo["value"])
            elif abs(kb.value - float(mo["value"])) > SAME:
                out["yours"].append(name)
        meta[name] = entry
    names = {m["name"] for m in rec["morphs"]}
    for name, m in meta.items():
        kb = _keys(obj).get(name)
        if name not in names and name not in theirs and name not in noted and kb is not None:
            kb.driver_remove("value")
            kb.value = 0.0
            m["value"] = 0.0
            out["unused"].append(name)
    if meta:
        obj["dbb_morphs"] = list(meta.values())
    out["yours"] += [n for n in sculpts.follow(obj, rec) if n not in out["yours"]]
    return out


def _move_bones(context, rig, new):
    """The rest bones `new` (name -> Bone record) with their helper bones; any other bone goes with the nearest of them
    above it. Returns bone name -> how far a Daz bone of these others went (cm, Daz space)."""
    helpers = {importer.helper_name(n, r) for n in rig.data.bones.keys() for r in ("offset", "pivot+", "pivot-",
                                                                                   "figure")}
    moved = {}

    def edit(ebs):
        was = {n: ebs[n].head.copy() for n in new}
        loose = []
        for eb in ebs:
            above = eb
            while above is not None and above.name not in new:
                above = above.parent
            if eb.name in new or eb.name in helpers or above is None:
                continue
            loose.append((eb.name, above.name, eb.head.copy(), eb.tail.copy(), eb.roll, eb.use_connect))
            eb.use_connect = False
        shapes._edit(ebs, new)
        for name, above, head, tail, roll, connect in loose:
            eb = ebs[name]
            by = eb.parent.tail - head if connect else ebs[above].head - was[above]
            eb.head, eb.tail, eb.roll = head + by, tail + by, roll
            eb.use_connect = connect
            moved[name] = list(axes.point_to_daz(tuple(by)))

    importer._edit_bones(context, rig, edit)
    for name, b in new.items():
        importer.store_bone_data(rig, b, rig.data.bones[name].get("dbb_follower"))
    return {n: by for n, by in moved.items() if "dbb_center" in rig.data.bones[n]}


def _factors(old, new):
    """What takes each of the scales `old` to `new` (1 from a scale of 0)."""
    return [b / a if abs(a) > 1e-9 else 1.0 for a, b in zip(old, new)]


def _rescale(rig, old, new):
    """The scales Daz's shape gives `rig` and its bones, from `old` to `new` (sent.scales): the pose and the keys change
    by the same factor. Returns bone name -> factors, of the bones that change."""
    k = _factors(old["figure"], new["figure"])
    rig.scale = [a * b for a, b in zip(rig.scale, k)]
    shapes.scale_curves(rig, k)
    out = {}
    for name in set(old["bones"]) | set(new["bones"]):
        k = _factors(old["bones"].get(name, (1.0,) * 3), new["bones"].get(name, (1.0,) * 3))
        pb = rig.pose.bones.get(name)
        if pb is None or max(abs(v - 1.0) for v in k) <= SAME:
            continue
        pb.scale = [a * b for a, b in zip(pb.scale, k)]
        shapes.scale_curves(rig, k, pb.path_from_id("scale"))
        out[name] = k
    return out


def _left_out(rig, left, by_id, shape, new, owner):
    """Clothing `left` ([(object, kept formulas)]) that is not in the package takes what the shape sliders do to it at
    `shape` (slider id -> value), as shapes.apply_shape. `by_id`: every member's new formulas; `new`, `owner`: as
    shapes.move_skeleton takes them."""
    done = {i: {m["name"]: (m["base"], m["base"]) for m in k["morphs"] if "base" in m} for i, k in by_id.items()}
    for obj, k in left:
        chain = importer._fitted_chain(k, by_id)
        try:
            done[k["id"]] = shapes.new_bases(k, chain, sliders.rest_values(chain, shape), done)
        except formula.FormulaError:
            continue  # add_correctives says so
        shapes.shift_rest(obj, done[k["id"]])
        for m in k["morphs"]:
            if m["name"] in done[k["id"]]:
                m["base"] = done[k["id"]][m["name"]][1]
        for c in k["controls"]:
            if c.get("slider") and c["id"] in shape:
                c["value"] = shape[c["id"]]
        shapes.move_skeleton(k, new, owner)


def _apply(context, p, report):
    """Change the figure as the plan `p` says. Returns the summary for the import report."""
    rig, control, root = p["rig"], p["control"], p["meshes"][0]
    rigify = _Rigify(rig, control) if control is not None else None
    rigify_rig.untie(rig)
    if importer.SHAPE_LOCK in rig:  # else a driver on a shape slider is the user's own
        importer.unlock_shapes(rig)
    _drop_drivers(rig, [(m["object"], m["kept"]) for m in p["meshes"]] + p["left"])

    out = {"figure": root["object"].name, "armature": rig.name, "meshes": {}, "keys": {}}
    for m in p["meshes"]:
        obj, shift = m["object"], m["new"].astype(np.float64) - m["old"]
        if shift.any():
            importer.move_mesh(obj, shift)
        sent.change_rest(obj, m["new"], m["old"])
        out["meshes"][obj.name] = float(np.abs(shift).max()) / axes.DAZ_TO_BLENDER_SCALE
        out["keys"][obj.name] = _put_keys(obj, m["record"], m["sums"])

    bones, owner = {}, {}
    for m in p["meshes"]:
        for b in m["record"]["skeleton"]:
            bone = rig.data.bones.get(b["name"])
            if b["name"] not in bones and bone is not None and "dbb_center" in bone and \
                    (m is root or bone.get("dbb_follower") == m["kept"]["id"]):
                bones[b["name"]] = b
                owner[b["name"]] = (m["kept"]["id"], [float(v) for v in bone["dbb_center"]])
    carried = _move_bones(context, rig, bones)
    kept = {b["name"]: (k, b) for _o, k in p["left"] for b in k["skeleton"]}
    for name, by in carried.items():
        bone = rig.data.bones[name]
        was = [float(v) for v in bone["dbb_center"]]
        bone["dbb_center"] = [a + b for a, b in zip(was, by)]
        if name in kept:
            k, b = kept[name]
            owner[name] = (k["id"], was)
            bones[name] = dict(b, center=list(bone["dbb_center"]), end=[a + c for a, c in zip(b["end"], by)])

    by_id = {m["formulas"]["id"]: m["formulas"] for m in p["meshes"]}
    by_id.update({k["id"]: k for _o, k in p["left"]})
    _left_out(rig, p["left"], by_id, p["shape"], bones, owner)
    members = [(m["object"], m["formulas"]) for m in p["meshes"]] + p["left"]
    recs = [k for _o, k in members]
    added = update._add_new_sliders(rig, recs)
    importer.add_slider_helpers(context, rig, recs)
    if added:
        update._remake_arkit(rig, recs[0], recs, report)
    for c in added:
        rig[sliders.property_name(c["id"])] = float(c["value"])
    meta = importer.records(rig, "dbb_sliders")
    for s in meta:
        cid = str(s["id"])
        if cid in p["shape"]:  # Daz's now; a value the user set stays
            s["value"] = p["shape"][cid]
            rig.id_properties_ui(s["prop"]).update(default=s["value"])
            if cid not in p["yours"]:
                rig[s["prop"]] = s["value"]
    if meta:
        rig["dbb_sliders"] = meta
    if importer.DAZ_SHAPE in rig:
        del rig[importer.DAZ_SHAPE]

    meshes = {k["id"]: o for o, k in members}
    for obj, k in members:
        importer.add_correctives(rig, obj, k, report, importer._fitted_chain(k, by_id), rebuild=True)
        target = meshes.get(k["conform_target"])
        if target is not None:  # new and written keys follow the figure's
            importer._drive_from(target, obj, k, only={m["name"] for m in k["morphs"] if not m["control"]})
        importer.store_formulas(obj, k)
    figure, scaled = _scales(rig, p["family"], {r["id"]: r for r in p["family"]}, report)
    old = p["scales"]
    sent.put_scales(rig, figure, scaled)
    out["bones"] = len(bones)
    out["scaled"] = _rescale(rig, old, sent.scales(rig))
    rig.update_tag()

    # what the user dialled stays a dial, except where the rest shape was theirs (a shape applied, a Rigify rig)
    if any(abs(v - p["shape"][cid]) > shapes.TOLERANCE for cid, v in p["yours"].items()) and \
            (control is not None or p["applied"]):
        try:
            out["applied"] = shapes._apply(context, rig, shapes.plan(rig, p["alone"]))["shape"]
        except shapes.ShapeError as e:
            report.warn(f"the shape you set in Blender was not applied to the rest pose again: {e}")
    if rigify is not None:
        out["rigify"] = rigify.make_again(context, old["bones"], sent.scales(rig)["bones"], report)
    return out


# ------------------------------------------------------------------ the Rigify rig

def _value(v):
    return v.to_dict() if hasattr(v, "to_dict") else v.to_list() if hasattr(v, "to_list") else v


def _copy_settings(src, dst, skip=()):
    """Give `dst` the plain settings of `src`, two structs of one RNA type."""
    for prop in src.bl_rna.properties:
        if prop.identifier in skip or prop.is_readonly or prop.type == "COLLECTION":
            continue
        try:
            setattr(dst, prop.identifier, getattr(src, prop.identifier))
        except (AttributeError, TypeError, ValueError, RuntimeError):
            continue


def _actions(id_data):
    ad = id_data.animation_data
    if ad is None:
        return []
    return [a for a in (ad.action, *(s.action for t in ad.nla_tracks for s in t.strips)) if a is not None]


def _give_animation(src, dst):
    """The action, NLA tracks and own drivers of the data-block `src` on `dst`. Returns what could not be given."""
    ad = src.animation_data
    if ad is None:
        return []
    lost = []
    now = dst.animation_data or dst.animation_data_create()
    have = {(fc.data_path, fc.array_index) for fc in now.drivers}
    for fc in ad.drivers:
        if (fc.data_path, fc.array_index) in have:
            continue  # Rigify's
        try:
            dst.path_resolve(fc.data_path)
            now.drivers.from_existing(src_driver=fc)
        except (ValueError, RuntimeError):
            lost.append(f"the driver of {fc.data_path}")
    for t in ad.nla_tracks:
        track = now.nla_tracks.new()
        for s in t.strips:
            if s.type != "CLIP" or s.action is None:
                lost.append(f"the strip {s.name}")
                continue
            strip = track.strips.new(s.name, int(s.frame_start), s.action)
            if s.action_slot is not None:
                strip.action_slot = s.action_slot
            for name in ("action_frame_start", "action_frame_end", "scale", "repeat", "frame_start", "frame_end"):
                setattr(strip, name, getattr(s, name))
            _copy_settings(s, strip, skip=("action", "action_slot", "action_frame_start", "action_frame_end", "scale",
                                           "repeat", "frame_start", "frame_end", "frame_start_raw", "frame_end_raw",
                                           "frame_start_ui", "frame_end_ui", "select"))
        _copy_settings(t, track, skip=("select",))
    if ad.action is not None:
        now.action = ad.action
        if ad.action_slot is not None:
            now.action_slot = ad.action_slot
    _copy_settings(ad, now, skip=("action", "action_slot", "action_tweak_storage", "use_tweak_mode"))
    return lost


class _Rigify:
    """The Rigify rig of a figure as it is before the update, to make it again at the new joints with everything the
    user did on its controls."""

    def __init__(self, rig, control):
        self.rig, self.control = rig, control
        self.held = shapes._bone_children(control)
        self.hidden = control.hide_get(), control.hide_viewport
        self.moved = control.matrix_world @ rig.matrix_world.inverted()  # by the user: it comes in where the figure is
        self.actions = {a: a.use_fake_user for x in (control, control.data) for a in _actions(x)}
        self.was = control.copy()
        self.was.data = control.data.copy()

    def _for_scales(self, context, old, new):
        """Control bone -> (move, factors) of the newly made rig's controls that take the Daz bones, at rest, from the
        scales `old` to `new` (bone name -> x, y, z)."""
        rig, control = self.rig, self.control
        saved = [(pb, pb.matrix_basis.copy()) for pb in rig.pose.bones]
        ad = rig.animation_data
        held = (ad.action, ad.action_slot, ad.use_nla) if ad is not None else None
        control.hide_viewport = False
        control.hide_set(False)
        at = []
        try:
            if held:
                ad.action, ad.use_nla = None, False
            for scales in (old, new):
                for pb, _m in saved:
                    pb.matrix_basis = Matrix.Diagonal((*scales.get(pb.name, (1.0, 1.0, 1.0)), 1.0))
                rigify_rig.match_pose(context, rig)
                at.append({pb.name: (pb.location.copy(), pb.scale.copy()) for pb in control.pose.bones})
        finally:
            if held:
                ad.action, ad.use_nla = held[0], held[2]
                if held[1] is not None:
                    ad.action_slot = held[1]
            for pb, m in saved:
                pb.matrix_basis = m
        by = {}
        for name, (location, scale) in at[1].items():
            move = location - at[0][name][0]
            grow = _factors(at[0][name][1], scale)
            if move.length > SAME or max(abs(v - 1.0) for v in grow) > SAME:
                by[name] = move, grow
        return by

    def make_again(self, context, old, new, report):
        """Generate the rig again and give it back what the user had on it. Where the shape changed the scales of the
        Daz bones (`old`, `new`: sent.scales), the controls move and scale by what that takes at rest: right for a
        limb at FK however it is posed; an IK target moves by as much as it does at rest. Returns a summary."""
        rig, control, was = self.rig, self.control, self.was
        rigify_rig.rebuild(context, rig)
        by = {}
        if any(max(abs(a - b) for a, b in zip(old.get(n, (1.0,) * 3), new.get(n, (1.0,) * 3))) > SAME
               for n in set(old) | set(new)):
            by = self._for_scales(context, old, new)
        for pb in control.pose.bones:
            mine = was.pose.bones.get(pb.name)
            if mine is None:
                continue
            for path in ("rotation_mode", "location", "rotation_quaternion", "rotation_axis_angle", "rotation_euler",
                         "scale", "lock_location", "lock_rotation", "lock_rotation_w", "lock_scale"):
                setattr(pb, path, getattr(mine, path))
            for key in mine.keys():
                own = key not in pb
                pb[key] = _value(mine[key])
                if own:
                    try:
                        pb.id_properties_ui(key).update_from(mine.id_properties_ui(key))
                    except TypeError:  # a kind of value without such settings
                        pass
            have = {c.name for c in pb.constraints}
            for c in mine.constraints:
                if c.name not in have:  # the user's: Blender gave it a name of its own
                    pb.constraints.copy(c)
        shown = {c.name: (c.is_visible, c.is_solo) for c in was.data.collections_all}
        for c in control.data.collections_all:
            if c.name in shown:
                c.is_visible, c.is_solo = shown[c.name]
        lost = sorted(set(was.data.bones.keys()) - set(control.data.bones.keys()))
        lost += _give_animation(was, control) + _give_animation(was.data, control.data)
        for name, (move, grow) in by.items():
            pb = control.pose.bones[name]
            pb.location = pb.location + move
            pb.scale = [a * b for a, b in zip(pb.scale, grow)]
            shapes.scale_curves(control, grow, pb.path_from_id("scale"))
            for fc in rigify_rig.all_curves(control):
                if fc.data_path == pb.path_from_id("location"):
                    for kp in fc.keyframe_points:
                        for co in (kp.co, kp.handle_left, kp.handle_right):
                            co[1] += move[fc.array_index]
                    fc.update()
        if max(abs(a - b) for x, y in zip(self.moved, Matrix.Identity(4)) for a, b in zip(x, y)) > SAME:
            control.matrix_world = self.moved @ control.matrix_world
        # generating it put the objects parented to it back where they were; they go with their bone
        for o, _before, basis, inverse in self.held:
            o.matrix_basis, o.matrix_parent_inverse = basis, inverse
        control.hide_set(self.hidden[0])
        control.hide_viewport = self.hidden[1]
        control.update_tag()
        if lost:
            report.warn(f"{control.name} was made again without {some(lost)}")
        for action, fake in self.actions.items():
            action.use_fake_user = fake
        importer.lock_shapes(rig, control.name)
        data = was.data
        was.user_remap(control)  # a copy's constraints and drivers that point at itself
        data.user_remap(control.data)
        bpy.data.objects.remove(was)
        bpy.data.armatures.remove(data)
        return {"rig": control.name, "moved_controls": len(by), "lost": lost}


# ------------------------------------------------------------------ the materials

def _wearing(rec, objects):
    """The records of the package that belong to the figure `rec`, itself first: what is fitted to it, its shells and
    hair, and the props on it, at any depth."""
    found, more = [rec], True
    while more:
        ids = {r["id"] for r in found}
        new = [r for r in objects.values() if r["id"] not in ids and ids & {
            r.get("conform_target"), r.get("parent"), (r.get("shell") or {}).get("target"),
            (r.get("strands") or {}).get("surface")}]
        found, more = found + new, bool(new)
    return found


def _object_of(rec, rig, mesh_obj, made, pool):
    """The object in the scene that the record `rec` of something on the figure `mesh_obj` (armature `rig`) is of, or
    None. `made`: record id -> object, of what was found already; `pool`: every object that may be on the figure."""
    if rec["type"] == "figure":
        return update._member_mesh(rig, rec)
    if rec.get("strands") is not None:  # hair keeps no name of its own: by its materials
        names = {m["name"] for m in rec["materials"]}
        found = [o for o in pool if o.type == "CURVES" and o.get("dbb_strand_surface") in made.values() and any(
            m is not None and m.get("dbb_owner") == rec["label"] and m.get("dbb_material") in names
            for m in o.data.materials)]
    else:
        found = [o for o in pool if o.type == "MESH" and o.get("dbb_name") == rec["name"]
                 and (o.get("dbb_asset_url") or "") == (rec["source"]["asset_url"] or "")
                 and (o.get("dbb_shell_target") in made.values() if rec.get("shell") else "dbb_shell_target" not in o)]
    return found[0] if len(found) == 1 else None


def _materials(context, rec, objects, report, packages, onto):
    """(looks.Update of the figure of the record `rec` and all that belongs to it, nothing changed yet; labels of what
    is not in this scene; the figure's mesh; its armature)."""
    mesh_obj, rig = _find(context, rec, _refuse(rec), onto)
    changes, missing, made = looks.Update(report.folder, report), [], {}
    pool = [o for o in bpy.data.objects if o == mesh_obj or o.get("dbb_strand_surface") or o.get("dbb_shell_target")
            or rig in _above(o)]
    for r in _wearing(rec, objects):
        obj = mesh_obj if r is rec else _object_of(r, rig, mesh_obj, made, pool)
        if obj is None:
            missing.append(r)
            continue
        made[r["id"]] = obj

        def came_with(r=r, obj=obj):  # what a figure from before looks.py was built from
            folder = obj.get("dbb_package") or mesh_obj.get("dbb_package")
            old = [x for x in packages.objects(folder).values() if x["name"] == r["name"] and x["type"] == r["type"]
                   and (x.get("strands") is None) == (r.get("strands") is None) and x["label"] == r["label"]]
            return (folder, old[0]) if len(old) == 1 else None

        target = made.get((r.get("shell") or {}).get("target"))
        changes.plan(obj, r, came_with, [u.name for u in target.data.uv_layers] if target else None,
                     r.get("strands") is not None)
    return changes, missing, mesh_obj, rig


def _above(obj):
    while obj.parent is not None:
        obj = obj.parent
        yield obj


def _kept(label, changes, report):
    """Warnings for the materials the update `changes` left as they are."""
    kept = changes.kept
    if kept["edited"]:
        report.note(f"{label}: materials you edited in Blender stay as they are, not as in Daz Studio now: "
                    f"{some(kept['edited'])}")
    if kept["unknown"]:
        report.note(f"{label}: materials from an older version of Ropeway stay as they are, as they may be edited in "
                    f"Blender: {some(kept['unknown'])}")
    if kept["other"]:
        report.note(f"{label}: these surfaces have another material in Blender, which stays: {some(kept['other'])}")
    if kept["linked"]:
        report.note(f"{label}: materials linked from another file stay as they are: {some(kept['linked'])}")


# ------------------------------------------------------------------ the update

def _said(p, done, report):
    """Warnings for what the update left as it was."""
    label = p["meshes"][0]["record"]["label"]
    names = {str(s["id"]): s["label"] for s in p["rig"].get("dbb_sliders", [])}
    yours = [names[c] for c, v in p["yours"].items() if abs(v - p["shape"][c]) > shapes.TOLERANCE]
    if yours:
        report.note(f"{label}: the shape sliders you set in Blender keep their values: {some(yours)}")
    for obj, keys in done["keys"].items():
        if keys["kept"]:
            report.note(f"{obj}: shape keys keep their shape, not the one Daz Studio sends now (edited in Blender, or "
                        f"from an older version of Ropeway): {some(keys['kept'])}")
        if keys["yours"]:
            report.note(f"{obj}: shape keys keep the values you gave them: {some(keys['yours'])}")
        if keys["unused"]:
            report.note(f"{obj}: morphs this shape does not use any more are at 0: {some(keys['unused'])}")
    if p["left"]:
        left = some([o.name for o, _k in p["left"]])
        report.warn(f"{label}: not in the package, so not fitted to the new shape: {left}")
    daz = {m["object"] for m in p["meshes"]} | {o for o, _k in p["left"]}
    other = [o.name for o in importer.deformed_meshes(p["rig"]) if o not in daz and o not in p["alone"]]
    if other:
        report.warn(f"{label}: not from Daz Studio, so not fitted to the new shape: {some(other)}")
    bound = [f"{o.name} ({m.name})" for o in daz for m in o.modifiers if getattr(m, BINDS.get(m.type, ""), False)]
    if bound:
        report.warn(f"{label}: bound to the shape before, bind them again: {some(sorted(bound))}")
    importer.warn_drapes(p["rig"], label, report)


def update_figures(context, pkg, report, lose_sculpts=False, shape=True, materials=False, onto=None):
    """Give the figures of the package `pkg` and what they wear the shape and the materials they have there, or one of
    the two (see the module). Raises importer.ImportError_ before changing anything when one cannot be updated. Returns
    the import report's dict, its "update" "shape", "materials" or "shape and materials", each figure's entry with
    "updated". `onto`: importer.import_package's; what else is in the package came in with the figure then."""
    t0 = time.monotonic()
    importer._object_mode(context)  # a mesh in edit mode shows the vertices from before it
    objects = dict(pkg.objects)
    ordered = [r for r in pkg.object_list() if r["type"] == "figure" and r.get("strands") is None]
    roots = [r for r in ordered if r["conform_target"] is None and not r.get("fitted_to")]
    if not roots:
        raise importer.ImportError_("the package has no figure to update: clothing goes with its figure")
    packages = _Packages()
    plans = [_plan(context, r, importer.figure_family(r, ordered, objects), report, packages, lose_sculpts,
                   onto) for r in roots] if shape else []
    dressed = [_materials(context, r, objects, report, packages, onto) for r in roots] if materials else []
    if len({p["rig"] for p in plans} or {rig for *_x, rig in dressed}) != len(roots):
        raise importer.ImportError_(f"the package has {len(roots)} figures {roots[0]['label']} and this scene only one "
                                    "to update: send one at a time")
    report.timings["read"] = round(time.monotonic() - t0, 3)

    t = time.monotonic()
    report.changing = True
    view_layer = context.view_layer
    selected = {o.name for o in view_layer.objects.selected}
    active = view_layer.objects.active.name if view_layer.objects.active else None
    for r, p in zip(roots, plans):
        done = _apply(context, p, report)
        _said(p, done, report)
        report.objects[r["id"]] = {"object": done["figure"], "vertices": r["mesh"]["vertex_count"],
                                   "faces": len(r["mesh"]["faces"]), "morphs": len(r["morphs"]), "updated": done}
    importer._object_mode(context)
    report.timings["shape"] = round(time.monotonic() - t, 3)
    t = time.monotonic()
    looked, missing = set(), []
    for r, (changes, gone, mesh_obj, rig) in zip(roots, dressed):  # after the shape: a bump's depth is the mesh's
        done = report.objects.setdefault(r["id"], {"object": mesh_obj.name, "updated": {
            "figure": mesh_obj.name, "armature": rig.name}})["updated"]
        done["materials"] = changes.apply()
        _kept(r["label"], changes, report)
        looked |= {x["id"] for x in _wearing(r, objects)}
        missing += [x["label"] for x in gone if not shape or x["type"] != "figure"]  # else _plan said so
    if missing:
        report.warn(f"not in this scene, so not updated: {some(missing)}")
    if dressed:
        importer.allow_cutouts(context, report)
        report.timings["materials"] = round(time.monotonic() - t, 3)
    importer.reselect(view_layer, selected, active)
    view_layer.update()
    rest = [r["label"] for r in pkg.object_list() if r not in ordered and r["id"] not in looked]
    rest += [x["label"] for key in ("cameras", "lights", "instances") for x in pkg.manifest.get(key) or []]
    kind = " and ".join(["shape"] * shape + ["materials"] * materials)
    if rest and onto is None:
        if not materials:
            report.note(f"only the shape is updated; left out: {some(rest)}")
        elif not shape:
            report.note(f"only the materials are updated; left out: {some(rest)}")
        else:
            report.note(f"only the shape and the materials are updated; left out: {some(rest)}")
    if pkg.manifest.get("timeline") is not None and any(r.get("animation") for r in ordered):
        report.note("the package's animation is not applied: an update keeps the pose and animation in Blender (Pose and "
                    "animation in Daz Studio's send dialog brings them)")
    report.timings["total"] = round(time.monotonic() - t0, 3)
    result = report.as_dict()
    first = plans[0]["meshes"][0]["object"] if plans else dressed[0][2]
    result["collection"] = next(iter(first.users_collection), context.scene.collection).name
    result["armatures"] = {}
    result["update"] = kind
    return result
