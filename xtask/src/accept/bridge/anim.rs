// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! What Daz Studio shows after loading Blender's animated packages, frame by frame, against what Blender evaluated: two
//! checks of tests/daz/anim_to_daz_g9.dsa runs. A frame passes with every vertex and bone point within 0.001 cm, morph
//! and driven values within 0.001 and the sliders' own values within 1e-6 (sliders.rs, evaluated.rs).
//!
//! `accept daz-check anim-to-daz-g9 <run> [<its plugin run>]` (plan item 10.2; was tests/daz/check_anim_to_daz_g9.py).
//! For each combination file of the run (tests/blender/anim_to_daz_g9.py in Blender 5.2 and 5.3):
//!   - native, driver-rig, rigify: 12 or more frames, every one passes; the load reports no failure and no warning; Daz's
//!     time step is 4800 / fps, its animation and play ranges are the package's frames and its current time the package's
//!     current frame; every keyed property has one linear key at each frame time of the range; the loader keyed as many
//!     properties as it reports and set locked channels;
//!   - static: within the same tolerances, no timeline in the load's result, Daz's timeline as before the load;
//!   - a package without the figure node (Blender's armature object did not move) leaves the figure's keys as they were
//!     (the run then puts the figure at rest), and one such load followed one that keyed the figure;
//!   - limits: the head's Y rotation listed as held by its limits from the first frame its preset value passes them (and
//!     nothing else listed); the frames before it match, the last frame does not;
//!   - the native preset keyed with raw value = preset value, as a double click keys it (first file): every frame as above
//!     (plan item 17.2: the preset holds own values);
//!   - negative controls, more than 10 times the tolerance off at every frame: each native frame in Daz against Blender's
//!     next frame; the native preset of what Blender showed (the exporter before plan item 17.2) keyed the same way (first
//!     file).
//!
//! The mailbox without the plugin (the first file's request, Load from Blender): the reply is ok and names the frames,
//! nothing is left waiting, the timeline and keys as above, every frame as native's. With the plugin run: the same for
//! the request the plugin loaded. Writes anim-check.json into the run.
//!
//! `accept daz-check retarget-to-daz <run> [<another such run> ...]` (plan item 27 acceptance 2; was
//! tests/daz/check_retarget_to_daz.py): the retargeted motions tests/blender/retarget_to_daz.py sent, one run per figure
//! (Genesis 9, Genesis 8 Female; job.figure). For each combination file of each run:
//!   - Blender's own checks passed (names matched, the Genesis 9 round trip, the Rigify transfer's FK measure, the
//!     timeline, no warning);
//!   - every scenario (mixamo, own, from-g9, rigify): 12 or more frames, every one passes; the load reports no failure and
//!     no warning; Daz's timeline and keys as the package's;
//!   - negative control, more than 10 times the tolerance off at every frame: each mixamo frame in Daz against Blender's
//!     next frame.
//!
//! Writes retarget-check.json into each run.

use super::evaluated::{Skeleton, all_hold, compare, skeletons};
use super::sliders::{NEGATIVE, TOL, TOL_OWN};
use super::{file_name, file_stem, items, num, nums, read, text, usage};
use crate::live::{at, indented, truthy, write_json};
use dazblender_mailbox::mailbox;
use dbb_format::dson;
use serde_json::{Map, Value, json};
use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};

const MIN_FRAMES: usize = 12;
const TICKS: f64 = 4800.0;
/// dbb_import.js TOLERANCE
const LOADER_TOL: f64 = 1e-4;
const HEAD_Y: &str = "/head:?rotation/y/value";

/// One combination file, and the folder of Daz's records of it.
struct File {
    data: Value,
    skeletons: HashMap<String, Skeleton>,
}

impl File {
    fn open(path: &str) -> File {
        let data = read(path);
        File { skeletons: skeletons(&data), data }
    }

    fn scenarios(&self) -> &[Value] {
        items(at(&self.data, "scenarios"))
    }

    /// The combinations (frames) of a scenario.
    fn frames(&self, label: &str) -> Vec<&Value> {
        items(at(&self.data, "combos")).iter().filter(|e| e["mode"] == label).collect()
    }
}

