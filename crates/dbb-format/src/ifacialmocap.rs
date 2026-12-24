// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! iFacialMocap live frames as ARKit name values (plan item 9.3c; spec/FORMAT.md "ARKit names"; was
//! src/dbb_format/ifacialmocap.py, plan item 29.3).
//!
//! The app's developer page (ifacialmocap.com/for-developer): the computer sends START (UDP) to the phone's port 49983;
//! the phone then sends one text frame per UDP datagram to the computer's port 49983, 60 a second. With
//! `|sendDataVersion=v2` on the start message (app 1.1.8 and later) a frame reads
//!
//! ```text
//! mouthSmile_R&0|eyeBlink_L&75|...|=head#<rot x>,<rot y>,<rot z>,<pos x>,<pos y>,<pos z>|rightEye#<x>,<y>,<z>|leftEye#...
//! ```
//!
//! blend shapes as `name&value` (without v2 `name-value`), values 0 to 100, sides written `_L`/`_R`, angles in degrees.
//! Over TCP a frame ends with `___iFacialMocap`. Head and eye entries are read past here: the eyes follow the eyeLook
//! names, and the app's head axes are not documented.

use crate::facecap::arkit_name;
use crate::num::{int_of, max_f, min_f};
use crate::text::{parse_float, strip};
use crate::Result;

pub const PORT: i64 = 49983;
/// frames a second the app sends
pub const RATE: i64 = 60;
pub const TOKEN: &str = "sahuasouryya9218sauhuiayeta91555dy3719";
pub const START: &str = "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719|sendDataVersion=v2";
pub const TCP_END: &str = "___iFacialMocap";
pub const MAX_DATAGRAM: i64 = 65535;

/// 1/RATE-second slots of `count` frames read together at `now` seconds: the last at the slot nearest `now`, the
/// others one slot apart before it (they waited in the socket), each after `previous` (the last slot given; None
/// before the first).
pub fn slots(mut previous: Option<i64>, count: i64, now: f64) -> Result<Vec<i64>> {
    // round(now * RATE): half to even, an int (OverflowError for an infinity, ValueError for NaN)
    let last = int_of((now * RATE as f64).round_ties_even())?;
    let mut out = Vec::new();
    for i in 0..count.max(0) {
        let mut s = last - (count - 1 - i) as i128;
        if let Some(p) = previous {
            if s <= p as i128 {
                s = p as i128 + 1;
            }
        }
        let s = i64::try_from(s).map_err(|_| crate::Error::Overflow("Python int too large to convert to C long".into()))?;
        out.push(s);
        previous = Some(s);
    }
    Ok(out)
}

/// One frame read (see [`parse_frame`])
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Frame {
    /// ARKit name -> value 0..1, in the order first seen
    pub names: Vec<(String, f64)>,
    /// [rot x, y, z, pos x, y, z]
    pub head: Option<Vec<f64>>,
    /// eye entries present
    pub eyes: bool,
    /// entries naming no ARKit name
    pub unknown: Vec<String>,
    /// entries that could not be read
    pub bad: Vec<String>,
}

/// `float(x)` of a str, None where Python raises ValueError
fn float(s: &str) -> Option<f64> {
    parse_float(s)
}

/// One frame (text; bytes are decoded as UTF-8 with replacement characters first). Values outside 0..100 are clamped.
pub fn parse_frame(text: &str) -> Frame {
    let mut text = strip(text);
    if let Some(t) = text.strip_suffix(TCP_END) {
        text = t;
    }
    let mut out = Frame::default();
    for part in text.split('|') {
        let part = strip(part);
        if part.is_empty() {
            continue;
        }
        if let Some((key, rest)) = part.split_once('#') {
            let Some(numbers) = rest.split(',').map(float).collect::<Option<Vec<f64>>>() else {
                out.bad.push(part.to_string());
                continue;
            };
            if key.trim_start_matches('=') == "head" && numbers.len() == 6 {
                out.head = Some(numbers);
            } else if (key == "rightEye" || key == "leftEye") && numbers.len() == 3 {
                out.eyes = true;
            } else {
                out.bad.push(part.to_string());
            }
            continue;
        }
        let (name, value) = match part.split_once('&') {
            Some(p) => p,
            None => part.split_once('-').unwrap_or((part, "")),
        };
        let Some(v) = float(value) else {
            out.bad.push(part.to_string());
            continue;
        };
        // a part without '&' or '-' has no value: float("") failed above
        let Some(name) = arkit_name(name) else {
            out.unknown.push(strip(name).to_string());
            continue;
        };
        let v = min_f(1.0, max_f(0.0, v / 100.0));
        match out.names.iter_mut().find(|(n, _)| n == name) {
            Some((_, slot)) => *slot = v,
            None => out.names.push((name.to_string(), v)),
        }
    }
    out
}
