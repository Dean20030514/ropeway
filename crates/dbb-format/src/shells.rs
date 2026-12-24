// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Geometry shells (spec/FORMAT.md "Shells"): which faces of its target a shell draws.

/// Per face of the target Object's mesh: true when the shell draws it, i.e. both the face's material and its face
/// group are shown. `materials[m]`: the shell's `materials` entry is not null; `groups[g]`: its `face_groups` entry is
/// true. Faces past the shorter of the two face lists are left out (Python's zip).
pub fn drawn_faces(materials: &[bool], groups: &[bool], face_materials: &[i64], face_groups: &[i64]) -> Vec<bool> {
    let shown = |list: &[bool], i: i64| usize::try_from(i).ok().and_then(|i| list.get(i).copied()).unwrap_or(false);
    face_materials.iter().zip(face_groups).map(|(&m, &g)| shown(materials, m) && shown(groups, g)).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn both_needed_and_out_of_range() {
        let fm = [0, 1, 0, 5, -1];
        let fg = [0, 1, 1, 0, 0];
        assert_eq!(drawn_faces(&[true, false], &[true, true], &fm, &fg), [true, false, true, false, false]);
        assert_eq!(drawn_faces(&[true, true], &[false, true], &fm, &fg), [false, true, true, false, false]);
        assert_eq!(drawn_faces(&[true], &[true], &fm[..2], &fg), [true, false]);
    }
}
