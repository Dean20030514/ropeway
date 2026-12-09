# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz material -> Principled recipe (src/dbb_format/material.py). Property sets are written here by hand."""

import copy
import math
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
from dbb_format import lights
from dbb_format import material as M
from dbb_format.material import Mix, OneMinus, Product, Sum, Texture, Value


def mat(shader, name="Surface", **props):
    """A Material record; keyword names use '_' for spaces, a (value, image) tuple sets a map."""
    out = {}
    for key, v in props.items():
        label = key.replace("_", " ")
        value, image = v if isinstance(v, tuple) and len(v) == 2 and (v[1] is None or isinstance(v[1], str)) \
            else (v, None)
        out[label] = {"value": list(value) if isinstance(value, tuple) else value, "image": image}
    return {"name": name, "shader": shader, "properties": out}


UBER_DEFAULTS = dict(
    Base_Mixing="PBR Metallicity/Roughness", Base_Color=(0.5, 0.5, 0.5), Metallicity=0.0, Glossy_Layered_Weight=0.0,
    Glossy_Reflectivity=0.5, Glossy_Roughness=0.3, Glossy_Color=(1.0, 1.0, 1.0), Dual_Lobe_Specular_Weight=0.0,
    Translucency_Weight=0.0, Refraction_Weight=0.0, Refraction_Index=1.5, Thin_Walled=True, Top_Coat_Weight=0.0,
    Cutout_Opacity=1.0, Emission_Color=(0.0, 0.0, 0.0), Normal_Map=1.0, Base_Bump=0.0, UV_Set="Default UVs",
)


def uber(name="Surface", **overrides):
    props = dict(UBER_DEFAULTS)
    props.update(overrides)
    return mat("Iray Uber", name, **props)


def ev(ch, maps=None):
    """A channel's value with each texture replaced by maps[path] (default 1): checks recipes by their numbers."""
    maps = maps or {}

    def go(c):
        if isinstance(c, M.Texture):
            return maps.get(c.path, 1.0)
        if isinstance(c, M.Value):
            return c.v
        if isinstance(c, M.Product):
            out = 1.0
            for f in c.factors:
                out = M._mul(out, go(f))
            return out
        if isinstance(c, M.OneMinus):
            return M._sub(1.0, go(c.x))
        if isinstance(c, M.Mix):
            return M._lerp(go(c.a), go(c.b), go(c.fac))
        if isinstance(c, M.Sum):
            return M._add([go(x) for x in c.terms])
        if isinstance(c, M.Mono):
            return M._reduce(go(c.x), c.mode)
        if isinstance(c, M.Quotient):
            return M._div(go(c.a), go(c.b))
        raise TypeError(c)
    v = go(ch)
    return tuple(v) if isinstance(v, tuple) else (v, v, v)


def skin_brightness(base, tw, tcol, k, effect="Scatter Only", dark=(1.0, 1.0)):
    """Plan item 18.2's model of what Iray shows of a translucent surface over a volume (per channel); `dark`: what
    the layers over it leave of the reflected part and of the volume's."""
    once, passes = dark
    if effect in ("Scatter & Transmit", "Scatter & Transmit Intensity"):
        mono = max(base) if effect.endswith("Intensity") else sum(base) / 3
        wd, tint = (1 - tw) * mono, tuple(b / max(base) for b in base)
    else:
        wd, tint = 1 - tw, base
    out = []
    for c in range(3):
        r = wd * tint[c]
        out.append(r * once + (1 - wd) ** 2 * tcol[c] ** 2 * k[c] / (1 - r * k[c]) * passes)
    return tuple(out)


def close(test, got, want, places=6):
    for g, w in zip(got, want):
        test.assertAlmostEqual(g, w, places=places)


class FamilyTest(unittest.TestCase):
    def test_family(self):
        self.assertEqual(M.family("Iray Uber"), M.FAMILY_UBER)
        self.assertEqual(M.family("PBRSkin"), M.FAMILY_PBRSKIN)
        for other in ("DAZ Studio Default", "AoA_Subsurface", "omUberSurface", "", None):
            self.assertEqual(M.family(other), M.FAMILY_GENERIC, other)
        for hair in ("Blended Dual Lobe Hair", "Dual Lobe Hair"):
            self.assertEqual(M.family(hair), M.FAMILY_HAIR, hair)

    def test_ior_from_reflectivity(self):
        self.assertAlmostEqual(M.ior_from_reflectivity(0.5), 1.5, places=6)
        self.assertGreater(M.ior_from_reflectivity(1.0), M.ior_from_reflectivity(0.5))


