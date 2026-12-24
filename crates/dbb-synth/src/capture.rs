// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Face capture recordings (plan item 9.3b, `dbb_format::facecap`): smooth curves for every ARKit name, and the files
//! and datagrams of Live Link Face, Face Cap and iFacialMocap with them.

use dbb_format::num::{self, Num, PI, fixed};
use dbb_format::{Result, arkit, facecap};

/// Live Link Face's blend shape columns, in its order
pub const LLF_COLUMNS: [&str; 52] = [
    "EyeBlinkLeft", "EyeLookDownLeft", "EyeLookInLeft", "EyeLookOutLeft", "EyeLookUpLeft", "EyeSquintLeft",
    "EyeWideLeft", "EyeBlinkRight", "EyeLookDownRight", "EyeLookInRight", "EyeLookOutRight", "EyeLookUpRight",
    "EyeSquintRight", "EyeWideRight", "JawForward", "JawRight", "JawLeft", "JawOpen", "MouthClose", "MouthFunnel",
    "MouthPucker", "MouthRight", "MouthLeft", "MouthSmileLeft", "MouthSmileRight", "MouthFrownLeft",
    "MouthFrownRight", "MouthDimpleLeft", "MouthDimpleRight", "MouthStretchLeft", "MouthStretchRight",
    "MouthRollLower", "MouthRollUpper", "MouthShrugLower", "MouthShrugUpper", "MouthPressLeft", "MouthPressRight",
    "MouthLowerDownLeft", "MouthLowerDownRight", "MouthUpperUpLeft", "MouthUpperUpRight", "BrowDownLeft",
    "BrowDownRight", "BrowInnerUp", "BrowOuterUpLeft", "BrowOuterUpRight", "CheekPuff", "CheekSquintLeft",
    "CheekSquintRight", "NoseSneerLeft", "NoseSneerRight", "TongueOut",
];
/// a column no reader knows
pub const CAPTURE_EXTRA: &str = "DeviceTemperature";
/// the timecode [`llf_csv`] starts from: three frames before midnight at 60 frames a second
pub const LLF_START: [i64; 4] = [23, 59, 59, 57];

/// A recording
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Curves {
    /// (ARKit name, its value in each frame, 0..1)
    pub values: Vec<(String, Vec<f64>)>,
    /// head angles of each frame (degrees)
    pub head: Vec<[f64; 3]>,
}

impl Curves {
    fn of(&self, name: &str) -> Option<&[f64]> {
        self.values.iter().find(|(n, _)| n == name).map(|(_, v)| v.as_slice())
    }
}

/// `round(x, digits)`
fn round(x: f64, digits: usize) -> f64 {
    fixed(x, digits).parse().expect("a number printed with fixed()")
}

/// Smooth values in 0..1 for every ARKit name over `count` frames (6 decimals as the apps write them) and head angles in
/// degrees (within 30, 20 and 15 degrees).
pub fn capture_curves(count: usize, seed: i64) -> Result<Curves> {
    let mut out = Curves::default();
    for (i, name) in arkit::NAMES.iter().enumerate() {
        let i = i as i64;
        let period = (23 + 7 * (5 * i + seed).rem_euclid(11)) as f64;
        let phase = 0.37 * i as f64 + seed as f64;
        let value = |k: usize| Ok(round(0.5 + 0.5 * num::sin(2.0 * PI * k as f64 / period + phase)?, 6));
        out.values.push((name.to_string(), (0..count).map(value).collect::<Result<_>>()?));
    }
    for k in 0..count {
        let wave = |size: f64, period: f64, phase: f64| {
            Ok(round(size * num::sin(2.0 * PI * k as f64 / period + phase)?, 4))
        };
        out.head.push([wave(30.0, 97.0, seed as f64)?, wave(20.0, 61.0, 1.0)?, wave(15.0, 43.0, 2.0)?]);
    }
    Ok(out)
}

/// Comma-separated numbers with `digits` decimals
fn numbers(values: impl IntoIterator<Item = f64>, digits: usize) -> Vec<String> {
    values.into_iter().map(|v| fixed(v, digits)).collect()
}

