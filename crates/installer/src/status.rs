// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `ropeway status` (also `ropeway diagnose`): what is installed, and why it may not work, read only. Printed when
//! every check is done, what needs the user first (root plan item 136): ✗ a problem with how to fix it, ! worth
//! knowing, with what to do about it, then ✓ all that is fine on one line, – all that is not there or could not be
//! checked on another; exit code 1 when a problem was found. It reads files, the registry and Code Integrity's log
//! (through `World`), and asks each Blender for its state.
//!
//! The parts checked: the server, the clients' registrations, each Blender's extension, Daz Studio's scripts and
//! plugin, what Daz Studio's last start wrote about the plugin in its `log.txt`, Smart App Control's state, block
//! events (3077) of Code Integrity naming the plugin or the extension's compiled module, and the programs listening.
//! The idea of the Daz checks follows daz-script-server PR #91's `verify.py` (AGPL: the idea only, no code).

use crate::blender::{self, Blenders, EXT_ID, State};
use crate::clients::{self, CLIENTS, Client, NAMES, args_of, command_of, is_ours};
use crate::daz::{self, DLL, Scripts};
use crate::env::{Env, same_bytes, same_file, same_path, show, shown_time, utc_time, written};
use crate::report::{Kind, Report};
use crate::text::plain;
use crate::world::{CI_BLOCKED, CI_LOG};
use crate::{Args, EXE, INSTALL, VERSION, mailbox, server};
use serde_json::{Map, Value};
use std::fs;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

/// How the names of Smart App Control's policies start (VerifiedAndReputableDesktop and others).
const SAC_POLICY: &str = "VerifiedAndReputable";
const CLOSE_AND_INSTALL: &str = install_with!("关掉 DAZ Studio 和 Blender，");
const SAC_FIX: &str = "它不给单个程序开例外，只能在 Windows 安全中心 > 应用和浏览器控制 > 智能应用控制设置里关掉它\
                       （关掉后它也不再拦别的没签名的程序）";

/// What the checks found.
#[derive(Default)]
struct Found {
    /// (what is wrong, how to fix it)
    problems: Vec<(String, String)>,
    /// (worth knowing, more lines about it); they say what to do too
    notes: Vec<(String, Vec<String>)>,
    /// A few words each.
    fine: Vec<String>,
    /// Not there, not running or not to be read, and nothing to do about it.
    other: Vec<String>,
}

impl Found {
    fn fail(&mut self, what: impl Into<String>, fix: impl Into<String>) {
        self.problems.push((what.into(), fix.into()));
    }

    fn note(&mut self, what: impl Into<String>) {
        self.notes.push((what.into(), Vec::new()));
    }

    fn print(&self, report: &mut Report) {
        for (what, fix) in &self.problems {
            report.add(Kind::Fail, what, &[format!("修法：{fix}")]);
        }
        for (what, more) in &self.notes {
            report.add(Kind::Note, what, more);
        }
        if !self.fine.is_empty() {
            report.add(Kind::Ok, format!("正常：{}", self.fine.join("、")), &[]);
        }
        if !self.other.is_empty() {
            report.add(Kind::Skip, format!("没有装、没有开或者查不了，不用处理：{}", self.other.join("；")), &[]);
        }
    }
}

/// Daz Studio's log under %APPDATA% (an isolated instance writes `Studio6 [name]` instead).
fn daz_log(env: &Env) -> PathBuf {
    env.roaming().join("DAZ 3D").join("Studio6").join("log.txt")
}

/// The extension's compiled module, under its folder.
fn module_rel() -> PathBuf {
    Path::new(EXT_ID).join(if cfg!(windows) { "dbb_format.pyd" } else { "dbb_format.abi3.so" })
}

// ---- the server and the clients -------------------------------------------------------------------------------------

