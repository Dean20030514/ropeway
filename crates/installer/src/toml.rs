// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! A TOML 1.1 reader, a port of Python 3.15's tomllib (same rules for redefined tables, dotted keys and frozen inline
//! values, the same error messages except that keys and characters are quoted as JSON, plan item 40). The installer
//! only reads TOML, to check that its edit of Codex's config.toml leaves every other setting as it was (plan item
//! 30.2; the crates are serde_json, flate2 and windows-sys only).

use std::collections::BTreeMap;
use std::fmt;

pub type Table = BTreeMap<String, Toml>;

/// A TOML value. Tables compare without order, as Python's dicts do; a date or time is kept as a canonical string.
#[derive(Debug, Clone, PartialEq)]
pub enum Toml {
    Str(String),
    Int(i128),
    Float(f64),
    Bool(bool),
    Datetime(String),
    Array(Vec<Toml>),
    Table(Table),
}

#[derive(Debug, Clone, PartialEq)]
pub struct TomlError(pub String);

impl fmt::Display for TomlError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.0)
    }
}

type Res<T> = Result<T, TomlError>;

const FROZEN: u8 = 1;
const EXPLICIT_NEST: u8 = 2;

#[derive(Default)]
struct FlagNode {
    flags: u8,
    recursive: u8,
    nested: BTreeMap<String, FlagNode>,
}

#[derive(Default)]
struct Flags {
    root: BTreeMap<String, FlagNode>,
    pending: Vec<(Vec<String>, u8)>,
}

impl Flags {
    fn set(&mut self, key: &[String], flag: u8, recursive: bool) {
        let (stem, parent) = key.split_last().expect("a key has a part");
        let mut cont = &mut self.root;
        for k in parent {
            cont = &mut cont.entry(k.clone()).or_default().nested;
        }
        let node = cont.entry(stem.clone()).or_default();
        if recursive {
            node.recursive |= flag;
        } else {
            node.flags |= flag;
        }
    }

    fn unset_all(&mut self, key: &[String]) {
        let (stem, parent) = key.split_last().expect("a key has a part");
        let mut cont = &mut self.root;
        for k in parent {
            match cont.get_mut(k) {
                Some(node) => cont = &mut node.nested,
                None => return,
            }
        }
        cont.remove(stem);
    }

    fn is(&self, key: &[String], flag: u8) -> bool {
        let Some((stem, parent)) = key.split_last() else { return false };
        let mut cont = &self.root;
        for k in parent {
            let Some(node) = cont.get(k) else { return false };
            if node.recursive & flag != 0 {
                return true;
            }
            cont = &node.nested;
        }
        cont.get(stem).is_some_and(|node| (node.flags | node.recursive) & flag != 0)
    }

    fn finalize_pending(&mut self) {
        for (key, flag) in std::mem::take(&mut self.pending) {
            self.set(&key, flag, false);
        }
    }
}

/// The table at `key` (created as needed); with `access_lists` an array of tables stands for its last table.
fn nest<'a>(root: &'a mut Table, key: &[String], access_lists: bool) -> Option<&'a mut Table> {
    let mut cont = root;
    for k in key {
        let mut entry = cont.entry(k.clone()).or_insert_with(|| Toml::Table(Table::new()));
        if access_lists && let Toml::Array(items) = entry {
            entry = items.last_mut()?;
        }
        match entry {
            Toml::Table(t) => cont = t,
            _ => return None,
        }
    }
    Some(cont)
}

/// A key as TOML writes it quoted: `"a"."b c"`.
fn key_repr(key: &[String]) -> String {
    key.iter().map(|k| crate::text::quote(k)).collect::<Vec<_>>().join(".")
}

fn char_repr(c: char) -> String {
    crate::text::quote(&c.to_string())
}

fn is_ctrl(c: char) -> bool {
    (c as u32) < 32 || c as u32 == 127
}

fn illegal_basic(c: char) -> bool {
    is_ctrl(c) && c != '\t'
}

fn illegal_multiline(c: char) -> bool {
    is_ctrl(c) && c != '\t' && c != '\n'
}

fn is_ws(c: char) -> bool {
    c == ' ' || c == '\t'
}

fn is_bare(c: char) -> bool {
    c.is_ascii_alphanumeric() || c == '-' || c == '_'
}

