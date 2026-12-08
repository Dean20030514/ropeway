# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""ARKit face-capture names on top of a figure's face sliders (format/SPEC.md "ARKit names", plan item 9.3).

The 52 names are Apple's (ARFaceAnchor.BlendShapeLocation); Left and Right are the face's own sides, as in Genesis 9.
Each name adds `weight * value` to the own value of one Genesis 9 slider, named by its Daz modifier
(`sliders.modifier_name`): a one-sided ARKit shape to the visible one-sided morph, a two-sided one to the control Daz
itself uses to drive both sides, a direction to the signed control (positive = left, forward, up; the left eye's
side-to-side control is positive inwards, the right eye's outwards). The table was made from Apple's names, the
controls of a Genesis 9 exported from Daz Studio 6.26 and the signs in Genesis 9's own formulas, and compared with
Diffeomorphic's `data/facs/genesis9.json` (GPL-2.0-or-later) and daz3d/DazToRoblox (Apache-2.0); see
docs/调研-2026-12.md 9.3.
"""

from . import sliders

NAMES = (
    "eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeSquintLeft",
    "eyeWideLeft", "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight",
    "eyeSquintRight", "eyeWideRight", "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel",
    "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight", "browDownLeft", "browDownRight", "browInnerUp",
    "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "noseSneerLeft",
    "noseSneerRight", "tongueOut",
)

# ARKit name -> (Daz modifier name, weight)
GENESIS9 = {
    "eyeBlinkLeft": ("facs_bs_EyeBlinkLeft", 1.0),
    "eyeLookDownLeft": ("facs_ctrl_EyeLookUp-DownLeft", -1.0),
    "eyeLookInLeft": ("facs_ctrl_EyeLookSide-SideLeft", 1.0),
    "eyeLookOutLeft": ("facs_ctrl_EyeLookSide-SideLeft", -1.0),
    "eyeLookUpLeft": ("facs_ctrl_EyeLookUp-DownLeft", 1.0),
    "eyeSquintLeft": ("facs_bs_EyeSquintLeft", 1.0),
    "eyeWideLeft": ("facs_ctrl_EyeWideLeft", 1.0),
    "eyeBlinkRight": ("facs_bs_EyeBlinkRight", 1.0),
    "eyeLookDownRight": ("facs_ctrl_EyeLookUp-DownRight", -1.0),
    "eyeLookInRight": ("facs_ctrl_EyeLookSide-SideRight", -1.0),
    "eyeLookOutRight": ("facs_ctrl_EyeLookSide-SideRight", 1.0),
    "eyeLookUpRight": ("facs_ctrl_EyeLookUp-DownRight", 1.0),
    "eyeSquintRight": ("facs_bs_EyeSquintRight", 1.0),
    "eyeWideRight": ("facs_ctrl_EyeWideRight", 1.0),
    "jawForward": ("facs_ctrl_JawForward-Recess", 1.0),
    "jawLeft": ("facs_ctrl_JawLeft-Right", 1.0),
    "jawRight": ("facs_ctrl_JawLeft-Right", -1.0),
    "jawOpen": ("facs_bs_JawOpen", 1.0),
    "mouthClose": ("facs_ctrl_MouthClose", 1.0),
    "mouthFunnel": ("facs_ctrl_MouthFunnel", 1.0),
    "mouthPucker": ("facs_ctrl_MouthPucker", 1.0),
    "mouthLeft": ("facs_ctrl_MouthLeft-Right", 1.0),
    "mouthRight": ("facs_ctrl_MouthLeft-Right", -1.0),
    "mouthSmileLeft": ("facs_bs_MouthSmileLeft", 1.0),
    "mouthSmileRight": ("facs_bs_MouthSmileRight", 1.0),
    "mouthFrownLeft": ("facs_bs_MouthFrownLeft", 1.0),
    "mouthFrownRight": ("facs_bs_MouthFrownRight", 1.0),
    "mouthDimpleLeft": ("facs_bs_MouthDimpleLeft", 1.0),
    "mouthDimpleRight": ("facs_bs_MouthDimpleRight", 1.0),
    "mouthStretchLeft": ("facs_bs_MouthStretchLeft", 1.0),
    "mouthStretchRight": ("facs_bs_MouthStretchRight", 1.0),
    "mouthRollLower": ("facs_ctrl_MouthRollLower", 1.0),
    "mouthRollUpper": ("facs_ctrl_MouthRollUpper", 1.0),
    "mouthShrugLower": ("facs_ctrl_MouthShrugLower", 1.0),
    "mouthShrugUpper": ("facs_ctrl_MouthShrugUpper", 1.0),
    "mouthPressLeft": ("facs_ctrl_MouthPressLeft", 1.0),
    "mouthPressRight": ("facs_ctrl_MouthPressRight", 1.0),
    "mouthLowerDownLeft": ("facs_bs_MouthLowerDownLeft", 1.0),
    "mouthLowerDownRight": ("facs_bs_MouthLowerDownRight", 1.0),
    "mouthUpperUpLeft": ("facs_bs_MouthUpperUpLeft", 1.0),
    "mouthUpperUpRight": ("facs_bs_MouthUpperUpRight", 1.0),
    "browDownLeft": ("facs_bs_BrowDownLeft", 1.0),
    "browDownRight": ("facs_bs_BrowDownRight", 1.0),
    "browInnerUp": ("facs_ctrl_BrowInnerUp", 1.0),
    "browOuterUpLeft": ("facs_bs_BrowOuterUpLeft", 1.0),
    "browOuterUpRight": ("facs_bs_BrowOuterUpRight", 1.0),
    "cheekPuff": ("facs_ctrl_CheekPuff", 1.0),
    "cheekSquintLeft": ("facs_bs_CheekSquintLeft", 1.0),
    "cheekSquintRight": ("facs_bs_CheekSquintRight", 1.0),
    "noseSneerLeft": ("facs_bs_NoseSneerLeft", 1.0),
    "noseSneerRight": ("facs_bs_NoseSneerRight", 1.0),
    "tongueOut": ("facs_bs_TongueOut", 1.0),
}


def layer(controls, figure_name, table=None):
    """The ARKit layer of a figure whose slider Control records are `controls`: {"names": ARKit names that reach a
    slider, in NAMES order; "targets": [{"id": slider id, "min", "max", "clamped", "terms": [[ARKit name, weight]]}]
    in the order of `controls`; "missing": ARKit names whose slider is not among `controls`}. `table` defaults to
    GENESIS9. A modifier name that two sliders share goes to the first."""
    table = GENESIS9 if table is None else table
    by_modifier = {}
    for c in controls:
        if c.get("slider"):
            name = sliders.modifier_name(c["id"], figure_name)
            if name is not None and name not in by_modifier:
                by_modifier[name] = c
    terms, names, missing = {}, [], []
    for name in NAMES:
        modifier, weight = table.get(name, (None, 0.0))
        c = by_modifier.get(modifier) if modifier else None
        if c is None:
            missing.append(name)
            continue
        names.append(name)
        terms.setdefault(c["id"], []).append([name, float(weight)])
    targets = [{"id": c["id"], "min": float(c["min"]), "max": float(c["max"]), "clamped": bool(c["clamped"]),
                "terms": terms[c["id"]]} for c in controls if c.get("slider") and c["id"] in terms]
    return {"names": names, "targets": targets, "missing": missing}


def own_value(user, target, values):
    """A target slider's own value with the ARKit names added: user + sum(weight * value), clamped to the slider's
    range when it is clamped, as Daz clamps an own value it is given (`values`: ARKit name -> value, missing = 0)."""
    v = float(user) + sum(w * float(values.get(name, 0.0)) for name, w in target["terms"])
    if target["clamped"]:
        v = min(max(v, target["min"]), target["max"])
    return v


def own_values(user, targets, values):
    """Slider id -> own value for every slider (`user`: slider id -> the user's value); targets get `own_value`."""
    out = dict(user)
    for t in targets:
        out[t["id"]] = own_value(user.get(t["id"], 0.0), t, values)
    return out


def to_properties(lay):
    """`layer`'s names and targets in a form Blender ID properties hold (no lists of strings): names and terms as
    lists of dicts. `from_properties` undoes it."""
    return {"names": [{"name": n} for n in lay["names"]],
            "targets": [dict(t, terms=[{"name": n, "weight": w} for n, w in t["terms"]]) for t in lay["targets"]]}


def from_properties(props):
    """The names and targets of `to_properties`' result (as plain Python: an ID property's `to_dict()`)."""
    if not props:
        return {"names": [], "targets": []}
    return {"names": [str(d["name"]) for d in props.get("names", [])],
            "targets": [dict(t, id=str(t["id"]), min=float(t["min"]), max=float(t["max"]), clamped=bool(t["clamped"]),
                             terms=[[str(d["name"]), float(d["weight"])] for d in t["terms"]])
                        for t in props.get("targets", [])]}


def own_property(slider_id):
    """The hidden property importers give a target slider's own value with the ARKit names added."""
    return sliders.property_name("_dbb_own:" + slider_id)
