// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `accept menu` (plan item 11.1), live: the plugin's menu items File > Send To > Send to Blender... / Load from
//! Blender... in one isolated Daz instance.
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
//! When the user's real content directories hold the same scripts (`real_daz`), Daz finds those first, mapped or not.
//! Then each item finds its script there both times and the plugin offers packages from the start; that a missing
//! script is said is not checked.
//!
//! Exit code 0 = all passed; 1 = a check failed; 2 = a Daz is already open (never closed by this test), the installed
//! plugin is not the build in build/daz-plugin, or the scripts in the real content directories are others.

use super::{DAZ_IS_OPEN, Log, Real, SCRIPTS_FOLDER, daz_run, items, new_run, norm, plugin_is_this_build, read,
    real_scripts, refuse, slashes, text, usage, write_job};
use crate::live::{indented, py_eq, truthy, write_json};
use crate::util::{self, take_value};
use serde_json::{Map, Value, json};
use std::path::{Path, PathBuf};

/// (action class, its text in the menu, the script it runs)
const ACTIONS: [(&str, &str, &str); 2] = [("DbbSendToBlenderAction", "Send to Blender...", "Send to Blender.dsa"),
    ("DbbLoadFromBlenderAction", "Load from Blender...", "Load from Blender.dsa")];

/// (label, passed, what to show when it did not) of a finished run. `scripts`: where Daz finds them, `real` when that is
/// the user's own folder, found before the job's is mapped too.
fn check(result: &Value, lines: &[&str], scripts: &Path, real: bool, mailbox: &Path) -> Vec<(String, bool, Value)> {
    let folder = slashes(scripts);
    let same = |a: &str, b: &str| a.to_lowercase() == b.to_lowercase(); // the registry's spelling is not the disk's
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
    // addContentDirectory() returned false although it mapped the folder (DS 6.26, 2026-12-07): judge by findFile
    let load = norm(&format!("{folder}/Load from Blender.dsa"));
    let found = |case: &Value| !text(&case["found"]).is_empty() && norm(text(&case["found"])) == load;
    if real {
        out.push(("the real content directories' scripts are found before mapping".into(), found(before), before.clone()));
        out.push(("and still with the job's content directory mapped".into(), found(mapped), mapped.clone()));
    } else {
        out.push(("precondition: the real content directories hold no Ropeway scripts".into(), before["found"] == "",
            before.clone()));
        out.push(("the job's content directory was mapped".into(), found(mapped), mapped.clone()));
    }
    for (_, label, script) in ACTIONS {
        let title = label.replace("...", "");
        let missing =
            format!("{title}: {SCRIPTS_FOLDER}/{script} was not found in Daz Studio's content directories.");
        let not_found = lines.iter().any(|l| l.starts_with(&missing));
        let run = format!("{title}: prompts are off (-noPrompt), so {folder}/{script} was not run");
        let times = lines.iter().filter(|l| same(l, &run)).count();
        if real {
            out.push((format!("{title}: never logged not found"), !not_found, json!(missing)));
            out.push((format!("{title}: found before and after mapping"), times == 2, json!([run, times])));
        } else {
            out.push((format!("{title}: before mapping, logged not found"), not_found, json!(missing)));
            out.push((format!("{title}: after mapping, found in the content directory"), times > 0, json!(run)));
        }
    }
    let root = slashes(mailbox);
    let listening = |packages: &str| format!("listening on {root} (tools: built in; packages: {packages})");
    let (alone, both) = (listening(&format!("none, {SCRIPTS_FOLDER}/Load from Blender.dsa not found")),
        listening(&format!("{folder}/Load from Blender.dsa")));
    let at = |want: &str| lines.iter().position(|l| same(l, want));
    if real {
        out.push(("plugin listened on the test mailbox for tool calls and packages from the start".into(),
            at(&both).is_some() && at(&alone).is_none(), json!([alone, both])));
    } else {
        out.push(("plugin listened on the test mailbox for tool calls alone, then with the mapped script too".into(),
            matches!((at(&alone), at(&both)), (Some(a), Some(b)) if a < b), json!([alone, both])));
    }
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
    let ours = given.as_ref().map_or_else(util::daz_scripts, |content| content.join(SCRIPTS_FOLDER));
    let real = match real_scripts(&ours) {
        Real::Other(why) => return refuse(&why),
        Real::Same(folder) => Some(folder),
        Real::None => None,
    };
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
    if let Some(folder) = &real {
        println!("Daz Studio finds the same scripts in {} first", folder.display());
    }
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
    let scripts = real.clone().unwrap_or_else(|| content.join(SCRIPTS_FOLDER));
    for (label, ok, detail) in check(&result, &lines, &scripts, real.is_some(), &mailbox) {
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

    /// The same with the user's own copy of the scripts in C:/c, found from the start.
    fn good_real() -> (Value, Vec<String>) {
        let (mut result, _) = good();
        // as the registry may spell it
        result["cases"]["before"]["found"] = json!("c:/C/scripts/Ropeway/Load from Blender.dsa");
        result["cases"]["mapped"]["found"] = json!("c:/C/scripts/Ropeway/Load from Blender.dsa");
        let found = |title: &str| {
            format!("{title}: prompts are off (-noPrompt), so c:/C/scripts/Ropeway/{title}.dsa was not run")
        };
        let mut lines = vec!["listening on C:/m (tools: built in; packages: c:/C/scripts/Ropeway/Load from Blender.dsa)".into()];
        lines.extend(["Send to Blender", "Load from Blender", "Send to Blender", "Load from Blender"].map(found));
        (result, lines)
    }

    fn failed(result: &Value, lines: &[String]) -> Vec<String> {
        failed_as(result, lines, false)
    }

    fn failed_as(result: &Value, lines: &[String], real: bool) -> Vec<String> {
        let lines: Vec<&str> = lines.iter().map(String::as_str).collect();
        let checks = check(result, &lines, Path::new("C:/c/Scripts/Ropeway"), real, Path::new("C:/m"));
        assert_eq!(checks.len(), 14);
        checks.into_iter().filter(|(_, ok, _)| !ok).map(|(label, ..)| label).collect()
    }

    #[test]
    fn with_the_users_own_copy_both_items_find_it_from_the_start() {
        let (result, lines) = good_real();
        assert!(failed_as(&result, &lines, true).is_empty(), "{:?}", failed_as(&result, &lines, true));
        for i in 0..lines.len() {
            let mut less = lines.clone();
            less.remove(i);
            assert_eq!(failed_as(&result, &less, true).len(), 1, "without {:?}", lines[i]);
        }
        let mut more = lines.clone();
        more.push("Send to Blender: Scripts/Ropeway/Send to Blender.dsa was not found in Daz Studio's content \
                   directories. Install it.".into());
        assert_eq!(failed_as(&result, &more, true), ["Send to Blender: never logged not found"]);
        // a run where nothing real was found is no such run, nor the other way round
        let (without, its_lines) = good();
        assert!(failed_as(&without, &its_lines, true).len() > 4);
        assert!(failed(&result, &lines).len() > 3);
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
            ["precondition: the real content directories hold no Ropeway scripts"]);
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
