// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `material`: Daz material -> Principled recipe (plan item 5; was tests/test_material.py, plan item 29.3).
//! Property sets are written here by hand; expected values come from the formulas the module documents (Iray's MDL,
//! Kokhanovsky's fit, plan item 18.2's model of what Iray shows), worked out here per channel.

mod common;

use common::{close, set};
use dbb_format::Error;
use dbb_format::lights;
use dbb_format::material::{self as M, Channel, Const, Lobe, Normal, Recipe, Specular};
use dbb_format::value::{Dict, Value};
use std::collections::HashMap;

type Ch = Channel<String>;

/// A property: a number, a colour, a flag or a choice; `FM`/`CM` with a map
#[derive(Clone, Copy, Debug)]
enum P {
    F(f64),
    C([f64; 3]),
    B(bool),
    S(&'static str),
    FM(f64, &'static str),
    CM([f64; 3], &'static str),
}

use P::*;

fn list3(c: [f64; 3]) -> Value {
    Value::List(c.iter().map(|&x| Value::Float(x)).collect())
}

/// A MaterialValue (spec/FORMAT.md): {"value", "image"}
fn prop(p: P) -> Value {
    let (value, image) = match p {
        F(x) => (Value::Float(x), None),
        C(c) => (list3(c), None),
        B(b) => (Value::Bool(b), None),
        S(s) => (Value::str(s), None),
        FM(x, i) => (Value::Float(x), Some(i)),
        CM(c, i) => (list3(c), Some(i)),
    };
    let mut d = Dict::new();
    d.insert("value", value);
    d.insert("image", image.map_or(Value::Null, Value::str));
    Value::Dict(d)
}

/// A Material record named "Surface"
fn mat(shader: &str, props: &[(&str, P)]) -> Value {
    let mut d = Dict::new();
    for (label, p) in props {
        d.insert(*label, prop(*p));
    }
    let mut m = Dict::new();
    m.insert("name", Value::str("Surface"));
    m.insert("shader", Value::str(shader));
    m.insert("properties", Value::Dict(d));
    Value::Dict(m)
}

/// `overrides` over `defaults` (a label given again keeps its place)
fn with(defaults: &[(&'static str, P)], overrides: &[(&'static str, P)]) -> Vec<(&'static str, P)> {
    let mut out = defaults.to_vec();
    for (label, p) in overrides {
        match out.iter_mut().find(|(l, _)| l == label) {
            Some(e) => e.1 = *p,
            None => out.push((*label, *p)),
        }
    }
    out
}

const UBER_DEFAULTS: [(&str, P); 18] = [
    ("Base Mixing", S("PBR Metallicity/Roughness")),
    ("Base Color", C([0.5, 0.5, 0.5])),
    ("Metallicity", F(0.0)),
    ("Glossy Layered Weight", F(0.0)),
    ("Glossy Reflectivity", F(0.5)),
    ("Glossy Roughness", F(0.3)),
    ("Glossy Color", C([1.0, 1.0, 1.0])),
    ("Dual Lobe Specular Weight", F(0.0)),
    ("Translucency Weight", F(0.0)),
    ("Refraction Weight", F(0.0)),
    ("Refraction Index", F(1.5)),
    ("Thin Walled", B(true)),
    ("Top Coat Weight", F(0.0)),
    ("Cutout Opacity", F(1.0)),
    ("Emission Color", C([0.0, 0.0, 0.0])),
    ("Normal Map", F(1.0)),
    ("Base Bump", F(0.0)),
    ("UV Set", S("Default UVs")),
];

fn uber(overrides: &[(&'static str, P)]) -> Value {
    mat("Iray Uber", &with(&UBER_DEFAULTS, overrides))
}

const SKIN: [(&str, P); 25] = [
    ("Diffuse Enable", B(true)),
    ("Base Color", CM([1.0, 1.0, 1.0], "C:/t/d.jpg")),
    ("Translucency Enable", B(true)),
    ("Translucency Weight", F(0.8)),
    ("Translucency Color", CM([1.0, 1.0, 1.0], "C:/t/t.jpg")),
    ("Transmission Enable", B(true)),
    ("Transmitted Color", C([0.95, 0.2, 0.1])),
    ("Transmitted Measurement Distance", F(0.1)),
    ("SSS Enable", B(true)),
    ("Scattering Measurement Distance", F(0.015)),
    ("Dual Lobe Specular Enable", B(true)),
    ("Dual Lobe Specular Weight", F(1.0)),
    ("Dual Lobe Specular Reflectivity", F(0.5)),
    ("Dual Lobe Specular Roughness Mult", F(1.0)),
    ("Specular Lobe 1 Roughness", F(0.6)),
    ("Specular Lobe 2 Roughness Mult", F(0.4)),
    ("Dual Lobe Specular Ratio", F(0.15)),
    ("Top Coat Enable", B(false)),
    ("Top Coat Weight", F(1.0)),
    ("Metallicity Enable", B(false)),
    ("Metallicity", F(1.0)),
    ("Makeup Enable", B(false)),
    ("Makeup Weight", F(1.0)),
    ("Bump Enable", B(true)),
    ("Normal Map", FM(1.0, "C:/t/n.jpg")),
];

fn skin(overrides: &[(&'static str, P)]) -> Value {
    mat("PBRSkin", &with(&SKIN, overrides))
}

/// A G9 hair's labels (values made up)
const HAIR: [(&str, P); 16] = [
    ("Hair Root Color", C([0.2, 0.1, 0.05])),
    ("Hair Tip Color", C([0.6, 0.4, 0.2])),
    ("Hair Root Highlight", C([0.5, 0.5, 0.5])),
    ("Hair Tip Highlight", C([0.9, 0.9, 0.9])),
    ("Root Transmission Color", C([0.3, 0.2, 0.1])),
    ("Tip Transmission Color", C([0.7, 0.5, 0.3])),
    ("Root To Tip Bias", F(0.5)),
    ("Root to Tip Gain", F(0.5)),
    ("Glossy Layer Weight", F(0.8)),
    ("Base Roughness", F(0.4)),
    ("Highlight Weight", F(0.25)),
    ("Highlight Roughness", F(0.2)),
    ("Roughness Squared", B(true)),
    ("Cutout Opacity", FM(1.0, "C:/t/hair_alpha.png")),
    ("Bump", F(0.0)),
    ("UV Set", S("Default UVs")),
];

fn recipe_with(m: &Value, f: &dyn Fn(&str) -> String) -> Recipe<String> {
    let mut resolve = |v: &Value| -> dbb_format::Result<Option<String>> { Ok(v.as_str().map(f)) };
    M::recipe(m, &mut resolve).unwrap_or_else(|e| panic!("recipe: {e}"))
}

/// The recipe with images as they are (Python's default resolve)
fn recipe(m: &Value) -> Recipe<String> {
    recipe_with(m, &|p| p.to_string())
}

fn recipe_err(m: &Value) -> Error {
    let mut resolve = |v: &Value| -> dbb_format::Result<Option<String>> { Ok(v.as_str().map(str::to_string)) };
    M::recipe(m, &mut resolve).expect_err("recipe gave a recipe")
}

#[track_caller]
fn input<'a>(r: &'a Recipe<String>, name: &str) -> &'a Ch {
    r.inputs.get(name).unwrap_or_else(|| panic!("no input {name:?}: {:?}", r.inputs))
}

#[track_caller]
fn scalar(ch: &Ch) -> f64 {
    match M::constant(ch).expect("constant") {
        Some(Const::S(x)) => x,
        other => panic!("{other:?} is not one number"),
    }
}

#[track_caller]
fn colour(ch: &Ch) -> Vec<f64> {
    match M::constant(ch).expect("constant") {
        Some(Const::T(v)) => v,
        other => panic!("{other:?} is not a colour"),
    }
}

#[track_caller]
fn near(a: f64, b: f64, tol: f64) {
    assert!((a - b).abs() <= tol, "{a} vs {b} (tolerance {tol})");
}

fn v(x: f64) -> Ch {
    Channel::value(x)
}

fn v3(c: [f64; 3]) -> Ch {
    Channel::rgb(c)
}

fn tex(path: &str, data: bool) -> Ch {
    Channel::Texture { path: path.to_string(), data }
}

fn prod(factors: Vec<Ch>) -> Ch {
    Channel::Product(factors)
}

fn one_minus(x: Ch) -> Ch {
    Channel::OneMinus(Box::new(x))
}

fn mix_of(fac: Ch, a: Ch, b: Ch) -> Ch {
    Channel::Mix(Box::new(fac), Box::new(a), Box::new(b))
}

/// A channel's value per colour channel with each texture replaced by maps[path] (default 1)
fn ev(ch: &Ch, maps: &HashMap<&str, [f64; 3]>) -> [f64; 3] {
    let mean = |x: [f64; 3]| (x[0] + x[1] + x[2]) / 3.0;
    match ch {
        Channel::Texture { path, .. } => maps.get(path.as_str()).copied().unwrap_or([1.0; 3]),
        Channel::Value(Const::S(x)) => [*x; 3],
        Channel::Value(Const::T(t)) => [t[0], t[1], t[2]],
        Channel::Product(fs) => fs.iter().fold([1.0; 3], |out, f| {
            let x = ev(f, maps);
            [out[0] * x[0], out[1] * x[1], out[2] * x[2]]
        }),
        Channel::OneMinus(x) => ev(x, maps).map(|c| 1.0 - c),
        Channel::Mix(fac, a, b) => {
            let (f, a, b) = (mean(ev(fac, maps)), ev(a, maps), ev(b, maps));
            [0, 1, 2].map(|i| a[i] + (b[i] - a[i]) * f)
        }
        Channel::Sum(ts) => ts.iter().fold([0.0; 3], |out, t| {
            let x = ev(t, maps);
            [out[0] + x[0], out[1] + x[1], out[2] + x[2]]
        }),
        Channel::Mono(x, mode) => {
            let x = ev(x, maps);
            [if mode == "max" { x[0].max(x[1]).max(x[2]) } else { mean(x) }; 3]
        }
        Channel::Quotient(a, b) => {
            let (a, b) = (ev(a, maps), ev(b, maps));
            [0, 1, 2].map(|i| a[i] / b[i].max(M::QUOTIENT_FLOOR))
        }
        Channel::Other(o) => panic!("{o:?} in a recipe"),
    }
}

fn maps<const N: usize>(items: [(&'static str, [f64; 3]); N]) -> HashMap<&'static str, [f64; 3]> {
    items.into_iter().collect()
}

/// Kokhanovsky's spherical albedo (the module's interior reflectance, as its docs give the formula)
fn albedo(sa: &[f64], ss: &[f64]) -> Vec<f64> {
    sa.iter()
        .zip(ss)
        .map(|(a, s)| {
            if *a <= 0.0 {
                return 1.0;
            }
            let s = (a / (a + s)).sqrt();
            (1.0 - s) * (1.0 - 0.139 * s) / (1.0 + 1.17 * s)
        })
        .collect()
}

/// Plan item 18.2's model of what Iray shows of a translucent surface over a volume (per channel); `dark`: what the
/// layers over it leave of the reflected part and of the volume's.
fn skin_brightness(base: [f64; 3], tw: f64, tcol: [f64; 3], k: &[f64], effect: &str, dark: (f64, f64)) -> Vec<f64> {
    let (once, passes) = dark;
    let peak = base[0].max(base[1]).max(base[2]);
    let (wd, tint) = if effect == "Scatter & Transmit" || effect == "Scatter & Transmit Intensity" {
        let mono = if effect.ends_with("Intensity") { peak } else { (base[0] + base[1] + base[2]) / 3.0 };
        ((1.0 - tw) * mono, base.map(|b| b / peak))
    } else {
        (1.0 - tw, base)
    };
    (0..3)
        .map(|c| {
            let r = wd * tint[c];
            r * once + (1.0 - wd).powi(2) * tcol[c].powi(2) * k[c] / (1.0 - r * k[c]) * passes
        })
        .collect()
}

fn max_of(xs: &[f64]) -> f64 {
    xs.iter().copied().fold(f64::MIN, f64::max)
}

fn neg_log(cs: [f64; 3], d: f64) -> Vec<f64> {
    cs.iter().map(|c| -c.ln() / d).collect()
}

// ------------------------------------------------------------------ families and helpers

/// Every Texture in a channel tree
fn textures<O>(ch: &Channel<O>) -> Vec<&Channel<O>> {
    match ch {
        Channel::Texture { .. } => vec![ch],
        Channel::Product(xs) | Channel::Sum(xs) => xs.iter().flat_map(textures).collect(),
        Channel::OneMinus(x) | Channel::Mono(x, _) => textures(x),
        Channel::Mix(fac, a, b) => [fac, a, b].into_iter().flat_map(|x| textures(x)).collect(),
        Channel::Quotient(a, b) => [a, b].into_iter().flat_map(|x| textures(x)).collect(),
        Channel::Value(_) | Channel::Other(_) => vec![],
    }
}

#[test]
fn family() {
    let f = |s: &str| M::family(&Value::str(s)).unwrap();
    assert_eq!(f("Iray Uber"), M::FAMILY_UBER);
    assert_eq!(f("  iray uber shader \n"), M::FAMILY_UBER);
    assert_eq!(f("Uber Iray"), M::FAMILY_UBER);
    assert_eq!(f("PBRSkin"), M::FAMILY_PBRSKIN);
    for other in ["DAZ Studio Default", "AoA_Subsurface", "omUberSurface", "", "PBRSkin2"] {
        assert_eq!(f(other), M::FAMILY_GENERIC, "{other}");
    }
    for none in [Value::Null, Value::Int(0), Value::List(vec![])] {
        assert_eq!(M::family(&none).unwrap(), M::FAMILY_GENERIC);
    }
    for hair in ["Blended Dual Lobe Hair", "Dual Lobe Hair"] {
        assert_eq!(f(hair), M::FAMILY_HAIR, "{hair}");
    }
    // `(shader or "").strip()`: a true value that is no str has no strip
    match M::family(&Value::Int(3)) {
        Err(Error::Attribute(m)) => assert_eq!(m, "'int' object has no attribute 'strip'"),
        other => panic!("{other:?}"),
    }
}

#[test]
fn ior_from_reflectivity() {
    // reflectivity 0.5: normal reflectance 0.08 x 0.5 = 4 %, sqrt 0.2, IOR 1.2 / 0.8
    near(M::ior_from_reflectivity(0.5).unwrap(), 1.5, 1e-12);
    assert!(M::ior_from_reflectivity(1.0).unwrap() > M::ior_from_reflectivity(0.5).unwrap());
    near(M::ior_from_f0(0.04).unwrap(), 1.5, 1e-12);
    // kept within 1e-6..0.999
    assert_eq!(M::ior_from_f0(-1.0).unwrap(), M::ior_from_f0(1e-6).unwrap());
    assert_eq!(M::ior_from_f0(5.0).unwrap(), M::ior_from_f0(0.999).unwrap());
}

#[test]
fn bias_and_gain() {
    for t in [0.0, 0.25, 0.5, 0.75, 1.0] {
        near(M::bias_and_gain(t, 0.5, 0.5), t, 1e-12); // 0.5 / 0.5 is the identity
    }
    assert!(M::bias_and_gain(0.5, 0.8, 0.5) > 0.5); // bias above 0.5 moves the tip colour rootwards
    near(M::root_to_tip_mean(0.5, 0.5, 256).unwrap(), 0.5, 1e-12);
    assert!(M::root_to_tip_mean(0.2, 0.5, 256).unwrap() < 0.5);
    assert!(M::root_to_tip_mean(0.8, 0.5, 256).unwrap() > 0.5);
    assert!(matches!(M::root_to_tip_mean(0.5, 0.5, 0), Err(Error::ZeroDivision(_))));
}

#[test]
fn channels_fold() {
    let t = tex("C:/t/a.jpg", true);
    assert_eq!(M::constant(&mix_of(v(0.5), v(0.0), v(1.0))).unwrap(), Some(Const::S(0.5)));
    assert_eq!(M::constant(&prod(vec![v(0.5), t.clone()])).unwrap(), None);
    assert_eq!(textures(&mix_of(t.clone(), v(1.0), one_minus(t.clone()))), vec![&t, &t]);
    assert_eq!(M::nominal(&prod(vec![v(0.5), t.clone()])).unwrap(), 0.5);
    let sum = Channel::Sum(vec![v(0.25), v3([0.5, 0.25, 0.0])]);
    assert_eq!(M::constant(&sum).unwrap(), Some(Const::T(vec![0.75, 0.5, 0.25])));
    assert_eq!(textures(&Channel::Sum(vec![t.clone(), prod(vec![v(2.0), t.clone()])])), vec![&t, &t]);
    assert_eq!(M::nominal(&Channel::Sum(vec![t.clone(), v(0.5)])).unwrap(), 1.5);
    // a texture under OneMinus counts 0.5
    assert_eq!(M::nominal(&one_minus(t.clone())).unwrap(), 0.5);
    let c = tex("C:/t/c.jpg", false);
    assert_eq!(M::constant(&M::mono(&v3([0.2, 0.4, 0.9]), "max").unwrap()).unwrap(), Some(Const::S(0.9)));
    near(scalar(&M::mono(&v3([0.2, 0.4, 0.9]), "average").unwrap()), 0.5, 1e-15);
    assert_eq!(M::mono(&c, "max").unwrap(), Channel::Mono(Box::new(c.clone()), "max".into()));
    let q = M::quotient(&Channel::Value(Const::T(vec![0.2, 0.4])), &v(0.0)).unwrap();
    assert_eq!(M::constant(&q).unwrap(), Some(Const::T(vec![0.2 / 1e-4, 0.4 / 1e-4])));
    assert_eq!(M::quotient(&c, &v(0.5)).unwrap(), prod(vec![c.clone(), v(2.0)]));
    let q = M::quotient(&c, &M::mono(&c, "max").unwrap()).unwrap();
    assert_eq!(textures(&q), vec![&c, &c]);
    assert_eq!(M::constant(&q).unwrap(), None);
}

#[test]
fn channel_products_and_sums() {
    let t = tex("C:/t/a.jpg", true);
    // times zero is zero, times one the other factor, products flatten
    assert_eq!(M::times(&t, &v(0.0)).unwrap(), v(0.0));
    assert_eq!(M::times(&v3([0.0; 3]), &t).unwrap(), v3([0.0; 3]));
    assert_eq!(M::times(&v(1.0), &t).unwrap(), t);
    assert_eq!(M::times(&t, &v(1.0)).unwrap(), t);
    assert_eq!(M::times(&v(2.0), &v3([0.5, 1.0, 1.5])).unwrap(), v3([1.0, 2.0, 3.0]));
    assert_eq!(M::times(&prod(vec![v(2.0), t.clone()]), &t).unwrap(), prod(vec![v(2.0), t.clone(), t.clone()]));
    // a white colour is not folded away (only a plain 1)
    assert_eq!(M::times(&v3([1.0; 3]), &t).unwrap(), prod(vec![v3([1.0; 3]), t.clone()]));
    // sums: constants fold, zero terms drop
    assert_eq!(M::sum(&[v(0.25), v(0.5)]).unwrap(), v(0.75));
    assert_eq!(M::sum(&[t.clone(), v(0.0)]).unwrap(), t);
    assert_eq!(M::sum(&[t.clone(), v(0.5)]).unwrap(), Channel::Sum(vec![t.clone(), v(0.5)]));
    // mix: by a constant factor, equal ends, folded
    assert_eq!(M::mix(&v(0.0), &t, &v(1.0)).unwrap(), t);
    assert_eq!(M::mix(&v(1.0), &v(1.0), &t).unwrap(), t);
    assert_eq!(M::mix(&t, &v(0.5), &v(0.5)).unwrap(), v(0.5));
    assert_eq!(M::mix(&v(0.25), &v(0.0), &v(1.0)).unwrap(), v(0.25));
    assert_eq!(M::mix(&t, &v(0.0), &v(1.0)).unwrap(), mix_of(t.clone(), v(0.0), v(1.0)));
    assert_eq!(M::one_minus(&v3([0.25, 0.5, 1.0])).unwrap(), v3([0.75, 0.5, 0.0]));
    assert_eq!(M::one_minus(&t).unwrap(), one_minus(t.clone()));
    // a tuple shorter than three in a sum with a colour: Python's IndexError
    let short = Channel::<String>::Value(Const::T(vec![1.0]));
    assert!(matches!(M::constant(&Channel::Sum(vec![short, v3([1.0; 3])])), Err(Error::Index(_))));
}

// ------------------------------------------------------------------ Iray Uber

#[test]
fn plain_metal_rough() {
    let r = recipe(&uber(&[("Glossy Layered Weight", F(1.0)), ("Glossy Reflectivity", F(0.5))]));
    assert_eq!(M::describe(&r), "uber/opaque");
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.5));
    assert_eq!(input(&r, "Roughness"), &v(0.3));
    assert!(!r.transparent);
    assert_eq!(r.uv.set.as_deref(), Some("Default UVs"));
}

#[test]
fn maps_multiply_and_use_the_right_colour_space() {
    let r = recipe(&uber(&[
        ("Base Color", CM([1.0, 1.0, 1.0], "C:/t/base.jpg")),
        ("Metallicity", FM(1.0, "C:/t/metal.jpg")),
        ("Glossy Layered Weight", FM(1.0, "C:/t/spec.jpg")),
        ("Glossy Reflectivity", FM(0.8, "C:/t/rough.jpg")),
    ]));
    assert_eq!(input(&r, "Metallic"), &tex("C:/t/metal.jpg", true));
    // plan item 18.2: a mapped glossy weight is a second Principled BSDF mixed over the first by the map
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.0));
    let spec = tex("C:/t/spec.jpg", true);
    assert_eq!(
        r.specular,
        Some(Specular {
            weight: spec.clone(),
            level: prod(vec![v(0.8), tex("C:/t/rough.jpg", true)]),
            second: None
        })
    );
    let darkened = one_minus(prod(vec![v(M::LAYER_DARKENING), spec]));
    assert_eq!(input(&r, "Base Color"), &prod(vec![tex("C:/t/base.jpg", false), darkened]));
}

#[test]
fn specular_glossiness_mode() {
    let r = recipe(&uber(&[
        ("Base Mixing", S("PBR Specular/Glossiness")),
        ("Glossiness", FM(0.7, "C:/t/g.jpg")),
        ("Glossy Specular", C([0.04, 0.04, 0.04])),
        ("Metallicity", F(1.0)),
    ]));
    assert_eq!(input(&r, "Roughness"), &one_minus(prod(vec![v(0.7), tex("C:/t/g.jpg", true)])));
    near(scalar(input(&r, "Specular IOR Level")), 0.5, 1e-12); // 0.04 / 0.08
    assert_eq!(input(&r, "Specular Tint"), &v3([1.0; 3]));
    assert_eq!(input(&r, "Metallic"), &v(0.0)); // metallicity is a metal/rough-mode channel
}

#[test]
fn eye_moisture_is_thin_glass() {
    let m = uber(&[
        ("Refraction Weight", F(1.0)),
        ("Refraction Index", F(1.38)),
        ("Thin Walled", B(true)),
        ("Glossy Layered Weight", F(0.4)),
        ("Glossy Roughness", F(0.0)),
        ("Normal Map", FM(1.0, "textures/eye_n.png")),
    ]);
    let r = recipe_with(&m, &|p| if p.starts_with("C:") { p.to_string() } else { format!("D:/pkg/{p}") });
    assert_eq!(M::describe(&r), "uber/thin_glass");
    assert!(r.transparent);
    assert_eq!(r.thin_glass, Some((v(1.0), v3([1.0, 1.0, 1.0]))));
    assert!(r.inputs.get("Transmission Weight").is_none()); // no glass shadows, no refraction needed in EEVEE
    assert_eq!(r.normal, Some(Normal { image: "D:/pkg/textures/eye_n.png".into(), strength: 1.0, detail: None }));
}

#[test]
fn tear_keeps_its_cutout() {
    let r = recipe(&uber(&[("Refraction Weight", F(1.0)), ("Cutout Opacity", FM(1.0, "C:/t/tear_o.jpg"))]));
    assert_eq!(M::describe(&r), "uber/thin_glass");
    assert_eq!(input(&r, "Alpha"), &tex("C:/t/tear_o.jpg", true));
}

#[test]
fn solid_glass() {
    let r = recipe(&uber(&[
        ("Refraction Weight", F(1.0)),
        ("Refraction Index", F(1.45)),
        ("Thin Walled", B(false)),
        ("Metallicity", F(1.0)),
    ]));
    assert_eq!(M::describe(&r), "uber/glass");
    assert_eq!(input(&r, "Transmission Weight"), &v(1.0));
    assert_eq!(input(&r, "IOR"), &v(1.45));
    assert_eq!(input(&r, "Metallic"), &v(0.0));
    assert!(!r.transparent);
}

#[test]
fn eyelashes_are_cutout() {
    let r = recipe(&uber(&[("Base Color", C([0.0, 0.0, 0.0])), ("Cutout Opacity", FM(1.0, "C:/t/lash_c.jpg"))]));
    assert_eq!(M::describe(&r), "uber/cutout");
    assert!(r.transparent);
    assert_eq!(input(&r, "Alpha"), &tex("C:/t/lash_c.jpg", true));
}

#[test]
fn constant_cutout() {
    let r = recipe(&uber(&[("Cutout Opacity", F(0.25))]));
    assert_eq!(input(&r, "Alpha"), &v(0.25));
    assert!(recipe(&uber(&[])).inputs.get("Alpha").is_none());
}

#[test]
fn volume() {
    // Iray Uber: absorption -ln(Transmitted Color) / distance, scattering SSS Amount / distance x (1 - g)
    let props = uber(&[
        ("Transmitted Color", C([0.9, 0.5, 0.4])),
        ("Transmitted Measurement Distance", F(0.5)),
        ("SSS Mode", S("Mono")),
        ("SSS Amount", F(1.0)),
        ("Scattering Measurement Distance", F(0.5)),
        ("SSS Direction", F(0.5)),
    ]);
    let props = common::get(&props, "properties");
    let (sa, ss) = M::volume(props, M::FAMILY_UBER, true, true).unwrap().expect("a volume");
    close(&sa, &neg_log([0.9, 0.5, 0.4], 0.5), 1e-15);
    close(&ss, &[1.0; 3], 1e-15);
    // PBRSkin: scattering -ln(SSS Color) / distance (its default 0.95, 0.45, 0.55); each part can be off
    let (_, ss) = M::volume(props, M::FAMILY_PBRSKIN, true, true).unwrap().unwrap();
    close(&ss, &neg_log([0.95, 0.45, 0.55], 0.5).iter().map(|x| x * 0.5).collect::<Vec<_>>(), 1e-15);
    let (sa, ss) = M::volume(props, M::FAMILY_UBER, false, true).unwrap().unwrap();
    assert_eq!((sa.len(), ss), (3, vec![0.0; 3]));
    assert!(M::volume(props, M::FAMILY_UBER, false, false).unwrap().is_none());
    // Chromatic: SSS Color per channel
    let props = uber(&[
        ("SSS Mode", S("Chromatic")),
        ("SSS Color", C([0.2, 0.4, 0.8])),
        ("Scattering Measurement Distance", F(2.0)),
    ]);
    let (sa, ss) = M::volume(common::get(&props, "properties"), M::FAMILY_UBER, true, true).unwrap().unwrap();
    assert_eq!((sa, ss), (vec![0.0; 3], vec![0.1, 0.2, 0.4]));
}

#[test]
fn volume_skin_with_dual_lobe() {
    let r = recipe(&uber(&[
        ("Thin Walled", B(false)),
        ("Translucency Weight", FM(0.6, "C:/t/tw.jpg")),
        ("Translucency Color", CM([1.0, 1.0, 1.0], "C:/t/sss.jpg")),
        ("Base Color", CM([1.0, 1.0, 1.0], "C:/t/d.jpg")),
        ("Transmitted Color", C([0.8, 0.4, 0.2])),
        ("Transmitted Measurement Distance", F(1.5)),
        ("SSS Mode", S("Mono")),
        ("SSS Amount", F(1.0)),
        ("Scattering Measurement Distance", F(0.5)),
        ("Base Color Effect", S("Scatter Only")),
        ("Dual Lobe Specular Weight", F(1.0)),
        ("Dual Lobe Specular Reflectivity", F(0.6)),
        ("Specular Lobe 1 Roughness", F(0.6)),
        ("Specular Lobe 2 Roughness", F(0.3)),
        ("Dual Lobe Specular Ratio", F(0.25)),
    ]));
    assert_eq!(M::describe(&r), "uber/skin");
    assert_eq!(input(&r, "Subsurface Weight"), &prod(vec![v(0.6), tex("C:/t/tw.jpg", true)]));
    let sa = neg_log([0.8, 0.4, 0.2], 1.5);
    let ss = [2.0; 3]; // SSS Amount 1 over 0.5 cm
    let k = albedo(&sa, &ss);
    let m = maps([("C:/t/tw.jpg", [0.5; 3]), ("C:/t/d.jpg", [0.6, 0.4, 0.3]), ("C:/t/sss.jpg", [0.9, 0.5, 0.4])]);
    let mut found: Vec<&str> = textures(input(&r, "Base Color"))
        .into_iter()
        .map(|t| match t {
            Channel::Texture { path, .. } => path.as_str(),
            _ => unreachable!(),
        })
        .collect();
    found.sort();
    found.dedup();
    assert_eq!(found, ["C:/t/d.jpg", "C:/t/sss.jpg", "C:/t/tw.jpg"]);
    // per pixel: the reflected part plus what comes back out of the volume (Iray Uber's dual lobe: no darkening)
    let want = skin_brightness([0.6, 0.4, 0.3], 0.3, [0.9, 0.5, 0.4], &k, "Scatter Only", (1.0, 1.0));
    close(&ev(input(&r, "Base Color"), &m), &want, 5e-7);
    // subsurface size: the reduced mean free path 1 / (sigma_a + sigma_s'), cm -> m (a mapped Translucency Color does
    // not tint it)
    let lengths: Vec<f64> = sa.iter().zip(ss).map(|(a, s)| 0.01 / (a + s)).collect();
    let longest = max_of(&lengths);
    near(scalar(input(&r, "Subsurface Scale")), longest, 1e-15);
    close(&colour(input(&r, "Subsurface Radius")), &lengths.iter().map(|x| x / longest).collect::<Vec<_>>(), 1e-15);
    // dual lobe of weight 1: the surface's Principled BSDF is lobe 1, a second one lobe 2, mixed in by the ratio
    // (lobe 2's share: the uber-dual-lobe swatch)
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.6));
    assert_eq!(input(&r, "Roughness"), &v(0.6));
    let second = Lobe { roughness: v(0.3), share: v(0.25) };
    assert_eq!(r.specular, Some(Specular { weight: v(1.0), level: v(0.6), second: Some(second) }));
    assert!(r.inputs.get("Thin Wall").is_none());
}

#[test]
fn skin_scale_is_the_mean_free_path() {
    // Genevieve 7's face (Genesis 3): before, the larger measurement distance (10 cm) gave a 5 cm subsurface scale,
    // and light wandered into the eye sockets and mouth in Cycles (dark patches)
    let props = |tint: P| {
        uber(&[
            ("Thin Walled", B(false)),
            ("Translucency Weight", F(0.5)),
            ("Translucency Color", tint),
            ("Transmitted Color", C([0.47, 0.673, 0.673])),
            ("Transmitted Measurement Distance", F(10.0)),
            ("SSS Mode", S("Mono")),
            ("SSS Amount", F(2.0662)),
            ("Scattering Measurement Distance", F(0.75)),
            ("SSS Direction", F(-0.65)),
            ("Base Color Effect", S("Scatter & Transmit")),
        ])
    };
    let r = recipe(&props(C([0.465, 0.03, 0.017])));
    let sigma_t: Vec<f64> = [0.47f64, 0.673, 0.673].iter().map(|t| -t.ln() / 10.0 + 2.0662 / 0.75 * 1.65).collect();
    // plan item 18.2: the Translucency Color tints the radius (red passes, green and blue hardly do)
    let lengths: Vec<f64> = sigma_t.iter().zip([0.465, 0.03, 0.017]).map(|(s, t)| 0.01 / s * t).collect();
    let longest = max_of(&lengths);
    near(scalar(input(&r, "Subsurface Scale")), longest, 1e-12);
    close(&colour(input(&r, "Subsurface Radius")), &lengths.iter().map(|x| x / longest).collect::<Vec<_>>(), 1e-9);
    assert!(scalar(input(&r, "Subsurface Scale")) < 0.003);
    // with a map (Genevieve 7's) its multiplier tints the radius: without it Genevieve 7's ears came out 1.43 x Iray
    // in Cycles, bluish (plan item 18.2)
    let mapped = recipe(&props(CM([0.465, 0.03, 0.017], "C:/t/tc.jpg")));
    for name in ["Subsurface Radius", "Subsurface Scale"] {
        assert_eq!(input(&mapped, name), input(&r, name), "{name}");
    }
}

#[test]
fn translucent_skin_is_darker_than_its_maps() {
    // Iray sends the translucent share into the volume, where part of it is absorbed: a dark, strongly absorbing skin
    // (Laura G9-like values) shows much darker than mixing the base and translucency colours
    let (base, tcol) = ([0.25, 0.12, 0.07], [0.35, 0.18, 0.12]);
    for effect in ["Scatter Only", "Scatter & Transmit"] {
        let r = recipe(&uber(&[
            ("Thin Walled", B(false)),
            ("Translucency Weight", F(0.85)),
            ("Base Color", C(base)),
            ("Translucency Color", C(tcol)),
            ("Transmitted Color", C([0.949, 0.201, 0.101])),
            ("Transmitted Measurement Distance", F(0.1)),
            ("SSS Mode", S("Chromatic")),
            ("SSS Color", C([0.947, 0.44, 0.539])),
            ("Scattering Measurement Distance", F(0.015)),
            ("SSS Direction", F(-0.7)),
            ("Base Color Effect", S(effect)),
        ]));
        let got = colour(input(&r, "Base Color"));
        let reflected = skin_brightness(base, 0.85, [0.0; 3], &[0.0; 3], effect, (1.0, 1.0));
        for c in 0..3 {
            let mixed = base[c] + (tcol[c] - base[c]) * 0.85;
            assert!(got[c] < 0.6 * mixed, "{effect}: {got:?}");
            assert!(got[c] > reflected[c], "{effect}: {got:?}"); // the reflected part, plus what the volume returns
        }
    }
    let white = |effect| {
        let r = recipe(&uber(&[
            ("Thin Walled", B(false)),
            ("Translucency Weight", F(0.5)),
            ("Translucency Color", C([1.0; 3])),
            ("Base Color Effect", S(effect)),
        ]));
        colour(input(&r, "Base Color"))
    };
    // "Scatter & Transmit" sends more light through
    assert!(white("Scatter & Transmit")[0] > white("Scatter Only")[0]);
}

#[test]
fn interior_reflectance() {
    assert_eq!(M::interior_reflectance(None).unwrap(), vec![1.0; 3]);
    let k = M::interior_reflectance(Some(&(vec![0.0, 1.0, 1.0], vec![5.0, 0.0, 9.0]))).unwrap();
    assert_eq!(k[0], 1.0); // no absorption: all light leaves again
    assert_eq!(k[1], 0.0); // no scattering: nothing comes back
    let s = (1.0f64 / 10.0).sqrt(); // sigma_a 1, sigma_s' 9: albedo 0.9
    near(k[2], (1.0 - s) * (1.0 - 0.139 * s) / (1.0 + 1.17 * s), 1e-15);
    // the PBRSkin swatch's volume as exported (plan item 18.2): a Monte Carlo random walk with its Henyey-Greenstein
    // scattering (g -0.7) gave 0.528, 0.415, 0.311 (this fit: 2-5 % low); the dipole used before gave 0.433, 0.310,
    // 0.210
    let sa = neg_log([0.949, 0.201, 0.101], 0.1);
    let ss: Vec<f64> = neg_log([0.94896, 0.44232, 0.54180], 0.015).iter().map(|x| x * 1.7).collect();
    for (got, mc) in M::interior_reflectance(Some(&(sa, ss))).unwrap().iter().zip([0.528, 0.415, 0.311]) {
        assert!((got - mc).abs() / mc < 0.06, "{got} vs {mc}");
    }
    let ks: Vec<f64> = [0.1, 1.0, 10.0, 100.0]
        .iter()
        .map(|&x| M::interior_reflectance(Some(&(vec![x; 3], vec![10.0; 3]))).unwrap()[0])
        .collect();
    assert!(ks.windows(2).all(|w| w[0] > w[1]), "{ks:?}");
}

#[test]
fn scatter_and_transmit_per_pixel() {
    // irayubermaterial.mdl: "Scatter & Transmit" reflects the base colour normalised to its largest channel with
    // weight (1 - tw) x its average ("... Intensity": its largest channel), read per pixel from the map
    let k = albedo(&neg_log([0.9, 0.5, 0.4], 0.5), &[2.0; 3]);
    for effect in ["Scatter & Transmit", "Scatter & Transmit Intensity", "Scatter Only"] {
        let r = recipe(&uber(&[
            ("Thin Walled", B(false)),
            ("Translucency Weight", F(0.5)),
            ("Translucency Color", C([0.8, 0.4, 0.3])),
            ("Base Color", CM([1.0, 1.0, 1.0], "C:/t/d.jpg")),
            ("Transmitted Color", C([0.9, 0.5, 0.4])),
            ("Transmitted Measurement Distance", F(0.5)),
            ("SSS Mode", S("Mono")),
            ("SSS Amount", F(1.0)),
            ("Scattering Measurement Distance", F(0.5)),
            ("Base Color Effect", S(effect)),
        ]));
        for base in [[0.6, 0.3, 0.2], [0.2, 0.2, 0.2]] {
            let got = ev(input(&r, "Base Color"), &maps([("C:/t/d.jpg", base)]));
            close(&got, &skin_brightness(base, 0.5, [0.8, 0.4, 0.3], &k, effect, (1.0, 1.0)), 5e-6);
        }
    }
    let r = recipe(&uber(&[
        ("Thin Walled", B(false)),
        ("Translucency Weight", F(0.5)),
        ("Base Color", C([0.6, 0.3, 0.2])),
        ("Base Color Effect", S("Scatter & Transmit")),
    ]));
    assert!(M::constant(input(&r, "Base Color")).unwrap().is_some()); // constants fold
}

#[test]
fn glossy_layer_weight_is_a_mix() {
    // plan item 18.2: Iray's glossy layer reflects with F90 = weight; Blender's specular level keeps F90 at 1, so a
    // weight below 1 is a second Principled BSDF mixed over the first, and the layer darkens its base
    let r = recipe(&uber(&[
        ("Glossy Layered Weight", F(0.5)),
        ("Glossy Reflectivity", F(0.8)),
        ("Base Color", C([0.5, 0.5, 0.5])),
    ]));
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.0));
    assert_eq!(r.specular, Some(Specular { weight: v(0.5), level: v(0.8), second: None }));
    close(&colour(input(&r, "Base Color")), &[0.5 * (1.0 - 0.5 * M::LAYER_DARKENING); 3], 1e-15);
    let r = recipe(&uber(&[("Glossy Layered Weight", F(0.0))]));
    assert!(r.specular.is_none());
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.0));
    // metal has no diffuse base to darken
    let r = recipe(&uber(&[
        ("Glossy Layered Weight", F(1.0)),
        ("Metallicity", F(1.0)),
        ("Base Color", C([0.5, 0.5, 0.5])),
    ]));
    assert_eq!(colour(input(&r, "Base Color")), vec![0.5; 3]);
    // "Weighted": Glossy Weight and the diffuse weight
    let r = recipe(&uber(&[
        ("Base Mixing", S("Weighted")),
        ("Glossy Weight", F(0.5)),
        ("Diffuse Weight", F(0.5)),
        ("Base Color", C([1.0, 1.0, 1.0])),
    ]));
    assert_eq!(r.specular.as_ref().map(|s| &s.weight), Some(&v(0.5)));
    close(&colour(input(&r, "Base Color")), &[0.5 * (1.0 - 0.5 * M::LAYER_DARKENING); 3], 1e-15);
}

