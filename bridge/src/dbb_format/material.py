# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz material -> Principled BSDF recipe (plan item 5).

`recipe(material, resolve)` turns a package Material record (format/SPEC.md) into a description of a Principled
BSDF set-up that the Blender importer builds as nodes. The decision uses the shader type (`Material.shader`, Daz's
`getMaterialName()`) and the property values only, never the surface name, so renamed surfaces convert the same way.

Surfaces are classified by what their parameters do:

- "thin_glass": thin-walled refraction (Genesis eye moisture, cornea, tear). Light passes straight through a thin
  wall, so it becomes a transparent pass-through plus the specular layer: it does not darken the eye in Cycles
  (no glass shadows) and shows the iris in EEVEE without ray-traced refraction.
- "glass": refraction through a solid (not thin-walled).
- "cutout": Cutout Opacity below 1 or mapped (eyelashes, brows, hair cards).
- "skin": translucency into a volume (subsurface), Iray Uber with Thin Walled off or PBRSkin.
- "thin_translucent": translucency of a thin wall (leaves, cards): Principled Thin Wall with subsurface weight.
- "opaque": everything else.

Channels are small trees of `Value`, `Texture`, `Product`, `OneMinus`, `Mix` and `Sum`; the importer turns them into
nodes. Skin brightness and subsurface size come from the Iray volume (see `volume`, `interior_reflectance`): light
that Iray sends into the volume through the translucency lobe is partly absorbed there, so translucent skin is darker
than its base colour map.
Colours are linear (SPEC.md MaterialValue). Formulas follow the Iray Uber / PBRSkin parameter meanings; where the
conversion is an approximation the code says so. Daz to Blender bridges by Daz 3D (Apache-2.0) and Diffeomorphic
(GPL-2.0-or-later) were read for reference only; no code is taken from them.

