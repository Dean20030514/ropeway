# Ferry 第 23 项：`live-testing.md` 瘦身

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-11，f6e90c2）：43.3 KB → 8.6 KB，各项验收命令挪到 `acceptance-commands.md`。

## 23. `live-testing.md` 瘦身

- 状态：已完成（2026-12-11）。`live-testing.md` 43.3 KB → 8.6 KB，挪出的 91 行命令和 7 行 job 说明在 `acceptance-commands.md`（35.4 KB），原处留一行指向它；核对脚本确认原文每一行都还在（另加一行原文没有的再核对，变红）；AGENTS.md 17.3 KB。`history.md` 里“命令见 `live-testing.md`”的旧说法没改（归档原文），经那行指针能找到。
- 2026-12-11 加入，同日用户确认草稿（“已答复”第 33、34 条，候选第 10 条）。只动文档，不改代码。本轮先做这一项（很快），再做 21.2，最后第 24 项。
- 做法：“Drivers”一节表里除 `blender_run.py`、`daz_run.ps1` 两行外的各行（各规划项、探测和合成测试的命令），以及表下第 4、8.1 项的两段 job 说明，原样挪到新文件 `docs/ai/agents/acceptance-commands.md`；`live-testing.md` 留安全规则、两个驱动和它们的说明、独立实例、对真实配置的副作用、包装应用、Blender 几节。AGENTS.md 的按需阅读索引加新文件（重跑某一项的验收、探测或合成测试时读），`live-testing.md` 那行去掉“every acceptance command”；以后新规划项的验收命令写进新文件。
- 验收：1. `live-testing.md` 不超过 15 KB，AGENTS.md 不超过 30,000 字节；2. 脚本核对挪动前原文的每一行都还在两个文件之一（标题和表头除外）；3. 其他文档指向这些命令的地方都还能找到（grep 核对）。
