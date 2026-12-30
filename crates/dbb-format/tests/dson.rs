// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! DSON morph assets, pose and shape presets and clothing props (`dson`), checked against the shapes of files Daz
//! Studio ships (spec/FORMAT.md). The shapes here come from such files: change them only after looking at those files
//! again (read only, never copied into the repository). dbb-synth's figure and manifest come from `common/samples.rs`.

mod common;

use common::*;
use dbb_format::Error;
use dbb_format::dson::{self as D, Morph, PropMesh, Uber};
use dbb_format::num::{Float, Int, Num};
use dbb_format::schema;
use dbb_format::value::{Dict, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::io::Read;
use std::path::{MAIN_SEPARATOR, PathBuf};
use std::sync::LazyLock;

const G9_GEOMETRY: &str = "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9-1";

// Key sets seen in Genesis 9 morph assets and pose presets that Daz Studio ships (2026-12-04, FORMAT.md).
const DSF_TOP: &[&str] = &["file_version", "asset_info", "modifier_library", "scene"];
const ASSET_INFO: &[&str] = &["id", "type", "contributor", "revision", "modified"];
const MODIFIER: &[&str] = &["id", "name", "parent", "presentation", "channel", "group", "morph"];
const PRESENTATION: &[&str] = &["type", "label", "description", "icon_large", "colors"];
const CHANNEL_REQUIRED: &[&str] =
    &["id", "type", "name", "label", "value", "min", "max", "clamped", "display_as_percent", "step_size"];

fn keys(v: &Value) -> BTreeSet<String> {
    v.as_dict().unwrap_or_else(|| panic!("not a dict: {v:?}")).keys().map(str::to_string).collect()
}

fn set_of(xs: &[&str]) -> BTreeSet<String> {
    xs.iter().map(|s| s.to_string()).collect()
}

fn dson_error<T: std::fmt::Debug>(r: dbb_format::Result<T>) {
    assert!(matches!(r, Err(Error::Dson(_))), "not a DsonError: {r:?}");
}

/// `(rotation|translation|scale)/(x|y|z|general)/value`
fn channel_tail(s: &str) -> bool {
    let mut parts = s.split('/');
    let (Some(c), Some(a), Some("value"), None) = (parts.next(), parts.next(), parts.next(), parts.next()) else {
        return false;
    };
    ["rotation", "translation", "scale"].contains(&c) && ["x", "y", "z", "general"].contains(&a)
}

/// `^name://@selection/[^:/?#]+:\?(rotation|translation|scale)/(x|y|z|general)/value$`
fn bone_url(u: &str) -> bool {
    let Some(rest) = u.strip_prefix("name://@selection/") else { return false };
    let Some((name, tail)) = rest.split_once(":?") else { return false };
    !name.is_empty() && !name.contains([':', '/', '?', '#']) && channel_tail(tail)
}

/// `^name://@selection:\?(rotation|translation|scale)/(x|y|z|general)/value$`
fn figure_url(u: &str) -> bool {
    u.strip_prefix("name://@selection:?").is_some_and(channel_tail)
}

/// `^name://@selection#[A-Za-z0-9_.~%-]+:\?value/value$`
fn morph_url(u: &str) -> bool {
    let Some(name) = u.strip_prefix("name://@selection#").and_then(|r| r.strip_suffix(":?value/value")) else {
        return false;
    };
    !name.is_empty() && name.chars().all(|c| c.is_ascii_alphanumeric() || "_.~%-".contains(c))
}

fn author() -> Value {
    Value::str(D::DEFAULT_AUTHOR)
}

/// A folder of its own under the system's temporary folder, empty
fn tmp(test: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("dbb-format-dson-{}-{test}", std::process::id()));
    let _ = std::fs::remove_dir_all(&dir);
    std::fs::create_dir_all(&dir).unwrap();
    dir
}

fn text(p: &std::path::Path) -> String {
    p.to_str().unwrap().to_string()
}

fn join(folder: &str, parts: &[&str]) -> String {
    let sep = MAIN_SEPARATOR.to_string();
    std::iter::once(folder.trim_end_matches(MAIN_SEPARATOR).to_string()).chain(parts.iter().map(|p| p.to_string())).collect::<Vec<_>>().join(&sep)
}

// ------------------------------------------------------------------ UrlTest

#[test]
fn quote_like_daz() {
    assert_eq!(D::quote("/data/Daz 3D/Genesis 9/Base/Genesis9.dsf"), "/data/Daz%203D/Genesis%209/Base/Genesis9.dsf");
    assert_eq!(D::split_url(G9_GEOMETRY), ("/data/Daz 3D/Genesis 9/Base/Genesis9.dsf".to_string(), "Genesis9-1".to_string()));
    // urllib.parse.quote's safe set ("/" and "_.-~") and its UTF-8 escapes; unquote reverses them
    assert_eq!(D::quote("a b#c?d&é~_.-/"), "a%20b%23c%3Fd%26%C3%A9~_.-/");
    assert_eq!(D::unquote("a%20b%23c%3Fd%26%C3%A9~"), "a b#c?d&é~");
}

#[test]
fn morph_location() {
    let content = join("C:", &["Content"]);
    let (path, asset_id) = D::morph_asset_location(&content, G9_GEOMETRY, &Value::str("MyBulge"), &author(), None).unwrap();
    assert_eq!(path, join(&content, &["data", "Daz 3D", "Genesis 9", "Base", "Morphs", "DazBlenderBridge", "MyBulge.dsf"]));
    assert_eq!(asset_id, "/data/Daz%203D/Genesis%209/Base/Morphs/DazBlenderBridge/MyBulge.dsf");
}

#[test]
fn bad_names_and_urls() {
    for name in ["my morph", "../x", "", "a/b", "é"] {
        dson_error(D::morph_asset_location("C:/c", G9_GEOMETRY, &Value::str(name), &author(), None));
    }
    for a in ["..", "a/b", " lead", "trail."] {
        dson_error(D::morph_asset_location("C:/c", G9_GEOMETRY, &Value::str("Ok"), &Value::str(a), None));
    }
    for url in ["/data/x.dsf", "/Runtime/x.dsf#a", "/data/x.duf#a", "Genesis9-1"] {
        dson_error(D::morph_asset_location("C:/c", url, &Value::str("Ok"), &author(), None));
    }
    // negative control: the same call with good names and a good URL passes
    assert!(D::morph_asset_location("C:/c", G9_GEOMETRY, &Value::str("Ok"), &Value::str("My Folder"), None).is_ok());
}

#[test]
fn content_asset_id() {
    let dir = tmp("content_asset_id");
    let root = text(&dir);
    let path = join(&root, &["People", "My Poses", "Bend.duf"]);
    assert_eq!(D::content_asset_id(&root, &path).unwrap(), "/People/My%20Poses/Bend.duf");
    dson_error(D::content_asset_id(&join(&root, &["People"]), &join(&root, &["Other", "x.duf"])));
    let _ = std::fs::remove_dir_all(dir);
}

