# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Sliders (format/SPEC.md "Sliders"): the names importers give their properties, and what they add to bone channels.
"""

import hashlib

NAME_BYTES = 63  # a Blender ID property name holds at most 63 bytes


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
