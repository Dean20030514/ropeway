# Acceptance, probe and synthetic-test commands

What each plan item's acceptance, each probe and each test on generated data runs, with its exit codes. Moved out of
`live-testing.md` on 2026-12-11 (plan item 23); read that file first (safety, the two drivers `blender-run` and
`daz-run`, isolated instances). `daz-run transfer` here is `cargo xtask daz-run transfer`. Every Daz or
Blender run is heavy: one at a time, never in subagents. A new plan item's acceptance commands go here.

One section per check, in the order the checks were added: search for `Plan item 8.1,` (or the probe's name) and read that
section. "Run" is the command, "Exit" what its exit codes mean. No line is longer than 500 characters: Claude Code's
Grep does not show longer ones.

Plan items here are Ferry's (the transfer's plan from before the two projects were one) unless a section says root or the
number is 55 or more: those are the shared plan's.

Git on old commits (`history.md`, "合并之前的历史"): commits up to `acc4bf8` have `daz/` etc. at their root, those from
2026-12-18 to `14999d4^` under `bridge/`. Run `git archive` from the root, with the paths that commit has.

Old Daz scripts for a comparison (`oldScripts`): take the whole folder `daz/scripts` of a commit whose exporter writes
today's format (`git archive <commit> daz/scripts | tar -x -C work/old-<sha>`); `package.rs` refuses an older one's packages.

Packages and combination files written before 2026-12-23 name folders that are gone, so loading them fails with "cannot
read": rewrite the paths in copies of them. More on these three, with the old folders: `archive/old-state.md`.

## Which tests to run after a change

`cargo xtask check` first, always. Then the tests on generated data: `<name>` in the second column is
`tests/blender/test_<name>_synth.py`, run with `cargo xtask blender-run --version all <file>...`. Then, when what the two
programs hand each other changed or only a real figure shows it, the live sections below: a number in the third column is
the item in their titles (search for `item 9.1`; a side for Daz and one for Blender belong together). The first is the one
to run, the others look at part of it. Several rows changed, or none fits: all tests on generated data (next section).
The AI tools have a table of their own in `acceptance-ai.md`.

| Changed | On generated data | Live |
|---|---|---|
| `dbb_export.js`, `dbb_util.js` | `node tests/daz_transfer.js` | 34 (the scripts before and after a change), 3; then that of the area below |
| `dbb_dialog.js` | `node tests/daz_transfer.js` | 80, 122 |
| `dbb_simulate.js` | `node tests/daz_simulate.js`, `cargo test -p ropeway --test daz_simulate`, `vertex_cache` | 84, 88, 10.3, 99 |
| `dbb_import.js` | `node tests/daz_transfer.js` | 4, 75, 39, 131 (its script tests item 160 too), "Undo after loading clothing", "Undo after loading an animated package" |
| `dbb_link.js`, `link.py`, `listen.py`, `crates/mailbox*` | `cargo test -p dazblender-mailbox -p dazblender-mailbox-c`, `node tests/daz_transfer.js`, `link` | 12.1, 7 |
| `daz/plugin` | `cargo xtask build-daz-plugin` (runs its C++ tests) | 11.1, 7 ("with the plugin"), 12.1 |
| `importer.py` | `import`, `failed_import`, `hard_edges`, `limits` | 3, 105, 138 |
| sliders and correctives (`importer.py`, `formula.rs`, `sliders.rs`) | `sliders`, `slider_export`, `driver_reads`, `tests/blender/test_driver_euler.py` | 9.1, 6, 9.2, 142 |
| `shapes.py` | `shape_sliders`, `shape_apply`, `shape_preset`, `shape_rigify` | 21.1, 21.2 |
| `update.py` | `pose_update`, `slider_update` | 14.2, 14.3, 111 |
| `resend.py`, `looks.py`, `sent.py`, `again.py`, `dbb_sent.js` | `undo`, `link`, `send_again`, `library_names`, `resend`, `resend_rigify`, `looks`, `figure_again`, `node tests/daz_transfer.js` | 83, 100, 125 |
| `rigify_rig.py`, `rig_pair.py` | `rigify_axes`, `rigify_ik`, `rigify_hands`, `rigify_older`, `rigify_attach`, `rigify_again`, `resend_rigify`, `shape_rigify` | 161, 153 (`hands`), 10.4, 106, 90 ("on a posed figure"), 14.2, 12.3 |
| `animation.py` | `animation`, `animation_export`, `vertex_cache` | 10.1, 10.2, 10.3, 116 |
| `motion.py` | `retarget` | 27, 105 ("a motion with a pose slider on") |
| `capture.py`, `live.py`, `arkit.rs` | `arkit`, `facecap`, `ifacialmocap` | 9.3a, 9.3b, 107 |
| `exporter.py`, `sculpts.py` | `export`, `send_as_shown`, `send_details`, `sculpts`, `library_names`, `content_dirs`, `long_names` | 4, 96, 132, 142 |
| `clothing.py`, `collide.py` | `clothing`, `attach`, `send_again`, `collide` | 8.4, 131, 12.4, 85, 147 |
| `props.py`, `uber.py` | `props`, `clothing`, `send_again` | 101, 149, 8.4 |
| `cameras.py`, `lighting.py`, `picture.py` | `camera`, `camera_export`, `lights`, `colors`, `same_picture` | 19.1, 19.2, 19.3, 113, 122 |
| `shading.py`, `material.rs` | `materials`, `uvsets` | 18, 5, 17.1, 133 |
| Geografts, shells, `hair.py` | `graft`, `shell`, `strands` | 8.1, 31, 112; `tests/blender/check_shell.py`, `check_strands.py` (the run is at their top) |
| `hdshape.py`, `bake.py` | `hd`, `bake` | 8.3; `tests/blender/check_hd.py` (the run is at its top) |
| `groups.py`, `hidden.py`, what a hand holds | `groups`, `hidden`, `held` | 98, 97, 90, 95 |
| `engine.py`, `engine_textures.py`, `measure.py` | `cargo test -p dbb-format --lib engine`, `engine`, `engine_edges`, `engine_textures` | 114, 115, 145 |
| `daz.py`, `language.py` | `sidebar`, `fewer_clicks`, `language` | none; 123, 109 and 147 say what the tests look at |
| `crates/dbb-format*`, `blender_ext.rs` | `cargo test -p dbb-format`, `tests/blender/test_core_load.py`, `update` | 29, 29.1 |

## Every test on generated data (no Daz content; about 6 minutes)

- Run: `cargo xtask blender-run --version all tests/blender`, or some of them: `tests/blender/test_<name>.py ...`. What each checks, its limits, negative controls and options are at the top of its file. After a change to `rigify_rig.attach` or `_Matcher` also rerun 10.4, 14.1 and 14.2 on Genesis 9 (sections below)
- Exit: 0 every test passed in 5.2 and 5.3; the last line names those that failed

## Probes behind them (records only)

- Run: `cargo xtask blender-run` on `tests/blender/probe_slider_rig.py` (the slider constraints alone), `tests/blender/probe_rigify_ik.py [-- --seed N] [--amplitude A] [--rounds R]`
- Exit: 0 the probe ran

## Rotation model vs Daz

- Run: `cargo xtask accept daz-check probe work/daz-runs/<run>` (after a `tests/daz/probe_api.dsa` run)
- Exit: 0 match, 1 mismatch

## Plan item 3, Daz side

- Run: `cargo xtask daz-run transfer --script tests\daz\export_g9.dsa --instance Export --timeout 900`
- Exit: 0 four packages and `truth.json` written

## Plan item 3, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 every acceptance check passed

## Plan item 4, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/export_g9_to_daz.py -- --src work/daz-runs/<Export run>/pkg-pose1 --out work/to-daz`
- Exit: 0 exported, refusals checked; writes `work/to-daz/<52|53>/`

## Plan item 4, Daz side

- Run: `cargo xtask daz-run transfer --script tests\daz\load_g9.dsa --instance LoadG9 --job work\to-daz\job.json --then-check load-g9 --timeout 600`
- Exit: 0 every acceptance check passed

## Loading probe (plan item 4)

- Run: `cargo xtask accept make-job load-probe <pkg-rest> work/load-probe`, then `daz-run transfer --script tests\daz\probe_load.dsa --instance Load --job work\load-probe\job.json`
- Exit: 0 probe ran (findings in `platform-facts.md`)

## Plan item 5, Iray side

- Run: `cargo xtask accept make-job render work/render-job`, then `cargo xtask daz-run transfer --script tests\daz\render_compare.dsa --instance Render --job work\render-job\job.json --timeout 2400`
- Exit: make: 0 job written, 1 content missing; run: 0 Iray images, packages and `truth.json` written

## Plan item 5, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/render_compare.py -- --run work/daz-runs/<Render run> [--case <name>]` (set `ROPEWAY_BLENDER_TIMEOUT=1500`)
- Exit: 0 every acceptance check passed; run all cases for the negative controls

## Plan item 18 swatches, Iray side

- Run: `cargo xtask accept make-job render work/render-job-swatches --set swatches`, then `daz-run transfer --script tests\daz\render_compare.dsa --instance Swatch --job work\render-job-swatches\job.json --timeout 1800`
- Exit: make: 0 swatches, maps and job written (no Daz content: the swatches are the repository's own, shaded with Daz's shader presets read only); run: 0 Iray images and `swatches/pkg-<variant>` written.
  The item 5 set's characters carry `"skin"` checks (plan item 18): their job gets `skyHdr`, and the Daz run adds `iray-cheek.png` and, after the export, `iray-cheek-nobump.png` (every bump and normal map of the figure and its followers off)

## Plan item 18, Blender side

- Run: as plan item 5's Blender side on a swatch run or an item 5 run (`--case swatches` for the swatches alone)
- Exit: 0 every check passed; before plan item 18.2 the skin, eye, detail and most swatch checks fail on the old recipe (the expected red)

## Plan item 19.1, Iray side

