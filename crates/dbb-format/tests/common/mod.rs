// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the integration tests share: a seeded random generator, closeness checks, numbers.

#![allow(dead_code)]

use dbb_format::num::Num;

/// splitmix64: the same numbers on every platform
pub struct Rng(u64);

impl Rng {
    pub fn new(seed: u64) -> Rng {
        Rng(seed)
    }

    pub fn next(&mut self) -> u64 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        z ^ (z >> 31)
    }

    /// in [0, 1)
    pub fn random(&mut self) -> f64 {
        (self.next() >> 11) as f64 / (1u64 << 53) as f64
    }

    pub fn uniform(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.random()
    }

    /// in [lo, hi]
    pub fn int(&mut self, lo: i64, hi: i64) -> i64 {
        lo + (self.next() % ((hi - lo + 1) as u64)) as i64
    }

    pub fn floats<const N: usize>(&mut self, a: f64, b: f64) -> [f64; N] {
        std::array::from_fn(|_| self.uniform(a, b))
    }
}

pub fn f<const N: usize>(xs: [f64; N]) -> [Num; N] {
    xs.map(Num::Float)
}

pub fn i<const N: usize>(xs: [i64; N]) -> [Num; N] {
    xs.map(Num::Int)
}

pub fn fs(ns: &[Num]) -> Vec<f64> {
    ns.iter().map(|n| n.f()).collect()
}

#[track_caller]
pub fn close(a: &[f64], b: &[f64], tol: f64) {
    assert_eq!(a.len(), b.len(), "{a:?} vs {b:?}");
    for (x, y) in a.iter().zip(b) {
        assert!((x - y).abs() <= tol, "{a:?} vs {b:?} (tolerance {tol})");
    }
}

#[track_caller]
pub fn close_n(a: &[Num], b: &[Num], tol: f64) {
    close(&fs(a), &fs(b), tol)
}

#[track_caller]
pub fn close_rows<const C: usize>(a: &[[Num; C]], b: &[[Num; C]], tol: f64) {
    assert_eq!(a.len(), b.len());
    for (x, y) in a.iter().zip(b) {
        close_n(x, y, tol);
    }
}

pub fn unit_quat(rng: &mut Rng) -> [Num; 4] {
    let q: [f64; 4] = rng.floats(-1.0, 1.0);
    let n = q.iter().map(|x| x * x).sum::<f64>().sqrt();
    f(q.map(|x| x / n))
}
