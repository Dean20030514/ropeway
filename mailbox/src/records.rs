// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Mailbox records (protocol/SPEC.md "Records") and their checks: the server's copy of src/dbmcp/records.py, which
//! the Blender extension keeps using. The record tables in SPEC.md, RECORDS there and RECORDS here say the same thing
//! (tests/test_spec_sync.py).

use crate::text::{cut, len};
use serde_json::{Map, Value};

pub const FORMAT: &str = "dazblender-mcp-mailbox";
pub const VERSION: &str = "0.1";
/// M13: what a presence's busy_reason may say (writers; readers accept any kind and longer texts).
pub const BUSY_KINDS: [&str; 9] =
    ["dialog", "popup", "cursor", "progress", "render", "loading", "tool", "modal_operator", "bake"];
pub const BUSY_LIMITS: [(&str, usize); 4] = [("title", 200), ("text", 500), ("operator", 100), ("tool", 100)];
pub const MAX_BUTTONS: usize = 10;
pub const MAX_BUTTON_CHARS: usize = 60;
pub const MESSAGES: [&str; 3] = ["Presence", "Request", "Reply"];

/// One field: name, type, required, allowed values (empty: any).
pub struct Field {
    pub name: &'static str,
    pub kind: &'static str,
    pub required: bool,
    pub values: &'static [&'static str],
}

const fn f(name: &'static str, kind: &'static str) -> Field {
    Field { name, kind, required: true, values: &[] }
}

const fn opt(name: &'static str, kind: &'static str) -> Field {
    Field { name, kind, required: false, values: &[] }
}

const fn one_of(name: &'static str, kind: &'static str, required: bool, values: &'static [&'static str]) -> Field {
    Field { name, kind, required, values }
}

const HEADER_FORMAT: Field = one_of("format", "string", true, &[FORMAT]);
const HEADER_VERSION: Field = f("format_version", "string");

pub const RECORDS: [(&str, &[Field]); 7] = [
    (
        "Program",
        &[
            one_of("app", "string", true, &["DAZ Studio", "Blender", "DazBlenderMCP"]),
            f("app_version", "string"),
            f("plugin_version", "string"),
        ],
    ),
    (
        "Presence",
        &[
            HEADER_FORMAT,
            HEADER_VERSION,
            f("program", "Program"),
            f("pid", "integer"),
            f("started", "time"),
            f("updated", "time"),
            f("busy", "boolean"),
            opt("busy_reason", "BusyReason|null"),
            f("tools", "array<string>"),
        ],
    ),
    (
        "BusyReason",
        &[
            f("kind", "string"),
            opt("title", "string"),
            opt("text", "string"),
            opt("buttons", "array<string>"),
            opt("operator", "string"),
            opt("tool", "string"),
        ],
    ),
    (
        "Request",
        &[
            HEADER_FORMAT,
            HEADER_VERSION,
            f("id", "id"),
            f("created", "time"),
            f("deadline", "time"),
            f("sender", "Program"),
            f("sender_pid", "integer"),
            f("tool", "string"),
            f("arguments", "object"),
        ],
    ),
    (
        "Reply",
        &[
            HEADER_FORMAT,
            HEADER_VERSION,
            f("id", "id"),
            f("created", "time"),
            f("program", "Program"),
            f("pid", "integer"),
            f("ok", "boolean"),
            f("content", "array<Content>"),
            f("error", "Error|null"),
            f("seconds", "number"),
        ],
    ),
    (
        "Content",
        &[
            one_of("type", "string", true, &["text", "image"]),
            opt("text", "string"),
            opt("file", "string"),
            one_of("mime_type", "string", false, &["image/png", "image/jpeg"]),
        ],
    ),
    (
        "Error",
        &[
            one_of(
                "code",
                "string",
                true,
                &["unknown_tool", "invalid_arguments", "disabled", "busy", "failed", "internal"],
            ),
            f("message", "string"),
        ],
    ),
];

fn fields(record: &str) -> Option<&'static [Field]> {
    RECORDS.iter().find(|(name, _)| *name == record).map(|(_, f)| *f)
}

