// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! The tools each server offers (MCP tools/list), from spec/tools-<app>.json, and a small argument check.
//!
//! Keys starting with "_" are ours and never sent to clients, apart from MCP's own `_meta`: `_runs` is "server"
//! (answered at once), "local" (answered here on a worker thread; it may ask the app something) or "app" (sent through
//! the mailbox); `_timeout_s` bounds the wait for an app tool's reply; `_confirm` marks a tool that overwrites or
//! deletes only after a preview and a one-time token (rule S16); `_detach` false keeps a call from becoming a job
//! (rule S17); `_lean` marks a read tool whose result leaves out what goes without saying (rule S20); `_export` names the first step of a tool of rule S18; `_stop` marks an app tool that stops when asked
//! (rule M17: a cancelled call, or wait_for_job with `cancel`).

use crate::text::{len, quote};
use serde_json::{Map, Value, json};

pub const JOB_WAIT_S: i64 = 45; // S17: wait_for_job waits at most this long
pub const MAX_ERRORS: usize = 20;

const DAZ: &str = include_str!("../../../spec/tools-daz.json");
const BLENDER: &str = include_str!("../../../spec/tools-blender.json");

/// The Daz server's guides (rule S23), in the order they are listed.
const DAZ_SKILLS: [&str; 3] = [
    include_str!("../../../spec/skills/blender-round-trip/SKILL.md"),
    include_str!("../../../spec/skills/light-and-render/SKILL.md"),
    include_str!("../../../spec/skills/dress-and-pose/SKILL.md"),
];

/// One guide: a SKILL.md without other files, its front matter `name` and `description` alone.
pub struct Skill {
    pub uri: String,
    name: &'static str,
    description: &'static str,
    pub text: &'static str,
}

impl Skill {
    fn new(text: &'static str) -> Skill {
        let field = |key: &str| {
            let line = text.lines().skip(1).take_while(|l| *l != "---").find_map(|l| l.strip_prefix(key)?.strip_prefix(": "));
            line.expect("spec/skills/<name>/SKILL.md starts with its name and description")
        };
        let name = field("name");
        Skill { uri: format!("skill://{name}/SKILL.md"), name, description: field("description"), text }
    }

    /// Its entry in skills/list and skills/get.
    pub fn entry(&self) -> Value {
        json!({"uri": self.uri, "frontmatter": {"name": self.name, "description": self.description},
               "resources": [{"uri": self.uri, "digest": format!("sha256:{}", sha256::hex(self.text.as_bytes())),
                              "size": self.text.len()}]})
    }

    /// Its file in resources/list.
    pub fn resource(&self) -> Value {
        json!({"uri": self.uri, "name": self.name, "description": self.description, "mimeType": SKILL_TYPE,
               "size": self.text.len()})
    }
}

pub const SKILL_TYPE: &str = "text/markdown";

pub fn skills(app: &str) -> Vec<Skill> {
    if app == "daz" { DAZ_SKILLS.into_iter().map(Skill::new).collect() } else { Vec::new() }
}

fn file(app: &str) -> Value {
    let text = if app == "daz" { DAZ } else { BLENDER };
    serde_json::from_str(text).expect("spec/tools-<app>.json is valid JSON")
}

/// The tool definitions of the server for `app`, in a fixed order, with our "_" keys.
pub fn tools(app: &str) -> Vec<Value> {
    file(app)["tools"].as_array().cloned().unwrap_or_default()
}

/// The server's MCP `instructions` (rule S9).
pub fn instructions(app: &str) -> String {
    file(app)["instructions"].as_str().unwrap_or_default().to_string()
}

/// The definition as tools/list sends it: without our "_" keys (MCP's `_meta` stays). A tool's title is sent once: at
/// the top level, or in `annotations` for 2025-03-26 clients (rule S9).
pub fn public(definition: &Value, legacy_version: Option<&str>) -> Value {
    let mut out = Map::new();
    for (k, v) in definition.as_object().into_iter().flatten() {
        if !k.starts_with('_') || k == "_meta" {
            out.insert(k.clone(), v.clone());
        }
    }
    if legacy_version == Some("2025-03-26") {
        out.shift_remove("title");
    } else if let Some(Value::Object(a)) = out.get_mut("annotations") {
        a.shift_remove("title");
    }
    Value::Object(out)
}

// ---------------------------------------------------------------- argument checks

fn is_type(kind: &str, v: &Value) -> Option<bool> {
    Some(match kind {
        "string" => v.is_string(),
        "integer" => v.is_i64() || v.is_u64(),
        "number" => v.is_number(),
        "boolean" => v.is_boolean(),
        "object" => v.is_object(),
        "array" => v.is_array(),
        "null" => v.is_null(),
        _ => return None,
    })
}

