// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Read and write exchange packages (spec/FORMAT.md "Package layout"; was `src/dbb_format/package.py`, plan item
//! 29.2). Paths are joined as Python's `os.path.join` joined them ([`crate::join_path`]), so messages name the same
//! paths.

use crate::num::Num;
use crate::value::{Dict, Value, str_list_repr};
use crate::{Error, Result, arrays, hd, join_path, json, pointcache, schema, sliders, strands};

/// A package read: its manifest and its Object records (id -> Object, in manifest order)
#[derive(Clone, Debug)]
pub struct Package {
    pub manifest: Value,
    pub objects: Dict,
}

impl Package {
    /// Objects in manifest order.
    pub fn object_list(&self) -> Vec<&Value> {
        let entries = self.manifest.get("objects").and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
        entries
            .iter()
            .filter_map(|e| e.get("id").and_then(Value::as_str).and_then(|id| self.objects.get(id)))
            .collect()
    }
}

/// A PackageError: the message and every problem found
pub fn error(message: impl Into<String>, errors: Vec<String>) -> Error {
    Error::Package { message: message.into(), errors }
}

/// `os.path.normpath(path)` (ntpath on Windows, posixpath elsewhere)
pub fn normpath(path: &str) -> String {
    if cfg!(windows) { nt_normpath(path) } else { posix_normpath(path) }
}

/// `ntpath.splitroot` of a path already using `\`
pub(crate) fn nt_splitroot(p: &str) -> (&str, &str, &str) {
    let b = p.as_bytes();
    if b.first() == Some(&b'\\') {
        if b.get(1) == Some(&b'\\') {
            let start = if p.len() >= 8 && p[..8].eq_ignore_ascii_case("\\\\?\\UNC\\") { 8 } else { 2 };
            let Some(index) = p[start..].find('\\').map(|i| i + start) else { return (p, "", "") };
            let Some(index2) = p[index + 1..].find('\\').map(|i| i + index + 1) else { return (p, "", "") };
            return (&p[..index2], &p[index2..index2 + 1], &p[index2 + 1..]);
        }
        return ("", &p[..1], &p[1..]);
    }
    if b.get(1) == Some(&b':') && p.is_char_boundary(2) {
        if b.get(2) == Some(&b'\\') {
            return (&p[..2], &p[2..3], &p[3..]);
        }
        return (&p[..2], "", &p[2..]);
    }
    ("", "", p)
}

pub fn nt_normpath(path: &str) -> String {
    let path = path.replace('/', "\\");
    let (drive, root, rest) = nt_splitroot(&path);
    let prefix = format!("{drive}{root}");
    let mut comps: Vec<&str> = rest.split('\\').collect();
    let mut i = 0;
    while i < comps.len() {
        if comps[i].is_empty() || comps[i] == "." {
            comps.remove(i);
        } else if comps[i] == ".." {
            if i > 0 && comps[i - 1] != ".." {
                comps.drain(i - 1..=i);
                i -= 1;
            } else if i == 0 && !root.is_empty() {
                comps.remove(i);
            } else {
                i += 1;
            }
        } else {
            i += 1;
        }
    }
    if prefix.is_empty() && comps.is_empty() {
        comps.push(".");
    }
    format!("{prefix}{}", comps.join("\\"))
}

pub fn posix_normpath(path: &str) -> String {
    if path.is_empty() {
        return ".".into();
    }
    let mut initial = usize::from(path.starts_with('/'));
    if path.starts_with("//") && !path.starts_with("///") {
        initial = 2;
    }
    let mut comps: Vec<&str> = Vec::new();
    for comp in path.split('/') {
        if comp.is_empty() || comp == "." {
            continue;
        }
        if comp != ".." || (initial == 0 && comps.is_empty()) || comps.last() == Some(&"..") {
            comps.push(comp);
        } else if !comps.is_empty() {
            comps.pop();
        }
    }
    let out = format!("{}{}", "/".repeat(initial), comps.join("/"));
    if out.is_empty() { ".".into() } else { out }
}

/// Absolute OS path of a MaterialValue.image: package-relative paths (rule 11) are joined to `folder`.
pub fn resolve_image(folder: &str, image: &str) -> String {
    if schema::absolute(image) {
        return normpath(image);
    }
    let parts: Vec<&str> = image.split('/').collect();
    join_path(folder, &parts)
}

/// Seconds since 1970 as "YYYY-MM-DDTHH:MM:SSZ" (UTC)
pub fn utc_time(secs: i64) -> String {
    let (days, rem) = (secs.div_euclid(86400), secs.rem_euclid(86400));
    // Howard Hinnant's civil_from_days
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", rem / 3600, rem % 3600 / 60, rem % 60)
}

