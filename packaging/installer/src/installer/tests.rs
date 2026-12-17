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
    root.join("Content").join("Scripts").join("DazBlenderBridge")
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
        BTreeMap::from([
            ("ContentDir0".to_string(), show(&self.real.join("My Library"))),
            ("InstallPath-64".to_string(), show(&self.real.join("DAZStudio6"))),
        ])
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
            stdout = format!(
                "FERRY-STATE {}\n",
                json!({
                    "enabled": enabled.contains(&ours),
                    "installed": d.join(EXT_ID).join("blender_manifest.toml").is_file(),
                    "folder": show(&d),
                    "user_data": show(&ext.join(".user").join("user_default").join(EXT_ID)),
                })
            );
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
}

/// An Env for `root` whose test mode (--data) redirects the parts named in `redirect`: content, plugins, blender.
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
        env.content_dir.as_ref().unwrap().join("Scripts").join("DazBlenderBridge")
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
    let elsewhere = c.root().join("elsewhere").join("Scripts").join("DazBlenderBridge");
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
    let scripts = c.scripts(&env);
    write(&scripts.join("Send to Blender.dsa"), b"// send 0.3.0\n");
    write(&scripts.join("dbb_only_in_030.js"), b"// gone in 0.4.0\n");
    let plugin = env.daz_plugins.as_ref().unwrap().join(DLL);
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
    assert!(!plugin.exists(), "{out}");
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
    assert_eq!(
        blender_state_expr(),
        "import bpy, json, os; d = bpy.utils.user_resource('EXTENSIONS', path='user_default'); print('FERRY-STATE ' + \
         json.dumps({'enabled': 'bl_ext.user_default.dbb_bridge' in bpy.context.preferences.addons, 'installed': \
         os.path.isfile(os.path.join(d, 'dbb_bridge', 'blender_manifest.toml')), 'folder': d, 'user_data': \
         os.path.join(bpy.utils.user_resource('EXTENSIONS'), '.user', 'user_default', 'dbb_bridge')}))"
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
