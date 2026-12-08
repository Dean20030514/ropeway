# Live checks in Daz Studio and Blender

How to drive Daz Studio 6 (6.26.2026.30901 on the user's machine) and Blender 5.x for live checks. The safety rules in
`AGENTS.md` come first: nothing here permits touching the user's real profiles or content libraries without asking.
Notes marked "sibling" come from `..\DAZ汉化` (`docs/ai/agents/live-testing.md`); the rest were measured here.

## Drivers

| What | Command | Exit code |
|---|---|---|
| Blender, headless | `python -I tools/blender_run.py [--version 5.2\|5.3\|all] <script.py> [-- args]` | 0 all ok, 1 a run failed, 2 usage or Blender missing |
| Daz, isolated instance | `pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300] [-Then <check.py>] [-Keep]` | 0 ok and profile clean, 1 script or check failed, or profile/instance not clean, 2 driver error, 3 a Daz is already running |
| Rotation model vs Daz | `python -I tests/daz/check_probe.py work/daz-runs/<run>` (after a `tests/daz/probe_api.dsa` run) | 0 match, 1 mismatch |
| DazScriptServer | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\server_probe.dsa -Instance Server -Then tests\daz\server_check.py` | 0 server answers and refuses `/execute` without a token |
| Plan item 3, Daz side | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\export_g9.dsa -Instance Export -TimeoutSec 900` | 0 four packages and `truth.json` written |
| Plan item 3, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_g9.py -- --run work/daz-runs/<run>` | 0 every acceptance check passed |
| Importer on generated data | `python -I tools/blender_run.py --version all tests/blender/test_import_synth.py` | 0 ok (no Daz content) |
| Exporter on generated data | `python -I tools/blender_run.py --version all tests/blender/test_export_synth.py` | 0 ok (no Daz content) |
| Plan item 4, Blender side | `python -I tools/blender_run.py --version all tests/blender/export_g9_to_daz.py -- --src work/daz-runs/<Export run>/pkg-pose1 --out work/to-daz` | 0 exported, refusals checked; writes `work/to-daz/<52\|53>/` |
| Plan item 4, Daz side | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\load_g9.dsa -Instance LoadG9 -Job work\to-daz\job.json -Then tests\daz\check_load_g9.py -TimeoutSec 600` | 0 every acceptance check passed |
| Loading probe (plan item 4) | `python -I tests/daz/make_load_probe.py <pkg-rest> work/load-probe`, then `daz_run.ps1 -Script tests\daz\probe_load.dsa -Instance Load -Job work\load-probe\job.json` | 0 probe ran (findings below) |
| Materials on generated data | `python -I tools/blender_run.py --version all tests/blender/test_materials_synth.py` | 0 ok (no Daz content) |
| Plan item 5, Iray side | `python -I tests/daz/make_render_job.py work/render-job`, then `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\render_compare.dsa -Instance Render -Job work\render-job\job.json -TimeoutSec 2400` | make: 0 job written, 1 content missing; run: 0 Iray images, packages and `truth.json` written |
| Plan item 5, Blender side | `python -I tools/blender_run.py --version all tests/blender/render_compare.py -- --run work/daz-runs/<Render run> [--case <name>]` (set `DBB_BLENDER_TIMEOUT=1500`) | 0 every acceptance check passed; run all cases for the negative controls |
| Render probe (plan item 5) | `daz_run.ps1 -Script tests\daz\probe_render.dsa -Instance Probe` | 0 probe ran: renderers, render elements, properties and enum items |
| ERC probe (plan item 6) | `daz_run.ps1 -Script tests\daz\probe_erc.dsa -Instance Erc -TimeoutSec 900`, then `python -I tests/daz/check_erc.py work/daz-runs/<run> --negative` | 0 the rules of `dbb_format.formula` match Daz (findings below) |
| Plan item 6, Daz export | `daz_run.ps1 -Script tests\daz\jcm_g9.dsa -Instance Jcm -Job <job.json> -TimeoutSec 1200`, job `{"mode": "export"}` | 0 `pkg-rest` (controls) written; an export older than the current format cannot be read: export again |
| Plan item 6, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_jcm.py -- --run work/daz-runs/<export run>` | 0 poses recorded (native and Rigify); writes `jcm-poses-<5.2\|5.3>.json` |
| Plan item 6, Daz check | `daz_run.ps1 -Script tests\daz\jcm_g9.dsa -Instance Jcm -Job <job.json> -Then tests\daz\check_jcm.py -TimeoutSec 1200`, job `{"mode": "check", "poses": [<pose files>]}` | 0 every value within 0.001 of Daz, negative control fails |
| One-click send on generated data | `python -I tools/blender_run.py --version all tests/blender/test_link_synth.py` | 0 ok (no Daz content, no Daz) |
| Plan item 7, live round trip | `python -I tests/link_g9.py` (Daz and Blender together: one heavy group; about 2 minutes) | 0 the Daz run, `tests/daz/check_link_g9.py` and both Blender runs passed; 2 a Daz is open |
| Plan item 7 with the plugin | `python -I tests/link_g9.py --plugin` (the installed DLL must be `build\daz-plugin`'s) | 0 as above, plus the plugin's log lines and its presence removed on close; 2 also when the plugin is not installed |
| Plan item 12.1, one-click Send to Blender | `python -I tests/link_g9.py --quick [--plugin]` (needs the DLL with `DbbQuickSendToBlenderAction` installed) | 0 as above, both rounds sent the one-click way with no message box or dialog, the status line logged twice |
| Plan item 12.1, negative control | `python -I tests/quick_send_dialog.py` (two isolated Daz runs) | 0 the report box is logged when nobody listens, the options dialog closes Daz when no settings are saved |
| Plan item 12.1, the one-click menu item | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\quick_action.dsa -Instance QuickAction -Job <job.json>` with `{"plugin": true}` (needs no content directory, so it runs while Ferry is installed for real) | 0 and by hand: `result.json` lists `DbbQuickSendToBlenderAction` ("Send to Blender", group Bridges, `&File/Send To`) in the one File > Send To submenu, `DbbNoSuchAction` null; `daz-log.txt` has "Send to Blender: prompts are off (-noPrompt), so <repo>/.../Send to Blender.dsa was not run" (without the job: "... was not found") |
| Plan items 12.2 and 12.3 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_content_dirs_synth.py` (and `test_link_synth.py`) | 0 ok (no Daz content, no Daz) |
| Plan item 12.4 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_attach_synth.py` | 0 ok, with its negative controls (no Daz content, no Daz) |
| Plan item 12.4, Daz side | `daz_run.ps1 -Script tests\daz\attach_g9.dsa -Instance Attach -TimeoutSec 2400` (G9, G9 Base Shirt, Mavick Hair; `-Job` with `{"sliders": true}` keeps every slider group, as the one-click send does; about 10 minutes) | 0 every package written (`result.json`); `truth.json` for the next row |
| Plan item 12.4, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_attach_g9.py -- --run work/daz-runs/<run>` | 0 the shirt and the hair sent alone attach to Genesis 9 and match Daz within 0.001 cm at rest and in 3 poses, the changed figure's shirt comes in on its own; writes `attach-check-<version>.json` |
| Plan item 12.3, Rigify enabled by the button | `python -I tools/blender_run.py --version all tests/blender/rigify_auto_g9.py -- --pkg work/daz-runs/<Jcm run>/pkg-rest` | 0 ok, with its negative control |
| Resident-loop probe (plan item 7) | `daz_run.ps1 -Script tests\daz\probe_resident.dsa -Instance Resident` | 0 probe ran (findings below); `probe_timer.dsa` writes `done.json` from a timer only, so it times out by design (that was the finding) |
| Geografts on generated data | `python -I tools/blender_run.py --version all tests/blender/test_graft_synth.py` | 0 ok (no Daz content) |
| Plan item 8.1, Daz export | `daz_run.ps1 -Script tests\daz\export_graft.dsa -Instance Graft -TimeoutSec 1200` | 0 four packages and `truth.json` (weld data, cached meshes of both targets and both grafts) written |
| Plan item 8.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_graft.py -- --run work/daz-runs/<Graft run>` | 0 every welded-mesh check passed; writes `graft-check-<version>.json` |
| Plan item 8.1, back to Daz (Blender) | `python -I tools/blender_run.py --version all tests/blender/export_graft_to_daz.py -- --src work/daz-runs/<Graft run>/pkg-rest --out work/to-daz-graft` | 0 written: `work/to-daz-graft/<52\|53>/expected.json` |
| Plan item 8.1, back to Daz (Daz) | `daz_run.ps1 -Script tests\daz\load_graft.dsa -Instance LoadGraft -Job work\to-daz-graft\job.json -TimeoutSec 900`, then `python -I tests/daz/check_load_graft.py work/daz-runs/<run>` | 0 every check passed, negative controls included |
| Geograft probes (plan item 8.1) | `daz_run.ps1 -Script tests\daz\probe_graft<n>.dsa -Instance Graft` (n = empty, 2, 3, 4) | 0 probe ran (findings below) |
| Sliders on generated data | `python -I tools/blender_run.py --version all tests/blender/test_sliders_synth.py`; the constraint stack alone: `tests/blender/probe_slider_rig.py` | 0 ok (no Daz content) |
| Plan item 9.1, Daz export | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "export"}` | 0 `pkg-sliders`, `pkg-plain` and `truth-export.json` written (about 50 s of script time) |
| Plan item 9.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_sliders_g9.py -- --run work/daz-runs/<export run>` | 0 combinations recorded; writes `sliders-combos-<5.2\|5.3>.json` and the vertex files into the export run |
| Plan item 9.1, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "check", "combos": [<both combination files>]}`, then `python -I tests/daz/check_sliders_g9.py work/daz-runs/<check run>` | 0 every combination within 0.001 cm (vertices, bones) and 0.001 (values), negative controls fail |
| Plan item 9.2, slider export on generated data | `python -I tools/blender_run.py --version all tests/blender/test_slider_export_synth.py` | 0 ok (no Daz content) |
| Plan item 9.2, Blender side | `python -I tools/blender_run.py --version all tests/blender/roundtrip_sliders_g9.py -- --run work/daz-runs/<9.1 export run>` | 0 combinations exported; writes `roundtrip-combos-<5.2\|5.3>.json` and one package per combination into the export run |
| Plan item 9.2, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "roundtrip", "combos": [<both roundtrip combination files>]}`, then `python -I tests/daz/check_sliders_g9.py work/daz-runs/<roundtrip run>` | 0 every combination loaded with the loader within 0.001 cm, slider own values within 1e-6, negative controls fail |
| Plan item 9.3a, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_arkit_g9.py -- --run work/daz-runs/<9.1 export run>` | 0 ARKit combinations recorded and exported; writes `arkit-combos-<5.2\|5.3>.json`, `arkit-roundtrip-<5.2\|5.3>.json`, the vertex files and one package per send-back combination into the export run |
| Plan item 9.3a, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800 -Then tests\daz\check_arkit_g9.py`, job `{"mode": "check", "combos": [<both arkit-combos files>]}`, then the same with `{"mode": "roundtrip", "combos": [<both arkit-roundtrip files>]}` | 0 every combination within 0.001 cm, signed names point as Genesis 9's formulas do, own values within 1e-6 after the send-back, negative controls fail. Since the 10.4 rig change (2026-12-07) `rigify-20-amp30-posed` fails by 0.62 cm: Blender's dual quaternion skinning picks hemispheres unlike Daz where two bones turn about 172 degrees apart; a known limitation, left failing (user decision 2026-12-07; plan.md, 10.4, the item 9 rerun findings) |
| Plan item 9.3b (Blender only, no Daz run) | `python -I tools/blender_run.py --version all tests/blender/check_facecap_g9.py -- --run work/daz-runs/<9.1 export run>` | 0 head relative to the chest within 0.5 degrees of the recording for both file kinds, axes and signs right on the body mesh, head off leaves the bones alone, negative controls fail; writes `facecap-<5.2\|5.3>.json` into the export run |
| Plan item 9.3d, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_arkit_bake_g9.py -- --run work/daz-runs/<9.1 export run>` | 0 Basis and 52 keys within 0.001 cm of the figure (also after the user set sliders, posed, keyed), the figure unchanged, FBX export and import keep every name, a posed Rigify rig changes nothing; writes `arkit-bake-<5.2\|5.3>.json` and the vertex files into the export run |
| Plan item 9.3d, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800 -Then tests\daz\check_arkit_bake_g9.py`, job `{"mode": "check", "combos": [<both arkit-bake files>]}` | 0 Basis and every key within 0.001 cm of Daz with the sliders the name gives, negative controls fail |
| Scale and `inherits_scale` vs `pose.py` | `daz_run.ps1 -Script tests\daz\probe_scale.dsa -Instance Scale`, then `python -I tests/daz/check_scale.py work/daz-runs/<run>` | 0 the model matches Daz, full inheritance does not |
| Plan item 10.1, Daz side | `git cat-file blob <commit before plan item 10>:daz/Scripts/DazBlenderBridge/dbb_export.js` into `work\old-exporter\dbb_export.js` (cmd redirection keeps the bytes), then `daz_run.ps1 -Script tests\daz\anim_g9.dsa -Instance Anim -Job <job.json> -TimeoutSec 2400`, job `{"oldExporter": "<that copy>"}` | 0 `pkg-anim`, `pkg-static`, `pkg-partial`, `pkg-action`, `pkg-old` and `truth/` written, the exports kept every key |
| Plan item 10.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_anim_g9.py -- --run work/daz-runs/<run>` | 0 every compared frame within 0.001 cm (vertices, bones) and 0.001 (values), timing and keys right, negative controls fail; writes `anim-check-<version>.json` |
| Plan item 10.2 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_animation_export_synth.py` and `tests/blender/test_driver_euler.py` | 0 ok (no Daz content) |
| Plan item 10.2, Blender side | the 9.1 Daz export first (its `pkg-sliders` must hold the figure node), then `python -I tools/blender_run.py --version all tests/blender/anim_to_daz_g9.py -- --run work/daz-runs/<export run>` | 0 five scenarios exported and every frame recorded; writes `anim-combos-<5.2\|5.3>.json` and `anim-<5.2\|5.3>/` (packages, mailbox with one waiting request) into the export run. Each Daz run below takes a request: run this again before repeating one |
| Plan item 10.2, Daz check | `daz_run.ps1 -Script tests\daz\anim_to_daz_g9.dsa -Instance AnimToDaz -Job <job.json> -TimeoutSec 3000`, job `{"combos": [<both anim-combos files>]}`; then the plugin leg (installed plugin) with job `{"plugin": true, "mailbox": "<export run>/anim-plugin-mailbox", "request": "<the 5.3 request file>", "scenario": "native", "combos": [<the 5.3 anim-combos file>]}` (instance AnimPlugin); then `python -I tests/daz/check_anim_to_daz_g9.py work/daz-runs/<AnimToDaz run> work/daz-runs/<AnimPlugin run>` | 0 every frame within 0.001 cm and 1e-6 (own values), timeline, keys, locks and the blocked list right, the mailbox with and without the plugin, negative controls fail; writes `anim-check.json` |
| Plan item 10.3 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_vertex_cache_synth.py` | 0 ok (no Daz content) |
| Plan item 10.3, Daz side | `daz_run.ps1 -Script tests\daz\sim_g9.dsa -Instance Sim -TimeoutSec 3600` | 0 `pkg-sim`, `pkg-nosim`, `pkg-action` and `truth/` written, the exports kept every key, the time and the simulation |
| Plan item 10.3, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_sim_g9.py -- --run work/daz-runs/<run>` | 0 the shirt at every frame and the family at three within 0.001 cm, negative controls fail, the simulation did not blow up; writes `sim-check-<version>.json` |
| Plan item 10.4 (Blender only, no Daz run) | `python -I tools/blender_run.py --version all tests/blender/check_rigify_anim_g9.py -- --run work/daz-runs/<10.1 anim run>` | 0 at FK every frame within 0.001 cm (bones, the body's vertices at six frames), at IK the joints within 0.01 cm, keys and muted curves right, the limbs left at FK, negative controls fail; writes `rigify-anim-check-<version>.json` |
| Undo after loading clothing | `python -I tests/daz/make_undo_job.py work/undo-job`, then `daz_run.ps1 -Script tests\daz\undo_clothing.dsa -Instance UndoCloth -Job work\undo-job\job.json -TimeoutSec 900`, then `python -I tests/daz/check_undo_clothing.py work/daz-runs/<run> [--baseline <run before a change>]` | 0 no prop comes back, the pose and the hold's other changes undo, Load from Blender is one undo step, the fit unchanged (no Daz content in the package) |
| Undo after loading an animated package | `tests/blender/anim_to_daz_g9.py` first (its packages), then `daz_run.ps1 -Script tests\daz\undo_timeline.dsa -Instance UndoTimeline -Job <job.json> -Then tests\daz\check_undo_timeline.py -TimeoutSec 900`, job `{"manifest": "<export run>/anim-5.3/native/manifest.json", "oldScripts": "<folder with dbb_import.js and dbb_export.js from before a change>"}` (`oldScripts` optional: the negative control) | 0 undo gives the frame rate, both ranges and the time back, redo loads them again, Load from Blender is one undo step, the old loader fails |

- Plan item 4's `work/to-daz/job.json`: `{"packages": [<52 manifest>, <53 manifest>], "sourceMorphs": [[name, value],
  ...], "wrongManifest": <a daz_to_blender manifest>}`. `sourceMorphs` are the morph values of the figure the Export
  run sent to Blender (its `result.json` `info.morphValues`, non-zero ones): see "Loading what Blender wrote".
  After a format version change, export again and point `wrongManifest` at the new run: an older 0.x package is
  refused for its version, not for its direction.

- Plan item 8.1's `work/to-daz-graft/job.json`: `{"packages": [<52 expected.json>, <53 expected.json>]}`.

- `blender_run.py` passes `--result <tmp>/result.json` after `--`; the script writes `{"ok": true|false, ...}` there.
  Timeout: `DBB_BLENDER_TIMEOUT` seconds (default 600). It also sets `DBB_MAILBOX` to a temporary folder: Export to
  Daz sends by default, and on 2026-12-05 a test that called it without `send=False`, before this was set, left two
  requests in the user's shared mailbox (`%TEMP%\DazBlenderBridge\mailbox`, created by that run and removed the same
  day). `tests/blender/test_link_synth.py` fails when the default mailbox is the shared one.
- `daz_run.ps1` copies the script to `work\daz-runs\<yyyyMMdd-HHmmss>-<Name>\job.dsa` next to `job.json`
  (`{"repoRoot": ...}` plus the `-Job` file's fields). The script finds that folder with
  `new DzFileInfo(getScriptFileName()).path()`, writes `result.json` (`{"ok": true|false, ...}`, ASCII only, see
  below) and then `done.json`. The driver then closes Daz, copies `log.txt` to `daz-log.txt`, restores the real
  profile files and removes the instance folder and key (`-Keep` leaves them). `summary.json` records all of it.
- `-Then <check.py>` runs `python -I <check.py> <run folder>` after `done.json`, while Daz is still open and idle
  (at most 120 s; output in `then.txt`). Use it for anything that must talk to the running Daz, such as HTTP.
- `daz_run.ps1` refuses to start while any Daz runs: never close the user's Daz to make room, ask.
- A run of `probe_api.dsa` takes about 25 s of script time (Genesis 9 loads in 9 to 13 s); the whole round about 40 s.

## Daz: isolated instances

- Start: `"C:\Program Files\DAZ 3D\DAZStudio6\DAZStudio.exe" -instanceName Bx<Name> -noPrompt -noCMSWarning [file]`.
  The instance has its own folder `%APPDATA%\DAZ 3D\Studio6 [Bx<Name>]` (with a space) and its own registry key
  `HKCU\Software\DAZ\Studio6[Bx<Name>]` (no space), including its own `StartupScript.dsa`.
- A `.dsa` given on the command line runs once the UI is up; the log then says `Script executed successfully: <path>`
  or reports the error. Daz does not exit by itself afterwards.
- `-noPrompt` makes Daz exit as soon as a dialog window opens (a `DzBasicDialog` such as a script's options dialog;
  logged "ScriptBasicDialog(DzBasicDialog) displayed while -noPrompt is used"). A `MessageBox` does not: it is answered
  with its default button at once, the script goes on, and the log gets `MessageBox::<Information|Warning|...> ::
  <caption> : <text>` (seen 2026-12-07, tests/quick_send_dialog.py). So "Daz did not exit" proves no dialog window
  opened, and "no `MessageBox::` line" proves no message box. Use it for scripted export/import checks; check dialogs
  without it (sibling).
- A fresh instance without `-noPrompt` shows the Improvement Program consent prompt. It is the user's choice: leave it
  (sibling).
- After each round remove every `Studio6 [Bx*]` folder and `Studio6[Bx*]` key you created, and say what was removed
  (`daz_run.ps1` does this and lists it in `summary.json`).
- PowerShell paths containing `[...]` need `-LiteralPath`; otherwise `Copy-Item` and `Test-Path` silently do nothing.
  `-like` patterns treat `[` as a wildcard: compare with `.Contains()`.

## Daz: side effects on the real profile

- Every run adds its file to the real profile's `RecentFiles.txt`; the sibling also saw `customactions.dsx` rewritten
  (unchanged in this repository's runs on 2026-12-04). `daz_run.ps1` backs both up (with `StartupScript.dsa`,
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
  the user's approval, `reg.exe add` run outside the package). `daz_run.ps1` now compares both before
  and after each run and fails the run when they changed (it does not restore them: that is a registry write the user
  approves). Tests never call `setPort`, never regenerate the token, never change server settings.

## Packaged apps (Claude desktop app)

- The Claude desktop app is an MSIX package: new files its processes create under `%APPDATA%` and writes to `HKCU`
  may be virtualized into the package, and reads from inside it can see a stale copy.
- Start anything that must see or change the real locations (Daz itself, `reg.exe`, copies of Daz's logs) outside
  the package with `Invoke-CimMethod Win32_Process -MethodName Create`, and send its output to a file under `%TEMP%`
  or `work\`. `daz_run.ps1` relaunches itself that way.
- PowerShell variable names are case-insensitive: a variable `$inner` overwrites a `[switch]$Inner` parameter.

## Daz Script (DS 6.26, measured with `tests/daz/probe_api.dsa`)

- The engine is Qt 6 `QJSEngine` with ES7 (`const`, arrow functions, classes, `for...of`); `JSON` is built in.
- **Text files are Latin-1.** `DzFile.write` turns every character above U+00FF into `?`. Write JSON with every
  character above U+007F escaped (`s.replace(/[\u007f-\uffff]/g, c => "\\u" + ("000" + c.charCodeAt(0).toString(16)).slice(-4))`),
  or write `unescape(encodeURIComponent(s))` to get UTF-8 bytes. Both were checked. The DS4 reference also lists
  `DzFile.writeUtf8` (not tried in DS6).
- **Rotations.** `DzQuat` is the conjugate of the Hamilton quaternion (`q.multVec(v)` = Hamilton `q* v q`); the bone
  rotation model is in `format/SPEC.md` "Space and units" and `src/dbb_format/rotation.py`. It matched four posed
  Genesis 9 bones (rotation orders XYZ, XZY, YZX) within 5e-8 and a child bone's world position within 4e-6 cm; the
  three wrong variants (no conjugation, reversed order, `O^-1 R O`) all fail the check.
- `DzMatrix3` (`getWSTransform()`) is 3x4 with fields `m11` to `m34`, acting on column vectors, translation in `m14`,
  `m24`, `m34`.
- `bone.getRotationOrder()` returns an object; `String(...)` gives `"YZX"`.
- Geometry: `figure.getObject().getCurrentShape().getGeometry()` is a `DzFacetMesh`: `getNumVertices()`,
  `getVertex(i)`, `getNumFacets()`, `getFacet(i)` (fields `vertIdx1` to `vertIdx4`, `uvwIdx1` to `uvwIdx4`,
  `materialIndex`, `faceGroupIndex`), `getUVs()` (a `DzUVSet`: `getNumValues()`, `getPnt2Vec(i)`). `uvwIdx*` index
  the UV set, which has more values than the mesh has vertices (seams: Genesis 9 has 25182 vertices, 27087 UVs).
  How triangles look in `getFacet` is not checked yet (Genesis 9 has none).
- Asset URLs: figures, meshes, UV sets, skin bindings, bones and morphs have `assetUri` and `assetId` properties (not
  `getAssetUri()` methods), percent-encoded like DSON: `/data/Daz%203D/Genesis%209/Base/Genesis9.dsf#Genesis9`.
  `App.getAssetMgr().getAssetUriForNode(node)` gives the same.
- Skin: `figure.getSkinBinding()`; `getBoneBinding(i).getWeights()` is a `DzWeightMap` (`getNumWeights()`,
  `getFloatWeight(i)`) with one entry per vertex, mostly zero (Genesis 9: 3.5 million entries, 62282 non-zero): keep
  only non-zero weights. Binding modes: see the skin enums below.
- Morph deltas load lazily: every Genesis 9 morph reported `usesDeferredLoading()`; before `loadDeltas()` the 1207
  morphs held 5330 deltas, after it 3.04 million.
- Materials: `shape.getMaterial(i)` is a `DzUberIrayMaterial` with 121 properties; image maps through
  `property.getMapValue().getFilename()`.
- Timings for Genesis 9: loading the figure 9 to 13 s, all vertices 50 ms, all facets 160 ms, all weights 1.8 s,
  loading the deltas of all 1207 installed morphs 5.7 s.
- Modules: `require(<absolute or relative path>)` loads a CommonJS file (`module.exports`); `include()` is broken in
  6.26 ("Legacy Include"). `DzScript.execute(args)` runs another script, which reads `getArguments()`.
- Plain objects (sibling DazBlenderMCP, DS 6.26.2026.30901, 2026-12-05, its commit 29c0a32): `Object.prototype`
  carries getter-only accessors named after the Qt signals of the registered widget classes. Most have the signature
  in the name (`clicked(int)`), `selected` is bare, and the set changes with the classes and plugins loaded
  (`Object.getOwnPropertyNames(Object.prototype)` lists them). Outside strict mode `obj.selected = true` on a plain
  object is ignored without an error and the key is missing from the JSON; an object literal (`{selected: true}`),
  `Object.defineProperty` and objects from `Object.create(null)` are not affected. DazBlenderMCP lost the "selected"
  flag of its scene summaries this way. Here the exporter's maps keyed by Daz names (material property labels,
  `skin.weights` bone names, morph and control ids, node keys) would drop a key named like that; none seen so far.
