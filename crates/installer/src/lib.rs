// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The installer in `ropeway.exe` (root plan item 72): `ropeway install`, `uninstall` and `status`, and the menu a
//! double click on the program in the unzipped release package opens. It replaced Ferry's `ferry-install.exe`,
//! DazBlenderMCP's `dbmcp install` and the five `.cmd` files that started them.
//!
//! Five parts, any of which `--skip` leaves out:
//!
//! - `server`: this program copied to `%USERPROFILE%\.ropeway\server` (server.rs)
//! - `clients`: its registration as `daz` and `blender` in the AI clients that are here (clients.rs)
//! - `scripts`: the DAZ Scripts, into Daz Studio's first content directory (daz.rs)
//! - `plugin`: `dsp_Ropeway.dll`, into Daz Studio's `plugins` folder, as administrator (daz.rs)
//! - `blender`: the extension `ropeway`, into every Blender from 5.2 on (blender.rs)
//!
//! Each part takes over from Ferry (to 0.4.0) and DazBlenderMCP (to 0.2.0); when all have, their own files go (old.rs).
//! A step that changes something in Daz Studio or Blender needs that program closed: a user who can answer is asked to
//! close it, nothing here ever does, and the steps of one that still runs are skipped. What was installed is recorded in
//! `%USERPROFILE%\.ropeway\install.json`. `status` (status.rs) is read only.
//!
//! Tests pass --home <folder>: every step must then be redirected too (--content-dir, --daz-plugins,
//! BLENDER_USER_RESOURCES, CLAUDE_CONFIG_DIR), or it is refused, so a test never reaches the user's real setup.
//! Everything outside the file system goes through [`World`], which the unit tests replace. Messages for users are
//! Simplified Chinese.

pub mod blender;
pub mod clients;
pub mod daz;
pub mod env;
pub mod old;
pub mod report;
pub mod server;
pub mod status;
pub mod toml;
pub mod world;

#[cfg(test)]
mod tests;

pub(crate) use dazblender_mailbox::{mailbox, text};

use blender::Blenders;
use clients::{CLIENTS, Client};
use env::{BLENDER, DAZ_STUDIO, Env, Program, abspath, show};
use old::PRODUCTS;
use report::{Kind, Report};
use serde_json::json;
use std::cell::OnceCell;
use std::collections::BTreeSet;
use std::io::{self, Write};
use std::path::{Path, PathBuf};
use std::time::{Duration, SystemTime};
use world::{System, World};

/// The version of everything in the package (`cargo xtask build-release` checks that they agree).
pub const VERSION: &str = env!("CARGO_PKG_VERSION");
pub const EXE: &str = "ropeway.exe";
/// What `ropeway --version` prints before the version.
pub const NAME_EXE: &str = "ropeway";
/// How to run the installer again, in messages.
pub const INSTALL: &str = "双击发布包里的 ropeway.exe，选“安装”";
/// The commands, as the first argument.
pub const COMMANDS: [&str; 5] = ["install", "uninstall", "status", "diagnose", daz::AS_ADMIN];
/// The parts, in the order they are installed.
pub const PARTS: [&str; 5] = ["server", "clients", "scripts", "plugin", "blender"];
/// The ones for AI assistants alone: without them Daz Studio and Blender still exchange scenes.
const AI_PARTS: [&str; 2] = ["server", "clients"];

// ---- the command line -----------------------------------------------------------------------------------------------

#[derive(Debug, Clone, Copy, PartialEq, Default)]
pub enum Action {
    #[default]
    Install,
    Uninstall,
    Status,
}

#[derive(Debug, Default)]
pub struct Args {
    pub action: Action,
    pub skip: BTreeSet<String>,
    pub clients: Option<BTreeSet<String>>,
    pub blender: Vec<String>,
    pub daz_dir: Option<String>,
    pub package: Option<String>,
    pub yes: bool,
    // tests only: keep everything inside temporary folders
    pub home: Option<String>,
    pub content_dir: Vec<String>,
    pub daz_plugins: Option<String>,
    pub program_files: Option<String>,
    pub mailbox: Option<String>,
}

