# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ropeway contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Daz Studio side of the extension: exchange packages between Daz Studio and Blender (spec/FORMAT.md), as
operators, menu entries and the panels of 3D View sidebar > Ropeway. An extension of its own until root plan item 71.

File > Import > Daz Exchange Package (manifest.json): a package written by the Daz script "Send to Blender".
File > Export > To Daz Studio: Shape and Pose: shape keys as Daz morphs and the pose as a Daz pose preset, for the Daz
script "Load from Blender".
File > Export > Daz Clothing or Prop: a mesh made in Blender as clothing for an imported figure (clothing.py), or the
    selected ones as props (props.py).
File > Export > Daz Cameras: the selected cameras, as Daz cameras of the same names (cameras.py, plan item 19.3).
Object > Add Rigify Control Rig (Daz): a Rigify rig that poses an imported Genesis armature (rigify_rig.py).
Object > Transfer Daz Animation to Rigify (Daz): the Daz bones' keys baked onto that rig's controls (rigify_rig.py).
The Daz Studio panel: one-click send both ways through the mailbox (link.py, listen.py).
File > Import > Face Capture for Daz Figure: a Live Link Face CSV or Face Cap TXT on the ARKit names (capture.py).
File > Import > Motion for Daz Figure: a Mixamo (FBX, BVH) or other BVH motion keyed on the figure (motion.py).
The Motion panel: its bones the name tables did not match, and Apply Motion.
The Daz Sliders panel: the figure's Daz sliders.
The Face Capture panel: a recording's file, and iFacialMocap live on the ARKit names, recorded as keys on request (live.py).
File > Export > Daz Figure for Unity or Unreal: an FBX file, what drives its correctives (engine.py) and its pictures
(engine_textures.py).
"""

import contextlib
import json
import os
import time
import types

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import again, bake, capture, clothing, engine, exporter, hdshape, importer, link, listen, live, motion, picture, props, \
    rigify_rig, rollback, sculpts, sent, shapes
from .ai import tools
from .dbb_format import dson, ifacialmocap, mailbox, retarget
from .language import draw_text, some, ui

# Simplified Chinese for the names, descriptions and fixed texts below (language.py: the other messages)
TRANSLATIONS = {
    "Update the Old One": "更新原来那个",
    ("Give the figure that was there before the shape and materials it has in Daz Studio now, and delete the one that "
     "came in. What was done to the old one in Blender stays, its pose and animation too"):
        "让原来那个人物换成现在 DAZ Studio 里的体形和材质，并删掉新来的那个。原来那个在 Blender 里做过的改动、姿势和动画都保留",
    "Keep Both": "两个都留",
    "Leave both figures in the scene as they are": "两个人物都留在场景里，什么都不改",
    "Send at Rest Pose": "切到静止姿势发送",
    "Show the figure at its rest pose while the clothing is sent, and as before afterwards":
        "发送衣服时让人物先摆成静止姿势，发完照原来的样子",
    ("Send the clothing with the figure shown at its rest pose, and show it as before afterwards. No pose is cleared. "
     "The clothing has to fit the figure there"):
        "发送时让人物显示为静止姿势，发完换回原来的显示，不清除姿势。服装要在静止姿势下合身",
    "From Daz Studio (Ropeway package)": "从 DAZ Studio 导入（Ropeway 交换包）",
    "Import Daz Exchange Package": "导入 DAZ 交换包",
    "Import from Daz Studio": "从 DAZ Studio 导入",  # one-click import's undo step (link.py)
    "Import from Daz Studio (failed)": "从 DAZ Studio 导入（失败）",
    "Import a package written by Ropeway's Daz script": "导入 Ropeway 的 DAZ 脚本写出的交换包",
    "Apply Daz Pose": "套用 DAZ 姿势",
    "Pose the armature as it was in Daz Studio": "按 DAZ Studio 里的姿势摆好骨架",
    "Subdivision": "细分",
    ("Add a Subdivision Surface modifier where Daz showed SubD, a Multires modifier with the HD shape "
     "where the package has one"): "DAZ 里开着细分的物体加细分修改器；交换包带 HD 形状的加多级精度修改器并套上它",
    "Animation": "动画",
    "Key the animation of Daz Studio's play range where the package has one":
        "交换包带有动画时，按 DAZ Studio 播放范围逐帧打关键帧",
    "Use Daz Frame Rate": "使用 DAZ 帧率",
    "Set Active Camera": "设为当前相机",
    "Render with Cycles": "改用 Cycles 渲染",
    "Render this scene with Cycles, which shows Daz Studio's lights as Iray does":
        "用 Cycles 渲染这个场景：DAZ 的灯光在 Cycles 里和 Iray 一样",
    "Set World and Exposure": "设置世界环境和曝光",
    ("Light the scene with the package's Iray environment as its world, and give it the exposure of "
     "Iray's tone mapping"): "用交换包里的 Iray 环境作为场景的世界环境照明，并按 Iray 色调映射设置曝光",
    "Colors as in Daz Studio": "颜色和 DAZ Studio 一致",
    ("Show the scene as Iray's tone mapping shows a render, with the view transform Standard instead of "
     "Blender's own (AgX). Very bright areas turn white sooner"):
        "按 Iray 色调映射出图的样子显示场景：视图变换用 Standard，不用 Blender 默认的 AgX。很亮的地方会更早变成纯白",
    ("Make the package's camera the scene's camera (the one Daz Studio's viewport looked through, "
     "else the first) and its render size the scene's"):
        "把交换包里的相机设为场景相机（DAZ Studio 视口正在用的那台，没有就用第一台），渲染尺寸也改成它的",
    ("Give the scene the package's frame rate, frame range and current frame (else the animation is "
     "re-timed to the scene's frame rate)"):
        "把场景的帧率、帧范围和当前帧设成交换包的（否则按场景帧率重新换算动画时间）",
    ("Write the pose at every frame of the frame range (whatever moves the bones counts: keys, "
     "constraints, IK, a Rigify rig); Daz takes the frame rate and range"):
        "把帧范围内每一帧的姿势写出（带动骨骼的一切都算：关键帧、约束、IK、Rigify 控制骨架）；DAZ 会改用这里的帧率和范围",
    "Scene Frame Range": "场景帧范围",
    "Export the scene's frame range (its preview range when that is on)":
        "导出场景的帧范围（开启预览范围时用预览范围）",
    "First frame to export": "导出的第一帧",
    "Last frame to export": "导出的最后一帧",
    "To Daz Studio: Shape and Pose": "发到 DAZ Studio：形变和姿势",
    "Export to Daz": "导出到 DAZ",
    "Write a shape key as a Daz morph and the pose as a Daz pose preset":
        "把形态键写成 DAZ 形变、把姿势写成 DAZ 姿势预设",
    "A content directory mapped in Daz Studio; morphs and poses are saved inside it":
        "DAZ Studio 里已登记的内容目录；形变和姿势存到这里",
    "Package Folder": "交换包文件夹",
    "Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json":
        "写出文件清单的位置；在 DAZ 里运行 Load from Blender 并选它的 manifest.json",
    "Shape Key": "形态键",
    "Shape Keys": "形态键",
    "Send": "送出",
    "Write this shape key as a Daz morph": "把这个形态键写成 DAZ 形变",
    "Shape keys to write as Daz morphs, instead of the one named": "要写成 DAZ 形变的形态键，有它就不看上面指定的那一个",
    "Sculpt on the Basis": "Basis 上的雕刻",
    "Also send what is sculpted on the Basis: it becomes a shape key in Blender (Undo takes that back) and a morph in "
    "Daz Studio": "把直接雕在 Basis 上的改动也送过去：它在 Blender 里变成一个形态键（可撤销），在 DAZ 里是一个形变",
    "What that shape key and the morph are called": "这个形态键和形变的名字",
    "Sculpt to Shape Key": "雕刻转成形态键",
    "Shape key to write as a Daz morph (empty: none)": "要写成 DAZ 形变的形态键（留空则不写）",
    "Morph Group": "形变分组",
    "Daz property group of the morph slider": "形变滑块在 DAZ 里的属性分组",
    "Daz Pose": "DAZ 姿势",  # Blender's own word for "Pose" would win
    "Write the armature's pose and the Daz sliders' values as a Daz pose preset":
        "把骨架的姿势和 DAZ 滑块的值写成 DAZ 姿势预设",
    "Daz Pose Name": "DAZ 姿势名称",
    "Bake Sculpted Detail": "烘焙雕刻细节",
    "Bake what is sculpted on the Multires modifier into displacement maps for the figure's materials":
        "把多级精度修改器上雕刻的细节烘焙成人物各材质的置换贴图",
    "Map Size": "贴图尺寸",
    "Width and height of each displacement map": "每张置换贴图的宽高",
    "Add Rigify Control Rig (Daz)": "添加 Rigify 控制骨架 (DAZ)",
    "Generate a Rigify rig that poses the imported Genesis 9, 8 or 3 armature; its correctives keep following":
        "生成一套 Rigify 骨架来摆导入的 Genesis 9、8、3 骨架的姿势；修正形变照常跟随",
    "Transfer Daz Animation to Rigify (Daz)": "把 DAZ 动画转到 Rigify (DAZ)",
    ("Key the Rigify controls, frame by frame, to play the animation on the Daz bones; the limbs are left at "
     "FK, where it matches, and the IK controls follow at the joints; the Daz bones' own keys are muted"):
        "逐帧给 Rigify 控制器打关键帧，重现 DAZ 骨骼上的动画；四肢留在 FK（与原动画一致），IK 控制器在关节处对齐；"
        "DAZ 骨骼自己的关键帧被静音",
    "Send to Daz Studio": "发送到 DAZ Studio",
    "Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)":
        "让 DAZ Studio 马上载入（经它的插件，或在 Load from Blender 里不用选文件）",
    "Send to Daz": "发送到 DAZ",
    ("Export the shape keys Daz Studio does not have as they are now (muted ones stay here) and the pose, and ask it to "
     "load them. A mesh made in Blender goes as clothing or a prop, cameras as cameras"):
        "把 DAZ Studio 里还没有或已经改过的形态键（静音的不发）和姿势导出，并让它载入。"
        "Blender 里做的网格作为服装或道具发送，相机作为相机发送",
    "Selected Cameras": "选中的相机",
    "Also send the selected cameras: Daz Studio updates the cameras of the same names, or makes them":
        "同时发送选中的相机：DAZ Studio 更新同名的相机，没有就新建",
    "To Daz Studio: Cameras": "发到 DAZ Studio：相机",
    "Export Cameras to Daz": "导出相机到 DAZ",
    "Send the selected cameras to Daz Studio: it updates the cameras of the same names, or makes them":
        "把选中的相机发到 DAZ Studio：更新同名的相机，没有就新建",
    ("Key what the cameras do over the frame range (moving, zooming, focusing); Daz takes the frame rate "
     "and range"):
        "把相机在帧范围内的变化（移动、变焦、对焦）逐帧打关键帧；DAZ 会改用这里的帧率和范围",
    "Import what Daz Studio's Send to Blender sends, without File > Import":
        "自动导入 DAZ Studio 的 Send to Blender 发来的交换包，不用 File > Import",
    "Not listening for Daz Studio": "没有在接收 DAZ Studio 发来的内容",
    "Connected to Daz Studio": "已连上 DAZ Studio",
    "Daz Studio is not open or not listening": "DAZ Studio 没有打开，或没有在接收",
    "Close Message": "关掉这条消息",
    "Close this message and the warnings and notes that came with it": "关掉这条消息，连同它带来的警告和说明",
    "Face Capture": "面部捕捉",
    "Import Daz Package...": "导入 DAZ 交换包...",
    "Import Sent Package": "导入发来的包",
    "Keep Clothing Out of the Body": "衣服不穿进身体",
    ("Where Daz's mesh smoothing keeps clothing out of the body, add a Shrinkwrap modifier that pushes out the points "
     "inside it when rendering, in any pose (an approximation). In the viewport it is off, as it slows playback: turn "
     "it on in the modifier's header"):
        "DAZ 用网格平滑让衣服不穿进身体的，在 Blender 里加一个缩裹修改器，渲染时把陷进身体的点推出来，什么姿势都管用（近似的效果）。"
        "视口里默认关着，因为会拖慢播放：要看就在修改器标题栏里打开",
    "Import As": "导入方式",
    "Import as New": "作为新的导入",
    "Everything in the package as new objects": "把包里的内容都作为新物体导入",
    "Update Figures": "更新已有的人物",
    "Give the figures already in the scene the shape and materials they have in this package, and keep what was done to "
    "them in Blender": "把场景里已有人物的体形和材质换成这个包里的，在 Blender 里做过的改动留着",
    "Body Shape": "体形",
    "Materials": "材质",  # as Blender has it
    "Figure": "人物",
    "Scene": "场景",
    "Update Figures: Shape": "更新已有的人物：体形",
    "Update Figures: Materials": "更新已有的人物：材质",
    ("Give the figures already in the scene, their clothing and hair the materials they have in this package, except "
     "those edited in Blender, instead of importing them again (only Body Shape matters then)"):
        "把场景里已有的人物、衣服和头发的材质换成这个包里的，在 Blender 里改过的材质留着，不再导入一份（这时别的选项里只有“体形”起作用）",
    ("Give the figures already in the scene the shape they have in this package and keep what was done to them in "
     "Blender, instead of importing them again (only Materials matters then)"):
        "把场景里已有人物的体形换成这个包里的，保留在 Blender 里做过的改动，不再导入一份（这时别的选项里只有“材质”起作用）",
    "Update the figure although what was sculpted on its Basis is lost; shape keys, materials and animation stay":
        "照样更新人物，直接雕在基型上的改动会丢；形态键、材质和动画都保留",
    "Import the last package Daz Studio sent while this Blender was closed, busy or not listening":
        "导入 DAZ Studio 最近一次发来、而当时 Blender 没开、正忙或没在接收的交换包",
    "Send with Options...": "带选项发送...",
    "Add Rigify Control Rig": "添加 Rigify 控制骨架",
    "Take the Animation Along": "动画一起转过去",
    ("When the figure's bones have keys, key the new rig's controls to play them, as Transfer Daz Animation to "
     "Rigify does; without it the figure stands still at the new rig's rest pose"):
        "人物骨骼带有关键帧时，同时给新骨架的控制器打关键帧来播放它们（同“把 DAZ 动画转到 Rigify”）；不勾时人物停在新骨架的静止姿势",
    "To Daz Studio: Clothing or Prop": "发到 DAZ Studio：服装或道具",
    "Export Clothing or Prop to Daz": "导出服装或道具到 DAZ",
    "Send As": "发送为",
    "Clothing": "服装",
    "Prop": "道具",
    "Daz fits the active mesh to a figure, and it moves with the figure": "由 DAZ 把活动网格穿到人物身上，跟着人物动",
    "The selected meshes, each an object of its own where it is now": "选中的每个网格各成一个物体，位置不变",
    "Save in the Content Library": "存进内容库",
    "Also write the props into the content directory (Props/DazBlenderBridge), to load them from Daz's library later":
        "同时把道具写进内容目录（Props/DazBlenderBridge），以后可以从 DAZ 的内容库载入",
    "Send the mesh to Daz Studio as clothing, fitted to a figure there, or the selected meshes as props":
        "把网格作为服装发到 DAZ Studio，由它穿到那里的人物身上；或者把选中的网格作为道具发过去",
    # own words, not Blender's ("Projection" is the camera's): add-on translations apply everywhere
    "Daz Figure": "DAZ 人物",
    "The Daz figure the clothing is for (an imported figure at its rest pose)":
        "服装要穿到的 DAZ 人物（导入的人物，处在静止姿势）",
    "Weight Projection": "权重来源",
    "Where Daz takes the clothing's bone weights from": "DAZ 从哪里给服装取骨骼权重",
    "Weights from the nearest part of the figure: clothing that hugs the body":
        "取人物身上最近处的权重：适合贴身衣物",
    "Tight Bodysuit": "紧身连体衣",
    "Daz's tight bodysuit template": "DAZ 的紧身连体衣模板",
    "Loose Bodysuit": "宽松连体衣",
    "Daz's loose bodysuit template: shirts and jackets that stand off the body":
        "DAZ 的宽松连体衣模板：离身体有距离的衬衫、外套",
    "Tight Dress": "紧身连衣裙",
    "Daz's tight dress template: weights bridge the legs": "DAZ 的紧身连衣裙模板：两腿之间的权重连起来",
    "Loose Dress or Skirt": "宽松连衣裙或裙子",
    "Daz's loose dress template: skirts and dresses hang between the legs":
        "DAZ 的宽松连衣裙模板：裙子和连衣裙在两腿之间自然垂下",
    "Footwear": "鞋",
    "Daz's footwear template": "DAZ 的鞋模板",
    "Long Gloves": "长手套",
    "Daz's long gloves template": "DAZ 的长手套模板",
    "Save as Daz Asset": "存成 DAZ 资产",
    "Advanced": "高级",  # as Blender has it
    "Daz Mesh Smoothing": "DAZ 网格平滑",
    ("Give the fitted clothing Daz's mesh smoothing, as Daz's own clothing has: it evens out the clothing in "
     "poses and pushes it out of the figure (Iray renders it)"):
        "给穿好的服装加 DAZ 的网格平滑（DAZ 自带服装都有）：摆姿势时把服装抚平并推出身体（Iray 渲染时生效）",
    "Daz Smoothing Type": "DAZ 平滑类型",
    "Base Shape Matching": "保持原形（Base Shape Matching）",
    "Keeps the clothing's own shape, as Daz's own clothing does": "保持服装原来的形状，DAZ 自带服装用这种",
    "Generic (Daz)": "通用（Generic）",
    "Plain smoothing: evens out a low-poly mesh but changes its shape": "普通平滑：能抚平低面数网格，但会改变形状",
    "Daz Smoothing Iterations": "DAZ 平滑迭代次数",
    "Collide with the Daz Figure": "与 DAZ 人物碰撞",
    "Push the clothing out of the figure it is fitted to": "把服装推出所穿的人物",
    "Daz Collision Iterations": "DAZ 碰撞迭代次数",
    "Keep Blender's Face Groups": "保留 Blender 的面组",
    "With a projection template Daz then deforms it differently": "用投影模板时，DAZ 里的变形也会因此不同",
    ("Keep the clothing's own face group; off, Daz gives it the figure's, so clicking the clothing in Daz "
     "selects the figure's bone under it"):
        "保留服装自己的面组；不勾时 DAZ 换成人物的面组，在 DAZ 里点服装会选中下面的骨骼",
    "Daz Content Type": "DAZ 内容类型",
    "Wardrobe": "服装",
    "Shirt": "上衣",
    "Pant": "裤子",
    "Skirt": "裙子",
    "Dress": "连衣裙",
    "Full-Body": "全身",
    "Outerwear/Top": "外套/上装",
    "Outerwear/Bottom": "外套/下装",
    "Underwear/Top": "内衣/上装",
    "Underwear/Bottom": "内衣/下装",
    "Socks": "袜子",
    "Gloves": "手套",
    "Headwear": "帽子头饰",
    "The kind of clothing, as Daz's content library sorts it": "服装种类，DAZ 内容库按它分类",
    "Let Daz save the fitted clothing in the content directory (People/<figure>/Clothing)":
        "让 DAZ 把穿好的服装存进内容目录（People/<人物>/Clothing）",
    "Daz content directory; with Save as Daz Asset the fitted clothing is saved inside it":
        "DAZ 内容目录；勾选“存成 DAZ 资产”时穿好的服装存到这里",
    "Daz Sliders": "DAZ 滑块",
    "Search Sliders": "搜索滑块",
    "Show the sliders whose name contains this text": "只显示名字里含这段文字的滑块",
    "Only Sliders Not at 0": "只看不为 0 的滑块",
    "Show only the sliders that are not at 0": "只显示不为 0 的滑块",
    "Reset Daz Sliders": "DAZ 滑块归零",
    "Use Daz Limits": "使用 DAZ 限位",
    "Limit the bones' rotations where Daz limits them (the Daz panel turns the limits off and on)":
        "在 DAZ 开着限位的地方限制骨骼的转动（DAZ 面板里可一键开关）",
    "Toggle Daz Limits": "开关 DAZ 限位",
    "Turn the Daz joint limits of the figure's bones off or on (Rigify's controls have none)":
        "关闭或打开人物骨骼的 DAZ 关节限位（Rigify 控制器没有限位）",
    "Daz Limits On": "DAZ 限位：开",
    "Daz Limits Off": "DAZ 限位：关",
    "Set every Daz slider and ARKit name of the figure to 0, and its shape sliders to the shape sent from Daz":
        "把人物的所有 DAZ 滑块和 ARKit 名字设为 0，体形滑块回到从 DAZ 发来时的体形",
    "Apply Shape to Rest Pose": "应用体形到静止姿势",
    "Make the shape the sliders give now the figure's rest shape, as if Daz had sent it at this shape":
        "把滑块现在给出的体形设为人物的静止体形，如同 DAZ 按这个体形发送过来",
    "Unlock Shape": "解锁体形",
    ("Let the shape sliders move again: the Rigify controls stay at the old joints until the shape is "
     "applied"): "让体形滑块可以再拨：应用体形之前，Rigify 控制器停在旧关节",
    "No slider matches": "没有符合的滑块",
    "Face Capture for Daz Figure (.csv, .txt)": "DAZ 人物的面捕录制 (.csv, .txt)",
    "Import Face Capture": "导入面捕录制",
    "Import Face Capture...": "导入面捕录制...",
    "Key the figure's ARKit names from a Live Link Face CSV or a Face Cap TXT recording":
        "用 Live Link Face 的 CSV 或 Face Cap 的 TXT 录制给人物的 ARKit 名字打关键帧",
    "Start Frame": "起始帧",
    "Scene frame of the recording's first row": "录制第一行对应的场景帧",
    "Swap Left and Right": "左右对调",
    "Mirror the recording: Left names drive the Right ones, the head turns and tips the other way":
        "把录制左右镜像：Left 名字驱动 Right 名字，头部转向和侧倾反过来",
    "Neutral Row": "中性帧校准",
    "Measure the face (and head) from one row of the file: the actor's neutral face":
        "以文件里的某一行（演员的中性表情）为零点量脸部（和头部）",
    "Row": "行",
    "Row of the file (1: the first) with the actor's neutral face": "文件里演员中性表情所在的行（1 为第一行）",
    "Head Rotation": "头部旋转",
    ("Turn the neck and head as the recording's head turns: lower neck 40%, upper neck 40%, head 20%; the others take "
     "over what a bone's Daz limits stop"):
        "按录制里的头部转动转颈和头：下颈 40%、上颈 40%、头 20%；某一节转到 DAZ 的限位后，其余的由另外两节补上",
    "iFacialMocap": "iFacialMocap",
    "Phone": "手机",
    "IP address iFacialMocap shows on the phone": "iFacialMocap 在手机上显示的 IP 地址",
    "Port": "端口",
    "UDP port iFacialMocap sends to (the app's default: 49983)": "iFacialMocap 发送到的 UDP 端口（应用默认 49983）",
    "Start Receiving": "开始接收",
    "Drive the figure's ARKit names live from iFacialMocap on a phone": "用手机上的 iFacialMocap 实时驱动人物的 ARKit 名字",
    "Stop Receiving": "停止接收",
    "Stop receiving from iFacialMocap (a recording under way becomes keys)": "停止接收 iFacialMocap（正在录制的内容写成关键帧）",
    "Record": "录制",
    "Keep every frame received from now on; they become keys at the current frame when recording stops":
        "从现在起保留收到的每一帧，停止录制时从当前帧起写成关键帧",
    "Stop Recording": "停止录制",
    "Write the frames recorded as keys on the ARKit names": "把录到的帧写成 ARKit 名字的关键帧",
    "Export Daz Figure for Unity or Unreal": "导出 DAZ 人物给 Unity 或 Unreal",
    "Daz Figure for Unity or Unreal (.fbx)": "给 Unity 或 Unreal 的 DAZ 人物 (.fbx)",
    "Export for Unity or Unreal...": "导出给 Unity 或 Unreal...",
    ("The figure as it is now, without its pose, as an FBX file with its shape keys, and beside it a .json file that "
     "says which bones drive the correctives; the figure stays as it is"):
        "把人物按现在的体形、不带姿势导出为带形态键的 FBX 文件，旁边另写一个 .json 文件说明修正形态由哪些骨骼带动；"
        "人物本身不变",
    "Game Engine": "游戏引擎",
    "Pictures": "贴图",
    "As in Blender": "和 Blender 里一样",
    ("The materials painted as base colour, normal and mask pictures of up to this size, in a Textures folder beside the "
     "file, one set for each UV tile: about half a minute at 2K; or the pictures the materials have"):
        "把材质烘成基础色、法线和遮罩贴图，最大到这个尺寸，放在文件旁的 Textures 文件夹里，每个 UV 区块一套，2K 约需半分钟；"
        "也可以沿用材质原来的贴图",
    "Which program reads the file: its axes, how many bones move a vertex and what its pictures hold":
        "由哪个程序读这个文件：决定坐标轴、一个顶点最多由几根骨骼带动，以及贴图各通道放什么",
    "Other Face and Pose Sliders": "其他面部和姿势滑块",
    "The figure's other sliders as shape keys too, but those that turn bones of the body":
        "人物的其他滑块也导出成形态键，会转动身体骨骼的除外",
    "Bake the scene's frame range, or its preview range while that is on: the bones, the shape keys and the figure's place":
        "把场景的帧范围（开启预览范围时用预览范围）逐帧写进文件：骨骼、形态键和人物的位置",
    "Motion for Daz Figure (.bvh, .fbx)": "DAZ 人物的动作文件 (.bvh, .fbx)",
    "Load Motion for Daz Figure": "为 DAZ 人物载入动作",
    "Load a Mixamo (FBX or BVH) or other BVH motion and match its bones to the figure's":
        "载入 Mixamo（FBX 或 BVH）或其他 BVH 动作，并把它的骨骼和人物的骨骼对应起来",
    "Load Motion File...": "载入动作文件...",
    "Motion": "运动",
    "Apply Motion": "套用动作",
    ("Key the motion on the figure's own bones, frame by frame, turned to the figure's rest pose (its upper "
     "arms and thighs onto the motion's) and scaled to its hips; the Rigify rig, if any, then takes the keys"):
        "把动作逐帧打成人物自己骨骼的关键帧：先按人物的静止姿势校准（上臂和大腿转到动作文件的方向），髋部位移按髋高缩放；"
        "人物有 Rigify 控制骨架时，关键帧再转到控制骨架上",
    "In Place": "原地",
    "Keep the hips over their place: only their up and down moves": "髋部留在原地：只保留上下移动",
    "All Bones": "所有骨骼",
    "List every bone of the motion, not only those not matched": "列出动作文件的所有骨骼，而不只是没对上的",
    "Motion Bone": "动作骨骼",
    "Figure Bone": "人物骨骼",
    "The figure's bone this motion bone moves (empty: none)": "这根动作骨骼带动的人物骨骼（留空：不带动）",
    "Its figure is gone: load the motion again": "对应的人物已不在场景里：请重新载入动作",
    **{f"Daz content type {t[0]}": f"DAZ 内容类型 {t[0]}" for t in clothing.CONTENT_TYPES},
}


SHOWN = 12  # of the warnings and notes that came with the last message, in the sidebar
REPORTED = 20  # ... and by the operator that imported it


def _say(op, level, text, warnings=(), notes=()):
    """Report `text` after `notes` and `warnings`, in the language of Blender's interface."""
    for n in notes:
        op.report({"INFO"}, ui(n))
    for w in warnings:
        op.report({"WARNING"}, ui(w))
    op.report({level}, ui(text))


