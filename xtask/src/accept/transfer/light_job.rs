// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `accept make-job light <folder> [--only <group>,<group>] [--followup | --accept | --tones]` (Ferry plan item 19.2,
//! Iray side):
//! the job for tests/daz/light_compare.dsa and what it renders (generated here, no Daz content): a grey plane (Daz's own
//! Iray Uber preset, diffuse only), a small emitting plate, latitude-longitude maps and an IES profile.
//!
//! Every shot renders through one camera with a linear tone mapper (Film ISO 0) unless it measures the tone mapper:
//! - calib: the plane under the uniform dome (radiance 1), the unit the lights are measured in; calib-sky: the dome
//!   itself, seen directly;
//! - light shots: the plane lit by one light (point, spot, distant; the point light's Light Geometry rectangle, disc,
//!   sphere, cylinder; two-sided; facing up), photometric at two fluxes and two heights, not photometric, three colour
//!   temperatures, colours, Intensity, Intensity Scale, spot cones and beam exponents, an IES profile, a tilted distant
//!   light. How bright each comes out is not known beforehand: a shot renders at several cm^2 factors apart (levels),
//!   and the analysis (`daz-check light-fit`) takes the brightest level that is not clipped;
//! - emission (expanded by the Daz side, one group per Luminance Units item): the plate seen face on;
//! - tone mapper: the calib shot under Daz's photographic tone mapper at several exposure values, ISOs, shutters and
//!   f-stops, and with tone mapping off (levels: the dome's intensity);
//! - dome: a camera at the origin looking along +-X, +-Y, +-Z at a map whose colour encodes where in the map it is
//!   (dirs.hdr), with Dome Rotation and Dome Orientation in some;
//! - what the first full run left open ([`followup_shots`]), alone with `--followup`.
//!
//! `--accept`: the acceptance job instead (plan item 19.2 acceptance 2, [`accept_shots`]): each shot once, exposed for the
//! brightness dbb_format's lights predict, and each exported as a package (the camera, the lights, the plate when it
//! emits, the environment and the tone mapper) for tests/blender/light_compare.py.
//!
//! `--tones`: swatches of known radiance on the dome under five settings of Daz's tone mapper ([`tone_shots`], root plan
//! item 113), each exported, for tests/blender/tone_compare.py.

use super::camera_job::{take_flag, take_only};
use super::job_files::{Point, cosine, plate, quad, sine, write, write_constant_hdr, write_hdr};
use super::jobs::folder;
use super::render_job::{GREY, Props, props, uber_plain, uber_preset, with};
use super::{slashes, text, usage, write_job};
use dbb_format::lights::{self, Out};
use dbb_format::num::{Num, asin, degrees, exp};
use serde_json::{Value, json};
use std::f64::consts::PI;
use std::fs;
use std::path::Path;

/// cm, the grey plane's side, at y = 0 facing +Y
const PLANE: f64 = 2000.0;
/// cm, the emitting plate's side, facing +Z
const PLATE: f64 = 20.0;
/// Far from the plane.
const PLATE_AT: Point = [5000.0, 100.0, 0.0];
/// px, square renders of the plane
const SIZE: u32 = 96;
/// lm/W: only for the estimates that pick the levels
const EFFICACY: f64 = 683.0;
/// cm^2 factor (or dome intensity) over the estimate
const LEVELS: [f64; 5] = [100.0, 10.0, 1.0, 0.1, 0.01];
/// When even the unit is a guess.
const WIDE: [f64; 8] = [100.0, 10.0, 1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5];
const EMISSION_LEVELS: [f64; 7] = [10.0, 1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5];
/// Dome intensity.
const TM_LEVELS: [f64; 7] = [1.0, 0.1, 0.01, 1e-3, 1e-4, 1e-5, 1e-6];
const TARGET_PIXEL: f64 = 0.15;
/// Pixel per dome radiance and cm^2 factor at Film ISO 0, whatever the shutter and f-stop (platform-facts.md "Lights and
/// environment").
const LINEAR_SCALE: f64 = 2.0e4;

fn linear_tm(cm2: f64) -> Props {
    props(json!({
        "Tone Mapping Enable": true, "Film ISO": 0.0, "Shutter Speed": 1.0, "Aperture": 1.0, "cm2 Factor": cm2,
        "Burn Highlights": 1.0, "Crush Blacks": 0.0, "Saturation": 1.0, "Vignetting": 0.0, "Gamma": 2.2,
    }))
}

/// Daz's defaults, linear: Film ISO 100, 1/128 s, f/8 (S = TONE_ISO x cm2).
fn daz_tm(cm2: f64) -> Props {
    with(&linear_tm(cm2), json!({"Film ISO": 100.0, "Shutter Speed": 128.0, "Aperture": 8.0}))
}

fn scene_only() -> Props {
    props(json!({"Environment Mode": "Scene Only"}))
}

fn dome_only(more: Value) -> Props {
    with(&props(json!({"Environment Mode": "Dome Only", "map": "uniform"})), more)
}

/// Dome units (W/(sr m^2) if Iray counts 683 lm/W) of the grey plane under that illuminance.
fn plane_radiance(irradiance_lux: f64) -> f64 {
    GREY[0] * irradiance_lux / EFFICACY / PI
}

/// What a light of this flux is estimated to give on the plane `height_cm` below it.
fn estimate(kind: &str, flux: f64, height_cm: f64, geometry: &str) -> f64 {
    let d = height_cm / 100.0;
    match (kind, geometry) {
        ("distant", _) => plane_radiance(flux), // taken as lux
        // a Lambertian emitter's on-axis intensity
        (_, "Rectangle" | "Disc") => plane_radiance(flux / PI / d / d),
        _ => plane_radiance(flux / (4.0 * PI) / d / d),
    }
}

// ---------------------------------------------------------------- lights

/// A light above the plane's centre. `dir`: where its -Z should point, for the Daz side's check of the rotation's sign.
fn placed(kind: &str, light: Props, height: f64, rotate: Point, dir: Point) -> Value {
    let class = match kind {
        "point" => "DzPointLight",
        "spot" => "DzSpotLight",
        "distant" => "DzDistantLight",
        other => panic!("no light is a {other}"),
    };
    json!({"class": class, "pos": [0.0, height, 0.0], "rotate": rotate, "dir": dir, "props": light})
}

/// Shining down, tilted by `tilt` degrees towards -Z: a light shines along its -Z, turned here so that this points down.
fn tilted(kind: &str, light: Props, height: f64, tilt: f64) -> Value {
    let t = tilt.to_radians();
    placed(kind, light, height, [-90.0 + tilt, 0.0, 0.0], [0.0, -cosine(t), -sine(t)])
}

fn light(kind: &str, light: Props, height: f64) -> Value {
    tilted(kind, light, height, 0.0)
}

/// Shining up instead.
fn upward(kind: &str, light: Props, height: f64) -> Value {
    placed(kind, light, height, [90.0, 0.0, 0.0], [0.0, 1.0, 0.0])
}