/// One frame in Daz against Blender's.
#[derive(Clone)]
struct Row {
    frame: i64,
    geo: f64,
    value: f64,
    own: f64,
    missing: bool,
    /// Everything measured, for the report.
    seen: Value,
}

impl Row {
    fn of(file: &File, entry: &Value, frame: i64, daz: &Value) -> Row {
        let run = Path::new(text(at(&file.data, "run")));
        let c = compare(entry, daz, run, &file.data, &file.skeletons[text(at(entry, "package"))]);
        let (vertex, geo) = (c.vertex(), c.geo());
        let worst = c.vertex_cm.iter().fold(None::<(&String, f64)>, |most, (id, v)| match most {
            Some((_, m)) if m >= num(v) => most,
            _ => Some((id, num(v))),
        });
        let place = if c.bone_cm >= vertex { c.bone_where.clone() } else { json!(worst.map(|(id, _)| id)) };
        let seen = json!({"frame": frame, "geo": geo, "geo_where": place, "vertex_cm": vertex, "bone_cm": c.bone_cm,
            "bone_where": c.bone_where, "value": c.value, "value_where": c.value_where, "own": c.own,
            "own_where": c.own_where, "missing": c.missing(5)});
        Row { frame, geo, value: c.value, own: c.own, missing: !c.missing.is_empty(), seen }
    }

    fn passes(&self) -> bool {
        !self.missing && self.geo <= TOL && self.value <= TOL && self.own <= TOL_OWN
    }
}

fn frame_of(entry: &Value) -> i64 {
    at(entry, "frame").as_i64().expect("a frame number")
}

/// One row per frame: Daz's record <prefix>-f<frame> against Blender's entry `shift` frames later.
fn rows_for(file: &File, label: &str, folder: &Path, prefix: &str, shift: i64) -> Vec<Row> {
    let entries = file.frames(label);
    let by_frame: HashMap<i64, &Value> = entries.iter().map(|e| (frame_of(e), *e)).collect();
    let mut rows = Vec::new();
    for frame in entries.iter().map(|e| frame_of(e)) {
        let Some(blender) = by_frame.get(&(frame + shift)) else { continue };
        let name = format!("{prefix}-f{frame:03}.json");
        let path = folder.join(&name);
        rows.push(if path.is_file() {
            Row::of(file, blender, frame, &read(path))
        } else {
            let none = f64::INFINITY;
            Row { frame, geo: none, value: none, own: none, missing: true,
                seen: json!({"frame": frame, "missing": [format!("no Daz record {name}")]}) }
        });
    }
    rows
}

/// Enough frames, and every one passes.
fn match_all(rows: &[Row]) -> bool {
    rows.len() >= MIN_FRAMES && rows.iter().all(Row::passes)
}

/// Enough frames, and every one far off.
fn far_off(rows: &[Row], frames: usize) -> bool {
    rows.len() >= frames && rows.iter().all(|r| r.geo > NEGATIVE)
}

/// The first `n` rows that do not pass.
fn not_passing(rows: &[Row], n: usize) -> Vec<&Value> {
    rows.iter().filter(|r| !r.passes()).map(|r| &r.seen).take(n).collect()
}

fn summary(rows: &[Row]) -> Value {
    let worst = rows.iter().fold(None::<&Row>, |most, r| if most.is_some_and(|m| m.geo >= r.geo) { most } else { Some(r) });
    let most = |of: fn(&Row) -> f64| rows.iter().map(of).reduce(f64::max);
    json!({"frames": rows.len(), "passed": rows.iter().filter(|r| r.passes()).count(),
        "worst_geo_cm": worst.map(|w| w.geo), "worst_frame": worst.map(|w| w.frame),
        "worst_where": worst.map(|w| &w.seen["geo_where"]), "worst_value": most(|r| r.value), "worst_own": most(|r| r.own),
        "min_geo_cm": rows.iter().map(|r| r.geo).reduce(f64::min)})
}

/// Daz's timeline after a load is the package's.
fn timeline_ok(rec: &Value, tl: &Value) -> bool {
    let step = (TICKS / num(at(tl, "fps"))).round_ties_even();
    let (first, count) = (num(at(tl, "start_frame")), num(at(tl, "frame_count")));
    let range = [first * step, (first + count - 1.0) * step];
    let after = at(rec, "after");
    num(at(after, "step")) == step && nums(at(after, "anim")) == range && nums(at(after, "play")) == range
        && num(at(after, "time")) == num(at(tl, "current_frame")) * step
}

