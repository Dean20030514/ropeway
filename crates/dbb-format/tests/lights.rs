// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Lights, dome, sky and tone mapping against what Iray and Cycles rendered.

// Plan item 19.2. Iray: tests/daz/light_compare.dsa (DS 6.26, runs 20261209-051337 and -052318) and
// `accept daz-check light-fit`; Cycles: tests/blender/light_units.py.

mod common;

use common::*;
use dbb_format::lights::{self as L, Dict, M3, Out};
use dbb_format::num::{self, Float, Int, PI};
use serde_json::{Value, json};

// Iray's light temperature colours (luminance 1), and Cycles' light temperature_color (5.2 and 5.3 alike)
const IRAY_TEMPERATURE: [(i64, [f64; 3]); 4] = [
    (2700, [1.926, 0.806, 0.191]),
    (4000, [1.415, 0.924, 0.531]),
    (6500, [1.048, 0.982, 1.036]),
    (9000, [0.903, 0.994, 1.343]),
];
const BLENDER_TEMPERATURE: [(i64, [f64; 3]); 4] = [
    (2700, [1.935, 0.8035, 0.1917]),
    (4000, [1.414, 0.924, 0.534]),
    (6500, [1.0426, 0.984, 1.035]),
    (9000, [0.904, 0.994, 1.343]),
];

/// a view direction, and the (u, v) of the colour seen at the image centre
type View = ([i64; 3], f64, f64);

// where a camera at the dome's centre looking along a world axis saw the test map ((u, v) of the colour at the image
// centre): dome settings (rotation, orientation) -> [(view direction, u, v)]
const DOME_VIEWS: [(f64, [f64; 3], &[View]); 5] = [
    (0.0, [30.0, 60.0, 0.0], &[
        ([1, 0, 0], 0.667, 0.5), ([0, 1, 0], 0.417, 0.168), ([0, 0, 1], 0.917, 0.333),
        ([-1, 0, 0], 0.167, 0.5), ([0, -1, 0], 0.917, 0.832), ([0, 0, -1], 0.417, 0.665),
    ]),
    (0.0, [0.0, 0.0, 40.0], &[
        ([1, 0, 0], 0.5, 0.724), ([0, 1, 0], 0.5, 0.223), ([0, 0, 1], 0.75, 0.5),
        ([-1, 0, 0], 0.001, 0.276), ([0, -1, 0], 0.001, 0.776), ([0, 0, -1], 0.25, 0.5),
    ]),
    (0.0, [30.0, 60.0, 40.0], &[
        ([1, 0, 0], 0.73, 0.687), ([0, 1, 0], 0.581, 0.268), ([0, 0, 1], 0.917, 0.333),
        ([-1, 0, 0], 0.23, 0.311), ([0, -1, 0], 0.082, 0.73), ([0, 0, -1], 0.416, 0.666),
    ]),
    (90.0, [0.0, 0.0, 0.0], &[
        ([1, 0, 0], 0.25, 0.5), ([0, 0, 1], 0.5, 0.5), ([-1, 0, 0], 0.75, 0.5), ([0, 0, -1], 0.001, 0.5),
    ]),
    (90.0, [30.0, 0.0, 0.0], &[
        ([1, 0, 0], 0.25, 0.665), ([0, 1, 0], 0.25, 0.168), ([0, 0, 1], 0.5, 0.5),
        ([-1, 0, 0], 0.75, 0.333), ([0, -1, 0], 0.75, 0.832), ([0, 0, -1], 0.001, 0.5),
    ]),
];

// ------------------------------------------------------------------ helpers

/// assertAlmostEqual(a, b, places=places): |a - b| < 0.5 x 10^-places
#[track_caller]
fn almost(a: f64, b: f64, places: i32) {
    assert!(a == b || (a - b).abs() < 0.5 * 10f64.powi(-places), "{a} vs {b} (places {places})");
}

