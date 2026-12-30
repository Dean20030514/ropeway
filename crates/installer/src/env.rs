// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Where things are, the guards that keep a step away from what it must not touch, paths and files, and the record of
//! what was installed (`%USERPROFILE%\.ropeway\install.json`).

use crate::report::{At, Refused, Step, refused, skipped};
use crate::world::World;
use crate::{Args, EXE, mailbox, text};
use serde_json::{Map, Value};
use std::collections::BTreeMap;
use std::ffi::OsString;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};

/// The environment variables the installer reads, besides the mailbox's (`mailbox::ENV`).
const VARS: [&str; 12] = [
    "APPDATA",
    "BLENDER_USER_RESOURCES",
    "CLAUDE_CONFIG_DIR",
    "CODEX_HOME",
    "DSH_HOME",
    "LOCALAPPDATA",
    "PATH",
    "PATHEXT",
    "ProgramFiles",
    "PUBLIC",
    "TEMP",
    "USERPROFILE",
];

/// A program a step needs closed: (its image name, the name the user knows).
pub type Program = (&'static str, &'static str);
pub const DAZ_STUDIO: Program = ("dazstudio.exe", "DAZ Studio");
pub const BLENDER: Program = ("blender.exe", "Blender");

/// Where things are: tests redirect every part that reaches outside.
pub struct Env<'w> {
    pub world: &'w dyn World,
    /// --home was given (tests): every step's outside location must be redirected too, or the step is refused
    pub sandbox: bool,
    pub home: PathBuf,
    pub program_files: PathBuf,
    /// --daz-dir: where Daz Studio 6 is, when not where the registry says
    pub daz_dir: Option<PathBuf>,
    pub daz_plugins: Option<PathBuf>,
    pub content_dirs: Vec<PathBuf>,
    pub mailbox: Option<PathBuf>,
    /// the day, for the names of backups
    pub today: String,
    /// this program: what `install` copies
    pub exe: PathBuf,
    /// [`VARS`] and the mailbox's; tests give their own
    pub vars: BTreeMap<String, String>,
}

/// The environment variables the installer reads, as this process has them.
pub fn process_vars() -> BTreeMap<String, String> {
    VARS.iter()
        .chain([&mailbox::ENV])
        .filter_map(|name| std::env::var_os(name).map(|v| (name.to_string(), v.to_string_lossy().into_owned())))
        .collect()
}