/// `^[A-Za-z0-9_.-]{1,100}$`, and not "." or "..".
pub fn is_id(text: &str) -> bool {
    let n = text.len();
    (1..=100).contains(&n)
        && text.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-')
        && text != "."
        && text != ".."
}

/// `^[A-Za-z0-9_-][A-Za-z0-9_.-]{0,99}$`: a plain file name in a results folder (M12).
pub fn is_file_name(text: &str) -> bool {
    let bytes = text.as_bytes();
    !bytes.is_empty()
        && bytes.len() <= 100
        && (bytes[0].is_ascii_alphanumeric() || bytes[0] == b'_' || bytes[0] == b'-')
        && bytes.iter().all(|&b| b.is_ascii_alphanumeric() || b == b'_' || b == b'.' || b == b'-')
}

/// `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z$` (Python's `\d` also takes other Unicode digits; ours ASCII).
pub fn is_time(text: &str) -> bool {
    let b = text.as_bytes();
    let digits = |r: std::ops::Range<usize>| r.into_iter().all(|i| b.get(i).is_some_and(u8::is_ascii_digit));
    if b.len() < 20 || !digits(0..4) || b[4] != b'-' || !digits(5..7) || b[7] != b'-' || !digits(8..10) {
        return false;
    }
    if b[10] != b'T' || !digits(11..13) || b[13] != b':' || !digits(14..16) || b[16] != b':' || !digits(17..19) {
        return false;
    }
    let rest = &b[19..];
    if rest == b"Z" {
        return true;
    }
    rest.len() >= 3
        && rest.len() <= 8
        && rest[0] == b'.'
        && rest[rest.len() - 1] == b'Z'
        && rest[1..rest.len() - 1].iter().all(u8::is_ascii_digit)
}

/// M3: a reader of VERSION reads the same MAJOR.MINOR while MAJOR is 0, the same MAJOR afterwards.
pub fn is_readable(version: &Value) -> bool {
    let parse = |text: &str| -> Option<(String, String)> {
        let (major, minor) = text.split_once('.')?;
        let ok = |p: &str| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit());
        (ok(major) && ok(minor)).then(|| (major.to_string(), minor.to_string()))
    };
    let (Some(mine), Some(theirs)) = (parse(VERSION), version.as_str().and_then(parse)) else {
        return false;
    };
    mine.0 == theirs.0 && (mine.0 != "0" || mine.1 == theirs.1)
}

fn check_value(value: &Value, kind: &str, place: &str, errors: &mut Vec<String>, strict: bool) {
    let kind = match kind.strip_suffix("|null") {
        Some(inner) => {
            if value.is_null() {
                return;
            }
            inner
        }
        None => kind,
    };
    if let Some(inner) = kind.strip_prefix("array<").and_then(|k| k.strip_suffix('>')) {
        let Some(items) = value.as_array() else {
            errors.push(format!("{place}: expected an array"));
            return;
        };
        for (i, item) in items.iter().enumerate() {
            check_value(item, inner, &format!("{place}[{i}]"), errors, strict);
        }
        return;
    }
    if fields(kind).is_some() {
        check_record(value, kind, place, errors, strict);
        return;
    }
    let ok = match kind {
        "string" => value.is_string(),
        "integer" => value.is_i64() || value.is_u64(),
        "number" => value.is_number(),
        "boolean" => value.is_boolean(),
        "time" => value.as_str().is_some_and(is_time),
        "id" => value.as_str().is_some_and(is_id),
        "object" => value.is_object(),
        other => panic!("unknown type {other}"),
    };
    if !ok {
        errors.push(format!("{place}: expected {kind}, got {}", cut(&value.to_string(), 80)));
    }
}

/// Python's `value in values` for a field's allowed values (all strings).
fn allowed(value: &Value, values: &[&str]) -> bool {
    value.as_str().is_some_and(|s| values.contains(&s))
}

