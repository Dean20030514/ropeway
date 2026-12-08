# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan items 5 and 8.2 acceptance: writes the job for tests/daz/render_compare.dsa.

Run: python -I tests/daz/make_render_job.py work/render-job [--set item5|hair|strands|all|bake]
Writes <out>/uniform.hdr (a constant 1.0 latitude-longitude map for Iray's dome) and <out>/job.json (the characters,
read only from the user's library, and the render settings). Nothing here is Daz content. The default set is item5
(the characters of plan item 5); hair is plan item 8.2's card hair and shell on Genesis 9; strands is its dForce hair on
Genesis 9 and Strand-Based Hair on Genesis 8 Female; bake is plan item 8.3's displacement maps on Genesis 9 (a sky,
sky.hdr, instead of the uniform dome; see tests/blender/bake_live.py).
A case may list its `shots` (body, face, eyes, back, torso; body is needed for plan item 5's checks: its background
calibrates the exposure) and its `checks` (eyes, lashes, hair; `hair` is a regular expression for the objects that make
up the hair region).
"""

import json
import math
import os
import sys

LIB = "C:/Users/Public/Documents/My DAZ 3D Library"

CASES = [
    {
        "name": "g9-laura",
        "figure": LIB + "/People/Genesis 9/Genesis 9.duf",
        "presets": [LIB + "/People/Genesis 9/Characters/Daz Originals/Laura G9/Materials/Laura G9 All MAT.duf"],
        "eyes": ["l_eye", "r_eye"],
    },
    {
        # stands in for the Genesis 8 character of plan item 5 (Genesis 8 base not installed; user's choice 2026-12-05)
        "name": "g3f-genevieve7",
        "figure": LIB + "/People/Genesis 3 Female/Characters/Genevieve 7.duf",
        "presets": [LIB + "/People/Genesis 3 Female/Materials/Genevieve 7/Iray/Genevieve 7 All Maps.duf"],
        "eyes": ["lEye", "rEye"],
    },
]

G9 = LIB + "/People/Genesis 9/Genesis 9.duf"
G9_HAIR = LIB + "/People/Genesis 9/Hair/"
HAIR_CASES = [
    {
        # mesh hair, Blended Dual Lobe Hair cards over an Iray Uber cap
        "name": "g9-mavick",
        "figure": G9,
        "presets": [G9_HAIR + "Daz Originals/Mavick Hair and Beard/Mavick Hair.duf"],
        "eyes": ["l_eye", "r_eye"],
        "shots": ["body", "face", "back"],
        "checks": ["hair"],
        "hair": "(?i)mavick",
    },
    {
        "name": "g9-eirgrid",
        "figure": G9,
        "presets": [G9_HAIR + "Daz Originals/Eirgrid Hair/Eirgrid Hair G9.duf"],
        "eyes": ["l_eye", "r_eye"],
        "shots": ["body", "face", "back"],
        "checks": ["hair"],
        "hair": "(?i)eirgrid",
    },
    {
        # a geometry shell on the body (plan item 8.2 shells)
        "name": "g9-shaved",
        "figure": G9,
        "presets": [G9_HAIR + "bluejaunte/BJ Shaved Hair V3/BJ Shaved Hair V3.duf"],
        "eyes": ["l_eye", "r_eye"],
        "shots": ["body", "face", "back"],
        "checks": ["hair"],
        "hair": "(?i)shaved",
    },
]
STRAND_CASES = [
    {
        # dForce hair: the render strands Daz generates, imported as hair curves (plan item 8.2 strands)
        "name": "g9-pixie",
        "figure": G9,
        "presets": [G9_HAIR + "Daz Originals/Base Hair/G9 Base dForce Pixie Hair.duf"],
        "eyes": ["l_eye", "r_eye"],
        "shots": ["body", "face", "back"],
        "checks": ["hair"],
        "hair": "(?i)pixie",
    },
    {
        # Strand-Based Hair; the file brings Genesis 8 Female with it
        "name": "g8f-mohawk",
        "figure": LIB + "/People/Genesis 8 Female/Hair/Strand-Based Hair Samples/G8F Strand-Based Hair Mohawk.duf",
        "presets": [],
        "eyes": ["lEye", "rEye"],
        "shots": ["body", "face", "back"],
        "checks": ["hair"],
        "hair": "(?i)mohawk",
    },
]
BAKE_CASES = [
    {
        # plan item 8.3, Blender to Daz: Genesis 9 at High Resolution with its HD morphs, the belly in close-up, exported
        # with its HD shape; tests/blender/bake_live.py sculpts and bakes, then writes the second job (this case loading
        # its blender_to_daz package, nothing exported)
        "name": "g9-bake",
        "figure": G9,
        "presets": [],
        "eyes": ["l_eye", "r_eye"],
        "shots": ["torso"],
        "checks": [],
        "keepResolution": True,
        "hd": True,
    },
]

SETS = {"item5": CASES, "hair": HAIR_CASES, "strands": STRAND_CASES, "all": CASES + HAIR_CASES + STRAND_CASES,
        "bake": BAKE_CASES}


def write_constant_hdr(path, width=16, height=8):
    """Radiance RGBE, flat scanlines (allowed below width 8 or when a line does not start with 2, 2): 1.0 everywhere."""
    pixel = bytes((128, 128, 128, 129))  # mantissa 128, exponent 129: 128 * 2^(129 - 136) = 1.0
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {height} +X {width}\n".encode("ascii"))
        f.write(pixel * (width * height))


def _rgbe(v):
    if v <= 1e-32:
        return bytes((0, 0, 0, 0))
    m, e = math.frexp(v)  # v = m * 2^e, 0.5 <= m < 1
    b = min(255, int(m * 256.0))
    return bytes((b, b, b, e + 128))


def sky_radiance(elevation):
    """Grey sky of the bake set: dim at and below the horizon, bright towards the zenith, the same all around (no
    azimuth to line up between Iray's dome and Blender's world), so bumps are lit from above."""
    return 0.15 + 1.6 * max(0.0, math.sin(elevation)) ** 3


def write_sky_hdr(path, width=64, height=32):
    """Radiance RGBE latitude-longitude map of sky_radiance(), flat scanlines (no line starts with 2, 2)."""
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {height} +X {width}\n".encode("ascii"))
        for row in range(height):
            elevation = math.pi / 2 - (row + 0.5) / height * math.pi
            f.write(_rgbe(sky_radiance(elevation)) * width)


def main(argv):
    which = "item5"
    if len(argv) == 3 and argv[1] == "--set" and argv[2] in SETS:
        which = argv[2]
    elif len(argv) != 1:
        print(__doc__)
        return 2
    cases = SETS[which]
    out = os.path.abspath(argv[0])
    os.makedirs(out, exist_ok=True)
    if which == "bake":
        hdr = os.path.join(out, "sky.hdr")
        write_sky_hdr(hdr)
    else:
        hdr = os.path.join(out, "uniform.hdr")
        write_constant_hdr(hdr)
    missing = [p for c in cases for p in [c["figure"], *c["presets"]] if not os.path.isfile(p)]
    if missing:
        print("not installed:", *missing, sep="\n  ")
        return 1
    job = {
        "hdr": hdr.replace("\\", "/"),
        # dome radiance; the visible background then calibrates both renderers (below 1, so nothing clips)
        "environment": 0.75,
        # Iray's tone mapper at Film ISO 0 scales by about 2.0e4 x cm2 Factor (measured with the job's "calibrate"
        # list on DS 6.26.2026.30901: linear from 1e-5 to 6e-5; 5e-5 gave the dome 0.7514 for 0.75)
        "cm2Factor": 5e-5,
        "size": 512,
        "maxSamples": 400,
        "maxTimeSec": 90,
        "cases": cases,
    }
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(os.path.join(out, "job.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
