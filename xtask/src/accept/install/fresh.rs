// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The part `fresh` of `accept install`: a home without anything of ours, then with the release installed, used, broken,
//! mended and removed.

use super::clients::{self, CODEX, CODEX_WITHOUT_DAZ, DSH, DSH_WITHOUT_DAZ, cursor, desktop, desktop_old, dumps,
    load_json, old, or_empty, other, read, write};
use super::{EXE, EXTENSION, Home, NAMES, Run, VERSIONS, below, captured, digest, names, reaches, running, shown};
use crate::accept::transfer;
use crate::accept::daz::run_json;
use crate::blender::Blenders;
use crate::live::{get, normcase, py_eq, py_str, tail, truthy, wait_until};
use crate::util;
use dazblender_mailbox::mailbox;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};

const REFUSED: &str = "测试模式（--home）下要同时";
const HIDDEN: &str = "项目 E:/game 的本地登记 daz 会盖住这次的登记";

pub fn run(run: &mut Run, with_daz: bool) {
    let h = Home::new(run.base.join("新装"));
    seed(&h);
    refusals(run, &h);
    blender_running(run, &h);
    another_blender(run);
    let out = run.install(&h, "fresh");
    run.check("the Claude Code project-local `daz` that hides the new one is reported with its fix",
        out.contains(HIDDEN) && out.contains("claude mcp remove daz -s local"), json!(tail(&out, 1500)));
    let reg = run.installed(&h, "fresh");
    clients_kept(run, &h);
    claude_connects(run, &h);
    run.healthy(&h, "fresh", &["! 项目 "]);
    use_blender(run, &h, &reg);
    imports(run, &h);
    if with_daz {
        super::daz::run(run, &h, &reg);
    }
    broken_module(run, &h);
    run.uninstalled(&h, "fresh");
}

/// The state before the install: old `daz` registrations (DazScriptServer's) and entries of other servers.
fn seed(h: &Home) {
    // Claude Code 2.1.337 checks servers in `claude mcp list` only in a trusted folder: trust the one it runs in
    let mut projects = Map::new();
    projects.insert("E:/game".into(), json!({"mcpServers": {"daz": old()}}));
    projects.insert(util::slashes(&h.base), json!({"hasTrustDialogAccepted": true}));
    write(&h.claude_json(), &dumps(&json!({"mcpServers": {"daz": old(), "other": other()}, "projects": projects}), true));
    write(&h.codex_toml(), CODEX);
    write(&h.cursor_json(), &dumps(&cursor(), true));
    write(&h.desktop_json(), &dumps(&desktop_old(), false));
    for profile in ["desktop", "web"] {
        write(&h.dsh.join("profiles").join(profile).join("cordis.yml"), "brand: deepseek\n");
    }
    write(&h.dsh_patch("desktop"), DSH);
}

fn failed_steps(out: &str) -> usize {
    out.lines().filter(|l| l.starts_with("✗ ")).count()
}

// ---------------------------------------------------------------- refusals and the running-Blender skip

