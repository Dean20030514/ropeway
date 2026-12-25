// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! ARKit face-capture names on top of a figure's face sliders (spec/FORMAT.md "ARKit names", plan item 9.3; was
//! src/dbb_format/arkit.py, plan item 29.3).
//!
//! The 52 names are Apple's (ARFaceAnchor.BlendShapeLocation); Left and Right are the face's own sides, as in Daz's
//! figures. Each name adds `weight * value` to the own value of one or more sliders, named by their Daz modifier
//! ([`sliders::modifier_name`]); [`TABLES`] says which, by the figure (root plan item 107):
//!
//! - Genesis 9: a one-sided ARKit shape to the visible one-sided morph, a two-sided one to the control Daz itself uses
//!   to drive both sides, a direction to the signed control (positive = left, forward, up; the left eye's side-to-side
//!   control is positive inwards, the right eye's outwards). Made from Apple's names, the controls of a Genesis 9
//!   exported from Daz Studio 6.26 and the signs in Genesis 9's own formulas, and compared with Diffeomorphic's
//!   `data/facs/genesis9.json` (GPL-2.0-or-later) and daz3d/DazToRoblox (Apache-2.0); see docs/调研.md part 3, 9.3.
//! - Genesis 8.1: the same shapes under other names. Its `facs_ctrl_EyeLookIn...` and `facs_jnt_EyeLookUp...` move the
//!   lids only: the signed controls turn the eyes. `facs_bs_MouthClose_div2` acts while the jaw is open.
//! - Genesis 8 and 3 have no such shapes: their pose controls put together, the weights fitted to what Genesis 8.1's
//!   shapes do to the same face surface. A control for both sides moves both. Several controls mean the opposite on the
//!   two (jaw sideways, lower lip up), hence two tables. The eye controls turn both eyes: "side to side" by 20 degrees
//!   and "crossed" by 25, together one eye by the 30 degrees of Genesis 8.1. Genesis 3 has nothing for mouthClose. Both
//!   have a control for tongueOut, but it scales the tongue's bones along one axis, which a package does not carry
//!   (spec/FORMAT.md "Sliders"): in Blender the name would move nothing, so it is left out.

use crate::num::{self, Float};
use crate::record::{compared, field, float, get, items, num_value, number, unpack};
use crate::sliders;
use crate::value::{Dict, Value};
use crate::{Error, Result};

pub const NAMES: [&str; 52] = [
    "eyeBlinkLeft", "eyeLookDownLeft", "eyeLookInLeft", "eyeLookOutLeft", "eyeLookUpLeft", "eyeSquintLeft",
    "eyeWideLeft", "eyeBlinkRight", "eyeLookDownRight", "eyeLookInRight", "eyeLookOutRight", "eyeLookUpRight",
    "eyeSquintRight", "eyeWideRight", "jawForward", "jawLeft", "jawRight", "jawOpen", "mouthClose", "mouthFunnel",
    "mouthPucker", "mouthLeft", "mouthRight", "mouthSmileLeft", "mouthSmileRight", "mouthFrownLeft", "mouthFrownRight",
    "mouthDimpleLeft", "mouthDimpleRight", "mouthStretchLeft", "mouthStretchRight", "mouthRollLower", "mouthRollUpper",
    "mouthShrugLower", "mouthShrugUpper", "mouthPressLeft", "mouthPressRight", "mouthLowerDownLeft",
    "mouthLowerDownRight", "mouthUpperUpLeft", "mouthUpperUpRight", "browDownLeft", "browDownRight", "browInnerUp",
    "browOuterUpLeft", "browOuterUpRight", "cheekPuff", "cheekSquintLeft", "cheekSquintRight", "noseSneerLeft",
    "noseSneerRight", "tongueOut",
];

