// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `accept daz-check undo-timeline <run>`: checks a tests/daz/undo_timeline.dsa run: one undo after loading an animated
//! package gives back the frame rate, animation range, play range and current time from before; redo gives the loaded
//! timeline again; Load from Blender is one undo step; with the loader from before the fix (the "old" case, if run) the
//! undone play range is wrong. (was tests/daz/check_undo_timeline.py)

use super::{Steps, num, read, run_folder};
use crate::live::{at, py_eq, truthy};
use serde_json::{Value, json};

const KEYS: [&str; 4] = ["step", "anim", "play", "time"];

/// The part of a state that is its timeline.
fn timeline(state: &Value) -> Value {
    KEYS.iter().map(|k| (k.to_string(), at(state, k).clone())).collect::<serde_json::Map<_, _>>().into()
}

fn same(a: &Value, b: &Value) -> bool {
    py_eq(&timeline(a), &timeline(b))
}

/// What a loaded package's timeline is in Daz, in ticks (4800 a second).
fn loaded_timeline(package: &Value) -> Value {
    let of = |key: &str| num(at(package, key));
    let step = (4800.0 / of("fps")).round_ties_even();
    let (first, last) = (of("start_frame") * step, (of("start_frame") + of("frame_count") - 1.0) * step);
    json!({"step": step, "anim": [first, last], "play": [first, last], "time": of("current_frame") * step})
}

fn check(result: &Value) -> Steps {
    let mut c = Steps::default();
    c.check("script ran without errors", truthy(&result["ok"]) && !truthy(&result["errors"]), result["errors"].clone());
    let (cases, base) = (&result["cases"], at(result, "base"));
    let undone = |s: &Value, want: &Value| truthy(at(s, "done")) && same(s, want);
    let hold = &cases["hold"];
    if truthy(hold) {
        let state = |key: &str| at(hold, key);
        let want = loaded_timeline(at(state("load"), "timeline"));
        c.check("hold: started from the base timeline", same(state("before"), base), timeline(state("before")));
        c.check("hold: loaded the package's timeline", truthy(at(state("load"), "ok")) && same(state("loaded"), &want),
            json!([timeline(state("loaded")), want]));
        let undo_items = at(state("loaded"), "undoItems");
        c.check("hold: the load is one undo step", num(undo_items) == 1.0, undo_items.clone());
        c.check("hold: undo gives the timeline back", undone(state("undo"), base), timeline(state("undo")));
        c.check("hold: redo loads it again", undone(state("redo"), &want), timeline(state("redo")));
        c.check("hold: undo again gives it back", undone(state("undo2"), base), timeline(state("undo2")));
    } else {
        c.check("hold case recorded", false, Value::Null);
    }
    let ui = &cases["ui"];
    if truthy(ui) {
        let (loaded, undo) = (at(ui, "loaded"), at(ui, "undo"));
        c.check("ui: Load from Blender loaded the package's timeline", !same(loaded, base), timeline(loaded));
        c.check("ui: one undo step", num(at(loaded, "undoItems")) == 1.0, at(loaded, "undoItems").clone());
        c.check("ui: undo gives the timeline back", undone(undo, base), timeline(undo));
    } else {
        c.check("ui case recorded", false, Value::Null);
    }
    let old = &cases["old"];
    if !old.is_null() {
        let undo = at(old, "undo");
        c.check("negative control: the old loader's undo does not give the timeline back",
            truthy(at(undo, "done")) && !same(undo, base), timeline(undo));
    }
    c
}

pub fn main(args: Vec<String>) -> u8 {
    match run_folder(args) {
        Ok(run) => check(&read(run.join("result.json"))).finish("all passed", "failed"),
        Err(code) => code,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_good_run_passes_and_each_fault_fails() {
        // 24 frames per second: 200 ticks a frame; frames 10 to 19, at frame 12
        let base = json!({"step": 160, "anim": [0, 4800], "play": [160, 1600], "time": 320});
        let loaded = json!({"step": 200, "anim": [2000, 3800], "play": [2000, 3800], "time": 2400});
        assert!(same(&loaded_timeline(&json!({"fps": 24, "start_frame": 10, "frame_count": 10, "current_frame": 12})), &loaded));
        let with = |s: &Value, more: Value| {
            let mut s = s.clone();
            s.as_object_mut().unwrap().extend(more.as_object().unwrap().clone());
            s
        };
        let done = json!({"done": true});
        let good = json!({"ok": true, "errors": {}, "base": base, "cases": {
            "hold": {"load": {"ok": true, "timeline": {"fps": 24, "start_frame": 10, "frame_count": 10, "current_frame": 12}},
                "before": base, "loaded": with(&loaded, json!({"undoItems": 1})), "undo": with(&base, done.clone()),
                "redo": with(&loaded, done.clone()), "undo2": with(&base, done.clone())},
            "ui": {"loaded": with(&loaded, json!({"undoItems": 1})), "undo": with(&base, done.clone())},
            "old": {"undo": with(&loaded, done)}}});
        assert_eq!(check(&good).failed, 0);
        for (pointer, value) in [("/cases/hold/undo/play/1", json!(1601)), ("/cases/hold/redo/time", json!(2401)),
            ("/cases/hold/loaded/undoItems", json!(2)), ("/cases/hold/undo2/done", json!(false)),
            ("/cases/ui/undo/step", json!(200)), ("/cases/ui/loaded/undoItems", json!(3)), ("/cases/hold", Value::Null),
            ("/cases/ui", Value::Null), ("/cases/hold/before/anim", json!([0, 0]))] {
            let mut bad = good.clone();
            *bad.pointer_mut(pointer).unwrap() = value;
            assert_eq!(check(&bad).failed, 1, "{pointer}");
        }
        let mut bad = good.clone();
        bad["cases"]["old"]["undo"] = with(&base, json!({"done": true}));
        assert_eq!(check(&bad).failed, 1, "an old loader that undoes right proves nothing");
    }
}
