# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Root plan item 79 in Blender itself, with its interface in Simplified Chinese:

1. the name and description of everything the extension registers (operators, panels, preferences, properties, the
   entries of their lists) come out of Blender's own look-up in Chinese, in the context Blender looks each up in;
2. the same with the language on "Automatic", where that is Chinese (Blender then calls it zh_Hans);
3. what an operator reports is Chinese; what a package's sender and the AI tools get is English;
4. every line the panels put down is Chinese; in an English interface everything is English again.

tests/test_language.py checks the messages themselves, without Blender.

Run: cargo xtask blender-run --version all tests/blender/test_language_synth.py
No Daz content involved (crates/dbb-synth).
"""

import importlib
import os
import re
import sys
import tempfile
import traceback
import types

import bpy

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _ext  # noqa: E402  (also puts src/ on sys.path)
import _synth as synth  # noqa: E402
from dbb_format import package  # noqa: E402

CHINESE = re.compile(r"[\u4e00-\u9fff]")
# names that are the same in Chinese
SAME = {"iFacialMocap", "Daz Studio", "Ropeway", "Unity", "Unreal Engine", "", "1024 px", "2048 px", "4096 px",
        "8192 px", "512 px", "2K", "4K"}


def module(name):
    return importlib.import_module(f"{_ext.MODULE}.{name}")


def set_language(name):
    view = bpy.context.preferences.view
    view.language = name
    view.use_translate_interface = view.use_translate_tooltips = view.use_translate_reports = True


def property_texts(where, prop):
    """(where, text, context) of what Blender shows of a property."""
    out = [(where, prop.name, prop.translation_context or "*"), (f"{where} description", prop.description, "*")]
    for item in getattr(prop, "enum_items", ()):
        out += [(f"{where}.{item.identifier}", item.name, prop.translation_context or "*"),
                (f"{where}.{item.identifier} description", item.description, "*")]
    return out


def registered():
    """(where, text, context) of every text the extension's classes and properties register."""
    daz, panel, top = module("daz"), module("ai.panel"), importlib.import_module(_ext.MODULE)
    out = []
    for cls in (*daz.CLASSES, *panel.CLASSES, top.ROPEWAY_Preferences):
        rna, name = cls.bl_rna, cls.__name__
        if issubclass(cls, bpy.types.Operator):
            out += [(name, cls.bl_label, "Operator"), (f"{name} description", rna.description, "*")]
            group, func = cls.bl_idname.split(".")
            rna = getattr(getattr(bpy.ops, group), func).get_rna_type()  # the class itself has no properties
        elif issubclass(cls, bpy.types.Panel):
            out += [(name, cls.bl_label, "*"), (f"{name} tab", cls.bl_category, "*")]
        for prop in rna.properties:
            if prop.identifier in getattr(cls, "__annotations__", {}) and not prop.is_hidden:
                out += property_texts(f"{name}.{prop.identifier}", prop)
    for owner in (bpy.types.WindowManager, bpy.types.Scene, bpy.types.Object):
        out += [t for prop in owner.bl_rna.properties if prop.identifier.startswith("dbb_")
                and prop.type != "COLLECTION"  # a list the extension draws itself
                for t in property_texts(f"{owner.__name__}.{prop.identifier}", prop)]
    return out


def english_left(texts):
    get = bpy.app.translations.pgettext_iface
    return [f"{where} ({context}): {text}" for where, text, context in texts
            if text not in SAME and not CHINESE.search(get(text, context))]


class Layout:
    """Takes a panel's drawing: what it says, as Blender would show it."""

    def __init__(self, lines=None):
        self.lines = [] if lines is None else lines

    def label(self, text="", translate=True, **_k):
        self.lines.append(bpy.app.translations.pgettext_iface(text) if translate else text)

    label_multiline = label

    def operator(self, name, text=None, translate=True, **_k):
        if text is None:
            group, func = name.split(".")
            text = getattr(getattr(bpy.ops, group), func).get_rna_type().name
        self.lines.append(bpy.app.translations.pgettext_iface(text, "Operator") if translate else text)
        return types.SimpleNamespace()

    def row(self, **_k):
        return Layout(self.lines)

    column = box = row

    def panel(self, *_a, **_k):
        return self, self

    def __getattr__(self, _name):
        return lambda *_a, **_k: types.SimpleNamespace()