fn refusals(run: &mut Run, h: &Home) {
    // opened from inside the zip, Explorer unpacks ropeway.exe alone
    let lone = run.base.join("只有 exe");
    fs::create_dir_all(&lone).expect("a folder");
    fs::copy(run.package.join(EXE), lone.join(EXE)).expect("ropeway.exe");
    let (code, out) = run.ropeway_of(&lone, h, &["install", "--yes"], &h.environ(&[]));
    run.check("ropeway.exe without the package's other files says to unzip it all, before any change (exit 1)",
        code == Some(1) && out.contains("先把整个 zip 解压出来") && !h.data().exists() && names(&h.plugins) == Some(Vec::new()),
        json!(tail(&out, 800)));

    let bad = Home::new(run.base.join("坏 配置"));
    let (bad_json, bad_toml) = ("{\n  // a comment\n  \"mcpServers\": {}\n}\n", "model = \"gpt-6\n");
    write(&bad.cursor_json(), bad_json);
    write(&bad.codex_toml(), bad_toml);
    let (code, out) =
        run.ropeway(&bad, &["install", "--yes", "--clients", "cursor,codex", "--skip", "scripts,plugin,blender"]);
    let mut left = names(bad.cursor_json().parent().unwrap()).unwrap_or_default();
    left.extend(names(&bad.codex).unwrap_or_default());
    run.check("mcp.json with a comment and a broken config.toml: both left alone, no backup, reported (exit 1)",
        code == Some(1) && read(&bad.cursor_json()).as_deref() == Some(bad_json)
            && read(&bad.codex_toml()).as_deref() == Some(bad_toml)
            && left == ["mcp.json", "config.toml"] && failed_steps(&out) == 2,
        json!(format!("{left:?} {}", tail(&out, 1200))));

    let open = Home::new(run.base.join("没 重定向"));
    let stub = open.base.join("stub bin");
    let marker = stub.join("claude was run");
    write(&stub.join("claude.cmd"), &format!("@echo off\r\necho run> \"{}\"\r\nexit /b 1\r\n", shown(&marker)));
    let fake_blender = open.base.join("fake blender").join("blender.exe");
    fs::create_dir_all(fake_blender.parent().unwrap().join("5.2")).expect("a folder");
    write(&fake_blender, "");
    let fake_daz = open.base.join("fake daz");
    fs::create_dir_all(fake_daz.join("plugins")).expect("a folder");
    write(&fake_daz.join("DAZStudio.exe"), "");
    let mut path = stub.as_os_str().to_owned();
    path.push(";");
    path.push(std::env::var_os("PATH").unwrap_or_default());
    let env = open.environ(&[("CLAUDE_CONFIG_DIR", None), ("BLENDER_USER_RESOURCES", None), ("PATH", Some(path))]);
    let mut cmd = Command::new(run.package.join(EXE));
    cmd.args(["install", "--yes", "--clients", "claude", "--home"]).arg(&open.home).arg("--blender").arg(&fake_blender)
        .arg("--daz-dir").arg(&fake_daz).current_dir(&open.base);
    let (code, out) = captured(&mut cmd, &env, 300);
    run.output("--home without the other locations", code, &out);
    run.check("--home without CLAUDE_CONFIG_DIR, BLENDER_USER_RESOURCES, --content-dir and --daz-plugins: each of the \
        four steps refused, nothing run or copied (exit 1)",
        code == Some(1) && out.matches(REFUSED).count() == 4 && !marker.exists()
            && names(&fake_daz.join("plugins")) == Some(Vec::new()), json!(tail(&out, 1500)));
}

/// A program this run started, killed when it goes out of scope.
struct Killed(Child);

impl Drop for Killed {
    fn drop(&mut self) {
        let _ = self.0.kill();
        let _ = self.0.wait();
    }
}

/// A Blender of `version` in the background with the profile `profile`, its output in `log`.
fn background(blender: &Blenders, version: &str, profile: &Path, h: &Home, log: &Path, args: &[&str]) -> Killed {
    fs::create_dir_all(profile).expect("the profile"); // Blender ignores one that does not exist
    let log = fs::File::create(log).expect("the Blender log");
    let mut cmd = Command::new(blender.executable(version));
    cmd.arg("-b").args(args).env("BLENDER_USER_RESOURCES", profile).env_remove("BLENDER_USER_SCRIPTS")
        .envs(util::mailbox_env(&mailbox_of(h, version))).env("TEMP", &h.temp).env("TMP", &h.temp)
        .stdin(Stdio::null()).stdout(log.try_clone().expect("the log")).stderr(log);
    Killed(cmd.spawn().unwrap_or_else(|e| panic!("starting Blender {version}: {e}")))
}

fn mailbox_of(h: &Home, version: &str) -> PathBuf {
    h.base.join("mailbox").join(format!("blender {version}"))
}

fn blender_running(run: &mut Run, h: &Home) {
    let idle = background(&run.blender, VERSIONS[0], &h.base.join("idle blender"), h, &h.base.join("idle blender.txt"),
        &["--factory-startup", "--python-expr", "import time; time.sleep(180)"]);
    let _ = wait_until(|| running("blender.exe").then_some(()), 30.0, 0.5);
    let (code, out) = run.ropeway(h, &["install", "--yes", "--skip", "server,scripts,plugin"]);
    drop(idle);
    let installed = below(&h.blender, "", &["extensions", "user_default", EXTENSION]);
    run.check("a running Blender makes the Blender step skip and say why; nothing installed",
        code == Some(0) && out.contains("– Blender 扩展：跳过。Blender 正开着") && installed.is_empty(),
        json!(tail(&out, 800)));
    let closed = wait_until(|| (!running("blender.exe")).then_some(()), 30.0, 0.5);
    run.check("that Blender is closed", closed.is_some(), Value::Null);
}