Standard library only (bundled into the Blender extension).
"""

import math

from . import lights


# ------------------------------------------------------------------ channel trees

class Value:
    __slots__ = ("v",)

    def __init__(self, v):
        self.v = tuple(float(x) for x in v) if isinstance(v, (list, tuple)) else float(v)

    def __eq__(self, other):
        return isinstance(other, Value) and self.v == other.v

    def __repr__(self):
        return f"Value({self.v!r})"


class Texture:
    """An image map. `data` = True for non-colour data (weights, roughness, normals)."""
    __slots__ = ("path", "data")

    def __init__(self, path, data):
        self.path = path
        self.data = bool(data)

    def __eq__(self, other):
        return isinstance(other, Texture) and (self.path, self.data) == (other.path, other.data)

    def __repr__(self):
        return f"Texture({self.path!r}, data={self.data})"


class Product:
    """Value times textures (Daz: a property value multiplies its map)."""
    __slots__ = ("factors",)

    def __init__(self, factors):
        self.factors = list(factors)

    def __eq__(self, other):
        return isinstance(other, Product) and self.factors == other.factors

    def __repr__(self):
        return f"Product({self.factors!r})"


class OneMinus:
    __slots__ = ("x",)

    def __init__(self, x):
        self.x = x

    def __eq__(self, other):
        return isinstance(other, OneMinus) and self.x == other.x

    def __repr__(self):
        return f"OneMinus({self.x!r})"


class Mix:
    """Linear blend a + (b - a) * fac."""
    __slots__ = ("fac", "a", "b")

    def __init__(self, fac, a, b):
        self.fac, self.a, self.b = fac, a, b

    def __eq__(self, other):
        return isinstance(other, Mix) and (self.fac, self.a, self.b) == (other.fac, other.a, other.b)

    def __repr__(self):
        return f"Mix({self.fac!r}, {self.a!r}, {self.b!r})"


class Sum:
    __slots__ = ("terms",)

    def __init__(self, terms):
        self.terms = list(terms)

    def __eq__(self, other):
        return isinstance(other, Sum) and self.terms == other.terms

    def __repr__(self):
        return f"Sum({self.terms!r})"


class Mono:
    """A colour reduced to one value per pixel: "average" or "max" of R, G and B (MDL base::blend_color_layers'
    mono_average; its color_layer_color mode keeps the HSV value, the largest channel)."""
    __slots__ = ("x", "mode")

    def __init__(self, x, mode):
        self.x, self.mode = x, mode

    def __eq__(self, other):
        return isinstance(other, Mono) and (self.x, self.mode) == (other.x, other.mode)

    def __repr__(self):
        return f"Mono({self.x!r}, {self.mode!r})"


class Quotient:
    """a / b, with b kept at QUOTIENT_FLOOR or above."""
    __slots__ = ("a", "b")

    def __init__(self, a, b):
        self.a, self.b = a, b

    def __eq__(self, other):
        return isinstance(other, Quotient) and (self.a, self.b) == (other.a, other.b)

    def __repr__(self):
        return f"Quotient({self.a!r}, {self.b!r})"


QUOTIENT_FLOOR = 1e-4


def constant(ch):
    """The value of a channel without textures, or None when it depends on a texture."""
    if isinstance(ch, Value):
        return ch.v
    if isinstance(ch, OneMinus):
        c = constant(ch.x)
        return None if c is None else _sub(1.0, c)
    if isinstance(ch, Mix):
        f, a, b = constant(ch.fac), constant(ch.a), constant(ch.b)
        if f is None or a is None or b is None:
            return None
        return _lerp(a, b, f)
    if isinstance(ch, Sum):
        cs = [constant(t) for t in ch.terms]
        return None if any(c is None for c in cs) else _add(cs)
    if isinstance(ch, Product):
        cs = [constant(f) for f in ch.factors]
        if any(c is None for c in cs):
            return None
        out = 1.0
        for c in cs:
            out = _mul(out, c)
        return out
    if isinstance(ch, Mono):
        c = constant(ch.x)
        return None if c is None else _reduce(c, ch.mode)
    if isinstance(ch, Quotient):
        a, b = constant(ch.a), constant(ch.b)
        return None if a is None or b is None else _div(a, b)
    return None


def nominal(ch):
    """A scalar size of the channel: its value with textures counted as 1 (decides which lobe dominates)."""
    if isinstance(ch, Value):
        return _mean(ch.v)
    if isinstance(ch, Texture):
        return 1.0
    if isinstance(ch, Product):
        out = 1.0
        for f in ch.factors:
            out *= nominal(f)
        return out
    if isinstance(ch, OneMinus):
        return 1.0 - nominal(ch.x) if constant(ch.x) is not None else 0.5
    if isinstance(ch, Mix):
        f = nominal(ch.fac)
        return nominal(ch.a) * (1.0 - f) + nominal(ch.b) * f
    if isinstance(ch, Sum):
        return sum(nominal(t) for t in ch.terms)
    if isinstance(ch, Mono):
        return nominal(ch.x)
    if isinstance(ch, Quotient):
        return nominal(ch.a) / max(QUOTIENT_FLOOR, nominal(ch.b))
    return 0.0


def textures(ch):
    """Every Texture in a channel tree."""
    if isinstance(ch, Texture):
        return [ch]
    if isinstance(ch, Product):
        return [t for f in ch.factors for t in textures(f)]
    if isinstance(ch, (OneMinus, Mono)):
        return textures(ch.x)
    if isinstance(ch, Mix):
        return textures(ch.fac) + textures(ch.a) + textures(ch.b)
    if isinstance(ch, Sum):
        return [t for x in ch.terms for t in textures(x)]
    if isinstance(ch, Quotient):
        return textures(ch.a) + textures(ch.b)
    return []


def _mean(v):
    return sum(v) / len(v) if isinstance(v, tuple) else v


def _reduce(v, mode):
    if not isinstance(v, tuple):
        return v
    return max(v) if mode == "max" else sum(v) / len(v)


def _mul(a, b):
    if isinstance(a, tuple) or isinstance(b, tuple):
        a3 = a if isinstance(a, tuple) else (a,) * 3
        b3 = b if isinstance(b, tuple) else (b,) * 3
        return tuple(x * y for x, y in zip(a3, b3))
    return a * b


def _div(a, b):
    if isinstance(a, tuple) or isinstance(b, tuple):
        a3 = a if isinstance(a, tuple) else (a,) * 3
        b3 = b if isinstance(b, tuple) else (b,) * 3
        return tuple(x / max(QUOTIENT_FLOOR, y) for x, y in zip(a3, b3))
    return a / max(QUOTIENT_FLOOR, b)


def _add(values):
    if any(isinstance(v, tuple) for v in values):
        return tuple(sum(v[i] if isinstance(v, tuple) else v for v in values) for i in range(3))
    return sum(values)


def _sub(a, c):
    return tuple(a - x for x in c) if isinstance(c, tuple) else a - c


def _lerp(a, b, f):
    if isinstance(a, tuple) or isinstance(b, tuple):
        a3 = a if isinstance(a, tuple) else (a, a, a)
        b3 = b if isinstance(b, tuple) else (b, b, b)
        f = _mean(f)
        return tuple(x + (y - x) * f for x, y in zip(a3, b3))
    return a + (b - a) * _mean(f)


def _product(value, texture):
    """value * texture, folded: no texture -> Value; value 1 -> the texture alone."""
    v = Value(value)
    if texture is None:
        return v
    if v.v == 1.0 or v.v == (1.0, 1.0, 1.0):
        return texture
    return Product([v, texture])


def _times(a, b):
    """Product of two channels, folding constants."""
    ca, cb = constant(a), constant(b)
    for c in (ca, cb):
        if c is not None and max(c if isinstance(c, tuple) else (c,)) == 0.0 and min(
                c if isinstance(c, tuple) else (c,)) == 0.0:
            return Value(c)  # times zero
    if ca is not None and cb is not None:
        if isinstance(ca, tuple) or isinstance(cb, tuple):
            a3 = ca if isinstance(ca, tuple) else (ca,) * 3
            b3 = cb if isinstance(cb, tuple) else (cb,) * 3
            return Value(tuple(x * y for x, y in zip(a3, b3)))
        return Value(ca * cb)
    if ca is not None and _mean(ca) == 1.0 and not isinstance(ca, tuple):
        return b
    if cb is not None and _mean(cb) == 1.0 and not isinstance(cb, tuple):
        return a
    fa = a.factors if isinstance(a, Product) else [a]
    fb = b.factors if isinstance(b, Product) else [b]
    return Product(fa + fb)


def _mix(fac, a, b):
    cf = constant(fac)
    if cf is not None:
        if _mean(cf) <= 0.0:
            return a
        if _mean(cf) >= 1.0:
            return b
    if constant(a) is not None and constant(b) is not None and constant(a) == constant(b):
        return a
    if all(constant(x) is not None for x in (fac, a, b)):
        return Value(_lerp(constant(a), constant(b), constant(fac)))
    return Mix(fac, a, b)


def _one_minus(ch):
    c = constant(ch)
    return OneMinus(ch) if c is None else Value(_sub(1.0, c))


def _sum(*terms):
    """Sum of channels: constants folded, zero terms dropped."""
    consts = [constant(t) for t in terms]
    if all(c is not None for c in consts):
        return Value(_add(consts))
    kept = [t for t, c in zip(terms, consts) if c is None or _mean(c) != 0.0]
    return kept[0] if len(kept) == 1 else Sum(kept)


def _mono(ch, mode):
    c = constant(ch)
    return Value(_reduce(c, mode)) if c is not None else Mono(ch, mode)


def _quotient(a, b):
    ca, cb = constant(a), constant(b)
    if ca is not None and cb is not None:
        return Value(_div(ca, cb))
    if cb is not None and not isinstance(cb, tuple):
        return _times(a, Value(1.0 / max(QUOTIENT_FLOOR, cb)))
    return Quotient(a, b)


# ------------------------------------------------------------------ reading properties

class _Props:
    def __init__(self, props, resolve):
        self.props = props
        self.resolve = resolve

    def has(self, label):
        return label in self.props

    def number(self, label, default):
        p = self.props.get(label)
        v = p["value"] if p else None
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            return float(v)
        return default

    def colour(self, label, default):
        p = self.props.get(label)
        v = p["value"] if p else None
        if isinstance(v, list) and len(v) == 3:
            return tuple(float(x) for x in v)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return (float(v),) * 3
        return tuple(default)

    def flag(self, label, default):
        p = self.props.get(label)
        v = p["value"] if p else None
        return v if isinstance(v, bool) else default

    def enum(self, label, default):
        p = self.props.get(label)
        v = p["value"] if p else None
        return v if isinstance(v, str) else default

    def image(self, label):
        p = self.props.get(label)
        path = p["image"] if p else None
        return self.resolve(path) if path else None

    def scalar(self, label, default):
        img = self.image(label)
        return _product(self.number(label, default), Texture(img, True) if img else None)

    def color(self, label, default):
        img = self.image(label)
        return _product(self.colour(label, default), Texture(img, False) if img else None)

    def first(self, *labels):
        for label in labels:
            if label in self.props:
                return label
        return labels[0]


# ------------------------------------------------------------------ helpers

FAMILY_UBER = "uber"
FAMILY_PBRSKIN = "pbrskin"
FAMILY_HAIR = "hair"
FAMILY_GENERIC = "generic"

DEFAULT_RADIUS = (1.0, 0.2, 0.1)  # Blender's default Subsurface Radius (red scatters farthest in skin)
DEFAULT_SSS_SCALE_M = 0.005
MIN_SSS_SCALE_M = 0.0001
MAX_SSS_SCALE_M = 0.02
# Plan item 18.2: the version of these recipes, kept on each material (`dbb_recipe`); materials are built at import
# only, so a scene keeps what it was imported with.
RECIPE_VERSION = 3  # 3: emission in Iray's measured units (plan item 19.2)
# Daz's reflectivity sliders (0-1) are MDL normal reflectances up to 0.08 (pbr_skin.mdl specularlevel's hard range;
# Iray Uber's 0.5 is 4 %, the Principled BSDF's 0.5 at IOR 1.5)
REFLECTIVITY_F0 = 0.08
# Measured (plan item 18.2, swatches of tests/daz/make_render_job.py): what Iray layers under a custom-curve specular
# layer (Uber glossy layer and top coat, PBRSkin dual lobe and top coat) is darker than Blender's layering (which takes
# off only what the layer reflects towards the viewer) by this share x weight x F90 per pass (1 - share x passes x
# weight x F90): once for light the base reflects, more for light that goes into a volume and comes back. Uber: the same
# with reflectivity 0.5 and 1 and roughness 0.3 and 0.6 (0.054-0.055 against multiscatter GGX, 0.045-0.050 against
# the single-scattering GGX the importer uses); its dual lobe, where the diffuse is the layer and the specular the base,
# showed none. PBRSkin darkens more: its dual lobe and top coat fitted on its four specular swatches together (Cycles
# within 8 %).
LAYER_DARKENING = 0.050
LAYER_DARKENING_PBRSKIN = 0.072
LAYER_DARKENING_PBRSKIN_COAT = 0.055
# Passes of light that comes back out of a volume. Cycles' random walk already takes a subsurface base through the
# Principled BSDF's specular layer twice (a level 0.5 layer took 4.2 % more off a subsurface base than off a diffuse
# one; EEVEE treats them alike), so the main specular layer's darkening counts twice (PBRSkin's dual lobe 1.75,
# fitted), the coat's three times (the occluded PBRSkin swatch, mostly coat). EEVEE shows translucent skin under a
# specular layer brighter for it (plan item 18.2).
VOLUME_PASSES_SPECULAR = 2.0
VOLUME_PASSES_PBRSKIN = 1.75
VOLUME_PASSES_COAT = 3.0
# Iray's bump scales with the size of the map's pixels (plan item 18.1: maps of 128 and 512 pixels over the same
# plate differ 3.35x): the Bump node's distance is the Base Bump value x this many pixel sizes
BUMP_PIXELS = 2.0


def family(shader):
    s = (shader or "").strip().lower()
    if s == "pbrskin":
        return FAMILY_PBRSKIN
    if s.startswith("iray uber") or s in ("uber iray", "iray uber shader"):
        return FAMILY_UBER
    if "dual lobe hair" in s:  # "Blended Dual Lobe Hair" (Daz's hair cards and strands), "Dual Lobe Hair"
        return FAMILY_HAIR
    return FAMILY_GENERIC


def bias_and_gain(t, bias, gain):
    """Daz's root-to-tip curve (basic.mdl get_bias_and_gain: Schlick's bias, then gain built from it)."""
    def b(x, k):
        return x / (((1.0 / k) - 2.0) * (1.0 - x) + 1.0)
    bias = min(0.99999, max(0.00001, bias))
    gain = min(0.99999, max(0.00001, gain))
    x = b(min(1.0, max(0.0, t)), bias)
    return b(x * 2.0, gain) / 2.0 if x < 0.5 else b(x * 2.0 - 1.0, 1.0 - gain) / 2.0 + 0.5


def root_to_tip_mean(bias, gain, samples=256):
    """How far towards the tip colour a hair is on average along its length (0 root, 1 tip)."""
    return sum(bias_and_gain((i + 0.5) / samples, bias, gain) for i in range(samples)) / samples


def ior_from_reflectivity(r):
    """IOR of a dielectric whose normal reflectance is Iray's 0.08 * reflectivity (0.5 -> 4 %, IOR 1.5)."""
    return ior_from_f0(REFLECTIVITY_F0 * r)


