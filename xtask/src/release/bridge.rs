// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Ferry's `cargo xtask build-release [--no-blender-build]` (Ferry plan item 11.2): release/Ferry-<version>/,
//! release/Ferry-<version>.zip and its .sha256.
//! - Every version in the repository must agree (`versions()`): the extension manifest, exporter.PLUGIN_VERSION, the
//!   Daz scripts' PLUGIN_VERSION, the plugin's CMake project version, the installer crate's version, the newest
//!   CHANGELOG entry.
//! - The installer is built here (plan item 22): `cargo build --release -p ferry-install` for Windows, as
//!   ferry-install.exe at the package's root.
//! - Then `audit()`: nothing from the DS6 SDK, no Daz content, no __pycache__ (inside the extension zip too), and
//!   SHA256SUMS.txt matches every file.
use super::{Shipped, cmake_versions, make_zip, sums, toml_version};
use crate::blender_ext;
use crate::daz_plugin;
use crate::util::{self, copy_tree, walk};
use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

const NAME: &str = "Ferry";
/// The installer: its crate and the file the package has it as.
const INSTALLER_CRATE: &str = "ferry-install";
const INSTALLER: &str = "ferry-install.exe";
/// The plugin version the link's live acceptance expects Daz to report, from the side's folder; like the Daz scripts,
/// the plugin and the Blender extension, at the repository root.
const ACCEPT_LINK: &str = "../xtask/src/accept/bridge/link_g9.rs";
const PLUGIN: &str = "../daz/plugin/CMakeLists.txt";
const MANIFEST: &str = "../blender/ropeway/blender_manifest.toml";
const EXPORTER: &str = "../blender/ropeway/exporter.py";
/// Where a content directory has the Daz scripts.
const SCRIPTS: &str = "Scripts/Ropeway";
const LICENSES: &str = "THIRD-PARTY-LICENSES.txt";
/// The installer, the extension's module and the plugin's library, without what only their build scripts need: that is
/// in none of them.
const SHIPPED: Shipped = Shipped {
    crates: &[INSTALLER_CRATE, "dbb-format-py", "dazblender-mailbox-c"],
    build_dependencies: false,
    without: "none of ferry-install.exe, dbb_format.pyd and the Daz plugin has",
    intro: "ferry-install.exe, the Blender extension's compiled module dbb_format and the Daz plugin's mailbox library are\n\
            built from Ferry's source (GPL-3.0-or-later, see LICENSE) with Rust's standard library and the crates below\n\
            compiled into them. Each is listed with its license expression and the text of the license it is\n\
            distributed under here (MIT where it offers MIT).\n",
};

/// package path: repository path
pub const TOP_FILES: [(&str, &str); 8] = [
    ("install.cmd", "packaging/install.cmd"),
    ("uninstall.cmd", "packaging/uninstall.cmd"),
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

/// {where: version} for every place that states the plugins' version; `read` gives a repository file's text.
pub fn versions(read: &dyn Fn(&str) -> String) -> BTreeMap<&'static str, String> {
    let mut found = BTreeMap::new();
    found.insert(MANIFEST, toml(&read(MANIFEST), None));
    found.insert(EXPORTER, one(lines_between(&read(EXPORTER), "PLUGIN_VERSION = \"", "\"", false)));
    // dbb_export.js keeps its own line: DazBlenderMCP reads the version there (its installer and accept daz 19)
    for rel in ["../daz/scripts/dbb_export.js", "../daz/scripts/dbb_util.js"] {
        found.insert(rel, one(lines_between(&read(rel), "const PLUGIN_VERSION = \"", "\";", false)));
    }
    let import = read("../daz/scripts/dbb_import.js");
    let indented: Vec<String> = import
        .lines()
        .filter(|l| l.starts_with(char::is_whitespace))
        .flat_map(|l| lines_between(l.trim_start(), "PLUGIN_VERSION: \"", "\",", true))
        .collect();
    found.insert("../daz/scripts/dbb_import.js", one(indented));
    found.insert(PLUGIN, one(cmake_versions(&read(PLUGIN))));
    found.insert("packaging/installer/Cargo.toml", toml(&read("packaging/installer/Cargo.toml"), Some("[package]")));
    found.insert(
        ACCEPT_LINK,
        one(lines_between(&read(ACCEPT_LINK), "pub const PLUGIN_VERSION: &str = \"", "\";", false)),
    );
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
    fs::read_to_string(util::bridge().join(rel)).unwrap_or_default()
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

/// copytree's ignore patterns `__pycache__`, `*.pyc`, `*.tmp` (case ignored, as fnmatch on Windows).
fn build_leftover(name: &str) -> bool {
    let lower = name.to_ascii_lowercase();
    lower == "__pycache__" || lower.ends_with(".pyc") || lower.ends_with(".tmp")
}

/// The built parts a package is made of, besides the repository's files.
pub struct Built<'a> {
    pub dll: &'a Path,
    pub ext_zip: &'a Path,
    pub installer: &'a Path,
    /// THIRD-PARTY-LICENSES.txt
    pub licenses: &'a str,
}

