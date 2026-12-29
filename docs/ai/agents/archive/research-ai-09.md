# 调研第二部分第九节：补充调研（2026-12-05 第二轮，第 1 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法同上，三路并行：MCP 规范原文和各客户端的 issue；DAZ 插件源码（`gh api` 读文件）；Windows 文件通信、Blender、社区。X 仍只用网页搜索，12 月没有 Daz 相关的帖子，Blender MCP 的帖子最新在 11-24 至 11-27；没用登录过的浏览器。

**MCP 两代协议的细节**（[2026-07-28 规范](https://modelcontextprotocol.io/specification/2026-07-28/)）

- `server/discover` 结果要有 `resultType`、`supportedVersions`、`capabilities`，以及**必填**的 `ttlMs`、`cacheScope`；服务器身份放在结果的 `_meta["io.modelcontextprotocol/serverInfo"]`。`tools/list` 结果同样要 `ttlMs`、`cacheScope`。
- 新版每个请求的 `_meta` 必须带协议版本和 `clientCapabilities`，缺了回 -32602；版本不支持回 -32022，`data` 里列 `supported`、`requested`。每个结果都带 `resultType`（`complete`）。`ping` 在新版里去掉了，没有替代。
- 两代协议都禁止 JSON-RPC 批量（2025-06-18 起）。
- 客户端现状：
  - Claude Code 默认先发 `server/discover` 探测（窗口约 3 秒），失败再退回 `initialize`。已知 bug：探测成功后仍发 `initialize`（[#96183](https://github.com/anthropics/claude-code/issues/96183)）；探测超时后同一进程又收到 `initialize`，“锁定”在新版的服务器就坏了（[#102942](https://github.com/anthropics/claude-code/issues/102942)）。所以本服务器按每个请求判断版本，从不锁定。stdio 工具调用默认没有超时，启动超时 `MCP_TIMEOUT` 30 秒。
  - Codex 默认走旧版，协议版本是 **2025-06-18**；新版要打开 `mcp_2026_07_28` 功能开关，还要在服务器配置里设 `CODEX_MCP_PROTOCOL_VERSION`。启动超时 10 秒，工具调用 60 秒。
  - Cursor 只支持旧版，官方说新版“没有时间表”。
  - 官方 Python SDK 2.x 的 `Client` 有 `mode`：`legacy`、`auto`（默认，先探测）、固定 `2026-07-28`。本仓库第 1 项的验收三种都测了。
- 零依赖实现：[zeromcp](https://github.com/mrexodia/zeromcp) 不支持新版；[NewFuture/DDNS 的 mcp.py](https://github.com/NewFuture/DDNS/blob/master/ddns/mcp.py) 两代都支持。Windows 上的坑：文本模式 stdout 会写出 CRLF；子进程继承 stdin 会卡住（官方 SDK [#2433](https://github.com/modelcontextprotocol/python-sdk/issues/2433)、[#3117](https://github.com/modelcontextprotocol/python-sdk/issues/3117)）。
- 测试工具：官方一致性测试套件目前只测 HTTP 服务器；Inspector 的 CLI 能测 stdio（`--protocol-era modern|legacy|auto`）。

**Windows 上的文件通信**

- 杀毒软件和索引服务会短暂锁住刚写的文件，改名、读取会报“拒绝访问”；pip、Go、mypy 都靠重试解决（如 [pip](https://github.com/pypa/pip/blob/main/src/pip/_internal/utils/filesystem.py)）。本仓库重试约 0.8 秒。
- **MSIX 虚拟化**：Claude 桌面版、Codex 桌面版启动的进程（包括 stdio MCP 服务器）写进 AppData 的新文件，普通进程看不到（[claude-code #93152](https://github.com/anthropics/claude-code/issues/93152)、[codex #63557](https://github.com/openai/codex/issues/63557)）；bluemoonfoundry 的 Daz MCP 就踩过（[PR #31](https://github.com/bluemoonfoundry/daz-mcp-server/pull/31)）。`%TEMP%` 本身是否被重定向说法不一（未核实）。所以本仓库的信箱放在 `%USERPROFILE%\.dazblendermcp\mailbox`。
- `ReadDirectoryChangesW` 缓冲区满时会丢掉全部事件，Qt 的 `QFileSystemWatcher` 在 Windows 上不报具体文件：只能当提示，以重新扫描文件夹为准。
- **本机实测（2026-12-05）**：两个线程对同一个文件 `os.rename`，2000 个文件里有 940–1250 个两边都“成功”；一个改名、一个删除，23–33 个两边都成功；两个删除也会都成功（Python 3.15.2 和 Blender 的 3.13.13 一样）。独占创建（`O_CREAT | O_EXCL`）重复 0 次。DazBlenderBridge 信箱 0.1 的“改名认领、删除撤回”因此并不互斥；本仓库改用独占创建的标记文件。DazBlenderBridge 随后在信箱 0.2 也改用标记文件（`029c519`，它用 C++ `MoveFileExW` 测到两次改名 1000 次全部两边都成功）。

**DAZ 插件怎么执行 DAZ Script**（第 2 项用；来源 [MictlanLabs/Daz3D-MCP](https://github.com/MictlanLabs/Daz3D-MCP)、[bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)、[polynaut/dth-character-studio-runner](https://github.com/polynaut/dth-character-studio-runner)）

- `DzScript` 是引用计数的（`new` 后 `ref()`/`unref()`），`DzScript::call` 没导出。DS6 上 `execute()` 后 `result()` 只拿得到顶层 `return` 的值；参数以一个 JSON 字符串传进去，结果以 JSON 字符串传回。`print()` 在 DS6 上经 `dzApp` 的 `debugMessage` 信号发出。
- 重入：Iray 的进度框会转事件循环，脚本运行期间再进 `DzScript::execute` 会死锁；要用深度计数，脚本运行时不再取新请求。dth 遇到过模态对话框弹出期间计时器又触发、叠出第二个对话框。
- “忙”的判断：`DzScene` 的载入、保存、清空、渲染信号，`DzProgress::isActive()`、`DzBackgroundProgress::isActive()`，`QApplication::activeModalWidget()`；daz-script-server 12-02 起对模态对话框回 423 并带上对话框的标题、文字和按钮。
- 撤销：DS6 上全局的 `beginUndo()`/`acceptUndo()` 不记录；可靠的是 `UndoStack.beginHold()`、出错时 `UndoStack.cancel()`、成功时 `UndoStack.accept(标签)`。
- 截图：`MainWindow.getViewportMgr().getActiveViewport().get3DViewport().captureImage()`；有的后端会给全黑帧要检测；Iray 视口在改完场景的同一个脚本里截图只拿到第 0–1 帧，要隔约 3 秒再截。
- 插件兼容：DS 6.26 只载入用 SDK 6.26.2026.27900 编、带 `DzPluginSDKVersionTag` 的插件；12 月以来没有新的不兼容报告。

**Blender**：5.3 的 Python API 说明里计时器、`register_cli_command`、后台模式和扩展权限都没变化。计时器回调里建数据后要推一步撤销，否则编辑模式下撤销会崩（[#166983](https://projects.blender.org/blender/blender/issues/166983)）；扩展在 `-b` 后台模式下不要启动监听（Lab [#72](https://projects.blender.org/lab/blender_mcp/issues/72)）。

**社区**

- Daz 论坛 DazPilot 帖 12-04 的反馈：多步骤操作崩溃；`run_script` 遇到“%”静默失败；`save_scene` 存错文件；模态对话框卡住远程操作；节点名、骨骼名有歧义。用户想要对话框检测和按完整路径指定节点（[帖子](https://www.daz3d.com/forums/discussion/764791/daz-pilot-just-launched-daz-mcp-for-using-daz-with-ai-models)）。
- BlenderArtists 版主 12-04 关掉了一个“Blender 5.3 + Claude”的帖子，理由是论坛只给人类交流。
- 又一个疑似刷星的假仓库：`rinbayconra1977/mit-institute-free-ai-api`；`okimesem1983/blender-ai-mcp-addon` 已到 664 星。都不要下载。
