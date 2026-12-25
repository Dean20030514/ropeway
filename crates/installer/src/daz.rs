// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Daz Studio's side: the DAZ Scripts in its first content directory and the plugin in its `plugins` folder, and what
//! was installed there before them.

use crate::env::{Env, copyfile, inside, normcase, normpath, remove_if_there, show};
use crate::report::{At, Refused, Skipped, Step, refused, skipped};
use crate::text::truthy;
use serde_json::{Map, Value, json};
use std::collections::BTreeSet;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};

pub const DLL: &str = "dsp_Ropeway.dll";
/// The two plugins it replaced, Ferry's and DazBlenderMCP's: Daz Studio cannot have them beside it, they register the
/// same actions and answer the same requests.
pub const OLD_DLLS: [&str; 2] = ["dsp_DazBlenderBridge.dll", "dsp_DazBlenderMCP.dll"];
/// The hidden command this program starts itself with as administrator, for these three DLLs alone:
/// `__plugins <folder> [<DLL to copy>]`.
pub const AS_ADMIN: &str = "__plugins";
const ERROR_INVALID_PARAMETER: i32 = 87;

/// Where the scripts go under a content directory: Scripts/Ropeway.
pub fn scripts_rel() -> PathBuf {
    Path::new("Scripts").join("Ropeway")
}

/// The DLL in a package.
pub fn package_plugin(package: &Path) -> PathBuf {
    package.join("daz").join(DLL)
}

fn sha256(path: &Path) -> Step<String> {
    sha256::file(path).at(path)
}

/// Whether both are there with the same contents.
pub fn same(a: &Path, b: &Path) -> bool {
    matches!((sha256::file(a), sha256::file(b)), (Ok(x), Ok(y)) if x == y)
}

// ---- the scripts ----------------------------------------------------------------------------------------------------

/// Daz Studio's content directories in its order (its first one gets the scripts): --content-dir, else its settings,
/// else its two default libraries.
pub fn content_dirs(env: &Env) -> Vec<PathBuf> {
    if !env.content_dirs.is_empty() || env.sandbox {
        return env.content_dirs.clone();
    }
    let settings = env.world.daz_settings();
    let numbered = |name: &str| -> Option<u32> {
        let n = name.strip_prefix("ContentDir")?;
        n.bytes().all(|b| b.is_ascii_digit()).then(|| n.parse().ok())?
    };
    let mut dirs: Vec<(u32, &String)> =
        settings.iter().filter(|(_, v)| !v.is_empty()).filter_map(|(k, v)| Some((numbered(k)?, v))).collect();
    dirs.sort();
    if !dirs.is_empty() {
        return dirs.into_iter().map(|(_, v)| PathBuf::from(normpath(v))).collect();
    }
    let public = env.var("PUBLIC").unwrap_or(r"C:\Users\Public");
    let documents = env.home.join("Documents");
    vec![
        documents.join("DAZ 3D").join("Studio").join("My Library"),
        Path::new(public).join("Documents").join("My DAZ 3D Library"),
    ]
}

/// The content directory the scripts go into: the first given, else Daz Studio's first that is there.
pub fn content_dir(env: &Env) -> Step<PathBuf> {
    env.content_redirected()?;
    let given = env.content_dirs.first().cloned();
    match given.or_else(|| content_dirs(env).into_iter().find(|d| d.is_dir())) {
        Some(dir) => Ok(dir),
        None => skipped(
            "没有找到 DAZ Studio 的内容目录（先运行一次 DAZ Studio）；也可以把发布包的 Content 文件夹手动复制进一个内容目录",
        ),
    }
}

/// (file name, sha256) of each file of the package's Content/Scripts/Ropeway, by name.
pub fn package_scripts(package: &Path) -> Step<Vec<(String, String)>> {
    let folder = package.join("Content").join(scripts_rel());
    if !folder.is_dir() {
        return refused(format!("发布包里没有 {}", show(&Path::new("Content").join(scripts_rel()))));
    }
    let mut names = Vec::new();
    for entry in fs::read_dir(&folder).at(&folder)? {
        let entry = entry.at(&folder)?;
        if entry.path().is_file() {
            names.push(entry.file_name().to_string_lossy().into_owned());
        }
    }
    names.sort();
    names.into_iter().map(|name| Ok((name.clone(), sha256(&folder.join(&name))?))).collect()
}

