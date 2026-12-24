// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept make-job render <folder> [--set item5|hair|strands|all|bake|swatches]` (Ferry plan items 5 and 8.2): the job
//! for tests/daz/render_compare.dsa. Writes uniform.hdr (a constant 1.0 latitude-longitude map for Iray's dome) and
//! job.json (the characters, read only from the user's library, and the render settings). Nothing here is Daz content.
//! The default set is item5 (the characters of plan item 5); hair is plan item 8.2's card hair and shell on Genesis 9;
//! strands is its dForce hair on Genesis 9 and Strand-Based Hair on Genesis 8 Female; bake is plan item 8.3's
//! displacement maps on Genesis 9 (a sky, sky.hdr, instead of the uniform dome; see tests/blender/bake_live.py).
//! swatches is plan item 18.1's material swatches: spheres, slabs and plates written here as OBJ (with the bump plates'
//! height maps as PNG), each shaded in Daz with Daz's own Iray Uber or PBRSkin shader preset and the properties listed
//! below, rendered on its own camera under the uniform dome or the sky, in up to three versions (full, specular layers
//! off, volume made absorbing).
//! A case may list its `shots` (body, face, eyes, back, torso; body is needed for plan item 5's checks: its background
//! calibrates the exposure) and its `checks` (eyes, lashes, hair, skin; `hair` is a regular expression for the objects
//! that make up the hair region; skin, plan item 18, also gets the sky for a cheek close-up that measures bump detail).

use super::job_files::{
    Mesh, WHOLE_UV, box_corners, cosine, plate, sine, write_constant_hdr, write_png_grey, write_sky_hdr,
};
use super::jobs::folder;
use super::{items, slashes, text, usage, write_job};
use serde_json::{Map, Value, json};
use std::f64::consts::PI;
use std::fs;
use std::path::Path;

/// Named properties of a shader, a light or a render option, in the order they are set.
pub type Props = Map<String, Value>;

/// The object `v` as properties.
pub fn props(v: Value) -> Props {
    match v {
        Value::Object(m) => m,
        other => panic!("not named values: {other}"),
    }
}

/// `base` with the values of `over` changed or added.
pub fn with(base: &Props, over: Value) -> Props {
    let mut out = base.clone();
    out.extend(props(over));
    out
}

// ---------------------------------------------------------------- the characters

/// The user's Daz library, only read.
fn library(path: &str) -> String {
    format!("C:/Users/Public/Documents/My DAZ 3D Library/{path}")
}

fn genesis9() -> String {
    library("People/Genesis 9/Genesis 9.duf")
}

fn item5() -> Vec<Value> {
    vec![
        json!({
            "name": "g9-laura", "figure": genesis9(),
            "presets": [library("People/Genesis 9/Characters/Daz Originals/Laura G9/Materials/Laura G9 All MAT.duf")],
            "eyes": ["l_eye", "r_eye"],
            "checks": ["eyes", "lashes", "skin"], // skin: plan item 18 (tests/blender/render_compare.py)
        }),
        // stands in for the Genesis 8 character of plan item 5 (Genesis 8 base not installed; user's choice 2026-12-05)
        json!({
            "name": "g3f-genevieve7", "figure": library("People/Genesis 3 Female/Characters/Genevieve 7.duf"),
            "presets": [library("People/Genesis 3 Female/Materials/Genevieve 7/Iray/Genevieve 7 All Maps.duf")],
            "eyes": ["lEye", "rEye"],
            "checks": ["eyes", "lashes", "skin"],
        }),
    ]
}

/// Genesis 9 with one hair from its Hair folder.
fn g9_hair(name: &str, preset: &str, hair: &str) -> Value {
    json!({
        "name": name, "figure": genesis9(), "presets": [library(&format!("People/Genesis 9/Hair/{preset}"))],
        "eyes": ["l_eye", "r_eye"], "shots": ["body", "face", "back"], "checks": ["hair"], "hair": hair,
    })
}