- Run: `cargo xtask accept make-job camera work/camera-job [--only a,b]`, then `cargo xtask daz-run transfer --script tests\daz\camera_compare.dsa --instance Camera --job work\camera-job\job.json --timeout 2400`
- Exit: make: 0 job written; run: 0 Iray images of 60 emissive markers per shot (three aspects, 18/50/135 mm, two frame widths, shifts, orthographic, a camera parented to a moving node, 3 animated frames, depth of field at three distances) and the package. No Daz content

## Plan item 19.1, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/camera_compare.py -- --run work/daz-runs/<Camera run>` (set `ROPEWAY_BLENDER_TIMEOUT=1500`; about 15 s each)
- Exit: 0 every marker centroid of Cycles within 1 px of Iray's (pairs of about the same size; at least 80% of the markers paired), depth of field blur diameters within 10%, both negative controls (Auto fit, f-stop not divided by 10) off

## Plan item 19.2, Iray side

- Run: `cargo xtask accept make-job light work/light-job` (the measurements; `--followup` the second run) or `work/light-accept --accept` (acceptance: 133 shots, each exported;
  `--only <group>,...` for a few), then `cargo xtask daz-run transfer --script tests\daz\light_compare.dsa --instance Light --job <folder>\job.json --timeout 4800`; the measurements are read by `cargo xtask accept daz-check light-fit <run> --json work/light-fit.json`
- Exit: make: 0 job written; run: 0 Iray images of a grey plane lit by one light (every kind, two fluxes, two distances, plain, close-ups, cylinders, spot cones, spots with a Light Geometry, temperatures, IES), the dome (six views of a direction map with Dome Rotation and Orientation),
  the sun and sky at 25 sun elevations (the sky alone, half the sun), the tone mapper's settings, an emitting plate; with `--accept` a package per shot. No Daz content

