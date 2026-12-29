# mcp 第 28 项：支持 Claude 桌面版

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：安装程序登记 Claude 桌面版（`claude-desktop`：按三处位置找在用的配置，只替换 `daz`、`blender`，写前留 `.bak`，开着时提示完全退出再打开）；在真实配置上量过，桌面版运行时不会盖掉安装程序的改动；真实环境装了 `17c0416` 的发布包，在桌面版的聊天里调通两边的 `get_app_info`（`17c0416`）。
- 验收记录：`install-runs/item6-20261211-042413.json`、`desktop-measure/log.json`

## 28. 支持 Claude 桌面版（2026-12-11 完成）

- 现状：安装程序登记 Claude Code、Codex、Cursor、dsh，Claude 桌面版（Windows）没做。本机实测（12-10）：桌面版在用的配置是 `%LOCALAPPDATA%\Claude-Data\claude_<包号>\claude_desktop_config.json`；MSIX 包的 `LocalCache\Roaming\Claude\` 里那份 10-28 以后没再改过；`%APPDATA%\Claude\` 不存在（非 MSIX 安装和官方文档用它）。桌面版聊天用协议 2025-11-25、不声明表单；`.mcpb` 只自带 Node，`python` 类型用用户自己的 Python（调研第二十二节）。
- 做法：
  - 安装程序加客户端 `claude-desktop`：按 `Claude-Data\claude_*`、`Packages\Claude_*\LocalCache\Roaming\Claude`、`%APPDATA%\Claude` 的顺序找在用的配置（几处都有时取最近修改的，另外几处在自检里报 !），在 `mcpServers` 下写 `daz`、`blender`，和别的客户端一样写 `dbmcp.exe` 的绝对路径（本项在第 30 项之后，写在 Rust 的安装程序里），只替换同名的两项、别的原样留着，写前留 `.bak`；`--clients` 认这个名字；卸载只删我们那两项；桌面版开着时提示“重启 Claude 桌面版后生效”。
  - 自检照别的客户端分五种状态，另报“桌面版开着、改动要重启才生效”。
  - 不打 `.mcpb` 包（理由见调研第二十二节）。
  - 先量桌面版运行时会不会把内存里的配置写回、盖掉安装程序的改动：在临时配置上量不了，经同意后在真实配置上量（先备份）；会盖掉就改成要求先关桌面版。
- 验收：
  - 单元测试在临时 home 里覆盖三种位置、几处都有、都没有、配置里已有别的服务器和别的键；安装、卸载、自检的结果和退出码；负向对照（去掉找位置的某一支、写时丢了别的键、卸载多删）测试变红。
  - `accept_item6.py` 加桌面版那段（临时配置）。
  - 实测：经同意写进真实配置后，由用户重启 Claude 桌面版（会中断正在运行的会话，本会话也在其中，放在本项最后），在一次聊天里调 DAZ 和 Blender 的 `get_app_info`。
- 进展（2026-12-11，`17c0416`）：
  - 安装程序加客户端 `claude-desktop`（“Claude 桌面版”）：按上面的顺序找配置，几份都有时改最近修改的，别的在自检里报 !；测试模式（`--home`）只在临时 home 的 `AppData` 下找。写 `command`、`args`（照官方文档不写 `type`），只替换 `daz`、`blender`，写前留当天的 `.bak`；卸载只删我们那两项（每份找到的配置都删）。桌面版只在启动时读配置：安装、卸载时它开着就提示“完全退出再打开”，自检在配置比桌面版启动晚改过时报 !。
    桌面版和 Claude Code 的进程都叫 `claude.exe`，按路径分（`WindowsApps\Claude_*` 或 `AnthropicClaude`；桌面版自带的 Claude Code 在 `Claude-Data\claude_*\claude-code` 下），`win.rs` 加 `processes_named()`（路径和启动时间）。测试用 `--test-desktop none|<秒>` 代替真进程。
  - 测试：Rust 新增 6 项（共 56）；负向对照：去掉 `Packages` 那一支、写时丢掉别的服务器、卸载时把别的也删了，各自让桌面版的测试变红。`test_installer` 加桌面版的安装、卸载、提醒、官网安装程序装的（没有配置文件）、自检的两种问题和两种提醒。`tools/check.py` 退出码 0（各 178 项）。
  - `accept_item6.py` 加桌面版那段（临时 home 里的 `Claude-Data` 配置，带旧 `daz`、别的服务器和设置）：全过，55 项（`work\install-runs\item6-20261211-042413.json`，带 DAZ；经桌面版的登记连上 Blender 5.2、5.3 和隔离的 DAZ；用户真实的各处登记前后没变，真实的桌面版配置比的是 `mcpServers`，因为桌面版开着时自己会改这个文件）。
  - 真实配置上的测量（用户 12-11 在对话里选“同意测量”，“量完没问题就装”）：先备份（`work\desktop-measure\claude_desktop_config.before.json`），04:28:08 在包外（`Win32_Process Create`）往 `mcpServers` 加无害的探针 `dbmcp-probe`（`where.exe`），照桌面版自己的排版写（`indent=2`、不转义中文、末尾不换行）。
    桌面版 04:34:18、04:34:30 两次重写这个文件，都只改了 `preferences`，探针两次都在：它是读了文件再改再写，不会盖掉安装程序加的登记。所以不改成“要求先关桌面版”，照现在的“开着就提示完全退出再打开”。随后只删掉探针，文件和测量前逐键相同、排版不变。记录 `work\desktop-measure\log.json`。之前（12-11 的 04:10、04:23）已见过桌面版开着时重写这个文件，所以要量。
  - 真实安装（同一答复）：04:35 在包外跑本次发布包（`17c0416` 构建，`dbmcp.exe` SHA-256 `81C89EA7…`）的 `dbmcp.exe install --yes --skip daz`，退出码 0；装前把 10 处（Claude Code、桌面版、Codex、Cursor、两份 dsh 配置，旧服务器文件夹和 `install.json`，两个 Blender 扩展）备份到 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211-043502`。
    服务器从 12-09 的 Python 版换成 `dbmcp.exe`（文件夹里旧的 Python 文件已删）；五个客户端都登记它；Blender 5.2、5.3 的扩展更新。DAZ 插件没动（仍是 `ACE111A4`，与包里相同）。自检退出码 0，“没有发现问题”，两条 !：`Packages` 里那份旧配置；桌面版在改动前打开。按真实桌面版配置里的命令起服务器：握手、`tools/list`（daz 24、blender 25 个工具）都正常，DAZ、Blender 没开时 `get_app_info` 回“没有找到正在监听的 …”。输出在 `work\desktop-measure\`。
  - 顺带发现：dsh 的 desktop 配置里，旧的 Python 版登记被 dsh 改写成多行的 `args: [ … ]`，`dsh_servers` 只读单行，认不出它是旧版，安装时多报一句“替换了原来的 daz, blender”（结果正确：别的条目都在，只是 `mcp-daz`、`mcp-blender` 挪到了末尾）。只影响从 Python 版升级（0.2.0 没公开发布过，只有本机）；新登记的 `command` 就是 `dbmcp.exe`，`is_ours` 认它时不看 `args`。不修。
  - 剩下：用户完全退出桌面版再打开，打开自己的 DAZ Studio 和 Blender，在桌面版的一次聊天里调两边的 `get_app_info`。
  - 2026-12-11 用户重启了桌面版（08:49 启动，晚于 04:35 的安装），打开自己的 DAZ Studio 和 Blender 后，经用户要求在桌面版的“代码”标签页（走 Claude Code 的登记，命令同是 `%USERPROFILE%\.dazblendermcp\server\dbmcp.exe`）里调了两边的 `get_app_info`：DAZ Studio 6.26.2026.30901、插件 0.2.0；Blender 5.3.1、扩展 0.2.0；没有版本提醒。两个程序没开时两边都回“没有找到正在监听的 …”，带自检命令。桌面版的 MCP 日志文件夹（`Claude-Data\claude_*\logs`）是空的，没法从日志看出聊天那边的连接。还剩：在桌面版的一次聊天（不是“代码”标签页）里调一次，确认走桌面版自己的登记。
  - 完成（2026-12-11）：用户关掉再打开 DAZ Studio 和 Blender（10:34），在桌面版的一次聊天里调了两边的 `get_app_info`（截图）：DAZ Studio 6.26.2026.30901、插件 0.2.0、pid 31148；Blender 5.3.1、扩展 0.2.0、pid 39684，带界面；两边原始脚本关着、信箱同为 `%USERPROFILE%\.dazblendermcp\mailbox`。进程号和信箱里的在线记录 `daz-31148.json`、`blender-39684.json` 对得上。
