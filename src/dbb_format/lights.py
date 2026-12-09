# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender (Cycles) lights, world and
exposure that light a scene as much (plan item 19.2; format/SPEC.md "Lights and environment").

One unit ties both sides: Blender's world strength 1 (radiance 1) is Daz's dome at Environment Intensity 1 with a
white map. Everything else is measured against that dome with tests/daz/light_compare.dsa (Iray renders of a grey
plane, DS 6.26; platform-facts.md "Lights") and tests/blender/light_units.py (Cycles' own units):

- An Iray light of 1 lux lights a surface as Blender's irradiance `LUX` does (a distant light of Flux 1 at normal
  incidence; area, sphere and point lights agree within 1%).
- Photometric lights: `flux` lumen times `intensity` (Intensity Scale is ignored). A point light (Light Geometry
  Point) gives `POINT_FLUX` times what an isotropic light of that flux would (Iray's diffuse EDF on a point: Phi/pi
  in every direction); sphere, disc and rectangle emit their flux once, from one side (Two Sided: each side does).
- Not photometric: Intensity x Intensity Scale is candela on the light's axis: a point or sphere light shines that
  in every direction, a disc or rectangle that on its axis as a Lambertian emitter (flux pi times that), a distant
  light that many lux; a cylinder shines as a point light. A spot light emits `SPOT_PLAIN` x pi x Intensity
  lumen (its Intensity Scale and Light Geometry change nothing), spread as a photometric spot of exponent
  `SPOT_PLAIN_EXPONENT` whatever its Beam Exponent. No temperature applies.
- A cylinder (photometric): an open tube along the light's X, 2 x Width long and Height across, its flux shining out
  of its side as a Lambertian emitter (Blender: an emitting mesh).
- A photometric spot light with a Light Geometry: every point of its rectangle or disc shines as the spot does (Blender: an area
  light whose emission follows the spot's profile over cos t); a sphere or cylinder spot as a rectangle, fitted.
- Colour and temperature tint, never dim: the light's linear colour (the package holds Daz's 8-bit colours linear)
  times its temperature's colour, scaled back to luminance 1 (Color [0.5, 0.5, 0.5] lights as white does).
- A spot light's intensity at angle t from its axis is I0 ((cos t - cos a) / (1 - cos a))^e inside its half spread a
  (the MDL spot EDF, Beam Exponent e; Beam Distribution changes nothing), normalized to its flux:
  I0 = Phi (e + 1) / (2 pi (1 - cos a)).
- The dome's map: a view direction d sees the map where Daz's (u, v) has the direction M d, M = Ry(-oy) Rx(-ox)
  Rz(-oz) Ry(rotation) (Dome Orientation X/Y/Z, Dome Rotation; degrees); with M the identity Daz and Blender read an
  equirectangular map at the same place once the axes are converted.
- The sun of Sun-Sky Only: the position of the sun at the SS Day (Julian day number), SS Time (local seconds) and SS
  UTC Offset, seen from SS Latitude and Longitude, with Daz's -Z north and +X east (`sun_direction`).
- The sun and sky: Blender's sky texture (Multiple Scattering) at `sky_strength`, its sky and its sun disc each scaled
  per channel by what Iray's gives the plane at that sun elevation (`SKY_TABLE`, SS Haze 0); SS Sun Disk Intensity
  scales the sun.
