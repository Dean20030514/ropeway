// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! A stick person with Genesis 9's bone names (plan item 14.1), a shirt on it, and the same person as a Genesis figure
//! to retarget motion to (plan item 27).

use crate::cube::{alone, bone_pose};
use crate::records::*;
use crate::{dict, list};
use dbb_format::num::{Float, Int, Num};
use dbb_format::record::{field, vec3};
use dbb_format::rotation::{self, Quat};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result, text};
use std::collections::{HashMap, HashSet};

/// finger -> depth (Z, cm) on the hand
pub const FINGERS: [(&str, f64); 4] = [("index", 2.4), ("mid", 0.8), ("ring", -0.8), ("pinky", -2.4)];
/// the person shirt's own bone l_cuff: its Z rotation in the shirt's pose
pub const CUFF_Z: f64 = 20.0;
/// SleeveFix: linear in l_forearm's Z rotation
pub const SLEEVE_FIX_KEYS: [[f64; 2]; 3] = [[-90.0, 1.0], [0.0, 0.0], [90.0, 1.0]];

/// left and right: the prefix of a side's bones, the sign of its X
pub(crate) const SIDES: [(&str, f64); 2] = [("l_", 1.0), ("r_", -1.0)];
const NO_TURN: Quat = [Float(1.0), Float(0.0), Float(0.0), Float(0.0)];

/// A bone of the stick person; places as Python's numbers (whole ones are ints)
#[derive(Clone, Debug)]
pub struct PersonBone {
    pub name: String,
    pub parent: Option<String>,
    pub center: [Num; 3],
    pub end: [Num; 3],
    pub order: &'static str,
}

/// The stick person: the Genesis 9 bones Ropeway's Rigify rig follows (rigify_rig.plan), 172 cm tall in a T pose, facing
/// +Z with its left side at +X; each bone twists about the axis it points along (the first of its rotation order).
pub fn person_bones() -> Vec<PersonBone> {
    let i3 = |v: [i64; 3]| v.map(Int);
    let mut bones = Vec::new();
    let mut middle = |name: &str, parent: Option<&str>, y0: i64, y1: i64| {
        let (center, end) = (i3([0, y0, 0]), i3([0, y1, 0]));
        bones.push(PersonBone { name: name.into(), parent: parent.map(Into::into), center, end, order: "YZX" });
    };
    middle("hip", None, 100, 105);
    middle("pelvis", Some("hip"), 100, 92);
    let mut parent = "hip";
    for (name, y0, y1) in [
        ("spine1", 105, 115), ("spine2", 115, 125), ("spine3", 125, 135), ("spine4", 135, 145), ("neck1", 148, 153),
        ("neck2", 153, 158), ("head", 158, 172),
    ] {
        middle(name, Some(parent), y0, y1);
        parent = name;
    }
    for (p, s) in SIDES {
        let mut add = |name: &str, parent: &str, c: [Num; 3], e: [Num; 3], order: &'static str| {
            let shared = parent == "spine4" || parent == "pelvis";
            let side = |v: [Num; 3]| [s * v[0], v[1], v[2]];
            bones.push(PersonBone {
                name: format!("{p}{name}"),
                parent: Some(if shared { parent.to_string() } else { format!("{p}{parent}") }),
                center: side(c),
                end: side(e),
                order,
            });
        };
        add("shoulder", "spine4", i3([3, 143, 0]), i3([16, 143, 0]), "XYZ");
        add("upperarm", "shoulder", i3([16, 143, 0]), i3([44, 143, 0]), "XYZ");
        add("forearm", "upperarm", i3([44, 143, 0]), i3([70, 143, 0]), "XYZ");
        add("hand", "forearm", i3([70, 143, 0]), i3([78, 143, 0]), "XYZ");
        for (f, z) in FINGERS {
            let z = Float(z);
            add(&format!("{f}metacarpal"), "hand", [Int(71), Int(143), z], [Int(79), Int(143), z], "XYZ");
            let (mut x, mut parent) = (80.0, format!("{f}metacarpal"));
            for (j, length) in [(1, 4.0), (2, 3.0), (3, 2.0)] {
                let name = format!("{f}{j}");
                add(&name, &parent, [Float(x), Int(143), z], [Float(x + length), Int(143), z], "XYZ");
                x += length;
                parent = name;
            }
        }
        add("thumb1", "hand", [Int(71), Int(142), Float(3.5)], i3([74, 141, 6]), "XYZ");
        add("thumb2", "thumb1", i3([74, 141, 6]), [Int(76), Float(140.5), Int(8)], "XYZ");
        add("thumb3", "thumb2", [Int(76), Float(140.5), Int(8)], [Float(77.5), Int(140), Float(9.5)], "XYZ");
        add("thigh", "pelvis", i3([10, 95, 0]), i3([10, 52, 0]), "YZX");
        add("shin", "thigh", i3([10, 52, 0]), i3([10, 9, 0]), "YZX");
        add("foot", "shin", i3([10, 9, 0]), i3([10, 2, 12]), "ZYX");
        add("toes", "foot", i3([10, 2, 12]), i3([10, 2, 18]), "ZYX");
    }
    bones
}

