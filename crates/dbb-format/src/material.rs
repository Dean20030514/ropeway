// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz material -> Principled BSDF recipe (plan item 5; `dbb_format.material` until plan item 29.3).
//!
//! [`recipe`] turns a package Material record (spec/FORMAT.md) into a description of a Principled BSDF set-up that
//! the Blender importer builds as nodes. The decision uses the shader type (`Material.shader`, Daz's
//! `getMaterialName()`) and the property values only, never the surface name, so renamed surfaces convert the same
//! way.
//!
//! Surfaces are classified by what their parameters do:
//!
//! - "thin_glass": thin-walled refraction (Genesis eye moisture, cornea, tear). Light passes straight through a thin
//!   wall, so it becomes a transparent pass-through plus the specular layer: it does not darken the eye in Cycles
//!   (no glass shadows) and shows the iris in EEVEE without ray-traced refraction.
//! - "glass": refraction through a solid (not thin-walled).
//! - "cutout": Cutout Opacity below 1 or mapped (eyelashes, brows, hair cards).
//! - "skin": translucency into a volume (subsurface), Iray Uber with Thin Walled off or PBRSkin.
//! - "thin_translucent": translucency of a thin wall (leaves, cards): Principled Thin Wall with subsurface weight.
//! - "opaque": everything else.
//!
//! Channels are small trees ([`Channel`]); the importer turns them into nodes. Skin brightness and subsurface size
//! come from the Iray volume (see [`volume`], [`interior_reflectance`]): light that Iray sends into the volume
//! through the translucency lobe is partly absorbed there, so translucent skin is darker than its base colour map.
//! Colours are linear (FORMAT.md MaterialValue). Formulas follow the Iray Uber / PBRSkin parameter meanings; where the
//! conversion is an approximation the code says so. Daz to Blender bridges by Daz 3D (Apache-2.0) and Diffeomorphic
//! (GPL-2.0-or-later) were read for reference only; no code is taken from them.
//!
//! As the Python module did it: the same arithmetic in the same order ([`crate::num`]), properties read in the same
//! order (which one a damaged record fails on first, and the order `resolve` is called in), the same errors.

use crate::lights;
use crate::num::{self, Float, max_f, min_f, sum_f};
use crate::record;
use crate::text;
use crate::value::{Dict, Value};
use crate::{Error, Result};

// ------------------------------------------------------------------ channel trees

/// A constant channel value (`Value.v`): a float or a tuple of floats (colours: three)
#[derive(Clone, Debug, PartialEq)]
pub enum Const {
    S(f64),
    T(Vec<f64>),
}

impl Const {
    pub fn rgb(c: [f64; 3]) -> Const {
        Const::T(c.to_vec())
    }

    fn is_tuple(&self) -> bool {
        matches!(self, Const::T(_))
    }

    /// `c if isinstance(c, tuple) else (c,)`
    fn items(&self) -> Vec<f64> {
        match self {
            Const::S(x) => vec![*x],
            Const::T(v) => v.clone(),
        }
    }

    /// `c if isinstance(c, tuple) else (c,) * 3`
    fn three(&self) -> Vec<f64> {
        match self {
            Const::S(x) => vec![*x; 3],
            Const::T(v) => v.clone(),
        }
    }
}

/// A channel: what a Principled input is made of. `O` is what a texture's image is (the path `resolve` gave); in a
/// tree built in Python, [`Channel::Other`] is anything there that is no channel.
#[derive(Clone, Debug, PartialEq)]
pub enum Channel<O> {
    Value(Const),
    /// An image map. `data` = true for non-colour data (weights, roughness, normals).
    Texture {
        path: O,
        data: bool,
    },
    /// Value times textures (Daz: a property value multiplies its map).
    Product(Vec<Channel<O>>),
    OneMinus(Box<Channel<O>>),
    /// Linear blend a + (b - a) * fac: (fac, a, b).
    Mix(Box<Channel<O>>, Box<Channel<O>>, Box<Channel<O>>),
    Sum(Vec<Channel<O>>),
    /// A colour reduced to one value per pixel: "average" or "max" of R, G and B (MDL base::blend_color_layers'
    /// mono_average; its color_layer_color mode keeps the HSV value, the largest channel).
    Mono(Box<Channel<O>>, String),
    /// a / b, with b kept at QUOTIENT_FLOOR or above.
    Quotient(Box<Channel<O>>, Box<Channel<O>>),
    /// Anything else (constant None, nominal 0, no textures).
    Other(O),
}

use Channel as C;

impl<O> Channel<O> {
    pub fn value(x: f64) -> Channel<O> {
        C::Value(Const::S(x))
    }

    pub fn rgb(c: [f64; 3]) -> Channel<O> {
        C::Value(Const::rgb(c))
    }
}

pub const QUOTIENT_FLOOR: f64 = 1e-4;

fn empty(f: &str) -> Error {
    Error::Value(format!("{f}() iterable argument is empty"))
}

/// `max(xs)`: the first of the largest (a NaN first stays)
fn py_max(xs: &[f64]) -> Result<f64> {
    let (first, rest) = xs.split_first().ok_or_else(|| empty("max"))?;
    Ok(rest.iter().fold(*first, |m, &x| max_f(m, x)))
}

/// `min(xs)`
fn py_min(xs: &[f64]) -> Result<f64> {
    let (first, rest) = xs.split_first().ok_or_else(|| empty("min"))?;
    Ok(rest.iter().fold(*first, |m, &x| min_f(m, x)))
}

/// `sum(v) / len(v)` of a tuple, the value itself else
pub fn mean(c: &Const) -> Result<f64> {
    match c {
        Const::S(x) => Ok(*x),
        Const::T(v) if v.is_empty() => Err(Error::ZeroDivision("division by zero".into())),
        Const::T(v) => Ok(sum_f(v.iter().copied()) / v.len() as f64),
    }
}

/// A tuple's largest value (`mode` "max") or its mean (any other), a float as it is
pub fn reduce(c: &Const, mode: &str) -> Result<Const> {
    match c {
        Const::S(_) => Ok(c.clone()),
        Const::T(v) if mode == "max" => Ok(Const::S(py_max(v)?)),
        Const::T(_) => Ok(Const::S(mean(c)?)),
    }
}

/// `a * b`, a tuple and a float channel by channel (zip: the shorter decides)
pub fn mul(a: &Const, b: &Const) -> Const {
    if a.is_tuple() || b.is_tuple() {
        return Const::T(a.three().iter().zip(b.three()).map(|(x, y)| x * y).collect());
    }
    match (a, b) {
        (Const::S(x), Const::S(y)) => Const::S(x * y),
        _ => unreachable!(),
    }
}

/// `a / b`, b kept at QUOTIENT_FLOOR or above
pub fn div(a: &Const, b: &Const) -> Const {
    if a.is_tuple() || b.is_tuple() {
        return Const::T(a.three().iter().zip(b.three()).map(|(x, y)| x / max_f(QUOTIENT_FLOOR, y)).collect());
    }
    match (a, b) {
        (Const::S(x), Const::S(y)) => Const::S(x / max_f(QUOTIENT_FLOOR, *y)),
        _ => unreachable!(),
    }
}

/// The sum of constants: three channels when any is a tuple (IndexError for a shorter one)
pub fn add(values: &[Const]) -> Result<Const> {
    if values.iter().any(Const::is_tuple) {
        let mut out = Vec::with_capacity(3);
        for i in 0..3 {
            let mut items = Vec::with_capacity(values.len());
            for v in values {
                items.push(match v {
                    Const::S(x) => *x,
                    Const::T(t) => *t.get(i).ok_or_else(|| Error::Index("tuple index out of range".into()))?,
                });
            }
            out.push(sum_f(items));
        }
        return Ok(Const::T(out));
    }
    Ok(Const::S(sum_f(values.iter().map(|v| match v {
        Const::S(x) => *x,
        Const::T(_) => unreachable!(),
    }))))
}

/// `a - c`
pub fn sub(a: f64, c: &Const) -> Const {
    match c {
        Const::S(x) => Const::S(a - x),
        Const::T(v) => Const::T(v.iter().map(|x| a - x).collect()),
    }
}

/// `a + (b - a) * f`, f a tuple's mean
pub fn lerp(a: &Const, b: &Const, f: &Const) -> Result<Const> {
    if a.is_tuple() || b.is_tuple() {
        let f = mean(f)?;
        return Ok(Const::T(a.three().iter().zip(b.three()).map(|(x, y)| x + (y - x) * f).collect()));
    }
    match (a, b) {
        (Const::S(x), Const::S(y)) => Ok(Const::S(x + (y - x) * mean(f)?)),
        _ => unreachable!(),
    }
}

