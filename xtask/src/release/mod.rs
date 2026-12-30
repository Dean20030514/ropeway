// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-release [--no-blender-build]`: the release package release/Ropeway-<version>/ and its zip (root
//! plan item 72). Installs nothing, publishes nothing.
//! - Every version in the repository must agree (`versions`), and CHANGELOG.md needs an entry for it.
//! - The Daz plugin must be built first (`cargo xtask build-daz-plugin`); a DLL built before a file under daz/plugin or
//!   the mailbox crates changed is refused (built: the time of build-daz-plugin's stamp when it names this DLL, else
//!   the DLL's own).
//! - The crate table of THIRD-PARTY-NOTICES.md must match what ships, and THIRD-PARTY-LICENSES.txt is written
//!   (`crates.rs`).
//! - ropeway.exe, the server and the installer, is built here with the workspace's profile mcp-release and the C++
//!   runtime inside: it starts on a computer without the VC++ redistributable.
//! - The Blender extension zip is rebuilt as `cargo xtask build-blender-ext --zip` does (heavy: Blender 5.3 validates
//!   and builds it in a throwaway profile), unless --no-blender-build is given and dist/ already has this version's.
//! - Then `audit`: nothing from the DS6 SDK, no Daz content, no __pycache__ (inside the extension zip too), no folder of
//!   this computer in the programs, no C++ runtime DLL that ropeway.exe asks for, every file there, and SHA256SUMS.txt
//!   matches them.
//! - Next to the zip: its .sha256, and <name>-notes.md, this version's changelog entry for the GitHub release.
//!
//! Exit code 0 = built; 1 = a build step or a check of the package failed; 2 = a part is missing or out of date.

use crate::blender_ext;
use crate::daz_plugin;
use crate::util::{self, copy_tree, take_flag, walk};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

mod crates;

const NAME: &str = "Ropeway";
const EXE: &str = "ropeway.exe";
/// Where a content directory has the Daz scripts.
const SCRIPTS: &str = "Scripts/Ropeway";
const LICENSES: &str = "THIRD-PARTY-LICENSES.txt";
const NOTICES: &str = "THIRD-PARTY-NOTICES.md";

/// package path: repository path
const FILES: [(&str, &str); 6] = [
    (GUIDE, "docs/安装与使用.md"),
    ("参考.md", "docs/参考.md"), // the two link to each other
    ("更新日志.md", CHANGELOG),
    ("LICENSE", "LICENSE"),
    ("LICENSE-EXCEPTION.txt", "LICENSE-EXCEPTION.txt"),
    (NOTICES, NOTICES),
];
const GUIDE: &str = "安装与使用.md";
const CHANGELOG: &str = "CHANGELOG.md";

const SERVER: &str = "crates/ropeway/Cargo.toml";
const INSTALLER: &str = "crates/installer/Cargo.toml";
const PLUGIN: &str = "daz/plugin/CMakeLists.txt";
const MANIFEST: &str = "blender/ropeway/blender_manifest.toml";
const EXPORTER: &str = "blender/ropeway/exporter.py";
const IMPORT_SCRIPT: &str = "daz/scripts/dbb_import.js";
/// The plugin version the link's live acceptance expects Daz to report.
const ACCEPT_LINK: &str = "xtask/src/accept/transfer/link_g9.rs";

// never in a release: the DS6 SDK (licensed to the user), Daz content, build leftovers
const FORBIDDEN_DIRS: [&str; 5] = ["__pycache__", "include", "dzcore", "data", "Runtime"];
const FORBIDDEN_SUFFIXES: [&str; 14] =
    [".pyc", ".lib", ".h", ".hpp", ".exp", ".pdb", ".obj", ".duf", ".dsf", ".dhdm", ".dso", ".tip", ".blend", ".blend1"];

pub fn main(args: &[String]) -> u8 {
    let mut args = args.to_vec();
    let no_blender_build = take_flag(&mut args, "--no-blender-build");
    if !args.is_empty() {
        println!("usage: cargo xtask build-release [--no-blender-build]");
        return 2;
    }
    build(no_blender_build).err().unwrap_or(0)
}

