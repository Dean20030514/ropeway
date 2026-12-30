// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Write DSON assets Daz Studio loads: `.dsf` morph assets and `.duf` pose presets (was src/dbb_format/dson.py, plan
//! item 29.3).
//!
//! Field shapes follow spec/FORMAT.md "DSON assets written by Blender to Daz", taken from Genesis 9 morphs and pose
//! presets that Daz Studio ships and loads. Paths are made as Python's `os.path` made them (ntpath on Windows,
//! posixpath elsewhere).
//!
//! Differences (known limitations): `write_dson(..., compress=true)` writes a gzip stream another deflate encoder
//! made, so its bytes differ from Python's `gzip.compress` (the header and what it decompresses to are the same);
//! `normcase` lowercases with Rust's rules where Windows' `LCMapStringEx` may differ for a few characters.

use crate::axes;
use crate::json;
use crate::num::{self, Float, Int, Num};
use crate::package::{nt_normpath, nt_splitroot, posix_normpath, utc_now};
use crate::record::{compared, field, index, items, num_value, number};
use crate::rotation::{self, Order};
use crate::sha1;
use crate::text;
use crate::value::{Dict, Value};
use crate::{Error, Result, io_error, join_path};
use std::collections::{HashMap, HashSet};
use std::io::{Read, Write};

const DSF_FILE_VERSION: &str = "0.6.1.0";
pub const DUF_FILE_VERSION: &str = "0.6.0.0";
pub const DEFAULT_AUTHOR: &str = "DazBlenderBridge";
/// cm; smaller offsets are not written
pub const DELTA_THRESHOLD: f64 = 1e-5;
/// degrees, cm or scale units: a series closer than this to its first value is one key
const CONSTANT_TOLERANCE: f64 = 1e-7;
pub const POSE_CHANNELS: [(&str, [&str; 3]); 3] =
    [("rotation", ["x", "y", "z"]), ("translation", ["x", "y", "z"]), ("scale", ["x", "y", "z"])];

/// Iray Uber channels a prop's materials set: id -> (type, label, min, max). Ids and labels as in material files Daz
/// Studio saves; "diffuse" (Base Color) is a top-level material key, the rest go into `studio_material_channels`.
pub const UBER_CHANNELS: [(&str, (&str, &str, f64, f64)); 7] = [
    ("diffuse", ("float_color", "Base Color", 0.0, 1.0)),
    ("Metallic Weight", ("float", "Metallicity", 0.0, 1.0)),
    ("Glossy Layered Weight", ("float", "Glossy Layered Weight", 0.0, 1.0)),
    ("Glossy Reflectivity", ("float", "Glossy Reflectivity", 0.0, 1.0)),
    ("Glossy Roughness", ("float", "Glossy Roughness", 0.0, 1.0)),
    ("Normal Map", ("float", "Normal Map", 0.0, 2.0)),
    ("Cutout Opacity", ("float", "Cutout Opacity", 0.0, 1.0)),
];
pub const UBER_TYPE: [(&str, &str); 2] = [("type", "studio/material/uber_iray"), ("version", "1.1.0.0")];

fn dson_error(m: impl Into<String>) -> Error {
    Error::Dson(m.into())
}

fn dict(pairs: Vec<(&str, Value)>) -> Value {
    Value::Dict(Dict(pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect()))
}

fn s(x: impl Into<String>) -> Value {
    Value::Str(x.into())
}

/// `str(v)` of a str, TypeError for another type where Python concatenated it to a str
fn text_of(v: &Value) -> Result<&str> {
    v.as_str()
        .ok_or_else(|| Error::Type(format!("can only concatenate str (not \"{}\") to str", v.type_name())))
}

// ------------------------------------------------------------------ URLs