fn hair() -> Vec<Value> {
    vec![
        // mesh hair, Blended Dual Lobe Hair cards over an Iray Uber cap
        g9_hair("g9-mavick", "Daz Originals/Mavick Hair and Beard/Mavick Hair.duf", "(?i)mavick"),
        g9_hair("g9-eirgrid", "Daz Originals/Eirgrid Hair/Eirgrid Hair G9.duf", "(?i)eirgrid"),
        // a geometry shell on the body (plan item 8.2 shells)
        g9_hair("g9-shaved", "bluejaunte/BJ Shaved Hair V3/BJ Shaved Hair V3.duf", "(?i)shaved"),
    ]
}

fn strands() -> Vec<Value> {
    vec![
        // dForce hair: the render strands Daz generates, imported as hair curves (plan item 8.2 strands)
        g9_hair("g9-pixie", "Daz Originals/Base Hair/G9 Base dForce Pixie Hair.duf", "(?i)pixie"),
        // Strand-Based Hair; the file brings Genesis 8 Female with it
        json!({
            "name": "g8f-mohawk",
            "figure": library("People/Genesis 8 Female/Hair/Strand-Based Hair Samples/G8F Strand-Based Hair Mohawk.duf"),
            "presets": [], "eyes": ["lEye", "rEye"], "shots": ["body", "face", "back"], "checks": ["hair"],
            "hair": "(?i)mohawk",
        }),
    ]
}

/// Plan item 8.3, Blender to Daz: Genesis 9 at High Resolution with its HD morphs, the belly in close-up, exported with
/// its HD shape; tests/blender/bake_live.py sculpts and bakes, then writes the second job (this case loading its
/// blender_to_daz package, nothing exported).
fn bake() -> Vec<Value> {
    vec![json!({
        "name": "g9-bake", "figure": genesis9(), "presets": [], "eyes": ["l_eye", "r_eye"], "shots": ["torso"],
        "checks": [], "keepResolution": true, "hd": true,
    })]
}

// ---------------------------------------------------------------- the swatches (plan item 18.1)

/// Daz's own Iray Uber shader preset.
pub fn uber_preset() -> String {
    library("Shader Presets/Iray/DAZ Uber/!Iray Uber Base.duf")
}

fn pbrskin_preset() -> String {
    library("Shader Presets/Iray/Daz PBRSkin/Daz Iray PBRSkin.duf")
}

pub const GREY: [f64; 3] = [0.5; 3];
const SKIN: [f64; 3] = [0.6, 0.35, 0.3];

pub fn uber_plain() -> Props {
    props(json!({
        "Smooth": true, "Angle": 89.9, "Base Mixing": "PBR Metallicity/Roughness", "Base Color": GREY,
        "Metallicity": 0.0, "Glossy Layered Weight": 0.0, "Top Coat Weight": 0.0, "Dual Lobe Specular Weight": 0.0,
        "Translucency Weight": 0.0, "Refraction Weight": 0.0, "Thin Walled": false, "Cutout Opacity": 1.0,
        "Base Bump": 0.0,
    }))
}

/// An Iray Uber skin as Genesis 3/8 characters have it (Genevieve 7's Face, constants instead of maps).
fn uber_skin(effect: &str) -> Props {
    with(&uber_plain(), json!({
        "Base Color": SKIN, "Translucency Weight": 0.5, "Translucency Color": [0.465, 0.03, 0.017],
        "Transmitted Color": [0.47, 0.673, 0.673], "Transmitted Measurement Distance": 10.0, "SSS Mode": "Mono",
        "SSS Amount": 2.07, "Scattering Measurement Distance": 0.75, "SSS Direction": -0.65, "Base Color Effect": effect,
    }))
}

/// A PBRSkin as Genesis 9 has it (its Head, constants instead of maps).
fn pbr_skin(over: Value) -> Props {
    with(&props(json!({
        "Smooth": true, "Angle": 89.9, "Base Color": SKIN, "Diffuse Enable": true, "Makeup Enable": false,
        "Metallicity Enable": false, "Translucency Enable": true, "Translucency Weight": 0.85,
        "Translucency Color": [1.0, 1.0, 1.0], "Transmission Enable": true, "Transmitted Color": [0.949, 0.201, 0.101],
        "Transmitted Measurement Distance": 0.1, "SSS Enable": true, "SSS Color": [0.947, 0.44, 0.539],
        "Scattering Measurement Distance": 0.015, "SSS Direction": -0.7, "Dual Lobe Specular Enable": true,
        "Dual Lobe Specular Weight": 1.0, "Dual Lobe Specular Reflectivity": 0.5, "Specular Lobe 1 Roughness": 0.6,
        "Specular Lobe 2 Roughness Mult": 0.55, "Dual Lobe Specular Roughness Mult": 1.0,
        "Dual Lobe Specular Ratio": 0.15, "Specular Occlusion Enable": true, "Specular Occlusion Grazing": 0.1,
        "Specular Occusion Facing": 0.6, // Daz's own spelling
        "Top Coat Enable": true, "Top Coat Weight": 0.25, "Top Coat Reflectivity": 0.5, "Top Coat Roughness": 0.3,
        "Bump Enable": false, "Detail Enable": false,
    })), over)
}

