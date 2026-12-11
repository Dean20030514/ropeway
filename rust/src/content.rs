// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Searching Daz Studio's content directories for .duf files (protocol/SPEC.md rule S15).
//!
//! The server does this itself, not Daz Studio: walking a library of tens of thousands of files would hold Daz
//! Studio's main thread. File names are matched first; only the files that match are opened, to read the DSON
//! `asset_info.type` from their first bytes (a .duf may be gzipped). Nothing here writes into the content directories:
//! they are the user's licensed content.

use serde_json::{Map, Value, json};
use std::collections::HashMap;
use std::fs;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock};
use std::time::Instant;

pub const INDEX_TTL_S: f64 = 600.0; // a library changes when the user installs something
pub const MAX_HEADERS: usize = 400; // files opened per search to read their type, at most
const HEAD_BYTES: usize = 16384;
const SKIP_TOP: [&str; 2] = ["data", "runtime"]; // Daz Studio's own data files and Poser's runtime

/// The kinds the tool offers, by the DSON asset types they cover (measured on a 23,594-file library, 2026-12-05).
const KINDS: [(&str, &[&str]); 10] = [
    ("character", &["character", "figure"]),
    ("wearable", &["wearable"]),
    ("prop", &["scene_subset", "prop"]),
    ("scene", &["scene"]),
    ("pose", &["preset_pose", "preset_hierarchical_pose"]),
    ("material", &["preset_material", "preset_shader", "preset_hierarchical_material", "preset_layered_image"]),
    ("shape", &["preset_shape"]),
    ("camera", &["preset_camera"]),
    ("light", &["preset_light"]),
    ("render_settings", &["preset_render_settings"]),
];

/// The tool's kind for a DSON asset type: one of KINDS, "other", or None when the file says nothing.
pub fn kind_of(asset_type: Option<&str>) -> Option<&'static str> {
    let t = asset_type.filter(|t| !t.is_empty())?;
    Some(KINDS.iter().find(|(_, types)| types.contains(&t)).map(|(k, _)| *k).unwrap_or("other"))
}

fn is_space(b: u8) -> bool {
    matches!(b, b' ' | b'\t' | b'\n' | b'\r' | 0x0b | 0x0c)
}

fn skip_space(head: &[u8], mut i: usize) -> usize {
    while i < head.len() && is_space(head[i]) {
        i += 1;
    }
    i
}

/// After `i`: `\s*<byte>\s*`, giving the position after it.
fn punct(head: &[u8], i: usize, byte: u8) -> Option<usize> {
    let i = skip_space(head, i);
    (head.get(i) == Some(&byte)).then(|| skip_space(head, i + 1))
}

fn find(head: &[u8], from: usize, needle: &[u8]) -> Option<usize> {
    head.get(from..)?.windows(needle.len()).position(|w| w == needle).map(|p| p + from)
}

/// `"asset_info"\s*:\s*\{.*?"type"\s*:\s*"([^"]{0,80})"` searched as Python's `re` does (re.S): the first
/// "asset_info" that has a matching "type" after it, the first such "type".
fn type_in(head: &[u8]) -> Option<String> {
    let mut from = 0;
    while let Some(at) = find(head, from, b"\"asset_info\"") {
        from = at + 1;
        let Some(after) = punct(head, at + 12, b':') else { continue };
        if head.get(after) != Some(&b'{') {
            continue;
        }
        let mut t = after + 1;
        while let Some(k) = find(head, t, b"\"type\"") {
            t = k + 1;
            let Some(v) = punct(head, k + 6, b':') else { continue };
            if head.get(v) != Some(&b'"') {
                continue;
            }
            let start = v + 1;
            let Some(len) = head[start..].iter().position(|b| *b == b'"') else { continue };
            if len <= 80 {
                return Some(String::from_utf8_lossy(&head[start..start + len]).into_owned());
            }
        }
    }
    None
}