#[test]
fn stronger_lobe_wins() {
    // a glossy layer and a dual lobe: the one with the larger weight x reflectivity is kept
    let both = |glossy: f64, dual: f64| {
        recipe(&uber(&[
            ("Glossy Layered Weight", F(glossy)),
            ("Glossy Reflectivity", F(0.5)),
            ("Dual Lobe Specular Weight", F(dual)),
            ("Dual Lobe Specular Reflectivity", F(0.5)),
            ("Specular Lobe 1 Roughness", F(0.2)),
            ("Specular Lobe 2 Roughness", F(0.7)),
            ("Dual Lobe Specular Ratio", F(0.5)),
        ]))
    };
    let r = both(0.9, 0.5);
    assert_eq!(input(&r, "Roughness"), &v(0.3)); // the glossy layer's
    assert!(r.specular.as_ref().unwrap().second.is_none());
    let r = both(0.5, 0.9);
    assert_eq!(input(&r, "Roughness"), &v(0.2)); // lobe 1's
    assert_eq!(r.specular.as_ref().unwrap().second, Some(Lobe { roughness: v(0.7), share: v(0.5) }));
    // a ratio of 1 is lobe 2 alone, 0 lobe 1 alone
    let r = recipe(&uber(&[
        ("Dual Lobe Specular Weight", F(1.0)),
        ("Specular Lobe 1 Roughness", F(0.2)),
        ("Specular Lobe 2 Roughness", F(0.7)),
        ("Dual Lobe Specular Ratio", F(1.0)),
    ]));
    assert_eq!((input(&r, "Roughness"), &r.specular), (&v(0.7), &None));
}

