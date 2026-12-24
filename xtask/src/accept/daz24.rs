// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 24 [--before <commit>] [--bridge <repo>] [--blender 5.2|5.3]`: plan item 24's acceptance,
//! the read tools' results (rule S20): what Daz Studio's and Blender's read tools answer before and after it, on one
//! scene (heavy: one Daz run with Genesis 9, a shirt and a hair, and Blender 5.3, or 5.2 with --blender 5.2, started
//! from its check). Ported from tests/daz/accept_item24.py and check_item24.py (plan item 37).
//!
//! --before names the commit whose server, Daz tool script and Blender extension answer "before" (default BEFORE: the
//! last one before the results part); it is extracted with git archive into work/item24-before. The run goes through
//! daz-run --scripts-folder work/item24-scripts (instance McItem24, removed afterwards) with tests/daz/item5a_scene.dsa,
//! ROPEWAY_SCRIPTS = DazBlenderBridge's Daz scripts (--bridge, default ..\bridge), and the check
//! `accept daz-check 24`, which swaps the tool script in that folder between the calls. No install check: the
//! installed plugin only has to list the tools (find_properties: plan item 22 or later); the tool scripts come from the
//! folder. Content is read from the user's content library, never written there.
//!
//! The check (rule S20): Blender starts as in item 12's check. The same calls are made twice on one scene, the answers
//! before plan item 24 and after it: Daz Studio reads the tool script from that folder at every call, so the check
//! writes the old one there for the before call, made through the old server (the Python server of that commit, the
//! one this repository had then), and this repository's for the after call, made through this one. In Blender the old
//! extension is loaded as a package of its own next to the running one (with its commit's dbmcp package) and its read
//! tools are called in the same scene through run_blender_python. Then:
//!   Genesis 9, a shirt and a hair are loaded and posed; Daz Studio's read tools (get_scene_summary, get_node_details,
//!       find_properties, search_content) answer both ways;
//!   send_to_blender sends the figure; Blender's read tools (get_scene_summary, get_object_details of each mesh and
//!       armature, check_scene) answer both ways;
//!   every call answers both ways; no answer after loses a name, path, label, address or other text, a number, or a
//!       flag at other than its usual value that the one before gave (what rule S20 and D3, D18, S15 and B3 leave out
//!       aside; a custom property's lists, which B3 cuts at max_items at every level since plan item 24, compared so
//!       cut, and one it then gives only in a few words left out);
//!   all after answers together are at least 25% shorter than before (the target the user set, 2026-12-08).
//! Afterwards Blender quits as in item 12's check.
//!
//! Since root plan item 69 a commit from before it, the default one too, is refused: its server speaks the old mailbox
//! format; and since item 71 so is one after it, whose extension is no longer mcp's own. The comparison was made and
//! recorded on 2026-12-08 (mcp's plan-history.md, item 24).

