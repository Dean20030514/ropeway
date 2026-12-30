// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The form that asks the user before a call overwrites, deletes or applies something (spec/SERVER.md rule S24), made
//! of the preview the app answered. Clients show it in very different room: a terminal cuts the message after three
//! lines, a chat runs its lines together, so the first three hold what matters and every line ends as a sentence.
//! Names come from the user's scene and files: `shown` keeps them from looking like part of the question.

use crate::text::{cut, len, plain};
use serde_json::{Map, Value, json};

pub const NAME: &str = "ok"; // the one request in a result that asks
const BOX: &str = "run"; // the form's one field
const BOX_TITLE: &str = "执行上面列出的操作";
const NAMED: usize = 5; // names in the second line
const BESIDE: usize = 3; // names in each part of the third
const LISTED: usize = 20; // names below
const NAME_CHARS: usize = 60;
const PATH_CHARS: usize = 120;
const MAX_CHARS: usize = 4000; // what Claude's chat takes

type Row = Map<String, Value>;

/// What the user did with a form.
#[derive(Debug, PartialEq)]
pub enum Answer {
    Yes,
    Unticked,
    Declined,
    Closed, // cancelled, or nothing that is an answer
}

pub fn answer(responses: &Value) -> Answer {
    let given = &responses[NAME];
    match given["action"].as_str() {
        Some("accept") if given["content"][BOX] == json!(true) => Answer::Yes,
        Some("accept") => Answer::Unticked,
        Some("decline") => Answer::Declined,
        _ => Answer::Closed,
    }
}

/// The parameters of `elicitation/create` for a call with `arguments` that answered `preview`. None: a preview this cannot put into
/// words in full, so that no form leaves out what it is about.
pub fn form(app_name: &str, arguments: &Value, preview: &Row) -> Option<Value> {
    let lines = match preview.get("tool")?.as_str()? {
        "delete_nodes" => deleted_nodes(app_name, preview)?,
        "delete_objects" => deleted_objects(app_name, preview)?,
        "save_scene" | "save_file" => saved(app_name, preview)?,
        "save_pose" => saved_pose(app_name, preview)?,
        "export_file" => exported(app_name, preview)?,
        "set_modifiers" => applied(app_name, arguments, preview)?,
        _ => return None,
    };
    // the box is not `required`, has a default and stands alone at the top: the clients differ on all three
    Some(json!({"mode": "form", "message": cut(&lines.join("\n"), MAX_CHARS), "requestedSchema": {"type": "object",
        "properties": {BOX: {"type": "boolean", "title": BOX_TITLE, "description": "不勾选就提交，等于不执行。",
                             "default": false}}}}))
}

/// The lines of a form's message that say what it asked.
pub fn gist(form: &Value) -> String {
    form["message"].as_str().unwrap_or_default().lines().take(3).collect::<Vec<_>>().join("\n")
}

// ---------------------------------------------------------------- the words

/// Text from the user's files in quotation marks: what breaks lines, turns the reading direction or cannot be seen is
/// written as its code, quotation marks that would close ours are replaced, and the middle of a long text left out.
fn shown(text: &str, limit: usize) -> String {
    let mut out = String::new();
    for c in text.chars() {
        match c {
            '“' | '”' => out.push('"'),
            c if c.is_control() || unseen(c) => out.push_str(&format!("\\u{{{:x}}}", c as u32)),
            c => out.push(c),
        }
    }
    let n = len(&out);
    if n > limit {
        let head = limit * 3 / 5;
        let tail: String = out.chars().skip(n - (limit - head - 1)).collect();
        out = format!("{}…{tail}", cut(&out, head));
    }
    format!("“{out}”")
}

fn unseen(c: char) -> bool {
    matches!(c, '\u{ad}' | '\u{61c}' | '\u{180e}' | '\u{200b}'..='\u{200f}' | '\u{2028}'..='\u{202e}'
        | '\u{2060}'..='\u{206f}' | '\u{feff}' | '\u{fff9}'..='\u{fffb}' | '\u{e0000}'..='\u{e007f}')
}

fn name(text: &str) -> String {
    shown(text, NAME_CHARS)
}

/// The first `most` of `names`, and how many there are in all when that is more.
fn some(names: &[String], total: usize, most: usize, unit: &str) -> String {
    let first = names.iter().take(most).cloned().collect::<Vec<_>>().join("、");
    if total > names.len().min(most) { format!("{first} 等 {total} {unit}") } else { first }
}