/// Not turned at all (its -Z towards -Z, its Y up: a cylinder standing on the plane's normal).
fn level(kind: &str, light: Props, height: f64) -> Value {
    placed(kind, light, height, [0.0, 0.0, 0.0], [0.0, 0.0, -1.0])
}

/// A photometric light's properties, `more` changed or added.
fn ph(flux: f64, more: Value) -> Props {
    let base = json!({"Photometric Mode": true, "Intensity": 1.0, "Color": [1.0, 1.0, 1.0], "Temperature": 6500.0,
                      "Flux": flux});
    with(&props(base), more)
}

/// One not photometric: Intensity x Intensity Scale.
fn plain(scale: f64, more: Value) -> Props {
    let base = json!({"Photometric Mode": false, "Color": [1.0, 1.0, 1.0], "Intensity": 1.0, "Intensity Scale": scale});
    with(&props(base), more)
}

fn shape(geometry: &str, width: f64, height: f64) -> Value {
    json!({"Light Geometry": geometry, "Width": width, "Height": height})
}

fn cone(spread: f64, exponent: f64) -> Value {
    json!({"Spread Angle": spread, "Beam Exponent": exponent})
}

// ---------------------------------------------------------------- shots

fn plane_shot(name: &str, level: usize, tonemapper: Props, environment: Props, lights: Vec<Value>, size: u32) -> Value {
    json!({
        "name": format!("{name}@{level}"), "group": name, "level": level,
        "camera": {"pos": [0.0, 150.0, 300.0], "target": [0.0, 0.0, 0.0], "focal": 50.0}, "plane": true,
        "emitter": null, "environment": environment, "tonemapper": tonemapper, "lights": lights, "size": size,
    })
}

fn set(shot: &mut Value, more: Value) {
    shot.as_object_mut().expect("a shot").extend(props(more));
}

/// The plane lit by `light`, one shot at each exposure of `levels` for `est` (what the light is estimated to give).
fn level_shots(name: &str, est: f64, light: Value, levels: &[f64]) -> Vec<Value> {
    levels.iter().enumerate().map(|(i, f)| {
        let tm = linear_tm(TARGET_PIXEL / (est * LINEAR_SCALE) * f);
        plane_shot(name, i, tm, scene_only(), vec![light.clone()], SIZE)
    }).collect()
}

const VIEWS: [(&str, Point); 6] = [
    ("+x", [0.0, -90.0, 0.0]), ("-x", [0.0, 90.0, 0.0]), ("+y", [90.0, 0.0, 0.0]), ("-y", [-90.0, 0.0, 0.0]),
    ("+z", [0.0, 180.0, 0.0]), ("-z", [0.0, 0.0, 0.0]),
];

/// The dome alone (the "dirs" map) seen from its centre along each of VIEWS, for each dome of `domes` (its name, its
/// rotation properties).
fn dome_view_shots(domes: &[(&str, Value)], tonemapper: &Props) -> Vec<Value> {
    let mut out = Vec::new();
    for (dome, rotation) in domes {
        for (view, rotate) in VIEWS {
            let group = format!("dome-{dome}{view}");
            let environment = with(&props(json!({
                "Environment Mode": "Dome Only", "map": "dirs", "Environment Intensity": 1.0, "Draw Dome": true,
            })), rotation.clone());
            out.push(json!({
                "name": format!("{group}@0"), "group": group, "level": 0,
                "camera": {"pos": [0.0, 0.0, 0.0], "rotate": rotate, "focal": 50.0}, "plane": false, "emitter": null,
                "environment": environment, "tonemapper": tonemapper, "lights": [], "size": 32,
            }));
        }
    }
    out
}

fn light_shots() -> Vec<Value> {
    let mut out = Vec::new();
    let mut add = |name: &str, est: f64, light: Value, levels: &[f64]| out.extend(level_shots(name, est, light, levels));
    for kind in ["point", "spot", "distant"] {
        for flux in [1500.0, 6000.0] {
            for &height in if kind == "distant" { &[100.0][..] } else { &[100.0, 200.0] } {
                add(&format!("{kind}-{flux}-{height}"), estimate(kind, flux, height, "Point"),
                    light(kind, ph(flux, json!({})), height), &LEVELS);
            }
        }
    }
    let point = estimate("point", 1500.0, 100.0, "Point");
    add("point-scale1", point, light("point", ph(1500.0, json!({"Intensity Scale": 1.0})), 100.0), &LEVELS);
    for (geometry, width, length) in
        [("Rectangle", 60.0, 20.0), ("Disc", 40.0, 40.0), ("Sphere", 30.0, 30.0), ("Cylinder", 20.0, 60.0)]
    {
        for (flux, height) in [(1500.0, 100.0), (6000.0, 200.0)] {
            add(&format!("{}-{flux}-{height}", geometry.to_lowercase()), estimate("point", flux, height, geometry),
                light("point", ph(flux, shape(geometry, width, length)), height), &LEVELS);
        }
    }
    // close up: which side is Width shows in the plane's light; two-sided; facing away from the plane
    let rect = ph(1500.0, shape("Rectangle", 80.0, 20.0));
    let close = estimate("point", 1500.0, 30.0, "Rectangle");
    add("rectangle-close", close, light("point", rect.clone(), 30.0), &LEVELS);
    add("rectangle-two-sided", close, light("point", with(&rect, json!({"Two Sided": true})), 30.0), &LEVELS);
    add("rectangle-up", close, upward("point", rect, 30.0), &WIDE);
    let spot = estimate("spot", 1500.0, 100.0, "Point");
    add("spot-up", spot, upward("spot", ph(1500.0, json!({})), 100.0), &WIDE);
    add("disc-spot", estimate("point", 1500.0, 100.0, "Disc"),
        light("spot", ph(1500.0, shape("Disc", 40.0, 40.0)), 100.0), &LEVELS);
    for kelvin in [2700.0, 4000.0, 9000.0] {
        add(&format!("temperature-{kelvin}"), point, light("point", ph(1500.0, json!({"Temperature": kelvin})), 100.0),
            &LEVELS);
    }
    add("color-grey", point * 0.25, light("point", ph(1500.0, json!({"Color": [0.5, 0.5, 0.5]})), 100.0), &LEVELS);
    add("color-tint", point * 0.5, light("point", ph(1500.0, json!({"Color": [1.0, 0.5, 0.25]})), 100.0), &LEVELS);
    add("intensity-half", point * 0.5, light("point", ph(1500.0, json!({"Intensity": 0.5})), 100.0), &LEVELS);
    for (spread, exponent) in [(30.0, 4.0), (60.0, 1.0), (60.0, 20.0), (120.0, 4.0)] {
        add(&format!("spot-{spread}-{exponent}"), spot, light("spot", ph(1500.0, cone(spread, exponent)), 100.0), &LEVELS);
    }
    let distant = |flux| estimate("distant", flux, 100.0, "Point");
    add("distant-tilted", distant(1500.0) * 0.7, tilted("distant", ph(1500.0, json!({})), 100.0, 45.0), &LEVELS);
    let of_plain = |flux, height, geometry| estimate("point", flux, height, geometry);
    add("plain-point", of_plain(1000.0, 100.0, "Point"), light("point", plain(1000.0, json!({})), 100.0), &WIDE);
    add("plain-point-200", of_plain(1000.0, 200.0, "Point"), light("point", plain(1000.0, json!({})), 200.0), &WIDE);
    add("plain-spot", of_plain(1.0, 100.0, "Point"), light("spot", plain(1.0, json!({})), 100.0), &WIDE);
    add("plain-distant", distant(1.0), light("distant", plain(1.0, json!({})), 100.0), &WIDE);
    add("plain-rectangle", of_plain(1000.0, 100.0, "Rectangle"),
        light("point", plain(1000.0, shape("Rectangle", 60.0, 20.0)), 100.0), &WIDE);
    add("ies", point, light("point", ph(1500.0, json!({"Light Profile": "ies"})), 100.0), &WIDE);
    out
}

