# mcp 第 39 项：依赖升级：Blender 5.2.6、Codex、Claude Code

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Blender 5.2.6（Ferry 的会话换的）、Codex 0.178.0、Claude Code 2.1.351；描述现状的 5.2.5 改成 5.2.6；经同意删掉 `Blender 5.2.3-old`（`54d36bb`）。
- 验收记录：`blender-runs/item4b-20261216-212340`、`item9a-20261216-212524`、`item13-20261216-212650`、`codex-lease-20261216-212832`

## 39. 依赖升级：Blender 5.2.6、Codex、Claude Code

- Blender 5.2.6 LTS（12-15 发布，比 5.2.5 多 42 个提交）：2026-12-16 Ferry 的会话来信，它的用户同意后由它来换：本机的 5.2 是 zip 解开的，它把 `Blender 5.2` 文件夹改名 `Blender 5.2.5-old`，把核对过 sha256 的官方 `blender-5.2.6-windows-x64.zip` 解到原来的 `Blender 5.2`（用户点 UAC），路径和 5.2 的用户配置不变；换的时候本项目不启动 Blender 5.2 和它自带的 Python，等它报完。
  本项目只做：核对装好的版本和自带的 Python，测试、文档、AGENTS.md 里写 5.2.5 的地方改成 5.2.6（扩展 manifest 的最低版本 5.2.0 不变）；12-06 留下的 `Blender 5.2.3-old` 是本项目的，经同意删掉（`Blender 5.2.5-old` 是 Ferry 的，不动）。#167406、#167012 的修复不在 5.2.6 里，已知问题照旧。
- Codex：`npm i -g @openai/codex@0.178.0`。Claude Code：`claude update`（12-16 最新 2.1.351）。
- 验收：`tools/check.py` 在 Blender 5.2.6 的 Python 上全过；第 4b、9a、13 项的 Blender 实测在 5.2.6 上重跑（照第 17 项）；`tools/codex_lease_check.py` 和 `claude_code_check.ps1` 两个服务器各一次。
- 进展（2026-12-16）：完成。`Blender 5.2.3-old`（`blender --version` 核对是 5.2.3 LTS，902 MB，没有进程在用）经用户同意（“删（推荐）”）用管理员权限删掉，用户点了 UAC；`Blender 5.2.5-old` 是 Ferry 的，没动。
  - Ferry 的会话换好了 5.2：`blender --version` 是 `Blender 5.2.6 LTS`（build 2026-12-15），自带 Python 3.13.13；`Blender 5.2.5-old` 是 Ferry 留的。
  - Codex、Claude Code 在终端面板里升级（应用包外面，避免写进 Claude 桌面版虚拟化的 `%APPDATA%`）：`npm i -g @openai/codex@0.178.0` 后 `codex --version` 是 `codex-cli 0.178.0`；`claude update` 从 2.1.337 升到 2.1.351。本会话里看到的也是这两个版本。
  - 写 5.2.5 的地方：大多是当时的实测记录（“在 5.2.5 上量过”），照实保留；描述现状的三处改了：`files.py` 的 `UNDO_NOTE`（`delete_objects` 预览里的提示）、规格 B18、`docs/安装与使用.md`，都改成“Blender 5.2、5.3 里可能崩溃（#167406，5.2.6、5.3.1 都还没修）”；README 加了在 5.2.6 上重跑过。`CHANGELOG.md` 没改：发布说明等用户要求发布时再写。
  - `python -I tools/check.py` 退出码 0，三个 Python（3.15.3、Blender 5.2.6 和 5.3 自带的 3.13.13）各 187 个测试。
  - Blender 5.2.6 实测：`accept_item4b.py --versions 5.2` 56 项全过（`work/blender-runs/item4b-20261216-212340`）；`accept_item9a.py --versions 5.2` 63 项全过（`item9a-20261216-212524`）；`accept_item13.py --versions 5.2` 24 项全过（`item13-20261216-212650`）。三次都核对了用户的 Blender 配置和 `quit.blend` 没被碰。
  - 客户端：`codex_lease_check.py` 6 项全过（Codex 0.178.0，`work/codex-lease-20261216-212832`）；`claude_code_check.ps1 -App daz`、`-App blender` 都是 PASS（Claude Code 2.1.351），信箱没有残留。