/// Python's `round(x, n)` of a float
fn py_round(x: f64, n: usize) -> f64 {
    num::fixed(x, n).parse().unwrap()
}

/// `rec.update(kw)`
fn update(mut rec: Value, kw: Value) -> Value {
    let m = rec.as_object_mut().unwrap();
    for (k, v) in kw.as_object().unwrap() {
        m.insert(k.clone(), v.clone());
    }
    rec
}

/// The Python test's `light(**kw)`: `synth.light("L", synth.look_at([0.0, 100.0, 0.0], [0.0, 0.0, 1.0]))` (printed
/// as JSON by `python -I -c "...; print(json.dumps(synth.light(...)))"` from the repository root) without the keys
/// lights.rs never reads (id, name, label, parent, world_matrix, illumination, render_emitter,
/// portal), updated with `kw`; a light that is not a spot loses spread_angle and beam_exponent. Like the Python test,
/// some cases set `scale`, which is not a record key (Intensity Scale is `intensity_scale`): nothing reads it.
fn light(kw: Value) -> Value {
    let base = json!({"kind": "point", "color": [1.0, 1.0, 1.0], "intensity": 1.0, "intensity_scale": 1000.0,
        "photometric": true, "flux": 1500.0, "temperature": 6500.0, "shape": "point", "width": 10.0, "height": 10.0,
        "two_sided": false});
    let mut rec = update(base, kw);
    let m = rec.as_object_mut().unwrap();
    if m["kind"] != "spot" {
        m.remove("spread_angle");
        m.remove("beam_exponent");
    }
    rec
}

/// `synth.environment(rotation=rotation, orientation=orientation)`: its keys dome_matrix reads (the record also has
/// mode, intensity, tint, map, draw_dome and sun_sky)
fn environment(rotation: f64, orientation: [f64; 3]) -> Value {
    json!({"rotation": rotation, "orientation": orientation})
}

/// `synth.sun_sky(time=time, sun_node=sun_node)` (Daz's defaults; printed as JSON by
/// `json.dumps(synth.sun_sky(...))`), without `haze`, which lights.rs never reads
fn sun_sky(time: f64, sun_node: Value) -> Value {
    json!({"latitude": 40.764259338378906, "longitude": -111.89722442626953, "day": 2457092, "time": time,
        "utc_offset": -6.0, "sun_node": sun_node, "multiplier": 0.10132, "sun_disk_intensity": 1.0})
}

/// `dict(synth.tone_mapping(), **change)` (printed as JSON by `json.dumps(synth.tone_mapping())`): the keys
/// exposure_scale reads (the record also has burn_highlights, crush_blacks, saturation, vignetting and gamma)
fn tone_mapping(change: Value) -> Value {
    let tm = json!({"enabled": true, "film_iso": 100.0, "shutter_speed": 128.0, "f_stop": 8.0, "cm2_factor": 1.0});
    update(tm, change)
}

/// `d[k]`
#[track_caller]
fn out<'a>(d: &'a Dict, k: &str) -> &'a Out {
    d.get(k).unwrap_or_else(|| panic!("KeyError: {k} in {d:?}"))
}

/// `d[k]` as a number (Python's `==` compares an int and a float by value)
#[track_caller]
fn fl(d: &Dict, k: &str) -> f64 {
    match out(d, k) {
        Out::F(x) => *x,
        Out::N(n) => n.f(),
        Out::Val(v) if v.is_number() => v.as_f64().unwrap(),
        other => panic!("{k} is {other:?}, not a number"),
    }
}

#[track_caller]
fn st<'a>(d: &'a Dict, k: &str) -> &'a str {
    match out(d, k) {
        Out::Str(s) => s,
        other => panic!("{k} is {other:?}, not a str"),
    }
}

#[track_caller]
fn floats<'a>(d: &'a Dict, k: &str) -> &'a [f64] {
    match out(d, k) {
        Out::Floats(v) => v,
        other => panic!("{k} is {other:?}, not a list of floats"),
    }
}

