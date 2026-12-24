// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check light-fit <run folder> [--json <file>]` (plan item 19.2): what Iray's lights, dome, emission and
//! tone mapper come to in Blender's units, from the renders of tests/daz/light_compare.dsa (its run folder: truth.json
//! and the PNGs). It measures and prints; nothing passes or fails. (was tests/daz/light_fit.py)
//!
//! The unit is the dome: Blender's world strength is the dome's radiance (Environment Intensity times the map), so the
//! grey plane under the uniform dome (calib) gives the plane's albedo, and a light's irradiance on the plane follows
//! from the plane's brightness under it, E = pi * plane / calib in W/m^2 of Blender. From E:
//!   point (and sphere) lights: Blender power P = 4 pi E d^2 (W), spot the same (Blender's spot power is the power of the
//!   point light it is cut from), sun strength = E (W/m^2), area lights from their exact on-axis irradiance;
//!   emission: radiance of the plate seen face on; tone mapper: pixel / radiance, Blender's exposure its log2;
//!   dome: the map's (u, v) the centre of each view shows.
//!
//! Exit code: 0 printed, 2 usage or missing files.

use super::{items, num, nums, read, refuse, run_folder, text, usage};
use crate::live::{at, indented, png_pixels, truthy};
use crate::util::take_value;
use dbb_format::num::{PI, acos, atan2, cos, degrees, float_pow, fmod, log2, sum_f};
use serde_json::{Map, Value, json};
use std::cell::RefCell;
use std::collections::{BTreeMap, HashMap};
use std::fs;
use std::path::{Path, PathBuf};
use std::rc::Rc;

/// Iray's PNGs under the tone mapper's gamma (platform-facts.md "rendering with Iray").
const GAMMA: f64 = 2.2;
/// Linear values above this may be clipped.
const CLIP: f64 = 0.85;

type Colour = [f64; 3];

/// A render as linear colours.
struct Image {
    w: usize,
    h: usize,
    rows: Vec<Vec<Colour>>,
}