#[test]
fn file_url() {
    // a Windows path with a drive stays what it is on any system (CI runs on Linux, plan item 16.1)
    assert_eq!(D::file_url("C:/Tex/a b.png").unwrap(), "/C%3A/Tex/a%20b.png");
    assert_eq!(D::file_url("C:\\Tex\\sub\\..\\x.png").unwrap(), "/C%3A/Tex/x.png");
    let dir = std::env::temp_dir();
    let here = join(&text(&dir), &["t.png"]);
    let want = format!("/{}", D::quote(here.replace('\\', "/").trim_start_matches('/')));
    assert_eq!(D::file_url(&here).unwrap(), want);
}

// ------------------------------------------------------------------ DeltaTest

fn points(rows: &[[f64; 3]]) -> Vec<[Num; 3]> {
    rows.iter().map(|r| f(*r)).collect()
}

#[test]
fn sparse_and_threshold() {
    let base = vec![i([0, 0, 0]), i([1, 1, 1]), i([2, 2, 2])];
    let edited = vec![i([0, 0, 0]), [Int(1), Float(1.5), Int(1)], [Int(2), Int(2), Float(2.0 + 1e-7)]];
    let got = D::compute_deltas(&base, &edited, Float(D::DELTA_THRESHOLD)).unwrap();
    assert_eq!(got.len(), 1);
    assert_eq!((got[0].0, fs(&got[0].1)), (1, vec![0.0, 0.5, 0.0]));
}

#[test]
fn vertex_count_mismatch() {
    let r = D::compute_deltas(&points(&[[0.0; 3]; 4]), &points(&[[0.0; 3]; 5]), Float(D::DELTA_THRESHOLD));
    let Err(Error::MorphMismatch(m)) = r else { panic!("not a MorphMismatch: {r:?}") };
    assert!(m.contains("5 vertices but the original has 4"), "{m}");
}

fn faces_of(v: &Value) -> Vec<Vec<i64>> {
    v.as_list().unwrap().iter().map(|f| f.as_list().unwrap().iter().map(|x| x.as_int().unwrap()).collect()).collect()
}

#[test]
fn topology_fingerprint() {
    let faces = faces_of(get(&sample("dson", "cube_figure()"), "mesh/faces"));
    let fp = D::topology_fingerprint(12, &faces).unwrap();
    assert!(fp.len() == 40 && fp.chars().all(|c| c.is_ascii_digit() || ('a'..='f').contains(&c)), "{fp}");
    // renumbered vertices, another face order, a rotated face start, another count: all differ
    let swapped: Vec<Vec<i64>> = faces.iter().map(|f| f.iter().map(|&v| [1, 0].get(v as usize).copied().unwrap_or(v)).collect()).collect();
    assert_ne!(fp, D::topology_fingerprint(12, &swapped).unwrap());
    let reversed: Vec<Vec<i64>> = faces.iter().rev().cloned().collect();
    assert_ne!(fp, D::topology_fingerprint(12, &reversed).unwrap());
    let mut rotated = faces.clone();
    rotated[0].rotate_left(1);
    assert_ne!(fp, D::topology_fingerprint(12, &rotated).unwrap());
    assert_ne!(fp, D::topology_fingerprint(13, &faces).unwrap());
    // a split face with the same flat index list must not collide
    assert_ne!(D::topology_fingerprint(4, &[vec![0, 1, 2, 3]]).unwrap(), D::topology_fingerprint(4, &[vec![0, 1], vec![2, 3]]).unwrap());
    // what Python's array("i") and hashlib made (importers stored these): the same bytes, the same SHA-1
    assert_eq!(D::topology_fingerprint(4, &[vec![0, 1, 2, 3]]).unwrap(), "2da70f04036b5e09eab85de62b38980592a308cb");
    assert!(matches!(D::topology_fingerprint(1 << 31, &[]), Err(Error::Overflow(_))));
}

// ------------------------------------------------------------------ MorphAssetTest

struct MorphArgs {
    name: Value,
    group: Value,
    deltas: Vec<Value>,
    min_value: Value,
    max_value: Value,
}

impl Default for MorphArgs {
    fn default() -> Self {
        MorphArgs {
            name: Value::str("M"),
            group: Value::str("/Morphs/Custom"),
            deltas: vec![j("[3, 0.0, 0.1, 0.0]")],
            min_value: Value::Float(0.0),
            max_value: Value::Float(1.0),
        }
    }
}

fn make_morph(a: MorphArgs) -> dbb_format::Result<Value> {
    let (asset_id, geometry_url, label) = (Value::str("/data/x/Morphs/A/M.dsf"), Value::str(G9_GEOMETRY), Value::str("My Morph"));
    let (vertex_count, author, modified) = (Value::Int(25182), author(), Value::str("2026-12-04T00:00:00Z"));
    let m = Morph {
        asset_id: &asset_id,
        geometry_url: &geometry_url,
        name: &a.name,
        label: &label,
        group: &a.group,
        vertex_count: &vertex_count,
        min_value: &a.min_value,
        max_value: &a.max_value,
        author: &author,
        modified: &modified,
    };
    D::morph_dsf(&m, &a.deltas)
}

