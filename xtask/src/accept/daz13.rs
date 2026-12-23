// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept daz 13`: plan item 13's acceptance, Daz side, in an isolated Daz Studio instance (heavy: one
//! Daz run with Genesis 9). Ported from tests/daz/accept_item13.py and check_item13.py (plan item 37).
//!
//! Needs the built plugin installed: it refuses to run against another copy. The run goes through daz-run (instance
//! McItem13, removed afterwards) with tests/daz/item4a_scene.dsa (ops keys, state and undo) and the check
//! `accept daz-check 13`. The check loads Genesis 9 from the user's content library (read only) and animates it with
//! set_keyframes: the timeline at 24 fps over frames 0 to 12, linear keys on the figure's XTranslate, a forearm's
//! YRotate (one value past its limit) and a face control (one key at frame 6 only). It compares what the tool says
//! with the keys Daz Studio reads itself, then: get_node_details shows the keys, set_properties at frame 12 keys that
//! frame, remove deletes keys (all of them once: what Daz Studio leaves is recorded), one undo takes each call back,
//! the first call's undo restores the timeline and every key, and a call with one bad item changes nothing.
//! Afterwards, as for item 11. Writes work/daz-runs/item13-<time>.json; exit 0 = everything passed, 3 = a Daz is open.
//! Rules: protocol/SPEC.md D17 with D3, D6, D8.

use super::daz::{Called, DazCheck, Step, Stop, run_steps};
use super::daz11::drive_plain;
use super::daz4a::{FIGURE, ours, start};
use crate::live::{at, clip, get, is_error, py_eq, py_str, round, text_of, truthy};
use serde_json::{Map, Value, json};

const FPS: i64 = 24;
const STEP: i64 = 4800 / FPS; // ticks a frame at 24 fps
const LAST: i64 = 12; // the animation range is frames 0 to LAST
const MORPH_WORDS: [&str; 3] = ["smile", "mouth", "brow"]; // get_node_details filters to find a morph of Genesis 9

pub fn main(args: Vec<String>) -> u8 {
    drive_plain(&args, "13", "item 13 acceptance, Daz side")
}

fn close(a: &Value, b: &Value) -> bool {
    matches!((a, b), (Value::Number(x), Value::Number(y))
        if (x.as_f64().unwrap_or(f64::NAN) - y.as_f64().unwrap_or(f64::NAN)).abs() < 1e-3)
}

/// [[ticks, value], ...] of the keys Daz Studio reads.
fn frames_of(prop: &Value) -> Value {
    Value::Array(get(prop, "keys").as_array().into_iter().flatten().map(|k| json!([k[0], k[1]])).collect())
}

fn keys(prop: &Value) -> Value {
    at(prop, "keys").clone()
}

/// The ticks of a property's keys.
fn ticks(prop: &Value) -> Value {
    Value::Array(at(prop, "keys").as_array().into_iter().flatten().map(|k| k[0].clone()).collect())
}

/// The properties read, by short name: (name, node id, property).
#[derive(Default)]
struct S13 {
    props: Vec<(&'static str, Value, String)>,
    start_keys: Value,
    after_first: Value,
}

impl S13 {
    fn has(&self, name: &str) -> bool {
        self.props.iter().any(|(n, _, _)| *n == name)
    }

    fn property(&self, name: &str) -> &str {
        self.props.iter().find(|(n, _, _)| *n == name).map_or("", |(_, _, p)| p.as_str())
    }
}

/// The timeline in ticks, the undo caption and each property's keys, as Daz Studio reads them.
fn read(c: &mut DazCheck, s: &S13) -> Result<Value, Stop> {
    let props: Vec<Value> = s.props.iter().map(|(_, id, p)| json!({"id": id, "property": p})).collect();
    let mut got = c.daz("keys", json!({"props": props}))?;
    let list = at(&got, "props").as_array().cloned().unwrap_or_default();
    let by: Map<String, Value> = s.props.iter().zip(list).map(|((n, _, _), v)| (n.to_string(), v)).collect();
    got["by"] = Value::Object(by);
    Ok(got)
}

fn by<'a>(got: &'a Value, name: &str) -> &'a Value {
    at(at(got, "by"), name)
}