/// Under this dome.
#[derive(Clone, Copy, PartialEq)]
enum Sky {
    Uniform,
    Sky,
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum Shader {
    Uber,
    PbrSkin,
}

struct Swatch {
    name: &'static str,
    shape: &'static str,
    shader: Shader,
    props: Props,
    /// The map of its Base Bump.
    bump: Option<&'static str>,
    sky: Sky,
    /// The renders it gets, of [`variants`].
    variants: &'static [&'static str],
}

const F: &str = "full";
/// Every specular layer off.
const NS: &str = "nospec";
/// The volume under a translucent surface made fully absorbing (nothing that enters comes back), which keeps the
/// surface's own weights, so the render shows only what the surface reflects (with Scatter & Transmit, how Iray weights
/// the diffuse lobe).
const NT: &str = "notrans";

fn variants() -> Value {
    let absorbing = json!({"Transmitted Color": [0.001, 0.001, 0.001], "Transmitted Measurement Distance": 0.01});
    json!({
        F: {"uber": {}, "pbrskin": {}},
        NS: {"uber": {"Glossy Layered Weight": 0.0, "Top Coat Weight": 0.0, "Dual Lobe Specular Weight": 0.0},
             "pbrskin": {"Dual Lobe Specular Enable": false, "Top Coat Enable": false}},
        NT: {"uber": absorbing, "pbrskin": absorbing},
    })
}

fn swatches() -> Vec<Swatch> {
    let swatch = |name, shape, shader, props, variants| {
        Swatch { name, shape, shader, props, bump: None, sky: Sky::Uniform, variants }
    };
    let uber = |name, over: Value, variants| swatch(name, "sphere", Shader::Uber, with(&uber_plain(), over), variants);
    let skin = |name, effect| swatch(name, "sphere", Shader::Uber, uber_skin(effect), &[F, NT][..]);
    let pbr = |name, over: Value, variants| swatch(name, "sphere", Shader::PbrSkin, pbr_skin(over), variants);
    let slab = |name, shape| {
        let props = pbr_skin(json!({"Dual Lobe Specular Enable": false, "Top Coat Enable": false}));
        swatch(name, shape, Shader::PbrSkin, props, &[F, NT][..])
    };
    let plate = |name, bump: Option<&'static str>| {
        let props = if bump.is_some() { with(&uber_plain(), json!({"Base Bump": 1.0})) } else { uber_plain() };
        Swatch { name, shape: "plate", shader: Shader::Uber, props, bump, sky: Sky::Sky, variants: &[F] }
    };
    vec![
        uber("uber-diffuse", json!({"Base Color": SKIN}), &[F]),
        skin("uber-scatter-only", "Scatter Only"),
        skin("uber-scatter-transmit", "Scatter & Transmit"),
        skin("uber-scatter-transmit-intensity", "Scatter & Transmit Intensity"),
        uber("uber-glossy", json!({"Glossy Layered Weight": 1.0, "Glossy Reflectivity": 0.5, "Glossy Roughness": 0.3}),
            &[F, NS]),
        uber("uber-glossy-half",
            json!({"Glossy Layered Weight": 0.5, "Glossy Reflectivity": 0.5, "Glossy Roughness": 0.3}), &[F, NS]),
        uber("uber-topcoat", json!({"Top Coat Weight": 0.5, "Top Coat Layering Mode": "Reflectivity",
            "Reflectivity": 0.5, "Top Coat Roughness": 0.2}), &[F, NS]),
        uber("uber-dual-lobe", json!({"Dual Lobe Specular Weight": 1.0, "Dual Lobe Specular Reflectivity": 0.5,
            "Specular Lobe 1 Roughness": 0.2, "Specular Lobe 2 Roughness": 0.6, "Dual Lobe Specular Ratio": 0.25}),
            &[F, NS]),
        // plan item 18.2: how much a specular layer darkens what lies under it in Iray, against roughness and reflectivity
        uber("uber-glossy-rough",
            json!({"Glossy Layered Weight": 1.0, "Glossy Reflectivity": 0.5, "Glossy Roughness": 0.6}), &[F, NS]),
        uber("uber-glossy-bright",
            json!({"Glossy Layered Weight": 1.0, "Glossy Reflectivity": 1.0, "Glossy Roughness": 0.3}), &[F, NS]),
        pbr("pbrskin", json!({}), &[F, NS, NT]),
        pbr("pbrskin-no-occlusion", json!({"Specular Occlusion Enable": false}), &[F, NS]),
        // and over a volume or over plain diffuse (dual lobe only: no occlusion, no top coat)
        pbr("pbrskin-no-coat", json!({"Specular Occlusion Enable": false, "Top Coat Enable": false}), &[F, NS]),
        pbr("pbrskin-opaque",
            json!({"Specular Occlusion Enable": false, "Top Coat Enable": false, "Translucency Enable": false}), &[F, NS]),
        slab("pbrskin-slab-3mm", "slab3"),
        slab("pbrskin-slab-10mm", "slab10"),
        Swatch { shape: "slab3", ..skin("uber-slab-3mm", "Scatter Only") },
        // the same stripes in cm from maps of two pixel densities (Iray's bump is taken to scale with the map's pixel
        // size, plan item 18 research), under the sky so that slopes show
        plate("bump-128", Some("stripes-128.png")),
        plate("bump-512", Some("stripes-512.png")),
        plate("flat", None),
    ]
}