- The tone mapper scales a pixel by `exposure_scale` per unit of radiance; Blender's exposure is log2 of it.
"""

import math

LUX = 5.06e-5  # Blender irradiance per lux (distant 5.063e-5, rectangle/disc/sphere 5.03-5.09e-5, point 5.052e-5)
POINT_FLUX = 4.0  # an Iray point light's emission over an isotropic light's of the same flux
SPOT_PLAIN = 1000.0  # a non-photometric spot light's lumen over pi x Intensity (Intensity Scale ignored: 1 and 2)
SPOT_PLAIN_EXPONENT = 4.0  # ... and its falloff whatever its Beam Exponent (1, 4, 20 alike at 30-120 degrees)
PLAIN_AREA = 1.05  # a non-photometric area light's flux over pi x its candela (rectangles 20x20 to 60x60 cm and a
# 40 cm disc: 1.008 to 1.11, larger ones brighter; within 6% of this)
# a sphere or cylinder spot light as a Height x Height or Width x Height rectangle spot at this share of its power
# (fitted at 60 degrees, exponent 4, 100 cm: centre and profile within 4%)
SPOT_SHAPE_POWER = {"sphere": 0.93, "cylinder": 0.87}
EMISSION_CD = 1.5955e-5  # Blender emission strength (radiance) per cd/m^2 of Iray Uber's Luminance
EMISSION_UNITS = {"cd/m^2": 1.0, "kcd/m^2": 1000.0, "cd/ft^2": 10.7639, "cd/cm^2": 10000.0}
TONE_ISO = 2.688  # pixel per unit radiance at ISO 100, Shutter Speed 128 (1/x), F/Stop 8, cm^2 Factor 1; scales
# with ISO x cm2 / (t N^2)
TONE_ISO0 = 19980.0  # ... at Film ISO 0, whatever the shutter and f-stop, times cm^2 Factor (about 1 / LUX: cd/m^2)
TONE_OFF = 19800.0  # ... with Tone Mapping off: the same scale, written without gamma (8-bit, within 2%)
# Cycles turns an IES file's candela into 4 pi / 177.83 W (intern/cycles/util/ies.cpp); Iray scales a profile to the
# flux of a physical source (platform-facts.md "Lights and environment")
IES_K = 177.83
# Blender sky strength (Multiple Scattering) for Daz's sun and sky at SS Multiplier 0.10132, before SKY_TABLE
SKY_K = 0.0424
SKY_MULTIPLIER = 0.10132  # Daz's default SS Multiplier
# Iray's sun and sky over Blender's at SKY_K, per channel: (sun elevation in degrees, the sky alone (the texture
# without its sun disc), the sun alone (the disc)), what each gives the plane (Iray: SS Sun Disk Intensity 0 for the
# sky alone; runs 20261209-071125, -072751 and -073438-Light, SS Haze 0; the elevation alone decides: days and
# latitudes agree). At 2 degrees the sun is under 1% of the light: its row repeats 4 degrees'. Under 2 degrees not
# measured (Iray clipped)
SKY_TABLE = (
    (2.0, (8.091, 7.211, 5.258), (0.248, 0.374, 0.689)),
    (4.0, (6.054, 4.951, 3.727), (0.248, 0.374, 0.689)),
    (7.11, (4.722, 3.647, 2.801), (0.405, 0.516, 0.702)),
    (10.0, (4.123, 3.153, 2.488), (0.476, 0.587, 0.740)),
    (12.62, (3.783, 2.936, 2.412), (0.548, 0.648, 0.786)),
    (16.0, (3.507, 2.778, 2.392), (0.584, 0.681, 0.784)),
    (20.8, (3.198, 2.645, 2.445), (0.641, 0.734, 0.828)),
    (23.13, (3.116, 2.612, 2.479), (0.658, 0.755, 0.832)),
    (27.0, (2.964, 2.549, 2.497), (0.680, 0.771, 0.840)),
    (31.84, (2.807, 2.472, 2.503), (0.705, 0.797, 0.862)),
    (34.73, (2.714, 2.428, 2.484), (0.716, 0.802, 0.864)),
    (39.93, (2.607, 2.353, 2.428), (0.728, 0.817, 0.870)),
    (44.96, (2.500, 2.276, 2.339), (0.742, 0.827, 0.876)),
    (50.0, (2.407, 2.188, 2.243), (0.743, 0.829, 0.872)),
    (54.31, (2.321, 2.113, 2.139), (0.753, 0.835, 0.889)),
    (62.0, (2.197, 2.007, 1.988), (0.764, 0.846, 0.882)),
    (72.67, (2.089, 1.887, 1.850), (0.765, 0.850, 0.884)),
    (80.0, (2.074, 1.889, 1.854), (0.769, 0.853, 0.889)),
    (88.0, (2.156, 2.018, 2.107), (0.773, 0.852, 0.898)),
)


def luminance(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def linear_color(color):
    """A light's `color` (linear, as the package holds Daz's 8-bit colours), never negative."""
    return [max(0.0, float(c)) for c in color]


def _lobe(x, mu, s1, s2):
    t = (x - mu) / (s1 if x < mu else s2)
    return math.exp(-0.5 * t * t)


def _cie_xyz(nm):
    """CIE 1931 2-degree colour matching functions, multi-lobe fit (Wyman, Sloan, Shirley 2013)."""
    x = 1.056 * _lobe(nm, 599.8, 37.9, 31.0) + 0.362 * _lobe(nm, 442.0, 16.0, 26.7) - 0.065 * _lobe(nm, 501.1, 20.4, 26.2)
    y = 0.821 * _lobe(nm, 568.8, 46.9, 40.5) + 0.286 * _lobe(nm, 530.9, 16.3, 31.1)
    z = 1.217 * _lobe(nm, 437.0, 11.8, 36.0) + 0.681 * _lobe(nm, 459.0, 26.0, 13.8)
    return x, y, z


def temperature_rgb(kelvin):
    """A black body's colour at `kelvin` in linear Rec.709, luminance 1 (Iray's and Blender's light temperature agree
    with it within 1%; platform-facts.md "Lights")."""
    t = max(800.0, float(kelvin))
    X = Y = Z = 0.0
    for nm in range(380, 781, 5):
        lam = nm * 1e-9
        b = 1.0 / (lam ** 5 * (math.exp(1.4388e-2 / (lam * t)) - 1.0))
        x, y, z = _cie_xyz(nm)
        X, Y, Z = X + b * x, Y + b * y, Z + b * z
    r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z
    g = -0.9689 * X + 1.8758 * Y + 0.0415 * Z
    bl = 0.0557 * X - 0.2040 * Y + 1.0570 * Z
    rgb = [max(0.0, r), max(0.0, g), max(0.0, bl)]
    lum = luminance(rgb)
    return [c / lum for c in rgb]


def light_rgb(light):
    """The colour a Light record shines with (linear, luminance 1): its colour, times its temperature's when
    photometric, scaled to luminance 1. A black colour shines white, as in Iray."""
    rgb = linear_color(light["color"])
    if light["photometric"]:
        t = temperature_rgb(light["temperature"])
        rgb = [rgb[i] * t[i] for i in range(3)]
    lum = luminance(rgb)
    return [c / lum for c in rgb] if lum > 1e-12 else [1.0, 1.0, 1.0]


def flux(light):
    """Lumen a photometric Light record emits as Iray counts them (a distant light: lux on a surface facing it), or
    a non-photometric spot light's equivalent; None for other non-photometric lights (candela: `candela`)."""
    if light["photometric"]:
        return light["flux"] * light["intensity"]
    if light["kind"] == "spot":
        return SPOT_PLAIN * math.pi * light["intensity"]
    if light["kind"] == "distant":
        return candela(light)
    return None


