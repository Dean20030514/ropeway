// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz Studio's lights, environment and tone mapping as Iray renders them, and the Blender (Cycles) lights, world and
//! exposure that light a scene as much (plan item 19.2; spec/FORMAT.md "Lights and environment").
//!
//! One unit ties both sides: Blender's world strength 1 (radiance 1) is Daz's dome at Environment Intensity 1 with a
//! white map. Everything else is measured against that dome with tests/daz/light_compare.dsa (Iray renders of a grey
//! plane, DS 6.26; platform-facts.md "Lights") and tests/blender/light_units.py (Cycles' own units):
//!
//! - An Iray light of 1 lux lights a surface as Blender's irradiance `LUX` does (a distant light of Flux 1 at normal
//!   incidence; area, sphere and point lights agree within 1%).
//! - Photometric lights: `flux` lumen times `intensity` (Intensity Scale is ignored). A point light (Light Geometry
//!   Point) gives `POINT_FLUX` times what an isotropic light of that flux would (Iray's diffuse EDF on a point: Phi/pi
//!   in every direction); sphere, disc and rectangle emit their flux once, from one side (Two Sided: each side does).
//! - Not photometric: Intensity x Intensity Scale is candela on the light's axis: a point or sphere light shines that
//!   in every direction, a disc or rectangle that on its axis as a Lambertian emitter (flux pi times that), a distant
//!   light that many lux; a cylinder shines as a point light. A spot light emits `SPOT_PLAIN` x pi x Intensity lumen
//!   (its Intensity Scale and Light Geometry change nothing), spread as a photometric spot of exponent
//!   `SPOT_PLAIN_EXPONENT` whatever its Beam Exponent. No temperature applies.
//! - A cylinder (photometric): an open tube along the light's X, 2 x Width long and Height across, its flux shining
//!   out of its side as a Lambertian emitter (Blender: an emitting mesh).
//! - A photometric spot light with a Light Geometry: every point of its rectangle or disc shines as the spot does
//!   (Blender: an area light whose emission follows the spot's profile over cos t); a sphere or cylinder spot as a
//!   rectangle, fitted.
//! - Colour and temperature tint, never dim: the light's linear colour (the package holds Daz's 8-bit colours linear)
//!   times its temperature's colour, scaled back to luminance 1 (Color [0.5, 0.5, 0.5] lights as white does).
//! - A spot light's intensity at angle t from its axis is I0 ((cos t - cos a) / (1 - cos a))^e inside its half spread
//!   a (the MDL spot EDF, Beam Exponent e; Beam Distribution changes nothing), normalized to its flux:
//!   I0 = Phi (e + 1) / (2 pi (1 - cos a)).
//! - The dome's map: a view direction d sees the map where Daz's (u, v) has the direction M d, M = Ry(-oy) Rx(-ox)
//!   Rz(-oz) Ry(rotation) (Dome Orientation X/Y/Z, Dome Rotation; degrees); with M the identity Daz and Blender read
//!   an equirectangular map at the same place once the axes are converted.
//! - The sun of Sun-Sky Only: the position of the sun at the SS Day (Julian day number), SS Time (local seconds) and
//!   SS UTC Offset, seen from SS Latitude and Longitude, with Daz's -Z north and +X east (`sun_direction`).
//! - The sun and sky: Blender's sky texture (Multiple Scattering) at `sky_strength`, its sky and its sun disc each
//!   scaled per channel by what Iray's gives the plane at that sun elevation (`SKY_TABLE`, SS Haze 0); SS Sun Disk
//!   Intensity scales the sun.
//! - The tone mapper scales a pixel by `exposure_scale` per unit of radiance; Blender's exposure is log2 of it. Its curve
//!   (`tone_curve`) is none at Daz's defaults (Burn Highlights 1, Crush Blacks 0): the pixel is that to the power 1/2.2,
//!   cut at white, as Blender's Standard view shows it but for sRGB's own curve; else `view_curve` bends the view.
//!
//! Records are JSON values as the package holds them, read as Python read its dicts: a missing key is a KeyError where
//! it is used, numbers keep int or float ([`Num`]), a bool counts as 0 or 1.

use crate::num::{self, Float, Int, Num, PI};
use crate::{Error, Result, slice_bounds, text};
use serde_json::Value;

/// Blender irradiance per lux (distant 5.063e-5, rectangle/disc/sphere 5.03-5.09e-5, point 5.052e-5)
pub const LUX: f64 = 5.06e-5;
/// an Iray point light's emission over an isotropic light's of the same flux
const POINT_FLUX: f64 = 4.0;
/// a non-photometric spot light's lumen over pi x Intensity (Intensity Scale ignored: 1 and 2)
const SPOT_PLAIN: f64 = 1000.0;
/// ... and its falloff whatever its Beam Exponent (1, 4, 20 alike at 30-120 degrees)
const SPOT_PLAIN_EXPONENT: f64 = 4.0;
/// a non-photometric area light's flux over pi x its candela (rectangles 20x20 to 60x60 cm and a 40 cm disc: 1.008
/// to 1.11, larger ones brighter; within 6% of this)
const PLAIN_AREA: f64 = 1.05;
/// a sphere or cylinder spot light as a Height x Height or Width x Height rectangle spot at this share of its power
/// (fitted at 60 degrees, exponent 4, 100 cm: centre and profile within 4%)
pub const SPOT_SHAPE_POWER: [(&str, f64); 2] = [("sphere", 0.93), ("cylinder", 0.87)];
/// Blender emission strength (radiance) per cd/m^2 of Iray Uber's Luminance
pub const EMISSION_CD: f64 = 1.5955e-5;
pub const EMISSION_UNITS: [(&str, f64); 4] = [("cd/m^2", 1.0), ("kcd/m^2", 1000.0), ("cd/ft^2", 10.7639), ("cd/cm^2", 10000.0)];
/// pixel per unit radiance at ISO 100, Shutter Speed 128 (1/x), F/Stop 8, cm^2 Factor 1; scales with ISO x cm2 / (t N^2)
const TONE_ISO: f64 = 2.688;
/// ... at Film ISO 0, whatever the shutter and f-stop, times cm^2 Factor (about 1 / LUX: cd/m^2)
const TONE_ISO0: f64 = 19980.0;
/// ... with Tone Mapping off: the same scale, written without gamma (8-bit, within 2%)
const TONE_OFF: f64 = 19800.0;
/// Cycles turns an IES file's candela into 4 pi / 177.83 W (intern/cycles/util/ies.cpp); Iray scales a profile to the
/// flux of a physical source (platform-facts.md "Lights and environment")
const IES_K: f64 = 177.83;
/// Blender sky strength (Multiple Scattering) for Daz's sun and sky at SS Multiplier 0.10132, before SKY_TABLE
const SKY_K: f64 = 0.0424;
/// Daz's default SS Multiplier
const SKY_MULTIPLIER: f64 = 0.10132;