def _say_import(op, ok, message, warnings, notes=()):
    """Report what an import said, which link.show_message has put into the system console in full."""
    reported = warnings[:REPORTED]
    if len(warnings) > REPORTED:
        reported.append(f"... and {len(warnings) - REPORTED} more (in the system console)")
    _say(op, "INFO" if ok else "ERROR", message, reported, notes[:REPORTED])


def _prefs(context):
    addon = context.preferences.addons.get(__package__)
    return addon.preferences if addon else None


def package_content_dir(mesh):
    """The first existing content directory Daz Studio listed in the package `mesh` came from (plan item 12.2: the
    one the installer put the scripts into), else "" (a package written before, or none of them exists)."""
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


def figure_package_dir(mesh):
    """Where a package of the figure `mesh` goes by default: beside the one it came in, or where those without one go."""
    if mesh.get("dbb_package"):
        return os.path.join(mesh["dbb_package"], "to-daz")
    return os.path.join(link.package_root(), exporter.safe_folder(mesh.get("dbb_label") or mesh.name))


def export_defaults(context, obj, prefs):
    """Content directory, package folder, shape key and pose name an export starts from. `left_out`: why the active
    shape key is not the one to send ("" when it is, or none is active): one of Daz's own, or one that moves nothing
    (plan item 75; plan_export refuses them when they are named outright). `basis_name`: a name for what is sculpted on
    the Basis, "" when nothing is."""
    mesh, arm = exporter.figure_parts(obj)
    if mesh.mode == "EDIT":  # its changes are not in the mesh data yet
        mesh.update_from_editmode()
    # a Multires modifier of the user's own is there to sculpt on; the import's "Daz HD" may hold no sculpt (baking
    # it costs seconds), so that one waits for the box in the dialog
    sculpt = any(m.type == "MULTIRES" and m.total_levels > 0 and m.name != hdshape.MODIFIER for m in mesh.modifiers)
    content_dir, content_from = content_target(prefs, mesh)
    out = {"content_dir": content_dir, "content_from": content_from, "package_dir": figure_package_dir(mesh), "shape_key": "",
           "pose_name": exporter.figure_label(mesh, arm) + " pose", "export_pose": arm is not None,
           "bake_detail": sculpt, "left_out": "", "basis_name": ""}
    if any(sculpts.on_basis(o) is not None for o in exporter.welded_group(mesh)):
        out["basis_name"] = sculpts.free_name(exporter.welded_group(mesh), bpy.path.abspath(content_dir or ""),
                                              dson.DEFAULT_AUTHOR)
    keys = mesh.data.shape_keys
    active = mesh.active_shape_key
    if keys and active and active != keys.reference_key:
        if exporter.of_daz(active.name, exporter.daz_morph_names(mesh)):
            out["left_out"] = f"Shape key {active.name!r} is Daz's own morph: not sent"
        elif keys.use_relative and not exporter.moves(mesh, active.name):
            out["left_out"] = f"Shape key {active.name!r} moves no vertex: not sent"
        else:
            out["shape_key"] = active.name
    return out


