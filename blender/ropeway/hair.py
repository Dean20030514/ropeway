# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""Hair strands (format/SPEC.md "Strands", plan item 8.2): Blender hair curves that follow the surface Daz moves them
with.

Each strand is bound at import to the triangle of the surface its root is nearest to, with the surface at rest (shape
keys at their values, armature unposed, no subdivision): the triangle's three vertices, the root's barycentric
coordinates, and every point in the triangle's frame (origin at the root's spot, X along the first edge, Z the face
normal). A geometry nodes modifier rebuilds the frames from the surface as it is deformed and carries each strand
rigidly with its frame. The surface keeps its vertex positions from before subdivision in an attribute (a modifier
before its Subdivision), so the vertex indices stay the base mesh's.
"""

import numpy as np

import bpy
from mathutils.bvhtree import BVHTree

from . import shading
from .dbb_format import axes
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
LINE_WIDTH_TO_M = 0.001  # Daz line widths are in millimetres
EPS = 1e-12


def _np_points(points):
    """Daz cm (flat float32 array) -> Blender metres, n x 3 float64."""
    p = np.frombuffer(points, dtype=np.float32).astype(np.float64).reshape(-1, 3)
    return np.stack([p[:, 0], -p[:, 2], p[:, 1]], axis=1) * axes.DAZ_TO_BLENDER_SCALE


def material_widths(material):
    """(start, end) line widths in millimetres of a strand material (DEFAULT_WIDTH where missing)."""
    props = material.get("properties", {})
    vals = []
    for labels in WIDTH_LABELS:
        v = next((props[k].get("value") for k in labels if k in props), None)
        vals.append(float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 else DEFAULT_WIDTH)
    return vals


def _widths(rec):
    return [material_widths(m) for m in rec["materials"]]


def _attribute(data, name, type_, domain, values, key="value"):
    attr = data.attributes.get(name) or data.attributes.new(name, type_, domain)
    attr.data.foreach_set(key, values)
    return attr


def build_strands_object(rec, folder, collection, report, images):
    """The hair curves object of a strands record, at rest; returns (object, counts, points n x 3 in metres)."""
    counts_a, mats_a, points_a = S.read(folder, rec)
    counts = np.frombuffer(counts_a, dtype=np.uint32).astype(np.int64)
    mats = np.frombuffer(mats_a, dtype=np.uint32).astype(np.int32)
    pts = _np_points(points_a)
    curves = bpy.data.hair_curves.new(rec["label"])
    curves.add_curves(counts.tolist())
    # Daz's strands are polylines; the default Catmull-Rom is drawn 12 segments per span in EEVEE (Blender #159987:
    # tens of millions of points stop drawing)
    curves.set_types(type="POLY")
    curves.attributes["position"].data.foreach_set("vector", pts.astype(np.float32).ravel())
    # radius: from the material's start width at the root to its end width at the tip
    widths = np.array(_widths(rec), dtype=np.float64)
    rep = np.repeat(np.arange(len(counts)), counts)
    starts = np.cumsum(counts) - counts
    t = (np.arange(len(pts)) - starts[rep]) / np.maximum(1, counts[rep] - 1)
    w = widths[mats[rep], 0] * (1.0 - t) + widths[mats[rep], 1] * t
    _attribute(curves, "radius", "FLOAT", "POINT", (0.5 * w * LINE_WIDTH_TO_M).astype(np.float32))
    for m in rec["materials"]:
        curves.materials.append(shading.build_material(m, rec["label"], report, images, strands=True))
    _attribute(curves, "material_index", "INT", "CURVE", mats)
    obj = bpy.data.objects.new(rec["label"], curves)
    collection.objects.link(obj)
    return obj, counts, pts


# ------------------------------------------------------------------ binding

def _rest_surface(surface):
    """(vertices n x 3 in world space, triangles m x 3) of the surface as it is evaluated now, without subdivision;
    None when the evaluated mesh does not have the base mesh's vertices."""
    saved = [m for m in surface.modifiers if m.type == "SUBSURF" and m.show_viewport]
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
            co = np.empty(n * 3, dtype=np.float32)
            me.vertices.foreach_get("co", co)
            me.calc_loop_triangles()
            tris = np.empty(len(me.loop_triangles) * 3, dtype=np.int32)
            me.loop_triangles.foreach_get("vertices", tris)
        finally:
            ev.to_mesh_clear()
    finally:
        for m in saved:
            m.show_viewport = True
    mw = np.array(surface.matrix_world, dtype=np.float64)
    co = co.astype(np.float64).reshape(-1, 3) @ mw[:3, :3].T + mw[:3, 3]
    return co, tris.reshape(-1, 3)


