// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept menu` (plan item 11.1), live: the plugin's menu items File > Send To > Send to Blender... / Load from
//! Blender... in one isolated Daz instance. (was tests/menu_actions.py)
//!
//! Without --content, copies the repository's Daz scripts into work/menu-actions/<time>/content/Scripts/Ropeway (the
//! layout the installer leaves in a content directory). Runs tests/daz/menu_actions.dsa through daz-run with "scripts":
//! "content" (no ROPEWAY_SCRIPTS: the plugin and its menu items look in the content directories, as for a user) and a
//! test mailbox, then checks result.json and, after Daz closed, the plugin's lines in the copied log:
//!   - both actions exist with their text, the group "Bridges" and the default menu "&File/Send To", and sit in the one
//!     File > Send To submenu;
//!   - before the content directory is mapped, the scripts are not found (the user's real content directories must not
//!     hold them) and each item logs that it was not found;
//!   - once it is mapped (this session only), each item finds its script there and, with -noPrompt, logs instead of
//!     running it; the plugin, which listened for tool calls alone, then listens for packages too, with the script from
//!     there, on the test mailbox.
//!
//! Exit code 0 = all passed; 1 = a check failed; 2 = a Daz is already open (never closed by this test), the installed
//! plugin is not the build in build/daz-plugin, or Ferry's scripts are installed in the real content directories
//! (`real_daz`: Daz would find those first).

use super::{DAZ_IS_OPEN, Log, SCRIPTS_FOLDER, daz_run, items, new_run, plugin_is_this_build, read, real_daz, refuse,
    slashes, text, usage, write_job};
use crate::live::{indented, py_eq, truthy, write_json};
use crate::util::{self, take_value};
use serde_json::{Map, Value, json};
use std::path::{Path, PathBuf};

/// (action class, its text in the menu, the script it runs)
const ACTIONS: [(&str, &str, &str); 2] = [("DbbSendToBlenderAction", "Send to Blender...", "Send to Blender.dsa"),
    ("DbbLoadFromBlenderAction", "Load from Blender...", "Load from Blender.dsa")];

/// (label, passed, what to show when it did not) of a finished run.
fn check(result: &Value, lines: &[&str], content: &Path, mailbox: &Path) -> Vec<(String, bool, Value)> {
    let folder = slashes(&content.join(SCRIPTS_FOLDER));
    let cases = &result["cases"];
    let mut out = vec![("script ran without errors".to_string(), truthy(&result["ok"]) && !truthy(&result["errors"]),
        result["errors"].clone())];
    for (name, label, _) in ACTIONS {
        let a = &cases["actions"][name];
        let as_made = a["text"] == label && a["group"] == "Bridges" && a["menu"] == "&File/Send To" && a["className"] == name;
        out.push((format!("{name} exists as File > Send To in Bridges"), as_made, a.clone()));
    }
    let (menu, send_to) = (&cases["menu"], &cases["menu"]["sendTo"]);
    out.push(("one File menu with one Send To submenu".into(),
        py_eq(&menu["fileMenus"], &json!(1)) && items(send_to).len() == 1, menu.clone()));
    let in_menu: Vec<&str> = items(send_to).iter().flat_map(|s| items(&s["items"])).map(|i| text(&i["action"])).collect();
    out.push(("both items in File > Send To".into(), ACTIONS.iter().all(|(name, ..)| in_menu.contains(name)),
        send_to.clone()));
    let (before, mapped) = (&cases["before"], &cases["mapped"]);
    out.push(("precondition: the real content directories hold no Ferry scripts".into(), before["found"] == "",
        before.clone()));
    // addContentDirectory() returned false although it mapped the folder (DS 6.26, 2026-12-07): judge by findFile
    let found = text(&mapped["found"]).replace('\\', "/");
    out.push(("the job's content directory was mapped".into(),
        found.trim_end_matches('/') == format!("{folder}/Load from Blender.dsa"), mapped.clone()));
    for (_, label, script) in ACTIONS {
        let title = label.replace("...", "");
        let missing =
            format!("{title}: {SCRIPTS_FOLDER}/{script} was not found in Daz Studio's content directories.");
        out.push((format!("{title}: before mapping, logged not found"), lines.iter().any(|l| l.starts_with(&missing)),
            json!(missing)));
        let found = format!("{title}: prompts are off (-noPrompt), so {folder}/{script} was not run");
        out.push((format!("{title}: after mapping, found in the content directory"), lines.contains(&found.as_str()),
            json!(found)));
    }
    let root = slashes(mailbox);
    let listening = |packages: &str| format!("listening on {root} (tools: built in; packages: {packages})");
    let (alone, both) = (listening(&format!("none, {SCRIPTS_FOLDER}/Load from Blender.dsa not found")),
        listening(&format!("{folder}/Load from Blender.dsa")));
    out.push(("plugin listened on the test mailbox for tool calls alone, then with the mapped script too".into(),
        matches!((lines.iter().position(|l| *l == alone), lines.iter().position(|l| *l == both)), (Some(a), Some(b)) if a < b),
        json!([alone, both])));
    out.push(("plugin presence offered packages while listening".into(),
        items(&cases["listening"]["actions"]).contains(&json!("import_package")), cases["listening"].clone()));
    out.push(("plugin logged no errors".into(),
        !lines.iter().any(|l| l.starts_with("error") || l.starts_with("unknown error")), Value::Null));
    out
}