/// One recorded install of the scripts: its folder and (file name, sha256) of the files put there, in record order.
/// Ferry's install.json has the same form.
pub struct Scripts {
    pub folder: String,
    pub files: Vec<(String, String)>,
}

impl Scripts {
    pub fn read(value: &Value) -> Step<Scripts> {
        let Some(folder) = value.get("folder").and_then(Value::as_str) else {
            return refused("安装记录坏了：有一条脚本记录没有 folder");
        };
        let files = value.get("files").and_then(Value::as_object).into_iter().flatten();
        let files = files.map(|(k, v)| (k.clone(), v.as_str().unwrap_or_default().to_string())).collect();
        Ok(Scripts { folder: folder.to_string(), files })
    }

    /// Those of a record: the present ones, then the earlier ones elsewhere.
    pub fn all(record: &Map<String, Value>) -> Step<Vec<Scripts>> {
        let old = record.get("old_scripts").and_then(Value::as_array).into_iter().flatten();
        record.get("scripts").into_iter().chain(old).filter(|v| truthy(v)).map(Scripts::read).collect()
    }

    /// The names of the files that are not there, and of those that were changed since.
    pub fn compare(&self) -> (Vec<&str>, Vec<&str>) {
        let (mut missing, mut changed) = (Vec::new(), Vec::new());
        for (name, digest) in &self.files {
            match sha256::file(&Path::new(&self.folder).join(name)) {
                Err(_) => missing.push(name.as_str()),
                Ok(d) if d != *digest => changed.push(name.as_str()),
                Ok(_) => {}
            }
        }
        (missing, changed)
    }

    /// Whether one of its files is there unchanged: what [`Scripts::remove`] takes away.
    pub fn left(&self) -> bool {
        let (missing, changed) = self.compare();
        missing.len() + changed.len() < self.files.len()
    }

    /// Removes the files that are unchanged, then the folder when nothing else is in it; (removed, notes on the ones
    /// kept).
    pub fn remove(&self) -> Step<(usize, Vec<String>)> {
        let folder = Path::new(&self.folder);
        let (removed, mut kept) = remove_files(folder, &self.files)?;
        let empty = fs::remove_dir(folder).is_ok() || !fs::read_dir(folder).is_ok_and(|mut d| d.next().is_some());
        if !empty {
            kept.push(format!("{} 里还有别的文件，文件夹留着", self.folder));
        }
        Ok((removed, kept))
    }
}

/// The files of the install `before` that the new release's `files` lack. Names are compared as Windows compares them,
/// so a file the new release spells differently is not taken for one.
fn only_before(before: Scripts, files: &[(String, String)]) -> Scripts {
    let new: BTreeSet<String> = files.iter().map(|(n, _)| normcase(n)).collect();
    let gone = before.files.into_iter().filter(|(n, _)| !new.contains(&normcase(n))).collect();
    Scripts { folder: before.folder, files: gone }
}

/// Whether installing `files` into `dest` changes a file there: only then must Daz Studio be closed.
fn scripts_change(dest: &Path, files: &[(String, String)], record: &Map<String, Value>) -> bool {
    let new = Scripts { folder: show(dest), files: files.to_vec() };
    let (missing, changed) = new.compare();
    let gone = || match record.get("scripts").filter(|v| truthy(v)).map(Scripts::read) {
        Some(Ok(before)) => normcase(&before.folder) == normcase(&show(dest)) && only_before(before, files).left(),
        _ => false,
    };
    !missing.is_empty() || !changed.is_empty() || gone()
}

/// Whether [`install_scripts`] will change a file (false when it cannot do anything).
pub fn scripts_to_install(env: &Env, package: &Path, record: &Map<String, Value>) -> bool {
    let (Ok(files), Ok(root)) = (package_scripts(package), content_dir(env)) else { return false };
    scripts_change(&root.join(scripts_rel()), &files, record)
}

