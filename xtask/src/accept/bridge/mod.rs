// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! `cargo xtask accept <name> [options]` in bridge\: Ferry's live acceptances (root plan item 68.3, Ferry plan item 38:
//! they replaced tests/*.py that started Daz Studio and the checks in tests/daz/*.py). The Daz scripts they run stay in
//! tests/daz, the Blender ones in tests/blender. `accept daz-check <check> <run folder>` reads what a Daz run left;
//! `daz-run --then-check <check>` starts it while Daz Studio is still open. Commands and what each proves:
//! docs/ai/agents/acceptance-commands.md. Everything that starts Daz Studio or Blender is heavy: one at a time, never in
//! a subagent. Exit code 0 = every check passed, 1 = one failed, 2 = it could not start.

mod anim;
mod apply_g9;
mod camera_job;
mod erc;
mod evaluated;
mod hd_order;
mod jcm;
mod job_files;
mod jobs;
mod light_fit;
mod light_job;
mod link;
mod link_camera;
mod link_g9;
mod load_g9;
mod load_graft;
mod menu;
mod probe;
mod quick_dialog;
mod real_daz;
mod release;
mod render_job;
mod scale;
mod shape_g9;
mod sliders;
mod undo_clothing;
mod undo_timeline;
mod uvsets;

use super::daz::{DazRun, daz_run_in};
use crate::live::{indented, normcase, truthy};
use crate::util;
use serde_json::{Map, Value, json};
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