/// The value of a channel without textures, or None when it depends on a texture.
pub fn constant<O>(ch: &Channel<O>) -> Result<Option<Const>> {
    Ok(match ch {
        C::Value(v) => Some(v.clone()),
        C::OneMinus(x) => constant(x)?.map(|c| sub(1.0, &c)),
        C::Mix(fac, a, b) => match (constant(fac)?, constant(a)?, constant(b)?) {
            (Some(f), Some(a), Some(b)) => Some(lerp(&a, &b, &f)?),
            _ => None,
        },
        C::Sum(terms) => {
            let cs = terms.iter().map(constant).collect::<Result<Vec<_>>>()?;
            match cs.into_iter().collect::<Option<Vec<_>>>() {
                Some(cs) => Some(add(&cs)?),
                None => None,
            }
        }
        C::Product(factors) => {
            let cs = factors.iter().map(constant).collect::<Result<Vec<_>>>()?;
            cs.into_iter().collect::<Option<Vec<_>>>().map(|cs| cs.iter().fold(Const::S(1.0), |out, c| mul(&out, c)))
        }
        C::Mono(x, mode) => match constant(x)? {
            Some(c) => Some(reduce(&c, mode)?),
            None => None,
        },
        C::Quotient(a, b) => match (constant(a)?, constant(b)?) {
            (Some(a), Some(b)) => Some(div(&a, &b)),
            _ => None,
        },
        C::Texture { .. } | C::Other(_) => None,
    })
}

/// A scalar size of the channel: its value with textures counted as 1 (decides which lobe dominates).
pub fn nominal<O>(ch: &Channel<O>) -> Result<f64> {
    Ok(match ch {
        C::Value(v) => mean(v)?,
        C::Texture { .. } => 1.0,
        C::Product(factors) => {
            let mut out = 1.0;
            for f in factors {
                out *= nominal(f)?;
            }
            out
        }
        C::OneMinus(x) => {
            if constant(x)?.is_some() {
                1.0 - nominal(x)?
            } else {
                0.5
            }
        }
        C::Mix(fac, a, b) => {
            let f = nominal(fac)?;
            nominal(a)? * (1.0 - f) + nominal(b)? * f
        }
        C::Sum(terms) => sum_f(terms.iter().map(nominal).collect::<Result<Vec<_>>>()?),
        C::Mono(x, _) => nominal(x)?,
        C::Quotient(a, b) => nominal(a)? / max_f(QUOTIENT_FLOOR, nominal(b)?),
        C::Other(_) => 0.0,
    })
}

/// Every Texture in a channel tree.
pub fn textures<O>(ch: &Channel<O>) -> Vec<&Channel<O>> {
    let mut out = Vec::new();
    collect_textures(ch, &mut out);
    out
}

fn collect_textures<'a, O>(ch: &'a Channel<O>, out: &mut Vec<&'a Channel<O>>) {
    match ch {
        C::Texture { .. } => out.push(ch),
        C::Product(xs) | C::Sum(xs) => xs.iter().for_each(|x| collect_textures(x, out)),
        C::OneMinus(x) | C::Mono(x, _) => collect_textures(x, out),
        C::Mix(fac, a, b) => {
            collect_textures(fac, out);
            collect_textures(a, out);
            collect_textures(b, out);
        }
        C::Quotient(a, b) => {
            collect_textures(a, out);
            collect_textures(b, out);
        }
        C::Value(_) | C::Other(_) => {}
    }
}

/// value * texture, folded: no texture -> Value; value 1 -> the texture alone.
fn product<O>(value: Const, texture: Option<Channel<O>>) -> Channel<O> {
    match texture {
        None => C::Value(value),
        Some(t) if value == Const::S(1.0) || value == Const::rgb([1.0; 3]) => t,
        Some(t) => C::Product(vec![C::Value(value), t]),
    }
}

/// Product of two channels, folding constants.
pub fn times<O: Clone>(a: &Channel<O>, b: &Channel<O>) -> Result<Channel<O>> {
    let (ca, cb) = (constant(a)?, constant(b)?);
    for c in [&ca, &cb].into_iter().flatten() {
        let items = c.items();
        if py_max(&items)? == 0.0 && py_min(&items)? == 0.0 {
            return Ok(C::Value(c.clone())); // times zero
        }
    }
    if let (Some(x), Some(y)) = (&ca, &cb) {
        return Ok(C::Value(mul(x, y)));
    }
    if let Some(c) = &ca
        && mean(c)? == 1.0
        && !c.is_tuple()
    {
        return Ok(b.clone());
    }
    if let Some(c) = &cb
        && mean(c)? == 1.0
        && !c.is_tuple()
    {
        return Ok(a.clone());
    }
    let mut factors = match a {
        C::Product(f) => f.clone(),
        _ => vec![a.clone()],
    };
    match b {
        C::Product(f) => factors.extend(f.iter().cloned()),
        _ => factors.push(b.clone()),
    }
    Ok(C::Product(factors))
}

pub fn mix<O: Clone>(fac: &Channel<O>, a: &Channel<O>, b: &Channel<O>) -> Result<Channel<O>> {
    let cf = constant(fac)?;
    if let Some(c) = &cf {
        if mean(c)? <= 0.0 {
            return Ok(a.clone());
        }
        if mean(c)? >= 1.0 {
            return Ok(b.clone());
        }
    }
    // b's constant only when a has one (the Python code stopped there)
    let ca = constant(a)?;
    let cb = if ca.is_some() { constant(b)? } else { None };
    if let (Some(x), Some(y)) = (&ca, &cb)
        && x == y
    {
        return Ok(a.clone());
    }
    if let (Some(f), Some(x), Some(y)) = (&cf, &ca, &cb) {
        return Ok(C::Value(lerp(x, y, f)?));
    }
    Ok(C::Mix(Box::new(fac.clone()), Box::new(a.clone()), Box::new(b.clone())))
}

pub fn one_minus<O: Clone>(ch: &Channel<O>) -> Result<Channel<O>> {
    Ok(match constant(ch)? {
        None => C::OneMinus(Box::new(ch.clone())),
        Some(c) => C::Value(sub(1.0, &c)),
    })
}

/// Sum of channels: constants folded, zero terms dropped.
pub fn sum<O: Clone>(terms: &[Channel<O>]) -> Result<Channel<O>> {
    let consts = terms.iter().map(constant).collect::<Result<Vec<_>>>()?;
    if consts.iter().all(Option::is_some) {
        return Ok(C::Value(add(&consts.into_iter().flatten().collect::<Vec<_>>())?));
    }
    let mut kept = Vec::new();
    for (t, c) in terms.iter().zip(&consts) {
        let keep = match c {
            None => true,
            Some(c) => mean(c)? != 0.0,
        };
        if keep {
            kept.push(t.clone());
        }
    }
    Ok(if kept.len() == 1 { kept.pop().unwrap() } else { C::Sum(kept) })
}

pub fn mono<O: Clone>(ch: &Channel<O>, mode: &str) -> Result<Channel<O>> {
    Ok(match constant(ch)? {
        Some(c) => C::Value(reduce(&c, mode)?),
        None => C::Mono(Box::new(ch.clone()), mode.to_string()),
    })
}

pub fn quotient<O: Clone>(a: &Channel<O>, b: &Channel<O>) -> Result<Channel<O>> {
    let (ca, cb) = (constant(a)?, constant(b)?);
    if let (Some(x), Some(y)) = (&ca, &cb) {
        return Ok(C::Value(div(x, y)));
    }
    if let Some(Const::S(y)) = cb {
        return times(a, &C::value(1.0 / max_f(QUOTIENT_FLOOR, y)));
    }
    Ok(C::Quotient(Box::new(a.clone()), Box::new(b.clone())))
}

// ------------------------------------------------------------------ reading properties

/// `label in container` (a dict's keys, a list's items, a str's substrings)
fn contains(container: &Value, label: &str) -> Result<bool> {
    let is_label = |x: &Value| matches!(x, Value::Str(s) if s == label);
    match container {
        Value::Dict(d) => Ok(d.contains(label)),
        Value::List(l) => Ok(l.iter().any(is_label)),
        Value::Str(s) => Ok(s.contains(label)),
        Value::Arr(_) => Ok(false),
        Value::Other(o) if o.items.is_some() => Ok(o.items.as_ref().unwrap().iter().any(is_label)),
        v => Err(Error::Type(format!("argument of type '{}' is not iterable", v.type_name()))),
    }
}

/// `p[key]` of a MaterialValue, with Python's TypeError for a str, a list or a tuple
fn item<'a>(p: &'a Value, key: &str) -> Result<&'a Value> {
    let message = match p {
        Value::Str(_) => "string indices must be integers, not 'str'",
        Value::List(_) => "list indices must be integers or slices, not str",
        Value::Other(o) if o.items.is_some() => "tuple indices must be integers or slices, not str",
        _ => return record::field(p, key),
    };
    Err(Error::Type(message.into()))
}