impl Args {
    fn has(&self, part: &str) -> bool {
        !self.skip.contains(part)
    }

    fn all_parts(&self) -> bool {
        self.skip.is_empty() && self.clients.is_none() && self.blender.is_empty()
    }

    fn clients(&self) -> Vec<Client> {
        let wanted = |c: &Client| self.clients.as_ref().is_none_or(|w| w.contains(c.key()));
        CLIENTS.into_iter().filter(|c| self.has("clients") && wanted(c)).collect()
    }
}

/// Why the command line was not run: help asked for, or an error (exit code 2).
#[derive(Debug, PartialEq)]
pub enum ParseStop {
    Help,
    Usage(String),
}

pub const USAGE: &str = "用法：ropeway install|uninstall|status [--skip 部分] [--clients 客户端] [--blender blender.exe] \
                         [--daz-dir 文件夹] [--package 文件夹] [--yes]";

pub const HELP: &str = "Ropeway 的安装、卸载和检查。双击发布包里的 ropeway.exe 有同样的菜单。

  install                   安装，或换成这个发布包的版本；旧版 Ferry 和 DazBlenderMCP 会一起换掉
  uninstall                 卸载
  status                    只读检查：装好了没有，哪里不对，怎么修（diagnose 是同一个命令）

  --skip 部分               跳过这些部分，逗号分隔：
                              server   给 AI 助手用的服务器（跳过它就也不登记）
                              clients  登记到 AI 客户端
                              scripts  DAZ 脚本
                              plugin   DAZ 插件
                              blender  Blender 扩展
                            只装 DAZ Studio 和 Blender 之间的互传：--skip server
  --clients 客户端          只登记到这些，逗号分隔：claude,claude-desktop,codex,cursor,dsh
  --blender blender.exe     只处理这个 blender.exe（可写多次）
  --daz-dir 文件夹          DAZ Studio 6 的安装文件夹（默认从注册表读）
  --package 文件夹          发布包文件夹（默认：ropeway.exe 所在的文件夹）
  --yes                     不问，直接做
  -h, --help                显示这段说明
";

