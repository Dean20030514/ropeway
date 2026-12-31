// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The installer against a fake package, a fake Blender and temporary folders standing in for the user's real content
//! directory and Daz Studio. Nothing here starts Daz Studio or Blender or touches the real setup: the registry, the
//! process list, the programs run and elevation all go through [`Fake`]. The program itself, with its options and the
//! clients' configurations, is tested in crates/ropeway/tests/installer.rs.

mod status;

use super::*;
use crate::blender::{EXT_ID, find};
use crate::daz::{DLL, Scripts};
use crate::world::{Ran, STATE};
use serde_json::Value;
use std::cell::{Cell, RefCell};
use std::collections::BTreeMap;
use std::fs;
use std::sync::atomic::{AtomicUsize, Ordering};

static NEXT: AtomicUsize = AtomicUsize::new(0);

/// A new temporary folder.
pub fn temp(label: &str) -> PathBuf {
    let n = NEXT.fetch_add(1, Ordering::SeqCst);
    let path = std::env::temp_dir().join(format!("ropeway-unit {label} {}-{n}", std::process::id()));
    let _ = fs::remove_dir_all(&path);
    fs::create_dir_all(&path).unwrap();
    path
}

/// A temporary folder, removed when dropped.
struct Tmp(PathBuf);

impl Drop for Tmp {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn write(path: &Path, data: impl AsRef<[u8]>) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, data).unwrap();
}

fn scripts_in(root: &Path) -> PathBuf {
    root.join("Content").join("Scripts").join("Ropeway")
}

fn make_package(root: &Path) -> PathBuf {
    let pkg = root.join("pkg");
    write(&scripts_in(&pkg).join("Send to Blender.dsa"), "// send\n");
    write(&scripts_in(&pkg).join("dbb_export.js"), "// export\n");
    write(&pkg.join("daz").join(DLL), "MZ plugin");
    write(&pkg.join("blender").join(format!("{EXT_ID}-{VERSION}.zip")), "PK zip");
    write(&pkg.join(EXE), format!("MZ ropeway {VERSION}"));
    pkg
}

/// The outside world of a test: `real` stands for the user's real Daz Studio, reached only through the registry;
/// Blender is simulated on the files of BLENDER_USER_RESOURCES/<version>: its extensions' folders and `prefs.json`
/// (what is enabled).
pub struct Fake {
    pub real: PathBuf,
    pub running: RefCell<BTreeSet<String>>,
    pub commands: RefCell<Vec<Vec<String>>>,
    /// Blender started with BLENDER_USER_RESOURCES missing reads the real preferences
    pub real_prefs_loaded: RefCell<Vec<String>>,
    /// what a person types at the prompts, one after the other; empty: nobody can answer
    pub answers: RefCell<Vec<String>>,
    /// Daz Studio starts once the process list has been looked at this many times (while a UAC prompt is up)
    pub daz_after: Cell<Option<usize>>,
    pub looks: Cell<usize>,
    /// a running program has ended once the process list has been looked at this many times
    pub closed_after: RefCell<BTreeMap<&'static str, usize>>,
    /// how a hidden command run as administrator ends; None: a test must never get that far
    pub elevation: Cell<Option<Result<Option<u32>, u32>>>,
    pub sac: Cell<Option<u32>>,
    pub ci_events: RefCell<Result<Vec<String>, u32>>,
    pub desktop: Option<SystemTime>,
    /// the extension is enabled but did not load (its compiled module blocked)
    pub ext_blocked: Cell<bool>,
    /// the version of a Blender that does not start
    pub broken: Cell<Option<&'static str>>,
    /// Daz Studio's settings
    pub settings: RefCell<BTreeMap<String, String>>,
    /// the commands Blenders registered to open a .blend file, Steam's folder and the Store's Blender packages
    pub registered: RefCell<Vec<String>>,
    pub steam: RefCell<Option<PathBuf>>,
    pub store: RefCell<Vec<String>>,
    /// Claude Code's CLI, given its arguments
    pub claude: RefCell<Option<Cli>>,
}

type Cli = Box<dyn FnMut(&[String]) -> io::Result<Ran>>;

impl Default for Fake {
    fn default() -> Fake {
        Fake {
            real: PathBuf::new(),
            running: RefCell::default(),
            commands: RefCell::default(),
            real_prefs_loaded: RefCell::default(),
            answers: RefCell::default(),
            daz_after: Cell::new(None),
            looks: Cell::new(0),
            closed_after: RefCell::default(),
            elevation: Cell::new(None),
            sac: Cell::new(Some(0)),
            ci_events: RefCell::new(Ok(Vec::new())),
            desktop: None,
            ext_blocked: Cell::new(false),
            broken: Cell::new(None),
            settings: RefCell::default(),
            registered: RefCell::default(),
            steam: RefCell::default(),
            store: RefCell::default(),
            claude: RefCell::default(),
        }
    }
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

/// A fake Blender's profile.
struct Profile(PathBuf);

impl Profile {
    fn extension(&self, repo: &str, id: &str) -> PathBuf {
        self.0.join("extensions").join(repo).join(id)
    }

    /// The enabled extensions, "bl_ext.<repo>.<id>", in order.
    fn enabled(&self) -> Vec<String> {
        let text = fs::read_to_string(self.0.join("prefs.json")).unwrap_or_else(|_| "[]".into());
        serde_json::from_str(&text).unwrap()
    }

    fn enable(&self, key: &str, on: bool) {
        let mut enabled = self.enabled();
        enabled.retain(|e| e != key);
        if on {
            enabled.push(key.to_string());
        }
        write(&self.0.join("prefs.json"), serde_json::to_string(&enabled).unwrap());
    }

    fn put(&self, repo: &str, id: &str, version: &str, enabled: bool) {
        write(&self.extension(repo, id).join("blender_manifest.toml"), version);
        self.enable(&format!("bl_ext.{repo}.{id}"), enabled);
    }
}

const OURS: &str = "bl_ext.user_default.ropeway";

impl Fake {
    fn set_running(&self, names: &[&str]) {
        *self.running.borrow_mut() = names.iter().map(|n| n.to_string()).collect();
    }

    fn blender_commands(&self, verb: &str) -> Vec<Vec<String>> {
        self.commands.borrow().iter().filter(|c| c.iter().any(|a| a == verb)).cloned().collect()
    }

    /// What Blender prints for `args` in `profile`.
    fn blender(&self, profile: &Profile, args: &[String]) -> String {
        let after = |verb: &str| args.iter().position(|a| a == verb).map(|i| &args[i + 1..]);
        if after("install-file").is_some() {
            let stem = Path::new(args.last().unwrap()).file_stem().unwrap().to_string_lossy().into_owned();
            let (id, version) = stem.split_once('-').unwrap();
            profile.put("user_default", id, version, true);
        } else if let Some([target, ..]) = after("remove") {
            let (repo, id) = target.split_once('.').unwrap();
            let _ = fs::remove_dir_all(profile.extension(repo, id));
            profile.enable(&format!("bl_ext.{repo}.{id}"), false);
        } else if after("--python-expr").is_some() {
            return format!("Blender 5.2.6\n{STATE}{}\n", self.state(profile));
        }
        String::new()
    }

    fn state(&self, profile: &Profile) -> Value {
        let (enabled, folder) = (profile.enabled(), profile.0.join("extensions").join("user_default"));
        let manifest = profile.extension("user_default", EXT_ID).join("blender_manifest.toml");
        let user_data = profile.extension(".user", "user_default").join(EXT_ID);
        json!({
            "enabled": enabled.iter().any(|e| e == OURS),
            "installed": manifest.is_file(),
            "loaded": enabled.iter().any(|e| e == OURS) && !self.ext_blocked.get(),
            "version": fs::read_to_string(manifest).ok(),
            "folder": show(&folder),
            "user_data": if user_data.is_dir() { show(&user_data) } else { String::new() },
        })
    }
}

impl World for Fake {
    fn daz_settings(&self) -> BTreeMap<String, String> {
        self.settings.borrow().clone()
    }

    fn processes(&self) -> BTreeSet<String> {
        let looks = self.looks.get();
        self.looks.set(looks + 1);
        let mut running = self.running.borrow().clone();
        running.retain(|name| self.closed_after.borrow().get(name.as_str()).is_none_or(|n| looks < *n));
        if self.daz_after.get().is_some_and(|n| looks >= n) {
            running.insert("dazstudio.exe".into());
        }
        running
    }

    fn desktop_started(&self) -> Option<SystemTime> {
        self.desktop
    }

    fn run(&self, program: &Path, args: &[String], envs: &[(String, String)], _timeout: Duration) -> io::Result<Ran> {
        self.commands.borrow_mut().push([show(program)].into_iter().chain(args.iter().cloned()).collect());
        if program.file_stem().is_some_and(|name| name == "claude") {
            return self.claude.borrow_mut().as_mut().expect("a test with a claude gives its CLI")(args);
        }
        let ran = |code: i32, stdout: String| Ok(Ran { code: Some(code), stdout, stderr: String::new() });
        if args == ["--version"] {
            return match fs::read_to_string(program).ok().and_then(|t| Some(t.strip_prefix("MZ ")?.to_string())) {
                Some(said) => ran(0, said),
                None => ran(1, "not a program".into()),
            };
        }
        let given = envs.iter().find(|(k, _)| k == "BLENDER_USER_RESOURCES").map(|(_, v)| PathBuf::from(v));
        let profile = given.clone().unwrap_or_else(|| self.real.join("blender-profile"));
        if self.broken.get().is_some_and(|version| profile.ends_with(version)) {
            return ran(1, "it crashed".into());
        }
        if given.is_some() && !profile.is_dir() {
            self.real_prefs_loaded.borrow_mut().push(show(&profile));
        }
        ran(0, self.blender(&Profile(profile), args))
    }

    fn elevate(&self, _args: &[String]) -> Result<Option<u32>, u32> {
        self.elevation.get().expect("a test must never ask for administrator rights")
    }

    fn ask(&self, out: &mut dyn Write, prompt: &str) -> Option<String> {
        let mut answers = self.answers.borrow_mut();
        if answers.is_empty() {
            return None;
        }
        let _ = write!(out, "{prompt}");
        Some(answers.remove(0))
    }

    fn pause(&self, _time: Duration) {}

    fn blender_commands(&self) -> Vec<String> {
        self.registered.borrow().clone()
    }

    fn steam(&self) -> Option<PathBuf> {
        self.steam.borrow().clone()
    }

    fn store_blenders(&self) -> Vec<String> {
        self.store.borrow().clone()
    }

    fn smart_app_control(&self) -> Option<u32> {
        self.sac.get()
    }

    fn code_integrity_blocks(&self) -> Result<Vec<String>, u32> {
        self.ci_events.borrow().clone()
    }
}

/// An Env for the sandbox `home` with nothing else redirected.
pub fn home_env<'w>(world: &'w Fake, home: &Path) -> Env<'w> {
    let args = Args { home: Some(show(home)), program_files: Some(show(&home.join("pf"))), ..Args::default() };
    Env::new(world, BTreeMap::new(), &args)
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