pub fn main(mut args: Vec<String>) -> u8 {
    let given = match take_value(&mut args, "--content") {
        Ok(given) => given.map(|p| std::path::absolute(&p).unwrap_or_else(|_| PathBuf::from(p))),
        Err(e) => return refuse(&e),
    };
    if !args.is_empty() {
        return usage();
    }
    if let Err(problem) = plugin_is_this_build() {
        return refuse(&problem);
    }
    let real = real_daz::installed_scripts();
    if !real.is_empty() {
        return refuse(&real_daz::refusal(&real));
    }
    let run = new_run("menu-actions");
    let content = given.unwrap_or_else(|| {
        let content = run.join("content");
        util::copy_tree(&util::daz_scripts(), &content.join(SCRIPTS_FOLDER), &|_| false).expect("copying the Daz scripts");
        content
    });
    let mailbox = run.join("mailbox");
    std::fs::create_dir_all(&mailbox).expect("the test mailbox");
    let job = write_job(&run, &json!({"scripts": "content", "content": slashes(&content), "mailbox": slashes(&mailbox)}));
    println!("menu run: {}", run.display());
    let daz = daz_run("menu_actions.dsa", "MenuActions", &job, 300, &[]);
    println!("{}", crate::live::tail(&daz.stdout, 4000));
    if daz.exit == DAZ_IS_OPEN {
        return 2;
    }
    let Some(daz_folder) = &daz.run else {
        println!("no run folder in daz-run's output");
        return 1;
    };
    let result = daz_folder.join("result.json");
    let result = if result.is_file() { read(result) } else { Value::Null };
    let log = Log::of(Some(daz_folder));
    let lines = log.plugin_lines();
    let mut passed: Map<String, Value> = Map::new();
    for (label, ok, detail) in check(&result, &lines, &content, &mailbox) {
        println!("{}{label}{}", if ok { "ok   " } else { "FAIL " },
            if ok { String::new() } else { format!("\n     {}", indented(&detail)) });
        passed.insert(label, json!(ok));
    }
    let failed = passed.values().filter(|ok| **ok != true).count();
    write_json(&run.join("checks.json"),
        &json!({"daz_run": daz_folder.to_string_lossy(), "daz_exit": daz.exit, "lines": lines, "checks": passed}));
    println!("daz-run exit {}; {}", daz.exit, if failed == 0 { "all passed".into() } else { format!("{failed} failed") });
    u8::from(daz.exit != 0 || failed > 0)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// What a run that went well leaves: made from the texts above, not from a run.
    fn good() -> (Value, Vec<String>) {
        let action = |name: &str, text: &str| json!({"text": text, "group": "Bridges", "menu": "&File/Send To", "className": name});
        let result = json!({"ok": true, "errors": {}, "cases": {
            "actions": {"DbbSendToBlenderAction": action("DbbSendToBlenderAction", "Send to Blender..."),
                "DbbLoadFromBlenderAction": action("DbbLoadFromBlenderAction", "Load from Blender...")},
            "menu": {"fileMenus": 1, "sendTo": [{"items": [{"action": "DbbSendToBlenderAction"}, {"action": "Other"},
                {"action": "DbbLoadFromBlenderAction"}]}]},
            "before": {"found": ""}, "mapped": {"found": "C:/c/Scripts/Ropeway/Load from Blender.dsa"},
            "listening": {"presence": ["daz-1.json"], "actions": ["run_tool", "import_package"]}}});
        let mut lines = Vec::new();
        for title in ["Send to Blender", "Load from Blender"] {
            lines.push(format!("{title}: Scripts/Ropeway/{title}.dsa was not found in Daz Studio's content \
                                directories. Install it."));
            lines.push(format!("{title}: prompts are off (-noPrompt), so C:/c/Scripts/Ropeway/{title}.dsa was not run"));
        }
        lines.push("listening on C:/m (tools: built in; packages: none, Scripts/Ropeway/Load from Blender.dsa not found)".into());
        lines.push("listening on C:/m (tools: built in; packages: C:/c/Scripts/Ropeway/Load from Blender.dsa)".into());
        (result, lines)
    }

    fn failed(result: &Value, lines: &[String]) -> Vec<String> {
        let lines: Vec<&str> = lines.iter().map(String::as_str).collect();
        let checks = check(result, &lines, Path::new("C:/c"), Path::new("C:/m"));
        assert_eq!(checks.len(), 14);
        checks.into_iter().filter(|(_, ok, _)| !ok).map(|(label, ..)| label).collect()
    }

    #[test]
    fn a_good_run_passes_and_each_fault_is_named() {
        let (result, lines) = good();
        assert!(failed(&result, &lines).is_empty());
        let fault = |pointer: &str, value: Value| {
            let mut bad = result.clone();
            *bad.pointer_mut(pointer).unwrap() = value;
            failed(&bad, &lines)
        };
        assert_eq!(fault("/cases/before/found", json!("C:/real/Load from Blender.dsa")),
            ["precondition: the real content directories hold no Ferry scripts"]);
        assert_eq!(fault("/cases/menu/fileMenus", json!(2)), ["one File menu with one Send To submenu"]);
        assert_eq!(fault("/cases/menu/sendTo/0/items/0/action", json!("Other")), ["both items in File > Send To"]);
        assert_eq!(fault("/cases/actions/DbbSendToBlenderAction/text", json!("Send")),
            ["DbbSendToBlenderAction exists as File > Send To in Bridges"]);
        for i in 0..lines.len() {
            let mut less = lines.clone();
            less.remove(i);
            assert_eq!(failed(&result, &less).len(), 1, "without {:?}", lines[i]);
        }
        // the listener that offers packages first, then the one that does not
        let mut swapped = lines.clone();
        swapped.swap(lines.len() - 2, lines.len() - 1);
        assert_eq!(failed(&result, &swapped),
            ["plugin listened on the test mailbox for tool calls alone, then with the mapped script too"]);
        assert_eq!(fault("/cases/listening/actions", json!(["run_tool"])),
            ["plugin presence offered packages while listening"]);
        let mut more = lines.clone();
        more.push("error: x".into());
        assert_eq!(failed(&result, &more), ["plugin logged no errors"]);
        assert!(failed(&Value::Null, &[]).len() > 10);
    }
}