#[test]
fn morph_shape_matches_daz_files() {
    let d = make_morph(MorphArgs::default()).unwrap();
    assert_eq!(keys(&d), set_of(DSF_TOP));
    assert_eq!(get(&d, "file_version").as_str(), Some("0.6.1.0"));
    assert_eq!(keys(get(&d, "asset_info")), set_of(ASSET_INFO));
    assert_eq!(get(&d, "asset_info/type").as_str(), Some("modifier"));
    assert_eq!(get(&d, "modifier_library").len(), 1);
    let m = get(&d, "modifier_library/0");
    assert_eq!(keys(m), set_of(MODIFIER));
    assert_eq!(get(m, "parent").as_str(), Some(G9_GEOMETRY));
    assert_eq!(keys(get(m, "presentation")), set_of(PRESENTATION));
    assert_eq!(get(m, "presentation/type").as_str(), Some("Modifier/Shape"));
    assert!(set_of(CHANNEL_REQUIRED).is_subset(&keys(get(m, "channel"))));
    assert_eq!(get(m, "channel/id").as_str(), Some("value"));
    assert!(get(m, "morph").py_eq(&j(r#"{"vertex_count": 25182, "deltas": {"count": 1, "values": [[3, 0.0, 0.1, 0.0]]}}"#)));
    // the instance id differs from the library id ("<name>-1", as in Daz's Genesis 9 morphs, rechecked 2026-12-05): the
    // same id twice makes Daz report "Duplicate id" and drop the modifier when merging the file
    assert!(get(&d, "scene").py_eq(&j(r##"{"modifiers": [{"id": "M-1", "url": "#M"}]}"##)));
}

#[test]
fn morph_bad_input() {
    dson_error(make_morph(MorphArgs { name: Value::str("bad name"), ..Default::default() }));
    dson_error(make_morph(MorphArgs { group: Value::str("Morphs"), ..Default::default() }));
    dson_error(make_morph(MorphArgs { deltas: vec![j("[25182, 0, 0, 0]")], ..Default::default() }));
    let nan = Value::List(vec![Value::Int(0), Value::Float(f64::NAN), Value::Int(0), Value::Int(0)]);
    dson_error(make_morph(MorphArgs { deltas: vec![nan], ..Default::default() }));
    dson_error(make_morph(MorphArgs { min_value: Value::Float(1.0), max_value: Value::Float(0.0), ..Default::default() }));
    // as Python compared them: a delta index that is no number is a TypeError, its message Python's
    let r = make_morph(MorphArgs { deltas: vec![j(r#"["0", 0.1, 0, 0]"#)], ..Default::default() });
    let Err(Error::Type(m)) = r else { panic!("{r:?}") };
    assert_eq!(m, "'<=' not supported between instances of 'int' and 'str'");
}

#[test]
fn morph_write_and_read() {
    let d = make_morph(MorphArgs::default()).unwrap();
    let dir = tmp("write_and_read");
    for compress in [false, true] {
        let path = join(&text(&dir), &["sub", &format!("m{}.dsf", compress as i32)]);
        D::write_dson(&path, &d, compress).unwrap();
        let raw = std::fs::read(&path).unwrap();
        assert_eq!(raw.starts_with(&[0x1f, 0x8b]), compress);
        assert!(D::read_dson(&path).unwrap().py_eq(&d));
    }
    // gzip output is reproducible: no timestamp, the header Python's gzip.compress(raw, mtime=0) wrote at level 9
    let path = join(&text(&dir), &["sub", "m1.dsf"]);
    let raw = std::fs::read(&path).unwrap();
    assert_eq!(&raw[..10], &[0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 2, 255]);
    let mut out = String::new();
    flate2::read::GzDecoder::new(raw.as_slice()).read_to_string(&mut out).unwrap();
    assert!(out.starts_with(r#"{"file_version":"#), "{}", &out[..40]);
    D::write_dson(&path, &d, true).unwrap();
    assert_eq!(std::fs::read(&path).unwrap(), raw);
    let _ = std::fs::remove_dir_all(dir);
}

// ------------------------------------------------------------------ PoseTest

fn anims(d: &Value) -> Vec<Value> {
    get(d, "scene/animations").as_list().unwrap().clone()
}

fn url_of(a: &Value) -> String {
    get(a, "url").as_str().unwrap().to_string()
}

#[test]
fn pose_urls_and_keys() {
    let fig = sample("dson", "cube_figure()");
    let pose = get(&fig, "pose").as_list().unwrap().clone();
    let d = D::pose_duf(
        &Value::str("/People/P/Bend.duf"),
        &pose,
        Some(&j(r#"{"rotation": [0, 90, 0]}"#)),
        Some(&j(r#"{"Stretch": 0.25, "Manic EF 01": 1.0}"#)),
        &author(),
        &Value::str("2026-12-04T00:00:00Z"),
    )
    .unwrap();
    assert_eq!(get(&d, "file_version").as_str(), Some("0.6.0.0"));
    assert_eq!(keys(get(&d, "asset_info")), set_of(ASSET_INFO));
    assert_eq!(get(&d, "asset_info/type").as_str(), Some("preset_pose"));
    let anims = anims(&d);
    // per bone: 3 rotation + 3 translation + 3 scale + general scale
    assert_eq!(anims.len(), 3 + pose.len() * 10 + 2);
    for a in &anims {
        let u = url_of(a);
        assert!(bone_url(&u) || figure_url(&u) || morph_url(&u), "{u}");
        assert_eq!(get(a, "keys").len(), 1);
        assert!(get(a, "keys/0/0").py_eq(&Value::Int(0)));
    }
    let value = |u: &str| get(anims.iter().find(|a| url_of(a) == u).unwrap_or_else(|| panic!("no {u}")), "keys/0/1").clone();
    assert!(value("name://@selection/upper:?rotation/x/value").py_eq(&Value::Float(30.0)));
    assert!(value("name://@selection:?rotation/y/value").py_eq(&Value::Int(90)));
    assert!(value("name://@selection#Stretch:?value/value").py_eq(&Value::Float(0.25)));
    // encoded as in Genesis 9's own expression presets (People/Genesis 9/Expressions, read 2026-12-06)
    assert!(value("name://@selection#Manic%20EF%2001:?value/value").py_eq(&Value::Float(1.0)));
    assert!(value("name://@selection/lower:?scale/general/value").py_eq(&Value::Float(1.0)));
    // negative control: the URL checks refuse what Daz would not take
    assert!(!bone_url("name://@selection/a:b:?rotation/x/value") && !figure_url("name://@selection:?rotation/w/value"));
    assert!(!morph_url("name://@selection#a b:?value/value"));
}

/// `{key: value}` (any key: `set` splits paths at "/")
fn one(key: &str, value: Value) -> Value {
    let mut d = Dict::new();
    d.insert(key, value);
    Value::Dict(d)
}

fn pose_duf(bones: &[Value], morphs: Option<&Value>) -> dbb_format::Result<Value> {
    D::pose_duf(&Value::str("/p.duf"), bones, None, morphs, &author(), &Value::Null)
}

#[test]
fn pose_bad_input() {
    dson_error(pose_duf(&[j(r#"{"bone": "a:b", "rotation": [0, 0, 0]}"#)], None));
    let inf = Value::List(vec![Value::Int(0), Value::Float(f64::INFINITY), Value::Int(0)]);
    let mut b = j(r#"{"bone": "a"}"#);
    set(&mut b, "rotation", inf);
    dson_error(pose_duf(&[b], None));
    for name in ["", " ", "a:b", "a/b", "a?b", "a#b", "a\nb"] {
        dson_error(pose_duf(&[], Some(&one(name, Value::Float(1.0)))));
    }
}

// ------------------------------------------------------------------ ShapePresetTest: plan item 21.2c, shaped as the
// shape presets Daz Studio saves (file_version 0.6.0.0, asset_info type preset_shape, scene.animations of modifier
// values only, keys [[0, value]], 0 values included; read only from Genesis 3 Female character shape presets in the
// user's library, 2026-12-11)

fn shape_duf(morphs: &Value) -> dbb_format::Result<Value> {
    D::shape_duf(&Value::str("/People/P/Shapes/A/P%20shape.duf"), morphs, &author(), &Value::str("2026-12-11T00:00:00Z"))
}

#[test]
fn shape_preset() {
    let d = shape_duf(&j(r#"{"Tall": 0.5, "Wide Hips": 0.0, "Size": -0.25}"#)).unwrap();
    assert_eq!(keys(&d), set_of(&["file_version", "asset_info", "scene"]));
    assert_eq!(get(&d, "file_version").as_str(), Some("0.6.0.0"));
    assert_eq!(keys(get(&d, "asset_info")), set_of(ASSET_INFO));
    assert_eq!(get(&d, "asset_info/type").as_str(), Some("preset_shape"));
    assert_eq!(keys(get(&d, "scene")), set_of(&["animations"]));
    let mut got = BTreeMap::new();
    for a in anims(&d) {
        assert_eq!(keys(&a), set_of(&["url", "keys"]));
        assert!(morph_url(&url_of(&a)), "{}", url_of(&a));
        assert_eq!(get(&a, "keys").len(), 1);
        assert!(get(&a, "keys/0/0").py_eq(&Value::Int(0)));
        got.insert(url_of(&a), get(&a, "keys/0/1").num().unwrap().f());
    }
    let want: BTreeMap<String, f64> = [
        ("name://@selection#Tall:?value/value", 0.5),
        ("name://@selection#Wide%20Hips:?value/value", 0.0),
        ("name://@selection#Size:?value/value", -0.25),
    ]
    .into_iter()
    .map(|(k, v)| (k.to_string(), v))
    .collect();
    assert_eq!(got, want);
}

#[test]
fn shape_bad_input() {
    dson_error(shape_duf(&j("{}")));
    for name in ["", "a:b", "a#b"] {
        dson_error(shape_duf(&one(name, Value::Float(1.0))));
    }
    dson_error(shape_duf(&one("Tall", Value::Float(f64::NAN))));
}

// ------------------------------------------------------------------ AnimatedPoseTest: plan item 10.2 (spec/FORMAT.md
// "Animation"): one key per frame at frame / fps, one key for a constant

fn frames(count: i64, start: i64) -> Vec<Value> {
    (0..count)
        .map(|k| {
            let f = (start + k) as f64;
            let mut fr = j(r#"{"bones": [{"bone": "lower", "rotation": [0.0, 0.0, 0.0], "translation": [0.0, 0.0, 0.0],
                "scale": [1.0, 1.0, 1.0], "general_scale": 1.0}], "figure": {"rotation": [0.0, 0.0, 0.0],
                "translation": [0.0, 0.0, 0.0], "scale": [1.0, 1.0, 1.0], "general_scale": 1.0},
                "morphs": {"Smile": 0.0, "Happy": 0.0}}"#);
            set(&mut fr, "bones/0/rotation/1", Value::Float(10.0 * f));
            set(&mut fr, "figure/translation/0", Value::Float(2.0 * f));
            set(&mut fr, "morphs/Smile", Value::Float(0.5 + 1e-9 * f));
            set(&mut fr, "morphs/Happy", Value::Float(0.1 * f));
            fr
        })
        .collect()
}

fn animated(frames: &[Value], fps: Value, start: Num) -> dbb_format::Result<Value> {
    D::animated_pose_duf(&Value::str("/p.duf"), frames, &fps, start, &author(), &Value::str("2026-12-07T00:00:00Z"))
}

fn floats(xs: &[[f64; 2]]) -> Value {
    Value::List(xs.iter().map(|k| Value::List(vec![Value::Float(k[0]), Value::Float(k[1])])).collect())
}

#[test]
fn animated_keys() {
    let d = animated(&frames(4, 3), Value::Float(24.0), Int(3)).unwrap();
    assert_eq!(get(&d, "asset_info/type").as_str(), Some("preset_pose"));
    let all = anims(&d);
    let keys_of = |u: &str| get(all.iter().find(|a| url_of(a) == u).unwrap_or_else(|| panic!("no {u}")), "keys").clone();
    assert_eq!(all.len(), 10 + 10 + 2);
    let times = [3.0 / 24.0, 4.0 / 24.0, 5.0 / 24.0, 6.0 / 24.0];
    let series = |per: f64| floats(&std::array::from_fn::<_, 4, _>(|k| [times[k], per * (3 + k) as f64]));
    assert!(keys_of("name://@selection/lower:?rotation/y/value").py_eq(&series(10.0)));
    assert!(keys_of("name://@selection:?translation/x/value").py_eq(&series(2.0)));
    assert!(get(&keys_of("name://@selection#Happy:?value/value"), "1").py_eq(&floats(&[[times[1], 0.1 * 4.0]]).items()[0]));
    // constant (within CONSTANT_TOLERANCE): one key at the first frame
    assert!(keys_of("name://@selection/lower:?rotation/x/value").py_eq(&floats(&[[times[0], 0.0]])));
    assert!(keys_of("name://@selection#Smile:?value/value").py_eq(&floats(&[[times[0], 0.5 + 3e-9]])));
    // the same properties and order as a single pose of the first frame
    let first = &frames(1, 3)[0];
    let single = D::pose_duf(
        &Value::str("/p.duf"),
        get(first, "bones").as_list().unwrap(),
        Some(get(first, "figure")),
        Some(get(first, "morphs")),
        &author(),
        &Value::Null,
    )
    .unwrap();
    assert_eq!(all.iter().map(url_of).collect::<Vec<_>>(), anims(&single).iter().map(url_of).collect::<Vec<_>>());
}

#[test]
fn animated_one_frame() {
    let d = animated(&frames(1, 0), Value::Float(30.0), Int(0)).unwrap();
    assert!(anims(&d).iter().all(|a| get(a, "keys").len() == 1 && get(a, "keys/0/0").py_eq(&Value::Float(0.0))));
}

#[test]
fn animated_bad_input() {
    dson_error(animated(&[], Value::Float(30.0), Int(0)));
    for fps in [Value::Int(0), Value::Float(-24.0), Value::Float(f64::NAN), Value::str("24")] {
        dson_error(animated(&frames(2, 0), fps, Int(0)));
    }
    let mut fr = frames(3, 0);
    dict(&mut fr[2], "morphs").0.retain(|(k, _)| k != "Happy");
    dson_error(animated(&fr, Value::Float(30.0), Int(0)));
    let mut fr = frames(3, 0);
    set(&mut fr[1], "bones/0/rotation/1", Value::Float(f64::NAN));
    dson_error(animated(&fr, Value::Float(30.0), Int(0)));
}

#[test]
fn shown_values() {
    // plan item 17.2: what Daz shows where it differs from the own values, per frame or one for all frames
    let mut shown = frames(3, 0);
    let mut own = frames(3, 0);
    for k in 0..3 {
        set(&mut shown[k], "bones/0/rotation/0", Value::Float(-3.0)); // a constant formula part
        set(&mut shown[k], "bones/0/rotation/2", Value::Float(5.0 + k as f64)); // a part that changes
        let o = 5.0 + if k < 2 { k as f64 } else { 0.0 }; // the same but at the last frame
        set(&mut own[k], "bones/0/rotation/2", Value::Float(o));
    }
    let got: BTreeMap<String, Value> =
        D::shown_values(&shown, &own).unwrap().into_iter().map(|(u, v)| (u, Value::List(v))).collect();
    assert_eq!(got.len(), 2, "{got:?}");
    assert!(got["name://@selection/lower:?rotation/x/value"].py_eq(&j("[-3.0]")));
    assert!(got["name://@selection/lower:?rotation/z/value"].py_eq(&j("[5.0, 6.0, 7.0]")));
    // the figure node's channels count too; a pose the same as its own values has none
    set(&mut own[0], "figure/translation/1", Value::Float(1.0));
    let first = D::shown_values(&shown[..1], &own[..1]).unwrap();
    assert!(first.iter().any(|(u, _)| u == "name://@selection:?translation/y/value"));
    assert!(D::shown_values(&own, &own).unwrap().is_empty());
}

// ------------------------------------------------------------------ PropTest: clothing props (spec/FORMAT.md "DSON
// assets written by Blender to Daz", static prop): the shape of scene files Daz Studio saves with a prop inside, as
// loaded in Daz Studio 6.26 by tests/daz/probe_clothing.dsa

/// A pentagon and a quad sharing the edge 1-2; vertex 1 has another UV in the quad (a seam), vertex 2 the same UV
/// value under another index
fn prop_mesh() -> PropMesh {
    let coords = j("[[0, 0], [0.5, 0], [0.5, 0.5], [0.25, 0.75], [0, 0.5], [0.6, 0], [1, 0], [1, 0.5], [0.5, 0.5]]");
    PropMesh {
        vertices: vec![i([0, 0, 0]), i([2, 0, 0]), i([2, 2, 0]), i([1, 3, 0]), i([0, 2, 0]), i([4, 0, 0]), i([4, 2, 0])],
        faces: vec![vec![0, 1, 2, 3, 4], vec![1, 5, 6, 2]],
        face_groups: vec![Value::str("Shirt")],
        face_group_indices: vec![Value::Int(0), Value::Int(0)],
        face_materials: vec![Value::Int(0), Value::Int(1)],
        uv: Some((Value::str("Blender UVs"), coords.as_list().unwrap().clone(), vec![vec![0, 1, 2, 3, 4], vec![5, 6, 7, 8]])),
        cuts: D::Cuts::new(),
    }
}

/// A quad and a triangle on one edge, 2 m wide, as Blender gives them; `scale` along x.
fn shown(scale: f32, uv: Option<(&str, &[f32])>, slots: &[i32], materials: &[i64]) -> dbb_format::Result<PropMesh> {
    D::shown_mesh(&D::ShownMesh {
        points: &[0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0, 2.0, 0.5, 0.0],
        to_space: [[scale, 0.0, 0.0, 0.25], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, -0.5]],
        starts: &[0, 4],
        corners: &[0, 1, 2, 3, 1, 4, 2],
        triangles: &[0, 1, 2, 0, 2, 3, 4, 5, 6],
        uv,
        slots,
        materials,
        group: "Shirt",
    })
}

const CORNER_UVS: [f32; 14] = [0.0, 0.0, 0.5, 0.0, 0.5, 1.0, 0.0, 1.0, 0.5, -0.0, 1.0, 0.0, 0.5, 1.0];

fn ints(xs: &[Value]) -> Vec<i64> {
    xs.iter().map(|x| x.as_int().unwrap()).collect()
}

#[test]
fn a_shown_mesh_becomes_a_prop() {
    // Blender (x, y, z) in metres is Daz (x, z, -y) in centimetres; the matrix moves it by (0.25, 0, -0.5) m first
    let m = shown(1.0, Some(("Map", &CORNER_UVS)), &[0, 1], &[0, 1]).unwrap();
    let got: Vec<[f64; 3]> = m.vertices.iter().map(|v| v.map(Num::f)).collect();
    assert_eq!(got, [[25.0, -50.0, 0.0], [125.0, -50.0, 0.0], [125.0, 50.0, 0.0], [25.0, 50.0, 0.0], [225.0, -50.0, -50.0]]);
    assert_eq!(m.faces, [vec![0, 1, 2, 3], vec![1, 4, 2]]);
    assert_eq!((ints(&m.face_group_indices), ints(&m.face_materials)), (vec![0, 0], vec![0, 1]));
    assert_eq!(m.face_groups[0].as_str(), Some("Shirt"));
    // corners at one place of the map share a coordinate, -0.0 with 0.0 too
    let (name, coords, at) = m.uv.unwrap();
    assert_eq!((name.as_str(), coords.len(), at), (Some("Map"), 5, vec![vec![0, 1, 2, 3], vec![1, 4, 2]]));
    // a mirroring matrix: x the other way, and every face turned round with its UVs
    let m = shown(-1.0, Some(("Map", &CORNER_UVS)), &[0, 0], &[0]).unwrap();
    assert_eq!(m.vertices[1].map(Num::f), [-75.0, -50.0, 0.0]);
    assert_eq!(m.faces, [vec![3, 2, 1, 0], vec![2, 4, 1]]);
    assert_eq!(m.uv.unwrap().2, [vec![3, 2, 1, 0], vec![2, 4, 1]]);
    // two slots with one material, a slot beyond the last, no UV map
    let m = shown(1.0, None, &[2, 9], &[0, 1, 0]).unwrap();
    assert_eq!((ints(&m.face_materials), m.uv.is_none()), (vec![0, 0], true));
    // what is no number is a coordinate of its own each time
    let mut uv = CORNER_UVS;
    (uv[2], uv[8]) = (f32::NAN, f32::NAN);
    assert_eq!(shown(1.0, Some(("Map", &uv)), &[0, 0], &[0]).unwrap().uv.unwrap().1.len(), 6);
    // a quad and a triangle stay as they are
    assert!(m_of(1.0).cuts.is_empty());
    // arrays that do not belong together
    for bad in [shown(1.0, Some(("Map", &CORNER_UVS[..12])), &[0, 0], &[0]), shown(1.0, None, &[0], &[0]), shown(1.0, None, &[0, 0], &[])] {
        assert!(matches!(bad, Err(Error::Value(_))));
    }
}

fn m_of(scale: f32) -> PropMesh {
    shown(scale, None, &[0, 0], &[0]).unwrap()
}

/// An L of 6 corners, the reflex one at (1, 1); an arrowhead of 4, the reflex one second; a square. `triangles`: as
/// Blender gives them (mesh.loop_triangles)
fn floor(scale: f32, triangles: &[i32]) -> dbb_format::Result<PropMesh> {
    let at = [[0, 0], [2, 0], [2, 1], [1, 1], [1, 2], [0, 2], [4, 0], [5, 1], [6, 0], [5, 3], [8, 0], [9, 0], [9, 1], [8, 1]];
    D::shown_mesh(&D::ShownMesh {
        points: &at.iter().flat_map(|p| [p[0] as f32, p[1] as f32, 0.0]).collect::<Vec<_>>(),
        to_space: [[scale, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0]],
        starts: &[0, 6, 10],
        corners: &(0..14).collect::<Vec<_>>(),
        triangles,
        uv: None,
        slots: &[0, 0, 0],
        materials: &[0],
        group: "Floor",
    })
}

#[test]
fn faces_that_a_fan_does_not_fill_are_cut_as_blender_draws_them() {
    let drawn = [0, 1, 3, 1, 2, 3, 0, 3, 5, 3, 4, 5, 6, 7, 9, 7, 8, 9, 10, 11, 12, 10, 12, 13];
    let materials = [(Value::str("Stone"), D::uber_channels(&Uber::default()))];
    for (scale, sign) in [(1.0, 1.0), (-1.0, -1.0)] {
        let m = floor(scale, &drawn).unwrap();
        let (d, source) = make_prop(&m, &materials).unwrap();
        assert_eq!(source, [0, 0, 0, 0, 1, 1, 2]);
        let mut areas = [0.0; 3];
        for (row, face) in get(&d, "geometry_library/0/polylist/values").as_list().unwrap().iter().zip(source) {
            let row = ints(row.as_list().unwrap());
            // twice the signed area in Daz's plane x, -z, seen from above; each piece the same way round
            let p: Vec<[f64; 2]> = row[2..].iter().map(|&v| [m.vertices[v as usize][0].f(), -m.vertices[v as usize][2].f()]).collect();
            let twice: f64 = (0..p.len()).map(|k| p[k][0] * p[(k + 1) % p.len()][1] - p[(k + 1) % p.len()][0] * p[k][1]).sum();
            assert!(twice > 0.0, "{sign}: {row:?} is turned round");
            areas[face as usize] += twice / 2e4;
        }
        assert_eq!(areas, [3.0, 2.0, 1.0]); // by hand: 4 - 1, 3 - 1, 1
    }
    for bad in [&[0, 1, 6][..], &[0, 1, 99], &[-1, 0, 1]] {
        assert!(matches!(floor(1.0, bad), Err(Error::Value(_))));
    }
}

fn materials() -> Vec<(Value, Value)> {
    let cloth = Uber {
        base_color: vec![0.1, 0.2, 0.6],
        base_image: Value::str("C:/Tex/cloth col.png"),
        roughness: 0.7,
        normal_image: Value::str("C:/Tex/n.png"),
        normal_strength: 0.5,
        ..Default::default()
    };
    vec![(Value::str("Cloth"), D::uber_channels(&cloth)), (Value::str("Trim"), D::uber_channels(&Uber::default()))]
}

fn make_prop(mesh: &PropMesh, materials: &[(Value, Value)]) -> dbb_format::Result<(Value, Vec<i64>)> {
    D::prop_duf(
        &Value::str("/C%3A/Pkg/clothing/Shirt-1.duf"),
        &Value::str("Shirt"),
        &Value::str("Shirt"),
        mesh,
        materials,
        &author(),
        &Value::str("2026-12-05T00:00:00Z"),
    )
}

#[test]
fn prop_split_faces() {
    let (faces, source) = D::split_faces(&[vec![0, 1, 2, 3, 4], vec![1, 5, 6, 2], vec![0, 1, 2]], &D::Cuts::new()).unwrap();
    assert_eq!(faces, vec![vec![0, 1, 2], vec![0, 2, 3], vec![0, 3, 4], vec![1, 5, 6, 2], vec![0, 1, 2]]);
    assert_eq!(source, vec![0, 0, 0, 1, 2]);
    dson_error(D::split_faces(&[vec![0, 1]], &D::Cuts::new()));
    let cuts = D::Cuts::from([(1, vec![[0, 1, 3], [1, 2, 3]])]);
    let (faces, source) = D::split_faces(&[vec![7, 8, 9], vec![1, 5, 6, 2]], &cuts).unwrap();
    assert_eq!((faces, source), (vec![vec![7, 8, 9], vec![1, 5, 2], vec![5, 6, 2]], vec![0, 1, 1]));
}

#[test]
fn prop_shape() {
    let (d, source) = make_prop(&prop_mesh(), &materials()).unwrap();
    assert_eq!(source, vec![0, 0, 0, 1]);
    let top = ["file_version", "asset_info", "geometry_library", "node_library", "material_library", "uv_set_library", "scene"];
    assert_eq!(keys(&d), set_of(&top));
    assert_eq!(get(&d, "asset_info/type").as_str(), Some("scene_subset"));
    assert_eq!(get(&d, "geometry_library").len(), 1);
    let geo = get(&d, "geometry_library/0");
    assert_eq!(get(geo, "id").as_str(), Some("Shirt-geometry"));
    assert!(get(geo, "vertices/count").py_eq(&Value::Int(7)));
    assert!(get(geo, "polylist/values").py_eq(&j("[[0, 0, 0, 1, 2], [0, 0, 0, 2, 3], [0, 0, 0, 3, 4], [0, 1, 1, 5, 6, 2]]")));
    assert!(get(geo, "polygon_material_groups/values").py_eq(&j(r#"["Cloth", "Trim"]"#)));
    assert_eq!(get(geo, "default_uv_set").as_str(), Some("#Shirt-Blender%20UVs-uvs"));
    assert_eq!(get(&d, "node_library").len(), 1);
    let node = get(&d, "node_library/0");
    assert_eq!((get(node, "type").as_str(), get(node, "presentation/type").as_str()), (Some("node"), Some("Prop")));
    let center: Vec<f64> = get(node, "center_point").as_list().unwrap().iter().map(|c| get(c, "value").num().unwrap().f()).collect();
    assert_eq!(center, vec![2.0, 0.0, 0.0]); // bottom centre of the box
    assert_eq!(get(&d, "scene/nodes/0/geometries/0/url").as_str(), Some("#Shirt-geometry"));
    let groups: Vec<Value> = get(&d, "scene/materials").as_list().unwrap().iter().map(|m| get(m, "groups").clone()).collect();
    assert!(Value::List(groups).py_eq(&j(r#"[["Cloth"], ["Trim"]]"#)));
    assert_eq!(get(&d, "scene/uvs/0/parent").as_str(), Some("#Shirt-geometry-1"));
}

#[test]
fn prop_uv_overrides() {
    let d = make_prop(&prop_mesh(), &materials()).unwrap().0;
    assert_eq!(get(&d, "uv_set_library").len(), 1);
    let uv = get(&d, "uv_set_library/0");
    assert!(get(uv, "vertex_count").py_eq(&Value::Int(7)));
    // one UV per vertex (its first corner's), then the seam corner's UV as an override; equal values need none
    let values = get(uv, "uvs/values").as_list().unwrap();
    assert!(Value::List(values[..7].to_vec()).py_eq(&j("[[0, 0], [0.5, 0], [0.5, 0.5], [0.25, 0.75], [0, 0.5], [1, 0], [1, 0.5]]")));
    assert!(Value::List(values[7..].to_vec()).py_eq(&j("[[0.6, 0]]")));
    assert!(get(uv, "polygon_vertex_indices").py_eq(&j("[[3, 1, 7]]")));
}

#[test]
fn prop_materials() {
    let d = make_prop(&prop_mesh(), &materials()).unwrap().0;
    let cloth = get(&d, "material_library/0");
    assert!(get(cloth, "extra/0").py_eq(&j(r#"{"type": "studio/material/uber_iray", "version": "1.1.0.0"}"#)));
    assert!(get(cloth, "diffuse/channel/value").py_eq(&j("[0.1, 0.2, 0.6]")));
    assert_eq!(get(cloth, "diffuse/channel/image_file").as_str(), Some("/C%3A/Tex/cloth%20col.png"));
    let chans = get(cloth, "extra/1/channels").as_list().unwrap();
    let chan = |id: &str| get(chans.iter().find(|c| get(c, "channel/id").as_str() == Some(id)).unwrap(), "channel").clone();
    assert_eq!(get(&chan("Glossy Roughness"), "value").num().unwrap().f(), 0.7);
    assert_eq!(get(&chan("Glossy Layered Weight"), "value").num().unwrap().f(), 1.0);
    assert_eq!(get(&chan("Glossy Reflectivity"), "value").num().unwrap().f(), 0.5);
    assert_eq!(get(&chan("Normal Map"), "value").num().unwrap().f(), 0.5);
    assert_eq!(get(&chan("Normal Map"), "image_file").as_str(), Some("/C%3A/Tex/n.png"));
    let trim = get(&d, "material_library/1/extra/1/channels").as_list().unwrap();
    assert!(!trim.iter().any(|c| get(c, "channel/id").as_str() == Some("Normal Map"))); // only with an image
    let inst = get(&d, "scene/materials/0");
    assert_eq!(
        (get(inst, "id").as_str(), get(inst, "url").as_str(), get(inst, "geometry").as_str()),
        (Some("Shirt-Cloth-material-1"), Some("#Shirt-Cloth-material"), Some("#Shirt-geometry-1"))
    );
}

// Root plan item 133: a material or a UV map may be called as something else in the file is
#[test]
fn ids_are_one_of_a_kind_whatever_things_are_called() {
    let mut mesh = prop_mesh();
    mesh.uv.as_mut().unwrap().0 = Value::str("Shirt");
    for name in ["Shirt", "geometry", "1", "geometry-1", "Shirt-uvs", "Shirt-1"] {
        let mats: Vec<_> = [name, "Trim"].iter().zip(materials()).map(|(n, (_, ch))| (Value::str(*n), ch)).collect();
        let d = make_prop(&mesh, &mats).unwrap().0;
        for scope in [vec!["geometry_library", "node_library", "material_library", "uv_set_library"], vec!["scene/nodes", "scene/materials", "scene/uvs"]] {
            let mut ids: Vec<String> = scope
                .iter()
                .flat_map(|p| get(&d, p).as_list().unwrap().iter().map(|x| get(x, "id").as_str().unwrap().to_string()).collect::<Vec<_>>())
                .collect();
            if scope[0] == "scene/nodes" {
                ids.push(get(&d, "scene/nodes/0/geometries/0/id").as_str().unwrap().to_string());
            }
            assert_eq!(ids.iter().collect::<std::collections::HashSet<_>>().len(), ids.len(), "{name}: {ids:?}");
        }
        assert!(get(&d, "geometry_library/0/polygon_material_groups/values/0").as_str() == Some(name)); // the surface's name stays
    }
}

#[test]
fn prop_without_uvs() {
    let mut mesh = prop_mesh();
    mesh.uv = None;
    let d = make_prop(&mesh, &materials()).unwrap().0;
    assert!(d.get("uv_set_library").is_none());
    assert!(get(&d, "geometry_library/0").get("default_uv_set").is_none());
}

#[test]
fn prop_bad_input() {
    let broken = |change: &dyn Fn(&mut PropMesh)| {
        let mut m = prop_mesh();
        change(&mut m);
        m
    };
    for mesh in [
        broken(&|m| m.faces = vec![vec![0, 1, 7]]),
        broken(&|m| m.faces = vec![vec![0, 1, 1]]),
        broken(&|m| m.face_materials = vec![Value::Int(0), Value::Int(2)]),
        broken(&|m| m.face_group_indices = vec![Value::Int(0)]),
        broken(&|m| m.vertices = vec![[Int(0), Int(0), Float(f64::NAN)]; 7]),
    ] {
        dson_error(make_prop(&mesh, &materials()));
    }
    let same = vec![(Value::str("Cloth"), j("{}")), (Value::str("Cloth"), j("{}"))];
    dson_error(make_prop(&prop_mesh(), &same));
    let two = vec![(Value::str("A"), j("{}")), (Value::str("B"), j("{}"))];
    let r = D::prop_duf(&Value::str("/x.duf"), &Value::str("My Shirt"), &Value::str("My Shirt"), &prop_mesh(), &two, &author(), &Value::Null);
    dson_error(r);
}

// Props with children in one file (plan item 101, spec/FORMAT.md "Props"), as loaded in Daz Studio 6.26 by
// tests/daz/props_g9.dsa

/// The rows of a rigid transform: turned a quarter about Daz's Y, then moved
const TURNED: [[f64; 4]; 3] = [[0.0, 0.0, 1.0, 10.0], [0.0, 1.0, 0.0, 20.0], [-1.0, 0.0, 0.0, 30.0]];

fn make_props(props: &[D::Prop]) -> dbb_format::Result<Value> {
    D::props_duf(&Value::str("/C%3A/Pkg/props/Crate.duf"), props, &author(), &Value::str("2026-12-25T00:00:00Z"))
}

fn prop(name: &str, parent: Option<usize>, matrix: [[f64; 4]; 3]) -> D::Prop<'static> {
    static MESH: LazyLock<PropMesh> = LazyLock::new(prop_mesh);
    D::Prop {
        name: Value::str(name),
        label: Value::str(format!("The {name}")),
        mesh: &MESH,
        materials: materials(),
        parent,
        matrix,
    }
}

#[test]
fn props_tree() {
    let still = [[1.0, 0.0, 0.0, 1.0], [0.0, 1.0, 0.0, 2.0], [0.0, 0.0, 1.0, 3.0]];
    let d = make_props(&[prop("Crate", None, TURNED), prop("Lid", Some(0), still)]).unwrap();
    let ids = |path: &str| -> Vec<String> {
        get(&d, path).as_list().unwrap().iter().map(|x| get(x, "id").as_str().unwrap().to_string()).collect()
    };
    assert_eq!(ids("geometry_library"), ["Crate-geometry", "Lid-geometry"]);
    assert_eq!(ids("node_library"), ["Crate", "Lid"]);
    // both have a material "Cloth" and a UV map "Blender UVs": ids are for the whole file
    assert_eq!(ids("material_library"), ["Crate-Cloth-material", "Crate-Trim-material", "Lid-Cloth-material", "Lid-Trim-material"]);
    assert_eq!(ids("uv_set_library"), ["Crate-Blender UVs-uvs", "Lid-Blender UVs-uvs"]);
    assert_eq!(get(&d, "geometry_library/1/default_uv_set").as_str(), Some("#Lid-Blender%20UVs-uvs"));
    assert_eq!(get(&d, "uv_set_library/1/label").as_str(), Some("Blender UVs"));
    let lid = get(&d, "scene/materials/2");
    assert_eq!(
        (get(lid, "id").as_str(), get(lid, "url").as_str(), get(lid, "geometry").as_str(), get(lid, "uv_set").as_str()),
        (
            Some("Lid-Cloth-material-1"),
            Some("#Lid-Cloth-material"),
            Some("#Lid-geometry-1"),
            Some("#Lid-Blender%20UVs-uvs")
        )
    );
    assert!(get(lid, "groups").py_eq(&j(r#"["Cloth"]"#))); // the surface keeps the material's name
    assert_eq!(get(&d, "scene/uvs/1/parent").as_str(), Some("#Lid-geometry-1"));
    assert_eq!(get(&d, "scene/nodes/1/parent").as_str(), Some("#Crate-1"));
    assert!(get(&d, "scene/nodes/0").get("parent").is_none());
    let triple = |node: i64, key: &str| -> Vec<f64> {
        let path = format!("scene/nodes/{node}/{key}");
        let c = get(&d, &path).as_list().unwrap().clone();
        assert_eq!(c.iter().map(|x| get(x, "id").as_str().unwrap()).collect::<Vec<_>>(), ["x", "y", "z"]);
        c.iter().map(|x| get(x, "current_value").num().unwrap().f()).collect()
    };
    assert_eq!(triple(0, "translation"), [10.0, 20.0, 30.0]);
    assert!(triple(0, "rotation").iter().zip([0.0, 90.0, 0.0]).all(|(a, b)| (a - b).abs() < 1e-9));
    assert_eq!((triple(1, "translation"), triple(1, "rotation")), (vec![1.0, 2.0, 3.0], vec![0.0, 0.0, 0.0]));
    for node in get(&d, "node_library").as_list().unwrap() {
        // the object's origin, not the middle of its bounds
        let center: Vec<f64> =
            get(node, "center_point").as_list().unwrap().iter().map(|c| get(c, "value").num().unwrap().f()).collect();
        assert_eq!(center, vec![0.0, 0.0, 0.0]);
        assert_eq!(get(node, "rotation_order").as_str(), Some("XYZ"));
    }
}

#[test]
fn props_bad_input() {
    let bad = |props: &[D::Prop]| dson_error(make_props(props));
    let still = [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0]];
    bad(&[]);
    bad(&[prop("Crate", None, still), prop("Crate", None, still)]);
    bad(&[prop("Crate", Some(0), still)]); // a parent comes before its children
    bad(&[prop("My Crate", None, still)]);
    let mut scaled = still;
    scaled[0][0] = 2.0;
    bad(&[prop("Crate", None, scaled)]); // the scale belongs into the vertices
    let mut mirrored = still;
    mirrored[0][0] = -1.0;
    bad(&[prop("Crate", None, mirrored)]);
    let mut lost = still;
    lost[1][3] = f64::INFINITY;
    bad(&[prop("Crate", None, lost)]);
}

// ------------------------------------------------------------------ BlenderToDazFlowTest: the way back with the
// generated figure: edited vertices -> .dsf in a content dir -> blender_to_daz manifest

/// Every string of `v` with `from` replaced by `to`
fn replace_all(v: &mut Value, from: &str, to: &str) {
    match v {
        Value::Str(s) => *s = s.replace(from, to),
        Value::List(l) => l.iter_mut().for_each(|x| replace_all(x, from, to)),
        Value::Dict(d) => d.0.iter_mut().for_each(|(_, x)| replace_all(x, from, to)),
        _ => {}
    }
}

#[test]
fn blender_to_daz_flow() {
    let fig = sample("dson", "cube_figure()");
    let base: Vec<[Num; 3]> = get(&fig, "mesh/vertices").as_list().unwrap().iter().map(|v| std::array::from_fn(|k| get(v, &k.to_string()).num().unwrap())).collect();
    let mut edited = base.clone();
    edited[11][2] = edited[11][2] + Float(2.5);
    let dir = tmp("flow");
    let content = text(&dir);
    let url = get(&fig, "source/geometry_url").as_str().unwrap().to_string();
    let (path, asset_id) = D::morph_asset_location(&content, &url, &Value::str("Bulge"), &author(), None).unwrap();
    let deltas: Vec<Value> = D::compute_deltas(&base, &edited, Float(D::DELTA_THRESHOLD))
        .unwrap()
        .into_iter()
        .map(|(i, d)| Value::List(std::iter::once(Value::Int(i)).chain(d.iter().map(|x| match *x { Int(n) => Value::Int(n), Float(v) => Value::Float(v) })).collect()))
        .collect();
    let (asset_id, url, name, group) = (Value::str(asset_id), Value::str(url), Value::str("Bulge"), Value::str("/Morphs/Tests"));
    let (lo, hi, author, modified) = (Value::Float(0.0), Value::Float(1.0), author(), Value::Null);
    let m = Morph {
        asset_id: &asset_id,
        geometry_url: &url,
        name: &name,
        label: &name,
        group: &group,
        vertex_count: get(&fig, "source/vertex_count"),
        min_value: &lo,
        max_value: &hi,
        author: &author,
        modified: &modified,
    };
    let dsf = D::morph_dsf(&m, &deltas).unwrap();
    D::write_dson(&path, &dsf, true).unwrap();
    let loaded = D::read_dson(&path).unwrap();
    assert!(get(&loaded, "modifier_library/0/morph/deltas/values").py_eq(&j("[[11, 0.0, 0.0, 2.5]]")));
    let content_posix = content.replace(MAIN_SEPARATOR, "/");
    let mut manifest = sample("dson", "blender_to_daz_manifest(content)");
    replace_all(&mut manifest, "@CONTENT@", &content_posix);
    set(&mut manifest, "assets/0/path", Value::str(path.replace(MAIN_SEPARATOR, "/")));
    assert_eq!(schema::validate_manifest(&manifest, false).unwrap(), Vec::<String>::new());
    assert!(get(&manifest, "assets/0/path").as_str().unwrap().ends_with("/data/DazBlenderBridge/Tests/Morphs/DazBlenderBridge/Bulge.dsf"));
    let _ = std::fs::remove_dir_all(dir);
}
