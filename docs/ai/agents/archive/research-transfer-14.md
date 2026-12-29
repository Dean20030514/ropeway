# 调研第三部分第 14 节：精度修正、材质、相机灯光、衣服平滑、身材滑块（2026-12-08，第 17–21 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户在对话里选了本轮 8 项：多 UV 集、关节限位、姿势预设翻倍、Rigify 手部、相机与灯光、身材滑块可调、材质更像 Iray、Blender 衣服平滑防穿插。方式同上，九路并行，全程只读：GitHub 经 `gh api`（没克隆，Diffeomorphic 的几个源文件下载到会话临时目录阅读）；Blender 源码经 projects.blender.org 的 Gitea 接口和 GitHub 镜像；DAZ 文档和论坛、BlenderArtists 经网页抓取；用户素材库、DS6 自带的 MDL 和 SDK 头文件只读扫描（没复制、没写入）。
X 只用网页搜索（`site:x.com`，没有结果），没开浏览器；Reddit 不让自动访问，可以自己搜：“Genesis 8.1 UV Blender white face”“Daz to Blender cameras lights”“Rigify Genesis 9 thumb metacarpal”“Mixamo to Genesis 9 Blender”“Daz Iray skin Cycles volume”“Daz pose preset from Blender doubled”。

平台和竞品（自第 13 节以来）：

- DAZ：公开版仍是 6.26.2026.30901，更新记录停在 33617（未转公开），SDK 页面没变。插件不用重编。
- Blender：5.3.1 于 12-08 发布（标签 `v5.3.1`，6dba84d904），67 处修复，没有 Python 接口改动；与 Ferry 相关的有带驱动的形态键应用到 Basis 时崩溃（#166663）、建图像材质网格后切到材质预览崩溃（#166367）。5.2.6 未出（里程碑 12-15，这两处在回移候选里）。5.4 alpha 自 12-07 没有影响 Ferry 的接口改动（`FCurve.is_valid` 弃用，Ferry 没用）；OpenPBR BSDF 节点只在 5.4 alpha（Cycles 完整，EEVEE 缺内部体积、薄膜、各向异性），5.4 预计 2027-05 发布。
- CI：actions/checkout v7.0.1、cache v6.1.0、setup-python v7.1.0 仍是最新；CPython 3.15.3 于 12-08 发布（`python-version: "3.15"` 自动取到）；CI 固定的 Blender 5.2.5、5.3.1 哈希与官方一致。本机实测用的 Blender 5.3 还是 5.3.0。
- Smart App Control：微软的规则没变；新的第三方报告 FanControl #4303（12-08）、obs-backgroundremoval #965（12-05，靠代码签名解决）都是未签名 DLL 被拦（CodeIntegrity 事件 3077），与文档里的推断一致。
- 竞品：Diffeomorphic 没有新版本；12-07 修了 #132（空 `push` URL）和 #133（HD 网格补齐 UV 层，维护者说身体材质的 UDIM 仍偏）；[#129](https://github.com/Diffeomorphic/import_daz/issues/129) 有人在 236 个角色上比较皮肤接法（Iray 接法中位色差 ΔE 2.5，SSS 接法 3.7；对比设置 Burn Highlights 1、Crush Blacks 0、gamma 2.2、曝光对齐 Standard）。官方桥、DazBridgeUtils、cc_blender_tools 没有新动态。新仓库都不是桥（MictlanLabs/Daz3D-MCP 等让 AI 操作 DAZ；JRRedtail/JointForge 在 Blender 里做 G8 JCM）。
- 需求（9 月至 12-08，按不同来源数）：材质约 7 处，最多；在 Blender 里把 Mixamo/BVH 动画套到 Genesis（含手指）约 5 处（不在本轮候选里）；Rigify 手部约 3 处；多 UV 集约 2 处，但是确定的错误；相机灯光 1 处；关节限位、姿势预设翻倍、身材滑块、衣服回 DAZ 各 0–1 处。不少人还在用 DS 4.24（Ferry 只支持 DS6，只作记录）。

多 UV 集：

