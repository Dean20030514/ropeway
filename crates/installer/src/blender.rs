// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The extension `ropeway` in every Blender from 5.2 on, and moving there from the two extensions it replaced: each
//! step runs in a background Blender of its own, which loads and saves the user's preferences.

use crate::env::{Env, add_listed, listed, show};
use crate::report::{At, Kind, Refused, Report, Step, refused, skipped};
use crate::text;
use crate::world::{Ran, STATE, STORE_BLENDER};
use serde_json::{Map, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

pub const EXT_ID: &str = "ropeway";
/// The two extensions it replaced (blender/ropeway/__init__.py OLD_EXTENSIONS): (id, the name the user knows)
pub const OLD_EXTENSIONS: [(&str, &str); 2] = [("dbb_bridge", "Ferry"), ("dazblender_mcp", "DazBlenderMCP")];
const MIN_VERSION: (u32, u32) = (5, 2);

pub type Version = (u32, u32);
pub type Blenders = Vec<(Version, PathBuf)>;

/// What a Blender runs to say how things are in its profile: our extension (installed, enabled, loaded: its module
/// imported at startup, not when its compiled module was blocked) and the ones it replaced, in any repository, enabled
/// or only installed.
const STATE_SCRIPT: &str = r#"
import addon_utils, bpy, json, os, tomllib
extensions = bpy.utils.user_resource('EXTENSIONS')
d = os.path.join(extensions, 'user_default')
def version(folder):
    try:
        with open(os.path.join(folder, 'blender_manifest.toml'), 'rb') as f:
            return str(tomllib.load(f).get('version'))
    except (OSError, ValueError):
        return None
def installed(repo, name):
    return os.path.isfile(os.path.join(extensions, repo, name, 'blender_manifest.toml'))
key, old = 'bl_ext.user_default.ropeway', ('dbb_bridge', 'dazblender_mcp')
addons = list(bpy.context.preferences.addons.keys())
repos = sorted(os.listdir(extensions)) if os.path.isdir(extensions) else []
found = {(k.split('.')[1] if k.count('.') == 2 else '', k.rpartition('.')[2]): True
         for k in addons if k.rpartition('.')[2] in old}
for repo in repos:
    for name in old:
        if installed(repo, name):
            found.setdefault((repo, name), False)
data = os.path.join(extensions, '.user', 'user_default', 'ropeway')
print('ROPEWAY-STATE ' + json.dumps({
    'enabled': key in addons, 'installed': installed('user_default', 'ropeway'),
    'loaded': bool(addon_utils.check(key)[1]), 'version': version(os.path.join(d, 'ropeway')), 'folder': d,
    'user_data': data if os.path.isdir(data) else '',
    'old': [{'repo': r, 'id': i, 'enabled': e} for (r, i), e in found.items()]}))
"#;

/// Copies the preferences the user set in an old extension that is enabled (only then can they be read) to ours,
/// where ours has none yet, and saves them. The names are the same in all three.
const PREFERENCES_SCRIPT: &str = r#"
import bpy, json
addons = bpy.context.preferences.addons
ours, moved = addons['bl_ext.user_default.ropeway'].preferences, []
for key in addons.keys():
    if key.rpartition('.')[2] in ('dbb_bridge', 'dazblender_mcp'):
        old = addons[key].preferences
        for name in ('content_dir', 'listen_for_daz', 'listen_for_ai'):
            if old is not None and name in old.bl_rna.properties and old.is_property_set(name) \
                    and not ours.is_property_set(name):
                setattr(ours, name, getattr(old, name))
                moved.append(name)
if moved:
    bpy.ops.wm.save_userpref()
print('ROPEWAY-STATE ' + json.dumps({'moved': moved}))
"#;

/// `script` as one argument for `--python-expr`.
fn expression(script: &str) -> String {
    format!("exec({})", text::quote(script))
}

/// (major, minor) from the version folder next to blender.exe, or None.
fn version_of(exe: &Path) -> Option<Version> {
    let version = |name: &str| {
        let (a, b) = name.split_once('.')?;
        let digits = |s: &str| !s.is_empty() && s.bytes().all(|c| c.is_ascii_digit());
        if digits(a) && digits(b) { Some((a.parse().ok()?, b.parse().ok()?)) } else { None }
    };
    fs::read_dir(exe.parent()?)
        .ok()?
        .filter_map(Result::ok)
        .filter(|e| e.path().is_dir())
        .filter_map(|e| version(&e.file_name().to_string_lossy()))
        .max()
}

/// The blender.exe beside the launcher that `command` starts (`World::blender_commands`).
fn registered_exe(command: &str) -> Option<PathBuf> {
    let launcher = match command.strip_prefix('"') {
        Some(quoted) => quoted.split('"').next(),
        None => command.split_whitespace().next(),
    };
    Some(Path::new(launcher?).with_file_name("blender.exe"))
}

/// The blender.exe in each of Steam's libraries: its own folder, and the ones `libraryfolders.vdf` lists, a line
/// `"path"  "<folder>"` each, with two backslashes for one.
fn steam_exes(steam: &Path) -> Vec<PathBuf> {
    let list = fs::read_to_string(steam.join("steamapps").join("libraryfolders.vdf")).unwrap_or_default();
    let path = |line: &str| {
        let value = line.trim().strip_prefix("\"path\"")?.trim().strip_prefix('"')?.strip_suffix('"')?;
        Some(PathBuf::from(value.replace("\\\\", "\\")))
    };
    let libraries = [steam.to_path_buf()].into_iter().chain(list.lines().filter_map(path));
    libraries.map(|l| l.join("steamapps").join("common").join("Blender").join("blender.exe")).collect()
}

/// Whether `path` is in the folder Windows keeps the Microsoft Store's programs in: starting one there is refused.
fn in_store(path: &str) -> bool {
    path.split(['/', '\\']).any(|part| part.eq_ignore_ascii_case("WindowsApps"))
}

/// The version in the full name of a Blender package from the Microsoft Store, or in a path with it.
fn store_version(name: &str) -> Option<Version> {
    let package = name.split(['/', '\\']).find(|part| part.starts_with(STORE_BLENDER))?;
    let mut numbers = package.split('_').nth(1)?.split('.');
    Some((numbers.next()?.parse().ok()?, numbers.next()?.parse().ok()?))
}

/// The names of the Blenders from the Microsoft Store, from 5.2 on: the ones `given`, else the installed ones. We can
/// neither start one nor read what it prints, so nothing is installed into it; [`store_note`] says what to do.
pub fn store(env: &Env, given: &[String]) -> String {
    let versions: BTreeSet<Option<Version>> = if given.is_empty() {
        env.world.store_blenders().iter().filter_map(|name| store_version(name)).map(Some).collect()
    } else {
        given.iter().filter(|path| in_store(path)).map(|path| store_version(path)).collect()
    };
    let new = versions.into_iter().filter(|v| v.is_none_or(|v| v >= MIN_VERSION));
    new.map(|v| v.map_or("Blender".to_string(), label)).collect::<Vec<_>>().join("、")
}

/// The line about the Store's Blenders `names` ([`store`]), when there are any, and what to do about them.
pub fn store_note(report: &mut Report, names: &str, package: &Path) {
    if names.is_empty() {
        return;
    }
    let zip = package_zip(package).map_or(format!("发布包里的 blender\\{EXT_ID}-<版本>.zip"), |zip| show(&zip));
    report.add(
        Kind::Note,
        format!("微软商店版的 {names}：安装程序运行不了它，也检查不了；扩展要自己装。两种办法选一种："),
        &[
            format!("在它的 编辑 > 偏好设置 > 获取扩展 里，点右上角的下拉箭头 > 从磁盘安装...，选 {zip}"),
            "换成从 blender.org 下载的 Blender，再运行一次安装程序".to_string(),
        ],
    );
}

/// [(version, blender.exe)], one per version from 5.2 on (a version has one profile): the ones `given`, else those
/// under Program Files, the ones registered with Windows, Steam's and the `recorded` ones; never one from the Microsoft
/// Store. A version found twice keeps the one in the folder named "Blender X.Y".
pub fn find(env: &Env, given: &[String], recorded: &[String]) -> Blenders {
    let mut exes: Vec<PathBuf> = given.iter().map(PathBuf::from).collect();
    if given.is_empty() {
        let root = env.program_files.join("Blender Foundation");
        let folders = fs::read_dir(&root).into_iter().flatten().filter_map(Result::ok);
        exes = folders
            .filter(|e| !e.file_name().to_string_lossy().starts_with('.'))
            .map(|e| root.join(e.file_name()).join("blender.exe"))
            .collect();
        exes.sort();
        exes.extend(env.world.blender_commands().iter().filter_map(|command| registered_exe(command)));
        exes.extend(env.world.steam().iter().flat_map(|steam| steam_exes(steam)));
        exes.extend(recorded.iter().map(PathBuf::from));
        exes.retain(|exe| exe.is_file());
    }
    exes.retain(|exe| !in_store(&show(exe)));
    let mut found: BTreeMap<Version, PathBuf> = BTreeMap::new();
    for exe in exes {
        let Some(v) = version_of(&exe).filter(|v| *v >= MIN_VERSION) else { continue };
        let named = exe.parent().and_then(Path::file_name).is_some_and(|n| n.to_string_lossy() == label(v));
        if !found.contains_key(&v) || named {
            found.insert(v, exe);
        }
    }
    found.into_iter().collect()
}

pub fn label(v: Version) -> String {
    format!("Blender {}.{}", v.0, v.1)
}

/// An extension ours replaced, in a Blender's profile.
#[derive(Debug, PartialEq)]
pub struct Old {
    pub repo: String,
    pub id: String,
    pub enabled: bool,
}

impl Old {
    /// The name the user knows.
    pub fn name(&self) -> &str {
        OLD_EXTENSIONS.iter().find(|(id, _)| *id == self.id).map_or(self.id.as_str(), |(_, name)| name)
    }
}

/// What a Blender says about its profile (STATE_SCRIPT).
#[derive(Debug, Default)]
pub struct State {
    pub enabled: bool,
    pub installed: bool,
    pub loaded: bool,
    pub version: String,
    pub folder: String,
    pub user_data: String,
    pub old: Vec<Old>,
    /// as it was printed
    pub shown: String,
}

impl State {
    fn has_user_data(&self) -> bool {
        !self.user_data.is_empty() && Path::new(&self.user_data).is_dir()
    }

    /// Whether there is something of ours, or of the ones it replaced, to remove.
    fn something(&self) -> bool {
        self.installed || !self.old.is_empty() || self.has_user_data()
    }
}

/// The JSON a script of ours printed in a background Blender with the user's preferences.
fn ask(env: &Env, v: Version, exe: &Path, script: &str) -> Step<Value> {
    // without --factory-startup: the preferences say whether an extension is enabled
    let args = ["--background".to_string(), "--python-expr".into(), expression(script)];
    let r = env.world.run(exe, &args, &env.blender_environ(v)?, Duration::from_secs(180)).at(exe)?;
    match r.stdout.lines().find_map(|line| line.strip_prefix(STATE)) {
        Some(state) => serde_json::from_str(state).map_err(|e| Refused(format!("{} 的扩展状态：{e}", label(v)))),
        None => refused(format!("读不到 {} 的扩展状态：{}", label(v), r.tail(600))),
    }
}

pub fn state(env: &Env, v: Version, exe: &Path) -> Step<State> {
    let state = ask(env, v, exe, STATE_SCRIPT)?;
    let flag = |of: &Value, k: &str| of.get(k).is_some_and(text::truthy);
    let words = |of: &Value, k: &str| of.get(k).and_then(Value::as_str).unwrap_or_default().to_string();
    let old = state["old"].as_array().into_iter().flatten();
    Ok(State {
        enabled: flag(&state, "enabled"),
        installed: flag(&state, "installed"),
        loaded: flag(&state, "loaded"),
        version: words(&state, "version"),
        folder: words(&state, "folder"),
        user_data: words(&state, "user_data"),
        old: old.map(|o| Old { repo: words(o, "repo"), id: words(o, "id"), enabled: flag(o, "enabled") }).collect(),
        shown: state.to_string(),
    })
}

/// `blender --background --command extension <args>` in that Blender's profile.
fn extension(env: &Env, v: Version, exe: &Path, args: &[&str]) -> Step<Ran> {
    let args: Vec<String> =
        ["--background", "--command", "extension"].iter().chain(args).map(|a| a.to_string()).collect();
    env.world.run(exe, &args, &env.blender_environ(v)?, Duration::from_secs(300)).at(exe)
}

/// The names of `old`, each once.
pub fn names(old: &[Old]) -> String {
    let mut names: Vec<&str> = old.iter().map(Old::name).collect();
    names.dedup();
    names.join("、")
}

/// The extension zip of the package (`blender\ropeway-*.zip`, the last by name).
pub fn package_zip(package: &Path) -> Option<PathBuf> {
    let prefix = format!("{EXT_ID}-");
    let files = fs::read_dir(package.join("blender")).ok()?.filter_map(Result::ok).map(|e| e.path());
    files
        .filter(|p| {
            let name = p.file_name().map(|n| n.to_string_lossy().to_lowercase()).unwrap_or_default();
            name.starts_with(&prefix) && name.ends_with(".zip")
        })
        .max()
}

/// Whether [`install`] will change a Blender's profile (false when it cannot do anything).
pub fn to_install(env: &Env, package: &Path, blenders: &Blenders) -> bool {
    env.blender_redirected().is_ok() && !blenders.is_empty() && package_zip(package).is_some()
}

pub fn install(env: &Env, package: &Path, blenders: &Blenders, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    env.blender_redirected()?;
    let Some(zip) = package_zip(package) else {
        return refused(format!("发布包里没有 {}", show(&Path::new("blender").join(format!("{EXT_ID}-*.zip")))));
    };
    if blenders.is_empty() {
        return skipped("没有找到 Blender 5.2 或更新的版本；装好 Blender 后再运行一次（或用 --blender 指定）");
    }
    env.blender_closed()?;
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        notes.extend(install_one(env, &zip, *v, exe, record)?);
    }
    Ok(notes)
}