/// Root plan item 124: Ropeway installed for the one Blender there is, the unzipped package deleted, then a second
/// Blender version: the installed program, started in its own folder as a double click does, brings the extension to it,
/// and removes everything in the end.
fn another_blender(run: &mut Run) {
    let h = Home::new(run.base.join("后来 的 Blender"));
    let (package, installed) = (h.base.join("下载"), h.server());
    copy_folder(&run.package, &package).expect("a copy of the package");
    let here = |run: &mut Run, from: &Path, words: &[&str], blenders: &[&str]| {
        let mut cmd = Command::new(from.join(EXE));
        // an empty Program Files: only the Blenders named are found there
        cmd.args(words).arg("--yes").args(h.options()).arg("--program-files").arg(&h.temp)
            .current_dir(from);
        for v in blenders {
            cmd.arg("--blender").arg(run.blender.executable(v));
        }
        let (code, out) = captured(&mut cmd, &h.environ(&[]), 1200);
        run.output(&format!("another Blender: {}", words.join(" ")), code, &out);
        (code, out)
    };
    let has = |v: &str| h.extensions(v).join(EXTENSION).is_dir();
    let (code, out) = here(run, &package, &["install", "--skip", "clients"], &VERSIONS[..1]);
    run.check("installed for the first of two Blenders, a copy of the package's files kept beside the installed program",
        code == Some(0) && has(VERSIONS[0]) && !has(VERSIONS[1]) && out.contains("✓ 安装文件")
            && names(installed.parent().unwrap()).is_some_and(|n| n.len() == 4), json!(tail(&out, 1500)));
    fs::remove_dir_all(&package).expect("the unzipped package deleted");
    let server = installed.parent().unwrap().to_path_buf();
    let (code, out) = here(run, &server, &["install", "--skip", "clients"], &VERSIONS);
    run.check("the package deleted, the installed ropeway.exe installs the extension into the second Blender (exit 0)",
        code == Some(0) && has(VERSIONS[1]) && !out.contains('✗'), json!(tail(&out, 1500)));
    // no Blender named: that would be a part of it only; the record has both
    let (code, out) = here(run, &server, &["uninstall"], &[]);
    run.check("the installed ropeway.exe started in its own folder takes everything away, that folder too",
        code == Some(0) && !VERSIONS.iter().any(|v| has(v)) && !h.data().exists(),
        json!(tail(&out, 1500)));
}

fn copy_folder(from: &Path, to: &Path) -> std::io::Result<()> {
    fs::create_dir_all(to)?;
    for item in fs::read_dir(from)? {
        let (path, copy) = (item.as_ref().unwrap().path(), to.join(item.unwrap().file_name()));
        if path.is_dir() { copy_folder(&path, &copy)? } else { fs::copy(&path, &copy).map(|_| ())? }
    }
    Ok(())
}

// ---------------------------------------------------------------- the clients' files