- Ferry 现状：`dbb_export.js` `exportMesh` 读 `shape.getGeometry().getUVs()`，即几何体的 DSON `default_uv_set`，不是材质用的那套；`format/SPEC.md` 写的“mesh's active UV set”与代码不符。Blender 端 `shading.Builder.uv_vector` 找不到材质要的 UV 集时不接 UV Map 节点，悄悄用默认层。
- 已经出错：第 5 项的 G3F + Genevieve 7 有 17 个材质都用 “Genevieve 7”，包里却是 “Base Female”（与素材库的 Base Female 逐角相同）。躯干、腿、手臂、耳朵每个面，脸 1588 个面里 1432 个的 UV 不同，最大差 0.024（4K 贴图约 99 像素）。（2026-12-08 更正：17.1 实测导出的包与素材库 DSON 逐角比，17000 个面里 16210 个不同，最大距离 0.017，约 71 像素。）第 5 项的 G3F 渲染对比是在错的 UV 上做的。G9 的 Daz Originals 和 Laura 全用默认的 “Base Multi UDIM”，不受影响。
- 用户素材库里会出错的：G3F 的 Genevieve 7、Victoria 7、Teen Josie 7 等角色预设（整套换 UV 集）；几个 G3F 角色的指甲用另一套；一套 G3M 角色的眼睛指定了没装的 UV 集（所以要以 DAZ 实际解析出的为准）；几件衣服和道具各表面用不同 UV 集；Cayman 的 G9 Legacy UVs 脚本（负数 UDIM，Blender 从 1001 起的贴片表示不了）。
- DSON：材质实例的 `uv_set` 指定这个材质用哪套；各 UV 集接缝不同，每套要自己的角下标（G8F Base Female 18332 个 UV、3382 个覆盖）。
- DAZ Script（只见文档，DS 6.26 未实测）：`DzMaterial.getActiveUVSet(shape)`、`getUVSetControl()`；`DzGeometry.getNumUVSets()`、`getUVSet(i)`；`DzUVSet.getMapIndex(vertex, facet)` 取每个角的值下标。一篇老论坛帖说用基础网格的面下标读其他 UV 集读出乱码，要先探测。
- Diffeomorphic：每个材质记 `uv_set`，建全部用到的 UV 层，材质里加 UV Map 节点（`cycles.py addUvNode`），删没用的层；官方桥只有一套。
- Blender：最多 8 个 UV 层，超出时 `uv_layers.new()` 返回 None（Ferry 的 `build_mesh_object` 会因此出错）；`shading.py` 已按材质的 “UV Set” 放 UV Map 节点和法线贴图的 `uv_map`；`bake.py` 只用当前渲染层，贴片取材质的中位数，要改成各材质自己的层。

关节限位：

