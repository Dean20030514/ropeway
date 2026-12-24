# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 10.1 acceptance, Blender side: import the animated Genesis 9 package of a tests/daz/anim_g9.dsa run and
compare with what Daz showed (truth/frame-<f>.json).

Run: cargo xtask blender-run tests/blender/check_anim_g9.py -- --run work/daz-runs/<time>-Anim
Checks (tolerance 0.01 mm = 0.001 cm; morph values 0.001):
  1. at 18 frames of the play range (keys lie between most of them) every vertex of every figure of the family (the
     shirt included) and every Daz bone's rest centre and end, carried by its posed transform, within 0.001 cm of Daz;
     the root's corrective and expression morph values within 0.001;
  2. the scene takes Daz's timing (30 fps, frames 0-89, current frame 44); every F-curve has one key or one per
     frame, on whole frames of the play range;
  3. no channel Daz drives is keyed; Daz named the keyed slider, expression control and shape morph that pkg-partial
     leaves out, and nothing for pkg-anim; the exports kept every key, the current time and the play range;
  4. negative controls, each off by more than 10 times the tolerance: one frame off, the slider's keys muted, the
     figure node's keys muted, the shape morph's keys muted, no animation imported (at other frames than 44);
  5. without animation: pkg-static's records, their arrays read from objects/<id>.bin (format 0.11), are those of the
     exporter from before plan item 10 (pkg-old, format 0.9) but for the fields added since (the figure node, the
     bones' rotation limits of plan item 17.3; negative control: the limits not allowed) and the 8-bit colours plan
     item 18.2 converts with gamma 2.2 instead of the sRGB curve (each from the same 8-bit value both ways; negative
     control: a colour moved 0.002), and the import without
     animation shows Daz's frame 44; Send to Blender.dsa (no dialog) wrote pkg-anim's object files byte for byte.
     Export and import times, package sizes and playback speed are recorded.
Writes anim-check-<version>.json into the run folder.
"""

import copy
import os
import sys
import time

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402
from _checks import chunk, curves_of, evaluated_vertices, folder_size, max_error, posed_bone_points  # noqa: E402
from _support import carried, load_json  # noqa: E402
from dbb_format import package  # noqa: E402

TOL_CM = 1e-3
TOL_VALUE = 1e-3
NEGATIVE = 10 * TOL_CM
SLIDER = "Genesis9:body_ctrl_WaistBend"
SHAPE = "head_bs_AsymmetryNoseWingSizeRight"


def same_objects(a, b):
    """The object files of two packages are byte for byte the same."""
    oa, ob = os.path.join(a, "objects"), os.path.join(b, "objects")
    if not (os.path.isdir(oa) and os.path.isdir(ob)) or sorted(os.listdir(oa)) != sorted(os.listdir(ob)):
        return False
    for name in sorted(os.listdir(oa)):
        with open(os.path.join(oa, name), "rb") as fa, open(os.path.join(ob, name), "rb") as fb:
            if fa.read() != fb.read():
                return False
    return True


def records(folder):
    """A package's object records, their arrays in place (spec/FORMAT.md "Array files", 0.11; an older package keeps
    them in the record); None without an objects folder."""
    objects = os.path.join(folder, "objects")
    if not os.path.isdir(objects):
        return None
    names = sorted(n[:-len(".json")] for n in os.listdir(objects) if n.endswith(".json"))
    return {n: (package.read_object(folder, n) if os.path.isfile(os.path.join(objects, n + ".bin"))
                else package.load_json(os.path.join(objects, n + ".json"))) for n in names}


def srgb_byte(b):
    """An 8-bit colour channel as the exporter before plan item 18.2 wrote it: the sRGB curve (pkg-old)."""
    c = b / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def gamma_byte(b):
    """An 8-bit colour channel as the exporter writes it since plan item 18.2: gamma 2.2 (dbb_export.js byteToLinear)."""
    return (b / 255.0) ** 2.2


def regammaed(old, new):
    """Colour `new` is the 8-bit colour that `old` was written from with the sRGB curve, written with gamma 2.2."""
    if not (isinstance(old, list) and isinstance(new, list) and len(old) == len(new) == 3):
        return False
    for o, n in zip(old, new):
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (o, n)):
            return False
        b = min(range(256), key=lambda k: abs(srgb_byte(k) - o))
        if abs(srgb_byte(b) - o) > 1e-9 or abs(gamma_byte(b) - n) > 1e-9:
            return False
    return True


def as_before(rec, old, added, added_bone, seen):
    """`rec` without the Object fields `added` and Bone fields `added_bone` a later exporter writes (the figure node of
    format 0.10, `rotation_limits` of 0.12), its material colours that differ from `old`'s only by plan item 18.2's
    conversion (`regammaed`; each listed in `seen`) given `old`'s values."""
    rec = {k: v for k, v in rec.items() if k not in added}
    if rec.get("skeleton") and added_bone:
        rec["skeleton"] = [{k: v for k, v in bone.items() if k not in added_bone} for bone in rec["skeleton"]]
    mats, old_mats = rec.get("materials"), old.get("materials")
    if mats and old_mats and len(mats) == len(old_mats):
        out = []
        for m, om in zip(mats, old_mats):
            props, old_props = dict(m.get("properties") or {}), om.get("properties") or {}
            for name, p in props.items():
                op = old_props.get(name)
                if isinstance(p, dict) and isinstance(op, dict) and p != op and \
                        dict(p, value=None) == dict(op, value=None) and regammaed(op.get("value"), p.get("value")):
                    props[name] = op
                    seen.append(f"{m.get('name')}/{name}")
            out.append(dict(m, properties=props))
        rec["materials"] = out
    return rec


