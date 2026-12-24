// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Which bone of a motion file is which bone of a Genesis figure (plan item 27): bone name tables and their matching.
//!
//! A motion file's skeleton (Mixamo, CMU, DAZ-style BVH, Genesis 9, Genesis 8 and 3) and a figure (Genesis 9, or 8 and
//! 3) meet in a canonical set of names, Genesis 9's own ("hip", "spine1", "l_upperarm", "l_index1", ...). Names are
//! compared without case, separators or namespaces ("mixamorig:", "mixamorig1:", "Armature|"); a Mixamo name may also
//! start with "mixamorig" and an underscore or nothing. The tables follow those of Diffeomorphic's retarget_bvh
//! (GPL-2.0-or-later, known_rigs/, 1a97054): facts about these skeletons' names, written here anew.
//!
//! A motion of the figure's own kind maps every bone to the bone of the same name. Otherwise each canonical bone the
//! two share is mapped; Genesis 8's Twist bones carry the whole limb's turn on the motion side (their world rotation is
//! the Bend's and the Twist's together), and on the figure side the Bend takes it and the turn about the limb moves to
//! the Twist afterwards (TWISTS).
//!
//! The Python version matched names with regular expressions; the same rules are written out here ([`bare`],
//! [`is_leaf`]), with `re`'s case-insensitive matching (whose "i" also matches "İ" and "ı", "k" the Kelvin sign) and
//! its Unicode `\d` and `\s`.

use crate::text;
use std::collections::{HashMap, HashSet};
use std::sync::OnceLock;

pub const SIDES: [(&str, &str, &str); 2] = [("l_", "Left", "l"), ("r_", "Right", "r")];
pub const FINGERS: [(&str, &str, &str); 5] = [
    ("thumb", "Thumb", "Thumb"),
    ("index", "Index", "Index"),
    ("mid", "Middle", "Mid"),
    ("ring", "Ring", "Ring"),
    ("pinky", "Pinky", "Pinky"),
];

/// canonical bones the retargeting needs: the hips (position and turn), the legs and the head (the motion's up and
/// left)
pub const ESSENTIAL: [&str; 9] =
    ["hip", "l_thigh", "r_thigh", "l_shin", "r_shin", "l_upperarm", "r_upperarm", "l_forearm", "r_forearm"];
pub const UP_FROM: [&str; 1] = ["hip"];
/// the first the two skeletons share
pub const UP_TO: [&str; 5] = ["head", "neck1", "spine4", "spine3", "spine2"];
pub const LEFT: [(&str, &str); 3] = [("l_thigh", "r_thigh"), ("l_upperarm", "r_upperarm"), ("l_shoulder", "r_shoulder")];
/// bones turned onto the motion's rest direction (from their joint to the next joint's) in the reference pose
pub const CALIBRATED: [(&str, &str); 4] =
    [("l_upperarm", "l_forearm"), ("r_upperarm", "r_forearm"), ("l_thigh", "l_shin"), ("r_thigh", "r_shin")];
/// the lowest of these, with the hip, gives the hip height
pub const FEET: [&str; 4] = ["l_foot", "r_foot", "l_toes", "r_toes"];

pub const G38_MIDDLE: [(&str, &str); 9] = [
    ("hip", "hip"),
    ("pelvis", "pelvis"),
    ("abdomenLower", "spine1"),
    ("abdomenUpper", "spine2"),
    ("chestLower", "spine3"),
    ("chestUpper", "spine4"),
    ("neckLower", "neck1"),
    ("neckUpper", "neck2"),
    ("head", "head"),
];
pub const G38_SIDE: [(&str, &str); 5] =
    [("{s}Collar", "shoulder"), ("{s}Hand", "hand"), ("{s}Shin", "shin"), ("{s}Foot", "foot"), ("{s}Toe", "toes")];

pub const SOURCE_LABELS: [(&str, &str); 5] = [
    ("mixamo", "Mixamo"),
    ("cmu", "CMU"),
    ("daz_bvh", "DAZ-style BVH"),
    ("genesis9", "Genesis 9"),
    ("genesis38", "Genesis 8/3"),
];
pub const TARGET_LABELS: [(&str, &str); 2] = [("genesis9", "Genesis 9"), ("genesis38", "Genesis 8/3")];
/// bones that tell a figure's kind apart (all of them present)
pub const FINGERPRINTS: [(&str, [&str; 3]); 2] =
    [("genesis9", ["spine1", "l_upperarm", "r_upperarm"]), ("genesis38", ["abdomenLower", "lShldrBend", "rShldrBend"])];