pub fn utc_now() -> String {
    let secs = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_secs() as i64);
    utc_time(secs)
}

/// A Manifest record. `objects` are Object or ObjectEntry records (their `id`, `type`, `label`); `created` is the
/// time now when None or empty.
pub fn new_manifest(
    direction: Value,
    app: Value,
    app_version: Value,
    plugin_version: Value,
    objects: Vec<[Value; 3]>,
    assets: Vec<Value>,
    created: Option<Value>,
) -> Value {
    let mut entries = Vec::with_capacity(objects.len());
    for [id, type_, label] in objects {
        let mut e = Dict::new();
        let file = format!("objects/{}.json", id.py_str());
        e.push("id".into(), id);
        e.push("type".into(), type_);
        e.push("file".into(), Value::Str(file));
        e.push("label".into(), label);
        entries.push(Value::Dict(e));
    }
    let mut generator = Dict::new();
    generator.push("app".into(), app);
    generator.push("app_version".into(), app_version);
    generator.push("plugin_version".into(), plugin_version);
    let mut m = Dict::new();
    m.push("format".into(), Value::str(schema::FORMAT));
    m.push("format_version".into(), Value::str(schema::FORMAT_VERSION));
    m.push("direction".into(), direction);
    m.push("created".into(), created.filter(Value::truthy).unwrap_or_else(|| Value::Str(utc_now())));
    m.push("generator".into(), Value::Dict(generator));
    m.push("units".into(), Value::str("cm"));
    m.push("up_axis".into(), Value::str("Y"));
    m.push("objects".into(), Value::List(entries));
    m.push("assets".into(), Value::List(assets));
    Value::Dict(m)
}

/// The value of a JSON file (PackageError when it is not UTF-8 JSON without NaN and infinities)
pub fn parse_json(data: &[u8], path: &str) -> Result<Value> {
    if data.starts_with(b"\xef\xbb\xbf") {
        return Err(error(format!("{path}: starts with a UTF-8 byte order mark (not allowed)"), Vec::new()));
    }
    let text = std::str::from_utf8(data)
        .map_err(|e| error(format!("{path}: not valid UTF-8 JSON: {}", json::utf8_error(data, &e)), Vec::new()))?;
    let constant = |name: &str| format!("{name} is not allowed in exchange packages");
    json::loads(text, &constant).map_err(|e| error(format!("{path}: not valid UTF-8 JSON: {e}"), Vec::new()))
}

pub fn load_json(path: &str) -> Result<Value> {
    let data = std::fs::read(path).map_err(|e| crate::io_error(e, path))?;
    parse_json(&data, path)
}

/// Writes `data` to `path` through `path + ".tmp"`, replacing what was there
fn write_bytes(data: &[u8], path: &str) -> Result<()> {
    let tmp = format!("{path}.tmp");
    std::fs::write(&tmp, data).map_err(|e| crate::io_error(e, &tmp))?;
    std::fs::rename(&tmp, path).map_err(|e| crate::io_error(e, &tmp))
}

/// Pure ASCII (SPEC "Package layout"): DAZ Script's DzFile handles text as Latin-1.
fn dump_json(data: &Value, path: &str, pretty: bool) -> Result<()> {
    let mut text = json::dumps(data, pretty)?;
    text.push('\n');
    write_bytes(text.as_bytes(), path)
}

fn split(file: &str) -> Vec<&str> {
    file.split('/').collect()
}

/// Validate, then write `manifest` and the Object records (id -> Object) into `folder`. Nothing is written when
/// validation fails.
pub fn write_package(folder: &str, manifest: &Value, mut objects: Dict, strict: bool) -> Result<()> {
    let mut errors = schema::validate_package_data(manifest, &objects, strict)?;
    let entries = manifest.get("objects").and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
    let listed: Vec<Option<&str>> = entries.iter().map(|e| e.get("id").and_then(Value::as_str)).collect();
    let mut extra: Vec<&str> = objects.keys().filter(|k| !listed.contains(&Some(*k))).collect();
    extra.sort_unstable();
    extra.dedup();
    if !extra.is_empty() {
        errors.push(format!("objects not listed in the manifest: {}", str_list_repr(&extra)));
    }
    if !errors.is_empty() {
        return Err(error(format!("refusing to write an invalid package to {folder}"), errors));
    }
    let dir = join_path(folder, &["objects"]);
    std::fs::create_dir_all(&dir).map_err(|e| crate::io_error(e, &dir))?;
    for entry in entries {
        let id = entry.get("id").and_then(Value::as_str).expect("validated");
        let obj = std::mem::replace(objects.get_mut(id).expect("validated"), Value::Null);
        let (record, data) = arrays::encode(obj)?;
        write_bytes(&data, &join_path(folder, &split(&arrays::file_name(id))))?;
        let file = entry.get("file").and_then(Value::as_str).expect("validated");
        dump_json(&record, &join_path(folder, &split(file)), false)?;
    }
    dump_json(manifest, &join_path(folder, &["manifest.json"]), true)
}

