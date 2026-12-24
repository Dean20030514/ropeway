// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check undo-clothing <run> [--baseline <run before a change>]`: checks a tests/daz/undo_clothing.dsa run:
//! undoing a load that fitted clothing leaves no unfitted prop behind, puts the figure's pose and everything else the
//! enclosing hold recorded back, and leaves the fitted clothing (it is not undoable: format/SPEC.md "Clothing"); Load
//! from Blender is one undo step; the fit is the loader's usual one. With --baseline the fit in the hold case must equal
//! that run's (same scene history). (was tests/daz/check_undo_clothing.py)

use super::{Steps, items, num, read, refuse, run_folder};
use crate::live::{at, py_eq, truthy};
use crate::util::take_value;
use serde_json::{Value, json};
use std::collections::BTreeSet;
use std::path::Path;

const NAME: &str = "DbbUndoSkirt";
const FIGURE: &str = "Genesis9";
/// Degrees, cm.
const TOLERANCE: f64 = 1e-4;
/// cm: the loader's fit against the reference transfer in another scene (0.0025 measured).
const FIT_SPREAD: f64 = 0.01;

/// The nodes a state has that the one before had not.
struct Added<'a> {
    fitted: Vec<&'a Value>,
    others: Vec<&'a Value>,
    /// Bones that belong to no fitted item.
    strays: Vec<&'a Value>,
    /// The fitted item's bones.
    bones: usize,
}

fn added<'a>(base: &Value, now: &'a Value) -> Added<'a> {
    let had: BTreeSet<String> = items(at(base, "nodes")).iter().map(|n| at(n, "id").to_string()).collect();
    let new = items(at(now, "nodes")).iter().filter(|n| !had.contains(&at(n, "id").to_string()));
    let (bones, nodes): (Vec<&Value>, Vec<&Value>) = new.partition(|n| truthy(at(n, "bone")));
    let (fitted, others): (Vec<&Value>, Vec<&Value>) = nodes.into_iter()
        .partition(|n| at(n, "name") == NAME && at(n, "cls") == "DzFigure" && at(n, "follows") == FIGURE);
    let (own, strays): (Vec<&Value>, Vec<&Value>) =
        bones.into_iter().partition(|n| !fitted.is_empty() && at(n, "skeleton") == NAME);
    Added { fitted, others, strays, bones: own.len() }
}

impl Added<'_> {
    /// One fitted item with `bones` bones, and no stray ones.
    fn one_fitted(&self, bones: usize) -> bool {
        self.fitted.len() == 1 && self.strays.is_empty() && self.bones == bones
    }

    fn detail(&self) -> Value {
        json!({"fitted": self.fitted.len(), "strays": self.strays.len(),
            "sample": self.strays.iter().take(3).collect::<Vec<_>>(), "bones": self.bones, "others": self.others})
    }
}

/// The largest difference of the figure's channels; a channel only one side has is far off.
fn channel_diff(a: &Value, b: &Value) -> f64 {
    let (a, b) = (at(a, "channels").as_object().expect("channels"), at(b, "channels").as_object().expect("channels"));
    let of = |m: &serde_json::Map<String, Value>, k: &str, none: f64| m.get(k).map_or(none, num);
    a.keys().chain(b.keys()).map(|k| (of(a, k, 1e9) - of(b, k, -1e9)).abs()).fold(0.0, f64::max)
}

fn marker_diff(a: &Value, b: &Value) -> f64 {
    (num(at(a, "marker")) - num(at(b, "marker"))).abs()
}

/// `loaded` is one undo step called `caption` after `before`.
fn one_step(c: &mut Steps, label: &str, caption: &str, before: &Value, loaded: &Value) {
    let undo_items = |s: &Value| num(at(s, "undoItems"));
    c.check(label, at(loaded, "undoCaption") == caption && undo_items(loaded) == undo_items(before) + 1.0,
        json!([loaded["undoCaption"], loaded["undoItems"], before["undoItems"]]));
}

