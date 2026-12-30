// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The extension `ropeway` in every Blender from 5.2 on: each step runs in a background Blender of its own, which loads
//! and saves the user's preferences.

use crate::env::{Env, add_listed, listed, same_file, same_path, show};
use crate::report::{At, Refused, Step, refused, skipped, together};
use crate::text;
use crate::world::{Ran, STATE, STORE_BLENDER};
use serde_json::{Map, Value};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::Duration;

pub const EXT_ID: &str = "ropeway";
const MIN_VERSION: (u32, u32) = (5, 2);

pub type Version = (u32, u32);
pub type Blenders = Vec<(Version, PathBuf)>;

/// What a Blender runs to say how our extension is in its profile: installed, enabled, loaded (its module imported at
/// startup, not when its compiled module was blocked).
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
key, ours = 'bl_ext.user_default.ropeway', os.path.join(d, 'ropeway')
addons = list(bpy.context.preferences.addons.keys())
data = os.path.join(extensions, '.user', 'user_default', 'ropeway')
print('ROPEWAY-STATE ' + json.dumps({
    'enabled': key in addons, 'installed': os.path.isfile(os.path.join(ours, 'blender_manifest.toml')),
    'loaded': bool(addon_utils.check(key)[1]), 'version': version(ours), 'folder': d,
    'user_data': data if os.path.isdir(data) else ''}))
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
pub fn store_note(names: &str, package: &Path) -> Option<(String, Vec<String>)> {
    if names.is_empty() {
        return None;
    }
    let zip = package_zip(package).map_or(format!("发布包里的 blender\\{EXT_ID}-<版本>.zip"), |zip| show(&zip));
    Some((
        format!("微软商店版的 {names}：安装程序运行不了它，也检查不了；扩展要自己装。两种办法选一种："),
        vec![
            format!("在它的 编辑 > 偏好设置 > 获取扩展 里，点右上角的下拉箭头 > 从磁盘安装...，选 {zip}"),
            "换成从 blender.org 下载的 Blender，再运行一次安装程序".to_string(),
        ],
    ))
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

/// What a Blender says about its profile (STATE_SCRIPT).
#[derive(Debug, Default)]
pub struct State {
    pub enabled: bool,
    pub installed: bool,
    pub loaded: bool,
    pub version: String,
    pub folder: String,
    pub user_data: String,
    /// as it was printed
    pub shown: String,
}

impl State {
    fn has_user_data(&self) -> bool {
        !self.user_data.is_empty() && Path::new(&self.user_data).is_dir()
    }

    /// Whether there is something of ours to remove.
    fn something(&self) -> bool {
        self.installed || self.has_user_data()
    }
}

/// What STATE_SCRIPT prints in a background Blender with the user's preferences.
pub fn state(env: &Env, v: Version, exe: &Path) -> Step<State> {
    // without --factory-startup: the preferences say whether an extension is enabled
    let args = ["--background".to_string(), "--python-expr".into(), expression(STATE_SCRIPT)];
    let r = env.world.run(exe, &args, &env.blender_environ(v)?, Duration::from_secs(180)).at(exe)?;
    let Some(state) = r.stdout.lines().find_map(|line| line.strip_prefix(STATE)) else {
        return refused(format!("读不到 {} 的扩展状态：{}", label(v), r.tail(600)));
    };
    let state: Value = serde_json::from_str(state).map_err(|e| Refused(format!("{} 的扩展状态：{e}", label(v))))?;
    let flag = |k: &str| state.get(k).is_some_and(text::truthy);
    let words = |k: &str| state.get(k).and_then(Value::as_str).unwrap_or_default().to_string();
    Ok(State {
        enabled: flag("enabled"),
        installed: flag("installed"),
        loaded: flag("loaded"),
        version: words("version"),
        folder: words("folder"),
        user_data: words("user_data"),
        shown: state.to_string(),
    })
}

/// `blender --background --command extension <args>` in that Blender's profile.
fn extension(env: &Env, v: Version, exe: &Path, args: &[&str]) -> Step<Ran> {
    let args: Vec<String> =
        ["--background", "--command", "extension"].iter().chain(args).map(|a| a.to_string()).collect();
    env.world.run(exe, &args, &env.blender_environ(v)?, Duration::from_secs(300)).at(exe)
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
    together(blenders.iter().map(|(v, exe)| Ok(vec![install_one(env, &zip, *v, exe, record)?])))
}

fn install_one(env: &Env, zip: &Path, v: Version, exe: &Path, record: &mut Map<String, Value>) -> Step<String> {
    let r = extension(env, v, exe, &["install-file", "-r", "user_default", "-e", &show(zip)])?;
    let now = state(env, v, exe)?; // install-file can end with 0 after a failure: look for ourselves
    if !(now.installed && now.enabled) {
        return refused(format!("{} 没装上扩展（{}）：{}", label(v), now.shown, r.tail(600)));
    }
    add_listed(record, "blenders", [show(exe)]);
    if !now.loaded {
        return refused(format!(
            "{} 的扩展已安装并启用，但载入失败（多半是它的编译模块 dbb_format 被智能应用控制或杀毒软件拦了）：{}",
            label(v),
            now.folder
        ));
    }
    Ok(format!("{}：已安装并启用（{}）", label(v), now.folder))
}

/// Whether [`uninstall`] will change a Blender's profile (false when it cannot do anything): each Blender is asked.
pub fn to_remove(env: &Env, blenders: &Blenders) -> bool {
    env.blender_redirected().is_ok()
        && blenders.iter().any(|(v, exe)| state(env, *v, exe).is_ok_and(|now| now.something()))
}

/// Removes our extension from the Blenders that have it. The record keeps those it could not be removed from, and those
/// that are not among `blenders`: nothing was done there.
pub fn uninstall(env: &Env, blenders: &Blenders, record: &mut Map<String, Value>) -> Step<Vec<String>> {
    env.blender_redirected()?;
    let mut left = listed(record, "blenders");
    left.retain(|path| !blenders.iter().any(|(_, exe)| same_file(Path::new(path), exe)));
    let one = |(v, exe): &(Version, PathBuf)| uninstall_one(env, *v, exe).inspect_err(|_| left.push(show(exe)));
    let done = together(blenders.iter().map(one));
    record.shift_remove("blenders");
    if !left.is_empty() {
        add_listed(record, "blenders", left);
    }
    done
}

fn uninstall_one(env: &Env, v: Version, exe: &Path) -> Step<Vec<String>> {
    let mut notes = Vec::new();
    let mut now = state(env, v, exe)?;
    if !now.something() {
        return Ok(notes);
    }
    env.blender_closed()?;
    if now.installed {
        let r = extension(env, v, exe, &["remove", &format!("user_default.{EXT_ID}")])?;
        now = state(env, v, exe)?;
        if now.installed {
            return refused(format!("{} 的扩展没删掉：{}", label(v), r.tail(600)));
        }
        notes.push(format!("{}：已删除", label(v)));
    }
    if now.has_user_data() {
        // the extension's own user data, if Blender left it
        let user_data = Path::new(&now.user_data);
        fs::remove_dir_all(user_data).at(user_data)?;
        notes.push(format!("{}：删除扩展的用户数据 {}", label(v), now.user_data));
    }
    Ok(notes)
}

/// The recorded Blenders that are not there now (moved, or on a drive that is not connected): of the ones `given`, else
/// of all.
pub fn missing(record: &Map<String, Value>, given: &[String]) -> Vec<String> {
    let asked = |path: &String| given.is_empty() || given.iter().any(|g| same_path(g, path));
    listed(record, "blenders").into_iter().filter(|path| asked(path) && !Path::new(path).is_file()).collect()
}

/// The Blenders our record names.
pub fn recorded(env: &Env) -> Vec<String> {
    listed(&env.read_record(), "blenders")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_script_is_one_python_expression_and_names_what_the_installer_names() {
        let expr = expression(STATE_SCRIPT);
        assert!(expr.starts_with("exec(\"\\nimport ") && expr.ends_with("\\n\")") && !expr.contains('\n'));
        assert!(STATE_SCRIPT.contains(&format!("print('{STATE}'")), "{STATE_SCRIPT}");
        assert!(STATE_SCRIPT.contains(&format!("'bl_ext.user_default.{EXT_ID}'")));
    }
}
