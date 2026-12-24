// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Motion to retarget (plan item 27): a Mixamo-named skeleton, random motion for it, and the BVH file of both.

use crate::person::{SIDES, person_bones};
use crate::records::*;
use crate::rng::Random;
use crate::{dict, list};
use dbb_format::num::{self, Float, Num, PI, fixed};
use dbb_format::record::{field, items, numbers, vec3};
use dbb_format::rotation::{self, Order, Quat};
use dbb_format::value::{Dict, Value};
use dbb_format::{Error, Result};
use std::collections::HashMap;

pub const MOTION_FPS: f64 = 30.0;
pub const MOTION_FRAMES: i64 = 24;
/// the motion's skeleton against the stick person (its hips 108 cm high: hip-height ratio 1 / 1.08)
pub const MOTION_SIZE: f64 = 1.08;
/// the rotation channels as written (Zrotation Xrotation Yrotation, as Mixamo's and CMU's files)
pub const BVH_ORDER: &str = "ZXY";
/// what Mixamo's files put before each name
pub const MIXAMO_PREFIX: &str = "mixamorig:";
/// (Mixamo's name, its parent, the stick person's bone)
pub const MIXAMO_MIDDLE: [(&str, Option<&str>, &str); 6] = [
    ("Hips", None, "hip"), ("Spine", Some("Hips"), "spine1"), ("Spine1", Some("Spine"), "spine2"),
    ("Spine2", Some("Spine1"), "spine3"), ("Neck", Some("Spine2"), "neck1"), ("Head", Some("Neck"), "head"),
];
pub const MIXAMO_SIDE: [(&str, &str, &str); 8] = [
    ("Shoulder", "Spine2", "shoulder"), ("Arm", "Shoulder", "upperarm"), ("ForeArm", "Arm", "forearm"),
    ("Hand", "ForeArm", "hand"), ("UpLeg", "Hips", "thigh"), ("Leg", "UpLeg", "shin"), ("Foot", "Leg", "foot"),
    ("ToeBase", "Foot", "toes"),
];
pub const MIXAMO_FINGERS: [(&str, &str); 5] =
    [("Thumb", "thumb"), ("Index", "index"), ("Middle", "mid"), ("Ring", "ring"), ("Pinky", "pinky")];

/// A joint of the Mixamo skeleton at the stick person's size
struct Joint {
    name: String,
    parent: Option<String>,
    at: [Num; 3],
    /// the end of the last joint of a chain
    end: Option<[Num; 3]>,
}

/// The joints of a Mixamo skeleton, parents first
fn joints() -> Vec<Joint> {
    let bones = person_bones();
    let person = |name: &str| bones.iter().find(|b| b.name == name).expect("a bone of the stick person");
    let joint = |name: &str, parent: Option<String>, bone: &str, last: bool| {
        let b = person(bone);
        Joint { name: name.into(), parent, at: b.center, end: last.then_some(b.end) }
    };
    let mut out = Vec::new();
    for (name, parent, bone) in MIXAMO_MIDDLE {
        out.push(joint(name, parent.map(Into::into), bone, name == "Head"));
    }
    for (side, p) in [("Left", SIDES[0].0), ("Right", SIDES[1].0)] {
        for (name, parent, bone) in MIXAMO_SIDE {
            let shared = parent == "Spine2" || parent == "Hips";
            let parent = if shared { parent.to_string() } else { format!("{side}{parent}") };
            out.push(joint(&format!("{side}{name}"), Some(parent), &format!("{p}{bone}"), name == "ToeBase"));
        }
        for (finger, bone) in MIXAMO_FINGERS {
            let mut parent = format!("{side}Hand");
            for j in 1..=3 {
                let name = format!("{side}Hand{finger}{j}");
                out.push(joint(&name, Some(parent), &format!("{p}{bone}{j}"), j == 3));
                parent = name;
            }
        }
    }
    out
}