/// The release package's folder of `version`: release/Ropeway-<version>; its zip is beside it.
#[cfg(windows)]
pub fn package(version: &str) -> PathBuf {
    util::root().join("release").join(format!("{NAME}-{version}"))
}

// ---- versions -------------------------------------------------------------------------------------------------------

/// The [package] version of the crate whose Cargo.toml is `manifest`, "0.0.0" when there is none.
#[cfg(windows)]
pub fn crate_version(manifest: &Path) -> String {
    let text = fs::read_to_string(manifest).unwrap_or_default();
    toml_version(&text, Some("[package]")).unwrap_or_else(|| "0.0.0".to_string())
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
pub fn toml_version(text: &str, table: Option<&str>) -> Option<String> {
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

/// The one value a line pattern finds in `text`, or `<n matches>`.
fn one(found: Vec<String>) -> String {
    if found.len() == 1 { found.into_iter().next().unwrap() } else { format!("<{} matches>", found.len()) }
}

/// The value between `start` and `end` on each line that is `start` + value + `end` + `rest` (`rest_allowed`).
fn lines_between(text: &str, start: &str, end: &str, rest_allowed: bool) -> Vec<String> {
    text.lines()
        .filter_map(|line| {
            let after = line.strip_prefix(start)?;
            let close = after.find(end)?;
            let value = &after[..close];
            let ok = !value.is_empty() && (rest_allowed || close + end.len() == after.len());
            ok.then(|| value.to_string())
        })
        .collect()
}

/// The version super::toml_version finds, or `<no version>`.
fn toml(text: &str, table: Option<&str>) -> String {
    toml_version(text, table).unwrap_or_else(|| "<no version>".into())
}

/// {where: version} for every place that states the version; `read` gives a repository file's text.
fn versions(read: &dyn Fn(&str) -> String) -> BTreeMap<&'static str, String> {
    let mut found = BTreeMap::new();
    for rel in [SERVER, INSTALLER] {
        found.insert(rel, toml(&read(rel), Some("[package]")));
    }
    found.insert(MANIFEST, toml(&read(MANIFEST), None));
    found.insert(PLUGIN, one(cmake_versions(&read(PLUGIN))));
    found.insert(EXPORTER, one(lines_between(&read(EXPORTER), "PLUGIN_VERSION = \"", "\"", false)));
    // dbb_export.js keeps its own line: accept daz 19 reads the version there
    for rel in ["daz/scripts/dbb_export.js", "daz/scripts/dbb_util.js"] {
        found.insert(rel, one(lines_between(&read(rel), "const PLUGIN_VERSION = \"", "\";", false)));
    }
    let import = read(IMPORT_SCRIPT);
    let indented: Vec<String> = import
        .lines()
        .filter(|l| l.starts_with(char::is_whitespace))
        .flat_map(|l| lines_between(l.trim_start(), "PLUGIN_VERSION: \"", "\",", true))
        .collect();
    found.insert(IMPORT_SCRIPT, one(indented));
    found.insert(ACCEPT_LINK, one(lines_between(&read(ACCEPT_LINK), "pub const PLUGIN_VERSION: &str = \"", "\";", false)));
    found
}

fn read_repo(rel: &str) -> String {
    fs::read_to_string(util::root().join(rel)).unwrap_or_default()
}

/// The one version, or Err naming the places that disagree.
fn version(read: &dyn Fn(&str) -> String) -> Result<String, String> {
    let found = versions(read);
    let distinct: BTreeSet<&String> = found.values().collect();
    match distinct.into_iter().collect::<Vec<_>>()[..] {
        [one] => Ok(one.clone()),
        _ => {
            let list: Vec<String> = found.iter().map(|(k, v)| format!("{k} = {v}")).collect();
            Err(format!("versions differ: {}", list.join(", ")))
        }
    }
}

/// The body of CHANGELOG.md's '## <version>' section, up to the next '## ' heading; None if missing or empty.
fn changelog_entry(text: &str, version: &str) -> Option<String> {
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

/// The GitHub release's text: the changelog's entry for `version`.
fn notes(read: &dyn Fn(&str) -> String, version: &str) -> Result<String, String> {
    let entry = changelog_entry(&read(CHANGELOG), version);
    entry.map(|e| format!("{e}\n")).ok_or_else(|| format!("{CHANGELOG} has no entry for {version}"))
}

// ---- the built parts ------------------------------------------------------------------------------------------------

/// The built plugin DLL; Err(2), said, when it is not there or older than its sources.
fn built_plugin() -> Result<PathBuf, u8> {
    let out = daz_plugin::build_folder();
    let dll = daz_plugin::built_in(&out);
    let Ok(built) = daz_plugin::built_at(&out) else {
        println!("no Daz plugin at {}: run cargo xtask build-daz-plugin first", dll.display());
        return Err(2);
    };
    if plugin_sources().iter().filter_map(|folder| newest_mtime(folder)).any(|newest| built < newest) {
        println!("the Daz plugin is older than its sources: run cargo xtask build-daz-plugin first");
        return Err(2);
    }
    Ok(dll)
}

/// The folders the plugin is built from: its own and the mailbox library's two crates.
fn plugin_sources() -> [PathBuf; 3] {
    let crates = util::root().join("crates");
    [daz_plugin::source(), crates.join("mailbox"), crates.join("mailbox-c")]
}

fn newest_mtime(folder: &Path) -> Option<SystemTime> {
    let (files, _) = walk(folder).ok()?;
    files.iter().filter_map(|f| fs::metadata(folder.join(f)).and_then(|m| m.modified()).ok()).max()
}

/// The extension's zip, which must be of `version`, built now unless `keep` and it is there; Err(exit code), said.
fn extension_zip(version: &str, keep: bool) -> Result<PathBuf, u8> {
    let (zip, found) = (blender_ext::zip_file(), blender_ext::version());
    if found != version {
        println!("the Blender extension has version {found}, the package {version}");
        return Err(2);
    }
    if keep && zip.is_file() {
        return Ok(zip);
    }
    match blender_ext::run(None, true) {
        0 if zip.is_file() => Ok(zip),
        0 => {
            println!("the extension build did not leave {}", zip.display());
            Err(1)
        }
        code => Err(code),
    }
}

/// ropeway.exe, built now; Err(1), said. The C++ runtime is linked in here only: the plugin's library must take the
/// DLL's (/MD), and the module dbb_format is loaded by a Blender that has it.
fn program() -> Result<PathBuf, u8> {
    let runtime = r#"target.x86_64-pc-windows-msvc.rustflags=["-Ctarget-feature=+crt-static"]"#;
    let build = ["build", "--profile", "mcp-release", "--locked", "--package", "ropeway", "--config", runtime];
    let status = Command::new(util::cargo()).args(build).current_dir(util::root()).status();
    let exe = util::target_dir().join("mcp-release").join(EXE);
    if !matches!(status, Ok(s) if s.success()) || !exe.is_file() {
        println!("building it did not leave {}", exe.display());
        return Err(1);
    }
    Ok(exe)
}

/// The built parts a package is made of, besides the repository's files.
struct Built<'a> {
    exe: &'a Path,
    dll: &'a Path,
    ext_zip: &'a Path,
    /// THIRD-PARTY-LICENSES.txt
    licenses: &'a str,
}

// ---- the package ----------------------------------------------------------------------------------------------------

/// copytree's ignore patterns `__pycache__`, `*.pyc`, `*.tmp` (case ignored, as fnmatch on Windows).
fn build_leftover(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc") || lower.ends_with(".tmp")
}

/// Writes <out>/Ropeway-<version>/ from the repository `root` and the built parts; returns its path.
fn assemble(root: &Path, out: &Path, version: &str, built: &Built) -> std::io::Result<PathBuf> {
    let dest = out.join(format!("{NAME}-{version}"));
    if dest.is_dir() {
        fs::remove_dir_all(&dest)?;
    }
    for folder in ["docs", "daz", "blender"] {
        fs::create_dir_all(dest.join(folder))?;
    }
    for (rel, src) in FILES {
        fs::copy(root.join(src), dest.join(rel))?;
    }
    fs::copy(built.exe, dest.join(EXE))?;
    fs::write(dest.join(LICENSES), built.licenses)?;
    fs::write(dest.join("VERSION"), format!("{version}\n"))?;
    copy_tree(&root.join("daz").join("scripts"), &dest.join("Content").join(SCRIPTS), &build_leftover)?;
    fs::copy(built.dll, dest.join("daz").join(daz_plugin::DLL))?;
    fs::copy(built.ext_zip, dest.join("blender").join(built.ext_zip.file_name().expect("a zip file name")))?;
    let (files, _) = walk(&dest)?;
    fs::write(dest.join("SHA256SUMS.txt"), sums(&dest, &files)?)?;
    Ok(dest)
}

/// Python's os.path.splitext(name)[1]: the last dot's suffix, unless only dots come before it.
fn extension(name: &str) -> &str {
    match name.rfind('.') {
        Some(i) if name[..i].chars().any(|c| c != '.') => &name[i..],
        _ => "",
    }
}

/// The paths among `names` (forward slashes; folders end in `/`) that must not be in a release.
fn forbidden(names: &[String]) -> Vec<String> {
    names
        .iter()
        .filter(|name| {
            let parts: Vec<&str> = name.trim_matches('/').split('/').collect();
            let folders = if name.ends_with('/') { &parts[..] } else { &parts[..parts.len() - 1] };
            let last = parts[parts.len() - 1];
            folders.iter().any(|p| FORBIDDEN_DIRS.contains(p))
                || FORBIDDEN_SUFFIXES.contains(&extension(last).to_lowercase().as_str())
        })
        .cloned()
        .collect()
}

/// Problems with a built package folder (empty when it is fine).
fn audit(folder: &Path) -> Vec<String> {
    let mut problems = audit_files(folder);
    let here = build_folders();
    let mut look = |name: &str, data: &[u8], words: &[String]| {
        problems.extend(holds(data, words).into_iter().map(|w| format!("{name} holds {w}")));
    };
    // a file that is missing or no zip is said already
    let read = |rel: &str| fs::read(folder.join(rel)).unwrap_or_default();
    look(EXE, &read(EXE), &[&here[..], &RUNTIME.map(String::from)].concat());
    let dll = format!("daz/{}", daz_plugin::DLL);
    look(&dll, &read(&dll), &here);
    for z in fs::read_dir(folder.join("blender")).into_iter().flatten().flatten() {
        let data = fs::read(z.path()).unwrap_or_default();
        for e in crate::zip::entries(&data).unwrap_or_default().iter().filter(|e| MODULES.contains(&extension(&e.name))) {
            look(&e.name, &crate::zip::read(&data, e).unwrap_or_default(), &here);
        }
    }
    problems
}

/// What the extension's compiled modules end in: Windows and Linux.
const MODULES: [&str; 2] = [".pyd", ".so"];

/// The C++ runtime's DLLs, as an import table names them.
const RUNTIME: [&str; 2] = ["VCRUNTIME140", "api-ms-win-crt-"];

/// The folders a compiler could leave in a program: cargo's packages, this user's folder and this repository.
fn build_folders() -> Vec<String> {
    let mut out = vec![r".cargo\registry".to_string(), ".cargo/registry".to_string()];
    let own = [util::env_nonempty("USERPROFILE").map(PathBuf::from), Some(util::root())];
    for folder in own.into_iter().flatten() {
        let text = folder.display().to_string();
        out.extend([text.replace('\\', "/"), text]);
    }
    out
}

/// Those of `words` that `data` holds, upper or lower case.
fn holds(data: &[u8], words: &[String]) -> Vec<String> {
    let low = data.to_ascii_lowercase();
    let found = |w: &&String| {
        let w = w.to_ascii_lowercase();
        low.windows(w.len()).any(|x| x == w.as_bytes())
    };
    words.iter().filter(found).cloned().collect()
}

/// The files of the package: none that must not ship, all that must, as SHA256SUMS.txt lists them.
fn audit_files(folder: &Path) -> Vec<String> {
    let Ok((files, dirs)) = walk(folder) else { return vec![format!("cannot read {}", folder.display())] };
    let mut all: Vec<String> = files.iter().chain(&dirs).cloned().collect();
    all.sort();
    let mut problems: Vec<String> = forbidden(&all).into_iter().map(|n| format!("must not ship: {n}")).collect();
    for z in files.iter().filter(|f| f.ends_with(".zip")) {
        match crate::zip::names(&folder.join(z)) {
            Ok(names) => problems.extend(forbidden(&names).into_iter().map(|n| format!("must not ship: {z}:{n}"))),
            Err(e) => problems.push(format!("cannot read {z}: {e}")),
        }
    }
    let Ok(text) = fs::read_to_string(folder.join("SHA256SUMS.txt")) else {
        problems.push("SHA256SUMS.txt is missing".into());
        return problems;
    };
    let listed: Vec<(String, String)> = text
        .split('\n')
        .filter(|l| !l.is_empty())
        .map(|l| {
            let (h, rel) = l.split_once("  ").unwrap_or((l, ""));
            (rel.to_string(), h.to_string())
        })
        .collect();
    let actual: Vec<&String> = files.iter().filter(|f| *f != "SHA256SUMS.txt").collect();
    let is_listed = |f: &str| listed.iter().any(|(rel, _)| rel == f);
    problems.extend(actual.iter().filter(|f| !is_listed(f)).map(|f| format!("not in SHA256SUMS.txt: {f}")));
    problems.extend(
        listed.iter().filter(|(rel, _)| !actual.contains(&rel)).map(|(rel, _)| format!("listed but missing: {rel}")),
    );
    for f in &actual {
        if let Some((_, h)) = listed.iter().find(|(rel, _)| rel == *f)
            && sha256::file(&folder.join(f)).ok().as_ref() != Some(h)
        {
            problems.push(format!("checksum differs: {f}"));
        }
    }
    let required = FILES.iter().map(|(rel, _)| rel.to_string()).chain([
        EXE.to_string(),
        LICENSES.to_string(),
        "VERSION".to_string(),
        format!("daz/{}", daz_plugin::DLL),
        format!("Content/{SCRIPTS}/Load from Blender.dsa"),
        format!("Content/{SCRIPTS}/Send to Blender.dsa"),
    ]);
    for rel in required {
        if !actual.iter().any(|a| **a == rel) {
            problems.push(format!("missing: {rel}"));
        }
    }
    let ext = blender_ext::ID;
    if !actual.iter().any(|f| f.starts_with(&format!("blender/{ext}-")) && f.ends_with(".zip")) {
        problems.push(format!("missing: blender/{ext}-<version>.zip"));
    }
    problems
}

/// SHA256SUMS.txt's lines for `files` (relative to `dest`).
fn sums(dest: &Path, files: &[String]) -> std::io::Result<String> {
    let mut text = String::new();
    for rel in files {
        text.push_str(&format!("{}  {rel}\n", sha256::file(&dest.join(rel))?));
    }
    Ok(text)
}

/// <folder>.zip with every file under `folder` (named from its parent: Ropeway-<version>/...), and <folder>.zip.sha256.
fn make_zip(folder: &Path) -> std::io::Result<PathBuf> {
    let base = folder.file_name().expect("a package folder").to_string_lossy().into_owned();
    let path = folder.with_file_name(format!("{base}.zip"));
    let (files, _) = walk(folder)?;
    let mut z = crate::zip::ZipWriter::new(Vec::new());
    for rel in &files {
        z.add(&format!("{base}/{rel}"), &fs::read(folder.join(rel))?)?;
    }
    fs::write(&path, z.finish()?)?;
    let name = path.file_name().expect("a zip file name").to_string_lossy().into_owned();
    fs::write(folder.with_file_name(format!("{name}.sha256")), format!("{}  {name}\n", sha256::file(&path)?))?;
    Ok(path)
}

/// Builds the package and audits it; Err(exit code), said.
fn build(no_blender_build: bool) -> Result<(), u8> {
    let root = util::root();
    let said = |code: u8| {
        move |e: String| {
            println!("{e}");
            code
        }
    };
    let version = version(&read_repo).map_err(said(2))?;
    let notes = notes(&read_repo, &version).map_err(said(2))?;
    let missing: Vec<&str> = FILES.iter().map(|(_, src)| *src).filter(|src| !root.join(src).is_file()).collect();
    if !missing.is_empty() {
        println!("missing in the repository: {}", missing.join(", "));
        return Err(2);
    }
    let rows = crates::shipped().map_err(said(2))?;
    let stale = crates::notice_problems(&read_repo(NOTICES), &rows);
    if !stale.is_empty() {
        println!("{}", stale.join("\n"));
        return Err(2);
    }
    let licenses = crates::licenses_text(&rows).map_err(|e| said(2)(format!("{LICENSES}: {e}")))?;
    let dll = built_plugin()?;
    let exe = program()?;
    let ext_zip = extension_zip(&version, no_blender_build)?;
    let parts = Built { exe: &exe, dll: &dll, ext_zip: &ext_zip, licenses: &licenses };
    let dest = assemble(&root, &root.join("release"), &version, &parts)
        .map_err(|e| said(1)(format!("assembling the package failed: {e}")))?;
    let problems = audit(&dest);
    for p in &problems {
        println!("FAIL {p}");
    }
    if !problems.is_empty() {
        return Err(1);
    }
    let zip = make_zip(&dest)
        .and_then(|zip| {
            fs::write(dest.with_file_name(format!("{NAME}-{version}-notes.md")), &notes)?;
            Ok(zip)
        })
        .map_err(|e| said(1)(format!("writing the zip failed: {e}")))?;
    let size = fs::metadata(&zip).map(|m| m.len()).unwrap_or(0);
    println!("built {} ({size} bytes), audit passed", zip.display());
    Ok(())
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

    #[test]
    fn the_plugin_sources_are_there() {
        for folder in plugin_sources() {
            assert!(newest_mtime(&folder).is_some(), "{}", folder.display());
        }
    }

    #[test]
    fn versions_agree() {
        let found = versions(&read_repo);
        let distinct: BTreeSet<&String> = found.values().collect();
        assert_eq!(distinct.len(), 1, "{found:?}");
        let v = version(&read_repo).unwrap();
        notes(&read_repo, &v).unwrap();
        let parts: Vec<&str> = v.split('.').collect();
        assert!(parts.len() == 3 && parts.iter().all(|p| !p.is_empty() && p.chars().all(|c| c.is_ascii_digit())), "{v}");
    }

    #[test]
    fn a_differing_version_is_caught() {
        let bumped = |rel: &str| {
            let text = read_repo(rel);
            if rel.ends_with("dbb_import.js") { text.replace("PLUGIN_VERSION: \"", "PLUGIN_VERSION: \"9") } else { text }
        };
        let err = version(&bumped).unwrap_err();
        assert!(err.contains("dbb_import.js = 9"), "{err}");
    }

    #[test]
    fn version_patterns() {
        assert_eq!(toml("id = \"x\"\nversion = \"1.2.3\"\n[build]\nversion = \"9\"\n", None), "1.2.3");
        // a dependency's version is not the package's
        let cargo = "[package]\nname = \"x\"\n# the version\nversion = \"0.4.0\"\n[dependencies]\ny = { version = \"9\" }\n";
        assert_eq!(toml(cargo, Some("[package]")), "0.4.0");
        assert_eq!(toml("[workspace]\nversion = \"1\"\n[package]\nname = \"x\"\n", Some("[package]")), "<no version>");
        assert_eq!(lines_between("PLUGIN_VERSION = \"1.0\"\nPLUGIN_VERSION = \"2\" # x\n", "PLUGIN_VERSION = \"", "\"", false), ["1.0"]);
        let text = |rel: &str| match rel {
            PLUGIN => "cmake_minimum_required(VERSION 3.28)\nproject(Dbb VERSION 0.4.0 LANGUAGES CXX)\n".to_string(),
            ACCEPT_LINK => "pub const PLUGIN_VERSION: &str = \"0.4.0\";\n".repeat(2),
            INSTALLER => "[package]\nname = \"dazblender-installer\"\nversion = \"0.4.1\"\n".to_string(),
            _ => String::new(),
        };
        let found = versions(&text);
        assert_eq!(found[PLUGIN], "0.4.0");
        assert_eq!(found[INSTALLER], "0.4.1");
        assert_eq!(found[SERVER], "<no version>");
        assert_eq!(found[ACCEPT_LINK], "<2 matches>");
        assert_eq!(found[EXPORTER], "<0 matches>");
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
    fn the_notes_are_the_changelogs_entry() {
        let log = |rel: &str| if rel == "CHANGELOG.md" { LOG.to_string() } else { String::new() };
        assert_eq!(notes(&log, "0.1.0").unwrap(), "old\n");
        assert_eq!(notes(&log, "0.4.0").unwrap_err(), "CHANGELOG.md has no entry for 0.4.0");
    }

    #[test]
    fn package_files() {
        let missing: Vec<&str> = FILES.iter().map(|(_, src)| *src).filter(|src| !util::root().join(src).is_file()).collect();
        assert_eq!(missing, Vec::<&str>::new());
        // the guide names this version's zip
        let v = version(&read_repo).unwrap();
        assert!(read_repo("docs/安装与使用.md").contains(&format!("{NAME}-{v}.zip")));
    }

    struct Package {
        _tmp: crate::util::TempDir,
        dir: PathBuf,
    }

    impl Package {
        fn write(&self, rel: &str, data: &[u8]) {
            let path = self.dir.join(rel);
            fs::create_dir_all(path.parent().unwrap()).unwrap();
            fs::write(path, data).unwrap();
        }

        fn ext(&self, extra: Option<&str>) {
            let mut z = crate::zip::ZipWriter::new(Vec::new());
            z.add("blender_manifest.toml", b"id = 'ropeway'\n").unwrap();
            z.add("dbb_format.pyd", b"").unwrap();
            if let Some(name) = extra {
                z.add(name, b"").unwrap();
            }
            self.write("blender/ropeway-0.1.0.zip", &z.finish().unwrap());
        }

        fn sums(&self) {
            let (files, _) = walk(&self.dir).unwrap();
            let files: Vec<String> = files.into_iter().filter(|f| f != "SHA256SUMS.txt").collect();
            fs::write(self.dir.join("SHA256SUMS.txt"), sums(&self.dir, &files).unwrap()).unwrap();
        }
    }

    fn package() -> Package {
        let tmp = scratch("release");
        let dir = tmp.path().join("Ropeway-0.1.0");
        let p = Package { _tmp: tmp, dir };
        let rels = FILES.iter().map(|(rel, _)| rel.to_string()).chain(
            [EXE, LICENSES, "VERSION", "daz/dsp_Ropeway.dll",
             "Content/Scripts/Ropeway/Load from Blender.dsa", "Content/Scripts/Ropeway/Send to Blender.dsa"]
            .map(String::from),
        );
        for rel in rels {
            p.write(&rel, rel.as_bytes());
        }
        p.ext(None);
        p
    }

    #[test]
    fn a_good_package_passes() {
        let p = package();
        p.sums();
        assert_eq!(audit(&p.dir), Vec::<String>::new());
    }

    #[test]
    fn pycache_and_sdk_and_content_are_caught() {
        let p = package();
        p.write("Content/Scripts/Ropeway/__pycache__/x.pyc", b"x");
        p.write("daz/include/dzapp.h", b"x");
        p.write("daz/dzcore.lib", b"x");
        p.write("Content/data/DAZ 3D/Genesis 9/morph.dsf", b"x");
        p.sums();
        let problems = audit(&p.dir);
        for name in ["__pycache__", "dzapp.h", "dzcore.lib", "morph.dsf"] {
            assert!(problems.iter().any(|q| q.contains(name)), "{name}: {problems:?}");
        }
    }

    #[test]
    fn an_empty_pycache_folder_is_caught() {
        let p = package();
        fs::create_dir_all(p.dir.join("Content").join("__pycache__")).unwrap();
        p.sums();
        assert!(audit(&p.dir).iter().any(|q| q.contains("__pycache__")));
    }

    #[test]
    fn inside_the_extension_zip() {
        let p = package();
        p.ext(Some("__pycache__/importer.cpython-313.pyc"));
        p.sums();
        assert!(audit(&p.dir).iter().any(|q| q.contains(":__pycache__")));
    }

    #[test]
    fn checksums() {
        let p = package();
        p.sums();
        p.write("LICENSE", b"changed after the sums");
        p.write("extra.txt", b"x");
        fs::remove_file(p.dir.join(GUIDE)).unwrap();
        let problems = audit(&p.dir);
        for expected in
            ["checksum differs: LICENSE", "not in SHA256SUMS.txt: extra.txt", "listed but missing: 安装与使用.md", "missing: 安装与使用.md"]
        {
            assert!(problems.iter().any(|q| q == expected), "{expected}: {problems:?}");
        }
    }

    #[test]
    fn what_the_compiler_leaves_in_a_program_is_caught() {
        let p = package();
        let says = |rel: &str, data: &[u8]| {
            p.write(rel, data);
            p.sums();
            audit(&p.dir)
        };
        let dll = "daz/dsp_Ropeway.dll";
        let path = br"\0C:\Users\someone\.cargo\registry\src\index.crates.io-1\serde_json-1.0.157\src\de.rs\0";
        assert_eq!(says(EXE, path), [r"ropeway.exe holds .cargo\registry"]);
        assert_eq!(says(EXE, b"\0vcruntime140.dll\0API-MS-WIN-CRT-heap-l1-1-0.dll\0"),
                   ["ropeway.exe holds VCRUNTIME140", "ropeway.exe holds api-ms-win-crt-"]);
        // a folder every Windows has, one of the program's own defaults
        assert_eq!(says(EXE, br"C:\Users\Public\Documents"), Vec::<String>::new());
        assert_eq!(says(dll, b"VCRUNTIME140.dll"), Vec::<String>::new()); // Daz Studio brings it
        let root = util::root().display().to_string();
        assert!(says(dll, format!(r"{root}\crates\x.rs").as_bytes()).contains(&format!("{dll} holds {root}")));
        p.write(dll, b"x");
        let mut z = crate::zip::ZipWriter::new(Vec::new());
        z.add("dbb_format.pyd", b"/home/x/.cargo/registry/src/a.rs").unwrap();
        assert_eq!(says("blender/ropeway-0.1.0.zip", &z.finish().unwrap()), ["dbb_format.pyd holds .cargo/registry"]);
    }

    #[test]
    fn suffixes_as_python_reads_them() {
        assert_eq!(extension("a.tar.gz"), ".gz");
        assert_eq!(extension(".pyc"), "");
        assert_eq!(extension("..x"), "");
        assert_eq!(extension("x."), ".");
        assert_eq!(forbidden(&["a/B.PDB".into(), "data/".into(), "ok/readme".into()]), ["a/B.PDB", "data/"]);
    }

    #[test]
    fn the_release_zip_holds_the_folder() {
        let p = package();
        p.sums();
        let path = make_zip(&p.dir).unwrap();
        let data = fs::read(&path).unwrap();
        let found = crate::zip::entries(&data).unwrap();
        let names: Vec<&str> = found.iter().map(|e| e.name.as_str()).collect();
        assert!(names.contains(&"Ropeway-0.1.0/安装与使用.md") && names.contains(&"Ropeway-0.1.0/SHA256SUMS.txt"), "{names:?}");
        let license = found.iter().find(|e| e.name == "Ropeway-0.1.0/LICENSE").unwrap();
        assert_eq!(crate::zip::read(&data, license).unwrap(), b"LICENSE");
        let side = fs::read_to_string(p.dir.with_file_name("Ropeway-0.1.0.zip.sha256")).unwrap();
        assert_eq!(side, format!("{}  Ropeway-0.1.0.zip\n", sha256::hex(&data)));
    }

    #[test]
    fn the_program_is_required() {
        let p = package();
        fs::remove_file(p.dir.join(EXE)).unwrap();
        fs::remove_file(p.dir.join(LICENSES)).unwrap();
        p.sums();
        let problems = audit(&p.dir);
        for expected in [format!("missing: {EXE}"), format!("missing: {LICENSES}")] {
            assert!(problems.contains(&expected), "{expected}: {problems:?}");
        }
    }
}