/// A Bone record, its places as floats
pub fn bone(name: &str, parent: Option<&str>, center: [Num; 3], end: [Num; 3], order: &str, orientation: Quat) -> Value {
    dict! {
        "name" => name, "label" => name, "parent" => parent, "center" => center.map(Num::f), "end" => end.map(Num::f),
        "orientation" => orientation.map(Num::f), "rotation_order" => order, "inherits_scale" => true,
    }
}

/// Pose channels of `skeleton` with their world matrices: bone -> Daz rotation (degrees) in `rotations`, the rest at
/// rest.
pub fn posed(skeleton: &Value, rotations: Option<&Value>) -> Result<Value> {
    let rest = [0.0, 0.0, 0.0];
    let mut channels = Vec::new();
    for b in list_of(skeleton)? {
        let name = at_str(b, "name")?;
        let rotation = rotations.and_then(|r| r.get(name)).map_or_else(|| rest.value(), Value::clone);
        channels.push(bone_pose(name, rotation, rest, [1.0, 1.0, 1.0], 1.0));
    }
    let mut channels = Value::List(channels);
    let world = world_matrices(skeleton, &channels, None, None)?;
    set_world(&mut channels, &world)?;
    Ok(channels)
}

/// A stick person with Genesis 9's bone names (plan item 14.1: Ropeway's Rigify rig on generated data): a strip 1 cm wide
/// along each bone, weighted to it; no morphs or controls; at rest, or posed by `rotations` (bone -> Daz rotation
/// channels, degrees).
pub fn person_figure(rotations: Option<&Value>) -> Result<Value> {
    let bones = person_bones();
    let of = |b: &PersonBone| bone(&b.name, b.parent.as_deref(), b.center, b.end, b.order, NO_TURN);
    stick_figure(Value::List(bones.iter().map(of).collect()), "StickPerson", "Stick Person", rotations)
}

/// A figure record whose mesh is a strip 1 cm wide along each bone of `skeleton`, weighted to it.
pub fn stick_figure(skeleton: Value, id: &str, label: &str, rotations: Option<&Value>) -> Result<Value> {
    let (mut vertices, mut faces, mut weights) = (Vec::new(), Vec::new(), Dict::new());
    for b in list_of(&skeleton)? {
        let (c, e) = (vec3(field(b, "center")?)?, vec3(field(b, "end")?)?);
        let across = if (c[2] - e[2]).abs() < 1e-9 { [0.0, 0.0, 0.5] } else { [0.0, 0.5, 0.0] };
        let k = vertices.len();
        for (p, sign) in [(c, 1), (e, 1), (e, -1), (c, -1)] {
            vertices.push(std::array::from_fn::<Num, 3, _>(|i| p[i] + Int(sign) * across[i]));
        }
        faces.push([k, k + 1, k + 2, k + 3]);
        weights.insert(at_str(b, "name")?, [0, 1, 2, 3].map(|i| (k + i, 1.0)).value());
    }
    let count = vertices.len();
    let pose = posed(&skeleton, rotations)?;
    Ok(dict! {
        "id" => id, "type" => "figure", "name" => id, "label" => label, "parent" => Value::Null,
        "conform_target" => Value::Null, "graft" => Value::Null,
        "source" => source(id, count),
        "world_matrix" => identity(),
        "node" => node(),
        "mesh" => mesh(vertices.value(), faces.value(), "Body", 1, 2)?,
        "materials" => [material("Skin", "PBRSkin", [0.8, 0.6, 0.5])],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => weights },
        "pose" => pose,
        "morphs" => list![], "controls" => list![], "driven_channels" => list![], "offset_channels" => list![],
        "driven_pivots" => list![],
    })
}