/// The tool's row for one of the properties read.
fn row(result: &Called, s: &S13, name: &str) -> Value {
    let property = s.property(name);
    get(&result.d(), "keys")
        .as_array()
        .into_iter()
        .flatten()
        .find(|r| get(r, "property") == property)
        .cloned()
        .unwrap_or_else(|| json!({}))
}

pub fn check_main(args: Vec<String>) -> u8 {
    run_steps(&args, "13", |c| {
        start(c)?;
        let mut s = S13::default();
        prepare(c, &mut s)?;
        animate(c, &mut s)?;
        details(c);
        current_frame(c, &s)?;
        remove(c, &s)?;
        undo_first(c, &s)?;
        bad(c, &s)
    })
}

fn num_or(p: &Value, key: &str, default: f64) -> f64 {
    p.get(key).map_or(default, |v| v.as_f64().unwrap_or(f64::NAN))
}

fn prepare(c: &mut DazCheck, s: &mut S13) -> Step {
    let r = c.called("load_content", json!({"path": FIGURE}), 120.0).r;
    let r = c.follow(r);
    c.must("load_content: Genesis 9 (rule D7)", !is_error(&r), json!(clip(&text_of(&r), 400)))?;
    let fig = c.called("get_node_details", json!({"node": "Genesis9", "properties": "none"}), 90.0);
    let arm = c.called("get_node_details", json!({"node": "Genesis9/l_forearm", "properties": "none"}), 90.0);
    c.must("the figure and its forearm are found (rule D3)", fig.ok() && arm.ok(),
        json!([clip(&fig.text, 300), clip(&arm.text, 300)]))?;
    let (fid, aid) = (at(&fig.d(), "id").clone(), at(&arm.d(), "id").clone());
    s.props = vec![("x", fid.clone(), "XTranslate".into()), ("y", fid.clone(), "YTranslate".into()),
        ("arm", aid, "YRotate".into())];
    // a figure control with a name of its own (a morph's value property is named "Value" on its modifier, found
    // only by label): Genesis 9's controls alias their morph's value, and keying one keys both (DazBlenderBridge's
    // live-testing.md)
    for word in MORPH_WORDS {
        let d = c.called("get_node_details",
            json!({"node": "Genesis9", "properties": "all", "filter": word, "max_properties": 200}), 90.0);
        // rule S20: float and limits that do not apply go without saying
        let rows: Vec<Value> = get(&d.d(), "properties")
            .as_array()
            .into_iter()
            .flatten()
            .filter(|p| {
                p.get("type").cloned().unwrap_or_else(|| json!("float")) == "float" && !truthy(&get(p, "owner"))
                    && !truthy(&get(p, "locked")) && num_or(p, "min", 0.0) <= 0.0 && num_or(p, "max", 1.0) >= 0.5
            })
            .cloned()
            .collect();
        if let Some(first) = rows.first() {
            c.data.insert("morph".into(), first.clone());
            s.props.push(("morph", fid.clone(), py_str(at(first, "name"))));
            break;
        }
    }
    let morph = c.data.get("morph").cloned().unwrap_or(Value::Null);
    c.check("Genesis 9 has a morph to key", s.has("morph"), morph);
    s.start_keys = read(c, s)?;
    c.data.insert("start".into(), s.start_keys.clone());
    let one_each = at(&s.start_keys, "props")
        .as_array()
        .into_iter()
        .flatten()
        .all(|p| truthy(at(p, "found")) && at(p, "keys").as_array().is_some_and(|k| k.len() == 1));
    c.must("Daz Studio reads every property, none animated yet (one key each)", one_each, s.start_keys.clone())
}

