# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan items 5 and 8.2 acceptance: writes the job for tests/daz/render_compare.dsa.

Run: python -I tests/daz/make_render_job.py work/render-job [--set item5|hair|strands|all|bake|swatches]
Writes <out>/uniform.hdr (a constant 1.0 latitude-longitude map for Iray's dome) and <out>/job.json (the characters,
read only from the user's library, and the render settings). Nothing here is Daz content. The default set is item5
(the characters of plan item 5); hair is plan item 8.2's card hair and shell on Genesis 9; strands is its dForce hair on
Genesis 9 and Strand-Based Hair on Genesis 8 Female; bake is plan item 8.3's displacement maps on Genesis 9 (a sky,
sky.hdr, instead of the uniform dome; see tests/blender/bake_live.py). swatches is plan item 18.1's material swatches:
spheres, slabs and plates written here as OBJ (with the bump plates' height maps as PNG), each shaded in Daz with
Daz's own Iray Uber or PBRSkin shader preset and the properties listed below, rendered on its own camera under the
uniform dome or the sky, in up to three versions (full, specular layers off, volume made absorbing).
A case may list its `shots` (body, face, eyes, back, torso; body is needed for plan item 5's checks: its background
calibrates the exposure) and its `checks` (eyes, lashes, hair, skin; `hair` is a regular expression for the objects
that make up the hair region; skin, plan item 18, also gets the sky for a cheek close-up that measures bump detail).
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
        "checks": ["eyes", "lashes", "skin"],  # skin: plan item 18 (tests/blender/render_compare.py)
    },
    {
        # stands in for the Genesis 8 character of plan item 5 (Genesis 8 base not installed; user's choice 2026-12-05)
        "name": "g3f-genevieve7",
        "figure": LIB + "/People/Genesis 3 Female/Characters/Genevieve 7.duf",
        "presets": [LIB + "/People/Genesis 3 Female/Materials/Genevieve 7/Iray/Genevieve 7 All Maps.duf"],
        "eyes": ["lEye", "rEye"],
        "checks": ["eyes", "lashes", "skin"],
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
        "bake": BAKE_CASES, "swatches": []}

# ---- plan item 18.1: swatches, generated here (geometry, height maps), shaded with Daz's own shader presets

UBER = LIB + "/Shader Presets/Iray/DAZ Uber/!Iray Uber Base.duf"
PBRSKIN = LIB + "/Shader Presets/Iray/Daz PBRSkin/Daz Iray PBRSkin.duf"
GREY = (0.5, 0.5, 0.5)
SKIN = (0.6, 0.35, 0.3)
COMMON = {"Smooth": True, "Angle": 89.9}
UBER_PLAIN = dict(COMMON, **{"Base Mixing": "PBR Metallicity/Roughness", "Base Color": GREY, "Metallicity": 0.0,
                             "Glossy Layered Weight": 0.0, "Top Coat Weight": 0.0, "Dual Lobe Specular Weight": 0.0,
                             "Translucency Weight": 0.0, "Refraction Weight": 0.0, "Thin Walled": False,
                             "Cutout Opacity": 1.0, "Base Bump": 0.0})
# an Iray Uber skin as Genesis 3/8 characters have it (Genevieve 7's Face, constants instead of maps)
UBER_SKIN = dict(UBER_PLAIN, **{"Base Color": SKIN, "Translucency Weight": 0.5,
                                "Translucency Color": (0.465, 0.03, 0.017), "Transmitted Color": (0.47, 0.673, 0.673),
                                "Transmitted Measurement Distance": 10.0, "SSS Mode": "Mono", "SSS Amount": 2.07,
                                "Scattering Measurement Distance": 0.75, "SSS Direction": -0.65})
