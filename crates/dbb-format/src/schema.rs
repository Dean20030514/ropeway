// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Records of the exchange package format and their validator (was `src/dbb_format/schema.py`, plan item 29.2).
//!
//! `RECORDS` mirrors the tables in spec/FORMAT.md (the spec sync test keeps them equal); the cross-field rules are the
//! numbered list in FORMAT.md "Rules across fields". Every message is the Python validator's, word for word, with
//! Python's `repr()` and `str()` of the values in it ([`Value::repr`]). The regular expressions are matched as
//! Python's `re.match` matched them: `\d` is any Unicode decimal digit, and `$` also matches before a final newline.

use crate::formula::{self, Control, Controls, FErr, FResult, Id, Input, Interp, Names, Op, Source};
use crate::num::{self, Num};
use crate::subd;
use crate::text;
use crate::value::{Arr, Dict, Value, str_list_repr};
use crate::{Error, Result};
use std::collections::{HashMap, HashSet};
use std::rc::Rc;

pub const FORMAT: &str = "dazblender-exchange";
pub const FORMAT_VERSION: &str = "0.12";

const TEXTURE_DIR: &str = "textures";
/// AssetEntry.projection of clothing: the figure itself or a kind of projection template (spec/FORMAT.md "Clothing")
pub const PROJECTIONS: [&str; 7] =
    ["figure", "bodysuit_loose", "bodysuit_tight", "dress_loose", "dress_tight", "footwear", "long_gloves"];
/// Smoothing.type (Daz's mesh smoothing modifier's Smoothing Type items, in order) and AssetEntry.face_groups of
/// clothing (spec/FORMAT.md "Clothing")
pub const SMOOTHING_TYPES: [&str; 2] = ["base_shape_matching", "generic"];
pub const FACE_GROUPS: [&str; 2] = ["figure", "blender"];
const CONTENT_TYPE_ROOT: &str = "Follower/Wardrobe";
/// AnimatedChannel.channel (spec/FORMAT.md "Animation"): the BonePose channels
const ANIMATED_BONE_CHANNELS: [&str; 4] = ["rotation", "translation", "scale", "general_scale"];
const ROTATION_ORDERS: [&str; 6] = ["XYZ", "XZY", "YXZ", "YZX", "ZXY", "ZYX"];
/// Light.kind, Light.shape and Environment.mode (spec/FORMAT.md "Lights and environment"): Daz's light classes, the
/// items of Light Geometry and of Environment Mode
const LIGHT_KINDS: [&str; 3] = ["point", "spot", "distant"];
const LIGHT_SHAPES: [&str; 5] = ["point", "rectangle", "disc", "sphere", "cylinder"];
const ENVIRONMENT_MODES: [&str; 4] = ["dome_and_scene", "dome_only", "sun_sky_only", "scene_only"];
/// Object.update (spec/FORMAT.md "Pose updates", "Slider updates")
const UPDATES: [&str; 2] = ["pose", "sliders"];
const DISPLACEMENT_FIELDS: [&str; 4] = ["material", "displacement_min", "displacement_max", "detail_level"];
/// the most Daz's "SubD Displacement Level" takes (DS 6.26, Iray Uber)
const MAX_DETAIL_LEVEL: i64 = 12;
const CLOTHING_FIELDS: [&str; 2] = ["projection", "saved_path"];
const CLOTHING_OPTIONAL: [&str; 3] = ["smoothing", "face_groups", "content_type"];
pub const BASE_TYPES: [&str; 12] =
    ["string", "integer", "number", "boolean", "vec2", "vec3", "quat", "mat4", "polygon", "delta", "weight", "value"];

/// Field.required: always, only in figures (and never in props), or optional
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Required {
    Yes,
    Figure,
    No,
}

impl Required {
    pub fn name(self) -> &'static str {
        match self {
            Required::Yes => "yes",
            Required::Figure => "figure",
            Required::No => "no",
        }
    }
}

#[derive(Debug)]
pub struct Field {
    pub name: &'static str,
    pub type_: &'static str,
    pub required: Required,
    pub values: &'static [&'static str],
}

const fn y(name: &'static str, type_: &'static str) -> Field {
    Field { name, type_, required: Required::Yes, values: &[] }
}
const fn yv(name: &'static str, type_: &'static str, values: &'static [&'static str]) -> Field {
    Field { name, type_, required: Required::Yes, values }
}
const fn no(name: &'static str, type_: &'static str) -> Field {
    Field { name, type_, required: Required::No, values: &[] }
}
const fn nv(name: &'static str, type_: &'static str, values: &'static [&'static str]) -> Field {
    Field { name, type_, required: Required::No, values }
}
const fn fig(name: &'static str, type_: &'static str) -> Field {
    Field { name, type_, required: Required::Figure, values: &[] }
}

const XYZ: &[&str] = &["x", "y", "z"];

/// The record tables of spec/FORMAT.md, in its order
pub static RECORDS: &[(&str, &[Field])] = &[
    ("Manifest", &[
        yv("format", "string", &[FORMAT]),
        y("format_version", "string"),
        yv("direction", "string", &["daz_to_blender", "blender_to_daz"]),
        y("created", "string"),
        y("generator", "Generator"),
        yv("units", "string", &["cm"]),
        yv("up_axis", "string", &["Y"]),
        y("objects", "array<ObjectEntry>"),
        y("assets", "array<AssetEntry>"),
        no("timeline", "Timeline|null"),
        no("content_dirs", "array<string>"),
        no("cameras", "array<Camera>"),
        no("lights", "array<Light>"),
        no("groups", "array<Group>"),
        no("instances", "array<Instance>"),
        no("environment", "Environment|null"),
        no("tone_mapping", "ToneMapping|null"),
    ]),
    ("Timeline", &[y("fps", "number"), y("start_frame", "integer"), y("frame_count", "integer"),
        y("current_frame", "integer")]),
    ("Generator", &[yv("app", "string", &["DAZ Studio", "Blender"]), y("app_version", "string"),
        y("plugin_version", "string")]),
    ("ObjectEntry", &[y("id", "string"), yv("type", "string", &["figure", "prop"]), y("file", "string"),
        y("label", "string")]),
    ("Object", &[
        y("id", "string"),
        yv("type", "string", &["figure", "prop"]),
        y("name", "string"),
        y("label", "string"),
        y("parent", "string|null"),
        no("parent_bone", "string|null"),
        y("conform_target", "string|null"),
        fig("graft", "Graft|null"),
        no("fitted_to", "FittedTo|null"),
        nv("update", "string|null", &UPDATES),
        no("update_of", "FittedTo|null"),
        no("shell", "Shell|null"),
        no("strands", "Strands|null"),
        no("hd", "HD|null"),
        y("source", "Source"),
        y("world_matrix", "mat4"),
        y("mesh", "Mesh"),
        y("materials", "array<Material>"),
        fig("skeleton", "array<Bone>"),
        fig("skin", "Skin"),
        fig("pose", "array<BonePose>"),
        y("morphs", "array<Morph>"),
        fig("controls", "array<Control>"),
        fig("driven_channels", "array<DrivenChannel>"),
        fig("offset_channels", "array<DrivenChannel>"),
        no("scale_channels", "array<ScaleChannel>"),
        fig("driven_pivots", "array<DrivenPivot>"),
        no("animation", "Animation|null"),
        no("node", "Node|null"),
        no("cache", "VertexCache|null"),
        no("smoothing", "Smoothing|null"),
        no("sculpts", "array<Sculpt>"),
        no("hidden_viewport", "boolean"),
        no("hidden_render", "boolean"),
        no("instanced_only", "boolean"),
        no("hidden_faces", "array<integer>"),
        no("hidden_faces_render", "array<integer>"),
    ]),
    ("Sculpt", &[y("name", "string"), y("value", "number")]),
    ("Node", &[y("center", "vec3"), y("orientation", "quat"), yv("rotation_order", "string", &ROTATION_ORDERS)]),
    ("Camera", &[
        y("id", "string"),
        y("name", "string"),
        y("label", "string"),
        y("parent", "string|null"),
        no("parent_bone", "string|null"),
        y("world_matrix", "mat4"),
        y("perspective", "boolean"),
        y("focal_length", "number"),
        y("frame_width", "number"),
        y("lens_shift", "vec2"),
        y("depth_of_field", "boolean"),
        y("focal_distance", "number"),
        y("f_stop", "number"),
        y("aperture_blades", "integer"),
        y("aperture_rotation", "number"),
        y("render_size", "array<integer>"),
        y("active", "boolean"),
        no("animation", "CameraAnimation|null"),
    ]),
    ("Group", &[y("id", "string"), y("name", "string"), y("label", "string"), y("world_matrix", "mat4"),
        y("members", "array<string>"), no("instanced_only", "boolean")]),
    ("Instance", &[
        y("id", "string"),
        y("name", "string"),
        y("label", "string"),
        y("parent", "string|null"),
        no("parent_bone", "string|null"),
        y("world_matrix", "mat4"),
        y("target", "string"),
        no("shift", "vec3"),
        y("single", "boolean"),
        no("items", "array<InstanceItem>"),
        no("hidden_viewport", "boolean"),
        no("hidden_render", "boolean"),
    ]),
    ("InstanceItem", &[y("label", "string"), y("world_matrix", "mat4"), no("shift", "vec3")]),
    ("CameraAnimation", &[y("world_matrices", "array<mat4>"), y("focal_length", "array<number>"),
        y("focal_distance", "array<number>"), y("f_stop", "array<number>")]),
    ("Light", &[
        y("id", "string"),
        y("name", "string"),
        y("label", "string"),
        y("parent", "string|null"),
        no("parent_bone", "string|null"),
        y("world_matrix", "mat4"),
        yv("kind", "string", &LIGHT_KINDS),
        yv("illumination", "string", &["on", "off", "diffuse", "specular"]),
        y("color", "vec3"),
        y("intensity", "number"),
        y("intensity_scale", "number"),
        y("photometric", "boolean"),
        y("flux", "number"),
        y("temperature", "number"),
        yv("shape", "string", &LIGHT_SHAPES),
        y("width", "number"),
        y("height", "number"),
        y("two_sided", "boolean"),
        y("render_emitter", "boolean"),
        y("portal", "boolean"),
        no("spread_angle", "number"),
        no("beam_exponent", "number"),
        no("ies", "string|null"),
        no("hidden_viewport", "boolean"),
        no("hidden_render", "boolean"),
    ]),
    ("Environment", &[
        yv("mode", "string", &ENVIRONMENT_MODES),
        y("intensity", "number"),
        y("tint", "vec3"),
        y("map", "string|null"),
        y("rotation", "number"),
        y("orientation", "vec3"),
        y("draw_dome", "boolean"),
        y("sun_sky", "SunSky"),
    ]),
    ("SunSky", &[
        y("latitude", "number"),
        y("longitude", "number"),
        y("day", "integer"),
        y("time", "number"),
        y("utc_offset", "number"),
        y("sun_node", "mat4|null"),
        y("multiplier", "number"),
        y("haze", "number"),
        no("sun_disk_intensity", "number"),
    ]),
    ("ToneMapping", &[
        y("enabled", "boolean"),
        y("film_iso", "number"),
        y("shutter_speed", "number"),
        y("f_stop", "number"),
        y("cm2_factor", "number"),
        y("burn_highlights", "number"),
        y("crush_blacks", "number"),
        y("saturation", "number"),
        y("vignetting", "number"),
        y("gamma", "number"),
        no("burn_per_component", "boolean"),
        no("white_point", "vec3"),
    ]),
    ("Animation", &[y("world_matrices", "array<mat4>"), y("channels", "array<AnimatedChannel>")]),
    ("AnimatedChannel", &[
        no("bone", "string"),
        nv("channel", "string", &ANIMATED_BONE_CHANNELS),
        nv("axis", "string", XYZ),
        no("control", "string"),
        no("morph", "string"),
        y("values", "array<number>"),
    ]),
    ("Source", &[y("asset_url", "string|null"), y("geometry_url", "string|null"), y("vertex_count", "integer")]),
    ("Graft", &[y("vertex_pairs", "array<array<integer>>"), y("hidden_faces", "array<integer>")]),
    ("FittedTo", &[
        y("name", "string"),
        y("label", "string"),
        y("asset_url", "string|null"),
        y("vertex_count", "integer"),
        y("centers", "map<vec3>"),
        y("samples", "array<delta>"),
    ]),
    ("Shell", &[y("target", "string"), y("offset", "number"), y("materials", "array<integer|null>"),
        y("face_groups", "array<boolean>")]),
    ("Strands", &[y("file", "string"), y("strand_count", "integer"), y("point_count", "integer"),
        y("surface", "string|null")]),
    ("HD", &[y("file", "string"), y("level", "integer"), y("vertex_count", "integer")]),
    ("VertexCache", &[y("file", "string"), y("vertex_count", "integer"), y("frame_count", "integer")]),
    ("Block", &[y("offset", "integer"), y("count", "integer")]),
    ("Mesh", &[
        y("vertex_count", "integer"),
        y("vertices", "array<vec3>"),
        y("faces", "array<polygon>"),
        y("face_groups", "array<string>"),
        y("face_group_indices", "array<integer>"),
        y("face_materials", "array<integer>"),
        y("uv_sets", "array<UVSet>"),
        y("active_uv_set", "string|null"),
        y("subd_viewport_level", "integer"),
        y("subd_render_level", "integer"),
    ]),
    ("UVSet", &[y("name", "string"), y("coords", "array<vec2>"), y("face_indices", "array<array<integer>>")]),
    ("Material", &[y("name", "string"), y("shader", "string"), y("properties", "map<MaterialValue>")]),
    ("MaterialValue", &[y("value", "value"), y("image", "string|null")]),
    ("Bone", &[
        y("name", "string"),
        y("label", "string"),
        y("parent", "string|null"),
        y("center", "vec3"),
        y("end", "vec3"),
        y("orientation", "quat"),
        yv("rotation_order", "string", &ROTATION_ORDERS),
        y("inherits_scale", "boolean"),
        no("rotation_limits", "map<array<number>>"),
    ]),
    ("Skin", &[yv("method", "string", &["linear", "dual_quaternion", "blended"]),
        y("weights", "map<array<weight>>")]),
    ("BonePose", &[
        y("bone", "string"),
        y("rotation", "vec3"),
        y("translation", "vec3"),
        y("scale", "vec3"),
        y("general_scale", "number"),
        y("world_matrix", "mat4"),
    ]),
    ("Morph", &[
        y("name", "string"),
        y("label", "string"),
        y("group", "string"),
        yv("kind", "string", &["shape", "corrective", "expression"]),
        y("value", "number"),
        y("min", "number"),
        y("max", "number"),
        y("source_url", "string|null"),
        y("deltas", "array<delta>"),
        y("control", "string|null"),
        no("base", "number"),
    ]),
    ("Control", &[
        y("id", "string"),
        y("label", "string"),
        y("group", "string"),
        y("value", "number"),
        y("min", "number"),
        y("max", "number"),
        y("clamped", "boolean"),
        y("slider", "boolean"),
        no("shape", "boolean"),
        y("inputs", "array<Input>"),
    ]),
    ("Input", &[
        yv("op", "string", &formula::OPS),
        y("source", "InputSource"),
        no("scalar", "number"),
        no("addend", "number"),
        no("keys", "array<vec2>"),
        nv("interpolation", "string", &formula::INTERPOLATIONS),
    ]),
    ("InputSource", &[no("control", "string"), no("bone", "string"), nv("channel", "string", &["rotation"]),
        nv("axis", "string", XYZ)]),
    ("DrivenChannel", &[y("bone", "string"), yv("channel", "string", &["rotation", "translation"]),
        yv("axis", "string", XYZ), y("control", "string")]),
    ("DrivenPivot", &[y("bone", "string"), yv("axis", "string", XYZ), y("control", "string"),
        nv("point", "string", &["center", "end"])]),
    ("ScaleChannel", &[y("bone", "string|null"), y("control", "string")]),
    ("AssetEntry", &[
        yv("type", "string", &["morph", "pose", "shape", "displacement", "clothing", "prop"]),
        y("path", "string"),
        y("content_dir", "string"),
        y("name", "string"),
        y("target_geometry_url", "string|null"),
        y("target_label", "string"),
        y("value", "number|null"),
        no("material", "string"),
        no("displacement_min", "number"),
        no("displacement_max", "number"),
        no("detail_level", "integer"),
        nv("projection", "string", &PROJECTIONS),
        no("saved_path", "string|null"),
        no("smoothing", "Smoothing|null"),
        nv("face_groups", "string", &FACE_GROUPS),
        no("content_type", "string"),
        no("shown", "map<array<number>>"),
        no("in_world", "boolean"),
    ]),
    ("Smoothing", &[yv("type", "string", &SMOOTHING_TYPES), y("iterations", "integer"), y("collide", "boolean"),
        y("collision_iterations", "integer"), no("collision_item", "string|null")]),
];

