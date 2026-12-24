// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask build-release [--no-blender-build]`: a side's release package and its zip, in the side's release/. What
//! each package holds and its own checks are in `mcp.rs` and `bridge.rs`; here is what both do:
//! - The Daz plugin must be built first (`cargo xtask build-daz-plugin`); a DLL built before a file under daz/plugin or
//!   the mailbox crates changed is refused (built: the time of build-daz-plugin's stamp when it names this DLL, else the
//!   DLL's own).
//! - The crate table of the side's THIRD-PARTY-NOTICES.md must list exactly the crates compiled into what it ships
//!   (`Shipped`), and THIRD-PARTY-LICENSES.txt is written from them: Rust's standard library and each crate, with the
//!   text of its license.
//! - The Blender extension zip is rebuilt as `cargo xtask build-blender-ext --zip` does (heavy: Blender 5.3 validates
//!   and builds it in a throwaway profile), unless --no-blender-build is given and dist/ already has this version's.
//! - SHA256SUMS.txt inside the package, <zip>.sha256 next to the zip. Installs nothing.
//!
//! Exit code 0 = built; 1 = a build step or a check of the package failed; 2 = a part is missing or out of date.

use crate::blender_ext;
use crate::daz_plugin;
use crate::side::{self, Side};
use crate::util::{self, take_flag, walk};
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

mod bridge;
#[cfg(windows)]
mod mcp;

#[cfg(windows)]
pub use mcp::{crate_version, server_version};

/// What the shipped programs are built for, and what THIRD-PARTY-LICENSES.txt lists the crates of.
const TARGET: &str = "x86_64-pc-windows-msvc";

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let no_blender_build = take_flag(&mut args, "--no-blender-build");
    if !args.is_empty() {
        println!("usage: cargo xtask build-release [--no-blender-build]");
        return 2;
    }
    side::each(|side| {
        let built = match side {
            #[cfg(windows)]
            Side::Mcp => mcp::build(no_blender_build),
            #[cfg(not(windows))]
            Side::Mcp => Err(2), // side::each leaves it out
            Side::Bridge => bridge::build(no_blender_build),
        };
        built.err().unwrap_or(0)
    })
}

/// Every version of the CMakeLists.txt's project() calls (`^project\(\S+ VERSION (\S+)`).
fn cmake_versions(text: &str) -> Vec<String> {
    text.lines()
        .filter_map(|line| {
            let (name, after) = line.strip_prefix("project(")?.split_once(' ')?;
            let rest = after.strip_prefix("VERSION ")?;
            let version: String = rest.chars().take_while(|c| !c.is_whitespace()).collect();
            (!name.is_empty() && !name.contains(char::is_whitespace) && !version.is_empty()).then_some(version)
        })
        .collect()
}

/// The `version = "..."` before a TOML file's first table (`table` None) or in the table that starts with the line
/// `table`.
fn toml_version(text: &str, table: Option<&str>) -> Option<String> {
    let mut inside = table.is_none();
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') {
            if inside {
                break;
            }
            inside = Some(line) == table;
            continue;
        }
        if inside
            && let Some(rest) = line.strip_prefix("version")
            && let Some(value) = rest.trim_start().strip_prefix('=')
            && let Some(quoted) = value.trim().strip_prefix('"')
        {
            return quoted.split('"').next().filter(|v| !v.is_empty()).map(String::from);
        }
    }
    None
}

/// The version of a Cargo.toml's [package].
#[cfg(windows)]
fn cargo_version(text: &str) -> Option<String> {
    toml_version(text, Some("[package]"))
}

/// The side's built plugin DLL; Err(2), said, when it is not there or older than its sources.
fn built_plugin(side: Side) -> Result<PathBuf, u8> {
    let root = side.root();
    let (out, name) = (root.join("build").join("daz-plugin"), daz_plugin::dll(side));
    let dll = out.join("Release").join(name);
    let Ok(built) = daz_plugin::built_at(&out, name) else {
        println!("no Daz plugin at {}: run cargo xtask build-daz-plugin first", dll.display());
        return Err(2);
    };
    if plugin_sources(side).iter().filter_map(|folder| newest_mtime(folder)).any(|newest| built < newest) {
        println!("the Daz plugin is older than its sources: run cargo xtask build-daz-plugin first");
        return Err(2);
    }
    Ok(dll)
}

/// The folders the side's plugin is built from: its own and the mailbox library's two crates.
fn plugin_sources(side: Side) -> [PathBuf; 3] {
    let crates = util::root().join("crates");
    [side.root().join("daz").join("plugin"), crates.join("mailbox"), crates.join("mailbox-c")]
}