def cannot_send(context, own=True):
    """Why nothing of the active object can go to Daz Studio, "" when something can; `own`: a mesh made in Blender and a
    camera can, too."""
    obj = context.active_object
    if obj is None:
        return "Select what to send: a figure from Daz Studio, a mesh or a camera" if own else \
            "Select a figure from Daz Studio"
    if own and (_is_own_mesh(obj) or obj.type == "CAMERA"):
        return ""
    try:
        exporter.figure_parts(obj)
    except exporter.ExportError_:
        return f"{obj.name} cannot go to Daz Studio: select a figure from there, a mesh or a camera" if own else \
            f"{obj.name} is no figure from Daz Studio: select one"
    return ""


def _can_send(cls, context, own=True):
    """An operator's poll(): the button is grey for what cannot go, and its tooltip says why."""
    why = cannot_send(context, own)
    if why:
        cls.poll_message_set(ui(why))
    return not why


def content_trouble(path):
    """Why an export cannot save into the content directory `path`, "" when it can."""
    if not path:
        return "Choose a Daz content directory: what is sent is saved in it"
    return "" if os.path.isdir(bpy.path.abspath(path)) else "This folder does not exist"


def package_trouble(path, content_dir=""):
    """Why a package cannot be written to the folder `path`, "" when it can."""
    if not path:
        return "Choose a package folder"
    at = os.path.abspath(bpy.path.abspath(path))
    if content_dir and exporter.is_inside(at, os.path.abspath(bpy.path.abspath(content_dir))):
        return "put the package folder outside the content directory (Daz would list it as content)"
    while not os.path.lexists(at):  # made when it is written, if what is above it is there
        at, below = os.path.dirname(at), at
        if at == below:
            break
    return "" if os.path.isdir(at) else "This folder cannot be made: choose another one"


class _StartsFresh:
    """What belongs to one object or scene (those properties have SKIP_SAVE, so Blender does not start the next dialog
    from them) starts from that one, unless the caller gave it."""

    _outside = frozenset()  # folders the open dialog asks about outside Advanced

    def start_from(self, values):
        for key, value in values.items():
            if not self.properties.is_property_set(key):
                setattr(self, key, value)

    def start_dir(self, content_dir):
        """The content directory the dialog offers; keep_dir remembers another one."""
        self.start_from({"content_dir": content_dir})
        self._offered = self.content_dir

    def keep_dir(self, context, content_dir):
        """Put the content directory the user chose in the dialog into the preferences. One the dialog offered, or one
        a script or the one-click send gave, does not go there: it would be used for every figure from then on."""
        offered, prefs = getattr(self, "_offered", None), _prefs(context)
        if prefs and offered is not None and content_dir != bpy.path.abspath(offered).rstrip("\\/"):
            prefs.content_dir = content_dir

    def troubles(self, needs_content=True):
        """What is wrong with the dialog's folders: {the property's name: why, "" when nothing is}."""
        out = {}
        if needs_content:
            out["content_dir"] = content_trouble(self.content_dir)
        out["package_dir"] = package_trouble(self.package_dir, self.content_dir if needs_content else "")
        return out

    def draw_folders(self, layout, needs_content=True):
        """Root plan item 109: the folders that are nothing to ask about stay under Advanced (draw_advanced); one that
        cannot be used is here, with why, and stays here while the dialog is open."""
        for name, why in self.troubles(needs_content).items():
            if why:
                self._outside = {*self._outside, name}
            if name in self._outside:
                layout.prop(self, name)
            if why:
                layout.label(text=ui(why), icon="ERROR", translate=False)

    def draw_advanced(self, layout, idname, needs_content=True):
        """The panel of what is seldom changed, with the folders; its body, None while it is folded."""
        header, more = layout.panel(idname, default_closed=True)
        header.label(text="Advanced")
        if more is not None:
            for name in self.troubles(needs_content):
                if name not in self._outside:
                    more.prop(self, name)
        return more

    def start_range(self, context):
        """The custom frame range starts from the scene's."""
        first, last = (max(0, v) for v in exporter.scene_frame_range(context.scene))
        self.start_from({"frame_start": first, "frame_end": last})


def _ask_update(op, value):
    """The import's `what` was chosen: both parts of an update, or none."""
    if value != int(op.update_figure or op.update_materials):
        op.update_figure = op.update_materials = bool(value)