class UberTest(unittest.TestCase):
    def test_plain_metal_rough(self):
        r = M.recipe(uber(Glossy_Layered_Weight=1.0, Glossy_Reflectivity=0.5))
        self.assertEqual(M.describe(r), "uber/opaque")
        self.assertEqual(r["inputs"]["Specular IOR Level"], Value(0.5))
        self.assertEqual(r["inputs"]["Roughness"], Value(0.3))
        self.assertFalse(r["transparent"])
        self.assertEqual(r["uv"]["set"], "Default UVs")

    def test_maps_multiply_and_use_the_right_colour_space(self):
        r = M.recipe(uber(Base_Color=((1.0, 1.0, 1.0), "C:/t/base.jpg"), Metallicity=(1.0, "C:/t/metal.jpg"),
                          Glossy_Layered_Weight=(1.0, "C:/t/spec.jpg"), Glossy_Reflectivity=(0.8, "C:/t/rough.jpg")))
        i = r["inputs"]
        self.assertEqual(i["Metallic"], Texture("C:/t/metal.jpg", True))
        # plan item 18.2: a mapped glossy weight is a second Principled BSDF mixed over the first by the map
        self.assertEqual(i["Specular IOR Level"], Value(0.0))
        self.assertEqual(r["specular"], {"weight": Texture("C:/t/spec.jpg", True),
                                         "level": Product([Value(0.8), Texture("C:/t/rough.jpg", True)]),
                                         "second": None})
        self.assertEqual(i["Base Color"], Product([Texture("C:/t/base.jpg", False),
                                                   OneMinus(Product([Value(M.LAYER_DARKENING),
                                                                     Texture("C:/t/spec.jpg", True)]))]))

    def test_specular_glossiness_mode(self):
        r = M.recipe(uber(Base_Mixing="PBR Specular/Glossiness", Glossiness=(0.7, "C:/t/g.jpg"),
                          Glossy_Specular=(0.04, 0.04, 0.04), Metallicity=1.0))
        i = r["inputs"]
        self.assertEqual(i["Roughness"], OneMinus(Product([Value(0.7), Texture("C:/t/g.jpg", True)])))
        self.assertAlmostEqual(M.constant(i["Specular IOR Level"]), 0.5)
        self.assertEqual(i["Metallic"], Value(0.0))  # metallicity is a metal/rough-mode channel

    def test_eye_moisture_is_thin_glass(self):
        r = M.recipe(uber(Refraction_Weight=1.0, Refraction_Index=1.38, Thin_Walled=True,
                          Glossy_Layered_Weight=0.4, Glossy_Roughness=0.0, Normal_Map=(1.0, "textures/eye_n.png")),
                     resolve=lambda p: "D:/pkg/" + p if not p.startswith("C:") else p)
        self.assertEqual(M.describe(r), "uber/thin_glass")
        self.assertTrue(r["transparent"])
        self.assertEqual(r["thin_glass"]["weight"], Value(1.0))
        self.assertEqual(r["thin_glass"]["tint"], Value((1.0, 1.0, 1.0)))
        self.assertNotIn("Transmission Weight", r["inputs"])  # no glass shadows, no refraction needed in EEVEE
        self.assertEqual(r["normal"], {"image": "D:/pkg/textures/eye_n.png", "strength": 1.0})

    def test_tear_keeps_its_cutout(self):
        r = M.recipe(uber(Refraction_Weight=1.0, Cutout_Opacity=(1.0, "C:/t/tear_o.jpg")))
        self.assertEqual(M.describe(r), "uber/thin_glass")
        self.assertEqual(r["inputs"]["Alpha"], Texture("C:/t/tear_o.jpg", True))

    def test_solid_glass(self):
        r = M.recipe(uber(Refraction_Weight=1.0, Refraction_Index=1.45, Thin_Walled=False, Metallicity=1.0))
        self.assertEqual(M.describe(r), "uber/glass")
        i = r["inputs"]
        self.assertEqual(i["Transmission Weight"], Value(1.0))
        self.assertEqual(i["IOR"], Value(1.45))
        self.assertEqual(i["Metallic"], Value(0.0))

    def test_eyelashes_are_cutout(self):
        r = M.recipe(uber(Base_Color=(0.0, 0.0, 0.0), Cutout_Opacity=(1.0, "C:/t/lash_c.jpg")))
        self.assertEqual(M.describe(r), "uber/cutout")
        self.assertTrue(r["transparent"])
        self.assertEqual(r["inputs"]["Alpha"], Texture("C:/t/lash_c.jpg", True))

    def test_constant_cutout(self):
        r = M.recipe(uber(Cutout_Opacity=0.25))
        self.assertEqual(r["inputs"]["Alpha"], Value(0.25))
        self.assertNotIn("Alpha", M.recipe(uber())["inputs"])

    def test_volume_skin_with_dual_lobe(self):
        r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=(0.6, "C:/t/tw.jpg"),
                          Translucency_Color=((1.0, 1.0, 1.0), "C:/t/sss.jpg"), Base_Color=((1, 1, 1), "C:/t/d.jpg"),
                          Transmitted_Color=(0.8, 0.4, 0.2), Transmitted_Measurement_Distance=1.5, SSS_Mode="Mono",
                          SSS_Amount=1.0, Scattering_Measurement_Distance=0.5, Base_Color_Effect="Scatter Only",
                          Dual_Lobe_Specular_Weight=1.0, Dual_Lobe_Specular_Reflectivity=0.6,
                          Specular_Lobe_1_Roughness=0.6, Specular_Lobe_2_Roughness=0.3, Dual_Lobe_Specular_Ratio=0.25))
        self.assertEqual(M.describe(r), "uber/skin")
        i = r["inputs"]
        tw = Product([Value(0.6), Texture("C:/t/tw.jpg", True)])
        self.assertEqual(i["Subsurface Weight"], tw)
        sa = tuple(-math.log(c) / 1.5 for c in (0.8, 0.4, 0.2))
        ss = (2.0, 2.0, 2.0)  # SSS Amount 1 over 0.5 cm
        k = M.interior_reflectance((sa, ss))
        maps = {"C:/t/tw.jpg": 0.5, "C:/t/d.jpg": (0.6, 0.4, 0.3), "C:/t/sss.jpg": (0.9, 0.5, 0.4)}
        self.assertEqual({t.path for t in M.textures(i["Base Color"])}, set(maps))
        # per pixel: the reflected part plus what comes back out of the volume (Iray Uber's dual lobe: no darkening)
        close(self, ev(i["Base Color"], maps), skin_brightness((0.6, 0.4, 0.3), 0.3, (0.9, 0.5, 0.4), k))
        # subsurface size: the reduced mean free path 1 / (sigma_a + sigma_s'), cm -> m (a mapped Translucency Color
        # does not tint it)
        lengths = [0.01 / (a + s) for a, s in zip(sa, ss)]
        self.assertAlmostEqual(M.constant(i["Subsurface Scale"]), max(lengths))
        for got, want in zip(M.constant(i["Subsurface Radius"]), lengths):
            self.assertAlmostEqual(got, want / max(lengths))
        # dual lobe of weight 1: the surface's Principled BSDF is lobe 1, a second one lobe 2, mixed in by the ratio
        # (lobe 2's share: the uber-dual-lobe swatch)
        self.assertAlmostEqual(M.constant(i["Specular IOR Level"]), 0.6)
        self.assertAlmostEqual(M.constant(i["Roughness"]), 0.6)
        self.assertEqual(r["specular"], {"weight": Value(1.0), "level": Value(0.6),
                                         "second": {"roughness": Value(0.3), "share": Value(0.25)}})
        self.assertNotIn("Thin Wall", i)

    def test_skin_scale_is_the_mean_free_path(self):
        # Genevieve 7's face (Genesis 3): before, the larger measurement distance (10 cm) gave a 5 cm subsurface
        # scale, and light wandered into the eye sockets and mouth in Cycles (dark patches)
        r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=(0.465, 0.03, 0.017),
                          Transmitted_Color=(0.47, 0.673, 0.673), Transmitted_Measurement_Distance=10.0,
                          SSS_Mode="Mono", SSS_Amount=2.0662, Scattering_Measurement_Distance=0.75,
                          SSS_Direction=-0.65, Base_Color_Effect="Scatter & Transmit"))
        sigma_t = [-math.log(t) / 10.0 + 2.0662 / 0.75 * 1.65 for t in (0.47, 0.673, 0.673)]
        # plan item 18.2: the Translucency Color tints the radius (red passes, green and blue hardly do)
        lengths = [0.01 / s * t for s, t in zip(sigma_t, (0.465, 0.03, 0.017))]
        self.assertAlmostEqual(M.constant(r["inputs"]["Subsurface Scale"]), max(lengths))
        close(self, M.constant(r["inputs"]["Subsurface Radius"]), [x / max(lengths) for x in lengths])
        self.assertLess(M.constant(r["inputs"]["Subsurface Scale"]), 0.003)
        # with a map (Genevieve 7's) its multiplier tints the radius: without it Genevieve 7's ears came out 1.43 x
        # Iray in Cycles, bluish (plan item 18.2)
        tinted = r["inputs"]["Subsurface Radius"], r["inputs"]["Subsurface Scale"]
        r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=((0.465, 0.03, 0.017), "C:/t/tc.jpg"),
                          Transmitted_Color=(0.47, 0.673, 0.673), Transmitted_Measurement_Distance=10.0,
                          SSS_Mode="Mono", SSS_Amount=2.0662, Scattering_Measurement_Distance=0.75,
                          SSS_Direction=-0.65, Base_Color_Effect="Scatter & Transmit"))
        self.assertEqual((r["inputs"]["Subsurface Radius"], r["inputs"]["Subsurface Scale"]), tinted)

    def test_translucent_skin_is_darker_than_its_maps(self):
        # Iray sends the translucent share into the volume, where part of it is absorbed: a dark, strongly absorbing
        # skin (Laura G9-like values) shows much darker than mixing the base and translucency colours
        base, tcol = (0.25, 0.12, 0.07), (0.35, 0.18, 0.12)
        for effect in ("Scatter Only", "Scatter & Transmit"):
            r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.85, Base_Color=base, Translucency_Color=tcol,
                              Transmitted_Color=(0.949, 0.201, 0.101), Transmitted_Measurement_Distance=0.1,
                              SSS_Mode="Chromatic", SSS_Color=(0.947, 0.44, 0.539),
                              Scattering_Measurement_Distance=0.015, SSS_Direction=-0.7, Base_Color_Effect=effect))
            got = M.constant(r["inputs"]["Base Color"])
            mixed = tuple(b + (t - b) * 0.85 for b, t in zip(base, tcol))
            reflected = skin_brightness(base, 0.85, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), effect)
            for g, m, b in zip(got, mixed, reflected):
                self.assertLess(g, 0.6 * m, effect)
                self.assertGreater(g, b, effect)  # the reflected part, plus what the volume returns
        only = M.constant(M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=(1, 1, 1),
                                        Base_Color_Effect="Scatter Only"))["inputs"]["Base Color"])
        transmit = M.constant(M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=(1, 1, 1),
                                            Base_Color_Effect="Scatter & Transmit"))["inputs"]["Base Color"])
        self.assertGreater(transmit[0], only[0])  # "Scatter & Transmit" sends more light through

    def test_interior_reflectance(self):
        self.assertEqual(M.interior_reflectance(None), (1.0, 1.0, 1.0))
        k = M.interior_reflectance(((0.0, 1.0, 1.0), (5.0, 0.0, 9.0)))
        self.assertEqual(k[0], 1.0)  # no absorption: all light leaves again
        self.assertEqual(k[1], 0.0)  # no scattering: nothing comes back
        s = math.sqrt(1.0 / 10.0)  # sigma_a 1, sigma_s' 9: albedo 0.9
        self.assertAlmostEqual(k[2], (1 - s) * (1 - 0.139 * s) / (1 + 1.17 * s))
        # the PBRSkin swatch's volume as exported (plan item 18.2): a Monte Carlo random walk with its Henyey-Greenstein
        # scattering (g -0.7) gave 0.528, 0.415, 0.311 (this fit: 2-5 % low); the dipole used before gave 0.433, 0.310,
        # 0.210
        sa = tuple(-math.log(c) / 0.1 for c in (0.949, 0.201, 0.101))
        ss = tuple(-math.log(c) / 0.015 * 1.7 for c in (0.94896, 0.44232, 0.54180))
        for got, mc in zip(M.interior_reflectance((sa, ss)), (0.528, 0.415, 0.311)):
            self.assertLess(abs(got - mc) / mc, 0.06)
        ks = [M.interior_reflectance(((x,) * 3, (10.0,) * 3))[0] for x in (0.1, 1.0, 10.0, 100.0)]
        self.assertEqual(ks, sorted(ks, reverse=True))

    def test_scatter_and_transmit_per_pixel(self):
        # irayubermaterial.mdl: "Scatter & Transmit" reflects the base colour normalised to its largest channel with
        # weight (1 - tw) x its average ("... Intensity": its largest channel), read per pixel from the map
        for effect in ("Scatter & Transmit", "Scatter & Transmit Intensity", "Scatter Only"):
            r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=(0.8, 0.4, 0.3),
                              Base_Color=((1.0, 1.0, 1.0), "C:/t/d.jpg"), Transmitted_Color=(0.9, 0.5, 0.4),
                              Transmitted_Measurement_Distance=0.5, SSS_Mode="Mono", SSS_Amount=1.0,
                              Scattering_Measurement_Distance=0.5, Base_Color_Effect=effect))
            vol = M.volume(M._Props(uber(Thin_Walled=False, Transmitted_Color=(0.9, 0.5, 0.4),
                                         Transmitted_Measurement_Distance=0.5, SSS_Mode="Mono", SSS_Amount=1.0,
                                         Scattering_Measurement_Distance=0.5)["properties"], lambda x: x),
                           M.FAMILY_UBER)
            k = M.interior_reflectance(vol)
            for base in ((0.6, 0.3, 0.2), (0.2, 0.2, 0.2)):
                got = ev(r["inputs"]["Base Color"], {"C:/t/d.jpg": base})
                close(self, got, skin_brightness(base, 0.5, (0.8, 0.4, 0.3), k, effect), places=5)
        r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Base_Color=(0.6, 0.3, 0.2),
                          Base_Color_Effect="Scatter & Transmit"))
        self.assertIsNotNone(M.constant(r["inputs"]["Base Color"]))  # constants fold

    def test_glossy_layer_weight_is_a_mix(self):
        # plan item 18.2: Iray's glossy layer reflects with F90 = weight; Blender's specular level keeps F90 at 1, so a
        # weight below 1 is a second Principled BSDF mixed over the first, and the layer darkens its base
        r = M.recipe(uber(Glossy_Layered_Weight=0.5, Glossy_Reflectivity=0.8, Base_Color=(0.5, 0.5, 0.5)))
        i = r["inputs"]
        self.assertEqual(i["Specular IOR Level"], Value(0.0))
        self.assertEqual({k: M.constant(v) for k, v in r["specular"].items() if k != "second"},
                         {"weight": 0.5, "level": 0.8})
        self.assertIsNone(r["specular"]["second"])
        close(self, M.constant(i["Base Color"]), [0.5 * (1 - 0.5 * M.LAYER_DARKENING)] * 3)
        r = M.recipe(uber(Glossy_Layered_Weight=0.0))
        self.assertIsNone(r["specular"])
        self.assertEqual(r["inputs"]["Specular IOR Level"], Value(0.0))
        # metal has no diffuse base to darken
        r = M.recipe(uber(Glossy_Layered_Weight=1.0, Metallicity=1.0, Base_Color=(0.5, 0.5, 0.5)))
        self.assertEqual(M.constant(r["inputs"]["Base Color"]), (0.5, 0.5, 0.5))

    def test_unsquared_roughness(self):
        r = M.recipe(uber(Glossy_Layered_Weight=1.0, Glossy_Roughness=0.25, Roughness_Squared=False))
        self.assertAlmostEqual(M.constant(r["inputs"]["Roughness"]), 0.5)
        r = M.recipe(uber(Glossy_Layered_Weight=1.0, Glossy_Roughness=0.25, Roughness_Squared=True))
        self.assertAlmostEqual(M.constant(r["inputs"]["Roughness"]), 0.25)

    def test_glass_keeps_one_principled(self):
        r = M.recipe(uber(Refraction_Weight=1.0, Glossy_Layered_Weight=0.4, Glossy_Reflectivity=0.5))
        self.assertIsNone(r["specular"])
        self.assertAlmostEqual(M.constant(r["inputs"]["Specular IOR Level"]), 0.2)
        self.assertTrue(r["thin_walled"])
        self.assertFalse(M.recipe(uber(Thin_Walled=False))["thin_walled"])

    def test_thin_translucency_uses_thin_wall(self):
        r = M.recipe(uber(Thin_Walled=True, Translucency_Weight=0.5, Translucency_Color=(0.2, 0.6, 0.1)))
        self.assertEqual(M.describe(r), "uber/thin_translucent")
        self.assertEqual(r["inputs"]["Thin Wall"], Value(1.0))
        self.assertNotIn("Subsurface Radius", r["inputs"])

    def test_top_coat(self):
        r = M.recipe(uber(Top_Coat_Weight=(1.0, "C:/t/tc.jpg"), Top_Coat_Roughness=0.2, Top_Coat_Color=(0.5, 0.5, 0.5),
                          Top_Coat_Layering_Mode="Fresnel", Top_Coat_IOR=1.4))
        i = r["inputs"]
        self.assertEqual(i["Coat Weight"], Texture("C:/t/tc.jpg", True))
        self.assertEqual(i["Coat IOR"], Value(1.4))
        self.assertEqual(i["Coat Tint"], Value((0.5, 0.5, 0.5)))
        r = M.recipe(uber(Top_Coat_Weight=1.0, Top_Coat_Layering_Mode="Reflectivity", Reflectivity=0.5))
        self.assertAlmostEqual(M.constant(r["inputs"]["Coat IOR"]), 1.5, places=6)
        # "Custom Curve": normal reflectance Top Coat Curve 0, grazing Top Coat Curve 90 (Blender's coat: F90 = weight)
        r = M.recipe(uber(Top_Coat_Weight=0.5, Top_Coat_Layering_Mode="Custom Curve", Top_Coat_Curve_0=0.02,
                          Top_Coat_Curve_90=0.5))
        self.assertAlmostEqual(M.constant(r["inputs"]["Coat Weight"]), 0.25)
        self.assertAlmostEqual(M.constant(r["inputs"]["Coat IOR"]), M.ior_from_f0(0.04))
        close(self, M.constant(r["inputs"]["Base Color"]), [0.5 * (1 - 0.25 * M.LAYER_DARKENING)] * 3)

    def test_emission(self):
        # plan item 19.2: Iray's units, measured (dbb_format.lights); Emission Temperature (default 6500 K) tints
        t6500 = lights.temperature_rgb(6500.0)
        r = M.recipe(uber(Emission_Color=(1.0, 0.5, 0.0), Luminance=3000.0, Luminance_Units="cd/m^2"))
        close(self, M.constant(r["inputs"]["Emission Color"]), [1.0 * t6500[0], 0.5 * t6500[1], 0.0])
        self.assertAlmostEqual(M.constant(r["inputs"]["Emission Strength"]), 3000.0 * lights.EMISSION_CD)
        self.assertNotIn("emission_per_area", r)
        self.assertNotIn("Emission Color", M.recipe(uber())["inputs"])
        # Daz's labels, as an Iray Uber material in a package has them (plan item 19.2's acceptance run)
        r = M.recipe(uber(Emission_Color=(1.0, 1.0, 1.0), Luminance=2.0, Luminance_Units="kcd/m^2",
                          **{"Emission Temperature (K)": 2700.0}))
        close(self, M.constant(r["inputs"]["Emission Color"]), lights.temperature_rgb(2700.0))
        self.assertAlmostEqual(M.constant(r["inputs"]["Emission Strength"]), 2000.0 * lights.EMISSION_CD)
        r = M.recipe(uber(Emission_Color=(1.0, 1.0, 1.0), Luminance=100.0, Luminance_Units="W",
                          **{"Luminous Efficacy (lm/W)": 30.0, "Emission Temperature (K)": 0.0}))
        self.assertEqual(r["inputs"]["Emission Color"], Value((1.0, 1.0, 1.0)))
        self.assertTrue(r["emission_per_area"])  # lm and W: the importer divides by the surface's area
        self.assertAlmostEqual(M.constant(r["inputs"]["Emission Strength"]), 3000.0 * lights.EMISSION_CD)

    def test_bump_and_tiling(self):
        r = M.recipe(uber(Base_Bump=(5.0, "C:/t/h.jpg"), Horizontal_Tiles=2.0, Vertical_Tiles=3.0,
                          Horizontal_Offset=0.5, Vertical_Offset=0.25))
        self.assertEqual(r["bump"]["image"], "C:/t/h.jpg")
        self.assertAlmostEqual(r["bump"]["pixels"], 5.0 * M.BUMP_PIXELS)  # the importer measures the pixel size
        self.assertEqual(r["uv"]["tiles"], (2.0, 3.0))
        self.assertEqual(r["uv"]["offset"], (0.5, 0.25))


