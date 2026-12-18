// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the live checks (`cargo xtask accept`, plan item 37) share: Python's reading of JSON values, the tool
//! results' text and images, rule S20's lean results, and the record of checks each run writes. Ported from
//! tests/mcp_client.py and the drivers' Run classes; the MCP client is `client`, Blender runs are `blender`.
//! Every live check is heavy: one at a time, never in a subagent (AGENTS.md).

pub mod blender;
pub mod client;
pub mod long_call;

use serde_json::{Map, Value, json};
use std::cmp::Ordering;
use std::fs;
use std::io::Read;
use std::path::Path;
use std::time::{Duration, Instant};

/// Python's truth value of a JSON value: null, false, 0, "", [] and {} are false.
pub fn truthy(v: &Value) -> bool {
    match v {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().is_some_and(|x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// A number as Python reads it (True is 1).
fn number(v: &Value) -> Option<f64> {
    match v {
        Value::Number(n) => n.as_f64(),
        Value::Bool(b) => Some(f64::from(u8::from(*b))),
        _ => None,
    }
}

/// Python's == between JSON values: numbers by value (1 == 1.0, True == 1), objects whatever their key order.
pub fn py_eq(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| py_eq(p, q)),
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| py_eq(v, w)))
        }
        (Value::Null, Value::Null) => true,
        (Value::String(x), Value::String(y)) => x == y,
        (Value::Bool(x), Value::Bool(y)) => x == y,
        _ => matches!((number(a), number(b)), (Some(x), Some(y)) if x == y),
    }
}

/// `v[key]` as Python's subscript: a missing key ends the run (Python's KeyError) instead of reading as null.
pub fn at<'a>(v: &'a Value, key: &str) -> &'a Value {
    v.get(key).unwrap_or_else(|| panic!("no {key:?} in {}", clip(&v.to_string(), 600)))
}

/// `v[i]` of a list as Python's subscript: past the end ends the run (Python's IndexError).
pub fn nth(v: &Value, i: usize) -> &Value {
    v.get(i).unwrap_or_else(|| panic!("no item {i} in {}", clip(&v.to_string(), 600)))
}

/// Python's `v.get(key)`: None (null) when it is not there, or when `v` is not a dict.
pub fn get(v: &Value, key: &str) -> Value {
    v.get(key).cloned().unwrap_or(Value::Null)
}

/// Python's `item in container`: an equal item of a list, a key of a dict, a part of a string.
pub fn contains(container: &Value, item: &Value) -> bool {
    match container {
        Value::Array(a) => a.iter().any(|x| py_eq(x, item)),
        Value::Object(m) => item.as_str().is_some_and(|k| m.contains_key(k)),
        Value::String(s) => item.as_str().is_some_and(|k| s.contains(k)),
        _ => false,
    }
}

/// Python's order of numbers, strings and lists of them, as sorted() sorts them.
pub fn py_cmp(a: &Value, b: &Value) -> Ordering {
    match (a, b) {
        (Value::String(x), Value::String(y)) => x.cmp(y),
        (Value::Array(x), Value::Array(y)) => {
            x.iter().zip(y).map(|(p, q)| py_cmp(p, q)).find(|o| o.is_ne()).unwrap_or_else(|| x.len().cmp(&y.len()))
        }
        _ => match (number(a), number(b)) {
            (Some(x), Some(y)) => x.partial_cmp(&y).unwrap_or(Ordering::Equal),
            _ => a.to_string().cmp(&b.to_string()),
        },
    }
}

/// Python's sorted() of a list.
pub fn py_sorted(items: impl IntoIterator<Item = Value>) -> Value {
    let mut items: Vec<Value> = items.into_iter().collect();
    items.sort_by(py_cmp);
    Value::Array(items)
}

/// Python's str() of a value in an f-string: a string as it is, None, True and False, anything else as JSON.
pub fn py_str(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Null => "None".into(),
        Value::Bool(b) => py_bool(*b).into(),
        other => other.to_string(),
    }
}

