// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-release [--no-blender-build]` (plan item 6): release/DazBlenderMCP-<version>/ and
//! release/DazBlenderMCP-<version>.zip.
//! - Refuses unless daz/plugin/CMakeLists.txt and rust/Cargo.toml have the version of src/dbmcp (`__version__`),
//!   CHANGELOG.md has an entry for it and the crate table of THIRD-PARTY-NOTICES.md lists the crates in dbmcp.exe
//!   and in the extension's mailbox.pyd (plan item 42).
//! - The Daz plugin must be built first (`cargo xtask build-daz-plugin`); a DLL built before a file under daz/plugin
//!   changed is refused, since the tool script is compiled into it (built: the time of build-daz-plugin's stamp when
//!   it names this DLL, else the DLL's own).
//! - dbmcp.exe, the server and the installer, is built here: `cargo build --release --package dbmcp` (plan item 30).
//! - The Blender extension zip is rebuilt with `build-blender-ext --zip` (heavy: starts Blender 5.3 in a throwaway
//!   profile), unless --no-blender-build is given and dist/ already has this version's zip.
//! - Writes THIRD-PARTY-LICENSES.txt (the license of each crate compiled into dbmcp.exe or mailbox.pyd, and of Rust's standard
//!   library) and SHA256SUMS.txt inside the package, <zip>.sha256 next to the zip, and <name>-notes.md (this
//!   version's CHANGELOG.md entry, for the GitHub release). Installs nothing.
//! Exit code 0 = built; 1 = a build step failed; 2 = a part is missing or out of date. Adapted from Ferry's xtask
//! `release.rs` (same author, GPL-3.0-or-later).

use crate::blender_ext::{self, EXT_ID};
use crate::daz_plugin::{self, DLL_NAME};
use crate::util::{self, walk};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

const TARGET: &str = "x86_64-pc-windows-msvc";
const EXE: &str = "dbmcp.exe";
/// The workspace's crates that are shipped, with the crates compiled into them: dbmcp.exe and the Blender
/// extension's mailbox.pyd (plan item 42).
const SHIPPED: [&str; 2] = ["dbmcp", "dbmcp-pyd"];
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
    fs::read_to_string(util::root().join(rel)).unwrap_or_default()
}

/// Text as Python's universal newlines read it: `\r\n` and `\r` become `\n`.
fn newlines(text: &str) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n")
}

/// The server's version: `__version__ = "..."` in src/dbmcp/__init__.py.
pub fn server_version(init: &str) -> Option<String> {
    init.lines().find_map(|l| {
        let v = l.strip_prefix("__version__ = \"")?;
        let end = v.find('"')?;
        Some(v[..end].to_string())
    })
}

/// The VERSION of CMakeLists.txt's project() call (`^project\(\S+ VERSION (\S+)`), or None.
pub fn cmake_version(text: &str) -> Option<String> {
    text.lines().find_map(|line| {
        let (name, after) = line.strip_prefix("project(")?.split_once(' ')?;
        let rest = after.strip_prefix("VERSION ")?;
        let version: String = rest.chars().take_while(|c| !c.is_whitespace()).collect();
        (!name.is_empty() && !name.contains(char::is_whitespace) && !version.is_empty()).then_some(version)
    })
}