fn read_png(path: &Path) -> Image {
    let data = fs::read(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    let (w, h, rows) = png_pixels(&data).unwrap_or_else(|| panic!("{}: not an 8-bit RGB or RGBA PNG", path.display()));
    let linear: Vec<f64> = (0..=255).map(|c| float_pow(f64::from(c) / 255.0, GAMMA).expect("a power")).collect();
    Image { w, h, rows: rows.iter().map(|r| r.iter().map(|p| p.map(|c| linear[usize::from(c)])).collect()).collect() }
}

impl Image {
    /// The mean colour and the largest channel value of the (2r) x (2r) pixels in the middle.
    fn middle(&self, r: usize) -> (Colour, f64) {
        let (cx, cy) = (self.w / 2, self.h / 2);
        let pixels: Vec<Colour> = (cy - r..cy + r).flat_map(|y| (cx - r..cx + r).map(move |x| self.rows[y][x])).collect();
        let mean = [0, 1, 2].map(|k| sum_f(pixels.iter().map(|p| p[k])) / pixels.len() as f64);
        (mean, pixels.iter().flatten().copied().fold(0.0, f64::max))
    }
}

fn luminance(c: Colour) -> f64 {
    0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
}

/// The arc cosine of a cosine that rounding may have put past 1.
fn angle(cosine: f64) -> f64 {
    acos(cosine.clamp(-1.0, 1.0)).expect("a cosine")
}

/// Python's round(x, digits).
fn rounded(x: f64, digits: usize) -> f64 {
    format!("{x:.digits$}").parse().expect("a number")
}

/// A 4x4 matrix's columns: the three axes and the origin.
fn columns(m: &Value) -> [[f64; 3]; 4] {
    let rows: Vec<Vec<f64>> = items(m).iter().map(nums).collect();
    [0, 1, 2, 3].map(|c| [0, 1, 2].map(|r| rows[r][c]))
}

/// World origin and direction of the ray through pixel (px, py) (Frame Width is the image height, square image).
fn pixel_ray(shot: &Value, px: f64, py: f64) -> (Colour, [f64; 3]) {
    let (n, cam) = (num(at(shot, "size")), at(shot, "camera"));
    let [ax, ay, az, o] = columns(at(cam, "matrix"));
    let t = num(at(cam, "frame_width")) / 2.0 / num(at(cam, "focal_length"));
    let x = ((px + 0.5) / n * 2.0 - 1.0) * t;
    let y = (1.0 - (py + 0.5) / n * 2.0) * t;
    (o, [0, 1, 2].map(|i| x * ax[i] + y * ay[i] - az[i]))
}

fn length(v: [f64; 3]) -> f64 {
    sum_f(v.iter().map(|c| c * c)).sqrt()
}

/// The tone mapper's pixels per cd/m^2 factor in a shot.
fn cm2(shot: &Value) -> f64 {
    num(at(at(shot, "tonemapper"), "cm2 Factor"))
}

struct Run {
    folder: PathBuf,
    /// The shots by group, in the order the script made them.
    groups: Vec<(String, Vec<Value>)>,
    images: RefCell<HashMap<String, Rc<Image>>>,
}

/// A group's brightest shot whose centre is not clipped and its centre colour per cm^2 factor; the levels seen.
struct Best<'a> {
    shot: Option<(&'a Value, Colour)>,
    levels: Value,
}

impl Run {
    fn new(folder: &Path) -> Run {
        let mut groups: Vec<(String, Vec<Value>)> = Vec::new();
        for shot in items(at(&read(folder.join("truth.json")), "shots")) {
            let name = text(at(shot, "group"));
            match groups.iter_mut().find(|(n, _)| n == name) {
                Some((_, shots)) => shots.push(shot.clone()),
                None => groups.push((name.into(), vec![shot.clone()])),
            }
        }
        Run { folder: folder.into(), groups, images: RefCell::default() }
    }

    fn image(&self, shot: &Value) -> Rc<Image> {
        let file = text(at(shot, "file"));
        let mut images = self.images.borrow_mut();
        images.entry(file.into()).or_insert_with(|| Rc::new(read_png(&self.folder.join(file)))).clone()
    }

    /// The groups whose name starts with one of `starts`.
    fn named(&self, starts: &[&str]) -> Vec<(&str, &[Value])> {
        let of = |name: &str| starts.iter().any(|s| name.starts_with(s));
        self.groups.iter().filter(|(n, _)| of(n)).map(|(n, shots)| (n.as_str(), shots.as_slice())).collect()
    }

    /// `r`: half the side of the patch looked at (1 for a light: the plane's light falls off).
    fn best(&self, group: &str, r: usize) -> Best<'_> {
        let shots = &self.groups.iter().find(|(n, _)| n == group).unwrap_or_else(|| panic!("no group {group}")).1;
        let (mut best, mut levels) = (None::<(&Value, Colour)>, Vec::new());
        for shot in shots {
            let (mean, peak) = self.image(shot).middle(r);
            levels.push(json!([at(shot, "level"), rounded(luminance(mean), 4), rounded(peak, 3)]));
            if peak < CLIP && best.is_none_or(|(_, c)| luminance(mean) > luminance(c)) {
                best = Some((shot, mean));
            }
        }
        Best { shot: best.map(|(s, c)| (s, c.map(|c| c / cm2(s)))), levels: json!(levels) }
    }
}

/// On-axis irradiance at distance `d` from a uniform Lambertian rectangle of unit radiance (same units).
fn rect_irradiance(width: f64, height: f64, d: f64) -> f64 {
    const N: usize = 200;
    let n = N as f64;
    let mut total = 0.0;
    for i in 0..N {
        let x = (i as f64 + 0.5) / n * width - width / 2.0;
        for j in 0..N {
            let y = (j as f64 + 0.5) / n * height - height / 2.0;
            let r2 = x * x + y * y + d * d;
            total += d * d / (r2 * r2);
        }
    }
    total * (width / n) * (height / n)
}

/// The scale everything is measured in: `per_radiance` pixel per dome radiance per cm^2 factor, `albedo` the plane's,
/// `plane` the plane under radiance 1 per cm^2 factor.
struct Scale {
    per_radiance: f64,
    albedo: f64,
    plane: f64,
}

