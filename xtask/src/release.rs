// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `cargo xtask build-release [--no-blender-build]` (plan item 11.2): release/Ferry-<version>/,
//! release/Ferry-<version>.zip and its .sha256.
//! - Every version in the repository must agree (`versions()`): the extension manifest, exporter.PLUGIN_VERSION, the
//!   Daz scripts' PLUGIN_VERSION, the plugin's CMake project version, the newest CHANGELOG entry.
//! - The Daz plugin must be built first (`cargo xtask build-daz-plugin`); a DLL older than any file under daz/plugin
//!   is refused.
//! - The Blender extension zip is rebuilt with `python -I tools/build_blender_ext.py --zip` (heavy: Blender 5.3
//!   validates and builds it in a throwaway profile), unless --no-blender-build is given and dist/ already holds this
//!   version's zip.
//! - Then `audit()`: nothing from the DS6 SDK, no Daz content, no __pycache__ (inside the extension zip too), and
//!   SHA256SUMS.txt matches every file. Installs nothing.
//!
//! Exit code 0 = built and audited; 1 = a check failed; 2 = a part is missing or out of date.

use crate::util::{self, copy_tree, walk};
use crate::{sha256, zip};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

const NAME: &str = "Ferry";
const EXT_ID: &str = "dbb_bridge"; // tools/build_blender_ext.py EXT_ID
const DLL_NAME: &str = "dsp_DazBlenderBridge.dll";
/// package path: repository path
pub const TOP_FILES: [(&str, &str); 9] = [
    ("install.cmd", "packaging/install.cmd"),
    ("uninstall.cmd", "packaging/uninstall.cmd"),
    ("install.py", "packaging/install.py"),
    ("README.md", "README.md"),
    ("安装与使用.md", "docs/安装与使用.md"),
    ("CHANGELOG.md", "CHANGELOG.md"),
    ("LICENSE", "LICENSE"),
    ("LICENSE-EXCEPTION.txt", "LICENSE-EXCEPTION.txt"),
    ("THIRD-PARTY-NOTICES.md", "THIRD-PARTY-NOTICES.md"),
];
// never in a release: the DS6 SDK (licensed to the user), Daz content, build leftovers
const FORBIDDEN_DIRS: [&str; 5] = ["__pycache__", "include", "dzcore", "data", "Runtime"];
const FORBIDDEN_SUFFIXES: [&str; 14] =
    [".pyc", ".lib", ".h", ".hpp", ".exp", ".pdb", ".obj", ".duf", ".dsf", ".dhdm", ".dso", ".tip", ".blend", ".blend1"];

fn dll(root: &Path) -> PathBuf {
    root.join("build").join("daz-plugin").join("Release").join(DLL_NAME)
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

/// A word with no spaces: `\S+`.
fn word(s: &str) -> bool {
    !s.is_empty() && !s.contains(char::is_whitespace)
}

/// The top-level `version = "..."` of a TOML file (before its first table).
fn toml_version(text: &str) -> String {
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') {
            break;
        }
        if let Some(rest) = line.strip_prefix("version")
            && let Some(value) = rest.trim_start().strip_prefix('=')
        {
            let value = value.trim();
            if let Some(v) = value.strip_prefix('"').and_then(|v| v.split('"').next()) {
                return v.to_string();
            }
        }
    }
    "<no version>".into()
}