fn copy_tree(from: &Path, to: &Path) {
    for f in files_under(from) {
        write(&to.join(&f), fs::read(from.join(&f)).unwrap());
    }
}

/// Runs `argv`: (exit code, what it printed).
fn run(env: &Env, argv: &[&str]) -> (i32, String) {
    let (args, _) = parse(&argv.iter().map(|s| s.to_string()).collect::<Vec<_>>()).unwrap();
    let mut out = Vec::new();
    let code = crate::run(env, &args, &mut out);
    (code, String::from_utf8(out).unwrap())
}

const INSTALL_IT: [&str; 2] = ["install", "--yes"];
const REMOVE_IT: [&str; 2] = ["uninstall", "--yes"];
const ALL: [&str; 3] = ["content", "plugins", "blender"];
const VERSIONS: [&str; 2] = ["5.2", "5.3"];

/// One test's folder, package and world.
struct Case {
    tmp: Tmp,
    pkg: PathBuf,
    world: Fake,
}

impl Case {
    fn new() -> Case {
        let tmp = Tmp(temp("case"));
        let real = tmp.0.join("real");
        fs::create_dir_all(real.join("My Library")).unwrap();
        write(&real.join("DAZStudio6").join("DAZStudio.exe"), "x");
        fs::create_dir_all(real.join("DAZStudio6").join("plugins")).unwrap();
        let settings = BTreeMap::from([
            ("ContentDir0".to_string(), show(&real.join("My Library"))),
            ("InstallPath-64".to_string(), show(&real.join("DAZStudio6"))),
        ]);
        let world = Fake { real, settings: RefCell::new(settings), ..Fake::default() };
        Case { pkg: make_package(&tmp.0), tmp, world }
    }

    fn root(&self) -> &Path {
        &self.tmp.0
    }

    /// An Env in test mode (--home) that redirects the parts named in `redirect`, with Blender 4.5, 5.2 and 5.3 under
    /// its Program Files. This program is the package's.
    fn env(&self, redirect: &[&str]) -> Env<'_> {
        let folder = |name: &str, part: &str| redirect.contains(&part).then(|| show(&self.root().join(name)));
        let args = Args {
            home: Some(show(&self.root().join("home"))),
            program_files: Some(show(&self.root().join("program-files"))),
            content_dir: folder("content", "content").into_iter().collect(),
            daz_plugins: folder("plugins", "plugins"),
            ..Args::default()
        };
        let vars = folder("blender-profiles", "blender").map(|f| ("BLENDER_USER_RESOURCES".to_string(), f));
        let mut env = Env::new(&self.world, vars.into_iter().collect(), &args);
        env.exe = self.pkg.join(EXE);
        for folder in env.content_dirs.iter().chain(&env.daz_plugins) {
            fs::create_dir_all(folder).unwrap();
        }
        for v in ["4.5", "5.2", "5.3"] {
            let folder = env.program_files.join("Blender Foundation").join(format!("Blender {v}"));
            fs::create_dir_all(folder.join(v)).unwrap();
            write(&folder.join("blender.exe"), "x");
        }
        env
    }

    fn plugins(&self) -> PathBuf {
        self.root().join("plugins")
    }

    fn scripts(&self) -> PathBuf {
        self.root().join("content").join("Scripts").join("Ropeway")
    }

    fn profile(&self, version: &str) -> Profile {
        Profile(self.root().join("blender-profiles").join(version))
    }

    fn assert_real_untouched(&self) {
        let real = &self.world.real;
        assert_eq!(files_under(&real.join("My Library")), Vec::<String>::new());
        assert_eq!(files_under(&real.join("DAZStudio6").join("plugins")), Vec::<String>::new());
        assert!(!real.join("blender-profile").exists());
        // 2026-12-08: Blender 5.2 and 5.3 load the user's real preferences while BLENDER_USER_RESOURCES is missing
        assert!(self.world.real_prefs_loaded.borrow().is_empty());
    }
}

// ---- test mode: a step whose location is not redirected is refused --------------------------------------------------

#[test]
fn a_part_not_redirected_is_refused_in_test_mode() {
    for (part, step) in [("content", "DAZ 脚本"), ("plugins", "DAZ 插件"), ("blender", "Blender 扩展")] {
        let c = Case::new();
        let redirect: Vec<&str> = ALL.into_iter().filter(|p| *p != part).collect();
        let env = c.env(&redirect);
        let (code, out) = run(&env, &INSTALL_IT);
        assert_eq!(code, 1, "{out}");
        assert!(out.contains(&format!("✗ {step}：没有完成。测试模式（--home）下要同时")), "{part}\n{out}");
        assert_eq!(c.world.blender_commands("install-file").is_empty(), part == "blender");
        c.assert_real_untouched();
        // nor removed there, and what it was asked to look at stays unread
        let (code, out) = run(&env, &REMOVE_IT);
        assert!(code == 1 || part == "content", "{part}\n{out}"); // nothing recorded, so no script to remove
        c.assert_real_untouched();
    }
}

#[test]
fn an_uninstall_in_test_mode_leaves_scripts_it_was_not_given() {
    let c = Case::new();
    let full = c.env(&ALL);
    assert_eq!(run(&full, &INSTALL_IT).0, 0);
    let bare = c.env(&["plugins", "blender"]);
    let (code, out) = run(&bare, &REMOVE_IT);
    assert_eq!(code, 1, "{out}");
    assert_eq!(files_under(&c.scripts()).len(), 2);
}

#[test]
fn test_mode_reads_nothing_real() {
    let home = Tmp(temp("guard"));
    let world = System { sandbox: true, ..System::default() };
    let args = Args { home: Some(show(&home.0)), ..Args::default() };
    let real = BTreeMap::from(["APPDATA", "LOCALAPPDATA"].map(|k| (k.to_string(), "C:\\real".to_string())));
    let env = Env::new(&world, real, &args);
    assert!(env.claude_redirected().is_err() && env.blender_redirected().is_err());
    assert!(daz::plugins(&env).is_err() && daz::content_dir(&env).is_err());
    assert_eq!(daz::content_dirs(&env), Vec::<PathBuf>::new());
    assert_eq!((world.smart_app_control(), world.desktop_started()), (None, None));
    assert_eq!((world.daz_settings().len(), world.code_integrity_blocks()), (0, Ok(Vec::new())));
    assert_eq!((world.blender_commands().len(), world.steam(), world.store_blenders().len()), (0, None, 0));
    for folder in [env.local(), env.roaming(), env.temp(), env.data(), env.mailbox_root()] {
        assert!(folder.starts_with(&home.0), "{}", folder.display());
    }
}

// ---- a running program skips its steps ------------------------------------------------------------------------------

#[test]
fn daz_running_skips_the_daz_steps() {
    let c = Case::new();
    c.world.set_running(&["dazstudio.exe"]);
    let env = c.env(&ALL);
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("– DAZ 脚本：跳过") && out.contains("– DAZ 插件：跳过"), "{out}");
    assert!(out.contains("✓ Blender 扩展") && out.contains("有 2 步跳过"), "{out}");
    assert!(!c.scripts().exists());
    assert_eq!(files_under(&c.plugins()), Vec::<String>::new());
    // and nothing of an install is removed under it
    c.world.set_running(&[]);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    c.world.set_running(&["dazstudio.exe"]);
    let (code, out) = run(&env, &REMOVE_IT);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.scripts()).len(), 2);
    assert_eq!(files_under(&c.plugins()), [DLL]);
    // so the record and the server stay too, for the next try
    assert!(env.record_path().is_file() && env.installed_exe().is_file(), "{out}");
}

#[test]
fn blender_running_skips_the_blender_step() {
    let c = Case::new();
    c.world.set_running(&["blender.exe"]);
    let env = c.env(&ALL);
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("– Blender 扩展：跳过"), "{out}");
    assert!(c.world.blender_commands("install-file").is_empty());
    assert_eq!(files_under(&c.scripts()).len(), 2);
    c.world.set_running(&[]);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    c.world.set_running(&["blender.exe"]);
    run(&env, &REMOVE_IT);
    assert!(c.world.blender_commands("remove").is_empty());
}