fn blender(rec: &Value) -> Dict {
    L::blender_light(rec).unwrap()
}

/// `lights.luminance(rgb)` of a list of floats
fn lum(rgb: &[f64]) -> f64 {
    L::luminance([Float(rgb[0]), Float(rgb[1]), Float(rgb[2])])
}

/// The Daz-space direction of an equirectangular map's (u, v) (u 0.5 at +X, 0.25 at -Z; v 0 at +Y).
fn map_direction(u: f64, v: f64) -> [f64; 3] {
    let (phi, lat) = (2.0 * PI * (u - 0.5), PI * (0.5 - v));
    [phi.cos() * lat.cos(), lat.sin(), phi.sin() * lat.cos()]
}

/// degrees between two directions
fn angle(a: &[f64], b: &[f64]) -> f64 {
    let dot: f64 = a.iter().zip(b).map(|(x, y)| x * y).sum();
    let d = dot / (a.iter().map(|x| x * x).sum::<f64>() * b.iter().map(|y| y * y).sum::<f64>()).sqrt();
    num::degrees(d.clamp(-1.0, 1.0).acos())
}

/// Rz Ry Rx of XYZ Euler angles (radians), multiplied with `lights::mul` as the Python test did with `lights._mul`
fn euler_matrix(e: [f64; 3]) -> M3 {
    let [x, y, z] = e;
    let (o, l) = (Int(0), Int(1));
    let rx = [[l, o, o], [o, Float(x.cos()), Float(-x.sin())], [o, Float(x.sin()), Float(x.cos())]];
    let ry = [[Float(y.cos()), o, Float(y.sin())], [o, l, o], [Float(-y.sin()), o, Float(y.cos())]];
    let rz = [[Float(z.cos()), Float(-z.sin()), o], [Float(z.sin()), Float(z.cos()), o], [o, o, l]];
    L::mul(&L::mul(&rz, &ry), &rx)
}

// ------------------------------------------------------------------ tests

#[test]
fn temperature_matches_iray_and_blender() {
    for ((kelvin, iray), (_, blender)) in IRAY_TEMPERATURE.iter().zip(&BLENDER_TEMPERATURE) {
        let rgb = L::temperature_rgb(*kelvin as f64).unwrap();
        almost(L::luminance(f(rgb)), 1.0, 9);
        for ((got, iray), blender) in rgb.iter().zip(iray).zip(blender) {
            assert!((got / iray - 1.0).abs() < 0.01, "{kelvin}: {got} vs Iray {iray}");
            assert!((got / blender - 1.0).abs() < 0.012, "{kelvin}: {got} vs Blender {blender}");
        }
    }
}

#[test]
fn colour_tints_but_never_dims() {
    // measured: Color 0.5 grey lit the plane as white does (photometric and not), a tint only changed the hue
    for photometric in [true, false] {
        let grey = L::light_rgb(&light(json!({"color": [0.5, 0.5, 0.5], "photometric": photometric}))).unwrap();
        almost(lum(&grey), 1.0, 9);
        assert_eq!(
            fl(&blender(&light(json!({"color": [0.5, 0.5, 0.5], "photometric": photometric}))), "energy"),
            fl(&blender(&light(json!({"photometric": photometric}))), "energy"),
            "photometric {photometric}"
        );
    }
    let plain = L::light_rgb(&light(json!({"photometric": false, "temperature": 2700.0}))).unwrap();
    // no temperature without photometric mode
    assert_eq!(plain.iter().map(|c| py_round(*c, 9)).collect::<Vec<_>>(), [1.0, 1.0, 1.0]);
}