#[test]
fn unsquared_roughness() {
    let r = recipe(&uber(&[
        ("Glossy Layered Weight", F(1.0)),
        ("Glossy Roughness", F(0.25)),
        ("Roughness Squared", B(false)),
    ]));
    assert_eq!(input(&r, "Roughness"), &v(0.5));
    let r = recipe(&uber(&[
        ("Glossy Layered Weight", F(1.0)),
        ("Glossy Roughness", F(0.25)),
        ("Roughness Squared", B(true)),
    ]));
    assert_eq!(input(&r, "Roughness"), &v(0.25));
    // a map stays as it is
    let r = recipe(&uber(&[
        ("Glossy Layered Weight", F(1.0)),
        ("Glossy Roughness", FM(0.25, "C:/t/r.jpg")),
        ("Roughness Squared", B(false)),
    ]));
    assert_eq!(input(&r, "Roughness"), &prod(vec![v(0.25), tex("C:/t/r.jpg", true)]));
}

#[test]
fn glass_keeps_one_principled() {
    let r = recipe(&uber(&[
        ("Refraction Weight", F(1.0)),
        ("Glossy Layered Weight", F(0.4)),
        ("Glossy Reflectivity", F(0.5)),
    ]));
    assert!(r.specular.is_none());
    near(scalar(input(&r, "Specular IOR Level")), 0.2, 1e-15);
    assert!(r.thin_walled);
    assert!(!recipe(&uber(&[("Thin Walled", B(false))])).thin_walled);
    // a dual lobe folds its second lobe's roughness in by its share
    let r = recipe(&uber(&[
        ("Refraction Weight", F(1.0)),
        ("Dual Lobe Specular Weight", F(0.5)),
        ("Dual Lobe Specular Reflectivity", F(0.5)),
        ("Specular Lobe 1 Roughness", F(0.2)),
        ("Specular Lobe 2 Roughness", F(0.6)),
        ("Dual Lobe Specular Ratio", F(0.25)),
    ]));
    near(scalar(input(&r, "Roughness")), 0.2 + (0.6 - 0.2) * 0.25, 1e-15);
    near(scalar(input(&r, "Specular IOR Level")), 0.25, 1e-15);
}

