// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! Daz Studio's part of `accept install`: what the release installed, used by an isolated Daz Studio, and the check that
//! runs while it is open.

use super::{EXE, Home, Run, captured, reaches, shown};
use crate::accept::bridge;
use crate::accept::daz::{daz_run, run_json};
use crate::daz_plugin::DLL;
use crate::live::{get, py_str, tail, truthy, write_json};
use crate::util;
use serde_json::{Value, json};
use std::fs;
use std::path::PathBuf;
use std::process::Command;

pub fn run(run: &mut Run, h: &Home, reg: &Value) {
    clients_reach_daz(run, h, reg);
    let menu = bridge::menu_main(vec!["--content".into(), shown(&h.content)]);
    run.check("Daz: File > Send To has the menu items, which find the installed scripts (accept menu)", menu == 0,
        json!(menu));
    let link = bridge::link_main(vec!["--installed".into(), shown(&h.content), "--profiles".into(), shown(&h.blender)]);
    run.check("Daz and Blender: a G9 goes there and back with the installed files only (accept link --installed)",
        link == 0, json!(link));
}

/// Each client's registered command reaches an isolated Daz Studio with the installed plugin, and while it runs the
/// installer skips the plugin.
fn clients_reach_daz(run: &mut Run, h: &Home, reg: &Value) {
    let job = h.base.join("job.json");
    let negative = json!({"exe": shown(&run.package.join(EXE)), "home": shown(&h.base.join("daz 开着 家目录")),
        "plugins": shown(&h.base.join("daz 开着 plugins"))});
    fs::write(&job, util::ascii_json(&json!({"registered": reg["daz"], "negative": negative}))).expect("job.json");
    let script = util::mcp().join("tests").join("install").join("item6_daz.dsa");
    let args: Vec<String> = ["--script", &shown(&script), "--instance", "Item6", "--job", &shown(&job), "--timeout",
        "300", "--then-check", "install", "--then-timeout", "300"].iter().map(|s| s.to_string()).collect();
    let r = daz_run(&args);
    let Some(folder) = r.run.clone().filter(|_| r.exit != 3) else {
        run.check("isolated Daz Studio run", false, json!(r.output()));
        return;
    };
    run.record.insert("daz_run".into(), json!(shown(&folder)));
    let summary = run_json(&folder.join("summary.json")).unwrap_or(Value::Null);
    match run_json(&folder.join("check.json")) {
        Some(inner) => {
            for c in inner["checks"].as_array().into_iter().flatten() {
                run.check(&py_str(&c["check"]), c["ok"] == true, c["detail"].clone());
            }
        }
        None => {
            run.check("the Daz check (accept daz-check install) ran", false, get(&summary, "thenExit"));
        }
    }
    let profile = get(&summary, "realProfile");
    let unchanged = profile.as_object().is_some_and(|m| {
        !m.is_empty() && m.values().all(|v| v == "unchanged" || v == "changed, restored")
    });
    run.check("Daz: real profile and DazScriptServer settings and token unchanged", unchanged, profile);
    let removed = truthy(&get(&summary, "instanceRemoved")) && !truthy(&get(&summary, "leftAfterCleanup"));
    run.check("Daz: instance folder and key removed", removed,
        json!({"created": get(&summary, "instanceCreated"), "left": get(&summary, "leftAfterCleanup")}));
}

/// `accept daz-check install <run folder>` (daz-run --then-check, outside the MSIX package): job.json lists the `daz`
/// command each client got from the installer ({"registered": [{"client", "command", "args"}]}). Each command is
/// started as the client would start it, with ROPEWAY_MAILBOX set to the run's mailbox (<run>/dazblender-mailbox, where
/// the instance's plugin listens), and asked for get_app_info: the answer must come from this Daz Studio (daz.pid).
/// Then, with job.json's "negative" folders, the package's installer runs once more while this Daz Studio is open and
/// must skip the plugin. Writes check.json into the run folder; exit code 0 = every check passed.
pub fn check_main(args: Vec<String>) -> u8 {
    let Some(run) = args.first().map(PathBuf::from) else {
        println!("usage: cargo xtask accept daz-check install <run folder>");
        return 2;
    };
    let job = run_json(&run.join("job.json")).expect("job.json");
    let pid: i64 = fs::read_to_string(run.join("daz.pid")).expect("daz.pid").trim().parse().expect("daz.pid");
    let mut checks = Vec::new();
    let mut check = |name: String, ok: bool, detail: String| {
        println!("{}{name}: {detail}", if ok { "ok   " } else { "FAIL " });
        checks.push(json!({"check": name, "ok": ok, "detail": detail}));
    };
    for reg in job["registered"].as_array().into_iter().flatten() {
        let client = py_str(&reg["client"]);
        let log = run.join(format!("server-{client}-stderr.txt"));
        let (ok, detail) = reaches(reg, &run.join("dazblender-mailbox"), &log, "daz", pid);
        check(format!("{client}: the registered daz command reaches this Daz Studio (pid {pid})"), ok, detail);
    }
    let negative = &job["negative"];
    if truthy(negative) {
        let plugins = PathBuf::from(py_str(&negative["plugins"]));
        fs::create_dir_all(&plugins).expect("the plugins folder");
        let mut cmd = Command::new(py_str(&negative["exe"]));
        cmd.args(["install", "--yes", "--skip", "server,scripts,blender", "--home"]).arg(py_str(&negative["home"]))
            .arg("--daz-plugins").arg(&plugins);
        let (code, out) = captured(&mut cmd, &Vec::new(), 300);
        let ok = code == Some(0) && out.contains("– DAZ 插件：跳过。DAZ Studio 正开着") && !plugins.join(DLL).exists();
        check("with Daz Studio open the installer skips the plugin, says why and copies nothing".into(), ok, tail(&out, 1500));
    }
    let ok = !checks.is_empty() && checks.iter().all(|c| c["ok"] == true);
    write_json(&run.join("check.json"), &json!({"checks": checks}));
    u8::from(!ok)
}