/// cm between swatches: a neighbour then covers under 1 % of the sky a swatch sees.
const SPACING: f64 = 40.0;
/// cm, the plates' and slabs' side.
const PLATE: f64 = 10.0;
/// Cycles of the bump stripes across a plate.
const STRIPES: usize = 8;

/// Counter-clockwise seen from outside, triangles at the poles (a ring of one point).
fn sphere(radius: f64, seg: usize, rings: usize) -> Mesh {
    let mut m = Mesh::default();
    for r in 0..=rings {
        let theta = PI * r as f64 / rings as f64;
        for s in 0..=seg {
            let phi = 2.0 * PI * s as f64 / seg as f64;
            m.verts.push([radius * sine(theta) * cosine(phi), radius * cosine(theta), radius * sine(theta) * sine(phi)]);
            m.uvs.push([s as f64 / seg as f64, 1.0 - r as f64 / rings as f64]);
        }
    }
    for r in 0..rings {
        for s in 0..seg {
            let (a, b) = (r * (seg + 1) + s, (r + 1) * (seg + 1) + s);
            let face = match r {
                0 => vec![a, b + 1, b],
                r if r == rings - 1 => vec![a, a + 1, b],
                _ => vec![a, a + 1, b + 1, b],
            };
            m.faces.push(face.into_iter().map(|k| (k, k)).collect());
        }
    }
    m
}

/// A closed box centred at the origin, each face with its own vertices (the importer shades everything smooth: shared
/// corners would bend the faces' normals), every face carrying the whole UV square.
fn slab(width: f64, height: f64, depth: f64) -> Mesh {
    let (corners, quads) = box_corners([0.0; 3], [width / 2.0, height / 2.0, depth / 2.0]);
    Mesh {
        verts: quads.iter().flatten().map(|&i| corners[i]).collect(),
        uvs: WHOLE_UV.to_vec(),
        faces: (0..quads.len()).map(|f| (0..4).map(|k| (4 * f + k, k)).collect()).collect(),
    }
}

/// Height map: STRIPES horizontal sine stripes (height varies along v), mid-grey on average.
fn stripes(size: usize) -> Vec<Vec<u8>> {
    let grey = |r: usize| 127.5 + 127.5 * sine(2.0 * PI * STRIPES as f64 * (r as f64 + 0.5) / size as f64);
    (0..size).map(|r| vec![grey(r).round_ties_even() as u8; size]).collect()
}

