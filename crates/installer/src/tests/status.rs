// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `ropeway status`: each check fine, missing and blocked. It must change no file it reads.

use super::*;
use crate::status::{CiBlock, ci_block, last_start};

const LOADED: &str = "[VERBOSE] :: \tdsp_Ropeway.dll successfully loaded";
const FIX: &str = "    修法：关掉 DAZ Studio 和 Blender，双击发布包里的 ropeway.exe（装过的话 \
                   %USERPROFILE%\\.ropeway\\server 里也有一份），选“安装”";
const SAC: &str = "VerifiedAndReputableDesktop";

/// Runs status: (exit code, what it printed). Everything but the fake Blenders' profiles must stay as it is.
fn status(c: &Case, env: &Env) -> (i32, String) {
    let digests = || -> Vec<(String, String)> {
        let files = files_under(c.root()).into_iter().filter(|f| !f.starts_with("blender-profiles"));
        files.map(|f| (f.clone(), sha256::file(&c.root().join(&f)).unwrap())).collect()
    };
    let before = digests();
    let r = run(env, &["status"]);
    assert_eq!(digests(), before, "status changed a file\n{}", r.1);
    r
}

/// The report line that starts with `start`, and the "how to fix it" line under it (empty when none).
fn line<'a>(out: &'a str, start: &str) -> (&'a str, &'a str) {
    let lines: Vec<&str> = out.lines().collect();
    let i = lines.iter().position(|l| l.starts_with(start)).unwrap_or_else(|| panic!("no line {start:?} in\n{out}"));
    (lines[i], lines.get(i + 1).filter(|l| l.starts_with("    修法：")).copied().unwrap_or(""))
}

/// The line of what is fine.
fn fine(out: &str) -> &str {
    line(out, "✓ 正常：").0
}

/// The line of what is not there or cannot be checked.
fn other(out: &str) -> &str {
    line(out, "– 没有装、没有开或者查不了，不用处理：").0
}

/// Daz Studio's log: one start per item, each with the line given for our plugin (None: no line). Starts are dated
/// 2026-12-10, -11, ...
fn write_daz_log(env: &Env, starts: &[Option<&str>]) -> PathBuf {
    let mut text = String::new();
    for (i, line) in starts.iter().enumerate() {
        let day = format!("2026-12-1{i}");
        text += &format!("{day} 16:04:59.710 +++++++++++++++ Daz Studio 6.26.2026.30901 starting +++++++++++++++++\n");
        text += &format!("{day} 16:05:02.924 [INFO] :: Loading plugins...\n");
        text += &format!("{day} 16:05:02.927 [VERBOSE] :: \tdsp_ClothesSimulation.dll successfully loaded\n");
        if let Some(line) = line {
            text += &format!("{day} 16:05:02.930 {line}\n");
        }
        text += &format!("{day} 16:05:04.238 [INFO] :: Ropeway: plugin 0.5.0 started\n");
        text += &format!("{day} 16:05:04.261 [INFO] :: DAZ Studio started\n");
    }
    let path = env.roaming().join("DAZ 3D").join("Studio6").join("log.txt");
    write(&path, text);
    path
}

/// Makes `path` look written an hour ago.
fn an_hour_old(path: &Path) {
    let file = fs::File::options().write(true).open(path).unwrap();
    file.set_modified(SystemTime::now() - Duration::from_secs(3600)).unwrap();
}

/// `t` as an event's SystemTime: "2026-12-11T04:35:02.1234567Z".
fn utc_text(t: SystemTime) -> String {
    let since = t.duration_since(SystemTime::UNIX_EPOCH).unwrap();
    let secs = since.as_secs() as i64;
    let (y, m, d) = mailbox::civil(secs.div_euclid(86_400));
    let s = secs.rem_euclid(86_400);
    format!("{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}.{:07}Z", s / 3600, s / 60 % 60, s % 60, since.subsec_nanos() / 100)
}

