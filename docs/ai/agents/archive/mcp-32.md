# mcp 第 32 项：升级 Codex，清理 `work/`

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Codex 升到 0.177.1，租约检查通过；`work/` 6.4 → 1.55 GB：两个作废分支打成 bundle 后删掉工作树和分支，删掉没被引用的运行目录和旧的 Ferry 快照（`87e1dd4`）。
- 验收记录：`codex-lease-20261211-092327`、`cleanup-20261211.txt`

## 32. 升级 Codex，清理 `work/`（2026-12-11 完成）

- Codex：本机 0.174.0 是 npm 全局装的，升到 0.177.1（`npm i -g @openai/codex@0.177.1`），再跑 `tools/codex_lease_check.py`。
- `work/`（约 6.1 GB）：先列清单给用户过目，同意后删：
  - 作废的工作树和分支：`work/release-0.2`（`release-0.2`，`476af2a`）、`work/item24`（`item24`，`c60bf08`）。删前把两个分支打成 git bundle，放进 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211\`，`git bundle verify` 通过再删。
  - `daz-runs`、`blender-runs` 里没被 `plan.md`、`plan-history.md`、`acceptance.md`、更新日志引用的运行目录（约 3.2 GB、0.9 GB）；被引用的记录和它们的目录留着。`bridge-*` 快照只留最新的一份。
- 验收：bundle 校验通过；`git worktree list` 只剩主工作区；`work/` 前后的大小写进进展；核对脚本按文档里的引用逐个查，被引用的都还在（负向对照：清单里混进一个被引用的，脚本报出它）；`codex_lease_check.py` 在 0.177.1 上退出码 0。
- 进展（2026-12-11，完成）：
  - Codex：`npm i -g @openai/codex@0.177.1` 退出码 0，`codex --version` 是 `codex-cli 0.177.1`；`codex_lease_check.py` 6 项全过、退出码 0（`work\codex-lease-20261211-092327`）。
  - 清单 `work\cleanup-20261211.txt`，用户 12-11 同意“照清单删”。两个分支打成 bundle（`item24.bundle` 是 `c60bf08`，已并入 main；`release-0.2.bundle` 是 `476af2a`，带两个没进 main 的 0.2.0 发版提交 `a966f35`、`476af2a`），`git bundle verify` 都通过。
    文档引用、只在工作树 `work/` 里的 21 份记录移到主 `work/` 的同一位置（`tool-choice\20261208-220530-after-item24-descriptions.json` 主 `work/` 已有、内容相同，没移）；然后 `git worktree remove`（不加 force）删掉两个工作树，删掉两个分支，`git worktree list` 只剩主工作区。文档引用的 `daz-runs/20261207-012608-Anim` 清理前就哪里都没有。
  - 删掉 110 项（3.11 GB）：没被引用的 `daz-runs`、`blender-runs` 运行目录和旧的 `bridge-1e8d4b0`、`bridge-a2dcc68`。`work/` 约 6.4 GB（工作树 1.73 GB 加上主 `work/` 4.66 GB）→ 1.55 GB；留下 `daz-runs` 16 个目录和全部记录 JSON、`blender-runs` 36 个目录、`bridge-db27837`。
  - 核对：删前用一次性脚本（会话临时目录里，没进仓库）按现在的文档逐个重查删除清单（时间戳、路径名、位置、最新快照），退出码 0。负向对照：被引用的 `daz-runs/20261209-071839-Item5a`、运行目录以外的 `work/item24`、最新快照 `bridge-db27837` 混进清单都被报出。它还报出 `plan-history.md` 提到的 `work\bridge-a2dcc68`（12-10 实测用的 Ferry 快照）：`a2dcc68` 在 Ferry 的 main 上，`git archive a2dcc68` 能重做，照清单删了；不在 Ferry main 上的快照不放行（也做了对照）。