/// The `asset_info.type` of the .duf at `path` (plain or gzipped), or None.
pub fn read_type(path: &Path) -> Option<String> {
    let mut file = fs::File::open(path).ok()?;
    let mut head = vec![0u8; HEAD_BYTES];
    let mut n = 0;
    while n < HEAD_BYTES {
        match file.read(&mut head[n..]) {
            Ok(0) => break,
            Ok(k) => n += k,
            Err(_) => return None,
        }
    }
    head.truncate(n);
    if head.starts_with(b"\x1f\x8b") {
        let mut out = Vec::new();
        let mut decoder = flate2::read::GzDecoder::new(&head[..]);
        let mut buf = [0u8; 4096];
        // as zlib with a length limit: a cut stream yields its start (the missing trailer is not an error), a corrupt
        // header or deflate stream says nothing
        loop {
            match decoder.read(&mut buf) {
                Ok(0) => break,
                Ok(k) => {
                    out.extend_from_slice(&buf[..k]);
                    if out.len() >= HEAD_BYTES {
                        break;
                    }
                }
                Err(e) if e.kind() == std::io::ErrorKind::UnexpectedEof => break,
                Err(_) => return None,
            }
        }
        out.truncate(HEAD_BYTES);
        head = out;
    }
    head.truncate(8192);
    type_in(&head)
}

fn sorted_names(dir: &Path) -> (Vec<String>, Vec<String>) {
    let mut dirs = Vec::new();
    let mut files = Vec::new();
    if let Ok(entries) = fs::read_dir(dir) {
        for e in entries.flatten() {
            let Ok(name) = e.file_name().into_string() else { continue };
            // os.walk: a directory is what follows links to one; symbolic links themselves are not walked into, but
            // junctions are (os.path.islink is false for them; Rust's is_symlink() is true for both)
            let is_link = crate::win::reparse_tag(&e.path()) == Some(crate::win::IO_REPARSE_TAG_SYMLINK);
            if e.path().is_dir() {
                if !is_link {
                    dirs.push(name);
                }
            } else {
                files.push(name);
            }
        }
    }
    dirs.sort();
    files.sort();
    (dirs, files)
}

fn walk_into(base: &Path, rel: &str, out: &mut Vec<String>) {
    let (dirs, files) = sorted_names(&base.join(rel.trim_start_matches('/')));
    out.extend(files.iter().filter(|f| f.to_lowercase().ends_with(".duf")).map(|f| format!("/{rel}/{f}")));
    for d in dirs.iter().filter(|d| !d.starts_with('.')) {
        walk_into(base, &format!("{rel}/{d}"), out);
    }
}

/// Relative paths ("/People/Genesis 9/Genesis 9.duf") of the user-facing .duf files under `directory`.
pub fn walk(directory: &Path) -> Vec<String> {
    let mut out = Vec::new();
    let Ok(entries) = fs::read_dir(directory) else {
        return out;
    };
    // the top level in the order the file system lists it, as os.scandir; below it sorted, as the Python walk
    let tops: Vec<String> = entries
        .flatten()
        .filter(|e| e.path().is_dir())
        .filter_map(|e| e.file_name().into_string().ok())
        .filter(|n| !SKIP_TOP.contains(&n.to_lowercase().as_str()) && !n.starts_with('.'))
        .collect();
    for top in tops {
        walk_into(directory, &top, &mut out);
    }
    out
}

struct Entry {
    dir: usize,
    rel: String,
    lower: String,
    name: String,
}

#[derive(Default)]
struct State {
    key: Option<Vec<String>>,
    built: Option<f64>,
    files: Vec<Entry>,
    types: HashMap<PathBuf, Option<String>>,
}

/// Seconds on a monotonic clock, as Python's time.monotonic.
fn monotonic() -> f64 {
    static START: OnceLock<Instant> = OnceLock::new();
    START.get_or_init(Instant::now).elapsed().as_secs_f64()
}

/// The .duf files of a set of content directories, rebuilt when older than `ttl_s`. Thread safe.
pub struct Index {
    state: Mutex<State>,
    ttl_s: f64,
    max_headers: usize,
    clock: Box<dyn Fn() -> f64 + Send + Sync>,
}

impl Default for Index {
    fn default() -> Self {
        Index { state: Mutex::default(), ttl_s: INDEX_TTL_S, max_headers: MAX_HEADERS, clock: Box::new(monotonic) }
    }
}

impl Index {
    fn asset_type(&self, path: &Path) -> Option<String> {
        if let Some(t) = self.state.lock().unwrap().types.get(path) {
            return t.clone();
        }
        let found = read_type(path);
        self.state.lock().unwrap().types.insert(path.to_path_buf(), found.clone());
        found
    }

