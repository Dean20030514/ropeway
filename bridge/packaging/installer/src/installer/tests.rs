// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The installer against a fake package, a fake Blender and temporary folders standing in for the user's real content
//! directory and Daz Studio (plan item 11.2 acceptance 2; ported from tests/test_installer.py in plan item 22, one
//! test per scenario, then the ones item 22 added). Nothing here starts Daz Studio or Blender or touches the real
//! setup: the registry, the process list, the programs run and elevation all go through [`Fake`].

use super::*;
use std::cell::{Cell, RefCell};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::SystemTime;

static NEXT: AtomicUsize = AtomicUsize::new(0);

/// A temporary folder, removed when dropped.
struct Tmp(PathBuf);

impl Tmp {
    fn new() -> Tmp {
        let n = NEXT.fetch_add(1, Ordering::SeqCst);
        let path = std::env::temp_dir().join(format!("ferry-installer-{}-{n}", std::process::id()));
        let _ = fs::remove_dir_all(&path);
        fs::create_dir_all(&path).unwrap();
        Tmp(path)
    }
}

impl Drop for Tmp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn write(path: &Path, data: &[u8]) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, data).unwrap();
}

fn scripts_in(root: &Path) -> PathBuf {
    root.join("Content").join("Scripts").join("Ropeway")
}

fn make_package(root: &Path) -> PathBuf {
    let pkg = root.join("pkg");
    write(&scripts_in(&pkg).join("Send to Blender.dsa"), b"// send\n");
    write(&scripts_in(&pkg).join("dbb_export.js"), b"// export\n");
    write(&pkg.join("daz").join(DLL), b"MZ plugin");
    write(&pkg.join("blender").join(format!("{EXT_ID}-0.1.0.zip")), b"PK zip");
    write(&pkg.join("VERSION"), b"0.1.0\n");
    pkg
}

/// The outside world of a test: `real` stands for the user's real content directory and Daz Studio, reached only
/// through the registry; Blender is simulated on the files of BLENDER_USER_RESOURCES/<version>.
struct Fake {
    real: PathBuf,
    running: RefCell<BTreeSet<String>>,
    commands: RefCell<Vec<Vec<String>>>,
    /// Blender started with BLENDER_USER_RESOURCES missing reads the real preferences
    real_prefs_loaded: RefCell<Vec<String>>,
    /// what a person types at the prompt; None: nobody can answer
    answer: Option<String>,
    /// Daz Studio starts once the process list has been looked at this many times (while a UAC prompt is up)
    daz_after: Cell<Option<usize>>,
    looks: Cell<usize>,
    /// the exit code of a hidden command run as administrator; None: a test must never get that far
    elevation: Cell<Option<u32>>,
    /// Smart App Control's state and Code Integrity's block events, as the registry and the log would give them
    sac: Cell<Option<u32>>,
    ci_events: RefCell<Result<Vec<String>, u32>>,
    /// the extension is enabled but did not load (its compiled module blocked)
    ext_blocked: Cell<bool>,
    /// Daz Studio settings besides ContentDir0 and InstallPath-64 (more content directories)
    more_settings: RefCell<BTreeMap<String, String>>,
}

/// Holds `file` so it can be neither replaced nor removed, as a Daz Studio holds the plugin DLL it loaded. On Windows
/// the file becomes a running program (a copy of PING.EXE, stopped when dropped): Windows then refuses to delete it with
/// "access denied", as for a loaded DLL and as when rights are missing, and to write it as in use. Elsewhere a
/// read-only file in a read-only folder (put back when dropped).
#[cfg(windows)]
struct Held(std::process::Child);
#[cfg(not(windows))]
struct Held(PathBuf);

impl Held {
    #[cfg(windows)]
    fn new(file: &Path) -> Held {
        let ping = PathBuf::from(std::env::var_os("SystemRoot").unwrap()).join("System32").join("PING.EXE");
        fs::copy(ping, file).unwrap();
        let child = std::process::Command::new(file)
            .args(["-n", "60", "127.0.0.1"])
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        Held(child)
    }

    #[cfg(not(windows))]
    fn new(file: &Path) -> Held {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(file, fs::Permissions::from_mode(0o444)).unwrap();
        fs::set_permissions(file.parent().unwrap(), fs::Permissions::from_mode(0o555)).unwrap();
        Held(file.to_path_buf())
    }
}

#[cfg(windows)]
impl Drop for Held {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

#[cfg(not(windows))]
impl Drop for Held {
    fn drop(&mut self) {
        use std::os::unix::fs::PermissionsExt;
        let _ = fs::set_permissions(self.0.parent().unwrap(), fs::Permissions::from_mode(0o755));
        let _ = fs::set_permissions(&self.0, fs::Permissions::from_mode(0o644));
    }
}

impl Fake {
    fn new(root: &Path) -> Fake {
        let real = root.join("real");
        fs::create_dir_all(real.join("My Library")).unwrap();
        fs::create_dir_all(real.join("DAZStudio6").join("plugins")).unwrap();
        write(&real.join("DAZStudio6").join("DAZStudio.exe"), b"x");
        Fake {
            real,
            running: RefCell::new(BTreeSet::new()),
            commands: RefCell::new(Vec::new()),
            real_prefs_loaded: RefCell::new(Vec::new()),
            answer: None,
            daz_after: Cell::new(None),
            looks: Cell::new(0),
            elevation: Cell::new(None),
            sac: Cell::new(Some(0)),
            ci_events: RefCell::new(Ok(Vec::new())),
            ext_blocked: Cell::new(false),
            more_settings: RefCell::new(BTreeMap::new()),
        }
    }

    fn set_running(&self, names: &[&str]) {
        *self.running.borrow_mut() = names.iter().map(|n| n.to_string()).collect();
    }

    fn blender_commands(&self, verb: &str) -> Vec<Vec<String>> {
        self.commands.borrow().iter().filter(|c| c.iter().any(|a| a == verb)).cloned().collect()
    }
}

impl World for Fake {
    fn daz_settings(&self) -> BTreeMap<String, String> {
        let mut settings = BTreeMap::from([
            ("ContentDir0".to_string(), show(&self.real.join("My Library"))),
            ("InstallPath-64".to_string(), show(&self.real.join("DAZStudio6"))),
        ]);
        settings.extend(self.more_settings.borrow().clone());
        settings
    }

    fn processes(&self) -> BTreeSet<String> {
        let looks = self.looks.get();
        self.looks.set(looks + 1);
        let mut running = self.running.borrow().clone();
        if self.daz_after.get().is_some_and(|n| looks >= n) {
            running.insert("dazstudio.exe".into());
        }
        running
    }