def same_records(ra, rb, added=(), added_bone=(), seen=None):
    """Each record of `ra` (an exporter's package, `records`) equals `rb`'s (an older exporter's) but for the fields
    `added` and `added_bone` and the colours of plan item 18.2 (`as_before`)."""
    if ra is None or rb is None or sorted(ra) != sorted(rb):
        return False
    seen = [] if seen is None else seen
    return all(as_before(rec, rb[name], added, added_bone, seen) == rb[name] for name, rec in ra.items())


def nudged(ra):
    """A copy of records `ra` with the first three-channel material value moved by 0.002 (about what plan item 18.2's
    conversion changes the G9 SSS Colors by); None when no material has one."""
    out = copy.deepcopy(ra)
    for rec in out.values():
        for m in rec.get("materials") or []:
            for p in (m.get("properties") or {}).values():
                v = p.get("value") if isinstance(p, dict) else None
                if isinstance(v, list) and len(v) == 3 and all(isinstance(x, float) for x in v):
                    p["value"] = [v[0] + 0.002] + v[1:]
                    return out
    return None


class Scene:
    """An imported package: its figures' Blender objects and the Daz bones to measure."""

    def __init__(self, folder, **options):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        self.importer = _ext.install()
        t = time.monotonic()
        self.report = self.importer.import_package(folder, bpy.context, **options)
        self.seconds = time.monotonic() - t
        pkg = package.read_package(folder)
        recs = [r for r in pkg.object_list() if r["type"] == "figure"]
        self.root = next(r for r in recs if not r["conform_target"])
        self.recs = [self.root] + sorted((r for r in recs if r is not self.root), key=lambda r: r["id"])
        self.arm = bpy.data.objects[self.report["armatures"][self.root["id"]]]
        self.objects = [(r["id"], bpy.data.objects[self.report["objects"][r["id"]]["object"]])
                        for r in self.recs if r["id"] in self.report["objects"]]
        for _, o in self.objects:  # base resolution, as Daz's cached geometry is read
            for m in o.modifiers:
                if m.type == "SUBSURF":
                    m.show_viewport = False
        self.bones = {}  # Blender bone name -> ("figure/bone", Daz bone record)
        for r in self.recs:
            for b in r["skeleton"]:
                if b["name"] not in self.bones and b["name"] in self.arm.data.bones:
                    self.bones[b["name"]] = (f"{r['id']}/{b['name']}", b)
        self.mesh = self.objects[0][1]
        self.morphs = {m["name"]: m["control"] for m in self.root["morphs"]
                       if m["kind"] in ("corrective", "expression") and m["control"]}

    def errors(self, frame, truth):
        """{vertex_cm, vertex_where, bone_cm, bone_where, value, value_where} at a whole frame."""
        bpy.context.scene.frame_set(frame)
        out = {"vertex_cm": 0.0, "vertex_where": None, "bone_cm": 0.0, "bone_where": None, "value": 0.0,
               "value_where": None}
        for oid, o in self.objects:
            flat = truth["vertices"].get(oid)
            if flat is None or len(flat) != 3 * len(o.data.vertices):
                out["vertex_cm"], out["vertex_where"] = float("inf"), f"vertices of {oid}"
                return out
            e = max_error(evaluated_vertices(o), chunk(flat))
            if e > out["vertex_cm"]:
                out["vertex_cm"], out["vertex_where"] = e, oid
        for name, (key, b) in self.bones.items():
            rec = truth["bones"].get(key)
            if rec is None:
                out["bone_cm"], out["bone_where"] = float("inf"), f"bone {key}"
                return out
            head, _, end = posed_bone_points(self.arm, name, b["end"])
            e = max_error([head, end], [carried(rec, b["center"]), carried(rec, b["end"])])
            if e > out["bone_cm"]:
                out["bone_cm"], out["bone_where"] = e, key
        keys = self.mesh.data.shape_keys.evaluated_get(bpy.context.evaluated_depsgraph_get())
        for name, cid in self.morphs.items():
            dv = truth["values"].get(cid)
            kb = keys.key_blocks.get(name)
            if dv is None or kb is None:
                out["value"], out["value_where"] = float("inf"), cid
                return out
            if abs(kb.value - dv) > out["value"]:
                out["value"], out["value_where"] = abs(kb.value - dv), [cid, kb.value, dv]
        return out

    def geometry(self, frame, truth):
        """The larger of the vertex and bone errors at a frame, cm."""
        e = self.errors(frame, truth)
        return max(e["vertex_cm"], e["bone_cm"])