fn rows<'a>(preview: &'a Row, key: &str) -> Option<Vec<&'a Row>> {
    preview.get(key)?.as_array()?.iter().map(Value::as_object).collect()
}

fn texts(preview: &Row, key: &str) -> Option<Vec<String>> {
    preview.get(key)?.as_array()?.iter().map(|v| v.as_str().map(str::to_string)).collect()
}

fn number(preview: &Row, key: &str) -> Option<usize> {
    preview.get(key)?.as_u64().map(|n| n as usize)
}

fn text<'a>(row: &'a Row, key: &str) -> Option<&'a str> {
    row.get(key)?.as_str()
}

fn is(preview: &Row, key: &str) -> bool {
    preview.get(key) == Some(&json!(true))
}

/// A path's last part: a file's name, or a node's (Daz Studio's `Genesis9/Shirt`).
fn last(path: &str) -> &str {
    path.rsplit(['/', '\\']).next().unwrap_or(path)
}

fn sentence(parts: Vec<String>, none: &str) -> String {
    if parts.is_empty() { none.to_string() } else { format!("{}。", parts.join("；")) }
}

fn numbered(lines: Vec<String>, total: usize, unit: &str) -> Vec<String> {
    let listed = lines.len().min(LISTED);
    let mut out: Vec<String> =
        lines.into_iter().take(LISTED).enumerate().map(|(i, l)| format!("{}. {l}。", i + 1)).collect();
    if total > listed {
        out.push(format!("另有 {} {unit}没有列出。", total - listed));
    }
    out
}

// ---------------------------------------------------------------- each tool's preview

/// What goes, the topmost first: (its name, its kind, what it hangs from).
fn listed(mut gone: Vec<(String, String, Option<String>, bool)>, total: usize) -> (String, Vec<String>) {
    gone.sort_by_key(|(_, _, _, top)| !top); // stable: those that nothing else named here carries come first
    let names: Vec<String> = gone.iter().map(|(n, _, _, _)| name(n)).collect();
    let line = format!("删除：{}。", some(&names, total, NAMED, "个"));
    if total <= NAMED && gone.len() == total {
        return (line, Vec::new()); // all of them are in the line
    }
    let lines = gone
        .iter()
        .map(|(n, kind, parent, _)| match parent {
            Some(p) => format!("{}（{kind}，在{}下面）", name(n), name(p)),
            None => format!("{}（{kind}）", name(n)),
        })
        .collect();
    (line, numbered(lines, total, "个"))
}

/// D16
fn deleted_nodes(app_name: &str, p: &Row) -> Option<Vec<String>> {
    let (gone, count) = (rows(p, "will_delete")?, number(p, "count")?);
    let paths: Vec<&str> = gone.iter().map(|r| text(r, "path")).collect::<Option<_>>()?;
    let mut all = Vec::new();
    for (r, path) in gone.iter().zip(&paths) {
        let kind = match text(r, "kind")? {
            "figure" => "人物或服装",
            "prop" => "物体",
            "light" => "灯光",
            "camera" => "相机",
            "group" => "群组",
            _ => "节点",
        };
        let top = !paths.iter().any(|q| path.strip_prefix(q).is_some_and(|rest| rest.starts_with('/')));
        let parent = path.rsplit_once('/').map(|(above, _)| last(above).to_string());
        all.push((text(r, "label")?.to_string(), kind.to_string(), parent, top));
    }
    let mut beside = Vec::new();
    match number(p, "bones")? {
        0 => {}
        n => beside.push(format!("连同它们的 {n} 根骨头")),
    }
    if is(p, "viewport_camera") {
        beside.push("视口正在用的相机也在里面".into());
    }
    let affected = rows(p, "affected")?;
    for (key, words) in [("fitted_to", "留下、但原来穿在它们身上的"), ("points_at", "留下、但有属性指着它们的")] {
        let mut names: Vec<String> = Vec::new();
        for r in affected.iter().filter(|r| r.contains_key(key)) {
            let n = name(last(text(r, "node")?));
            if !names.contains(&n) {
                names.push(n);
            }
        }
        if !names.is_empty() {
            beside.push(format!("{words}：{}", some(&names, names.len(), BESIDE, "个")));
        }
    }
    beside.extend(unlisted(p, "affected", affected.len()));
    let (line, list) = listed(all, count);
    let mut out = vec![format!("删除 {app_name} 场景里的 {count} 个物体，撤销一次可以恢复。"), line];
    out.push(sentence(beside, "不影响别的物体。"));
    out.extend(list);
    Some(out)
}