impl<'w> Env<'w> {
    pub fn new(world: &'w dyn World, vars: BTreeMap<String, String>, args: &Args) -> Env<'w> {
        let given = |v: &Option<String>| v.as_deref().filter(|s| !s.is_empty()).map(abspath);
        let (y, m, d, ..) = win::local_time();
        let mut env = Env {
            world,
            sandbox: args.home.is_some(),
            home: PathBuf::new(),
            program_files: PathBuf::new(),
            daz_dir: given(&args.daz_dir),
            daz_plugins: given(&args.daz_plugins),
            content_dirs: args.content_dir.iter().map(|d| abspath(d)).collect(),
            mailbox: given(&args.mailbox),
            today: format!("{y:04}{m:02}{d:02}"),
            exe: std::env::current_exe().unwrap_or_else(|_| PathBuf::from(EXE)),
            vars,
        };
        env.home =
            given(&args.home).or_else(|| env.var("USERPROFILE").map(PathBuf::from)).unwrap_or_else(mailbox::home);
        env.program_files = given(&args.program_files)
            .or_else(|| env.var("ProgramFiles").map(PathBuf::from))
            .unwrap_or_else(|| PathBuf::from(r"C:\Program Files"));
        env
    }

    /// An environment variable, when set and not empty.
    pub fn var(&self, name: &str) -> Option<&str> {
        self.vars.get(name).map(String::as_str).filter(|v| !v.is_empty())
    }

    fn app_data(&self, name: &str, sub: &str) -> PathBuf {
        let under = || self.home.join("AppData").join(sub);
        // in tests under the home, so the real ones are never read
        self.var(name).filter(|_| !self.sandbox).map_or_else(under, PathBuf::from)
    }

    /// %LOCALAPPDATA%.
    pub fn local(&self) -> PathBuf {
        self.app_data("LOCALAPPDATA", "Local")
    }

    /// %APPDATA%.
    pub fn roaming(&self) -> PathBuf {
        self.app_data("APPDATA", "Roaming")
    }

    /// The temporary folder: [`remove_program_folder`] moves a program that still runs there.
    pub fn temp(&self) -> PathBuf {
        if self.sandbox { self.local().join("Temp") } else { std::env::temp_dir() }
    }

    /// The mailbox the registered servers use: --mailbox (tests), else as the server finds it (rule M1).
    pub fn mailbox_root(&self) -> PathBuf {
        let find = || mailbox::root_in(&self.home, |name| self.var(name).map(OsString::from));
        self.mailbox.clone().unwrap_or_else(find)
    }

    pub fn data(&self) -> PathBuf {
        self.home.join(".ropeway")
    }

    pub fn server_dir(&self) -> PathBuf {
        self.data().join("server")
    }

    pub fn installed_exe(&self) -> PathBuf {
        self.server_dir().join(EXE)
    }

    /// `shutil.which`: the first PATH folder holding `name` with one of PATHEXT's endings.
    pub fn which(&self, name: &str) -> Option<PathBuf> {
        let exts = self.var("PATHEXT").unwrap_or(".COM;.EXE;.BAT;.CMD");
        for dir in self.var("PATH")?.split(';').filter(|d| !d.is_empty()) {
            for ext in exts.split(';').filter(|e| !e.is_empty()) {
                let candidate = Path::new(dir).join(format!("{name}{}", ext.to_lowercase()));
                if candidate.is_file() {
                    return Some(candidate);
                }
            }
        }
        None
    }

    /// The environment changes for one Blender version. In tests BLENDER_USER_RESOURCES stands for the folder that
    /// holds one profile per version (as %APPDATA%\Blender Foundation\Blender does), so each version keeps its own.
    /// The folder is made first: Blender ignores a BLENDER_USER_RESOURCES that does not exist and reads the user's
    /// real preferences instead (measured with 5.2.5 and 5.3.0).
    pub fn blender_environ(&self, version: (u32, u32)) -> Step<Vec<(String, String)>> {
        match self.var("BLENDER_USER_RESOURCES") {
            Some(res) if self.sandbox => {
                let folder = Path::new(res).join(format!("{}.{}", version.0, version.1));
                fs::create_dir_all(&folder).at(&folder)?;
                Ok(vec![("BLENDER_USER_RESOURCES".to_string(), show(&folder))])
            }
            _ => Ok(Vec::new()),
        }
    }

    // ---- guards

    /// Refuses in tests when `redirected` is false: `how` is the option to give, `real` what the step would reach.
    fn redirected(&self, redirected: bool, how: &str, real: &str) -> Step<()> {
        if self.sandbox && !redirected {
            return refused(format!("测试模式（--home）下要同时{how}，否则会{real}"));
        }
        Ok(())
    }

    pub fn content_redirected(&self) -> Step<()> {
        self.redirected(!self.content_dirs.is_empty(), "给 --content-dir", "装进真实的 DAZ 内容目录")
    }

    pub fn plugins_redirected(&self) -> Step<()> {
        self.redirected(self.daz_plugins.is_some(), "给 --daz-plugins", "装进真实的 DAZ Studio")
    }

    pub fn blender_redirected(&self) -> Step<()> {
        let given = self.var("BLENDER_USER_RESOURCES").is_some();
        self.redirected(given, "设 BLENDER_USER_RESOURCES", "装进真实的 Blender 配置")
    }

    pub fn claude_redirected(&self) -> Step<()> {
        let given = self.var("CLAUDE_CONFIG_DIR").is_some();
        self.redirected(given, "设 CLAUDE_CONFIG_DIR", "写进真实的 Claude Code 配置")
    }

    pub fn daz_closed(&self) -> Step<()> {
        if self.world.processes().contains(DAZ_STUDIO.0) {
            return skipped("DAZ Studio 正开着（它锁住了插件文件夹里的 DLL）：关掉所有 DAZ Studio 后再运行一次");
        }
        Ok(())
    }

    pub fn blender_closed(&self) -> Step<()> {
        if self.world.processes().contains(BLENDER.0) {
            return skipped("Blender 正开着（它退出时会写回偏好设置）：关掉所有 Blender 后再运行一次");
        }
        Ok(())
    }

    // ---- the record

    pub fn record_path(&self) -> PathBuf {
        self.data().join("install.json")
    }

    /// The record, or an empty one when it is missing or not a JSON object.
    pub fn read_record(&self) -> Map<String, Value> {
        read_json(&self.record_path())
    }

    /// Writes the record; an empty one is removed.
    pub fn write_record(&self, record: &Map<String, Value>) -> Step<()> {
        let path = self.record_path();
        if record.is_empty() {
            return if path.is_file() { fs::remove_file(&path).at(&path) } else { Ok(()) };
        }
        write_whole(&path, &(text::pretty(&Value::Object(record.clone())) + "\n"))
    }
}

/// A file's JSON object, or an empty one when it is missing or something else.
pub fn read_json(path: &Path) -> Map<String, Value> {
    match fs::read_to_string(path).ok().and_then(|t| serde_json::from_str(&t).ok()) {
        Some(Value::Object(record)) => record,
        _ => Map::new(),
    }
}

/// The texts in a record's list `key`.
pub fn listed(record: &Map<String, Value>, key: &str) -> Vec<String> {
    let items = record.get(key).and_then(Value::as_array);
    items.into_iter().flatten().filter_map(Value::as_str).map(String::from).collect()
}

/// `values` added to a record's list `key`, each once, sorted.
pub fn add_listed(record: &mut Map<String, Value>, key: &str, values: impl IntoIterator<Item = String>) {
    let all: std::collections::BTreeSet<String> = listed(record, key).into_iter().chain(values).collect();
    record.insert(key.to_string(), Value::from_iter(all));
}

// ---- paths ----------------------------------------------------------------------------------------------------------

pub fn show(path: &Path) -> String {
    path.display().to_string()
}

/// Python's os.path.normpath on Windows: forward slashes turned back, `.` and `..` and doubled separators folded.
/// Elsewhere the path as it is.
pub fn normpath(path: &str) -> String {
    if !cfg!(windows) {
        return path.to_string();
    }
    let path = path.replace('/', "\\");
    let (drive, rest) = if let Some(unc) = path.strip_prefix("\\\\") {
        let parts: Vec<&str> = unc.splitn(3, '\\').collect();
        if parts.len() >= 2 {
            let drive = format!("\\\\{}\\{}", parts[0], parts[1]);
            let rest = path[drive.len()..].to_string();
            (drive, rest)
        } else {
            (String::new(), path.clone())
        }
    } else if path.len() >= 2 && path.as_bytes()[1] == b':' {
        (path[..2].to_string(), path[2..].to_string())
    } else {
        (String::new(), path.clone())
    };
    let root = rest.starts_with('\\');
    let mut parts: Vec<&str> = Vec::new();
    for part in rest.split('\\') {
        match part {
            "" | "." => {}
            ".." if parts.last().is_some_and(|p| *p != "..") => {
                parts.pop();
            }
            ".." if root => {}
            p => parts.push(p),
        }
    }
    let joined = format!("{drive}{}{}", if root { "\\" } else { "" }, parts.join("\\"));
    if joined.is_empty() { ".".to_string() } else { joined }
}

/// Python's os.path.abspath.
pub fn abspath(path: &str) -> PathBuf {
    let full = std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path));
    PathBuf::from(normpath(&full.to_string_lossy()))
}