pub type SkyRow = (f64, [f64; 3], [f64; 3]);

/// Iray's sun and sky over Blender's at SKY_K, per channel: (sun elevation in degrees, the sky alone (the texture
/// without its sun disc), the sun alone (the disc)), what each gives the plane (Iray: SS Sun Disk Intensity 0 for the
/// sky alone; runs 20261209-071125, -072751 and -073438-Light, SS Haze 0; the elevation alone decides: days and
/// latitudes agree). At 2 degrees the sun is under 1% of the light: its row repeats 4 degrees'. Under 2 degrees not
/// measured (Iray clipped)
pub const SKY_TABLE: [SkyRow; 19] = [
    (2.0, [8.091, 7.211, 5.258], [0.248, 0.374, 0.689]),
    (4.0, [6.054, 4.951, 3.727], [0.248, 0.374, 0.689]),
    (7.11, [4.722, 3.647, 2.801], [0.405, 0.516, 0.702]),
    (10.0, [4.123, 3.153, 2.488], [0.476, 0.587, 0.740]),
    (12.62, [3.783, 2.936, 2.412], [0.548, 0.648, 0.786]),
    (16.0, [3.507, 2.778, 2.392], [0.584, 0.681, 0.784]),
    (20.8, [3.198, 2.645, 2.445], [0.641, 0.734, 0.828]),
    (23.13, [3.116, 2.612, 2.479], [0.658, 0.755, 0.832]),
    (27.0, [2.964, 2.549, 2.497], [0.680, 0.771, 0.840]),
    (31.84, [2.807, 2.472, 2.503], [0.705, 0.797, 0.862]),
    (34.73, [2.714, 2.428, 2.484], [0.716, 0.802, 0.864]),
    (39.93, [2.607, 2.353, 2.428], [0.728, 0.817, 0.870]),
    (44.96, [2.500, 2.276, 2.339], [0.742, 0.827, 0.876]),
    (50.0, [2.407, 2.188, 2.243], [0.743, 0.829, 0.872]),
    (54.31, [2.321, 2.113, 2.139], [0.753, 0.835, 0.889]),
    (62.0, [2.197, 2.007, 1.988], [0.764, 0.846, 0.882]),
    (72.67, [2.089, 1.887, 1.850], [0.765, 0.850, 0.884]),
    (80.0, [2.074, 1.889, 1.854], [0.769, 0.853, 0.889]),
    (88.0, [2.156, 2.018, 2.107], [0.773, 0.852, 0.898]),
];

// ------------------------------------------------------------------ records as Python read them

fn type_name(v: &Value) -> &'static str {
    match v {
        Value::Null => "NoneType",
        Value::Bool(_) => "bool",
        Value::Number(n) if n.is_f64() => "float",
        Value::Number(_) => "int",
        Value::String(_) => "str",
        Value::Array(_) => "list",
        Value::Object(_) => "dict",
    }
}

/// `v[key]`
pub fn get<'a>(v: &'a Value, key: &str) -> Result<&'a Value> {
    match v {
        Value::Object(m) => m.get(key).ok_or_else(|| Error::Key(key.into())),
        Value::Array(_) => Err(Error::Type("list indices must be integers or slices, not str".into())),
        other => Err(Error::Type(format!("'{}' object is not subscriptable", type_name(other)))),
    }
}

/// `v.get(key)`: None for a missing key or a null
fn get_opt<'a>(v: &'a Value, key: &str) -> Result<Option<&'a Value>> {
    match v {
        Value::Object(m) => Ok(m.get(key).filter(|x| !x.is_null())),
        other => Err(Error::Attribute(format!("'{}' object has no attribute 'get'", type_name(other)))),
    }
}

/// `v[i]`
pub fn at(v: &Value, i: usize) -> Result<&Value> {
    match v {
        Value::Array(a) => a.get(i).ok_or_else(|| Error::Index("list index out of range".into())),
        Value::Object(m) => m.get(&i.to_string()).ok_or_else(|| Error::Key(i.to_string())),
        other => Err(Error::Type(format!("'{}' object is not subscriptable", type_name(other)))),
    }
}

/// a number as Python computes with it
pub fn num(v: &Value) -> Result<Num> {
    match v {
        Value::Number(n) => Ok(n.as_i64().map(Int).unwrap_or_else(|| Float(n.as_f64().unwrap_or(f64::NAN)))),
        Value::Bool(b) => Ok(Int(*b as i64)),
        other => Err(Error::Type(format!("unsupported operand type(s) for a number: '{}'", type_name(other)))),
    }
}

/// `float(v)`
pub fn float(v: &Value) -> Result<f64> {
    match v {
        Value::String(s) => text::parse_float(s)
            .ok_or_else(|| Error::Value(format!("could not convert string to float: {}", text::repr_str(s)))),
        Value::Number(_) | Value::Bool(_) => Ok(num(v)?.f()),
        other => Err(Error::Type(format!("float() argument must be a string or a real number, not '{}'", type_name(other)))),
    }
}

/// `bool(v)`
pub fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(_) => num(v).map(Num::truthy).unwrap_or(true),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(m) => !m.is_empty(),
    }
}

fn is(v: &Value, s: &str) -> bool {
    v.as_str() == Some(s)
}

/// `a / b` for floats: Python's ZeroDivisionError
fn fdiv(a: f64, b: f64) -> Result<f64> {
    if b == 0.0 {
        return Err(Error::ZeroDivision("float division by zero".into()));
    }
    Ok(a / b)
}

/// A dict of results in Python's insertion order (a key set again keeps its place).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Dict(pub Vec<(&'static str, Out)>);

/// A result value: what the Python version put there
#[derive(Clone, Debug, PartialEq)]
pub enum Out {
    None,
    Bool(bool),
    F(f64),
    N(Num),
    Floats(Vec<f64>),
    Str(String),
    /// a value of the record, as it is
    Val(Value),
}

impl Dict {
    pub fn set(&mut self, k: &'static str, v: Out) {
        match self.0.iter_mut().find(|(key, _)| *key == k) {
            Some(item) => item.1 = v,
            None => self.0.push((k, v)),
        }
    }

    pub fn get(&self, k: &str) -> Option<&Out> {
        self.0.iter().find(|(key, _)| *key == k).map(|(_, v)| v)
    }
}

// ------------------------------------------------------------------ lights

pub fn luminance(rgb: [Num; 3]) -> f64 {
    (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]).f()
}