def candela(light):
    """A non-photometric light's Intensity x Intensity Scale (candela on its axis; a distant light's lux)."""
    return light["intensity"] * light["intensity_scale"]


def spot_cos(light):
    """cos of a spot light's half spread (at least 0.05 degrees)."""
    return math.cos(math.radians(max(0.1, light["spread_angle"]) / 2.0))


def spot_profile(light, angle):
    """A spot light's intensity at `angle` degrees from its axis over its intensity on the axis."""
    ca = spot_cos(light)
    c = math.cos(math.radians(angle))
    if c <= ca:
        return 0.0
    return ((c - ca) / (1.0 - ca)) ** spot_exponent(light)


def spot_exponent(light):
    """The exponent of a spot light's falloff: its Beam Exponent, or SPOT_PLAIN_EXPONENT when not photometric."""
    return light["beam_exponent"] if light["photometric"] else SPOT_PLAIN_EXPONENT


def blender_light(light):
    """The Blender light for a Light record: a dict with `type` (POINT, SPOT, SUN, AREA, or TUBE: an emitting mesh,
    Blender has no such light), `energy` (W, or the sun's strength, for a light of luminance-1 colour `rgb`), `rgb`,
    `temperature` (None: use rgb as it is), and as the type needs `shape`, `size`, `size_y` (m), `radius` (m),
    `spot_size` (radians), `spot_cos` and `beam_exponent` (the profile the importer gives the spot's emission),
    `spot_area` (an area light shining as a spot: the profile by the direction it shines in, over cos t), `length` and
    `diameter` (m, a tube along the light's X), `back` (Two Sided: an area light's back, a tube's inside),
    `approximate` (a message: Blender has no such light)."""
    phi = flux(light)
    plain = None if light["photometric"] else candela(light)
    out = {"rgb": light_rgb(light), "temperature": None, "approximate": None, "back": False, "spot_area": False}
    if light["photometric"]:
        # the importer may use Blender's own temperature (the same colour): rgb is then the colour alone
        rgb = linear_color(light["color"])
        t = temperature_rgb(light["temperature"])
        lum = luminance([rgb[i] * t[i] for i in range(3)])
        if lum > 1e-12:
            out["temperature"] = light["temperature"]
            out["color_only"] = [c / lum for c in rgb]
    width, height = light["width"] / 100.0, light["height"] / 100.0
    if light["kind"] == "distant":
        out.update(type="SUN", energy=LUX * phi)  # Blender's sun strength is irradiance
        return out
    shape = light["shape"]
    if light["kind"] == "spot" and plain is not None:  # Iray renders a non-photometric spot as a point spot
        shape = "point"
    if light["kind"] == "spot":
        ca = spot_cos(light)
        e = spot_exponent(light)
        # Blender's spot shines P / (4 pi) on its axis (as a point light); Iray's I0 = phi (e + 1) / (2 pi (1 - cos a))
        energy = 2.0 * LUX * phi * (e + 1.0) / (1.0 - ca)
        out.update(spot_cos=ca, beam_exponent=e)
        if shape == "point":
            out.update(type="SPOT", energy=energy, radius=0.0, spot_size=2.0 * math.acos(ca))
            return out
        # every point of the area shines as the spot does: an area light of power P shines P cos t / pi, so its
        # emission is the profile over cos t and P = pi I0
        size = {"rectangle": (width, height), "disc": (height, height), "sphere": (height, height),
                "cylinder": (width, height)}[shape]
        out.update(type="AREA", energy=SPOT_SHAPE_POWER.get(shape, 1.0) * energy / 4.0, spot_area=True,
                   shape="DISK" if shape == "disc" else "RECTANGLE", size=size[0], size_y=size[1])
        if shape in SPOT_SHAPE_POWER:
            out["approximate"] = f"a {shape} spot light becomes a rectangular spot light"
        return out
    if shape in ("point", "sphere") or (shape == "cylinder" and plain is not None):
        # Blender's point light shines P / (4 pi) every way; Iray's photometric point Phi / pi, its sphere Phi / (4 pi);
        # a non-photometric cylinder shines as a point light whatever its size
        if shape == "cylinder":
            shape = "point"
        if plain is not None:
            energy = 4.0 * math.pi * LUX * plain
        else:
            energy = (POINT_FLUX if shape == "point" else 1.0) * LUX * phi
        out.update(type="POINT", energy=energy, radius=0.0 if shape == "point" else height / 2.0)
        return out
    if shape == "cylinder":
        # an open tube along X, 2 x Width long, Height across, its flux out of its side: radiance P / (pi A)
        out.update(type="TUBE", energy=LUX * phi, length=2.0 * width, diameter=height, back=light["two_sided"])
        if light["two_sided"]:
            out["approximate"] = "a Two Sided cylinder light also shines from its inside (not measured)"
        return out
    # area lights: Blender's power P is the flux of one side, radiance P / (pi A)
    energy = LUX * (PLAIN_AREA * math.pi * plain if plain is not None else phi)
    if shape == "rectangle":
        out.update(type="AREA", energy=energy, shape="RECTANGLE", size=width, size_y=height, back=light["two_sided"])
    else:
        out.update(type="AREA", energy=energy, shape="DISK", size=height, size_y=height, back=light["two_sided"])
    return out