def ior_from_f0(f0):
    """IOR of a dielectric with normal reflectance f0."""
    s = math.sqrt(max(1e-6, min(0.999, f0)))
    return (1.0 + s) / (1.0 - s)


def volume(p, fam, scattering_on=True, absorption_on=True):
    """The Iray volume under a translucent surface: (sigma_a, reduced sigma_s) per channel, per cm, or None.

    As in Daz's MDL (irayubermaterial.mdl add_uber_volume, pbr_skin.mdl): absorption = -ln(Transmitted Color) /
    Transmitted Measurement Distance; scattering = SSS Amount (Mono) or SSS Color (Chromatic) / Scattering
    Measurement Distance for Iray Uber, -ln(SSS Color) / distance for PBRSkin. Distances are read in cm (PBRSkin's MDL
    scales them from cm; Iray Uber's are read the same way). SSS Direction g enters as the reduced scattering
    sigma_s (1 - g), so the isotropic formulas below apply.
    """
    sa, ss = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
    dt = p.number("Transmitted Measurement Distance", 0.0)
    if absorption_on and dt > 0.0:
        sa = tuple(-math.log(min(1.0, max(1e-6, c))) / dt for c in p.colour("Transmitted Color", (1.0, 1.0, 1.0)))
    ds = p.number("Scattering Measurement Distance", 0.0)
    if scattering_on and ds > 0.0:
        if fam == FAMILY_PBRSKIN:
            sc = p.colour("SSS Color", (0.95, 0.45, 0.55))
            ss = tuple(-math.log(min(1.0, max(1e-6, c))) / ds for c in sc)
        else:
            amount = p.colour("SSS Color", (0.0, 0.0, 0.0)) if p.enum("SSS Mode", "Mono") == "Chromatic" \
                else (p.number("SSS Amount", 0.0),) * 3
            ss = tuple(max(0.0, a) / ds for a in amount)
        g = min(0.99, max(-0.99, p.number("SSS Direction", 0.0)))
        ss = tuple(s * (1.0 - g) for s in ss)
    if max(sa) <= 0.0 and max(ss) <= 0.0:
        return None
    return sa, ss