/// Python's text[:n]: the first `n` characters.
pub fn clip(text: &str, n: usize) -> String {
    text.chars().take(n).collect()
}

/// Python's text[-n:]: the last `n` characters.
pub fn tail(text: &str, n: usize) -> String {
    let count = text.chars().count();
    text.chars().skip(count.saturating_sub(n)).collect()
}

/// A Python bool as Python prints it, for details kept as Python's drivers wrote them.
pub fn py_bool(b: bool) -> &'static str {
    if b { "True" } else { "False" }
}

/// os.path.normcase on Windows: lower case, backslashes.
pub fn normcase(path: &str) -> String {
    path.replace('/', "\\").to_lowercase()
}

/// round(x, digits)
pub fn round(x: f64, digits: i32) -> f64 {
    let scale = 10f64.powi(digits);
    (x * scale).round() / scale
}

/// The first value `test` gives within `timeout_s`, asked every `poll_s`; None when the time ran out.
pub fn wait_until<T>(mut test: impl FnMut() -> Option<T>, timeout_s: f64, poll_s: f64) -> Option<T> {
    let end = Instant::now() + Duration::from_secs_f64(timeout_s);
    while Instant::now() < end {
        if let Some(value) = test() {
            return Some(value);
        }
        std::thread::sleep(Duration::from_secs_f64(poll_s));
    }
    None
}

/// A JSON file, None when it is not there or does not parse.
pub fn read_json(path: &Path) -> Option<Value> {
    serde_json::from_str(&fs::read_to_string(path).ok()?).ok()
}

// ---------------------------------------------------------------- tool results

/// The text of a tool result's text blocks, one per line.
pub fn text_of(result: &Value) -> String {
    let blocks = result["content"].as_array().map(Vec::as_slice).unwrap_or_default();
    let texts: Vec<&str> =
        blocks.iter().filter(|b| b["type"] == "text").map(|b| at(b, "text").as_str().unwrap_or_default()).collect();
    texts.join("\n")
}

/// The JSON a tool result's text holds; one that does not parse ends the run.
pub fn data_of(result: &Value) -> Value {
    let text = text_of(result);
    serde_json::from_str(&text)
        .unwrap_or_else(|_| panic!("not JSON (isError {}): {}", result["isError"], clip(&text, 1000)))
}

/// A tool result that says it failed.
pub fn is_error(result: &Value) -> bool {
    truthy(&result["isError"])
}

/// The image blocks of a tool result.
pub fn images(result: &Value) -> Vec<&Value> {
    result["content"].as_array().map(|b| b.iter().filter(|b| b["type"] == "image").collect()).unwrap_or_default()
}

/// pyrun.py's flags whose usual value rule S20 leaves out.
pub const USUALLY_TRUE: [&str; 5] = ["visible", "visible_in_render", "show_viewport", "show_render", "enabled"];
pub const USUALLY_FALSE: [&str; 13] = [
    "selected",
    "active",
    "hidden",
    "hide",
    "hide_viewport",
    "hide_render",
    "locked",
    "alias",
    "needs_save",
    "more",
    "truncated",
    "negative",
    "use_dof",
];
const AS_IS: [&str; 3] = ["value", "default", "custom_properties"];

