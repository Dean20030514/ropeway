# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""render_image (spec/SERVER.md rule B11): render the scene into a new file with the scene's settings changed for
that render only, run by listen.py on Blender's main thread.

The render blocks the main thread; the mailbox listener's heartbeat thread keeps the presence fresh meanwhile (B2).
It is called with the window alone in the context, never a 3D viewport: a viewport with its own local camera would
otherwise be rendered through instead of the scene camera.

A Cycles render with a time limit over CHILD_AFTER_S runs in a child Blender instead (renderchild.py), which can be
stopped (M17): Python cannot stop a render in its own process.
"""

import json
import os
import shutil
import subprocess
import time

import bpy

from . import ToolError, image, tools

invalid = tools.invalid

ENGINES = {"eevee": "BLENDER_EEVEE", "cycles": "CYCLES", "workbench": "BLENDER_WORKBENCH"}
MAX_SECONDS = 3600  # = spec/tools-blender.json; past about 50 s the server answers the call with a job (S17)
FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}
CHILD_AFTER_S = 50  # = the server's DETACH_S: a longer Cycles render becomes a job, so it goes to a child Blender
CHILD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "renderchild.py")
STOP_POLL_S = 0.1
STOP_GRACE_S = 55.0  # Cycles stops at the end of its current batch: up to about 37 s after the SIGINT (plan item 63)
CHILD_EXTRA_S = 240  # loading and syncing on top of max_seconds, within the call's timeout (max_seconds + 300 s)
COPY_ROOM = 512 * 2**20  # free space wanted beyond the copy's estimated size


def target_file(arguments):
    """B11: a new absolute .png or .jpg in an existing folder, or renders/render-<time>.png next to the .blend."""
    if "file" in arguments:
        path = arguments["file"]
        full = tools.absolute(path, "file")
        if os.path.splitext(path)[1].lower() not in FORMATS:
            raise invalid("file must end in .png, .jpg or .jpeg")
        if not os.path.isdir(os.path.dirname(path)):
            raise invalid(f"the folder {os.path.dirname(path)!r} does not exist")
        if os.path.lexists(path):
            raise invalid(f"{path!r} exists: render_image never overwrites a file")
        return full
    if not bpy.data.filepath:
        raise invalid("the .blend file is not saved, so there is no default folder: give file")
    return tools.numbered(os.path.join(os.path.dirname(bpy.data.filepath), "renders", "render"), ".png")


class Settings:
    """Changes to scene settings, put back in the order they were made (an image format depends on its media type)."""

    def __init__(self):
        self.saved = []
        self.kept = set()

    def keep(self, struct, names):
        """Save settings that Blender changes by itself when another one changes (a JPEG format turns the colour mode
        from RGBA to RGB), in the order they are put back."""
        for name in names:
            if hasattr(struct, name):
                self.saved.append((struct, name, getattr(struct, name)))
                self.kept.add((struct.as_pointer(), name))

    def set(self, struct, name, value):
        old = getattr(struct, name)
        if old != value:
            if (struct.as_pointer(), name) not in self.kept:
                self.saved.append((struct, name, old))
            setattr(struct, name, value)

    def restore(self):
        problems = []
        for struct, name, old in self.saved:
            try:
                setattr(struct, name, old)
            except Exception as e:  # keep putting the others back
                problems.append(f"{name}: {e}")
        self.saved.clear()
        return problems


def file_outputs(scene):
    """Enabled File Output nodes of the scene's compositor: they write files of their own when it runs."""
    group = scene.compositing_node_group  # None while the scene has no compositor
    if group is None:
        return []
    return [n.name for n in group.nodes if n.type == "OUTPUT_FILE" and not n.mute]


def strips(scene):
    editor = scene.sequence_editor
    if editor is None:
        return 0
    return len(editor.strips_all)


def render_camera(scene, a):
    """B11: the named camera, else the scene's."""
    if "camera" in a:
        camera = tools.find_object(scene, a["camera"])
        if camera.type != "CAMERA":
            raise invalid(f"{camera.name!r} is a {camera.type.lower()}, not a camera")
        return camera
    if scene.camera is not None:
        return scene.camera
    raise invalid("the scene has no camera: add one with create_object (frame_camera points it)")


def set_samples(settings, scene, engine, samples, max_seconds, notes):
    """B11: Cycles' time limit, and the engine's sample count when `samples` is given. Returns the count rendered
    with (None for Workbench, which has none)."""
    if engine == "CYCLES":
        settings.set(scene.cycles, "time_limit", float(max_seconds))
        if samples:
            settings.set(scene.cycles, "samples", samples)
        return scene.cycles.samples
    if engine == "BLENDER_EEVEE":
        if samples:
            settings.set(scene.eevee, "taa_render_samples", samples)
        return scene.eevee.taa_render_samples
    if samples:
        notes.append("Workbench has no sample count: samples was not used")
        return None
    return samples


def stop_marker(call):
    """M17: the marker asking this request to stop, next to the request in this Blender's inbox."""
    return call.stop_file