struct Parser {
    src: Vec<char>,
}

impl Parser {
    fn err<T>(&self, msg: impl Into<String>, pos: usize) -> Res<T> {
        let lineno = self.src[..pos.min(self.src.len())].iter().filter(|&&c| c == '\n').count() + 1;
        let colno = match self.src[..pos.min(self.src.len())].iter().rposition(|&c| c == '\n') {
            Some(nl) => pos - nl,
            None => pos + 1,
        };
        let coord = if pos >= self.src.len() {
            "end of document".to_string()
        } else {
            format!("line {lineno}, column {colno}")
        };
        Err(TomlError(format!("{} (at {coord})", msg.into())))
    }

    fn at(&self, pos: usize) -> Option<char> {
        self.src.get(pos).copied()
    }

    fn starts_with(&self, pos: usize, text: &str) -> bool {
        (pos..).zip(text.chars()).all(|(i, c)| self.at(i) == Some(c))
    }

    fn skip(&self, mut pos: usize, chars: fn(char) -> bool) -> usize {
        while self.at(pos).is_some_and(chars) {
            pos += 1;
        }
        pos
    }

    fn find(&self, pos: usize, text: &str) -> Option<usize> {
        (pos..self.src.len()).find(|&i| self.starts_with(i, text))
    }

    fn skip_until(&self, pos: usize, expect: &str, error_on: fn(char) -> bool, error_on_eof: bool) -> Res<usize> {
        let new_pos = match self.find(pos, expect) {
            Some(p) => p,
            None if error_on_eof => {
                return self.err(format!("Expected {}", crate::text::quote(expect)), self.src.len());
            }
            None => self.src.len(),
        };
        if let Some(bad) = (pos..new_pos).find(|&i| error_on(self.src[i])) {
            return self.err(format!("Found invalid character {}", char_repr(self.src[bad])), bad);
        }
        Ok(new_pos)
    }

    fn skip_comment(&self, pos: usize) -> Res<usize> {
        if self.at(pos) == Some('#') { self.skip_until(pos + 1, "\n", illegal_basic, false) } else { Ok(pos) }
    }

    fn skip_comments_and_array_ws(&self, mut pos: usize) -> Res<usize> {
        loop {
            let before = pos;
            pos = self.skip(pos, |c| is_ws(c) || c == '\n');
            pos = self.skip_comment(pos)?;
            if pos == before {
                return Ok(pos);
            }
        }
    }

    fn parse(&self) -> Res<Table> {
        let mut data = Table::new();
        let mut flags = Flags::default();
        let mut header: Vec<String> = Vec::new();
        let mut pos = 0;
        loop {
            pos = self.skip(pos, is_ws);
            let Some(c) = self.at(pos) else { break };
            if c == '\n' {
                pos += 1;
                continue;
            }
            if is_bare(c) || c == '"' || c == '\'' {
                pos = self.key_value_rule(pos, &mut data, &mut flags, &header)?;
                pos = self.skip(pos, is_ws);
            } else if c == '[' {
                flags.finalize_pending();
                (pos, header) = if self.at(pos + 1) == Some('[') {
                    self.create_list_rule(pos, &mut data, &mut flags)?
                } else {
                    self.create_dict_rule(pos, &mut data, &mut flags)?
                };
                pos = self.skip(pos, is_ws);
            } else if c != '#' {
                return self.err("Invalid statement", pos);
            }
            pos = self.skip_comment(pos)?;
            match self.at(pos) {
                None => break,
                Some('\n') => pos += 1,
                Some(_) => return self.err("Expected newline or end of document after a statement", pos),
            }
        }
        Ok(data)
    }

    fn create_dict_rule(&self, pos: usize, data: &mut Table, flags: &mut Flags) -> Res<(usize, Vec<String>)> {
        let pos = self.skip(pos + 1, is_ws);
        let (pos, key) = self.parse_key(pos)?;
        if flags.is(&key, EXPLICIT_NEST) || flags.is(&key, FROZEN) {
            return self.err(format!("Cannot declare {} twice", key_repr(&key)), pos);
        }
        flags.set(&key, EXPLICIT_NEST, false);
        if nest(data, &key, true).is_none() {
            return self.err("Cannot overwrite a value", pos);
        }
        if !self.starts_with(pos, "]") {
            return self.err("Expected ']' at the end of a table declaration", pos);
        }
        Ok((pos + 1, key))
    }