/// A Code Integrity block event as Windows writes it (made after this machine's template of event 3077: version 5 with
/// PolicyName, version 0 without), `q` its attribute quote. Not a real event: Smart App Control is off here.
fn event(file: &str, policy: Option<&str>, time: &str, q: char) -> String {
    let data = |name: &str, value: &str| format!("<Data Name={q}{name}{q}>{value}</Data>");
    let mut fields = vec![data("FileNameLength", "70"), data("File Name", file), data("Status", "0xc0e90002")];
    if let Some(p) = policy {
        fields.extend([data("PolicyNameLength", "27"), data("PolicyName", p), data("PolicyIDLength", "4")]);
    }
    format!(
        "<Event xmlns={q}http://schemas.microsoft.com/win/2004/08/events/event{q}><System><Provider \
         Name={q}Microsoft-Windows-CodeIntegrity{q}/><EventID>3077</EventID><Version>{}</Version>\
         <TimeCreated SystemTime={q}{time}{q}/></System><EventData>{}</EventData></Event>",
        if policy.is_some() { 5 } else { 0 },
        fields.join("")
    )
}

/// The event for the installed `file`, written as a device path.
fn blocked(file: &Path, at: SystemTime, policy: Option<&str>) -> String {
    let shown = show(file);
    let tail = if shown.as_bytes().get(1) == Some(&b':') { &shown[2..] } else { shown.as_str() };
    event(&format!(r"\Device\HarddiskVolume3{tail}"), policy, &utc_text(at), '\'')
}

/// A Case with everything installed, and Daz Studio started since (its log says it loaded the plugin).
fn installed() -> Case {
    let c = Case::new();
    {
        let env = c.env(&ALL);
        assert_eq!(run(&env, &INSTALL_IT).0, 0);
        write_daz_log(&env, &[Some(LOADED)]);
    }
    c
}

#[test]
fn nothing_wrong_after_an_install() {
    let c = installed();
    let env = c.env(&ALL);
    let (code, out) = status(&c, &env);
    assert_eq!(
        out,
        "Ropeway 0.5.0 检查：只读，不改任何东西。
✓ 正常：AI 服务器 0.5.0（与发布包里的相同）、Blender 5.2 扩展 0.5.0、Blender 5.3 扩展 0.5.0、\
         DAZ 脚本（2 个文件，与发布包里的相同）、DAZ 插件（与发布包里的相同）、\
         DAZ Studio 最近一次启动（2026-12-10 16:04:59）载入了插件 0.5.0、智能应用控制（关着）、\
         代码完整性（最近 0 条拦截记录里没有 DAZ 插件）
– 没有装、没有开或者查不了，不用处理：没检测到 Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）、dsh；\
         DAZ Studio 现在没有在监听（用的时候打开它就行）；Blender 现在没有在监听（用的时候打开它就行）
没有发现问题。
"
    );
    assert_eq!(code, 0);
    c.assert_real_untouched();
    // the installed program checks against the files kept beside it, and without them against the record
    let mut alone = c.env(&ALL);
    alone.exe = alone.installed_exe();
    let (code, out) = status(&c, &alone);
    assert!(code == 0 && fine(&out).contains("、DAZ 脚本（2 个文件，与发布包里的相同）、"), "{out}");
    fs::remove_dir_all(alone.server_dir().join("Content")).unwrap();
    let (code, out) = status(&c, &alone);
    assert_eq!(code, 0, "{out}");
    assert!(fine(&out).contains("、DAZ 脚本（2 个文件，与装的时候相同）、"), "{out}");
    assert!(fine(&out).starts_with("✓ 正常：AI 服务器 0.5.0、"), "{out}");
}

/// Root plan item 136: what is wrong comes first, with how to fix it.
#[test]
fn one_problem_comes_first() {
    let c = installed();
    let env = c.env(&ALL);
    let script = c.scripts().join("dbb_export.js");
    write(&script, "// export 0.0.9\n");
    let (code, out) = status(&c, &env);
    let expected = format!(
        "Ropeway 0.5.0 检查：只读，不改任何东西。
✗ DAZ 脚本：{} 里有 1 个文件与发布包里的不同（别的版本或改过）：dbb_export.js
    修法：用同一个发布包：关掉 DAZ Studio 和 Blender，双击发布包里的 ropeway.exe（装过的话 \
         %USERPROFILE%\\.ropeway\\server 里也有一份），选“安装”
✓ 正常：AI 服务器 0.5.0（与发布包里的相同）、Blender 5.2 扩展 0.5.0、Blender 5.3 扩展 0.5.0、\
         DAZ 插件（与发布包里的相同）、DAZ Studio 最近一次启动（2026-12-10 16:04:59）载入了插件 0.5.0、\
         智能应用控制（关着）、代码完整性（最近 0 条拦截记录里没有 DAZ 插件）
– 没有装、没有开或者查不了，不用处理：没检测到 Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）、dsh；\
         DAZ Studio 现在没有在监听（用的时候打开它就行）；Blender 现在没有在监听（用的时候打开它就行）
发现 1 个问题，修法见上面每个 ✗ 下面；修好后再检查一次。
",
        show(&c.scripts())
    );
    assert_eq!(out, expected);
    assert_eq!(code, 1);
}

