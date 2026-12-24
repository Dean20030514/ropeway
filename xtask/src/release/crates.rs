// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What the package is built from besides this repository's code: the crates in ropeway.exe, the Blender extension's
//! compiled module and the Daz plugin's mailbox library. The crate table of THIRD-PARTY-NOTICES.md must list exactly
//! them, and THIRD-PARTY-LICENSES.txt is written from them: Rust's standard library and each crate, with the text of its
//! license.

use crate::util;
use serde_json::Value;
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// What the shipped programs are built for.
const TARGET: &str = "x86_64-pc-windows-msvc";
/// The workspace's crates they are built from.
const BUILT_FROM: [&str; 3] = ["ropeway", "dbb-format-py", "dazblender-mailbox-c"];
/// The start of THIRD-PARTY-LICENSES.txt.
const INTRO: &str = "ropeway.exe, the Blender extension's compiled module dbb_format and the Daz plugin's mailbox library are built\n\
                     from Ropeway's source (GPL-3.0-or-later, see LICENSE) with Rust's standard library and the crates below.\n\
                     Each is listed with its license expression and the text of the license it is distributed under here\n\
                     (MIT where it offers MIT).\n";

/// A crate compiled into what is shipped.
#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Crate {
    name: String,
    version: String,
    license: String,
    /// its source, where its license files are
    folder: PathBuf,
}

/// The crates compiled into what is shipped for Windows, from `cargo metadata`.
pub fn shipped() -> Result<Vec<Crate>, String> {
    let out = Command::new(util::cargo())
        .args(["metadata", "--format-version", "1", "--locked", "--filter-platform", TARGET])
        .current_dir(util::root())
        .output()
        .map_err(|e| format!("cargo metadata: {e}"))?;
    if !out.status.success() {
        return Err(format!("cargo metadata failed: {}", String::from_utf8_lossy(&out.stderr).trim()));
    }
    let meta: Value = serde_json::from_slice(&out.stdout).map_err(|e| format!("cargo metadata: {e}"))?;
    crates_from(&meta)
}

/// What the crate table of THIRD-PARTY-NOTICES.md (rows `| name | version | license |`) lacks or lists too many of,
/// against `rows` from `shipped`.
pub fn notice_problems(notices: &str, rows: &[Crate]) -> Vec<String> {
    let listed = notice_rows(notices);
    let wanted: BTreeSet<(String, String, String)> =
        rows.iter().map(|c| (c.name.clone(), c.version.clone(), c.license.clone())).collect();
    let lacks =
        wanted.difference(&listed).map(|(n, v, l)| format!("THIRD-PARTY-NOTICES.md lacks the crate {n} {v} ({l})"));
    let extra = listed
        .difference(&wanted)
        .map(|(n, v, _)| format!("THIRD-PARTY-NOTICES.md lists the crate {n} {v}, which nothing in the package has"));
    lacks.chain(extra).collect()
}