/// What a preview says is touched too, but had no room to list: `<key>_total` is there when that is more than `shown`.
fn unlisted(p: &Row, key: &str, shown: usize) -> Option<String> {
    let total = number(p, &format!("{key}_total")).filter(|t| *t > shown)?;
    Some(format!("还有 {} 处牵连没有列出", total - shown))
}

/// B18
fn deleted_objects(app_name: &str, p: &Row) -> Option<Vec<String>> {
    let (gone, count) = (rows(p, "will_delete")?, number(p, "count")?);
    let names: Vec<&str> = gone.iter().map(|r| text(r, "name")).collect::<Option<_>>()?;
    let mut all = Vec::new();
    for (r, n) in gone.iter().zip(&names) {
        let kind = match text(r, "type")? {
            "MESH" => "网格",
            "ARMATURE" => "骨架",
            "CURVE" | "CURVES" => "曲线",
            "EMPTY" => "空物体",
            "LIGHT" => "灯光",
            "CAMERA" => "相机",
            _ => "其他物体",
        };
        let parent = text(r, "parent");
        all.push((n.to_string(), kind.to_string(), parent.map(str::to_string), !parent.is_some_and(|q| names.contains(&q))));
    }
    let quoted = |list: &[String]| -> Vec<String> { list.iter().map(|t| name(t)).collect() };
    let mut beside = Vec::new();
    let kept = quoted(&texts(p, "children_kept")?);
    if !kept.is_empty() {
        let total = number(p, "children_kept_total").unwrap_or(kept.len());
        beside.push(format!("子物体留下，不再有父级：{}", some(&kept, total, BESIDE, "个")));
    }
    if is(p, "scene_camera") {
        beside.push("场景的相机也在里面".into());
    }
    let mut users: Vec<String> = Vec::new();
    let affected = rows(p, "affected")?;
    for r in &affected {
        let n = name(text(r, "object")?);
        if !users.contains(&n) {
            users.push(n);
        }
    }
    if !users.is_empty() {
        beside.push(format!("留下、但有修改器或约束指着它们的：{}", some(&users, users.len(), BESIDE, "个")));
    }
    beside.extend(unlisted(p, "affected", affected.len()));
    let others = quoted(&texts(p, "also_in_scenes")?);
    if !others.is_empty() {
        beside.push(format!("它们也在别的场景里：{}", some(&others, others.len(), BESIDE, "个")));
    }
    let (line, list) = listed(all, count);
    let mut out = vec![format!("删除 {app_name} 里的 {count} 个物体，可以撤销。"), line];
    out.push(sentence(beside, "不影响别的物体。"));
    out.extend(list);
    let unused = quoted(&texts(p, "data_left_unused")?);
    if !unused.is_empty() {
        let total = number(p, "data_left_unused_total").unwrap_or(unused.len());
        out.push(format!("只有它们在用、保存文件后就没有了的数据：{}。", some(&unused, total, NAMED, "个")));
    }
    out.push("在重新打开过的文件里撤销删除，Blender 有时会崩溃：以后可能还要的，先保存文件。".into());
    Some(out)
}

/// The files that would be overwritten: the second line, and each with its size and time.
fn overwritten(files: &[&Row], total: usize) -> Option<(String, Vec<String>)> {
    let paths: Vec<&str> = files.iter().map(|r| text(r, "file")).collect::<Option<_>>()?;
    let folder = |path: &str| path[..path.len() - last(path).len()].trim_end_matches(['/', '\\']).to_string();
    let home = folder(paths.first()?);
    let here = |path: &str| if folder(path) == home { name(last(path)) } else { shown(path, PATH_CHARS) };
    let names: Vec<String> = paths.iter().map(|p| here(p)).collect();
    let line = format!("覆盖：{}，在 {} 里。", some(&names, total, NAMED, "个文件"), shown(&home, PATH_CHARS));
    let lines = files
        .iter()
        .zip(names)
        .map(|(r, n)| Some(format!("{n}：现在 {}，{} 改过", size(r.get("size")?.as_f64()?), plain(r.get("modified")?).replace('T', " "))))
        .collect::<Option<_>>()?;
    Some((line, numbered(lines, total, "个文件")))
}