/// The command line after the program's name: a command, then the options (`--name value` or `--name=value`). The ones
/// for tests are not in the help; --test-* go into `world` and need --home.
pub fn parse(argv: &[String]) -> Result<(Args, System), ParseStop> {
    let usage = |text: String| Err(ParseStop::Usage(text));
    let list = |v: &str| -> BTreeSet<String> {
        v.split(',').map(str::trim).filter(|s| !s.is_empty()).map(String::from).collect()
    };
    let (mut args, mut world, mut tests) = (Args::default(), System::default(), false);
    let mut rest = argv.iter();
    args.action = match rest.next().map(String::as_str) {
        Some("install") => Action::Install,
        Some("uninstall") => Action::Uninstall,
        Some("status" | "diagnose") => Action::Status,
        other => {
            return usage(format!("要做的事只能是 install、uninstall 或 status，不认识：{}", other.unwrap_or("（空）")));
        }
    };
    while let Some(arg) = rest.next() {
        let (name, inline) = match arg.split_once('=') {
            Some((name, value)) if name.starts_with("--") => (name, Some(value.to_string())),
            _ => (arg.as_str(), None),
        };
        match (name, &inline) {
            ("-h" | "--help", None) => return Err(ParseStop::Help),
            ("--yes", None) => {
                args.yes = true;
                continue;
            }
            _ => {}
        }
        const VALUED: [&str; 15] = [
            "--skip",
            "--clients",
            "--blender",
            "--daz-dir",
            "--package",
            "--home",
            "--content-dir",
            "--daz-plugins",
            "--program-files",
            "--mailbox",
            "--test-running",
            "--test-blender-state",
            "--test-sac",
            "--test-desktop",
            "--test-ci-events",
        ];
        if !VALUED.contains(&name) {
            return usage(format!("不认识的参数：{arg}"));
        }
        let Some(value) = inline.or_else(|| rest.next().filter(|v| !v.starts_with("--")).cloned()) else {
            return usage(format!("{name} 后面要跟一个值"));
        };
        tests |= name.starts_with("--test-");
        let number = |v: &str| if v == "none" { Ok(None) } else { v.parse::<u32>().map(Some) };
        let unknown = |given: &BTreeSet<String>, known: &[&str]| -> Option<ParseStop> {
            let wrong: Vec<&str> = given.iter().map(String::as_str).filter(|g| !known.contains(g)).collect();
            let text = || format!("{name} 只认 {}，不认识：{}", known.join(","), wrong.join(","));
            (!wrong.is_empty()).then(|| ParseStop::Usage(text()))
        };
        match name {
            "--skip" => {
                args.skip = list(&value);
                if let Some(stop) = unknown(&args.skip, &PARTS) {
                    return Err(stop);
                }
                if args.skip.contains("server") {
                    args.skip.insert("clients".to_string()); // nothing to register
                }
            }
            "--clients" => {
                let given = list(&value);
                if let Some(stop) = unknown(&given, &CLIENTS.map(Client::key)) {
                    return Err(stop);
                }
                args.clients = Some(given);
            }
            "--blender" => args.blender.push(value),
            "--daz-dir" => args.daz_dir = Some(value),
            "--package" => args.package = Some(value),
            "--home" => args.home = Some(value),
            "--content-dir" => args.content_dir.push(value),
            "--daz-plugins" => args.daz_plugins = Some(value),
            "--program-files" => args.program_files = Some(value),
            "--mailbox" => args.mailbox = Some(value),
            "--test-running" => world.running = Some(list(&value)),
            "--test-blender-state" => world.blender_state = Some(PathBuf::from(value)),
            "--test-ci-events" => world.ci_events = Some(PathBuf::from(value)), // a JSON list of event XML texts
            _ => match (name, number(&value)) {
                (_, Err(_)) => return usage(format!("{name}：不认识的值 {value}")),
                ("--test-sac", Ok(state)) => world.sac = Some(state),
                // when Claude desktop started, in seconds since 1970, or none: not running
                (_, Ok(s)) => {
                    let at = |s: u32| SystemTime::UNIX_EPOCH + Duration::from_secs(s.into());
                    world.desktop = Some(s.map(at));
                }
            },
        }
    }
    world.sandbox = args.home.is_some();
    if tests && !world.sandbox {
        return usage("--test-* 要和 --home 一起用".to_string());
    }
    Ok((args, world))
}

// ---- the commands ---------------------------------------------------------------------------------------------------

/// What stands in the way before any step: the package's other files, which are missing when the program was started
/// from inside the zip (Explorer unpacks only what is opened) or on its own.
fn missing_package(args: &Args, package: &Path) -> Option<String> {
    let folders = [("scripts", "Content"), ("plugin", "daz"), ("blender", "blender")];
    let needed: Vec<&str> = folders.iter().filter(|(part, _)| args.has(part)).map(|(_, f)| *f).collect();
    if needed.is_empty() || needed.iter().any(|f| package.join(f).is_dir()) {
        return None;
    }
    Some(format!(
        "{} 里没有发布包的其他文件（{}）：先把整个 zip 解压出来，再双击解压出来的 {EXE}。没有做任何改动。",
        show(package),
        needed.join("、")
    ))
}

/// Asks before the first change, when someone can answer; false: leave everything as it is.
fn go_ahead(env: &Env, args: &Args, report: &mut Report) -> bool {
    if args.yes {
        return true;
    }
    let answer = env.world.ask(report.out, "继续吗？[Y/n] ").unwrap_or_default();
    let yes = ["", "y", "yes", "是"].contains(&answer.trim().to_lowercase().as_str());
    if !yes {
        report.say("没有做任何改动。");
    }
    yes
}

