# 调研第二部分第十七节：补充调研（2026-12-07 第九轮，第 6 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：两路并行，都只读。
- 一路查安装和登记：各客户端文档、`gh api` 读同类项目的安装脚本和 issue、Blender 5.2/5.3 扩展命令行的源码、DAZ SDK 的 EULA。
- 一路查同类项目的新动态、工具精简的做法和新版本。
另在本机实测了临时配置下的登记命令。X 只用网页搜索（`site:x.com "Daz Studio" MCP`、`blender mcp`），没有收录到内容；Reddit 只看搜索摘要，也没有。

**客户端登记**

- Claude Code：`claude mcp add-json <名字> <JSON> -s user`。用户作用域写在 `.claude.json` 顶层的 `mcpServers`，本地作用域写在 `projects.<路径>.mcpServers`，后者优先（[文档](https://code.claude.com/docs/en/mcp)）。
  - 本机实测（2.1.287）：设了 `CLAUDE_CONFIG_DIR` 后，`claude mcp add` 和 `list` 都只读写那个目录；`list` 会真的启动服务器做健康检查，显示“√ Connected”。
  - 从 Git Bash 调用时 `/c` 会被改写成 `C:/`（[#20061](https://github.com/anthropics/claude-code/issues/20061)），所以安装脚本用参数列表直接调用。
- Codex：`[mcp_servers.<名字>]`，键有 `command`、`args`、`env`、`startup_timeout_sec`、`tool_timeout_sec` 等（[文档](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)，[源码](https://github.com/openai/codex/blob/main/codex-rs/cli/src/mcp_cmd.rs)）。
  - 本机实测（codex-cli 0.160.0）：设了 `CODEX_HOME` 后，`codex mcp add`、`list` 只读写那个目录。
  - `codex mcp add` 设不了时限，所以安装脚本直接写 TOML。
  - `config.toml` 里的 Windows 路径转义写错时，Codex 桌面版启动会卡住（[论坛](https://community.openai.com/t/codex-desktop-app-hangs-on-startup-when-config-toml-contains-invalid-toml-escape-in-mcp-windows-path/1389631)）。所以安装脚本自己转义，写完用 `tomllib` 解析核对。
- Cursor 在 2026-11-30 改名 Grok Build（[报道](https://testingcatalog.com/cursor-becomes-grok-build-with-a-rewritten-agents-window)），`~/.cursor/mcp.json` 的位置和字段不变（[文档](https://docs.grok.com/build/agents-window/mcp)）。
  - 命令路径带空格的问题：官方说只在没有 `args` 时走旧的按空格拆分（[论坛](https://forum.cursor.com/t/windows-mcp-path-with-spaces-fails-please-add-in-app-bug-reporting/153443)）。有 `args` 时会不会也出问题没核实，所以 Python 路径带空格时换成 8.3 短路径。
  - Windows 上 `${userHome}` 展开有误（[论坛](https://forum.cursor.com/t/userhome-on-windows-isnt-expanded-in-mcp-config-the-same-as-on-macos-linux/172568)），所以只写绝对路径。
  - 文件带注释时不是标准 JSON。
- dsh 没有 `mcp add` 命令（[deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)，标签 dsh-v0.2.3-alpha.4）。
  - 服务器写在 `$DSH_HOME/profiles/<配置档>/cordis.patch.yml` 里：一个 `insert` 行，`name: '@deepseek-ai/dsh-mcp-client'`；用户本机的写法也是这样。
  - `serverName` 只能用 `[A-Za-z0-9_-]{1,32}`。名字里带 KEY、TOKEN、SECRET、PASSWORD 的环境变量会被丢掉。
  - 启动真服务器前会先起一个探测进程，所以服务器会被启动两次。
- 同类做法里最接近我们的是 MictlanLabs/Daz3D-MCP（[仓库](https://github.com/MictlanLabs/Daz3D-MCP)），也是 DLL 加 Python 服务器。
  - 它的安装器：DAZ 开着时拒绝；复制 DLL 时只弹一次 UAC（`runas` 跑 `cmd /c copy`）；按客户端分别检测、写入、撤销。
  - 改 JSON 前留一份 `.bak`，先写临时文件再替换。
  - 改 Codex 的 TOML 时，删掉同名表再追加。
- mcp-for-blender 的 issue（[#431](https://github.com/ahujasid/mcp-for-blender/issues/431)）：Blender 升级后插件还留在旧版本的文件夹里，结果连接静默超时。所以本项给本机每个 5.2 起的 Blender 版本都装一份扩展，status 按版本列出。
- Blender 5.2/5.3 扩展命令行（源码 `bl_extension_cli.py`，本机 5.3 的 `--help` 核对）：
  - 安装用 `extension install-file -r user_default -e <zip>`，删除用 `extension remove user_default.<id>`。
  - `install-file` 遇到某些异常时退出码仍是 0，所以安装后另起一次 Blender 核对扩展已启用。

**许可**

- DAZ SDK 的 EULA（SDK 自带的 `docs/eula.html`）：
  - 第 3.1(b) 条：`sdk/samples` 里的可再分发代码，不许和要求公开源码的许可证（如 GPL）一起用。
  - 本项目插件只用了 SDK 头文件里的宏，没有用示例代码，碰不到这一条。
- FSF 的说法：GPL 插件链接闭源库再分发，要靠附加许可（[GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#GPLPluginsInNF)）。DAZ 插件链接 DzCore，所以按 GPLv3 第 7 节加一条链接例外（用户 2026-12-07 选择）。
- Qt：插件动态链接 DAZ 自带的 Qt，不随包分发 Qt，LGPL 的义务在分发 Qt 的一方（推断，未核实）。第三方声明照样列出 Qt。
- 发布安全：有人借假冒的 Blender MCP 仓库传播盗号木马（[mcp-for-blender #440](https://github.com/ahujasid/mcp-for-blender/issues/440)）。发布包附 SHA256，使用说明写明唯一来源。

**同类项目和版本的新动态**（与本项有关的）

- bluemoonfoundry/daz-mcp-server 0.11.0（12-06）：默认只露 11 个工具；新增读取、点击 DAZ 模态框，以及载入时自动关掉缺文件提示。它依赖 DazScriptServer 插件 2.20.0。
  - DAZ 6.26 起只加载带 SDK 版本标记的插件，用旧 SDK 编的插件会被拒（[daz-script-server #45](https://github.com/bluemoonfoundry/daz-script-server/issues/45)）。本项目插件用 SDK 6.26.2026.27900 编，DAZ 换代后要重编。
- 本机的 DAZ 可执行文件和 DLL 都没有版本信息（实测），所以安装脚本不检查 DAZ 版本。插件不兼容时由 DAZ 自己在日志里报出。
- 三个客户端都已默认按需加载工具（Claude Code 的 tool search、Codex 的 tool search 和 `omit_tools_from`、Cursor 的动态上下文），工具数目对上下文的影响变小了，工具说明的开头几句决定能不能被找到。这是以后精简工具说明时的依据，不在本项范围内。
- 版本：DAZ 仍是 6.26.2026.30901；Blender 5.3.0、5.2.5；Python 3.15.2。本项目没有第三方依赖，这一轮不用升级。

**对第 6 项的决定**（用户 2026-12-07 在对话里选择）：发布 zip 加安装脚本；默认全做，可用参数跳过；DAZ 插件加 GPLv3 第 7 节链接例外；舍弃 DazScriptServer，替换它的登记，名字沿用 `daz`；Blender 端登记成 `blender`，官方连接器不动。见规划第 6 项。

**没核实的**：Cursor 在 `args` 不为空时路径带空格是否也出错；dsh 在 Windows 上 `DSH_HOME` 的默认值（本机是 `~/.dsh`）；`.mcpb` 的 Python 类型会不会自带解释器（本项不做 `.mcpb`）；Blender 开着时用命令行装扩展会怎样（本项直接跳过）。

**留给用户自己在 X 上搜的关键词**：`daz studio mcp`、`mcp-for-blender`、`blender mcp install windows`。
