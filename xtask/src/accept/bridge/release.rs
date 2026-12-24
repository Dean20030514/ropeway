// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept release` (plan item 11 acceptances 3-5), live: the release zip installed, used and removed as
//! docs/安装与使用.md says (unzip, install.cmd, install.cmd status, use, uninstall.cmd), with every location redirected
//! into work/release-runs/<time>/ so nothing reaches the user's real Daz Studio content, plugins folder or Blender
//! profiles. Heavy: Blender 5.2 and 5.3 several times, then one isolated Daz for the menu check and one for the G9 round
//! trip. (was tests/accept_release.py)
//!
//! --zip <release zip>: else the newest in release/. --g9 <package folder>: else the newest live G9 package, pkg-sim
//! else pkg-anim, in the repository's format version. --upgrade-from <older release zip>, --no-daz: below. An older
//! release must be from root plan item 71 on (0.5.0, extension `ropeway`) until item 72: the installer refuses to work
//! beside the DLL of an earlier one (dsp_DazBlenderBridge.dll) and leaves its extension in place.
//!
//! 1. The zip matches its .sha256 and is unzipped into <run>/pkg.
//!    With --upgrade-from (plan item 24 acceptance 3): the older release is unzipped into <run>/old and installed the
//!    same way first, and each profile's extension preferences are set (tests/blender/ext_prefs.py).
//! 2. install.cmd --data/--content-dir/--daz-plugins into <run>, BLENDER_USER_RESOURCES=<run>/blender (one profile per
//!    version, as the installer's test mode lays them out); install.cmd status shows each Blender with the extension on.
//!    After an older release: each profile holds one copy of the extension, at the new version, enabled, with the
//!    preferences set before; the record states the new version.
//! 3. Acceptance 3, per Blender version: the installed extension (enabled by the preferences the installer wrote,
//!    loaded from the profile) imports a G9 package; the repository's extension imports it in a throwaway profile; the
//!    meshes, materials, shape keys and evaluated vertex positions at the first and last frame must be identical.
//! 4. Acceptance 4 (unless --no-daz; needs the release's DLL in Daz's plugins folder): `accept menu` with the installed
//!    content directory, then `accept link --installed` (Daz scripts from that content directory, the plugin loading what
//!    Blender sends, Blender with the installed extension).
//! 5. uninstall.cmd: the scripts, the DLL in <run>/plugins, each profile's extension and its user data, and the record
//!    are gone. The user's real locations (first content directory's Scripts/Ropeway, %LOCALAPPDATA%\Ferry, the real
//!    Blender profiles' extension folders) are compared before and after.
//!
//! Exit code 0 = all passed; 1 = a check failed; 2 = Daz Studio or Blender is open (never closed here), a part is
//! missing, or (without --no-daz) Ferry's scripts are installed in the real content directories (`real_daz`), checked
//! before anything is installed.

use super::{Checks, SCRIPTS_FOLDER as SCRIPTS, blender_run, installed_plugin, new_run, norm, real_daz, refuse, text, usage};
use crate::accept::daz::run_json;
use crate::daz_plugin::DLL as PLUGIN_NAME;
use crate::live::{normcase, tail, truthy, write_json};
use crate::util::{self, take_flag, take_value};
use dbb_format::schema::FORMAT_VERSION;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::Duration;

const VERSIONS: [&str; 2] = ["5.2", "5.3"];
const EXTENSION: &str = crate::blender_ext::ID;

/// "52" of "5.2".
fn tag(version: &str) -> String {
    version.replace('.', "")
}

/// A file's SHA-256, None when it is not there.
fn digest(path: &Path) -> Option<String> {
    path.is_file().then(|| sha256::file(path).unwrap_or_else(|e| panic!("{}: {e}", path.display())))
}

/// The names in a folder, sorted; None when it is not there.
fn listing(folder: &Path) -> Option<Vec<String>> {
    let mut names: Vec<String> =
        fs::read_dir(folder).ok()?.flatten().map(|e| e.file_name().to_string_lossy().into_owned()).collect();
    names.sort();
    Some(names)
}

/// The folder in `parent` whose name starts with "Ferry-": an unzipped release.
fn package_in(parent: &Path) -> PathBuf {
    let names = listing(parent).unwrap_or_default();
    parent.join(names.iter().find(|n| n.starts_with("Ferry-")).unwrap_or_else(|| panic!("no Ferry- in {}", parent.display())))
}