pub fn install_scripts(env: &Env, package: &Path, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let files = package_scripts(package)?;
    let dest = content_dir(env)?.join(scripts_rel());
    if scripts_change(&dest, &files, record) {
        env.daz_closed()?;
        fs::create_dir_all(&dest).at(&dest)?;
        let from = package.join("Content").join(scripts_rel());
        for (name, _) in &files {
            copyfile(&from.join(name), &dest.join(name)).at(&dest.join(name))?;
        }
        let mut wrong = Vec::new();
        for (name, digest) in &files {
            if sha256(&dest.join(name))? != *digest {
                wrong.push(name.as_str());
            }
        }
        if !wrong.is_empty() {
            return refused(format!("这些脚本没有复制好：{}", wrong.join(", ")));
        }
    }
    let mut notes = vec![format!("{}（{} 个文件）", show(&dest), files.len())];
    if let Some(old) = record.get("scripts").filter(|v| truthy(v)).cloned() {
        let before = Scripts::read(&old)?;
        if normcase(&before.folder) != normcase(&show(&dest)) {
            // an earlier install elsewhere: uninstall cleans it too
            let mut list = record.get("old_scripts").and_then(Value::as_array).cloned().unwrap_or_default();
            list.push(old);
            record.insert("old_scripts".into(), Value::Array(list));
        } else {
            // the release before, here: what only it had goes too, while unchanged (Ferry's candidate 14)
            let (removed, kept) = remove_files(&dest, &only_before(before, &files).files)?;
            if removed > 0 {
                notes.push(format!("删除上一版独有的 {removed} 个文件"));
            }
            notes.extend(kept);
        }
    }
    let listed: Map<String, Value> = files.into_iter().map(|(n, d)| (n, Value::from(d))).collect();
    record.insert("scripts".into(), json!({"folder": show(&dest), "files": listed}));
    Ok(notes)
}

/// A name of the record that stays inside its folder: one plain file name.
fn plain_name(name: &str) -> bool {
    !name.is_empty() && name != "." && name != ".." && !name.contains(['/', '\\', ':'])
}

/// Removes the files of `files` under `folder` that are unchanged; (how many, notes on the ones kept).
fn remove_files(folder: &Path, files: &[(String, String)]) -> Step<(usize, Vec<String>)> {
    let mut files = files.to_vec();
    files.sort();
    let (mut removed, mut kept) = (0, Vec::new());
    for (name, digest) in files {
        let path = folder.join(&name);
        if !plain_name(&name) || !path.is_file() {
            continue;
        }
        if sha256(&path)? != digest {
            kept.push(format!("{}（装好后被改过，留着）", show(&path)));
            continue;
        }
        fs::remove_file(&path).at(&path)?;
        removed += 1;
    }
    Ok((removed, kept))
}

/// The scripts `record` lists (ours, or Ferry's), all of them where this run may remove them.
fn removable(env: &Env, record: &Map<String, Value>) -> Step<Vec<Scripts>> {
    let entries = Scripts::all(record)?;
    if entries.is_empty() {
        return Ok(entries);
    }
    env.content_redirected()?;
    let known = |e: &Scripts| env.content_dirs.is_empty() || env.content_dirs.iter().any(|d| inside(&e.folder, d));
    if let Some(e) = entries.iter().find(|e| !known(e)) {
        return refused(format!("安装记录里的脚本文件夹 {} 不在 --content-dir 下，没有删除", e.folder));
    }
    Ok(entries)
}

/// Whether [`uninstall_scripts`] will remove a file (false when it cannot do anything).
pub fn scripts_to_remove(env: &Env, record: &Map<String, Value>) -> bool {
    removable(env, record).is_ok_and(|entries| entries.iter().any(Scripts::left))
}

