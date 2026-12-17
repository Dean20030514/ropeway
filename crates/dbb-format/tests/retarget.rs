// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Plan item 27's bone name tables on synth's skeletons and on hand-written name lists. (was tests/test_retarget.py)

use dbb_format::retarget::{self as T, BoneMap, Bone};
use std::collections::{HashMap, HashSet};

/// `[b["name"] for b in synth.genesis_person("genesis9")["skeleton"]]` (src/dbb_format/synth.py)
const G9: &[&str] = &[
    "hip", "pelvis", "spine1", "spine2", "spine3", "spine4", "neck1", "neck2", "head", "l_shoulder", "l_upperarm",
    "l_forearm", "l_hand", "l_indexmetacarpal", "l_index1", "l_index2", "l_index3", "l_midmetacarpal", "l_mid1",
    "l_mid2", "l_mid3", "l_ringmetacarpal", "l_ring1", "l_ring2", "l_ring3", "l_pinkymetacarpal", "l_pinky1",
    "l_pinky2", "l_pinky3", "l_thumb1", "l_thumb2", "l_thumb3", "l_thigh", "l_shin", "l_foot", "l_toes", "r_shoulder",
    "r_upperarm", "r_forearm", "r_hand", "r_indexmetacarpal", "r_index1", "r_index2", "r_index3", "r_midmetacarpal",
    "r_mid1", "r_mid2", "r_mid3", "r_ringmetacarpal", "r_ring1", "r_ring2", "r_ring3", "r_pinkymetacarpal", "r_pinky1",
    "r_pinky2", "r_pinky3", "r_thumb1", "r_thumb2", "r_thumb3", "r_thigh", "r_shin", "r_foot", "r_toes",
];

/// `[b["name"] for b in synth.genesis_person("genesis38")["skeleton"]]` (src/dbb_format/synth.py)
const G38: &[&str] = &[
    "hip", "pelvis", "abdomenLower", "abdomenUpper", "chestLower", "chestUpper", "neckLower", "neckUpper", "head",
    "lCollar", "lShldrBend", "lShldrTwist", "lForearmBend", "lForearmTwist", "lHand", "lCarpal1", "lIndex1", "lIndex2",
    "lIndex3", "lCarpal2", "lMid1", "lMid2", "lMid3", "lCarpal3", "lRing1", "lRing2", "lRing3", "lCarpal4", "lPinky1",
    "lPinky2", "lPinky3", "lThumb1", "lThumb2", "lThumb3", "lThighBend", "lThighTwist", "lShin", "lFoot", "lToe",
    "rCollar", "rShldrBend", "rShldrTwist", "rForearmBend", "rForearmTwist", "rHand", "rCarpal1", "rIndex1", "rIndex2",
    "rIndex3", "rCarpal2", "rMid1", "rMid2", "rMid3", "rCarpal3", "rRing1", "rRing2", "rRing3", "rCarpal4", "rPinky1",
    "rPinky2", "rPinky3", "rThumb1", "rThumb2", "rThumb3", "rThighBend", "rThighTwist", "rShin", "rFoot", "rToe",
];

/// `[j["name"] for j in synth.mixamo_skeleton("")]` (src/dbb_format/synth.py); `mixamo_skeleton(prefix)` names its
/// joints prefix + these, its default prefix is "mixamorig:"
const MIXAMO: &[&str] = &[
    "Hips", "Spine", "Spine1", "Spine2", "Neck", "Head", "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
    "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "LeftHandThumb1", "LeftHandThumb2", "LeftHandThumb3",
    "LeftHandIndex1", "LeftHandIndex2", "LeftHandIndex3", "LeftHandMiddle1", "LeftHandMiddle2", "LeftHandMiddle3",
    "LeftHandRing1", "LeftHandRing2", "LeftHandRing3", "LeftHandPinky1", "LeftHandPinky2", "LeftHandPinky3",
    "RightShoulder", "RightArm", "RightForeArm", "RightHand", "RightUpLeg", "RightLeg", "RightFoot", "RightToeBase",
    "RightHandThumb1", "RightHandThumb2", "RightHandThumb3", "RightHandIndex1", "RightHandIndex2", "RightHandIndex3",
    "RightHandMiddle1", "RightHandMiddle2", "RightHandMiddle3", "RightHandRing1", "RightHandRing2", "RightHandRing3",
    "RightHandPinky1", "RightHandPinky2", "RightHandPinky3",
];