fn tonemapper_shots() -> Vec<Value> {
    let tint = json!({"Environment Intensity": 0.5, "Environment Tint": [1.0, 0.5, 0.25]});
    let mut out = vec![
        plane_shot("calib", 0, linear_tm(5e-5), dome_only(json!({"Environment Intensity": 1.0})), Vec::new(), SIZE),
        plane_shot("calib-tint", 0, linear_tm(5e-5), dome_only(tint), Vec::new(), SIZE),
    ];
    for (name, cm2) in [("calib-sky", 2.5e-5), ("calib-sky-half", 1.25e-5)] {
        out.push(json!({
            "name": format!("{name}@0"), "group": name, "level": 0,
            "camera": {"pos": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "focal": 50.0}, "plane": false,
            "emitter": null, "environment": dome_only(json!({"Environment Intensity": 1.0, "Draw Dome": true})),
            "tonemapper": linear_tm(cm2), "lights": [], "size": 32,
        }));
    }
    // each variant is set after the rest (Exposure Value sets Shutter Speed or F/Stop: the final values are recorded)
    for (name, changed) in [
        ("default", json!({})), ("ev12", json!({"Exposure Value": 12.0})), ("iso200", json!({"Film ISO": 200.0})),
        ("shutter64", json!({"Shutter Speed": 64.0})), ("fstop4", json!({"Aperture": 4.0})),
        ("cm2", json!({"cm2 Factor": 2.0})), ("iso0", json!({"Film ISO": 0.0})),
        ("off", json!({"Tone Mapping Enable": false})),
    ] {
        let mut tm: Props = daz_tm(1.0).into_iter().filter(|(k, _)| changed.get(k).is_none()).collect();
        tm.extend(props(changed));
        for (i, f) in TM_LEVELS.iter().enumerate() {
            let dome = dome_only(json!({"Environment Intensity": f}));
            out.push(plane_shot(&format!("tm-{name}"), i, tm.clone(), dome, Vec::new(), 32));
        }
    }
    out
}

fn plate_camera() -> Value {
    json!({"pos": [PLATE_AT[0], PLATE_AT[1], PLATE_AT[2] + 100.0], "target": PLATE_AT, "focal": 85.0})
}

/// Expanded by the Daz side into one group per Luminance Units item (and, for items in W, a second one at another
/// Luminous Efficacy); levels as light_shots() from an estimate of 1000 cd/m^2.
fn emission() -> Value {
    let est = 1000.0 / EFFICACY;
    let tonemappers = EMISSION_LEVELS.map(|f| linear_tm(TARGET_PIXEL / (est * LINEAR_SCALE) * f));
    json!({"luminance": 1000.0, "efficacy": 30.0, "size": 32, "camera": plate_camera(), "tonemappers": tonemappers,
           "environment": scene_only()})
}