/// A read tool's result as rule S20 leaves it (src/dbmcp/pyrun.py `lean`, the reference the Python drivers used; the
/// server's own is rust/src/content.rs, which needs the server's modules): without keys whose value is null or an
/// empty list or object, the flags at their usual value, and `<name>_total` equal to the length of the list `<name>`.
pub fn lean(value: &Value) -> Value {
    match value {
        Value::Array(items) => Value::Array(items.iter().map(lean).collect()),
        Value::Object(map) => {
            let mut out = Map::new();
            for (k, v) in map {
                if AS_IS.contains(&k.as_str()) {
                    out.insert(k.clone(), v.clone());
                    continue;
                }
                let v = lean(v);
                let empty = match &v {
                    Value::Null => true,
                    Value::Array(a) => a.is_empty(),
                    Value::Object(o) => o.is_empty(),
                    _ => false,
                };
                if empty
                    || (v == Value::Bool(true) && USUALLY_TRUE.contains(&k.as_str()))
                    || (v == Value::Bool(false) && USUALLY_FALSE.contains(&k.as_str()))
                {
                    continue;
                }
                out.insert(k.clone(), v);
            }
            let totals: Vec<String> = out.keys().filter(|k| k.ends_with("_total")).cloned().collect();
            for k in totals {
                if let Some(Value::Array(listed)) = map.get(&k[..k.len() - "_total".len()])
                    && py_eq(&out[&k], &json!(listed.len()))
                {
                    out.shift_remove(&k);
                }
            }
            Value::Object(out)
        }
        other => other.clone(),
    }
}

// ---------------------------------------------------------------- images

/// base64 (the standard alphabet, padding optional) to bytes; anything else ends the run.
pub fn b64decode(text: &str) -> Vec<u8> {
    let value = |c: u8| match c {
        b'A'..=b'Z' => c - b'A',
        b'a'..=b'z' => c - b'a' + 26,
        b'0'..=b'9' => c - b'0' + 52,
        b'+' => 62,
        b'/' => 63,
        _ => panic!("not base64: {:?}", c as char),
    };
    let bytes: Vec<u8> = text.bytes().filter(|&c| c != b'=').collect();
    let mut out = Vec::with_capacity(bytes.len() * 3 / 4);
    for chunk in bytes.chunks(4) {
        let v: Vec<u32> = chunk.iter().map(|&c| u32::from(value(c))).collect();
        let n = v.iter().enumerate().fold(0u32, |n, (i, x)| n | (x << (18 - 6 * i)));
        out.push((n >> 16) as u8);
        if v.len() > 2 {
            out.push((n >> 8) as u8);
        }
        if v.len() > 3 {
            out.push(n as u8);
        }
    }
    out
}

const PNG: &[u8] = b"\x89PNG\r\n\x1a\n";

fn be32(data: &[u8], at: usize) -> Option<u32> {
    Some(u32::from_be_bytes(data.get(at..at + 4)?.try_into().ok()?))
}

/// (width, height) of a PNG, None for anything else.
pub fn png_size(data: &[u8]) -> Option<(u32, u32)> {
    if !data.starts_with(PNG) {
        return None;
    }
    Some((be32(data, 16)?, be32(data, 20)?))
}

/// Rows of (r, g, b).
pub type Rows = Vec<Vec<[u8; 3]>>;

