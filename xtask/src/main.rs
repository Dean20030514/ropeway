// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! DazBlenderMCP's development tools (plan item 36): `cargo xtask <command>` from the repository. They replace the
//! Python and PowerShell scripts that were in `tools/`; most modules are adapted from Ferry's (DazBlenderBridge's)
//! xtask (same author, GPL-3.0-or-later).

use std::process::ExitCode;

mod accept;
mod blender;
mod blender_ext;
mod check;
mod claude_check;
mod codex_lease;
mod daz_plugin;
mod daz_run;
mod fakeapp;
#[path = "../../rust/tests/common/fake.rs"]
mod fake;
mod job;
#[cfg(test)]
mod license_headers;
mod live;
mod pyd;
mod release;
mod sha256;
#[cfg(test)]
mod spec_sync;
mod tool_choice;
mod util;
mod win;
mod zip;

// The server's own code where a check must agree with it: its tool definitions and argument checks
// (tool-choice-check). The mailbox crate (plan item 42) gives the record checks for the samples the plugin's test
// writes (build-daz-plugin) and the presence reading (the client checks wait for their fake apps).
#[allow(dead_code)]
#[path = "../../rust/src/catalog.rs"]
mod catalog;

use dbmcp_mailbox::{mailbox, records, text};

const USAGE: &str = "usage: cargo xtask <command> [options]
  accept <side> <item> [options]
      a plan item's live acceptance in Blender, Daz Studio or the installer (heavy; cargo xtask accept lists them)
  check [--only-this-python]
      build dbmcp.exe, cargo test, then every tests/test_*.py with this Python and the Python inside Blender 5.2 and 5.3
  build-blender-ext [--out <folder>] [--zip] [--debug]
      assemble the Blender extension into build/dazblender_mcp; --zip: validate and build its zip with Blender 5.3;
      --debug: with the debug build of its mailbox module
  build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]
      the Daz plugin and its C++ tests (heavy; Visual Studio 2026)
  build-release [--no-blender-build]
      release/DazBlenderMCP-<version>/ and its zip (heavy)
  daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
          [--then-timeout 300] [--then-at-start] [--prompts] [--no-listen] [--repo-scripts]
          [--scripts-folder <folder>] [--bridge-scripts <folder>] [--keep]
      one DAZ Script in an isolated Daz Studio instance Mc<Name>, output in work/daz-runs/ (heavy; exit 3: a Daz is
      open: ask, never close it)
  claude-code-check [--app daz|blender]
      Claude Code calls the server through a temporary MCP config (one claude -p: uses Claude quota)
  codex-lease-check
      Codex shares the server through connection leases (one codex exec: uses Codex quota; record in work/)
  tool-choice-check --label <label> [--model <alias>] [--tools-file <file>] | --rescore <record>
      does a model pick the right tools from the definitions? (one claude -p; record in work/tool-choice/)
  fakeapp --app daz|blender --root <mailbox> [--stop-file <path>] [--max-seconds N] [--stdin-stop]
      a fake Daz Studio or Blender that answers with fake tools, for tests and manual tries";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let rest = args.get(1..).unwrap_or_default();
    let code = match args.first().map(String::as_str) {
        Some("accept") => accept::main(rest),
        Some("check") => check::main(rest),
        Some("build-blender-ext") => blender_ext::main(rest),
        Some("build-daz-plugin") => daz_plugin::main(rest),
        Some("build-release") => release::main(rest),
        Some("daz-run") => daz_run::main(rest),
        Some("claude-code-check") => claude_check::main(rest),
        Some("codex-lease-check") => codex_lease::main(rest),
        Some("lease-proxy") => codex_lease::proxy(rest), // started by Codex in codex-lease-check
        Some("tool-choice-check") => tool_choice::main(rest),
        Some("fakeapp") => fakeapp::main(rest),
        _ => {
            println!("{USAGE}");
            2
        }
    };
    ExitCode::from(code)
}