    fn create_list_rule(&self, pos: usize, data: &mut Table, flags: &mut Flags) -> Res<(usize, Vec<String>)> {
        let pos = self.skip(pos + 2, is_ws);
        let (pos, key) = self.parse_key(pos)?;
        if flags.is(&key, FROZEN) {
            return self.err(format!("Cannot mutate immutable namespace {}", key_repr(&key)), pos);
        }
        flags.unset_all(&key);
        flags.set(&key, EXPLICIT_NEST, false);
        let (last, parent) = key.split_last().expect("a key has a part");
        let appended = nest(data, parent, true).and_then(|cont| match cont.get_mut(last) {
            Some(Toml::Array(items)) => {
                items.push(Toml::Table(Table::new()));
                Some(())
            }
            Some(_) => None,
            None => {
                cont.insert(last.clone(), Toml::Array(vec![Toml::Table(Table::new())]));
                Some(())
            }
        });
        if appended.is_none() {
            return self.err("Cannot overwrite a value", pos);
        }
        if !self.starts_with(pos, "]]") {
            return self.err("Expected ']]' at the end of an array declaration", pos);
        }
        Ok((pos + 2, key))
    }

    fn key_value_rule(&self, pos: usize, data: &mut Table, flags: &mut Flags, header: &[String]) -> Res<usize> {
        let (pos, key, value) = self.parse_key_value_pair(pos)?;
        let (stem, parent) = key.split_last().expect("a key has a part");
        let abs_parent: Vec<String> = header.iter().chain(parent).cloned().collect();
        for i in 1..key.len() {
            let cont_key: Vec<String> = header.iter().chain(&key[..i]).cloned().collect();
            if flags.is(&cont_key, EXPLICIT_NEST) {
                return self.err(format!("Cannot redefine namespace {}", key_repr(&cont_key)), pos);
            }
            flags.pending.push((cont_key, EXPLICIT_NEST));
        }
        if flags.is(&abs_parent, FROZEN) {
            return self.err(format!("Cannot mutate immutable namespace {}", key_repr(&abs_parent)), pos);
        }
        let Some(cont) = nest(data, &abs_parent, true) else { return self.err("Cannot overwrite a value", pos) };
        if cont.contains_key(stem) {
            return self.err("Cannot overwrite a value", pos);
        }
        if matches!(value, Toml::Table(_) | Toml::Array(_)) {
            let full: Vec<String> = header.iter().chain(&key).cloned().collect();
            flags.set(&full, FROZEN, true);
        }
        cont.insert(stem.clone(), value);
        Ok(pos)
    }

    fn parse_key_value_pair(&self, pos: usize) -> Res<(usize, Vec<String>, Toml)> {
        let (pos, key) = self.parse_key(pos)?;
        if self.at(pos) != Some('=') {
            return self.err("Expected '=' after a key in a key/value pair", pos);
        }
        let pos = self.skip(pos + 1, is_ws);
        let (pos, value) = self.parse_value(pos)?;
        Ok((pos, key, value))
    }

    fn parse_key(&self, pos: usize) -> Res<(usize, Vec<String>)> {
        let (pos, part) = self.parse_key_part(pos)?;
        let mut key = vec![part];
        let mut pos = self.skip(pos, is_ws);
        while self.at(pos) == Some('.') {
            pos = self.skip(pos + 1, is_ws);
            let (next, part) = self.parse_key_part(pos)?;
            key.push(part);
            pos = self.skip(next, is_ws);
        }
        Ok((pos, key))
    }

    fn parse_key_part(&self, pos: usize) -> Res<(usize, String)> {
        match self.at(pos) {
            Some(c) if is_bare(c) => {
                let end = self.skip(pos, is_bare);
                Ok((end, self.src[pos..end].iter().collect()))
            }
            Some('\'') => self.parse_literal_str(pos),
            Some('"') => self.parse_basic_str(pos + 1, false),
            _ => self.err("Invalid initial character for a key part", pos),
        }
    }

