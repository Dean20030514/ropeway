# The AI tools' acceptance commands

Plan items here are mcp's (the AI tools' plan from before the two projects were one) unless a section says root or the number is 55 or more (those are the shared plan's). The safety and isolation rules in the root `AGENTS.md` apply to every run. All are heavy: one at a time, never in subagents.
Exit code 0 = pass; each driver writes its record under `work/`. One section per check: search for `Plan item 5a` and read that section. No line is longer than 500 characters: Claude Code's Grep does not show longer ones.

`cargo xtask accept blender|daz ...` builds `ropeway.exe` first (root plan item 152: an old one once failed item 2 for a
message changed since), unless `ROPEWAY_EXE` names another one.

While `cargo xtask accept` runs, leave the sources of xtask and of the crates it is built from alone: the drivers run
`cargo xtask` for the extension, `synth` and `validate`, which then tries to rebuild the `xtask.exe` that is running the acceptance and fails
with "access denied" (measured 2026-12-17: a source edited during item 4b's window phase broke its background Blender's
setup).
The Blender side is the extension `ropeway`, assembled into throwaway profiles. The Daz drivers take the transfer's Daz
scripts from `daz\scripts`; the tools refuse scripts of another version than the plugin's, so the installed DLL has to be
of the repository's version.

The Daz checks that start one Blender (items 12, 25, 33, 34) end with "Blenders this run did not start are still
running, untouched": a Blender of another session that runs when the check starts and ends on its own during it
(another session's background tests, measured 2026-12-17) fails it. Start them when no other Blender runs.

## Which acceptance to run after a change to a tool

The number is an `accept daz` or `accept blender` item; "daz 12" in the Blender column is a Daz run that starts Blender.
The first is the one to run, the others look at part of it. Tests without either program (`cargo xtask check`) come first.
`xtask/src/accept/mod.rs` tests that every tool is here and every item exists.

| Tool | Daz Studio | Blender |
|---|---|---|
| `list_instances` | 2 | 3 |
| `use_instance` | 19 | 3 |
| `get_app_info` | 2 | 3 |
| `get_scene_summary` | 2 | 3 |
| `get_node_details` | 2, 4a | |
| `get_object_details` | | 3, 102 |
| `find_properties` | 22 | |
| `capture_viewport` | 2 | 3 |
| `run_daz_script` | 2 | |
| `run_blender_python` | | 3, 29 |
| `search_content` | 4a | |
| `load_content` | 4a | |
| `create_node` | 4a | |
| `create_object` | | 4b |
| `set_properties` | 4a, 22 | 4b, 102 |
| `set_keyframes` | 13, 22 | 13, 102 |
| `set_surface` | 22 | |
| `set_material` | | 4b |
| `edit_shader` | | 22 |
| `set_modifiers` | | 22 |
| `rename_items` | | 4b |
| `set_parent` | 104 | |
| `save_pose` | 104 | |
| `frame_camera` | 4a | 4b |
| `render_image` | 4a, 29d | 4b, 11, 46 |
| `wait_for_job` | 29d | 11, 46 |
| `check_scene` | | 4b |
| `set_environment` | 9b, 5a | |
| `set_world` | | 9a |
| `export_file` | 9b | 9a |
| `save_scene` | 9b | |
| `save_file` | | 9a |
| `delete_nodes` | 9b | |
| `delete_objects` | | 9a |
| `export_to_blender` | 5a, 5c, 33 | |
| `load_from_blender` | 5b, 5d, 34, 51 | |
| `import_daz_package` | | 5a, 5c, 102 |
| `export_to_daz` | | 5b, 5d |
| `apply_motion` | | 51 |
| `send_to_blender` | 12, 19, 25 | |
| `send_to_daz` | | daz 12, daz 33, daz 34 |

## Plan item 2 acceptance (heavy, five Daz runs)

- Run: `cargo xtask accept daz 2 [--only tools,raw,off,modal,cursor] [--repo-scripts]` (refuses unless the installed `dsp_Ropeway.dll` is this build: installing it needs approval each time; runs `daz-run --then-check 2`, so the check is `cargo xtask accept daz-check 2 <run folder>` inside the run; record `work\daz-runs\item2-<time>.json`)

## Plan item 3 acceptance (heavy: Blenders with windows on the user's screen)

- Run: `cargo xtask accept blender 3 [--only window,background] [--versions 5.2,5.3]` (starts its own Blenders with throwaway profiles and temp folders, each in a job object; background mode on each version too, as 5.2 draws the viewport with OpenGL and 5.3 with Vulkan; record in `work\blender-runs\`)

## Plan item 4a acceptance (heavy, one Daz run with Genesis 9 and Iray)

- Run: `cargo xtask accept daz 4a [--repo-scripts]` (same install check; runs `accept daz-check 4a` inside daz-run; Daz's prompts are on, its own welcome wizard is left unanswered and the instance killed after 90 s; reads the user's content library, renders into the run folder)

## Plan item 4b acceptance (heavy, same Blenders; Cycles renders of about 10 s)

- Run: `cargo xtask accept blender 4b [--only window,background] [--versions 5.2,5.3]` (same isolation; checks undo, the scene through `bpy`, the heartbeat and that the user's profile and `quit.blend` are untouched)

## Plan item 5a acceptance, Daz side (heavy, three Daz runs, one with Genesis 9)

- Run: `cargo xtask accept daz 5a [--only main,missing,cameras]` (same install check; runs `accept daz-check 5a` inside daz-run; the main and cameras runs give Daz the transfer's scripts through `daz-run --transfer-scripts`, main leaves the package in `<run>\pkg-mcp`;
  cameras also exports a point light and `all_lights`, whose package must carry the environment and the tone mapping set_environment made)

## Plan item 5a acceptance, Blender side (heavy, same Blenders)

- Run: `cargo xtask accept blender 5a [--package <folder>] [--versions 5.2,5.3]` (after the Daz side: imports the newest `pkg-mcp`; the package's format version must be the one the extension reads)

## Plan item 5b acceptance, Blender side (heavy, same Blenders)

- Run: `cargo xtask accept blender 5b [--package <folder>] [--versions 5.2,5.3]` (starts from a copy of the newest 5a `pkg-mcp`; each Blender writes into its own temporary content directory in the run folder; leaves `handoff.json` for the Daz side, plan item 31's clothing options among it: smoothing off and the item's own face group). Do not edit files under `spec\` or `crates\` while it runs: each Blender builds the extension with `cargo xtask`, which cannot replace its own running program
- Root plan item 148, a call that names nothing: the step "nothing named" of that run, on Genesis 9 from Sculpt Mode; on generated data `cargo xtask blender-run --version all tests/blender/test_ai_send_changes_synth.py`

## Plan item 5b acceptance, Daz side (heavy, two Daz runs, one with Genesis 9)

- Run: `cargo xtask accept daz 5b [--only main,missing] [--handoff <file>]` (after the Blender side; same install check; runs `accept daz-check 5b` inside daz-run; Daz saves the clothing into the handoff's content directory, never a mapped one)

## Plan item 5c acceptance (animation; heavy: one Daz run, then Blender 5.2 and 5.3)

- Run: `cargo xtask accept daz 5c`, then `cargo xtask accept blender 5c [--package <pkg-anim folder>] [--versions 5.2,5.3]` (same install check; the Daz run leaves `<run>\pkg-anim` and `pkg-still`, the newest of which the Blender side imports)

## Plan item 5d acceptance (animation back to Daz; heavy: Blender 5.2 and 5.3, then one Daz run)

- Run: `cargo xtask accept blender 5d [--package <pkg-anim folder>] [--versions 5.2,5.3]`, then `cargo xtask accept daz 5d [--handoff <file>]` (after 5c: Blender imports a copy of the newest `pkg-anim` and leaves `handoff.json`; same install check)

## Plan item 6 acceptance, with item 26's status check

- About: one with Ferry's release acceptance since root plan item 72; heavy: Blender 5.2 and 5.3 in the background, three Daz runs
- Run: `cargo xtask accept install [--zip <release zip>] [--only fresh,window] [--no-daz] [--keep]` (after `cargo xtask build-release`; it refuses while any Blender or Daz Studio runs, so ask the sibling sessions to hold their test runs; everything in `work\install-runs\`, compared against the real configs before and after; the Daz part needs the release's DLL installed)

## Codex: one server process shared through connection leases, a long call as a task

- About: rules S19 and S22, plan items 21, 30 and 82; uses Codex quota; Codex 0.180.0 or later
- Run: `cargo xtask codex-lease-check` (one `codex exec` with a temporary `-c` registration behind a logging proxy, the real `daz` and `blender` registrations turned off for that run, two fake Daz Studios on a temporary mailbox, whose render takes 75 s: 9 checks, about two minutes; record `work\codex-lease-<time>\`)

## Plan item 9a acceptance (heavy, same Blenders)

- Run: `cargo xtask accept blender 9a [--only window,background] [--versions 5.2,5.3]` (item 4b's scene; the four tools of 9a, every guard of the confirmation (S16), the forms and one consent (S24), undo, and that the user's profile and `quit.blend` are untouched; every file it writes is in the run folder)

## set_environment's Tonemapper Options node against Daz Studio's own

- About: heavy: one Daz run, an empty scene and a 5 s Iray render
- Run: `cargo xtask daz-run ai --script tests\daz\probe_tonemapper.dsa --instance Tone --no-listen` (`result.json` in the run folder: the values of `new DzTonemapperNode()` and of the node the first render made; same values expected, as measured 2026-12-09. Daz's "New Tonemapper Options Node" action is not measured: its name dialog made a `-noPrompt` Daz exit)

## Plan item 9b acceptance (heavy, one Daz run with Genesis 9)

- Run: `cargo xtask accept daz 9b [--repo-scripts]` (same install check; runs `accept daz-check 9b` inside daz-run; Daz's prompts on; the four tools of 9b, every guard of the confirmation (S16), the forms and one consent (S24);
  set_environment's two nodes, Environment and Tonemapper Options, and one undo removing both; HDRI, exports and saved scenes in the run folder, the exported models deleted afterwards; daz-run puts back the real profile's `RecentFiles.txt`, which saving changes)

## Plan item 11 acceptance

- About: long calls with the server's real 50 s; heavy: Cycles renders of 90 s. An Iray render past them is in item 29d's
- Run: `cargo xtask accept blender 11 [--versions 5.2,5.3] [--seconds 90]`

## Plan item 12 acceptance

- About: send_to_blender / send_to_daz; heavy: one Daz run with Blender 5.3 started from its check
- Run: `cargo xtask accept daz 12 [--blender 5.2|5.3] [--repo-scripts]` (same install check; runs `accept daz-check 12` inside daz-run, which starts Blender with a throwaway profile and temp folders; record `work\daz-runs\item12-<time>.json`, Blender's files in `<run>\blender\`)

## Plan item 25 acceptance

- About: pose and slider updates through send_to_blender; heavy: one Daz run with Blender started from its check, 5.3 and then 5.2
- Run: `cargo xtask accept daz 25 [--blender 5.2|5.3] [--repo-scripts]` (same install check and driver as item 12)

## Plan item 33 acceptance

- About: shape groups to Blender, the shape back to Daz and a pose update after it; heavy: one Daz run with Blender started from its check, 5.3 and then 5.2
- Run: `cargo xtask accept daz 33 [--blender 5.2|5.3] [--repo-scripts]` (same install check and driver as item 12; content directories and packages in the run folder)

## Plan item 34 acceptance

- About: Blender's cameras to Daz: with a figure, landscape, and alone, portrait; a failed load puts the viewport camera and render settings back; heavy: one Daz run with Blender started from its check, 5.3 and then 5.2
- Run: `cargo xtask accept daz 34 [--blender 5.2|5.3] [--repo-scripts]` (same install check and driver as item 12; packages and a content directory in the run folder)

## Plan item 13 acceptance (set_keyframes; heavy: Blender 5.2 and 5.3, then one Daz run with Genesis 9)

- Run: `cargo xtask accept blender 13 [--only window,background] [--versions 5.2,5.3]`, `cargo xtask accept daz 13` (same install check)

## Plan item 19 acceptance

- About: clothing sent without its figure attaches in Blender, dForce vertex caches; since plan item 84 the tool's `simulate` runs dForce first, for a still pose and for the animation; heavy: one Daz run with Genesis 9 and dForce simulations of 1-3 min, Blender 5.2 and 5.3 open at once from its check
- Run: `cargo xtask accept daz 19 [--versions 5.2,5.3]` (runs the repository's tool script with `daz-run --repo-scripts`, so any installed DLL; the Daz scripts and the extension are the repository's; checks nothing was written into the mapped content directories; other sessions' Blenders and Daz Studios coming or going are notes, not failures; record `work\daz-runs\item19-<time>.json`)

## Plan item 22 acceptance, Blender side

- About: set_modifiers, edit_shader; heavy: Blender 5.2 and 5.3 with windows, one at a time, then the newest in background
- Run: `cargo xtask accept blender 22 [--only window,background] [--versions 5.2,5.3]` (scene `tests/blender/item22_scene.py`, same isolation as item 9a; apply's preview and token through the server (S16) in both modes, undo, rollbacks after a failing change;
  what Blender itself does where the checks depend on it is probed by the scene script and kept in the record; other sessions' Blenders coming or going are notes, not failures; record `work\blender-runs\item22-<time>\check.json`)

## Plan item 22 acceptance, Daz side

- About: find_properties, its addresses in set_properties and set_keyframes, set_surface; heavy: one Daz run with Genesis 9 and the G9 Base Shirt
- Run: `cargo xtask accept daz 22 [--repo-scripts]` (same install check; runs `accept daz-check 22` inside daz-run; Daz's prompts on, so a missing map's dialog would be met for real, its welcome wizard left unanswered and the instance killed after 90 s;
  compares every tool result with what `tests/daz/item22_scene.dsa` reads in Daz Studio; the map PNG is written into the run folder; checks nothing was written into the mapped content directories; record `work\daz-runs\item22-<time>.json`)

## Plan item 29 acceptance, Blender side

- About: rule B5's notes after code that loads a file, rule S21's restart notes; heavy: three Blenders with windows per version, one after the other
- Run: `cargo xtask accept blender 29 [--versions 5.2,5.3]` (same isolation as item 3; one server per version; record in `work\blender-runs\item29-<time>\`)

## Plan item 29d acceptance

- About: stopping a Daz render: rules M17, S12, S17, D10; since item 92 also its progress, M21; heavy, one Daz run with Genesis 9 and Iray
- Run: `cargo xtask accept daz 29d [--repo-scripts]` (same install check; runs `accept daz-check 29d` inside daz-run; reads the user's content library, renders into the run folder; record in `work\daz-runs\item29d-<time>.json`)

## Plan item 46 acceptance

- About: stopping a long Cycles render in a child Blender: rules B11, M17, S12, S17; heavy: Blender 5.2 and 5.3, a window and then background mode each, one at a time; Cycles renders of up to 120 s
- Run: `cargo xtask accept blender 46 [--only window,background] [--versions 5.2,5.3]` (item 4b's scene and isolation, and a server with `--test-hooks` so that a call becomes a job after 3 s; the child Blenders inherit the throwaway profile and temp folders; record `work\blender-runs\item46-<time>\check.json`)

## Plan item 51 acceptance

- About: apply_motion: rule B22, with B14 and D12; heavy: Blender 5.2 and 5.3, then one Daz run with Genesis 9
- Run: `cargo xtask accept blender 51 [--package <folder>] [--versions 5.2,5.3]`, then `cargo xtask accept daz 51 [--handoff <file>]` (after 5a: Blender imports the newest `pkg-mcp` with item 5a's scene and isolation, writes its BVH with `cargo xtask synth` into the run folder, compares with the extension's motion module called directly, and leaves `handoff.json`; the Daz side: same install check)

## Root plan item 102, a figure's sliders and its update through the tools

- About: rules B23 and B13; heavy: Blender 5.2 and 5.3, about 40 s each
- Run: `cargo xtask accept blender 102 [--package <folder>] [--versions 5.2,5.3]` (item 5a's scene and isolation; Genesis 9 with its Pose Controls from the newest `*-Anim` run's `pkg-static`, then `pkg-v0` updated from `pkg-v1` of the newest `*-Shape212` run;
  look at `window-<version>\rest.png` and `smile.png` in the run folder); on generated data `cargo xtask blender-run --version all tests/blender/test_ai_sliders_synth.py`

## Root plan item 103, search_content's preview pictures in Claude Code

- About: rule S15; a little Claude usage
- Run: `cargo build -p ropeway`, then `cargo xtask claude-code-check --previews` (a fake Daz Studio with a throwaway content directory of six plain squares, `claude -p`; 0 = Claude told their colours by number).
  Measured 2026-12-25 with Claude Code and Opus 5.6 on 12 base poses under neutral names: 12 pictures of 256 pixels cost about 2,900 tokens with their labels, of 91 pixels about 1,900; all 12 arrived, and the poses were told from either size, less surely from the small ones

## Root plan item 104, set_parent and save_pose

- About: rules D20 and D21): places, angles, frames and what a second Genesis 9 gets; also T3 of root plan item 108, and root plan item 121 (locked channels, PowerPose, without the expression, two Genesis 8 Female; heavy: one isolated Daz, about a minute
- Run: `cargo xtask daz-run transfer --script tests\daz\hand_and_pose.dsa --instance HandPose --timeout 900` (runs the repository's `dbmcp_tools.dsa`, no plugin needed)

## Root plan item 104, the same two tools from the server through the plugin

- About: rules D1, D6, S16, S24; heavy: one Daz run with Genesis 9
- Run: `cargo xtask accept daz 104 [--repo-scripts]` (same install check). The plugin now finds the transfer's scripts for the tools: run `accept daz 5a` too

## Plan item 91, capture_viewport with the NVIDIA Iray preview

- About: heavy: one isolated Daz with Genesis 9, about a minute
- Run: `cargo xtask daz-run transfer --script tests\daz\iray_capture.dsa --instance IrayShot --timeout 600` (runs the repository's `dbmcp_tools.dsa` itself, no DLL needed; `ok` is the verdict).
  Negative controls with `--job {"toolScripts": "<folder with another dbmcp_tools.dsa>"}`: the script of `25a8722` fails `background_as_before` and the note, `WITHOUT_ALPHA` with format 4 for 18 fails `colours_in_place`

## Plan item 93, the Daz server's skills in Claude Code

- About: rule S23; the protocol and the tool names are in `cargo test -p ropeway --test server`
- Run: by hand, in a terminal, not in `claude -p`: `claude --mcp-config <file> --strict-mcp-config --debug=mcp --debug-file <log>` with a file that names `target\debug\ropeway.exe serve --app daz --mailbox <scratch folder>`, then `/<server>:light-and-render`.
  The log says `Found 3 skills via skills/list` and `Loaded MCP skill`. A shell started by a Claude session has `ANTHROPIC_BASE_URL` and `CLAUDE*` set: unset them, or no skills are asked for

## Root plan item 137, edits that would do nothing, names, framing

- About: rules B3, B7, B8, B10, B18, B19 and B21 on generated data, no Daz; heavy
- Run: `cargo xtask blender-run --version all tests/blender/test_ai_edit_synth.py`
- Exit: 0 all checks
- What a failed call puts back, what drivers and animations hold, what a picture is used as (B6, B8, B10, B19 to B21; root plan item 144):
  `cargo xtask blender-run --version all tests/blender/test_ai_rollback_synth.py tests/blender/test_ai_edit_synth.py`; its first step measures how Blender behaves there
- Daz Studio counts a scene the tools changed as not saved, after nine kinds of changes, and one they only read as saved:
  `cargo xtask daz-run transfer --script tests\daz\ai_marks_scene.dsa --instance Marks --timeout 600` (Genesis 9, read only)
