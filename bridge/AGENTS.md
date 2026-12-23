# AGENTS.md

Rules for coding agents in `bridge\` of the DazBlender repository ("this repository" below), DazBlenderBridge, public
name Ferry: two plugins that move content between Daz Studio 6 and Blender 5.x, "Daz to Blender" and "Blender to Daz",
sharing one exchange format. Read the root `..\AGENTS.md` first: the safety rules (real profiles, the `plugins` folder,
content libraries, isolated instances `Bx<Name>`, test isolation), Git, DAZ汉化 and the conventions are there and apply
here. Read the plan (`..\docs\ai\agents\plan.md`) before starting work; the index at the end lists what else to read
and when.

## Sibling repositories

- `..\mcp` (DazBlenderMCP, MCP server) shares the "Mailbox" format and copied the plugin's mailbox core when it was C++
  (root plan item 69 moves its copy to Rust, as our item 28 did: `daz/plugin/mailbox`, behind
  `daz/plugin/src/DbbMailbox.h`). `..\..\DAZ汉化` translates Daz's UI; its runtime check reports painted strings without
  a translation, and its isolated instances point `DBB_SCRIPTS` at our `daz/Scripts/DazBlenderBridge/` when they test our dialogs.
- DazBlenderMCP calls these directly (its plan items 5a/5b; user decision 2026-12-06), so they are public interfaces.
  Daz side, `dbb_export.js` found as the plugin finds `Load from Blender.dsa` (content directories, or `DBB_SCRIPTS`):
  `exportPackage({folder, nodes, morphs, activeMorphs, hd, sliders, animation, simulation, poseOnly, slidersOnly, allCameras, allLights, contentDirs})` and its result (`ok`, `folder`,
  `objects[]` with `id`, `type`, `label`, `vertices`, `morphs`, `hd`, `update`; `warnings`, `timings.total`, `animation`, `cameras[]` with `id`, `label`, `animated`, `lights[]` with `id`, `label`), `FORMAT_VERSION`, `PLUGIN_VERSION`,
  `sliderGroups(nodes)` (`[{key, count}]`), `shapeGroups(nodes)` (`[{key, count, morphs, bytes, helpers}]`; its keys go
  in `sliders` too), `sceneCameras()`, `sceneLights()`; `dbb_import.js` `loadPackage({manifest, morphs, pose, ...})` and its
  result, `readManifest`, `FORMAT_VERSION` (`tests/test_daz_versions.py`). Blender side (extension id `dbb_bridge`): `importer.import_package(folder, context,
  apply_daz_pose, subdivision, animation, set_timeline, set_camera, set_world)` and its result keys (`objects[]` with `object`, `vertices`,
  `faces`, `morphs`, `attached_to` when attached to a figure already in Blender, `updated` for a pose or slider update; `warnings`, `timings`, `scene`, `materials`, `animation`,
  `update` "pose" or "sliders" for an update, `cameras` record id -> `object`, `active`, `render_size`, `parent`, `parent_bone`; `lights` record id -> `objects`, `parent`, `parent_bone`; `scene` `world` and `exposure` when set), `exporter.export_to_daz`, `clothing.export_clothing`,
  `dbb_format.schema.FORMAT`, `FORMAT_VERSION` and `is_compatible(version)`. Also `exporter.plan_export` (returns
  `(files, manifest)`, fills `report` with `sliders`, `pose_warnings`, `bake`), `clothing.plan_clothing` (returns
  `(files, manifest, warnings)`) and `exporter.write_export(files, manifest, package_dir)`: the `plan_*` functions
  write nothing to disk, and DazBlenderMCP checks their paths (`manifest["assets"]` `path`, `saved_path`) before
  writing; `bake.SIZES` and `schema.PROJECTIONS` too; and `exporter.figure_parts`, `exporter.ExportError_`,
  `clothing.ClothingError`, `dson.DsonError`, `dson.read_dson`, `cargo xtask build-blender-ext --out <folder>`
  (writes `<folder>/dbb_bridge`, extension id `dbb_bridge`; `xtask/src/blender_ext.rs` is there; replaced
  `tools/build_blender_ext.py`'s `assemble()` and `EXT_ID`, plan item 25.2); also `exporter.plan_cameras`, `shape_sent`, `PLUGIN_VERSION`,
  `axes.point_to_daz`, `axes.DAZ_TO_BLENDER_SCALE`, and from `src/` `package.write_package(folder, manifest, objects)`,
  `synth.cube_figure_package`, `camera`, `look_at`, `add_cube_lights`, `mixamo_skeleton(prefix)`,
  `random_motion(skeleton, rng, frames)` and `bvh_text(skeleton, motion)` (its plan item 51, 2026-12-17), the `pub const FORMAT_VERSION: &str = "...";`
  line of `crates/dbb-format/src/schema.rs` (read by a regex; `schema.py`'s `FORMAT_VERSION = "..."` line until plan
  item 29.2), `schema.PROJECTIONS`, `SMOOTHING_TYPES`, `FACE_GROUPS` (it parsed them out of `schema.py`), and
  `cargo xtask validate <folder> [--strict]` (replaced `python -I tools/validate.py <folder>`, plan item 29.2; its
  list of 2026-12-17, plan items 25.2 and 29; it switched in its cc3f5a7). Also `motion` (plan item 33, for DazBlenderMCP's tool
  `apply_motion`): `load_motion(context, path)` -> `(armature, warnings)`, `match_bones(motion, figure)` (`retarget`'s
  `bone_map` result plus `driven`), `mapping_of(motion, figure)`, `apply_motion(context, motion, figure, mapping,
  in_place, frame_start, frame_end)` (its other keyword arguments are not part of it) and its report keys `warnings`,
  `frames`, `first`, `last`, `bones`, `twist_bones`, `keys`, `in_place`, `seconds` (`rigify` only when the Rigify
  transfer ran), `figure_of(obj)`, `MotionError`. Renaming one, changing its parameters or its result's structure, or bumping the
  exchange format version: name DazBlenderMCP in the commit body and the report.
- A change to SPEC.md "Mailbox" or the plugin's mailbox core (`daz/plugin/mailbox`, `daz/plugin/src/DbbMailbox.h`)
  affects DazBlenderMCP (copied core, a spec of its own until root plan item 69): say
  so in the commit body and the report.

## Commands

The dev tools are the `bridge-xtask` crate in `xtask/` (`cargo xtask <command>`; Rust stable; only `serde_json`,
`flate2` and `windows-sys`, as in DazBlenderMCP, plus `pyo3` in `crates/dbb-format-py` only). Run them and the Python
tools from the repository root. Exit code 0 = pass.

| When | Command |
|---|---|
| Before every commit | `cargo xtask check` (`pymodule`, then `cargo test`, then all tests with this Python and with the Python inside Blender 5.2 and 5.3; starts no Blender; CI runs it on Linux with `--require-blender`, `.github/workflows/ci.yml`; Blender's folders: `xtask/src/blender.rs`, `DBB_BLENDER_ROOT`) |
| Build `dbb_format`'s compiled module | `cargo xtask pymodule` (`crates/dbb-format-py` into `src/dbb_format/_core.pyd`, Linux `_core.abi3.so`; not committed; a Python that imported `dbb_format` from `src/` keeps it locked on Windows) |
| One test file | `python -I -m unittest discover -s tests -p test_core.py`; Rust: `cargo test -p dbb-format --test schema` |
| Check a package folder | `cargo xtask validate <folder> [--strict]` (1 = invalid, problems printed) |
| A script in headless Blender 5.2 and 5.3 | `cargo xtask blender-run [--version 5.2\|5.3\|all] <script.py> [-- args]` (heavy) |
| A DAZ Script in an isolated Daz | `cargo xtask daz-run --script <file.dsa> [--instance Name] [--then <check.py>] [--then-timeout 120]` (heavy; 3 = a Daz is open: ask, never close it) |
| Assemble the Blender extension | `cargo xtask build-blender-ext [--out <folder>]` (the compiled module built first; into `<folder>/dbb_bridge`, default `build/`; `blender-run` does this itself for the tests) |
| Validate and zip the Blender extension | `cargo xtask build-blender-ext --zip` (heavy: Blender 5.3; into `dist/`) |
| Build the Daz plugin and run its C++ test | `cargo xtask build-daz-plugin [--sdk <DS6 SDK>]` (or `DAZ_SDK_DIR`; without either only the mailbox core and its test are built; heavy; VS 2026, Qt 6.10 devkit; CMake has cargo build the Rust mailbox library `daz/plugin/mailbox` first; into `build/daz-plugin`) |
| The plugin's File > Send To items in an isolated Daz | `python -I tests/menu_actions.py [--content <content dir>]` (heavy; refuses unless the installed DLL is the build, and while Ferry's scripts are in a real content directory) |
| Build the release package | `cargo xtask build-release [--no-blender-build]` (heavy: Blender 5.3 rebuilds the extension zip; needs the built DLL; builds `ferry-install.exe` and THIRD-PARTY-LICENSES.txt; checks versions agree and that THIRD-PARTY-NOTICES.md lists the installer's crates, after a dependency change update its table; audits the package; into `release/`; installs nothing) |
| Plan item 11 acceptances 3-5 (the release zip installed, used, removed) | `python -I tests/accept_release.py [--zip <zip>] [--g9 <package>] [--no-daz] [--upgrade-from <older zip>]` (heavy: Blender 5.2/5.3 several times, two isolated Daz runs; everything redirected into `work/release-runs/`; the Daz part needs the release's DLL installed and refuses while Ferry's scripts are in a real content directory) |
| The installer, from the repository | `cargo run -p ferry-install -- install\|uninstall\|status\|diagnose --package <release folder> [--skip scripts,plugin,blender]` (Rust, `packaging/installer`, plan item 22; `diagnose` is read only, plan item 30; the real setup: ask first, `status` and `diagnose` too, they start the real Blenders. Tests add `--data`, `--content-dir`, `--daz-plugins`, `--appdata` (temp folders) and set `BLENDER_USER_RESOURCES`; a step not redirected is refused; test mode reads no real Daz settings, Daz log, Smart App Control state or Code Integrity log. `cargo test -p ferry-install --test install_cmd -- --ignored` runs `diagnose` against real Blender 5.2 and 5.3, test profiles only: heavy) |

- `src/dbb_format/` will be bundled into the Blender extension: standard library and its compiled module `_core` only,
  code that runs on Python 3.13 (Blender 5.2/5.3 ship 3.13.13; the system Python is newer), relative imports only, no
  `bpy`. Modules moved to Rust (plan item 29; `_core.MODULES`) live in `crates/dbb-format` (logic, `cargo test`) and
  `crates/dbb-format-py` (Python names and types, `tests/test_core.py`); `__init__.py` registers them under their old
  names. A changed binding needs `cargo xtask pymodule` before the Python tests see it.
- Generated test data comes from `crates/dbb-synth` (plan item 29.4): Rust tests call it, Python and Blender tests
  `import _synth as synth` (`tests/_synth.py`), which runs `bridge-xtask synth call`: after changing the crate,
  `cargo build -p bridge-xtask` before a Python test run by hand (`check` and `blender-run` use the program they are).
  Results are copies: `add_*` changes nothing in place, take what it returns.
- A change to what a package holds changes the record table in `format/SPEC.md` and `RECORDS` in
  `crates/dbb-format/src/schema.rs` together (`cargo test -p dbb-format --test spec_sync` fails otherwise), and follows
  SPEC.md "Versions".
- The DSON shapes in `crates/dbb-format/tests/dson.rs` come from files Daz Studio ships; change them only after
  looking at such files again (read only, never copied into the repository).
- DAZ Script code under `daz/` is CommonJS loaded with `require()` (`include()` is broken in DS 6.26). Before a Daz
  run, `node --check` on a `.js` copy catches syntax errors.
- `blender/dbb_bridge` gets `src/dbb_format` copied in when built (`cargo xtask build-blender-ext`, with the compiled
  module it builds), without `synth.py` (test data; the extension must not import it); never import from `src/` in
  the extension by path. An `ImportError` raised while the extension loads needs a `name` (Blender's
  `addon_utils.enable` fails on `None`).

## Repository conventions

- The root AGENTS.md's shared conventions apply. Plugin UI strings are English in code and reach Chinese users through
  translation: in Blender the extension's own translation table, on the Daz side DAZ汉化.

## Human decisions

- 2026-12-04: both plugins start in the same round, sharing one exchange format.
- 2026-12-04: both plugins, the shared format and the tests live in one place (`bridge\` since 2026-12-18).
- 2026-12-04: own implementation: the Daz side is DAZ Script only (no C++ plugin, no DS6 SDK), the Blender side is an
  extension for Blender 5.x. `daz3d/DazToBlender` (Apache-2.0) and Diffeomorphic (GPL-2.0-or-later) are reference only;
  any reused code keeps a header naming its source and license.
- 2026-12-04: later published to a public repository under `Dean20030514`.
- 2026-12-04: live tests may read the user's Genesis 9, Genesis 9 Starter Essentials and Genesis 8 content (read only;
  never committed, never written to).
- 2026-12-05: Genesis 3 Female with Genevieve 7 stands in for a Genesis 8 character in plan item 5's acceptance (no
  Genesis 8 base figure installed); same read-only terms.
- 2026-12-05: plan item 7 does not use DazScriptServer (third-party, AGPL, needs the shared API token). Its channel is
  a local mailbox folder; on the Daz side a small C++ plugin of our own (DS6 SDK) watches it. This reverses the
  "no C++ plugin, no DS6 SDK" part of the 2026-12-04 decision for the channel only: exporting and loading stay DAZ
  Script, and without the plugin everything still works through files (history.md "已答复" 8).
- 2026-12-05: standing approval to copy each newly built plugin DLL into
  `C:\Program Files\DAZ 3D\DAZStudio6\plugins` (the user's words: 同意编好的 DLL 每次装进 ...plugins). Qt 6.10.3
  msvc2022_64 devkit downloaded with approval to `%USERPROFILE%\Qt\6.10.3\msvc2022_64`.
- 2026-12-05: "AI to DAZ" and "AI to Blender" (MCP, AI assistants operating Daz and Blender) are a separate project,
  `..\mcp`, started after plan item 7; item 7's channel is designed so it can reuse it.
- 2026-12-05: plan item 8 covers geografts, hair, HD morphs and Blender-made clothing, in that order (8.1–8.4); adjustable
  expression sliders become a new item 9 (animation and packaging move to 10 and 11). Blender->Daz HD never writes
  `.dhdm` (PA-only feature, reverse-engineered format, EULA clause): base-resolution morph plus baked normal or
  displacement maps. Third-party G9 hair (Eirgrid, Mavick, BJ Shaved Hair V3) and the G8 Strand-Based Hair Mohawk may be
  read in live tests on the same read-only terms (history.md "已答复" 9–10).

- 2026-12-06: plan item 9 makes face and body pose controls adjustable in Blender and adds an ARKit 52 name layer;
  shape (`/Actor`) controls stay baked at export (history.md "已答复" 12). The user keeps posing the original bones:
  slider parts are added by hidden helper bones, never by drivers on the posable channels.
- 2026-12-07 (plan item 11, history.md "已答复" 15): the public name is "Ferry" (replaced by Ropeway, root plan item 66); the
  repository folder (`bridge\` since the 2026-12-18 merge), extension id `dbb_bridge`, `dsp_DazBlenderBridge.dll`,
  the `DBB_*` variables and the public interfaces keep their names. A release zip with `install.cmd`/`uninstall.cmd`
  (scripts into Daz's first content directory, the DLL into `plugins`, the extension into every Blender 5.2+); the
  plugin adds the menu items under `&File/Send To`; no DIM package; Blender extension through GitHub Releases only;
  GPLv3 section 7 linking exception for Daz Studio and its SDK, the release ships the prebuilt DLL.
- 2026-12-08 (plan item 16, history.md "已答复" 20; its version and repository name were replaced on 2026-12-23, root plan
  item 66): the first public version is 0.3.0 (0.1.0 and 0.2.0 were only
  installed locally); the GitHub repository is `ferry-3d`; commits carry the GitHub noreply address (history rewritten
  before the first push); immutable releases are on, so a Release is created as a draft, its files attached, then
  published; no code signing (the docs say Smart App Control blocks the plugin); no announcement posts for now.
- 2026-12-08 (plan items 17-21, history.md "已答复" 24): body shape (`/Actor`) controls may become adjustable sliders in
  stages (item 21), reversing the "shape controls stay baked" part of 2026-12-06; this round's format changes go into
  one bump to 0.12 (plugins 0.4.0), since 0.3.0 ships format 0.11.
- 2026-12-17 (plan item 29, history.md "已答复" 46): `src/dbb_format` moves to Rust in four batches (29.1-29.4): a pure
  crate `crates/dbb-format` and a PyO3 module `crates/dbb-format-py` (the only crate allowed `pyo3`). The compiled
  module goes straight into the extension's package folder (Windows `.pyd` and Linux `.abi3.so` in one zip), not as a
  wheel. Python names and module paths stay. `tests/daz/*.py` and the top-level drivers are not part of it.

## Read on demand

| File | Read when |
|---|---|
| `format/SPEC.md` | Before changing what either plugin writes or reads, or the DSON assets "Blender to Daz" writes. |
| `docs/ai/agents/history.md` | How a finished item (1–15, 17–28, 29.1–29.3, 30, 31, 33, 34, 35.0, 36, 39), item 16 before its pause or the dropped item 32 was scoped, accepted or measured, its known limitations, or a user answer ("已答复" 1–57). Comments that cite `plan.md "已答复"` or an old item mean this file. |
| `docs/ai/agents/live-testing.md` | Before starting Daz or Blender, installing anything outside a test root, or reading the real profiles: the drivers, isolated instances, side effects on the real setup. |
| `docs/ai/agents/acceptance-commands.md` | Re-running a plan item's acceptance, a probe or a test on generated data, or adding a new item's commands (after `live-testing.md`). |
| `docs/ai/agents/platform-facts.md` | Before changing code for an area it has a section on (Daz Script, loading, ERC, sliders, grafts, hair, UV sets, HD, clothing, undo, animation, motion files and retargeting, dForce, Rigify, mailbox and plugin, Iray, package reading and import speed): what Daz Studio and Blender were measured to do. |
| `docs/调研-2026-12.md` | Choosing an approach, comparing with existing bridges, or deciding what to support (Chinese). |