/// The Object.node of a figure at the origin
pub(crate) fn node() -> Value {
    dict! { "center" => [0.0, 0.0, 0.0], "orientation" => [1.0, 0.0, 0.0, 0.0], "rotation_order" => "XYZ" }
}

/// Rings of four vertices and the tubes between them
#[derive(Default)]
struct Tubes {
    vertices: Vec<[f64; 3]>,
    faces: Vec<[usize; 4]>,
    weights: Dict,
}

impl Tubes {
    /// Four vertices weighted `w` (bone, weight); the first one's index
    fn ring(&mut self, points: [[f64; 3]; 4], w: &[(String, f64)]) -> Result<usize> {
        let k = self.vertices.len();
        self.vertices.extend(points);
        for (bone, x) in w {
            if !self.weights.contains(bone) {
                self.weights.insert(bone.as_str(), list![]);
            }
            let Some(Value::List(l)) = self.weights.get_mut(bone) else { return Err(Error::Key(bone.clone())) };
            l.extend([0, 1, 2, 3].map(|i| (k + i, *x).value()));
        }
        Ok(k)
    }

    fn tube(&mut self, rings: &[usize]) {
        for r in rings.windows(2) {
            let (a, b) = (r[0], r[1]);
            self.faces.extend([0, 1, 2, 3].map(|i| [a + i, a + (i + 1) % 4, b + (i + 1) % 4, b + i]));
        }
    }
}

/// A shirt fitted to the stick person: a tube around the spine and a sleeve along each arm, blended across the joints,
/// with a bone of its own at the left cuff, `l_cuff` (turned CUFF_Z degrees about Z in the pose), and a corrective
/// SleeveFix on the left elbow that reads the person's l_forearm. Its bones posed as the person's are by `rotations`
/// ([`person_figure`]).
pub fn person_shirt(rotations: Option<&Value>) -> Result<Value> {
    let person = person_figure(None)?;
    let mut t = Tubes::default();
    let one = |bone: &str| vec![(bone.to_string(), 1.0)];
    let half = |a: &str, b: &str| vec![(a.to_string(), 0.5), (b.to_string(), 0.5)];
    let mut spine = Vec::new();
    for (y, w) in [
        (105.0, one("spine1")),
        (115.0, half("spine1", "spine2")),
        (125.0, half("spine2", "spine3")),
        (135.0, half("spine3", "spine4")),
        (143.0, one("spine4")),
    ] {
        let corners = [(-13.0, -9.0), (13.0, -9.0), (13.0, 9.0), (-13.0, 9.0)];
        spine.push(t.ring(corners.map(|(x, z)| [x, y, z]), &w)?);
    }
    t.tube(&spine);
    let mut elbow = 0;
    for (p, s) in SIDES {
        let (upper, fore) = (format!("{p}upperarm"), format!("{p}forearm"));
        let mut stations = vec![
            (16.0, half(&format!("{p}shoulder"), &upper)), (30.0, one(&upper)), (44.0, half(&upper, &fore)),
            (57.0, one(&fore)),
        ];
        if p == "l_" {
            stations.push((66.0, one("l_cuff")));
        }
        let mut sleeve = Vec::new();
        for (x, w) in stations {
            let corners = [(139.0, -4.0), (147.0, -4.0), (147.0, 4.0), (139.0, 4.0)];
            sleeve.push(t.ring(corners.map(|(y, z)| [s * x, y, z]), &w)?);
        }
        t.tube(&sleeve);
        if p == "l_" {
            elbow = sleeve[2];
        }
    }
    let used = |name: &str| match name.strip_prefix("l_").or(name.strip_prefix("r_")) {
        Some(rest) => ["shoulder", "upperarm", "forearm"].contains(&rest),
        None => ["hip", "spine1", "spine2", "spine3", "spine4"].contains(&name),
    };
    let mut skeleton = Vec::new();
    for b in at_list(&person, "skeleton")? {
        if used(at_str(b, "name")?) {
            skeleton.push(b.clone());
        }
    }
    let cuff = [[60, 143, 0], [68, 143, 0]].map(|v| v.map(Int));
    skeleton.push(bone("l_cuff", Some("l_forearm"), cuff[0], cuff[1], "XYZ", NO_TURN));
    let skeleton = Value::List(skeleton);
    let no_rotations = dict! {};
    let own = dict! { "l_cuff" => [0.0, 0.0, CUFF_Z] };
    let pose = posed(&skeleton, Some(&merged(rotations.unwrap_or(&no_rotations), Some(&own))?))?;
    Ok(dict! {
        "id" => "PersonShirt", "type" => "figure", "name" => "PersonShirt", "label" => "Person Shirt",
        "parent" => "StickPerson", "conform_target" => "StickPerson", "graft" => Value::Null,
        "source" => source("PersonShirt", t.vertices.len()),
        "world_matrix" => identity(),
        "mesh" => mesh(t.vertices.value(), t.faces.value(), "Shirt", 1, 2)?,
        "materials" => [material("Cloth", "Iray Uber", [0.2, 0.5, 0.2])],
        "skeleton" => skeleton,
        "skin" => dict! { "method" => "linear", "weights" => t.weights },
        "pose" => pose,
        "morphs" => [morph("SleeveFix", "Sleeve Fix", TESTS, "corrective", [0.0, 1.0],
                           [0, 1, 2, 3].map(|i| (elbow + i, 0.0, 1.5, 0.0)), Some("SleeveFix:Value"))],
        "controls" => [ctl("SleeveFix:Value", "Sleeve Fix", 0.0, 0.0, 1.0, true,
            [spline(bone_source("l_forearm", "z"), &SLEEVE_FIX_KEYS, "linear")], TESTS, false)],
        "driven_channels" => list![], "offset_channels" => list![], "driven_pivots" => list![],
    })
}