/// How often a program that is ending is looked for again, and how many times before the user is asked again: Daz
/// Studio goes on for a while after its window has gone.
const LOOK_EVERY: Duration = Duration::from_millis(500);
const LOOKS: usize = 20;

/// Asks, when someone can answer, to close Daz Studio and Blender where they run and `changes` says that a step will
/// change something in them, and waits until they have ended. What the user leaves open ("s"), and what nobody can be
/// asked to close, stays open: the steps that need it closed skip themselves.
fn wait_closed(env: &Env, args: &Args, report: &mut Report, changes: &dyn Fn(Program) -> bool) {
    if args.yes {
        return;
    }
    // looked up once, and only for a program that runs: for an uninstall it starts Blenders of our own
    let programs = [DAZ_STUDIO, BLENDER].map(|program| (program, OnceCell::new()));
    let open = || {
        let running = env.world.processes();
        let open = programs.iter().filter(|(p, needed)| running.contains(p.0) && *needed.get_or_init(|| changes(*p)));
        open.map(|((_, name), _)| *name).collect::<Vec<_>>().join(" 和 ")
    };
    let (mut names, mut state) = (open(), "正开着");
    while !names.is_empty() {
        let prompt = format!("{names} {state}。保存好、全部关掉后按回车继续；输入 s 跳过用到它的步骤：");
        let Some(answer) = env.world.ask(report.out, &prompt) else { return };
        if ["s", "n"].contains(&answer.trim().to_lowercase().as_str()) {
            return; // "n": the end of input
        }
        names = open();
        if !names.is_empty() {
            report.say(&format!("正在等 {names} 退出（窗口关掉后，它可能还要收尾一会儿）……"));
        }
        for _ in 0..LOOKS {
            if names.is_empty() {
                break;
            }
            env.world.pause(LOOK_EVERY);
            names = open();
        }
        state = "还没有退出";
    }
}

/// The lines that say what of Ferry and DazBlenderMCP is here and will go.
fn announce_old(env: &Env, report: &mut Report) {
    for product in PRODUCTS {
        let mut found = old::parts(env, product);
        found.extend(old::files(env, product).iter().map(|p| show(p)));
        if !found.is_empty() {
            report.say(&format!("  旧版 {}：换掉并删除 {}", product.name(), found.join("、")));
        }
    }
}

fn versions(blenders: &Blenders) -> String {
    let found: Vec<String> = blenders.iter().map(|((a, b), _)| format!("{a}.{b}")).collect();
    if found.is_empty() { "（没找到 Blender 5.2 或更新的版本）".to_string() } else { found.join("、") }
}

fn or_none(found: Vec<&str>, none: &str) -> String {
    if found.is_empty() { none.to_string() } else { found.join("、") }
}