class DBB_OT_import_package(_StartsFresh, bpy.types.Operator, ImportHelper):
    """Import a package written by Ropeway's Daz script"""

    bl_idname = "import_scene.dbb_package"
    bl_label = "Import Daz Exchange Package"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".json"
    filter_glob: StringProperty(default="manifest.json", options={"HIDDEN"})
    # root plan item 109: the dialog's first question, which is what update_figure and update_materials say together
    what: EnumProperty(
        name="Import As", options={"SKIP_SAVE", "HIDDEN"},
        items=[("NEW", "Import as New", "Everything in the package as new objects"),
               ("UPDATE", "Update Figures", "Give the figures already in the scene the shape and materials they have in "
                                            "this package, and keep what was done to them in Blender")],
        get=lambda self: int(self.update_figure or self.update_materials), set=_ask_update)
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
    # these three start as a one-click send has them (link.default_look, rule M18)
    set_camera: BoolProperty(
        name="Set Active Camera", default=True, options={"SKIP_SAVE"},
        description="Make the package's camera the scene's camera (the one Daz Studio's viewport looked through, "
                    "else the first) and its render size the scene's")
    set_world: BoolProperty(
        name="Set World and Exposure", default=True, options={"SKIP_SAVE"},
        description="Light the scene with the package's Iray environment as its world, and give it the exposure of "
                    "Iray's tone mapping")
    match_colors: BoolProperty(
        name="Colors as in Daz Studio", default=True, options={"SKIP_SAVE"},
        description="Show the scene as Iray's tone mapping shows a render, with the view transform Standard instead of "
                    "Blender's own (AgX). Very bright areas turn white sooner")
    collision: BoolProperty(
        name="Keep Clothing Out of the Body", default=True,
        description="Where Daz's mesh smoothing keeps clothing out of the body, add a Shrinkwrap modifier that pushes "
                    "out the points inside it when rendering, in any pose (an approximation). In the viewport it is off, "
                    "as it slows playback: turn it on in the modifier's header")
    update_figure: BoolProperty(
        name="Update Figures: Shape", default=False, options={"SKIP_SAVE"},
        description="Give the figures already in the scene the shape they have in this package and keep what was done "
                    "to them in Blender, instead of importing them again (only Materials matters then)")
    update_materials: BoolProperty(
        name="Update Figures: Materials", default=False, options={"SKIP_SAVE"},
        description="Give the figures already in the scene, their clothing and hair the materials they have in this "
                    "package, except those edited in Blender, instead of importing them again (only Body Shape matters then)")

    def invoke(self, context, event):
        self.start_from(link.default_look(context))
        return ImportHelper.invoke(self, context, event)

    def draw(self, context):
        layout = self.layout
        layout.row().prop(self, "what", expand=True)
        update = self.update_figure or self.update_materials
        row = layout.row()
        row.enabled = update
        row.prop(self, "update_figure", text="Body Shape")
        row.prop(self, "update_materials", text="Materials")
        header, figure = layout.panel("dbb_import_figure")
        header.label(text="Figure")
        header, scene = layout.panel("dbb_import_scene")
        header.label(text="Scene")
        header, more = layout.panel("dbb_import_more", default_closed=True)  # what is as easily changed afterwards
        header.label(text="Advanced")
        for body, names in ((figure, ("apply_daz_pose", "animation")),
                            (scene, ("set_timeline", "set_camera", "set_world")),
                            (more, ("subdivision", "use_daz_limits", "collision"))):
            if body is not None:
                body.enabled = not update
                for name in names:
                    body.prop(self, name)
                if "set_world" in names:
                    row = body.row()
                    row.enabled = self.set_world
                    row.prop(self, "match_colors")

    def execute(self, context):
        path = self.filepath
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        first = not importer.has_daz_content(context.scene)
        self.start_from(link.default_look(context))
        snapshot = rollback.Snapshot(context)
        try:
            result = rollback.import_package(snapshot, folder, context,
                                             apply_daz_pose=self.apply_daz_pose, subdivision=self.subdivision,
                                             animation=self.animation, set_timeline=self.set_timeline,
                                             set_camera=self.set_camera, set_world=self.set_world,
                                             match_colors=self.match_colors, collision=self.collision,
                                             update_figure=self.update_figure, update_materials=self.update_materials)
        except rollback.Failed as e:  # said in the UI instead of a traceback
            _say(self, "ERROR", str(e))
            return {"CANCELLED"} if e.clean else {"FINISHED"}  # FINISHED: Blender adds the undo step for what stayed
        try:
            self._came_in(context, snapshot, folder, result, first)
        except Exception as e:  # it is in the scene all the same: FINISHED, so one step takes it back
            link.show_message(link.unfinished(e), failed=True)
            _say(self, "WARNING", link.unfinished(e))
        return {"FINISHED"}

    def _came_in(self, context, snapshot, folder, result, first):
        """What follows an import, and what is said of it."""
        if not self.use_daz_limits:  # plan item 17.3: the import adds them on
            for name in result.get("armatures", {}).values():
                if name in bpy.data.objects:
                    importer.set_limits(bpy.data.objects[name], False)
        link.forget_unsent(link.mailbox_root(), os.path.join(folder, "manifest.json"))
        more, _warnings = picture.after_import(context, result, first)
        what, seconds = importer.what_imported(result), result["timings"]["total"]
        done = {"pose": f"Posed {what} in {seconds:.1f} s",
                "sliders": f"Added sliders to {what} in {seconds:.1f} s",
                "shape": f"Updated the shape of {what} in {seconds:.1f} s",
                "materials": f"Updated {link.looked(result)} materials of {what} in {seconds:.1f} s",
                "shape and materials": f"Updated the shape and {link.looked(result)} materials of {what} in "
                                       f"{seconds:.1f} s"}.get(
            result.get("update"), f"Imported {what} in {seconds:.1f} s")
        done = "; ".join([done, *more])
        asks = again.ask(context, snapshot, folder, result)
        warnings, notes = importer.two_kinds(result)
        link.show_message(done, warnings, notes, asks=asks)
        _say_import(self, True, done, warnings, notes)


def _import_request(op, request):
    """An operator's import of the package a request of Daz Studio's names."""
    ok, message, warnings = link.import_request(request)
    _say_import(op, ok, message, warnings, link.last_notes())
    if ok:
        link.forget_unsent(link.mailbox_root(), request["manifest"])
    return {"FINISHED"} if ok else {"CANCELLED"}


class DBB_OT_import_sent(bpy.types.Operator):
    """Import the last package Daz Studio sent while this Blender was closed, busy or not listening"""

    bl_idname = "import_scene.dbb_sent_package"
    bl_label = "Import Sent Package"
    bl_options = {"REGISTER"}  # link.import_request adds the undo step

    def execute(self, context):
        found = link.unsent(link.mailbox_root())
        if found is None:
            _say(self, "ERROR", "The package from Daz Studio is gone: send it again")
            return {"CANCELLED"}
        return _import_request(self, found[0])


class DBB_OT_update_old(bpy.types.Operator):
    """Give the figure that was there before the shape and materials it has in Daz Studio now, and delete the one that came in. What was done to the old one in Blender stays, its pose and animation too"""

    bl_idname = "import_scene.dbb_update_old"
    bl_label = "Update the Old One"
    bl_options = {"REGISTER"}  # link.import_request adds the undo step

    @classmethod
    def poll(cls, context):
        return link.asks() is not None

    def execute(self, context):
        return _import_request(self, link.asks().request())


class DBB_OT_keep_both(bpy.types.Operator):
    """Leave both figures in the scene as they are"""

    bl_idname = "wm.dbb_keep_both"
    bl_label = "Keep Both"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        link.keep_both()
        return {"FINISHED"}


class DBB_KeyToSend(bpy.types.PropertyGroup):
    """A shape key in the list of Export to Daz: its name, and whether it goes"""

    send: BoolProperty(name="Send", description="Write this shape key as a Daz morph")


class DBB_FigureToDress(bpy.types.PropertyGroup):
    """A figure the clothing can be for, in the list of Export Clothing: the name of its armature"""


class DBB_UL_keys_to_send(bpy.types.UIList):
    bl_idname = "DBB_UL_keys_to_send"

    def draw_item(self, _context, layout, _data, item, _icon, _active_data, _active_name):
        layout.prop(item, "send", text=item.name, translate=False)


