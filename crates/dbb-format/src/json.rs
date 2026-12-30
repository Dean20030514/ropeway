// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! JSON as Python's `json` module read and wrote the package files (plan item 29.2): `loads` gives what
//! `json.loads(text, parse_constant=...)` gave (an integer is an int, anything with a fraction or an exponent a float,
//! a key given twice keeps its first place and its last value) and fails with its messages; `dumps` writes the bytes
//! `json.dumps(ensure_ascii=True, allow_nan=False)` wrote, compact or with `indent=2`.
//!
//! Differences (known limitations): an integer beyond 64 bits, a `\u` escape of a lone surrogate and arrays and objects
//! in each other beyond [`DEPTH`], which Python read, are refused here.

use crate::num;
use crate::value::{Dict, Value};
use crate::{Error, Result};

/// How many arrays and objects may be open in each other. The reader, and whatever goes through what it gives, calls
/// itself once for each: 20,000 of them overflow the stack, which ends Blender (root plan item 145). Daz Studio's own files
/// need 13 at most (3,854 of Genesis 9's, 2026-12-29), our packages 10; the server's reader, serde_json, stops here too.
pub const DEPTH: usize = 128;

/// `json.JSONDecodeError`'s text: "<msg>: line L column C (char P)", P counted in characters
fn decode_error(text: &str, msg: &str, byte_pos: usize) -> String {
    let before = &text[..byte_pos];
    let pos = before.chars().count();
    let line = before.matches('\n').count() + 1;
    let col = match before.rfind('\n') {
        Some(i) => before[i + 1..].chars().count() + 1,
        None => pos + 1,
    };
    format!("{msg}: line {line} column {col} (char {pos})")
}

struct Parser<'a> {
    text: &'a str,
    b: &'a [u8],
    i: usize,
    /// how many arrays and objects are open
    depth: usize,
    /// `parse_constant` for NaN, Infinity and -Infinity: the message of the ValueError it raises (None: they are
    /// floats, as `json.loads` without it reads them)
    constant: Option<&'a dyn Fn(&str) -> String>,
}

type PResult<T> = std::result::Result<T, String>;

impl<'a> Parser<'a> {
    fn err<T>(&self, msg: &str, at: usize) -> PResult<T> {
        Err(decode_error(self.text, msg, at))
    }

    fn ws(&mut self) {
        while let Some(&c) = self.b.get(self.i) {
            if matches!(c, b' ' | b'\t' | b'\n' | b'\r') {
                self.i += 1;
            } else {
                break;
            }
        }
    }

    fn value(&mut self) -> PResult<Value> {
        let start = self.i;
        let Some(&c) = self.b.get(self.i) else { return self.err("Expecting value", start) };
        match c {
            b'"' => {
                self.i += 1;
                Ok(Value::Str(self.string(start)?))
            }
            b'{' | b'[' => {
                if self.depth == DEPTH {
                    return self.err(&format!("Nested more than {DEPTH} levels deep"), start);
                }
                self.i += 1;
                self.depth += 1;
                let v = if c == b'{' { self.object() } else { self.array() };
                self.depth -= 1;
                v
            }
            b'n' if self.b[self.i..].starts_with(b"null") => {
                self.i += 4;
                Ok(Value::Null)
            }
            b't' if self.b[self.i..].starts_with(b"true") => {
                self.i += 4;
                Ok(Value::Bool(true))
            }
            b'f' if self.b[self.i..].starts_with(b"false") => {
                self.i += 5;
                Ok(Value::Bool(false))
            }
            b'N' if self.b[self.i..].starts_with(b"NaN") => self.constant_value("NaN", f64::NAN),
            b'I' if self.b[self.i..].starts_with(b"Infinity") => self.constant_value("Infinity", f64::INFINITY),
            b'-' if self.b[self.i..].starts_with(b"-Infinity") => self.constant_value("-Infinity", f64::NEG_INFINITY),
            b'-' | b'0'..=b'9' => self.number(start),
            _ => self.err("Expecting value", start),
        }
    }

    fn constant_value(&mut self, name: &str, x: f64) -> PResult<Value> {
        match self.constant {
            Some(c) => Err(c(name)),
            None => {
                self.i += name.len();
                Ok(Value::Float(x))
            }
        }
    }