    fn run(&self, program: &str, args: &[String], envs: &[(String, String)], _timeout: Duration) -> io::Result<Ran> {
        self.commands.borrow_mut().push([program.to_string()].into_iter().chain(args.iter().cloned()).collect());
        let given = envs.iter().find(|(k, _)| k == "BLENDER_USER_RESOURCES").map(|(_, v)| PathBuf::from(v));
        let profile = given.clone().unwrap_or_else(|| self.real.join("blender-profile"));
        if given.is_some() && !profile.is_dir() {
            self.real_prefs_loaded.borrow_mut().push(show(&profile));
        }
        let ext = profile.join("extensions");
        let prefs = profile.join("prefs.json");
        let mut enabled: Vec<String> =
            fs::read_to_string(&prefs).ok().and_then(|t| serde_json::from_str(&t).ok()).unwrap_or_default();
        let ours = format!("bl_ext.user_default.{EXT_ID}");
        let mut stdout = String::new();
        let has = |a: &str| args.iter().any(|x| x == a);
        if has("install-file") {
            write(&ext.join("user_default").join(EXT_ID).join("blender_manifest.toml"), b"x");
            if !enabled.contains(&ours) {
                enabled.push(ours.clone());
                enabled.sort();
            }
        } else if has("remove") {
            let i = args.iter().position(|a| a == "remove").unwrap();
            let pkg = args[i + 1].split_once('.').unwrap().1.to_string();
            let _ = fs::remove_dir_all(ext.join("user_default").join(&pkg));
            enabled.retain(|e| *e != format!("bl_ext.user_default.{pkg}"));
        } else if has("--python-expr") {
            let d = ext.join("user_default");
            let old: Vec<&str> = ["dbb_bridge", "dazblender_mcp"].into_iter()
                .filter(|id| enabled.contains(&format!("bl_ext.user_default.{id}"))).collect();
            let mut state = json!({
                "enabled": enabled.contains(&ours),
                "installed": d.join(EXT_ID).join("blender_manifest.toml").is_file(),
                "folder": show(&d),
                "user_data": show(&ext.join(".user").join("user_default").join(EXT_ID)),
                "old": old,
            });
            if args.iter().any(|a| a.contains("addon_utils")) {
                state["loaded"] = Value::from(enabled.contains(&ours) && !self.ext_blocked.get());
            }
            stdout = format!("FERRY-STATE {state}\n");
        }
        write(&prefs, serde_json::to_string(&enabled).unwrap().as_bytes());
        Ok(Ran { code: Some(0), stdout, stderr: String::new() })
    }

    fn elevate(&self, _args: &[String]) -> Result<Option<u32>, u32> {
        Ok(Some(self.elevation.get().expect("a test must never ask for administrator rights")))
    }

    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String> {
        let answer = self.answer.clone()?;
        let _ = write!(out, "{prompt}");
        Some(answer)
    }

    fn smart_app_control(&self) -> Option<u32> {
        self.sac.get()
    }

    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32> {
        self.ci_events.borrow().clone()
    }
}

/// An Env for `root` whose test mode (--data) redirects the parts named in `redirect`: content, plugins, blender,
/// appdata (Daz Studio's log).
fn env<'w>(world: &'w Fake, root: &Path, redirect: &[&str]) -> Env<'w> {
    let mut vars = BTreeMap::new();
    if redirect.contains(&"blender") {
        vars.insert("BLENDER_USER_RESOURCES".to_string(), show(&root.join("blender-profiles")));
    }
    let folder = |name: &str, part: &str| redirect.contains(&part).then(|| show(&root.join(name)));
    let args = Args {
        data: Some(show(&root.join("data"))),
        program_files: Some(show(&root.join("program-files"))),
        content_dir: folder("content", "content"),
        daz_plugins: folder("plugins", "plugins"),
        appdata: folder("appdata", "appdata"),
        ..Args::default()
    };
    let env = Env::new(world, vars, &args);
    if let Some(plugins) = &env.daz_plugins {
        fs::create_dir_all(plugins).unwrap();
    }
    env
}

fn fake_blenders(env: &Env, versions: &[(u32, u32)]) {
    for (a, b) in versions {
        let folder = env.program_files.join("Blender Foundation").join(format!("Blender {a}.{b}"));
        fs::create_dir_all(folder.join(format!("{a}.{b}"))).unwrap();
        write(&folder.join("blender.exe"), b"x");
    }
}

/// The files under `folder`, relative, sorted (empty when it is missing).
fn files_under(folder: &Path) -> Vec<String> {
    fn walk(dir: &Path, base: &Path, out: &mut Vec<String>) {
        for entry in fs::read_dir(dir).into_iter().flatten().flatten() {
            let path = entry.path();
            if path.is_dir() {
                walk(&path, base, out);
            } else {
                out.push(show(path.strip_prefix(base).unwrap()));
            }
        }
    }
    let mut out = Vec::new();
    walk(folder, folder, &mut out);
    out.sort();
    out
}

/// Runs `action --yes <extra>`: (exit code, what it printed).
fn run(env: &Env, action: &str, package: Option<&Path>, extra: &[&str]) -> (u8, String) {
    let argv: Vec<String> = [action, "--yes"].iter().chain(extra).map(|s| s.to_string()).collect();
    let args = parse(&argv).unwrap();
    let mut out = Vec::new();
    let code = match args.action {
        Action::Install => install(env, &args, package.unwrap(), &mut out).unwrap(),
        Action::Uninstall => uninstall(env, &args, &mut out).unwrap(),
        Action::Status => status(env, &args, package.unwrap(), &mut out),
        Action::Diagnose => diagnose::diagnose(env, &args, package.unwrap(), &mut out),
    };
    (code, String::from_utf8(out).unwrap())
}

/// One test's folder, package and world.
struct Case {
    tmp: Tmp,
    pkg: PathBuf,
    world: Fake,
}

impl Case {
    fn new() -> Case {
        let tmp = Tmp::new();
        let pkg = make_package(&tmp.0);
        let world = Fake::new(&tmp.0);
        Case { tmp, pkg, world }
    }

    fn root(&self) -> &Path {
        &self.tmp.0
    }

    /// An Env redirecting `redirect`, with Blender 4.5, 5.2 and 5.3 under its Program Files.
    fn env(&self, redirect: &[&str]) -> Env<'_> {
        let env = env(&self.world, self.root(), redirect);
        fake_blenders(&env, &[(4, 5), (5, 2), (5, 3)]);
        env
    }

    fn scripts(&self, env: &Env) -> PathBuf {
        env.content_dir.as_ref().unwrap().join("Scripts").join("Ropeway")
    }

    fn profile(&self, env: &Env, version: &str) -> PathBuf {
        PathBuf::from(env.var("BLENDER_USER_RESOURCES").unwrap()).join(version)
    }

    fn assert_real_untouched(&self) {
        let real = &self.world.real;
        assert_eq!(files_under(&real.join("My Library")), Vec::<String>::new());
        assert_eq!(files_under(&real.join("DAZStudio6").join("plugins")), Vec::<String>::new());
        assert!(!real.join("blender-profile").join("extensions").exists());
    }
}

const ALL: [&str; 3] = ["content", "plugins", "blender"];

// -- test mode: a step whose location is not redirected is refused -----------------------------------------------

#[test]
fn scripts_refused_without_content_dir() {
    let c = Case::new();
    let env = c.env(&["plugins", "blender"]);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("✗ DAZ 脚本"), "{out}");
    c.assert_real_untouched();
}

#[test]
fn plugin_refused_without_daz_plugins() {
    let c = Case::new();
    let env = c.env(&["content", "blender"]);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("✗ DAZ 插件"), "{out}");
    c.assert_real_untouched();
}

#[test]
fn blender_refused_without_user_resources() {
    let c = Case::new();
    let env = c.env(&["content", "plugins"]);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("✗ Blender 扩展"), "{out}");
    assert!(c.world.blender_commands("install-file").is_empty());
    c.assert_real_untouched();
}

