# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Ferry (extension id dbb_bridge): exchange packages between Daz Studio and Blender (format/SPEC.md).

File > Import > Daz Exchange Package (manifest.json): a package written by the Daz script "Send to Blender".
File > Export > Daz Morph and Pose: shape keys as Daz morphs and the pose as a Daz pose preset, for the Daz
script "Load from Blender".
File > Export > Daz Clothing: a mesh made in Blender as clothing for an imported figure (clothing.py).
File > Export > Daz Cameras: the selected cameras, as Daz cameras of the same names (cameras.py, plan item 19.3).
Object > Add Rigify Control Rig (Daz): a Rigify rig that poses an imported Genesis 9 armature (rigify_rig.py).
Object > Transfer Daz Animation to Rigify (Daz): the Daz bones' keys baked onto that rig's controls (rigify_rig.py).
3D View sidebar > Daz: one-click send both ways through the mailbox (link.py), and the figure's Daz sliders.
File > Import > Face Capture for Daz Figure: a Live Link Face CSV or Face Cap TXT on the ARKit names (capture.py).
File > Import > Motion for Daz Figure: a Mixamo (FBX, BVH) or other BVH motion keyed on the figure (motion.py).
3D View sidebar > Daz > Motion: its bones the name tables did not match, and Apply Motion.
3D View sidebar > Daz > Daz Sliders: iFacialMocap live on the ARKit names, recorded as keys on request (live.py).
Object > Bake ARKit Shape Keys (Daz): copies of the figure's meshes with 52 ARKit shape keys (arkit_bake.py).
"""

import importlib
import json
import os
import sys

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ImportHelper


def _show_load_error(message):
    """Ferry's compiled module did not load (plan item 29: Smart App Control, an antivirus, another platform): say why
    in a popup once a window is up, besides the traceback Blender prints. Enabling the extension in Preferences also
    reports the message, but an extension enabled at startup fails silently otherwise."""
    print(f"Ferry: {message}")
    if bpy.app.background:
        return
    tries = [0]

    def popup():
        wm = bpy.context.window_manager
        if wm is None or not wm.windows:
            tries[0] += 1
            return 1.0 if tries[0] < 30 else None

        def draw(menu, _context):
            for line in message.split(". "):
                menu.layout.label(text=line.rstrip("."))

        with bpy.context.temp_override(window=wm.windows[0]):
            wm.popup_menu(draw, title="Ferry could not load", icon='ERROR')
        return None

    bpy.app.timers.register(popup, first_interval=1.0)


# dbb_format, the compiled module, loads first: a failure is reported, not hidden. (`from . import dbb_format` calls a
# missing file a circular import.)
try:
    importlib.import_module(".dbb_format", __package__)
except ImportError as _e:
    _message = (f"Ferry's compiled module (dbb_format) did not load: {str(_e).rstrip('.。')}. It is built for 64-bit "
                f"Windows and Linux (this is {sys.platform}); on Windows, Smart App Control or an antivirus may block it "
                f"(README).")
    _show_load_error(_message)
    # name: Blender's addon_utils.enable reads it (it fails on None)
    raise ImportError(_message, name=__name__ + ".dbb_format", path=_e.path) from _e

from . import arkit_bake, bake, capture, clothing, exporter, hdshape, importer, link, live, motion, rigify_rig, shapes
from .dbb_format import ifacialmocap, retarget

# Simplified Chinese UI strings (Blender picks them when the interface language is Chinese)
TRANSLATIONS = {
    "zh_HANS": {
        ("*", "Daz Exchange Package (manifest.json)"): "Daz 交换包 (manifest.json)",
        ("Operator", "Import Daz Exchange Package"): "导入 Daz 交换包",
        ("*", "Import Daz Exchange Package"): "导入 Daz 交换包",
        ("*", "Import a package written by Ferry's Daz script"): "导入 Ferry 的 Daz 脚本写出的交换包",
        ("*", "Apply Daz Pose"): "套用 Daz 姿势",
        ("*", "Pose the armature as it was in Daz Studio"): "按 Daz Studio 里的姿势摆好骨架",
        ("*", "Subdivision"): "细分",
        ("*", "Add a Subdivision Surface modifier where Daz showed SubD, a Multires modifier with the HD shape "
              "where the package has one"): "Daz 里开着细分的物体加细分修改器；交换包带 HD 形状的加多级精度修改器并套上它",
        ("*", "Animation"): "动画",
        ("*", "Key the animation of Daz Studio's play range where the package has one"):
            "交换包带有动画时，按 Daz Studio 播放范围逐帧打关键帧",
        ("*", "Use Daz Frame Rate"): "使用 Daz 帧率",
        ("*", "Set Active Camera"): "设为当前相机",
        ("*", "Set World and Exposure"): "设置世界环境和曝光",
        ("*", "Light the scene with the package's Iray environment as its world, and give it the exposure of "
              "Iray's tone mapping"): "用交换包里的 Iray 环境作为场景的世界环境照明，并按 Iray 色调映射设置曝光",
        ("*", "Make the package's camera the scene's camera (the one Daz Studio's viewport looked through, "
              "else the first) and its render size the scene's"):
            "把交换包里的相机设为场景相机（Daz Studio 视口正在用的那台，没有就用第一台），渲染尺寸也改成它的",
        ("*", "Give the scene the package's frame rate, frame range and current frame (else the animation is "
              "re-timed to the scene's frame rate)"):
            "把场景的帧率、帧范围和当前帧设成交换包的（否则按场景帧率重新换算动画时间）",
        ("*", "Write the pose at every frame of the frame range (whatever moves the bones counts: keys, "
              "constraints, IK, a Rigify rig); Daz takes the frame rate and range"):
            "把帧范围内每一帧的姿势写出（带动骨骼的一切都算：关键帧、约束、IK、Rigify 控制骨架）；Daz 会改用这里的帧率和范围",
        ("*", "Scene Frame Range"): "场景帧范围",
        ("*", "Export the scene's frame range (its preview range when that is on)"):
            "导出场景的帧范围（开启预览范围时用预览范围）",
        ("*", "First frame to export"): "导出的第一帧",
        ("*", "Last frame to export"): "导出的最后一帧",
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
        ("*", "Write the armature's pose and the Daz sliders' values as a Daz pose preset"):
            "把骨架的姿势和 Daz 滑块的值写成 Daz 姿势预设",
        ("*", "Pose Name"): "姿势名称",
        ("*", "Bake Sculpted Detail"): "烘焙雕刻细节",
        ("*", "Bake what is sculpted on the Multires modifier into displacement maps for the figure's materials"):
            "把多级精度修改器上雕刻的细节烘焙成人物各材质的置换贴图",
        ("*", "Map Size"): "贴图尺寸",
        ("*", "Width and height of each displacement map"): "每张置换贴图的宽高",
        ("*", "Content directory and package folder for exports to Daz"): "导出到 Daz 用的内容目录和交换包文件夹",
        ("Operator", "Add Rigify Control Rig (Daz)"): "添加 Rigify 控制骨架 (Daz)",
        ("*", "Add Rigify Control Rig (Daz)"): "添加 Rigify 控制骨架 (Daz)",
        ("*", "Generate a Rigify rig that poses the imported Genesis 9 armature; its correctives keep following"):
            "生成一套 Rigify 骨架来摆导入的 Genesis 9 骨架的姿势；修正形变照常跟随",
        ("Operator", "Transfer Daz Animation to Rigify (Daz)"): "把 Daz 动画转到 Rigify (Daz)",
        ("*", "Transfer Daz Animation to Rigify (Daz)"): "把 Daz 动画转到 Rigify (Daz)",
        ("*", "Key the Rigify controls, frame by frame, to play the animation on the Daz bones; the limbs are left at "
              "FK, where it matches, and the IK controls follow at the joints; the Daz bones' own keys are muted"):
            "逐帧给 Rigify 控制器打关键帧，重现 Daz 骨骼上的动画；四肢留在 FK（与原动画一致），IK 控制器在关节处对齐；"
            "Daz 骨骼自己的关键帧被静音",
        ("*", "Send to Daz Studio"): "发送到 Daz Studio",
        ("*", "Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)"):
            "让 Daz Studio 马上载入（经它的插件，或在 Load from Blender 里不用选文件）",
        ("Operator", "Send to Daz"): "发送到 Daz",
        ("*", "Send to Daz"): "发送到 Daz",
        ("*", "Export the active shape key and the pose (a mesh made in Blender: as clothing; cameras: as cameras) "
              "to Daz Studio and ask it to load them"):
            "把当前形态键和姿势（Blender 里做的网格则作为服装，相机则作为相机）导出到 Daz Studio 并让它载入",
        ("*", "Selected Cameras"): "选中的相机",
        ("*", "Also send the selected cameras: Daz Studio updates the cameras of the same names, or makes them"):
            "同时发送选中的相机：Daz Studio 更新同名的相机，没有就新建",
        ("*", "Daz Cameras"): "Daz 相机",
        ("Operator", "Export Cameras to Daz"): "导出相机到 Daz",
        ("*", "Export Cameras to Daz"): "导出相机到 Daz",
        ("*", "Send the selected cameras to Daz Studio: it updates the cameras of the same names, or makes them"):
            "把选中的相机发到 Daz Studio：更新同名的相机，没有就新建",
        ("*", "Key what the cameras do over the frame range (moving, zooming, focusing); Daz takes the frame rate "
              "and range"):
            "把相机在帧范围内的变化（移动、变焦、对焦）逐帧打关键帧；Daz 会改用这里的帧率和范围",
        ("*", "Listen for Daz Studio"): "接收 Daz Studio 发来的内容",
        ("*", "Import what Daz Studio's Send to Blender sends, without File > Import"):
            "自动导入 Daz Studio 的 Send to Blender 发来的交换包，不用 File > Import",
        ("*", "Waiting for Daz Studio to load it"): "等 Daz Studio 载入",
        ("*", "No Daz content directory yet: Send to Daz asks"): "还没有 Daz 内容目录：发送到 Daz 时会问",
        ("*", "Listening"): "正在接收",
        ("*", "Not listening"): "未在接收",
        ("*", "Versions differ: install both sides from one Ferry release"):
            "两端版本不同：请用同一个 Ferry 发布包重装两端",
        ("*", "Import Daz Package..."): "导入 Daz 交换包...",
        ("*", "Daz Clothing"): "Daz 服装",
        ("Operator", "Export Clothing to Daz"): "导出服装到 Daz",
        ("*", "Export Clothing to Daz"): "导出服装到 Daz",
        ("*", "Send the mesh to Daz Studio as clothing; Daz fits it to the figure with its Transfer Utility"):
            "把网格作为服装发到 Daz Studio，由 Daz 的 Transfer Utility 穿到人物身上",
        # own words, not Blender's ("Projection" is the camera's): add-on translations apply everywhere
        ("*", "Daz Figure"): "Daz 人物",
        ("*", "The Daz figure the clothing is for (an imported figure at its rest pose)"):
            "服装要穿到的 Daz 人物（导入的人物，处在静止姿势）",
        ("*", "Weight Projection"): "权重来源",
        ("*", "Where Daz takes the clothing's bone weights from"): "Daz 从哪里给服装取骨骼权重",
        ("*", "Weights from the nearest part of the figure: clothing that hugs the body"):
            "取人物身上最近处的权重：适合贴身衣物",
        ("*", "Tight Bodysuit"): "紧身连体衣",
        ("*", "Daz's tight bodysuit template"): "Daz 的紧身连体衣模板",
        ("*", "Loose Bodysuit"): "宽松连体衣",
        ("*", "Daz's loose bodysuit template: shirts and jackets that stand off the body"):
            "Daz 的宽松连体衣模板：离身体有距离的衬衫、外套",
        ("*", "Tight Dress"): "紧身连衣裙",
        ("*", "Daz's tight dress template: weights bridge the legs"): "Daz 的紧身连衣裙模板：两腿之间的权重连起来",
        ("*", "Loose Dress or Skirt"): "宽松连衣裙或裙子",
        ("*", "Daz's loose dress template: skirts and dresses hang between the legs"):
            "Daz 的宽松连衣裙模板：裙子和连衣裙在两腿之间自然垂下",
        ("*", "Footwear"): "鞋",
        ("*", "Daz's footwear template"): "Daz 的鞋模板",
        ("*", "Long Gloves"): "长手套",
        ("*", "Daz's long gloves template"): "Daz 的长手套模板",
        ("*", "Save as Daz Asset"): "存成 Daz 资产",
        ("*", "Daz Mesh Smoothing"): "DAZ 网格平滑",
        ("*", "Give the fitted clothing Daz's mesh smoothing, as Daz's own clothing has: it evens out the clothing in "
              "poses and pushes it out of the figure (Iray renders it)"):
            "给穿好的服装加 DAZ 的网格平滑（DAZ 自带服装都有）：摆姿势时把服装抚平并推出身体（Iray 渲染时生效）",
        ("*", "Daz Smoothing Type"): "DAZ 平滑类型",
        ("*", "Base Shape Matching"): "保持原形（Base Shape Matching）",
        ("*", "Keeps the clothing's own shape, as Daz's own clothing does"): "保持服装原来的形状，DAZ 自带服装用这种",
        ("*", "Generic (Daz)"): "通用（Generic）",
        ("*", "Plain smoothing: evens out a low-poly mesh but changes its shape"): "普通平滑：能抚平低面数网格，但会改变形状",
        ("*", "Daz Smoothing Iterations"): "DAZ 平滑迭代次数",
        ("*", "Collide with the Daz Figure"): "与 DAZ 人物碰撞",
        ("*", "Push the clothing out of the figure it is fitted to"): "把服装推出所穿的人物",
        ("*", "Daz Collision Iterations"): "DAZ 碰撞迭代次数",
        ("*", "Keep Blender's Face Groups"): "保留 Blender 的面组",
    ("*", "With a projection template Daz then deforms it differently"): "用投影模板时，DAZ 里的变形也会因此不同",
        ("*", "Keep the clothing's own face group; off, Daz gives it the figure's, so clicking the clothing in Daz "
              "selects the figure's bone under it"):
            "保留服装自己的面组；不勾时 DAZ 换成人物的面组，在 DAZ 里点服装会选中下面的骨骼",
        ("*", "Daz Content Type"): "DAZ 内容类型",
        ("*", "The kind of clothing, as Daz's content library sorts it"): "服装种类，DAZ 内容库按它分类",
        ("*", "Let Daz save the fitted clothing in the content directory (People/<figure>/Clothing)"):
            "让 Daz 把穿好的服装存进内容目录（People/<人物>/Clothing）",
        ("*", "Daz content directory; with Save as Daz Asset the fitted clothing is saved inside it"):
            "Daz 内容目录；勾选“存成 Daz 资产”时穿好的服装存到这里",
        ("*", "Daz Sliders"): "Daz 滑块",
        ("*", "Search Sliders"): "搜索滑块",
        ("*", "Show the sliders whose name contains this text"): "只显示名字里含这段文字的滑块",
        ("*", "Only Sliders Not at 0"): "只看不为 0 的滑块",
        ("*", "Show only the sliders that are not at 0"): "只显示不为 0 的滑块",
        ("Operator", "Reset Daz Sliders"): "Daz 滑块归零",
        ("*", "Reset Daz Sliders"): "Daz 滑块归零",
        ("*", "Use Daz Limits"): "使用 Daz 限位",
        ("*", "Limit the bones' rotations where Daz limits them (the Daz panel turns the limits off and on)"):
            "在 Daz 开着限位的地方限制骨骼的转动（Daz 面板里可一键开关）",
        ("Operator", "Toggle Daz Limits"): "开关 Daz 限位",
        ("*", "Toggle Daz Limits"): "开关 Daz 限位",
        ("*", "Turn the Daz joint limits of the figure's bones off or on (Rigify's controls have none)"):
            "关闭或打开人物骨骼的 Daz 关节限位（Rigify 控制器没有限位）",
        ("*", "Daz Limits On"): "Daz 限位：开",
        ("*", "Daz Limits Off"): "Daz 限位：关",
        ("*", "Set every Daz slider and ARKit name of the figure to 0, and its shape sliders to the shape sent from Daz"):
            "把人物的所有 Daz 滑块和 ARKit 名字设为 0，身材滑块回到从 Daz 发来时的身材",
        ("Operator", "Apply Shape to Rest Pose"): "应用身材到静止姿势",
        ("*", "Apply Shape to Rest Pose"): "应用身材到静止姿势",
        ("*", "Make the shape the sliders give now the figure's rest shape, as if Daz had sent it at this shape"):
            "把滑块现在给出的身材设为人物的静止身材，如同 Daz 按这个身材发送过来",
        ("*", "The shape sliders are at the rest shape already"): "身材滑块已经是静止身材",
        ("Operator", "Unlock Shape"): "解锁身材",
        ("*", "Unlock Shape"): "解锁身材",
        ("*", "Let the shape sliders move again: the Rigify controls stay at the old joints until the shape is "
              "applied"): "让身材滑块可以再拨：应用身材之前，Rigify 控制器停在旧关节",
        ("*", "No slider matches"): "没有符合的滑块",
        ("*", "Face Capture for Daz Figure (.csv, .txt)"): "Daz 人物的面捕录制 (.csv, .txt)",
        ("Operator", "Import Face Capture"): "导入面捕录制",
        ("*", "Import Face Capture"): "导入面捕录制",
        ("*", "Import Face Capture..."): "导入面捕录制...",
        ("*", "Key the figure's ARKit names from a Live Link Face CSV or a Face Cap TXT recording"):
            "用 Live Link Face 的 CSV 或 Face Cap 的 TXT 录制给人物的 ARKit 名字打关键帧",
        ("*", "Start Frame"): "起始帧",
        ("*", "Scene frame of the recording's first row"): "录制第一行对应的场景帧",
        ("*", "Swap Left and Right"): "左右对调",
        ("*", "Mirror the recording: Left names drive the Right ones, the head turns and tips the other way"):
            "把录制左右镜像：Left 名字驱动 Right 名字，头部转向和侧倾反过来",
        ("*", "Neutral Row"): "中性帧校准",
        ("*", "Measure the face (and head) from one row of the file: the actor's neutral face"):
            "以文件里的某一行（演员的中性表情）为零点量脸部（和头部）",
        ("*", "Row"): "行",
        ("*", "Row of the file (1: the first) with the actor's neutral face"): "文件里演员中性表情所在的行（1 为第一行）",
        ("*", "Head Rotation"): "头部旋转",
        ("*", "Turn the neck and head as the recording's head turns (Genesis 9: neck1 40%, neck2 40%, head 20%)"):
            "按录制里的头部转动转颈和头（Genesis 9：neck1 40%、neck2 40%、head 20%）",
        ("*", "iFacialMocap"): "iFacialMocap",
        ("*", "Phone"): "手机",
        ("*", "IP address iFacialMocap shows on the phone"): "iFacialMocap 在手机上显示的 IP 地址",
        ("*", "Port"): "端口",
        ("*", "UDP port iFacialMocap sends to (the app's default: 49983)"): "iFacialMocap 发送到的 UDP 端口（应用默认 49983）",
        ("Operator", "Start Receiving"): "开始接收",
        ("*", "Start Receiving"): "开始接收",
        ("*", "Drive the figure's ARKit names live from iFacialMocap on a phone"): "用手机上的 iFacialMocap 实时驱动人物的 ARKit 名字",
        ("Operator", "Stop Receiving"): "停止接收",
        ("*", "Stop Receiving"): "停止接收",
        ("*", "Stop receiving from iFacialMocap (a recording under way becomes keys)"): "停止接收 iFacialMocap（正在录制的内容写成关键帧）",
        ("Operator", "Record"): "录制",
        ("*", "Record"): "录制",
        ("*", "Keep every frame received from now on; they become keys at the current frame when recording stops"):
            "从现在起保留收到的每一帧，停止录制时从当前帧起写成关键帧",
        ("Operator", "Stop Recording"): "停止录制",
        ("*", "Stop Recording"): "停止录制",
        ("*", "Write the frames recorded as keys on the ARKit names"): "把录到的帧写成 ARKit 名字的关键帧",
        ("Operator", "Bake ARKit Shape Keys (Daz)"): "烘焙 ARKit 形态键 (Daz)",
        ("*", "Bake ARKit Shape Keys (Daz)"): "烘焙 ARKit 形态键 (Daz)",
        ("*", "Bake ARKit Shape Keys..."): "烘焙 ARKit 形态键...",
        ("*", "Copies of the figure's meshes with one shape key per ARKit name, on a plain armature, for other tools and "
              "FBX; the figure stays as it is"):
            "复制人物的网格，每个 ARKit 名字烘成一个形态键，挂在一副干净的骨架上，供别的工具和 FBX 使用；人物本身不变",
        ("*", "Motion for Daz Figure (.bvh, .fbx)"): "Daz 人物的动作文件 (.bvh, .fbx)",
        ("Operator", "Load Motion for Daz Figure"): "为 Daz 人物载入动作",
        ("*", "Load Motion for Daz Figure"): "为 Daz 人物载入动作",
        ("*", "Load a Mixamo (FBX or BVH) or other BVH motion and match its bones to the figure's"):
            "载入 Mixamo（FBX 或 BVH）或其他 BVH 动作，并把它的骨骼和人物的骨骼对应起来",
        ("*", "Load Motion File..."): "载入动作文件...",
        ("*", "Motion"): "动作",
        ("Operator", "Apply Motion"): "套用动作",
        ("*", "Apply Motion"): "套用动作",
        ("*", "Key the motion on the figure's own bones, frame by frame, turned to the figure's rest pose (its upper "
              "arms and thighs onto the motion's) and scaled to its hips; the Rigify rig, if any, then takes the keys"):
            "把动作逐帧打成人物自己骨骼的关键帧：先按人物的静止姿势校准（上臂和大腿转到动作文件的方向），髋部位移按髋高缩放；"
            "人物有 Rigify 控制骨架时，关键帧再转到控制骨架上",
        ("*", "In Place"): "原地",
        ("*", "Keep the hips over their place: only their up and down moves"): "髋部留在原地：只保留上下移动",
        ("*", "All Bones"): "所有骨骼",
        ("*", "List every bone of the motion, not only those not matched"): "列出动作文件的所有骨骼，而不只是没对上的",
        ("*", "Motion Bone"): "动作骨骼",
        ("*", "Figure Bone"): "人物骨骼",
        ("*", "The figure's bone this motion bone moves (empty: none)"): "这根动作骨骼带动的人物骨骼（留空：不带动）",
        ("*", "Its figure is gone: load the motion again"): "对应的人物已不在场景里：请重新载入动作",
    },
}


def _listen_changed(self, context):
    if self.listen_for_daz and not bpy.app.background:
        link.start(link.mailbox_root())
    else:
        link.stop()


class DBB_Preferences(bpy.types.AddonPreferences):
    bl_idname = __package__

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH",
        description="A content directory mapped in Daz Studio; morphs and poses are saved inside it")
    listen_for_daz: BoolProperty(
        name="Listen for Daz Studio", default=True, update=_listen_changed,
        description="Import what Daz Studio's Send to Blender sends, without File > Import")
    # no mailbox folder (plan item 12.3): Daz Studio's side never saw a folder set here; DBB_MAILBOX still moves both

    def draw(self, context):
        self.layout.label(text="Content directory and package folder for exports to Daz")
        self.layout.prop(self, "content_dir")
        self.layout.prop(self, "listen_for_daz")


def _prefs(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def package_content_dir(mesh):
    """The first existing content directory Daz Studio listed in the package `mesh` came from (plan item 12.2: the
    one install.cmd put the scripts into), else "" (a package written before, or none of them exists)."""
    try:
        dirs = json.loads(mesh.get("dbb_content_dirs") or "[]")
    except ValueError:
        return ""
    return next((d for d in dirs if isinstance(d, str) and os.path.isdir(d)), "")


def content_target(prefs, mesh):
    """(content directory an export saves into, "preferences" / "package" / "")."""
    if prefs and prefs.content_dir:
        return prefs.content_dir, "preferences"
    found = package_content_dir(mesh) if mesh is not None else ""
    return found, "package" if found else ""


def export_defaults(context, obj, prefs):
    """Content directory, package folder, shape key and pose name an export starts from."""
    mesh, arm = exporter.figure_parts(obj)
    # a Multires modifier of the user's own is there to sculpt on; the import's "Daz HD" may hold no sculpt (baking
    # it costs seconds), so that one waits for the box in the dialog
    sculpt = any(m.type == "MULTIRES" and m.total_levels > 0 and m.name != hdshape.MODIFIER for m in mesh.modifiers)
    content_dir, content_from = content_target(prefs, mesh)
    out = {"content_dir": content_dir, "content_from": content_from, "package_dir": "", "shape_key": "",
           "pose_name": (mesh.get("dbb_label") or mesh.name) + " pose", "export_pose": arm is not None,
           "bake_detail": sculpt}
    if mesh.get("dbb_package"):
        out["package_dir"] = os.path.join(mesh["dbb_package"], "to-daz")
    else:
        out["package_dir"] = os.path.join(os.path.dirname(link.mailbox_root()), "to-daz",
                                          exporter.safe_folder(mesh.get("dbb_label") or mesh.name))
    keys = mesh.data.shape_keys
    active = mesh.active_shape_key
    if keys and active and active != keys.reference_key:
        out["shape_key"] = active.name
    return out


class DBB_OT_import_package(bpy.types.Operator, ImportHelper):
    """Import a package written by Ferry's Daz script"""

    bl_idname = "import_scene.dbb_package"
    bl_label = "Import Daz Exchange Package"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".json"
    filter_glob: StringProperty(default="manifest.json", options={"HIDDEN"})
    apply_daz_pose: BoolProperty(
        name="Apply Daz Pose", description="Pose the armature as it was in Daz Studio", default=True)
    subdivision: BoolProperty(
        name="Subdivision", default=True,
        description="Add a Subdivision Surface modifier where Daz showed SubD, a Multires modifier with the HD shape "
                    "where the package has one")
    animation: BoolProperty(
        name="Animation", default=True,
        description="Key the animation of Daz Studio's play range where the package has one")
    set_timeline: BoolProperty(
        name="Use Daz Frame Rate", default=True,
        description="Give the scene the package's frame rate, frame range and current frame (else the animation is "
                    "re-timed to the scene's frame rate)")
    use_daz_limits: BoolProperty(
        name="Use Daz Limits", default=True,
        description="Limit the bones' rotations where Daz limits them (the Daz panel turns the limits off and on)")
    set_camera: BoolProperty(
        name="Set Active Camera", default=True,
        description="Make the package's camera the scene's camera (the one Daz Studio's viewport looked through, "
                    "else the first) and its render size the scene's")
    set_world: BoolProperty(
        name="Set World and Exposure", default=True,
        description="Light the scene with the package's Iray environment as its world, and give it the exposure of "
                    "Iray's tone mapping")

    def execute(self, context):
        path = self.filepath
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        try:
            result = importer.import_package(folder, context, apply_daz_pose=self.apply_daz_pose,
                                             subdivision=self.subdivision, animation=self.animation,
                                             set_timeline=self.set_timeline, set_camera=self.set_camera,
                                             set_world=self.set_world)
        except Exception as e:  # report every failure in the UI instead of a traceback
            self.report({"ERROR"}, f"{type(e).__name__}: {e}")
            return {"CANCELLED"}
        if not self.use_daz_limits:  # plan item 17.3: the import adds them on
            for name in result.get("armatures", {}).values():
                if name in bpy.data.objects:
                    importer.set_limits(bpy.data.objects[name], False)
        for w in result["warnings"][:20]:
            self.report({"WARNING"}, w)
        done = {"pose": "Posed", "sliders": "Added sliders to"}.get(result.get("update"), "Imported")
        self.report({"INFO"}, f"{done} {importer.what_imported(result)} in {result['timings']['total']:.1f} s")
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
    export_pose: BoolProperty(name="Pose",
                              description="Write the armature's pose and the Daz sliders' values as a Daz pose preset",
                              default=True)
    pose_name: StringProperty(name="Pose Name")
    animation: BoolProperty(
        name="Animation", default=False,
        description="Write the pose at every frame of the frame range (whatever moves the bones counts: keys, "
                    "constraints, IK, a Rigify rig); Daz takes the frame rate and range")
    scene_range: BoolProperty(
        name="Scene Frame Range", default=True,
        description="Export the scene's frame range (its preview range when that is on)")
    frame_start: IntProperty(name="Start", default=1, min=0, description="First frame to export")
    frame_end: IntProperty(name="End", default=250, min=0, description="Last frame to export")
    bake_detail: BoolProperty(
        name="Bake Sculpted Detail", default=False,
        description="Bake what is sculpted on the Multires modifier into displacement maps for the figure's "
                    "materials")
    map_size: EnumProperty(name="Map Size", default="2048", description="Width and height of each displacement map",
                           items=[(str(s), f"{s} px", "") for s in bake.SIZES])
    send: BoolProperty(
        name="Send to Daz Studio", default=True,
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")
    cameras: BoolProperty(
        name="Selected Cameras", default=True,
        description="Also send the selected cameras: Daz Studio updates the cameras of the same names, or makes them")

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def invoke(self, context, event):
        try:
            defaults = export_defaults(context, context.active_object, _prefs(context))
        except exporter.ExportError_ as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        for key in ("content_dir", "package_dir", "shape_key", "pose_name"):
            if not getattr(self, key):
                setattr(self, key, defaults[key])
        self.export_pose = defaults["export_pose"] and self.export_pose
        self.bake_detail = defaults["bake_detail"] or self.bake_detail
        if self.scene_range:  # the custom range starts from the scene's
            self.frame_start, self.frame_end = (max(0, v) for v in exporter.scene_frame_range(context.scene))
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
        row = layout.row()
        row.enabled = arm is not None and self.export_pose
        row.prop(self, "animation")
        sub = row.row()
        sub.enabled = self.animation
        sub.prop(self, "scene_range")
        sub = row.row(align=True)
        sub.enabled = self.animation and not self.scene_range
        sub.prop(self, "frame_start")
        sub.prop(self, "frame_end")
        if any(m.type == "MULTIRES" for m in mesh.modifiers):
            row = layout.row()
            row.prop(self, "bake_detail")
            sub = row.row()
            sub.enabled = self.bake_detail
            sub.prop(self, "map_size", text="")
        if _selected_cameras(context):
            layout.prop(self, "cameras")
        layout.prop(self, "send")

    def execute(self, context):
        content_dir = bpy.path.abspath(self.content_dir).rstrip("\\/")
        package_dir = bpy.path.abspath(self.package_dir).rstrip("\\/")
        try:
            result = exporter.export_to_daz(
                context, context.active_object, content_dir, package_dir,
                shape_keys=[self.shape_key] if self.shape_key else [], group=self.group,
                export_pose=self.export_pose, pose_name=self.pose_name, bake_detail=self.bake_detail,
                map_size=int(self.map_size), animation=self.animation and self.export_pose,
                frame_start=None if self.scene_range else self.frame_start,
                frame_end=None if self.scene_range else self.frame_end,
                cameras=_selected_cameras(context) if self.cameras else ())
        except Exception as e:  # every refusal is a message, not a traceback
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        prefs = _prefs(context)
        if prefs:
            prefs.content_dir = content_dir
        _report_sent(self, result, self.send, content_dir)
        return {"FINISHED"}


def _selected_cameras(context):
    """The selected camera objects (the active one first)."""
    out = [o for o in context.selected_objects if o.type == "CAMERA"]
    active = context.active_object
    if active is not None and active.type == "CAMERA" and active not in out:
        out.append(active)
    return sorted(out, key=lambda o: o != active)


def _report_sent(op, result, send, content_dir):
    """Report what was written where and, with `send`, ask Daz to load it (without waiting: the sidebar shows the
    answer). `content_dir` None: nothing went into a content directory (cameras only)."""
    names = ", ".join([f"{a['type']} {a['name']}" for a in result["assets"]]
                      + [f"camera {c['label']}" for c in result.get("cameras", [])])
    if result["assets"]:
        names += f" into {content_dir}"
    manifest = os.path.join(result["package"], "manifest.json")
    for w in result.get("warnings", []):
        op.report({"WARNING"}, w)
    if not send:
        op.report({"INFO"}, f"Wrote {names}. In Daz: Load from Blender, then pick {manifest}")
        return
    try:
        state, text = link.send_to_daz(link.mailbox_root(), manifest, wait=False)
    except OSError as e:
        op.report({"WARNING"}, f"Wrote {names}, but could not send it ({e}). In Daz: Load from Blender, then pick "
                               f"{manifest}")
        return
    if state == "waiting":
        text = "Sent to Daz Studio; the Daz tab in the sidebar shows its answer"
    op.report({"WARNING"} if state == "failed" else {"INFO"}, f"Wrote {names}. {text}")


def _is_own_mesh(obj):
    return obj is not None and obj.type == "MESH" and not obj.get("dbb_id")


class DBB_OT_export_clothing(bpy.types.Operator):
    """Send the mesh to Daz Studio as clothing; Daz fits it to the figure with its Transfer Utility"""

    bl_idname = "export_scene.dbb_clothing_to_daz"
    bl_label = "Export Clothing to Daz"
    bl_options = {"REGISTER"}

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH",
        description="Daz content directory; with Save as Daz Asset the fitted clothing is saved inside it")
    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH",
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    figure: StringProperty(
        name="Daz Figure", description="The Daz figure the clothing is for (an imported figure at its rest pose)")
    projection: EnumProperty(name="Weight Projection", default="figure", items=list(clothing.PROJECTIONS),
                             description="Where Daz takes the clothing's bone weights from")
    save_asset: BoolProperty(
        name="Save as Daz Asset", default=True,
        description="Let Daz save the fitted clothing in the content directory (People/<figure>/Clothing)")
    # plan item 20: the options a Blender session remembers for the next export, as for every operator
    smoothing: BoolProperty(
        name="Daz Mesh Smoothing", default=True,
        description="Give the fitted clothing Daz's mesh smoothing, as Daz's own clothing has: it evens out the "
                    "clothing in poses and pushes it out of the figure (Iray renders it)")
    smoothing_type: EnumProperty(name="Daz Smoothing Type", default="base_shape_matching",
                                 items=list(clothing.SMOOTHING_TYPES))
    smoothing_iterations: IntProperty(name="Daz Smoothing Iterations", default=2, min=1, max=100, soft_max=10)
    collide: BoolProperty(name="Collide with the Daz Figure", default=True,
                          description="Push the clothing out of the figure it is fitted to")
    collision_iterations: IntProperty(name="Daz Collision Iterations", default=3, min=1, max=100, soft_max=10)
    keep_face_groups: BoolProperty(
        name="Keep Blender's Face Groups", default=False,
        description="Keep the clothing's own face group; off, Daz gives it the figure's, so clicking the clothing "
                    "in Daz selects the figure's bone under it")
    content_type: EnumProperty(name="Daz Content Type", default="Follower/Wardrobe", items=list(clothing.CONTENT_TYPES),
                               description="The kind of clothing, as Daz's content library sorts it")
    send: BoolProperty(
        name="Send to Daz Studio", default=True,
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")

    @classmethod
    def poll(cls, context):
        return _is_own_mesh(context.active_object)

    def invoke(self, context, event):
        obj = context.active_object
        if not self.figure:
            fig = clothing.default_figure(context, obj)
            self.figure = fig.name if fig is not None else ""
        prefs = _prefs(context)
        fig = bpy.data.objects.get(self.figure)
        defaults = None
        if fig is not None and clothing.is_figure(fig):
            defaults = export_defaults(context, fig, prefs)
        if not self.content_dir:
            self.content_dir = defaults["content_dir"] if defaults else (prefs.content_dir if prefs else "")
        if not self.package_dir and defaults:
            self.package_dir = defaults["package_dir"]
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        layout.prop_search(self, "figure", context.scene, "objects")
        layout.prop(self, "projection")
        layout.prop(self, "content_type")
        box = layout.box()
        box.prop(self, "smoothing")
        col = box.column()
        col.enabled = self.smoothing
        col.prop(self, "smoothing_type")
        col.prop(self, "smoothing_iterations")
        col.prop(self, "collide")
        row = col.row()
        row.enabled = self.collide
        row.prop(self, "collision_iterations")
        layout.prop(self, "keep_face_groups")
        if self.keep_face_groups and self.projection != "figure":
            layout.label(text="With a projection template Daz then deforms it differently", icon="ERROR")
        layout.prop(self, "content_dir")
        layout.prop(self, "package_dir")
        layout.prop(self, "save_asset")
        layout.prop(self, "send")

    def execute(self, context):
        content_dir = bpy.path.abspath(self.content_dir).rstrip("\\/")
        package_dir = bpy.path.abspath(self.package_dir).rstrip("\\/")
        smoothing = None
        if self.smoothing:
            smoothing = {"type": self.smoothing_type, "iterations": self.smoothing_iterations, "collide": self.collide,
                         "collision_iterations": self.collision_iterations if self.collide else 0}
        try:
            result = clothing.export_clothing(
                context, context.active_object, bpy.data.objects.get(self.figure), content_dir, package_dir,
                projection=self.projection, save_asset=self.save_asset, smoothing=smoothing,
                face_groups="blender" if self.keep_face_groups else "figure", content_type=self.content_type)
        except Exception as e:  # every refusal is a message, not a traceback
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        prefs = _prefs(context)
        if prefs:
            prefs.content_dir = content_dir
        _report_sent(self, result, self.send, content_dir)
        return {"FINISHED"}


def cameras_package_dir():
    """Where a package of cameras goes by default: next to the mailbox, as the figures' packages without one."""
    return os.path.join(os.path.dirname(link.mailbox_root()), "to-daz", "cameras")


class DBB_OT_cameras_to_daz(bpy.types.Operator):
    """Send the selected cameras to Daz Studio: it updates the cameras of the same names, or makes them"""

    bl_idname = "export_scene.dbb_cameras_to_daz"
    bl_label = "Export Cameras to Daz"
    bl_options = {"REGISTER"}

    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH",
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    animation: BoolProperty(
        name="Animation", default=False,
        description="Key what the cameras do over the frame range (moving, zooming, focusing); Daz takes the frame "
                    "rate and range")
    scene_range: BoolProperty(
        name="Scene Frame Range", default=True,
        description="Export the scene's frame range (its preview range when that is on)")
    frame_start: IntProperty(name="Start", default=1, min=0, description="First frame to export")
    frame_end: IntProperty(name="End", default=250, min=0, description="Last frame to export")
    send: BoolProperty(
        name="Send to Daz Studio", default=True,
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")

    @classmethod
    def poll(cls, context):
        return bool(_selected_cameras(context))

    def invoke(self, context, event):
        if not self.package_dir:
            self.package_dir = cameras_package_dir()
        if self.scene_range:
            self.frame_start, self.frame_end = (max(0, v) for v in exporter.scene_frame_range(context.scene))
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "package_dir")
        row = layout.row()
        row.prop(self, "animation")
        sub = row.row()
        sub.enabled = self.animation
        sub.prop(self, "scene_range")
        sub = row.row(align=True)
        sub.enabled = self.animation and not self.scene_range
        sub.prop(self, "frame_start")
        sub.prop(self, "frame_end")
        layout.prop(self, "send")

    def execute(self, context):
        package_dir = bpy.path.abspath(self.package_dir or cameras_package_dir()).rstrip("\\/")
        try:
            result = exporter.export_cameras(
                context, _selected_cameras(context), package_dir, animation=self.animation,
                frame_start=None if self.scene_range else self.frame_start,
                frame_end=None if self.scene_range else self.frame_end)
        except Exception as e:  # every refusal is a message, not a traceback
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        _report_sent(self, result, self.send, None)
        return {"FINISHED"}


class DBB_OT_send_to_daz(bpy.types.Operator):
    """Export the active shape key and the pose (a mesh made in Blender: as clothing; cameras: as cameras) to Daz Studio and ask it to load them"""

    bl_idname = "export_scene.dbb_send_to_daz"
    bl_label = "Send to Daz"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return context.active_object is not None

    def execute(self, context):
        prefs = _prefs(context)
        if _is_own_mesh(context.active_object):  # made in Blender: clothing, the dialog picks figure and weights
            bpy.ops.export_scene.dbb_clothing_to_daz("INVOKE_DEFAULT")
            return {"FINISHED"}
        if context.active_object.type == "CAMERA":  # cameras alone: at the current frame (the dialog keys them)
            r = bpy.ops.export_scene.dbb_cameras_to_daz("EXEC_DEFAULT", package_dir=cameras_package_dir(),
                                                        animation=False, send=True)
            return {"FINISHED"} if "FINISHED" in r else {"CANCELLED"}
        try:
            d = export_defaults(context, context.active_object, prefs)
        except exporter.ExportError_ as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if not d["content_dir"] or not os.path.isdir(bpy.path.abspath(d["content_dir"])):
            # no preference and a package without Daz's content directories (or none exists): the dialog asks once,
            # then it is remembered
            bpy.ops.export_scene.dbb_to_daz("INVOKE_DEFAULT")
            return {"FINISHED"}
        r = bpy.ops.export_scene.dbb_to_daz(
            "EXEC_DEFAULT", content_dir=d["content_dir"], package_dir=d["package_dir"], shape_key=d["shape_key"],
            export_pose=d["export_pose"], pose_name=d["pose_name"], bake_detail=d["bake_detail"], animation=False,
            send=True)
        return {"FINISHED"} if "FINISHED" in r else {"CANCELLED"}


def _send_target(context, prefs):
    """The content directory Send to Daz would save the active figure into, "" when it would ask, None when the active
    object is no figure imported from Daz."""
    obj = context.active_object
    if obj is None or not obj.get("dbb_id") and not (obj.parent and obj.parent.get("dbb_id")):
        return None
    try:
        mesh, _arm = exporter.figure_parts(obj)
    except Exception:  # not a figure part: the panel just leaves the line out
        return None
    return content_target(prefs, mesh)[0]


class DBB_PT_link(bpy.types.Panel):
    bl_label = "Daz Studio"
    bl_idname = "VIEW3D_PT_dbb_link"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Daz"

    def draw(self, context):
        layout = self.layout
        prefs = _prefs(context)
        if prefs:
            layout.prop(prefs, "listen_for_daz")
            root = link.mailbox_root()
            col = layout.column(align=True)
            col.label(text="Listening" if link.is_listening() else "Not listening",
                      icon="CHECKMARK" if link.is_listening() else "X")
            col.label(text=link.daz_status(root))
            others = link.daz_versions_differ(root)
            if others:
                col.label(text="Versions differ: install both sides from one Ferry release", icon="ERROR")
                col.label(text=f"Daz Studio {', '.join(others)}, Blender {exporter.PLUGIN_VERSION}")
        layout.operator(DBB_OT_send_to_daz.bl_idname, icon="EXPORT")
        target = _send_target(context, prefs)
        if target is not None:  # where Send to Daz saves (plan item 12.2)
            layout.label(text=f"Saves into {target}" if target else "No Daz content directory yet: Send to Daz asks",
                         icon="FILE_FOLDER")
        sent = link.sent_status()
        if sent:  # the last send to Daz: waiting (static text, translated), then Daz's answer
            layout.label(text=sent[0], icon=sent[1])
        layout.operator(DBB_OT_import_package.bl_idname, text="Import Daz Package...", icon="IMPORT")
        rig = importer.limits_rig(context.active_object)
        if rig is not None:  # plan item 17.3
            on = bool(importer.limits_state(rig))
            layout.operator(DBB_OT_toggle_limits.bl_idname, text="Daz Limits On" if on else "Daz Limits Off",
                            icon="CON_ROTLIMIT", depress=on)
        if link.last_message() and not (sent and link.last_message().endswith(sent[0])):
            layout.label(text=link.last_message())


class DBB_OT_reset_sliders(bpy.types.Operator):
    """Set every Daz slider and ARKit name of the figure to 0, and its shape sliders to the shape sent from Daz"""

    bl_idname = "object.dbb_reset_sliders"
    bl_label = "Reset Daz Sliders"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return importer.slider_rig(context.active_object) is not None

    def execute(self, context):
        rig = importer.slider_rig(context.active_object)
        locked = importer.shape_lock(rig)
        if locked and bpy.data.objects.get(locked) is None:  # the Rigify rig that locked the shape is gone
            importer.unlock_shapes(rig)
            locked = None
        for s in slider_items(rig):
            if s.get("shape"):
                if not locked:
                    rig[s["prop"]] = float(s["value"])
            else:
                rig[s["prop"]] = 0.0
        rig.update_tag()
        return {"FINISHED"}


class DBB_OT_apply_shape(bpy.types.Operator):
    """Make the shape the sliders give now the figure's rest shape, as if Daz had sent it at this shape"""

    bl_idname = "object.dbb_apply_shape"
    bl_label = "Apply Shape to Rest Pose"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        if rig is None:
            return False
        why = shapes.why_not(rig)
        if why:
            cls.poll_message_set(why)
            return False
        return True

    def execute(self, context):
        rig = importer.slider_rig(context.active_object)
        try:
            r = shapes.apply_shape(context, rig)
        except shapes.ShapeError as e:  # our refusals are messages, not tracebacks
            self.report({"ERROR"}, f"{e}")
            return {"FINISHED"} if e.changed else {"CANCELLED"}  # changed: an undo step to take it back
        for w in r["warnings"]:
            self.report({"WARNING"}, w)
        rebuilt = f"; {r['rigify']['rig']} made again" if r.get("rigify") else ""
        self.report({"INFO"}, f"{rig.name}: shape applied, {r['bones']} bones and {len(r['meshes'])} meshes at the "
                              f"new rest shape{rebuilt}")
        return {"FINISHED"}


class DBB_OT_unlock_shape(bpy.types.Operator):
    """Let the shape sliders move again: the Rigify controls stay at the old joints until the shape is applied"""

    bl_idname = "object.dbb_unlock_shape"
    bl_label = "Unlock Shape"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        return rig is not None and importer.shape_lock(rig) is not None

    def execute(self, context):
        rig = importer.slider_rig(context.active_object)
        importer.unlock_shapes(rig)
        rig.update_tag()
        return {"FINISHED"}


class DBB_OT_toggle_limits(bpy.types.Operator):
    """Turn the Daz joint limits of the figure's bones off or on (Rigify's controls have none)"""

    bl_idname = "object.dbb_toggle_limits"
    bl_label = "Toggle Daz Limits"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return importer.limits_rig(context.active_object) is not None

    def execute(self, context):
        rig = importer.limits_rig(context.active_object)
        importer.set_limits(rig, not importer.limits_state(rig))
        rig.update_tag()
        return {"FINISHED"}


class DBB_OT_import_face_capture(bpy.types.Operator, ImportHelper):
    """Key the figure's ARKit names from a Live Link Face CSV or a Face Cap TXT recording"""

    bl_idname = "import_anim.dbb_face_capture"
    bl_label = "Import Face Capture"
    bl_options = {"REGISTER", "UNDO"}

    filter_glob: StringProperty(default="*.csv;*.txt", options={"HIDDEN"})
    start_frame: IntProperty(name="Start Frame", description="Scene frame of the recording's first row", default=1)
    swap_sides: BoolProperty(
        name="Swap Left and Right",
        description="Mirror the recording: Left names drive the Right ones, the head turns and tips the other way")
    calibrate: BoolProperty(name="Neutral Row",
                            description="Measure the face (and head) from one row of the file: the actor's neutral face")
    neutral_row: IntProperty(name="Row", description="Row of the file (1: the first) with the actor's neutral face",
                             default=1, min=1)
    head_rotation: BoolProperty(
        name="Head Rotation",
        description="Turn the neck and head as the recording's head turns (Genesis 9: neck1 40%, neck2 40%, head 20%)")

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        return rig is not None and bool(importer.arkit_layer(rig)["names"])

    def invoke(self, context, event):
        self.start_frame = context.scene.frame_current
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "start_frame")
        layout.prop(self, "swap_sides")
        row = layout.row()
        row.prop(self, "calibrate")
        sub = row.row()
        sub.enabled = self.calibrate
        sub.prop(self, "neutral_row")
        layout.prop(self, "head_rotation")

    def execute(self, context):
        rig = importer.slider_rig(context.active_object)
        try:
            r = capture.import_capture(context, rig, self.filepath, self.start_frame, self.swap_sides,
                                       self.neutral_row if self.calibrate else 0, self.head_rotation)
        except (OSError, ValueError) as e:
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        for w in r["warnings"]:
            self.report({"WARNING"}, w)
        head = f"; head on {', '.join(r['head_bones'])}" if r["head_bones"] else ""
        self.report({"INFO"}, f"{r['file']}: {r['names']} ARKit names keyed from {r['rows']} rows, frames "
                              f"{r['first_frame']:g} to {r['last_frame']:g}{head}")
        return {"FINISHED"}