/// (width, height, bytes per pixel, rows unfiltered, alpha kept) of an 8-bit RGB or RGBA PNG without interlacing,
/// else None.
fn png_lines(data: &[u8]) -> Option<(usize, usize, usize, Vec<Vec<u8>>)> {
    if !data.starts_with(PNG) {
        return None;
    }
    let (mut i, mut idat, mut header) = (8, Vec::new(), None);
    while i + 8 <= data.len() {
        let length = be32(data, i)? as usize;
        let kind = &data[i + 4..i + 8];
        let body = &data[(i + 8).min(data.len())..(i + 8 + length).min(data.len())];
        if kind == b"IHDR" && body.len() >= 13 {
            header = Some((be32(body, 0)? as usize, be32(body, 4)? as usize, body[8], body[9], body[12]));
        } else if kind == b"IDAT" {
            idat.extend_from_slice(body);
        }
        i += 12 + length;
    }
    let (width, height, depth, color, interlace) = header?;
    if depth != 8 || !matches!(color, 2 | 6) || interlace != 0 {
        return None;
    }
    let n = if color == 2 { 3 } else { 4 };
    let mut raw = Vec::new();
    flate2::read::ZlibDecoder::new(idat.as_slice()).read_to_end(&mut raw).ok()?;
    let stride = width * n;
    let zero = vec![0u8; stride];
    let mut rows: Vec<Vec<u8>> = Vec::with_capacity(height);
    for y in 0..height {
        let start = y * (stride + 1);
        let kind = *raw.get(start)?;
        let mut line = raw.get(start + 1..start + 1 + stride)?.to_vec();
        let prev = rows.last().unwrap_or(&zero);
        for x in 0..stride {
            let a = if x >= n { line[x - n] } else { 0 };
            let (b, c) = (prev[x], if x >= n { prev[x - n] } else { 0 });
            let add = match kind {
                1 => a,
                2 => b,
                3 => ((u16::from(a) + u16::from(b)) / 2) as u8,
                4 => {
                    let p = i16::from(a) + i16::from(b) - i16::from(c);
                    let (pa, pb, pc) = ((p - i16::from(a)).abs(), (p - i16::from(b)).abs(), (p - i16::from(c)).abs());
                    if pa <= pb && pa <= pc {
                        a
                    } else if pb <= pc {
                        b
                    } else {
                        c
                    }
                }
                _ => 0,
            };
            line[x] = line[x].wrapping_add(add);
        }
        rows.push(line);
    }
    Some((width, height, n, rows))
}

/// (width, height, rows of (r, g, b)) of an 8-bit RGB or RGBA PNG without interlacing, else None.
pub fn png_pixels(data: &[u8]) -> Option<(usize, usize, Rows)> {
    let (width, height, n, rows) = png_lines(data)?;
    Some((width, height, rows.iter().map(|line| line.chunks(n).map(|p| [p[0], p[1], p[2]]).collect()).collect()))
}

/// Whether two PNGs hold the same pixels, alpha included, whatever their text chunks, filters and compression; None
/// when either is not a PNG that png_pixels reads.
pub fn same_pixels(a: &[u8], b: &[u8]) -> Option<bool> {
    Some(png_lines(a)? == png_lines(b)?)
}

/// The tEXt chunks of a PNG as (keyword, text), in file order (Latin-1, as the PNG specification has them).
pub fn png_text(data: &[u8]) -> Vec<(String, String)> {
    let latin1 = |b: &[u8]| b.iter().map(|&c| char::from(c)).collect::<String>();
    let mut found = Vec::new();
    let mut i = 8;
    while data.starts_with(PNG) && i + 8 <= data.len() {
        let Some(length) = be32(data, i).map(|l| l as usize) else { break };
        let Some(body) = data.get(i + 8..i + 8 + length) else { break };
        if &data[i + 4..i + 8] == b"tEXt" {
            let split = body.iter().position(|&c| c == 0).unwrap_or(body.len());
            found.push((latin1(&body[..split]), latin1(body.get(split + 1..).unwrap_or(&[]))));
        }
        i += 12 + length;
    }
    found
}

/// (width, height) of a baseline or progressive JPEG, None for anything else.
pub fn jpeg_size(data: &[u8]) -> Option<(u32, u32)> {
    let mut i = 2;
    while data.starts_with(b"\xff\xd8") && i + 9 < data.len() {
        if data[i] != 0xFF {
            return None;
        }
        let (marker, length) = (data[i + 1], u16::from_be_bytes([data[i + 2], data[i + 3]]) as usize);
        if matches!(marker, 0xC0..=0xC2) {
            let height = u16::from_be_bytes([data[i + 5], data[i + 6]]);
            let width = u16::from_be_bytes([data[i + 7], data[i + 8]]);
            return Some((u32::from(width), u32::from(height)));
        }
        i += 2 + length;
    }
    None
}

// ---------------------------------------------------------------- the record of a run

/// The checks of one run, printed as they happen and written to check.json at the end.
#[derive(Default)]
pub struct Record {
    pub results: Vec<Value>,
}