fn luminance_of(rgb: &[f64]) -> Result<f64> {
    if rgb.len() < 3 {
        return Err(Error::Index("list index out of range".into()));
    }
    Ok(luminance([Float(rgb[0]), Float(rgb[1]), Float(rgb[2])]))
}

/// A light's `color` (linear, as the package holds Daz's 8-bit colours), never negative.
fn linear_color(color: &Value) -> Result<Vec<f64>> {
    let items: Vec<&Value> = match color {
        Value::Array(a) => a.iter().collect(),
        Value::String(s) => return s.chars().map(|c| float(&Value::String(c.to_string())).map(|x| num::max_f(0.0, x))).collect(),
        Value::Object(m) => return m.keys().map(|k| float(&Value::String(k.clone())).map(|x| num::max_f(0.0, x))).collect(),
        other => return Err(Error::Type(format!("'{}' object is not iterable", type_name(other)))),
    };
    items.into_iter().map(|c| float(c).map(|x| num::max_f(0.0, x))).collect()
}

fn lobe(x: f64, mu: f64, s1: f64, s2: f64) -> Result<f64> {
    let t = (x - mu) / if x < mu { s1 } else { s2 };
    num::exp(-0.5 * t * t)
}

/// CIE 1931 2-degree colour matching functions, multi-lobe fit (Wyman, Sloan, Shirley 2013).
fn cie_xyz(nm: f64) -> Result<(f64, f64, f64)> {
    let x = 1.056 * lobe(nm, 599.8, 37.9, 31.0)? + 0.362 * lobe(nm, 442.0, 16.0, 26.7)? - 0.065 * lobe(nm, 501.1, 20.4, 26.2)?;
    let y = 0.821 * lobe(nm, 568.8, 46.9, 40.5)? + 0.286 * lobe(nm, 530.9, 16.3, 31.1)?;
    let z = 1.217 * lobe(nm, 437.0, 11.8, 36.0)? + 0.681 * lobe(nm, 459.0, 26.0, 13.8)?;
    Ok((x, y, z))
}

/// A black body's colour at `kelvin` (already `float()`) in linear Rec.709, luminance 1 (Iray's and Blender's light
/// temperature agree with it within 1%; platform-facts.md "Lights").
pub fn temperature_rgb(kelvin: f64) -> Result<[f64; 3]> {
    let t = num::max_f(800.0, kelvin);
    let (mut xs, mut ys, mut zs) = (0.0f64, 0.0f64, 0.0f64);
    for nm in (380..781).step_by(5) {
        let lam = nm as f64 * 1e-9;
        let b = fdiv(1.0, num::float_pow(lam, 5.0)? * (num::exp(fdiv(1.4388e-2, lam * t)?)? - 1.0))?;
        let (x, y, z) = cie_xyz(nm as f64)?;
        (xs, ys, zs) = (xs + b * x, ys + b * y, zs + b * z);
    }
    let r = 3.2406 * xs - 1.5372 * ys - 0.4986 * zs;
    let g = -0.9689 * xs + 1.8758 * ys + 0.0415 * zs;
    let bl = 0.0557 * xs - 0.2040 * ys + 1.0570 * zs;
    let rgb = [num::max_f(0.0, r), num::max_f(0.0, g), num::max_f(0.0, bl)];
    let lum = luminance(rgb.map(Float));
    Ok([fdiv(rgb[0], lum)?, fdiv(rgb[1], lum)?, fdiv(rgb[2], lum)?])
}

/// The colour a Light record shines with (linear, luminance 1): its colour, times its temperature's when photometric,
/// scaled to luminance 1. A black colour shines white, as in Iray.
pub fn light_rgb(light: &Value) -> Result<Vec<f64>> {
    let mut rgb = linear_color(get(light, "color")?)?;
    if truthy(get(light, "photometric")?) {
        let t = temperature_rgb(float(get(light, "temperature")?)?)?;
        if rgb.len() < 3 {
            return Err(Error::Index("list index out of range".into()));
        }
        rgb = (0..3).map(|i| rgb[i] * t[i]).collect();
    }
    let lum = luminance_of(&rgb)?;
    Ok(if lum > 1e-12 { rgb.iter().map(|c| c / lum).collect() } else { vec![1.0, 1.0, 1.0] })
}

/// Lumen a photometric Light record emits as Iray counts them (a distant light: lux on a surface facing it), or a
/// non-photometric spot light's equivalent; None for other non-photometric lights (candela: `candela`).
pub fn flux(light: &Value) -> Result<Option<Num>> {
    if truthy(get(light, "photometric")?) {
        return Ok(Some(num(get(light, "flux")?)? * num(get(light, "intensity")?)?));
    }
    let kind = get(light, "kind")?;
    if is(kind, "spot") {
        return Ok(Some(SPOT_PLAIN * PI * num(get(light, "intensity")?)?));
    }
    if is(get(light, "kind")?, "distant") {
        return Ok(Some(candela(light)?));
    }
    Ok(None)
}

/// A non-photometric light's Intensity x Intensity Scale (candela on its axis; a distant light's lux).
pub fn candela(light: &Value) -> Result<Num> {
    Ok(num(get(light, "intensity")?)? * num(get(light, "intensity_scale")?)?)
}

/// cos of a spot light's half spread (at least 0.05 degrees).
pub fn spot_cos(light: &Value) -> Result<f64> {
    let spread = num::max(Float(0.1), num(get(light, "spread_angle")?)?);
    num::cos(num::radians(spread.f()) / 2.0)
}

/// A spot light's intensity at `angle` degrees from its axis over its intensity on the axis.
pub fn spot_profile(light: &Value, angle: Num) -> Result<f64> {
    let ca = spot_cos(light)?;
    let c = num::cos(num::radians(angle.f()))?;
    if c <= ca {
        return Ok(0.0);
    }
    let e = num(&spot_exponent(light)?)?;
    num::float_pow(fdiv(c - ca, 1.0 - ca)?, e.f())
}

/// The exponent of a spot light's falloff: its Beam Exponent, or SPOT_PLAIN_EXPONENT when not photometric.
fn spot_exponent(light: &Value) -> Result<Value> {
    if truthy(get(light, "photometric")?) {
        Ok(get(light, "beam_exponent")?.clone())
    } else {
        Ok(Value::from(SPOT_PLAIN_EXPONENT))
    }
}

fn key_err(v: &Value) -> Error {
    Error::Key(match v {
        Value::String(s) => s.clone(),
        other => other.to_string(),
    })
}

