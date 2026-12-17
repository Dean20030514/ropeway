# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Small generated packages for tests: no Daz content involved.

`cube_figure_package()` is a box "figure" (bones `lower`, `upper` and a driven `tip`) plus a prop; with the cap graft,
the paint shell and the animation (`cube_frame`) it uses every record of the format; `pose_update_package()` turns a
package into pose updates (plan item 14.2). `llf_csv()` and `facecap_txt()` write face capture
recordings (plan item 9.3b), `ifacialmocap_frame()` the live app's frames (plan item 9.3c).
"""

import copy
import math
import re

from . import animation, arkit, axes, facecap, formula, hd, package, pointcache, pose, rotation, strands, subd

PLUGIN_VERSION = "0.0.0-test"
CREATED = "2026-12-04T00:00:00Z"


def _identity():
    return [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def _box(size, height, y0=0.0):
    h = size / 2.0
    vertices = [
        [-h, y0, -h], [h, y0, -h], [h, y0, h], [-h, y0, h],
        [-h, y0 + height, -h], [h, y0 + height, -h], [h, y0 + height, h], [-h, y0 + height, h],
    ]
    faces = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
    return vertices, faces


def _uv_set(name, faces):
    coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]
    return {"name": name, "coords": coords, "face_indices": [[0, 1, 2, 3][: len(f)] for f in faces]}


BEND_KEYS = [[0.0, 0.0], [45.0, 0.6], [90.0, 1.0]]
TIP_SCALAR = -0.5
TESTS = "/Pose Controls/Tests"


def _ctl(cid, label, value, lo, hi, clamped, inputs=(), group=TESTS, slider=False):
    return {"id": cid, "label": label, "group": group, "value": value, "min": lo, "max": hi, "clamped": clamped,
            "slider": slider, "inputs": list(inputs)}


def _add(cid, scalar, addend=0.0):
    return {"op": "add", "source": {"control": cid}, "scalar": scalar, "addend": addend}


# sliders of the cube figure (format/SPEC.md "Sliders"): their own values as exported
SMILE, HAPPY = 0.5, 0.25
SMILE_FROM_HAPPY = 0.8  # Smile = clamp(own + 0.8 * Happy, -1, 1), a preset driving a face control
SQUINT_KEYS = [[0.0, 0.0], [0.5, 0.2], [1.0, 1.0]]
UPPER_Z_PER_SMILE = 20.0  # upper's Z rotation offset, degrees per Smile
TIP_Y_PER_HAPPY = 1.5  # tip's Y translation offset, cm per Happy
UPPER_CENTER_PER_SMILE = 2.0  # upper's centre: y = 10 + 2 * Smile, x = 1 * Happy (cm)


def cube_controls(sliders=False, own=None):
    """Controls of the cube figure: corrective BendFix = Bend * Master, Bend a tcb spline of upper's X rotation,
    Master a constant; tip's X rotation = -0.5 * upper's X rotation (like a twist bone).

    With `sliders` also the sliders Smile and Happy (Smile reads Happy): expression morphs Grin (= Smile) and Squint
    (a spline of Smile), an offset on upper's Z rotation (20 * Smile) and on tip's Y translation (1.5 * Happy), and
    upper's centre moved by both (format/SPEC.md "Sliders"). `own`: the sliders' own values (id -> value; SMILE and
    HAPPY when None)."""
    own = own or {}
    upper_x = {"bone": "upper", "channel": "rotation", "axis": "x"}
    out = [
        _ctl("CubeFigure:Master", "Correctives", 1.0, 0.0, 1.0, False),
        _ctl("CubeFigure:Bend", "Bend", 0.0, 0.0, 1.0, True,
             [{"op": "spline", "source": upper_x, "keys": [list(k) for k in BEND_KEYS], "interpolation": "tcb"}]),
        _ctl("BendFix:Value", "Bend Fix", 0.0, 0.0, 1.0, True, [
            _add("CubeFigure:Bend", 1.0),
            {"op": "multiply", "source": {"control": "CubeFigure:Master"}, "scalar": 1.0, "addend": 0.0},
        ]),
        _ctl("tip:XRotate", "Tip Twist", 0.0, -180.0, 180.0, True,
             [{"op": "add", "source": upper_x, "scalar": TIP_SCALAR, "addend": 0.0}], "/General/Transforms/Rotation"),
    ]
    if sliders:
        face = TESTS + "/Face"
        out += [
            _ctl("CubeFigure:Happy", "Happy", own.get("CubeFigure:Happy", HAPPY), 0.0, 1.0, True,
                 group=TESTS + "/Expressions", slider=True),
            _ctl("CubeFigure:Smile", "Smile", own.get("CubeFigure:Smile", SMILE), -1.0, 1.0, True,
                 [_add("CubeFigure:Happy", SMILE_FROM_HAPPY)], face, slider=True),
            _ctl("Grin:Value", "Grin", 0.0, 0.0, 1.0, True, [_add("CubeFigure:Smile", 1.0)], face),
            _ctl("Squint:Value", "Squint", 0.0, 0.0, 1.0, True,
                 [{"op": "spline", "source": {"control": "CubeFigure:Smile"}, "keys": [list(k) for k in SQUINT_KEYS],
                   "interpolation": "tcb"}], face),
            _ctl("upper:ZRotate", "Upper Bend", 0.0, -180.0, 180.0, False,
                 [_add("CubeFigure:Smile", UPPER_Z_PER_SMILE)], "/General/Transforms/Rotation"),
            _ctl("tip:YTranslate", "Tip Y", 0.0, -100.0, 100.0, False, [_add("CubeFigure:Happy", TIP_Y_PER_HAPPY)],
                 "/General/Transforms/Translation"),
            _ctl("upper:YOrigin", "Center Point Y", 10.0, -1000.0, 1000.0, False,
                 [_add("CubeFigure:Smile", UPPER_CENTER_PER_SMILE)], "/Joint Editor/Center Point"),
            _ctl("upper:XOrigin", "Center Point X", 0.0, -1000.0, 1000.0, False, [_add("CubeFigure:Happy", 1.0)],
                 "/Joint Editor/Center Point"),
        ]
    return out


UPPER_X = 30.0  # the cube figure's pose: upper bent about X


def cube_slider_values(own=None, upper_x=UPPER_X):
    """Control id -> value of the cube figure's controls (with sliders) for upper's X rotation `upper_x` and the
    sliders' own values `own` (id -> value; the exported values when None)."""
    controls = {c["id"]: c for c in cube_controls(sliders=True)}
    return formula.evaluate(controls, lambda _source: upper_x, own)  # upper's X rotation is the only bone source


def daz_preset_pose(fig, own_pose, slider_own=None, limits=True):
    """(BonePose dicts, control values): what Daz shows once a pose preset set the own values `own_pose` and the
    sliders' own values `slider_own` (id -> value; their `value` when None) on the figure record `fig` (plan items
    17.2 and 17.3, format/SPEC.md "Controls"): each channel its formulas drive clamp((own + what the formula adds) *
    its multiply inputs), an offset channel's control `value` among what it adds and a driven channel clamped to its
    control's limits, the inputs read from what Daz shows; other channels their own values; then each rotation
    channel clamped to its bone's `rotation_limits` (not with `limits` False: Daz's limits off)."""
    controls = {c["id"]: c for c in fig["controls"]}
    mine = {p["bone"]: p for p in own_pose}
    shown = [dict(p, rotation=list(p["rotation"]), translation=list(p["translation"])) for p in own_pose]
    by = {p["bone"]: p for p in shown}
    entries = {(d["bone"], d["channel"], d["axis"]): (d, True) for d in fig["driven_channels"]}
    entries.update({(d["bone"], d["channel"], d["axis"]): (d, False) for d in fig["offset_channels"]})
    bounds = {b["name"]: (b.get("rotation_limits") or {}) if limits else {} for b in fig["skeleton"]}

    def read(src):
        return by[src["bone"]]["rotation"]["xyz".index(src["axis"])] if src["channel"] == "rotation" else 0.0

    for _ in range(4):  # a channel's formula may read a channel another formula drives
        values = formula.evaluate(controls, read, slider_own)
        for p in shown:
            for channel in ("rotation", "translation"):
                for k, axis in enumerate("xyz"):
                    v = mine[p["bone"]][channel][k]
                    d, driven = entries.get((p["bone"], channel, axis), (None, False))
                    if d is not None:
                        c = controls[d["control"]]
                        add, factor = (0.0 if driven else c["value"]), 1.0
                        for inp in c["inputs"]:
                            src = inp["source"]
                            x = formula.input_value(inp, values[src["control"]] if "control" in src else read(src))
                            if inp["op"] == "multiply":
                                factor *= x
                            else:
                                add += x
                        v = (v + add) * factor
                        if driven and c["clamped"]:
                            v = min(max(v, c["min"]), c["max"])
                    lim = bounds.get(p["bone"], {}).get(axis) if channel == "rotation" else None
                    if lim:
                        v = min(max(v, lim[0]), lim[1])
                    p[channel][k] = v
    return shown, formula.evaluate(controls, read, slider_own)


# the cube figure's limits (plan item 17.3; add_rotation_limits): its pose lies inside them
CUBE_LIMITS = {"lower": {"y": [-95.0, 50.0]}, "upper": {"x": [-40.0, 50.0], "z": [-15.0, 15.0]}}


def add_rotation_limits(fig, limits=None):
    """The cube figure record `fig` with Daz limits on rotation channels (`limits`: bone -> axis -> [min, max];
    CUBE_LIMITS when None), its pose inside them. Changes `fig` in place and returns it."""
    limits = CUBE_LIMITS if limits is None else limits
    by = {p["bone"]: p for p in fig["pose"]}
    for b in fig["skeleton"]:
        lim = limits.get(b["name"])
        if not lim:
            continue
        for axis, (lo, hi) in lim.items():
            v = by[b["name"]]["rotation"]["xyz".index(axis)]
            if not lo <= v <= hi:
                raise ValueError(f"{b['name']} {axis} {v} outside {lo}..{hi}")
        b["rotation_limits"] = {a: list(v) for a, v in lim.items()}
    return fig


CONSTANT_Y = 3.0  # degrees: lower's constant formula with `constant` (as Genesis 9's eyes turn -3 and +3 about Y)


def add_constant_offset(fig, degrees=CONSTANT_Y):
    """The cube figure record `fig` with a formula on lower's Y rotation that adds `degrees` in every pose (Genesis 9's
    eyes): an offset channel with a constant control (format/SPEC.md "Sliders", plan item 17.2); the pose shows it.
    Changes `fig` in place and returns it."""
    fig["controls"].append(_ctl("lower:YRotate", "Lower Twist", degrees, -180.0, 180.0, False, (),
                                "/General/Transforms/Rotation"))
    fig["offset_channels"].append({"bone": "lower", "channel": "rotation", "axis": "y", "control": "lower:YRotate"})
    by = {p["bone"]: p for p in fig["pose"]}
    by["lower"]["rotation"][1] += degrees
    centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"],
                                   formula.evaluate({c["id"]: c for c in fig["controls"]}, lambda s: by[s["bone"]][
                                       "rotation"]["xyz".index(s["axis"])]))
    world = pose.world_matrices(fig["skeleton"], fig["pose"], centers=centers)
    for p in fig["pose"]:
        p["world_matrix"] = [list(r) for r in world[p["bone"]]]
    return fig


NODE_ROTATION_ORDER = "YZX"  # the cube figure node's (Object.node): not XYZ, so a wrong order shows


def cube_figure(sliders=False, own=None):
    """A box 'figure' 20 cm tall with bones `lower` and `upper` and a bone `tip` at the top that a control turns;
    `upper` is bent 30 degrees about X. With `sliders`, the sliders of `cube_controls` at their exported values (or
    their own values `own`, id -> value): expression morphs Grin and Squint, offsets on upper and tip, upper's centre
    moved."""
    vertices, faces = _box(10.0, 20.0)
    # split at the middle so the two bones have their own vertices
    vertices = vertices[:4] + [[x, 10.0, z] for x, _, z in vertices[:4]] + vertices[4:]
    faces = [
        [0, 3, 2, 1], [8, 9, 10, 11],
        [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7],
        [4, 5, 9, 8], [5, 6, 10, 9], [6, 7, 11, 10], [7, 4, 8, 11],
    ]
    lower = [0, 1, 2, 3]
    middle = [4, 5, 6, 7]
    upper = [8, 9, 10, 11]
    weights = {
        "lower": [[v, 1.0] for v in lower] + [[v, 0.5] for v in middle],
        "upper": [[v, 0.5] for v in middle] + [[v, 1.0] for v in upper],
    }
    identity_q = [1.0, 0.0, 0.0, 0.0]
    skeleton = [
        {
            "name": "lower", "label": "Lower", "parent": None,
            "center": [0.0, 0.0, 0.0], "end": [0.0, 10.0, 0.0], "orientation": identity_q,
            "rotation_order": "YZX", "inherits_scale": True,
        },
        {
            "name": "upper", "label": "Upper", "parent": "lower",
            "center": [0.0, 10.0, 0.0], "end": [0.0, 20.0, 0.0], "orientation": identity_q,
            "rotation_order": "XYZ", "inherits_scale": False,
        },
        {
            "name": "tip", "label": "Tip", "parent": "upper",
            "center": [0.0, 20.0, 0.0], "end": [0.0, 22.0, 0.0], "orientation": identity_q,
            "rotation_order": "XYZ", "inherits_scale": True,
        },
    ]
    rotations = {"lower": [0.0, 0.0, 0.0], "upper": [UPPER_X, 0.0, 0.0], "tip": [TIP_SCALAR * UPPER_X, 0.0, 0.0]}
    translations = {b["name"]: [0.0, 0.0, 0.0] for b in skeleton}
    offsets = [{"bone": "upper", "channel": "rotation", "axis": "z", "control": "upper:ZRotate"},
               {"bone": "tip", "channel": "translation", "axis": "y", "control": "tip:YTranslate"}]
    pivots = [{"bone": "upper", "axis": "y", "control": "upper:YOrigin"},
              {"bone": "upper", "axis": "x", "control": "upper:XOrigin"}]
    centers = {}
    if sliders:
        # what Daz shows: the user's own parts (0 here) plus the sliders' parts
        values = cube_slider_values(own)
        rotations["upper"][2] = values["upper:ZRotate"]
        translations["tip"][1] = values["tip:YTranslate"]
        centers = pose.current_centers(skeleton, pivots, values)
    channels = [{"bone": b["name"], "rotation": rotations[b["name"]], "translation": translations[b["name"]],
                 "scale": [1.0, 1.0, 1.0], "general_scale": 1.0} for b in skeleton]
    world = pose.world_matrices(skeleton, channels, centers=centers)
    for c in channels:
        c["world_matrix"] = [list(r) for r in world[c["bone"]]]
    morphs = [
        {
            "name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape",
            "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None,
            "deltas": [[v, 0.0, 5.0, 0.0] for v in upper], "control": None,
        },
        {
            "name": "BendFix", "label": "Bend Fix", "group": TESTS, "kind": "corrective",
            "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
            "deltas": [[v, 0.0, 0.0, 1.0] for v in middle], "control": "BendFix:Value",
        },
    ]
    if sliders:
        morphs += [
            {"name": "Grin", "label": "Grin", "group": TESTS + "/Face", "kind": "expression", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[8, -1.0, 0.0, 0.0], [9, 1.0, 0.0, 0.0]],
             "control": "Grin:Value"},
            {"name": "Squint", "label": "Squint", "group": TESTS + "/Face", "kind": "expression", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[10, 0.0, -2.0, 0.0], [11, 0.0, -2.0, 0.0]],
             "control": "Squint:Value"},
        ]
    return {
        "id": "CubeFigure",
        "type": "figure",
        "name": "CubeFigure",
        "label": "Cube Figure",
        "parent": None,
        "conform_target": None,
        "graft": None,
        "source": {
            "asset_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure",
            "geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "vertex_count": len(vertices),
        },
        "world_matrix": _identity(),
        "node": {"center": [0.0, 0.0, 0.0], "orientation": identity_q, "rotation_order": NODE_ROTATION_ORDER},
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Lower", "Upper"],
            "face_group_indices": [0, 1, 0, 0, 0, 0, 1, 1, 1, 1],
            "face_materials": [0, 1, 0, 0, 0, 0, 1, 1, 1, 1],
            "uv_sets": [_uv_set("Default", faces)],
            "active_uv_set": "Default",
            "subd_viewport_level": 1,
            "subd_render_level": 2,
        },
        "materials": [
            {
                "name": "Skin",
                "shader": "PBRSkin",
                "properties": {
                    "Base Color": {"value": [0.8, 0.6, 0.5], "image": None},
                    "Specular Lobe 1 Roughness": {"value": 0.45, "image": None},
                    "Cutout Opacity": {"value": 1.0, "image": None},
                },
            },
            {
                "name": "Cap",
                "shader": "Iray Uber",
                "properties": {
                    "Base Color": {"value": [0.2, 0.3, 0.9], "image": "C:/Textures/cap_base.png"},
                    "Metallic Weight": {"value": 0.0, "image": None},
                    "Thin Walled": {"value": False, "image": None},
                },
            },
        ],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": channels,
        "morphs": morphs,
        "controls": cube_controls(sliders, own),
        "driven_channels": [{"bone": "tip", "channel": "rotation", "axis": "x", "control": "tip:XRotate"}],
        "offset_channels": offsets if sliders else [],
        "driven_pivots": pivots if sliders else [],
    }


