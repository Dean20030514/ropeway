// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Python's string rules where the old modules relied on them: `str.isspace` (which is also `\s` of `re`),
//! `str.isdecimal` (`\d`), `splitlines`, `split()`, `strip()` and `float(str)`. The character tables were made from
//! the Python inside Blender 5.2 and 5.3 (3.13.13, Unicode 15.1.0).

/// `c.isspace()`: Unicode whitespace as Python has it
pub fn is_space(c: char) -> bool {
    matches!(c as u32,
        0x09..=0x0d | 0x1c..=0x1f | 0x20 | 0x85 | 0xa0 | 0x1680 | 0x2000..=0x200a | 0x2028 | 0x2029 | 0x202f | 0x205f
        | 0x3000)
}

/// the first code point of each run of ten decimal digits (Unicode category Nd: every run is 0-9 in order)
const DECIMAL_ZEROS: [u32; 68] = [
    0x30, 0x660, 0x6f0, 0x7c0, 0x966, 0x9e6, 0xa66, 0xae6, 0xb66, 0xbe6, 0xc66, 0xce6, 0xd66, 0xde6, 0xe50, 0xed0,
    0xf20, 0x1040, 0x1090, 0x17e0, 0x1810, 0x1946, 0x19d0, 0x1a80, 0x1a90, 0x1b50, 0x1bb0, 0x1c40, 0x1c50, 0xa620,
    0xa8d0, 0xa900, 0xa9d0, 0xa9f0, 0xaa50, 0xabf0, 0xff10, 0x104a0, 0x10d30, 0x11066, 0x110f0, 0x11136, 0x111d0,
    0x112f0, 0x11450, 0x114d0, 0x11650, 0x116c0, 0x11730, 0x118e0, 0x11950, 0x11c50, 0x11d50, 0x11da0, 0x11f50,
    0x16a60, 0x16ac0, 0x16b50, 0x1d7ce, 0x1d7d8, 0x1d7e2, 0x1d7ec, 0x1d7f6, 0x1e140, 0x1e2f0, 0x1e4f0, 0x1e950,
    0x1fbf0,
];

/// the value of a decimal digit (`c.isdecimal()`, `\d` of `re`)
pub fn decimal_value(c: char) -> Option<u32> {
    let c = c as u32;
    let i = DECIMAL_ZEROS.partition_point(|&z| z <= c);
    (i > 0 && c - DECIMAL_ZEROS[i - 1] < 10).then(|| c - DECIMAL_ZEROS[i - 1])
}

pub fn is_decimal(c: char) -> bool {
    decimal_value(c).is_some()
}

/// `s.strip()`
pub fn strip(s: &str) -> &str {
    s.trim_matches(is_space)
}

/// `s.split()`
pub fn split_ws(s: &str) -> Vec<&str> {
    s.split(is_space).filter(|p| !p.is_empty()).collect()
}

/// `s.splitlines()`
pub fn splitlines(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut start = 0;
    let mut it = s.char_indices().peekable();
    while let Some((i, c)) = it.next() {
        if matches!(c, '\n' | '\r' | '\x0b' | '\x0c' | '\x1c' | '\x1d' | '\x1e' | '\u{85}' | '\u{2028}' | '\u{2029}') {
            out.push(&s[start..i]);
            let mut end = i + c.len_utf8();
            if c == '\r' && it.peek().is_some_and(|&(_, n)| n == '\n') {
                it.next();
                end += 1;
            }
            start = end;
        }
    }
    if start < s.len() {
        out.push(&s[start..]);
    }
    out
}