def main():
    args = _ext.script_args()
    run = os.path.abspath(args["run"])
    daz = load_json(os.path.join(run, "result.json"))
    tl = daz["info"]["timeline"]
    truth = {f: load_json(os.path.join(run, "truth", f"frame-{f}.json")) for f in daz["info"]["truthFrames"]}
    version = bpy.app.version_string
    checks, info = {}, {"blender": version}

    # --- the Daz run
    exports = daz["exports"]
    unchanged = daz["info"].get("unchanged", {})
    info["daz"] = {"unchanged": unchanged, "interpolation": daz["info"].get("interpolation"),
                   "interpolation_types": daz["info"].get("interpolationTypes"),
                   "keyed_properties": daz["info"].get("keyedProperties"), "labels": daz["info"].get("labels"),
                   "missing_bones": daz["info"].get("missingBones"), "value_ids": daz["info"].get("valueIds"),
                   "value_ids_missing": daz["info"].get("valueIdsMissing"),
                   "exports": {k: {"timings": v["timings"], "warnings": v["warnings"], "animation": v.get("animation")}
                               for k, v in exports.items() if v}}
    checks["daz_run"] = bool(daz["ok"]) and not daz["errors"] and not daz["info"].get("missingBones") \
        and not daz["info"].get("valueIdsMissing")
    interp = daz["info"].get("interpolation") or {}
    types = daz["info"].get("interpolationTypes") or {}
    checks["daz_three_interpolations"] = all(interp.get(str(types.get(k)), 0) > 0 for k in ("tcb", "linear", "constant"))
    checks["daz_keys_time_kept"] = bool(unchanged.get("keys") and unchanged.get("time") and unchanged.get("playRange"))

    def lost(name):
        return [w for w in (exports.get(name) or {}).get("warnings", []) if "animated properties are not exported" in w]
    checks["daz_nothing_left_out"] = not lost("anim")
    partial = " ".join(lost("partial"))
    checks["daz_names_left_out"] = len(lost("partial")) == 1 and partial.startswith("Genesis 9: 3 ") and all(
        label in partial for label in daz["info"].get("labels", ["?"]))
    checks["menu_script_package"] = same_objects(os.path.join(run, "pkg-anim"), os.path.join(run, "pkg-action"))
    # the fields the old exporter did not write: the figure node (format 0.10, plan item 10.2) and the bones' rotation
    # limits (0.12, plan item 17.3); since 0.11 the arrays are in objects/<id>.bin
    # and the 8-bit colours plan item 18.2 converts with gamma 2.2 (pkg-old: the sRGB curve)
    static, old = records(os.path.join(run, "pkg-static")), records(os.path.join(run, "pkg-old"))
    info["static_colours_regammaed"] = seen = []
    checks["static_as_before"] = same_records(static, old, ("node",), ("rotation_limits",), seen)
    # negative controls: with only the node allowed to differ the rotation limits show; a colour moved 0.002 shows
    checks["negative_static_limits"] = not same_records(static, old, ("node",))
    moved = nudged(static) if static else None
    checks["negative_static_colour"] = moved is not None and not same_records(moved, old, ("node",),
                                                                               ("rotation_limits",))
    info["package_bytes"] = {k: folder_size(os.path.join(run, "pkg-" + k)) for k in ("anim", "static")}

    # --- the import
    s = Scene(os.path.join(run, "pkg-anim"))
    scene = bpy.context.scene
    info["import"] = {"seconds": s.seconds, "animation": s.report["animation"], "warnings": s.report["warnings"],
                      "timings": s.report["timings"], "scene": s.report["scene"]}
    count = tl["last"] - tl["first"] + 1
    checks["timeline"] = (scene.render.fps, scene.render.fps_base, scene.frame_start, scene.frame_end,
                          scene.frame_current) == (30, 1.0, tl["first"], tl["last"], tl["current"])
    curves = [("rig", fc) for fc in curves_of(s.arm)] + [
        (oid, fc) for oid, o in s.objects for fc in curves_of(o.data.shape_keys)]
    bad = [f"{who}:{fc.data_path}[{fc.array_index}]" for who, fc in curves
           if len(fc.keyframe_points) not in (1, count) or any(
               kp.co[0] != round(kp.co[0]) or not tl["first"] <= kp.co[0] <= tl["last"] for kp in fc.keyframe_points)]
    info["curves"] = {"count": len(curves), "keys": sum(len(fc.keyframe_points) for _, fc in curves), "bad": bad[:10]}
    checks["keys_per_frame"] = bool(curves) and not bad and s.report["animation"]["frames"] == count
    keyed = {(fc.data_path, fc.array_index) for _, fc in curves}
    bones = {b["name"]: b for b in s.root["skeleton"]}
    driven = [(d["bone"], d["axis"]) for d in s.root.get("driven_channels", [])
              if d["channel"] == "rotation" and d["bone"] in bones]
    overwritten = [f"{b}/{a}" for b, a in driven
                   if (f'pose.bones["{b}"].rotation_euler', s.importer.channel_map(bones[b])[a][0]) in keyed]
    info["driven_rotations"] = {"count": len(driven), "keyed": overwritten[:10]}
    checks["driven_not_keyed"] = bool(driven) and not overwritten

    rows, worst = {}, {"vertex_cm": [0.0, None], "bone_cm": [0.0, None], "value": [0.0, None]}
    for f in sorted(truth):
        e = s.errors(f, truth[f])
        rows[f] = e
        for k in worst:
            if e[k] > worst[k][0]:
                worst[k] = [e[k], f"{e[k.replace('_cm', '') + '_where']}@{f}"]
        print(f"frame {f:2d} vertex={e['vertex_cm']:.6f} ({e['vertex_where']}) bone={e['bone_cm']:.6f} "
              f"({e['bone_where']}) value={e['value']:.6f}")
    info["frames"] = rows
    info["worst"] = worst
    checks["frames_at_least_12"] = len(truth) >= 12
    checks["every_frame"] = worst["vertex_cm"][0] <= TOL_CM and worst["bone_cm"][0] <= TOL_CM \
        and worst["value"][0] <= TOL_VALUE

    t = time.monotonic()
    for f in range(tl["first"], tl["last"] + 1):
        scene.frame_set(f)
    info["playback_fps"] = count / (time.monotonic() - t)

    # --- negative controls
    def negative(label, muted, ref, at=None):
        # a muted curve holds the value of the last frame evaluated (ref); measured by default at the compared frame
        # where the curve is farthest from it (a constant key can hold the slider at its first value for a while)
        if not muted:
            info[label], checks[label] = {"curves": 0}, False
            return
        if at is None:
            at = (max(truth, key=lambda f: max(abs(fc.evaluate(f) - fc.evaluate(ref)) for fc in muted)),)
        scene.frame_set(ref)
        for fc in muted:
            fc.mute = True
        errs = [s.geometry(f, truth[f]) for f in at]
        for fc in muted:
            fc.mute = False
        info[label] = {"curves": len(muted), "frames": list(at), "error_cm": errs}
        checks[label] = bool(muted) and min(errs) > NEGATIVE

    rig = curves_of(s.arm)
    slider_path = s.importer.prop_path(next(x["prop"] for x in s.arm.get("dbb_sliders", []) if x["id"] == SLIDER))
    errs = [s.geometry(44, truth[43]), s.geometry(43, truth[44])]
    info["negative_one_frame_off"] = errs
    checks["negative_one_frame_off"] = min(errs) > NEGATIVE
    negative("negative_slider_keys_muted", [fc for fc in rig if fc.data_path == slider_path], 0)
    negative("negative_figure_node_keys_muted", [fc for fc in rig if not fc.data_path.startswith(("pose.", "["))], 0)
    negative("negative_shape_keys_muted", [fc for fc in curves_of(s.mesh.data.shape_keys)
                                           if fc.data_path == f'key_blocks["{SHAPE}"].value'], 0)
    checks["after_negatives"] = s.geometry(tl["last"], truth[tl["last"]]) <= TOL_CM

    s = Scene(os.path.join(run, "pkg-anim"), animation=False)
    current = s.errors(tl["current"], truth[tl["current"]])
    errs = [s.geometry(f, truth[f]) for f in (tl["first"], tl["last"])]
    info["animation_off"] = {"current": current, "other_frames_error_cm": errs, "seconds": s.seconds}
    checks["animation_off_shows_current"] = s.report["animation"] is None and not curves_of(s.arm) and max(
        current["vertex_cm"], current["bone_cm"]) <= TOL_CM and current["value"] <= TOL_VALUE
    checks["negative_animation_off"] = min(errs) > NEGATIVE

    _ext.finish(args, checks, info, os.path.join(run, f"anim-check-{version}.json"))


main()