/// URL-encode a DSON path or fragment the way Daz Studio writes them (`Daz 3D` -> `Daz%203D`):
/// `urllib.parse.quote(path, safe="/-._~")`.
pub fn quote(path: &str) -> String {
    let mut out = String::with_capacity(path.len());
    for &b in path.as_bytes() {
        if b.is_ascii_alphanumeric() || b"_.-~/".contains(&b) {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

/// `urllib.parse.unquote_to_bytes` of an ASCII run
fn unquote_bytes(run: &[u8]) -> Vec<u8> {
    let mut bits = run.split(|&b| b == b'%');
    let mut out = bits.next().unwrap_or_default().to_vec();
    for item in bits {
        let hex = item.get(..2).and_then(|h| std::str::from_utf8(h).ok()).filter(|h| h.bytes().all(|c| c.is_ascii_hexdigit()));
        match hex.and_then(|h| u8::from_str_radix(h, 16).ok()) {
            Some(b) => {
                out.push(b);
                out.extend_from_slice(&item[2..]);
            }
            None => {
                out.push(b'%');
                out.extend_from_slice(item);
            }
        }
    }
    out
}

/// `urllib.parse.unquote(url)`: %XX in each ASCII run decoded and read as UTF-8 (bad bytes replaced), other characters
/// kept
pub fn unquote(url: &str) -> String {
    if !url.contains('%') {
        return url.to_string();
    }
    let b = url.as_bytes();
    let mut out = String::with_capacity(url.len());
    let mut i = 0;
    while i < b.len() {
        let ascii = b[i] < 0x80;
        let mut j = i;
        while j < b.len() && (b[j] < 0x80) == ascii {
            j += 1;
        }
        if ascii {
            out.push_str(&String::from_utf8_lossy(&unquote_bytes(&b[i..j])));
        } else {
            out.push_str(&url[i..j]);
        }
        i = j;
    }
    out
}

/// '/data/a%20b/x.dsf#id' -> ('/data/a b/x.dsf', 'id') with both parts decoded.
pub fn split_url(url: &str) -> (String, String) {
    let (path, fragment) = url.split_once('#').unwrap_or((url, ""));
    (unquote(path), unquote(fragment))
}

/// `re.match(pattern, s)` of the two patterns: `$` also matches before one final newline
fn matches_name(s: &str, folder: bool) -> bool {
    let s = s.strip_suffix('\n').unwrap_or(s);
    let mut chars = s.chars();
    let Some(first) = chars.next() else { return false };
    let base = |c: char| c.is_ascii_alphanumeric() || c == '_';
    base(first) && chars.all(|c| base(c) || (folder && matches!(c, ' ' | '.' | '-')))
}

fn check_name(name: &Value, what: &str) -> Result<()> {
    match name {
        Value::Str(n) if matches_name(n, false) => Ok(()),
        _ => Err(dson_error(format!("{what} {} may use only letters, digits and '_'", name.repr()))),
    }
}

fn check_folder(folder: &Value) -> Result<()> {
    match folder {
        Value::Str(f) if matches_name(f, true) && f.trim_matches(['.', ' ']) == f => Ok(()),
        _ => Err(dson_error(format!(
            "folder name {} may use only letters, digits, spaces, '_', '-', '.'",
            folder.repr()
        ))),
    }
}

// ------------------------------------------------------------------ os.path

/// `ntpath.isabs(p)` (Python 3.13: a drive with a root, or a UNC or device path)
fn nt_isabs(p: &str) -> bool {
    let head: Vec<char> = p.chars().take(3).map(|c| if c == '/' { '\\' } else { c }).collect();
    (head.get(1) == Some(&':') && head.get(2) == Some(&'\\')) || head.starts_with(&['\\', '\\'])
}

fn isabs(p: &str) -> bool {
    if cfg!(windows) { nt_isabs(p) } else { p.starts_with('/') }
}

fn cwd() -> Result<String> {
    std::env::current_dir().map(|d| d.to_string_lossy().into_owned()).map_err(|e| io_error(e, "."))
}

/// `os.path.abspath(p)`: on Windows GetFullPathNameW of the normalised path, as `nt._getfullpathname` gives it
pub fn abspath(p: &str) -> Result<String> {
    if cfg!(windows) {
        let norm = nt_normpath(p);
        match std::path::absolute(&norm) {
            Ok(full) => Ok(full.to_string_lossy().into_owned()),
            Err(_) => Ok(norm),
        }
    } else if p.starts_with('/') {
        Ok(posix_normpath(p))
    } else {
        Ok(posix_normpath(&join_path(&cwd()?, &[p])))
    }
}

fn normcase(s: &str) -> String {
    if cfg!(windows) { s.replace('/', "\\").to_lowercase() } else { s.to_string() }
}

/// `os.path.relpath(path, start)`
fn relpath(path: &str, start: &str) -> Result<String> {
    if path.is_empty() {
        return Err(Error::Value("no path specified".into()));
    }
    if cfg!(windows) {
        let start_abs = abspath(&nt_normpath(start))?;
        let path_abs = abspath(&nt_normpath(path))?;
        let (start_drive, _, start_rest) = nt_splitroot(&start_abs);
        let (path_drive, _, path_rest) = nt_splitroot(&path_abs);
        if normcase(start_drive) != normcase(path_drive) {
            return Err(Error::Value(format!(
                "path is on mount {}, start on mount {}",
                Value::str(path_drive).repr(),
                Value::str(start_drive).repr()
            )));
        }
        let split = |r: &str| -> Vec<String> {
            if r.is_empty() { vec![] } else { r.split('\\').map(str::to_string).collect() }
        };
        let (start_list, path_list) = (split(start_rest), split(path_rest));
        let i = start_list.iter().zip(&path_list).take_while(|(a, b)| normcase(a) == normcase(b)).count();
        let mut rel: Vec<String> = vec!["..".to_string(); start_list.len() - i];
        rel.extend(path_list[i..].iter().cloned());
        return Ok(if rel.is_empty() { ".".into() } else { rel.join("\\") });
    }
    let parts = |p: &str| -> Result<Vec<String>> {
        Ok(abspath(p)?.split('/').filter(|x| !x.is_empty()).map(str::to_string).collect())
    };
    let (start_list, path_list) = (parts(start)?, parts(path)?);
    let i = start_list.iter().zip(&path_list).take_while(|(a, b)| a == b).count();
    let mut rel: Vec<String> = vec!["..".to_string(); start_list.len() - i];
    rel.extend(path_list[i..].iter().cloned());
    Ok(if rel.is_empty() { ".".into() } else { rel.join("/") })
}

/// Where a morph for the figure goes: (file path, asset id).
///
/// `<content dir>/data/<figure folder>/Morphs/<author>/<name>.dsf`; Daz Studio loads morphs from the figure's Morphs
/// folder when it loads the figure. `file_name` (without `.dsf`) replaces the morph name in the file name, for two
/// figures that share a folder and get a morph of the same name (a geograft and its target).
pub fn morph_asset_location(
    content_dir: &str,
    geometry_url: &str,
    name: &Value,
    author: &Value,
    file_name: Option<&Value>,
) -> Result<(String, String)> {
    check_name(name, "morph name")?;
    check_folder(author)?;
    if let Some(f) = file_name {
        check_name(f, "file name")?;
    }
    let (path, fragment) = split_url(geometry_url);
    if !path.starts_with("/data/") || !path.to_lowercase().ends_with(".dsf") || fragment.is_empty() {
        return Err(dson_error(format!("not a figure geometry URL: {}", Value::str(geometry_url).repr())));
    }
    let figure_folder = path.rsplit_once('/').map_or(path.as_str(), |(head, _)| head);
    let stem = match file_name {
        Some(f) if f.truthy() => f.py_str(),
        _ => name.py_str(),
    };
    let rel = format!("{figure_folder}/Morphs/{}/{stem}.dsf", author.py_str());
    let parts: Vec<&str> = rel.trim_matches('/').split('/').collect();
    Ok((join_path(content_dir, &parts), quote(&rel)))
}

/// Asset id of a file inside a content directory: '/People/My Poses/p.duf' (URL-encoded).
pub fn content_asset_id(content_dir: &str, file_path: &str) -> Result<String> {
    let rel = relpath(&abspath(file_path)?, &abspath(content_dir)?)?;
    if rel.starts_with("..") || isabs(&rel) {
        return Err(dson_error(format!("{file_path} is not inside the content directory {content_dir}")));
    }
    let sep = if cfg!(windows) { "\\" } else { "/" };
    Ok(quote(&format!("/{}", rel.replace(sep, "/"))))
}

/// DSON URL of a file outside the content directories, as Daz writes it: '/C%3A/Users/.../x.duf'. A Windows path
/// with a drive is absolute wherever this runs (on Linux `os.path.abspath` would put the working folder in front).
pub fn file_url(path: &str) -> Result<String> {
    let drive = !nt_splitroot(&path.replace('/', "\\")).0.is_empty();
    let full = if drive && nt_isabs(path) { nt_normpath(path) } else { abspath(path)? };
    Ok(format!("/{}", quote(full.replace('\\', "/").trim_start_matches('/'))))
}

// ------------------------------------------------------------------ morphs

/// SHA-1 (hex) of the vertex count and every face's vertex indices in order (little-endian int32).
///
/// Two meshes with the same fingerprint have the same vertices in the same order as far as a morph can tell:
/// importers store it, exporters compare before writing a morph.
pub fn topology_fingerprint(vertex_count: i64, faces: &[Vec<i64>]) -> Result<String> {
    let mut flat = Vec::with_capacity(8 + faces.iter().map(|f| 4 + 4 * f.len()).sum::<usize>());
    let mut put = |v: i64| -> Result<()> {
        // `array.array("i", ...)`'s message: Windows converts through a 32-bit C long first
        let v = i32::try_from(v).map_err(|_| {
            Error::Overflow(
                if cfg!(windows) {
                    "Python int too large to convert to C long"
                } else if v > 0 {
                    "signed integer is greater than maximum"
                } else {
                    "signed integer is less than minimum"
                }
                .into(),
            )
        })?;
        flat.extend_from_slice(&v.to_le_bytes());
        Ok(())
    };
    put(vertex_count)?;
    put(faces.len() as i64)?;
    for f in faces {
        put(f.len() as i64)?;
        for &v in f {
            put(v)?;
        }
    }
    Ok(sha1::hexdigest(&flat))
}

/// A sparse morph delta: [index, dx, dy, dz]
pub type Delta = (i64, [Num; 3]);

/// Sparse morph deltas [[index, dx, dy, dz], ...] from two vertex lists in Daz space (cm).
pub fn compute_deltas(base: &[[Num; 3]], edited: &[[Num; 3]], threshold: Num) -> Result<Vec<Delta>> {
    if base.len() != edited.len() {
        return Err(Error::MorphMismatch(format!(
            "the edited mesh has {} vertices but the original has {}; a morph needs the same vertices in the same \
             order (remove modifiers that add or remove vertices)",
            edited.len(),
            base.len()
        )));
    }
    let t2 = threshold * threshold;
    let mut out = Vec::new();
    for (i, (a, b)) in base.iter().zip(edited).enumerate() {
        let d = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
        if d[0] * d[0] + d[1] * d[1] + d[2] * d[2] > t2 {
            out.push((i as i64, d));
        }
    }
    Ok(out)
}

fn asset_info(asset_id: &Value, kind: &str, author: &Value, modified: &Value) -> Value {
    dict(vec![
        ("id", asset_id.clone()),
        ("type", s(kind)),
        ("contributor", dict(vec![("author", author.clone()), ("email", s("")), ("website", s(""))])),
        ("revision", s("1.0")),
        ("modified", if modified.truthy() { modified.clone() } else { s(utc_now()) }),
    ])
}

/// `math.isfinite(x)`
fn isfinite(x: &Value) -> Result<bool> {
    match x.num_or_bool() {
        Some(n) => Ok(n.f().is_finite()),
        None => Err(Error::Type(format!("must be real number, not {}", x.type_name()))),
    }
}

/// A morph's arguments besides its deltas
pub struct Morph<'a> {
    pub asset_id: &'a Value,
    pub geometry_url: &'a Value,
    pub name: &'a Value,
    pub label: &'a Value,
    pub group: &'a Value,
    pub vertex_count: &'a Value,
    pub min_value: &'a Value,
    pub max_value: &'a Value,
    pub author: &'a Value,
    pub modified: &'a Value,
}

/// A DSON morph asset (dict) for `geometry_url` (the figure's Source.geometry_url).
pub fn morph_dsf(m: &Morph, deltas: &[Value]) -> Result<Value> {
    check_name(m.name, "morph name")?;
    if !text_of(m.group).map_err(|_| Error::Type("startswith on a str".into()))?.starts_with('/') {
        return Err(dson_error(format!("group {} must start with '/'", m.group.repr())));
    }
    let (lo, hi) = compared(m.min_value, ">", m.max_value)?;
    if lo > hi {
        return Err(dson_error("min_value is greater than max_value"));
    }
    let mut values = Vec::with_capacity(deltas.len());
    for d in deltas {
        let xs = items(d)?;
        // `not (0 <= d[0] < vertex_count) or not all(math.isfinite(x) for x in d[1:])`, in that order
        let first = xs.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
        let mut bad = !(Int(0) <= compared(&Value::Int(0), "<=", first)?.1);
        if !bad {
            let (i, n) = compared(first, "<", m.vertex_count)?;
            bad = !(i < n);
        }
        if !bad {
            for x in &xs[1..] {
                if !isfinite(x)? {
                    bad = true;
                    break;
                }
            }
        }
        if bad {
            return Err(dson_error(format!("bad delta {} for {} vertices", d.repr(), m.vertex_count.py_str())));
        }
        values.push(Value::List(xs));
    }
    let name = text_of(m.name)?;
    let gray = Value::List(vec![Value::Float(0.3529412); 3]);
    let ones = Value::List(vec![Value::Int(1); 3]);
    Ok(dict(vec![
        ("file_version", s(DSF_FILE_VERSION)),
        ("asset_info", asset_info(m.asset_id, "modifier", m.author, m.modified)),
        (
            "modifier_library",
            Value::List(vec![dict(vec![
                ("id", m.name.clone()),
                ("name", m.name.clone()),
                ("parent", m.geometry_url.clone()),
                (
                    "presentation",
                    dict(vec![
                        ("type", s("Modifier/Shape")),
                        ("label", s("")),
                        ("description", s("")),
                        ("icon_large", s("")),
                        ("colors", Value::List(vec![gray, ones])),
                    ]),
                ),
                (
                    "channel",
                    dict(vec![
                        ("id", s("value")),
                        ("type", s("float")),
                        ("name", s("Value")),
                        ("label", m.label.clone()),
                        ("auto_follow", Value::Bool(true)),
                        ("value", Value::Int(0)),
                        ("min", m.min_value.clone()),
                        ("max", m.max_value.clone()),
                        ("clamped", Value::Bool(true)),
                        ("display_as_percent", Value::Bool(true)),
                        ("step_size", Value::Float(0.01)),
                    ]),
                ),
                ("group", m.group.clone()),
                (
                    "morph",
                    dict(vec![
                        ("vertex_count", m.vertex_count.clone()),
                        ("deltas", dict(vec![("count", Value::Int(values.len() as i64)), ("values", Value::List(values))])),
                    ]),
                ),
            ])]),
        ),
        // instance id "<name>-1" as in Daz's own morphs: reusing the library id is a "Duplicate id" in Daz
        (
            "scene",
            dict(vec![(
                "modifiers",
                Value::List(vec![dict(vec![("id", s(format!("{name}-1"))), ("url", s(format!("#{}", quote(name))))])]),
            )]),
        ),
    ]))
}

// ------------------------------------------------------------------ pose presets

fn channel_entries(prefix: &str, pose: &Value) -> Result<Vec<(String, Value)>> {
    let Value::Dict(d) = pose else {
        return Err(Error::Type(format!("argument of type '{}' is not iterable", pose.type_name())));
    };
    let mut out = Vec::new();
    for (channel, axes) in POSE_CHANNELS {
        let Some(values) = d.get(channel) else { continue };
        for (axis, value) in axes.iter().zip(items(values)?) {
            out.push((format!("{prefix}?{channel}/{axis}/value"), value));
        }
    }
    if let Some(g) = d.get("general_scale") {
        out.push((format!("{prefix}?scale/general/value"), g.clone()));
    }
    Ok(out)
}

/// A name that may not hold `:/?#`: `any(c in name for c in ":/?#")`
fn has_url_chars(v: &Value) -> Result<bool> {
    match v {
        Value::Str(s) => Ok(s.contains([':', '/', '?', '#'])),
        Value::List(_) | Value::Arr(_) | Value::Other(_) => {
            Ok(items(v)?.iter().any(|x| x.as_str().is_some_and(|c| matches!(c, ":" | "/" | "?" | "#"))))
        }
        v => Err(Error::Type(format!("argument of type '{}' is not iterable", v.type_name()))),
    }
}

/// [(preset URL, value)] of a pose (see `pose_duf`), checked.
fn pose_values(bones: &[Value], figure: Option<&Value>, morphs: Option<&Value>) -> Result<Vec<(String, Value)>> {
    let mut out = Vec::new();
    if let Some(f) = figure.filter(|f| f.truthy()) {
        out.extend(channel_entries("name://@selection:", f)?);
    }
    for pose in bones {
        let bone = field(pose, "bone")?;
        if !bone.truthy() || has_url_chars(bone)? {
            return Err(dson_error(format!("bad bone name {}", bone.repr())));
        }
        out.extend(channel_entries(&format!("name://@selection/{}:", bone.py_str()), pose)?);
    }
    if let Some(Value::Dict(m)) = morphs {
        for (name, value) in m.iter() {
            if text::strip(name).is_empty() || name.contains([':', '/', '?', '#']) || name.chars().any(|c| (c as u32) < 32) {
                return Err(dson_error(format!("bad modifier name {}", Value::str(name).repr())));
            }
            out.push((format!("name://@selection#{}:?value/value", quote(name)), value.clone()));
        }
    }
    for (url, value) in &out {
        if !isfinite(value)? {
            return Err(dson_error(format!("{url}: value is not a finite number")));
        }
    }
    Ok(out)
}

fn preset(asset_id: &Value, animations: Vec<Value>, author: &Value, modified: &Value, kind: &str) -> Value {
    dict(vec![
        ("file_version", s(DUF_FILE_VERSION)),
        ("asset_info", asset_info(asset_id, kind, author, modified)),
        ("scene", dict(vec![("animations", Value::List(animations))])),
    ])
}

fn key_list(keys: Vec<(Value, Value)>) -> Value {
    Value::List(keys.into_iter().map(|(t, v)| Value::List(vec![t, v])).collect())
}

/// A DSON pose preset (dict).
///
/// `bones`: BonePose-like dicts (`bone` plus any of `rotation`, `translation`, `scale`, `general_scale`), applied to
/// the selected figure's bones. `figure`: the same channels for the figure node. `morphs`: modifier name to value (any
/// Daz modifier name: Genesis 9's own expression presets set "Manic EF 01" as `#Manic%20EF%2001`).
pub fn pose_duf(asset_id: &Value, bones: &[Value], figure: Option<&Value>, morphs: Option<&Value>, author: &Value,
                modified: &Value) -> Result<Value> {
    let animations = pose_values(bones, figure, morphs)?
        .into_iter()
        .map(|(url, value)| dict(vec![("url", s(url)), ("keys", key_list(vec![(Value::Int(0), value)]))]))
        .collect();
    Ok(preset(asset_id, animations, author, modified, "preset_pose"))
}

/// A DSON shape preset (dict; plan item 21.2c): `morphs`, modifier name to value, as Daz's own shape presets set them
/// (`asset_info.type` `preset_shape`, one `name://@selection#<modifier>:?value/value` entry each, 0 included).
pub fn shape_duf(asset_id: &Value, morphs: &Value, author: &Value, modified: &Value) -> Result<Value> {
    if !morphs.truthy() {
        return Err(dson_error("a shape preset needs at least one value"));
    }
    let animations = pose_values(&[], None, Some(morphs))?
        .into_iter()
        .map(|(url, value)| dict(vec![("url", s(url)), ("keys", key_list(vec![(Value::Int(0), value)]))]))
        .collect();
    Ok(preset(asset_id, animations, author, modified, "preset_shape"))
}

fn close(a: &Value, b: &Value) -> Result<bool> {
    Ok((number(a)? - number(b)?).abs() <= CONSTANT_TOLERANCE)
}

/// An animated DSON pose preset (dict; spec/FORMAT.md "Animation", plan item 10.2).
///
/// `frames`: per frame from `start_frame` on, a dict with the `pose_duf` arguments `bones`, `figure` (optional) and
/// `morphs`, every frame the same properties. Each property gets one key `[frame / fps, value]` per frame, or a single
/// key at `start_frame / fps` when its values stay within CONSTANT_TOLERANCE of the first.
pub fn animated_pose_duf(asset_id: &Value, frames: &[Value], fps: &Value, start_frame: Num, author: &Value,
                         modified: &Value) -> Result<Value> {
    if frames.is_empty() {
        return Err(dson_error("an animated pose needs at least one frame"));
    }
    let rate = match fps {
        Value::Int(_) | Value::Float(_) | Value::Bool(_) => number(fps)?,
        _ => Float(f64::NAN),
    };
    if !(rate.f().is_finite() && rate > 0.0) {
        return Err(dson_error(format!("bad frame rate {}", fps.repr())));
    }
    let mut order: Vec<String> = Vec::new();
    let mut series: Vec<Vec<Value>> = Vec::new();
    let mut at: HashMap<String, usize> = HashMap::new();
    for (i, fr) in frames.iter().enumerate() {
        let values = pose_values(&items(field(fr, "bones")?)?, fr.get("figure"), fr.get("morphs"))?;
        if i == 0 {
            for (url, v) in values {
                match at.get(&url) {
                    Some(&k) => series[k] = vec![v],
                    None => {
                        at.insert(url.clone(), series.len());
                        series.push(vec![v]);
                    }
                }
                order.push(url);
            }
            if series.len() != order.len() {
                return Err(dson_error("a property is listed twice"));
            }
            continue;
        }
        if values.len() != order.len() || values.iter().any(|(url, _)| !at.contains_key(url)) {
            return Err(dson_error(format!(
                "frame {} does not have the same properties as the first frame",
                (start_frame + Int(i as i64)).py_str()
            )));
        }
        for (url, v) in values {
            series[at[&url]].push(v);
        }
    }
    let times = (0..frames.len()).map(|i| (start_frame + Int(i as i64)).div(rate)).collect::<Result<Vec<_>>>()?;
    let mut animations = Vec::with_capacity(order.len());
    for url in &order {
        let vals = &series[at[url]];
        let mut constant = true;
        for v in vals {
            if !close(v, &vals[0])? {
                constant = false;
                break;
            }
        }
        let keys = if constant {
            vec![(num_value(times[0]), vals[0].clone())]
        } else {
            times.iter().zip(vals).map(|(&t, v)| (num_value(t), v.clone())).collect()
        };
        animations.push(dict(vec![("url", s(url.clone())), ("keys", key_list(keys))]));
    }
    Ok(preset(asset_id, animations, author, modified, "preset_pose"))
}

/// `AssetEntry.shown` of a pose preset (spec/FORMAT.md "DSON assets written by Blender to Daz"): preset URL -> what
/// Daz shows at each frame, for the channels whose own value (`own`) differs from it (`shown`) at some frame by more
/// than CONSTANT_TOLERANCE; a single value when it is the same at every frame. `shown` and `own`: frames as
/// `animated_pose_duf` takes them (`bones`, `figure`); a single pose is one frame.
pub fn shown_values(shown: &[Value], own: &[Value]) -> Result<Vec<(String, Vec<Value>)>> {
    let mut series: Vec<(String, Vec<Value>)> = Vec::new();
    let mut at: HashMap<String, usize> = HashMap::new();
    let mut differs: HashSet<String> = HashSet::new();
    for (sh, o) in shown.iter().zip(own) {
        let mut mine: HashMap<String, Value> = HashMap::new();
        for (url, v) in pose_values(&items(field(o, "bones")?)?, o.get("figure"), None)? {
            mine.insert(url, v);
        }
        for (url, v) in pose_values(&items(field(sh, "bones")?)?, sh.get("figure"), None)? {
            let k = *at.entry(url.clone()).or_insert_with(|| {
                series.push((url.clone(), vec![]));
                series.len() - 1
            });
            series[k].1.push(v.clone());
            let theirs = mine.get(&url).unwrap_or(&v);
            if (number(&v)? - number(theirs)?).abs() > CONSTANT_TOLERANCE {
                differs.insert(url);
            }
        }
    }
    let mut out = Vec::new();
    for (url, vals) in series {
        if differs.contains(&url) {
            let mut constant = true;
            for v in &vals {
                if !close(v, &vals[0])? {
                    constant = false;
                    break;
                }
            }
            out.push((url, if constant { vals[..1].to_vec() } else { vals }));
        }
    }
    Ok(out)
}

// ------------------------------------------------------------------ static props (plan item 8.4)

/// The arguments of `uber_channels`, Python's defaults in `Default`
pub struct Uber {
    pub base_color: Vec<f64>,
    pub base_image: Value,
    pub metallic: f64,
    pub metallic_image: Value,
    pub roughness: f64,
    pub roughness_image: Value,
    pub specular: f64,
    pub normal_image: Value,
    pub normal_strength: f64,
    pub alpha: f64,
    pub alpha_image: Value,
}

impl Default for Uber {
    fn default() -> Uber {
        Uber {
            base_color: vec![0.8, 0.8, 0.8],
            base_image: Value::Null,
            metallic: 0.0,
            metallic_image: Value::Null,
            roughness: 0.5,
            roughness_image: Value::Null,
            specular: 0.5,
            normal_image: Value::Null,
            normal_strength: 1.0,
            alpha: 1.0,
            alpha_image: Value::Null,
        }
    }
}

/// Iray Uber channel values {id: {"value", "image"}} of a PBR metallic/roughness material: the inverse of the
/// material module's reading (Principled Specular IOR Level = Glossy Layered Weight x Glossy Reflectivity).
pub fn uber_channels(u: &Uber) -> Value {
    let entry = |value: Value, image: &Value| dict(vec![("value", value), ("image", image.clone())]);
    let mut out = vec![
        ("diffuse", entry(Value::List(u.base_color.iter().map(|&c| Value::Float(c)).collect()), &u.base_image)),
        ("Metallic Weight", entry(Value::Float(u.metallic), &u.metallic_image)),
        ("Glossy Layered Weight", entry(Value::Float(1.0), &Value::Null)),
        ("Glossy Reflectivity", entry(Value::Float(u.specular), &Value::Null)),
        ("Glossy Roughness", entry(Value::Float(u.roughness), &u.roughness_image)),
        ("Cutout Opacity", entry(Value::Float(u.alpha), &u.alpha_image)),
    ];
    if u.normal_image.truthy() {
        out.push(("Normal Map", entry(Value::Float(u.normal_strength), &u.normal_image)));
    }
    dict(out)
}

/// The triangles some faces are cut into, by the face: three places among its corners each
pub type Cuts = HashMap<usize, Vec<[usize; 3]>>;

/// Daz polygons have 3 or 4 corners: larger faces become triangles, and so does any that `cuts` has. One without them
/// becomes a fan from its first corner, which is right for a convex face. Returns (polygons, source face of each polygon).
pub fn split_faces(faces: &[Vec<i64>], cuts: &Cuts) -> Result<(Vec<Vec<i64>>, Vec<i64>)> {
    let (mut polys, mut source) = (Vec::new(), Vec::new());
    for (i, f) in faces.iter().enumerate() {
        if f.len() < 3 {
            return Err(dson_error(format!("face {i} has {} corners", f.len())));
        }
        if let Some(cut) = cuts.get(&i) {
            polys.extend(cut.iter().map(|t| t.map(|k| f[k]).to_vec()));
            source.extend(cut.iter().map(|_| i as i64));
        } else if f.len() <= 4 {
            polys.push(f.clone());
            source.push(i as i64);
        } else {
            for k in 1..f.len() - 1 {
                polys.push(vec![f[0], f[k], f[k + 1]]);
                source.push(i as i64);
            }
        }
    }
    Ok((polys, source))
}

/// `a == b` of two coordinates as Python compares them: a list equals a list, a tuple a tuple, item by item
fn same_coord(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::List(_) | Value::Arr(_), Value::List(_) | Value::Arr(_)) => a.py_eq(b),
        (Value::Other(x), Value::Other(y)) if x.type_name == y.type_name => match (&x.items, &y.items) {
            (Some(p), Some(q)) => p.len() == q.len() && p.iter().zip(q).all(|(m, n)| same_coord(m, n)),
            _ => x.repr == y.repr,
        },
        _ => a.py_eq(b),
    }
}