/// The old `daz` replaced, everything else in the clients' files kept, each file backed up.
fn clients_kept(run: &mut Run, h: &Home) {
    let claude = or_empty(load_json(&h.claude_json()).unwrap_or(Value::Null));
    let servers = get(&claude, "mcpServers");
    let local = get(&get(&get(&claude, "projects"), "E:/game"), "mcpServers");
    run.check("Claude Code: the old `daz` replaced, `other` and the project-local `daz` kept",
        py_eq(&get(&servers, "other"), &other()) && py_eq(&local, &json!({"daz": old()})), servers);
    let codex = clients::toml_json(&read(&h.codex_toml()).unwrap_or_default());
    let servers = get(&codex, "mcp_servers");
    let mut rest = codex.clone();
    rest["mcp_servers"] = Value::Object(servers.as_object().into_iter().flatten()
        .filter(|(k, _)| !NAMES.contains(&k.as_str())).map(|(k, v)| (k.clone(), v.clone())).collect());
    let timeouts = NAMES.iter().all(|n| {
        py_eq(&get(&get(&servers, n), "startup_timeout_sec"), &json!(30))
            && py_eq(&get(&get(&servers, n), "tool_timeout_sec"), &json!(120))
    });
    run.check("Codex: timeouts set, everything else as it was without the old `daz`",
        py_eq(&rest, &clients::toml_json(CODEX_WITHOUT_DAZ)) && timeouts, servers);
    let cursor_now = or_empty(load_json(&h.cursor_json()).unwrap_or(Value::Null));
    run.check("Cursor: `other` kept",
        py_eq(&get(&get(&cursor_now, "mcpServers"), "other"), &cursor()["mcpServers"]["other"]), cursor_now);
    let claude_desktop = or_empty(load_json(&h.desktop_json()).unwrap_or(Value::Null));
    let servers = get(&claude_desktop, "mcpServers");
    let without = |v: &Value| {
        let mut v = v.clone();
        v["mcpServers"] = Value::Null;
        v
    };
    let shapes = NAMES.iter().all(|n| {
        let mut keys: Vec<&String> =
            servers.get(n).and_then(Value::as_object).into_iter().flatten().map(|(k, _)| k).collect();
        keys.sort();
        keys == ["args", "command"]
    });
    run.check("Claude desktop: the old `daz` replaced (command and args, no type), `other` and the other settings kept",
        py_eq(&without(&claude_desktop), &without(&desktop()))
            && py_eq(&get(&servers, "other"), &desktop()["mcpServers"]["other"]) && shapes, claude_desktop);
    let patch = read(&h.dsh_patch("desktop")).unwrap_or_default();
    run.check("dsh: the other rows kept, the tool-call timeout set, tools loaded on demand",
        patch.starts_with(DSH_WITHOUT_DAZ.trim_end_matches('\n')) && !patch.contains("daz-mcp-server")
            && patch.contains("toolCallTimeoutMs: 120000")
            && patch.matches("\n        toolLoading: on-demand\n").count() == NAMES.len(), json!(patch));
    let today: String = win::local_compact().chars().take(8).collect();
    let originals = [(h.codex_toml(), CODEX.to_string()), (h.cursor_json(), dumps(&cursor(), true)),
        (h.dsh_patch("desktop"), DSH.to_string()), (h.desktop_json(), dumps(&desktop_old(), false))];
    let backups: Map<String, Value> = originals.iter().map(|(path, original)| {
        let mut backup = path.as_os_str().to_owned();
        backup.push(format!(".bak-{today}-ropeway"));
        (shown(path), json!(read(Path::new(&backup)).as_deref() == Some(original.as_str())))
    }).collect();
    run.check("a backup of each file that was there before, equal to the original", backups.values().all(|v| *v == true),
        Value::Object(backups));
}

/// After the uninstall: the clients' files as they were, without any `daz` and `blender` but the project-local one.
pub fn clients_restored(run: &mut Run, h: &Home, what: &str) {
    let claude = or_empty(load_json(&h.claude_json()).unwrap_or(Value::Null));
    let local = get(&get(&get(&claude, "projects"), "E:/game"), "mcpServers");
    let desktop_now = load_json(&h.desktop_json()).unwrap_or(Value::Null);
    let cursor_now = or_empty(load_json(&h.cursor_json()).unwrap_or(Value::Null));
    let kept = [("Claude Code", py_eq(&get(&claude, "mcpServers"), &json!({"other": other()}))
            && py_eq(&local, &json!({"daz": old()}))),
        ("Codex", read(&h.codex_toml()).as_deref() == Some(CODEX_WITHOUT_DAZ)),
        ("Cursor", py_eq(&get(&cursor_now, "mcpServers"), &json!({"other": cursor()["mcpServers"]["other"]}))),
        ("Claude desktop", py_eq(&desktop_now, &desktop())),
        ("dsh desktop", read(&h.dsh_patch("desktop")).as_deref() == Some(DSH_WITHOUT_DAZ)),
        ("dsh web", !h.dsh_patch("web").exists())];
    let wrong: Vec<&str> = kept.iter().filter(|(_, ok)| !ok).map(|(client, _)| *client).collect();
    run.check(&format!("{what}: every client's configuration is the original without the old `daz`; the project-local one \
        kept, the file the installer made gone"), wrong.is_empty(), json!(wrong));
}

