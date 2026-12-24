# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""A picture of a 3D viewport in background mode (protocol/SPEC.md B4): Blender draws no window there, so the viewport
is drawn into an off-screen buffer. Main thread only, as all of bpy."""

import bpy
import gpu
import imbuf
import numpy as np
from mathutils import Matrix

from . import ToolError

SENSOR = 36.0  # mm: what the viewport's focal length is measured against, over the picture's longer side
WINDOWLESS = ("BLENDER_EEVEE", "BLENDER_WORKBENCH")  # the engines whose "Rendered" shading draws without a window


def _size(space, area, max_size):
    """(width, height), the longer one `max_size`: the camera's frame, else the viewport's shape as last laid out."""
    render = bpy.context.scene.render
    wide, high = render.resolution_x * render.pixel_aspect_x, render.resolution_y * render.pixel_aspect_y
    if space.region_3d.view_perspective != "CAMERA" and area.width > 1 and area.height > 1:
        wide, high = area.width, area.height
    k = max_size / max(wide, high)
    return max(1, round(wide * k)), max(1, round(high * k))


def _matrices(space, width, height):
    """(view, projection) as Blender's window would have them: what RegionView3D holds is from its last drawing."""
    view = space.region_3d
    camera = space.camera if space.use_local_camera else bpy.context.scene.camera
    if view.view_perspective == "CAMERA" and camera is not None:
        render, graph = bpy.context.scene.render, bpy.context.evaluated_depsgraph_get()
        return (camera.evaluated_get(graph).matrix_world.normalized().inverted(),
                camera.calc_matrix_camera(graph, x=width, y=height, scale_x=render.pixel_aspect_x,
                                          scale_y=render.pixel_aspect_y))
    ortho = view.view_perspective == "ORTHO"
    back = Matrix.Translation((0.0, 0.0, 0.0 if ortho else view.view_distance))
    seen = (Matrix.Translation(view.view_location) @ view.view_rotation.to_matrix().to_4x4() @ back).inverted()
    k = space.lens / SENSOR / (view.view_distance if ortho else 1.0)
    x, y = k * max(width, height) / width, k * max(width, height) / height
    near, far = space.clip_start, space.clip_end
    if ortho:  # from half the far distance behind the view's centre to half of it in front
        return seen, Matrix(((x, 0, 0, 0), (0, y, 0, 0), (0, 0, -2 / far, 0), (0, 0, 0, 1)))
    return seen, Matrix(((x, 0, 0, 0), (0, y, 0, 0),
                         (0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)), (0, 0, -1, 0)))


def draw(area, region, max_size, target):
    """Draw the 3D viewport `area` (`region`: the one its region_3d belongs to) and save it at `target` as PNG.
    Returns notes on what differs from a window's picture."""
    space, shading, notes = area.spaces.active, area.spaces.active.shading, []
    try:
        gpu.init()  # does nothing when it already ran
    except SystemError as e:
        raise ToolError("failed", f"Blender runs in background mode and cannot draw on this computer's GPU: {e}") from e
    bpy.context.view_layer.update()  # draw_view3d does not evaluate the scene
    width, height = _size(space, area, max_size)
    seen, projection = _matrices(space, width, height)
    kept = shading.type
    if kept == "RENDERED" and bpy.context.scene.render.engine not in WINDOWLESS:
        notes.append(f"Rendered shading with {bpy.context.scene.render.engine} needs a window: drawn as MATERIAL; "
                     "render_image shows the render")
        shading.type = "MATERIAL"
    buffer = gpu.types.GPUOffScreen(width, height)
    try:
        buffer.draw_view3d(bpy.context.scene, bpy.context.view_layer, space, region, seen, projection,
                           do_color_management=True)
        pixels = np.asarray(buffer.texture_color.read())  # rows bottom-up, as imbuf has them
    finally:
        buffer.free()
        if shading.type != kept:
            shading.type = kept
    picture = imbuf.new((width, height))
    try:
        with picture.with_buffer(write=True) as rows:
            np.asarray(rows)[...] = pixels
        picture.file_type = "PNG"
        imbuf.write(picture, filepath=target)
    finally:
        picture.free()
    return notes