def drawn():
    out = {}
    for cls in (*module("daz").CLASSES, *module("ai.panel").CLASSES):
        if issubclass(cls, bpy.types.Panel) and (not hasattr(cls, "poll") or cls.poll(bpy.context)):
            layout = Layout()
            cls.draw(types.SimpleNamespace(layout=layout), bpy.context)
            out[cls.__name__] = layout.lines
    return out


def refused():
    """What an operator that refuses says."""
    try:
        bpy.ops.import_scene.dbb_package(filepath=os.path.join(tempfile.gettempdir(), "no-such-folder", "manifest.json"))
    except RuntimeError as e:
        return str(e)
    return ""


def run(tmp, checks, info):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _ext.install()
    language, link = module("language"), module("link")
    texts = registered()
    info["registered"] = len(texts)
    checks["texts_found"] = len(texts) > 150 and sum("description" in w for w, _t, _c in texts) > 60

    set_language("zh_HANS")
    info["locale"] = bpy.app.translations.locale
    left = english_left(texts)
    info["left"] = left
    checks["registered_in_chinese"] = language.is_chinese() and not left

    set_language("DEFAULT")
    info["automatic"] = bpy.app.translations.locale
    if bpy.app.translations.locale.startswith("zh_Hans"):  # as on a Chinese Windows
        left = english_left(texts)
        info["left_automatic"] = left
        checks["automatic_in_chinese"] = language.is_chinese() and not left

    set_language("zh_HANS")
    said = refused()
    info["refused"] = said
    checks["report_in_chinese"] = "什么都没有改动" in said
    folder = os.path.join(tmp, "warn")
    package.write_package(folder, *synth.person_shirt_alone_package())
    ok, message, warnings = link.import_request({"manifest": os.path.join(folder, "manifest.json"), "options": {}})
    info["reply"] = [message, warnings]
    checks["reply_in_english"] = ok and len(warnings) == 1 and not CHINESE.search(message + warnings[0])
    package.write_package(os.path.join(tmp, "person"), *synth.person_package())
    link.import_request({"manifest": os.path.join(tmp, "person", "manifest.json"), "options": {}})
    link.import_request({"manifest": os.path.join(folder, "manifest.json"), "options": {}})
    package.write_package(os.path.join(tmp, "cube"), *synth.cube_figure_package(sliders=True))
    link.import_request({"manifest": os.path.join(tmp, "cube", "manifest.json"), "options": {}})
    armature = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.get("dbb_sliders"))
    bpy.context.view_layer.objects.active = armature
    lines = drawn()
    info["drawn"] = lines
    known = SAME | {"Tests (2)"}  # a slider group, named by the figure
    left = [f"{panel}: {line}" for panel, ls in lines.items() for line in ls
            if line not in known and (not CHINESE.search(line) or re.search(
                r"[a-z]{3,} [a-z]{2,}|warnings", line.replace("Load from Blender", "")))]  # Daz's menu is in English
    info["drawn_left"] = left
    checks["panels_in_chinese"] = len(lines) >= 3 and sum(map(len, lines.values())) > 10 and not left

    set_language("en_US")
    said = refused()
    lines = [line for ls in drawn().values() for line in ls]
    info["english"] = [said, lines]
    checks["english_interface"] = "nothing was changed" in said and not language.is_chinese() \
        and not any(CHINESE.search(line) for line in lines)


def main():
    args = _ext.script_args()
    checks, info = {}, {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        try:
            run(tmp, checks, info)
        except Exception:
            checks["ran"] = False
            info["error"] = traceback.format_exc()
    _ext.finish(args, checks, info)


main()