/// `list(map(float, coords[u]))`
fn coord_floats(coords: &[Value], u: i64) -> Result<Value> {
    let c = index(coords, u)?;
    Ok(Value::List(items(&c)?.iter().map(|x| Ok(Value::Float(number(x)?.f()))).collect::<Result<_>>()?))
}

/// A DSON uv_set: one UV per vertex (the first corner's), then the other corners' UVs as overrides.
#[allow(clippy::too_many_arguments)]
fn uv_set(uv_id: &str, label: &Value, vertex_count: usize, coords: &[Value], face_uvs: &[Vec<i64>],
          polys: &[Vec<i64>], source: &[i64], faces: &[Vec<i64>]) -> Result<Value> {
    let mut corner_uv: HashMap<(usize, i64), i64> = HashMap::new(); // (face, corner vertex) -> uv index into coords
    for (fi, (f, fu)) in faces.iter().zip(face_uvs).enumerate() {
        if fu.len() != f.len() {
            return Err(dson_error(format!("face {fi}: {} corners but {} UVs", f.len(), fu.len())));
        }
        for (&v, &u) in f.iter().zip(fu) {
            corner_uv.insert((fi, v), u);
        }
    }
    let corner = |fi: usize, v: i64| -> Result<i64> {
        corner_uv.get(&(fi, v)).copied().ok_or_else(|| Error::Key(format!("({fi}, {v})")))
    };
    let mut default: Vec<Option<i64>> = vec![None; vertex_count];
    for (fi, f) in faces.iter().enumerate() {
        for &v in f {
            let slot = &mut default[v as usize];
            if slot.is_none() {
                *slot = Some(corner(fi, v)?);
            }
        }
    }
    let mut values = default
        .iter()
        .map(|u| match u {
            Some(u) => coord_floats(coords, *u),
            None => Ok(Value::List(vec![Value::Float(0.0), Value::Float(0.0)])),
        })
        .collect::<Result<Vec<_>>>()?;
    let mut extra: HashMap<i64, usize> = HashMap::new(); // coords index -> uv index in values
    let mut overrides = Vec::new();
    for (pi, (p, &fi)) in polys.iter().zip(source).enumerate() {
        for &v in p {
            let u = corner(fi as usize, v)?;
            let d = default[v as usize];
            if Some(u) == d {
                continue;
            }
            if let Some(d) = d
                && same_coord(&index(coords, u)?, &index(coords, d)?)
            {
                continue;
            }
            let at = match extra.get(&u) {
                Some(&at) => at,
                None => {
                    extra.insert(u, values.len());
                    values.push(coord_floats(coords, u)?);
                    values.len() - 1
                }
            };
            overrides.push(Value::List(vec![Value::Int(pi as i64), Value::Int(v), Value::Int(at as i64)]));
        }
    }
    Ok(dict(vec![
        ("id", s(uv_id)),
        ("name", s(uv_id)),
        ("label", label.clone()),
        ("vertex_count", Value::Int(vertex_count as i64)),
        ("uvs", dict(vec![("count", Value::Int(values.len() as i64)), ("values", Value::List(values))])),
        ("polygon_vertex_indices", Value::List(overrides)),
    ]))
}

