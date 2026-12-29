# mcp 第 10 项：补测第 6 项没实测的

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：补测第 6 项：UAC 复制插件、Python 路径带空格、Cursor 本体连接、资源管理器双击安装。
- 验收记录：`install-runs/item6-20261207-084841.json`

## 10. 补测第 6 项没实测的（2026-12-07 加，已确认）

- 放在第 9 项之后：第 9 项会改 DAZ 插件，真实环境本来就要重装一次，弹 UAC 复制插件正好在这次重装里测。
- 四项：
  - Cursor 本体按 `mcp.json` 启动服务器：只读查看 Cursor 的 MCP 状态或日志，确认 `daz`、`blender` 已连上。要用户打开 Cursor，或同意读它的日志文件夹。
  - Python 路径带空格（8.3 短路径）：在第 6 项的临时环境验收里，改用路径带空格的 Python（Blender 自带的 `C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe`）安装。四个客户端登记的命令都能启动服务器并连到 Blender。
  - 弹 UAC 复制插件：真实环境重装时由 `install.py` 经 UAC 复制新的 DLL，用户点 UAC。之后 DLL 和发布包里的逐字节相同。真实安装每次都要先在对话里征得同意。
  - 在资源管理器里双击 `install.cmd`：由用户自己双击，看窗口里的提示、`install.py status` 的结果。
- 验收：四项各有记录；发现的问题当场修好并补测试。
- 2026-12-07 进展：
  - 弹 UAC 复制插件：完成。用户在对话里同意“真实重装 0.2.0”后，在应用外运行 0.2.0 发布包的 `install.cmd --yes`，退出码 0，用户点了 UAC；装好的 DLL 和发布包里的逐字节相同（SHA-256 `0873210d…`）。应用外运行 `install.cmd status`：四个客户端的登记都指向本项目，Blender 5.2、5.3 的扩展已启用，插件与发布包里的相同。只读检查真实的 5.2、5.3：`dazblender_mcp` 和 DazBlenderBridge 的 `dbb_bridge` 都启用并能加载。原来装着的 9b 版 DLL 没另外备份：和它同源的提交是 `35d9446`，可以重编。
  - Python 路径带空格：完成。`tests/install/accept_item6.py` 加了 `--python`，用 Blender 5.3 自带的 `C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe` 安装，42 项全过（`work/install-runs/item6-20261207-084841.json`，不带 DAZ）。Cursor 登记的是 8.3 短路径 `C:\PROGRA~1\BLENDE~1\BLENDE~1.3\…`，其他客户端是完整路径；每个客户端登记的命令都启动了服务器，连到 Blender 5.2、5.3。
  - Cursor 本体按 `mcp.json` 启动服务器：完成。用户在对话里选“现在测”后打开了 Cursor；只读查看它的日志 `%APPDATA%\Cursor\logs\20261207T085403`：`mcp-server-user-daz.log`、`mcp-server-user-blender.log` 都有 “Successfully connected to stdio server”，服务器自报 “dbmcp 0.2.0”。服务器写到 stderr 的启动提示被 Cursor 标成 `[error]`，不是故障。
  - 在资源管理器里双击 `install.cmd`：完成。用户自己双击 0.2.0 发布包的 `install.cmd`，回报窗口里全是 ✓；安装记录的时间更新为 08:57:38。之后在应用外运行 `install.cmd status`：四个客户端都登记的是本项目，Blender 5.2、5.3 的扩展已启用，插件与发布包里的相同。
  - 第 10 项四条都已完成。
