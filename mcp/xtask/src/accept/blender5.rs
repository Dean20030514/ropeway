// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! What the Blender drivers of plan items 5a to 5d share, ported from tests/blender/accept_item5a.py (plan item 37).
//!
//! Each version in turn, never two at once, with a window opened behind other windows, running
//! tests/blender/item5a_scene.py, which installs this repository's extension and DazBlenderBridge's (assembled from
//! --bridge by its `cargo xtask build-blender-ext`, default ..\bridge) into the throwaway profile. Besides
//! crate::live::blender's isolation every Blender gets DBB_MAILBOX inside its run folder. The Tester reads the scene
//! back with run_blender_python (switched on by the scene script's test timer, as the user would), each driver with
//! its own scene state. What a driver keeps besides its checks goes into <run>/record.json.

use super::blender_versions;
use super::blender3::tool_names;
use super::scene::{Tester, quits, watch_presence};
use crate::live::blender::{Instance, Run};
use crate::live::client::Client;
use crate::live::{at, clip, data_of, is_error, panic_text, py_str, round, text_of, write_json};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Instant;

/// DazBlenderBridge's extension as item5a_scene.py enables it.
pub const BRIDGE: &str = "bl_ext.user_default.dbb_bridge";

/// The scene as Blender reads it, short enough for one result (shape keys as a count and a digest of their names).
pub const STATE: &str = r#"
import hashlib
def _digest(names):
    return hashlib.sha1("\n".join(names).encode()).hexdigest()[:12]