fn unzip(zip_file: &Path, folder: &Path) -> Result<(), String> {
    let data = fs::read(zip_file).map_err(|e| format!("{}: {e}", zip_file.display()))?;
    for entry in zip::entries(&data)? {
        let name = Path::new(&entry.name);
        if !name.components().all(|c| matches!(c, std::path::Component::Normal(_))) {
            return Err(format!("{}: a path that leaves the folder: {}", zip_file.display(), entry.name));
        }
        let path = folder.join(name);
        let write = |path: &Path, bytes: Vec<u8>| -> std::io::Result<()> {
            fs::create_dir_all(path.parent().expect("in the folder"))?;
            fs::write(path, bytes)
        };
        let done = if entry.name.ends_with('/') { fs::create_dir_all(&path) } else { write(&path, zip::read(&data, &entry)?) };
        done.map_err(|e| format!("{}: {e}", path.display()))?;
    }
    Ok(())
}

fn version_of(package: &Path) -> String {
    let path = package.join("VERSION");
    fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display())).trim().to_string()
}

/// What the user's real setup holds where an unredirected installer would write: listings, never contents.
fn real_state() -> Value {
    let mut state = Map::new();
    let first = win::registry_text(r"Software\DAZ\Studio6").remove("ContentDir0");
    state.insert("content_scripts".into(), json!(first.and_then(|dir| listing(&Path::new(&dir).join(SCRIPTS)))));
    let folder = |name: &str| PathBuf::from(std::env::var_os(name).unwrap_or_default());
    state.insert("local_ferry".into(), json!(folder("LOCALAPPDATA").join("Ferry").is_dir()));
    for v in VERSIONS {
        let profile = folder("APPDATA").join("Blender Foundation").join("Blender").join(v);
        state.insert(format!("blender_{v}_extensions"), json!(listing(&profile.join("extensions").join("user_default"))));
        state.insert(format!("blender_{v}_userpref"), json!(digest(&profile.join("config").join("userpref.blend"))));
    }
    state.insert("program_files_dll".into(), json!(digest(&installed_plugin())));
    state.into()
}

/// The newest G9 package of a live run (dForce simulation, else animation) in the repository's format version: an older
/// one the release cannot read.
fn default_g9() -> Option<PathBuf> {
    let runs = util::bridge().join("work").join("daz-runs");
    [("-Sim", "pkg-sim"), ("-Anim", "pkg-anim")].iter().find_map(|(of, package)| {
        let mut found: Vec<(std::time::SystemTime, PathBuf)> = listing(&runs).unwrap_or_default().iter()
            .filter(|name| name.contains(of))
            .map(|name| runs.join(name).join(package))
            .filter_map(|p| Some((fs::metadata(p.join("manifest.json")).ok()?.modified().ok()?, p)))
            .collect();
        found.sort_by_key(|f| std::cmp::Reverse(f.0));
        let readable = |p: &Path| run_json(&p.join("manifest.json")).is_some_and(|m| m["format_version"] == FORMAT_VERSION);
        found.into_iter().map(|(_, p)| p).find(|p| readable(p))
    })
}

/// The newest release in release\.
fn newest_zip() -> Option<PathBuf> {
    let folder = util::bridge().join("release");
    let zips = listing(&folder)?.into_iter().filter(|n| n.starts_with("Ferry-") && n.ends_with(".zip"));
    zips.map(|n| folder.join(n)).max_by_key(|p| fs::metadata(p).and_then(|m| m.modified()).ok())
}