pub fn install(env: &Env, args: &Args, package: &Path, report: &mut Report) -> i32 {
    report.say(&format!("Ropeway {VERSION} 安装"));
    if let Some(why) = missing_package(args, package) {
        report.add(Kind::Fail, why, &[]);
        return 1;
    }
    let blenders =
        if args.has("blender") { blender::find(env, &args.blender, &blender::recorded(env)) } else { Vec::new() };
    let store = if args.has("blender") { blender::store(env, &args.blender) } else { String::new() };
    let (here, absent): (Vec<Client>, Vec<Client>) = args.clients().into_iter().partition(|c| c.detect(env));
    if args.has("scripts") {
        report.say("  DAZ 脚本：复制进 DAZ Studio 的内容目录（Scripts\\Ropeway）");
    }
    if args.has("plugin") {
        report.say("  DAZ 插件：复制进 DAZ Studio 的 plugins 文件夹（需要时会弹出 UAC，请点“是”）");
    }
    if args.has("blender") {
        report.say(&format!("  Blender 扩展装到：{}", versions(&blenders)));
        if !store.is_empty() {
            report.say(&format!("  微软商店版的 {store}：要自己装扩展，做法见最后"));
        }
    }
    if args.has("server") {
        report.say(&format!("  给 AI 助手用的服务器装到：{}", show(&env.installed_exe())));
    }
    if args.has("clients") {
        let names = here.iter().map(|c| c.label()).collect();
        report.say(&format!("  登记到：{}", or_none(names, "（没检测到 AI 客户端）")));
    }
    announce_old(env, report);
    if !go_ahead(env, args, report) {
        return 1;
    }
    wait_closed(env, args, report, &|program| {
        if program == BLENDER {
            return args.has("blender") && blender::to_install(env, package, &blenders);
        }
        let scripts = || {
            daz::scripts_to_install(env, package, &env.read_record())
                || daz::scripts_to_remove(env, &old::ferry_record(env))
        };
        args.has("scripts") && scripts() || args.has("plugin") && daz::plugin_to_install(env, package)
    });
    let mut record = env.read_record();
    if args.has("server") {
        if !report.step("AI 服务器", server::install(env)) {
            return 1;
        }
        record.insert("exe".into(), json!(show(&env.installed_exe())));
    }
    let entries = clients::entries(env);
    let mut done = Vec::new();
    for client in here {
        if report.step(&format!("登记到 {}", client.label()), client.install(env, &entries, &mut record)) {
            done.push(client.key().to_string());
        }
    }
    if args.has("clients") {
        env::add_listed(&mut record, "clients", done);
        let absent: Vec<&str> = absent.iter().map(|c| c.label()).collect();
        if !absent.is_empty() {
            report.add(Kind::Info, format!("没检测到 {}，没有登记", absent.join("、")), &[]);
        }
    }
    if args.has("scripts") {
        report.step(
            "DAZ 脚本",
            daz::install_scripts(env, package, &mut record).and_then(|mut notes| {
                let mut ferry = old::ferry_record(env);
                if ferry.contains_key("scripts") {
                    notes.extend(
                        daz::uninstall_scripts(env, &mut ferry)?.into_iter().map(|n| format!("旧版 Ferry：{n}")),
                    );
                }
                Ok(notes)
            }),
        );
    }
    if args.has("plugin") {
        report.step("DAZ 插件", daz::install_plugin(env, package, &mut record));
    }
    if args.has("blender") {
        let done = if blenders.is_empty() && !store.is_empty() {
            report::skipped("只有微软商店版的 Blender，安装程序运行不了它：扩展要自己装，装好后不用再运行一次")
        } else {
            blender::install(env, package, &blenders, &mut record)
        };
        report.step("Blender 扩展", done);
        blender::store_note(report, &store, package);
    }
    record.insert("version".into(), json!(VERSION));
    let (y, mo, d, h, mi, s) = win::local_time();
    record.insert("installed".into(), json!(format!("{y:04}-{mo:02}-{d:02} {h:02}:{mi:02}:{s:02}")));
    if let Err(why) = env.write_record(&record) {
        report.add(Kind::Fail, format!("安装记录：没有写好。{}", why.text()), &[]);
        return finish(report, args); // the old versions' records stay until ours is there
    }
    clean_old(env, report);
    finish(report, args)
}

/// Removes the old versions' own files, when there are any.
fn clean_old(env: &Env, report: &mut Report) {
    for product in PRODUCTS {
        if !old::files(env, product).is_empty() {
            report.step(&format!("清理旧版 {}", product.name()), old::clean(env, product));
        }
    }
}