fn size(bytes: f64) -> String {
    match bytes {
        b if b < 1000.0 => format!("{b} 字节"),
        b if b < 1e6 => format!("{:.1} KB", b / 1e3),
        b if b < 1e9 => format!("{:.1} MB", b / 1e6),
        b => format!("{:.1} GB", b / 1e9),
    }
}

/// D15, B17
fn saved(app_name: &str, p: &Row) -> Option<Vec<String>> {
    let files = match p.get("will_overwrite")? {
        Value::Object(one) => vec![one],
        _ => rows(p, "will_overwrite")?,
    };
    let what = if p["tool"] == "save_scene" { "场景" } else { "文件" };
    let mut beside = vec![if is(p, "open_file") {
        format!("它就是 {app_name} 现在打开的{what}")
    } else {
        format!("{app_name} 现在打开的不是它：它原来的内容会换成现在打开的{what}")
    }];
    if let Some(backup) = p.get("backup").and_then(Value::as_str) {
        beside.push(format!("原来的内容留一份备份：{}", name(last(backup))));
    }
    let (line, list) = overwritten(&files, files.len())?;
    let mut out = vec![format!("保存 {app_name} 的{what}，覆盖 {} 个文件，不能撤销。", files.len()), line];
    out.push(sentence(beside, ""));
    out.extend(list);
    Some(out)
}

/// D21
fn saved_pose(app_name: &str, p: &Row) -> Option<Vec<String>> {
    let files = rows(p, "will_overwrite")?;
    let (line, list) = overwritten(&files, files.len())?;
    // two figures can have the same label: the number tells them apart, and the AI's text has it too
    let mut out = vec![format!("把 {app_name} 里 {}（编号 {}）的姿势存成预设，覆盖 {} 个文件，不能撤销。",
                               name(text(p, "figure_label")?), number(p, "figure_id")?, files.len()), line];
    if is(p, "without_expression") {
        out.push("新文件不带表情。".into());
    }
    out.extend(list);
    Some(out)
}

/// D14, B16
fn exported(app_name: &str, p: &Row) -> Option<Vec<String>> {
    let files = rows(p, "will_overwrite")?;
    let total = number(p, "overwrite_count").unwrap_or(files.len());
    let (names, count) = match texts(p, "nodes") {
        Some(nodes) => (nodes, number(p, "node_count")?),
        None => (texts(p, "objects")?, number(p, "object_count")?),
    };
    let names: Vec<String> = names.iter().map(|n| name(last_node(app_name, n))).collect();
    let (line, list) = overwritten(&files, total)?;
    let mut out = vec![format!("从 {app_name} 导出 {count} 个物体，覆盖 {total} 个文件，不能撤销。"), line];
    let mut beside = vec![format!("导出的是：{}", some(&names, count, BESIDE, "个"))];
    match texts(p, "shape_keys_lost") {
        Some(lost) => {
            let quoted: Vec<String> = lost.iter().map(|n| name(n)).collect();
            beside.push(format!("新文件里没有这些网格的形态键：{}", some(&quoted, quoted.len(), BESIDE, "个")));
        }
        None if p.contains_key("note") => return None, // something else the user would not be told
        None => {}
    }
    out.push(sentence(beside, ""));
    out.extend(list);
    Some(out)
}

/// A node of Daz Studio is given by its path, an object of Blender by a name that may hold a slash.
fn last_node<'a>(app_name: &str, given: &'a str) -> &'a str {
    if app_name == "Blender" { given } else { last(given) }
}

