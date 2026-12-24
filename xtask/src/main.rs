// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

//! The development tools of both sides, DazBlenderMCP (`mcp\`) and DazBlenderBridge (`bridge\`, Ferry): `cargo xtask
//! <command>` (mcp plan item 36, Ferry plan item 25; one program since root plan item 68.2). A command both sides have
//! works on the side whose folder it is run in, at the repository root on both (`side.rs`).
//!
//! mcp's own commands and the live acceptances of both sides are compiled on Windows only, like the programs they drive;
//! the rest of Ferry's build on Linux too (CI).

use std::process::ExitCode;

#[cfg(windows)]
mod accept;
mod blender;
mod blender_ext;
mod blender_run;
mod check;
#[cfg(windows)]
mod claude_check;
#[cfg(windows)]
mod codex_lease;
mod daz_plugin;
mod daz_run;
#[cfg(windows)]
mod fakeapp;
#[cfg(windows)]
#[path = "../../mcp/rust/tests/common/fake.rs"]
mod fake;
#[cfg(all(test, windows))]
mod license_headers;
#[cfg(windows)]
mod live;
#[cfg(windows)]
mod pyd;
mod pymodule;
mod release;
mod side;
#[cfg(all(test, windows))]
mod spec_sync;
mod synth;
mod synth_phone;
#[cfg(windows)]
mod tool_choice;
mod util;
mod validate;

// The MCP server's own code where a check must agree with it: its tool definitions and argument checks
// (tool-choice-check). The mailbox crate (mcp plan item 42) gives the record checks for the samples the plugin's test
// writes (build-daz-plugin) and the presence reading (the client checks wait for their fake apps).
#[cfg(windows)]
#[allow(dead_code)]
#[path = "../../mcp/rust/src/catalog.rs"]
mod catalog;

#[cfg(windows)]
use dbmcp_mailbox::{mailbox, records, text};

const USAGE: &str = "usage: cargo xtask <command> [options]

for the side whose folder it is run in, mcp\\ or bridge\\; at the repository root for both, but daz-run and accept:
  check [--only-this-python] [--require-blender]
      the programs and modules the tests need built, cargo test, then every tests/test_*.py with this Python and the
      Python inside Blender 5.2 and 5.3 (--require-blender: fails without one of them)
  build-blender-ext [--out <folder>] [--zip] [--debug]
      the Blender extension into <folder>/dazblender_mcp or <folder>/dbb_bridge (default: the side's build/), its
      module built; --zip: Blender 5.3 checks and zips it into the side's dist/ (heavy); --debug: with the debug build
      of mcp's mailbox module
  build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]
      the Daz plugin and its tests (heavy; Windows, Visual Studio 2026)
  build-release [--no-blender-build]
      release/DazBlenderMCP-<version>/ or release/Ferry-<version>/ and its zip (heavy)
  daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py> |
          --then-check <check>] [--then-timeout N] [--then-at-start] [--keep]
          and in mcp\\ [--prompts] [--no-listen] [--repo-scripts] [--scripts-folder <folder>] [--bridge-scripts <folder>]
      one DAZ Script in an isolated Daz Studio instance, Mc<Name> or Bx<Name>, cleaned up afterwards, output in the
      side's work/daz-runs/ (heavy; exit 3: a Daz is open: ask, never close it)

  accept <item> [options]
      the side's live acceptances in Blender, Daz Studio or the installer (heavy; Windows; only in mcp\\ or bridge\\:
      cargo xtask accept there lists them)

mcp's (Windows):
  claude-code-check [--app daz|blender]
      Claude Code calls the server through a temporary MCP config (one claude -p: uses Claude quota)
  codex-lease-check
      Codex shares the server through connection leases (one codex exec: uses Codex quota; record in work/)
  tool-choice-check --label <label> [--model <alias>] [--tools-file <file>] | --rescore <record>
      does a model pick the right tools from the definitions? (one claude -p; record in work/tool-choice/)
  fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] [--stdin-stop]
      a fake Daz Studio or Blender that answers with fake tools, for tests and manual tries

Ferry's:
  pymodule
      crates/dbb-format-py built into src/dbb_format.pyd (Windows) or src/dbb_format.abi3.so (Linux)
  blender-run [--version 5.2|5.3|all] <script.py> [-- args...]
      a script in headless Blender with a throwaway profile, the extension assembled for it (heavy)
  synth call <function> | constants | bvh <file> | package cameras|lights <folder> | phone [options]
      generated test data (crates/dbb-synth): for the Python tests, for mcp's checks, a fake iPhone
  validate <package folder> [--strict]
      reads and checks an exchange package (exit code 1 = invalid, the problems printed)";

/// The commands compiled on Windows only: mcp's own and both sides' live acceptances; None for any other name.
#[cfg(windows)]
fn windows_command(name: &str, rest: &[String]) -> Option<u8> {
    Some(match name {
        "accept" => accept::main(rest),
        "claude-code-check" => claude_check::main(rest),
        "codex-lease-check" => codex_lease::main(rest),
        "lease-proxy" => codex_lease::proxy(rest), // started by Codex in codex-lease-check
        "tool-choice-check" => tool_choice::main(rest),
        "fakeapp" => fakeapp::main(rest),
        _ => return None,
    })
}

#[cfg(not(windows))]
fn windows_command(_: &str, _: &[String]) -> Option<u8> {
    None
}

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let rest = args.get(1..).unwrap_or_default();
    let name = args.first().map_or("", String::as_str);
    let code = match name {
        "check" => check::main(rest),
        "build-blender-ext" => blender_ext::main(rest),
        "build-daz-plugin" => daz_plugin::main(rest),
        "build-release" => release::main(rest),
        "daz-run" => daz_run::main(rest),
        "pymodule" => pymodule::main(rest),
        "blender-run" => blender_run::main(rest),
        "synth" => synth::main(rest),
        "validate" => validate::main(rest),
        _ => windows_command(name, rest).unwrap_or_else(|| {
            println!("{USAGE}");
            2
        }),
    };
    ExitCode::from(code)
}
