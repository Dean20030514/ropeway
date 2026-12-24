// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! spec/FORMAT.md record tables and `schema::RECORDS` must say the same thing. (was tests/test_spec_sync.py)

use dbb_format::schema;
use dbb_format::text::{self, repr_str};
use std::collections::BTreeSet;
use std::path::Path;

/// (type, required, values) of a field
type Row = (String, String, Vec<String>);

/// A Python dict: keys in insertion order, a key set again keeps its place
#[derive(Clone, Debug)]
struct Ordered<V>(Vec<(String, V)>);

impl<V> Ordered<V> {
    fn new() -> Ordered<V> {
        Ordered(Vec::new())
    }

    fn get(&self, key: &str) -> Option<&V> {
        self.0.iter().find(|(k, _)| k == key).map(|(_, v)| v)
    }

    fn get_mut(&mut self, key: &str) -> Option<&mut V> {
        self.0.iter_mut().find(|(k, _)| k == key).map(|(_, v)| v)
    }

    /// `d[key] = value`
    fn insert(&mut self, key: String, value: V) {
        match self.get_mut(&key) {
            Some(slot) => *slot = value,
            None => self.0.push((key, value)),
        }
    }

    /// `d.pop(key)` (KeyError when missing)
    #[track_caller]
    fn pop(&mut self, key: &str) -> V {
        let i = self.0.iter().position(|(k, _)| k == key).unwrap_or_else(|| panic!("KeyError: {key:?}"));
        self.0.remove(i).1
    }

    fn keys(&self) -> Vec<&str> {
        self.0.iter().map(|(k, _)| k.as_str()).collect()
    }
}

/// {record: {field: (type, required, values)}}
type Tables = Ordered<Ordered<Row>>;

fn spec_path() -> std::path::PathBuf {
    Path::new(env!("CARGO_MANIFEST_DIR")).join("../../spec/FORMAT.md")
}

/// `re.split(r"(?<!\\)\|", s)`: `s` split at every '|' that does not follow a '\'
fn cell_split(s: &str) -> Vec<&str> {
    let mut out = Vec::new();
    let mut start = 0;
    let mut prev = None;
    for (i, c) in s.char_indices() {
        if c == '|' && prev != Some('\\') {
            out.push(&s[start..i]);
            start = i + 1;
        }
        prev = Some(c);
    }
    out.push(&s[start..]);
    out
}

/// {record: {field: (type, required, values)}} from the '### <Record>' tables under '## Records'.
fn parse_spec(spec: &str) -> Tables {
    let mut records = Tables::new();
    let mut in_records = false;
    let mut current: Option<String> = None;
    for line in text::splitlines(spec) {
        if line.starts_with("## ") {
            in_records = text::strip(line) == "## Records";
            current = None;
            continue;
        }
        if !in_records {
            continue;
        }
        if let Some(rest) = line.strip_prefix("### ") {
            let name = text::strip(rest).to_string();
            records.insert(name.clone(), Ordered::new());
            current = Some(name);
            continue;
        }
        let Some(record) = &current else { continue };
        if !line.starts_with('|') {
            continue;
        }
        let parts = cell_split(text::strip(line));
        let inner = if parts.len() >= 2 { &parts[1..parts.len() - 1] } else { &[][..] };
        let cells: Vec<String> = inner.iter().map(|c| text::strip(c).replace("\\|", "|")).collect();
        if cells[0] == "Field" || cells[0].chars().all(|c| c == '-') {
            continue;
        }
        let field = cells[0].trim_matches('`').to_string();
        let values = if cells[3].is_empty() {
            Vec::new()
        } else {
            cells[3].split(',').map(|v| text::strip(v).trim_matches('`').to_string()).collect()
        };
        let entry = (cells[1].clone(), cells[2].clone(), values);
        records.get_mut(record).expect("the current record").insert(field, entry);
    }
    records
}

/// `schema::RECORDS` as tables. A name listed twice stays twice (a Python dict could not hold it twice), so it shows
/// up as a difference in field order.
fn schema_as_tables() -> Tables {
    let mut tables = Ordered(Vec::new());
    for (record, fields) in schema::RECORDS {
        let rows = fields
            .iter()
            .map(|f| {
                let values = f.values.iter().map(|v| v.to_string()).collect();
                (f.name.to_string(), (f.type_.to_string(), f.required.name().to_string(), values))
            })
            .collect();
        tables.0.push((record.to_string(), Ordered(rows)));
    }
    tables
}