use super::daz::{DazCheck, INSTALLED, Step, finish_record};
use super::daz12::{FIGURE_NODE, Side, blender_long, daz_long, long_on, quit_blender, run_check, shown, tool_names};
use super::daz25::pose;
use super::daz5a::{Bridge, drive_mode_with, list, load_genesis, load_shirt};
use super::daz5b::py_dumps;
use crate::live::blender::blender_exe;
use crate::live::client::Client;
use crate::live::{USUALLY_FALSE, USUALLY_TRUE, at, clip, get, is_error, py_eq, py_str, round, truthy};
use crate::{daz_plugin, util};
use serde_json::{Map, Value, json};
use std::collections::{BTreeSet, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// Plan item 25's code, the last commit before plan item 24's results part.
const BEFORE: &str = "c524579";
const HAIR: &str = "/People/Genesis 9/Hair/Daz Originals/Eirgrid Hair/Eirgrid Hair G9.duf";
/// All answers together at least this much shorter.
const TARGET: f64 = 0.25;
/// blender/ropeway/ai/tools.py: a custom property's list or object longer than this is not shown.
const MAX_VALUE: usize = 1000;
/// What an answer after may leave out besides S20's nulls, empties and flags at their usual value: keys whose values
/// go without saying (D3's default equal to the value and limits that do not apply, channels at rest, counts equal to
/// what is listed, S15's figure and files read, B3's parent type without a parent).
const LEFT_OUT: [&str; 13] = ["default", "min", "max", "translate", "rotate", "scale", "scale_xyz", "shown",
    "properties_shown", "properties_matched", "opened", "figure", "parent_type"];

// Blender: the extension before plan item 24 as a package of its own next to the one running, with the dbmcp package
// of its commit (as its build put src/dbmcp into the extension), its __init__ (registration) not run. Its modules no
// longer load inside today's package: plan item 42 made dbmcp.mailbox a compiled module without ToolError.
const BEFORE_PY: &str = r#"
import importlib, importlib.machinery, importlib.util, sys
_NAME = "_dbmcp_before_item24"
if _NAME not in sys.modules:
    _spec = importlib.machinery.ModuleSpec(_NAME, None, is_package=True)
    _spec.submodule_search_locations = [_BEFORE + "/blender/dazblender_mcp"]
    sys.modules[_NAME] = importlib.util.module_from_spec(_spec)
    _spec = importlib.util.spec_from_file_location(_NAME + ".dbmcp", _BEFORE + "/src/dbmcp/__init__.py",
                                                   submodule_search_locations=[_BEFORE + "/src/dbmcp"])
    _m = importlib.util.module_from_spec(_spec)
    sys.modules[_NAME + ".dbmcp"] = _m
    _spec.loader.exec_module(_m)

def _old(name):
    return importlib.import_module(_NAME + "." + name)

class _Call:
    def __init__(self, arguments):
        self.arguments = arguments

_blocks = getattr(_old("check" if _TOOL == "check_scene" else "tools"), _TOOL)(_Call(_ARGS))
_text = "".join(b["text"] for b in _blocks if b.get("type") == "text")
with open(_OUT, "w", encoding="utf-8") as _f:
    _f.write(_text)
len(_text)
"#;

// ---------------------------------------------------------------- the driver

pub fn main(mut args: Vec<String>) -> u8 {
    let usage = "usage: cargo xtask accept daz 24 [--before <commit>] [--bridge <repo>] [--blender 5.2|5.3]";
    let (version, commit) = match (util::take_value(&mut args, "--blender"), util::take_value(&mut args, "--before")) {
        (Ok(v), Ok(b)) => (v.unwrap_or_else(|| "5.3".into()), b.unwrap_or_else(|| BEFORE.into())),
        (Err(e), _) | (_, Err(e)) => {
            println!("{e}");
            return 2;
        }
    };
    let bridge = match Bridge::take(&mut args) {
        Ok(b) => b,
        Err(code) => return code,
    };
    if !args.is_empty() || !["5.2", "5.3"].contains(&version.as_str()) {
        println!("{usage}");
        return 2;
    }
    if let Err(code) = bridge.has("dbb_export.js") {
        return code;
    }
    if !has(&commit, "spec/MAILBOX.md") {
        println!("the server of {commit} is from before root plan item 69: it speaks the old mailbox format, so it and \
                  this repository's server cannot both reach one plugin");
        return 2;
    }
    if !has(&commit, "mcp/blender/dazblender_mcp") {
        println!("the Blender extension of {commit} is the one for both sides (root plan item 71): this comparison loads \
                  mcp's own from before");
        return 2;
    }
    let blender = blender_exe(&version);
    if !blender.is_file() {
        println!("Blender {version} not found: {}", blender.display());
        return 2;
    }
    let root = util::mcp();
    let before = root.join("work").join("item24-before");
    if let Err(e) = extract(&commit, &before) {
        println!("{e}");
        return 1;
    }
    let scripts = root.join("work").join("item24-scripts");
    fs::create_dir_all(&scripts).unwrap_or_else(|e| panic!("{}: {e}", scripts.display()));
    let dsa = daz_plugin::source().join("scripts").join("dbmcp_tools.dsa");
    fs::copy(&dsa, scripts.join("dbmcp_tools.dsa")).unwrap_or_else(|e| panic!("{}: {e}", dsa.display()));
    let mut record = Map::new();
    record.insert("started".into(), json!(win::local_compact()));
    record.insert("before".into(), json!(commit));
    record.insert("installed_sha256".into(), json!(sha256::file(Path::new(INSTALLED)).ok()));
    record.insert("bridge".into(), json!(bridge.repo.display().to_string()));
    record.insert("blender".into(), json!(version));
    record.insert("checks".into(), json!([]));
    let mut extra = Map::new();
    extra.insert("blender".into(), json!(version));
    extra.insert("before".into(), json!(util::slashes(&before)));
    extra.insert("scripts".into(), json!(util::slashes(&scripts)));
    let folder = scripts.display().to_string();
    if drive_mode_with(&mut record, "24", "main", "Item24", &bridge, &["--scripts-folder", &folder], true, extra)
        == Err(3)
    {
        return 3;
    }
    let sums = record.get("main").map_or(Value::Null, |m| get(&get(m, "record"), "sums"));
    finish_record(record, "item24", "item 24 acceptance", &[format!("lengths before and after: {}", py_dumps(&sums))])
}

/// Whether `commit` has `path`: spec/MAILBOX.md is the mailbox of root plan item 69, the only one the plugin reads.
fn has(commit: &str, path: &str) -> bool {
    let object = format!("{commit}:{path}");
    let out = Command::new("git").arg("-C").arg(util::root()).args(["cat-file", "-e", &object]).output();
    out.is_ok_and(|o| o.status.success())
}

/// The commit's server, Daz tool script and Blender extension, into `folder` (made afresh).
fn extract(commit: &str, folder: &Path) -> Result<(), String> {
    let _ = fs::remove_dir_all(folder);
    fs::create_dir_all(folder).map_err(|e| format!("{}: {e}", folder.display()))?;
    let (top, tree) = archive_source(commit)?;
    archive(&top, &tree, &["src", "blender"], folder)?;
    // the tool script: with this side's files, or at the repository's root since root plan item 70
    let script = ["daz/plugin/scripts"];
    archive(&top, &tree, &script, folder).or_else(|_| archive(&top, commit, &script, folder))
}

/// The `paths` of `tree`, a commit or a folder of one, into `folder`.
fn archive(top: &Path, tree: &str, paths: &[&str], folder: &Path) -> Result<(), String> {
    let tar = folder.with_extension("tar");
    let out = Command::new("git").arg("-C").arg(top).args(["archive", "--format=tar", "-o"]).arg(&tar).arg(tree)
        .args(paths).output().map_err(|e| format!("git: {e}"))?;
    if !out.status.success() {
        let _ = fs::remove_file(&tar);
        return Err(format!("git archive {tree}: {}", String::from_utf8_lossy(&out.stderr)));
    }
    // Windows' own bsdtar: a GNU tar from Git would read C: as a remote host
    let system = std::env::var_os("SystemRoot").map_or_else(|| PathBuf::from(r"C:\Windows"), PathBuf::from);
    let out = Command::new(system.join("System32").join("tar.exe")).arg("-xf").arg(&tar).arg("-C").arg(folder)
        .output().map_err(|e| format!("tar: {e}"));
    let _ = fs::remove_file(&tar);
    let out = out?;
    if !out.status.success() {
        return Err(format!("tar {}: {}", tar.display(), String::from_utf8_lossy(&out.stderr)));
    }
    Ok(())
}

/// Where to run `git archive` for `commit`, and the tree to give it, so that this side's paths (src, blender, ...)
/// are relative to that tree: the repository's top folder, and the commit itself when it is from before plan item 55
/// merged this repository into DazBlender (its files are at its root), else its tree under this side's folder
/// (`<commit>:mcp`). Inside mcp\ paths are relative to mcp/, which a commit from before the merge does not have
/// (git archive exits 128).
fn archive_source(commit: &str) -> Result<(PathBuf, String), String> {
    let git = |args: &[&str]| -> Result<Option<String>, String> {
        let out = Command::new("git").arg("-C").arg(util::mcp()).args(args).output().map_err(|e| format!("git: {e}"))?;
        Ok(out.status.success().then(|| String::from_utf8_lossy(&out.stdout).trim().to_string()))
    };
    let top = git(&["rev-parse", "--show-toplevel"])?.ok_or("git rev-parse --show-toplevel failed")?;
    let side = git(&["rev-parse", "--show-prefix"])?.unwrap_or_default();
    let tree = format!("{commit}:{}", side.trim_end_matches('/'));
    // no ^{tree} after it: everything after the colon is the path
    let under_side = !side.is_empty() && git(&["rev-parse", "--verify", "--quiet", &tree])?.is_some();
    Ok((PathBuf::from(top), if under_side { tree } else { commit.to_string() }))
}

// ---------------------------------------------------------------- comparing the answers

/// Python's json.dumps(v, ensure_ascii=False): ", " and ": " between items.
fn dumps(v: &Value) -> String {
    match v {
        Value::Array(items) => format!("[{}]", items.iter().map(dumps).collect::<Vec<_>>().join(", ")),
        Value::Object(m) => format!("{{{}}}",
            m.iter().map(|(k, v)| format!("{}: {}", json!(k), dumps(v))).collect::<Vec<_>>().join(", ")),
        other => other.to_string(),
    }
}

/// Python's repr() of a value read from JSON, for the record and for Python code.
pub fn py_repr(v: &Value) -> String {
    match v {
        Value::Null => "None".into(),
        Value::Bool(b) => crate::live::py_bool(*b).into(),
        Value::String(s) => {
            let quote = if s.contains('\'') && !s.contains('"') { '"' } else { '\'' };
            let mut out = String::from(quote);
            for ch in s.chars() {
                match ch {
                    '\\' => out.push_str("\\\\"),
                    '\n' => out.push_str("\\n"),
                    '\r' => out.push_str("\\r"),
                    '\t' => out.push_str("\\t"),
                    c if c == quote => {
                        out.push('\\');
                        out.push(c);
                    }
                    c if (c as u32) < 0x20 || c as u32 == 0x7f => out.push_str(&format!("\\x{:02x}", c as u32)),
                    c => out.push(c),
                }
            }
            out.push(quote);
            out
        }
        Value::Array(items) => format!("[{}]", items.iter().map(py_repr).collect::<Vec<_>>().join(", ")),
        Value::Object(m) => format!("{{{}}}",
            m.iter().map(|(k, v)| format!("{}: {}", py_repr(&json!(k)), py_repr(v))).collect::<Vec<_>>().join(", ")),
        Value::Number(n) => n.to_string(),
    }
}

/// (key, value) of every number, string and flag in a result, the key of the object it is in.
fn leaves(value: &Value) -> Vec<(Option<String>, Value)> {
    fn walk(value: &Value, key: Option<&str>, out: &mut Vec<(Option<String>, Value)>) {
        match value {
            Value::Object(m) => m.iter().for_each(|(k, v)| walk(v, Some(k), out)),
            Value::Array(items) => items.iter().for_each(|v| walk(v, key, out)),
            Value::Null => {}
            other => out.push((key.map(str::to_string), other.clone())),
        }
    }
    let mut out = Vec::new();
    walk(value, None, &mut out);
    out
}

/// Whether an answer after must still give this leaf of the answer before.
fn said(key: Option<&str>, value: &Value, tool: &str) -> bool {
    let k = key.unwrap_or("None"); // Python's str(None)
    if key.is_some_and(|k| LEFT_OUT.contains(&k)) || k.ends_with("_total") {
        return false;
    }
    if let Value::Bool(b) = value {
        let usual = key.is_some_and(|k| if *b { USUALLY_TRUE.contains(&k) } else { USUALLY_FALSE.contains(&k) });
        return !usual;
    }
    if key == Some("type") && (value == "float" || value == "DzFigure" || tool == "search_content") {
        return false; // D3, S15: said otherwise
    }
    true
}

/// pyrun.clip: the text, or its first `limit` characters and "...[cut]".
fn clip_cut(text: &str, limit: usize) -> String {
    if text.chars().count() <= limit { text.to_string() } else { format!("{}...[cut]", clip(text, limit)) }
}

/// A custom property's value cut as rule B3 says (the answer before plan item 24 gave its lists whole), null for one
/// B3 gives only in a few words.
fn as_b3(value: &Value, limit: usize) -> Value {
    fn cut(v: &Value, limit: usize) -> Value {
        match v {
            Value::String(s) => json!(clip_cut(s, 200)),
            Value::Array(items) => {
                let mut out: Vec<Value> = items.iter().take(limit).map(|x| cut(x, limit)).collect();
                if items.len() > limit {
                    out.push(json!(format!("... {} more", items.len() - limit)));
                }
                Value::Array(out)
            }
            Value::Object(m) => {
                let mut out: Map<String, Value> = m.iter().take(limit).map(|(k, x)| (k.clone(), cut(x, limit))).collect();
                if m.len() > limit {
                    out.insert("...".into(), json!(format!("{} more", m.len() - limit)));
                }
                Value::Object(out)
            }
            other => other.clone(),
        }
    }
    let out = cut(value, limit);
    if (value.is_array() || value.is_object()) && dumps(&out).chars().count() > MAX_VALUE {
        return Value::Null;
    }
    out
}

/// The leaves of `before` that `after` no longer gives (a Blender data name equal to its object's aside), sorted.
fn lost(before: &Value, after: &Value, tool: &str) -> Vec<String> {
    let after = leaves(after);
    let have: HashSet<(Option<String>, String)> = after.iter().map(|(k, v)| (k.clone(), py_dumps(v))).collect();
    let names: Vec<&Value> = after.iter().filter(|(k, _)| k.as_deref() == Some("name")).map(|(_, v)| v).collect();
    let out: BTreeSet<String> = leaves(before)
        .into_iter()
        .filter(|(k, v)| {
            said(k.as_deref(), v, tool) && !have.contains(&(k.clone(), py_dumps(v)))
                && !(k.as_deref() == Some("data") && names.iter().any(|n| py_eq(n, v)))
        })
        .map(|(k, v)| format!("{}={}", k.as_deref().unwrap_or("None"), py_repr(&v)))
        .collect();
    out.into_iter().collect()
}

// ---------------------------------------------------------------- the check

struct State {
    /// The server before plan item 24, on the same mailbox.
    old: Client,
    /// The tool script's file in the run's scripts folder (job "scripts"), which Daz Studio reads at every call.
    script: PathBuf,
    old_dsa: Vec<u8>,
    new_dsa: Vec<u8>,
    /// The tree of the commit before (job "before"), forward slashes.
    before_tree: String,
    sizes: Vec<Value>,
}

impl State {
    fn use_dsa(&self, old: bool) {
        let dsa = if old { &self.old_dsa } else { &self.new_dsa };
        fs::write(&self.script, dsa).unwrap_or_else(|e| panic!("{}: {e}", self.script.display()));
    }
}

fn read(path: &Path) -> Vec<u8> {
    fs::read(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_check(&args, "24", |c, side| {
        let before_tree = py_str(&get(&c.job, "before"));
        let scripts = PathBuf::from(py_str(&get(&c.job, "scripts")));
        let dsa = Path::new("daz").join("plugin").join("scripts").join("dbmcp_tools.dsa");
        let server = Path::new(&before_tree).join("src").join("dbmcp_server.py");
        let mut cmd = Command::new("python");
        cmd.arg("-I").arg(&server).args(["--app", "daz", "--mailbox"]).arg(&c.root);
        let old = Client::command(&mut cmd, &c.run.join("server-before-stderr.txt"), "before");
        let mut s = State { old, script: scripts.join("dbmcp_tools.dsa"), old_dsa: read(&Path::new(&before_tree).join(&dsa)),
            new_dsa: read(&daz_plugin::source().join("scripts").join("dbmcp_tools.dsa")), before_tree, sizes: Vec::new() };
        let names = tool_names(&s.old);
        c.check("the server before plan item 24 runs on the same mailbox", names.contains(&json!("find_properties")),
            json!(""));
        let (shirt, hair) = load(c, &s)?;
        daz_reads(c, &mut s, &shirt, &hair);
        to_blender(c)?;
        blender_reads(c, side, &mut s)?;
        total(c, &s);
        s.old.close();
        s.use_dsa(false);
        quit_blender(c, side);
        Ok(())
    })
}

/// Genesis 9, the shirt and the hair, posed: the paths of the shirt and the hair.
fn load(c: &mut DazCheck, s: &State) -> Result<(String, String), super::daz::Stop> {
    s.use_dsa(false);
    load_genesis(c)?;
    let shirt = py_str(&load_shirt(c)?);
    let call = daz_long(c, "load_content", json!({"path": HAIR, "target": FIGURE_NODE}));
    let d = call.d();
    c.must("load_content: a hair fitted to Genesis 9", call.ok() && truthy(&get(&d, "added")), shown(&call, 400))?;
    let hair = py_str(at(&list(&get(&d, "added"))[0], "path"));
    let call = daz_long(c, "set_properties", json!({"changes": pose()}));
    c.must("set_properties poses Genesis 9", call.ok(), json!(clip(&call.text, 400)))?;
    Ok((shirt, hair))
}

/// The answer before and after of one call to the Daz server: (before, after; None for an error), and both texts.
fn both(c: &mut DazCheck, s: &State, tool: &str, args: &Value) -> (Option<String>, Option<String>, [String; 2]) {
    s.use_dsa(true);
    let r0 = long_on(c, Some(&s.old), "daz", tool, args.clone());
    s.use_dsa(false);
    let r1 = daz_long(c, tool, args.clone());
    let (b, a) = ((!is_error(&r0.r)).then(|| r0.text.clone()), (!is_error(&r1.r)).then(|| r1.text.clone()));
    (b, a, [r0.text, r1.text])
}

#[allow(clippy::too_many_arguments)]
fn measure(c: &mut DazCheck, s: &mut State, side: &str, tool: &str, args: &Value, before: Option<String>,
    after: Option<String>, raw: [String; 2]) {
    let missing: Vec<String> = match (&before, &after) {
        (Some(b), Some(a)) => match (serde_json::from_str::<Value>(b), serde_json::from_str::<Value>(a)) {
            (Ok(mut old), Ok(new)) => {
                if tool == "get_object_details" {
                    let limit = get(args, "max_items").as_u64().unwrap_or(50) as usize;
                    if let Some(Value::Object(props)) = old.get_mut("custom_properties") {
                        props.values_mut().for_each(|v| *v = as_b3(v, limit));
                    }
                }
                lost(&old, &new, tool)
            }
            _ => vec!["(not JSON)".into()],
        },
        _ => vec!["(an error)".into()],
    };
    let shown: Vec<&String> = missing.iter().take(20).collect();
    let length = |t: &Option<String>| t.as_deref().unwrap_or("").chars().count();
    s.sizes.push(json!({"side": side, "tool": tool, "args": args, "before": length(&before), "after": length(&after),
        "lost": shown}));
    let errors: Vec<String> =
        raw.iter().zip([&before, &after]).filter(|(_, a)| a.is_none()).map(|(t, _)| clip(t, 300)).collect();
    c.check(&format!("{side} {tool} {}: answers both ways, nothing said before is lost (rules S20, D3, D18, S15, B3)",
        dumps(args)), before.is_some() && after.is_some() && missing.is_empty(), json!({"lost": shown, "errors": errors}));
}

fn daz_reads(c: &mut DazCheck, s: &mut State, shirt: &str, hair: &str) {
    let calls = [
        ("get_scene_summary", json!({})),
        ("get_node_details", json!({"node": FIGURE_NODE})),
        ("get_node_details", json!({"node": FIGURE_NODE, "properties": "all", "filter": "smile"})),
        ("get_node_details", json!({"node": "Genesis9/l_forearm", "properties": "all"})),
        ("get_node_details", json!({"node": shirt})),
        ("get_node_details", json!({"node": hair})),
        ("find_properties", json!({"query": "smile"})),
        ("find_properties", json!({"query": "bend", "node": "Genesis9/l_forearm"})),
        ("search_content", json!({"query": "genesis 9 base shirt"})),
        ("search_content", json!({"query": "eirgrid"})),
    ];
    for (tool, args) in calls {
        let (before, after, raw) = both(c, s, tool, &args);
        measure(c, s, "Daz", tool, &args, before, after, raw);
    }
}

fn to_blender(c: &mut DazCheck) -> Step {
    let folder = super::daz12::folder(c, "pkg");
    let call = daz_long(c, "send_to_blender", json!({"export": {"nodes": [FIGURE_NODE], "folder": folder}}));
    c.must("send_to_blender sends the posed figure with its shirt and hair (rule S18)", call.ok(),
        json!(clip(&call.text, 600)))
}

/// A file Python read in text mode: its line ends as "\n".
fn text_mode(text: String) -> String {
    text.replace("\r\n", "\n").replace('\r', "\n")
}

fn blender_reads(c: &mut DazCheck, side: &Side, s: &mut State) -> Step {
    let call = blender_long(c, side, "get_scene_summary", json!({}));
    c.must("Blender's scene summary", call.ok(), json!(clip(&call.text, 400)))?;
    let objects: Vec<Value> = list(&get(&call.d(), "objects"))
        .iter()
        .filter(|o| ["MESH", "ARMATURE"].iter().any(|t| get(o, "type") == *t))
        .map(|o| at(o, "name").clone())
        .collect();
    c.data.insert("blender_objects".into(), json!(objects));
    let calls: Vec<(&str, Value)> = std::iter::once(("get_scene_summary", json!({})))
        .chain(objects.iter().map(|n| ("get_object_details", json!({"object": n}))))
        .chain(std::iter::once(("check_scene", json!({}))))
        .collect();
    let dir = c.run.join("blender-before");
    fs::create_dir_all(&dir).unwrap_or_else(|e| panic!("{}: {e}", dir.display()));
    for (i, (tool, args)) in calls.into_iter().enumerate() {
        let out = util::slashes(&dir.join(format!("{i}.json")));
        let code = format!("_BEFORE = {}\n_TOOL = {}\n_ARGS = {}\n_OUT = {}\n{BEFORE_PY}", py_repr(&json!(s.before_tree)),
            py_repr(&json!(tool)), py_repr(&args), py_repr(&json!(out)));
        let r0 = blender_long(c, side, "run_blender_python", json!({"code": code}));
        let before = (!is_error(&r0.r) && Path::new(&out).is_file())
            .then(|| text_mode(fs::read_to_string(&out).unwrap_or_else(|e| panic!("{out}: {e}"))));
        let r1 = blender_long(c, side, tool, args.clone());
        let after = (!is_error(&r1.r)).then(|| r1.text.clone());
        measure(c, s, "Blender", tool, &args, before, after, [r0.text, r1.text]);
    }
    Ok(())
}

fn total(c: &mut DazCheck, s: &State) {
    c.data.insert("sizes".into(), json!(s.sizes));
    let mut sums = Map::new();
    for side in [Some("Daz"), Some("Blender"), None] {
        let rows: Vec<&Value> = s.sizes.iter().filter(|r| side.is_none_or(|n| get(r, "side") == n)).collect();
        let sum = |key: &str| rows.iter().map(|r| get(r, key).as_u64().unwrap_or(0)).sum::<u64>();
        let (b, a) = (sum("before"), sum("after"));
        let shorter = if b > 0 { json!(round(1.0 - a as f64 / b as f64, 3)) } else { Value::Null };
        sums.insert(side.unwrap_or("all").into(), json!({"before": b, "after": a, "shorter": shorter}));
    }
    let sums = Value::Object(sums);
    c.data.insert("sums".into(), sums.clone());
    println!("{}", py_dumps(&sums));
    let shorter = get(&get(&sums, "all"), "shorter").as_f64();
    c.check(&format!("all after answers together at least {:.0}% shorter than before (plan item 24)", TARGET * 100.0),
        shorter.is_some_and(|v| v >= TARGET), sums);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_leaf_lost_is_one_the_answer_before_gave_and_rule_s20_does_not_leave_out() {
        let before = json!({"name": "Genesis 9", "data": "Genesis 9 Mesh", "label": "G9", "selected": false,
            "visible": false, "count_total": 3, "default": 1, "type": "float", "props": [{"name": "a", "value": 1.0}],
            "gone": "x"});
        let after = json!({"name": "Genesis 9 Mesh", "label": "G9", "props": [{"name": "a", "value": 1.0}]});
        // selected false and visible true are usual, default and *_total go without saying, type float is said
        // otherwise, data equal to an object's name is aside; visible false is not usual
        assert_eq!(lost(&before, &after, "get_node_details"), ["gone='x'", "name='Genesis 9'", "visible=False"]);
        // 1 and 1.0 are two values, as json.dumps writes them
        assert_eq!(lost(&json!({"value": 1}), &json!({"value": 1.0}), "t"), ["value=1"]);
        assert!(lost(&json!({"type": "Figure"}), &json!({}), "search_content").is_empty());
    }

    #[test]
    fn a_custom_property_is_cut_as_rule_b3_cuts_it() {
        assert_eq!(as_b3(&json!([1, 2, 3, [4, 5, 6]]), 2), json!([1, 2, "... 2 more"]));
        assert_eq!(as_b3(&json!({"a": 1, "b": 2, "c": 3}), 2), json!({"a": 1, "b": 2, "...": "1 more"}));
        assert_eq!(as_b3(&json!("x".repeat(205)), 50), json!(format!("{}...[cut]", "x".repeat(200))));
        assert_eq!(as_b3(&json!(vec!["y".repeat(150); 10]), 50), Value::Null, "over MAX_VALUE as json.dumps writes it");
        assert_eq!(dumps(&json!({"node": "Genesis9", "properties": "all"})), r#"{"node": "Genesis9", "properties": "all"}"#);
        assert_eq!(dumps(&json!({"object": "Hé"})), r#"{"object": "Hé"}"#);
    }

    #[test]
    fn python_reprs_as_python_writes_them() {
        assert_eq!(py_repr(&json!({"object": "it's"})), r#"{'object': "it's"}"#);
        assert_eq!(py_repr(&json!("C:/a\\b\n")), r"'C:/a\\b\n'");
        assert_eq!(py_repr(&json!([true, null, 2])), "[True, None, 2]");
    }

    #[test]
    fn a_commit_from_before_the_merge_and_one_after_it_are_both_extracted() {
        // plan item 55: BEFORE has this side's files at its root, item 70's last commit under mcp/ (item 71 moved the
        // extension to blender/ropeway)
        for commit in [BEFORE, "aef83b1"] {
            let dir = util::TempDir::new("xtask-daz24-").unwrap();
            let folder = dir.path().join("before");
            extract(commit, &folder).unwrap_or_else(|e| panic!("{commit}: {e}"));
            assert!(folder.join("src").join("dbmcp").join("__init__.py").is_file(), "{commit}");
            assert!(folder.join("daz").join("plugin").join("scripts").join("dbmcp_tools.dsa").is_file(), "{commit}");
            assert!(folder.join("blender").join("dazblender_mcp").is_dir(), "{commit}");
        }
        assert!(has("aef83b1", "mcp/blender/dazblender_mcp") && has("aef83b1", "spec/MAILBOX.md"));
        assert!(!has(BEFORE, "spec/MAILBOX.md") && !has(BEFORE, "mcp/blender/dazblender_mcp"));
    }
}