fn animate(c: &mut DazCheck, s: &mut S13) -> Step {
    let mut items = vec![json!({"node": "Genesis9", "property": "XTranslate", "frames": [0, LAST], "values": [0, 50]}),
        json!({"node": "Genesis9/l_forearm", "property": "YRotate", "frames": [0, 6, LAST], "values": [0, 20, -200]})];
    if s.has("morph") {
        items.push(json!({"node": "Genesis9", "property": s.property("morph"), "frames": [6], "values": [0.5]}));
    }
    let args = json!({"timeline": {"fps": FPS, "range": [0, LAST], "frame": LAST}, "keys": items,
        "interpolation": "linear"});
    let d = c.called("set_keyframes", args, 90.0);
    let got = read(c, s)?;
    s.after_first = got.clone();
    c.data.insert("first".into(), json!({"result": d.shown(), "daz": got}));
    let dd = d.d();
    let rows = get(&dd, "keys").as_array().map_or(0, Vec::len);
    c.must("set_keyframes answers with a row per item (rule D17)", d.ok() && rows == items.len(), d.shown())?;
    let t = at(&got, "timeline");
    let range = json!([0, LAST * STEP]);
    c.check("the timeline: 24 fps, frames 0 to 12, play range the same, at frame 12 (rule D17)",
        py_eq(at(t, "step"), &json!(STEP)) && py_eq(at(t, "anim"), &range) && py_eq(&range, at(t, "play"))
            && py_eq(at(t, "time"), &json!(LAST * STEP)),
        t.clone());
    let timeline = get(&dd, "timeline");
    let before = get(&timeline, "before");
    let step = at(at(&s.start_keys, "timeline"), "step").as_f64().unwrap_or(f64::NAN);
    c.check("the result gives the timeline before and after, and a note on the new rate (rule D17)",
        py_eq(&get(&timeline, "after"), &json!({"fps": FPS, "range": [0, LAST], "play_range": [0, LAST], "frame": LAST}))
            && py_eq(&get(&before, "fps"), &json!(round(4800.0 / step, 3)))
            && py_str(&dd.get("note").cloned().unwrap_or_else(|| json!(""))).contains("fall on other frames")
            && dd.get("warning").is_none(),
        timeline.clone());
    c.check("one undo step for it all (rule D6)", at(&got, "undo_caption") == ours("set_keyframes").as_str(),
        at(&got, "undo_caption").clone());
    let (x, xr) = (by(&got, "x"), row(&d, s, "x"));
    let keyed: Vec<Value> =
        get(&xr, "keyed").as_array().into_iter().flatten().map(|k| at(k, "after").clone()).collect();
    c.check("XTranslate: keys at frames 0 and 12 with the values asked, as the result says (rule D17)",
        py_eq(&frames_of(x), &json!([[0, 0], [LAST * STEP, 50]])) && py_eq(&get(&xr, "keys"), &json!(2))
            && py_eq(&get(&xr, "frames"), &json!([0, LAST])) && py_eq(&json!(keyed), &json!([0, 50])),
        json!({"daz": keys(x), "result": xr}));
    let linear = get(&get(x, "interp"), "linear");
    let read_back: Vec<Value> = at(&got, "props")
        .as_array()
        .into_iter()
        .flatten()
        .flat_map(|p| at(p, "keys").as_array().cloned().unwrap_or_default())
        .filter(|k| k[0].as_f64().is_some_and(|t| t > 0.0))
        .map(|k| k[2].clone())
        .collect();
    c.check("the new keys are linear (rule D17; null: this Daz Studio cannot read a key's interpolation)",
        !read_back.is_empty() && (read_back.iter().all(Value::is_null) || read_back.iter().all(|i| py_eq(i, &linear))),
        json!({"read": read_back, "constants": get(x, "interp")}));
    let (a, ar) = (by(&got, "arm"), row(&d, s, "arm"));
    let keyed = get(&ar, "keyed");
    let last = if truthy(&keyed) { keyed.as_array().and_then(|k| k.last()).cloned().unwrap_or_default() }
        else { json!({}) };
    let k = at(a, "keys");
    c.check("l_forearm YRotate: three keys, the one past the limit set to the limit (rules D17, D8)",
        py_eq(&ticks(a), &json!([0, 6 * STEP, LAST * STEP])) && close(&k[1][1], &json!(20))
            && close(&k[2][1], &get(&last, "after")) && py_eq(&get(&last, "requested"), &json!(-200))
            && close(&get(&last, "after"), &get(&ar, "min"))
            && ar.get("min").map_or(-200.0, |v| v.as_f64().unwrap_or(f64::NAN)) > -200.0
            && py_eq(&get(&ar, "keys"), &json!(3)),
        json!({"daz": keys(a), "result": ar}));
    if s.has("morph") {
        let (m, mr) = (by(&got, "morph"), row(&d, s, "morph"));
        let start = by(&s.start_keys, "morph")["keys"][0][1].clone();
        c.check("the morph keyed at frame 6 only keeps its old value as a key at frame 0 (rule D17)",
            py_eq(&frames_of(m), &json!([[0, start], [6 * STEP, 0.5]])) && py_eq(&get(&mr, "keys"), &json!(2))
                && py_eq(&get(&mr, "frames"), &json!([0, 6])),
            json!({"daz": keys(m), "result": mr}));
    }
    Ok(())
}