def interior_reflectance(vol):
    """Share of the light entering the volume that comes back out through the same surface, per channel.

    The spherical albedo of a semi-infinite medium lit evenly from outside (Kokhanovsky's fit, (1 - s)(1 - 0.139 s) /
    (1 + 1.17 s) with s = sqrt(sigma_a / (sigma_a + sigma_s'))), counting every return: Iray's surface above the volume
    is a diffuse transmission lobe, not a dielectric interface. Light enters with a cosine distribution (Iray's diffuse
    transmission). Against a Monte Carlo random walk with Henyey-Greenstein scattering (plan item 18.2): within 0.6 %
    for isotropic scattering, 1-5 % low for the PBRSkin swatch's SSS Direction -0.7; the dipole used before was 18-32 %
    low there (the PBRSkin swatch came out 22 % dark). No absorption: everything that enters leaves again, so 1.
    """
    if vol is None:
        return (1.0, 1.0, 1.0)
    out = []
    for sa, ss in zip(*vol):
        if sa <= 0.0:
            out.append(1.0)
            continue
        s = math.sqrt(sa / (sa + max(0.0, ss)))
        out.append((1.0 - s) * (1.0 - 0.139 * s) / (1.0 + 1.17 * s))
    return tuple(out)


def _mean_free_path(vol, tint=None):
    """Principled Subsurface Radius (relative) and Scale (m): the reduced mean free path 1 / (sigma_a + sigma_s').

    `tint`, the Translucency Color's value (with a map, its multiplier: Genesis 3 skins hold the hue there): Iray tints
    what enters the volume and what leaves it, so a channel it holds back hardly passes through thin parts (ears, the
    3 mm slab swatch); Cycles' random walk has no such tint, so the radius of each channel is scaled by it (plan item
    18.2). Under even light a thick part keeps its brightness: Cycles
    takes the albedo from the Base Color whatever the radius."""
    if vol is None:
        return DEFAULT_RADIUS, DEFAULT_SSS_SCALE_M
    lengths = [0.01 / (a + s) if a + s > 0.0 else MAX_SSS_SCALE_M for a, s in zip(*vol)]  # cm -> m
    if isinstance(tint, tuple):
        lengths = [x * max(0.0, min(1.0, t)) for x, t in zip(lengths, tint)]
    longest = max(max(lengths), 1e-9)
    scale = min(MAX_SSS_SCALE_M, max(MIN_SSS_SCALE_M, longest))
    return tuple(max(1e-3, min(1.0, x / longest)) for x in lengths), scale


def _diffuse_lobe(base, tw, base_effect):
    """Iray Uber's diffuse reflection over its translucency: (weight w_d, tint), per pixel.

    irayubermaterial.mdl diffuse_base: w_d = 1 - tw ("Scatter Only", PBRSkin); with "Scatter & Transmit" the base
    colour is normalised to its largest channel (color_layer_color with white) and w_d is the average of
    (1 - tw) x Base Color, with "... Intensity" its largest channel (made grey, then averaged)."""
    keep = _one_minus(tw)
    if base_effect not in ("Scatter & Transmit", "Scatter & Transmit Intensity"):
        return keep, base
    peak = _mono(base, "max")
    tint = _quotient(base, peak)
    mode = "max" if base_effect == "Scatter & Transmit Intensity" else "average"
    return _times(keep, _mono(base, mode)), tint


def _skin_base(base, tw, tcol, vol, base_effect, dark=None):
    """Base Color of a translucent surface over a volume, as the brightness Iray shows.

    Iray's surface is diffuse reflection (weight w_d, tint) over diffuse transmission tinted by the Translucency
    Color T (weight 1 - w_d). Light transmitted into the volume comes back with the interior reflectance K; at the
    surface it leaves with 1 - w_d (tinted T again) or is reflected back in by the diffuse lobe (w_d x tint) and
    returns with K once more, so the surface shows R + (1 - w_d)^2 T^2 K / (1 - R K), R = w_d x tint (checked
    against Iray with a Monte Carlo K: within 1 % on the PBRSkin swatch, plan item 18.2). `dark`: what the layers over
    it leave (LAYER_DARKENING), (of the reflected part, of the volume's)."""
    surface_dark, volume_dark = dark or (Value(1.0), Value(1.0))
    k = Value(interior_reflectance(vol))
    wd, tint = _diffuse_lobe(base, tw, base_effect)
    reflected = _times(wd, tint)
    through = _one_minus(wd)
    back = _quotient(k, _one_minus(_times(reflected, k)))
    volume_part = _times(_times(_times(through, through), _times(tcol, tcol)), back)
    return _sum(_times(reflected, surface_dark), _times(volume_part, volume_dark))


def _uv(p):
    return {
        "set": p.enum("UV Set", None),
        "tiles": (p.number("Horizontal Tiles", 1.0) or 1.0, p.number("Vertical Tiles", 1.0) or 1.0),
        "offset": (p.number("Horizontal Offset", 0.0), p.number("Vertical Offset", 0.0)),
    }