/// Root plan item 136: every problem before what the user may want to do, that before what is fine.
#[test]
fn several_problems_come_first_then_what_to_do() {
    let c = installed();
    let env = c.env(&ALL);
    let dll = c.plugins().join(DLL);
    c.profile("5.2").enable(OURS, false);
    fs::remove_file(&dll).unwrap();
    write_daz_log(&env, &[None]);
    c.world.sac.set(Some(2));
    let (code, out) = status(&c, &env);
    let expected = format!(
        "Ropeway 0.5.0 检查：只读，不改任何东西。
✗ Blender 5.2：扩展已安装，没有启用
    修法：在 Blender 的 编辑 > 偏好设置 > 插件 里启用 Ropeway，或者关掉 DAZ Studio 和 Blender，双击发布包里的 \
         ropeway.exe（装过的话 %USERPROFILE%\\.ropeway\\server 里也有一份），选“安装”
✗ DAZ 插件：没有安装（{}）
    修法：关掉 DAZ Studio 和 Blender，双击发布包里的 ropeway.exe（装过的话 %USERPROFILE%\\.ropeway\\server \
         里也有一份），选“安装”，弹出 UAC 时点“是”
! DAZ 日志：DAZ Studio 最近一次启动（2026-12-10 16:04:59）没有载入插件（没有安装）：装好插件后重开 DAZ Studio
! 智能应用控制：评估模式，现在只记录不拦，不用处理；Windows 之后可能自动打开或关掉它，Ropeway 用不了时再检查一次
✓ 正常：AI 服务器 0.5.0（与发布包里的相同）、Blender 5.3 扩展 0.5.0、DAZ 脚本（2 个文件，与发布包里的相同）
– 没有装、没有开或者查不了，不用处理：没检测到 Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）、dsh；\
         代码完整性：没有装好的插件或扩展可查；DAZ Studio 现在没有在监听（用的时候打开它就行）；\
         Blender 现在没有在监听（用的时候打开它就行）
发现 2 个问题，修法见上面每个 ✗ 下面；修好后再检查一次。
",
        show(&dll)
    );
    assert_eq!(out, expected);
    assert_eq!(code, 1);
}

#[test]
fn it_names_what_is_missing() {
    let c = Case::new();
    let env = c.env(&ALL);
    c.world.sac.set(None);
    *c.world.ci_events.borrow_mut() = Err(5);
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    assert_eq!(line(&out, "✗ AI 服务器：没有安装").1, format!("    修法：{INSTALL}"), "{out}");
    assert_eq!(line(&out, "✗ DAZ 脚本：DAZ Studio 的内容目录").1, FIX, "{out}");
    assert_eq!(line(&out, "✗ DAZ 插件：没有安装").1, format!("{FIX}，弹出 UAC 时点“是”"), "{out}");
    for v in VERSIONS {
        assert!(line(&out, &format!("✗ Blender {v}：没有安装扩展")).1.starts_with(FIX), "{out}");
    }
    for unread in [
        "没有 DAZ 日志 ",
        "读不到智能应用控制的状态",
        "代码完整性：读不了 Windows 的日志 Microsoft-Windows-CodeIntegrity/Operational",
    ] {
        assert!(other(&out).contains(unread), "{unread}\n{out}");
    }
    assert!(out.ends_with("发现 5 个问题，修法见上面每个 ✗ 下面；修好后再检查一次。\n"), "{out}");
    c.assert_real_untouched();
}

