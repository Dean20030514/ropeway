# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 145 on generated data: names of shapes that Blender would cut, and files nested too deep (spec/FORMAT.md
"Shapes and morphs", "Package layout").

- the cube figure and its shirt with long names on the four morphs of the figure, two that begin with the same 63 bytes
  and two of 91 bytes in Chinese letters: each has the shape key a reader's rule gives it, and what is shown in every
  frame of the animation, after more sliders and after another shape is what the figure with the short names shows; there
  every one of the four keys does something;
- a sculpt of the user's whose name in Daz Studio is longer than a shape key's: it is still known by it, whether it comes
  with the figure or with another shape of it later;
- a manifest and an object 20,000 levels deep, in lists and in dicts, are an error that says so and change nothing, for the
  AI tools too.

Run: cargo xtask blender-run --version all tests/blender/test_long_names_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import os
import sys
import tempfile

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from _checks import evaluated_vertices, max_error  # noqa: E402
from dbb_format import animation, package, sliders  # noqa: E402

TOL_CM = 1e-5
SMILE = sliders.property_name("CubeFigure:Smile")
SIDE = "corrective of a very long name, as some products have it, for the shoulder on the "
# morph -> (the name it gets, its shape key's: its first 54 bytes in whole letters, "~", 8 digits of hashlib.sha1)
NAMES = {"Stretch": (SIDE + "left", "corrective of a very long name, as some products have ~2abf0205"),
         "BendFix": (SIDE + "right", "corrective of a very long name, as some products have ~87e0b238"),
         "Grin": ("笑" * 30 + "左", "笑" * 18 + "~eddc1fbb"),
         "Squint": ("笑" * 30 + "右", "笑" * 18 + "~2b4399ab")}
SHORT = {n: n for n in NAMES}
WHOLE = {n: name for n, (name, _key) in NAMES.items()}
KEYS = {n: key for n, (_name, key) in NAMES.items()}


def fresh():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    return _ext.install()


class Scene:
    """What an empty scene shows of the generated packages with their morphs called `names`"""

    def __init__(self, tmp, names):
        self.tmp, self.names, self.warnings = tmp, names, []

    def load(self, objs, **options):
        manifest, objects = objs
        for rec in objects.values():
            for m in rec["morphs"]:
                m["name"] = self.names.get(m["name"], m["name"])
            for c in (rec.get("animation") or {}).get("channels", ()):
                if "morph" in c:
                    c["morph"] = self.names[c["morph"]]
        folder = os.path.join(self.tmp, f"package-{len(os.listdir(self.tmp))}")
        package.write_package(folder, manifest, objects)
        r = importlib.import_module(_ext.MODULE + ".importer").import_package(folder, bpy.context, **options)
        self.warnings.append([w for w in r["warnings"] if "cap_base.png" not in w])
        self.arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        self.meshes = [next(o for o in bpy.data.objects if o.type == "MESH" and o.get("dbb_name") == n)
                       for n in ("CubeFigure", "CubeShirt")]
        return r

    def keys(self):
        return [[kb.name for kb in o.data.shape_keys.key_blocks][1:] for o in self.meshes]

    def shown(self):
        return [p for o in self.meshes for p in evaluated_vertices(o)]

    def smile(self, value):
        self.arm[SMILE] = value
        self.arm.update_tag()
        bpy.context.view_layer.update()
        return self.shown()


def run(tmp, names):
    """({step: the points of the figure and its shirt}, {step: the names of their shape keys}, {name of a key of the figure:
    its values in the frames}, the warnings of every import)"""
    shown, keys, values = {}, {}, {}
    fresh()
    s = Scene(tmp, names)
    whole = synth.cube_figure_package(sliders=True, animated=True, shirt=True)
    s.load(whole)
    keys["whole"] = s.keys()
    for f in animation.frames(whole[0]["timeline"]):
        bpy.context.scene.frame_set(f)
        shown[f"frame {f}"] = s.shown()
        for kb in s.meshes[0].data.shape_keys.key_blocks[1:]:
            values.setdefault(kb.name, set()).add(round(kb.value, 4))

    # the sliders of the face come later
    fresh()
    family = synth.cube_slider_family()
    s.load(synth.whole_package(synth.slider_split(family, [synth.EXPRESSIONS])))
    keys["without the face"] = s.keys()
    r = s.load(synth.slider_update_package(family, [synth.FACE]))
    keys["with the face"] = s.keys()
    shown["smile 0"], shown["smile 1"] = s.smile(0.0), s.smile(1.0)
    shown["smile -1"] = s.smile(-1.0)
    kinds = [r.get("update")]

    # the figure once more, with another Stretch
    fresh()
    s.load(synth.cube_figure_package(sliders=True, shirt=True))
    shown["before the shape"] = s.shown()
    manifest, objects = synth.cube_figure_package(sliders=True, shirt=True)
    for rec in objects.values():
        for m in rec["morphs"]:
            if m["name"] == "Stretch":
                m["deltas"] = [[v, x, y + 7.0, z] for v, x, y, z in m["deltas"]]
    r = s.load((manifest, objects), update_figure=True)
    keys["another shape"] = s.keys()
    bpy.context.view_layer.update()
    shown["after the shape"] = s.shown()
    kinds.append(r.get("update"))
    return shown, keys, values, s.warnings, kinds