/// (what is wrong, how to fix it) with one client's entry `name`, or None when it starts the installed server.
fn registration_problem(env: &Env, server: Option<&Value>, name: &str) -> Option<(String, String)> {
    let Some(server) = server.filter(|s| s.is_object()) else {
        return Some(("没有登记".to_string(), INSTALL.to_string()));
    };
    let command = command_of(server);
    if !is_ours(server) {
        let shown: String = command.chars().take(200).collect();
        return Some((format!("登记的是别的程序（{shown}）"), format!("{INSTALL}，会换成 Ropeway 的")));
    }
    if !Path::new(&command).is_file() {
        return Some((format!("登记的服务器不存在：{command}"), INSTALL.to_string()));
    }
    let installed = env.installed_exe();
    if !same_file(Path::new(&command), &installed) {
        return Some((
            format!("登记的是另一份服务器：{command}"),
            format!("{INSTALL}，会改成装着的这份（{}）", show(&installed)),
        ));
    }
    // what the user added after ours is theirs
    let (args, want) = (args_of(server), clients::entry(env, name).args);
    if args.len() < want.len() || args.iter().zip(&want).any(|(a, w)| a != w && !same_path(a, w)) {
        let shown: String = args.join(" ").chars().take(300).collect();
        return Some((format!("参数不对：{shown}"), INSTALL.to_string()));
    }
    None
}

/// The installed server's version; None when it is not there or does not run. `wanted`: false when only the transfer
/// between Daz Studio and Blender was installed.
fn check_server(env: &Env, found: &mut Found, wanted: bool) -> Option<String> {
    let dst = env.installed_exe();
    if !wanted {
        found.other.push("AI 服务器没有装（只装了互传）".into());
        return None;
    }
    if !dst.is_file() {
        found.fail(format!("AI 服务器：没有安装（{}）", show(&dst)), INSTALL);
        return None;
    }
    let version = match server::version(env, &dst) {
        Ok(v) => v,
        Err(why) => {
            found.fail(
                format!("AI 服务器：{} 运行不了（{why}）", show(&dst)),
                format!("{INSTALL}；仍不行时看杀毒软件或智能应用控制有没有拦下它"),
            );
            return None;
        }
    };
    if same_file(&env.exe, &dst) {
        found.fine.push(format!("AI 服务器 {version}"));
    } else if same_bytes(&env.exe, &dst) {
        found.fine.push(format!("AI 服务器 {version}（与发布包里的相同）"));
    } else {
        found.fail(
            format!("AI 服务器 {version}：和这个发布包（{VERSION}）里的不同（{}）", show(&dst)),
            format!("{INSTALL}（用这个发布包）"),
        );
    }
    Some(version)
}

/// One client's two entries: whether they are as they should be. `wanted` as for [`check_server`]: without a server
/// only entries of ours are a problem.
fn check_client(env: &Env, found: &mut Found, client: Client, wanted: bool) -> bool {
    let (files, notes) = match client.registered(env) {
        Ok(x) => x,
        Err(why) => {
            found.fail(format!("{}：{}", client.label(), why.text()), format!("改好这个文件后，{INSTALL}"));
            return false;
        }
    };
    if !wanted {
        let mut servers = files.iter().filter_map(|(_, servers)| servers.as_ref().ok());
        if servers.any(|servers| NAMES.iter().any(|n| servers.get(*n).is_some_and(is_ours))) {
            found.fail(
                format!("{}：登记着 AI 服务器，但它没有安装", client.label()),
                format!("{INSTALL}；不用 AI 助手就选“卸载”，再选“只装 DAZ Studio 和 Blender 之间的互传”"),
            );
        }
        return false;
    }
    let before = found.problems.len();
    if files.is_empty() {
        found.fail(format!("{}：没有配置文件，没有登记", client.label()), INSTALL);
    }
    for (path, servers) in &files {
        let servers = match servers {
            Ok(servers) => servers,
            Err(why) => {
                found.fail(
                    format!("{}（{}）：{}", client.label(), show(path), why.text()),
                    format!("改好这个文件后，{INSTALL}；照安装程序给的几行手动登记过的话不用管"),
                );
                continue;
            }
        };
        let several = files.len() > 1;
        let place =
            if several { format!("{}（{}）", client.label(), show(path)) } else { client.label().to_string() };
        for name in NAMES {
            if let Some((what, fix)) = registration_problem(env, servers.get(name), name) {
                found.fail(format!("{place}：{name} {what}"), fix);
            }
        }
    }
    notes.into_iter().for_each(|note| found.note(note));
    found.problems.len() == before
}