# a PBRSkin as Genesis 9 has it (its Head, constants instead of maps)
PBR_SKIN = dict(COMMON, **{"Base Color": SKIN, "Diffuse Enable": True, "Makeup Enable": False,
                           "Metallicity Enable": False, "Translucency Enable": True, "Translucency Weight": 0.85,
                           "Translucency Color": (1.0, 1.0, 1.0), "Transmission Enable": True,
                           "Transmitted Color": (0.949, 0.201, 0.101), "Transmitted Measurement Distance": 0.1,
                           "SSS Enable": True, "SSS Color": (0.947, 0.44, 0.539),
                           "Scattering Measurement Distance": 0.015, "SSS Direction": -0.7,
                           "Dual Lobe Specular Enable": True, "Dual Lobe Specular Weight": 1.0,
                           "Dual Lobe Specular Reflectivity": 0.5, "Specular Lobe 1 Roughness": 0.6,
                           "Specular Lobe 2 Roughness Mult": 0.55, "Dual Lobe Specular Roughness Mult": 1.0,
                           "Dual Lobe Specular Ratio": 0.15, "Specular Occlusion Enable": True,
                           "Specular Occlusion Grazing": 0.1, "Specular Occusion Facing": 0.6,  # Daz's own spelling
                           "Top Coat Enable": True, "Top Coat Weight": 0.25, "Top Coat Reflectivity": 0.5,
                           "Top Coat Roughness": 0.3, "Bump Enable": False, "Detail Enable": False})
SKIN_SLAB = dict(PBR_SKIN, **{"Dual Lobe Specular Enable": False, "Top Coat Enable": False})
F, NS, NT = "full", "nospec", "notrans"
SWATCHES = [
    # name, geometry, shader, properties, lighting (uniform dome or sky), the renders it gets
    ("uber-diffuse", "sphere", "uber", dict(UBER_PLAIN, **{"Base Color": SKIN}), "uniform", (F,)),
    ("uber-scatter-only", "sphere", "uber", dict(UBER_SKIN, **{"Base Color Effect": "Scatter Only"}), "uniform",
     (F, NT)),
    ("uber-scatter-transmit", "sphere", "uber", dict(UBER_SKIN, **{"Base Color Effect": "Scatter & Transmit"}),
     "uniform", (F, NT)),
    ("uber-scatter-transmit-intensity", "sphere", "uber",
     dict(UBER_SKIN, **{"Base Color Effect": "Scatter & Transmit Intensity"}), "uniform", (F, NT)),
    ("uber-glossy", "sphere", "uber", dict(UBER_PLAIN, **{"Glossy Layered Weight": 1.0, "Glossy Reflectivity": 0.5,
                                                          "Glossy Roughness": 0.3}), "uniform", (F, NS)),
    ("uber-glossy-half", "sphere", "uber", dict(UBER_PLAIN, **{"Glossy Layered Weight": 0.5, "Glossy Reflectivity": 0.5,
                                                               "Glossy Roughness": 0.3}), "uniform", (F, NS)),
    ("uber-topcoat", "sphere", "uber", dict(UBER_PLAIN, **{"Top Coat Weight": 0.5,
                                                           "Top Coat Layering Mode": "Reflectivity",
                                                           "Reflectivity": 0.5, "Top Coat Roughness": 0.2}),
     "uniform", (F, NS)),
    ("uber-dual-lobe", "sphere", "uber", dict(UBER_PLAIN, **{"Dual Lobe Specular Weight": 1.0,
                                                             "Dual Lobe Specular Reflectivity": 0.5,
                                                             "Specular Lobe 1 Roughness": 0.2,
                                                             "Specular Lobe 2 Roughness": 0.6,
                                                             "Dual Lobe Specular Ratio": 0.25}), "uniform", (F, NS)),
    # plan item 18.2: how much a specular layer darkens what lies under it in Iray, against roughness and reflectivity
    ("uber-glossy-rough", "sphere", "uber", dict(UBER_PLAIN, **{"Glossy Layered Weight": 1.0, "Glossy Reflectivity": 0.5,
                                                                "Glossy Roughness": 0.6}), "uniform", (F, NS)),
    ("uber-glossy-bright", "sphere", "uber", dict(UBER_PLAIN, **{"Glossy Layered Weight": 1.0,
                                                                 "Glossy Reflectivity": 1.0, "Glossy Roughness": 0.3}),
     "uniform", (F, NS)),
    ("pbrskin", "sphere", "pbrskin", PBR_SKIN, "uniform", (F, NS, NT)),
    ("pbrskin-no-occlusion", "sphere", "pbrskin", dict(PBR_SKIN, **{"Specular Occlusion Enable": False}), "uniform",
     (F, NS)),
    # and over a volume or over plain diffuse (dual lobe only: no occlusion, no top coat)
    ("pbrskin-no-coat", "sphere", "pbrskin", dict(PBR_SKIN, **{"Specular Occlusion Enable": False,
                                                               "Top Coat Enable": False}), "uniform", (F, NS)),
    ("pbrskin-opaque", "sphere", "pbrskin", dict(PBR_SKIN, **{"Specular Occlusion Enable": False,
                                                              "Top Coat Enable": False, "Translucency Enable": False}),
     "uniform", (F, NS)),
    ("pbrskin-slab-3mm", "slab3", "pbrskin", SKIN_SLAB, "uniform", (F, NT)),
    ("pbrskin-slab-10mm", "slab10", "pbrskin", SKIN_SLAB, "uniform", (F, NT)),
    ("uber-slab-3mm", "slab3", "uber", dict(UBER_SKIN, **{"Base Color Effect": "Scatter Only"}), "uniform", (F, NT)),
    # the same stripes in cm from maps of two pixel densities (Iray's bump is taken to scale with the map's pixel
    # size, plan item 18 research), under the sky so that slopes show
    ("bump-128", "plate", "uber", dict(UBER_PLAIN, **{"Base Bump": 1.0, "Base Bump map": "stripes-128.png"}), "sky",
     (F,)),
    ("bump-512", "plate", "uber", dict(UBER_PLAIN, **{"Base Bump": 1.0, "Base Bump map": "stripes-512.png"}), "sky",
     (F,)),
    ("flat", "plate", "uber", UBER_PLAIN, "sky", (F,)),
]
# The separate renders. nospec: every specular layer off. notrans: the volume under a translucent surface made fully
# absorbing (nothing that enters comes back), which keeps the surface's own weights, so the render shows only what the
# surface reflects (with Scatter & Transmit, how Iray weights the diffuse lobe).
ABSORBING = {"Transmitted Color": (0.001, 0.001, 0.001), "Transmitted Measurement Distance": 0.01}
VARIANTS = {
    F: {"uber": {}, "pbrskin": {}},
    NS: {"uber": {"Glossy Layered Weight": 0.0, "Top Coat Weight": 0.0, "Dual Lobe Specular Weight": 0.0},
         "pbrskin": {"Dual Lobe Specular Enable": False, "Top Coat Enable": False}},
    NT: {"uber": ABSORBING, "pbrskin": ABSORBING},
}
SPACING = 40.0  # cm between swatches: a neighbour then covers under 1 % of the sky a swatch sees
DISTANCE = {"sphere": 60.0, "slab3": 60.0, "slab10": 60.0, "plate": 35.0}  # camera to swatch, cm (85 mm lens)
SWATCH_SIZE = 256
SPHERE_RADIUS = 5.0  # cm
PLATE = 10.0  # cm, the plates' and slabs' side
STRIPES = 8  # cycles of the bump stripes across a plate