def _normal_and_bump(p, bump_on=True, detail_on=False):
    """The normal map, the bump map and (PBRSkin, `detail_on`) the detail normal map.

    Bump "pixels": the Bump node's distance in pixel sizes of the map on the surface (BUMP_PIXELS x Base Bump; the
    importer measures the pixel size). PBRSkin's Detail Normal Map (pbr_detail_normal) is blended over the normal map
    with Detail Weight; Genesis 9 skins have only it (their Normal Map has no image)."""
    normal = None
    img = p.image("Normal Map")
    if img:
        normal = {"image": img, "strength": p.number("Normal Map", 1.0)}
    if detail_on and p.flag("Detail Enable", False):
        img = p.image("Detail Normal Map")
        strength = p.number("Detail Weight", 0.0) * p.number("Detail Normal Map", 1.0)
        if img and strength > 0.0:
            detail = {"image": img, "strength": strength}
            normal = detail if normal is None else dict(normal, detail=detail)
    bump = None
    if bump_on:
        img = p.image("Base Bump") or p.image("Bump Strength")
        if img:
            value = p.number(p.first("Base Bump", "Bump Strength"), 1.0)
            bump = {"image": img, "strength": 1.0, "pixels": max(0.0, value) * BUMP_PIXELS}
    return normal, bump


def _emission(p, warnings):
    """(colour, strength, per_area) of Iray Uber's emission (plan item 19.2, format/SPEC.md "Lights and environment"):
    Luminance in its units as Blender emission strength (dbb_format.lights, measured), the colour tinted by Emission
    Temperature (a black body, luminance 1, as Iray tints it); per_area: lm and W, to be divided by the surface's
    area (m^2). None when it does not emit."""
    col = p.color("Emission Color", (0.0, 0.0, 0.0))
    c = constant(col)
    if c is not None and (max(c) if isinstance(c, tuple) else c) <= 0.0:
        return None, 0.0, False
    units = p.enum("Luminance Units", "cd/m^2")
    lum = p.number("Luminance", 1500.0)
    # Daz's labels carry their units (a package keys properties by label)
    efficacy = p.number(p.first("Luminous Efficacy (lm/W)", "Luminous Efficacy"), 15.0)
    strength, per_area = lights.emission_strength(units, lum, efficacy)
    if strength is None:
        warnings.append(f"emission in {units} converted as cd/m^2")
        strength, per_area = lights.emission_strength("cd/m^2", lum)
    kelvin = p.number(p.first("Emission Temperature (K)", "Emission Temperature"), 6500.0)
    if kelvin > 0.0:
        col = _times(col, Value(tuple(lights.temperature_rgb(kelvin))))
    return col, strength, per_area


# ------------------------------------------------------------------ recipes

def _base_recipe():
    return {
        "family": FAMILY_GENERIC,
        "surface": "opaque",
        "inputs": {},
        "specular": None,
        "normal": None,
        "bump": None,
        "uv": {"set": None, "tiles": (1.0, 1.0), "offset": (0.0, 0.0)},
        "thin_glass": None,
        "thin_walled": False,
        "hair": None,
        "warnings": [],
    }


def _is_metal(metal):
    c = constant(metal)
    return c is not None and _mean(c) >= 1.0


def _darkening(weight, f90=Value(1.0), share=LAYER_DARKENING, passes=1.0):
    """1 - share x passes x weight x F90: what a specular layer leaves of the light its base reflects."""
    return _one_minus(_times(Value(share * passes), _times(weight, f90)))


def _specular_layer(r, inputs, weight, level, f90, roughness, tint, second=None):
    """A custom-curve specular layer (MDL custom_curve_layer: weight x (F0 + (F90 - F0) x Schlick) over its base).

    Blender's Principled BSDF reflects with F90 = 1 whatever its specular level, so the layer is a second Principled
    BSDF (the same inputs, Specular IOR Level `level` = F0 / F90 / REFLECTIVITY_F0) mixed over the base Principled
    (no specular) by weight x F90: weight x F90 x (F0 / F90 + (1 - F0 / F90) x Fresnel) is the MDL curve. Its layering
    (the base gets what the layer does not reflect, per microfacet Fresnel and roughness) is Iray's for light leaving
    towards the viewer; LAYER_DARKENING adds the rest. A layer of weight x F90 = 1 needs no second BSDF. `f90` is a
    channel (PBRSkin's specular occlusion follows a map). `second`: (roughness, share) of a dual lobe's other lobe,
    a third Principled BSDF mixed into the layer by its share (the lobes keep their own roughness and energy)."""
    fac = _times(weight, f90)
    inputs.update({"Roughness": roughness, "Specular Tint": tint})
    c = constant(fac)
    if second is not None and constant(second[1]) is not None and _mean(constant(second[1])) <= 0.0:
        second = None
    if second is not None and constant(second[1]) is not None and _mean(constant(second[1])) >= 1.0:
        inputs["Roughness"], second = second[0], None
    lobe2 = None if second is None else {"roughness": second[0], "share": second[1]}
    if c is not None and _mean(c) >= 1.0:
        inputs["Specular IOR Level"] = level
        r["specular"] = None if lobe2 is None else {"weight": Value(1.0), "level": level, "second": lobe2}
        return
    inputs["Specular IOR Level"] = Value(0.0)
    r["specular"] = None if c is not None and _mean(c) <= 0.0 else {"weight": fac, "level": level, "second": lobe2}


def _roughness(p, label, default):
    """A glossy roughness as Blender's (whose alpha is roughness squared): Iray Uber with Roughness Squared off takes
    the value as alpha. Maps are kept as they are."""
    ch = p.scalar(label, default)
    if p.flag("Roughness Squared", True):
        return ch
    c = constant(ch)
    return Value(math.sqrt(max(0.0, c))) if isinstance(c, float) else ch