/// Ferry plan item 22 acceptance 3: a sibling project's isolated Daz Studio started while the UAC prompt was up and
/// loaded the plugin, so its DLL could be neither replaced nor removed, by the administrator either. Then the step is
/// left for later (close Daz Studio, run again), not reported as a failure with no reason; when no Daz Studio is open,
/// the failure stays a failure.
#[test]
fn daz_started_during_the_plugin_step_skips_it() {
    const PLUGIN_ONLY: &str = "server,scripts,blender";
    for daz in [Some(1), None] {
        let c = Case::new();
        let env = c.env(&ALL);
        assert_eq!(run(&env, &INSTALL_IT).0, 0);
        let dll = c.plugins().join(DLL);
        let held = Held::new(&dll);
        let before = fs::read(&dll).unwrap();
        c.world.looks.set(0);
        c.world.daz_after.set(daz);
        c.world.elevation.set(Some(Ok(Some(5))));
        let (code, out) = run(&env, &["uninstall", "--yes", "--skip", PLUGIN_ONLY]);
        drop(held);
        assert_eq!((fs::read(&dll).unwrap(), files_under(&c.plugins())), (before, vec![DLL.to_string()]));
        if daz.is_some() {
            assert_eq!(code, 0, "{out}");
            assert!(out.contains("– DAZ 插件：跳过"), "{out}");
            assert!(env.read_record().contains_key("plugin"));
        } else {
            assert_eq!(code, 1, "{out}");
            assert!(out.contains("✗ DAZ 插件"), "{out}");
        }

        // read-only too: writing it is then refused as "access denied" (on Windows, else "in use"), so the copy is
        // tried as administrator, as in Program Files
        for readonly in [false, true] {
            write(&dll, "MZ old");
            let held = Held::new(&dll);
            if readonly {
                set_readonly(&dll, true); // never false here: off Windows that would let go of what Held holds
            }
            let before = fs::read(&dll).unwrap();
            c.world.looks.set(0);
            let (code, out) = run(&env, &["install", "--yes", "--skip", PLUGIN_ONLY]);
            drop(held);
            set_readonly(&dll, false);
            assert_eq!((fs::read(&dll).unwrap(), files_under(&c.plugins())), (before, vec![DLL.to_string()]));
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

/// The real install of 2026-12-09 said "UAC 被拒绝" for any failure to elevate: a no, Windows' refusal to ask and an
/// error of the administrator's process are told apart.
#[test]
fn elevation_failures_say_which() {
    for (answer, words) in [
        (Ok(None), "UAC 被拒绝"),
        (Err(5), "Windows 错误 5"),
        (Ok(Some(5)), "os error 5"),
        (Ok(Some(0)), "没有删掉"), // it says it is done, but the file is there
    ] {
        let c = Case::new();
        let env = c.env(&ALL);
        let dll = c.plugins().join(DLL);
        write(&dll, "MZ");
        let held = Held::new(&dll);
        c.world.elevation.set(Some(answer));
        let (code, out) = run(&env, &["uninstall", "--yes", "--skip", "server,scripts,blender"]);
        drop(held);
        assert!(code == 1 && dll.is_file(), "{out}");
        let line = out.lines().find(|l| l.starts_with("✗ DAZ 插件：没有完成。")).unwrap_or_else(|| panic!("{out}"));
        assert!(line.contains(words), "{line}");
    }
}

// ---- install and uninstall ------------------------------------------------------------------------------------------

#[test]
fn install_puts_each_part_in_place() {
    let c = Case::new();
    let env = c.env(&ALL);
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&env.data()).len(), 1 + files_under(&c.pkg).len()); // install.json and the kept package
    assert_eq!(files_under(&env.server_dir()), files_under(&c.pkg));
    assert_eq!(fs::read(env.installed_exe()).unwrap(), fs::read(&env.exe).unwrap());
    assert_eq!(files_under(&c.scripts()), ["Send to Blender.dsa", "dbb_export.js"]);
    assert_eq!(files_under(&c.plugins()), [DLL]);
    let folders: Vec<String> = c
        .world
        .blender_commands("install-file")
        .iter()
        .map(|cmd| Path::new(&cmd[0]).parent().unwrap().file_name().unwrap().to_string_lossy().into_owned())
        .collect();
    assert_eq!(folders, ["Blender 5.2", "Blender 5.3"]);
    for v in VERSIONS {
        assert_eq!(c.profile(v).enabled(), [OURS]);
    }
    let record = env.read_record();
    assert_eq!(record["version"], VERSION);
    assert_eq!(record["exe"], show(&env.installed_exe()));
    let files: Vec<&String> = record["scripts"]["files"].as_object().unwrap().keys().collect();
    assert_eq!(files, ["Send to Blender.dsa", "dbb_export.js"]);
    assert_eq!(
        (record["plugin"].as_str().unwrap(), record["blenders"].as_array().unwrap().len()),
        (show(&c.plugins().join(DLL)).as_str(), 2)
    );
    assert!(out.contains("安装完成。"), "{out}");
    c.assert_real_untouched();
    // again: nothing is copied that is there, nothing is asked of an administrator
    let (code, out) = run(&env, &INSTALL_IT);
    assert!(code == 0 && out.contains("已是这个版本"), "{out}");
}

#[test]
fn uninstall_leaves_other_files_and_extensions() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    write(&c.scripts().join("my own script.dsa"), "// the user's");
    write(&c.scripts().join("dbb_export.js"), "// edited by the user");
    let neighbour = c.root().join("content").join("Scripts").join("Other").join("tool.dsa");
    write(&neighbour, "x");
    c.profile("5.3").put("user_default", "other_ext", "1.0.0", true);
    // the extension's own user data goes with it
    let user_data = c.profile("5.2").extension(".user", "user_default").join(EXT_ID).join("settings.json");
    write(&user_data, "x");
    let (code, out) = run(&env, &REMOVE_IT);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.scripts()), ["dbb_export.js", "my own script.dsa"]);
    assert!(out.contains("dbb_export.js（装好后被改过，留着）"), "{out}");
    assert!(neighbour.is_file());
    assert_eq!(c.profile("5.3").enabled(), ["bl_ext.user_default.other_ext"]);
    assert_eq!(files_under(&c.plugins()), Vec::<String>::new());
    for v in VERSIONS {
        assert!(!c.profile(v).extension("user_default", EXT_ID).exists());
    }
    assert!(!user_data.parent().unwrap().exists());
    let removed: Vec<String> =
        c.world.blender_commands("remove").iter().map(|cmd| cmd.last().unwrap().clone()).collect();
    assert_eq!(removed, ["user_default.ropeway", "user_default.ropeway"]);
    assert!(!env.data().exists(), "{out}");
}

#[test]
fn uninstall_removes_the_scripts_folder_it_emptied() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    write(&scripts_in(&c.pkg).join("dbb_export.js"), "// export 2\n"); // an update in between
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert_eq!(fs::read(c.scripts().join("dbb_export.js")).unwrap(), b"// export 2\n");
    assert_eq!(run(&env, &REMOVE_IT).0, 0);
    assert!(!c.scripts().exists() && c.scripts().parent().unwrap().is_dir());
}

#[test]
fn uninstall_refuses_a_record_outside_the_content_dir() {
    let c = Case::new();
    let env = c.env(&ALL);
    let elsewhere = c.root().join("elsewhere").join("Scripts").join("Ropeway");
    let file = elsewhere.join("Send to Blender.dsa");
    write(&file, "// send\n");
    let digest = sha256::file(&file).unwrap();
    let record = json!({"scripts": {"folder": show(&elsewhere), "files": {"Send to Blender.dsa": digest}}});
    env.write_record(record.as_object().unwrap()).unwrap();
    let (code, out) = run(&env, &["uninstall", "--yes", "--skip", "plugin,blender"]);
    assert_eq!(code, 1, "{out}");
    assert!(file.is_file());
}

/// While something listens on the mailbox, the folder it is in stays.
#[test]
fn uninstall_leaves_a_mailbox_in_use() {
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    let presence = env.data().join("mailbox").join("presence").join("blender-77.json");
    write_presence(&presence, 0.0);
    let (code, out) = run(&env, &REMOVE_IT);
    assert!(code == 0 && out.contains("– 本机文件：跳过。Blender（进程 77）还在用"), "{out}");
    assert!(presence.is_file());
    // one that stopped updating it more than 20 s ago is gone
    write_presence(&presence, 21.0);
    let (code, out) = run(&env, &REMOVE_IT);
    assert!(code == 0 && !env.data().exists(), "{out}");
}

/// A presence file last updated `age` seconds ago.
fn write_presence(path: &Path, age: f64) {
    let at = (mailbox::now() - age) as i64;
    let (y, m, d) = mailbox::civil(at.div_euclid(86_400));
    let s = at.rem_euclid(86_400);
    let updated = format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z", s / 3600, s / 60 % 60, s % 60);
    write(path, json!({"updated": updated}).to_string());
}

#[test]
fn skip_leaves_parts_out() {
    let c = Case::new();
    let env = c.env(&ALL);
    let (code, out) = run(&env, &["install", "--yes", "--skip", "plugin,blender"]);
    assert_eq!(code, 0, "{out}");
    assert_eq!(files_under(&c.plugins()), Vec::<String>::new());
    assert!(c.world.blender_commands("install-file").is_empty() && c.scripts().is_dir());
    // without the server nothing is registered, and the record says that it is not there
    let c = Case::new();
    let env = c.env(&ALL);
    let codex = env.home.join(".codex").join("config.toml");
    write(&codex, "model = \"gpt-6\"\n");
    let (code, out) = run(&env, &["install", "--yes", "--skip", "server"]);
    assert!(code == 0 && !out.contains("登记") && !out.contains("AI"), "{out}");
    assert_eq!(fs::read_to_string(&codex).unwrap(), "model = \"gpt-6\"\n");
    assert!(!env.read_record().contains_key("exe"));
    assert_eq!(files_under(&env.server_dir()), files_under(&c.pkg)); // the program too: to install from later
    assert_eq!(files_under(&c.plugins()), [DLL]);
}

// ---- installing from the installed program (root plan item 124) -----------------------------------------------------

/// The unzipped package is gone and there is a new Blender version: the installed program brings what it needs.
#[test]
fn the_installed_program_installs_without_the_package() {
    for skip in ["", "server,clients"] {
        let c = Case::new();
        let mut env = c.env(&ALL);
        let mut argv = INSTALL_IT.to_vec();
        if !skip.is_empty() {
            argv.extend(["--skip", skip]);
        }
        let (code, out) = run(&env, &argv);
        assert!(code == 0 && out.contains("✓ 安装文件") && out.contains(&show(&env.installed_exe())), "{out}");
        let kept = files_under(&env.server_dir());
        fs::remove_dir_all(&c.pkg).unwrap();
        fs::remove_dir_all(&c.profile("5.3").0).unwrap(); // a Blender that was not there
        fs::remove_file(c.scripts().join("dbb_export.js")).unwrap();
        env.exe = env.installed_exe();
        let (code, out) = run(&env, &argv);
        assert_eq!(code, 0, "{out}");
        assert_eq!(c.profile("5.3").enabled(), [OURS], "{out}");
        assert!(c.scripts().join("dbb_export.js").is_file(), "{out}");
        assert_eq!(files_under(&env.server_dir()), kept, "{out}");
        assert_eq!(run(&env, &REMOVE_IT).0, 0);
        assert!(!env.data().exists());
    }
}

/// What is kept is of the release installed last: the files of the one before go. A program started without its package
/// brings none, so those that are here stay (root plan item 135).
#[test]
fn the_kept_files_are_the_installed_releases() {
    let c = Case::new();
    let mut env = c.env(&ALL);
    let old = c.pkg.join("blender").join(format!("{EXT_ID}-0.0.9.zip"));
    write(&old, "PK old");
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert!(env.server_dir().join("blender").join(old.file_name().unwrap()).is_file());
    fs::remove_file(&old).unwrap();
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert_eq!(files_under(&env.server_dir()), files_under(&c.pkg));
    env.exe = c.root().join("alone").join(EXE);
    write(&env.exe, "MZ ropeway 9.9.9");
    assert_eq!(run(&env, &["install", "--yes", "--skip", "scripts,plugin,blender"]).0, 0);
    assert_eq!(files_under(&env.server_dir()), files_under(&c.pkg));
    assert_eq!(fs::read_to_string(env.installed_exe()).unwrap(), "MZ ropeway 9.9.9");
}

/// A copy that fails takes nothing away (root plan item 135).
#[test]
fn a_failed_copy_leaves_what_was_installed() {
    let c = Case::new();
    let mut env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    let installed = files_under(&env.data());
    env.exe = c.root().join("taken away").join(EXE);
    let (code, out) = run(&env, &["install", "--yes", "--skip", "scripts,plugin,blender"]);
    assert!(code == 1 && out.contains("✗ AI 服务器：没有完成。"), "{out}");
    assert_eq!(files_under(&env.data()), installed);
    assert_eq!(fs::read(env.installed_exe()).unwrap(), fs::read(c.pkg.join(EXE)).unwrap());
}

#[cfg(windows)]
#[test]
fn a_file_another_program_reads_is_no_hindrance_or_is_named() {
    use std::os::windows::fs::OpenOptionsExt;
    const READ_AND_DELETE: u32 = 1 | 4; // what the others may do meanwhile: not write it
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    write(&c.pkg.join("daz").join(DLL), "MZ newer");
    let dll = c.plugins().join(DLL);
    let read = fs::File::options().read(true).share_mode(READ_AND_DELETE).open(&dll).unwrap();
    let (code, out) = run(&env, &["install", "--yes", "--skip", "scripts,blender"]);
    assert_eq!((code, fs::read_to_string(&dll).unwrap().as_str()), (0, "MZ newer"), "{out}");
    drop(read);
    assert_eq!(files_under(&c.plugins()), [DLL]);
    // a file of the package that cannot be read: the folder kept from the last install stays whole
    let kept = files_under(&env.server_dir());
    let zip = c.pkg.join("blender").join(format!("{EXT_ID}-{VERSION}.zip"));
    let held = fs::File::options().read(true).share_mode(0).open(&zip).unwrap();
    let (code, out) = run(&env, &INSTALL_IT);
    assert!(code == 1 && out.contains("✗ 安装文件：没有完成。") && out.contains("（安装文件），原因见上面的 ✗"), "{out}");
    assert_eq!(files_under(&env.server_dir()), kept);
    drop(held);
}

