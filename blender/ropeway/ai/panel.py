# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""3D View sidebar > Ropeway > AI Assistants: whether Blender listens for the tool calls of AI assistants (listen.py),
and the switch for running AI-written Python, off at every start (rule B5)."""

import bpy

from .. import listen
from . import transfer

# names, descriptions and fixed labels in Simplified Chinese (language.py)
TRANSLATIONS = {
    "AI Assistants": "AI 助手",
    "Allow AI Python (This Session)": "允许 AI 运行 Python（本次会话）",
    ("Let AI assistants run Python code in this Blender until it closes; their client still asks you "
     "before each call"): "让 AI 助手在这个 Blender 关闭前可以运行 Python 代码；它们的客户端每次调用前仍会问你",
    "AI assistants can use this Blender": "AI 助手可以操作这个 Blender",
    "Not listening for AI assistants": "没有在接收 AI 助手的请求",
    "AI Python Is Allowed Until Blender Closes": "关闭 Blender 前都允许 AI 运行 Python",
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
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(__package__.rpartition(".")[0])
        if listen.serves_ai():
            layout.label(text="AI assistants can use this Blender", icon="CHECKMARK")
        else:
            layout.label(text="Not listening for AI assistants", icon="X")
            if addon:
                layout.prop(addon.preferences, "listen_for_ai")
        on = listen.state["allow_python"]
        layout.operator(DBMCP_OT_allow_python.bl_idname, depress=on, icon="ERROR" if on else "LOCKED",
                        text="AI Python Is Allowed Until Blender Closes" if on else "Allow AI Python (This Session)")


CLASSES = (DBMCP_OT_allow_python, DBMCP_PT_panel)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_pre.append(transfer.forget)


def unregister():
    if transfer.forget in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(transfer.forget)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