const CMU: &[&str] = &[
    "Hips", "LHipJoint", "LeftUpLeg", "LeftLeg", "LeftFoot", "LeftToeBase", "RHipJoint", "RightUpLeg", "RightLeg",
    "RightFoot", "RightToeBase", "LowerBack", "Spine", "Spine1", "Neck", "Neck1", "Head", "LeftShoulder", "LeftArm",
    "LeftForeArm", "LeftHand", "LeftFingerBase", "LeftHandIndex1", "LThumb", "RightShoulder", "RightArm",
    "RightForeArm", "RightHand", "RightFingerBase", "RightHandIndex1", "RThumb",
];

const DAZ_BVH: &[&str] = &[
    "hip", "abdomen", "chest", "neck", "head", "leftEye", "rightEye", "lCollar", "lShldr", "lForeArm", "lHand",
    "rCollar", "rShldr", "rForeArm", "rHand", "lButtock", "lThigh", "lShin", "lFoot", "rButtock", "rThigh", "rShin",
    "rFoot",
];

/// `[j["name"] for j in synth.mixamo_skeleton(prefix)]`
fn mixamo(prefix: &str) -> Vec<String> {
    MIXAMO.iter().map(|n| format!("{prefix}{n}")).collect()
}

/// `bone_map(source, target)` with its defaults (no kind, no leaves)
fn bone_map<S: AsRef<str>, U: AsRef<str>>(source: &[S], target: &[U]) -> BoneMap {
    T::bone_map(source, target, None, &HashSet::new())
}

/// A Python dict of str to str made from `items`: a key set again keeps its place and takes the new value
fn dict<'a>(items: impl IntoIterator<Item = (&'a str, &'a str)>) -> Vec<(String, String)> {
    let mut out: Vec<(String, String)> = Vec::new();
    for (k, v) in items {
        match out.iter_mut().find(|(key, _)| key == k) {
            Some(slot) => slot.1 = v.to_string(),
            None => out.push((k.to_string(), v.to_string())),
        }
    }
    out
}

/// bone_map's "map" as the binding returns it, a dict
fn map_of(m: &BoneMap) -> Vec<(String, String)> {
    dict(m.map.iter().map(|(k, v)| (k.as_str(), v.as_str())))
}

/// `d.get(k)`
fn get<'a>(d: &'a [(String, String)], k: &str) -> Option<&'a str> {
    d.iter().find(|(key, _)| key == k).map(|(_, v)| v.as_str())
}

/// the dict for `==` (no order)
fn unordered(d: &[(String, String)]) -> HashMap<&str, &str> {
    d.iter().map(|(k, v)| (k.as_str(), v.as_str())).collect()
}

/// the figure bones a mapping drives, as twist_pairs reads them from `mapping.values()`
fn values(d: &[(String, String)]) -> HashSet<String> {
    d.iter().map(|(_, v)| v.clone()).collect()
}

/// canonical_pairs of a dict of str to str: {canonical name: (motion bone, figure bone)}
fn canonical_dict(mapping: &[(String, String)], source: &str, target: &str) -> HashMap<String, (String, String)> {
    let items: Vec<(Result<&str, &str>, Bone)> =
        mapping.iter().map(|(s, t)| (Ok(s.as_str()), Bone::Str(t.as_str()))).collect();
    T::canonical_pairs(&items, source, target).unwrap().into_iter().map(|(c, k)| (c, mapping[k].clone())).collect()
}