def ies_flux(text):
    """Lumen of an IES (LM-63) profile's text, as its candela values say (type C photometry: vertical angles from the
    nadir, averaged over the horizontal ones by their spacing); None when the text cannot be read or is not type C."""
    lines = text.splitlines()
    try:
        i = next(k for k, line in enumerate(lines) if line.strip().upper().startswith("TILT"))
        tilt = lines[i].split("=", 1)[1].strip().upper()
        nums = [float(v) for v in " ".join(lines[i + 1:]).replace(",", " ").split()]
        if tilt == "INCLUDE":  # lamp-to-luminaire geometry, then that many angles and factors
            n = int(nums[1])
            nums = nums[2 + 2 * n:]
        mult, nv, nh, kind = nums[2], int(nums[3]), int(nums[4]), int(nums[5])
        at = 13
        vert = nums[at:at + nv]
        horiz = nums[at + nv:at + nv + nh]
        at += nv + nh
        cd = nums[at:at + nv * nh]
        if kind != 1 or len(vert) != nv or len(horiz) != nh or len(cd) != nv * nh or nv < 2 or nh < 1:
            return None
    except (StopIteration, IndexError, ValueError):
        return None
    # each horizontal angle stands for half the gaps to its neighbours (the listed range is all there is: a quadrant
    # or a half of a symmetric profile stands for the whole)
    if nh == 1 or horiz[-1] <= horiz[0]:
        weight = [1.0 / nh] * nh
    else:
        gaps = [horiz[h + 1] - horiz[h] for h in range(nh - 1)]
        weight = [((gaps[h - 1] if h > 0 else 0.0) + (gaps[h] if h < nh - 1 else 0.0)) / 2.0 / (horiz[-1] - horiz[0])
                  for h in range(nh)]
    mean = [sum(cd[h * nv + v] * weight[h] for h in range(nh)) * mult for v in range(nv)]
    total = 0.0
    for v in range(nv - 1):
        a, b = math.radians(vert[v]), math.radians(vert[v + 1])
        total += 0.5 * (mean[v] + mean[v + 1]) * (math.cos(a) - math.cos(b))
    return 2.0 * math.pi * total


