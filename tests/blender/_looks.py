# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What the viewport and a render show of the scene, for the tests (root plan item 97): `looks()`, once `Looker` is
registered."""

import bpy

SEEN = {}


class Looker(bpy.types.RenderEngine):
    """A render engine that only notes what a render shows: the faces of each mesh, None for what is not a mesh."""

    bl_idname = "DBB_TEST_LOOKER"
    bl_label = "Looker"

    def render(self, depsgraph):
        SEEN.clear()
        SEEN.update(shown(depsgraph))


def shown(depsgraph):
    return {i.object.name: len(i.object.data.polygons) if i.object.type == "MESH" else None
            for i in depsgraph.object_instances if i.show_self}


def looks():
    """(what the viewport shows, what a render shows)."""
    scene = bpy.context.scene
    bpy.context.view_layer.update()
    view = shown(bpy.context.evaluated_depsgraph_get())
    scene.render.engine = Looker.bl_idname
    if scene.camera is None:
        cam = bpy.data.objects.new("Test Camera", bpy.data.cameras.new("Test Camera"))
        scene.collection.objects.link(cam)
        scene.camera = cam
    bpy.ops.render.render()
    return view, dict(SEEN)
