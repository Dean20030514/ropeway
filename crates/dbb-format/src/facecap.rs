// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Face capture recordings read as ARKit name curves (plan item 9.3b; spec/FORMAT.md "ARKit names"; was
//! src/dbb_format/facecap.py, plan item 29.3).
//!
//! Two kinds of file, matched by their first line:
//! - Live Link Face (Epic Games) CSV: a header `Timecode,BlendShapeCount,<the 52 names in UpperCamel case>,HeadYaw,
//!   HeadPitch,HeadRoll,LeftEyeYaw,LeftEyePitch,LeftEyeRoll,RightEyeYaw,RightEyePitch,RightEyeRoll`, then one row per
//!   frame. Timecode `HH:MM:SS:FF.fff`: FF counts frames at the timecode rate (read as the smallest common rate above
//!   the largest FF in the file), the decimals a fraction of a frame. Angles in radians.
//! - Face Cap (Bannaflak) TXT: `info,...` lines, one `bs,<names>` line (lowerCamel, sides written `_L`/`_R`), then rows
//!   `k,<milliseconds>,<head position x,y,z>,<head rotation x,y,z in degrees>,<left eye x,y>,<right eye x,y>,<weights>`.
//!
//! Columns match ARKit names case-insensitively, `_L`/`_R` standing for Left/Right; other columns are reported. Head
//! rotations become 3x3 matrices in Daz axes (+X the figure's left, +Y up, +Z forward), read as Diffeomorphic's
//! importers read the two files (facts only; not checked against a real recording):
//! - Live Link Face: yaw turns the face to the figure's right, pitch raises the chin, roll tips the top of the head to
//!   the figure's right; composed as Unreal composes yaw, pitch and roll (roll first, then pitch, then yaw).
//! - Face Cap: SceneKit Euler angles in a face frame with Daz's axes: x pitch (chin down), y yaw (face to the figure's
//!   left), z roll (top of the head to the figure's right); roll first, then yaw, then pitch.
//!
//! Eye rotation columns are read past, not used: the eyes follow the eyeLook names.
//!
//! The CSV is read as Python's `csv.reader` reads it with its default dialect (excel), line by line as `io.StringIO`
//! gives the lines (split after each `\n`); its errors are `csv.Error`'s ([`Error::Csv`]).

use crate::arkit::NAMES;
use crate::num::{self, max_f, min_f, sum, Float, Int, Num};
use crate::text::{decimal_value, is_decimal, parse_float, repr_str, splitlines, strip};
use crate::{Error, Result};

pub const LLF_FIXED: [&str; 2] = ["Timecode", "BlendShapeCount"];
pub const LLF_HEAD: [&str; 3] = ["HeadYaw", "HeadPitch", "HeadRoll"];
pub const LLF_EYES: [&str; 6] = ["LeftEyeYaw", "LeftEyePitch", "LeftEyeRoll", "RightEyeYaw", "RightEyePitch", "RightEyeRoll"];
/// k, time, head position (3), head rotation (3), left eye (2), right eye (2)
const FACECAP_FIXED: usize = 12;
const RATES: [i64; 10] = [24, 25, 30, 48, 50, 60, 72, 90, 100, 120];
/// The neck and head above the chest: Genesis 9's, then Genesis 8.1's, 8's and 3's
pub const HEAD_BONES: [[&str; 3]; 2] = [["neck1", "neck2", "head"], ["neckLower", "neckUpper", "head"]];
/// The share of the head rotation each of them turns ([`head_shares`])
pub const HEAD_SHARES: [f64; 3] = [0.4, 0.4, 0.2];

/// A 3x3 matrix as row lists (numbers as Python keeps them: ints stay ints through `matmul`)
pub type M = [[Num; 3]; 3];