class DBB_OT_bake_arkit(bpy.types.Operator):
    """Copies of the figure's meshes with one shape key per ARKit name, on a plain armature, for other tools and FBX; the figure stays as it is"""  # noqa: E501

    bl_idname = "object.dbb_bake_arkit"
    bl_label = "Bake ARKit Shape Keys (Daz)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        return rig is not None and bool(importer.arkit_layer(rig)["names"]) and context.mode == "OBJECT"

    def execute(self, context):
        try:
            r = arkit_bake.bake(context, importer.slider_rig(context.active_object))
        except ValueError as e:
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{r['collection']}: {len(r['objects'])} meshes with {len(r['names'])} ARKit shape keys "
                              f"on {r['armature']} ({r['seconds']:g} s)")
        return {"FINISHED"}


class DBB_OT_face_live_start(bpy.types.Operator):
    """Drive the figure's ARKit names live from iFacialMocap on a phone"""

    bl_idname = "anim.dbb_face_live_start"
    bl_label = "Start Receiving"

    bind: StringProperty(default="0.0.0.0", options={"HIDDEN", "SKIP_SAVE"})  # tests: 127.0.0.1
    phone_port: IntProperty(default=ifacialmocap.PORT, options={"HIDDEN", "SKIP_SAVE"})  # tests: the fake phone's

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        return rig is not None and bool(importer.arkit_layer(rig)["names"]) and not live.is_running()

    def execute(self, context):
        scene = context.scene
        problem = live.start(importer.slider_rig(context.active_object), scene.dbb_ifm_phone, scene.dbb_ifm_port,
                             self.phone_port, self.bind)
        if problem:
            self.report({"ERROR"}, problem)
            return {"CANCELLED"}
        return {"FINISHED"}


