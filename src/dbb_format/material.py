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
    return 0.0


def textures(ch):
    """Every Texture in a channel tree."""
    if isinstance(ch, Texture):
        return [ch]
    if isinstance(ch, Product):
        return [t for f in ch.factors for t in textures(f)]
    if isinstance(ch, OneMinus):
        return textures(ch.x)
    if isinstance(ch, Mix):
        return textures(ch.fac) + textures(ch.a) + textures(ch.b)
    if isinstance(ch, Sum):
        return [t for x in ch.terms for t in textures(x)]
    return []


def _mean(v):
    return sum(v) / len(v) if isinstance(v, tuple) else v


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
# Approximation: under "Scatter & Transmit" Iray weights the diffuse reflection by the base colour's intensity, which
# a recipe cannot read from a texture; skin colour maps are taken to have this linear luminance.
SKIN_BASE_LUMINANCE = 0.3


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
    f0 = max(1e-6, min(0.999, 0.08 * r))
    s = math.sqrt(f0)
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

    Total diffuse reflectance of a semi-infinite medium (dipole approximation, Jensen et al. 2001), with a matched
    boundary (A = 1): the Iray surface layer above the volume is a diffuse transmission lobe, not a dielectric
    interface. Without absorption everything that enters leaves again (under even lighting), so 1.
    """
    if vol is None:
        return (1.0, 1.0, 1.0)
    out = []
    for sa, ss in zip(*vol):
        if sa <= 0.0:
            out.append(1.0)
            continue
        a = ss / (sa + ss)
        s = math.sqrt(3.0 * (1.0 - a))
        out.append(0.5 * a * (1.0 + math.exp(-4.0 / 3.0 * s)) * math.exp(-s))
    return tuple(out)


def _mean_free_path(vol):
    """Principled Subsurface Radius (relative) and Scale (m): the reduced mean free path 1 / (sigma_a + sigma_s')."""
    if vol is None:
        return DEFAULT_RADIUS, DEFAULT_SSS_SCALE_M
    lengths = [0.01 / (a + s) if a + s > 0.0 else MAX_SSS_SCALE_M for a, s in zip(*vol)]  # cm -> m
    scale = min(MAX_SSS_SCALE_M, max(MIN_SSS_SCALE_M, max(lengths)))
    return tuple(max(1e-3, min(1.0, x / max(lengths))) for x in lengths), scale


def _skin_base(base, tw, tcol, vol, base_effect):
    """Base Color of a translucent surface over a volume, as the brightness Iray shows.

    Iray's surface is diffuse reflection (weight w_d) over diffuse transmission tinted by the Translucency Color
    (weight 1 - w_d). Light transmitted into the volume comes back with the interior reflectance K and leaves through
    the same layer, so the surface shows about (1 - tw) * Base + (1 - w_d)^2 * K * T^2 (repeated reflections inside
    are left out). w_d = 1 - tw ("Scatter Only", PBRSkin); with "Scatter & Transmit" Iray also scales w_d by the base
    colour's intensity (SKIN_BASE_LUMINANCE here). The reflected part, (1 - tw) * Base, is the same in both modes.
    """
    k = interior_reflectance(vol)
    t = min(1.0, max(0.0, nominal(tw)))
    wd = 1.0 - t if base_effect in (None, "Scatter Only") else (1.0 - t) * SKIN_BASE_LUMINANCE
    gain = tuple((1.0 - wd) ** 2 * x for x in k)
    reflected = _times(_one_minus(tw), base)
    return _sum(reflected, _times(_times(Value(gain), tcol), tcol))


def _uv(p):
    return {
        "set": p.enum("UV Set", None),
        "tiles": (p.number("Horizontal Tiles", 1.0) or 1.0, p.number("Vertical Tiles", 1.0) or 1.0),
        "offset": (p.number("Horizontal Offset", 0.0), p.number("Vertical Offset", 0.0)),
    }


def _normal_and_bump(p, bump_on=True):
    normal = None
    img = p.image("Normal Map")
    if img:
        normal = {"image": img, "strength": p.number("Normal Map", 1.0)}
    bump = None
    if bump_on:
        img = p.image("Base Bump") or p.image("Bump Strength")
        if img:
            # Approximation: Iray scales the height map by the Base Bump value; 1 unit is taken as 1 mm here.
            value = p.number(p.first("Base Bump", "Bump Strength"), 1.0)
            bump = {"image": img, "strength": 1.0, "distance": max(0.0, value) * 0.001}
    return normal, bump


def _emission(p, warnings):
    col = p.color("Emission Color", (0.0, 0.0, 0.0))
    c = constant(col)
    if c is not None and (max(c) if isinstance(c, tuple) else c) <= 0.0:
        return None, 0.0
    units = p.enum("Luminance Units", "cd/m^2")
    lum = p.number("Luminance", 1500.0)
    factor = {"cd/m^2": 1.0, "kcd/m^2": 1000.0, "cd/ft^2": 10.764, "cd/cm^2": 10000.0}.get(units)
    if factor is None:
        warnings.append(f"emission in {units} converted with strength 1")
        return col, 1.0
    # Approximation: Daz's default 1500 cd/m^2 shows as a lit surface; mapped to strength 1.
    return col, lum * factor / 1500.0


# ------------------------------------------------------------------ recipes

def _base_recipe():
    return {
        "family": FAMILY_GENERIC,
        "surface": "opaque",
        "inputs": {},
        "normal": None,
        "bump": None,
        "uv": {"set": None, "tiles": (1.0, 1.0), "offset": (0.0, 0.0)},
        "thin_glass": None,
        "hair": None,
        "warnings": [],
    }


def _uber(p, r):
    inputs = r["inputs"]
    mixing = p.enum("Base Mixing", "PBR Metallicity/Roughness")
    thin = p.flag("Thin Walled", True)

    base = p.color(p.first("Base Color", "Diffuse Color"), (0.8, 0.8, 0.8))
    if mixing == "Weighted":
        base = _times(base, p.scalar("Diffuse Weight", 1.0))
    metal = p.scalar(p.first("Metallicity", "Metallic Weight"), 0.0) if mixing == "PBR Metallicity/Roughness" \
        else Value(0.0)

    # glossy layer
    if mixing == "PBR Specular/Glossiness":
        rough = OneMinus(p.scalar("Glossiness", 0.0))
        spec_rgb = p.colour("Glossy Specular", (0.04, 0.04, 0.04))
        peak = max(spec_rgb)
        spec = _product(min(1.0, peak / 0.08), _tex(p, "Glossy Specular", True))
        tint = Value(tuple(x / peak for x in spec_rgb)) if peak > 1e-6 else Value((1.0, 1.0, 1.0))
    else:
        rough = p.scalar("Glossy Roughness", 0.5)
        weight = p.scalar("Glossy Weight" if mixing == "Weighted" else "Glossy Layered Weight", 0.0)
        # Principled's specular level 0.5 is 4 % at IOR 1.5, the same as Iray's reflectivity 0.5 (0.08 * r).
        spec = _times(weight, p.scalar("Glossy Reflectivity", 0.5))
        tint = p.color("Glossy Color", (1.0, 1.0, 1.0))

    # dual lobe specular (Genesis 3/8 skins): replaces the glossy layer when it is the stronger one
    dls_w = p.scalar("Dual Lobe Specular Weight", 0.0)
    if nominal(dls_w) > 0.0:
        dls = _times(dls_w, p.scalar("Dual Lobe Specular Reflectivity", 0.5))
        r1 = p.scalar("Specular Lobe 1 Roughness", 0.5)
        r2 = p.scalar("Specular Lobe 2 Roughness", 0.5)
        dls_rough = _mix(p.scalar("Dual Lobe Specular Ratio", 0.0), r1, r2)
        if nominal(dls) >= nominal(spec):
            spec, rough, tint = dls, dls_rough, Value((1.0, 1.0, 1.0))

    inputs.update({"Base Color": base, "Metallic": metal, "Roughness": rough, "Specular IOR Level": spec,
                   "Specular Tint": tint, "IOR": Value(1.5)})

    # translucency
    tw = p.scalar("Translucency Weight", 0.0)
    if nominal(tw) > 0.0:
        tcol = p.color("Translucency Color", (1.0, 1.0, 1.0))
        inputs["Subsurface Weight"] = tw
        if thin:
            # a thin wall: light from behind passes once, tinted by the Translucency Color
            inputs["Base Color"] = _mix(tw, base, tcol)
            inputs["Thin Wall"] = Value(1.0)
            r["surface"] = "thin_translucent"
        else:
            vol = volume(p, FAMILY_UBER)
            inputs["Base Color"] = _skin_base(base, tw, tcol, vol, p.enum("Base Color Effect", "Scatter Only"))
            radius, scale = _mean_free_path(vol)
            inputs["Subsurface Radius"] = Value(radius)
            inputs["Subsurface Scale"] = Value(scale)
            r["surface"] = "skin"

    # top coat
    tcw = p.scalar("Top Coat Weight", 0.0)
    if nominal(tcw) > 0.0:
        mode = p.enum("Top Coat Layering Mode", "Reflectivity")
        if mode == "Fresnel":
            coat_ior = p.number("Top Coat IOR", 1.5)
        elif mode == "Reflectivity":
            coat_ior = ior_from_reflectivity(p.number("Reflectivity", 0.5))
        else:
            coat_ior = 1.5
        coat_rough = OneMinus(p.scalar("Top Coat Glossiness", 0.0)) if mixing == "PBR Specular/Glossiness" \
            else p.scalar("Top Coat Roughness", 0.0)
        inputs.update({"Coat Weight": tcw, "Coat Roughness": coat_rough, "Coat IOR": Value(coat_ior),
                       "Coat Tint": p.color("Top Coat Color", (1.0, 1.0, 1.0))})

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
    em, strength = _emission(p, r["warnings"])
    if em is not None:
        inputs["Emission Color"] = em
        inputs["Emission Strength"] = Value(strength)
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

    spec, rough = Value(0.0), Value(0.5)
    if on("Dual Lobe Specular"):
        spec = _times(p.scalar("Dual Lobe Specular Weight", 0.0), p.scalar("Dual Lobe Specular Reflectivity", 0.5))
        r1 = _times(p.scalar("Specular Lobe 1 Roughness", 0.5), p.scalar("Dual Lobe Specular Roughness Mult", 1.0))
        r2 = _times(r1, p.scalar("Specular Lobe 2 Roughness Mult", 1.0))
        rough = _mix(p.scalar("Dual Lobe Specular Ratio", 0.0), r1, r2)
    inputs.update({"Base Color": base, "Metallic": metal, "Roughness": rough, "Specular IOR Level": spec,
                   "Specular Tint": Value((1.0, 1.0, 1.0)), "IOR": Value(1.5)})

    if on("Translucency"):
        tw = p.scalar("Translucency Weight", 0.0)
        if p.flag("Translucency Weight Inverted", False):  # pbr_skin.mdl: the weight is then the diffuse share
            tw = _one_minus(tw)
        if nominal(tw) > 0.0:
            vol = volume(p, FAMILY_PBRSKIN, scattering_on=p.flag("SSS Enable", True),
                         absorption_on=p.flag("Transmission Enable", True))
            inputs["Base Color"] = _skin_base(base, tw, p.color("Translucency Color", (1.0, 1.0, 1.0)), vol, None)
            inputs["Subsurface Weight"] = tw
            radius, scale = _mean_free_path(vol)
            inputs["Subsurface Radius"] = Value(radius)
            inputs["Subsurface Scale"] = Value(scale)
            r["surface"] = "skin"

    if on("Top Coat"):
        tcw = p.scalar("Top Coat Weight", 0.0)
        if nominal(tcw) > 0.0:
            inputs.update({"Coat Weight": tcw, "Coat Roughness": p.scalar("Top Coat Roughness", 0.0),
                           "Coat IOR": Value(ior_from_reflectivity(p.number("Top Coat Reflectivity", 0.5))),
                           "Coat Tint": p.color("Top Coat Color", (1.0, 1.0, 1.0))})

    _cutout(p, r)
    r["normal"], r["bump"] = _normal_and_bump(p, bump_on=on("Bump"))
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
    if r["surface"] == "thin_glass":
        r["transparent"] = True
    return r


def describe(r):
    """A short, name-independent signature of a recipe (tests compare it across renamed materials)."""
    return f"{r['family']}/{r['surface']}"