def remove(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def save_copy(folder, notes):
    """B11: the scene as it is now, with this render's settings, saved into `folder` for the child Blender."""
    saved = os.path.getsize(bpy.data.filepath) if os.path.isfile(bpy.data.filepath or "") else 0
    packed = sum(i.packed_file.size for i in bpy.data.images if i.packed_file is not None)
    free = shutil.disk_usage(folder).free
    if free < max(saved, packed) + COPY_ROOM:
        raise ToolError("failed", f"only {free // 2**20} MB are free for {folder!r}, where a long Cycles render saves "
                                  "a copy of the scene first")
    dirty = [i.name for i in bpy.data.images if i.type == "IMAGE" and i.is_dirty]
    if dirty:
        notes.append("images with unsaved changes were rendered as saved on disk: " + ", ".join(dirty[:5]))
    copy = os.path.join(folder, "scene.blend")
    if "FINISHED" not in bpy.ops.wm.save_as_mainfile(filepath=copy, copy=True):
        raise ToolError("failed", "could not save a copy of the scene for the render")
    return copy


def supervise(command, env, stop_file, limit_s, log_path, poll_s, grace_s):
    """Run the child Blender to its end. When `stop_file` appears (M17) or `limit_s` passes, ask it once to stop (a
    line on its stdin); `grace_s` later, end it. Returns (None, "stop" or "limit": what asked; killed; exit code)."""
    with open(log_path, "wb") as log:
        child = subprocess.Popen(command, env=env, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    asked, since, killed = None, 0.0, False
    end = time.monotonic() + limit_s
    try:
        while child.poll() is None:
            now = time.monotonic()
            if asked is None and (os.path.exists(stop_file) or now >= end):
                asked, since = ("stop" if os.path.exists(stop_file) else "limit"), now
                try:
                    child.stdin.write(b"stop\n")
                    child.stdin.flush()
                except OSError:
                    pass  # it is ending already
            elif asked is not None and now - since >= grace_s:
                child.kill()
                killed = True
            time.sleep(poll_s)
    finally:
        if child.poll() is None:  # an error above: never leave it running
            child.kill()
        child.wait()
        child.stdin.close()
    return asked, killed, child.returncode


def log_tail(path, lines=3):
    try:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 4000))
            text = f.read().decode("utf-8", "replace")
    except OSError:
        return ""
    return " | ".join([l.strip() for l in text.splitlines() if l.strip()][-lines:])


def cycles_devices():
    """B11: Cycles' compute device type and the devices in use as this session has them, saved or not (the child
    Blender reads the saved preferences only); None without the Cycles add-on."""
    addon = bpy.context.preferences.addons.get("cycles")
    if addon is None:
        return None
    prefs = addon.preferences
    return {"type": prefs.compute_device_type, "use": sorted(d.id for d in prefs.devices if d.use)}


def scripts_allowed():
    """B11: whether this session runs the scripts and Python drivers a file brings: Blender 5.3 says it. 5.2 does not
    say when the user allowed them for the open file only: then a Python driver in use that was not blocked shows it,
    else the command line or the preference decides."""
    app = bpy.app
    if hasattr(app, "autoexec"):
        return app.autoexec
    if app.autoexec_fail or app.autoexec_fail_quiet:
        return False
    if app.autoexec_override is not None:
        return app.autoexec_override
    if bpy.context.preferences.filepaths.use_scripts_auto_execute:
        return True
    data = [getattr(i, "animation_data", None) for i in bpy.context.evaluated_depsgraph_get().ids]
    return any(d.driver.type == "SCRIPTED" and not d.driver.is_simple_expression and d.driver.is_valid and not d.mute
               for ad in data if ad is not None for d in ad.drivers)