/// What `resolve` gives for an image (None when it is false: every use tests it first)
pub type Resolve<'r, O> = dyn FnMut(&Value) -> Result<Option<O>> + 'r;

/// A Material record's properties (label -> MaterialValue) as the recipes read them.
struct Props<'a, 'r, O> {
    props: &'a Value,
    resolve: &'a mut Resolve<'r, O>,
}

impl<'a, O> Props<'a, '_, O> {
    fn has(&self, label: &str) -> Result<bool> {
        contains(self.props, label)
    }

    /// `p[key] if p else None` of `p = props.get(label)`
    fn field(&self, label: &str, key: &str) -> Result<Option<&'a Value>> {
        match record::get(self.props, label)? {
            Some(p) if p.truthy() => Ok(Some(item(p, key)?)),
            _ => Ok(None),
        }
    }

    /// A finite number (an int too, not a bool), else `default`
    fn number(&self, label: &str, default: f64) -> Result<f64> {
        Ok(match self.field(label, "value")? {
            Some(Value::Int(i)) => *i as f64,
            Some(Value::Float(x)) if x.is_finite() => *x,
            _ => default,
        })
    }

    /// Three floats: a list of three (each `float()`), a number for all three, else `default`
    fn colour(&self, label: &str, default: [f64; 3]) -> Result<Vec<f64>> {
        Ok(match self.field(label, "value")? {
            Some(Value::List(l)) if l.len() == 3 => l.iter().map(record::float).collect::<Result<Vec<_>>>()?,
            Some(Value::Int(i)) => vec![*i as f64; 3],
            Some(Value::Float(x)) => vec![*x; 3],
            _ => default.to_vec(),
        })
    }

    fn flag(&self, label: &str, default: bool) -> Result<bool> {
        Ok(match self.field(label, "value")? {
            Some(Value::Bool(b)) => *b,
            _ => default,
        })
    }

    fn choice(&self, label: &str, default: Option<&str>) -> Result<Option<String>> {
        Ok(match self.field(label, "value")? {
            Some(Value::Str(s)) => Some(s.clone()),
            _ => default.map(str::to_string),
        })
    }

    /// The first of `labels` the material has, else the first
    fn first(&self, labels: &[&'static str]) -> Result<&'static str> {
        for label in labels {
            if self.has(label)? {
                return Ok(label);
            }
        }
        Ok(labels[0])
    }
}

impl<O> Props<'_, '_, O> {
    fn image(&mut self, label: &str) -> Result<Option<O>> {
        match self.field(label, "image")? {
            Some(path) if path.truthy() => (self.resolve)(path),
            _ => Ok(None),
        }
    }

    fn scalar(&mut self, label: &str, default: f64) -> Result<Channel<O>> {
        let img = self.image(label)?;
        let value = self.number(label, default)?;
        Ok(product(Const::S(value), img.map(|path| C::Texture { path, data: true })))
    }

    fn color(&mut self, label: &str, default: [f64; 3]) -> Result<Channel<O>> {
        let img = self.image(label)?;
        let value = self.colour(label, default)?;
        Ok(product(Const::T(value), img.map(|path| C::Texture { path, data: false })))
    }

    fn tex(&mut self, label: &str, data: bool) -> Result<Option<Channel<O>>> {
        Ok(self.image(label)?.map(|path| C::Texture { path, data }))
    }
}

// ------------------------------------------------------------------ helpers

pub const FAMILY_UBER: &str = "uber";
pub const FAMILY_PBRSKIN: &str = "pbrskin";
pub const FAMILY_HAIR: &str = "hair";
pub const FAMILY_GENERIC: &str = "generic";

/// Blender's default Subsurface Radius (red scatters farthest in skin)
pub const DEFAULT_RADIUS: [f64; 3] = [1.0, 0.2, 0.1];
pub const DEFAULT_SSS_SCALE_M: f64 = 0.005;
pub const MIN_SSS_SCALE_M: f64 = 0.0001;
pub const MAX_SSS_SCALE_M: f64 = 0.02;
/// Plan item 18.2: the version of these recipes, kept on each material (`dbb_recipe`); materials are built at import
/// only, so a scene keeps what it was imported with. 3: emission in Iray's measured units (plan item 19.2).
pub const RECIPE_VERSION: i64 = 3;
/// Daz's reflectivity sliders (0-1) are MDL normal reflectances up to 0.08 (pbr_skin.mdl specularlevel's hard range;
/// Iray Uber's 0.5 is 4 %, the Principled BSDF's 0.5 at IOR 1.5)
pub const REFLECTIVITY_F0: f64 = 0.08;
/// Measured (plan item 18.2, swatches of `accept make-job render`): what Iray layers under a custom-curve
/// specular layer (Uber glossy layer and top coat, PBRSkin dual lobe and top coat) is darker than Blender's layering
/// (which takes off only what the layer reflects towards the viewer) by this share x weight x F90 per pass (1 - share
/// x passes x weight x F90): once for light the base reflects, more for light that goes into a volume and comes
/// back. Uber: the same with reflectivity 0.5 and 1 and roughness 0.3 and 0.6 (0.054-0.055 against multiscatter GGX,
/// 0.045-0.050 against the single-scattering GGX the importer uses); its dual lobe, where the diffuse is the layer
/// and the specular the base, showed none. PBRSkin darkens more: its dual lobe and top coat fitted on its four
/// specular swatches together (Cycles within 8 %).
pub const LAYER_DARKENING: f64 = 0.050;
pub const LAYER_DARKENING_PBRSKIN: f64 = 0.072;
pub const LAYER_DARKENING_PBRSKIN_COAT: f64 = 0.055;
/// Passes of light that comes back out of a volume. Cycles' random walk already takes a subsurface base through the
/// Principled BSDF's specular layer twice (a level 0.5 layer took 4.2 % more off a subsurface base than off a diffuse
/// one; EEVEE treats them alike), so the main specular layer's darkening counts twice (PBRSkin's dual lobe 1.75,
/// fitted), the coat's three times (the occluded PBRSkin swatch, mostly coat). EEVEE shows translucent skin under a
/// specular layer brighter for it (plan item 18.2).
pub const VOLUME_PASSES_SPECULAR: f64 = 2.0;
pub const VOLUME_PASSES_PBRSKIN: f64 = 1.75;
pub const VOLUME_PASSES_COAT: f64 = 3.0;
/// Iray's bump scales with the size of the map's pixels (plan item 18.1: maps of 128 and 512 pixels over the same
/// plate differ 3.35x): the Bump node's distance is the Base Bump value x this many pixel sizes
pub const BUMP_PIXELS: f64 = 2.0;

/// The recipe family of a shader name (`Material.shader`): AttributeError for a true value that is no str, as
/// `(shader or "").strip()` raised.
pub fn family(shader: &Value) -> Result<&'static str> {
    let s = match shader {
        v if !v.truthy() => String::new(),
        Value::Str(s) => text::strip(s).to_lowercase(),
        v => return Err(Error::Attribute(format!("'{}' object has no attribute 'strip'", v.type_name()))),
    };
    Ok(if s == "pbrskin" {
        FAMILY_PBRSKIN
    } else if s.starts_with("iray uber") || s == "uber iray" || s == "iray uber shader" {
        FAMILY_UBER
    } else if s.contains("dual lobe hair") {
        // "Blended Dual Lobe Hair" (Daz's hair cards and strands), "Dual Lobe Hair"
        FAMILY_HAIR
    } else {
        FAMILY_GENERIC
    })
}

/// Daz's root-to-tip curve (basic.mdl get_bias_and_gain: Schlick's bias, then gain built from it).
pub fn bias_and_gain(t: f64, bias: f64, gain: f64) -> f64 {
    let b = |x: f64, k: f64| x / (((1.0 / k) - 2.0) * (1.0 - x) + 1.0);
    let bias = min_f(0.99999, max_f(0.00001, bias));
    let gain = min_f(0.99999, max_f(0.00001, gain));
    let x = b(min_f(1.0, max_f(0.0, t)), bias);
    if x < 0.5 { b(x * 2.0, gain) / 2.0 } else { b(x * 2.0 - 1.0, 1.0 - gain) / 2.0 + 0.5 }
}

/// How far towards the tip colour a hair is on average along its length (0 root, 1 tip); 256 samples.
pub fn root_to_tip_mean(bias: f64, gain: f64, samples: i64) -> Result<f64> {
    if samples == 0 {
        return Err(Error::ZeroDivision("division by zero".into()));
    }
    let n = samples as f64;
    Ok(sum_f((0..samples.max(0)).map(|i| bias_and_gain((i as f64 + 0.5) / n, bias, gain))) / n)
}

/// IOR of a dielectric whose normal reflectance is Iray's 0.08 * reflectivity (0.5 -> 4 %, IOR 1.5).
pub fn ior_from_reflectivity(r: f64) -> Result<f64> {
    ior_from_f0(REFLECTIVITY_F0 * r)
}

