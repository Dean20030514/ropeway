# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Sliders (format/SPEC.md "Sliders"): the names importers give their properties, and what they add to bone channels.
"""

import hashlib

from . import formula

NAME_BYTES = 63  # a Blender ID property name holds at most 63 bytes
SAME = 1e-4  # degrees or cm: a channel value this close to another is the same (Blender's float32 matrices: ~1e-5)


def property_name(name):
    """`name` (a control id) as a Blender property name: unchanged when it fits, else cut and made unique with a
    hash of the whole name."""
    raw = name.encode("utf-8")
    if len(raw) <= NAME_BYTES:
        return name
    head = raw[:NAME_BYTES - 9].decode("utf-8", "ignore")
    return f"{head}~{hashlib.sha1(raw).hexdigest()[:8]}"


def hidden_name(cid):
    """The property that holds an intermediate control's value (one too long to inline into the expressions that read
    it); Blender's Custom Properties panel does not list names that start with "_"."""
    return property_name("_dbb:" + cid)


def helper_name(bone, role):
    """The hidden helper bone importers give `bone` for its slider parts: role "offset" (added to its channels),
    "pivot+" and "pivot-" (its centre moved by the sliders, and back)."""
    return property_name(f"{bone}.dbb_{role}")


def modifier_name(control_id, figure_name):
    """The Daz modifier a pose preset sets a slider's own value through (`name://@selection#<modifier>:?value/value`,
    as Daz's own expression presets do): `<figure>:<property>` (a property of the figure node) -> the property,
    `<modifier>:Value` (a morph's value) -> the modifier; None for other owners (a bone's property) and for names a
    preset URL cannot hold."""
    owner, sep, prop = control_id.rpartition(":")
    if not sep or not owner or not prop:
        return None
    name = prop if owner == figure_name else owner if prop == "Value" else None
    return name if name and not any(c in name for c in ":/?#") else None


def group_key(path):
    """The group a slider is listed under (its Daz property path, `Control.group`): /Pose Controls/Head/<group> for the
    face, /Pose Controls/<group> for the body, the whole path elsewhere. "Send to Blender" offers the same groups."""
    parts = path.split("/")
    if len(parts) < 3 or parts[1] != "Pose Controls":
        return path
    return "/".join(parts[:4] if parts[2] == "Head" and len(parts) > 3 else parts[:3])


def slider_ids(controls):
    """Ids of the slider controls among Control records."""
    return [c["id"] for c in controls if c["slider"]]


def channel_offsets(offset_channels, values):
    """(bone, channel) -> [x, y, z]: what the controls add to the user's own channel values (`values`: control id ->
    value, from `formula.evaluate`)."""
    out = {}
    for d in offset_channels:
        v = out.setdefault((d["bone"], d["channel"]), [0.0, 0.0, 0.0])
        v["xyz".index(d["axis"])] += float(values[d["control"]])
    return out


def own_pose(pose, formulas, own=None):
    """The own values of a pose, as a pose preset holds them (format/SPEC.md "DSON assets written by Blender to Daz"):
    Daz takes a preset's channel values as the channels' own values and adds what their formulas give. `pose`:
    BonePose-like dicts (`bone`, `rotation`, `translation`, ...) with what Daz shows; `formulas`: `controls`,
    `driven_channels` and `offset_channels` of the figure (format/SPEC.md "Controls", "Sliders"); `own`: slider id ->
    own value. A channel a formula drives gets the own value at which Daz shows the pose's value, clamp((own + sum of
    the other inputs) * product of the multiply inputs), the inputs read from `pose` (bone rotations as Daz shows
    them) and the sliders at `own` (an offset channel's control `value` counts as an input: a constant's); a driven
    channel whose control shows the value with its own `value` (the user's part as exported) keeps that. Returns (new BonePose dicts, number of channel values changed); raises FormulaError
    on a cycle, an unknown control or a bone source `pose` lacks."""
    controls = {c["id"]: c for c in formulas.get("controls", [])}
    by_bone = {p["bone"]: p for p in pose}

    def read(src):
        p = by_bone.get(src["bone"])
        if p is None:
            raise formula.FormulaError(f"a control reads bone {src['bone']!r}, which the pose does not have")
        return float(p["rotation"]["xyz".index(src["axis"])]) if src["channel"] == "rotation" else 0.0

    channels = [(d, True) for d in formulas.get("driven_channels", [])] + \
        [(d, False) for d in formulas.get("offset_channels", [])]
    channels = [(d, driven) for d, driven in channels if d["bone"] in by_bone]
    values = formula.evaluate(controls, read, own, roots=[d["control"] for d, _ in channels])
    out = {p["bone"]: dict(p, **{k: list(p[k]) for k in ("rotation", "translation") if k in p}) for p in pose}
    changed = 0
    for d, driven in channels:
        c = controls[d["control"]]
        # an offset channel's control is what Daz adds, its `value` included (0, or a constant's value); a driven
        # channel's `value` is the user's part
        add, factor = (0.0 if driven else float(c["value"])), 1.0
        for inp in c["inputs"]:
            src = inp["source"]
            v = formula.input_value(inp, values[src["control"]] if "control" in src else read(src))
            if inp["op"] == "multiply":
                factor *= v
            else:
                add += v
        k = "xyz".index(d["axis"])
        shown = float(by_bone[d["bone"]][d["channel"]][k])
        if driven and abs(values[c["id"]] - shown) <= SAME:
            raw = float(c["value"])  # the formula shows the value with the user's part as exported
        elif abs(factor) > 1e-12:
            raw = shown / factor - add
        else:
            raw = shown - add  # Daz shows 0 whatever the own value; keep the user's part apart from the formula's
        if abs(raw - shown) > SAME:
            changed += 1
        out[d["bone"]][d["channel"]][k] = raw
    return [out[p["bone"]] for p in pose], changed