- Since DAZ Script 6.25 every object has `className()` and `inherits()`, plain objects and arrays too (a plain
  object's `className()` is `"Object"`): tell Daz objects from plain ones by `className() !== "Object"`, not by
  `typeof x.className` (sibling, same date).
- `setBusyCursor()` is a slot of the running script's `DzScriptContext`, like progress and undo: a busy cursor a
  script set is gone once the script returns (sibling, same date). The plugin's `uiBusy()` sees it only while that
  script runs.
- Cached geometry: at base resolution (the shape's LOD, "Resolution Level", at 0) `getCachedGeom()` has the base
  vertex count and order after `object.forceCacheUpdate(node, false)`. At "High Resolution" it is subdivided only once
  the event loop has run after the level changed: `forceCacheUpdate(node, false)` then `processEvents()` (alone, with
  `isRender` true, or `finalize()`, it keeps the base resolution; plan item 8.3, see "Daz: HD shapes").
- Properties: `getValue()` includes what ERC controllers add, `getRawValue()` is the property's own value and
  `setValue()` sets that. Genesis 9 loads with `l_eye`/`r_eye` Y rotation at -3/+3 from ERC: `setValue(0)` does not
  remove it, and eyelid correctives driven by it stay on (about 0.17 mm on 624 vertices). Pose-driven test: follow
  `getController(i).getProperty()`, `getLinkProperty()` and `getFollowProperty()` to a node transform channel.
- Colours: `getFloatColorValue()` is linear 0–1, `getColorValue()` 0–255 sRGB. `getMaterialName()` gives the type,
  e.g. `Iray Uber`, `PBRSkin`.
- Skin enums: `getBindingMode()` General 0, Local 1, Blended 2; `getGeneralMapMode()` Linear 0, DualQuat 1. Genesis 9
  is General with DualQuat.
- Genesis 9 loads as a family: the figure plus fitted `Genesis9Eyelashes`, `Genesis9Tear`, `Genesis9Eyes`,
  `Genesis9Mouth`, `G9EyebrowCards`. Fitted clothing (G9 Base Shirt) follows through its own rotation channels, with
  bone centres equal to the figure's; eyes and mouth follow the target bone's world transform with their own channels
  at 0. `Genesis9Mouth` has extra bones `tongue01`-`05`, and brow bones whose centres differ from the figure's (no
  weights). Fitted items carry projected morphs that follow the figure's morph of the same name.
- Auto-follow: Daz adds a projected morph to fitted figures (eyelashes, eyes, brows, clothing) when the figure's morph
  becomes non-zero, but only from the event loop: nothing appears until `processEvents()` (`Scene.update()`,
  `node.update()`, `forceCacheUpdate()` do not do it). Right after loading Genesis 9 the eye-look morphs driven by the
  eye convergence (`facs_bs_EyeLookOut*` at 0.1) are missing on the followers until then, about 0.12 mm on the
  eyelashes. Values of existing follower morphs follow bone and morph changes at once (`tests/daz/probe_autofollow.dsa`).
- Viewport capture: `MainWindow.getViewportMgr().getActiveViewport().get3DViewport()` has `setCamera()` and
  `captureImage(w, h)`, which ignores the size and returns the viewport at device pixels (770x852 logical, 1155x1278
  captured at 150 %). A new `DzBasicCamera` starts with the active view's orientation: set its channels.
- Export timings (Genesis 9 with the shirt, 7 objects): about 4 s per package, of which 3.6 to 4 s is writing JSON
  (about 30 MB of text); measuring 5 morphs 0.1 s.
- `new DzWidget(w).findChildOfWidget(name)` reaches inner widgets; walking `getChildrenOfWidget` recursively hangs Daz
  (sibling).
- Exit: `Process.CloseMainWindow()` closes a fresh Daz in about 15 s. Save a modified scene first, or Daz asks.
  Daz's `log.txt` is flushed late (sibling).

## Daz: loading what Blender wrote (DS 6.26, `tests/daz/probe_load.dsa`, `tests/daz/load_g9.dsa`)

- `App.getContentMgr().openFile(path, true)` merges a `.dsf` or `.duf` into the scene from any folder, also one that
  is not a content directory. `contentDirectoryIsMapped(path)` and `isDirectoryMapped(path)` tell whether it is one.
  A file outside the content directories gets an asset URI like `/C%3A/Users/.../x.dsf#name`.
- A morph `.dsf` merged on its own logs "Parent for modifier not found (parent: )": its scene instance has no parent.
  A small loader `.duf` (asset type `scene_subset` or `preset_properties`, both work) with `scene.modifiers`
  `[{"id": "<name>-1", "url": "<asset id or file URL>#<name>", "parent": "name://@selection:"}]` attaches it to the
  selected figure; at value 1 it moved Genesis 9 by the deltas within 1.5e-5 cm. Material presets in the user's
  library use the same `name://@selection:` parent.
- A `scene.modifiers` id equal to the library id is a "Duplicate id found" error: Daz's own morph files use
  `<name>-1` (rechecked in shipped Genesis 9 morphs).
- Merging a morph file again after rewriting it keeps the deltas Daz cached. `DzMorphDeltas` (`modifier.getDeltas()`)
  replaces them in place: `removeAllDeltas()`, then `addDelta(index, new DzVec3(x, y, z))` per delta
  (`getNumDeltas()`, `getDeltaIndex(i)`, `getDeltaVec(i)` read them). What a saved scene then holds is not tested.
- A pose preset sets raw values: what ERC adds comes on top (Genesis 9's eyes: the preset's 1 degree showed as
  1 - 3), and locked channels ignore `setValue()`; `lock(false)`, `setValue()`, `lock(true)` works. Setting
  raw += target - `getValue()` reaches the target in one pass for the eyes. Genesis 9: 138 bones, 294 locked
  translation channels, 52 locked rotation channels, all 414 rotation channels clamped (limits on), hip translation
  not locked. `dbb_import.js` applies the preset, then corrects every channel this way.
- `DzScript.execute(args)` returns `true`; `DzScript.result()` gives `null` afterwards, so a calling script does not
  get the called script's return value.
- Bone transforms: `getWSTransform()` maps (rest point - `getOrigin()`) to the posed point, so rest-to-posed is
  `M * T(-origin)`; at rest it is the identity for every Genesis 9 bone except the eyes (3 degrees by ERC).
- Comparing Daz rotation matrices (float32): take the angle as `atan2(|antisymmetric part|, (trace - 1) / 2)`;
  `acos((trace - 1) / 2)` alone showed 0.08 degrees for matrices that agree within 1e-5 degrees.
- Morphs that adjust the rigging (`body_bs_ProportionToesLength`, nose asymmetry morphs) move bone centres. A pose
  comparison against Blender needs the figure with the same morph values as the one sent to Blender: without them
  toe and nostril heads differed by 0.2 cm.
- Timings: loading the morph (loader file, deltas) 0.2 to 0.4 s, the menu script with morph and 138-bone pose 0.25
  to 0.5 s.

## Daz: ERC formulas (DS 6.26, `tests/daz/probe_erc.dsa`, `tests/daz/check_erc.py`)

- `DzERCLink` fields: `type`, `scalar`, `addend`, `keyInterpolation`, `active`; keys through `getNumKeyValues()`,
  `getKey(i)`, `getKeyValue(i)`, `getKeyParamT/C/B(i)` (all 0 on Genesis 9), `getKeyOpValue(x)` evaluates the spline.
  Types seen: 0 DeltaAdd and 5 Add (both add), 3 Multiply, 6 Keyed (spline). Interpolation 0 linear, 1 constant,
  2 TCB.
- Measured rule (24 random poses, every Genesis 9 property the graph reaches, worst relative error 2.75e-7): value =
  clamp((raw + sum of add inputs `scalar * x + addend` or spline(x)) * product of multiply inputs, min, max). TCB
  splines are Hermite pieces with slope 0 at both end keys and Catmull-Rom slopes inside; outside the keys they hold
  the end values. `format/SPEC.md` "Controls" has the rule; `src/dbb_format/formula.py` implements it.
- Aliases (`isAlias()`, `getAliasTarget()`): a bone's alias of a morph reads the target. Anomaly: Daz reads some
  Genesis 9 Flex morphs (`body_bs_Flex*`, aliased on bones) at twice the formula (clamped), which ones depending on
  what the script did before (one run: hamstring, triceps, calf, upper back; another: biceps). Within one script run it
  is repeatable. The exporter writes the formula; on base Genesis 9 the Flex correctives are 0 anyway
  (`FlexionAutoStrength` is 0), so nothing exported changes.
- Genesis 9 counts: 280 pose-driven morphs with deltas, 111 of them not constant (103 `body_cbs_*`, 8 `facs` eye
  look); 327 bone channels with formulas, 30 of them pose-driven (twist bones, metatarsals, eyelids, pectorals);
  316 channels follow non-pose controls (expressions, shapes) and are exported as their current values.
- Blender drivers (5.2.3, 5.3.0): an expression longer than 255 characters is cut without an error, so the importer
  checks `driver.expression` after setting it. A simple expression (`is_simple_expression`, no Python) accepts
  conditionals, `clamp()` and parenthesized negative numbers, not `**`; `formula.driver_expression` writes splines in
  Horner form (longest Genesis 9 expression 243 characters).
- The check in Daz turns limits and locks off (`setIsClamped(false)`, `lock(false)`): Blender has neither, and
  Genesis 9 limits every rotation. A Blender pose beyond Daz's limits therefore drives the correctives further than
  Daz would let the bone go. It also sets raw += target - `getValue()` when they differ (the eyes' -3/+3 degrees;
  `rawAdjustedChannels` lists 376 channels because float32 rounding of random values already exceeds its 1e-6
  threshold).
- Driver variables (TRANSFORMS, rotation mode Auto) on a bone in an Euler mode read, of the two triples of the
  rotation, the one with the smaller sum of absolute angles, shifted by whole turns toward the bone's own Euler
  channels (`compatible_eul` with half-turn thresholds since Blender 3.6), so the middle angle may pass 90 degrees.
  With Rigify moving the Daz bones by constraints the bones' own channels stay 0 and the drivers still read a triple
  past 90 for some poses (r_thigh, spine2): the exporter takes the same triple (`rotation.channels_near`), otherwise
  Daz read other channels (twist off by 42 degrees, correctives off by up to 1.6).
  **Corrected in plan item 10.2** (`tests/blender/test_driver_euler.py`, Blender 5.2.5 and 5.3.0, 600 bones a
  constraint turns away from their own channels): the earlier model (each triple shifted toward the own channels,
  the closer one; thresholds from before 3.6) agreed in 298 of 600, the new one in 600. With own channels 0, as above,
  the two agree, so plan item 6's runs could not tell them apart; an IK-turned cube bone with own channels
  [60, 10, 5] read X -67.5 where the old model wrote 112.5 (corrective 0 instead of 1, 0.5 cm). The reference is the
  bone's own channels only: with the sliders' offset (Copy Rotation, Add) in it 527 of 600 agreed.
- Plan item 6 acceptance (run 20261205-044815-Jcm): 31 native and 24 Rigify poses from each of Blender 5.2.3 and
  5.3.0, 115 correctives and 30 driven channels each, worst 9.3e-5 (correctives) and 7.2e-5 relative (driven
  channels, 0.0013 degrees at 18.67); Daz load 11.8 s, setting and reading 55 poses 5-7 s.

## Daz: user controls and bone pivots (DS 6.26, plan item 9, `tests/daz/probe_pivot.dsa`)

- Run: `daz_run.ps1 -Script tests\daz\probe_pivot.dsa -Instance Pivot -TimeoutSec 900` (about 80 s of script time),
  then read `pivot.json` in the run folder. It lists every bone pivot property with controllers and, for each visible
  control under `/Pose Controls` and `/Actor`, what setting it to its extremes moves.
- `DzBone.getOriginX/Y/ZControl()` and `getEndX/Y/ZControl()` are scriptable properties; their value is the centre or
  end coordinate (cm, figure space) and `getOrigin()` follows it. On Genesis 9, 834 of them on 143 bones have ERC
  links (all DeltaAdd, sources are morph values; 20 on Genesis9Mouth); no formula drives `getOrientX/Y/ZControl()`.
- Run 20261206-011531-Pivot: face controls move centres in 233 of 389 settings (median of the per-setting maximum
  0.29 cm; tongue 2.2 cm, lips 1.4 cm, cheeks 1.1 cm), and in 122 cases the same control also rotates that bone; body
  pose controls only through the breast controls (0.42 cm); shapes up to 23 cm (Proportion Legs Length). Followers'
  bones (eyelashes, tear, brows, mouth) move with Genesis 9's. Restoring every value brought all bones back.
- Census from the plan item 6 graph (run 20261205-035645-Erc): the 316 bone channels that follow non-pose controls
  have at most 6 direct inputs, depth at most 4, at most 33 visible controls upstream; all their links are DeltaAdd
  except two Keyed ones.

## Sliders in Daz and Blender (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 9.1)

- Blender 5.2 and 5.3 give a new driver's F-curve two Bezier keys on the identity line, which turn values within about
  1e-4 of 0 into 0 (3e-5 came out 0.0; a moved joint centre is often that small). The importer clears them
  (`importer.new_driver`); `test_sliders_synth.py` checks for keyless curves and an exact 3e-5.
- Follow links (`getFollowProperty()`): a property with ERC links of its own that also follows another gets the
  followed property's change from its default added (`getFollowValue()`; Genesis 9 Mouth's `facs_bs_TongueOut`,
  tongue centres off by up to 1.88 cm without it).