fn check_record(value: &Value, record: &str, place: &str, errors: &mut Vec<String>, strict: bool) {
    let Some(map) = value.as_object() else {
        errors.push(format!("{place}: expected a {record} object"));
        return;
    };
    let before = errors.len();
    let record_fields = fields(record).expect("a known record");
    for field in record_fields {
        let path = if place.is_empty() { field.name.to_string() } else { format!("{place}.{}", field.name) };
        let Some(item) = map.get(field.name) else {
            if field.required {
                errors.push(format!("{path}: missing"));
            }
            continue;
        };
        check_value(item, field.kind, &path, errors, strict);
        if !field.values.is_empty() && !allowed(item, field.values) {
            errors.push(format!("{path}: {} is not one of {}", cut(&item.to_string(), 80), field.values.join(", ")));
        }
    }
    if strict {
        for name in map.keys() {
            if !record_fields.iter().any(|f| f.name == name) {
                errors.push(if place.is_empty() {
                    format!("{name}: unknown field")
                } else {
                    format!("{place}.{name}: unknown field")
                });
            }
        }
    }
    if record == "Content" && errors.is_empty() {
        check_content(map, place, errors);
    }
    if record == "BusyReason" && strict && errors.len() == before {
        check_busy_reason(map, place, errors);
    }
}

fn check_busy_reason(map: &Map<String, Value>, place: &str, errors: &mut Vec<String>) {
    let kind = map["kind"].as_str().unwrap_or_default();
    if !BUSY_KINDS.contains(&kind) {
        errors.push(format!("{place}.kind: {} is not one of {}", cut(&map["kind"].to_string(), 80), BUSY_KINDS.join(", ")));
    }
    for (name, limit) in BUSY_LIMITS {
        if let Some(text) = map.get(name).and_then(Value::as_str)
            && len(text) > limit
        {
            errors.push(format!("{place}.{name}: longer than {limit} characters"));
        }
    }
    let buttons: Vec<&str> = map
        .get("buttons")
        .and_then(Value::as_array)
        .map(|b| b.iter().filter_map(Value::as_str).collect())
        .unwrap_or_default();
    if buttons.len() > MAX_BUTTONS {
        errors.push(format!("{place}.buttons: more than {MAX_BUTTONS}"));
    }
    if buttons.iter().any(|b| len(b) > MAX_BUTTON_CHARS) {
        errors.push(format!("{place}.buttons: a button longer than {MAX_BUTTON_CHARS} characters"));
    }
}

fn check_content(map: &Map<String, Value>, place: &str, errors: &mut Vec<String>) {
    // M12: a text block carries text; an image block names a file in its results folder and its type
    if map["type"] == "text" {
        if !map.contains_key("text") || map.contains_key("file") {
            errors.push(format!("{place}: a text block has text and no file"));
        }
    } else if !map.contains_key("file") || !map.contains_key("mime_type") || map.contains_key("text") {
        errors.push(format!("{place}: an image block has file and mime_type and no text"));
    } else if !map["file"].as_str().is_some_and(is_file_name) {
        errors.push(format!("{place}.file: {} is not a plain file name", cut(&map["file"].to_string(), 80)));
    }
}

