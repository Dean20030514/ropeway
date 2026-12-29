# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The sliders and ARKit names of a figure from Daz Studio for the tools (spec/SERVER.md rule B23, root plan item 102).

They are custom properties of the Daz armature (importer.add_sliders, add_arkit), which `bl_rna` does not list: a
Slider has what set_properties (edit.Change) and set_keyframes (anim.Item) read of an RNA property, and is found on
the figure's mesh, its armature or its Rigify rig alike.
"""

import difflib
import math

import bpy

from . import tools
from .. import importer
from ..dbb_format import calls
from ..dbb_format.sliders import group_key

ARKIT_GROUP = "ARKit"
UNLIMITED = 1e30  # Blender gives a property without limits the largest float
NEAR = 5  # names a refusal proposes


def rig_of(owner):
    """The Daz armature whose sliders `owner` shows, or None."""
    return importer.slider_rig(owner) if isinstance(owner, bpy.types.Object) else None


class Slider:
    """One slider of `rig`; the fields Change and Item read of an RNA property are the class's."""

    type, unit, is_array = "FLOAT", "NONE", False

    def __init__(self, rig, name, label, group):
        self.rig, self.name, self.label, self.group = rig, name, label, group
        self.path = importer.prop_path(name)
        self.shape = any(s["prop"] == name and s.get("shape") for s in rig.get("dbb_sliders", []))

        def limit(v):
            return None if abs(v) >= UNLIMITED else tools.num(v)
        ui = rig.id_properties_ui(name).as_dict()
        self.hard_min, self.hard_max = ui["min"], ui["max"]
        self.limited = limit(ui["min"]) is not None and limit(ui["max"]) is not None
        self.min, self.max = limit(ui["soft_min"]), limit(ui["soft_max"])
        self.default = tools.num(ui["default"])

    def get(self):
        return float(self.rig[self.name])

    def set(self, value):
        self.rig[self.name] = float(value)  # a whole number would make it an integer property
        self.rig.update_tag()  # else what its drivers move stays

    def driven(self):
        ad = self.rig.animation_data
        return ad is not None and ad.drivers.find(self.path) is not None

    def outside(self, value):
        """Whether `value` is outside the range the slider has in Daz Studio."""
        return self.min is not None and value < self.min - 1e-6 or self.max is not None and value > self.max + 1e-6

    def usual(self):
        return " to ".join("any" if v is None else f"{v:g}" for v in (self.min, self.max))

    def row(self):
        out = {"path": self.path, "label": self.label, "group": self.group, "value": tools.num(self.get()),
               "min": self.min, "max": self.max, "default": self.default}
        if self.limited:
            out["limited"] = True
        if self.shape:
            out["shape"] = True
        return out


def of_rig(rig):
    """[(name, label, group)] of the ARKit names, then the sliders in the order Daz Studio gave them."""
    out = [(n, n, ARKIT_GROUP) for n in importer.arkit_layer(rig)["names"]]
    out += [(str(s["prop"]), str(s["label"]), str(s["group"])) for s in rig.get("dbb_sliders", [])]
    return [x for x in out if x[0] in rig]


def matching(rig, text):
    """Those whose label, name or group has every word of `text`, the ones with all of them in the label first."""
    words = text.casefold().split()
    found = [(all(w in label.casefold() for w in words), (name, label, group)) for name, label, group in of_rig(rig)
             if all(w in f"{label} {name} {group}".casefold() for w in words)]
    return [x for in_label, x in sorted(found, key=lambda f: not f[0])]


def search(obj, text, limit):
    """get_object_details with `sliders`: what of them `text` names; an empty text gives their groups."""
    rig = rig_of(obj)
    if rig is None:
        raise tools.invalid(f"{obj.name!r} has no sliders from Daz Studio")
    out = {"name": obj.name, "armature": rig.name}
    if text.strip():
        rows, total = tools.first_n(matching(rig, text), limit)
        out["sliders"], out["sliders_total"] = [Slider(rig, *x).row() for x in rows], total
        if not rows:
            out["next"] = 'nothing found: "" lists the groups'
        return out
    counts = {}
    for _name, _label, group in of_rig(rig):  # as the sidebar and Send to Blender list them
        counts[group_key(group)] = counts.get(group_key(group), 0) + 1
    rows, total = tools.first_n(counts.items(), limit)
    out["groups"] = [{"group": g, "sliders": n} for g, n in rows]
    out["groups_total"] = total
    return out


def near(rig, name):
    """Up to NEAR sliders that `name` could mean: those with its words, then those spelled like it."""
    known = {n: (n, label, group) for n, label, group in of_rig(rig)}
    out = [x[0] for x in matching(rig, name.replace("_", " "))]
    alike = {**{label.casefold(): n for n, label, _g in known.values()}, **{n.casefold(): n for n in known}}
    out += [alike[k] for k in difflib.get_close_matches(name.casefold(), alike, NEAR, 0.6)]
    return [known[n] for n in dict.fromkeys(out)][:NEAR]


def _listed(sliders):
    return ", ".join(f"{importer.prop_path(n)} ({tools.clip(label, 60)})" for n, label, _g in sliders)


def hint(owner, path):
    """For a refused `path` that names no property of `owner`: the sliders it could mean, as a path names them, or ""."""
    rig = rig_of(owner)
    like = _listed(near(rig, path)) if rig is not None else ""
    return f"; a slider's path has its name in brackets and quotes: {like}" if like else ""


def resolve(where, owner, path):
    """The Slider that `path` names on `owner` (["name"]); None when the path is not a custom property of it."""
    name = calls.own_property(path)
    if name is None:
        return None
    rig = rig_of(owner)
    if rig is None:
        raise tools.invalid(f"{where}: custom properties cannot be set here, only the sliders of a figure from Daz "
                            "Studio, and " + (f"{owner.name!r} has none" if isinstance(owner, bpy.types.Object)
                                              else "the scene has none (give object)"))
    found = next((x for x in of_rig(rig) if x[0] == name), None)
    if found is None:
        like = _listed(near(rig, name))
        raise tools.invalid(f"{where}: {rig.name!r} has no slider {name!r}"
                            + (f"; similar: {like}" if like else "")
                            + "; get_object_details with sliders finds them")
    slider = Slider(rig, *found)
    if slider.driven():
        locked = importer.shape_lock(rig)
        raise tools.invalid(f"{where}: " + (
            f"the shape sliders are locked: the Rigify rig {locked!r} was made at this shape (the user can unlock it: "
            "sidebar > Ropeway > Unlock Shape)" if locked and slider.shape else f"a driver sets {name!r}"))
    return slider


def check(slider, where, value):
    """Refuses a value the slider cannot have."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise tools.invalid(f"{where}: takes a number")
    if slider.limited and slider.outside(value):
        raise tools.invalid(f"{where}: {slider.name!r} ({slider.label}) goes from {slider.usual()} in Daz Studio, no "
                            "further")


def notes(slider, values, keyed):
    """What to say about `values` it got; `keyed`: whether an animation that is not of this call has the slider."""
    out = []
    if any(slider.outside(v) for v in values):
        out.append(f"beyond Daz Studio's usual range, {slider.usual()}")
    if keyed:
        out.append("it is animated: the next change of frame gives it the animation's value again (set_keyframes "
                   "changes that)")
    return "; ".join(out) or None
