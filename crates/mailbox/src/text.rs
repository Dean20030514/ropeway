// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Small text and JSON helpers. JSON is written by serde_json itself: compact (`value.to_string()`) for tool results,
//! JSON-RPC messages and mailbox records, pretty for the installer's files (plan item 40). `truthy` and `lean` are here
//! because the server and the live checks (`cargo xtask accept`) both need them (plan item 41).

use serde_json::{Map, Value};

/// A JSON string literal of `text`: how messages quote a name, a path or a value they did not expect.
pub fn quote(text: &str) -> String {
    Value::String(text.to_string()).to_string()
}

/// A JSON value as a message shows it: a string as it is, anything else as JSON.
pub fn plain(value: &Value) -> String {
    match value {
        Value::String(s) => s.clone(),
        other => other.to_string(),
    }
}

/// Indented JSON (two spaces): the installer's files, Cursor's mcp.json and install.json.
pub fn pretty(value: &Value) -> String {
    serde_json::to_string_pretty(value).expect("a JSON value always serializes")
}

/// Compact JSON with every object's keys sorted: a confirmation's argument key, the same for the same arguments.
pub fn sorted_compact(value: &Value) -> String {
    fn sorted(value: &Value) -> Value {
        match value {
            Value::Object(map) => {
                let mut keys: Vec<&String> = map.keys().collect();
                keys.sort();
                Value::Object(keys.into_iter().map(|k| (k.clone(), sorted(&map[k.as_str()]))).collect())
            }
            Value::Array(items) => Value::Array(items.iter().map(sorted).collect()),
            other => other.clone(),
        }
    }
    sorted(value).to_string()
}

/// The first `limit` characters of `text`.
pub fn cut(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

/// The length of `text` in characters, not bytes: what the limits count.
pub fn len(text: &str) -> usize {
    text.chars().count()
}

/// Python's truth value of a JSON value: null, false, 0, "", [] and {} are false.
pub fn truthy(value: &Value) -> bool {
    match value {
        Value::Null => false,
        Value::Bool(b) => *b,
        Value::Number(n) => n.as_f64().is_some_and(|x| x != 0.0),
        Value::String(s) => !s.is_empty(),
        Value::Array(a) => !a.is_empty(),
        Value::Object(o) => !o.is_empty(),
    }
}

/// The flags whose usual value rule S20 leaves out.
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

/// A read tool's result without what it would say by default (rule S20): keys whose value is null or an empty list or
/// object, the flags at their usual value, and `<name>_total` when it equals the length of the list `<name>` beside it.
/// Lists keep every item; the keys in AS_IS keep their value untouched, they are data however they look.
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
                if let Some(Value::Array(listed)) = map.get(&k[..k.len() - "_total".len()]) {
                    let n = listed.len() as f64; // Python's ==: 2 == 2.0 == 2, True == 1
                    let equal = match &out[&k] {
                        Value::Number(x) => x.as_f64() == Some(n),
                        Value::Bool(b) => f64::from(u8::from(*b)) == n,
                        _ => false,
                    };
                    if equal {
                        out.shift_remove(&k);
                    }
                }
            }
            Value::Object(out)
        }
        other => other.clone(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn json_is_compact_and_keeps_text_as_it_is() {
        let v = json!({"b": [1, 2.5, 1e-5, "x\"\n\u{1}é"], "a": null, "c": {}});
        assert_eq!(v.to_string(), "{\"b\":[1,2.5,0.00001,\"x\\\"\\n\\u0001é\"],\"a\":null,\"c\":{}}");
        assert_eq!(sorted_compact(&v), "{\"a\":null,\"b\":[1,2.5,0.00001,\"x\\\"\\n\\u0001é\"],\"c\":{}}");
        assert_eq!(sorted_compact(&json!([{"z": 1, "y": {"b": 2, "a": 3}}])), "[{\"y\":{\"a\":3,\"b\":2},\"z\":1}]");
        assert_eq!(quote("it's \"张\"\\"), "\"it's \\\"张\\\"\\\\\"");
    }

    #[test]
    fn lengths_count_characters() {
        assert_eq!(len("张三a"), 3);
        assert_eq!(cut("张三a", 2), "张三");
    }

    #[test]
    fn truth_as_python_has_it() {
        for v in [json!(null), json!(false), json!(0), json!(0.0), json!(""), json!([]), json!({})] {
            assert!(!truthy(&v), "{v}");
        }
        for v in [json!(true), json!(-1), json!(0.5), json!("0"), json!([0]), json!({"a": null})] {
            assert!(truthy(&v), "{v}");
        }
    }

    #[test]
    fn lean_results() {
        let v = json!({"a": null, "b": [], "visible": true, "more": false, "items": [1, 2], "items_total": 2,
            "value": null, "x": {"y": {}}, "k": 0});
        assert_eq!(lean(&v), json!({"items": [1, 2], "value": null, "k": 0}));
        let totals = json!({"a": [1], "a_total": 1.0, "b": [1], "b_total": true, "c": [1, 2], "c_total": 3});
        assert_eq!(lean(&totals), json!({"a": [1], "b": [1], "c": [1, 2], "c_total": 3}));
        // the live checks' case (xtask/src/live, plan item 37)
        let got = lean(&json!({"name": "a", "data": null, "children": [], "visible": true, "hide": false,
            "selected": true, "modifiers": [{"name": "m", "show_viewport": true, "options": {}}],
            "value": null, "custom_properties": {}, "items": [1, 2], "items_total": 2, "other_total": 2,
            "nodes": [1], "nodes_total": 3}));
        let want = json!({"name": "a", "selected": true, "modifiers": [{"name": "m"}], "value": null,
            "custom_properties": {}, "items": [1, 2], "other_total": 2, "nodes": [1], "nodes_total": 3});
        assert_eq!(got, want);
        // at every level; list items, numbers, other strings and the data keys stay
        let got = lean(&json!({"file": null, "needs_save": false, "frame": 0, "name": "", "objects": [
                {"name": "Cube", "parent": null, "visible": true, "selected": false, "modifiers": [], "modifiers_total": 0,
                 "children": ["a", null], "children_total": 2},
                {"name": "Lamp", "visible": false, "selected": true, "hide": true, "shape_keys": ["k"], "shape_keys_total": 7,
                 "materials": [null]}],
            "custom_properties": {"flag": false, "none": null, "list": []}, "value": [], "default": null,
            "checks": {"unused": {"count": 0, "items": [], "more": false},
                       "modifiers": [{"name": "Sub", "show_viewport": true, "show_render": false, "enabled": true}]},
            "selected": ["Lamp"], "selected_total": 1, "truncated": false, "ok": false}));
        let want = json!({"frame": 0, "name": "", "objects": [
                {"name": "Cube", "children": ["a", null]},
                {"name": "Lamp", "visible": false, "selected": true, "hide": true, "shape_keys": ["k"], "shape_keys_total": 7,
                 "materials": [null]}],
            "custom_properties": {"flag": false, "none": null, "list": []}, "value": [], "default": null,
            "checks": {"unused": {"count": 0}, "modifiers": [{"name": "Sub", "show_render": false}]},
            "selected": ["Lamp"], "ok": false});
        assert_eq!(got, want);
        assert_eq!(lean(&got), want); // an app from before, which left it out itself, gives the same
        assert_eq!(lean(&json!([{"a": null}, 3, "x"])), json!([{}, 3, "x"]));
        // a flag not on the lists keeps its false, a total without its list stays
        let kept = json!({"needs_restart": false, "count_total": 0});
        assert_eq!(lean(&kept), kept);
    }
}