class DBB_OT_export_to_daz(_StartsFresh, bpy.types.Operator):
    """Write a shape key as a Daz morph and the pose as a Daz pose preset"""

    bl_idname = "export_scene.dbb_to_daz"
    bl_label = "Export to Daz"
    bl_options = {"REGISTER"}

    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH", options={"SKIP_SAVE"},
        description="A content directory mapped in Daz Studio; morphs and poses are saved inside it")
    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH", options={"SKIP_SAVE"},
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    shape_key: StringProperty(name="Shape Key", description="Shape key to write as a Daz morph (empty: none)",
                              options={"SKIP_SAVE"})
    keys: CollectionProperty(name="Shape Keys", type=DBB_KeyToSend, options={"SKIP_SAVE"},
                             description="Shape keys to write as Daz morphs, instead of the one named")
    keys_index: IntProperty(options={"SKIP_SAVE", "HIDDEN"})
    basis: BoolProperty(
        name="Sculpt on the Basis", default=False, options={"SKIP_SAVE"},
        description="Also send what is sculpted on the Basis: it becomes a shape key in Blender (Undo takes that back) "
                    "and a morph in Daz Studio")
    basis_name: StringProperty(name="Name", options={"SKIP_SAVE"},
                               description="What that shape key and the morph are called")
    group: StringProperty(name="Morph Group", description="Daz property group of the morph slider",
                          options={"SKIP_SAVE"})  # empty: as exporter.plan_export's None
    export_pose: BoolProperty(name="Daz Pose",
                              description="Write the armature's pose and the Daz sliders' values as a Daz pose preset",
                              default=True, options={"SKIP_SAVE"})
    pose_name: StringProperty(name="Daz Pose Name", options={"SKIP_SAVE"})
    animation: BoolProperty(
        name="Animation", default=False,
        description="Write the pose at every frame of the frame range (whatever moves the bones counts: keys, "
                    "constraints, IK, a Rigify rig); Daz takes the frame rate and range")
    scene_range: BoolProperty(
        name="Scene Frame Range", default=True,
        description="Export the scene's frame range (its preview range when that is on)")
    frame_start: IntProperty(name="Start", default=1, min=0, options={"SKIP_SAVE"},
                           description="First frame to export")
    frame_end: IntProperty(name="End", default=250, min=0, options={"SKIP_SAVE"},
                           description="Last frame to export")
    bake_detail: BoolProperty(
        name="Bake Sculpted Detail", default=False, options={"SKIP_SAVE"},
        description="Bake what is sculpted on the Multires modifier into displacement maps for the figure's "
                    "materials")
    map_size: EnumProperty(name="Map Size", default="2048", description="Width and height of each displacement map",
                           items=[(str(s), f"{s} px", "") for s in bake.SIZES])
    send: BoolProperty(
        name="Send to Daz Studio", default=True, options={"SKIP_SAVE"},
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")
    cameras: BoolProperty(
        name="Selected Cameras", default=True,
        description="Also send the selected cameras: Daz Studio updates the cameras of the same names, or makes them")
    note: StringProperty(options={"SKIP_SAVE", "HIDDEN"})  # what Send to Daz adds to the result

    @classmethod
    def poll(cls, context):
        return _can_send(cls, context, own=False)

    def invoke(self, context, event):
        named = self.properties.is_property_set("shape_key")
        try:
            defaults = export_defaults(context, context.active_object, _prefs(context))
        except exporter.ExportError_ as e:
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        self.start_from({k: defaults[k] for k in ("package_dir", "shape_key", "pose_name", "export_pose",
                                                  "bake_detail", "basis_name")})
        self._sculpted = bool(defaults["basis_name"])
        self.start_from({"basis": self._sculpted})
        # the one the shape key is in: left as it is, every other key that goes stays in its own too
        mesh = exporter.figure_parts(context.active_object)[0]
        self._group = {n["key"]: n.get("group") for n in sent.sculpts(mesh).values()}.get(self.shape_key) \
            or exporter.DEFAULT_GROUP
        self.start_from({"group": self._group})
        self.start_dir(defaults["content_dir"])
        self.export_pose = self.export_pose and defaults["export_pose"]
        # ticked are those that Send to Daz sends without asking (root plan item 147)
        going, left = ([self.shape_key], []) if named else exporter.keys_at_once(mesh, self.shape_key, self.bake_detail)
        self._left_out = [why for why in (defaults["left_out"], *left) if why]
        if not self.keys:
            for name in exporter.sendable_keys(mesh):
                item = self.keys.add()
                item.name, item.send = name, name in going
            # the list marks the active one, or the first that is ticked
            ticked = [i for i, item in enumerate(self.keys) if item.send]
            self.keys_index = min(ticked, key=lambda i: self.keys[i].name != self.shape_key, default=0)
        self.start_range(context)
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        mesh, arm = exporter.figure_parts(context.active_object)
        self.draw_folders(layout)
        if self.keys:
            layout.label(text="Shape Keys")
            layout.template_list(DBB_UL_keys_to_send.bl_idname, "", self, "keys", self, "keys_index",
                                 rows=min(max(len(self.keys), 2), 8))
        for why in self._left_out:
            layout.label(text=ui(why), icon="INFO", translate=False)
        if self._sculpted:
            row = layout.row()
            row.prop(self, "basis")
            sub = row.row()
            sub.enabled = self.basis
            sub.prop(self, "basis_name")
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
        more = self.draw_advanced(layout, "dbb_export_advanced")
        if more is not None:
            more.prop(self, "group")

    def execute(self, context):
        content_dir = bpy.path.abspath(self.content_dir).rstrip("\\/")
        named = [k.name for k in self.keys if k.send] if self.keys else [self.shape_key] if self.shape_key else []
        if named or self.basis:
            try:
                exporter.check_topology_mode(exporter.figure_parts(context.active_object)[0])
            except (exporter.ExportError_, dson.MorphMismatch) as e:
                _say(self, "ERROR", str(e))
                return {"CANCELLED"}

        def export(package_dir):
            if self.basis and not self.basis_name.strip():
                raise exporter.ExportError_("Give the sculpt on the Basis a name")
            result = exporter.export_to_daz(
                context, context.active_object, content_dir, package_dir, waiting=link.waiting_files(link.mailbox_root()),
                moved=link.moved_figures(),
                basis_name=self.basis_name.strip() if self.basis else "",
                shape_keys=named, group=None if self.group in ("", getattr(self, "_group", "")) else self.group,
                export_pose=self.export_pose, pose_name=self.pose_name, bake_detail=self.bake_detail,
                map_size=int(self.map_size), animation=self.animation and self.export_pose,
                frame_start=None if self.scene_range else self.frame_start,
                frame_end=None if self.scene_range else self.frame_end,
                cameras=_selected_cameras(context) if self.cameras else ())
            if result["basis_moved"]:
                tools.push_undo("Sculpt to Shape Key")
            self.keep_dir(context, content_dir)
            return result
        return _send(self, export, self.package_dir, self.send, content_dir, self.note)


def _selected_cameras(context):
    """The selected camera objects (the active one first)."""
    out = [o for o in context.selected_objects if o.type == "CAMERA"]
    active = context.active_object
    if active is not None and active.type == "CAMERA" and active not in out:
        out.append(active)
    return sorted(out, key=lambda o: o != active)


WRITTEN = {"morph": "morph {}", "pose": "pose {}", "displacement": "displacement map {}", "clothing": "clothing {}",
           "shape": "shape {}", "prop": "prop {}", "camera": "camera {}"}


def _send(op, export, package_dir, send, content_dir, note="", refused=str):
    """What every export to Daz Studio does: `export`(folder) writes the package into `package_dir`, or beside it while
    one that Daz Studio has still to load is there, and returns its report; what it was refused for is a message (`refused`
    makes it of the exception), and nothing that waits has changed. Then report what was written where and, with `send`,
    ask Daz to load it (without waiting: the sidebar shows the answer). `content_dir` None: nothing went into a content
    directory (cameras, or props that are not saved). `note`: a sentence to add. Returns what the operator `op` returns."""
    before = sent.marks(bpy.data.objects)
    package_dir = bpy.path.abspath(package_dir).rstrip("\\/")
    try:
        with exporter.edits_in_mesh(bpy.context):  # an undo step `export` adds is one in Object mode
            result = export(link.free_folder(package_dir) if package_dir else "")
    except Exception as e:  # every refusal is a message, not a traceback
        _say(op, "ERROR", refused(e))
        return {"CANCELLED"}
    names = some([WRITTEN[a["type"]].format(a["target_label"] if a["type"] == "prop" else a["name"])
                  for a in result["assets"]]
                 + [WRITTEN["camera"].format(c["label"]) for c in result.get("cameras", [])], 12)
    if result["assets"] and content_dir is not None:
        names = f"{names} into {content_dir}"
    manifest = os.path.join(result["package"], "manifest.json")
    warnings = result.get("warnings", [])
    if not send:
        _say(op, "INFO", f"Wrote {names}. In Daz: Load from Blender, then pick {manifest}", warnings)
        return {"FINISHED"}
    noted = sent.marks(bpy.data.objects)
    try:
        state, text = link.send_to_daz(link.mailbox_root(), manifest, marks=(before, noted), parts=link.parts(result))
    except (OSError, mailbox.MailboxError) as e:
        sent.take_back(bpy.data.objects, before, noted)
        _say(op, "WARNING", f"Wrote {names}, but could not send it ({e}). In Daz: Load from Blender, then pick "
                            f"{manifest}", warnings)
        return {"FINISHED"}
    if state == "waiting":
        text = "Sent to Daz Studio; the Ropeway tab in the sidebar shows its answer"
    _say(op, "WARNING" if state == "failed" else "INFO", f"Wrote {names}. {note + '. ' if note else ''}{text}", warnings)
    return {"FINISHED"}


def _chosen(context):
    """The selected objects, and the active one."""
    active = context.active_object
    return [active, *(o for o in context.selected_objects if o != active)]


def _is_own_mesh(obj):
    return obj is not None and props.can_go(obj)


# what an export of clothing takes from the dialog, and Send at Rest Pose from the export that was refused; the choices
# among them are noted on the mesh for the next send (clothing.note_sent)
CHOICES = ("projection", "save_asset", "smoothing", "smoothing_type", "smoothing_iterations", "collide",
           "collision_iterations", "keep_face_groups", "content_type")
CLOTHING = ("figure", "content_dir", "package_dir", *CHOICES, "send")


def _export_clothing(op, context, obj, chosen, at_rest):
    """Export the mesh `obj` as clothing as `chosen` (it has CLOTHING) says, `at_rest` with the figure shown at its rest
    pose meanwhile, and send it. Returns what the operator `op` returns."""
    content_dir = bpy.path.abspath(chosen.content_dir).rstrip("\\/")
    smoothing = None
    if chosen.smoothing:
        smoothing = {"type": chosen.smoothing_type, "iterations": chosen.smoothing_iterations, "collide": chosen.collide,
                     "collision_iterations": chosen.collision_iterations if chosen.collide else 0}

    def export(package_dir):
        figure = bpy.data.objects.get(chosen.figure)
        with clothing.at_rest(context, clothing.figure_of(figure)[1]) if at_rest else contextlib.nullcontext():
            result = clothing.export_clothing(
                context, obj, figure, content_dir, package_dir,
                projection=chosen.projection, save_asset=chosen.save_asset, smoothing=smoothing,
                face_groups="blender" if chosen.keep_face_groups else "figure", content_type=chosen.content_type)
        clothing.note_sent(obj, result["owner"], at_rest=at_rest, **{name: getattr(chosen, name) for name in CHOICES})
        op.keep_dir(context, content_dir)
        return result

    def refused(e):
        if not isinstance(e, clothing.NotAtRest):
            return str(e)
        why = f"{e}. If it fits the figure at rest already, click Send at Rest Pose in the sidebar's Ropeway tab"
        link.show_message(why, failed=True, at_rest={  # root plan item 125
            "mesh": obj.name, "armature": e.armature.name, "offered": getattr(op, "_offered", None),
            **{name: getattr(chosen, name) for name in CLOTHING}})
        return why
    return _send(op, export, chosen.package_dir, chosen.send, content_dir, refused=refused)


def _last_clothing(context):
    """clothing.last_sent of the active mesh for Send to Daz, None when that button opens the dialog: also when several
    meshes made in Blender are selected, and it is not clear what of them is meant."""
    last = clothing.last_sent(context, context.active_object)
    several = [o for o in context.selected_objects if o != context.active_object and props.can_go(o)]
    return last if last and not several and last[1].keys() == {"at_rest", *CHOICES} else None


def _last_props(context):
    """props.last_saved of what is selected for Send to Daz, None when that button opens the dialog: also when something
    else is selected with them."""
    chosen = _chosen(context)
    return props.last_saved(chosen) if all(props.can_go(o) for o in chosen) else None


def _own_target(context, prefs, last, saved):
    """(the content directory for the active mesh made in Blender, the figure's mesh it is for or None) as Send to Daz takes
    them, None for the directory when nothing is saved. `last`: _last_clothing(); `saved`: _last_props()."""
    fig = last[0] if last else clothing.default_figure(context, context.active_object)
    mesh = clothing.figure_of(fig)[0] if fig is not None else None
    return content_target(prefs, mesh)[0] if last or saved else None, mesh


class DBB_OT_export_clothing(_StartsFresh, bpy.types.Operator):
    """Send the mesh to Daz Studio as clothing, fitted to a figure there, or the selected meshes as props"""

    bl_idname = "export_scene.dbb_clothing_to_daz"
    bl_label = "Export Clothing or Prop to Daz"
    bl_options = {"REGISTER"}

    kind: EnumProperty(name="Send As", default="clothing", options={"SKIP_SAVE"}, items=[
        ("clothing", "Clothing", "Daz fits the active mesh to a figure, and it moves with the figure"),
        ("prop", "Prop", "The selected meshes, each an object of its own where it is now")])
    note: StringProperty(options={"SKIP_SAVE", "HIDDEN"})  # what Send to Daz adds to the result
    save_prop: BoolProperty(
        name="Save in the Content Library", default=False, options={"SKIP_SAVE"},
        description="Also write the props into the content directory (Props/DazBlenderBridge), to load them from Daz's "
                    "library later")
    content_dir: StringProperty(
        name="Daz Content Directory", subtype="DIR_PATH", options={"SKIP_SAVE"},
        description="Daz content directory; with Save as Daz Asset the fitted clothing is saved inside it")
    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH", options={"SKIP_SAVE"},
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    figure: StringProperty(
        name="Daz Figure", description="The Daz figure the clothing is for (an imported figure at its rest pose)",
        options={"SKIP_SAVE"})
    figures: CollectionProperty(type=DBB_FigureToDress, options={"SKIP_SAVE", "HIDDEN"})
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
        name="Send to Daz Studio", default=True, options={"SKIP_SAVE"},
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")
    at_rest: BoolProperty(  # asked for in the sidebar (Send at Rest Pose) and noted; the dialog shows it only then
        name="Send at Rest Pose", options={"SKIP_SAVE"},
        description="Show the figure at its rest pose while the clothing is sent, and as before afterwards")
    _went_at_rest = False

    @classmethod
    def poll(cls, context):
        return _is_own_mesh(context.active_object)

    def invoke(self, context, event):
        obj = context.active_object
        last = _last_clothing(context)
        fig = last[0] if last else clothing.default_figure(context, obj)
        self.start_from({"figure": fig.name if fig is not None else ""})
        if last:
            self.start_from({"kind": "clothing", **last[1]})
            self._went_at_rest = last[1]["at_rest"]
        self.start_from({"save_prop": bool(_last_props(context))})
        if not self.figures:
            for o in clothing.figures(context):
                self.figures.add().name = o.name
        prefs = _prefs(context)
        fig = bpy.data.objects.get(self.figure)
        mesh = clothing.figure_of(fig)[0] if fig is not None and clothing.is_figure(fig) else None
        self.start_from({"package_dir": figure_package_dir(mesh) if mesh else props_package_dir(),
                         "kind": "prop" if fig is None or not last and props.sent_before([obj]) else "clothing"})
        self.start_dir(content_target(prefs, mesh)[0])
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        layout.row().prop(self, "kind", expand=True)
        if self.kind == "prop":
            self.draw_props(context, layout)
            return
        self.draw_folders(layout)
        if len(self.figures) > 1:
            layout.prop_search(self, "figure", self, "figures")
        elif self.figures and self.figure:  # nothing to choose
            draw_text(layout, context, f"For {self.figure}", "ARMATURE_DATA")
        else:
            draw_text(layout, context, "No figure from Daz Studio is in this scene: send it as a prop", "ERROR")
        layout.prop(self, "content_type")
        layout.prop(self, "save_asset")
        if self._went_at_rest:
            layout.prop(self, "at_rest")
        more = self.draw_advanced(layout, "dbb_clothing_advanced")
        if more is None:
            return
        more.prop(self, "projection")
        more.prop(self, "smoothing")
        col = more.column()
        col.enabled = self.smoothing
        col.prop(self, "smoothing_type")
        col.prop(self, "smoothing_iterations")
        col.prop(self, "collide")
        row = col.row()
        row.enabled = self.collide
        row.prop(self, "collision_iterations")
        more.prop(self, "keep_face_groups")
        if self.keep_face_groups and self.projection != "figure":
            more.label(text="With a projection template Daz then deforms it differently", icon="ERROR")

    def draw_props(self, context, layout):
        going = [o for o in _chosen(context) if props.can_go(o)]
        draw_text(layout, context, f"To send: {some([o.name for o in going])}", icon="MESH_DATA")
        again = props.sent_before(going)
        if again:
            draw_text(layout, context, f"Sent before: {some([o.name for o in again])}. The new one takes its place in Daz; "
                                       "one that you moved there stays where you put it", icon="INFO")
        self.draw_folders(layout, self.save_prop)
        layout.prop(self, "save_prop")
        self.draw_advanced(layout, "dbb_clothing_advanced", self.save_prop)

    def execute(self, context):
        if self.kind != "prop":
            return _export_clothing(self, context, context.active_object, self, self.at_rest)
        content_dir = bpy.path.abspath(self.content_dir).rstrip("\\/")

        def export(package_dir):
            result = props.export_props(context, _chosen(context), content_dir, package_dir, save_asset=self.save_prop)
            if self.save_prop:
                self.keep_dir(context, content_dir)
            return result
        return _send(self, export, self.package_dir, self.send, content_dir if self.save_prop else None, self.note)


class DBB_OT_clothing_at_rest(_StartsFresh, bpy.types.Operator):
    """Send the clothing with the figure shown at its rest pose, and show it as before afterwards. No pose is cleared. The clothing has to fit the figure there"""

    bl_idname = "export_scene.dbb_clothing_at_rest"
    bl_label = "Send at Rest Pose"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        chosen = link.at_rest()
        return chosen is not None and all(chosen[key] in bpy.data.objects for key in ("mesh", "armature", "figure"))

    def execute(self, context):
        chosen = link.at_rest()
        self._offered = chosen["offered"]
        done = _export_clothing(self, context, bpy.data.objects[chosen["mesh"]], types.SimpleNamespace(**chosen), True)
        if "FINISHED" in done and link.at_rest() is chosen:  # written, not sent: the refusal is no news any more
            link.no_message()
        return done


def props_package_dir():
    """Where a package of props goes by default: Daz Studio's scene goes on reading their pictures there."""
    return os.path.join(link.lasting_root(), "props")


def cameras_package_dir():
    """Where a package of cameras goes by default: where the figures without a package of their own go."""
    return os.path.join(link.package_root(), "cameras")


class DBB_OT_cameras_to_daz(_StartsFresh, bpy.types.Operator):
    """Send the selected cameras to Daz Studio: it updates the cameras of the same names, or makes them"""

    bl_idname = "export_scene.dbb_cameras_to_daz"
    bl_label = "Export Cameras to Daz"
    bl_options = {"REGISTER"}

    package_dir: StringProperty(
        name="Package Folder", subtype="DIR_PATH", options={"SKIP_SAVE"},
        description="Where the list of written files goes; in Daz run Load from Blender and pick its manifest.json")
    animation: BoolProperty(
        name="Animation", default=False,
        description="Key what the cameras do over the frame range (moving, zooming, focusing); Daz takes the frame "
                    "rate and range")
    scene_range: BoolProperty(
        name="Scene Frame Range", default=True,
        description="Export the scene's frame range (its preview range when that is on)")
    frame_start: IntProperty(name="Start", default=1, min=0, options={"SKIP_SAVE"},
                           description="First frame to export")
    frame_end: IntProperty(name="End", default=250, min=0, options={"SKIP_SAVE"},
                           description="Last frame to export")
    send: BoolProperty(
        name="Send to Daz Studio", default=True, options={"SKIP_SAVE"},
        description="Ask Daz Studio to load it right away (its plugin, or Load from Blender without picking a file)")
    note: StringProperty(options={"SKIP_SAVE", "HIDDEN"})  # what Send to Daz adds to the result

    @classmethod
    def poll(cls, context):
        return bool(_selected_cameras(context))

    def invoke(self, context, event):
        self.start_from({"package_dir": cameras_package_dir()})
        self.start_range(context)
        return context.window_manager.invoke_props_dialog(self, width=520)

    def draw(self, context):
        layout = self.layout
        self.draw_folders(layout, False)
        row = layout.row()
        row.prop(self, "animation")
        sub = row.row()
        sub.enabled = self.animation
        sub.prop(self, "scene_range")
        sub = row.row(align=True)
        sub.enabled = self.animation and not self.scene_range
        sub.prop(self, "frame_start")
        sub.prop(self, "frame_end")
        self.draw_advanced(layout, "dbb_cameras_advanced", False)

    def execute(self, context):
        def export(package_dir):
            return exporter.export_cameras(
                context, _selected_cameras(context), package_dir, animation=self.animation,
                frame_start=None if self.scene_range else self.frame_start,
                frame_end=None if self.scene_range else self.frame_end)
        return _send(self, export, self.package_dir or cameras_package_dir(), self.send, None, self.note)


def _run(op, export, *how, **options):
    """What `op` returns after the operator `export`, run as its own menu item runs it. A dialog gets True after
    "INVOKE_DEFAULT": without it Blender takes it for a part of `op` and opens it with its defaults, not with what the
    user chose last. What `export` refuses is an exception here; `op` reports the message (translated already)."""
    try:
        done = export(*how, **options)
    except RuntimeError as e:
        op.report({"ERROR"}, str(e).strip().removeprefix("Error: "))
        return {"CANCELLED"}
    return {"CANCELLED"} if "CANCELLED" in done else {"FINISHED"}


REPLACES = {True: "In Daz it takes the place of what was sent before: {}; saved in the content library too, as last time",
            False: "In Daz it takes the place of what was sent before: {}; not saved in the content library, as last time"}
STILL = "Only this frame went; for the animation: Send with Options... > Animation"


def _left_still(context, arm=None):
    """STILL when keys move what Send to Daz sends as it is now, in the frames the dialog's Animation would send: the figure
    of the armature `arm`, by its own keys or those of its Rigify rig, or a selected camera; else ""."""
    first, last = exporter.scene_frame_range(context.scene)
    moving = [(part, ()) for cam in _selected_cameras(context) for part in (cam, cam.data)]
    if arm is not None:
        rig = rigify_rig.control_rig(arm)
        moving += [(rig, ()), (arm, {(fc.data_path, fc.array_index) for fc in rigify_rig.native_curves(arm)} if rig else ())]
    return STILL if any(rigify_rig.changes(part, first, last, but) for part, but in moving) else ""


class DBB_OT_send_to_daz(bpy.types.Operator):
    """Export the shape keys Daz Studio does not have as they are now (muted ones stay here) and the pose, and ask it to load them. A mesh made in Blender goes as clothing or a prop, cameras as cameras"""

    bl_idname = "export_scene.dbb_send_to_daz"
    bl_label = "Send to Daz"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return _can_send(cls, context)

    def execute(self, context):
        prefs = _prefs(context)
        if _is_own_mesh(context.active_object):  # made in Blender: clothing or a prop, which the dialog asks the first time
            last, saved = _last_clothing(context), _last_props(context)
            content_dir, mesh = _own_target(context, prefs, last, saved)
            if last is None and saved is None or content_dir is not None and content_trouble(content_dir):
                return _run(self, bpy.ops.export_scene.dbb_clothing_to_daz, "INVOKE_DEFAULT", True)
            if last is None:
                names = some([o.name for o in _chosen(context)])
                return _run(self, bpy.ops.export_scene.dbb_clothing_to_daz, "EXEC_DEFAULT", kind="prop", save_prop=saved,
                            content_dir=content_dir or "", package_dir=props_package_dir(), send=True,
                            note=REPLACES[saved].format(names))
            return _run(self, bpy.ops.export_scene.dbb_clothing_to_daz, "EXEC_DEFAULT", kind="clothing", figure=last[0].name,
                        content_dir=content_dir, package_dir=figure_package_dir(mesh), send=True, **last[1])
        if context.active_object.type == "CAMERA":  # cameras alone: at the current frame (the dialog keys them)
            return _run(self, bpy.ops.export_scene.dbb_cameras_to_daz, "EXEC_DEFAULT",
                        package_dir=cameras_package_dir(), animation=False, send=True, note=_left_still(context))
        try:
            d = export_defaults(context, context.active_object, prefs)
        except exporter.ExportError_ as e:
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        if not d["content_dir"] or not os.path.isdir(bpy.path.abspath(d["content_dir"])):
            # no preference and a package without Daz's content directories (or none exists): the dialog asks once,
            # then it is remembered (keep_dir)
            return _run(self, bpy.ops.export_scene.dbb_to_daz, "INVOKE_DEFAULT", True)
        if d["left_out"]:
            _say(self, "INFO", d["left_out"])
        mesh, arm = exporter.figure_parts(context.active_object)
        keys, left = exporter.keys_at_once(mesh, d["shape_key"], d["bake_detail"])
        still = _left_still(context, arm)
        return _run(
            self, bpy.ops.export_scene.dbb_to_daz, "EXEC_DEFAULT", content_dir=d["content_dir"], package_dir=d["package_dir"],
            keys=[{"name": k, "send": True} for k in keys], export_pose=d["export_pose"], pose_name=d["pose_name"],
            bake_detail=d["bake_detail"], animation=False, basis=bool(d["basis_name"]), basis_name=d["basis_name"],
            send=True, note="; ".join([*left, still] if still else left))


def _options_dialog(context):
    """The operator whose dialog has the options of what Send to Daz would send now, None when that button opens the
    dialog itself (a prop or clothing that did not go before) or can send nothing."""
    obj = context.active_object
    if _is_own_mesh(obj):
        known = _last_clothing(context) or _last_props(context) is not None
        return DBB_OT_export_clothing.bl_idname if known else None
    if cannot_send(context):
        return None
    return DBB_OT_cameras_to_daz.bl_idname if obj.type == "CAMERA" else DBB_OT_export_to_daz.bl_idname


def _send_target(context, prefs):
    """The content directory Send to Daz would save the active figure into, or what else goes without asking; "" when it
    would ask, None when nothing is saved or it is not known what."""
    obj = context.active_object
    if _is_own_mesh(obj):
        last = _last_clothing(context)
        return _own_target(context, prefs, last, _last_props(context))[0] if not last or last[1]["save_asset"] else None
    if obj is None or not any(o.get("dbb_id") or o.get("dbb_figure") for o in (obj, obj.parent) if o):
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
    bl_category = "Ropeway"

    def draw(self, context):
        layout = self.layout
        prefs = _prefs(context)
        root = link.mailbox_root() if prefs else None
        col = layout.column(align=True)
        col.operator(DBB_OT_send_to_daz.bl_idname, icon="EXPORT")
        dialog = _options_dialog(context)
        if dialog:
            col.operator(dialog, text="Send with Options...", icon="OPTIONS")
        if prefs:
            _draw_connection(layout, context, prefs, root)
        target = _send_target(context, prefs)
        if target is not None:  # where Send to Daz saves (plan item 12.2)
            draw_text(layout, context, f"Saves into {target}" if target else
                      "No Daz content directory yet: Send to Daz asks", "FILE_FOLDER")
        _draw_said(layout, context)
        layout.operator(DBB_OT_import_package.bl_idname, text="Import Daz Package...", icon="IMPORT")
        waiting = link.unsent(root) if prefs else None
        if waiting:  # rule M20
            name = os.path.basename(os.path.dirname(waiting[0]["manifest"]))
            col = layout.column(align=True)
            draw_text(col, context, f"Sent from Daz Studio at {time.strftime('%H:%M', time.localtime(waiting[1]))}, not "
                                    f"imported yet: {name}", "INFO")
            col.operator(DBB_OT_import_sent.bl_idname, icon="IMPORT")
        if picture.wants_cycles(context.scene):
            col = layout.column(align=True)
            draw_text(col, context, "Daz Studio's lights look right in Cycles only: how they fade, light profiles and "
                                    "spot lights with a shape", "INFO")
            col.operator(DBB_OT_use_cycles.bl_idname, icon="SHADING_RENDERED")
        _draw_figure(layout, context)


def _draw_connection(layout, context, prefs, root):
    """One line on how the two programs stand, and the switch for listening while it is off."""
    if not prefs.listen_for_daz:
        layout.label(text="Not listening for Daz Studio", icon="X")
        layout.prop(prefs, "listen_for_daz")
    elif not listen.serves_daz():
        why = listen.state["error"]
        draw_text(layout, context, f"Not listening: {why}" if why else "Not listening", "ERROR")
    elif link.daz_listens(root):
        layout.label(text="Connected to Daz Studio", icon="CHECKMARK")
    else:
        layout.label(text="Daz Studio is not open or not listening", icon="UNLINKED")
    others = link.daz_versions_differ(root)
    if others:
        draw_text(layout, context, f"Versions differ (Daz Studio {', '.join(others)}, Blender {exporter.PLUGIN_VERSION}): "
                                   "close both programs, run ropeway.exe of the newer package and choose 1", "ERROR")


def _draw_said(layout, context):
    """What the last transfer said, how many warnings and notes came with it (they unfold), and the button that closes
    it all."""
    sent_to_daz, text = link.sent_status(), link.last_message()  # waiting for Daz's answer, or that answer
    lines = [sent_to_daz] if sent_to_daz else []
    if text and not (sent_to_daz and text.endswith(sent_to_daz[0])):
        lines.append((text, link.last_icon()))
    if not lines:
        return
    row = layout.row()
    col = row.column(align=True)
    for line in lines:
        draw_text(col, context, *line, beside=24)
    row.operator(DBB_OT_dismiss.bl_idname, text="", icon="X", emboss=False)
    asks = link.asks()
    if asks is not None:  # root plan item 125
        draw_text(layout, context, asks.text, "QUESTION")
        answers = layout.row(align=True)
        answers.operator(DBB_OT_update_old.bl_idname, icon="FILE_REFRESH")
        answers.operator(DBB_OT_keep_both.bl_idname)
    if DBB_OT_clothing_at_rest.poll(context):
        layout.operator(DBB_OT_clothing_at_rest.bl_idname, icon="ARMATURE_DATA")
    warnings, notes = link.last_warnings(), link.last_notes()
    said = [(w, "ERROR") for w in warnings] + [(n, "INFO") for n in notes]
    if not said:
        return
    count = f"{len(warnings)} warnings, {len(notes)} notes" if warnings and notes else \
        f"{len(warnings)} warnings" if warnings else f"{len(notes)} notes"
    header, body = layout.panel("dbb_link_said", default_closed=True)
    header.label(text=ui(count), icon=said[0][1], translate=False)
    if body is None:
        return
    col = body.column(align=True)
    for line in said[:SHOWN]:
        draw_text(col, context, *line)
    if len(said) > SHOWN:
        draw_text(col, context, f"... and {len(said) - SHOWN} more (in the system console)", "BLANK1")


def _draw_figure(layout, context):
    """The section of what is seldom done with the active figure."""
    figure = motion.figure_of(context.active_object)
    rig = importer.limits_rig(context.active_object)
    if figure is None and rig is None:
        return
    header, body = layout.panel("dbb_link_figure", default_closed=True)
    header.label(text="Figure")
    if body is None:
        return
    if figure is not None and rigify_rig.control_rig(figure) is None and not rigify_rig.missing_bones(figure):
        body.operator(DBB_OT_add_rigify.bl_idname, text="Add Rigify Control Rig", icon="ARMATURE_DATA")
    if figure is not None:
        body.operator(DBB_OT_export_engine.bl_idname, text="Export for Unity or Unreal...", icon="EXPORT")
    if rig is not None:  # plan item 17.3
        on = bool(importer.limits_state(rig))
        body.operator(DBB_OT_toggle_limits.bl_idname, text="Daz Limits On" if on else "Daz Limits Off",
                      icon="CON_ROTLIMIT", depress=on)


class DBB_OT_dismiss(bpy.types.Operator):
    """Close this message and the warnings and notes that came with it"""

    bl_idname = "wm.dbb_dismiss"
    bl_label = "Close Message"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        link.dismiss()
        return {"FINISHED"}


class DBB_OT_use_cycles(bpy.types.Operator):
    """Render this scene with Cycles, which shows Daz Studio's lights as Iray does"""

    bl_idname = "scene.dbb_use_cycles"
    bl_label = "Render with Cycles"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        try:
            context.scene.render.engine = "CYCLES"
        except TypeError:  # its add-on is off
            _say(self, "ERROR", "Blender's Cycles add-on is off: turn on Render: Cycles Render Engine in the preferences")
            return {"CANCELLED"}
        return {"FINISHED"}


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
        if locked and rigify_rig.control_rig(rig) is None:  # the Rigify rig that locked the shape is gone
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
            cls.poll_message_set(ui(why))
            return False
        return True

    def execute(self, context):
        rig = importer.slider_rig(context.active_object)
        try:
            r = shapes.apply_shape(context, rig)
        except shapes.ShapeError as e:  # our refusals are messages, not tracebacks
            _say(self, "ERROR", str(e))
            return {"FINISHED"} if e.changed else {"CANCELLED"}  # changed: an undo step to take it back
        done = f"{rig.name}: shape applied, {r['bones']} bones and {len(r['meshes'])} meshes at the new rest shape"
        _say(self, "INFO", f"{done}; {r['rigify']['rig']} made again" if r.get("rigify") else done, r["warnings"])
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
        on = not importer.limits_state(rig)
        importer.set_limits(rig, on, fingers=on or rigify_rig.control_rig(rig) is None)  # add_rigify leaves those on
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
        description="Turn the neck and head as the recording's head turns: lower neck 40%, upper neck 40%, head 20%; "
                    "the others take over what a bone's Daz limits stop")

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
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        done = (f"{r['file']}: {r['names']} ARKit names keyed from {r['rows']} rows, frames {r['first_frame']:g} to "
                f"{r['last_frame']:g}")
        _say(self, "INFO", f"{done}; head on {', '.join(r['head_bones'])}" if r["head_bones"] else done, r["warnings"])
        return {"FINISHED"}


