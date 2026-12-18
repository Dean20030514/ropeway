// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `ifacialmocap`: iFacialMocap live frames (plan item 9.3c; was the FrameTest of tests/test_ifacialmocap.py, plan
//! item 29.3). The frames synth makes come from `tests/fixture_ifacialmocap.py`.

mod common;

use common::*;
use dbb_format::arkit;
use dbb_format::ifacialmocap as I;
use std::collections::{HashMap, HashSet};

fn names(f: &I::Frame) -> HashMap<&str, f64> {
    f.names.iter().map(|(n, v)| (n.as_str(), *v)).collect()
}

fn strs(xs: &[String]) -> Vec<&str> {
    xs.iter().map(String::as_str).collect()
}

#[test]
fn round_trip() {
    let fx = fixture("ifacialmocap");
    let extra = get(&fx, "CAPTURE_EXTRA").py_str();
    for fr in get(&fx, "frames").as_list().unwrap() {
        let k = get(fr, "k").as_int().unwrap() as usize;
        let at = (get(fr, "version").py_str(), k);
        let f = I::parse_frame(get(fr, "text").as_str().unwrap());
        let got = names(&f);
        assert_eq!(got.keys().copied().collect::<HashSet<_>>(), arkit::NAMES.iter().copied().collect(), "{at:?}");
        let sent: HashMap<&str, f64> =
            get(fr, "sent").as_dict().unwrap().iter().map(|(n, v)| (n, v.num().unwrap().f())).collect();
        assert_eq!(got, sent, "{at:?}");
        assert_eq!((strs(&f.unknown), f.bad.len(), f.eyes), (vec![extra.as_str()], 0, true), "{at:?}");
        let head: Vec<f64> = get(&fx, &format!("head/{k}")).as_list().unwrap().iter().map(|v| v.num().unwrap().f()).collect();
        assert_eq!(f.head.as_ref().unwrap()[..3], head[..], "{at:?}");
        for n in arkit::NAMES {
            // whole values out of 100 (Python's round: half to even)
            let v = get(&fx, &format!("values/{n}/{k}")).num().unwrap().f();
            assert!((sent[n] - (v * 100.0).round_ties_even() / 100.0).abs() < 5e-8, "{at:?} {n}");
        }
    }
}

#[test]
fn entries() {
    let f = I::parse_frame(&format!(
        "eyeBlink_L&75|EYEBLINK_R&100|jawOpen-40|mouthLeft&-26|mouthShrugUpper--26|cheekPuff&130|tongueOut&x|foo&3|\
         =head#1,2,3,4,5,6|rightEye#1,2|leftEye#1,2,3|noSeparator|{}",
        I::TCP_END
    ));
    let want: HashMap<&str, f64> = [
        ("eyeBlinkLeft", 0.75),
        ("eyeBlinkRight", 1.0),
        ("jawOpen", 0.4),
        ("mouthLeft", 0.0),
        ("mouthShrugUpper", 0.0),
        ("cheekPuff", 1.0),
    ]
    .into_iter()
    .collect();
    assert_eq!(names(&f), want);
    assert_eq!(f.head, Some(vec![1.0, 2.0, 3.0, 4.0, 5.0, 6.0]));
    assert!(f.eyes);
    assert_eq!(strs(&f.bad), ["tongueOut&x", "rightEye#1,2", "noSeparator"]);
    assert_eq!(strs(&f.unknown), ["foo"]);
    // bytes that are not UTF-8 reach parse_frame decoded with replacement characters
    let empty = I::parse_frame(&String::from_utf8_lossy(b"\xff\xfe|||"));
    assert!(empty.names.is_empty() && empty.head.is_none());
}

#[test]
fn start_message() {
    assert_eq!(I::START, "iFacialMocap_sahuasouryya9218sauhuiayeta91555dy3719|sendDataVersion=v2");
    assert_eq!(I::PORT, 49983);
    assert!(I::START.contains(I::TOKEN));
}

#[test]
fn slots() {
    assert_eq!(I::slots(None, 1, 0.0).unwrap(), [0]);
    assert_eq!(I::slots(Some(0), 1, 1.0 / 60.0 + 0.004).unwrap(), [1]); // jitter under half a slot
    assert_eq!(I::slots(Some(1), 3, 4.0 / 60.0).unwrap(), [2, 3, 4]); // a burst: spread back
    assert_eq!(I::slots(Some(4), 2, 4.0 / 60.0).unwrap(), [5, 6]); // never before or on the last slot
    assert_eq!(I::slots(Some(6), 1, 1.0).unwrap(), [60]); // a gap stays a gap
}