def _uber(p, r):
    inputs = r["inputs"]
    mixing = p.enum("Base Mixing", "PBR Metallicity/Roughness")
    thin = p.flag("Thin Walled", True)
    r["thin_walled"] = thin

    base = p.color(p.first("Base Color", "Diffuse Color"), (0.8, 0.8, 0.8))
    if mixing == "Weighted":
        base = _times(base, p.scalar("Diffuse Weight", 1.0))
    metal = p.scalar(p.first("Metallicity", "Metallic Weight"), 0.0) if mixing == "PBR Metallicity/Roughness" \
        else Value(0.0)
    inputs.update({"Base Color": base, "Metallic": metal, "IOR": Value(1.5)})
    surface_dark, volume_dark = Value(1.0), Value(1.0)

    # glossy layer (irayubermaterial.mdl: add_top_coat in tcw_custom_curve mode, normal reflectivity 0.08 x Glossy
    # Reflectivity, grazing 1, over the diffuse and dual lobe)
    if mixing == "PBR Specular/Glossiness":
        spec_rgb = p.colour("Glossy Specular", (0.04, 0.04, 0.04))
        peak = max(spec_rgb)
        inputs.update({"Roughness": OneMinus(p.scalar("Glossiness", 0.0)),
                       "Specular IOR Level": _product(min(1.0, peak / REFLECTIVITY_F0), _tex(p, "Glossy Specular", True)),
                       "Specular Tint": Value(tuple(x / peak for x in spec_rgb)) if peak > 1e-6 else Value((1.0,) * 3)})
        glossy = None
    else:
        weight = p.scalar("Glossy Weight" if mixing == "Weighted" else "Glossy Layered Weight", 0.0)
        glossy = (weight, p.scalar("Glossy Reflectivity", 0.5), _roughness(p, "Glossy Roughness", 0.5),
                  p.color("Glossy Color", (1.0, 1.0, 1.0)))

    # dual lobe specular (Genesis 3/8 skins): MDL custom_curve_layer with the diffuse as layer and the two lobes as
    # base, F0 0.08 x reflectivity x weight and F90 weight. The ratio is lobe 2's share: the uber-dual-lobe swatch
    # (lobe 1 roughness 0.2, lobe 2 0.6, ratio 0.25) reflects at normal incidence and at grazing angles as a mostly
    # smooth layer (Daz's mapping of the properties onto add_dual_lobe_specular's lobes is not in its MDL). Each lobe
    # is a Principled BSDF with its own roughness. It replaces the glossy layer when stronger.
    dls_w = p.scalar("Dual Lobe Specular Weight", 0.0)
    dual = None
    if nominal(dls_w) > 0.0:
        dual = (dls_w, p.scalar("Dual Lobe Specular Reflectivity", 0.5), _roughness(p, "Specular Lobe 1 Roughness", 0.5),
                Value((1.0, 1.0, 1.0)),
                (_roughness(p, "Specular Lobe 2 Roughness", 0.5), p.scalar("Dual Lobe Specular Ratio", 0.0)))
    if glossy is not None and dual is not None:
        if nominal(_times(dual[0], dual[1])) >= nominal(_times(glossy[0], glossy[1])):
            glossy = None
        else:
            dual = None
    if glossy is not None:
        _specular_layer(r, inputs, glossy[0], glossy[1], Value(1.0), glossy[2], glossy[3])
        surface_dark = _darkening(glossy[0])
        volume_dark = _darkening(glossy[0], passes=VOLUME_PASSES_SPECULAR)
    elif dual is not None:
        _specular_layer(r, inputs, dual[0], dual[1], Value(1.0), dual[2], dual[3], dual[4])  # no darkening measured

    # top coat (add_top_coat: "Reflectivity" is a custom curve 0.08 x Reflectivity to 1, "Custom Curve" from Top
    # Coat Curve 0 to Top Coat Curve 90, "Fresnel" a Fresnel layer, "Weighted" without a curve, taken as IOR 1.5):
    # Blender's coat reflects with F90 = Coat Weight, as the MDL layers do with F90 1
    tcw = p.scalar("Top Coat Weight", 0.0)
    if nominal(tcw) > 0.0:
        mode = p.enum("Top Coat Layering Mode", "Reflectivity")
        coat_f90 = 1.0
        if mode == "Fresnel":
            coat_ior = p.number("Top Coat IOR", 1.5)
        elif mode == "Reflectivity":
            coat_ior = ior_from_reflectivity(p.number("Reflectivity", 0.5))
        elif mode == "Custom Curve":
            coat_f90 = min(1.0, max(1e-3, p.number("Top Coat Curve 90", 1.0)))
            coat_ior = ior_from_f0(p.number("Top Coat Curve 0", 0.04) / coat_f90)
        else:
            coat_ior = 1.5
        coat_rough = OneMinus(p.scalar("Top Coat Glossiness", 0.0)) if mixing == "PBR Specular/Glossiness" \
            else _roughness(p, "Top Coat Roughness", 0.0)
        coat_w = _times(tcw, Value(coat_f90))
        inputs.update({"Coat Weight": coat_w, "Coat Roughness": coat_rough, "Coat IOR": Value(coat_ior),
                       "Coat Tint": p.color("Top Coat Color", (1.0, 1.0, 1.0))})
        surface_dark = _times(surface_dark, _darkening(coat_w))
        volume_dark = _times(volume_dark, _darkening(coat_w, passes=VOLUME_PASSES_COAT))

    # translucency
    tw = p.scalar("Translucency Weight", 0.0)
    plain = _is_metal(metal)  # metal: no diffuse base to darken
    if nominal(tw) > 0.0:
        tcol = p.color("Translucency Color", (1.0, 1.0, 1.0))
        inputs["Subsurface Weight"] = tw
        if thin:
            # a thin wall: light from behind passes once, tinted by the Translucency Color
            inputs["Base Color"] = _times(_mix(tw, base, tcol), surface_dark)
            inputs["Thin Wall"] = Value(1.0)
            r["surface"] = "thin_translucent"
        else:
            vol = volume(p, FAMILY_UBER)
            inputs["Base Color"] = _skin_base(base, tw, tcol, vol, p.enum("Base Color Effect", "Scatter Only"),
                                              (surface_dark, volume_dark))
            radius, scale = _mean_free_path(vol, p.colour("Translucency Color", (1.0, 1.0, 1.0)))
            inputs["Subsurface Radius"] = Value(radius)
            inputs["Subsurface Scale"] = Value(scale)
            r["surface"] = "skin"
    elif not plain:
        inputs["Base Color"] = _times(base, surface_dark)

    # refraction
    rw = p.scalar("Refraction Weight", 0.0)
    if nominal(rw) > 0.0:
        tint_t = p.color("Refraction Color", (1.0, 1.0, 1.0))
        if p.number("Transmitted Measurement Distance", 0.0) > 0.0 and not thin:
            tint_t = _times(tint_t, p.color("Transmitted Color", (1.0, 1.0, 1.0)))
        if thin:
            r["surface"] = "thin_glass"
            r["thin_glass"] = {"weight": rw, "tint": tint_t}
        else:
            r["surface"] = "glass"
            inputs["Transmission Weight"] = rw
            inputs["IOR"] = Value(p.number("Refraction Index", 1.5))
            inputs["Metallic"] = Value(0.0)
            inputs["Base Color"] = _mix(rw, inputs["Base Color"], tint_t)

    _cutout(p, r)
    em, strength, per_area = _emission(p, r["warnings"])
    if em is not None:
        inputs["Emission Color"] = em
        inputs["Emission Strength"] = Value(strength)
        if per_area:
            r["emission_per_area"] = True  # the importer divides the strength by the surface's area
    r["normal"], r["bump"] = _normal_and_bump(p)
    r["uv"] = _uv(p)