fn install_one(env: &Env, zip: &Path, v: Version, exe: &Path, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    let r = extension(env, v, exe, &["install-file", "-r", "user_default", "-e", &show(zip)])?;
    let mut now = state(env, v, exe)?; // install-file can end with 0 after a failure: look for ourselves
    if !(now.installed && now.enabled) {
        return refused(format!("{} 没装上扩展（{}）：{}", label(v), now.shown, r.tail(600)));
    }
    add_listed(record, "blenders", [show(exe)]);
    let mut notes = Vec::new();
    if !now.old.is_empty() {
        // ours does nothing while one of them is enabled, but its preferences are there: they move over before the old
        // extension, and its preferences with it, go
        let (names, old) = (names(&now.old), now.old);
        let mut moved = Value::Null;
        if old.iter().any(|o| o.enabled) {
            moved = ask(env, v, exe, PREFERENCES_SCRIPT)?["moved"].take();
        }
        let (gone, _) = remove_old(env, v, exe, &old)?;
        now = gone;
        let kept = moved.as_array().is_some_and(|m| !m.is_empty());
        notes.push(format!("{}：删除旧扩展 {names}{}", label(v), if kept { "，偏好设置搬了过来" } else { "" }));
    }
    if !now.loaded {
        return refused(format!(
            "{} 的扩展已安装并启用，但载入失败（多半是它的编译模块 dbb_format 被智能应用控制或杀毒软件拦了）：{}",
            label(v),
            now.folder
        ));
    }
    notes.insert(0, format!("{}：已安装并启用（{}）", label(v), now.folder));
    Ok(notes)
}