fn details(c: &mut DazCheck) {
    let d = c.called("get_node_details",
        json!({"node": "Genesis9", "properties": "changed", "filter": "XTranslate"}), 90.0);
    let rows: Vec<Value> = get(&d.d(), "properties")
        .as_array()
        .into_iter()
        .flatten()
        .filter(|p| get(p, "name") == "XTranslate")
        .cloned()
        .collect();
    let ok = rows.first().is_some_and(|r| {
        py_eq(&get(r, "keys"), &json!(2)) && py_eq(&get(r, "frames"), &json!([0, LAST]))
            && close(&get(r, "value"), &json!(50))
    });
    c.check("get_node_details: a keyed property counts as changed, with its keys and frames (rule D3)", ok,
        if rows.is_empty() { json!(d.text) } else { json!(rows) });
}

fn current_frame(c: &mut DazCheck, s: &S13) -> Step {
    let d = c.called("set_properties",
        json!({"changes": [{"node": "Genesis9", "property": "YTranslate", "value": 5}]}), 90.0);
    let got = read(c, s)?;
    let y = by(&got, "y");
    let start = by(&s.start_keys, "y")["keys"][0][1].clone();
    let changed = get(&d.d(), "changed");
    let row = if truthy(&changed) { changed[0].clone() } else { json!({}) };
    c.check("set_properties at frame 12 keys frame 12, the old value staying at frame 0 (rule D8)",
        py_eq(&get(&row, "keyed_frame"), &json!(LAST)) && py_eq(&frames_of(y), &json!([[0, start], [LAST * STEP, 5]])),
        json!({"result": d.shown(), "daz": keys(y)}));
    let undone = c.daz("undo", json!({}))?;
    let got = read(c, s)?;
    let y = by(&got, "y");
    c.check("one undo takes the key back (rule D6)",
        at(&undone, "before") == ours("set_properties").as_str() && py_eq(&frames_of(y), &json!([[0, start]])),
        json!({"undo": undone, "daz": keys(y)}));
    Ok(())
}

fn remove(c: &mut DazCheck, s: &S13) -> Step {
    let d = c.called("set_keyframes",
        json!({"keys": [{"node": "Genesis9/l_forearm", "property": "YRotate", "remove": [5, LAST]}]}), 90.0);
    let got = read(c, s)?;
    let r = row(&d, s, "arm");
    c.check("remove [5, 12] deletes the keys at frames 6 and 12, leaving no animation (rule D17)",
        py_eq(&get(&r, "removed"), &json!(2)) && py_eq(&get(&r, "keys"), &json!(0))
            && py_eq(&ticks(by(&got, "arm")), &json!([0])),
        json!({"result": d.shown(), "daz": keys(by(&got, "arm"))}));
    let undone = c.daz("undo", json!({}))?;
    let got = read(c, s)?;
    c.check("one undo puts the removed keys back (rule D6)",
        at(&undone, "before") == ours("set_keyframes").as_str()
            && py_eq(&frames_of(by(&got, "arm")), &frames_of(by(&s.after_first, "arm"))),
        json!({"undo": undone, "daz": keys(by(&got, "arm"))}));
    let d = c.called("set_keyframes",
        json!({"keys": [{"node": "Genesis9", "property": "XTranslate", "remove": [0, LAST]}]}), 90.0);
    let got = read(c, s)?;
    let (r, x) = (row(&d, s, "x"), by(&got, "x").clone());
    let all = json!({"result": d.shown(), "daz": x});
    c.data.insert("remove_all".into(), all.clone());
    c.check("remove [0, 12] on XTranslate deletes both keys; Daz Studio leaves one key or none (recorded)",
        py_eq(&get(&r, "removed"), &json!(2)) && py_eq(&get(&r, "keys"), &json!(0))
            && at(&x, "keys").as_array().is_some_and(|k| k.len() <= 1),
        all);
    let undone = c.daz("undo", json!({}))?;
    let got = read(c, s)?;
    c.check("one undo puts both keys back (rule D6)",
        at(&undone, "before") == ours("set_keyframes").as_str()
            && py_eq(&frames_of(by(&got, "x")), &frames_of(by(&s.after_first, "x"))),
        json!({"undo": undone, "daz": keys(by(&got, "x"))}));
    Ok(())
}