/// One Blender that does not start keeps neither the others nor the other parts from being done (root plan item 135).
#[test]
fn a_blender_that_does_not_start_does_not_keep_the_others_back() {
    let c = Case::new();
    let env = c.env(&ALL);
    c.world.broken.set(Some("5.2"));
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!((code, c.profile("5.3").enabled()), (1, vec![OURS.to_string()]), "{out}");
    let at = out.find("✗ Blender 扩展：没有全部完成\n    没有完成：").unwrap_or_else(|| panic!("{out}"));
    assert!(out[at..].contains("Blender 5.2") && out[at..].contains("\n    完成了：Blender 5.3：已安装并启用"), "{out}");
    assert!(out.ends_with("安装有 1 步没有完成（Blender 扩展），原因见上面的 ✗；处理后再运行一次。\n"), "{out}");
    c.world.broken.set(None);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    // the record keeps the one it is still in, so that the next uninstall looks for it
    c.world.broken.set(Some("5.2"));
    let (code, out) = run(&env, &REMOVE_IT);
    assert_eq!((code, c.profile("5.3").enabled()), (1, vec![]), "{out}");
    let blender = env.program_files.join("Blender Foundation").join("Blender 5.2").join("blender.exe");
    assert_eq!(env.read_record()["blenders"], json!([show(&blender)]));
    c.world.broken.set(None);
    assert_eq!(run(&env, &REMOVE_IT).0, 0);
    assert!(c.profile("5.2").enabled().is_empty() && !env.data().exists());
}

/// A client that cannot be found any more has our servers in its configuration still (root plan item 135).
#[test]
fn an_uninstall_names_the_clients_it_cannot_find() {
    let c = Case::new();
    let env = c.env(&ALL);
    let (codex, cursor) = (env.home.join(".codex"), env.home.join(".cursor"));
    fs::create_dir_all(&codex).unwrap();
    fs::create_dir_all(&cursor).unwrap();
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert_eq!(env.read_record()["clients"], json!(["codex", "cursor"]));
    c.world.broken.set(Some("5.2")); // so that the record stays for another try
    fs::rename(&codex, env.home.join("codex elsewhere")).unwrap();
    let (code, out) = run(&env, &REMOVE_IT);
    let missing = "! Codex：以前登记过，现在找不到它，那里的登记没有动。还在用它的话，手动把它配置里的 daz 和 blender 删掉\n";
    assert!(code == 1 && out.contains(missing) && out.contains("✓ 从 Cursor"), "{out}");
    // done with Cursor: that it is gone too is nothing to say
    fs::remove_dir_all(&cursor).unwrap();
    c.world.broken.set(None);
    let (code, out) = run(&env, &["uninstall", "--yes", "--skip", "clients"]);
    assert!(code == 0 && !out.contains("以前登记过"), "{out}");
    let (code, out) = run(&env, &REMOVE_IT);
    assert!(code == 0 && out.contains(missing) && !out.contains("Cursor"), "{out}");
    assert!(!env.data().exists());
}

/// `uninstall --blender` is about the ones it names, and one that is not there now is named, not forgotten (root plan
/// item 146).
#[test]
fn an_uninstall_remembers_the_blenders_it_leaves() {
    let c = Case::new();
    let env = c.env(&ALL);
    let [first, second] = VERSIONS
        .map(|v| show(&env.program_files.join("Blender Foundation").join(format!("Blender {v}")).join("blender.exe")));
    let (here, elsewhere) = (c.root().join("portable"), c.root().join("moved"));
    let portable = show(&blender_in(&here, "5.4"));
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert_eq!(run(&env, &["install", "--yes", "--blender", &portable]).0, 0);
    assert_eq!(env.read_record()["blenders"], json!([portable, first, second]));
    let only = |exe: &str| run(&env, &["uninstall", "--yes", "--skip", "server,scripts,plugin", "--blender", exe]);
    let (code, out) = only(&first);
    assert_eq!((code, c.profile("5.2").enabled()), (0, vec![]), "{out}");
    assert_eq!((c.profile("5.3").enabled(), c.profile("5.4").enabled()), (vec![OURS.into()], vec![OURS.into()]));
    assert_eq!(env.read_record()["blenders"], json!([portable, second]));
    assert!(!out.contains("以前装过扩展"), "{out}");
    // the portable one is not there: named by an uninstall of it, and by one of everything
    fs::rename(&here, &elsewhere).unwrap();
    let missing = format!(
        "! Blender（{portable}）：以前装过扩展，现在找不到它，没有处理。还在用它的话，在它的 编辑 > 偏好设置 > 获取扩展 里卸载 \
         Ropeway\n"
    );
    let (code, out) = only(&portable);
    assert!(code == 0 && out.contains(&missing), "{out}");
    c.world.broken.set(Some("5.3")); // so that the record stays for another try
    let (code, out) = run(&env, &REMOVE_IT);
    assert!(code == 1 && out.contains(&missing), "{out}");
    assert_eq!(env.read_record()["blenders"], json!([portable, second]));
    // there again: the record leads to it
    fs::rename(&elsewhere, &here).unwrap();
    c.world.broken.set(None);
    let (code, out) = run(&env, &REMOVE_IT);
    assert!(code == 0 && !out.contains("以前装过扩展"), "{out}");
    assert!(c.profile("5.3").enabled().is_empty() && c.profile("5.4").enabled().is_empty() && !env.data().exists());
}

// ---- the clients' configurations (root plan item 146) ---------------------------------------------------------------

const REGISTER: [&str; 4] = ["install", "--yes", "--skip", "scripts,plugin,blender"];
const UNREGISTER: [&str; 4] = ["uninstall", "--yes", "--skip", "scripts,plugin,blender"];

/// The configurations the installer writes itself: Codex's, Claude desktop's, Cursor's and dsh's.
fn configurations(env: &Env) -> [PathBuf; 4] {
    let desktop = env.home.join("AppData").join("Roaming").join("Claude");
    [
        env.home.join(".codex").join("config.toml"),
        desktop.join("claude_desktop_config.json"),
        env.home.join(".cursor").join("mcp.json"),
        env.home.join(".dsh").join("profiles").join("web").join("cordis.patch.yml"),
    ]
}

#[test]
fn another_programs_entry_is_saved_on_a_day_with_a_backup_too() {
    let c = Case::new();
    let env = c.env(&ALL);
    let files = configurations(&env);
    let put = |texts: [&str; 4]| files.iter().zip(texts).for_each(|(path, text)| write(path, text));
    let saved = |path: &Path, n: &str| PathBuf::from(format!("{}.bak-{}-ropeway{n}", show(path), env.today));
    let name = |path: &Path| path.file_name().unwrap().to_string_lossy().into_owned();
    let before = ["model = \"gpt-6\"\n", "{\"theme\": \"dark\"}", "{}\n", "[]\n"];
    put(before);
    let (code, out) = run(&env, &REGISTER);
    assert!(code == 0 && !out.contains("替换了原来的"), "{out}");
    let servers = r#"{"mcpServers": {"blender": {"command": "uvx", "args": ["blender-mcp"], "env": {"KEY": "sk-1"}}}}"#;
    let theirs = [
        "[mcp_servers.blender]\ncommand = \"uvx\"\nargs = [\"blender-mcp\"]\nenv = { KEY = \"sk-1\" }\n",
        servers,
        servers,
        "- insert:\n    - id: blender-mcp\n      config:\n        serverName: blender\n        command: uvx\n        \
         env:\n          KEY: sk-1\n",
    ];
    for _ in 0..2 {
        put(theirs); // the second time there is a copy of it already
        let (code, out) = run(&env, &REGISTER);
        assert_eq!(code, 0, "{out}");
        for (i, path) in files.iter().enumerate() {
            let copy = saved(path, "-2");
            let said = format!("    {}（替换了原来的 blender，原来的登记存在 {}）\n", show(path), name(&copy));
            assert!(out.contains(&said), "{said}{out}");
            assert_eq!(fs::read_to_string(&copy).unwrap(), theirs[i]);
            assert_eq!(fs::read_to_string(saved(path, "")).unwrap(), before[i]);
            assert!(!fs::read_to_string(path).unwrap().contains("sk-1") && !saved(path, "-3").exists());
        }
    }
    // an older one of ours is no loss: the day's first backup is enough
    let (dsh, exe) = (&files[3], show(&env.installed_exe()));
    let older = fs::read_to_string(dsh).unwrap().replace(&exe, r"D:\old\ropeway.exe");
    assert!(!older.contains(&exe));
    write(dsh, &older);
    let (_, out) = run(&env, &REGISTER);
    assert!(out.contains(&format!("    {}，备份 {}\n", show(dsh), name(&saved(dsh, "")))), "{out}");
    assert!(fs::read_to_string(dsh).unwrap().contains(&exe) && !saved(dsh, "-3").exists());
}