/// An ARKit name and the Daz controls it moves, with weights. `{side}` in the name stands for Left and Right, and in the
/// controls for the same side, as `{s}` does for L and R.
pub type Row = (&'static str, &'static [(&'static str, f64)]);

pub struct Table {
    /// What the Daz names of the figures it is for begin with
    pub figure: &'static str,
    /// Whether Daz made the sliders for these very shapes; else they only come close
    pub exact: bool,
    pub rows: &'static [Row],
}

/// By figure; the first serves the figures none is for. A longer beginning comes before a shorter one it starts with.
pub static TABLES: [Table; 4] = [
    Table { figure: "Genesis9", exact: true, rows: GENESIS9 },
    Table { figure: "Genesis8_1", exact: true, rows: GENESIS81 },
    Table { figure: "Genesis8", exact: false, rows: GENESIS8 },
    Table { figure: "Genesis3", exact: false, rows: GENESIS3 },
];

const GENESIS9: &[Row] = &[
    ("eyeBlink{side}", &[("facs_bs_EyeBlink{side}", 1.0)]),
    ("eyeLookDown{side}", &[("facs_ctrl_EyeLookUp-Down{side}", -1.0)]),
    ("eyeLookInLeft", &[("facs_ctrl_EyeLookSide-SideLeft", 1.0)]),
    ("eyeLookInRight", &[("facs_ctrl_EyeLookSide-SideRight", -1.0)]),
    ("eyeLookOutLeft", &[("facs_ctrl_EyeLookSide-SideLeft", -1.0)]),
    ("eyeLookOutRight", &[("facs_ctrl_EyeLookSide-SideRight", 1.0)]),
    ("eyeLookUp{side}", &[("facs_ctrl_EyeLookUp-Down{side}", 1.0)]),
    ("eyeSquint{side}", &[("facs_bs_EyeSquint{side}", 1.0)]),
    ("eyeWide{side}", &[("facs_ctrl_EyeWide{side}", 1.0)]),
    ("jawForward", &[("facs_ctrl_JawForward-Recess", 1.0)]),
    ("jawLeft", &[("facs_ctrl_JawLeft-Right", 1.0)]),
    ("jawRight", &[("facs_ctrl_JawLeft-Right", -1.0)]),
    ("jawOpen", &[("facs_bs_JawOpen", 1.0)]),
    ("mouthClose", &[("facs_ctrl_MouthClose", 1.0)]),
    ("mouthFunnel", &[("facs_ctrl_MouthFunnel", 1.0)]),
    ("mouthPucker", &[("facs_ctrl_MouthPucker", 1.0)]),
    ("mouthLeft", &[("facs_ctrl_MouthLeft-Right", 1.0)]),
    ("mouthRight", &[("facs_ctrl_MouthLeft-Right", -1.0)]),
    ("mouthSmile{side}", &[("facs_bs_MouthSmile{side}", 1.0)]),
    ("mouthFrown{side}", &[("facs_bs_MouthFrown{side}", 1.0)]),
    ("mouthDimple{side}", &[("facs_bs_MouthDimple{side}", 1.0)]),
    ("mouthStretch{side}", &[("facs_bs_MouthStretch{side}", 1.0)]),
    ("mouthRollLower", &[("facs_ctrl_MouthRollLower", 1.0)]),
    ("mouthRollUpper", &[("facs_ctrl_MouthRollUpper", 1.0)]),
    ("mouthShrugLower", &[("facs_ctrl_MouthShrugLower", 1.0)]),
    ("mouthShrugUpper", &[("facs_ctrl_MouthShrugUpper", 1.0)]),
    ("mouthPress{side}", &[("facs_ctrl_MouthPress{side}", 1.0)]),
    ("mouthLowerDown{side}", &[("facs_bs_MouthLowerDown{side}", 1.0)]),
    ("mouthUpperUp{side}", &[("facs_bs_MouthUpperUp{side}", 1.0)]),
    ("browDown{side}", &[("facs_bs_BrowDown{side}", 1.0)]),
    ("browInnerUp", &[("facs_ctrl_BrowInnerUp", 1.0)]),
    ("browOuterUp{side}", &[("facs_bs_BrowOuterUp{side}", 1.0)]),
    ("cheekPuff", &[("facs_ctrl_CheekPuff", 1.0)]),
    ("cheekSquint{side}", &[("facs_bs_CheekSquint{side}", 1.0)]),
    ("noseSneer{side}", &[("facs_bs_NoseSneer{side}", 1.0)]),
    ("tongueOut", &[("facs_bs_TongueOut", 1.0)]),
];

const GENESIS81: &[Row] = &[
    ("eyeBlink{side}", &[("facs_jnt_EyeBlink{side}", 1.0)]),
    ("eyeLookDown{side}", &[("facs_ctrl_EyeLookUp-Down{side}", -1.0)]),
    ("eyeLookInLeft", &[("facs_ctrl_EyeLookSide-SideLeft", 1.0)]),
    ("eyeLookInRight", &[("facs_ctrl_EyeLookSide-SideRight", -1.0)]),
    ("eyeLookOutLeft", &[("facs_ctrl_EyeLookSide-SideLeft", -1.0)]),
    ("eyeLookOutRight", &[("facs_ctrl_EyeLookSide-SideRight", 1.0)]),
    ("eyeLookUp{side}", &[("facs_ctrl_EyeLookUp-Down{side}", 1.0)]),
    ("eyeSquint{side}", &[("facs_bs_EyeSquint{side}_div2", 1.0)]),
    ("eyeWide{side}", &[("facs_jnt_EyeWide{side}", 1.0)]),
    ("jawForward", &[("facs_jnt_JawForward", 1.0)]),
    ("jawLeft", &[("facs_jnt_JawLeft", 1.0)]),
    ("jawRight", &[("facs_jnt_JawRight", 1.0)]),
    ("jawOpen", &[("facs_jnt_JawOpen", 1.0)]),
    ("mouthClose", &[("facs_bs_MouthClose_div2", 1.0)]),
    ("mouthFunnel", &[("facs_bs_MouthFunnel_div2", 1.0)]),
    ("mouthPucker", &[("facs_bs_MouthPucker_div2", 1.0)]),
    ("mouthLeft", &[("facs_bs_MouthLeft_div2", 1.0)]),
    ("mouthRight", &[("facs_bs_MouthRight_div2", 1.0)]),
    ("mouthSmile{side}", &[("facs_bs_MouthSmile{side}_div2", 1.0)]),
    ("mouthFrown{side}", &[("facs_bs_MouthFrown{side}_div2", 1.0)]),
    ("mouthDimple{side}", &[("facs_bs_MouthDimple{side}_div2", 1.0)]),
    ("mouthStretch{side}", &[("facs_bs_MouthStretch{side}_div2", 1.0)]),
    ("mouthRollLower", &[("facs_bs_MouthRollLower_div2", 1.0)]),
    ("mouthRollUpper", &[("facs_bs_MouthRollUpper_div2", 1.0)]),
    ("mouthShrugLower", &[("facs_bs_MouthShrugLower_div2", 1.0)]),
    ("mouthShrugUpper", &[("facs_bs_MouthShrugUpper_div2", 1.0)]),
    ("mouthPress{side}", &[("facs_bs_MouthPress{side}_div2", 1.0)]),
    ("mouthLowerDown{side}", &[("facs_bs_MouthLowerDown{side}_div2", 1.0)]),
    ("mouthUpperUp{side}", &[("facs_bs_MouthUpperUp{side}_div2", 1.0)]),
    ("browDown{side}", &[("facs_bs_BrowDown{side}_div2", 1.0)]),
    ("browInnerUp", &[("facs_ctrl_BrowInnerUp", 1.0)]),
    ("browOuterUp{side}", &[("facs_bs_BrowOuterUp{side}_div2", 1.0)]),
    ("cheekPuff", &[("facs_ctrl_CheekPuff", 1.0)]),
    ("cheekSquint{side}", &[("facs_bs_CheekSquint{side}_div2", 1.0)]),
    ("noseSneer{side}", &[("facs_bs_NoseSneer{side}_div2", 1.0)]),
    ("tongueOut", &[("facs_bs_TongueOut", 1.0)]),
];

const GENESIS8: &[Row] = &[
    ("eyeBlink{side}", &[("eCTRLEyesClosed{s}", 1.0)]),
    ("eyeLookDown{side}", &[("eCTRLEyesUpDown", -0.625)]),
    ("eyeLookInLeft", &[("eCTRLEyesSideSide", 0.75), ("eCTRLEyesCrossed", 0.6)]),
    ("eyeLookInRight", &[("eCTRLEyesSideSide", -0.75), ("eCTRLEyesCrossed", 0.6)]),
    ("eyeLookOutLeft", &[("eCTRLEyesSideSide", -0.75), ("eCTRLEyesCrossed", -0.6)]),
    ("eyeLookOutRight", &[("eCTRLEyesSideSide", 0.75), ("eCTRLEyesCrossed", -0.6)]),
    ("eyeLookUp{side}", &[("eCTRLEyesUpDown", 0.625)]),
    ("eyeSquint{side}", &[("eCTRLEyesSquint-Widen{s}", 0.3), ("eCTRLEyelidsLowerUpDown{s}", 0.8)]),
    ("eyeWide{side}", &[("eCTRLEyelidsUpperUp-Down{s}", 1.0)]),
    ("jawForward", &[("eCTRLJawOut-In", 0.9)]),
    ("jawLeft", &[("eCTRLJawSide-Side", -0.8)]),
    ("jawRight", &[("eCTRLJawSide-Side", 0.8)]),
    ("jawOpen", &[("eCTRLMouthOpen", 1.0)]),
    ("mouthClose", &[("eCTRLLipsClosed-BareTeeth", 1.0)]),
    ("mouthFunnel", &[("eCTRLLipsPuckerWide", 0.55)]),
    ("mouthPucker", &[("eCTRLLipsPucker-Pressed", 1.0)]),
    ("mouthLeft", &[("eCTRLMouthSide-Side", 1.0)]),
    ("mouthRight", &[("eCTRLMouthSide-Side", -1.0)]),
    ("mouthSmile{side}", &[("eCTRLMouthSmileSimple{s}", 0.8), ("eCTRLMouthCornerUp-Down{s}", 1.0)]),
    ("mouthFrown{side}", &[("eCTRLMouthCornerUp-Down{s}", -0.6)]),
    ("mouthDimple{side}", &[("eCTRLMouthSmileSimple{s}", 1.0)]),
    ("mouthStretch{side}", &[("eCTRLMouthWide-Narrow{s}", 0.57), ("eCTRLMouthCornerUp-Down{s}", -0.78)]),
    ("mouthRollLower", &[("eCTRLMouthClosed", 0.2), ("eCTRLLipBottomOut-In", -0.63)]),
    ("mouthRollUpper", &[("eCTRLLipTopOut-In", -0.75), ("eCTRLLipTopUp-Down", -0.45)]),
    ("mouthShrugLower", &[("eCTRLLipBottomUp-Down", 0.85)]),
    ("mouthShrugUpper", &[("eCTRLLipTopUp-Down", 0.57)]),
    ("mouthPress{side}", &[("eCTRLMouthCornerUp-Down{s}", 0.79), ("eCTRLLipsPucker-Pressed", -0.35)]),
    ("mouthLowerDown{side}", &[("eCTRLLipBottomUp-Down{s}", -1.0)]),
    ("mouthUpperUp{side}", &[("eCTRLLipTopUp-Down{s}", 1.0), ("eCTRLCheekFlex-Slack{s}", 0.6)]),
    ("browDown{side}", &[("eCTRLBrowUp-Down{s}", -0.35), ("eCTRLBrowSqueeze{s}", 0.7)]),
    ("browInnerUp", &[("eCTRLBrowInnerUp-Down", 0.7)]),
    ("browOuterUp{side}", &[("eCTRLBrowOuterUp-Down{s}", 0.85)]),
    ("cheekPuff", &[("eCTRLCheeksBalloonPucker", 0.77)]),
    ("cheekSquint{side}", &[("eCTRLCheekFlex-Slack{s}", 1.0)]),
    ("noseSneer{side}", &[("eCTRLCheekFlex-Slack{s}", 0.8), ("eCTRLNoseWrinkle", 0.35)]),
];

const GENESIS3: &[Row] = &[
    ("eyeBlink{side}", &[("eCTRLEyesClosed{s}", 1.0)]),
    ("eyeLookDown{side}", &[("eCTRLEyesUpDown", -0.625)]),
    ("eyeLookInLeft", &[("eCTRLEyesSideSide", 0.75), ("eCTRLEyesCrossed", 0.6)]),
    ("eyeLookInRight", &[("eCTRLEyesSideSide", -0.75), ("eCTRLEyesCrossed", 0.6)]),
    ("eyeLookOutLeft", &[("eCTRLEyesSideSide", -0.75), ("eCTRLEyesCrossed", -0.6)]),
    ("eyeLookOutRight", &[("eCTRLEyesSideSide", 0.75), ("eCTRLEyesCrossed", -0.6)]),
    ("eyeLookUp{side}", &[("eCTRLEyesUpDown", 0.625)]),
    ("eyeSquint{side}", &[("eCTRLEyesSquint{s}", 0.3), ("eCTRLEyelidsLowerUpDown{s}", 0.7)]),
    ("eyeWide{side}", &[("eCTRLEyelidsUpperDownUp{s}", -0.2)]),
    ("jawForward", &[("eCTRLJawOut-In", 0.9)]),
    ("jawLeft", &[("eCTRLJawSide-Side", 0.95)]),
    ("jawRight", &[("eCTRLJawSide-Side", -0.95)]),
    ("jawOpen", &[("eCTRLMouthOpenWide", 0.9), ("eCTRLMouthOpen", 1.0)]),
    ("mouthFunnel", &[("eCTRLLipsPuckerWide", 0.55)]),
    ("mouthPucker", &[("eCTRLLipsPucker", 1.0)]),
    ("mouthLeft", &[("eCTRLMouthSide-Side", 1.0)]),
    ("mouthRight", &[("eCTRLMouthSide-Side", -1.0)]),
    ("mouthSmile{side}", &[("eCTRLMouthSmileSimple{s}", 1.0), ("eCTRLMouthSmile", 0.4)]),
    ("mouthFrown{side}", &[("eCTRLMouthFrown", 0.4)]),
    ("mouthDimple{side}", &[("eCTRLMouthSmileSimple{s}", 1.0)]),
    ("mouthStretch{side}", &[("eCTRLMouthNarrow{s}", -0.5), ("eCTRLMouthCornerUp-Down", -0.4)]),
    ("mouthRollLower", &[("eCTRLMouthOpenWide", -0.15), ("eCTRLLipBottomIn-Out", 0.56)]),
    ("mouthRollUpper", &[("eCTRLLipTopIn-Out", 0.67), ("eCTRLLipTopUp-Down", -0.5)]),
    ("mouthShrugLower", &[("eCTRLLipBottomUp-Down", -0.85)]),
    ("mouthShrugUpper", &[("eCTRLLipTopUp-Down", 0.57)]),
    ("mouthPress{side}", &[("eCTRLLipBottomUp-Down{s}", -0.85), ("eCTRLMouthSmile", 0.23)]),
    ("mouthLowerDown{side}", &[("eCTRLLipBottomUp-Down{s}", 1.0)]),
    ("mouthUpperUp{side}", &[("eCTRLLipTopUp-Down{s}", 1.0), ("eCTRLCheekFlex{s}", 0.6)]),
    ("browDown{side}", &[("eCTRLBrowUp-Down{s}", -0.4), ("eCTRLBrowSqueeze", 0.3)]),
    ("browInnerUp", &[("eCTRLBrowInnerUp-Down", 0.7)]),
    ("browOuterUp{side}", &[("eCTRLBrowOuterUp-Down{s}", 0.85)]),
    ("cheekPuff", &[("eCTRLCheeksBalloonPucker", 0.77)]),
    ("cheekSquint{side}", &[("eCTRLCheekFlex{s}", 1.0)]),
    ("noseSneer{side}", &[("eCTRLCheekFlex{s}", 0.8), ("eCTRLNoseWrinkle", 0.35)]),
];

/// The table for a figure of that Daz name
pub fn table_of(figure_name: &str) -> &'static Table {
    TABLES.iter().find(|t| figure_name.starts_with(t.figure)).unwrap_or(&TABLES[0])
}

impl Table {
    /// The controls (Daz modifier name, weight) the ARKit name moves; none when the figure has nothing for it
    pub fn controls(&self, name: &str) -> Vec<(String, f64)> {
        if let Some((_, terms)) = self.rows.iter().find(|(n, _)| *n == name) {
            return terms.iter().map(|(m, w)| (m.to_string(), *w)).collect();
        }
        for side in ["Left", "Right"] {
            let Some(base) = name.strip_suffix(side) else { continue };
            if let Some((_, terms)) = self.rows.iter().find(|(n, _)| n.strip_suffix("{side}") == Some(base)) {
                let named = |m: &str| m.replace("{side}", side).replace("{s}", &side[..1]);
                return terms.iter().map(|(m, w)| (named(m), *w)).collect();
            }
        }
        Vec::new()
    }
}

/// A slider an ARKit name reaches: its control id (a Value: the caller's own id), range and terms
#[derive(Clone, Debug)]
pub struct Target {
    pub id: Value,
    pub min: f64,
    pub max: f64,
    pub clamped: bool,
    pub terms: Vec<(String, f64)>,
}

/// What [`layer`] gives
#[derive(Clone, Debug, Default)]
pub struct Layer {
    pub names: Vec<String>,
    pub targets: Vec<Target>,
    /// Names the figure has sliders for that are not all here
    pub missing: Vec<String>,
    /// Names the figure has nothing for
    pub none: Vec<String>,
    /// Whether the figure's sliders only come close to the names' shapes ([`Table::exact`])
    pub approximate: bool,
}

impl Layer {
    /// As a record: {"names", "targets": [{"id", "min", "max", "clamped", "terms": [[name, weight]]}], "missing",
    /// "none", "approximate"}
    pub fn to_value(&self) -> Value {
        let strs = |xs: &[String]| Value::List(xs.iter().map(|s| Value::str(s.as_str())).collect());
        let targets = self
            .targets
            .iter()
            .map(|t| {
                let mut d = Dict::new();
                d.insert("id", t.id.clone());
                d.insert("min", Value::Float(t.min));
                d.insert("max", Value::Float(t.max));
                d.insert("clamped", Value::Bool(t.clamped));
                let terms = t.terms.iter().map(|(n, w)| Value::List(vec![Value::str(n.as_str()), Value::Float(*w)]));
                d.insert("terms", Value::List(terms.collect()));
                Value::Dict(d)
            })
            .collect();
        let mut out = Dict::new();
        out.insert("names", strs(&self.names));
        out.insert("targets", Value::List(targets));
        out.insert("missing", strs(&self.missing));
        out.insert("none", strs(&self.none));
        out.insert("approximate", Value::Bool(self.approximate));
        Value::Dict(out)
    }
}

fn control_id(c: &Value) -> Result<&str> {
    let id = field(c, "id")?;
    id.as_str()
        .ok_or_else(|| Error::Attribute(format!("'{}' object has no attribute 'rpartition'", id.type_name())))
}

/// The ARKit layer of a figure whose slider Control records are `controls`: the ARKit names all of whose sliders are
/// there (in NAMES order), the targets (in the order of `controls`; terms in NAMES order), the names with a slider that
/// is not among `controls` and those with none. `table` gives a name's sliders and weights ([`Table::controls`]). A
/// modifier name that two sliders share goes to the first.
pub fn layer(
    controls: &[Value],
    figure_name: &str,
    table: &dyn Fn(&str) -> Result<Vec<(String, f64)>>,
) -> Result<Layer> {
    let mut by_modifier: Vec<(String, usize)> = Vec::new();
    for (k, c) in controls.iter().enumerate() {
        if get(c, "slider")?.is_some_and(Value::truthy) {
            if let Some(name) = sliders::modifier_name(control_id(c)?, figure_name) {
                if !by_modifier.iter().any(|(m, _)| *m == name) {
                    by_modifier.push((name, k));
                }
            }
        }
    }
    // control id -> terms, keyed by the id's value as Python's dict keys it
    let mut terms: Vec<(Value, Vec<(String, f64)>)> = Vec::new();
    let mut out = Layer { approximate: !table_of(figure_name).exact, ..Layer::default() };
    for name in NAMES {
        let wanted = table(name)?;
        if wanted.is_empty() {
            out.none.push(name.to_string());
            continue;
        }
        let slider = |m: &str| by_modifier.iter().find(|(n, _)| n == m).map(|&(_, k)| k);
        let found: Vec<(usize, f64)> = wanted.iter().filter_map(|(m, w)| Some((slider(m)?, *w))).collect();
        if found.len() < wanted.len() {
            out.missing.push(name.to_string());
            continue;
        }
        out.names.push(name.to_string());
        for (k, weight) in found {
            let id = field(&controls[k], "id")?;
            match terms.iter_mut().find(|(i, _)| i.py_eq(id)) {
                Some((_, t)) => t.push((name.to_string(), weight)),
                None => terms.push((id.clone(), vec![(name.to_string(), weight)])),
            }
        }
    }
    for c in controls {
        if !get(c, "slider")?.is_some_and(Value::truthy) {
            continue;
        }
        let id = field(c, "id")?;
        let Some((_, t)) = terms.iter().find(|(i, _)| i.py_eq(id)) else { continue };
        out.targets.push(Target {
            id: id.clone(),
            min: float(field(c, "min")?)?,
            max: float(field(c, "max")?)?,
            clamped: field(c, "clamped")?.truthy(),
            terms: t.clone(),
        });
    }
    Ok(out)
}

/// A target slider's own value with the ARKit names added: user + sum(weight * value), clamped to the slider's range
/// when it is clamped, as Daz clamps an own value it is given. `target` is a record (`terms`, `clamped`, `min`,
/// `max`, read as the old code read them); `values(name)` is `values.get(name, 0.0)` (ARKit name -> value). A clamped
/// value is `min(max(v, min), max)`: a bound that wins comes back as it was given (an int stays an int).
pub fn own_value(user: &Value, target: &Value, values: &dyn Fn(&Value) -> Result<Value>) -> Result<Value> {
    let user = float(user)?;
    let mut parts = Vec::new();
    for term in items(field(target, "terms")?)? {
        let [name, w] = unpack::<2>(&term)?;
        let x = float(&values(&name)?)?;
        let w = number(&w).map_err(|_| match w {
            Value::Str(_) | Value::List(_) | Value::Arr(_) => {
                Error::Type("can't multiply sequence by non-int of type 'float'".into())
            }
            Value::Other(ref o) if o.items.is_some() => {
                Error::Type("can't multiply sequence by non-int of type 'float'".into())
            }
            _ => Error::Type(format!("unsupported operand type(s) for *: '{}' and 'float'", w.type_name())),
        })?;
        parts.push(w * x);
    }
    let v = num_value(Float(user) + num::sum(parts));
    if !field(target, "clamped")?.truthy() {
        return Ok(v);
    }
    // max(v, lo) keeps v unless lo > v; min(r, hi) keeps r unless hi < r
    let lo = field(target, "min")?;
    let (lo_n, v_n) = compared(lo, ">", &v)?;
    let r = if lo_n > v_n { lo } else { &v };
    let hi = field(target, "max")?;
    let (hi_n, r_n) = compared(hi, "<", r)?;
    Ok(if hi_n < r_n { hi.clone() } else { r.clone() })
}

/// Slider id -> own value for every slider (`user`: slider id -> the user's value); `targets` get [`own_value`]
pub fn own_values(user: &Value, targets: &[Value], values: &dyn Fn(&Value) -> Result<Value>) -> Result<Value> {
    let Value::Dict(u) = user else {
        return Err(Error::Type(format!("'{}' object is not a mapping", user.type_name())));
    };
    let mut out = u.clone();
    for t in targets {
        let id = field(t, "id")?;
        // user.get(t["id"], 0.0): an unhashable id fails there
        if matches!(id, Value::List(_) | Value::Dict(_) | Value::Arr(_)) {
            return Err(Error::Type(format!("unhashable type: '{}'", id.type_name())));
        }
        let start = id.as_str().and_then(|s| u.get(s)).cloned().unwrap_or(Value::Float(0.0));
        let v = own_value(&start, t, values)?;
        let key = id.as_str().ok_or_else(|| Error::Type(format!("a slider id is a str, not '{}'", id.type_name())))?;
        out.insert(key, v);
    }
    Ok(Value::Dict(out))
}

/// The hidden property importers give a target slider's own value with the ARKit names added.
pub fn own_property(slider_id: &str) -> String {
    sliders::property_name(&format!("_dbb_own:{slider_id}"))
}

/// `dict(d, key=value)`
fn with(d: &Value, key: &str, value: Value) -> Result<Value> {
    let mut out = match d {
        Value::Dict(dict) => dict.clone(),
        v => return Err(Error::Type(format!("'{}' object is not a mapping", v.type_name()))),
    };
    out.insert(key, value);
    Ok(Value::Dict(out))
}

fn one(key: &str, value: Value) -> Dict {
    let mut d = Dict::new();
    d.insert(key, value);
    d
}

/// `layer`'s names and targets in a form Blender ID properties hold (no lists of strings): names and terms as lists of
/// dicts. `lay` is `layer`'s result as a record (its "names" and "targets"; a target keeps its other keys).
/// [`from_properties`] undoes it.
pub fn to_properties(lay: &Value) -> Result<Value> {
    let names = items(field(lay, "names")?)?.into_iter().map(|n| Value::Dict(one("name", n))).collect();
    let mut targets = Vec::new();
    for t in items(field(lay, "targets")?)? {
        let mut terms = Vec::new();
        for term in items(field(&t, "terms")?)? {
            let [n, w] = pair(&term)?;
            let mut d = one("name", n);
            d.insert("weight", w);
            terms.push(Value::Dict(d));
        }
        targets.push(with(&t, "terms", Value::List(terms))?);
    }
    let mut out = one("names", Value::List(names));
    out.insert("targets", Value::List(targets));
    Ok(Value::Dict(out))
}

/// `n, w = term`
fn pair(term: &Value) -> Result<[Value; 2]> {
    crate::record::unpack::<2>(term)
}

/// The names and targets of [`to_properties`]' result (as plain Python: an ID property's `to_dict()`); None or an empty
/// one gives no names and no targets.
pub fn from_properties(props: &Value) -> Result<Value> {
    let mut out = Dict::new();
    if !props.truthy() {
        out.insert("names", Value::List(Vec::new()));
        out.insert("targets", Value::List(Vec::new()));
        return Ok(Value::Dict(out));
    }
    let get = |key: &str| -> Result<Vec<Value>> {
        match props {
            Value::Dict(d) => d.get(key).map_or(Ok(Vec::new()), items),
            v => Err(Error::Attribute(format!("'{}' object has no attribute 'get'", v.type_name()))),
        }
    };
    let names = get("names")?.iter().map(|d| Ok(Value::str(field(d, "name")?.py_str()))).collect::<Result<_>>()?;
    let mut targets = Vec::new();
    for t in get("targets")? {
        // dict(t, id=str(t["id"]), min=float(t["min"]), max=..., clamped=..., terms=[...]): the keywords in order
        let id = Value::str(field(&t, "id")?.py_str());
        let min = Value::Float(float(field(&t, "min")?)?);
        let max = Value::Float(float(field(&t, "max")?)?);
        let clamped = Value::Bool(field(&t, "clamped")?.truthy());
        let mut terms = Vec::new();
        for d in items(field(&t, "terms")?)? {
            terms.push(Value::List(vec![
                Value::str(field(&d, "name")?.py_str()),
                Value::Float(float(field(&d, "weight")?)?),
            ]));
        }
        let mut r = with(&t, "id", id)?;
        r = with(&r, "min", min)?;
        r = with(&r, "max", max)?;
        r = with(&r, "clamped", clamped)?;
        targets.push(with(&r, "terms", Value::List(terms))?);
    }
    out.insert("names", Value::List(names));
    out.insert("targets", Value::List(targets));
    Ok(Value::Dict(out))
}