/// The timeline a load says it set is the package's.
fn loader_timeline_ok(got: &Value, tl: &Value) -> bool {
    !got.is_null() && (num(at(got, "fps")) - num(at(tl, "fps"))).abs() < 1e-9
        && ["start_frame", "frame_count", "current_frame"].iter().all(|k| num(at(got, k)) == num(at(tl, k)))
}

/// One linear key per frame for every keyed property; `pose`: what the loader says it keyed, null when not known.
fn keys_ok(rec: &Value, pose: &Value) -> bool {
    let k = &rec["keys"];
    let keyed = k["keyed"].as_f64().unwrap_or(0.0);
    !["missing", "wrongCount", "notLinear"].iter().any(|wrong| truthy(&k[wrong])) && keyed > 0.0
        && (pose.is_null() || (keyed == num(at(pose, "changed"))
            && num(at(pose, "keys")) == num(at(pose, "changed")) * num(at(pose, "frames"))))
}

fn clean(rec: &Value) -> bool {
    truthy(at(rec, "ok")) && !truthy(at(rec, "warningCount"))
}

/// Named checks in the order they come, one line per scenario printed as it is checked.
struct Report {
    checks: Map<String, Value>,
}

impl Report {
    fn check(&mut self, name: String, ok: bool) {
        self.checks.insert(name, json!(ok));
    }

    /// Prints the checks and writes them with `report` as `out` into each run; the exit code.
    fn finish(self, report: Value, out: &str, runs: &[PathBuf]) -> u8 {
        let failed: Vec<&String> = self.checks.iter().filter(|(_, ok)| !truthy(ok)).map(|(name, _)| name).collect();
        let ok = failed.is_empty();
        for run in runs {
            write_json(&run.join(out), &json!({"ok": ok, "checks": self.checks, "failed": failed, "report": report}));
        }
        println!("{}", indented(&json!(self.checks)));
        println!("{}", if ok { "all passed".into() } else { format!("FAILED: {}", json!(failed)) });
        u8::from(!ok)
    }
}

/// `keys` of a record, null for one it has not.
fn some(rec: &Value, keys: &[&str]) -> Value {
    keys.iter().map(|k| (k.to_string(), rec[k].clone())).collect::<Map<_, _>>().into()
}

// ---------------------------------------------------------------- anim-to-daz-g9

/// One Daz run's checks of the animated packages.
struct Animated {
    r: Report,
    run: PathBuf,
}

/// One scenario of a file: its name in the checks, what Blender wrote of it, Daz's record of its load and the figure's
/// pose in that.
struct Scenario<'a> {
    base: &'a str,
    label: &'a str,
    sc: &'a Value,
    rec: &'a Value,
    pose: &'a Value,
    file: &'a File,
    folder: &'a Path,
}

impl Scenario<'_> {
    fn rows(&self, suffix: &str, shift: i64) -> Vec<Row> {
        rows_for(self.file, self.label, self.folder, &format!("{}{suffix}", self.label), shift)
    }
}

impl Animated {
    /// Nothing in the package moves: Daz's timeline stays.
    fn fixed(&mut self, s: &Scenario) -> Value {
        let daz = read(s.folder.join(format!("{}.json", s.label)));
        let rows: Vec<Row> =
            s.file.frames(s.label).into_iter().map(|e| Row::of(s.file, e, frame_of(e), &daz)).collect();
        self.r.check(format!("{}_static_matches", s.base), rows.len() == 1 && rows[0].passes());
        self.r.check(format!("{}_static_keeps_timeline", s.base), clean(s.rec) && s.rec["timeline"].is_null()
            && s.rec["before"] == s.rec["after"] && !s.pose.is_null() && s.pose["frames"].is_null()
            && s.pose["sliders"] == s.sc["sliders"]);
        let shown = ["frame", "geo", "value", "own", "missing", "bone_where", "value_where", "own_where"];
        json!({"rows": rows.iter().map(|r| some(&r.seen, &shown)).collect::<Vec<_>>()})
    }