pub fn record(name: &str) -> Option<&'static [Field]> {
    RECORDS.iter().find(|(n, _)| *n == name).map(|(_, f)| *f)
}

// ------------------------------------------------------------------ patterns (Python's re.match)

/// `s` without the one final newline Python's `$` lets through
fn dollar(s: &str) -> [&str; 2] {
    [s, s.strip_suffix('\n').unwrap_or(s)]
}

fn digit(c: char) -> bool {
    text::is_decimal(c)
}

/// `^[A-Za-z0-9_.-]+$`
fn id_ok(s: &str) -> bool {
    dollar(s).iter().any(|s| !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || "_.-".contains(c)))
}

/// `^([A-Za-z]:/|/)`
pub fn absolute(s: &str) -> bool {
    let b = s.as_bytes();
    s.starts_with('/') || (b.len() >= 3 && b[0].is_ascii_alphabetic() && b[1] == b':' && b[2] == b'/')
}

/// `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$`
pub(crate) fn created_ok(s: &str) -> bool {
    fn one(s: &str) -> bool {
        let c: Vec<char> = s.chars().collect();
        let shape = "dddd-dd-ddTdd:dd:dd";
        if c.len() < shape.len() + 1 {
            return false;
        }
        for (k, want) in shape.chars().enumerate() {
            let ok = if want == 'd' { digit(c[k]) } else { c[k] == want };
            if !ok {
                return false;
            }
        }
        let mut i = shape.len();
        if c[i] == '.' {
            i += 1;
            let start = i;
            while i < c.len() && digit(c[i]) {
                i += 1;
            }
            if i == start {
                return false;
            }
        }
        i + 1 == c.len() && c[i] == 'Z'
    }
    dollar(s).iter().any(|s| one(s))
}

/// `^[A-Za-z0-9_]+$`
fn name_ok(s: &str) -> bool {
    dollar(s).iter().any(|s| !s.is_empty() && s.chars().all(|c| c.is_ascii_alphanumeric() || c == '_'))
}

/// `^Follower/Wardrobe(/[A-Za-z0-9][A-Za-z0-9 \-]*)*$`
fn content_type_ok(s: &str) -> bool {
    fn one(s: &str) -> bool {
        let Some(rest) = s.strip_prefix(CONTENT_TYPE_ROOT) else { return false };
        if rest.is_empty() {
            return true;
        }
        let Some(rest) = rest.strip_prefix('/') else { return false };
        rest.split('/').all(|part| {
            let mut c = part.chars();
            c.next().is_some_and(|f| f.is_ascii_alphanumeric())
                && c.all(|x| x.is_ascii_alphanumeric() || x == ' ' || x == '-')
        })
    }
    dollar(s).iter().any(|s| one(s))
}

/// `^name://@selection(?:/[^:/?#]+)?:\?(?:(?:rotation|translation|scale)/[xyz]|scale/general)/value$`
fn shown_url_ok(s: &str) -> bool {
    fn one(s: &str) -> bool {
        let Some(rest) = s.strip_prefix("name://@selection") else { return false };
        let rest = match rest.strip_prefix('/') {
            Some(r) => {
                let end = r.find(|c: char| ":/?#".contains(c)).unwrap_or(r.len());
                if end == 0 {
                    return false;
                }
                &r[end..]
            }
            None => rest,
        };
        let Some(rest) = rest.strip_prefix(":?") else { return false };
        let Some(channel) = rest.strip_suffix("/value") else { return false };
        if channel == "scale/general" {
            return true;
        }
        let Some((prop, axis)) = channel.split_once('/') else { return false };
        ["rotation", "translation", "scale"].contains(&prop) && ["x", "y", "z"].contains(&axis)
    }
    dollar(s).iter().any(|s| one(s))
}

/// `^(\d+)\.(\d+)$` and its two numbers (None when they do not fit 64 bits)
pub fn version_numbers(s: &str) -> Option<(u64, u64)> {
    let number = |p: &str| -> Option<u64> {
        if p.is_empty() {
            return None;
        }
        let mut v: u64 = 0;
        for c in p.chars() {
            let d = text::decimal_value(c)?;
            v = v.checked_mul(10)?.checked_add(d.into())?;
        }
        Some(v)
    };
    dollar(s).iter().find_map(|s| {
        let (a, b) = s.split_once('.')?;
        Some((number(a)?, number(b)?))
    })
}

/// True when a reader of version `own` accepts `version` (FORMAT.md "Versions"); `version` is None when it is no str
pub fn is_compatible(version: Option<&str>, own: &str) -> bool {
    let Some((major, minor)) = version.and_then(version_numbers) else { return false };
    let (own_major, own_minor) = version_numbers(own).expect("a version of ours");
    if major != own_major {
        return false;
    }
    major != 0 || minor == own_minor
}

// ------------------------------------------------------------------ table checks

/// `_is_number`: an int or a finite float, not a bool
fn is_number(v: &Value) -> bool {
    match v {
        Value::Int(_) => true,
        Value::Float(f) => f.is_finite(),
        _ => false,
    }
}

fn numbers(v: &Value, n: usize) -> bool {
    v.as_list().is_some_and(|l| l.len() == n && l.iter().all(is_number))
}

fn non_negative_int(v: &Value) -> bool {
    v.as_int().is_some_and(|i| i >= 0)
}

fn check_base(value: &Value, type_: &str, path: &str, errors: &mut Vec<String>) -> Result<()> {
    let ok = match type_ {
        "string" => matches!(value, Value::Str(_)),
        "integer" => matches!(value, Value::Int(_)),
        "number" => is_number(value),
        "boolean" => matches!(value, Value::Bool(_)),
        "vec2" => numbers(value, 2),
        "vec3" => numbers(value, 3),
        "quat" => {
            let ok = numbers(value, 4);
            if ok {
                let squares = value.items().iter().map(|x| {
                    let x = x.num().expect("a number");
                    x * x
                }).collect::<Vec<_>>();
                let length = num::sqrt(num::sum(squares).f())?;
                if (length - 1.0).abs() > 1e-4 {
                    errors.push(format!("{path}: quaternion is not unit length"));
                    return Ok(());
                }
            }
            ok
        }
        "mat4" => {
            let ok = value.as_list().is_some_and(|l| l.len() == 4 && l.iter().all(|r| numbers(r, 4)));
            if ok {
                let last = &value.as_list().expect("a list")[3];
                let want = [0, 0, 0, 1];
                if !last.items().iter().zip(want).all(|(x, w)| x.num().expect("a number") == Num::Int(w)) {
                    errors.push(format!("{path}: last row of mat4 must be [0, 0, 0, 1]"));
                    return Ok(());
                }
            }
            ok
        }
        "polygon" => value.as_list().is_some_and(|l| l.len() >= 3 && l.iter().all(non_negative_int)),
        "delta" => value.as_list().is_some_and(|l| {
            l.len() == 4 && non_negative_int(&l[0]) && l[1..].iter().all(is_number)
        }),
        "weight" => value.as_list().is_some_and(|l| {
            l.len() == 2 && non_negative_int(&l[0]) && is_number(&l[1]) && {
                let w = l[1].num().expect("a number");
                w >= Num::Int(0) && w <= Num::Float(1.0)
            }
        }),
        "value" => {
            is_number(value)
                || matches!(value, Value::Bool(_) | Value::Str(_))
                || value.as_list().is_some_and(|l| l.iter().all(is_number))
        }
        _ => return Err(Error::Value(format!("unknown base type {type_}"))),
    };
    if !ok {
        errors.push(format!("{path}: expected {type_}"));
    }
    Ok(())
}

fn finite32(xs: &[f32]) -> bool {
    xs.iter().all(|x| x.is_finite())
}

/// An array of an array file that is valid as a list of `inner` as a whole (the item checks name what is wrong
/// otherwise)
fn arr_ok(a: &Arr, inner: &str) -> bool {
    match (a, inner) {
        (Arr::Vec3(v), "vec3") => v.iter().all(|x| x.is_finite()),
        (Arr::Polys { sizes, .. }, "polygon") => sizes.iter().all(|&n| n >= 3),
        (Arr::Polys { .. }, "array<integer>") => true,
        (Arr::Ints(_), "integer") => true,
        (Arr::Vec2(v), "vec2") => finite32(v),
        (Arr::Weights { weights, .. }, "weight") => weights.iter().all(|&w| (0.0..=1.0).contains(&w)),
        (Arr::Deltas { offsets, .. }, "delta") => finite32(offsets),
        _ => false,
    }
}

/// The block check of plan item 15.1, which the Python validator ran before the item checks: True when every item
/// of the list passes (here the item checks find nothing; the list of an array file is checked as a whole)
pub fn block_ok(values: &Value, inner: &str) -> Result<bool> {
    let mut errors = Vec::new();
    check_type(values, &format!("array<{inner}>"), "", &mut errors, false)?;
    Ok(errors.is_empty())
}

fn check_type(value: &Value, type_: &str, path: &str, errors: &mut Vec<String>, strict: bool) -> Result<()> {
    let mut type_ = type_;
    if let Some(t) = type_.strip_suffix("|null") {
        if value.is_null() {
            return Ok(());
        }
        type_ = t;
    }
    if let Some(inner) = type_.strip_prefix("array<").and_then(|t| t.strip_suffix('>')) {
        match value {
            Value::List(items) => {
                for (i, item) in items.iter().enumerate() {
                    check_type(item, inner, &format!("{path}[{i}]"), errors, strict)?;
                }
            }
            Value::Arr(a) => {
                if !arr_ok(a, inner) {
                    for (i, item) in a.to_lists().iter().enumerate() {
                        check_type(item, inner, &format!("{path}[{i}]"), errors, strict)?;
                    }
                }
            }
            _ => errors.push(format!("{path}: expected {type_}")),
        }
        return Ok(());
    }
    if let Some(inner) = type_.strip_prefix("map<").and_then(|t| t.strip_suffix('>')) {
        let Value::Dict(d) = value else {
            errors.push(format!("{path}: expected {type_}"));
            return Ok(());
        };
        for (k, item) in d.iter() {
            check_type(item, inner, &format!("{path}[{}]", text::repr_str(k)), errors, strict)?;
        }
        return Ok(());
    }
    if record(type_).is_some() {
        return check_record(value, type_, path, errors, strict);
    }
    check_base(value, type_, path, errors)
}

