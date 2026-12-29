# 调研第二部分第十九节：补充调研（2026-12-07 第十一轮，第 11–14 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：四路并行，只读：
- MCP 客户端的文档、更新日志和源码（`gh api`）；
- 同类项目的提交和 issue（GitHub、projects.blender.org 和 BlenderArtists 的 JSON 接口）以及论坛；
- 各组件的版本；
- DAZ Script 和 Blender 5.x 的关键帧接口（SDK 参考、Blender 源码和 API 文档、DazBlenderBridge 源码）。

X 只用网页搜索，DAZ 相关零命中，没打开 x.com；Reddit 拒绝自动访问，关键词见文末。

**MCP 客户端：长调用、tasks、prompts、按需载入**（12-07 读）

- Claude Code 2.1.337（[MCP 文档](https://code.claude.com/docs/en/mcp)）：
  - 时限：单次调用总时限约 28 小时（`MCP_TOOL_TIMEOUT` 或每个服务器的 `timeout`），stdio 空闲 30 分钟（`CLAUDE_CODE_MCP_TOOL_IDLE_TIMEOUT`）。`notifications/progress` 只重置空闲计时，不延长总时限。
  - 调用超过 2 分钟自动转到后台，Claude 接着干别的（`CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS`）。进度显示在折叠的工具行（2.1.153）和后台任务里（2.1.283）。
  - 支持 tasks（只在 2026-07-28 连接上；终端 2.1.304 起，桌面版和 VS Code 2.1.331 起）、prompts（显示成 `/server:prompt`）和 resources。工具默认延迟载入。
- Codex 0.174.0：
  - 默认 60 秒，每个服务器用 `tool_timeout_sec` 设。进度通知只记日志，不延长时限，也不显示（[#28003](https://github.com/openai/codex/issues/28003) 未关）。
  - 不支持 tasks（0.180.0 起支持，见第三十节），也不支持 prompts（[#5059](https://github.com/openai/codex/issues/5059) 未关）；支持 resources。
  - 工具搜索常开，MCP 工具一律延迟载入（`codex-rs/features/src/lib.rs` @474d0572d）。`tools/list_changed` 在开发中，默认关。
- Cursor：
  - 时限：IDE 约 60 分钟，2026-07 起进度通知会重置空闲计时。CLI/ACP 固定 60 秒，不能改，进度也不重置（[论坛](https://forum.cursor.com/t/acp-mcp-client-should-reset-json-rpc-tool-call-timeout-on-notifications-progress-or-honour-resettimeoutonprogress/160548)，官方 10-02 回复）。
  - 不支持 tasks；prompts、resources 列为支持，界面里怎么显示没核实。
  - 没找到官方的 40 个工具上限，官方说是各模型提供商的上限；CLI 09-09 起按需载入工具定义。`tools/list_changed` 自 3.12.17 起失效。
- dsh v0.2.3-alpha.4（[deepseek-harness](https://github.com/deepseek-ai/deepseek-harness) `docs/subsystems/mcp.md`）：
  - 默认 60 秒，用 `toolCallTimeoutMs` 设；源码里没有处理进度的代码（推断）。
  - 不支持 tasks、prompts；resources 经共用工具读。
  - 每个服务器可设 `toolLoading: on-demand`（默认 `eager`）：提示里只列每个工具的名字和说明第一行（≤160 字符），模型调 `mcp__<server>__load_tools` 再载入。处理 `tools/list_changed`。
- 协议：
  - 2026-07-28 把 tasks 移出核心，成了扩展 `io.modelcontextprotocol/tasks`（SEP-2663）。服务器在 `server/discover` 里声明；客户端在请求的 `_meta` 里列出这项能力时，结果才能是 `resultType: "task"`，之后由客户端轮询 `tasks/get`。Claude Code 只用 `tasks/get`，结果必须在它的响应里。
  - 草案 SEP-3570（11-20）想在 2027-09 的版本把 tasks 放回核心。下一个协议版本定在 2027-03-30，SDK `mcp` 仍是 2.3.0。
  - [#3624](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3624)（12-05）：结果里有客户端不认识的内容块类型时，21 个受测客户端都丢掉整个结果。只用 text、image、resource。
  - [#3394](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394)：响应丢失后客户端重试会改东西的调用，同一件事做两遍。

**同类项目（近 4 周）**

- Blender：
  - ahujasid/mcp-for-blender 2.3.0–2.5.0（11-15 到 12-04）：
    - `look` 默认改成快速真渲染（少量采样加降噪），而不是截视口。有三种模式：`angles`（一张图里最多 6 个自动构图的角度）、`frames`（动画条，11-26 起支持 5.x 的分槽动作）、`camera`。
    - `viewport_pick` 让用户在视口图里点选物体，避免名字歧义。
    - 动画仍靠执行代码。[#430](https://github.com/ahujasid/blender-mcp/issues/430)（11-16）抱怨长的执行代码没有进度和取消，维护者说异步任务和取消工具“不在计划内”。
  - Blender Lab 官方 MCP：09-29 之后没有提交，新 issue 多是安装和连接失败。
  - blender-mcp-pro（付费，v1.3.7，12-07）：
    - 129 个工具，先载入 18 个核心工具，其余要用 `enable_tools` 打开；“lean”模式把执行 Python 整个藏掉。
    - 附 12 份 SKILL.md 配方（关键帧、几何节点散布等）。
  - djeada/blender-mcp-server：
    - 关键帧的加、列、删（只限变换），还有 `render_animation`，以及带状态查询和取消的异步任务。
- DAZ：
  - bluemoonfoundry daz-mcp-server 0.11.0（12-06）：
    - 表情和视线：`set_emotion`（经自带的表情控制器）、`direct_gaze`、`look_at_character`、`reach_toward`。
    - 预览和渲染：`daz_preview`（OpenGL 快速渲染）、`render_animation`。
    - 其他：`daz_undo`、弹窗处理、`search_morphs`。
    - 异步渲染工具已弃用。
  - MictlanLabs Daz3D-MCP 1.0.x（11 月）：表情、视线、关键帧、BVH/FBX 动作导入。
  - 本机运行的付费摆姿势工具：PoseSnap（照片或文字生成 G8/G9 姿势，v1.1.1，11-21）、SP Forge Pose（按描述搜用户自己的姿势库，离线，11-19）、Photo2Expression。
- 恶意仓库仍在冒出来：都是只有一个仓库的新账号，几百颗星，没有代码语言，issue 抄自上游。

**用户的需求和抱怨**

- 各项目的 issue 仍以安装和连接问题为主。
- 长调用：OpenAI Agents SDK 默认 5 秒超时，[一篇文章](https://dev.to/_903a3934b362f0afe2a8/blender-rendering-from-an-openai-agents-sdk-or-langchain-agent-and-the-5-second-mcp-timeout-that-420g)（11-12）的解法是先开始再轮询。
- 原始脚本的黑名单一再被绕过（ahujasid #421、#445、#447）；各项目的应对是藏起执行代码的工具、加审计日志。
- 社区最想要的（按证据条数）：
  - DAZ 的姿势、表情、视线，以及按描述搜姿势和表情预设（7 条）；
  - 两边的关键帧（6 条，多来自开发者）；
  - 多角度、动画条和快速预览（5 条）；
  - 按描述搜内容库（4 条）。
  - 其次是撤销工具，以及长渲染的“开始再查”。

**版本**（12-07）

| 组件 | 本机 | 最新稳定版 |
|---|---|---|
| Blender 5.3 | 5.3.0 | 5.3.1：builder.blender.org 有，发布分支已改版本号，公告和标签还没有 |
| Blender 5.2 LTS | 5.2.5 | 5.2.5；5.2.6 计划 12-15 |
| Blender 5.4 | — | alpha，beta 2027-02-03，发布 2027-05-11 |
| DAZ Studio 6 | 6.26.2026.30901 | 同（正式版 11-10、测试版 11-05），SDK 没更新 |
| Python | 3.15.2 | 3.15.2；3.15.3 预计 12-08。Blender 5.3、5.4 都带 3.13.13 |
| MCP 协议、`mcp` SDK | 2026-07-28、2.3.0 | 同 |
| Claude Code、Codex CLI | 2.1.287、— | 2.1.337（latest，12-04）、0.174.0（12-04） |

- [blender #167406](https://projects.blender.org/blender/blender/issues/167406) 12-03 关闭，修复只进 5.4（提交 `4f6fd4486e41`，说明里写不回补：少见、改动有风险），5.2.x 和 5.3.1 仍有。绕过办法是开 Legacy Undo。

**关键帧接口**（Blender 源码 `blender-v5.2-release`、`-v5.3-release`；DS 6.26 SDK 参考；DazBlenderBridge 源码）

- Blender 5.2、5.3（这部分两版只有内部重构的差别）：
  - 插入：`keyframe_insert(data_path, *, index=-1, frame=None, group="", options=set(), keytype='KEYFRAME')`，`data_path` 之后都是仅限关键字的参数。
    - 从 Python 调用总带 `INSERTKEY_NO_USERPREF`：新键一律是 BEZIER、AUTO_CLAMPED，不看用户偏好；5.2 默认打开的 “Only Insert Available” 偏好也不影响它。
    - 什么都没打上时返回 False，但可能已经新建并挂上一个空的动作。
    - 不需要 3D 视图。
  - 删除：`keyframe_delete` 在没有动画数据、没有动作或路径错时抛 RuntimeError；删掉最后一个键会删掉整条曲线。
  - 5.0 删掉了 `Action.fcurves`、`groups`、`id_root`。曲线经 `bpy_extras.anim_utils.action_get_channelbag_for_slot` / `action_ensure_channelbag_for_slot` 取，`channelbag.fcurves.find/new/ensure/remove`。只打键、不改属性值时用 `fc.keyframe_points.insert(frame, value, options={'REPLACE','NEEDED','FAST'})`。
  - 帧范围：`frame_start` 和 `frame_end` 互相推（start 超过 end 时 end 跟着动，反之亦然），要先设放宽的那个。`frame_current` 的 setter 不重新求值，`frame_set()` 才会。帧率 = `render.fps / render.fps_base`。
  - 形态键在 `Key` 数据块上打键（`key_blocks["n"].value`）；骨骼的旋转要按它的 `rotation_mode` 选路径：在四元数骨骼上打 `rotation_euler` 不起作用。新打的键会让下一次更新按曲线重新求值，只设了值、还没打键的通道会被改回去，所以先设完所有通道再打键。
  - 要做到失败不留东西，事先记下动画数据、动作和槽在不在，失败时删掉 `keyframe_insert` 新建的。`ed.undo_push` 要窗口：计时器里要 `temp_override(window=…)`，`-b` 里用不了。
- DAZ Script（DS 6.26 SDK 参考）：
  - `DzFloatProperty`：
    - `setValue(DzTime, 值[, 插值[, p0, p1, p2]])` 在指定时间打键；`setValue(值)` 不带时间。不能动画的属性设的是默认值。
    - `setRawValue` 有相同的重载，另有 `getValue([时间])`、`getRawValue([时间])`、`getKeyValue(i)`、`setKeyValue(i, 值)`。
  - `DzProperty`：
    - 读键：`getNumKeys([范围])`、`getKeyTime(i)`、`hasKeys()`、`findKeyIndex(时间)`、`getKeyRange()`。
    - 删键：`deleteKeys(DzTimeRange)` 含两端、返回删了几个；`deleteKeys(数, 数)` 收的是键的序号，不是时间；`deleteAllKeys()`。
    - 插值：`get/setKeyInterpolationType(i, …)`，取值 `InterpLinear`、`InterpConstant`、`InterpTCB`、`InterpHermite`。
    - 锁定：`canAnimate()`、`isLocked()`、`lock()`，锁着的属性拒绝改键。
  - `DzScene`：
    - 时间：`get/setTime`、`get/setFrame`、`get/setTimeStep`（每帧多少 tick）、`get/setAnimRange`、`get/setPlayRange`。
    - 插值和撤销：`get/setDefaultKeyInterpolationType`；`beginTimeEdit()/finishTimeEdit()` 按文档把时间和范围的改动并成一个撤销项（没实测）。
  - `DzTime` 每秒 4800 tick，需要 `DzTime` 的地方都可以直接给数字；`DzTimeRange(start, end)`。
- DazBlenderBridge 已经踩过的坑：
  - DAZ 播放范围：撤销和取消时也会被截到动画范围里，所以先把动画范围放宽成新旧的并集，再设播放范围，最后设新的动画范围（`dbb_import.js` `setTimeline`，`57d57e2`）。
  - DAZ 读值：先 `Scene.setTime(t)` 再读；有 ERC 公式的属性上 `getValue(t)` 不对，`getRawValue(t)` 才对。打键前后解锁、再锁回去。G9 的姿势控制是形变控制的别名。
  - Blender 打键：先 `keyframe_insert` 建出动作、槽和曲线，再改点（`capture.py`）。
- 本项目现有行为：DAZ `set_properties` 用不带时间的 `p.setValue(value)`（`dbmcp_tools.dsa`），场景有动画或当前时间不是 0 时，会在当前帧打键，和在 DAZ 界面里拖滑块一样。工具说明里没写。

**对第 11–14 项的启示**

- 长渲染：四个客户端都能用的只有“先开始、再取结果”：超过一个安全时长就先返回“在跑”，之后另用工具取结果。Claude Code 和 Cursor IDE 认进度通知，顺带发。tasks 只有 Claude Code 支持，这次不做。渲染不覆盖已有文件，所以客户端重试只会多出一张图，不会覆盖。
- 分档：四个客户端都已经能按需载入工具（dsh 要在登记里写 `toolLoading: on-demand`），分档省下的上下文比预想的少。用启动参数分档，模型就看不到没开的工具；运行中切换只有 Claude Code 和 dsh 认。更稳的做法是让每个工具说明的第一句能单独成立（dsh 只列第一行，最多 160 字符），总长继续由预算把关。
- 常用流程：prompts 只有 Claude Code 和 Cursor 支持，而且要用户自己用斜杠命令调用；把流程合并成一个工具，四个客户端都能用。
- 关键帧：两边各一个工具，按内部名或 RNA 路径打键、删键、设时间轴，每次调用一步撤销，失败时什么都不留；DAZ 端照 Bridge 的顺序设范围。

**没核实的**：Cursor 里进度和 prompts 的显示方式，以及它的空闲超时具体多长；Blender 5.3.1 的公告和发布说明；`beginTimeEdit()` 的撤销效果；计时器里不加窗口覆盖时 `keyframe_insert` 能否正常工作。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `"daz studio" mcp`、`blender mcp keyframes`、`blender mcp render timeout`；Reddit 的 r/blender 里搜 `mcp keyframes`、`mcp look angles`，r/Daz3D 里搜 `PoseSnap`、`SP Forge Pose`、`text to pose MCP`。
