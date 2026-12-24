// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Which target faces a geometry shell draws (spec/FORMAT.md "Shells"). (was tests/test_shells.py)

use dbb_format::shells::drawn_faces;

// synth.cube_figure(): mesh face_materials and face_group_indices
const FACE_MATERIALS: [i64; 10] = [0, 1, 0, 0, 0, 0, 1, 1, 1, 1];
const FACE_GROUPS: [i64; 10] = [0, 1, 0, 0, 0, 0, 1, 1, 1, 1];
// synth.cube_shell()["shell"]: materials [0, None] (shown where not null), face_groups [True, True]
const SHELL_MATERIALS: [bool; 2] = [true, false];
const SHELL_GROUPS: [bool; 2] = [true, true];

#[test]
fn hidden_material() {
    assert_eq!(
        drawn_faces(&SHELL_MATERIALS, &SHELL_GROUPS, &FACE_MATERIALS, &FACE_GROUPS),
        [true, false, true, true, true, true, false, false, false, false]
    );
}

#[test]
fn hidden_face_group_hides_a_shown_material() {
    // shell materials [0, 0], face_groups [False, True]
    assert_eq!(
        drawn_faces(&[true, true], &[false, true], &FACE_MATERIALS, &FACE_GROUPS),
        [false, true, false, false, false, false, true, true, true, true]
    );
}

#[test]
fn both_needed() {
    // face_groups [False, True]: Lower hidden; Upper shown but its material (Cap) is hidden
    assert_eq!(drawn_faces(&SHELL_MATERIALS, &[false, true], &FACE_MATERIALS, &FACE_GROUPS), [false; 10]);
}

#[test]
fn out_of_range_is_hidden() {
    let mut face_materials = FACE_MATERIALS;
    face_materials[0] = 5;
    let mut face_groups = FACE_GROUPS;
    face_groups[2] = 7;
    let drawn = drawn_faces(&SHELL_MATERIALS, &SHELL_GROUPS, &face_materials, &face_groups);
    assert_eq!(&drawn[..3], &[false, false, false]);
}