/// Two dumps of tests/blender/import_dump.py (`<prefix>.json`, `<prefix>.bin`): whether they are identical, and how.
fn compare_dumps(a: (&Path, &Value), b: (&Path, &Value)) -> (bool, String) {
    if a.1.is_null() || b.1.is_null() {
        return (false, "a dump is missing".into());
    }
    if a.1["objects"] != b.1["objects"] || a.1["frames"] != b.1["frames"] {
        return (false, "objects, materials, shape keys or frames differ".into());
    }
    let values = |prefix: &Path| -> Vec<f32> {
        let path = prefix.with_added_extension("bin");
        let bytes = fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        bytes.chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().expect("4 bytes"))).collect()
    };
    let (va, vb) = (values(a.0), values(b.0));
    if va.len() != vb.len() {
        return (false, format!("{} vs {} values", va.len(), vb.len()));
    }
    // a NaN is a difference too
    let same = va.iter().zip(&vb).all(|(x, y)| x == y);
    let worst = va.iter().zip(&vb).map(|(x, y)| (f64::from(*x) - f64::from(*y)).abs()).fold(0.0, f64::max);
    let objects = a.1["objects"].as_array().map_or_else(|| a.1["objects"].as_object().map_or(0, Map::len), Vec::len);
    (same, format!("{objects} objects, {} positions, max difference {worst:?}", va.len() / 3))
}

struct Acceptance {
    run: PathBuf,
    /// The release, unzipped.
    package: PathBuf,
    content: PathBuf,
    plugins: PathBuf,
    /// A folder with a Blender profile per version.
    profiles: PathBuf,
    data: PathBuf,
    c: Checks,
}

impl Acceptance {
    /// install.cmd or uninstall.cmd of a release with every location redirected: its exit code and output.
    fn script(&self, package: &Path, script: &str, args: &[&str], log: &str) -> (Option<i32>, String) {
        let mut cmd = Command::new("cmd");
        cmd.arg("/c").arg(package.join(script)).args(args);
        for (option, folder) in [("--data", &self.data), ("--content-dir", &self.content), ("--daz-plugins", &self.plugins)] {
            cmd.arg(option).arg(folder);
        }
        cmd.env("FERRY_NO_PAUSE", "1").env("BLENDER_USER_RESOURCES", &self.profiles);
        let done = util::run_captured(&mut cmd, Duration::from_secs(1800)).expect("starting cmd");
        let out = done.stdout + &done.stderr;
        fs::write(self.run.join(log), &out).expect("the log");
        println!("-- {script} {}: exit {}\n{}", args.first().unwrap_or(&""), json!(done.code), out.trim());
        (done.code, out)
    }

    /// One of tests\blender in a Blender (the installed extension's profile, or a throwaway one with the repository's):
    /// whether it exited with 0, and the JSON it wrote.
    fn blender(&self, version: &str, installed: bool, script: &str, args: &[&str], wrote: &Path) -> (bool, Value) {
        let mut cmd = blender_run(version, script, args);
        cmd.env_remove("ROPEWAY_BLENDER_PROFILES").stdin(Stdio::null());
        if installed {
            cmd.env("ROPEWAY_BLENDER_PROFILES", &self.profiles);
        }
        let out = cmd.output().expect("starting blender-run");
        println!("{}", tail(&String::from_utf8_lossy(&out.stdout), 2500));
        (out.status.success(), run_json(wrote).unwrap_or(Value::Null))
    }

    /// What tests/blender/ext_prefs.py reports of the extension installed in a version's profile.
    fn preferences(&self, version: &str, when: &str, set: Option<&Path>) -> (bool, Value) {
        let out = self.run.join(format!("prefs-{when}-{}.json", tag(version)));
        let (path, set) = (out.to_string_lossy(), set.map(|s| s.to_string_lossy()));
        let mut args = vec!["--out", &*path];
        args.extend(set.iter().flat_map(|s| ["--set", &**s]));
        self.blender(version, true, "ext_prefs.py", &args, &out)
    }

    /// The preferences the older release got: the folder `marker`, and not listening for Daz.
    fn kept(prefs: &Value, marker: &Path) -> bool {
        let dir = text(&prefs["content_dir"]);
        !dir.is_empty() && norm(dir) == norm(&marker.to_string_lossy()) && prefs["listen_for_daz"] == false
    }

    fn install_older(&mut self, zip_file: &Path, marker: &Path) {
        unzip(zip_file, &self.run.join("old")).expect("unzipping the older release");
        let package = package_in(&self.run.join("old"));
        let version = version_of(&package);
        self.c.info("upgrade_from", format!("{} ({version})", zip_file.display()));
        let (code, _) = self.script(&package, "install.cmd", &["--yes"], "install-old.txt");
        self.c.check("old_install_exit_0", code == Some(0));
        for v in VERSIONS {
            let (ok, before) = self.preferences(v, "old", Some(marker));
            self.c.check(format!("blender_{}_old_prefs_set", tag(v)),
                ok && before["version"] == version && Self::kept(&before, marker));
            self.c.info(format!("blender_{}_before_upgrade", tag(v)), before);
        }
    }

