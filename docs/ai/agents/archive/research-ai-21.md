# 调研第二部分第二十一节：补充调研（2026-12-08 第十三轮，第 23–26 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做六件事（Blender 5.3.1、跟进 Ferry 0.3.0、0.2.0 发布预备、代码第二轮精简、安装自检和排错、再省 token），要求先上 GitHub、X 等平台调研。三个只读代理并行：版本发布、同类项目和社区、客户端和协议。只看第二十节（12-07）以后的变化。

**版本**

- Blender 5.3.1 已发布：`v5.3.1` 标签指向 `6dba84d`（12-07 15:20 UTC），开发者文档的发布说明写“Released on December 8th 2026”，67 个修正（developer.blender.org/docs/release_notes/5.3/corrective_releases/）。download.blender.org/release/Blender5.3/ 有 `blender-5.3.1-windows-x64.msi`（383,569,920 字节）、`.zip`、`.msix` 和 `blender-5.3.1.sha256`（12-08）。blender.org 首页对代理回 403，没看到公告。自带 Python 仍是 3.13.13（看的源码 `versions.cmake`，不是安装包）。
  - 和本项目沾边的修正：JPEG 输出写了无效的 ICC 块（#166788，渲染存 JPEG 也受影响）；有驱动的形态键“应用到基型”会崩（#166663）；删带动画节点树的世界后清理会崩（#166948）；FBX/PLY 导入的网格校验警告（#166260）；约 12 处读 .blend 的加固。计时器、截图、扩展系统、撤销都没有改动。
  - #167406（重新打开的文件里撤销删除）、#167012 只在 main（5.4）修了，5.3.1 和 5.2 都没有；#166983（计时器里建数据不推撤销）12-03 以“不是缺陷”归档，不会修。更新日志的已知问题照旧，绕开 #167012 的写法要留。
  - 5.2 LTS 仍是 5.2.5，5.2.6 没有日期。5.4 到 2027-02-03 都是 Alpha；已写的 Python API 改动（`BYTE_STRING` 要 bytes、`FCurve.is_valid` 弃用等）和 FBX 导入默认开“自动骨骼朝向”都不碰本项目用到的接口。
- DAZ Studio：公开版仍是 6.26.2026.30901（11-10）。更新记录 12-03 改过，私有版 32300、33617 仍没公开（33617 修 `DzScript.saveFile()` 失败报成功，并修了脚本把值传给 QVariant 参数的方法，如 `DzSettings.fromMap()`）。

**客户端和协议**

- MCP 规范：`2026-07-28` 之后没有新版本，下一版 2027-03-30。相关的 SEP 都还没接受：SEP-3570（tasks 进核心）、SEP-2848（服务器自己做调用审批，客户端看不到，要 Tasks 扩展）、SEP-1913（信任和敏感度注解）、SEP-3635（文件上传下载）。扩展的客户端矩阵（12-08）里四个客户端只有 Claude Code 支持 Tasks。
- Claude Code 2.1.334–2.1.340：
  - 2.1.340（12-08）修了 Windows 上本机 Python MCP 服务器启动别的程序（如 Git）时工具卡住，以及“多图结果被截短”。
  - 2.1.339 给 VS Code 新界面加了回答 MCP 表单的界面，但 #98256 还开着，没人在新版本上复测。桌面版 Code 标签页仍自动拒绝（#105334，12-07 在 2.1.337 上复现）。
  - 文档：经工具搜索载入的工具说明上限 16,384 字符，但搜索只看前 4,096；`_meta["anthropic/alwaysLoad"]`（2.1.285 起）让某个工具总是预载；`isError` 的文字超过约 11,000 字符时只留头尾各 5,000；用户可用 `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` 改两个上限。图片仍计入 `MAX_MCP_OUTPUT_TOKENS`。
- Codex 0.175.0（12-09 01:53 UTC）：
  - 租约名、5 秒超时、启动 30 秒、每次调用 300 秒都没变；`mcp_2026_07_28` 仍默认关，`mcp_connection_sharing` 默认开。
  - 新默认（PR #65236）：用 OpenAI 模型、工作区可写、审批策略为 on-request 或 granular、`guardian_approval` 开着（默认开）时，没设 `approvals_reviewer` 就由 Guardian（一个模型）代用户审 MCP 工具调用，包括本项目标了 `destructiveHint` 的工具。普通表单不经过它。和常见的默认配置是否吻合没核实。
  - main 上还没发布的：stdio 的 `server/discover` 探测拿到 `isError` 时退回 `initialize`（#65734）。
- Grok Build 2.0.5–2.0.13：只有登录、无头启动、`/mcps`、`grok mcp doctor`（读 `~/.cursor/mcp.json`）。Cursor 新的 Agents Window 在 Windows 上不展开项目 `.cursor/mcp.json` 里的 `${workspaceFolder}`；本项目登记用绝对路径，应该不受影响（没核实）。dsh 12-05 以后没有新版本，文档写明不支持表单、tasks 和 prompts。
- 表单确认能到用户手里的只有 Claude Code 终端版和 Codex TUI（审批策略 on-request、表单没有顶层 `title`/`description` 时）；`-p`、`codex exec`、Codex 桌面版、Claude 桌面版、dsh 都到不了。“预览 + 一次性令牌”照旧；Codex 的 Guardian 默认是确认放在服务器端的又一条理由。

**同类项目**

