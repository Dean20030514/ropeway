// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Text the way the Python server wrote it (plan item 30: every reply byte for byte the same): `json.dumps` with
//! `ensure_ascii=False` in its two separator styles, Python's float `repr`, `format(x, "g")` and `repr()` of JSON
//! values (in argument and record error messages).

use serde_json::Value;

/// `json.dumps(value, ensure_ascii=False, separators=(",", ":"))`: a JSON-RPC message, a mailbox record.
pub fn compact(value: &Value) -> String {
    let mut out = String::new();
    write(&mut out, value, ",", ":", false);
    out
}

/// `json.dumps(value, ensure_ascii=False)`: a tool result's text, a quoted string in a message.
pub fn spaced(value: &Value) -> String {
    let mut out = String::new();
    write(&mut out, value, ", ", ": ", false);
    out
}

/// `json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))`: a confirmation's argument key.
pub fn sorted_compact(value: &Value) -> String {
    let mut out = String::new();
    write(&mut out, value, ",", ":", true);
    out
}

/// `json.dumps(value, indent=indent, ensure_ascii=False)`: the installer's files (Cursor's mcp.json, install.json).
pub fn indented(value: &Value, indent: usize) -> String {
    fn go(out: &mut String, value: &Value, indent: usize, level: usize) {
        let pad = |out: &mut String, level: usize| {
            out.push('\n');
            out.push_str(&" ".repeat(indent * level));
        };
        match value {
            Value::Array(items) if !items.is_empty() => {
                out.push('[');
                for (i, item) in items.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    pad(out, level + 1);
                    go(out, item, indent, level + 1);
                }
                pad(out, level);
                out.push(']');
            }
            Value::Object(map) if !map.is_empty() => {
                out.push('{');
                for (i, (key, item)) in map.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    pad(out, level + 1);
                    write_str(out, key);
                    out.push_str(": ");
                    go(out, item, indent, level + 1);
                }
                pad(out, level);
                out.push('}');
            }
            other => write(out, other, ", ", ": ", false),
        }
    }
    let mut out = String::new();
    go(&mut out, value, indent, 0);
    out
}

/// A JSON string literal of `text`, as `json.dumps(text, ensure_ascii=False)` writes it.
pub fn quote(text: &str) -> String {
    let mut out = String::new();
    write_str(&mut out, text);
    out
}

fn write(out: &mut String, value: &Value, item_sep: &str, key_sep: &str, sort: bool) {
    match value {
        Value::Null => out.push_str("null"),
        Value::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
        Value::Number(n) => out.push_str(&number(n, true)),
        Value::String(s) => write_str(out, s),
        Value::Array(items) => {
            out.push('[');
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push_str(item_sep);
                }
                write(out, item, item_sep, key_sep, sort);
            }
            out.push(']');
        }
        Value::Object(map) => {
            out.push('{');
            let mut keys: Vec<&String> = map.keys().collect();
            if sort {
                keys.sort();
            }
            for (i, key) in keys.into_iter().enumerate() {
                if i > 0 {
                    out.push_str(item_sep);
                }
                write_str(out, key);
                out.push_str(key_sep);
                write(out, &map[key.as_str()], item_sep, key_sep, sort);
            }
            out.push('}');
        }
    }
}

fn write_str(out: &mut String, text: &str) {
    out.push('"');
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
}

/// A JSON number as Python writes it: integers as they are, floats as `repr` (in JSON `NaN`, `Infinity`).
fn number(n: &serde_json::Number, json: bool) -> String {
    if let Some(i) = n.as_i64() {
        return i.to_string();
    }
    if let Some(u) = n.as_u64() {
        return u.to_string();
    }
    float_repr(n.as_f64().unwrap_or(f64::NAN), json)
}

/// The shortest digits that read back as `x` and the decimal point's position: x = 0.d1d2... * 10^point.
fn shortest(x: f64) -> (String, i32) {
    let text = format!("{:e}", x.abs());
    let (mantissa, exponent) = text.split_once('e').unwrap_or((&text, "0"));
    let digits: String = mantissa.chars().filter(|c| c.is_ascii_digit()).collect();
    let digits = digits.trim_end_matches('0');
    let digits = if digits.is_empty() { "0" } else { digits };
    (digits.to_string(), exponent.parse::<i32>().unwrap_or(0) + 1)
}

/// Python's `repr(float)`: shortest round trip, exponent form below 1e-4 and from 1e16 on; `json` for JSON's spelling
/// of the values that are not numbers.
pub fn float_repr(x: f64, json: bool) -> String {
    if x.is_nan() {
        return if json { "NaN" } else { "nan" }.to_string();
    }
    if x.is_infinite() {
        let word = if json { "Infinity" } else { "inf" };
        return if x < 0.0 { format!("-{word}") } else { word.to_string() };
    }
    let sign = if x.is_sign_negative() { "-" } else { "" };
    if x == 0.0 {
        return format!("{sign}0.0");
    }
    let (digits, point) = shortest(x);
    let n = digits.len() as i32;
    let body = if point <= -4 || point > 16 {
        let exp = point - 1;
        let mantissa = if n > 1 { format!("{}.{}", &digits[..1], &digits[1..]) } else { digits.clone() };
        format!("{mantissa}e{}{:02}", if exp < 0 { '-' } else { '+' }, exp.abs())
    } else if point <= 0 {
        format!("0.{}{}", "0".repeat((-point) as usize), digits)
    } else if point >= n {
        format!("{}{}.0", digits, "0".repeat((point - n) as usize))
    } else {
        format!("{}.{}", &digits[..point as usize], &digits[point as usize..])
    };
    format!("{sign}{body}")
}