    /// `-?(0|[1-9]\d*)(\.\d+)?([eE][-+]?\d+)?`, as Python's scanner matches it
    fn number(&mut self, start: usize) -> PResult<Value> {
        let b = self.b;
        let mut i = start;
        if b.get(i) == Some(&b'-') {
            i += 1;
        }
        match b.get(i) {
            Some(b'0') => i += 1,
            Some(b'1'..=b'9') => {
                while b.get(i).is_some_and(u8::is_ascii_digit) {
                    i += 1;
                }
            }
            _ => return self.err("Expecting value", start),
        }
        let int_end = i;
        let mut is_float = false;
        if b.get(i) == Some(&b'.') && b.get(i + 1).is_some_and(u8::is_ascii_digit) {
            i += 2;
            while b.get(i).is_some_and(u8::is_ascii_digit) {
                i += 1;
            }
            is_float = true;
        }
        if matches!(b.get(i), Some(b'e' | b'E')) {
            let mut j = i + 1;
            if matches!(b.get(j), Some(b'+' | b'-')) {
                j += 1;
            }
            if b.get(j).is_some_and(u8::is_ascii_digit) {
                while b.get(j).is_some_and(u8::is_ascii_digit) {
                    j += 1;
                }
                i = j;
                is_float = true;
            }
        }
        let s = &self.text[start..i];
        self.i = i;
        if is_float {
            return Ok(Value::Float(s.parse::<f64>().expect("a JSON number")));
        }
        match self.text[start..int_end].parse::<i64>() {
            Ok(v) => Ok(Value::Int(v)),
            Err(_) => self.err("Integer beyond 64 bits (not supported)", start),
        }
    }

    /// The rest of a string after its opening quote at `begin`
    fn string(&mut self, begin: usize) -> PResult<String> {
        let mut out = String::new();
        loop {
            let chunk = self.i;
            while let Some(&c) = self.b.get(self.i) {
                if c == b'"' || c == b'\\' || c < 0x20 {
                    break;
                }
                self.i += 1;
            }
            out.push_str(&self.text[chunk..self.i]);
            let Some(&c) = self.b.get(self.i) else { return self.err("Unterminated string starting at", begin) };
            match c {
                b'"' => {
                    self.i += 1;
                    return Ok(out);
                }
                b'\\' => {
                    let at = self.i;
                    let Some(&e) = self.b.get(self.i + 1) else {
                        return self.err("Unterminated string starting at", begin);
                    };
                    self.i += 2;
                    match e {
                        b'"' => out.push('"'),
                        b'\\' => out.push('\\'),
                        b'/' => out.push('/'),
                        b'b' => out.push('\u{8}'),
                        b'f' => out.push('\u{c}'),
                        b'n' => out.push('\n'),
                        b'r' => out.push('\r'),
                        b't' => out.push('\t'),
                        b'u' => {
                            let hi = self.hex4(at)?;
                            let c = if (0xd800..0xdc00).contains(&hi)
                                && self.b.get(self.i) == Some(&b'\\')
                                && self.b.get(self.i + 1) == Some(&b'u')
                            {
                                let save = self.i;
                                self.i += 2;
                                let lo = self.hex4(save)?;
                                if (0xdc00..0xe000).contains(&lo) {
                                    char::from_u32(0x10000 + ((hi - 0xd800) << 10) + (lo - 0xdc00))
                                } else {
                                    self.i = save;
                                    None
                                }
                            } else {
                                char::from_u32(hi)
                            };
                            match c {
                                Some(c) => out.push(c),
                                None => return self.err("Lone surrogate in a \\u escape (not supported)", at),
                            }
                        }
                        _ => return self.err("Invalid \\escape", at),
                    }
                }
                _ => return self.err("Invalid control character at", self.i),
            }
        }
    }

    /// The four hex digits after `\u` (the backslash at `at`)
    fn hex4(&mut self, at: usize) -> PResult<u32> {
        let digits = self.b.get(self.i..self.i + 4).filter(|d| d.iter().all(u8::is_ascii_hexdigit));
        let Some(d) = digits else { return self.err("Invalid \\uXXXX escape", at + 1) };
        self.i += 4;
        Ok(u32::from_str_radix(std::str::from_utf8(d).expect("ASCII"), 16).expect("hex"))
    }

    fn object(&mut self) -> PResult<Value> {
        let mut d = Dict::new();
        self.ws();
        if self.b.get(self.i) == Some(&b'}') {
            self.i += 1;
            return Ok(Value::Dict(d));
        }
        loop {
            if self.b.get(self.i) != Some(&b'"') {
                return self.err("Expecting property name enclosed in double quotes", self.i);
            }
            let begin = self.i;
            self.i += 1;
            let key = self.string(begin)?;
            self.ws();
            if self.b.get(self.i) != Some(&b':') {
                return self.err("Expecting ':' delimiter", self.i);
            }
            self.i += 1;
            self.ws();
            let v = self.value()?;
            d.insert(key, v);
            self.ws();
            match self.b.get(self.i) {
                Some(b'}') => {
                    self.i += 1;
                    return Ok(Value::Dict(d));
                }
                Some(b',') => {
                    let comma = self.i;
                    self.i += 1;
                    self.ws();
                    if self.b.get(self.i) == Some(&b'}') {
                        return self.err("Illegal trailing comma before end of object", comma);
                    }
                }
                _ => return self.err("Expecting ',' delimiter", self.i),
            }
        }
    }

