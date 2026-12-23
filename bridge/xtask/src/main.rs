// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! Ferry's development tools (plan item 25): `cargo xtask <command>` from the repository. They replace the Python and
//! PowerShell scripts that were in `tools/`.

use std::process::ExitCode;

mod blender;
mod blender_ext;
mod blender_run;
mod check;
mod daz_plugin;
mod daz_run;
mod pymodule;
mod release;
mod synth;
mod synth_phone;
mod util;
mod validate;

const USAGE: &str = "usage: cargo xtask <command> [options]
  check [--only-this-python] [--require-blender]
      cargo test, the Python module (pymodule), then every tests/test_*.py with this Python and the Python inside
      Blender 5.2 and 5.3
  pymodule
      crates/dbb-format-py built into src/dbb_format.pyd (Windows) or src/dbb_format.abi3.so (Linux)
  build-blender-ext [--out <folder>] [--zip]
      the Blender extension into <folder>/dbb_bridge (default build/), its module built; --zip: Blender 5.3 checks
      and zips it into dist/ (heavy)
  blender-run [--version 5.2|5.3|all] <script.py> [-- args...]
      a script in headless Blender with a throwaway profile, the extension assembled for it (heavy)
  daz-run --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then <check.py>]
          [--then-timeout 120] [--then-at-start] [--keep]
      a DAZ Script in an isolated Daz Studio instance, cleaned up afterwards (heavy; Windows)
  build-daz-plugin [--qt <dir>] [--sdk <dir>] [--out <dir>]
      the Daz plugin and its mailbox test (heavy; Windows, Visual Studio 2026)
  build-release [--no-blender-build]
      release/Ferry-<version>/ and its zip (heavy)
  synth call <function> | constants | bvh <file> | package cameras|lights <folder> | phone [options]
      generated test data (crates/dbb-synth): for the Python tests, for DazBlenderMCP's checks, a fake iPhone
  validate <package folder> [--strict]
      reads and checks an exchange package (exit code 1 = invalid, the problems printed)";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let rest = args.get(1..).unwrap_or_default();
    let code = match args.first().map(String::as_str) {
        Some("check") => check::main(rest),
        Some("pymodule") => pymodule::main(rest),
        Some("build-blender-ext") => blender_ext::main(rest),
        Some("blender-run") => blender_run::main(rest),
        Some("daz-run") => daz_run::main(rest),
        Some("build-daz-plugin") => daz_plugin::main(rest),
        Some("build-release") => release::main(rest),
        Some("synth") => synth::main(rest),
        Some("validate") => validate::main(rest),
        _ => {
            println!("{USAGE}");
            2
        }
    };
    ExitCode::from(code)
}