fn uber_channel(cid: &str) -> Result<(&'static str, &'static str, f64, f64)> {
    UBER_CHANNELS.iter().find(|(id, _)| *id == cid).map(|(_, c)| *c).ok_or_else(|| Error::Key(cid.to_string()))
}

fn channel(cid: &str, entry: &Value, instance: bool) -> Result<Value> {
    let (kind, label, lo, hi) = uber_channel(cid)?;
    let value = field(entry, "value")?.clone();
    let mut ch = vec![
        ("id", s(cid)),
        ("type", s(kind)),
        ("label", s(label)),
        ("value", value.clone()),
        ("current_value", value),
    ];
    if !instance {
        ch.extend([("min", Value::Float(lo)), ("max", Value::Float(hi)), ("clamped", Value::Bool(true)),
                   ("mappable", Value::Bool(true))]);
    }
    if let Some(image) = entry.get("image").filter(|i| i.truthy()) {
        ch.push(("image_file", s(file_url(text_of(image)?)?)));
    }
    Ok(dict(ch))
}

fn material(mat_id: &str, channels: &Value, instance: bool) -> Result<Value> {
    let Value::Dict(chs) = channels else {
        return Err(Error::Attribute(format!("'{}' object has no attribute 'items'", channels.type_name())));
    };
    let mut m = vec![("id", s(mat_id))];
    if let Some(d) = chs.get("diffuse") {
        m.push(("diffuse", dict(vec![("channel", channel("diffuse", d, instance)?)])));
    }
    let rest = chs
        .iter()
        .filter(|(cid, _)| *cid != "diffuse")
        .map(|(cid, e)| Ok(dict(vec![("channel", channel(cid, e, instance)?)])))
        .collect::<Result<Vec<_>>>()?;
    let uber = dict(UBER_TYPE.iter().map(|(k, v)| (*k, s(*v))).collect());
    m.push((
        "extra",
        Value::List(vec![uber, dict(vec![("type", s("studio_material_channels")), ("channels", Value::List(rest))])]),
    ));
    Ok(dict(m))
}