/// A light's strength in Blender's units from the plane's colour under it.
fn light(entry: &mut Map<String, Value>, shot: &Value, colour: Colour, scale: &Scale) {
    let mut set = |key: &str, value: Value| {
        entry.insert(key.into(), value);
    };
    let rgb = colour.map(|v| PI * v / scale.plane); // Blender W/m^2 on the plane under the light (per channel)
    let e = luminance(rgb);
    set("E", json!(e));
    set("rgb", if e > 0.0 { json!(rgb.map(|c| c / e)) } else { Value::Null });
    let light = &items(at(shot, "lights"))[0];
    let props = at(light, "props");
    let d = num(&at(light, "matrix")[1][3]) / 100.0; // metres above the plane
    set("height_m", json!(d));
    let flux = Some(&props["Flux"]).filter(|f| truthy(f)).map(num);
    let geometry = props.get("Light Geometry").map_or("Point", text);
    if at(light, "class") == "DzDistantLight" {
        let sun = e / cos(angle(-num(&at(light, "minus_z")[1]))).expect("a cosine");
        set("sun_strength", json!(sun));
        if let Some(flux) = flux {
            set("sun_per_lux", json!(sun / flux));
        }
    } else if geometry == "Rectangle" || geometry == "Disc" {
        let (width, height) = (num(at(props, "Width")) / 100.0, num(at(props, "Height")) / 100.0);
        let (area, factor) = if geometry == "Rectangle" {
            (width * height, rect_irradiance(width, height, d))
        } else {
            let r = width / 2.0;
            (PI * r * r, PI * r * r / (r * r + d * d))
        };
        let power = PI * area * (e / factor); // Blender's area light: P = pi A L, one-sided
        set("area_power", json!(power));
        if let Some(flux) = flux {
            set("area_watt_per_lm", json!(power / flux));
        }
    } else {
        let power = 4.0 * PI * e * d * d;
        set("point_power", json!(power));
        if let Some(flux) = flux {
            set("watt_per_lm", json!(power / flux));
        }
    }
    set("photometric", props["Photometric Mode"].clone());
}

/// The light's intensity (as a point light's power) by the angle from its axis in degrees, along the middle row.
fn profile(image: &Image, shot: &Value, scale: &Scale) -> Value {
    let [_, _, _, place] = columns(at(&items(at(shot, "lights"))[0], "matrix"));
    let (row, mut out) = (image.h / 2, BTreeMap::new());
    for px in 0..image.w {
        let (o, dir) = pixel_ray(shot, px as f64, row as f64);
        if dir[1] >= 0.0 {
            continue;
        }
        let t = -o[1] / dir[1];
        let v = [0, 1, 2].map(|i| o[i] + t * dir[i] - place[i]);
        let dist = length(v);
        let degrees = degrees(angle(-v[1] / dist)).round_ties_even() as i64;
        let irradiance = luminance(image.rows[row][px]) / cm2(shot) * PI / scale.plane;
        let intensity = irradiance * (dist / 100.0).powi(2) / (-v[1] / dist); // W/sr (Blender)
        out.insert(degrees, rounded(intensity * 4.0 * PI, 3));
    }
    out.into_iter().map(|(deg, power)| (deg.to_string(), json!(power))).collect::<Map<_, _>>().into()
}

/// Where the sun's disc is in a camera looking up: the brightest pixels, at a level where the sky is not clipped.
fn sun(run: &Run, shots: &[Value], scale: &Scale) -> Value {
    let mut best: Option<(f64, &Value, Vec<Vec<f64>>)> = None;
    for shot in shots {
        let lum: Vec<Vec<f64>> =
            run.image(shot).rows.iter().map(|row| row.iter().map(|p| luminance(*p)).collect()).collect();
        let top = lum.iter().flatten().copied().fold(0.0, f64::max);
        if best.as_ref().is_none_or(|(b, ..)| top < CLIP && (*b >= CLIP || top > *b)) {
            best = Some((top, shot, lum));
        }
    }
    let (top, shot, lum) = best.expect("a shot");
    let points: Vec<(f64, f64, f64)> = lum.iter().enumerate()
        .flat_map(|(y, row)| row.iter().enumerate().map(move |(x, &l)| (x as f64, y as f64, l)))
        .filter(|p| p.2 >= 0.5 * top).collect();
    let total = sum_f(points.iter().map(|p| p.2));
    let (cx, cy) = (sum_f(points.iter().map(|p| p.0 * p.2)) / total, sum_f(points.iter().map(|p| p.1 * p.2)) / total);
    let (_, d) = pixel_ray(shot, cx - 0.5, cy - 0.5);
    let mean = sum_f(lum.iter().map(|row| sum_f(row.iter().copied()))) / (lum[0].len() * lum.len()) as f64;
    json!({"sun_direction": d.map(|c| rounded(c / length(d), 4)), "peak": rounded(top, 3), "pixels": points.len(),
        "level": at(shot, "level"), "sky_mean": mean / cm2(shot) / scale.per_radiance})
}