    fn array(&mut self) -> PResult<Value> {
        let mut items = Vec::new();
        self.ws();
        if self.b.get(self.i) == Some(&b']') {
            self.i += 1;
            return Ok(Value::List(items));
        }
        loop {
            items.push(self.value()?);
            self.ws();
            match self.b.get(self.i) {
                Some(b']') => {
                    self.i += 1;
                    return Ok(Value::List(items));
                }
                Some(b',') => {
                    let comma = self.i;
                    self.i += 1;
                    self.ws();
                    if self.b.get(self.i) == Some(&b']') {
                        return self.err("Illegal trailing comma before end of array", comma);
                    }
                }
                _ => return self.err("Expecting ',' delimiter", self.i),
            }
        }
    }
}

/// `json.loads(text, parse_constant=...)`: the value, or the message of the error Python raised (`constant` gives the
/// message for NaN, Infinity and -Infinity)
pub fn loads(text: &str, constant: &dyn Fn(&str) -> String) -> std::result::Result<Value, String> {
    parse(text, Some(constant))
}

/// `json.loads(text)`: NaN, Infinity and -Infinity are floats
pub fn loads_any(text: &str) -> std::result::Result<Value, String> {
    parse(text, None)
}

fn parse(text: &str, constant: Option<&dyn Fn(&str) -> String>) -> std::result::Result<Value, String> {
    let mut p = Parser { text, b: text.as_bytes(), i: 0, depth: 0, constant };
    if text.starts_with('\u{feff}') {
        return p.err("Unexpected UTF-8 BOM (decode using utf-8-sig)", 0);
    }
    p.ws();
    let v = p.value()?;
    p.ws();
    if p.i != p.b.len() {
        return p.err("Extra data", p.i);
    }
    Ok(v)
}

/// `bytes.decode("utf-8")`'s error message for bytes that are not UTF-8, as Python words it
pub fn utf8_error(data: &[u8], e: &std::str::Utf8Error) -> String {
    let at = e.valid_up_to();
    let start = data[at];
    let reason = match e.error_len() {
        None => "unexpected end of data",
        Some(_) if start < 0xc2 || start > 0xf4 => "invalid start byte",
        Some(_) => "invalid continuation byte",
    };
    // the bytes Python names: the sequence cut off at the end, or the bytes before the first that cannot continue it
    let n = e.error_len().unwrap_or(data.len() - at);
    if n > 1 {
        format!("'utf-8' codec can't decode bytes in position {at}-{}: {reason}", at + n - 1)
    } else {
        format!("'utf-8' codec can't decode byte 0x{start:02x} in position {at}: {reason}")
    }
}

/// `json.dumps(v, ensure_ascii=True, allow_nan=False)` compact (separators "," and ":") or with `indent=2` and
/// separators "," and ": ". ValueError for a float that is not finite, TypeError for a value of another type.
pub fn dumps(v: &Value, pretty: bool) -> Result<String> {
    let mut out = String::new();
    write(&mut out, v, Style { pretty, ascii: true }, 0)?;
    Ok(out)
}

/// `json.dumps(v, ensure_ascii=False, allow_nan=False, separators=(",", ":"))`: compact, characters beyond ASCII as
/// they are (control characters, `"` and `\` still escaped)
pub fn dumps_unicode(v: &Value) -> Result<String> {
    let mut out = String::new();
    write(&mut out, v, Style { pretty: false, ascii: false }, 0)?;
    Ok(out)
}

#[derive(Clone, Copy)]
struct Style {
    pretty: bool,
    ascii: bool,
}

fn newline(out: &mut String, level: usize) {
    out.push('\n');
    for _ in 0..level {
        out.push_str("  ");
    }
}