/// Python's `==` between JSON values: numbers by value (and True == 1), the rest structurally.
fn py_eq(a: &Value, b: &Value) -> bool {
    let num = |v: &Value| match v {
        Value::Number(n) => n.as_f64(),
        Value::Bool(b) => Some(if *b { 1.0 } else { 0.0 }),
        _ => None,
    };
    match (a, b) {
        (Value::Number(_) | Value::Bool(_), Value::Number(_) | Value::Bool(_)) => {
            if let (Value::Number(x), Value::Number(y)) = (a, b)
                && let (Some(i), Some(j)) = (x.as_i64(), y.as_i64())
            {
                return i == j;
            }
            num(a) == num(b)
        }
        (Value::Array(x), Value::Array(y)) => x.len() == y.len() && x.iter().zip(y).all(|(p, q)| py_eq(p, q)),
        (Value::Object(x), Value::Object(y)) => {
            x.len() == y.len() && x.iter().all(|(k, v)| y.get(k).is_some_and(|w| py_eq(v, w)))
        }
        _ => a == b,
    }
}

/// `a < b` for JSON numbers.
fn less(a: &serde_json::Number, b: &serde_json::Number) -> bool {
    match (a.as_i64(), b.as_i64()) {
        (Some(i), Some(j)) => i < j,
        _ => a.as_f64().unwrap_or(f64::NAN) < b.as_f64().unwrap_or(f64::NAN),
    }
}

/// Problems with `arguments` against the subset of JSON Schema our tools use; empty when valid. Nested values are
/// named like 'changes[0].node', and all of them after `prefix` ('export.').
pub fn check_arguments(schema: &Value, arguments: &Value, prefix: &str) -> Vec<String> {
    let Some(map) = arguments.as_object() else {
        return vec!["arguments must be an object".to_string()];
    };
    let mut errors = Vec::new();
    check_object(schema, map, prefix, &mut errors);
    errors.truncate(MAX_ERRORS);
    errors
}

/// check_arguments, and for a tool of rule S18 its `export` group against the first step's own schema.
pub fn check_call(definition: &Value, arguments: &Value, tools: &[Value]) -> Vec<String> {
    let mut problems = check_arguments(&definition["inputSchema"], arguments, "");
    if let Some(first) = definition.get("_export").and_then(Value::as_str)
        && let Some(map) = arguments.as_object()
    {
        let export = map.get("export").cloned().unwrap_or_else(|| Value::Object(Map::new()));
        if export.is_object()
            && let Some(def) = tools.iter().find(|t| t["name"] == first)
        {
            problems.extend(check_arguments(&def["inputSchema"], &export, "export."));
        }
    }
    problems.truncate(MAX_ERRORS);
    problems
}

fn check_object(schema: &Value, value: &Map<String, Value>, path: &str, errors: &mut Vec<String>) {
    let props = schema.get("properties").and_then(Value::as_object);
    for name in schema.get("required").and_then(Value::as_array).into_iter().flatten() {
        if let Some(name) = name.as_str()
            && !value.contains_key(name)
        {
            errors.push(format!("missing argument {}", quote(&format!("{path}{name}"))));
        }
    }
    for (name, item) in value {
        let Some(spec) = props.and_then(|p| p.get(name)) else {
            if schema.get("additionalProperties") == Some(&Value::Bool(false)) {
                errors.push(format!("unknown argument {}", quote(&format!("{path}{name}"))));
            }
            continue;
        };
        check_value(spec, item, &format!("{path}{name}"), errors);
    }
}

