// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Embeds ropeway.manifest into ropeway.exe (MSVC's linker): it runs as the user who starts it (asInvoker), and only
//! the installer's step for Daz Studio's plugin asks for administrator rights. Adapted from Ferry's installer (its plan
//! item 22).

fn main() {
    println!("cargo:rerun-if-changed=ropeway.manifest");
    let var = |name: &str, value: &str| std::env::var(name).is_ok_and(|v| v == value);
    if var("CARGO_CFG_TARGET_OS", "windows") && var("CARGO_CFG_TARGET_ENV", "msvc") {
        let dir = std::env::var("CARGO_MANIFEST_DIR").expect("cargo sets CARGO_MANIFEST_DIR");
        let manifest = std::path::Path::new(&dir).join("ropeway.manifest");
        println!("cargo:rustc-link-arg-bin=ropeway=/MANIFEST:EMBED");
        println!("cargo:rustc-link-arg-bin=ropeway=/MANIFESTINPUT:{}", manifest.display());
        println!("cargo:rustc-link-arg-bin=ropeway=/MANIFESTUAC:NO"); // the manifest says it itself
    }
}
