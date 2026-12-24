// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! mcp's `cargo xtask build-release [--no-blender-build]` (mcp plan item 6): release/DazBlenderMCP-<version>/ and
//! release/DazBlenderMCP-<version>.zip.
//! - Refuses unless the plugin (the root's daz/plugin) and rust/Cargo.toml have the version of src/dbmcp
//!   (`__version__`), CHANGELOG.md has an entry for it and the crate table of THIRD-PARTY-NOTICES.md lists the crates in
//!   dbmcp.exe and in the extension's mailbox.pyd (plan item 42).
//! - dbmcp.exe, the server and the installer, is built here with the workspace's profile mcp-release (plan item 30).
//! - <name>-notes.md next to the zip is this version's CHANGELOG.md entry, for the GitHub release.
use super::{Shipped, cargo_version, cmake_versions, make_zip, sums};
use crate::daz_plugin;
use crate::side::Side;
use crate::util::{self, walk};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

const EXE: &str = "dbmcp.exe";
/// The plugin's project version, from the side's folder.
const PLUGIN: &str = "../daz/plugin/CMakeLists.txt";
/// dbmcp.exe and the Blender extension's mailbox.pyd (mcp plan item 42), with what their build scripts need.
const SHIPPED: Shipped = Shipped {
    crates: &["dbmcp", "dbmcp-pyd", "dazblender-mailbox-c"],
    build_dependencies: true,
    without: "none of dbmcp.exe, mailbox.pyd and the Daz plugin has",
    intro: "dbmcp.exe, the Blender extension's mailbox.pyd and the Daz plugin's mailbox library are built from\n\
            DazBlenderMCP's source (GPL-3.0-or-later, see LICENSE) with Rust's standard library and the crates below\n\
            compiled into them.\n\
            Each is listed with its license expression and the text of the license it is distributed under here\n\
            (MIT where it offers MIT).\n",
};

/// package path: repository path
pub const TOP_FILES: [(&str, &str); 8] = [
    ("install.cmd", "packaging/install.cmd"),
    ("uninstall.cmd", "packaging/uninstall.cmd"),
    ("status.cmd", "packaging/status.cmd"),
    ("安装与使用.md", "docs/安装与使用.md"),
    ("CHANGELOG.md", "CHANGELOG.md"),
    ("LICENSE", "LICENSE"),
    ("LICENSE-EXCEPTION.txt", "LICENSE-EXCEPTION.txt"),
    ("THIRD-PARTY-NOTICES.md", "THIRD-PARTY-NOTICES.md"),
];

fn read_repo(rel: &str) -> String {
    fs::read_to_string(util::mcp().join(rel)).unwrap_or_default()
}

/// The server's version: `__version__ = "..."` in src/dbmcp/__init__.py.
pub fn server_version(init: &str) -> Option<String> {
    init.lines().find_map(|l| {
        let v = l.strip_prefix("__version__ = \"")?;
        let end = v.find('"')?;
        Some(v[..end].to_string())
    })
}

/// The [package] version of the crate whose Cargo.toml is `manifest`, "0.0.0" when there is none.
pub fn crate_version(manifest: &Path) -> String {
    cargo_version(&fs::read_to_string(manifest).unwrap_or_default()).unwrap_or_else(|| "0.0.0".to_string())
}

/// The body of CHANGELOG.md's '## <version>' section, up to the next '## ' heading; None if missing or empty.
pub fn changelog_entry(text: &str, version: &str) -> Option<String> {
    let mut body: Option<Vec<&str>> = None;
    for line in text.lines() {
        if line.starts_with("## ") {
            if body.is_some() {
                break;
            }
            // `## <version>` not followed by a word character or a dot (0.2.0 is not 0.2.01 or 0.2.0.1)
            let whole = line.strip_prefix("## ").and_then(|l| l.strip_prefix(version)).is_some_and(|rest| {
                !rest.chars().next().is_some_and(|c| c.is_alphanumeric() || c == '_' || c == '.')
            });
            if whole {
                body = Some(Vec::new());
            }
        } else if let Some(b) = &mut body {
            b.push(line);
        }
    }
    let text = body.unwrap_or_default().join("\n");
    let text = text.trim();
    (!text.is_empty()).then(|| text.to_string())
}