/// The Blender light for a Light record: `type` (POINT, SPOT, SUN, AREA, or TUBE: an emitting mesh, Blender has no
/// such light), `energy` (W, or the sun's strength, for a light of luminance-1 colour `rgb`), `rgb`, `temperature`
/// (None: use rgb as it is), and as the type needs `shape`, `size`, `size_y` (m), `radius` (m), `spot_size` (radians),
/// `spot_cos` and `beam_exponent` (the profile the importer gives the spot's emission), `spot_area` (an area light
/// shining as a spot: the profile by the direction it shines in, over cos t), `length` and `diameter` (m, a tube along
/// the light's X), `back` (Two Sided: an area light's back, a tube's inside), `approximate` (a message: Blender has no
/// such light).
pub fn blender_light(light: &Value) -> Result<Dict> {
    let phi = flux(light)?;
    let plain = if truthy(get(light, "photometric")?) { None } else { Some(candela(light)?) };
    let mut out = Dict(vec![
        ("rgb", Out::Floats(light_rgb(light)?)),
        ("temperature", Out::None),
        ("approximate", Out::None),
        ("back", Out::Bool(false)),
        ("spot_area", Out::Bool(false)),
    ]);
    if truthy(get(light, "photometric")?) {
        // the importer may use Blender's own temperature (the same colour): rgb is then the colour alone
        let rgb = linear_color(get(light, "color")?)?;
        let t = temperature_rgb(float(get(light, "temperature")?)?)?;
        if rgb.len() < 3 {
            return Err(Error::Index("list index out of range".into()));
        }
        let lum = luminance_of(&(0..3).map(|i| rgb[i] * t[i]).collect::<Vec<_>>())?;
        if lum > 1e-12 {
            out.set("temperature", Out::Val(get(light, "temperature")?.clone()));
            out.set("color_only", Out::Floats(rgb.iter().map(|c| c / lum).collect()));
        }
    }
    let width = num(get(light, "width")?)?.div(Float(100.0))?.f();
    let height = num(get(light, "height")?)?.div(Float(100.0))?.f();
    let phi_f = || phi.map(Num::f).ok_or_else(|| Error::Type("unsupported operand type(s) for *: 'float' and 'NoneType'".into()));
    let kind = get(light, "kind")?;
    if is(kind, "distant") {
        out.set("type", Out::Str("SUN".into()));
        out.set("energy", Out::F(LUX * phi_f()?)); // Blender's sun strength is irradiance
        return Ok(out);
    }
    let mut shape = get(light, "shape")?.clone();
    if is(get(light, "kind")?, "spot") && plain.is_some() {
        shape = Value::from("point"); // Iray renders a non-photometric spot as a point spot
    }
    if is(get(light, "kind")?, "spot") {
        let ca = spot_cos(light)?;
        let e = spot_exponent(light)?;
        // Blender's spot shines P / (4 pi) on its axis (as a point light); Iray's I0 = phi (e + 1) / (2 pi (1 - cos a))
        let energy = fdiv((2.0 * LUX * phi_f()? * (num(&e)? + 1.0)).f(), 1.0 - ca)?;
        out.set("spot_cos", Out::F(ca));
        out.set("beam_exponent", Out::Val(e));
        if is(&shape, "point") {
            out.set("type", Out::Str("SPOT".into()));
            out.set("energy", Out::F(energy));
            out.set("radius", Out::F(0.0));
            out.set("spot_size", Out::F(2.0 * num::acos(ca)?));
            return Ok(out);
        }
        // every point of the area shines as the spot does: an area light of power P shines P cos t / pi, so its
        // emission is the profile over cos t and P = pi I0
        let size = match shape.as_str() {
            Some("rectangle") => (width, height),
            Some("disc") | Some("sphere") => (height, height),
            Some("cylinder") => (width, height),
            _ => return Err(key_err(&shape)),
        };
        let power = SPOT_SHAPE_POWER.iter().find(|(k, _)| is(&shape, k)).map(|(_, p)| *p);
        out.set("type", Out::Str("AREA".into()));
        out.set("energy", Out::F(power.unwrap_or(1.0) * energy / 4.0));
        out.set("spot_area", Out::Bool(true));
        out.set("shape", Out::Str(if is(&shape, "disc") { "DISK" } else { "RECTANGLE" }.into()));
        out.set("size", Out::F(size.0));
        out.set("size_y", Out::F(size.1));
        if power.is_some() {
            out.set("approximate", Out::Str(format!("a {} spot light becomes a rectangular spot light", shape.as_str().unwrap_or(""))));
        }
        return Ok(out);
    }
    if is(&shape, "point") || is(&shape, "sphere") || (is(&shape, "cylinder") && plain.is_some()) {
        // Blender's point light shines P / (4 pi) every way; Iray's photometric point Phi / pi, its sphere
        // Phi / (4 pi); a non-photometric cylinder shines as a point light whatever its size
        if is(&shape, "cylinder") {
            shape = Value::from("point");
        }
        let energy = match plain {
            Some(c) => (4.0 * PI * LUX * c).f(),
            None => (if is(&shape, "point") { POINT_FLUX } else { 1.0 }) * LUX * phi_f()?,
        };
        out.set("type", Out::Str("POINT".into()));
        out.set("energy", Out::F(energy));
        out.set("radius", Out::F(if is(&shape, "point") { 0.0 } else { height / 2.0 }));
        return Ok(out);
    }
    if is(&shape, "cylinder") {
        // an open tube along X, 2 x Width long, Height across, its flux out of its side: radiance P / (pi A)
        out.set("type", Out::Str("TUBE".into()));
        out.set("energy", Out::F(LUX * phi_f()?));
        out.set("length", Out::F(2.0 * width));
        out.set("diameter", Out::F(height));
        out.set("back", Out::Val(get(light, "two_sided")?.clone()));
        if truthy(get(light, "two_sided")?) {
            out.set("approximate", Out::Str("a Two Sided cylinder light also shines from its inside (not measured)".into()));
        }
        return Ok(out);
    }
    // area lights: Blender's power P is the flux of one side, radiance P / (pi A)
    let energy = LUX * match plain {
        Some(c) => (PLAIN_AREA * PI * c).f(),
        None => phi_f()?,
    };
    let rect = is(&shape, "rectangle");
    out.set("type", Out::Str("AREA".into()));
    out.set("energy", Out::F(energy));
    out.set("shape", Out::Str(if rect { "RECTANGLE" } else { "DISK" }.into()));
    out.set("size", Out::F(if rect { width } else { height }));
    out.set("size_y", Out::F(height));
    out.set("back", Out::Val(get(light, "two_sided")?.clone()));
    Ok(out)
}

