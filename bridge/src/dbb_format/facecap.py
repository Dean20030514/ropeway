# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Face capture recordings read as ARKit name curves (plan item 9.3b; format/SPEC.md "ARKit names").

Two kinds of file, matched by their first line:
- Live Link Face (Epic Games) CSV: a header `Timecode,BlendShapeCount,<the 52 names in UpperCamel case>,HeadYaw,
  HeadPitch,HeadRoll,LeftEyeYaw,LeftEyePitch,LeftEyeRoll,RightEyeYaw,RightEyePitch,RightEyeRoll`, then one row per
  frame. Timecode `HH:MM:SS:FF.fff`: FF counts frames at the timecode rate (read as the smallest common rate above the
  largest FF in the file), the decimals a fraction of a frame. Angles in radians.
- Face Cap (Bannaflak) TXT: `info,...` lines, one `bs,<names>` line (lowerCamel, sides written `_L`/`_R`), then rows
  `k,<milliseconds>,<head position x,y,z>,<head rotation x,y,z in degrees>,<left eye x,y>,<right eye x,y>,<weights>`.

Columns match ARKit names case-insensitively, `_L`/`_R` standing for Left/Right; other columns are reported. Head
rotations become 3x3 matrices in Daz axes (+X the figure's left, +Y up, +Z forward), read as Diffeomorphic's
importers read the two files (facts only; not checked against a real recording):
- Live Link Face: yaw turns the face to the figure's right, pitch raises the chin, roll tips the top of the head to
  the figure's right; composed as Unreal composes yaw, pitch and roll (roll first, then pitch, then yaw).
- Face Cap: SceneKit Euler angles in a face frame with Daz's axes: x pitch (chin down), y yaw (face to the figure's
  left), z roll (top of the head to the figure's right); roll first, then yaw, then pitch.
Eye rotation columns are read past, not used: the eyes follow the eyeLook names.
"""

import csv
import io
import math
import re

from . import arkit

LLF_FIXED = ("Timecode", "BlendShapeCount")
LLF_HEAD = ("HeadYaw", "HeadPitch", "HeadRoll")
LLF_EYES = ("LeftEyeYaw", "LeftEyePitch", "LeftEyeRoll", "RightEyeYaw", "RightEyePitch", "RightEyeRoll")
FACECAP_FIXED = 12  # k, time, head position (3), head rotation (3), left eye (2), right eye (2)
RATES = (24, 25, 30, 48, 50, 60, 72, 90, 100, 120)
# Genesis 9's neck and head under the chest (spine4), and the share of the head rotation each one turns
HEAD_SPLIT = (("neck1", 0.4), ("neck2", 0.4), ("head", 0.2))
_BY_LOWER = {n.lower(): n for n in arkit.NAMES}


def arkit_name(column):
    """The ARKit name a column stands for (case-insensitive, `_L`/`_R` for Left/Right), or None."""
    c = column.strip()
    m = re.fullmatch(r"(.*)_([LR])", c, re.IGNORECASE)
    if m:
        c = m.group(1) + ("Left" if m.group(2).upper() == "L" else "Right")
    return _BY_LOWER.get(c.lower())


def mirrored(name):
    """The ARKit name of the other side (eyeBlinkLeft -> eyeBlinkRight); names without a side stay."""
    m = re.fullmatch(r"(.*)(Left|Right)", name)
    return m.group(1) + ("Right" if m.group(2) == "Left" else "Left") if m else name


# ---- rotations (3x3 row lists)
def _rx(a):
    c, s = math.cos(a), math.sin(a)
    return [[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]]


def _ry(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]


def _rz(a):
    c, s = math.cos(a), math.sin(a)
    return [[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def transpose(a):
    return [[a[j][i] for j in range(3)] for i in range(3)]


def apply(m, v):
    return [sum(m[i][k] * v[k] for k in range(3)) for i in range(3)]


def llf_rotation(yaw, pitch, roll):
    """Daz-axes rotation of Live Link Face's head angles (radians)."""
    return matmul(matmul(_ry(-yaw), _rx(-pitch)), _rz(roll))


def facecap_rotation(x, y, z):
    """Daz-axes rotation of Face Cap's head Euler angles (degrees)."""
    return matmul(matmul(_rx(math.radians(x)), _ry(math.radians(y))), _rz(math.radians(z)))


def axis_angle(m):
    """(unit axis, angle in radians) of a rotation matrix; angle in [0, pi]."""
    cos = max(-1.0, min(1.0, (m[0][0] + m[1][1] + m[2][2] - 1.0) / 2.0))
    angle = math.acos(cos)
    if angle < 1e-12:
        return [1.0, 0.0, 0.0], 0.0
    v = [m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]]
    n = math.sqrt(sum(x * x for x in v))
    if n < 1e-9:  # about pi: m = 2 a a^T - I
        k = max(range(3), key=lambda i: m[i][i])
        v = [0.0, 0.0, 0.0]
        v[k] = math.sqrt(max(0.0, (m[k][k] + 1.0) / 2.0))
        for i in range(3):
            if i != k:
                v[i] = (m[i][k] + m[k][i]) / (4.0 * v[k])
        n = math.sqrt(sum(x * x for x in v))
    return [x / n for x in v], angle