pub fn check_record(value: &Value, record_name: &str, path: &str, errors: &mut Vec<String>, strict: bool) -> Result<()> {
    let fields = record(record_name).ok_or_else(|| Error::Key(record_name.into()))?;
    let Value::Dict(d) = value else {
        errors.push(format!("{path}: expected {record_name} object"));
        return Ok(());
    };
    let is_figure = d.get("type").and_then(Value::as_str) == Some("figure");
    for field in fields {
        let name = field.name;
        let fpath = if path.is_empty() { name.to_string() } else { format!("{path}.{name}") };
        let have = d.get(name);
        match field.required {
            Required::Figure => {
                if is_figure && have.is_none() {
                    errors.push(format!("{fpath}: missing (required for figures)"));
                    continue;
                }
                if !is_figure && have.is_some() {
                    errors.push(format!("{fpath}: only allowed for figures"));
                    continue;
                }
            }
            Required::Yes if have.is_none() => {
                errors.push(format!("{fpath}: missing"));
                continue;
            }
            _ => {}
        }
        let Some(v) = have else { continue };
        let before = errors.len();
        check_type(v, field.type_, &fpath, errors, strict)?;
        if !field.values.is_empty() && errors.len() == before && !v.is_null() {
            let allowed = v.as_str().is_some_and(|s| field.values.contains(&s));
            if !allowed {
                errors.push(format!("{fpath}: {} is not one of {}", v.repr(), field.values.join(", ")));
            }
        }
    }
    if strict {
        for name in d.keys() {
            if !fields.iter().any(|f| f.name == name) {
                errors.push(if path.is_empty() { format!("{name}: unknown field") } else { format!("{path}.{name}: unknown field") });
            }
        }
    }
    Ok(())
}

/// Rule 11: why `image` (MaterialValue.image) is not allowed, or None when it is.
fn image_path_problem(image: Option<&str>) -> Option<String> {
    let image = image?;
    if image.is_empty() || image.contains('\\') {
        return Some("must be non-empty and use '/'".into());
    }
    if absolute(image) {
        return None;
    }
    let parts: Vec<&str> = image.split('/').collect();
    if parts[0] != TEXTURE_DIR || parts.len() < 2 || parts.iter().any(|p| ["", ".", ".."].contains(p)) {
        return Some(format!("a relative path must stay inside the package's {TEXTURE_DIR}/ folder"));
    }
    None
}

// ------------------------------------------------------------------ reading validated records

static NULL: Value = Value::Null;

/// `v[key]` of a record (null when missing: the rules read only what the table checks found)
fn f<'a>(v: &'a Value, key: &str) -> &'a Value {
    v.get(key).unwrap_or(&NULL)
}

fn s<'a>(v: &'a Value, key: &str) -> &'a str {
    f(v, key).as_str().unwrap_or("")
}

fn int(v: &Value, key: &str) -> i64 {
    f(v, key).as_int().unwrap_or(0)
}

fn n(v: &Value, key: &str) -> Num {
    f(v, key).num().unwrap_or(Num::Int(0))
}

/// A list field (an empty slice for anything else)
fn list<'a>(v: &'a Value, key: &str) -> &'a [Value] {
    f(v, key).as_list().map_or(&[], Vec::as_slice)
}


fn repr(v: &Value, key: &str) -> String {
    f(v, key).repr()
}

const I0: Num = Num::Int(0);

/// Lists of ints (faces, UV face indices, graft pairs): each row's length and every item, row after row
struct Rows {
    sizes: Vec<usize>,
    flat: Vec<i64>,
}

impl Rows {
    fn of(v: &Value) -> Rows {
        match v {
            Value::Arr(a) => match &**a {
                Arr::Polys { sizes, corners } => Rows {
                    sizes: sizes.iter().map(|&n| n as usize).collect(),
                    flat: corners.iter().map(|&c| i64::from(c)).collect(),
                },
                _ => Rows { sizes: Vec::new(), flat: Vec::new() },
            },
            Value::List(rows) => {
                let mut out = Rows { sizes: Vec::with_capacity(rows.len()), flat: Vec::new() };
                for r in rows {
                    let items = r.as_list().map_or(&[][..], Vec::as_slice);
                    out.sizes.push(items.len());
                    out.flat.extend(items.iter().map(|x| x.as_int().unwrap_or(0)));
                }
                out
            }
            _ => Rows { sizes: Vec::new(), flat: Vec::new() },
        }
    }

    fn len(&self) -> usize {
        self.sizes.len()
    }

    fn iter(&self) -> impl Iterator<Item = &[i64]> {
        let mut at = 0;
        self.sizes.iter().map(move |&n| {
            let row = &self.flat[at..at + n];
            at += n;
            row
        })
    }
}

/// A list of ints (face_materials, hidden_faces)
fn ints(v: &Value) -> Vec<i64> {
    match v {
        Value::Arr(a) => match &**a {
            Arr::Ints(x) => x.iter().map(|&i| i64::from(i)).collect(),
            _ => Vec::new(),
        },
        Value::List(l) => l.iter().map(|x| x.as_int().unwrap_or(0)).collect(),
        _ => Vec::new(),
    }
}

/// The first item of each row (the vertex indices of weights and deltas)
fn first_column(v: &Value) -> Vec<i64> {
    match v {
        Value::Arr(a) => match &**a {
            Arr::Weights { indices, .. } | Arr::Deltas { indices, .. } => indices.iter().map(|&i| i64::from(i)).collect(),
            _ => Vec::new(),
        },
        Value::List(l) => l.iter().map(|r| r.as_list().and_then(|r| r.first()).and_then(Value::as_int).unwrap_or(0)).collect(),
        _ => Vec::new(),
    }
}

fn has_duplicates(xs: &[i64]) -> bool {
    if xs.windows(2).all(|w| w[0] < w[1]) {
        return false;
    }
    let mut sorted = xs.to_vec();
    sorted.sort_unstable();
    sorted.windows(2).any(|w| w[0] == w[1])
}

/// The str values of a list field's records' `key` (`{b["name"] for b in obj["skeleton"]}`)
fn names_of<'a>(records: &'a [Value], key: &str) -> Vec<&'a str> {
    records.iter().map(|r| s(r, key)).collect()
}

// ------------------------------------------------------------------ Object rules

/// Rules 5-11 for one Object that already passed the table checks.
fn object_rules(obj: &Value, path: &str, errors: &mut Vec<String>) -> Result<()> {
    let mesh = f(obj, "mesh");
    let mut nv = int(mesh, "vertex_count");
    let vertices = f(mesh, "vertices").len() as i64;
    if vertices != nv {
        errors.push(format!("{path}.mesh.vertex_count: {nv} but {vertices} vertices"));
    }
    let source_count = int(f(obj, "source"), "vertex_count");
    if f(obj, "update").as_str() == Some("sliders") {
        // rule 26: the morphs' vertices are those of the mesh in the reader's scene
        nv = source_count;
    } else if source_count != nv {
        errors.push(format!("{path}.source.vertex_count: {source_count} differs from mesh.vertex_count {nv}"));
    }
    let faces = Rows::of(f(mesh, "faces"));
    // Plan item 15.1: each loop below runs only when a check of the whole list finds a problem, to name it.
    if faces.flat.iter().copied().max().unwrap_or(-1) >= nv {
        for (i, face) in faces.iter().enumerate() {
            if let Some(bad) = face.iter().find(|&&v| v >= nv) {
                errors.push(format!("{path}.mesh.faces[{i}]: vertex index {bad} out of range (vertex_count {nv})"));
            }
        }
    }
    let nf = faces.len();
    for (key, limit, what) in [
        ("face_group_indices", list(mesh, "face_groups").len() as i64, "face_groups"),
        ("face_materials", list(obj, "materials").len() as i64, "materials"),
    ] {
        let values = ints(f(mesh, key));
        if values.len() != nf {
            errors.push(format!("{path}.mesh.{key}: {} entries for {nf} faces", values.len()));
        }
        if let Some((i, v)) = values.iter().enumerate().find(|&(_, &v)| v >= limit || v < 0) {
            errors.push(format!("{path}.mesh.{key}[{i}]: {v} out of range ({limit} {what})"));
        }
    }
    let mut uv_names: Vec<&str> = Vec::new();
    for (u, uv) in list(mesh, "uv_sets").iter().enumerate() {
        uv_names.push(s(uv, "name"));
        let fi = Rows::of(f(uv, "face_indices"));
        let coords = f(uv, "coords").len() as i64;
        let upath = format!("{path}.mesh.uv_sets[{u}]");
        if fi.len() != nf {
            errors.push(format!("{upath}.face_indices: {} entries for {nf} faces", fi.len()));
            continue;
        }
        if fi.sizes == faces.sizes
            && fi.flat.iter().copied().min().unwrap_or(0) >= 0
            && fi.flat.iter().copied().max().unwrap_or(-1) < coords
        {
            continue;
        }
        for (i, (corners, face)) in fi.iter().zip(faces.iter()).enumerate() {
            if corners.len() != face.len() {
                errors.push(format!("{upath}.face_indices[{i}]: {} corners for a face with {}", corners.len(), face.len()));
                break;
            }
            if corners.iter().any(|&c| c < 0 || c >= coords) {
                errors.push(format!("{upath}.face_indices[{i}]: index out of range ({coords} coords)"));
                break;
            }
        }
    }
    if uv_names.iter().collect::<HashSet<_>>().len() != uv_names.len() {
        errors.push(format!("{path}.mesh.uv_sets: duplicate UV set names"));
    }
    let active = f(mesh, "active_uv_set");
    if active.is_null() != uv_names.is_empty() {
        errors.push(format!("{path}.mesh.active_uv_set: must be null exactly when there are no UV sets"));
    } else if let Some(a) = active.as_str()
        && !uv_names.contains(&a)
    {
        errors.push(format!("{path}.mesh.active_uv_set: {} is not a UV set", active.repr()));
    }

    let figure = s(obj, "type") == "figure";
    let deps = if figure {
        let mut bones: HashSet<&str> = HashSet::new();
        for (i, bone) in list(obj, "skeleton").iter().enumerate() {
            let name = s(bone, "name");
            if bones.contains(name) {
                errors.push(format!("{path}.skeleton[{i}]: duplicate bone {}", repr(bone, "name")));
            }
            if let Some(p) = f(bone, "parent").as_str()
                && !bones.contains(p)
            {
                errors.push(format!("{path}.skeleton[{i}]: parent {} is not an earlier bone", repr(bone, "parent")));
            }
            bones.insert(name);
            // rule 29
            if let Some(limits) = bone.get("rotation_limits").and_then(Value::as_dict) {
                for (axis, lim) in limits.iter() {
                    let where_ = format!("{path}.skeleton[{i}].rotation_limits[{}]", text::repr_str(axis));
                    let items = lim.items();
                    if !["x", "y", "z"].contains(&axis) {
                        errors.push(format!("{where_}: not an axis (x, y or z)"));
                    } else if items.len() != 2 || !items.iter().all(is_number) {
                        errors.push(format!("{where_}: expected [min, max]"));
                    } else if items[0].num() > items[1].num() {
                        errors.push(format!("{where_}: min {} is above max {}", items[0].py_str(), items[1].py_str()));
                    }
                }
            }
        }
        if let Some(weights) = f(obj, "skin").get("weights").and_then(Value::as_dict) {
            for (bone, ws) in weights.iter() {
                if !bones.contains(bone) {
                    errors.push(format!("{path}.skin.weights[{}]: not a bone", text::repr_str(bone)));
                }
                let indices = first_column(ws);
                if let Some(bad) = indices.iter().find(|&&v| v >= nv) {
                    errors.push(format!("{path}.skin.weights[{}]: vertex index {bad} out of range", text::repr_str(bone)));
                }
            }
        }
        let posed = names_of(list(obj, "pose"), "bone");
        let mut sorted_posed = posed.clone();
        sorted_posed.sort_unstable();
        let mut sorted_bones: Vec<&str> = bones.iter().copied().collect();
        sorted_bones.sort_unstable();
        let posed_set: HashSet<&str> = posed.iter().copied().collect();
        if sorted_posed != sorted_bones || posed_set.len() != posed.len() {
            let mut missing: Vec<&str> = bones.difference(&posed_set).copied().collect();
            missing.sort_unstable();
            let mut extra: Vec<&str> = posed_set.difference(&bones).copied().collect();
            extra.sort_unstable();
            errors.push(format!(
                "{path}.pose: needs exactly one entry per bone (missing {}, unknown {})",
                str_list_repr(&missing),
                str_list_repr(&extra)
            ));
        }
        control_rules(obj, &bones, path, errors)
    } else {
        Some(HashMap::new())
    };

    for (i, mat) in list(obj, "materials").iter().enumerate() {
        if let Some(props) = f(mat, "properties").as_dict() {
            for (label, prop) in props.iter() {
                if let Some(problem) = image_path_problem(f(prop, "image").as_str()) {
                    errors.push(format!("{path}.materials[{i}].properties[{}].image: {problem}", text::repr_str(label)));
                }
            }
        }
    }

    let mut seen: HashSet<&str> = HashSet::new();
    let controls: HashSet<&str> = obj.get("controls").map(|c| names_of(c.as_list().map_or(&[], Vec::as_slice), "id"))
        .unwrap_or_default().into_iter().collect();
    for (i, morph) in list(obj, "morphs").iter().enumerate() {
        let mpath = format!("{path}.morphs[{i}]");
        let name = s(morph, "name");
        if seen.contains(name) {
            errors.push(format!("{mpath}: duplicate morph name {}", repr(morph, "name")));
        }
        seen.insert(name);
        let kind = s(morph, "kind");
        let ctl = f(morph, "control").as_str();
        if kind == "shape" && ctl.is_some() {
            errors.push(format!("{mpath}.control: a shape morph has no control"));
        } else if kind != "shape" && ctl.is_none() && f(obj, "conform_target").is_null()
            && !obj.get("fitted_to").is_some_and(Value::truthy)
        {
            errors.push(format!("{mpath}.control: a {kind} morph needs a control unless its object is fitted to a figure"));
        } else if let Some(c) = ctl
            && !controls.contains(c)
        {
            errors.push(format!("{mpath}.control: {} is not a control of the object", text::repr_str(c)));
        } else if let (Some(c), Some(deps)) = (ctl, &deps)
            && (kind == "expression") != deps.get(c).is_some_and(|d| d.0)
        {
            errors.push(format!("{mpath}.control: an expression morph's control reads a slider, a corrective's does not"));
        }
        if morph.as_dict().is_some_and(|d| d.contains("base")) && kind != "expression" {
            errors.push(format!("{mpath}.base: only an expression morph has a base"));
        }
        if n(morph, "min") > n(morph, "max") {
            errors.push(format!("{mpath}: min is greater than max"));
        }
        let indices = first_column(f(morph, "deltas"));
        if has_duplicates(&indices) {
            errors.push(format!("{mpath}.deltas: a vertex appears more than once"));
        }
        if indices.iter().copied().max().unwrap_or(-1) >= nv {
            errors.push(format!("{mpath}.deltas: vertex index out of range (vertex_count {nv})"));
        }
    }

    if let Some(graft) = obj.get_some("graft") {
        graft_rules(obj, graft, path, errors);
    }
    if let Some(fitted) = obj.get_some("fitted_to") {
        fitted_to_rules(obj, fitted, path, errors);
    }
    if obj.get_some("update").is_some() || obj.get_some("update_of").is_some() {
        update_rules(obj, path, errors);
    }
    if let Some(shell) = obj.get_some("shell") {
        shell_rules(obj, shell, path, errors);
    }
    if let Some(strands) = obj.get_some("strands") {
        strands_rules(obj, strands, path, errors);
    }
    if let Some(hd) = obj.get_some("hd") {
        hd_rules(obj, hd, path, errors);
    }
    if let Some(anim) = obj.get_some("animation") {
        animation_rules(obj, anim, path, errors);
    }
    if let Some(smooth) = obj.get_some("smoothing") {
        smoothing_rules(obj, smooth, path, errors);
    }
    if let Some(cache) = obj.get_some("cache") {
        cache_rules(obj, cache, path, errors);
    }
    if obj.get_some("sculpts").is_some() {
        sculpt_rules(obj, path, errors);
    }
    hidden_rules(obj, path, errors);
    Ok(())
}

