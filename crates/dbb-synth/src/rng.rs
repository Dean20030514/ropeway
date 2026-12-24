// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Python's `random.Random` (CPython 3.13, MT19937), as far as the test data and its tests draw from it: the same seed
//! gives the same numbers, and a state goes to Python and back (`getstate()`, `setstate()`), so a test can go on
//! drawing from one generator in both languages.

use dbb_format::record::{item, items};
use dbb_format::value::Value;
use dbb_format::{Error, Result};

const N: usize = 624;
const M: usize = 397;

#[derive(Clone, Debug, PartialEq)]
pub struct Random {
    mt: [u32; N],
    /// the next word to give (N: make the next N first)
    index: usize,
    /// `gauss_next`: a second normal value kept by `gauss()`, which is not here; carried along as given
    gauss: Option<f64>,
}

impl Random {
    /// `random.Random(seed)` for an int
    pub fn new(seed: i64) -> Random {
        let n = seed.unsigned_abs();
        let mut key = vec![n as u32];
        if n >> 32 != 0 {
            key.push((n >> 32) as u32);
        }
        let mut r = Random { mt: [0; N], index: N, gauss: None };
        r.init(19650218);
        let (mut i, mut j) = (1, 0);
        let mix = |mt: &[u32; N], i: usize| mt[i - 1] ^ (mt[i - 1] >> 30);
        for _ in 0..N.max(key.len()) {
            r.mt[i] = (r.mt[i] ^ mix(&r.mt, i).wrapping_mul(1664525)).wrapping_add(key[j]).wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= N {
                r.mt[0] = r.mt[N - 1];
                i = 1;
            }
            if j >= key.len() {
                j = 0;
            }
        }
        for _ in 0..N - 1 {
            r.mt[i] = (r.mt[i] ^ mix(&r.mt, i).wrapping_mul(1566083941)).wrapping_sub(i as u32);
            i += 1;
            if i >= N {
                r.mt[0] = r.mt[N - 1];
                i = 1;
            }
        }
        r.mt[0] = 0x8000_0000;
        r
    }

    fn init(&mut self, seed: u32) {
        self.mt[0] = seed;
        for i in 1..N {
            let p = self.mt[i - 1];
            self.mt[i] = 1812433253u32.wrapping_mul(p ^ (p >> 30)).wrapping_add(i as u32);
        }
        self.index = N;
    }

    fn word(&mut self) -> u32 {
        if self.index >= N {
            for k in 0..N {
                let y = (self.mt[k] & 0x8000_0000) | (self.mt[(k + 1) % N] & 0x7fff_ffff);
                let odd = if y & 1 != 0 { 0x9908_b0df } else { 0 };
                self.mt[k] = self.mt[(k + M) % N] ^ (y >> 1) ^ odd;
            }
            self.index = 0;
        }
        let mut y = self.mt[self.index];
        self.index += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c_5680;
        y ^= (y << 15) & 0xefc6_0000;
        y ^ (y >> 18)
    }

    /// `random()`: in [0, 1), 53 bits
    pub fn random(&mut self) -> f64 {
        let (a, b) = (self.word() >> 5, self.word() >> 6);
        (f64::from(a) * 67108864.0 + f64::from(b)) * (1.0 / 9007199254740992.0)
    }

    /// `uniform(a, b)`
    pub fn uniform(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.random()
    }

    /// `randrange(n)`: in 0..n (`n` from 1 to 2^32 - 1)
    pub fn randrange(&mut self, n: u32) -> u32 {
        assert!(n > 0, "empty range for randrange()");
        let bits = 32 - n.leading_zeros(); // n.bit_length()
        loop {
            let r = self.word() >> (32 - bits);
            if r < n {
                return r;
            }
        }
    }

    /// `choice(xs)`
    pub fn choice<'a, T>(&mut self, xs: &'a [T]) -> &'a T {
        &xs[self.randrange(xs.len() as u32) as usize]
    }

    /// `getstate()` as JSON writes it: `[3, [624 words, index], gauss_next]`
    pub fn state(&self) -> Value {
        let mut words: Vec<Value> = self.mt.iter().map(|&w| Value::Int(w.into())).collect();
        words.push(Value::Int(self.index as i64));
        Value::List(vec![Value::Int(3), Value::List(words), self.gauss.map_or(Value::Null, Value::Float)])
    }

    /// `setstate(state)` of a new generator
    pub fn from_state(state: &Value) -> Result<Random> {
        let bad = || Error::Value("not the state of a random.Random".into());
        if item(state, 0)?.as_int() != Some(3) {
            return Err(bad());
        }
        let words = items(&item(state, 1)?)?;
        if words.len() != N + 1 {
            return Err(bad());
        }
        let mut mt = [0u32; N];
        for (slot, w) in mt.iter_mut().zip(&words) {
            *slot = w.as_int().and_then(|w| u32::try_from(w).ok()).ok_or_else(bad)?;
        }
        let index = words[N].as_int().and_then(|i| usize::try_from(i).ok()).filter(|&i| i <= N).ok_or_else(bad)?;
        let gauss = item(state, 2)?;
        let gauss = if gauss.is_null() { None } else { Some(gauss.num().ok_or_else(bad)?.f()) };
        Ok(Random { mt, index, gauss })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // the expected values are CPython's own (3.13): random.Random(seed).random() and the like, printed with repr
    #[test]
    fn draws_what_python_draws() {
        let mut r = Random::new(51);
        assert_eq!([r.random(), r.random(), r.random()], [0.243517762709337, 0.502208989503156, 0.16193751429080594]);
        assert_eq!(Random::new(51).uniform(-35.0, 35.0), -17.95375661034641);
        assert_eq!(Random::new(0).random(), 0.8444218515250481);
        // an int's sign is not in the seed; past 32 bits the seed has two words
        assert_eq!(Random::new(-7), Random::new(7));
        assert_ne!(Random::new(1 << 32), Random::new(0));
    }

    #[test]
    fn a_state_goes_out_and_back() {
        let mut r = Random::new(27);
        for _ in 0..1000 {
            r.random();
        }
        let mut again = Random::from_state(&r.state()).unwrap();
        assert_eq!(again, r);
        assert_eq!(again.random(), r.random());
        assert!(Random::from_state(&Value::List(vec![Value::Int(2), Value::List(vec![]), Value::Null])).is_err());
    }
}
