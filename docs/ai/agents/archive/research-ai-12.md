# 调研第二部分第十二节：补充调研（2026-12-05 第五轮，第 4 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：四路并行：DAZ 端实现（GitHub 源码，`gh api` 读文件；API 名对照本机 DS6 SDK 的 DAZScript 参考）、Blender 端实现（GitHub 源码和 Blender 5.x 发布说明）、社区需求（DAZ 论坛、BlenderArtists、HN、RenderHub；Reddit 只看搜索摘要）、MCP 客户端支持（Claude Code 文档和 CHANGELOG、`openai/codex` 源码和 issue、Cursor 论坛）。X 只用网页搜索（`site:x.com daz studio mcp`、`blender mcp deleted/undo`），没有收录到帖子，没打开 x.com。

**用户要什么（新证据）**

- DAZ：摆姿势（文字转姿势、两人互动姿势）在每个帖子里都出现；其次是从内容库找到、载入并适配角色和服装（RenderHub 上 2026-08 发布的付费 [SceneAgent MCP Pro](https://www.renderhub.com/auravix-studio/sceneagent-mcp-pro-ai-scene-assistant-for-daz-studio-6) 把它列为第一项能力），然后是相机构图、灯光和 HDRI、渲染（含每个相机各出一张）；形变、角色渐变和表情只被提到一两次；没找到要 AI 做场景清理或 DAZ→Blender 传送的。
- DAZ 官方在 DS6 里出了 [AI Scene Enhancer](https://www.daz3d.com/ai-scene-enhancer)（Render > AI Scene Enhancer），把视口或渲染图经 OpenAI 或 xAI 变成图片或视频，页面强调角色、姿势、相机、灯光仍由用户控制。出图这一侧官方已经覆盖，本项目做的是操作场景。
- Blender：场景布置、打灯、出不同状态的渲染图、修材质、批量改名、检查和批改现有文件效果好（[HN 50751369](https://news.ycombinator.com/item?id=50751369)）；UV、绑定、角色动画效果差；有代理报告“适配和刷权重成功”而截图显示是坏的（[HN 50751468](https://news.ycombinator.com/item?id=50751468)），要看截图而不是只信 API 回执。BlenderArtists 上的意见：简单操作用自然语言比快捷键慢得多，价值在繁琐、冷门的操作；撤销“不可商量”。
- 事故：bluemoonfoundry 的“另存副本”同时把未保存的改动写回了原场景文件，用户在 dForce 模拟前做的备份反而覆盖了源文件（[daz-script-server #78](https://github.com/bluemoonfoundry/daz-script-server/issues/78)，2026-11-29）。用户要的保护：在副本上工作、增量保存、批准前能看到破坏性操作的内容、一次操作一步撤销、用截图核对、只读模式。

**同类 DAZ 工具的做法**（[MictlanLabs/Daz3D-MCP](https://github.com/MictlanLabs/Daz3D-MCP) `6991a18`，Apache-2.0；[bluemoonfoundry daz-script-server](https://github.com/bluemoonfoundry/daz-script-server) `b46d41b`；Daz 自带的示例脚本）

- 载入：只选中目标，临时把 `DzAppSettings` 的 `DSONCharacterShowLoadDlg` 设为 false（不弹角色载入选项），`App.getContentMgr().openFile(绝对路径, true)` 合并载入，之后 `processEvents()` 几次让排队的自动适配对话框在本次调用里出现，再按元素 ID 比较节点列表报告新增节点。替换场景用 `Scene.clear()`，不用会问“是否保存”的 `OpenNew`。`openFile`、`findFile`、`getAbsolutePath`、`DzScene.loadScene` 在 SDK 里都有。
- 形变和表情：遍历物体的修改器（`DzMorph`）按 `getName()` 找，`getValueControl()` 改值；很多表情和姿势控制不是修改器，而是角色节点上的浮点属性（Pose Controls 下）。MictlanLabs 按标签或名字匹配，在本机（标签是中文）会失效。被 ERC 联动驱动的属性要读写 `getRawValue()`/`setRawValue()`，`getValue()` 已含联动的贡献，写回会叠加两次（dazpy `_pose.py`）。
- 骨骼：`bone.getXRotControl()` 等 `setValue(度数)`，写后读回以报告限位；`setIsClamped(false)` 由调用者显式要求。（2026-12-06 实测：超出限位的值 DAZ 照存为原始值，`getValue()` 只是显示成限位值，G9 `l_forearm` 的 `YRotate` 设 -200 后 `getRawValue()` 仍是 -200；所以本项目自己先夹到限位再写。）
- 相机：Daz 示例 “Frame Camera” 用 `DzBox3.include(node.getWSBoundingBox())` 再 `camera.frame(box, 宽高比)`，包在 `beginEdit()`/`finishEdit()` 和撤销里；视图相机（Perspective View）的改动不进撤销。另有 `aimAt(DzVec3)`。
- 灯光：`new DzSpotLight()` 等加 `Scene.addNode`；聚光灯和点光源要开 “Photometric Mode”，否则 Iray 不认流明。环境穹顶在 `App.getRenderMgr().getRenderElementObjects()` 的 “Environment Options” 上，属性内部名要实测；`DzEnvironmentNode` 不在 DS6 的 DAZScript 类表里。
- 渲染：`getRenderOptions()` 设 `renderImgToId = DzRenderOptions.DirectToFile`、`renderImgFilename`、`isCurrentFrameRender` 再 `applyChanges()`（不设时静默退回弹出文件名对话框，[mcp-server #12](https://github.com/bluemoonfoundry/daz-mcp-server/pull/12)），`doRender(opts)` 同步返回，之后查文件是否存在；先删同名文件，否则弹“是否覆盖”。
  DS6 用视口相机渲染、不理 `opts.camera`（[mcp-server #16](https://github.com/bluemoonfoundry/daz-mcp-server/issues/16)），要先切视口相机再还原；渲染失败弹出的模态框会卡住 DAZ（[script-server #34](https://github.com/bluemoonfoundry/daz-script-server/issues/34)）。
  （2026-12-06 实测：`new DzRenderOptions()` 再 `copyFrom(当前设置)` 的副本不调 `applyChanges()` 也直接写文件，用户的渲染设置不变；场景第一次用 Iray 渲染时 DAZ 自己加 `Tonemapper Options`、`Environment Options` 两个节点。）
- 撤销：bluemoonfoundry 报告 DS6 上全局 `beginUndo()`/`acceptUndo()` 什么也没记下，改用 `UndoStack.beginHold()`/`accept()`/`cancel()`（[script-server #85](https://github.com/bluemoonfoundry/daz-script-server/issues/85)，2026-12-02）。本项目第 2 项的 `run_daz_script` 已用 `UndoStack.beginHold` 在 6.26 实测一步撤销成功。渲染和保存不进撤销；合并载入能否撤销没人测过（2026-12-06 第 4a 项实测：能，载入角色、适配服装、套表情都是一步撤销）。
- 内容库搜索：`DzAssetMgr.searchForAssets`（查 CMS 数据库）、`searchFiles`（按文件名搜内容目录）的结果异步到达，要循环等 `getState()`；CMS 是只在 DAZ 或 DIM 运行时才开的 PostgreSQL，Daz 不建议直接查。MictlanLabs 不占 DAZ 主线程：DAZ 只报内容目录，Python 服务器自己遍历，读每个 `.duf` 前 16 KB（可能是 gzip）里的 `asset_info.type`，索引缓存 24 小时。
- 弹窗：每次载入 G9 都会出的 “duplicate formula found” 提示连“抑制场景载入错误”都挡不住（2026-12-06 本机实测：开着提示框载入 G9 基础角色、G9 Base Shirt、G9 表情和角色预设，这个提示没出现，也没卡住；全新实例在启动脚本结束后会弹 DAZ 自己的“欢迎”登录向导）；缺文件对话框要逐个点跳过；论坛说脚本挡不住错误框，只有启动参数 `-noPrompt` 能。G8 的姿势套不到 G9 上（骨架变了），工具应先看预设针对哪一代角色。

**同类 Blender 工具的做法**（4b 用；[blenderwright](https://github.com/HoldMyBeer-gg/blenderwright) MIT，[djeada/blender-mcp-server](https://github.com/djeada/blender-mcp-server) MIT，[PatrykIti/blender-ai-mcp](https://github.com/PatrykIti/blender-ai-mcp) Apache-2.0）

- 工具数：blenderwright 一个动作一个工具，约 4.8 万 token；djeada 全量约 1.07 万 token，`--profile compact` 15 个工具加 4 个发现工具；PatrykIti 用带 `action=` 的“大工具”。blenderwright 的 issue：静默无效的调用仍报成功（#31），枚举白名单不写进说明、模型只能猜（#30）。
- 值得学：批量步骤先整体校验再执行（djeada `scene_execute_batch`）；先在副本上改、全成功再落到真实对象；撤销和重做返回增删改的对象名；建材质和设参数一次完成；一个通用导出工具按导出器的 RNA 属性校验选项。
- Blender 5.x：EEVEE 的引擎名从 5.0 起又是 `BLENDER_EEVEE`；`Material.use_nodes` 已是空操作，`materials.new()` 自带节点树，按 `node.type == 'BSDF_PRINCIPLED'` 找；自带 HDRI 在 `bpy.utils.system_resource("DATAFILES", path="studiolights/world")`；
  `render.render(write_still=True)` 会阻塞，期间计时器不跑、presence 不更新（B2），非阻塞的 `INVOKE_DEFAULT` 要窗口上下文；导出器的“只导出选中”参数名各不相同；脚本调用导出器多半静默覆盖已有文件（未实测），要工具自己查；`bpy.data.orphans_purge()` 能在本次会话里撤销，保存后就永久了；后台模式没有撤销历史。

**MCP 客户端支持（2026-12）**

| 方面 | Claude Code | Codex | Cursor |
|---|---|---|---|
| 按注解决定是否询问 | 否（`readOnlyHint` 只影响并行和重试）；工具 `_meta["anthropic/requiresUserInteraction"]: true` 时每次都问，`auto`、`bypassPermissions` 模式也问 | 是：`readOnlyHint` 不问，`destructiveHint` 或 `openWorldHint`（默认都是 true）时问（[mcp_tool_call.rs](https://github.com/openai/codex/blob/main/codex-rs/core/src/mcp_tool_call.rs)） | 默认每个 MCP 工具都问，用户可加白名单 |
| elicitation（服务器发起确认） | 支持（2.1.76 起） | 声明了但自动拒绝（[#60158](https://github.com/openai/codex/issues/60158)）；2026-07-28 的 `input_required` 报错（[#40657](https://github.com/openai/codex/issues/40657)） | 1.5 起支持，Windows 3.10.20 上卡住或自动拒绝，CLI 全部拒绝 |
| 运行中换工具列表 | 支持 | 不理会 | 3.12.17 起坏了 |
| 一次调用的时限 | 墙钟约 28 小时，stdio 空闲 30 分钟 | 60 秒（`tool_timeout_sec`） | IDE 约 60 分钟，CLI 60 秒 |
| 工具说明按需载入 | 默认（2.1.7 起），说明前 4,096 字符先给 | 开了 `tool_search` 时 | 把说明同步成文件 |

结论：确认破坏性操作不能靠 elicitation；注解要标准确（可撤销的改动标 `readOnlyHint: false, destructiveHint: false`，Codex 不问），真有破坏性工具时 Claude Code 另加 `requiresUserInteraction`，服务器自己再加“先预览、凭一次性令牌执行”；长操作要么限在 60 秒内，要么拆成开始和取结果两步；档位只能在启动时选。

**对第 4 项的决定**（用户 2026-12-05 在对话里选择）：拆成 4a（DAZ）和 4b（Blender），本轮做 4a 的 6 个工具（`search_content`、`load_content`、`set_properties`、`create_node`、`frame_camera`、`render_image`）；第一批不做破坏性工具；暂不分档。见规划第 4 项。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `"Daz Studio" MCP`、`"SceneAgent MCP"`、`"AI Scene Enhancer" Daz`、`blender mcp "deleted"`、`blender mcp undo`、`"blender lab" mcp lighting`；Reddit 的 r/Daz3D 里搜 `AI Scene Enhancer`、`MCP`、`text to pose`、`G8 pose G9`，r/blender、r/blenderhelp 里搜 `MCP deleted`、`MCP worth it`、`blender lab mcp`。