fn write(out: &mut String, v: &Value, style: Style, level: usize) -> Result<()> {
    let pretty = style.pretty;
    match v {
        Value::Null => out.push_str("null"),
        Value::Bool(true) => out.push_str("true"),
        Value::Bool(false) => out.push_str("false"),
        Value::Int(i) => out.push_str(&i.to_string()),
        Value::Float(f) => float(out, *f)?,
        Value::Str(s) => string(out, s, style.ascii),
        Value::List(items) => list(out, items, style, level)?,
        Value::Arr(a) => list(out, &a.to_lists(), style, level)?,
        Value::Dict(d) => {
            if d.is_empty() {
                out.push_str("{}");
                return Ok(());
            }
            out.push('{');
            for (n, (k, item)) in d.iter().enumerate() {
                if n > 0 {
                    out.push(',');
                }
                if pretty {
                    newline(out, level + 1);
                }
                string(out, k, style.ascii);
                out.push_str(if pretty { ": " } else { ":" });
                write(out, item, style, level + 1)?;
            }
            if pretty {
                newline(out, level);
            }
            out.push('}');
        }
        Value::Other(o) => match &o.items {
            Some(items) => list(out, items, style, level)?,
            None => return Err(Error::Type(format!("Object of type {} is not JSON serializable", o.type_name))),
        },
    }
    Ok(())
}

fn list(out: &mut String, items: &[Value], style: Style, level: usize) -> Result<()> {
    let pretty = style.pretty;
    if items.is_empty() {
        out.push_str("[]");
        return Ok(());
    }
    out.push('[');
    for (n, item) in items.iter().enumerate() {
        if n > 0 {
            out.push(',');
        }
        if pretty {
            newline(out, level + 1);
        }
        write(out, item, style, level + 1)?;
    }
    if pretty {
        newline(out, level);
    }
    out.push(']');
    Ok(())
}

fn float(out: &mut String, f: f64) -> Result<()> {
    if !f.is_finite() {
        let r = if f.is_nan() { "nan" } else if f > 0.0 { "inf" } else { "-inf" };
        return Err(Error::Value(format!("Out of range float values are not JSON compliant: {r}")));
    }
    out.push_str(&num::repr(f));
    Ok(())
}

/// A str as json.dumps writes it: with ensure_ascii printable ASCII as it is and the rest escaped, without it only
/// control characters escaped
fn string(out: &mut String, s: &str, ascii: bool) {
    out.push('"');
    for c in s.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            '\u{8}' => out.push_str("\\b"),
            '\u{c}' => out.push_str("\\f"),
            ' '..='~' => out.push(c),
            c if !ascii && c >= ' ' => out.push(c),
            c => {
                let mut units = [0u16; 2];
                for u in c.encode_utf16(&mut units) {
                    out.push_str(&format!("\\u{u:04x}"));
                }
            }
        }
    }
    out.push('"');
}

#[cfg(test)]
mod tests {
    use super::*;

    fn constant(name: &str) -> String {
        format!("{name} is not allowed in exchange packages")
    }

    fn parse(s: &str) -> std::result::Result<Value, String> {
        loads(s, &constant)
    }