/// A Live Link Face CSV of a recording (missing names written 0, the head as yaw, pitch, roll in radians), one row per
/// frame at `rate` from timecode `start` (h, m, s, frame; [`LLF_START`] crosses midnight), odd rows a quarter frame
/// late; eye columns not 0; an `extra` column. Also the seconds of each row from the first.
pub fn llf_csv(c: &Curves, rate: i64, start: [i64; 4], extra: Option<&str>) -> Result<(String, Vec<f64>)> {
    let mut header: Vec<&str> = facecap::LLF_FIXED.to_vec();
    header.extend(LLF_COLUMNS);
    header.extend(facecap::LLF_HEAD);
    header.extend(facecap::LLF_EYES);
    header.extend(extra);
    let (mut lines, mut secs) = (vec![header.join(",")], Vec::new());
    let columns = LLF_COLUMNS.map(|column| facecap::arkit_name(column).and_then(|name| c.of(name)));
    let [h, m, s, f] = start;
    let first = ((h * 60 + m) * 60 + s) * rate + f;
    for (k, head) in c.head.iter().enumerate() {
        let frac = if k % 2 == 1 { 0.25 } else { 0.0 };
        let t = (first + k as i64) % (86400 * rate);
        let quarter = if k % 2 == 1 { 250 } else { 0 };
        secs.push((k as f64 + frac) / rate as f64);
        let (hours, minutes, seconds) = (t / (3600 * rate), t / (60 * rate) % 60, t / rate % 60);
        let mut row = vec![
            format!("{hours:02}:{minutes:02}:{seconds:02}:{:02}.{quarter:03}", t % rate),
            LLF_COLUMNS.len().to_string(),
        ];
        row.extend(numbers(columns.map(|values| values.map_or(0.0, |v| v[k])), 6));
        row.extend(numbers(head.map(num::radians), 7));
        for j in 0..6 {
            row.push(fixed(0.1 * num::sin(k as f64 / 7.0 + f64::from(j))?, 6));
        }
        row.extend(extra.map(|_| "36.5".to_string()));
        lines.push(row.join(","));
    }
    Ok((lines.join("\n") + "\n", secs))
}

/// How Face Cap writes an ARKit name: sides as _L/_R (jawLeft, mouthLeft and their Right as they are).
pub fn facecap_name(name: &str) -> String {
    if ["jawLeft", "jawRight", "mouthLeft", "mouthRight"].contains(&name) {
        return name.to_string();
    }
    for (side, letter) in [("Left", "L"), ("Right", "R")] {
        if let Some(shape) = name.strip_suffix(side) {
            return format!("{shape}_{letter}");
        }
    }
    name.to_string()
}

/// A Face Cap TXT of a recording (the head as x, y, z Euler degrees), timestamps in whole milliseconds at `rate`; eye
/// values not 0; an `extra` blend shape. Also the seconds of each row.
pub fn facecap_txt(c: &Curves, rate: Num, extra: Option<&str>) -> Result<(String, Vec<f64>)> {
    let mut shapes: Vec<String> = c.values.iter().map(|(n, _)| facecap_name(n)).collect();
    shapes.extend(extra.map(str::to_string));
    let (mut lines, mut secs) = (vec!["info,version,1.0".to_string(), format!("bs,{}", shapes.join(","))], Vec::new());
    let start = 5000017;
    for (k, head) in c.head.iter().enumerate() {
        let ms = start + Num::Int(k as i64 * 1000).div(rate)?.f().round_ties_even() as i64;
        secs.push((ms - start) as f64 / 1000.0);
        let mut row = vec!["k".to_string(), ms.to_string(), "0.012".into(), "-0.034".into(), "0.405".into()];
        row.extend(numbers(*head, 4));
        for j in 0..4 {
            row.push(fixed(3.0 * num::sin(k as f64 / 5.0 + f64::from(j))?, 4));
        }
        row.extend(numbers(c.values.iter().map(|(_, v)| v[k]), 6));
        row.extend(extra.map(|_| "0.5".to_string()));
        lines.push(row.join(","));
    }
    Ok((lines.join("\n") + "\n", secs))
}

/// Frame `k` of a recording as iFacialMocap sends it (`dbb_format::ifacialmocap`): names written as Face Cap writes them,
/// whole values 0..100, `name&value` (version 2) or `name-value`; head angles (degrees; 0 when the recording has none)
/// and position, both eyes; an `extra` blend shape. Also (ARKit name, value sent / 100).
pub fn ifacialmocap_frame(c: &Curves, k: usize, version: i64, extra: Option<&str>) -> Result<(String, Vec<(String, f64)>)> {
    let sep = if version == 2 { "&" } else { "-" };
    let (mut sent, mut parts) = (Vec::new(), Vec::new());
    for (name, values) in &c.values {
        let v = ((values[k] * 100.0).round_ties_even() as i64).clamp(0, 100);
        sent.push((name.clone(), v as f64 / 100.0));
        parts.push(format!("{}{sep}{v}", facecap_name(name)));
    }
    parts.extend(extra.map(|e| format!("{e}{sep}50")));
    let head = if c.head.is_empty() { [0.0; 3] } else { c.head[k] };
    parts.push(format!("=head#{},0.012,-0.034,0.405", numbers(head, 4).join(",")));
    let (x, y) = (2.0 * num::sin(k as f64 / 5.0)?, num::sin(k as f64 / 7.0)?);
    parts.push(format!("rightEye#{},{},0.0", fixed(x, 4), fixed(y, 4)));
    parts.push(format!("leftEye#{},{},0.0", fixed(x, 4), fixed(-y, 4)));
    Ok((parts.join("|") + "|", sent))
}