def _pbrskin(p, r):
    inputs = r["inputs"]
    on = lambda name: p.flag(name + " Enable", True)  # noqa: E731

    base = p.color("Base Color", (0.8, 0.8, 0.8)) if on("Diffuse") else Value((0.0, 0.0, 0.0))
    if on("Makeup") and p.has("Makeup Weight"):
        mw = p.scalar("Makeup Weight", 0.0)
        if nominal(mw) > 0.0:
            base = _mix(mw, base, p.color("Makeup Base Color", (1.0, 1.0, 1.0)))
    metal = p.scalar("Metallicity", 0.0) if p.flag("Metallicity Enable", False) else Value(0.0)
    inputs.update({"Base Color": base, "Metallic": metal, "IOR": Value(1.5), "Specular IOR Level": Value(0.0),
                   "Roughness": Value(0.5), "Specular Tint": Value((1.0, 1.0, 1.0))})
    surface_dark, volume_dark = Value(1.0), Value(1.0)

    # dual lobe specular (pbr_skin.mdl): custom_curve_layer over the diffuse, normal reflectivity Specular Occusion
    # Facing x 0.08 x Dual Lobe Specular Reflectivity, grazing Specular Occlusion Grazing, each blended from 1 by the
    # Ambient Occlusion Weight (with its map, Genesis 9's "_SO" maps; the property does nothing without a map, and
    # the PBRSkin swatch, without one, is fully occluded) when Specular Occlusion Enable is on (PBRSkin.dsf: off by
    # default, facing 0.6, grazing 0.1); the second lobe (roughness x Specular Lobe 2 Roughness Mult) has the ratio's
    # share (Roughness2 Weight, PBRSkin.dsf); Detail scales the roughness
    if on("Dual Lobe Specular"):
        r1 = _times(p.scalar("Specular Lobe 1 Roughness", 0.5), p.scalar("Dual Lobe Specular Roughness Mult", 1.0))
        if p.flag("Detail Enable", False) and p.has("Detail Specular Roughness Mult"):
            r1 = _times(r1, _mix(p.scalar("Detail Weight", 1.0), Value(1.0),
                                 p.scalar("Detail Specular Roughness Mult", 1.0)))
        r2 = _times(r1, p.scalar("Specular Lobe 2 Roughness Mult", 1.0))
        facing, grazing = Value(1.0), Value(1.0)
        if p.flag("Specular Occlusion Enable", False):
            ow = p.scalar("Ambient Occlusion Weight", 1.0) if p.image("Ambient Occlusion Weight") else Value(1.0)
            facing = _mix(ow, Value(1.0), Value(max(0.0, p.number("Specular Occusion Facing", 0.6))))
            grazing = _mix(ow, Value(1.0), Value(max(1e-3, p.number("Specular Occlusion Grazing", 0.1))))
        weight = p.scalar("Dual Lobe Specular Weight", 0.0)
        level = _times(p.scalar("Dual Lobe Specular Reflectivity", 0.5), _quotient(facing, grazing))
        _specular_layer(r, inputs, weight, level, grazing, r1, Value((1.0, 1.0, 1.0)),
                        (r2, p.scalar("Dual Lobe Specular Ratio", 0.0)))
        surface_dark = _darkening(weight, grazing, LAYER_DARKENING_PBRSKIN)
        volume_dark = _darkening(weight, grazing, LAYER_DARKENING_PBRSKIN, VOLUME_PASSES_PBRSKIN)

    if on("Top Coat"):
        tcw = p.scalar("Top Coat Weight", 0.0)
        if nominal(tcw) > 0.0:
            inputs.update({"Coat Weight": tcw, "Coat Roughness": p.scalar("Top Coat Roughness", 0.0),
                           "Coat IOR": Value(ior_from_reflectivity(p.number("Top Coat Reflectivity", 0.5))),
                           "Coat Tint": p.color("Top Coat Color", (1.0, 1.0, 1.0))})
            surface_dark = _times(surface_dark, _darkening(tcw, share=LAYER_DARKENING_PBRSKIN_COAT))
            volume_dark = _times(volume_dark, _darkening(tcw, share=LAYER_DARKENING_PBRSKIN_COAT,
                                                         passes=VOLUME_PASSES_COAT))

    plain = _is_metal(metal)
    if on("Translucency"):
        tw = p.scalar("Translucency Weight", 0.0)
        if p.flag("Translucency Weight Inverted", False):  # pbr_skin.mdl: the weight is then the diffuse share
            tw = _one_minus(tw)
        if nominal(tw) > 0.0:
            vol = volume(p, FAMILY_PBRSKIN, scattering_on=p.flag("SSS Enable", True),
                         absorption_on=p.flag("Transmission Enable", True))
            tcol = p.color("Translucency Color", (1.0, 1.0, 1.0))
            inputs["Base Color"] = _skin_base(base, tw, tcol, vol, None, (surface_dark, volume_dark))
            inputs["Subsurface Weight"] = tw
            radius, scale = _mean_free_path(vol, p.colour("Translucency Color", (1.0, 1.0, 1.0)))
            inputs["Subsurface Radius"] = Value(radius)
            inputs["Subsurface Scale"] = Value(scale)
            r["surface"] = "skin"
    if r["surface"] != "skin" and not plain:
        inputs["Base Color"] = _times(base, surface_dark)

    _cutout(p, r)
    r["normal"], r["bump"] = _normal_and_bump(p, bump_on=on("Bump"), detail_on=True)
    r["uv"] = _uv(p)