fn newest_mtime(folder: &Path) -> Option<SystemTime> {
    let (files, _) = walk(folder).ok()?;
    files.iter().filter_map(|f| fs::metadata(folder.join(f)).and_then(|m| m.modified()).ok()).max()
}

/// The side's extension zip of `version`, built now unless `keep` and it is there; Err(exit code), said.
fn extension_zip(side: Side, version: &str, keep: bool) -> Result<PathBuf, u8> {
    let zip = side.root().join("dist").join(format!("{}-{version}.zip", blender_ext::id(side)));
    if keep && zip.is_file() {
        return Ok(zip);
    }
    match blender_ext::run(side, None, false, true) {
        0 if zip.is_file() => Ok(zip),
        0 => {
            println!("the extension build did not leave {}", zip.display());
            Err(1)
        }
        code => Err(code),
    }
}

/// A crate compiled into what is shipped.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
struct Crate {
    name: String,
    version: String,
    license: String,
    /// its source, where its license files are
    folder: PathBuf,
}

/// The programs a side ships, for the crates in them.
struct Shipped {
    /// the workspace's crates they are built from
    crates: &'static [&'static str],
    /// whether the crates their build scripts use count too
    build_dependencies: bool,
    /// how a crate they do not have is reported: "..., which <without>"
    without: &'static str,
    /// the start of THIRD-PARTY-LICENSES.txt
    intro: &'static str,
}

impl Shipped {
    /// The crates compiled into them for Windows, from `cargo metadata`.
    fn crates(&self) -> Result<Vec<Crate>, String> {
        let out = Command::new(util::cargo())
            .args(["metadata", "--format-version", "1", "--locked", "--filter-platform", TARGET])
            .current_dir(util::root())
            .output()
            .map_err(|e| format!("cargo metadata: {e}"))?;
        if !out.status.success() {
            return Err(format!("cargo metadata failed: {}", String::from_utf8_lossy(&out.stderr).trim()));
        }
        let meta: Value = serde_json::from_slice(&out.stdout).map_err(|e| format!("cargo metadata: {e}"))?;
        crates_from(&meta, self)
    }

    /// `crates`; Err(2), said, when they cannot be read.
    fn rows(&self) -> Result<Vec<Crate>, u8> {
        self.crates().map_err(|e| {
            println!("{e}");
            2
        })
    }

    /// What the crate table of THIRD-PARTY-NOTICES.md (rows `| name | version | license |`) lacks or lists too many of,
    /// against `rows` from `crates`.
    fn notice_problems(&self, notices: &str, rows: &[Crate]) -> Vec<String> {
        let listed = notice_rows(notices);
        let wanted: BTreeSet<(String, String, String)> =
            rows.iter().map(|c| (c.name.clone(), c.version.clone(), c.license.clone())).collect();
        let lacks =
            wanted.difference(&listed).map(|(n, v, l)| format!("THIRD-PARTY-NOTICES.md lacks the crate {n} {v} ({l})"));
        let extra = listed
            .difference(&wanted)
            .map(|(n, v, _)| format!("THIRD-PARTY-NOTICES.md lists the crate {n} {v}, which {}", self.without));
        lacks.chain(extra).collect()
    }

    /// THIRD-PARTY-LICENSES.txt; Err(2), said, when a license is not found.
    fn licenses(&self, rows: &[Crate]) -> Result<String, u8> {
        licenses_text(self.intro, rows).map_err(|e| {
            println!("THIRD-PARTY-LICENSES.txt: {e}");
            2
        })
    }
}

