# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""iFacialMocap live frames as ARKit name values (plan item 9.3c; format/SPEC.md "ARKit names").

The app's developer page (ifacialmocap.com/for-developer): the computer sends START (UDP) to the phone's port 49983;
the phone then sends one text frame per UDP datagram to the computer's port 49983, 60 a second. With
`|sendDataVersion=v2` on the start message (app 1.1.8 and later) a frame reads

    mouthSmile_R&0|eyeBlink_L&75|...|=head#<rot x>,<rot y>,<rot z>,<pos x>,<pos y>,<pos z>|rightEye#<x>,<y>,<z>|leftEye#...

blend shapes as `name&value` (without v2 `name-value`), values 0 to 100, sides written `_L`/`_R`, angles in degrees.
Over TCP a frame ends with `___iFacialMocap`. Head and eye entries are read past here: the eyes follow the eyeLook
names, and the app's head axes are not documented.
"""

from . import facecap

PORT = 49983
RATE = 60  # frames a second the app sends
TOKEN = "sahuasouryya9218sauhuiayeta91555dy3719"
START = f"iFacialMocap_{TOKEN}|sendDataVersion=v2"
TCP_END = "___iFacialMocap"
MAX_DATAGRAM = 65535


def slots(previous, count, now):
    """1/RATE-second slots of `count` frames read together at `now` seconds: the last at the slot nearest `now`, the
    others one slot apart before it (they waited in the socket), each after `previous` (the last slot given; None
    before the first)."""
    last = round(now * RATE)
    out = []
    for i in range(count):
        s = last - (count - 1 - i)
        if previous is not None and s <= previous:
            s = previous + 1
        out.append(s)
        previous = s
    return out


def parse_frame(data):
    """{"names": {ARKit name: value 0..1}, "head": [rot x, y, z, pos x, y, z] or None, "eyes": eye entries present,
    "unknown": [entries naming no ARKit name], "bad": [entries that could not be read]} of one frame (bytes or
    text). Values outside 0..100 are clamped."""
    text = data.decode("utf-8", "replace") if isinstance(data, (bytes, bytearray)) else data
    text = text.strip()
    if text.endswith(TCP_END):
        text = text[:-len(TCP_END)]
    out = {"names": {}, "head": None, "eyes": False, "unknown": [], "bad": []}
    for part in text.split("|"):
        part = part.strip()
        if not part:
            continue
        key, hash_, rest = part.partition("#")
        if hash_:
            try:
                numbers = [float(x) for x in rest.split(",")]
            except ValueError:
                out["bad"].append(part)
                continue
            if key.lstrip("=") == "head" and len(numbers) == 6:
                out["head"] = numbers
            elif key in ("rightEye", "leftEye") and len(numbers) == 3:
                out["eyes"] = True
            else:
                out["bad"].append(part)
            continue
        name, sep, value = part.partition("&")
        if not sep:
            name, sep, value = part.partition("-")
        try:
            v = float(value)
        except ValueError:
            out["bad"].append(part)
            continue
        arkit_name = facecap.arkit_name(name) if sep else None
        if arkit_name is None:
            out["unknown"].append(name.strip())
            continue
        out["names"][arkit_name] = min(1.0, max(0.0, v / 100.0))
    return out
