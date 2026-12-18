// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Embeds ferry-install.manifest into ferry-install.exe (MSVC's linker). Without a requested execution level Windows
//! takes a program named "*install*" for an installer and asks for administrator rights before it starts; with
//! asInvoker it runs as the user, and only the DLL step asks (plan item 22).

fn main() {
    println!("cargo:rerun-if-changed=ferry-install.manifest");
    let var = |name: &str, value: &str| std::env::var(name).is_ok_and(|v| v == value);
    if var("CARGO_CFG_TARGET_OS", "windows") && var("CARGO_CFG_TARGET_ENV", "msvc") {
        let dir = std::env::var("CARGO_MANIFEST_DIR").expect("cargo sets CARGO_MANIFEST_DIR");
        let manifest = std::path::Path::new(&dir).join("ferry-install.manifest");
        println!("cargo:rustc-link-arg-bin=ferry-install=/MANIFEST:EMBED");
        println!("cargo:rustc-link-arg-bin=ferry-install=/MANIFESTINPUT:{}", manifest.display());
        println!("cargo:rustc-link-arg-bin=ferry-install=/MANIFESTUAC:NO"); // the manifest says it itself
    }
}
