// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The Daz scripts read and write the exchange format version `schema::FORMAT_VERSION`, and export it: DazBlenderMCP
//! reads FORMAT_VERSION from dbb_export.js and dbb_import.js to see a version mismatch early (AGENTS.md "Sibling
//! repositories"). (was tests/test_daz_versions.py)

use dbb_format::schema;
use std::path::Path;

/// (the script's one FORMAT_VERSION constant, whether its module.exports carries it)
fn format_version(text: &str) -> (Option<&str>, bool) {
    let constants: Vec<&str> = text
        .lines()
        .filter_map(|l| l.strip_prefix("const FORMAT_VERSION = \"")?.strip_suffix("\";"))
        .filter(|version| !version.contains('"'))
        .collect();
    let exported = text
        .lines()
        .skip_while(|l| *l != "module.exports = {")
        .take_while(|l| *l != "};")
        .any(|l| l.starts_with(char::is_whitespace) && l.trim_start().starts_with("FORMAT_VERSION: FORMAT_VERSION,"));
    (if let [one] = constants[..] { Some(one) } else { None }, exported)
}

#[test]
fn scripts_export_the_format_version() {
    let scripts = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../daz/Scripts/DazBlenderBridge");
    for name in ["dbb_export.js", "dbb_import.js"] {
        let text = std::fs::read_to_string(scripts.join(name)).unwrap();
        assert_eq!(format_version(&text), (Some(schema::FORMAT_VERSION), true), "{name}");
    }
}

/// Another version, a second constant or a missing export must show up.
#[test]
fn the_check_sees_a_change() {
    let text = "const FORMAT_VERSION = \"0.9\";\n\nmodule.exports = {\n    a: a,\n    FORMAT_VERSION: FORMAT_VERSION,\n};\n";
    assert_eq!(format_version(text), (Some("0.9"), true));
    assert_eq!(format_version(&text.replace("\"0.9\"", "\"0.8\"")), (Some("0.8"), true));
    assert_eq!(format_version(&format!("const FORMAT_VERSION = \"0.8\";\n{text}")).0, None);
    assert_eq!(format_version(&text.replace("    FORMAT_VERSION: FORMAT_VERSION,\n", "")), (Some("0.9"), false));
}
