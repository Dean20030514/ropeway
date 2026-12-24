# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""3D View sidebar > Ropeway > AI Assistants: whether Blender listens for the tool calls of AI assistants (listen.py),
and the switch for running AI-written Python, off at every start (rule B5)."""

import bpy

from .. import listen

# Simplified Chinese UI strings (Blender picks them when the interface language is Chinese)
TRANSLATIONS = {
    ("*", "AI Assistants"): "AI 助手",
    ("Operator", "Allow AI Python (This Session)"): "允许 AI 运行 Python（本次会话）",
    ("*", "Allow AI Python (This Session)"): "允许 AI 运行 Python（本次会话）",
    ("*", "Let AI assistants run Python code in this Blender until it closes; their client still asks you "
          "before each call"): "让 AI 助手在这个 Blender 关闭前可以运行 Python 代码；它们的客户端每次调用前仍会问你",
    ("*", "AI Python is allowed until Blender closes"): "关闭 Blender 前都允许 AI 运行 Python",
    ("*", "AI Python is off"): "AI 运行 Python 已关闭",
}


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
    bl_label = "AI Assistants"
    bl_idname = "VIEW3D_PT_dbmcp"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ropeway"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__.rpartition(".")[0])
        if addon:
            layout.prop(addon.preferences, "listen_for_ai")
        listening = listen.serves_ai()
        col = layout.column(align=True)
        col.label(text="Listening" if listening else "Not listening", icon="CHECKMARK" if listening else "X")
        if listening:
            col.label(text=f"pid {listen.state['listener'].pid}")
        on = listen.state["allow_python"]
        layout.operator(DBMCP_OT_allow_python.bl_idname, depress=on, icon="CONSOLE")
        layout.label(text="AI Python is allowed until Blender closes" if on else "AI Python is off",
                     icon="ERROR" if on else "LOCKED")


CLASSES = (DBMCP_OT_allow_python, DBMCP_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
