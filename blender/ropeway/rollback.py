# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Taking back what a failed import did (plan item 75; spec/MAILBOX.md M18, spec/SERVER.md B13). All three ways into
Blender go through import_package() here: Daz Studio's Send to Blender (link.py), File > Import (daz.py) and the AI tool
import_daz_package (ai/transfer.py). apply_motion there uses Snapshot for its own import.

What was there is noted before the import and put back by hand, not with Blender's undo: a failed import then adds no undo
step, and the next undo takes back the user's own last step. A package of updates changes figures already in the scene
part by part; when one fails half-way that cannot be put back in full, and Failed says so (`clean` false).
"""

import json
import os

import bpy

from . import importer

# the scene settings the importer may change (its report's "scene"): (the scene's struct, or "" for the scene itself,
# name). The timeline (exchange format 0.10) goes back start before end: Blender moves the end up to a start set past
# it, and the start down to an end set before it. The scene camera and render size: set_camera
# (cameras.set_scene_camera). The world and exposure: set_world (lighting.set_world; Snapshot also puts back the fake
# user it gives the world it replaced)
SCENE_SETTINGS = (("cycles", "transparent_max_bounces"), ("eevee", "use_raytracing"), ("render", "fps"),
                  ("render", "fps_base"), ("", "frame_start"), ("", "frame_end"), ("", "frame_current"),
                  ("", "camera"), ("render", "resolution_x"), ("render", "resolution_y"), ("render", "pixel_aspect_x"),
                  ("render", "pixel_aspect_y"), ("", "world"), ("view_settings", "exposure"))
SKIP_DATA = {"window_managers", "workspaces", "screens", "scenes", "libraries"}  # never made by an import
VARIABLE = ("id", "data_path", "bone_target", "transform_type", "transform_space", "rotation_mode")  # of its target


class Failed(Exception):
    """An import that failed. `why`: the importer's error; `outcome`: what became of the scene; `clean`: Blender is as
    it was before."""

    def __init__(self, why, outcome, clean):
        super().__init__(f"{why}; {outcome}")
        self.why, self.outcome, self.clean = why, outcome, clean


def updates(folder):
    """Whether the package updates figures already in the scene (exchange format 0.11's Object.update: every object
    of the package has it, or none)."""
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
        with open(os.path.join(folder, manifest["objects"][0]["file"]), encoding="utf-8") as f:
            return bool(json.load(f).get("update"))
    except (OSError, UnicodeDecodeError, ValueError, LookupError, TypeError, AttributeError):
        return False


def import_package(snapshot, folder, context, **options):
    """importer.import_package; when it fails everything is put back as `snapshot`, taken just before, has it, and
    Failed is raised."""
    try:
        report = importer.import_package(folder, context, **options)
        if isinstance(report, dict):
            return report
        error = TypeError(f"the importer returned {type(report).__name__}")
    except Exception as e:  # taken back below
        error = e
    # an update's checks (ImportError_) run before it changes anything; anything else may come after. Its half-made
    # sliders are left whole: the figure's list of them would name what taking the new bones and drivers away removes
    partly = not isinstance(error, importer.ImportError_) and (bool(options.get("update_figure")) or updates(folder))
    problems = snapshot.restore(rigs=not partly)
    why = str(error) if isinstance(error, importer.ImportError_) else f"{type(error).__name__}: {error}"
    if problems:
        raise Failed(why, f"could not put back: {'; '.join(problems)}", False) from error
    if partly:
        raise Failed(why, "new data-blocks and the scene settings were put back, but the figures it updates may be "
                          "partly changed", False) from error
    raise Failed(why, "nothing was changed", True) from error


def _id_collections():
    for prop in bpy.data.bl_rna.properties:
        if prop.type == "COLLECTION" and prop.identifier not in SKIP_DATA:
            yield getattr(bpy.data, prop.identifier)


class _Rig:
    """A figure's armature already in the scene, and what an object attached to it changes there (importer.merge_bones,
    add_limits, pose_attached_bones, add_correctives and read_channels_below): bones of its own, hidden properties,
    drivers, and what a driver variable reads."""

    def __init__(self, obj):
        self.obj = obj
        self.bones = set(obj.data.bones.keys())
        self.props = set(obj.keys())
        ad = obj.animation_data
        self.animated = ad is not None
        self.drivers, self.reads = set(), []
        for fc in ad.drivers if ad is not None else ():
            self.drivers.add((fc.data_path, fc.array_index))
            for v in fc.driver.variables:
                if v.type == "TRANSFORMS":  # what read_channels_below changes
                    self.reads.append(((fc.data_path, fc.array_index), v.name,
                                       [getattr(v.targets[0], k) for k in VARIABLE]))

    def restore(self, context):
        obj, ad = self.obj, self.obj.animation_data
        if ad is not None:
            kept = {}
            for fc in list(ad.drivers):
                if (fc.data_path, fc.array_index) in self.drivers:
                    kept[fc.data_path, fc.array_index] = fc
                else:
                    ad.drivers.remove(fc)
            for key, name, values in self.reads:
                v = kept[key].driver.variables[name]
                if v.type != "TRANSFORMS":
                    v.type = "TRANSFORMS"
                    for k, value in zip(VARIABLE, values):
                        setattr(v.targets[0], k, value)
            if not self.animated and ad.action is None and not ad.drivers and not ad.nla_tracks:
                obj.animation_data_clear()
        for key in set(obj.keys()) - self.props:
            del obj[key]
        extra = set(obj.data.bones.keys()) - self.bones
        if extra:
            importer._edit_bones(context, obj, lambda ebs: [ebs.remove(ebs[name]) for name in extra])


class Snapshot:
    """What a failed import has to put back: the data-blocks there were, the figures' armatures (_Rig), the scene
    settings, the selection, the active object and its mode."""

    def __init__(self, context):
        self.context = context
        self.ids = {block.session_uid for blocks in _id_collections() for block in blocks}
        self.rigs = [_Rig(o) for o in bpy.data.objects if o.type == "ARMATURE" and o.library is None and "dbb_id" in o]
        scene = context.scene
        self.settings = []
        for owner, name in SCENE_SETTINGS:
            struct = getattr(scene, owner, None) if owner else scene
            if struct is not None and hasattr(struct, name):
                self.settings.append((struct, name, getattr(struct, name)))
        # set_world gives the world it replaces a fake user when nothing else uses it
        self.world = (scene.world, scene.world.use_fake_user) if scene.world is not None else None
        layer = context.view_layer
        self.layer = layer
        active = layer.objects.active
        self.active = active.name if active else None
        self.mode = active.mode if active else "OBJECT"
        self.selected = {o.name for o in layer.objects if o is not None and o.select_get()}

    def new_ids(self):
        made = {}  # by uid: some data-blocks are listed by more than one bpy.data collection (measured)
        for blocks in _id_collections():
            for block in blocks:
                if block.session_uid not in self.ids:
                    made.setdefault(block.session_uid, block)
        return list(made.values())

    def restore(self, rigs=True):
        """Puts it all back (without `rigs`, the armatures stay as they are). Returns what could not be."""
        problems = []

        def attempt(what, do):
            try:
                do()
            except Exception as e:
                problems.append(f"{what}: {e}")

        def scene_mode(mode):
            active = self.layer.objects.active
            if active is not None and active.mode != mode:
                bpy.ops.object.mode_set(mode=mode)

        made = self.new_ids()
        if made:
            attempt("mode", lambda: scene_mode("OBJECT"))
            attempt(f"{len(made)} new data-blocks", lambda: bpy.data.batch_remove(made))
        for rig in self.rigs if rigs else ():
            attempt(rig.obj.name, lambda r=rig: r.restore(self.context))
        for struct, name, value in self.settings:
            attempt(name, lambda s=struct, n=name, v=value: setattr(s, n, v))
        if self.world is not None:
            attempt("world fake user", lambda: setattr(self.world[0], "use_fake_user", self.world[1]))
        attempt("selection", self.reselect)
        attempt("mode", lambda: scene_mode(self.mode))
        return problems

    def reselect(self):
        """The selection and the active object put back."""
        self.layer.update()  # after a removal its objects are listed as None until then (measured on 5.2.6)
        objects = self.layer.objects
        for obj in objects:
            obj.select_set(obj.name in self.selected)
        objects.active = objects.get(self.active) if self.active else None