/// The clients lay their files out in ways of their own.
#[test]
fn a_registration_that_is_there_leaves_the_file_alone() {
    let mut c = Case::new();
    c.world.desktop = Some(SystemTime::now());
    let env = c.env(&ALL);
    let files = configurations(&env);
    files.iter().zip(["", "", "", "[]\n"]).for_each(|(path, text)| write(path, text));
    let (code, out) = run(&env, &REGISTER);
    assert!(code == 0 && out.contains("Claude 桌面版开着"), "{out}");
    let long_ago = SystemTime::UNIX_EPOCH + Duration::from_secs(1_000_000_000);
    let laid_out = |path: &PathBuf| {
        let text = fs::read_to_string(path).unwrap();
        let new = if path.extension().is_some_and(|e| e == "json") {
            serde_json::from_str::<Value>(&text).unwrap().to_string() // in one line, without a newline at its end
        } else {
            text.replace(r#"["serve", "--app", "daz"]"#, r#"[ "serve", "--app", "daz" ]"#)
                .replace("['serve', '--app', 'daz']", "[ 'serve', '--app', 'daz' ]")
        };
        assert_ne!(new, text);
        write(path, &new);
        fs::File::options().write(true).open(path).unwrap().set_modified(long_ago).unwrap();
        new
    };
    let texts = files.each_ref().map(laid_out);
    let there = files_under(&env.home);
    let (code, out) = run(&env, &REGISTER);
    assert_eq!(code, 0, "{out}");
    for (path, text) in files.iter().zip(texts) {
        assert_eq!(fs::read_to_string(path).unwrap(), text);
        assert_eq!(fs::metadata(path).unwrap().modified().unwrap(), long_ago, "{}", show(path));
        assert!(out.contains(&format!("    {}（登记没有变，没有动它）\n", show(path))), "{out}");
    }
    assert_eq!(files_under(&env.home), there); // no backup
    assert!(!out.contains("备份") && !out.contains("Claude 桌面版开着"), "{out}");
}

/// An update leaves the registration as it is, but an open desktop app goes on with the program it has started.
#[test]
fn an_open_desktop_app_is_told_of_a_new_program() {
    let mut c = Case::new();
    let started = SystemTime::now() - Duration::from_secs(3600);
    c.world.desktop = Some(started);
    let env = c.env(&ALL);
    let desktop = &configurations(&env)[1];
    write(desktop, "");
    let registers = || {
        let (code, out) = run(&env, &REGISTER);
        assert_eq!(code, 0, "{out}");
        let opened_before = |note: &String| note.contains("改动之前打开的");
        let notes = clients::Client::Desktop.registered(&env).unwrap().1;
        (out.contains("登记没有变"), out.contains("Claude 桌面版开着：完全退出"), notes.iter().any(opened_before))
    };
    assert_eq!(registers(), (false, true, true));
    // the app was started again since then, so nothing is left to say
    let mut record = env.read_record();
    let time = started.duration_since(SystemTime::UNIX_EPOCH).unwrap().as_secs();
    assert!(record.insert("desktop_registered".into(), json!(time - 60)).is_some());
    env.write_record(&record).unwrap();
    assert_eq!(registers(), (true, false, false));
    write(&env.exe, "MZ ropeway 9.9.9");
    assert_eq!(registers(), (true, true, true));
    assert_eq!(registers(), (true, false, true)); // `status` says it until the app is opened again
}

#[test]
fn a_json_configuration_ends_as_it_did() {
    let c = Case::new();
    let env = c.env(&ALL);
    let [_, desktop, cursor, _] = configurations(&env);
    for end in ["", "\n"] {
        for path in [&desktop, &cursor] {
            write(path, format!("{{\"mcpServers\": {{\"other\": {{\"command\": \"x\"}}}}}}{end}"));
        }
        for argv in [&REGISTER, &UNREGISTER] {
            let (code, out) = run(&env, argv);
            assert_eq!(code, 0, "{out}");
            for path in [&desktop, &cursor] {
                let text = fs::read_to_string(path).unwrap();
                assert!(text.contains("\"other\"") && text.ends_with(&format!("\n}}{end}")), "{end:?}: {text:?}");
            }
        }
    }
}

/// dsh's patch list with our servers in `exe`, their arguments as given: the Daz one switched off by dsh, with an item
/// further down, and the Blender one by hand, in its own row. dsh goes through the list from top to bottom.
fn dsh_patch(exe: &str, daz: &str, blender: &str) -> String {
    format!(
        r"# my plugins
- id: ui-skin
  name: dsh-claude-style
- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        transport: stdio
        command: '{exe}'
        args:{daz}
        toolLoading: on-demand
        toolCallTimeoutMs: 120000
        env:
          MINE: '1'
- insert:
    - id: mcp-blender
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: blender
        transport: stdio
        command: '{exe}'
        args:{blender}
        toolLoading: on-demand
        toolCallTimeoutMs: 120000
      disabled: true
    - id: mcp-notes
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: notes
        command: notes-mcp
- id: mcp-daz
  disabled: true
- id: mcp-notes
  disabled: true
"
    )
}

#[test]
fn a_server_switched_off_in_dsh_stays_off() {
    let c = Case::new();
    let env = c.env(&ALL);
    let [.., dsh] = configurations(&env);
    let exe = show(&env.installed_exe());
    // as dsh prints them when it writes the file anew
    let daz = r"
          [
            'serve',
            '--app',
            'daz',
            '--mailbox',
            'D:\my mail'
          ]";
    let as_dsh_does = |exe: &str| dsh_patch(exe, daz, " [ 'serve', '--app', 'blender' ]");
    // the same registrations: not a byte changes
    write(&dsh, as_dsh_does(&exe));
    let (code, out) = run(&env, &REGISTER);
    assert_eq!(code, 0, "{out}");
    assert_eq!(fs::read_to_string(&dsh).unwrap(), as_dsh_does(&exe));
    // an older server's: each row changes where it stands, and what switches it off stays, there and below it
    write(&dsh, as_dsh_does(r"D:\Ropeway 0.4\ropeway.exe"));
    let (code, out) = run(&env, &REGISTER);
    assert_eq!(code, 0, "{out}");
    let daz = r" ['serve', '--app', 'daz', '--mailbox', 'D:\my mail']";
    let updated = dsh_patch(&exe, daz, " ['serve', '--app', 'blender']");
    assert_eq!(fs::read_to_string(&dsh).unwrap(), updated);
    // uninstalled: what switches ours off goes with it, somebody else's switch does not
    let (code, out) = run(&env, &UNREGISTER);
    assert_eq!(code, 0, "{out}");
    let left = "# my plugins
- id: ui-skin
  name: dsh-claude-style
- insert:
    - id: mcp-notes
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: notes
        command: notes-mcp
- id: mcp-notes
  disabled: true
";
    assert_eq!(fs::read_to_string(&dsh).unwrap(), left);
}

// ---- upgrades -------------------------------------------------------------------------------------------------------

#[test]
fn an_upgrade_removes_what_only_the_older_release_had() {
    let c = Case::new();
    let env = c.env(&ALL);
    write(&scripts_in(&c.pkg).join("dbb_old.js"), "// old\n");
    write(&scripts_in(&c.pkg).join("dbb_edited.js"), "// old too\n");
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    write(&c.scripts().join("dbb_edited.js"), "// edited by the user");
    fs::remove_file(scripts_in(&c.pkg).join("dbb_old.js")).unwrap();
    fs::remove_file(scripts_in(&c.pkg).join("dbb_edited.js")).unwrap();
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("删除上一版独有的 1 个文件"), "{out}");
    assert!(out.contains("dbb_edited.js（装好后被改过，留着）"), "{out}");
    assert_eq!(files_under(&c.scripts()), ["Send to Blender.dsa", "dbb_edited.js", "dbb_export.js"]);
    let record = env.read_record();
    let files: Vec<&String> = record["scripts"]["files"].as_object().unwrap().keys().collect();
    assert_eq!(files, ["Send to Blender.dsa", "dbb_export.js"]);
    assert_eq!(run(&env, &REMOVE_IT).0, 0);
    assert_eq!(files_under(&c.scripts()), ["dbb_edited.js"]);
}

#[test]
fn an_upgrade_keeps_a_file_the_new_release_names_in_other_letters() {
    // on Windows DBB_EXPORT.JS and dbb_export.js are one file: the new release's must stay
    let c = Case::new();
    let env = c.env(&ALL);
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    let mut record = env.read_record();
    let digest = sha256::file(&c.scripts().join("dbb_export.js")).unwrap();
    record["scripts"]["files"] = json!({"DBB_EXPORT.JS": digest});
    env.write_record(&record).unwrap();
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(c.scripts().join("dbb_export.js").is_file(), "{out}");
}

#[test]
fn an_install_elsewhere_is_kept_for_the_uninstall() {
    let c = Case::new();
    let env = c.env(&ALL);
    let old = c.root().join("content").join("Old Library").join("Scripts").join("Ropeway");
    write(&old.join("Send to Blender.dsa"), "// send\n");
    let digest = sha256::file(&old.join("Send to Blender.dsa")).unwrap();
    let record = json!({"scripts": {"folder": show(&old), "files": {"Send to Blender.dsa": digest}}});
    env.write_record(record.as_object().unwrap()).unwrap();
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    assert_eq!(env.read_record()["old_scripts"][0]["folder"], show(&old));
    assert!(old.join("Send to Blender.dsa").is_file(), "an install elsewhere stays until the uninstall");
    assert_eq!(run(&env, &REMOVE_IT).0, 0);
    assert!(!old.exists() && !c.scripts().exists());
}

/// The server in use by a client that is open is moved aside, and removed by a later install.
#[cfg(windows)]
#[test]
fn a_server_in_use_is_moved_aside() {
    let c = Case::new();
    let env = c.env(&ALL);
    let argv = ["install", "--yes", "--skip", "scripts,plugin,blender"];
    assert_eq!(run(&env, &argv).0, 0);
    let held = Held::new(&env.installed_exe());
    let (code, out) = run(&env, &argv);
    assert!(code == 0 && out.contains("还有 AI 客户端在用，改名为 ropeway-old-"), "{out}");
    assert_eq!(fs::read(env.installed_exe()).unwrap(), fs::read(&env.exe).unwrap());
    assert_eq!(files_under(&env.server_dir()).len(), files_under(&c.pkg).len() + 1);
    drop(held);
    assert_eq!(run(&env, &argv).0, 0);
    assert_eq!(files_under(&env.server_dir()), files_under(&c.pkg));
}

// ---- an extension that does not load, a Daz Studio that is gone -----------------------------------------------------

#[test]
fn an_extension_that_does_not_load_is_a_failure() {
    let c = Case::new();
    let env = c.env(&ALL);
    c.world.ext_blocked.set(true);
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("Blender 5.2 的扩展已安装并启用，但载入失败"), "{out}");
}

/// Daz Studio went before Ropeway did, or was never here: the uninstall is done all the same, our own files included.
#[test]
fn an_uninstall_without_daz_studio_is_done() {
    let c = Case::new();
    let gone = c.root().join("gone").join("plugins");
    let without_daz = || Env { daz_plugins: Some(gone.clone()), ..c.env(&ALL) };
    let done = |env: &Env| {
        let (code, out) = run(env, &REMOVE_IT);
        assert!(code == 0 && out.contains("✓ DAZ 插件") && out.contains("没有找到 DAZ Studio 6（"), "{out}");
        assert!(out.contains("✓ 本机文件") && !out.contains("跳过") && !env.data().exists(), "{out}");
    };
    // never here: the install says so, and there is no plugin in its record
    let (code, out) = run(&without_daz(), &INSTALL_IT);
    assert!(code == 0 && out.contains("– DAZ 插件：跳过。没有找到 DAZ Studio 6（"), "{out}");
    done(&without_daz());
    // gone since, and our plugin with it
    assert_eq!(run(&c.env(&ALL), &INSTALL_IT).0, 0);
    fs::remove_file(c.plugins().join(DLL)).unwrap();
    done(&without_daz());
    // not found, but the plugin recorded is still there: that step waits, and the record with it
    assert_eq!(run(&c.env(&ALL), &INSTALL_IT).0, 0);
    let (code, out) = run(&without_daz(), &REMOVE_IT);
    assert!(code == 0 && out.contains("– DAZ 插件：跳过。没有找到 DAZ Studio 6（"), "{out}");
    let env = c.env(&ALL);
    assert_eq!(env.read_record()["plugin"], show(&c.plugins().join(DLL)));
    assert!(run(&env, &REMOVE_IT).0 == 0 && files_under(&c.plugins()).is_empty() && !env.data().exists());
    c.assert_real_untouched();
}

