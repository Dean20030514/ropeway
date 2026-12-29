# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Ropeway for Blender (extension id ropeway): one extension since root plan item 71.

- daz.py: figures, morphs, poses and motions between Daz Studio and Blender (operators, menus, panels), with the
  modules it uses beside it.
- ai/: the tools AI assistants call through the MCP server, and the panel with their switch.
- listen.py: the one listener on the mailbox (spec/MAILBOX.md) for both.
- dbb_format: the compiled module (crates/dbb-format-py): the exchange format and the mailbox.

This file loads the compiled module and registers the preferences and the parts above, unless something stands in the
way. A module that does not load makes enabling fail with the reason. Two things leave the extension enabled but idle,
with a notice in the sidebar and the preferences (raising instead would make Blender drop it from the preferences, and
the restart it asks for would not bring it back):

- Blender still runs the module of the version before an update (Windows does not unload it before Blender quits);
- one of the two extensions this one replaces is enabled: both would register the same operators.
"""

import importlib
import os
import sys

import bpy
from bpy.props import BoolProperty, StringProperty

from . import language
from .language import draw_text, ui

BUILD_FILE = "dbb_format.build"  # written by `cargo xtask build-blender-ext`: the build of the module next to it
OLD_EXTENSIONS = {"dbb_bridge": "Ferry", "dazblender_mcp": "DazBlenderMCP"}  # what this extension replaces, by id
RESTART = "Restart Blender to finish updating Ropeway"
REPLACES = "Ropeway replaces these extensions: disable or uninstall them, then restart Blender"


def _popup(title, message):
    """Show `message`, a line per sentence, once a window is up. Nothing in background Blender. In the interface's
    language: Blender translates neither the title nor a text put together."""
    if bpy.app.background:
        return
    tries = [0]

    def popup():
        wm = bpy.context.window_manager
        if wm is None or not wm.windows:
            tries[0] += 1
            return 1.0 if tries[0] < 30 else None

        def draw(menu, _context):
            for line in ui(message).replace("。", "。\n").replace(". ", ".\n").splitlines():
                menu.layout.label(text=line.rstrip(".。"), translate=False)

        with bpy.context.temp_override(window=wm.windows[0]):
            wm.popup_menu(draw, title=ui(title), icon='ERROR')
        return None

    bpy.app.timers.register(popup, first_interval=1.0)


def _load_module():
    """The compiled module, loaded before anything else of the extension, so that a failure is reported and not hidden
    (`from . import dbb_format` calls a missing file a circular import). After an update without a restart this is the
    module of the version before, without an error (measured 2026-12-23, Blender 5.2.6 and 5.3.1): _find_problem."""
    try:
        return importlib.import_module(".dbb_format", __package__)
    except ImportError as e:
        # Smart App Control, an antivirus, another platform, a damaged installation (Ferry plan item 29). Enabling the
        # extension in Preferences reports the message; one enabled at startup would fail silently without the popup
        message = (f"Ropeway's compiled module (dbb_format) did not load: {str(e).rstrip('.。')}. It is built for 64-bit "
                   f"Windows and Linux (this is {sys.platform}); on Windows, Smart App Control or an antivirus may "
                   "block it (README).")
        print(f"Ropeway: {message}")
        _popup("Ropeway could not load", message)
        del sys.modules[language.__name__]  # as if never imported: enabling a repaired installation reads its file again
        # name: Blender's addon_utils.enable reads it (it fails on None)
        raise ImportError(message, name=__name__ + ".dbb_format", path=e.path) from e


_module = _load_module()
_problem = (None, "")  # what register() found: RESTART or REPLACES, and a detail
_parts = ()  # the modules register() registered, in order
_cli = None


def expected_build(folder=None):
    """The build that BUILD_FILE in `folder` (default: this one) names, or None when there is none."""
    path = os.path.join(folder or os.path.dirname(os.path.abspath(__file__)), BUILD_FILE)
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return None


def old_extensions():
    """The names of the extensions this one replaces that are enabled in Blender's preferences, whether they are loaded
    yet or not: Blender enables extensions one after the other as it starts."""
    ids = {key.rpartition(".")[2] for key in bpy.context.preferences.addons.keys()}
    return [name for old, name in OLD_EXTENSIONS.items() if old in ids]


def _find_problem():
    expected, loaded = expected_build(), getattr(_module, "BUILD", None)
    if expected not in (None, loaded):
        return RESTART, f"compiled module {loaded}, installed {expected}"
    old = old_extensions()
    return (REPLACES, ", ".join(old)) if old else (None, "")


def _listen_changed(_self, _context):
    if _problem[0] is None:
        from . import listen
        listen.follow()


class ROPEWAY_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH",
        description="A content directory mapped in Daz Studio; morphs and poses are saved inside it")
    listen_for_daz: BoolProperty(
        name="Listen for Daz Studio", default=True, update=_listen_changed,
        description="Import what Daz Studio's Send to Blender sends, without File > Import")
    listen_for_ai: BoolProperty(
        name="Listen for AI Assistants", default=True, update=_listen_changed,
        description="Answer requests from the Ropeway server (AI assistants such as Claude Code, Codex, "
                    "Cursor)")
    match_colors: BoolProperty(
        name="Colors as in Daz Studio", default=True,
        description="When the first thing from Daz Studio's Send to Blender brings its lighting into a scene, show the "
                    "scene as Iray's tone mapping shows a render, with the view transform Standard instead of AgX")
    # no mailbox folder (Ferry plan item 12.3): Daz Studio's side never saw a folder set here; ROPEWAY_MAILBOX moves both

    def draw(self, context):
        layout = self.layout
        _draw_problem(layout, context)
        layout.label(text="Content directory for exports to Daz")
        layout.prop(self, "content_dir")
        layout.prop(self, "listen_for_daz")
        layout.prop(self, "listen_for_ai")
        layout.prop(self, "match_colors")


def _draw_problem(layout, context):
    what, detail = _problem
    if what is None:
        return
    col = layout.column(align=True)
    draw_text(col, context, what, "ERROR")
    if what == REPLACES:
        col.label(text=detail, translate=False)


class ROPEWAY_PT_notice(bpy.types.Panel):
    """In place of the other panels while the extension is idle"""

    bl_label = "Ropeway"
    bl_idname = "VIEW3D_PT_ropeway_notice"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ropeway"

    def draw(self, context):
        _draw_problem(self.layout, context)


# Simplified Chinese for the names and labels above (language.py has the messages); daz.py and ai/panel.py have theirs
TRANSLATIONS = {
    "Daz Content Directory": "DAZ 内容目录",
    "Content directory for exports to Daz": "导出到 DAZ 用的内容目录",
    "Listen for Daz Studio": "接收 DAZ Studio 发来的内容",
    "Listen for AI Assistants": "接收 AI 助手的请求",
    "Answer requests from the Ropeway server (AI assistants such as Claude Code, Codex, Cursor)":
        "回应 Ropeway 服务器（Claude Code、Codex、Cursor 等 AI 助手）发来的请求",
    ("When the first thing from Daz Studio's Send to Blender brings its lighting into a scene, show the "
     "scene as Iray's tone mapping shows a render, with the view transform Standard instead of AgX"):
        "从 DAZ Studio 第一次发来的内容把照明带进场景时，按 Iray 色调映射出图的样子显示场景：视图变换用 Standard，不用 AgX",
}


def _refuse(_argv):
    """The command line's `--command ropeway` while the extension is idle: register() has said why."""
    return 1


def register():
    global _problem, _parts, _cli
    _problem = _find_problem()
    bpy.utils.register_class(ROPEWAY_Preferences)
    tables = [TRANSLATIONS]
    if _problem[0] is None:
        from . import daz, listen
        from .ai import panel
        _parts = (daz, panel, listen)
        for part in _parts:
            part.register()
        tables += [daz.TRANSLATIONS, panel.TRANSLATIONS]
        command = listen.serve
    else:
        _parts = ()
        bpy.utils.register_class(ROPEWAY_PT_notice)
        command = _refuse
        print(": ".join(_problem))
        _popup("Ropeway", ". ".join(t for t in _problem if t) if _problem[0] == REPLACES else _problem[0])
    language.register(__package__, *tables)
    _cli = bpy.utils.register_cli_command("ropeway", command)


def unregister():
    global _parts, _cli
    bpy.utils.unregister_cli_command(_cli)
    _cli = None
    bpy.app.translations.unregister(__package__)
    if _problem[0] is None:
        for part in reversed(_parts):
            part.unregister()
        _parts = ()
    else:
        bpy.utils.unregister_class(ROPEWAY_PT_notice)
    bpy.utils.unregister_class(ROPEWAY_Preferences)