def rotation(axis, angle):
    """Rotation matrix about a unit axis (right hand)."""
    x, y, z = axis
    c, s, t = math.cos(angle), math.sin(angle), 1.0 - math.cos(angle)
    return [[t * x * x + c, t * x * y - s * z, t * x * z + s * y],
            [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
            [t * x * z - s * y, t * y * z + s * x, t * z * z + c]]


def split_rotation(m, fractions):
    """Rotations about m's own axis by each fraction of its angle: applied one after the other (in any order: they
    share the axis) they give m exactly when the fractions add up to 1."""
    axis, angle = axis_angle(m)
    return [rotation(axis, f * angle) for f in fractions]


def angle_between(a, b):
    """Angle (radians) of the rotation from a to b."""
    return axis_angle(matmul(b, transpose(a)))[1]


# ---- files
def read_capture(text):
    """{"format": "llf" or "facecap", "times": [seconds from the first row], "names": {ARKit name: [values]},
    "head": [Daz-axes rotation per row] (empty without head columns), "eyes": eye rotation columns present,
    "unknown": [other columns], "rate": the timecode rate read (Live Link Face)}."""
    text = text.lstrip("﻿")
    first = next((line.strip() for line in text.splitlines() if line.strip()), "")
    if first.startswith("Timecode"):
        return read_llf(text)
    if re.match(r"(info|bs|k),", first):
        return read_facecap(text)
    raise ValueError("not a Live Link Face CSV or a Face Cap TXT recording")


_TIMECODE = re.compile(r"(\d+):(\d+):(\d+)[:;](\d+(?:\.\d+)?)")


def timecode_parts(tc):
    m = _TIMECODE.fullmatch(tc.strip())
    if not m:
        raise ValueError(f"timecode {tc!r} is not HH:MM:SS:FF")
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), float(m.group(4))


def timecode_rate(frame_fields):
    """The smallest common rate above every frame field (FF < rate)."""
    top = max(frame_fields, default=0.0)
    return next((r for r in RATES if math.floor(top) < r), int(math.floor(top)) + 1)