pub fn uninstall(env: &Env, args: &Args, report: &mut Report) -> i32 {
    report.say(&format!("Ropeway {VERSION} 卸载"));
    let here: Vec<Client> = args.clients().into_iter().filter(|c| c.detect(env)).collect();
    let names = |part: &str, text: &'static str| args.has(part).then_some(text);
    let parts = [names("scripts", "DAZ 脚本"), names("plugin", "DAZ 插件"), names("blender", "Blender 扩展")];
    let mut going: Vec<&str> = parts.into_iter().flatten().collect();
    if args.has("clients") {
        going.push("AI 客户端里的登记");
    }
    if args.all_parts() {
        going.push("本机文件");
    }
    report.say(&format!("  删除：{}", going.join("、")));
    announce_old(env, report);
    if !go_ahead(env, args, report) {
        return 1;
    }
    let blenders =
        if args.has("blender") { blender::find(env, &args.blender, &blender::recorded(env)) } else { Vec::new() };
    wait_closed(env, args, report, &|program| {
        if program == BLENDER {
            return blender::to_remove(env, &blenders);
        }
        let scripts = || [env.read_record(), old::ferry_record(env)].iter().any(|r| daz::scripts_to_remove(env, r));
        args.has("scripts") && scripts() || args.has("plugin") && daz::plugin_to_remove(env)
    });
    let mut record = env.read_record();
    for client in here {
        report.step(&format!("从 {} 移除登记", client.label()), client.uninstall(env));
    }
    if args.has("scripts") {
        report.step(
            "DAZ 脚本",
            daz::uninstall_scripts(env, &mut record).and_then(|mut notes| {
                let mut ferry = old::ferry_record(env);
                if ferry.contains_key("scripts") {
                    notes.extend(
                        daz::uninstall_scripts(env, &mut ferry)?.into_iter().map(|n| format!("旧版 Ferry：{n}")),
                    );
                }
                Ok(notes)
            }),
        );
    }
    if args.has("plugin") {
        report.step("DAZ 插件", daz::uninstall_plugin(env, &mut record));
    }
    if args.has("blender") {
        report.step("Blender 扩展", blender::uninstall(env, &blenders, &mut record));
        let store = blender::store(env, &args.blender);
        if !store.is_empty() {
            let how = "自己装过扩展的话，在它的 编辑 > 偏好设置 > 获取扩展 里卸载 Ropeway";
            report.add(Kind::Note, format!("微软商店版的 {store}：安装程序运行不了它。{how}"), &[]);
        }
    }
    clean_old(env, report);
    if args.all_parts() && report.count(Kind::Fail) + report.count(Kind::Skip) == 0 {
        report.step("本机文件", server::remove_data(env));
    } else {
        if let Err(why) = env.write_record(&record) {
            report.add(Kind::Fail, format!("安装记录：没有写好。{}", why.text()), &[]);
        }
        let title = format!("{} 先留着：还有没卸载完的部分，处理后再运行一次", show(&env.data()));
        report.add(Kind::Info, title, &[]);
    }
    finish(report, args)
}

/// The closing line; 1 when a step failed.
fn finish(report: &mut Report, args: &Args) -> i32 {
    let what = if args.action == Action::Uninstall { "卸载" } else { "安装" };
    let (failed, skipped) = (report.count(Kind::Fail), report.count(Kind::Skip));
    let line = if failed > 0 {
        format!("{what}有 {failed} 步没有完成，见上面的 ✗。")
    } else if skipped > 0 {
        format!("{what}完成，有 {skipped} 步跳过，见上面的 –；处理后再运行一次。")
    } else if args.action == Action::Install {
        let mut line = "安装完成。重开 DAZ Studio 和 Blender 后就能用（DAZ：File > Send To；Blender：3D 视图侧栏 > \
                        Ropeway）。"
            .to_string();
        if args.has("clients") {
            line += "AI 客户端也要重开，之后有 daz 和 blender 两个服务器。";
        }
        line
    } else {
        format!("{what}完成。")
    };
    report.say(&line);
    i32::from(failed > 0)
}