/// What `BUILT_FROM` is built from: the normal dependencies of those crates and theirs, and those of their build scripts;
/// not their dev-dependencies, nor this workspace's own crates.
fn crates_from(meta: &Value) -> Result<Vec<Crate>, String> {
    let members: BTreeSet<&str> = meta["workspace_members"].as_array().into_iter().flatten().filter_map(Value::as_str).collect();
    let packages: BTreeMap<&str, &Value> =
        meta["packages"].as_array().into_iter().flatten().filter_map(|p| Some((p["id"].as_str()?, p))).collect();
    let nodes: BTreeMap<&str, &Value> =
        meta["resolve"]["nodes"].as_array().into_iter().flatten().filter_map(|n| Some((n["id"].as_str()?, n))).collect();
    let mut todo = Vec::new();
    for name in BUILT_FROM {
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
            let mut kinds = dep["dep_kinds"].as_array().into_iter().flatten();
            let used = kinds.any(|k| k["kind"].is_null() || k["kind"] == "build");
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

/// THIRD-PARTY-LICENSES.txt: `INTRO`, then Rust's standard library and each crate of `rows`, with its license.
pub fn licenses_text(rows: &[Crate]) -> Result<String, String> {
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
    let mut parts = vec![INTRO.to_string(), format!("Rust standard library {version} (MIT OR Apache-2.0)\n\n{mit}\n")];
    for c in rows {
        let texts = license_files(&c.folder, &c.license)?.iter().map(|f| read(f)).collect::<Result<Vec<_>, _>>()?;
        parts.push(format!("{} {} ({})\n\n{}\n", c.name, c.version, c.license, texts.join("\n\n")));
    }
    Ok(parts.join(&format!("\n{}\n\n", "=".repeat(80))))
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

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

    /// cargo metadata's shape for: ropeway -> serde_json (normal) -> itoa; -> cc (build); -> a dev-dependency; ->
    /// the workspace's mailbox crate -> memchr; dbb-format-py -> pyo3 and the mailbox crate; the plugin's mailbox library
    /// -> the mailbox crate and zmij; the workspace's xtask, which none of them uses.
    #[test]
    fn the_crates_are_what_ropeway_is_built_from() {
        let pkg = |id: &str, name: &str| {
            serde_json::json!({"id": id, "name": name, "version": "1.0.0", "license": "MIT",
                               "manifest_path": format!("/src/{name}/Cargo.toml")})
        };
        let dep = |pkg: &str, kind: Value| serde_json::json!({"pkg": pkg, "dep_kinds": [{"kind": kind}]});
        let meta = serde_json::json!({
            "workspace_members": ["ropeway", "mailbox", "module", "library", "xtask"],
            "packages": [pkg("ropeway", "ropeway"), pkg("xtask", "xtask"), pkg("json", "serde_json"), pkg("itoa", "itoa"),
                         pkg("dev", "devonly"), pkg("cc", "cc"), pkg("only", "xtask-only"),
                         pkg("mailbox", "dazblender-mailbox"), pkg("memchr", "memchr"), pkg("module", "dbb-format-py"),
                         pkg("pyo3", "pyo3"), pkg("library", "dazblender-mailbox-c"), pkg("zmij", "zmij")],
            "resolve": {"root": null, "nodes": [
                {"id": "ropeway", "deps": [dep("json", Value::Null), dep("dev", "dev".into()), dep("cc", "build".into()),
                                         dep("mailbox", Value::Null)]},
                {"id": "xtask", "deps": [dep("only", Value::Null)]},
                {"id": "json", "deps": [dep("itoa", Value::Null)]},
                {"id": "mailbox", "deps": [dep("memchr", Value::Null)]},
                {"id": "module", "deps": [dep("pyo3", Value::Null), dep("mailbox", Value::Null)]}, {"id": "pyo3", "deps": []},
                {"id": "itoa", "deps": []}, {"id": "dev", "deps": []}, {"id": "cc", "deps": []}, {"id": "only", "deps": []},
                {"id": "memchr", "deps": []}, {"id": "zmij", "deps": []},
                {"id": "library", "deps": [dep("mailbox", Value::Null), dep("zmij", Value::Null)]},
            ]},
        });
        let rows = crates_from(&meta).unwrap();
        let names: Vec<&str> = rows.iter().map(|c| c.name.as_str()).collect();
        assert_eq!(names, ["cc", "itoa", "memchr", "pyo3", "serde_json", "zmij"]);
        assert_eq!(rows[1].folder, Path::new("/src/itoa"));
        let mut without = meta.clone();
        without["workspace_members"] = serde_json::json!(["ropeway", "mailbox", "library", "xtask"]);
        assert_eq!(crates_from(&without).unwrap_err(), "cargo metadata has no dbb-format-py");
    }

    #[test]
    fn the_notice_table_must_match() {
        let row = |name: &str, version: &str, license: &str| Crate {
            name: name.into(), version: version.into(), license: license.into(), folder: PathBuf::new() };
        let rows = [row("a-b", "1.0.2", "MIT OR Apache-2.0"), row("d", "2.0.0", "MIT")];
        let table = "| crate | 版本 | 许可 |\n|---|---|---|\n| a-b | 1.0.2 | MIT OR Apache-2.0 |\n";
        let other = "| Blender 5.2 及以上 | GPL-2.0-or-later | x |\n";
        assert_eq!(notice_problems(&format!("{table}| d | 2.0.0 | MIT |\n{other}"), &rows), Vec::<String>::new());
        assert_eq!(
            notice_problems(&format!("{table}| d | 1.9.0 | MIT |\n{other}"), &rows),
            ["THIRD-PARTY-NOTICES.md lacks the crate d 2.0.0 (MIT)",
             "THIRD-PARTY-NOTICES.md lists the crate d 1.9.0, which nothing in the package has"]
        );
    }

    #[test]
    fn the_notices_list_the_crates_in_what_ships() {
        // the repository's table against cargo metadata: a dependency changed without its row fails here
        let rows = shipped().unwrap();
        assert!(rows.iter().any(|c| c.name == "serde_json"), "{rows:?}");
        let notices = fs::read_to_string(util::root().join("THIRD-PARTY-NOTICES.md")).unwrap();
        assert_eq!(notice_problems(&notices, &rows), Vec::<String>::new());
        for c in &rows {
            license_files(&c.folder, &c.license).unwrap();
        }
    }
}