fn check_value(spec: &Value, value: &Value, place: &str, errors: &mut Vec<String>) {
    let at = quote(place);
    let kinds: Vec<&str> = match spec.get("type") {
        Some(Value::Array(k)) => k.iter().filter_map(Value::as_str).collect(),
        Some(Value::String(k)) if !k.is_empty() => vec![k.as_str()],
        _ => vec![],
    };
    if !kinds.is_empty() && !kinds.iter().any(|k| is_type(k, value) == Some(true)) {
        errors.push(format!("argument {at} must be a {}", kinds.join(" or ")));
        return;
    }
    if let Some(Value::Array(choices)) = spec.get("enum")
        && !choices.iter().any(|c| py_eq(c, value))
    {
        errors.push(format!("argument {at} must be one of {}", spec["enum"]));
    }
    if let Value::Number(n) = value {
        if let Some(Value::Number(m)) = spec.get("minimum")
            && less(n, m)
        {
            errors.push(format!("argument {at} must be at least {}", m));
        }
        if let Some(Value::Number(m)) = spec.get("exclusiveMinimum")
            && !less(m, n)
        {
            errors.push(format!("argument {at} must be more than {}", m));
        }
        if let Some(Value::Number(m)) = spec.get("maximum")
            && less(m, n)
        {
            errors.push(format!("argument {at} must be at most {}", m));
        }
    }
    if let Value::String(s) = value {
        let n = len(s) as u64;
        if spec.get("minLength").and_then(Value::as_u64).is_some_and(|m| n < m) {
            errors.push(format!("argument {at} must have at least {} characters", spec["minLength"]));
        }
        if spec.get("maxLength").and_then(Value::as_u64).is_some_and(|m| n > m) {
            errors.push(format!("argument {at} must have at most {} characters", spec["maxLength"]));
        } else if let Some(pattern) = spec.get("pattern").and_then(Value::as_str)
            && !search(pattern, s)
        {
            errors.push(format!("argument {at} must match {pattern}"));
        }
    }
    if let Value::Array(items) = value {
        let n = items.len() as u64;
        if spec.get("minItems").and_then(Value::as_u64).is_some_and(|m| n < m) {
            errors.push(format!("argument {at} must have at least {} items", spec["minItems"]));
        }
        if spec.get("maxItems").and_then(Value::as_u64).is_some_and(|m| n > m) {
            errors.push(format!("argument {at} must have at most {} items", spec["maxItems"]));
        } else if let Some(inner) = spec.get("items") {
            for (i, item) in items.iter().enumerate() {
                check_value(inner, item, &format!("{place}[{i}]"), errors);
            }
        }
    }
    if let Value::Object(map) = value
        && (spec.get("properties").is_some() || spec.get("required").is_some())
    {
        check_object(spec, map, &format!("{place}."), errors);
    }
}

// ---------------------------------------------------------------- patterns

/// One element of a pattern: what it matches and how often.
struct Atom {
    set: Vec<(char, char)>,
    any: bool,
    negated: bool,
    min: usize,
    max: usize,
}

impl Atom {
    fn matches(&self, c: char) -> bool {
        if self.any {
            return c != '\n';
        }
        self.set.iter().any(|(lo, hi)| *lo <= c && c <= *hi) != self.negated
    }
}

/// A pattern of the subset our schemas use: `^`, `$`, literal characters, `.`, `\d`, `\w`, `\s`, escaped
/// punctuation, classes `[a-z...]` (negated with `^`) and the quantifiers `?`, `*`, `+`, `{n}`, `{n,}`, `{n,m}`.
/// None for anything else (alternation, groups): such a pattern is not ours to check.
fn compile(pattern: &str) -> Option<(bool, Vec<Atom>, bool)> {
    let chars: Vec<char> = pattern.chars().collect();
    let mut i = 0;
    let start = chars.first() == Some(&'^');
    if start {
        i = 1;
    }
    let mut end = false;
    let mut atoms = Vec::new();
    let class = |c: char| -> Option<Vec<(char, char)>> {
        Some(match c {
            'd' => vec![('0', '9')],
            'w' => vec![('a', 'z'), ('A', 'Z'), ('0', '9'), ('_', '_')],
            's' => vec![(' ', ' '), ('\t', '\r')],
            _ => return None,
        })
    };
    while i < chars.len() {
        let c = chars[i];
        let mut atom = Atom { set: vec![], any: false, negated: false, min: 1, max: 1 };
        match c {
            '$' if i == chars.len() - 1 => {
                end = true;
                i += 1;
                continue;
            }
            '.' => atom.any = true,
            '\\' => {
                i += 1;
                let e = *chars.get(i)?;
                match class(e) {
                    Some(set) => atom.set = set,
                    None if e.is_ascii_punctuation() => atom.set = vec![(e, e)],
                    None => return None,
                }
            }
            '[' => {
                i += 1;
                if chars.get(i) == Some(&'^') {
                    atom.negated = true;
                    i += 1;
                }
                while *chars.get(i)? != ']' {
                    let mut lo = chars[i];
                    if lo == '\\' {
                        i += 1;
                        let e = *chars.get(i)?;
                        if let Some(set) = class(e) {
                            atom.set.extend(set);
                            i += 1;
                            continue;
                        }
                        lo = e;
                    }
                    if chars.get(i + 1) == Some(&'-') && chars.get(i + 2).is_some_and(|h| *h != ']') {
                        atom.set.push((lo, chars[i + 2]));
                        i += 3;
                    } else {
                        atom.set.push((lo, lo));
                        i += 1;
                    }
                }
            }
            '(' | ')' | '|' | '^' | '$' | '*' | '+' | '?' | '{' => return None,
            c => atom.set = vec![(c, c)],
        }
        i += 1;
        match chars.get(i) {
            Some('?') => (atom.min, atom.max, i) = (0, 1, i + 1),
            Some('*') => (atom.min, atom.max, i) = (0, usize::MAX, i + 1),
            Some('+') => (atom.min, atom.max, i) = (1, usize::MAX, i + 1),
            Some('{') => {
                let close = chars[i..].iter().position(|c| *c == '}')? + i;
                let inner: String = chars[i + 1..close].iter().collect();
                let (lo, hi) = match inner.split_once(',') {
                    Some((lo, "")) => (lo.parse().ok()?, usize::MAX),
                    Some((lo, hi)) => (lo.parse().ok()?, hi.parse().ok()?),
                    None => (inner.parse().ok()?, inner.parse().ok()?),
                };
                (atom.min, atom.max, i) = (lo, hi, close + 1);
            }
            _ => {}
        }
        atoms.push(atom);
    }
    Some((start, atoms, end))
}