    /// Files whose relative path holds every word of `query` (case-insensitive), best first: more words in the file
    /// name, then shorter paths. With `kind`, only files of that kind (their type is read from them).
    pub fn search(
        &self,
        directories: &[String],
        query: &str,
        kind: Option<&str>,
        max_results: usize,
    ) -> Map<String, Value> {
        let words: Vec<String> = query.to_lowercase().split_whitespace().map(str::to_string).collect();
        let (hits, total): (Vec<(usize, String)>, usize) = {
            let mut st = self.state.lock().unwrap();
            let key = directories.to_vec();
            let now = (self.clock)();
            let stale = st.built.is_none_or(|b| now - b > self.ttl_s);
            if st.key.as_ref() != Some(&key) || stale {
                let mut files = Vec::new();
                for (i, d) in directories.iter().enumerate() {
                    for rel in walk(Path::new(d)) {
                        let lower = rel.to_lowercase();
                        let name = lower.rsplit('/').next().unwrap_or_default().to_string();
                        files.push(Entry { dir: i, rel, lower, name });
                    }
                }
                *st = State { key: Some(key), built: Some(now), files, types: HashMap::new() };
            }
            let mut hits: Vec<&Entry> =
                st.files.iter().filter(|f| words.iter().all(|w| f.lower.contains(w.as_str()))).collect();
            hits.sort_by(|a, b| {
                let score = |f: &Entry| words.iter().filter(|w| f.name.contains(w.as_str())).count();
                score(b)
                    .cmp(&score(a))
                    .then(a.rel.chars().count().cmp(&b.rel.chars().count()))
                    .then(a.lower.cmp(&b.lower))
            });
            (hits.iter().map(|f| (f.dir, f.rel.clone())).collect(), st.files.len())
        };
        let mut results = Vec::new();
        let mut opened = 0;
        for (i, rel) in &hits {
            if results.len() >= max_results || opened >= self.max_headers {
                break;
            }
            let path = Path::new(&directories[*i]).join(rel.trim_start_matches('/'));
            opened += 1;
            let asset_type = self.asset_type(&path);
            let k = kind_of(asset_type.as_deref());
            if kind.is_some() && k != kind {
                continue;
            }
            // rule S20: the asset type only when the kind does not name it, the directory only when there are several
            let mut row = Map::new();
            row.insert("path".into(), json!(rel));
            row.insert("kind".into(), json!(k));
            if matches!(k, None | Some("other")) {
                row.insert("type".into(), json!(asset_type));
            }
            if directories.len() > 1 {
                row.insert("directory".into(), json!(i));
            }
            results.push(Value::Object(row));
        }
        let mut out = Map::new();
        out.insert("files_indexed".into(), json!(total));
        out.insert("matched".into(), json!(hits.len()));
        out.insert("opened".into(), json!(opened));
        out.insert("results".into(), Value::Array(results));
        out.insert("more".into(), json!(opened < hits.len()));
        out
    }
}

const USUALLY_TRUE: [&str; 5] = ["visible", "visible_in_render", "show_viewport", "show_render", "enabled"];
const USUALLY_FALSE: [&str; 13] = [
    "selected",
    "active",
    "hidden",
    "hide",
    "hide_viewport",
    "hide_render",
    "locked",
    "alias",
    "needs_save",
    "more",
    "truncated",
    "negative",
    "use_dof",
];
const AS_IS: [&str; 3] = ["value", "default", "custom_properties"];

