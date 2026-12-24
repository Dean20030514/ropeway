// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check hd-order <run folder> [--negative]`: checks the vertex order of crates/dbb-format/src/subd.rs
//! against the meshes Daz Studio subdivided in a tests/daz/probe_hd2.dsa run. (was tests/daz/check_hd_order.py)
//!
//! The run folder holds base-f.bin and cached-L<n>-f.bin (int32, 4 per facet). For each level the faces subd::faces_at
//! predicts must equal Daz's facets exactly. --negative also checks that the other orientation of the interior edges
//! (and a wrong half-edge order) does not match from level 3 on. Exit code 0 when every level matches (and every
//! negative control fails).

use super::{num, read, run_folder, text};
use crate::live::{at, indented, py_bool};
use crate::util::take_flag;
use dbb_format::subd::{self, HALVES_FROM_MID, INTERIOR_FROM_FACE, Quads};
use serde_json::{Map, Value, json};
use std::fs;
use std::path::Path;

fn faces_of(run: &Path, dump: &Value) -> Vec<i32> {
    let path = run.join(text(at(dump, "f")));
    let bytes = fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    bytes.chunks_exact(4).map(|b| i32::from_le_bytes(b.try_into().expect("4 bytes"))).collect()
}

/// What subd makes of the mesh at `level` against Daz's facets `want` and vertex count; whether all is as it should be.
fn check_level(faces: &Quads, nv: i64, level: i64, want: &[i32], vertices: &Value, negative: bool) -> (Value, bool) {
    let at_level = |inner, halves| subd::faces_at(faces, nv, level, inner, halves).expect("the faces of the level");
    let (_, _, count) = subd::grid(faces, nv, level, INTERIOR_FROM_FACE, HALVES_FROM_MID).expect("the level's grid");
    let got = at_level(INTERIOR_FROM_FACE, HALVES_FROM_MID);
    let same = got.iter().zip(want).filter(|(a, b)| a == b).count();
    let matches = got.len() == want.len() && same == want.len() && count as f64 == num(vertices);
    let mut entry = json!({"vertices": [count, vertices], "facet_ints_equal": format!("{same} of {}", want.len()),
        "match": matches});
    let mut ok = matches;
    if negative && level >= 3 {
        // every other orientation rule for the refined levels' edges must give different faces
        for (inner, halves) in [(true, true), (true, false), (false, true), (false, false)] {
            if (inner, halves) != (INTERIOR_FROM_FACE, HALVES_FROM_MID) {
                let same = at_level(inner, halves) == want;
                let name = format!("interior_from_face={} halves_from_mid={} matches", py_bool(inner), py_bool(halves));
                entry[name] = json!(same);
                ok &= !same;
            }
        }
    }
    (entry, ok)
}

pub fn main(mut args: Vec<String>) -> u8 {
    let negative = take_flag(&mut args, "--negative");
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let result = read(run.join("result.json"));
    let dumps = at(&result, "dumps");
    let base = at(dumps, "base");
    let faces: Vec<[i64; 4]> =
        faces_of(&run, base).chunks_exact(4).map(|f| [0, 1, 2, 3].map(|i| i64::from(f[i]))).collect();
    let (nv, nf) = (num(at(base, "vertices")) as i64, faces.len());
    let faces = Quads::new(faces);
    let (mut levels, mut ok) = (Map::new(), true);
    for level in 1..=3 {
        if let Some(dump) = dumps.get(format!("cached-L{level}")) {
            let (entry, good) =
                check_level(&faces, nv, level, &faces_of(&run, dump), at(dump, "vertices"), negative);
            levels.insert(level.to_string(), entry);
            ok &= good;
        }
    }
    println!("{}", indented(&json!({"base": [nv, nf], "levels": levels, "ok": ok})));
    u8::from(!ok)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_quads_first_level() {
        // Catmull-Clark: the quad's corners 0-3, its middle, then the edges' middles; each quad starts at its corner.
        // Daz's order is measured, not derived: here only that a changed facet or count is seen.
        let faces = Quads::new(vec![[0, 1, 2, 3]]);
        let want = subd::faces_at(&faces, 4, 1, INTERIOR_FROM_FACE, HALVES_FROM_MID).unwrap();
        assert_eq!(want.len(), 16);
        assert!(check_level(&faces, 4, 1, &want, &json!(9), true).1);
        assert!(!check_level(&faces, 4, 1, &want, &json!(8), false).1);
        assert!(!check_level(&faces, 4, 1, &want[..12], &json!(9), false).1);
        let mut other = want.clone();
        other.swap(0, 1);
        let (entry, ok) = check_level(&faces, 4, 1, &other, &json!(9), false);
        assert_eq!((ok, &entry["facet_ints_equal"]), (false, &json!("14 of 16")));
    }

    #[test]
    fn a_wrong_rule_that_matches_fails_the_negative_control() {
        let faces = Quads::new(vec![[0, 1, 2, 3], [3, 2, 4, 5]]);
        let want = subd::faces_at(&faces, 6, 3, INTERIOR_FROM_FACE, HALVES_FROM_MID).unwrap();
        let (_, _, count) = subd::grid(&faces, 6, 3, INTERIOR_FROM_FACE, HALVES_FROM_MID).unwrap();
        let (entry, ok) = check_level(&faces, 6, 3, &want, &json!(count), true);
        assert!(ok, "{entry}");
        assert_eq!(entry.as_object().unwrap().len(), 6);
        // Daz's facets as the other rule has them: no match, and that rule's control says so
        let other = subd::faces_at(&faces, 6, 3, !INTERIOR_FROM_FACE, HALVES_FROM_MID).unwrap();
        let (entry, ok) = check_level(&faces, 6, 3, &other, &json!(count), true);
        assert!(!ok && entry["match"] == false && entry.as_object().unwrap().values().any(|v| *v == true), "{entry}");
    }
}