class DBB_OT_face_live_stop(bpy.types.Operator):
    """Stop receiving from iFacialMocap (a recording under way becomes keys)"""

    bl_idname = "anim.dbb_face_live_stop"
    bl_label = "Stop Receiving"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return live.is_running()

    def execute(self, context):
        live.stop()
        msg = live.message()
        self.report({msg["level"]}, msg["text"])
        return {"FINISHED"}


class DBB_OT_face_live_record(bpy.types.Operator):
    """Keep every frame received from now on; they become keys at the current frame when recording stops"""

    bl_idname = "anim.dbb_face_live_record"
    bl_label = "Record"

    @classmethod
    def poll(cls, context):
        s = live.status()
        return s is not None and s["recording"] is None

    def execute(self, context):
        problem = live.start_recording(context.scene)
        if problem:
            self.report({"ERROR"}, problem)
            return {"CANCELLED"}
        return {"FINISHED"}


class DBB_OT_face_live_stop_recording(bpy.types.Operator):
    """Write the frames recorded as keys on the ARKit names"""

    bl_idname = "anim.dbb_face_live_stop_recording"
    bl_label = "Stop Recording"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        s = live.status()
        return s is not None and s["recording"] is not None

    def execute(self, context):
        live.stop_recording(context.scene)
        msg = live.message()
        self.report({msg["level"]}, msg["text"])
        return {"FINISHED"}


