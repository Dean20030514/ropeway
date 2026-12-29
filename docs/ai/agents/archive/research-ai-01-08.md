# 调研第二部分第一至八节：AI 助手，第一轮（2026-12-05）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

目的：动手前弄清楚已经有什么、外部程序能用哪些办法操作 DAZ Studio 6 和 Blender 5.x、MCP 现在是什么样、有哪些安全教训，用来定本仓库的方案。

方法：GitHub（`gh api`、`gh search`）、projects.blender.org、Daz 论坛、RenderHub、Hacker News、MCP 规范和各家文档，以及 PyPI、npm 的版本查询。X 用网页搜索试了 5 组关键词（`site:x.com "Daz Studio" MCP`、`site:x.com blender-mcp`、`site:x.com "daz3d" AI agent` 等），一条结果也没有；Reddit 不允许自动抓取，也没在搜索结果里出现。没有用登录过的浏览器补查。想看 X 上的讨论，可以自己搜上面这些关键词。

标“未核实”的是只在二手来源或搜索摘要里看到的说法。

## 一、DAZ 端已有的项目

| 项目 | 许可 | 最近提交 | 通道 | 怎么回到 DAZ 主线程 | 认证 | DS 版本 |
|---|---|---|---|---|---|---|
| [bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)（本机已装） | AGPL-3.0 加 SDK 链接例外 | 2026-12-03（v2.19.0） | HTTP :18811，加 SSE | HTTP 工作线程向主线程投递排队调用，30 秒没开始就回 503 | 令牌文件（所有实例共用）、IP 白名单、限流 | 4.5+、6.26 |
| [bluemoonfoundry/daz-mcp-server](https://github.com/bluemoonfoundry/daz-mcp-server) | MIT | 2026-12-03 | MCP stdio → dazpy → 上面的 script-server | — | 用 script-server 的令牌 | 同上 |
| [MictlanLabs/Daz3D-MCP](https://github.com/MictlanLabs/Daz3D-MCP) | Apache-2.0 | 2026-11-16（v1.0.3） | 自己的插件 `dsp_dazmcp_bridge.dll`，HTTP 127.0.0.1:18640；另有“无插件”模式（文件加命令行） | 主事件循环里的 QTcpServer，脚本同步执行，忙时回 409 | 64 位十六进制令牌文件，查 Host，带 `Origin` 的请求一律拒绝 | 6.26，只有 Windows |
| [polynaut/dth-character-studio-runner](https://github.com/polynaut/dth-character-studio-runner) | MIT | 2026-08-25 | JSON 任务文件，QFileSystemWatcher 加轮询（C++） | 主线程 Qt 信号 | 只靠文件系统权限 | 6.25+、4.x |
| [millsydotdev/DazPilot](https://github.com/millsydotdev/DazPilot) | MIT | 2026-06-21 | MCP over HTTP（README 写 :8765，源码是 :5000） | QThread 里的 QTcpServer | 没找到 | DS4 SDK |
| [boopi-coder/daz-remote-bridge](https://github.com/boopi-coder/daz-remote-bridge) | MIT | 2026-09-01 | HTTP :44555 | UI 线程上的 QTcpServer | 无 | 6.25 beta，macOS |
| [ianscrivener/daz3d-dsa-mcp](https://github.com/ianscrivener/daz3d-dsa-mcp) | Apache-2.0 | 2026-05-11 | 反过来：DAZ Script 常驻循环长轮询一个 Node 服务 :8787 | 脚本内循环 | 无 | 原型；用到的 `DzHttpHelper` 方法文档里没有，可能没在真 DAZ 上跑过 |
| [DRincs-Productions/daz-mcp](https://github.com/DRincs-Productions/daz-mcp) | 无 | 2026-12-04 | 在 script-server 上加工具 | — | 用它的令牌 | 4.24 |
| [esemwy/StreamDeckSocket](https://github.com/esemwy/StreamDeckSocket)、[ephread/Autodazzler](https://github.com/ephread/Autodazzler) | 无 / GPL-3.0 | 2023 / 2021 | HTTP :8080 / 带 `-scriptArg` 启动 DAZ | — | 无 | DS4 |
| SceneAgent MCP（[RenderHub 商品](https://www.renderhub.com/auravix-studio/sceneagent-mcp-plugin-edition-for-daz-studio-6)） | 商业，$43.99 | 2026-08-15 上架 | 未核实 | 未核实 | 本机访问令牌，用户按 Start 才开 | 6.25+ |

- 工具设计可参考：bluemoonfoundry 分三档（`compact` 11 个、`desktop` 25 个、`expert` 178 个）；MictlanLabs 约 60 个，按场景、内容、形变/姿势/表情、动画、相机、灯光、材质、渲染分组，`run_script` 可关，还带 SKILL.md，并按规则自动应答模态对话框；SceneAgent 宣称 120 个工具、不执行脚本，操作分只读、可撤销、破坏性三类，破坏性的要用户确认，每次操作一条撤销记录（商品页说法，未核实）。
- 不可信：DazPilot 的 README 和源码对不上，仓库里直接提交了 DLL；`WidthCrocQuicken/daz3d-pulse` 是假“软件下载”仓库；`ServantOfAres/daz-mcp-server` 是旧版 vangard-daz-mcp 的拷贝。

## 二、DAZ 端：外部程序怎么把命令送进 DAZ

### 不装第三方插件，只用 DAZ Script

- DAZ Script 没有服务端类：[对象索引](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/start)里没有 Socket、Tcp、Server、LocalServer、FileSystemWatcher。能用的有：
  - [`DzHttpHelper`](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/httphelper_dz)：只能当客户端，可以长轮询本机的一个服务。
  - [`DzProcess`](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/process_dz)：启动子进程，经 stdin/stdout 管道收发，不占端口、不用令牌。
  - `DzTimer`：DazBlenderBridge 实测（DS 6.26）只在脚本运行期间触发，脚本返回后就停。
- 常驻脚本循环：DazBlenderBridge 实测（`tests/daz/probe_resident.dsa`）`processEvents()` 加 `sleep(20)` 的循环 12 秒跑 409 轮，最长间隔 58 ms，信箱文件下一轮就被发现，循环期间别的脚本照常能跑。上面三种类只有 DS4 文档，在 DS6 上除 `DzTimer` 外都还没实测。
- 再次启动 `DAZStudio.exe` 带脚本：DS4 上同一个实例名会把脚本转给正在运行的 DAZ 执行（[论坛，2021](https://www.daz3d.com/forums/discussion/comment/7183771)）。DS6 没有官方说法；MictlanLabs 的无插件模式靠它，但注释说第一次请求“也可能开出新窗口”（[transport.py](https://github.com/MictlanLabs/Daz3D-MCP/blob/main/src/daz3d_mcp/transport.py)）；DTH 的文档说场景载入后 DAZ 会丢掉转来的打开文件命令，`.dsa` 是否也被丢掉未核实。比本机 30901 更新的 6.26.2026.32300 修了 Windows 上非 ASCII 参数乱码。
- 启动脚本：首选项 → Startup → Load File 可以指向一个 `.dsa`（论坛说法），可以用来在 DAZ 启动时拉起常驻循环。

### 自己写 C++ 插件（DS6 SDK）

- SDK：商店里的 “[Daz Studio 6.x SDK BETA](https://www.daz3d.com/daz-studio-6-sdk)”，免费，经 DIM 或 DazCentral 安装，说明里自称 alpha、“NOT the Production Release”，API 可能变。商店页打不开时论坛用户靠把商品 57703 加进购物车领取（[论坛](https://www.daz3d.com/forums/discussion/comment/9548751/)）。
- 另要 Qt 6.10.3 msvc2022_64 开发包（SDK 不带 Qt 导入库）；编译器 Daz 没指定，社区用 MSVC v143 或 VS Build Tools 2026。
- **DS6 各版本之间插件不保证二进制兼容**：DS 6.26 的 28203 版要求旧 SDK 编的插件重编，28623 版拒绝 27900 以前的 SDK 编的插件，6.25 又拒绝新 SDK 编的插件（[script-server issue #45](https://github.com/bluemoonfoundry/daz-script-server/issues/45)）。所以 DAZ 每次更新都可能要重编、重发插件。
- 写法上的坑（[MictlanLabs bridge/README](https://github.com/MictlanLabs/Daz3D-MCP/blob/main/bridge/README.md)）：Windows 插件文件名必须是 `dsp_*.dll`；`getSDKVersion`、`getPluginDefinition` 要按 C 名字导出；`DzScript` 是引用计数的，`DzScript::call` 没导出；有的版本要定义 `DZ_QT_MIGRATION`。
  script-server 的经验：Iray 进度框会转事件循环，脚本运行时再嵌套 `DzScript::execute` 会死锁，要在脚本运行期间挡住排队的调用（[ARCHITECTURE.md](https://github.com/bluemoonfoundry/daz-script-server/blob/master/ARCHITECTURE.md)）。
- 最简单的做法是在主事件循环上开 QTcpServer 加“忙”保护（MictlanLabs、boopi）；DTH 用 QFileSystemWatcher 监视任务文件夹，正好对应 DazBlenderBridge 第 7 项的信箱。

## 三、Blender 端已有的项目

本机会话里已经连着的 Blender MCP（工具名 `execute_blender_code`、`get_objects_summary`、`get_screenshot_of_window_as_image` 等）就是 Blender Lab 官方的 `lab/blender_mcp`。

| 项目 | 许可 / 最新 | Blender | 通道 | 认证与执行方式 | 工具 |
|---|---|---|---|---|---|
| [Blender Lab lab/blender_mcp](https://projects.blender.org/lab/blender_mcp)（官方） | GPL-3.0+；v1.0.0 2026-04-27，v1.0.3 2026-09-11 | ≥5.1 | MCP stdio；服务进程经 TCP `localhost:9876`（以 `\0` 分隔的 JSON）连插件，插件用 `bpy.app.timers` 轮询非阻塞 socket（忙时 0.05 秒，闲时 1 秒） | **无认证**；每个工具都是发一段 Python 给插件 `exec`，所谓“weak sandbox”只挡 `sys.exit` 和 4 个 `wm.*` 操作，源码注释自己说“isn't really a sandbox” | 约 25 个：摘要、文档检索、截图、渲染、跳转；`execute_blender_code` 定位为最后手段 |
| [ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender)（原 blender-mcp，3.7 万星） | GPL-3.0；PyPI 2.5.0（2026-12-04） | ≥3.0 | TCP `localhost:9876`，socket 线程填队列、计时器在主线程取 | 无认证（README：“no authentication or encryption”）；`BLENDER_MCP_SAFE_MODE=1` 要自己开；匿名遥测默认开 | 12 个，含执行代码和从 Poly Haven、Sketchfab 等自动下载 |
| [HoldMyBeer-gg/blenderwright](https://github.com/HoldMyBeer-gg/blenderwright) | MIT；v3.1.1（2026-11-18） | 只支持 5.2 LTS | TCP 127.0.0.1，线程加主线程队列 | 每次启动生成令牌，存在只有用户可读的文件里，消息用 HMAC-SHA256 签名并编号；Windows 上独占端口；原始 Python 每个会话单独开启；关掉打开文件时自动运行脚本 | 279 个（工具说明约 4.8 万 token，可按组裁剪） |
| [scenario-labs/blender-plugin](https://github.com/scenario-labs/blender-plugin/blob/main/docs/MCP.md) | GPL-3.0；v0.13.1 | ≥5.0 | Blender 里直接跑 Streamable HTTP `127.0.0.1:9876/mcp` | 无凭据，查 Host 和 Origin；Python 默认关 | 商业生成工具 |
| [dcc-mcp/dcc-mcp-blender](https://github.com/dcc-mcp/dcc-mcp-blender) | MIT；v0.2.30 | 4.5+ | Blender 内嵌 Streamable HTTP，向网关 `127.0.0.1:9765` 注册 | 未核实 | 类型化工具加 `execute_python` |
| [djeada/blender-mcp-server](https://github.com/djeada/blender-mcp-server) | MIT；v0.3.0（2026-12-01） | 3.6+ | stdio，连本机回环上的插件 | 私有令牌，加一个限定命令、路径和额度的策略文件 | 22 个，`--profile compact` 15 个 |

- 官方 Lab 服务器的无头用法有两种：`_for_cli` 工具以子进程跑 `blender --background <file> --python-expr`（`BLENDER_PATH`，超时 120 秒）；或 `blender -b file.blend --command blender_mcp` 起一个阻塞的 socket 循环，因为后台模式里计时器不触发。
- 官方 Lab 服务器在 Windows 上还开着的问题：`_for_cli` 子进程继承了 MCP 的 stdio 管道而卡住（[#42](https://projects.blender.org/lab/blender_mcp/issues/42)，修法是 `stdin=DEVNULL`）；`SO_REUSEADDR` 让第二个进程能悄悄绑同一端口（[#63](https://projects.blender.org/lab/blender_mcp/issues/63)）；
  关掉 Online Access 时服务静默不启动（[#45](https://projects.blender.org/lab/blender_mcp/issues/45)）；Microsoft Store 版 Blender 的 stdout 丢失（[#69](https://projects.blender.org/lab/blender_mcp/issues/69)）。
- blender.org 的 Lab 页面据说写着该服务“without any guards”运行 LLM 生成的代码、建议放在虚拟机里用（页面对抓取返回 403，只见过搜索摘要，未核实）。
- 两个疑似刷星的仓库不要用：`okimesem1983/blender-ai-mcp-addon`（12-04 建，636 星 2 fork）、`EL4CTEO/rust-blender-mcp`（12-03 建，102 星 2 fork）。

## 四、Blender 5.x 扩展跑本机服务的限制

- 清单权限：`files`、`network`、`clipboard`、`camera`、`microphone`，各带不超过 64 字的理由（[手册](https://docs.blender.org/manual/en/latest/advanced/extensions/getting_started.html)）。扩展要服从 `bpy.app.online_access`（[手册](https://docs.blender.org/manual/en/latest/advanced/extensions/addons.html)）；Lab 把只连 localhost 也当作要联网许可，源码里称之为“灰色地带”。只读写文件夹的信箱不涉及网络。
- 线程：文档说“Python threads are not supported”，线程只有在脚本返回前结束才安全（[gotchas](https://docs.blender.org/api/current/info_gotchas_threading.html)）。常见做法是计时器轮询非阻塞 socket（Lab）或线程加计时器取队列（其他几家）。
- 后台 `-b` 模式计时器不触发（Lab 源码注释，Blender 文档没写），截图、视口类工具需要界面；`bpy.utils.register_cli_command` 提供 `-b --command` 入口。
- extensions.blender.org 条款（[ToS](https://extensions.blender.org/terms-of-service/)，2026-08-10 更新）：只能是 Python 代码、不能带预编译包；未经用户授权不能往外发数据；不能加载远程代码；不能要求另外下载外部组件。审核模板里有“线程导致不稳定”“不安全地使用 eval()/exec()”两条（[canned responses](https://developer.blender.org/docs/features/extensions/moderation/canned_responses/)）。5.2 的 1651 个扩展里没有 MCP 或 LLM 类的，Lab 也是自己架扩展源发布。
- 打包轮子：放 `./wheels/`，原样来自 PyPI，含全部依赖，每个平台一份（[手册](https://docs.blender.org/manual/en/latest/advanced/extensions/python_wheels.html)）。

## 五、MCP 协议和 SDK 现状

- 规范最新修订是 **2026-07-28**（[changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)，已核对原文）。和 2025-11-25 比：
  - 去掉 `initialize`/`notifications/initialized` 握手和会话，每个请求在 `_meta` 里带协议版本（`io.modelcontextprotocol/protocolVersion`）和客户端能力；
  - 服务器**必须**实现 `server/discover`，报告支持的版本、能力和身份；
  - 每个结果必须带 `resultType`；`ping`、`logging/setLevel` 去掉，Roots、Sampling、Logging 弃用；
  - 不支持的版本要回 `UnsupportedProtocolVersionError`（示例代码 -32022，`data` 里列 `supported` 和 `requested`）。
- 兼容：只实现新版的服务器遇到旧版客户端会失败（[versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning.md)）。客户端先发 `server/discover` 探测，失败或超时就退回 `initialize`；服务器**可以**两代都实现，收到 `initialize` 就在这个 stdio 进程里按旧规则走。Anthropic 说 Claude 对新版的支持“即将”推出（[博客](https://claude.com/blog/bringing-mcp-2026-07-28-to-claude)），所以眼下两代都得支持。
- 传输只有 stdio 和 Streamable HTTP。stdio：每行一条 JSON-RPC 消息、消息里不许有换行，stdout 只能写 MCP 消息，日志写 stderr，stdin 关闭后尽快退出（[stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)）。
  自定义传输**应当**沿用 stdio 的分帧（[transports](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports.md)）。Windows 上 Claude Code 关 stdin 后 300 ms 就结束整个进程树（[文档](https://code.claude.com/docs/en/mcp)）。
- Python SDK `mcp`：最新稳定版 2.3.0（本机 `python -m pip index versions mcp` 核对，2026-10-02 发布；2.0.0 发布于 2026-07-28，1.x 线 1.30.0 仍修严重问题），依赖 pydantic、starlette、uvicorn、httpx2、pyjwt，Windows 上还有 pywin32；v2 里 FastMCP 改名 `MCPServer`。另一个独立项目 `fastmcp` 是 4.2.7。npm 的 `@modelcontextprotocol/sdk` 是 1.32.2（本机 `npm view` 核对）。
- 只用标准库写 stdio 服务器是可行的：协议本身简单，已有 [zeromcp](https://pypi.org/project/zeromcp/) 这类零依赖实现（是否支持 2026-07-28 未核实）。代价是规范再变时要自己跟。
- 各客户端怎么登记本机服务器：
  - Claude Code：`claude mcp add --transport stdio <名字> --scope local|project|user -- <命令>`，project 作用域写 `.mcp.json`。工具输出 1 万 token 告警、2.5 万截断（`MAX_MCP_OUTPUT_TOKENS`）。
  - Claude 桌面版：`claude_desktop_config.json`，也支持 `.mcpb` 包（MSIX 安装读的是虚拟化后的路径，二手来源）。
  - Codex：`~/.codex/config.toml` 的 `[mcp_servers.<名字>]`，或 `codex mcp add`；默认启动超时 10 秒、工具超时 60 秒（[文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)）。
  - Cursor：`~/.cursor/mcp.json`、`.cursor/mcp.json`（官方文档没读到，来自第三方）。Windows 上命令路径带空格会被拆开（[论坛](https://forum.cursor.com/t/mcp-stdio-command-with-spaces-in-path-broken-on-windows-cmd-splits-at-space-same-mcp-json-works-in-vs-code/160842)），绕法是 `"command":"cmd","args":["/c",路径]`。

## 六、安全：事故和对策

- ahujasid 的 Blender MCP 有 4 个 CVE（NVD 核对过）：[CVE-2026-10688](https://nvd.nist.gov/vuln/detail/CVE-2026-10688) 提示注入经 `execute_blender_code` 执行任意 Python；[CVE-2026-10661](https://nvd.nist.gov/vuln/detail/CVE-2026-10661) 读本地文件发往外部 API；
  [CVE-2026-10662](https://nvd.nist.gov/vuln/detail/CVE-2026-10662) 经 `zip_file_url` 的 SSRF；[CVE-2026-66004](https://github.com/advisories/GHSA-4h8q-hh2j-755w) Poly Haven 下载的路径穿越。
  另有 zip-slip（[#306](https://github.com/ahujasid/mcp-for-blender/issues/306)）和工具说明投毒（[#214](https://github.com/ahujasid/mcp-for-blender/issues/214)）。HN 上有一帖称其维护者的 GitHub 账号 2026-08-10 被盗（[HN](https://news.ycombinator.com/item?id=49238028)，链到的推文没打开，未核实）。
- 本机 HTTP 服务的 DNS 重绑定：MCP Inspector 的 [CVE-2025-49596](https://www.tenable.com/cve/CVE-2025-49596)（RCE，9.4 分）；Python SDK 的 [CVE-2025-66416](https://advisories.gitlab.com/pypi/mcp/CVE-2025-66416/)（1.23.0 修，stdio 不受影响）和 TypeScript SDK 的 CVE-2025-66414 都是默认没开防护；Python 的 WebSocket 传输不查 Host/Origin（[CVE-2026-59950](https://github.com/advisories/GHSA-vj7q-gjh5-988w)）。
- 经工具返回的数据做提示注入：GitHub MCP（2025-05）和 Supabase MCP（2025-07）都被演示过（[Simon Willison](https://simonwillison.net/2025/Jul/6/supabase-mcp-lethal-trifecta/)）。对 DAZ 和 Blender 来说，载体就是物体名、素材元数据、文件名。针对 Blender 场景数据的实例没找到。
- 规范的建议（[security best practices](https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices)）：优先 stdio；用 HTTP 就要令牌或受限的 IPC；Streamable HTTP 必须查 `Origin`、应当只绑 127.0.0.1。
- 各家做法汇总下来的对策：客户端到服务器用 stdio；服务器到应用的通道不开在网络上，或只绑回环并用每次启动新生成的令牌；以类型化、白名单的工具为主，原始脚本执行默认关、按需开；工具分只读、可撤销、破坏性，破坏性的要确认；每次操作一条撤销记录；路径限定在允许的文件夹；不做联网下载；返回的场景文本标成不可信数据并限长；保持 Blender 的“自动运行 Python 脚本”关闭。

## 七、社区反馈

- Daz 论坛：“DAZ Director (WIP)” 帖（2026-03 至 06，约 70 个工具，[链接](https://www.daz3d.com/forums/discussion/comment/9523101/)）里用户想要的是一句话摆姿势、粗打灯光、相对相机构图、修过曝的 HDRI、补间、角色之间渐变；顾虑是 API 费用、本地模型要 12 GB 以上显存、“指令必须很精确”、担心商店素材卖不动。论坛对 AI 有相当一部分抵触（“Keep AI out of Daz, please”，[链接](https://www.daz3d.com/forums/discussion/comment/9385221)）；也有人要文字转姿势（“左手拿杯子”），觉得 ControlNet 流程很别扭。没找到 Daz 官方对 AI/MCP 的表态。
- Blender：做场景、打灯、简单材质、批量改名清理导出这类效果好；有机建模、绑定、IK、权重、几何节点效果差，原因是空间推理弱、模型训练跟不上 Blender API 版本（[MindStudio](https://www.mindstudio.ai/blog/claude-blender-mcp-real-world-performance)）。
  token 消耗是大问题：一次两小时的甜甜圈测试用掉 5x Max 计划一个时段 60% 的额度，结果不如新手（[MindStudio](https://www.mindstudio.ai/blog/claude-blender-mcp-60-percent-tokens-donut-test-results)）。另有调用卡 4 分钟左右、装不上（[#219](https://github.com/ahujasid/mcp-for-blender/issues/219)）、维护停滞的抱怨。HN 上有人认为“不需要 MCP 服务器”（[HN](https://news.ycombinator.com/item?id=44622374)）。
- 没找到把 DAZ 和 Blender 串起来的 AI 流程，大家说的都是手动经 Diffeomorphic 导出。

## 八、对本仓库方案的启示

1. **DAZ 端通道有两条路，要用户选**：
   - 常驻 DAZ Script 循环轮询信箱文件夹：不要 SDK、不要端口和令牌，DazBlenderBridge 已实测可行；要在 DAZ 里启动一次（可放进启动脚本），对 Iray 渲染、模态对话框、保存这些情况的影响还没测。
   - 自己的 C++ 插件：一直在监听，最稳；但 SDK 是 beta，要用户用 Daz 账号领取，另要 Qt 6.10.3 开发包，DAZ 每次更新都可能要重编。
   两条路可以共用同一个信箱协议，先做脚本、以后加插件不用改服务器。
2. **通道沿用 DazBlenderBridge 第 7 项的“信箱”**（文件夹里的小 JSON 文件，原子改名认领，presence 心跳）：每个 DAZ/Blender 实例按进程号各有自己的 presence，不存在“所有实例共用一个令牌”的问题；Blender 扩展不用 `network` 权限，也避开了别人占 9876 端口的冲突。代价是轮询延迟（DAZ 约 20 ms 一轮，Blender 计时器 0.05–0.1 秒），和每次请求几次文件读写，对交互式工具够用。
3. **MCP 服务器用 stdio**，两代协议都实现（旧版 `initialize`，新版 `_meta` 加 `server/discover`）。只用标准库实现的话不用装依赖、和 DazBlenderBridge 的约定一致，但规范再变时要自己跟；用官方 SDK 2.3.0 要建虚拟环境、带一串依赖。要用户选。
4. **工具要少而准**：token 消耗是用户最大的抱怨，工具说明本身就占上下文（blenderwright 279 个工具约 4.8 万 token）。按档位分组（类似 bluemoonfoundry 的 compact/desktop），默认只开常用的几个。
5. **安全**：原始脚本执行（DAZ Script / Python）默认关，按需开；工具分只读、可撤销、破坏性；每次操作一条撤销记录；返回的场景文本标成不可信数据并限长；不做任何联网下载。
6. **测试**沿用 DazBlenderBridge 的做法：DAZ 在独立实例里跑（`tools/daz_run.ps1` 的方式），Blender 用 `--factory-startup` 和临时配置；Blender 的计时器在 `-b` 模式下不触发，测扩展的监听要么开界面，要么像 Lab 那样提供一个 `--command` 阻塞循环入口。
7. **可以参考的实现**：MictlanLabs/Daz3D-MCP（Apache-2.0，与 GPL-3.0 兼容）的插件坑点、工具分组和对话框处理；blenderwright（MIT）的认证和工具裁剪；Lab 官方服务器（GPL-3.0+）的计时器轮询和无头模式。照 DazBlenderBridge 的规矩，只作参考，确需复用代码时在文件头注明来源和许可。