// ---- Blender --------------------------------------------------------------------------------------------------------

/// An installed file of ours that a program loads: what it is, the program, where it is.
struct Loaded {
    label: String,
    host: String,
    path: PathBuf,
}

/// Each Blender from 5.2 on; whether the extension loaded in one of them, and their compiled modules. `store`: the
/// Microsoft Store's, which cannot be asked.
fn check_blenders(
    env: &Env,
    found: &mut Found,
    blenders: &Blenders,
    store: &str,
    version: &str,
) -> (bool, Vec<Loaded>) {
    if let Err(why) = env.blender_redirected() {
        found.note(format!("Blender：{}", why.text()));
        return (false, Vec::new());
    }
    if blenders.is_empty() && store.is_empty() {
        found.note("Blender：没找到 5.2 或更新的版本（装在别处时用 --blender 指定 blender.exe）");
    }
    let (mut any, mut modules) = (false, Vec::new());
    for (v, exe) in blenders {
        let label = blender::label(*v);
        let s = match blender::state(env, *v, exe) {
            Ok(s) => s,
            Err(why) => {
                found.fail(format!("{label}：{}", why.text()), "确认这个 Blender 能正常打开，再运行一次");
                continue;
            }
        };
        any |= s.loaded;
        check_extension(found, &label, &s, version);
        let path = Path::new(&s.folder).join(module_rel());
        if s.installed && path.is_file() {
            modules.push(Loaded { label: format!("{label} 扩展的编译模块"), host: label, path });
        }
    }
    (any, modules)
}

fn check_extension(found: &mut Found, label: &str, s: &State, version: &str) {
    if !s.installed {
        return found.fail(
            format!("{label}：没有安装扩展"),
            format!("{CLOSE_AND_INSTALL}（装了新版本的 Blender 后要再运行一次）"),
        );
    }
    if !s.enabled {
        return found.fail(
            format!("{label}：扩展已安装，没有启用"),
            format!("在 Blender 的 编辑 > 偏好设置 > 插件 里启用 Ropeway，或者{CLOSE_AND_INSTALL}"),
        );
    }
    if !s.loaded {
        return found.fail(
            format!("{label}：扩展已启用，但载入失败（多半是编译模块被 Windows 拦下）"),
            format!("打开 {label} 看弹窗“Ropeway could not load”写的原因；也看“代码完整性”那一项"),
        );
    }
    if s.version != version {
        return found.fail(format!("{label}：扩展是 {}，应该是 {version}", s.version), CLOSE_AND_INSTALL);
    }
    found.fine.push(format!("{label} 扩展 {}", s.version));
}

// ---- Daz Studio -----------------------------------------------------------------------------------------------------