fn match_here(atoms: &[Atom], text: &[char], end: bool) -> bool {
    let Some((atom, rest)) = atoms.split_first() else {
        // Python's `$` also matches just before a final newline
        return !end || text.is_empty() || text == ['\n'];
    };
    let mut count = 0;
    while count < atom.max && count < text.len() && atom.matches(text[count]) {
        count += 1;
    }
    loop {
        if count >= atom.min && match_here(rest, &text[count..], end) {
            return true;
        }
        if count == 0 || count <= atom.min {
            return false;
        }
        count -= 1;
    }
}

/// `re.search(pattern, text) is not None` for the patterns `compile` understands; true (no check) for others.
pub fn search(pattern: &str, text: &str) -> bool {
    let Some((start, atoms, end)) = compile(pattern) else {
        return true;
    };
    let chars: Vec<char> = text.chars().collect();
    if start {
        return match_here(&atoms, &chars, end);
    }
    (0..=chars.len()).any(|i| match_here(&atoms, &chars[i..], end))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn colour_pattern() {
        let p = "^#[0-9a-fA-F]{6}$";
        assert!(search(p, "#a0B9fF") && search(p, "#a0B9fF\n"));
        assert!(!search(p, "#a0B9f") && !search(p, "#a0B9fF0") && !search(p, " #a0B9fF") && !search(p, "#a0B9fG"));
        assert!(search("b+c?$", "abbb") && !search("^x*y", "xxz"));
    }

    #[test]
    fn errors_quote_names_as_json() {
        let schema = json!({"type": "object", "properties": {
            "n": {"type": "integer", "minimum": 1, "maximum": 5},
            "f": {"type": "number", "exclusiveMinimum": 0.5},
            "e": {"enum": [512, 1024]},
            "s": {"type": "string", "maxLength": 3},
            "c": {"type": ["array", "string"], "minItems": 3, "items": {"type": "number", "minimum": 0}, "pattern": "^#[0-9a-fA-F]{6}$"},
            "o": {"type": "object", "properties": {"x": {"type": "boolean"}}, "required": ["x"]}},
            "required": ["n"], "additionalProperties": false});
        let got = check_arguments(
            &schema,
            &json!({"f": 0.5, "e": 512.0, "s": "abcd", "c": [1, -1], "o": {"y": 1}, "z": 1}),
            "",
        );
        assert_eq!(
            got,
            vec![
                "missing argument \"n\"",
                "argument \"f\" must be more than 0.5",
                "argument \"s\" must have at most 3 characters",
                "argument \"c\" must have at least 3 items",
                "argument \"c[1]\" must be at least 0",
                "missing argument \"o.x\"",
                "unknown argument \"z\"",
            ]
        );
        assert_eq!(
            check_arguments(&schema, &json!({"n": true, "e": 3}), "export."),
            vec!["argument \"export.n\" must be a integer", "argument \"export.e\" must be one of [512,1024]",]
        );
        assert_eq!(check_arguments(&schema, &json!([1]), ""), vec!["arguments must be an object"]);
    }

    #[test]
    fn public_definitions() {
        let def = json!({"name": "t", "title": "T", "annotations": {"title": "T", "readOnlyHint": true},
            "_runs": "app", "_meta": {"k": true}});
        assert_eq!(
            public(&def, None),
            json!({"name": "t", "title": "T", "annotations": {"readOnlyHint": true}, "_meta": {"k": true}})
        );
        assert_eq!(
            public(&def, Some("2025-03-26")),
            json!({"name": "t", "annotations": {"title": "T", "readOnlyHint": true}, "_meta": {"k": true}})
        );
        assert_eq!(tools("daz").len(), 24);
        assert_eq!(tools("blender").len(), 26);
    }
}