/// What `shipped` is built from: the normal dependencies of its crates and theirs, with `build_dependencies` those of
/// their build scripts too; not their dev-dependencies, nor this workspace's own crates.
fn crates_from(meta: &Value, shipped: &Shipped) -> Result<Vec<Crate>, String> {
    let members: BTreeSet<&str> = meta["workspace_members"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    let packages: BTreeMap<&str, &Value> =
        meta["packages"].as_array().into_iter().flatten().filter_map(|p| Some((p["id"].as_str()?, p))).collect();
    let nodes: BTreeMap<&str, &Value> =
        meta["resolve"]["nodes"].as_array().into_iter().flatten().filter_map(|n| Some((n["id"].as_str()?, n))).collect();
    let mut todo = Vec::new();
    for name in shipped.crates {
        let start = packages
            .iter()
            .find(|(id, p)| members.contains(**id) && p["name"] == *name)
            .map(|(id, _)| id.to_string())
            .ok_or_else(|| format!("cargo metadata has no {name}"))?;
        todo.push(start);
    }
    let mut found = BTreeSet::new();
    while let Some(id) = todo.pop() {
        let node = nodes.get(id.as_str()).ok_or_else(|| format!("cargo metadata has no node {id}"))?;
        for dep in node["deps"].as_array().into_iter().flatten() {
            let mut kinds = dep["dep_kinds"].as_array().into_iter().flatten();
            let used = kinds.any(|k| k["kind"].is_null() || shipped.build_dependencies && k["kind"] == "build");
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
        .filter(|id| !members.contains(id.as_str()))
        .filter_map(|id| packages.get(id.as_str()))
        .map(|p| Crate {
            name: p["name"].as_str().unwrap_or_default().to_string(),
            version: p["version"].as_str().unwrap_or_default().to_string(),
            license: p["license"].as_str().unwrap_or("<none>").to_string(),
            folder: Path::new(p["manifest_path"].as_str().unwrap_or_default()).parent().map(PathBuf::from).unwrap_or_default(),
        })
        .collect();
    rows.sort();
    Ok(rows)
}

/// The rows `| name | version | license |` of THIRD-PARTY-NOTICES.md's crate table
/// (`^\| ([\w-]+) \| (\d[^ |]*) \| ([^|]+?) \|$`).
fn notice_rows(text: &str) -> BTreeSet<(String, String, String)> {
    text.lines()
        .filter_map(|line| {
            let inner = line.strip_prefix("| ")?.strip_suffix(" |")?;
            let mut cells = inner.splitn(3, " | ");
            let (name, version, license) = (cells.next()?, cells.next()?, cells.next()?.trim());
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

/// The license files a crate is distributed under here: its MIT one when it offers MIT, else its only one; and, for
/// a license its expression adds with AND (`(MIT OR Apache-2.0) AND Unicode-3.0`), that license's own file.
fn license_files(folder: &Path, license: &str) -> Result<Vec<PathBuf>, String> {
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

/// `intro`, then Rust's standard library and each crate of `rows`, with its license.
fn licenses_text(intro: &str, rows: &[Crate]) -> Result<String, String> {
    let rustc = |arg: &str| -> Result<String, String> {
        let out = Command::new("rustc").arg(arg).output().map_err(|e| format!("rustc {arg}: {e}"))?;
        Ok(String::from_utf8_lossy(&out.stdout).trim().to_string())
    };
    let sysroot = rustc("--print=sysroot")?;
    let version = rustc("--version")?;
    let version = version.split_whitespace().nth(1).unwrap_or("?").to_string();
    // LF only, however the crate wrote it
    let read = |path: &Path| {
        fs::read_to_string(path)
            .map(|t| t.replace("\r\n", "\n").replace('\r', "\n").trim().to_string())
            .map_err(|e| format!("{}: {e}", path.display()))
    };
    let mit = read(&Path::new(&sysroot).join("share").join("doc").join("rust").join("licenses").join("MIT.txt"))?;
    let mit = mit.replace("Copyright (c) <year> <copyright holders>", "Copyright (c) The Rust Project Contributors");
    if mit.contains("<copyright holders>") {
        return Err("Rust's MIT.txt has a copyright line of another form".into());
    }
    let mut parts = vec![intro.to_string(), format!("Rust standard library {version} (MIT OR Apache-2.0)\n\n{mit}\n")];
    for c in rows {
        let texts = license_files(&c.folder, &c.license)?.iter().map(|f| read(f)).collect::<Result<Vec<_>, _>>()?;
        parts.push(format!("{} {} ({})\n\n{}\n", c.name, c.version, c.license, texts.join("\n\n")));
    }
    Ok(parts.join(&format!("\n{}\n\n", "=".repeat(80))))
}

/// SHA256SUMS.txt's lines for `files` (relative to `dest`).
fn sums(dest: &Path, files: &[String]) -> std::io::Result<String> {
    let mut text = String::new();
    for rel in files {
        text.push_str(&format!("{}  {rel}\n", sha256::file(&dest.join(rel))?));
    }
    Ok(text)
}

/// <folder>.zip with every file under `folder` (named from its parent: Ferry-<version>/...), and <folder>.zip.sha256.
fn make_zip(folder: &Path) -> std::io::Result<PathBuf> {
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

    #[test]
    fn the_plugin_sources_are_there() {
        for side in [Side::Mcp, Side::Bridge] {
            for folder in plugin_sources(side) {
                assert!(newest_mtime(&folder).is_some(), "{}", folder.display());
            }
        }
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
}
