# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Animation of a daz_to_blender package (format/SPEC.md "Animation", plan item 10.1), one value per frame.

`figure_keys` turns a figure and the figures fitted to it into what an importer keys: the bone channels as the user set
them (Daz's values minus what sliders add), slider own values and shape morph values. `world_series` gives an object's
world matrix per frame. `to_channels` goes the other way: AnimatedChannel records from per-frame values (writers and
tests).
"""

from . import formula, pose, sliders

KINDS = ("rotation", "translation", "scale")  # what importers key per bone; "scale" holds scale * general_scale
SAME = 1e-9  # values closer than this are the same
UNIFORM = 1e-6  # a parent scale whose axes differ by more than this (relative) is not uniform


def frames(timeline):
    """The timeline's frame numbers."""
    return list(range(timeline["start_frame"], timeline["start_frame"] + timeline["frame_count"]))


def series(values, count):
    """`count` entries from AnimatedChannel.values or Animation.world_matrices (one entry: the same at every frame)."""
    return [values[0]] * count if len(values) == 1 else list(values)


def world_series(obj, count):
    """Object.world_matrix at each of `count` frames."""
    anim = obj.get("animation")
    return series(anim["world_matrices"], count) if anim else [obj["world_matrix"]] * count


def _flat(v):
    if isinstance(v, (int, float)):
        return [float(v)]
    return [x for item in v for x in _flat(item)]


def same(a, b, eps=SAME):
    """True when two numbers, vectors or matrices differ by at most `eps` everywhere."""
    fa, fb = _flat(a), _flat(b)
    return len(fa) == len(fb) and all(abs(x - y) <= eps for x, y in zip(fa, fb))


def varies(values, eps=SAME):
    """True when the entries of `values` are not all the same."""
    return any(not same(values[0], v, eps) for v in values[1:])


# ------------------------------------------------------------------ writing


def property_key(ch):
    """A hashable key for an AnimatedChannel: ("bone", bone, channel, axis or None), ("control", id), ("morph", name)."""
    if "bone" in ch:
        return ("bone", ch["bone"], ch["channel"], ch.get("axis"))
    if "control" in ch:
        return ("control", ch["control"])
    return ("morph", ch["morph"])


def channel_record(key, values):
    """The AnimatedChannel of `property_key` `key` with `values`."""
    if key[0] == "bone":
        out = {"bone": key[1], "channel": key[2]}
        if key[3] is not None:
            out["axis"] = key[3]
        return dict(out, values=list(values))
    return {key[0]: key[1], "values": list(values)}


def pose_properties(bone_poses):
    """property_key -> value for BonePose records (every channel of every bone)."""
    out = {}
    for p in bone_poses:
        for channel in ("rotation", "translation", "scale"):
            for k, axis in enumerate("xyz"):
                out[("bone", p["bone"], channel, axis)] = float(p[channel][k])
        out[("bone", p["bone"], "general_scale", None)] = float(p["general_scale"])
    return out


def to_channels(static, per_frame):
    """AnimatedChannel records for the properties (property_key -> value) whose value at some frame differs from
    `static` (the value the rest of the package has); `per_frame`: one such dict per frame. A property the same at every
    frame gets one value."""
    out = []
    for key, value in static.items():
        values = [f.get(key, value) for f in per_frame]
        if all(same(v, value) for v in values):
            continue
        out.append(channel_record(key, values if varies(values) else values[:1]))
    return out


# ------------------------------------------------------------------ reading


def animated(rec, count):
    """property_key -> values per frame of the record's AnimatedChannels."""
    anim = rec.get("animation") or {}
    return {property_key(ch): series(ch["values"], count) for ch in anim.get("channels", [])}


def _closure(controls, ids):
    """The controls `ids` read, directly or not, themselves included (formula.evaluate on fewer controls)."""
    out, stack = {}, [i for i in ids if i in controls]
    while stack:
        cid = stack.pop()
        if cid in out:
            continue
        out[cid] = controls[cid]
        stack += [i["source"]["control"] for i in controls[cid]["inputs"]
                  if "control" in i["source"] and i["source"]["control"] in controls]
    return out


def _uniform_scale(m):
    """(s, uniform) for the linear part of a 4x4 matrix: R * P with P near s * I."""
    rot = pose._scale_free(m)
    if rot is None:
        return 1.0, True
    a = [[float(m[i][j]) for j in range(3)] for i in range(3)]
    p = [[sum(rot[k][i] * a[k][j] for k in range(3)) for j in range(3)] for i in range(3)]  # rot^T * a
    s = (p[0][0] + p[1][1] + p[2][2]) / 3.0
    off = max(abs(p[i][j] - (s if i == j else 0.0)) for i in range(3) for j in range(3))
    return s, off <= UNIFORM * max(abs(s), 1e-12)


def family_skeleton(family):
    """The bones of a figure and the figures fitted to it (their own bones the figure lacks), parents first."""
    out, seen = [], set()
    for rec in family:
        for b in rec["skeleton"]:
            if b["name"] not in seen:
                seen.add(b["name"])
                out.append(b)
    return out


def figure_keys(family, chains, count, label=None):
    """What an importer keys for a figure family: `family` the root figure and the figures fitted to it (root first),
    `chains` record id -> the record and the figures it is fitted to, nearest first; `count` frames. Returns a dict:

    - "bones": (bone, kind) -> [x, y, z] per frame, Daz axes: the user's channel values (sliders' parts taken out);
      "scale" is scale * general_scale, over the parent's scale for a bone that does not inherit it (Blender's bones
      inherit it). Kinds with no animated channel, no changing slider part and no changing parent scale are left out.
    - "driven": {(bone, kind, axis)} channels Daz drives (format/SPEC.md "Controls"): importers drive them, not key them.
    - "sliders": control id -> own values; "morphs": (record id, morph name) -> values.
    - "poses": per frame, bone name -> BonePose-like dict as Daz shows it; "centers": per frame, moved joint centres.
    - "warnings": what is approximated.
    """
    root = family[0]
    label = label or root["label"]
    skeleton = family_skeleton(family)
    own_bones = {}  # bone name -> the record whose animation holds its channels
    for rec in family:
        for b in rec["skeleton"]:
            own_bones.setdefault(b["name"], rec["id"])
    base = {}
    for rec in family:
        for p in rec["pose"]:
            base.setdefault(p["bone"], p)
    poses = [{name: {"bone": name, "rotation": list(p["rotation"]), "translation": list(p["translation"]),
                     "scale": list(p["scale"]), "general_scale": float(p["general_scale"])}
              for name, p in base.items()} for _ in range(count)]
    listed, own, morphs = set(), {}, {}
    for rec in family:
        for key, values in animated(rec, count).items():
            if key[0] == "bone":
                _, bone, channel, axis = key
                if own_bones.get(bone) != rec["id"] or bone not in base:
                    continue  # a fitted figure lists only the bones its figure lacks
                for f, v in enumerate(values):
                    if channel == "general_scale":
                        poses[f][bone]["general_scale"] = float(v)
                    else:
                        poses[f][bone][channel]["xyz".index(axis)] = float(v)
                listed.add((bone, channel if channel in ("rotation", "translation") else "scale"))
            elif key[0] == "control":
                own[key[1]] = [float(v) for v in values]
            else:
                morphs[(rec["id"], key[1])] = [float(v) for v in values]
    warnings = []

    # control values per frame: the ones offsets and moved centres read
    offsets = {}  # (bone, channel) -> [x, y, z] per frame
    centers = [{} for _ in range(count)]
    static_centers = {}
    for rec in family:
        need = [d["control"] for d in rec.get("offset_channels", [])] + \
               [p["control"] for p in rec.get("driven_pivots", [])]
        if not need:
            continue
        controls = _closure({c["id"]: c for c in rec.get("controls", [])}, need)
        chain_bones = {b["name"] for r in chains[rec["id"]] for b in r["skeleton"]}
        try:
            per_frame = []
            for f in range(count):
                rot = poses[f]
                per_frame.append(formula.evaluate(
                    controls,
                    lambda s, rot=rot: rot[s["bone"]]["rotation"]["xyz".index(s["axis"])]
                    if s["channel"] == "rotation" and s["bone"] in chain_bones and s["bone"] in rot else 0.0,
                    {cid: vals[f] for cid, vals in own.items() if cid in controls}))
            static_rot = {p["bone"]: p for r in reversed(chains[rec["id"]]) for p in r["pose"]}
            static_values = formula.evaluate(
                controls, lambda s: static_rot[s["bone"]]["rotation"]["xyz".index(s["axis"])]
                if s["channel"] == "rotation" and s["bone"] in static_rot else 0.0)
        except formula.FormulaError as e:
            warnings.append(f"{rec['label']}: animated slider parts not worked out: {e}")
            continue
        for f, values in enumerate(per_frame):
            for key, v in sliders.channel_offsets(rec.get("offset_channels", []), values).items():
                offsets.setdefault(key, [[0.0, 0.0, 0.0] for _ in range(count)])[f] = v
            centers[f].update(pose.current_centers(rec["skeleton"], rec.get("driven_pivots", []), values))
        static_centers.update(pose.current_centers(rec["skeleton"], rec.get("driven_pivots", []), static_values))

    keys = set(listed) | {k for k, v in offsets.items() if varies(v)}
    bones = {}
    zero = [[0.0, 0.0, 0.0]] * count
    for bone, kind in keys:
        if bone not in base:
            continue
        if kind == "scale":
            bones[(bone, kind)] = [[s * poses[f][bone]["general_scale"] for s in poses[f][bone]["scale"]]
                                   for f in range(count)]
        else:
            off = offsets.get((bone, kind), zero)
            bones[(bone, kind)] = [[a - b for a, b in zip(poses[f][bone][kind], off[f])] for f in range(count)]

    # bones that do not inherit their parent's scale: Blender's do, so their own scale is divided by it
    if any(not same(p["scale"], [1.0, 1.0, 1.0]) or not same(p["general_scale"], 1.0)
           for frame in poses for p in frame.values()) or \
            any(not same(p["scale"], [1.0, 1.0, 1.0]) or not same(p["general_scale"], 1.0) for p in base.values()):
        static_world = pose.world_matrices(skeleton, list(base.values()), centers=static_centers)
        worlds = [pose.world_matrices(skeleton, list(poses[f].values()), centers=centers[f]) for f in range(count)]
        for b in skeleton:
            if b.get("inherits_scale", True) or b["parent"] is None:
                continue
            s_static, _ = _uniform_scale(static_world[b["parent"]])
            scales = [_uniform_scale(w[b["parent"]]) for w in worlds]
            if (b["name"], "scale") not in bones and all(abs(s - s_static) <= SAME for s, _ in scales):
                continue
            if not all(u for _, u in scales):
                warnings.append(f"{label}: {b['name']} does not inherit its parent's scale, which is not the same on "
                                f"every axis: approximated")
            p = base[b["name"]]
            own_scale = bones.get((b["name"], "scale")) or [[s * p["general_scale"] for s in p["scale"]]] * count
            bones[(b["name"], "scale")] = [[v / scales[f][0] for v in own_scale[f]] for f in range(count)]

    driven = set()
    for rec in family:
        for d in rec.get("driven_channels", []):
            driven.add((d["bone"], d["channel"], d["axis"]))
    return {"bones": bones, "driven": driven, "sliders": own, "morphs": morphs, "poses": poses, "centers": centers,
            "warnings": warnings}