    fn moving(&mut self, s: &Scenario, first: bool) -> Value {
        let (rows, tl, name) = (s.rows("", 0), at(s.sc, "timeline"), format!("{}_{}", s.base, s.label));
        self.r.check(format!("{name}_frames_match"), match_all(&rows));
        self.r.check(format!("{name}_load_clean"), clean(s.rec) && !s.pose.is_null()
            && s.pose["frames"] == tl["frame_count"] && s.pose["sliders"] == s.sc["sliders"] && !truthy(&s.pose["blocked"]));
        self.r.check(format!("{name}_timeline"), timeline_ok(s.rec, tl) && loader_timeline_ok(&s.rec["timeline"], tl));
        self.r.check(format!("{name}_keys"), keys_ok(s.rec, s.pose));
        self.r.check(format!("{name}_locked_channels_set"), s.pose["unlocked"].as_f64().is_some_and(|n| n > 0.0));
        let mut item = json!({"summary": summary(&rows), "rows": not_passing(&rows, 5)});
        if s.label != "native" {
            return item;
        }
        let off = s.rows("", 1);
        self.r.check(format!("{}_negative_one_frame_off", s.base), far_off(&off, MIN_FRAMES - 1));
        item["one_frame_off"] = summary(&off);
        if first {
            // plan item 17.2: the preset keyed as a double click keys it shows Blender's frames
            let direct = s.rows("-naive", 0);
            self.r.check("direct_preset_frames".into(), match_all(&direct));
            item["direct_preset"] = summary(&direct);
            let old = s.rows("-naive-shown", 0);
            self.r.check("negative_shown_values_preset".into(),
                far_off(&old, MIN_FRAMES) && s.rec["naiveShown"]["shown"].as_f64().is_some_and(|n| n > 0.0));
            item["shown_values_preset"] = summary(&old);
        }
        item
    }

    /// The head turned past Daz's limits: held by them from the frame its preset value passes them.
    fn limits(&mut self, s: &Scenario) -> Value {
        let (rows, lim) = (s.rows("", 0), &s.rec["headLimits"]);
        let values = head_values(&read(text(at(s.sc, "manifest"))), num(&at(s.sc, "timeline")["fps"]));
        let over: Vec<i64> = values.iter().filter(|(_, v)| truthy(lim) && (**v > num(at(lim, "max")) + LOADER_TOL
            || **v < num(at(lim, "min")) - LOADER_TOL)).map(|(f, _)| *f).collect();
        let expected = over.first().copied();
        let blocked = items(&s.pose["blocked"]);
        let before: Vec<&Row> = rows.iter().filter(|r| expected.is_some_and(|e| r.frame < e)).collect();
        self.r.check(format!("{}_limits_listed", s.base), truthy(&lim["clamped"]) && expected.is_some()
            && matches!(blocked, [b] if text(&b["channel"]).ends_with(HEAD_Y) && b["frame"].as_i64() == expected
                && truthy(&b["limited"]) && b["frames"] == over.len()) && num(at(s.rec, "warningCount")) == 1.0);
        self.r.check(format!("{}_limits_frames_before_match", s.base),
            before.len() >= 3 && before.iter().all(|r| r.passes()));
        self.r.check(format!("{}_limits_last_frame_differs", s.base), rows.last().is_some_and(|r| r.geo > NEGATIVE));
        self.r.check(format!("{}_limits_timeline", s.base),
            timeline_ok(s.rec, at(s.sc, "timeline")) && keys_ok(s.rec, s.pose));
        let values: Map<String, Value> = values.iter().map(|(f, v)| (f.to_string(), json!(v))).collect();
        json!({"expected_frame": expected, "head_limits": lim, "head_values": values, "blocked": blocked,
            "summary": summary(&rows), "rows": not_passing(&rows, 3)})
    }