def frames(a, b, c):
    """Unit frames (x, y, n) of triangles a, b, c (k x 3 each): x along a->b, n the face normal."""
    e1, e2 = b - a, c - a
    n = np.cross(e1, e2)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), EPS)
    x = e1 / np.maximum(np.linalg.norm(e1, axis=1, keepdims=True), EPS)
    return x, np.cross(n, x), n


def barycentric(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.where(np.abs(d00 * d11 - d01 * d01) < EPS, EPS, d00 * d11 - d01 * d01)
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return np.stack([1.0 - v - w, v, w], axis=1)


def bind(obj, surface, counts, pts):
    """Binding attributes on the curves of `obj` (points `pts`, world space at rest) to `surface` at rest. Returns the
    distances from the roots to the surface (metres), or None when the surface cannot be read."""
    rest = _rest_surface(surface)
    if rest is None:
        return None
    co, tris = rest
    inv = np.array(obj.matrix_world.inverted(), dtype=np.float64)
    co = co @ inv[:3, :3].T + inv[:3, 3]
    local_pts = pts @ inv[:3, :3].T + inv[:3, 3]
    starts = np.cumsum(counts) - counts
    roots = local_pts[starts]
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    tri_index = np.empty(len(roots), dtype=np.int64)
    spot = np.empty_like(roots)
    dist = np.empty(len(roots))
    for i, r in enumerate(roots):
        loc, _, idx, d = tree.find_nearest(r)
        tri_index[i], spot[i], dist[i] = idx, loc, d
    v = tris[tri_index]
    a, b, c = co[v[:, 0]], co[v[:, 1]], co[v[:, 2]]
    bary = barycentric(spot, a, b, c)
    x, y, n = frames(a, b, c)
    origin = bary[:, :1] * a + bary[:, 1:2] * b + bary[:, 2:3] * c
    rep = np.repeat(np.arange(len(counts)), counts)
    d = local_pts - origin[rep]
    local = np.stack([(d * x[rep]).sum(1), (d * y[rep]).sum(1), (d * n[rep]).sum(1)], axis=1)
    data = obj.data
    for k, name in enumerate(TRIANGLE):
        _attribute(data, name, "INT", "CURVE", v[:, k].astype(np.int32))
    _attribute(data, BARY, "FLOAT_VECTOR", "CURVE", bary.astype(np.float32).ravel(), "vector")
    _attribute(data, LOCAL, "FLOAT_VECTOR", "POINT", local.astype(np.float32).ravel(), "vector")
    return dist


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

    def named(name, data_type):
        n = nodes.new("GeometryNodeInputNamedAttribute")
        n.data_type = data_type
        n.inputs["Name"].default_value = name
        return n.outputs["Attribute"]

    anchor = named(ANCHOR, "FLOAT_VECTOR")
    corners = []
    for name in TRIANGLE:
        s = nodes.new("GeometryNodeSampleIndex")
        s.data_type = "FLOAT_VECTOR"
        s.domain = "POINT"
        links.new(info.outputs["Geometry"], s.inputs["Geometry"])
        links.new(anchor, s.inputs["Value"])
        links.new(named(name, "INT"), s.inputs["Index"])
        corners.append(s.outputs["Value"])
    a, b, c = corners
    bary = nodes.new("ShaderNodeSeparateXYZ")
    links.new(named(BARY, "FLOAT_VECTOR"), bary.inputs[0])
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
    links.new(named(LOCAL, "FLOAT_VECTOR"), local.inputs[0])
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
    for oid, (obj, counts, pts) in built.items():
        rec = objects[oid]
        surface_id = rec["strands"]["surface"]
        entry = report.objects[oid]
        entry["strands"] = {"strands": int(len(counts)), "points": int(len(pts)), "surface": None}
        if surface_id is None:
            continue
        surface = made.get(surface_id)
        if surface is None or surface.type != "MESH":
            report.warn(f"{rec['label']}: surface {surface_id} not imported; the strands stay where they are")
            continue
        add_anchor(surface)
        dist = bind(obj, surface, counts, pts)
        if dist is None:
            report.warn(f"{rec['label']}: surface {surface.name} has other vertices than its mesh; strands not bound")
            continue
        build_follow(obj, surface)
        obj["dbb_strand_surface"] = surface
        entry["strands"].update(surface=surface.name, root_distance_max_cm=float(dist.max()) * 100.0,
                                root_distance_median_cm=float(np.median(dist)) * 100.0)