/// With only the transfer installed (the menu's second entry), a missing AI side is no problem; a registration of ours
/// that starts nothing is.
#[test]
fn the_ai_side_left_out_is_not_a_problem() {
    let c = Case::new();
    let env = c.env(&ALL);
    write(&env.home.join(".codex").join("config.toml"), "model = \"gpt-6\"\n");
    assert_eq!(run(&env, &["install", "--yes", "--skip", "server"]).0, 0);
    write_daz_log(&env, &[Some(LOADED)]);
    let (code, out) = status(&c, &env);
    assert_eq!(code, 0, "{out}");
    assert!(other(&out).contains("：AI 服务器没有装（只装了互传）；"), "{out}");
    assert!(!out.contains("Codex"), "{out}");
    let entries = clients::entries(&env);
    Client::Codex.install(&env, &entries, false, &mut serde_json::Map::new()).unwrap();
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let fix = line(&out, "✗ Codex：登记着 AI 服务器，但它没有安装").1;
    let labels: Vec<&str> = fix.split('“').skip(1).filter_map(|t| t.split('”').next()).collect();
    assert_eq!(labels, ["安装", "卸载", "只装 DAZ Studio 和 Blender 之间的互传"], "{out}");
    assert!(labels.iter().all(|label| MENU.contains(&format!("  {label}"))), "as the menu names them\n{fix}");
}

#[test]
fn the_server() {
    let c = installed();
    let env = c.env(&ALL);
    write(&env.installed_exe(), "MZ ropeway 0.4.9"); // another version's
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    assert!(line(&out, "✗ AI 服务器 0.4.9：和这个发布包（0.5.0）里的不同").1.contains("用这个发布包"), "{out}");
    write(&env.installed_exe(), "cut off");
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ AI 服务器：");
    assert!(what.contains("运行不了（not a program）") && fix.contains("智能应用控制"), "{out}");
}

#[test]
fn the_scripts() {
    let c = installed();
    let env = c.env(&ALL);
    let folder = c.scripts();
    // changed: another version of one file
    write(&folder.join("dbb_export.js"), "// export 0.0.9\n");
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ DAZ 脚本：");
    assert!(what.ends_with("里有 1 个文件与发布包里的不同（别的版本或改过）：dbb_export.js"), "{out}");
    assert!(fix.contains("同一个发布包"), "{out}");
    // missing: one file
    fs::remove_file(folder.join("dbb_export.js")).unwrap();
    let out = status(&c, &env).1;
    assert!(line(&out, "✗ DAZ 脚本：").0.ends_with("缺 1 个文件：dbb_export.js"), "{out}");
    // all missing from the first content directory, but in another one: Daz Studio finds them there
    let other = c.root().join("other library");
    copy_tree(&scripts_in(&c.pkg), &other.join("Scripts").join("Ropeway"));
    fs::remove_dir_all(&folder).unwrap();
    let mut env = c.env(&ALL);
    env.content_dirs.push(other.clone());
    let (code, out) = status(&c, &env);
    assert!(line(&out, "! DAZ 脚本：不在 ").0.contains(&format!("在 {}", show(&other))), "{out}");
    assert_eq!(code, 0, "{out}");
}

#[test]
fn the_plugin() {
    let c = installed();
    let env = c.env(&ALL);
    let dll = c.plugins().join(DLL);
    write(&dll, "MZ another version");
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ DAZ 插件：");
    assert!(what.ends_with("与发布包里的不同（别的版本）") && fix.contains("同一个发布包"), "{out}");
    fs::remove_file(&dll).unwrap();
    write_daz_log(&env, &[None]);
    let out = status(&c, &env).1;
    assert!(line(&out, "✗ DAZ 插件：没有安装").1.contains("UAC"), "{out}");
    // without the plugin the log has no line about it: nothing to fix there
    line(&out, "! DAZ 日志：DAZ Studio 最近一次启动（2026-12-10 16:04:59）没有载入插件（没有安装）");
}