#[test]
fn energies_against_iray() {
    // Blender power each light needs, from the plane under Iray (`accept daz-check light-fit`): point watts per lumen
    // 2.0209e-4, rectangle/disc/sphere 5.03-5.09e-5, distant 5.063e-5 per lux; not photometric (Intensity 1): point
    // 0.63 and sphere 0.6297 for Scale 1000, rectangle 60x20 0.1685, distant 5.04e-5 for Scale 1; spot 60/4 centre
    // 18.1 times the point light of the same flux
    let cases = [
        (light(json!({"flux": 1500.0})), 2.0209e-4 * 1500.0, 0.01),
        (light(json!({"flux": 6000.0, "shape": "sphere", "height": 30.0, "width": 30.0})), 5.0e-5 * 6000.0, 0.02),
        (light(json!({"flux": 1500.0, "shape": "rectangle", "width": 60.0, "height": 20.0})), 5.06e-5 * 1500.0, 0.01),
        (light(json!({"flux": 1500.0, "shape": "disc", "width": 40.0, "height": 10.0})), 5.06e-5 * 1500.0, 0.01),
        (light(json!({"kind": "distant", "flux": 1500.0, "scale": 1.0})), 5.063e-5 * 1500.0, 0.005),
        (light(json!({"photometric": false, "scale": 1000.0})), 0.63, 0.015),
        (light(json!({"photometric": false, "scale": 1000.0, "shape": "sphere", "height": 30.0})), 0.6297, 0.015),
        (
            light(json!({"photometric": false, "scale": 1000.0, "shape": "rectangle", "width": 60.0, "height": 20.0})),
            0.1685,
            0.02,
        ),
        (light(json!({"photometric": false, "kind": "distant", "intensity_scale": 1.0})), 5.04e-5, 0.01),
    ];
    for (rec, want, tol) in &cases {
        let got = fl(&blender(rec), "energy");
        assert!((got / want - 1.0).abs() < *tol, "kind {}, shape {}, photometric {}: {got} vs {want}",
            rec["kind"], rec["shape"], rec["photometric"]);
    }
    let spot = blender(&light(json!({"kind": "spot", "flux": 1500.0, "spread_angle": 60.0, "beam_exponent": 4.0,
        "intensity_scale": 1.0})));
    let point = blender(&light(json!({"flux": 1500.0})));
    // 18.1 with a 2x2 px patch
    let ratio = fl(&spot, "energy") / fl(&point, "energy");
    assert!((ratio / 18.66 - 1.0).abs() < 0.01, "{ratio}");
    almost(num::degrees(fl(&spot, "spot_size")), 60.0, 6);
}

#[test]
fn ies_against_iray() {
    // plan item 19.2's IES shots (run 20261209-061852-Light): a flat 100 cd profile on a 1500 lm point light
    // lights the plane 0.2508 times as much as the light without it (Iray scales a profile to the flux of a
    // physical source; the plain photometric point light is 4 times that); not photometric, the flat profile
    // changes nothing. Cycles turns a file's candela into 4 pi / 177.83 W (intern/cycles/util/ies.cpp), and the
    // shader's factor multiplies the light's own power.
    let flat = "IESNA:LM-63-2002\nTILT=NONE\n1 -1 1 3 1 1 2 0 0 0\n1 1 100\n0 90 180\n0\n100 100 100\n";
    almost(L::ies_flux(flat).unwrap().unwrap(), 400.0 * PI, 6);
    // horizontal angles weighted by their spacing: 0 and 90 (a quadrant) at 100 and 300 cd, 30 between at 200
    let uneven = "IESNA:LM-63-2002\nTILT=NONE\n1 -1 1 3 3 1 2 0 0 0\n1 1 100\n0 90 180\n0 30 90\n\
                  100 100 100\n200 200 200\n300 300 300\n";
    let mean = (100.0 * 15.0 + 200.0 * 45.0 + 300.0 * 30.0) / 90.0;
    almost(L::ies_flux(uneven).unwrap().unwrap(), 4.0 * PI * mean, 6);
    assert_eq!(L::ies_flux(&flat.replace("1 -1 1 3 1 1 2", "1 -1 1 3 1 2 2")).unwrap(), None); // type B
    let cycles = 4.0 * PI / 177.83;
    for (rec, want) in [
        (light(json!({"flux": 1500.0})), 0.2508),
        (light(json!({"flux": 6000.0})), 0.2508),
        (light(json!({"photometric": false, "scale": 1000.0})), 1.0),
    ] {
        let got = 100.0 * cycles * L::ies_scale(flat, &rec).unwrap().unwrap();
        assert!((got / want - 1.0).abs() < 0.01, "photometric {}, flux {}: {got} vs {want}",
            rec["photometric"], rec["flux"]);
    }
}