/// Python's os.path.normcase: on Windows lower case with backslashes.
pub fn normcase(path: &str) -> String {
    if cfg!(windows) { path.replace('/', "\\").to_lowercase() } else { path.to_string() }
}

/// Whether `path` is `root` or inside it (case and slashes ignored on Windows).
pub fn inside(path: &str, root: &Path) -> bool {
    let sep = if cfg!(windows) { '\\' } else { '/' };
    let (path, root) = (normcase(path), normcase(&show(root)));
    let root = root.trim_end_matches(sep);
    path == root || path.strip_prefix(root).is_some_and(|rest| rest.starts_with(sep))
}

pub fn same_path(a: &str, b: &str) -> bool {
    normpath(a).to_lowercase() == normpath(b).to_lowercase()
}

/// Whether two paths name the same file (8.3 and long forms alike).
pub fn same_file(a: &Path, b: &Path) -> bool {
    match (fs::canonicalize(a), fs::canonicalize(b)) {
        (Ok(x), Ok(y)) => x == y,
        _ => same_path(&show(a), &show(b)),
    }
}

/// Whether both files are there with the same contents.
pub fn same_bytes(a: &Path, b: &Path) -> bool {
    matches!((fs::read(a), fs::read(b)), (Ok(x), Ok(y)) if x == y)
}

// ---- files ----------------------------------------------------------------------------------------------------------

