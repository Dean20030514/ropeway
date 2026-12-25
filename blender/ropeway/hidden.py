# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""What Daz Studio does not show stays hidden in Blender (root plan item 97, spec/FORMAT.md "Hidden things"): objects and
lights by Blender's own eye and render switches, parts of a body by a modifier that leaves their faces out. Only a whole
import does it: what the user shows or hides afterwards is theirs."""

import bpy

from . import importer, shading
from .language import some

MODIFIER = "Daz Hidden Parts"
FACES = "dbb_hidden_faces"  # face attributes: left out everywhere,
RENDER_FACES = "dbb_hidden_faces_render"  # and in renders only


def _modifier(obj):
    """Leaves out the faces the two attributes mark, after everything else has worked with the whole mesh."""
    ng = bpy.data.node_groups.new(f"{MODIFIER} ({obj.name})", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    nodes, links = ng.nodes, ng.links
    g_in, g_out = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    render_only = nodes.new("GeometryNodeSwitch")
    render_only.input_type = "BOOLEAN"
    links.new(nodes.new("GeometryNodeIsViewport").outputs[0], render_only.inputs["Switch"])
    links.new(shading.named_attribute(nodes, RENDER_FACES, "BOOLEAN"), render_only.inputs["False"])
    either = nodes.new("FunctionNodeBooleanMath")
    either.operation = "OR"
    links.new(shading.named_attribute(nodes, FACES, "BOOLEAN"), either.inputs[0])
    links.new(render_only.outputs[0], either.inputs[1])
    drop = nodes.new("GeometryNodeDeleteGeometry")
    drop.domain = "FACE"
    drop.mode = "EDGE_FACE"  # every vertex keeps its index
    links.new(g_in.outputs[0], drop.inputs["Geometry"])
    links.new(either.outputs[0], drop.inputs["Selection"])
    links.new(drop.outputs[0], g_out.inputs[0])
    for i, n in enumerate(nodes):
        n.location = (200.0 * i, 0.0)
    obj.modifiers.new(MODIFIER, "NODES").node_group = ng


def has_parts(obj):
    return any(m.type == "NODES" and m.name.startswith(MODIFIER) for m in obj.modifiers)


def parts(ordered, objects, made, grafts, surfaces, report):
    """Leaves out what the package's objects have as hidden faces; a geograft's on the mesh it is welded into. `surfaces`:
    ids of the objects strands are bound to, which need every face."""
    wanted = {}  # the mesh that draws them -> [(record, faces, faces in renders only)]
    for rec in ordered:
        always, render = list(rec.get("hidden_faces") or []), list(rec.get("hidden_faces_render") or [])
        rid = rec["id"]
        if rid in grafts:  # drawn as part of its figure: Blender does not look at its own switches
            every = range(len(rec["mesh"]["faces"]))
            if rec.get("hidden_viewport"):
                always, render = every, []
            elif rec.get("hidden_render"):
                shown = set(always)
                render = [i for i in every if i not in shown]
            while rid in grafts:
                rid = objects[rid]["conform_target"]
        if always or render:
            wanted.setdefault(rid, []).append((rec, always, render))
    for rid, rows in wanted.items():
        if rid in surfaces:
            report.warn(f"{made[rid].name}: the parts hidden in Daz Studio are shown, strands grow on it")
            continue
        for rec, always, render in rows:
            me = made[rec["id"]].data
            for name, faces in ((FACES, always), (RENDER_FACES, render)):
                marks = [False] * len(me.polygons)
                for i in faces:
                    marks[i] = True
                importer._set_attribute(me, name, "BOOLEAN", "FACE", marks)
            if rec["id"] == rid:
                report.warn(f"{rec['label']}: {len(always) + len(render)} faces hidden, as in Daz Studio")
        _modifier(made[rid])


def _flags(rec):
    return bool(rec.get("hidden_viewport")), bool(rec.get("hidden_render"))


def _hide(context, obj, viewport, render, shown):
    if render:
        obj.hide_render = True
    if viewport and obj not in shown and obj.name in context.view_layer.objects:
        obj.hide_set(True)
    elif viewport:  # the eye does not hide it in the collection instances that show it (groups.py), nor is there one
        obj.hide_viewport = True  # where its collection is switched off


def things(context, ordered, made, rigs, lights, made_lights, instances, copied, shown, report):
    """Hides the objects and lights Daz Studio does not show. `rigs`: root figure id -> armature made by this import,
    hidden with its figure; `lights`: the Light records, `made_lights` their objects; the rest: what
    groups.add_instances returned."""
    rows = [(rec, [made[rec["id"]]] + [r for r in [rigs.get(rec["id"])] if r is not None]) for rec in ordered
            if rec["id"] in made]
    rows += [(rec, made_lights.get(rec["id"], [])) for rec in lights] + instances
    said = {(True, True): [], (True, False): [], (False, True): []}  # in the viewport, in renders
    for rec, objs in rows:
        flags = _flags(rec)
        if flags in said:
            said[flags].append(rec["label"])
            for obj in objs:
                _hide(context, obj, *flags, shown)
    for rec, obj in copied:
        _hide(context, obj, *_flags(rec), shown)
    both, viewport, render = said.values()
    if both:
        report.warn(f"{len(both)} hidden, as in Daz Studio: {some(both, 5)}")
    if viewport:
        report.warn(f"{len(viewport)} hidden in the viewport, as in Daz Studio: {some(viewport, 5)}")
    if render:
        report.warn(f"{len(render)} hidden in renders, as in Daz Studio: {some(render, 5)}")