/// The profile the importer gives the emission of the Blender spot for `rec` (blender/ropeway/lighting.py), `degrees`
/// from its axis.
fn spot_profile(rec: &Value, degrees: f64) -> f64 {
    let b = blender(rec);
    let (edge, c) = (fl(&b, "spot_cos"), degrees.to_radians().cos());
    if c <= edge { 0.0 } else { ((c - edge) / (1.0 - edge)).powf(fl(&b, "beam_exponent")) }
}

#[test]
fn spot_profile_against_iray() {
    // Iray's spot (plane under the light, normalized to the axis): (spread, exponent) -> {degrees: value}
    let measured: [(f64, f64, &[(i64, f64)]); 5] = [
        (60.0, 4.0, &[(9, 0.671), (12, 0.491), (15, 0.330), (21, 0.061), (24, 0.020), (27, 0.001), (30, 0.0)]),
        (60.0, 1.0, &[(9, 0.915), (15, 0.756), (21, 0.500), (24, 0.377), (27, 0.181), (30, 0.004)]),
        (60.0, 20.0, &[(9, 0.141), (12, 0.031)]),
        (120.0, 4.0, &[(9, 0.910), (15, 0.775), (21, 0.570), (27, 0.378), (33, 0.226), (39, 0.096), (45, 0.028)]),
        (30.0, 4.0, &[(12, 0.019)]),
    ];
    for (spread, e, points) in measured {
        let rec = light(json!({"kind": "spot", "spread_angle": spread, "beam_exponent": e}));
        for &(deg, want) in points {
            let got = spot_profile(&rec, deg as f64);
            assert!((got - want).abs() < 0.035, "spread {spread}, exponent {e}, angle {deg}: {got} vs {want}");
        }
    }
}

#[test]
fn plain_spot_ignores_beam_exponent() {
    // Iray (run 20261209-071125-Light): a non-photometric spot's centre and profile are the same for exponents 1,
    // 4 and 20 at spreads 30-120 degrees; Cycles matched them all with exponent 4 (centre 1.003-1.013)
    let plain = |e: f64| {
        light(json!({"kind": "spot", "photometric": false, "intensity_scale": 1.0, "spread_angle": 90.0,
            "beam_exponent": e}))
    };
    for e in [1.0, 20.0] {
        assert_eq!(fl(&blender(&plain(e)), "beam_exponent"), 4.0, "exponent {e}");
        assert_eq!(fl(&blender(&plain(e)), "energy"), fl(&blender(&plain(4.0)), "energy"), "exponent {e}");
        assert_eq!(spot_profile(&plain(e), 20.0), spot_profile(&plain(4.0), 20.0), "exponent {e}");
    }
    let photometric = light(json!({"kind": "spot", "spread_angle": 90.0, "beam_exponent": 20.0}));
    assert_eq!(fl(&blender(&photometric), "beam_exponent"), 20.0);
}

