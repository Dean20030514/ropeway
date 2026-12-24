// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Mailbox records (spec/MAILBOX.md "Records") and their checks, for every program that writes or reads them. The
//! record tables in MAILBOX.md and RECORDS say the same thing (`records_match_the_spec` below).

use crate::text::{cut, len};
use serde_json::{Map, Value};

pub const FORMAT: &str = "ropeway-mailbox";
pub const VERSION: &str = "0.1";
/// The actions a request may ask for (M4).
pub const RUN_TOOL: &str = "run_tool";
pub const IMPORT_PACKAGE: &str = "import_package";
const ACTIONS: &[&str] = &[RUN_TOOL, IMPORT_PACKAGE];
/// M13: what a presence's busy_reason may say (writers; readers accept any kind and longer texts).
pub const BUSY_KINDS: [&str; 9] =
    ["dialog", "popup", "cursor", "progress", "render", "loading", "tool", "modal_operator", "bake"];
pub const BUSY_LIMITS: [(&str, usize); 4] = [("title", 200), ("text", 500), ("operator", 100), ("tool", 100)];
pub const MAX_BUTTONS: usize = 10;
pub const MAX_BUTTON_CHARS: usize = 60;
pub const MESSAGES: [&str; 3] = ["Presence", "Request", "Reply"];

/// When a field is required.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Need {
    Yes,
    No,
    /// with this `action`; with another one a writer leaves it out and a reader ignores it
    With(&'static str),
}

/// One field: name, type, required, allowed values (empty: any).
pub struct Field {
    pub name: &'static str,
    pub kind: &'static str,
    pub need: Need,
    pub values: &'static [&'static str],
}

const fn f(name: &'static str, kind: &'static str) -> Field {
    Field { name, kind, need: Need::Yes, values: &[] }
}

const fn opt(name: &'static str, kind: &'static str) -> Field {
    Field { name, kind, need: Need::No, values: &[] }
}

const fn with(action: &'static str, name: &'static str, kind: &'static str) -> Field {
    Field { name, kind, need: Need::With(action), values: &[] }
}

const fn one_of(name: &'static str, kind: &'static str, need: Need, values: &'static [&'static str]) -> Field {
    Field { name, kind, need, values }
}

const HEADER_FORMAT: Field = one_of("format", "string", Need::Yes, &[FORMAT]);
const HEADER_VERSION: Field = f("format_version", "string");

