# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 19.2, Iray side: writes the job for tests/daz/light_compare.dsa and what it renders (generated here, no
Daz content): a grey plane (Daz's own Iray Uber preset, diffuse only), a small emitting plate, latitude-longitude maps
and an IES profile.

Every shot renders through one camera with a linear tone mapper (Film ISO 0) unless it measures the tone mapper:
- calib: the plane under the uniform dome (radiance 1), the unit the lights are measured in; calib-sky: the dome
  itself, seen directly;
- light shots: the plane lit by one light (point, spot, distant; the point light's Light Geometry rectangle, disc,
  sphere, cylinder; two-sided; facing up), photometric at two fluxes and two heights, not photometric, three colour
  temperatures, colours, Intensity, Intensity Scale, spot cones and beam exponents, an IES profile, a tilted distant
  light. How bright each comes out is not known beforehand: a shot renders at several cm^2 factors 30x apart
  (levels), and the analysis takes the brightest level that is not clipped;
- emission (expanded by the Daz side, one group per Luminance Units item): the plate seen face on;
- tone mapper: the calib shot under Daz's photographic tone mapper at several exposure values, ISOs, shutters and
  f-stops, and with tone mapping off (levels: the dome's intensity);
- dome: a camera at the origin looking along +-X, +-Y, +-Z at a map whose colour encodes where in the map it is
  (dirs.hdr), with Dome Rotation and Dome Orientation in some.

--accept: the acceptance job instead (plan item 19.2 acceptance 2, accept_shots()): each shot once, exposed for the
brightness dbb_format.lights predicts, and each exported as a package (the camera, the lights, the plate when it
emits, the environment and the tone mapper) for tests/blender/light_compare.py.

Run: python -I tests/daz/make_light_job.py work/light-job [--only <group>,<group>] [--followup | --accept]
then: pwsh -NoProfile -File tools\\daz_run.ps1 -Script tests\\daz\\light_compare.dsa -Instance Light
      -Job work\\light-job\\job.json -TimeoutSec 3600
Exit: 0 job written, 2 usage.
"""

import json
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "src"))
from dbb_format import lights as L  # noqa: E402
from dbb_format import synth  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from make_render_job import GREY, UBER, UBER_PLAIN, write_constant_hdr, write_obj  # noqa: E402

PLANE = 2000.0  # cm, the grey plane's side, at y = 0 facing +Y
PLATE = 20.0  # cm, the emitting plate's side, facing +Z
PLATE_AT = [5000.0, 100.0, 0.0]  # far from the plane
SIZE = 96  # px, square renders of the plane
EFFICACY = 683.0  # lm/W: only for the estimates that pick the levels
LEVELS = (100.0, 10.0, 1.0, 0.1, 0.01)  # cm^2 factor (or dome intensity) over the estimate
WIDE = LEVELS + (1e-3, 1e-4, 1e-5)  # when even the unit is a guess
EMISSION_LEVELS = (10.0, 1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5)
TM_LEVELS = (1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5, 1e-6)  # dome intensity
TARGET_PIXEL = 0.15
# pixel per dome radiance and cm^2 factor at Film ISO 0, whatever the shutter and f-stop (platform-facts.md "Lights and
# environment")
LINEAR_SCALE = 2.0e4
CAMERA = {"pos": [0.0, 150.0, 300.0], "target": [0.0, 0.0, 0.0], "focal": 50.0}
LINEAR_TM = {"Tone Mapping Enable": True, "Film ISO": 0.0, "Shutter Speed": 1.0, "Aperture": 1.0, "cm2 Factor": 1.0,
             "Burn Highlights": 1.0, "Crush Blacks": 0.0, "Saturation": 1.0, "Vignetting": 0.0, "Gamma": 2.2}
DAZ_TM = dict(LINEAR_TM, **{"Film ISO": 100.0, "Shutter Speed": 128.0, "Aperture": 8.0})  # Daz's defaults, linear
SCENE_ONLY = {"Environment Mode": "Scene Only"}
DOME_ONLY = {"Environment Mode": "Dome Only", "map": "uniform"}
# a light shines along its -Z; turned so that it points down (-Y), tilted from there towards -Z
DOWN = [-90.0, 0.0, 0.0]


def plane_radiance(irradiance_lux):
    """Dome units (W/(sr m^2) if Iray counts 683 lm/W) of the grey plane under that illuminance."""
    return GREY[0] * irradiance_lux / EFFICACY / math.pi


def estimate(kind, flux, height_cm, geometry="Point"):
    d = height_cm / 100.0
    if kind == "distant":
        return plane_radiance(flux)  # taken as lux
    if geometry in ("Rectangle", "Disc"):
        return plane_radiance(flux / math.pi / d / d)  # a Lambertian emitter's on-axis intensity
    return plane_radiance(flux / (4.0 * math.pi) / d / d)


def light(kind, props, height=100.0, tilt=0.0, up=False):
    """A light above the plane's centre shining down, tilt: degrees towards -Z; up: shining up instead.
    dir: where its -Z should point, for the Daz side's check of the rotation's sign."""
    t = math.radians(tilt)
    return {"class": {"point": "DzPointLight", "spot": "DzSpotLight", "distant": "DzDistantLight"}[kind],
            "pos": [0.0, height, 0.0], "rotate": [90.0, 0.0, 0.0] if up else [DOWN[0] + tilt, 0.0, 0.0],
            "dir": [0.0, 1.0, 0.0] if up else [0.0, -math.cos(t), -math.sin(t)], "props": props}


def plane_shot(name, level, tonemapper, environment, lights, size=SIZE):
    return {"name": f"{name}@{level}", "group": name, "level": level, "camera": CAMERA, "plane": True,
            "emitter": None, "environment": environment, "tonemapper": tonemapper, "lights": lights, "size": size}


def light_shots():
    out = []

    def add(name, est, lights, levels=LEVELS):
        for i, f in enumerate(levels):
            cm2 = TARGET_PIXEL / (est * LINEAR_SCALE) * f
            out.append(plane_shot(name, i, dict(LINEAR_TM, **{"cm2 Factor": cm2}), SCENE_ONLY, lights))

    photometric = {"Photometric Mode": True, "Intensity": 1.0, "Color": [1.0, 1.0, 1.0], "Temperature": 6500.0}

    def ph(**extra):
        return dict(photometric, **extra)
    for kind in ("point", "spot", "distant"):
        for flux in (1500.0, 6000.0):
            for height in ((100.0, 200.0) if kind != "distant" else (100.0,)):
                add(f"{kind}-{int(flux)}-{int(height)}", estimate(kind, flux, height),
                    [light(kind, ph(Flux=flux), height)])
    add("point-scale1", estimate("point", 1500.0, 100.0),
        [light("point", ph(Flux=1500.0, **{"Intensity Scale": 1.0}))])
    for geometry, dims in (("Rectangle", (60.0, 20.0)), ("Disc", (40.0, 40.0)), ("Sphere", (30.0, 30.0)),
                           ("Cylinder", (20.0, 60.0))):
        for flux, height in ((1500.0, 100.0), (6000.0, 200.0)):
            props = ph(Flux=flux, **{"Light Geometry": geometry, "Width": dims[0], "Height": dims[1]})
            add(f"{geometry.lower()}-{int(flux)}-{int(height)}", estimate("point", flux, height, geometry),
                [light("point", props, height)])
    # close up: which side is Width shows in the plane's light; two-sided; facing away from the plane
    rect = ph(Flux=1500.0, **{"Light Geometry": "Rectangle", "Width": 80.0, "Height": 20.0})
    close = estimate("point", 1500.0, 30.0, "Rectangle")
    add("rectangle-close", close, [light("point", rect, 30.0)])
    add("rectangle-two-sided", close, [light("point", dict(rect, **{"Two Sided": True}), 30.0)])
    add("rectangle-up", close, [light("point", rect, 30.0, up=True)], WIDE)
    add("spot-up", estimate("spot", 1500.0, 100.0), [light("spot", ph(Flux=1500.0), 100.0, up=True)], WIDE)
    add("disc-spot", estimate("point", 1500.0, 100.0, "Disc"),
        [light("spot", ph(Flux=1500.0, **{"Light Geometry": "Disc", "Width": 40.0, "Height": 40.0}))])
    for temp in (2700.0, 4000.0, 9000.0):
        add(f"temperature-{int(temp)}", estimate("point", 1500.0, 100.0),
            [light("point", ph(Flux=1500.0, Temperature=temp))])
    add("color-grey", estimate("point", 1500.0, 100.0) * 0.25,
        [light("point", ph(Flux=1500.0, Color=[0.5, 0.5, 0.5]))])
    add("color-tint", estimate("point", 1500.0, 100.0) * 0.5,
        [light("point", ph(Flux=1500.0, Color=[1.0, 0.5, 0.25]))])
    add("intensity-half", estimate("point", 1500.0, 100.0) * 0.5,
        [light("point", ph(Flux=1500.0, Intensity=0.5))])
    for spread, exponent in ((30.0, 4.0), (60.0, 1.0), (60.0, 20.0), (120.0, 4.0)):
        add(f"spot-{int(spread)}-{int(exponent)}", estimate("spot", 1500.0, 100.0),
            [light("spot", ph(Flux=1500.0, **{"Spread Angle": spread, "Beam Exponent": exponent}))])
    add("distant-tilted", estimate("distant", 1500.0, 100.0) * 0.7,
        [light("distant", ph(Flux=1500.0), tilt=45.0)])
    plain = {"Photometric Mode": False, "Color": [1.0, 1.0, 1.0], "Intensity": 1.0}
    add("plain-point", estimate("point", 1000.0, 100.0),
        [light("point", dict(plain, **{"Intensity Scale": 1000.0}))], WIDE)
    add("plain-point-200", estimate("point", 1000.0, 200.0),
        [light("point", dict(plain, **{"Intensity Scale": 1000.0}), 200.0)], WIDE)
    add("plain-spot", estimate("spot", 1.0, 100.0), [light("spot", dict(plain, **{"Intensity Scale": 1.0}))], WIDE)
    add("plain-distant", estimate("distant", 1.0, 100.0),
        [light("distant", dict(plain, **{"Intensity Scale": 1.0}))], WIDE)
    add("plain-rectangle", estimate("point", 1000.0, 100.0, "Rectangle"),
        [light("point", dict(plain, **{"Intensity Scale": 1000.0, "Light Geometry": "Rectangle", "Width": 60.0,
                                       "Height": 20.0}))], WIDE)
    add("ies", estimate("point", 1500.0, 100.0), [light("point", ph(Flux=1500.0, **{"Light Profile": "ies"}))],
        WIDE)
    return out


def tonemapper_shots():
    out = [plane_shot("calib", 0, dict(LINEAR_TM, **{"cm2 Factor": 5e-5}),
                      dict(DOME_ONLY, **{"Environment Intensity": 1.0}), []),
           plane_shot("calib-tint", 0, dict(LINEAR_TM, **{"cm2 Factor": 5e-5}),
                      dict(DOME_ONLY, **{"Environment Intensity": 0.5, "Environment Tint": [1.0, 0.5, 0.25]}), [])]
    out.append({"name": "calib-sky@0", "group": "calib-sky", "level": 0,
                "camera": {"pos": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "focal": 50.0}, "plane": False,
                "emitter": None, "environment": dict(DOME_ONLY, **{"Environment Intensity": 1.0, "Draw Dome": True}),
                "tonemapper": dict(LINEAR_TM, **{"cm2 Factor": 2.5e-5}), "lights": [], "size": 32})
    half = json.loads(json.dumps(out[-1]))
    half.update(name="calib-sky-half@0", group="calib-sky-half")
    half["tonemapper"]["cm2 Factor"] = 1.25e-5
    out.append(half)
    # each variant is set after the rest (Exposure Value sets Shutter Speed or F/Stop: the final values are recorded)
    variants = {"default": {}, "ev12": {"Exposure Value": 12.0}, "iso200": {"Film ISO": 200.0},
                "shutter64": {"Shutter Speed": 64.0}, "fstop4": {"Aperture": 4.0}, "cm2": {"cm2 Factor": 2.0},
                "iso0": {"Film ISO": 0.0}, "off": {"Tone Mapping Enable": False}}
    for name, v in variants.items():
        tm = {k: x for k, x in DAZ_TM.items() if k not in v}
        tm.update(v)
        for i, f in enumerate(TM_LEVELS):
            out.append(plane_shot(f"tm-{name}", i, tm, dict(DOME_ONLY, **{"Environment Intensity": f}), [], 32))
    return out


def emission():
    """Expanded by the Daz side into one group per Luminance Units item (and, for items in W, a second one at another
    Luminous Efficacy); levels as light_shots() from an estimate of 1000 cd/m^2."""
    est = 1000.0 / EFFICACY
    return {"luminance": 1000.0, "efficacy": 30.0, "size": 32,
            "camera": {"pos": [PLATE_AT[0], PLATE_AT[1], PLATE_AT[2] + 100.0], "target": PLATE_AT, "focal": 85.0},
            "tonemappers": [dict(LINEAR_TM, **{"cm2 Factor": TARGET_PIXEL / (est * LINEAR_SCALE) * f})
                            for f in EMISSION_LEVELS],
            "environment": SCENE_ONLY}


VIEWS = {"+x": [0.0, -90.0, 0.0], "-x": [0.0, 90.0, 0.0], "+y": [90.0, 0.0, 0.0], "-y": [-90.0, 0.0, 0.0],
         "+z": [0.0, 180.0, 0.0], "-z": [0.0, 0.0, 0.0]}


def dome_shots():
    out = []
    domes = {"rot0": {}, "rot90": {"Dome Rotation": 90.0},
             "orient": {"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0}}
    for dname, props in domes.items():
        for vname, rot in VIEWS.items():
            out.append({"name": f"dome-{dname}{vname}@0", "group": f"dome-{dname}{vname}", "level": 0,
                        "camera": {"pos": [0.0, 0.0, 0.0], "rotate": rot, "focal": 50.0}, "plane": False,
                        "emitter": None,
                        "environment": dict({"Environment Mode": "Dome Only", "map": "dirs",
                                             "Environment Intensity": 1.0, "Draw Dome": True}, **props),
                        "tonemapper": dict(LINEAR_TM, **{"cm2 Factor": 3e-5}), "lights": [], "size": 32})
    return out


def followup_shots():
    """What the first full run left open: plain (not photometric) area lights of other sizes and a tinted plain light;
    which of Width and Height is a disc's or sphere's diameter (the emitter seen by the camera); a cylinder close up;
    Beam Distribution; Dome Orientation Z and how Rotation and Orientation combine; the sun and sky."""
    out = []

    def add(name, est, lights, levels=LEVELS):
        for i, f in enumerate(levels):
            cm2 = TARGET_PIXEL / (est * LINEAR_SCALE) * f
            out.append(plane_shot(name, i, dict(LINEAR_TM, **{"cm2 Factor": cm2}), SCENE_ONLY, lights))
    plain = {"Photometric Mode": False, "Color": [1.0, 1.0, 1.0], "Intensity": 1.0, "Intensity Scale": 1000.0}
    for name, geometry, dims in (("plain-rect-20x20", "Rectangle", (20.0, 20.0)), ("plain-disc-40", "Disc", (40.0, 40.0)),
                                 ("plain-sphere-30", "Sphere", (30.0, 30.0)), ("plain-rect-60x60", "Rectangle", (60.0, 60.0))):
        add(name, estimate("point", 1000.0, 100.0, geometry),
            [light("point", dict(plain, **{"Light Geometry": geometry, "Width": dims[0], "Height": dims[1]}))], WIDE)
    add("plain-point-grey", estimate("point", 250.0, 100.0), [light("point", dict(plain, Color=[0.5, 0.5, 0.5]))], WIDE)
    photometric = {"Photometric Mode": True, "Intensity": 1.0, "Color": [1.0, 1.0, 1.0], "Temperature": 6500.0,
                   "Flux": 1500.0}
    for name, geometry, dims in (("disc-40x10", "Disc", (40.0, 10.0)), ("disc-10x40", "Disc", (10.0, 40.0)),
                                 ("sphere-40x10", "Sphere", (40.0, 10.0)), ("sphere-10x40", "Sphere", (10.0, 40.0)),
                                 ("cylinder-close", "Cylinder", (20.0, 60.0))):
        add(name, estimate("point", 1500.0, 50.0, geometry),
            [light("point", dict(photometric, **{"Light Geometry": geometry, "Width": dims[0], "Height": dims[1]}),
                   50.0)])
    for bd in (0.0, 1.0):
        add(f"spot-bd{int(bd)}", estimate("spot", 1500.0, 100.0) * 10.0,
            [light("spot", dict(photometric, **{"Beam Distribution": bd}))])
    domes = {"orientz": {"Dome Orientation Z": 40.0},
             "orientxyz": {"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0, "Dome Orientation Z": 40.0},
             "rot90x30": {"Dome Rotation": 90.0, "Dome Orientation X": 30.0}}
    for dname, props in domes.items():
        for vname, rot in VIEWS.items():
            out.append({"name": f"dome-{dname}{vname}@0", "group": f"dome-{dname}{vname}", "level": 0,
                        "camera": {"pos": [0.0, 0.0, 0.0], "rotate": rot, "focal": 50.0}, "plane": False,
                        "emitter": None,
                        "environment": dict({"Environment Mode": "Dome Only", "map": "dirs",
                                             "Environment Intensity": 1.0, "Draw Dome": True}, **props),
                        "tonemapper": dict(LINEAR_TM, **{"cm2 Factor": 3e-5}), "lights": [], "size": 32})
    # the sun and sky at noon and at 9:00 (Daz's default place and day): a 12 mm camera looking up finds the sun's
    # disc; the plane under the same sky gives its light
    sky_levels = (1e2, 1e1, 1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5)
    for name, seconds in (("noon", 43200), ("9am", 32400)):
        sky = {"Environment Mode": "Sun-Sky Only", "Draw Dome": True, "SS Time": seconds}
        for i, f in enumerate(sky_levels):
            tm = dict(LINEAR_TM, **{"cm2 Factor": 5e-5 * f})
            out.append({"name": f"sky-up-{name}@{i}", "group": f"sky-up-{name}", "level": i,
                        "camera": {"pos": [0.0, 0.0, 0.0], "rotate": [90.0, 0.0, 0.0], "focal": 12.0},
                        "plane": False, "emitter": None, "environment": sky, "tonemapper": tm, "lights": [],
                        "size": 96})
            out.append(plane_shot(f"sky-plane-{name}", i, tm, sky, []))
    return out


# ------------------------------------------------------------------ acceptance (plan item 19.2 acceptance 2)

ALBEDO = 0.4956  # the plane's albedo under the uniform dome (work/light-fit.json "albedo")
ACCEPT_TARGET = 0.3  # linear pixel the model predicts at the plane's centre (Iray clips at 1)
ACCEPT_TM = dict(DAZ_TM)  # Film ISO 100, 1/128 s, f/8, linear: S = TONE_ISO x cm2
KINDS = {"DzPointLight": "point", "DzSpotLight": "spot", "DzDistantLight": "distant"}
IDENTITY = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]


def light_record(spec):
    """The Light record the exporter would write for a light() spec (position aside), Daz's defaults filled in."""
    p = spec["props"]
    kind = KINDS[spec["class"]]
    return synth.light("x", IDENTITY, kind=kind,
                       shape=str(p.get("Light Geometry", "Point")).lower() if kind != "distant" else "point",
                       photometric=bool(p.get("Photometric Mode", False)), flux=p.get("Flux", 1500.0),
                       intensity=p.get("Intensity", 1.0), scale=p.get("Intensity Scale", 1.0),
                       color=p.get("Color", (1.0, 1.0, 1.0)), temperature=p.get("Temperature", 6500.0),
                       width=p.get("Width", 0.0), height=p.get("Height", 0.0), two_sided=bool(p.get("Two Sided")),
                       spread=p.get("Spread Angle", 60.0), exponent=p.get("Beam Exponent", 1.0))


def tm_record(tm):
    return synth.tone_mapping(iso=tm["Film ISO"], shutter=tm["Shutter Speed"], f_stop=tm["Aperture"],
                              cm2=tm["cm2 Factor"], enabled=tm["Tone Mapping Enable"])


def predicted_irradiance(spec):
    """Blender irradiance at the plane's centre under one light() spec, as dbb_format.lights has it (an area light:
    as if small; a one-sided one facing away: none)."""
    b = L.blender_light(light_record(spec))
    d = spec["pos"][1] / 100.0
    down = -spec["dir"][1]
    if b["type"] == "SUN":
        return b["energy"] * max(0.0, down)
    if down < 0.0 and not (b["type"] == "AREA" and b["back"]):
        return 0.0
    if b["type"] in ("POINT", "SPOT"):
        return b["energy"] / (4.0 * math.pi * d * d)
    return b["energy"] / (math.pi * d * d)


def accept_shots():
    out = []
    s1 = L.exposure_scale(tm_record(dict(ACCEPT_TM, **{"cm2 Factor": 1.0})))

    def lit(name, lights, check="brightness"):
        e = sum(predicted_irradiance(x) for x in lights)
        cm2 = ACCEPT_TARGET * math.pi / (s1 * ALBEDO * e)
        shot = plane_shot(name, 0, dict(ACCEPT_TM, **{"cm2 Factor": cm2}), SCENE_ONLY, lights)
        shot.update(check=check, predicted_irradiance=e)
        out.append(shot)

    def ph(**extra):
        return dict({"Photometric Mode": True, "Intensity": 1.0, "Color": [1.0, 1.0, 1.0], "Temperature": 6500.0},
                    **extra)
    spot = {"Spread Angle": 60.0, "Beam Exponent": 4.0}
    shapes = {"point": ("point", {}), "spot": ("spot", spot), "rectangle": ("point", {"Light Geometry": "Rectangle",
              "Width": 60.0, "Height": 20.0}), "disc": ("point", {"Light Geometry": "Disc", "Width": 40.0,
              "Height": 40.0}), "sphere": ("point", {"Light Geometry": "Sphere", "Width": 30.0, "Height": 30.0}),
              "cylinder": ("point", {"Light Geometry": "Cylinder", "Width": 20.0, "Height": 60.0})}
    # every kind of light, two fluxes, two distances
    for name, (kind, extra) in shapes.items():
        for flux in (1500.0, 6000.0):
            for height in (100.0, 200.0):
                lit(f"{name}-{int(flux)}-{int(height)}", [light(kind, ph(Flux=flux, **extra), height)],
                    "approximate" if name == "cylinder" else "brightness")
    for flux in (1500.0, 6000.0):
        lit(f"distant-{int(flux)}", [light("distant", ph(Flux=flux))])
    lit("distant-tilted", [light("distant", ph(Flux=1500.0), tilt=45.0)])
    # not photometric: Intensity x Intensity Scale
    plain = {"Photometric Mode": False, "Color": [1.0, 1.0, 1.0], "Intensity": 1.0}
    for name, kind, scale, extra, height in (
            ("plain-point", "point", 1000.0, {}, 100.0), ("plain-point-200", "point", 1000.0, {}, 200.0),
            ("plain-rectangle", "point", 1000.0, {"Light Geometry": "Rectangle", "Width": 60.0, "Height": 20.0}, 100.0),
            ("plain-disc", "point", 1000.0, {"Light Geometry": "Disc", "Width": 40.0, "Height": 40.0}, 100.0),
            ("plain-sphere", "point", 1000.0, {"Light Geometry": "Sphere", "Width": 30.0, "Height": 30.0}, 100.0),
            ("plain-distant", "distant", 1.0, {}, 100.0)):
        lit(name, [light(kind, dict(plain, **{"Intensity Scale": scale}, **extra), height)])
    for name, scale, extra in (("plain-spot", 1.0, spot), ("plain-spot-wide", 2.0, {"Spread Angle": 90.0,
                                                                                  "Beam Exponent": 1.0})):
        lit(name, [light("spot", dict(plain, **{"Intensity Scale": scale}, **extra))], "approximate")
    lit("plain-point-grey", [light("point", dict(plain, **{"Intensity Scale": 1000.0, "Color": [0.5, 0.5, 0.5]}))])
    # close up: which side is Width; Two Sided facing away from the plane; a disc's and a sphere's Height
    rect = ph(Flux=1500.0, **{"Light Geometry": "Rectangle", "Width": 80.0, "Height": 20.0})
    lit("rectangle-close", [light("point", rect, 30.0)])
    lit("rectangle-two-sided-up", [light("point", dict(rect, **{"Two Sided": True}), 30.0, up=True)])
    lit("disc-40x10", [light("point", ph(Flux=1500.0, **{"Light Geometry": "Disc", "Width": 40.0, "Height": 10.0}),
                             50.0)])
    lit("sphere-10x40", [light("point", ph(Flux=1500.0, **{"Light Geometry": "Sphere", "Width": 10.0,
                                                           "Height": 40.0}), 50.0)])
    # the spot's cone and falloff
    for spread, exponent in ((30.0, 4.0), (60.0, 1.0), (60.0, 20.0), (120.0, 4.0)):
        lit(f"spot-{int(spread)}-{int(exponent)}",
            [light("spot", ph(Flux=1500.0, **{"Spread Angle": spread, "Beam Exponent": exponent}))], "spot")
    # colour: three temperatures, a tint, grey, Intensity
    for temp in (2700.0, 6500.0, 9000.0):
        lit(f"temperature-{int(temp)}", [light("point", ph(Flux=1500.0, Temperature=temp))], "colour")
    lit("color-tint", [light("point", ph(Flux=1500.0, Color=[1.0, 0.5, 0.25]))], "colour")
    lit("color-grey", [light("point", ph(Flux=1500.0, Color=[0.5, 0.5, 0.5]))])
    lit("intensity-half", [light("point", ph(Flux=1500.0, Intensity=0.5))])
    # IES: a ring and a flat profile, two fluxes, the plain mode (what Iray scales a profile to)
    lit("ies", [light("point", ph(Flux=1500.0, **{"Light Profile": "ies"}))])
    lit("ies-6000", [light("point", ph(Flux=6000.0, **{"Light Profile": "ies"}))])
    lit("ies-flat", [light("point", ph(Flux=1500.0, **{"Light Profile": "flat"}))])
    lit("ies-flat-6000", [light("point", ph(Flux=6000.0, **{"Light Profile": "flat"}))])
    lit("ies-flat-plain", [light("point", {"Photometric Mode": False, "Color": [1.0, 1.0, 1.0], "Intensity": 1.0,
                                           "Intensity Scale": 1000.0, "Light Profile": "flat"})])
    # the dome: the plane under it (its strength and tint), the map's directions, the tone mapper
    for name, env in (("calib", {"Environment Intensity": 1.0}),
                      ("calib-tint", {"Environment Intensity": 0.5, "Environment Tint": [1.0, 0.5, 0.25]})):
        tm = dict(ACCEPT_TM, **{"cm2 Factor": ACCEPT_TARGET / (s1 * ALBEDO * env["Environment Intensity"])})
        shot = plane_shot(name, 0, tm, dict(DOME_ONLY, **env), [])
        shot.update(check="colour" if name == "calib-tint" else "brightness")
        out.append(shot)
    variants = {"tm-iso200": {"Film ISO": 200.0}, "tm-shutter64": {"Shutter Speed": 64.0},
                "tm-fstop4": {"Aperture": 4.0}, "tm-off": {"Tone Mapping Enable": False},
                "tm-iso0": {"Film ISO": 0.0, "Shutter Speed": 1.0, "Aperture": 1.0},
                "tm-iso0-daz": {"Film ISO": 0.0}}
    for name, v in variants.items():
        tm = dict(ACCEPT_TM, **{"cm2 Factor": 1.0}, **v)
        intensity = ACCEPT_TARGET / (L.exposure_scale(tm_record(tm)) * ALBEDO)
        shot = plane_shot(name, 0, tm, dict(DOME_ONLY, **{"Environment Intensity": intensity}), [], 32)
        shot.update(check="brightness")
        out.append(shot)
    domes = {"rot0": {}, "rot90x30": {"Dome Rotation": 90.0, "Dome Orientation X": 30.0},
             "orientxyz": {"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0, "Dome Orientation Z": 40.0}}
    for dname, props in domes.items():
        for vname, rot in VIEWS.items():
            out.append({"name": f"dome-{dname}{vname}@0", "group": f"dome-{dname}{vname}", "level": 0,
                        "camera": {"pos": [0.0, 0.0, 0.0], "rotate": rot, "focal": 50.0}, "plane": False,
                        "emitter": None,
                        "environment": dict({"Environment Mode": "Dome Only", "map": "dirs",
                                             "Environment Intensity": 1.0, "Draw Dome": True}, **props),
                        # the map reaches 0.9 in a channel: kept under Iray's clipping
                        "tonemapper": dict(ACCEPT_TM, **{"cm2 Factor": 0.8 / s1}), "lights": [], "size": 32,
                        "check": "dome"})
    # the sun and sky (Blender's sky approximates Iray's): the plane at noon and at 9:00
    for name, seconds, e in (("noon", 43200, 4.18), ("9am", 32400, 1.53)):  # E measured (work/light-fit.json)
        sky = {"Environment Mode": "Sun-Sky Only", "Draw Dome": False, "SS Time": seconds}
        tm = dict(ACCEPT_TM, **{"cm2 Factor": ACCEPT_TARGET * math.pi / (s1 * ALBEDO * e)})
        shot = plane_shot(f"sky-plane-{name}", 0, tm, sky, [])
        shot.update(check="approximate")
        out.append(shot)
    # emission (the plate is exported too: its material carries it); lm and W are spread over its area
    area = (PLATE / 100.0) ** 2
    cam = emission()["camera"]
    for name, unit, value, temp in (("emission-cd", "cd/m^2", 1000.0, 6500.0), ("emission-kcd", "kcd/m^2", 2.0, 6500.0),
                                    ("emission-lm", "lm", 40.0, 6500.0), ("emission-w", "W", 3.0, 6500.0),
                                    ("emission-2700", "cd/m^2", 1000.0, 2700.0)):
        strength, per_area = L.emission_strength(unit, value, 15.0)
        radiance = strength / area if per_area else strength
        tm = dict(ACCEPT_TM, **{"cm2 Factor": ACCEPT_TARGET / (s1 * radiance)})
        out.append({"name": f"{name}@0", "group": name, "level": 0, "camera": cam, "plane": False,
                    "emitter": {"Luminance Units": unit, "Luminance": value, "Luminous Efficacy": 15.0,
                                "Emission Temperature": temp},
                    "environment": SCENE_ONLY, "tonemapper": tm, "lights": [], "size": 32,
                    "check": "colour" if temp != 6500.0 else "brightness"})
    return out


def dir_colour(u, v):
    """dirs.hdr at image coordinates u (0 left .. 1 right), v (0 top .. 1 bottom): red and green trace u round a
    circle, blue v."""
    a = 2.0 * math.pi * u
    return (0.5 + 0.4 * math.cos(a), 0.5 + 0.4 * math.sin(a), 0.1 + 0.8 * (1.0 - v))


def _rgbe(rgb):
    m = max(rgb)
    if m <= 1e-32:
        return bytes((0, 0, 0, 0))
    f, e = math.frexp(m)
    scale = f * 256.0 / m
    return bytes(tuple(min(255, int(c * scale)) for c in rgb) + (e + 128,))


def write_dirs_hdr(path, width=128, height=64):
    """Radiance RGBE of dir_colour(), flat scanlines (no line starts with 2, 2: red is at least 0.1)."""
    with open(path, "wb") as f:
        f.write(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n")
        f.write(f"-Y {height} +X {width}\n".encode("ascii"))
        for row in range(height):
            f.write(b"".join(_rgbe(dir_colour((col + 0.5) / width, (row + 0.5) / height)) for col in range(width)))


def ies_candela(theta):
    """The test profile, cd at vertical angle theta (degrees from the light's axis): a bright ring at 30 degrees."""
    if theta > 90.0:
        return 0.0
    return 200.0 + 800.0 * math.exp(-((theta - 30.0) / 8.0) ** 2)


def flat_candela(theta):
    """The second test profile: 100 cd in every direction (1257 lm)."""
    return 100.0


def write_ies(path, candela=ies_candela):
    angles = [float(a) for a in range(0, 181, 5)]
    with open(path, "w", encoding="ascii", newline="\n") as f:
        f.write("IESNA:LM-63-2002\n[TEST] generated by tests/daz/make_light_job.py (plan item 19.2)\n")
        f.write("[MANUFAC] Ferry tests\nTILT=NONE\n")
        # one lamp, absolute photometry (-1 lm), multiplier 1, type C, metres, no luminous opening
        f.write(f"1 -1 1 {len(angles)} 1 1 2 0 0 0\n1 1 100\n")
        f.write(" ".join(f"{a:g}" for a in angles) + "\n0\n")
        f.write(" ".join(f"{candela(a):.3f}" for a in angles) + "\n")


def square(side, axis):
    x = side / 2.0
    if axis == "y":
        verts = [(-x, 0.0, x), (x, 0.0, x), (x, 0.0, -x), (-x, 0.0, -x)]
    else:
        verts = [(-x, -x, 0.0), (x, -x, 0.0), (x, x, 0.0), (-x, x, 0.0)]
    return verts, [(0, 0), (1, 0), (1, 1), (0, 1)], [[(0, 0), (1, 1), (2, 2), (3, 3)]]


def main(argv):
    args = list(argv)
    followup = "--followup" in args
    accept = "--accept" in args
    args = [a for a in args if a not in ("--followup", "--accept")]
    if followup and accept:
        print(__doc__)
        return 2
    only = None
    if "--only" in args:
        i = args.index("--only")
        if i + 1 >= len(args):
            print(__doc__)
            return 2
        only = set(args[i + 1].split(","))
        del args[i:i + 2]
    if len(args) != 1:
        print(__doc__)
        return 2
    out = os.path.abspath(args[0])
    os.makedirs(out, exist_ok=True)
    files = {k: os.path.join(out, v) for k, v in (("uniform", "uniform.hdr"), ("dirs", "dirs.hdr"),
                                                   ("plane", "plane.obj"), ("plate", "plate.obj"),
                                                   ("ies", "ring.ies"), ("flat", "flat.ies"))}
    write_constant_hdr(files["uniform"])
    write_dirs_hdr(files["dirs"])
    write_obj(files["plane"], *square(PLANE, "y"))
    write_obj(files["plate"], *square(PLATE, "z"))
    write_ies(files["ies"])
    write_ies(files["flat"], flat_candela)
    shots = accept_shots() if accept else tonemapper_shots() + light_shots() + dome_shots() + followup_shots()
    if followup:  # the second run: the calibration and followup_shots() only
        only = {s["group"] for s in tonemapper_shots() if s["group"].startswith("calib")}
        only |= {s["group"] for s in followup_shots()}
    shots = [s for s in shots if only is None or s["group"] in only]
    job = {
        "files": {k: v.replace("\\", "/") for k, v in files.items()},
        "uber": UBER,
        "plane": dict({k: list(v) if isinstance(v, tuple) else v for k, v in UBER_PLAIN.items()},
                      **{"Base Color": list(GREY)}),
        "plateAt": PLATE_AT,
        "maxSamples": 256,
        "maxTimeSec": 60,
        "shots": shots,
        "emission": emission() if not accept and (only is None or "emission" in only) else None,
        "export": accept,  # each shot exported as a package (tests/blender/light_compare.py)
    }
    with open(os.path.join(out, "job.json"), "w", encoding="ascii") as f:
        json.dump(job, f, indent=1)
    print(f"{len(shots)} shots and {'the' if job['emission'] else 'no'} emission groups: "
          f"{os.path.join(out, 'job.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