def box_prop():
    vertices, faces = _box(4.0, 4.0, y0=20.0)
    return {
        "id": "Hat",
        "type": "prop",
        "name": "Hat",
        "label": "Hat",
        "parent": "CubeFigure",
        "conform_target": None,
        "source": {"asset_url": None, "geometry_url": None, "vertex_count": len(vertices)},
        "world_matrix": [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]],
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Hat"],
            "face_group_indices": [0] * len(faces),
            "face_materials": [0] * len(faces),
            "uv_sets": [],
            "active_uv_set": None,
            "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [{"name": "Felt", "shader": "Iray Uber", "properties": {}}],
        "morphs": [],
    }


GRAFT_GAP_CM = 0.01  # the graft's own corners sit this far above the cube's top: Daz draws the cube's vertices
CAP_FIX_KEYS = [[0.0, 0.0], [90.0, 1.0]]  # CapFix: linear in upper's X rotation


def cube_cap_graft(sliders=False):
    """A pyramid cap grafted onto the cube's top: its 4 corners pair with the cube's top vertices (8-11), the cube's
    top face (1) is hidden, and its apex is its own. Weighted to `upper`; follows the cube's Stretch and BendFix, and
    has a corrective of its own, CapFix, driven by its `upper` bone (like G9 Base Shorts' own correctives)."""
    fig = cube_figure(sliders)
    top = [fig["mesh"]["vertices"][v] for v in (8, 9, 10, 11)]
    vertices = [[x, y + GRAFT_GAP_CM, z] for x, y, z in top] + [[0.0, 24.0, 0.0]]
    faces = [[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]]
    coords = [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.5, 0.5]]
    skeleton = [dict(b) for b in fig["skeleton"]]
    channels = [dict(c) for c in fig["pose"]]
    return {
        "id": "CubeCap",
        "type": "figure",
        "name": "CubeCap",
        "label": "Cube Cap",
        "parent": "CubeFigure",
        "conform_target": "CubeFigure",
        "graft": {"vertex_pairs": [[0, 8], [1, 9], [2, 10], [3, 11]], "hidden_faces": [1]},
        "source": {
            "asset_url": "/data/DazBlenderBridge/Tests/CubeCap.dsf#CubeCap",
            "geometry_url": "/data/DazBlenderBridge/Tests/CubeCap.dsf#CubeCap-1",
            "vertex_count": len(vertices),
        },
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Cap"],
            "face_group_indices": [0] * len(faces),
            "face_materials": [0] * len(faces),
            "uv_sets": [{"name": "Cap UV", "coords": coords, "face_indices": [list(f) for f in faces]}],
            "active_uv_set": "Cap UV",
            "subd_viewport_level": 1,
            "subd_render_level": 2,
        },
        "materials": [{"name": "Point", "shader": "Iray Uber",
                       "properties": {"Base Color": {"value": [0.9, 0.1, 0.1], "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": {"upper": [[v, 1.0] for v in range(len(vertices))]}},
        "pose": channels,
        "morphs": [
            {
                "name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape",
                "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[v, 0.0, 5.0, 0.0] for v in range(len(vertices))], "control": None,
            },
            {
                "name": "BendFix", "label": "Bend Fix", "group": "/Pose Controls/Tests", "kind": "corrective",
                "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[4, 0.0, 0.0, 1.0]], "control": None,
            },
            {
                "name": "CapFix", "label": "Cap Fix", "group": "/Pose Controls/Tests", "kind": "corrective",
                "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                "deltas": [[4, 2.0, 0.0, 0.0]], "control": "CapFix:Value",
            },
        ],
        "controls": [
            _ctl("CapFix:Value", "Cap Fix", 0.0, 0.0, 1.0, True,
                 [{"op": "spline", "source": {"bone": "upper", "channel": "rotation", "axis": "x"},
                   "keys": [list(k) for k in CAP_FIX_KEYS], "interpolation": "linear"}]),
        ],
        "driven_channels": [],
        "offset_channels": [],
        "driven_pivots": [],
    }


SHIRT_UPPER_Y = 10.25  # the shirt's own centre of `upper` (the cube's is at 10): Daz moves it by the difference
FLAP_X = 20.0  # the flap bone's own X rotation in the shirt's pose
SHIRT_FIX_KEYS = [[-90.0, 1.0], [0.0, 0.0]]  # ShirtFix: linear in `tip`'s X rotation, a bone the shirt does not have


def _translate(d):
    return [[1.0, 0.0, 0.0, d[0]], [0.0, 1.0, 0.0, d[1]], [0.0, 0.0, 1.0, d[2]], [0.0, 0.0, 0.0, 1.0]]


def cube_shirt(fig=None, grin=False):
    """A shirt fitted to the cube (plan item 12.4), not a graft: a box 11 cm wide around it, weighted like it, with its
    own `upper` centre 0.25 cm higher than the cube's and a bone of its own, `flap` (turned 20 degrees about X in the
    pose), carrying a flap in front. Follows the cube's Stretch and BendFix (and with `grin` its expression morph Grin);
    its own corrective ShirtFix reads `tip`, a bone of the cube only. Its bones' pose matrices are Daz's for a follower
    of the cube figure record `fig` (the default cube figure): the cube bone's moved by the difference of the centres,
    `flap` turned about its own centre below the shirt's `upper`."""
    fig = fig or cube_figure()
    vertices = [[x * 1.1, y, z * 1.1] for x, y, z in fig["mesh"]["vertices"]]
    vertices += [[-2.0, 14.0, 6.0], [2.0, 14.0, 6.0], [2.0, 18.0, 6.0], [-2.0, 18.0, 6.0]]
    faces = [list(f) for f in fig["mesh"]["faces"]] + [[12, 13, 14, 15]]
    weights = {k: [list(w) for w in v] for k, v in fig["skin"]["weights"].items()}
    weights["flap"] = [[12, 1.0], [13, 1.0]]
    weights["upper"] += [[14, 1.0], [15, 1.0]]
    skeleton = [dict(b) for b in fig["skeleton"] if b["name"] != "tip"]
    upper = next(b for b in skeleton if b["name"] == "upper")
    upper["center"] = [0.0, SHIRT_UPPER_Y, 0.0]
    skeleton.append({"name": "flap", "label": "Flap", "parent": "upper", "center": [0.0, 15.0, 6.0],
                     "end": [0.0, 12.0, 6.0], "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "XYZ",
                     "inherits_scale": True})
    fig_world = {p["bone"]: p["world_matrix"] for p in fig["pose"]}
    fig_centers = {b["name"]: b["center"] for b in fig["skeleton"]}
    channels, world = [], {}
    for b in skeleton:
        c = next((p for p in fig["pose"] if p["bone"] == b["name"]), None)
        if c is not None:
            ch = {k: v for k, v in c.items() if k != "world_matrix"}
            d = [fig_centers[b["name"]][k] - b["center"][k] for k in range(3)]
            world[b["name"]] = pose.mat_mul(fig_world[b["name"]], _translate(d))
        else:
            ch = {"bone": b["name"], "rotation": [FLAP_X, 0.0, 0.0], "translation": [0.0, 0.0, 0.0],
                  "scale": [1.0, 1.0, 1.0], "general_scale": 1.0}
            local = pose.world_matrices([dict(b, parent=None)], [ch])[b["name"]]  # turned about its own centre
            world[b["name"]] = pose.mat_mul(world[b["parent"]], local)
        ch["world_matrix"] = [list(r) for r in world[b["name"]]]
        channels.append(ch)
    return {
        "id": "CubeShirt",
        "type": "figure",
        "name": "CubeShirt",
        "label": "Cube Shirt",
        "parent": "CubeFigure",
        "conform_target": "CubeFigure",
        "graft": None,
        "source": {
            "asset_url": "/data/DazBlenderBridge/Tests/CubeShirt.dsf#CubeShirt",
            "geometry_url": "/data/DazBlenderBridge/Tests/CubeShirt.dsf#CubeShirt-1",
            "vertex_count": len(vertices),
        },
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": len(vertices),
            "vertices": vertices,
            "faces": faces,
            "face_groups": ["Shirt"],
            "face_group_indices": [0] * len(faces),
            "face_materials": [0] * len(faces),
            "uv_sets": [_uv_set("Default", faces)],
            "active_uv_set": "Default",
            "subd_viewport_level": 1,
            "subd_render_level": 2,
        },
        "materials": [{"name": "Cloth", "shader": "Iray Uber",
                       "properties": {"Base Color": {"value": [0.2, 0.5, 0.2], "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": channels,
        "morphs": [
            {"name": "Stretch", "label": "Stretch", "group": "/Morphs/Tests", "kind": "shape", "value": 0.5,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[v, 0.0, 5.0, 0.0] for v in (8, 9, 10, 11)],
             "control": None},
            {"name": "BendFix", "label": "Bend Fix", "group": TESTS, "kind": "corrective", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[v, 0.0, 0.0, 1.0] for v in (4, 5, 6, 7)],
             "control": None},
            {"name": "ShirtFix", "label": "Shirt Fix", "group": TESTS, "kind": "corrective", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[12, 0.0, 0.0, 2.0], [13, 0.0, 0.0, 2.0]],
             "control": "ShirtFix:Value"},
        ] + ([{"name": "Grin", "label": "Grin", "group": TESTS + "/Face", "kind": "expression", "value": 0.0,
               # float32 values, as array files store them (format/SPEC.md "Array files"), so they read back equal
               "min": 0.0, "max": 1.0, "source_url": None, "deltas": [[8, -1.125, 0.0, 0.0], [9, 1.125, 0.0, 0.0]],
               "control": None}] if grin else []),
        "controls": [
            _ctl("ShirtFix:Value", "Shirt Fix", 0.0, 0.0, 1.0, True,
                 [{"op": "spline", "source": {"bone": "tip", "channel": "rotation", "axis": "x"},
                   "keys": [list(k) for k in SHIRT_FIX_KEYS], "interpolation": "linear"}]),
        ],
        "driven_channels": [],
        "offset_channels": [],
        "driven_pivots": [],
    }


def fitted_to_of(fig, samples=None):
    """Object.fitted_to naming the figure record `fig` (plan item 12.4): every bone centre and the rest-shape vertices
    `samples` (indices; all by default)."""
    verts = fig["mesh"]["vertices"]
    idx = range(len(verts)) if samples is None else sorted(samples)
    return {"name": fig["name"], "label": fig["label"], "asset_url": fig["source"]["asset_url"],
            "vertex_count": fig["source"]["vertex_count"],
            "centers": {b["name"]: list(b["center"]) for b in fig["skeleton"]},
            "samples": [[i] + list(verts[i]) for i in idx]}


def cube_shirt_alone_package(fig=None):
    """(manifest, objects) with only the cube shirt, fitted to the cube figure `fig` (the default cube figure), which
    the package does not carry (format/SPEC.md "Fitted to a figure not in the package")."""
    fig = fig or cube_figure()
    shirt = cube_shirt()
    shirt.update(parent=None, conform_target=None, fitted_to=fitted_to_of(fig))
    manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION,
                                    objects=[shirt], created=CREATED)
    return manifest, {shirt["id"]: shirt}


# ----------------------------------------------- a stick person with Genesis 9's bone names (plan item 14.1)

FINGERS = (("index", 2.4), ("mid", 0.8), ("ring", -0.8), ("pinky", -2.4))  # finger -> depth (Z, cm) on the hand
CUFF_Z = 20.0  # the person shirt's own bone l_cuff: its Z rotation in the shirt's pose
SLEEVE_FIX_KEYS = [[-90.0, 1.0], [0.0, 0.0], [90.0, 1.0]]  # SleeveFix: linear in l_forearm's Z rotation


def _person_bones():
    """(name, parent, centre, end, rotation order) of the stick person: the Genesis 9 bones Ferry's Rigify rig follows
    (rigify_rig.plan), 172 cm tall in a T pose, facing +Z with its left side at +X; each bone twists about the axis it
    points along (the first of its rotation order)."""
    bones = [("hip", None, (0, 100, 0), (0, 105, 0), "YZX"), ("pelvis", "hip", (0, 100, 0), (0, 92, 0), "YZX")]
    parent = "hip"
    for name, y0, y1 in (("spine1", 105, 115), ("spine2", 115, 125), ("spine3", 125, 135), ("spine4", 135, 145),
                         ("neck1", 148, 153), ("neck2", 153, 158), ("head", 158, 172)):
        bones.append((name, parent, (0, y0, 0), (0, y1, 0), "YZX"))
        parent = name
    for p, s in (("l_", 1.0), ("r_", -1.0)):
        def add(name, parent, c, e, order):
            bones.append((p + name, parent if parent in ("spine4", "pelvis") else p + parent,
                          (s * c[0], c[1], c[2]), (s * e[0], e[1], e[2]), order))

        add("shoulder", "spine4", (3, 143, 0), (16, 143, 0), "XYZ")
        add("upperarm", "shoulder", (16, 143, 0), (44, 143, 0), "XYZ")
        add("forearm", "upperarm", (44, 143, 0), (70, 143, 0), "XYZ")
        add("hand", "forearm", (70, 143, 0), (78, 143, 0), "XYZ")
        for f, z in FINGERS:
            add(f + "metacarpal", "hand", (71, 143, z), (79, 143, z), "XYZ")
            x = 80.0
            for j, length in ((1, 4.0), (2, 3.0), (3, 2.0)):
                add(f"{f}{j}", f"{f}{j - 1}" if j > 1 else f + "metacarpal", (x, 143, z), (x + length, 143, z), "XYZ")
                x += length
        add("thumb1", "hand", (71, 142, 3.5), (74, 141, 6), "XYZ")
        add("thumb2", "thumb1", (74, 141, 6), (76, 140.5, 8), "XYZ")
        add("thumb3", "thumb2", (76, 140.5, 8), (77.5, 140, 9.5), "XYZ")
        add("thigh", "pelvis", (10, 95, 0), (10, 52, 0), "YZX")
        add("shin", "thigh", (10, 52, 0), (10, 9, 0), "YZX")
        add("foot", "shin", (10, 9, 0), (10, 2, 12), "ZYX")
        add("toes", "foot", (10, 2, 12), (10, 2, 18), "ZYX")
    return bones


def _bone(name, parent, center, end, order, orientation=(1.0, 0.0, 0.0, 0.0)):
    return {"name": name, "label": name, "parent": parent, "center": [float(v) for v in center],
            "end": [float(v) for v in end], "orientation": [float(v) for v in orientation], "rotation_order": order,
            "inherits_scale": True}


def _posed(skeleton, rotations=None):
    """Pose channels of `skeleton` with their world matrices: bone -> Daz rotation (degrees) in `rotations`, the rest
    at rest."""
    channels = [{"bone": b["name"], "rotation": list((rotations or {}).get(b["name"], [0.0, 0.0, 0.0])),
                 "translation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "general_scale": 1.0} for b in skeleton]
    world = pose.world_matrices(skeleton, channels)
    for c in channels:
        c["world_matrix"] = [list(r) for r in world[c["bone"]]]
    return channels


def _mesh(vertices, faces, group):
    return {"vertex_count": len(vertices), "vertices": vertices, "faces": faces, "face_groups": [group],
            "face_group_indices": [0] * len(faces), "face_materials": [0] * len(faces),
            "uv_sets": [_uv_set("Default", faces)], "active_uv_set": "Default", "subd_viewport_level": 1,
            "subd_render_level": 2}


def person_figure(rotations=None):
    """A stick person with Genesis 9's bone names (plan item 14.1: Ferry's Rigify rig on generated data): a strip 1 cm
    wide along each bone, weighted to it; no morphs or controls; at rest, or posed by `rotations` (bone -> Daz
    rotation channels, degrees)."""
    return _stick_figure([_bone(*b) for b in _person_bones()], "StickPerson", "Stick Person", rotations)


def _stick_figure(skeleton, rid, label, rotations=None):
    """A figure record whose mesh is a strip 1 cm wide along each bone of `skeleton`, weighted to it."""
    vertices, faces, weights = [], [], {}
    for b in skeleton:
        c, e = b["center"], b["end"]
        n = [0.0, 0.0, 0.5] if abs(c[2] - e[2]) < 1e-9 else [0.0, 0.5, 0.0]  # across the bone
        k = len(vertices)
        vertices += [[p[i] + sign * n[i] for i in range(3)] for p, sign in ((c, 1), (e, 1), (e, -1), (c, -1))]
        faces.append([k, k + 1, k + 2, k + 3])
        weights[b["name"]] = [[k + i, 1.0] for i in range(4)]
    return {
        "id": rid, "type": "figure", "name": rid, "label": label, "parent": None,
        "conform_target": None, "graft": None,
        "source": {"asset_url": f"/data/DazBlenderBridge/Tests/{rid}.dsf#{rid}",
                   "geometry_url": f"/data/DazBlenderBridge/Tests/{rid}.dsf#{rid}-1",
                   "vertex_count": len(vertices)},
        "world_matrix": _identity(),
        "node": {"center": [0.0, 0.0, 0.0], "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "XYZ"},
        "mesh": _mesh(vertices, faces, "Body"),
        "materials": [{"name": "Skin", "shader": "PBRSkin",
                       "properties": {"Base Color": {"value": [0.8, 0.6, 0.5], "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": _posed(skeleton, rotations),
        "morphs": [], "controls": [], "driven_channels": [], "offset_channels": [], "driven_pivots": [],
    }


def person_shirt(rotations=None):
    """A shirt fitted to the stick person: a tube around the spine and a sleeve along each arm, blended across the
    joints, with a bone of its own at the left cuff, `l_cuff` (turned CUFF_Z degrees about Z in the pose), and a
    corrective SleeveFix on the left elbow that reads the person's l_forearm. Its bones posed as the person's are by
    `rotations` (person_figure)."""
    person = {b["name"]: b for b in person_figure()["skeleton"]}
    vertices, faces, weights = [], [], {}

    def ring(points, w):
        k = len(vertices)
        vertices.extend([float(v) for v in pt] for pt in points)
        for bone, x in w:
            weights.setdefault(bone, []).extend([k + i, x] for i in range(4))
        return k

    def tube(rings):
        for a, b in zip(rings, rings[1:]):
            faces.extend([a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i] for i in range(4))

    corners = ((-13, -9), (13, -9), (13, 9), (-13, 9))
    tube([ring([(x, y, z) for x, z in corners], w) for y, w in (
        (105, [("spine1", 1.0)]), (115, [("spine1", 0.5), ("spine2", 0.5)]),
        (125, [("spine2", 0.5), ("spine3", 0.5)]), (135, [("spine3", 0.5), ("spine4", 0.5)]), (143, [("spine4", 1.0)]))])
    sleeves = {}
    for p, s in (("l_", 1.0), ("r_", -1.0)):
        stations = [(16, [(p + "shoulder", 0.5), (p + "upperarm", 0.5)]), (30, [(p + "upperarm", 1.0)]),
                    (44, [(p + "upperarm", 0.5), (p + "forearm", 0.5)]), (57, [(p + "forearm", 1.0)])]
        if p == "l_":
            stations.append((66, [("l_cuff", 1.0)]))
        sleeves[p] = [ring([(s * x, y, z) for y, z in ((139, -4), (147, -4), (147, 4), (139, 4))], w)
                      for x, w in stations]
        tube(sleeves[p])
    elbow = sleeves["l_"][2]
    used = {"hip", "spine1", "spine2", "spine3", "spine4"} | {p + n for p in ("l_", "r_")
                                                              for n in ("shoulder", "upperarm", "forearm")}
    skeleton = [dict(person[name]) for name, *_ in _person_bones() if name in used]
    skeleton.append(_bone("l_cuff", "l_forearm", (60, 143, 0), (68, 143, 0), "XYZ"))
    return {
        "id": "PersonShirt", "type": "figure", "name": "PersonShirt", "label": "Person Shirt",
        "parent": "StickPerson", "conform_target": "StickPerson", "graft": None,
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/PersonShirt.dsf#PersonShirt",
                   "geometry_url": "/data/DazBlenderBridge/Tests/PersonShirt.dsf#PersonShirt-1",
                   "vertex_count": len(vertices)},
        "world_matrix": _identity(),
        "mesh": _mesh(vertices, faces, "Shirt"),
        "materials": [{"name": "Cloth", "shader": "Iray Uber",
                       "properties": {"Base Color": {"value": [0.2, 0.5, 0.2], "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": _posed(skeleton, dict(rotations or {}, l_cuff=[0.0, 0.0, CUFF_Z])),
        "morphs": [{"name": "SleeveFix", "label": "Sleeve Fix", "group": TESTS, "kind": "corrective", "value": 0.0,
                    "min": 0.0, "max": 1.0, "source_url": None,
                    "deltas": [[elbow + i, 0.0, 1.5, 0.0] for i in range(4)], "control": "SleeveFix:Value"}],
        "controls": [_ctl("SleeveFix:Value", "Sleeve Fix", 0.0, 0.0, 1.0, True,
                          [{"op": "spline", "source": {"bone": "l_forearm", "channel": "rotation", "axis": "z"},
                            "keys": [list(k) for k in SLEEVE_FIX_KEYS], "interpolation": "linear"}])],
        "driven_channels": [], "offset_channels": [], "driven_pivots": [],
    }


def person_package(shirt=False, rotations=None):
    """(manifest, objects): the stick person, and with `shirt` the shirt on it, posed by `rotations` (person_figure)."""
    objects = [person_figure(rotations)] + ([person_shirt(rotations)] if shirt else [])
    manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION,
                                    objects=objects, created=CREATED)
    return manifest, {o["id"]: o for o in objects}


def person_shirt_alone_package():
    """(manifest, objects) with only the person shirt, fitted to the stick person, which the package does not carry."""
    shirt = person_shirt()
    shirt.update(parent=None, conform_target=None, fitted_to=fitted_to_of(person_figure()))
    manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION,
                                    objects=[shirt], created=CREATED)
    return manifest, {shirt["id"]: shirt}


# ------------------------------------------------------------------ motion to retarget (plan item 27)

A_POSE_ARM = 45.0  # degrees the A-pose people's upper arms hang below the horizontal (Genesis 9 rests at about 47)
A_POSE_LEG = 4.0  # degrees their thighs spread out from the vertical
G38_MIDDLE = {"hip": "hip", "pelvis": "pelvis", "spine1": "abdomenLower", "spine2": "abdomenUpper",
              "spine3": "chestLower", "spine4": "chestUpper", "neck1": "neckLower", "neck2": "neckUpper",
              "head": "head"}
G38_SIDE = {"shoulder": "Collar", "hand": "Hand", "shin": "Shin", "foot": "Foot", "toes": "Toe",
            "indexmetacarpal": "Carpal1", "midmetacarpal": "Carpal2", "ringmetacarpal": "Carpal3",
            "pinkymetacarpal": "Carpal4"}
G38_SPLIT = {"upperarm": ("ShldrBend", "ShldrTwist"), "forearm": ("ForearmBend", "ForearmTwist"),
             "thigh": ("ThighBend", "ThighTwist")}  # split in two halves, the Twist the Bend's child


def _g38_name(name):
    if name in G38_MIDDLE:
        return G38_MIDDLE[name]
    side, rest = name[0], name[2:]
    if rest in G38_SIDE:
        return side + G38_SIDE[rest]
    for finger, label in (("thumb", "Thumb"), ("index", "Index"), ("mid", "Mid"), ("ring", "Ring"),
                          ("pinky", "Pinky")):
        if rest.startswith(finger):
            return side + label + rest[len(finger):]
    raise KeyError(name)


def _descendants(bones, root):
    out, todo = set(), [root]
    while todo:
        n = todo.pop()
        out.add(n)
        todo += [b[0] for b in bones if b[1] == n]
    return out


def genesis_person(kind="genesis9", a_pose=True):
    """The stick person (person_figure) as a Genesis figure for retargeting (plan item 27): with `a_pose` each arm hangs
    A_POSE_ARM degrees below the horizontal (turned about its upper arm's centre) and each leg spreads A_POSE_LEG
    degrees (about its thigh's centre), as Genesis rests; the turned bones' orientations turn with them, so their twist
    axes stay along the limbs, as Genesis's do. Kind "genesis9" keeps Genesis 9's names; "genesis38" takes Genesis 8's
    (and 3's): its upper arms, forearms and thighs split into a Bend half and a Twist half (G38_SPLIT), the Twist the
    Bend's child and the parent of what hung from the whole bone."""
    bones = _person_bones()
    turn = {}
    if a_pose:
        for p, s in (("l_", 1.0), ("r_", -1.0)):
            turn.update({n: ("Z", -s * A_POSE_ARM, p + "upperarm") for n in _descendants(bones, p + "upperarm")})
            turn.update({n: ("Z", s * A_POSE_LEG, p + "thigh") for n in _descendants(bones, p + "thigh")})
    centres = {b[0]: b[2] for b in bones}
    out = []
    for name, parent, c, e, order in bones:
        q = (1.0, 0.0, 0.0, 0.0)
        if name in turn:
            axis, deg, pivot_bone = turn[name]
            q = rotation.axis_angle_quat(axis, deg)
            pivot = centres[pivot_bone]

            def moved(p, q=q, pivot=pivot):
                d = rotation.rotate_vector(q, [p[i] - pivot[i] for i in range(3)])
                return [pivot[i] + d[i] for i in range(3)]

            c, e = moved(c), moved(e)
        out.append([name, parent, list(c), list(e), order, q])
    if kind == "genesis9":
        return _stick_figure([_bone(*b) for b in out], "Genesis9Person", "Genesis 9 Person")
    if kind != "genesis38":
        raise ValueError(f"unknown kind {kind!r}")
    skeleton, renamed = [], {}
    for name, parent, c, e, order, q in out:
        rest = name[2:] if name[:2] in ("l_", "r_") else None
        parent = renamed.get(parent, parent)
        if rest in G38_SPLIT:
            bend, twist = (name[0] + part for part in G38_SPLIT[rest])
            mid = [(c[i] + e[i]) / 2.0 for i in range(3)]
            skeleton.append(_bone(bend, parent, c, mid, order, q))
            skeleton.append(_bone(twist, bend, mid, e, order, q))
            renamed[name] = twist
        else:
            g38 = _g38_name(name)
            skeleton.append(_bone(g38, parent, c, e, order, q))
            renamed[name] = g38
    return _stick_figure(skeleton, "Genesis8Person", "Genesis 8 Person")


def genesis_person_package(kind="genesis9", a_pose=True):
    """(manifest, objects) with genesis_person(kind, a_pose) alone."""
    fig = genesis_person(kind, a_pose)
    manifest = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION,
                                    objects=[fig], created=CREATED)
    return manifest, {fig["id"]: fig}


MOTION_FPS = 30.0
MOTION_FRAMES = 24
MOTION_SIZE = 1.08  # the motion's skeleton against the stick person (its hips 108 cm high: hip-height ratio 1 / 1.08)
BVH_ORDER = "ZXY"  # the rotation channels as written (Zrotation Xrotation Yrotation, as Mixamo's and CMU's files)
_MIXAMO_MIDDLE = (("Hips", None, "hip"), ("Spine", "Hips", "spine1"), ("Spine1", "Spine", "spine2"),
                  ("Spine2", "Spine1", "spine3"), ("Neck", "Spine2", "neck1"), ("Head", "Neck", "head"))
_MIXAMO_SIDE = (("Shoulder", "Spine2", "shoulder"), ("Arm", "Shoulder", "upperarm"), ("ForeArm", "Arm", "forearm"),
                ("Hand", "ForeArm", "hand"), ("UpLeg", "Hips", "thigh"), ("Leg", "UpLeg", "shin"),
                ("Foot", "Leg", "foot"), ("ToeBase", "Foot", "toes"))
_MIXAMO_FINGERS = (("Thumb", "thumb"), ("Index", "index"), ("Middle", "mid"), ("Ring", "ring"), ("Pinky", "pinky"))


def mixamo_skeleton(prefix="mixamorig:", size=MOTION_SIZE):
    """A Mixamo-named skeleton in a T pose, the stick person's (T pose, 172 cm) scaled by `size`: [{name, parent,
    offset (cm from the parent's joint; the root's from the origin), end (an End Site's offset, or None)}], parents
    first. Its joints sit at the stick person's bone centres (Mixamo's three spine joints at spine1-3), the fingers' and
    the head's and toes' ends at their last bones' ends."""
    person = {b[0]: b for b in _person_bones()}
    joints = []
    for name, parent, bone in _MIXAMO_MIDDLE:
        joints.append((name, parent, person[bone][2], person[bone][3] if name == "Head" else None))
    for side, p in (("Left", "l_"), ("Right", "r_")):
        for name, parent, bone in _MIXAMO_SIDE:
            parent = parent if parent in ("Spine2", "Hips") else side + parent
            joints.append((side + name, parent, person[p + bone][2], person[p + bone][3] if name == "ToeBase"
                           else None))
        for finger, bone in _MIXAMO_FINGERS:
            for j in (1, 2, 3):
                b = person[f"{p}{bone}{j}"]
                joints.append((f"{side}Hand{finger}{j}", f"{side}Hand{finger}{j - 1}" if j > 1 else side + "Hand",
                               b[2], b[3] if j == 3 else None))
    at = {name: [size * v for v in c] for name, _parent, c, _end in joints}
    out = []
    for name, parent, _centre, end in joints:
        origin = at[parent] if parent else [0.0, 0.0, 0.0]
        out.append({"name": prefix + name, "parent": prefix + parent if parent else None,
                    "offset": [at[name][i] - origin[i] for i in range(3)],
                    "end": [size * end[i] - at[name][i] for i in range(3)] if end else None})
    return out


def random_motion(skeleton, rng, frames=MOTION_FRAMES, amplitude=35.0, walk=40.0):
    """Smooth random motion for `skeleton` (mixamo_skeleton): per frame {"root": the root joint's position (cm),
    "rotations": joint -> rotation channels [x, y, z] (degrees)}. Each channel is a sum of two sines of up to
    `amplitude` degrees (the root: up to 30 degrees); the root sways, bobs and walks `walk` cm forward (+Z)."""
    waves = {}
    for j in skeleton:
        a = 30.0 if j["parent"] is None else amplitude
        waves[j["name"]] = [[(rng.uniform(-a, a), rng.uniform(0.5, 2.0), rng.uniform(0.0, 2 * math.pi))
                             for _ in range(2)] for _axis in range(3)]
    root = skeleton[0]
    sway = [(rng.uniform(5.0, 15.0), rng.uniform(0.0, 2 * math.pi)) for _ in range(2)]
    out = []
    for f in range(frames):
        t = f / max(frames - 1, 1)
        rot = {name: [sum(a * 0.5 * math.sin(2 * math.pi * k * t + ph) for a, k, ph in axis) for axis in w]
               for name, w in waves.items()}
        pos = [root["offset"][0] + sway[0][0] * math.sin(2 * math.pi * t + sway[0][1]),
               root["offset"][1] + 0.3 * sway[1][0] * math.sin(4 * math.pi * t + sway[1][1]),
               root["offset"][2] + walk * t]
        out.append({"root": pos, "rotations": rot})
    return out


def bvh_text(skeleton, motion, fps=MOTION_FPS, order=BVH_ORDER):
    """A BVH file of `skeleton` (mixamo_skeleton) playing `motion` (random_motion): the root with 6 channels (its
    position absolute, as Mixamo's files have it), the other joints with 3, rotation channels in `order`."""
    children = {}
    for j in skeleton:
        children.setdefault(j["parent"], []).append(j)
    rot_channels = " ".join(f"{a}rotation" for a in order)
    lines = ["HIERARCHY"]

    def num(v):
        return f"{v:.6f}"

    def write(j, depth):
        pad = "\t" * depth
        lines.append(f"{pad}{'ROOT' if j['parent'] is None else 'JOINT'} {j['name']}")
        lines.append(pad + "{")
        lines.append(f"{pad}\tOFFSET {' '.join(num(v) for v in j['offset'])}")
        lines.append(f"{pad}\tCHANNELS 6 Xposition Yposition Zposition {rot_channels}" if j["parent"] is None
                     else f"{pad}\tCHANNELS 3 {rot_channels}")
        for c in children.get(j["name"], []):
            write(c, depth + 1)
        if j["end"] is not None:
            lines.extend([f"{pad}\tEnd Site", pad + "\t{", f"{pad}\t\tOFFSET {' '.join(num(v) for v in j['end'])}",
                          pad + "\t}"])
        lines.append(pad + "}")

    write(skeleton[0], 0)
    lines += ["MOTION", f"Frames: {len(motion)}", f"Frame Time: {1.0 / fps:.8f}"]
    order_of = {j["name"]: j for j in skeleton}
    walk = []

    def visit(j):
        walk.append(j["name"])
        for c in children.get(j["name"], []):
            visit(c)

    visit(skeleton[0])
    for fr in motion:
        values = list(fr["root"])
        for name in walk:
            r = fr["rotations"][order_of[name]["name"]]
            values += [r["XYZ".index(a)] for a in order]
        lines.append(" ".join(num(v) for v in values))
    return "\n".join(lines) + "\n"


def bvh_pose(skeleton, frame, order=BVH_ORDER):
    """What a BVH frame (random_motion) puts each joint at: joint -> (rotation, position): its rotation against the
    rest pose (a Hamilton quaternion, the file's axes: Daz's, Y up) and its joint's position (cm). A BVH joint turns
    about its own joint with axes parallel to the file's at rest; the channels apply last-written first."""
    applied = order[::-1]
    out = {}
    for j in skeleton:
        local = rotation.channel_rotation(frame["rotations"][j["name"]], applied)
        if j["parent"] is None:
            out[j["name"]] = (local, list(frame["root"]))
            continue
        pq, pp = out[j["parent"]]
        d = rotation.rotate_vector(pq, j["offset"])
        out[j["name"]] = (rotation.quat_mul(pq, local), [pp[i] + d[i] for i in range(3)])
    return out


SHELL_OFFSET_CM = 0.5


def cube_shell():
    """A geometry shell on the cube (like a make-up layer): Daz draws the cube's deformed mesh 0.5 cm out along its
    normals with the shell's own surfaces, which have the cube's material names; the Cap faces are hidden."""
    return {
        "id": "CubePaint",
        "type": "prop",
        "name": "CubePaint",
        "label": "Cube Paint",
        "parent": "CubeFigure",
        "conform_target": None,
        "shell": {"target": "CubeFigure", "offset": SHELL_OFFSET_CM, "materials": [0, None],
                  "face_groups": [True, True]},
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/CubePaint.dsf#CubePaint", "geometry_url": None,
                   "vertex_count": 0},
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": 0, "vertices": [], "faces": [], "face_groups": [], "face_group_indices": [],
            "face_materials": [], "uv_sets": [], "active_uv_set": None, "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [
            {"name": "Skin", "shader": "Iray Uber",
             "properties": {"Base Color": {"value": [0.1, 0.8, 0.2], "image": None}}},
            {"name": "Cap", "shader": "DAZ Studio Default", "properties": {}},
        ],
        "morphs": [],
    }


HAIR_POINTS = 5
HAIR_STEP_CM = 1.5


def cube_hair_strands():
    """(counts, materials, points) of the cube's hair at rest with Stretch at 0.5 (the top face at y 22.5): a 3 x 3
    grid of strands standing on the top face, two lying out of the +X side of the upper half (one rooted 0.2 cm off
    the face), each curling a little; the second material on every other strand."""
    roots = [([x, 22.5, z], [0.0, 1.0, 0.0]) for x in (-3.0, 0.0, 3.0) for z in (-3.0, 0.0, 3.0)]
    roots += [([5.0, 15.0, -2.0], [1.0, 0.0, 0.0]), ([5.2, 18.0, 2.0], [1.0, 0.0, 0.0])]
    counts, materials, points = [], [], []
    for i, (root, d) in enumerate(roots):
        counts.append(HAIR_POINTS)
        materials.append(i % 2)
        for k in range(HAIR_POINTS):
            curl = 0.1 * k * k
            points += [root[0] + HAIR_STEP_CM * k * d[0], root[1] + HAIR_STEP_CM * k * d[1], root[2] + curl]
    return counts, materials, points


def cube_hair():
    """Hair on the cube written as strands (the binary file comes from cube_hair_strands())."""
    counts, _, _ = cube_hair_strands()
    # the labels of Iray Uber on dForce hair (HairA) and of Strand-Based Hair's materials (HairB, no unit)
    line = {"Line Start Width (mm)": {"value": 0.2, "image": None},
            "Line End Width (mm)": {"value": 0.05, "image": None}}
    line_b = {"Line Start Width": {"value": 0.3, "image": None}, "Line End Width": {"value": 0.1, "image": None}}
    return {
        "id": "CubeHair",
        "type": "prop",
        "name": "CubeHair",
        "label": "Cube Hair",
        "parent": "CubeFigure",
        "conform_target": None,
        "strands": {"file": "strands/CubeHair.bin", "strand_count": len(counts), "point_count": sum(counts),
                    "surface": "CubeFigure"},
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/CubeHair.dsf#CubeHair", "geometry_url": None,
                   "vertex_count": 0},
        "world_matrix": _identity(),
        "mesh": {
            "vertex_count": 0, "vertices": [], "faces": [], "face_groups": [], "face_group_indices": [],
            "face_materials": [], "uv_sets": [], "active_uv_set": None, "subd_viewport_level": 0,
            "subd_render_level": 0,
        },
        "materials": [
            {"name": "HairA", "shader": "Iray Uber",
             "properties": dict(line, **{"Base Color": {"value": [0.3, 0.15, 0.05], "image": None}})},
            {"name": "HairB", "shader": "Iray Uber",
             "properties": dict(line_b, **{"Base Color": {"value": [0.6, 0.5, 0.3], "image": None}})},
        ],
        "morphs": [],
    }


def write_cube_hair(folder, objects):
    """Writes the strand file of `objects["CubeHair"]` into a package folder."""
    return strands.write(folder, objects["CubeHair"]["strands"], *cube_hair_strands())


HD_LEVEL = 2
HD_BUMP_CM = 0.3


def cube_rest_with_morphs(fig=None):
    """The cube figure's rest vertices with every shape morph at its value (Stretch 0.5: the top at y 22.5)."""
    fig = fig or cube_figure()
    rest = [list(v) for v in fig["mesh"]["vertices"]]
    for mo in fig["morphs"]:
        if mo["kind"] == "shape":
            for i, dx, dy, dz in mo["deltas"]:
                rest[i][0] += dx * mo["value"]
                rest[i][1] += dy * mo["value"]
                rest[i][2] += dz * mo["value"]
    return rest


def cube_hd_points(level=HD_LEVEL):
    """Flat points (Daz order, subd.grid) of the cube figure's HD shape: every grid point on its base face (bilinear,
    with the shape morphs at their values), and inside the top face a bump of up to HD_BUMP_CM along +Y, the "HD
    detail". Not a Catmull-Clark surface: importers must carry any shape, so the points are easy to check."""
    fig = cube_figure()
    m = fig["mesh"]
    rest = cube_rest_with_morphs(fig)
    s, table, count = subd.grid(m["faces"], m["vertex_count"], level)
    w = s + 1
    pts = [0.0] * (3 * count)
    for fi, f in enumerate(m["faces"]):
        p = [rest[k] for k in f]
        top = all(abs(c[1] - 22.5) < 1e-9 for c in p)
        for y in range(w):
            for x in range(w):
                u, v = x / s, y / s
                pos = [(1 - u) * (1 - v) * p[0][c] + u * (1 - v) * p[1][c] + u * v * p[2][c] + (1 - u) * v * p[3][c]
                       for c in range(3)]
                if top and 0 < x < s and 0 < y < s:
                    pos[1] += HD_BUMP_CM * math.sin(math.pi * u) * math.sin(math.pi * v)
                i = table[(fi * w + y) * w + x]
                pts[3 * i:3 * i + 3] = pos
    return pts


def write_cube_hd(folder, objects):
    """Writes the HD file of `objects["CubeFigure"]` into a package folder."""
    return hd.write(folder, objects["CubeFigure"]["hd"], cube_hd_points(objects["CubeFigure"]["hd"]["level"]))


def cube_figure_package(graft=False, shell=False, hair=False, hd_level=0, sliders=False, animated=False, shirt=False,
                        constant=False, limits=False):
    """(manifest, objects) for a daz_to_blender package with the cube figure and the hat prop (and the cap graft,
    the paint shell, the hair: write its strand file with write_cube_hair(); an HD shape of the figure at hd_level:
    write its file with write_cube_hd(); the sliders of `cube_controls`; the animation of `add_cube_animation`, which
    needs the sliders; the shirt of `cube_shirt`; lower's constant formula of `add_constant_offset`; the limits of
    `add_rotation_limits`)."""
    fig = cube_figure(sliders)
    if constant:
        add_constant_offset(fig)
    if limits:
        add_rotation_limits(fig)
    if hd_level:
        fig["hd"] = {"file": hd.file_name(fig["id"]), "level": hd_level,
                     "vertex_count": hd.vertex_count(fig["mesh"], hd_level)}
    objects = [fig, box_prop()] + ([cube_cap_graft(sliders)] if graft else []) + ([cube_shell()] if shell else [])
    objects += ([cube_hair()] if hair else []) + ([cube_shirt()] if shirt else [])
    manifest = package.new_manifest(
        "daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION, objects=objects, created=CREATED
    )
    objects = {o["id"]: o for o in objects}
    if animated:
        add_cube_animation(manifest, objects)
    return manifest, objects


# the cube figure's animation (plan item 10.1, format/SPEC.md "Animation"): ANIM_FRAMES frames at ANIM_FPS, the rest
# of the package read at ANIM_CURRENT
ANIM_FPS = 30.0
ANIM_START = 0
ANIM_FRAMES = 13
ANIM_CURRENT = 6


def _anim_t(f):
    """-1 at the first frame, 0 at ANIM_CURRENT (the package's pose), 1 at the last."""
    return (f - ANIM_CURRENT) / float(ANIM_CURRENT - ANIM_START)


def _turn_y(degrees, move):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return [[c, 0.0, s, move[0]], [0.0, 1.0, 0.0, move[1]], [-s, 0.0, c, move[2]], [0.0, 0.0, 0.0, 1.0]]


def cube_frame(f):
    """What Daz shows of the animated cube figure (with sliders) at frame f, a dict: "world" the figure's world
    matrix (moves along X and turns about Y), "pose" BonePose records without world_matrix (lower turns about Y,
    moves along X and grows by general_scale; upper bends on all three axes; tip stretches along Y; the sliders add
    their parts), "own" the sliders' own values (Smile reaches its clamp), "stretch" the Stretch morph, "values" the
    control values, "centers" the joint centres the sliders move, "hat" the hat's world matrix (bobs above the
    figure)."""
    t = _anim_t(f)
    own = {"CubeFigure:Smile": SMILE + 0.5 * t, "CubeFigure:Happy": HAPPY + 0.25 * t}
    upper_x = UPPER_X + 30.0 * t
    values = cube_slider_values(own, upper_x)
    skeleton = cube_figure()["skeleton"]
    channels = {
        "lower": ([0.0, 15.0 * t, 0.0], [3.0 * t, 0.0, 0.0], [1.0, 1.0, 1.0], 1.0 + 0.1 * t),
        "upper": ([upper_x, 10.0 * t, 5.0 * t + values["upper:ZRotate"]], [0.0, 0.0, 0.0], [1.0, 1.0, 1.0], 1.0),
        "tip": ([values["tip:XRotate"], 0.0, 0.0], [0.0, values["tip:YTranslate"], 0.0], [1.0, 1.0 + 0.25 * t, 1.0],
                1.0),
    }
    bone_poses = [{"bone": b["name"], "rotation": channels[b["name"]][0], "translation": channels[b["name"]][1],
                   "scale": channels[b["name"]][2], "general_scale": channels[b["name"]][3]} for b in skeleton]
    pivots = cube_figure(sliders=True)["driven_pivots"]
    world = _turn_y(20.0 * t, [10.0 * t, 0.0, 0.0])
    return {"world": world, "pose": bone_poses, "own": own, "stretch": 0.5 + 0.5 * t, "values": values,
            "centers": pose.current_centers(skeleton, pivots, values),
            "hat": pose.mat_mul(world, pose.translation([0.0, 2.0 * t * t, 0.0]))}


def add_cube_animation(manifest, objects):
    """Adds the animation of `cube_frame` to a package of cube_figure_package(sliders=True): the manifest's timeline,
    the figure's channels and world matrices, the hat's world matrices; the paint shell and the hair, if there, move
    with the figure (the cap graft follows the figure and has none)."""
    fig = objects["CubeFigure"]
    if not any(c["slider"] for c in fig["controls"]):
        raise ValueError("the cube figure's animation needs its sliders")
    manifest["timeline"] = {"fps": ANIM_FPS, "start_frame": ANIM_START, "frame_count": ANIM_FRAMES,
                            "current_frame": ANIM_CURRENT}
    static = animation.pose_properties(fig["pose"])
    static.update({("control", c["id"]): c["value"] for c in fig["controls"] if c["slider"]})
    static.update({("morph", m["name"]): m["value"] for m in fig["morphs"] if m["kind"] == "shape"})
    frames = [cube_frame(f) for f in range(ANIM_START, ANIM_START + ANIM_FRAMES)]
    per_frame = []
    for fr in frames:
        d = animation.pose_properties(fr["pose"])
        d.update({("control", k): v for k, v in fr["own"].items()})
        d[("morph", "Stretch")] = fr["stretch"]
        per_frame.append(d)
    fig["animation"] = {"world_matrices": [fr["world"] for fr in frames],
                        "channels": animation.to_channels(static, per_frame)}
    objects["Hat"]["animation"] = {"world_matrices": [fr["hat"] for fr in frames], "channels": []}
    for oid in ("CubePaint", "CubeHair"):
        if oid in objects:
            objects[oid]["animation"] = {"world_matrices": [fr["world"] for fr in frames], "channels": []}
    return manifest, objects


# ----------------------------------------------- pose updates (plan item 14.2, format/SPEC.md "Pose updates")

def cube_posed_package(f, shirt=True, tip_twist=0.0):
    """cube_figure_package(sliders=True, shirt=shirt) with the cube figure as `cube_frame(f)` shows it: its pose,
    world matrix and sliders' own values (the Stretch morph as exported), the shirt following it. `tip_twist`: the
    user's own part (degrees) of tip's X rotation, which tip:XRotate drives (Daz adds what the control gives to it)."""
    manifest, objects = cube_figure_package(sliders=True, shirt=shirt)
    fig = objects["CubeFigure"]
    fr = cube_frame(f)
    next(p for p in fr["pose"] if p["bone"] == "tip")["rotation"][0] += tip_twist
    next(c for c in fig["controls"] if c["id"] == "tip:XRotate")["value"] = float(tip_twist)
    world = pose.world_matrices(fig["skeleton"], fr["pose"], fr["world"], fr["centers"])
    for p in fr["pose"]:
        p["world_matrix"] = [list(r) for r in world[p["bone"]]]
    fig["pose"], fig["world_matrix"] = fr["pose"], [list(r) for r in fr["world"]]
    for c in fig["controls"]:
        if c["slider"]:
            c["value"] = fr["own"][c["id"]]
    if shirt:
        objects["CubeShirt"] = cube_shirt(fig)
    return manifest, objects


def pose_update_package(manifest, objects):
    """(manifest, objects): the figures of a daz_to_blender package as pose updates of themselves: no geometry,
    materials, morphs or skin weights, a figure without a conform_target naming itself in update_of (fitted_to_of);
    props, geografts, shells, strands and figures fitted to something left out lose their place, and the animation
    keeps no morph channels."""
    keep = {oid: o for oid, o in objects.items()
            if o["type"] == "figure" and not o.get("graft") and not o.get("fitted_to") and not o.get("strands")}
    keep = {oid: o for oid, o in keep.items() if o["conform_target"] is None or o["conform_target"] in keep}
    out = []
    for o in keep.values():
        u = copy.deepcopy(o)
        for k in ("hd", "cache", "fitted_to", "shell", "strands"):
            u.pop(k, None)
        u.update(update="pose", update_of=fitted_to_of(o) if o["conform_target"] is None else None, parent=None,
                 graft=None, mesh={"vertex_count": 0, "vertices": [], "faces": [], "face_groups": [],
                                   "face_group_indices": [], "face_materials": [], "uv_sets": [],
                                   "active_uv_set": None, "subd_viewport_level": 0, "subd_render_level": 0},
                 materials=[], morphs=[], skin={"method": o["skin"]["method"], "weights": {}})
        u["source"] = dict(o["source"], vertex_count=0)
        if u.get("animation"):
            u["animation"]["channels"] = [c for c in u["animation"]["channels"] if "morph" not in c]
        out.append(u)
    m = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION, objects=out,
                             created=CREATED)
    if manifest.get("timeline") is not None and any(u.get("animation") for u in out):
        m["timeline"] = dict(manifest["timeline"])
    return m, {u["id"]: u for u in out}


# ----------------------------------------------- slider updates (plan item 14.3, format/SPEC.md "Slider updates")

EXPRESSIONS, FACE = TESTS + "/Expressions", TESTS + "/Face"  # the groups of the cube figure's sliders Happy, Smile
ZERO_OWN = {"CubeFigure:Happy": 0.0, "CubeFigure:Smile": 0.0}


def cube_slider_family(own=None):
    """{id: record} of the cube figure with every slider (own values `own`, all 0 when None) and the shirt fitted to
    it, which follows its Grin: what a whole export with both slider groups carries."""
    fig = cube_figure(sliders=True, own=ZERO_OWN if own is None else own)
    shirt = cube_shirt(fig, grin=True)
    return {fig["id"]: fig, shirt["id"]: shirt}


def _bone_rotations(objects):
    rot = {}
    for o in objects.values():
        if o["conform_target"] is None:
            rot.update({p["bone"]: p["rotation"] for p in o["pose"]})
    return rot


def slider_split(objects, groups):
    """`objects` (figure records with every slider, as cube_slider_family gives them) as Daz exports them when only the
    sliders in `groups` (Control.group values) are chosen (dbb_export.js exportControls): the other sliders, and the
    controls that then read neither a bone nor a slider, become constants at their values; the morphs, channels and
    centres those drive are left out (they must be at 0: Daz would build them into the rest shape and the pose, which
    this does not redo; ValueError otherwise), and so are a fitted figure's morphs that follow a morph left out; a
    morph is an expression when its control reads a slider, else a corrective; only the controls what is left reads
    stay."""
    out = copy.deepcopy(objects)
    rot = _bone_rotations(out)
    kinds, dropped = {}, set()  # the roots' morph kinds (a follower's follows), the morph names left out
    for o in sorted(out.values(), key=lambda r: r["conform_target"] is not None):  # roots first
        controls = {c["id"]: c for c in o["controls"]}
        values = formula.evaluate(controls, lambda s: rot[s["bone"]]["xyz".index(s["axis"])]
                                  if s["channel"] == "rotation" else 0.0)
        for c in controls.values():
            if c["slider"] and c["group"] not in groups:
                c["slider"] = False
        memo = {}

        def flags(cid):  # (reads a bone, is or reads a slider)
            if cid not in memo:
                memo[cid] = (False, False)  # cycle guard
                bone, slider = False, controls[cid]["slider"]
                for inp in controls[cid]["inputs"]:
                    if "control" in inp["source"]:
                        b, s = flags(inp["source"]["control"])
                        bone, slider = bone or b, slider or s
                    else:
                        bone = True
                memo[cid] = (bone, slider)
            return memo[cid]

        const = {cid for cid in controls if not any(flags(cid))}
        for cid in const:
            controls[cid].update(value=float(values[cid]), clamped=False, inputs=[])
        centers = {b["name"]: b["center"] for b in o["skeleton"]}
        for key in ("driven_channels", "offset_channels", "driven_pivots"):
            for d in o[key]:
                if d["control"] in const:
                    want = centers[d["bone"]]["xyz".index(d["axis"])] if key == "driven_pivots" else 0.0
                    if abs(values[d["control"]] - want) > 1e-9:
                        raise ValueError(f"{d['control']} is {values[d['control']]}: Daz would build it into the pose")
            o[key] = [d for d in o[key] if d["control"] not in const]
        morphs = []
        for m in o["morphs"]:
            if m["control"] is None:
                if m["kind"] != "shape" and m["name"] in dropped:
                    continue
                m["kind"] = kinds.get(m["name"], m["kind"]) if m["kind"] != "shape" else "shape"
            elif m["control"] in const:
                if abs(values[m["control"]]) > 1e-9:
                    raise ValueError(f"{m['name']} is at {values[m['control']]}: Daz would build it into the rest shape")
                dropped.add(m["name"])
                continue
            else:
                m["kind"] = "expression" if flags(m["control"])[1] else "corrective"
                if o["conform_target"] is None:
                    kinds[m["name"]] = m["kind"]
            morphs.append(m)
        o["morphs"] = morphs
        roots = [m["control"] for m in morphs if m["control"]]
        roots += [d["control"] for k in ("driven_channels", "offset_channels", "driven_pivots") for d in o[k]]
        if o["conform_target"] is None:
            roots += [cid for cid, c in controls.items() if c["slider"]]
        keep = set()

        def reach(cid):
            if cid in keep:
                return
            keep.add(cid)
            for inp in controls[cid]["inputs"]:
                if "control" in inp["source"]:
                    reach(inp["source"]["control"])

        for cid in roots:
            reach(cid)
        o["controls"] = [c for c in o["controls"] if c["id"] in keep]
    return out


def whole_package(objects):
    """(manifest, objects) of a daz_to_blender package with the records `objects`."""
    m = package.new_manifest("daz_to_blender", "DAZ Studio", "6.26.2026.30901", PLUGIN_VERSION,
                             objects=list(objects.values()), created=CREATED)
    return m, {o["id"]: o for o in objects.values()}


def slider_update_package(objects, groups):
    """(manifest, objects): the slider update Daz sends to add the sliders of `groups` to figures imported without them
    (format/SPEC.md "Slider updates"): slider_split's records with their expression morphs only (a fitted figure's
    following ones included), no vertices, materials or skin weights, `source.vertex_count` the mesh's; the figure
    names itself in update_of (its rest shape with every slider at 0, each vertex a sample)."""
    split = slider_split(objects, groups)
    out = []
    for o in split.values():
        u = copy.deepcopy(o)
        for k in ("hd", "cache", "fitted_to", "shell", "strands", "animation"):
            u.pop(k, None)
        u.update(update="sliders", update_of=fitted_to_of(objects[o["id"]]) if o["conform_target"] is None else None,
                 parent=None, graft=None, mesh={"vertex_count": 0, "vertices": [], "faces": [], "face_groups": [],
                                                "face_group_indices": [], "face_materials": [], "uv_sets": [],
                                                "active_uv_set": None, "subd_viewport_level": 0,
                                                "subd_render_level": 0},
                 materials=[], morphs=[m for m in o["morphs"] if m["kind"] == "expression"],
                 skin={"method": o["skin"]["method"], "weights": {}})
        out.append(u)
    return whole_package({u["id"]: u for u in out})


# ----------------------------------------------- shape sliders (plan item 21.1, format/SPEC.md "Sliders")

SHAPE_PEOPLE, SHAPE_PROPORTIONS = "/Actor/People/Tests", "/Actor/Proportions/Tests"
TALL, HEAD_SIZE, SIZE = "ShapeFigure:Tall", "ShapeFigure:HeadSize", "ShapeFigure:Size"
SHAPE_OWN = {TALL: 0.4, HEAD_SIZE: 0.2, SIZE: 0.5}  # the shape sliders' own values when sent
# rings of 4 vertices (half width, base height at Tall 0), their bones, and how far Tall raises them (cm per unit)
SHAPE_RINGS = [(4.0, 0.0, {"hip": 1.0}, 0.0), (4.0, 10.0, {"hip": 1.0}, 0.0),
               (4.0, 20.0, {"hip": 0.5, "spine": 0.5}, 2.0), (4.0, 30.0, {"spine": 0.5, "head": 0.5}, 4.0),
               (3.0, 34.0, {"head": 0.5, "jaw": 0.5}, 4.0), (2.0, 36.0, {"eye": 1.0}, 4.0),
               (3.0, 38.0, {"head": 1.0}, 4.0)]
# bones: (name, parent, centre at Tall 0, end at Tall 0, how far Tall raises the centre, the end (cm per unit),
# inherits scale, orientation, rotation order)
SHAPE_BONES = [
    ("hip", None, (0.0, 10.0, 0.0), (0.0, 20.0, 0.0), 0.0, 2.0, True, None, "YZX"),
    ("spine", "hip", (0.0, 20.0, 0.0), (0.0, 30.0, 0.0), 2.0, 4.0, False, None, "YZX"),
    ("head", "spine", (0.0, 30.0, 0.0), (0.0, 38.0, 0.0), 4.0, 4.0, False, None, "YZX"),
    ("jaw", "head", (0.0, 33.0, 2.0), (0.0, 33.0, 6.0), 4.0, 4.0, False, ("X", 20.0), "XYZ"),
    ("eye", "head", (2.0, 36.0, 3.0), (2.0, 36.0, 5.0), 4.0, 4.0, False, None, "XYZ"),
]
HIP_Y_PER_TALL = 2.0  # the hip's Y translation, cm per Tall (as Genesis 9's LegsLength moves the hip)
HEAD_SCALE_PER_SIZE, JAW_SCALE_PER_SIZE = 0.5, 0.25  # general scales: 1 + this * HeadSize (eye: none, under head)
FIGURE_SCALE_PER_SIZE = -0.125  # the figure's general scale: 1 + this * Size
BEND_FIX_PER_DEGREE = 1.0 / 45.0  # BendFixTall = spine's X rotation / 45 * Tall: a corrective gated by a shape
# the eye turns 3 degrees about Y at rest, a constant offset channel (as Genesis 9's eyes); LookTall = the eye's Y
# rotation as shown / 30 * Tall, so its base reads that turn (as Genesis 9's BaseAnime_facs_cbs_EyeLookOutRight)
EYE_TURN, LOOK_PER_DEGREE = 3.0, 1.0 / 30.0
LOOK_DELTAS = [[24 + k, 2.0, 0.0, 0.0] for k in range(4)]  # the head's ring
# the user's pose: rotations by bone, the hip's own translation
SHAPE_USER = {"rotation": {"hip": [0.0, 10.0, 0.0], "spine": [15.0, 0.0, 5.0], "head": [-10.0, 20.0, 0.0],
                           "jaw": [12.0, 0.0, 0.0], "eye": [0.0, 0.0, 8.0]}, "hip": [0.5, 0.0, 0.0]}


def random_shape(rng):
    """Random values in [-1, 1] for the three shape sliders (drawn TALL, HEAD_SIZE, SIZE)."""
    return {TALL: rng.uniform(-1.0, 1.0), HEAD_SIZE: rng.uniform(-1.0, 1.0), SIZE: rng.uniform(-1.0, 1.0)}


def random_shape_pose(rng, amplitude=35.0):
    """A random pose as SHAPE_USER has it: each of its bones turned by up to `amplitude` degrees about each axis, the
    hip moved by up to 3 cm."""
    return {"rotation": {b: [rng.uniform(-amplitude, amplitude) for _ in range(3)]
                         for b in ("hip", "spine", "head", "jaw", "eye")},
            "hip": [rng.uniform(-3.0, 3.0) for _ in range(3)]}


def _shape_object_matrix(scale):
    """The shape figure's world matrix: moved and turned 30 degrees about Y, scaled by its general scale `scale`
    about its origin."""
    r = axes.quat_to_matrix([math.cos(math.radians(15.0)), 0.0, math.sin(math.radians(15.0)), 0.0])
    s = [[scale, 0.0, 0.0, 0.0], [0.0, scale, 0.0, 0.0], [0.0, 0.0, scale, 0.0], [0.0, 0.0, 0.0, 1.0]]
    return pose.mat_mul(pose.mat_mul(_translate([3.0, 0.0, -2.0]), r), s)


def shape_controls(own=None):
    """Controls of the shape figure: the shape sliders Tall, HeadSize and Size at their own values `own` (id -> value;
    SHAPE_OWN when None); the expression morph TallShape (= Tall); centres and ends that Tall moves; the hip's Y offset;
    the general scales of head, jaw and the figure; BendFixTall, spine's X rotation times Tall; the eye's constant Y
    turn and LookTall, which reads it."""
    own = dict(SHAPE_OWN, **(own or {}))
    spine_x = {"bone": "spine", "channel": "rotation", "axis": "x"}
    eye_y = {"bone": "eye", "channel": "rotation", "axis": "y"}
    out = [
        dict(_ctl(TALL, "Tall", own[TALL], -1.0, 1.0, True, group=SHAPE_PEOPLE, slider=True), shape=True),
        dict(_ctl(HEAD_SIZE, "Head Size", own[HEAD_SIZE], -1.0, 1.0, True, group=SHAPE_PROPORTIONS, slider=True),
             shape=True),
        dict(_ctl(SIZE, "Size", own[SIZE], -1.0, 1.0, True, group=SHAPE_PROPORTIONS, slider=True), shape=True),
        _ctl("TallShape:Value", "Tall Shape", 0.0, 0.0, 1.0, False, [_add(TALL, 1.0)], "/Morphs/Tests"),
        _ctl("BendFixTall:Value", "Bend Fix Tall", 0.0, -10.0, 10.0, False, [
            {"op": "add", "source": spine_x, "scalar": BEND_FIX_PER_DEGREE, "addend": 0.0},
            {"op": "multiply", "source": {"control": TALL}, "scalar": 1.0, "addend": 0.0}], TESTS),
        _ctl("hip:YTranslate", "Y Translate", 0.0, -100.0, 100.0, False, [_add(TALL, HIP_Y_PER_TALL)],
             "/General/Transforms/Translation"),
        _ctl("head:Scale", "Scale", 1.0, 0.0, 10.0, False, [_add(HEAD_SIZE, HEAD_SCALE_PER_SIZE)],
             "/General/Transforms/Scale"),
        _ctl("jaw:Scale", "Scale", 1.0, 0.0, 10.0, False, [_add(HEAD_SIZE, JAW_SCALE_PER_SIZE)],
             "/General/Transforms/Scale"),
        _ctl("ShapeFigure:Scale", "Scale", 1.0, 0.0, 10.0, False, [_add(SIZE, FIGURE_SCALE_PER_SIZE)],
             "/General/Transforms/Scale"),
        _ctl("eye:YRotate", "Y Rotate", EYE_TURN, -180.0, 180.0, False, [], "/General/Transforms/Rotation"),
        _ctl("LookTall:Value", "Look Tall", 0.0, -10.0, 10.0, False, [
            {"op": "add", "source": eye_y, "scalar": LOOK_PER_DEGREE, "addend": 0.0},
            {"op": "multiply", "source": {"control": TALL}, "scalar": 1.0, "addend": 0.0}], TESTS),
    ]
    for name, _, c, e, c_per, e_per, *_ in SHAPE_BONES:
        if c_per:
            out.append(_ctl(f"{name}:YOrigin", "Center Point Y", c[1], -1000.0, 1000.0, False, [_add(TALL, c_per)],
                            "/Joint Editor/Center Point"))
        out.append(_ctl(f"{name}:YEnd", "End Point Y", e[1], -1000.0, 1000.0, False, [_add(TALL, e_per)],
                        "/Joint Editor/End Point"))
    return out


def shape_values(own=None, user=None, controls=None):
    """Control id -> value of the shape figure for the shape sliders' own values `own` and the user's pose `user`
    (SHAPE_USER when None): bone sources read the rotations as Daz shows them, the eye's constant turn added."""
    user = user or SHAPE_USER
    controls = {c["id"]: c for c in (controls or shape_controls())}
    own = dict(SHAPE_OWN, **(own or {}))
    turn = formula.evaluate(controls, lambda _s: 0.0, own, roots=["eye:YRotate"])["eye:YRotate"] \
        if "eye:YRotate" in controls else 0.0

    def read(s):
        k = "xyz".index(s["axis"])
        return user["rotation"][s["bone"]][k] + (turn if (s["bone"], s["axis"]) == ("eye", "y") else 0.0)

    return formula.evaluate(controls, read, own)


def shape_daz_pose(fig, own=None, user=None):
    """(BonePose dicts without world matrices, centres moved by the shape, object matrix, control values): what Daz
    shows of the shape figure record `fig` once its shape sliders have the own values `own` and the user posed `user`
    (format/SPEC.md "Sliders": offsets added, general scales from their controls, centres from their controls)."""
    user = user or SHAPE_USER
    values = shape_values(own, user, fig["controls"])
    scales = {s["bone"]: values[s["control"]] for s in fig.get("scale_channels", [])}
    shown = []
    for b in fig["skeleton"]:
        tr = list(user["hip"]) if b["name"] == "hip" else [0.0, 0.0, 0.0]
        rot = list(user["rotation"][b["name"]])
        for d in fig["offset_channels"]:
            if d["bone"] == b["name"]:
                (tr if d["channel"] == "translation" else rot)["xyz".index(d["axis"])] += values[d["control"]]
        shown.append({"bone": b["name"], "rotation": rot, "translation": tr,
                      "scale": [1.0, 1.0, 1.0], "general_scale": scales.get(b["name"], 1.0)})
    centers = pose.current_centers(fig["skeleton"], fig["driven_pivots"], values)
    return shown, centers, _shape_object_matrix(scales.get(None, 1.0)), values


def shape_daz_world(objects, own=None, user=None):
    """(bone name -> world matrix, control values of the shape figure): what Daz shows of the bones of the shape figure
    and of the bones its fitted figures (`objects`) have of their own (the mouth's tongue: posed by `user` where it
    names them, its general scale from its own figure's scale channel and controls), for the own values `own`."""
    user = user or SHAPE_USER
    fig = objects["ShapeFigure"]
    shown, centers, obj, values = shape_daz_pose(fig, own, user)
    skeleton, have = list(fig["skeleton"]), {b["name"] for b in fig["skeleton"]}
    for oid, o in objects.items():
        extra = [b for b in o["skeleton"] if b["name"] not in have] if oid != fig["id"] else []
        if not extra:
            continue
        own_values = formula.evaluate({c["id"]: c for c in o["controls"]}, lambda _s: 0.0,
                                      dict(SHAPE_OWN, **(own or {})))
        scales = {s["bone"]: own_values[s["control"]] for s in o.get("scale_channels", [])}
        for b in extra:
            skeleton.append(b)
            have.add(b["name"])
            shown.append({"bone": b["name"], "rotation": list(user["rotation"].get(b["name"], [0.0, 0.0, 0.0])),
                          "translation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0],
                          "general_scale": scales.get(b["name"], 1.0)})
    return pose.world_matrices(skeleton, shown, obj, centers), values


def shape_daz_vertices(objects, own=None, user=None):
    """Object id -> what Daz shows (cm, world space) of the shape figure and its fitted figures (`objects`, as
    shape_figure_package gives them) for the shape sliders' own values `own` and the user's pose `user`: each rest
    shape with its expression morphs at their control's value less `base` (a follower's from its figure's), moved by
    linear blend skinning with the world matrices of pose.py (`shape_daz_world`). Also the world matrices by bone."""
    fig = objects["ShapeFigure"]
    world, values = shape_daz_world(objects, own, user)
    controls = {m["name"]: m["control"] for m in fig["morphs"] if m["control"]}
    out = {}
    for oid, o in objects.items():
        verts = [list(v) for v in o["mesh"]["vertices"]]
        for m in o["morphs"]:
            v = values[m["control"] or controls[m["name"]]] - m.get("base", 0.0)
            for i, dx, dy, dz in m["deltas"]:
                verts[i] = [verts[i][0] + v * dx, verts[i][1] + v * dy, verts[i][2] + v * dz]
        posed = [[0.0, 0.0, 0.0] for _ in verts]
        for bone, entries in o["skin"]["weights"].items():
            for i, w in entries:
                q = axes.transform_point(world[bone], verts[i])
                posed[i] = [posed[i][k] + w * q[k] for k in range(3)]
        out[oid] = posed
    return out, world


def _ring_mesh(rings, scale=1.0):
    verts, weights = [], {}
    for r, (h, y, bones, _) in enumerate(rings):
        for k, (x, z) in enumerate(((-h, -h), (h, -h), (h, h), (-h, h))):
            verts.append([x * scale, y, z * scale])
            for b, w in bones.items():
                weights.setdefault(b, []).append([4 * r + k, w])
    faces = [[4 * r + k, 4 * r + (k + 1) % 4, 4 * r + 4 + (k + 1) % 4, 4 * r + 4 + k]
             for r in range(len(rings) - 1) for k in range(4)]
    return verts, faces, weights


def _shape_mesh(verts, faces, name):
    return {"vertex_count": len(verts), "vertices": verts, "faces": faces, "face_groups": [name],
            "face_group_indices": [0] * len(faces), "face_materials": [0] * len(faces),
            "uv_sets": [_uv_set("Default", faces)], "active_uv_set": "Default", "subd_viewport_level": 0,
            "subd_render_level": 0}


def shape_figure(own=None, user=None):
    """The shape figure (plan item 21.1 acceptance 1) as Daz exports it with its shape sliders at the own values `own`
    (SHAPE_OWN when None) and posed `user` (SHAPE_USER when None): a column of rings with bones hip (inherits scale),
    spine, head, jaw (turned 20 degrees about X) and eye (none of them inherit scale). Tall raises the rings (the
    expression morph TallShape, in the rest shape at its value: `base`), the centres and ends, and the hip (an offset);
    HeadSize scales head and jaw (the eye keeps its scale under the head); Size scales the figure; BendFixTall is a
    corrective gated by Tall; the eye turns EYE_TURN degrees about Y (a constant offset channel) and LookTall reads that
    turn, in the rest shape at its value there (`base`). The rest shape and the skeleton are at `own` (format/SPEC.md
    "Sliders")."""
    own = dict(SHAPE_OWN, **(own or {}))
    user = user or SHAPE_USER
    tall = own[TALL]
    look = EYE_TURN * LOOK_PER_DEGREE * tall  # LookTall at the rest pose, where the eye shows its turn
    rings = SHAPE_RINGS
    base_verts, faces, weights = _ring_mesh(rings)
    raise_by = [r[3] for r in rings]
    tall_deltas = [[4 * r + k, 0.0, raise_by[r], 0.0] for r in range(len(rings)) if raise_by[r] for k in range(4)]
    verts = [[v[0], v[1] + tall * raise_by[i // 4], v[2]] for i, v in enumerate(base_verts)]
    for i, dx, dy, dz in LOOK_DELTAS:
        verts[i] = [verts[i][0] + look * dx, verts[i][1] + look * dy, verts[i][2] + look * dz]
    skeleton = []
    for name, parent, c, e, c_per, e_per, inherits, orient, order in SHAPE_BONES:
        q = [1.0, 0.0, 0.0, 0.0]
        if orient:
            a = math.radians(orient[1]) / 2.0
            q = [math.cos(a), math.sin(a), 0.0, 0.0]
        skeleton.append({"name": name, "label": name.title(), "parent": parent,
                         "center": [c[0], c[1] + tall * c_per, c[2]], "end": [e[0], e[1] + tall * e_per, e[2]],
                         "orientation": q, "rotation_order": order, "inherits_scale": inherits})
    pivots = []
    for name, _, _, _, c_per, _, *_ in SHAPE_BONES:
        if c_per:
            pivots.append({"bone": name, "axis": "y", "control": f"{name}:YOrigin"})
        pivots.append({"bone": name, "axis": "y", "control": f"{name}:YEnd", "point": "end"})
    fig = {
        "id": "ShapeFigure", "type": "figure", "name": "ShapeFigure", "label": "Shape Figure", "parent": None,
        "conform_target": None, "graft": None,
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/ShapeFigure.dsf#ShapeFigure",
                   "geometry_url": "/data/DazBlenderBridge/Tests/ShapeFigure.dsf#ShapeFigure-1",
                   "vertex_count": len(verts)},
        "world_matrix": None,
        "node": {"center": [0.0, 0.0, 0.0], "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "XYZ"},
        "mesh": _shape_mesh(verts, faces, "Body"),
        "materials": [{"name": "Skin", "shader": "PBRSkin", "properties": {"Base Color": {"value": [0.8, 0.6, 0.5],
                                                                                         "image": None}}}],
        "skeleton": skeleton,
        "skin": {"method": "linear", "weights": weights},
        "pose": [],
        "morphs": [
            {"name": "TallShape", "label": "Tall Shape", "group": "/Morphs/Tests", "kind": "expression", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "deltas": tall_deltas, "control": "TallShape:Value",
             "base": tall},
            {"name": "BendFixTall", "label": "Bend Fix Tall", "group": TESTS, "kind": "expression", "value": 0.0,
             "min": -10.0, "max": 10.0, "source_url": None, "deltas": [[8 + k, 0.0, 0.0, 1.5] for k in range(4)],
             "control": "BendFixTall:Value"},
            {"name": "LookTall", "label": "Look Tall", "group": TESTS, "kind": "expression", "value": 0.0,
             "min": -10.0, "max": 10.0, "source_url": None, "deltas": [list(d) for d in LOOK_DELTAS],
             "control": "LookTall:Value", "base": look},
        ],
        "controls": shape_controls(own),
        "driven_channels": [],
        "offset_channels": [{"bone": "hip", "channel": "translation", "axis": "y", "control": "hip:YTranslate"},
                            {"bone": "eye", "channel": "rotation", "axis": "y", "control": "eye:YRotate"}],
        "scale_channels": [{"bone": "head", "control": "head:Scale"}, {"bone": "jaw", "control": "jaw:Scale"},
                           {"bone": None, "control": "ShapeFigure:Scale"}],
        "driven_pivots": pivots,
    }
    shown, centers, obj, _ = shape_daz_pose(fig, own, user)
    world = pose.world_matrices(skeleton, shown, obj, centers)
    fig["world_matrix"] = [list(r) for r in obj]
    fig["pose"] = [dict(p, world_matrix=[list(r) for r in world[p["bone"]]]) for p in shown]
    return fig


def shape_sleeve(fig):
    """A sleeve fitted to the shape figure record `fig`: rings 2 and 3 of it, 1.25 times as wide, on the hip, spine
    and head; it follows TallShape (with the same `base`) and BendFixTall."""
    rings = [(h * 1.25, y, bones, per) for h, y, bones, per in SHAPE_RINGS[2:4]]
    base_verts, faces, weights = _ring_mesh(rings)
    body = {m["name"]: m for m in fig["morphs"]}
    tall = body["TallShape"]["base"]
    verts = [[v[0], v[1] + tall * rings[i // 4][3], v[2]] for i, v in enumerate(base_verts)]
    names = ("hip", "spine", "head")
    return {
        "id": "ShapeSleeve", "type": "figure", "name": "ShapeSleeve", "label": "Shape Sleeve",
        "parent": "ShapeFigure", "conform_target": "ShapeFigure", "graft": None,
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/ShapeSleeve.dsf#ShapeSleeve",
                   "geometry_url": "/data/DazBlenderBridge/Tests/ShapeSleeve.dsf#ShapeSleeve-1",
                   "vertex_count": len(verts)},
        "world_matrix": [list(r) for r in fig["world_matrix"]],
        "mesh": _shape_mesh(verts, faces, "Sleeve"),
        "materials": [{"name": "Cloth", "shader": "Iray Uber", "properties": {"Base Color": {"value": [0.2, 0.5, 0.2],
                                                                                            "image": None}}}],
        "skeleton": [dict(b) for b in fig["skeleton"] if b["name"] in names],
        "skin": {"method": "linear", "weights": weights},
        "pose": [dict(p) for p in fig["pose"] if p["bone"] in names],
        "morphs": [
            {"name": "TallShape", "label": "Tall Shape", "group": "/Morphs/Tests", "kind": "expression", "value": 0.0,
             "min": 0.0, "max": 1.0, "source_url": None, "control": None, "base": tall,
             "deltas": [[4 * r + k, 0.0, rings[r][3], 0.0] for r in range(2) for k in range(4)]},
            {"name": "BendFixTall", "label": "Bend Fix Tall", "group": TESTS, "kind": "expression", "value": 0.0,
             "min": -10.0, "max": 10.0, "source_url": None, "control": None,
             "deltas": [[k, 0.0, 0.0, 1.5] for k in range(4)]},
        ],
        "controls": [], "driven_channels": [], "offset_channels": [], "driven_pivots": [],
    }


MOUTH_TONGUE = ("tongue", "jaw", (0.0, 33.0, 3.0), (0.0, 33.0, 5.5))  # the mouth's own bone: name, parent, centre, end
TONGUE_SCALE_PER_SIZE = 0.5  # its general scale: 1 + this * HeadSize, through a control of the mouth's own


def shape_mouth(fig, own=None, user=None):
    """A mouth fitted to the shape figure record `fig`, as Genesis 9 Mouth is: hip, spine, head and jaw follow the
    figure's; a bone of its own, tongue (under the jaw, not inheriting scale), with a scale channel of its own that
    reads the figure's HeadSize (copied into its controls, as Daz exports a fitted figure's sliders); a quad on the
    tongue. Its own bone divides by the jaw's scale in Blender, which only the figure's controls give."""
    name, parent, c, e = MOUTH_TONGUE
    names = ("hip", "spine", "head", "jaw")
    tongue = {"name": name, "label": "Tongue", "parent": parent, "center": list(c), "end": list(e),
              "orientation": [1.0, 0.0, 0.0, 0.0], "rotation_order": "XYZ", "inherits_scale": False}
    controls = [next(dict(x) for x in fig["controls"] if x["id"] == HEAD_SIZE),
                _ctl("tongue:Scale", "Scale", 1.0, 0.0, 10.0, False, [_add(HEAD_SIZE, TONGUE_SCALE_PER_SIZE)],
                     "/General/Transforms/Scale")]
    verts = [[x, c[1], c[2] + 1.0 + z] for x, z in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))]
    faces = [[0, 1, 2, 3]]
    mouth = {
        "id": "ShapeMouth", "type": "figure", "name": "ShapeMouth", "label": "Shape Mouth",
        "parent": "ShapeFigure", "conform_target": "ShapeFigure", "graft": None,
        "source": {"asset_url": "/data/DazBlenderBridge/Tests/ShapeMouth.dsf#ShapeMouth",
                   "geometry_url": "/data/DazBlenderBridge/Tests/ShapeMouth.dsf#ShapeMouth-1",
                   "vertex_count": len(verts)},
        "world_matrix": [list(r) for r in fig["world_matrix"]],
        "mesh": _shape_mesh(verts, faces, "Mouth"),
        "materials": [{"name": "Tongue", "shader": "PBRSkin", "properties": {"Base Color": {"value": [0.7, 0.3, 0.3],
                                                                                           "image": None}}}],
        "skeleton": [dict(b) for b in fig["skeleton"] if b["name"] in names] + [tongue],
        "skin": {"method": "linear", "weights": {name: [[i, 1.0] for i in range(len(verts))]}},
        "pose": [dict(p) for p in fig["pose"] if p["bone"] in names],
        "morphs": [], "controls": controls, "driven_channels": [], "offset_channels": [], "driven_pivots": [],
        "scale_channels": [{"bone": name, "control": "tongue:Scale"}],
    }
    world, _ = shape_daz_world({fig["id"]: fig, mouth["id"]: mouth}, own, user)
    scale = 1.0 + TONGUE_SCALE_PER_SIZE * dict(SHAPE_OWN, **(own or {}))[HEAD_SIZE]
    rot = (user or SHAPE_USER)["rotation"].get(name, [0.0, 0.0, 0.0])
    mouth["pose"].append({"bone": name, "rotation": list(rot), "translation": [0.0, 0.0, 0.0],
                          "scale": [1.0, 1.0, 1.0], "general_scale": scale,
                          "world_matrix": [list(r) for r in world[name]]})
    return mouth


def shape_figure_package(own=None, user=None):
    """(manifest, objects) of the shape figure, its sleeve and its mouth as Daz exports them with the shape sliders at
    `own`."""
    fig = shape_figure(own, user)
    return whole_package({fig["id"]: fig, "ShapeSleeve": shape_sleeve(fig), "ShapeMouth": shape_mouth(fig, own, user)})


# the stick person with shape sliders (plan item 21.2b: Ferry's Rigify rig rebuilt at a new shape, on generated data)
PERSON_ARMS, PERSON_HEIGHT, PERSON_SIZE = "StickPerson:Arms", "StickPerson:Height", "StickPerson:Size"
PERSON_SHAPE_OWN = {PERSON_ARMS: 0.3, PERSON_HEIGHT: -0.4, PERSON_SIZE: 0.5}  # their own values when sent
PERSON_ARMS_CM = 6.0  # Arms lengthens each upper arm: what hangs from it moves out by this (cm per unit)
PERSON_HEIGHT_CM = 1.5  # Height raises each torso joint by this times its place above spine1's centre (cm per unit)
PERSON_ELBOW_CM = -0.5  # and moves the elbow back by this (cm per unit): the forearm's axis then misses the wrist
PERSON_SCALE_PER_SIZE = 0.1  # the figure's general scale: 1 + this * Size
PERSON_TORSO = ("spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head")
# elbows back and knees forward at every shape (cm): Rigify's limbs find no bend in a straight limb, and one straight
# but for rounding gives them a pole that a shape's last digits turn anywhere
PERSON_BENDS = {"elbow": -2.0, "knee": 1.0}


def _person_bends():
    """[(bone, axis, cm at its centre, cm at its end)]: the bent elbows and knees of the stick person with shape
    sliders (PERSON_BENDS)."""
    out = []
    for p in ("l_", "r_"):
        out += [(p + "upperarm", "z", 0.0, PERSON_BENDS["elbow"]), (p + "forearm", "z", PERSON_BENDS["elbow"], 0.0),
                (p + "thigh", "z", 0.0, PERSON_BENDS["knee"]), (p + "shin", "z", PERSON_BENDS["knee"], 0.0)]
    return out


def _person_shape_moves():
    """{shape slider id: [(bone, axis, per unit at its centre, per unit at its end)]}: Arms moves the forearm and
    everything below it out along X (each side outward), the upper arm's end with it, and the elbow back along Z;
    Height raises the torso, neck and head joints one step more each."""
    arms, height = [], []
    for p, s in (("l_", 1.0), ("r_", -1.0)):
        arms += [(p + "upperarm", "x", 0.0, s * PERSON_ARMS_CM), (p + "upperarm", "z", 0.0, PERSON_ELBOW_CM),
                 (p + "forearm", "z", PERSON_ELBOW_CM, 0.0)]
        out = ["forearm", "hand", "thumb1", "thumb2", "thumb3"] + [f + j for f, _ in FINGERS
                                                                   for j in ("metacarpal", "1", "2", "3")]
        arms += [(p + name, "x", s * PERSON_ARMS_CM, s * PERSON_ARMS_CM) for name in out]
    for i, name in enumerate(PERSON_TORSO):
        height.append((name, "y", i * PERSON_HEIGHT_CM, (i + 1) * PERSON_HEIGHT_CM))
    return {PERSON_ARMS: arms, PERSON_HEIGHT: height}


def person_shape_figure(own=None):
    """The stick person (person_figure, at rest, elbows and knees bent: _person_bends) with shape sliders, as Daz
    exports it with their own values `own` (PERSON_SHAPE_OWN when None): Arms and Height move joint centres and ends
    (_person_shape_moves) and the strips with them (the expression morphs ArmsShape and HeightShape, in the rest shape
    at their value: `base`); Size scales the figure. The rest shape and the skeleton are at `own` (format/SPEC.md
    "Sliders")."""
    own = dict(PERSON_SHAPE_OWN, **(own or {}))
    fig = person_figure()
    moves = _person_shape_moves()
    index = {b["name"]: 4 * i for i, b in enumerate(fig["skeleton"])}  # person_figure: 4 vertices a bone, c e e c
    controls = [
        dict(_ctl(PERSON_ARMS, "Arms Length", own[PERSON_ARMS], -1.0, 1.0, True, group=SHAPE_PROPORTIONS,
                  slider=True), shape=True),
        dict(_ctl(PERSON_HEIGHT, "Height", own[PERSON_HEIGHT], -1.0, 1.0, True, group=SHAPE_PEOPLE, slider=True),
             shape=True),
        dict(_ctl(PERSON_SIZE, "Size", own[PERSON_SIZE], -1.0, 1.0, True, group=SHAPE_PROPORTIONS, slider=True),
             shape=True),
        _ctl("StickPerson:Scale", "Scale", 1.0, 0.0, 10.0, False, [_add(PERSON_SIZE, PERSON_SCALE_PER_SIZE)],
             "/General/Transforms/Scale"),
    ]
    morphs, pivots = [], []
    verts = [list(v) for v in fig["mesh"]["vertices"]]
    by_name = {b["name"]: b for b in fig["skeleton"]}
    for name, axis, at_c, at_e in _person_bends():
        k, a = index[name], "xyz".index(axis)
        for i, cm in ((k, at_c), (k + 1, at_e), (k + 2, at_e), (k + 3, at_c)):
            verts[i][a] += cm
        by_name[name]["center"][a] += at_c
        by_name[name]["end"][a] += at_e
    for sid, label in ((PERSON_ARMS, "Arms"), (PERSON_HEIGHT, "Height")):
        moved = {}  # vertex -> its delta per unit
        for name, axis, at_c, at_e in moves[sid]:
            k, a = index[name], "xyz".index(axis)
            for i, per in ((k, at_c), (k + 1, at_e), (k + 2, at_e), (k + 3, at_c)):
                if per:
                    moved.setdefault(i, [0.0, 0.0, 0.0])[a] += per
                    verts[i][a] += own[sid] * per
            b = by_name[name]
            for point, per, tag in (("center", at_c, "Origin"), ("end", at_e, "End")):
                if not per:
                    continue
                cid = f"{name}:{axis.upper()}{tag}"
                controls.append(_ctl(cid, f"{'Center' if point == 'center' else 'End'} Point {axis.upper()}",
                                     b[point][a], -1000.0, 1000.0, False, [_add(sid, per)],
                                     f"/Joint Editor/{'Center' if point == 'center' else 'End'} Point"))
                pivots.append(dict({"bone": name, "axis": axis, "control": cid},
                                   **({"point": "end"} if point == "end" else {})))
        deltas = [[i] + d for i, d in sorted(moved.items())]
        for name, axis, at_c, at_e in moves[sid]:
            b, a = by_name[name], "xyz".index(axis)
            b["center"][a] += own[sid] * at_c
            b["end"][a] += own[sid] * at_e
        morphs.append({"name": label + "Shape", "label": label + " Shape", "group": "/Morphs/Tests",
                       "kind": "expression", "value": 0.0, "min": 0.0, "max": 1.0, "source_url": None,
                       "deltas": deltas, "control": label + "Shape:Value", "base": own[sid]})
        controls.append(_ctl(label + "Shape:Value", label + " Shape", 0.0, 0.0, 1.0, False, [_add(sid, 1.0)],
                             "/Morphs/Tests"))
    scale = 1.0 + PERSON_SCALE_PER_SIZE * own[PERSON_SIZE]
    obj = [[scale, 0.0, 0.0, 0.0], [0.0, scale, 0.0, 0.0], [0.0, 0.0, scale, 0.0], [0.0, 0.0, 0.0, 1.0]]
    fig["mesh"] = _mesh(verts, fig["mesh"]["faces"], "Body")
    fig.update(world_matrix=obj, morphs=morphs, controls=controls, driven_pivots=pivots,
               scale_channels=[{"bone": None, "control": "StickPerson:Scale"}])
    channels = _posed(fig["skeleton"])
    world = pose.world_matrices(fig["skeleton"], channels, obj)
    fig["pose"] = [dict(c, world_matrix=[list(r) for r in world[c["bone"]]]) for c in channels]
    return fig


def person_shape_package(own=None):
    """(manifest, objects) of the stick person with shape sliders (person_shape_figure) at `own`, at rest."""
    fig = person_shape_figure(own)
    return whole_package({fig["id"]: fig})


# a "simulated" cube figure (plan item 10.3, format/SPEC.md "Vertex caches"): every vertex wobbles around its rest
# position, a shape no bone or morph gives
CACHE_WOBBLE_CM = 0.6


def cube_cache_object_points(f, fig=None):
    """The cube figure's vertices at frame f in its object space (Daz cm): rest shape plus a wobble per vertex."""
    rest = cube_rest_with_morphs(fig)
    t = f - ANIM_START
    return [[p[0] + CACHE_WOBBLE_CM * math.sin(0.7 * t + i),
             p[1] + CACHE_WOBBLE_CM * math.cos(0.5 * t + 2 * i),
             p[2] + CACHE_WOBBLE_CM * math.sin(0.3 * t + 3 * i)] for i, p in enumerate(rest)]


def cube_cache_world_points(f, fig=None):
    """What Daz shows of the simulated cube figure at frame f: its object-space points moved by its world matrix."""
    world = cube_frame(f)["world"]
    return [list(axes.transform_point(world, p)) for p in cube_cache_object_points(f, fig)]


def add_cube_cache(manifest, objects):
    """Adds a vertex cache to the cube figure of an animated package (add_cube_animation); write its file with
    write_cube_cache()."""
    fig = objects["CubeFigure"]
    fig["cache"] = {"file": pointcache.file_name(fig["id"]), "vertex_count": fig["mesh"]["vertex_count"],
                    "frame_count": manifest["timeline"]["frame_count"]}
    return manifest, objects


def cube_cache_points(timeline):
    """Flat Blender-frame points of the cube figure's cache over `timeline` (what the PC2 file holds)."""
    flat = []
    for f in animation.frames(timeline):
        for p in cube_cache_object_points(f):
            flat.extend(p)
    return pointcache.from_daz(flat)


def write_cube_cache(folder, manifest, objects):
    """Writes the PC2 file of `objects["CubeFigure"]` into a package folder."""
    tl = manifest["timeline"]
    return pointcache.write(folder, objects["CubeFigure"]["cache"], cube_cache_points(tl), tl["start_frame"])


# ----------------------------------------------- cameras (plan item 19.1, format/SPEC.md "Cameras")

def look_at(eye, target, roll=0.0):
    """A camera's world matrix in Daz space: at `eye`, its -Z axis towards `target`, its +Y as near world +Y as it can
    be, then turned `roll` degrees about its view axis (counter-clockwise seen from behind the camera)."""
    z = [eye[i] - target[i] for i in range(3)]
    n = math.sqrt(sum(c * c for c in z))
    z = [c / n for c in z]
    x = [z[2], 0.0, -z[0]]  # world +Y cross z
    n = math.sqrt(sum(c * c for c in x))
    x = [c / n for c in x]
    y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]]
    a = math.radians(roll)
    c, s = math.cos(a), math.sin(a)
    x, y = [c * x[i] + s * y[i] for i in range(3)], [-s * x[i] + c * y[i] for i in range(3)]
    return [[x[0], y[0], z[0], float(eye[0])], [x[1], y[1], z[1], float(eye[1])], [x[2], y[2], z[2], float(eye[2])],
            [0.0, 0.0, 0.0, 1.0]]


def camera(cid, matrix, focal=50.0, frame=36.0, shift=(0.0, 0.0), size=(800, 450), parent=None, parent_bone=None,
           perspective=True, dof=False, focal_distance=150.0, f_stop=2.8, blades=0, blade_rotation=0.0,
           active=False, animation=None):
    """A Camera record (format/SPEC.md "Camera")."""
    rec = {"id": cid, "name": cid, "label": cid.replace("_", " "), "parent": parent,
           "world_matrix": [list(map(float, r)) for r in matrix], "perspective": perspective,
           "focal_length": float(focal), "frame_width": float(frame), "lens_shift": [float(v) for v in shift],
           "depth_of_field": dof, "focal_distance": float(focal_distance), "f_stop": float(f_stop),
           "aperture_blades": blades, "aperture_rotation": float(blade_rotation), "render_size": list(size),
           "active": active}
    if parent_bone is not None:
        rec["parent_bone"] = parent_bone
    if animation is not None:
        rec["animation"] = animation
    return rec


def cube_camera_frame(f):
    """The animated camera of add_cube_cameras at frame f: (world matrix, focal length, focal distance); it circles
    the cube figure and zooms in."""
    t = _anim_t(f)
    a = math.radians(40.0 * t)
    eye = [150.0 * math.sin(a), 40.0 + 10.0 * t, 150.0 * math.cos(a)]
    return look_at(eye, [0.0, 10.0, 0.0], 5.0 * t), 50.0 + 25.0 * t, 150.0 - 20.0 * t


def cube_follow_frame(f):
    """The world matrix of add_cube_cameras' "Follow" at frame f of an animated package (it rises and slides)."""
    t = _anim_t(f)
    return look_at([-30.0 + 8.0 * t, 60.0 + 3.0 * t, 90.0], [0.0, 20.0, 0.0], 10.0)


def add_cube_cameras(manifest, objects):
    """Adds three cameras to a cube figure package: "Shot" (the active one, depth of field on, a six-blade aperture),
    "Follow" (portrait, lens shift, parented to the figure's bone `upper`; with a timeline it moves: cube_follow_frame)
    and, when the package has a timeline, "Orbit" (animated: cube_camera_frame; its f-stop does not change)."""
    tl = manifest.get("timeline")
    follow = cube_follow_frame(tl["current_frame"]) if tl is not None else cube_follow_frame(0)
    follow_anim = None if tl is None else {
        "world_matrices": [cube_follow_frame(f) for f in animation.frames(tl)], "focal_length": [35.0],
        "focal_distance": [150.0], "f_stop": [2.8]}
    cams = [
        camera("Shot", look_at([40.0, 30.0, 120.0], [0.0, 10.0, 0.0]), dof=True, focal_distance=120.0, f_stop=4.0,
               blades=6, blade_rotation=15.0, active=True),
        camera("Follow", follow, focal=35.0, frame=24.0, shift=(2.0, -1.5), size=(450, 800), parent="CubeFigure",
               parent_bone="upper", animation=follow_anim),
    ]
    if tl is not None:
        frames = [cube_camera_frame(f) for f in animation.frames(tl)]
        now = cube_camera_frame(tl["current_frame"])
        cams.append(camera("Orbit", now[0], focal=now[1], focal_distance=now[2], parent="CubeFigure", animation={
            "world_matrices": [fr[0] for fr in frames], "focal_length": [fr[1] for fr in frames],
            "focal_distance": [fr[2] for fr in frames], "f_stop": [2.8]}))
    manifest["cameras"] = cams
    return manifest, objects


# ----------------------------------------------- lights (plan item 19.2, format/SPEC.md "Lights and environment")

def light(lid, matrix, kind="point", shape="point", photometric=True, flux=1500.0, intensity=1.0, scale=None,
          color=(1.0, 1.0, 1.0), temperature=6500.0, width=10.0, height=10.0, two_sided=False, illumination="on",
          spread=60.0, exponent=4.0, ies=None, parent=None, parent_bone=None):
    """A Light record (format/SPEC.md "Light"); scale: Intensity Scale, by default Daz's for the kind."""
    rec = {"id": lid, "name": lid, "label": lid.replace("_", " "), "parent": parent,
           "world_matrix": [list(map(float, r)) for r in matrix], "kind": kind, "illumination": illumination,
           "color": [float(c) for c in color], "intensity": float(intensity),
           "intensity_scale": float(scale if scale is not None else (1000.0 if kind == "point" else 1.0)),
           "photometric": photometric, "flux": float(flux), "temperature": float(temperature), "shape": shape,
           "width": float(width), "height": float(height), "two_sided": two_sided, "render_emitter": True,
           "portal": False}
    if kind == "spot":
        rec["spread_angle"], rec["beam_exponent"] = float(spread), float(exponent)
    if ies is not None:
        rec["ies"] = ies
    if parent_bone is not None:
        rec["parent_bone"] = parent_bone
    return rec


def environment(mode="dome_and_scene", intensity=1.0, tint=(1.0, 1.0, 1.0), image="C:/Temp/DbbContent/sky.hdr",
                rotation=0.0, orientation=(0.0, 0.0, 0.0), draw_dome=True):
    """An Environment record (format/SPEC.md "Environment")."""
    return {"mode": mode, "intensity": float(intensity), "tint": [float(c) for c in tint], "map": image,
            "rotation": float(rotation), "orientation": [float(a) for a in orientation], "draw_dome": draw_dome,
            "sun_sky": sun_sky()}


def sun_sky(time=64800.0, sun_node=None):
    """A SunSky record (format/SPEC.md "SunSky"): Daz's defaults (Salt Lake City, 2015-03-10, 18:00 local)."""
    return {"latitude": 40.764259338378906, "longitude": -111.89722442626953, "day": 2457092, "time": float(time),
            "utc_offset": -6.0, "sun_node": sun_node, "multiplier": 0.10132, "haze": 0.0,
            "sun_disk_intensity": 1.0}


def tone_mapping(iso=100.0, shutter=128.0, f_stop=8.0, cm2=1.0, enabled=True):
    """A ToneMapping record (format/SPEC.md "ToneMapping"), by default what a new Daz scene renders with."""
    return {"enabled": enabled, "film_iso": float(iso), "shutter_speed": float(shutter), "f_stop": float(f_stop),
            "cm2_factor": float(cm2), "burn_highlights": 1.0, "crush_blacks": 0.0, "saturation": 1.0,
            "vignetting": 0.0, "gamma": 2.2}


def add_cube_lights(manifest, objects):
    """Adds four lights, Daz's environment and tone mapping to a cube figure package: "Key" (a spot on the figure's
    bone `upper`), "Panel" (a two-sided rectangle), "Bulb" (a sphere, not photometric, tinted) and "Sun" (distant,
    3000 K)."""
    manifest["lights"] = [
        light("Key", look_at([60.0, 120.0, 80.0], [0.0, 10.0, 0.0]), kind="spot", spread=50.0, exponent=8.0,
              parent="CubeFigure", parent_bone="upper"),
        light("Panel", look_at([-80.0, 60.0, 40.0], [0.0, 20.0, 0.0]), shape="rectangle", width=60.0, height=30.0,
              two_sided=True, flux=4000.0),
        light("Bulb", look_at([0.0, 150.0, -60.0], [0.0, 0.0, 0.0]), shape="sphere", width=12.0, height=12.0,
              photometric=False, intensity=0.8, color=(1.0, 0.8, 0.6)),
        light("Sun", look_at([100.0, 300.0, 200.0], [0.0, 0.0, 0.0]), kind="distant", flux=20000.0,
              temperature=3000.0),
    ]
    manifest["environment"] = environment()
    manifest["tone_mapping"] = tone_mapping()
    return manifest, objects


def displacement_asset(content_dir="C:/Temp/DbbContent", material="Skin"):
    """An AssetEntry of a displacement map of the cube figure (format/SPEC.md "Displacement maps")."""
    name = f"Cube_Figure_{material}_20261205-120000"
    return {"type": "displacement", "path": f"{content_dir}/Runtime/Textures/DazBlenderBridge/Cube Figure/{name}.png",
            "content_dir": content_dir, "name": name,
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure", "value": None, "material": material, "displacement_min": -0.25,
            "displacement_max": 0.25, "detail_level": HD_LEVEL}


def clothing_asset(content_dir="C:/Temp/DbbContent", package_dir="C:/Temp/DbbPackage", saved=True):
    """An AssetEntry of clothing for the cube figure (format/SPEC.md "Clothing")."""
    return {"type": "clothing", "path": f"{package_dir}/clothing/Skirt-20261205-120000.duf",
            "content_dir": content_dir, "name": "Skirt",
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure", "value": None, "projection": "dress_loose",
            "saved_path": f"{content_dir}/People/Cube Figure/Clothing/DazBlenderBridge/Skirt.duf" if saved else None,
            "smoothing": {"type": "base_shape_matching", "iterations": 2, "collide": True, "collision_iterations": 3},
            "face_groups": "figure", "content_type": "Follower/Wardrobe/Skirt"}


def blender_to_daz_manifest(content_dir="C:/Temp/DbbContent", displacement=False, clothing=False, shape=False):
    """A blender_to_daz manifest listing one morph and one pose preset (with `displacement`, a displacement map
    first; with `clothing`, a clothing asset first; with `shape`, a shape preset first, plan item 21.2c)."""
    assets = [clothing_asset(content_dir)] if clothing else []
    assets += [displacement_asset(content_dir)] if displacement else []
    assets += [{"type": "shape", "path": f"{content_dir}/People/Cube Figure/Shapes/DazBlenderBridge/Cube Figure shape.duf",
                "content_dir": content_dir, "name": "Cube_Figure_shape", "target_geometry_url": None,
                "target_label": "Cube Figure", "value": None}] if shape else []
    assets += [
        {
            "type": "morph",
            "path": f"{content_dir}/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf",
            "content_dir": content_dir,
            "name": "Bulge",
            "target_geometry_url": "/data/DazBlenderBridge/Tests/CubeFigure.dsf#CubeFigure-1",
            "target_label": "Cube Figure",
            "value": 1.0,
        },
        {
            "type": "pose",
            "path": f"{content_dir}/People/DazBlenderBridge/Bend.duf",
            "content_dir": content_dir,
            "name": "Bend",
            "target_geometry_url": None,
            "target_label": "Cube Figure",
            "value": None,
        },
    ]
    return package.new_manifest("blender_to_daz", "Blender", "5.3.0", PLUGIN_VERSION, assets=assets, created=CREATED)


# ---- face capture recordings (plan item 9.3b, dbb_format.facecap)
LLF_COLUMNS = (  # Live Link Face's blend shape columns, in its order
    "EyeBlinkLeft", "EyeLookDownLeft", "EyeLookInLeft", "EyeLookOutLeft", "EyeLookUpLeft", "EyeSquintLeft",
    "EyeWideLeft", "EyeBlinkRight", "EyeLookDownRight", "EyeLookInRight", "EyeLookOutRight", "EyeLookUpRight",
    "EyeSquintRight", "EyeWideRight", "JawForward", "JawRight", "JawLeft", "JawOpen", "MouthClose", "MouthFunnel",
    "MouthPucker", "MouthRight", "MouthLeft", "MouthSmileLeft", "MouthSmileRight", "MouthFrownLeft",
    "MouthFrownRight", "MouthDimpleLeft", "MouthDimpleRight", "MouthStretchLeft", "MouthStretchRight",
    "MouthRollLower", "MouthRollUpper", "MouthShrugLower", "MouthShrugUpper", "MouthPressLeft", "MouthPressRight",
    "MouthLowerDownLeft", "MouthLowerDownRight", "MouthUpperUpLeft", "MouthUpperUpRight", "BrowDownLeft",
    "BrowDownRight", "BrowInnerUp", "BrowOuterUpLeft", "BrowOuterUpRight", "CheekPuff", "CheekSquintLeft",
    "CheekSquintRight", "NoseSneerLeft", "NoseSneerRight", "TongueOut")
CAPTURE_EXTRA = "DeviceTemperature"  # a column no reader knows


def capture_curves(count, seed=0):
    """Smooth values in 0..1 for every ARKit name over `count` frames ({name: [values]}, 6 decimals as the apps write
    them) and head angles in degrees ([(a, b, c)], within 30, 20 and 15 degrees)."""
    values = {}
    for i, n in enumerate(arkit.NAMES):
        period, phase = 23 + 7 * ((5 * i + seed) % 11), 0.37 * i + seed
        values[n] = [round(0.5 + 0.5 * math.sin(2 * math.pi * k / period + phase), 6) for k in range(count)]
    head = [(round(30 * math.sin(2 * math.pi * k / 97 + seed), 4), round(20 * math.sin(2 * math.pi * k / 61 + 1), 4),
             round(15 * math.sin(2 * math.pi * k / 43 + 2), 4)) for k in range(count)]
    return values, head


def llf_csv(values, head, rate=60, start=(23, 59, 59, 57), extra=CAPTURE_EXTRA):
    """A Live Link Face CSV of `values` ({ARKit name: [values]}; missing names written 0) and `head` ([(yaw, pitch,
    roll)] in degrees, written in radians), one row per frame at `rate` from timecode `start` (h, m, s, frame; the
    default crosses midnight), odd rows a quarter frame late; eye columns not 0; an `extra` column. Returns (text,
    seconds of each row from the first)."""
    count = len(head)
    header = list(facecap.LLF_FIXED) + list(LLF_COLUMNS) + list(facecap.LLF_HEAD) + list(facecap.LLF_EYES) + (
        [extra] if extra else [])
    lines, secs = [",".join(header)], []
    h, m, s, f = start
    first = ((h * 60 + m) * 60 + s) * rate + f
    for k in range(count):
        frac = 0.25 if k % 2 else 0.0
        t = (first + k) % (86400 * rate)
        tc = f"{t // (3600 * rate):02d}:{t // (60 * rate) % 60:02d}:{t // rate % 60:02d}:{t % rate:02d}.{round(frac * 1000):03d}"
        secs.append((k + frac) / rate)
        row = [tc, str(len(LLF_COLUMNS))]
        row += [f"{values.get(facecap.arkit_name(c), [0.0] * count)[k]:.6f}" for c in LLF_COLUMNS]
        row += [f"{math.radians(a):.7f}" for a in head[k]]
        row += [f"{0.1 * math.sin(k / 7 + j):.6f}" for j in range(6)]
        row += ["36.5"] if extra else []
        lines.append(",".join(row))
    return "\n".join(lines) + "\n", secs


def facecap_name(name):
    """How Face Cap writes an ARKit name: sides as _L/_R (jawLeft, mouthLeft and their Right as they are)."""
    m = re.fullmatch(r"(.*)(Left|Right)", name)
    if not m or name in ("jawLeft", "jawRight", "mouthLeft", "mouthRight"):
        return name
    return f"{m.group(1)}_{m.group(2)[0]}"


def facecap_txt(values, head, rate=60, extra=CAPTURE_EXTRA):
    """A Face Cap TXT of `values` ({ARKit name: [values]}) and `head` ([(x, y, z)] Euler degrees), timestamps in whole
    milliseconds at `rate`; eye values not 0; an `extra` blend shape. Returns (text, seconds of each row)."""
    names = list(values)
    shapes = [facecap_name(n) for n in names] + ([extra] if extra else [])
    lines, secs = ["info,version,1.0", "bs," + ",".join(shapes)], []
    start = 5000017
    for k in range(len(head)):
        ms = start + round(k * 1000 / rate)
        secs.append((ms - start) / 1000.0)
        row = ["k", str(ms), "0.012", "-0.034", "0.405"] + [f"{a:.4f}" for a in head[k]]
        row += [f"{3 * math.sin(k / 5 + j):.4f}" for j in range(4)]
        row += [f"{values[n][k]:.6f}" for n in names] + (["0.5"] if extra else [])
        lines.append(",".join(row))
    return "\n".join(lines) + "\n", secs

def ifacialmocap_frame(values, k, head=None, version=2, extra=CAPTURE_EXTRA):
    """Frame `k` of `values` ({ARKit name: [values 0..1]}) as iFacialMocap sends it (dbb_format.ifacialmocap): names
    written as Face Cap writes them, whole values 0..100, `name&value` (version 2) or `name-value`; head angles
    (degrees) and position, both eyes; an `extra` blend shape. Returns (bytes, {ARKit name: value sent / 100})."""
    sep = "&" if version == 2 else "-"
    sent, parts = {}, []
    for n, vals in values.items():
        v = max(0, min(100, round(vals[k] * 100)))
        sent[n] = v / 100.0
        parts.append(f"{facecap_name(n)}{sep}{v}")
    if extra:
        parts.append(f"{extra}{sep}50")
    a, b, c = head[k] if head else (0.0, 0.0, 0.0)
    parts.append(f"=head#{a:.4f},{b:.4f},{c:.4f},0.012,-0.034,0.405")
    parts += [f"rightEye#{2 * math.sin(k / 5):.4f},{math.sin(k / 7):.4f},0.0",
              f"leftEye#{2 * math.sin(k / 5):.4f},{-math.sin(k / 7):.4f},0.0"]
    return ("|".join(parts) + "|").encode("utf-8"), sent