/// Writes <out>/Ferry-<ver>/ from the repository and the built parts; returns its path.
pub fn assemble(root: &Path, out: &Path, ver: &str, built: &Built) -> std::io::Result<PathBuf> {
    let (dll, ext_zip) = (built.dll, built.ext_zip);
    let dest = out.join(format!("{NAME}-{ver}"));
    if dest.is_dir() {
        fs::remove_dir_all(&dest)?;
    }
    fs::create_dir_all(&dest)?;
    for (rel, src) in TOP_FILES {
        fs::copy(root.join(src), dest.join(rel))?;
    }
    fs::copy(built.installer, dest.join(INSTALLER))?;
    fs::write(dest.join(LICENSES), built.licenses)?;
    fs::write(dest.join("VERSION"), format!("{ver}\n"))?;
    copy_tree(&util::daz_scripts(), &dest.join("Content").join(SCRIPTS), &build_leftover)?;
    fs::create_dir_all(dest.join("daz"))?;
    fs::copy(dll, dest.join("daz").join(daz_plugin::DLL))?;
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
        INSTALLER.to_string(),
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

/// Builds the package and audits it; Err(exit code), said.
pub fn build(no_blender_build: bool) -> Result<(), u8> {
    let root = util::bridge();
    let said = |code: u8| move |e: String| {
        println!("{e}");
        code
    };
    let ver = version(&read_repo).map_err(said(2))?;
    let missing: Vec<&str> = TOP_FILES.iter().map(|(_, src)| *src).filter(|src| !root.join(src).is_file()).collect();
    if !missing.is_empty() {
        println!("missing in the repository: {}", missing.join(", "));
        return Err(2);
    }
    let dll = super::built_plugin()?;
    let rows = SHIPPED.rows()?;
    let stale = SHIPPED.notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows);
    if !stale.is_empty() {
        println!("{}", stale.join("\n"));
        return Err(2);
    }
    let licenses = SHIPPED.licenses(&rows)?;
    let status = Command::new(util::cargo())
        .args(["build", "--release", "--locked", "-j", "4", "-p", INSTALLER_CRATE, "--target", super::TARGET])
        .current_dir(&root)
        .status();
    let installer = util::target_dir().join(super::TARGET).join("release").join(INSTALLER);
    if !matches!(status, Ok(s) if s.success()) || !installer.is_file() {
        println!("building the installer did not leave {}", installer.display());
        return Err(1);
    }
    let ext_zip = super::extension_zip(&ver, no_blender_build)?;
    let parts = Built { dll: &dll, ext_zip: &ext_zip, installer: &installer, licenses: &licenses };
    let dest = assemble(&root, &root.join("release"), &ver, &parts)
        .map_err(|e| said(1)(format!("assembling the package failed: {e}")))?;
    let problems = audit(&dest);
    for p in &problems {
        println!("FAIL {p}");
    }
    if !problems.is_empty() {
        return Err(1);
    }
    let path = make_zip(&dest).map_err(|e| said(1)(format!("writing the zip failed: {e}")))?;
    let size = fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
    println!("built {} ({size} bytes), audit passed", path.display());
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::super::{crates_from, license_files};
    use super::*;
    use crate::util::tests::scratch;
    use serde_json::Value;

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
        assert_eq!(toml("id = \"x\"\nversion = \"1.2.3\"\n[build]\nversion = \"9\"\n", None), "1.2.3");
        let cargo = "[package]\nname = \"x\"\n# the version\nversion = \"0.4.0\"\n[dependencies]\ny = { version = \"9\" }\n";
        assert_eq!(toml(cargo, Some("[package]")), "0.4.0");
        assert_eq!(toml("[workspace]\nversion = \"1\"\n[package]\nname = \"x\"\n", Some("[package]")), "<no version>");
        assert_eq!(lines_between("PLUGIN_VERSION = \"1.0\"\nPLUGIN_VERSION = \"2\" # x\n", "PLUGIN_VERSION = \"", "\"", false), ["1.0"]);
        let text = |rel: &str| match rel {
            PLUGIN => "project(Dbb VERSION 0.4.0 LANGUAGES CXX)\n".to_string(),
            ACCEPT_LINK => "pub const PLUGIN_VERSION: &str = \"0.4.0\";\n".repeat(2),
            "CHANGELOG.md" => "# Log\n## 0.4.0 (2026-12-11)\n## 0.3.0\n".to_string(),
            "packaging/installer/Cargo.toml" => "[package]\nname = \"ferry-install\"\nversion = \"0.4.1\"\n".to_string(),
            _ => String::new(),
        };
        let found = versions(&text);
        assert_eq!(found["../daz/plugin/CMakeLists.txt"], "0.4.0");
        assert_eq!(found["packaging/installer/Cargo.toml"], "0.4.1");
        assert_eq!(found[ACCEPT_LINK], "<2 matches>");
        assert_eq!(found["CHANGELOG.md"], "0.4.0");
        assert_eq!(found[EXPORTER], "<0 matches>");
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
        let dir = tmp.path().join("Ferry-0.1.0");
        let p = Package { _tmp: tmp, dir };
        let rels = TOP_FILES.iter().map(|(rel, _)| rel.to_string()).chain(
            [INSTALLER, LICENSES, "VERSION", "daz/dsp_Ropeway.dll",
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

    #[test]
    fn the_installer_is_required() {
        let p = package();
        fs::remove_file(p.dir.join(INSTALLER)).unwrap();
        fs::remove_file(p.dir.join(LICENSES)).unwrap();
        p.sums();
        let problems = audit(&p.dir);
        for expected in [format!("missing: {INSTALLER}"), format!("missing: {LICENSES}")] {
            assert!(problems.contains(&expected), "{expected}: {problems:?}");
        }
    }

    /// cargo metadata's shape for: the installer -> serde_json (normal) -> itoa; -> dazblender-sha256 (a member); a
    /// dev-dependency; a build script's dependency. The plugin's mailbox library -> serde_json and memchr. The
    /// extension's module -> pyo3.
    fn metadata() -> Value {
        let pkg = |id: &str, name: &str| {
            serde_json::json!({"id": id, "name": name, "version": "1.0.0", "license": "MIT",
                               "manifest_path": format!("/src/{name}/Cargo.toml")})
        };
        let dep = |pkg: &str, kind: Value| serde_json::json!({"pkg": pkg, "dep_kinds": [{"kind": kind}]});
        serde_json::json!({
            "workspace_members": ["inst", "sha", "box", "module"],
            "packages": [pkg("inst", INSTALLER_CRATE), pkg("sha", "dazblender-sha256"), pkg("json", "serde_json"),
                         pkg("itoa", "itoa"), pkg("dev", "devonly"), pkg("cc", "cc"),
                         pkg("box", "dazblender-mailbox-c"), pkg("mem", "memchr"),
                         pkg("module", "dbb-format-py"), pkg("pyo3", "pyo3")],
            "resolve": {"nodes": [
                {"id": "inst", "deps": [dep("json", Value::Null), dep("sha", Value::Null),
                                        dep("dev", "dev".into()), dep("cc", "build".into())]},
                {"id": "box", "deps": [dep("json", Value::Null), dep("mem", Value::Null)]}, {"id": "mem", "deps": []},
                {"id": "module", "deps": [dep("pyo3", Value::Null)]}, {"id": "pyo3", "deps": []},
                {"id": "json", "deps": [dep("itoa", Value::Null)]},
                {"id": "sha", "deps": []}, {"id": "itoa", "deps": []}, {"id": "dev", "deps": []}, {"id": "cc", "deps": []},
            ]},
        })
    }

    #[test]
    fn the_crates_are_what_ships_is_built_from() {
        let rows = crates_from(&metadata(), &SHIPPED).unwrap();
        let names: Vec<&str> = rows.iter().map(|c| c.name.as_str()).collect();
        assert_eq!(names, ["itoa", "memchr", "pyo3", "serde_json"]);
        assert_eq!(rows[0].folder, Path::new("/src/itoa"));
    }

    #[test]
    fn the_notice_table_must_match() {
        let rows = crates_from(&metadata(), &SHIPPED).unwrap();
        let good = "| crate | 版本 | 许可 |\n|---|---|---|\n| itoa | 1.0.0 | MIT |\n| memchr | 1.0.0 | MIT |\n\
                    | pyo3 | 1.0.0 | MIT |\n| serde_json | 1.0.0 | MIT |\n\
                    | Blender 5.2 及以上 | GPL-2.0-or-later | x |\n";
        assert_eq!(SHIPPED.notice_problems(good, &rows), Vec::<String>::new());
        let stale = "| itoa | 0.9.0 | MIT |\n| memchr | 1.0.0 | MIT |\n| pyo3 | 1.0.0 | MIT |\n\
                     | serde_json | 1.0.0 | MIT |\n| zlib | 1.0.0 | Zlib |\n";
        assert_eq!(
            SHIPPED.notice_problems(stale, &rows),
            [
                "THIRD-PARTY-NOTICES.md lacks the crate itoa 1.0.0 (MIT)",
                "THIRD-PARTY-NOTICES.md lists the crate itoa 0.9.0, which none of ferry-install.exe, dbb_format.pyd and the \
                 Daz plugin has",
                "THIRD-PARTY-NOTICES.md lists the crate zlib 1.0.0, which none of ferry-install.exe, dbb_format.pyd and the \
                 Daz plugin has",
            ]
        );
    }

    #[test]
    fn the_notices_list_the_crates_in_what_ships() {
        // the repository's table against cargo metadata: a dependency changed without its row fails here
        let rows = SHIPPED.crates().unwrap();
        assert!(rows.iter().any(|c| c.name == "serde_json"), "{rows:?}");
        assert_eq!(SHIPPED.notice_problems(&read_repo("THIRD-PARTY-NOTICES.md"), &rows), Vec::<String>::new());
        for c in &rows {
            license_files(&c.folder, &c.license).unwrap();
        }
    }
}