/// What keeps a release of this version from being built: a plugin or an exe of another version, no changelog entry.
pub fn version_problems(version: &str, cmake: &str, cargo: &str, changelog: &str) -> Vec<String> {
    let shown = |v: Option<String>| v.unwrap_or_else(|| "None".into());
    let mut problems = Vec::new();
    let plugin = cmake_versions(cmake).into_iter().next();
    if plugin.as_deref() != Some(version) {
        problems.push(format!("{PLUGIN} has version {}, the server {version}", shown(plugin)));
    }
    if cargo_version(cargo).as_deref() != Some(version) {
        problems.push(format!("rust/Cargo.toml has version {}, the server {version}", shown(cargo_version(cargo))));
    }
    if changelog_entry(changelog, version).is_none() {
        problems.push(format!("CHANGELOG.md has no entry for {version}"));
    }
    problems
}

/// The built parts a package is made of, besides the repository's files.
pub struct Built<'a> {
    pub exe: &'a Path,
    pub dll: &'a Path,
    pub ext_zip: &'a Path,
    /// THIRD-PARTY-LICENSES.txt
    pub licenses: &'a str,
}

/// Writes <out>/DazBlenderMCP-<version>/ from the repository and the built parts; returns its path.
pub fn assemble(root: &Path, out: &Path, version: &str, built: &Built) -> std::io::Result<PathBuf> {
    let dest = out.join(format!("DazBlenderMCP-{version}"));
    if dest.is_dir() {
        fs::remove_dir_all(&dest)?;
    }
    fs::create_dir_all(&dest)?;
    for (rel, src) in TOP_FILES {
        fs::copy(root.join(src), dest.join(rel))?;
    }
    fs::copy(built.exe, dest.join(EXE))?;
    fs::write(dest.join("THIRD-PARTY-LICENSES.txt"), built.licenses)?;
    fs::create_dir_all(dest.join("daz"))?;
    fs::copy(built.dll, dest.join("daz").join(daz_plugin::DLL))?;
    fs::create_dir_all(dest.join("blender"))?;
    fs::copy(built.ext_zip, dest.join("blender").join(built.ext_zip.file_name().expect("a zip file name")))?;
    let (files, _) = walk(&dest)?;
    fs::write(dest.join("SHA256SUMS.txt"), sums(&dest, &files)?)?;
    Ok(dest)
}

/// Builds the package; Err(exit code), said.
pub fn build(no_blender_build: bool) -> Result<(), u8> {
    let root = util::mcp();
    let Some(version) = server_version(&read_repo("src/dbmcp/__init__.py")) else {
        println!("src/dbmcp/__init__.py has no __version__");
        return Err(2);
    };
    let changelog = read_repo("CHANGELOG.md");
    let mut problems = version_problems(&version, &read_repo(PLUGIN), &read_repo("rust/Cargo.toml"), &changelog);
    let rows = SHIPPED.rows()?;
    problems.extend(SHIPPED.notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows));
    if !problems.is_empty() {
        println!("{}", problems.join("\n"));
        return Err(2);
    }
    let dll = super::built_plugin()?;
    let licenses = SHIPPED.licenses(&rows)?;
    let build = ["build", "--profile", "mcp-release", "--package", "dbmcp"];
    let status = Command::new(util::cargo()).args(build).current_dir(&root).status();
    let exe = util::target_dir().join("mcp-release").join(EXE);
    if !matches!(status, Ok(s) if s.success()) || !exe.is_file() {
        println!("building it did not leave {}", exe.display());
        return Err(1);
    }
    let ext_zip = super::extension_zip(Side::Mcp, &version, no_blender_build)?;
    let parts = Built { exe: &exe, dll: &dll, ext_zip: &ext_zip, licenses: &licenses };
    let built = assemble(&root, &root.join("release"), &version, &parts).and_then(|dest| {
        let path = make_zip(&dest)?;
        let notes = format!("{}\n", changelog_entry(&changelog, &version).unwrap_or_default());
        fs::write(dest.with_file_name(format!("DazBlenderMCP-{version}-notes.md")), notes)?;
        Ok(path)
    });
    let path = built.map_err(|e| {
        println!("assembling the package failed: {e}");
        1
    })?;
    println!("built {} ({} bytes)", path.display(), fs::metadata(&path).map(|m| m.len()).unwrap_or(0));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::{Crate, crates_from, license_files};
    use super::*;
    use crate::util::tests::scratch;
    use serde_json::Value;

    const LOG: &str = "# 更新日志

## 0.2.01
newer
## 0.2.0（未发布）

body line

### 内容
- a
## 0.1.0
old
## 0.3.0