#[test]
fn uninstall_refused_in_test_mode_without_content_dir() {
    let c = Case::new();
    let full = c.env(&ALL);
    assert_eq!(run(&full, "install", Some(&c.pkg), &[]).0, 0);
    let bare = env(&c.world, c.root(), &["plugins", "blender"]);
    let (code, out) = run(&bare, "uninstall", None, &[]);
    assert_eq!(code, 1, "{out}");
    assert_eq!(files_under(&c.scripts(&full)).len(), 2);
}

// -- a running program skips its steps -------------------------------------------------------------------------------

#[test]
fn daz_running_skips_the_daz_steps() {
    let c = Case::new();
    c.world.set_running(&["dazstudio.exe"]);
    let env = c.env(&ALL);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("– DAZ 脚本：跳过"), "{out}");
    assert!(out.contains("– DAZ 插件：跳过"), "{out}");
    assert!(!c.scripts(&env).exists());
    assert_eq!(files_under(env.daz_plugins.as_ref().unwrap()), Vec::<String>::new());
    assert!(out.contains("✓ Blender 扩展"), "{out}");
}

#[test]
fn daz_running_skips_the_daz_uninstall() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    c.world.set_running(&["dazstudio.exe"]);
    let (code, out) = run(&env, "uninstall", None, &[]);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.scripts(&env)).len(), 2);
    assert_eq!(files_under(env.daz_plugins.as_ref().unwrap()), vec![DLL.to_string()]);
}

/// Plan item 22 acceptance 3: a sibling project's isolated Daz Studio started while the UAC prompt was up and loaded
/// the plugin, so its DLL could be neither replaced nor removed, by the administrator either. Then the step is left
/// for later (close Daz Studio, run again), not reported as a failure with no reason; when no Daz Studio is open, the
/// failure stays a failure.
#[test]
fn daz_started_during_the_plugin_step_skips_it() {
    for daz in [Some(1), None] {
        let c = Case::new();
        let env = c.env(&ALL);
        assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
        let dll = env.daz_plugins.as_ref().unwrap().join(DLL);
        let held = Held::new(&dll);
        let before = fs::read(&dll).unwrap();
        c.world.looks.set(0);
        c.world.daz_after.set(daz);
        c.world.elevation.set(Some(5));
        let (code, out) = run(&env, "uninstall", None, &["--skip", "scripts,blender"]);
        drop(held);
        assert_eq!(fs::read(&dll).unwrap(), before);
        if daz.is_some() {
            assert_eq!(code, 0, "{out}");
            assert!(out.contains("– DAZ 插件：跳过"), "{out}");
            assert!(fs::read_to_string(record_path(&env)).unwrap().contains("\"plugin\""));
        } else {
            assert_eq!(code, 1, "{out}");
            assert!(out.contains("✗ DAZ 插件"), "{out}");
        }

        // read-only too: writing it is then refused as "access denied" (on Windows, else "in use"), so the copy is
        // tried as administrator, as in Program Files
        for readonly in [false, true] {
            write(&dll, b"MZ old");
            let held = Held::new(&dll);
            set_readonly(&dll, readonly);
            let before = fs::read(&dll).unwrap();
            c.world.looks.set(0);
            let (code, out) = run(&env, "install", Some(&c.pkg), &["--skip", "scripts,blender"]);
            drop(held);
            set_readonly(&dll, false);
            assert_eq!(fs::read(&dll).unwrap(), before);
            if daz.is_some() {
                assert_eq!(code, 0, "{out}");
                assert!(out.contains("– DAZ 插件：跳过"), "{out}");
            } else {
                assert_eq!(code, 1, "{out}");
                assert!(out.contains("✗ DAZ 插件"), "{out}");
            }
        }
    }
}

#[allow(clippy::permissions_set_readonly_false)] // Windows: the read-only attribute only
fn set_readonly(file: &Path, readonly: bool) {
    let mut permissions = fs::metadata(file).unwrap().permissions();
    permissions.set_readonly(readonly);
    fs::set_permissions(file, permissions).unwrap();
}

#[test]
fn blender_running_skips_the_blender_step() {
    let c = Case::new();
    c.world.set_running(&["blender.exe"]);
    let env = c.env(&ALL);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("– Blender 扩展：跳过"), "{out}");
    assert!(c.world.blender_commands("install-file").is_empty());
    assert_eq!(files_under(&c.scripts(&env)).len(), 2);
    c.world.set_running(&[]);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    c.world.set_running(&["blender.exe"]);
    run(&env, "uninstall", None, &[]);
    assert!(c.world.blender_commands("remove").is_empty());
}

// -- install and uninstall -----------------------------------------------------------------------------------------

#[test]
fn install_puts_each_part_in_place() {
    let c = Case::new();
    let env = c.env(&ALL);
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.scripts(&env)), ["Send to Blender.dsa", "dbb_export.js"]);
    assert_eq!(files_under(env.daz_plugins.as_ref().unwrap()), [DLL]);
    let folders: Vec<String> = c
        .world
        .blender_commands("install-file")
        .iter()
        .map(|cmd| Path::new(&cmd[0]).parent().unwrap().file_name().unwrap().to_string_lossy().into_owned())
        .collect();
    assert_eq!(folders, ["Blender 5.2", "Blender 5.3"]);
    for v in ["5.2", "5.3"] {
        let manifest = c.profile(&env, v).join("extensions").join("user_default").join(EXT_ID).join("blender_manifest.toml");
        assert!(manifest.is_file(), "{}", manifest.display());
    }
    let record = read_record(&env);
    assert_eq!(record["version"], "0.1.0");
    let files: Vec<&String> = record["scripts"]["files"].as_object().unwrap().keys().collect();
    assert_eq!(files, ["Send to Blender.dsa", "dbb_export.js"]);
    c.assert_real_untouched();
    assert_eq!(run(&env, "status", Some(&c.pkg), &[]).0, 0);
    // 2026-12-08: Blender 5.2 and 5.3 load the user's real preferences while BLENDER_USER_RESOURCES is missing
    assert!(c.world.real_prefs_loaded.borrow().is_empty());
}

#[test]
fn uninstall_leaves_other_files_and_extensions() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    write(&c.scripts(&env).join("my own script.dsa"), b"// the user's");
    write(&c.scripts(&env).join("dbb_export.js"), b"// edited by the user");
    let neighbour = env.content_dir.as_ref().unwrap().join("Scripts").join("Other").join("tool.dsa");
    write(&neighbour, b"x");
    let other_ext = c.profile(&env, "5.3").join("extensions").join("user_default").join("other_ext").join("blender_manifest.toml");
    write(&other_ext, b"x");
    let (code, out) = run(&env, "uninstall", None, &[]);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.scripts(&env)), ["dbb_export.js", "my own script.dsa"]);
    assert!(neighbour.is_file());
    assert!(other_ext.is_file());
    assert_eq!(files_under(env.daz_plugins.as_ref().unwrap()), Vec::<String>::new());
    for v in ["5.2", "5.3"] {
        assert!(!c.profile(&env, v).join("extensions").join("user_default").join(EXT_ID).exists());
    }
    let removed: Vec<String> = c.world.blender_commands("remove").iter().map(|cmd| cmd.last().unwrap().clone()).collect();
    assert_eq!(removed, [format!("user_default.{EXT_ID}"), format!("user_default.{EXT_ID}")]);
    assert!(!env.data.exists());
}

#[test]
fn uninstall_removes_the_folder_it_emptied_and_the_extension_user_data() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    let user_data = c.profile(&env, "5.2").join("extensions").join(".user").join("user_default").join(EXT_ID).join("settings.json");
    write(&user_data, b"x");
    assert_eq!(run(&env, "uninstall", None, &[]).0, 0);
    assert!(!c.scripts(&env).exists());
    assert!(env.content_dir.as_ref().unwrap().join("Scripts").is_dir());
    assert!(!user_data.parent().unwrap().exists());
}