/// `repr(s)` of a str, for messages (characters Python would escape beyond ASCII's controls are kept)
pub fn repr_str(s: &str) -> String {
    let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
    let mut out = String::with_capacity(s.len() + 2);
    out.push(quote);
    for c in s.chars() {
        match c {
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if c == quote => {
                out.push('\\');
                out.push(c);
            }
            c if (c as u32) < 0x20 || c as u32 == 0x7f || (0x80..0xa0).contains(&(c as u32)) => {
                out.push_str(&format!("\\x{:02x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push(quote);
    out
}

/// `float(s)`: None where Python raises ValueError
pub fn parse_float(s: &str) -> Option<f64> {
    // as Python: Unicode spaces and digits to ASCII first (any other non-ASCII character is an error), then stripped
    let mut ascii = String::with_capacity(s.len());
    for c in s.chars() {
        if let Some(d) = decimal_value(c) {
            ascii.push(char::from(b'0' + d as u8));
        } else if is_space(c) {
            ascii.push(' ');
        } else if c.is_ascii() {
            ascii.push(c);
        } else {
            return None;
        }
    }
    let t = ascii.trim_matches(|c: char| c.is_ascii_whitespace() || ('\x1c'..='\x1f').contains(&c));
    // underscores only between digits
    let b = t.as_bytes();
    let mut clean = String::with_capacity(t.len());
    for (i, &c) in b.iter().enumerate() {
        if c == b'_' {
            let ok = i > 0 && b[i - 1].is_ascii_digit() && b.get(i + 1).is_some_and(u8::is_ascii_digit);
            if !ok {
                return None;
            }
        } else {
            clean.push(c as char);
        }
    }
    let (sign, body) = match clean.as_bytes().first() {
        Some(b'-') => (-1.0, &clean[1..]),
        Some(b'+') => (1.0, &clean[1..]),
        _ => (1.0, &clean[..]),
    };
    let lower = body.to_ascii_lowercase();
    match lower.as_str() {
        "inf" | "infinity" => return Some(sign * f64::INFINITY),
        "nan" => return Some(f64::NAN.copysign(sign)),
        _ => {}
    }
    // digits [. digits] | . digits, then e [sign] digits
    let bytes = lower.as_bytes();
    let mut i = 0;
    let digits = |i: &mut usize| {
        let s = *i;
        while *i < bytes.len() && bytes[*i].is_ascii_digit() {
            *i += 1;
        }
        *i - s
    };
    let mut n = digits(&mut i);
    if i < bytes.len() && bytes[i] == b'.' {
        i += 1;
        n += digits(&mut i);
    }
    if n == 0 {
        return None;
    }
    if i < bytes.len() && bytes[i] == b'e' {
        i += 1;
        if i < bytes.len() && (bytes[i] == b'+' || bytes[i] == b'-') {
            i += 1;
        }
        if digits(&mut i) == 0 {
            return None;
        }
    }
    if i != bytes.len() {
        return None;
    }
    lower.parse::<f64>().ok().map(|v| sign * v)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tables() {
        assert!(is_space('\u{3000}') && is_space('\x1f') && !is_space('\u{200b}'));
        assert_eq!(decimal_value('٣'), Some(3));
        assert_eq!(decimal_value('9'), Some(9));
        assert_eq!(decimal_value('\u{1fbf9}'), Some(9));
        assert_eq!(decimal_value('a'), None);
        assert_eq!(decimal_value('\u{65f}'), None);
        assert_eq!(decimal_value('²'), None); // a digit, not a decimal
    }

    #[test]
    fn lines_and_words() {
        assert_eq!(splitlines("a\x0bb\x0cc\x1cd\r\ne\rf\n"), ["a", "b", "c", "d", "e", "f"]);
        assert_eq!(splitlines("a\n\nb"), ["a", "", "b"]);
        assert!(splitlines("").is_empty());
        assert_eq!(split_ws(" a\u{a0}b\t\tc "), ["a", "b", "c"]);
        assert_eq!(strip("\u{2028} x \u{85}"), "x");
    }

    #[test]
    fn floats() {
        for (s, v) in [("1", 1.0), (" -2.5e3\n", -2500.0), ("1_000.5", 1000.5), ("١٢", 12.0), (".5", 0.5), ("5.", 5.0),
            ("1e1_0", 1e10), ("\u{3000}7", 7.0), ("+INFINITY", f64::INFINITY), ("0.1", 0.1)]
        {
            assert_eq!(parse_float(s), Some(v), "{s}");
        }
        assert!(parse_float("nan").unwrap().is_nan());
        for s in ["", ".", "e5", "1__0", "_1", "1_", "1_.5", "1e", "1.2.3", "0x10", "1 2", "é", "infinit"] {
            assert_eq!(parse_float(s), None, "{s}");
        }
    }
}
