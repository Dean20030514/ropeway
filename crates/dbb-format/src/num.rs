// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Python's numbers, as the old modules computed with them (CPython 3.13, the Python inside Blender 5.2 and 5.3).
//!
//! - [`Num`]: a Python int or float. Records written by Daz Studio hold whole numbers as ints (`0`, `1`), and Python
//!   kept them ints through `+`, `-`, `*` (so `-0` stayed `0`, never `-0.0`): the same arithmetic here gives the same
//!   values and types. Ints are 64-bit (Python's are unbounded: past that range a result becomes a float).
//! - [`sum`]: `sum()` of numbers, with its compensated float summation (Neumaier), not a plain loop of `+`.
//! - [`pow`] and [`float_pow`]: `**` with CPython's special cases, then the C library's `pow`.
//! - the `math` functions: the same C library functions CPython calls (the platform's libm), their arguments hidden
//!   from the optimizer so that nothing is folded at compile time or rewritten (`pow(x, 2.0)` into `x * x`), and the
//!   errors `math` raises (ValueError "math domain error", OverflowError "math range error"); `hypot` is CPython's own.
//! - [`repr`], [`round_digits`] and [`fixed`]: `repr(float)`, `float(f"{x:.{n}g}")` and `format(x, ".{n}f")` (Rust's
//!   float formatting gives the same digits: shortest round trip, and correct rounding with ties to even).

use crate::{Error, Result};
use std::cmp::Ordering;
use std::hint::black_box;
use std::ops::{Add, Mul, Neg, Sub};

pub const PI: f64 = std::f64::consts::PI;

/// A Python int or float.
#[derive(Clone, Copy, Debug)]
pub enum Num {
    Int(i64),
    Float(f64),
}

pub use Num::{Float, Int};

impl Num {
    /// `float(x)`
    pub fn f(self) -> f64 {
        match self {
            Int(i) => i as f64,
            Float(x) => x,
        }
    }

    /// `float(x)` as a Num
    pub fn float(self) -> Num {
        Float(self.f())
    }

    /// `str(x)`
    pub fn py_str(self) -> String {
        match self {
            Int(i) => i.to_string(),
            Float(x) => repr(x),
        }
    }

    /// `bool(x)`
    pub fn truthy(self) -> bool {
        match self {
            Int(i) => i != 0,
            Float(x) => x != 0.0,
        }
    }

    /// `abs(x)`
    pub fn abs(self) -> Num {
        match self {
            Int(i) => i.checked_abs().map_or(Float((i as f64).abs()), Int),
            Float(x) => Float(x.abs()),
        }
    }

    /// `self / other` (true division): ZeroDivisionError when `other` is 0.
    pub fn div(self, other: Num) -> Result<Num> {
        if !other.truthy() {
            return Err(Error::ZeroDivision(
                if matches!((self, other), (Int(_), Int(_))) { "division by zero" } else { "float division by zero" }
                    .into(),
            ));
        }
        Ok(Float(self.f() / other.f()))
    }
}

impl From<f64> for Num {
    fn from(x: f64) -> Num {
        Float(x)
    }
}

impl From<i64> for Num {
    fn from(i: i64) -> Num {
        Int(i)
    }
}

impl PartialEq for Num {
    /// `==` (an int and a float compare by value)
    fn eq(&self, other: &Num) -> bool {
        match (*self, *other) {
            (Int(a), Int(b)) => a == b,
            (a, b) => a.f() == b.f(),
        }
    }
}

impl PartialOrd for Num {
    fn partial_cmp(&self, other: &Num) -> Option<Ordering> {
        match (*self, *other) {
            (Int(a), Int(b)) => Some(a.cmp(&b)),
            (a, b) => a.f().partial_cmp(&b.f()),
        }
    }
}

impl PartialEq<f64> for Num {
    fn eq(&self, other: &f64) -> bool {
        self.f() == *other
    }
}