/// A prop's mesh (see `prop_duf`)
pub struct PropMesh {
    pub vertices: Vec<[Num; 3]>,
    pub faces: Vec<Vec<i64>>,
    pub face_groups: Vec<Value>,
    pub face_group_indices: Vec<Value>,
    pub face_materials: Vec<Value>,
    /// (name, coords, face_indices)
    pub uv: Option<(Value, Vec<Value>, Vec<Vec<i64>>)>,
    pub cuts: Cuts,
}

/// A mesh as Blender shows it (what `foreach_get` gives of an evaluated one)
pub struct ShownMesh<'a> {
    /// x, y, z of each vertex
    pub points: &'a [f32],
    /// the rows of the matrix to the space the prop is in; Blender's axes and units
    pub to_space: [[f32; 4]; 3],
    /// the first corner of each face
    pub starts: &'a [i32],
    /// the vertex of each corner
    pub corners: &'a [i32],
    /// how Blender draws the faces: three corners for each triangle
    pub triangles: &'a [i32],
    /// the name of the UV map and u, v of each corner
    pub uv: Option<(&'a str, &'a [f32])>,
    /// the material slot of each face
    pub slots: &'a [i32],
    /// the index of each slot's material; a slot beyond the last is the last
    pub materials: &'a [i64],
    /// the name of its one face group
    pub group: &'a str,
}