def _state():
    s, L = C.scene, C.view_layer
    skip = ("window_managers", "screens", "workspaces")
    out = {"mode": C.mode, "active": L.objects.active.name if L.objects.active else None,
           "selected": sorted(o.name for o in L.objects if o.select_get()), "objects": {},
           "collections": sorted(c.name for c in s.collection.children_recursive),
           "settings": [s.cycles.transparent_max_bounces, s.eevee.use_raytracing],
           "world": [s.world.name if s.world else None, round(s.view_settings.exposure, 4)],
           "data": {p.identifier: len(getattr(D, p.identifier)) for p in D.bl_rna.properties
                    if p.type == "COLLECTION" and p.identifier not in skip}}
    for o in s.objects:
        row = {"type": o.type, "parent": o.parent.name if o.parent else None,
               "collections": sorted(c.name for c in o.users_collection), "modifiers": [m.type for m in o.modifiers]}
        if o.type == "MESH":
            keys = [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
            row.update(vertices=len(o.data.vertices), faces=len(o.data.polygons), shape_keys=len(keys),
                       shape_key_names=_digest(keys), materials=len(o.material_slots))
        if o.type == "ARMATURE":
            row["bones"] = len(o.data.bones)
        out["objects"][o.name] = row
    return out
"#;

pub fn scene() -> PathBuf {
    util::root().join("tests").join("blender").join("item5a_scene.py")
}

fn undos(n: usize) -> String {
    "bpy.ops.ed.undo()\n".repeat(n)
}

/// A path as Python's repr() writes it (a JSON string is a Python string literal too).
pub fn literal(path: &Path) -> String {
    Value::String(path.display().to_string()).to_string()
}

/// --package, --bridge and --versions of a driver.
pub struct Options {
    pub versions: Vec<String>,
    pub package: PathBuf,
    pub bridge: PathBuf,
}

/// The newest `<run>/<folder>` that holds a manifest.json among the Daz runs of `item` (work/daz-runs/*-<item>).
pub fn newest(item: &str, folder: &str) -> Option<PathBuf> {
    let runs = util::root().join("work").join("daz-runs");
    let suffix = format!("-{item}");
    let mut found: Vec<PathBuf> = fs::read_dir(runs).ok()?.flatten()
        .filter(|e| e.file_name().to_string_lossy().ends_with(&suffix))
        .map(|e| e.path().join(folder))
        .filter(|p| p.join("manifest.json").is_file())
        .collect();
    found.sort();
    found.pop()
}

fn said(e: String) -> u8 {
    println!("{e}");
    2
}

/// --package <folder> (default `newest`, and without one `no_package` is said), --bridge <repository> (default
/// ..\bridge; it must hold `needs`) and --versions; else exit code 2.
pub fn options(mut args: Vec<String>, newest: Option<PathBuf>, no_package: &str, needs: &str) -> Result<Options, u8> {
    let package = util::take_value(&mut args, "--package").map_err(said)?;
    let bridge = util::take_value(&mut args, "--bridge").map_err(said)?;
    let versions = blender_versions(args)?;
    let Some(package) = package.map(PathBuf::from).or(newest).filter(|p| p.join("manifest.json").is_file()) else {
        println!("{no_package}");
        return Err(2);
    };
    let root = util::root();
    let bridge = bridge.map_or_else(|| root.parent().unwrap_or(&root).join("bridge"), PathBuf::from);
    if !bridge.join(needs).is_file() {
        println!("DazBlenderBridge not found at {}: give --bridge <repository>", bridge.display());
        return Err(2);
    }
    let absolute = |p: &Path| std::path::absolute(p).unwrap_or_else(|e| panic!("{}: {e}", p.display()));
    Ok(Options { versions, package: absolute(&package), bridge: absolute(&bridge) })
}

/// Every file of `from` copied into `to` (a driver works on its own copy of the package).
pub fn copy_tree(from: &Path, to: &Path) {
    fs::create_dir_all(to).unwrap_or_else(|e| panic!("{}: {e}", to.display()));
    for entry in fs::read_dir(from).unwrap_or_else(|e| panic!("{}: {e}", from.display())).flatten() {
        let target = to.join(entry.file_name());
        if entry.path().is_dir() {
            copy_tree(&entry.path(), &target);
        } else {
            fs::copy(entry.path(), &target).unwrap_or_else(|e| panic!("{}: {e}", target.display()));
        }
    }
}

/// `cargo`, run in DazBlenderBridge's folder `bridge`. `..\bridge` is in this repository's Cargo workspace and builds
/// into its target folder (root plan item 56; Ferry's xtask is bridge-xtask.exe there, next to our mcp-xtask.exe).
/// Any other folder (a `--bridge` snapshot) builds into its own `target`: cargo also reads the .cargo\config.toml of
/// every folder above, so under this repository it would build into ours, where the compiled module of a commit from
/// before item 56 is not looked for (its `pymodule` reads CARGO_TARGET_DIR, else its own `target`).
pub fn bridge_cargo(bridge: &Path) -> Command {
    let mut cmd = Command::new("cargo");
    cmd.current_dir(bridge);
    let ours = util::workspace_root().join("bridge");
    if fs::canonicalize(bridge).ok() != fs::canonicalize(&ours).ok() {
        cmd.env("CARGO_TARGET_DIR", bridge.join("target"));
    }
    cmd
}

/// Python run with DazBlenderBridge's src folder on its path, its argv after `-c` the `args`: its standard output.
/// DazBlenderBridge's package writer and synthetic records are called from Python (its dbb_format; since its plan
/// item 29.1 that needs its compiled module, `cargo xtask pymodule` there), so the drivers call them.
pub fn bridge_python(bridge: &Path, code: &str, args: &[&Path]) -> String {
    let out = Command::new("python")
        .arg("-I")
        .arg("-c")
        .arg(format!("import sys\nsys.path.insert(0, sys.argv[1])\n{code}"))
        .arg(bridge.join("src"))
        .args(args)
        .output()
        .unwrap_or_else(|e| panic!("python: {e}"));
    if !out.status.success() {
        panic!("Problem: python with DazBlenderBridge: {}", clip(&String::from_utf8_lossy(&out.stderr), 800));
    }
    String::from_utf8_lossy(&out.stdout).trim().to_string()
}

/// Sets `stop` when dropped: the presence watcher ends even when the call it watches panics.
struct Stop<'s>(&'s AtomicBool);

impl Drop for Stop<'_> {
    fn drop(&mut self) {
        self.0.store(true, Ordering::Relaxed);
    }
}

/// The Tester of items 5a to 5d: the shared one, with a driver's scene state and what it keeps in record.json.
pub struct T5<'a, 'b> {
    pub t: Tester<'a>,
    pub package: PathBuf,
    pub bridge: PathBuf,
    pub record: &'b mut Map<String, Value>,
    /// This Blender's temporary Daz content directory and the explicit package folders (items 5b and 5d).
    pub content: PathBuf,
    pub out: PathBuf,
    /// The manifests sent (items 5b and 5d), for the Daz side.
    pub packages: Map<String, Value>,
    /// What a group leaves for later ones (item 5d: the whole export's value per frame).
    pub carry: Map<String, Value>,
    /// Python put before every call's code (item 5b's names), the code defining the state and the function that
    /// reads it.
    prefix: String,
    state: String,
    state_fn: &'static str,
}