def draw_live(box, context):
    """The iFacialMocap box of the Daz Sliders panel: the phone, start/stop, record, what is happening."""
    box.label(text="iFacialMocap", icon="OUTLINER_DATA_CAMERA")
    s = live.status()
    if s is None:
        row = box.row(align=True)
        row.prop(context.scene, "dbb_ifm_phone", text="Phone")
        row.prop(context.scene, "dbb_ifm_port", text="Port")
        box.operator(DBB_OT_face_live_start.bl_idname, icon="PLAY")
    else:
        box.label(text=f"{s['phone']}: {s['received']} frames, {s['fps']} fps", icon="RADIOBUT_ON")
        row = box.row(align=True)
        if s["recording"] is None:
            row.operator(DBB_OT_face_live_record.bl_idname, icon="REC")
        else:
            row.operator(DBB_OT_face_live_stop_recording.bl_idname, text=f"Stop Recording ({s['recording']})",
                         icon="SNAP_FACE")
        row.operator(DBB_OT_face_live_stop.bl_idname, icon="PAUSE")
    msg = live.message()
    if msg["text"]:
        icon = {"ERROR": "ERROR", "WARNING": "ERROR"}.get(msg["level"], "INFO")
        col = box.column(align=True)
        for k, line in enumerate(_wrap(msg["text"], 48)):
            col.label(text=line, icon=icon if k == 0 else "BLANK1")