/// The version of Cargo.toml's [package] (`^\[package\][^\[]*?^version = "([^"]+)"`), or None: a line
/// `version = "..."` after a line starting with `[package]` and before the next `[`.
pub fn cargo_version(text: &str) -> Option<String> {
    let mut from = 0;
    while let Some(i) = text[from..].find("[package]") {
        let at = from + i;
        from = at + "[package]".len();
        if at > 0 && text.as_bytes()[at - 1] != b'\n' {
            continue;
        }
        let after = &text[from..];
        let body = &after[..after.find('[').unwrap_or(after.len())];
        let found = body.split('\n').skip(1).find_map(|line| {
            let v = line.strip_prefix("version = \"")?;
            let end = v.find('"')?;
            (end > 0).then(|| v[..end].to_string())
        });
        if found.is_some() {
            return found;
        }
    }
    None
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
    if cmake_version(cmake).as_deref() != Some(version) {
        problems.push(format!("daz/plugin/CMakeLists.txt has version {}, the server {version}", shown(cmake_version(cmake))));
    }
    if cargo_version(cargo).as_deref() != Some(version) {
        problems.push(format!("rust/Cargo.toml has version {}, the server {version}", shown(cargo_version(cargo))));
    }
    if changelog_entry(changelog, version).is_none() {
        problems.push(format!("CHANGELOG.md has no entry for {version}"));
    }
    problems
}

/// A crate compiled into dbmcp.exe or mailbox.pyd.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Crate {
    pub name: String,
    pub version: String,
    pub license: String,
    /// its source, where its license files are
    pub folder: PathBuf,
}

fn cargo() -> std::ffi::OsString {
    std::env::var_os("CARGO").unwrap_or_else(|| "cargo".into())
}