#[test]
fn thin_translucency_uses_thin_wall() {
    let r = recipe(&uber(&[
        ("Thin Walled", B(true)),
        ("Translucency Weight", F(0.5)),
        ("Translucency Color", C([0.2, 0.6, 0.1])),
    ]));
    assert_eq!(M::describe(&r), "uber/thin_translucent");
    assert_eq!(input(&r, "Thin Wall"), &v(1.0));
    assert!(r.inputs.get("Subsurface Radius").is_none());
    // a thin wall: base and translucency colours mixed by the weight
    close(&colour(input(&r, "Base Color")), &[0.35, 0.55, 0.3], 1e-15);
}

#[test]
fn top_coat() {
    let r = recipe(&uber(&[
        ("Top Coat Weight", FM(1.0, "C:/t/tc.jpg")),
        ("Top Coat Roughness", F(0.2)),
        ("Top Coat Color", C([0.5, 0.5, 0.5])),
        ("Top Coat Layering Mode", S("Fresnel")),
        ("Top Coat IOR", F(1.4)),
    ]));
    assert_eq!(input(&r, "Coat Weight"), &tex("C:/t/tc.jpg", true));
    assert_eq!(input(&r, "Coat IOR"), &v(1.4));
    assert_eq!(input(&r, "Coat Tint"), &v3([0.5, 0.5, 0.5]));
    let r = recipe(&uber(&[
        ("Top Coat Weight", F(1.0)),
        ("Top Coat Layering Mode", S("Reflectivity")),
        ("Reflectivity", F(0.5)),
    ]));
    near(scalar(input(&r, "Coat IOR")), 1.5, 1e-12);
    // "Custom Curve": normal reflectance Top Coat Curve 0, grazing Top Coat Curve 90 (Blender's coat: F90 = weight)
    let r = recipe(&uber(&[
        ("Top Coat Weight", F(0.5)),
        ("Top Coat Layering Mode", S("Custom Curve")),
        ("Top Coat Curve 0", F(0.02)),
        ("Top Coat Curve 90", F(0.5)),
    ]));
    assert_eq!(input(&r, "Coat Weight"), &v(0.25));
    near(scalar(input(&r, "Coat IOR")), 1.5, 1e-12); // F0 0.02 / 0.5 = 4 %
    close(&colour(input(&r, "Base Color")), &[0.5 * (1.0 - 0.25 * M::LAYER_DARKENING); 3], 1e-15);
    // "Weighted" (and anything else): IOR 1.5
    let r = recipe(&uber(&[("Top Coat Weight", F(1.0)), ("Top Coat Layering Mode", S("Weighted"))]));
    assert_eq!(input(&r, "Coat IOR"), &v(1.5));
}

