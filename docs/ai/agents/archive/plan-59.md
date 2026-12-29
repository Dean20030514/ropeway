# 第 59 项：AGENTS.md 去重、去旧

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：AGENTS.md 去重、去旧，22,915 → 22,478 字节（`09dab48`）。

## 59. AGENTS.md 去重、去旧（候选 r）

- 现状：本文件 22,915 字节，加根目录的 5,380 共 28,295（上限 30,000）。和根目录重复的：“Repository conventions”的语言、提交说明、换行三条，安全一节的“没有远端”。过时的：`DbmcpMailbox` 那条的 “plan item 43 replaces it”（第 43 项并进了根目录第 57 项）；2026-12-16 裁决末尾的 “Until each item lands … Item 42 landed on 2026-12-17”（第 43、44 项并进第 57、58 项）；`blender-run` 后面的 “its `tools/blender_run.py` until its commit `79b920e`”。命令表里的 `cargo test --workspace` 留给第 56 项改。
- 做法：重复的删掉（本文件开头已写明根目录的规则同样适用）；过时的改成现状；人类裁决的原文留着，只在后面注明后来的变化。只动 AGENTS.md。
- 验收：报告前后字节数，根目录加本文件 ≤ 30,000；`cargo xtask check` 照过。
- 2026-12-18 完成：本文件 22,915 → 22,478 字节，加根目录的 5,380 共 27,858。删了和根目录重复的：“Repository conventions”的三条（改成一句指向根目录，只留本项目多出的：给中文用户的工具消息用中文，规格、工具名和说明用英文；“Sibling repositories”里还引用这一节）、安全一节的“没有远端”、“Blender and Daz live checks are heavy …”一句。改成现状的：`DbmcpMailbox` 由根目录第 57 项取代；
  2026-12-16 裁决后注明第 43、44 项并进根目录第 57、58 项（裁决原文不动），它引的“已答复（2026-12-16）”在 `plan-history.md`；`blender-run` 后删了旧的 `tools/blender_run.py` 说明；插件“will load”改成“loads”；按需阅读索引里 `plan-history.md` 的范围改成第 1–37、39、40、42、45–51 项和到 12-17 的答复。命令表的 `cargo test --workspace` 留给第 56 项（第 56 项改成按包列出，`a20627d`）。
  `cargo xtask check` 不读 AGENTS.md，和第 52 项的改动一起跑（本项单独跑要一次原生构建，Ferry 的会话正在跑 DAZ）。
