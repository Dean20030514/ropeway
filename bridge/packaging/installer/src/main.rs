// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ferry contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! `ferry-install.exe`, Ferry's installer at the root of the release package (plan item 22; until then
//! `packaging/install.py`): install.cmd and uninstall.cmd run it.
//!
//!     ferry-install [install|uninstall|status|diagnose] [--skip scripts,plugin,blender] [--blender <blender.exe>] [--yes]
//!
//! The steps are in `installer.rs`. The program runs as the user who starts it (`ferry-install.manifest`); only
//! copying or removing the plugin DLL in Program Files starts it again as administrator, with a hidden command
//! (`installer::elevated`), and the user answers the UAC prompt. Text goes to the console through WriteConsoleW
//! (Rust's standard library), so no code page has to be set first; to a pipe it goes as UTF-8.

mod installer;
mod win;

use installer::{Action, Env, ParseStop};
use std::io::Write;
use std::path::PathBuf;
use std::process::ExitCode;

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args_os().skip(1).map(|a| a.to_string_lossy().into_owned()).collect();
    if let Some(code) = installer::elevated(&argv) {
        std::process::exit(code); // a Windows error code can be past 255, which ExitCode cannot carry
    }
    let args = match installer::parse(&argv) {
        Ok(args) => args,
        Err(ParseStop::Help) => {
            print!("{}", installer::HELP);
            return ExitCode::SUCCESS;
        }
        Err(ParseStop::Usage(error)) => {
            eprintln!("{}\n错误：{error}", installer::USAGE);
            return ExitCode::from(2);
        }
    };
    let world = installer::System { sandbox: args.data.is_some() };
    let env = Env::new(&world, installer::process_vars(), &args);
    // the package is the folder this program is in, unless --package says otherwise
    let package = match args.package.as_deref() {
        Some(p) if !p.is_empty() => installer::abspath(p),
        _ => std::env::current_exe()
            .ok()
            .and_then(|exe| exe.parent().map(PathBuf::from))
            .unwrap_or_else(|| installer::abspath(".")),
    };
    let stdout = std::io::stdout();
    let mut out = stdout.lock();
    let result = match args.action {
        Action::Install => installer::install(&env, &args, &package, &mut out),
        Action::Uninstall => installer::uninstall(&env, &args, &mut out),
        Action::Status => Ok(installer::status(&env, &args, &package, &mut out)),
        Action::Diagnose => Ok(installer::diagnose::diagnose(&env, &args, &package, &mut out)),
    };
    let _ = out.flush();
    match result {
        Ok(code) => ExitCode::from(code),
        Err(message) => {
            eprintln!("{message}");
            ExitCode::from(1)
        }
    }
}
