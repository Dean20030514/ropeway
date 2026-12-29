# 调研第三部分第 10 节：动画双向（2026-12-07，第 10 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读：GitHub 经 `gh api`（没克隆、没装没编），论坛、博客、DSON 规范和 DAZ Script 参考经网页搜索和抓取；X 只用网页搜索（`site:x.com` 被忽略，改用限定 x.com 域名的搜索），没开浏览器；YouTube 页面抓不到，只看了标题和搜索摘要；Reddit 不让自动访问。本机只读扫了两个素材库里全部 24279 个 `.duf` 的 `animations` 结构（只看字段形状和键数，没复制）。

现状：

- 现成工具：Diffeomorphic 5.3.0（2026-11-26）起只修兼容，维护者拒了动画方面的新功能（重定向时的关节平移 [#52](https://github.com/Diffeomorphic/import_daz/issues/52)、自动口型 [#34](https://github.com/Diffeomorphic/import_daz/issues/34)）；官方桥 2025-05 后没有提交；Sagan（DAZ→Alembic，把 dForce 结果带进 Blender 的常用做法）2026-07 出了 Sagan 5，作者说不支持 DS6。DS6 没有 aniMate，aniBlock 和依赖它的 Speech Salad 都用不了（论坛，2026 年中）。
- 付费工具：Blender T.V. Studio（$99.99，G3–G9 导入带姿势预设动画、批量 Mixamo）；Matronius 的 Blender to Daz Studio Plugin（$49.99，.blend→.duf 保留关键帧，但写明不支持直接导到 G8/G9）；Rig-GNS Pro（G9 绑定，动画以 BVH 回 DAZ）；Morph Animator（$25，2026-10，网格运动逐帧做成形变回 DAZ，不动骨骼）；RetargetKit（没有 G9）。没有一个能把 G9 的 Blender 动作（骨骼加形变）直接写成 `.duf`。

用户需求（2024–2026，按独立来源数排）：

1. Blender→DAZ 动画（7 处）：只认 MHX/Rigify，要先手动把 IK 转 FK 并烘焙，手脚滑、扭曲；用 Rig-GNS、Auto-Rig Pro 做的动画回不去（另 5 处）。X 上有人想把 Blender 做的动作送回 DAZ 去算 dForce 布料和头发，但没有办法（2025-05）。
2. 帧率和时间（5 处）：官方桥把 Blender 改成 25 fps、键落在帧之间（[DTB #164](https://github.com/daz3d/DazToBlender/issues/164)）；FBX 帧数被截短；Diffeomorphic 按秒×帧率出小数帧，IK 对齐每三帧失败一次（[#70](https://github.com/Diffeomorphic/import_daz/issues/70)）。
3. dForce 模拟结果原样进 Blender（5 处）：靠 Sagan/Alembic，不支持 DS6，不带材质。
4. 表情和形变动画丢失（4 处）：厂商的表情是自定义形变，要先载入缺的形变；口型键到了嘴不动（官方桥把驱动挂在形态键的值上，盖掉关键帧，推测）。
5. DS6 时间轴和插值（4 处）：默认样条插值，在后面打键改了前面；有人说线性插值不正常；选框和粘贴整个姿势没了。
6. 动捕重定向到 DAZ 人物（4 处）：Mixamo 前缀变成 `mixamorig1:` 后手指丢失（[#131](https://github.com/Diffeomorphic/import_daz/issues/131)）；只重定向 hip 的平移。
7. DAZ 的限位和锁定悄悄挡住导入的动画（4 处）。
8. DAZ→Blender 要先烘焙（3 处）：aniBlock 要先“Bake To Studio Keyframes”，DS 的 IK 要先烘到变换。
9. 静止姿势和姿势翻倍（2 处）：动画套到已摆姿势的人物上翻倍。

做法：

- 官方桥（Apache-2.0）：DAZ 端调 DAZ 自己的 FBX 导出器带动画；新导出路径（DazBridgeUtils `DzBridgeAction::exportAnimation`）在播放范围内每帧一个键，旋转按骨骼的旋转顺序合成后再拆成 XYZ 欧拉，扭转骨并到父骨骼，有关键帧的形变作为 FBX 自定义属性每帧一个线性键；没设 FBX 的时间模式。Blender 端 FBX 导入后按骨骼名硬编码对调分量和正负号，丢掉根的转动；读 `.duf` 姿势只取第一个键。没有回传。
- Diffeomorphic（GPL-2.0-or-later）：导入（`animation.py`）读 `scene.animations`，只看第一个键的插值（LINEAR、CONSTANT 照搬，其余当 Bezier；规范拼作 `CONST`，大概对不上），把所有通道补到全部键时间的并集，帧 = 秒×帧率（帧率是选项，默认 30），逐帧摆好再 `keyframe_insert`；遇到 aniMate 数据报错，让用户先烘焙。
  导出（`export_tools/pose_preset.py`）只读当前动作的 F 曲线（约束、IK、NLA 都不算，Rigify/MHX 要先“Bake Pose To FK Rig”，IK 四肢另外烘），每帧一个键 `[帧/帧率, 值]`，不变的通道（差小于 0.01）只写 t=0 一个键，不写插值，有驱动的通道跳过。重定向（`retarget_bvh`）每帧按世界矩阵重定向，只移 hip。
- 别的：没找到别的 DSON 动画写出器；versluis/animmorph（CC0）把 OBJ 序列做成每帧一个形变。

平台事实：

- DSON：`scene.animations[]` 是 `{url, keys}`，键 `[时间, 值]`，可选第三项 `["TCB", t, c, b]`、`["LINEAR"]`、`["HERMITE", p0, p1]`、`["CONST"]`；不写插值时浮点通道按 Catmull-Rom（[规范](http://docs.daz3d.com/doku.php/public/dson_spec/object_definitions/channel_animation/start)）。
  时间按秒：场景文件的 `animation_settings` 里帧率单列（`current_frames_per_second`），`animation_range` 以秒计。本机 24279 个 `.duf` 里 18460 个有 `animations`，约 1920 万个键没有一个带插值项；带多个键的 119 个，其中 DAZ 自带的 7 个 G9 Motion 模板（`scene` 类）每帧一个键、30 fps，还动了人物节点的平移和转动；没有 `preset_animation` 类型。场景文件的 url 是 `<节点>:<资产>#<id>?rotation/x/value`，预设用 `name://@selection`。
- aniBlock（`.gfa`）是私有二进制，读不了，只能在 aniMate 面板里烘成 Studio 关键帧。
- DAZ Script（DS4 参考，DS6 没有逐个核实）：DzTime 每秒 4800 tick；`Scene.getTimeStep()` 是每帧的 tick 数，另有 `getAnimRange/getPlayRange`、`setTime/setFrame`；属性有 `getNumKeys`、`getKeyTime`、`getKeyValue`、`getKeyInterpolationType`、`setValue(tm, v[, 插值, p0, p1, p2])`、`deleteKeys`、`getValue(tm)`（含 ERC）、`getRawValue(tm)`（用户值）；节点有 `getWSTransform(tm)`。新键默认 TCB，`Scene.setDefaultKeyInterpolationType()` 自 4.22 起（论坛）。
- Blender 5.x：分层动作，`act.slots.new(id_type='OBJECT')`（形态键用 `'KEY'`），`anim_utils.action_ensure_channelbag_for_slot`，`fcurves.new`，`keyframe_points.add` 加 `foreach_set('co' / 'interpolation')`；一个动作能同时有骨架和形态键两个槽。网格缓存修改器（Mesh Cache）自带，读 MDD、PC2。

要防的坑：被 ERC 驱动的通道不能用户值、公式值都算一遍（写用户值，或写显示值、载入时扣掉公式部分）；秒换帧出小数帧；hip 和人物节点的平移、转动；DAZ 限位按通道夹，Blender 的限制约束按合成后的欧拉夹（[#115](https://github.com/Diffeomorphic/import_daz/issues/115)）；驱动盖掉形态键上的关键帧；欧拉角跨 ±180° 要接续。

结论：做法按 `docs/ai/agents/history.md` 第 10 项和“已答复”第 14 条：两个方向都逐帧烘焙，帧率跟随来源；Blender→DAZ 按求值后的骨骼算通道，任何经约束带动 DAZ 骨骼的绑定都不用先转 FK；dForce 模拟结果写成 PC2 网格缓存；导入的动画可以转到 Rigify 控制骨架上。

X：限定 x.com 的搜索只找到少量营销帖和上面那条回传需求；Rokoko、Mixamo 加 G9、aniBlock、DS6 时间轴、Blender→DAZ `.duf` 都没有结果。需要的话请自己在 X 上搜：“daz blender animation”“genesis 9 blender animation”“blender to daz animation”“diffeomorphic animation”“G9 mixamo”“G9 rokoko”“dforce blender animation”“DAZ Blender アニメーション”。
Reddit 关键词：“daz to blender animation”“diffeomorphic save pose preset animation”“blender animation to daz studio”“genesis 9 mixamo daz”“dforce alembic blender”。
