// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! install.cmd and uninstall.cmd as the release package has them, next to ferry-install.exe (plan item 22; ported
//! from tests/test_installer.py's InstallCmdTest). Everything is redirected into a temporary folder (test mode).

use std::fs;
use std::path::{Path, PathBuf};

fn packaging() -> PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).parent().expect("packaging/installer is in packaging").to_path_buf()
}

#[test]
fn line_endings_are_crlf() {
    for name in ["install.cmd", "uninstall.cmd"] {
        let data = fs::read(packaging().join(name)).unwrap();
        let lf = data.iter().filter(|b| **b == b'\n').count();
        let crlf = data.windows(2).filter(|w| w == b"\r\n").count();
        assert_eq!(lf, crlf, "{name}");
    }
}

/// A package folder with the two .cmd files and the built exe, and the folders test mode redirects to; removed when
/// dropped.
#[cfg(windows)]
struct Package {
    root: PathBuf,
    pkg: PathBuf,
}

#[cfg(windows)]
impl Package {
    fn new(name: &str) -> Package {
        let root = std::env::temp_dir().join(format!("ferry-cmd-{name}-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let pkg = root.join("pkg");
        fs::create_dir_all(&pkg).unwrap();
        for name in ["install.cmd", "uninstall.cmd"] {
            fs::copy(packaging().join(name), pkg.join(name)).unwrap();
        }
        fs::copy(env!("CARGO_BIN_EXE_ferry-install"), pkg.join("ferry-install.exe")).unwrap();
        for dir in ["data", "content", "plugins", "profiles", "program-files"] {
            fs::create_dir_all(root.join(dir)).unwrap();
        }
        Package { root, pkg }
    }

    /// `cmd /c <pkg>\<script> <args> <the test-mode folders>`: (exit code, stdout).
    fn run(&self, script: &str, args: &[&str]) -> (i32, String) {
        let folder = |name: &str| self.root.join(name).display().to_string();
        let out = std::process::Command::new("cmd")
            .arg("/c")
            .arg(self.pkg.join(script))
            .args(args)
            .args(["--data", &folder("data"), "--content-dir", &folder("content")])
            .args(["--daz-plugins", &folder("plugins"), "--program-files", &folder("program-files")])
            .env("FERRY_NO_PAUSE", "1")
            .env("BLENDER_USER_RESOURCES", folder("profiles"))
            .stdin(std::process::Stdio::null())
            .output()
            .unwrap();
        let text = String::from_utf8_lossy(&out.stdout).into_owned() + &String::from_utf8_lossy(&out.stderr);
        (out.status.code().unwrap_or(-1), text)
    }
}

#[cfg(windows)]
impl Drop for Package {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.root);
    }
}

#[cfg(windows)]
#[test]
fn status_through_install_cmd() {
    let p = Package::new("status");
    let (code, out) = p.run("install.cmd", &["status"]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("安装记录：没有"), "{out}");
    assert!(out.contains("DAZ 插件：没有安装"), "{out}");
}

#[cfg(windows)]
#[test]
fn uninstall_cmd_uninstalls() {
    let p = Package::new("uninstall");
    let (code, out) = p.run("uninstall.cmd", &["--skip", "blender"]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("没有安装记录，没有删任何脚本"), "{out}");
    assert!(out.contains("卸载完成。"), "{out}");
}

#[cfg(windows)]
#[test]
fn install_cmd_passes_the_exit_code_on() {
    let p = Package::new("exit");
    let (code, out) = p.run("install.cmd", &["--skip", "nonsense"]);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("--skip 只认 scripts,plugin,blender"), "{out}");
}