def long_names(tmp, checks, info):
    short, long = run(tmp, SHORT), run(tmp, WHOLE)
    info["keys"], info["warnings"], info["updates"] = long[1], [short[3], long[3]], [short[4], long[4]]
    info["values"] = {n: sorted(v) for n, v in short[2].items()}
    called = {step: [[KEYS.get(n, n) for n in names] for names in its] for step, its in short[1].items()}
    checks["names of the keys"] = long[1] == called and called["whole"][0] == list(KEYS.values())
    checks["all at most 63 bytes"] = all(len(n.encode("utf-8")) <= 63 for its in long[1].values() for o in its for n in o)
    worst = {step: max_error(points, long[0][step]) for step, points in short[0].items()}
    info["error_cm"] = max(worst.values())
    checks["shown as with short names"] = len(worst) == 18 and max(worst.values()) <= TOL_CM and all(
        len(points) == len(long[0][step]) for step, points in short[0].items())
    checks["values as with short names"] = {KEYS[n]: v for n, v in short[2].items()} == long[2]
    # what the comparison is worth: each key takes several values, and each step shows something else
    checks["every key does something"] = set(short[2]) == set(NAMES) and all(len(v) > 1 for v in short[2].values())
    checks["every step does something"] = all(max_error(short[0][a], short[0][b]) > 0.5 for a, b in (
        ("frame 0", "frame 12"), ("smile 0", "smile 1"), ("smile 0", "smile -1"), ("before the shape", "after the shape")))
    checks["updates"] = short[4] == long[4] == ["sliders", "shape"]
    checks["warnings as with short names"] = short[3] == long[3] == [[]] * 4 + [["only the shape is updated; left out: Hat"]]


def long_sculpt(tmp, checks, info):
    """Daz Studio has it under its own name, sculpts.safe_name, which can be 9 bytes longer than the shape key's"""
    importer = fresh()
    sculpts, sent = (importlib.import_module(f"{_ext.MODULE}.{m}") for m in ("sculpts", "sent"))
    name = sculpts.safe_name("s" * 60 + "笑")

    def known(r):
        obj = bpy.data.objects[r["objects"]["CubeFigure"]["object"]] if r else None
        found = sculpts.shape_key(obj, name) if r else None
        return found is not None and len(name) == 69 and found.name == name[:63] and \
            list(sent.sculpts(obj)) == [name] and abs(found.value - 0.5) < 1e-6

    manifest, objects = synth.cube_figure_package(sliders=True)
    bare = os.path.join(tmp, "no-sculpt")
    package.write_package(bare, manifest, objects)
    fig = objects["CubeFigure"]
    fig["morphs"].append({"name": name, "label": "Sculpt", "group": "/Morphs/DazBlenderBridge", "kind": "shape",
                          "value": 0.5, "min": 0.0, "max": 1.0, "source_url": None, "control": None,
                          "deltas": [[8, 0.0, 3.0, 0.0]]})
    fig["sculpts"] = [{"name": name, "value": 0.5}]
    folder = os.path.join(tmp, "sculpt")
    package.write_package(folder, manifest, objects)
    def load(step, **options):
        try:
            return importer.import_package(folder, bpy.context, **options)
        except KeyError as e:
            info[f"sculpt_raised_{step}"] = repr(e)
            return None

    checks["a long sculpt is known by its name"] = known(load("whole"))
    importer = fresh()
    sculpts, sent = (importlib.import_module(f"{_ext.MODULE}.{m}") for m in ("sculpts", "sent"))
    before = importer.import_package(bare, bpy.context)
    checks["there is none at first"] = not known(before)
    checks["a long sculpt that comes later is, too"] = known(load("later", update_figure=True))


def nested_too_deep(tmp, checks, info):
    """Before root plan item 145 each of these ended Blender itself: no result at all"""
    importer = fresh()
    whole = os.path.join(tmp, "deep")
    package.write_package(whole, *synth.cube_figure_package())
    there = lambda: sorted(x.name for block in (bpy.data.objects, bpy.data.meshes, bpy.data.collections)  # noqa: E731
                           for x in block)
    before, info["deep"] = there(), {}
    for file in ("manifest.json", os.path.join("objects", "CubeFigure.json")):
        path = os.path.join(whole, file)
        with open(path, "rb") as f:
            was = f.read()
        for kind, opening in (("lists", "["), ("dicts", '{"a":')):
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(opening * 20000)
            try:
                importer.import_package(whole, bpy.context)
                message = "imported"
            except Exception as e:  # noqa: BLE001  (the extension's own dbb_format, not this script's)
                message = f"{type(e).__name__}: {e}"
            what = f"{os.path.basename(file)}, {kind}"
            info["deep"][what] = message
            checks[f"nested too deep: {what}"] = message.startswith("PackageError: ") and there() == before and \
                f"{os.path.basename(file)}: not valid UTF-8 JSON: Nested more than 128 levels deep" in message
            if file == "manifest.json":  # the AI tools read it with Python's own json first
                try:
                    importlib.import_module(_ext.MODULE + ".ai.transfer").read_manifest(whole)
                    message = "read"
                except Exception as e:  # noqa: BLE001
                    message = f"{type(e).__name__}: {e}"
                info["deep"][f"{what}, by the AI tools"] = message[:200]
                checks[f"nested too deep: {what}, by the AI tools"] = message.startswith("ToolError: ") and \
                    "cannot be read" in message
        with open(path, "wb") as f:
            f.write(was)
    checks["as it was it comes in"] = bool(importer.import_package(whole, bpy.context)["objects"])


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(prefix="dbb-names-", ignore_cleanup_errors=True) as tmp:
        for part in (nested_too_deep, long_names, long_sculpt):
            part(tmp, checks, info)
    _ext.finish(args, checks, info)


main()