#[test]
fn uninstall_refuses_a_record_outside_the_content_dir() {
    let c = Case::new();
    let env = c.env(&ALL);
    let elsewhere = c.root().join("elsewhere").join("Scripts").join("Ropeway");
    let file = elsewhere.join("Send to Blender.dsa");
    write(&file, b"// send\n");
    let digest = sha256::file(&file).unwrap();
    let record = json!({"scripts": {"folder": show(&elsewhere), "files": {"Send to Blender.dsa": digest}}});
    write_record(&env, record.as_object().unwrap()).unwrap();
    let (code, out) = run(&env, "uninstall", None, &["--skip", "plugin,blender"]);
    assert_eq!(code, 1, "{out}");
    assert!(file.is_file());
}

#[test]
fn reinstall_after_an_update() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    write(&scripts_in(&c.pkg).join("dbb_export.js"), b"// export 2\n");
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    assert_eq!(fs::read(c.scripts(&env).join("dbb_export.js")).unwrap(), b"// export 2\n");
    assert_eq!(run(&env, "uninstall", None, &[]).0, 0);
    assert!(!c.scripts(&env).exists());
}

#[test]
fn find_blenders_from_5_2_on() {
    let c = Case::new();
    let env = c.env(&ALL);
    let versions: Vec<(u32, u32)> = find_blenders(&env, &[]).into_iter().map(|(v, _)| v).collect();
    assert_eq!(versions, [(5, 2), (5, 3)]);
}

#[test]
fn skip_names_steps() {
    let c = Case::new();
    let env = c.env(&ALL);
    let (code, out) = run(&env, "install", Some(&c.pkg), &["--skip", "plugin,blender"]);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(env.daz_plugins.as_ref().unwrap()), Vec::<String>::new());
    assert!(c.world.blender_commands("install-file").is_empty());
    let args = parse(&["install".into(), "--yes".into(), "--skip".into(), "clients".into()]).unwrap();
    let refused = install(&env, &args, &c.pkg, &mut Vec::new()).unwrap_err();
    assert_eq!(refused, "--skip 只认 scripts,plugin,blender，不认识：clients");
}

// -- added with plan item 22 -----------------------------------------------------------------------------------------

#[test]
fn an_upgrade_removes_what_only_the_older_release_had() {
    // plan candidate 14: install.py left a file only the older release had in the content directory, unrecorded
    let c = Case::new();
    let env = c.env(&ALL);
    write(&scripts_in(&c.pkg).join("dbb_old.js"), b"// old\n");
    write(&scripts_in(&c.pkg).join("dbb_edited.js"), b"// old too\n");
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    write(&c.scripts(&env).join("dbb_edited.js"), b"// edited by the user");
    fs::remove_file(scripts_in(&c.pkg).join("dbb_old.js")).unwrap();
    fs::remove_file(scripts_in(&c.pkg).join("dbb_edited.js")).unwrap();
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("删除上一版独有的 1 个文件"), "{out}");
    assert!(out.contains("dbb_edited.js（装好后被改过，留着）"), "{out}");
    assert_eq!(files_under(&c.scripts(&env)), ["Send to Blender.dsa", "dbb_edited.js", "dbb_export.js"]);
    let record = read_record(&env);
    let files: Vec<&String> = record["scripts"]["files"].as_object().unwrap().keys().collect();
    assert_eq!(files, ["Send to Blender.dsa", "dbb_export.js"]);
    assert_eq!(run(&env, "uninstall", None, &[]).0, 0);
    assert_eq!(files_under(&c.scripts(&env)), ["dbb_edited.js"]);
}