class PBRSkinTest(unittest.TestCase):
    def skin(self, **overrides):
        props = dict(
            Diffuse_Enable=True, Base_Color=((1.0, 1.0, 1.0), "C:/t/d.jpg"), Translucency_Enable=True,
            Translucency_Weight=0.8, Translucency_Color=((1.0, 1.0, 1.0), "C:/t/t.jpg"), Transmission_Enable=True,
            Transmitted_Color=(0.95, 0.2, 0.1), Transmitted_Measurement_Distance=0.1, SSS_Enable=True,
            Scattering_Measurement_Distance=0.015, Dual_Lobe_Specular_Enable=True, Dual_Lobe_Specular_Weight=1.0,
            Dual_Lobe_Specular_Reflectivity=0.5, Dual_Lobe_Specular_Roughness_Mult=1.0,
            Specular_Lobe_1_Roughness=0.6, Specular_Lobe_2_Roughness_Mult=0.4, Dual_Lobe_Specular_Ratio=0.15,
            Top_Coat_Enable=False, Top_Coat_Weight=1.0, Metallicity_Enable=False, Metallicity=1.0,
            Makeup_Enable=False, Makeup_Weight=1.0, Bump_Enable=True, Normal_Map=(1.0, "C:/t/n.jpg"),
        )
        props.update(overrides)
        return mat("PBRSkin", "Surface", **props)

    def test_skin(self):
        r = M.recipe(self.skin())
        self.assertEqual(M.describe(r), "pbrskin/skin")
        i = r["inputs"]
        # pbr_skin.mdl: scattering -ln(SSS Color) / distance (default SSS Color 0.95, 0.45, 0.55)
        sa = tuple(-math.log(c) / 0.1 for c in (0.95, 0.2, 0.1))
        ss = tuple(-math.log(c) / 0.015 for c in (0.95, 0.45, 0.55))
        k = M.interior_reflectance((sa, ss))
        maps = {"C:/t/d.jpg": (0.7, 0.5, 0.4), "C:/t/t.jpg": (0.9, 0.6, 0.5)}
        # the dual lobe (weight 1, no occlusion) darkens what it covers: once the reflected light, VOLUME_PASSES_PBRSKIN
        # times the volume's
        close(self, ev(i["Base Color"], maps),
              skin_brightness((0.7, 0.5, 0.4), 0.8, (0.9, 0.6, 0.5), k,
                              dark=(1 - M.LAYER_DARKENING_PBRSKIN,
                                    1 - M.LAYER_DARKENING_PBRSKIN * M.VOLUME_PASSES_PBRSKIN)))
        self.assertEqual(i["Subsurface Weight"], Value(0.8))
        self.assertAlmostEqual(M.constant(i["Specular IOR Level"]), 0.5)
        # two lobes: Specular Lobe 1 Roughness 0.6 on the surface, lobe 2 (0.6 x 0.4) with the ratio's share
        self.assertAlmostEqual(M.constant(i["Roughness"]), 0.6)
        second = r["specular"]["second"]
        self.assertAlmostEqual(M.constant(second["roughness"]), 0.24)
        self.assertAlmostEqual(M.constant(second["share"]), 0.15)
        lengths = [0.01 / (a + s) for a, s in zip(sa, ss)]
        self.assertAlmostEqual(M.constant(i["Subsurface Scale"]), max(lengths))
        self.assertAlmostEqual(M.constant(i["Subsurface Radius"])[1], lengths[1] / max(lengths))
        self.assertEqual(i["Metallic"], Value(0.0))  # Metallicity Enable off
        self.assertNotIn("Coat Weight", i)  # Top Coat Enable off
        self.assertEqual(r["normal"]["image"], "C:/t/n.jpg")

    def test_enable_flags_gate_features(self):
        r = M.recipe(self.skin(Translucency_Enable=False, Dual_Lobe_Specular_Enable=False, Top_Coat_Enable=True,
                               Top_Coat_Reflectivity=0.5, Metallicity_Enable=True, Diffuse_Enable=False))
        i = r["inputs"]
        self.assertEqual(M.describe(r), "pbrskin/opaque")
        self.assertEqual(i["Base Color"], Value((0.0, 0.0, 0.0)))
        self.assertEqual(i["Specular IOR Level"], Value(0.0))
        self.assertEqual(i["Metallic"], Value(1.0))
        self.assertAlmostEqual(M.constant(i["Coat IOR"]), 1.5, places=6)

    def test_specular_occlusion(self):
        # pbr_skin.mdl: occlusion takes the layer's normal reflectance to Facing x 0.08 x reflectivity and its grazing
        # reflectance to Grazing: a Principled BSDF at level reflectivity x Facing / Grazing, mixed in by weight x
        # Grazing; the layer's darkening scales with its F90
        r = M.recipe(self.skin(Specular_Occlusion_Enable=True, Specular_Occusion_Facing=0.6,
                               Specular_Occlusion_Grazing=0.1))
        self.assertEqual({k: round(M.constant(r["specular"][k]), 6) for k in ("weight", "level")},
                         {"weight": 0.1, "level": 3.0})
        self.assertEqual(r["inputs"]["Specular IOR Level"], Value(0.0))
        # with an "_SO" map (Genesis 9) the occlusion follows it per pixel
        r = M.recipe(self.skin(Specular_Occlusion_Enable=True, Specular_Occusion_Facing=0.6,
                               Specular_Occlusion_Grazing=0.1, Ambient_Occlusion_Weight=(1.0, "C:/t/so.jpg")))
        s = r["specular"]
        for so, weight, level in ((0.0, 1.0, 0.5), (1.0, 0.1, 3.0), (0.5, 0.55, 0.5 * 0.8 / 0.55)):
            self.assertAlmostEqual(ev(s["weight"], {"C:/t/so.jpg": so})[0], weight)
            self.assertAlmostEqual(ev(s["level"], {"C:/t/so.jpg": so})[0], level)
        # occlusion off (PBRSkin's default) or the property missing: no occlusion
        r = M.recipe(self.skin(Specular_Occlusion_Enable=False, Specular_Occusion_Facing=0.6, Dual_Lobe_Specular_Ratio=0.0))
        self.assertIsNone(r["specular"])
        self.assertAlmostEqual(M.constant(r["inputs"]["Specular IOR Level"]), 0.5)

    def test_detail_normal_map(self):
        # Genesis 9: Normal Map without an image, Detail Normal Map with one
        r = M.recipe(self.skin(Normal_Map=1.0, Detail_Enable=True, Detail_Weight=1.0,
                               Detail_Normal_Map=(1.0, "C:/t/dn.jpg")))
        self.assertEqual(r["normal"], {"image": "C:/t/dn.jpg", "strength": 1.0})
        r = M.recipe(self.skin(Detail_Enable=True, Detail_Weight=0.5, Detail_Normal_Map=(1.0, "C:/t/dn.jpg")))
        self.assertEqual(r["normal"], {"image": "C:/t/n.jpg", "strength": 1.0,
                                       "detail": {"image": "C:/t/dn.jpg", "strength": 0.5}})
        r = M.recipe(self.skin(Detail_Enable=False, Detail_Weight=1.0, Detail_Normal_Map=(1.0, "C:/t/dn.jpg")))
        self.assertEqual(r["normal"], {"image": "C:/t/n.jpg", "strength": 1.0})

    def test_makeup(self):
        r = M.recipe(self.skin(Translucency_Enable=False, Makeup_Enable=True, Makeup_Weight=(1.0, "C:/t/mw.png"),
                               Makeup_Base_Color=(0.6, 0.1, 0.1)))
        self.assertEqual(r["inputs"]["Base Color"],
                         Product([Mix(Texture("C:/t/mw.png", True), Texture("C:/t/d.jpg", False), Value((0.6, 0.1, 0.1))),
                                  Value(1 - M.LAYER_DARKENING_PBRSKIN)]))