/// The same for a Daz Studio found as the user's is, in its own settings.
#[test]
fn the_plugin_of_a_daz_studio_that_is_gone_is_taken_off_the_record() {
    let c = Case::new();
    let env = Env { sandbox: false, daz_plugins: None, ..c.env(&ALL) }; // for this one step, never a whole run
    let root = c.world.real.join("DAZStudio6");
    fs::remove_file(root.join("DAZStudio.exe")).unwrap();
    let dll = root.join("plugins").join(DLL);
    let recorded = json!({"plugin": show(&dll), "version": "0.5.0"}).as_object().unwrap().clone();
    let mut record = recorded.clone();
    let notes = daz::uninstall_plugin(&env, &mut record).unwrap();
    assert!(notes.len() == 1 && notes[0].starts_with("没有找到 DAZ Studio 6（"), "{notes:?}");
    assert_eq!(Value::Object(record), json!({"version": "0.5.0"}));
    write(&dll, "MZ plugin");
    let mut record = recorded.clone();
    let left = daz::uninstall_plugin(&env, &mut record).unwrap_err();
    assert!(matches!(left, report::Problem::Skipped(_)), "{left:?}");
    assert!(record == recorded && dll.is_file());
}

// ---- the questions --------------------------------------------------------------------------------------------------

fn answers(c: &Case, given: &[&str]) {
    *c.world.answers.borrow_mut() = given.iter().map(|a| format!("{a}\r\n")).collect();
}

#[test]
fn no_at_the_prompt_changes_nothing() {
    let c = Case::new();
    let env = c.env(&ALL);
    for command in ["install", "uninstall"] {
        answers(&c, &["n"]);
        let (code, out) = run(&env, &[command]);
        assert_eq!(code, 1, "{out}");
        assert!(out.contains("继续吗？[Y/n] 没有做任何改动。"), "{out}");
        assert!(!env.data().exists() && !c.scripts().exists());
    }
    for yes in ["", "Y", "yes"] {
        answers(&c, &[yes]);
        assert_eq!(run(&env, &["install"]).0, 0);
        assert!(c.scripts().exists());
    }
    // nobody to ask (a script runs it): an install goes on, an uninstall wants --yes (root plan item 135)
    assert_eq!(run(&env, &["install"]).0, 0);
    let before = files_under(c.root());
    let (code, out) = run(&env, &["uninstall"]);
    assert!(code == 1 && out.contains("--yes") && out.contains("没有做任何改动"), "{out}");
    assert_eq!(files_under(c.root()), before);
    assert_eq!(run(&env, &REMOVE_IT).0, 0);
    assert!(!env.data().exists());
}

const DAZ_EXE: &str = "dazstudio.exe";
const BLENDER_EXE: &str = "blender.exe";
/// In every question to close a program.
const CLOSE_IT: &str = "全部关掉后按回车继续；";