/// {where: version} for every place that states the plugins' version; `read` gives a repository file's text.
pub fn versions(read: &dyn Fn(&str) -> String) -> BTreeMap<&'static str, String> {
    let mut found = BTreeMap::new();
    found.insert("blender/dbb_bridge/blender_manifest.toml", toml_version(&read("blender/dbb_bridge/blender_manifest.toml")));
    found.insert(
        "blender/dbb_bridge/exporter.py",
        one(lines_between(&read("blender/dbb_bridge/exporter.py"), "PLUGIN_VERSION = \"", "\"", false)),
    );
    found.insert(
        "daz/Scripts/DazBlenderBridge/dbb_export.js",
        one(lines_between(&read("daz/Scripts/DazBlenderBridge/dbb_export.js"), "const PLUGIN_VERSION = \"", "\";", false)),
    );
    let import = read("daz/Scripts/DazBlenderBridge/dbb_import.js");
    let indented: Vec<String> = import
        .lines()
        .filter(|l| l.starts_with(char::is_whitespace))
        .flat_map(|l| lines_between(l.trim_start(), "PLUGIN_VERSION: \"", "\",", true))
        .collect();
    found.insert("daz/Scripts/DazBlenderBridge/dbb_import.js", one(indented));
    let cmake: Vec<String> = read("daz/plugin/CMakeLists.txt")
        .lines()
        .filter_map(|l| {
            let mut parts = l.strip_prefix("project(")?.splitn(3, ' ');
            let (name, keyword, rest) = (parts.next()?, parts.next()?, parts.next()?);
            let (version, _) = rest.split_once(' ')?;
            (word(name) && keyword == "VERSION" && word(version)).then(|| version.to_string())
        })
        .collect();
    found.insert("daz/plugin/CMakeLists.txt", one(cmake));
    found.insert(
        "tests/daz/check_link_g9.py",
        one(lines_between(&read("tests/daz/check_link_g9.py"), "PLUGIN_VERSION = \"", "\"", true)),
    );
    let link = read("tests/link_g9.py");
    let started: Vec<String> = link
        .match_indices("\"plugin ")
        .filter_map(|(i, m)| {
            let rest = &link[i + m.len()..];
            let (version, after) = rest.split_once(' ')?;
            (word(version) && after.starts_with("started\"")).then(|| version.to_string())
        })
        .collect();
    found.insert("tests/link_g9.py", one(started));
    // the newest entry: a release needs its changelog
    let newest = read("CHANGELOG.md")
        .lines()
        .filter_map(|l| {
            let v = l.strip_prefix("## ")?;
            let v: String = v.chars().take_while(|c| c.is_ascii_digit() || *c == '.').collect();
            let parts: Vec<&str> = v.split('.').collect();
            (parts.len() >= 3 && parts[..3].iter().all(|p| !p.is_empty())).then(|| parts[..3].join("."))
        })
        .next()
        .unwrap_or_else(|| "<no entry>".into());
    found.insert("CHANGELOG.md", newest);
    found
}

fn read_repo(rel: &str) -> String {
    fs::read_to_string(util::root().join(rel)).unwrap_or_default()
}

/// The one version, or Err naming the places that disagree.
pub fn version(read: &dyn Fn(&str) -> String) -> Result<String, String> {
    let found = versions(read);
    let distinct: std::collections::BTreeSet<&String> = found.values().collect();
    match distinct.into_iter().collect::<Vec<_>>()[..] {
        [one] => Ok(one.clone()),
        _ => {
            let list: Vec<String> = found.iter().map(|(k, v)| format!("{k} = {v}")).collect();
            Err(format!("versions differ: {}", list.join(", ")))
        }
    }
}

fn newest_mtime(folder: &Path) -> Option<SystemTime> {
    let (files, _) = walk(folder).ok()?;
    files.iter().filter_map(|f| fs::metadata(folder.join(f)).and_then(|m| m.modified()).ok()).max()
}

/// copytree's ignore patterns `__pycache__`, `*.pyc`, `*.tmp` (case ignored, as fnmatch on Windows).
fn build_leftover(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc") || lower.ends_with(".tmp")
}

fn sums(dest: &Path, files: &[String]) -> std::io::Result<String> {
    let mut text = String::new();
    for rel in files {
        text.push_str(&format!("{}  {rel}\n", sha256::file(&dest.join(rel))?));
    }
    Ok(text)
}

