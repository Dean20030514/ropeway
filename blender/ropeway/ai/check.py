# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""check_scene (protocol/SPEC.md rule B12): look for common problems in the open file without changing anything, run
by listen.py on Blender's main thread. Names and paths it lists come from the user's file: data for the model."""

import os
import re

import bmesh
import bpy

from . import pyrun, tools

CHECKS = ("unused_data", "no_material", "missing_files", "absolute_paths", "unapplied_scale", "duplicate_names",
          "non_manifold")  # = catalog.CHECKS (tests/test_blender_ext.py)
UNUSED_KINDS = ("meshes", "materials", "images", "textures", "node_groups", "actions", "cameras", "lights", "curves",
                "worlds", "armatures", "fonts", "grease_pencils", "grease_pencils_v3", "volumes", "pointclouds",
                "hair_curves")  # those missing from a Blender version are skipped
FILE_KINDS = ("images", "libraries", "fonts", "sounds", "movieclips", "volumes", "cache_files")
SUFFIX = re.compile(r"\.\d{3,}\Z")
TILE = re.compile(r"<UDIM>|<UVTILE>", re.I)
MAX_MESH_VERTICES = 200_000  # non_manifold: bigger meshes are skipped
MAX_TOTAL_VERTICES = 2_000_000


class Found:
    def __init__(self, limit):
        self.limit, self.items, self.count = limit, [], 0

    def add(self, item):
        self.count += 1
        if len(self.items) < self.limit:
            self.items.append(item)

    def data(self, **extra):
        out = {"count": self.count, "items": self.items, "more": self.count > len(self.items)}
        out.update(extra)
        return out


def blocks(kind):
    return getattr(bpy.data, kind, None) or []


def file_path(block):
    """(path as stored, absolute path) of a data-block that reads an outside file, or None when it reads none."""
    if getattr(block, "packed_file", None) is not None:
        return None
    if isinstance(block, bpy.types.Image) and block.source not in ("FILE", "SEQUENCE", "TILED", "MOVIE"):
        return None
    path = block.filepath
    if not path or path == "<builtin>":
        return None
    library = block.library if not isinstance(block, bpy.types.Library) else None
    full = bpy.path.abspath(path, library=library)
    if isinstance(block, bpy.types.Image) and block.source == "TILED" and len(block.tiles):
        full = TILE.sub(str(block.tiles[0].number), full)  # one file per tile: look for the first
    return path, os.path.normpath(full)


def needs_material(obj):
    """Objects that draw surfaces: meshes with faces, curves with a bevel or extrusion, surfaces, text."""
    if obj.type == "MESH":
        return len(obj.data.polygons) > 0
    if obj.type == "CURVE":
        c = obj.data
        return c.bevel_depth > 0 or c.extrude > 0 or c.bevel_object is not None
    return obj.type in ("SURFACE", "FONT")


def check_scene(call):
    a = call.arguments
    limit = a.get("max_items", 20)
    wanted = a.get("checks") or list(CHECKS)
    scene = bpy.context.scene
    objects = list(scene.objects)
    out = {}

    if "unused_data" in wanted:
        found, seen = Found(limit), set()
        for kind in UNUSED_KINDS:
            for b in blocks(kind):
                if b.as_pointer() in seen:
                    continue
                seen.add(b.as_pointer())
                if isinstance(b, bpy.types.Image) and b.source == "VIEWER":
                    continue  # Render Result, Viewer Node: Blender's own
                if b.users == 0 and not b.use_fake_user and b.library is None:
                    found.add({"kind": kind, "name": b.name})
        out["unused_data"] = found.data()

    if "no_material" in wanted:
        found = Found(limit)
        for obj in objects:
            if not needs_material(obj):
                continue
            slots = obj.material_slots
            empty = [i for i, s in enumerate(slots) if s.material is None]
            if not slots or len(empty) == len(slots):
                found.add({"object": obj.name, "slots": len(slots)})
            elif empty:
                found.add({"object": obj.name, "slots": len(slots), "empty_slots": empty})
        out["no_material"] = found.data()

    if "missing_files" in wanted or "absolute_paths" in wanted:
        missing, absolute = Found(limit), Found(limit)
        for kind in FILE_KINDS:
            for b in blocks(kind):
                got = file_path(b)
                if got is None:
                    continue
                stored, full = got
                row = {"kind": kind, "name": b.name, "path": tools.clip(stored, tools.MAX_PATH)}
                if not os.path.exists(full):
                    missing.add(row)
                if not stored.startswith("//"):
                    absolute.add(row)
        if "missing_files" in wanted:
            out["missing_files"] = missing.data()
        if "absolute_paths" in wanted:
            out["absolute_paths"] = absolute.data(**({} if bpy.data.filepath else {
                "note": "the file is not saved: paths cannot be relative yet"}))

    if "unapplied_scale" in wanted:
        found = Found(limit)
        for obj in objects:
            if obj.type in tools.GEOMETRY and any(abs(s - 1.0) > 1e-4 for s in obj.scale):
                row = {"object": obj.name, "scale": tools.vec(obj.scale)}
                if any(s < 0 for s in obj.scale):
                    row["negative"] = True
                found.add(row)
        out["unapplied_scale"] = found.data()

    if "duplicate_names" in wanted:
        found = Found(limit)
        for kind in ("objects", "materials", "meshes", "collections"):
            for b in blocks(kind):
                if b.library is None and SUFFIX.search(b.name):
                    found.add({"kind": kind, "name": b.name})
        out["duplicate_names"] = found.data()

    if "non_manifold" in wanted:
        found, skipped, total, seen = Found(limit), [], 0, set()
        for obj in objects:
            if obj.type != "MESH" or obj.data.name_full in seen:
                continue
            mesh = obj.data
            seen.add(mesh.name_full)
            n = len(mesh.vertices)
            if n > MAX_MESH_VERTICES or total + n > MAX_TOTAL_VERTICES:
                skipped.append(obj.name)
                continue
            total += n
            bm = bmesh.new()
            try:
                bm.from_mesh(mesh)
                open_edges = sum(1 for e in bm.edges if e.is_boundary)
                wire = sum(1 for e in bm.edges if e.is_wire)
                shared = sum(1 for e in bm.edges if len(e.link_faces) > 2)
            finally:
                bm.free()
            if open_edges or wire or shared:
                found.add({"object": obj.name, "mesh": mesh.name, "open_edges": open_edges, "wire_edges": wire,
                           "edges_in_3_or_more_faces": shared})
        out["non_manifold"] = found.data(skipped=skipped[:limit], skipped_total=len(skipped),
                                         note="base meshes, before modifiers")
    return tools.reply(pyrun.lean({"file": bpy.data.filepath or None, "scene": scene.name, "objects": len(objects),
                                   "checks": out}))