/// A Mixamo-named skeleton in a T pose, the stick person's (T pose, 172 cm) scaled by `size`: [{name, parent, offset (cm
/// from the parent's joint; the root's from the origin), end (an End Site's offset, or None)}], parents first. Its
/// joints sit at the stick person's bone centres (Mixamo's three spine joints at spine1-3), the fingers' and the head's
/// and toes' ends at their last bones' ends.
pub fn mixamo_skeleton(prefix: &str, size: Num) -> Value {
    let joints = joints();
    let sized = |p: [Num; 3]| p.map(|v| size * v);
    let at: HashMap<&str, [Num; 3]> = joints.iter().map(|j| (j.name.as_str(), sized(j.at))).collect();
    let less = |a: [Num; 3], b: [Num; 3]| -> [Num; 3] { std::array::from_fn(|i| a[i] - b[i]) };
    let of = |j: &Joint| {
        let here = at[j.name.as_str()];
        let origin = j.parent.as_ref().map_or([Float(0.0); 3], |p| at[p.as_str()]);
        dict! {
            "name" => format!("{prefix}{}", j.name),
            "parent" => j.parent.as_ref().map(|p| format!("{prefix}{p}")),
            "offset" => less(here, origin),
            "end" => j.end.map(|e| less(sized(e), here)),
        }
    };
    joints.iter().map(of).collect::<Vec<_>>().value()
}

/// How [`random_motion`] moves
#[derive(Clone, Copy, Debug)]
pub struct Motion {
    pub frames: i64,
    /// degrees at most of a joint's channel
    pub amplitude: f64,
    /// cm the root walks forward (+Z)
    pub walk: f64,
}

impl Default for Motion {
    fn default() -> Motion {
        Motion { frames: MOTION_FRAMES, amplitude: 35.0, walk: 40.0 }
    }
}

/// Smooth random motion for `skeleton` ([`mixamo_skeleton`]): per frame {"root": the root joint's position (cm),
/// "rotations": joint -> rotation channels [x, y, z] (degrees)}. Each channel is a sum of two sines of up to
/// `amplitude` degrees (the root: up to 30 degrees); the root sways, bobs and walks `walk` cm forward (+Z).
pub fn random_motion(skeleton: &Value, rng: &mut Random, how: Motion) -> Result<Value> {
    let joints = list_of(skeleton)?;
    // per joint, per axis, two sines: amplitude, turns over the motion, phase
    let mut waves: Vec<(&str, [[[f64; 3]; 2]; 3])> = Vec::new();
    for j in joints {
        let a = if field(j, "parent")?.is_null() { 30.0 } else { how.amplitude };
        let mut w = [[[0.0; 3]; 2]; 3];
        for sine in w.iter_mut().flatten() {
            *sine = [rng.uniform(-a, a), rng.uniform(0.5, 2.0), rng.uniform(0.0, 2.0 * PI)];
        }
        waves.push((at_str(j, "name")?, w));
    }
    let root = joints.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
    let start = vec3(field(root, "offset")?)?;
    let mut sway = [[0.0; 2]; 2];
    for s in &mut sway {
        *s = [rng.uniform(5.0, 15.0), rng.uniform(0.0, 2.0 * PI)];
    }
    let mut out = Vec::new();
    for f in 0..how.frames {
        let t = f as f64 / (how.frames - 1).max(1) as f64;
        let mut rotations = Dict::new();
        for (name, w) in &waves {
            let mut angles = [0.0; 3];
            for (angle, sines) in angles.iter_mut().zip(w) {
                let mut parts = [0.0; 2];
                for (part, [a, k, ph]) in parts.iter_mut().zip(sines) {
                    *part = a * 0.5 * num::sin(2.0 * PI * k * t + ph)?;
                }
                *angle = num::sum_f(parts);
            }
            rotations.insert(*name, angles.value());
        }
        let position = [
            start[0] + sway[0][0] * num::sin(2.0 * PI * t + sway[0][1])?,
            start[1] + 0.3 * sway[1][0] * num::sin(4.0 * PI * t + sway[1][1])?,
            start[2] + how.walk * t,
        ];
        out.push(dict! { "root" => position, "rotations" => rotations });
    }
    Ok(Value::List(out))
}

/// `f"{v:.6f}"` of each number, a space between
fn row(values: &[Num]) -> String {
    values.iter().map(|v| fixed(v.f(), 6)).collect::<Vec<_>>().join(" ")
}

/// A skeleton with the joints below each joint
struct Tree<'a> {
    root: &'a Value,
    children: HashMap<&'a str, Vec<&'a Value>>,
}

