# AGENTS.md: blender

The Blender extension `blender/ropeway`: import, export, motion, Rigify and panels of the transfer, the AI tools in its
`ai/`, one listener for both, one compiled module `dbb_format`. Read the root `AGENTS.md` first: safety, commands,
conventions and the shared decisions are there. Paths are from the repository root.

- The extension gets its compiled module when built (`cargo xtask build-blender-ext`; `blender-run` does it for the
  tests): import it relatively (`from .dbb_format import ...`), never from `build/python/` by path.
- An `ImportError` raised while the extension loads needs a `name` (Blender's `addon_utils.enable` fails on `None`). An
  exception in `register()` makes Blender drop the extension and its preferences: what only a restart or the user can
  mend (`_find_problem` in `__init__.py`: the module of an earlier version still loaded) leaves it enabled and idle
  instead.
- An extension updated in a running Blender (measured 2026-12-17 and 2026-12-23 on 5.2.6 and 5.3.1: the new files are
  installed, the old module stays loaded, importing it again gives the old one without an error) compares the loaded
  build with `dbb_format.build` and asks for a restart instead of working.
- `ai/pyrun.py` and `ai/__init__.py` (`ToolError`, `text`, `image`) are tested outside Blender, so no `bpy` in them;
  relative imports only.
- `ai/transfer.py` calls `importer`, `exporter`, `clothing`, `motion` and `dbb_format` directly; what it calls and which
  result keys it reads is in `spec/SERVER.md` B13, B14 and B22, and `tests/test_blender_ext.py` checks the parameters.
  `exporter.plan_export`, `plan_cameras`, `clothing.plan_clothing` and `props.plan_props` write nothing to disk: the
  tools check their paths before `write_export`. A changed parameter or result changes the tools in the same commit.
- A new Blender profile shows the Quick Setup splash over the viewport, and `screen.screenshot_area` captures whatever
  is drawn there, popups included: a test scene script sets `preferences.view.show_splash = False` (throwaway profile
  only) and checks the picture's pixels, not just its size (`tests/blender/item3_scene.py`).
- UI strings are English in code. The Chinese of names, descriptions and fixed labels is in the module's `TRANSLATIONS`
  (`{English: Chinese}`); that of every message (raised, warned, reported or put into the sidebar, also when it comes from
  `crates/dbb-format` or `daz/scripts`) is in `MESSAGES` of `language.py`, by whole sentence with marks for names and
  numbers. Show a message through `ui` or `draw_text` and leave it English until then: the AI tools, the console and Daz
  Studio get it too. `tests/test_language.py` names what has no Chinese.
- An import says with `report.warn` what the user should look at, with `report.note` what is as it should be (hidden as in
  Daz Studio, kept on purpose): a warning opens Daz Studio's report after a quiet send, a note does not.

## Human decisions

- 2026-12-04: own implementation, an extension for Blender 5.x. `daz3d/DazToBlender` (Apache-2.0) and Diffeomorphic
  (GPL-2.0-or-later) are reference only.
- 2026-12-06 (Ferry 9, history.md "已答复" 12): face and body pose controls are adjustable in Blender, with an ARKit 52
  name layer. The user keeps posing the original bones: slider parts are added by hidden helper bones, never by drivers
  on the posable channels.
- 2026-12-08 (Ferry 17-21, history.md "已答复" 24): body shape (`/Actor`) controls may become adjustable sliders too, when
  the user ticks them in the send dialog; otherwise they are baked at export.
- 2026-12-16: `ai/pyrun.py` stays Python; the records and the mailbox are Rust.
- 2026-12-17 (Ferry 29, history.md "已答复" 46): the compiled module goes straight into the extension's package folder
  (Windows `.pyd` and Linux `.abi3.so` in one zip), not as a wheel.