    /// 2. install.cmd and install.cmd status, redirected.
    fn install(&mut self) {
        let (code, out) = self.script(&self.package.clone(), "install.cmd", &["--yes"], "install.txt");
        self.c.check("install_exit_0", code == Some(0));
        let steps = ["DAZ 脚本", "DAZ 插件", "Blender 扩展"];
        self.c.check("install_all_steps_done", steps.iter().all(|s| out.contains(&format!("✓ {s}"))));
        let shipped = listing(&self.package.join("Content").join(SCRIPTS));
        self.c.check("scripts_in_content_dir", shipped.is_some() && listing(&self.content.join(SCRIPTS)) == shipped);
        let dll = digest(&self.plugins.join(PLUGIN_NAME));
        self.c.check("dll_in_plugins", dll.is_some() && dll == digest(&self.package.join("daz").join(PLUGIN_NAME)));
        let (code, out) = self.script(&self.package.clone(), "install.cmd", &["status"], "status.txt");
        self.c.check("status_shows_each_blender_enabled",
            code == Some(0) && VERSIONS.iter().all(|v| out.contains(&format!("Blender {v}：已安装并启用"))));
    }

    /// The release over the older one: one copy of everything, the new one, with the preferences set before.
    fn after_upgrade(&mut self, marker: &Path) {
        let version = version_of(&self.package);
        let record = run_json(&self.data.join("install.json")).unwrap_or(Value::Null);
        self.c.check("record_has_new_version", record["version"] == version);
        let shipped = self.package.join("Content").join(SCRIPTS);
        let same = |name: &String| {
            let ours = digest(&self.content.join(SCRIPTS).join(name));
            ours.is_some() && ours == digest(&shipped.join(name))
        };
        let new = listing(&shipped).is_some_and(|names| names.iter().all(same));
        self.c.check("scripts_are_the_new_ones", new);
        for v in VERSIONS {
            let (ok, after) = self.preferences(v, "new", None);
            self.c.check(format!("blender_{}_upgraded_in_place", tag(v)), ok && truthy(&after["enabled"])
                && after["version"] == version && after["copies"] == 1);
            self.c.check(format!("blender_{}_prefs_kept", tag(v)), Self::kept(&after, marker));
            self.c.info(format!("blender_{}_after_upgrade", tag(v)), after);
        }
    }

    /// 3. The installed extension imports exactly as the repository's.
    fn imports(&mut self, g9: &Path) {
        for v in VERSIONS {
            let dump = |installed: bool, of: &str| {
                let prefix = self.run.join(format!("dump-{of}-{}", tag(v)));
                let args = ["--package", &g9.to_string_lossy(), "--out", &prefix.to_string_lossy()];
                let (ok, dump) =
                    self.blender(v, installed, "import_dump.py", &args, &prefix.with_added_extension("json"));
                (prefix, ok, dump)
            };
            let (installed, installed_ok, inst) = dump(true, "installed");
            let (repository, repository_ok, repo) = dump(false, "repo");
            let profile = normcase(&self.profiles.join(v).to_string_lossy());
            let t = format!("blender_{}", tag(v));
            self.c.check(format!("{t}_installed_enabled_at_start"), truthy(&inst["enabled_at_start"]));
            self.c.check(format!("{t}_installed_loaded_from_profile"),
                normcase(text(&inst["loaded_from"])).starts_with(&profile));
            let (same, detail) = compare_dumps((&installed, &inst), (&repository, &repo));
            self.c.check(format!("{t}_import_identical_to_repository"), installed_ok && repository_ok && same);
            println!("Blender {v}: {detail}");
            self.c.info(format!("{t}_compare"), detail);
        }
    }

    /// 4. The menu and the G9 round trip with the installed files only.
    fn daz(&mut self) {
        let dll = digest(&installed_plugin());
        let ours = dll.is_some() && dll == digest(&self.package.join("daz").join(PLUGIN_NAME));
        self.c.check("release_dll_is_the_installed_one", ours);
        if ours {
            let text = |p: &Path| p.to_string_lossy().into_owned();
            let menu = super::menu::main(vec!["--content".into(), text(&self.content)]);
            self.c.check("daz_menu_items", menu == 0);
            let link = super::link::main(vec!["--installed".into(), text(&self.content), "--profiles".into(),
                text(&self.profiles)]);
            self.c.check("daz_g9_round_trip_installed", link == 0);
        }
    }