/// Whether a corner of the quad with these corners points inwards
fn concave(quad: [[f64; 3]; 4]) -> bool {
    let minus = |a: [f64; 3], b: [f64; 3]| [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
    let cross = |a: [f64; 3], b: [f64; 3]| [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let dot = |a: [f64; 3], b: [f64; 3]| a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    let normal = cross(minus(quad[2], quad[0]), minus(quad[3], quad[1])); // twice its area long
    let least = -1e-6 * dot(normal, normal);
    (0..4).any(|k| {
        let (before, at, after) = (quad[(k + 3) % 4], quad[k], quad[(k + 1) % 4]);
        dot(cross(minus(at, before), minus(after, at)), normal) < least
    })
}

/// The mesh of a prop: its points in Daz's space and one UV coordinate for all corners that have the same. A mirroring
/// matrix turns the faces inside out, so their corners go the other way round. Faces with more than 4 corners and quads
/// with a corner that points inwards are cut as Blender draws them.
pub fn shown_mesh(m: &ShownMesh) -> Result<PropMesh> {
    let bad = |what: &str| Err(Error::Value(format!("{what} do not fit the mesh")));
    let ends = m.starts.iter().skip(1).copied().chain([m.corners.len() as i32]);
    let ranges: Vec<_> = m.starts.iter().zip(ends).map(|(&a, b)| a as usize..b as usize).collect();
    if m.points.len() % 3 != 0 || ranges.iter().any(|r| r.start > r.end || r.end > m.corners.len()) {
        return bad("points or faces");
    }
    if m.slots.len() != m.starts.len() || m.materials.is_empty() {
        return bad("material slots");
    }
    let mut cuts = Cuts::new();
    for t in m.triangles.chunks_exact(3) {
        let at = t.iter().map(|&c| usize::try_from(c).ok().filter(|&c| c < m.corners.len())).collect::<Option<Vec<_>>>();
        let Some(at) = at else { return bad("triangles") };
        let i = ranges.partition_point(|r| r.end <= at[0]);
        let r = &ranges[i];
        if at.iter().any(|c| !r.contains(c)) {
            return bad("triangles");
        }
        let point = |k: usize| -> Option<[f64; 3]> {
            let v = 3 * usize::try_from(m.corners[r.start + k]).ok()?;
            Some([*m.points.get(v)?, *m.points.get(v + 1)?, *m.points.get(v + 2)?].map(f64::from))
        };
        let quad = || Some([point(0)?, point(1)?, point(2)?, point(3)?]);
        if r.len() > 4 || r.len() == 4 && quad().is_some_and(concave) {
            cuts.entry(i).or_default().push([at[0] - r.start, at[1] - r.start, at[2] - r.start]);
        }
    }
    let t = &m.to_space;
    let det = (0..3).map(|k| {
        let (a, b) = ((k + 1) % 3, (k + 2) % 3);
        f64::from(t[0][k]) * (f64::from(t[1][a]) * f64::from(t[2][b]) - f64::from(t[1][b]) * f64::from(t[2][a]))
    });
    let mirrored = det.sum::<f64>() < 0.0;
    let of_face = |r: &std::ops::Range<usize>, value: &dyn Fn(usize) -> i64| -> Vec<i64> {
        if mirrored { r.clone().rev().map(value).collect() } else { r.clone().map(value).collect() }
    };
    if mirrored {
        for (i, cut) in &mut cuts {
            let last = ranges[*i].len() - 1;
            cut.iter_mut().for_each(|t| *t = [last - t[2], last - t[1], last - t[0]]);
        }
    }
    // as Blender's Matrix @ Vector: products in single precision, their sum in double
    let place = |p: &[f32]| t.map(|row| {
        let sum: f64 = [row[0] * p[0], row[1] * p[1], row[2] * p[2], row[3]].into_iter().map(f64::from).sum();
        Float(f64::from(sum as f32))
    });
    let uv = match m.uv {
        None => None,
        Some((_, uv)) if uv.len() != 2 * m.corners.len() => return bad("UVs"),
        Some((name, uv)) => {
            let (mut coords, mut index, mut at) = (Vec::new(), HashMap::new(), Vec::with_capacity(m.corners.len()));
            for c in uv.chunks_exact(2) {
                let new = coords.len() as i64;
                // -0.0 is 0.0; what is no number is like nothing else
                let key = (!c[0].is_nan() && !c[1].is_nan()).then(|| [(c[0] + 0.0).to_bits(), (c[1] + 0.0).to_bits()]);
                let i = key.map_or(new, |k| *index.entry(k).or_insert(new));
                if i == new {
                    coords.push(Value::List(vec![Value::Float(c[0].into()), Value::Float(c[1].into())]));
                }
                at.push(i);
            }
            Some((Value::str(name), coords, ranges.iter().map(|r| of_face(r, &|k| at[k])).collect()))
        }
    };
    let last = m.materials.len() - 1;
    Ok(PropMesh {
        vertices: m.points.chunks_exact(3).map(|p| axes::point_to_daz(place(p))).collect(),
        faces: ranges.iter().map(|r| of_face(r, &|k| m.corners[k].into())).collect(),
        face_groups: vec![Value::str(m.group)],
        face_group_indices: vec![Value::Int(0); ranges.len()],
        face_materials: m.slots.iter().map(|&s| Value::Int(m.materials[(s.max(0) as usize).min(last)])).collect(),
        uv,
        cuts,
    })
}

fn key_of(v: &Value) -> String {
    match v {
        Value::Str(s) => format!("s{s}"),
        v => format!("r{}", v.repr()),
    }
}

/// `re.sub(r"[^A-Za-z0-9_ .-]+", "_", name)`
fn uv_name(name: &str) -> String {
    let mut out = String::new();
    let mut bad = false;
    for c in name.chars() {
        if c.is_ascii_alphanumeric() || matches!(c, '_' | ' ' | '.' | '-') {
            out.push(c);
            bad = false;
        } else if !bad {
            out.push('_');
            bad = true;
        }
    }
    out
}

/// The parts of a scene file that belong to one prop
struct PropParts {
    geometry: Value,
    uv_set: Option<Value>,
    node: Value,
    library: Vec<Value>,
    scene_node: Vec<(&'static str, Value)>,
    scene_materials: Vec<Value>,
    scene_uv: Option<Value>,
    /// source face of each Daz polygon
    source: Vec<i64>,
}

/// x, y and z as DSON writes three values
fn axis_values(c: [Num; 3]) -> Value {
    Value::List(
        ["x", "y", "z"]
            .iter()
            .zip(c)
            .map(|(a, v)| dict(vec![("id", s(*a)), ("type", s("float")), ("value", num_value(v))]))
            .collect(),
    )
}

/// `origin`: the point it turns about; without one, the bottom centre of its bounds. The ids of its materials and UV set
/// say whose and what they are: ids must be unique in the file, and a material may be called like the prop, like its UV
/// map or "geometry" (root plan item 133).
fn prop_parts(name: &Value, label: &Value, mesh: &PropMesh, materials: &[(Value, Value)],
              origin: Option<[Num; 3]>) -> Result<PropParts> {
    check_name(name, "prop name")?;
    let name = text_of(name)?;
    let material_id = |material: &str| format!("{name}-{material}-material");
    let (verts, faces) = (&mesh.vertices, &mesh.faces);
    let n = verts.len() as i64;
    for (i, f) in faces.iter().enumerate() {
        let distinct: HashSet<i64> = f.iter().copied().collect();
        if f.iter().any(|&v| !(0..n).contains(&v)) || distinct.len() != f.len() {
            return Err(dson_error(format!("face {i} has a vertex index out of range or twice")));
        }
    }
    if !verts.iter().all(|v| v.iter().all(|c| c.f().is_finite())) {
        return Err(dson_error("a vertex coordinate is not a finite number"));
    }
    let groups = &mesh.face_groups;
    let mats: Vec<&Value> = materials.iter().map(|(m, _)| m).collect();
    let unique = |xs: &[&Value]| xs.iter().map(|v| key_of(v)).collect::<HashSet<_>>().len() == xs.len();
    if !unique(&mats) || !unique(&groups.iter().collect::<Vec<_>>()) {
        return Err(dson_error("material and face group names must be unique"));
    }
    let (gi, mi) = (&mesh.face_group_indices, &mesh.face_materials);
    if gi.len() != faces.len() || mi.len() != faces.len() {
        return Err(dson_error("face_group_indices and face_materials need one entry per face"));
    }
    let within = |v: &Value, len: usize| -> Result<bool> {
        let x = number(v)?;
        Ok(Int(0) <= x && x < Int(len as i64))
    };
    let mut ok = true;
    for g in gi {
        if !within(g, groups.len())? {
            ok = false;
            break;
        }
    }
    if ok {
        for m in mi {
            if !within(m, mats.len())? {
                ok = false;
                break;
            }
        }
    }
    if !ok {
        return Err(dson_error("a face group or material index is out of range"));
    }
    let (polys, source) = split_faces(faces, &mesh.cuts)?;
    let geom_id = format!("{name}-geometry");
    let polylist = polys
        .iter()
        .zip(&source)
        .map(|(p, &s)| {
            let mut row = vec![gi[s as usize].clone(), mi[s as usize].clone()];
            row.extend(p.iter().map(|&v| Value::Int(v)));
            Value::List(row)
        })
        .collect::<Vec<_>>();
    let vertex_values =
        verts.iter().map(|v| Value::List(v.iter().map(|c| Value::Float(c.f())).collect())).collect::<Vec<_>>();
    let mut geometry = vec![
        ("id", s(geom_id.clone())),
        ("name", s(geom_id.clone())),
        ("type", s("polygon_mesh")),
        ("vertices", dict(vec![("count", Value::Int(n)), ("values", Value::List(vertex_values))])),
        ("polygon_groups", dict(vec![("count", Value::Int(groups.len() as i64)), ("values", Value::List(groups.clone()))])),
        (
            "polygon_material_groups",
            dict(vec![
                ("count", Value::Int(mats.len() as i64)),
                ("values", Value::List(mats.iter().map(|&m| m.clone()).collect())),
            ]),
        ),
        ("polylist", dict(vec![("count", Value::Int(polys.len() as i64)), ("values", Value::List(polylist))])),
    ];
    let mut uv_id = None;
    let mut uv_set_ = None;
    if let Some((uv_label, coords, face_indices)) = &mesh.uv {
        let mut id = uv_name(text_of(uv_label)?);
        if id.is_empty() {
            id = "UVs".into();
        }
        id = format!("{name}-{id}-uvs");
        uv_set_ = Some(uv_set(&id, uv_label, verts.len(), coords, face_indices, &polys, &source, faces)?);
        geometry.push(("default_uv_set", s(format!("#{}", quote(&id)))));
        uv_id = Some(id);
    }
    let bound = |pick: fn(Num, Num) -> Num, k: usize| -> Num {
        let mut it = verts.iter().map(|v| v[k]);
        match it.next() {
            Some(first) => it.fold(first, pick),
            None => Float(0.0),
        }
    };
    let lo: [Num; 3] = std::array::from_fn(|k| bound(num::min, k));
    let hi: [Num; 3] = std::array::from_fn(|k| bound(num::max, k));
    let half = |a: Num, b: Num| (a + b).div(Int(2));
    let center = match origin {
        Some(o) => o,
        None => [half(lo[0], hi[0])?, lo[1], half(lo[2], hi[2])?],
    };
    let node = dict(vec![
        ("id", s(name)),
        ("name", s(name)),
        ("type", s("node")),
        ("label", label.clone()),
        ("rotation_order", s("XYZ")),
        ("inherits_scale", Value::Bool(true)),
        ("center_point", axis_values(center)),
        ("end_point", axis_values([center[0], hi[1], center[2]])),
        ("presentation", dict(vec![("type", s("Prop")), ("label", s("")), ("description", s(""))])),
    ]);
    let geom_inst = format!("{geom_id}-1");
    let scene_node = vec![
        ("id", s(format!("{name}-1"))),
        ("url", s(format!("#{}", quote(name)))),
        ("name", s(name)),
        ("label", label.clone()),
        (
            "geometries",
            Value::List(vec![dict(vec![
                ("id", s(geom_inst.clone())),
                ("url", s(format!("#{}", quote(&geom_id)))),
                ("name", s(geom_id.clone())),
                ("type", s("polygon_mesh")),
            ])]),
        ),
    ];
    let mut instances = Vec::new();
    for (mat_name, channels) in materials {
        let mat_name = text_of(mat_name)?;
        let Value::Dict(mut inst) = material(&format!("{}-1", material_id(mat_name)), channels, true)? else { unreachable!() };
        inst.insert("url", s(format!("#{}", quote(&material_id(mat_name)))));
        inst.insert("geometry", s(format!("#{geom_inst}")));
        inst.insert("groups", Value::List(vec![s(mat_name)]));
        if let Some(id) = &uv_id {
            inst.insert("uv_set", s(format!("#{}", quote(id))));
        }
        instances.push(Value::Dict(inst));
    }
    let scene_uv = uv_id.map(|id| {
        dict(vec![
            ("id", s(format!("{id}-1"))),
            ("url", s(format!("#{}", quote(&id)))),
            ("parent", s(format!("#{geom_inst}"))),
        ])
    });
    let library = materials
        .iter()
        .map(|(m, ch)| material(&material_id(text_of(m)?), ch, false))
        .collect::<Result<Vec<_>>>()?;
    Ok(PropParts {
        geometry: dict(geometry),
        uv_set: uv_set_,
        node,
        library,
        scene_node,
        scene_materials: instances,
        scene_uv,
        source,
    })
}

/// The scene file of `parts`
fn props_file(asset_id: &Value, parts: Vec<PropParts>, author: &Value, modified: &Value) -> Value {
    let (mut geometries, mut nodes, mut library, mut uv_sets) = (vec![], vec![], vec![], vec![]);
    let (mut scene_nodes, mut scene_materials, mut scene_uvs) = (vec![], vec![], vec![]);
    for p in parts {
        geometries.push(p.geometry);
        nodes.push(p.node);
        library.extend(p.library);
        uv_sets.extend(p.uv_set);
        scene_nodes.push(dict(p.scene_node));
        scene_materials.extend(p.scene_materials);
        scene_uvs.extend(p.scene_uv);
    }
    let mut scene = vec![("nodes", Value::List(scene_nodes)), ("materials", Value::List(scene_materials))];
    if !scene_uvs.is_empty() {
        scene.push(("uvs", Value::List(scene_uvs)));
    }
    let mut data = vec![
        ("file_version", s(DSF_FILE_VERSION)),
        ("asset_info", asset_info(asset_id, "scene_subset", author, modified)),
        ("geometry_library", Value::List(geometries)),
        ("node_library", Value::List(nodes)),
        ("material_library", Value::List(library)),
        ("scene", dict(scene)),
    ];
    if !uv_sets.is_empty() {
        data.push(("uv_set_library", Value::List(uv_sets)));
    }
    dict(data)
}

/// A DSON scene file (dict) holding one static prop with its geometry, UVs and Iray Uber materials embedded, as Daz
/// Studio itself saves scenes (spec/FORMAT.md "DSON assets written by Blender to Daz").
///
/// `mesh`: `vertices` (Daz cm, in the order Daz must keep), `faces` (vertex index lists), `face_groups` and
/// `face_group_indices`, `face_materials` (index into `materials`), optional `uv` (name, coords, per face and corner
/// an index into coords). `materials`: [(name, channels)] with channels from `uber_channels`. Returns (dict, source
/// face of each Daz polygon).
pub fn prop_duf(asset_id: &Value, name: &Value, label: &Value, mesh: &PropMesh, materials: &[(Value, Value)],
                author: &Value, modified: &Value) -> Result<(Value, Vec<i64>)> {
    let mut parts = prop_parts(name, label, mesh, materials, None)?;
    let source = std::mem::take(&mut parts.source);
    Ok((props_file(asset_id, vec![parts], author, modified), source))
}

/// One prop of `props_duf`
pub struct Prop<'a> {
    pub name: Value,
    pub label: Value,
    /// in its own space: its origin at 0
    pub mesh: &'a PropMesh,
    pub materials: Vec<(Value, Value)>,
    /// the index of its parent, which comes before it
    pub parent: Option<usize>,
    /// the rows of its place in its parent, or in the world: a rotation and a translation in cm, no scale
    pub matrix: [[f64; 4]; 3],
}

/// The largest difference from a rotation (rows of length 1, at right angles, not mirrored) that rounding explains
const ROTATION_TOLERANCE: f64 = 1e-5;

fn is_rotation(m: &[[f64; 4]; 3]) -> bool {
    let dot = |a: usize, b: usize| (0..3).map(|k| m[a][k] * m[b][k]).sum::<f64>();
    let det = (0..3).map(|k| m[0][k] * (m[1][(k + 1) % 3] * m[2][(k + 2) % 3] - m[1][(k + 2) % 3] * m[2][(k + 1) % 3])).sum::<f64>();
    let right = (0..3).all(|a| (0..3).all(|b| (dot(a, b) - if a == b { 1.0 } else { 0.0 }).abs() <= ROTATION_TOLERANCE));
    right && det > 0.0
}

/// A DSON scene file (dict) like `prop_duf`'s with several props, each where `matrix` puts it in its parent
/// (spec/FORMAT.md "Props").
pub fn props_duf(asset_id: &Value, props: &[Prop], author: &Value, modified: &Value) -> Result<Value> {
    if props.is_empty() {
        return Err(dson_error("no prop"));
    }
    let mut names = HashSet::new();
    let mut parts = Vec::new();
    for (i, p) in props.iter().enumerate() {
        check_name(&p.name, "prop name")?;
        let name = text_of(&p.name)?;
        if !names.insert(name) {
            return Err(dson_error(format!("two props are named {name}")));
        }
        if p.parent.is_some_and(|up| up >= i) {
            return Err(dson_error(format!("{name}: its parent must come before it")));
        }
        if !p.matrix.iter().flatten().all(|v| v.is_finite()) || !is_rotation(&p.matrix) {
            return Err(dson_error(format!("{name}: its place is not a rotation and a translation")));
        }
        let mut part = prop_parts(&p.name, &p.label, p.mesh, &p.materials, Some([Float(0.0); 3]))?;
        if let Some(up) = p.parent {
            part.scene_node.push(("parent", s(format!("#{}-1", text_of(&props[up].name)?))));
        }
        let turn = p.matrix.map(|[a, b, c, _]| [a, b, c]);
        let channels = |name: &str, values: [f64; 3]| {
            let one = |(k, v): (usize, f64)| {
                let axis = ["x", "y", "z"][k];
                dict(vec![
                    ("id", s(axis)),
                    ("type", s("float")),
                    ("name", s(format!("{}{name}", axis.to_uppercase()))),
                    ("current_value", Value::Float(v)),
                ])
            };
            Value::List(values.into_iter().enumerate().map(one).collect())
        };
        part.scene_node.push(("translation", channels("Translate", p.matrix.map(|row| row[3]))));
        part.scene_node.push(("rotation", channels("Rotate", rotation::channels_from_matrix(&turn, Order([0, 1, 2])))));
        parts.push(part);
    }
    Ok(props_file(asset_id, parts, author, modified))
}

// ------------------------------------------------------------------ files

/// Write a DSON dict as UTF-8 JSON (gzip-compressed when `compress`, as Daz Studio does by default).
pub fn write_dson(path: &str, data: &Value, compress: bool) -> Result<()> {
    let raw = json::dumps_unicode(data)?.into_bytes();
    let full = abspath(path)?;
    if let Some(parent) = std::path::Path::new(&full).parent() {
        std::fs::create_dir_all(parent).map_err(|e| io_error(e, &parent.to_string_lossy()))?;
    }
    let bytes = if compress {
        let mut enc = flate2::GzBuilder::new().mtime(0).operating_system(255).write(Vec::new(), flate2::Compression::best());
        enc.write_all(&raw).map_err(|e| Error::Zlib(e.to_string()))?;
        enc.finish().map_err(|e| Error::Zlib(e.to_string()))?
    } else {
        raw
    };
    let tmp = format!("{path}.tmp");
    std::fs::write(&tmp, &bytes).map_err(|e| io_error(e, &tmp))?;
    std::fs::rename(&tmp, path).map_err(|e| io_error(e, &tmp))
}

/// Read a DSON file, compressed or not.
pub fn read_dson(path: &str) -> Result<Value> {
    let mut raw = std::fs::read(path).map_err(|e| io_error(e, path))?;
    if raw.starts_with(&[0x1f, 0x8b]) {
        let mut out = Vec::new();
        flate2::read::MultiGzDecoder::new(raw.as_slice())
            .read_to_end(&mut out)
            .map_err(|e| Error::Zlib(e.to_string()))?;
        raw = out;
    }
    let text = std::str::from_utf8(&raw).map_err(|e| Error::Value(json::utf8_error(&raw, &e)))?;
    json::loads_any(text).map_err(Error::Value)
}