// ---- running it -----------------------------------------------------------------------------------------------------

/// Runs one command in `env`.
pub fn run(env: &Env, args: &Args, out: &mut dyn Write) -> i32 {
    // the package is the folder this program is in, unless --package says otherwise
    let package = match args.package.as_deref() {
        Some(p) if !p.is_empty() => abspath(p),
        _ => env.exe.parent().map(Path::to_path_buf).unwrap_or_default(),
    };
    let mut report = Report::new(out);
    match args.action {
        Action::Install => install(env, args, &package, &mut report),
        Action::Uninstall => uninstall(env, args, &mut report),
        Action::Status => status::status(env, args, &package, &mut report),
    }
}

/// `ropeway <one of COMMANDS> [options]`; the exit code.
pub fn main(argv: &[String]) -> i32 {
    if argv.first().is_some_and(|a| a == daz::AS_ADMIN) {
        return daz::as_admin(&argv[1..]);
    }
    let (args, world) = match parse(argv) {
        Ok(parsed) => parsed,
        Err(ParseStop::Help) => {
            print!("{USAGE}\n\n{HELP}");
            return 0;
        }
        Err(ParseStop::Usage(error)) => {
            eprintln!("{USAGE}\n错误：{error}");
            return 2;
        }
    };
    run(&Env::new(&world, env::process_vars(), &args), &args, &mut io::stdout())
}

const MENU: &str = "
  1  安装（DAZ Studio、Blender、AI 助手）
  2  只装 DAZ Studio 和 Blender 之间的互传，不装 AI 助手
  3  检查：装好了没有，哪里不对（只读，不改任何东西）
  4  卸载
  0  退出
";

/// The command a number in the menu stands for; None: leave.
fn choice(answer: &str) -> Result<Option<Args>, ()> {
    let action = |action| Args { action, ..Args::default() };
    match answer {
        "1" => Ok(Some(action(Action::Install))),
        "2" => {
            let skip = AI_PARTS.iter().map(|p| p.to_string()).collect();
            Ok(Some(Args { skip, ..action(Action::Install) }))
        }
        "3" => Ok(Some(action(Action::Status))),
        "4" => Ok(Some(action(Action::Uninstall))),
        "0" | "n" | "q" => Ok(None), // "n": the end of input
        _ => Err(()),
    }
}

/// What a double click opens: asks what to do, does it with `run`, and keeps the window open until Enter. After a check
/// the menu comes back, to install or repair what it found; Enter alone then leaves, so that it starts nothing.
pub fn menu_with(world: &dyn World, out: &mut dyn Write, run: &mut dyn FnMut(&Args, &mut dyn Write) -> i32) -> i32 {
    let _ = writeln!(out, "Ropeway {VERSION}{MENU}");
    let mut checked = None; // the last check's exit code
    loop {
        let enter = if checked.is_some() { "0" } else { "1" };
        let Some(answer) = world.ask(out, &format!("输入数字后按回车（直接按回车是 {enter}）：")) else { return 1 };
        let answer = answer.trim();
        let args = match choice(if answer.is_empty() { enter } else { answer }) {
            Ok(Some(args)) => args,
            Ok(None) => return checked.unwrap_or(0),
            Err(()) => {
                let _ = writeln!(out, "没有这一项：{answer}");
                continue;
            }
        };
        let _ = writeln!(out);
        // whatever happens in it, the window stays open for the user to read
        let done = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| run(&args, out)));
        let code = done.unwrap_or(1);
        if args.action != Action::Status {
            world.ask(out, "\n按回车键关闭这个窗口。");
            return code;
        }
        let _ = writeln!(out, "{MENU}");
        checked = Some(code);
    }
}

/// [`menu_with`] for this process.
pub fn menu() -> i32 {
    let world = System::default();
    menu_with(&world, &mut io::stdout(), &mut |args, out| run(&Env::new(&world, env::process_vars(), args), args, out))
}