/// Writes the swatches' geometry and height maps; what the job says about them.
fn write_swatches(out: &Path) -> Props {
    for (name, mesh) in [("sphere", sphere(5.0, 96, 48)), ("slab3", slab(PLATE, PLATE, 0.3)),
                         ("slab10", slab(PLATE, PLATE, 1.0)), ("plate", plate(PLATE))] {
        mesh.write(&out.join(format!("{name}.obj")));
    }
    for size in [128, 512] {
        write_png_grey(&out.join(format!("stripes-{size}.png")), &stripes(size));
    }
    let all = swatches();
    let middle = (all.len() - 1) as f64 / 2.0;
    let listed: Vec<Value> = all.into_iter().enumerate().map(|(i, s)| {
        let x = SPACING * (i as f64 - middle);
        let (shader, preset) = match s.shader {
            Shader::Uber => ("uber", uber_preset()),
            Shader::PbrSkin => ("pbrskin", pbrskin_preset()),
        };
        // camera to swatch, cm (85 mm lens)
        let distance = if s.shape == "plate" { 35.0 } else { 60.0 };
        json!({
            "name": s.name, "geometry": slashes(&out.join(format!("{}.obj", s.shape))), "shader": shader,
            "preset": preset, "properties": s.props,
            "maps": s.bump.map_or(json!({}), |file| json!({"Base Bump": slashes(&out.join(file))})),
            "light": if s.sky == Sky::Sky { "sky" } else { "uniform" }, "variants": s.variants,
            "position": [x, 0.0, 0.0], "camera": {"pos": [x, 0.0, distance], "focal": 85},
        })
    }).collect();
    props(json!({
        "swatches": listed, "variants": variants(), "swatchSize": 256,
        "pixelSizeCm": {"bump-128": PLATE / 128.0, "bump-512": PLATE / 512.0},
    }))
}

// ---------------------------------------------------------------- the job

pub fn main(args: &[String]) -> u8 {
    let (out, set) = match args.iter().map(String::as_str).collect::<Vec<_>>().as_slice() {
        [out] if !out.starts_with("--") => (folder(out), "item5"),
        [out, "--set", set] => (folder(out), *set),
        _ => return usage(),
    };
    let cases = match set {
        "item5" => item5(),
        "hair" => hair(),
        "strands" => strands(),
        "all" => [item5(), hair(), strands()].concat(),
        "bake" => bake(),
        "swatches" => Vec::new(),
        _ => return usage(),
    };
    make(&out, set, cases)
}

