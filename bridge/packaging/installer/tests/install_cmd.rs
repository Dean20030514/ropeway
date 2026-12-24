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

/// install.cmd passes diagnose on; in test mode the exe reads nothing real (no Daz settings, Smart App Control or
/// Code Integrity events, Daz Studio's log only under --appdata).
#[cfg(windows)]
#[test]
fn diagnose_through_install_cmd() {
    let p = Package::new("diagnose");
    let appdata = p.root.join("appdata").display().to_string();
    let (code, out) = p.run("install.cmd", &["diagnose", "--appdata", &appdata]);
    assert_eq!(code, 1, "{out}");
    for line in ["✗ DAZ 插件：没有安装", "– DAZ 日志：没有 ", "– 智能应用控制：测试模式", "– 代码完整性：测试模式"] {
        assert!(out.lines().any(|l| l.starts_with(line)), "{line}\n{out}");
    }
    assert!(out.contains("诊断：只读，不改任何东西。"), "{out}");
}

/// Plan item 30 with real Blender 5.2 and 5.3 (heavy, so `cargo test` skips it: after `cargo xtask build-blender-ext
/// --zip`, run it alone with `cargo test -p ferry-install --test install_cmd -- --ignored`; Blender's folders as
/// `cargo xtask blender-run` finds them, `ROPEWAY_BLENDER_ROOT`): the extension installed into the test profiles is
/// reported loaded; with its compiled module overwritten by garbage, as when Windows blocks it, enabled but not loaded.
#[cfg(windows)]
#[test]
#[ignore = "heavy: starts Blender 5.2 and 5.3"]
fn diagnose_sees_the_compiled_module_fail_in_real_blender() {
    let version = env!("CARGO_PKG_VERSION");
    let root = packaging().parent().and_then(Path::parent).unwrap().to_path_buf(); // the repository's: one extension
    let zip = root.join("dist").join(format!("ropeway-{version}.zip"));
    assert!(zip.is_file(), "{} is missing: run cargo xtask build-blender-ext --zip", zip.display());
    let blenders = std::env::var_os("ROPEWAY_BLENDER_ROOT")
        .filter(|root| !root.is_empty())
        .map_or_else(|| PathBuf::from(r"C:\Program Files\Blender Foundation"), PathBuf::from);
    let p = Package::new("real-blender");
    fs::write(p.pkg.join("VERSION"), version).unwrap();
    fs::create_dir_all(p.pkg.join("blender")).unwrap();
    fs::copy(&zip, p.pkg.join("blender").join(zip.file_name().unwrap())).unwrap();
    let mut more = vec!["--appdata".to_string(), p.root.join("appdata").display().to_string()];
    for v in ["5.2", "5.3"] {
        let exe = blenders.join(format!("Blender {v}")).join("blender.exe");
        assert!(exe.is_file(), "{}", exe.display());
        more.extend(["--blender".to_string(), exe.display().to_string()]);
    }
    let run = |first: &[&str]| {
        let args: Vec<&str> = first.iter().copied().chain(more.iter().map(String::as_str)).collect();
        p.run("install.cmd", &args)
    };
    let (code, out) = run(&["install", "--yes", "--skip", "scripts,plugin"]);
    assert_eq!(code, 0, "{out}");
    let has = |out: &str, line: String| assert!(out.lines().any(|l| l.starts_with(&line)), "{line}\n{out}");
    let out = run(&["diagnose"]).1;
    for v in ["5.2", "5.3"] {
        has(&out, format!("✓ Blender {v}：扩展已安装、启用并载入"));
    }
    for v in ["5.2", "5.3"] {
        let extension = p.root.join("profiles").join(v).join("extensions").join("user_default").join("ropeway");
        let module = extension.join("dbb_format.pyd");
        assert!(module.is_file(), "{}", module.display());
        fs::write(&module, [1u8; 64]).unwrap();
    }
    let (code, out) = run(&["diagnose"]);
    assert_eq!(code, 1, "{out}");
    for v in ["5.2", "5.3"] {
        has(&out, format!("✗ Blender {v}：扩展已启用，但载入失败"));
    }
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