/// IOR of a dielectric with normal reflectance f0.
pub fn ior_from_f0(f0: f64) -> Result<f64> {
    let s = num::sqrt(max_f(1e-6, min_f(0.999, f0)))?;
    Ok((1.0 + s) / (1.0 - s))
}

/// (sigma_a, reduced sigma_s) per channel, per cm
pub type Volume = (Vec<f64>, Vec<f64>);

/// The Iray volume under a translucent surface: (sigma_a, reduced sigma_s) per channel, per cm, or None.
///
/// As in Daz's MDL (irayubermaterial.mdl add_uber_volume, pbr_skin.mdl): absorption = -ln(Transmitted Color) /
/// Transmitted Measurement Distance; scattering = SSS Amount (Mono) or SSS Color (Chromatic) / Scattering Measurement
/// Distance for Iray Uber, -ln(SSS Color) / distance for PBRSkin. Distances are read in cm (PBRSkin's MDL scales them
/// from cm; Iray Uber's are read the same way). SSS Direction g enters as the reduced scattering sigma_s (1 - g), so
/// the isotropic formulas below apply. `properties`: a Material record's.
pub fn volume(properties: &Value, family: &str, scattering_on: bool, absorption_on: bool) -> Result<Option<Volume>> {
    let mut none = |_: &Value| -> Result<Option<()>> { Ok(None) };
    volume_of(&Props { props: properties, resolve: &mut none }, family, scattering_on, absorption_on)
}

fn neg_log_over(c: f64, d: f64) -> Result<f64> {
    Ok(-num::log(min_f(1.0, max_f(1e-6, c)))? / d)
}

fn volume_of<O>(p: &Props<'_, '_, O>, fam: &str, scattering_on: bool, absorption_on: bool) -> Result<Option<Volume>> {
    let (mut sa, mut ss) = (vec![0.0; 3], vec![0.0; 3]);
    let dt = p.number("Transmitted Measurement Distance", 0.0)?;
    if absorption_on && dt > 0.0 {
        sa = p.colour("Transmitted Color", [1.0; 3])?.into_iter().map(|c| neg_log_over(c, dt)).collect::<Result<_>>()?;
    }
    let ds = p.number("Scattering Measurement Distance", 0.0)?;
    if scattering_on && ds > 0.0 {
        if fam == FAMILY_PBRSKIN {
            let sc = p.colour("SSS Color", [0.95, 0.45, 0.55])?;
            ss = sc.into_iter().map(|c| neg_log_over(c, ds)).collect::<Result<_>>()?;
        } else {
            let amount = if p.choice("SSS Mode", Some("Mono"))?.as_deref() == Some("Chromatic") {
                p.colour("SSS Color", [0.0; 3])?
            } else {
                vec![p.number("SSS Amount", 0.0)?; 3]
            };
            ss = amount.into_iter().map(|a| max_f(0.0, a) / ds).collect();
        }
        let g = min_f(0.99, max_f(-0.99, p.number("SSS Direction", 0.0)?));
        ss = ss.into_iter().map(|s| s * (1.0 - g)).collect();
    }
    if py_max(&sa)? <= 0.0 && py_max(&ss)? <= 0.0 {
        return Ok(None);
    }
    Ok(Some((sa, ss)))
}

/// Share of the light entering the volume that comes back out through the same surface, per channel.
///
/// The spherical albedo of a semi-infinite medium lit evenly from outside (Kokhanovsky's fit, (1 - s)(1 - 0.139 s) /
/// (1 + 1.17 s) with s = sqrt(sigma_a / (sigma_a + sigma_s'))), counting every return: Iray's surface above the
/// volume is a diffuse transmission lobe, not a dielectric interface. Light enters with a cosine distribution (Iray's
/// diffuse transmission). Against a Monte Carlo random walk with Henyey-Greenstein scattering (plan item 18.2):
/// within 0.6 % for isotropic scattering, 1-5 % low for the PBRSkin swatch's SSS Direction -0.7; the dipole used
/// before was 18-32 % low there (the PBRSkin swatch came out 22 % dark). No absorption: everything that enters leaves
/// again, so 1.
pub fn interior_reflectance(vol: Option<&Volume>) -> Result<Vec<f64>> {
    let Some((sa, ss)) = vol else { return Ok(vec![1.0; 3]) };
    let mut out = Vec::with_capacity(sa.len());
    for (&a, &s) in sa.iter().zip(ss) {
        if a <= 0.0 {
            out.push(1.0);
            continue;
        }
        let s = num::sqrt(a / (a + max_f(0.0, s)))?;
        out.push((1.0 - s) * (1.0 - 0.139 * s) / (1.0 + 1.17 * s));
    }
    Ok(out)
}

/// Principled Subsurface Radius (relative) and Scale (m): the reduced mean free path 1 / (sigma_a + sigma_s').
///
/// `tint`, the Translucency Color's value (with a map, its multiplier: Genesis 3 skins hold the hue there): Iray tints
/// what enters the volume and what leaves it, so a channel it holds back hardly passes through thin parts (ears, the
/// 3 mm slab swatch); Cycles' random walk has no such tint, so the radius of each channel is scaled by it (plan item
/// 18.2). Under even light a thick part keeps its brightness: Cycles takes the albedo from the Base Color whatever
/// the radius.
fn mean_free_path(vol: Option<&Volume>, tint: &[f64]) -> Result<(Vec<f64>, f64)> {
    let Some((sa, ss)) = vol else { return Ok((DEFAULT_RADIUS.to_vec(), DEFAULT_SSS_SCALE_M)) };
    // cm -> m
    let lengths: Vec<f64> =
        sa.iter().zip(ss).map(|(a, s)| if a + s > 0.0 { 0.01 / (a + s) } else { MAX_SSS_SCALE_M }).collect();
    let lengths: Vec<f64> = lengths.iter().zip(tint).map(|(x, t)| x * max_f(0.0, min_f(1.0, *t))).collect();
    let longest = max_f(py_max(&lengths)?, 1e-9);
    let scale = min_f(MAX_SSS_SCALE_M, max_f(MIN_SSS_SCALE_M, longest));
    Ok((lengths.iter().map(|x| max_f(1e-3, min_f(1.0, x / longest))).collect(), scale))
}

/// Iray Uber's diffuse reflection over its translucency: (weight w_d, tint), per pixel.
///
/// irayubermaterial.mdl diffuse_base: w_d = 1 - tw ("Scatter Only", PBRSkin); with "Scatter & Transmit" the base
/// colour is normalised to its largest channel (color_layer_color with white) and w_d is the average of (1 - tw) x
/// Base Color, with "... Intensity" its largest channel (made grey, then averaged).
fn diffuse_lobe<O: Clone>(
    base: &Channel<O>,
    tw: &Channel<O>,
    base_effect: Option<&str>,
) -> Result<(Channel<O>, Channel<O>)> {
    let keep = one_minus(tw)?;
    if !matches!(base_effect, Some("Scatter & Transmit" | "Scatter & Transmit Intensity")) {
        return Ok((keep, base.clone()));
    }
    let peak = mono(base, "max")?;
    let tint = quotient(base, &peak)?;
    let mode = if base_effect == Some("Scatter & Transmit Intensity") { "max" } else { "average" };
    Ok((times(&keep, &mono(base, mode)?)?, tint))
}

/// Base Color of a translucent surface over a volume, as the brightness Iray shows.
///
/// Iray's surface is diffuse reflection (weight w_d, tint) over diffuse transmission tinted by the Translucency Color
/// T (weight 1 - w_d). Light transmitted into the volume comes back with the interior reflectance K; at the surface it
/// leaves with 1 - w_d (tinted T again) or is reflected back in by the diffuse lobe (w_d x tint) and returns with K
/// once more, so the surface shows R + (1 - w_d)^2 T^2 K / (1 - R K), R = w_d x tint (checked against Iray with a
/// Monte Carlo K: within 1 % on the PBRSkin swatch, plan item 18.2). `dark`: what the layers over it leave
/// (LAYER_DARKENING), (of the reflected part, of the volume's).
fn skin_base<O: Clone>(
    base: &Channel<O>,
    tw: &Channel<O>,
    tcol: &Channel<O>,
    vol: Option<&Volume>,
    base_effect: Option<&str>,
    dark: (&Channel<O>, &Channel<O>),
) -> Result<Channel<O>> {
    let (surface_dark, volume_dark) = dark;
    let k = C::Value(Const::T(interior_reflectance(vol)?));
    let (wd, tint) = diffuse_lobe(base, tw, base_effect)?;
    let reflected = times(&wd, &tint)?;
    let through = one_minus(&wd)?;
    let back = quotient(&k, &one_minus(&times(&reflected, &k)?)?)?;
    let volume_part = times(&times(&times(&through, &through)?, &times(tcol, tcol)?)?, &back)?;
    sum(&[times(&reflected, surface_dark)?, times(&volume_part, volume_dark)?])
}