/// One hold around a recorded change and the load (DazBlenderMCP's way).
fn check_hold(c: &mut Steps, hold: &Value) {
    let (before, loaded, result) = (at(hold, "before"), at(hold, "loaded"), at(hold, "load"));
    let clothing = items(at(result, "clothing"));
    c.check("hold: the package loaded (pose and clothing)",
        truthy(at(result, "ok")) && py_eq(at(result, "poses"), &json!(1)) && clothing.len() == 1, result.clone());
    // no clothing: no count of bones fits
    let bones = clothing.first().map_or(usize::MAX, |i| num(at(i, "bones")) as usize);
    let now = added(before, loaded);
    c.check("hold: after the load the fitted item follows Genesis 9, no prop left",
        now.one_fitted(bones) && now.others.is_empty(), now.detail());
    c.check("hold: the pose preset was applied", channel_diff(before, loaded) > 1.0, Value::Null);
    one_step(c, "hold: the load is one undo step", "DazBlenderBridge Test Load", before, loaded);
    for key in ["undo", "undo2"] {
        let s = at(hold, key);
        let now = added(before, s);
        c.check(&format!("hold {key}: no unfitted prop or other node comes back"), now.others.is_empty(),
            json!(now.others));
        c.check(&format!("hold {key}: the change recorded before the load is undone (marker X {})", at(before, "marker")),
            marker_diff(s, before) < TOLERANCE, at(s, "marker").clone());
        let d = channel_diff(before, s);
        c.check(&format!("hold {key}: the figure's pose is back as before the load"), d < TOLERANCE,
            json!(format!("max {d:.4} degrees")));
        c.check(&format!("hold {key}: the fitted clothing stays (not undoable), with its own bones and no stray bones"),
            now.one_fitted(bones), now.detail());
    }
    let s = at(hold, "redo");
    let (now, d) = (added(before, s), channel_diff(loaded, s));
    c.check("hold redo: the change, the pose and the clothing are as after the load",
        marker_diff(s, loaded) < TOLERANCE && d < TOLERANCE && now.fitted.len() == 1 && now.others.is_empty()
            && now.strays.is_empty(),
        json!({"marker": s["marker"], "pose": d, "nodes": now.detail()}));
}

fn check_ui(c: &mut Steps, ui: &Value) {
    let (before, loaded, s) = (at(ui, "before"), at(ui, "loaded"), at(ui, "undo"));
    one_step(c, "Load from Blender: the load is one undo step named Load from Blender", "Load from Blender", before,
        loaded);
    let (now, d) = (added(before, s), channel_diff(before, s));
    c.check("Load from Blender undo: the pose is back, the fitted clothing stays, nothing else is left",
        d < TOLERANCE && now.fitted.len() == 1 && now.others.is_empty() && now.strays.is_empty(),
        json!({"pose": d, "nodes": now.detail()}));
}

/// How far the hold case's clothing is from where it was modelled, None when none was loaded.
fn fit_error(result: &Value) -> Option<f64> {
    items(at(&result["cases"]["hold"]["load"], "clothing")).first().map(|i| num(at(i, "fit_error")))
}

fn check(result: &Value, baseline: Option<&Value>) -> Steps {
    let mut c = Steps::default();
    c.check("the Daz script ran without errors", truthy(&result["ok"]) && !truthy(&result["errors"]),
        result["errors"].clone());
    let cases = &result["cases"];
    let (hold, ui, reference) = (&cases["hold"], &cases["ui"], &cases["reference"]);
    if ![hold, ui, reference].iter().all(|case| truthy(case)) {
        let recorded: Vec<&String> = cases.as_object().into_iter().flat_map(|m| m.keys()).collect();
        c.check("every case recorded", false, json!(recorded));
        return c;
    }
    check_hold(&mut c, hold);
    check_ui(&mut c, ui);
    // recorded only
    let alone = &cases["clothonly"];
    if truthy(alone) {
        println!("info clothing alone through Load from Blender: undo stack {} -> {} items, caption {}",
            at(&alone["before"], "undoItems"), at(&alone["loaded"], "undoItems"), at(&alone["loaded"], "undoCaption"));
    }
    let nest = &cases["nesting"];
    if truthy(nest) {
        println!("info UndoStack.lock() twice, unlock() once: {} undo item(s) after a change, {} after the second unlock \
                  (counted when 0 then 1)", at(nest, "itemsAfterLockLockUnlock"), at(nest, "itemsAfterSecondUnlock"));
    }
    // the fit is the loader's usual one
    let (fit, want) = (fit_error(result), num(at(reference, "fit_error")));
    let shown = json!(fit);
    c.check(&format!("the loader's fit ({shown} cm from where modelled) is within {FIT_SPREAD} cm of the reference \
                      transfer's"), fit.is_some_and(|f| (f - want).abs() < FIT_SPREAD), json!(format!("reference {want}")));
    if let Some(baseline) = baseline {
        let base = fit_error(baseline).expect("the baseline run's clothing");
        c.check(&format!("the loader's fit equals the baseline run's ({base} cm)"),
            fit.is_some_and(|f| (f - base).abs() < TOLERANCE), shown);
    }
    c
}