/// When `path` was last written (a copy keeps the source's modification time; its creation time is when it was
/// copied), or None.
pub fn written(path: &Path) -> Option<SystemTime> {
    let meta = fs::metadata(path).ok()?;
    meta.modified().ok().max(meta.created().ok())
}

/// Does `act` on files, again for about a second while Windows says that something has one of them open: a virus
/// scanner does for a moment after a file was written.
fn patiently(act: impl Fn() -> io::Result<()>) -> io::Result<()> {
    const BUSY: [i32; 3] = [5, 32, 33]; // ERROR_ACCESS_DENIED, ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION
    for _ in 0..10 {
        match act() {
            Err(e) if cfg!(windows) && e.raw_os_error().is_some_and(|code| BUSY.contains(&code)) => {
                std::thread::sleep(Duration::from_millis(100));
            }
            done => return done,
        }
    }
    act()
}

pub fn rename(from: &Path, to: &Path) -> io::Result<()> {
    patiently(|| fs::rename(from, to))
}

/// Writes `text` into `path` through a temporary file beside it: whatever happens, `path` has the old text or the new
/// one.
pub fn write_whole(path: &Path, text: &str) -> Step<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).at(parent)?;
    }
    let tmp = PathBuf::from(format!("{}.ropeway-tmp", show(path)));
    let written = fs::write(&tmp, text).and_then(|()| rename(&tmp, path));
    if written.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    written.at(path)
}

/// Removes a file or a folder; Ok when it is not there.
fn remove(path: &Path) -> io::Result<()> {
    patiently(|| if path.is_dir() { fs::remove_dir_all(path) } else { remove_if_there(path) })
}

/// Puts a new file or folder in the place of `dst`, which is never missing or half written for longer than two renames
/// take: `make` writes it as `new` beside it, then the old one gets the name `old` and the new one its own. When a step
/// fails the old one is back. Whether it could not be deleted afterwards: a program runs from it.
pub fn replace(dst: &Path, new: &Path, old: &Path, make: impl Fn(&Path) -> io::Result<()>) -> io::Result<bool> {
    let place = || {
        remove(new)?;
        make(new)?;
        if dst.exists() {
            remove(old)?;
            rename(dst, old)?;
        }
        rename(new, dst)
    };
    if let Err(e) = place() {
        if !dst.exists() && old.exists() {
            rename(old, dst)?;
        }
        let _ = remove(new);
        return Err(e);
    }
    Ok(remove(old).is_err())
}

/// Python's shutil.copyfile: the contents only (not the times or attributes, as fs::copy would on Windows).
pub fn copyfile(src: &Path, dst: &Path) -> io::Result<()> {
    let mut from = fs::File::open(src)?;
    let mut to = fs::File::create(dst)?;
    io::copy(&mut from, &mut to)?;
    Ok(())
}

/// Removes a file, read-only too; Ok when it is not there.
pub fn remove_if_there(path: &Path) -> io::Result<()> {
    if let Ok(meta) = fs::metadata(path)
        && meta.permissions().readonly()
    {
        let mut permissions = meta.permissions();
        #[allow(clippy::permissions_set_readonly_false)] // Windows: clears the read-only attribute only
        permissions.set_readonly(false);
        let _ = fs::set_permissions(path, permissions);
    }
    match fs::remove_file(path) {
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(()),
        done => done,
    }
}

/// A free name `<prefix>-<time>-<pid>-<n>.exe` in `folder` for a program moved aside while it still runs.
pub fn aside(folder: &Path, prefix: &str) -> PathBuf {
    let stamp = win::local_compact();
    (0..)
        .map(|n| folder.join(format!("{prefix}-{stamp}-{}-{n}.exe", std::process::id())))
        .find(|p| !p.exists())
        .expect("a free name")
}