/// Writes the job of `cases` (and of the swatches, for that set); the exit code, 1 when something is not installed.
fn make(out: &Path, set: &str, cases: Vec<Value>) -> u8 {
    fs::create_dir_all(out).unwrap_or_else(|e| panic!("{}: {e}", out.display()));
    let swatched = set == "swatches";
    // the sky: the bake set's dome, the swatches' bump plates and the skin cases' cheek close-up (plan item 18.1)
    let with_sky = swatched || cases.iter().any(|c| items(&c["checks"]).contains(&json!("skin")));
    let (sky, uniform) = (out.join("sky.hdr"), out.join("uniform.hdr"));
    if with_sky || set == "bake" {
        write_sky_hdr(&sky);
    }
    if set != "bake" {
        write_constant_hdr(&uniform);
    }
    let mut extra = if swatched { write_swatches(out) } else { Props::new() };
    if with_sky {
        extra.insert("skyHdr".into(), json!(slashes(&sky)));
    }
    let mut needed: Vec<String> = cases.iter()
        .flat_map(|c| [&c["figure"]].into_iter().chain(items(&c["presets"])).map(|p| text(p).to_string()))
        .collect();
    if swatched {
        needed.extend([uber_preset(), pbrskin_preset()]);
    }
    needed.retain(|p| !Path::new(p).is_file());
    if !needed.is_empty() {
        println!("not installed:\n  {}", needed.join("\n  "));
        return 1;
    }
    let mut job = props(json!({
        "hdr": slashes(if set == "bake" { &sky } else { &uniform }),
        // dome radiance; the visible background then calibrates both renderers (below 1, so nothing clips)
        "environment": 0.75,
        // Iray's tone mapper at Film ISO 0 scales by about 2.0e4 x cm2 Factor (measured with the job's "calibrate" list
        // on DS 6.26.2026.30901: linear from 1e-5 to 6e-5; 5e-5 gave the dome 0.7514 for 0.75)
        "cm2Factor": 5e-5,
        "size": 512, "maxSamples": 400, "maxTimeSec": 90, "cases": cases,
    }));
    job.extend(extra);
    println!("{}", write_job(out, &Value::Object(job)).display());
    0
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::live::png_size;
    use crate::util::{self, TempDir};
    use std::collections::HashSet;
    use std::io::Read;

    /// Faces whose normal (Newell's method) points away from the origin.
    fn outward_faces(verts: &[[f64; 3]], faces: &[Vec<(usize, usize)>]) -> usize {
        faces.iter().filter(|face| {
            let p: Vec<[f64; 3]> = face.iter().map(|&(i, _)| verts[i]).collect();
            let mut n = [0.0; 3];
            for (a, b) in p.iter().zip(p.iter().cycle().skip(1)) {
                n[0] += (a[1] - b[1]) * (a[2] + b[2]);
                n[1] += (a[2] - b[2]) * (a[0] + b[0]);
                n[2] += (a[0] - b[0]) * (a[1] + b[1]);
            }
            (0..3).map(|k| n[k] * p.iter().map(|q| q[k]).sum::<f64>() / p.len() as f64).sum::<f64>() > 0.0
        }).count()
    }

    #[test]
    fn sphere_faces_point_outwards_with_triangles_at_the_poles() {
        let m = sphere(5.0, 12, 6);
        assert_eq!((outward_faces(&m.verts, &m.faces), m.faces.len()), (72, 72));
        assert_eq!(m.faces.iter().filter(|f| f.len() == 3).count(), 2 * 12);
        // negative control: the winding reversed points every face inwards
        let reversed: Vec<_> = m.faces.iter().map(|f| f.iter().rev().copied().collect()).collect();
        assert_eq!(outward_faces(&m.verts, &reversed), 0);
    }

    #[test]
    fn box_faces_point_outwards_each_with_its_own_vertices() {
        let m = slab(10.0, 10.0, 0.3);
        assert_eq!((m.verts.len(), outward_faces(&m.verts, &m.faces)), (24, 6));
        let mut used: Vec<usize> = m.faces.iter().flatten().map(|&(i, _)| i).collect();
        used.sort_unstable();
        assert_eq!(used, (0..24).collect::<Vec<_>>());
        let front = m.faces.iter().find(|f| f.iter().all(|&(i, _)| m.verts[i][2] > 0.0)).unwrap();
        let uvs: Vec<[f64; 2]> = front.iter().map(|&(_, k)| m.uvs[k]).collect();
        assert_eq!(uvs, [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]]);
    }

    /// The job of the swatches, written without Daz's shader presets having to be installed.
    fn swatch_job(dir: &Path) -> Props {
        write_swatches(dir)
    }

    #[test]
    fn the_swatches_and_their_maps_are_written() {
        let dir = TempDir::new("xtask-swatches-").unwrap();
        let job = swatch_job(dir.path());
        let listed = items(&job["swatches"]);
        assert_eq!(listed.iter().map(|s| text(&s["name"])).collect::<HashSet<_>>().len(), listed.len());
        for s in listed {
            let variants = items(&s["variants"]);
            assert!(variants.iter().all(|v| job["variants"].get(text(v)).is_some()), "{s}");
            assert!(variants.contains(&json!("full")) && Path::new(text(&s["geometry"])).is_file(), "{s}");
            assert!(["uniform", "sky"].contains(&text(&s["light"])), "{s}");
            assert!(s["maps"].as_object().unwrap().values().all(|m| Path::new(text(m)).is_file()), "{s}");
        }
        let xs: Vec<f64> = listed.iter().map(|s| s["position"][0].as_f64().unwrap()).collect();
        assert!(xs.windows(2).all(|w| w[1] - w[0] >= 40.0), "{xs:?}");
        for size in [128, 512] {
            let data = fs::read(dir.path().join(format!("stripes-{size}.png"))).unwrap();
            assert_eq!(png_size(&data), Some((size, size)));
            let size = size as usize;
            // after the signature and IHDR (33 bytes) comes IDAT: its length, its name, a row each after a filter byte 0
            let mut raw = Vec::new();
            flate2::read::ZlibDecoder::new(&data[41..]).read_to_end(&mut raw).unwrap();
            assert_eq!((&data[37..41], raw.len()), (&b"IDAT"[..], size * (size + 1)));
            let rows: Vec<&[u8]> = raw.chunks(size + 1).collect();
            assert!(rows.iter().all(|r| r[0] == 0 && r[1..].iter().all(|p| *p == r[1])));
            // STRIPES sine cycles down the map: count upward crossings of mid-grey
            let column = stripes(size).into_iter().map(|r| r[0]).collect::<Vec<_>>();
            let ups = column.windows(2).filter(|w| w[0] < 128 && w[1] >= 128).count();
            assert!([STRIPES - 1, STRIPES].contains(&ups), "{ups}");
            assert!(rows.iter().zip(&column).all(|(r, &grey)| r[1] == grey));
        }
        assert_eq!(job["pixelSizeCm"]["bump-128"].as_f64().unwrap(), 4.0 * job["pixelSizeCm"]["bump-512"].as_f64().unwrap());
    }

    #[test]
    fn skin_cases_get_the_sky() {
        // the cheek close-up of plan item 18.1 renders under job.skyHdr; other cases keep the uniform dome only
        let dir = TempDir::new("xtask-skin-").unwrap();
        let figure = dir.path().join("figure.duf");
        fs::write(&figure, "").unwrap();
        for (checks, sky) in [(json!(["eyes", "skin"]), true), (json!(["hair"]), false)] {
            let out = dir.path().join(format!("job-{sky}"));
            let case = json!({"name": "c", "figure": figure, "presets": [], "eyes": ["l", "r"], "checks": checks});
            assert_eq!(make(&out, "test", vec![case]), 0);
            let job = super::super::read(out.join("job.json"));
            assert_eq!((job.get("skyHdr").is_some(), out.join("sky.hdr").is_file()), (sky, sky), "{checks}");
            assert!(text(&job["hdr"]).ends_with("uniform.hdr"));
        }
        let gone = json!({"name": "c", "figure": dir.path().join("gone.duf"), "presets": [], "checks": []});
        assert_eq!(make(&dir.path().join("job-gone"), "test", vec![gone]), 1);
    }

    /// The swatch names of render_compare.py's constant `name` (a Blender script: read, not run).
    fn compared(script: &str, name: &str) -> Vec<String> {
        let (_, after) = script.split_once(&format!("\n{name} = ")).unwrap_or_else(|| panic!("no {name}"));
        let end = if after.starts_with('(') { ')' } else { '\n' };
        let value = after.split(end).next().unwrap();
        value.split('"').skip(1).step_by(2).map(str::to_string).collect()
    }

    #[test]
    fn the_compare_script_names_existing_swatches() {
        let script = fs::read_to_string(util::bridge().join("tests").join("blender").join("render_compare.py")).unwrap();
        let all = swatches();
        for name in ["DIFFUSE_SWATCHES", "SPECULAR_SWATCHES", "THIN_SWATCHES", "BUMP_SWATCHES", "FLAT_SWATCH"] {
            let listed = compared(&script, name);
            assert!(!listed.is_empty(), "{name}");
            for swatch in listed {
                let found = all.iter().find(|s| s.name == swatch).unwrap_or_else(|| panic!("{name}: no {swatch}"));
                assert!(name != "SPECULAR_SWATCHES" || found.variants.contains(&NS), "{swatch}");
            }
        }
        assert_eq!(script.matches("_SWATCHES = ").count() + script.matches("\nFLAT_SWATCH = ").count(), 5);
    }

    #[test]
    fn the_stripes_are_a_sine() {
        for (r, row) in stripes(64).iter().enumerate() {
            let want = 127.5 + 127.5 * (2.0 * PI * 8.0 * (r as f64 + 0.5) / 64.0).sin();
            assert!((f64::from(row[0]) - want).abs() <= 0.5, "{r}");
        }
    }

    #[test]
    fn a_set_has_a_name() {
        let args = |a: &[&str]| main(&a.iter().map(|s| s.to_string()).collect::<Vec<_>>());
        assert_eq!((args(&[]), args(&["--set"]), args(&["out", "--set"]), args(&["out", "--set", "none"])), (2, 2, 2, 2));
    }
}