/// The ARKit name a column stands for (case-insensitive, `_L`/`_R` for Left/Right), or None.
pub fn arkit_name(column: &str) -> Option<&'static str> {
    let c = strip(column);
    // re.fullmatch(r"(.*)_([LR])", c, re.IGNORECASE): "." is any character but "\n"
    let mut chars = c.chars().rev();
    let rewritten = match (chars.next(), chars.next()) {
        (Some(side @ ('L' | 'l' | 'R' | 'r')), Some('_')) if !c.contains('\n') => {
            let head = &c[..c.len() - 2];
            format!("{head}{}", if side.eq_ignore_ascii_case(&'L') { "Left" } else { "Right" })
        }
        _ => c.to_string(),
    };
    let lower = rewritten.to_lowercase();
    NAMES.iter().copied().find(|n| n.to_lowercase() == lower)
}

/// The ARKit name of the other side (eyeBlinkLeft -> eyeBlinkRight); names without a side stay.
pub fn mirrored(name: &str) -> String {
    // re.fullmatch(r"(.*)(Left|Right)", name)
    if !name.contains('\n') {
        if let Some(head) = name.strip_suffix("Left") {
            return format!("{head}Right");
        }
        if let Some(head) = name.strip_suffix("Right") {
            return format!("{head}Left");
        }
    }
    name.to_string()
}

// ---- rotations (3x3 row lists)

fn floats(m: [[f64; 3]; 3]) -> M {
    m.map(|r| r.map(Float))
}

fn rx(a: f64) -> Result<M> {
    let (c, s) = (num::cos(a)?, num::sin(a)?);
    Ok(floats([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]]))
}

fn ry(a: f64) -> Result<M> {
    let (c, s) = (num::cos(a)?, num::sin(a)?);
    Ok(floats([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]]))
}

fn rz(a: f64) -> Result<M> {
    let (c, s) = (num::cos(a)?, num::sin(a)?);
    Ok(floats([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]]))
}

pub fn matmul(a: &M, b: &M) -> M {
    std::array::from_fn(|i| std::array::from_fn(|j| sum((0..3).map(|k| a[i][k] * b[k][j]))))
}

pub fn transpose<T: Copy>(a: &[[T; 3]; 3]) -> [[T; 3]; 3] {
    std::array::from_fn(|i| std::array::from_fn(|j| a[j][i]))
}

pub fn apply(m: &M, v: &[Num; 3]) -> [Num; 3] {
    std::array::from_fn(|i| sum((0..3).map(|k| m[i][k] * v[k])))
}

/// Daz-axes rotation of Live Link Face's head angles (radians).
pub fn llf_rotation(yaw: Num, pitch: Num, roll: Num) -> Result<M> {
    Ok(matmul(&matmul(&ry((-yaw).f())?, &rx((-pitch).f())?), &rz(roll.f())?))
}

/// Daz-axes rotation of Face Cap's head Euler angles (degrees).
pub fn facecap_rotation(x: Num, y: Num, z: Num) -> Result<M> {
    let r = |v: Num| num::radians(v.f());
    Ok(matmul(&matmul(&rx(r(x))?, &ry(r(y))?), &rz(r(z))?))
}

fn zero_division() -> Error {
    Error::ZeroDivision("float division by zero".into())
}

/// (unit axis, angle in radians) of a rotation matrix; angle in [0, pi].
pub fn axis_angle(m: &M) -> Result<([f64; 3], f64)> {
    let trace = (m[0][0] + m[1][1] + m[2][2] - 1.0).f() / 2.0;
    let cos = max_f(-1.0, min_f(1.0, trace));
    let angle = num::acos(cos)?;
    if angle < 1e-12 {
        return Ok(([1.0, 0.0, 0.0], 0.0));
    }
    let mut v: [Num; 3] = [m[2][1] - m[1][2], m[0][2] - m[2][0], m[1][0] - m[0][1]];
    let mut n = num::sqrt(sum(v.iter().map(|&x| x * x)).f())?;
    if n < 1e-9 {
        // about pi: m = 2 a a^T - I; max(range(3), key=...) keeps the first of equal ones
        let mut k = 0;
        for i in 1..3 {
            if m[i][i] > m[k][k] {
                k = i;
            }
        }
        let mut w = [0.0f64; 3];
        w[k] = num::sqrt(max_f(0.0, (m[k][k] + 1.0).f() / 2.0))?;
        for i in 0..3 {
            if i != k {
                if 4.0 * w[k] == 0.0 {
                    return Err(zero_division());
                }
                w[i] = (m[i][k] + m[k][i]).f() / (4.0 * w[k]);
            }
        }
        v = w.map(Float);
        n = num::sqrt(sum(v.iter().map(|&x| x * x)).f())?;
    }
    if n == 0.0 {
        return Err(zero_division());
    }
    Ok((v.map(|x| x.f() / n), angle))
}