/// A read tool's result without what it would say by default (rule S20, src/dbmcp/pyrun.py `lean`): keys whose value
/// is null or an empty list or object, the flags at their usual value, and `<name>_total` when it equals the length of
/// the list `<name>` beside it. Lists keep every item; the keys in AS_IS keep their value untouched.
pub fn lean(value: &Value) -> Value {
    match value {
        Value::Array(items) => Value::Array(items.iter().map(lean).collect()),
        Value::Object(map) => {
            let mut out = Map::new();
            for (k, v) in map {
                if AS_IS.contains(&k.as_str()) {
                    out.insert(k.clone(), v.clone());
                    continue;
                }
                let v = lean(v);
                let empty = match &v {
                    Value::Null => true,
                    Value::Array(a) => a.is_empty(),
                    Value::Object(o) => o.is_empty(),
                    _ => false,
                };
                if empty
                    || (v == Value::Bool(true) && USUALLY_TRUE.contains(&k.as_str()))
                    || (v == Value::Bool(false) && USUALLY_FALSE.contains(&k.as_str()))
                {
                    continue;
                }
                out.insert(k.clone(), v);
            }
            let totals: Vec<String> = out.keys().filter(|k| k.ends_with("_total")).cloned().collect();
            for k in totals {
                if let Some(Value::Array(listed)) = map.get(&k[..k.len() - "_total".len()]) {
                    let n = listed.len() as f64; // Python's ==: 2 == 2.0 == 2, True == 1
                    let equal = match &out[&k] {
                        Value::Number(x) => x.as_f64() == Some(n),
                        Value::Bool(b) => f64::from(u8::from(*b)) == n,
                        _ => false,
                    };
                    if equal {
                        out.shift_remove(&k);
                    }
                }
            }
            Value::Object(out)
        }
        other => other.clone(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn junctions_are_walked_into_as_os_walk_does() {
        let lib = std::env::temp_dir().join(format!(
            "dbmcp-unit walk {}-{}",
            std::process::id(),
            crate::mailbox::random_hex(4)
        ));
        let target = lib.join("People").join("Real");
        fs::create_dir_all(&target).unwrap();
        fs::write(target.join("a.duf"), b"{}").unwrap();
        let junction = lib.join("People").join("Linked");
        let made = std::process::Command::new("cmd")
            .args(["/c", "mklink", "/J"])
            .arg(&junction)
            .arg(&target)
            .output()
            .unwrap();
        assert!(made.status.success(), "{}", String::from_utf8_lossy(&made.stderr));
        assert_eq!(walk(&lib), vec!["/People/Linked/a.duf".to_string(), "/People/Real/a.duf".to_string()]);
        fs::remove_dir(&junction).unwrap(); // the junction only, not what it points to
        fs::remove_dir_all(&lib).unwrap();
    }

    fn put(base: &Path, rel: &str, data: &[u8], gz: bool) -> PathBuf {
        let path = base.join(rel);
        fs::create_dir_all(path.parent().unwrap()).unwrap();
        fs::write(&path, if gz { gzip(data) } else { data.to_vec() }).unwrap();
        path
    }

    fn gzip(data: &[u8]) -> Vec<u8> {
        use std::io::Write;
        let mut e = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::default());
        e.write_all(data).unwrap();
        e.finish().unwrap()
    }

    fn duf(asset_type: Option<&str>, pad: usize) -> Vec<u8> {
        let info = match asset_type {
            Some(t) => json!({"id": "/x.duf", "type": t}),
            None => json!({"id": "/x.duf"}),
        };
        // letters from a pseudo-random sequence: a long filler that gzip cannot squeeze to a few bytes
        let mut x: u32 = 1;
        let filler: String = (0..pad)
            .map(|_| {
                x = x.wrapping_mul(1_103_515_245).wrapping_add(12345);
                char::from(b'a' + ((x >> 16) % 26) as u8)
            })
            .collect();
        json!({"file_version": "0.6.0.0", "asset_info": info, "filler": filler}).to_string().into_bytes()
    }

    /// A temporary library, removed when dropped.
    struct Library(PathBuf);

    impl Library {
        fn new() -> Library {
            let id = format!("dbmcp-content-{}-{}", std::process::id(), crate::mailbox::random_hex(4));
            let path = std::env::temp_dir().join(id);
            fs::create_dir_all(&path).unwrap();
            Library(path)
        }

        fn dir(&self) -> String {
            self.0.display().to_string()
        }
    }

    impl Drop for Library {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    fn paths(found: &Map<String, Value>) -> Vec<String> {
        found["results"].as_array().unwrap().iter().map(|r| r["path"].as_str().unwrap().to_string()).collect()
    }

    #[test]
    fn read_type_from_the_first_bytes() {
        // rule S15: the asset type from the first bytes, gzip or plain
        let lib = Library::new();
        let at = |rel: &str, data: &[u8], gz: bool| read_type(&put(&lib.0, rel, data, gz));
        assert_eq!(at("a.duf", &duf(Some("preset_pose"), 0), false).as_deref(), Some("preset_pose"));
        assert_eq!(at("b.duf", &duf(Some("wearable"), 0), true).as_deref(), Some("wearable"));
        assert_eq!(at("c.duf", &duf(None, 0), false), None); // no type: no kind
        assert_eq!(at("d.duf", b"\x1f\x8bnot gzip at all", false), None);
        assert_eq!(read_type(&lib.0.join("missing.duf")), None);
        let whole = gzip(&duf(Some("figure"), 200_000));
        assert!(whole.len() > 100_000);
        let cut = &whole[..3000]; // a cut gzip stream still has its head
        assert_eq!(at("e.duf", cut, false).as_deref(), Some("figure"));
        let kinds: Vec<Option<&str>> =
            [Some("preset_pose"), Some("prop"), Some("preset_puppeteer"), None].into_iter().map(kind_of).collect();
        assert_eq!(kinds, vec![Some("pose"), Some("prop"), Some("other"), None]);
    }

    #[test]
    fn walk_finds_user_facing_files() {
        // rule S15: user-facing .duf files only; Daz Studio's data and Poser's Runtime folders are left out at the top
        let lib = Library::new();
        for rel in [
            "People/Genesis 9/Genesis 9.duf",
            "People/Genesis 9/G9.DUF",
            "People/x.dsf",
            "data/a/b.duf",
            "Runtime/Libraries/c.duf",
            ".git/d.duf",
            "Props/.hidden/e.duf",
            "Props/data/f.duf",
            "top.duf",
        ] {
            put(&lib.0, rel, b"", false);
        }
        let mut found = walk(&lib.0);
        found.sort();
        assert_eq!(found, vec!["/People/Genesis 9/G9.DUF", "/People/Genesis 9/Genesis 9.duf", "/Props/data/f.duf"]);
        assert_eq!(walk(&lib.0.join("missing")), Vec::<String>::new());
    }

    #[test]
    fn search_ranks_and_reads_types_only_for_hits() {
        // rule S15: every word in the path, file-name words first, then shorter paths; types read only for hits
        let (lib, other) = (Library::new(), Library::new());
        put(&lib.0, "People/Genesis 9/Poses/Sitting/Sit 01.duf", &duf(Some("preset_pose"), 0), true);
        put(&lib.0, "People/Genesis 9/Poses/Sit.duf", &duf(Some("preset_pose"), 0), false);
        put(&lib.0, "People/Genesis 9/Genesis 9.duf", &duf(Some("figure"), 0), false);
        put(&lib.0, "People/Genesis 9/Clothing/Sit Skirt.duf", &duf(Some("wearable"), 0), false);
        put(&other.0, "Props/Chair Sit.duf", &duf(Some("prop"), 0), false);
        let both = [lib.dir(), other.dir()];
        let index = Index::default();
        let found = index.search(&both, "SIT genesis", None, 25);
        assert_eq!(
            paths(&found),
            vec![
                "/People/Genesis 9/Poses/Sit.duf",
                "/People/Genesis 9/Clothing/Sit Skirt.duf",
                "/People/Genesis 9/Poses/Sitting/Sit 01.duf"
            ]
        );
        let counts: Vec<&Value> = ["files_indexed", "matched", "opened", "more"].iter().map(|k| &found[*k]).collect();
        assert_eq!(counts, vec![&json!(5), &json!(3), &json!(3), &json!(false)]);
        // rule S20: the kind, the type only when the kind does not say it, the directory only when there are several
        let rows: Vec<Value> = found["results"]
            .as_array()
            .unwrap()
            .iter()
            .map(|r| {
                let mut r = r.as_object().unwrap().clone();
                r.shift_remove("path");
                Value::Object(r)
            })
            .collect();
        assert_eq!(
            rows,
            vec![
                json!({"kind": "pose", "directory": 0}),
                json!({"kind": "wearable", "directory": 0}),
                json!({"kind": "pose", "directory": 0})
            ]
        );
        let chairs = index.search(&both, "sit", Some("prop"), 25);
        assert_eq!(chairs["results"], json!([{"path": "/Props/Chair Sit.duf", "kind": "prop", "directory": 1}]));
        let one = [other.dir()];
        assert_eq!(
            index.search(&one, "chair", None, 25)["results"],
            json!([{"path": "/Props/Chair Sit.duf", "kind": "prop"}])
        );
        // rule S20: no type for kind character: real base figures and character presets both say character
        let g9 = index.search(&[lib.dir()], "genesis", Some("character"), 25);
        assert_eq!(g9["results"], json!([{"path": "/People/Genesis 9/Genesis 9.duf", "kind": "character"}]));
        put(&other.0, "Props/Chair Odd.duf", &duf(Some("something_new"), 0), false);
        put(&other.0, "Props/Chair None.duf", &duf(None, 0), false);
        assert_eq!(
            Index::default().search(&one, "chair odd", None, 25)["results"], // a new index: the list is kept
            json!([{"path": "/Props/Chair Odd.duf", "kind": "other", "type": "something_new"}])
        );
        assert_eq!(
            Index::default().search(&one, "chair none", None, 25)["results"],
            json!([{"path": "/Props/Chair None.duf", "kind": null, "type": null}])
        );
        let first = index.search(&both, "sit", None, 1);
        assert_eq!((first["results"].as_array().unwrap().len(), &first["more"]), (1, &json!(true)));
        assert_eq!(index.search(&[lib.dir()], "zebra", None, 25)["results"], json!([]));
        let capped = Index { max_headers: 2, ..Index::default() }; // a kind no file has: the opening stops
        let capped = capped.search(&both, "sit", Some("camera"), 25);
        assert_eq!((&capped["opened"], &capped["results"], &capped["more"]), (&json!(2), &json!([]), &json!(true)));
    }

    #[test]
    fn the_file_list_is_kept_for_its_ttl() {
        // rule S15: the file list is kept for INDEX_TTL_S per set of directories
        use std::sync::Arc;
        let now = Arc::new(Mutex::new(0.0));
        let clock = Arc::clone(&now);
        let index = Index { ttl_s: 600.0, clock: Box::new(move || *clock.lock().unwrap()), ..Index::default() };
        let (lib, other) = (Library::new(), Library::new());
        let indexed = |dirs: &[String], query: &str| index.search(dirs, query, None, 25)["files_indexed"].clone();
        put(&lib.0, "a.duf", b"", false);
        put(&lib.0, "A/a.duf", b"", false);
        assert_eq!(indexed(&[lib.dir()], "a"), json!(1));
        put(&lib.0, "A/b.duf", b"", false);
        *now.lock().unwrap() = 599.0;
        assert_eq!(indexed(&[lib.dir()], "a"), json!(1));
        *now.lock().unwrap() = 601.0;
        assert_eq!(indexed(&[lib.dir()], "a"), json!(2));
        assert_eq!(indexed(&[lib.dir(), other.dir()], "a"), json!(2)); // new directories: rebuilt
        put(&other.0, "B/c.duf", b"", false);
        assert_eq!(indexed(&[other.dir()], "c"), json!(1));
    }

    #[test]
    fn search_content_offers_these_kinds() {
        // rule S15: the kinds search_content's schema offers (src/dbmcp/catalog.py CONTENT_KINDS) are KINDS and other
        let tools: Value = serde_json::from_str(include_str!("../../protocol/tools-daz.json")).unwrap();
        let search = tools["tools"].as_array().unwrap().iter().find(|t| t["name"] == "search_content").unwrap();
        let mut kinds: Vec<&str> = KINDS.iter().map(|(k, _)| *k).collect();
        kinds.sort();
        kinds.push("other");
        assert_eq!(search["inputSchema"]["properties"]["kind"]["enum"], json!(kinds));
    }

    #[test]
    fn asset_types() {
        assert_eq!(type_in(br#"{"asset_info" : { "id": "/x", "type" : "preset_pose"}}"#), Some("preset_pose".into()));
        assert_eq!(type_in(br#"{"asset_info":{"id":"/x"}}"#), None);
        let long = format!(r#"{{"asset_info":{{"type":"{}","b":{{"type":"wearable"}}}}}}"#, "x".repeat(81));
        assert_eq!(type_in(long.as_bytes()), Some("wearable".into()));
        assert_eq!(kind_of(Some("figure")), Some("character"));
        assert_eq!(kind_of(Some("something_new")), Some("other"));
        assert_eq!(kind_of(Some("")), None);
    }

    #[test]
    fn lean_results() {
        let v = json!({"a": null, "b": [], "visible": true, "more": false, "items": [1, 2], "items_total": 2,
            "value": null, "x": {"y": {}}, "k": 0});
        assert_eq!(lean(&v), json!({"items": [1, 2], "value": null, "k": 0}));
    }
}
