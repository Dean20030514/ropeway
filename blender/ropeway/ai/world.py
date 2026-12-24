# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see mcp/LICENSE-EXCEPTION.txt and bridge/LICENSE-EXCEPTION.txt.

"""set_world (protocol/SPEC.md rule B15): the scene's world as a color or an HDRI, run by listen.py on Blender's main
thread inside the context override of B2.

A world is changed in place only when it is ours to change: the file's own, used by this scene alone, not animated, and
with the plain setup the World properties make (a Background on the World Output, optionally fed by an Environment
Texture, a Mapping and a Texture Coordinate). Any other world is left as it was and kept with a fake user, and the
scene gets a new world. Everything that can fail (the arguments, reading the HDRI) is done before anything changes.
"""

import math
import os

import bpy

from . import ToolError, edit, tools

num, vec, invalid = tools.num, tools.vec, tools.invalid

STUDIO_LIGHTS = ("city", "courtyard", "forest", "interior", "night", "studio", "sunrise", "sunset")  # = catalog's
PLAIN = {"ShaderNodeOutputWorld", "ShaderNodeBackground", "ShaderNodeTexEnvironment", "ShaderNodeMapping",
         "ShaderNodeTexCoord"}
SETTINGS = ("color", "hdri", "strength", "rotation_degrees", "visible_to_camera")


def hdri_file(value):
    """B15: an absolute path of an existing file, or the name of one of Blender's own studio light HDRIs."""
    name = value.lower().removesuffix(".exr")
    if name in STUDIO_LIGHTS:
        folder = bpy.utils.system_resource("DATAFILES", path="studiolights/world")
        path = os.path.join(folder or "", name + ".exr")
        if not os.path.isfile(path):
            raise ToolError("failed", f"Blender's own HDRI {name!r} is missing from {folder!r}")
        return os.path.normpath(path)
    if not os.path.isabs(value):
        raise invalid(f"hdri must be an absolute path or one of Blender's own: {', '.join(STUDIO_LIGHTS)}")
    path = tools.absolute(value, "hdri")
    if not os.path.isfile(value):
        raise invalid(f"no file {tools.clip(value, tools.MAX_PATH)!r}")
    return path


def single(nodes, kind):
    found = [n for n in nodes if n.bl_idname == kind]
    if len(found) > 1:
        raise LookupError(kind)
    return found[0] if found else None


def link_from(socket):
    return socket.links[0].from_node if socket.is_linked else None


def plain_setup(world):
    """The nodes of a world with the plain setup (see the module's docstring), or None."""
    tree = world.node_tree
    if tree is None or any(n.bl_idname not in PLAIN for n in tree.nodes):
        return None
    if any(a is not None and (a.action is not None or len(a.drivers)) for a in (world.animation_data,
                                                                               tree.animation_data)):
        return None
    try:
        output = single(tree.nodes, "ShaderNodeOutputWorld")
        background = single(tree.nodes, "ShaderNodeBackground")
        env = single(tree.nodes, "ShaderNodeTexEnvironment")
        mapping = single(tree.nodes, "ShaderNodeMapping")
        coord = single(tree.nodes, "ShaderNodeTexCoord")
    except LookupError:
        return None
    if output is None or background is None or link_from(output.inputs["Surface"]) != background:
        return None
    volume = output.inputs.get("Volume")
    if (volume is not None and volume.is_linked) or background.inputs["Strength"].is_linked:
        return None
    if link_from(background.inputs["Color"]) not in (None, env):
        return None
    if env is not None and link_from(env.inputs["Vector"]) not in (None, mapping):
        return None
    if mapping is not None and any(link_from(s) not in (None, coord) for s in mapping.inputs):
        return None
    return {"tree": tree, "output": output, "background": background, "env": env, "mapping": mapping, "coord": coord}


def why_new(scene, world):
    """Why the scene needs a new world rather than a change to this one (B15), or None."""
    if world is None:
        return "the scene had no world"
    if world.library is not None or world.override_library is not None:
        return f"world {world.name!r} is linked from another file"
    others = [s.name for s in bpy.data.scenes if s.world == world and s != scene]
    if others:
        return f"world {world.name!r} is shared with scene(s) {', '.join(others[:5])}"
    if plain_setup(world) is None:
        return f"world {world.name!r} has a node setup of its own"
    return None