    fn parse_array(&self, pos: usize) -> Res<(usize, Toml)> {
        let mut array = Vec::new();
        let mut pos = self.skip_comments_and_array_ws(pos + 1)?;
        if self.starts_with(pos, "]") {
            return Ok((pos + 1, Toml::Array(array)));
        }
        loop {
            let (next, value) = self.parse_value(pos)?;
            array.push(value);
            pos = self.skip_comments_and_array_ws(next)?;
            match self.at(pos) {
                Some(']') => return Ok((pos + 1, Toml::Array(array))),
                Some(',') => {}
                _ => return self.err("Unclosed array", pos),
            }
            pos = self.skip_comments_and_array_ws(pos + 1)?;
            if self.starts_with(pos, "]") {
                return Ok((pos + 1, Toml::Array(array)));
            }
        }
    }

    fn parse_inline_table(&self, pos: usize) -> Res<(usize, Toml)> {
        let mut table = Table::new();
        let mut flags = Flags::default();
        let mut pos = self.skip_comments_and_array_ws(pos + 1)?;
        if self.starts_with(pos, "}") {
            return Ok((pos + 1, Toml::Table(table)));
        }
        loop {
            let (next, key, value) = self.parse_key_value_pair(pos)?;
            pos = next;
            let (stem, parent) = key.split_last().expect("a key has a part");
            if flags.is(&key, FROZEN) {
                return self.err(format!("Cannot mutate immutable namespace {}", key_repr(&key)), pos);
            }
            let Some(cont) = nest(&mut table, parent, false) else { return self.err("Cannot overwrite a value", pos) };
            if cont.contains_key(stem) {
                return self.err(format!("Duplicate inline table key {}", crate::text::quote(stem)), pos);
            }
            let compound = matches!(value, Toml::Table(_) | Toml::Array(_));
            cont.insert(stem.clone(), value);
            pos = self.skip_comments_and_array_ws(pos)?;
            match self.at(pos) {
                Some('}') => return Ok((pos + 1, Toml::Table(table))),
                Some(',') => {}
                _ => return self.err("Unclosed inline table", pos),
            }
            pos = self.skip_comments_and_array_ws(pos + 1)?;
            if self.starts_with(pos, "}") {
                return Ok((pos + 1, Toml::Table(table)));
            }
            if compound {
                flags.set(&key, FROZEN, true);
            }
        }
    }

    fn parse_escape(&self, pos: usize, multiline: bool) -> Res<(usize, String)> {
        let id: String = self.src[pos..(pos + 2).min(self.src.len())].iter().collect();
        let mut pos = pos + 2;
        if multiline && (id == "\\ " || id == "\\\t" || id == "\\\n") {
            if id != "\\\n" {
                pos = self.skip(pos, is_ws);
                match self.at(pos) {
                    None => return Ok((pos, String::new())),
                    Some('\n') => pos += 1,
                    Some(_) => return self.err("Unescaped '\\' in a string", pos),
                }
            }
            return Ok((self.skip(pos, |c| is_ws(c) || c == '\n'), String::new()));
        }
        let hex_len = match id.as_str() {
            "\\x" => 2,
            "\\u" => 4,
            "\\U" => 8,
            _ => 0,
        };
        if hex_len > 0 {
            let hex: String = self.src[pos..(pos + hex_len).min(self.src.len())].iter().collect();
            if hex.chars().count() != hex_len || !hex.chars().all(|c| c.is_ascii_hexdigit()) {
                return self.err("Invalid hex value", pos);
            }
            pos += hex_len;
            let code = u32::from_str_radix(&hex, 16).expect("hex digits");
            return match char::from_u32(code) {
                Some(c) => Ok((pos, c.to_string())),
                None => self.err("Escaped character is not a Unicode scalar value", pos),
            };
        }
        let replacement = match id.as_str() {
            "\\b" => '\u{8}',
            "\\t" => '\t',
            "\\n" => '\n',
            "\\f" => '\u{c}',
            "\\r" => '\r',
            "\\e" => '\u{1b}',
            "\\\"" => '"',
            "\\\\" => '\\',
            _ => return self.err("Unescaped '\\' in a string", pos),
        };
        Ok((pos, replacement.to_string()))
    }

