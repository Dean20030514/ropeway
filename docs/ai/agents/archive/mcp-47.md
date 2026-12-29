# mcp 第 47 项：升级 Codex 0.179.0、Claude Code 2.1.352

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Codex 0.179.0、Claude Code 2.1.352；租约检查 6 项、两边的 `claude-code-check` 通过。
- 验收记录：`codex-lease-20261217-154936`

## 47. 升级 Codex 0.179.0、Claude Code 2.1.352（候选 j）

- 做法：照第 39 项，在终端面板里（应用包外，避免写进桌面版虚拟化的 `%APPDATA%`）`npm i -g @openai/codex@0.179.0`、`claude update`；描述现状的版本号改掉，当时的实测记录照实保留。两版的改动（调研第二十六节）：Codex 0.179.0 没有影响 `~/.codex/config.toml` 里 stdio 服务器的改动，`codex/connection-lease` 没改，#68549（断开后一直 `Transport closed`）仍没修；Claude Code 2.1.352 还不在更新日志里。
- 验收：`codex --version`、`claude --version`；`cargo xtask codex-lease-check` 6 项、`cargo xtask claude-code-check` 两个服务器各一次（用 Claude 额度）。
- 完成（2026-12-17）：在终端面板里 `npm i -g @openai/codex@0.179.0`（“changed 2 packages”），`codex --version` 是 `codex-cli 0.179.0`；`claude update` 从 2.1.351 升到 2.1.352。本会话里看到的也是这两个版本。
  `cargo xtask codex-lease-check` 6 项全过、退出码 0（`work/codex-lease-20261217-154936`，方法依次是 `server/discover`、`tools/list`、`codex/connection/open`、三次 `tools/call`）；`cargo xtask claude-code-check --app daz`、`--app blender` 都是 PASS、退出码 0，信箱没有残留。仓库里提到 0.178.0、2.1.351 的都是当时的记录，没有描述现状的版本号要改，所以只改了规划。