impl PartialOrd<f64> for Num {
    fn partial_cmp(&self, other: &f64) -> Option<Ordering> {
        self.f().partial_cmp(other)
    }
}

macro_rules! arith {
    ($trait:ident, $method:ident, $checked:ident, $op:tt) => {
        impl $trait for Num {
            type Output = Num;
            fn $method(self, other: Num) -> Num {
                match (self, other) {
                    (Int(a), Int(b)) => a.$checked(b).map_or(Float(a as f64 $op b as f64), Int),
                    (a, b) => Float(a.f() $op b.f()),
                }
            }
        }
        impl $trait<f64> for Num {
            type Output = Num;
            fn $method(self, other: f64) -> Num {
                Float(self.f() $op other)
            }
        }
        impl $trait<Num> for f64 {
            type Output = Num;
            fn $method(self, other: Num) -> Num {
                Float(self $op other.f())
            }
        }
    };
}

arith!(Add, add, checked_add, +);
arith!(Sub, sub, checked_sub, -);
arith!(Mul, mul, checked_mul, *);

impl Neg for Num {
    type Output = Num;
    fn neg(self) -> Num {
        match self {
            Int(i) => i.checked_neg().map_or(Float(-(i as f64)), Int),
            Float(x) => Float(-x),
        }
    }
}

/// `max(a, b)`: `b` only when `b > a` (so a NaN `a` stays, and of equal values the first)
pub fn max(a: Num, b: Num) -> Num {
    if b > a { b } else { a }
}

/// `min(a, b)`: `b` only when `b < a`
pub fn min(a: Num, b: Num) -> Num {
    if b < a { b } else { a }
}

pub fn max_f(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}

