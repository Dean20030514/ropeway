# 调研第二部分第二十节：补充调研（2026-12-07 第十二轮，第 15–22 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做七件事（跟进 Ferry 0.2.0、升级 Blender 5.3.1、第三批工具、DAZ 弹窗可见、规划和调研瘦身、代码精简、发布前体检），要求先上 GitHub、X 等平台调研。四个只读代理并行：同类项目、客户端和协议、版本发布和论坛、本仓库代码。只看 2026-12-01 以后的变化。

**版本**

- Blender 5.3.1：GitHub 镜像的 `blender-v5.3-release` 分支 11-24 有 “Release: Start of 5.3.1, RC”，12-07 有 “Release: 5.3.1 release”；builder.blender.org 列出 5.3.1 Stable（服务器时间 12-08）。还没有 `v5.3.1` 标签，也没有公告（blender.org 各站对代理回 403）。86 个提交里和本项目沾边的只有 FBX/PLY 导入的网格校验警告（#166260）、删除带动画节点树的世界会崩（#166948）；标题里没有计时器、截图、后台模式、导出器、撤销。5.2 LTS 仍是 5.2.5。
- Blender 撤销删除的缺陷 #167406：12-03 只在 main（5.4）修好（提交 `4f6fd44`，说明写明不回补），5.3.1、5.2.x 里仍在。更新日志的已知问题照旧。
- DAZ Studio：公开测试版和正式版都还是 6.26.2026.30901。更新记录里另有两个“私有构建通道”的版本 6.26.2026.32300、33617，没有公开：前者修 Windows 命令行非 ASCII 参数乱码、加 `DzViewportMgr.getViewObjectName()`；后者给 SDK 的 `dpc.exe`、`dzdsonio.dll` 签名，修脚本调用 QVariant 参数读错、`DzScript.saveFile()` 写失败却报成功，加 `Image.pixelData()`。公开后要重编插件并重跑验收。SDK 页面没有新的公开版本。

**客户端和协议**

- Codex 0.173.0（12-02）默认打开 `mcp_connection_sharing`：stdio 服务器协商到 2026-07-28 时，Codex 让多个对话（主代理和子代理、恢复的对话）共用一个服务器进程。源码 `codex-rs/codex-mcp/src/connection_pool.rs` 开头写明“协议要求请求范围的上下文和显式的应用状态句柄”（本轮核对过）。
  服务器声明 `capabilities.extensions["codex/connection-lease"]` 后，Codex 对每个对话发 `codex/connection/open`、`release`（5 秒超时），工具调用的 `_meta` 带 `codex/connectionLease`。关掉：`config.toml` 的 `[features] mcp_connection_sharing = false`。
  - 默认配置下也会共用：`mcp_2026_07_28` 开关仍默认关（`codex-rs/features/src/lib.rs`，UnderDevelopment），但 Codex 自己的共享测试 `core/tests/suite/scenarios_mcp_sharing.rs` 开着共享、关着这个开关，注释是“让共享来选协议”：共享打开时 Codex 先用 `server/discover` 探测，服务器支持 2026-07-28 就用它并共用；连接池 `connection_pool.rs` 的 `finish()` 只在协商到 2026-07-28 时共用。第十九节“本项目会不会被共用是推断”由此定下来：会（Codex 0.173 起）。
  - 对本项目：调用本来就各开线程，确认令牌绑定了参数和实例；`use_instance` 选定的实例存在进程里，共用时会串到别的对话。同类项目 rust-blender-mcp 的 PR #34 刚因为同样的原因（一个全局“当前实例”把共用服务器的代理都切到了新开的 Blender）改成每次调用带实例。
  - Codex 的工具超时：文档说默认 60 秒，代码 `DEFAULT_TOOL_TIMEOUT` 是 300 秒（0.150 到 0.174）。dsh 仍是 60 秒，所以转后台照旧需要。
- Claude Code 2.1.339（12-07）：带 `isError: true` 的结果里的图片以前模型看不到，已修。其余（工具延迟载入、`requiresUserInteraction`、超时）没有变化。
- Grok Build（Cursor CLI 并入）：工具超时默认 6000 秒；除了 `~/.cursor/mcp.json` 也读 `~/.claude.json`，同名时 Claude 的条目优先（仓库文档，09-29）。本项目两处登记的命令相同，不受影响。
- MCP 规范：11-25 以后没有合并规范正文；下一版定在 2027-03-30；tasks 进核心的 SEP-3570 目标 2027-09。

**同类项目**