fn claude_connects(run: &mut Run, h: &Home) {
    let mut cmd = Command::new(util::which("claude").unwrap_or_else(|| "claude".into()));
    cmd.args(["mcp", "list"]).current_dir(&h.base);
    let (code, listed) = captured(&mut cmd, &h.environ(&[]), 300);
    run.output("claude mcp list", code, &listed);
    let connects = NAMES.iter().all(|app| {
        let start = format!("{app}: ");
        listed.lines().any(|l| l.strip_prefix(&start).is_some_and(|rest| rest.contains("Connected")))
    });
    run.check("`claude mcp list` connects to daz and blender", connects, json!(tail(&listed, 1500)));
}

// ---------------------------------------------------------------- use

/// Each client's registered command reaches a background Blender that runs the installed extension.
fn use_blender(run: &mut Run, h: &Home, reg: &Value) {
    for v in VERSIONS {
        let root = mailbox_of(h, v);
        let mut blender = background(&run.blender, v, &h.blender.join(v), h, &h.base.join(format!("blender {v}.txt")),
            &["--command", EXTENSION, "--max-seconds", "300"]);
        let pid = i64::from(blender.0.id());
        let listening = || mailbox::is_listening(&root, "blender", pid);
        let _ = wait_until(|| (listening() || matches!(blender.0.try_wait(), Ok(Some(_)))).then_some(()), 90.0, 0.5);
        let up = listening();
        run.check(&format!("Blender {v}: `--command {EXTENSION}` from the installed extension listens"), up,
            json!(format!("{:?}", blender.0.try_wait())));
        for r in reg["blender"].as_array().into_iter().flatten().filter(|_| up) {
            let client = py_str(&r["client"]);
            let log = h.base.join(format!("server {client} blender.txt"));
            let (ok, detail) = reaches(r, &root, &log, "blender", pid);
            run.check(&format!("{client}: the registered blender command reaches Blender {v}"), ok, json!(detail));
        }
    }
}

/// The installed extension imports a G9 package exactly as the repository's does.
fn imports(run: &mut Run, h: &Home) {
    for v in VERSIONS {
        let dump = |installed: bool, of: &str| {
            let prefix = h.base.join(format!("dump-{of}-{v}"));
            let args = ["--package", &shown(&run.g9), "--out", &shown(&prefix)];
            let mut cmd = transfer::blender_run(v, "import_dump.py", &args);
            cmd.env_remove("ROPEWAY_BLENDER_PROFILES").stdin(Stdio::null());
            if installed {
                cmd.env("ROPEWAY_BLENDER_PROFILES", &h.blender);
            }
            let out = cmd.output().expect("starting blender-run");
            let dump = run_json(&prefix.with_added_extension("json")).filter(|_| out.status.success());
            (prefix, dump.unwrap_or_else(|| json!({"failed": tail(&String::from_utf8_lossy(&out.stdout), 2500)})))
        };
        let ((a, installed), (b, repository)) = (dump(true, "installed"), dump(false, "repository"));
        let profile = normcase(&shown(&h.blender.join(v)));
        let from_profile = normcase(installed["loaded_from"].as_str().unwrap_or("")).starts_with(&profile);
        run.check(&format!("Blender {v}: the installed extension is enabled at start and loaded from the profile"),
            truthy(&installed["enabled_at_start"]) && from_profile, json!(tail(&installed.to_string(), 2500)));
        let (same, detail) = compare_dumps((&a, &installed), (&b, &repository));
        run.check(&format!("Blender {v}: it imports the G9 package exactly as the repository's"), same, json!(detail));
        println!("     {detail}");
    }
}

