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
  light that many lux; a spot light emits `SPOT_PLAIN` x pi times that in lumen, spread as a photometric spot. No
  temperature applies.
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
- The tone mapper scales a pixel by `exposure_scale` per unit of radiance; Blender's exposure is log2 of it.
"""

import math

LUX = 5.06e-5  # Blender irradiance per lux (distant 5.063e-5, rectangle/disc/sphere 5.03-5.09e-5, point 5.052e-5)
POINT_FLUX = 4.0  # an Iray point light's emission over an isotropic light's of the same flux
SPOT_PLAIN = 1000.0  # a non-photometric spot light's lumen over pi x Intensity x Intensity Scale
PLAIN_AREA = 1.05  # a non-photometric area light's flux over pi x its candela (rectangles 20x20 to 60x60 cm and a
# 40 cm disc: 1.008 to 1.11, larger ones brighter; within 6% of this)
CYLINDER_POWER = 0.40  # Blender area power (as a Width x Height rectangle) over LUX x flux; approximate (+-15%)
EMISSION_CD = 1.5955e-5  # Blender emission strength (radiance) per cd/m^2 of Iray Uber's Luminance
EMISSION_UNITS = {"cd/m^2": 1.0, "kcd/m^2": 1000.0, "cd/ft^2": 10.7639, "cd/cm^2": 10000.0}
TONE_ISO = 2.688  # pixel per unit radiance at ISO 100, Shutter Speed 128 (1/x), F/Stop 8, cm^2 Factor 1; scales
# with ISO x cm2 / (t N^2)
TONE_ISO0 = 19980.0  # ... at Film ISO 0, whatever the shutter and f-stop, times cm^2 Factor (about 1 / LUX: cd/m^2)
TONE_OFF = 19800.0  # ... with Tone Mapping off: the same scale, written without gamma (8-bit, within 2%)
# Cycles turns an IES file's candela into 4 pi / 177.83 W (intern/cycles/util/ies.cpp); Iray scales a profile to the
# flux of a physical source (platform-facts.md "Lights and environment")
IES_K = 177.83
# Blender sky strength (Multiple Scattering) for Daz's sun and sky at SS Multiplier 0.10132: the plane lit as Iray
# lights it at noon (sun at 40 degrees; acceptance run 20261209-060510-Light: 0.165 at 0.007); 24% darker at 9:00
SKY_K = 0.0424
SKY_MULTIPLIER = 0.10132  # Daz's default SS Multiplier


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
        return SPOT_PLAIN * math.pi * candela(light)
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
    return ((c - ca) / (1.0 - ca)) ** light["beam_exponent"]


def blender_light(light):
    """The Blender light for a Light record: a dict with `type` (POINT, SPOT, SUN, AREA), `energy` (W, or the sun's
    strength, for a light of luminance-1 colour `rgb`), `rgb`, `temperature` (None: use rgb as it is), and as the type
    needs `shape`, `size`, `size_y` (m), `radius` (m), `spot_size` (radians), `spot_cos` and `beam_exponent` (the
    profile the importer gives the spot's emission), `back` (a second, back-facing area light: Two Sided),
    `approximate` (a message: Blender has no such light)."""
    phi = flux(light)
    plain = None if light["photometric"] else candela(light)
    out = {"rgb": light_rgb(light), "temperature": None, "approximate": None, "back": False}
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
    if light["kind"] == "spot":
        ca = spot_cos(light)
        e = light["beam_exponent"]
        # Blender's spot shines P / (4 pi) on its axis (as a point light); Iray's I0 = phi (e + 1) / (2 pi (1 - cos a))
        energy = 2.0 * LUX * phi * (e + 1.0) / (1.0 - ca)
        radius = {"point": 0.0, "sphere": height / 2.0, "disc": height / 2.0,
                  "rectangle": math.sqrt(width * height / math.pi), "cylinder": math.sqrt(width * height / math.pi)}
        out.update(type="SPOT", energy=energy, radius=radius[shape], spot_size=2.0 * math.acos(ca), spot_cos=ca,
                   beam_exponent=e)
        if shape not in ("point",):
            out["approximate"] = f"a {shape} spot light becomes a spot light of that size"
        return out
    if shape in ("point", "sphere"):
        # Blender's point light shines P / (4 pi) every way; Iray's photometric point Phi / pi, its sphere Phi / (4 pi)
        if plain is not None:
            energy = 4.0 * math.pi * LUX * plain
        else:
            energy = (POINT_FLUX if shape == "point" else 1.0) * LUX * phi
        out.update(type="POINT", energy=energy, radius=0.0 if shape == "point" else height / 2.0)
        return out
    # area lights: Blender's power P is the flux of one side, radiance P / (pi A)
    energy = LUX * (PLAIN_AREA * math.pi * plain if plain is not None else phi)
    if shape == "rectangle":
        out.update(type="AREA", energy=energy, shape="RECTANGLE", size=width, size_y=height, back=light["two_sided"])
    elif shape == "disc":
        out.update(type="AREA", energy=energy, shape="DISK", size=height, size_y=height, back=light["two_sided"])
    else:  # cylinder: no such light in Blender; its light falls off more steeply than a rectangle's
        out.update(type="AREA", energy=CYLINDER_POWER * energy, shape="RECTANGLE", size=width, size_y=height,
                   back=light["two_sided"], approximate="a cylinder light becomes a rectangle of its size")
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