/// A dict of str to str: insertion order, a key set again keeps its place
#[derive(Clone, Debug, Default)]
pub struct Table {
    items: Vec<(String, String)>,
    index: HashMap<String, usize>,
}

impl Table {
    pub fn insert(&mut self, k: String, v: String) {
        match self.index.get(&k) {
            Some(&i) => self.items[i].1 = v,
            None => {
                self.index.insert(k.clone(), self.items.len());
                self.items.push((k, v));
            }
        }
    }

    pub fn get(&self, k: &str) -> Option<&str> {
        self.index.get(k).map(|&i| self.items[i].1.as_str())
    }

    pub fn contains(&self, k: &str) -> bool {
        self.index.contains_key(k)
    }

    pub fn items(&self) -> impl Iterator<Item = (&str, &str)> {
        self.items.iter().map(|(k, v)| (k.as_str(), v.as_str()))
    }

    fn update(&mut self, other: Table) {
        for (k, v) in other.items {
            self.insert(k, v);
        }
    }

    fn of<'a>(pairs: impl IntoIterator<Item = (&'a str, &'a str)>) -> Table {
        let mut t = Table::default();
        for (k, v) in pairs {
            t.insert(k.into(), v.into());
        }
        t
    }
}

/// {name pattern with {side} / {s}: canonical without its side prefix} -> both sides
fn sided(entries: &[(String, String)]) -> Table {
    let mut out = Table::default();
    for (prefix, side, s) in SIDES {
        for (pattern, canonical) in entries {
            out.insert(pattern.replace("{side}", side).replace("{s}", s), format!("{prefix}{canonical}"));
        }
    }
    out
}

fn pairs(entries: &[(&str, &str)]) -> Vec<(String, String)> {
    entries.iter().map(|(a, b)| (a.to_string(), b.to_string())).collect()
}

fn fingers(pattern: impl Fn(&str, &str, &str, u32) -> String) -> Vec<(String, String)> {
    FINGERS
        .iter()
        .flat_map(|&(canonical, mixamo, daz)| {
            let p = &pattern;
            (1..=3).map(move |j| (p(canonical, mixamo, daz, j), format!("{canonical}{j}")))
        })
        .collect()
}

fn mixamo() -> Table {
    let mut t = Table::of([
        ("Hips", "hip"),
        ("Spine", "spine1"),
        ("Spine1", "spine2"),
        ("Spine2", "spine3"),
        ("Neck", "neck1"),
        ("Head", "head"),
    ]);
    t.update(sided(&pairs(&[
        ("{side}Shoulder", "shoulder"),
        ("{side}Arm", "upperarm"),
        ("{side}ForeArm", "forearm"),
        ("{side}Hand", "hand"),
        ("{side}UpLeg", "thigh"),
        ("{side}Leg", "shin"),
        ("{side}Foot", "foot"),
        ("{side}ToeBase", "toes"),
    ])));
    t.update(sided(&fingers(|_c, m, _d, j| format!("{{side}}Hand{m}{j}"))));
    t
}

fn cmu() -> Table {
    let mut t = Table::of([
        ("Hips", "hip"),
        ("LowerBack", "spine1"),
        ("Spine", "spine2"),
        ("Spine1", "spine3"),
        ("Neck", "neck1"),
        ("Neck1", "neck2"),
        ("Head", "head"),
    ]);
    t.update(sided(&pairs(&[
        ("{side}Shoulder", "shoulder"),
        ("{side}Arm", "upperarm"),
        ("{side}ForeArm", "forearm"),
        ("{side}Hand", "hand"),
        ("{side}UpLeg", "thigh"),
        ("{side}Leg", "shin"),
        ("{side}Foot", "foot"),
        ("{side}ToeBase", "toes"),
        ("{s}Thumb", "thumb1"),
        ("{side}HandIndex1", "index1"),
    ])));
    t // its LHipJoint and RHipJoint have no length; its LeftFingerBase no Genesis bone
}

