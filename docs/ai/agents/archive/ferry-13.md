# Ferry 第 13 项：文档与代码精修

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-08，13.1 5e237e2，13.2 bf7dd7c）：plan.md 和 live-testing.md 瘦身、拆出 `history.md` 和 `platform-facts.md`；扩展不带 `synth.py`，删去无用代码。

## 13. 文档与代码精修

- 2026-12-07 加入（用户在对话里选了“四项全做”，范围、顺序和验收见“已答复”第 18 条；依据 `docs/调研-2026-12.md` 第 13 节）。不改功能，公共接口不动。子项按顺序，各自提交：
  - 13.1 文档瘦身：plan.md “现状”里各项的完成记录挪进 `docs/ai/agents/history.md`（归档，查某项的来历和验收细节时读），plan.md 只留目标、方案、规划项（已完成的各留一两行状态和提交号）、已答复、待答；live-testing.md 拆成启动 DAZ 或 Blender 前必读的安全和驱动部分，与按功能分节的平台实测事实（新文件，改到那块功能时读）；
    AGENTS.md 的按需阅读索引随之改，并登记 DazBlenderMCP 实际在用、原来没登记的接口（`exporter.figure_parts`、`exporter.ExportError_`、`clothing.ClothingError`、`dson.DsonError`、`dson.read_dson`、`tools/build_blender_ext.py` 的 `assemble()` 和 `EXT_ID`）。
  - 13.2 代码精简：`src/dbb_format/synth.py` 不再打进 Blender 扩展（只有测试和工具用它）；删没有生产调用的函数（`formula.control_expression`、`formula.source_key`；`formula.driver_expression` 的测试改用 `plan_drivers`）；合并重复的小函数（importer、exporter 里与 `pose` 模块重复的矩阵函数，DAZ 脚本里两份 `settle`、`folderOf`）；测试里重复的辅助函数、Blender 测试脚本相同的收尾、几份 DAZ 蒙皮模型收进共用模块；
    删没有命令和文档引用的 `tests/daz/probe_export.dsa`、`tests/daz/smoke.dsa`、`tests/blender/smoke.py`，以及 DazScriptServer 的探测脚本（`platform-facts.md` 里的记录保留成文字）。30 个 `probe_*.dsa` 是规格和文档引用的实测证据，保留。
  - 验收：
    1. plan.md 不超过 40 KB，live-testing.md（必读部分）不超过 30 KB；脚本核对挪动前原文的每一行都还在某个文件里（标题和索引行除外）；AGENTS.md 不超过 30,000 字节。
    2. `tools/check.py` 全过；改到的 Blender 测试脚本在 5.2、5.3 跑过；改到的 DAZ 脚本在独立实例里跑一次。
    3. 扩展 zip 里没有 `synth.py`，Blender 5.3 的 `extension validate` 通过；交付时列出删了多少行。

## 完成记录

- 13.1：已完成。plan.md 30.6 KB（原 148 KB），live-testing.md 25.6 KB（原 93 KB），挪出的内容在 `history.md`（132 KB）和 `platform-facts.md`（68 KB）；核对脚本确认原文每一行都还在，只有 9 行是有意改的指针（“见下文”改成指向新文件、DazScriptServer 已删除的说明）；17 处代码注释和文档里的旧位置改到新文件；AGENTS.md 15.5 KB。
- 13.2：已完成（2026-12-08）。扩展不再带 `synth.py`（`tests/test_release.py` 核对，去掉排除时变红）；删了 3 个没有生产调用的 `formula` 函数和 5 个没人引用的脚本（含 DazScriptServer 探测）；importer、exporter 里与 `pose` 重复的矩阵函数和 DAZ 脚本里两份 `settle`、`folderOf` 合并；
  Blender 测试的收尾、DAZ 蒙皮模型等辅助函数收进 `_ext.finish` 和 `_checks.py`，20 个 `.dsa` 的读作业、记步骤和收尾收进 `tests/daz/harness.js`（`daz_run.ps1` 把它复制到运行文件夹）。共加 382 行、删 1506 行（生产代码 +34 −91）。验证：`check.py` 295×3（原记 296：那次运行时工作区里已有 14.1 的一个新测试）；
  22 个合成测试和 22 个改过的 G9 脚本在 5.2、5.3 跑过（烘焙第二步按设计只用 5.2），20 个改过的 `.dsa` 都在独立实例里跑过（25 次运行，建的 `Bx*` 实例都已删除），只有 `probe_undo.dsa` 第 5 轮的 3 个 locked 用例报 `getAllBones` 不是函数，与改动前最后一次运行（2026-12-06）相同，是这个探测原有的问题。偏离（实现细节，未改范围）：`tests/daz/menu_actions.dsa` 和 `tests/accept_release.py` 里的同类重复没改，真实环境装着 Ferry 时它们拒绝运行，改了无法验证；`tests/blender/link_g9.py` 在流程中途写结果，收尾保持原样。