def write_obj(path, verts, uvs, faces):
    """faces: lists of (vertex index, uv index), 0-based. One material group."""
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("# generated by tests/daz/make_render_job.py (plan item 18.1)\n")
        for v in verts:
            f.write("v %.6f %.6f %.6f\n" % v)
        for t in uvs:
            f.write("vt %.6f %.6f\n" % t)
        f.write("g swatch\nusemtl swatch\n")
        for face in faces:
            f.write("f " + " ".join(f"{a + 1}/{b + 1}" for a, b in face) + "\n")


def sphere(radius, seg=96, rings=48):
    verts, uvs, faces = [], [], []
    for r in range(rings + 1):
        theta = math.pi * r / rings
        for s in range(seg + 1):
            phi = 2.0 * math.pi * s / seg
            verts.append((radius * math.sin(theta) * math.cos(phi), radius * math.cos(theta),
                          radius * math.sin(theta) * math.sin(phi)))
            uvs.append((s / seg, 1.0 - r / rings))
    for r in range(rings):
        for s in range(seg):
            a, b = r * (seg + 1) + s, (r + 1) * (seg + 1) + s
            quad = [a, a + 1, b + 1, b]  # counter-clockwise seen from outside
            if r == 0:
                quad = [a, b + 1, b]  # triangles at the poles (a ring of one point)
            elif r == rings - 1:
                quad = [a, a + 1, b]
            faces.append([(k, k) for k in quad])
    return verts, uvs, faces