#[test]
fn emission() {
    // plan item 19.2: Iray's units, measured (lights); Emission Temperature (default 6500 K) tints
    let t6500 = lights::temperature_rgb(6500.0).unwrap();
    let r = recipe(&uber(&[
        ("Emission Color", C([1.0, 0.5, 0.0])),
        ("Luminance", F(3000.0)),
        ("Luminance Units", S("cd/m^2")),
    ]));
    close(&colour(input(&r, "Emission Color")), &[t6500[0], 0.5 * t6500[1], 0.0], 1e-15);
    near(scalar(input(&r, "Emission Strength")), 3000.0 * lights::EMISSION_CD, 1e-15);
    assert!(!r.emission_per_area);
    assert!(recipe(&uber(&[])).inputs.get("Emission Color").is_none());
    // Daz's labels, as an Iray Uber material in a package has them (plan item 19.2's acceptance run)
    let r = recipe(&uber(&[
        ("Emission Color", C([1.0, 1.0, 1.0])),
        ("Luminance", F(2.0)),
        ("Luminance Units", S("kcd/m^2")),
        ("Emission Temperature (K)", F(2700.0)),
    ]));
    close(&colour(input(&r, "Emission Color")), &lights::temperature_rgb(2700.0).unwrap(), 1e-15);
    near(scalar(input(&r, "Emission Strength")), 2000.0 * lights::EMISSION_CD, 1e-15);
    let r = recipe(&uber(&[
        ("Emission Color", C([1.0, 1.0, 1.0])),
        ("Luminance", F(100.0)),
        ("Luminance Units", S("W")),
        ("Luminous Efficacy (lm/W)", F(30.0)),
        ("Emission Temperature (K)", F(0.0)),
    ]));
    assert_eq!(input(&r, "Emission Color"), &v3([1.0, 1.0, 1.0]));
    assert!(r.emission_per_area); // lm and W: the importer divides by the surface's area
    near(scalar(input(&r, "Emission Strength")), 3000.0 * lights::EMISSION_CD, 1e-15);
    assert!(r.warnings.is_empty());
    // units Iray has but the importer does not know: converted as cd/m^2, with a warning
    let r = recipe(&uber(&[
        ("Emission Color", C([1.0, 1.0, 1.0])),
        ("Luminance", F(10.0)),
        ("Luminance Units", S("lux")),
    ]));
    assert_eq!(r.warnings, ["emission in lux converted as cd/m^2"]);
    near(scalar(input(&r, "Emission Strength")), 10.0 * lights::EMISSION_CD, 1e-18);
}

