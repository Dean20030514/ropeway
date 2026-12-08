# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Daz material -> Principled recipe (src/dbb_format/material.py). Property sets are written here by hand."""

import copy
import math
import unittest

import _support  # noqa: F401  (puts src/ on sys.path)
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
        self.assertEqual(i["Base Color"], Texture("C:/t/base.jpg", False))
        self.assertEqual(i["Metallic"], Texture("C:/t/metal.jpg", True))
        self.assertEqual(i["Specular IOR Level"],
                         Product([Texture("C:/t/spec.jpg", True), Value(0.8), Texture("C:/t/rough.jpg", True)]))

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
        # reflected part (1 - tw) * Base, plus what comes back out of the volume: (1 - w_d)^2 * K * T^2
        sa = tuple(-math.log(c) / 1.5 for c in (0.8, 0.4, 0.2))
        ss = (2.0, 2.0, 2.0)  # SSS Amount 1 over 0.5 cm
        k = M.interior_reflectance((sa, ss))
        sss = Texture("C:/t/sss.jpg", False)
        expected = Sum([Product([OneMinus(tw), Texture("C:/t/d.jpg", False)]),
                        Product([Value(tuple(0.6 ** 2 * x for x in k)), sss, sss])])
        self.assertEqual(i["Base Color"], expected)
        # subsurface size: the reduced mean free path 1 / (sigma_a + sigma_s'), cm -> m
        lengths = [0.01 / (a + s) for a, s in zip(sa, ss)]
        self.assertAlmostEqual(M.constant(i["Subsurface Scale"]), max(lengths))
        for got, want in zip(M.constant(i["Subsurface Radius"]), lengths):
            self.assertAlmostEqual(got, want / max(lengths))
        self.assertAlmostEqual(M.constant(i["Specular IOR Level"]), 0.6)
        self.assertAlmostEqual(M.constant(i["Roughness"]), 0.6 + (0.3 - 0.6) * 0.25)
        self.assertNotIn("Thin Wall", i)

    def test_skin_scale_is_the_mean_free_path(self):
        # Genevieve 7's face (Genesis 3): before, the larger measurement distance (10 cm) gave a 5 cm subsurface
        # scale, and light wandered into the eye sockets and mouth in Cycles (dark patches)
        r = M.recipe(uber(Thin_Walled=False, Translucency_Weight=0.5, Translucency_Color=(0.465, 0.03, 0.017),
                          Transmitted_Color=(0.47, 0.673, 0.673), Transmitted_Measurement_Distance=10.0,
                          SSS_Mode="Mono", SSS_Amount=2.0662, Scattering_Measurement_Distance=0.75,
                          SSS_Direction=-0.65, Base_Color_Effect="Scatter & Transmit"))
        sigma_t_green = -math.log(0.673) / 10.0 + 2.0662 / 0.75 * 1.65  # the least absorbed channel scatters farthest
        self.assertAlmostEqual(M.constant(r["inputs"]["Subsurface Scale"]), 0.01 / sigma_t_green)
        self.assertLess(M.constant(r["inputs"]["Subsurface Scale"]), 0.003)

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
            for g, m, b in zip(got, mixed, base):
                self.assertLess(g, 0.6 * m, effect)
                self.assertGreaterEqual(g, 0.15 * b, effect)  # never below the reflected part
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
        a = 0.9
        s = math.sqrt(3 * (1 - a))
        self.assertAlmostEqual(k[2], 0.5 * a * (1 + math.exp(-4 / 3 * s)) * math.exp(-s))
        ks = [M.interior_reflectance(((x,) * 3, (10.0,) * 3))[0] for x in (0.1, 1.0, 10.0, 100.0)]
        self.assertEqual(ks, sorted(ks, reverse=True))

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

    def test_emission(self):
        r = M.recipe(uber(Emission_Color=(1.0, 0.5, 0.0), Luminance=3000.0, Luminance_Units="cd/m^2"))
        self.assertEqual(r["inputs"]["Emission Color"], Value((1.0, 0.5, 0.0)))
        self.assertAlmostEqual(M.constant(r["inputs"]["Emission Strength"]), 2.0)
        self.assertNotIn("Emission Color", M.recipe(uber())["inputs"])

    def test_bump_and_tiling(self):
        r = M.recipe(uber(Base_Bump=(5.0, "C:/t/h.jpg"), Horizontal_Tiles=2.0, Vertical_Tiles=3.0,
                          Horizontal_Offset=0.5, Vertical_Offset=0.25))
        self.assertEqual(r["bump"]["image"], "C:/t/h.jpg")
        self.assertAlmostEqual(r["bump"]["distance"], 0.005)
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
        t = Texture("C:/t/t.jpg", False)
        self.assertEqual(i["Base Color"], Sum([Product([Value(1.0 - 0.8), Texture("C:/t/d.jpg", False)]),
                                               Product([Value(tuple(0.8 ** 2 * x for x in k)), t, t])]))
        self.assertEqual(i["Subsurface Weight"], Value(0.8))
        lengths = [0.01 / (a + s) for a, s in zip(sa, ss)]
        self.assertAlmostEqual(M.constant(i["Subsurface Scale"]), max(lengths))
        self.assertAlmostEqual(M.constant(i["Subsurface Radius"])[1], lengths[1] / max(lengths))
        r1, r2 = 0.6, 0.6 * 0.4
        self.assertAlmostEqual(M.constant(i["Roughness"]), r1 + (r2 - r1) * 0.15)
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

    def test_makeup(self):
        r = M.recipe(self.skin(Translucency_Enable=False, Makeup_Enable=True, Makeup_Weight=(1.0, "C:/t/mw.png"),
                               Makeup_Base_Color=(0.6, 0.1, 0.1)))
        self.assertEqual(r["inputs"]["Base Color"],
                         Mix(Texture("C:/t/mw.png", True), Texture("C:/t/d.jpg", False), Value((0.6, 0.1, 0.1))))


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


if __name__ == "__main__":
    unittest.main()