fn fit(folder: &Path) -> Value {
    let run = Run::new(folder);
    let (Some((_, sky)), Some((_, calib))) = (run.best("calib-sky", 1).shot, run.best("calib", 1).shot) else {
        panic!("calib or calib-sky clipped or missing");
    };
    let per_radiance = luminance(sky);
    let scale = Scale { per_radiance, albedo: luminance(calib) / per_radiance, plane: luminance(calib) };
    let mut groups = Map::new();
    let mut names: Vec<&str> = run.groups.iter().map(|(n, _)| n.as_str()).collect();
    names.sort_unstable();
    let other = ["calib", "tm-", "emission-", "dome-", "sky-"];
    for name in names.into_iter().filter(|n| !other.iter().any(|s| n.starts_with(s))) {
        let best = run.best(name, 1);
        let mut entry = Map::from_iter([("levels".to_string(), best.levels)]);
        match best.shot {
            Some((shot, colour)) => light(&mut entry, shot, colour, &scale),
            None => _ = entry.insert("error".into(), json!("every level clipped or none rendered")),
        }
        groups.insert(name.into(), entry.into());
    }
    // spot and IES: intensity against the angle from the light's axis, along the image's middle row
    for (name, _) in run.named(&["spot-", "ies", "disc-spot", "plain-spot", "point-1500", "plain-point", "sphere-1500",
        "rectangle-1500", "disc-1500"]) {
        if let Some((shot, _)) = run.best(name, 1).shot {
            groups[name]["profile_deg_to_power"] = profile(&run.image(shot), shot, &scale);
        }
    }
    // tone mapper: pixel / radiance under each setting; Blender's exposure is its log2
    let mut tone_mapper = Map::new();
    for (name, shots) in run.named(&["tm-"]) {
        let mut best: Option<(f64, &Value)> = None;
        for shot in shots {
            let (mean, peak) = run.image(shot).middle(2);
            if peak < CLIP && best.is_none_or(|(most, _)| luminance(mean) > most) {
                best = Some((luminance(mean), shot));
            }
        }
        if let Some((pixel, shot)) = best {
            let s = pixel / (scale.albedo * num(at(at(shot, "environment"), "Environment Intensity")));
            tone_mapper.insert(name.into(),
                json!({"scale": s, "exposure": log2(s).expect("a logarithm"), "level": at(shot, "level")}));
        }
    }
    // emission: radiance of the plate face on, per unit value
    let mut emission = Map::new();
    for (name, _) in run.named(&["emission-"]) {
        let best = run.best(name, 2);
        let Some((shot, colour)) = best.shot else {
            emission.insert(name.into(), json!({"error": "clipped", "levels": best.levels}));
            continue;
        };
        let emitter = at(shot, "emitter");
        emission.insert(name.into(), json!({"unit": shot["unit"],
            "radiance_per_value": luminance(colour) / scale.per_radiance / num(at(emitter, "Luminance")),
            "efficacy": emitter["Luminous Efficacy"], "level": at(shot, "level")}));
    }
    // dome: which (u, v) of the map the centre of each view shows
    let mut dome = Map::new();
    for (name, shots) in run.named(&["dome-"]) {
        let shot = &shots[0];
        let c = run.image(shot).middle(2).0.map(|v| v / (scale.per_radiance * cm2(shot)));
        let u = fmod(atan2(c[1] - 0.5, c[0] - 0.5) / (2.0 * PI), 1.0).expect("a remainder");
        let v = 1.0 - (c[2] - 0.1) / 0.8;
        let [_, _, back, _] = columns(at(at(shot, "camera"), "matrix"));
        dome.insert(name.into(), json!({"view": back.map(|a| rounded(-a, 3)), "u": rounded(u, 3), "v": rounded(v, 3),
            "colour": c.map(|x| rounded(x, 3))}));
    }
    // sun and sky: the sun's direction, and the plane's light under them (E, as for the lights)
    let mut sky = Map::new();
    for (name, shots) in run.named(&["sky-up-"]) {
        sky.insert(name.into(), sun(&run, shots, &scale));
    }
    for (name, _) in run.named(&["sky-plane-"]) {
        if let Some((_, colour)) = run.best(name, 1).shot {
            let l = luminance(colour);
            sky.insert(name.into(), json!({"E": PI * l / scale.plane, "rgb": colour.map(|c| rounded(c / l, 3))}));
        }
    }
    json!({"groups": groups, "notes": [], "linear_scale": scale.per_radiance, "albedo": scale.albedo,
        "tonemapper": tone_mapper, "emission": emission, "dome": dome, "sky": sky})
}