/// The scripts in the content directory the installer uses against the package's, else against the record.
fn check_scripts(env: &Env, found: &mut Found, package: &Path, record: &Map<String, Value>) {
    let root = match daz::content_dir(env) {
        Ok(root) => root,
        Err(why) => return found.note(format!("DAZ 脚本：{}", why.text())),
    };
    let folder = root.join(daz::scripts_rel());
    let (expected, source) = match daz::package_scripts(package) {
        Ok(files) => (files, "发布包里的"),
        Err(_) => match record.get("scripts").map(Scripts::read) {
            Some(Ok(s)) if same_path(&s.folder, &show(&folder)) => (s.files, "装的时候"),
            _ => (Vec::new(), ""),
        },
    };
    if expected.is_empty() {
        let there = if folder.join("dbb_export.js").is_file() { "在" } else { "不在" };
        return found.note(format!(
            "DAZ 脚本：{there}（{}），没有发布包也没有安装记录，没法比对；要比对就用发布包里的 {EXE} 检查",
            show(&folder)
        ));
    }
    let count = expected.len();
    let (missing, changed) = {
        let scripts = Scripts { folder: show(&folder), files: expected };
        let (missing, changed) = scripts.compare();
        let own = |names: Vec<&str>| names.into_iter().map(String::from).collect::<Vec<_>>();
        (own(missing), own(changed))
    };
    if missing.len() == count {
        let other = daz::content_dirs(env).into_iter().map(|d| d.join(daz::scripts_rel()));
        if let Some(other) = other.filter(|d| *d != folder).find(|d| d.join("dbb_export.js").is_file()) {
            return found.note(format!(
                "DAZ 脚本：不在 {}，在 {}。DAZ Studio 照样能用，不用处理；安装程序装、卸的是前一个文件夹里的那份",
                show(&folder),
                show(&other)
            ));
        }
        return found.fail(format!("DAZ 脚本：DAZ Studio 的内容目录（{}）里没有", show(&root)), CLOSE_AND_INSTALL);
    }
    let folder = show(&folder);
    if !missing.is_empty() {
        let (n, names) = (missing.len(), missing.join(", "));
        return found.fail(format!("DAZ 脚本：{folder} 缺 {n} 个文件：{names}"), CLOSE_AND_INSTALL);
    }
    if !changed.is_empty() {
        let (n, names) = (changed.len(), changed.join(", "));
        return found.fail(
            format!("DAZ 脚本：{folder} 里有 {n} 个文件与{source}不同（别的版本或改过）：{names}"),
            format!("用同一个发布包：{CLOSE_AND_INSTALL}"),
        );
    }
    found.fine.push(format!("DAZ 脚本（{count} 个文件，与{source}相同）"));
}

/// The plugin DLL against the package's; the installed file when there is one.
fn check_plugin(env: &Env, found: &mut Found, package: &Path) -> Option<PathBuf> {
    let plugins = match daz::plugins(env) {
        Ok(plugins) => plugins,
        Err(why) => {
            found.note(format!("DAZ 插件：{}", why.text()));
            return None;
        }
    };
    let (dst, src) = (plugins.join(DLL), daz::package_plugin(package));
    let admin = format!("{CLOSE_AND_INSTALL}，弹出 UAC 时点“是”");
    if !dst.is_file() {
        found.fail(format!("DAZ 插件：没有安装（{}）", show(&dst)), admin);
    } else if !src.is_file() {
        found.fine.push("DAZ 插件".into());
    } else if same_bytes(&dst, &src) {
        found.fine.push("DAZ 插件（与发布包里的相同）".into());
    } else {
        let what = format!("DAZ 插件：{} 与发布包里的不同（别的版本）", show(&dst));
        found.fail(what, format!("用同一个发布包：{admin}"));
    }
    dst.is_file().then_some(dst)
}

/// The lines of the last start in a Daz Studio log (from its last "+++ Daz Studio … starting +++" line), and that
/// line's time ("2026-12-17 16:04:59") when it has one.
pub fn last_start(log: &str) -> (Option<String>, Vec<&str>) {
    let lines: Vec<&str> = log.lines().collect();
    let start = lines.iter().rposition(|l| l.contains("+++") && l.contains(" starting "));
    let time = start.and_then(|i| lines[i].get(..19)).filter(|t| t.as_bytes().get(4) == Some(&b'-')).map(String::from);
    (time, lines[start.unwrap_or(0)..].to_vec())
}