    /// A basic string from just after its opening quote(s).
    fn parse_basic_str(&self, mut pos: usize, multiline: bool) -> Res<(usize, String)> {
        let error_on = if multiline { illegal_multiline } else { illegal_basic };
        let mut result = String::new();
        let mut start = pos;
        loop {
            let Some(c) = self.at(pos) else { return self.err("Unterminated string", pos) };
            if c == '"' {
                if !multiline {
                    result.extend(&self.src[start..pos]);
                    return Ok((pos + 1, result));
                }
                if self.starts_with(pos, "\"\"\"") {
                    result.extend(&self.src[start..pos]);
                    return Ok((pos + 3, result));
                }
                pos += 1;
                continue;
            }
            if c == '\\' {
                result.extend(&self.src[start..pos]);
                let (next, escaped) = self.parse_escape(pos, multiline)?;
                result.push_str(&escaped);
                pos = next;
                start = pos;
                continue;
            }
            if error_on(c) {
                return self.err(format!("Illegal character {}", char_repr(c)), pos);
            }
            pos += 1;
        }
    }

    fn parse_literal_str(&self, pos: usize) -> Res<(usize, String)> {
        let start = pos + 1;
        let end = self.skip_until(start, "'", illegal_basic, true)?;
        Ok((end + 1, self.src[start..end].iter().collect()))
    }

    fn parse_multiline_str(&self, pos: usize, literal: bool) -> Res<(usize, String)> {
        let mut pos = pos + 3;
        if self.at(pos) == Some('\n') {
            pos += 1;
        }
        let (delim, mut result) = if literal {
            let end = self.skip_until(pos, "'''", illegal_multiline, true)?;
            let text: String = self.src[pos..end].iter().collect();
            pos = end + 3;
            ('\'', text)
        } else {
            let (next, text) = self.parse_basic_str(pos, true)?;
            pos = next;
            ('"', text)
        };
        for _ in 0..2 {
            if self.at(pos) != Some(delim) {
                break;
            }
            result.push(delim);
            pos += 1;
        }
        Ok((pos, result))
    }

    fn parse_value(&self, pos: usize) -> Res<(usize, Toml)> {
        let c = self.at(pos);
        match c {
            Some('"') if self.starts_with(pos, "\"\"\"") => {
                return self.parse_multiline_str(pos, false).map(|(p, s)| (p, Toml::Str(s)));
            }
            Some('"') => return self.parse_basic_str(pos + 1, false).map(|(p, s)| (p, Toml::Str(s))),
            Some('\'') if self.starts_with(pos, "'''") => {
                return self.parse_multiline_str(pos, true).map(|(p, s)| (p, Toml::Str(s)));
            }
            Some('\'') => return self.parse_literal_str(pos).map(|(p, s)| (p, Toml::Str(s))),
            Some('t') if self.starts_with(pos, "true") => return Ok((pos + 4, Toml::Bool(true))),
            Some('f') if self.starts_with(pos, "false") => return Ok((pos + 5, Toml::Bool(false))),
            Some('[') => return self.parse_array(pos),
            Some('{') => return self.parse_inline_table(pos),
            _ => {}
        }
        if let Some((end, value)) = self.datetime(pos) {
            return match value {
                Some(v) => Ok((end, Toml::Datetime(v))),
                None => self.err("Invalid date or datetime", pos),
            };
        }
        if let Some((end, value)) = self.time(pos) {
            return Ok((end, Toml::Datetime(format!("time {value}"))));
        }
        if let Some((end, value)) = self.number(pos) {
            return Ok((end, value));
        }
        for special in ["inf", "nan", "-inf", "+inf", "-nan", "+nan"] {
            if self.starts_with(pos, special) {
                let x = match special.trim_start_matches(['+', '-']) {
                    "inf" => f64::INFINITY,
                    _ => f64::NAN,
                };
                let x = if special.starts_with('-') { -x } else { x };
                return Ok((pos + special.len(), Toml::Float(x)));
            }
        }
        self.err("Invalid value", pos)
    }

    /// `n` ASCII digits at `pos`.
    fn digits(&self, pos: usize, n: usize) -> Option<u32> {
        let s: String = self.src.get(pos..pos + n)?.iter().collect();
        if s.chars().all(|c| c.is_ascii_digit()) { s.parse().ok() } else { None }
    }