pub fn main(mut args: Vec<String>) -> u8 {
    let out = match take_value(&mut args, "--json") {
        Ok(out) => out,
        Err(e) => return refuse(&e),
    };
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    if !run.join("truth.json").is_file() {
        return usage();
    }
    let text = indented(&fit(&run));
    if let Some(out) = out {
        fs::write(&out, &text).unwrap_or_else(|e| panic!("{out}: {e}"));
    }
    println!("{text}");
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    fn near(a: f64, b: f64, tolerance: f64) -> bool {
        (a - b).abs() <= tolerance * b.abs()
    }

    #[test]
    fn a_small_rectangle_far_away_is_a_point() {
        // unit radiance, 1 cm x 2 cm at 1 m: area / d^2, less than a thousandth off
        assert!(near(rect_irradiance(0.01, 0.02, 1.0), 0.0002, 1e-3));
        // a rectangle that fills the half space gives pi
        assert!(near(rect_irradiance(100.0, 100.0, 1.0), PI, 0.01));
    }

    #[test]
    fn the_middle_pixels_ray_is_the_view() {
        let shot = json!({"size": 2, "camera": {"frame_width": 36.0, "focal_length": 18.0,
            "matrix": [[1.0, 0.0, 0.0, 5.0], [0.0, 1.0, 0.0, 6.0], [0.0, 0.0, 1.0, 7.0], [0.0, 0.0, 0.0, 1.0]]}});
        assert_eq!(pixel_ray(&shot, 0.5, 0.5), ([5.0, 6.0, 7.0], [0.0, 0.0, -1.0]));
        assert_eq!(pixel_ray(&shot, 1.5, -0.5).1, [1.0, 1.0, -1.0]);
    }

    /// A plane whose calibration reads 0.5 under radiance 1: a light that gives the same 0.5 gives E = pi.
    #[test]
    fn lights_come_out_in_blenders_units() {
        let scale = Scale { per_radiance: 1.0, albedo: 0.5, plane: 0.5 };
        let shot = |class: &str, props: Value| json!({"lights": [{"class": class, "props": props, "minus_z": [0.0, -1.0, 0.0],
            "matrix": [[1, 0, 0, 0], [0, 1, 0, 200], [0, 0, 1, 0], [0, 0, 0, 1]]}]});
        let of = |shot: Value| {
            let mut entry = Map::new();
            light(&mut entry, &shot, [0.5; 3], &scale);
            Value::from(entry)
        };
        let sun = of(shot("DzDistantLight", json!({"Flux": 2.0})));
        assert!(near(num(&sun["sun_strength"]), PI, 1e-12) && near(num(&sun["sun_per_lux"]), PI / 2.0, 1e-12), "{sun}");
        // 2 m above the plane: P = 4 pi E d^2 = 16 pi^2
        let point = of(shot("DzPointLight", json!({"Flux": 0})));
        assert!(near(num(&point["point_power"]), 16.0 * PI * PI, 1e-12) && point.get("watt_per_lm").is_none(), "{point}");
        // a disc of radius 2 at 2 m: E = pi L / 2, so L = 2 and P = pi (4 pi) 2
        let disc = of(shot("DzPointLight", json!({"Light Geometry": "Disc", "Width": 400.0, "Height": 400.0})));
        assert!(near(num(&disc["area_power"]), 8.0 * PI * PI, 1e-12), "{disc}");
    }

    #[test]
    fn rounding_is_pythons() {
        // 2.675 is just under, 0.125 a tie: to even
        assert_eq!((rounded(2.675, 2), rounded(0.125, 2), rounded(0.375, 2)), (2.67, 0.12, 0.38));
    }
}