def _wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}" if line else word
    return lines + ([line] if line else [])


ARKIT_GROUP = "ARKit"


def slider_items(rig):
    """What the Daz Sliders panel lists: the ARKit names (format/SPEC.md "ARKit names") first, then the sliders."""
    names = [{"prop": n, "id": n, "label": n, "key": ARKIT_GROUP} for n in importer.arkit_layer(rig)["names"]]
    return names + list(rig["dbb_sliders"])


class DBB_PT_sliders(bpy.types.Panel):
    """The figure's Daz sliders by group (format/SPEC.md "Sliders"): the armature's custom properties."""

    bl_label = "Daz Sliders"
    bl_idname = "VIEW3D_PT_dbb_sliders"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Daz"

    @classmethod
    def poll(cls, context):
        return importer.slider_rig(context.active_object) is not None

    def draw(self, context):
        layout = self.layout
        rig = importer.slider_rig(context.active_object)
        wm = context.window_manager
        row = layout.row(align=True)
        row.prop(wm, "dbb_slider_search", text="", icon="VIEWZOOM")
        row.prop(wm, "dbb_slider_nonzero", text="", icon="FILTER")
        row.operator(DBB_OT_reset_sliders.bl_idname, text="", icon="LOOP_BACK")
        if importer.arkit_layer(rig)["names"]:
            row = layout.row(align=True)
            row.operator(DBB_OT_import_face_capture.bl_idname, text="Import Face Capture...", icon="IMPORT")
            row.operator(DBB_OT_bake_arkit.bl_idname, text="Bake ARKit Shape Keys...", icon="SHAPEKEY_DATA")
            draw_live(layout.box(), context)
        text = wm.dbb_slider_search.strip().lower()
        groups = {}
        for s in slider_items(rig):
            if text and text not in s["label"].lower() and text not in s["id"].lower():
                continue
            if wm.dbb_slider_nonzero and abs(rig.get(s["prop"], 0.0)) < 1e-9:
                continue
            groups.setdefault(s["key"], []).append(s)
        if not groups:
            layout.label(text="No slider matches")
            return
        locked = importer.shape_lock(rig)
        if locked:  # plan item 21.1: the Rigify rig was made at this shape
            layout.label(text=f"Shape locked: {locked} was made at this shape", icon="LOCKED")
            layout.operator(DBB_OT_unlock_shape.bl_idname, icon="UNLOCKED")
        elif any(s.get("shape") for s in rig.get("dbb_sliders", [])):  # plan item 21.2
            layout.operator(DBB_OT_apply_shape.bl_idname, icon="ARMATURE_DATA")
            control = rigify_rig.control_rig(rig)
            if control is not None and importer.changed_shapes(rig):
                layout.label(text=f"{control.name}: controls at the old joints until the shape is applied",
                             icon="INFO")
        for key, items in groups.items():
            title = f"{key.replace('/Pose Controls/', '', 1)} ({len(items)})"
            if text or wm.dbb_slider_nonzero:  # a search shows what it found without opening groups
                body = layout.box()
                body.label(text=title)
            else:
                header, body = layout.panel("dbb_sliders" + "".join(c if c.isalnum() else "_" for c in key),
                                            default_closed=True)
                header.label(text=title)
                if body is None:
                    continue
            col = body.column(align=True)
            for s in items:
                col.prop(rig, importer.prop_path(s["prop"]), text=s["label"], slider=True)