class NameIndependenceTest(unittest.TestCase):
    """Plan item 5: renamed surfaces convert the same way (the recipe never looks at the name)."""

    def test_renamed_materials_give_the_same_recipe(self):
        samples = [
            uber("EyeMoisture Left", Refraction_Weight=1.0),
            uber("Eyelashes Upper", Cutout_Opacity=(1.0, "C:/t/c.jpg")),
            uber("Skin", Thin_Walled=False, Translucency_Weight=0.5),
            PBRSkinTest().skin(),
        ]
        for m in samples:
            renamed = copy.deepcopy(m)
            renamed["name"] = "Renamed 01"
            a, b = M.recipe(m), M.recipe(renamed)
            self.assertEqual(M.describe(a), M.describe(b))
            self.assertEqual(repr(a), repr(b), m["name"])


class GenericTest(unittest.TestCase):
    def test_other_shaders_keep_the_basic_channels(self):
        r = M.recipe(mat("DAZ Studio Default", Diffuse_Color=((1, 1, 1), "C:/t/d.jpg"), Glossiness=0.25,
                         Opacity_Strength=(1.0, "C:/t/o.jpg")))
        self.assertEqual(M.describe(r), "generic/cutout")
        i = r["inputs"]
        self.assertEqual(i["Base Color"], Texture("C:/t/d.jpg", False))
        self.assertAlmostEqual(M.constant(i["Roughness"]), 0.75)
        self.assertEqual(i["Alpha"], Texture("C:/t/o.jpg", True))

    def test_empty_material(self):
        r = M.recipe({"name": "x", "shader": "Iray Uber", "properties": {}})
        self.assertEqual(M.describe(r), "uber/opaque")
        self.assertIn("Base Color", r["inputs"])