def ies_scale(text, light):
    """The factor on Cycles' IES output (the light's emission strength) that gives a point light with an IES profile
    Iray's brightness: Iray scales the profile to the light's flux. None when the profile cannot be read."""
    phi_file = ies_flux(text)
    energy = blender_light(light)["energy"]
    phi = flux(light)
    if phi is None:
        phi = 4.0 * math.pi * candela(light)
    if not phi_file or not energy:
        return None
    return IES_K * LUX * phi / (phi_file * energy)


def sky_rotation(x, y):
    """Blender's sky sun_rotation for a sun towards Blender's (x, y, ...): 0 towards +Y, turning towards +X
    (measured, Multiple and Single Scattering)."""
    return math.atan2(x, y)


def sky_strength(sky):
    """Blender's sky strength for a SunSky record: SKY_K, scaled by Daz's SS Multiplier."""
    return SKY_K * sky["multiplier"] / SKY_MULTIPLIER


def sky_ratios(elevation):
    """(sky, sun) per channel at a sun elevation (degrees): SKY_TABLE, linear between its rows, held beyond them."""
    rows = SKY_TABLE
    if elevation <= rows[0][0]:
        return list(rows[0][1]), list(rows[0][2])
    for a, b in zip(rows, rows[1:]):
        if elevation <= b[0]:
            f = (elevation - a[0]) / (b[0] - a[0])
            return ([x + (y - x) * f for x, y in zip(a[1], b[1])], [x + (y - x) * f for x, y in zip(a[2], b[2])])
    return list(rows[-1][1]), list(rows[-1][2])


def sky_world(sky):
    """The importer's world for a SunSky record: Blender's sky texture with its sun at `elevation` and `rotation`
    (radians); the texture without its sun disc times `sky_rgb` plus the disc alone times `sun_rgb` (SS Sun Disk
    Intensity in it), at `strength`."""
    d = sun_direction(sky)
    x, y, z = d[0], -d[2], d[1]  # Daz axes to Blender's
    elevation = math.asin(max(-1.0, min(1.0, z)))
    sky_rgb, sun_rgb = sky_ratios(math.degrees(elevation))
    k = sky.get("sun_disk_intensity", 1.0)
    return {"elevation": elevation, "rotation": sky_rotation(x, y), "strength": sky_strength(sky),
            "sky_rgb": sky_rgb, "sun_rgb": [c * k for c in sun_rgb]}


# ------------------------------------------------------------------ environment

def _rot(axis, degrees):
    a = math.radians(degrees)
    c, s = math.cos(a), math.sin(a)
    return {"x": [[1, 0, 0], [0, c, -s], [0, s, c]], "y": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
            "z": [[c, -s, 0], [s, c, 0], [0, 0, 1]]}[axis]


