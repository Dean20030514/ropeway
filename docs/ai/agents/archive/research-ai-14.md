# 调研第二部分第十四节：补充调研（2026-12-06 第六轮，第 4b 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：三路并行，只读：12-05 以来各方的更新（`gh api`、projects.blender.org 的 API、HN Algolia、npm）、Blender 端实现（本机 5.2、5.3 自带的插件源码，GitHub 镜像上 `blender-v5.2-release`、`blender-v5.3-release` 分支的源码，同类项目钉在具体提交上读）、Blender 社区需求和事故（GitHub issue、Blender 论坛、BlenderArtists、HN）。X 和 Reddit 只用网页搜索（`site:x.com blender mcp`、`"blender lab" mcp`、`blender mcp undo`、`site:reddit.com ...`），都没有收录到内容，没打开 x.com。标 [摘要] 的只看了搜索摘要。

**版本**

- Blender 5.2.5 LTS 2026-11-24 发布（5.2.4 是 11-10），5.3 只有 5.3.0；main 已是 5.4 alpha。本机 5.2 因此从 5.2.3 升到 5.2.5（用户选择“安装最新稳定版”）。
- [#167012](https://projects.blender.org/blender/blender/issues/167012) 11-27 由 3fa9c60 修好，只进了 main，5.2.5 和 5.3.0 仍有这个崩溃，本项目绕开它的写法要留着。
- DS6 公开测试版仍是 6.26.2026.30901；Python 最新 3.15.2，Node 最新 LTS 26.14.0。

**用户要什么（Blender）**

- Blender 主开发者 Brecht（[forum.blender.org/t/44260](https://forum.blender.org/t/44260) 第 12 楼，2026-02-08）：MCP 该做解释错误、分析场景、繁琐活，例子有“给所有数据块起描述性的名字，批准后再改”和一张检查单：网格是否流形、每个物体有没有材质、命名、有没有绝对路径。`rename_items` 的预览和 `check_scene` 的几项检查照此定。
- Anthropic 的 Blender 连接器教程：按内容给物体、集合、材质改名，列出用某材质的所有物体。ahujasid [#347](https://github.com/ahujasid/blender-mcp/issues/347) 实测的 72 个 Claude Code 会话里，日常任务是描述场景、摆桌椅、改颜色、截图核对。
- 需求排序（后几位证据薄）：改名和清理（先分析）> 材质 > 建物体、灯光、相机 > 改物体 > 渲染静帧（超时风险最高）> 世界和 HDRI > 导出。
- 效果差的仍是绑定、角色动画、按参考图做材质（BlenderArtists、HN 12-02）。

**事故和教训**

- 原始 Python 清空整个场景：模型在“Clear scene”注释下跑了 `read_homefile(use_empty=True)`（Blender Lab [#33](https://projects.blender.org/lab/blender_mcp/issues/33)）。本项目的 `run_blender_python` 默认关，客户端每次都问。
- 没有撤销步：Python 改动不压撤销步，一次撤销撤掉了整个人形；`type="SPHERE"` 被静默忽略做成了立方体（djeada [#60](https://github.com/djeada/blender-mcp-server/issues/60)）。本项目每个改场景的工具压一步撤销，未知参数和枚举值都拒绝。
- 渲染：Lab 的缩略图用 `INVOKE_DEFAULT`，临时设置在渲染读到之前就被还原，结果全尺寸渲了 305 秒，客户端 3 分钟后放弃（Lab [#70](https://projects.blender.org/lab/blender_mcp/issues/70)）；回执晚了客户端重发，渲了两遍（blenderwright #44、#142）；截图失败把分辨率和输出路径留成了改过的（blenderwright #76，改成 `finally` 里还原）。本项目用阻塞的 EXEC 渲染、限时，在 `finally` 里还原。
- 材质：反复更新材质留下重复的输出和 BSDF 节点，渲出来是灰的（ahujasid [#190](https://github.com/ahujasid/mcp-for-blender/issues/190)）；新材质加进了第二个槽，立方体还是灰的（blenderwright #81）。本项目复用活动输出上的 Principled BSDF，只有一个槽时替换。
- 供应链：11 个假冒的“blender mcp”仓库在发信息窃取木马（ahujasid #440，11-24）；`okimesem1983/blender-ai-mcp-addon`（12-04 重建、新账号、1,229 星、看不出代码语言）是同一种模式，不要下载。本项目不下载任何东西。
- 输出太大：一次导出 580 个物体的全部属性 12.2 万字符、花 0.87 美元（#347）。本项目的列表都有上限并报总数。

**实现要点（Blender 5.2、5.3 源码和文档）**

- 撤销：Python 调用的算子不压撤销步；`ed.undo_push` 的 poll 要求有屏幕，`-b` 下什么都不做，还会把文件标成已改。用户在编辑或雕刻模式时，`primitive_*_add` 会把几何体加进正在编辑的网格，所以改场景的工具只在物体模式下运行，建网格用 bmesh 和数据 API。
- 默认值：`lights.new` 所有类型功率都是 10（日光 10 W/m²，添加菜单给日光 1.0）；相机焦距 50、传感器 36；`materials.new()` 自带 Principled BSDF 和输出节点，`use_nodes` 已是空操作。
- Principled BSDF 的输入按名字找，不按序号：5.2 在第 5 位插了 “Thin Wall”，5.3 加了色散两项；自发光强度默认 0，只给颜色看不出效果。
- 渲染：静帧渲染不问就覆盖（`use_overwrite` 只管动画）；上下文里有 3D 视图时 EXEC 渲染会用视图自己的本地相机；5.0 起先设 `media_type` 再设 `file_format`；Cycles 的 `time_limit` 不含同步时间；合成器的 File Output 节点会自己往别处写文件（djeada 渲染时关掉合成）。
- 导出（下一批用）：只导出选中的参数名各不相同（glTF、FBX 是 `use_selection`，OBJ、STL、PLY 是 `export_selected_objects`，USD 是 `selected_objects_only`）；都不查目标是否已存在，OBJ 还写 `.mtl`，glTF 分文件时写 `.bin` 和贴图，USD 默认写 `textures/` 文件夹；C++ 导出器要窗口上下文。
- HDRI（下一批用）：自带 8 张在 `bpy.utils.system_resource('DATAFILES', path='studiolights/world')`；blenderwright 设背景时清空了用户的世界节点树，djeada 遇到共用、链接或自定义的世界时拒绝或新建，值得照做。

**本轮实测**（Blender 5.2.5、5.3.0，临时配置）

- 渲染时 Blender 放开 Python 的锁：后台 5.3.0 渲 5.3 秒的 Cycles，另一个线程最长 0.26 秒就能跑一次。所以加了心跳线程（用户选择“加心跳线程”），实机验收里渲染期间 presence 每 5 秒左右刷新一次并标成忙（SPEC.md B2）。
- `render.engine` 的枚举是运行时填的，静态列表里只有 `BLENDER_EEVEE`，按它预先校验会把 `CYCLES` 误拒；改为交给 Blender 校验，它的报错会列出可选值。
- 格式改成 JPEG 时 Blender 自己把颜色模式从 RGBA 改成 RGB，只记“我改过的设置”会漏还原，改为先把格式相关的几项都记下。
- 出厂启动文件（General）里有一个没人用的材质 “Dots Stroke”，`check_scene` 如实报出。

**MCP 客户端的新变化**（多与第 6 项安装登记有关）

- Claude Code 2.1.332–2.1.337：`requiresUserInteraction` 不变；图片结果另存成文件，仍计入 `MAX_MCP_OUTPUT_TOKENS`（默认 2.5 万）；`_meta["anthropic/maxResultSizeChars"]` 可放宽到 50 万字符；`.mcp.json` 可按服务器设 `timeout`；超过 2 分钟的调用自动转后台；2026-07-28 连接支持 MCP Tasks 扩展（2.1.304 起）。
- Codex 0.174.0：elicitation 在 `requestedSchema` 顶层不带 `title`、`description` 时可用（上一轮记的“自动拒绝”是解析失败）；代码里的默认时限是启动 30 秒、调用 300 秒，文档仍写 10 秒和 60 秒，登记时显式写出；默认协议仍是 2025-06-18，新协议要 `CODEX_MCP_PROTOCOL_VERSION=2026-07-28`。
- Cursor：`args` 为空时把 `command` 按空格拆开，路径有空格要写成 `cmd /c`；Windows 上 `${userHome}` 展开有误，用 `${env:USERPROFILE}`。Claude Code 在 Windows 上不认带 `~` 的 8.3 短路径。
- dsh：服务器写在 Cordis 的 YAML 里，启动真服务器前先起一个探测进程，调用默认 60 秒。

**对第 4b 项的决定**（用户 2026-12-06 在对话里选择）：四组工具全做，共 7 个（`create_object`、`set_properties`、`rename_items`、`set_material`、`frame_camera`、`render_image`、`check_scene`）；HDRI（`set_world`）和导出（`export_file`）留到下一批；第一批不做破坏性工具；装最新稳定版 Blender；加心跳线程。见规划第 4b 项。

**没核实的**：Codex 实际生效的时限（只读了代码）；Cursor 3.30 的“无状态握手”是否指 stdio 上的 2026-07-28；`wrong-nebula/forma` 等新仓库是否正当；在编辑模式里用数据 API 的改动能否被撤销（本项目直接拒绝，没测）；INVOKE 方式渲染后延迟回执（没试）；X、Reddit、BlenderArtists 上的新内容。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `"blender mcp" deleted`、`"blender connector" claude broke`、`"blender lab" mcp render`、`blender mcp "rendered twice"`、`blender mcp undo`、`claude blender rename objects`；Reddit 的 r/blender、r/blenderhelp、r/ClaudeAI 里搜 `blender mcp worth it`、`blender connector deleted`、`MCP batch rename`、`claude blender materials`、`blender mcp timeout render`。