def box(width, height, depth):
    """A closed box centred at the origin, faces counter-clockwise seen from outside, each face with its own vertices
    (the importer shades everything smooth: shared corners would bend the faces' normals), every face carrying the
    whole UV square."""
    x, y, z = width / 2, height / 2, depth / 2
    corners = [(-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z), (-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z)]
    quads = [(0, 1, 2, 3), (5, 4, 7, 6), (4, 0, 3, 7), (1, 5, 6, 2), (3, 2, 6, 7), (4, 5, 1, 0)]
    verts = [corners[i] for q in quads for i in q]
    uvs = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    faces = [[(4 * f + k, k) for k in range(4)] for f in range(len(quads))]
    return verts, uvs, faces


def plate(width):
    x = width / 2
    return [(-x, -x, 0.0), (x, -x, 0.0), (x, x, 0.0), (-x, x, 0.0)], [(0, 0), (1, 0), (1, 1), (0, 1)], \
        [[(0, 0), (1, 1), (2, 2), (3, 3)]]


def write_png_grey(path, rows):
    """8-bit greyscale PNG (rows of 0-255 ints), standard library only."""
    import struct
    import zlib
    h, w = len(rows), len(rows[0])
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def stripes(size):
    """Height map: STRIPES horizontal sine stripes (height varies along v), mid-grey on average."""
    return [[int(round(127.5 + 127.5 * math.sin(2.0 * math.pi * STRIPES * (r + 0.5) / size)))] * size
            for r in range(size)]


def write_swatches(out):
    geo = {"sphere": sphere(SPHERE_RADIUS), "slab3": box(PLATE, PLATE, 0.3), "slab10": box(PLATE, PLATE, 1.0),
           "plate": plate(PLATE)}
    for name, (v, t, f) in geo.items():
        write_obj(os.path.join(out, f"{name}.obj"), v, t, f)
    for size in (128, 512):
        write_png_grey(os.path.join(out, f"stripes-{size}.png"), stripes(size))
    swatches = []
    for i, (name, shape, shader, props, light, variants) in enumerate(SWATCHES):
        props = dict(props)
        maps = {k[:-4]: os.path.join(out, props.pop(k)).replace("\\", "/") for k in list(props) if k.endswith(" map")}
        x = SPACING * (i - (len(SWATCHES) - 1) / 2)
        swatches.append({"name": name, "geometry": os.path.join(out, f"{shape}.obj").replace("\\", "/"),
                         "shader": shader, "preset": UBER if shader == "uber" else PBRSKIN,
                         "properties": {k: list(v) if isinstance(v, tuple) else v for k, v in props.items()},
                         "maps": maps, "light": light, "variants": list(variants), "position": [x, 0.0, 0.0],
                         "camera": {"pos": [x, 0.0, DISTANCE[shape]], "focal": 85}})
    variants = {v: {s: {k: list(x) if isinstance(x, tuple) else x for k, x in o.items()} for s, o in by.items()}
                for v, by in VARIANTS.items()}
    return {"swatches": swatches, "variants": variants, "swatchSize": SWATCH_SIZE,
            "pixelSizeCm": {"bump-128": PLATE / 128, "bump-512": PLATE / 512}}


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
    sky = os.path.join(out, "sky.hdr")
    # the sky: the bake set's dome, the swatches' bump plates and the skin cases' cheek close-up (plan item 18.1)
    skin = any("skin" in c.get("checks", ()) for c in cases)
    if which in ("bake", "swatches") or skin:
        write_sky_hdr(sky)
    if which == "bake":
        hdr = sky
    else:
        hdr = os.path.join(out, "uniform.hdr")
        write_constant_hdr(hdr)
    extra = {}
    if which == "swatches":
        extra = write_swatches(out)
    if which == "swatches" or skin:
        extra["skyHdr"] = sky.replace("\\", "/")
    missing = [p for c in cases for p in [c["figure"], *c["presets"]] if not os.path.isfile(p)]
    missing += [p for p in (UBER, PBRSKIN) if which == "swatches" and not os.path.isfile(p)]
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
        **extra,
    }
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(os.path.join(out, "job.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