def _hair(p, r):
    """Blended Dual Lobe Hair (plan item 8.2): a highlight glossy lobe over a hair glossy lobe, both tinted, over a base.

    As in Daz's dual_lobe_hair.mdl: weighted_layer(Highlight Weight, glossy tinted by the highlight colour, highlight
    roughness) over weighted_layer(Glossy Layer Weight, glossy tinted by the hair colour, base roughness) over the base.
    The colour is the hair's, not a diffuse one, so a Principled BSDF (white dielectric specular over a diffuse base)
    shows dark hair far too bright: the importer builds the layers as nodes (surface "hair_card").
    Approximations: the blended shader varies each colour from root to tip along the fibre (bias and gain); a card's
    fibre direction is not known here, so each colour is its average along the hair (`root_to_tip_mean`). The base is
    taken as the transmission colours, half diffuse reflection and half diffuse transmission (thin cards). Highlight
    separation and anisotropy are left out (they move the highlights, not the brightness).
    """
    inputs = r["inputs"]
    f = Value(root_to_tip_mean(p.number("Root To Tip Bias", 0.5), p.number("Root to Tip Gain", 0.5)))

    def blend(root, tip, single, default):
        if p.has(root) or p.has(tip):
            return _mix(f, p.color(root, default), p.color(tip, default))
        return p.color(single, default)

    def rough(label, default):
        ch = p.scalar(label, default)
        if not p.flag("Roughness Squared", True):  # Iray then uses the value as is; Blender squares its roughness
            c = constant(ch)
            ch = Value(math.sqrt(max(0.0, c))) if isinstance(c, float) else ch
        return ch

    hair = blend("Hair Root Color", "Hair Tip Color", "Hair Color", (0.5, 0.25, 0.1))
    r["surface"] = "hair_card"
    r["hair"] = {
        "highlight_weight": p.scalar("Highlight Weight", 0.11),
        "highlight_color": blend("Hair Root Highlight", "Hair Tip Highlight", "Hair Highlight", (1.0, 1.0, 1.0)),
        "highlight_roughness": rough("Highlight Roughness", 0.1),
        "glossy_weight": p.scalar(p.first("Glossy Layer Weight", "Hair Weight"), 1.0),
        "glossy_color": hair,
        "glossy_roughness": rough("Base Roughness", 0.2),
        "base_color": blend("Root Transmission Color", "Tip Transmission Color", "Viewport Color", (0.5, 0.5, 0.5)),
    }
    inputs["Base Color"] = hair  # what a viewport or a Principled fallback shows
    r["thin_walled"] = True
    _cutout(p, r)
    r["normal"], r["bump"] = _normal_and_bump(p)
    r["uv"] = _uv(p)


def _generic(p, r):
    """Other shaders (Daz Studio Default, AoA, ...): the common channels by label, as before plan item 5."""
    inputs = r["inputs"]
    inputs["Base Color"] = p.color(p.first("Base Color", "Diffuse Color"), (0.8, 0.8, 0.8))
    if p.has("Glossy Roughness") or p.has("Specular Lobe 1 Roughness"):
        inputs["Roughness"] = p.scalar(p.first("Glossy Roughness", "Specular Lobe 1 Roughness"), 0.5)
    elif p.has("Glossiness"):
        inputs["Roughness"] = OneMinus(p.scalar("Glossiness", 0.5))
    if p.has("Metallic Weight") or p.has("Metallicity"):
        inputs["Metallic"] = p.scalar(p.first("Metallicity", "Metallic Weight"), 0.0)
    _cutout(p, r, labels=("Cutout Opacity", "Opacity Strength"))
    r["normal"], r["bump"] = _normal_and_bump(p)
    r["uv"] = _uv(p)


def _tex(p, label, data):
    img = p.image(label)
    return Texture(img, data) if img else None


def _cutout(p, r, labels=("Cutout Opacity",)):
    label = p.first(*labels)
    alpha = p.scalar(label, 1.0)
    c = constant(alpha)
    if c is not None and _mean(c) >= 1.0:
        return
    r["inputs"]["Alpha"] = alpha
    if r["surface"] in ("opaque",):
        r["surface"] = "cutout"
    r["transparent"] = True


def recipe(material, resolve=lambda path: path):
    """The Principled recipe of a package Material record. `resolve` maps MaterialValue.image to a file path."""
    p = _Props(material.get("properties", {}), resolve)
    r = _base_recipe()
    r["family"] = family(material.get("shader"))
    r["transparent"] = False
    if r["family"] == FAMILY_UBER:
        _uber(p, r)
    elif r["family"] == FAMILY_PBRSKIN:
        _pbrskin(p, r)
    elif r["family"] == FAMILY_HAIR:
        _hair(p, r)
    else:
        _generic(p, r)
    if r["surface"] in ("thin_glass", "glass") and r["specular"] is not None:
        # refraction keeps one Principled BSDF: the layer folds into its specular level (F90 1, as before 18.2)
        s = r["specular"]
        r["inputs"]["Specular IOR Level"] = _times(s["weight"], s["level"])
        if s.get("second"):
            r["inputs"]["Roughness"] = _mix(s["second"]["share"], r["inputs"]["Roughness"], s["second"]["roughness"])
        r["specular"] = None
    if r["surface"] == "thin_glass":
        r["transparent"] = True
    return r


def describe(r):
    """A short, name-independent signature of a recipe (tests compare it across renamed materials)."""
    return f"{r['family']}/{r['surface']}"