fn dome_shots() -> Vec<Value> {
    let domes = [("rot0", json!({})), ("rot90", json!({"Dome Rotation": 90.0})),
                 ("orient", json!({"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0}))];
    dome_view_shots(&domes, &linear_tm(3e-5))
}

/// What the first full run left open: plain (not photometric) area lights of other sizes and a tinted plain light; which
/// of Width and Height is a disc's or sphere's diameter (the emitter seen by the camera); a cylinder close up; Beam
/// Distribution; Dome Orientation Z and how Rotation and Orientation combine; the sun and sky.
fn followup_shots() -> Vec<Value> {
    let mut out = Vec::new();
    for (name, geometry, side) in [("plain-rect-20x20", "Rectangle", 20.0), ("plain-disc-40", "Disc", 40.0),
                                   ("plain-sphere-30", "Sphere", 30.0), ("plain-rect-60x60", "Rectangle", 60.0)] {
        out.extend(level_shots(name, estimate("point", 1000.0, 100.0, geometry),
            light("point", plain(1000.0, shape(geometry, side, side)), 100.0), &WIDE));
    }
    out.extend(level_shots("plain-point-grey", estimate("point", 250.0, 100.0, "Point"),
        light("point", plain(1000.0, json!({"Color": [0.5, 0.5, 0.5]})), 100.0), &WIDE));
    for (name, geometry, width, height) in [
        ("disc-40x10", "Disc", 40.0, 10.0), ("disc-10x40", "Disc", 10.0, 40.0), ("sphere-40x10", "Sphere", 40.0, 10.0),
        ("sphere-10x40", "Sphere", 10.0, 40.0), ("cylinder-close", "Cylinder", 20.0, 60.0),
    ] {
        out.extend(level_shots(name, estimate("point", 1500.0, 50.0, geometry),
            light("point", ph(1500.0, shape(geometry, width, height)), 50.0), &LEVELS));
    }
    for beam in [0.0, 1.0] {
        out.extend(level_shots(&format!("spot-bd{beam}"), estimate("spot", 1500.0, 100.0, "Point") * 10.0,
            light("spot", ph(1500.0, json!({"Beam Distribution": beam})), 100.0), &LEVELS));
    }
    let domes = [
        ("orientz", json!({"Dome Orientation Z": 40.0})),
        ("orientxyz", json!({"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0, "Dome Orientation Z": 40.0})),
        ("rot90x30", json!({"Dome Rotation": 90.0, "Dome Orientation X": 30.0})),
    ];
    out.extend(dome_view_shots(&domes, &linear_tm(3e-5)));
    // the sun and sky at noon and at 9:00 (Daz's default place and day): a 12 mm camera looking up finds the sun's disc;
    // the plane under the same sky gives its light
    for (name, seconds) in [("noon", 43200), ("9am", 32400)] {
        let sky = props(json!({"Environment Mode": "Sun-Sky Only", "Draw Dome": true, "SS Time": seconds}));
        for (i, f) in WIDE.iter().enumerate() {
            let tm = linear_tm(5e-5 * f);
            out.push(json!({
                "name": format!("sky-up-{name}@{i}"), "group": format!("sky-up-{name}"), "level": i,
                "camera": {"pos": [0.0, 0.0, 0.0], "rotate": [90.0, 0.0, 0.0], "focal": 12.0}, "plane": false,
                "emitter": null, "environment": sky, "tonemapper": tm, "lights": [], "size": 96,
            }));
            out.push(plane_shot(&format!("sky-plane-{name}"), i, tm, sky.clone(), Vec::new(), SIZE));
        }
    }
    out
}

// ---------------------------------------------------------------- acceptance (plan item 19.2 acceptance 2)

/// The plane's albedo under the uniform dome (work/light-fit.json "albedo").
const ALBEDO: f64 = 0.4956;
/// Linear pixel the model predicts at the plane's centre (Iray clips at 1).
const ACCEPT_TARGET: f64 = 0.3;

/// The format library's answer; its refusal ends the run.
fn must<T>(made: dbb_format::Result<T>) -> T {
    made.unwrap_or_else(|e| panic!("{e:?}"))
}

/// A number the light has, or Daz's default.
fn value(light: &Value, name: &str, default: f64) -> f64 {
    light["props"].get(name).map_or(default, super::num)
}

/// The Light record the exporter would write for a light (position aside), Daz's defaults filled in.
fn light_record(light: &Value) -> Value {
    let kind = match text(&light["class"]) {
        "DzPointLight" => "point",
        "DzSpotLight" => "spot",
        _ => "distant",
    };
    let p = &light["props"];
    let geometry = p.get("Light Geometry").filter(|_| kind != "distant").map_or("point".into(), |g| text(g).to_lowercase());
    let mut record = props(json!({
        "id": "x", "name": "x", "label": "x", "parent": null, "kind": kind, "illumination": "on",
        "color": p.get("Color").cloned().unwrap_or(json!([1.0, 1.0, 1.0])), "intensity": value(light, "Intensity", 1.0),
        "intensity_scale": value(light, "Intensity Scale", 1.0), "photometric": p["Photometric Mode"] == true,
        "flux": value(light, "Flux", 1500.0), "temperature": value(light, "Temperature", 6500.0), "shape": geometry,
        "width": value(light, "Width", 0.0), "height": value(light, "Height", 0.0),
        "two_sided": p.get("Two Sided") == Some(&json!(true)), "render_emitter": true, "portal": false,
    }));
    if kind == "spot" {
        record.extend(props(json!({"spread_angle": value(light, "Spread Angle", 60.0),
                                   "beam_exponent": value(light, "Beam Exponent", 1.0)})));
    }
    Value::Object(record)
}

/// The scale of a tone mapper's pixels.
fn exposure_scale(tm: &Props) -> f64 {
    must(lights::exposure_scale(&json!({
        "enabled": tm["Tone Mapping Enable"], "film_iso": tm["Film ISO"], "shutter_speed": tm["Shutter Speed"],
        "f_stop": tm["Aperture"], "cm2_factor": tm["cm2 Factor"], "burn_highlights": 1.0, "crush_blacks": 0.0,
        "saturation": 1.0, "vignetting": 0.0, "gamma": 2.2,
    }))).f()
}

/// Blender irradiance at the plane's centre under one light, as dbb_format's lights have it (an area light: as if small;
/// a one-sided one facing away: none).
fn predicted_irradiance(light: &Value) -> f64 {
    let made = must(lights::blender_light(&light_record(light)));
    let energy = match made.get("energy") {
        Some(Out::F(x)) => *x,
        Some(Out::N(n)) => n.f(),
        other => panic!("a light's energy is {other:?}"),
    };
    let Some(Out::Str(kind)) = made.get("type") else { panic!("a light without its type") };
    let two_sided = matches!(made.get("back"), Some(Out::Bool(true) | Out::Val(Value::Bool(true))));
    let d = super::num(&light["pos"][1]) / 100.0;
    let down = -super::num(&light["dir"][1]);
    let as_point = energy / (4.0 * PI * d * d);
    match kind.as_str() {
        "TUBE" => energy / (PI * PI * d * d), // along the light's X, level either way: straight below its side
        "SUN" => energy * down.max(0.0),
        // level: only for the exposure, as a point light
        _ if light["rotate"] == json!([0.0, 0.0, 0.0]) => as_point,
        kind if down < 0.0 && !(kind == "AREA" && two_sided) => 0.0,
        "POINT" | "SPOT" => as_point,
        _ => energy / (PI * d * d),
    }
}

/// Daz's default SS Latitude.
const SKY_LAT: f64 = 40.764259338378906;
/// SS Day: Daz's default.
const MARCH: i64 = 2457092;
const JUNE: i64 = 2457195;
/// (sun elevation, Iray's plane under the sun and sky as pixel per cm2 Factor at the acceptance's tone mapper, the sky's
/// share of it: SS Sun Disk Intensity 0 over 1), runs 20261209-071125, -072751 and -073438-Light: the shots' exposure only.
const SKY_PLANE: [(f64, f64, f64); 16] = [
    (2.0, 0.345, 0.993), (4.0, 0.374, 0.963), (7.1, 0.449, 0.859), (10.0, 0.542, 0.752), (12.6, 0.647, 0.662),
    (16.0, 0.781, 0.579), (20.8, 0.993, 0.484), (27.0, 1.261, 0.405), (34.7, 1.576, 0.338), (39.9, 1.772, 0.305),
    (45.0, 1.944, 0.279), (54.3, 2.205, 0.242), (62.0, 2.389, 0.219), (72.7, 2.56, 0.199), (80.0, 2.65, 0.195),
    (88.0, 2.729, 0.205),
];

/// Degrees, where dbb_format's lights put the sun.
fn sun_elevation(day: i64, seconds: f64, latitude: f64) -> f64 {
    let sky = json!({
        "latitude": latitude, "longitude": -111.89722442626953, "day": day, "time": seconds, "utc_offset": -6.0,
        "sun_node": null, "multiplier": 0.10132, "haze": 0.0, "sun_disk_intensity": 1.0,
    });
    degrees(must(asin(must(lights::sun_direction(&sky))[1].f())))
}

/// The morning time (local seconds) the sun reaches `target` degrees.
fn sun_time(target: f64, day: i64, latitude: f64) -> i64 {
    let at = |t: f64| sun_elevation(day, t, latitude);
    let (mut lo, mut hi, mut highest) = (3.0 * 3600.0, 0.0, f64::MIN);
    for t in (36000..57600).step_by(60).map(f64::from) {
        if at(t) > highest {
            (hi, highest) = (t, at(t));
        }
    }
    assert!(highest > target, "the sun never reaches {target} degrees that day");
    for _ in 0..40 {
        let mid = (lo + hi) / 2.0;
        if at(mid) < target {
            lo = mid;
        } else {
            hi = mid;
        }
    }
    hi.round_ties_even() as i64
}

/// (pixel per cm2 Factor, the sky's share) at a sun elevation: SKY_PLANE, linear, held beyond.
fn sky_plane(elevation: f64) -> (f64, f64) {
    let rows = SKY_PLANE;
    if elevation <= rows[0].0 {
        return (rows[0].1, rows[0].2);
    }
    for w in rows.windows(2) {
        let (a, b) = (w[0], w[1]);
        if elevation <= b.0 {
            let f = (elevation - a.0) / (b.0 - a.0);
            return (a.1 + (b.1 - a.1) * f, a.2 + (b.2 - a.2) * f);
        }
    }
    let last = rows[rows.len() - 1];
    (last.1, last.2)
}

/// The acceptance's shots so far, and the scale of its tone mapper at cm2 Factor 1.
struct Accept {
    out: Vec<Value>,
    s1: f64,
}

impl Accept {
    /// The plane lit by `light`, exposed for what the model predicts.
    fn lit(&mut self, name: &str, light: Value, check: &str) {
        let irradiance = predicted_irradiance(&light);
        let cm2 = ACCEPT_TARGET * PI / (self.s1 * ALBEDO * irradiance);
        let mut shot = plane_shot(name, 0, daz_tm(cm2), scene_only(), vec![light], SIZE);
        set(&mut shot, json!({"check": check, "predicted_irradiance": irradiance}));
        self.out.push(shot);
    }

    fn bright(&mut self, name: &str, light: Value) {
        self.lit(name, light, "brightness");
    }

    /// The plane under the sun and sky. Every shot sets every sun-sky property any shot changes: Daz keeps the last value
    /// otherwise.
    fn sky(&mut self, name: &str, day: i64, seconds: i64, latitude: f64, disk: f64) {
        let elevation = sun_elevation(day, seconds as f64, latitude);
        let (total, share) = sky_plane(elevation);
        let pixel = total * (share + disk * (1.0 - share)); // Iray's, per cm2 Factor (measured)
        let sky = props(json!({
            "Environment Mode": "Sun-Sky Only", "Draw Dome": false, "SS Day": day, "SS Time": seconds,
            "SS Latitude": latitude, "SS Sun Disk Intensity": disk,
        }));
        let mut shot = plane_shot(name, 0, daz_tm(ACCEPT_TARGET / pixel), sky, Vec::new(), SIZE);
        set(&mut shot, json!({"check": "colour", "sun_elevation": elevation}));
        self.out.push(shot);
    }
}

fn accept_shots() -> Vec<Value> {
    let mut a = Accept { out: Vec::new(), s1: exposure_scale(&daz_tm(1.0)) };
    let none = || json!({});
    let spot = || cone(60.0, 4.0);
    // every kind of light, two fluxes, two distances
    for (name, kind, more) in [
        ("point", "point", none()), ("spot", "spot", spot()), ("rectangle", "point", shape("Rectangle", 60.0, 20.0)),
        ("disc", "point", shape("Disc", 40.0, 40.0)), ("sphere", "point", shape("Sphere", 30.0, 30.0)),
        ("cylinder", "point", shape("Cylinder", 20.0, 60.0)),
    ] {
        for flux in [1500.0, 6000.0] {
            for height in [100.0, 200.0] {
                a.bright(&format!("{name}-{flux}-{height}"), light(kind, ph(flux, more.clone()), height));
            }
        }
    }
    for flux in [1500.0, 6000.0] {
        a.bright(&format!("distant-{flux}"), light("distant", ph(flux, none()), 100.0));
    }
    a.bright("distant-tilted", tilted("distant", ph(1500.0, none()), 100.0, 45.0));
    // not photometric: Intensity x Intensity Scale
    for (name, kind, scale, more, height) in [
        ("plain-point", "point", 1000.0, none(), 100.0), ("plain-point-200", "point", 1000.0, none(), 200.0),
        ("plain-rectangle", "point", 1000.0, shape("Rectangle", 60.0, 20.0), 100.0),
        ("plain-disc", "point", 1000.0, shape("Disc", 40.0, 40.0), 100.0),
        ("plain-sphere", "point", 1000.0, shape("Sphere", 30.0, 30.0), 100.0),
        ("plain-distant", "distant", 1.0, none(), 100.0),
    ] {
        a.bright(name, light(kind, plain(scale, more), height));
    }
    a.lit("plain-spot", light("spot", plain(1.0, spot()), 100.0), "spot");
    a.lit("plain-spot-wide", light("spot", plain(2.0, cone(90.0, 1.0)), 100.0), "spot");
    a.bright("plain-point-grey", light("point", plain(1000.0, json!({"Color": [0.5, 0.5, 0.5]})), 100.0));
    // close up: which side is Width; Two Sided facing away from the plane; a disc's and a sphere's Height
    let rect = ph(1500.0, shape("Rectangle", 80.0, 20.0));
    a.bright("rectangle-close", light("point", rect.clone(), 30.0));
    a.bright("rectangle-two-sided-up", upward("point", with(&rect, json!({"Two Sided": true})), 30.0));
    a.bright("disc-40x10", light("point", ph(1500.0, shape("Disc", 40.0, 10.0)), 50.0));
    a.bright("sphere-10x40", light("point", ph(1500.0, shape("Sphere", 10.0, 40.0)), 50.0));
    // cylinders: size, length, distance, standing up, not photometric (two sizes: a point light), the emitter seen (Render
    // Emitter: the plane's centre is still the check), Two Sided (not measured before)
    let cylinder = |width, height| shape("Cylinder", width, height);
    let cyl = ph(1500.0, cylinder(20.0, 60.0));
    a.bright("cyl-20x60-400", light("point", cyl.clone(), 400.0));
    a.bright("cyl-40x60-100", light("point", ph(1500.0, cylinder(40.0, 60.0)), 100.0));
    a.bright("cyl-20x120-100", light("point", ph(1500.0, cylinder(20.0, 120.0)), 100.0));
    a.bright("cyl-20x60-50", light("point", cyl.clone(), 50.0));
    a.bright("cyl-standing-150", level("point", cyl.clone(), 150.0));
    a.bright("cyl-plain-100", light("point", plain(1000.0, cylinder(20.0, 60.0)), 100.0));
    a.bright("cyl-plain-10x30", light("point", plain(1000.0, cylinder(10.0, 30.0)), 100.0));
    a.bright("cyl-seen", light("point", with(&cyl, json!({"Render Emitter": true})), 100.0));
    a.lit("cyl-two-sided", light("point", with(&cyl, json!({"Two Sided": true})), 100.0), "approximate");
    // not photometric spots: spread x exponent (Iray: exponent 4 whatever the Beam Exponent)
    for (spread, exponent) in [(30.0, 1.0), (60.0, 20.0), (90.0, 4.0), (120.0, 20.0)] {
        a.lit(&format!("plain-spot-{spread}-{exponent}"), light("spot", plain(1.0, cone(spread, exponent)), 100.0), "spot");
    }
    // spot lights with a Light Geometry: rectangle and disc shine as the spot from every point; a sphere and a cylinder
    // spot are fitted (approximate), a rectangle not photometric
    for (name, more, check) in [
        ("rectangle", shape("Rectangle", 60.0, 20.0), "spot"), ("disc", shape("Disc", 40.0, 40.0), "spot"),
        ("sphere", shape("Sphere", 30.0, 30.0), "approximate"), ("cylinder", cylinder(20.0, 60.0), "approximate"),
    ] {
        a.lit(&format!("spot-{name}"), light("spot", with(&ph(1500.0, spot()), more), 100.0), check);
    }
    // not photometric, Iray renders a spot as the point spot whatever its Light Geometry and Intensity Scale (run
    // 20261209-074450-Light: a rectangle pixel for pixel, Scale 2 as 1); Intensity scales it
    for (name, more) in [
        ("rectangle", shape("Rectangle", 60.0, 20.0)), ("disc", shape("Disc", 40.0, 40.0)),
        ("sphere", shape("Sphere", 30.0, 30.0)), ("scale10", json!({"Intensity Scale": 10.0})),
        ("scale025", json!({"Intensity Scale": 0.25})), ("intensity-half", json!({"Intensity": 0.5})),
    ] {
        a.lit(&format!("plain-spot-{name}"), light("spot", with(&plain(1.0, more), spot()), 100.0), "spot");
    }
    a.lit("spot-rectangle-wide",
        light("spot", with(&ph(1500.0, cone(120.0, 1.0)), shape("Rectangle", 60.0, 20.0)), 100.0), "spot");
    // the spot's cone and falloff
    for (spread, exponent) in [(30.0, 4.0), (60.0, 1.0), (60.0, 20.0), (120.0, 4.0)] {
        a.lit(&format!("spot-{spread}-{exponent}"), light("spot", ph(1500.0, cone(spread, exponent)), 100.0), "spot");
    }
    // colour: three temperatures, a tint, grey, Intensity
    for kelvin in [2700.0, 6500.0, 9000.0] {
        a.lit(&format!("temperature-{kelvin}"), light("point", ph(1500.0, json!({"Temperature": kelvin})), 100.0), "colour");
    }
    a.lit("color-tint", light("point", ph(1500.0, json!({"Color": [1.0, 0.5, 0.25]})), 100.0), "colour");
    a.bright("color-grey", light("point", ph(1500.0, json!({"Color": [0.5, 0.5, 0.5]})), 100.0));
    a.bright("intensity-half", light("point", ph(1500.0, json!({"Intensity": 0.5})), 100.0));
    // IES: a ring and a flat profile, two fluxes, the plain mode (what Iray scales a profile to)
    for (name, flux, profile) in [("ies", 1500.0, "ies"), ("ies-6000", 6000.0, "ies"), ("ies-flat", 1500.0, "flat"),
                                  ("ies-flat-6000", 6000.0, "flat")] {
        a.bright(name, light("point", ph(flux, json!({"Light Profile": profile})), 100.0));
    }
    a.bright("ies-flat-plain", light("point", plain(1000.0, json!({"Light Profile": "flat"})), 100.0));
    // the dome: the plane under it (its strength and tint), the map's directions, the tone mapper
    for (name, intensity, more, check) in [
        ("calib", 1.0, none(), "brightness"),
        ("calib-tint", 0.5, json!({"Environment Tint": [1.0, 0.5, 0.25]}), "colour"),
    ] {
        let dome = with(&dome_only(json!({"Environment Intensity": intensity})), more);
        let tm = daz_tm(ACCEPT_TARGET / (a.s1 * ALBEDO * intensity));
        let mut shot = plane_shot(name, 0, tm, dome, Vec::new(), SIZE);
        set(&mut shot, json!({"check": check}));
        a.out.push(shot);
    }
    for (name, changed) in [
        ("tm-iso200", json!({"Film ISO": 200.0})), ("tm-shutter64", json!({"Shutter Speed": 64.0})),
        ("tm-fstop4", json!({"Aperture": 4.0})), ("tm-off", json!({"Tone Mapping Enable": false})),
        ("tm-iso0", json!({"Film ISO": 0.0, "Shutter Speed": 1.0, "Aperture": 1.0})),
        ("tm-iso0-daz", json!({"Film ISO": 0.0})),
    ] {
        let tm = with(&daz_tm(1.0), changed);
        let intensity = ACCEPT_TARGET / (exposure_scale(&tm) * ALBEDO);
        let mut shot = plane_shot(name, 0, tm, dome_only(json!({"Environment Intensity": intensity})), Vec::new(), 32);
        set(&mut shot, json!({"check": "brightness"}));
        a.out.push(shot);
    }
    let domes = [
        ("rot0", none()), ("rot90x30", json!({"Dome Rotation": 90.0, "Dome Orientation X": 30.0})),
        ("orientxyz", json!({"Dome Orientation X": 30.0, "Dome Orientation Y": 60.0, "Dome Orientation Z": 40.0})),
    ];
    // the map reaches 0.9 in a channel: kept under Iray's clipping
    for mut shot in dome_view_shots(&domes, &daz_tm(0.8 / a.s1)) {
        set(&mut shot, json!({"check": "dome"}));
        a.out.push(shot);
    }
    // the sun and sky (dbb_format's sky_world): the plane at the times its SKY_TABLE was measured at (noon, 9:00, a March
    // day, a June day), at elevations between its rows (3-85 degrees, other days and latitudes), the sky alone (SS Sun Disk
    // Intensity 0) and half the sun
    a.sky("sky-plane-noon", MARCH, 43200, SKY_LAT, 1.0);
    a.sky("sky-plane-9am", MARCH, 32400, SKY_LAT, 1.0);
    for (day, tenths) in [(MARCH, &[85, 100, 110, 140, 160, 175][..]), (JUNE, &[90, 110, 135])] {
        for h in tenths {
            a.sky(&format!("sky-{day}-{h:03}"), day, h * 360, SKY_LAT, 1.0);
        }
    }
    for (target, day, latitude) in [
        (3.0, MARCH, SKY_LAT), (5.5, MARCH, SKY_LAT), (8.5, MARCH, SKY_LAT), (14.0, MARCH, SKY_LAT), (25.0, MARCH, SKY_LAT),
        (47.0, JUNE, SKY_LAT), (67.0, JUNE, SKY_LAT), (85.0, JUNE, 26.0),
    ] {
        a.sky(&format!("sky-v-{target}"), day, sun_time(target, day, latitude), latitude, 1.0);
    }
    for (target, day) in [(5.5, MARCH), (25.0, MARCH), (67.0, JUNE)] {
        a.sky(&format!("sky-only-{target}"), day, sun_time(target, day, SKY_LAT), SKY_LAT, 0.0);
    }
    a.sky("sky-half-47", JUNE, sun_time(47.0, JUNE, SKY_LAT), SKY_LAT, 0.5);
    // emission (the plate is exported too: its material carries it); lm and W are spread over its area
    let area = (PLATE / 100.0) * (PLATE / 100.0);
    for (name, unit, amount, kelvin) in [
        ("emission-cd", "cd/m^2", 1000.0, 6500.0), ("emission-kcd", "kcd/m^2", 2.0, 6500.0),
        ("emission-lm", "lm", 40.0, 6500.0), ("emission-w", "W", 3.0, 6500.0), ("emission-2700", "cd/m^2", 1000.0, 2700.0),
    ] {
        let (strength, per_area) = lights::emission_strength(Some(unit), Num::Float(amount), Num::Float(15.0));
        let strength = strength.expect("a known unit").f();
        let radiance = if per_area { strength / area } else { strength };
        a.out.push(json!({
            "name": format!("{name}@0"), "group": name, "level": 0, "camera": plate_camera(), "plane": false,
            "emitter": {"Luminance Units": unit, "Luminance": amount, "Luminous Efficacy": 15.0,
                        "Emission Temperature": kelvin},
            "environment": scene_only(), "tonemapper": daz_tm(ACCEPT_TARGET / (a.s1 * radiance)), "lights": [], "size": 32,
            "check": if kelvin == 6500.0 { "brightness" } else { "colour" },
        }));
    }
    a.out
}

// ---------------------------------------------------------------- the tone mapper's curve

/// Swatches across and down, each SWATCH pixels of tones.hdr wide (7 degrees), around what a camera that is not turned
/// looks at: u 0.25, v 0.5.
const GRID: usize = 5;
const SWATCH: usize = 10;
const TONES: (usize, usize) = (512, 256);
/// What the exposure makes of each swatch: greys, then skin and strong colours.
const SWATCHES: [Point; GRID * GRID] = [
    [0.0; 3], [0.01; 3], [0.02; 3], [0.05; 3], [0.1; 3], [0.18; 3], [0.3; 3], [0.5; 3], [0.7; 3], [0.9; 3], [1.0; 3],
    [1.4; 3], [2.0; 3], [5.0; 3], [0.35; 3], [0.6, 0.36, 0.26], [0.3, 0.14, 0.09], [0.9, 0.62, 0.5], [0.7, 0.05, 0.04],
    [0.05, 0.4, 0.08], [0.04, 0.09, 0.6], [0.8, 0.7, 0.1], [1.5, 0.9, 0.6], [0.12, 0.05, 0.03], [0.02, 0.05, 0.12],
];

/// tones.hdr at a pixel, for an exposure of `scale`.
fn tone_colour(col: usize, row: usize, scale: f64) -> Point {
    let cell = |at: usize, centre: usize| (at + GRID * SWATCH / 2).checked_sub(centre).map(|d| d / SWATCH).filter(|c| *c < GRID);
    match (cell(col, TONES.0 / 4), cell(row, TONES.1 / 2)) {
        (Some(x), Some(y)) => SWATCHES[y * GRID + x].map(|v| v / scale),
        _ => [0.18 / scale; 3],
    }
}

/// tones.hdr seen from its centre, under Daz's own tone mapping now, the one before Daz Studio 6 and three others.
fn tone_shots() -> Vec<Value> {
    let swatches: Vec<Value> = SWATCHES.iter().enumerate().map(|(i, c)| {
        // degrees to the right of and above where the camera looks
        let at = |n: usize| (n as f64 - (GRID - 1) as f64 / 2.0) * SWATCH as f64 * 360.0 / TONES.0 as f64;
        json!({"right": at(i % GRID), "up": -at(i / GRID), "exposed": c})
    }).collect();
    [("daz6", 1.0, 0.0, 2.2), ("older", 0.25, 0.2, 2.2), ("burn", 0.5, 0.0, 2.2), ("crush", 1.0, 0.2, 2.2),
     ("gamma", 0.25, 0.2, 1.8)].into_iter().map(|(name, burn, crush, gamma)| {
        json!({
            "name": format!("tone-{name}@0"), "group": format!("tone-{name}"), "level": 0, "check": "tone",
            "camera": {"pos": [0.0, 0.0, 0.0], "rotate": [0.0, 0.0, 0.0], "focal": 50.0}, "plane": false, "emitter": null,
            "environment": dome_only(json!({"map": "tones", "Environment Intensity": 1.0, "Draw Dome": true})),
            "tonemapper": with(&daz_tm(1.0), json!({"Burn Highlights": burn, "Crush Blacks": crush, "Gamma": gamma})),
            "lights": [], "size": 160, "swatches": swatches,
        })
    }).collect()
}

// ---------------------------------------------------------------- the files

/// dirs.hdr at image coordinates u (0 left .. 1 right), v (0 top .. 1 bottom): red and green trace u round a circle,
/// blue v.
fn dir_colour(u: f64, v: f64) -> Point {
    let a = 2.0 * PI * u;
    [0.5 + 0.4 * cosine(a), 0.5 + 0.4 * sine(a), 0.1 + 0.8 * (1.0 - v)]
}

/// The test profile, cd at vertical angle theta (degrees from the light's axis): a bright ring at 30 degrees.
fn ring_candela(theta: f64) -> f64 {
    if theta > 90.0 {
        return 0.0;
    }
    let t = (theta - 30.0) / 8.0;
    200.0 + 800.0 * exp(-(t * t)).expect("a power")
}

fn write_ies(path: &Path, candela: impl Fn(f64) -> f64) {
    let angles: Vec<u32> = (0..=180).step_by(5).collect();
    let line = |values: Vec<String>| values.join(" ");
    // one lamp, absolute photometry (-1 lm), multiplier 1, type C, metres, no luminous opening
    write(path, format!(
        "IESNA:LM-63-2002\n[TEST] generated by cargo xtask accept make-job light (plan item 19.2)\n\
         [MANUFAC] Ropeway tests\nTILT=NONE\n1 -1 1 {} 1 1 2 0 0 0\n1 1 100\n{}\n0\n{}\n",
        angles.len(),
        line(angles.iter().map(u32::to_string).collect()),
        line(angles.iter().map(|&a| format!("{:.3}", candela(f64::from(a)))).collect()),
    ));
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let (followup, accept) = (take_flag(&mut args, "--followup"), take_flag(&mut args, "--accept"));
    let tones = take_flag(&mut args, "--tones");
    let Ok(only) = take_only(&mut args) else {
        return usage();
    };
    match args.as_slice() {
        [out] if !out.starts_with("--") && u8::from(followup) + u8::from(accept) + u8::from(tones) < 2 => {
            make(&folder(out), followup, accept, tones, only)
        }
        _ => usage(),
    }
}

fn make(out: &Path, followup: bool, accept: bool, tones: bool, mut only: Option<Vec<String>>) -> u8 {
    fs::create_dir_all(out).unwrap_or_else(|e| panic!("{}: {e}", out.display()));
    let file = |name: &str| out.join(name);
    write_constant_hdr(&file("uniform.hdr"));
    // no line starts with 2, 2: red is at least 0.1
    let (width, height) = (128, 64);
    write_hdr(&file("dirs.hdr"), width, height, |col, row| {
        dir_colour((col as f64 + 0.5) / width as f64, (row as f64 + 0.5) / height as f64)
    });
    let scale = exposure_scale(&daz_tm(1.0));
    write_hdr(&file("tones.hdr"), TONES.0, TONES.1, |col, row| tone_colour(col, row, scale));
    let x = PLANE / 2.0;
    quad([[-x, 0.0, x], [x, 0.0, x], [x, 0.0, -x], [-x, 0.0, -x]]).write(&file("plane.obj"));
    plate(PLATE).write(&file("plate.obj"));
    write_ies(&file("ring.ies"), ring_candela);
    write_ies(&file("flat.ies"), |_| 100.0); // cd in every direction (1257 lm)

    let group = |s: &Value| text(&s["group"]).to_string();
    let mut shots =
        if accept { accept_shots() } else if tones { tone_shots() } else { [tonemapper_shots(), light_shots(), dome_shots(), followup_shots()].concat() };
    if followup {
        // the second run: the calibration and followup_shots() only
        let calibration = shots.iter().map(group).filter(|g| g.starts_with("calib"));
        only = Some(calibration.chain(followup_shots().iter().map(group)).collect());
    }
    let wanted = |name: &str| only.as_ref().is_none_or(|names| names.iter().any(|n| n == name));
    shots.retain(|s| wanted(text(&s["group"])));
    let emission = if !accept && !tones && wanted("emission") { emission() } else { Value::Null };
    let said = format!("{} shots and {} emission groups", shots.len(), if emission.is_null() { "no" } else { "the" });
    let named = |name: &str| slashes(&file(name));
    let job = write_job(out, &json!({
        "files": {"uniform": named("uniform.hdr"), "dirs": named("dirs.hdr"),
                  "tones": named("tones.hdr"), "plane": named("plane.obj"),
                  "plate": named("plate.obj"), "ies": named("ring.ies"), "flat": named("flat.ies")},
        "uber": uber_preset(),
        "plane": uber_plain(),
        "plateAt": PLATE_AT,
        "maxSamples": 256,
        "maxTimeSec": 60,
        "shots": shots,
        "emission": emission,
        "export": accept || tones, // each shot exported as a package (tests/blender/light_compare.py, tone_compare.py)
    }));
    println!("{said}: {}", job.display());
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;
    use std::collections::HashSet;

    fn near(a: f64, b: f64) -> bool {
        (a - b).abs() < 1e-9 * b.abs().max(1.0)
    }

    #[test]
    fn every_shot_has_its_own_name() {
        for shots in [accept_shots(), tone_shots(), [tonemapper_shots(), light_shots(), dome_shots(), followup_shots()].concat()] {
            let names: HashSet<&str> = shots.iter().map(|s| text(&s["name"])).collect();
            assert_eq!(names.len(), shots.len());
        }
        assert_eq!(accept_shots().len(), 133); // as acceptance-transfer.md has it
    }

    #[test]
    fn a_swatch_is_where_its_shot_says() {
        let shot = &tone_shots()[0];
        for (i, s) in shot["swatches"].as_array().unwrap().iter().enumerate() {
            let px = |key: &str| super::super::num(&s[key]) * TONES.0 as f64 / 360.0;
            let (col, row) = (128.0 + px("right"), 128.0 - px("up"));
            assert_eq!(tone_colour(col as usize, row as usize, 1.0), SWATCHES[i]);
        }
        assert_eq!(tone_colour(0, 0, 1.0), [0.18; 3]);
    }

    #[test]
    fn a_light_points_where_its_rotation_turns_it() {
        // a light's -Z after a turn by `x` degrees about X: (0, sin x, -cos x)
        let p = || ph(1500.0, json!({}));
        for l in [light("point", p(), 100.0), tilted("distant", p(), 100.0, 45.0), upward("spot", p(), 30.0), level("point", p(), 1.0)] {
            let x = super::super::num(&l["rotate"][0]).to_radians();
            for (i, want) in [0.0, x.sin(), -x.cos()].into_iter().enumerate() {
                assert!((super::super::num(&l["dir"][i]) - want).abs() < 1e-12, "{l}");
            }
        }
    }

    #[test]
    fn predicted_light_falls_with_the_distance_and_faces_the_plane() {
        let p = |more| ph(1500.0, more);
        let at = |height| predicted_irradiance(&light("point", p(json!({})), height));
        assert!(near(at(100.0), 4.0 * at(200.0)) && at(100.0) > 0.0);
        let rect = |more| with(&p(shape("Rectangle", 80.0, 20.0)), more);
        let up = |more| predicted_irradiance(&upward("point", rect(more), 30.0));
        assert_eq!(up(json!({})), 0.0);
        assert!(up(json!({"Two Sided": true})) > 0.0);
        let straight = predicted_irradiance(&light("distant", p(json!({})), 100.0));
        assert!(near(predicted_irradiance(&tilted("distant", p(json!({})), 100.0, 60.0)), straight / 2.0));
    }

    #[test]
    fn the_sun_is_found_at_its_elevation() {
        for (target, day, latitude) in [(5.5, MARCH, SKY_LAT), (85.0, JUNE, 26.0)] {
            let t = sun_time(target, day, latitude);
            assert!((sun_elevation(day, t as f64, latitude) - target).abs() < 0.01, "{target}: {t}");
        }
        // the table's rows and the middle of two
        assert_eq!((sky_plane(1.0), sky_plane(90.0)), ((0.345, 0.993), (2.729, 0.205)));
        let (pixel, share) = sky_plane(3.0);
        assert!(near(pixel, 0.3595) && near(share, 0.978));
    }

    #[test]
    fn a_tone_mapper_variant_is_set_last() {
        let shots = tonemapper_shots();
        let tm = &shots.iter().find(|s| s["group"] == "tm-shutter64").unwrap()["tonemapper"];
        let (last, value) = tm.as_object().unwrap().iter().next_back().unwrap();
        assert_eq!((last.as_str(), value, tm.as_object().unwrap().len()), ("Shutter Speed", &json!(64.0), 10));
    }

    #[test]
    fn a_job_holds_the_groups_asked_for() {
        let dir = TempDir::new("xtask-light-").unwrap();
        let out = dir.path().to_string_lossy().into_owned();
        let run = |more: &[&str]| main(&[&[out.as_str()], more].concat().iter().map(|s| s.to_string()).collect::<Vec<_>>());
        let job = || super::super::read(dir.path().join("job.json"));
        let groups = |job: &Value| -> HashSet<String> {
            job["shots"].as_array().unwrap().iter().map(|s| text(&s["group"]).to_string()).collect()
        };
        assert_eq!(run(&["--only", "calib,emission"]), 0);
        assert_eq!((groups(&job()), job()["emission"].is_null()), (HashSet::from(["calib".to_string()]), false));
        assert_eq!(run(&["--followup"]), 0);
        let seen = groups(&job());
        assert!(seen.contains("calib-sky") && seen.contains("spot-bd1") && !seen.contains("point-1500-100"));
        assert!(job()["emission"].is_null() && job()["export"] == false);
        // 37 angles from 0 to 180; the ring's 1000 cd at 30 degrees, nothing above 90
        let ies = fs::read_to_string(dir.path().join("ring.ies")).unwrap();
        let candela: Vec<&str> = ies.lines().last().unwrap().split(' ').collect();
        assert_eq!((candela.len(), candela[6], candela[19]), (37, "1000.000", "0.000"));
        assert_eq!((run(&["--accept", "--followup"]), run(&["--only"]), main(&[])), (2, 2, 2));
    }
}