    /// 5. uninstall.cmd.
    fn uninstall(&mut self) {
        let (code, _) = self.script(&self.package.clone(), "uninstall.cmd", &[], "uninstall.txt");
        self.c.check("uninstall_exit_0", code == Some(0));
        self.c.check("scripts_removed", !self.content.join(SCRIPTS).exists());
        self.c.check("dll_removed", !self.plugins.join(PLUGIN_NAME).exists());
        for v in VERSIONS {
            let extensions = self.profiles.join(v).join("extensions");
            let left = [extensions.join("user_default"), extensions.join(".user").join("user_default")];
            self.c.check(format!("blender_{}_extension_removed", tag(v)),
                !left.iter().any(|folder| folder.join(EXTENSION).exists()));
        }
        self.c.check("record_removed", !self.data.exists());
    }
}

/// The options: --zip, --g9, --upgrade-from, --no-daz; Err: the exit code of what is wrong with them, said.
fn options(mut args: Vec<String>) -> Result<([Option<PathBuf>; 3], bool), u8> {
    let mut paths = [None, None, None];
    for (path, name) in paths.iter_mut().zip(["--zip", "--g9", "--upgrade-from"]) {
        let given = take_value(&mut args, name).map_err(|e| refuse(&e))?;
        *path = given.map(|p| std::path::absolute(&p).unwrap_or_else(|_| PathBuf::from(p)));
    }
    let no_daz = take_flag(&mut args, "--no-daz");
    if args.is_empty() { Ok((paths, no_daz)) } else { Err(usage()) }
}