/// What the last start of Daz Studio wrote about the plugin; whether it loaded it. `dll`: the installed file, to tell a
/// plugin installed after that start from one Daz did not load.
fn check_daz_log(env: &Env, found: &mut Found, dll: Option<&Path>) -> bool {
    let path = daz_log(env);
    let Ok(bytes) = fs::read(&path) else {
        found.other.push(format!("没有 DAZ 日志 {}（DAZ Studio 还没运行过）", show(&path)));
        return false;
    };
    let text = String::from_utf8_lossy(&bytes);
    let (time, lines) = last_start(&text);
    let last = format!("DAZ Studio 最近一次启动{}", time.map(|t| format!("（{t}）")).unwrap_or_default());
    let start = format!("DAZ 日志：{last}");
    let name = DLL.to_lowercase();
    let message = |line: &str| line.split_once(":: ").map_or(line, |(_, m)| m).trim().to_string();
    // the installed file is newer than the log: whatever that start said was about an earlier copy
    let logged = fs::metadata(&path).and_then(|m| m.modified()).ok();
    let after = matches!((dll.and_then(written), logged), (Some(d), Some(l)) if d > l);
    let Some(line) = lines.iter().find(|l| l.to_lowercase().contains(&name)) else {
        if after {
            found.note(format!("DAZ 日志：插件是在{last}之后装上的，重开 DAZ Studio 才会载入"));
        } else if dll.is_some() {
            found.fail(
                format!("{start}没有提到插件：多半是 Windows 没让它载入"),
                "看“代码完整性”那一项；重开 DAZ Studio 后再检查一次",
            );
        } else {
            found.note(format!("{start}没有载入插件（没有安装）：装好插件后重开 DAZ Studio"));
        }
        return false;
    };
    if !line.contains("successfully loaded") {
        let said = message(line);
        let fix = if said.contains("manually disabled") {
            "在 DAZ Studio 的 Help > About Installed Plugins 里勾上 dsp_Ropeway，重开 DAZ Studio"
        } else if said.contains("unsupported version") {
            "插件和 DAZ Studio 版本不配：Ropeway 要 DAZ Studio 6.26 或更新，DAZ Studio 升级后也要装配它的 Ropeway"
        } else {
            "看“代码完整性”那一项；报告问题时附上这一行"
        };
        found.fail(format!("{start}没有载入插件：{said}"), fix);
        return false;
    }
    // "Ropeway: plugin 0.5.0 started", and with ROPEWAY_LISTEN=0 "…, not listening (ROPEWAY_LISTEN=0)"
    let said = lines.iter().find_map(|l| l.split_once("Ropeway: plugin ")?.1.split_once(" started"));
    let deaf = said.and_then(|(_, rest)| rest.split_once('(')?.1.strip_suffix(')'));
    let started = said.map(|(v, _)| format!("，插件 {v} 已启动")).unwrap_or_default();
    if after {
        found.note(format!("{start}载入了插件{started}；现在的插件是之后装上的，重开 DAZ Studio 才会载入"));
        return false;
    }
    if let Some(variable) = deaf {
        found.note(format!(
            "{start}载入了插件{started}，但环境变量 {variable} 让它不接收 Blender 和 AI 助手发来的内容；要接收就删掉\
             这个环境变量，再重开 DAZ Studio"
        ));
    } else {
        found.fine.push(format!("{last}载入了插件{}", said.map(|(v, _)| format!(" {v}")).unwrap_or_default()));
    }
    true
}

// ---- Windows: Smart App Control and Code Integrity ------------------------------------------------------------------

/// `loaded`: something of ours loads in spite of it.
fn check_sac(env: &Env, found: &mut Found, loaded: bool) {
    match env.world.smart_app_control() {
        Some(0) => found.fine.push("智能应用控制（关着）".into()),
        Some(1) if loaded => found.notes.push((
            "智能应用控制：开着。它会拦下没有签名的程序和 DLL；现在没有拦下 Ropeway，更新之后可能会".into(),
            vec![format!("真拦下的话，{SAC_FIX}")],
        )),
        Some(1) => found.fail(
            "智能应用控制：开着。它拦下没有签名的程序和 DLL：DAZ Studio 载入不了插件（一键互传、File > Send To 和 AI \
             助手都用不了），Blender 载入不了扩展的编译模块",
            format!("{SAC_FIX}；也可以只用文件交换（从内容库 Scripts > Ropeway 运行脚本）"),
        ),
        Some(2) => found.note(
            "智能应用控制：评估模式，现在只记录不拦，不用处理；Windows 之后可能自动打开或关掉它，Ropeway 用不了时再检查一次",
        ),
        Some(n) => found.note(format!("智能应用控制：状态值 {n}，不认识；Ropeway 能用就不用处理")),
        None => found.other.push("读不到智能应用控制的状态（这台 Windows 可能没有智能应用控制）".into()),
    }
}