## 0.0.9.1
odd
";

    fn version() -> String {
        server_version(&read_repo("src/dbmcp/__init__.py")).unwrap()
    }

    #[test]
    fn versions_agree() {
        let (cmake, cargo, log) = (read_repo(PLUGIN), read_repo("rust/Cargo.toml"), read_repo("CHANGELOG.md"));
        assert_eq!(cmake_versions(&cmake), [version()]);
        assert_eq!(cargo_version(&cargo), Some(version()));
        assert_eq!(version_problems(&version(), &cmake, &cargo, &log), Vec::<String>::new());
    }

    #[test]
    fn changelog_entry_is_the_versions_section() {
        assert_eq!(changelog_entry(LOG, "0.2.0").as_deref(), Some("body line\n\n### 内容\n- a"));
        assert_eq!(changelog_entry(LOG, "0.1.0").as_deref(), Some("old"));
        assert_eq!(changelog_entry(LOG, "0.3.0"), None); // empty
        assert_eq!(changelog_entry(LOG, "0.4.0"), None); // missing
        assert_eq!(changelog_entry(LOG, "0.0.9"), None); // only 0.0.9.1
        assert_eq!(changelog_entry(LOG, "0.2"), None); // only 0.2.0 and 0.2.01
    }

    #[test]
    fn what_keeps_a_version_from_release() {
        let cmake = "cmake_minimum_required(VERSION 3.28)\nproject(RopewayPlugin VERSION 0.1.0 LANGUAGES CXX)\n";
        let cargo = "[package]\nname = \"dbmcp\"\nversion = \"0.1.0\"\n\n[dependencies]\nflate2 = { version = \"1.1.11\" }\n";
        assert_eq!(version_problems("0.1.0", cmake, cargo, LOG), Vec::<String>::new());
        assert_eq!(
            version_problems("0.2.0", cmake, cargo, LOG),
            ["../daz/plugin/CMakeLists.txt has version 0.1.0, the server 0.2.0",
             "rust/Cargo.toml has version 0.1.0, the server 0.2.0"]
        );
        assert_eq!(version_problems("0.1.0", cmake, cargo, "# 更新日志\n"), ["CHANGELOG.md has no entry for 0.1.0"]);
        assert_eq!(version_problems("0.4.0", "project(X)\n", "[x]\n", LOG).len(), 3);
        // a dependency's version is not the package's
        assert_eq!(cargo_version("[dependencies]\nversion = \"9.9.9\"\n[package]\nname = \"x\"\n"), None);
        assert_eq!(server_version("x = 1\n__version__ = \"1.2.3\"\n").as_deref(), Some("1.2.3"));
    }

    #[test]
    fn the_notices_list_the_crates_in_the_exe() {
        let rows = SHIPPED.crates().unwrap();
        assert!(rows.iter().any(|c| c.name == "serde_json"), "{rows:?}");
        assert_eq!(SHIPPED.notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows), Vec::<String>::new());
        for c in &rows {
            license_files(&c.folder, &c.license).unwrap();
        }
        let table = "| crate | 版本 | 许可 |\n|---|---|---|\n| a-b | 1.0.2 | MIT OR Apache-2.0 |\n| c | 0.1.0 | Zlib |\n";
        let row = |name: &str, version: &str, license: &str| Crate {
            name: name.into(), version: version.into(), license: license.into(), folder: PathBuf::new() };
        assert_eq!(
            SHIPPED.notice_problems(&format!("{table}| DazBlenderBridge | GPL-3.0-or-later | x |\n"),
                &[row("a-b", "1.0.2", "MIT OR Apache-2.0"), row("d", "2.0.0", "MIT")]),
            ["THIRD-PARTY-NOTICES.md lacks the crate d 2.0.0 (MIT)",
             "THIRD-PARTY-NOTICES.md lists the crate c 0.1.0, which none of dbmcp.exe, mailbox.pyd and the Daz plugin has"]
        );
    }

    #[test]
    fn package_files() {
        assert!(TOP_FILES.contains(&("CHANGELOG.md", "CHANGELOG.md")));
        let missing: Vec<&str> = TOP_FILES.iter().map(|(_, src)| *src).filter(|src| !util::mcp().join(src).is_file()).collect();
        assert_eq!(missing, Vec::<&str>::new());
    }

    #[test]
    fn install_guide_names_this_version() {
        assert!(read_repo("docs/安装与使用.md").contains(&format!("DazBlenderMCP-{}.zip", version())));
    }

    /// cargo metadata's shape for: dbmcp -> serde_json (normal) -> itoa; -> cc (build); -> a dev-dependency; ->
    /// the workspace's mailbox crate -> memchr; dbmcp-pyd -> pyo3 and the mailbox crate; the plugin's mailbox library ->
    /// the mailbox crate and zmij; the workspace's xtask, which none of them uses.
    #[test]
    fn the_crates_are_what_dbmcp_is_built_from() {
        let pkg = |id: &str, name: &str| {
            serde_json::json!({"id": id, "name": name, "version": "1.0.0", "license": "MIT",
                               "manifest_path": format!("/src/{name}/Cargo.toml")})
        };
        let dep = |pkg: &str, kind: Value| serde_json::json!({"pkg": pkg, "dep_kinds": [{"kind": kind}]});
        let meta = serde_json::json!({
            "workspace_members": ["dbmcp", "mailbox", "pyd", "library", "xtask"],
            "packages": [pkg("dbmcp", "dbmcp"), pkg("xtask", "xtask"), pkg("json", "serde_json"), pkg("itoa", "itoa"),
                         pkg("dev", "devonly"), pkg("cc", "cc"), pkg("only", "xtask-only"),
                         pkg("mailbox", "dazblender-mailbox"), pkg("memchr", "memchr"), pkg("pyd", "dbmcp-pyd"),
                         pkg("pyo3", "pyo3"), pkg("library", "dazblender-mailbox-c"), pkg("zmij", "zmij")],
            "resolve": {"root": null, "nodes": [
                {"id": "dbmcp", "deps": [dep("json", Value::Null), dep("dev", "dev".into()), dep("cc", "build".into()),
                                         dep("mailbox", Value::Null)]},
                {"id": "xtask", "deps": [dep("only", Value::Null)]},
                {"id": "json", "deps": [dep("itoa", Value::Null)]},
                {"id": "mailbox", "deps": [dep("memchr", Value::Null)]},
                {"id": "pyd", "deps": [dep("pyo3", Value::Null), dep("mailbox", Value::Null)]}, {"id": "pyo3", "deps": []},
                {"id": "itoa", "deps": []}, {"id": "dev", "deps": []}, {"id": "cc", "deps": []}, {"id": "only", "deps": []},
                {"id": "memchr", "deps": []}, {"id": "zmij", "deps": []},
                {"id": "library", "deps": [dep("mailbox", Value::Null), dep("zmij", Value::Null)]},
            ]},
        });
        let rows = crates_from(&meta, &SHIPPED).unwrap();
        let names: Vec<&str> = rows.iter().map(|c| c.name.as_str()).collect();
        assert_eq!(names, ["cc", "itoa", "memchr", "pyo3", "serde_json", "zmij"]);
        assert_eq!(rows[1].folder, Path::new("/src/itoa"));
        let mut no_pyd = meta.clone();
        no_pyd["workspace_members"] = serde_json::json!(["dbmcp", "mailbox", "library", "xtask"]);
        assert_eq!(crates_from(&no_pyd, &SHIPPED).unwrap_err(), "cargo metadata has no dbmcp-pyd");
    }

    #[test]
    fn the_release_zip_holds_the_folder() {
        let tmp = scratch("release");
        let dir = tmp.path().join("DazBlenderMCP-0.1.0");
        for (rel, data) in [("安装与使用.md", "guide"), ("daz/dsp_Ropeway.dll", "dll"), ("SHA256SUMS.txt", "x")] {
            fs::create_dir_all(dir.join(rel).parent().unwrap()).unwrap();
            fs::write(dir.join(rel), data).unwrap();
        }
        let path = make_zip(&dir).unwrap();
        let data = fs::read(&path).unwrap();
        let found = zip::entries(&data).unwrap();
        let names: Vec<&str> = found.iter().map(|e| e.name.as_str()).collect();
        assert_eq!(names, ["DazBlenderMCP-0.1.0/SHA256SUMS.txt", "DazBlenderMCP-0.1.0/daz/dsp_Ropeway.dll",
            "DazBlenderMCP-0.1.0/安装与使用.md"]);
        assert_eq!(zip::read(&data, &found[2]).unwrap(), "guide".as_bytes());
        let side = fs::read_to_string(dir.with_file_name("DazBlenderMCP-0.1.0.zip.sha256")).unwrap();
        assert_eq!(side, format!("{}  DazBlenderMCP-0.1.0.zip\n", sha256::hex(&data)));
    }
}