/// Removes a folder with a server in it; Ok(notes). A program still running from it (an AI client is open, or it is
/// this very program) cannot be deleted, only renamed: it is moved to the temporary folder first.
pub fn remove_program_folder(folder: &Path, temp: &Path) -> Step<Vec<String>> {
    if !folder.is_dir() || fs::remove_dir_all(folder).is_ok() {
        return Ok(Vec::new());
    }
    let mut notes = Vec::new();
    let mut folders = vec![folder.to_path_buf(), folder.join("server")];
    folders.retain(|f| f.is_dir());
    for item in folders.iter().flat_map(fs::read_dir).flatten().filter_map(Result::ok) {
        let path = item.path();
        if path.extension().is_some_and(|e| e.eq_ignore_ascii_case("exe")) && fs::remove_file(&path).is_err() {
            let moved = aside(temp, "ropeway-removed");
            if fs::rename(&path, &moved).is_ok() {
                notes.push(format!(
                    "{} 还在运行，移到了 {}；关掉用它的 AI 客户端后可以删掉",
                    show(&path),
                    show(&moved)
                ));
            }
        }
    }
    fs::remove_dir_all(folder)
        .map_err(|e| Refused(format!("{} 没删完（{e}）：关掉正在用它的 AI 客户端后再运行一次", show(folder))))?;
    Ok(notes)
}

// ---- times ----------------------------------------------------------------------------------------------------------

/// An event's SystemTime ("2026-12-11T04:35:02.1234567Z", UTC) as a SystemTime.
pub fn utc_time(text: &str) -> Option<SystemTime> {
    let (date, clock) = text.strip_suffix('Z')?.split_once('T')?;
    let (hms, fraction) = clock.split_once('.').unwrap_or((clock, ""));
    let numbers = |s: &str, sep: char| -> Option<Vec<i64>> {
        s.split(sep).map(|n| n.parse().ok().filter(|_| n.bytes().all(|b| b.is_ascii_digit()))).collect()
    };
    let (date, hms) = (numbers(date, '-')?, numbers(hms, ':')?);
    let ([y, m, d], [h, mi, s]) = (<[i64; 3]>::try_from(date).ok()?, <[i64; 3]>::try_from(hms).ok()?);
    if !(1..=12).contains(&m) || !(1..=31).contains(&d) || h > 23 || mi > 59 || s > 60 {
        return None;
    }
    if !fraction.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let nanos: u32 = format!("{fraction:0<9}")[..9].parse().ok()?;
    let secs = u64::try_from(mailbox::days_from_civil(y, m, d) * 86400 + h * 3600 + mi * 60 + s).ok()?;
    Some(SystemTime::UNIX_EPOCH + Duration::new(secs, nanos))
}