#[test]
fn plain_spot_ignores_scale_and_shape() {
    // Iray (acceptance run 20261209-074450-Light): Intensity Scale 2 lit the plane as 1 did (Cycles twice as
    // bright, the profile alike), a rectangle spot rendered pixel for pixel as the point spot
    let plain = |kw: Value| {
        let rec = json!({"kind": "spot", "photometric": false, "intensity": 1.0, "intensity_scale": 1.0,
            "spread_angle": 60.0});
        light(update(rec, kw))
    };
    let base = blender(&plain(json!({})));
    for kw in [
        json!({"intensity_scale": 2.0}),
        json!({"shape": "rectangle", "width": 60.0, "height": 20.0}),
        json!({"shape": "disc", "width": 40.0, "height": 40.0}),
        json!({"shape": "sphere", "width": 30.0, "height": 30.0}),
    ] {
        let b = blender(&plain(kw.clone()));
        assert_eq!(
            (st(&b, "type"), fl(&b, "energy"), b.get("radius"), out(&b, "spot_area")),
            (st(&base, "type"), fl(&base, "energy"), Some(out(&base, "radius")), &Out::Bool(false)),
            "{kw}"
        );
    }
    assert_eq!(st(&base, "type"), "SPOT");
    almost(fl(&blender(&plain(json!({"intensity": 0.5}))), "energy"), fl(&base, "energy") / 2.0, 7);
}

#[test]
fn spot_with_a_shape_is_an_area_light() {
    // every point of Iray's rectangle or disc spot shines as the spot does (run 20261209-071125-Light: an area
    // light with the spot's profile over cos t, centre 1.000-1.005, profile within 5%); a sphere or cylinder spot
    // as a rectangle at a fitted share of the power (within 4% at 60 degrees, exponent 4, 100 cm)
    let spot = json!({"kind": "spot", "flux": 1500.0, "spread_angle": 60.0, "beam_exponent": 4.0});
    let point = blender(&light(spot.clone()));
    assert_eq!((st(&point, "type"), fl(&point, "radius")), ("SPOT", 0.0));
    for (shape, w, h, area, size, power) in [
        ("rectangle", 60.0, 20.0, "RECTANGLE", (0.6, 0.2), 1.0),
        ("disc", 40.0, 40.0, "DISK", (0.4, 0.4), 1.0),
        ("sphere", 30.0, 30.0, "RECTANGLE", (0.3, 0.3), 0.93),
        ("cylinder", 20.0, 60.0, "RECTANGLE", (0.2, 0.6), 0.87),
    ] {
        let b = blender(&light(update(json!({"shape": shape, "width": w, "height": h}), spot.clone())));
        let got = (st(&b, "type"), st(&b, "shape"), out(&b, "spot_area"));
        assert_eq!(got, ("AREA", area, &Out::Bool(true)), "{shape}");
        almost(fl(&b, "size"), size.0, 7);
        almost(fl(&b, "size_y"), size.1, 7);
        assert_eq!((fl(&b, "spot_cos"), fl(&b, "beam_exponent")), (fl(&point, "spot_cos"), 4.0), "{shape}");
        // on its axis an area light of power P shines P / pi, a spot light P / (4 pi)
        almost(fl(&b, "energy") / PI / (fl(&point, "energy") / (4.0 * PI)), power, 7);
        assert_eq!(*out(&b, "approximate") != Out::None, power != 1.0, "{shape}");
    }
}

#[test]
fn cylinder_is_an_open_tube() {
    // Iray's cylinder light (runs 20261209-071125 and -072751-Light): an open tube along the light's X, 2 x Width
    // long and Height across, its flux shining out of its side; Cycles' emitting tube within 1% at 50-400 cm,
    // 20x60 to 40x120 cm, lying and standing. Not photometric: a point light of that candela below it (within
    // 1.2%, whatever its size)
    let b = blender(&light(json!({"flux": 1500.0, "shape": "cylinder", "width": 20.0, "height": 60.0})));
    assert_eq!(st(&b, "type"), "TUBE");
    almost(fl(&b, "length"), 0.4, 7);
    almost(fl(&b, "diameter"), 0.6, 7);
    almost(fl(&b, "energy"), L::LUX * 1500.0, 7);
    assert_eq!(out(&b, "approximate"), &Out::None);
    let plain = blender(&light(json!({"photometric": false, "intensity_scale": 1000.0, "shape": "cylinder",
        "width": 20.0, "height": 60.0})));
    let point = blender(&light(json!({"photometric": false, "intensity_scale": 1000.0})));
    assert_eq!(
        (st(&plain, "type"), fl(&plain, "radius"), fl(&plain, "energy")),
        ("POINT", 0.0, fl(&point, "energy"))
    );
}