/// Rule 35.
fn sculpt_rules(obj: &Value, path: &str, errors: &mut Vec<String>) {
    let mut seen = Vec::new();
    for (i, sculpt) in list(obj, "sculpts").iter().enumerate() {
        let (name, spath) = (s(sculpt, "name"), format!("{path}.sculpts[{i}]"));
        if seen.contains(&name) {
            errors.push(format!("{spath}: duplicate sculpt {}", repr(sculpt, "name")));
        }
        seen.push(name);
        let morph = list(obj, "morphs").iter().find(|m| s(m, "name") == name);
        if morph.is_some_and(|m| s(m, "kind") != "shape" || f(m, "value").num().map(Num::f) != f(sculpt, "value").num().map(Num::f)) {
            errors.push(format!("{spath}: the morph {} is not a shape at that value", repr(sculpt, "name")));
        }
    }
}

/// Rule 36: what Daz Studio hides.
fn hidden_rules(obj: &Value, path: &str, errors: &mut Vec<String>) {
    const FACES: [&str; 2] = ["hidden_faces", "hidden_faces_render"];
    if obj.get_some("update").is_some() {
        if let Some(extra) = ["hidden_viewport", "hidden_render"].iter().chain(&FACES).find(|k| obj.get(k).is_some()) {
            errors.push(format!("{path}.{extra}: an update has none"));
        }
        return;
    }
    let count = f(f(obj, "mesh"), "faces").len() as i64;
    let mut seen = HashSet::new();
    for key in FACES.into_iter().filter(|k| obj.get_some(k).is_some()) {
        for (i, &n) in ints(f(obj, key)).iter().enumerate() {
            if !(0..count).contains(&n) {
                errors.push(format!("{path}.{key}[{i}]: no face {n}"));
            } else if !seen.insert(n) {
                errors.push(format!("{path}.{key}[{i}]: face {n} is listed already"));
            }
        }
    }
}

/// Rule 25, the part that needs only the object (the direction: validate_package_data).
fn fitted_to_rules(obj: &Value, fitted: &Value, path: &str, errors: &mut Vec<String>) {
    if s(obj, "type") != "figure" {
        errors.push(format!("{path}.fitted_to: only a figure is fitted to a figure"));
        return;
    }
    if !f(obj, "conform_target").is_null() || obj.get_some("graft").is_some() {
        errors.push(format!("{path}.fitted_to: an object with a conform_target or a graft has no fitted_to"));
    }
    figure_identity_rules(fitted, &format!("{path}.fitted_to"), errors);
}

/// Rule 25's checks of a FittedTo record (Object.fitted_to, Object.update_of).
fn figure_identity_rules(fitted: &Value, fpath: &str, errors: &mut Vec<String>) {
    let count = int(fitted, "vertex_count");
    if count < 1 {
        errors.push(format!("{fpath}.vertex_count: must be at least 1"));
    }
    if !f(fitted, "centers").truthy() {
        errors.push(format!("{fpath}.centers: needs at least one bone"));
    }
    let indices = first_column(f(fitted, "samples"));
    if indices.is_empty() {
        errors.push(format!("{fpath}.samples: needs at least one vertex"));
    } else if indices.windows(2).any(|w| w[1] <= w[0]) || *indices.last().expect("not empty") >= count {
        errors.push(format!("{fpath}.samples: indices must be ascending, unique and below vertex_count"));
    }
}

/// Rule 26, the part that needs only the object (all or none, the direction: validate_package_data).
fn update_rules(obj: &Value, path: &str, errors: &mut Vec<String>) {
    let Some(update) = obj.get_some("update") else {
        errors.push(format!("{path}.update_of: only an update names the figure it updates"));
        return;
    };
    if s(obj, "type") != "figure" {
        errors.push(format!("{path}.update: only a figure is updated"));
        return;
    }
    let mesh = f(obj, "mesh");
    let weights = f(f(obj, "skin"), "weights");
    let controls = list(obj, "controls");
    if update.as_str() == Some("pose") {
        if int(mesh, "vertex_count") != 0 || f(obj, "materials").truthy() || f(obj, "morphs").truthy() || weights.truthy() {
            errors.push(format!("{path}: an update has no vertices, materials, morphs or skin weights"));
        }
    } else {
        // "sliders": the expression morphs of the sliders it adds, on the mesh of source.vertex_count vertices
        if int(mesh, "vertex_count") != 0 || f(obj, "materials").truthy() || weights.truthy() {
            errors.push(format!("{path}: an update has no vertices, materials or skin weights"));
        }
        if int(f(obj, "source"), "vertex_count") < 1 {
            errors.push(format!("{path}.source.vertex_count: a slider update names the vertex count of its mesh"));
        }
        if list(obj, "morphs").iter().any(|m| s(m, "kind") != "expression") {
            errors.push(format!("{path}.morphs: a slider update carries expression morphs only"));
        }
        if obj.get_some("animation").is_some() {
            errors.push(format!("{path}.animation: a slider update has none"));
        }
        if f(obj, "conform_target").is_null() && !controls.iter().any(|c| f(c, "slider").truthy()) {
            errors.push(format!("{path}.controls: a slider update of a figure has at least one slider"));
        }
        if controls.iter().any(|c| c.get("shape").is_some_and(Value::truthy))
            || obj.get("scale_channels").is_some_and(Value::truthy)
            || list(obj, "driven_pivots").iter().any(|p| p.get("point").and_then(Value::as_str) == Some("end"))
        {
            errors.push(format!("{path}: a slider update adds no shape sliders, scale channels or bone ends"));
        }
    }
    if !f(obj, "parent").is_null() || obj.get_some("graft").is_some() {
        errors.push(format!("{path}: an update has parent and graft null"));
    }
    const NONE: [&str; 6] = ["fitted_to", "shell", "strands", "hd", "cache", "smoothing"];
    if let Some(extra) = NONE.iter().find(|k| obj.get_some(k).is_some()) {
        errors.push(format!("{path}.{extra}: an update has none"));
    }
    let target = obj.get_some("update_of");
    if target.is_none() != !f(obj, "conform_target").is_null() {
        errors.push(format!("{path}.update_of: an update has it exactly when its conform_target is null"));
    } else if let Some(t) = target {
        figure_identity_rules(t, &format!("{path}.update_of"), errors);
    }
}

/// Rule 23, the part that needs only the object (the timeline: validate_package_data; the file: its reader).
fn cache_rules(obj: &Value, cache: &Value, path: &str, errors: &mut Vec<String>) {
    let cpath = format!("{path}.cache");
    let nv = int(f(obj, "mesh"), "vertex_count");
    if nv == 0 || obj.get_some("shell").is_some() || obj.get_some("strands").is_some() {
        errors.push(format!("{cpath}: a vertex cache belongs to an object with vertices that is not a shell or strands"));
        return;
    }
    let id = s(obj, "id");
    if s(cache, "file") != format!("cache/{id}.pc2") {
        errors.push(format!("{cpath}.file: must be 'cache/{id}.pc2'"));
    }
    if int(cache, "vertex_count") != nv {
        errors.push(format!("{cpath}.vertex_count: {}, the mesh has {nv}", int(cache, "vertex_count")));
    }
    if int(cache, "frame_count") < 1 {
        errors.push(format!("{cpath}.frame_count: needs at least one frame"));
    }
}

/// Rule 22, the part that needs only the object (the frame counts: validate_package_data).
fn animation_rules(obj: &Value, anim: &Value, path: &str, errors: &mut Vec<String>) {
    let apath = format!("{path}.animation");
    let bones: HashSet<&str> = names_of(obj.get("skeleton").and_then(Value::as_list).map_or(&[], Vec::as_slice), "name")
        .into_iter().collect();
    let controls = obj.get("controls").and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
    let sliders: HashSet<&str> = controls.iter().filter(|c| f(c, "slider").truthy()).map(|c| s(c, "id")).collect();
    let shapes: HashSet<&str> =
        list(obj, "morphs").iter().filter(|m| s(m, "kind") == "shape").map(|m| s(m, "name")).collect();
    if !f(anim, "world_matrices").truthy() {
        errors.push(format!("{apath}.world_matrices: needs at least one matrix"));
    }
    let mut seen: HashSet<(String, String, Option<String>, Option<String>)> = HashSet::new();
    for (i, ch) in list(anim, "channels").iter().enumerate() {
        let cpath = format!("{apath}.channels[{i}]");
        let d = ch.as_dict().expect("a record");
        let named: Vec<&str> = ["bone", "control", "morph"].into_iter().filter(|k| d.contains(k)).collect();
        if named.len() != 1 {
            errors.push(format!("{cpath}: names exactly one of bone, control and morph"));
            continue;
        }
        if !f(ch, "values").truthy() {
            errors.push(format!("{cpath}.values: needs at least one value"));
        }
        let key = if named[0] == "bone" {
            let channel = ch.get("channel").and_then(Value::as_str);
            match channel {
                None => errors.push(format!("{cpath}: a bone channel needs channel")),
                Some(c) if (c == "general_scale") == d.contains("axis") => {
                    errors.push(format!("{cpath}: axis goes with every bone channel but general_scale"));
                }
                _ => {}
            }
            let bone = s(ch, "bone");
            if !bones.contains(bone) {
                errors.push(format!("{cpath}.bone: {} is not a bone of the object", text::repr_str(bone)));
            }
            let axis = ch.get("axis").and_then(Value::as_str);
            ("bone".to_string(), bone.to_string(), channel.map(str::to_string), axis.map(str::to_string))
        } else {
            if d.contains("channel") || d.contains("axis") {
                errors.push(format!("{cpath}: channel and axis go with bone only"));
            }
            if d.contains("control") && !sliders.contains(s(ch, "control")) {
                errors.push(format!("{cpath}.control: {} is not a slider of the object", repr(ch, "control")));
            }
            if d.contains("morph") && !shapes.contains(s(ch, "morph")) {
                errors.push(format!("{cpath}.morph: {} is not a shape morph of the object", repr(ch, "morph")));
            }
            (named[0].to_string(), s(ch, named[0]).to_string(), None, None)
        };
        if !seen.insert(key) {
            errors.push(format!("{cpath}: the same property twice"));
        }
    }
}

/// The faces of a mesh as subd reads them: the quads up to the first face that is not one
fn quads(faces: &Rows) -> subd::Quads {
    let mut out = Vec::with_capacity(faces.len());
    for (j, face) in faces.iter().enumerate() {
        if face.len() != 4 {
            return subd::Quads { faces: out, bad: Some((j, face.len())) };
        }
        out.push([face[0], face[1], face[2], face[3]]);
    }
    subd::Quads::new(out)
}

