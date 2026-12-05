"""DazBlenderBridge: import exchange packages written by the Daz Studio script (format/SPEC.md).

File > Import > Daz Exchange Package (manifest.json).
"""

import os

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import importer

# Simplified Chinese UI strings (Blender picks them when the interface language is Chinese)
TRANSLATIONS = {
    "zh_HANS": {
        ("*", "Daz Exchange Package (manifest.json)"): "Daz 交换包 (manifest.json)",
        ("Operator", "Import Daz Exchange Package"): "导入 Daz 交换包",
        ("*", "Import Daz Exchange Package"): "导入 Daz 交换包",
        ("*", "Import a package written by the DazBlenderBridge Daz script"):
            "导入 DazBlenderBridge 的 Daz 脚本写出的交换包",
        ("*", "Apply Daz Pose"): "套用 Daz 姿势",
        ("*", "Pose the armature as it was in Daz Studio"): "按 Daz Studio 里的姿势摆好骨架",
        ("*", "Subdivision"): "细分",
        ("*", "Add a Subdivision Surface modifier where Daz showed SubD"): "Daz 里开着细分的物体加细分修改器",
    },
}


class DBB_OT_import_package(bpy.types.Operator, ImportHelper):
    """Import a package written by the DazBlenderBridge Daz script"""

    bl_idname = "import_scene.dbb_package"
    bl_label = "Import Daz Exchange Package"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".json"
    filter_glob: StringProperty(default="manifest.json", options={"HIDDEN"})
    apply_daz_pose: BoolProperty(
        name="Apply Daz Pose", description="Pose the armature as it was in Daz Studio", default=True)
    subdivision: BoolProperty(
        name="Subdivision", description="Add a Subdivision Surface modifier where Daz showed SubD", default=True)

    def execute(self, context):
        path = self.filepath
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        try:
            result = importer.import_package(folder, context, apply_daz_pose=self.apply_daz_pose,
                                             subdivision=self.subdivision)
        except Exception as e:  # report every failure in the UI instead of a traceback
            self.report({"ERROR"}, f"{type(e).__name__}: {e}")
            return {"CANCELLED"}
        for w in result["warnings"][:20]:
            self.report({"WARNING"}, w)
        self.report({"INFO"}, f"Imported {len(result['objects'])} objects in {result['timings']['total']:.1f} s")
        return {"FINISHED"}


def menu_func_import(self, context):
    self.layout.operator(DBB_OT_import_package.bl_idname, text="Daz Exchange Package (manifest.json)")


def register():
    bpy.utils.register_class(DBB_OT_import_package)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.app.translations.register(__package__, TRANSLATIONS)


def unregister():
    bpy.app.translations.unregister(__package__)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    bpy.utils.unregister_class(DBB_OT_import_package)
