# AGENTS.md: daz

The Daz Studio end: `daz/scripts` (the transfer's DAZ Scripts), `daz/plugin` (`dsp_Ropeway.dll`, C++) and the AI tools'
script built into it (`daz/plugin/scripts/dbmcp_tools.dsa`). Read the root `AGENTS.md` first: safety, commands,
conventions and the shared decisions are there. Paths are from the repository root.

## DAZ Script

- Before using a class or method, confirm it exists in DS6: the SDK's DAZ Script reference, `C:\Users\Public\Documents\My
  DAZ 3D Library\Daz Studio 6.26+ BETA SDK Latest\docs\DAZScript\class_*.html` (read only; never copy the SDK into the
  repository), and `docs/ai/agents/platform-facts.md`. DS6 has broken calls: `include()`, `DzScript.result()`.
- `daz/scripts` is CommonJS loaded with `require()`. Before a Daz run, `node --check` on a `.js` copy catches syntax
  errors.
- Keep `.dsa` files ASCII: `DzFile` writes Latin-1, so non-ASCII goes out as `\uXXXX` escapes built with
  `String.fromCharCode` or `\x` (an editor tool may turn a written `\uXXXX` into the character itself).
- DS 6.26's `Object.prototype` carries getter-only accessors named after the Qt signals of registered widget classes
  (`selected` measured 2026-12-05; the set depends on the plugins loaded), so `obj.selected = true` on a plain object
  does nothing, silently. Give an object every key in its literal, or make it with `record()` (`Object.create(null)`) or
  `Object.defineProperty`. Every object also has `className()` and `inherits()`: tell Daz objects from plain ones by
  `className() !== "Object"`.
- `setBusyCursor()` is a slot of the script's `DzScriptContext` (as are progress and undo, per `dzscriptcontext.h`): a
  busy cursor a tool set was gone when the tool returned (measured 2026-12-05), so a live check of the busy cursor needs
  a running script that holds it (`tests/daz/item2_scene.dsa`, mode `cursor`).
- Never call the dForce engine's `getPropertyHolder()` or `getOwner()` of a property of its settings: the script engine
  then deletes the user's dForce settings until Daz restarts. `dbb_simulate.js` shows the safe way (measured 2026-12-24,
  `platform-facts.md` "Daz: dForce simulation").
- The user's Daz has DAZ汉化 installed, and isolated instances use its `.qm` for `tr()` (not its runtime plugin): property
  labels, enum texts and part of the UI are Chinese in tests and in real use alike. Find nodes and properties by
  `getName()` and enum values by index, never by label or UI text, and return the name next to the label.

## The plugin and the tool script

- `dbmcp_tools.dsa` is compiled into the DLL; `ROPEWAY_TOOL_SCRIPTS=<folder>` (`daz-run ai --repo-scripts`) runs that
  folder's copy instead, for debugging only.
- `crates/ropeway/tests/daz_tools.rs` runs the tool script under Node (`node` on PATH; without it each test says so and
  returns) against the stand-ins in `tests/daz_stub.js`. A call the stub lacks goes into the stub, after checking it
  exists in the reference above.
- The DLL is also loaded into DAZ汉化's `Zh*` instances and the transfer's `Bx*`: `ROPEWAY_LISTEN=0` keeps it from
  listening at all. `cargo xtask accept menu [--content <content dir>]` runs its `File > Send To` items in an isolated
  Daz (heavy; refuses unless the installed DLL is the build and the scripts in a real content directory are these).

## Interfaces the AI tools call

`dbmcp_tools.dsa` loads `dbb_export.js` and `dbb_import.js` from the folder the plugin gives it (`scripts` of its job:
`Scripts\Ropeway` in the content directories, or the folder `ROPEWAY_SCRIPTS` names). Renaming one of these, or
changing its parameters or its result's structure, changes the tools in the same commit (user decision 2026-12-06):

- `dbb_export.js`: `exportPackage({folder, nodes, morphs, activeMorphs, hd, sliders, animation, simulation, simulate,
  poseOnly, slidersOnly, allCameras, allLights, view, asSent, contentDirs, progress})` and its result (`ok`, `folder`, `objects[]` with
  `id`, `type`, `label`, `vertices`, `morphs`, `hd`, `update`; `warnings`, with the reason first when `ok` is false;
  `timings.total`; `still`, true when keys in the play range move what went and `animation` was off; `animation`,
  `simulation` with `ran`, `seconds`, `objects` (labels, none when no cache could be
  read), null when dForce did not run and nothing went as simulated; `cameras[]` with `id`, `label`, `animated`,
  `lights[]` with `id`, `label`, `groups[]` with `id`, `label`, `instances[]` with `id`, `label`, `of`, `count`;
  `figures[]` with `key` (the node's `elementID`), `label`, `sliders`, `morphs`, `activeMorphs`, what each figure went
  with; `cancelled` only when `progress(text, part)`, which the tools leave out, returned false
  before a file was written, then with `simulation` too); `sliderGroups(nodes)` (`[{key, count}]`); `shapeGroups(nodes)`
  (`[{key, count, morphs, bytes, helpers}]`; its keys go in `sliders` too); `sceneCameras()`, `sceneLights()`;
  `dforceItems(nodes)` (the nodes a dForce simulation would move; the dialog asks); `lastSent(nodes)` (the choice each
  figure was last sent with, null unless all are known; `asSent` true exports with it instead of `sliders`, `morphs`
  and `activeMorphs`; the tools leave it out: they are told what to send);
  `FORMAT_VERSION`, `PLUGIN_VERSION`.
- `dbb_import.js`: `loadOrPutBack({manifest, figure, morphs, pose, ..., auto, undo})` (`loadPackage` in one undo step named
  `undo`, or the scene as it was; `auto`, which the tools leave out: nobody asked for it just now, so a figure's label comes
  before the selection) and its result (after a failure `warnings` is empty, they were about what was put
  back, and `saved_files` lists what clothing saved in part left), `failureText(result)`, `readManifest`, `contents(manifest)`
  (a line for each part of the package), `FORMAT_VERSION`,
  `PLUGIN_VERSION`.

What a figure was last sent with is noted on the figure by `dbb_sent.js` (`RopewaySent`, root plan item 125), once
Blender has said that it imported it. Only `Send to Blender.dsa` notes it; the tools neither read nor change it.

Both modules must be of the plugin's own version (`PLUGIN_VERSION`), else the tools answer `failed`: after a version bump
a live run needs the DLL of that version installed.

## Human decisions

- 2026-12-05 (Ferry 7, history.md "已答复" 8, `mcp 已答复 1`): our own small C++ plugin (DS6 SDK) watches the
  mailbox; exporting, loading and the tools stay DAZ Script, with no resident DAZ Script loop. Without the plugin
  everything of the transfer still works through files.
- 2026-12-06: `export_to_blender` may leave Daz Studio's auto-follow corrective morphs, at value 0, on fitted items (the
  exporter poses the figure). Accepted and recorded (`spec/SERVER.md` D11); do not remove them after the export.
- 2026-12-06: undoing a `load_from_blender` step leaves the loaded morph on the figure and auto-follow morphs on fitted
  items, all at 0, and the fitted clothing (the loader fits clothing outside the undo history, Ferry commit `a087fd2`).
  Accepted and recorded (`spec/SERVER.md` D12, the tool's description); the acceptance asserts it. Since 2026-12-29 undo
  takes saved clothing off (root plan item 131).
- 2026-12-29 (root plan item 131, answer BI): a garment sent again takes the place of the one Ropeway put on the same
  figure under that name. 2026-12-29 (item 149, answer BJ): so does a prop, told by our own note only and only when there
  is exactly one; what the user did to its place, parent and name in Daz stays, materials are Blender's.
- 2026-12-05 (Ferry 8): Blender to Daz never writes `.dhdm` (PA-only feature, reverse-engineered format, EULA clause):
  base-resolution morph plus baked normal or displacement maps.
- 2026-12-07 (Ferry 11): the scripts go into Daz's first content directory; the plugin adds the menu items under
  `&File/Send To`.