/// `int(x)` of a float, for `ies_flux`: NaN is a ValueError (no profile), an infinity an OverflowError (raised)
fn int_of(x: f64) -> Result<std::result::Result<i128, ()>> {
    if x.is_nan() {
        return Ok(Err(()));
    }
    num::int_of(x).map(Ok)
}

/// `data[lo:hi]`
fn slice(data: &[f64], lo: i128, hi: i128) -> &[f64] {
    let (a, b) = slice_bounds(data.len(), lo, hi);
    &data[a..b]
}

/// the part of `ies_flux` in Python's `try`: Ok(None) where it caught StopIteration, IndexError or ValueError
#[allow(clippy::type_complexity)]
fn ies_read(text_: &str) -> Result<Option<(Vec<f64>, Vec<f64>, Vec<f64>, f64, usize, usize)>> {
    let lines = text::splitlines(text_);
    let Some(i) = lines.iter().position(|l| text::strip(l).to_uppercase().starts_with("TILT")) else {
        return Ok(None);
    };
    let Some((_, tilt)) = lines[i].split_once('=') else { return Ok(None) };
    let tilt = text::strip(tilt).to_uppercase();
    let joined = lines[i + 1..].join(" ").replace(',', " ");
    let mut nums = Vec::new();
    for v in text::split_ws(&joined) {
        match text::parse_float(v) {
            Some(x) => nums.push(x),
            None => return Ok(None),
        }
    }
    if tilt == "INCLUDE" {
        // lamp-to-luminaire geometry, then that many angles and factors
        let Some(&n) = nums.get(1) else { return Ok(None) };
        let Ok(n) = int_of(n)? else { return Ok(None) };
        let lo = 2i128.saturating_add(2i128.saturating_mul(n));
        nums = slice(&nums, lo, i128::MAX).to_vec();
    }
    // mult, nv, nh, kind = nums[2], int(nums[3]), int(nums[4]), int(nums[5]): one after the other
    let Some(&mult) = nums.get(2) else { return Ok(None) };
    let mut ints = [0i128; 3];
    for (k, slot) in ints.iter_mut().enumerate() {
        let Some(&x) = nums.get(3 + k) else { return Ok(None) };
        let Ok(v) = int_of(x)? else { return Ok(None) };
        *slot = v;
    }
    let [nv, nh, kind] = ints;
    let at = 13i128;
    let vert = slice(&nums, at, at.saturating_add(nv)).to_vec();
    let horiz = slice(&nums, at.saturating_add(nv), at.saturating_add(nv).saturating_add(nh)).to_vec();
    let at = at.saturating_add(nv).saturating_add(nh);
    let cd = slice(&nums, at, at.saturating_add(nv.saturating_mul(nh))).to_vec();
    if kind != 1
        || vert.len() as i128 != nv
        || horiz.len() as i128 != nh
        || cd.len() as i128 != nv.saturating_mul(nh)
        || nv < 2
        || nh < 1
    {
        return Ok(None);
    }
    Ok(Some((vert, horiz, cd, mult, nv as usize, nh as usize)))
}

/// Lumen of an IES (LM-63) profile's text, as its candela values say (type C photometry: vertical angles from the
/// nadir, averaged over the horizontal ones by their spacing); None when the text cannot be read or is not type C.
pub fn ies_flux(text_: &str) -> Result<Option<f64>> {
    let Some((vert, horiz, cd, mult, nv, nh)) = ies_read(text_)? else {
        return Ok(None);
    };
    // each horizontal angle stands for half the gaps to its neighbours (the listed range is all there is: a quadrant
    // or a half of a symmetric profile stands for the whole)
    let weight: Vec<f64> = if nh == 1 || horiz[nh - 1] <= horiz[0] {
        vec![1.0 / nh as f64; nh]
    } else {
        let gaps: Vec<f64> = (0..nh - 1).map(|h| horiz[h + 1] - horiz[h]).collect();
        let span = horiz[nh - 1] - horiz[0];
        (0..nh)
            .map(|h| {
                let w = (if h > 0 { gaps[h - 1] } else { 0.0 }) + (if h < nh - 1 { gaps[h] } else { 0.0 });
                fdiv(w / 2.0, span)
            })
            .collect::<Result<_>>()?
    };
    let mean: Vec<f64> = (0..nv).map(|v| num::sum_f((0..nh).map(|h| cd[h * nv + v] * weight[h])) * mult).collect();
    let mut total = 0.0;
    for v in 0..nv - 1 {
        let (a, b) = (num::radians(vert[v]), num::radians(vert[v + 1]));
        total += 0.5 * (mean[v] + mean[v + 1]) * (num::cos(a)? - num::cos(b)?);
    }
    Ok(Some(2.0 * PI * total))
}

/// The factor on Cycles' IES output (the light's emission strength) that gives a point light with an IES profile
/// Iray's brightness: Iray scales the profile to the light's flux. None when the profile cannot be read.
pub fn ies_scale(text_: &str, light: &Value) -> Result<Option<f64>> {
    let phi_file = ies_flux(text_)?;
    let energy = match blender_light(light)?.get("energy") {
        Some(Out::F(e)) => *e,
        _ => return Err(Error::Key("energy".into())),
    };
    let phi = match flux(light)? {
        Some(p) => p,
        None => 4.0 * PI * candela(light)?,
    };
    let Some(phi_file) = phi_file.filter(|p| *p != 0.0) else { return Ok(None) };
    if energy == 0.0 {
        return Ok(None);
    }
    Ok(Some(fdiv((IES_K * LUX * phi).f(), phi_file * energy)?))
}

/// Blender's sky sun_rotation for a sun towards Blender's (x, y, ...): 0 towards +Y, turning towards +X (measured,
/// Multiple and Single Scattering).
pub fn sky_rotation(x: f64, y: f64) -> f64 {
    num::atan2(x, y)
}

/// Blender's sky strength for a SunSky record: SKY_K, scaled by Daz's SS Multiplier.
pub fn sky_strength(sky: &Value) -> Result<f64> {
    Ok((SKY_K * num(get(sky, "multiplier")?)?).f() / SKY_MULTIPLIER)
}

/// (sky, sun) per channel at a sun elevation (degrees): SKY_TABLE, linear between its rows, held beyond them.
pub fn sky_ratios(elevation: Num) -> (Vec<f64>, Vec<f64>) {
    let rows = &SKY_TABLE;
    if elevation <= rows[0].0 {
        return (rows[0].1.to_vec(), rows[0].2.to_vec());
    }
    for w in rows.windows(2) {
        let (a, b) = (&w[0], &w[1]);
        if elevation <= b.0 {
            let f = (elevation - a.0).f() / (b.0 - a.0);
            let lerp = |x: &[f64; 3], y: &[f64; 3]| (0..3).map(|i| x[i] + (y[i] - x[i]) * f).collect();
            return (lerp(&a.1, &b.1), lerp(&a.2, &b.2));
        }
    }
    (rows[18].1.to_vec(), rows[18].2.to_vec())
}