def read_llf(text):
    rows = [r for r in csv.reader(io.StringIO(text)) if r and any(x.strip() for x in r)]
    if not rows:
        raise ValueError("empty file")
    header = [h.strip() for h in rows[0]]
    if tuple(header[:2]) != LLF_FIXED:
        raise ValueError("a Live Link Face CSV starts with Timecode,BlendShapeCount")
    cols, head, unknown, eyes = {}, {}, [], False
    for i, h in enumerate(header[2:], 2):
        name = arkit_name(h)
        if name and name not in cols:
            cols[name] = i
        elif h in LLF_HEAD:
            head[h] = i
        elif h in LLF_EYES:
            eyes = True
        elif h:
            unknown.append(h)
    data = rows[1:]
    if not data:
        raise ValueError("no rows after the header")
    short = [k + 2 for k, r in enumerate(data) if len(r) < len(header)]
    if short:
        raise ValueError(f"rows {short[:5]} have fewer columns than the header")
    parts = [timecode_parts(r[0]) for r in data]
    rate = timecode_rate([p[3] for p in parts])
    secs, day = [], 0.0
    for h, m, s, f in parts:
        t = h * 3600 + m * 60 + s + f / rate + day
        if secs and t < secs[-1] - 43200:  # past midnight
            day += 86400.0
            t += 86400.0
        secs.append(t)
    times = [t - secs[0] for t in secs]
    names = {n: [float(r[i]) for r in data] for n, i in cols.items()}
    rot = []
    if len(head) == 3:
        rot = [llf_rotation(float(r[head["HeadYaw"]]), float(r[head["HeadPitch"]]), float(r[head["HeadRoll"]]))
               for r in data]
    return {"format": "llf", "times": times, "names": names, "head": rot, "eyes": eyes, "unknown": unknown,
            "rate": rate}


def read_facecap(text):
    shapes, rows = None, []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("info,"):
            continue
        if line.startswith("bs,"):
            shapes = [w.strip() for w in line.split(",")[1:]]
        elif line.startswith("k,"):
            rows.append((n, line.split(",")))
        else:
            raise ValueError(f"line {n}: neither info, bs nor k")
    if shapes is None:
        raise ValueError("no bs line (the blend shape names)")
    if not rows:
        raise ValueError("no k lines (the frames)")
    short = [n for n, w in rows if len(w) < FACECAP_FIXED + len(shapes)]
    if short:
        raise ValueError(f"lines {short[:5]} have fewer values than the bs line names")
    cols, unknown = {}, []
    for i, s in enumerate(shapes):
        name = arkit_name(s)
        if name and name not in cols:
            cols[name] = FACECAP_FIXED + i
        elif s:
            unknown.append(s)
    ms = [float(w[1]) for _, w in rows]
    times = [(t - ms[0]) / 1000.0 for t in ms]
    names = {n: [float(w[i]) for _, w in rows] for n, i in cols.items()}
    rot = [facecap_rotation(float(w[5]), float(w[6]), float(w[7])) for _, w in rows]
    return {"format": "facecap", "times": times, "names": names, "head": rot, "eyes": True, "unknown": unknown,
            "rate": None}


# ---- options
def swap_sides(cap):
    """The recording mirrored left to right: Left names drive Right ones, the head turns and tips the other way."""
    s = [[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
    return dict(cap, names={mirrored(n): v for n, v in cap["names"].items()},
                head=[matmul(matmul(s, r), s) for r in cap["head"]])


def calibrate(cap, row):
    """The recording measured from row `row` (0-based), the actor's neutral face: each name rescaled so that its
    neutral value is 0 and 1 stays 1 (clamped to 0..1); the head rotation taken from the neutral one."""
    if not 0 <= row < len(cap["times"]):
        raise ValueError(f"neutral row {row + 1} is not in the file ({len(cap['times'])} rows)")
    names = {}
    for n, vals in cap["names"].items():
        base = vals[row]
        span = 1.0 - base
        names[n] = [min(1.0, max(0.0, (v - base) / span)) if span > 1e-6 else 0.0 for v in vals]
    head = []
    if cap["head"]:
        back = transpose(cap["head"][row])
        head = [matmul(r, back) for r in cap["head"]]
    return dict(cap, names=names, head=head)


def frames(times, fps, start):
    """Scene frames of the rows: the first at `start`, `fps` frames a second."""
    return [start + t * fps for t in times]