#[test]
fn the_daz_log() {
    let c = installed();
    let env = c.env(&ALL);
    let log = write_daz_log(&env, &[Some(LOADED), Some("[WARNING] :: \tdsp_Ropeway.dll is manually disabled")]);
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ DAZ 日志：");
    assert_eq!(
        what,
        "✗ DAZ 日志：DAZ Studio 最近一次启动（2026-12-11 16:04:59）没有载入插件：dsp_Ropeway.dll is manually disabled"
    );
    assert!(fix.contains("About Installed Plugins"), "{out}");
    let refused =
        "[WARNING] :: \tdsp_Ropeway.dll cannot be loaded - it was made for an unsupported version of Daz Studio";
    write_daz_log(&env, &[Some(refused)]);
    assert!(line(&status(&c, &env).1, "✗ DAZ 日志：").1.contains("6.26"));
    // loaded, but an environment variable keeps it from listening
    write_daz_log(&env, &[Some(LOADED)]);
    let text = fs::read_to_string(&log).unwrap();
    write(&log, text.replace("0.5.0 started\n", "0.5.0 started, not listening (ROPEWAY_LISTEN=0)\n"));
    let (code, out) = status(&c, &env);
    let said = "插件 0.5.0 已启动，但环境变量 ROPEWAY_LISTEN=0 让它不接收";
    assert!(code == 0 && line(&out, "! DAZ 日志：").0.contains(said), "{out}");
    // no line for an installed plugin: Windows did not let it load
    write_daz_log(&env, &[None]);
    let out = status(&c, &env).1;
    assert!(line(&out, "✗ DAZ 日志：").0.contains("没有提到插件"), "{out}");
    // ... unless it was installed after that start
    an_hour_old(&log);
    let (code, out) = status(&c, &env);
    line(&out, "! DAZ 日志：插件是在DAZ Studio 最近一次启动（2026-12-10 16:04:59）之后装上的");
    assert_eq!(code, 0, "{out}");
    // a start that loaded an earlier copy (the real setup on 2026-12-18: 0.3.0 in the log, 0.4.0 installed later)
    an_hour_old(&write_daz_log(&env, &[Some(LOADED)]));
    let (code, out) = status(&c, &env);
    let what = line(&out, "! DAZ 日志：DAZ Studio 最近一次启动（2026-12-10 16:04:59）载入了插件").0;
    assert!(code == 0 && what.ends_with("现在的插件是之后装上的，重开 DAZ Studio 才会载入"), "{out}");
}

#[test]
fn a_blender_extension() {
    let c = installed();
    let env = c.env(&ALL);
    c.world.ext_blocked.set(true);
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ Blender 5.3：");
    assert!(what.contains("已启用，但载入失败") && fix.contains("Ropeway could not load"), "{out}");
    c.world.ext_blocked.set(false);
    c.profile("5.2").enable(OURS, false);
    write(&c.profile("5.3").extension("user_default", EXT_ID).join("blender_manifest.toml"), "0.4.9");
    let out = status(&c, &env).1;
    // the names of the tabs in Blender's preferences: an extension is enabled among the add-ons
    let fix = line(&out, "✗ Blender 5.2：扩展已安装，没有启用").1;
    assert!(fix.contains("编辑 > 偏好设置 > 插件 里启用 Ropeway"), "{out}");
    line(&out, "✗ Blender 5.3：扩展是 0.4.9，应该是 0.5.0");
}

#[test]
fn smart_app_control() {
    let c = Case::new();
    let env = c.env(&ALL);
    c.world.sac.set(Some(1));
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    assert!(line(&out, "✗ 智能应用控制：开着").1.contains("Windows 安全中心"), "{out}");
    // what is on but has blocked nothing of ours is worth knowing, no more
    let c = installed();
    let env = c.env(&ALL);
    for (state, start) in
        [(1, "! 智能应用控制：开着"), (2, "! 智能应用控制：评估模式"), (9, "! 智能应用控制：状态值 9")]
    {
        c.world.sac.set(Some(state));
        let (code, out) = status(&c, &env);
        line(&out, start);
        assert_eq!(code, 0, "{out}");
    }
}

#[test]
fn code_integrity() {
    let c = installed();
    let env = c.env(&ALL);
    let dll = c.plugins().join(DLL);
    let module = c.profile("5.3").extension("user_default", EXT_ID).join(if cfg!(windows) {
        "dbb_format.pyd"
    } else {
        "dbb_format.abi3.so"
    });
    write(&module, "MZ module");
    let later = SystemTime::now() + Duration::from_secs(60);
    let before = SystemTime::now() - Duration::from_secs(3600);
    let set = |events: Vec<String>| *c.world.ci_events.borrow_mut() = Ok(events);
    // Smart App Control blocked the installed plugin
    c.world.sac.set(Some(1));
    set(vec![blocked(&c.root().join("elsewhere.dll"), later, Some(SAC)), blocked(&dll, later, Some(SAC))]);
    let out = status(&c, &env).1;
    let (what, fix) = line(&out, "✗ 代码完整性：DAZ 插件 ");
    assert!(
        what.ends_with("被智能应用控制拦下，DAZ Studio 载入不了它（事件 3077）") && fix.contains("智能应用控制设置里关掉它"),
        "{out}"
    );
    // a block from before the file was put there was another copy; Smart App Control's blocks end when it is off
    set(vec![blocked(&dll, before, Some(SAC))]);
    let out = status(&c, &env).1;
    assert!(fine(&out).contains("代码完整性（最近 1 条拦截记录里没有 DAZ 插件、Blender 5.3 扩展的编译模块）"), "{out}");
    c.world.sac.set(Some(0));
    set(vec![blocked(&dll, later, Some(SAC))]);
    assert_eq!(status(&c, &env).0, 0);
    // another policy, and the extension's compiled module
    set(vec![blocked(&module, later, Some("Contoso Lockdown"))]);
    let (code, out) = status(&c, &env);
    assert_eq!(code, 1, "{out}");
    let (what, fix) = line(&out, "✗ 代码完整性：Blender 5.3 扩展的编译模块 ");
    assert!(what.ends_with("被应用控制策略 Contoso Lockdown 拦下，Blender 5.3 载入不了它（事件 3077）"), "{out}");
    assert!(fix.contains("管理员"), "{out}");
    // an event of the version without a policy name
    set(vec![blocked(&dll, later, None)]);
    let out = status(&c, &env).1;
    assert!(line(&out, "✗ 代码完整性：DAZ 插件 ").0.contains("被Windows 的应用控制拦下"), "{out}");
}