/// The crates compiled into dbmcp.exe or mailbox.pyd, from `cargo metadata`.
pub fn crates(root: &Path) -> Result<Vec<Crate>, String> {
    let out = Command::new(cargo())
        .args(["metadata", "--format-version", "1", "--offline", "--filter-platform", TARGET])
        .current_dir(root)
        .output()
        .map_err(|e| format!("cargo metadata: {e}"))?;
    if !out.status.success() {
        return Err(format!("cargo metadata failed: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    let meta: Value = serde_json::from_slice(&out.stdout).map_err(|e| format!("cargo metadata: {e}"))?;
    crates_from(&meta)
}

/// What the SHIPPED workspace members need to build and run: their normal and build dependencies and theirs, not
/// their dev-dependencies, nor the workspace's own crates.
pub fn crates_from(meta: &Value) -> Result<Vec<Crate>, String> {
    let members: BTreeSet<&str> = meta["workspace_members"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    let packages: BTreeMap<&str, &Value> =
        meta["packages"].as_array().into_iter().flatten().filter_map(|p| Some((p["id"].as_str()?, p))).collect();
    let nodes: BTreeMap<&str, &Value> =
        meta["resolve"]["nodes"].as_array().into_iter().flatten().filter_map(|n| Some((n["id"].as_str()?, n))).collect();
    let mut todo = Vec::new();
    for name in SHIPPED {
        let start = packages
            .iter()
            .find(|(id, p)| members.contains(**id) && p["name"] == name)
            .map(|(id, _)| id.to_string())
            .ok_or_else(|| format!("cargo metadata has no {name}"))?;
        todo.push(start);
    }
    let mut found = BTreeSet::new();
    while let Some(id) = todo.pop() {
        let node = nodes.get(id.as_str()).ok_or_else(|| format!("cargo metadata has no node {id}"))?;
        for dep in node["deps"].as_array().into_iter().flatten() {
            let kinds = dep["dep_kinds"].as_array().into_iter().flatten();
            let used = kinds.clone().any(|k| k["kind"].is_null() || k["kind"] == "build");
            if let Some(pkg) = dep["pkg"].as_str()
                && used
                && found.insert(pkg.to_string())
            {
                todo.push(pkg.to_string());
            }
        }
    }
    let mut rows: Vec<Crate> = found
        .iter()
        .filter(|id| !members.contains(id.as_str())) // the repository's own crates (mailbox/, plan item 42)
        .filter_map(|id| packages.get(id.as_str()))
        .map(|p| Crate {
            name: p["name"].as_str().unwrap_or_default().to_string(),
            version: p["version"].as_str().unwrap_or_default().to_string(),
            license: p["license"].as_str().unwrap_or("None").to_string(),
            folder: Path::new(p["manifest_path"].as_str().unwrap_or_default()).parent().map(PathBuf::from).unwrap_or_default(),
        })
        .collect();
    rows.sort();
    Ok(rows)
}

/// The rows `| name | version | license |` of THIRD-PARTY-NOTICES.md's crate table
/// (`^\| ([\w-]+) \| (\d[^ |]*) \| ([^|]+?) \|$`).
fn notice_rows(text: &str) -> BTreeSet<(String, String, String)> {
    text.split('\n')
        .filter_map(|line| {
            let inner = line.strip_prefix("| ")?.strip_suffix(" |")?;
            let mut cells = inner.splitn(3, " | ");
            let (name, version, license) = (cells.next()?, cells.next()?, cells.next()?);
            let ok = !name.is_empty()
                && name.chars().all(|c| c.is_alphanumeric() || c == '_' || c == '-')
                && version.starts_with(|c: char| c.is_ascii_digit())
                && !version.contains([' ', '|'])
                && !license.is_empty()
                && !license.contains('|');
            ok.then(|| (name.to_string(), version.to_string(), license.to_string()))
        })
        .collect()
}

/// What the crate table of THIRD-PARTY-NOTICES.md lacks or lists too many of, against `rows` from crates().
pub fn notice_problems(notices: &str, rows: &[Crate]) -> Vec<String> {
    let listed = notice_rows(notices);
    let wanted: BTreeSet<(String, String, String)> =
        rows.iter().map(|c| (c.name.clone(), c.version.clone(), c.license.clone())).collect();
    let lacks = wanted.difference(&listed).map(|(n, v, l)| format!("THIRD-PARTY-NOTICES.md lacks the crate {n} {v} ({l})"));
    let extra =
        listed.difference(&wanted).map(|(n, v, _)| format!("THIRD-PARTY-NOTICES.md lists the crate {n} {v}, which neither {EXE} nor mailbox.pyd has"));
    lacks.chain(extra).collect()
}

/// The license files a crate is distributed under here: its MIT one when it offers MIT, else its only one; and, for
/// a license its expression adds with AND (`(MIT OR Apache-2.0) AND Unicode-3.0`), that license's own file.
pub fn license_files(folder: &Path, license: &str) -> Result<Vec<PathBuf>, String> {
    let mut names: Vec<String> = fs::read_dir(folder)
        .map_err(|e| format!("{}: {e}", folder.display()))?
        .filter_map(Result::ok)
        .map(|e| e.file_name().to_string_lossy().into_owned())
        .filter(|n| n.to_uppercase().starts_with("LICENSE") || n.to_uppercase().starts_with("COPYING"))
        .collect();
    names.sort();
    let mut files = Vec::new();
    // the license (or choice of licenses) before an AND, and each one added with AND
    let mut terms = license.split(" AND ").map(|t| t.trim_matches(|c| c == '(' || c == ')' || c == ' '));
    let first = terms.next().unwrap_or_default();
    let added: Vec<&str> = terms.collect();
    let named = |n: &&String, term: &str| {
        let key = term.split(['-', ' ']).next().unwrap_or(term).to_uppercase();
        n.to_uppercase().contains(&key)
    };
    let others: Vec<&String> = names.iter().filter(|n| !added.iter().any(|a| named(n, a))).collect();
    if let Some(mit) = others.iter().find(|n| n.to_uppercase().contains("MIT")).filter(|_| first.contains("MIT")) {
        files.push(folder.join(mit));
    } else {
        match &others[..] {
            [only] => files.push(folder.join(only)),
            _ => return Err(format!("{}: no MIT license and not one license file ({names:?})", folder.display())),
        }
    }
    for term in added {
        match names.iter().find(|n| named(n, term)) {
            Some(n) => files.push(folder.join(n)),
            None => return Err(format!("{}: no license file for {term} ({names:?})", folder.display())),
        }
    }
    Ok(files)
}
/// THIRD-PARTY-LICENSES.txt: Rust's standard library and each crate compiled into dbmcp.exe or mailbox.pyd, with its
/// license.
pub fn licenses_text(rows: &[Crate]) -> Result<String, String> {
    let rustc = |arg: &str| -> Result<String, String> {
        let out = Command::new("rustc").arg(arg).output().map_err(|e| format!("rustc {arg}: {e}"))?;
        Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
    };
    let sysroot = rustc("--print=sysroot")?;
    let version = rustc("--version")?;
    let version = version.split_whitespace().nth(1).unwrap_or("?").to_string();
    let read = |path: &Path| fs::read_to_string(path).map(|t| newlines(&t)).map_err(|e| format!("{}: {e}", path.display()));
    let mit = read(&Path::new(&sysroot).join("share").join("doc").join("rust").join("licenses").join("MIT.txt"))?;
    let mit = mit.trim().replace("Copyright (c) <year> <copyright holders>", "Copyright (c) The Rust Project Contributors");
    if mit.contains("<copyright holders>") {
        return Err("Rust's MIT.txt has a copyright line of another form".into());
    }
    let mut parts = vec![
        "dbmcp.exe and the Blender extension's mailbox.pyd are built from DazBlenderMCP's source\n\
         (GPL-3.0-or-later, see LICENSE) with Rust's standard library and the crates below compiled into them.\n\
         Each is listed with its license expression and the text of the license it is distributed under here\n\
         (MIT where it offers MIT).\n"
            .to_string(),
        format!("Rust standard library {version} (MIT OR Apache-2.0)\n\n{mit}\n"),
    ];
    for c in rows {
        let texts = license_files(&c.folder, &c.license)?.iter().map(|f| read(f).map(|t| t.trim().to_string())).collect::<Result<Vec<_>, _>>()?;
        parts.push(format!("{} {} ({})\n\n{}\n", c.name, c.version, c.license, texts.join("\n\n")));
    }
    Ok(parts.join(&format!("\n{}\n\n", "=".repeat(80))))
}

fn newest_mtime(folder: &Path) -> Option<SystemTime> {
    let (files, _) = walk(folder).ok()?;
    files.iter().filter_map(|f| fs::metadata(folder.join(f)).and_then(|m| m.modified()).ok()).max()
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
    fs::copy(built.dll, dest.join("daz").join(DLL_NAME))?;
    fs::create_dir_all(dest.join("blender"))?;
    fs::copy(built.ext_zip, dest.join("blender").join(built.ext_zip.file_name().expect("a zip file name")))?;
    let (files, _) = walk(&dest)?;
    let mut sums = String::new();
    for rel in &files {
        sums.push_str(&format!("{}  {rel}\n", sha256::file(&dest.join(rel))?));
    }
    fs::write(dest.join("SHA256SUMS.txt"), sums)?;
    Ok(dest)
}

/// <folder>.zip with every file under `folder` (named from its parent: DazBlenderMCP-<version>/...), and
/// <folder>.zip.sha256.
pub fn make_zip(folder: &Path) -> std::io::Result<PathBuf> {
    let base = folder.file_name().expect("a package folder").to_string_lossy().into_owned();
    let path = folder.with_file_name(format!("{base}.zip"));
    let (files, _) = walk(folder)?;
    let mut z = zip::ZipWriter::new(Vec::new());
    for rel in &files {
        z.add(&format!("{base}/{rel}"), &fs::read(folder.join(rel))?)?;
    }
    fs::write(&path, z.finish()?)?;
    let name = path.file_name().expect("a zip file name").to_string_lossy().into_owned();
    fs::write(folder.with_file_name(format!("{name}.sha256")), format!("{}  {name}\n", sha256::file(&path)?))?;
    Ok(path)
}

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let no_blender_build = util::take_flag(&mut args, "--no-blender-build");
    if !args.is_empty() {
        println!("usage: cargo xtask build-release [--no-blender-build]");
        return 2;
    }
    let root = util::root();
    let Some(version) = server_version(&read_repo("src/dbmcp/__init__.py")) else {
        println!("src/dbmcp/__init__.py has no __version__");
        return 2;
    };
    let changelog = read_repo("CHANGELOG.md");
    let mut problems =
        version_problems(&version, &read_repo("daz/plugin/CMakeLists.txt"), &read_repo("rust/Cargo.toml"), &changelog);
    let rows = match crates(&root) {
        Ok(rows) => rows,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    problems.extend(notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows));
    if !problems.is_empty() {
        println!("{}", problems.join("\n"));
        return 2;
    }
    let plugin = root.join("build").join("daz-plugin");
    let dll = plugin.join("Release").join(DLL_NAME);
    let Ok(built) = daz_plugin::built_at(&plugin) else {
        println!("no Daz plugin at {}: run cargo xtask build-daz-plugin first", dll.display());
        return 2;
    };
    if newest_mtime(&root.join("daz").join("plugin")).is_some_and(|newest| built < newest) {
        println!("the Daz plugin is older than its sources: run cargo xtask build-daz-plugin first");
        return 2;
    }
    let licenses = match licenses_text(&rows) {
        Ok(text) => text,
        Err(e) => {
            println!("THIRD-PARTY-LICENSES.txt: {e}");
            return 2;
        }
    };
    // DazBlenderMCP's release profile is the workspace's mcp-release (root plan item 56)
    let build = ["build", "--profile", "mcp-release", "--package", "dbmcp"];
    let status = Command::new(cargo()).args(build).current_dir(&root).status();
    let exe = util::target_dir().join("mcp-release").join(EXE);
    if !matches!(status, Ok(s) if s.success()) || !exe.is_file() {
        return 1;
    }
    let ext_zip = root.join("dist").join(format!("{EXT_ID}-{version}.zip"));
    if (!no_blender_build || !ext_zip.is_file()) && blender_ext::main(&["--zip".to_string()]) != 0 {
        return 1;
    }
    let parts = Built { exe: &exe, dll: &dll, ext_zip: &ext_zip, licenses: &licenses };
    let built = assemble(&root, &root.join("release"), &version, &parts).and_then(|dest| {
        let path = make_zip(&dest)?;
        let notes = format!("{}\n", changelog_entry(&changelog, &version).unwrap_or_default());
        fs::write(dest.with_file_name(format!("DazBlenderMCP-{version}-notes.md")), notes)?;
        Ok(path)
    });
    match built {
        Ok(path) => {
            println!("built {} ({} bytes)", path.display(), fs::metadata(&path).map(|m| m.len()).unwrap_or(0));
            0
        }
        Err(e) => {
            println!("assembling the package failed: {e}");
            1
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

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
        let (cmake, cargo, log) = (read_repo("daz/plugin/CMakeLists.txt"), read_repo("rust/Cargo.toml"), read_repo("CHANGELOG.md"));
        assert_eq!(cmake_version(&cmake), Some(version()));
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
        let cmake = "cmake_minimum_required(VERSION 3.28)\nproject(DazBlenderMCPPlugin VERSION 0.1.0 LANGUAGES CXX)\n";
        let cargo = "[package]\nname = \"dbmcp\"\nversion = \"0.1.0\"\n\n[dependencies]\nflate2 = { version = \"1.1.11\" }\n";
        assert_eq!(version_problems("0.1.0", cmake, cargo, LOG), Vec::<String>::new());
        assert_eq!(
            version_problems("0.2.0", cmake, cargo, LOG),
            ["daz/plugin/CMakeLists.txt has version 0.1.0, the server 0.2.0", "rust/Cargo.toml has version 0.1.0, the server 0.2.0"]
        );
        assert_eq!(version_problems("0.1.0", cmake, cargo, "# 更新日志\n"), ["CHANGELOG.md has no entry for 0.1.0"]);
        assert_eq!(version_problems("0.4.0", "project(X)\n", "[x]\n", LOG).len(), 3);
        // a dependency's version is not the package's
        assert_eq!(cargo_version("[dependencies]\nversion = \"9.9.9\"\n[package]\nname = \"x\"\n"), None);
        assert_eq!(server_version("x = 1\n__version__ = \"1.2.3\"\n").as_deref(), Some("1.2.3"));
    }

    #[test]
    fn the_notices_list_the_crates_in_the_exe() {
        let rows = crates(&util::root()).unwrap();
        assert!(rows.iter().any(|c| c.name == "serde_json"), "{rows:?}");
        assert_eq!(notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows), Vec::<String>::new());
        for c in &rows {
            license_files(&c.folder, &c.license).unwrap();
        }
        let table = "| crate | 版本 | 许可 |\n|---|---|---|\n| a-b | 1.0.2 | MIT OR Apache-2.0 |\n| c | 0.1.0 | Zlib |\n";
        let row = |name: &str, version: &str, license: &str| Crate {
            name: name.into(), version: version.into(), license: license.into(), folder: PathBuf::new() };
        assert_eq!(
            notice_problems(&format!("{table}| DazBlenderBridge | GPL-3.0-or-later | x |\n"),
                &[row("a-b", "1.0.2", "MIT OR Apache-2.0"), row("d", "2.0.0", "MIT")]),
            ["THIRD-PARTY-NOTICES.md lacks the crate d 2.0.0 (MIT)",
             "THIRD-PARTY-NOTICES.md lists the crate c 0.1.0, which neither dbmcp.exe nor mailbox.pyd has"]
        );
    }

    #[test]
    fn package_files() {
        assert!(TOP_FILES.contains(&("CHANGELOG.md", "CHANGELOG.md")));
        let missing: Vec<&str> = TOP_FILES.iter().map(|(_, src)| *src).filter(|src| !util::root().join(src).is_file()).collect();
        assert_eq!(missing, Vec::<&str>::new());
    }

    #[test]
    fn install_guide_names_this_version() {
        assert!(read_repo("docs/安装与使用.md").contains(&format!("DazBlenderMCP-{}.zip", version())));
    }

    /// cargo metadata's shape for: dbmcp -> serde_json (normal) -> itoa; -> cc (build); -> a dev-dependency; ->
    /// the workspace's mailbox crate -> memchr; dbmcp-pyd -> pyo3 and the mailbox crate; the workspace's xtask,
    /// which neither uses.
    #[test]
    fn the_crates_are_what_dbmcp_is_built_from() {
        let pkg = |id: &str, name: &str| {
            serde_json::json!({"id": id, "name": name, "version": "1.0.0", "license": "MIT",
                               "manifest_path": format!("/src/{name}/Cargo.toml")})
        };
        let dep = |pkg: &str, kind: Value| serde_json::json!({"pkg": pkg, "dep_kinds": [{"kind": kind}]});
        let meta = serde_json::json!({
            "workspace_members": ["dbmcp", "mailbox", "pyd", "xtask"],
            "packages": [pkg("dbmcp", "dbmcp"), pkg("xtask", "xtask"), pkg("json", "serde_json"), pkg("itoa", "itoa"),
                         pkg("dev", "devonly"), pkg("cc", "cc"), pkg("only", "xtask-only"),
                         pkg("mailbox", "dbmcp-mailbox"), pkg("memchr", "memchr"), pkg("pyd", "dbmcp-pyd"),
                         pkg("pyo3", "pyo3")],
            "resolve": {"root": null, "nodes": [
                {"id": "dbmcp", "deps": [dep("json", Value::Null), dep("dev", "dev".into()), dep("cc", "build".into()),
                                         dep("mailbox", Value::Null)]},
                {"id": "xtask", "deps": [dep("only", Value::Null)]},
                {"id": "json", "deps": [dep("itoa", Value::Null)]},
                {"id": "mailbox", "deps": [dep("memchr", Value::Null)]},
                {"id": "pyd", "deps": [dep("pyo3", Value::Null), dep("mailbox", Value::Null)]}, {"id": "pyo3", "deps": []},
                {"id": "itoa", "deps": []}, {"id": "dev", "deps": []}, {"id": "cc", "deps": []}, {"id": "only", "deps": []},
                {"id": "memchr", "deps": []},
            ]},
        });
        let rows = crates_from(&meta).unwrap();
        let names: Vec<&str> = rows.iter().map(|c| c.name.as_str()).collect();
        assert_eq!(names, ["cc", "itoa", "memchr", "pyo3", "serde_json"]);
        assert_eq!(rows[1].folder, Path::new("/src/itoa"));
        let mut no_pyd = meta.clone();
        no_pyd["workspace_members"] = serde_json::json!(["dbmcp", "mailbox", "xtask"]);
        assert_eq!(crates_from(&no_pyd).unwrap_err(), "cargo metadata has no dbmcp-pyd");
    }

    #[test]
    fn the_mit_license_is_chosen() {
        let tmp = scratch("licenses");
        for name in ["LICENSE-APACHE", "LICENSE-MIT", "README.md"] {
            fs::write(tmp.path().join(name), name).unwrap();
        }
        let p = |name: &str| tmp.path().join(name);
        assert_eq!(license_files(tmp.path(), "MIT OR Apache-2.0").unwrap(), [p("LICENSE-MIT")]);
        // a license added with AND comes with its own file; without that file the crate is refused
        fs::write(p("LICENSE-UNICODE"), "u").unwrap();
        assert_eq!(license_files(tmp.path(), "(MIT OR Apache-2.0) AND Unicode-3.0").unwrap(), [p("LICENSE-MIT"), p("LICENSE-UNICODE")]);
        fs::remove_file(p("LICENSE-UNICODE")).unwrap();
        assert!(license_files(tmp.path(), "(MIT OR Apache-2.0) AND Unicode-3.0").is_err());
        fs::remove_file(p("LICENSE-MIT")).unwrap();
        assert_eq!(license_files(tmp.path(), "MIT OR Apache-2.0").unwrap(), [p("LICENSE-APACHE")]);
        fs::write(p("COPYING"), "x").unwrap();
        assert!(license_files(tmp.path(), "MIT OR Apache-2.0").is_err());
    }

    #[test]
    fn the_release_zip_holds_the_folder() {
        let tmp = scratch("release");
        let dir = tmp.path().join("DazBlenderMCP-0.1.0");
        for (rel, data) in [("安装与使用.md", "guide"), ("daz/dsp_DazBlenderMCP.dll", "dll"), ("SHA256SUMS.txt", "x")] {
            fs::create_dir_all(dir.join(rel).parent().unwrap()).unwrap();
            fs::write(dir.join(rel), data).unwrap();
        }
        let path = make_zip(&dir).unwrap();
        let data = fs::read(&path).unwrap();
        let found = zip::entries(&data).unwrap();
        let names: Vec<&str> = found.iter().map(|e| e.name.as_str()).collect();
        assert_eq!(names, ["DazBlenderMCP-0.1.0/SHA256SUMS.txt", "DazBlenderMCP-0.1.0/daz/dsp_DazBlenderMCP.dll",
            "DazBlenderMCP-0.1.0/安装与使用.md"]);
        assert_eq!(zip::read(&data, &found[2]).unwrap(), "guide".as_bytes());
        let side = fs::read_to_string(dir.with_file_name("DazBlenderMCP-0.1.0.zip.sha256")).unwrap();
        assert_eq!(side, format!("{}  DazBlenderMCP-0.1.0.zip\n", sha256::hex(&data)));
    }
}