impl Record {
    /// Records one check: its name, whether it passed and what was seen.
    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        let shown = match &detail {
            Value::String(s) => s.clone(),
            other => other.to_string(),
        };
        let tail = if truthy(&detail) { format!(": {shown}") } else { String::new() };
        println!("{}{name}{tail}", if ok { "ok   " } else { "FAIL " });
        self.results.push(json!({"check": name, "ok": ok, "detail": detail}));
        ok
    }

    pub fn failed(&self) -> usize {
        self.results.iter().filter(|r| r["ok"] != true).count()
    }

    /// Writes `{"results": [...], "failed": n}` and then `more` to `path`.
    pub fn write(&self, path: &Path, more: Vec<(&str, Value)>) {
        let mut out = json!({"results": self.results, "failed": self.failed()});
        for (key, value) in more {
            out[key] = value;
        }
        write_json(path, &out);
    }
}

/// Writes `value` to `path` with one space per level, as the Python drivers' json.dump(indent=1) did.
pub fn write_json(path: &Path, value: &Value) {
    fn put(v: &Value, depth: usize, out: &mut String) {
        let pad = |n: usize| format!("\n{}", " ".repeat(n));
        match v {
            Value::Array(items) if !items.is_empty() => {
                out.push('[');
                for (i, item) in items.iter().enumerate() {
                    out.push_str(if i == 0 { "" } else { "," });
                    out.push_str(&pad(depth + 1));
                    put(item, depth + 1, out);
                }
                out.push_str(&pad(depth));
                out.push(']');
            }
            Value::Object(map) if !map.is_empty() => {
                out.push('{');
                for (i, (k, item)) in map.iter().enumerate() {
                    out.push_str(if i == 0 { "" } else { "," });
                    out.push_str(&pad(depth + 1));
                    out.push_str(&Value::String(k.clone()).to_string());
                    out.push_str(": ");
                    put(item, depth + 1, out);
                }
                out.push_str(&pad(depth));
                out.push('}');
            }
            other => out.push_str(&other.to_string()),
        }
    }
    let mut out = String::new();
    put(value, 0, &mut out);
    fs::write(path, out).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
}

/// The message of a panic caught with catch_unwind.
pub fn panic_text(payload: &(dyn std::any::Any + Send)) -> String {
    payload
        .downcast_ref::<String>()
        .cloned()
        .or_else(|| payload.downcast_ref::<&str>().map(|s| s.to_string()))
        .unwrap_or_else(|| "a panic".into())
}

/// For tests: an RGBA PNG of `rows` (4 bytes a pixel), every row filtered by `filter` (0 none, 1 Sub), compressed at
/// `level`, with tEXt chunks before the image data, as Blender writes them.
#[cfg(test)]
pub fn rgba_png(rows: &[Vec<u8>], filter: u8, level: u32, text: &[(&str, &str)]) -> Vec<u8> {
    let mut raw = Vec::new();
    for row in rows {
        raw.push(filter);
        raw.extend(row.iter().enumerate().map(|(x, &v)| match filter {
            1 if x >= 4 => v.wrapping_sub(row[x - 4]),
            _ => v,
        }));
    }
    let mut z = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::new(level));
    std::io::Write::write_all(&mut z, &raw).unwrap();
    let mut png = PNG.to_vec();
    let chunk = |png: &mut Vec<u8>, kind: &[u8], body: &[u8]| {
        png.extend((body.len() as u32).to_be_bytes());
        png.extend(kind);
        png.extend(body);
        png.extend([0; 4]); // the CRC is not read
    };
    let width = (rows[0].len() / 4) as u32;
    let mut header = width.to_be_bytes().to_vec();
    header.extend((rows.len() as u32).to_be_bytes());
    header.extend([8, 6, 0, 0, 0]);
    chunk(&mut png, b"IHDR", &header);
    for (key, value) in text {
        chunk(&mut png, b"tEXt", &[key.as_bytes(), &[0], value.as_bytes()].concat());
    }
    chunk(&mut png, b"IDAT", &z.finish().unwrap());
    chunk(&mut png, b"IEND", &[]);
    png
}

