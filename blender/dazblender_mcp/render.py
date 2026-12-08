"""render_image (protocol/SPEC.md rule B11): render the scene into a new file with the scene's settings changed for
that render only, run by listen.py on Blender's main thread.

The render blocks the main thread; the mailbox listener's heartbeat thread keeps the presence fresh meanwhile (B2).
It is called with the window alone in the context, never a 3D viewport: a viewport with its own local camera would
otherwise be rendered through instead of the scene camera.
"""

import json
import os
import time

import bpy

from . import tools
from .dbmcp.mailbox import ToolError, image, text

ENGINES = {"eevee": "BLENDER_EEVEE", "cycles": "CYCLES", "workbench": "BLENDER_WORKBENCH"}
MAX_SECONDS = 3600  # = catalog.MAX_RENDER_SECONDS; past about 50 s the server answers the call with a job (S17)
FORMATS = {".png": "PNG", ".jpg": "JPEG", ".jpeg": "JPEG"}


def invalid(message):
    return ToolError("invalid_arguments", message)


def target_file(arguments):
    """B11: a new absolute .png or .jpg in an existing folder, or renders/render-<time>.png next to the .blend."""
    if "file" in arguments:
        path = arguments["file"]
        if not os.path.isabs(path):
            raise invalid(f"file must be an absolute path: {path!r}")
        if ".." in path.replace("\\", "/").split("/"):
            raise invalid("file must not contain '..'")
        if os.path.splitext(path)[1].lower() not in FORMATS:
            raise invalid("file must end in .png, .jpg or .jpeg")
        if not os.path.isdir(os.path.dirname(path)):
            raise invalid(f"the folder {os.path.dirname(path)!r} does not exist")
        if os.path.lexists(path):
            raise invalid(f"{path!r} exists: render_image never overwrites a file")
        return os.path.normpath(path)
    if not bpy.data.filepath:
        raise invalid("the .blend file is not saved, so there is no default folder: give file")
    folder = os.path.join(os.path.dirname(bpy.data.filepath), "renders")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(folder, f"render-{stamp}.png")
    n = 2
    while os.path.lexists(path):
        path = os.path.join(folder, f"render-{stamp}-{n}.png")
        n += 1
    return path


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
    group = getattr(scene, "compositing_node_group", None)
    if group is None:
        return []
    return [n.name for n in group.nodes if n.type == "OUTPUT_FILE" and not n.mute]


def strips(scene):
    editor = scene.sequence_editor
    if editor is None:
        return 0
    found = getattr(editor, "strips_all", None)
    if found is None:
        found = getattr(editor, "sequences_all", [])
    return len(found)


def render_image(call):
    a = call.arguments
    context = bpy.context
    scene = context.scene
    render = scene.render
    path = target_file(a)
    if "camera" in a:
        camera = tools.find_object(scene, a["camera"])
        if camera.type != "CAMERA":
            raise invalid(f"{camera.name!r} is a {camera.type.lower()}, not a camera")
    elif scene.camera is not None:
        camera = scene.camera
    else:
        raise invalid("the scene has no camera: add one with create_object (frame_camera points it)")
    engine = ENGINES[a["engine"]] if "engine" in a else render.engine
    if engine not in ENGINES.values():
        raise invalid(f"the scene's engine {engine!r} is not one render_image knows: give engine")
    max_seconds = min(int(a.get("max_seconds", 20)), MAX_SECONDS)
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
        samples = a.get("samples")
        if engine == "CYCLES":
            settings.set(scene.cycles, "time_limit", float(max_seconds))
            if samples:
                settings.set(scene.cycles, "samples", samples)
            samples = scene.cycles.samples
        elif engine == "BLENDER_EEVEE":
            if samples:
                settings.set(scene.eevee, "taa_render_samples", samples)
            samples = scene.eevee.taa_render_samples
        elif samples:
            notes.append("Workbench has no sample count: samples was not used")
            samples = None
        image_settings = render.image_settings
        settings.keep(image_settings, ("media_type", "file_format", "color_mode", "color_depth", "quality"))
        if hasattr(image_settings, "media_type"):
            settings.set(image_settings, "media_type", "IMAGE")  # Blender 5: before file_format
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
    if not os.path.isfile(path):
        raise ToolError("failed", f"the render wrote no file at {path!r}")
    preview_size = a.get("preview_size", 1024)
    _, preview = tools.write_preview(path, os.path.join(call.results_dir(), "render.jpg"), preview_size)
    out = {"file": path, "width": size[0], "height": size[1], "seconds": seconds, "engine": engine,
           "samples": samples, "camera": camera.name, "preview": preview}
    if engine == "CYCLES":
        out["max_seconds"] = max_seconds
    if notes:
        out["notes"] = notes
    return [image("render.jpg", "image/jpeg"), text(json.dumps(out, ensure_ascii=False))]