/// (manifest, objects): the stick person, and with `shirt` the shirt on it, posed by `rotations` ([`person_figure`]).
pub fn person_package(shirt: bool, rotations: Option<&Value>) -> Result<Package> {
    let mut objects = vec![person_figure(rotations)?];
    if shirt {
        objects.push(person_shirt(rotations)?);
    }
    package_of(objects)
}

/// (manifest, objects) with only the person shirt, fitted to the stick person, which the package does not carry.
pub fn person_shirt_alone_package() -> Result<Package> {
    alone(person_shirt(None)?, &person_figure(None)?)
}

// ------------------------------------------------------------------ Genesis people to retarget to (plan item 27)

/// degrees the A-pose people's upper arms hang below the horizontal (Genesis 9 rests at about 47)
pub const A_POSE_ARM: f64 = 45.0;
/// degrees their thighs spread out from the vertical
pub const A_POSE_LEG: f64 = 4.0;
pub const G38_MIDDLE: [(&str, &str); 9] = [
    ("hip", "hip"), ("pelvis", "pelvis"), ("spine1", "abdomenLower"), ("spine2", "abdomenUpper"),
    ("spine3", "chestLower"), ("spine4", "chestUpper"), ("neck1", "neckLower"), ("neck2", "neckUpper"),
    ("head", "head"),
];
pub const G38_SIDE: [(&str, &str); 9] = [
    ("shoulder", "Collar"), ("hand", "Hand"), ("shin", "Shin"), ("foot", "Foot"), ("toes", "Toe"),
    ("indexmetacarpal", "Carpal1"), ("midmetacarpal", "Carpal2"), ("ringmetacarpal", "Carpal3"),
    ("pinkymetacarpal", "Carpal4"),
];
/// split in two halves, the Twist the Bend's child
pub const G38_SPLIT: [(&str, (&str, &str)); 3] = [
    ("upperarm", ("ShldrBend", "ShldrTwist")), ("forearm", ("ForearmBend", "ForearmTwist")),
    ("thigh", ("ThighBend", "ThighTwist")),
];

fn get<T: Copy>(table: &[(&str, T)], key: &str) -> Option<T> {
    table.iter().find(|(k, _)| *k == key).map(|&(_, v)| v)
}

/// Genesis 8's name of a bone that is not split
pub fn g38_name(name: &str) -> Result<String> {
    if let Some(n) = get(&G38_MIDDLE, name) {
        return Ok(n.to_string());
    }
    let (Some(side), Some(rest)) = (name.get(..1), name.get(2..)) else { return Err(Error::Key(name.to_string())) };
    if let Some(n) = get(&G38_SIDE, rest) {
        return Ok(format!("{side}{n}"));
    }
    for (finger, label) in [("thumb", "Thumb"), ("index", "Index"), ("mid", "Mid"), ("ring", "Ring"), ("pinky", "Pinky")] {
        if let Some(joint) = rest.strip_prefix(finger) {
            return Ok(format!("{side}{label}{joint}"));
        }
    }
    Err(Error::Key(name.to_string()))
}