class HairTest(unittest.TestCase):
    """Blended Dual Lobe Hair, with the labels of a G9 hair (values made up)."""

    PROPS = dict(
        Hair_Root_Color=(0.2, 0.1, 0.05), Hair_Tip_Color=(0.6, 0.4, 0.2), Hair_Root_Highlight=(0.5, 0.5, 0.5),
        Hair_Tip_Highlight=(0.9, 0.9, 0.9), Root_Transmission_Color=(0.3, 0.2, 0.1),
        Tip_Transmission_Color=(0.7, 0.5, 0.3), Root_To_Tip_Bias=0.5, Root_to_Tip_Gain=0.5, Glossy_Layer_Weight=0.8,
        Base_Roughness=0.4, Highlight_Weight=0.25, Highlight_Roughness=0.2, Roughness_Squared=True,
        Cutout_Opacity=(1.0, "C:/t/hair_alpha.png"), Bump=0.0, UV_Set="Default UVs",
    )

    def test_bias_and_gain(self):
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):  # 0.5 / 0.5 is the identity
            self.assertAlmostEqual(M.bias_and_gain(t, 0.5, 0.5), t, places=6)
        self.assertGreater(M.bias_and_gain(0.5, 0.8, 0.5), 0.5)  # bias above 0.5 moves the tip colour rootwards
        self.assertAlmostEqual(M.root_to_tip_mean(0.5, 0.5), 0.5, places=6)
        self.assertLess(M.root_to_tip_mean(0.2, 0.5), 0.5)
        self.assertGreater(M.root_to_tip_mean(0.8, 0.5), 0.5)

    def test_layers_and_cutout(self):
        r = M.recipe(mat("Blended Dual Lobe Hair", **self.PROPS))
        self.assertEqual(M.describe(r), "hair/hair_card")
        self.assertTrue(r["transparent"])
        self.assertEqual(r["inputs"]["Alpha"], Texture("C:/t/hair_alpha.png", True))
        h = r["hair"]
        for key, want in (("glossy_color", (0.4, 0.25, 0.125)), ("highlight_color", (0.7, 0.7, 0.7)),
                          ("base_color", (0.5, 0.35, 0.2))):
            for a, b in zip(M.constant(h[key]), want):
                self.assertAlmostEqual(a, b, places=4, msg=key)
        self.assertEqual((M.constant(h["glossy_weight"]), M.constant(h["highlight_weight"])), (0.8, 0.25))
        self.assertEqual((M.constant(h["glossy_roughness"]), M.constant(h["highlight_roughness"])), (0.4, 0.2))
        self.assertEqual(r["inputs"]["Base Color"], h["glossy_color"])

    def test_unsquared_roughness_and_single_colours(self):
        props = {k: v for k, v in self.PROPS.items() if not k.startswith(("Hair_", "Root_T", "Tip_T"))}
        props.update(Roughness_Squared=False, Hair_Color=(0.1, 0.1, 0.1), Viewport_Color=(0.2, 0.2, 0.2))
        h = M.recipe(mat("Dual Lobe Hair", **props))["hair"]
        self.assertAlmostEqual(M.constant(h["glossy_roughness"]), math.sqrt(0.4))
        self.assertEqual(M.constant(h["glossy_color"]), (0.1, 0.1, 0.1))
        self.assertEqual(M.constant(h["base_color"]), (0.2, 0.2, 0.2))