class DBB_OT_export_engine(bpy.types.Operator, ExportHelper):
    """The figure as it is now, without its pose, as an FBX file with its shape keys, and beside it a .json file that says which bones drive the correctives; the figure stays as it is"""  # noqa: E501

    bl_idname = "export_scene.dbb_engine"
    bl_label = "Export Daz Figure for Unity or Unreal"
    bl_options = {"PRESET"}

    filename_ext = ".fbx"
    filter_glob: StringProperty(default="*.fbx", options={"HIDDEN"})
    figure: StringProperty(options={"HIDDEN"})  # whose name is in filepath
    target: EnumProperty(
        name="Game Engine", items=[("UNITY", "Unity", ""), ("UNREAL", "Unreal Engine", "")],
        description="Which program reads the file: its axes, how many bones move a vertex and what its pictures hold")
    textures: EnumProperty(
        name="Pictures", items=[("2048", "2K", ""), ("4096", "4K", ""), ("0", "As in Blender", "")],
        description="The materials painted as base colour, normal and mask pictures of up to this size, in a Textures folder "
                    "beside the file, one set for each UV tile: about half a minute at 2K; or the pictures the materials have")
    others: BoolProperty(
        name="Other Face and Pose Sliders", default=False,
        description="The figure's other sliders as shape keys too, but those that turn bones of the body")
    animation: BoolProperty(
        name="Animation", default=False,
        description="Bake the scene's frame range, or its preview range while that is on: the bones, the shape keys and the figure's place")

    @classmethod
    def poll(cls, context):
        return motion.figure_of(context.active_object) is not None and context.mode in {"OBJECT", "POSE"}

    def invoke(self, context, event):
        name = bpy.path.clean_name(motion.figure_of(context.active_object).name)
        if not self.filepath or name != self.figure:  # the one before may have been another figure's
            folder = os.path.dirname(self.filepath) or bpy.path.abspath("//")
            self.filepath, self.figure = os.path.join(folder, name + self.filename_ext), name
        return super().invoke(context, event)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, "target")
        layout.prop(self, "textures")
        col = layout.column()
        for name in ("others", "animation"):
            col.prop(self, name)
        draw_text(layout, context, "A game you publish needs the Interactive License of every Daz product in it, sold "
                                   "separately for each", "INFO")

    def execute(self, context):
        try:
            r = engine.export(context, motion.figure_of(context.active_object), bpy.path.abspath(self.filepath), self.target,
                              self.others, self.animation, int(self.textures))
        except (ValueError, OSError) as e:
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        width, height = r["largest_texture"]
        _say(self, "INFO", f"{os.path.basename(r['path'])}: {len(r['meshes'])} meshes, "
                           f"{sum(m['triangles'] for m in r['meshes'])} triangles, {r['materials']} materials, "
                           f"{r['shape_keys']} shape keys, largest picture {width} x {height} ({r['seconds']:g} s)",
             r["warnings"])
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
            _say(self, "ERROR", problem)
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
        _say(self, msg["level"], msg["text"])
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
            _say(self, "ERROR", problem)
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
        _say(self, msg["level"], msg["text"])
        return {"FINISHED"}