impl<'a> Tree<'a> {
    fn new(skeleton: &'a Value) -> Result<Tree<'a>> {
        let joints = list_of(skeleton)?;
        let mut children: HashMap<&str, Vec<&Value>> = HashMap::new();
        for j in joints {
            if let Some(parent) = field(j, "parent")?.as_str() {
                children.entry(parent).or_default().push(j);
            }
        }
        let root = joints.first().ok_or_else(|| Error::Index("list index out of range".into()))?;
        Ok(Tree { root, children })
    }

    fn below(&self, name: &str) -> &[&'a Value] {
        self.children.get(name).map_or(&[], Vec::as_slice)
    }

    /// The HIERARCHY lines of `joint` and those below it, their names added to `order` as written
    fn write(
        &self, joint: &'a Value, depth: usize, channels: &str, lines: &mut Vec<String>, order: &mut Vec<&'a str>,
    ) -> Result<()> {
        let pad = "\t".repeat(depth);
        let name = at_str(joint, "name")?;
        let root = field(joint, "parent")?.is_null();
        lines.push(format!("{pad}{} {name}", if root { "ROOT" } else { "JOINT" }));
        lines.push(format!("{pad}{{"));
        lines.push(format!("{pad}\tOFFSET {}", row(&numbers(field(joint, "offset")?)?)));
        lines.push(if root {
            format!("{pad}\tCHANNELS 6 Xposition Yposition Zposition {channels}")
        } else {
            format!("{pad}\tCHANNELS 3 {channels}")
        });
        order.push(name);
        for c in self.below(name) {
            self.write(c, depth + 1, channels, lines, order)?;
        }
        let end = field(joint, "end")?;
        if !end.is_null() {
            lines.extend([
                format!("{pad}\tEnd Site"),
                format!("{pad}\t{{"),
                format!("{pad}\t\tOFFSET {}", row(&numbers(end)?)),
                format!("{pad}\t}}"),
            ]);
        }
        lines.push(format!("{pad}}}"));
        Ok(())
    }
}

/// `"XYZ".index(a)` for each letter of a rotation order
fn axes_of(order: &str) -> Result<Vec<usize>> {
    let at = |a: char| "XYZ".find(a).ok_or_else(|| Error::Value("substring not found".into()));
    order.chars().map(at).collect()
}

/// A BVH file of `skeleton` ([`mixamo_skeleton`]) playing `motion` ([`random_motion`]): the root with 6 channels (its
/// position absolute, as Mixamo's files have it), the other joints with 3, rotation channels in `order`.
pub fn bvh_text(skeleton: &Value, motion: &Value, fps: Num, order: &str) -> Result<String> {
    let tree = Tree::new(skeleton)?;
    let channels = order.chars().map(|a| format!("{a}rotation")).collect::<Vec<_>>().join(" ");
    let axes = axes_of(order)?;
    let (mut lines, mut joints) = (vec!["HIERARCHY".to_string()], Vec::new());
    tree.write(tree.root, 0, &channels, &mut lines, &mut joints)?;
    let frames = list_of(motion)?;
    let time = Float(1.0).div(fps)?.f();
    lines.extend(["MOTION".into(), format!("Frames: {}", frames.len()), format!("Frame Time: {}", fixed(time, 8))]);
    for f in frames {
        let mut values = numbers(field(f, "root")?)?;
        for name in &joints {
            let r = field(field(f, "rotations")?, name)?;
            let r = vec3(r)?;
            values.extend(axes.iter().map(|&a| r[a]));
        }
        lines.push(row(&values));
    }
    Ok(lines.join("\n") + "\n")
}

/// What a BVH frame ([`random_motion`]) puts each joint at: joint -> (rotation, position): its rotation against the rest
/// pose (a Hamilton quaternion, the file's axes: Daz's, Y up) and its joint's position (cm). A BVH joint turns about its
/// own joint with axes parallel to the file's at rest; the channels apply last-written first.
pub fn bvh_pose(skeleton: &Value, frame: &Value, order: &str) -> Result<Value> {
    let applied: String = order.chars().rev().collect();
    let applied = Order::parse(&applied).ok_or_else(|| Error::Value(format!("unknown rotation order {applied:?}")))?;
    let mut done: HashMap<&str, (Quat, [Num; 3])> = HashMap::new();
    let mut out = Dict::new();
    for j in list_of(skeleton)? {
        let name = at_str(j, "name")?;
        let local = rotation::channel_rotation(&numbers(field(field(frame, "rotations")?, name)?)?, applied)?;
        let (turn, at) = match field(j, "parent")?.as_str() {
            None => (local, vec3(&Value::List(items(field(frame, "root")?)?))?),
            Some(parent) => {
                let &(pq, pp) = done.get(parent).ok_or_else(|| Error::Key(parent.to_string()))?;
                let d = rotation::rotate_vector(pq, vec3(field(j, "offset")?)?);
                (rotation::quat_mul(pq, local), std::array::from_fn(|i| pp[i] + d[i]))
            }
        };
        done.insert(name, (turn, at));
        out.insert(name, list![turn, at]);
    }
    Ok(Value::Dict(out))
}