pub fn main(args: Vec<String>) -> u8 {
    let ([zip_file, g9, older], no_daz) = match options(args) {
        Ok(options) => options,
        Err(code) => return code,
    };
    let busy: Vec<String> = win::process_names().into_iter().map(|n| n.to_lowercase())
        .filter(|n| n == "dazstudio.exe" || n == "blender.exe").collect();
    if !busy.is_empty() {
        return refuse(&format!("{} running: close it first (this test never closes Daz Studio or Blender)", busy.join(", ")));
    }
    let real = if no_daz { Vec::new() } else { real_daz::ferry_scripts() };
    if !real.is_empty() {
        return refuse(&real_daz::refusal(&real));
    }
    let shown = |p: &Option<PathBuf>| p.as_ref().map_or("none".into(), |p| p.display().to_string());
    let (zip_file, g9) = (zip_file.or_else(newest_zip), g9.or_else(default_g9));
    let (Some(zip_file), Some(g9)) = (zip_file.clone().filter(|z| z.is_file()),
        g9.clone().filter(|p| p.join("manifest.json").is_file())) else {
        return refuse(&format!("need a release zip ({}; cargo xtask build-release) and a G9 package ({})",
            shown(&zip_file), shown(&g9)));
    };
    if let Some(older) = older.as_ref().filter(|z| !z.is_file()) {
        return refuse(&format!("no older release zip at {}", older.display()));
    }
    let run = new_run("release-runs");
    println!("release run: {}\nzip: {}\nG9 package: {}", run.display(), zip_file.display(), g9.display());
    let mut c = Checks::default();
    c.info("zip", zip_file.to_string_lossy());
    c.info("g9", g9.to_string_lossy());
    let real_before = real_state();

    // 1. the zip and its checksum, unzipped as a user would
    let sum = fs::read_to_string(zip_file.with_added_extension("sha256")).expect("the zip's .sha256");
    c.check("zip_matches_sha256", sum.split_whitespace().next() == digest(&zip_file).as_deref());
    unzip(&zip_file, &run.join("pkg")).expect("unzipping the release");
    let mut a = Acceptance { package: package_in(&run.join("pkg")), content: run.join("content"),
        plugins: run.join("plugins"), profiles: run.join("blender"), data: run.join("data"), run, c };
    for folder in [&a.content, &a.plugins, &a.profiles] {
        fs::create_dir_all(folder).expect("a folder of the run");
    }
    let marker = a.run.join("prefs-content-dir");
    if let Some(older) = &older {
        a.install_older(older, &marker);
    }
    a.install();
    if older.is_some() {
        a.after_upgrade(&marker);
    }
    a.imports(&g9);
    if !no_daz {
        a.daz();
    }
    a.uninstall();
    let real_after = real_state();
    a.c.check("real_setup_unchanged", real_before == real_after);
    a.c.info("real_before", real_before);
    a.c.info("real_after", real_after);

    for (name, ok) in &a.c.checks {
        println!("{}{name}", if truthy(ok) { "ok   " } else { "FAIL " });
    }
    write_json(&a.run.join("checks.json"), &json!({"checks": a.c.checks, "info": a.c.info}));
    println!("{}", a.c.verdict());
    u8::from(!a.c.failed().is_empty())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    #[test]
    fn a_zip_comes_out_as_it_went_in_and_stays_in_its_folder() {
        let dir = TempDir::new("xtask-release-").unwrap();
        let file = dir.path().join("a.zip");
        let zipped = |names: &[&str]| {
            let mut z = zip::ZipWriter::new(Vec::new());
            for name in names {
                z.add(name, name.as_bytes()).unwrap();
            }
            fs::write(&file, z.finish().unwrap()).unwrap();
            unzip(&file, &dir.path().join("out"))
        };
        zipped(&["Ferry-1/VERSION", "Ferry-1/daz/说明.txt"]).unwrap();
        let package = package_in(&dir.path().join("out"));
        assert_eq!(version_of(&package), "Ferry-1/VERSION");
        assert_eq!(fs::read_to_string(package.join("daz").join("说明.txt")).unwrap(), "Ferry-1/daz/说明.txt");
        assert!(zipped(&["../out-of-it"]).is_err() && !dir.path().join("out-of-it").exists());
    }

    #[test]
    fn dumps_that_differ_anywhere_are_not_identical() {
        let dir = TempDir::new("xtask-release-").unwrap();
        let put = |name: &str, xs: &[f32]| {
            fs::write(dir.path().join(format!("{name}.bin")), xs.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())
                .unwrap();
            dir.path().join(name)
        };
        let (a, b, c) = (put("a.x", &[1.0, 2.0, 3.0]), put("b", &[1.0, 2.0, 3.0]), put("c", &[1.0, 2.0, 3.0000002]));
        let info = json!({"objects": {"G": {"shape_keys": 2}}, "frames": [1, 9]});
        assert_eq!(compare_dumps((&a, &info), (&b, &info)), (true, "1 objects, 1 positions, max difference 0.0".into()));
        assert!(!compare_dumps((&a, &info), (&c, &info)).0);
        assert!(!compare_dumps((&a, &info), (&put("d", &[1.0]), &info)).0);
        assert!(!compare_dumps((&a, &info), (&b, &json!({"objects": {"G": {"shape_keys": 1}}, "frames": [1, 9]}))).0);
        assert_eq!(compare_dumps((&a, &info), (&b, &Value::Null)).1, "a dump is missing");
    }

    #[test]
    fn kept_preferences_are_the_marker_and_no_listening() {
        let marker = Path::new(r"C:\run\prefs-content-dir");
        let kept = |dir: Value, listen: Value| Acceptance::kept(&json!({"content_dir": dir, "listen_for_daz": listen}), marker);
        assert!(kept(json!("C:/run/prefs-content-dir/"), json!(false)));
        assert!(!kept(json!("C:/run/prefs-content-dir"), json!(true)));
        assert!(!kept(json!(""), json!(false)) && !kept(json!("C:/other"), json!(false)) && !kept(json!(null), json!(null)));
    }

    #[test]
    fn options_are_taken_by_name() {
        let args = |list: &[&str]| list.iter().map(|s| s.to_string()).collect::<Vec<_>>();
        let ([zip, g9, older], no_daz) = options(args(&["--no-daz", "--g9", r"C:\g"])).unwrap();
        assert_eq!((zip, g9, older, no_daz), (None, Some(PathBuf::from(r"C:\g")), None, true));
        assert_eq!(options(args(&["--zip"])).unwrap_err(), 2);
        assert_eq!(options(args(&["--no-blender"])).unwrap_err(), 2);
    }
}