def hdri_chain(parts):
    """Environment Texture <- Mapping <- Texture Coordinate (Generated) -> Background's Color; made when missing."""
    tree, background = parts["tree"], parts["background"]
    x, y = background.location
    if parts["env"] is None:
        parts["env"] = tree.nodes.new("ShaderNodeTexEnvironment")
        parts["env"].location = (x - 320, y)
    if parts["mapping"] is None:
        parts["mapping"] = tree.nodes.new("ShaderNodeMapping")
        parts["mapping"].location = (x - 520, y)
    if parts["coord"] is None:
        parts["coord"] = tree.nodes.new("ShaderNodeTexCoord")
        parts["coord"].location = (x - 720, y)
    links = tree.links
    if not parts["mapping"].inputs["Vector"].is_linked:
        links.new(parts["coord"].outputs["Generated"], parts["mapping"].inputs["Vector"])
    if not parts["env"].inputs["Vector"].is_linked:
        links.new(parts["mapping"].outputs["Vector"], parts["env"].inputs["Vector"])
    if link_from(background.inputs["Color"]) is None:
        links.new(parts["env"].outputs["Color"], background.inputs["Color"])


def state(world, parts):
    background, env = parts["background"], parts["env"]
    image = env.image if env is not None and link_from(background.inputs["Color"]) == env else None
    out = {"world": world.name, "mode": "hdri" if image is not None else "color",
           "strength": num(background.inputs["Strength"].default_value),
           "visible_to_camera": world.cycles_visibility.camera}
    if image is None:
        out["color"] = vec(background.inputs["Color"].default_value)[:3]
    else:
        out["hdri"] = tools.clip(bpy.path.abspath(image.filepath), tools.MAX_PATH)
        out["image"] = image.name
        if parts["mapping"] is not None and link_from(env.inputs["Vector"]) == parts["mapping"]:
            out["rotation_degrees"] = num(math.degrees(parts["mapping"].inputs["Rotation"].default_value[2]))
    return out


def set_world(call):
    a = call.arguments
    if not any(k in a for k in SETTINGS):
        raise invalid("nothing to set: give color, hdri, strength, rotation_degrees or visible_to_camera")
    if "color" in a and "hdri" in a:
        raise invalid("give color or hdri, not both")
    edit.need_object_mode()  # B6: Edit Mode's undo steps would not hold the world
    scene = bpy.context.scene
    edit.editable(scene, f"scene {scene.name!r}")
    color = edit.parse_color(a["color"], "color")[0] if "color" in a else None
    path = hdri_file(a["hdri"]) if "hdri" in a else None
    old = scene.world
    reason = why_new(scene, old)
    parts = plain_setup(old) if reason is None else None
    if reason is not None and color is None and path is None:
        raise invalid(f"{reason}: give color or hdri for a new world (it is kept as it is otherwise), or change it "
                      "with set_properties")
    has_hdri = parts is not None and state(old, parts)["mode"] == "hdri"
    if "rotation_degrees" in a and (color is not None or (path is None and not has_hdri)):
        raise invalid("rotation_degrees turns an HDRI: give hdri, or call when the world shows one")
    before = None if old is None else (state(old, parts) if parts is not None else {"world": old.name})
    image = None
    if path is not None:  # the last step that can fail; nothing has changed yet
        try:
            image = bpy.data.images.load(path, check_existing=True)
        except RuntimeError as e:
            raise invalid(f"Blender cannot read {tools.clip(path, tools.MAX_PATH)!r}: {e}") from None
    notes = []
    world = old
    if reason is not None:
        world = bpy.data.worlds.new("World")
        parts = plain_setup(world)
        if parts is None:  # Blender 5.2 and 5.3 make a Background on the World Output (measured 2026-12-07)
            raise ToolError("failed", "a new world came without its Background node")
        if old is not None and old.library is None and old.users == 1 and not old.use_fake_user:
            old.use_fake_user = True  # this scene was its only user: keep it in the file
            notes.append(f"{reason}: it was kept (fake user) and the scene got the new world {world.name!r}")
        elif old is not None:
            notes.append(f"{reason}: it was left as it is and the scene got the new world {world.name!r}")
        scene.world = world
    background = parts["background"]
    if color is not None:
        background.inputs["Color"].default_value = (*color, 1.0)
        world.color = color  # the viewport's world color in Solid shading
        for key in ("env", "mapping", "coord"):  # the HDRI chain goes; its image stays in the file until saved
            if parts[key] is not None:
                parts["tree"].nodes.remove(parts[key])
                parts[key] = None
    if image is not None:
        hdri_chain(parts)
        parts["env"].image = image
    if "rotation_degrees" in a:
        if parts["mapping"] is None or link_from(parts["env"].inputs["Vector"]) != parts["mapping"]:
            hdri_chain(parts)
        rotation = parts["mapping"].inputs["Rotation"].default_value
        rotation[2] = math.radians(a["rotation_degrees"])
    if "strength" in a:
        background.inputs["Strength"].default_value = a["strength"]
    if "visible_to_camera" in a:
        world.cycles_visibility.camera = a["visible_to_camera"]
    out = {"scene": scene.name, "before": before, "after": state(world, parts), "new_world": reason is not None}
    if notes:
        out["notes"] = notes
    return edit.done("set_world", out)