    /// RE_LOCALTIME at `pos`: (end, "HH:MM:SS.micros").
    fn time(&self, pos: usize) -> Option<(usize, String)> {
        let hour = self.digits(pos, 2).filter(|h| *h <= 23)?;
        if self.at(pos + 2) != Some(':') {
            return None;
        }
        let minute = self.digits(pos + 3, 2).filter(|m| *m <= 59)?;
        let mut end = pos + 5;
        let (mut second, mut micros) = (0, 0);
        if self.at(end) == Some(':')
            && let Some(s) = self.digits(end + 1, 2).filter(|s| *s <= 59)
        {
            second = s;
            end += 3;
            if self.at(end) == Some('.') && self.at(end + 1).is_some_and(|c| c.is_ascii_digit()) {
                let frac_end = self.skip(end + 1, |c| c.is_ascii_digit());
                let frac: String = self.src[end + 1..frac_end].iter().take(6).collect();
                micros = format!("{frac:0<6}").parse().expect("digits");
                end = frac_end;
            }
        }
        Some((end, format!("{hour:02}:{minute:02}:{second:02}.{micros:06}")))
    }

    /// RE_DATETIME at `pos`: (end, Some(canonical) or None when the date does not exist).
    fn datetime(&self, pos: usize) -> Option<(usize, Option<String>)> {
        let year = self.digits(pos, 4)?;
        if self.at(pos + 4) != Some('-') || self.at(pos + 7) != Some('-') {
            return None;
        }
        let month = self.digits(pos + 5, 2).filter(|m| (1..=12).contains(m))?;
        let day = self.digits(pos + 8, 2).filter(|d| (1..=31).contains(d))?;
        let leap = year % 4 == 0 && (year % 100 != 0 || year % 400 == 0);
        let days = [31, if leap { 29 } else { 28 }, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month as usize - 1];
        let valid = year >= 1 && day <= days;
        let date = format!("{year:04}-{month:02}-{day:02}");
        let mut end = pos + 10;
        let mut text = format!("date {date}");
        if matches!(self.at(end), Some('T' | 't' | ' '))
            && let Some((time_end, time)) = self.time(end + 1)
        {
            end = time_end;
            let offset = match self.at(end) {
                Some('Z' | 'z') => {
                    end += 1;
                    "+00:00".to_string()
                }
                Some(sign @ ('+' | '-')) => {
                    match (self.digits(end + 1, 2), self.at(end + 3), self.digits(end + 4, 2)) {
                        (Some(h), Some(':'), Some(m)) if h <= 23 && m <= 59 => {
                            end += 6;
                            if h == 0 && m == 0 { "+00:00".to_string() } else { format!("{sign}{h:02}:{m:02}") }
                        }
                        _ => String::new(),
                    }
                }
                _ => String::new(),
            };
            text = format!("datetime {date}T{time}{offset}");
        }
        Some((end, valid.then_some(text)))
    }

    /// RE_NUMBER at `pos`.
    fn number(&self, pos: usize) -> Option<(usize, Toml)> {
        let digits_with = |start: usize, ok: fn(char) -> bool| -> Option<usize> {
            // ok(_?ok)* from `start`: the end, or None when there is no first digit
            if !self.at(start).is_some_and(ok) {
                return None;
            }
            let mut end = start + 1;
            loop {
                if self.at(end).is_some_and(ok) {
                    end += 1;
                } else if self.at(end) == Some('_') && self.at(end + 1).is_some_and(ok) {
                    end += 2;
                } else {
                    return Some(end);
                }
            }
        };
        if self.at(pos) == Some('0') {
            let radix = match self.at(pos + 1) {
                Some('x') => Some((16, (|c: char| c.is_ascii_hexdigit()) as fn(char) -> bool)),
                Some('b') => Some((2, (|c: char| c == '0' || c == '1') as fn(char) -> bool)),
                Some('o') => Some((8, (|c: char| ('0'..='7').contains(&c)) as fn(char) -> bool)),
                _ => None,
            };
            if let Some((radix, ok)) = radix
                && let Some(end) = digits_with(pos + 2, ok)
            {
                let text: String = self.src[pos + 2..end].iter().filter(|c| **c != '_').collect();
                return Some((end, Toml::Int(i128::from_str_radix(&text, radix).ok()?)));
            }
        }
        let mut end = pos;
        if matches!(self.at(end), Some('+' | '-')) {
            end += 1;
        }
        if self.at(end) == Some('0') {
            end += 1;
        } else {
            end = digits_with(end, |c| c.is_ascii_digit()).filter(|_| self.at(end) != Some('0'))?;
        }
        let int_end = end;
        if self.at(end) == Some('.')
            && let Some(e) = digits_with(end + 1, |c| c.is_ascii_digit())
        {
            end = e;
        }
        if matches!(self.at(end), Some('e' | 'E')) {
            let mut e = end + 1;
            if matches!(self.at(e), Some('+' | '-')) {
                e += 1;
            }
            if let Some(e) = digits_with(e, |c| c.is_ascii_digit()) {
                end = e;
            }
        }
        let text: String = self.src[pos..end].iter().filter(|c| **c != '_').collect();
        if end == int_end {
            Some((end, Toml::Int(text.parse().ok()?)))
        } else {
            Some((end, Toml::Float(text.parse().ok()?)))
        }
    }
}

