# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""edit_shader (spec/SERVER.md rule B21): read or patch a material's shader nodes, run by listen.py on Blender's main
thread inside the context override of B2.

Without ops the tool only reads. With ops, every op is first tried on a copy of the material (`Material.copy()`,
whose node tree keeps the node names); only when all of them work there are they made on the material itself, and
the copy is removed either way. Images an op names are loaded before either run (`check_existing`, so a file is
loaded once) and removed again when the call fails. Removed nodes stay in the tree, unlinked, until every op has
worked, so a failure on the material itself can still put everything back.
"""

import os

import bpy

from . import ToolError, edit, modifiers, tools, values

vec, clip, invalid = tools.vec, tools.clip, tools.invalid

OPS = ("add", "remove", "set_input", "set_property", "link", "unlink")  # = spec/tools-blender.json
MAX_OPS = 64  # = spec/tools-blender.json
KEYS = {"add": ("node", "type"), "remove": ("node",), "set_input": ("node", "socket", "value"),
        "set_property": ("node", "property", "value"), "link": ("from", "to"), "unlink": ("from", "to")}
REQUIRED = {"add": ("node", "type"), "remove": ("node",), "set_input": ("node", "socket", "value"),
            "set_property": ("node", "property", "value"), "link": ("from", "to"), "unlink": ()}
# B21: the nodes add makes (Blender 5.2 and 5.3's Add menu has them all: tests/test_blender_ext.py). Not node groups,
# scripts (OSL), IES files, or the outputs of worlds, lights and AOVs.
NODES = (
    "ShaderNodeBsdfPrincipled", "ShaderNodeBsdfDiffuse", "ShaderNodeBsdfGlossy", "ShaderNodeBsdfGlass",
    "ShaderNodeBsdfMetallic", "ShaderNodeBsdfRefraction", "ShaderNodeBsdfSheen", "ShaderNodeBsdfTranslucent",
    "ShaderNodeBsdfTransparent", "ShaderNodeSubsurfaceScattering", "ShaderNodeEmission", "ShaderNodeMixShader",
    "ShaderNodeAddShader",
    "ShaderNodeTexImage", "ShaderNodeTexNoise", "ShaderNodeTexVoronoi", "ShaderNodeTexWave", "ShaderNodeTexGradient",
    "ShaderNodeTexChecker",
    "ShaderNodeMix", "ShaderNodeInvert", "ShaderNodeHueSaturation", "ShaderNodeRGBToBW", "ShaderNodeSeparateColor",
    "ShaderNodeCombineColor", "ShaderNodeValToRGB",
    "ShaderNodeMapping", "ShaderNodeNormalMap", "ShaderNodeBump", "ShaderNodeDisplacement", "ShaderNodeVectorMath",
    "ShaderNodeSeparateXYZ", "ShaderNodeCombineXYZ",
    "ShaderNodeMath", "ShaderNodeMapRange", "ShaderNodeClamp",
    "ShaderNodeTexCoord", "ShaderNodeUVMap", "ShaderNodeRGB", "ShaderNodeValue", "ShaderNodeAttribute",
    "ShaderNodeFresnel", "ShaderNodeLayerWeight", "ShaderNodeNewGeometry",
    "ShaderNodeOutputMaterial",
)
NO_PROPERTIES = ("ShaderNodeScript",)  # an OSL script's code (bytecode is a plain string) is not set here
CLOSURES = ("SHADER", "CLOSURE")
COLOR = "Color"  # an image texture's output that the image's colour space applies to (Alpha is a plain number)
NUMBERS = ("VALUE", "INT", "BOOLEAN", "VECTOR", "ROTATION")  # inputs a picture's colours are numbers for
CHANNELS = ("ShaderNodeNormalMap", "ShaderNodeSeparateColor", "ShaderNodeRGBToBW")  # take a colour as its numbers
MAX_NODES = 200  # listed
MAX_LINKS = 500
NO_VALUE = object()


# ---------------------------------------------------------------- reading (B21)

def enabled(socket):
    return getattr(socket, "enabled", True)


def socket_key(socket, sockets):
    """How results name a socket: its name when no other available socket of that side has it, else its identifier
    (ops take both)."""
    same = [s for s in sockets if enabled(s) and s.name == socket.name]
    return socket.name if len(same) <= 1 else socket.identifier


def socket_value(socket):
    if socket.bl_rna.properties.get("default_value") is None:  # shader sockets take links only
        return NO_VALUE
    return values.plain(socket.default_value)


def shown(node, name):
    value = getattr(node, name)
    if isinstance(value, bpy.types.Image):
        return {"image": value.name, "file": clip(bpy.path.abspath(value.filepath), tools.MAX_PATH)}
    return values.plain(value)


def node_properties(node):
    """The node's own settings (an operation, a blend type, an image), not those every node has."""
    common = {p.identifier for p in bpy.types.Node.bl_rna.properties}
    out = {}
    for p in node.bl_rna.properties:
        if p.identifier in common:
            continue
        if p.type in values.VALUE_TYPES:
            out[p.identifier] = shown(node, p.identifier)
        elif p.type == "POINTER":
            value = getattr(node, p.identifier)
            if isinstance(value, bpy.types.ID) or (value is None and p.identifier == "image"):
                out[p.identifier] = None if value is None else shown(node, p.identifier)
    return out