/// For tests: 3x2 RGBA pixels, alpha not all 255.
#[cfg(test)]
pub fn test_pixels() -> Vec<Vec<u8>> {
    vec![vec![10, 20, 30, 255, 12, 22, 32, 255, 200, 100, 0, 128], vec![0, 0, 0, 255, 1, 2, 3, 4, 250, 251, 252, 253]]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn values_read_as_python_reads_them() {
        for (v, t) in [(json!(null), false), (json!(0), false), (json!(0.0), false), (json!(""), false),
            (json!([]), false), (json!({}), false), (json!(false), false), (json!(2), true), (json!("x"), true),
            (json!([0]), true), (json!({"a": null}), true)] {
            assert_eq!(truthy(&v), t, "{v}");
        }
        assert!(py_eq(&json!({"a": 1, "b": [1.0, true]}), &json!({"b": [1, 1], "a": 1.0})));
        assert!(!py_eq(&json!({"a": 1}), &json!({"a": 1, "b": null})));
        assert!(!py_eq(&json!("1"), &json!(1)));
        assert!(!py_eq(&json!(null), &json!(false)));
        assert_eq!((clip("中文abc", 3), tail("中文abc", 4)), ("中文a".to_string(), "文abc".to_string()));
        assert_eq!(normcase("C:/Users/A b\\C"), "c:\\users\\a b\\c");
        // sorted([["meshes", "b"], ["materials", "z"], ["meshes", "a"], ["materials"]]) and of numbers
        let got = py_sorted([json!(["meshes", "b"]), json!(["materials", "z"]), json!(["meshes", "a"]), json!(["materials"])]);
        assert_eq!(got, json!([["materials"], ["materials", "z"], ["meshes", "a"], ["meshes", "b"]]));
        assert_eq!(py_sorted([json!(2), json!(1.5), json!(true)]), json!([true, 1.5, 2]));
        assert!(contains(&json!([1.0, "a"]), &json!(1)) && contains(&json!({"k": 0}), &json!("k")));
        assert!(contains(&json!("give slot 2"), &json!("slot")) && !contains(&json!({"k": 0}), &json!("x")));
        assert_eq!((get(&json!({"a": 1}), "b"), get(&json!([1]), "a")), (json!(null), json!(null)));
        assert_eq!([py_str(&json!("x")), py_str(&json!(null)), py_str(&json!(false)), py_str(&json!([1]))],
            ["x", "None", "False", "[1]"]);
    }

    #[test]
    fn lean_leaves_out_what_rule_s20_does() {
        // the cases of rust/src/content.rs `lean_results`, which follow src/dbmcp/pyrun.py
        let got = lean(&json!({"name": "a", "data": null, "children": [], "visible": true, "hide": false,
            "selected": true, "modifiers": [{"name": "m", "show_viewport": true, "options": {}}],
            "value": null, "custom_properties": {}, "items": [1, 2], "items_total": 2, "other_total": 2,
            "nodes": [1], "nodes_total": 3}));
        assert_eq!(got, json!({"name": "a", "selected": true, "modifiers": [{"name": "m"}], "value": null,
            "custom_properties": {}, "items": [1, 2], "other_total": 2, "nodes": [1], "nodes_total": 3}));
    }

    #[test]
    fn records_are_written_as_python_wrote_them() {
        let dir = crate::util::TempDir::new("dbmcp-xtask-live-").unwrap();
        let path = dir.path().join("check.json");
        let value = json!({"results": [{"check": "a 中\n", "ok": true, "detail": {}}], "failed": 0, "e": [],
            "f": [1, {"x": null}]});
        write_json(&path, &value);
        // json.dumps(value, ensure_ascii=False, indent=1), Python 3.14
        let python = "{\n \"results\": [\n  {\n   \"check\": \"a 中\\n\",\n   \"ok\": true,\n   \"detail\": {}\n  }\n \
            ],\n \"failed\": 0,\n \"e\": [],\n \"f\": [\n  1,\n  {\n   \"x\": null\n  }\n ]\n}";
        assert_eq!(fs::read_to_string(&path).unwrap(), python);
    }

    #[test]
    fn images_are_read() {
        // a 2x1 RGB PNG with a Sub filter: magenta, then the same plus (0, 1, 0)
        let raw = [1u8, 255, 0, 255, 0, 1, 0];
        let mut z = flate2::write::ZlibEncoder::new(Vec::new(), flate2::Compression::default());
        std::io::Write::write_all(&mut z, &raw).unwrap();
        let idat = z.finish().unwrap();
        let mut png = PNG.to_vec();
        let chunk = |png: &mut Vec<u8>, kind: &[u8], body: &[u8]| {
            png.extend((body.len() as u32).to_be_bytes());
            png.extend(kind);
            png.extend(body);
            png.extend([0; 4]); // the CRC is not read
        };
        chunk(&mut png, b"IHDR", &[0, 0, 0, 2, 0, 0, 0, 1, 8, 2, 0, 0, 0]);
        chunk(&mut png, b"IDAT", &idat);
        chunk(&mut png, b"IEND", &[]);
        assert_eq!(png_size(&png), Some((2, 1)));
        assert_eq!(png_pixels(&png), Some((2, 1, vec![vec![[255, 0, 255], [255, 1, 255]]])));
        let jpeg = [0xFF, 0xD8, 0xFF, 0xE0, 0, 4, 0, 0, 0xFF, 0xC0, 0, 11, 8, 0, 48, 0, 64, 3, 0, 0];
        assert_eq!(jpeg_size(&jpeg), Some((64, 48)));
        assert_eq!(jpeg_size(b"GIF89a.........."), None);
        assert_eq!(b64decode("aGk/Pz4+"), b"hi??>>");
    }

    fn pixels() -> Vec<Vec<u8>> {
        test_pixels()
    }

    #[test]
    fn same_pixels_ignores_text_filters_and_compression() {
        // plan item 63: Blender's child render differs from the session's only in its text chunks
        let here = rgba_png(&pixels(), 0, 1, &[]);
        let there = rgba_png(&pixels(), 1, 9, &[("Date", "2026/12/18 10:00:00"), ("File", "C:\\r\\scene.blend")]);
        assert_ne!(here, there);
        assert_eq!(same_pixels(&here, &there), Some(true));
        assert_eq!(png_text(&there), [("Date".to_string(), "2026/12/18 10:00:00".to_string()),
            ("File".to_string(), "C:\\r\\scene.blend".to_string())]);
        assert!(png_text(&here).is_empty());
        assert_eq!(png_pixels(&there).map(|(w, h, rows)| (w, h, rows[1][2])), Some((3, 2, [250, 251, 252])));
    }

    #[test]
    fn same_pixels_sees_one_pixel() {
        // the negative control of the check: one byte of one pixel, alpha only or red only
        let here = rgba_png(&pixels(), 0, 6, &[]);
        for at in [7, 8] {
            let mut rows = pixels();
            rows[1][at] ^= 1;
            assert_eq!(same_pixels(&here, &rgba_png(&rows, 1, 6, &[])), Some(false), "byte {at}");
        }
        let mut taller = pixels();
        taller.push(pixels()[0].clone());
        assert_eq!(same_pixels(&here, &rgba_png(&taller, 0, 6, &[])), Some(false));
    }

    #[test]
    fn same_pixels_needs_two_pngs() {
        let here = rgba_png(&pixels(), 0, 6, &[]);
        assert_eq!(same_pixels(&here, &[0xFF, 0xD8, 0xFF, 0xE0]), None);
        assert_eq!(same_pixels(b"garbage", &here), None);
        assert!(png_text(b"garbage").is_empty());
    }
}
