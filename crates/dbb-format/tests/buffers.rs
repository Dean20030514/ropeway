// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Which edges Daz Studio leaves hard (root plan item 138). The expected numbers are what Daz Studio 6.26 showed for the
//! same meshes: tests/daz/probe_surface_angles.dsa, run of 2026-12-29 (platform-facts.md "Daz: which edges are hard").

use dbb_format::buffers::hard_edges;
use dbb_format::{json, material};

/// Two quads that meet in the edge 0-1 with `degrees` between them, of the materials 0 and 1
fn hinge(degrees: f64, angles: [f64; 2]) -> bool {
    // the coordinates as the probe's OBJ files have them
    let at = |x: f64| format!("{x:.9}").parse::<f64>().unwrap();
    let (x, z) = (at(10.0 * degrees.to_radians().cos()), at(-10.0 * degrees.to_radians().sin()));
    #[rustfmt::skip]
    let points = [0.0, 0.0, 0.0,  0.0, 10.0, 0.0,  -10.0, 10.0, 0.0,  -10.0, 0.0, 0.0,  x, 0.0, z,  x, 10.0, z];
    let hard = hard_edges(&points, &[4, 4], &[0, 1, 2, 3, 1, 0, 4, 5], &[0, 1], &angles, &[1, 0, 1, 2, 0, 4]).unwrap();
    assert_eq!(hard[1..], [false, false], "an edge of one face");
    hard[0]
}

#[test]
fn an_edge_is_hard_from_the_angle_of_its_surface_on() {
    // (30, 30) was smooth: at just the angle Daz Studio's last digit decides
    for (degrees, angle, hard) in [
        (30.0, 29.99, true),
        (30.0, 30.01, false),
        (60.0, 59.99, true),
        (60.0, 60.0, true),
        (60.0, 60.01, false),
        (89.9, 89.89, true),
        (89.9, 89.9000015258789, true),
        (89.9, 89.91, false),
        (90.0, 90.0, true),
        (90.0, 90.0999984741211, false),
    ] {
        assert_eq!(hinge(degrees, [angle, angle]), hard, "{degrees} degrees, angle {angle}");
    }
}

#[test]
fn between_two_surfaces_the_smaller_angle_counts() {
    for (angles, hard) in [([89.9, 89.9], false), ([30.0, 120.0], true), ([0.0, 120.0], true), ([30.0, 40.0], true)] {
        assert_eq!(hinge(60.0, angles), hard, "{angles:?}");
        assert_eq!(hinge(60.0, [angles[1], angles[0]]), hard, "{angles:?} the other way round");
    }
    assert!(hinge(0.0, [0.0, 180.0]), "Smooth off: hard also where it is flat");
    assert!(!hinge(180.0, [180.0, 180.0]));
}

#[test]
fn a_face_without_an_area_and_indices_that_are_not_there() {
    let points = [0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0];
    assert_eq!(hard_edges(&points, &[3, 3], &[0, 1, 2, 1, 0, 0], &[0, 0], &[89.9], &[0, 1]).unwrap(), [true]);
    assert_eq!(hard_edges(&points, &[3, 3], &[0, 1, 2, 1, 0, 2], &[0, 7], &[89.9], &[0, 1]).unwrap(), [true]);
    assert!(hard_edges(&points, &[3], &[0, 1, 9], &[0], &[89.9], &[0, 1]).is_err());
    assert!(hard_edges(&points, &[4], &[0, 1, 2], &[0], &[89.9], &[0, 1]).is_err());
}

#[test]
fn the_angle_of_a_material_record() {
    let of = |text: &str| material::smoothing_angle(&json::loads_any(text).unwrap());
    assert_eq!(of(r#"{"properties": {"Smooth": {"value": true}, "Angle": {"value": 89.9}}}"#), 89.9);
    assert_eq!(of(r#"{"properties": {"Angle": {"value": 30}}}"#), 30.0);
    assert_eq!(of(r#"{"properties": {"Smooth": {"value": false}, "Angle": {"value": 89.9}}}"#), 0.0);
    assert_eq!(of(r#"{"properties": {}}"#), 180.0);
}