pub const RECORDS: [(&str, &[Field]); 7] = [
    (
        "Program",
        &[
            one_of("app", "string", Need::Yes, &["DAZ Studio", "Blender", "DazBlenderMCP"]),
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
            f("actions", "array<string>"),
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
            f("sender", "Program"),
            opt("sender_pid", "integer"),
            one_of("action", "string", Need::Yes, ACTIONS),
            with(RUN_TOOL, "deadline", "time"),
            with(RUN_TOOL, "tool", "string"),
            with(RUN_TOOL, "arguments", "object"),
            with(IMPORT_PACKAGE, "manifest", "string"),
            with(IMPORT_PACKAGE, "options", "object"),
        ],
    ),
    (
        "Reply",
        &[
            HEADER_FORMAT,
            HEADER_VERSION,
            f("id", "id"),
            f("created", "time"),
            one_of("action", "string", Need::Yes, ACTIONS),
            f("program", "Program"),
            opt("pid", "integer"),
            f("ok", "boolean"),
            f("content", "array<Content>"),
            f("error", "Error|null"),
            with(IMPORT_PACKAGE, "warnings", "array<string>"),
            f("seconds", "number"),
        ],
    ),
    (
        "Content",
        &[
            one_of("type", "string", Need::Yes, &["text", "image"]),
            opt("text", "string"),
            opt("file", "string"),
            one_of("mime_type", "string", Need::No, &["image/png", "image/jpeg"]),
        ],
    ),
    (
        "Error",
        &[
            one_of(
                "code",
                "string",
                Need::Yes,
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

/// `^([A-Za-z]:)?/`, no `\` and `/manifest.json` at the end: a request's `manifest` (M18).
pub fn is_manifest(text: &str) -> bool {
    let b = text.as_bytes();
    let rest = if b.len() > 1 && b[0].is_ascii_alphabetic() && b[1] == b':' { &text[2..] } else { text };
    rest.starts_with('/') && !text.contains('\\') && rest.ends_with("/manifest.json")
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
    check_fields(value, record, fields(record).expect("a known record"), place, errors, strict);
}

/// `check_record` against the given fields of `record` (the tests give an older version's).
fn check_fields(value: &Value, record: &str, record_fields: &[Field], place: &str, errors: &mut Vec<String>, strict: bool) {
    let Some(map) = value.as_object() else {
        errors.push(format!("{place}: expected a {record} object"));
        return;
    };
    let before = errors.len();
    let action = map.get("action").and_then(Value::as_str);
    for field in record_fields {
        let path = if place.is_empty() { field.name.to_string() } else { format!("{place}.{}", field.name) };
        if let Need::With(wanted) = field.need
            && action != Some(wanted)
        {
            if strict && map.contains_key(field.name) {
                errors.push(format!("{path}: only with action {wanted}"));
            }
            continue;
        }
        let Some(item) = map.get(field.name) else {
            if field.need != Need::No {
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
    if record == "Request" && message["action"] == IMPORT_PACKAGE && !message["manifest"].as_str().is_some_and(is_manifest) {
        errors.push("manifest: expected an absolute path with '/' ending in /manifest.json".to_string());
    }
    for field in ["pid", "sender_pid"] {
        if message[field].as_i64().is_some_and(|pid| pid <= 0) {
            errors.push(format!("{field}: must be positive"));
        }
    }
    errors
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    /// (field, type, required, values) as SPEC.md's tables write them.
    type Row = (String, String, String, Vec<String>);

    /// The `### <Record>` tables under `## Records` in spec/MAILBOX.md: (record, its rows).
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
        let spec = spec_tables(include_str!("../../../spec/MAILBOX.md"));
        let code: Vec<_> = RECORDS
            .iter()
            .map(|(record, fields)| {
                let rows = fields.iter().map(|f| {
                    let required = match f.need {
                        Need::Yes => "yes",
                        Need::No => "no",
                        Need::With(action) => action,
                    };
                    let values = f.values.iter().map(|v| v.to_string()).collect();
                    (f.name.to_string(), f.kind.to_string(), required.to_string(), values)
                });
                (record.to_string(), rows.collect::<Vec<_>>())
            })
            .collect();
        assert_eq!(spec.len(), 7, "MAILBOX.md's record tables were not found");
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

    // Rules M3, M5, M11, M12, M13.

    fn program() -> Value {
        json!({"app": "DAZ Studio", "app_version": "6.26.0.0", "plugin_version": "0.2.0"})
    }

    fn presence() -> Value {
        json!({"format": FORMAT, "format_version": VERSION, "program": program(), "pid": 4242,
            "started": "2026-12-05T10:00:00.000Z", "updated": "2026-12-05T10:00:05.123Z", "actions": ["run_tool"],
            "busy": false, "tools": ["get_app_info"]})
    }

    fn request() -> Value {
        json!({"format": FORMAT, "format_version": VERSION, "id": "20261205T100000-0a1b2c3d4e5f",
            "created": "2026-12-05T10:00:00.000Z", "deadline": "2026-12-05T10:00:55.000Z",
            "sender": {"app": "DazBlenderMCP", "app_version": "0.1.0", "plugin_version": "0.1.0"}, "sender_pid": 77,
            "action": "run_tool", "tool": "get_app_info", "arguments": {}})
    }

    fn package_request() -> Value {
        json!({"format": FORMAT, "format_version": VERSION, "id": "20261205T100000-daz-0a1b2c3d",
            "created": "2026-12-05T10:00:00.000Z", "sender": program(), "action": "import_package",
            "manifest": "C:/x y/out/manifest.json", "options": {"subdivision": false}})
    }

    fn package_reply() -> Value {
        json!({"format": FORMAT, "format_version": VERSION, "id": "20261205T100000-daz-0a1b2c3d",
            "created": "2026-12-05T10:00:01.000Z", "action": "import_package", "program": program(), "ok": true,
            "content": [{"type": "text", "text": "Blender imported 7 objects"}], "error": null, "warnings": ["w"],
            "seconds": 1.5})
    }

    fn reply() -> Value {
        json!({"format": FORMAT, "format_version": VERSION, "id": "20261205T100000-0a1b2c3d4e5f",
            "created": "2026-12-05T10:00:01.000Z", "action": "run_tool", "program": program(), "pid": 4242, "ok": true,
            "content": [{"type": "text", "text": "hello"}, {"type": "image", "file": "shot.png", "mime_type": "image/png"}],
            "error": null, "seconds": 0.25})
    }

    fn with(mut message: Value, field: &str, value: Value) -> Value {
        message[field] = value;
        message
    }

    fn without(mut message: Value, field: &str) -> Value {
        message.as_object_mut().unwrap().remove(field).expect("a field of the sample");
        message
    }

    #[test]
    fn samples_are_valid() {
        for (record, sample) in [
            ("Presence", presence()),
            ("Request", request()),
            ("Reply", reply()),
            ("Request", package_request()),
            ("Reply", package_reply()),
        ] {
            assert_eq!(validate(&sample, record, true), Vec::<String>::new(), "{sample}");
        }
    }

    #[test]
    fn fields_of_an_action() {
        // rules M3 and M4: a field that belongs to one action is required with it, left out by writers of the other
        // and ignored by their readers
        for field in ["deadline", "tool", "arguments"] {
            assert_eq!(validate(&without(request(), field), "Request", false), vec![format!("{field}: missing")]);
        }
        for field in ["manifest", "options"] {
            assert_eq!(validate(&without(package_request(), field), "Request", false), vec![format!("{field}: missing")]);
        }
        let mixed = with(package_request(), "tool", json!(3));
        assert_eq!(validate(&mixed, "Request", true), vec!["tool: only with action run_tool".to_string()]);
        assert_eq!(validate(&mixed, "Request", false), Vec::<String>::new());
        assert_eq!(validate(&without(package_reply(), "warnings"), "Reply", false), vec!["warnings: missing".to_string()]);
        let mixed = with(reply(), "warnings", json!([]));
        assert_eq!(validate(&mixed, "Reply", true), vec!["warnings: only with action import_package".to_string()]);
        for field in ["sender_pid"] {
            assert_eq!(validate(&without(request(), field), "Request", true), Vec::<String>::new());
        }
        assert_eq!(validate(&without(reply(), "pid"), "Reply", true), Vec::<String>::new());
        assert_eq!(validate(&without(request(), "action"), "Request", false), vec!["action: missing".to_string()]);
        let other = with(request(), "action", json!("format_disk"));
        assert_eq!(validate(&other, "Request", false),
            vec!["action: \"format_disk\" is not one of run_tool, import_package".to_string()]);
    }

    #[test]
    fn manifests() {
        // rule M18: an absolute path with "/" ending in /manifest.json
        for good in ["C:/x/manifest.json", "/x/manifest.json", "//server/share/x/manifest.json", "c:/manifest.json"] {
            assert_eq!(validate(&with(package_request(), "manifest", json!(good)), "Request", true), Vec::<String>::new());
        }
        for bad in ["x/manifest.json", "C:\\x\\manifest.json", "C:/x/", "C:/x/other.json", "C:x/manifest.json", "manifest.json", ""] {
            let errors = validate(&with(package_request(), "manifest", json!(bad)), "Request", false);
            assert!(errors.iter().any(|e| e.starts_with("manifest: expected an absolute path")), "{bad}: {errors:?}");
        }
    }

    #[test]
    fn versions_and_unknown_fields() {
        // rule M3
        assert!(is_readable(&json!("0.1")));
        for other in [json!("0.2"), json!("1.0"), json!("1"), json!("0.1.0"), Value::Null, json!(1)] {
            assert!(!is_readable(&other), "{other}");
        }
        let newer = with(request(), "format_version", json!("0.2"));
        assert!(validate(&newer, "Request", false).iter().any(|e| e.contains("format_version")));
        let extra = with(request(), "future_field", json!(1));
        assert_eq!(validate(&extra, "Request", false), Vec::<String>::new());
        assert!(!validate(&extra, "Request", true).is_empty());
        for old in ["dazblender-mailbox", "dazblender-mcp-mailbox"] {
            assert!(!validate(&with(request(), "format", json!(old)), "Request", false).is_empty(), "{old}");
        }
    }

    #[test]
    fn ids_and_file_names() {
        // rule M5
        for bad in [".", "..", "", "a/b", "a\\b", &"x".repeat(101), "a b", "é"] {
            assert!(!validate(&with(request(), "id", json!(bad)), "Request", true).is_empty(), "{bad}");
        }
        for good in ["a", "A-b_c.d", &"x".repeat(100)] {
            assert_eq!(validate(&with(request(), "id", json!(good)), "Request", true), Vec::<String>::new(), "{good}");
        }
        for bad in [".hidden", "../x.png", "a/b.png", "a\\b.png", "", &"x".repeat(101), "C:x.png"] {
            assert!(!is_file_name(bad), "{bad}");
        }
        assert!(is_file_name("shot-1.png"));
    }

    #[test]
    fn ok_and_error_agree() {
        // rule M11
        let r = with(reply(), "error", json!({"code": "failed", "message": "x"}));
        assert!(validate(&r, "Reply", true).iter().any(|e| e.contains("must be null")));
        let r = with(reply(), "ok", json!(false));
        assert!(validate(&r, "Reply", true).iter().any(|e| e.contains("required when ok is false")));
        let r = with(r, "error", json!({"code": "failed", "message": "x"}));
        assert_eq!(validate(&r, "Reply", true), Vec::<String>::new());
        let r = with(r, "error", json!({"code": "explode", "message": "x"}));
        assert!(!validate(&r, "Reply", true).is_empty());
    }

    #[test]
    fn content_blocks() {
        // rule M12
        let bad_blocks = [
            json!({"type": "text"}),
            json!({"type": "text", "text": "a", "file": "a.png"}),
            json!({"type": "image", "file": "a.png"}),
            json!({"type": "image", "mime_type": "image/png"}),
            json!({"type": "image", "file": "../a.png", "mime_type": "image/png"}),
            json!({"type": "image", "file": "a.gif", "mime_type": "image/gif"}),
            json!({"type": "image", "file": "a.png", "mime_type": "image/png", "text": "x"}),
            json!({"type": "audio", "file": "a.wav"}),
        ];
        for block in bad_blocks {
            assert!(!validate(&with(reply(), "content", json!([block])), "Reply", true).is_empty(), "{block}");
        }
    }

    #[test]
    fn busy_reason() {
        // rule M13: why a program is busy; writers keep to the kinds and limits, readers accept more (M3)
        let dialog = json!({"kind": "dialog", "title": "t".repeat(200), "text": "x".repeat(500),
            "buttons": vec!["b".repeat(60); 10]});
        let fine = [
            dialog.clone(),
            json!({"kind": "modal_operator", "operator": "TRANSFORM_OT_translate"}),
            json!({"kind": "tool", "tool": "render_image"}),
            json!({"kind": "cursor"}),
            Value::Null,
        ];
        for reason in fine {
            let p = with(with(presence(), "busy", json!(!reason.is_null())), "busy_reason", reason.clone());
            assert_eq!(validate(&p, "Presence", true), Vec::<String>::new(), "{reason}");
        }
        let too_much = [
            json!({"kind": "weird"}),
            with(dialog.clone(), "title", json!("t".repeat(201))),
            with(dialog.clone(), "text", json!("x".repeat(501))),
            with(dialog.clone(), "buttons", json!(vec!["b"; 11])),
            with(dialog.clone(), "buttons", json!(["b".repeat(61)])),
            json!({"kind": "modal_operator", "operator": "o".repeat(101)}),
            with(dialog.clone(), "extra", json!(1)),
        ];
        for reason in too_much {
            let p = with(with(presence(), "busy", json!(true)), "busy_reason", reason.clone());
            assert!(!validate(&p, "Presence", true).is_empty(), "a writer must not write {reason}");
            assert_eq!(validate(&p, "Presence", false), Vec::<String>::new(), "a reader still reads {reason}");
        }
        for broken in [json!({"title": "no kind"}), json!("a dialog"), json!({"kind": 3}), with(dialog, "buttons", json!("OK"))] {
            let p = with(with(presence(), "busy", json!(true)), "busy_reason", broken.clone());
            assert!(!validate(&p, "Presence", false).is_empty(), "{broken}");
        }
    }

    #[test]
    fn busy_reason_needs_no_new_version() {
        // rule M3: an older reader, whose Presence has no busy_reason, reads a newer program's presence; a newer
        // reader reads an older program's presence, which has none
        let newer = with(with(presence(), "busy", json!(true)), "busy_reason", json!({"kind": "dialog", "title": "Missing Files"}));
        let older: Vec<Field> = fields("Presence")
            .unwrap()
            .iter()
            .filter(|f| f.name != "busy_reason")
            .map(|f| Field { name: f.name, kind: f.kind, need: f.need, values: f.values })
            .collect();
        let check = |strict| {
            let mut errors = Vec::new();
            check_fields(&newer, "Presence", &older, "", &mut errors, strict);
            errors
        };
        assert_eq!(check(false), Vec::<String>::new());
        assert!(!check(true).is_empty(), "it would not write the field itself");
        assert!(presence().get("busy_reason").is_none());
        assert_eq!(validate(&presence(), "Presence", true), Vec::<String>::new());
    }

    #[test]
    fn base_types() {
        assert!(!validate(&with(presence(), "pid", json!(true)), "Presence", true).is_empty());
        assert!(!validate(&with(presence(), "pid", json!(0)), "Presence", true).is_empty());
        assert!(!validate(&with(presence(), "updated", json!("2026-12-05 10:00:05")), "Presence", true).is_empty());
        assert!(!validate(&with(request(), "arguments", json!([])), "Request", true).is_empty());
        assert!(!validate(&with(reply(), "seconds", json!("1")), "Reply", true).is_empty());
    }

    #[test]
    fn errors_quote_values_as_json() {
        let reply = json!({"format": "x", "format_version": "0.1", "id": "a", "created": "2026-12-10T00:00:00Z",
            "action": "run_tool", "program": {"app": "Blender", "app_version": "5.3", "plugin_version": "0.2.0"}, "pid": 1, "ok": true,
            "content": [{"type": "image", "file": "../x.png", "mime_type": "image/png"}], "error": null,
            "seconds": 0.1, "extra": 1});
        assert_eq!(
            validate(&reply, "Reply", true),
            vec!["format: \"x\" is not one of ropeway-mailbox".to_string(), "extra: unknown field".to_string(),]
        );
    }
}