#[test]
fn sky_against_iray() {
    // Iray's sky and sun over Blender's, per channel, at the elevations measured (runs 20261209-071125, -072751,
    // -073438-Light); linear between them, held beyond
    assert_eq!(L::sky_ratios(Float(39.93)), (vec![2.607, 2.353, 2.428], vec![0.728, 0.817, 0.870]));
    let (sky, sun) = L::sky_ratios(Float((39.93 + 44.96) / 2.0));
    almost(sky[0], (2.607 + 2.500) / 2.0, 7);
    almost(sun[2], (0.870 + 0.876) / 2.0, 7);
    assert_eq!(L::sky_ratios(Float(-5.0)), L::sky_ratios(Float(2.0)));
    assert_eq!(L::sky_ratios(Float(95.0)), L::sky_ratios(Float(88.0)));
    // the world for a SunSky record: the sun where it is, its disc's share scaled by SS Sun Disk Intensity
    let mut rec = sun_sky(43200.0, Value::Null);
    let w = L::sky_world(&rec).unwrap();
    let elevation = num::degrees(fl(&w, "elevation"));
    assert!((elevation - 39.93).abs() <= 0.05, "{elevation}");
    assert_eq!(fl(&w, "strength"), L::sky_strength(&rec).unwrap());
    let half = L::sky_world(&update(rec.clone(), json!({"sun_disk_intensity": 0.5}))).unwrap();
    assert_eq!(floats(&half, "sky_rgb"), floats(&w, "sky_rgb"));
    assert_eq!(floats(&half, "sun_rgb").iter().map(|c| 2.0 * c).collect::<Vec<_>>(), floats(&w, "sun_rgb"));
    // a record without it (format 0.12 before it was added): 1
    rec.as_object_mut().unwrap().remove("sun_disk_intensity");
    assert_eq!(floats(&L::sky_world(&rec).unwrap(), "sun_rgb"), floats(&w, "sun_rgb"));
}

#[test]
fn dome_directions() {
    for (rotation, orientation, views) in DOME_VIEWS {
        let m = L::dome_matrix(&environment(rotation, orientation)).unwrap();
        for &(view, u, v) in views {
            let got: Vec<f64> = (0..3).map(|r| num::sum((0..3).map(|k| m[r][k] * Int(view[k]))).f()).collect();
            let a = angle(&got, &map_direction(u, v));
            assert!(a < 2.5, "rotation {rotation}, orientation {orientation:?}, view {view:?}: {a} degrees");
        }
    }
}

#[test]
fn dome_mapping_is_the_dome_matrix_in_blender_axes() {
    let env = environment(75.0, [30.0, 60.0, 40.0]);
    let c = L::C.map(|r| r.map(Float));
    let ct = L::CT.map(|r| r.map(Float));
    let want = L::mul(&L::mul(&c, &L::dome_matrix(&env).unwrap()), &ct);
    let got = euler_matrix(L::dome_mapping(&env).unwrap());
    for r in 0..3 {
        for k in 0..3 {
            almost(got[r][k].f(), want[r][k].f(), 9);
        }
    }
    let zero = L::dome_mapping(&environment(0.0, [0.0, 0.0, 0.0])).unwrap();
    assert_eq!(zero.map(|a| py_round(a, 12)), [0.0, 0.0, 0.0]);
}

#[test]
fn sky_rotation() {
    // Blender's sky (Multiple and Single Scattering, 5.3): sun_rotation 0 puts the sun towards +Y, 90 degrees
    // towards +X (a sky probe: six 90-degree cameras found it at (0.0135, 0.8657, 0.5005) and (0.8657, -0.0135,
    // 0.5005) at elevation 30)
    almost(L::sky_rotation(0.0, 1.0), 0.0, 7);
    almost(L::sky_rotation(1.0, 0.0), PI / 2.0, 7);
    almost(L::sky_rotation(0.0135, 0.8657), num::radians(0.9), 2);
}