/// Writes <out>/Ferry-<ver>/ from the repository and the built parts; returns its path.
pub fn assemble(root: &Path, out: &Path, ver: &str, dll: &Path, ext_zip: &Path) -> std::io::Result<PathBuf> {
    let dest = out.join(format!("{NAME}-{ver}"));
    if dest.is_dir() {
        fs::remove_dir_all(&dest)?;
    }
    fs::create_dir_all(&dest)?;
    for (rel, src) in TOP_FILES {
        fs::copy(root.join(src), dest.join(rel))?;
    }
    fs::write(dest.join("VERSION"), format!("{ver}\n"))?;
    let scripts = root.join("daz").join("Scripts").join("DazBlenderBridge");
    copy_tree(&scripts, &dest.join("Content").join("Scripts").join("DazBlenderBridge"), &build_leftover)?;
    fs::create_dir_all(dest.join("daz"))?;
    fs::copy(dll, dest.join("daz").join(DLL_NAME))?;
    fs::create_dir_all(dest.join("blender"))?;
    fs::copy(ext_zip, dest.join("blender").join(ext_zip.file_name().expect("a zip file name")))?;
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
pub fn forbidden(names: &[String]) -> Vec<String> {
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
pub fn audit(folder: &Path) -> Vec<String> {
    let Ok((files, dirs)) = walk(folder) else { return vec![format!("cannot read {}", folder.display())] };
    let mut all: Vec<String> = files.iter().chain(&dirs).cloned().collect();
    all.sort();
    let mut problems: Vec<String> = forbidden(&all).into_iter().map(|n| format!("must not ship: {n}")).collect();
    for z in files.iter().filter(|f| f.ends_with(".zip")) {
        match zip::names(&folder.join(z)) {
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
    let required = TOP_FILES.iter().map(|(rel, _)| rel.to_string()).chain([
        "VERSION".to_string(),
        format!("daz/{DLL_NAME}"),
        "Content/Scripts/DazBlenderBridge/Load from Blender.dsa".to_string(),
        "Content/Scripts/DazBlenderBridge/Send to Blender.dsa".to_string(),
    ]);
    for rel in required {
        if !actual.iter().any(|a| **a == rel) {
            problems.push(format!("missing: {rel}"));
        }
    }
    if !actual.iter().any(|f| f.starts_with(&format!("blender/{EXT_ID}-")) && f.ends_with(".zip")) {
        problems.push(format!("missing: blender/{EXT_ID}-<version>.zip"));
    }
    problems
}

/// <folder>.zip with every file under `folder` (named from its parent: Ferry-<ver>/...), and <folder>.zip.sha256.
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
    let ver = match version(&read_repo) {
        Ok(v) => v,
        Err(e) => {
            println!("{e}");
            return 2;
        }
    };
    let missing: Vec<&str> = TOP_FILES.iter().map(|(_, src)| *src).filter(|src| !root.join(src).is_file()).collect();
    if !missing.is_empty() {
        println!("missing in the repository: {}", missing.join(", "));
        return 2;
    }
    let dll = dll(&root);
    let Ok(built) = fs::metadata(&dll).and_then(|m| m.modified()) else {
        println!("no Daz plugin at {}: run cargo xtask build-daz-plugin first", dll.display());
        return 2;
    };
    if newest_mtime(&root.join("daz").join("plugin")).is_some_and(|newest| built < newest) {
        println!("the Daz plugin is older than its sources: run cargo xtask build-daz-plugin first");
        return 2;
    }
    let ext_zip = root.join("dist").join(format!("{EXT_ID}-{ver}.zip"));
    if !no_blender_build || !ext_zip.is_file() {
        let python = match util::require_python("the extension build") {
            Ok(p) => p,
            Err(e) => {
                println!("{e}");
                return 2;
            }
        };
        let status = Command::new(python).args(["-I", "tools/build_blender_ext.py", "--zip"]).current_dir(&root).status();
        if !matches!(status, Ok(s) if s.success()) || !ext_zip.is_file() {
            println!("the extension build did not leave {}", ext_zip.display());
            return 1;
        }
    }
    let dest = match assemble(&root, &root.join("release"), &ver, &dll, &ext_zip) {
        Ok(d) => d,
        Err(e) => {
            println!("assembling the package failed: {e}");
            return 1;
        }
    };
    let problems = audit(&dest);
    for p in &problems {
        println!("FAIL {p}");
    }
    if !problems.is_empty() {
        return 1;
    }
    match make_zip(&dest) {
        Ok(path) => {
            let size = fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
            println!("built {} ({size} bytes), audit passed", path.display());
            0
        }
        Err(e) => {
            println!("writing the zip failed: {e}");
            1
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::tests::scratch;

    #[test]
    fn versions_agree() {
        let found = versions(&read_repo);
        let distinct: std::collections::BTreeSet<&String> = found.values().collect();
        assert_eq!(distinct.len(), 1, "{found:?}");
        let v = version(&read_repo).unwrap();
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
        assert_eq!(toml_version("id = \"x\"\nversion = \"1.2.3\"\n[build]\nversion = \"9\"\n"), "1.2.3");
        assert_eq!(lines_between("PLUGIN_VERSION = \"1.0\"\nPLUGIN_VERSION = \"2\" # x\n", "PLUGIN_VERSION = \"", "\"", false), ["1.0"]);
        let text = |rel: &str| match rel {
            "daz/plugin/CMakeLists.txt" => "project(Dbb VERSION 0.4.0 LANGUAGES CXX)\n".to_string(),
            "tests/link_g9.py" => "x = \"plugin 0.4.0 started\" + \"plugin 0.4.0 started\"\n".to_string(),
            "CHANGELOG.md" => "# Log\n## 0.4.0 (2026-12-11)\n## 0.3.0\n".to_string(),
            _ => String::new(),
        };
        let found = versions(&text);
        assert_eq!(found["daz/plugin/CMakeLists.txt"], "0.4.0");
        assert_eq!(found["tests/link_g9.py"], "<2 matches>");
        assert_eq!(found["CHANGELOG.md"], "0.4.0");
        assert_eq!(found["blender/dbb_bridge/exporter.py"], "<0 matches>");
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
            let mut z = zip::ZipWriter::new(Vec::new());
            z.add("blender_manifest.toml", b"id = 'dbb_bridge'\n").unwrap();
            z.add("dbb_format/schema.py", b"").unwrap();
            if let Some(name) = extra {
                z.add(name, b"").unwrap();
            }
            self.write("blender/dbb_bridge-0.1.0.zip", &z.finish().unwrap());
        }

        fn sums(&self) {
            let (files, _) = walk(&self.dir).unwrap();
            let files: Vec<String> = files.into_iter().filter(|f| f != "SHA256SUMS.txt").collect();
            fs::write(self.dir.join("SHA256SUMS.txt"), sums(&self.dir, &files).unwrap()).unwrap();
        }
    }

    fn package() -> Package {
        let tmp = scratch("release");
        let dir = tmp.path().join("Ferry-0.1.0");
        let p = Package { _tmp: tmp, dir };
        let rels = TOP_FILES.iter().map(|(rel, _)| rel.to_string()).chain(
            ["VERSION", "daz/dsp_DazBlenderBridge.dll", "Content/Scripts/DazBlenderBridge/Load from Blender.dsa",
             "Content/Scripts/DazBlenderBridge/Send to Blender.dsa"]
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
        p.write("Content/Scripts/DazBlenderBridge/__pycache__/x.pyc", b"x");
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
        p.ext(Some("dbb_format/__pycache__/schema.cpython-313.pyc"));
        p.sums();
        assert!(audit(&p.dir).iter().any(|q| q.contains(":dbb_format/__pycache__")));
    }

    #[test]
    fn checksums() {
        let p = package();
        p.sums();
        p.write("README.md", b"changed after the sums");
        p.write("extra.txt", b"x");
        fs::remove_file(p.dir.join("CHANGELOG.md")).unwrap();
        let problems = audit(&p.dir);
        for expected in
            ["checksum differs: README.md", "not in SHA256SUMS.txt: extra.txt", "listed but missing: CHANGELOG.md", "missing: CHANGELOG.md"]
        {
            assert!(problems.iter().any(|q| q == expected), "{expected}: {problems:?}");
        }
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
        let found = zip::entries(&data).unwrap();
        let names: Vec<&str> = found.iter().map(|e| e.name.as_str()).collect();
        assert!(names.contains(&"Ferry-0.1.0/安装与使用.md") && names.contains(&"Ferry-0.1.0/SHA256SUMS.txt"), "{names:?}");
        let readme = found.iter().find(|e| e.name == "Ferry-0.1.0/README.md").unwrap();
        assert_eq!(zip::read(&data, readme).unwrap(), b"README.md");
        let side = fs::read_to_string(p.dir.with_file_name("Ferry-0.1.0.zip.sha256")).unwrap();
        assert_eq!(side, format!("{}  Ferry-0.1.0.zip\n", sha256::hex(&data)));
    }
}