/// Problems with `message` as `record` (one of MESSAGES); empty when valid. `strict` (writers) also rejects unknown
/// fields; readers pass false so newer minor versions stay readable.
pub fn validate(message: &Value, record: &str, strict: bool) -> Vec<String> {
    assert!(MESSAGES.contains(&record), "not a message record: {record}");
    let mut errors = Vec::new();
    check_record(message, record, "", &mut errors, strict);
    if !errors.is_empty() {
        return errors;
    }
    if !is_readable(&message["format_version"]) {
        errors.push(format!("format_version: {} is not readable by {VERSION}", message["format_version"]));
    }
    if record == "Reply" {
        // M11: ok and error agree
        let ok = message["ok"].as_bool().unwrap_or(false);
        if ok && !message["error"].is_null() {
            errors.push("error: must be null when ok is true".to_string());
        }
        if !ok && message["error"].is_null() {
            errors.push("error: required when ok is false".to_string());
        }
    }
    if record == "Presence" && message["pid"].as_i64().is_some_and(|pid| pid <= 0) {
        errors.push("pid: must be positive".to_string());
    }
    errors
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// (field, type, required, values) as SPEC.md's tables write them.
    type Row = (String, String, String, Vec<String>);

    /// The `### <Record>` tables under `## Records` in protocol/SPEC.md: (record, its rows).
    fn spec_tables(text: &str) -> Vec<(String, Vec<Row>)> {
        let mut tables: Vec<(String, Vec<_>)> = Vec::new();
        let mut in_records = false;
        for line in text.lines() {
            if let Some(title) = line.strip_prefix("## ") {
                in_records = title.trim() == "Records";
                continue;
            }
            if !in_records {
                continue;
            }
            if let Some(record) = line.strip_prefix("### ") {
                tables.push((record.trim().to_string(), Vec::new()));
                continue;
            }
            let Some((_, rows)) = tables.last_mut() else { continue };
            if !line.starts_with('|') {
                continue;
            }
            let cells: Vec<String> =
                line.trim().replace("\\|", "\u{0}").split('|').map(|c| c.trim().replace('\u{0}', "|")).collect();
            let cells = &cells[1..cells.len() - 1];
            if cells[0] == "Field" || cells[0].chars().all(|c| c == '-') {
                continue;
            }
            let values = if cells[3].is_empty() {
                vec![]
            } else {
                cells[3].split(',').map(|v| v.trim().trim_matches('`').to_string()).collect()
            };
            rows.push((cells[0].trim_matches('`').to_string(), cells[1].clone(), cells[2].clone(), values));
        }
        tables
    }

    #[test]
    fn records_match_the_spec() {
        let spec = spec_tables(include_str!("../../protocol/SPEC.md"));
        let code: Vec<_> = RECORDS
            .iter()
            .map(|(record, fields)| {
                let rows = fields.iter().map(|f| {
                    let required = if f.required { "yes" } else { "no" };
                    let values = f.values.iter().map(|v| v.to_string()).collect();
                    (f.name.to_string(), f.kind.to_string(), required.to_string(), values)
                });
                (record.to_string(), rows.collect::<Vec<_>>())
            })
            .collect();
        assert_eq!(spec.len(), 7, "SPEC.md's record tables were not found");
        assert_eq!(code, spec);
        // negative control: a changed field shows up
        let mut changed = code.clone();
        changed[1].1[6].2 = "no".into();
        assert_ne!(changed, spec);
    }

    #[test]
    fn patterns() {
        assert!(is_id("20261210T224159-0a1b2c3d4e5f"));
        assert!(!is_id("..") && !is_id("a/b") && !is_id(""));
        assert!(is_file_name("shot.png") && !is_file_name(".hidden") && !is_file_name("a\\b"));
        assert!(is_time("2026-12-10T22:41:59.123Z") && is_time("2026-12-10T22:41:59Z"));
        assert!(!is_time("2026-12-10T22:41:59.Z") && !is_time("2026-12-10 22:41:59Z"));
    }

    #[test]
    fn versions() {
        assert!(is_readable(&json!("0.1")));
        assert!(!is_readable(&json!("0.2")) && !is_readable(&json!("1.0")) && !is_readable(&json!(1)));
    }

    #[test]
    fn errors_quote_values_as_json() {
        let reply = json!({"format": "x", "format_version": "0.1", "id": "a", "created": "2026-12-10T00:00:00Z",
            "program": {"app": "Blender", "app_version": "5.3", "plugin_version": "0.2.0"}, "pid": 1, "ok": true,
            "content": [{"type": "image", "file": "../x.png", "mime_type": "image/png"}], "error": null,
            "seconds": 0.1, "extra": 1});
        assert_eq!(
            validate(&reply, "Reply", true),
            vec!["format: \"x\" is not one of dazblender-mcp-mailbox".to_string(), "extra: unknown field".to_string(),]
        );
    }
}
