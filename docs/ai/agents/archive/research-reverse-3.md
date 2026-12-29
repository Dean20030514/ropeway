# 调研第五部分第三节：Blender 5.x 这一侧

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

## 三、Blender 5.x 这一侧（官方源码/发布说明为主，本机未启动 Blender）

版本基线：官方标签 `v5.2.6`（2026-12-14 提交）、`v5.3.1`（2026-12-07），两版 `versions.cmake` 声明 Python 3.13.13、NumPy 2.3.4；以运行时实际值为准。

### 3.1 `foreach_get/set` 的静默降级与形态键（对 bridge 直接有用）

- [bpy_rna.cc v5.2.6](https://raw.githubusercontent.com/blender/blender/v5.2.6/source/blender/python/intern/bpy_rna.cc) 的 `foreach_getset`：先尝试 buffer；只有格式字符与 RNA 原始类型完全一致才走 C 层 raw 读写，否则清错、逐项转换。float32=`f`、float64=`d`、int32=`i`、uint32=`I`、int8/uint8=`b/B`、bool=`?`、int64/uint64=`q/Q`。
  给 `float64`、`int64`、Python list 或错长度，**不会保证报错**，只是变慢。需要可写、一维扁平、精确长度；非 C 连续视图未看到检查（待验证 H1）。这与 `platform-facts.md:1267–1281` 的实测一致，本轮只是找到源码依据并将它上升为「必须审计」的规则。
- `ShapeKey.points` 是固定类型集合，`ShapeKey.data` 是动态类型集合走不了最快路径。官方提交 [7d77caab](https://projects.blender.org/blender/blender/commit/7d77caab9b375503a349941d67748a97ef06309f)（PR #116637）报告：兼容 buffer 的 foreach 在 100k 元素下 `.points` 约快 **200×/220×**，Python list 仅约 2.8×/3.8×，不兼容 NumPy dtype 约 1.4×/1.45×；mesh 正常，legacy Curve 不支持。
- 本机核对（只读）：`importer.py:273`、`exporter.py:125` 已有 `getattr(kb, "points", None) or kb.data`；但 **`arkit_bake.py:166` `kb.data.foreach_set("co", ...)`、`importer.py:596–598` `len(kb.data)` 加 `kb.data.foreach_get("co", a)` 仍直接用 `.data`**。换成 `.points` 是低成本小改，需基准确认。
- `Mesh.from_pydata` 在 5.2 已内部 `foreach_set`，但默认 `shade_flat=True` 会调 `shade_flat()` 逐面写锐面；大网格若本来要平滑可传 `shade_flat=False`。`mesh.shade_smooth()` 只删 `sharp_face`，不清 `sharp_edge` 和 `custom_normal`——对已有锐边/自定义法线的网格不会变成全平滑。
- 自定义法线是 corner 域压缩 `short2` 层，写入只能 `normals_split_custom_set`（长度 loops×3）或 `normals_split_custom_set_from_vertices`；零向量表示保留自动法线，函数还会重写 `sharp_edge`，应在最终拓扑后一次调用。`mesh.normals_domain` 取决于锐边/锐面/自定义法线，不总是 CORNER。若将来做 Daz 法线/平滑组保真，这是正确入口。
- 权重仍是 API 空白：没有 `vertex_groups.foreach_set`，官方 FBX 导出器也逐顶点 `v.groups`；bridge 的分组后 `vg.add` 已是合理的纯 Python 做法。`bmesh` 只用于拓扑操作，不是批量搬运工具。

### 3.2 Action / slot / channelbag（对 mcp 的动画工具和 bridge 的 Rigify/动画路径）

- Blender 4.4 引入 slotted actions；**5.0 移除 `Action.fcurves`、`Action.groups`、`Action.id_root`**（[5.0 Python API notes](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.0/python_api.md)、issue #146586）。
  读：`ad.action` + `ad.action_slot` → `anim_utils.action_get_channelbag_for_slot(action, slot)`；建：`action_ensure_channelbag_for_slot` 或 `action.fcurve_ensure_for_datablock()`；组在 `channelbag.groups`；ID 类型在 `slot.target_id_type`。
- **直接赋 `ad.action = act` 不保证生效**：对已绑定过的多槽 Action 自动选槽可能留下 `action_slot = None`，要显式 `ad.action_slot = ad.action_suitable_slots[0]` 或新建槽。NLA strip / Action constraint 会自动选唯一兼容槽。
- 5.2.6 与 5.3.1 的 `rna_action.cc` 仍有 “An Action may not have more than one layer”，一个 Action 只能 0/1 个 layer、0/1 个 keyframe strip；不要设计依赖多层 Action 的代码。多 slot 的真实用途是一个 Action 同装 Rig 对象槽与 Shape Key（`KEY`）槽。
- 本机核对（只读）：`capture.py:34`、`rigify_rig.py:519–524`、`update.py:68`、`arkit_bake.py:46/77` 已用 `action_slot` 与 channelbag，方向正确；要审计的是**重新赋值、复制 Action、NLA 相关路径**是否显式设槽。
- 5.3 新增 `Object.convert_rotation_mode` / `PoseBone.convert_rotation_mode`（及 `anim.rotation_mode_convert`），Rigify 自己的 `pose.convert_rotation` 标为弃用；5.2 没有这个核心 API，需分支。

### 3.3 `msgbus`、定时器、后台模式（负向确认，架构不用改）

- `bpy.msgbus` 只在 RNA 属性经 API/UI 改变时通知，不通知视口拖动对象、动画系统求值引起的变化，也不保证网格几何/UV 创建（社区 5.2 测试 `uv_layers.new()` 无通知）；订阅在加载新文件时全部清除，回调推迟到 operator 完成且每属性每周期最多一次，修改不进 undo。**不能替代外部信箱轮询**，只适合可选的 UI 缓存失效。
- `bpy.app.timers` 只在事件循环触发，`--background --python` 里 `is_registered=True` 但永不执行；`return None` 注销，**`return 0.0` 是下一轮继续跑、不是一次性**；异常或返回非数字会打印并注销。所以 mcp 用 `--command dbmcp` 阻塞循环是对的，不应改成 timer。

### 3.4 扩展、模块名、ABI 与热重载

- 安装后的模块名是 `bl_ext.<repo>.<id>`（如 `bl_ext.user_default.dbb_bridge`），不是目录名；偏好 `bl_idname` 和存取 key 用 `__package__`；用户可写数据放 `bpy.utils.extension_path_user(__package__, path="", create=True)`。
  官方 5.2 手册（[addons.rst](https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.2-release/manual/advanced/extensions/addons.rst)、[python_wheels.rst](https://projects.blender.org/blender/blender-manual/raw/branch/blender-v5.2-release/manual/advanced/extensions/python_wheels.rst)）。
- 二进制依赖按 `wheels` 清单需匹配 Python ABI；官方 5.2/5.3 为 cp313。直接带 `_core.pyd`、`mailbox.pyd` 这类二进制模块时，Windows 上已加载的 DLL 升级替换会 Permission denied（官方 issue #125049）；`addon_utils.enable()` 只在顶层模块 mtime 变时 `importlib.reload`，不卸载 C 扩展、不自动 reload 子模块。发布或自更新后要**完整重启 Blender**，与 mcp AGENTS 已记的「旧模块留在内存里」一致。
- `_bpy`、`_bpy_types` 等是私有实现，5.0 把一批模块列为 private（旧 `scripts/modules/bpy_types.py` 改名 `_bpy_types.py`）；只用 `bpy.types`/`bpy.utils` 公共面。

### 3.5 截图与无头 GPU（对 mcp 的潜在线索）

- 5.2 新增 `Window.screenshot(*, region=None, use_alpha=False)`：返回 `(height,width,4)` RGBA 的只读 memoryview、行从底到顶，可直接写 `imbuf`；**源码明确在 `bpy.app.background` 抛 RuntimeError**，只能交互模式用。可省掉临时 PNG 往返，但要先让窗口重绘一次。
- 5.2 新增 `gpu.init()`：只为 `--background` 初始化 GPU 后端，已初始化或非后台时无操作，失败抛 SystemError；三方 5.2.1 实测之后可用 `gpu.types.GPUOffScreen` + builtin shader 画几何并 `read_color`。但 `GPUOffScreen.draw_view3d(scene, view_layer, view3d, region, ...)` 源码要求真实 `SpaceView3D` 与 `Region` 指针，三方只在带 UI 会话验证过完整场景；
  Blender 自己的测试也承认部分 headless build-bot 无法 `gpu.init()`。**待验证 H5**：`-b` 下从已保存的 `bpy.data.screens` 取 SpaceView3D/Region 能否画出完整视口。成功才考虑给后台分支用；失败不要替换现有前台分支。

### 3.6 其他 Blender 5.x 事实（按价值）

- **5.0 起 `bpy.props` 定义的属性与 Custom Properties 分开存储**，`obj["cycles"]`、`obj.keys()` 读不到内置 RNA 属性；`del` 不等同 `property_unset()`；`get_transform`/`set_transform` 官方推荐。5.2 把 IDProperty 最大嵌套限到 1024 层，`keys()/values()/items()` 是视图（要索引先 `list()`）。Ferry 用 `obj["dbb_*"]` 存自己的元数据、`id_properties_ui` 控制滑条不受影响；mcp 若提供通用属性工具只能把它们当 Custom Properties。
- **5.2 Geometry Nodes 修改器属性**：输入不再走 `modifier["identifier"]` 或 `_use_attribute` 自定义属性，改 `modifier.properties.inputs.identifier.value/.type/.attribute_name`，输出 `.properties.outputs`。Diffeo 的 getModSocket 因此坏过（#41、#120）。
- **命令行 `--disable-depsgraph-on-file-load`**（4.4 就有，官方标为临时选项；原写“5.2 新增”，2026-12-23 按官方发布说明更正）：`-b`/`-c` 载入时跳过构建评估依赖图，需要时自己 `evaluated_depsgraph_get()`；只做清点/保存类 mcp 工具有望更快，但忘了求值会读到未评估数据。`bpy.app.autoexec_fail*` 只读属性可判断刚打开的 blend 是否因禁自动脚本而失败；`bpy.data.file_path_foreach()`（5.0）、`bpy.data.all_ids`（5.2，5.3 明确顺序不可依赖）适合资源盘点。
- **Rigify**：5.2/5.3 仍是 bundled addon（模块 `rigify`，非扩展命名空间）；生成入口 `rigify.generate.generate_rig(context, metarig)` 不是稳定公开 API，会设 metarig `pose_position='REST'`、用全局 `BaseGenerator.instance`、沿流程 `obj.animation_data_clear()` 清目标 rig 动画，成功时设 `metarig.data.rigify_target_rig`。本地 `rigify_rig.py` 正走这条内部调用，必须锁 5.2.6/5.3.1 双版本测试。
- **BVH**：自带 importer 是 Python，`read_bvh(context, file_path, rotate_mode='XYZ', global_scale=1.0)` 返回 `(bvh_nodes, frame_time, frame_count)`，但 `load()` 写 F-Curve 时逐点赋值；若大 BVH 成瓶颈，可用 `read_bvh` 配自己的 channelbag + `foreach_set("co")`/`interpolation` 批量写（未测，内部接口）。本地 `motion.py` 现在走自带 importer，正确性风险最小。
- **FBX**：5.0 起默认 C++（ufbx）导入器，入口 `bpy.ops.wm.fbx_import`，没有可供 Python 调用的解析函数/缓存，不要在 legacy Python 导入器上找优化；官方称一般快 3×–15×。本地 `motion.py` 已用 `wm.fbx_import`。
- 5.1 的动画/形态键求值提速（官方基准 2600 骨约 32→74 fps、100 万顶点形态键约 45→151–159 fps）是 C++ 自带收益，生产文件只 +4%–14%；bridge 的 278–808 fps 已是求值路径，不需再在 Python 侧做插值优化。
- `shade_smooth`、`normals_split_custom_set` 见 3.1；自定义法线、锐边属于「将来若做平滑组保真」才需要。

### 3.7 外部格局（战略情报，未复现）

- Diffeomorphic 博客与 release：5.3.0（2026-11-26）BLENDER 5.3 实测；作者明确「今后不再积极开发新功能，只在未来 Blender 版本破坏代码时更新」。5.2/5.3 期间它的 issue 密集在 JCM/公式级 bug（neg/push/mult/spline_tcb/gate/CTRLMD/pivot）、Rigify 在 5.2+ 坏过（#100）、HD 双 UV 变白（#133）、Mixamo `mixamorig:Hips` 前缀（#131）。这些是现成的「题集」，不是 Ferry 要照抄的结论。
- 官方 DazToBlender 停在 DS4 + Blender 4.2 时代（最后推送 2025-09-04），HD 导出成实体细分网格难以动画；Diffeo 用 Multires。社区抱怨的两边都有材质/皮肤/UDIM 调优成本。Ferry 的差异点仍是开箱即用、材质保真、回写方向（本轮未发现新的 Daz 回写开源方案）。
- Daz 控制层的开源项目在 2026 年底很热闹（daz-script-server 24★、daz-mcp-server 51★、MictlanLabs/Daz3D-MCP 等），都只做 Daz 内部或 Daz→出片，没找到 Daz↔Blender 的双向场景/骨骼/权重/材质传递。