/// `repr()` of a row or None
fn row_repr(row: Option<&Row>) -> String {
    let Some((type_, required, values)) = row else { return "None".into() };
    let values: Vec<String> = values.iter().map(|v| repr_str(v)).collect();
    let values = match values.len() {
        1 => format!("({},)", values[0]),
        _ => format!("({})", values.join(", ")),
    };
    format!("({}, {}, {values})", repr_str(type_), repr_str(required))
}

fn differences(spec: &Tables, code: &Tables) -> Vec<String> {
    let mut out = Vec::new();
    let records: BTreeSet<&str> = spec.keys().into_iter().chain(code.keys()).collect();
    for r in records {
        let Some(c) = code.get(r) else {
            out.push(format!("record {r} only in FORMAT.md"));
            continue;
        };
        let Some(s) = spec.get(r) else {
            out.push(format!("record {r} only in schema.rs"));
            continue;
        };
        let fields: BTreeSet<&str> = s.keys().into_iter().chain(c.keys()).collect();
        for f in fields {
            if s.get(f) != c.get(f) {
                out.push(format!("{r}.{f}: FORMAT.md {} vs schema.rs {}", row_repr(s.get(f)), row_repr(c.get(f))));
            }
        }
        if s.keys() != c.keys() {
            out.push(format!("{r}: field order differs"));
        }
    }
    out
}

/// SpecSyncTest.setUp
fn spec() -> Tables {
    let path = spec_path();
    parse_spec(&std::fs::read_to_string(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display())))
}

/// tests/_support.py's strip_type: (kind, inner) for walking: "record", "array", "map" or "base"
fn strip_type(type_: &str) -> (&'static str, &str) {
    let type_ = type_.strip_suffix("|null").unwrap_or(type_);
    // `s[:-1]`
    let drop_last = |s: &str| s.char_indices().next_back().map_or(0, |(i, _)| i);
    if let Some(rest) = type_.strip_prefix("array<") {
        return ("array", &rest[..drop_last(rest)]);
    }
    if let Some(rest) = type_.strip_prefix("map<") {
        return ("map", &rest[..drop_last(rest)]);
    }
    if in_records(type_) {
        return ("record", type_);
    }
    ("base", type_)
}

/// `name in schema.RECORDS`
fn in_records(name: &str) -> bool {
    schema::RECORDS.iter().any(|(r, _)| *r == name)
}

/// A row of the tables
fn row(type_: &str, required: &str, values: &[&str]) -> Row {
    (type_.into(), required.into(), values.iter().map(|v| v.to_string()).collect())
}

#[test]
fn tables_match_schema() {
    assert_eq!(differences(&spec(), &schema_as_tables()), Vec::<String>::new());
}

#[test]
fn every_type_is_known() {
    for (record, fields) in schema::RECORDS {
        for field in fields.iter() {
            let mut type_ = field.type_;
            let inner = loop {
                let (kind, inner) = strip_type(type_);
                if kind == "array" || kind == "map" {
                    type_ = inner;
                    continue;
                }
                break inner;
            };
            let known = in_records(inner) || schema::BASE_TYPES.contains(&inner);
            assert!(known, "{record}.{}: unknown type {}", field.name, field.type_);
            assert!(["yes", "no", "figure"].contains(&field.required.name()), "{record}.{}", field.name);
        }
    }
}

#[test]
fn comparator_sees_a_change() {
    // guard for the guard: a changed, removed or added field must show up as a difference
    let spec = spec();
    let code = schema_as_tables();
    let mutations: [(&str, fn(&mut Tables)); 4] = [
        ("Mesh: pop vertex_count", |c| {
            c.get_mut("Mesh").expect("Mesh").pop("vertex_count");
        }),
        ("Bone: set rotation_order", |c| {
            c.get_mut("Bone").expect("Bone").insert("rotation_order".into(), row("string", "yes", &["XYZ"]));
        }),
        ("Morph: set extra", |c| c.get_mut("Morph").expect("Morph").insert("extra".into(), row("number", "no", &[]))),
        ("pop Skin", |c| {
            c.pop("Skin");
        }),
    ];
    for (what, mutate) in mutations {
        let mut changed = code.clone();
        mutate(&mut changed);
        assert_ne!(differences(&spec, &changed), Vec::<String>::new(), "{what}");
    }
}