#[test]
fn bump_and_tiling() {
    let r = recipe(&uber(&[
        ("Base Bump", FM(5.0, "C:/t/h.jpg")),
        ("Horizontal Tiles", F(2.0)),
        ("Vertical Tiles", F(3.0)),
        ("Horizontal Offset", F(0.5)),
        ("Vertical Offset", F(0.25)),
    ]));
    let bump = r.bump.expect("a bump");
    assert_eq!(bump.image, "C:/t/h.jpg");
    assert_eq!(bump.pixels, 10.0); // Base Bump 5 x 2 pixel sizes: the importer measures the pixel size
    assert_eq!((r.uv.tiles, r.uv.offset), ((2.0, 3.0), (0.5, 0.25)));
    // no tiles (0) is one; Bump Strength when there is no Base Bump map
    let r = recipe(&uber(&[
        ("Horizontal Tiles", F(0.0)),
        ("Base Bump", F(1.0)),
        ("Bump Strength", FM(1.0, "C:/t/b.jpg")),
    ]));
    assert_eq!(r.uv.tiles, (1.0, 1.0));
    let bump = r.bump.expect("a bump");
    assert_eq!((bump.image.as_str(), bump.pixels), ("C:/t/b.jpg", 2.0));
}

// ------------------------------------------------------------------ PBRSkin