## Plan item 19.2, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/light_compare.py -- --run work/daz-runs/<Light run made with --accept>` (set `ROPEWAY_BLENDER_TIMEOUT=3600`); `tests/blender/light_units.py` measures Cycles' own light units
- Exit: 0 the plane's centre within 5% of Iray's for every kind of light, flux and distance, plain lights, cylinders, the dome, the tone mapper (Film ISO 0 and off too) and IES profiles; spot falloff within 10% (plain spots, rectangle and disc spots too);
  chromaticity within 3% and brightness within 5% (temperatures, tints, emission at 2700 K, the sun and sky); the dome's six views within 5%; the imported sky's sun within 2° of Daz's; every package's lights, world and exposure came in;
  negative controls (exposure 0, dome rotation dropped, spot falloff dropped, temperature dropped, the sky's per-channel scaling dropped) fail. Sphere and cylinder spots and a Two Sided cylinder are recorded, not checked

## Plan item 19.2, a scene without Iray's settings

- Run: `cargo xtask daz-run transfer --script tests\daz\export_no_env.dsa --instance NoEnv`
- Exit: 0 a camera exported from a new scene (no Environment or Tonemapper node) gives a package without environment and tone mapping and no warning; with both nodes added, both are exported, still no warning. No Daz content

## Plan items 19.1 and 19.2, cameras or lights alone, one click

- Run: `cargo xtask accept link-camera` (Daz and Blender together; about two minutes; needs no content and no plugin, so it runs whatever is installed for real)
- Exit: 0 through a test mailbox the plugin's one-click way in four rounds, what is selected and nothing else of the scene's two cameras, two lights and a node: to 5.2 one camera, to 5.3 both, to 5.2 one light, to 5.3 both lights
  (since item 150; until then two rounds went with the dialog's ticks for every camera and every light, which are gone; the test still saves both as on, and they count no more): Blender holds the package's cameras and lights and nothing else, with cameras the active (else first) one is the scene camera at Daz's render size, Daz's log holds the four status lines and no message box

## Plan item 19.3, cameras back to Daz

- Run: `cargo xtask accept make-job camera work/camera-back` (the markers), then `cargo xtask blender-run --version all tests/blender/camera_back.py -- --out work/camera-back` (set `ROPEWAY_BLENDER_TIMEOUT=1500`),
  then `cargo xtask daz-run transfer --script tests\daz\camera_back.dsa --instance CamBack --job work\camera-back\job.json --timeout 1800`,
  then `cargo xtask blender-run --version 5.3 tests/blender/camera_back.py -- --out work/camera-back --compare work/daz-runs/<CamBack run>` (rerun the first step before another Daz run: the Daz run takes the one-click requests)
- Exit: 0 Cycles renders of 9 cameras plus 3 animated frames and a one-click camera per Blender version;
  in Daz every package loads with no warning and reads back as sent, an existing camera under a turned node is updated in place, still cameras show the same at frames 0 and 4, the animated one is keyed over 3 frames, the one-click request is answered, undo removes a camera it made;
  Iray's markers within 1 px of Cycles' (markers a neighbour's light reaches left out), at Blender's render size; negative controls (shift flipped, a camera keyed the plain way) off. No Daz content

## Mesh smoothing probe (plan item 20)

- Run: `daz-run transfer --script tests\daz\probe_smoothing.dsa --instance Smooth --job <json with "hdr": a uniform dome .hdr, "maxSamples": 32> --timeout 1800` (without `hdr` no renders), then `cargo xtask blender-run --version 5.3 tests/blender/check_smoothing_probe.py -- --run work/daz-runs/<run>`
- Exit: 0 probe ran: the G9 Base Shirt's and Shorts' smoothing modifier values, cached shapes with smoothing off, Interactive Update off and on, Iray renders of each, what a Daz to Blender package holds (findings in `platform-facts.md`)

## Plan items 8.4 and 20, Blender clothing in Daz

- Run: the four steps at the end of `platform-facts.md` "Daz: clothing made in Blender" (Instances ClothFig, ClothFit)
- Exit: 0 per Blender version 72 checks: 8.4's, then the smoothing modifier and content type after the fit and after reloading the asset, face groups, fewer vertices inside the body smoothed than not, no more than Daz's G9 Base Shirt smoothed, at rest smoothing moves only the open edges; recorded: the other face group setting, 10 collision iterations, the navel morphs at 0

## Shape control probes (plan item 21.0)

- Run: `daz-run transfer --script tests\daz\probe_shape_controls.dsa --instance Shape --timeout 2400` (every `/Actor` control alone at 0.5 and 1: what it moves, linearity); `daz-run transfer --script tests\daz\probe_shape_scale.dsa --instance ShapeScale --timeout 1200`, then `cargo xtask blender-run --version all tests/blender/check_shape_scale.py -- --run work/daz-runs/<ShapeScale run>`
- Exit: 0 probes ran; the check passes when Blender's import matches Daz at rest (findings in `platform-facts.md`)

## Plan item 29.1, the Rust modules

- Run: `cargo test -p dbb-format` (part of `cargo xtask check`)
- Exit: 0 the nine modules' tests (were `tests/test_<module>.py`: axes, formula, lights, png, retarget, rotation, shells, strands, subd)

## Plan item 29.1, the Python binding

- Run: `cargo xtask pymodule`, then `python -I -m unittest discover -s tests -p test_core.py` (part of `cargo xtask check`, once per Python version)
- Exit: 0 `dbb_format` is the one file in `build/python/`, its submodules are in `sys.modules` under the Python modules' old names, with Python's types and exceptions; since root plan item 77 every name it has is used by the extension or `tests/blender`, and the other way round.
  Negative controls: without the `sys.modules` registration in `crates/dbb-format-py/src/lib.rs` the tests fail; with a name nobody uses `NamesTest` fails

## Plan item 29, the extension zip (every batch)

- Run: `cargo xtask build-blender-ext --zip`, then `cargo xtask blender-run --version all tests/blender/check_ext_zip.py`
- Exit: 0 the newest `dist/ropeway-*.zip` (at the repository root) installed with Blender's own operator into the temporary profile: enabled, `dbb_format` loaded from there as one file, every one of its `MODULES` registered, calls work.
  Negative controls (2026-12-17): without the module the build refuses (exit 1; since 25.2 `cargo test -p xtask blender_ext`); the 0.4.0 zip (no module) fails the check

## Root plan item 69 (was 28), the mailbox library

- Run: `cargo test -p dazblender-mailbox -p dazblender-mailbox-c` (part of `cargo xtask check`, Linux CI too)
- Exit: 0 the rules M1-M19 of `spec\MAILBOX.md` for tool calls and packages, claim races, and the C interface: a non-ASCII folder, a caught panic, every `pub unsafe extern "C" fn` through `guard()` and declared in `include/ropeway_mailbox.h`.
  Negative controls (2026-12-23): a claim marker that is not created exclusively fails `claim_is_exclusive`, `claim_race`, `claim_race_threads` and `claim_and_withdraw_race`; `guard()` without `catch_unwind` ends the test process ("panic in a function that cannot unwind").
  After restoring an edited file set its modification time to now: Copy-Item keeps the old one, and cargo then does not rebuild

## Root plan items 69 (was 28) and 70, the plugin

- Run: `cargo xtask build-daz-plugin --sdk <DS6 SDK>`; then `dumpbin /exports` and `/dependents` on the DLL
- Exit: 0 cargo builds the library, its Qt test (`toolCall`, `package`) and `DbmcpBusyTest` pass. The DLL exports the same 3 functions; its size and imports: `platform-facts.md`

## Root plan items 69 (was 28) and 70, live

- Run: the built DLL copied into `plugins` (UAC), then the item 7 and 12.1 sections with `--plugin` and 12.1's menu item section
- Exit: 0 as those sections say

## Plan item 27, Daz export

- Run: `daz-run transfer --script tests\daz\export_retarget.dsa --instance RetargetFig --timeout 900`
- Exit: 0 `pkg-g9` (Genesis 9) and `pkg-g8` (Genesis 8 Basic Female), each at rest, no sliders

## Plan item 27, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/retarget_to_daz.py -- --run work/daz-runs/<RetargetFig run>`
- Exit: 0 per figure and version: the synthetic Mixamo BVH (52 bones matched) and on Genesis 9 its own random animation through Blender's BVH exporter, on Genesis 8 that BVH from Genesis 9, applied:
  every mapped bone as the formula asks within 0.01 degrees as Blender evaluates it (Daz's formulas acting), Genesis 9's own animation back within 0.001 cm, Rigify on Genesis 9 within 0.001 cm (10.4's FK measure), 900 frames timed;
  negative controls (the next frame, no settling: Genesis 9's eyes, Genesis 8's toes) fail; each exported with animation and every frame recorded into `retarget-<g9|g8>-<version>.json` and `retarget-<version>/` in the export run

## Plan item 27, Daz check

- Run: `daz-run transfer --script tests\daz\anim_to_daz_g9.dsa --instance RetargetG9 --job <job.json> --timeout 3000`, job `{"combos": [<both retarget-g9 files>], "figure": {"file": "Genesis 9/Genesis 9.duf", "node": "Genesis9"}}`;
  the same with instance RetargetG8 and `{"combos": [<both retarget-g8 files>], "figure": {"file": "Genesis 8 Female/Genesis 8 Basic Female.duf", "node": "Genesis8Female"}}`; then `cargo xtask accept daz-check retarget-to-daz work/daz-runs/<RetargetG9 run> work/daz-runs/<RetargetG8 run>`
- Exit: 0 every frame of every scenario within 0.001 cm (bone points, vertices) as 10.2 measures, loads clean, timeline and keys right, the Mixamo scenarios a frame off fail; writes `retarget-check.json` into each run

## Plan item 21.2, Daz export

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape212 --job <job.json> --timeout 2400`, job `{"mode": "apply", "seed": 20261212, "count": 5}`
- Exit: 0 `pkg-figure`, `pkg-shape`, `pkg-v0`..`pkg-v4` (5 random shapes, in `result.json` info.shapes), `pkg-attach-v0`, `pkg-topup-v0`, `pkg-full-v0`, `pkg-pose-v0` and `truth-pose-v0.json`, `pkg-pose-sent`, `pkg-attach-sent` written

## Plan item 21.2, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/apply_shape_g9.py -- --run work/daz-runs/<apply run>` (set `ROPEWAY_BLENDER_TIMEOUT=2400`)
- Exit: 0 each shape applied: rest bones within 0.001 cm and 3 poses within 0.02 cm of the figure Daz sent at it, sent back (every shape slider);
  Rigify: the motion kept (0.02 cm), animation converted back against the same bake, rig made again and conversion on `pkg-v1` (the baseline, recorded): at FK within 0.001 cm beyond the baseline's, at IK (joints), after the apply and in the baseline,
  within 0.01 cm where a limb bends 0.5 degrees or more and 0.2 cm where straighter (plan item 26.1's limits, history.md "已答复" 41), each limb's IK control moves it at IK only, controls at rest put the Daz bones at their rest (0.001 cm);
  12.4, 14.2, 14.3 at v0 taken (14.3's update exported without the shape groups, as rule 26 has it); at the shape sent 14.2 refused and 12.4's shirt imported on its own with a warning; writes `apply-combos-<version>.json`, `apply-<version>/` and `apply-check-<version>.json` into the apply run

## Plan item 21.2, back in Daz

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape212b --job <job.json> --timeout 2400`, job `{"mode": "back", "combos": [<both apply-combos files>]}`, then `cargo xtask accept daz-check apply-g9 work/daz-runs/<back run>`
- Exit: 0 every load ok without warnings; Daz's shape sliders' own values within 1e-6 of Blender's, vertices and bones within 0.02 cm (dual-quaternion blends apart, as 21.1), by Load from Blender's loader and by double clicks on the two presets alike (the two within 1e-4 cm)

## Plan item 25.1, zips against Blender (negative control)

- Run: `cargo xtask build-blender-ext`, then with `$env:ROPEWAY_ZIP_SAMPLES="$PWD\work\zip-samples"` `cargo test -p xtask samples_for_blender`, then for each of its three zips, with `BLENDER_USER_RESOURCES` set to an empty temporary folder, `"<Blender 5.x>\blender.exe" --factory-startup --command extension validate <zip>`
- Exit: `good.zip` 0; `bad-crc-manifest.zip` 1 (Bad CRC-32); `bad-crc-module.zip` 0 (validate reads only the manifest, `platform-facts.md` "Zip files")

## Plan item 30, installer diagnose (`ropeway status` since root plan item 72)

- Run: `cargo test -p dazblender-installer` (each check fine, missing and blocked with the test world), then `cargo xtask accept install --only fresh --no-daz` (heavy: Blender 5.2 and 5.3, test profiles)
- Exit: 0: the extension installed into the test profiles is reported installed, enabled and loaded on both; with its `dbb_format.pyd` overwritten by garbage, enabled but not loaded (status exit 1)

## Plan item 21.1, Daz export

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape211 --job <job.json> --timeout 2400`, job `{"mode": "export"}`
- Exit: 0 `pkg-figure`, `pkg-shape`, `pkg-baked`, `pkg-attach`, `pkg-topup`, `pkg-full`, `pkg-pose`, `truth-export.json` and `truth-pose.json` written, the slider update with a shape group refused

## Plan item 21.1, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_shape_g9.py -- --run work/daz-runs/<export run>` (set `ROPEWAY_BLENDER_TIMEOUT=1500`)
- Exit: 0 at the shape sent within 0.02 cm of the shape baked in and of Daz (the baked one of Daz: 0.0005 cm; history.md "已答复" 32); 12.4, 14.2 and 14.3 on a dialled figure; writes `shape-combos-<version>.json` (25 combinations), the vertex files and `shape-check-<version>.json` into the export run

## Plan item 21.1, Daz check

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape211 --job <job.json> --timeout 2400`, job `{"mode": "check", "combos": [<both combination files>]}`, then `cargo xtask accept daz-check shape-g9 work/daz-runs/<check run>`
- Exit: 0 every combination within 0.02 cm (vertices, bones; history.md "已答复" 32) and 0.001 (corrective and expression values); vertices dual-quaternion skinning blends from bones of different scales reported apart (within 0.02 cm at rest)

## Camera loading probe (plan item 19.3)

- Run: `daz-run transfer --script tests\daz\probe_camera_load.dsa --instance CamLoad`
- Exit: 0 probe ran: Pixel Size setters, render size (with a 1-sample Iray render), DzQuat order, setWSPos/setWSRot free, parented and per frame, keys from setting values, viewport camera, find by name, undo

## Render probe (plan item 5)

- Run: `daz-run transfer --script tests\daz\probe_render.dsa --instance Probe`
- Exit: 0 probe ran: renderers, render elements, properties and enum items

## ERC probe (plan item 6)

- Run: `daz-run transfer --script tests\daz\probe_erc.dsa --instance Erc --timeout 900`, then `cargo xtask accept daz-check erc work/daz-runs/<run>`
- Exit: 0 the rules of `dbb_format.formula` match Daz (findings in `platform-facts.md`); with `--negative` two wrong rules (chord slopes, multiply before adding) must fail too

## Plan item 6, Daz export

- Run: `daz-run transfer --script tests\daz\jcm_g9.dsa --instance Jcm --job <job.json> --timeout 1200`, job `{"mode": "export"}`
- Exit: 0 `pkg-rest` (controls) written; an export older than the current format cannot be read: export again

## Plan item 6, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_jcm.py -- --run work/daz-runs/<export run>`
- Exit: 0 poses recorded (native and Rigify); writes `jcm-poses-<5.2|5.3>.json`

## Plan item 6, Daz check

- Run: `daz-run transfer --script tests\daz\jcm_g9.dsa --instance Jcm --job <job.json> --then-check jcm --timeout 1200`, job `{"mode": "check", "poses": [<pose files>]}`
- Exit: 0 every value within 0.001 of Daz, negative control fails

## Plan item 7, live round trip

- Run: `cargo xtask accept link` (Daz and Blender together: one heavy group; about 2 minutes)
- Exit: 0 the Daz run, `accept daz-check link-g9` and both Blender runs passed; 2 a Daz is open

## Plan item 7 with the plugin

- Run: `cargo xtask accept link --plugin` (the installed DLL must be `build\daz-plugin`'s)
- Exit: 0 as above, plus the plugin's log lines and its presence removed on close; 2 also when the plugin is not installed

## Plan item 12.1, one-click Send to Blender

- Run: `cargo xtask accept link --quick [--plugin]` (needs the DLL with `DbbQuickSendToBlenderAction` installed)
- Exit: 0 as above, both rounds sent the one-click way with no message box or dialog, the status line logged twice; the first
  round goes before anything was saved, and only its line says that it went with the standard settings (root plan item 134)

## Plan item 12.1, negative control

- Run: `cargo xtask accept quick-dialog` (two isolated Daz runs)
- Exit: 0 the report box is logged when nobody listens, the options dialog of `Send to Blender...` closes Daz (since root plan item 134 the one-click way opens none)

## Plan item 12.1, the one-click menu item

- Run: `cargo xtask daz-run transfer --script tests\daz\quick_action.dsa --instance QuickAction --job <job.json>` with `{"plugin": true}` (needs no content directory, so it runs whatever is installed for real)
- Exit: 0 and by hand: `result.json` lists `DbbQuickSendToBlenderAction` ("Send to Blender", group Bridges, `&File/Send To`) and, since plan item 14.2, `DbbQuickSendPoseToBlenderAction` ("Send Pose to Blender") in the one File > Send To submenu, `DbbNoSuchAction` null;
  `daz-log.txt` has "Send to Blender: prompts are off (-noPrompt), so <repo>/.../Send to Blender.dsa was not run" (without the job: "... was not found")

## Plan item 12.4, Daz side

- Run: `daz-run transfer --script tests\daz\attach_g9.dsa --instance Attach --timeout 2400` (G9, G9 Base Shirt, Mavick Hair; `--job` with `{"sliders": true}` keeps every slider group, as the one-click send does; about 10 minutes)
- Exit: 0 every package written (`result.json`); `truth.json` for the next section

## Plan item 12.4, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_attach_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 the shirt and the hair sent alone attach to Genesis 9 and match Daz within 0.001 cm at rest and in 3 poses, the changed figure's shirt comes in on its own;
  plan item 14.1: with Ferry's Rigify rig on Genesis 9 the shirt alone attaches and, in 3 random poses of the controls, matches the shirt attached without Rigify within 0.001 cm (Daz limits off on both, as the rig turns them off; with them on, a negative control, 0.7-12 cm); writes `attach-check-<version>.json`

## Plan item 14.2, Daz side

- Run: `daz-run transfer --script tests\daz\pose_g9.dsa --instance Pose --timeout 2400` (G9 and G9 Base Shirt; every slider group)
- Exit: 0 every package written (`result.json`, export times there); `truth/` for the next section. A run made before a format bump cannot be read: run again

## Plan item 14.2, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_pose_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 three pose updates and an animation onto Genesis 9 imported whole match Daz within 0.001 cm, the changed figure's pose is refused, negative controls fail; since plan item 17.4 the first pose put on Ferry's Rigify rig matches Daz within 0.001 cm too (`rigify_pose1_as_daz`; before, only reported: 0.31 cm off in the hands); writes `pose-check-<version>.json`

## Plan item 14.3, Daz side

- Run: `daz-run transfer --script tests\daz\topup_g9.dsa --instance TopUp --timeout 2400` (G9 and G9 Base Shirt; every slider group but facs_ctrl_vW's, then that group on top)
- Exit: 0 every package written (`result.json`); `truth/` for the next section

## Plan item 15, Daz side

- Run: `daz-run transfer --script tests\daz\perf_g9.dsa --instance Perf --timeout 1800` (G9 alone, every slider group: 398 sliders)
- Exit: 0 two exports written (`pkg-perf-1`, `pkg-perf-2`), every phase time and the sizes in `result.json`

## Plan item 15, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_perf_g9.py -- --run work/daz-runs/<run> --label <name> [--before work/daz-runs/<run>/perf-before-{version}.json] [--accept 1]`
- Exit: 0 three imports timed (fastest kept), peak memory, a fingerprint of the result (float32 bytes); with `--before` equal to it part by part; `--accept 1` adds item 15's numbers (the size: manifest and `objects/`, not the textures, history.md "已答复" 19).
  Measure "before" from the commit before the change: `git archive` it into `work/head-<sha>` (`git -C .. archive` for an old commit: "Git on old commits" above) and run that tree's `cargo xtask blender-run` on its copy of this script. `--nudge 1` (one vertex 1e-6 m off) is the negative control

## Plan item 15.4 probes

- Run: `daz-run transfer --script tests\daz\probe_prime_batch.dsa --instance Prime --timeout 1800` (G9 exported, every morph primed one at a time, exported again: compare `pkg-perf-1` and `pkg-perf-2`), `daz-run transfer --script tests\daz\probe_weights.dsa --instance Weights`, `cargo xtask blender-run --version all tests/blender/probe_import_undo.py -- --run work/daz-runs/<Perf run>`
- Exit: 0 probe ran (findings in `platform-facts.md` "Package reading and import speed")

## Plan item 36 probe

- Run: `cargo xtask blender-run --version all tests/blender/probe_buffer_formats.py [-- --out 'work/probe-buffer-formats-{version}.json']` (quote `{version}` in PowerShell: unquoted it is a script block)
- Exit: 0 every property the extension reads or writes timed with each 32-bit buffer format, every buffer read back equal (findings in `platform-facts.md` "Package reading and import speed")

## Plan item 14.3, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_topup_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 the group added onto Genesis 9 imported whole matches Daz at three values within 0.001 cm (the shirt too), the group baked into the whole send is refused, negative control fails; writes `topup-check-<version>.json`

## Plan item 12.3, Rigify enabled by the button

- Run: `cargo xtask blender-run --version all tests/blender/rigify_auto_g9.py -- --pkg work/daz-runs/<Jcm run>/pkg-rest`
- Exit: 0 ok, with its negative control

## Resident-loop probe (plan item 7)

- Run: `daz-run transfer --script tests\daz\probe_resident.dsa --instance Resident`
- Exit: 0 probe ran (findings in `platform-facts.md`); `probe_timer.dsa` writes `done.json` from a timer only, so it times out by design (that was the finding)

## Plan item 8.1, Daz export

- Run: `daz-run transfer --script tests\daz\export_graft.dsa --instance Graft --timeout 1200`
- Exit: 0 four packages and `truth.json` (weld data, cached meshes of both targets and both grafts) written

## Plan item 8.1, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_graft.py -- --run work/daz-runs/<Graft run>`
- Exit: 0 every welded-mesh check passed; writes `graft-check-<version>.json`

## Plan item 8.1, back to Daz (Blender)

- Run: `cargo xtask blender-run --version all tests/blender/export_graft_to_daz.py -- --src work/daz-runs/<Graft run>/pkg-rest --out work/to-daz-graft`
- Exit: 0 written: `work/to-daz-graft/<52|53>/expected.json`

## Plan item 8.1, back to Daz (Daz)

- Run: `daz-run transfer --script tests\daz\load_graft.dsa --instance LoadGraft --job work\to-daz-graft\job.json --timeout 900`, then `cargo xtask accept daz-check load-graft work/daz-runs/<run>`
- Exit: 0 every check passed, negative controls included

## Plan item 34, the mailbox link without the exporter

- Run: `daz-run transfer --script tests\daz\link_alone.dsa --instance LinkAlone --timeout 300`; negative control: the same with `--job <job.json>`, job `{"scripts": "<the scripts folder from before plan item 34>"}`
- Exit: 0 every check in `result.json` passed: Ferry's scripts but `dbb_export.js` copied into the run folder, `dbb_link.js` loads from there, sends, lists, reads and claims a request in a test mailbox, and handling it writes a failed reply (the importer needs the exporter); the negative control's `dbb_link.js` does not load (`ok` false). Loads no content

## Plan item 34, Ferry's Daz scripts before and after a change

- Run: the old scripts' whole folder ("Old Daz scripts for a comparison" above), then `daz-run transfer --script tests\daz\same_scripts.dsa --instance SameScripts --job <job.json> --timeout 1200`, job `{"oldScripts": "<that folder>", "packages": [<Blender-to-Daz manifests>]}`; negative control: `oldScripts` a copy of today's scripts with a mutation
- Exit: 0 every check in `result.json` passed: in one session Genesis 9 with the Toon Base Shorts, an arm keyed over frames 0-10, a camera parented to the head bone with its focal length keyed and three lights (a spot on `l_hand`, a point,
  a distant parented to the camera) exported by both into the same files and result (JSON without `created`/`timings`, two exports by the new scripts the same too);
  each package loaded into a fresh Genesis 9 by both, each load ok and loading something, the same result and every numeric property of every node and modifier the same (value, own value, lock, limits, keys); `smoothClothing` on the shorts the same.
  Item 34's negative control (no bone parent, a channel left unlocked, a boolean inverted) failed `export_same_files`, `load_1_same_scene`, `load_2_same_scene` and `smoothing_same`. About 110 s of script time

## Plan item 31, a graft's morph follows its target's

- Run: after the 8.1 Daz export and "back to Daz (Blender)" sections and 8.1's `work/to-daz-graft/job.json` (below): `daz-run transfer --script tests\daz\graft_follow.dsa --instance GraftFollow --job work\to-daz-graft\job.json --timeout 900`
- Exit: 0 every check in `result.json` passed (48 for four packages): at 1, 0.5, 0.25, 0 both morphs show the value and move by that much of their own deltas (0.001 cm), the graft follows the target's slider after loading, a saved scene loads back the same; negative controls (the graft's own value set as before plan item 31, auto-follow off) fail those checks. About 80 s of script time

## Plan item 39, the same shape key sent to Daz again

- Run: `daz-run transfer --script tests\daz\resend_morph.dsa --instance ResendMorph --job <job.json> --timeout 1200`, job `{"package": "<a Blender-to-Daz package with a Genesis 9 morph>/manifest.json"}` (item 39: the link round trip's `DBB_Belly_52`,
  its manifest's paths rewritten after the merge as above); negative controls: the same with `"scripts": "<the scripts folder from before plan item 39>"`, and with a copy whose `ferryMorph` returns true
- Exit: 0 every check in `result.json` passed (61): the package's morph, its deltas times 1, 0.5, 2, sent three times into one Genesis 9 with the same unmapped content directory, a new one each send, and a content directory mapped for the session before Genesis 9 loads, then the scene saved,
  loaded and sent once more (times 1.5); each send loads, leaves one morph of that name with this send's deltas (1e-4 cm) and the package's value. A user's morph of the same name (another folder and group: as loaded, edited, and saved and loaded) is refused and keeps its deltas.
  The old scripts fail 19 checks (sends after the first update and after the reload), the always-true copy exactly the 6 user checks. About 110 s of script time

## Geograft probes (plan item 8.1)

- Run: `daz-run transfer --script tests\daz\probe_graft<n>.dsa --instance Graft` (n = empty, 4)
- Exit: 0 probe ran (findings in `platform-facts.md`)

## Plan item 9.1, Daz export

- Run: `daz-run transfer --script tests\daz\sliders_g9.dsa --instance Sliders --job <job.json> --timeout 1800`, job `{"mode": "export"}`
- Exit: 0 `pkg-sliders`, `pkg-plain` and `truth-export.json` written (about 50 s of script time)

## Plan item 9.1, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_sliders_g9.py -- --run work/daz-runs/<export run>`
- Exit: 0 combinations recorded (Blender's limits off as Daz's are, except plan item 17.3's `limits-on`: the head, an upper arm and a finger 20 degrees past their limits, an eyelid driven to its limit, clamped in Blender; an export older than 17.3 has no limits: export again); writes `sliders-combos-<5.2|5.3>.json` and the vertex files into the export run

## Plan item 9.1, Daz check

- Run: `daz-run transfer --script tests\daz\sliders_g9.dsa --instance Sliders --job <job.json> --timeout 1800`, job `{"mode": "check", "combos": [<both combination files>]}`, then `cargo xtask accept daz-check sliders-g9 work/daz-runs/<check run>`
- Exit: 0 every combination within 0.001 cm (vertices, bones) and 0.001 (values), `limits-on` with Daz's limits on again and `limits-off` with both off among them; the 4 negative controls fail (one is Blender without its limits against Daz's `limits-on`)

## Plan item 9.2, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/roundtrip_sliders_g9.py -- --run work/daz-runs/<9.1 export run>`
- Exit: 0 combinations exported; writes `roundtrip-combos-<5.2|5.3>.json` and one package per combination into the export run

## Plan item 9.2, Daz check

- Run: `daz-run transfer --script tests\daz\sliders_g9.dsa --instance Sliders --job <job.json> --timeout 1800`, job `{"mode": "roundtrip", "combos": [<both roundtrip combination files>]}`, then `cargo xtask accept daz-check sliders-g9 work/daz-runs/<roundtrip run>`
- Exit: 0 every combination loaded with the loader within 0.001 cm, slider own values within 1e-6, negative controls fail; since plan item 17.2 each preset also loaded as a double click loads it (`ds-<file>-direct/`, nothing corrected) within the same tolerances, and a preset of what Blender shows (the exporter before 17.2, `native-shown-values`) passes through the loader but fails loaded directly

## Plan item 9.3a, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_arkit_g9.py -- --run work/daz-runs/<9.1 export run>`
- Exit: 0 ARKit combinations recorded and exported; writes `arkit-combos-<5.2|5.3>.json`, `arkit-roundtrip-<5.2|5.3>.json`, the vertex files and one package per send-back combination into the export run

## Plan item 9.3a, Daz check

- Run: `daz-run transfer --script tests\daz\sliders_g9.dsa --instance Sliders --job <job.json> --timeout 1800 --then-check arkit-g9`, job `{"mode": "check", "combos": [<both arkit-combos files>]}`, then the same with `{"mode": "roundtrip", "combos": [<both arkit-roundtrip files>]}`
- Exit: 0 every combination within 0.001 cm, signed names point as Genesis 9's formulas do, own values within 1e-6 after the send-back, negative controls fail.
  Since the 10.4 rig change (2026-12-07) `rigify-20-amp30-posed` fails by 0.62 cm: Blender's dual quaternion skinning picks hemispheres unlike Daz where two bones turn about 172 degrees apart; a known limitation, left failing (user decision 2026-12-07; history.md, 10.4, the item 9 rerun findings)

## Plan item 9.3b (Blender only, no Daz run)

- Run: `cargo xtask blender-run --version all tests/blender/check_facecap_g9.py -- --run work/daz-runs/<9.1 export run>`
- Exit: 0 head relative to the chest within 0.5 degrees of the recording for both file kinds, axes and signs right on the body mesh, head off leaves the bones alone, negative controls fail; writes `facecap-<5.2|5.3>.json` into the export run

## HD vertex order (plan item 8.3)

- Run: `daz-run transfer --script tests\daz\probe_hd2.dsa --instance Hd --timeout 900`, then `cargo xtask accept daz-check hd-order work/daz-runs/<run> [--negative]`
- Exit: 0 at every level the faces `crates/dbb-format/src/subd.rs` predicts are the ones Daz subdivided to (`--negative`: the other orientations do not match)

## The menu items (plan item 11.1)

- Run: `cargo xtask accept menu` (one isolated Daz, no content; the installed DLL must be `build\daz-plugin`'s, and a real `Scripts\Ropeway` must hold this repository's scripts or not be there)
- Exit: 0 File > Send To has both items, each finds its script, and the plugin takes packages once it finds the loader

## Scale and `inherits_scale` vs `pose.rs`

- Run: `daz-run transfer --script tests\daz\probe_scale.dsa --instance Scale`, then `cargo xtask accept daz-check scale work/daz-runs/<run>`
- Exit: 0 the model matches Daz, full inheritance does not

## Plan item 10.1, Daz side

- Run: `daz-run transfer --script tests\daz\anim_g9.dsa --instance Anim --timeout 2400`
- Exit: 0 `pkg-anim`, `pkg-static`, `pkg-partial`, `pkg-action` and `truth/` written, the exports kept every key

## Plan item 10.1, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_anim_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 every compared frame within 0.002 cm (vertices, bones; root plan item 140) and 0.001 (values), timing and keys right, negative controls fail; the import without animation shows the current frame; writes `anim-check-<version>.json`

## Plan item 10.2, Blender side

- Run: the 9.1 Daz export first (its `pkg-sliders` must hold the figure node), then `cargo xtask blender-run --version all tests/blender/anim_to_daz_g9.py -- --run work/daz-runs/<export run>`
- Exit: 0 five scenarios exported and every frame recorded; writes `anim-combos-<5.2|5.3>.json` and `anim-<5.2|5.3>/` (packages, mailbox with one waiting request) into the export run. Each Daz run below takes a request: run this again before repeating one

## Plan item 10.2, Daz check

- Run: `daz-run transfer --script tests\daz\anim_to_daz_g9.dsa --instance AnimToDaz --job <job.json> --timeout 3000`, job `{"combos": [<both anim-combos files>]}`;
  then the plugin leg (installed plugin) with job `{"plugin": true, "mailbox": "<export run>/anim-plugin-mailbox", "request": "<the 5.3 request file>", "scenario": "native", "combos": [<the 5.3 anim-combos file>]}` (instance AnimPlugin); then `cargo xtask accept daz-check anim-to-daz-g9 work/daz-runs/<AnimToDaz run> work/daz-runs/<AnimPlugin run>`
- Exit: 0 every frame within 0.001 cm and 1e-6 (own values), timeline, keys, locks and the blocked list right, the mailbox with and without the plugin, the native preset keyed as a double click keys it within the same tolerances (plan item 17.2), negative controls fail (among them the preset of what Blender shows keyed the same way); writes `anim-check.json`

## Plan item 10.3, Daz side

- Run: `daz-run transfer --script tests\daz\sim_g9.dsa --instance Sim --timeout 3600`
- Exit: 0 `pkg-sim`, `pkg-nosim`, `pkg-action` and `truth/` written, the exports kept every key, the time and the simulation

## Plan item 10.3, Blender side

- Run: `cargo xtask blender-run --version all tests/blender/check_sim_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 the shirt at every frame and the family at three within 0.001 cm, negative controls fail, the simulation did not blow up; writes `sim-check-<version>.json`

## Plan item 10.4 (Blender only, no Daz run)

- Run: `cargo xtask blender-run --version all tests/blender/check_rigify_anim_g9.py -- --run work/daz-runs/<10.1 anim run>`
- Exit: 0 at FK every frame within 0.001 cm (bones, the body's vertices at six frames), at IK the joints within 0.01 cm, keys and muted curves right, the limbs left at FK, negative controls fail; writes `rigify-anim-check-<version>.json`

## Undo after loading clothing

- Run: `cargo xtask accept make-job undo work/undo-job`, then `daz-run transfer --script tests\daz\undo_clothing.dsa --instance UndoCloth --job work\undo-job\job.json --timeout 900`, then `cargo xtask accept daz-check undo-clothing work/daz-runs/<run> [--baseline <run before a change>]`
- Exit: 0 no prop comes back, the pose and the hold's other changes undo, Load from Blender is one undo step, the fit unchanged (no Daz content in the package)

## Root plan item 131, several packages, a garment sent again

- Run: `cargo xtask accept make-job undo work/undo-job`, then `cargo xtask daz-run transfer --script tests\daz\waiting_packages.dsa --instance Waiting --job work\undo-job\job.json --timeout 600` (self-checking, 23 checks, under two minutes)
- Exit: 0 Load All loads what waits, each as an undo step and (item 143) on the figure of its name; a garment sent again takes the older one's place with its new mesh (item 147: measured by its height), what hung on that stays within 0.001 cm on the new one, one undo swaps them back, redo too; an automatic load prefers the label; when all is well the status bar says it and no window comes, a warning brings one (item 160). Blender's side: `test_library_names_synth.py`, `test_link_synth.py`

## Root plan item 132, what goes to Daz is what Blender shows

- Run: `cargo xtask blender-run --version all tests/blender/make_as_shown.py -- --out work/as-shown`, then `cargo xtask daz-run transfer --script tests\daz\as_shown.dsa --instance AsShown --job work\as-shown\job.json --timeout 300` (generated data; 11 checks per Blender version);
  a morph sent again with a wider range: `resend_morph.dsa` (plan item 39's section) with `"only": ["range"]` in the job. Generated data: `tests/blender/test_send_as_shown_synth.py`, `node tests/daz_transfer.js`
- Exit: 0 an L-shaped floor has its area from whichever corner it starts, a camera copied in Blender comes in as another and moves alone, the slider has the wider range and its value at every frame

## Root plan item 133, opacity in a picture's alpha, two files of one morph

- Run: `cargo xtask blender-run --version all tests/blender/make_leaf.py -- --out work/leaf`, then `cargo xtask daz-run transfer --script tests\daz\leaf.dsa --instance Leaf --job work\leaf\job.json --timeout 600` (generated data; Iray renders);
  `resend_morph.dsa` with `"only": ["elsewhere_first"]` and, in a run of its own, `["elsewhere_last"]`. Generated data: `tests/blender/test_props_synth.py`, `test_clothing_synth.py`
- Exit: 0 Daz cuts the leaf out where Blender does, place by place, and the colour picture itself does not (the negative control)

## Root plan item 138, hard edges

- Run: `cargo xtask daz-run transfer --script tests\daz\probe_surface_angles.dsa --instance Angles --timeout 900`, then `cargo xtask blender-run --version all tests/blender/test_hard_edges_synth.py -- --run work/daz-runs/<run>`
  (without `--run` only what it generates itself); a Genesis 9 without hard edges and its playback: `check_anim_g9.py` (plan item 10.1's section)
- Exit: 0 every corner shares its normal in Blender with the corners it shares it with in Daz, but for the hinge of 30 degrees at 30

## Plan item 75, a load that fails, Blender's warnings in Daz

- Run: `cargo xtask accept make-job failed-load work/failed-load`, then `cargo xtask daz-run transfer --script tests\daz\failed_load.dsa --instance FailedLoad --job work\failed-load\job.json --timeout 1200` (self-checking, 15 checks, about a minute; needs the G9 Base Shirt;
  `job.scripts`, a folder with the scripts of `f005d11`, is the negative control: 9 of them fail). Blender's side: `cargo xtask accept blender 5a` and `tests/blender/test_failed_import_synth.py`, `test_send_details_synth.py`

## Plan item 80, the options dialog, progress and Cancel, a package nobody took

- Run: `cargo xtask daz-run transfer --script tests\daz\send_dialog.dsa --instance SendDialog --timeout 1200` (self-checking, 28 checks since item 147, about two minutes; Genesis 9 read only;
  look at its `dialog-*.png`) and `cargo xtask daz-run ai --script tests\daz\send_dialog_shown.dsa --instance DialogShown --prompts --no-listen --timeout 300` (4 checks, the dialog on the screen, no Daz content); then `cargo xtask accept quick-dialog`, `accept link --quick` and `accept link-camera`. Blender's side: `tests/blender/test_fewer_clicks_synth.py`
- Exit: 0 the three choices export the same with and without the progress callback; cancelled before the files are written nothing is left, later the package is whole; the exporter against the one before a change: `same_scripts.dsa` (item 34)

## Plan item 83, Genesis 9

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape83 --job <job.json> --timeout 2400`, job `{"mode": "apply", "seed": 20261212, "count": 5, "baked": true}`, then `cargo xtask blender-run --version all tests/blender/resend_shape_g9.py -- --run work/daz-runs/<apply run>` (set `ROPEWAY_BLENDER_TIMEOUT=2400`); the dialog's end is `send_dialog.dsa` (item 80's section)
- Exit: 0 updated to five shapes and back, with every shape group and with none: rest bones within 0.001 cm, posed vertices within 0.02 cm of a whole import; a pose, slider group and shirt sent afterwards fit; Rigify at rest within 0.02 cm; writes `resend-check-<version>.json` into the run

## Plan item 84, dForce run before sending

- Run: `node tests/daz_simulate.js` and `cargo test -p ropeway --test daz_simulate` (the module against a stand-in: failures, a cancel, settings put back); `daz-run transfer --script tests\daz\simulate_g9.dsa --instance Simulate --timeout 3000` (Genesis 9 with the LVA Shirt;
  simulates about 20 times), then `cargo xtask blender-run --version all tests/blender/check_simulate_g9.py -- --run work/daz-runs/<run>`; generated data: `tests/blender/test_vertex_cache_synth.py`; the dialog's choice: `send_dialog.dsa` (item 80's section)
- Exit: 0 the drape in Blender within 0.001 cm of Daz's, still and frame by frame, not without the cache; a shirt that blows up is not sent; the scene, its time and dForce's settings as before; writes `simulate-check-<version>.json` into the run

## Plan item 99, dForce clothing as it is draped now, and the small changes

- Run: `daz-run transfer --script tests\daz\drape_g9.dsa --instance Drape --timeout 1200` (Genesis 9 and the LVA Shirt read only, two minutes), then `cargo xtask blender-run --version all tests/blender/check_drape_g9.py -- --run work/daz-runs/<run>` (the shirt within 0.02 cm);
  generated data: `tests/blender/test_clothing_synth.py` (pictures), `tests/blender/test_send_details_synth.py` (several shape keys, the folded Advanced, a second figure), `node tests/daz_transfer.js`
- Exit: 0

## Plan item 109, the simpler windows

- Run: Generated data: `tests/blender/test_send_details_synth.py` (the import dialog's first question, folders under Advanced but for one that cannot be used, the shape keys one-click Send to Daz leaves), `tests/test_language.py`, `node tests/daz_transfer.js`.
  Live: `daz-run transfer --script tests\daz\send_dialog.dsa --instance SendDialog` and `drape_g9.dsa` (the dForce list, a picture of each state: at most 950 px high, 1277 with the advanced part). After a changed sentence of Daz's side: `cargo xtask build` in `..\DAZ汉化` lists what has no Chinese
- Exit: 0; look at the pictures

## Plan item 111, two figures that look the same

- Run: Generated data: `tests/blender/test_pose_update_synth.py` (`twin_checks`), `test_resend_synth.py` (`labelled_one_updated`). Live: `daz-run transfer --script tests\daz\twins_g9.dsa --instance Twins --timeout 1200` (two Genesis 9, one minute), then `cargo xtask blender-run --version all tests/blender/check_twins_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 the pose of each figure lands on the one of its name, within 0.001 cm (the wrong one is 169 cm off); one renamed in Daz Studio since is refused by name, and goes to the selected figure

## Plan item 112, strand hair over a geograft

- Run: Generated data: `tests/blender/test_strands_synth.py` (`graft_checks`: bound with the grafts welded on, moved by a pose, after a shape update and on the graft itself)
- Exit: 0 the roots stay on the skin within 0.001 cm

## Plan item 114, a figure for Unity or Unreal

- Run: Generated data: `cargo test -p dbb-format --lib engine`, `tests/blender/test_engine_synth.py`.
  Real figures (packages of earlier runs, `+` adds an update such as a top-up with the sliders): `cargo xtask blender-run --version all tests/blender/check_engine.py -- --packages "work/daz-runs/<Looks run>/pkg-first;work/daz-runs/<GenSend run>/g8f-worn+work/daz-runs/<GenSend run>/g8f-topup" [--out <folder>]` (a minute each version)
- Exit: 0 the files read as `spec/ENGINE.md` says, by code of the tests' own, equal the figure: at rest, each shape, 20 random poses with the correctives the JSON file gives (0.002 cm, values 1e-4), each frame of an animation; names, parents, scale, axes; the scene as it was, after a failed export too. Negative controls: without the correctives over 1 cm off. No engine was tried

## Plan item 106, a Rigify rig on Genesis 8, 8.1 and 3

- Run: Generated data: `cargo test -p dbb-format --lib rotation`, `tests/blender/test_rigify_older_synth.py`.
  Real figures, on the run of root item 105 (mode `send`): `cargo xtask blender-run --version all tests/blender/check_rigify_older.py -- --run work/daz-runs/<GenSend run>` (three minutes), then `daz-run transfer --script tests\daz\generations.dsa --instance RigBack --job <job.json> --timeout 1500`,
  job `{"mode": "back", "combos": ["<run>/rigify-5.2/combos.json", "<run>/rigify-5.3/combos.json"]}` (five minutes)
- Exit: 0 per figure: 35 random poses at FK every vertex within 0.01 cm, at IK each bone turned as its Rigify bone and the joints where the twists put them, knees and elbows bent the right way, baked back within 0.02 degrees; in Daz a pose made at IK and the baked keys within 0.02 cm; negative controls fail

## Plan item 115, pictures for Unity or Unreal

- Run: Generated data: `cargo test -p dbb-format --lib engine`, `tests/blender/test_engine_textures_synth.py` (single pixels against values worked out by hand).
  Real figures: `daz-run transfer --script tests\daz\skin_g9.dsa --instance Skin --timeout 1200` (Genesis 9 in clothes, a minute), then `cargo xtask blender-run --version all tests/blender/check_engine_textures.py -- --packages "work/daz-runs/<run>/pkg-skin;work/daz-runs/<GenSend run>/g8f-worn" --out <folder>` (three minutes each version)
- Exit: 0 rendered with the pictures, the figure differs from its materials without what no picture holds (scattering, the strength of the gloss) by less than 0.9/255 on average, from its materials as they are by less than 16/255;
  painting takes 20 to 30 seconds and Blender 3 GB (2048, 11 to 14 materials). Negative controls: without the normal pictures, and with their green the wrong way round, at least 1.25 times as far off. No engine was tried

## Plan item 113, colors as in Daz Studio

- Run: Generated data: `cargo test -p dbb-format --lib lights` (`tone_mapping_*`, values worked out by hand), `tests/blender/test_colors_synth.py`.
  Live, no Daz content, two minutes: `cargo xtask accept make-job light work/tone-job --tones`, `daz-run transfer --script tests\daz\light_compare.dsa --instance Tones --job work\tone-job\job.json --timeout 900` (25 swatches of known radiance on the dome under five settings of the tone mapper),
  then `cargo xtask blender-run --version all tests/blender/tone_compare.py -- --run work/daz-runs/<run>`
- Exit: 0 Iray within 2/255 of the formula; greys sent to Blender within 3/255 of Iray's (at Daz's defaults, where no curve is laid, 6.5/255 under 0.05), colors within 10/255 on average (strong ones differ where Crush Blacks is on); with AgX the greys are off by more than 15/255

## Plan item 116, what is animated and stays behind

- Run: `node tests/daz_transfer.js` ("what is animated and goes only as it is now is named"), then `daz-run transfer --script tests\daz\still_warnings.dsa --instance Still --timeout 600` (self-checking, under a minute, no Daz content but the Iray Uber preset)
- Exit: 0 five checks: a line for the light and one for the material with two keys each, the turn of what holds the light named too, none for a still scene, for one frame or for keys of one value

## Plan item 100, materials of a figure in the scene

- Run: `daz-run transfer --script tests\daz\looks_g9.dsa --instance Looks --timeout 1200` (Genesis 9 and its base clothing read only, two minutes;
  look at its `dialog-*.png`), then `cargo xtask blender-run --version all tests/blender/check_looks_g9.py -- --run work/daz-runs/<run>` (set `ROPEWAY_BLENDER_TIMEOUT=2400`; 5.2 first, its file is updated in 5.3);
  generated data: `tests/blender/test_looks_synth.py`, `tests/blender/test_failed_import_synth.py`; the dialog's choice: `send_dialog.dsa` (item 80's section)
- Exit: 0 every check true: rendered as a whole import of the same package is, the material edited in Blender left alone and named; writes pictures and `looks-check-<version>.json` into the run

## Plan item 101, props made in Blender

- Run: `cargo xtask blender-run --version all tests/blender/make_props.py -- --out work/props`, then `daz-run transfer --script tests\daz\props.dsa --instance Props --job work\props\job.json --timeout 600` (no Daz content; under a minute);
  generated data: `tests/blender/test_props_synth.py`, `cargo test -p dbb-format --test dson props`, `node tests/daz_transfer.js` ("props, one of the same name in the scene")
- Exit: 0 `ok` for both Blender versions: five props, three deep, three materials, mirrored and skewed, a packed picture; vertices and origins within 0.00002 cm (limit 0.001), UVs within 5e-7, material values and pictures equal; one undo step takes them all, a second load takes their place (item 149), the saved scene and the files in the content folder open the same; a prop moved by 0.002 cm is found

## Plan item 88, dForce only for what is sent

- Run: `daz-run transfer --script tests\daz\simulate_two_g9.dsa --instance SimTwo --timeout 3000` (self-checking; two Genesis 9 with the LVA Shirt, the second also with G9 Base dForce Pixie Hair; the first alone is sent, five times)
- Exit: 0 every check in `result.json` true: the second figure's shirt and hair stay as they were simulated, every Freeze Simulation and dForce's settings are back, also after a refused export; a frozen shirt goes with its drape; the last simulation, of the whole scene, does move the second shirt

## Plan item 88, the transfer's Daz scripts without Daz

- Run: `node tests/daz_simulate.js`, `node tests/daz_transfer.js` and `cargo test -p ropeway --test daz_simulate`; negative control: both take a folder with other versions of the scripts, such as those of `839a687`
- Exit: 0 with 14 and 16 cases `ok`; against `839a687` all of `daz_transfer.js` fail and `daz_simulate.js` stops at its first failing case

## DForce's settings from a script (plan item 84)

- Run: `daz-run transfer --script tests\daz\probe_sim_settings.dsa --instance SimSettings --job <json {"mode": ...}>`, one mode a run (the script's header lists them; `owner` and `quiet` lose the settings on purpose)
- Exit: findings in `platform-facts.md` "Daz: dForce simulation"

## Plan item 85, clothing kept out of the body

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_collide_synth.py`; Genesis 9 with the G9 Base Shirt and Shorts: `daz-run transfer --script tests\daz\smooth_g9.dsa --instance Smooth85 --timeout 1800`, then `cargo xtask blender-run --version all tests/blender/check_smooth_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 in pose 3 at most 5 vertices of a garment inside the body (49 and 61 without the modifier), at rest nothing moved by more than 0.2 cm, no farther from Daz's smoothed shape than 0.005 cm more than without, as imported 60 frames at most 25 % slower;
  writes `smooth-check-<version>.json` into the run. With the drawing: `--play <file>` in a Blender with a window, throwaway folders (`BLENDER_USER_RESOURCES`, `TEMP`, the three mailboxes) and `ROPEWAY_EXTENSION` = `build\ropeway`

## Undo after loading an animated package

- Run: `tests/blender/anim_to_daz_g9.py` first (its packages), then `daz-run transfer --script tests\daz\undo_timeline.dsa --instance UndoTimeline --job <job.json> --then-check undo-timeline --timeout 900`,
  job `{"manifest": "<export run>/anim-5.3/native/manifest.json", "oldScripts": "<folder with dbb_import.js and dbb_export.js from before a change>"}` (`oldScripts` optional: the negative control)
- Exit: 0 undo gives the frame rate, both ranges and the time back, redo loads them again, Load from Blender is one undo step, the old loader fails

## UV set probe (plan item 17.1)

- Run: `daz-run transfer --script tests\daz\probe_uvsets.dsa --instance UvSets --timeout 900`, then `cargo xtask accept daz-check uvsets work/daz-runs/<run>`
- Exit: 0 Daz's UV set API gives the library's DSON UV sets (findings in `platform-facts.md` "UV sets")

## Plan item 17.1, Daz side

- Run: `daz-run transfer --script tests\daz\export_uvsets.dsa --instance UvExport --timeout 1200 --then-check export-uvsets`
- Exit: 0 G3F Genevieve 7's sets match the library's DSON corner by corner (also with the nails on Base Female), its default set does not (negative control), every material of G9 with Laura's materials reads a set its mesh carries

## Plan item 90, props held in a hand

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_held_synth.py`; Genesis 9 with two boxes the script writes: `daz-run transfer --script tests\daz\held_g9.dsa --instance Held --timeout 1800`, then `cargo xtask blender-run --version all tests/blender/check_held_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 the boxes within 0.001 cm of Daz in two poses, after a pose update and on the frames of an animation, with and without a Rigify rig; the figure within 0.005 cm; two negative controls inside; writes `held-check-<version>.json` into the run

## Plan item 90, a Rigify rig on a posed figure

- Run: `daz-run transfer --script tests\daz\shape_g9.dsa --instance Shape90 --job <job.json> --timeout 2400`, job as for item 83 (its run will do), then `cargo xtask blender-run --version all tests/blender/rigify_posed_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 no vertex moves more than 0.001 cm on five random shapes in random poses sent with the shape baked in, 0.02 cm with every shape group adjustable (single precision of the sliders' helper constraints); without the matching over 1 cm

## Plan item 95, what is held, in any order

- Run: item 90's two sections (`test_held_synth.py`; `held_g9.dsa` with `check_held_g9.py`, which now has a second Genesis 9 in the hand with a box in its own, selected before and after the first), and `node tests/daz_transfer.js` ("what is held ...", "what hangs from a bone of strands hair ...")
- Exit: 0 both figures within 0.005 cm, the boxes within 0.001 cm, whole and after a pose update of both, in either order; without the Daz pose what is held goes with the bones to rest

## Plan item 96, a sculpt from Blender stays usable

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_sculpts_synth.py` and `node tests/daz_transfer.js` ("a sculpt Blender sent ..."); Genesis 9 in its base shirt: `daz-run transfer --script tests\daz\sculpt_g9.dsa --instance Sculpt --job <{"mode": "send"}> --timeout 400`;
  `cargo xtask blender-run --version all tests/blender/check_sculpt_g9.py -- --run work/daz-runs/<send run>`; `daz-run transfer --script tests\daz\sculpt_g9.dsa --instance SculptBack --job <{"mode": "back", "combos": [<send run>/back-5.2/combo.json, .../back-5.3/combo.json]}> --timeout 540`;
  then `check_sculpt_g9.py` again with `--run <send run> --back <back run>`
- Exit: 0 three sculpts (two with Chinese names, one from the Basis) within 0.0001 cm in Daz; back in Blender pose, sliders, the shirt alone and the new shape within 0.0002 cm with the value changed in Daz, also after a second load and a saved scene; another body is refused

## Plan item 97, what Daz Studio hides stays hidden

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_hidden_synth.py` and `node tests/daz_transfer.js` ("what Daz Studio hides is said ..."); Genesis 9 in its base shirt: `daz-run transfer --script tests\daz\hidden_g9.dsa --instance Hidden --timeout 500`; then `cargo xtask blender-run --version all tests/blender/check_hidden_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 six boxes and six spots hidden in six ways as Daz Studio's own three switches say; 543 faces of `r_forearm` gone everywhere, 774 of `l_hand` in renders only, 792 of the shirt hidden as in the Geometry Editor; a pose update leaves it; the shirt of a hidden figure shown and within 0.0001 cm

## Plan item 98, groups and instances

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_groups_synth.py` (`-- --many 1` also times 10,000 items) and `node tests/daz_transfer.js` ("a group goes with what is in it ...");
  live: `daz-run transfer --script tests\daz\groups_g9.dsa --instance Groups --timeout 600`; then `cargo xtask blender-run --version all tests/blender/check_groups_g9.py -- --run work/daz-runs/<run>`
- Exit: 0 nested, turned and unequally scaled groups, a figure that holds a box in a group, instances of a prop, a prop with a child, groups, the figure and an instance, with centres of their own, and a group of 100: every vertex within 0.0004 cm of where Daz Studio's own matrices put it;
  Iray's picture and Cycles' through the same camera cover the same 21,000 pixels but for those next to an edge (0 others; 65 when one box is moved by 7 cm)

## Plan item 105, Genesis 8, 8.1 and 3

- Run: `daz-run transfer --script tests\daz\generations.dsa --instance GenSend --job <{"mode": "send"}> --timeout 1500`; `cargo xtask blender-run --version all tests/blender/check_generations.py -- --run work/daz-runs/<send run>` (`--only g8f,g3m` for some of the figures: the others' results stay);
  `daz-run transfer --script tests\daz\generations.dsa --instance GenBack --job <{"mode": "back", "combos": [<send run>/back-5.2/combos.json, <send run>/back-5.3/combos.json]}> --timeout 1500`; last the Blender command with `--back work/daz-runs/<back run>`. About 3, 5, 4 and 1 minutes; reads the base figures and their Basic Wear
- Exit: 0 all four: every vertex within 0.01 cm in Blender (the tongue 0.2 cm) and 0.02 cm back in Daz, the garment made in Blender fitted within 0.1 cm (Genesis 3 0.6 cm: its navel morph) and less than 2 % of it inside the body

## Plan item 107, ARKit names on Genesis 8.1, 8 and 3

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_arkit_synth.py tests/blender/test_facecap_synth.py`; the real figures, on item 105's send run: `cargo xtask blender-run --version all tests/blender/check_arkit_generations.py -- --run work/daz-runs/<send run>`;
  `daz-run transfer --script tests\daz\generations.dsa --instance GenFaces --job <{"mode": "faces", "combos": [<send run>/faces-5.3.json]}> --timeout 1500` (both versions write the same file);
  the Blender command with `--back work/daz-runs/<faces run>`, last with `--pictures work/daz-runs/<looks run>/pkg-first` (item 100's Genesis 9). About 2, 2, 0.2 and 2 minutes
- Exit: 0 all: every control of the tables there on both sexes, each name's shape the way Genesis 8.1's goes (direction above 0.6), eyes and head turned as recorded; every vertex within 0.01 cm of Daz (measured 2026-12-25: 0.0003 cm, Genesis 8 0.0027); `faces-<version>.png` in the send run shows the four generations side by side

## Plan item 105, a motion with a pose slider on

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_retarget_synth.py` (`*_slider_on`)
- Exit: 0 within 0.01 degrees; before the fix fingers were up to 180 degrees off

## Root plan item 142, Daz's own expressions stay there

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_send_details_synth.py`; Genesis 9 with every pose control group kept adjustable: `daz-run transfer --script tests\daz\sliders_g9.dsa --instance Sliders --job <{"mode": "export"}> --timeout 1800` (under a minute),
  then `cargo xtask blender-run --version all tests/blender/check_daz_names_g9.py -- --run work/daz-runs/<export run>`
- Exit: 0 of 340 morphs from Daz none goes, 13 of them with characters our files cannot have; one of these at 1 and a new key beside it: just the new key goes; by our file name alone those 13 would have gone (negative control)

## Plan item 145, the engine export and bad files

- Run: generated data: `cargo test -p dbb-format`, `tests/test_names.py`, `cargo xtask blender-run --version all` with
  `tests/blender/test_engine_edges_synth.py`, `test_long_names_synth.py` and `test_groups_synth.py`
- Exit: 0 a corrective at half weight moves half as far; four clashing material names stay four; files 20,000 levels deep
  are an error; long shape names move as short ones do. No engine was tried

## Job files

- Plan item 4's `work/to-daz/job.json`: `{"packages": [<52 manifest>, <53 manifest>], "sourceMorphs": [[name, value],
  ...], "wrongManifest": <a daz_to_blender manifest>}`. `sourceMorphs` are the morph values of the figure the Export
  run sent to Blender (its `result.json` `info.morphValues`, non-zero ones): see `platform-facts.md` "Daz: loading what Blender wrote".
  After a format version change, export again and point `wrongManifest` at the new run: an older 0.x package is
  refused for its version, not for its direction.

- Plan item 8.1's `work/to-daz-graft/job.json`: `{"packages": [<52 expected.json>, <53 expected.json>]}`.

## Plan item 122, the same picture with one tick

- Run: generated data: `node tests/daz_transfer.js` ("one tick for the same picture in Blender", "nothing selected ...", "the view the user sees goes as a camera of its own ...", "the tick reaches Blender ..."), `cargo xtask blender-run --version all tests/blender/test_same_picture_synth.py`;
  live, no Daz content but the Iray Uber preset, a minute and a half: `daz-run transfer --script tests\daz\same_picture.dsa --instance SamePicture --timeout 300`, then `cargo xtask blender-run --version all tests/blender/same_picture.py -- --run work/daz-runs/<run>`; the dialog: `send_dialog.dsa` (item 80's section)
- Exit: 0 Blender's pictures of its new file, after the import and the click on Render with Cycles, against Iray's of what the viewport showed: 1.3 and 1.9 steps of 255 apart on average in blocks of 20 pixels (limits 4, and 12 for 99 of 100 blocks); with the new file's own cube and light back many times that; a second send leaves every camera and light once
- The Blender test shades the boxes flat: an import smooths every mesh over all its edges, Daz Studio only up to its materials' Angle (89.9 when nobody changed it), and the boxes' edges differed by up to 75 steps. Under about 40 of 255 Blender is 4 to 5 steps darker, since Daz Studio's defaults lay no curve (gamma 2.2 against sRGB, `test_colors_synth.py`)

## Plan item 123, Blender's sidebar and messages

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_sidebar_synth.py` (what the panels draw, warnings apart from notes, the import dialog's start, what Send to Daz refuses; the stand-in for a panel's layout is `tests/blender/_layout.py`), `tests/test_language.py`, `node tests/daz_transfer.js`
  ("a note leaves Send to Blender quiet, a warning does not"); in an isolated Daz Studio `send_dialog.dsa` (item 80's section).
- By eye, after a change of a panel: a Blender with a window, a throwaway profile and mailbox, the interface in Chinese, `bpy.ops.screen.screenshot_area` of the 3D view with the sidebar on the Ropeway tab. 5.2 wraps text with our `language.wrap`, 5.3 with its own multi-line label, so look at both.

## Plan item 125, the same figure sent again

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_figure_again_synth.py` (the two buttons, when there are none, clothing at the rest pose), `node tests/daz_transfer.js` ("last sent");
  live, Genesis 9 read only, two minutes: `daz-run transfer --script tests\daz\last_sent.dsa --instance LastSent --timeout 1200`; the dialog: `send_dialog.dsa` (item 80's section)
- Exit: 0 all (15 checks live): a figure sent with one group of pose controls left out is recognized by Blender's marks (`update_of`) only when the later packages leave it out too, which they do from the note, also after the scene was saved and opened again; a copy has no note

## Plan item 147, fewer steps in the sidebar and the dialogs

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_send_again_synth.py tests/blender/test_send_details_synth.py`, `node tests/daz_transfer.js` ("it says when an animation stays here", "a one-click send says that only this frame went", "what did not reach Blender: one way to take it in by hand");
  live, a garment on a real Genesis 9 sent twice, 1.1 times as wide the second time: `cargo xtask blender-run --version all tests/blender/send_twice_g9.py -- --src <a send_dialog.dsa run>/a/whole --out work/sent-twice`,
  then `cargo xtask daz-run transfer --script tests\daz\sent_twice.dsa --instance SentTwice --job work\sent-twice\job.json --timeout 600` (6 checks, under a minute); the dialog and `still`: `send_dialog.dsa` (item 80's section)
- Exit: 0 the dialog opens once, the second click sends without it, and Daz Studio shows the new width in place of the older garment

## Plan item 149, a prop sent again takes the older one's place

- Run: `cargo xtask blender-run --version all tests/blender/make_props.py -- --out work/props`, then `cargo xtask daz-run transfer --script tests\daz\props_again.dsa --instance PropsAgain --job work\props\job.json --timeout 600` (a minute and a half; Genesis 9 read only, for its hand) and `props.dsa` (item 101's section);
  generated data: `test_props_synth.py`, `node tests/daz_transfer.js` ("a prop sent again takes the older one's place"), `cargo test -p dbb-format --test schema_rules rule_38`
- Exit: 0 ten cases for the packages of both Blenders, each sent twice: untouched, moved (keyed and locked), moved and sent a third time, in a hand, only hung on a hand, things hung on it, copied, renamed, saved and opened between; places within 0.001 cm, one undo brings the older ones back, redo the new ones; without the notes all five come a second time (negative control)

## Plan item 153, four cases users of other bridges reported

- Run (Genesis 9 and 8.1, 8, 3 Female with their clothes, read only): `cargo xtask daz-run transfer --script tests\daz\reported.dsa --instance Reported --job <{"mode": "send"}> --timeout 1800` (seven minutes, 820 MB), then for each case of `scale`, `hands`, `moved`, `uv`
  `cargo xtask blender-run --version all tests/blender/check_reported.py -- --run work/daz-runs/<run> --case <case>` (4 to 7 minutes each, two at once), then `daz-run` again, `--instance ReportedBack`, job `{"mode": "back", "combos": ["<run>/reported-5.3/scale.json", ...]}` (`scale`, `hands` and `moved` of both versions), last `check_reported.py ... --case shoes --back work/daz-runs/<back run>`
- Exit: 0 in Blender and back in Daz Studio every vertex as in the other program (limits on top of the script), Daz's Scale as it was, a figure made 120 % in Blender 120 % in Daz; the negative controls red. The numbers: `accuracy.md`
- Generated data: `test_hd_synth.py` (an update says that the HD detail stays), `test_send_as_shown_synth.py` (one size is Daz's Scale)
- Since item 162 the fingers keep Daz's limits after "Add Rigify", so `hands` checks every dial then too, and since item 161 Genesis 9's elbow at IK. The shapes were not rendered: corner by corner numbers are stricter

## Root plan items 161 and 162, elbows and fingers bend about Daz's axes, fingers stop at Daz's limits

- Run: generated data: `cargo xtask blender-run --version all tests/blender/test_rigify_axes_synth.py`. Real figures: `reported.dsa` with `{"mode": "send"}` as in the section above, then `cargo xtask blender-run --version all tests/blender/check_reported.py -- --run work/daz-runs/<run> --case axes` (4 to 7 minutes)
- Exit: 0 33 checks for each Blender: elbows at IK as at FK from 135 degrees bent to 10 the other way, with and without the pole, a bent wrist; every finger control turns about Daz's axis and scaling it curls the finger into the hand; the skin follows the control within the limits and stays at them beyond.
  Limits: 0.03 cm, with the pole of Genesis 8.1, 8 and 3 0.1 at 90 degrees and 0.25 at 135 (their numbers from before the item, inherent: `platform-facts.md`). The numbers: `accuracy.md`
- A rig of version 2 keeps its axes when its figure is sent again (`test_rigify_axes_synth.py`, with the negative control)