/// `t` as the local "YYYY-MM-DD HH:MM", for messages.
pub fn shown_time(t: SystemTime) -> String {
    let secs = win::to_local(t).duration_since(SystemTime::UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0);
    let (y, m, d) = mailbox::civil(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}", s / 3600, s / 60 % 60)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn event_times_and_dates() {
        const UNIX_EPOCH: SystemTime = SystemTime::UNIX_EPOCH;
        assert_eq!(utc_time("1970-01-01T00:00:00Z"), Some(UNIX_EPOCH));
        assert_eq!(utc_time("2026-12-11T04:35:02.5Z"), Some(UNIX_EPOCH + Duration::new(1_796_963_702, 500_000_000)));
        for bad in [
            "2026-13-01T00:00:00Z",
            "2026-12-11 04:35:02Z",
            "2026-12-11T04:35:02",
            "2026-12-11T04:35:02.1a3Z",
            "2026-12-11T04:35Z",
            "-2026-12-11T04:35:02Z",
            "1969-12-31T23:59:59Z",
        ] {
            assert_eq!(utc_time(bad), None, "{bad}");
        }
    }

    #[test]
    fn the_record_lists_its_texts() {
        let record = json!({"clients": ["codex", 3, null, "claude"], "blenders": "C:\\b.exe", "version": "0.2.0"});
        let mut record = record.as_object().unwrap().clone();
        assert_eq!(listed(&record, "clients"), ["codex", "claude"]);
        assert_eq!(listed(&record, "blenders"), Vec::<String>::new()); // not a list
        assert_eq!(listed(&record, "missing"), Vec::<String>::new());
        add_listed(&mut record, "clients", ["dsh".to_string(), "codex".to_string()]);
        assert_eq!(listed(&record, "clients"), ["claude", "codex", "dsh"]);
    }

    /// A folder with `dst`, and the names a [`replace`] uses beside it; what the folder holds: (name, text).
    fn place(label: &str) -> (PathBuf, [PathBuf; 3], impl Fn() -> Vec<(String, String)>) {
        let folder = crate::tests::temp(label);
        let names = ["dst", "new", "old"].map(|name| folder.join(name));
        let there = folder.clone();
        let look = move || {
            let mut found: Vec<(String, String)> = fs::read_dir(&there)
                .unwrap()
                .map(|e| e.unwrap())
                .map(|e| (e.file_name().into_string().unwrap(), fs::read_to_string(e.path()).unwrap_or_default()))
                .collect();
            found.sort();
            found
        };
        (folder, names, look)
    }

    fn holds(name: &str, text: &str) -> Vec<(String, String)> {
        vec![(name.to_string(), text.to_string())]
    }

    #[test]
    fn a_replaced_file_is_the_old_or_the_new_one() {
        let (folder, [dst, new, old], look) = place("replace");
        let full = || io::Error::from(io::ErrorKind::StorageFull);
        let half = |path: &Path| fs::write(path, "ha").and(Err(full()));
        // nothing there yet: a failed copy leaves nothing
        assert_eq!(replace(&dst, &new, &old, half).unwrap_err().kind(), io::ErrorKind::StorageFull);
        assert_eq!(look(), []);
        assert!(!replace(&dst, &new, &old, |path| fs::write(path, "1")).unwrap());
        assert_eq!(look(), holds("dst", "1"));
        assert!(replace(&dst, &new, &old, half).is_err());
        assert_eq!(look(), holds("dst", "1"));
        // the new one is gone when it is to get its name (a virus scanner took it): the old one comes back
        assert!(replace(&dst, &new, &old, |path| fs::write(path, "2").and_then(|()| fs::remove_file(path))).is_err());
        assert_eq!(look(), holds("dst", "1"));
        // what a run left that ended between the two renames
        fs::rename(&dst, &old).unwrap();
        fs::write(&new, "ha").unwrap();
        assert!(replace(&dst, &new, &old, half).is_err());
        assert_eq!(look(), holds("dst", "1"));
        fs::rename(&dst, &old).unwrap();
        assert!(!replace(&dst, &new, &old, |path| fs::write(path, "2")).unwrap());
        assert_eq!(look(), holds("dst", "2"));
        // folders too
        fs::remove_file(&dst).unwrap();
        for part in ["a", "b"] {
            let make = |to: &Path| fs::create_dir(to).and_then(|()| fs::write(to.join(part), ""));
            assert!(!replace(&dst, &new, &old, make).unwrap());
            assert!(look().len() == 1 && fs::read_dir(&dst).unwrap().count() == 1 && dst.join(part).is_file());
        }
        fs::remove_dir_all(folder).unwrap();
    }

    /// What a virus scanner does with a file that was just written, for a moment and for good.
    #[cfg(windows)]
    #[test]
    fn a_file_held_for_a_moment_is_waited_for() {
        use std::os::windows::fs::OpenOptionsExt;
        let (folder, [dst, new, old], look) = place("held");
        fs::write(&dst, "1").unwrap();
        for (held_ms, done) in [(300, true), (5000, false)] {
            let release = std::cell::RefCell::new(None);
            let result = replace(&dst, &new, &old, |path| {
                fs::write(path, "2")?;
                let held = fs::File::options().read(true).share_mode(0).open(path)?;
                let (word, wait) = std::sync::mpsc::channel::<()>();
                let holder = std::thread::spawn(move || {
                    let _ = wait.recv_timeout(Duration::from_millis(held_ms));
                    drop(held);
                });
                *release.borrow_mut() = Some((word, holder));
                Ok(())
            });
            let (word, holder) = release.take().unwrap();
            drop(word);
            holder.join().unwrap();
            assert_eq!(result.is_ok(), done, "{result:?}");
            assert_eq!(fs::read_to_string(&dst).unwrap(), if done { "2" } else { "1" });
            assert!(!old.exists());
            fs::write(&dst, "1").unwrap();
        }
        fs::remove_file(new).unwrap(); // still held when it was to go
        assert_eq!(look(), holds("dst", "1"));
        fs::remove_dir_all(folder).unwrap();
    }

    #[cfg(windows)]
    #[test]
    fn paths_normalise_as_ntpath() {
        assert_eq!(normpath(r"C:/a/./b/../c\"), r"C:\a\c");
        assert_eq!(normpath(r"\\srv\share\x\..\y"), r"\\srv\share\y");
        assert!(same_path(r"C:\A\b", "c:/a/B/"));
    }

    #[test]
    fn inside_a_folder_is_not_beside_it() {
        let root = Path::new("content");
        assert!(inside("content", root) && inside(&show(&root.join("Scripts")), root));
        assert!(!inside("content2", root) && !inside("other", root));
    }
}