/// Removes the scripts `record` lists and takes them out of it.
pub fn uninstall_scripts(env: &Env, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let entries = removable(env, record)?;
    if entries.is_empty() {
        return Ok(vec!["没有安装记录，没有删任何脚本".into()]);
    }
    if entries.iter().any(Scripts::left) {
        env.daz_closed()?;
    }
    let mut notes = Vec::new();
    for e in &entries {
        let (removed, kept) = e.remove()?;
        notes.push(format!("删除 {removed} 个文件（{}）", e.folder));
        notes.extend(kept);
    }
    record.shift_remove("scripts");
    record.shift_remove("old_scripts");
    Ok(notes)
}

// ---- the plugin -----------------------------------------------------------------------------------------------------

/// Daz Studio's `plugins` folder: --daz-plugins, else the one of --daz-dir, of its settings or of its usual place;
/// skipped when there is no Daz Studio (a --daz-plugins that is not there stands for that).
pub fn plugins(env: &Env) -> Step<PathBuf> {
    env.plugins_redirected()?;
    let none = |root: &Path| skipped(format!("没有找到 DAZ Studio 6（{}）；装在别处时用 --daz-dir 指定", show(root)));
    if let Some(dir) = &env.daz_plugins {
        return if dir.is_dir() { Ok(dir.clone()) } else { none(dir) };
    }
    let registered = || env.world.daz_settings().get("InstallPath-64").filter(|v| !v.is_empty()).map(|p| normpath(p));
    let root = env
        .daz_dir
        .clone()
        .or_else(|| registered().map(PathBuf::from))
        .unwrap_or_else(|| env.program_files.join("DAZ 3D").join("DAZStudio6"));
    if !root.join("DAZStudio.exe").is_file() {
        return none(&root);
    }
    Ok(root.join("plugins"))
}

/// The plugins ours replaced that are still in `plugins`.
pub fn old_plugins(plugins: &Path) -> Vec<&'static str> {
    OLD_DLLS.into_iter().filter(|name| plugins.join(name).is_file()).collect()
}

/// Our plugin and those, as far as they are in `plugins`.
fn all_plugins(plugins: &Path) -> Vec<&'static str> {
    let ours = plugins.join(DLL).is_file().then_some(DLL);
    ours.into_iter().chain(old_plugins(plugins)).collect()
}

/// Whether [`install_plugin`] will change a file (false when it cannot do anything).
pub fn plugin_to_install(env: &Env, package: &Path) -> bool {
    let src = package_plugin(package);
    src.is_file() && plugins(env).is_ok_and(|p| !old_plugins(&p).is_empty() || !same(&p.join(DLL), &src))
}

/// Whether [`uninstall_plugin`] will remove a file (false when it cannot do anything).
pub fn plugin_to_remove(env: &Env) -> bool {
    plugins(env).is_ok_and(|p| !all_plugins(&p).is_empty())
}

/// In `plugins`: takes the plugins of `gone` away, then puts `src` there as ours. The old ones go first: a Daz Studio
/// started in between never sees both.
fn change(plugins: &Path, src: Option<&Path>, gone: &[&str]) -> io::Result<()> {
    for name in gone {
        remove_if_there(&plugins.join(name))?;
    }
    match src {
        Some(src) => copyfile(src, &plugins.join(DLL)),
        None => Ok(()),
    }
}

/// `__plugins <folder> [<DLL to copy>]`, run as administrator: what [`change`] does, for our three DLLs alone. The exit
/// code is Windows' error code.
pub fn as_admin(args: &[String]) -> i32 {
    let (folder, src) = match args {
        [folder] => (Path::new(folder), None),
        [folder, src] => (Path::new(folder), Some(Path::new(src))),
        _ => return ERROR_INVALID_PARAMETER,
    };
    let ours = |p: &Path| p.is_absolute() && p.file_name().is_some_and(|n| n.eq_ignore_ascii_case(DLL));
    let plugins = folder.is_absolute() && folder.file_name().is_some_and(|n| n.eq_ignore_ascii_case("plugins"));
    if !plugins || src.is_some_and(|s| !ours(s)) {
        return ERROR_INVALID_PARAMETER;
    }
    let gone: Vec<&str> = if src.is_some() { OLD_DLLS.to_vec() } else { [&[DLL], &OLD_DLLS[..]].concat() };
    match change(folder, src, &gone) {
        Ok(()) => 0,
        Err(e) => e.raw_os_error().filter(|c| *c != 0).unwrap_or(1),
    }
}