#[test]
fn pbrskin() {
    let r = recipe(&skin(&[]));
    assert_eq!(M::describe(&r), "pbrskin/skin");
    // pbr_skin.mdl: scattering -ln(SSS Color) / distance (default SSS Color 0.95, 0.45, 0.55)
    let sa = neg_log([0.95, 0.2, 0.1], 0.1);
    let ss = neg_log([0.95, 0.45, 0.55], 0.015);
    let k = albedo(&sa, &ss);
    let m = maps([("C:/t/d.jpg", [0.7, 0.5, 0.4]), ("C:/t/t.jpg", [0.9, 0.6, 0.5])]);
    // the dual lobe (weight 1, no occlusion) darkens what it covers: once the reflected light, VOLUME_PASSES_PBRSKIN
    // times the volume's
    let dark = (1.0 - M::LAYER_DARKENING_PBRSKIN, 1.0 - M::LAYER_DARKENING_PBRSKIN * M::VOLUME_PASSES_PBRSKIN);
    let want = skin_brightness([0.7, 0.5, 0.4], 0.8, [0.9, 0.6, 0.5], &k, "Scatter Only", dark);
    close(&ev(input(&r, "Base Color"), &m), &want, 5e-7);
    assert_eq!(input(&r, "Subsurface Weight"), &v(0.8));
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.5));
    // two lobes: Specular Lobe 1 Roughness 0.6 on the surface, lobe 2 (0.6 x 0.4) with the ratio's share
    assert_eq!(input(&r, "Roughness"), &v(0.6));
    let second = r.specular.as_ref().and_then(|s| s.second.as_ref()).expect("a second lobe");
    near(scalar(&second.roughness), 0.24, 1e-15);
    assert_eq!(second.share, v(0.15));
    let lengths: Vec<f64> = sa.iter().zip(&ss).map(|(a, s)| 0.01 / (a + s)).collect();
    near(scalar(input(&r, "Subsurface Scale")), max_of(&lengths), 1e-15);
    near(colour(input(&r, "Subsurface Radius"))[1], lengths[1] / max_of(&lengths), 1e-15);
    assert_eq!(input(&r, "Metallic"), &v(0.0)); // Metallicity Enable off
    assert!(r.inputs.get("Coat Weight").is_none()); // Top Coat Enable off
    assert_eq!(r.normal.as_ref().map(|n| n.image.as_str()), Some("C:/t/n.jpg"));
}

#[test]
fn enable_flags_gate_features() {
    let r = recipe(&skin(&[
        ("Translucency Enable", B(false)),
        ("Dual Lobe Specular Enable", B(false)),
        ("Top Coat Enable", B(true)),
        ("Top Coat Reflectivity", F(0.5)),
        ("Metallicity Enable", B(true)),
        ("Diffuse Enable", B(false)),
    ]));
    assert_eq!(M::describe(&r), "pbrskin/opaque");
    assert_eq!(input(&r, "Base Color"), &v3([0.0, 0.0, 0.0]));
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.0));
    assert_eq!(input(&r, "Metallic"), &v(1.0));
    near(scalar(input(&r, "Coat IOR")), 1.5, 1e-12);
    // Bump Enable off: no bump map even with one
    let r = recipe(&skin(&[("Bump Enable", B(false)), ("Base Bump", FM(1.0, "C:/t/b.jpg"))]));
    assert!(r.bump.is_none());
    // Translucency Weight Inverted: the weight is the diffuse share
    let r = recipe(&skin(&[("Translucency Weight", F(0.25)), ("Translucency Weight Inverted", B(true))]));
    assert_eq!(input(&r, "Subsurface Weight"), &v(0.75));
}

#[test]
fn specular_occlusion() {
    // pbr_skin.mdl: occlusion takes the layer's normal reflectance to Facing x 0.08 x reflectivity and its grazing
    // reflectance to Grazing: a Principled BSDF at level reflectivity x Facing / Grazing, mixed in by weight x
    // Grazing; the layer's darkening scales with its F90
    let occluded = [
        ("Specular Occlusion Enable", B(true)),
        ("Specular Occusion Facing", F(0.6)),
        ("Specular Occlusion Grazing", F(0.1)),
    ];
    let r = recipe(&skin(&occluded));
    let s = r.specular.as_ref().expect("a layer");
    near(scalar(&s.weight), 0.1, 1e-15);
    near(scalar(&s.level), 3.0, 1e-12);
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.0));
    // with an "_SO" map (Genesis 9) the occlusion follows it per pixel
    let mut props = occluded.to_vec();
    props.push(("Ambient Occlusion Weight", FM(1.0, "C:/t/so.jpg")));
    let r = recipe(&skin(&props));
    let s = r.specular.as_ref().expect("a layer");
    for (so, weight, level) in [(0.0, 1.0, 0.5), (1.0, 0.1, 3.0), (0.5, 0.55, 0.5 * 0.8 / 0.55)] {
        let m = maps([("C:/t/so.jpg", [so; 3])]);
        near(ev(&s.weight, &m)[0], weight, 1e-12);
        near(ev(&s.level, &m)[0], level, 1e-12);
    }
    // occlusion off (PBRSkin's default) or the property missing: no occlusion
    let r = recipe(&skin(&[
        ("Specular Occlusion Enable", B(false)),
        ("Specular Occusion Facing", F(0.6)),
        ("Dual Lobe Specular Ratio", F(0.0)),
    ]));
    assert!(r.specular.is_none());
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.5));
}

#[test]
fn detail_normal_map() {
    // Genesis 9: Normal Map without an image, Detail Normal Map with one
    let detail = [("Detail Enable", B(true)), ("Detail Weight", F(1.0)), ("Detail Normal Map", FM(1.0, "C:/t/dn.jpg"))];
    let mut props = detail.to_vec();
    props.push(("Normal Map", F(1.0)));
    let r = recipe(&skin(&props));
    assert_eq!(r.normal, Some(Normal { image: "C:/t/dn.jpg".into(), strength: 1.0, detail: None }));
    let r = recipe(&skin(&[
        ("Detail Enable", B(true)),
        ("Detail Weight", F(0.5)),
        ("Detail Normal Map", FM(1.0, "C:/t/dn.jpg")),
    ]));
    let want = Normal { image: "C:/t/n.jpg".into(), strength: 1.0, detail: Some(("C:/t/dn.jpg".into(), 0.5)) };
    assert_eq!(r.normal, Some(want));
    let r = recipe(&skin(&[
        ("Detail Enable", B(false)),
        ("Detail Weight", F(1.0)),
        ("Detail Normal Map", FM(1.0, "C:/t/dn.jpg")),
    ]));
    assert_eq!(r.normal, Some(Normal { image: "C:/t/n.jpg".into(), strength: 1.0, detail: None }));
    // only PBRSkin has a detail map
    let r = recipe(&uber(&detail));
    assert!(r.normal.is_none());
}

#[test]
fn makeup() {
    let r = recipe(&skin(&[
        ("Translucency Enable", B(false)),
        ("Makeup Enable", B(true)),
        ("Makeup Weight", FM(1.0, "C:/t/mw.png")),
        ("Makeup Base Color", C([0.6, 0.1, 0.1])),
    ]));
    let made_up = mix_of(tex("C:/t/mw.png", true), tex("C:/t/d.jpg", false), v3([0.6, 0.1, 0.1]));
    assert_eq!(input(&r, "Base Color"), &prod(vec![made_up, v(1.0 - M::LAYER_DARKENING_PBRSKIN)]));
}

