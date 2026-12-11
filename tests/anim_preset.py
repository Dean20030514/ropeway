# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What an animated pose preset holds (DazBlenderBridge's exchange format 0.10, "Animation"): shared by plan item 5d's
acceptance on the Blender side (tests/blender/accept_item5d.py) and the Daz side (tests/daz/check_item5d.py)."""

import json

# Keys Daz Studio set in plan item 5c (tests/daz/item5a_scene.dsa, op "animate"; frames 0-29 at 30 fps), at frames
# where each has a key: after Daz -> Blender (5c) -> Daz (5d) the pose preset and Daz Studio show these values again.
ROUND_TRIP = {
    "name://@selection/l_upperarm:?rotation/z/value": {0: 0.0, 10: -40.0, 29: 10.0},
    "name://@selection/r_thigh:?rotation/x/value": {0: 0.0, 8: -30.0, 29: 0.0},
    "name://@selection/hip:?translation/y/value": {0: 0.0, 29: -5.0},
    "name://@selection:?translation/x/value": {0: 0.0, 29: 40.0},  # the figure node's own channel
}
ROUND_TRIP_TOLERANCE = 0.05  # degrees or cm


def read_preset(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def preset_series(path, fps, first, count, shown=None):
    """URL -> its value at each frame first .. first + count - 1 (None where a key is missing): a property with one
    key holds that value at every frame, the others one key [frame / fps, value] per frame. Since exchange format
    0.12 the preset holds own values; with the pose asset's `shown` (DazBlenderBridge SPEC rule 28: one value, or one
    per frame of the timeline) a URL in it gets what Daz Studio shows instead. Without `shown` the preset's own
    values, as the Blender side compares two presets with each other."""
    shown = shown or {}
    out = {}
    for a in read_preset(path)["scene"]["animations"]:
        keys = a["keys"]
        if a["url"] in shown:
            values = shown[a["url"]]
            out[a["url"]] = list(values) * count if len(values) == 1 else list(values)
        elif len(keys) == 1:
            out[a["url"]] = [keys[0][1]] * count
        else:
            by_frame = {round(t * fps): v for t, v in keys}
            out[a["url"]] = [by_frame.get(first + i) for i in range(count)]
    return out