- DAZ 弹窗（只有 bluemoonfoundry 做了）：daz-script-server 2.19/2.20（12-03、12-06）主线程计时器查 `QApplication::activeModalWidget()`（`DzProgress` 在时跳过进度框），记下类名、标题、正文（`QMessageBox` 的 text 和 informativeText，加可见的 `QLabel`、`QTextEdit`，截断）和可见按钮的文字（去掉 `&`）。有弹窗时其他请求都回 423 并带上这些；另有点按钮（按钮文字必须唯一匹配、点之前再核对一次）和按标题自动点的规则（要人在面板里打开；
  标题或正文含 overwrite、save、delete 等词、或有“不保存”“替换”按钮时一律不自动点；10 秒内 5 次就暂停）。弱点：手动点能点“不保存”，只靠工具标成破坏性；关键词只认英文；系统的文件对话框看不见。
- 按标签找属性：MictlanLabs 的做法最干净：形变按 `DzMorph` 修改器的名字找，不按通道名 `Value`；控制项只收 `/Pose Controls|Actor|Hidden|Morphs|Shapes` 下的；查询的几个词都要出现在标签、名字或分组里；设值要精确匹配，没找到时给 8 个相近的。bluemoonfoundry 第一个命中就算，`Value` 会命中第一个形变，子串兜底会悄悄设错。
- 材质：bluemoonfoundry 不从路径写贴图（“写贴图会弹框”），复制贴图时传已载入的 `DzTexture`；MictlanLabs 先查文件在不在，再 `getImage()`、`setMap()`。Blender 着色节点：djeada 的补丁式编辑最好（约 45 种节点白名单、8 种操作、一次最多 64 步、先在副本上试、共用数据要显式选、链接库数据拒绝、渲染全黑时提醒）。
- Blender 修改器：djeada 只做 4 种的增改删，没有“应用”；rust-blender-mcp 有应用，但不给名字时会应用或删掉全部，多物体不是原子的。没有一家检查形态键：有形态键的网格 `modifier_apply` 会失败，DAZ 来的人物都有形态键。
- 其他：DS6 上全局的 `beginUndo()`/`acceptUndo()` 不记录任何东西，要用 `UndoStack.beginHold()`（本项目一直用的就是它）；djeada #60 不认识的参数被悄悄忽略（本项目的参数定义带 `additionalProperties: false`）；没签名的本机模块被 Windows 智能应用控制拦下（dcc-mcp-blender #387、Blender Lab #65），本项目的 DAZ 插件也没签名。
- 安全：mcp-for-blender #447（11-30，CVSS 7.5）“安全模式”可经 `bpy.ops.image.external_edit` 加偏好里的图像编辑器执行任意程序；#440 约 11 个刷星的仿冒仓库用 `blender-ai-mcp-addon.zip` 传播窃密木马。本项目的原始脚本默认关，没有“安全模式”这一层。

**用户的声音**：DAZ 论坛里官方的 “Daz AI Scene Enhancer”（云端）帖中有人要 DAZ “加一个 MCP”、要用真实场景数据、按文字搜内容库并摆放；12 月有人抱怨点数过期、装了插件渲染结果会变。mcp-for-blender 的问题集中在安装（升级 Blender 后扩展不在新版本的配置里 #431、包里缺文件 #451、消息分隔符不一致 #448）和长调用没有进度、不能取消（#430，维护者拒绝做任务 ID）。

**对第 15–22 项的启示**

- 弹窗：只读地报出标题、正文和按钮就够用户处理；要点按钮就得有确认和关键词保护，而且关键词要认中文（用户的 DAZ 装了汉化）。本项目插件本来就不在有弹窗时认领，不存在弹窗里再跑下一个请求的问题。
- 第三批工具：按标签找属性要报出所有重名、不猜；材质贴图只收存在的文件；修改器的“应用”要查形态键和共用数据，并走预览加令牌。
- Codex 共用进程：按租约分开记选定的实例，或者每次调用带实例。
- Blender 5.3.1：等标签和公告；DAZ 的新构建公开后要重编插件。

**没核实的**：X 上 `site:x.com` 搜 “daz studio mcp”“blender mcp”“daz3d” 都没有结果；Reddit 拒绝自动访问；blender.org 各站回 403；Grok Build 是否真按 6000 秒执行；Codex 0.176 测试版的改动。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `"daz studio" mcp`、`blender mcp`、`"daz ai scene enhancer"`；Reddit 的 r/blender 里搜 `blender mcp`、`mcp-for-blender`，r/Daz3D 里搜 `daz studio mcp`、`daz ai scene enhancer`。