- DAZ：通道有 `clamped`、`min`、`max`；值 = clamp((raw + 加项) × 乘项, min, max)（`platform-facts.md` “ERC”）。“Limits On” 是场景实例上的 `setIsClamped`，场景文件可以逐通道关（DAZ 自带的 Dance 动画场景就关了 `l_foot` 的 Y），所以要读场景实例的 `isClamped()`，不读 `.dsf` 的默认值。G9：362 个旋转通道限位、52 个锁定、3 个不限，93 个平移通道有限位。各轴最大限位之和超过 270° 的只有大腿和上臂，这类姿势 Blender 可能读到另一组等价欧拉角（现在就如此）。
- Blender：Ferry 的驱动用 LOCAL_SPACE 读骨骼，会看到约束之后的值。Limit Rotation 的欧拉分解与 Ferry 的驱动、导出相同；默认（4.2 起）夹到圆周上最近的边界，与 DAZ 不同（限位 −95..50 转到 170°，Blender 得 −95，DAZ 得 50），`use_legacy_behavior=True` 按数值夹，±180° 内与 DAZ 相同。要放在滑块的 Copy Rotation 之后、关节中心移动的那对 Copy Transforms 之前。Rigify 控制器不受限，IK 手可能够不到目标。
- 竞品：Diffeomorphic 和官方桥都加 LIMIT_ROTATION，都不夹修正形变的驱动；Diffeomorphic [#115](https://github.com/Diffeomorphic/import_daz/issues/115) 报约束误夹合法姿势，维护者的答复是导入姿势时关掉限位。只在驱动里夹、不约束骨骼时骨骼和修正形变不一致，两种 DAZ 模式下都不对，不采用。

姿势预设翻倍：

- DAZ 的姿势预设存用户自己的值（raw）：用户素材库 204 个 G9 姿势预设里，扭转骨骼在 145 个里都写了且全为 0；眼睛写 0（DAZ 显示的 −3/+3 来自公式）；`body_ctrl_*` 显式写 0。载入预设就是把值写进 raw（`platform-facts.md` 已测）。预设超出限位时 DAZ 按偏好设置处理，可能弹框。
- Ferry：`exporter.pose_channels` 写显示值（含公式部分），`dbb_import.js` `applyPose` 载入后用 `setShown` 修回；在内容库直接双击时跳过这一步，公式部分再加一次：扭转骨骼、跖骨、眼睑、胸肌约 2 倍，眼睛 −6/+6，偏移通道的滑块部分加两次。
- 正确的预设：每个通道写“显示值 − 公式部分”。被驱动的通道写用户自己的部分（通常为 0），并且要显式写出，否则会留下之前的值；偏移通道去掉滑块部分；眼睛这类常数公式 Blender 现在不知道，要由 DAZ 导出时作为常数偏移通道带出（`exportControls` 现在跳过它们）。
- Diffeomorphic `export_tools/pose_preset.py` 的 `setupDriven` 跳过有驱动的通道，只写用户能摆的通道（老问题 “Save pose preset doesn't work with PECTORAL” 也是这样修的，只见搜索摘要）。

Rigify 手部：

- G9 的手：`l_hand` 下是 `l_thumb1` 和 4 根掌骨，手指第一节挂在各自的掌骨下；`l_thumb1` 本身就是拇指的掌骨。
- 根因（读 Blender 5.3 自带 Rigify 的源码）：`limbs.super_finger` 的第一节（拇指也是）只按第二节控制器的方向做最短转动，第一节控制器的扭转传不到它，弯曲加侧摆时的扭转部分也丢（即 `platform-facts.md` 记的 0.03–0.37 cm）；没有参数能改。掌骨在 “Extra FK Controls” 下各有控制器，已经精确。拇指另有偏差，因为 Rigify 把拇指挂在食指掌骨（palm.01）下，DAZ 挂在手上。
- 做法（由源码推出，待测试确认）：生成骨架后给 10 根第一节 ORG 骨骼各加一个只取 Y 扭转的 Copy Rotation（自定义空间取 stretch MCH），模板骨架里拇指改挂到手；`_Matcher` 不用改。Diffeomorphic 同样丢第一节的扭转，转动画时丢掉掌骨；cc_blender_tools 在骨架外改拇指的父级。
- 代价：改了第 6 项的骨架（新骨架带版本标记，旧骨架照旧），第 6、10.4 项的检查要重跑；Blender→DAZ 会带上手指第一节的扭转，DAZ 按 ±5° 限位夹。

相机与灯光：

- Ferry 现状：`collectEntries()` 丢掉没有几何体的节点，相机、灯光从不进包；只选相机时报 “nothing to export”。
- 相机：DAZ 的 Frame Width 是画面的高（DSON 的 `yfov = 2·atan(FrameWidth / 2f)`，单位是弧度，规格写的是度），对应 Blender `sensor_fit = 'VERTICAL'`、`sensor_height`；焦距直接对应；对焦距离单位 cm。镜头平移的单位和 DOF 的 F 值换算（Diffeomorphic 用除以 10）没有定论，要实测。DAZ 和 Blender 的相机都朝本地 −Z、+Y 向上，世界矩阵是 `matrix_to_blender(M) @ C`，不是物体用的 C·M·Cᵀ。`tests/blender/render_compare.py` 的 `make_camera` 已有一份手写换算。
- 灯光：点光、聚光、平行光（都继承 DzDistantLight），光度模式下的光通量（lm）、色温、Light Geometry（点、矩形、圆盘、球、圆柱）、双面、IES；材质发光有 cd/m²、kcd/m²、lm、W 等单位。lm 换 Blender 瓦数没有公认系数：教科书 683 lm/W，Blender 手册的表格约 345–380，Diffeomorphic 用 7500（经验值）；Ferry 的材质发光把 1500 cd/m² 当强度 1，也没校准。只能逐类实测。
- 环境：DS6 场景里的环境节点（模式、HDRI、强度、旋转、朝向；天空是 Hosek–Wilkie）和色调映射节点；环境球的经纬方向和旋转符号要实测。
- 竞品：Diffeomorphic 的 `camera.py`、`light.py`、`render.py` 做 DAZ→Blender；官方桥把 FBX 的 `IncludeLights`、`IncludeCameras` 关掉；Blender→DAZ 只有 mcasual 的脚本和付费的 Matronius。
- 格式：只含相机的包按 0.11 的规则 2 会被拒，要升版本。

材质：

- G3 皮肤偏亮的主因（MDL 源码确认）：Iray Uber 的 Base Color Effect 为 Scatter & Transmit 时，反射的漫射是 (1−tw)·avg(D)·D/max(D)；Ferry 的 `material._skin_base` 用 (1−tw)·D，只对 Scatter Only 和 Intensity 模式成立。典型皮肤像素约亮 1.6 倍，嘴唇约 2 倍，与测得的嘴唇 > 脸 > 手臂一致。耳朵另因随机游走半径几乎是白的。G9 的 PBRSkin 没有这一项。
- EEVEE 里睫毛、眼睛、泪膜、眼窝偏亮：不开光线追踪时这些薄的高光层反射整个环境球（Cycles 里反射光线打到脸上）；Ferry 只在有发丝时开光线追踪。薄壁材质在 EEVEE 还要 Thickness 输出 0 和 `thickness_mode = 'SLAB'`。另外，渲染对比的材质遮罩不看镂空，睫毛区域混进了后面的眼睑，G3F 的 EyeMoisture（镂空 0）占了眼睛的像素。
- 高光：Iray 的层权重同时缩放 F0 和 F90，Ferry 只缩放 F0（F90 仍是 1）；G9 PBRSkin 的高光遮蔽（Facing/Grazing）被忽略，所以 G9 在 Cycles 里对得上（0.92–1.02）可能是误差互相抵消；G9 Laura 唯一的法线贴图是 Detail Normal Map，Ferry 没接；Uber 双瓣高光的比例方向反了（G8 的 Uber 皮肤受影响，测试角色没用到）；凹凸距离 Iray 按贴图像素算，Ferry 固定为值 × 1 mm，4K 时约强 2 倍。
- Blender 5.2/5.3：Principled 有 Thin Wall、Coat IOR/Tint/Normal；随机游走 5.2 起接受负各向异性；EEVEE 的 SSS 只是屏幕空间。
- 参考：Diffeomorphic 的 `cycles.py buildColorEffect` 和 `cgroup.py ColorEffectGroup` 实现了同样的 Scatter & Transmit 拆分，`buildDualLobe` 用 Fresnel 混合让 F90 约等于权重，`buildBumpMap` 的距离是 2 × 像素大小。官方桥的材质是固定的节点组，没什么可借。
- 除 Scatter & Transmit 的公式外，各项对渲染的影响都是估计，要先改好测量方法（按镂空的遮罩、样板场景、去高光和去透射的分项渲染）再逐项实测。

Blender 做的衣服回 DAZ：

- DAZ 自带 G9 衣服的平滑设置：衣服 `.duf` 的 `modifier_library` 里一条 `DzMeshSmoothModifier`（`studio/modifier/smoothing`）：Enable Smoothing 开、Smoothing Type 为 Base Shape Matching、Smoothing Iterations 2、Weight 0.5、Interactive Update 关、Collision Item 为 `name://@selection:`（所穿的人物）、Collision Iterations 3。
  Base Bikini 和 Worker Uniform Belt 关着；Toon 短裤用 Generic 且关着（`platform-facts.md` 记的 “G9 Base Shorts 平滑关” 是 Toon 版）。DAZ Script：`new DzMeshSmoothModifier()`、`addModifier`、各 `get…Control().setValue()`、`setCollisionItem(node)`。
- 肚脐偏 0.16 cm 的推断原因：默认 G9 拨着 `body_bs_Navel_HD3`（72 个顶点，最大 0.835 cm，全在肚脐）。Transfer Utility 先按当前形状减去这个形变，之后自动跟随再投影加回，两次投影不对称；BaseFeminine 拨到 1 时差 0.77 cm 也是同一机制。DAZ 自带衣服按基础形状建模、不反向，所以没有这个问题。验证：把这个形变调到 0 再适配，预期降到 0.01 cm 以下。精确贴合可以加一个按原模型做的隐藏形变（Morph Loader，要 Morph Loader Pro）。
- 面组：Transfer Utility 把面重新分到骨骼名的组，DAZ 自带衣服也是如此，并带 selection map（在 DAZ 里点衣服能选中骨骼）。保留 Blender 的面组要关掉这两项，代价是不能点选骨骼。
- 其他差异：Ferry 写的衣服内容类型是 `Follower`，DAZ 自带的是 `Follower/Wardrobe/Shirt` 等，可以设。
- 竞品：官方桥、Diffeomorphic 都不把衣服送回 DAZ；Diffeomorphic 在 Blender 里用 Shrinkwrap 和遮罩防穿插，并指出 DAZ 的平滑只有 Interactive Update 开着或烘焙后才进导出的几何（[#98](https://github.com/Diffeomorphic/import_daz/issues/98)），要探测它是否影响实测。

身材滑块：

- G9 的身材形变除顶点外：3922 个关节中心分量、3923 个末端分量（全是线性加法，中心和末端一起动，没有朝向）；408 个缩放输出（都是整体缩放：头、手、脚、胸等骨骼，身高、整体放大的人物节点）；DAZ 自带的 6 个 “Base Characters 9” 都改骨骼或人物缩放；LegsLength 还驱动 hip 的平移（每单位 22.95 cm）；562 个修正形变受身材控制（264 个是乘法，形如“修正 × 身材”）。“Adjust Rigging to Shape” 的结果只有做过 ERC Freeze 才跟着滑块走。
- 已有基础：0.11 的读者已支持 `Control.slider`、表情形变、平移偏移通道、`driven_pivots`（两根隐藏骨骼的精确中心移动）、受控制的修正形变和贴合物体的投影形变；不让身材做滑块只是 `sliderGroupOf()` 只认 `/Pose Controls`，以及 SPEC “Sliders” 的一句话。
- 缺的：骨骼和人物的缩放（DAZ 137/138 根骨骼不继承缩放，要缩放辅助骨骼加子骨骼的反向补偿）、与角色一致的静止姿势、末端点、Rigify 和 IK。
- Blender：骨骼静止位置不能用驱动改，只能用姿势空间的辅助骨骼；骨骼缩放不同时双四元数蒙皮与 DAZ 有已知差（缩放 1.30 时最多 0.51 cm），这些顶点达不到 0.001 cm；全身中心移动可能要约 290 根辅助骨骼、约 860 个驱动（第 9.1 项 123 根时播放已从约 1000 降到 196–261 fps）；形态键内存不是问题（约 40 个身体键约 12 MB）。Rigify：身材一变控制器停在旧关节（偏 11–23 cm），IK 链长不变，够不到目标，要重建骨架。Blender→DAZ：姿势按移动后的中心量，DAZ 要有同样的身材值。
- Diffeomorphic：`GS.ercMethod` 有平移驱动、ERC 骨骼、改编辑骨骼三种，都不支持 `end_point`（[#118](https://github.com/Diffeomorphic/import_daz/issues/118)），维护者说不适合 IK 和 Rigify；官方桥烘死。
- 这会推翻 2026-12-06 的决定（history.md “已答复”第 12 条：身材滑块保持固定）。

结论：规划草稿见第 17–21 项（第 17–20 项的原文现在在 `docs/ai/agents/history.md`，第 21 项在 `plan.md`）。
