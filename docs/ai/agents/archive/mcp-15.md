# mcp 第 15 项：规划、调研和 AGENTS.md 瘦身

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：规划、调研和 AGENTS.md 瘦身：`plan.md` 133.6 → 30.0 KB（第 1–14 项移到历史），`AGENTS.md` 23,212 → 18,375 字节（验收命令移到 `acceptance.md`），新增 `调研-要点.md`。
- 验收记录：核对脚本（临时文件夹）

## 15. 规划、调研和 AGENTS.md 瘦身

- 现状：
  - `plan.md` 117 KB（736 行），每次开工都要读，第 1–14 项的进展和实测记录占了大半。
  - 调研 `docs/调研-2026-12.md` 约 125 KB，按需读某一节。
  - `AGENTS.md` 23 KB，每次会话全量加载，其中 19 行是只在重跑某项验收时才用的命令。
- 做法：
  - 规划：第 1–14 项各压成两三行（做了什么、规则编号、验收记录在哪）。原文一字不改移到 `docs/ai/agents/plan-history.md`，规划里链过去。“已答复”和“待答问题”留在规划里。
  - 调研：原文件不动，因为规划和历史按节引用它。新增 `docs/调研-要点.md`，每节一两句仍然有效的结论。`AGENTS.md` 的索引改成先读要点，再按需读原文的某一节。
  - `AGENTS.md`：按规划项的验收命令（第 2–13 项的验收那些行）移到 `docs/ai/agents/acceptance.md`，命令表只留日常用的。索引登记它和触发条件（“重跑某项验收时”）。
- 验收：
  - `plan.md` ≤ 35 KB，`AGENTS.md` ≤ 18 KB，`调研-要点.md` ≤ 12 KB。
  - 小脚本核对：旧 `plan.md` 的每个非空行都原样出现在新 `plan.md` 或 `plan-history.md` 里；`AGENTS.md` 移走的行都在 `acceptance.md` 里。
  - 改到的文档里的相对链接都能打开；`python -I tools/check.py` 全过。
- 进展（2026-12-07，完成）：
  - `plan.md` 133.6 KB → 30.0 KB：第 1–14 项改成一张表（做了什么、规则、验收记录），原文由脚本原样移到 `plan-history.md`（109 KB）。`方案` 里被后来的决定取代的两处（按档位分组、dsh 没查）原文不动，各加一行带日期的说明。
  - `AGENTS.md` 23,212 → 18,375 字节：16 行“Plan item N acceptance”原样移到 `docs/ai/agents/acceptance.md`（按项排序），命令表后加一句指过去，索引加了 `plan-history.md`、`acceptance.md`，调研那行改成先读要点。
  - `docs/调研-要点.md` 12,001 字节（子代理按原文起草，逐节核对过）：二十节各 1–4 条仍成立的结论，被取代的写明取代者。
  - 核对脚本（`verify.py`，在临时文件夹）：旧 `plan.md` 806 个非空行都在新 `plan.md` 或 `plan-history.md` 里；旧 `AGENTS.md` 只有改写的调研索引那一行不在，其余都在新 `AGENTS.md` 或 `acceptance.md` 里。负向对照：从历史文件删掉一行，脚本报出那一行并退出 1。
  - 八份改到的文档里相对链接都能打开；`python -I tools/check.py` 三个 Python 各 137 项通过（1 项跳过）。没有测试读这几份文档。
  - 和写法的出入：大小按 KiB 算（`AGENTS.md` 17.9 KiB、要点 11.7 KiB）。
