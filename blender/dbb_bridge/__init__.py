"""DazBlenderBridge: exchange packages between Daz Studio and Blender (format/SPEC.md).

File > Import > Daz Exchange Package (manifest.json): a package written by the Daz script "Send to Blender".
File > Export > Daz Morph and Pose: shape keys as Daz morphs and the pose as a Daz pose preset, for the Daz
script "Load from Blender".
"""

import os

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import exporter, importer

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
        ("*", "Daz Morph and Pose"): "Daz 形变和姿势",
        ("Operator", "Export to Daz"): "导出到 Daz",
        ("*", "Export to Daz"): "导出到 Daz",
        ("*", "Write a shape key as a Daz morph and the pose as a Daz pose preset"):
            "把形态键写成 Daz 形变、把姿势写成 Daz 姿势预设",
        ("*", "Daz Content Directory"): "Daz 内容目录",
        ("*", "A content directory mapped in Daz Studio; morphs and poses are saved inside it"):
            "Daz Studio 里已登记的内容目录；形变和姿势存到这里",
        ("*", "Package Folder"): "交换包文件夹",
        ("*", "Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json"):
            "写出文件清单的位置；在 Daz 里运行 Load from Blender 并选它的 manifest.json",
        ("*", "Shape Key"): "形态键",
        ("*", "Shape key to write as a Daz morph (empty: none)"): "要写成 Daz 形变的形态键（留空则不写）",
        ("*", "Morph Group"): "形变分组",
        ("*", "Daz property group of the morph slider"): "形变滑块在 Daz 里的属性分组",
        ("*", "Pose"): "姿势",
        ("*", "Write the armature's pose as a Daz pose preset"): "把骨架的姿势写成 Daz 姿势预设",
        ("*", "Pose Name"): "姿势名称",
        ("*", "Content directory and package folder for exports to Daz"): "导出到 Daz 用的内容目录和交换包文件夹",
    },
}


class DBB_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH",
        description="A content directory mapped in Daz Studio; morphs and poses are saved inside it")

    def draw(self, context):
        self.layout.label(text="Content directory and package folder for exports to Daz")
        self.layout.prop(self, "content_dir")


def _prefs(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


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


class DBB_OT_export_to_daz(bpy.types.Operator):
    """Write a shape key as a Daz morph and the pose as a Daz pose preset"""

    bl_idname = "export_scene.dbb_to_daz"
    bl_label = "Export to Daz"
    bl_options = {"REGISTER"}

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH",
        description="A content directory mapped in Daz Studio; morphs and poses are saved inside it")
    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH",
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    shape_key: StringProperty(name="Shape Key", description="Shape key to write as a Daz morph (empty: none)")
    group: StringProperty(name="Morph Group", description="Daz property group of the morph slider",
                          default=exporter.DEFAULT_GROUP)
    export_pose: BoolProperty(name="Pose", description="Write the armature's pose as a Daz pose preset",
                              default=True)
    pose_name: StringProperty(name="Pose Name")

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def invoke(self, context, event):
        try:
            mesh, arm = exporter.figure_parts(context.active_object)
        except exporter.ExportError_ as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        prefs = _prefs(context)
        if not self.content_dir and prefs:
            self.content_dir = prefs.content_dir
        if not self.package_dir and mesh.get("dbb_package"):
            self.package_dir = os.path.join(mesh["dbb_package"], "to-daz")
        keys = mesh.data.shape_keys
        active = mesh.active_shape_key
        if not self.shape_key and keys and active and active != keys.reference_key:
            self.shape_key = active.name
        if not self.pose_name:
            self.pose_name = (mesh.get("dbb_label") or mesh.name) + " pose"
        self.export_pose = arm is not None and self.export_pose
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        mesh, arm = exporter.figure_parts(context.active_object)
        layout.prop(self, "content_dir")
        layout.prop(self, "package_dir")
        if mesh.data.shape_keys:
            layout.prop_search(self, "shape_key", mesh.data.shape_keys, "key_blocks")
        layout.prop(self, "group")
        row = layout.row()
        row.enabled = arm is not None
        row.prop(self, "export_pose")
        sub = layout.row()
        sub.enabled = arm is not None and self.export_pose
        sub.prop(self, "pose_name")

    def execute(self, context):
        content_dir = bpy.path.abspath(self.content_dir).rstrip("\\/")
        package_dir = bpy.path.abspath(self.package_dir).rstrip("\\/")
        try:
            result = exporter.export_to_daz(
                context, context.active_object, content_dir, package_dir,
                shape_keys=[self.shape_key] if self.shape_key else [], group=self.group,
                export_pose=self.export_pose, pose_name=self.pose_name)
        except Exception as e:  # every refusal is a message, not a traceback
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        prefs = _prefs(context)
        if prefs:
            prefs.content_dir = content_dir
        names = ", ".join(f"{a['type']} {a['name']}" for a in result["assets"])
        self.report({"INFO"}, f"Wrote {names}. In Daz: Load from Blender, then pick "
                              f"{os.path.join(result['package'], 'manifest.json')}")
        return {"FINISHED"}


def menu_func_import(self, context):
    self.layout.operator(DBB_OT_import_package.bl_idname, text="Daz Exchange Package (manifest.json)")


def menu_func_export(self, context):
    self.layout.operator(DBB_OT_export_to_daz.bl_idname, text="Daz Morph and Pose")


CLASSES = (DBB_Preferences, DBB_OT_import_package, DBB_OT_export_to_daz)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)
    bpy.app.translations.register(__package__, TRANSLATIONS)


def unregister():
    bpy.app.translations.unregister(__package__)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