- bluemoonfoundry：daz-mcp-server 0.11.0（12-06）、daz-script-server 2.19/2.20（12-03、12-06）新增按规则自动关 DAZ 弹窗、`sit_on` 坐下、每个工具报排队和执行毫秒数，`/health` 报主线程状态（ready、busy、modal_blocked）。MictlanLabs/Daz3D-MCP 11-16 以后没有提交。
- ahujasid/mcp-for-blender：11-28 以后主要是付费生成（Meshy）；修了坏脚本后套接字还能用（#429、#437）；智能应用控制拦 exe 时改用 `python -m blender_mcp`（#439）。Blender Lab 的 MCP 09-29 以后没有提交，新问题：macOS 上 uv 选了 CPython 3.15、锁定的依赖没有对应轮子（#78），智能应用控制拦 `uv.exe` 后客户端只报“连不上扩展服务器”（#75、#73）。智能应用控制拦没签名的程序已出现在三个项目里。
- rust-blender-mcp 星数从 102 涨到 1,043，5 天里有约 40 个来自不同账号的 PR 和问题；星数仍要存疑。blenderwright 11-23 以后没有推送。

**自检和排错的做法**

- rust-blender-mcp 的 `doctor`：逐行 `[ ok ]`/`[FAIL] 项目: 细节`，查 Blender 路径和 `--version`、扩展装了没有（`blender --command extension list`，修法“运行 rust-blender-mcp install”）、桥接库、每个在线实例的 ping、两边版本、有没有窗口和耗时；删掉过期的实例文件；有问题时退出码非 0 并报“N 个问题”。不查客户端登记（`crates/server/src/setup.rs`）。
- CoplayDev/unity-mcp：每个客户端一个状态：没配置、已配置、运行中、已连接、路径不对、通信错误、无响应、缺配置、版本不符，另有传输方式不符（`MCPForUnity/Editor/Models/McpStatus.cs`）。
- ahujasid：`setup` 找 8 个客户端、改之前留 `.bak`；`update --dry-run` 预览；服务器启动时发现装着的插件比自带的旧就在日志里提示。dcc-mcp-blender 的 `blender_path_doctor.py --deep` 报解释器、路径和能用的工具，导入失败退出非 0。mcp-config-doctor（PyPI 0.1.0，07-19）检查四种客户端配置里的重名、命令找不到、缺 cwd、未定义的环境变量、坏文件。

**省 token 的做法**

- Claude Code：搜索只看说明的前 4,096 字符，所以能被搜到的词要放在前面；预载的说明和服务器 instructions 各截到 4,096。
- bluemoonfoundry 用资源 `daz://help/{topic}` 把脚本指南挪出工具列表；rust-blender-mcp 的 `batch` 一次最多 200 个调用，改动后回场景差异，不用再读一遍；dcc-mcp-blender 200 多个工具经“搜索、描述、调用”三步。Atlassian 的 mcp-compressor 用 `get_tool_schema` 加 `invoke_tool` 代替整张工具表（94 个工具 17,600 token 降到 500）。Pydantic 的例子：参数类型更简单并带例子，一个工具定义从 418 降到 233 token。MindStudio 的 Blender 测试：大头是累积的对话历史，建议到节点就保存、开新会话。

**DAZ↔Blender 的姿势、表情更新**

- Diffeomorphic 5.3.0（11-26）支持 Blender 5.3，作者说以后不再积极开发，只在 Blender 改坏它时修。它的 Posing 面板有“导入姿势”（DAZ 姿势预设）和“存姿势预设”（回 DAZ）。Sync Studio（itch.io 免费，基于 Diffeomorphic，1.3.7，09-19）能把 DAZ 库里的姿势拉进 Blender、把姿势和动画推回 DAZ 渲染。
- 用户的抱怨（只看到 2020–2025 年帖子的搜索摘要）：带形变的姿势锁住脖子、不带又丢表情；形变 ID 改名后表情对不上；缩放过的人物姿势导入出错；想给已在 Blender 里的人物加动画而不重新导入（DAZ 论坛 615431）。2026 年没找到专门要“只送姿势”“只送表情”的帖子。没有 MCP 工具能更新已在 Blender 里的人物。

**对第 23–26 项的启示**

- 第 17 项：标签、发布说明和下载都有了，可以做；装 5.3.1 要用户同意。
- 自检：照 rust-blender-mcp 逐项 ok/FAIL 加修法、有问题退出码非 0；客户端按 unity-mcp 那样分“没登记、路径不对、版本不符”；Blender 每个版本的配置里各查扩展（#431 那种升级后没跟过去的情况）；信箱 presence 是否新鲜；智能应用控制的状态能查就查（注册表键名没核实）。
- 省 token：说明里能被搜到的词放前面；常用读工具的结果去掉空值和重复；改动类工具不再要模型重读场景。
- Ferry 0.3.0 的只送姿势、只送滑杆：需求不响亮，但没有别的 MCP 工具做，Diffeomorphic 也不再积极开发。

**没核实的**：blender.org 的公告（403）；5.3.1 安装包里的 Python 版本；Codex Guardian 默认审 MCP 调用的条件在常见配置下是否成立；VS Code 新界面里的表单；智能应用控制状态的注册表键名。X 上 `site:x.com` 三次搜索都没有结果；Reddit 没访问；DAZ 论坛和 BlenderArtists 只看到搜索摘要。

**留给用户自己在 X 上搜的关键词**：`"Daz Studio" MCP`、`blender mcp doctor`、`Diffeomorphic Claude`、`"Sync Studio" Daz`。