/// Rule 19, the part that needs only the object itself (the file is checked by its reader).
fn hd_rules(obj: &Value, hd: &Value, path: &str, errors: &mut Vec<String>) {
    let hpath = format!("{path}.hd");
    let mesh = f(obj, "mesh");
    if int(mesh, "vertex_count") == 0 || obj.get_some("shell").is_some() || obj.get_some("strands").is_some() {
        errors.push(format!("{hpath}: an HD shape belongs to an object with vertices that is not a shell or strands"));
        return;
    }
    let id = s(obj, "id");
    if s(hd, "file") != format!("hd/{id}.bin") {
        errors.push(format!("{hpath}.file: must be 'hd/{id}.bin'"));
    }
    let level = int(hd, "level");
    if !(1..=subd::MAX_LEVEL).contains(&level) {
        errors.push(format!("{hpath}.level: {level} is outside 1..{}", subd::MAX_LEVEL));
        return;
    }
    let faces = Rows::of(f(mesh, "faces"));
    let ne = match subd::base_edges(&quads(&faces)) {
        Ok((_, _, ne)) => ne,
        Err(e) => {
            errors.push(format!("{hpath}: {e}"));
            return;
        }
    };
    let want = subd::counts(Num::Int(int(mesh, "vertex_count")), Num::Int(faces.len() as i64), Num::Int(ne as i64), level).0;
    let have = int(hd, "vertex_count");
    if Num::Int(have) != want {
        errors.push(format!("{hpath}.vertex_count: {have}, but level {level} of this mesh has {}", want.py_str()));
    }
}

/// Rule 18, the part that needs only the object itself (the file is checked by its reader).
fn strands_rules(obj: &Value, strands: &Value, path: &str, errors: &mut Vec<String>) {
    let spath = format!("{path}.strands");
    if s(obj, "type") != "prop" || int(f(obj, "mesh"), "vertex_count") != 0 || obj.get_some("shell").is_some() {
        errors.push(format!("{spath}: strands belong to a prop without vertices that is not a shell"));
    }
    if !f(obj, "materials").truthy() {
        errors.push(format!("{spath}: strands need at least one material"));
    }
    let id = s(obj, "id");
    if s(strands, "file") != format!("strands/{id}.bin") {
        errors.push(format!("{spath}.file: must be 'strands/{id}.bin'"));
    }
    let (sc, pc) = (int(strands, "strand_count"), int(strands, "point_count"));
    if sc < 1 || i128::from(pc) < 2 * i128::from(sc) {
        errors.push(format!("{spath}: {sc} strands with {pc} points"));
    }
    if f(strands, "surface").as_str() == Some(id) {
        errors.push(format!("{spath}.surface: strands cannot follow their own object"));
    }
}

/// Rule 17, the part that needs only the shell's own object.
fn shell_rules(obj: &Value, shell: &Value, path: &str, errors: &mut Vec<String>) {
    let spath = format!("{path}.shell");
    if s(obj, "type") != "prop" || int(f(obj, "mesh"), "vertex_count") != 0 {
        errors.push(format!("{spath}: a shell is a prop without vertices"));
    }
    if s(shell, "target") == s(obj, "id") {
        errors.push(format!("{spath}.target: a shell cannot copy itself"));
    }
    let nm = list(obj, "materials").len() as i64;
    for (i, m) in list(shell, "materials").iter().enumerate() {
        if let Some(m) = m.as_int()
            && !(0..nm).contains(&m)
        {
            errors.push(format!("{spath}.materials[{i}]: {m} out of range ({nm} materials)"));
            break;
        }
    }
}

/// Rule 17, the target side: an object of the package that is not a shell, one entry per target material.
fn shell_target_rules(obj: &Value, objects: &Dict, path: &str, errors: &mut Vec<String>) {
    let spath = format!("{path}.shell");
    let shell = f(obj, "shell");
    let r = s(shell, "target");
    match objects.get(r) {
        Some(target @ Value::Dict(_)) => {
            if target.get_some("shell").is_some() {
                errors.push(format!("{spath}.target: {} is itself a shell", text::repr_str(r)));
                return;
            }
            for (key, have) in [
                ("materials", f(target, "materials").len()),
                ("face_groups", f(f(target, "mesh"), "face_groups").len()),
            ] {
                let mine = f(shell, key).len();
                if mine != have {
                    errors.push(format!("{spath}.{key}: {mine} entries for {have} {key} of {}", text::repr_str(r)));
                }
            }
        }
        _ => errors.push(format!("{spath}.target: {} is not an object in the package", text::repr_str(r))),
    }
}

/// Rule 16, the part that needs only the graft's own object.
fn graft_rules(obj: &Value, graft: &Value, path: &str, errors: &mut Vec<String>) {
    let gpath = format!("{path}.graft");
    let nv = int(f(obj, "mesh"), "vertex_count");
    if f(obj, "conform_target").is_null() {
        errors.push(format!("{gpath}: a graft needs a conform_target"));
    }
    let (mut own, mut other) = (HashSet::new(), HashSet::new());
    let pairs = Rows::of(f(graft, "vertex_pairs"));
    for (i, pair) in pairs.iter().enumerate() {
        if pair.len() != 2 || pair[0] < 0 || pair[1] < 0 {
            errors.push(format!("{gpath}.vertex_pairs[{i}]: expected [own vertex, target vertex]"));
            return;
        }
        if pair[0] >= nv {
            errors.push(format!("{gpath}.vertex_pairs[{i}]: vertex {} out of range (vertex_count {nv})", pair[0]));
            return;
        }
        if own.contains(&pair[0]) || other.contains(&pair[1]) {
            errors.push(format!("{gpath}.vertex_pairs[{i}]: a vertex appears in two pairs"));
            return;
        }
        own.insert(pair[0]);
        other.insert(pair[1]);
    }
    let hidden = ints(f(graft, "hidden_faces"));
    if hidden.iter().collect::<HashSet<_>>().len() != hidden.len() || hidden.iter().any(|&x| x < 0) {
        errors.push(format!("{gpath}.hidden_faces: faces must be distinct and not negative"));
    }
}

/// Rule 16, the target side: pairs and hidden faces within the target's mesh.
fn graft_target_rules(obj: &Value, target: &Value, path: &str, errors: &mut Vec<String>) {
    let gpath = format!("{path}.graft");
    let graft = f(obj, "graft");
    let tmesh = f(target, "mesh");
    let nv = int(tmesh, "vertex_count");
    let tid = repr(target, "id");
    let pairs = Rows::of(f(graft, "vertex_pairs"));
    if let Some(bad) = pairs.iter().map(|p| p.get(1).copied().unwrap_or(0)).find(|&v| v >= nv) {
        errors.push(format!("{gpath}.vertex_pairs: target vertex {bad} out of range ({tid} has {nv})"));
    }
    let faces = f(tmesh, "faces").len() as i64;
    if let Some(bad) = ints(f(graft, "hidden_faces")).into_iter().find(|&x| x >= faces) {
        errors.push(format!("{gpath}.hidden_faces: face {bad} out of range ({tid} has {faces})"));
    }
}

/// The controls of a figure for formula.order, interned in the order of the record's list (a repeated id keeps its
/// first place and its last record, as Python's dict); ids past the end are control sources that name no control
struct OrderControls(Vec<Rc<Control>>);

impl Controls for OrderControls {
    fn ids(&mut self) -> FResult<Vec<Id>> {
        Ok((0..self.0.len()).collect())
    }

    fn get(&mut self, id: Id) -> FResult<Option<Rc<Control>>> {
        Ok(self.0.get(id).cloned())
    }
}

struct NameList(Vec<String>);

impl Names for NameList {
    fn repr(&self, id: Id) -> String {
        text::repr_str(&self.0[id])
    }

    fn str(&self, id: Id) -> String {
        self.0[id].clone()
    }
}

/// `formula.order(controls)` of the records (id, Control record): the ids in an order where each comes after those
/// it reads, or the FormulaError's message
fn order_controls(records: &[(&str, &Value)]) -> std::result::Result<Vec<String>, String> {
    let mut names: Vec<String> = Vec::new();
    let mut index: HashMap<String, usize> = HashMap::new();
    for (id, _) in records {
        if !index.contains_key(*id) {
            index.insert(id.to_string(), names.len());
            names.push(id.to_string());
        }
    }
    let known = names.len();
    let mut controls: Vec<Option<Rc<Control>>> = vec![None; known];
    for (id, c) in records {
        let mut inputs = Vec::new();
        for (j, inp) in list(c, "inputs").iter().enumerate() {
            let source = match f(inp, "source").get("control").and_then(Value::as_str) {
                Some(sub) => Source::Control(match index.get(sub) {
                    Some(&k) => k,
                    None => {
                        index.insert(sub.to_string(), names.len());
                        names.push(sub.to_string());
                        names.len() - 1
                    }
                }),
                None => Source::Other(j),
            };
            inputs.push(Input {
                op: Ok(Op::Add),
                source: Ok(source),
                scalar: Ok(I0),
                addend: Ok(I0),
                keys: Ok(Vec::new()),
                interpolation: Ok(Interp::Linear),
                part: None,
            });
        }
        let control = Control {
            value: Ok(n(c, "value")),
            clamped: Ok(f(c, "clamped").truthy()),
            min: Ok(n(c, "min")),
            max: Ok(n(c, "max")),
            inputs: Ok(inputs),
        };
        controls[index[*id]] = Some(Rc::new(control));
    }
    let mut table = OrderControls(controls.into_iter().map(|c| c.expect("every id has a record")).collect());
    let names = NameList(names);
    match formula::order(&mut table, &names) {
        Ok(ids) => Ok(ids.into_iter().map(|i| names.0[i].clone()).collect()),
        Err(FErr::E(e)) => Err(e.to_string()),
        Err(e) => Err(format!("{e:?}")),
    }
}
/// (reads a slider, reads a bone) of each control, counting what it reads through others
type Deps = HashMap<String, (bool, bool)>;

/// Rules 12 and 14 for a figure. Returns the controls' Deps, or None when the controls are not valid.
fn control_rules(obj: &Value, bones: &HashSet<&str>, path: &str, errors: &mut Vec<String>) -> Option<Deps> {
    let before = errors.len();
    let records = list(obj, "controls");
    let mut by_id: Vec<(&str, &Value)> = Vec::new();
    let mut ids: HashMap<&str, &Value> = HashMap::new();
    for (i, c) in records.iter().enumerate() {
        let cpath = format!("{path}.controls[{i}]");
        let id = s(c, "id");
        if ids.contains_key(id) {
            errors.push(format!("{cpath}: duplicate control id {}", text::repr_str(id)));
        }
        ids.insert(id, c);
        by_id.push((id, c));
        if n(c, "min") > n(c, "max") {
            errors.push(format!("{cpath}: min is greater than max"));
        }
        if c.get("shape").is_some_and(Value::truthy) && !f(c, "slider").truthy() {
            errors.push(format!("{cpath}.shape: only a slider is a shape slider"));
        }
    }
    let source_fields = record("InputSource").expect("a record");
    let centers = obj.get("fitted_to").filter(|v| v.truthy()).and_then(|v| v.get("centers")).filter(|v| v.truthy());
    for (i, c) in records.iter().enumerate() {
        for (j, inp) in list(c, "inputs").iter().enumerate() {
            let ipath = format!("{path}.controls[{i}].inputs[{j}]");
            let src = f(inp, "source");
            let sd = src.as_dict().expect("a record");
            let keys: HashSet<&str> = sd.keys().filter(|k| source_fields.iter().any(|fl| fl.name == *k)).collect();
            if sd.contains("control") {
                if keys != HashSet::from(["control"]) {
                    errors.push(format!("{ipath}.source: a control source has no bone, channel or axis"));
                } else if !ids.contains_key(s(src, "control")) {
                    errors.push(format!("{ipath}.source: {} is not a control of the object", repr(src, "control")));
                }
            } else if keys != HashSet::from(["bone", "channel", "axis"]) {
                errors.push(format!("{ipath}.source: needs either control, or bone, channel and axis"));
            } else {
                let bone = s(src, "bone");
                let in_centers = centers.and_then(Value::as_dict).is_some_and(|d| d.contains(bone));
                if !bones.contains(bone) && f(obj, "conform_target").is_null() && !in_centers {
                    // fitted: validate_package_data; fitted to a figure not in the package: its bones (rule 25)
                    errors.push(format!("{ipath}.source: {} is not a bone", text::repr_str(bone)));
                }
            }
            let op = s(inp, "op");
            let (own, other) = if op == "spline" { (["keys", "interpolation"], ["scalar", "addend"]) } else { (["scalar", "addend"], ["keys", "interpolation"]) };
            let d = inp.as_dict().expect("a record");
            if !own.iter().all(|k| d.contains(k)) || other.iter().any(|k| d.contains(k)) {
                errors.push(format!("{ipath}: {op} takes {} and {}, not {} or {}", own[0], own[1], other[0], other[1]));
            } else if own[0] == "keys" {
                let keys = list(inp, "keys");
                let x = |k: &Value| k.as_list().and_then(|l| l.first()).and_then(Value::num).unwrap_or(I0);
                if keys.is_empty() || keys.windows(2).any(|w| x(&w[1]) <= x(&w[0])) {
                    errors.push(format!("{ipath}.keys: needs at least one key, x increasing"));
                }
            }
        }
    }
    let mut deps: Option<Deps> = None;
    if errors.len() == before {
        match order_controls(&by_id) {
            Err(e) => errors.push(format!("{path}.controls: {e}")),
            Ok(ordered) => {
                let mut d: Deps = HashMap::new();
                for cid in ordered {
                    let c = ids[cid.as_str()];
                    let (mut slider, mut bone) = (f(c, "slider").truthy(), false);
                    for inp in list(c, "inputs") {
                        match f(inp, "source").get("control").and_then(Value::as_str) {
                            Some(sub) => {
                                let (s2, b2) = d.get(sub).copied().unwrap_or((false, false));
                                slider |= s2;
                                bone |= b2;
                            }
                            None => bone = true,
                        }
                    }
                    d.insert(cid, (slider, bone));
                }
                deps = Some(d);
            }
        }
    }
    let mut seen: HashSet<(&str, &str, &str)> = HashSet::new();
    for key_ in ["driven_channels", "offset_channels"] {
        for (i, d) in list(obj, key_).iter().enumerate() {
            let dpath = format!("{path}.{key_}[{i}]");
            let (bone, channel, axis) = (s(d, "bone"), s(d, "channel"), s(d, "axis"));
            if !seen.insert((bone, channel, axis)) {
                errors.push(format!("{dpath}: {bone} {channel} {axis} appears twice in driven_channels and offset_channels"));
            }
            if !bones.contains(bone) {
                errors.push(format!("{dpath}.bone: {} is not a bone", text::repr_str(bone)));
            }
            let ctl = s(d, "control");
            if !ids.contains_key(ctl) {
                errors.push(format!("{dpath}.control: {} is not a control", text::repr_str(ctl)));
            } else if key_ == "offset_channels" && deps.as_ref().is_some_and(|x| x[ctl].1) {
                errors.push(format!("{dpath}.control: an offset channel's control reads no bone"));
            }
        }
    }
    let mut seen: HashSet<Option<&str>> = HashSet::new();
    for (i, sc) in obj.get("scale_channels").and_then(Value::as_list).map_or(&[][..], Vec::as_slice).iter().enumerate() {
        let spath = format!("{path}.scale_channels[{i}]");
        let bone = f(sc, "bone").as_str();
        if !seen.insert(bone) {
            let who = bone.filter(|b| !b.is_empty()).unwrap_or("the figure");
            errors.push(format!("{spath}: {who} appears twice"));
        }
        if let Some(b) = bone
            && !bones.contains(b)
        {
            errors.push(format!("{spath}.bone: {} is not a bone", text::repr_str(b)));
        }
        let ctl = s(sc, "control");
        if !ids.contains_key(ctl) {
            errors.push(format!("{spath}.control: {} is not a control", text::repr_str(ctl)));
        } else if deps.as_ref().is_some_and(|x| x[ctl] != (true, false)) {
            errors.push(format!("{spath}.control: a scale channel's control reads a slider and no bone"));
        }
    }
    let mut seen: HashSet<(&str, &str, &str)> = HashSet::new();
    for (i, p) in list(obj, "driven_pivots").iter().enumerate() {
        let ppath = format!("{path}.driven_pivots[{i}]");
        let point = p.get("point").and_then(Value::as_str).unwrap_or("center");
        let (bone, axis) = (s(p, "bone"), s(p, "axis"));
        if !seen.insert((bone, axis, point)) {
            errors.push(format!("{ppath}: {bone} {axis} {point} appears twice"));
        }
        if !bones.contains(bone) {
            errors.push(format!("{ppath}.bone: {} is not a bone", text::repr_str(bone)));
        }
        let ctl = s(p, "control");
        if !ids.contains_key(ctl) {
            errors.push(format!("{ppath}.control: {} is not a control", text::repr_str(ctl)));
        } else if point == "end" && deps.as_ref().is_some_and(|x| !x[ctl].0) {
            errors.push(format!("{ppath}.control: a bone end's control reads a slider"));
        }
    }
    deps
}

