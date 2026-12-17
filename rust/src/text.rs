// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Small text helpers. JSON is written by serde_json itself: compact (`value.to_string()`) for tool results, JSON-RPC
//! messages and mailbox records, pretty for the installer's files (plan item 40).

use serde_json::Value;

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
}
