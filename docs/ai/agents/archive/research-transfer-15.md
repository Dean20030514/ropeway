# 调研第三部分第 15 节：身材应用到静止姿势、0.4.0 发布、需求统计（2026-12-11，21.2、第 23–24 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了 21.2、`live-testing.md` 瘦身、0.4.0 发布准备。方式同上，五路并行，全程只读：GitHub 经 `gh api` 和原始文件（没克隆，几个源文件放在会话临时目录阅读）；Blender 源码经 projects.blender.org；DAZ 文档和论坛、BlenderArtists、微软和 GitHub 文档经网页抓取。X 只用网页搜索（`site:x.com`，窗口内没有结果），没开浏览器；Reddit 不让自动访问，可以自己搜：“diffeomorphic morph armature”“change body shape after rigify”“blender morph back to daz Morph Loader Pro”“Daz 6 Blender bridge”“Genesis 9 Mixamo Blender”。

平台和竞品（自第 14 节以来）：

- DAZ：公开版仍是 6.26.2026.30901（文档首页标为 Public Beta）；更新记录里的 32300、33617 只在私有通道（33617 修了挂在父级下的 Strand-Based Hair 变换被加两次，导出也受影响；SDK 的 `dpc.exe` 有了签名）。SDK 页面没变，插件不用重编。
- Blender：5.2.6 没出（5.2 LTS 里程碑 12-15），5.3.1 是最新（12-08）；CI 固定的 5.2.5、5.3.1 哈希仍对。5.4 alpha 自 12-07：`StringProperty(subtype='BYTE_STRING')` 收 `bytes`、实验性的 Dynamic Override（新 ID 类型，曾让物体数据上的驱动不更新，12-10 修好）、形态键编辑器改用新的动画过滤；没有动约束、动作槽位和扩展清单。Python 3.15.3（12-08）；Qt 6.10.x 最新仍是 6.10.3（与 DAZ 一致）。CI 的三个 action 都是最新版。
- 竞品：Diffeomorphic 没有新版本，12-09 把皮肤方式改名为 IRAY (SSS)/IRAY (Volume)，#134 修了 Base Color Effect 下皮肤发绿；官方桥 [#238](https://github.com/daz3d/DazToBlender/issues/238)（12-10）有人问是否已弃坑；cc_blender_tools 2.4.5 预览 4（12-11）。新仓库都不是桥（MCP、UE 转换工具等）。

需求（9 月至 12-11，按不同来源数，DAZ 论坛按“blender”搜到的约 250 帖、Diffeomorphic 自 9 月的 45 个 issue 等）：