const USAGE: &str = "usage: cargo xtask accept <name> [options]   (in bridge\\)
  menu [--content <content directory>]
      the plugin's File > Send To items in an isolated Daz (plan item 11.1)
  link [--plugin] [--quick] [--installed <content directory> --profiles <folder>]
      one-click send between Daz Studio and Blender 5.2 and 5.3 (plan items 7, 11, 12.1)
  link-camera
      cameras alone and lights alone, one click, Daz Studio to Blender 5.2 and 5.3 (plan items 19.1, 19.2)
  quick-dialog
      the one-click send still shows its report or its dialog when it should (plan item 12.1's negative control)
  release [--zip <release zip>] [--g9 <package folder>] [--no-daz] [--upgrade-from <older release zip>]
      the release zip installed, used and removed, every location redirected (plan item 11 acceptances 3-5)
  make-job <job> <folder> [options]
      what a Daz run is given, generated (no Daz content), and its job.json: clothing-probe | undo
      | load-probe <package with Genesis9> <folder> [<tag>] | camera [--export] [--only <shot>,...]
      | render [--set item5|hair|strands|all|bake|swatches] | light [--only <group>,...] [--followup | --accept]
  daz-check <check> <run folder> [options]
      what a Daz run left (work\\daz-runs\\<run>), also as daz-run --then-check <check>:
      load-g9 | link-g9 | jcm | load-graft | undo-clothing [--baseline <run>] | undo-timeline | probe
      | hd-order [--negative] | erc [--negative] | shape-g9 | apply-g9 | light-fit [--json <file>]
      | sliders-g9 | arkit-g9 | arkit-bake-g9 | anim-to-daz-g9 [<its plugin run>] | retarget-to-daz [<another run> ...]
      | uvsets | export-uvsets | scale";

pub fn main(args: &[String]) -> u8 {
    let (run, rest): (fn(Vec<String>) -> u8, &[String]) = match args {
        [kind, name, rest @ ..] if kind == "daz-check" => match check(name) {
            Some(run) => (run, rest),
            None => return usage(),
        },
        [name, rest @ ..] => match driver(name) {
            Some(run) => (run, rest),
            None => return usage(),
        },
        [] => return usage(),
    };
    run(rest.to_vec())
}

fn driver(name: &str) -> Option<fn(Vec<String>) -> u8> {
    Some(match name {
        "menu" => menu::main,
        "link" => link::main,
        "link-camera" => link_camera::main,
        "quick-dialog" => quick_dialog::main,
        "release" => release::main,
        "make-job" => jobs::main,
        _ => return None,
    })
}

fn check(name: &str) -> Option<fn(Vec<String>) -> u8> {
    Some(match name {
        "load-g9" => load_g9::main,
        "link-g9" => link_g9::main,
        "jcm" => jcm::main,
        "load-graft" => load_graft::main,
        "undo-clothing" => undo_clothing::main,
        "undo-timeline" => undo_timeline::main,
        "probe" => probe::main,
        "hd-order" => hd_order::main,
        "erc" => erc::main,
        "shape-g9" => shape_g9::main,
        "apply-g9" => apply_g9::main,
        "light-fit" => light_fit::main,
        "sliders-g9" => sliders::sliders,
        "arkit-g9" => sliders::arkit_names,
        "arkit-bake-g9" => sliders::arkit_bake,
        "anim-to-daz-g9" => anim::animated,
        "retarget-to-daz" => anim::retargeted,
        "uvsets" => uvsets::probed,
        "export-uvsets" => uvsets::exported,
        "scale" => scale::main,
        _ => return None,
    })
}

fn usage() -> u8 {
    println!("{USAGE}");
    2
}

/// Says `problem` and gives the exit code of a run that could not start.
fn refuse(problem: &str) -> u8 {
    println!("{problem}");
    2
}

/// The one run folder a check is given; Err(2), said, for anything else.
fn run_folder(args: Vec<String>) -> Result<PathBuf, u8> {
    match args.as_slice() {
        [run] if !run.starts_with("--") => Ok(PathBuf::from(run)),
        _ => Err(usage()),
    }
}

// ---------------------------------------------------------------- the installed plugin

const PLUGIN_NAME: &str = "dsp_DazBlenderBridge.dll";

fn installed_plugin() -> PathBuf {
    Path::new(r"C:\Program Files\DAZ 3D\DAZStudio6\plugins").join(PLUGIN_NAME)
}

fn built_plugin() -> PathBuf {
    util::bridge().join("build").join("daz-plugin").join("Release").join(PLUGIN_NAME)
}

/// Both files there with the same bytes.
fn same_file(a: &Path, b: &Path) -> bool {
    matches!((fs::read(a), fs::read(b)), (Ok(x), Ok(y)) if x == y)
}

/// Err with what to say unless Daz Studio's plugin is the build in build\daz-plugin.
fn plugin_is_this_build() -> Result<(), String> {
    let (installed, built) = (installed_plugin(), built_plugin());
    if same_file(&installed, &built) {
        return Ok(());
    }
    Err(format!("{} is missing or not the build in {}: install the build first", installed.display(), built.display()))
}

// ---------------------------------------------------------------- the checks of a run

/// Named checks, each passed or not, and what was seen, both in the order they came (a name set again keeps its place).
#[derive(Default)]
struct Checks {
    checks: Map<String, Value>,
    info: Map<String, Value>,
}

impl Checks {
    fn check(&mut self, name: impl Into<String>, ok: bool) -> bool {
        self.checks.insert(name.into(), json!(ok));
        ok
    }

    fn info(&mut self, name: impl Into<String>, seen: impl Into<Value>) {
        self.info.insert(name.into(), seen.into());
    }

    fn failed(&self) -> Vec<&str> {
        self.checks.iter().filter(|(_, ok)| !truthy(ok)).map(|(name, _)| name.as_str()).collect()
    }

    /// `FAILED: <names>` or `all passed`.
    fn verdict(&self) -> String {
        let failed = self.failed();
        if failed.is_empty() { "all passed".into() } else { format!("FAILED: {}", failed.join(", ")) }
    }

    /// Prints the checks (under `name`) and what was seen.
    fn print(&self, name: &str) {
        println!("{}", indented(&json!({name: self.checks, "info": self.info})));
    }

    /// Prints everything and the verdict; the exit code.
    fn finish(&self) -> u8 {
        self.print("checks");
        println!("{}", self.verdict());
        u8::from(!self.failed().is_empty())
    }
}

/// Checks said as they are made: `ok   <label>`, or `FAIL <label>` and under it what was seen.
#[derive(Default)]
struct Steps {
    failed: usize,
}

impl Steps {
    fn check(&mut self, label: &str, ok: bool, seen: Value) {
        let seen = if ok || seen.is_null() { String::new() } else { format!("\n     {seen}") };
        println!("{}{label}{seen}", if ok { "ok   " } else { "FAIL " });
        self.failed += usize::from(!ok);
    }

    /// Prints `passed`, or how many `failed`; the exit code.
    fn finish(&self, passed: &str, failed: &str) -> u8 {
        println!("{}", if self.failed == 0 { passed.into() } else { format!("{} {failed}", self.failed) });
        u8::from(self.failed > 0)
    }
}

/// A JSON file the run must have; one that is missing or broken ends the check.
fn read(path: impl AsRef<Path>) -> Value {
    let path = path.as_ref();
    let text = fs::read_to_string(path).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    serde_json::from_str(text.trim_start_matches('\u{feff}')).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
}

/// The items of a list, none for anything else.
fn items(v: &Value) -> &[Value] {
    v.as_array().map_or(&[], Vec::as_slice)
}

/// A string's text, "" for anything else.
fn text(v: &Value) -> &str {
    v.as_str().unwrap_or_default()
}

/// A number; anything else ends the check.
fn num(v: &Value) -> f64 {
    v.as_f64().unwrap_or_else(|| panic!("not a number: {v}"))
}

/// The numbers of a list.
fn nums(v: &Value) -> Vec<f64> {
    items(v).iter().map(num).collect()
}

/// The file a path names.
fn file_name(path: &str) -> &str {
    path.rsplit(['/', '\\']).next().unwrap_or(path)
}

/// The JSON file a path names, without `.json`.
fn file_stem(path: &str) -> &str {
    file_name(path).trim_end_matches(".json")
}

/// max(|a - b|) over two points.
fn apart(a: &[f64], b: &[f64]) -> f64 {
    a.iter().zip(b).map(|(x, y)| (x - y).abs()).fold(0.0, f64::max)
}

/// `path` with forward slashes.
fn slashes(path: &Path) -> String {
    util::slashes(path)
}

/// `path` as two of them compare: absolute, backslashes, lower case, without a last backslash; "" is the current folder.
fn norm(path: &str) -> String {
    let path = if path.is_empty() { "." } else { path };
    let absolute = std::path::absolute(path).unwrap_or_else(|_| PathBuf::from(path));
    normcase(&absolute.to_string_lossy()).trim_end_matches('\\').to_string()
}

/// bridge\work, as [`norm`] writes it: no content directory of Daz may be in it.
fn work() -> String {
    norm(&util::bridge().join("work").to_string_lossy())
}

// ---------------------------------------------------------------- what the drivers start

/// A new folder bridge\work\<kind>\<local time>.
fn new_run(kind: &str) -> PathBuf {
    let run = util::bridge().join("work").join(kind).join(win::local_compact());
    fs::create_dir_all(&run).unwrap_or_else(|e| panic!("{}: {e}", run.display()));
    run
}

/// Writes `job` as job.json in `run` (ASCII: DAZ Script reads text as Latin-1).
fn write_job(run: &Path, job: &Value) -> PathBuf {
    let path = run.join("job.json");
    fs::write(&path, util::ascii_json(job)).unwrap_or_else(|e| panic!("{}: {e}", path.display()));
    path
}

/// One isolated Daz run of tests\daz\<script> as instance Bx<instance>, `more` after it.
fn daz_run(script: &str, instance: &str, job: &Path, timeout_s: u32, more: &[&str]) -> DazRun {
    let script = util::bridge().join("tests").join("daz").join(script);
    let mut args = vec!["--script".to_string(), script.to_string_lossy().into(), "--instance".into(), instance.into(),
        "--job".into(), job.to_string_lossy().into(), "--timeout".into(), timeout_s.to_string()];
    args.extend(more.iter().map(|s| s.to_string()));
    daz_run_in(&util::bridge(), &args)
}

/// daz-run's exit code when a Daz Studio is already open (never closed here).
const DAZ_IS_OPEN: i32 = 3;

/// `blender-run --version <version> tests\blender\<script> -- <args>` of this program, not started yet.
fn blender_run(version: &str, script: &str, args: &[&str]) -> Command {
    let mut cmd = Command::new(std::env::current_exe().expect("this program's path"));
    cmd.args(["blender-run", "--version", version])
        .arg(util::bridge().join("tests").join("blender").join(script))
        .arg("--")
        .args(args)
        .current_dir(util::bridge());
    cmd
}

/// Daz's log of a finished run (daz-run copies it when Daz has closed): its lines, none when there is no log.
struct Log {
    path: PathBuf,
    lines: Vec<String>,
}

impl Log {
    fn of(run: Option<&Path>) -> Log {
        let path = run.map(|r| r.join("daz-log.txt")).unwrap_or_default();
        let bytes = fs::read(&path).unwrap_or_default();
        Log { path, lines: String::from_utf8_lossy(&bytes).lines().map(|l| l.trim().to_string()).collect() }
    }

    /// The lines that hold every one of `parts`.
    fn with(&self, parts: &[&str]) -> Vec<&str> {
        self.lines.iter().map(String::as_str).filter(|l| parts.iter().all(|p| l.contains(p))).collect()
    }

    /// The message boxes Send to Blender opened: with -noPrompt Daz answers one at once and logs it.
    fn boxes(&self) -> Vec<&str> {
        self.with(&["MessageBox::", ":: Send to Blender :"])
    }

    /// The dialog windows that opened: with -noPrompt one makes Daz quit.
    fn windows(&self) -> Vec<&str> {
        self.with(&["displayed while -noPrompt is used"])
    }

    /// What the DazBlenderBridge plugin logged.
    fn plugin_lines(&self) -> Vec<&str> {
        self.lines.iter().filter_map(|l| l.split_once("DazBlenderBridge: ")).map(|(_, said)| said.trim()).collect()
    }
}

/// The first three, for the record.
fn first3(lines: &[&str]) -> Value {
    json!(lines.iter().take(3).collect::<Vec<_>>())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_verdict_names_what_failed_in_order() {
        let mut c = Checks::default();
        c.check("b", true);
        assert_eq!((c.verdict(), c.failed().len()), ("all passed".to_string(), 0));
        c.check("z", false);
        c.check("a", false);
        c.check("b", false);
        assert_eq!(c.verdict(), "FAILED: b, z, a");
    }

    #[test]
    fn paths_compare_as_windows_does() {
        assert_eq!(norm("C:/Users/A b/../X/"), r"c:\users\x");
        assert_eq!(norm(r"c:\users\x"), norm("C:/USERS/x"));
        assert_ne!(norm("C:/Users/x"), norm("C:/Users/y"));
        assert_eq!(norm(""), norm("."));
        assert!(work().ends_with(r"\bridge\work"), "{}", work());
    }

    #[test]
    fn a_log_tells_boxes_windows_and_the_plugin_apart() {
        let dir = util::TempDir::new("xtask-log-").unwrap();
        fs::write(dir.path().join("daz-log.txt"), "2026 [INFO] :: MessageBox::information :: Send to Blender : Exported\r\n\
            MessageBox::warning :: Something else : no\r\n\
            WARNING: dialog displayed while -noPrompt is used\r\n\
            [INFO] DazBlenderBridge: plugin 9.9.9 started \r\nplain\r\n").unwrap();
        let log = Log::of(Some(dir.path()));
        assert_eq!((log.lines.len(), log.boxes().len(), log.windows().len()), (5, 1, 1));
        assert_eq!(log.plugin_lines(), ["plugin 9.9.9 started"]);
        assert!(Log::of(None).lines.is_empty() && Log::of(Some(&dir.path().join("gone"))).lines.is_empty());
    }

    #[test]
    fn every_named_command_is_there() {
        // the names the usage lists, and what daz-run --then-check may start
        let listed = USAGE.rsplit(":\n").next().unwrap();
        for name in listed.split('|') {
            assert!(check(name.split_whitespace().next().unwrap()).is_some(), "{name}");
        }
        for name in ["menu", "link", "link-camera", "quick-dialog", "release", "make-job"] {
            assert!(driver(name).is_some() && USAGE.contains(&format!("\n  {name}")), "{name}");
        }
        assert_eq!((main(&[]), main(&["daz-check".into()]), main(&["nothing".into()])), (2, 2, 2));
    }
}