    /// A request loaded from a mailbox (`rec`, its frames in `folder`): the scenario the file's `mailbox` names.
    fn mailbox(&mut self, name: &str, rec: &Value, file: &File, folder: &Path, prefix: &str) -> Value {
        let wanted = &at(&file.data, "mailbox")["scenario"];
        let native = file.scenarios().iter().find(|sc| sc["label"] == *wanted).expect("the mailbox's scenario");
        let (tl, reply) = (at(native, "timeline"), &rec["reply"]);
        let rows = rows_for(file, text(at(native, "label")), folder, prefix, 0);
        let message = mailbox::reply_text(reply);
        self.r.check(format!("{name}_reply"), truthy(&reply["ok"]) && !truthy(&reply["warnings"])
            && message.contains(&format!("{} frames", tl["frame_count"])) && rec["stillPending"] == 0);
        self.r.check(format!("{name}_timeline_and_keys"), timeline_ok(rec, tl) && keys_ok(rec, &Value::Null));
        self.r.check(format!("{name}_frames_match"), match_all(&rows));
        let summary = summary(&rows);
        println!("{name}: {summary} reply: {}", if message.is_empty() { "none" } else { &message });
        json!({"reply": if reply.is_null() { json!({}) } else { reply.clone() }, "summary": summary, "keys": rec["keys"],
            "rows": not_passing(&rows, 5)})
    }

    fn file(&mut self, base: &str, file: &File, loads: &Value, first: bool) -> Value {
        let folder = self.run.join(format!("ds-{base}"));
        self.r.check(format!("{base}_blender_checks"), all_hold(at(&file.data, "checks")));
        let mut report = Map::new();
        for sc in file.scenarios() {
            let label = text(at(sc, "label"));
            let rec = &loads[format!("{base}/{label}")];
            if rec.is_null() {
                self.r.check(format!("{base}_{label}_loaded"), false);
                continue;
            }
            let pose = items(at(rec, "poses")).first().unwrap_or(&Value::Null);
            let s = Scenario { base, label, sc, rec, pose, file, folder: &folder };
            let seen = match text(at(sc, "expect")) {
                "static" => self.fixed(&s),
                "pass" => self.moving(&s, first),
                "limits" => self.limits(&s),
                _ => json!({}),
            };
            let short = |r: &Value| some(r, &["geo", "value", "own"]);
            let said = seen.get("summary").cloned()
                .unwrap_or_else(|| items(&seen["rows"]).iter().map(short).collect::<Vec<_>>().into());
            println!("{base} {label:11} {said}");
            let mut item = json!({"load": some(rec, &["ok", "timeline", "warningCount", "warnings", "ms", "before", "after",
                "keys", "headLimits"]), "pose": pose});
            item.as_object_mut().expect("a record").extend(seen.as_object().cloned().unwrap_or_default());
            report.insert(label.into(), item);
        }
        report.into()
    }
}

/// The head's Y rotation by frame in a package's pose preset.
fn head_values(manifest: &Value, fps: f64) -> BTreeMap<i64, f64> {
    let pose = items(at(manifest, "assets")).iter().find(|a| a["type"] == "pose").expect("a pose asset");
    let path = text(at(pose, "path"));
    let duf = dson::read_dson(path).unwrap_or_else(|e| panic!("{path}: {e}"));
    let animations = duf.get("scene").and_then(|s| s.get("animations")).and_then(|a| a.as_list()).expect("animations");
    let head = animations.iter().find(|a| a.get("url").and_then(|u| u.as_str()).is_some_and(|u| u.ends_with(HEAD_Y)));
    let keys = head.and_then(|a| a.get("keys")).and_then(|k| k.as_list()).expect("the head's keys");
    keys.iter().map(|key| {
        let key = key.as_list().expect("a key");
        let number = |i: usize| key[i].num().expect("a number").f();
        ((number(0) * fps).round_ties_even() as i64, number(1))
    }).collect()
}

