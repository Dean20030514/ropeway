# 调研第二部分第十节：补充调研（2026-12-05 第三轮，第 2 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：三路并行，GitHub 源码（`gh api` 读文件，不克隆）、论坛和网页、MCP 客户端怎么处理图片和大结果。X、Hacker News 仍只用网页搜索，没有收录到相关帖子；没用登录过的浏览器。

**DAZ Studio 和 SDK 的版本**（[DS6 变更日志](https://docs.daz3d.com/_export/xhtml/public/software/dazstudio/6/change_log)、[公测帖](https://www.daz3d.com/forums/discussion/728111/daz-studio-6-beta-version-6-26-2026-30901-updated-november-05-2026/p87)）

- 公测版仍是 6.26.2026.30901；SDK 仍是 6.26.2026.27900（变更日志里最后一次抬 SDK 版本是 27200，之前编的插件要重编）。
- 只在内部测试渠道的两版：32300（修 macOS 上 `captureImage()` 红蓝颠倒、Windows 上命令行参数含非 ASCII 字符的问题）和 33617（加 `Image.pixelData()` 等脚本 API，修好 `new DzVec3(x,y,z)` 和带 `QVariantMap` 参数的脚本方法）。没有日期，条目归属是按变更日志的分段读的，未逐条核实。公测版发布后要重新验收（第 2 项的实测脚本就是为此保留的）。
- 论坛“Versioning and C++ plugin compatibility”帖（11-09 至 12-01）：Daz 方面说 6.26 起“应该向前兼容”，但不排除再有破坏性改动；旧 SDK 已无法下载（[帖子](https://www.daz3d.com/forums/discussion/774526/versioning-and-c-plugin-compatibility)）。第三方插件实测：6.25 和 6.26 编的 DLL 互不能载入，而且是静默跳过（[dy-alembic 说明](https://www.renderhub.com/dayin/dy-alembic-exporter-for-daz-studio-6)）；`-noPrompt` 下 DAZ 拒绝创建对话框。

**同类 DAZ 插件的做法**（读的提交：[daz-script-server `af80edc`](https://github.com/bluemoonfoundry/daz-script-server/tree/af80edc83191178b6a7794f3db39964f8e0652b3)、[daz-mcp-server `c53d017`](https://github.com/bluemoonfoundry/daz-mcp-server/tree/c53d017f0561c8fde85fcdc568b80d6f558b759e)、
[Daz3D-MCP `6991a18`](https://github.com/MictlanLabs/Daz3D-MCP/tree/6991a18694a90b3fba3fc05e40d3205da44bb1e6)、[dth-character-studio-runner `5123005`](https://github.com/polynaut/dth-character-studio-runner/tree/5123005bad1f7885ca4cf1fd547d8cfe9e5da265)）

- 执行脚本：Daz3D-MCP 用 `execute()` 加顶层 `return` 取 JSON 字符串，不收 `print()`；daz-script-server 在 DS6 上改用 `DzScript::evaluate()`（说 `execute()` 后 `result()` 连 `1+1` 都拿不到），自己定义 `print` 收集输出，用户代码经 `eval` 运行。本项目：结果写进临时文件，`print` 在 `eval` 外层被替换收集，两条路都不依赖 `result()`。
- 忙碌和重入：daz-script-server 每 200 ms 查 `DzProgress`、`DzBackgroundProgress`、模态窗口，场景载入、保存、清空、渲染信号计深度；脚本跑超过 10 秒后新请求直接回 503；12-01 起加心跳（停顿 2 秒以上算忙）。12-05 未合并的分支：DS6 的 QJSEngine 会回收没有 QObject 父对象的脚本对象，下一次访问就崩，所以把它们挂在 `globalThis` 上。本项目每次调用都新建脚本对象，不复用解释器，暂不受影响；presence 心跳放在单独线程（SPEC.md D2）。
- 节点：Daz3D-MCP 先判断灯光再判断相机（`DzLight` 继承 `DzCamera`），默认不列骨骼，200 个封顶并标 `truncated`；daz-mcp-server 可按标签、名字、`elementID`、“父/标签”路径指定节点，标签重名时报错而不是取第一个，并提醒标签不唯一、应按 `elementID` 比较。本项目同样先灯光后相机、重名报错，另外按 `getName()` 优先（DAZ汉化 会把标签翻成中文）。
- 截图：Daz3D-MCP 用 `captureImage()`，空图或 25 个采样点全黑算失败，缩到 `max_size`（默认 1024）存 PNG；daz-script-server 在 Iray 视口两次调用之间隔 3 秒；daz-mcp-server 改用 ScreenShot 渲染器出图。有人报告 DS6 的 Filament 视口 `captureImage()` 会返回空图，没找到在 6.26 上的实测。本项目：空图和全黑都报错，默认 JPEG 质量 85、长边 1024。
- 原始脚本开关：Daz3D-MCP 默认**开**（设置文件和环境变量可关）；daz-mcp-server 只是在默认工具档里不列出，插件本身不拦。两者都没有在 DAZ 里由用户把关。本项目的开关在 DAZ 菜单里、默认关、只管本次会话，在 C++ 里拦（SPEC.md D5）。

**MCP 客户端怎么处理图片和大结果**

- 同时有 `content` 和 `structuredContent` 时三家各取一份：Claude Code 给模型 `structuredContent`，丢掉文字块（[#79944](https://github.com/anthropics/claude-code/issues/79944)，12-04 仍能复现；图片块自 2.1.128 起保留）；
  Codex 只给 `structuredContent`，图片和文字都丢（[mcp_content.rs](https://github.com/openai/codex/blob/main/codex-rs/protocol/src/models/mcp_content.rs)、[#10334](https://github.com/openai/codex/issues/10334)）；
  Cursor 只给 `content`（[论坛 167346](https://forum.cursor.com/t/mcp-tool-results-containing-only-structuredcontent-are-silently-dropped/167346)）。所以本项目的工具结果不带 `structuredContent`，截图是“图片块 + 文字块”。
- 大小：Claude Code 的 MCP 输出默认上限 `MAX_MCP_OUTPUT_TOKENS` 25,000，文字超过 50,000 字符存成文件；单个 stdio 结果约 8 MiB 以上会让服务器被杀（[#105703](https://github.com/anthropics/claude-code/issues/105703)）。Codex 的 base64 图片每轮重发，累计到约 32 MiB 请求会卡死会话（[#41338](https://github.com/openai/codex/issues/41338)）。模型侧长边 1568 像素（新模型 2576）以上会被缩小。本项目截图长边 256–1568、默认 1024，JPEG。
- Codex 桌面版不认 `resource_link`（[#33404](https://github.com/openai/codex/issues/33404)）；Cursor 3.16 起界面不显示 MCP 图片，但模型照样收到。

**同类产品和别的软件的 MCP**

- SceneAgent MCP（AuraVix Studio，RenderHub 上售卖，DS6 版 2026-08-15）：单个插件文件，本机 HTTP 加访问令牌，在面板里按“Start”才开；120 个工具，不能执行代码；每个操作分只读、可撤销、破坏性三类，破坏性的要确认，每次操作一步撤销，AI 用视口截图自查（[商品页](https://www.renderhub.com/auravix-studio/sceneagent-mcp-plugin-edition-for-daz-studio-6)）。
- DAZ Director / DazScriptServer：11-24 发布 Script Server 2.16.0、MCP Server 0.10.0；论坛实测让角色坐上椅子用了约 4 分钟，因为没有确定性的工具，Claude 反复“微调”手臂（[帖子](https://www.daz3d.com/forums/discussion/757966/daz-director-plugin-wip/p2)）。这支持第 4 项做确定性的摆姿势工具，而不是让模型反复跑脚本。
- DazPilot：只有 12-04 那条反馈，开发者没回；它是 DS4 SDK 的插件，对 DS6 用处不大。
- Maya 2027.3 / 3ds Max 的 MCP 技术预览（11-20）：写场景要用户打开，模型提出的脚本逐条批准，每个操作一步撤销，每次启动换一个令牌（[报道](https://digitalproduction.com/2026/11/20/maya-3ds-max-mcp-arnold-viewport/)）。Unreal 5.9 的 MCP（实验性）：编辑器里的 HTTP 服务器无认证，靠 Origin 白名单防 DNS 重绑定；调用在游戏线程上一次一个，长任务要用进度通知或拆开，客户端约 120 秒超时（[文档](https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor)）。

**留给用户自己在 X 和 Reddit 上搜的关键词**（网页搜索没收录到 X 的结果，Reddit 没抓取）

- X：`"Daz Studio" MCP`、`Daz3D Claude`、`"Daz Studio" agent`、`DazPilot`、`"SceneAgent MCP"`、`"DAZ Director" Daz`、`"Daz Studio 6" SDK plugin`。
- Reddit：r/Daz3D 里搜 `MCP`、`Claude`、`"Daz Studio 6" plugin`、`SceneAgent`、`DazPilot`。