def draw_live(box, context):
    """The iFacialMocap box of the Face Capture panel: the phone, start/stop, record, what is happening."""
    box.label(text="iFacialMocap", icon="OUTLINER_DATA_CAMERA")
    s = live.status()
    if s is None:
        row = box.row(align=True)
        row.prop(context.scene, "dbb_ifm_phone", text="Phone")
        row.prop(context.scene, "dbb_ifm_port", text="Port")
        box.operator(DBB_OT_face_live_start.bl_idname, icon="PLAY")
    else:
        draw_text(box, context, f"{s['phone']}: {s['received']} frames, {s['fps']} fps", "RADIOBUT_ON")
        row = box.row(align=True)
        if s["recording"] is None:
            row.operator(DBB_OT_face_live_record.bl_idname, icon="REC")
        else:
            row.operator(DBB_OT_face_live_stop_recording.bl_idname, text=ui(f"Stop Recording ({s['recording']})"),
                         icon="SNAP_FACE", translate=False)
        row.operator(DBB_OT_face_live_stop.bl_idname, icon="PAUSE")
    msg = live.message()
    if msg["text"]:
        draw_text(box, context, msg["text"], "INFO" if msg["level"] == "INFO" else "ERROR")


ARKIT_GROUP = "ARKit"


def slider_items(rig):
    """What the Daz Sliders panel lists: the ARKit names (spec/FORMAT.md "ARKit names") first, then the sliders."""
    names = [{"prop": n, "id": n, "label": n, "key": ARKIT_GROUP} for n in importer.arkit_layer(rig)["names"]]
    return names + list(rig["dbb_sliders"])