class DBB_OT_add_rigify(bpy.types.Operator):
    """Generate a Rigify rig that poses the imported Genesis 9 armature; its correctives keep following"""

    bl_idname = "object.dbb_add_rigify"
    bl_label = "Add Rigify Control Rig (Daz)"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return obj is not None and obj.type == "ARMATURE" and "dbb_id" in obj

    def execute(self, context):
        try:
            result = rigify_rig.add_rigify(context, context.active_object)
        except Exception as e:  # Rigify's and our refusals are messages, not tracebacks
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        self.report({"INFO"}, ("Rigify was off: enabled it (Edit > Preferences > Add-ons). " if result["rigify_enabled"]
                               else "") + f"{result['rig']}: {result['followed']} Daz bones follow it; IK Stretch "
                                          f"starts off (stretched limbs deform differently in Daz)")
        return {"FINISHED"}


class DBB_OT_rigify_transfer(bpy.types.Operator):
    bl_idname = "object.dbb_rigify_transfer"
    bl_label = "Transfer Daz Animation to Rigify (Daz)"
    bl_description = ("Key the Rigify controls, frame by frame, to play the animation on the Daz bones; the limbs are "
                      "left at FK, where it matches, and the IK controls follow at the joints; the Daz bones' own keys "
                      "are muted")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        if obj is not None and obj.type == "ARMATURE" and "dbb_figure" in obj:
            obj = bpy.data.objects.get(obj["dbb_figure"])
        return obj is not None and obj.type == "ARMATURE" and "dbb_rigify" in obj

    def execute(self, context):
        obj = context.active_object
        daz_rig = bpy.data.objects.get(obj["dbb_figure"]) if "dbb_figure" in obj else obj
        try:
            r = rigify_rig.transfer_animation(context, daz_rig)
        except Exception as e:  # our refusals are messages, not tracebacks
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"{r['rig']}: frames {r['first']}-{r['last']}, {r['controls']} controls keyed, "
                              f"{len(r['limbs'])} limbs left at FK, their IK controls aligned at the joints")
        return {"FINISHED"}