/// Removes the `old` extensions; the state after it, in which none is left, and Blender's last words.
fn remove_old(env: &Env, v: Version, exe: &Path, old: &[Old]) -> Step<(State, String)> {
    let mut said = String::new();
    for o in old {
        said = extension(env, v, exe, &["remove", &format!("{}.{}", o.repo, o.id)])?.tail(600);
    }
    let now = state(env, v, exe)?;
    if now.old.is_empty() {
        return Ok((now, said));
    }
    refused(format!(
        "{} 的旧扩展 {} 没删掉（{said}）：在 Blender 的 编辑 > 偏好设置 > 获取扩展 里卸载它，再运行一次",
        label(v),
        names(&now.old)
    ))
}

/// Whether [`uninstall`] will change a Blender's profile (false when it cannot do anything): each Blender is asked.
pub fn to_remove(env: &Env, blenders: &Blenders) -> bool {
    env.blender_redirected().is_ok()
        && blenders.iter().any(|(v, exe)| state(env, *v, exe).is_ok_and(|now| now.something()))
}

/// Removes our extension and the ones it replaced, from the Blenders that have one of them.
pub fn uninstall(env: &Env, blenders: &Blenders, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    env.blender_redirected()?;
    let mut notes = Vec::new();
    for (v, exe) in blenders {
        let mut now = state(env, *v, exe)?;
        if !now.something() {
            continue;
        }
        env.blender_closed()?;
        let old = std::mem::take(&mut now.old);
        if !old.is_empty() {
            now = remove_old(env, *v, exe, &old)?.0;
            notes.push(format!("{}：删除旧扩展 {}", label(*v), names(&old)));
        }
        if now.installed {
            let r = extension(env, *v, exe, &["remove", &format!("user_default.{EXT_ID}")])?;
            now = state(env, *v, exe)?;
            if now.installed {
                return refused(format!("{} 的扩展没删掉：{}", label(*v), r.tail(600)));
            }
            notes.push(format!("{}：已删除", label(*v)));
        }
        if now.has_user_data() {
            // the extension's own user data, if Blender left it
            let user_data = Path::new(&now.user_data);
            fs::remove_dir_all(user_data).at(user_data)?;
            notes.push(format!("{}：删除扩展的用户数据 {}", label(*v), now.user_data));
        }
    }
    record.shift_remove("blenders");
    Ok(notes)
}