/// The importer's world for a SunSky record: Blender's sky texture with its sun at `elevation` and `rotation`
/// (radians); the texture without its sun disc times `sky_rgb` plus the disc alone times `sun_rgb` (SS Sun Disk
/// Intensity in it), at `strength`.
pub fn sky_world(sky: &Value) -> Result<Dict> {
    let d = sun_direction(sky)?;
    let (x, y, z) = (d[0], -d[2], d[1]); // Daz axes to Blender's
    let elevation = num::asin(num::max_f(-1.0, num::min_f(1.0, z.f())))?;
    let (sky_rgb, sun_rgb) = sky_ratios(Float(num::degrees(elevation)));
    let k = match get_opt(sky, "sun_disk_intensity")? {
        Some(v) => num(v)?,
        None if matches!(sky.get("sun_disk_intensity"), Some(Value::Null)) => {
            return Err(Error::Type("unsupported operand type(s) for *: 'float' and 'NoneType'".into()));
        }
        None => Float(1.0),
    };
    Ok(Dict(vec![
        ("elevation", Out::F(elevation)),
        ("rotation", Out::F(sky_rotation(x.f(), y.f()))),
        ("strength", Out::F(sky_strength(sky)?)),
        ("sky_rgb", Out::Floats(sky_rgb)),
        ("sun_rgb", Out::Floats(sun_rgb.iter().map(|c| (*c * k).f()).collect())),
    ]))
}

// ------------------------------------------------------------------ environment

pub type M3 = [[Num; 3]; 3];

/// the rotation about x, y or z (0, 1, 2) by `degrees`, its zeros and ones Python's ints as the Python version had
pub fn rot(axis: usize, degrees: Num) -> Result<M3> {
    let a = num::radians(degrees.f());
    let (c, s) = (Float(num::cos(a)?), Float(num::sin(a)?));
    let (o, l) = (Int(0), Int(1));
    Ok(match axis {
        0 => [[l, o, o], [o, c, -s], [o, s, c]],
        1 => [[c, o, s], [o, l, o], [-s, o, c]],
        _ => [[c, -s, o], [s, c, o], [o, o, l]],
    })
}

pub fn mul(a: &M3, b: &M3) -> M3 {
    std::array::from_fn(|i| std::array::from_fn(|j| num::sum((0..3).map(|k| a[i][k] * b[k][j]))))
}

/// Daz axes to Blender's
pub const C: [[f64; 3]; 3] = [[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]];
pub const CT: [[f64; 3]; 3] = [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.0, -1.0, 0.0]];

fn three(v: &Value) -> Result<[Num; 3]> {
    match v {
        Value::Array(a) if a.len() == 3 => Ok([num(&a[0])?, num(&a[1])?, num(&a[2])?]),
        Value::Array(a) if a.len() > 3 => Err(Error::Value("too many values to unpack (expected 3)".into())),
        Value::Array(a) => Err(Error::Value(format!("not enough values to unpack (expected 3, got {})", a.len()))),
        other => Err(Error::Type(format!("cannot unpack non-iterable {} object", type_name(other)))),
    }
}

/// M (Daz space): a view direction d sees the map where its own direction is M d.
pub fn dome_matrix(env: &Value) -> Result<M3> {
    let [ox, oy, oz] = three(get(env, "orientation")?)?;
    let mut m = rot(1, -oy)?;
    let rs = [rot(0, -ox)?, rot(2, -oz)?, rot(1, num(get(env, "rotation")?)?)?];
    for r in &rs {
        m = mul(&m, r);
    }
    Ok(m)
}

/// Blender's XYZ Euler angles (radians) of a rotation matrix (m = Rz Ry Rx).
fn euler_xyz(m: &M3) -> Result<[f64; 3]> {
    let sy = num::max(Float(-1.0), num::min(Float(1.0), -m[2][0]));
    let y = num::asin(sy.f())?;
    let (x, z);
    if sy.abs() < 0.999999 {
        x = num::atan2(m[2][1].f(), m[2][2].f());
        z = num::atan2(m[1][0].f(), m[0][0].f());
    } else {
        // gimbal lock: put it all in x
        x = num::atan2((-m[1][2]).f(), m[1][1].f());
        z = 0.0;
    }
    Ok([x, y, z])
}

/// The rotation (XYZ Euler, radians) of a Vector Mapping node between the world's direction and an equirectangular
/// Environment Texture in Blender, for an Environment record.
pub fn dome_mapping(env: &Value) -> Result<[f64; 3]> {
    let c = C.map(|r| r.map(Float));
    let ct = CT.map(|r| r.map(Float));
    euler_xyz(&mul(&mul(&c, &dome_matrix(env)?), &ct))
}

/// The direction towards the sun (Daz space, unit) for a SunSky record: from `sun_node` when Daz's SS Sun Node is set
/// (the sun shines down that node's -Z, as a distant light does), else the sun's position at the record's day, time
/// and place (an almanac formula, within 0.5 degrees of where Iray draws it).
pub fn sun_direction(sky: &Value) -> Result<[Num; 3]> {
    if let Some(node) = get_opt(sky, "sun_node")? {
        let d = [num(at(at(node, 0)?, 2)?)?, num(at(at(node, 1)?, 2)?)?, num(at(at(node, 2)?, 2)?)?]; // +Z
        let n = num::sqrt(num::sum(d.iter().map(|c| *c * *c)).f())?;
        let n = if n != 0.0 { n } else { 1.0 };
        return Ok(d.map(|c| Float(c.f() / n)));
    }
    let day = num(get(sky, "day")?)?;
    let time = num(get(sky, "time")?)?;
    let utc = num(get(sky, "utc_offset")?)?;
    let jd = (day - 0.5 + (time.div(Float(3600.0))? - utc).div(Float(24.0))?).f();
    let n = jd - 2451545.0;
    let mean_long = num::radians(num::fmod(280.460 + 0.9856474 * n, 360.0)?);
    let g = num::radians(num::fmod(357.528 + 0.9856003 * n, 360.0)?);
    let ecl = mean_long + num::radians(1.915 * num::sin(g)? + 0.020 * num::sin(2.0 * g)?);
    let eps = num::radians(23.439 - 0.0000004 * n);
    let ra = num::atan2(num::cos(eps)? * num::sin(ecl)?, num::cos(ecl)?);
    let dec = num::asin(num::sin(eps)? * num::sin(ecl)?)?;
    let gmst = num::fmod(18.697374558 + 24.06570982441908 * n, 24.0)?;
    let lon = num(get(sky, "longitude")?)?.div(Float(15.0))?.f();
    let hour = num::radians((gmst + lon) * 15.0) - ra;
    let lat = num::radians(num(get(sky, "latitude")?)?.f());
    let elev = num::asin(num::sin(lat)? * num::sin(dec)? + num::cos(lat)? * num::cos(dec)? * num::cos(hour)?)?;
    let az = num::atan2(-num::sin(hour)?, num::tan(dec)? * num::cos(lat)? - num::sin(lat)? * num::cos(hour)?); // from north
    Ok([
        Float(num::cos(elev)? * num::sin(az)?),
        Float(num::sin(elev)?),
        Float(-num::cos(elev)? * num::cos(az)?),
    ])
}