/// Python's `format(x, "g")`: six significant digits, trailing zeros dropped, exponent form below 1e-4 and from 1e6.
pub fn g(x: f64) -> String {
    if !x.is_finite() {
        return float_repr(x, false);
    }
    if x == 0.0 {
        return if x.is_sign_negative() { "-0".to_string() } else { "0".to_string() };
    }
    let text = format!("{:.5e}", x);
    let (mantissa, exponent) = text.split_once('e').unwrap_or((&text, "0"));
    let exp: i32 = exponent.parse().unwrap_or(0);
    if (-4..6).contains(&exp) {
        let decimals = (5 - exp).max(0) as usize;
        let fixed = format!("{:.*}", decimals, x);
        strip_zeros(&fixed)
    } else {
        format!("{}e{}{:02}", strip_zeros(mantissa), if exp < 0 { '-' } else { '+' }, exp.abs())
    }
}

fn strip_zeros(text: &str) -> String {
    if text.contains('.') { text.trim_end_matches('0').trim_end_matches('.').to_string() } else { text.to_string() }
}

/// Python's `str()` of a JSON number: `1`, `0.5`, `1e-05`.
pub fn num_str(n: &serde_json::Number) -> String {
    number(n, false)
}

/// Python's `repr()` of a JSON value: `'text'`, `True`, `None`, `[1, 'a']`, `{'k': 1.0}`.
pub fn repr(value: &Value) -> String {
    match value {
        Value::Null => "None".to_string(),
        Value::Bool(b) => if *b { "True" } else { "False" }.to_string(),
        Value::Number(n) => number(n, false),
        Value::String(s) => repr_str(s),
        Value::Array(items) => {
            let parts: Vec<String> = items.iter().map(repr).collect();
            format!("[{}]", parts.join(", "))
        }
        Value::Object(map) => {
            let parts: Vec<String> = map.iter().map(|(k, v)| format!("{}: {}", repr_str(k), repr(v))).collect();
            format!("{{{}}}", parts.join(", "))
        }
    }
}

/// Python's `repr()` of a string: single quotes unless it holds one and no double quote; escapes for what Python does
/// not count as printable (an approximation of `str.isprintable` without Unicode tables: controls, separators and
/// format characters in the common blocks).
pub fn repr_str(text: &str) -> String {
    let quote = if text.contains('\'') && !text.contains('"') { '"' } else { '\'' };
    let mut out = String::new();
    out.push(quote);
    for c in text.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if !printable(c) => {
                let code = c as u32;
                if code <= 0xff {
                    out.push_str(&format!("\\x{code:02x}"));
                } else if code <= 0xffff {
                    out.push_str(&format!("\\u{code:04x}"));
                } else {
                    out.push_str(&format!("\\U{code:08x}"));
                }
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

fn printable(c: char) -> bool {
    let code = c as u32;
    !(code < 0x20
        || (0x7f..=0xa0).contains(&code)
        || code == 0xad
        || (0x2000..=0x200f).contains(&code)
        || (0x2028..=0x202f).contains(&code)
        || (0x205f..=0x206f).contains(&code)
        || code == 0x3000
        || code == 0xfeff
        || (0xfff9..=0xfffb).contains(&code)
        || (0xe000..=0xf8ff).contains(&code))
}

/// The first `limit` characters of `text`: Python's `f"{text:.80}"`.
pub fn cut(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

/// Python's `len()` of a string: characters, not bytes.
pub fn len(text: &str) -> usize {
    text.chars().count()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn floats_as_python_writes_them() {
        let cases = [
            (1e-05, "1e-05"),
            (1e16, "1e+16"),
            (1234567890123456.0, "1234567890123456.0"),
            (0.1, "0.1"),
            (5.0, "5.0"),
            (-0.0, "-0.0"),
            (1e300, "1e+300"),
            (2.5e-7, "2.5e-07"),
            (123456.789, "123456.789"),
            (0.0001, "0.0001"),
            (-11.249998842109246, "-11.249998842109246"),
        ];
        for (x, want) in cases {
            assert_eq!(float_repr(x, true), want, "{x}");
        }
    }

    #[test]
    fn g_as_python_formats() {
        for (x, want) in
            [(10.0, "10"), (0.3, "0.3"), (3900.0, "3900"), (1e6, "1e+06"), (0.0001, "0.0001"), (30.0, "30")]
        {
            assert_eq!(g(x), want, "{x}");
        }
    }

    #[test]
    fn dumps_styles() {
        let v = json!({"b": [1, 2.5, "x\"\n\u{1}é"], "a": null, "c": {}});
        assert_eq!(compact(&v), "{\"b\":[1,2.5,\"x\\\"\\n\\u0001é\"],\"a\":null,\"c\":{}}");
        assert_eq!(spaced(&v), "{\"b\": [1, 2.5, \"x\\\"\\n\\u0001é\"], \"a\": null, \"c\": {}}");
        assert_eq!(sorted_compact(&v), "{\"a\":null,\"b\":[1,2.5,\"x\\\"\\n\\u0001é\"],\"c\":{}}");
    }

    #[test]
    fn repr_as_python() {
        assert_eq!(
            repr(&json!(["a", 1, 1.0, true, null, {"k": "it's"}])),
            "['a', 1, 1.0, True, None, {'k': \"it's\"}]"
        );
        assert_eq!(repr_str("a\\b\n"), "'a\\\\b\\n'");
        assert_eq!(repr_str("张\u{7}"), "'张\\x07'");
    }
}