/// Rotation matrix about a unit axis (right hand).
pub fn rotation(axis: [f64; 3], angle: f64) -> Result<M> {
    let [x, y, z] = axis;
    let (c, s, t) = (num::cos(angle)?, num::sin(angle)?, 1.0 - num::cos(angle)?);
    Ok(floats([
        [t * x * x + c, t * x * y - s * z, t * x * z + s * y],
        [t * x * y + s * z, t * y * y + c, t * y * z - s * x],
        [t * x * z - s * y, t * y * z + s * x, t * z * z + c],
    ]))
}

/// Rotations about m's own axis by each fraction of its angle: applied one after the other (in any order: they share
/// the axis) they give m exactly when the fractions add up to 1.
pub fn split_rotation(m: &M, fractions: &[Num]) -> Result<Vec<M>> {
    let (axis, angle) = axis_angle(m)?;
    fractions.iter().map(|&f| rotation(axis, (f * angle).f())).collect()
}

/// The [`HEAD_BONES`] of a figure that `has` these bones
pub fn head_bones(has: &dyn Fn(&str) -> bool) -> Option<[&'static str; 3]> {
    HEAD_BONES.into_iter().find(|bones| bones.iter().all(|b| has(b)))
}

/// The share of a turn each bone takes: `shares` (adding up to 1), but what a bone's limits do not let it turn goes to
/// the others in the same proportion, and what none can turn to all. `turns`: the whole turn as a rotation vector in
/// each bone's own axes; `limits`: per bone and axis (lowest, highest) in the same unit, or none. A share of a rotation
/// vector stands for the bone's angles, which holds for one axis and closely for the small shares of a head's turn.
pub fn head_shares(turns: &[[f64; 3]], limits: &[[Option<(f64, f64)>; 3]], shares: &[f64]) -> Vec<f64> {
    let most = |turn: &[f64; 3], limit: &[Option<(f64, f64)>; 3]| {
        let axis = |(&t, l): (&f64, &Option<(f64, f64)>)| match *l {
            Some((_, hi)) if t > 0.0 => (hi / t).max(0.0),
            Some((lo, _)) if t < 0.0 => (lo / t).max(0.0),
            _ => f64::INFINITY,
        };
        turn.iter().zip(limit).map(axis).fold(f64::INFINITY, f64::min)
    };
    let most: Vec<f64> = turns.iter().zip(limits).map(|(t, l)| most(t, l)).collect();
    let mut out: Vec<Option<f64>> = vec![None; shares.len()]; // those that stopped at a limit
    loop {
        let left = 1.0 - out.iter().flatten().sum::<f64>();
        let open: f64 = shares.iter().zip(&out).filter(|(_, o)| o.is_none()).map(|(s, _)| s).sum();
        if open <= 0.0 {
            return out.iter().zip(shares).map(|(o, s)| o.unwrap_or(0.0) + left * s).collect();
        }
        let stopped: Vec<usize> =
            (0..shares.len()).filter(|&i| out[i].is_none() && left * shares[i] / open > most[i]).collect();
        if stopped.is_empty() {
            return out.iter().zip(shares).map(|(o, s)| o.unwrap_or(left * s / open)).collect();
        }
        for i in stopped {
            out[i] = Some(most[i]);
        }
    }
}