/// Where a Blender keeps the user's extensions.
fn extensions_folder(env: &Env, v: Version) -> PathBuf {
    let version = format!("{}.{}", v.0, v.1);
    let profile = match env.var("BLENDER_USER_RESOURCES") {
        Some(res) if env.sandbox => Path::new(res).join(version), // as Env::blender_environ
        Some(res) => PathBuf::from(res),
        None => env.roaming().join("Blender Foundation").join("Blender").join(version),
    };
    profile.join("extensions")
}

/// The Blenders here whose profile has an extension `id` installed, in any repository: looked up on disk, without
/// starting one.
pub fn with_extension(env: &Env, id: &str) -> Vec<Version> {
    let has = |v: &Version| {
        let repos = fs::read_dir(extensions_folder(env, *v)).into_iter().flatten().filter_map(Result::ok);
        repos.map(|repo| repo.path().join(id)).any(|folder| folder.join("blender_manifest.toml").is_file())
    };
    find(env, &[], &recorded(env)).into_iter().map(|(v, _)| v).filter(has).collect()
}

/// The Blenders the records name: ours, Ferry's and DazBlenderMCP's.
pub fn recorded(env: &Env) -> Vec<String> {
    let records = [env.read_record(), crate::old::ferry_record(env), crate::old::mcp_record(env)];
    records.iter().flat_map(|r| listed(r, "blenders")).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_scripts_are_one_python_expression_and_name_what_the_installer_names() {
        for script in [STATE_SCRIPT, PREFERENCES_SCRIPT] {
            let expr = expression(script);
            assert!(expr.starts_with("exec(\"\\nimport ") && expr.ends_with("\\n\")") && !expr.contains('\n'));
            assert!(script.contains(&format!("print('{STATE}'")), "{script}");
            assert!(script.contains(&format!("'bl_ext.user_default.{EXT_ID}'")));
            assert!(OLD_EXTENSIONS.iter().all(|(id, _)| script.contains(&format!("'{id}'"))));
        }
    }
}
