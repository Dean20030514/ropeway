# Live checks in Daz Studio and Blender

How to drive Daz Studio 6 (6.26.2026.30901 on the user's machine) and Blender 5.x for live checks. The safety rules in
`AGENTS.md` come first: nothing here permits touching the user's real profiles or content libraries without asking.
Notes marked "sibling" come from `..\DAZ汉化` (`docs/ai/agents/live-testing.md`); the rest were measured here. What
Daz Studio and Blender were measured to do (the probes' findings) is in `platform-facts.md`, by area.

## Drivers

| What | Command | Exit code |
|---|---|---|
| Blender, headless | `python -I tools/blender_run.py [--version 5.2\|5.3\|all] <script.py> [-- args]` | 0 all ok, 1 a run failed, 2 usage or Blender missing |
| Daz, isolated instance | `pwsh -NoProfile -File tools\daz_run.ps1 -Script <file.dsa> [-Instance Name] [-Job job.json] [-TimeoutSec 300] [-Then <check.py>] [-Keep]` | 0 ok and profile clean, 1 script or check failed, or profile/instance not clean, 2 driver error, 3 a Daz is already running |
| Rotation model vs Daz | `python -I tests/daz/check_probe.py work/daz-runs/<run>` (after a `tests/daz/probe_api.dsa` run) | 0 match, 1 mismatch |
| Plan item 3, Daz side | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\export_g9.dsa -Instance Export -TimeoutSec 900` | 0 four packages and `truth.json` written |
| Plan item 3, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_g9.py -- --run work/daz-runs/<run>` | 0 every acceptance check passed |
| Importer on generated data | `python -I tools/blender_run.py --version all tests/blender/test_import_synth.py` | 0 ok (no Daz content) |
| Exporter on generated data | `python -I tools/blender_run.py --version all tests/blender/test_export_synth.py` | 0 ok (no Daz content) |
| Plan item 4, Blender side | `python -I tools/blender_run.py --version all tests/blender/export_g9_to_daz.py -- --src work/daz-runs/<Export run>/pkg-pose1 --out work/to-daz` | 0 exported, refusals checked; writes `work/to-daz/<52\|53>/` |
| Plan item 4, Daz side | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\load_g9.dsa -Instance LoadG9 -Job work\to-daz\job.json -Then tests\daz\check_load_g9.py -TimeoutSec 600` | 0 every acceptance check passed |
| Loading probe (plan item 4) | `python -I tests/daz/make_load_probe.py <pkg-rest> work/load-probe`, then `daz_run.ps1 -Script tests\daz\probe_load.dsa -Instance Load -Job work\load-probe\job.json` | 0 probe ran (findings in `platform-facts.md`) |
| Materials on generated data | `python -I tools/blender_run.py --version all tests/blender/test_materials_synth.py` | 0 ok (no Daz content) |
| Plan item 5, Iray side | `python -I tests/daz/make_render_job.py work/render-job`, then `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\render_compare.dsa -Instance Render -Job work\render-job\job.json -TimeoutSec 2400` | make: 0 job written, 1 content missing; run: 0 Iray images, packages and `truth.json` written |
| Plan item 5, Blender side | `python -I tools/blender_run.py --version all tests/blender/render_compare.py -- --run work/daz-runs/<Render run> [--case <name>]` (set `DBB_BLENDER_TIMEOUT=1500`) | 0 every acceptance check passed; run all cases for the negative controls |
| Plan item 18 swatches, Iray side | `python -I tests/daz/make_render_job.py work/render-job-swatches --set swatches`, then `daz_run.ps1 -Script tests\daz\render_compare.dsa -Instance Swatch -Job work\render-job-swatches\job.json -TimeoutSec 1800` | make: 0 swatches, maps and job written (no Daz content: the swatches are the repository's own, shaded with Daz's shader presets read only); run: 0 Iray images and `swatches/pkg-<variant>` written. The item 5 set's characters carry `"skin"` checks (plan item 18): their job gets `skyHdr`, and the Daz run adds `iray-cheek.png` and, after the export, `iray-cheek-nobump.png` (every bump and normal map of the figure and its followers off) |
| Plan item 18, Blender side | as plan item 5's Blender side on a swatch run or an item 5 run (`--case swatches` for the swatches alone) | 0 every check passed; before plan item 18.2 the skin, eye, detail and most swatch checks fail on the old recipe (the expected red) |
| Plan item 19.1, synthetic | `python -I tools/blender_run.py --version all tests/blender/test_camera_synth.py` | 0 the imported cameras project 15 random cameras as `dbb_format.camera.project()` does (2e-3 px), bone parents, scene camera, animation; the negative controls (Auto fit on landscape, Horizontal fit on portrait, shift sign flipped, an orbit with its keys muted) fail |
| Plan item 19.1, Iray side | `python -I tests/daz/make_camera_job.py work/camera-job [--only a,b]`, then `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\camera_compare.dsa -Instance Camera -Job work\camera-job\job.json -TimeoutSec 2400` | make: 0 job written; run: 0 Iray images of 60 emissive markers per shot (three aspects, 18/50/135 mm, two frame widths, shifts, orthographic, a camera parented to a moving node, 3 animated frames, depth of field at three distances) and the package. No Daz content |
| Plan item 19.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/camera_compare.py -- --run work/daz-runs/<Camera run>` (set `DBB_BLENDER_TIMEOUT=1500`; about 15 s each) | 0 every marker centroid of Cycles within 1 px of Iray's (pairs of about the same size; at least 80% of the markers paired), depth of field blur diameters within 10%, both negative controls (Auto fit, f-stop not divided by 10) off |
| Plan item 19.1, a camera alone, one click | `python -I tests/link_camera.py` (Daz and Blender together; about a minute; needs no content and no plugin, so it runs while Ferry is installed for real) | 0 through a test mailbox the plugin's one-click way, to 5.2 the one camera selected (the scene's other camera and a node stay), to 5.3 with nothing selected and "every camera" on both cameras (not the node): Blender holds the package's cameras and nothing else, the active (else first) one is the scene camera at Daz's render size, Daz's log holds both status lines and no message box |
| Render probe (plan item 5) | `daz_run.ps1 -Script tests\daz\probe_render.dsa -Instance Probe` | 0 probe ran: renderers, render elements, properties and enum items |
| ERC probe (plan item 6) | `daz_run.ps1 -Script tests\daz\probe_erc.dsa -Instance Erc -TimeoutSec 900`, then `python -I tests/daz/check_erc.py work/daz-runs/<run> --negative` | 0 the rules of `dbb_format.formula` match Daz (findings in `platform-facts.md`) |
| Plan item 6, Daz export | `daz_run.ps1 -Script tests\daz\jcm_g9.dsa -Instance Jcm -Job <job.json> -TimeoutSec 1200`, job `{"mode": "export"}` | 0 `pkg-rest` (controls) written; an export older than the current format cannot be read: export again |
| Plan item 6, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_jcm.py -- --run work/daz-runs/<export run>` | 0 poses recorded (native and Rigify); writes `jcm-poses-<5.2\|5.3>.json` |
| Plan item 6, Daz check | `daz_run.ps1 -Script tests\daz\jcm_g9.dsa -Instance Jcm -Job <job.json> -Then tests\daz\check_jcm.py -TimeoutSec 1200`, job `{"mode": "check", "poses": [<pose files>]}` | 0 every value within 0.001 of Daz, negative control fails |
| One-click send on generated data | `python -I tools/blender_run.py --version all tests/blender/test_link_synth.py` | 0 ok (no Daz content, no Daz) |
| Plan item 7, live round trip | `python -I tests/link_g9.py` (Daz and Blender together: one heavy group; about 2 minutes) | 0 the Daz run, `tests/daz/check_link_g9.py` and both Blender runs passed; 2 a Daz is open |
| Plan item 7 with the plugin | `python -I tests/link_g9.py --plugin` (the installed DLL must be `build\daz-plugin`'s) | 0 as above, plus the plugin's log lines and its presence removed on close; 2 also when the plugin is not installed |
| Plan item 12.1, one-click Send to Blender | `python -I tests/link_g9.py --quick [--plugin]` (needs the DLL with `DbbQuickSendToBlenderAction` installed) | 0 as above, both rounds sent the one-click way with no message box or dialog, the status line logged twice |
| Plan item 12.1, negative control | `python -I tests/quick_send_dialog.py` (two isolated Daz runs) | 0 the report box is logged when nobody listens, the options dialog closes Daz when no settings are saved |
| Plan item 12.1, the one-click menu item | `pwsh -NoProfile -File tools\daz_run.ps1 -Script tests\daz\quick_action.dsa -Instance QuickAction -Job <job.json>` with `{"plugin": true}` (needs no content directory, so it runs while Ferry is installed for real) | 0 and by hand: `result.json` lists `DbbQuickSendToBlenderAction` ("Send to Blender", group Bridges, `&File/Send To`) and, since plan item 14.2, `DbbQuickSendPoseToBlenderAction` ("Send Pose to Blender") in the one File > Send To submenu, `DbbNoSuchAction` null; `daz-log.txt` has "Send to Blender: prompts are off (-noPrompt), so <repo>/.../Send to Blender.dsa was not run" (without the job: "... was not found") |
| Plan items 12.2 and 12.3 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_content_dirs_synth.py` (and `test_link_synth.py`) | 0 ok (no Daz content, no Daz) |
| Plan item 12.4 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_attach_synth.py` | 0 ok, with its negative controls (no Daz content, no Daz) |
| Plan item 12.4, Daz side | `daz_run.ps1 -Script tests\daz\attach_g9.dsa -Instance Attach -TimeoutSec 2400` (G9, G9 Base Shirt, Mavick Hair; `-Job` with `{"sliders": true}` keeps every slider group, as the one-click send does; about 10 minutes) | 0 every package written (`result.json`); `truth.json` for the next row |
| Plan item 12.4, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_attach_g9.py -- --run work/daz-runs/<run>` | 0 the shirt and the hair sent alone attach to Genesis 9 and match Daz within 0.001 cm at rest and in 3 poses, the changed figure's shirt comes in on its own; plan item 14.1: with Ferry's Rigify rig on Genesis 9 the shirt alone attaches and, in 3 random poses of the controls, matches the shirt attached without Rigify within 0.001 cm (Daz limits off on both, as the rig turns them off; with them on, a negative control, 0.7-12 cm); writes `attach-check-<version>.json` |
| Plan item 14.2 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_pose_update_synth.py` | 0 ok, with its negative controls (no Daz content, no Daz) |
| Plan item 14.2, Daz side | `daz_run.ps1 -Script tests\daz\pose_g9.dsa -Instance Pose -TimeoutSec 2400` (G9 and G9 Base Shirt; every slider group) | 0 every package written (`result.json`, export times there); `truth/` for the next row. A run made before a format bump cannot be read: run again |
| Plan item 14.2, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_pose_g9.py -- --run work/daz-runs/<run>` | 0 three pose updates and an animation onto Genesis 9 imported whole match Daz within 0.001 cm, the changed figure's pose is refused, negative controls fail; since plan item 17.4 the first pose put on Ferry's Rigify rig matches Daz within 0.001 cm too (`rigify_pose1_as_daz`; before, only reported: 0.31 cm off in the hands); writes `pose-check-<version>.json` |
| Plan item 17.4 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_rigify_hands_synth.py` (Rigify enabled in the temporary profile; about 1 minute a version) | 0 every hand bone turned 30 degrees about each axis on Ferry's rig as on the Daz bones alone (1e-4 cm), twist and bend together, 20 random poses and 5 frames (2e-4 cm: float32), the palm control leaves the thumb; negative controls (no twist constraint, thumb under the palm) fail (no Daz content, no Daz) |
| Plan item 14.3 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_slider_update_synth.py` | 0 slider groups added after a whole import match one whole import within 1e-5 cm, the refusals hold, negative control (merge off) fails (no Daz content, no Daz) |
| Plan item 14.3, Daz side | `daz_run.ps1 -Script tests\daz\topup_g9.dsa -Instance TopUp -TimeoutSec 2400` (G9 and G9 Base Shirt; every slider group but facs_ctrl_vW's, then that group on top) | 0 every package written (`result.json`); `truth/` for the next row |
| Plan item 15, Daz side | `daz_run.ps1 -Script tests\daz\perf_g9.dsa -Instance Perf -TimeoutSec 1800` (G9 alone, every slider group: 398 sliders) | 0 two exports written (`pkg-perf-1`, `pkg-perf-2`), every phase time and the sizes in `result.json` |
| Plan item 15, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_perf_g9.py -- --run work/daz-runs/<run> --label <name> [--before work/daz-runs/<run>/perf-before-{version}.json] [--accept 1]` | 0 three imports timed (fastest kept), peak memory, a fingerprint of the result (float32 bytes); with `--before` equal to it part by part; `--accept 1` adds item 15's numbers (the size: manifest and `objects/`, not the textures, plan.md "已答复" 19). Measure "before" from the commit before the change: `git archive` it into `work/head-<sha>` and run that tree's `tools/blender_run.py` on its copy of this script. `--nudge 1` (one vertex 1e-6 m off) is the negative control |
| Plan item 15.4 probes | `daz_run.ps1 -Script tests\daz\probe_prime_batch.dsa -Instance Prime -TimeoutSec 1800` (G9 exported, every morph primed one at a time, exported again: compare `pkg-perf-1` and `pkg-perf-2`), `daz_run.ps1 -Script tests\daz\probe_weights.dsa -Instance Weights`, `python -I tools/blender_run.py --version all tests/blender/probe_import_undo.py -- --run work/daz-runs/<Perf run>` | 0 probe ran (findings in `platform-facts.md` "Package reading and import speed") |
| Plan item 14.3, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_topup_g9.py -- --run work/daz-runs/<run>` | 0 the group added onto Genesis 9 imported whole matches Daz at three values within 0.001 cm (the shirt too), the group baked into the whole send is refused, negative control fails; writes `topup-check-<version>.json` |
| Plan item 12.3, Rigify enabled by the button | `python -I tools/blender_run.py --version all tests/blender/rigify_auto_g9.py -- --pkg work/daz-runs/<Jcm run>/pkg-rest` | 0 ok, with its negative control |
| Resident-loop probe (plan item 7) | `daz_run.ps1 -Script tests\daz\probe_resident.dsa -Instance Resident` | 0 probe ran (findings in `platform-facts.md`); `probe_timer.dsa` writes `done.json` from a timer only, so it times out by design (that was the finding) |
| Geografts on generated data | `python -I tools/blender_run.py --version all tests/blender/test_graft_synth.py` | 0 ok (no Daz content) |
| Plan item 8.1, Daz export | `daz_run.ps1 -Script tests\daz\export_graft.dsa -Instance Graft -TimeoutSec 1200` | 0 four packages and `truth.json` (weld data, cached meshes of both targets and both grafts) written |
| Plan item 8.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_graft.py -- --run work/daz-runs/<Graft run>` | 0 every welded-mesh check passed; writes `graft-check-<version>.json` |
| Plan item 8.1, back to Daz (Blender) | `python -I tools/blender_run.py --version all tests/blender/export_graft_to_daz.py -- --src work/daz-runs/<Graft run>/pkg-rest --out work/to-daz-graft` | 0 written: `work/to-daz-graft/<52\|53>/expected.json` |
| Plan item 8.1, back to Daz (Daz) | `daz_run.ps1 -Script tests\daz\load_graft.dsa -Instance LoadGraft -Job work\to-daz-graft\job.json -TimeoutSec 900`, then `python -I tests/daz/check_load_graft.py work/daz-runs/<run>` | 0 every check passed, negative controls included |
| Geograft probes (plan item 8.1) | `daz_run.ps1 -Script tests\daz\probe_graft<n>.dsa -Instance Graft` (n = empty, 2, 3, 4) | 0 probe ran (findings in `platform-facts.md`) |
| Sliders on generated data | `python -I tools/blender_run.py --version all tests/blender/test_sliders_synth.py`; the constraint stack alone: `tests/blender/probe_slider_rig.py` | 0 ok (no Daz content) |
| Plan item 9.1, Daz export | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "export"}` | 0 `pkg-sliders`, `pkg-plain` and `truth-export.json` written (about 50 s of script time) |
| Plan item 9.1, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_sliders_g9.py -- --run work/daz-runs/<export run>` | 0 combinations recorded (Blender's limits off as Daz's are, except plan item 17.3's `limits-on`: the head, an upper arm and a finger 20 degrees past their limits, an eyelid driven to its limit, clamped in Blender; an export older than 17.3 has no limits: export again); writes `sliders-combos-<5.2\|5.3>.json` and the vertex files into the export run |
| Plan item 9.1, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "check", "combos": [<both combination files>]}`, then `python -I tests/daz/check_sliders_g9.py work/daz-runs/<check run>` | 0 every combination within 0.001 cm (vertices, bones) and 0.001 (values), `limits-on` with Daz's limits on again and `limits-off` with both off among them; the 4 negative controls fail (one is Blender without its limits against Daz's `limits-on`) |
| Plan item 9.2, slider export on generated data | `python -I tools/blender_run.py --version all tests/blender/test_slider_export_synth.py` | 0 ok (no Daz content) |
| Plan item 9.2, Blender side | `python -I tools/blender_run.py --version all tests/blender/roundtrip_sliders_g9.py -- --run work/daz-runs/<9.1 export run>` | 0 combinations exported; writes `roundtrip-combos-<5.2\|5.3>.json` and one package per combination into the export run |
| Plan item 9.2, Daz check | `daz_run.ps1 -Script tests\daz\sliders_g9.dsa -Instance Sliders -Job <job.json> -TimeoutSec 1800`, job `{"mode": "roundtrip", "combos": [<both roundtrip combination files>]}`, then `python -I tests/daz/check_sliders_g9.py work/daz-runs/<roundtrip run>` | 0 every combination loaded with the loader within 0.001 cm, slider own values within 1e-6, negative controls fail; since plan item 17.2 each preset also loaded as a double click loads it (`ds-<file>-direct/`, nothing corrected) within the same tolerances, and a preset of what Blender shows (the exporter before 17.2, `native-shown-values`) passes through the loader but fails loaded directly |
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
| Plan item 10.2, Daz check | `daz_run.ps1 -Script tests\daz\anim_to_daz_g9.dsa -Instance AnimToDaz -Job <job.json> -TimeoutSec 3000`, job `{"combos": [<both anim-combos files>]}`; then the plugin leg (installed plugin) with job `{"plugin": true, "mailbox": "<export run>/anim-plugin-mailbox", "request": "<the 5.3 request file>", "scenario": "native", "combos": [<the 5.3 anim-combos file>]}` (instance AnimPlugin); then `python -I tests/daz/check_anim_to_daz_g9.py work/daz-runs/<AnimToDaz run> work/daz-runs/<AnimPlugin run>` | 0 every frame within 0.001 cm and 1e-6 (own values), timeline, keys, locks and the blocked list right, the mailbox with and without the plugin, the native preset keyed as a double click keys it within the same tolerances (plan item 17.2), negative controls fail (among them the preset of what Blender shows keyed the same way); writes `anim-check.json` |
| Plan item 10.3 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_vertex_cache_synth.py` | 0 ok (no Daz content) |
| Plan item 10.3, Daz side | `daz_run.ps1 -Script tests\daz\sim_g9.dsa -Instance Sim -TimeoutSec 3600` | 0 `pkg-sim`, `pkg-nosim`, `pkg-action` and `truth/` written, the exports kept every key, the time and the simulation |
| Plan item 10.3, Blender side | `python -I tools/blender_run.py --version all tests/blender/check_sim_g9.py -- --run work/daz-runs/<run>` | 0 the shirt at every frame and the family at three within 0.001 cm, negative controls fail, the simulation did not blow up; writes `sim-check-<version>.json` |
| Plan item 10.4 (Blender only, no Daz run) | `python -I tools/blender_run.py --version all tests/blender/check_rigify_anim_g9.py -- --run work/daz-runs/<10.1 anim run>` | 0 at FK every frame within 0.001 cm (bones, the body's vertices at six frames), at IK the joints within 0.01 cm, keys and muted curves right, the limbs left at FK, negative controls fail; writes `rigify-anim-check-<version>.json` |
| Undo after loading clothing | `python -I tests/daz/make_undo_job.py work/undo-job`, then `daz_run.ps1 -Script tests\daz\undo_clothing.dsa -Instance UndoCloth -Job work\undo-job\job.json -TimeoutSec 900`, then `python -I tests/daz/check_undo_clothing.py work/daz-runs/<run> [--baseline <run before a change>]` | 0 no prop comes back, the pose and the hold's other changes undo, Load from Blender is one undo step, the fit unchanged (no Daz content in the package) |
| Undo after loading an animated package | `tests/blender/anim_to_daz_g9.py` first (its packages), then `daz_run.ps1 -Script tests\daz\undo_timeline.dsa -Instance UndoTimeline -Job <job.json> -Then tests\daz\check_undo_timeline.py -TimeoutSec 900`, job `{"manifest": "<export run>/anim-5.3/native/manifest.json", "oldScripts": "<folder with dbb_import.js and dbb_export.js from before a change>"}` (`oldScripts` optional: the negative control) | 0 undo gives the frame rate, both ranges and the time back, redo loads them again, Load from Blender is one undo step, the old loader fails |
| Plan item 17.1 on generated data | `python -I tools/blender_run.py --version all tests/blender/test_uvsets_synth.py` | 0 ok (no Daz content); negative control: the importer, `shading.py` and `bake.py` from before 17.1 fail it |
| UV set probe (plan item 17.1) | `daz_run.ps1 -Script tests\daz\probe_uvsets.dsa -Instance UvSets -TimeoutSec 900`, then `python -I tests/daz/check_uvsets.py work/daz-runs/<run>` | 0 Daz's UV set API gives the library's DSON UV sets (findings in `platform-facts.md` "UV sets") |
| Plan item 17.1, Daz side | `git archive <commit before 17.1> daz/Scripts/DazBlenderBridge/dbb_export.js \| tar -x -C work/head-<sha>`, then `daz_run.ps1 -Script tests\daz\export_uvsets.dsa -Instance UvExport -Job <job.json> -TimeoutSec 1200 -Then tests\daz\check_export_uvsets.py`, job `{"oldExporter": "<that copy>"}` | 0 G3F Genevieve 7's sets match the library's DSON corner by corner (also with the nails on Base Female), G9 Laura's object files are the old exporter's bytes, the old export fails the DSON check |

- Plan item 4's `work/to-daz/job.json`: `{"packages": [<52 manifest>, <53 manifest>], "sourceMorphs": [[name, value],
  ...], "wrongManifest": <a daz_to_blender manifest>}`. `sourceMorphs` are the morph values of the figure the Export
  run sent to Blender (its `result.json` `info.morphValues`, non-zero ones): see `platform-facts.md` "Daz: loading what Blender wrote".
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
  `platform-facts.md` "Daz Script") and then `done.json`. `tests/daz/harness.js`, copied next to it, has the shared
  `readJob`, `stepper` (a step that records errors and timings) and `finish` (the result files); a job loads it with
  `require(<run folder> + "/harness.js")`. The driver then closes Daz, copies `log.txt` to `daz-log.txt`, restores the real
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

## Blender

- Installed: `C:\Program Files\Blender Foundation\Blender 5.2\` and `...\Blender 5.3\` (5.2.5 LTS and 5.3.1 since
  2026-12-08, both with Python 3.13.13; earlier rounds ran 5.2.3 or 5.2.5 and 5.3.0). The user's profile exists for
  5.2 only.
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