def render_in_child(call, copy, path, max_seconds, notes):
    """B11: render the saved copy in a child Blender (renderchild.py), which stops when asked (M17). Returns
    (stopped, seconds)."""
    folder = call.results_dir()
    record_path, log = os.path.join(folder, "child.json"), os.path.join(folder, "child.log")
    tmp = os.path.join(folder, "tmp")
    os.makedirs(tmp, exist_ok=True)
    env = dict(os.environ, TEMP=tmp, TMP=tmp)  # its temporary files stay in the results folder (M14 removes them)
    scripts = "--enable-autoexec" if scripts_allowed() else "--disable-autoexec"
    command = [bpy.app.binary_path, "-b", scripts, copy, "--python-exit-code", "9", "--python", CHILD, "--", path,
               record_path]
    devices = cycles_devices()
    if devices is not None:
        command.append(json.dumps(devices, separators=(",", ":")))
    try:
        asked, killed, code = supervise(command, env, stop_marker(call), max_seconds + CHILD_EXTRA_S, log, STOP_POLL_S,
                                        STOP_GRACE_S)
    finally:
        remove(copy)
        shutil.rmtree(tmp, ignore_errors=True)
        remove(stop_marker(call))  # M17: the tool removes the marker when it ends
    try:
        with open(record_path, encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        record = {}
    seconds = record.get("seconds", 0)
    if record.get("devices_error"):
        notes.append(f"the child Blender rendered on the saved Cycles devices: {record['devices_error']}")
    if "FINISHED" not in record.get("result", []) and asked is not None:
        if killed:
            notes.append(f"the child Blender had not stopped {STOP_GRACE_S:g} s after it was asked to and was ended")
        if asked == "limit":
            notes.append(f"the render ran {CHILD_EXTRA_S} s past max_seconds and was stopped")
        return True, seconds
    if not record.get("saved"):
        why = record.get("error") or log_tail(log) or "no output"
        raise ToolError("failed", f"the render in the child Blender did not finish (exit code {code}): {why}")
    return False, seconds


def render_image(call):
    a = call.arguments
    context = bpy.context
    scene = context.scene
    render = scene.render
    path = target_file(a)
    camera = render_camera(scene, a)
    engine = ENGINES[a["engine"]] if "engine" in a else render.engine
    if engine not in ENGINES.values():
        raise invalid(f"the scene's engine {engine!r} is not one render_image knows: give engine")
    max_seconds = min(int(a.get("max_seconds", 20)), MAX_SECONDS)
    in_child = engine == "CYCLES" and max_seconds > CHILD_AFTER_S
    if in_child and os.path.exists(stop_marker(call)):  # M17: stopped before it started: nothing is rendered
        remove(stop_marker(call))
        return tools.reply({"stopped": True, "file": None, "seconds": 0, "engine": engine, "camera": camera.name,
                            "max_seconds": max_seconds})
    width, height = a.get("width"), a.get("height")
    if width and not height:
        height = max(16, round(width * render.resolution_y / render.resolution_x))
    elif height and not width:
        width = max(16, round(height * render.resolution_x / render.resolution_y))
    fmt = FORMATS[os.path.splitext(path)[1].lower()]

    notes = []
    settings = Settings()
    window = next((w for w in context.window_manager.windows if not w.screen.is_temporary), None)
    try:
        settings.set(render, "engine", engine)
        settings.set(scene, "camera", camera)
        if width:
            settings.set(render, "resolution_x", width)
            settings.set(render, "resolution_y", height)
            settings.set(render, "resolution_percentage", 100)
        samples = set_samples(settings, scene, engine, a.get("samples"), max_seconds, notes)
        image_settings = render.image_settings
        settings.keep(image_settings, ("media_type", "file_format", "color_mode", "color_depth", "quality"))
        settings.set(image_settings, "media_type", "IMAGE")  # before file_format
        settings.set(image_settings, "file_format", fmt)
        settings.set(image_settings, "color_mode", "RGBA" if fmt == "PNG" else "RGB")
        if fmt == "PNG":
            settings.set(image_settings, "color_depth", "8")
        else:
            settings.set(image_settings, "quality", 90)
        outputs = file_outputs(scene)
        if outputs and render.use_compositing:
            settings.set(render, "use_compositing", False)
            notes.append(f"the compositor was off for this render: its File Output nodes ({', '.join(outputs[:5])}) "
                         "would write files of their own")
        if strips(scene) and render.use_sequencer:
            settings.set(render, "use_sequencer", False)
            notes.append("the video sequencer was off for this render, which shows the 3D scene")
        size = [render.resolution_x * render.resolution_percentage // 100,
                render.resolution_y * render.resolution_percentage // 100]
        if in_child:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            copy = save_copy(call.results_dir(), notes)
        else:
            t0 = time.monotonic()
            with context.temp_override(**({"window": window} if window is not None else {})):
                result = bpy.ops.render.render()
            seconds = round(time.monotonic() - t0, 2)
            if "FINISHED" not in result:
                raise ToolError("failed", f"the render did not finish: {sorted(result)}")
            rendered = bpy.data.images.get("Render Result")
            if rendered is None:
                raise ToolError("failed", "the render left no Render Result")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            rendered.save_render(filepath=path, scene=scene)
    finally:
        problems = settings.restore()
    if problems:
        notes.append("could not put back: " + "; ".join(problems))
    stopped = False
    if in_child:  # the scene's own settings are back while the child renders
        stopped, seconds = render_in_child(call, copy, path, max_seconds, notes)
    if not stopped and not os.path.isfile(path):
        raise ToolError("failed", f"the render wrote no file at {path!r}")
    file = path if os.path.isfile(path) else None  # M17: a render stopped early may have written nothing
    out, blocks = {}, []
    if stopped:
        out["stopped"] = True
    out["file"] = file
    if file:
        preview_size = a.get("preview_size", 1024)
        _, preview = tools.write_preview(path, os.path.join(call.results_dir(), "render.jpg"), preview_size)
        out.update(width=size[0], height=size[1])
        blocks.append(image("render.jpg", "image/jpeg"))
    out.update(seconds=seconds, engine=engine, samples=samples, camera=camera.name)
    if file:
        out["preview"] = preview
    if engine == "CYCLES":
        out["max_seconds"] = max_seconds
    if notes:
        out["notes"] = notes
    return [*blocks, *tools.reply(out)]