// ------------------------------------------------------------------ tone mapping

/// Pixel value per unit of radiance (Blender's world strength 1) that Iray's tone mapper gives, before its curve.
pub fn exposure_scale(tm: &Value) -> Result<Num> {
    if !truthy(get(tm, "enabled")?) {
        return Ok(Float(TONE_OFF));
    }
    let iso = num(get(tm, "film_iso")?)?;
    if iso <= 0.0 {
        return Ok(TONE_ISO0 * num(get(tm, "cm2_factor")?)?);
    }
    let shutter = Float(128.0).div(num(get(tm, "shutter_speed")?)?)?;
    let stop = num::float_pow(Float(8.0).div(num(get(tm, "f_stop")?)?)?.f(), 2.0)?;
    Ok((TONE_ISO * iso).div(Float(100.0))? * shutter * stop * num(get(tm, "cm2_factor")?)?)
}

/// Blender's view exposure (stops) for a ToneMapping record.
pub fn exposure(tm: &Value) -> Result<f64> {
    num::log2(exposure_scale(tm)?.f())
}

/// What Iray's tone mapper makes of the grey `x` (radiance times `exposure_scale`): the display's linear light, 0 to 1 (a
/// Gamma other than 2.2 is taken into it). Burn Highlights b: x (1 + b x) / (1 + x); Crush Blacks k: c i + c^(1 + 2k)
/// (1 - i) with i = sqrt(c), below white (root plan item 113; platform-facts.md "Tone mapping").
pub fn tone_curve(tm: &Value, x: f64) -> Result<f64> {
    let setting = |key: &str| Ok::<_, Error>(num(get(tm, key)?)?.f());
    let (burn, crush, gamma) = (setting("burn_highlights")?, setting("crush_blacks")?, setting("gamma")?);
    let mut c = fdiv(x * (1.0 + burn * x), 1.0 + x)?;
    let i = c.max(0.0).sqrt();
    if i < 1.0 {
        c = c * i + c.powf(1.0 + 2.0 * crush) * (1.0 - i);
    }
    Ok(c.max(0.0).powf(fdiv(2.2, gamma)?).min(1.0))
}

/// The light that Blender's Standard view shows as `v`, 0 to 1 (IEC 61966-2-1).
fn srgb_light(v: f64) -> f64 {
    if v <= 0.04045 { v / 12.92 } else { ((v + 0.055) / 1.055).powf(2.4) }
}

/// The points of [`view_curve`] are half a stop apart, from its white down to 1/256 of it, then black: Blender reads a
/// curve at 256 even steps and goes straight between them.
const CURVE_HALF_STOPS: i32 = 16;

/// The curve of Blender's view settings that makes its Standard view, at [`exposure`], show a grey as Iray's tone mapper
/// does: `white_level` and `points` (x, y, x, y, ...; x of the white level, rising). None when Standard alone does, but
/// for sRGB's own curve near black, which is darker (6/255 at 0.01, under 3/255 from 0.05 up): a curve is laid for the
/// light and not for what the exposure makes of it, so without one the user's own exposure stays free of it. Blender puts
/// the curve before the exposure, so both are of the light as it is.
pub fn view_curve(tm: &Value) -> Result<Option<Dict>> {
    let is = |key: &str, plain: f64| Ok::<_, Error>((num(get(tm, key)?)?.f() - plain).abs() < 1e-6);
    if !truthy(get(tm, "enabled")?) || (is("burn_highlights", 1.0)? && is("crush_blacks", 0.0)? && is("gamma", 2.2)?) {
        return Ok(None);
    }
    let scale = exposure_scale(tm)?.f();
    // where the burn reaches white: 1 / sqrt(b); a burn near 0 hardly does, so the curve ends 2 stops over white and
    // goes on as it ends there
    let burn = num(get(tm, "burn_highlights")?)?.f();
    let white = if burn > 0.0 { (1.0 / burn.sqrt()).clamp(1.0, 4.0) } else { 4.0 };
    let mut points = vec![0.0, 0.0];
    for n in (0..=CURVE_HALF_STOPS).rev() {
        let x = 0.5f64.powf(f64::from(n) / 2.0);
        // as Iray shows it, to the power 1/2.2; Standard shows it with sRGB's curve
        points.extend([x, fdiv(srgb_light(tone_curve(tm, x * white)?.powf(1.0 / 2.2)), scale)?]);
    }
    let mut out = Dict::default();
    out.set("white_level", Out::F(fdiv(white, scale)?));
    out.set("points", Out::Floats(points));
    Ok(Some(out))
}