fn pair(s: &str, t: &str) -> (String, String) {
    (s.to_string(), t.to_string())
}

const NO_NAMES: [String; 0] = [];

// ------------------------------------------------------------------ names

#[test]
fn prefixes() {
    for name in [
        "mixamorig:LeftArm",
        "mixamorig1:LeftArm",
        "mixamorig12:LeftArm",
        "LeftArm",
        "mixamorigLeftArm",
        "mixamorig_LeftArm",
        "Armature|mixamorig:LeftArm",
        "left_arm",
    ] {
        assert_eq!(T::normalize(name), "leftarm", "{name}");
    }
}

#[test]
fn leaves() {
    for name in ["mixamorig:HeadTop_End", "mixamorig1:LeftHandIndex4", "LeftToe_End", "Bip01 L Finger0Nub"] {
        assert!(T::is_leaf(name), "{name}");
    }
    for name in ["lShldrBend", "mixamorig:LeftHandIndex3", "l_index3", "LeftFoot"] {
        assert!(!T::is_leaf(name), "{name}");
    }
    // The Python test also had is_leaf("LeftToe_End", children=1) false: the children rule is in the binding
    // (crates/dbb-format-py/src/retarget.rs); the pure is_leaf leaves it to its caller.
}

// ------------------------------------------------------------------ kinds

#[test]
fn targets() {
    assert_eq!(T::target_kind(G9), Some("genesis9"));
    assert_eq!(T::target_kind(G38), Some("genesis38"));
    assert_eq!(T::target_kind(&mixamo("mixamorig:")), None);
}

#[test]
fn sources() {
    for prefix in ["mixamorig:", "mixamorig1:", ""] {
        assert_eq!(T::source_kind(&mixamo(prefix)), (Some("mixamo"), 52), "{prefix}");
    }
    assert_eq!(T::source_kind(CMU).0, Some("cmu"));
    assert_eq!(T::source_kind(DAZ_BVH).0, Some("daz_bvh"));
    assert_eq!(T::source_kind(G9).0, Some("genesis9"));
    assert_eq!(T::source_kind(G38).0, Some("genesis38"));
}

// ------------------------------------------------------------------ maps

#[test]
fn mixamo_onto_genesis9() {
    let m = bone_map(&mixamo("mixamorig1:"), G9);
    assert_eq!((m.source.as_deref(), m.target), (Some("mixamo"), Some("genesis9")));
    assert_eq!(m.unknown, NO_NAMES);
    assert!(m.missing.is_empty(), "{:?}", m.missing);
    let map = map_of(&m);
    assert_eq!(map.len(), 52);
    assert_eq!(get(&map, "mixamorig1:Spine2"), Some("spine3"));
    assert_eq!(get(&map, "mixamorig1:LeftHandMiddle3"), Some("l_mid3"));
    assert_eq!(get(&map, "mixamorig1:RightToeBase"), Some("r_toes"));
    assert_eq!(values(&map).len(), 52); // no figure bone twice
}

#[test]
fn mixamo_onto_genesis8() {
    let m = bone_map(&mixamo("mixamorig:"), G38);
    assert_eq!(m.unknown, NO_NAMES);
    assert!(m.missing.is_empty(), "{:?}", m.missing);
    let map = map_of(&m);
    assert_eq!(get(&map, "mixamorig:LeftArm"), Some("lShldrBend"));
    assert_eq!(get(&map, "mixamorig:RightForeArm"), Some("rForearmBend"));
    assert_eq!(get(&map, "mixamorig:LeftUpLeg"), Some("lThighBend"));
    assert_eq!(get(&map, "mixamorig:LeftHandIndex2"), Some("lIndex2"));
    let mut got = T::twist_pairs("genesis38", &values(&map));
    got.sort();
    let mut want: Vec<(String, String)> = ["l", "r"]
        .iter()
        .flat_map(|s| ["Shldr", "Forearm", "Thigh"].map(|p| pair(&format!("{s}{p}Bend"), &format!("{s}{p}Twist"))))
        .collect();
    want.sort();
    assert_eq!(got, want);
    assert_eq!(T::twist_pairs("genesis9", &values(&map)), Vec::<(String, String)>::new());
}