class DBB_PT_sliders(bpy.types.Panel):
    """The figure's Daz sliders by group (spec/FORMAT.md "Sliders"): the armature's custom properties."""

    bl_label = "Daz Sliders"
    bl_idname = "VIEW3D_PT_dbb_sliders"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ropeway"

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
            draw_text(layout, context, f"Shape locked: {locked} was made at this shape", "LOCKED")
            layout.operator(DBB_OT_unlock_shape.bl_idname, icon="UNLOCKED")
        elif any(s.get("shape") for s in rig.get("dbb_sliders", [])):  # plan item 21.2
            layout.operator(DBB_OT_apply_shape.bl_idname, icon="ARMATURE_DATA")
            control = rigify_rig.control_rig(rig)
            if control is not None and importer.changed_shapes(rig):
                draw_text(layout, context, f"{control.name}: controls at the old joints until the shape is applied",
                          "INFO")
        for key, items in groups.items():
            title = f"{key.replace('/Pose Controls/', '', 1)} ({len(items)})"
            if text or wm.dbb_slider_nonzero:  # a search shows what it found without opening groups
                body = layout.box()
                body.label(text=title, translate=False)
            else:
                header, body = layout.panel("dbb_sliders" + "".join(c if c.isalnum() else "_" for c in key),
                                            default_closed=True)
                header.label(text=title, translate=False)
                if body is None:
                    continue
            col = body.column(align=True)
            for s in items:
                col.prop(rig, importer.prop_path(s["prop"]), text=s["label"], translate=False, slider=True)


class DBB_PT_face_capture(bpy.types.Panel):
    """Recordings and live capture for the figure's ARKit names"""

    bl_label = "Face Capture"
    bl_idname = "VIEW3D_PT_dbb_face_capture"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ropeway"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        rig = importer.slider_rig(context.active_object)
        return rig is not None and bool(importer.arkit_layer(rig)["names"])

    def draw(self, context):
        layout = self.layout
        layout.operator(DBB_OT_import_face_capture.bl_idname, text="Import Face Capture...", icon="IMPORT")
        draw_live(layout.box(), context)


class DBB_OT_add_rigify(bpy.types.Operator):
    """Generate a Rigify rig that poses the imported Genesis 9, 8 or 3 armature; its correctives keep following"""

    bl_idname = "object.dbb_add_rigify"
    bl_label = "Add Rigify Control Rig (Daz)"
    bl_options = {"REGISTER", "UNDO"}

    take_animation: BoolProperty(
        name="Take the Animation Along", default=True,
        description="When the figure's bones have keys, key the new rig's controls to play them, as Transfer Daz "
                    "Animation to Rigify does; without it the figure stands still at the new rig's rest pose")

    @classmethod
    def poll(cls, context):
        return motion.figure_of(context.active_object) is not None

    def execute(self, context):
        figure = motion.figure_of(context.active_object)
        before, limited = rollback.Snapshot(context), importer.limits_state(figure)
        try:
            result = rigify_rig.add_rigify(context, figure)
        except Exception as e:  # Rigify's and our refusals are messages, not tracebacks
            why, problems = str(e), []
            made = before.new_ids()  # it failed half-way: the metarig, a rig without controls, widgets
            if made:
                for pb in figure.pose.bones:
                    for con in [c for c in pb.constraints if getattr(c, "target", None) in made]:
                        pb.constraints.remove(con)
                if limited:
                    importer.set_limits(figure, True)
                problems = before.restore()
                if problems:
                    why = f"{why}; could not put back: {'; '.join(problems)}"
            _say(self, "ERROR", why)
            return {"FINISHED"} if problems else {"CANCELLED"}  # FINISHED: Blender adds the undo step for what stayed
        if result["rigify_enabled"]:
            _say(self, "INFO", "Rigify was off: enabled it (Edit > Preferences > Add-ons)")
        _say(self, "INFO", f"{result['rig']}: {result['followed']} Daz bones follow it; IK Stretch starts off (stretched "
                           f"limbs deform differently in Daz)")
        if rigify_rig.has_animation(figure):
            if self.take_animation:
                try:
                    _say(self, "INFO", _transferred(rigify_rig.transfer_animation(context, figure)))
                except Exception as e:  # the rig is there: Transfer Daz Animation to Rigify can be tried again
                    _say(self, "WARNING", str(e))
        elif rigify_rig.is_posed(figure):  # it keeps its pose, and the bone scales a body shape gives it
            try:
                rigify_rig.match_pose(context, figure)
                _say(self, "INFO", f"{result['rig']}: in the figure's pose, the limbs at FK")
            except Exception as e:
                _say(self, "WARNING", f"{result['rig']}: not in the figure's pose ({e})")
        return {"FINISHED"}


def _transferred(r):
    """What rigify_rig.transfer_animation did, for the user."""
    return (f"{r['rig']}: frames {r['first']}-{r['last']}, {r['controls']} controls keyed, {len(r['limbs'])} limbs left "
            f"at FK, their IK controls aligned at the joints")


class DBB_OT_rigify_transfer(bpy.types.Operator):
    bl_idname = "object.dbb_rigify_transfer"
    bl_label = "Transfer Daz Animation to Rigify (Daz)"
    bl_description = ("Key the Rigify controls, frame by frame, to play the animation on the Daz bones; the limbs are "
                      "left at FK, where it matches, and the IK controls follow at the joints; the Daz bones' own keys "
                      "are muted")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return rigify_rig.control_rig(motion.figure_of(context.active_object)) is not None

    def execute(self, context):
        try:
            r = rigify_rig.transfer_animation(context, motion.figure_of(context.active_object))
        except Exception as e:  # our refusals are messages, not tracebacks
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        _say(self, "INFO", _transferred(r))
        return {"FINISHED"}


UNKNOWN_NAMES = "unknown names"  # of a motion's bones, where retarget.SOURCE_LABELS names their source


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
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        if m["missing"]:
            warnings = [*warnings, f"not matched: {', '.join(m['missing'])}; set them in the sidebar (Ropeway > Motion)"]
        kind = retarget.SOURCE_LABELS.get(m["source"] or "", UNKNOWN_NAMES)
        _say(self, "INFO", f"{source.name} ({kind}): {len(m['map'])} bones matched to {figure.name}, "
                           f"{len(m['unknown'])} not; Ropeway > Motion > Apply Motion keys them", warnings)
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
            _say(self, "ERROR", str(e))
            return {"CANCELLED"}
        done = (f"{figure.name}: {r['bones']} bones keyed in {r['seconds']:.1f} s, frames {r['first']}-{r['last']}, "
                f"hips scaled {r['scale']:.3f}")
        if r.get("rigify"):
            done = f"{done}; the Rigify rig took them ({r['rigify']['controls']} controls)"
        _say(self, "INFO", done, r["warnings"])
        return {"FINISHED"}


class DBB_PT_motion(bpy.types.Panel):
    bl_label = "Motion"
    bl_idname = "VIEW3D_PT_dbb_motion"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Ropeway"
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
        kind = ui(retarget.SOURCE_LABELS.get(source.get(motion.KIND, ""), UNKNOWN_NAMES))
        layout.label(text=f"{source.get(motion.FILE, source.name)} ({kind})", icon="ARMATURE_DATA", translate=False)
        layout.label(text=ui(f"Onto {figure.name}"), icon="OUTLINER_OB_ARMATURE", translate=False)
        items = source.dbb_motion_bones
        matched = sum(1 for it in items if it.target)
        wm = context.window_manager
        layout.prop(wm, "dbb_motion_all_bones", text=ui(f"All Bones ({matched} of {len(items)} matched)"),
                    translate=False)
        col = layout.column(align=True)
        for it in items:
            if wm.dbb_motion_all_bones or not it.target:
                col.prop_search(it, "target", figure.data, "bones", text=it.source, translate=False)
        layout.prop(context.scene, "dbb_motion_in_place")
        layout.operator(DBB_OT_apply_motion.bl_idname, icon="ACTION")


def menu_func_object(self, context):
    if motion.figure_of(context.active_object) is None:
        return
    self.layout.operator(DBB_OT_add_rigify.bl_idname)
    self.layout.operator(DBB_OT_rigify_transfer.bl_idname)


def menu_func_import(self, context):
    self.layout.operator(DBB_OT_import_package.bl_idname, text="From Daz Studio (Ropeway package)")
    self.layout.operator(DBB_OT_import_face_capture.bl_idname, text="Face Capture for Daz Figure (.csv, .txt)")
    self.layout.operator(DBB_OT_load_motion.bl_idname, text="Motion for Daz Figure (.bvh, .fbx)")


def menu_func_export(self, context):
    self.layout.operator(DBB_OT_export_to_daz.bl_idname, text="To Daz Studio: Shape and Pose")
    self.layout.operator(DBB_OT_export_clothing.bl_idname, text="To Daz Studio: Clothing or Prop")
    self.layout.operator(DBB_OT_cameras_to_daz.bl_idname, text="To Daz Studio: Cameras")
    self.layout.operator(DBB_OT_export_engine.bl_idname, text="Daz Figure for Unity or Unreal (.fbx)")


CLASSES = (DBB_KeyToSend, DBB_FigureToDress, DBB_UL_keys_to_send,
           DBB_OT_import_package, DBB_OT_import_sent, DBB_OT_update_old, DBB_OT_keep_both,
           DBB_OT_export_to_daz, DBB_OT_export_clothing, DBB_OT_clothing_at_rest,
           DBB_OT_cameras_to_daz, DBB_OT_send_to_daz, DBB_OT_dismiss, DBB_OT_use_cycles,
           DBB_OT_add_rigify, DBB_OT_rigify_transfer, DBB_OT_reset_sliders, DBB_OT_apply_shape,
           DBB_OT_unlock_shape, DBB_OT_toggle_limits,
           DBB_OT_import_face_capture, DBB_OT_export_engine, DBB_OT_face_live_start,
           DBB_OT_face_live_stop, DBB_OT_face_live_record, DBB_OT_face_live_stop_recording, motion.DBB_MotionBone,
           DBB_OT_load_motion, DBB_OT_apply_motion, DBB_PT_link, DBB_PT_sliders,
           DBB_PT_face_capture, DBB_PT_motion)


@bpy.app.handlers.persistent
def _another_file(*_args):  # the figures of this one are gone
    live.stop(keep_recording=False)
    link.forget()


@bpy.app.handlers.persistent
def _before_save(*_args):
    link.saving(False)


@bpy.app.handlers.persistent
def _after_save(*_args):
    link.saving(True)


@bpy.app.handlers.persistent
def _after_undo(*_args):
    sent.after_undo(bpy.data.objects)


HANDLERS = (("load_pre", _another_file), ("save_pre", _before_save), ("save_post", _after_save),
            ("save_post_fail", _after_save), ("undo_post", _after_undo), ("redo_post", _after_undo))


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
    for when, what in HANDLERS:
        getattr(bpy.app.handlers, when).append(what)
    bpy.types.TOPBAR_MT_file_import.append(menu_func_import)
    bpy.types.TOPBAR_MT_file_export.append(menu_func_export)
    bpy.types.VIEW3D_MT_object.append(menu_func_object)


def unregister():
    for when, what in HANDLERS:
        if what in getattr(bpy.app.handlers, when):
            getattr(bpy.app.handlers, when).remove(what)
    live.stop(keep_recording=False)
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
        if cls.is_registered:  # Blender drops one itself when an old extension registers its operator
            bpy.utils.unregister_class(cls)