#[test]
fn an_upgrade_keeps_a_file_the_new_release_names_in_other_letters() {
    // on Windows DBB_EXPORT.JS and dbb_export.js are one file: the new release's must stay
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    let mut record = read_record(&env);
    let digest = sha256::file(&c.scripts(&env).join("dbb_export.js")).unwrap();
    record["scripts"]["files"] = json!({"Send to Blender.dsa": record["scripts"]["files"]["Send to Blender.dsa"], "DBB_EXPORT.JS": digest});
    write_record(&env, &record).unwrap();
    let (code, out) = run(&env, "install", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert!(c.scripts(&env).join("dbb_export.js").is_file(), "{out}");
}

#[test]
fn an_install_elsewhere_is_kept_for_the_uninstall() {
    let c = Case::new();
    let env = c.env(&ALL);
    let old = env.content_dir.as_ref().unwrap().join("Old Library").join("Scripts").join("DazBlenderBridge");
    write(&old.join("Send to Blender.dsa"), b"// send\n");
    let digest = sha256::file(&old.join("Send to Blender.dsa")).unwrap();
    let record = json!({"scripts": {"folder": show(&old), "files": {"Send to Blender.dsa": digest}}, "version": "0.3.0"});
    write_record(&env, record.as_object().unwrap()).unwrap();
    assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
    let record = read_record(&env);
    assert_eq!(record["old_scripts"][0]["folder"], show(&old));
    assert!(old.join("Send to Blender.dsa").is_file(), "an install elsewhere stays until the uninstall");
    assert_eq!(run(&env, "uninstall", None, &[]).0, 0);
    assert!(!old.exists());
    assert!(!c.scripts(&env).exists());
}

/// Root plan item 70: one plugin took the place of two, and Daz Studio cannot have an old one beside it.
#[test]
fn an_old_plugin_keeps_the_new_one_out() {
    for old in ["dsp_DazBlenderBridge.dll", "dsp_DazBlenderMCP.dll"] {
        let c = Case::new();
        let env = c.env(&DIAG);
        let plugins = env.daz_plugins.clone().unwrap();
        write(&plugins.join(old), b"MZ old");
        let (code, out) = run(&env, "install", Some(&c.pkg), &["--skip", "scripts,blender"]);
        assert_eq!(code, 1, "{out}");
        assert!(out.contains("✗ DAZ 插件") && out.contains(&format!("还有旧插件 {old}，不能和 dsp_Ropeway.dll 同时装着")), "{out}");
        assert_eq!(files_under(&plugins), [old]);
        let (_, out) = run(&env, "status", Some(&c.pkg), &[]);
        assert!(out.contains(&format!("还有旧插件 {old}")), "{out}");
        // beside an installed new one it is still the problem, though that DLL is the package's
        write(&plugins.join(DLL), b"MZ plugin");
        let (code, out) = diagnose_run(&c, &env);
        assert_eq!(code, 1, "{out}");
        let (line, next) = report_line(&out, "✗ DAZ 插件：");
        assert!(line.contains(&format!("还有旧插件 {old}")) && next.contains("uninstall.cmd"), "{out}");
        // the uninstall leaves the old one to the package it came from, and says so
        let (code, out) = run(&env, "uninstall", None, &["--skip", "scripts,blender"]);
        assert_eq!(code, 0, "{out}");
        assert_eq!(files_under(&plugins), [old]);
        assert!(out.contains(&format!("还有旧插件 {old}")) && out.contains("DazBlenderMCP 用的也是这个插件"), "{out}");
        // without it the same install goes through
        fs::remove_file(plugins.join(old)).unwrap();
        let (code, out) = run(&env, "install", Some(&c.pkg), &["--skip", "scripts,blender"]);
        assert_eq!(code, 0, "{out}");
        assert_eq!(files_under(&plugins), [DLL]);
        c.assert_real_untouched();
    }
}

#[test]
fn the_record_is_written_as_install_py_wrote_it() {
    // json.dump(record, ensure_ascii=False, indent=1), printed by Python 3.15
    let record = json!({
        "scripts": {"folder": "C:\\Users\\张三\\Documents\\DAZ 3D\\Studio\\My Library\\Scripts\\DazBlenderBridge",
                    "files": {"Send to Blender.dsa": "ab", "dbb_export.js": "cd"}},
        "old_scripts": [],
        "plugin": "C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins\\dsp_DazBlenderBridge.dll",
        "blenders": ["C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"],
        "version": "0.3.0",
        "installed": "2026-12-08 10:00:00",
        "note": "tab\there \"q\" \u{1}",
        "empty": {},
    });
    let python = "{\n \"scripts\": {\n  \"folder\": \"C:\\\\Users\\\\张三\\\\Documents\\\\DAZ 3D\\\\Studio\\\\My Library\\\\Scripts\\\\DazBlenderBridge\",\n  \"files\": {\n   \"Send to Blender.dsa\": \"ab\",\n   \"dbb_export.js\": \"cd\"\n  }\n },\n \"old_scripts\": [],\n \"plugin\": \"C:\\\\Program Files\\\\DAZ 3D\\\\DAZStudio6\\\\plugins\\\\dsp_DazBlenderBridge.dll\",\n \"blenders\": [\n  \"C:\\\\Program Files\\\\Blender Foundation\\\\Blender 5.2\\\\blender.exe\"\n ],\n \"version\": \"0.3.0\",\n \"installed\": \"2026-12-08 10:00:00\",\n \"note\": \"tab\\there \\\"q\\\" \\u0001\",\n \"empty\": {}\n}";
    assert_eq!(record_text(record.as_object().unwrap()), python);
}

#[test]
fn a_record_install_py_wrote_is_read_and_removed() {
    // a 0.3.0 install made by install.py: its record's text, the scripts and the plugin it put in place
    let c = Case::new();
    let env = c.env(&["content", "plugins", "blender"]);
    let scripts = env.content_dir.as_ref().unwrap().join("Scripts").join("DazBlenderBridge");
    write(&scripts.join("Send to Blender.dsa"), b"// send 0.3.0\n");
    write(&scripts.join("dbb_only_in_030.js"), b"// gone in 0.4.0\n");
    let plugin = env.daz_plugins.as_ref().unwrap().join("dsp_DazBlenderBridge.dll");
    write(&plugin, b"MZ 0.3.0");
    let digest = |name: &str| sha256::file(&scripts.join(name)).unwrap();
    let text = format!(
        "{{\n \"scripts\": {{\n  \"folder\": {},\n  \"files\": {{\n   \"Send to Blender.dsa\": \"{}\",\n   \"dbb_only_in_030.js\": \"{}\"\n  }}\n }},\n \"plugin\": {},\n \"version\": \"0.3.0\",\n \"installed\": \"2026-12-08 10:00:00\"\n}}",
        Value::from(show(&scripts)),
        digest("Send to Blender.dsa"),
        digest("dbb_only_in_030.js"),
        Value::from(show(&plugin)),
    );
    write(&record_path(&env), text.as_bytes());
    let (code, out) = run(&env, "status", Some(&c.pkg), &[]);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("版本 0.3.0，2026-12-08 10:00:00"), "{out}");
    assert!(out.contains("2/2 个文件在"), "{out}");
    let (code, out) = run(&env, "uninstall", None, &["--skip", "blender"]);
    assert_eq!(code, 0, "{out}");
    assert!(!scripts.exists(), "{out}");
    // its plugin has another name since root plan item 70: said, not removed (until item 72)
    assert!(plugin.is_file() && out.contains("还有旧插件 dsp_DazBlenderBridge.dll"), "{out}");
    assert!(!env.data.exists(), "{out}");
}

#[test]
fn no_at_the_prompt_changes_nothing() {
    let mut c = Case::new();
    c.world.answer = Some("n\n".into());
    let env = c.env(&ALL);
    let args = parse(&["install".to_string()]).unwrap();
    let mut out = Vec::new();
    assert_eq!(install(&env, &args, &c.pkg, &mut out).unwrap(), 1);
    let out = String::from_utf8(out).unwrap();
    assert!(out.contains("继续吗？[Y/n] 没有做任何改动。"), "{out}");
    assert!(!env.data.exists() && !c.scripts(&env).exists());
}

#[test]
fn the_hidden_commands_touch_the_plugin_dll_only() {
    let t = Tmp::new();
    let src = t.0.join("pkg").join(DLL);
    write(&src, b"MZ plugin");
    let other = t.0.join("pkg").join("other.dll");
    write(&other, b"MZ other");
    let dst = t.0.join("plugins").join(DLL);
    fs::create_dir_all(dst.parent().unwrap()).unwrap();
    let a = |v: &[&Path]| v.iter().map(|p| show(p)).collect::<Vec<String>>();
    let with = |cmd: &str, v: &[&Path]| elevated(&[vec![cmd.to_string()], a(v)].concat());
    assert_eq!(with(COPY_PLUGIN, &[&other, &dst]), Some(NOT_THE_DLL));
    assert!(!dst.exists());
    assert_eq!(with(COPY_PLUGIN, &[&src, &dst.with_file_name("x.dll")]), Some(NOT_THE_DLL));
    assert_eq!(with(COPY_PLUGIN, &[&src, &dst]), Some(0));
    assert_eq!(fs::read(&dst).unwrap(), b"MZ plugin");
    assert_eq!(with(REMOVE_PLUGIN, &[&other]), Some(NOT_THE_DLL));
    assert!(other.exists());
    assert_eq!(with(REMOVE_PLUGIN, &[&dst]), Some(0));
    assert!(!dst.exists());
    // what failed comes back as its OS error code (here: no such file), for the starting program's message
    let gone = io::Error::from(io::ErrorKind::NotFound);
    let code = with(REMOVE_PLUGIN, &[&dst]).unwrap();
    assert!(code != 0 && code != NOT_THE_DLL && io::Error::from_raw_os_error(code).kind() == gone.kind(), "{code}");
    assert_eq!(elevated(&["install".into()]), None);
    assert_eq!(elevated(&[COPY_PLUGIN.into(), show(&src)]), None);
}

#[test]
fn the_administrator_process_is_quoted_in_the_message() {
    assert_eq!(child_said(0), "管理员进程报告成功");
    let said = child_said(5);
    assert!(said.starts_with("管理员进程：") && said.contains("os error 5"), "{said}");
}