def _mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


_C = [[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]]  # Daz axes to Blender's
_CT = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]]


def dome_matrix(env):
    """M (Daz space): a view direction d sees the map where its own direction is M d."""
    ox, oy, oz = env["orientation"]
    m = _rot("y", -oy)
    for r in (_rot("x", -ox), _rot("z", -oz), _rot("y", env["rotation"])):
        m = _mul(m, r)
    return m


def euler_xyz(m):
    """Blender's XYZ Euler angles (radians) of a rotation matrix (m = Rz Ry Rx)."""
    sy = -m[2][0]
    sy = max(-1.0, min(1.0, sy))
    y = math.asin(sy)
    if abs(sy) < 0.999999:
        x = math.atan2(m[2][1], m[2][2])
        z = math.atan2(m[1][0], m[0][0])
    else:  # gimbal lock: put it all in x
        x = math.atan2(-m[1][2], m[1][1])
        z = 0.0
    return [x, y, z]


def dome_mapping(env):
    """The rotation (XYZ Euler, radians) of a Vector Mapping node between the world's direction and an equirectangular
    Environment Texture in Blender, for an Environment record."""
    return euler_xyz(_mul(_mul(_C, dome_matrix(env)), _CT))


def sun_direction(sky):
    """The direction towards the sun (Daz space, unit) for a SunSky record: from `sun_node` when Daz's SS Sun Node is
    set (the sun shines down that node's -Z, as a distant light does), else the sun's position at the record's day,
    time and place (an almanac formula, within 0.5 degrees of where Iray draws it)."""
    node = sky.get("sun_node")
    if node is not None:
        d = [node[0][2], node[1][2], node[2][2]]  # +Z: towards where its light comes from
        n = math.sqrt(sum(c * c for c in d)) or 1.0
        return [c / n for c in d]
    jd = sky["day"] - 0.5 + (sky["time"] / 3600.0 - sky["utc_offset"]) / 24.0
    n = jd - 2451545.0
    mean_long = math.radians((280.460 + 0.9856474 * n) % 360.0)
    g = math.radians((357.528 + 0.9856003 * n) % 360.0)
    ecl = mean_long + math.radians(1.915 * math.sin(g) + 0.020 * math.sin(2.0 * g))
    eps = math.radians(23.439 - 0.0000004 * n)
    ra = math.atan2(math.cos(eps) * math.sin(ecl), math.cos(ecl))
    dec = math.asin(math.sin(eps) * math.sin(ecl))
    gmst = (18.697374558 + 24.06570982441908 * n) % 24.0
    hour = math.radians((gmst + sky["longitude"] / 15.0) * 15.0) - ra
    lat = math.radians(sky["latitude"])
    elev = math.asin(math.sin(lat) * math.sin(dec) + math.cos(lat) * math.cos(dec) * math.cos(hour))
    az = math.atan2(-math.sin(hour), math.tan(dec) * math.cos(lat) - math.sin(lat) * math.cos(hour))  # from north
    return [math.cos(elev) * math.sin(az), math.sin(elev), -math.cos(elev) * math.cos(az)]


# ------------------------------------------------------------------ tone mapping

def exposure_scale(tm):
    """Pixel value per unit of radiance (Blender's world strength 1) that Iray's tone mapper gives, before its curve."""
    if not tm["enabled"]:
        return TONE_OFF
    if tm["film_iso"] <= 0.0:
        return TONE_ISO0 * tm["cm2_factor"]
    return (TONE_ISO * tm["film_iso"] / 100.0 * (128.0 / tm["shutter_speed"]) * (8.0 / tm["f_stop"]) ** 2
            * tm["cm2_factor"])


def exposure(tm):
    """Blender's view exposure (stops) for a ToneMapping record."""
    return math.log2(exposure_scale(tm))


def emission_strength(units, value, efficacy=15.0):
    """(strength, per_area) of Iray Uber's Luminance `value` in `units`: Blender's emission strength, to be divided by
    the surface's area in m^2 when per_area; None for units Daz does not have."""
    if units in EMISSION_UNITS:
        return value * EMISSION_UNITS[units] * EMISSION_CD, False
    if units == "lm":
        return value * EMISSION_CD, True
    if units == "W":
        return value * efficacy * EMISSION_CD, True
    return None, False