    #[test]
    fn values_are_pythons() {
        let v = parse(r#"{"a": [1, -0, 2.5, 1e3, 1E-2, -1.5e+2], "b": null, "c": true, "a": "x"}"#).unwrap();
        assert_eq!(v.repr(), "{'a': 'x', 'b': None, 'c': True}");
        let v = parse("[1, -0, 2.5, 1e3, 1E-2, -1.5e+2, 1e400]").unwrap();
        assert_eq!(v.repr(), "[1, 0, 2.5, 1000.0, 0.01, -150.0, inf]");
        let v = parse(r#""\u00e9\ud83d\ude00\/\n""#).unwrap();
        assert_eq!(v.as_str(), Some("é😀/\n"));
    }

    #[test]
    fn errors_are_pythons() {
        assert_eq!(parse("").unwrap_err(), "Expecting value: line 1 column 1 (char 0)");
        assert_eq!(parse("[1,]").unwrap_err(), "Illegal trailing comma before end of array: line 1 column 3 (char 2)");
        assert_eq!(parse("{\"a\" 1}").unwrap_err(), "Expecting ':' delimiter: line 1 column 6 (char 5)");
        assert_eq!(parse("{\n \"a\": 1 \"b\"}").unwrap_err(), "Expecting ',' delimiter: line 2 column 9 (char 10)");
        assert_eq!(parse("{1: 2}").unwrap_err(),
                   "Expecting property name enclosed in double quotes: line 1 column 2 (char 1)");
        assert_eq!(parse("[1] x").unwrap_err(), "Extra data: line 1 column 5 (char 4)");
        assert_eq!(parse("\"abc").unwrap_err(), "Unterminated string starting at: line 1 column 1 (char 0)");
        assert_eq!(parse("[NaN]").unwrap_err(), "NaN is not allowed in exchange packages");
        assert_eq!(parse("-Infinity").unwrap_err(), "-Infinity is not allowed in exchange packages");
        assert_eq!(parse("\"a\u{1}\"").unwrap_err(), "Invalid control character at: line 1 column 3 (char 2)");
        assert_eq!(parse("\"\\x\"").unwrap_err(), "Invalid \\escape: line 1 column 2 (char 1)");
        assert_eq!(parse("[-]").unwrap_err(), "Expecting value: line 1 column 2 (char 1)");
        let bad = b"{\"a\": \"\xff\"}";
        assert_eq!(utf8_error(bad, &std::str::from_utf8(std::hint::black_box(bad)).unwrap_err()),
                   "'utf-8' codec can't decode byte 0xff in position 7: invalid start byte");
        // as Python words them (each checked against Python 3.13 and 3.14)
        for (bytes, want) in [
            (&b"\"\xe2\x82"[..], "bytes in position 1-2: unexpected end of data"),
            (&b"\"\xe2\x82\""[..], "bytes in position 1-2: invalid continuation byte"),
            (&b"\xc0\x80"[..], "byte 0xc0 in position 0: invalid start byte"),
            (&b"\xed\xa0\x80"[..], "byte 0xed in position 0: invalid continuation byte"),
            (&b"ab\xf0\x9f\x98"[..], "bytes in position 2-4: unexpected end of data"),
            (&b"a\xe2"[..], "byte 0xe2 in position 1: unexpected end of data"),
        ] {
            let e = std::str::from_utf8(std::hint::black_box(bytes)).unwrap_err();
            assert_eq!(utf8_error(bytes, &e), format!("'utf-8' codec can't decode {want}"));
        }
        assert_eq!(parse("\"\\u12\"").unwrap_err(), "Invalid \\uXXXX escape: line 1 column 3 (char 2)");
        assert_eq!(parse("{\"a\":1 ,  }").unwrap_err(),
                   "Illegal trailing comma before end of object: line 1 column 8 (char 7)");
        for (s, want) in [("  ", "Expecting value: line 1 column 3 (char 2)"), ("01", "Extra data: line 1 column 2 (char 1)"),
                          ("1.5e+", "Extra data: line 1 column 4 (char 3)"), ("tru", "Expecting value: line 1 column 1 (char 0)"),
                          ("{\"a\"", "Expecting ':' delimiter: line 1 column 5 (char 4)"), ("[1 2]", "Expecting ',' delimiter: line 1 column 4 (char 3)")] {
            assert_eq!(parse(s).unwrap_err(), want, "{s}");
        }
    }

    #[test]
    fn deep_nesting_is_an_error() {
        let nested = |open: &str, n: usize, close: &str| format!("{}1{}", open.repeat(n), close.repeat(n));
        // 128 are read; the bracket of the 129th is the one that is named, whatever comes after it
        for (open, close, char) in [("[", "]", 128), ("{\"a\":", "}", 640), ("[{\"a\":", "}]", 384)] {
            let levels = open.matches(['[', '{']).count();
            assert!(parse(&nested(open, 128 / levels, close)).is_ok(), "{open}");
            let want = format!("Nested more than 128 levels deep: line 1 column {} (char {char})", char + 1);
            for n in [128 / levels + 1, 20_000] {
                assert_eq!(parse(&nested(open, n, close)).unwrap_err(), want, "{open} {n}");
                assert_eq!(loads_any(&open.repeat(n)).unwrap_err(), want, "{open} {n}, never closed");
            }
        }
        // those beside each other do not count
        assert!(parse(&format!("[{}1]", "[[]],{},".repeat(500))).is_ok());
    }

    #[test]
    fn written_as_python_writes() {
        let v = parse(r#"{"a": [1, 2.0, 1e-05, 1e16, 0.1], "e": [], "d": {}, "s": "é\u007f\"", "n": null}"#).unwrap();
        assert_eq!(dumps(&v, false).unwrap(),
                   r#"{"a":[1,2.0,1e-05,1e+16,0.1],"e":[],"d":{},"s":"\u00e9\u007f\"","n":null}"#);
        let v = parse(r#"{"a": [1, {"b": []}], "c": {}}"#).unwrap();
        assert_eq!(dumps(&v, true).unwrap(), "{\n  \"a\": [\n    1,\n    {\n      \"b\": []\n    }\n  ],\n  \"c\": {}\n}");
        assert_eq!(dumps(&Value::str("😀"), false).unwrap(), "\"\\ud83d\\ude00\"");
        let e = dumps(&Value::List(vec![Value::Float(f64::NAN)]), false).unwrap_err();
        assert_eq!(e.to_string(), "Out of range float values are not JSON compliant: nan");
    }
}