#[test]
fn programs_that_listen() {
    let c = installed();
    let env = c.env(&ALL);
    let presence = |app: &str, version: &str, action: &str| {
        let now = utc_text(SystemTime::now());
        let now = format!("{}Z", &now[..19]); // to the second, which the mailbox's times allow
        let program = json!({"app": mailbox::app_name(app), "app_version": "1", "plugin_version": version});
        let record = json!({"format": "ropeway-mailbox", "format_version": "0.1", "pid": std::process::id(),
                            "started": now, "updated": now, "program": program, "busy": false,
                            "actions": [action], "tools": []});
        let file = env.mailbox_root().join("presence").join(format!("{app}-{}.json", std::process::id()));
        write(&file, record.to_string());
    };
    presence("daz", "0.5.0", "run_tool");
    presence("blender", "0.4.9", "import_package"); // the AI side off in its preferences
    let (code, out) = status(&c, &env);
    assert_eq!(code, 0, "{out}");
    let pid = std::process::id();
    assert!(fine(&out).ends_with(&format!("、DAZ Studio（进程 {pid}）在监听")), "{out}");
    line(&out, &format!("! Blender（进程 {pid}）在监听，但它载入的是 0.4.9，装着的是 0.5.0：重开 Blender"));
}

#[test]
fn a_daz_log_is_read_from_its_last_start() {
    let start = |day: &str| format!("2026-12-{day}.710 +++ Daz Studio 6.26 starting +++");
    let text = format!("a\n{}\nb\n{}\nc\n", start("17 16:04:59"), start("18 08:00:00"));
    let (time, lines) = last_start(&text);
    assert_eq!((time.as_deref(), lines), (Some("2026-12-18 08:00:00"), vec![start("18 08:00:00").as_str(), "c"]));
    assert_eq!(last_start("x\ny"), (None, vec!["x", "y"]));
}

#[test]
fn block_events_are_read_as_windows_writes_them() {
    let file = r"\Device\HarddiskVolume3\Program Files\DAZ 3D &amp; co\plugins\dsp_Ropeway.dll";
    let at = SystemTime::UNIX_EPOCH + Duration::new(1_796_963_702, 123_456_700); // 2026-12-11 is day 20798
    for q in ['\'', '"'] {
        assert_eq!(
            ci_block(&event(file, Some(SAC), "2026-12-11T04:35:02.1234567Z", q)),
            Some(CiBlock {
                time: Some(at),
                file: r"\Device\HarddiskVolume3\Program Files\DAZ 3D & co\plugins\dsp_Ropeway.dll".into(),
                policy: SAC.into()
            })
        );
    }
    let old = ci_block(&event("x.dll", None, "bad", '\'')).unwrap(); // version 0, a time it cannot read
    assert_eq!((old.file.as_str(), old.policy.as_str(), old.time), ("x.dll", "", None));
    assert_eq!(ci_block("<Event><EventData><Data Name='Status'>0</Data></EventData></Event>"), None);
    let odd = ci_block(&event("a &lt;b&gt; &amp;amp; &#x41;&#66; &bogus; &", None, "", '"')).unwrap();
    assert_eq!(odd.file, "a <b> &amp; AB &bogus; &");
}
