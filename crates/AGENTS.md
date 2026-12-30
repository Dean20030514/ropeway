# AGENTS.md: crates

The Rust code: `ropeway.exe` (the MCP server and the installer), the exchange format, the mailbox. Read the root
`AGENTS.md` first: safety, commands, conventions and the shared decisions are there. Paths are from the repository root.

## The MCP server (`crates/ropeway`)

- Run it by hand: `target\debug\ropeway.exe serve --app daz|blender --mailbox <folder>` (MCP on stdio). A fake Daz Studio
  or Blender for it: `cargo xtask fakeapp --app daz --root <mailbox> [--max-seconds N]`.
- `spec/tools-<app>.json` are the source of the tool definitions, edited by hand and embedded in the exe. Keep the layout
  serde_json's pretty printer writes; `crates/ropeway/tests/tool_definitions.rs` checks it, the form and the size
  budget; the golden files below hold the definitions as clients get them.
- `crates/ropeway/tests/parity.rs` holds the server to the bytes of `tests/golden/session-<app>.txt`. Record them again
  with `$env:ROPEWAY_RECORD_GOLDEN=1; cargo test --package ropeway --test parity` only for a deliberate change of what
  the server writes, and say so in the commit.
- The black-box tests are `crates/ropeway/tests/*.rs`, with a fake Daz Studio or Blender in `tests/common/`;
  `daz_tools.rs` runs the Daz tool script under Node (`daz/AGENTS.md`).
- With a real client (uses the user's quota, temporary configuration only): `cargo xtask claude-code-check`,
  `codex-lease-check`, `tool-choice-check`.
- On Windows `isatty()` is true for stdin from NUL: test whether someone can answer with the console mode
  (`win::stdin_is_console()`, `crates/win`), not `isatty()` alone.
- Tool messages shown to users are Chinese; specifications, tool names and descriptions are English.

## The exchange format (`crates/dbb-format`, `-py`, `dbb-synth`)

- `crates/dbb-format` is the logic, `crates/dbb-format-py` its Python names and types (module `dbb_format`; it puts its
  submodules into `sys.modules`). It holds only the names the extension or `tests/blender` uses: `tests/test_core.py`
  fails for a name nothing uses and for one that is used but missing; what is tested only goes into the crate's own
  Rust tests. A changed binding needs `cargo xtask pymodule` before Python tests run by hand see it.
- A change to what a package holds changes the record tables in `spec/FORMAT.md` and `RECORDS` in
  `crates/dbb-format/src/schema.rs` together, and follows the specification's "Versions": the version is also in
  `daz/scripts` (`crates/dbb-format/tests/daz_versions.rs`).
- The DSON shapes in `crates/dbb-format/tests/dson.rs` come from files Daz Studio ships; change them only after
  looking at such files again (read only, never copied into the repository).
- Generated test data comes from `crates/dbb-synth`: Rust tests call it, Python and Blender tests `import _synth as
  synth` (`tests/_synth.py`), which runs `xtask synth call`: after changing the crate, `cargo build -p xtask` before a
  Python test run by hand (`check` and `blender-run` use the program they are). Results are copies: `add_*` changes
  nothing in place, take what it returns.
- `cargo xtask validate <package folder> [--strict]` checks a package (1 = invalid, problems printed).

## The mailbox (`crates/mailbox`, `mailbox-c`)

- One core, built into `ropeway.exe`, the extension's `dbb_format` (`mailbox` in it) and, through the C interface
  `crates/mailbox-c` with a Qt wrapper, the Daz plugin. `daz/scripts/dbb_link.js` has the sending side of package
  requests in its own code, because DAZ Script cannot call it: it follows the same rules.
- Claims and withdrawals go through the exclusively created `<id>.claim` marker (M7, M9), never a rename or a delete:
  those were measured not to be exclusive on Windows.

## Human decisions

- 2026-12-05 (history.md, `mcp 已答复 2`): the MCP server uses no MCP SDK, runs on stdio and speaks both protocol
  revisions 2025-11-25 (`initialize`) and 2026-07-28 (`_meta`, `server/discover`). One program, registered as two MCP
  servers (Daz and Blender) selected by a start argument.
- 2026-12-05: raw script execution (DAZ Script, Blender Python) is off by default; the user turns it on in Daz or Blender
  for the session, and the client's own per-call approval still applies.
- 2026-12-07 (mcp 6): the server is copied to `%USERPROFILE%\.ropeway\server` and registered by its absolute path as
  `daz` and `blender`, replacing same-name registrations (DazScriptServer is abandoned); the Blender Lab connector is
  left alone. The real install that day removed the `E:/game` Claude Code local `daz`, rewrote the dsh skill
  `daz-studio` and removed `dsp_DazScriptServer-ds6.26-windows.dll` (backups in `%USERPROFILE%\Documents\DazBlenderMCP
  备份\20261207\`; its token and registry settings untouched).
- 2026-12-10, 2026-12-11 (mcp 27-30): the server and the installer are one Rust program with three outside crates and no
  MCP SDK; the JSON files are the source of the tool definitions ("删掉，改以 JSON 为源").
- 2026-12-08 (mcp 16), 2026-12-23 (root 73): one license header for every source file: SPDX GPL-3.0-or-later, `Copyright
  (C) 2026 Dean20030514 and Ropeway contributors`, the section 7 line.
- 2026-12-17 (Ferry 29, history.md "已答复" 46): the format library is a pure crate plus a PyO3 module, the only crate
  allowed `pyo3`. The module paths stay; since 2026-12-24 (root plan item 77) not the names nobody uses.