pub fn validate_object(obj: &Value, strict: bool, path: &str) -> Result<Vec<String>> {
    let mut errors = Vec::new();
    check_record(obj, "Object", path, &mut errors, strict)?;
    if errors.is_empty() {
        object_rules(obj, path, &mut errors)?;
    }
    Ok(errors)
}

// ------------------------------------------------------------------ Manifest rules

fn inside(path: &str, folder: &str) -> bool {
    let p = path.replace('\\', "/").to_lowercase();
    let fo = folder.replace('\\', "/").trim_end_matches('/').to_lowercase();
    let Some(rest) = p.strip_prefix(&format!("{fo}/")) else { return false };
    !format!("/{rest}/").contains("/../")
}

/// Rules 21 and 33: the numbers of a Smoothing record.
fn smoothing_ranges(smooth: &Value, path: &str, errors: &mut Vec<String>) {
    let it = int(smooth, "iterations");
    if !(1..=100).contains(&it) {
        errors.push(format!("{path}.smoothing.iterations: expected 1 to 100"));
    }
    let ci = int(smooth, "collision_iterations");
    if !(0..=100).contains(&ci) || (f(smooth, "collide").truthy() && ci < 1) {
        errors.push(format!("{path}.smoothing.collision_iterations: expected 0 to 100, at least 1 when collide"));
    }
}

/// Rule 33, the part that needs only the object (the object it collides with: validate_package_data).
fn smoothing_rules(obj: &Value, smooth: &Value, path: &str, errors: &mut Vec<String>) {
    if int(f(obj, "mesh"), "vertex_count") == 0 || obj.get_some("shell").is_some() || obj.get_some("strands").is_some() {
        errors.push(format!("{path}.smoothing: belongs to an object with vertices that is not a shell or strands"));
    }
    smoothing_ranges(smooth, path, errors);
    let named = smooth.as_dict().is_some_and(|d| d.contains("collision_item"));
    let collides = f(smooth, "collide").truthy();
    if named && !collides {
        errors.push(format!("{path}.smoothing.collision_item: only with collide"));
    }
    let fitted = obj.get_some("conform_target").is_some() || obj.get_some("fitted_to").is_some();
    if collides && !named && !fitted {
        errors.push(format!("{path}.smoothing.collision_item: needed, the object is not fitted to a figure"));
    }
}

/// Rule 21: clothing has a projection and a saved path (inside content_dir) and names its figure, and may have
/// smoothing, face_groups and a content type; other assets have none of these fields.
fn clothing_rules(asset: &Value, path: &str, errors: &mut Vec<String>) {
    let d = asset.as_dict().expect("a record");
    let kind = s(asset, "type");
    if kind != "clothing" {
        let have = CLOTHING_FIELDS.iter().chain(&CLOTHING_OPTIONAL).find(|&&k| d.contains(k) && (k, kind) != ("saved_path", "prop"));
        if let Some(&k) = have {
            let others = if k == "saved_path" { " and prop" } else { "" };
            errors.push(format!("{path}: {k} is only for clothing{others} assets"));
        }
        return;
    }
    let missing: Vec<&str> = CLOTHING_FIELDS.iter().copied().filter(|k| !d.contains(k)).collect();
    if !missing.is_empty() {
        errors.push(format!("{path}: a clothing asset needs {}", missing.join(", ")));
        return;
    }
    if f(asset, "target_geometry_url").is_null() || !f(asset, "value").is_null() {
        errors.push(format!("{path}: a clothing asset has a target_geometry_url and value null"));
    }
    if !name_ok(s(asset, "name")) {
        errors.push(format!("{path}.name: a clothing name uses letters, digits and '_' only"));
    }
    if !s(asset, "path").to_lowercase().ends_with(".duf") {
        errors.push(format!("{path}.path: clothing is a .duf file"));
    }
    if let Some(saved) = f(asset, "saved_path").as_str()
        && (!saved.to_lowercase().ends_with(".duf") || !inside(saved, s(asset, "content_dir")))
    {
        errors.push(format!("{path}.saved_path: expected a .duf file inside content_dir"));
    }
    if let Some(smooth) = asset.get_some("smoothing") {
        smoothing_ranges(smooth, path, errors);
        if smooth.as_dict().is_some_and(|d| d.contains("collision_item")) {
            errors.push(format!("{path}.smoothing.collision_item: only an object of a daz_to_blender package has one"));
        }
    }
    if d.contains("content_type") && !content_type_ok(s(asset, "content_type")) {
        errors.push(format!(
            "{path}.content_type: expected {CONTENT_TYPE_ROOT} or a type under it, e.g. {CONTENT_TYPE_ROOT}/Shirt"
        ));
    }
}

/// Rule 38: a prop is a node in a .duf of the package, saved into a content directory too or not.
fn prop_rules(asset: &Value, path: &str, errors: &mut Vec<String>) {
    if s(asset, "type") != "prop" {
        return;
    }
    if !f(asset, "target_geometry_url").is_null() || !f(asset, "value").is_null() {
        errors.push(format!("{path}: a prop asset has target_geometry_url and value null"));
    }
    if !name_ok(s(asset, "name")) {
        errors.push(format!("{path}.name: a prop's name uses letters, digits and '_' only"));
    }
    if !s(asset, "path").to_lowercase().ends_with(".duf") {
        errors.push(format!("{path}.path: a prop is in a .duf file"));
    }
    let dir = s(asset, "content_dir");
    if !asset.as_dict().expect("a record").contains("saved_path") {
        errors.push(format!("{path}: a prop asset needs saved_path"));
    } else if let Some(saved) = f(asset, "saved_path").as_str() {
        if !saved.to_lowercase().ends_with(".duf") || !inside(saved, dir) {
            errors.push(format!("{path}.saved_path: expected a .duf file inside content_dir"));
        }
    } else if !dir.is_empty() {
        errors.push(format!("{path}.content_dir: empty for a prop that is not saved"));
    }
}

/// Rule 28: only a pose asset has `shown`, and only an animated one `in_world`; the keys of `shown` are channel URLs, each
/// with one value or one per frame.
fn shown_rule(asset: &Value, path: &str, timeline: Option<&Value>, errors: &mut Vec<String>) {
    if asset.get_some("in_world").is_some() && (s(asset, "type") != "pose" || timeline.is_none()) {
        errors.push(format!("{path}: in_world is only for animated poses"));
    }
    let Some(shown) = asset.get_some("shown") else { return };
    if s(asset, "type") != "pose" {
        errors.push(format!("{path}: shown is only for pose assets"));
        return;
    }
    let mut counts = vec![1i64];
    if let Some(t) = timeline {
        counts.push(int(t, "frame_count"));
    }
    for (url, values) in shown.as_dict().expect("a map").iter() {
        if !shown_url_ok(url) {
            errors.push(format!("{path}.shown: {} is not a bone's or the figure's channel URL", text::repr_str(url)));
        } else if !counts.contains(&(values.len() as i64)) {
            let want: Vec<String> = counts.iter().map(i64::to_string).collect();
            errors.push(format!(
                "{path}.shown[{}]: expected {} values, got {}",
                text::repr_str(url),
                want.join(" or "),
                values.len()
            ));
        }
    }
}

/// Rules 20, 21, 32 and 38: a displacement map names its figure and material and has its range and level; other assets
/// have none of those fields. Clothing and props: see clothing_rules and prop_rules. A shape preset is a .duf with no geometry URL or value.
fn asset_rules(asset: &Value, path: &str, errors: &mut Vec<String>) {
    clothing_rules(asset, path, errors);
    prop_rules(asset, path, errors);
    let kind = s(asset, "type");
    if kind == "shape" {
        if !f(asset, "target_geometry_url").is_null() || !f(asset, "value").is_null() {
            errors.push(format!("{path}: a shape asset has target_geometry_url and value null"));
        }
        if !s(asset, "path").to_lowercase().ends_with(".duf") {
            errors.push(format!("{path}.path: a shape preset is a .duf file"));
        }
    }
    let d = asset.as_dict().expect("a record");
    let have: Vec<&str> = DISPLACEMENT_FIELDS.iter().copied().filter(|k| d.contains(k)).collect();
    if kind != "displacement" {
        if let Some(k) = have.first() {
            errors.push(format!("{path}: {k} is only for displacement assets"));
        }
        return;
    }
    let missing: Vec<&str> = DISPLACEMENT_FIELDS.iter().copied().filter(|k| !d.contains(k)).collect();
    if !missing.is_empty() {
        errors.push(format!("{path}: a displacement asset needs {}", missing.join(", ")));
        return;
    }
    if f(asset, "target_geometry_url").is_null() || !f(asset, "value").is_null() {
        errors.push(format!("{path}: a displacement asset has a target_geometry_url and value null"));
    }
    if !s(asset, "path").to_lowercase().ends_with(".png") {
        errors.push(format!("{path}.path: a displacement map is a .png file"));
    }
    if !(n(asset, "displacement_min") < n(asset, "displacement_max")) {
        errors.push(format!("{path}: displacement_min must be less than displacement_max"));
    }
    if !(1..=MAX_DETAIL_LEVEL).contains(&int(asset, "detail_level")) {
        errors.push(format!("{path}.detail_level: expected 1 to {MAX_DETAIL_LEVEL}"));
    }
}

fn bad_id(id: &str) -> bool {
    !id_ok(id) || id == "." || id == ".."
}

