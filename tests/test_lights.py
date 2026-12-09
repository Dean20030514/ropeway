# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2: src/dbb_format/lights.py against what Iray rendered (tests/daz/light_compare.dsa, DS 6.26, runs
20261209-051337 and -052318; tests/daz/light_fit.py) and what Cycles renders (tests/blender/light_units.py)."""

import math
import unittest

import _support  # noqa: F401  (puts src/ on the path)
from dbb_format import lights, synth

# Iray's light temperature colours (luminance 1), and Cycles' light temperature_color (5.2 and 5.3 alike)
IRAY_TEMPERATURE = {2700: [1.926, 0.806, 0.191], 4000: [1.415, 0.924, 0.531], 6500: [1.048, 0.982, 1.036],
                    9000: [0.903, 0.994, 1.343]}
BLENDER_TEMPERATURE = {2700: [1.935, 0.8035, 0.1917], 4000: [1.414, 0.924, 0.534], 6500: [1.0426, 0.984, 1.035],
                       9000: [0.904, 0.994, 1.343]}

# where a camera at the dome's centre looking along a world axis saw the test map ((u, v) of the colour at the image
# centre): dome settings -> [(view direction, u, v)]
DOME_VIEWS = {
    (0.0, (30.0, 60.0, 0.0)): [((1, 0, 0), 0.667, 0.5), ((0, 1, 0), 0.417, 0.168), ((0, 0, 1), 0.917, 0.333),
                               ((-1, 0, 0), 0.167, 0.5), ((0, -1, 0), 0.917, 0.832), ((0, 0, -1), 0.417, 0.665)],
    (0.0, (0.0, 0.0, 40.0)): [((1, 0, 0), 0.5, 0.724), ((0, 1, 0), 0.5, 0.223), ((0, 0, 1), 0.75, 0.5),
                              ((-1, 0, 0), 0.001, 0.276), ((0, -1, 0), 0.001, 0.776), ((0, 0, -1), 0.25, 0.5)],
    (0.0, (30.0, 60.0, 40.0)): [((1, 0, 0), 0.73, 0.687), ((0, 1, 0), 0.581, 0.268), ((0, 0, 1), 0.917, 0.333),
                                ((-1, 0, 0), 0.23, 0.311), ((0, -1, 0), 0.082, 0.73), ((0, 0, -1), 0.416, 0.666)],
    (90.0, (0.0, 0.0, 0.0)): [((1, 0, 0), 0.25, 0.5), ((0, 0, 1), 0.5, 0.5), ((-1, 0, 0), 0.75, 0.5),
                              ((0, 0, -1), 0.001, 0.5)],
    (90.0, (30.0, 0.0, 0.0)): [((1, 0, 0), 0.25, 0.665), ((0, 1, 0), 0.25, 0.168), ((0, 0, 1), 0.5, 0.5),
                               ((-1, 0, 0), 0.75, 0.333), ((0, -1, 0), 0.75, 0.832), ((0, 0, -1), 0.001, 0.5)],
}


def map_direction(u, v):
    """The Daz-space direction of an equirectangular map's (u, v) (u 0.5 at +X, 0.25 at -Z; v 0 at +Y)."""
    phi, lat = 2.0 * math.pi * (u - 0.5), math.pi * (0.5 - v)
    return [math.cos(phi) * math.cos(lat), math.sin(lat), math.sin(phi) * math.cos(lat)]


def angle(a, b):
    d = sum(x * y for x, y in zip(a, b)) / math.sqrt(sum(x * x for x in a) * sum(y * y for y in b))
    return math.degrees(math.acos(max(-1.0, min(1.0, d))))


def euler_matrix(e):
    x, y, z = e
    rx = [[1, 0, 0], [0, math.cos(x), -math.sin(x)], [0, math.sin(x), math.cos(x)]]
    ry = [[math.cos(y), 0, math.sin(y)], [0, 1, 0], [-math.sin(y), 0, math.cos(y)]]
    rz = [[math.cos(z), -math.sin(z), 0], [math.sin(z), math.cos(z), 0], [0, 0, 1]]
    return lights._mul(lights._mul(rz, ry), rx)


def light(**kw):
    rec = synth.light("L", synth.look_at([0.0, 100.0, 0.0], [0.0, 0.0, 1.0]))
    rec.update(kw)
    if rec["kind"] != "spot":
        rec.pop("spread_angle", None)
        rec.pop("beam_exponent", None)
    return rec


