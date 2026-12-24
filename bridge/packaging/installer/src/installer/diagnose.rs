// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `ferry-install diagnose` (plan item 30): why Ferry does not install or does not work, read only. One line per
//! check, ✓ fine, ✗ a problem with what to do next, ! worth knowing, – could not be checked; then a conclusion, and
//! exit code 1 when a problem was found. It changes nothing: it reads files, the registry (through [`World`]), Code
//! Integrity's log, and asks each Blender the state `status` asks for.
//!
//! The checks: the scripts in Daz Studio's first content directory against the package's; the plugin DLL in
//! `plugins` against the package's, and no old one beside it; what Daz Studio's last start wrote about it in its
//! `log.txt`; each Blender 5.2+:
//! the extension installed, enabled and loaded; Smart App Control's state; block events (3077) of Code Integrity
//! naming the plugin or the extension's compiled module. The idea follows daz-script-server PR #91's `verify.py`
//! (AGPL: the idea only, no code); the event parsing (`ci_block`, `event_data`, `xml_text`, `utc_time`) is adapted
//! from DazBlenderMCP's self-check (`rust/src/installer.rs`, its plan item 29b; same author, GPL-3.0-or-later).

use super::*;
use std::time::SystemTime;

/// Smart App Control's state: HKLM\<this> VerifiedAndReputablePolicyState, 0 off, 1 on, 2 evaluation.
pub const SAC_KEY: &str = r"SYSTEM\CurrentControlSet\Control\CI\Policy";
pub const SAC_VALUE: &str = "VerifiedAndReputablePolicyState";
/// Windows' Code Integrity events, and the one for a file it did not let load.
pub const CI_LOG: &str = "Microsoft-Windows-CodeIntegrity/Operational";
pub const CI_BLOCKED: u32 = 3077;
/// The newest block events looked at.
pub const CI_LOOKED_AT: usize = 200;
/// How the names of Smart App Control's policies start (VerifiedAndReputableDesktop and others).
const SAC_POLICY: &str = "VerifiedAndReputable";
/// Daz Studio's log under %APPDATA% (an isolated instance writes `Studio6 [name]` instead).
fn daz_log_rel() -> PathBuf {
    Path::new("DAZ 3D").join("Studio6").join("log.txt")
}
/// The extension's compiled module, under its folder (plan item 29).
fn core_module_rel() -> PathBuf {
    Path::new(EXT_ID).join(if cfg!(windows) { "dbb_format.pyd" } else { "dbb_format.abi3.so" })
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub(super) enum Mark {
    Fine,
    Problem,
    Note,
    Unchecked,
}

/// One line of the report and, for a problem, what to do next.
pub(super) struct Finding {
    pub mark: Mark,
    pub text: String,
    pub next: Option<String>,
}

fn finding(mark: Mark, text: impl Into<String>) -> Finding {
    Finding { mark, text: text.into(), next: None }
}

fn problem(text: impl Into<String>, next: impl Into<String>) -> Finding {
    Finding { mark: Mark::Problem, text: text.into(), next: Some(next.into()) }
}

fn why(stop: Stop) -> String {
    match stop {
        Stop::Skipped(why) | Stop::Refused(why) => why,
    }
}

const RUN_INSTALL: &str = "关掉 DAZ Studio 和 Blender，运行发布包里的 install.cmd";

/// When `path` was last written (a copy keeps the source's modification time; its creation time is when it was
/// copied), or None.
fn written(path: &Path) -> Option<SystemTime> {
    let meta = fs::metadata(path).ok()?;
    meta.modified().ok().max(meta.created().ok())
}

// ---- Daz Studio --------------------------------------------------------------------------------------------------

/// The scripts in the first content directory against the package's (by name and SHA-256); when they are not there,
/// whether another content directory has them.
fn check_scripts(env: &Env, package: &Path) -> Finding {
    let root = match content_dir(env) {
        Ok(root) => root,
        Err(stop) => return finding(Mark::Unchecked, format!("DAZ 脚本：{}", why(stop))),
    };
    let folder = root.join(scripts_rel());
    let expected = match package_scripts(package) {
        Ok(files) => files,
        Err(stop) => {
            let there = folder.join("dbb_export.js").is_file();
            let text = format!("DAZ 脚本：{}，没法和发布包比：{}", if there { "在" } else { "不在" }, why(stop));
            return finding(if there { Mark::Note } else { Mark::Unchecked }, text);
        }
    };
    let missing: Vec<&str> = expected.iter().filter(|(n, _)| !folder.join(n).is_file()).map(|(n, _)| n.as_str()).collect();
    if missing.len() == expected.len() {
        let elsewhere = env
            .world
            .daz_settings()
            .into_iter()
            .filter(|(k, v)| k.starts_with("ContentDir") && k != "ContentDir0" && !v.is_empty())
            .map(|(_, v)| PathBuf::from(normpath(&v)).join(scripts_rel()))
            .find(|f| f.join("dbb_export.js").is_file());
        if let Some(other) = elsewhere {
            return finding(
                Mark::Note,
                format!(
                    "DAZ 脚本：不在第一个内容目录（{}），在 {}。DAZ Studio 照样能用；安装器装、卸的是第一个内容目录里的那份",
                    show(&root),
                    show(&other)
                ),
            );
        }
        return problem(format!("DAZ 脚本：DAZ Studio 的第一个内容目录（{}）里没有", show(&root)), RUN_INSTALL);
    }
    if !missing.is_empty() {
        return problem(format!("DAZ 脚本：{} 缺 {} 个文件：{}", show(&folder), missing.len(), missing.join(", ")), RUN_INSTALL);
    }
    let changed: Vec<&str> = expected
        .iter()
        .filter(|(n, digest)| sha256::file(&folder.join(n)).ok().as_ref() != Some(digest))
        .map(|(n, _)| n.as_str())
        .collect();
    if !changed.is_empty() {
        return problem(
            format!("DAZ 脚本：{} 里有 {} 个文件与发布包里的不同（别的版本或改过）：{}", show(&folder), changed.len(), changed.join(", ")),
            format!("用同一个发布包{RUN_INSTALL}"),
        );
    }
    finding(Mark::Fine, format!("DAZ 脚本：{}，{} 个文件都在，与发布包里的相同", show(&folder), expected.len()))
}

/// The plugin DLL in `plugins` against the package's; with the installed file's path when there is one.
fn check_plugin(env: &Env, package: &Path) -> (Finding, Option<PathBuf>) {
    let plugins = match daz_plugins(env) {
        Ok(plugins) => plugins,
        Err(stop) => return (finding(Mark::Unchecked, format!("DAZ 插件：{}", why(stop))), None),
    };
    let (dst, src) = (plugins.join(DLL), package.join("daz").join(DLL));
    if let Some((what, next)) = old_plugins(&plugins) {
        return (problem(format!("DAZ 插件：{what}"), format!("关掉 DAZ Studio，{next}")), dst.is_file().then_some(dst));
    }
    if !dst.is_file() {
        return (problem(format!("DAZ 插件：没有安装（{}）", show(&dst)), format!("{RUN_INSTALL}，弹出 UAC 时点“是”")), None);
    }
    let found = if !src.is_file() {
        finding(Mark::Note, format!("DAZ 插件：已安装（{}），没法和发布包比：发布包里没有 {}", show(&dst), show(&Path::new("daz").join(DLL))))
    } else if matches!((sha256::file(&dst), sha256::file(&src)), (Ok(a), Ok(b)) if a == b) {
        finding(Mark::Fine, format!("DAZ 插件：已安装（{}），与发布包里的相同", show(&dst)))
    } else {
        problem(format!("DAZ 插件：{} 与发布包里的不同（别的版本）", show(&dst)), format!("用同一个发布包{RUN_INSTALL}"))
    };
    (found, Some(dst))
}

/// Daz Studio's log.txt: under %APPDATA%, which tests redirect with --appdata (APPDATA itself is always set).
fn daz_log(env: &Env) -> Step<PathBuf> {
    if let Some(appdata) = &env.appdata {
        return Ok(appdata.join(daz_log_rel()));
    }
    if env.sandbox {
        return refused("测试模式（--data）下要同时给 --appdata，否则会读真实的 DAZ 日志");
    }
    Ok(match env.var("APPDATA") {
        Some(appdata) => Path::new(appdata).join(daz_log_rel()),
        None => env.home().join("AppData").join("Roaming").join(daz_log_rel()),
    })
}

/// The lines of the last start in a Daz Studio log (from its last "+++ Daz Studio … starting +++" line), and that
/// line's time ("2026-12-17 16:04:59") when it has one.
pub(super) fn last_start(log: &str) -> (Option<String>, Vec<&str>) {
    let lines: Vec<&str> = log.lines().collect();
    let start = lines.iter().rposition(|l| l.contains("+++") && l.contains(" starting "));
    let time = start.and_then(|i| lines[i].get(..19)).filter(|t| t.as_bytes().get(4) == Some(&b'-')).map(String::from);
    (time, lines[start.unwrap_or(0)..].to_vec())
}

/// What the last start of Daz Studio wrote about the plugin. `dll`: the installed file, to tell a plugin installed
/// after that start from one Daz did not load.
fn check_daz_log(env: &Env, dll: Option<&Path>) -> Finding {
    let path = match daz_log(env) {
        Ok(path) => path,
        Err(stop) => return finding(Mark::Unchecked, format!("DAZ 日志：{}", why(stop))),
    };
    let Ok(bytes) = fs::read(&path) else {
        return finding(Mark::Unchecked, format!("DAZ 日志：没有 {}（DAZ Studio 还没运行过）", show(&path)));
    };
    let text = String::from_utf8_lossy(&bytes);
    let (time, lines) = last_start(&text);
    let when = time.map(|t| format!("（{t}）")).unwrap_or_default();
    let name = DLL.to_lowercase();
    let message = |line: &str| line.split_once(":: ").map_or(line, |(_, m)| m).trim().to_string();
    // the installed file is newer than the log: whatever that start said was about an earlier copy
    let after = matches!((dll.and_then(written), fs::metadata(&path).and_then(|m| m.modified()).ok()), (Some(d), Some(l)) if d > l);
    match lines.iter().find(|l| l.to_lowercase().contains(&name)) {
        Some(line) if line.contains("successfully loaded") => {
            // "Ropeway: plugin 0.5.0 started", and with ROPEWAY_LISTEN=0 "…, not listening (ROPEWAY_LISTEN=0)"
            let said = lines.iter().find_map(|l| l.split_once("Ropeway: plugin ")?.1.split_once(" started"));
            let deaf = said.and_then(|(_, rest)| rest.split_once('(')?.1.strip_suffix(')'));
            let started = said.map(|(v, _)| format!("，插件 {v} 已启动")).unwrap_or_default();
            if after {
                finding(
                    Mark::Note,
                    format!("DAZ 日志：DAZ Studio 最近一次启动{when}载入了插件{started}；现在的插件是之后装上的，重开 DAZ Studio 才会载入"),
                )
            } else if let Some(variable) = deaf {
                finding(
                    Mark::Note,
                    format!("DAZ 日志：DAZ Studio 最近一次启动{when}载入了插件{started}，但环境变量 {variable} 让它不接收 Blender 发来的内容"),
                )
            } else {
                finding(Mark::Fine, format!("DAZ 日志：DAZ Studio 最近一次启动{when}载入了插件{started}"))
            }
        }
        Some(line) => {
            let said = message(line);
            let next = if said.contains("manually disabled") {
                "在 DAZ Studio 的 Help > About Installed Plugins 里勾上 dsp_Ropeway，重开 DAZ Studio".to_string()
            } else if said.contains("unsupported version") {
                "插件和 DAZ Studio 版本不配：Ferry 要 DAZ Studio 6.26 或更新，DAZ Studio 升级后也要装同版本的 Ferry".to_string()
            } else {
                "看下面“代码完整性”一项；报告问题时附上这一行".to_string()
            };
            problem(format!("DAZ 日志：DAZ Studio 最近一次启动{when}没有载入插件：{said}"), next)
        }
        None => {
            if after {
                finding(Mark::Note, format!("DAZ 日志：插件是 DAZ Studio 最近一次启动{when}之后装上的，重开 DAZ Studio 才会载入"))
            } else if dll.is_some() {
                problem(
                    format!("DAZ 日志：DAZ Studio 最近一次启动{when}没有提到插件：多半是 Windows 没让它载入"),
                    "看下面“代码完整性”一项；重开 DAZ Studio 后再运行一次诊断",
                )
            } else {
                finding(Mark::Note, format!("DAZ 日志：DAZ Studio 最近一次启动{when}没有载入插件（没有安装）"))
            }
        }
    }
}

// ---- Blender -----------------------------------------------------------------------------------------------------

/// Each Blender 5.2+: our extension installed, enabled and loaded; with the folders of the installed extensions
/// (where Code Integrity may have blocked the compiled module).
fn check_blenders(env: &Env, args: &Args) -> (Vec<Finding>, Vec<(String, PathBuf)>) {
    if let Err(stop) = guard_blender_redirected(env) {
        return (vec![finding(Mark::Unchecked, format!("Blender：{}", why(stop)))], Vec::new());
    }
    let blenders = find_blenders(env, &args.blender);
    if blenders.is_empty() {
        return (vec![finding(Mark::Note, "Blender：没找到 5.2 或更新的版本（装在别处时用 --blender 指定 blender.exe）")], Vec::new());
    }
    let (mut found, mut folders) = (Vec::new(), Vec::new());
    for (v, exe) in &blenders {
        let label = format!("Blender {}.{}", v.0, v.1);
        let state = blender_state_by(env, *v, exe, blender_loaded_expr());
        if let Ok(s) = &state
            && s.installed
        {
            folders.push((label.clone(), PathBuf::from(&s.folder)));
        }
        let line = match state {
            Ok(s) if s.installed && s.enabled && s.loaded && !s.old.is_empty() => {
                let (what, next) = old_extensions(&s.old);
                problem(format!("{label}：{what}"), next)
            }
            Ok(s) if s.installed && s.enabled && s.loaded => finding(Mark::Fine, format!("{label}：扩展已安装、启用并载入（{}）", s.folder)),
            Ok(s) if s.installed && s.enabled => problem(
                format!("{label}：扩展已启用，但载入失败（多半是编译模块被 Windows 拦下）"),
                format!("打开 {label} 看弹窗“Ropeway could not load”写的原因；也看下面“代码完整性”一项"),
            ),
            Ok(s) if s.installed => problem(
                format!("{label}：扩展已安装，没有启用"),
                "在 Blender 的偏好设置 > 扩展（Get Extensions 旁的已安装列表）里勾上 Ropeway，或重新运行 install.cmd",
            ),
            Ok(_) => problem(format!("{label}：没有安装扩展"), RUN_INSTALL),
            Err(stop) => finding(Mark::Unchecked, format!("{label}：{}", why(stop))),
        };
        found.push(line);
    }
    (found, folders)
}

// ---- Windows: Smart App Control and Code Integrity ----------------------------------------------------------------

fn check_sac(sac: Option<u32>, test_mode: bool) -> Finding {
    match sac {
        Some(0) => finding(Mark::Fine, "智能应用控制：关着"),
        Some(1) => problem(
            "智能应用控制：开着。它拦下没有签名的 DLL：DAZ Studio 载入不了 Ferry 的插件（一键互传和 File > Send To 不能用），\
             Blender 载入不了扩展的编译模块",
            "它不给单个文件开例外：要么在 Windows 安全中心 > 应用和浏览器控制 > 智能应用控制设置里关掉它（关掉后它也不再拦别的没签名的程序），\
             要么只用文件交换（从内容库 Scripts > Ropeway 运行脚本）",
        ),
        Some(2) => finding(Mark::Note, "智能应用控制：评估模式，现在只记录不拦；Windows 之后可能自动打开或关掉它"),
        Some(n) => finding(Mark::Note, format!("智能应用控制：状态值 {n}，不认识")),
        None if test_mode => finding(Mark::Unchecked, "智能应用控制：测试模式（--data）下不读这台电脑的状态"),
        None => finding(Mark::Unchecked, "智能应用控制：读不到状态（这台 Windows 可能没有智能应用控制）"),
    }
}

/// A Code Integrity block event (3077): when, the file Windows did not let load (written `\Device\HarddiskVolumeN\…`),
/// and the policy that blocked it (none in the event's version 0).
#[derive(Debug, PartialEq)]
pub(super) struct CiBlock {
    pub time: Option<SystemTime>,
    pub file: String,
    pub policy: String,
}

/// An event's XML as a CiBlock; None when it names no file.
pub(super) fn ci_block(xml: &str) -> Option<CiBlock> {
    let time = xml.split("<TimeCreated SystemTime=").nth(1).and_then(|rest| {
        let quote = rest.chars().next()?;
        utc_time(rest[1..].split(quote).next()?)
    });
    Some(CiBlock { time, file: event_data(xml, "File Name")?, policy: event_data(xml, "PolicyName").unwrap_or_default() })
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

/// An event's SystemTime ("2026-12-11T04:35:02.1234567Z", UTC).
pub(super) fn utc_time(text: &str) -> Option<SystemTime> {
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
    let secs = u64::try_from(days_from_civil(y, m, d) * 86400 + h * 3600 + mi * 60 + s).ok()?;
    Some(SystemTime::UNIX_EPOCH + Duration::new(secs, nanos))
}

/// Days since 1970-01-01 of a date of the proleptic Gregorian calendar (Howard Hinnant's days_from_civil).
fn days_from_civil(y: i64, m: i64, d: i64) -> i64 {
    let y = if m <= 2 { y - 1 } else { y };
    let era = y.div_euclid(400);
    let yoe = y - era * 400;
    let doy = (153 * ((m + 9) % 12) + 2) / 5 + d - 1;
    era * 146_097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719_468
}

/// The date of a day counted from 1970-01-01 (civil_from_days).
pub(super) fn civil_from_days(days: i64) -> (i64, i64, i64) {
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let (d, m) = (doy - (153 * mp + 2) / 5 + 1, if mp < 10 { mp + 3 } else { mp - 9 });
    (yoe + era * 400 + i64::from(m <= 2), m, d)
}

/// `t` as the local "YYYY-MM-DD HH:MM", for messages: shifted by how far the local clock is from UTC now.
fn shown_time(t: SystemTime) -> String {
    let unix = |t: SystemTime| t.duration_since(SystemTime::UNIX_EPOCH).map(|d| d.as_secs() as i64).unwrap_or(0);
    let (y, mo, d, h, mi, s) = win::local_time();
    let local_now = days_from_civil(i64::from(y), i64::from(mo), i64::from(d)) * 86400
        + i64::from(h) * 3600
        + i64::from(mi) * 60
        + i64::from(s);
    let offset = ((local_now - unix(SystemTime::now())) as f64 / 900.0).round() as i64 * 900; // whole quarter hours
    let secs = unix(t) + offset;
    let (y, m, d) = civil_from_days(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02} {:02}:{:02}", s / 3600, s / 60 % 60)
}

/// The block events (3077) naming one of `files` (label, program that loads it, path), from when the file was written
/// on; a block by Smart App Control no longer counts once it is off.
fn check_code_integrity(env: &Env, files: &[(String, String, PathBuf)]) -> Vec<Finding> {
    let events = match env.world.code_integrity_blocks() {
        Ok(events) => events,
        Err(_) if env.world.test_mode() => {
            return vec![finding(Mark::Unchecked, "代码完整性：测试模式（--data）下不读 Windows 的日志")];
        }
        Err(code) => {
            return vec![finding(
                Mark::Unchecked,
                format!("代码完整性：读不了 Windows 的日志 {CI_LOG}（{}）", io::Error::from_raw_os_error(code as i32)),
            )];
        }
    };
    if files.is_empty() {
        return vec![finding(Mark::Unchecked, "代码完整性：没有装好的插件或扩展可查")];
    }
    let blocks: Vec<CiBlock> = events.iter().filter_map(|x| ci_block(x)).collect();
    let sac_off = env.world.smart_app_control() == Some(0);
    let mut found = Vec::new();
    for (label, host, path) in files {
        let shown = show(path);
        // the event writes the file as \Device\HarddiskVolumeN\…: compare what follows the drive
        let tail = match shown.as_bytes() {
            [_, b':', ..] => &shown[2..],
            _ => shown.as_str(),
        }
        .to_lowercase();
        let since = written(path);
        let block = blocks.iter().find(|b| {
            b.file.to_lowercase().ends_with(&tail)
                && !matches!((b.time, since), (Some(t), Some(w)) if t < w)
                && !(sac_off && b.policy.starts_with(SAC_POLICY))
        });
        let Some(block) = block else { continue };
        let sac = block.policy.starts_with(SAC_POLICY);
        let when = block.time.map(|t| format!("{} ", shown_time(t))).unwrap_or_default();
        let by = match block.policy.as_str() {
            _ if sac => "智能应用控制".to_string(),
            "" => "Windows 的应用控制".to_string(),
            other => format!("应用控制策略 {other} "),
        };
        let next = if sac {
            format!("见上面“智能应用控制”一项；之后重开 {host}")
        } else {
            format!("请管理员放行这个文件（{shown}），或者等有数字签名的版本；之后重开 {host}")
        };
        found.push(problem(format!("代码完整性：{label} {when}被{by}拦下，{host} 载入不了它（事件 {CI_BLOCKED}）"), next));
    }
    if found.is_empty() {
        let names: Vec<&str> = files.iter().map(|(label, _, _)| label.as_str()).collect();
        found.push(finding(
            Mark::Fine,
            format!("代码完整性：最近 {} 条拦截记录里没有 {}", blocks.len(), names.join("、")),
        ));
    }
    found
}

// ---- the command -------------------------------------------------------------------------------------------------

/// Runs every check and prints the report: 1 when a problem was found.
pub fn diagnose(env: &Env, args: &Args, package: &Path, out: &mut dyn Write) -> u8 {
    let version = package_version(package).unwrap_or_else(|| "?".into());
    let _ = writeln!(out, "{NAME} {version} 诊断：只读，不改任何东西。");
    let mut found = vec![check_scripts(env, package)];
    let (plugin, dll) = check_plugin(env, package);
    found.push(plugin);
    found.push(check_daz_log(env, dll.as_deref()));
    let (blenders, folders) = check_blenders(env, args);
    found.extend(blenders);
    found.push(check_sac(env.world.smart_app_control(), env.world.test_mode()));
    let mut files: Vec<(String, String, PathBuf)> = Vec::new();
    if let Some(dll) = dll {
        files.push(("DAZ 插件".into(), "DAZ Studio".into(), dll));
    }
    for (label, folder) in folders {
        files.push((format!("{label} 扩展的编译模块"), label, folder.join(core_module_rel())));
    }
    found.extend(check_code_integrity(env, &files));
    for f in &found {
        let mark = match f.mark {
            Mark::Fine => "✓",
            Mark::Problem => "✗",
            Mark::Note => "!",
            Mark::Unchecked => "–",
        };
        let _ = writeln!(out, "{mark} {}", f.text);
        if let Some(next) = &f.next {
            let _ = writeln!(out, "    下一步：{next}");
        }
    }
    let count = |m: Mark| found.iter().filter(|f| f.mark == m).count();
    let (problems, unchecked) = (count(Mark::Problem), count(Mark::Unchecked));
    let rest = if unchecked > 0 { format!("（{unchecked} 项查不了，见 –）") } else { String::new() };
    let line = if problems > 0 {
        format!("发现 {problems} 个问题{rest}，下一步见每个 ✗ 下面；处理后再运行一次诊断。")
    } else {
        format!("没有发现问题{rest}。")
    };
    let _ = writeln!(out, "{line}");
    u8::from(problems > 0)
}