- 最多的是“DS6 + Blender 5 没有人维护的桥”，约 9 处（官方桥 #238、论坛 [“DAZ to Blender 5”](https://www.daz3d.com/forums/discussion/772291/daz-to-blender-5)、DS4 的桥在 DS6 加载不了等；Diffeomorphic 11-27 宣布不再积极开发）。其次材质约 10、Rigify/MHX 约 10、Geograft 与外壳约 9、公式精度约 9（多来自约 3 人）、Mixamo/BVH 套到 Genesis 约 7、G8/8.1 约 6、HD 约 5、游戏引擎导出约 5（都不经 Blender）。
- 候选里：Blender 的灯光回 DAZ 0；平滑与穿插 1（Diffeomorphic #98）；色调映射 2；身材与静止姿势约 3；安装问题约 2（没有 Smart App Control 的报告）；面捕 0。
- 21.2 专项（2025 年以来，约 14 处）：在 Blender 里改体形后骨骼不跟、转 Rigify 后身材形变失效（[Diffeomorphic #44](https://github.com/Diffeomorphic/import_daz/issues/44)）、想按新身材重新生成 Rigify 而维护者说“不能二次 Rigify”（[#103](https://github.com/Diffeomorphic/import_daz/issues/103)）；
  体形回 DAZ 只能靠 Morph Loader Pro 加 Reverse Deformation 另造形变，常出缩放错（[论坛 768626](https://www.daz3d.com/forums/discussion/768626)）。用户希望：骨骼和静止姿势跟着身材走、转过 Rigify 也能按新比例重建、修正形变和衣服照常、回 DAZ 时改人物自己的滑块而不是另造形变。

身材应用到静止姿势（21.2）：

- Diffeomorphic：`ercMethod` 的 ARMATURE 模式把中心公式变成骨骼上的 `HdOffset`，`daz.morph_armature`（`runtime/morph_armature.py`）每次都从存下的原始头尾加偏移写编辑骨骼（可重复执行），不处理末端（[#118](https://github.com/Diffeomorphic/import_daz/issues/118)：尾端平移得和头一样）；`daz.apply_rest_pose`（`apply.py`）先把骨架修改器应用成一个形态键，删驱动，再 `pose.armature_apply()`，其余形态键的增量不重新蒙皮。带 ERC 骨骼的骨架它拒绝转 Rigify/MHX。
- Blender：`pose.armature_apply` 读求值后的姿势（约束、驱动、IK 都算进去），只清原始的位置旋转缩放，驱动和约束留着会再加一遍；静止骨骼没有缩放；不动网格。`object.modifier_apply` 对带形态键的网格报错；5.1 加的 `shape_key_apply_to_basis` 会删掉所应用的键（带驱动时的崩溃 #166663 在 5.3.1 修好）。用 Python 改编辑骨骼的头尾会连带移动相连的父骨骼尾端和子骨骼头，开着 X 镜像还会镜像；编辑模式往返保留骨骼集合和自定义属性。
- Rigify：能原地重新生成到同一个骨架物体（`rigify_target_rig`），先删掉全部骨骼再从元骨架复制，清掉生成骨架上的动画和驱动；控件默认复用；目标骨架要可见可选。cc_blender_tools 的 `re_rigify_meta_rig` 和 MPFB2 也是先改元骨架、再原地重新生成、再补自己的后处理。
- DAZ 身材预设：`asset_info.type` 为 `preset_shape`，`scene.animations` 里是 `name://@selection#<形变>:?value/value` 的值（与姿势预设同一种写法），只存 Modifier/Shape 的值，不存缩放和关节中心；载入要选中人物。没找到公开写 `preset_shape` 的代码。
- 对 Ferry：交换格式规定静止网格只含形变、不含缩放（SPEC “Sliders”），缩放和中心移动由辅助骨骼给，所以“应用”等于“在 DAZ 拨到这组值再整个发送”：按公式写骨骼头尾（不用 `armature_apply`），辅助骨骼一起移，Basis 和所有形态键加上身材形态在新旧值之差下的位移（不用 `shape_key_apply_to_basis`），`base` 改新值，驱动重建；Rigify 先改元骨架再原地重新生成，动画另转；回 DAZ 写 `preset_shape`，含 0。

0.4.0 发布：

- GitHub 不可变发布：发布后标签固定、附件不能改或删，标题、说明和 latest 标记还能改；删掉的发布其标签名不能再用；自动生成附件的证明（`gh release verify`）。新发布默认成为 latest，`gh release create` 只在给了 `--latest` 时才传这一项：先发 v0.3.0 用 `--latest=false`，再发 v0.4.0；`--verify-tag` 在标签不存在时中止。gh 2.106.0 修了 7 个安全问题。
- Blender 扩展：`extension install-file` 对同 id 原地替换（不查版本，可降级），启用状态和偏好设置保留，扩展文件夹里的东西会丢；开着的 Blender 要重启才用新代码。
- Smart App Control 和 SmartScreen：规则没变；12-08 的补丁修了一个 Mark-of-the-Web 绕过（CVE-2026-125459）。SignPath Foundation 要求没有专有组件，依赖 DS6 SDK 大概不符合。
- 同日发两个版本的写法：各版本分节、同一天，较新的一节写明取代旧版、可以直接升级（Stencil、Vowpal Wabbit、Django 的做法）。

结论：做法按 `docs/ai/agents/plan.md` 第 21.2、23、24 项的草稿（待用户确认）。