#[test]
fn own_kind_maps_every_bone() {
    for names in [G9, G38] {
        let m = bone_map(names, names);
        let map = map_of(&m);
        assert_eq!(unordered(&map), names.iter().map(|&n| (n, n)).collect::<HashMap<_, _>>());
        assert_eq!(m.unknown, NO_NAMES);
        assert!(m.missing.is_empty(), "{:?}", m.missing);
    }
    assert_eq!(T::twist_pairs("genesis38", &values(&dict(G38.iter().map(|&n| (n, n))))), Vec::<(String, String)>::new());
}

#[test]
fn genesis8_motion_onto_genesis9() {
    let m = bone_map(G38, G9);
    let map = map_of(&m);
    assert_eq!(get(&map, "lShldrTwist"), Some("l_upperarm")); // the Twist's world turn is the whole upper arm's
    assert_eq!(get(&map, "lShldrBend"), None);
    assert!(m.missing.is_empty(), "{:?}", m.missing);
}

#[test]
fn cmu_and_daz_bvh() {
    let m = bone_map(CMU, G9);
    assert!(m.missing.is_empty(), "{:?}", m.missing);
    let map = map_of(&m);
    assert_eq!(get(&map, "LowerBack"), Some("spine1"));
    assert_eq!(get(&map, "LThumb"), Some("l_thumb1"));
    assert!(m.unknown.iter().any(|n| n == "LHipJoint"), "{:?}", m.unknown);
    let m = bone_map(DAZ_BVH, G38);
    assert!(m.missing.is_empty(), "{:?}", m.missing);
    assert_eq!(get(&map_of(&m), "lShldr"), Some("lShldrBend"));
    let mut unknown = m.unknown.clone();
    unknown.sort();
    assert_eq!(unknown, ["lButtock", "leftEye", "rButtock", "rightEye"]);
}

#[test]
fn missing_and_leaves() {
    let names: Vec<String> = mixamo("mixamorig:").into_iter().filter(|n| !n.contains("LeftUpLeg")).collect();
    let mut with_end = names.clone();
    with_end.push("mixamorig:HeadTop_End".into());
    let leaves: HashSet<String> = ["mixamorig:HeadTop_End".to_string()].into();
    let m = T::bone_map(&with_end, G9, None, &leaves);
    assert_eq!(m.missing, ["l_thigh"]);
    assert_eq!(m.unknown, NO_NAMES);
    assert_eq!(bone_map(&names, &NO_NAMES).missing, T::ESSENTIAL); // no figure: all missing
}

#[test]
fn canonical_pairs() {
    let m = bone_map(&mixamo("mixamorig:"), G38);
    let map = map_of(&m);
    let pairs = canonical_dict(&map, "mixamo", "genesis38");
    assert_eq!(pairs["l_upperarm"], pair("mixamorig:LeftArm", "lShldrBend"));
    assert_eq!(pairs["hip"], pair("mixamorig:Hips", "hip"));
    // a user's own choice, by the figure's bone: dict(m["map"], **{"mixamorig:LeftArm": "rShldrBend"})
    let edited = dict(map.iter().map(|(k, v)| (k.as_str(), v.as_str())).chain([("mixamorig:LeftArm", "rShldrBend")]));
    assert_eq!(canonical_dict(&edited, "mixamo", "genesis38")["r_upperarm"].0, "mixamorig:LeftArm");
    let own = canonical_dict(&dict(G38.iter().map(|&n| (n, n))), "genesis38", "genesis38");
    assert_eq!(own["l_upperarm"], pair("lShldrBend", "lShldrBend"));
}