/// A group of checks.
pub type Step = for<'x, 'a, 'b> fn(&'x mut T5<'a, 'b>);

impl<'a, 'b> T5<'a, 'b> {
    pub fn new(t: Tester<'a>, opts: &Options, record: &'b mut Map<String, Value>) -> T5<'a, 'b> {
        let folder = t.inst.folder.clone();
        T5 {
            t,
            package: opts.package.clone(),
            bridge: opts.bridge.clone(),
            record,
            content: folder.join("content"),
            out: folder.join("out"),
            packages: Map::new(),
            carry: Map::new(),
            prefix: String::new(),
            state: STATE.to_string(),
            state_fn: "_state",
        }
    }

    /// The state read by `state_fn` of `state`, with `prefix` before every call's code.
    pub fn with_state(mut self, prefix: &str, state: String, state_fn: &'static str) -> Self {
        self.prefix = prefix.to_string();
        self.state = state;
        self.state_fn = state_fn;
        self
    }

    pub fn manifest(&self) -> PathBuf {
        self.package.join("manifest.json")
    }

    pub fn check(&mut self, name: &str, ok: bool, detail: Value) -> bool {
        self.t.check(name, ok, detail)
    }

    /// One group of checks; one that stops part-way is a failed check, and the other groups still run.
    pub fn group(&mut self, name: &str, f: Step) {
        if let Err(payload) = catch_unwind(AssertUnwindSafe(|| f(self))) {
            self.check(&format!("{name} ran to its end"), false, json!(clip(&panic_text(&*payload), 1000)));
        }
    }

    /// record.json's `<label><suffix>`.
    pub fn keep(&mut self, suffix: &str, value: Value) {
        self.record.insert(format!("{}{suffix}", self.t.label), value);
    }

    pub fn kept(&mut self, suffix: &str) -> &mut Value {
        self.record.entry(format!("{}{suffix}", self.t.label)).or_insert_with(|| json!({}))
    }

    pub fn tool(&self, name: &str, arguments: Value, timeout_s: f64) -> Value {
        self.t.client.tool_with(name, arguments, timeout_s, None).0
    }

    /// A call's data; a failed call ends the group.
    pub fn data(&self, name: &str, arguments: Value, timeout_s: f64) -> Value {
        let r = self.tool(name, arguments.clone(), timeout_s);
        if is_error(&r) {
            panic!("Problem: {name} {arguments}: {}", clip(&text_of(&r), 800));
        }
        data_of(&r)
    }

    /// The value of Python run in Blender.
    pub fn py(&self, code: &str) -> Value {
        let r = self.tool("run_blender_python", json!({"code": format!("{}{code}", self.prefix)}), 180.0);
        if is_error(&r) {
            panic!("Problem: run_blender_python: {}", clip(&text_of(&r), 800));
        }
        at(&data_of(&r), "value").clone()
    }

    /// The state after `undo` undo steps; with `keep`, the values behind its digests are kept in Blender too
    /// (item 5b's _keep).
    pub fn state(&self, undo: usize, keep: bool) -> Value {
        let keep = if keep { "\n_keep()" } else { "" };
        self.py(&format!("{}{}{keep}\n{}()", undos(undo), self.state, self.state_fn))
    }

    /// (state, state after `steps` undos), read in one call before its own undo step.
    pub fn after_undo(&self, steps: usize) -> (Value, Value) {
        let f = self.state_fn;
        let v = self.py(&format!("{}\n_a = {f}()\n{}[_a, {f}()]", self.state, undos(steps)));
        (crate::live::nth(&v, 0).clone(), crate::live::nth(&v, 1).clone())
    }

    /// The call fails with `code` and all of `words` in its text; (that, the text's start).
    pub fn refused(&self, name: &str, arguments: Value, words: &[&str], code: &str) -> (bool, String) {
        let r = self.tool(name, arguments, 180.0);
        let t = text_of(&r);
        (is_error(&r) && t.contains(code) && words.iter().all(|w| t.contains(w)), clip(&t, 400))
    }

