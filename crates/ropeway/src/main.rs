// SPDX-License-Identifier: GPL-3.0-or-later
// Copyright (C) 2026 Dean20030514 and Ropeway contributors
// Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

//! ropeway: the MCP server (MCP over stdio), one program registered as two MCP servers, and the installer of everything
//! in the release package (crates/installer).
//!
//! `ropeway serve --app daz|blender [--mailbox <folder>]` serves Daz Studio or Blender; the word `serve` may be left
//! out. `ropeway install|uninstall|status [options]` installs, removes or checks Ropeway. `ropeway --version` prints
//! `ropeway <version>`. A double click opens the installer's menu.

mod catalog;
mod content;
mod question;
mod server;

use dazblender_mailbox::{mailbox, text};
use serde_json::Value;
use std::io::IsTerminal;
use std::path::PathBuf;
use std::process::ExitCode;
use std::sync::Arc;

const USAGE: &str = "usage: ropeway [serve] --app {blender,daz} [--mailbox MAILBOX]
       ropeway {install,uninstall,status} [options] (ropeway install --help)
       ropeway --version";

fn usage_error(message: &str) -> ExitCode {
    eprintln!("{USAGE}\nropeway: error: {message}");
    ExitCode::from(2)
}

struct Args {
    app: Option<String>,
    mailbox: Option<String>,
    catalog: Option<String>,    // tests: a JSON file of extra app tools, replacing same-name ones
    claim_timeout: Option<f64>, // tests: seconds before an unclaimed request is withdrawn
    poll: Option<f64>,          // tests: seconds between looks at the mailbox
    test_hooks: bool,           // tests: the dbmcp/test method (clock offset, detach and progress times, selection)
}

fn parse(argv: &[String]) -> Result<Args, String> {
    let mut args = Args { app: None, mailbox: None, catalog: None, claim_timeout: None, poll: None, test_hooks: false };
    let mut rest = argv.iter().peekable();
    if rest.peek().is_some_and(|a| *a == "serve") {
        rest.next();
    }
    while let Some(arg) = rest.next() {
        let (flag, inline) = match arg.split_once('=') {
            Some((f, v)) if f.starts_with("--") => (f, Some(v.to_string())),
            _ => (arg.as_str(), None),
        };
        if flag == "--test-hooks" {
            args.test_hooks = true;
            continue;
        }
        if flag == "-h" || flag == "--help" {
            println!("{USAGE}\n\nMCP server for Daz Studio and Blender (MCP over stdio).");
            std::process::exit(0);
        }
        let known = ["--app", "--mailbox", "--catalog", "--claim-timeout", "--poll"];
        if !known.contains(&flag) {
            return Err(format!("unrecognized arguments: {arg}"));
        }
        let value = match inline {
            Some(v) => v,
            None => rest.next().cloned().ok_or_else(|| format!("argument {flag}: expected one argument"))?,
        };
        let seconds = |v: &str| v.parse::<f64>().map_err(|_| format!("argument {flag}: invalid float value: '{v}'"));
        match flag {
            "--app" => {
                if !mailbox::APPS.iter().any(|(a, _)| *a == value) {
                    return Err(format!("argument --app: invalid choice: '{value}' (choose from 'blender', 'daz')"));
                }
                args.app = Some(value);
            }
            "--mailbox" => args.mailbox = Some(value),
            "--catalog" => args.catalog = Some(value),
            "--claim-timeout" => args.claim_timeout = Some(seconds(&value)?),
            _ => args.poll = Some(seconds(&value)?),
        }
    }
    Ok(args)
}

/// Whether a person started the program without a console of their own (a double click in Explorer): the console window
/// was made for it alone. A client that starts the server gives it pipes, and arguments.
fn double_clicked() -> bool {
    win::alone_in_console() && win::stdin_is_console() && std::io::stdout().is_terminal()
}

fn main() -> ExitCode {
    let argv: Vec<String> = std::env::args().skip(1).collect();
    match argv.first().map(String::as_str) {
        // exit(): a Windows error code can be past 255, which ExitCode cannot carry
        Some(command) if installer::COMMANDS.contains(&command) => std::process::exit(installer::main(&argv)),
        Some("--version") => {
            println!("ropeway {}", env!("CARGO_PKG_VERSION"));
            return ExitCode::SUCCESS;
        }
        None if double_clicked() => std::process::exit(installer::menu()),
        _ => {}
    }
    let args = match parse(&argv) {
        Ok(a) => a,
        Err(e) => return usage_error(&e),
    };
    let Some(app) = args.app else {
        return usage_error("the following arguments are required: --app");
    };
    let mut tools = catalog::tools(&app);
    if let Some(path) = &args.catalog {
        let extra: Vec<Value> = match std::fs::read_to_string(path)
            .map_err(|e| e.to_string())
            .and_then(|text| serde_json::from_str(text.trim_start_matches('\u{feff}')).map_err(|e| e.to_string()))
        {
            Ok(v) => v,
            Err(e) => {
                eprintln!("ropeway: cannot read --catalog {path}: {e}");
                return ExitCode::from(1);
            }
        };
        let names: Vec<&Value> = extra.iter().map(|t| &t["name"]).collect();
        tools.retain(|t| !names.contains(&&t["name"]));
        tools.extend(extra);
    }
    let options = server::Options {
        root: args.mailbox.filter(|m| !m.is_empty()).map(PathBuf::from),
        tools,
        claim_timeout: args.claim_timeout.unwrap_or(mailbox::CLAIM_WAIT_S),
        poll: args.poll.unwrap_or(0.05),
        test_hooks: args.test_hooks,
        app,
    };
    let server = Arc::new(server::Server::new(options, Box::new(std::io::stdout())));
    eprintln!(
        "ropeway {}: serving {}, mailbox {}",
        env!("CARGO_PKG_VERSION"),
        server.app_name(),
        server.root().display()
    );
    server.serve(std::io::stdin().lock());
    ExitCode::SUCCESS
}