pub fn min_f(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

/// `sum(items)` (start 0) as CPython 3.13 adds: ints exactly while there are only ints; from the first float on,
/// floats with Neumaier's compensation, ints added to the running float as they come, the compensation added at the
/// end when it is not 0 and finite.
pub fn sum<I: IntoIterator<Item = Num>>(items: I) -> Num {
    let mut it = items.into_iter();
    let mut ints: i64 = 0;
    let mut total = loop {
        match it.next() {
            None => return Int(ints),
            Some(Int(b)) => match ints.checked_add(b) {
                Some(s) => ints = s,
                None => break ints as f64 + b as f64,
            },
            Some(Float(x)) => break ints as f64 + x,
        }
    };
    let mut c = 0.0f64;
    for item in it {
        match item {
            Float(x) => {
                let t = total + x;
                if total.abs() >= x.abs() {
                    c += (total - t) + x;
                } else {
                    c += (x - t) + total;
                }
                total = t;
            }
            Int(v) => total += v as f64,
        }
    }
    if c != 0.0 && c.is_finite() {
        total += c;
    }
    Float(total)
}

/// `sum()` of floats
pub fn sum_f<I: IntoIterator<Item = f64>>(items: I) -> f64 {
    sum(items.into_iter().map(Float)).f()
}

/// `a / b` for floats: ZeroDivisionError when `b` is 0.
pub fn fdiv(a: f64, b: f64) -> Result<f64> {
    if b == 0.0 {
        return Err(Error::ZeroDivision("float division by zero".into()));
    }
    Ok(a / b)
}

fn is_odd_integer(x: f64) -> bool {
    (x.abs() % 2.0) == 1.0
}

/// `iv ** iw` for floats (CPython's float_pow): its special cases, then the C library's `pow`.
pub fn float_pow(iv: f64, iw: f64) -> Result<f64> {
    if iw == 0.0 {
        return Ok(1.0);
    }
    if iv.is_nan() {
        return Ok(iv);
    }
    if iw.is_nan() {
        return Ok(if iv == 1.0 { 1.0 } else { iw });
    }
    if iw.is_infinite() {
        let a = iv.abs();
        return Ok(if a == 1.0 {
            1.0
        } else if (iw > 0.0) == (a > 1.0) {
            iw.abs()
        } else {
            0.0
        });
    }
    if iv.is_infinite() {
        let odd = is_odd_integer(iw);
        return Ok(if iw > 0.0 {
            if odd { iv } else { iv.abs() }
        } else if odd {
            0.0f64.copysign(iv)
        } else {
            0.0
        });
    }
    if iv == 0.0 {
        if iw < 0.0 {
            return Err(Error::ZeroDivision("zero to a negative power".into()));
        }
        return Ok(if is_odd_integer(iw) { iv } else { 0.0 });
    }
    let mut base = iv;
    let mut negate = false;
    if iv < 0.0 {
        if iw != iw.floor() {
            return Err(Error::Value("a negative number to a fractional power is complex".into()));
        }
        base = -iv;
        negate = is_odd_integer(iw);
    }
    if base == 1.0 {
        return Ok(if negate { -1.0 } else { 1.0 });
    }
    let r = black_box(base).powf(black_box(iw));
    if r.is_infinite() {
        return Err(Error::Overflow("(34, 'Numerical result out of range')".into()));
    }
    Ok(if negate { -r } else { r })
}

/// `b ** e`: an int to a non-negative int power stays an int, everything else is `float_pow`.
pub fn pow(b: Num, e: Num) -> Result<Num> {
    if let (Int(a), Int(n)) = (b, e) {
        if n >= 0 {
            if let Some(v) = u32::try_from(n).ok().and_then(|n| a.checked_pow(n)) {
                return Ok(Int(v));
            }
        }
    }
    Ok(Float(float_pow(b.f(), e.f())?))
}

/// `a % b` for floats (the result has the sign of `b`)
pub fn fmod(a: f64, b: f64) -> Result<f64> {
    if b == 0.0 {
        return Err(Error::ZeroDivision("float modulo".into()));
    }
    let m = a % b;
    Ok(if m != 0.0 {
        if (b < 0.0) != (m < 0.0) { m + b } else { m }
    } else {
        0.0f64.copysign(b)
    })
}

// ------------------------------------------------------------------ math

fn domain() -> Error {
    Error::Value("math domain error".into())
}

/// CPython's math_1: NaN from a number is a domain error, an infinity from a finite number a range error (or a
/// domain error where the function has a pole).
fn math1(r: f64, x: f64, can_overflow: bool) -> Result<f64> {
    if r.is_nan() && !x.is_nan() {
        return Err(domain());
    }
    if r.is_infinite() && x.is_finite() {
        return Err(if can_overflow { Error::Overflow("math range error".into()) } else { domain() });
    }
    Ok(r)
}

pub fn sin(x: f64) -> Result<f64> {
    math1(black_box(x).sin(), x, false)
}

pub fn cos(x: f64) -> Result<f64> {
    math1(black_box(x).cos(), x, false)
}

pub fn tan(x: f64) -> Result<f64> {
    math1(black_box(x).tan(), x, false)
}

pub fn asin(x: f64) -> Result<f64> {
    math1(black_box(x).asin(), x, false)
}

pub fn acos(x: f64) -> Result<f64> {
    math1(black_box(x).acos(), x, false)
}

pub fn exp(x: f64) -> Result<f64> {
    math1(black_box(x).exp(), x, true)
}

pub fn sqrt(x: f64) -> Result<f64> {
    math1(black_box(x).sqrt(), x, false)
}

pub fn log2(x: f64) -> Result<f64> {
    math1(black_box(x).log2(), x, false)
}

pub fn log10(x: f64) -> Result<f64> {
    math1(black_box(x).log10(), x, false)
}

/// `math.log(x)`, the natural logarithm
pub fn log(x: f64) -> Result<f64> {
    math1(black_box(x).ln(), x, false)
}

/// `math.atan2(y, x)` (CPython's m_atan2: its own answers for infinities and zeros, else the C library's)
pub fn atan2(y: f64, x: f64) -> f64 {
    if x.is_nan() || y.is_nan() {
        return f64::NAN;
    }
    if y.is_infinite() {
        if x.is_infinite() {
            return if x.is_sign_positive() { (0.25 * PI).copysign(y) } else { (0.75 * PI).copysign(y) };
        }
        return (0.5 * PI).copysign(y);
    }
    if x.is_infinite() || y == 0.0 {
        return if x.is_sign_positive() { 0.0f64.copysign(y) } else { PI.copysign(y) };
    }
    black_box(y).atan2(black_box(x))
}

/// `math.radians(x)`
pub fn radians(x: f64) -> f64 {
    x * (PI / 180.0)
}

/// `math.degrees(x)`
pub fn degrees(x: f64) -> f64 {
    x * (180.0 / PI)
}

/// `math.floor(x)` as a float (Python gives an int; the code multiplies it by a float): an error for NaN and
/// infinities, as Python's int conversion raises.
pub fn floor(x: f64) -> Result<f64> {
    if x.is_nan() {
        return Err(Error::Value("cannot convert float NaN to integer".into()));
    }
    if x.is_infinite() {
        return Err(Error::Overflow("cannot convert float infinity to integer".into()));
    }
    Ok(x.floor())
}

/// `int(x)` of a float (towards 0), wide enough for any slice bound a file can give
pub fn int_of(x: f64) -> Result<i128> {
    floor(x)?; // its errors
    Ok(x.trunc().clamp(i128::MIN as f64, i128::MAX as f64) as i128)
}

/// frexp's exponent: x = m 2^e with 0.5 <= |m| < 1 (x finite, not 0)
fn frexp_exp(x: f64) -> i32 {
    let bits = x.to_bits();
    let e = ((bits >> 52) & 0x7ff) as i32;
    if e == 0 {
        frexp_exp(x * f64::from_bits(0x4350_0000_0000_0000)) - 54 // subnormal: times 2^54
    } else {
        e - 1022
    }
}

/// 2^k for -1074 <= k <= 1023, exact
fn exp2i(k: i32) -> f64 {
    if k >= -1022 {
        f64::from_bits(((k + 1023) as u64) << 52)
    } else {
        f64::from_bits(1u64 << (k + 1074))
    }
}

fn dl_fast_sum(a: f64, b: f64) -> (f64, f64) {
    let x = a + b;
    (x, (a - x) + b)
}

fn dl_mul(x: f64, y: f64) -> (f64, f64) {
    let z = x * y;
    (z, x.mul_add(y, -z))
}

/// CPython's vector_norm (Modules/mathmodule.c): coordinates already absolute, `max` their largest
fn vector_norm(vec: &mut [f64], max: f64, found_nan: bool) -> f64 {
    if max.is_infinite() {
        return max;
    }
    if found_nan {
        return f64::NAN;
    }
    if max == 0.0 || vec.len() <= 1 {
        return max;
    }
    let max_e = frexp_exp(max);
    if max_e < -1023 {
        for v in vec.iter_mut() {
            *v /= f64::MIN_POSITIVE;
        }
        return f64::MIN_POSITIVE * vector_norm(vec, max / f64::MIN_POSITIVE, found_nan);
    }
    let scale = exp2i(-max_e);
    let (mut csum, mut frac1, mut frac2) = (1.0f64, 0.0f64, 0.0f64);
    for &v in vec.iter() {
        let x = v * scale;
        let pr = dl_mul(x, x);
        let sm = dl_fast_sum(csum, pr.0);
        csum = sm.0;
        frac1 += pr.1;
        frac2 += sm.1;
    }
    let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
    let pr = dl_mul(-h, h);
    let sm = dl_fast_sum(csum, pr.0);
    csum = sm.0;
    frac1 += pr.1;
    frac2 += sm.1;
    let x = csum - 1.0 + (frac1 + frac2);
    h += x / (2.0 * h);
    h / scale
}

/// `math.hypot(*coords)`
pub fn hypot(coords: &[f64]) -> f64 {
    let mut v: Vec<f64> = coords.iter().map(|c| c.abs()).collect();
    let mut max = 0.0f64;
    let mut found_nan = false;
    for &x in &v {
        found_nan |= x.is_nan();
        if x > max {
            max = x;
        }
    }
    vector_norm(&mut v, max, found_nan)
}

// ------------------------------------------------------------------ formatting

/// `repr(x)` of a float
pub fn repr(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    if x == 0.0 {
        return if x.is_sign_negative() { "-0.0".into() } else { "0.0".into() };
    }
    let s = format!("{x:e}"); // shortest round-trip digits: "-1.2345e-5"
    let (mant, exp) = s.split_once('e').expect("float in exponent form");
    let exp: i32 = exp.parse().expect("exponent");
    let (neg, mant) = match mant.strip_prefix('-') {
        Some(m) => (true, m),
        None => (false, mant),
    };
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    let decpt = exp + 1;
    let mut out = String::with_capacity(digits.len() + 8);
    if neg {
        out.push('-');
    }
    if decpt <= -4 || decpt > 16 {
        out.push_str(&digits[..1]);
        if digits.len() > 1 {
            out.push('.');
            out.push_str(&digits[1..]);
        }
        out.push_str(&format!("e{}{:02}", if exp < 0 { '-' } else { '+' }, exp.abs()));
    } else if decpt <= 0 {
        out.push_str("0.");
        out.extend(std::iter::repeat_n('0', (-decpt) as usize));
        out.push_str(&digits);
    } else if decpt as usize >= digits.len() {
        out.push_str(&digits);
        out.extend(std::iter::repeat_n('0', decpt as usize - digits.len()));
        out.push_str(".0");
    } else {
        out.push_str(&digits[..decpt as usize]);
        out.push('.');
        out.push_str(&digits[decpt as usize..]);
    }
    out
}

/// `float(f"{x:.{digits}g}")`: `x` rounded to `digits` (at least 1) significant digits
pub fn round_digits(x: f64, digits: usize) -> f64 {
    format!("{:.*e}", digits.max(1) - 1, x).parse().unwrap_or(x)
}

/// `format(x, f".{prec}f")` of a finite float
pub fn fixed(x: f64, prec: usize) -> String {
    format!("{x:.prec$}")
}

/// `format(x, "g")` (`f"{x:g}"`): six significant digits, fixed from 1e-4 up to 1e6, else an exponent of at least
/// two digits; trailing zeros dropped
pub fn format_g(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf" } else { "-inf" }.into();
    }
    if x == 0.0 {
        return if x.is_sign_negative() { "-0" } else { "0" }.into();
    }
    let strip = |s: String| {
        if s.contains('.') { s.trim_end_matches('0').trim_end_matches('.').to_string() } else { s }
    };
    let sci = format!("{x:.5e}");
    let (mantissa, exp) = sci.split_once('e').expect("an exponent");
    let exp: i32 = exp.parse().expect("an integer exponent");
    if (-4..6).contains(&exp) {
        strip(format!("{x:.*}", (5 - exp) as usize))
    } else {
        format!("{}e{}{:02}", strip(mantissa.to_string()), if exp < 0 { '-' } else { '+' }, exp.abs())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ints_stay_ints() {
        assert!(matches!(-Int(0), Int(0)));
        assert!(matches!(-Float(0.0), Float(x) if x.is_sign_negative()));
        assert!(matches!(Int(2) * Int(3) + Int(1), Int(7)));
        assert!(matches!(Int(2) * Float(0.5), Float(x) if x == 1.0));
        assert!(matches!(Int(0) * Float(-0.5), Float(x) if x == 0.0 && x.is_sign_negative()));
        assert!(matches!(Int(3).div(Int(2)), Ok(Float(x)) if x == 1.5));
        assert!(matches!(Float(1.0).div(Int(0)), Err(Error::ZeroDivision(_))));
        assert!(matches!(pow(Int(2), Int(3)), Ok(Int(8))));
        assert!(matches!(pow(Int(2), Int(-1)), Ok(Float(x)) if x == 0.5));
        assert!(matches!(pow(Float(-2.0), Int(3)), Ok(Float(x)) if x == -8.0));
        assert!(pow(Float(0.0), Float(-1.0)).is_err());
        assert!(matches!(max(Int(1), Float(1.0)), Int(1)));
        assert!(matches!(min(Float(f64::NAN), Int(1)), Float(x) if x.is_nan()));
        assert!(matches!(max(Int(0), Float(f64::NAN)), Int(0)));
    }

    #[test]
    fn sum_is_pythons() {
        // 0.1 + 0.2 + 0.3: plain addition gives 0.6000000000000001, Python's sum 0.6
        assert_eq!(sum_f([0.1, 0.2, 0.3]), 0.6);
        assert_eq!(0.1 + 0.2 + 0.3, 0.6000000000000001);
        assert!(matches!(sum([Int(1), Int(2)]), Int(3)));
        assert!(matches!(sum([]), Int(0)));
        assert!(sum([Float(-0.0)]).f().is_sign_positive()); // 0 + -0.0
        assert_eq!(sum_f([1e100, 1.0, -1e100]), 1.0);
    }

    #[test]
    fn math_errors() {
        assert!(asin(1.0000000000000002).is_err());
        assert!(exp(1000.0).is_err());
        assert!(log2(0.0).is_err());
        assert!(sqrt(-1.0).is_err());
        assert!(asin(f64::NAN).unwrap().is_nan());
        assert_eq!(fmod(-1.0, 360.0).unwrap(), 359.0);
        assert!(fmod(-0.0, 360.0).unwrap().is_sign_positive());
        assert_eq!(atan2(0.0, -1.0), PI);
        assert_eq!(atan2(-0.0, -1.0), -PI);
        assert_eq!(hypot(&[3.0, 4.0]), 5.0);
        assert_eq!(hypot(&[0.0, 0.0]), 0.0);
        assert!(hypot(&[f64::NAN, f64::INFINITY]).is_infinite());
        assert_eq!(hypot(&[5e-324, 5e-324]), 5e-324); // subnormal: the scaled branch
        assert_eq!(degrees(radians(90.0)), 90.0);
    }

    #[test]
    fn g_formatting() {
        // format(x, "g") of each in Python
        let xs = [0.0, -0.0, 1.0, 50.0, 35.5, 1e-5, 0.0001, 0.00012345678, 123456.0, 999999.5, 1234567.0, 1e16,
                  -2.5e-7, 85.0, 24.000001, 1e100, f64::INFINITY, f64::NAN, 0.1 + 0.2];
        let want = ["0", "-0", "1", "50", "35.5", "1e-05", "0.0001", "0.000123457", "123456", "1e+06", "1.23457e+06",
                    "1e+16", "-2.5e-07", "85", "24", "1e+100", "inf", "nan", "0.3"];
        for (x, w) in xs.iter().zip(want) {
            assert_eq!(format_g(*x), w, "{x}");
        }
    }

    #[test]
    fn formatting() {
        for (x, want) in [
            (1e16, "1e+16"),
            (1e15, "1000000000000000.0"),
            (1e-4, "0.0001"),
            (1e-5, "1e-05"),
            (-123.456, "-123.456"),
            (0.1 + 0.2, "0.30000000000000004"),
            (5e-324, "5e-324"),
            (1.7976931348623157e308, "1.7976931348623157e+308"),
            (2.5, "2.5"),
            (100.0, "100.0"),
        ] {
            assert_eq!(repr(x), want);
        }
        assert_eq!(round_digits(0.00048828125, 7), 0.0004882812); // a tie: to even
        assert_eq!(round_digits(1.0 / 3.0, 10), 0.3333333333);
        assert_eq!(fixed(2f64.powi(-21), 20), "0.00000047683715820312");
        assert_eq!(fixed(1e20, 20), "100000000000000000000.00000000000000000000");
    }
}