class LightTest(unittest.TestCase):
    def test_temperature_matches_iray_and_blender(self):
        for kelvin in IRAY_TEMPERATURE:
            rgb = lights.temperature_rgb(kelvin)
            self.assertAlmostEqual(lights.luminance(rgb), 1.0, places=9)
            for got, iray, blender in zip(rgb, IRAY_TEMPERATURE[kelvin], BLENDER_TEMPERATURE[kelvin]):
                self.assertLess(abs(got / iray - 1.0), 0.01, kelvin)
                self.assertLess(abs(got / blender - 1.0), 0.012, kelvin)

    def test_colour_tints_but_never_dims(self):
        # measured: Color 0.5 grey lit the plane as white does (photometric and not), a tint only changed the hue
        for photometric in (True, False):
            grey = lights.light_rgb(light(color=[0.5, 0.5, 0.5], photometric=photometric))
            self.assertAlmostEqual(lights.luminance(grey), 1.0, places=9)
            self.assertEqual(lights.blender_light(light(color=[0.5, 0.5, 0.5], photometric=photometric))["energy"],
                             lights.blender_light(light(photometric=photometric))["energy"])
        plain = lights.light_rgb(light(photometric=False, temperature=2700.0))
        self.assertEqual([round(c, 9) for c in plain], [1.0, 1.0, 1.0])  # no temperature without photometric mode

    def test_energies_against_iray(self):
        # Blender power each light needs, from the plane under Iray (light_fit.py): point watts per lumen 2.0209e-4,
        # rectangle/disc/sphere 5.03-5.09e-5, distant 5.063e-5 per lux; not photometric (Intensity 1): point 0.63
        # and sphere 0.6297 for Scale 1000, rectangle 60x20 0.1685, distant 5.04e-5 for Scale 1; spot 60/4 centre
        # 18.1 times the point light of the same flux
        cases = [
            (light(flux=1500.0), 2.0209e-4 * 1500.0, 0.01),
            (light(flux=6000.0, shape="sphere", height=30.0, width=30.0), 5.0e-5 * 6000.0, 0.02),
            (light(flux=1500.0, shape="rectangle", width=60.0, height=20.0), 5.06e-5 * 1500.0, 0.01),
            (light(flux=1500.0, shape="disc", width=40.0, height=10.0), 5.06e-5 * 1500.0, 0.01),
            (light(kind="distant", flux=1500.0, scale=1.0), 5.063e-5 * 1500.0, 0.005),
            (light(photometric=False, scale=1000.0), 0.63, 0.015),
            (light(photometric=False, scale=1000.0, shape="sphere", height=30.0), 0.6297, 0.015),
            (light(photometric=False, scale=1000.0, shape="rectangle", width=60.0, height=20.0), 0.1685, 0.02),
            (light(photometric=False, kind="distant", intensity_scale=1.0), 5.04e-5, 0.01),
        ]
        for rec, want, tol in cases:
            with self.subTest(kind=rec["kind"], shape=rec["shape"], photometric=rec["photometric"]):
                got = lights.blender_light(rec)["energy"]
                self.assertLess(abs(got / want - 1.0), tol, (got, want))
        spot = lights.blender_light(light(kind="spot", flux=1500.0, spread_angle=60.0, beam_exponent=4.0,
                                          intensity_scale=1.0))
        point = lights.blender_light(light(flux=1500.0))
        self.assertLess(abs(spot["energy"] / point["energy"] / 18.66 - 1.0), 0.01)  # 18.1 with a 2x2 px patch
        self.assertAlmostEqual(math.degrees(spot["spot_size"]), 60.0, places=6)

    def test_ies_against_iray(self):
        # plan item 19.2's IES shots (run 20261209-061852-Light): a flat 100 cd profile on a 1500 lm point light
        # lights the plane 0.2508 times as much as the light without it (Iray scales a profile to the flux of a
        # physical source; the plain photometric point light is 4 times that); not photometric, the flat profile
        # changes nothing. Cycles turns a file's candela into 4 pi / 177.83 W (intern/cycles/util/ies.cpp), and the
        # shader's factor multiplies the light's own power.
        flat = ("IESNA:LM-63-2002\nTILT=NONE\n1 -1 1 3 1 1 2 0 0 0\n1 1 100\n0 90 180\n0\n"
                "100 100 100\n")
        self.assertAlmostEqual(lights.ies_flux(flat), 400.0 * math.pi, places=6)
        # horizontal angles weighted by their spacing: 0 and 90 (a quadrant) at 100 and 300 cd, 30 between at 200
        uneven = ("IESNA:LM-63-2002\nTILT=NONE\n1 -1 1 3 3 1 2 0 0 0\n1 1 100\n0 90 180\n0 30 90\n"
                  "100 100 100\n200 200 200\n300 300 300\n")
        mean = (100.0 * 15.0 + 200.0 * 45.0 + 300.0 * 30.0) / 90.0
        self.assertAlmostEqual(lights.ies_flux(uneven), 4.0 * math.pi * mean, places=6)
        self.assertIsNone(lights.ies_flux(flat.replace("1 -1 1 3 1 1 2", "1 -1 1 3 1 2 2")))  # type B
        cycles = 4.0 * math.pi / 177.83
        for rec, want in ((light(flux=1500.0), 0.2508), (light(flux=6000.0), 0.2508),
                          (light(photometric=False, scale=1000.0), 1.0)):
            with self.subTest(photometric=rec["photometric"], flux=rec.get("flux")):
                got = 100.0 * cycles * lights.ies_scale(flat, rec)
                self.assertLess(abs(got / want - 1.0), 0.01, (got, want))

    def test_spot_profile_against_iray(self):
        # Iray's spot (plane under the light, normalized to the axis): (spread, exponent) -> {degrees: value}
        measured = {(60.0, 4.0): {9: 0.671, 12: 0.491, 15: 0.330, 21: 0.061, 24: 0.020, 27: 0.001, 30: 0.0},
                    (60.0, 1.0): {9: 0.915, 15: 0.756, 21: 0.500, 24: 0.377, 27: 0.181, 30: 0.004},
                    (60.0, 20.0): {9: 0.141, 12: 0.031},
                    (120.0, 4.0): {9: 0.910, 15: 0.775, 21: 0.570, 27: 0.378, 33: 0.226, 39: 0.096, 45: 0.028},
                    (30.0, 4.0): {12: 0.019}}
        for (spread, e), points in measured.items():
            rec = light(kind="spot", spread_angle=spread, beam_exponent=e)
            for deg, want in points.items():
                with self.subTest(spread=spread, exponent=e, angle=deg):
                    self.assertLess(abs(lights.spot_profile(rec, deg) - want), 0.035)

    def test_plain_spot_ignores_beam_exponent(self):
        # Iray (run 20261209-071125-Light): a non-photometric spot's centre and profile are the same for exponents 1,
        # 4 and 20 at spreads 30-120 degrees; Cycles matched them all with exponent 4 (centre 1.003-1.013)
        def plain(e):
            return light(kind="spot", photometric=False, intensity_scale=1.0, spread_angle=90.0, beam_exponent=e)
        for e in (1.0, 20.0):
            with self.subTest(exponent=e):
                self.assertEqual(lights.blender_light(plain(e))["beam_exponent"], 4.0)
                self.assertEqual(lights.blender_light(plain(e))["energy"], lights.blender_light(plain(4.0))["energy"])
                self.assertEqual(lights.spot_profile(plain(e), 20.0), lights.spot_profile(plain(4.0), 20.0))
        photometric = light(kind="spot", spread_angle=90.0, beam_exponent=20.0)
        self.assertEqual(lights.blender_light(photometric)["beam_exponent"], 20.0)

    def test_plain_spot_ignores_scale_and_shape(self):
        # Iray (acceptance run 20261209-074450-Light): Intensity Scale 2 lit the plane as 1 did (Cycles twice as
        # bright, the profile alike), a rectangle spot rendered pixel for pixel as the point spot
        def plain(**kw):
            rec = {"kind": "spot", "photometric": False, "intensity": 1.0, "intensity_scale": 1.0, "spread_angle": 60.0}
            rec.update(kw)
            return light(**rec)
        base = lights.blender_light(plain())
        for kw in ({"intensity_scale": 2.0}, {"shape": "rectangle", "width": 60.0, "height": 20.0},
                   {"shape": "disc", "width": 40.0, "height": 40.0}, {"shape": "sphere", "width": 30.0, "height": 30.0}):
            with self.subTest(**kw):
                b = lights.blender_light(plain(**kw))
                self.assertEqual((b["type"], b["energy"], b.get("radius"), b["spot_area"]),
                                 (base["type"], base["energy"], base["radius"], False))
        self.assertEqual(base["type"], "SPOT")
        self.assertAlmostEqual(lights.blender_light(plain(intensity=0.5))["energy"], base["energy"] / 2.0)

    def test_spot_with_a_shape_is_an_area_light(self):
        # every point of Iray's rectangle or disc spot shines as the spot does (run 20261209-071125-Light: an area
        # light with the spot's profile over cos t, centre 1.000-1.005, profile within 5%); a sphere or cylinder spot
        # as a rectangle at a fitted share of the power (within 4% at 60 degrees, exponent 4, 100 cm)
        spot = {"kind": "spot", "flux": 1500.0, "spread_angle": 60.0, "beam_exponent": 4.0}
        point = lights.blender_light(light(**spot))
        self.assertEqual((point["type"], point["radius"]), ("SPOT", 0.0))
        for shape, w, h, area, size, power in (("rectangle", 60.0, 20.0, "RECTANGLE", (0.6, 0.2), 1.0),
                                               ("disc", 40.0, 40.0, "DISK", (0.4, 0.4), 1.0),
                                               ("sphere", 30.0, 30.0, "RECTANGLE", (0.3, 0.3), 0.93),
                                               ("cylinder", 20.0, 60.0, "RECTANGLE", (0.2, 0.6), 0.87)):
            with self.subTest(shape=shape):
                b = lights.blender_light(light(shape=shape, width=w, height=h, **spot))
                self.assertEqual((b["type"], b["shape"], b["spot_area"]), ("AREA", area, True))
                self.assertAlmostEqual(b["size"], size[0])
                self.assertAlmostEqual(b["size_y"], size[1])
                self.assertEqual((b["spot_cos"], b["beam_exponent"]), (point["spot_cos"], 4.0))
                # on its axis an area light of power P shines P / pi, a spot light P / (4 pi)
                self.assertAlmostEqual(b["energy"] / math.pi / (point["energy"] / (4.0 * math.pi)), power)
                self.assertEqual(b["approximate"] is not None, power != 1.0)

    def test_cylinder_is_an_open_tube(self):
        # Iray's cylinder light (runs 20261209-071125 and -072751-Light): an open tube along the light's X, 2 x Width
        # long and Height across, its flux shining out of its side; Cycles' emitting tube within 1% at 50-400 cm,
        # 20x60 to 40x120 cm, lying and standing. Not photometric: a point light of that candela below it (within
        # 1.2%, whatever its size)
        b = lights.blender_light(light(flux=1500.0, shape="cylinder", width=20.0, height=60.0))
        self.assertEqual(b["type"], "TUBE")
        self.assertAlmostEqual(b["length"], 0.4)
        self.assertAlmostEqual(b["diameter"], 0.6)
        self.assertAlmostEqual(b["energy"], lights.LUX * 1500.0)
        self.assertIsNone(b["approximate"])
        plain = lights.blender_light(light(photometric=False, intensity_scale=1000.0, shape="cylinder", width=20.0,
                                           height=60.0))
        point = lights.blender_light(light(photometric=False, intensity_scale=1000.0))
        self.assertEqual((plain["type"], plain["radius"], plain["energy"]), ("POINT", 0.0, point["energy"]))

    def test_sky_against_iray(self):
        # Iray's sky and sun over Blender's, per channel, at the elevations measured (runs 20261209-071125, -072751,
        # -073438-Light); linear between them, held beyond
        sky, sun = lights.sky_ratios(39.93)
        self.assertEqual((sky, sun), ([2.607, 2.353, 2.428], [0.728, 0.817, 0.870]))
        sky, sun = lights.sky_ratios((39.93 + 44.96) / 2.0)
        self.assertAlmostEqual(sky[0], (2.607 + 2.500) / 2.0)
        self.assertAlmostEqual(sun[2], (0.870 + 0.876) / 2.0)
        self.assertEqual(lights.sky_ratios(-5.0), lights.sky_ratios(2.0))
        self.assertEqual(lights.sky_ratios(95.0), lights.sky_ratios(88.0))
        # the world for a SunSky record: the sun where it is, its disc's share scaled by SS Sun Disk Intensity
        rec = synth.sun_sky(time=43200.0)
        w = lights.sky_world(rec)
        self.assertAlmostEqual(math.degrees(w["elevation"]), 39.93, delta=0.05)
        self.assertEqual(w["strength"], lights.sky_strength(rec))
        half = lights.sky_world(dict(rec, sun_disk_intensity=0.5))
        self.assertEqual(half["sky_rgb"], w["sky_rgb"])
        self.assertEqual([2.0 * c for c in half["sun_rgb"]], w["sun_rgb"])
        rec.pop("sun_disk_intensity", None)  # a record without it (format 0.12 before it was added): 1
        self.assertEqual(lights.sky_world(rec)["sun_rgb"], w["sun_rgb"])

    def test_dome_directions(self):
        for (rotation, orientation), views in DOME_VIEWS.items():
            env = synth.environment(rotation=rotation, orientation=orientation)
            m = lights.dome_matrix(env)
            for view, u, v in views:
                with self.subTest(rotation=rotation, orientation=orientation, view=view):
                    got = [sum(m[i][k] * view[k] for k in range(3)) for i in range(3)]
                    self.assertLess(angle(got, map_direction(u, v)), 2.5)

    def test_dome_mapping_is_the_dome_matrix_in_blender_axes(self):
        env = synth.environment(rotation=75.0, orientation=(30.0, 60.0, 40.0))
        want = lights._mul(lights._mul(lights._C, lights.dome_matrix(env)), lights._CT)
        got = euler_matrix(lights.dome_mapping(env))
        for i in range(3):
            for j in range(3):
                self.assertAlmostEqual(got[i][j], want[i][j], places=9)
        self.assertEqual([round(a, 12) for a in lights.dome_mapping(synth.environment())], [0.0, 0.0, 0.0])

    def test_sky_rotation(self):
        # Blender's sky (Multiple and Single Scattering, 5.3): sun_rotation 0 puts the sun towards +Y, 90 degrees
        # towards +X (a sky probe: six 90-degree cameras found it at (0.0135, 0.8657, 0.5005) and (0.8657, -0.0135,
        # 0.5005) at elevation 30)
        self.assertAlmostEqual(lights.sky_rotation(0.0, 1.0), 0.0)
        self.assertAlmostEqual(lights.sky_rotation(1.0, 0.0), math.pi / 2)
        self.assertAlmostEqual(lights.sky_rotation(0.0135, 0.8657), math.radians(0.9), places=2)

    def test_sun_direction(self):
        # Iray's sun at Daz's defaults at 12:00 local time: its disc seen at this direction (a 12 mm camera looking up)
        sky = synth.sun_sky(time=43200.0)
        self.assertLess(angle(lights.sun_direction(sky), [0.4052, 0.6398, 0.653]), 1.0)
        node = [[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, -1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]  # -Z down
        self.assertLess(angle(lights.sun_direction(synth.sun_sky(sun_node=node)), [0.0, 1.0, 0.0]), 1e-6)

    def test_exposure_against_iray(self):
        # pixel per unit radiance, measured with the tone mapper's curve off (Burn Highlights 1, Crush Blacks 0)
        cases = [({}, 2.688), ({"film_iso": 200.0}, 5.395), ({"shutter_speed": 64.0}, 5.395),
                 ({"cm2_factor": 2.0}, 5.395), ({"f_stop": 4.0}, 10.785),
                 # off: written without gamma, 25/255 at radiance 0.4956e-5 (the plane at dome intensity 1e-5)
                 ({"enabled": False}, 25.0 / 255.0 / 0.4956e-5),
                 # Film ISO 0: the dome seen directly gives 0.4995 at cm^2 Factor 2.5e-5, at 1 s f/1 as at 1/128 s f/8
                 ({"film_iso": 0.0, "shutter_speed": 1.0, "f_stop": 1.0, "cm2_factor": 2.5e-5}, 19980.0 * 2.5e-5),
                 ({"film_iso": 0.0, "cm2_factor": 2.5e-5}, 19980.0 * 2.5e-5)]
        for change, want in cases:
            with self.subTest(change=change):
                tm = dict(synth.tone_mapping(), **change)
                self.assertLess(abs(lights.exposure_scale(tm) / want - 1.0), 0.01)
        self.assertAlmostEqual(lights.exposure(synth.tone_mapping()), math.log2(2.688), places=9)

    def test_emission_units(self):
        # radiance per Luminance value on a 0.04 m^2 plate: cd/m^2 1.5955e-5, kcd/m^2 1.5946e-2, cd/ft^2 1.720e-4,
        # cd/cm^2 0.15946, lm 3.97e-4, W 5.958e-3 (efficacy 15) and 1.188e-2 (30)
        area = 0.04
        cases = [("cd/m^2", 15.0, 1.5955e-5), ("kcd/m^2", 15.0, 1.5946e-2), ("cd/ft^2", 15.0, 1.720e-4),
                 ("cd/cm^2", 15.0, 0.15946), ("lm", 15.0, 3.97e-4), ("W", 15.0, 5.958e-3), ("W", 30.0, 1.188e-2)]
        for units, efficacy, want in cases:
            with self.subTest(units=units, efficacy=efficacy):
                strength, per_area = lights.emission_strength(units, 1.0, efficacy)
                self.assertLess(abs((strength / area if per_area else strength) / want - 1.0), 0.01)
        self.assertEqual(lights.emission_strength("nits", 1.0), (None, False))


if __name__ == "__main__":
    unittest.main()