fn all_frames(got: &Value) -> Value {
    Value::Array(at(got, "props").as_array().into_iter().flatten().map(frames_of).collect())
}

fn all_keys(got: &Value) -> Value {
    Value::Array(at(got, "props").as_array().into_iter().flatten().map(keys).collect())
}

fn undo_first(c: &mut DazCheck, s: &S13) -> Step {
    let undone = c.daz("undo", json!({}))?;
    let got = read(c, s)?;
    let start = &s.start_keys;
    c.data.insert("undone".into(), got.clone());
    c.check("one undo of the first call restores the timeline and every property (rule D6)",
        at(&undone, "before") == ours("set_keyframes").as_str() && py_eq(at(&got, "timeline"), at(start, "timeline"))
            && py_eq(&all_frames(&got), &all_frames(start)),
        json!({"undo": undone, "timeline": [at(start, "timeline"), at(&got, "timeline")],
            "keys": [all_keys(start), all_keys(&got)]}));
    Ok(())
}

fn bad(c: &mut DazCheck, s: &S13) -> Step {
    let before = read(c, s)?;
    let args = json!({"timeline": {"fps": FPS},
        "keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [0, 6], "values": [0, 1]},
            {"node": "Genesis9", "property": "Visible", "frames": [0], "values": [1]}]});
    let (ok, text) = c.refused("set_keyframes", args, "keys[1]");
    let got = read(c, s)?;
    c.check("a call with one bad item is refused and changes nothing: no timeline, no keys, no undo step (rule D17)",
        ok && text.contains("Visible") && py_eq(at(&got, "timeline"), at(&before, "timeline"))
            && py_eq(at(&got, "undo_caption"), at(&before, "undo_caption"))
            && py_eq(&all_frames(&got), &all_frames(&before)),
        json!({"error": text, "timeline": at(&got, "timeline"), "caption": at(&got, "undo_caption")}));
    let cases = [
        (json!({"keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [3, 3], "values": [1, 2]}]}),
            "given twice"),
        (json!({"keys": [{"node": "Genesis9", "property": "XTranslate", "frames": [0], "values": [1]},
            {"node": "Genesis9", "property": "xtranslate", "frames": [6], "values": [2]}]}), "the same property"),
        (json!({"timeline": {"fps": 24, "range": [12, 0]}}), "timeline.range"),
    ];
    let mut wrong = Vec::new();
    for (args, words) in cases {
        let (ok, text) = c.refused("set_keyframes", args.clone(), words);
        if !ok {
            wrong.push(json!({"args": args, "got": text}));
        }
    }
    let got = read(c, s)?;
    c.check("set_keyframes refuses a frame given twice, a property named twice and a reversed range, changing nothing \
        (rule D17)",
        wrong.is_empty() && py_eq(at(&got, "timeline"), at(&before, "timeline"))
            && py_eq(at(&got, "undo_caption"), at(&before, "undo_caption")),
        json!(wrong));
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn keys_read_as_python_read_them() {
        let prop = json!({"keys": [[0, 1.5, null], [2400, 3, 1]]});
        assert_eq!(frames_of(&prop), json!([[0, 1.5], [2400, 3]]));
        assert_eq!(ticks(&prop), json!([0, 2400]));
        assert_eq!(frames_of(&json!({})), json!([]));
        assert!(close(&json!(20.0004), &json!(20)) && !close(&json!(20.01), &json!(20)) && !close(&json!(null), &json!(0)));
        assert_eq!(STEP, 200);
    }
}