/// Does [`change`], as administrator when Windows wants that, and looks at the result on disk.
fn change_checked(env: &Env, plugins: &Path, src: Option<&Path>) -> Step<()> {
    let gone: Vec<&str> = if src.is_some() { OLD_DLLS.to_vec() } else { [&[DLL], &OLD_DLLS[..]].concat() };
    let there = |names: &[&str]| -> Vec<String> {
        names.iter().map(|n| plugins.join(n)).filter(|p| p.is_file()).map(|p| show(&p)).collect()
    };
    env.daz_closed()?;
    let mut why = String::new();
    if let Err(e) = change(plugins, src, &gone) {
        if e.kind() != io::ErrorKind::PermissionDenied {
            env.daz_closed()?;
            return Err(Refused(format!("{}：{e}", show(plugins))));
        }
        let args: Vec<String> = [AS_ADMIN.to_string(), show(plugins)].into_iter().chain(src.map(show)).collect();
        match env.world.elevate(&args) {
            Ok(Some(0)) => {}
            Ok(Some(code)) => why = format!("（{}）", io::Error::from_raw_os_error(code as i32)),
            Ok(None) => return refused("没有得到管理员权限（UAC 被拒绝），插件没有改动"),
            Err(code) => {
                let text = win::error_text(code);
                return refused(format!("没能弹出 UAC 请求管理员权限（Windows 错误 {code}：{text}），插件没有改动"));
            }
        }
    }
    let left = there(&gone);
    let missing = src.is_some_and(|src| !same(src, &plugins.join(DLL)));
    if left.is_empty() && !missing {
        return Ok(());
    }
    // a Daz Studio that started after the first look (while the UAC prompt was up, a sibling project's test instance
    // too) has the DLLs loaded, and a loaded DLL refuses both, to an administrator as well: then it is for later
    env.daz_closed()?;
    if missing {
        return refused(format!("插件没有复制到 {}{why}", show(&plugins.join(DLL))));
    }
    refused(format!("{} 没有删掉{why}", left.join("、")))
}

/// Puts the package's plugin into Daz Studio and takes the two it replaced away.
pub fn install_plugin(env: &Env, package: &Path, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let src = package_plugin(package);
    if !src.is_file() {
        return refused(format!("发布包里没有 {}", show(&Path::new("daz").join(DLL))));
    }
    let plugins = plugins(env)?;
    let (dst, old) = (plugins.join(DLL), old_plugins(&plugins));
    record.insert("plugin".into(), Value::from(show(&dst)));
    if old.is_empty() && same(&dst, &src) {
        return Ok(vec![format!("{} 已是这个版本", show(&dst))]);
    }
    change_checked(env, &plugins, Some(&src))?;
    let mut notes = vec![format!("{}（DAZ Studio 下次启动时加载）", show(&dst))];
    if !old.is_empty() {
        notes.push(format!("删除旧插件 {}", old.join("、")));
    }
    Ok(notes)
}

/// Takes our plugin away, and the two it replaced. Without a Daz Studio it is done too, unless the DLL we recorded is
/// still there: a skipped step keeps our own files as well, and this one could never be done later.
pub fn uninstall_plugin(env: &Env, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let recorded = record.get("plugin").and_then(Value::as_str).is_some_and(|dll| Path::new(dll).is_file());
    let plugins = match plugins(env) {
        Err(Skipped(why)) if !recorded => {
            record.shift_remove("plugin");
            return Ok(vec![why]);
        }
        found => found?,
    };
    let there = all_plugins(&plugins);
    if !there.is_empty() {
        change_checked(env, &plugins, None)?;
    }
    record.shift_remove("plugin");
    Ok(there.into_iter().map(|name| show(&plugins.join(name))).collect())
}
