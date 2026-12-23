// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask validate <folder> [--strict]` (plan item 29.2, replacing `tools/validate.py`): reads an exchange
//! package with `crates/dbb-format` (`read_package`, the reader both plugins use) and says whether it is valid. Exit
//! code 0 = valid (one line: direction, format version, objects, assets), 1 = invalid (the problems printed, as the
//! Python script printed `PackageError`), 2 = usage error.

use crate::util::take_flag;
use dbb_format::package;

const USAGE: &str = "usage: cargo xtask validate <package folder> [--strict]";

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let strict = take_flag(&mut args, "--strict");
    let [folder] = args.as_slice() else {
        println!("{USAGE}");
        return 2;
    };
    if folder.starts_with("--") {
        println!("{USAGE}");
        return 2;
    }
    let (code, text) = validate(folder, strict);
    println!("{text}");
    code
}

/// (exit code, what to print)
fn validate(folder: &str, strict: bool) -> (u8, String) {
    match package::read_package(folder, strict) {
        Ok(p) => {
            let m = &p.manifest;
            let field = |k: &str| m.get(k).map(|v| v.py_str()).unwrap_or_default();
            let count = |k: &str| m.get(k).map_or(0, |v| v.len());
            let line = format!(
                "valid: {}, format {}, {} objects, {} assets",
                field("direction"),
                field("format_version"),
                count("objects"),
                count("assets")
            );
            (0, line)
        }
        Err(e) => (1, e.to_string()),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;
    use std::path::PathBuf;

    /// A daz_to_blender package with one camera and nothing else (a camera alone makes a package, SPEC.md rule 30),
    /// as synth.camera("Shot", synth.look_at([0, 0, 100], [0, 0, 0])) made it
    const MANIFEST: &str = r#"{"format": "dazblender-exchange", "format_version": "0.12", "direction": "daz_to_blender",
"created": "2026-12-17T10:00:00Z", "generator": {"app": "DAZ Studio", "app_version": "6.26.0.4", "plugin_version":
"0.4.0"}, "units": "cm", "up_axis": "Y", "objects": [], "assets": [], "cameras": [{"id": "Shot", "name": "Shot",
"label": "Shot", "parent": null, "world_matrix": [[1.0, -0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 100.0],
[0.0, 0.0, 0.0, 1.0]], "perspective": true, "focal_length": 50.0, "frame_width": 36.0, "lens_shift": [0.0, 0.0],
"depth_of_field": false, "focal_distance": 150.0, "f_stop": 2.8, "aperture_blades": 0, "aperture_rotation": 0.0,
"render_size": [800, 450], "active": false}]}"#;

    fn folder(name: &str, manifest: &str) -> PathBuf {
        let d = std::env::temp_dir().join(format!("ferry-xtask-validate-{}-{name}", std::process::id()));
        let _ = fs::remove_dir_all(&d);
        fs::create_dir_all(&d).unwrap();
        fs::write(d.join("manifest.json"), manifest).unwrap();
        d
    }

    #[test]
    fn valid_invalid_and_usage() {
        let good = folder("good", MANIFEST);
        let (code, text) = validate(good.to_str().unwrap(), true);
        assert_eq!((code, text.as_str()), (0, "valid: daz_to_blender, format 0.12, 0 objects, 0 assets"));

        // an unknown field: allowed unless strict
        let extra = folder("extra", &MANIFEST.replacen("\"units\"", "\"zz_unknown\": 1, \"units\"", 1));
        assert_eq!(validate(extra.to_str().unwrap(), false).0, 0);
        let (code, text) = validate(extra.to_str().unwrap(), true);
        assert_eq!(code, 1);
        assert!(text.contains("zz_unknown"), "{text}");

        let bad = folder("bad", &MANIFEST.replace("\"focal_length\": 50.0", "\"focal_length\": \"long\""));
        let (code, text) = validate(bad.to_str().unwrap(), false);
        assert_eq!(code, 1);
        assert!(text.contains("focal_length"), "{text}");

        let missing = std::env::temp_dir().join(format!("ferry-xtask-validate-{}-missing", std::process::id()));
        assert_eq!(validate(missing.to_str().unwrap(), false).0, 1);

        for args in [vec![], vec!["a", "b"], vec!["--strict"], vec!["--other"]] {
            let args: Vec<String> = args.into_iter().map(String::from).collect();
            assert_eq!(main(&args), 2, "{args:?}");
        }
        for d in [good, extra, bad] {
            let _ = fs::remove_dir_all(d);
        }
    }
}