/// Table checks plus rules 1-3, 20, 21, 24, 28, 32, 38, the timeline's part of 22 and 30 but the parent's bones, which
/// need only the manifest.
pub fn validate_manifest(manifest: &Value, strict: bool) -> Result<Vec<String>> {
    let mut errors = Vec::new();
    check_record(manifest, "Manifest", "", &mut errors, strict)?;
    if !errors.is_empty() {
        return Ok(errors);
    }
    let version = s(manifest, "format_version");
    if !is_compatible(Some(version), FORMAT_VERSION) {
        errors.push(format!("format_version: {} is not readable by {FORMAT_VERSION}", text::repr_str(version)));
    }
    if !created_ok(s(manifest, "created")) {
        errors.push("created: expected UTC ISO 8601 time ending in Z".into());
    }
    let to_blender = s(manifest, "direction") == "daz_to_blender";
    let truthy = |k: &str| manifest.get(k).is_some_and(Value::truthy);
    if to_blender {
        if !(f(manifest, "objects").truthy() || truthy("cameras") || truthy("lights") || truthy("environment")) {
            errors.push("objects: daz_to_blender needs at least one object, camera, light or an environment".into());
        }
        if f(manifest, "assets").truthy() {
            errors.push("assets: must be empty for daz_to_blender".into());
        }
    } else if !f(manifest, "assets").truthy() && !truthy("cameras") {
        errors.push("assets: blender_to_daz needs at least one asset or camera".into());
    }
    let timeline = manifest.get_some("timeline");
    if let Some(t) = timeline {
        // rule 22, the timeline itself
        if !(n(t, "fps") > I0) {
            errors.push("timeline.fps: must be positive".into());
        }
        if int(t, "frame_count") < 1 {
            errors.push("timeline.frame_count: must be at least 1".into());
        }
        if !to_blender && int(t, "start_frame") < 0 {
            errors.push("timeline.start_frame: Daz Studio's timeline starts at frame 0".into());
        }
    }
    if let Some(dirs) = manifest.get("content_dirs").and_then(Value::as_list) {
        // rule 24
        if !to_blender {
            errors.push("content_dirs: only a daz_to_blender package lists Daz Studio's content directories".into());
        }
        for (i, d) in dirs.iter().enumerate() {
            let ds = d.as_str().unwrap_or("");
            if !absolute(ds) || ds.contains('\\') {
                errors.push(format!("content_dirs[{i}]: expected an absolute path using '/', got {}", d.repr()));
            } else if dirs[..i].iter().any(|e| e.as_str() == Some(ds)) {
                errors.push(format!("content_dirs[{i}]: {} is listed twice", d.repr()));
            }
        }
    }
    for (i, asset) in list(manifest, "assets").iter().enumerate() {
        let path = format!("assets[{i}]");
        asset_rules(asset, &path, &mut errors);
        shown_rule(asset, &path, timeline, &mut errors);
    }
    let mut props: Vec<(&str, &str)> = Vec::new();
    for asset in list(manifest, "assets").iter().filter(|a| s(a, "type") == "prop") {
        let one = (s(asset, "path"), s(asset, "name"));
        if props.contains(&one) {
            errors.push(format!("assets: two props of {} are named {}", one.0, one.1));
        }
        props.push(one);
    }
    let mut ids: Vec<&str> = Vec::new();
    for (i, entry) in list(manifest, "objects").iter().enumerate() {
        let oid = s(entry, "id");
        if bad_id(oid) {
            errors.push(format!("objects[{i}].id: {} may use only letters, digits, '_', '-', '.'", text::repr_str(oid)));
        }
        if ids.contains(&oid) {
            errors.push(format!("objects[{i}].id: duplicate id {}", text::repr_str(oid)));
        }
        ids.push(oid);
        if s(entry, "file") != format!("objects/{oid}.json") {
            errors.push(format!("objects[{i}].file: must be 'objects/{oid}.json'"));
        }
    }
    let ids: HashSet<&str> = ids.into_iter().collect();
    camera_rules(manifest, &ids, timeline, &mut errors);
    light_rules(manifest, &ids, &mut errors);
    group_rules(manifest, &ids, &mut errors);
    Ok(errors)
}

/// Rule 30 but the parent's bones (validate_package_data).
fn camera_rules(manifest: &Value, object_ids: &HashSet<&str>, timeline: Option<&Value>, errors: &mut Vec<String>) {
    let Some(cameras) = manifest.get("cameras").and_then(Value::as_list) else { return };
    let to_daz = s(manifest, "direction") == "blender_to_daz";
    let mut seen: HashSet<&str> = HashSet::new();
    for (i, cam) in cameras.iter().enumerate() {
        let path = format!("cameras[{i}]");
        let cid = s(cam, "id");
        if bad_id(cid) {
            errors.push(format!("{path}.id: {} may use only letters, digits, '_', '-', '.'", text::repr_str(cid)));
        }
        if seen.contains(cid) || object_ids.contains(cid) {
            errors.push(format!("{path}.id: duplicate id {}", text::repr_str(cid)));
        }
        seen.insert(cid);
        if s(cam, "name").is_empty() {
            errors.push(format!("{path}.name: must not be empty"));
        }
        let parent = f(cam, "parent").as_str();
        if to_daz && parent.is_some() {
            errors.push(format!("{path}.parent: a blender_to_daz camera has none (its world_matrix places it)"));
        } else if let Some(p) = parent
            && !object_ids.contains(p)
        {
            errors.push(format!("{path}.parent: {} is not an object in the package", text::repr_str(p)));
        }
        if cam.get_some("parent_bone").is_some() && parent.is_none() {
            errors.push(format!("{path}.parent_bone: needs a parent"));
        }
        for key in ["focal_length", "frame_width", "focal_distance", "f_stop"] {
            if !(n(cam, key) > I0) {
                errors.push(format!("{path}.{key}: must be positive"));
            }
        }
        let size = list(cam, "render_size");
        if size.len() != 2 || size.iter().any(|v| v.num().is_some_and(|x| x < Num::Int(1))) {
            errors.push(format!("{path}.render_size: expected two integers of at least 1"));
        }
        if int(cam, "aperture_blades") < 0 {
            errors.push(format!("{path}.aperture_blades: must not be negative"));
        }
        let Some(anim) = cam.get_some("animation") else { continue };
        let Some(t) = timeline else {
            errors.push(format!("{path}.animation: the manifest has no timeline"));
            continue;
        };
        let frames = int(t, "frame_count");
        for key in ["world_matrices", "focal_length", "focal_distance", "f_stop"] {
            let len = f(anim, key).len() as i64;
            if len != 1 && len != frames {
                errors.push(format!("{path}.animation.{key}: {len} entries for {frames} frames"));
            }
        }
        for key in ["focal_length", "focal_distance", "f_stop"] {
            if list(anim, key).iter().any(|v| !(v.num().unwrap_or(I0) > I0)) {
                errors.push(format!("{path}.animation.{key}: values must be positive"));
            }
        }
    }
    if cameras.iter().filter(|c| f(c, "active").truthy()).count() > 1 {
        errors.push("cameras: more than one is active".into());
    }
}

/// Rule 37 but the parent's bones (validate_package_data).
fn group_rules(manifest: &Value, object_ids: &HashSet<&str>, errors: &mut Vec<String>) {
    let of = |key: &str| {
        manifest.get(key).filter(|v| v.truthy()).and_then(Value::as_list).map_or(&[][..], Vec::as_slice)
    };
    let (groups, instances) = (of("groups"), of("instances"));
    if groups.is_empty() && instances.is_empty() {
        return;
    }
    if s(manifest, "direction") != "daz_to_blender" {
        errors.push("groups, instances: only a daz_to_blender package carries them".into());
    }
    let mut ids = object_ids.clone();
    ids.extend(["cameras", "lights"].iter().flat_map(|key| of(key)).map(|rec| s(rec, "id")));
    for (key, rec, i) in groups.iter().enumerate().map(|(i, r)| ("groups", r, i))
        .chain(instances.iter().enumerate().map(|(i, r)| ("instances", r, i)))
    {
        let id = s(rec, "id");
        if bad_id(id) {
            errors.push(format!("{key}[{i}].id: {} may use only letters, digits, '_', '-', '.'", text::repr_str(id)));
        }
        if !ids.insert(id) {
            errors.push(format!("{key}[{i}].id: duplicate id {}", text::repr_str(id)));
        }
    }
    let mut holder: HashMap<&str, &str> = HashMap::new(); // member -> its group
    for (i, group) in groups.iter().enumerate() {
        for (k, member) in list(group, "members").iter().enumerate() {
            let path = format!("groups[{i}].members[{k}]");
            let Some(m) = member.as_str() else { continue };
            if !ids.contains(m) {
                errors.push(format!("{path}: {} is not in the package", text::repr_str(m)));
            } else if holder.insert(m, s(group, "id")).is_some() {
                errors.push(format!("{path}: {} is in a group already", text::repr_str(m)));
            }
        }
    }
    for (i, group) in groups.iter().enumerate() {
        let (mut at, mut steps) = (s(group, "id"), 0);
        while let Some(up) = holder.get(at).filter(|_| steps <= groups.len()) {
            (at, steps) = (up, steps + 1);
        }
        if steps > groups.len() {
            errors.push(format!("groups[{i}]: {} is inside itself", text::repr_str(s(group, "id"))));
        }
    }
    let group_ids: HashSet<&str> = groups.iter().map(|g| s(g, "id")).collect();
    for (i, instance) in instances.iter().enumerate() {
        let path = format!("instances[{i}]");
        let parent = f(instance, "parent").as_str();
        if let Some(p) = parent
            && !object_ids.contains(p)
        {
            errors.push(format!("{path}.parent: {} is not an object in the package", text::repr_str(p)));
        }
        if instance.get_some("parent_bone").is_some() && parent.is_none() {
            errors.push(format!("{path}.parent_bone: needs a parent"));
        }
        let target = s(instance, "target");
        if !object_ids.contains(target) && !group_ids.contains(target) {
            errors.push(format!("{path}.target: {} is not an object or group in the package", text::repr_str(target)));
        }
    }
}

/// Rule 31 but the parent's bones (validate_package_data).
fn light_rules(manifest: &Value, object_ids: &HashSet<&str>, errors: &mut Vec<String>) {
    let lights = manifest.get("lights").filter(|v| v.truthy()).and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
    for key in ["lights", "environment", "tone_mapping"] {
        if manifest.get(key).is_some_and(Value::truthy) && s(manifest, "direction") != "daz_to_blender" {
            errors.push(format!("{key}: only a daz_to_blender package carries it"));
        }
    }
    let mut taken: HashSet<&str> = object_ids.clone();
    for cam in manifest.get("cameras").and_then(Value::as_list).map_or(&[][..], Vec::as_slice) {
        taken.insert(s(cam, "id"));
    }
    let mut seen: HashSet<&str> = HashSet::new();
    let zero = I0;
    for (i, light) in lights.iter().enumerate() {
        let path = format!("lights[{i}]");
        let lid = s(light, "id");
        if bad_id(lid) {
            errors.push(format!("{path}.id: {} may use only letters, digits, '_', '-', '.'", text::repr_str(lid)));
        }
        if seen.contains(lid) || taken.contains(lid) {
            errors.push(format!("{path}.id: duplicate id {}", text::repr_str(lid)));
        }
        seen.insert(lid);
        let parent = f(light, "parent").as_str();
        if let Some(p) = parent
            && !object_ids.contains(p)
        {
            errors.push(format!("{path}.parent: {} is not an object in the package", text::repr_str(p)));
        }
        if light.get_some("parent_bone").is_some() && parent.is_none() {
            errors.push(format!("{path}.parent_bone: needs a parent"));
        }
        for key in ["intensity", "intensity_scale", "flux", "width", "height"] {
            if n(light, key) < zero {
                errors.push(format!("{path}.{key}: must not be negative"));
            }
        }
        if !(n(light, "temperature") > zero) {
            errors.push(format!("{path}.temperature: must be positive"));
        }
        if list(light, "color").iter().any(|c| c.num().is_some_and(|x| x < zero)) {
            errors.push(format!("{path}.color: channels must not be negative"));
        }
        let spot = ["spread_angle", "beam_exponent"];
        if s(light, "kind") == "spot" {
            for key in spot {
                if light.get_some(key).is_none() {
                    errors.push(format!("{path}.{key}: a spot light needs it"));
                }
            }
            if let Some(a) = light.get_some("spread_angle").and_then(Value::num)
                && !(a >= zero && a <= Num::Int(180))
            {
                errors.push(format!("{path}.spread_angle: expected 0-180 degrees"));
            }
        } else if spot.iter().any(|k| light.get_some(k).is_some()) {
            errors.push(format!("{path}: spread_angle and beam_exponent are for spot lights"));
        }
        if let Some(problem) = image_path_problem(light.get("ies").and_then(Value::as_str)) {
            errors.push(format!("{path}.ies: {problem}"));
        }
    }
    if let Some(env) = manifest.get("environment").filter(|v| v.truthy()) {
        if let Some(problem) = image_path_problem(f(env, "map").as_str()) {
            errors.push(format!("environment.map: {problem}"));
        }
        if n(env, "intensity") < zero || list(env, "tint").iter().any(|c| c.num().is_some_and(|x| x < zero)) {
            errors.push("environment: intensity and tint must not be negative".into());
        }
        let sky = f(env, "sun_sky");
        let (lat, lon) = (n(sky, "latitude"), n(sky, "longitude"));
        if !(Num::Int(-90) <= lat && lat <= Num::Int(90)) || !(Num::Int(-180) <= lon && lon <= Num::Int(180)) {
            errors.push("environment.sun_sky: latitude must be within -90..90, longitude -180..180".into());
        }
        let time = n(sky, "time");
        let disk = sky.get("sun_disk_intensity").and_then(Value::num).unwrap_or(Num::Float(1.0));
        if !(zero <= time && time < Num::Int(86400))
            || int(sky, "day") < 0
            || n(sky, "multiplier") < zero
            || n(sky, "haze") < zero
            || disk < zero
        {
            errors.push(
                "environment.sun_sky: time must be within 0..86399 seconds; day, multiplier, haze and sun_disk_intensity not negative".into(),
            );
        }
    }
    if let Some(tm) = manifest.get("tone_mapping").filter(|v| v.truthy()) {
        for key in ["shutter_speed", "f_stop", "cm2_factor", "gamma"] {
            if !(n(tm, key) > zero) {
                errors.push(format!("tone_mapping.{key}: must be positive"));
            }
        }
        if n(tm, "film_iso") < zero {
            errors.push("tone_mapping.film_iso: must not be negative".into());
        }
    }
}