/// The UV set and its tiling (`recipe()["uv"]`)
#[derive(Clone, Debug, PartialEq)]
pub struct Uv {
    pub set: Option<String>,
    pub tiles: (f64, f64),
    pub offset: (f64, f64),
}

fn uv<O>(p: &Props<'_, '_, O>) -> Result<Uv> {
    let set = p.choice("UV Set", None)?;
    let or_one = |x: f64| if x != 0.0 { x } else { 1.0 };
    let tiles = (or_one(p.number("Horizontal Tiles", 1.0)?), or_one(p.number("Vertical Tiles", 1.0)?));
    let offset = (p.number("Horizontal Offset", 0.0)?, p.number("Vertical Offset", 0.0)?);
    Ok(Uv { set, tiles, offset })
}

/// A normal map: its image and strength, and (PBRSkin) the detail normal map blended over it (image, strength).
/// Without a normal map the detail map is the normal map.
#[derive(Clone, Debug, PartialEq)]
pub struct Normal<O> {
    pub image: O,
    pub strength: f64,
    pub detail: Option<(O, f64)>,
}

/// A bump map: strength 1, `pixels` the Bump node's distance in pixel sizes of the map on the surface
#[derive(Clone, Debug, PartialEq)]
pub struct Bump<O> {
    pub image: O,
    pub strength: f64,
    pub pixels: f64,
}

/// A material's normal and bump maps
type Maps<O> = (Option<Normal<O>>, Option<Bump<O>>);

/// The normal map, the bump map and (PBRSkin, `detail_on`) the detail normal map.
///
/// Bump "pixels": the Bump node's distance in pixel sizes of the map on the surface (BUMP_PIXELS x Base Bump; the
/// importer measures the pixel size). PBRSkin's Detail Normal Map (pbr_detail_normal) is blended over the normal map
/// with Detail Weight; Genesis 9 skins have only it (their Normal Map has no image).
fn normal_and_bump<O>(
    p: &mut Props<'_, '_, O>,
    bump_on: bool,
    detail_on: bool,
) -> Result<Maps<O>> {
    let mut normal = None;
    if let Some(image) = p.image("Normal Map")? {
        normal = Some(Normal { image, strength: p.number("Normal Map", 1.0)?, detail: None });
    }
    if detail_on && p.flag("Detail Enable", false)? {
        let img = p.image("Detail Normal Map")?;
        let strength = p.number("Detail Weight", 0.0)? * p.number("Detail Normal Map", 1.0)?;
        if let Some(image) = img
            && strength > 0.0
        {
            normal = Some(match normal {
                None => Normal { image, strength, detail: None },
                Some(n) => Normal { detail: Some((image, strength)), ..n },
            });
        }
    }
    let mut bump = None;
    if bump_on {
        let img = match p.image("Base Bump")? {
            Some(img) => Some(img),
            None => p.image("Bump Strength")?,
        };
        if let Some(image) = img {
            let value = p.number(p.first(&["Base Bump", "Bump Strength"])?, 1.0)?;
            bump = Some(Bump { image, strength: 1.0, pixels: max_f(0.0, value) * BUMP_PIXELS });
        }
    }
    Ok((normal, bump))
}

/// (colour, strength, per_area) of Iray Uber's emission (plan item 19.2, spec/FORMAT.md "Lights and environment"):
/// Luminance in its units as Blender emission strength ([`lights`], measured), the colour tinted by Emission
/// Temperature (a black body, luminance 1, as Iray tints it); per_area: lm and W, to be divided by the surface's area
/// (m^2). None when it does not emit.
fn emission<O: Clone>(
    p: &Props<'_, '_, O>,
    col: Channel<O>,
    warnings: &mut Vec<String>,
) -> Result<Option<(Channel<O>, f64, bool)>> {
    if let Some(c) = constant(&col)? {
        let m = match &c {
            Const::T(v) => py_max(v)?,
            Const::S(x) => *x,
        };
        if m <= 0.0 {
            return Ok(None);
        }
    }
    let units = p.choice("Luminance Units", Some("cd/m^2"))?.unwrap_or_default();
    let lum = p.number("Luminance", 1500.0)?;
    // Daz's labels carry their units (a package keys properties by label)
    let efficacy = p.number(p.first(&["Luminous Efficacy (lm/W)", "Luminous Efficacy"])?, 15.0)?;
    let (mut strength, mut per_area) = lights::emission_strength(Some(units.as_str()), Float(lum), Float(efficacy));
    if strength.is_none() {
        warnings.push(format!("emission in {units} converted as cd/m^2"));
        (strength, per_area) = lights::emission_strength(Some("cd/m^2"), Float(lum), Float(15.0));
    }
    let strength = strength.map_or(0.0, num::Num::f);
    let kelvin = p.number(p.first(&["Emission Temperature (K)", "Emission Temperature"])?, 6500.0)?;
    let col = if kelvin > 0.0 { times(&col, &C::Value(Const::rgb(lights::temperature_rgb(kelvin)?)))? } else { col };
    Ok(Some((col, strength, per_area)))
}

// ------------------------------------------------------------------ recipes

/// A specular layer over the base Principled BSDF (`recipe()["specular"]`): mixed over it by `weight`, its Specular
/// IOR Level `level`; `second`: a dual lobe's other lobe
#[derive(Clone, Debug, PartialEq)]
pub struct Specular<O> {
    pub weight: Channel<O>,
    pub level: Channel<O>,
    pub second: Option<Lobe<O>>,
}

/// A dual lobe's second lobe: its roughness and its share of the layer
#[derive(Clone, Debug, PartialEq)]
pub struct Lobe<O> {
    pub roughness: Channel<O>,
    pub share: Channel<O>,
}

/// The layers of a hair card (`recipe()["hair"]`, surface "hair_card")
#[derive(Clone, Debug, PartialEq)]
pub struct Hair<O> {
    pub highlight_weight: Channel<O>,
    pub highlight_color: Channel<O>,
    pub highlight_roughness: Channel<O>,
    pub glossy_weight: Channel<O>,
    pub glossy_color: Channel<O>,
    pub glossy_roughness: Channel<O>,
    pub base_color: Channel<O>,
}