/// Angle (radians) of the rotation from a to b.
pub fn angle_between(a: &M, b: &M) -> Result<f64> {
    Ok(axis_angle(&matmul(b, &transpose(a)))?.1)
}

// ---- files

/// What [`read_capture`] gives
#[derive(Clone, Debug)]
pub struct Capture {
    /// "llf" or "facecap"
    pub format: &'static str,
    /// seconds from the first row
    pub times: Vec<f64>,
    /// ARKit name -> values, in column order
    pub names: Vec<(&'static str, Vec<f64>)>,
    /// Daz-axes rotation per row (empty without head columns)
    pub head: Vec<M>,
    /// eye rotation columns present
    pub eyes: bool,
    /// other columns
    pub unknown: Vec<String>,
    /// the timecode rate read (Live Link Face)
    pub rate: Option<Num>,
}

pub fn read_capture(text: &str) -> Result<Capture> {
    let text = text.trim_start_matches('\u{feff}');
    let first = splitlines(text).into_iter().map(strip).find(|l| !l.is_empty()).unwrap_or("");
    if first.starts_with("Timecode") {
        return read_llf(text);
    }
    if ["info,", "bs,", "k,"].iter().any(|p| first.starts_with(p)) {
        return read_facecap(text);
    }
    Err(Error::Value("not a Live Link Face CSV or a Face Cap TXT recording".into()))
}

/// `float(s)` of a str
fn float(s: &str) -> Result<f64> {
    parse_float(s).ok_or_else(|| Error::Value(format!("could not convert string to float: {}", repr_str(s))))
}

/// A run of `\d` (Unicode decimal digits) at the start of `s`: its length in bytes
fn digit_run(s: &str) -> usize {
    s.char_indices().find(|&(_, c)| !is_decimal(c)).map_or(s.len(), |(i, _)| i)
}

/// `int(digits)`: an integer of decimal digits (Python's has no limit: one beyond 128 bits is refused here)
fn int_digits(s: &str) -> Result<u128> {
    s.chars()
        .try_fold(0u128, |n, c| n.checked_mul(10)?.checked_add(decimal_value(c)? as u128))
        .ok_or_else(|| Error::Overflow("int too large to convert to float".into()))
}

/// `(hours, minutes, seconds, frames)` of `HH:MM:SS:FF` (`;` before the frames too; frames with decimals)
fn timecode_parts(tc: &str) -> Result<(u128, u128, u128, f64)> {
    let bad = || Error::Value(format!("timecode {} is not HH:MM:SS:FF", repr_str(tc)));
    let s = strip(tc);
    let mut fields = Vec::new();
    let mut rest = s;
    for sep in [&[':'][..], &[':'], &[':', ';']] {
        let n = digit_run(rest);
        let next = rest[n..].chars().next();
        if n == 0 || !next.is_some_and(|c| sep.contains(&c)) {
            return Err(bad());
        }
        fields.push(&rest[..n]);
        rest = &rest[n + 1..];
    }
    // (\d+(?:\.\d+)?) to the end
    let n = digit_run(rest);
    if n == 0 {
        return Err(bad());
    }
    let tail = &rest[n..];
    if !(tail.is_empty() || tail.strip_prefix('.').is_some_and(|d| !d.is_empty() && digit_run(d) == d.len())) {
        return Err(bad());
    }
    Ok((int_digits(fields[0])?, int_digits(fields[1])?, int_digits(fields[2])?, float(rest)?))
}

/// The smallest common rate above every frame field (FF < rate).
fn timecode_rate(frame_fields: &[f64]) -> Result<Num> {
    // max(frame_fields, default=0.0): the first of the largest
    let mut top = 0.0;
    for (k, &f) in frame_fields.iter().enumerate() {
        if k == 0 || f > top {
            top = f;
        }
    }
    let floor = num::floor(top)?;
    if let Some(r) = RATES.iter().find(|&&r| floor < r as f64) {
        return Ok(Int(*r));
    }
    Ok(if floor < 9.2e18 { Int(floor as i64 + 1) } else { Float(floor + 1.0) })
}

// ---- csv.reader with the excel dialect

const FIELD_LIMIT: usize = 131072;

#[derive(Clone, Copy, PartialEq)]
enum State {
    StartRecord,
    StartField,
    InField,
    InQuotedField,
    QuoteInQuotedField,
    EatCrnl,
}

/// The rows `csv.reader(io.StringIO(text))` gives: lines split after each `\n`, fields as CPython 3.13's `_csv.c`
/// parses them with the excel dialect (delimiter `,`, quote `"` doubled inside quotes, not strict).
fn csv_rows(text: &str) -> Result<Vec<Vec<String>>> {
    let mut rows = Vec::new();
    let mut fields: Vec<String> = Vec::new();
    let mut field = String::new();
    let mut field_len = 0usize;
    let mut state = State::StartRecord;
    let save = |fields: &mut Vec<String>, field: &mut String, field_len: &mut usize| {
        fields.push(std::mem::take(field));
        *field_len = 0;
    };
    let add = |field: &mut String, field_len: &mut usize, c: char| -> Result<()> {
        if *field_len >= FIELD_LIMIT {
            return Err(Error::Csv(format!("field larger than field limit ({FIELD_LIMIT})")));
        }
        field.push(c);
        *field_len += 1;
        Ok(())
    };
    for line in text.split_inclusive('\n') {
        // None: the end of the line (EOL)
        for c in line.chars().map(Some).chain(std::iter::once(None)) {
            let newline = matches!(c, Some('\n' | '\r'));
            match state {
                State::StartRecord | State::StartField => {
                    if state == State::StartRecord {
                        if c.is_none() {
                            continue; // an empty line: []
                        }
                        if newline {
                            state = State::EatCrnl;
                            continue;
                        }
                        state = State::StartField;
                    }
                    if newline || c.is_none() {
                        save(&mut fields, &mut field, &mut field_len);
                        state = if c.is_none() { State::StartRecord } else { State::EatCrnl };
                    } else if c == Some('"') {
                        state = State::InQuotedField;
                    } else if c == Some(',') {
                        save(&mut fields, &mut field, &mut field_len);
                    } else {
                        add(&mut field, &mut field_len, c.unwrap_or_default())?;
                        state = State::InField;
                    }
                }
                State::InField => {
                    if newline || c.is_none() {
                        save(&mut fields, &mut field, &mut field_len);
                        state = if c.is_none() { State::StartRecord } else { State::EatCrnl };
                    } else if c == Some(',') {
                        save(&mut fields, &mut field, &mut field_len);
                        state = State::StartField;
                    } else {
                        add(&mut field, &mut field_len, c.unwrap_or_default())?;
                    }
                }
                State::InQuotedField => match c {
                    None => {}
                    Some('"') => state = State::QuoteInQuotedField,
                    Some(ch) => add(&mut field, &mut field_len, ch)?,
                },
                State::QuoteInQuotedField => {
                    if c == Some('"') {
                        add(&mut field, &mut field_len, '"')?;
                        state = State::InQuotedField;
                    } else if c == Some(',') {
                        save(&mut fields, &mut field, &mut field_len);
                        state = State::StartField;
                    } else if newline || c.is_none() {
                        save(&mut fields, &mut field, &mut field_len);
                        state = if c.is_none() { State::StartRecord } else { State::EatCrnl };
                    } else {
                        add(&mut field, &mut field_len, c.unwrap_or_default())?;
                        state = State::InField;
                    }
                }
                State::EatCrnl => {
                    if newline {
                    } else if c.is_none() {
                        state = State::StartRecord;
                    } else {
                        return Err(Error::Csv(
                            "new-line character seen in unquoted field - do you need to open the file with newline=''?"
                                .into(),
                        ));
                    }
                }
            }
        }
        if state == State::StartRecord {
            rows.push(std::mem::take(&mut fields));
        }
    }
    // the end of the input inside a record: what was read of it, when a field was started or a quote is open
    if field_len != 0 || state == State::InQuotedField {
        save(&mut fields, &mut field, &mut field_len);
        rows.push(fields);
    }
    Ok(rows)
}

fn short_list(xs: &[usize]) -> String {
    format!("[{}]", xs.iter().take(5).map(|x| x.to_string()).collect::<Vec<_>>().join(", "))
}

fn read_llf(text: &str) -> Result<Capture> {
    let rows: Vec<Vec<String>> =
        csv_rows(text)?.into_iter().filter(|r| !r.is_empty() && r.iter().any(|x| !strip(x).is_empty())).collect();
    let Some(first) = rows.first() else { return Err(Error::Value("empty file".into())) };
    let header: Vec<&str> = first.iter().map(|h| strip(h)).collect();
    if header.len() < 2 || header[..2] != LLF_FIXED {
        return Err(Error::Value("a Live Link Face CSV starts with Timecode,BlendShapeCount".into()));
    }
    let mut cols: Vec<(&'static str, usize)> = Vec::new();
    let mut head: Vec<(&str, usize)> = Vec::new();
    let (mut unknown, mut eyes) = (Vec::new(), false);
    for (i, &h) in header.iter().enumerate().skip(2) {
        match arkit_name(h) {
            Some(name) if !cols.iter().any(|(n, _)| *n == name) => cols.push((name, i)),
            _ if LLF_HEAD.contains(&h) => match head.iter_mut().find(|(n, _)| *n == h) {
                Some(slot) => slot.1 = i,
                None => head.push((h, i)),
            },
            _ if LLF_EYES.contains(&h) => eyes = true,
            _ if !h.is_empty() => unknown.push(h.to_string()),
            _ => {}
        }
    }
    let data = &rows[1..];
    if data.is_empty() {
        return Err(Error::Value("no rows after the header".into()));
    }
    let short: Vec<usize> = data.iter().enumerate().filter(|(_, r)| r.len() < header.len()).map(|(k, _)| k + 2).collect();
    if !short.is_empty() {
        return Err(Error::Value(format!("rows {} have fewer columns than the header", short_list(&short))));
    }
    let parts = data.iter().map(|r| timecode_parts(&r[0])).collect::<Result<Vec<_>>>()?;
    let rate = timecode_rate(&parts.iter().map(|p| p.3).collect::<Vec<_>>())?;
    let (mut secs, mut day) = (Vec::<f64>::with_capacity(parts.len()), 0.0);
    for &(h, m, s, f) in &parts {
        // h * 3600 + m * 60 + s (an int) + f / rate + day
        let whole = h
            .checked_mul(3600)
            .and_then(|x| x.checked_add(m.checked_mul(60)?))
            .and_then(|x| x.checked_add(s))
            .ok_or_else(|| Error::Overflow("int too large to convert to float".into()))?;
        let mut t = whole as f64 + f / rate.f() + day;
        if secs.last().is_some_and(|&last| t < last - 43200.0) {
            day += 86400.0;
            t += 86400.0;
        }
        secs.push(t);
    }
    let times = secs.iter().map(|t| t - secs[0]).collect();
    let mut names = Vec::with_capacity(cols.len());
    for &(n, i) in &cols {
        names.push((n, data.iter().map(|r| float(&r[i])).collect::<Result<Vec<f64>>>()?));
    }
    let mut rot = Vec::new();
    if head.len() == 3 {
        let at = |name: &str| head.iter().find(|(n, _)| *n == name).map(|(_, i)| *i).unwrap_or_default();
        let (yaw, pitch, roll) = (at("HeadYaw"), at("HeadPitch"), at("HeadRoll"));
        for r in data {
            rot.push(llf_rotation(Float(float(&r[yaw])?), Float(float(&r[pitch])?), Float(float(&r[roll])?))?);
        }
    }
    Ok(Capture { format: "llf", times, names, head: rot, eyes, unknown, rate: Some(rate) })
}

fn read_facecap(text: &str) -> Result<Capture> {
    let (mut shapes, mut rows): (Option<Vec<&str>>, Vec<(usize, Vec<&str>)>) = (None, Vec::new());
    for (n, line) in splitlines(text).into_iter().enumerate() {
        let n = n + 1;
        let line = strip(line);
        if line.is_empty() || line.starts_with("info,") {
            continue;
        }
        if line.starts_with("bs,") {
            shapes = Some(line.split(',').skip(1).map(strip).collect());
        } else if line.starts_with("k,") {
            rows.push((n, line.split(',').collect()));
        } else {
            return Err(Error::Value(format!("line {n}: neither info, bs nor k")));
        }
    }
    let Some(shapes) = shapes else { return Err(Error::Value("no bs line (the blend shape names)".into())) };
    if rows.is_empty() {
        return Err(Error::Value("no k lines (the frames)".into()));
    }
    let short: Vec<usize> = rows.iter().filter(|(_, w)| w.len() < FACECAP_FIXED + shapes.len()).map(|(n, _)| *n).collect();
    if !short.is_empty() {
        return Err(Error::Value(format!("lines {} have fewer values than the bs line names", short_list(&short))));
    }
    let (mut cols, mut unknown): (Vec<(&'static str, usize)>, Vec<String>) = (Vec::new(), Vec::new());
    for (i, &s) in shapes.iter().enumerate() {
        match arkit_name(s) {
            Some(name) if !cols.iter().any(|(n, _)| *n == name) => cols.push((name, FACECAP_FIXED + i)),
            _ if !s.is_empty() => unknown.push(s.to_string()),
            _ => {}
        }
    }
    let ms = rows.iter().map(|(_, w)| float(w[1])).collect::<Result<Vec<f64>>>()?;
    let times = ms.iter().map(|t| (t - ms[0]) / 1000.0).collect();
    let mut names = Vec::with_capacity(cols.len());
    for &(n, i) in &cols {
        names.push((n, rows.iter().map(|(_, w)| float(w[i])).collect::<Result<Vec<f64>>>()?));
    }
    let mut rot = Vec::with_capacity(rows.len());
    for (_, w) in &rows {
        rot.push(facecap_rotation(Float(float(w[5])?), Float(float(w[6])?), Float(float(w[7])?))?);
    }
    Ok(Capture { format: "facecap", times, names, head: rot, eyes: true, unknown, rate: None })
}

// ---- options

/// The head of a recording mirrored left to right: it turns and tips the other way (the names go to [`mirrored`]).
pub fn swap_head(head: &[M]) -> Vec<M> {
    let s = floats([[-1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]);
    head.iter().map(|r| matmul(&matmul(&s, r), &s)).collect()
}

/// One name's values measured from row `row`, the actor's neutral face: rescaled so that the neutral value is 0 and
/// 1 stays 1 (clamped to 0..1).
pub fn calibrated(vals: &[Num], row: usize) -> Result<Vec<f64>> {
    let base = crate::record::index(vals, row as i64)?;
    let span = (Float(1.0) - base).f();
    vals.iter()
        .map(|&v| {
            if span > 1e-6 {
                Ok(min_f(1.0, max_f(0.0, (v - base).f() / span)))
            } else {
                Ok(0.0)
            }
        })
        .collect()
}

/// The head rotations taken from the neutral one (row `row`)
pub fn calibrated_head(head: &[M], row: usize) -> Result<Vec<M>> {
    if head.is_empty() {
        return Ok(Vec::new());
    }
    let back = transpose(&crate::record::index(head, row as i64)?);
    Ok(head.iter().map(|r| matmul(r, &back)).collect())
}

/// Scene frames of the rows: the first at `start`, `fps` frames a second.
pub fn frames(times: &[Num], fps: Num, start: Num) -> Vec<Num> {
    times.iter().map(|&t| start + t * fps).collect()
}