class DBB_OT_load_motion(bpy.types.Operator, ImportHelper):
    """Load a Mixamo (FBX or BVH) or other BVH motion and match its bones to the figure's"""

    bl_idname = "import_anim.dbb_motion"
    bl_label = "Load Motion for Daz Figure"
    bl_options = {"REGISTER", "UNDO"}

    filter_glob: StringProperty(default="*.bvh;*.fbx", options={"HIDDEN"})

    @classmethod
    def poll(cls, context):
        return motion.figure_of(context.active_object) is not None

    def execute(self, context):
        figure = motion.figure_of(context.active_object)
        try:
            source, warnings = motion.load_motion(context, self.filepath)
            m = motion.match_bones(source, figure)
        except (motion.MotionError, RuntimeError) as e:  # Blender's importers raise RuntimeError
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        for w in warnings:
            self.report({"WARNING"}, w)
        if m["missing"]:
            self.report({"WARNING"}, f"not matched: {', '.join(m['missing'])}; set them in the sidebar (Daz > Motion)")
        kind = retarget.SOURCE_LABELS.get(m["source"] or "", "unknown names")
        self.report({"INFO"}, f"{source.name} ({kind}): {len(m['map'])} bones matched to {figure.name}, "
                              f"{len(m['unknown'])} not; Daz > Motion > Apply Motion keys them")
        return {"FINISHED"}


