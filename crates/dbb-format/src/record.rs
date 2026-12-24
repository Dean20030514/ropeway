// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Reading records ([`Value`]) as the Python modules read them (plan item 29.3): `d[key]` (KeyError), `v[i]` (an
//! index from the end when negative; IndexError), unpacking, and numbers as Python's arithmetic takes them.

use crate::num::Num;
use crate::value::Value;
use crate::{Error, Result};

/// `d[key]` of a record: KeyError when missing, TypeError when it is no dict
pub fn field<'a>(d: &'a Value, key: &str) -> Result<&'a Value> {
    match d {
        Value::Dict(dict) => dict.get(key).ok_or_else(|| Error::Key(key.to_string())),
        v => Err(Error::Type(format!("'{}' object is not subscriptable", v.type_name()))),
    }
}

/// `d.get(key)` of a record: None when missing (`Some(Null)` for a None it holds), AttributeError when it is no dict
pub fn get<'a>(d: &'a Value, key: &str) -> Result<Option<&'a Value>> {
    match d {
        Value::Dict(dict) => Ok(dict.get(key)),
        v => Err(Error::Attribute(format!("'{}' object has no attribute 'get'", v.type_name()))),
    }
}

/// A number as Python's arithmetic takes it (a bool is an int)
pub fn number(v: &Value) -> Result<Num> {
    v.num_or_bool().ok_or_else(|| Error::Type(format!("unsupported operand type for arithmetic: '{}'", v.type_name())))
}

/// `float(v)`: a number (a bool too) or a str as Python parses it (ValueError), TypeError for anything else
pub fn float(v: &Value) -> Result<f64> {
    if let Some(n) = v.num_or_bool() {
        return Ok(n.f());
    }
    match v {
        Value::Str(s) => crate::text::parse_float(s)
            .ok_or_else(|| Error::Value(format!("could not convert string to float: {}", crate::text::repr_str(s)))),
        v => Err(Error::Type(format!("float() argument must be a string or a real number, not '{}'", v.type_name()))),
    }
}

/// The numbers of a comparison `a <op> b` (Python's `TypeError` when either is not a number)
pub fn compared(a: &Value, op: &str, b: &Value) -> Result<(Num, Num)> {
    match (a.num_or_bool(), b.num_or_bool()) {
        (Some(x), Some(y)) => Ok((x, y)),
        _ => Err(Error::Type(format!(
            "'{op}' not supported between instances of '{}' and '{}'",
            a.type_name(),
            b.type_name()
        ))),
    }
}

/// `d[key]` as a number
pub fn num_field(d: &Value, key: &str) -> Result<Num> {
    number(field(d, key)?)
}

/// The items of a list or tuple
pub fn items(v: &Value) -> Result<Vec<Value>> {
    match v {
        Value::List(_) | Value::Arr(_) => Ok(v.items().into_owned()),
        Value::Other(o) if o.items.is_some() => Ok(o.items.clone().unwrap_or_default()),
        v => Err(Error::Type(format!("'{}' object is not iterable", v.type_name()))),
    }
}

/// `xs[i]`: a negative `i` counts from the end
pub fn index<T: Clone>(xs: &[T], i: i64) -> Result<T> {
    let at = if i < 0 { i + xs.len() as i64 } else { i };
    usize::try_from(at)
        .ok()
        .and_then(|k| xs.get(k))
        .cloned()
        .ok_or_else(|| Error::Index("list index out of range".into()))
}

/// `v[i]` of a list or tuple
pub fn item(v: &Value, i: i64) -> Result<Value> {
    let xs = items(v).map_err(|_| Error::Type(format!("'{}' object is not subscriptable", v.type_name())))?;
    index(&xs, i)
}

/// `v[i]` as a number
pub fn num_item(v: &Value, i: i64) -> Result<Num> {
    number(&item(v, i)?)
}

/// `v[0]`, `v[1]`, `v[2]` (more items are not read)
pub fn vec3(v: &Value) -> Result<[Num; 3]> {
    Ok([num_item(v, 0)?, num_item(v, 1)?, num_item(v, 2)?])
}

/// `a, b, ... = v` (exactly N items)
pub fn unpack<const N: usize>(v: &Value) -> Result<[Value; N]> {
    let xs = items(v).map_err(|_| Error::Type(format!("cannot unpack non-iterable {} object", v.type_name())))?;
    if xs.len() != N {
        return Err(Error::Value(if xs.len() > N {
            format!("too many values to unpack (expected {N})")
        } else {
            format!("not enough values to unpack (expected {N}, got {})", xs.len())
        }));
    }
    Ok(xs.try_into().unwrap_or_else(|_| unreachable!()))
}

/// `a, b, ... = v` of numbers
pub fn unpack_nums<const N: usize>(v: &Value) -> Result<[Num; N]> {
    let xs = unpack::<N>(v)?;
    let mut out = [Num::Int(0); N];
    for (slot, x) in out.iter_mut().zip(&xs) {
        *slot = number(x)?;
    }
    Ok(out)
}

/// The numbers of a list
pub fn numbers(v: &Value) -> Result<Vec<Num>> {
    items(v)?.iter().map(number).collect()
}

/// `m[i][j]` for i < R, j < C
pub fn rows<const R: usize, const C: usize>(v: &Value) -> Result<[[Num; C]; R]> {
    let mut m = [[Num::Int(0); C]; R];
    for (i, row) in m.iter_mut().enumerate() {
        let r = item(v, i as i64)?;
        for (j, slot) in row.iter_mut().enumerate() {
            *slot = num_item(&r, j as i64)?;
        }
    }
    Ok(m)
}

/// A number back as a Value
pub fn num_value(n: Num) -> Value {
    match n {
        Num::Int(i) => Value::Int(i),
        Num::Float(f) => Value::Float(f),
    }
}

fn nums_value(xs: &[Num]) -> Value {
    Value::List(xs.iter().map(|&x| num_value(x)).collect())
}

/// A matrix as a list of lists
pub fn matrix_value<const C: usize>(m: &[[Num; C]]) -> Value {
    Value::List(m.iter().map(|r| nums_value(r)).collect())
}

/// `d.get(key, [])` (or `d.get(key) or []`) as a list of records
pub fn list_of(d: &Value, key: &str, or_empty: bool) -> Result<Vec<Value>> {
    match d.get(key) {
        None => Ok(vec![]),
        Some(v) if or_empty && !v.truthy() => Ok(vec![]),
        Some(v) => items(v),
    }
}