#[test]
fn command_lines_quote_as_windows_reads_them() {
    assert_eq!(quote(r"C:\plugins\x.dll"), r"C:\plugins\x.dll");
    assert_eq!(quote(r"C:\Program Files\DAZ 3D\x.dll"), r#""C:\Program Files\DAZ 3D\x.dll""#);
    assert_eq!(quote(r"C:\a b\"), r#""C:\a b\\""#);
    assert_eq!(quote(r#"say "hi""#), r#""say \"hi\"""#);
    assert_eq!(quote(""), r#""""#);
    assert_eq!(command_line(&[COPY_PLUGIN.into(), r"C:\a b\x.dll".into()]), r#"__copy-plugin "C:\a b\x.dll""#);
}

#[test]
fn blender_is_asked_what_install_py_asked() {
    // and, since root plan item 71, which of the two extensions ours replaced are enabled
    assert_eq!(
        blender_state_expr(),
        "import bpy, json, os; d = bpy.utils.user_resource('EXTENSIONS', path='user_default'); print('FERRY-STATE ' + \
         json.dumps({'enabled': 'bl_ext.user_default.ropeway' in bpy.context.preferences.addons, 'installed': \
         os.path.isfile(os.path.join(d, 'ropeway', 'blender_manifest.toml')), 'folder': d, 'user_data': \
         os.path.join(bpy.utils.user_resource('EXTENSIONS'), '.user', 'user_default', 'ropeway'), 'old': [i for i in \
         ('dbb_bridge', 'dazblender_mcp') if 'bl_ext.user_default.' + i in bpy.context.preferences.addons]}))"
    );
}

#[test]
fn the_command_line_reads_as_argparse_read_it() {
    let argv = |s: &str| s.split(' ').map(String::from).collect::<Vec<_>>();
    let a = parse(&argv("--yes status --skip=plugin --blender a.exe --blender b.exe --data d")).unwrap();
    assert_eq!((a.action, a.yes, a.skip.as_deref(), a.data.as_deref()), (Action::Status, true, Some("plugin"), Some("d")));
    assert_eq!(a.blender, ["a.exe", "b.exe"]);
    assert_eq!(parse(&[]).unwrap().action, Action::Install);
    assert_eq!(parse(&argv("uninstall")).unwrap().action, Action::Uninstall);
    assert_eq!(parse(&argv("diagnose")).unwrap().action, Action::Diagnose);
    assert_eq!(parse(&argv("--help")).unwrap_err(), ParseStop::Help);
    for bad in ["remove", "install status", "--skip", "--skip --yes", "--frobnicate", "--yes=1"] {
        assert!(matches!(parse(&argv(bad)), Err(ParseStop::Usage(_))), "{bad}");
    }
}

#[test]
fn inside_means_the_folder_or_under_it() {
    let root = Path::new("/c/content");
    assert!(inside("/c/content", root));
    assert!(inside("/c/content/Scripts/DazBlenderBridge", root));
    assert!(!inside("/c/content2/Scripts", root));
    assert!(!inside("/c", root));
}

// -- diagnose (plan item 30): each check fine, missing and blocked; read only ---------------------------------------

/// The parts diagnose reads, all redirected.
const DIAG: [&str; 4] = ["content", "plugins", "blender", "appdata"];
const LOADED: &str = "[VERBOSE] :: \tdsp_Ropeway.dll successfully loaded";

/// (file, sha256) of every file under `folder`.
fn digests(folder: &Path) -> Vec<(String, String)> {
    files_under(folder).into_iter().map(|f| (f.clone(), sha256::file(&folder.join(&f)).unwrap())).collect()
}

/// Runs diagnose: (exit code, what it printed). It must change no file it reads (the content directory, plugins, the
/// install record, Daz Studio's log; the Blender side is simulated by Fake).
fn diagnose_run(c: &Case, env: &Env) -> (u8, String) {
    let parts = ["content", "plugins", "data", "appdata"].map(|p| c.root().join(p));
    let before: Vec<_> = parts.iter().map(|p| digests(p)).collect();
    let r = run(env, "diagnose", Some(&c.pkg), &[]);
    let after: Vec<_> = parts.iter().map(|p| digests(p)).collect();
    assert_eq!(after, before, "diagnose changed a file\n{}", r.1);
    r
}

/// The report line that starts with `start`, and the "next step" line under it (empty when none).
fn report_line<'a>(out: &'a str, start: &str) -> (&'a str, &'a str) {
    let lines: Vec<&str> = out.lines().collect();
    let i = lines.iter().position(|l| l.starts_with(start)).unwrap_or_else(|| panic!("no line {start:?} in\n{out}"));
    let next = lines.get(i + 1).filter(|l| l.starts_with("    下一步：")).copied().unwrap_or("");
    (lines[i], next)
}

/// Daz Studio's log in the redirected %APPDATA%: one start per item, each with the line given for our plugin (None:
/// no line). Starts are dated 2026-12-10, -11, ...
fn write_daz_log(env: &Env, starts: &[Option<&str>]) -> PathBuf {
    let mut text = String::new();
    for (i, line) in starts.iter().enumerate() {
        let day = format!("2026-12-1{i}");
        text.push_str(&format!("{day} 16:04:59.710 +++++++++++++++ Daz Studio 6.26.2026.30901 starting +++++++++++++++++\n"));
        text.push_str(&format!("{day} 16:05:02.924 [INFO] :: Loading plugins...\n"));
        text.push_str(&format!("{day} 16:05:02.927 [VERBOSE] :: \tdsp_ClothesSimulation.dll successfully loaded\n"));
        if let Some(line) = line {
            text.push_str(&format!("{day} 16:05:02.930 {line}\n"));
        }
        text.push_str(&format!("{day} 16:05:04.238 [INFO] :: Ropeway: plugin 0.1.0 started\n"));
        text.push_str(&format!("{day} 16:05:04.261 [INFO] :: DAZ Studio started\n"));
    }
    let path = env.appdata.as_ref().unwrap().join("DAZ 3D").join("Studio6").join("log.txt");
    write(&path, text.as_bytes());
    path
}

/// `t` as an event's SystemTime: "2026-12-11T04:35:02.1234567Z".
fn utc_text(t: SystemTime) -> String {
    let since = t.duration_since(SystemTime::UNIX_EPOCH).unwrap();
    let secs = since.as_secs() as i64;
    let (y, m, d) = diagnose::civil_from_days(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}.{:07}Z", s / 3600, s / 60 % 60, s % 60, since.subsec_nanos() / 100)
}

/// A Code Integrity block event (3077) as Windows renders it, for `file`, at `at`, by `policy`.
fn ci_event(file: &Path, at: SystemTime, policy: &str) -> String {
    let shown = show(file);
    let tail = if shown.as_bytes().get(1) == Some(&b':') { &shown[2..] } else { shown.as_str() };
    format!(
        "<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>3077</EventID>\
         <TimeCreated SystemTime='{}'/></System><EventData><Data Name='File Name'>\\Device\\HarddiskVolume3{tail}</Data>\
         <Data Name='Process Name'>\\Device\\HarddiskVolume3\\Program Files\\DAZ 3D\\DAZStudio6\\DAZStudio.exe</Data>\
         <Data Name='PolicyName'>{policy}</Data></EventData></Event>",
        utc_text(at)
    )
}

/// A Case with Ferry installed into every redirected part, and Daz Studio started since (its log says it loaded the
/// plugin).
fn installed() -> Case {
    let c = Case::new();
    {
        let env = c.env(&DIAG);
        assert_eq!(run(&env, "install", Some(&c.pkg), &[]).0, 0);
        write_daz_log(&env, &[Some(LOADED)]);
    }
    c
}

fn plugin_dll(env: &Env) -> PathBuf {
    env.daz_plugins.as_ref().unwrap().join(DLL)
}

#[test]
fn diagnose_finds_nothing_wrong_after_an_install() {
    let c = installed();
    let env = c.env(&DIAG);
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 0, "{out}");
    for check in ["✓ DAZ 脚本", "✓ DAZ 插件", "✓ DAZ 日志", "✓ Blender 5.2", "✓ Blender 5.3", "✓ 智能应用控制", "✓ 代码完整性"] {
        report_line(&out, check);
    }
    assert!(!out.contains('✗') && !out.contains("\n–") && !out.contains("\n!"), "{out}");
    assert!(out.starts_with("Ferry 0.1.0 诊断：只读，不改任何东西。\n") && out.ends_with("没有发现问题。\n"), "{out}");
    assert!(report_line(&out, "✓ DAZ 日志").0.contains("（2026-12-10 16:04:59）载入了插件，插件 0.1.0 已启动"), "{out}");
    c.assert_real_untouched();
}

#[test]
fn diagnose_names_what_is_missing() {
    let c = Case::new();
    let env = c.env(&DIAG);
    c.world.sac.set(None);
    *c.world.ci_events.borrow_mut() = Err(5);
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let next = "    下一步：关掉 DAZ Studio 和 Blender，运行发布包里的 install.cmd";
    assert_eq!(report_line(&out, "✗ DAZ 脚本：DAZ Studio 的第一个内容目录").1, next, "{out}");
    assert!(report_line(&out, "✗ DAZ 插件：没有安装").1.starts_with(next), "{out}");
    report_line(&out, "– DAZ 日志：没有 ");
    assert_eq!(report_line(&out, "✗ Blender 5.2：没有安装扩展").1, next, "{out}");
    report_line(&out, "✗ Blender 5.3：没有安装扩展");
    report_line(&out, "– 智能应用控制：读不到状态");
    report_line(&out, "– 代码完整性：读不了 Windows 的日志 Microsoft-Windows-CodeIntegrity/Operational");
    assert!(out.ends_with("发现 4 个问题（3 项查不了，见 –），下一步见每个 ✗ 下面；处理后再运行一次诊断。\n"), "{out}");
    c.assert_real_untouched();
}

#[test]
fn diagnose_scripts() {
    let c = installed();
    let env = c.env(&DIAG);
    let folder = c.scripts(&env);
    // changed: another version of one file
    write(&folder.join("dbb_export.js"), b"// export 0.0.9\n");
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (line, next) = report_line(&out, "✗ DAZ 脚本：");
    assert!(line.ends_with("里有 1 个文件与发布包里的不同（别的版本或改过）：dbb_export.js") && next.contains("同一个发布包"), "{out}");
    // missing: one file
    fs::remove_file(folder.join("dbb_export.js")).unwrap();
    let out = diagnose_run(&c, &env).1;
    assert!(report_line(&out, "✗ DAZ 脚本：").0.ends_with("缺 1 个文件：dbb_export.js"), "{out}");
    // all missing from the first content directory, but in another one: Daz Studio finds them there
    let other = c.root().join("other library");
    copy_tree(&scripts_in(&c.pkg), &other.join("Scripts").join("Ropeway"));
    fs::remove_dir_all(&folder).unwrap();
    c.world.more_settings.borrow_mut().insert("ContentDir1".into(), show(&other));
    let (code, out) = diagnose_run(&c, &env);
    assert!(report_line(&out, "! DAZ 脚本：不在第一个内容目录").0.contains(&show(&other)), "{out}");
    assert_eq!(code, 0, "{out}");
}

fn copy_tree(from: &Path, to: &Path) {
    for f in files_under(from) {
        write(&to.join(&f), &fs::read(from.join(&f)).unwrap());
    }
}

#[test]
fn diagnose_plugin() {
    let c = installed();
    let env = c.env(&DIAG);
    let dll = plugin_dll(&env);
    write(&dll, b"MZ another version");
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (line, next) = report_line(&out, "✗ DAZ 插件：");
    assert!(line.ends_with("与发布包里的不同（别的版本）") && next.contains("同一个发布包"), "{out}");
    fs::remove_file(&dll).unwrap();
    write_daz_log(&env, &[None]);
    let out = diagnose_run(&c, &env).1;
    assert!(report_line(&out, "✗ DAZ 插件：没有安装").1.contains("UAC"), "{out}");
    // without the plugin the log has no line about it: nothing to fix there
    report_line(&out, "! DAZ 日志：DAZ Studio 最近一次启动（2026-12-10 16:04:59）没有载入插件（没有安装）");
}

#[test]
fn diagnose_daz_log() {
    let c = installed();
    let env = c.env(&DIAG);
    // the last start disabled it (an earlier one had loaded it)
    let log = write_daz_log(&env, &[Some(LOADED), Some("[WARNING] :: \tdsp_Ropeway.dll is manually disabled")]);
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (line, next) = report_line(&out, "✗ DAZ 日志：");
    assert_eq!(line, "✗ DAZ 日志：DAZ Studio 最近一次启动（2026-12-11 16:04:59）没有载入插件：dsp_Ropeway.dll is manually disabled");
    assert!(next.contains("About Installed Plugins"), "{out}");
    write_daz_log(&env, &[Some("[WARNING] :: \tdsp_Ropeway.dll cannot be loaded - it was made for an unsupported version of Daz Studio")]);
    assert!(report_line(&diagnose_run(&c, &env).1, "✗ DAZ 日志：").1.contains("6.26"));
    // loaded, but an environment variable keeps it from listening
    write_daz_log(&env, &[Some(LOADED)]);
    let text = fs::read_to_string(&log).unwrap();
    write(&log, text.replace("0.1.0 started\n", "0.1.0 started, not listening (ROPEWAY_LISTEN=0)\n").as_bytes());
    let (code, out) = diagnose_run(&c, &env);
    assert!(report_line(&out, "! DAZ 日志：").0.contains("插件 0.1.0 已启动，但环境变量 ROPEWAY_LISTEN=0 让它不接收"), "{out}");
    assert_eq!(code, 0, "{out}");
    // no line for an installed plugin: Windows did not let it load
    write_daz_log(&env, &[None]);
    let out = diagnose_run(&c, &env).1;
    assert!(report_line(&out, "✗ DAZ 日志：").0.contains("没有提到插件"), "{out}");
    // ... unless it was installed after that start
    let earlier = fs::File::options().write(true).open(&log).unwrap();
    earlier.set_modified(SystemTime::now() - Duration::from_secs(3600)).unwrap();
    drop(earlier);
    let (code, out) = diagnose_run(&c, &env);
    report_line(&out, "! DAZ 日志：插件是 DAZ Studio 最近一次启动（2026-12-10 16:04:59）之后装上的");
    assert_eq!(code, 0, "{out}");
    // a start that loaded an earlier copy (the real setup on 2026-12-18: 0.3.0 in the log, 0.4.0 installed later)
    let log = write_daz_log(&env, &[Some(LOADED)]);
    let earlier = fs::File::options().write(true).open(&log).unwrap();
    earlier.set_modified(SystemTime::now() - Duration::from_secs(3600)).unwrap();
    drop(earlier);
    let (code, out) = diagnose_run(&c, &env);
    let line = report_line(&out, "! DAZ 日志：DAZ Studio 最近一次启动（2026-12-10 16:04:59）载入了插件").0;
    assert!(line.ends_with("现在的插件是之后装上的，重开 DAZ Studio 才会载入"), "{out}");
    assert_eq!(code, 0, "{out}");
    fs::remove_file(&log).unwrap();
    report_line(&diagnose_run(&c, &env).1, "– DAZ 日志：没有 ");
}

#[test]
fn diagnose_never_reads_the_real_daz_log_in_test_mode() {
    let c = installed();
    // APPDATA is always set: in test mode only --appdata counts
    let real = c.root().join("real-appdata");
    write(&real.join("DAZ 3D").join("Studio6").join("log.txt"), LOADED.as_bytes());
    let mut env = c.env(&ALL);
    env.vars.insert("APPDATA".into(), show(&real));
    let out = run(&env, "diagnose", Some(&c.pkg), &[]).1;
    report_line(&out, "– DAZ 日志：测试模式（--data）下要同时给 --appdata，否则会读真实的 DAZ 日志");
}

#[test]
fn diagnose_blender() {
    let c = installed();
    let env = c.env(&DIAG);
    c.world.ext_blocked.set(true);
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (line, next) = report_line(&out, "✗ Blender 5.3：");
    assert!(line.contains("已启用，但载入失败") && next.contains("Ropeway could not load"), "{out}");
    c.world.ext_blocked.set(false);
    let prefs = c.profile(&env, "5.2").join("prefs.json");
    write(&prefs, b"[]");
    let out = diagnose_run(&c, &env).1;
    report_line(&out, "✗ Blender 5.2：扩展已安装，没有启用");
    report_line(&out, "✓ Blender 5.3：扩展已安装、启用并载入");
    // diagnose asks whether it loaded; install and status still ask what install.py asked
    assert!(c.world.commands.borrow().iter().any(|cmd| cmd.iter().any(|a| a == &blender_loaded_expr())));
    assert_eq!(blender_loaded_expr(), blender_state_expr().replace(
        "'installed':",
        "'loaded': bool(__import__('addon_utils').check('bl_ext.user_default.ropeway')[1]), 'installed':"
    ));
}

/// Root plan item 71: the extension does nothing while one of the two it replaced is enabled; the user removes those.
#[test]
fn an_old_extension_beside_ours_is_named() {
    let c = installed();
    let env = c.env(&DIAG);
    let prefs = c.profile(&env, "5.2").join("prefs.json");
    write(&prefs, br#"["bl_ext.user_default.dbb_bridge", "bl_ext.user_default.ropeway"]"#);
    let what = "旧扩展 Ferry 还启用着，Ropeway 扩展在它停用前不工作";
    let next = "在 Blender 的 编辑 > 偏好设置 > 扩展 里卸载 Ferry，再重启 Blender";
    let (code, out) = diagnose_run(&c, &env);
    let line = report_line(&out, "✗ Blender 5.2：");
    assert!(code == 1 && line.0.ends_with(what) && line.1.contains(next), "{out}");
    report_line(&out, "✓ Blender 5.3：");
    let out = run(&env, "status", Some(&c.pkg), &[]).1;
    assert!(out.contains(&format!("Blender 5.2：已安装并启用，但{what}：{next}")) && out.contains("Blender 5.3：已安装并启用\n"), "{out}");
    let (code, out) = run(&env, "install", Some(&c.pkg), &["--skip", "scripts,plugin"]);
    assert!(code == 0 && out.contains(&format!("Blender 5.2：{what}：{next}")) && !out.contains("5.3：旧"), "{out}");
}

#[test]
fn diagnose_smart_app_control() {
    let c = installed();
    let env = c.env(&DIAG);
    c.world.sac.set(Some(1));
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    assert!(report_line(&out, "✗ 智能应用控制：开着").1.contains("Windows 安全中心"), "{out}");
    c.world.sac.set(Some(2));
    let (code, out) = diagnose_run(&c, &env);
    report_line(&out, "! 智能应用控制：评估模式");
    assert_eq!(code, 0, "{out}");
}

#[test]
fn diagnose_code_integrity() {
    let c = installed();
    let env = c.env(&DIAG);
    let dll = plugin_dll(&env);
    let later = SystemTime::now() + Duration::from_secs(60);
    let set = |events: Vec<String>| *c.world.ci_events.borrow_mut() = Ok(events);
    // Smart App Control blocked the installed plugin
    c.world.sac.set(Some(1));
    set(vec![ci_event(&c.root().join("elsewhere.dll"), later, "VerifiedAndReputableDesktop"), ci_event(&dll, later, "VerifiedAndReputableDesktop")]);
    let out = diagnose_run(&c, &env).1;
    let (line, next) = report_line(&out, "✗ 代码完整性：DAZ 插件 ");
    assert!(line.ends_with("被智能应用控制拦下，DAZ Studio 载入不了它（事件 3077）") && next.contains("智能应用控制"), "{out}");
    // a block from before the file was put there was another copy; Smart App Control's blocks end when it is off
    set(vec![ci_event(&dll, SystemTime::now() - Duration::from_secs(3600), "VerifiedAndReputableDesktop")]);
    report_line(&diagnose_run(&c, &env).1, "✓ 代码完整性：最近 1 条拦截记录里没有 DAZ 插件、Blender 5.2 扩展的编译模块、Blender 5.3 扩展的编译模块");
    c.world.sac.set(Some(0));
    set(vec![ci_event(&dll, later, "VerifiedAndReputableDesktop")]);
    assert_eq!(diagnose_run(&c, &env).0, 0);
    // another policy, and the extension's compiled module
    let module = c.profile(&env, "5.3").join("extensions").join("user_default").join(EXT_ID).join(
        if cfg!(windows) { "dbb_format.pyd" } else { "dbb_format.abi3.so" },
    );
    set(vec![ci_event(&module, later, "Contoso Lockdown")]);
    let (code, out) = diagnose_run(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (line, next) = report_line(&out, "✗ 代码完整性：Blender 5.3 扩展的编译模块 ");
    assert!(line.ends_with("被应用控制策略 Contoso Lockdown 拦下，Blender 5.3 载入不了它（事件 3077）") && next.contains("管理员"), "{out}");
    // none at all
    *c.world.ci_events.borrow_mut() = Err(15007);
    report_line(&diagnose_run(&c, &env).1, "– 代码完整性：读不了");
}

#[test]
fn a_daz_log_is_read_from_its_last_start() {
    let (time, lines) = diagnose::last_start("a\n2026-12-17 16:04:59.710 +++ Daz Studio 6.26 starting +++\nb\n2026-12-18 08:00:00.000 +++ Daz Studio 6.26 starting +++\nc\n");
    assert_eq!((time.as_deref(), lines), (Some("2026-12-18 08:00:00"), vec!["2026-12-18 08:00:00.000 +++ Daz Studio 6.26 starting +++", "c"]));
    assert_eq!(diagnose::last_start("x\ny"), (None, vec!["x", "y"]));
}

#[test]
fn code_integrity_events_are_read_as_windows_writes_them() {
    let xml = "<Event><System><TimeCreated SystemTime=\"2026-12-11T04:35:02.1234567Z\"/></System><EventData>\
               <Data Name=\"File Name\">\\Device\\HarddiskVolume3\\A &amp; B\\x.dll</Data><Data Name=\"PolicyName\">P&#x41;</Data>\
               </EventData></Event>";
    let block = diagnose::ci_block(xml).unwrap();
    assert_eq!((block.file.as_str(), block.policy.as_str()), (r"\Device\HarddiskVolume3\A & B\x.dll", "PA"));
    assert_eq!(utc_text(block.time.unwrap()), "2026-12-11T04:35:02.1234567Z");
    assert!(diagnose::ci_block("<Event><EventData></EventData></Event>").is_none());
    assert_eq!(diagnose::utc_time("2026-13-01T00:00:00Z"), None);
}
