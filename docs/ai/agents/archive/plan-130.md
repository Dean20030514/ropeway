# 第 130 项：删掉只为旧版留的代码（精6）（2026-12-29 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 判断一个人物是不是旧版导入的：骨架上没有 `sent.SCALES`，或者网格没有静止形状、形变没有校验和、材质没有 `looks.NOTE`、没有存公式。新的导入一定都写。更新体形、更新材质、补滑块组、发回 DAZ（`exporter.plan_export`）都用同一句 `importer.OLDER`，在改动任何东西之前拒绝。
- 删掉的：`resend._Packages`（去读当初的交换包）、`Unsure` 和 `lose_sculpts`、侧栏的“照样更新”（`dbb_update_anyway`、`link.unsure`、`link.note_unsure`）、`looks.Update._before`、材质上没人再读的 `dbb_recipe` 和 `RECIPE_VERSION`、`blender11claude.rs`。只有 DAZ 单独把衣服送到旧人物身上时，仍按人物现在的形状比（`importer._fit_problem`，一行）。
- 验收：改过的五个测试在 Blender 5.2、5.3 上全过；`cargo xtask check` 全过。

原来的范围和验收（从规划挪来）：

1. 旧构建导入的 `.blend` 里人物的兼容分支删掉（`resend.py`、`shapes.py`，约 60–100 行）。这种人物再更新或发回 DAZ 时，用一句话说“这个人物是旧版导入的，请重新导入”，不报一串错。
2. `cargo xtask accept blender 11-claude` 连同文档里的用法删掉（284 行，和 `claude-code-check`、`codex-lease-check` 重叠）。

验收：用旧格式的人物做一个测试，得到那句话，场景没有变；新导入的人物现有测试全过；`cargo xtask accept` 的列表里没有它。