/// The Object `object_id` of the package in `folder` with its arrays in place (spec/FORMAT.md "Array files"), not
/// validated. Problems with its array file go into `errors`, or are a PackageError when it is None.
pub fn read_object(folder: &str, object_id: &str, errors: Option<&mut Vec<String>>, strict: bool) -> Result<Value> {
    let json_name = format!("objects/{object_id}.json");
    let path = join_path(folder, &["objects", &format!("{object_id}.json")]);
    let bin_name = arrays::file_name(object_id);
    let bin_path = join_path(folder, &split(&bin_name));
    for (p, name) in [(&path, &json_name), (&bin_path, &bin_name)] {
        if !std::path::Path::new(p).is_file() {
            return Err(error(format!("{folder}: {name} is missing"), Vec::new()));
        }
    }
    let mut rec = load_json(&path)?;
    if !matches!(rec, Value::Dict(_)) {
        return Err(error(format!("{path}: expected an Object record"), Vec::new()));
    }
    let data = std::fs::read(&bin_path).map_err(|e| crate::io_error(e, &bin_path))?;
    let mut own = Vec::new();
    arrays::decode(&mut rec, &data, &format!("objects/{object_id}"), &mut own, strict);
    match errors {
        Some(errors) => errors.extend(own),
        None if !own.is_empty() => return Err(error(format!("{folder}: invalid array file {bin_name}"), own)),
        None => {}
    }
    Ok(rec)
}

/// `rec[key]` as a number of a validated record (0 for anything else)
fn count(rec: &Value, key: &str) -> Num {
    rec.get(key).and_then(Value::num).unwrap_or(Num::Int(0))
}

/// The size of the file at `path`, None when it is not a file
fn file_size(path: &str) -> Result<Option<u64>> {
    let p = std::path::Path::new(path);
    if !p.is_file() {
        return Ok(None);
    }
    Ok(Some(std::fs::metadata(p).map_err(|e| crate::io_error(e, path))?.len()))
}

/// Gives the morphs of an Object the names their shape keys can have: Blender cuts a longer one, and neither a driver nor
/// an update would find the key again. One name gives the same in every record and every package, so what is fitted to a
/// figure still has the figure's names. The user's own sculpts keep theirs, by which Blender knows them.
fn name_shape_keys(obj: &mut Value) {
    fn fit(records: Option<&mut Value>, field: &str, but: &[String]) {
        let Some(Value::List(records)) = records else { return };
        for rec in records {
            if let Some(Value::Str(name)) = rec.as_dict_mut().and_then(|d| d.get_mut(field))
                && !but.contains(name)
            {
                *name = sliders::property_name(name);
            }
        }
    }
    let Some(obj) = obj.as_dict_mut() else { return };
    let sculpts = obj.get("sculpts").and_then(Value::as_list).map_or(&[][..], Vec::as_slice);
    let but: Vec<String> = sculpts.iter().filter_map(|s| s.get("name")?.as_str().map(str::to_string)).collect();
    fit(obj.get_mut("morphs"), "name", &but);
    let channels = obj.get_mut("animation").and_then(Value::as_dict_mut).and_then(|a| a.get_mut("channels"));
    fit(channels, "morph", &but);
}