/// Runs `argv` with `typed` at the prompts while `open` run; `closed`: the programs that end, and after how many looks
/// at the process list. (what it printed, how often it asked to close something)
fn while_open(
    c: &Case,
    argv: &[&str],
    open: &[&str],
    closed: &[(&'static str, usize)],
    typed: &[&str],
) -> (String, usize) {
    c.world.set_running(open);
    c.world.looks.set(0);
    *c.world.closed_after.borrow_mut() = closed.iter().copied().collect();
    answers(c, typed);
    let (code, out) = run(&c.env(&ALL), argv);
    assert_eq!(code, 0, "{out}");
    assert!(c.world.answers.borrow().is_empty(), "an answer was not asked for\n{out}");
    let asked = out.matches(CLOSE_IT).count();
    (out, asked)
}

#[test]
fn a_program_that_is_closed_is_waited_for() {
    // closed before Enter, and a process that is still there for some looks after its window has gone
    for after in [1, 5] {
        for command in ["install", "uninstall"] {
            let c = Case::new();
            if command == "uninstall" {
                assert_eq!(run(&c.env(&ALL), &INSTALL_IT).0, 0);
            }
            let closed = [(DAZ_EXE, after), (BLENDER_EXE, after)];
            let (out, asked) = while_open(&c, &[command], &[DAZ_EXE, BLENDER_EXE], &closed, &["", ""]);
            assert_eq!(asked, 1, "{out}");
            assert!(out.contains("DAZ Studio 和 Blender 正开着") && !out.contains("跳过。"), "{out}");
            assert_eq!(out.contains("正在等 DAZ Studio 和 Blender 退出"), after == 5, "{out}");
            assert_eq!(files_under(&c.plugins()).len(), usize::from(command == "install"), "{out}");
            assert_eq!(c.profile("5.3").enabled().len(), usize::from(command == "install"), "{out}");
        }
    }
}

/// It asks again as long as a program runs, and never closes it itself.
#[test]
fn a_program_that_stays_open_is_asked_for_again_and_never_closed() {
    let c = Case::new();
    let open = [DAZ_EXE, BLENDER_EXE];
    let (out, asked) = while_open(&c, &["install"], &open, &[], &["", "", "", "s"]);
    assert_eq!(asked, 3, "{out}");
    assert_eq!(out.matches("DAZ Studio 和 Blender 还没有退出").count(), 2, "{out}");
    assert!(out.contains("– DAZ 脚本：跳过") && out.contains("– DAZ 插件：跳过"), "{out}");
    assert!(out.contains("– Blender 扩展：跳过") && out.contains("有 3 步跳过"), "{out}");
    // all it ran is the copy of the server it had just made
    let ran = c.world.commands.borrow().clone();
    assert!(ran.iter().all(|command| command[1..] == ["--version"]), "{ran:?}");
    // one of the two closed: only the other is asked for again
    let c = Case::new();
    let (out, asked) = while_open(&c, &["install"], &open, &[(DAZ_EXE, 1)], &["", "", "S"]);
    assert_eq!((asked, out.matches("\nBlender 还没有退出").count()), (2, 1), "{out}");
    assert!(out.contains("✓ DAZ 插件") && out.contains("– Blender 扩展：跳过"), "{out}");
}

#[test]
fn a_program_left_open_skips_its_steps() {
    for (program, name, stays) in [(DAZ_EXE, "DAZ Studio", "✓ Blender 扩展"), (BLENDER_EXE, "Blender", "✓ DAZ 插件")] {
        // "s", and the end of input, which nobody can follow with another answer
        for answer in ["s", "n"] {
            let c = Case::new();
            let (out, asked) = while_open(&c, &["install"], &[program], &[], &["", answer]);
            assert_eq!(asked, 1, "{out}");
            assert!(out.contains(&format!("{name} 正开着。")) && out.contains(stays), "{out}");
            assert!(out.contains("：跳过。") && !out.contains("退出（"), "{out}"); // nothing is waited for
        }
    }
}

#[test]
fn nobody_is_asked_to_close_a_program_no_step_needs_closed() {
    let open = [DAZ_EXE, BLENDER_EXE];
    // nobody can answer (no console), or --yes says not to ask
    for argv in [&["install"][..], &INSTALL_IT, &REMOVE_IT] {
        let c = Case::new();
        if argv[0] == "uninstall" {
            assert_eq!(run(&c.env(&ALL), &INSTALL_IT).0, 0);
        }
        c.world.set_running(&open);
        answers(&c, if argv.contains(&"--yes") { &["not asked for"] } else { &[] });
        let (code, out) = run(&c.env(&ALL), argv);
        assert!(code == 0 && out.contains("：跳过。") && !out.contains(CLOSE_IT), "{out}");
        assert_eq!(c.world.answers.borrow().len(), usize::from(argv.contains(&"--yes")));
    }
    let c = Case::new();
    let (out, asked) = while_open(&c, &["install", "--skip", "scripts,plugin,blender"], &open, &[], &[""]);
    assert_eq!(asked, 0, "{out}");
    // there is no Blender to install into: the one that runs is another's (an older one, or the Store's)
    let env = c.env(&ALL);
    for v in VERSIONS {
        fs::remove_dir_all(env.program_files.join("Blender Foundation").join(format!("Blender {v}"))).unwrap();
    }
    c.world.set_running(&[BLENDER_EXE]);
    answers(&c, &["", "not asked for"]);
    let (code, out) = run(&env, &["install"]);
    assert!(code == 0 && !out.contains(CLOSE_IT) && out.contains("跳过。没有找到 Blender 5.2"), "{out}");
    assert_eq!(c.world.answers.borrow().len(), 1);
    // a no at the first question ends it there
    c.world.set_running(&open);
    answers(&c, &["n"]);
    let (code, out) = run(&c.env(&ALL), &["install"]);
    assert!(code == 1 && !out.contains(CLOSE_IT), "{out}");
}

/// A program stays open while nothing in it will change, and the steps are done all the same.
#[test]
fn nobody_is_asked_to_close_a_program_nothing_changes_in() {
    let open = [DAZ_EXE, BLENDER_EXE];
    let done = |c: &Case, env: &Env, argv: &[&str]| {
        c.world.set_running(&open);
        answers(c, &["", "not asked for"]);
        let (code, out) = run(env, argv);
        assert!(code == 0 && !out.contains(CLOSE_IT) && !out.contains("：跳过。"), "{out}");
        assert_eq!(c.world.answers.borrow().len(), 1);
        c.world.set_running(&[]);
        out
    };
    // nothing was installed
    let c = Case::new();
    let env = c.env(&ALL);
    done(&c, &env, &["uninstall"]);
    assert!(!env.data().exists());
    // what was installed is in none of them any more: the Blenders from 5.2 on went (an older one runs), or the user
    // removed the extension in Blender; the scripts and the plugin removed by hand
    for blenders_gone in [true, false] {
        let c = Case::new();
        let env = c.env(&ALL);
        assert_eq!(run(&env, &INSTALL_IT).0, 0);
        fs::remove_file(c.plugins().join(DLL)).unwrap();
        fs::remove_dir_all(c.scripts()).unwrap();
        for v in VERSIONS {
            let blender = env.program_files.join("Blender Foundation").join(format!("Blender {v}"));
            fs::remove_dir_all(if blenders_gone { blender } else { c.profile(v).0 }).unwrap();
        }
        done(&c, &env, &["uninstall"]);
        assert!(!env.data().exists());
    }
    // the scripts and the plugin of the package are the ones that are here
    let c = Case::new();
    let env = c.env(&ALL);
    let daz_only = ["install", "--skip", "blender"];
    assert_eq!(run(&env, &INSTALL_IT).0, 0);
    let out = done(&c, &env, &daz_only);
    assert!(out.contains("✓ DAZ 脚本") && out.contains("dsp_Ropeway.dll 已是这个版本"), "{out}");
    // each thing that will change asks: a new script, one the package has no more, a new plugin
    let changes: [(&str, fn(&Path)); 3] = [
        ("Send to Blender.dsa", |pkg| write(&scripts_in(pkg).join("Send to Blender.dsa"), "// newer\n")),
        ("dbb_export.js", |pkg| fs::remove_file(scripts_in(pkg).join("dbb_export.js")).unwrap()),
        (DLL, |pkg| write(&pkg.join("daz").join(DLL), "MZ newer")),
    ];
    for (what, change) in changes {
        change(&c.pkg);
        let (out, asked) = while_open(&c, &daz_only, &open, &[(DAZ_EXE, 1)], &["", ""]);
        assert!(asked == 1 && out.contains("DAZ Studio 正开着") && !out.contains("：跳过。"), "{what}\n{out}");
    }
    assert_eq!(files_under(&c.scripts()), ["Send to Blender.dsa"]);
    assert_eq!(fs::read_to_string(c.scripts().join("Send to Blender.dsa")).unwrap(), "// newer\n");
    assert_eq!(fs::read_to_string(c.plugins().join(DLL)).unwrap(), "MZ newer");
}

/// Explorer unpacks only the program when it is opened inside the zip.
#[test]
fn a_program_without_its_package_does_nothing() {
    let c = Case::new();
    let mut env = c.env(&ALL);
    env.exe = c.root().join("alone").join(EXE);
    write(&env.exe, "MZ");
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 1, "{out}");
    assert!(out.contains("先把整个 zip 解压出来") && out.contains("没有做任何改动"), "{out}");
    assert!(!env.data().exists());
    // the server alone needs no more than the program
    assert_eq!(run(&env, &["install", "--yes", "--skip", "scripts,plugin,blender"]).0, 0);
    // and one missing part fails alone
    fs::remove_dir_all(c.pkg.join("daz")).unwrap();
    let env = c.env(&ALL);
    let (code, out) = run(&env, &INSTALL_IT);
    assert!(code == 1 && out.contains("✗ DAZ 插件：没有完成。发布包里没有") && out.contains("✓ DAZ 脚本"), "{out}");
}

/// Runs the menu with `given` typed; (exit code, what was printed, the commands it ran).
fn menu(given: &[&str], result: Result<i32, &'static str>) -> (i32, String, Vec<(Action, bool)>) {
    let world = Fake::default();
    *world.answers.borrow_mut() = given.iter().map(|a| format!("{a}\r\n")).collect();
    let (mut out, mut ran) = (Vec::new(), Vec::new());
    let code = menu_with(&world, &mut out, &mut |args, out| {
        ran.push((args.action, args.has("server") || args.has("clients")));
        let _ = writeln!(out, "it ran");
        result.unwrap_or_else(|text| std::panic::panic_any(text))
    });
    assert!(world.answers.borrow().is_empty(), "an answer was not asked for");
    (code, String::from_utf8(out).unwrap(), ran)
}

#[test]
fn the_menu_runs_what_is_chosen_and_waits() {
    const WAIT: &str = "按回车键关闭这个窗口。";
    for (choice, action, ai) in [
        ("", Action::Install, true),
        ("1", Action::Install, true),
        ("2", Action::Install, false),
        ("4", Action::Uninstall, true),
    ] {
        let (code, out, ran) = menu(&[choice, ""], Ok(0));
        assert_eq!((code, ran), (0, vec![(action, ai)]), "{choice}");
        assert!(out.contains("it ran\n") && out.ends_with(WAIT), "{out}");
    }
    let (code, out, ran) = menu(&["7", "x", "4", ""], Ok(1));
    assert_eq!((code, ran.len()), (1, 1));
    assert!(out.contains("没有这一项：7") && out.contains("没有这一项：x"), "{out}");
    let (code, out, ran) = menu(&["0"], Ok(0)); // leaving waits for nothing
    assert!(code == 0 && ran.is_empty() && !out.contains(WAIT), "{out}");
    // a crash leaves the window open too
    let (code, out, _) = menu(&["1", ""], Err("a bug"));
    assert!(code == 1 && out.ends_with(WAIT), "{out}");
}

#[test]
fn the_menu_comes_back_after_a_check() {
    let shown = |out: &str| out.matches(MENU).count();
    let (check, install) = ((Action::Status, true), (Action::Install, true));
    // Enter then closes the window, as it did when the check was the end: it must not start an install
    let (code, out, ran) = menu(&["3", ""], Ok(1));
    assert_eq!((code, shown(&out), ran), (1, 2, vec![check]), "{out}");
    assert!(out.contains("直接按回车是 1") && out.ends_with("直接按回车是 0）："), "{out}");
    let (code, out, ran) = menu(&["3", "9", "3", "0"], Ok(0));
    assert_eq!((code, shown(&out), ran), (0, 3, vec![check, check]), "{out}");
    let (code, out, ran) = menu(&["3", "1", ""], Ok(0));
    assert_eq!((code, shown(&out), ran), (0, 2, vec![check, install]), "{out}");
    // after a crash in it too
    let (code, out, _) = menu(&["3", "0"], Err("a bug"));
    assert_eq!((code, shown(&out)), (1, 2), "{out}");
}

// ---- as administrator -----------------------------------------------------------------------------------------------

#[test]
fn the_hidden_command_touches_our_plugin_only() {
    let t = Tmp(temp("admin"));
    let (plugins, src, other) = (t.0.join("plugins"), t.0.join("pkg").join(DLL), t.0.join("pkg").join("other.dll"));
    write(&src, "MZ plugin");
    write(&other, "MZ other");
    let run = |args: &[&Path]| {
        crate::main(&[vec![daz::AS_ADMIN.to_string()], args.iter().map(|p| show(p)).collect()].concat())
    };
    let fill = || {
        for name in [DLL, "dsp_Other.dll"] {
            write(&plugins.join(name), "MZ");
        }
    };
    fill();
    let before = files_under(&t.0);
    let elsewhere = t.0.join("elsewhere");
    copy_tree(&plugins, &elsewhere);
    fs::rename(elsewhere, t.0.join("not plugins")).unwrap();
    for refused in [
        vec![plugins.as_path(), &other], // not our DLL
        vec![&t.0.join("not plugins")],  // not a plugins folder
        vec![Path::new("plugins")],      // a relative one
        vec![&plugins, Path::new(DLL)],  // a relative source
        vec![&plugins, &src, &src],
        vec![],
    ] {
        assert_eq!(run(&refused), 87, "{refused:?}");
    }
    fs::remove_dir_all(t.0.join("not plugins")).unwrap();
    assert_eq!(files_under(&t.0), before);
    assert_eq!(fs::read(plugins.join(DLL)).unwrap(), b"MZ");
    assert_eq!(run(&[&plugins, &src]), 0);
    assert_eq!(files_under(&plugins), ["dsp_Other.dll", DLL]);
    assert_eq!(fs::read(plugins.join(DLL)).unwrap(), b"MZ plugin");
    fill();
    assert_eq!(run(&[&plugins]), 0);
    assert_eq!(files_under(&plugins), ["dsp_Other.dll"]);
    // what failed comes back as Windows' error code, for the starting program's message
    let code = run(&[&t.0.join("missing").join("plugins"), &src]);
    let missing = io::Error::from_raw_os_error(code).kind();
    assert!(code != 87 && missing == io::ErrorKind::NotFound, "{code}");
}

#[test]
fn command_lines_quote_as_windows_reads_them() {
    use crate::world::{command_line, quote};
    assert_eq!(quote(r"C:\plugins\x.dll"), r"C:\plugins\x.dll");
    assert_eq!(quote(r"C:\Program Files\DAZ 3D\x.dll"), r#""C:\Program Files\DAZ 3D\x.dll""#);
    assert_eq!(quote(r"C:\a b\"), r#""C:\a b\\""#);
    assert_eq!(quote(r#"say "hi""#), r#""say \"hi\"""#);
    assert_eq!(quote(""), r#""""#);
    assert_eq!(command_line(&["__plugins".into(), r"C:\a b\plugins".into()]), r#"__plugins "C:\a b\plugins""#);
}

// ---- where things are -----------------------------------------------------------------------------------------------

#[test]
fn one_blender_per_version_from_5_2_on() {
    let world = Fake::default();
    let home = Tmp(temp("pf"));
    let env = home_env(&world, &home.0);
    let root = env.program_files.join("Blender Foundation");
    for (folder, version) in [
        ("Blender 5.1", "5.1"),
        ("Blender 5.2.3-old", "5.2"),
        ("Blender 5.2", "5.2"),
        ("Blender 5.3", "5.3"),
        ("Blender junk", "scripts"),
        ("Portable", "5.4"),
    ] {
        let at = if folder == "Portable" { &home.0 } else { &root };
        fs::create_dir_all(at.join(folder).join(version)).unwrap();
        write(&at.join(folder).join("blender.exe"), "");
    }
    let recorded = show(&home.0.join("Portable").join("blender.exe"));
    let names = |given: &[String], recorded: &[String]| -> Vec<(blender::Version, String)> {
        let folder = |exe: &Path| exe.parent().unwrap().file_name().unwrap().to_string_lossy().into_owned();
        find(&env, given, recorded).into_iter().map(|(v, exe)| (v, folder(&exe))).collect()
    };
    let installed = [((5, 2), "Blender 5.2".to_string()), ((5, 3), "Blender 5.3".to_string())];
    assert_eq!(names(&[], &["C:\\gone\\blender.exe".into()]), installed);
    // one a record names, and only the ones given
    assert_eq!(names(&[], std::slice::from_ref(&recorded))[2], ((5, 4), "Portable".to_string()));
    assert_eq!(names(std::slice::from_ref(&recorded), &[]), [((5, 4), "Portable".to_string())]);
}

/// A folder with a Blender `version` in it; its blender.exe.
fn blender_in(folder: &Path, version: &str) -> PathBuf {
    fs::create_dir_all(folder.join(version)).unwrap();
    write(&folder.join("blender.exe"), "x");
    folder.join("blender.exe")
}

#[test]
fn blenders_registered_with_windows_and_steams_are_found() {
    let world = Fake::default();
    let home = Tmp(temp("elsewhere"));
    let env = home_env(&world, &home.0);
    let installed = blender_in(&env.program_files.join("Blender Foundation").join("Blender 5.2"), "5.2");
    // as text: a path that kept Steam's doubled backslashes would still equal the right one
    let found = |given: &[String]| -> Vec<String> { find(&env, given, &[]).iter().map(|(_, exe)| show(exe)).collect() };
    let shown = |exes: &[&Path]| -> Vec<String> { exes.iter().map(|exe| show(exe)).collect() };
    assert_eq!(found(&[]), shown(&[&installed]));
    // Blender registers its launcher, beside blender.exe
    let command = |exe: &Path| format!("\"{}\" \"%1\"", show(&exe.with_file_name("blender-launcher.exe")));
    let portable = blender_in(&home.0.join("my tools").join("blender-5.3.1"), "5.3");
    let (second, old) = (blender_in(&home.0.join("second"), "5.2"), blender_in(&home.0.join("old"), "4.5"));
    let gone = home.0.join("gone").join("blender.exe");
    *world.registered.borrow_mut() = [&gone, &second, &old, &portable].map(|exe| command(exe)).to_vec();
    world.registered.borrow_mut().extend(["".into(), "\"".into(), "blender-launcher.exe %1".into()]);
    assert_eq!(found(&[]), shown(&[&installed, &portable])); // 5.2 once: the one under Program Files
    // Steam's own library and the others its list names (two backslashes for one, as Steam writes it)
    let (steam, games) = (home.0.join("steam"), home.0.join("games on D"));
    let in_library = |library: &Path| library.join("steamapps").join("common").join("Blender");
    *world.steam.borrow_mut() = Some(steam.clone());
    let own = blender_in(&in_library(&steam), "5.4");
    assert_eq!(found(&[]), shown(&[&installed, &portable, &own]));
    let other = blender_in(&in_library(&games), "5.5");
    let listed = |path: &Path| {
        let path = show(path).replace('\\', "\\\\");
        format!("\t{{\n\t\t\"path\"\t\t\"{path}\"\n\t\t\"label\"\t\t\"\"\n\t}}\n")
    };
    let list = format!("\"libraryfolders\"\n{{\n\t\"0\"\n{}\t\"1\"\n{}}}\n", listed(&steam), listed(&games));
    write(&steam.join("steamapps").join("libraryfolders.vdf"), list);
    assert_eq!(found(&[]), shown(&[&installed, &portable, &own, &other]));
    assert_eq!(found(&[show(&portable)]), shown(&[&portable])); // only the ones given
}

/// The Store's Blender cannot be started from outside, so nothing is installed into it: it is named, with what to do.
#[test]
fn the_stores_blender_is_named_with_what_to_do() {
    const STORE: [&str; 3] = [
        "BlenderFoundation.Blender_5.3.1.0_x64__ppwjx1n5r4v9t",
        "BlenderFoundation.Blender5.2LTS_5.2.6.0_x64__ppwjx1n5r4v9t",
        "BlenderFoundation.Blender4.5LTS_4.5.9.0_x64__ppwjx1n5r4v9t",
    ];
    let c = Case::new();
    let env = c.env(&ALL);
    let by_hand = |out: &str| {
        let zip = show(&c.pkg.join("blender").join(format!("{EXT_ID}-{VERSION}.zip")));
        assert!(out.contains("获取扩展") && out.contains("从磁盘安装") && out.contains(&zip), "{out}");
        assert!(out.contains("blender.org"), "{out}");
    };
    // none here, none spoken of
    assert!(!run(&env, &INSTALL_IT).1.contains("商店"));
    // beside a normal one, which is installed into
    *c.world.store.borrow_mut() = STORE.map(String::from).to_vec();
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("✓ Blender 扩展") && out.contains("! 微软商店版的 Blender 5.2、Blender 5.3："), "{out}");
    by_hand(&out);
    let out = run(&env, &["status"]).1;
    assert!(out.contains("! 微软商店版的 Blender 5.2、Blender 5.3："), "{out}");
    by_hand(&out);
    let out = run(&env, &REMOVE_IT).1;
    assert!(out.contains("! 微软商店版的 Blender 5.2、Blender 5.3：") && !out.contains("从磁盘安装"), "{out}");
    // the only one
    fs::remove_dir_all(env.program_files.join("Blender Foundation")).unwrap();
    let (code, out) = run(&env, &INSTALL_IT);
    assert_eq!(code, 0, "{out}");
    assert!(out.contains("– Blender 扩展：跳过。只有微软商店版") && !out.contains("装好 Blender 后"), "{out}");
    by_hand(&out);
    let out = run(&env, &["status"]).1;
    assert!(out.contains("! 微软商店版的 Blender") && !out.contains("没找到 5.2 或更新的版本"), "{out}");
    // the blender.exe or the launcher of one named with --blender is not started either
    c.world.store.borrow_mut().clear();
    let apps = c.root().join("WindowsApps");
    let inside = blender_in(&apps.join(STORE[0]).join("Blender"), "5.3");
    for (exe, name) in [(inside, "Blender 5.3"), (apps.join("blender-launcher.exe"), "Blender")] {
        c.world.commands.borrow_mut().clear();
        let (code, out) = run(&env, &["install", "--yes", "--skip", "server", "--blender", &show(&exe)]);
        assert!(code == 0 && out.contains(&format!("! 微软商店版的 {name}：")), "{out}");
        assert!(c.world.commands.borrow().is_empty(), "{out}");
    }
}

#[test]
fn content_directories_from_the_registry() {
    // ContentDir<n> in number order, empty ones skipped; none at all gives Daz's two default libraries
    let world = Fake::default();
    let args = Args { home: Some("C:\\Users\\me".into()), ..Args::default() };
    let mut env = Env::new(&world, BTreeMap::from([("PUBLIC".to_string(), "C:\\Users\\Public".to_string())]), &args);
    env.sandbox = false;
    let set = |values: &[(&str, &str)]| {
        *world.settings.borrow_mut() = values.iter().map(|(k, v)| (k.to_string(), v.to_string())).collect();
    };
    set(&[("ContentDir10", "D:\\Ten"), ("Language", "zh"), ("ContentDir", "x"), ("ContentDirs", "y")]);
    assert_eq!(daz::content_dirs(&env), [PathBuf::from("D:\\Ten")]);
    set(&[("ContentDir10", "D:\\Ten"), ("ContentDir2", ""), ("ContentDir0", "C:\\Zero"), ("LastPath", "C:\\x")]);
    assert_eq!(daz::content_dirs(&env), [PathBuf::from("C:\\Zero"), PathBuf::from("D:\\Ten")]);
    set(&[("Language", "zh")]);
    let dirs = daz::content_dirs(&env);
    assert!(dirs[0].ends_with(Path::new("Documents").join("DAZ 3D").join("Studio").join("My Library")), "{dirs:?}");
    assert_eq!(dirs[1], Path::new("C:\\Users\\Public").join("Documents").join("My DAZ 3D Library"));
}

#[test]
fn a_record_is_read_as_it_was_written() {
    let text = r#"{
  "scripts": {
    "folder": "C:\\Users\\张三\\Documents\\DAZ 3D\\Studio\\My Library\\Scripts\\Ropeway",
    "files": {
      "Send to Blender.dsa": "ab",
      "dbb_export.js": "cd"
    }
  },
  "old_scripts": [],
  "plugin": "C:\\Program Files\\DAZ 3D\\DAZStudio6\\plugins\\dsp_Ropeway.dll",
  "blenders": [
    "C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"
  ],
  "version": "0.5.0",
  "installed": "2026-12-24 10:00:00"
}
"#;
    let (world, home) = (Fake::default(), Tmp(temp("record")));
    let env = home_env(&world, &home.0);
    write(&env.home.join(".ropeway").join("install.json"), text);
    let record = env.read_record();
    let scripts = Scripts::all(&record).unwrap();
    assert_eq!(scripts.len(), 1);
    assert!(scripts[0].folder.ends_with("Scripts\\Ropeway") && scripts[0].folder.contains("张三"));
    assert_eq!(
        scripts[0].files,
        [("Send to Blender.dsa", "ab"), ("dbb_export.js", "cd")].map(|(a, b)| (a.into(), b.into()))
    );
    assert_eq!(blender::recorded(&env), ["C:\\Program Files\\Blender Foundation\\Blender 5.2\\blender.exe"]);
}

/// A virus scanner has the record open for a moment after it was written (root plan item 146).
#[cfg(windows)]
#[test]
fn the_record_is_written_once_a_scanner_lets_go_of_it() {
    use std::os::windows::fs::OpenOptionsExt;
    let (world, home) = (Fake::default(), Tmp(temp("record in use")));
    let env = home_env(&world, &home.0);
    let record = |version: &str| json!({"version": version}).as_object().unwrap().clone();
    env.write_record(&record("1")).unwrap();
    // the others may read it meanwhile, not replace it
    let held = fs::File::options().read(true).share_mode(1).open(env.record_path()).unwrap();
    let scanner = std::thread::spawn(move || {
        std::thread::sleep(Duration::from_millis(300));
        drop(held);
    });
    env.write_record(&record("2")).unwrap();
    scanner.join().unwrap();
    assert_eq!(env.read_record(), record("2"));
    assert_eq!(files_under(&env.data()), ["install.json"]);
}

#[test]
fn a_name_in_a_record_cannot_leave_its_folder() {
    let c = Case::new();
    let env = c.env(&ALL);
    let outside = c.root().join("content").join("outside.dsa");
    write(&outside, "x");
    fs::create_dir_all(c.scripts()).unwrap();
    let digest = sha256::file(&outside).unwrap();
    let files = json!({"../../outside.dsa": digest, "..\\..\\outside.dsa": digest, show(&outside): digest});
    env.write_record(json!({"scripts": {"folder": show(&c.scripts()), "files": files}}).as_object().unwrap()).unwrap();
    let (code, out) = run(&env, &["uninstall", "--yes", "--skip", "plugin,blender"]);
    assert_eq!(code, 0, "{out}");
    assert!(outside.is_file());
}

// ---- the command line -----------------------------------------------------------------------------------------------

#[test]
fn the_command_line() {
    let argv = |s: &str| s.split(' ').map(String::from).collect::<Vec<_>>();
    let (a, _) =
        parse(&argv("install --yes --skip=plugin --blender a.exe --blender b.exe --clients codex,dsh")).unwrap();
    assert_eq!((a.action, a.yes, &a.skip), (Action::Install, true, &BTreeSet::from(["plugin".to_string()])));
    assert_eq!(a.blender, ["a.exe", "b.exe"]);
    assert_eq!(a.clients().iter().map(|c| c.key()).collect::<Vec<_>>(), ["codex", "dsh"]);
    let (a, _) = parse(&argv("install --skip server")).unwrap();
    assert!(a.clients().is_empty() && !a.has("clients") && a.has("scripts"));
    assert_eq!(parse(&argv("uninstall")).unwrap().0.action, Action::Uninstall);
    for same in ["status", "diagnose"] {
        assert_eq!(parse(&argv(same)).unwrap().0.action, Action::Status);
    }
    assert_eq!(parse(&argv("install --help")).unwrap_err(), ParseStop::Help);
    for bad in [
        "remove",
        "install status",
        "status --skip",
        "status --skip --yes",
        "status --frobnicate",
        "status --yes=1",
        "install --skip daz",
        "install --skip clients,x",
        "install --clients claude,vscode",
        "status --test-running x",
        "status --home h --test-sac x",
    ] {
        assert!(matches!(parse(&argv(bad)), Err(ParseStop::Usage(_))), "{bad}");
    }
    assert!(matches!(parse(&[]), Err(ParseStop::Usage(_))));
    let Err(ParseStop::Usage(text)) = parse(&argv("install --skip plugin,daz")) else { panic!() };
    assert_eq!(text, "--skip 只认 server,clients,scripts,plugin,blender，不认识：daz");
    let (_, world) =
        parse(&argv("status --home h --test-running blender.exe --test-sac 1 --test-desktop none")).unwrap();
    assert!(world.sandbox && world.processes().contains("blender.exe"));
    assert_eq!((world.sac, world.desktop), (Some(Some(1)), Some(None)));
}