pub fn main(mut args: Vec<String>) -> u8 {
    let baseline = match take_value(&mut args, "--baseline") {
        Ok(run) => run,
        Err(e) => return refuse(&e),
    };
    let run = match run_folder(args) {
        Ok(run) => run,
        Err(code) => return code,
    };
    let result = |run: &Path| read(run.join("result.json"));
    check(&result(&run), baseline.map(|b| result(Path::new(&b))).as_ref()).finish("all checks passed", "check(s) failed")
}

#[cfg(test)]
mod tests {
    use super::*;

    fn node(id: i64, name: &str, cls: &str, bone: bool) -> Value {
        json!({"id": id, "name": name, "cls": cls, "bone": bone, "follows": if bone { Value::Null } else { json!(FIGURE) },
            "skeleton": if bone { json!(NAME) } else { Value::Null }})
    }

    fn state(nodes: Vec<Value>, turn: f64, marker: f64, items: i64, caption: &str) -> Value {
        json!({"nodes": nodes, "channels": {"hip/x": turn}, "marker": marker, "undoItems": items, "undoCaption": caption})
    }

    fn good() -> Value {
        let before = || vec![node(1, "Genesis9", "DzFigure", false)];
        let after = || {
            let mut nodes = before();
            nodes.extend([node(2, NAME, "DzFigure", false), node(3, "hip", "DzBone", true)]);
            nodes
        };
        json!({"ok": true, "errors": {}, "cases": {
            "hold": {"load": {"ok": true, "poses": 1, "clothing": [{"bones": 1, "fit_error": 0.02}]},
                "before": state(before(), 0.0, 5.0, 3, ""), "loaded": state(after(), 30.0, 9.0, 4, "DazBlenderBridge Test Load"),
                "undo": state(after(), 0.0, 5.0, 3, ""), "redo": state(after(), 30.0, 9.0, 4, ""),
                "undo2": state(after(), 0.0, 5.0, 3, "")},
            "ui": {"before": state(before(), 0.0, 5.0, 0, ""), "loaded": state(after(), 30.0, 5.0, 1, "Load from Blender"),
                "undo": state(after(), 0.0, 5.0, 0, "")},
            "reference": {"fit_error": 0.0225}}})
    }

    #[test]
    fn a_good_run_passes_and_each_fault_fails() {
        assert_eq!(check(&good(), Some(&good())).failed, 0);
        let prop = node(9, NAME, "DzNode", false);
        let mut stray = node(9, "hip", "DzBone", true);
        stray["skeleton"] = json!("Other");
        for (pointer, value) in [("/cases/hold/undo/marker", json!(5.01)), ("/cases/hold/undo2/channels/hip~1x", json!(0.1)),
            ("/cases/hold/redo/channels", json!({})), ("/cases/hold/loaded/undoItems", json!(5)),
            ("/cases/ui/loaded/undoCaption", json!("Other")), ("/cases/hold/load/clothing/0/bones", json!(2)),
            ("/cases/reference/fit_error", json!(0.5)), ("/cases/hold/undo/nodes/1", prop), ("/cases/ui/undo/nodes/2", stray),
            ("/cases/ui", Value::Null), ("/ok", json!(false))] {
            let mut bad = good();
            *bad.pointer_mut(pointer).unwrap() = value;
            assert!(check(&bad, None).failed > 0, "{pointer}");
        }
        let mut other = good();
        other["cases"]["hold"]["load"]["clothing"][0]["fit_error"] = json!(0.021);
        assert_eq!(check(&good(), Some(&other)).failed, 1);
    }
}
