// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the arguments of a Blender tool call mean, as far as Blender is not needed to tell (spec/SERVER.md rules B8 and
//! B14; the tools are in `blender/ropeway/ai`). A refusal is an [`Error::Value`] with the message for the caller.

use crate::text::decimal_value;
use crate::value::Value;
use crate::{Error, Result};

/// A property path of B8 in its parts
#[derive(Debug, PartialEq)]
pub struct PropertyPath<'a> {
    /// the path of the struct that has the property; empty for the object itself
    pub head: &'a str,
    pub name: &'a str,
    /// the item of an array property
    pub index: Option<u64>,
}

/// `modifiers["A.B"].levels` is `levels` of `modifiers["A.B"]`, `location[2]` item 2 of `location`.
pub fn split_path(path: &str) -> Result<PropertyPath<'_>> {
    let (path, index) = match trailing_index(path) {
        Some((path, index)) => (path, Some(index)),
        None => (path, None),
    };
    // the last dot outside brackets and quotes; Blender's own paths escape quotes with a backslash
    let (mut depth, mut quote, mut escaped, mut cut) = (0, None, false, None);
    for (i, c) in path.char_indices() {
        match (quote, c) {
            (Some(_), _) if escaped => escaped = false,
            (Some(_), '\\') => escaped = true,
            (Some(q), _) if c == q => quote = None,
            (Some(_), _) => {}
            (None, '"' | '\'') => quote = Some(c),
            (None, '[') => depth += 1,
            (None, ']') => depth -= 1,
            (None, '.') if depth == 0 => cut = Some(i),
            _ => {}
        }
    }
    let (head, name) = cut.map_or(("", path), |i| (&path[..i], &path[i + 1..]));
    let letter = |c: char| c.is_ascii_alphabetic() || c == '_';
    if !name.starts_with(letter) || !name.chars().all(|c| letter(c) || c.is_ascii_digit()) {
        let path = Value::str(path).repr();
        return Err(Error::Value(format!("{path} does not end in a property name")));
    }
    Ok(PropertyPath { head, name, index })
}

/// The name in a path that is a custom property of the object itself (`["Smile"]`, rule B23); None for any other path.
pub fn own_property(path: &str) -> Option<String> {
    let inner = path.strip_prefix('[')?.strip_suffix(']')?;
    let quote = inner.chars().next().filter(|c| matches!(c, '"' | '\''))?;
    let inner = inner.strip_prefix(quote)?.strip_suffix(quote)?;
    let (mut name, mut escaped) = (String::new(), false);
    for c in inner.chars() {
        match c {
            _ if escaped => {
                // what Blender's escape_identifier writes
                name.push(match c {
                    'n' => '\n',
                    't' => '\t',
                    'r' => '\r',
                    'a' => '\u{7}',
                    'b' => '\u{8}',
                    'f' => '\u{c}',
                    c => c,
                });
                escaped = false;
            }
            '\\' => escaped = true,
            c if c == quote => return None,
            c => name.push(c),
        }
    }
    (!escaped && !name.is_empty()).then_some(name)
}

/// `path[index]` in its two parts; None when it does not end in an index
fn trailing_index(path: &str) -> Option<(&str, u64)> {
    let (rest, digits) = path.strip_suffix(']')?.rsplit_once('[')?;
    if digits.is_empty() || rest.ends_with(['[', '"', '\'']) {
        return None;
    }
    let index = digits.chars().try_fold(0u64, |n, c| Some(n.saturating_mul(10).saturating_add(decimal_value(c)?.into())))?;
    Some((rest, index))
}

/// The options of export_to_daz that go only with one kind of export
pub struct ExportOptions<'a> {
    pub figure: &'a [String],
    pub clothing: &'a [String],
    pub cameras: &'a [String],
    pub props: &'a [String],
}

/// `names`, each once
fn unique(names: Vec<&str>) -> Vec<&str> {
    let mut out: Vec<&str> = Vec::new();
    for n in names {
        if !out.contains(&n) {
            out.push(n);
        }
    }
    out
}

/// Whether the option `key` has the default the tool's schema names: that says nothing of what the call sends, though
/// models write defaults out (test_export_defaults of tests/test_blender_ext.py holds these to the schema)
fn at_default(key: &str, value: &Value) -> bool {
    match key {
        "map_size" => value.as_int() == Some(2048),
        "projection" | "face_groups" => value.as_str() == Some("figure"),
        "content_type" => value.as_str() == Some("Follower/Wardrobe"),
        "save_clothing" | "smoothing" => matches!(value, Value::Bool(true)),
        _ => matches!(value, Value::Bool(false)),
    }
}