/// DAZ-style BVH (the CMU conversions with DAZ names) and Genesis 1 and 2
fn daz_bvh() -> Table {
    let mut t = Table::of([
        ("hip", "hip"),
        ("abdomen", "spine1"),
        ("abdomen2", "spine2"),
        ("chest", "spine3"),
        ("neck", "neck1"),
        ("head", "head"),
    ]);
    t.update(sided(&pairs(&[
        ("{s}Collar", "shoulder"),
        ("{s}Shldr", "upperarm"),
        ("{s}ForeArm", "forearm"),
        ("{s}Hand", "hand"),
        ("{s}Thigh", "thigh"),
        ("{s}Shin", "shin"),
        ("{s}Foot", "foot"),
        ("{s}Toe", "toes"),
    ])));
    t.update(sided(&fingers(|_c, _m, d, j| format!("{{s}}{d}{j}"))));
    t
}

fn genesis38(bones: &[(&str, &str)]) -> Table {
    let mut t = Table::of(G38_MIDDLE);
    let mut side = pairs(&G38_SIDE);
    side.extend(pairs(bones));
    t.update(sided(&side));
    t.update(sided(&fingers(|_c, _m, d, j| format!("{{s}}{d}{j}"))));
    t
}

fn genesis9() -> Table {
    let mut t = Table::of(["hip", "pelvis", "spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head"].map(|n| (n, n)));
    t.update(sided(&pairs(&[
        ("{s}_shoulder", "shoulder"),
        ("{s}_upperarm", "upperarm"),
        ("{s}_forearm", "forearm"),
        ("{s}_hand", "hand"),
        ("{s}_thigh", "thigh"),
        ("{s}_shin", "shin"),
        ("{s}_foot", "foot"),
        ("{s}_toes", "toes"),
    ])));
    t.update(sided(&fingers(|c, _m, _d, j| format!("{{s}}_{c}{j}"))));
    t
}

fn invert(t: &Table) -> Table {
    let mut out = Table::default();
    for (k, v) in t.items() {
        out.insert(v.into(), k.into());
    }
    out
}

