# Live checks in Daz Studio and Blender

How to drive Daz Studio 6 (6.26.2026.30901 on the user's machine) and Blender 5.x for live checks. The safety rules in
`AGENTS.md` come first: nothing here permits touching the user's real profiles or content libraries without asking.
Notes marked "sibling" come from `..\DAZ汉化` (`docs/ai/agents/live-testing.md`); the rest were measured here. What
Daz Studio and Blender were measured to do (the probes' findings) is in `platform-facts.md`, by area.

## Drivers

| What | Command | Exit code |
|---|---|---|
| Blender, headless | `cargo xtask blender-run [--version 5.2\|5.3\|all] <script.py> [-- args]` | 0 all ok, 1 a run failed, 2 usage or Blender missing |
| Daz, isolated instance | `cargo xtask daz-run ai\|transfer --script <file.dsa> [--instance Name] [--job job.json] [--timeout 300] [--then-check <check>] [--then-timeout 120] [--then-at-start] [--keep]` | 0 ok and profile clean, 1 script or check failed, or profile/instance not clean, 2 driver error, 3 a Daz is already running |

The commands for each plan item's acceptance, the probes and the tests on generated data are in
`acceptance-transfer.md` (Ferry's plan items) and `acceptance-ai.md` (mcp's).

- `blender-run` passes `--result <tmp>/result.json` after `--`; the script writes `{"ok": true|false, ...}` there.
  Timeout: `ROPEWAY_BLENDER_TIMEOUT` seconds (default 600). It also sets the mailbox to a temporary folder
  (`ROPEWAY_MAILBOX` and both older names): Export to
  Daz sends by default, and on 2026-12-05 a test that called it without `send=False`, before this was set, left two
  requests in the user's shared mailbox (then `%TEMP%\DazBlenderBridge\mailbox`, created by that run and removed the
  same day). `tests/blender/test_link_synth.py` fails when the default mailbox is the shared one.
- `daz-run` (options of `ai` only: `--prompts`, `--no-listen`, `--repo-scripts`,
  `--transfer-scripts`) copies the script to `work\daz-runs\<yyyyMMdd-HHmmss>-<Name>\job.dsa` next to `job.json`
  (`{"repoRoot": ...}` plus the `--job` file's fields). The script finds that folder with
  `new DzFileInfo(getScriptFileName()).path()`, writes `result.json` (`{"ok": true|false, ...}`, ASCII only, see
  `platform-facts.md` "Daz Script") and then `done.json`. `tests/daz/harness.js`, copied next to it, has the shared
  `readJob`, `stepper` (a step that records errors and timings) and `finish` (the result files); a job loads it with
  `require(<run folder> + "/harness.js")`. The driver then closes Daz, copies `log.txt` to `daz-log.txt`, restores the real
  profile files and removes the instance folder and key (`--keep` leaves them). `summary.json` records all of it.
- `--then-check <check>` runs `cargo xtask accept daz-check <check> <run folder>` after `done.json`, while Daz is still
  open and idle (at most 120 s; output in `then.txt`). The checks are Rust, `xtask\src\accept\transfer\`
  (root plan item 68.3); `cargo xtask accept` lists them.
- `daz-run` refuses to start while any Daz runs: never close the user's Daz to make room, ask.
- A run of `probe_api.dsa` takes about 25 s of script time (Genesis 9 loads in 9 to 13 s); the whole round about 40 s.

## Daz: isolated instances

- Start: `"C:\Program Files\DAZ 3D\DAZStudio6\DAZStudio.exe" -instanceName <prefix><Name> -noPrompt -noCMSWarning [file]`.
  The instance has its own folder `%APPDATA%\DAZ 3D\Studio6 [<prefix><Name>]` (with a space) and its own registry key
  `HKCU\Software\DAZ\Studio6[<prefix><Name>]` (no space), including its own `StartupScript.dsa`.
- A `.dsa` given on the command line runs once the UI is up; the log then says `Script executed successfully: <path>`
  or reports the error. Daz does not exit by itself afterwards.
- `-noPrompt` makes Daz exit as soon as a dialog window opens (a `DzBasicDialog` such as a script's options dialog;
  logged "ScriptBasicDialog(DzBasicDialog) displayed while -noPrompt is used"). A `MessageBox` does not: it is answered
  with its default button at once, the script goes on, and the log gets `MessageBox::<Information|Warning|...> ::
  <caption> : <text>` (seen 2026-12-07, accept quick-dialog). So "Daz did not exit" proves no dialog window
  opened, and "no `MessageBox::` line" proves no message box. Use it for scripted export/import checks; check dialogs
  without it (sibling).
- A fresh instance without `-noPrompt` shows the Improvement Program consent prompt. It is the user's choice: leave it
  (sibling).
- After each round remove every `Studio6 [<prefix>*]` folder and `Studio6[<prefix>*]` key you created, and say what was removed
  (`daz-run` does this and lists it in `summary.json`).
- PowerShell paths containing `[...]` need `-LiteralPath`; otherwise `Copy-Item` and `Test-Path` silently do nothing.
  `-like` patterns treat `[` as a wildcard: compare with `.Contains()`.

## Daz: side effects on the real profile

- Every run adds its file to the real profile's `RecentFiles.txt`; the sibling also saw `customactions.dsx` rewritten
  (unchanged in this repository's runs on 2026-12-04). `daz-run` backs both up (with `StartupScript.dsa`,
  `menus.dsx`, `toolbars.dsx`), compares hashes after the run and restores changed files.
- A fresh instance lists the same content directories as the user's real setup. `addContentDirectory(dir, true)`
  persists the mapping (DS4 reference); never call it with `true`, and never remove a directory. With `false` (this
  session only) the clothing tests map their temporary content directory under `work/` so a saved wearable finds its
  `/data/...` files: after runs 20261205-234454-Cloth and 20261206-003204-ClothFit (8.4 acceptance), no trace of the
  folder or of the saved items' names was found in `HKCU\Software\DAZ` (all keys, read only), in the real `Studio6`
  profile files or in the shared content database (`%APPDATA%\DAZ 3D\cms`, case-sensitive search of its files; it is
  written when an instance closes, a shutdown checkpoint), and nothing new appeared under `DAZ 3D`. Search
  case-sensitively: the database holds Daz's own "Clothing-G9" product names. Other tests keep writing to explicit
  temporary paths without mapping anything.
- **Not every plugin keeps its settings per instance.** DazScriptServer keeps them in
  `HKCU\Software\DAZ 3D\DazScriptServer` and its API token in `%USERPROFILE%\.daz3d\dazscriptserver_token.txt`, both
  shared with the user's real Daz, and saves its settings when Daz closes. On 2026-12-04 a test that called
  `setPort(18899)` changed the user's stored port from 18811 to 18899 this way (restored to 18811 the same day with
  the user's approval, `reg.exe add` run outside the package). `daz-run` now compares both before
  and after each run and fails the run when they changed (it does not restore them: that is a registry write the user
  approves). Tests never call `setPort`, never regenerate the token, never change server settings.

## Packaged apps (Claude desktop app)

- A test server in a project-scope `.mcp.json` or a `-c` setting needs a name of its own, never `daz` or `blender`,
  which the user's own registrations have: on 2026-12-29 a call to a test server named `blender` was answered for the
  default mailbox and never reached the test server. Let the test read the scene and find a made-up object first.
- The Code tab shows a form only in a turn that the user started; in one started by another session it answers
  `cancel` within 39 ms, also while the session is on screen (`history.md`, item 87).
- The Claude desktop app is an MSIX package: new files its processes create under `%APPDATA%` and writes to `HKCU`
  may be virtualized into the package, and reads from inside it can see a stale copy.
- Start anything that must see or change the real locations (Daz itself, `reg.exe`, copies of Daz's logs) outside
  the package with `Invoke-CimMethod Win32_Process -MethodName Create`, and send its output to a file under `%TEMP%`
  or `work\`. `daz-run` starts its own inner part (`daz-run --inner`, which starts Daz) that way, through Windows
  PowerShell's `Invoke-CimMethod`: the crates `xtask` may use have no COM wrappers for WMI.
- PowerShell variable names are case-insensitive: a variable `$inner` overwrites a `[switch]$Inner` parameter.

## Blender

- Installed: `C:\Program Files\Blender Foundation\Blender 5.2\` and `...\Blender 5.3\` (5.2.6 LTS since 2026-12-16 and
  5.3.1 since 2026-12-08, both with Python 3.13.13; earlier rounds ran 5.2.3 or 5.2.5 and 5.3.0). 5.2 is unpacked from
  the official zip (no MSI record; the 5.2.5 backup `Blender 5.2.5-old` was removed on 2026-12-17 with the user's
  approval, and `Blender 5.2.3-old` on 2026-12-16), 5.3 is the MSI. The user has
  profiles for 5.2 and 5.3 (both have the Ropeway extension 0.5.0 since 2026-12-24, plan item 74).
- Headless runs: `blender.exe -b --factory-startup --python-exit-code 1 --python <script> -- <args>`, with
  `BLENDER_USER_RESOURCES` set to a temporary folder for that process only (`cargo xtask blender-run` does both).
- The extension under test: `cargo xtask blender-run` assembles `blender/ropeway` (at the repository root) plus the compiled module
  `dbb_format` (`build-blender-ext`) into a temporary folder named by `ROPEWAY_EXTENSION`; `tests/blender/_ext.py`
  copies it into that temporary profile's `extensions/user_default` and enables
  `bl_ext.user_default.ropeway`; it refuses to run when the user resource path is not the temporary one. Blender's
  extension build skips symlinks, so everything is copied, not linked.
- Exporting (5.2 and 5.3): `Object.use_dynamic_topology_sculpting` is true only while in Sculpt mode, and Edit and
  Sculpt mode changes reach the mesh data only back in Object mode (the exporter switches before reading).
  `PoseBone.matrix` includes constraints. `bpy.ops.mesh.sort_elements` works on meshes with shape keys (the
  vertex-order refusal test uses it). `convert_rotation_mode` exists only in 5.3: not used.