/// What a call of export_to_daz sends (B14): "clothing" (`figure` given), "figure" (a figure's changes) or "cameras"
/// (`cameras` without a figure's changes: a package of cameras only, plan item mcp 34), or "props" (`props` given, root
/// plan item 101). Options of another kind, unless at their defaults, and options that do not go together, are refused.
pub fn export_kind(arguments: &Value, options: &ExportOptions) -> Result<&'static str> {
    let given = |key: &str| arguments.get(key).is_some();
    let on = |key: &str| arguments.get(key).is_some_and(Value::truthy);
    let set = |key: &str| arguments.get(key).is_some_and(|v| !at_default(key, v));
    let refuse = |message: String| Err(Error::Value(message));
    let changes = on("shape_keys") || on("pose") || on("bake_detail");
    let frames = given("frame_start") || given("frame_end");
    let wear = given("figure");
    if given("props") {
        let others = options.figure.iter().chain(options.clothing).chain(options.cameras).map(String::as_str);
        let wrong: Vec<&str> = ["object", "figure", "cameras"]
            .into_iter()
            .chain(others)
            .filter(|k| !["folder", "content_dir"].contains(k) && set(k))
            .collect();
        if !wrong.is_empty() {
            return refuse(format!("{} do not apply to props: send them in a call of their own", unique(wrong).join(", ")));
        }
        if !given("folder") {
            return refuse("give folder (a new folder for the package): props have no import package to put it next to".into());
        }
        if on("save_props") && !given("content_dir") {
            return refuse("give content_dir to save the props in".into());
        }
        return Ok("props");
    }
    let stray: Vec<&str> = options.props.iter().map(String::as_str).filter(|k| on(k)).collect();
    if !stray.is_empty() {
        return refuse(format!("{} apply only to props: give props too", stray.join(", ")));
    }
    if wear && given("cameras") {
        return refuse(
            "cameras do not go with clothing (figure is given): send them in a call of their own, or with the figure's \
             shape_keys or pose"
                .into(),
        );
    }
    const FRAMES: &str = "frame_start and frame_end apply only with animation: true";
    if given("cameras") && !changes {
        let wrong: Vec<&str> = ["object", "replace"]
            .into_iter()
            .chain(options.figure.iter().chain(options.clothing).map(String::as_str))
            .filter(|k| !options.cameras.iter().any(|c| c == k) && set(k))
            .collect();
        if !wrong.is_empty() {
            return refuse(format!(
                "{} do not apply to cameras alone: give shape_keys, pose: true or bake_detail: true to send the figure \
                 with them",
                wrong.join(", ")
            ));
        }
        if !on("animation") && frames {
            return refuse(FRAMES.into());
        }
        if !given("folder") {
            return refuse(
                "give folder (a new folder for the package): cameras alone have no import package to put it next to".into(),
            );
        }
        return Ok("cameras");
    }
    if !given("content_dir") {
        return refuse(
            "give content_dir: a content directory the Daz server's get_app_info lists (cameras alone need none)".into(),
        );
    }
    let (other, reason) = match wear {
        true => (options.figure, "do not apply to clothing (figure is given)"),
        false => (options.clothing, "apply only to clothing: give figure too"),
    };
    let wrong: Vec<&str> = other.iter().map(String::as_str).filter(|k| set(k)).collect();
    if !wrong.is_empty() {
        return refuse(format!("{} {reason}", wrong.join(", ")));
    }
    if !on("animation") && frames {
        return refuse(FRAMES.into());
    }
    if on("animation") && !on("pose") {
        return refuse("the animation is sent as the pose preset, one key per frame: give pose: true too".into());
    }
    if !wear && !changes {
        return refuse(
            "nothing to send: give shape_keys, pose: true or bake_detail: true (or figure, to send a Blender-made mesh \
             as clothing; or props; or cameras)"
                .into(),
        );
    }
    Ok(if wear { "clothing" } else { "figure" })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn property_paths() {
        let parts = |path| split_path(path).map(|p| (p.head, p.name, p.index)).ok();
        for (path, head, name, index) in [
            ("location", "", "location", None),
            ("location[2]", "", "location", Some(2)),
            ("data.energy", "data", "energy", None),
            ("modifiers[\"A.B\"].levels", "modifiers[\"A.B\"]", "levels", None),
            ("modifiers['A.B'].offset[0]", "modifiers['A.B']", "offset", Some(0)),
            ("modifiers[3].levels", "modifiers[3]", "levels", None),
            // a dot, a bracket and an escaped quote in a name
            ("nodes[\"a].b\\\".c\"].inputs[0].default_value", "nodes[\"a].b\\\".c\"].inputs[0]", "default_value", None),
            ("a.b.c1_", "a.b", "c1_", None),
            ("location[99999999999999999999]", "", "location", Some(u64::MAX)),
        ] {
            assert_eq!(parts(path), Some((head, name, index)), "{path}");
        }
        for path in ["", "location[]", "[\"prop\"]", "data[\"prop\"]", "[\"prop\"][0]", "location[-1]", "a.", "a.1b", "名字", "x y"] {
            assert_eq!(parts(path), None, "{path}");
        }
        for (path, name) in [
            ("[\"Smile\"]", Some("Smile")),
            ("['Body Tone']", Some("Body Tone")),
            ("[\"a\\\"b\\\\c].d\"]", Some("a\"b\\c].d")),
            ("[\"笑\"]", Some("笑")),
            ("[\"\"]", None),
            ("[\"a\"][\"b\"]", None),
            ("[\"a\"][0]", None),
            ("data[\"a\"]", None),
            ("[\"a']", None),
            ("[\"a\\\"]", None),
            ("[\"", None),
            ("[3]", None),
            ("location", None),
        ] {
            assert_eq!(own_property(path).as_deref(), name, "{path}");
        }
        let Err(Error::Value(message)) = split_path("[\"it's\"]") else { panic!("taken") };
        assert_eq!(message, "'[\"it\\'s\"]' does not end in a property name");
    }
}