#[test]
fn sun_direction() {
    // Iray's sun at Daz's defaults at 12:00 local time: its disc seen at this direction (a 12 mm camera looking up)
    let sky = sun_sky(43200.0, Value::Null);
    let d = fs(&L::sun_direction(&sky).unwrap());
    let a = angle(&d, &[0.4052, 0.6398, 0.653]);
    assert!(a < 1.0, "{d:?}: {a} degrees");
    // -Z down
    let node = json!([[1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, -1.0, 0.0, 0.0], [0.0, 0.0, 0.0, 1.0]]);
    let d = fs(&L::sun_direction(&sun_sky(64800.0, node)).unwrap());
    let a = angle(&d, &[0.0, 1.0, 0.0]);
    assert!(a < 1e-6, "{d:?}: {a} degrees");
}

#[test]
fn exposure_against_iray() {
    // pixel per unit radiance, measured with the tone mapper's curve off (Burn Highlights 1, Crush Blacks 0)
    let cases = [
        (json!({}), 2.688),
        (json!({"film_iso": 200.0}), 5.395),
        (json!({"shutter_speed": 64.0}), 5.395),
        (json!({"cm2_factor": 2.0}), 5.395),
        (json!({"f_stop": 4.0}), 10.785),
        // off: written without gamma, 25/255 at radiance 0.4956e-5 (the plane at dome intensity 1e-5)
        (json!({"enabled": false}), 25.0 / 255.0 / 0.4956e-5),
        // Film ISO 0: the dome seen directly gives 0.4995 at cm^2 Factor 2.5e-5, at 1 s f/1 as at 1/128 s f/8
        (json!({"film_iso": 0.0, "shutter_speed": 1.0, "f_stop": 1.0, "cm2_factor": 2.5e-5}), 19980.0 * 2.5e-5),
        (json!({"film_iso": 0.0, "cm2_factor": 2.5e-5}), 19980.0 * 2.5e-5),
    ];
    for (change, want) in cases {
        let got = L::exposure_scale(&tone_mapping(change.clone())).unwrap().f();
        assert!((got / want - 1.0).abs() < 0.01, "{change}: {got} vs {want}");
    }
    almost(L::exposure(&tone_mapping(json!({}))).unwrap(), 2.688f64.log2(), 9);
}

#[test]
fn emission_units() {
    // radiance per Luminance value on a 0.04 m^2 plate: cd/m^2 1.5955e-5, kcd/m^2 1.5946e-2, cd/ft^2 1.720e-4,
    // cd/cm^2 0.15946, lm 3.97e-4, W 5.958e-3 (efficacy 15) and 1.188e-2 (30)
    let area = 0.04;
    let cases = [
        ("cd/m^2", 15.0, 1.5955e-5),
        ("kcd/m^2", 15.0, 1.5946e-2),
        ("cd/ft^2", 15.0, 1.720e-4),
        ("cd/cm^2", 15.0, 0.15946),
        ("lm", 15.0, 3.97e-4),
        ("W", 15.0, 5.958e-3),
        ("W", 30.0, 1.188e-2),
    ];
    for (units, efficacy, want) in cases {
        let (strength, per_area) = L::emission_strength(Some(units), Float(1.0), Float(efficacy));
        let strength = strength.unwrap().f();
        let got = if per_area { strength / area } else { strength };
        assert!((got / want - 1.0).abs() < 0.01, "{units}, efficacy {efficacy}: {got} vs {want}");
    }
    // efficacy: the Python function's default (15.0, as the binding passes it)
    assert_eq!(L::emission_strength(Some("nits"), Float(1.0), Float(15.0)), (None, false));
}