pub fn animated(args: Vec<String>) -> u8 {
    let (run, plugin_run) = match args.as_slice() {
        [run] if !run.starts_with("--") => (PathBuf::from(run), None),
        [run, plugin] if !run.starts_with("--") => (PathBuf::from(run), Some(PathBuf::from(plugin))),
        _ => return usage(),
    };
    let (job, result) = (read(run.join("job.json")), read(run.join("result.json")));
    let loads = at(&result, "loads");
    let mut a = Animated { r: Report { checks: Map::new() }, run: run.clone() };
    a.r.check("daz_run_without_errors".into(), truthy(at(&result, "ok")) && !truthy(at(&result, "errors")));
    let mut report = json!({"errors": result["errors"], "info": result["info"], "files": {}});
    let mut first = None;
    for path in items(at(&job, "combos")).iter().map(text) {
        let (base, file) = (file_stem(path), File::open(path));
        report["files"][base] = a.file(base, &file, loads, first.is_none());
        first.get_or_insert(file);
    }
    // a preset without the figure node (Blender's armature object did not move) leaves the figure's keys alone; at least
    // one such load came after one that keyed the figure, so the check is not empty
    let still: Vec<&Value> =
        loads.as_object().into_iter().flat_map(Map::values).filter(|rec| rec["movesFigure"] == false).collect();
    let had_keys = still.iter().filter(|r| truthy(at(r, "figureHadKeys"))).count();
    a.r.check("figure_keys_left_alone".into(), had_keys > 0
        && still.iter().all(|r| truthy(at(r, "figureKept")) && truthy(at(r, "figureAtRest"))));
    report["figure_left_alone"] = json!({"loads": still.len(), "had_keys": had_keys});
    match (&loads["mailbox"], &first) {
        (Value::Object(_), Some(file)) => report["mailbox_without_plugin"] =
            a.mailbox("mailbox_without_plugin", &loads["mailbox"], file, &run.join("ds-mailbox"), "mailbox"),
        _ => a.r.check("mailbox_without_plugin_loaded".into(), false),
    }
    if let Some(folder) = plugin_run {
        let (job, result) = (read(folder.join("job.json")), read(folder.join("result.json")));
        let rec = &at(&result, "loads")["plugin"];
        a.r.check("plugin_run_without_errors".into(),
            truthy(at(&result, "ok")) && !truthy(at(&result, "errors")) && !rec.is_null());
        if !rec.is_null() {
            let file = File::open(text(&at(&job, "combos")[0]));
            report["mailbox_with_plugin"] =
                a.mailbox("mailbox_with_plugin", rec, &file, &folder.join("ds-plugin"), "plugin");
        }
        report["plugin_errors"] = result["errors"].clone();
    }
    a.r.finish(report, "anim-check.json", &[run])
}

// ---------------------------------------------------------------- retarget-to-daz

pub fn retargeted(args: Vec<String>) -> u8 {
    if args.is_empty() || args.iter().any(|a| a.starts_with("--")) {
        return usage();
    }
    let runs: Vec<PathBuf> = args.into_iter().map(PathBuf::from).collect();
    let (mut r, mut report) = (Report { checks: Map::new() }, Map::new());
    for run in &runs {
        let seen = check_retargeted(run, &mut r);
        report.insert(file_name(&run.to_string_lossy()).into(), seen);
    }
    r.finish(report.into(), "retarget-check.json", &runs)
}