- Projected morphs, and the ERC links from them to fitted figures' bone centres, appear only after the target morph has
  been non-zero (event loop): the exporter primes first and reads fitted figures' formulas after that (tongue centres
  off by 0.004 cm otherwise). Daz projects a morph only once its value is non-zero, so a combined corrective
  (`facs_cbs_EBR_NSR` = blink x factor nose sneer) needs its factor set too (`primeValue`; probe 2026-12-06: own value
  1 alone made nothing, both inputs or own value plus factor made the eyelashes' and tear's copies). Ones with no
  deltas there are not made at all (`facs_cbs_MP_*`, `JO_*` on the eyelashes): eyelashes and tear now carry 16 of
  Genesis 9's 25, before 8 (vertex errors 0.1-0.26 cm in 3 combinations).
- The Daz check keeps the limits of channels only formulas drive: Blender clamps the exported control the same way
  (`l_eyelidlower` XRotate stops at -10 when presets add up past it; 0.31 degrees off when unlimited).
- `inherits_scale` is false on 137 of Genesis 9's 138 bones (all but `hip`). Daz then moves a bone with its parent's
  scale without scaling it: centre where `W_parent * T(center + translation)` puts it, linear part the rotation of
  `W_parent`'s (polar decomposition) times the bone's own (`tests/daz/probe_scale.dsa`, run 20261206-034238-Scale:
  2.7e-5 cm; full inheritance 17.7 cm off). `pose.py` follows this since 0.9; Blender bones stay `FULL`, and the
  channels written for Daz carry the scale Blender's inheritance gives each bone.