/// Principled BSDF input name -> channel, in the order they were first set (a dict's)
#[derive(Clone, Debug)]
pub struct Inputs<O>(pub Vec<(&'static str, Channel<O>)>);

impl<O> Inputs<O> {
    pub fn get(&self, name: &str) -> Option<&Channel<O>> {
        self.0.iter().find(|(k, _)| *k == name).map(|(_, v)| v)
    }

    fn set(&mut self, name: &'static str, ch: Channel<O>) {
        match self.0.iter_mut().find(|(k, _)| *k == name) {
            Some(e) => e.1 = ch,
            None => self.0.push((name, ch)),
        }
    }
}

/// The Principled recipe of a Material record (what `recipe()` gave as a dict, its keys in this order;
/// `emission_per_area` only when true)
#[derive(Clone, Debug)]
pub struct Recipe<O> {
    pub family: &'static str,
    pub surface: &'static str,
    pub inputs: Inputs<O>,
    pub specular: Option<Specular<O>>,
    pub normal: Option<Normal<O>>,
    pub bump: Option<Bump<O>>,
    pub uv: Uv,
    /// a thin wall's refraction: (weight, tint)
    pub thin_glass: Option<(Channel<O>, Channel<O>)>,
    pub thin_walled: bool,
    pub hair: Option<Hair<O>>,
    pub warnings: Vec<String>,
    pub transparent: bool,
    /// the importer divides the emission strength by the surface's area
    pub emission_per_area: bool,
}

impl<O> Recipe<O> {
    fn new() -> Recipe<O> {
        Recipe {
            family: FAMILY_GENERIC,
            surface: "opaque",
            inputs: Inputs(Vec::new()),
            specular: None,
            normal: None,
            bump: None,
            uv: Uv { set: None, tiles: (1.0, 1.0), offset: (0.0, 0.0) },
            thin_glass: None,
            thin_walled: false,
            hair: None,
            warnings: Vec::new(),
            transparent: false,
            emission_per_area: false,
        }
    }
}

fn is_metal<O>(metal: &Channel<O>) -> Result<bool> {
    Ok(match constant(metal)? {
        Some(c) => mean(&c)? >= 1.0,
        None => false,
    })
}

/// 1 - share x passes x weight x F90: what a specular layer leaves of the light its base reflects.
fn darkening<O: Clone>(weight: &Channel<O>, f90: &Channel<O>, share: f64, passes: f64) -> Result<Channel<O>> {
    one_minus(&times(&C::value(share * passes), &times(weight, f90)?)?)
}

/// A custom-curve specular layer (MDL custom_curve_layer: weight x (F0 + (F90 - F0) x Schlick) over its base).
///
/// Blender's Principled BSDF reflects with F90 = 1 whatever its specular level, so the layer is a second Principled
/// BSDF (the same inputs, Specular IOR Level `level` = F0 / F90 / REFLECTIVITY_F0) mixed over the base Principled (no
/// specular) by weight x F90: weight x F90 x (F0 / F90 + (1 - F0 / F90) x Fresnel) is the MDL curve. Its layering
/// (the base gets what the layer does not reflect, per microfacet Fresnel and roughness) is Iray's for light leaving
/// towards the viewer; LAYER_DARKENING adds the rest. A layer of weight x F90 = 1 needs no second BSDF. `f90` is a
/// channel (PBRSkin's specular occlusion follows a map). `second`: (roughness, share) of a dual lobe's other lobe, a
/// third Principled BSDF mixed into the layer by its share (the lobes keep their own roughness and energy).
#[allow(clippy::too_many_arguments)]
fn specular_layer<O: Clone>(
    r: &mut Recipe<O>,
    weight: &Channel<O>,
    level: &Channel<O>,
    f90: &Channel<O>,
    roughness: &Channel<O>,
    tint: &Channel<O>,
    second: Option<(Channel<O>, Channel<O>)>,
) -> Result<()> {
    let fac = times(weight, f90)?;
    r.inputs.set("Roughness", roughness.clone());
    r.inputs.set("Specular Tint", tint.clone());
    let c = constant(&fac)?;
    let mut second = second;
    if let Some((_, share)) = &second
        && let Some(cs) = constant(share)?
        && mean(&cs)? <= 0.0
    {
        second = None;
    }
    if let Some((rough2, share)) = &second
        && let Some(cs) = constant(share)?
        && mean(&cs)? >= 1.0
    {
        r.inputs.set("Roughness", rough2.clone());
        second = None;
    }
    let lobe2 = second.map(|(roughness, share)| Lobe { roughness, share });
    if let Some(cv) = &c
        && mean(cv)? >= 1.0
    {
        r.inputs.set("Specular IOR Level", level.clone());
        r.specular = lobe2.map(|l| Specular { weight: C::value(1.0), level: level.clone(), second: Some(l) });
        return Ok(());
    }
    r.inputs.set("Specular IOR Level", C::value(0.0));
    let zero = match &c {
        Some(cv) => mean(cv)? <= 0.0,
        None => false,
    };
    r.specular = if zero { None } else { Some(Specular { weight: fac, level: level.clone(), second: lobe2 }) };
    Ok(())
}

/// A glossy roughness as Blender's (whose alpha is roughness squared): Iray Uber with Roughness Squared off takes the
/// value as alpha. Maps are kept as they are.
fn roughness<O: Clone>(p: &mut Props<'_, '_, O>, label: &str, default: f64) -> Result<Channel<O>> {
    let ch = p.scalar(label, default)?;
    if p.flag("Roughness Squared", true)? {
        return Ok(ch);
    }
    Ok(match constant(&ch)? {
        Some(Const::S(c)) => C::value(num::sqrt(max_f(0.0, c))?),
        _ => ch,
    })
}

fn uber<O: Clone>(p: &mut Props<'_, '_, O>, r: &mut Recipe<O>) -> Result<()> {
    let mixing = p.choice("Base Mixing", Some("PBR Metallicity/Roughness"))?.unwrap_or_default();
    let thin = p.flag("Thin Walled", true)?;
    r.thin_walled = thin;

    let mut base = p.color(p.first(&["Base Color", "Diffuse Color"])?, [0.8; 3])?;
    if mixing == "Weighted" {
        base = times(&base, &p.scalar("Diffuse Weight", 1.0)?)?;
    }
    let metal = if mixing == "PBR Metallicity/Roughness" {
        p.scalar(p.first(&["Metallicity", "Metallic Weight"])?, 0.0)?
    } else {
        C::value(0.0)
    };
    r.inputs.set("Base Color", base.clone());
    r.inputs.set("Metallic", metal.clone());
    r.inputs.set("IOR", C::value(1.5));
    let (mut surface_dark, mut volume_dark) = (C::value(1.0), C::value(1.0));

    // glossy layer (irayubermaterial.mdl: add_top_coat in tcw_custom_curve mode, normal reflectivity 0.08 x Glossy
    // Reflectivity, grazing 1, over the diffuse and dual lobe)
    let mut glossy = None;
    if mixing == "PBR Specular/Glossiness" {
        let spec_rgb = p.colour("Glossy Specular", [0.04; 3])?;
        let peak = py_max(&spec_rgb)?;
        let rough = C::OneMinus(Box::new(p.scalar("Glossiness", 0.0)?));
        let level = product(Const::S(min_f(1.0, peak / REFLECTIVITY_F0)), p.tex("Glossy Specular", true)?);
        let tint =
            if peak > 1e-6 { Const::T(spec_rgb.iter().map(|x| x / peak).collect()) } else { Const::rgb([1.0; 3]) };
        r.inputs.set("Roughness", rough);
        r.inputs.set("Specular IOR Level", level);
        r.inputs.set("Specular Tint", C::Value(tint));
    } else {
        let weight = p.scalar(if mixing == "Weighted" { "Glossy Weight" } else { "Glossy Layered Weight" }, 0.0)?;
        let reflectivity = p.scalar("Glossy Reflectivity", 0.5)?;
        let rough = roughness(p, "Glossy Roughness", 0.5)?;
        glossy = Some((weight, reflectivity, rough, p.color("Glossy Color", [1.0; 3])?));
    }

    // dual lobe specular (Genesis 3/8 skins): MDL custom_curve_layer with the diffuse as layer and the two lobes as
    // base, F0 0.08 x reflectivity x weight and F90 weight. The ratio is lobe 2's share: the uber-dual-lobe swatch
    // (lobe 1 roughness 0.2, lobe 2 0.6, ratio 0.25) reflects at normal incidence and at grazing angles as a mostly
    // smooth layer (Daz's mapping of the properties onto add_dual_lobe_specular's lobes is not in its MDL). Each lobe
    // is a Principled BSDF with its own roughness. It replaces the glossy layer when stronger.
    let dls_w = p.scalar("Dual Lobe Specular Weight", 0.0)?;
    let mut dual = None;
    if nominal(&dls_w)? > 0.0 {
        let reflectivity = p.scalar("Dual Lobe Specular Reflectivity", 0.5)?;
        let rough1 = roughness(p, "Specular Lobe 1 Roughness", 0.5)?;
        let rough2 = roughness(p, "Specular Lobe 2 Roughness", 0.5)?;
        let ratio = p.scalar("Dual Lobe Specular Ratio", 0.0)?;
        dual = Some((dls_w, reflectivity, rough1, C::rgb([1.0; 3]), (rough2, ratio)));
    }
    let dual_wins = match (&glossy, &dual) {
        (Some(g), Some(d)) => Some(nominal(&times(&d.0, &d.1)?)? >= nominal(&times(&g.0, &g.1)?)?),
        _ => None,
    };
    match dual_wins {
        Some(true) => glossy = None,
        Some(false) => dual = None,
        None => {}
    }
    if let Some((weight, level, rough, tint)) = &glossy {
        specular_layer(r, weight, level, &C::value(1.0), rough, tint, None)?;
        surface_dark = darkening(weight, &C::value(1.0), LAYER_DARKENING, 1.0)?;
        volume_dark = darkening(weight, &C::value(1.0), LAYER_DARKENING, VOLUME_PASSES_SPECULAR)?;
    } else if let Some((weight, level, rough, tint, second)) = dual {
        specular_layer(r, &weight, &level, &C::value(1.0), &rough, &tint, Some(second))?; // no darkening measured
    }

    // top coat (add_top_coat: "Reflectivity" is a custom curve 0.08 x Reflectivity to 1, "Custom Curve" from Top
    // Coat Curve 0 to Top Coat Curve 90, "Fresnel" a Fresnel layer, "Weighted" without a curve, taken as IOR 1.5):
    // Blender's coat reflects with F90 = Coat Weight, as the MDL layers do with F90 1
    let tcw = p.scalar("Top Coat Weight", 0.0)?;
    if nominal(&tcw)? > 0.0 {
        let mode = p.choice("Top Coat Layering Mode", Some("Reflectivity"))?.unwrap_or_default();
        let mut coat_f90 = 1.0;
        let coat_ior = match mode.as_str() {
            "Fresnel" => p.number("Top Coat IOR", 1.5)?,
            "Reflectivity" => ior_from_reflectivity(p.number("Reflectivity", 0.5)?)?,
            "Custom Curve" => {
                coat_f90 = min_f(1.0, max_f(1e-3, p.number("Top Coat Curve 90", 1.0)?));
                ior_from_f0(p.number("Top Coat Curve 0", 0.04)? / coat_f90)?
            }
            _ => 1.5,
        };
        let coat_rough = if mixing == "PBR Specular/Glossiness" {
            C::OneMinus(Box::new(p.scalar("Top Coat Glossiness", 0.0)?))
        } else {
            roughness(p, "Top Coat Roughness", 0.0)?
        };
        let coat_w = times(&tcw, &C::value(coat_f90))?;
        let coat_tint = p.color("Top Coat Color", [1.0; 3])?;
        r.inputs.set("Coat Weight", coat_w.clone());
        r.inputs.set("Coat Roughness", coat_rough);
        r.inputs.set("Coat IOR", C::value(coat_ior));
        r.inputs.set("Coat Tint", coat_tint);
        surface_dark = times(&surface_dark, &darkening(&coat_w, &C::value(1.0), LAYER_DARKENING, 1.0)?)?;
        volume_dark =
            times(&volume_dark, &darkening(&coat_w, &C::value(1.0), LAYER_DARKENING, VOLUME_PASSES_COAT)?)?;
    }

    // translucency
    let tw = p.scalar("Translucency Weight", 0.0)?;
    let plain = is_metal(&metal)?; // metal: no diffuse base to darken
    if nominal(&tw)? > 0.0 {
        let tcol = p.color("Translucency Color", [1.0; 3])?;
        r.inputs.set("Subsurface Weight", tw.clone());
        if thin {
            // a thin wall: light from behind passes once, tinted by the Translucency Color
            r.inputs.set("Base Color", times(&mix(&tw, &base, &tcol)?, &surface_dark)?);
            r.inputs.set("Thin Wall", C::value(1.0));
            r.surface = "thin_translucent";
        } else {
            let vol = volume_of(p, FAMILY_UBER, true, true)?;
            let effect = p.choice("Base Color Effect", Some("Scatter Only"))?;
            let skin = skin_base(&base, &tw, &tcol, vol.as_ref(), effect.as_deref(), (&surface_dark, &volume_dark))?;
            r.inputs.set("Base Color", skin);
            let (radius, scale) = mean_free_path(vol.as_ref(), &p.colour("Translucency Color", [1.0; 3])?)?;
            r.inputs.set("Subsurface Radius", C::Value(Const::T(radius)));
            r.inputs.set("Subsurface Scale", C::value(scale));
            r.surface = "skin";
        }
    } else if !plain {
        r.inputs.set("Base Color", times(&base, &surface_dark)?);
    }

    // refraction
    let rw = p.scalar("Refraction Weight", 0.0)?;
    if nominal(&rw)? > 0.0 {
        let mut tint_t = p.color("Refraction Color", [1.0; 3])?;
        if p.number("Transmitted Measurement Distance", 0.0)? > 0.0 && !thin {
            tint_t = times(&tint_t, &p.color("Transmitted Color", [1.0; 3])?)?;
        }
        if thin {
            r.surface = "thin_glass";
            r.thin_glass = Some((rw, tint_t));
        } else {
            r.surface = "glass";
            r.inputs.set("Transmission Weight", rw.clone());
            r.inputs.set("IOR", C::value(p.number("Refraction Index", 1.5)?));
            r.inputs.set("Metallic", C::value(0.0));
            let base = r.inputs.get("Base Color").cloned().ok_or_else(|| Error::Key("Base Color".into()))?;
            r.inputs.set("Base Color", mix(&rw, &base, &tint_t)?);
        }
    }

    cutout(p, r, &["Cutout Opacity"])?;
    let col = p.color("Emission Color", [0.0; 3])?;
    if let Some((em, strength, per_area)) = emission(p, col, &mut r.warnings)? {
        r.inputs.set("Emission Color", em);
        r.inputs.set("Emission Strength", C::value(strength));
        if per_area {
            r.emission_per_area = true; // the importer divides the strength by the surface's area
        }
    }
    (r.normal, r.bump) = normal_and_bump(p, true, false)?;
    r.uv = uv(p)?;
    Ok(())
}

/// PBRSkin's "<name> Enable" switches (on unless the material says off)
fn on<O>(p: &Props<'_, '_, O>, name: &str) -> Result<bool> {
    p.flag(&format!("{name} Enable"), true)
}

fn pbrskin<O: Clone>(p: &mut Props<'_, '_, O>, r: &mut Recipe<O>) -> Result<()> {
    let mut base = if on(p, "Diffuse")? { p.color("Base Color", [0.8; 3])? } else { C::rgb([0.0; 3]) };
    if on(p, "Makeup")? && p.has("Makeup Weight")? {
        let mw = p.scalar("Makeup Weight", 0.0)?;
        if nominal(&mw)? > 0.0 {
            base = mix(&mw, &base, &p.color("Makeup Base Color", [1.0; 3])?)?;
        }
    }
    let metal = if p.flag("Metallicity Enable", false)? { p.scalar("Metallicity", 0.0)? } else { C::value(0.0) };
    r.inputs.set("Base Color", base.clone());
    r.inputs.set("Metallic", metal.clone());
    r.inputs.set("IOR", C::value(1.5));
    r.inputs.set("Specular IOR Level", C::value(0.0));
    r.inputs.set("Roughness", C::value(0.5));
    r.inputs.set("Specular Tint", C::rgb([1.0; 3]));
    let (mut surface_dark, mut volume_dark) = (C::value(1.0), C::value(1.0));

    // dual lobe specular (pbr_skin.mdl): custom_curve_layer over the diffuse, normal reflectivity Specular Occusion
    // Facing x 0.08 x Dual Lobe Specular Reflectivity, grazing Specular Occlusion Grazing, each blended from 1 by the
    // Ambient Occlusion Weight (with its map, Genesis 9's "_SO" maps; the property does nothing without a map, and
    // the PBRSkin swatch, without one, is fully occluded) when Specular Occlusion Enable is on (PBRSkin.dsf: off by
    // default, facing 0.6, grazing 0.1); the second lobe (roughness x Specular Lobe 2 Roughness Mult) has the ratio's
    // share (Roughness2 Weight, PBRSkin.dsf); Detail scales the roughness
    if on(p, "Dual Lobe Specular")? {
        let lobe1 = p.scalar("Specular Lobe 1 Roughness", 0.5)?;
        let mut r1 = times(&lobe1, &p.scalar("Dual Lobe Specular Roughness Mult", 1.0)?)?;
        if p.flag("Detail Enable", false)? && p.has("Detail Specular Roughness Mult")? {
            let dw = p.scalar("Detail Weight", 1.0)?;
            let dm = p.scalar("Detail Specular Roughness Mult", 1.0)?;
            r1 = times(&r1, &mix(&dw, &C::value(1.0), &dm)?)?;
        }
        let r2 = times(&r1, &p.scalar("Specular Lobe 2 Roughness Mult", 1.0)?)?;
        let (mut facing, mut grazing) = (C::value(1.0), C::value(1.0));
        if p.flag("Specular Occlusion Enable", false)? {
            let ow = if p.image("Ambient Occlusion Weight")?.is_some() {
                p.scalar("Ambient Occlusion Weight", 1.0)?
            } else {
                C::value(1.0)
            };
            facing = mix(&ow, &C::value(1.0), &C::value(max_f(0.0, p.number("Specular Occusion Facing", 0.6)?)))?;
            grazing = mix(&ow, &C::value(1.0), &C::value(max_f(1e-3, p.number("Specular Occlusion Grazing", 0.1)?)))?;
        }
        let weight = p.scalar("Dual Lobe Specular Weight", 0.0)?;
        let level = times(&p.scalar("Dual Lobe Specular Reflectivity", 0.5)?, &quotient(&facing, &grazing)?)?;
        let ratio = p.scalar("Dual Lobe Specular Ratio", 0.0)?;
        specular_layer(r, &weight, &level, &grazing, &r1, &C::rgb([1.0; 3]), Some((r2, ratio)))?;
        surface_dark = darkening(&weight, &grazing, LAYER_DARKENING_PBRSKIN, 1.0)?;
        volume_dark = darkening(&weight, &grazing, LAYER_DARKENING_PBRSKIN, VOLUME_PASSES_PBRSKIN)?;
    }

    if on(p, "Top Coat")? {
        let tcw = p.scalar("Top Coat Weight", 0.0)?;
        if nominal(&tcw)? > 0.0 {
            let coat_rough = p.scalar("Top Coat Roughness", 0.0)?;
            let coat_ior = ior_from_reflectivity(p.number("Top Coat Reflectivity", 0.5)?)?;
            let coat_tint = p.color("Top Coat Color", [1.0; 3])?;
            r.inputs.set("Coat Weight", tcw.clone());
            r.inputs.set("Coat Roughness", coat_rough);
            r.inputs.set("Coat IOR", C::value(coat_ior));
            r.inputs.set("Coat Tint", coat_tint);
            let one = C::value(1.0);
            surface_dark = times(&surface_dark, &darkening(&tcw, &one, LAYER_DARKENING_PBRSKIN_COAT, 1.0)?)?;
            volume_dark =
                times(&volume_dark, &darkening(&tcw, &one, LAYER_DARKENING_PBRSKIN_COAT, VOLUME_PASSES_COAT)?)?;
        }
    }

    let plain = is_metal(&metal)?;
    if on(p, "Translucency")? {
        let mut tw = p.scalar("Translucency Weight", 0.0)?;
        if p.flag("Translucency Weight Inverted", false)? {
            tw = one_minus(&tw)?; // pbr_skin.mdl: the weight is then the diffuse share
        }
        if nominal(&tw)? > 0.0 {
            let scattering_on = p.flag("SSS Enable", true)?;
            let absorption_on = p.flag("Transmission Enable", true)?;
            let vol = volume_of(p, FAMILY_PBRSKIN, scattering_on, absorption_on)?;
            let tcol = p.color("Translucency Color", [1.0; 3])?;
            let skin = skin_base(&base, &tw, &tcol, vol.as_ref(), None, (&surface_dark, &volume_dark))?;
            r.inputs.set("Base Color", skin);
            r.inputs.set("Subsurface Weight", tw.clone());
            let (radius, scale) = mean_free_path(vol.as_ref(), &p.colour("Translucency Color", [1.0; 3])?)?;
            r.inputs.set("Subsurface Radius", C::Value(Const::T(radius)));
            r.inputs.set("Subsurface Scale", C::value(scale));
            r.surface = "skin";
        }
    }
    if r.surface != "skin" && !plain {
        r.inputs.set("Base Color", times(&base, &surface_dark)?);
    }

    cutout(p, r, &["Cutout Opacity"])?;
    let bump_on = on(p, "Bump")?;
    (r.normal, r.bump) = normal_and_bump(p, bump_on, true)?;
    r.uv = uv(p)?;
    Ok(())
}

/// A colour from the root to the tip (`f` the mean along the hair), else the single colour
fn blend<O: Clone>(
    p: &mut Props<'_, '_, O>,
    f: &Channel<O>,
    (root, tip, single): (&str, &str, &str),
    default: [f64; 3],
) -> Result<Channel<O>> {
    if p.has(root)? || p.has(tip)? {
        let a = p.color(root, default)?;
        let b = p.color(tip, default)?;
        return mix(f, &a, &b);
    }
    p.color(single, default)
}

/// Blended Dual Lobe Hair (plan item 8.2): a highlight glossy lobe over a hair glossy lobe, both tinted, over a base.
///
/// As in Daz's dual_lobe_hair.mdl: weighted_layer(Highlight Weight, glossy tinted by the highlight colour, highlight
/// roughness) over weighted_layer(Glossy Layer Weight, glossy tinted by the hair colour, base roughness) over the
/// base. The colour is the hair's, not a diffuse one, so a Principled BSDF (white dielectric specular over a diffuse
/// base) shows dark hair far too bright: the importer builds the layers as nodes (surface "hair_card").
/// Approximations: the blended shader varies each colour from root to tip along the fibre (bias and gain); a card's
/// fibre direction is not known here, so each colour is its average along the hair ([`root_to_tip_mean`]). The base
/// is taken as the transmission colours, half diffuse reflection and half diffuse transmission (thin cards).
/// Highlight separation and anisotropy are left out (they move the highlights, not the brightness).
fn hair<O: Clone>(p: &mut Props<'_, '_, O>, r: &mut Recipe<O>) -> Result<()> {
    let bias = p.number("Root To Tip Bias", 0.5)?;
    let gain = p.number("Root to Tip Gain", 0.5)?;
    let f = C::value(root_to_tip_mean(bias, gain, 256)?);
    let hair_color = blend(p, &f, ("Hair Root Color", "Hair Tip Color", "Hair Color"), [0.5, 0.25, 0.1])?;
    r.surface = "hair_card";
    let highlight_weight = p.scalar("Highlight Weight", 0.11)?;
    let highlight_color = blend(p, &f, ("Hair Root Highlight", "Hair Tip Highlight", "Hair Highlight"), [1.0; 3])?;
    // Iray uses the value as is with Roughness Squared off; Blender squares its roughness
    let highlight_roughness = roughness(p, "Highlight Roughness", 0.1)?;
    let glossy_weight = p.scalar(p.first(&["Glossy Layer Weight", "Hair Weight"])?, 1.0)?;
    let glossy_roughness = roughness(p, "Base Roughness", 0.2)?;
    let base_color = blend(p, &f, ("Root Transmission Color", "Tip Transmission Color", "Viewport Color"), [0.5; 3])?;
    r.hair = Some(Hair {
        highlight_weight,
        highlight_color,
        highlight_roughness,
        glossy_weight,
        glossy_color: hair_color.clone(),
        glossy_roughness,
        base_color,
    });
    r.inputs.set("Base Color", hair_color); // what a viewport or a Principled fallback shows
    r.thin_walled = true;
    cutout(p, r, &["Cutout Opacity"])?;
    (r.normal, r.bump) = normal_and_bump(p, true, false)?;
    r.uv = uv(p)?;
    Ok(())
}

/// Other shaders (Daz Studio Default, AoA, ...): the common channels by label, as before plan item 5.
fn generic<O: Clone>(p: &mut Props<'_, '_, O>, r: &mut Recipe<O>) -> Result<()> {
    let base = p.color(p.first(&["Base Color", "Diffuse Color"])?, [0.8; 3])?;
    r.inputs.set("Base Color", base);
    if p.has("Glossy Roughness")? || p.has("Specular Lobe 1 Roughness")? {
        let rough = p.scalar(p.first(&["Glossy Roughness", "Specular Lobe 1 Roughness"])?, 0.5)?;
        r.inputs.set("Roughness", rough);
    } else if p.has("Glossiness")? {
        r.inputs.set("Roughness", C::OneMinus(Box::new(p.scalar("Glossiness", 0.5)?)));
    }
    if p.has("Metallic Weight")? || p.has("Metallicity")? {
        let metal = p.scalar(p.first(&["Metallicity", "Metallic Weight"])?, 0.0)?;
        r.inputs.set("Metallic", metal);
    }
    cutout(p, r, &["Cutout Opacity", "Opacity Strength"])?;
    (r.normal, r.bump) = normal_and_bump(p, true, false)?;
    r.uv = uv(p)?;
    Ok(())
}

fn cutout<O: Clone>(p: &mut Props<'_, '_, O>, r: &mut Recipe<O>, labels: &[&'static str]) -> Result<()> {
    let label = p.first(labels)?;
    let alpha = p.scalar(label, 1.0)?;
    if let Some(c) = constant(&alpha)?
        && mean(&c)? >= 1.0
    {
        return Ok(());
    }
    r.inputs.set("Alpha", alpha);
    if r.surface == "opaque" {
        r.surface = "cutout";
    }
    r.transparent = true;
    Ok(())
}

/// The Principled recipe of a package Material record. `resolve` maps MaterialValue.image (when it is true) to what
/// a texture's image is, None for a false one (`recipe(material, resolve)`; Python's default was `path -> path`).
pub fn recipe<O: Clone>(material: &Value, resolve: &mut Resolve<'_, O>) -> Result<Recipe<O>> {
    let empty = Value::Dict(Dict::new());
    let props = record::get(material, "properties")?.unwrap_or(&empty);
    let mut p = Props { props, resolve };
    let mut r = Recipe::new();
    r.family = family(record::get(material, "shader")?.unwrap_or(&Value::Null))?;
    match r.family {
        FAMILY_UBER => uber(&mut p, &mut r)?,
        FAMILY_PBRSKIN => pbrskin(&mut p, &mut r)?,
        FAMILY_HAIR => hair(&mut p, &mut r)?,
        _ => generic(&mut p, &mut r)?,
    }
    if matches!(r.surface, "thin_glass" | "glass")
        && let Some(s) = r.specular.take()
    {
        // refraction keeps one Principled BSDF: the layer folds into its specular level (F90 1, as before 18.2)
        r.inputs.set("Specular IOR Level", times(&s.weight, &s.level)?);
        if let Some(second) = &s.second {
            let rough = r.inputs.get("Roughness").cloned().ok_or_else(|| Error::Key("Roughness".into()))?;
            r.inputs.set("Roughness", mix(&second.share, &rough, &second.roughness)?);
        }
    }
    if r.surface == "thin_glass" {
        r.transparent = true;
    }
    Ok(r)
}

/// A short, name-independent signature of a recipe (tests compare it across renamed materials).
pub fn describe<O>(r: &Recipe<O>) -> String {
    format!("{}/{}", r.family, r.surface)
}