class ChannelTest(unittest.TestCase):
    def test_folding_and_helpers(self):
        t = Texture("C:/t/a.jpg", True)
        self.assertEqual(M.constant(Mix(Value(0.5), Value(0.0), Value(1.0))), 0.5)
        self.assertIsNone(M.constant(Product([Value(0.5), t])))
        self.assertEqual(M.textures(Mix(t, Value(1.0), OneMinus(t))), [t, t])
        self.assertEqual(M.nominal(Product([Value(0.5), t])), 0.5)
        self.assertEqual(M.constant(Sum([Value(0.25), Value((0.5, 0.25, 0.0))])), (0.75, 0.5, 0.25))
        self.assertEqual(M.textures(Sum([t, Product([Value(2.0), t])])), [t, t])
        self.assertEqual(M.nominal(Sum([t, Value(0.5)])), 1.5)
        c = Texture("C:/t/c.jpg", False)
        self.assertEqual(M.constant(M._mono(Value((0.2, 0.4, 0.9)), "max")), 0.9)
        self.assertAlmostEqual(M.constant(M._mono(Value((0.2, 0.4, 0.9)), "average")), 0.5)
        self.assertEqual(M._mono(c, "max"), M.Mono(c, "max"))
        self.assertEqual(M.constant(M._quotient(Value((0.2, 0.4)), Value(0.0))), (0.2 / M.QUOTIENT_FLOOR,
                                                                                    0.4 / M.QUOTIENT_FLOOR))
        self.assertEqual(M._quotient(c, Value(0.5)), Product([c, Value(2.0)]))
        q = M._quotient(c, M._mono(c, "max"))
        self.assertEqual(M.textures(q), [c, c])
        self.assertIsNone(M.constant(q))


if __name__ == "__main__":
    unittest.main()