/// B20
fn applied(app_name: &str, arguments: &Value, p: &Row) -> Option<Vec<String>> {
    let steps = rows(p, "will_apply")?;
    let mut names = Vec::new();
    let mut later = Vec::new();
    for s in &steps {
        let n = name(text(s, "modifier")?);
        if s.get("first") == Some(&json!(false)) {
            later.push(n.clone());
        }
        names.push(n);
    }
    let count = steps.len();
    let mut beside = vec![format!(
        "结果写进网格 {}（{} 个顶点、{} 个面），这些修改器随后就没有了",
        name(text(p, "mesh")?),
        number(p, "vertices")?,
        number(p, "faces")?
    )];
    let others = arguments["changes"].as_array().map_or(0, Vec::len).saturating_sub(count);
    if others > 0 {
        beside.push(format!("这次调用另外还加、改、删或移动修改器 {others} 处"));
    }
    if !later.is_empty() {
        beside.push(format!("不是第一个修改器、结果可能和现在看到的不同：{}", some(&later, later.len(), BESIDE, "个")));
    }
    let mut out = vec![
        format!("把 {count} 个修改器应用到 {app_name} 的物体 {} 上，可以撤销。", name(text(p, "object")?)),
        format!("应用：{}。", some(&names, count, NAMED, "个")),
        sentence(beside, ""),
    ];
    if count > NAMED {
        out.extend(numbered(names, count, "个"));
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::catalog;

    fn message(app: &str, preview: Value) -> String {
        message_with(app, json!({}), preview)
    }

    fn message_with(app: &str, arguments: Value, preview: Value) -> String {
        form(app, &arguments, preview.as_object().unwrap()).expect("a form")["message"].as_str().unwrap().to_string()
    }

    fn node(path: &str, label: &str, kind: &str) -> Value {
        json!({"id": 1, "path": path, "label": label, "kind": kind})
    }

    fn nodes(rows: Vec<Value>, count: usize) -> Value {
        json!({"tool": "delete_nodes", "will_delete": rows, "count": count, "bones": 0, "affected": [],
               "viewport_camera": false, "note": "n"})
    }

    fn file(path: &str) -> Value {
        json!({"file": path, "size": 12_345_678, "modified": "2026-12-24T18:02:11"})
    }

    #[test]
    fn every_confirming_tool_has_its_words() {
        // rule S24: a new tool that confirms needs its wording here, else its users only get the token
        let examples = [
            ("daz", nodes(vec![node("Lamp", "Lamp", "light")], 1)),
            ("daz", json!({"tool": "save_scene", "file": "D:/a/s.duf", "will_overwrite": [file("D:/a/s.duf"),
                file("D:/a/s.duf.png")], "open_file": false, "unsaved_changes": true})),
            ("daz", json!({"tool": "save_pose", "file": "D:/a/p.duf", "figure": "Genesis9", "figure_label": "Anna", "figure_id": 57,
                "will_overwrite": [file("D:/a/p.duf")]})),
            ("daz", json!({"tool": "export_file", "file": "D:/a/s.obj", "nodes": ["Genesis9/Shirt"], "node_count": 1,
                "will_overwrite": [file("D:/a/s.obj")]})),
            ("blender", json!({"tool": "export_file", "file": "D:/a/s.obj", "objects": ["a/b"], "object_count": 1,
                "will_overwrite": [file("D:\\a\\s.obj")], "overwrite_count": 1})),
            ("blender", json!({"tool": "save_file", "will_overwrite": file("D:\\a\\s.blend"), "open_file": true,
                "unsaved_changes": false, "backup": "D:\\a\\s.blend1"})),
            ("blender", json!({"tool": "delete_objects", "will_delete": [{"name": "Cube", "type": "MESH", "parent": null}],
                "count": 1, "children_kept": [], "data_left_unused": ["Mesh Cube"], "affected": [], "scene_camera": false,
                "also_in_scenes": [], "note": "n"})),
            ("blender", json!({"tool": "set_modifiers", "object": "Cube", "mesh": "Cube.001", "vertices": 8, "faces": 6,
                "will_apply": [{"modifier": "Subdivision", "type": "SUBSURF", "first": true}], "note": "n"})),
        ];
        let mut worded: Vec<(String, String)> = examples.iter().map(|(a, e)| (a.to_string(), plain(&e["tool"]))).collect();
        let mut confirming: Vec<(String, String)> = ["daz", "blender"]
            .into_iter()
            .flat_map(|app| catalog::tools(app).into_iter().map(move |t| (app, t)))
            .filter(|(_, t)| t["_confirm"] == json!(true))
            .map(|(app, t)| (app.to_string(), plain(&t["name"])))
            .collect();
        worded.sort();
        confirming.sort();
        assert_eq!(worded, confirming);
        let said: Vec<String> = examples
            .into_iter()
            .map(|(a, e)| message(if a == "daz" { "DAZ Studio" } else { "Blender" }, e))
            .collect();
        assert_eq!(said, [
            "删除 DAZ Studio 场景里的 1 个物体，撤销一次可以恢复。\n删除：“Lamp”。\n不影响别的物体。",
            "保存 DAZ Studio 的场景，覆盖 2 个文件，不能撤销。\n覆盖：“s.duf”、“s.duf.png”，在 “D:/a” 里。\n\
             DAZ Studio 现在打开的不是它：它原来的内容会换成现在打开的场景。\n\
             1. “s.duf”：现在 12.3 MB，2026-12-24 18:02:11 改过。\n2. “s.duf.png”：现在 12.3 MB，2026-12-24 18:02:11 改过。",
            "把 DAZ Studio 里 “Anna”（编号 57）的姿势存成预设，覆盖 1 个文件，不能撤销。\n覆盖：“p.duf”，在 “D:/a” 里。\n\
             1. “p.duf”：现在 12.3 MB，2026-12-24 18:02:11 改过。",
            "从 DAZ Studio 导出 1 个物体，覆盖 1 个文件，不能撤销。\n覆盖：“s.obj”，在 “D:/a” 里。\n导出的是：“Shirt”。\n\
             1. “s.obj”：现在 12.3 MB，2026-12-24 18:02:11 改过。",
            "从 Blender 导出 1 个物体，覆盖 1 个文件，不能撤销。\n覆盖：“s.obj”，在 “D:\\a” 里。\n导出的是：“a/b”。\n\
             1. “s.obj”：现在 12.3 MB，2026-12-24 18:02:11 改过。",
            "保存 Blender 的文件，覆盖 1 个文件，不能撤销。\n覆盖：“s.blend”，在 “D:\\a” 里。\n\
             它就是 Blender 现在打开的文件；原来的内容留一份备份：“s.blend1”。\n\
             1. “s.blend”：现在 12.3 MB，2026-12-24 18:02:11 改过。",
            "删除 Blender 里的 1 个物体，可以撤销。\n删除：“Cube”。\n不影响别的物体。\n\
             只有它们在用、保存文件后就没有了的数据：“Mesh Cube”。\n\
             在重新打开过的文件里撤销删除，Blender 有时会崩溃：以后可能还要的，先保存文件。",
            "把 1 个修改器应用到 Blender 的物体 “Cube” 上，可以撤销。\n应用：“Subdivision”。\n\
             结果写进网格 “Cube.001”（8 个顶点、6 个面），这些修改器随后就没有了。",
        ]);
    }

    #[test]
    fn what_matters_is_in_the_first_three_lines() {
        // rule S24: the number, the topmost names and what else is touched; then at most 20 names and how many more
        let mut rows = vec![node("Genesis9/Shirt", "Shirt", "figure"), node("Genesis9/l_hand/Cup", "Cup", "prop")];
        rows.extend((1..=22).map(|i| node(&format!("Rock{i}"), &format!("Rock {i}"), "prop")));
        rows.push(node("Genesis9", "Anna", "figure"));
        rows.push(node("Genesis9b", "Bert", "figure")); // no child of Genesis9 for its name alone
        let mut p = nodes(rows, 70);
        p["bones"] = json!(170);
        p["viewport_camera"] = json!(true);
        p["affected"] = json!([{"node": "Socks", "fitted_to": "Genesis9"}, {"node": "Rig/Sun", "property": "a", "points_at": "Rock1"},
            {"node": "Rig/Sun", "property": "b", "points_at": "Rock2"}]);
        let said = message("DAZ Studio", p);
        let lines: Vec<&str> = said.lines().collect();
        assert_eq!(lines[..3], [
            "删除 DAZ Studio 场景里的 70 个物体，撤销一次可以恢复。",
            "删除：“Rock 1”、“Rock 2”、“Rock 3”、“Rock 4”、“Rock 5” 等 70 个。",
            "连同它们的 170 根骨头；视口正在用的相机也在里面；留下、但原来穿在它们身上的：“Socks”；留下、但有属性指着它们的：“Sun”。",
        ]);
        assert_eq!((lines.len(), lines[3], lines[22]), (24, "1. “Rock 1”（物体）。", "20. “Rock 20”（物体）。"));
        assert_eq!(lines[23], "另有 50 个没有列出。");
        assert_eq!(gist(&json!({"message": said})), lines[..3].join("\n"));
        // what hangs on something else that goes comes after it, and says on what
        let rows = ["A/x", "A", "A/y", "B/z", "B", "C"].map(|n| node(n, last(n), "group")).to_vec();
        let said = message("DAZ Studio", nodes(rows, 6));
        assert!(said.contains("删除：“A”、“B”、“C”、“x”、“y” 等 6 个。"), "{said}");
        assert!(said.contains("4. “x”（群组，在“A”下面）。") && !said.contains("另有"), "{said}");
        let object = |n: &str, parent: Value| json!({"name": n, "type": "EMPTY", "parent": parent});
        let said = message("Blender", json!({"tool": "delete_objects", "count": 6,
            "will_delete": [object("a", json!("Rig")), object("b", json!("a")), object("c", Value::Null), object("d", Value::Null),
                            object("e", Value::Null), object("f", Value::Null)],
            "children_kept": ["k1", "k2", "k3", "k4"], "affected": [{"object": "Door", "modifier": "m", "points_at": ["a"]},
                {"object": "Door", "constraint": "c", "points_at": ["b"]}], "scene_camera": true, "also_in_scenes": ["Scene.001"],
            "data_left_unused": ["Mesh m1", "Mesh m2", "Light l", "Mesh m3"], "data_left_unused_total": 60}));
        assert!(said.contains("删除：“a”、“c”、“d”、“e”、“f” 等 6 个。\n\
            子物体留下，不再有父级：“k1”、“k2”、“k3” 等 4 个；场景的相机也在里面；留下、但有修改器或约束指着它们的：“Door”；\
            它们也在别的场景里：“Scene.001”。\n1. “a”（空物体，在“Rig”下面）。"), "{said}");
        assert!(said.contains("\n只有它们在用、保存文件后就没有了的数据：“Mesh m1”、“Mesh m2”、“Light l”、“Mesh m3” 等 60 个。\n"), "{said}");
        // more than the app lists: the counts are the whole ones
        let kept: Vec<String> = (0..50).map(|i| format!("k{i}")).collect();
        let affected: Vec<Value> = (0..50).map(|i| json!({"object": format!("Door{i}"), "points_at": ["a"]})).collect();
        let mut p = json!({"tool": "delete_objects", "count": 1, "will_delete": [object("a", Value::Null)], "children_kept": kept,
            "children_kept_total": 80, "affected": affected, "affected_total": 63, "scene_camera": false, "also_in_scenes": [], "data_left_unused": []});
        let said = message("Blender", p.clone());
        assert!(said.contains("“k2” 等 80 个；") && said.contains("“Door2” 等 50 个；还有 13 处牵连没有列出。"), "{said}");
        p["affected_total"] = json!(50);
        assert!(!message("Blender", p).contains("没有列出"));
        let affected: Vec<Value> = (0..50).map(|i| json!({"node": format!("Sock{i}"), "fitted_to": "A"})).collect();
        let mut p = nodes(vec![node("A", "A", "figure")], 1);
        p["affected"] = json!(affected);
        p["affected_total"] = json!(51);
        assert!(message("DAZ Studio", p).contains("“Sock2” 等 50 个；还有 1 处牵连没有列出。"));
        // a file elsewhere keeps its folder; the app lists 20 files at most and counts them all
        let mut files: Vec<Value> = (0..19).map(|i| file(&format!("D:/a/t{i}.png"))).collect();
        files.push(file("D:/a/textures/u.png"));
        let said = message("Blender", json!({"tool": "export_file", "objects": ["Cube"], "object_count": 9,
            "will_overwrite": files, "overwrite_count": 31}));
        assert!(said.starts_with("从 Blender 导出 9 个物体，覆盖 31 个文件，不能撤销。"), "{said}");
        assert!(said.contains("20. “D:/a/textures/u.png”：") && said.ends_with("另有 11 个文件没有列出。"), "{said}");
        assert!(said.contains("“t4.png” 等 31 个文件，在 “D:/a” 里。") && said.contains("导出的是：“Cube” 等 9 个。"), "{said}");
        // the other changes of a call that applies are named too
        let apply = |first: bool| json!({"modifier": "Solidify", "type": "SOLIDIFY", "first": first});
        let said = message_with("Blender", json!({"changes": [{}, {}, {}]}), json!({"tool": "set_modifiers", "object": "Cube",
            "mesh": "Cube", "vertices": 8, "faces": 6, "will_apply": [apply(false)]}));
        assert!(said.contains("另外还加、改、删或移动修改器 2 处；不是第一个修改器、结果可能和现在看到的不同：“Solidify”。"), "{said}");
    }

    #[test]
    fn what_the_new_file_lacks_is_said() {
        // rule S24: the user agrees to a file with less in it only when the form says so
        let pose = json!({"tool": "save_pose", "file": "D:/a/p.duf", "figure": "Genesis9", "figure_label": "Anna", "figure_id": 57,
            "without_expression": true, "will_overwrite": [file("D:/a/p.duf")]});
        assert_eq!(message("DAZ Studio", pose).lines().nth(2), Some("新文件不带表情。"));
        let mut export = json!({"tool": "export_file", "objects": ["Body"], "object_count": 1, "note": "n",
            "shape_keys_lost": ["Body", "Hair", "Top", "Shoes"], "will_overwrite": [file("D:/a/s.fbx")], "overwrite_count": 1});
        assert_eq!(message("Blender", export.clone()).lines().nth(2),
                   Some("导出的是：“Body”；新文件里没有这些网格的形态键：“Body”、“Hair”、“Top” 等 4 个。"));
        // a note it has no words for: no form, so the preview goes to the model whole
        export.as_object_mut().unwrap().shift_remove("shape_keys_lost");
        assert!(form("Blender", &json!({}), export.as_object().unwrap()).is_none());
    }

    #[test]
    fn names_cannot_change_the_question() {
        // rule S24: a name with line breaks, control or direction characters, or our own quotation marks stays a name
        let evil = "Lamp”。\n不影响别的物体。\r\n\u{202e}txet\u{2028}x\u{0}\u{200b}\t“";
        let mut p = nodes(vec![node(evil, evil, "prop"), node("Two", "Two", "prop")], 2);
        p["affected"] = json!([{"node": evil, "fitted_to": "Two"}]);
        let said = message("DAZ Studio", p);
        assert_eq!(said.lines().count(), 3, "{said}");
        let line = said.lines().nth(1).unwrap();
        assert_eq!(line, "删除：“Lamp\"。\\u{a}不影响别的物体。\\u{d}\\u{a}\\u{202e…28}x\\u{0}\\u{200b}\\u{9}\"”、“Two”。");
        assert!(!said.chars().any(|c| c != '\n' && (c.is_control() || unseen(c))), "{said}");
        assert_eq!(said.matches('“').count(), said.matches('”').count());
        // long names keep both ends, and the whole stays within what a client takes
        let long = |i: usize| format!("{i}{}end", "名".repeat(400));
        let rows: Vec<Value> = (0..50).map(|i| node(&long(i), &long(i), "prop")).collect();
        let said = message("DAZ Studio", nodes(rows, 50));
        assert!(said.contains("名…") && said.contains("名end”") && len(&said) < MAX_CHARS, "{}", len(&said));
        let files: Vec<Value> = (0..20).map(|i| file(&format!("D:/{}/{}.png", i, long(i)))).collect();
        let said = message("Blender", json!({"tool": "export_file", "objects": [long(1), long(2), long(3)],
            "object_count": 3, "will_overwrite": files, "overwrite_count": 20}));
        assert!(len(&said) < MAX_CHARS && said.contains("20. "), "{}", len(&said));
    }

    #[test]
    fn a_preview_it_cannot_word_gets_no_form() {
        // rule S24: a form never leaves out what it is about
        let whole = nodes(vec![node("Lamp", "Lamp", "light")], 1);
        assert!(form("DAZ Studio", &json!({}), whole.as_object().unwrap()).is_some());
        for key in ["tool", "will_delete", "count", "bones", "affected"] {
            let mut p = whole.clone();
            p.as_object_mut().unwrap().shift_remove(key);
            assert!(form("DAZ Studio", &json!({}), p.as_object().unwrap()).is_none(), "{key}");
        }
        let mut other = whole.clone();
        other["tool"] = json!("melt_nodes");
        assert!(form("DAZ Studio", &json!({}), other.as_object().unwrap()).is_none());
        for key in ["path", "label", "kind"] {
            let mut p = whole.clone();
            p["will_delete"][0].as_object_mut().unwrap().shift_remove(key);
            assert!(form("DAZ Studio", &json!({}), p.as_object().unwrap()).is_none(), "{key}");
        }
    }

    #[test]
    fn answers() {
        let given = |a: Value| answer(&json!({NAME: a}));
        assert_eq!(given(json!({"action": "accept", "content": {"run": true}})), Answer::Yes);
        for content in [json!({"run": false}), json!({"run": 1}), json!({"run": "true"}), json!({}), Value::Null] {
            assert_eq!(given(json!({"action": "accept", "content": content})), Answer::Unticked);
        }
        assert_eq!(given(json!({"action": "decline", "content": {"run": true}})), Answer::Declined);
        for other in [json!({"action": "cancel"}), json!({"content": {"run": true}}), Value::Null, json!("accept")] {
            assert_eq!(given(other), Answer::Closed);
        }
        assert_eq!(answer(&json!({"other": {"action": "accept", "content": {"run": true}}})), Answer::Closed);
        assert_eq!(answer(&Value::Null), Answer::Closed);
    }
}
