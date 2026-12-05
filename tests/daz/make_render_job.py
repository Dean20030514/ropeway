"""Plan item 5 acceptance: writes the job for tests/daz/render_compare.dsa.

Run: python -I tests/daz/make_render_job.py work/render-job
Writes <out>/uniform.hdr (a constant 1.0 latitude-longitude map for Iray's dome) and <out>/job.json (the characters,
read only from the user's library, and the render settings). Nothing here is Daz content.
"""

import json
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


def write_constant_hdr(path, width=16, height=8):
    """Radiance RGBE, flat scanlines (allowed below width 8 or when a line does not start with 2, 2): 1.0 everywhere."""
    pixel = bytes((128, 128, 128, 129))  # mantissa 128, exponent 129: 128 * 2^(129 - 136) = 1.0
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {height} +X {width}\n".encode("ascii"))
        f.write(pixel * (width * height))


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    out = os.path.abspath(argv[0])
    os.makedirs(out, exist_ok=True)
    hdr = os.path.join(out, "uniform.hdr")
    write_constant_hdr(hdr)
    missing = [p for c in CASES for p in [c["figure"], *c["presets"]] if not os.path.isfile(p)]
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
        "cases": CASES,
    }
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(os.path.join(out, "job.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
