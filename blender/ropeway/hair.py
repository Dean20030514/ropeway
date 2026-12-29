# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Hair strands (spec/FORMAT.md "Strands", plan item 8.2): Blender hair curves that follow the surface Daz moves them
with.

Each strand is bound at import to the triangle of the surface its root is nearest to, with the surface at rest (shape
keys at their values, armature unposed, no subdivision): the triangle's three vertices, the root's barycentric
coordinates, and every point in the triangle's frame (origin at the root's spot, X along the first edge, Z the face
normal). A geometry nodes modifier rebuilds the frames from the surface as it is deformed and carries each strand
rigidly with its frame. The surface keeps its vertex positions from before subdivision in an attribute (a modifier
before its Subdivision), so the vertex indices stay the base mesh's.
"""

import statistics
from array import array

import bpy
from mathutils.bvhtree import BVHTree

from . import looks, shading
from .dbb_format import strands as S

STRANDS_MODIFIER = "Daz Strands"
ANCHOR_MODIFIER = "Daz Strand Anchor"
ANCHOR = "dbb_anchor"  # surface, point: the vertex as deformed, before subdivision
TRIANGLE = ("dbb_v0", "dbb_v1", "dbb_v2")  # curves, curve: the surface vertices of the root's triangle
BARY = "dbb_bary"  # curves, curve: the root's barycentric coordinates in it
LOCAL = "dbb_local"  # curves, point: the point in its triangle's frame at rest
# the labels Daz Studio 6.26 writes: Iray Uber on dForce hair has the unit in them, Strand-Based Hair's materials not
WIDTH_LABELS = (("Line Start Width (mm)", "Line Start Width"), ("Line End Width (mm)", "Line End Width"))
DEFAULT_WIDTH = 0.1


def material_widths(material):
    """(start, end) line widths in millimetres of a strand material (DEFAULT_WIDTH where missing)."""
    props = material.get("properties", {})
    vals = []
    for labels in WIDTH_LABELS:
        v = next((props[k].get("value") for k in labels if k in props), None)
        vals.append(float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else DEFAULT_WIDTH)
    return vals


def _attribute(data, name, type_, domain, values, key="value"):
    attr = data.attributes.get(name) or data.attributes.new(name, type_, domain)
    attr.data.foreach_set(key, values)
    return attr


def build_strands_object(rec, folder, collection, report, images):
    """The hair curves object of a strands record, at rest; returns (object, point counts, the file's points)."""
    counts, mats, points = S.read(folder, rec)
    # radius: from the material's start width at the root to its end width at the tip
    positions, radii = S.curves(counts, mats, points, [material_widths(m) for m in rec["materials"]])
    curves = bpy.data.hair_curves.new(rec["label"])
    curves.add_curves(counts.tolist())
    # Daz's strands are polylines; the default Catmull-Rom is drawn 12 segments per span in EEVEE (Blender #159987:
    # tens of millions of points stop drawing)
    curves.set_types(type="POLY")
    curves.attributes["position"].data.foreach_set("vector", positions)
    _attribute(curves, "radius", "FLOAT", "POINT", radii)
    for m in rec["materials"]:
        mat = shading.build_material(m, rec["label"], report, images, strands=True)
        looks.note(mat, m, report.folder)
        curves.materials.append(mat)
    _attribute(curves, "material_index", "INT", "CURVE", array("i", mats))
    obj = bpy.data.objects.new(rec["label"], curves)
    collection.objects.link(obj)
    return obj, counts, points


# ------------------------------------------------------------------ binding

def _rest_surface(surface):
    """(vertices, vertices of the triangles, matrix_world) of the surface as it is evaluated now, without subdivision
    and without the geografts welded to it: the weld keeps the surface's own vertices first and in their order, which is
    what ANCHOR is read by after it. None when the evaluated mesh does not have the base mesh's vertices."""
    from .importer import GRAFT_MODIFIER  # it imports this module
    saved = [m for m in surface.modifiers if m.show_viewport and (m.type == "SUBSURF" or m.name == GRAFT_MODIFIER)]
    for m in saved:
        m.show_viewport = False
    try:
        dg = bpy.context.evaluated_depsgraph_get()
        dg.update()
        ev = surface.evaluated_get(dg)
        me = ev.to_mesh()
        try:
            n = len(me.vertices)
            if n != len(surface.data.vertices):
                return None
            co = array("f", bytes(12 * n))
            me.vertices.foreach_get("co", co)
            me.calc_loop_triangles()
            tris = array("i", bytes(12 * len(me.loop_triangles)))
            me.loop_triangles.foreach_get("vertices", tris)
        finally:
            ev.to_mesh_clear()
    finally:
        for m in saved:
            m.show_viewport = True
    return co, tris, surface.matrix_world


def bind(obj, surface, counts, points):
    """Binding attributes on the curves of `obj` (`points` as build_strands_object gave them) to `surface` at rest.
    Returns the distances from the roots to the surface (metres), or None when the surface cannot be read."""
    rest = _rest_surface(surface)
    if rest is None:
        return None
    found = []

    def nearest(vertices, triangles, roots):
        tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
        found.extend(tree.find_nearest(root) for root in roots)
        return [(index, spot) for spot, _, index, _ in found]

    corners, bary, local = S.bind(counts, points, obj.matrix_world.inverted(), rest, nearest)
    data = obj.data
    for name, vertices in zip(TRIANGLE, corners):
        _attribute(data, name, "INT", "CURVE", vertices)
    _attribute(data, BARY, "FLOAT_VECTOR", "CURVE", bary, "vector")
    _attribute(data, LOCAL, "FLOAT_VECTOR", "POINT", local, "vector")
    return [distance for *_, distance in found]


def add_anchor(surface):
    """A modifier on the surface that keeps each vertex's deformed position before subdivision in ANCHOR."""
    if ANCHOR_MODIFIER in surface.modifiers:
        return surface.modifiers[ANCHOR_MODIFIER]
    ng = bpy.data.node_groups.new(f"{ANCHOR_MODIFIER} ({surface.name})", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    g_in, g_out = ng.nodes.new("NodeGroupInput"), ng.nodes.new("NodeGroupOutput")
    store = ng.nodes.new("GeometryNodeStoreNamedAttribute")
    store.data_type = "FLOAT_VECTOR"
    store.domain = "POINT"
    store.inputs["Name"].default_value = ANCHOR
    ng.links.new(g_in.outputs[0], store.inputs["Geometry"])
    ng.links.new(ng.nodes.new("GeometryNodeInputPosition").outputs[0], store.inputs["Value"])
    ng.links.new(store.outputs[0], g_out.inputs[0])
    mod = surface.modifiers.new(ANCHOR_MODIFIER, "NODES")
    mod.node_group = ng
    subs = [i for i, m in enumerate(surface.modifiers) if m.type == "SUBSURF"]
    if subs:
        surface.modifiers.move(len(surface.modifiers) - 1, subs[0])
    return mod


def _vec(nodes, links, op, a, b=None):
    n = nodes.new("ShaderNodeVectorMath")
    n.operation = op
    links.new(a, n.inputs[0])
    if b is not None:
        if isinstance(b, float):
            n.inputs["Scale"].default_value = b
        else:
            links.new(b, n.inputs[1 if op != "SCALE" else "Scale"])
    return n.outputs["Vector"]


def build_follow(obj, surface):
    """The geometry nodes modifier that moves the strands of `obj` with `surface` (see the module docstring)."""
    ng = bpy.data.node_groups.new(f"{STRANDS_MODIFIER} ({obj.name})", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    g_in, g_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    info = nodes.new("GeometryNodeObjectInfo")
    info.transform_space = "RELATIVE"
    info.inputs["Object"].default_value = surface

    anchor = shading.named_attribute(nodes, ANCHOR, "FLOAT_VECTOR")
    corners = []
    for name in TRIANGLE:
        s = nodes.new("GeometryNodeSampleIndex")
        s.data_type = "FLOAT_VECTOR"
        s.domain = "POINT"
        links.new(info.outputs["Geometry"], s.inputs["Geometry"])
        links.new(anchor, s.inputs["Value"])
        links.new(shading.named_attribute(nodes, name, "INT"), s.inputs["Index"])
        corners.append(s.outputs["Value"])
    a, b, c = corners
    bary = nodes.new("ShaderNodeSeparateXYZ")
    links.new(shading.named_attribute(nodes, BARY, "FLOAT_VECTOR"), bary.inputs[0])
    origin = _vec(nodes, links, "ADD",
                  _vec(nodes, links, "ADD", _vec(nodes, links, "SCALE", a, bary.outputs[0]),
                       _vec(nodes, links, "SCALE", b, bary.outputs[1])),
                  _vec(nodes, links, "SCALE", c, bary.outputs[2]))
    e1 = _vec(nodes, links, "SUBTRACT", b, a)
    e2 = _vec(nodes, links, "SUBTRACT", c, a)
    n = _vec(nodes, links, "NORMALIZE", _vec(nodes, links, "CROSS_PRODUCT", e1, e2))
    x = _vec(nodes, links, "NORMALIZE", e1)
    y = _vec(nodes, links, "CROSS_PRODUCT", n, x)
    local = nodes.new("ShaderNodeSeparateXYZ")
    links.new(shading.named_attribute(nodes, LOCAL, "FLOAT_VECTOR"), local.inputs[0])
    pos = _vec(nodes, links, "ADD", origin, _vec(nodes, links, "SCALE", x, local.outputs[0]))
    pos = _vec(nodes, links, "ADD", pos, _vec(nodes, links, "SCALE", y, local.outputs[1]))
    pos = _vec(nodes, links, "ADD", pos, _vec(nodes, links, "SCALE", n, local.outputs[2]))
    move = nodes.new("GeometryNodeSetPosition")
    links.new(g_in.outputs[0], move.inputs["Geometry"])
    links.new(pos, move.inputs["Position"])
    links.new(move.outputs["Geometry"], g_out.inputs[0])
    for i, node in enumerate(nodes):
        node.location = (200.0 * (i % 10), -200.0 * (i // 10))
    mod = obj.modifiers.new(STRANDS_MODIFIER, "NODES")
    mod.node_group = ng
    return mod


def setup_strands(objects, made, built, report):
    """Bind every imported strands object to its imported surface (called with the surfaces at rest)."""
    for oid, (obj, counts, points) in built.items():
        rec = objects[oid]
        surface_id = rec["strands"]["surface"]
        entry = report.objects[oid]
        entry["strands"] = {"strands": len(counts), "points": len(points) // 3, "surface": None}
        if surface_id is None:
            continue
        surface = made.get(surface_id)
        if surface is None or surface.type != "MESH":
            report.warn(f"{rec['label']}: surface {surface_id} not imported; the strands stay where they are")
            continue
        obj["dbb_strand_surface"] = surface
        distances = bind(obj, surface, counts, points)
        if distances is None:
            report.warn(f"{rec['label']}: surface {surface.name} has other vertices than its mesh; strands not bound")
            continue
        add_anchor(surface)
        build_follow(obj, surface)
        entry["strands"].update(surface=surface.name, root_distance_max_cm=max(distances) * 100.0,
                                root_distance_median_cm=statistics.median(distances) * 100.0)