fn check_retargeted(run: &Path, r: &mut Report) -> Value {
    let (job, result) = (read(run.join("job.json")), read(run.join("result.json")));
    r.check(format!("{}_daz_run_without_errors", file_name(&run.to_string_lossy())),
        truthy(at(&result, "ok")) && !truthy(at(&result, "errors")));
    let mut files = Map::new();
    for path in items(at(&job, "combos")).iter().map(text) {
        let (base, file) = (file_stem(path), File::open(path));
        let folder = run.join(format!("ds-{base}"));
        r.check(format!("{base}_blender_checks"), all_hold(at(&file.data, "checks")));
        let mut report = Map::new();
        for sc in file.scenarios() {
            let (label, tl) = (text(at(sc, "label")), at(sc, "timeline"));
            let name = format!("{base}_{label}");
            let rec = &at(&result, "loads")[format!("{base}/{label}")];
            if rec.is_null() {
                r.check(format!("{name}_loaded"), false);
                continue;
            }
            let pose = items(at(rec, "poses")).first().unwrap_or(&Value::Null);
            let rows = rows_for(&file, label, &folder, label, 0);
            r.check(format!("{name}_frames_match"), match_all(&rows));
            r.check(format!("{name}_load_clean"), clean(rec) && !pose.is_null() && pose["frames"] == tl["frame_count"]
                && !truthy(&pose["blocked"]));
            r.check(format!("{name}_timeline"), timeline_ok(rec, tl) && loader_timeline_ok(&rec["timeline"], tl));
            r.check(format!("{name}_keys"), keys_ok(rec, pose));
            let mut item = json!({"summary": summary(&rows), "rows": not_passing(&rows, 5),
                "load": some(rec, &["ok", "timeline", "warningCount", "warnings", "ms", "keys"]), "pose": pose});
            if label.ends_with("-mixamo") {
                let off = rows_for(&file, label, &folder, label, 1);
                r.check(format!("{name}_negative_one_frame_off"), far_off(&off, MIN_FRAMES - 1));
                item["one_frame_off"] = summary(&off);
            }
            println!("{base} {label:12} {}", item["summary"]);
            report.insert(label.into(), item);
        }
        files.insert(base.into(), report.into());
    }
    json!({"errors": result["errors"], "info": result["info"], "files": files})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(frame: i64, geo: f64) -> Row {
        Row { frame, geo, value: 0.0, own: 0.0, missing: false, seen: json!({"frame": frame, "geo_where": "hip"}) }
    }

    #[test]
    fn a_timeline_is_the_packages_in_ticks() {
        // 24 fps: 200 ticks a frame; frames 1 to 13, the third current
        let tl = json!({"fps": 24.0, "start_frame": 1, "frame_count": 13, "current_frame": 3});
        let after = json!({"step": 200, "anim": [200, 2600], "play": [200, 2600], "time": 600});
        assert!(timeline_ok(&json!({"after": after}), &tl));
        for (key, value) in [("step", json!(160)), ("anim", json!([200, 2800])), ("play", json!([0, 2600])), ("time", json!(200))] {
            let mut wrong = after.clone();
            wrong[key] = value;
            assert!(!timeline_ok(&json!({"after": wrong}), &tl), "{key}");
        }
        assert!(loader_timeline_ok(&tl, &tl) && !loader_timeline_ok(&Value::Null, &tl));
        let mut other = tl.clone();
        other["frame_count"] = json!(12);
        assert!(!loader_timeline_ok(&other, &tl));
    }

    #[test]
    fn keys_are_one_a_frame_and_linear() {
        let pose = json!({"changed": 5, "keys": 60, "frames": 12});
        let keys = |more: Value| {
            let mut k = json!({"keyed": 5, "missing": [], "wrongCount": 0, "notLinear": 0});
            k.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
            json!({"keys": k})
        };
        assert!(keys_ok(&keys(json!({})), &pose) && keys_ok(&keys(json!({"keyed": 9})), &Value::Null));
        for wrong in [json!({"keyed": 4}), json!({"keyed": 0}), json!({"missing": ["x"]}), json!({"wrongCount": 1}),
            json!({"notLinear": 1})] {
            assert!(!keys_ok(&keys(wrong.clone()), &pose), "{wrong}");
        }
        assert!(!keys_ok(&keys(json!({})), &json!({"changed": 5, "keys": 59, "frames": 12})));
        assert!(!keys_ok(&json!({}), &Value::Null));
    }

    #[test]
    fn frames_must_be_enough_and_all_pass_or_all_be_off() {
        let near: Vec<Row> = (0..12).map(|f| row(f, 0.0005)).collect();
        let far: Vec<Row> = (0..12).map(|f| row(f, 0.02)).collect();
        assert!(match_all(&near) && !match_all(&near[1..]) && !match_all(&far));
        assert!(far_off(&far, 12) && !far_off(&far, 13) && !far_off(&near, 11));
        let mut one = far.clone();
        one[5].geo = 0.005;
        assert!(!far_off(&one, 12));
        assert_eq!(not_passing(&one, 3).len(), 3);
    }

    #[test]
    fn a_summary_names_the_first_worst_frame() {
        let s = summary(&[row(4, 0.5), row(5, 2.0), row(6, 2.0), row(7, 0.0001)]);
        assert_eq!((&s["worst_frame"], &s["worst_geo_cm"], &s["min_geo_cm"]), (&json!(5), &json!(2.0), &json!(0.0001)));
        assert_eq!((&s["frames"], &s["passed"], &s["worst_where"]), (&json!(4), &json!(1), &json!("hip")));
        assert_eq!(summary(&[])["worst_frame"], Value::Null);
    }
}