    /// (result, seconds, (when, busy) of each presence update while it ran).
    pub fn timed(&self, name: &str, arguments: Value, timeout_s: f64) -> (Value, f64, Vec<(f64, Value)>) {
        let stop = AtomicBool::new(false);
        let seen: Mutex<Vec<(f64, Value)>> = Mutex::new(Vec::new());
        let base = Instant::now();
        let inst = self.t.inst;
        let (r, seconds) = std::thread::scope(|s| {
            s.spawn(|| watch_presence(inst, &stop, &seen, base));
            let _stop = Stop(&stop);
            let t0 = Instant::now();
            let r = self.tool(name, arguments, timeout_s);
            (r, round(t0.elapsed().as_secs_f64(), 2))
        });
        (r, seconds, seen.into_inner().unwrap())
    }
}

/// The presence updates for record.json: [seconds, busy], the first 50.
pub fn presence(seen: &[(f64, Value)]) -> Value {
    json!(seen.iter().take(50).map(|(t, b)| json!([round(*t, 2), b])).collect::<Vec<_>>())
}

/// `busy` seen in an update.
pub fn busy_seen(seen: &[(f64, Value)]) -> bool {
    seen.iter().any(|(_, b)| b == &json!(true))
}

/// The tools tools/list gives, by name, in its order.
pub fn listed(client: &Client) -> Vec<(String, Value)> {
    let r = client.call("tools/list", json!({}), 90.0);
    let tools = r["result"]["tools"].as_array().cloned().unwrap_or_default();
    tools.into_iter().map(|t| (py_str(&t["name"]), t)).collect()
}

/// tools/list gives the catalog's Blender tools in its order.
pub fn catalog_order(tools: &[(String, Value)]) -> bool {
    let names: Vec<Value> = tools.iter().map(|(n, _)| json!(n)).collect();
    names == tool_names()
}

/// One version: Blender with a window in <run>/window-<version>/, started, its truth kept, one client; `body` runs the
/// driver's checks (from tools/list on) and, when it got that far, the quit is checked.
pub fn window_run(run: &mut Run, opts: &Options, record: &mut Map<String, Value>, version: &str, client_name: &str,
                  body: impl FnOnce(&mut Run, &Client, &Instance, &str, &mut Map<String, Value>) -> bool) {
    let root = run.dir.join(format!("mailbox-{version}"));
    let tag = format!("window-{version}");
    run.env = vec![
        ("DBB_MAILBOX".into(), run.dir.join(&tag).join("dbb-mailbox").into()),
        ("DBMCP_BRIDGE_REPO".into(), opts.bridge.clone().into()),
    ];
    let inst = run.launch(version, &tag, &root, false, &[], 0);
    if !run.ready(&inst, 120.0) {
        return;
    }
    let truth = inst.truth();
    let label = format!("Blender {}", py_str(at(&truth, "version")));
    record.insert(format!("{label} truth"), truth);
    let client = Client::new(&root, &run.dir.join(format!("server-{version}.txt")), "blender", client_name);
    let went_on = catch_unwind(AssertUnwindSafe(|| body(run, &client, &inst, &label, record)));
    if let Ok(true) = went_on {
        quits(run, &inst, &label);
    }
    client.close();
    if let Err(payload) = went_on {
        std::panic::resume_unwind(payload);
    }
}

/// The run's record.json: what the checks saw besides their results.
pub fn write_record(run: &Run, record: Map<String, Value>) {
    write_json(&run.dir.join("record.json"), &Value::Object(record));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bridge_cargo_builds_a_snapshot_into_its_own_target() {
        // root plan item 56: ..\bridge builds into the workspace's target folder, another folder into its own
        let target = |cmd: &Command| {
            cmd.get_envs().find(|(k, _)| *k == "CARGO_TARGET_DIR").and_then(|(_, v)| v.map(PathBuf::from))
        };
        assert_eq!(target(&bridge_cargo(&util::workspace_root().join("bridge"))), None);
        let dir = util::TempDir::new("xtask-bridge-cargo").unwrap();
        assert_eq!(target(&bridge_cargo(dir.path())), Some(dir.path().join("target")));
    }
}