/// A Code Integrity block event (3077): when, the file Windows did not let load (written `\Device\HarddiskVolumeN\…`),
/// and the policy that blocked it (none in the event's version 0).
#[derive(Debug, PartialEq)]
pub struct CiBlock {
    pub time: Option<SystemTime>,
    pub file: String,
    pub policy: String,
}

/// An event's XML as a CiBlock; None when it names no file.
pub fn ci_block(xml: &str) -> Option<CiBlock> {
    let time = xml.split("<TimeCreated SystemTime=").nth(1).and_then(|rest| {
        let quote = rest.chars().next()?;
        utc_time(rest[1..].split(quote).next()?)
    });
    let policy = event_data(xml, "PolicyName").unwrap_or_default();
    Some(CiBlock { time, file: event_data(xml, "File Name")?, policy })
}

/// The text of `<Data Name='name'>…</Data>` in an event's XML (either quote), entities undone.
fn event_data(xml: &str, name: &str) -> Option<String> {
    ['\'', '"'].iter().find_map(|q| {
        let open = format!("<Data Name={q}{name}{q}>");
        let rest = &xml[xml.find(&open)? + open.len()..];
        Some(xml_text(&rest[..rest.find("</Data>")?]))
    })
}

fn xml_text(text: &str) -> String {
    let mut out = String::new();
    let mut rest = text;
    while let Some(i) = rest.find('&') {
        out.push_str(&rest[..i]);
        let entity = rest[i + 1..].find(';').map(|e| &rest[i + 1..i + 1 + e]);
        let ch = entity.and_then(|e| match e {
            "lt" => Some('<'),
            "gt" => Some('>'),
            "amp" => Some('&'),
            "quot" => Some('"'),
            "apos" => Some('\''),
            _ => match e.strip_prefix("#x").or_else(|| e.strip_prefix("#X")) {
                Some(hex) => u32::from_str_radix(hex, 16).ok().and_then(char::from_u32),
                None => e.strip_prefix('#').and_then(|d| d.parse().ok()).and_then(char::from_u32),
            },
        });
        match (ch, entity) {
            (Some(c), Some(e)) => {
                out.push(c);
                rest = &rest[i + e.len() + 2..];
            }
            _ => {
                out.push('&');
                rest = &rest[i + 1..];
            }
        }
    }
    out.push_str(rest);
    out
}

/// The block events (3077) naming one of `files`, from when the file was put there on; a block by Smart App Control no
/// longer counts once it is off.
fn check_code_integrity(env: &Env, found: &mut Found, files: &[Loaded]) {
    let events = match env.world.code_integrity_blocks() {
        Ok(events) => events,
        Err(code) => {
            let why = win::error_text(code);
            return found.other.push(format!("代码完整性：读不了 Windows 的日志 {CI_LOG}（{why}）"));
        }
    };
    if files.is_empty() {
        return found.other.push("代码完整性：没有装好的插件或扩展可查".into());
    }
    let blocks: Vec<CiBlock> = events.iter().filter_map(|x| ci_block(x)).collect();
    let sac_off = env.world.smart_app_control() == Some(0);
    let mut clean = true;
    for Loaded { label, host, path } in files {
        let (shown, since) = (show(path), written(path));
        // the event writes the file as \Device\HarddiskVolumeN\…: compare what follows the drive
        let tail = match shown.as_bytes() {
            [_, b':', ..] => &shown[2..],
            _ => shown.as_str(),
        }
        .to_lowercase();
        let block = blocks.iter().find(|b| {
            b.file.to_lowercase().ends_with(&tail)
                && !matches!((b.time, since), (Some(t), Some(w)) if t < w)
                && !(sac_off && b.policy.starts_with(SAC_POLICY))
        });
        let Some(block) = block else { continue };
        clean = false;
        let sac = block.policy.starts_with(SAC_POLICY);
        let when = block.time.map(|t| format!("{} ", shown_time(t))).unwrap_or_default();
        let by = match block.policy.as_str() {
            _ if sac => "智能应用控制".to_string(),
            "" => "Windows 的应用控制".to_string(),
            other => format!("应用控制策略 {other} "),
        };
        let admin = format!("请管理员放行这个文件（{shown}）");
        let fix = match block.policy.as_str() {
            _ if sac => SAC_FIX.to_string(),
            "" => format!("是智能应用控制拦的话，{SAC_FIX}；是别的应用控制策略的话，{admin}"),
            _ => admin,
        };
        found.fail(
            format!("代码完整性：{label} {when}被{by}拦下，{host} 载入不了它（事件 {CI_BLOCKED}）"),
            format!("{fix}。之后重开 {host}"),
        );
    }
    if clean {
        let names: Vec<&str> = files.iter().map(|f| f.label.as_str()).collect();
        found.fine.push(format!("代码完整性（最近 {} 条拦截记录里没有 {}）", blocks.len(), names.join("、")));
    }
}