/// (strength, per_area) of Iray Uber's Luminance `value` in `units`: Blender's emission strength, to be divided by
/// the surface's area in m^2 when per_area; None for units Daz does not have.
pub fn emission_strength(units: Option<&str>, value: Num, efficacy: Num) -> (Option<Num>, bool) {
    let Some(units) = units else { return (None, false) };
    if let Some((_, f)) = EMISSION_UNITS.iter().find(|(k, _)| *k == units) {
        return (Some(value * *f * EMISSION_CD), false);
    }
    match units {
        "lm" => (Some(value * EMISSION_CD), true),
        "W" => (Some(value * efficacy * EMISSION_CD), true),
        _ => (None, false),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    fn light(extra: Value) -> Value {
        let mut l = json!({"kind": "point", "shape": "point", "photometric": true, "flux": 15000.0, "intensity": 1.0,
            "intensity_scale": 1.0, "color": [1.0, 1.0, 1.0], "temperature": 6500.0, "width": 10.0, "height": 10.0,
            "spread_angle": 60.0, "beam_exponent": 4, "two_sided": false});
        for (k, v) in extra.as_object().unwrap() {
            l[k] = v.clone();
        }
        l
    }

    #[test]
    fn units_and_shapes() {
        let rgb = temperature_rgb(6500.0).unwrap();
        assert!((luminance(rgb.map(Float)) - 1.0).abs() < 1e-12);
        assert!(rgb[0] > 0.9 && rgb[2] > 0.9);
        let b = blender_light(&light(json!({}))).unwrap();
        let keys: Vec<&str> = b.0.iter().map(|(k, _)| *k).collect();
        assert_eq!(keys, ["rgb", "temperature", "approximate", "back", "spot_area", "color_only", "type", "energy", "radius"]);
        assert_eq!(b.get("energy"), Some(&Out::F(POINT_FLUX * LUX * 15000.0)));
        let spot = blender_light(&light(json!({"kind": "spot", "shape": "sphere"}))).unwrap();
        assert_eq!(spot.get("type"), Some(&Out::Str("AREA".into())));
        assert_eq!(spot.get("beam_exponent"), Some(&Out::Val(json!(4))));
        assert!(matches!(spot.get("approximate"), Some(Out::Str(m)) if m == "a sphere spot light becomes a rectangular spot light"));
        assert!(matches!(blender_light(&light(json!({"kind": "spot", "shape": "cone"}))), Err(Error::Key(k)) if k == "cone"));
        let mut no_width = light(json!({}));
        no_width.as_object_mut().unwrap().remove("width");
        assert!(matches!(blender_light(&no_width), Err(Error::Key(k)) if k == "width"));
        assert_eq!(spot_profile(&light(json!({})), Int(0)).unwrap(), 1.0);
        assert_eq!(spot_profile(&light(json!({})), Int(40)).unwrap(), 0.0);
        assert!(matches!(emission_strength(Some("kcd/m^2"), Int(2), Float(15.0)), (Some(Float(x)), false) if x == 2.0 * 1000.0 * EMISSION_CD));
    }

    #[test]
    fn sky_and_dome() {
        assert_eq!(sky_ratios(Float(39.93)), (vec![2.607, 2.353, 2.428], vec![0.728, 0.817, 0.870]));
        assert_eq!(sky_ratios(Int(0)).0, vec![8.091, 7.211, 5.258]);
        let m = dome_mapping(&json!({"orientation": [0, 0, 0], "rotation": 0})).unwrap();
        assert!(m.iter().all(|x| x.abs() < 1e-12));
        let w = sky_world(&json!({"sun_node": [[1, 0, 0, 0], [0, 0, 1, 0], [0, -1, 0, 0], [0, 0, 0, 1]], "multiplier": 0.10132})).unwrap();
        assert_eq!(w.get("strength"), Some(&Out::F(SKY_K * 0.10132 / SKY_MULTIPLIER)));
        let ies = "IESNA:LM-63-2002\nTILT=NONE\n1 1000 1 3 1 1 2 0 0 0\n1 1 100\n0 45 90\n0\n100 100 100\n";
        let f = ies_flux(ies).unwrap().unwrap();
        assert!((f - 2.0 * PI * 100.0).abs() < 1e-9, "{f}");
        assert_eq!(ies_flux("no tilt").unwrap(), None);
        assert!(exposure(&json!({"enabled": false})).unwrap() == TONE_OFF.log2());
    }

    fn tone(burn: f64, crush: f64, gamma: f64) -> Value {
        json!({"enabled": true, "film_iso": 100.0, "shutter_speed": 128.0, "f_stop": 8.0, "cm2_factor": 1.0,
            "burn_highlights": burn, "crush_blacks": crush, "gamma": gamma})
    }

    /// The 8-bit values are worked out by hand from the formula, e.g. burn 0.25 at 1: 1.25 / 2 = 0.625, to the power
    /// 1/2.2 = 0.8077, times 255 = 206.
    #[test]
    fn tone_mapping_curve() {
        for (burn, crush, values) in [
            (1.0, 0.0, [(0.18, 117.0), (0.5, 186.0), (1.0, 255.0), (4.0, 255.0)]),
            (0.25, 0.0, [(0.18, 111.0), (0.5, 163.0), (1.0, 206.0), (2.0, 255.0)]),
            (0.25, 0.2, [(0.18, 93.0), (0.5, 154.0), (1.0, 203.0), (2.0, 255.0)]),
            (0.0, 0.0, [(0.18, 108.0), (0.5, 155.0), (1.0, 186.0), (1000.0, 255.0)]),
        ] {
            for (x, want) in values {
                let got = tone_curve(&tone(burn, crush, 2.2), x).unwrap().powf(1.0 / 2.2) * 255.0;
                assert!((got - want).abs() <= 0.6, "burn {burn}, crush {crush}, {x}: {got} instead of {want}");
            }
        }
        // Gamma 1.1 halves the power: 0.5^(2.2 / 1.1) = 0.25
        assert!((tone_curve(&tone(1.0, 0.0, 1.1), 0.5).unwrap() - 0.25).abs() < 1e-12);
    }

    #[test]
    fn tone_mapping_view_curve() {
        assert_eq!(view_curve(&tone(1.0, 0.0, 2.2)).unwrap(), None);
        let mut off = tone(0.25, 0.2, 2.2);
        off["enabled"] = json!(false);
        assert_eq!(view_curve(&off).unwrap(), None);
        // a curve read as Blender does (straight between its points), then the exposure's scale, 2.688 here
        for (burn, crush, white) in [(0.25, 0.2, 2.0), (0.5, 0.0, 2.0f64.sqrt()), (1.0, 0.2, 1.0), (0.0, 0.0, 4.0)] {
            let tm = tone(burn, crush, 2.2);
            let d = view_curve(&tm).unwrap().unwrap();
            let (Some(Out::F(level)), Some(Out::Floats(p))) = (d.get("white_level"), d.get("points")) else { panic!() };
            assert!((level * 2.688 - white).abs() < 1e-9, "{level}");
            assert_eq!((p.len(), p[0], p[1], p[p.len() - 2]), (36, 0.0, 0.0, 1.0));
            for x in [0.01, 0.02, 0.05, 0.18, 0.5, 0.9] {
                let at = x / 2.688 / level;
                let k = (2..p.len()).step_by(2).find(|k| p[*k] >= at).unwrap();
                let y = p[k - 1] + (p[k + 1] - p[k - 1]) * (at - p[k - 2]) / (p[k] - p[k - 2]);
                // what sRGB's curve shows of the light, as in Blender
                let light = y * 2.688;
                let got = if light <= 0.0031308 { light * 12.92 } else { 1.055 * light.powf(1.0 / 2.4) - 0.055 };
                let want = tone_curve(&tm, x).unwrap().powf(1.0 / 2.2);
                assert!((got - want).abs() * 255.0 < 2.0, "{burn} {crush} {x}: {got} {want}");
            }
        }
    }
}