/// Read and validate a package. Unknown fields are allowed unless `strict`. A morph whose name is too long for a shape
/// key has the name of its key (spec/FORMAT.md "Shapes and morphs").
pub fn read_package(folder: &str, strict: bool) -> Result<Package> {
    let manifest = load_json(&join_path(folder, &["manifest.json"]))?;
    if manifest.get("format").and_then(Value::as_str) != Some(schema::FORMAT) {
        return Err(error(
            format!(
                "{folder}: not an exchange package (manifest.json has no format {})",
                crate::text::repr_str(schema::FORMAT)
            ),
            Vec::new(),
        ));
    }
    let version = manifest.get("format_version");
    if !schema::is_compatible(version.and_then(Value::as_str), schema::FORMAT_VERSION) {
        return Err(error(
            format!(
                "{folder}: format_version {} cannot be read by this plugin (it reads {})",
                version.map_or("None".into(), Value::repr),
                schema::FORMAT_VERSION
            ),
            Vec::new(),
        ));
    }
    let errors = schema::validate_manifest(&manifest, strict)?;
    if !errors.is_empty() {
        return Err(error(format!("{folder}: invalid manifest"), errors));
    }
    let mut objects = Dict::new();
    let mut errors = Vec::new();
    for entry in manifest.get("objects").and_then(Value::as_list).expect("validated") {
        let id = entry.get("id").and_then(Value::as_str).expect("validated");
        let obj = read_object(folder, id, Some(&mut errors), strict)?;
        objects.insert(id, obj);
    }
    errors.extend(schema::validate_package_data(&manifest, &objects, strict)?);
    // records that failed validation are skipped here (the old code raised a TypeError or KeyError on some)
    let file_of = |rec: &Value| rec.get("file").and_then(Value::as_str).map(str::to_string);
    for (oid, obj) in objects.iter() {
        // rule 18: the strand file is there with the size its record says
        let Some(rec) = obj.get_some("strands") else { continue };
        let Some(file) = file_of(rec) else { continue };
        let want = strands::file_size(count(rec, "strand_count"), count(rec, "point_count"));
        match file_size(&join_path(folder, &split(&file)))? {
            None => errors.push(format!("objects/{oid}.strands.file: {file} is missing")),
            Some(n) if Num::Int(n as i64) != want => {
                errors.push(format!("objects/{oid}.strands.file: {n} bytes, expected {}", want.py_str()));
            }
            Some(_) => {}
        }
    }
    for (oid, obj) in objects.iter() {
        // rule 19: the HD file is there with the size its record says
        let Some(rec) = obj.get_some("hd") else { continue };
        let Some(file) = file_of(rec) else { continue };
        let want = hd::file_size(count(rec, "vertex_count"));
        match file_size(&join_path(folder, &split(&file)))? {
            None => errors.push(format!("objects/{oid}.hd.file: {file} is missing")),
            Some(n) if Num::Int(n as i64) != want => {
                errors.push(format!("objects/{oid}.hd.file: {n} bytes, expected {}", want.py_str()));
            }
            Some(_) => {}
        }
    }
    for (oid, obj) in objects.iter() {
        // rule 23: the PC2 file is there with the header and size its record says
        let Some(rec @ Value::Dict(_)) = obj.get("cache") else { continue };
        let Some(file) = file_of(rec) else { continue };
        let null = Value::Null;
        let (n, frames) = (rec.get("vertex_count").unwrap_or(&null), rec.get("frame_count").unwrap_or(&null));
        if let Some(problem) = pointcache::check_file(&join_path(folder, &split(&file)), &file, n, frames)? {
            errors.push(format!("objects/{oid}.cache.file: {problem}"));
        }
    }
    if !errors.is_empty() {
        return Err(error(format!("{folder}: invalid package"), errors));
    }
    for (_, obj) in &mut objects.0 {
        name_shape_keys(obj);
    }
    Ok(Package { manifest, objects })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_as_python_normalizes_them() {
        for (p, want) in [
            ("C:/Users/x/../y/./t.png", "C:\\Users\\y\\t.png"),
            ("C:/a//b/", "C:\\a\\b"),
            ("/a/b", "\\a\\b"),
            ("C:/../a", "C:\\a"),
            ("//server/share/x/../y", "\\\\server\\share\\y"),
            ("//server", "\\\\server"),
            ("a/../..", ".."),
            ("", "."),
        ] {
            assert_eq!(nt_normpath(p), want, "{p}");
        }
        for (p, want) in [("/a/b/../c", "/a/c"), ("//a/./b", "//a/b"), ("///a", "/a"), ("a/../..", ".."), ("", "."), ("/..", "/")] {
            assert_eq!(posix_normpath(p), want, "{p}");
        }
    }

    #[test]
    fn utc_times() {
        assert_eq!(utc_time(0), "1970-01-01T00:00:00Z");
        assert_eq!(utc_time(951_782_400), "2000-02-29T00:00:00Z");
        assert_eq!(utc_time(1_797_551_999), "2026-12-17T23:59:59Z");
        let now = utc_now();
        assert!(schema::created_ok(&now), "{now}");
    }

    #[test]
    fn json_files() {
        let e = parse_json(b"\xef\xbb\xbf{}", "p").unwrap_err().to_string();
        assert_eq!(e, "p: starts with a UTF-8 byte order mark (not allowed)");
        let e = parse_json(b"{\"a\": NaN}", "p").unwrap_err().to_string();
        assert_eq!(e, "p: not valid UTF-8 JSON: NaN is not allowed in exchange packages");
        let e = parse_json(b"[\xff]", "p").unwrap_err().to_string();
        assert_eq!(e, "p: not valid UTF-8 JSON: 'utf-8' codec can't decode byte 0xff in position 1: invalid start byte");
        let e = parse_json("[".repeat(20_000).as_bytes(), "p").unwrap_err().to_string();
        assert_eq!(e, "p: not valid UTF-8 JSON: Nested more than 128 levels deep: line 1 column 129 (char 128)");
    }
}