/// The tables: SOURCES (motion skeletons: source name -> canonical name), TARGETS (figures: canonical name -> the
/// figure's bone), TWISTS (Genesis 8 and 3: Bend bone -> its Twist bone, which takes the Bend's turn about the limb),
/// and the SOURCES with normalized names.
pub struct Tables {
    pub sources: Vec<(&'static str, Table)>,
    pub targets: Vec<(&'static str, Table)>,
    pub twists: Vec<(&'static str, Table)>,
    keys: Vec<(&'static str, Table)>,
}

fn find<'a>(list: &'a [(&'static str, Table)], kind: &str) -> Option<&'a Table> {
    list.iter().find(|(k, _)| *k == kind).map(|(_, t)| t)
}

impl Tables {
    pub fn source(&self, kind: &str) -> Option<&Table> {
        find(&self.sources, kind)
    }

    pub fn target(&self, kind: &str) -> Option<&Table> {
        find(&self.targets, kind)
    }

    fn keys(&self, kind: &str) -> Option<&Table> {
        find(&self.keys, kind)
    }
}

pub fn tables() -> &'static Tables {
    static T: OnceLock<Tables> = OnceLock::new();
    T.get_or_init(|| {
        let sources = vec![
            ("mixamo", mixamo()),
            ("cmu", cmu()),
            ("daz_bvh", daz_bvh()),
            ("genesis9", genesis9()),
            ("genesis38", genesis38(&[("{s}ShldrTwist", "upperarm"), ("{s}ForearmTwist", "forearm"), ("{s}ThighTwist", "thigh")])),
        ];
        let mut g9 = Table::default();
        for (_, c) in genesis9().items() {
            g9.insert(c.into(), c.into());
        }
        let targets = vec![
            ("genesis9", g9),
            ("genesis38", invert(&genesis38(&[("{s}ShldrBend", "upperarm"), ("{s}ForearmBend", "forearm"), ("{s}ThighBend", "thigh")]))),
        ];
        let mut tw = Table::default();
        for s in ["l", "r"] {
            for part in ["Shldr", "Forearm", "Thigh"] {
                tw.insert(format!("{s}{part}Bend"), format!("{s}{part}Twist"));
            }
        }
        let keys = sources
            .iter()
            .map(|(kind, table)| {
                let mut t = Table::default();
                for (k, v) in table.items() {
                    t.insert(normalize(k), v.into());
                }
                (*kind, t)
            })
            .collect();
        Tables { sources, targets, twists: vec![("genesis38", tw)], keys }
    })
}

/// `c` matches the lowercase ASCII letter or digit `p` under `re.IGNORECASE`
fn same_letter(c: char, p: char) -> bool {
    c == p || c.to_lowercase().next() == Some(p) || (p == 'i' && c == 'ı') || (p == 's' && c == 'ſ')
}

/// `s` starts with `word` (lowercase ASCII) without case: the rest of `s`
fn strip_word<'a>(s: &'a str, word: &str) -> Option<&'a str> {
    let mut chars = s.char_indices();
    for p in word.chars() {
        let (_, c) = chars.next()?;
        if !same_letter(c, p) {
            return None;
        }
    }
    Some(chars.next().map_or("", |(i, _)| &s[i..]))
}

/// The name without its namespace (`^.*[:|]`: up to the last ':' or '|' of the first line) and Mixamo prefix
/// (`^mixamorig\d*_?`, without case).
pub fn bare(name: &str) -> &str {
    let line = name.find('\n').map_or(name, |i| &name[..i]);
    let mut s = match line.rfind([':', '|']) {
        Some(i) => &name[i + 1..],
        None => name,
    };
    if let Some(rest) = strip_word(s, "mixamorig") {
        let rest = rest.trim_start_matches(text::is_decimal);
        s = rest.strip_prefix('_').unwrap_or(rest);
    }
    s
}

/// A bone name as the tables compare it: no namespace, no Mixamo prefix, no case or separators.
pub fn normalize(name: &str) -> String {
    let kept: String = bare(name).chars().filter(|&c| !(text::is_space(c) || matches!(c, '_' | '.' | '-'))).collect();
    kept.to_lowercase()
}

/// An end bone that FBX files carry (Mixamo's HeadTop_End, LeftHandIndex4, LeftToe_End; 3ds Max's "Nub"): of no use
/// to the retargeting (the caller checks it has no children). `(_end|_nub|nub)$|^(left|right)hand(thumb|index|middle|
/// ring|pinky)4$` without case, `$` also before a last newline.
pub fn is_leaf(name: &str) -> bool {
    let s = bare(name);
    let s = s.strip_suffix('\n').unwrap_or(s);
    let tail: Vec<char> = s.chars().rev().take(4).collect(); // the last four characters, last first
    let ends = |word: &str| {
        let w: Vec<char> = word.chars().rev().collect();
        tail.len() >= w.len() && tail.iter().zip(&w).all(|(&c, &p)| same_letter(c, p))
    };
    if ends("_end") || ends("nub") {
        return true;
    }
    let Some(rest) = strip_word(s, "left").or_else(|| strip_word(s, "right")) else {
        return false;
    };
    let Some(rest) = strip_word(rest, "hand") else {
        return false;
    };
    ["thumb", "index", "middle", "ring", "pinky"].iter().any(|f| strip_word(rest, f).is_some_and(|r| r == "4"))
}

/// "genesis9" or "genesis38" for a figure with those bone names, else None.
pub fn target_kind<S: AsRef<str>>(names: &[S]) -> Option<&'static str> {
    let have: HashSet<&str> = names.iter().map(|n| n.as_ref()).collect();
    FINGERPRINTS.iter().find(|(_, bones)| bones.iter().all(|b| have.contains(b))).map(|(k, _)| *k)
}

/// The table that recognises the most of `names` (ties: the first in SOURCES), and how many: (kind, count).
pub fn source_kind<S: AsRef<str>>(names: &[S]) -> (Option<&'static str>, usize) {
    let t = tables();
    let keys: Vec<String> = names.iter().map(|n| normalize(n.as_ref())).collect();
    let (mut best, mut count) = (None, 0);
    for (kind, table) in &t.keys {
        let hits: HashSet<&str> = keys.iter().filter_map(|k| table.get(k)).collect();
        if hits.len() > count {
            (best, count) = (Some(*kind), hits.len());
        }
    }
    if best.is_some() {
        if let Some(own) = target_kind(names) {
            let table = t.keys(own).expect("a figure kind is a source kind");
            let have: HashSet<&str> = keys.iter().map(String::as_str).filter(|k| table.contains(k)).collect();
            if have.len() >= count {
                best = Some(own); // a Genesis figure's own skeleton: its own table
            }
        }
    }
    (best, count)
}

/// `bone_map`'s result
#[derive(Debug, Default, PartialEq)]
pub struct BoneMap {
    pub source: Option<String>,
    pub target: Option<&'static str>,
    /// motion bone -> figure bone, in the motion's order
    pub map: Vec<(String, String)>,
    pub unknown: Vec<String>,
    pub missing: Vec<&'static str>,
}

/// How a motion's bones (`source_names`) map onto a figure's (`target_names`): the motion's kind (`source_kind`, or
/// `kind`), the figure's kind, {motion bone: figure bone}, the motion bones the tables do not know (end bones in
/// `leaves` left out), and the ESSENTIAL canonical bones the motion or the figure lacks. A motion of the figure's own
/// kind maps every bone to the one of the same name.
pub fn bone_map<S: AsRef<str>, T: AsRef<str>>(
    source_names: &[S],
    target_names: &[T],
    kind: Option<&str>,
    leaves: &HashSet<String>,
) -> BoneMap {
    let t = tables();
    let tkind = target_kind(target_names).unwrap_or("");
    let kind: String = match kind {
        Some(k) => k.to_string(),
        None => source_kind(source_names).0.unwrap_or("").to_string(),
    };
    let mut out = BoneMap {
        source: (!kind.is_empty()).then(|| kind.clone()),
        target: (!tkind.is_empty()).then_some(tkind),
        ..BoneMap::default()
    };
    let tset: HashSet<&str> = target_names.iter().map(|n| n.as_ref()).collect();
    let empty = Table::default();
    let targets = t.target(tkind).unwrap_or(&empty);
    let mut canon: HashSet<String> = HashSet::new();
    let mut mapped: HashSet<String> = HashSet::new();
    if !tkind.is_empty() && kind == tkind {
        let table = t.source(&kind).expect("a figure kind is a source kind");
        for n in source_names.iter().map(|n| n.as_ref()) {
            if tset.contains(n) {
                if mapped.insert(n.to_string()) {
                    out.map.push((n.to_string(), n.to_string()));
                }
            } else if !leaves.contains(n) {
                out.unknown.push(n.to_string());
            }
            if let Some(c) = table.get(n) {
                canon.insert(c.to_string());
            }
        }
    } else {
        let table = t.keys(&kind).unwrap_or(&empty);
        for n in source_names.iter().map(|n| n.as_ref()) {
            let c = table.get(&normalize(n));
            let Some(c) = c.filter(|c| !canon.contains(*c)) else {
                if !leaves.contains(n) {
                    out.unknown.push(n.to_string());
                }
                continue;
            };
            canon.insert(c.to_string());
            if let Some(tb) = targets.get(c).filter(|tb| tset.contains(tb)) {
                out.map.push((n.to_string(), tb.to_string()));
            }
        }
    }
    out.missing = ESSENTIAL
        .iter()
        .copied()
        .filter(|c| !canon.contains(*c) || !targets.get(c).is_some_and(|tb| tset.contains(tb)))
        .collect();
    out
}

/// A figure bone of a mapping as Python compares it: a str, None, or anything else (equal to no table entry)
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Bone<'a> {
    Str(&'a str),
    None,
    Other,
}

/// canonical name -> (motion bone, figure bone) for the bones of a mapping (bone_map's "map", maybe edited by the
/// user) that the retargeting places by name: the up and left directions, the hip height, the reference pose.
/// `mapping`: its items, the motion bone a str or the name of its type (an error where its name is needed). Returns
/// (canonical name, index of the item), the first item of each.
pub fn canonical_pairs(
    mapping: &[(Result<&str, &str>, Bone)],
    source_kind: &str,
    target_kind: &str,
) -> crate::Result<Vec<(String, usize)>> {
    let t = tables();
    let empty = Table::default();
    let mut src = Table::default();
    for (k, v) in t.source(source_kind).unwrap_or(&empty).items() {
        src.insert(normalize(k), v.into());
    }
    let targets = t.target(target_kind).unwrap_or(&empty);
    let tgt = invert(targets);
    let mut out: Vec<(String, usize)> = Vec::new();
    for (i, (s, tb)) in mapping.iter().enumerate() {
        let found = match tb {
            Bone::Str(tb) => tgt.get(tb),
            _ => None,
        };
        let c = match found {
            Some(c) => c.to_string(),
            None => {
                let s = s.map_err(|ty| crate::Error::Type(format!("expected string or bytes-like object, got '{ty}'")))?;
                let Some(c) = src.get(&normalize(s)) else { continue };
                // Python's `TARGETS[...].get(c) != t`
                let same = match (targets.get(c), tb) {
                    (Some(a), Bone::Str(b)) => a == *b,
                    (None, Bone::None) => true,
                    _ => false,
                };
                if !same {
                    continue;
                }
                c.to_string()
            }
        };
        if !out.iter().any(|(k, _)| *k == c) {
            out.push((c, i));
        }
    }
    Ok(out)
}

/// (Bend, Twist) bones of the figure whose Bend `driven` (the mapping's figure bones) drives and whose Twist it does
/// not: the Bend's turn about the limb goes to the Twist.
pub fn twist_pairs(target_kind: &str, driven: &HashSet<String>) -> Vec<(String, String)> {
    let mut pairs: Vec<(String, String)> = find(&tables().twists, target_kind)
        .map(|t| t.items().map(|(b, tw)| (b.to_string(), tw.to_string())).collect())
        .unwrap_or_default();
    pairs.sort();
    pairs.retain(|(b, tw)| driven.contains(b) && !driven.contains(tw));
    pairs
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn names() {
        for name in ["mixamorig:LeftArm", "mixamorig1:LeftArm", "mixamorig12:LeftArm", "LeftArm", "mixamorigLeftArm",
            "mixamorig_LeftArm", "Armature|mixamorig:LeftArm", "left_arm", "MIXAMORIG٣_Left Arm"]
        {
            assert_eq!(normalize(name), "leftarm", "{name}");
        }
        assert_eq!(bare("a:b\nc:d"), "b\nc:d"); // the namespace is looked for in the first line only
        assert_eq!(normalize("mıxamorigHips"), "hips"); // re's "i" without case also matches "ı"
        for name in ["mixamorig:HeadTop_End", "mixamorig1:LeftHandIndex4", "LeftToe_End", "Bip01 L Finger0Nub",
            "x_END\n", "RIGHTHANDPINKY4"]
        {
            assert!(is_leaf(name), "{name}");
        }
        for name in ["lShldrBend", "mixamorig:LeftHandIndex3", "l_index3", "LeftFoot", "x_end\n\n", "LeftHandIndex44"] {
            assert!(!is_leaf(name), "{name}");
        }
    }

    #[test]
    fn tables_and_maps() {
        let t = tables();
        assert_eq!(t.source("mixamo").unwrap().items().count(), 6 + 16 + 30);
        assert_eq!(t.target("genesis38").unwrap().get("l_upperarm"), Some("lShldrBend"));
        assert_eq!(t.source("genesis38").unwrap().get("lShldrTwist"), Some("l_upperarm"));
        let mixamo: Vec<String> = t.source("mixamo").unwrap().items().map(|(k, _)| format!("mixamorig1:{k}")).collect();
        assert_eq!(source_kind(&mixamo), (Some("mixamo"), 52));
        let g9: Vec<&str> = t.target("genesis9").unwrap().items().map(|(k, _)| k).collect();
        assert_eq!(target_kind(&g9), Some("genesis9"));
        let m = bone_map(&mixamo, &g9, None, &HashSet::new());
        assert_eq!((m.source.as_deref(), m.target, m.unknown.len(), m.missing.len()), (Some("mixamo"), Some("genesis9"), 0, 0));
        assert_eq!(m.map.len(), 52);
        assert!(m.map.contains(&("mixamorig1:Spine2".into(), "spine3".into())));
        let none: [&str; 0] = [];
        assert_eq!(bone_map(&mixamo, &none, None, &HashSet::new()).missing, ESSENTIAL);
        let own = bone_map(&g9, &g9, None, &HashSet::new());
        assert_eq!(own.map.len(), g9.len());
        let driven: HashSet<String> = ["lShldrBend".to_string()].into();
        assert_eq!(twist_pairs("genesis38", &driven), [("lShldrBend".to_string(), "lShldrTwist".to_string())]);
        let items = [(Ok("mixamorig:LeftArm"), Bone::Str("lShldrBend")), (Ok("mixamorig:Hips"), Bone::Str("hip")), (Err("int"), Bone::Other)];
        assert!(canonical_pairs(&items[..2], "mixamo", "genesis38").unwrap() == [("l_upperarm".to_string(), 0), ("hip".to_string(), 1)]);
        assert!(canonical_pairs(&items, "mixamo", "genesis38").is_err());
    }
}