def node_row(node):
    row = {"name": node.name, "type": node.bl_idname, "location": vec(node.location)}
    if node.label:
        row["label"] = clip(node.label)
    inputs = {}
    for socket in node.inputs:
        if socket.is_linked or not enabled(socket):
            continue
        value = socket_value(socket)
        if value is not NO_VALUE:
            inputs[socket_key(socket, node.inputs)] = value
    if inputs:
        row["inputs"] = inputs
    props = node_properties(node)
    if props:
        row["properties"] = props
    return row


def link_row(link):
    row = {"from": [link.from_node.name, socket_key(link.from_socket, link.from_node.outputs)],
           "to": [link.to_node.name, socket_key(link.to_socket, link.to_node.inputs)]}
    if link.is_muted:
        row["muted"] = True
    if not link.is_valid:
        row["valid"] = False
    return row


def surface_note(tree):
    """B21: a warning when the active Material Output has nothing on Surface (the material renders black)."""
    outputs = [n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial"]
    out = next((n for n in outputs if n.is_active_output), outputs[0] if outputs else None)
    if out is None:
        return "the material has no Material Output node: it renders black"
    surface = out.inputs.get("Surface")
    if surface is None or not surface.is_linked:
        return f"nothing is linked to Surface of {out.name!r}: the material renders black"
    return None


def listing(material, users):
    tree = material.node_tree
    nodes, links = list(tree.nodes), list(tree.links)
    out = {"material": material.name, "users": users[:20], "users_total": len(users)}
    if material.library is not None:
        out["library"] = clip(material.library.filepath, tools.MAX_PATH)
    out.update(nodes=[node_row(n) for n in nodes[:MAX_NODES]], nodes_total=len(nodes),
               links=[link_row(k) for k in links[:MAX_LINKS]], links_total=len(links))
    note = surface_note(tree)
    if note:
        out["notes"] = [note]
    return out


# ---------------------------------------------------------------- finding (B21)

def material_users(material):
    """The objects with `material` in a slot."""
    return [o.name for o in bpy.data.objects if any(s.material == material for s in o.material_slots)]


def find_node(tree, name, where, pending):
    """A node by its name (exact, else a unique case-insensitive match); nodes removed by this call are gone."""
    gone = {n.as_pointer() for n in pending}
    nodes = [n for n in tree.nodes if n.as_pointer() not in gone]
    exact = [n for n in nodes if n.name == name]
    if exact:
        return exact[0]
    loose = [n for n in nodes if n.name.casefold() == str(name).casefold()]
    if len(loose) == 1:
        return loose[0]
    if any(n.name == name for n in pending):
        raise invalid(f"{where}: node {name!r} is removed earlier in this call")
    raise invalid(f"{where}: no node named {name!r}" + tools.instead(name, (n.name for n in nodes)))


def find_socket(node, key, outputs, where):
    """A socket of `node` by identifier or name, among those its settings make available."""
    sockets = node.outputs if outputs else node.inputs
    side = "output" if outputs else "input"
    usable = [s for s in sockets if enabled(s)]
    for test in (lambda s: s.identifier == key, lambda s: s.name == key,
                 lambda s: s.name.casefold() == str(key).casefold()):
        found = [s for s in usable if test(s)]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            raise invalid(f"{where}: {node.name!r} has {len(found)} {side}s named {key!r}: give one of their "
                          f"identifiers ({', '.join(s.identifier for s in found)})")
    if any(s.name == key or s.identifier == key for s in sockets):
        raise invalid(f"{where}: {side} {key!r} of {node.name!r} is not available with the node's settings")
    names = ", ".join(socket_key(s, sockets) for s in usable)
    raise invalid(f"{where}: {node.name!r} has no {side} {key!r}; its {side}s: {names}")


# ---------------------------------------------------------------- checking the ops (B21)

def check_ops(ops):
    """B21: each op's shape before anything is tried: a known op with its own keys only and those it needs, a node
    add may make, [node, socket] pairs, and the files set_property image would load. Returns {op index: path}."""
    paths = {}
    for i, op in enumerate(ops):
        where = f"ops[{i}]"
        kind = tools.op_of(where, op, OPS, KEYS, REQUIRED)
        if kind == "unlink" and "from" not in op and "to" not in op:
            raise invalid(f"{where}: unlink needs from, to or both")
        for key in ("from", "to"):
            plug = op.get(key)
            if key in op and not (isinstance(plug, list) and len(plug) == 2
                                  and all(isinstance(x, str) and x for x in plug)):
                raise invalid(f"{where}: {key} is [node, socket]")
        for key in ("node", "socket", "property"):
            if key in op and not (isinstance(op[key], str) and op[key]):
                raise invalid(f"{where}: {key} is a name")
        if kind == "add":
            if op["type"] not in NODES:
                raise invalid(f"{where}: {op['type']!r} is not a node this tool adds; it adds: {', '.join(NODES)}")
            if len(op["node"].encode("utf-8")) > modifiers.MAX_NAME:
                raise invalid(f"{where}: a node's name has at most {modifiers.MAX_NAME} bytes")
        if kind == "set_property" and op["property"] == "image" and op["value"] is not None:
            if not isinstance(op["value"], str):
                raise invalid(f"{where}: image takes an absolute file path or null")
            path = tools.absolute(op["value"], f"{where}.value", tools.MAX_PATH)
            if not os.path.isfile(path):
                raise invalid(f"{where}: no file {clip(path, tools.MAX_PATH)!r}")
            paths[i] = path
    return paths


def load_images(paths):
    """B21: the images set_property loads, before anything changes ({op index: image}), and those this call added
    to the file, which go again when it fails."""
    known = {image.as_pointer() for image in bpy.data.images}
    images, made = {}, []
    for i, path in paths.items():
        try:
            image = bpy.data.images.load(path, check_existing=True)
        except RuntimeError as e:
            for m in made:
                bpy.data.images.remove(m)
            raise invalid(f"ops[{i}]: Blender cannot read {clip(path, tools.MAX_PATH)!r}: {e}") from None
        if image.as_pointer() not in known and all(image != m for m in made):
            made.append(image)
        images[i] = image
    return images, made


# ---------------------------------------------------------------- images as data or as colour (B21)

def feeds(node):
    """What the image's colours of `node` are used as, found by following their links to the first node that tells:
    {True} values (a number or vector input, a normal map, a node that takes the channels apart), {False} colours (a
    shader's), {None} for a use that does not tell (a script, the output of a group seen from inside it), several of
    them, or none when they reach nothing. A Reroute passes them on, and so does the colour input of any other node
    (Mix, Invert); a node group is entered, and left into what the group node itself feeds."""
    found, seen = set(), set()
    todo = [(s, ()) for s in node.outputs if s.name == COLOR]  # an output, and the group nodes it is inside of
    while todo:
        output, groups = todo.pop()
        key = output.as_pointer(), *(g.as_pointer() for g in groups)
        if key in seen:
            continue
        seen.add(key)
        for link in output.links:
            into, target, kind = link.to_socket, link.to_node, link.to_node.bl_idname
            inner = getattr(target, "node_tree", None)
            if kind == "NodeReroute":
                todo += [(s, groups) for s in target.outputs]
            elif into.type in NUMBERS or kind in CHANNELS:
                found.add(True)
            elif into.type == "SHADER":
                found.add(False)
            elif into.type != "RGBA" or kind in NO_PROPERTIES:
                found.add(None)
            elif inner is not None and target not in groups:
                todo += [(s, (*groups, target)) for n in inner.nodes if n.bl_idname == "NodeGroupInput"
                         for s in n.outputs if s.identifier == into.identifier]
            elif kind == "NodeGroupOutput" and groups:
                todo += [(s, groups[:-1]) for s in groups[-1].outputs if s.identifier == into.identifier]
            elif any(s.type == "SHADER" for s in target.outputs):
                found.add(False)
            elif target.outputs and inner is None:
                todo += [(s, groups) for s in target.outputs]
            else:
                found.add(None)
    return found


def colour_elsewhere(image, node):
    """Whether another node of the file reads `image` as colour, or may."""
    owners = [*bpy.data.materials, *bpy.data.worlds, *bpy.data.lights]
    trees = [o.node_tree for o in owners if o.node_tree is not None] + list(bpy.data.node_groups)
    return any(n != node and getattr(n, "image", None) == image and feeds(n) - {True} for t in trees for n in t.nodes)


def twin_of(image, data):
    """An image of the same file that is read as data, or as colour: one there is, else None."""
    path = bpy.path.abspath(image.filepath)
    return next((i for i in bpy.data.images if path and i != image and i.library is None
                 and bpy.path.abspath(i.filepath) == path and i.colorspace_settings.is_data == data), None)


# ---------------------------------------------------------------- patching (B21)

class Patch:
    """B21: makes the ops on one node tree and keeps what takes each back. `material`: the one the tree is of, or a copy
    of its tree."""

    def __init__(self, tree, images, material):
        self.tree, self.images, self.material = tree, images, material
        self.journal = []  # what takes each change back, in the order they were made
        self.pending = []  # removed nodes, unlinked: removed for good when every op worked
        self.added = 0
        self.fed = {}  # {pointer: (node, whether its image is set)} of the nodes whose image an op set or linked
        self.notes = []

    def run(self, ops):
        out = []
        for i, op in enumerate(ops):
            where = f"ops[{i}]"
            try:
                out.append(getattr(self, "do_" + op["op"])(i, where, op))
            except ToolError:
                raise
            except (TypeError, ValueError, AttributeError, RuntimeError, KeyError, IndexError) as e:
                raise invalid(f"{where} ({op['op']}): {e}") from None
        return out

    def node(self, name, where):
        return find_node(self.tree, name, where, self.pending)

    def check_free(self, where, struct, name):
        """B8: refuses a value of `struct` that a driver or an animation holds, and notes a driver that fails."""
        note = values.check_free(where, struct, name, material=self.material)
        if note:
            self.notes.append(f"{where}: {note}")

    def unlink(self, link):
        ends = (link.from_node, link.from_socket.identifier, link.to_node, link.to_socket.identifier)
        self.tree.links.remove(link)
        self.journal.append(lambda e=ends: self.relink(*e))

    def relink(self, from_node, from_id, to_node, to_id):
        out = next(s for s in from_node.outputs if s.identifier == from_id)
        into = next(s for s in to_node.inputs if s.identifier == to_id)
        self.tree.links.new(out, into)

    def drop(self, from_node, from_id, to_node, to_id):
        for link in list(self.tree.links):
            if (link.from_node == from_node and link.from_socket.identifier == from_id and link.to_node == to_node
                    and link.to_socket.identifier == to_id):
                self.tree.links.remove(link)

    def do_add(self, i, where, op):
        tree, name = self.tree, op["node"]
        if any(n.name == name for n in self.pending):
            raise invalid(f"{where}: {name!r} is removed earlier in this call: give the new node another name")
        if any(n.name == name for n in tree.nodes):
            raise invalid(f"{where}: a node named {name!r} exists")
        xs = [n.location[0] for n in tree.nodes]  # left of the others, one under the other (set_property location)
        location = [min(xs) - 300 if xs else 0, -200 * self.added]
        node = tree.nodes.new(op["type"])
        self.journal.append(lambda n=node: self.tree.nodes.remove(n))
        node.name = name
        if node.name != name:
            raise ToolError("failed", f"{where}: Blender named the node {node.name!r}, not {name!r}")
        node.location = location
        self.added += 1
        return {"op": "add", "node": node.name, "type": node.bl_idname}

    def do_remove(self, i, where, op):
        node = self.node(op["node"], where)
        links = [k for k in self.tree.links if k.from_node == node or k.to_node == node]
        for link in links:
            self.unlink(link)
        self.pending.append(node)
        self.journal.append(lambda n=node: self.pending.remove(n))
        return {"op": "remove", "node": node.name, "links_removed": len(links)}

    def do_set_input(self, i, where, op):
        node = self.node(op["node"], where)
        socket = find_socket(node, op["socket"], False, where)
        key = socket_key(socket, node.inputs)
        prop = socket.bl_rna.properties.get("default_value")
        if prop is None:
            raise invalid(f"{where}: {key!r} of {node.name!r} is a {socket.type.lower()} input: it takes a link, "
                          "not a value")
        if socket.is_linked:
            raise invalid(f"{where}: {key!r} of {node.name!r} is fed by a link (unlink it first)")
        self.check_free(f"{where} ({key!r} of {node.name!r})", socket, "default_value")
        value = input_value(where, socket, prop, op["value"])
        before, old = socket_value(socket), values.raw(socket, "default_value")
        self.journal.append(lambda s=socket, v=old: setattr(s, "default_value", v))
        values.assign(where, socket, "default_value", value)
        out = {"op": "set_input", "node": node.name, "socket": key, "before": before, "after": socket_value(socket)}
        if edit.clamped(prop, value, out["after"]):  # the socket's own limits
            out["requested"] = op["value"]
        return out

    def do_set_property(self, i, where, op):
        node, name, value = self.node(op["node"], where), op["property"], op["value"]
        if node.bl_idname in NO_PROPERTIES:
            raise invalid(f"{where}: {node.name!r} is a {node.bl_idname}: its settings are not set here")
        prop = values.settable(where, node, name)
        self.check_free(f"{where} ({node.name!r})", node, name)
        if prop.type == "POINTER":
            if name != "image" or getattr(prop.fixed_type, "identifier", "") != "Image":
                raise invalid(f"{where}: {name!r} points at data: only a texture's image (from a file) is set here")
            new = None if value is None else self.images[i]
        else:
            new = values.check_value(where, node, prop, value)
        before, old = shown(node, name), values.raw(node, name)
        self.journal.append(lambda n=node, k=name, v=old: setattr(n, k, v))
        values.assign(where, node, name, new)
        if name == "image":
            self.fed[node.as_pointer()] = node, True
        return {"op": "set_property", "node": node.name, "property": name, "before": before,
                "after": shown(node, name)}

    def do_link(self, i, where, op):
        (from_name, from_key), (to_name, to_key) = op["from"], op["to"]
        source, target = self.node(from_name, f"{where}.from"), self.node(to_name, f"{where}.to")
        if source == target:
            raise invalid(f"{where}: a node cannot feed itself")
        out = find_socket(source, from_key, True, f"{where}.from")
        into = find_socket(target, to_key, False, f"{where}.to")
        if out.type in CLOSURES and into.type not in CLOSURES:
            raise invalid(f"{where}: {out.name!r} is a shader output: it links to shader inputs only")
        if self.reaches(target, source):
            raise invalid(f"{where}: {target.name!r} already feeds {source.name!r}: the link would make a loop")
        row = {"op": "link", "from": [source.name, socket_key(out, source.outputs)],
               "to": [target.name, socket_key(into, target.inputs)]}
        if any(k.from_socket == out for k in into.links):
            return dict(row, already=True)
        replaced = []
        for link in list(into.links):  # an input takes one link: the new one replaces it
            replaced.append(link_row(link)["from"])
            self.unlink(link)
        self.tree.links.new(out, into)
        if out.name == COLOR:
            self.fed.setdefault(source.as_pointer(), (source, False))
        self.journal.append(lambda e=(source, out.identifier, target, into.identifier): self.drop(*e))
        if replaced:
            row["replaced"] = replaced
        return row

    def reaches(self, node, target):
        """Whether `node` feeds `target` through links."""
        seen, todo = set(), [node]
        while todo:
            current = todo.pop()
            if current == target:
                return True
            if current.as_pointer() in seen:
                continue
            seen.add(current.as_pointer())
            todo += [k.to_node for k in self.tree.links if k.from_node == current]
        return False

    def do_unlink(self, i, where, op):
        out = into = None
        if "from" in op:
            node = self.node(op["from"][0], f"{where}.from")
            out = find_socket(node, op["from"][1], True, f"{where}.from")
        if "to" in op:
            node = self.node(op["to"][0], f"{where}.to")
            into = find_socket(node, op["to"][1], False, f"{where}.to")
        links = [k for k in self.tree.links
                 if (out is None or k.from_socket == out) and (into is None or k.to_socket == into)]
        if not links:
            raise invalid(f"{where}: there is no such link")
        removed = [link_row(k) for k in links]
        for link in links:
            self.unlink(link)
        return {"op": "unlink", "removed": removed}

    def read_images(self, made):
        """B21: the images this call set or linked are read as what they feed, values as data and colours as colour;
        returns what to say about it. Where nothing tells which they are, the image stays as it is. The colour space
        belongs to the image: where another node reads the same image as colour, the data comes from a second image of
        the file (new ones go into `made`)."""
        notes = self.notes
        for node, is_set in self.fed.values():
            image, use = getattr(node, "image", None), feeds(node)
            if image is None or node in self.pending:
                continue
            name, space = image.name, image.colorspace_settings
            data, now = use == {True}, "data (Non-Color)" if space.is_data else "colour"
            if {True, False} <= use:
                notes.append(f"{node.name!r} feeds colours and values, and {name!r} is read as {now} for both: give "
                             "each an image texture of its own")
            elif None in use:
                notes.append(f"it cannot be told whether {node.name!r} feeds colours or values: {name!r} is still read "
                             f"as {now}")
            elif not use:
                linked = [s.name for s in node.outputs if s.is_linked]
                if COLOR in linked or not linked:  # not where only Alpha is used, which no colour space changes
                    notes.append(f"{node.name!r} feeds nothing yet: {name!r} is still read as {now}")
            elif data == space.is_data:
                continue
            elif not data and not is_set:  # data on purpose, perhaps
                notes.append(f"{node.name!r} feeds colours, but {name!r} is read as data (Non-Color): set its image "
                             "again to read the file as colour")
            elif data and image.is_dirty:  # a new colour space reads the file again
                notes.append(f"{node.name!r} feeds values, but {name!r} has unsaved changes and is still read as "
                             "colour: save it and link again")
            elif data and image.library is None and not colour_elsewhere(image, node):
                self.journal.append(lambda s=space, old=space.name: setattr(s, "name", old))
                space.is_data = True
                notes.append(f"{name!r} is read as data (Non-Color): {node.name!r} feeds values")
            else:
                other = twin_of(image, data)
                if other is None:
                    other = image.copy() if data else bpy.data.images.load(bpy.path.abspath(image.filepath))
                    made.append(other)
                    if data:
                        other.colorspace_settings.is_data = True
                self.journal.append(lambda n=node, old=image: setattr(n, "image", old))
                node.image = other
                notes.append(f"{node.name!r} feeds {'values' if data else 'colours'} and reads {name!r} as "
                             f"{'data (Non-Color)' if data else 'colour'} from an image of its own, {other.name!r}")
        return notes

    def take_back(self):
        problems = []
        for undo in reversed(self.journal):
            try:
                undo()
            except Exception as e:  # put back what can be
                problems.append(f"{type(e).__name__}: {e}")
        self.journal = []
        return problems

    def commit(self):
        for node in self.pending:
            self.tree.nodes.remove(node)
        self.pending = []


def input_value(where, socket, prop, value):
    """An input's value: a colour as [r, g, b(, a)] linear or '#rrggbb' sRGB (alpha 1 unless given), else as
    check_value takes it."""
    if socket.type != "RGBA":
        return values.check_value(where, socket, prop, value)
    numbers = isinstance(value, list) and len(value) in (3, 4) and all(
        isinstance(x, (int, float)) and not isinstance(x, bool) for x in value)
    if not (numbers or isinstance(value, str)):
        raise invalid(f"{where}: a colour is [r, g, b(, a)] linear or '#rrggbb' sRGB")
    rgb, alpha = edit.parse_color(value, f"{where}.value")
    return ([*rgb, 1.0 if alpha is None else alpha])[:len(socket.default_value)]


def edit_shader(call):
    a = call.arguments
    material = tools.find_material(a["material"])
    if material.node_tree is None:
        raise invalid(f"material {material.name!r} has no shader nodes")
    users = material_users(material)
    ops = a.get("ops")
    if ops is None:
        return tools.reply(listing(material, users))
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS:
        raise invalid(f"ops takes 1 to {MAX_OPS} ops")
    edit.need_object_mode()
    edit.editable(material, f"material {material.name!r}")
    if material.override_library is not None:
        raise invalid(f"material {material.name!r} is a library override: it cannot be changed here")
    if len(users) > 1 and not a.get("allow_shared", False):
        raise invalid(f"material {material.name!r} is used by {len(users)} objects ({', '.join(users[:10])}): give "
                      "allow_shared true to change it for all of them")
    paths = check_ops(ops)
    images, made = load_images(paths)
    try:  # B21: every op on a copy first; the material is touched only when all of them worked there
        trial = material.copy()
        try:
            Patch(trial.node_tree, images, material).run(ops)
        finally:
            bpy.data.materials.remove(trial)
    except Exception:
        for image in made:
            bpy.data.images.remove(image)
        raise
    patch = Patch(material.node_tree, images, material)
    try:
        results = patch.run(ops)
        notes = patch.read_images(made)
    except Exception as e:  # it worked on the copy: not expected
        problems = patch.take_back()
        for image in made:
            if image.users == 0:
                bpy.data.images.remove(image)
        message = e.message if isinstance(e, ToolError) else f"{type(e).__name__}: {e}"
        raise ToolError("failed", f"the ops worked on a copy of the material but not on it: {message}; "
                        + (f"putting it back failed: {'; '.join(problems)}" if problems else "it was put back")) \
            from None
    patch.commit()
    tree = material.node_tree
    out = {"material": material.name, "ops": results, "nodes_total": len(tree.nodes), "links_total": len(tree.links)}
    if len(users) > 1:
        notes.append(f"used by {len(users)} objects, which all changed: {', '.join(users[:10])}")
    note = surface_note(tree)
    if note:
        notes.append(note)
    if notes:
        out["notes"] = notes
    return edit.done("edit_shader", out)