/// Validate a manifest and its Object records (id -> Object). Returns the error strings.
pub fn validate_package_data(manifest: &Value, objects: &Dict, strict: bool) -> Result<Vec<String>> {
    let mut errors = validate_manifest(manifest, strict)?;
    if !errors.is_empty() {
        return Ok(errors);
    }
    let entries = list(manifest, "objects");
    let mut types: HashMap<&str, &str> = HashMap::new();
    for e in entries {
        types.insert(s(e, "id"), s(e, "type"));
    }
    let mut valid: HashSet<&str> = HashSet::new();
    for (i, entry) in entries.iter().enumerate() {
        let oid = s(entry, "id");
        let Some(obj) = objects.get(oid) else {
            errors.push(format!("objects[{i}]: file {} is missing", s(entry, "file")));
            continue;
        };
        let path = format!("objects/{oid}");
        let obj_errors = validate_object(obj, strict, &path)?;
        let failed = !obj_errors.is_empty();
        errors.extend(obj_errors);
        if failed {
            continue;
        }
        valid.insert(oid);
        if s(obj, "id") != oid || s(obj, "type") != s(entry, "type") {
            errors.push(format!("{path}: id/type differ from the manifest entry"));
        }
        for key in ["parent", "conform_target"] {
            let Some(r) = f(obj, key).as_str() else { continue };
            if r == oid {
                errors.push(format!("{path}.{key}: an object cannot refer to itself"));
            } else if !types.contains_key(r) {
                errors.push(format!("{path}.{key}: {} is not an object in the package", text::repr_str(r)));
            } else if key == "conform_target" && types[r] != "figure" {
                errors.push(format!("{path}.conform_target: {} is not a figure", text::repr_str(r)));
            }
        }
        if obj.get_some("parent_bone").is_some() && obj.get_some("parent").is_none() {
            errors.push(format!("{path}.parent_bone: needs a parent"));
        }
        // rule 33, the object it collides with
        if let Some(r) = obj.get_some("smoothing").and_then(|v| v.get_some("collision_item")).and_then(Value::as_str) {
            let vertices = objects.get(r).and_then(|o| o.get("mesh")).and_then(|m| m.get("vertex_count"));
            if r == oid {
                errors.push(format!("{path}.smoothing.collision_item: an object cannot refer to itself"));
            } else if !types.contains_key(r) || vertices.is_none_or(|n| !n.truthy()) {
                errors.push(format!(
                    "{path}.smoothing.collision_item: {} is not an object with vertices in the package",
                    text::repr_str(r)
                ));
            }
        }
    }
    // rules 30, 31, 34 and 37, the parent's bones
    let mut hung: Vec<(String, &Value)> = entries.iter().map(|e| s(e, "id")).filter(|oid| valid.contains(oid))
        .map(|oid| (format!("objects/{oid}"), objects.get(oid).expect("valid"))).collect();
    for key in ["cameras", "lights", "instances"] {
        let recs = manifest.get(key).filter(|v| v.truthy()).and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
        hung.extend(recs.iter().enumerate().map(|(i, rec)| (format!("{key}[{i}]"), rec)));
    }
    for (path, rec) in hung {
        let (Some(bone), Some(parent)) = (rec.get("parent_bone").and_then(Value::as_str), f(rec, "parent").as_str())
        else {
            continue;
        };
        if !valid.contains(parent) {
            continue;
        }
        if types[parent] != "figure" {
            errors.push(format!("{path}.parent_bone: {} is not a figure", text::repr_str(parent)));
        } else if !names_of(list(objects.get(parent).expect("valid"), "skeleton"), "name").contains(&bone) {
            errors.push(format!(
                "{path}.parent_bone: {} is not a bone of {}",
                text::repr_str(bone),
                text::repr_str(parent)
            ));
        }
    }
    let obj_of = |oid: &str| objects.get(oid).expect("a valid object");
    let updates = valid.iter().filter(|oid| obj_of(oid).get_some("update").is_some()).count();
    if updates > 0 && ["groups", "instances"].iter().any(|key| manifest.get(key).is_some_and(Value::truthy)) {
        errors.push("groups, instances: a package with an update holds none".into()); // rule 37
    }
    if 0 < updates && updates < valid.len() {
        // rule 26, all or none
        errors.push(format!(
            "objects: {updates} of {} objects are updates; a package with an update holds updates only",
            valid.len()
        ));
    }
    for key in ["cameras", "lights", "environment", "tone_mapping"] {
        // rule 26, updates only
        if updates > 0 && manifest.get(key).is_some_and(Value::truthy) {
            errors.push(format!("{key}: a package with updates holds no {}", key.replace('_', " ")));
        }
    }
    let mut kinds: Vec<&str> = valid.iter().filter_map(|oid| obj_of(oid).get_some("update").and_then(Value::as_str)).collect();
    kinds.sort_unstable();
    kinds.dedup();
    if kinds.len() > 1 {
        // rule 26, one kind
        errors.push(format!("objects: updates of kinds {}; a package holds one kind", kinds.join(", ")));
    }
    for entry in entries {
        // rule 13, followers
        let eid = s(entry, "id");
        let obj = objects.get(eid);
        let target_id = obj.and_then(|o| o.get("conform_target")).filter(|v| v.truthy());
        let target = target_id.and_then(Value::as_str).and_then(|t| objects.get(t));
        let (Some(obj), Some(target)) = (obj, target) else { continue };
        let Some(tmorphs) = target.get("morphs").and_then(Value::as_list) else { continue };
        if !target.as_dict().is_some() {
            continue;
        }
        let mut str_names: HashSet<&str> = HashSet::new();
        let mut other_names: Vec<&Value> = Vec::new();
        for m in tmorphs.iter().filter(|m| m.as_dict().is_some()) {
            match m.get("name") {
                Some(Value::Str(x)) => {
                    str_names.insert(x);
                }
                Some(v) => other_names.push(v),
                None => other_names.push(&NULL),
            }
        }
        let has = |name: Option<&Value>| match name.unwrap_or(&NULL) {
            Value::Str(x) => str_names.contains(x.as_str()),
            v => other_names.iter().any(|o| o.py_eq(v)),
        };
        let morphs = obj.get("morphs").filter(|v| v.truthy()).and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
        for (j, morph) in morphs.iter().enumerate() {
            if morph.as_dict().is_some()
                && matches!(morph.get("kind").and_then(Value::as_str), Some("corrective" | "expression"))
                && morph.get_some("control").is_none()
                && !has(morph.get("name"))
            {
                errors.push(format!(
                    "objects/{eid}.morphs[{j}].control: none, and {} has no morph {} to follow",
                    obj.get("conform_target").unwrap_or(&NULL).repr(),
                    morph.get("name").unwrap_or(&NULL).repr()
                ));
            }
        }
    }
    let mut sorted_valid: Vec<&str> = valid.iter().copied().collect();
    sorted_valid.sort_unstable();
    for &oid in &sorted_valid {
        // rule 12, a fitted object's bone sources: its bones or its targets'
        let obj = obj_of(oid);
        if s(obj, "type") != "figure" || f(obj, "conform_target").is_null() {
            continue;
        }
        let mut bones: HashSet<&str> = HashSet::new();
        let mut seen: Vec<&Value> = Vec::new();
        let start = Value::str(oid);
        let mut r: &Value = &start;
        while let Some(o @ Value::Dict(_)) = r.as_str().and_then(|x| objects.get(x)) {
            for b in o.get("skeleton").filter(|v| v.truthy()).and_then(Value::as_list).map_or(&[][..], Vec::as_slice) {
                if let Some(name) = b.get("name").and_then(Value::as_str) {
                    bones.insert(name);
                }
            }
            seen.push(r);
            r = o.get("conform_target").unwrap_or(&NULL);
            if seen.iter().any(|x| x.py_eq(r)) || (r.as_str() == Some(oid)) {
                break;
            }
        }
        for (i, c) in list(obj, "controls").iter().enumerate() {
            for (j, inp) in list(c, "inputs").iter().enumerate() {
                if let Some(name) = f(inp, "source").get("bone").and_then(Value::as_str)
                    && !bones.contains(name)
                {
                    errors.push(format!(
                        "objects/{oid}.controls[{i}].inputs[{j}].source: {} is not a bone of the object or of the figures it is fitted to",
                        text::repr_str(name)
                    ));
                }
            }
        }
    }
    let to_blender = s(manifest, "direction") == "daz_to_blender";
    let timeline = manifest.get_some("timeline");
    for &oid in &sorted_valid {
        // rule 16, the target side
        let obj = obj_of(oid);
        let path = format!("objects/{oid}");
        if obj.get_some("graft").is_some()
            && let Some(t) = f(obj, "conform_target").as_str()
            && valid.contains(t)
        {
            graft_target_rules(obj, obj_of(t), &path, &mut errors);
        }
        if let Some(shell) = obj.get_some("shell") {
            // rule 17, the target side
            let r = s(shell, "target");
            if objects.contains(r) && !valid.contains(r) {
                continue;
            }
            shell_target_rules(obj, objects, &path, &mut errors);
        }
        if let Some(surface) = obj.get_some("strands").and_then(|st| st.get_some("surface")) {
            // rule 18, the surface side
            let sid = surface.as_str().unwrap_or("");
            if !objects.contains(sid) {
                errors.push(format!("{path}.strands.surface: {} is not an object in the package", surface.repr()));
            } else if valid.contains(sid) && !f(f(obj_of(sid), "mesh"), "faces").truthy() {
                errors.push(format!("{path}.strands.surface: {} has no faces", surface.repr()));
            }
        }
        if obj.get_some("fitted_to").is_some() && !to_blender {
            // rule 25, the direction
            errors.push(format!("{path}.fitted_to: only a daz_to_blender package carries it"));
        }
        if obj.get_some("update").is_some() && !to_blender {
            // rule 26, the direction
            errors.push(format!("{path}.update: only a daz_to_blender package carries updates"));
        }
        if let Some(cache) = obj.get_some("cache") {
            // rule 23, the timeline
            if !to_blender {
                errors.push(format!("{path}.cache: only a daz_to_blender package carries vertex caches"));
            } else if let Some(t) = timeline {
                if int(cache, "frame_count") != int(t, "frame_count") {
                    errors.push(format!(
                        "{path}.cache.frame_count: {} for {} frames",
                        int(cache, "frame_count"),
                        int(t, "frame_count")
                    ));
                }
            } else {
                errors.push(format!("{path}.cache: the manifest has no timeline"));
            }
        }
        if let Some(anim) = obj.get_some("animation") {
            // rule 22, the frame counts
            let Some(t) = timeline else {
                errors.push(format!("{path}.animation: the manifest has no timeline"));
                continue;
            };
            let frames = int(t, "frame_count");
            let wm = f(anim, "world_matrices").len() as i64;
            if wm != 1 && wm != frames {
                errors.push(format!("{path}.animation.world_matrices: {wm} entries for {frames} frames"));
            }
            for (i, ch) in list(anim, "channels").iter().enumerate() {
                let nvals = f(ch, "values").len() as i64;
                if nvals != 1 && nvals != frames {
                    errors.push(format!("{path}.animation.channels[{i}].values: {nvals} entries for {frames} frames"));
                }
            }
        }
    }
    Ok(errors)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn patterns_match_as_pythons_re() {
        assert!(id_ok("Cube_1.a-b") && id_ok("x\n") && !id_ok("x\n\n") && !id_ok("") && !id_ok("a/b"));
        assert!(absolute("C:/x") && absolute("/x") && !absolute("C:\\x") && !absolute("x/y"));
        assert!(created_ok("2026-12-04T10:00:00Z") && created_ok("2026-12-04T10:00:00.592Z"));
        assert!(created_ok("2026-12-04T10:00:00Z\n") && !created_ok("2026-12-04 10:00") && !created_ok("2026-12-04T10:00:00.Z"));
        assert!(created_ok("٢٠٢٦-12-04T10:00:00Z"));
        assert!(content_type_ok("Follower/Wardrobe") && content_type_ok("Follower/Wardrobe/Shirt/Long sleeve-2"));
        assert!(!content_type_ok("Follower/Wardrobe/") && !content_type_ok("Follower/Wardrobe/ x"));
        assert!(shown_url_ok("name://@selection/l_upperarm:?rotation/x/value"));
        assert!(shown_url_ok("name://@selection:?scale/general/value") && !shown_url_ok("name://@selection/:?scale/x/value"));
        assert!(!shown_url_ok("name://@selection:?scale/w/value"));
    }

    #[test]
    fn versions() {
        assert!(is_compatible(Some(FORMAT_VERSION), FORMAT_VERSION));
        for bad in ["0.1", "0.9", "0.10", "0.11", "0.13", "1.12", "0", "0.12.0", "x.y"] {
            assert!(!is_compatible(Some(bad), FORMAT_VERSION), "{bad}");
        }
        assert!(!is_compatible(None, FORMAT_VERSION));
        assert!(is_compatible(Some("0.012"), FORMAT_VERSION));
        assert!(is_compatible(Some("1.5"), "1.2"));
    }

    #[test]
    fn records_and_images() {
        let mut errors = Vec::new();
        let v = crate::json::loads(r#"{"offset": 1, "count": "x", "extra": 0}"#, &|n| n.into()).unwrap();
        check_record(&v, "Block", "b", &mut errors, true).unwrap();
        assert_eq!(errors, ["b.count: expected integer", "b.extra: unknown field"]);
        assert_eq!(image_path_problem(Some("textures/a.png")), None);
        assert_eq!(image_path_problem(Some("C:/x.png")), None);
        assert_eq!(image_path_problem(Some("a.png")).unwrap(), "a relative path must stay inside the package's textures/ folder");
        assert_eq!(image_path_problem(Some("textures\\a.png")).unwrap(), "must be non-empty and use '/'");
        assert!(record("Object").is_some() && record("Nope").is_none());
        assert!(RECORDS.iter().all(|(_, fields)| fields.iter().all(|f| {
            let base = f.type_.trim_end_matches("|null");
            let inner = base.trim_start_matches("array<").trim_start_matches("map<").trim_end_matches('>');
            let inner = inner.trim_start_matches("array<").trim_end_matches('>').trim_end_matches("|null");
            record(inner).is_some() || BASE_TYPES.contains(&inner)
        })));
    }
}