// ------------------------------------------------------------------ other shaders

#[test]
fn renamed_materials_give_the_same_recipe() {
    // plan item 5: the recipe never looks at the name
    let samples = [
        uber(&[("Refraction Weight", F(1.0))]),
        uber(&[("Cutout Opacity", FM(1.0, "C:/t/c.jpg"))]),
        uber(&[("Thin Walled", B(false)), ("Translucency Weight", F(0.5))]),
        skin(&[]),
    ];
    for m in samples {
        let mut renamed = m.clone();
        set(&mut renamed, "name", Value::str("Renamed 01"));
        let (a, b) = (recipe(&m), recipe(&renamed));
        assert_eq!(format!("{a:?}"), format!("{b:?}"));
    }
}

#[test]
fn other_shaders_keep_the_basic_channels() {
    let r = recipe(&mat(
        "DAZ Studio Default",
        &[
            ("Diffuse Color", CM([1.0, 1.0, 1.0], "C:/t/d.jpg")),
            ("Glossiness", F(0.25)),
            ("Opacity Strength", FM(1.0, "C:/t/o.jpg")),
        ],
    ));
    assert_eq!(M::describe(&r), "generic/cutout");
    assert_eq!(input(&r, "Base Color"), &tex("C:/t/d.jpg", false));
    assert_eq!(input(&r, "Roughness"), &one_minus(v(0.25)));
    near(scalar(input(&r, "Roughness")), 0.75, 1e-15);
    assert_eq!(input(&r, "Alpha"), &tex("C:/t/o.jpg", true));
    let r = recipe(&mat("AoA_Subsurface", &[("Metallic Weight", F(0.5)), ("Specular Lobe 1 Roughness", F(0.4))]));
    assert_eq!((input(&r, "Metallic"), input(&r, "Roughness")), (&v(0.5), &v(0.4)));
}

#[test]
fn empty_material() {
    let r = recipe(&common::j(r#"{"name": "x", "shader": "Iray Uber", "properties": {}}"#));
    assert_eq!(M::describe(&r), "uber/opaque");
    assert_eq!(input(&r, "Base Color"), &v3([0.8; 3]));
    let r = recipe(&common::j(r#"{"name": "x"}"#));
    assert_eq!(M::describe(&r), "generic/opaque");
    assert_eq!(r.uv, M::Uv { set: None, tiles: (1.0, 1.0), offset: (0.0, 0.0) });
}

// ------------------------------------------------------------------ hair

#[test]
fn hair_layers_and_cutout() {
    let r = recipe(&mat("Blended Dual Lobe Hair", &HAIR));
    assert_eq!(M::describe(&r), "hair/hair_card");
    assert!(r.transparent && r.thin_walled);
    assert_eq!(input(&r, "Alpha"), &tex("C:/t/hair_alpha.png", true));
    let h = r.hair.as_ref().expect("hair layers");
    // bias and gain 0.5: the colours' average is halfway from the root to the tip
    close(&colour(&h.glossy_color), &[0.4, 0.25, 0.125], 1e-12);
    close(&colour(&h.highlight_color), &[0.7, 0.7, 0.7], 1e-12);
    close(&colour(&h.base_color), &[0.5, 0.35, 0.2], 1e-12);
    assert_eq!((&h.glossy_weight, &h.highlight_weight), (&v(0.8), &v(0.25)));
    assert_eq!((&h.glossy_roughness, &h.highlight_roughness), (&v(0.4), &v(0.2)));
    assert_eq!(input(&r, "Base Color"), &h.glossy_color);
}

#[test]
fn hair_unsquared_roughness_and_single_colours() {
    let kept: Vec<(&str, P)> = HAIR
        .iter()
        .copied()
        .filter(|(k, _)| !["Hair ", "Root T", "Tip T"].iter().any(|p| k.starts_with(p)))
        .collect();
    let props =
        with(&kept, &[("Roughness Squared", B(false)), ("Hair Color", C([0.1; 3])), ("Viewport Color", C([0.2; 3]))]);
    let r = recipe(&mat("Dual Lobe Hair", &props));
    let h = r.hair.as_ref().expect("hair layers");
    assert_eq!(h.glossy_roughness, v(0.4f64.sqrt()));
    assert_eq!(colour(&h.glossy_color), vec![0.1; 3]);
    assert_eq!(colour(&h.base_color), vec![0.2; 3]);
}

// ------------------------------------------------------------------ damaged records and resolve

#[test]
fn damaged_records_fail_as_python_did() {
    // properties that are no dict: `props.get` (AttributeError), or `label in props` first (TypeError)
    let mut m = uber(&[]);
    set(&mut m, "properties", Value::List(vec![]));
    assert!(matches!(recipe_err(&m), Error::Attribute(e) if e == "'list' object has no attribute 'get'"));
    let mut m = mat("DAZ Studio Default", &[]);
    set(&mut m, "properties", Value::Null);
    assert!(matches!(recipe_err(&m), Error::Type(e) if e == "argument of type 'NoneType' is not iterable"));
    // a MaterialValue that is a str or a list: indexed by "value" as Python did
    let mut m = skin(&[]);
    set(&mut m, "properties/Diffuse Enable", Value::str("on"));
    assert!(matches!(recipe_err(&m), Error::Type(e) if e == "string indices must be integers, not 'str'"));
    set(&mut m, "properties/Diffuse Enable", Value::List(vec![Value::Int(1)]));
    assert!(matches!(recipe_err(&m), Error::Type(e) if e == "list indices must be integers or slices, not str"));
    // a MaterialValue without "value"
    let m = common::j(r#"{"shader": "Iray Uber", "properties": {"Base Mixing": {"image": null}}}"#);
    assert!(matches!(recipe_err(&m), Error::Key(k) if k == "value"));
    // a colour's items go through float()
    let colour_of = |items: &str| {
        let props = format!(r#"{{"Base Color": {{"value": {items}, "image": null}}}}"#);
        common::j(&format!(r#"{{"shader": "Iray Uber", "properties": {props}}}"#))
    };
    let m = colour_of(r#"[1, "0.5", true]"#);
    assert_eq!(input(&recipe(&m), "Base Color"), &v3([1.0, 0.5, 1.0]));
    let m = colour_of(r#"[1, "x", 1]"#);
    assert!(matches!(recipe_err(&m), Error::Value(e) if e == "could not convert string to float: 'x'"));
    // numbers that are not finite, bools and strs are not numbers: the default
    let mut m = mat("Iray Uber", &[("Refraction Weight", B(true)), ("Cutout Opacity", S("0.5"))]);
    set(&mut m, "properties/Glossy Layered Weight", prop(F(f64::NAN)));
    let r = recipe(&m);
    assert_eq!(M::describe(&r), "uber/opaque");
    assert!(r.specular.is_none() && r.inputs.get("Alpha").is_none());
}

#[test]
fn resolve_is_called_for_each_true_image() {
    // resolve sees each image the recipe reads, in the order it reads them; a false image is never passed, a false
    // answer is no image
    let m = uber(&[
        ("Base Color", CM([1.0; 3], "base.jpg")),
        ("Glossy Layered Weight", FM(1.0, "skip.jpg")),
        ("Normal Map", FM(1.0, "n.jpg")),
    ]);
    let mut seen = Vec::new();
    let mut resolve = |v: &Value| -> dbb_format::Result<Option<String>> {
        let p = v.as_str().unwrap().to_string();
        seen.push(p.clone());
        Ok(if p == "skip.jpg" { None } else { Some(format!("/abs/{p}")) })
    };
    let r = M::recipe(&m, &mut resolve).unwrap();
    assert_eq!(seen, ["base.jpg", "skip.jpg", "n.jpg"]);
    assert_eq!(input(&r, "Specular IOR Level"), &v(0.5)); // no map: the weight is the value
    assert_eq!(r.normal.map(|n| n.image), Some("/abs/n.jpg".to_string()));
    // an error resolve raises comes back out
    let mut failing = |_: &Value| -> dbb_format::Result<Option<String>> { Err(Error::Value("no such image".into())) };
    assert!(matches!(M::recipe(&m, &mut failing), Err(Error::Value(e)) if e == "no such image"));
}