/// The bone `root` and every bone below it, of (name, parent) pairs
pub fn descendants(bones: &[(&str, Option<&str>)], root: &str) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut seen = HashSet::new();
    let mut todo = vec![root.to_string()];
    while let Some(n) = todo.pop() {
        todo.extend(bones.iter().filter(|(_, parent)| *parent == Some(n.as_str())).map(|(name, _)| name.to_string()));
        if seen.insert(n.clone()) {
            out.push(n);
        }
    }
    out
}

/// The stick person ([`person_figure`]) as a Genesis figure for retargeting (plan item 27): with `a_pose` each arm hangs
/// A_POSE_ARM degrees below the horizontal (turned about its upper arm's centre) and each leg spreads A_POSE_LEG degrees
/// (about its thigh's centre), as Genesis rests; the turned bones' orientations turn with them, so their twist axes stay
/// along the limbs, as Genesis's do. Kind "genesis9" keeps Genesis 9's names; "genesis38" takes Genesis 8's (and 3's):
/// its upper arms, forearms and thighs split into a Bend half and a Twist half (G38_SPLIT), the Twist the Bend's child
/// and the parent of what hung from the whole bone.
pub fn genesis_person(kind: &str, a_pose: bool) -> Result<Value> {
    let mut bones: Vec<(PersonBone, Quat)> = person_bones().into_iter().map(|b| (b, NO_TURN)).collect();
    let tree = bones.clone();
    let tree: Vec<(&str, Option<&str>)> = tree.iter().map(|(b, _)| (b.name.as_str(), b.parent.as_deref())).collect();
    let centers: HashMap<String, [Num; 3]> = bones.iter().map(|(b, _)| (b.name.clone(), b.center)).collect();
    if a_pose {
        let mut turn: HashMap<String, (Quat, [Num; 3])> = HashMap::new();
        for (p, s) in SIDES {
            for (root, degrees) in [("upperarm", -s * A_POSE_ARM), ("thigh", s * A_POSE_LEG)] {
                let root = format!("{p}{root}");
                let q = rotation::axis_angle_quat(2, Float(degrees))?; // about Z
                turn.extend(descendants(&tree, &root).into_iter().map(|n| (n, (q, centers[&root]))));
            }
        }
        for (b, orientation) in &mut bones {
            let Some(&(q, pivot)) = turn.get(&b.name) else { continue };
            let moved = |p: [Num; 3]| {
                let d = rotation::rotate_vector(q, std::array::from_fn(|i| p[i] - pivot[i]));
                std::array::from_fn(|i| pivot[i] + d[i])
            };
            (b.center, b.end, *orientation) = (moved(b.center), moved(b.end), q);
        }
    }
    if kind == "genesis9" {
        let of = |(b, q): &(PersonBone, Quat)| bone(&b.name, b.parent.as_deref(), b.center, b.end, b.order, *q);
        return stick_figure(Value::List(bones.iter().map(of).collect()), "Genesis9Person", "Genesis 9 Person", None);
    }
    if kind != "genesis38" {
        return Err(Error::Value(format!("unknown kind {}", text::repr_str(kind))));
    }
    let (mut skeleton, mut renamed) = (Vec::new(), HashMap::<String, String>::new());
    for (b, q) in &bones {
        let parent = b.parent.as_ref().map(|p| renamed.get(p).unwrap_or(p).clone());
        let side = b.name.strip_prefix("l_").or(b.name.strip_prefix("r_"));
        let new = match side.and_then(|rest| get(&G38_SPLIT, rest)) {
            Some((bend, twist)) => {
                let (bend, twist) = (format!("{}{bend}", &b.name[..1]), format!("{}{twist}", &b.name[..1]));
                let mid = std::array::from_fn(|i| Float((b.center[i] + b.end[i]).f() / 2.0));
                skeleton.push(bone(&bend, parent.as_deref(), b.center, mid, b.order, *q));
                skeleton.push(bone(&twist, Some(&bend), mid, b.end, b.order, *q));
                twist
            }
            None => {
                let name = g38_name(&b.name)?;
                skeleton.push(bone(&name, parent.as_deref(), b.center, b.end, b.order, *q));
                name
            }
        };
        renamed.insert(b.name.clone(), new);
    }
    stick_figure(Value::List(skeleton), "Genesis8Person", "Genesis 8 Person", None)
}

/// (manifest, objects) with `genesis_person(kind, a_pose)` alone.
pub fn genesis_person_package(kind: &str, a_pose: bool) -> Result<Package> {
    package_of(vec![genesis_person(kind, a_pose)?])
}