- Rigify's IK stretch (default on) scales Daz bones when an IK target is out of reach. With the rule above the bones
  then match Daz within 0.0002 cm, but the vertices that blend bones of different scale do not (run
  20261206-033610-Sliders: 20 of 25 Rigify combinations, up to 0.51 cm, 2038 of 25182 body vertices; every scaled
  combination fails, every unscaled one passes, in 5.2.5 and 5.3.0). Single-bone vertices and those blending bones of
  equal scale are exact, so it is how dual-quaternion skinning blends scale. Blender's rule (scale matrices about each
  bone's head blended linearly, then the blended rigid dual quaternion) reproduces Blender exactly; it, linear blend
  skinning, scale about the origin, scale after the rigid part, per-bone full transforms as dual quaternions and three
  other variants all miss Daz (best median 0.0015 cm). Not solved: the limbs start with IK stretch off instead (user
  decision 2026-12-06, plan item 9; `rigify_rig.stretch_off`).
- IK_Stretch = 0 alone still stretches a limb by up to 3.5%: Rigify gives the MCH IK chain bones `ik_stretch = 0.1`.
  `stretch_off` drives each IK chain bone's `ik_stretch` by the limb's switch (`0.1 * IK_Stretch`) and sets the
  switch and its default to 0. The Blender check fails if a switch or an IK bone is not 0; its stretch negative control
  (IK_Stretch 1, IK targets at 1.3 times the limb's reach: bones scaled by 1.30) is off by 0.024 cm in Daz.
- Run 20261206-033347-Sliders (export) / 20261206-033610-Sliders (check): 398 sliders, 123 helper bones; import 2.7 s
  with sliders, 1.0 s without; package 80.8 MB (46.5 MB without), .blend 16.6 MB (7.0 MB); slider animation 244 fps
  (5.2.5) and 196 fps (5.3.0), bone animation without sliders 1088 and 930 fps. Native combinations worst 0.00033 cm,
  regression (sliders at the export values) 0.00015 cm.
- Run 20261206-042628-Sliders (check, same export, stretch off): 25 native and 25 Rigify combinations pass in 5.2.5
  and 5.3.0 (worst 0.00033 and 0.00041 cm); 3 negative controls fail as expected. The largest scale left on a Rigify
  combination's Daz bone is 7.3e-5 away from 1 (fingers).

## Slider values back to Daz (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 9.2)

- Genesis 9 Mouth's own `facs_ctrl_TongueTwist` has no formula and no follow link, yet Daz turns the tongue by Genesis
  9's slider of that name (tongue02-05 Z = 7/14/28/54 times it) and ignores the Mouth's own value
  (`tests/daz/probe_tongue.dsa`, run 20261206-054852-Probe). The exporter treats a fitted figure's property like that
  (same name as a figure slider, no controllers, no follow link) as the slider (`dbb_export.js` `standIn`); before,
  the tongue twist was missing in Blender and 9.1's Daz check hid it (it sets non-offset channels to the shown value).
- Daz's own `openFile` of a pose preset writes each channel's value into its raw (own) value; on a channel formulas
  also drive (lower eyelids, pectorals, metatarsals) Daz then shows about twice the value or stops at a limit. At a
  limit shown minus raw is not what the formulas add: stepping the raw value with the limits on converges to raw =
  preset (`tests/daz/probe_pose_load.dsa`, run 20261206-060143-Probe; no value is read stale). The loader keeps the
  raw value from before the preset when that shows the preset's value, else sets it with the channel's limits off
  for that one write (`dbb_import.js` `setShown`).
- `dbb_import.js` `channelOf(fig, url)` returns the property: `load_g9.dsa` and `link_g9.dsa` call it.
- Run 20261206-055115-Sliders (9.1 export, Blender side) / 20261206-060317-Sliders (round trip): per file 24 native
  combinations, one native combination with the largest joint-centre move (Manic EF 06, brow centres 1.30 cm) and 24
  Rigify ones, loaded one after another without a reset; worst 0.00029 cm (native) and 0.0005 cm (Rigify), 398 slider
  own values within 3e-8, morphs and driven channels within 4.1e-5, no warnings. Negative controls: channels measured
  about the rest centres 0.47 cm; a preset without the slider values 1.16 cm. Export per combination 0.02-0.12 s,
  loading 160-210 ms (the first 1.6 s). 9.1 re-checked with the tongue fix: run 20261206-055322-Sliders, worst
  0.00039 cm.

## Daz: geografts and fitted figures (DS 6.26, plan item 8.1, `tests/daz/probe_graft*.dsa`)

- Graft API on the graft figure: `isGraftFollowing()`, `getNumWeldPoints()`, `getFollowerWeldIndex(i)` (own vertex),
  `getFollowTargetWeldIndex(i)` (target vertex), `getFollowTargetHiddenFaces()` (the target faces the weld drops:
  the same as the faces `getOriginalToWeldMeshList()` of the target's current shape maps to -1), and on the target's
  shape `getWeldMeshToOriginalList()` (kept faces in weld order). `getCachedGeom()` of the target stays its own mesh
  (vertex count unchanged); Daz's welded mesh is built from both as format/SPEC.md "Geografts" says.
- Genesis 9 Toon Eye Socket: 400 vertices, 116 paired, 398 hidden body faces (25124 welded faces); Toon Base Shorts
  graft: 318 vertices, 106 paired, no hidden faces. Both targets and the socket carry a push modifier
  (`ToonShellOffset`) at 0 with zero weights; the shorts' Toon Outline prop has 0 vertices and a push `Offset` of 0.1
  (the exporter warns about non-zero push modifiers). G9 Base Shorts has a mesh smoothing modifier with
  `Enable Smoothing` 0.
- A fitted figure can carry pose-driven correctives of its own: G9 Base Shorts has `body_cbs_thigh_z24n_l` (1 in the
  test's pose3), `body_cbs_thigh_z24p_r`, `body_cbs_thigh_z90n_lr` and `body_cbs_thigh_x90n_lr`, which Genesis 9 does
  not have. Without them posed shorts differed from Blender by up to 0.45 cm while the skinning itself was exact (a
  vertex weighted only to `pelvis` is the pelvis transform of base plus morphs, 0 difference; `probe_graft4.dsa`).
  The graft on the shorts gets projected copies of them once they are non-zero. Skin binding enums are readable from
  the instance (`General` 0, `Blended` 2, `DualQuat` 1); both shorts objects are General with dual quaternions.
- Priming projected morphs by setting a corrective's raw value to 1 does not create the ones a multiplicative factor
  keeps at 0 in the rest pose (`body_cbs_thigh_x115n_z90p_l` and `_z90n_r`): the rest package's shorts have 21
  morphs, the pose3 package's 23. Since plan item 9.1 the exporter sets the factors too (see "Sliders"), but these
  factors (`r_thigh:CTRLMD_N_ZRotate_n90`, `l_thigh:CTRLMD_N_ZRotate_90`) are locked, and `setValue()` leaves a locked
  property at 0: the G9 Base Shirt sent alone at rest still lacked both until plan item 12.4, which unlocks them for
  the moment (`setRaw`; `tests/daz/probe_prime_cbs.dsa`; a pose making the formula non-zero projects them at once).
- Test side: reading cached geometry at base resolution (`LOD` 0) must put the level back before the next export, or
  that export records subdivision level 0.
- Loading a morph of the same name onto a target and its graft (`load_graft.dsa`): Daz gives the graft's morph a
  follow link to the target's (`getFollowProperty()` is the target's morph), yet with both set to 1 by the loader,
  the target's set to 0 leaves the graft's at 1: each slider moves its own side.

## Daz: hair and shells (DS 6.26, plan item 8.2, `tests/daz/probe_hair.dsa`)

- What the test hair is: G9 Base dForce Pixie Hair is a `DzFigure` "dForce Pixie Cut" with polyline geometry
  (21755 guide polylines, 236136 vertices, no facets) following its own cap figure (1085 vertices), which follows
  Genesis 9. Mavick Hair is a mesh (433512 vertices) with a cap surface (Iray Uber) and four "Blended Dual Lobe Hair"
  surfaces. BJ Shaved Hair V3 is a `DzGeometryShellNode`; Genesis 9 Toon Base Anime Hair is a mesh (FilaToon
  surfaces) plus a shell outline on it. Loading the G8F Strand-Based Hair Mohawk onto a selected Genesis 9 also loads
  Genesis 8 Female (`/data/DAZ 3D/Genesis 8/Female/Genesis8Female.dsf`) and fits the hair to it.
- dForce hair modifiers: `DzDForceHairFollowModifier`, two `DzDForceHairGenerationModifier` ("dForce Hair
  Generator" for the simulation, "dForce Render Hair Generator" with `getGeneratesForRender()` true), `DzDForceModifier`,
  `DzLineTessellationModifier` (`getViewportSidesControl()`, `getNumRenderSides()`). The SDK documents
  `getHairSeed()`, which DAZ Script does not have. Property names differ from labels: "Preview Pre Render Hairs" is
  labelled "Preview PR Hairs"; use `getPreviewRenderHairsControl()` of the render generator.
- Strands are read from the cache: `obj.forceCacheUpdate(node, false)` then `obj.getCachedGeom()` (posed world space,
  polylines, no facets, with the viewport tessellation sides at 0). Pixie: 43510 preview strands of 8 points
  (0.3 s for the indices, 1.4 s for the points); with "Preview PR Hairs" on, 174040 render strands of 18 or 28 points
  (3.24 million points; 1.6 s for the indices, 13.4 s for the points), the same strands on a second read. Strands share
  vertices (index 236136 appears in several), so read each strand's points through its index list. Turning the head
  moves the cached strands rigidly with the head bone.
- Strand-Based Hair (`DzStrandHairNode`): no shape geometry (`getGeometry()` null), cache null until
  `setPreviewPreRenderHairs(true)`; then a `DzFacetMesh` of 842727 vertices and 753357 facets (tubes: "Render Line
  Tessellation Sides" is 3), no polylines. `setTargetNode(Genesis 9)` leaves no target and no cache: the G8F sample does
  not fit onto Genesis 9. Its materials: "Blended Dual Lobe Hair" on the fit-to surfaces, "DAZ Studio Strand-Based
  Hair RSL" (Line Start/End Width 0.1).
- Strand-Based Hair as polylines (`tests/daz/probe_sbh.dsa`): `setRenderLineTessellationSides(1)` (or 0), then
  `processEvents()`, then the cache read gives 29790 polylines, 280909 vertices, no facets, material groups 0 (25510
  strands) and 1 (4280), which are the hair's "Torso" and "Face" materials (Blended Dual Lobe Hair, "Line Start
  Width" 0.2, "Line End Width" 0.1, no unit in the label); the RSL material is not used. Without `processEvents()`
  between the switch and `forceCacheUpdate` the cache stays null (the first exporter run failed so). Node API:
  `getTargetNode()` (Genesis 8 Female, 16556 vertices; the hair has no parent), `getPreviewPreRenderHairs()`,
  `getRenderLineTessellationSides()`. The exporter switches both and puts them back (`tests/daz/export_strands.dsa`
  case `sbh` checks that): every point within 0.00004 cm at rest, roots within 0.00013 cm in three random poses (Blender 5.2.3
  and 5.3.0); the strands step takes about 1 s.
- Shells: `getTarget()`; the shape is a `DzShellDummyFacetGeometry` with 0 vertices; the shell's own `DzPushModifier`
  "Offset" is the distance (BJ Shaved Hair V3 0.005, the anime outline 0.1); the cached shell has the target's
  vertices and facets in the target's order, pushed along the vertex normals (mean 0.00499 for 0.005).
  `findMaterialGroupVisibilityControl(name)` per target surface (BJ Shaved Hair V3: only `Head` on); the shell's
  surfaces have the target's names (hidden ones are "DAZ Studio Default"). `getTargetPushModifierNames()` was empty for
  both; Genesis 9 carries a `ToonShellOffset` push modifier at 0.
- Face groups hide shell faces too: `findFacetGroupVisibilityControl(name)` per target face group. BJ Shaved Hair V3
  shows only `head` and `neck2`, which takes 540 `Head` faces (in `neck1`, `spine4`) off. A face is drawn when its
  surface and its face group are both shown (`tests/daz/export_shell.dsa`, `tests/blender/check_shell.py`).
- The push direction is Daz's own normal, which Blender does not reproduce (`tests/daz/probe_shell_normals.dsa`, at
  rest). The cached target's normals are split per corner (`getNumNormals()`, facet `normIdx1-4`; Genesis 9 25623
  normals for 25182 vertices, 417 vertices with more than one; the anime hair 28453 for 26467, 1860) and equal the base
  geometry's normals of the same index (median difference 0 to 6e-7). Where a vertex has one normal the push follows it
  (8.5e-6 cm, float noise); where it has several the push is near their average weighted by how many corners use each
  (Genesis 9: 14 of 417 off by more than 0.001 cm, the hair: 675 of 1860, up to 0.13 cm). Rebuilding the normals from
  the cached positions does not give Daz's: unit, area, corner-angle and two triangle-split weightings are 0.8 to
  2.7 degrees off at the median, and Catmull-Clark limit normals (Blender, 3 and 4 levels on the limit surface) are no
  closer. Carrying the rest push direction by a local frame (Blender normal and an edge) into three poses cut the
  outline's vertices off by more than 0.001 cm from 68% to 11%, the largest error staying about 0.18 cm: Daz recomputes
  the normals when posed. Blender's own normals give, over the drawn vertices: shaved hair (0.005 cm) median 7e-5 cm,
  largest 0.0094 cm; outline (0.1 cm) median 0.0016 cm, largest 0.195 cm, at split vertices (plan item 8.2's acceptance
  was changed for this, plan.md "已答复" 11).
- Binary files from DAZ Script (`tests/daz/probe_binary.dsa`): DS 6.26 has ES2016 typed arrays; `DzFile.writeBytes()`
  writes an `ArrayBuffer` (returns its byte length) but 0 bytes for a typed array, and `new ByteArray()` is empty. Pass
  `typed.buffer` and compare the return value with `byteLength`. 3.3 million float32 points: 0.4 s to fill, 0.1 s to
  write. The exporter's strands step for Pixie (rest pose, preview on, read, write 39.6 MB) takes 8–11 s.
- The strand material widths are the properties "Line Start Width (mm)" and "Line End Width (mm)" (with the unit in the
  label; Pixie 0.05 and 0.02 mm).
- How dForce hair follows a pose (`tests/daz/export_strands.dsa`, `tests/daz/probe_guides.dsa`, three seeded random
  poses): Pixie's 21755 guides become 43510 simulation hairs (preview off, 8 points each) and 174040 render strands
  (preview on), in order: render strands 8g to 8g+7 belong to guide g, and Daz moves each such block as one rigid body
  (Kabsch residual at most 0.00002 cm). "dForce Hair Follow" has "Hair Mesh Association" "Closest To Root Segment"; the
  hair's own skin binding has no joints. The cap's cached mesh is its 1085-vertex cage (the SubD level is 1) and
  Blender's posed cap matches it (median 0.00002–0.00005 cm). The block transforms do not come from any cap frame tried:
  nearest triangle or quad (rigid fit or frame), the face closest to the guide's root segment, interpolated vertex
  normals with an edge, on the cage or the subdivided cap; a few blocks turn 30–93 degrees away from the surface under
  their roots, and Daz's own rotation with a barycentric origin still leaves up to 0.2 cm. Binding each strand to its
  root's triangle (what the importer does) gives roots within 0.00005 cm (median), 0.015–0.043 cm (99%),
  0.075–0.36 cm (max); plan item 8.2's pose acceptance for dForce hair was relaxed for this (plan.md "已答复" 11).
- Strands against Iray (`tests/daz/make_render_job.py --set strands`, `tests/blender/render_compare.py`, run
  20261205-113712-Render; Iray 4–23 s a shot): with a Principled Hair BSDF (colour parametrisation) fed Daz's colour,
  Cycles shows Pixie light and see-through (hair region 2.92–3.51 of Iray) and the Mohawk red (1.24–1.26); EEVEE
  shows the Mohawk flat and bright (4.47–5.41: no occlusion between strands). The colour parametrisation means the
  colour of a whole lock after multiple scattering; Daz's colour is the fibre surface's. With the recipe's surface
  nodes in Cycles too and EEVEE's screen-space ray tracing on (the importer since 2026-12-05, plan.md "已答复" 11):
  Pixie Cycles 1.13–1.18, EEVEE 0.87–1.00; the Mohawk Cycles 1.69, EEVEE 1.53–2.20, close to Iray's colours (Blender
  5.2.3 and 5.3.0 the same). `render_compare.py` keeps the old shading as a negative control. Blender 5.2 and 5.3
  start with EEVEE's ray tracing off and its method at "SCREEN".

## Daz: HD shapes (DS 6.26, plan item 8.3, `tests/daz/probe_hd*.dsa`, `tests/daz/export_hd.dsa`)

- Genesis 9 loads with two HD morphs on: `body_bs_Navel_HD3` and `head_bs_MouthRealism_HD3` (value 1,
  `getDeltas().getHDUrl()` set, `getMaxFacetVertexLevel()` 3); Genesis 9 Mouth carries the mouth one too. Its shape
  loads at "High Resolution" (LOD 1) with View SubD Level 1 and Render SubD Level 3, whose own value is 2 (ERC adds
  1): restoring it from `getValue()` raised it to 4. Save and restore `getRawValue()`; the exporter leaves the render
  level alone (the viewport cache does not need it).
- Moving the HD morphs' effect: at level 3, with both on against both off, 20153 of 1610192 vertices move more than
  0.0001 cm, up to 1.09 cm (`tests/daz/export_hd.dsa`, run 20261205-222029-Hd). Exporting with `hd: true` adds about
  5–7 s per package for Genesis 9 and Genesis 9 Mouth (both level 3); Genesis 9's file is 19.3 MB.
- Subdivided levels 1/2/3 have 100676/402600/1610192 vertices; Daz's order is OpenSubdiv's uniform refinement
  (`src/dbb_format/subd.py`), checked facet by facet at levels 1–3 by `tests/daz/check_hd_order.py` (the other three
  edge-orientation rules fail at level 3). Reading level 3: about 1.8 s for the cache, 3.5 s for the vertices with
  `getVertex()` (facets another 16 s; not needed). `getCachedGeom()` is in world space (the exporter takes it back with
  the inverse of the record's `world_matrix`).
- Comparing HD morphs on and off at level 3 needs the level to change in between (lod 0 then 1 with
  `processEvents()`); setting the same level again keeps the old cache.
- Blender: `bpy.ops.object.multires_reshape(modifier=...)` (from a script with `context.temp_override(object=...,
  active_object=..., selected_editable_objects=[target, source])`) reads only the source's vertex positions, in
  Blender's subdivision order at the modifier's level (`subd.blender_order()`: base vertices, then each edge's points
  from its first vertex in Blender's edge order, then each quad's inner grid row by row), and keeps them relative to
  the base as deformed at that moment (shape keys, armature): reshape with the pose at rest. Checked on the synthetic
  cube in 5.2.3 and 5.3.0 (`tests/blender/test_hd_synth.py`): Blender's subdivided faces equal Daz's renumbered,
  0.0000008 cm at rest; reshaping in the pose leaves 6.8 cm.

## Daz: displacement maps (DS 6.26, plan item 8.3 Blender to Daz, `tests/daz/probe_disp.dsa`)

- Genesis 9's seven materials (Fingernails, Toenails, Legs, Mouth Cavity, Arms, Head, Body) are all "Iray Uber"
  (`DzUberIrayMaterial`). Property names equal their labels: "Displacement Strength" (float 0–2, default 0, mappable),
  "Minimum Displacement" / "Maximum Displacement" (±0.1 default, range ±10000), "SubD Displacement Level" (int 0–12,
  default 0), "Displacement Adaptive Quality", "Normal Map", "Horizontal Offset" / "Vertical Offset", "UV Set". No
  displacement map on the base figure.
- `App.getImageMgr().getImage(path)` loads any image file (a 16-bit greyscale PNG outside the content directories
  too) as a `DzImageTexture` with gamma 0 (automatic); `setGamma(1.0)` sticks; `prop.setMap(tex)` then
  `prop.setValue(1)` shows the map with strength 1. Texture methods: `getFilename`, `getGamma`, `setGamma`,
  `getOriginalImageSize`, `getTempFilename`, `getGLTextureSize`.
- Live acceptance: `tests/daz/make_render_job.py --set bake`, then `render_compare.dsa` (Genesis 9 at High
  Resolution, torso camera, sky dome; exports with the HD shape), `tests/blender/bake_live.py -- --run <run>` (sculpt,
  bake, Cycles renders, `job2.json`), `render_compare.dsa` with that `job2.json` (loads the package, renders), and
  `bake_live.py -- --run <run> --run2 <run2> --compose 1`.

## Daz: clothing made in Blender (DS 6.26, plan item 8.4, `tests/daz/probe_clothing.dsa`)

- `new DzTransferUtility()` works in a module loaded with `require()`. Its defaults are not the dialog's: binding,
  fitting, face groups, region groups and the selection map are off; set every option (the loader's `transfer()`).
  `doTransfer()` returns true; `getTargetOutputFigure()` gives the new `DzFigure`, named `<prop name>_<vertex count>`
  and labelled with the prop's **name** (not its label); the prop node is gone from the scene.
- `setSourceBaseCurrent()` fits to the figure as it is (morphs on); with `setAdjustTargetBase(true)` a morph on while
  fitting comes back through auto-follow, 0.77 cm off where it was modelled (BaseFeminine_body_bs_Body at 1).
  Genesis 9's installed body shapes here: `BaseFeminine_body_bs_Body`, `BaseMasculine_body_bs_Body`.
- The OBJ importer keeps the last preset across runs (here "Bryce", Scale 243.84): set Scale, the axes, the inverts
  and the `Include*` keys every time. It keeps vertex order, one material group per `usemtl`, one face group per `g`.
- `DzWearablesAssetFilter` run silent needs "NodeNames" (error 98 without). Not needed: `DzNodeSupportAssetFilter`
  (RunSilent the string "yes", BaseDataPath, VendorName, ProductName, ItemName; `doSave(settings, path, "")`) writes the
  `.dsf` files under `<BaseDataPath>/data/<Vendor>/<Product>/<Item>/` and at `path` a wearable `.duf` whose parent and
  conform target are `name://@selection:`.
- Daz's rest pose is the bones' own values at 0; what controllers add stays: Genesis 9's eyes stay turned 3 degrees
  (Y) after every rotation channel is set to 0, and the exporter writes that. The Blender clothing export therefore
  measures how far the pose moves the figure's mesh instead of comparing bone matrices (no body vertex is weighted to
  the eyes).
- Live acceptance (plan item 8.4), in order: `tests/daz/export_g9_rest.dsa` (Instance ClothFig), then
  `python -I tools/blender_run.py --version all tests/blender/make_clothing_g9.py -- --src <run>/pkg-rest --out
  work/clothing-g9`, then `tests/daz/fit_clothing_g9.dsa` (Instance ClothFit, `-Job work\clothing-g9\job.json`,
  `-TimeoutSec 2400`), then `tests/blender/check_clothing_g9.py -- --run <run> --root work/clothing-g9`.

## Daz: undo (DS 6.26, `tests/daz/probe_undo.dsa`, `tests/daz/undo_clothing.dsa`, `tests/daz/undo_timeline.dsa`)

Reported by DazBlenderMCP (2026-12-06), which wraps `loadPackage` in `UndoStack.beginHold()` / `accept()`: one undo
removed the fitted clothing and brought its unfitted prop back at the scene root. Measured with the package of
`tests/daz/make_undo_job.py` (a 416-vertex generated skirt and a five-bone pose preset for Genesis 9).

- `UndoStack.push()` fails outside a hold, so a script's own changes outside a hold are not recorded. Daz's file loads
  record themselves: `openFile(path, true)` pushes its own entry outside a hold (caption `Load: <name>`, translated in
  the Chinese UI: `加载: <name>`), inside a hold its add belongs to the hold. A hold undoes its items in reverse order.
- **The Transfer Utility (`doTransfer()`) drops every undo item recorded before it in the enclosing hold**, at any
  nesting depth (a nested hold around the transfer does not help); items after it stay, its own removal of the
  original target included. Undo then re-adds the prop (the same node, the same element id) and leaves the figure as
  the loader's rest-pose step put it (the step is dropped, putting the pose back is not); a change recorded earlier in
  the hold (here a null's X, the package's pose preset) is not undone. Daz's redo of a recorded transfer is broken:
  the fitted figure comes back without its bones in the scene, and a further undo leaves 138 stray bones.
- With the stack locked (`UndoStack.lock()` / `unlock()`) for the whole clothing step (open, rest pose, transfer,
  rename, pose back, save) nothing of it is recorded and the transfer drops nothing: the hold's other items undo and
  redo as recorded, no prop comes back, no stray bones, the fit is the same (0.111465 cm from where modelled, equal
  to the digits before). The fitted item itself stays after undo: the loader does this (`dbb_import.js`
  `loadClothing`).
- `lock()` counts: after `lock()` twice and `unlock()` once nothing is recorded, after the second `unlock()` it is.
- Rejected: taking the prop out unrecorded and adding it back recorded before the transfer (the drop takes it too);
  `setRemoveOriginalTarget(false)` with our own recorded removal (dropped too; with it unrecorded undo is clean, but
  the fit moves 0.124 cm from the default transfer's, 0.247 against 0.123 cm from where modelled, which would break plan
  item 8.4's match with Daz's own Transfer Utility); removing the fitted figure with the stack locked to add it back
  recorded (it is destroyed: the script wrapper throws `getAllBones is not a function`).
- `beginUndo()` / `acceptUndo(caption)` in the running script (Load from Blender.dsa) make one step, also when the
  script runs through `DzScript.execute()`. With nothing recorded inside (a package with clothing only) it still
  pushes an entry under the caption.
- **Undo replays the timeline's changes backwards, and Daz keeps the play range within the animation range while
  undoing too** (reported by DazBlenderMCP 2026-12-07, `tests/daz/undo_timeline.dsa`): the loader set the animation
  range, then the play range, so undoing put the play range back first, cut to the loaded animation range (from 24 fps,
  animation 0-20000, play 2000-12000 ticks, a 30 fps package of frames 1-14: play 2000-2240 after undo). `setTimeline`
  now widens the animation range to hold both ranges, sets the play range, then the animation range: undo, redo and
  undo again give each timeline exactly, in a hold and through Load from Blender. `setTimeStep` and `setTime` undo as
  recorded. Run 20261207-051955-UndoTimeline (old loader in the same run as the negative control).
- Runs: probe 20261206-095501 to 100807-Undo (rounds 1 to 5); `undo_clothing.dsa` on the old loader
  20261206-193734-UndoCloth (11 checks fail), on the fixed one 20261206-193937-UndoCloth (all pass, `--baseline` the
  old run). The Daz Script fit of the same prop outside a hold differed from the loader's by 0.0025 cm in both: it
  depends on what the scene loaded before, so compare fits within one scene history.

## Daz: animation (DS 6.26, plan item 10.1, `tests/daz/probe_anim.dsa`, `tests/daz/anim_g9.dsa`)

- Time is in ticks, 4800 a second: `Scene.getTimeStep()` gives 160 at 30 fps (a number). `getPlayRange()` and
  `getAnimRange()` give `DzTimeRange` objects with numeric `start` and `end`; a new scene plays 0-4800 (frames 0-30).
  **The play range stays within the animation range**: `setPlayRange(0-89)` alone gave 0-30; set `setAnimRange`
  first.
- **Read a frame with `Scene.setTime(t)` first, then `getValue()` / `getWSTransform()`.** `getValue(t)` and
  `getWSTransform(t)` without it gave other values where formulas take part, between keys (frame 5 of Genesis 9 with
  `body_ctrl_WaistBend` keyed: bone channels 14.5 degrees and world translations 33 cm off); `getRawValue(t)` agreed.
  The cached geometry follows `setTime` (`forceCacheUpdate` after it) and is the same when read again.
- Genesis 9's pose controls (`body_ctrl_WaistBend`, `facs_ctrl_vW`) are figure properties that alias their morph's
  value control: keying the figure's shows keys on both, so compare animated properties after `resolveProperty()`.
- `setValue(t, v)` keys time t. A property without keys has one (`getNumKeys()` 1). Default interpolation 2 (TCB);
  `setKeyInterpolationType(i, p.InterpTCB | p.InterpLinear | p.InterpConstant)` sets a key's.
- **`setValue(v)` keys the current time**: on a keyed property (3 keys, then 4; setting the old value back leaves the
  key, with the value the curve had there, which changes a TCB curve around it), and on a property without keys when
  the time is not 0 (the exporter's measuring left 377 controls of Genesis 9 keyed at frame 7 before it put the keys
  back first, 20261207-010626-Anim). `deleteKeys(new DzTimeRange(t, t))` removes the key at t; `setKeyValue(i, v)`
  sets one back. A cancelled undo hold (`beginUndo()`, `cancelUndo()`) also took the key away. `dbb_export.js` notes
  each property it changes (`change()`) and puts the keys back (`finishKeys()`), before sampling the frames too.
- **A scaled bone where its weights blend with a turned neighbour's differs from Daz in Blender**, animated or not:
  with `l_hand` keyed to scale 1.3, its wrist vertices (weights shared with `l_forearmtwist2`) were 0.006 cm off at
  frame 31 (scale 1.30, the two bones 3.8 degrees apart), 0.00058 cm at frame 37 (1.24, 0.4 degrees) and 0.00013 cm
  at frame 25 (1.0, 3.8 degrees); bones and morph values agreed. With Blender's preserve volume off: 0.012 cm at the
  wrist and 0.74 cm elsewhere. Daz's blended dual quaternion skinning with scale is not modelled (plan item 3's known
  limitation); `anim_g9.dsa` keys no bone scale since.
- Runs: probe 20261207-005646-Anim; `anim_g9.dsa` 20261207-010626-Anim (13 frames, no shirt), 20261207-011153-Anim
  (play range not widened: 31 frames), 20261207-011820-Anim (the scaled wrist), then the passing run below.

## Daz: animation from Blender (DS 6.26, Blender 5.2.5 and 5.3.0, plan item 10.2, `tests/daz/anim_to_daz_g9.dsa`)

- The loader keys a property only from the first frame where Daz does not show the preset's value with it as it is,
  then at every frame (the frames before with the raw values they had): of Genesis 9's 1788 preset properties a
  native animation keyed 131, Rigify 298. Loading 12-14 frames took 0.5-1.3 s; a static pose 0.5-2 s.
- **A preset without the figure node (Blender's armature object did not move) leaves the figure's keys as they are**,
  also keys an earlier package set: in one Daz scene, packages loaded after one that moved the figure showed that
  movement (21-77 cm off Blender, run 20261207-023445-AnimToDaz). The design (format/SPEC.md "Animation"); the test
  checks the keys stay, then puts the figure at rest.
- Locks stay on in the check; the loader unlocks what it keys and locks it again (5 to 79 locked channels per
  package; a package after one that keyed everything counts each locked channel whose keys it deleted: 346).
- Genesis 9's head Y rotation is limited to -22..22: a preset rising past it from frame 7 is listed once
  (`/head:?rotation/y/value`, frame 7, 6 frames, limited), and the frames before match.
- Load from Blender with `{ pending: true, mailbox }` and the plugin (claimed 2 s after the request appeared, loaded
  in 1.8 s) load an animated package as a file load does; the reply says "(1788 channels, 14 frames)".
- Daz's results of one package differ by up to 0.0001 cm with what earlier loads left (raw values within the loader's
  1e-4 tolerance stay): the worst, 0.00092 cm, is in Genesis 9 Mouth (the tongue: the sliders move it, it is not in
  the preset), as in plan item 10.1 (0.00085 cm).
- Runs: 20261207-023123-Sliders (export, Blender data), 20261207-023445-AnimToDaz (the figure kept an earlier
  package's keys), 20261207-023938-AnimToDaz and 20261207-024225-AnimPlugin (passing).

## Daz: dForce simulation (DS 6.26, plan item 10.3, `tests/daz/probe_dforce.dsa`, `tests/daz/sim_g9.dsa`)

- `App.getSimulationMgr()` is a `DzSimulationMgr`: `simulate()` (returns at once; poll `isSimulating()` with
  `processEvents()`), `clearSimulation()`, `getSimulationEngine(i)` (one: `DzDForceEngine`, "dForce").
- **"Frames To Simulate" is on the engine's `getPropertyHolder()`**, not on the engine, its global settings or the
  simulation elements (`findProperty("Frames to Simulate")` found nothing). Choices: Current Frame, Animated (Use
  Timeline Play Range), Animated (Custom); pick by "play range": "Animated (Custom)" simulated about 30 frames and
  Daz then showed the last simulated shape at every later frame.
- The clothing's simulation modifier is a `DzDForceModifier` ("dForce Simulation"); its Simulation Object Type is
  Static Surface, Dynamic Surface or Dynamic Surface Add-On (`getSimulationObjectType()` 0, 1, 2). LVA Shirt: Dynamic
  Surface, 10438 vertices; its cached geometry has the base count at either resolution level and shows the simulated
  shape, read in about 30 ms a frame. `clearSimulation()` gives the posed shirt back exactly; switching the level
  after simulating keeps the result.
- The shirt on Genesis 9 took 53 s to simulate the current frame, 45 s for the custom range (about 30 frames) and
  134 s for 60 frames of the play range.
- **A motion that pushes the arm into the shirt blows the simulation up**: with `l_upperarm` keyed to -50 degrees the
  shirt's vertices ended hundreds of cm away from frame 33 on and simulating took 23 minutes (the cache still matched
  Daz at every frame). `sim_g9.dsa` keys a gentler motion since; `check_sim_g9.py` fails a shirt more than 30 cm from
  the posed one.
- Reading the shirt at every frame for the cache cost 4.6 s over 60 frames in the export (the animation step 4.9 s
  with it, 0.25 s without).
- Runs: probes 20261207-031357-DForce (current frame only) and 20261207-032053-DForce2 (custom range);
  `sim_g9.dsa` 20261207-032413-Sim (blown up), 20261207-035222-Sim2 (passing).

## Rigify and Daz animation (Blender 5.2.5 and 5.3.0, plan item 10.4, `tests/blender/check_rigify_anim_g9.py`)

- Rigify's `generate` keeps the new rig object's own transform (identity) and builds the bones in the metarig's
  object space: a figure away from the origin got a rig off its body (104 cm in the transfer) until the rig was put at
  the metarig's matrix.
- A custom property set from Python (`pb["IK_FK"] = 0.0`) tags nothing: drivers reading it keep their old value until
  `rig.update_tag()`. The first IK checks evaluated FK without it; the negative control caught it.
- A new key on the rig makes the next update evaluate its F-curves again: a value set but not keyed yet goes back.
  Align every control of a frame before keying any.
- Rigify limbs: the lower IK bone (`MCH-forearm_ik`, `MCH-shin_ik`) is a hinge (`lock_ik_y`, `lock_ik_z`), pole off
  by default (`pole_vector`), IK stretch 0 here. The chain's target (`MCH-*_ik_target`) has Copy Location plus Limit
  Distance in custom spaces (arms 0.523 m, 1.035 times the chain), so a control far from the limb (the figure moved a
  lot since the last frame) leaves the target short of it: place the IK controls by their rest relation to the bones
  they move first, then correct by what is left.
- Rigify's own IK->FK snap (`pose.rigify_limb_ik2fk`) on Daz animation: arms 2–3.5 cm off, legs 26–52 cm when the
  torso moved far.
- Blender's IK solver (legacy, 500 iterations) stops about 2e-7 m from its target; with a near-straight leg that moves
  the knee by up to about 6e-5 m, differently each round of alignment (not converging): the check allows 0.01 cm at
  IK joints (user decision 2026-12-07).
- G9's joints and the Rigify ORG bones' heads coincide within 3e-7 m at rest.
- Runs: `check_rigify_anim_g9.py` on 20261207-012608-Anim (10.1's package); results `rigify-anim-check-*.json` there.

## Mailbox and one-click send (DS 6.26, plan item 7, `tests/daz/probe_*.dsa`, `tests/link_g9.py`)

- A `DzTimer` fires only while its script runs: after the script returns it never fires again. A script that never
  returns can poll (`processEvents()` plus `sleep(20)`: 409 rounds in 12 s, worst gap 58 ms, other scripts still run
  from it), but it holds the menu action. Daz's automatic loading therefore needs the C++ plugin.
- Temp folders: `App.getTempPath()` is the instance's own (`%APPDATA%\DAZ 3D\Studio6 [Bx<Name>]\temp`);
  `new DzDir(App.getHomePath()).tempPath()` is `%TEMP%`, the same folder Python's `tempfile.gettempdir()` gives in
  Blender (`tempPath()` is not static: `DzDir.tempPath()` is a TypeError). `DzProcess.systemEnvironment` lists the
  environment (`NAME=value`).
- A rename is not an exclusive claim on Windows: two renames of one file both succeed in most trials (Python
  `os.rename`, C++ `MoveFileExW`; `DzDir.rename` was not measured but goes the same way). Mailbox 0.2 claims and
  withdraws by creating `<id>.claim` exclusively; in DAZ Script `DzFile.open(0x0040 | DzFile.WriteOnly)`
  (`QIODevice::NewOnly`) does it (`tests/daz/link_g9.dsa` step `claimMarker`).
  `new Date(new DzFileInfo(path).lastModified())` gives the file time (the 24-hour limit works on it).
- `DzScript.execute()` gives no return value (see above), so tests call `dbb_link.js` (`sendPackage`,
  `loadNewestPending`) for states and read the menu scripts' effects from the mailbox (requests gone, reply files).
- Live round trip (run 20261205-054158-LinkG9): Send to Blender with export 11-13 s (Blender's import 1.0 s by its
  reply), Load from Blender of a pending package 0.26-0.37 s. Headless Blender never listens by itself
  (`link.start` writes the presence, no timer): `tests/blender/link_g9.py` polls with `refresh_presence` and
  `handle_next`.
- The test mailbox is under `work\`, so the Claude app's package virtualization does not matter there. Whether a
  process inside the package would see another `%TEMP%` for the default mailbox was not checked; Daz and Blender
  normally run outside it.

### The DazBlenderBridge plugin (`daz/plugin`, DS6 SDK)

- Build: `python -I tools/build_daz_plugin.py --sdk "<SDK>"` (VS 2026, Qt 6.10.3 devkit; writes
  `build\daz-plugin\Release\dsp_DazBlenderBridge.dll` and runs the mailbox unit test). The user installed the SDK
  with DAZ Install Manager into the Public content library: `C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio
  6.26+ BETA SDK Latest` (SDK 6.26.2026.27900; `docs\DAZScript\` there is the DAZ Script API reference). Read only,
  never copied into the repository. The SDK's own CMakeLists wants Qt WebEngine, 3D, Multimedia and more; ours uses
  only `include\`, `x64\lib\dzcore.lib`, `dzsdkmemory.lib` and `include\dzsdkmemorydefines.cpp`.
- Install (approved standing, AGENTS.md): an elevated copy into `C:\Program Files\DAZ 3D\DAZStudio6\plugins` (the user
  clicks UAC), with no Daz running; then compare hashes with the build. Every Daz instance, the user's real one
  included, loads it.
- It listens only while it finds `Load from Blender.dsa`: `DBB_SCRIPTS` (a folder) when set, else
  `Scripts/DazBlenderBridge/Load from Blender.dsa` in the content directories. The user's real Daz has no such script
  installed (2026-12-05), so there it only logs "plugin ... started". `daz_run.ps1` sets `DBB_SCRIPTS` to the
  repository's scripts for a job with `"plugin": true`, else to a missing folder, so other tests are not raced.
- The sibling DazBlenderMCP's plugin (`dsp_DazBlenderMCP.dll`, not installed on 2026-12-05) would load in every
  instance too: `daz_run.ps1` sets `DBMCP_MAILBOX` to `<run folder>\dbmcp-mailbox` and `DBMCP_LISTEN=0` (no presence,
  no claims), and `check_link_g9.py` checks Daz saw both.
- Its log lines start with `DazBlenderBridge: ` (started, listening on, loading request, request ... done, stopped
  listening). It skips a tick while a modal dialog or popup is open, the busy cursor shows, or a render runs.
- Live test with the plugin: `python -I tests/link_g9.py --plugin` (refuses to start unless the installed DLL is the
  build); after Daz closed it checks the copied `daz-log.txt` and that the plugin's presence is gone.
- Menu items (plan item 11.1): `DbbSendToBlenderAction` and `DbbLoadFromBlenderAction` (group "Bridges", default menu
  `&File/Send To`) find their script as the plugin does and run it. Under `-noPrompt` Daz quits when any dialog
  opens, so with prompts off they only log ("... was not found ...", "prompts are off (-noPrompt), so ... was not
  run"): `tests/menu_actions.py` triggers them before and after mapping a content directory for the session and reads
  those lines. Clicking them with prompts on (the dialogs) is not covered by a test.
- A job with `"scripts": "content"` makes `daz_run.ps1` leave `DBB_SCRIPTS` unset, so the plugin and the menu items
  look in the content directories (the menu check and the release acceptance map their own temporary one).
- Those runs need the real content directories free of Ferry's scripts: an isolated instance lists the real ones and
  `findFile` returns the first copy, so a real install shadows the mapped one. Since 2026-12-07 Ferry is installed in
  the user's real setup (approved in chat; scripts in `ContentDir0`, record in `%LOCALAPPDATA%\Ferry\install.json`):
  0.1.0 at 07:33, upgraded to 0.2.0 at 20:12 by running `install.cmd --yes` over it outside the app package (the
  0.1.0 scripts were checked unchanged against the record first, since install overwrites them; the DLL was already
  the release's, so no UAC). `tests/_real_daz.py` looks in the `ContentDir<n>` registry values and the
  record; `tests/menu_actions.py`, `tests/link_g9.py --installed` and `tests/accept_release.py` (without `--no-daz`)
  exit 2 with that message before starting anything. Runs with `DBB_SCRIPTS` (`tests/link_g9.py` without
  `--installed`, `daz_run.ps1` by default) are not affected: the plugin takes `DBB_SCRIPTS` first.
- `App.getContentMgr().addContentDirectory(dir, false)` returned `false` in DS 6.26 (run 20261207-072034-MenuActions)
  although the folder was mapped: `findFile()` found the script in it and both menu items ran from there. Judge a
  mapping by `findFile()`, not by the return value.
- The elevated copy into `plugins` from Claude Code (`Start-Process ... -Verb RunAs`) was refused by the auto mode
  permission check on 2026-12-07, before any UAC prompt; the standing approval stands, but then the user runs the copy
  themselves.
- The one-click item (plan item 12.1) `DbbQuickSendToBlenderAction` runs `Send to Blender.dsa` with `{quick: true}`;
  `tests/menu_actions.py` does not trigger it (under `-noPrompt` it only logs, like the other two). Its quiet path is
  proven by `tests/link_g9.py --quick` (Daz did not exit, no `MessageBox::` line) and the detectors by
  `tests/quick_send_dialog.py`; the item itself (text, menu, finding the script) by `tests/daz/quick_action.dsa`
  (run 20261207-200809-QuickAction). Passing `{quick: true}` from C++ (`DzScript::execute(QVariantList)`) is not
  covered: the same call with a map of strings is (the plugin hands each request to Load from Blender.dsa that way,
  `tests/link_g9.py --plugin`), the boolean is not; if Daz hands the script no `quick === true`, the item falls back
  to the options dialog.
- Content directories in packages (plan item 12.2): an isolated instance lists the user's real content directories,
  so every live test that exports passes `contentDirs` of its own (folders under `work/`), and
  `tests/blender/link_g9.py` stops before Send to Daz if a package lists anything outside `work/`.
  `tests/blender/_ext.py` refuses any export write outside `work/` and the temp folder in every Blender test.

### The release installed and removed (plan item 11, `tests/accept_release.py`)

- Everything is redirected into `work/release-runs/<time>/`: `install.cmd --data --content-dir --daz-plugins` and
  `BLENDER_USER_RESOURCES=<run>\blender`, which the installer's test mode splits into one profile per version
  (`<run>\blender\5.2`, `...\5.3`). The installer refuses a step whose location is not redirected.
- Blender with the installed extension: `tools/blender_run.py` with `DBB_BLENDER_PROFILES=<run>\blender` uses that
  profile and starts without `--factory-startup` (the installer's preferences enable the extension), and sets
  `DBB_TEST_INSTALLED=1`: `tests/blender/_ext.py` then enables the installed copy instead of assembling the
  repository's, and every test refuses an extension loaded from anywhere but the profile.
- Daz with the installed scripts: `tests/link_g9.py --installed <content dir> --profiles <run>\blender` maps the
  content directory for the session (no `DBB_SCRIPTS`), so the plugin listens with the installed
  `Load from Blender.dsa`; the Daz instance still loads the DLL from Program Files, so that one must be the release's.
  That mapped folder is under `work/`, so `check_link_g9.py`'s "no content directory under work/" check exempts the
  job's `content` folder only (any other folder under `work/` still fails it).

## Daz: rendering with Iray from a script (DS 6.26, `tests/daz/probe_render.dsa`, `tests/daz/render_compare.dsa`)

- The user's Daz is localized: property labels and enum item texts are Chinese. Find properties by `getName()` and
  set enums by index.
- Render settings live in two render elements of the render manager: "General Render" (`DzRenderOptionsHelper`:
  Dimension Preset, Pixel Size (`DzInt2Property`), Aspect Ratio, Constrain Proportions, Render Type, Render Target,
  Auto Headlamp (0 Never, 1 When no lights), Render Style, ...) and "NVIDIA Iray Render Options"
  (`DzIrayPropertyHolder`: Render Mode, Min/Max Samples, Max Time, Rendering Quality Enable, Post Denoiser Enable,
  Pixel Filter, ...).
- Environment and tone mapping are scene nodes in DS6, not render options: `Scene.addNode(new DzEnvironmentNode())`
  and `new DzTonemapperNode()` (the UI actions are `DzNewEnvironmentNodeAction`, `DzNewTonemapperNodeAction`).
  Environment Mode items: 0 Dome and Scene, 1 Dome Only, 2 Sun-Sky Only, 3 Scene Only. Environment Map is a
  `DzFloatProperty`: `setMap(App.getImageMgr().getImage(path))`.
- Size: `DzRenderOptions.imageSize` alone is ignored; set General Render "Pixel Size" with `setValue(new Point(w, h))`
  and "Constrain Proportions" false. `opts.aspect` and `aspectWidth` are read only. Set `opts.renderViewport = false`.
- Camera: `opts.camera` alone is ignored; also
  `MainWindow.getViewportMgr().getActiveViewport().get3DViewport().setCamera(cam)`.
- `App.getRenderMgr().doRender(opts)` with Render Target "Direct to File" returns when the file is written. Iray used
  the RTX 5070 (CUDA) plus CPU: 400 samples at 512x512 took 4 to 8 s per image.
- A linear tone mapper: Film ISO 0, Burn Highlights 1, Crush Blacks 0, Vignetting 0, Saturation 1, Gamma 2.2; the
  image is then linear with a scale of about 2.0e4 x cm2 Factor. cm2 Factor 5e-5 maps dome radiance 0.75 to 0.7514
  (8-bit 224). `render_compare.dsa` measures this with `"calibrate": true` in the job (64x64 renders of the dome).
- Iray MDL sources (read only): `C:\Program Files\DAZ 3D\DAZStudio6\shaders\iray\daz_3d\`. What
  `src/dbb_format/material.py` takes from them: Uber's volume absorption is -ln(Transmitted Color) / distance and its
  scattering SSS Amount (chromatic mode: SSS Color) / distance, anisotropy SSS Direction; PBRSkin scatters
  -ln(SSS Color) / distance with its distances times 0.01 (cm to m); Uber's diffuse weight is 1 - translucency weight
  (Scatter Only) or (1 - weight) times the base intensity (Scatter & Transmit).
- `make_render_job.py` cases: `g9-laura` (Genesis 9 + Laura G9 All MAT) and `g3f-genevieve7` (Genesis 3 Female +
  Genevieve 7 All Maps, in place of a Genesis 8 character: plan.md "已答复" 6). Every case is rendered at base
  resolution, with a uniform dome (`uniform.hdr`, radiance 0.75) and no headlamp; shots: body (50 mm), face and eyes
  (85 mm), with Daz cameras that `render_compare.py` rebuilds in Blender.
- Blender side: Iray PNGs are decoded with gamma 2.2, Blender PNGs as sRGB (Standard view transform); each renderer's
  pixels are divided by its own dome brightness from the body shot (the close-ups show no background). Region masks
  come from a one-sample render with an emission ID per material (BOX filter, EXR). Cycles needs 64 transparent
  bounces for stacked eyelash cards. EEVEE has no ray-traced occlusion: occluded surfaces (lashes, eye sockets) come
  out up to ~2.2x brighter than in Iray with correct materials, and a refractive cornea glows in EEVEE (7 to 26x)
  rather than turning dark.

## DazScriptServer (plugin 2.18.0, `bluemoonfoundry/daz-script-server`, AGPL)

- Installed in the user's Daz (`plugins\dsp_DazScriptServer-ds6.26-windows.dll`); it loads in isolated instances too.
  The user's settings have "Start server when pane opens" on, so an isolated instance starts the server by itself, on
  the stored port and `127.0.0.1` only (checked 2026-12-04: `/health` and `/status` answer 200 without a token;
  `/execute` without a token answers 401 `AUTH_MISSING_TOKEN`).
- Script access: `MainWindow.getPaneMgr().findPane("DzScriptServerPane")` has `isRunning()`, `startServer()`,
  `stopServer()`, `getPort()`, `setPort()` (never call `setPort`, see above). Its log goes only to the pane's text
  box, not to Daz's `log.txt`.
- Port conflicts: every instance uses the one stored port. On Windows the server binds exclusively, so a second Daz
  that tries the same port does not serve (the pane logs "Failed to bind"). `daz_run.ps1` runs only while no other
  Daz is open, so a test never takes the port from the user's Daz; if the user starts Daz during a test run, its
  server fails to bind (plugin source; not tried) and starts only when they press Start Server after the test.
- `/execute` takes `{"script": ...}` or `{"scriptFile": ...}` with `args`, answers HTTP 200 even when the script fails
  (check `success`), and returns 503 when Daz's main thread is busy for 10 s or more; long jobs go through
  `/execute/async` (from the plugin's README, not tested here). Authenticated calls need the user's token; tests do
  not read the token file. Plan item 7 does not use the server (user's decision, 2026-12-05).

## Blender

- Installed: `C:\Program Files\Blender Foundation\Blender 5.2\` and `...\Blender 5.3\` (5.2.3 LTS and 5.3.0, both
  with Python 3.13.13). The user's profile exists for 5.2 only.
- Headless runs: `blender.exe -b --factory-startup --python-exit-code 1 --python <script> -- <args>`, with
  `BLENDER_USER_RESOURCES` set to a temporary folder for that process only (`tools/blender_run.py` does both).
- The extension under test: `tests/blender/_ext.py` copies `blender/dbb_bridge` plus `src/dbb_format`
  (`tools/build_blender_ext.py assemble`) into that temporary profile's `extensions/user_default` and enables
  `bl_ext.user_default.dbb_bridge`; it refuses to run when the user resource path is not the temporary one. Blender's
  extension build skips symlinks, so `dbb_format` is copied, not linked.
- Exporting (5.2 and 5.3): `Object.use_dynamic_topology_sculpting` is true only while in Sculpt mode, and Edit and
  Sculpt mode changes reach the mesh data only back in Object mode (the exporter switches before reading).
  `PoseBone.matrix` includes constraints. `bpy.ops.mesh.sort_elements` works on meshes with shape keys (the
  vertex-order refusal test uses it). `convert_rotation_mode` exists only in 5.3: not used.