// ---- the programs that run ------------------------------------------------------------------------------------------

fn check_running(env: &Env, found: &mut Found, version: &str) {
    let root = env.mailbox_root();
    for app in NAMES {
        let label = mailbox::app_name(app);
        // each takes tool calls, packages or both, as its preferences say
        let mut live = mailbox::listeners(&root, app, false);
        for p in mailbox::package_listeners(&root, app, false) {
            if !live.contains(&p) {
                live.push(p);
            }
        }
        if live.is_empty() {
            found.other.push(format!("{label} 现在没有在监听（用的时候打开它就行）"));
        }
        for p in live {
            let (plugin, pid) = (&p["program"]["plugin_version"], plain(&p["pid"]));
            if plugin.as_str() == Some(version) {
                found.fine.push(format!("{label}（进程 {pid}）在监听"));
            } else {
                found.note(format!(
                    "{label}（进程 {pid}）在监听，但它载入的是 {}，装着的是 {version}：重开 {label} 才会用上新装的",
                    plain(plugin)
                ));
            }
        }
    }
}

// ---- the command ----------------------------------------------------------------------------------------------------

/// Runs every check and prints the report: 1 when a problem was found.
pub fn status(env: &Env, args: &Args, package: &Path, report: &mut Report) -> i32 {
    let record = env.read_record();
    report.say(&format!("Ropeway {VERSION} 检查：只读，不改任何东西。"));
    // a record without a server: only the transfer was installed
    let wanted = record.is_empty() || record.contains_key("exe");
    let mut found = Found::default();
    let version = check_server(env, &mut found, wanted);
    let (here, absent): (Vec<Client>, Vec<Client>) = CLIENTS.into_iter().partition(|client| client.detect(env));
    let labels = |clients: Vec<Client>| clients.iter().map(|c| c.label()).collect::<Vec<_>>().join("、");
    let fine: Vec<Client> = here.into_iter().filter(|c| check_client(env, &mut found, *c, wanted)).collect();
    if !fine.is_empty() {
        found.fine.push(format!("daz 和 blender 的登记（{}）", labels(fine)));
    }
    if wanted && !absent.is_empty() {
        found.other.push(format!("没检测到 {}", labels(absent)));
    }
    let version = version.unwrap_or_else(|| VERSION.to_string());
    let blenders = blender::find(env, &args.blender, &blender::recorded(env));
    let store = blender::store(env, &args.blender);
    let (extension, mut files) = check_blenders(env, &mut found, &blenders, &store, &version);
    found.notes.extend(blender::store_note(&store, package));
    check_scripts(env, &mut found, package, &record);
    let dll = check_plugin(env, &mut found, package);
    let plugin = check_daz_log(env, &mut found, dll.as_deref());
    check_sac(env, &mut found, extension || plugin);
    if let Some(path) = dll {
        files.insert(0, Loaded { label: "DAZ 插件".into(), host: "DAZ Studio".into(), path });
    }
    check_code_integrity(env, &mut found, &files);
    check_running(env, &mut found, &version);
    found.print(report);
    let problems = found.problems.len();
    if problems == 0 {
        report.say("没有发现问题。");
        return 0;
    }
    report.say(&format!("发现 {problems} 个问题，修法见上面每个 ✗ 下面；修好后再检查一次。"));
    1
}