class DBB_OT_apply_motion(bpy.types.Operator):
    bl_idname = "object.dbb_apply_motion"
    bl_label = "Apply Motion"
    bl_description = ("Key the motion on the figure's own bones, frame by frame, turned to the figure's rest pose "
                      "(its upper arms and thighs onto the motion's) and scaled to its hips; the Rigify rig, if any, "
                      "then takes the keys")
    bl_options = {"REGISTER", "UNDO"}

    in_place: BoolProperty(name="In Place", description="Keep the hips over their place: only their up and down moves")

    @classmethod
    def poll(cls, context):
        source = motion.motion_of(context.active_object)
        return source is not None and bpy.data.objects.get(source.get(motion.FIGURE, "")) is not None

    def invoke(self, context, event):
        self.in_place = context.scene.dbb_motion_in_place
        return self.execute(context)

    def execute(self, context):
        source = motion.motion_of(context.active_object)
        figure = bpy.data.objects[source[motion.FIGURE]]
        try:
            r = motion.apply_motion(context, source, figure, in_place=self.in_place)
        except (motion.MotionError, rigify_rig.RigifyError) as e:
            self.report({"ERROR"}, f"{e}")
            return {"CANCELLED"}
        for w in r["warnings"]:
            self.report({"WARNING"}, w)
        rig = f"; the Rigify rig took them ({r['rigify']['controls']} controls)" if r.get("rigify") else ""
        self.report({"INFO"}, f"{figure.name}: {r['bones']} bones keyed, frames {r['first']}-{r['last']}, "
                              f"hips scaled {r['scale']:.3f}{rig} ({r['seconds']:.1f} s)")
        return {"FINISHED"}


class DBB_PT_motion(bpy.types.Panel):
    bl_label = "Motion"
    bl_idname = "VIEW3D_PT_dbb_motion"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Daz"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return motion.motion_of(obj) is not None or motion.figure_of(obj) is not None

    def draw(self, context):
        layout = self.layout
        source = motion.motion_of(context.active_object)
        if source is None:
            layout.operator(DBB_OT_load_motion.bl_idname, text="Load Motion File...", icon="IMPORT")
            return
        figure = bpy.data.objects.get(source.get(motion.FIGURE, ""))
        if figure is None:
            layout.label(text="Its figure is gone: load the motion again", icon="ERROR")
            return
        kind = retarget.SOURCE_LABELS.get(source.get(motion.KIND, ""), "unknown names")
        layout.label(text=f"{source.get(motion.FILE, source.name)} ({kind})", icon="ARMATURE_DATA")
        layout.label(text=f"Onto {figure.name}", icon="OUTLINER_OB_ARMATURE")
        items = source.dbb_motion_bones
        matched = sum(1 for it in items if it.target)
        wm = context.window_manager
        layout.prop(wm, "dbb_motion_all_bones", text=f"All Bones ({matched} of {len(items)} matched)")
        col = layout.column(align=True)
        for it in items:
            if wm.dbb_motion_all_bones or not it.target:
                col.prop_search(it, "target", figure.data, "bones", text=it.source)
        layout.prop(context.scene, "dbb_motion_in_place")
        layout.operator(DBB_OT_apply_motion.bl_idname, icon="ACTION")


def menu_func_object(self, context):
    self.layout.operator(DBB_OT_add_rigify.bl_idname)
    self.layout.operator(DBB_OT_rigify_transfer.bl_idname)
    self.layout.operator(DBB_OT_bake_arkit.bl_idname)


def menu_func_import(self, context):
    self.layout.operator(DBB_OT_import_package.bl_idname, text="Daz Exchange Package (manifest.json)")
    self.layout.operator(DBB_OT_import_face_capture.bl_idname, text="Face Capture for Daz Figure (.csv, .txt)")
    self.layout.operator(DBB_OT_load_motion.bl_idname, text="Motion for Daz Figure (.bvh, .fbx)")


def menu_func_export(self, context):
    self.layout.operator(DBB_OT_export_to_daz.bl_idname, text="Daz Morph and Pose")
    self.layout.operator(DBB_OT_export_clothing.bl_idname, text="Daz Clothing")
    self.layout.operator(DBB_OT_cameras_to_daz.bl_idname, text="Daz Cameras")


CLASSES = (DBB_Preferences, DBB_OT_import_package, DBB_OT_export_to_daz, DBB_OT_export_clothing,
           DBB_OT_cameras_to_daz, DBB_OT_send_to_daz,
           DBB_OT_add_rigify, DBB_OT_rigify_transfer, DBB_OT_reset_sliders, DBB_OT_apply_shape,
           DBB_OT_unlock_shape, DBB_OT_toggle_limits,
           DBB_OT_import_face_capture, DBB_OT_bake_arkit, DBB_OT_face_live_start,
           DBB_OT_face_live_stop, DBB_OT_face_live_record, DBB_OT_face_live_stop_recording, motion.DBB_MotionBone,
           DBB_OT_load_motion, DBB_OT_apply_motion, DBB_PT_link, DBB_PT_sliders, DBB_PT_motion)


def _start_listening():
    prefs = _prefs(bpy.context)
    if prefs and prefs.listen_for_daz:
        link.start(link.mailbox_root())
    return None  # run once


@bpy.app.handlers.persistent
def _stop_live(*_args):
    live.stop(keep_recording=False)  # a new file: the figure and its scene are gone


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.WindowManager.dbb_slider_search = StringProperty(
        name="Search Sliders", description="Show the sliders whose name contains this text",
        options={"TEXTEDIT_UPDATE"})
    bpy.types.WindowManager.dbb_slider_nonzero = BoolProperty(
        name="Only Sliders Not at 0", description="Show only the sliders that are not at 0")
    bpy.types.Object.dbb_motion_bones = CollectionProperty(type=motion.DBB_MotionBone)
    bpy.types.WindowManager.dbb_motion_all_bones = BoolProperty(
        name="All Bones", description="List every bone of the motion, not only those not matched")
    bpy.types.Scene.dbb_motion_in_place = BoolProperty(
        name="In Place", description="Keep the hips over their place: only their up and down moves")
    bpy.types.Scene.dbb_ifm_phone = StringProperty(name="Phone", description="IP address iFacialMocap shows on the phone")
    bpy.types.Scene.dbb_ifm_port = IntProperty(
        name="Port", description="UDP port iFacialMocap sends to (the app's default: 49983)", default=ifacialmocap.PORT,
        min=1, max=65535)
    bpy.app.handlers.load_pre.append(_stop_live)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)
    bpy.types.VIEW3D_MT_object.append(menu_func_object)
    bpy.app.translations.register(__package__, TRANSLATIONS)
    if not bpy.app.background:  # preferences are loaded by the time the timer runs
        bpy.app.timers.register(_start_listening, first_interval=1.0, persistent=True)


def unregister():
    if bpy.app.timers.is_registered(_start_listening):
        bpy.app.timers.unregister(_start_listening)
    link.stop()
    if _stop_live in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(_stop_live)
    live.stop(keep_recording=False)
    bpy.app.translations.unregister(__package__)
    bpy.types.VIEW3D_MT_object.remove(menu_func_object)
    bpy.types.TOPBAR_MT_file_export.remove(menu_func_export)
    bpy.types.TOPBAR_MT_file_import.remove(menu_func_import)
    del bpy.types.Scene.dbb_ifm_port
    del bpy.types.Scene.dbb_ifm_phone
    del bpy.types.Scene.dbb_motion_in_place
    del bpy.types.WindowManager.dbb_motion_all_bones
    del bpy.types.Object.dbb_motion_bones
    del bpy.types.WindowManager.dbb_slider_nonzero
    del bpy.types.WindowManager.dbb_slider_search
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
