# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""DazBlenderMCP for Blender: lets AI assistants work in Blender through the DazBlenderMCP server (plan item 3).

The server and this extension talk through a mailbox folder (protocol/SPEC.md); this extension listens while
Blender runs (listen.py) and answers with its tools (tools.py). 3D View sidebar > MCP shows whether it listens and
holds the switch for running AI-written Python, off at every start (rule B5).
`blender -b [file.blend] --command dbmcp` listens in background Blender (rule B1).
"""

import bpy
from bpy.props import BoolProperty

from . import listen
from .dbmcp import BLOCKED, MISSING, RESTART

# Simplified Chinese UI strings (Blender picks them when the interface language is Chinese)
TRANSLATIONS = {
    "zh_HANS": {
        ("*", "Listen for AI Assistants"): "接收 AI 助手的请求",
        ("*", "Answer requests from the DazBlenderMCP server (AI assistants such as Claude Code, Codex, Cursor)"):
            "回应 DazBlenderMCP 服务器（Claude Code、Codex、Cursor 等 AI 助手）发来的请求",
        ("*", "Listening"): "正在接收",
        ("*", "Not listening"): "未在接收",
        ("Operator", "Allow AI Python (This Session)"): "允许 AI 运行 Python（本次会话）",
        ("*", "Allow AI Python (This Session)"): "允许 AI 运行 Python（本次会话）",
        ("*", "Let AI assistants run Python code in this Blender until it closes; their client still asks you "
              "before each call"): "让 AI 助手在这个 Blender 关闭前可以运行 Python 代码；它们的客户端每次调用前仍会问你",
        ("*", "AI Python is allowed until Blender closes"): "关闭 Blender 前都允许 AI 运行 Python",
        ("*", "AI Python is off"): "AI 运行 Python 已关闭",
        ("*", RESTART): "重启 Blender 以完成 DazBlenderMCP 的更新",
        ("*", BLOCKED): "Windows 没有加载 DazBlenderMCP 的 mailbox.pyd（可能被智能应用控制或杀毒软件拦下了）",
        ("*", MISSING): "DazBlenderMCP 缺少 mailbox.pyd：请重新安装这个扩展",
    },
}


def _listen_changed(self, context):
    if self.listen_for_ai and not bpy.app.background:
        listen.start()
    else:
        listen.stop()


class DBMCP_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    listen_for_ai: BoolProperty(
        name="Listen for AI Assistants", default=True, update=_listen_changed,
        description="Answer requests from the DazBlenderMCP server (AI assistants such as Claude Code, Codex, "
                    "Cursor)")

    def draw(self, context):
        self.layout.prop(self, "listen_for_ai")


class DBMCP_OT_allow_python(bpy.types.Operator):
    """Let AI assistants run Python code in this Blender until it closes; their client still asks you before each call"""

    bl_idname = "dbmcp.allow_python"
    bl_label = "Allow AI Python (This Session)"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        listen.state["allow_python"] = not listen.state["allow_python"]  # rule B5: in memory only
        for area in context.screen.areas if context.screen else ():
            area.tag_redraw()
        return {"FINISHED"}


class DBMCP_PT_panel(bpy.types.Panel):
    bl_label = "DazBlenderMCP"
    bl_idname = "VIEW3D_PT_dbmcp"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MCP"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__)
        if addon:
            layout.prop(addon.preferences, "listen_for_ai")
        listening = listen.is_listening()
        col = layout.column(align=True)
        col.label(text="Listening" if listening else "Not listening", icon="CHECKMARK" if listening else "X")
        if listening:
            col.label(text=f"pid {listen.state['listener'].pid}")
        elif listen.state["problem"]:
            col.label(text=listen.state["problem"], icon="ERROR")
        on = listen.state["allow_python"]
        layout.operator(DBMCP_OT_allow_python.bl_idname, depress=on, icon="CONSOLE")
        layout.label(text="AI Python is allowed until Blender closes" if on else "AI Python is off",
                     icon="ERROR" if on else "LOCKED")


CLASSES = (DBMCP_Preferences, DBMCP_OT_allow_python, DBMCP_PT_panel)
_cli = None


def _start_listening():
    addon = bpy.context.preferences.addons.get(__package__)
    if addon is None or addon.preferences.listen_for_ai:
        listen.start()
    return None  # once


def register():
    global _cli
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.app.translations.register(__package__, TRANSLATIONS)
    _cli = bpy.utils.register_cli_command("dbmcp", listen.serve)
    if listen.on_exit not in bpy.app.handlers.exit_pre:
        bpy.app.handlers.exit_pre.append(listen.on_exit)
    if not bpy.app.background:  # B1: preferences are loaded by the time the timer runs
        bpy.app.timers.register(_start_listening, first_interval=0.5, persistent=True)


def unregister():
    global _cli
    if bpy.app.timers.is_registered(_start_listening):
        bpy.app.timers.unregister(_start_listening)
    listen.stop()
    if listen.on_exit in bpy.app.handlers.exit_pre:
        bpy.app.handlers.exit_pre.remove(listen.on_exit)
    if _cli is not None:
        bpy.utils.unregister_cli_command(_cli)
        _cli = None
    bpy.app.translations.unregister(__package__)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