/// Parse a TOML document (as tomllib.loads: "\r\n" read as "\n").
pub fn parse(text: &str) -> Result<Table, TomlError> {
    Parser { src: text.replace("\r\n", "\n").chars().collect() }.parse()
}

/// A TOML value as JSON (dates and times as their canonical text; inf and nan as null).
pub fn to_json(value: &Toml) -> serde_json::Value {
    use serde_json::Value;
    match value {
        Toml::Str(s) | Toml::Datetime(s) => Value::String(s.clone()),
        Toml::Int(i) => i64::try_from(*i).map(Value::from).unwrap_or_else(|_| Value::from(*i as f64)),
        Toml::Float(x) => serde_json::Number::from_f64(*x).map(Value::Number).unwrap_or(Value::Null),
        Toml::Bool(b) => Value::Bool(*b),
        Toml::Array(items) => Value::Array(items.iter().map(to_json).collect()),
        Toml::Table(t) => Value::Object(t.iter().map(|(k, v)| (k.clone(), to_json(v))).collect()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::{Value, json};

    /// The corpus mcp/tests/toml_cases.json: [text, what tomllib reads (null: an error)], checked against Python's
    /// tomllib by mcp/tests/test_toml_cases.py. Dates read as "<datetime>", inf and nan as "<inf>", "<-inf>", "<nan>".
    fn as_corpus(value: &Toml) -> Value {
        match value {
            Toml::Datetime(_) => json!("<datetime>"),
            Toml::Float(x) if x.is_nan() => json!("<nan>"),
            Toml::Float(x) if x.is_infinite() => json!(if *x > 0.0 { "<inf>" } else { "<-inf>" }),
            Toml::Array(items) => Value::Array(items.iter().map(as_corpus).collect()),
            Toml::Table(t) => Value::Object(t.iter().map(|(k, v)| (k.clone(), as_corpus(v))).collect()),
            Toml::Int(i) => json!(*i as i64),
            other => to_json(other),
        }
    }

    #[test]
    fn reads_as_tomllib_does() {
        let corpus: Vec<(String, Value)> =
            serde_json::from_str(include_str!("../../../mcp/tests/toml_cases.json")).unwrap();
        assert!(corpus.len() > 60);
        let mut wrong = Vec::new();
        for (text, expected) in &corpus {
            let got = parse(text).map(|t| as_corpus(&Toml::Table(t)));
            let same = match (&got, expected) {
                (Err(_), Value::Null) => true,
                (Ok(v), e) => v == e,
                _ => false,
            };
            if !same {
                wrong.push(format!("{text:?}: got {got:?}, tomllib {expected}"));
            }
        }
        assert!(wrong.is_empty(), "{}", wrong.join("\n"));
    }

    #[test]
    fn errors_say_where() {
        assert_eq!(parse("a = 1\nb = \"x").unwrap_err().0, "Unterminated string (at end of document)");
        assert_eq!(parse("a = 1\na = 2\n").unwrap_err().0, "Cannot overwrite a value (at line 2, column 6)");
        assert_eq!(parse("[a]\n[a]").unwrap_err().0, "Cannot declare \"a\" twice (at line 2, column 3)");
    }

    #[test]
    fn tables_compare_without_order() {
        assert_eq!(parse("a = 1\nb = 2").unwrap(), parse("b = 2\na = 1").unwrap());
        assert_ne!(parse("a = nan").unwrap(), parse("a = nan").unwrap()); // as Python: nan is not nan
    }
}
