# mcp 第 1 项：通道规格和 MCP 服务器核心

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：信箱规格（格式 0.1）和只用标准库的 MCP 服务器，支持两代协议。实测发现改名认领在 Windows 上不互斥，改用独占创建的 `.claim` 标记，Bridge 也跟着改了。
- 规则（当时的 `protocol/SPEC.md`）：M1–M16、S1–S14
- 验收记录：本地测试

## 1. 通道规格和 MCP 服务器核心

- 写通道规格 `protocol/SPEC.md`（英文）：在 DazBlenderBridge “Mailbox” 的基础上加工具调用的请求和回执、错误、超时、取消、大结果走文件。
  - 2026-12-05 改（用户在对话里选择“各自一份，规则相同”）：原写“两个仓库共用这一份格式”。设计下来两边只有文件规则相同（先写 `.tmp` 再改名、改名认领、presence 心跳），消息内容不同；两个 DAZ 插件不能共用一个收件箱；Claude、Codex 桌面版是 MSIX 打包程序，它们启动的服务器写进 AppData（含 `%TEMP%`，未核实）的文件 DAZ、Blender 可能看不到。所以本仓库的规格自成一体，写明哪几条规则与 DazBlenderBridge 信箱 0.1 相同，共用规则以后要改时两边手动同步；信箱默认放 `%USERPROFILE%\.dazblendermcp\mailbox`。
- MCP 服务器（标准库，stdio，两代协议）：`tools/list`、`tools/call`、取消；按 presence 找到正在监听的 DAZ/Blender 实例，有多个时可以指定；对方不在时立即给出清楚的错误。要放进 Blender 扩展的信箱代码在 Blender 自带的 Python 3.13 上也要能跑。
- 一个只用于测试的假应用端，模拟 DAZ/Blender 读信箱、回结果。
- 验收：
  - 自测全部通过，每条规格都有测试覆盖，并有负向对照（如往 stdout 混入非 MCP 内容、认领竞争时两个接收者、超时不撤回）会变红。
  - 用官方 Python SDK 的客户端（临时虚拟环境，不进仓库）分别按 2025-11-25 和 2026-07-28 连上服务器，列出工具，经假应用端调用成功。
  - Claude Code 用项目作用域的临时 `.mcp.json` 登记后能调用（用完删掉，不改用户的全局配置）。
- 进展（2026-12-05）：已完成，验收全部通过。
  - 规格 `protocol/SPEC.md`（信箱格式 `dazblender-mcp-mailbox` 0.1，规则 M1–M16、S1–S14）；代码 `src/dbmcp/`（`records`、`mailbox`、`catalog`、`server`），启动入口 `src/dbmcp_server.py`；假应用端 `tests/fakeapp.py`。工具先只有 `list_instances`、`use_instance`、`get_app_info` 三个，其余随第 2、3 项加。
  - 自测：`python -I tools/check.py` 在本机 Python 3.15.2 和 Blender 5.2、5.3 自带的 3.13.13 上各 48 个测试通过（1 个建符号链接的测试因权限跳过）；每条规则都有测试点名，`tests/test_spec_sync.py` 检查。负向对照：不独占的认领让两个接收者都拿到请求、认领和撤回两边都“赢”；去掉撤回后请求留在收件箱；去掉 stdout 保护后杂讯混进 stdout；规格表格或规则少测都会被同步检查发现。
  - 实测发现：DazBlenderBridge 信箱 0.1 的“改名认领、删除撤回”在 Windows 上不互斥（两个线程改名同一文件，2000 个里 940–1250 个两边都成功；改名和删除两边都成功 23–33 个）。本项目改用独占创建的标记文件 `<id>.claim` 仲裁，同样的实验重复 0 次（SPEC.md M7、M9）。经用户同意转告后，DazBlenderBridge 在 `029c519` 也改用同样的标记（它的信箱升到 0.2），两边相同的规则因此多了认领和撤回。用户随后再次确认规格“继续各自一份”（2026-12-05）：信箱位置、收件箱结构、消息内容和版本仍然不同。
  - 官方 SDK 验收：`mcp` 2.3.0（临时虚拟环境，不进仓库）的 `Client` 以 `legacy`（协商到 2025-11-25）、固定 `2026-07-28`、`auto`（先探测 discover）三种方式连上，列出工具，经假 DAZ 调通 `get_app_info`，未知工具和错误参数按规范报错，信箱无残留。
  - Claude Code 验收：`pwsh -NoProfile -File tools\claude_code_check.ps1`，Claude Code 2.1.287 启动服务器、调用 `get_app_info`，答出假 DAZ 的 pid，信箱无残留（第一次因本机 CLI 登录过期失败，用户重新登录后通过）。用的是 `--mcp-config` 临时文件加 `--strict-mcp-config`，没写项目的 `.mcp.json`：同样不碰用户配置，还省去项目服务器的信任确认，属于验收做法的细节调整。