/// Two dumps of tests/blender/import_dump.py (`<prefix>.json`, `<prefix>.bin`): whether they are identical, and how.
fn compare_dumps(a: (&Path, &Value), b: (&Path, &Value)) -> (bool, String) {
    if a.1["objects"].is_null() || b.1["objects"].is_null() {
        return (false, format!("a dump is missing: {} {}", a.1["failed"], b.1["failed"]));
    }
    if a.1["objects"] != b.1["objects"] || a.1["frames"] != b.1["frames"] {
        return (false, "objects, materials, shape keys or frames differ".into());
    }
    let values = |prefix: &Path| -> Vec<f32> {
        let path = prefix.with_added_extension("bin");
        let bytes = fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
        bytes.chunks_exact(4).map(|c| f32::from_le_bytes(c.try_into().expect("4 bytes"))).collect()
    };
    let (va, vb) = (values(a.0), values(b.0));
    if va.len() != vb.len() {
        return (false, format!("{} vs {} values", va.len(), vb.len()));
    }
    // a NaN is a difference too
    let same = va.iter().zip(&vb).all(|(x, y)| x == y);
    let worst = va.iter().zip(&vb).map(|(x, y)| (f64::from(*x) - f64::from(*y)).abs()).fold(0.0, f64::max);
    let objects = a.1["objects"].as_array().map_or_else(|| a.1["objects"].as_object().map_or(0, Map::len), Vec::len);
    (same, format!("{objects} objects, {} positions, max difference {worst:?}", va.len() / 3))
}

// ---------------------------------------------------------------- a module that does not load

/// A compiled module Windows (or an antivirus) does not let load: `status` says so for each Blender, and installing
/// again mends it without losing the preferences.
fn broken_module(run: &mut Run, h: &Home) {
    let theirs = json!({"content_dir": util::slashes(&h.base), "listen_for_daz": false, "listen_for_ai": false});
    for v in VERSIONS {
        let seen = run.preferences(h, v, &json!({EXTENSION: theirs}));
        run.check(&format!("Blender {v}: the installed extension's preferences can be set"),
            py_eq(&seen["addons"][EXTENSION], &theirs), seen);
        fs::write(h.extensions(v).join(EXTENSION).join("dbb_format.pyd"), [0x55; 64]).expect("the module");
    }
    let (code, out) = run.ropeway(h, &["status"]);
    let said = VERSIONS.iter().all(|v| out.contains(&format!("✗ Blender {v}：扩展已启用，但载入失败")));
    run.check("a compiled module that does not load: ropeway status says so for each Blender (exit 1)",
        code == Some(1) && said && failed_steps(&out) == VERSIONS.len(), json!(tail(&out, 2500)));
    run.install(h, "installed again");
    run.healthy(h, "installed again", &[]);
    for v in VERSIONS {
        let module = h.extensions(v).join(EXTENSION).join("dbb_format.pyd");
        let seen = run.preferences(h, v, &json!({}));
        run.check(&format!("Blender {v}: installed again, the module is whole and the preferences are kept"),
            digest(&module).is_some_and(|_| fs::metadata(&module).is_ok_and(|m| m.len() > 64))
                && py_eq(&seen["addons"][EXTENSION], &theirs), seen);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::util::TempDir;

    #[test]
    fn dumps_that_differ_anywhere_are_not_identical() {
        let dir = TempDir::new("xtask-install-").unwrap();
        let put = |name: &str, xs: &[f32]| {
            fs::write(dir.path().join(format!("{name}.bin")), xs.iter().flat_map(|x| x.to_le_bytes()).collect::<Vec<u8>>())
                .unwrap();
            dir.path().join(name)
        };
        let (a, b, c) = (put("a.x", &[1.0, 2.0, 3.0]), put("b", &[1.0, 2.0, 3.0]), put("c", &[1.0, 2.0, 3.0000002]));
        let info = json!({"objects": {"G": {"shape_keys": 2}}, "frames": [1, 9]});
        assert_eq!(compare_dumps((&a, &info), (&b, &info)), (true, "1 objects, 1 positions, max difference 0.0".into()));
        assert!(!compare_dumps((&a, &info), (&c, &info)).0);
        assert!(!compare_dumps((&a, &info), (&put("d", &[1.0]), &info)).0);
        assert!(!compare_dumps((&a, &info), (&b, &json!({"objects": {"G": {"shape_keys": 1}}, "frames": [1, 9]}))).0);
        let (same, said) = compare_dumps((&a, &info), (&b, &json!({"failed": "no Blender"})));
        assert!(!same && said.contains("a dump is missing") && said.contains("no Blender"), "{said}");
    }

    #[test]
    fn only_steps_that_failed_are_counted() {
        assert_eq!(failed_steps("✗ a\n✓ b\n ✗ c\n✗ d"), 2);
    }
}
