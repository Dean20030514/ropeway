# 第 152 项：说明书和开发工具（文3、验2）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做法和结果：

- 《安装与使用》1.3：第一次点「Send to Blender」直接就发送，不再写“会弹出选项”。
- 《参考》：2.8 补发滑块组先选「More pose controls」再勾组（先勾会被清空）；iFacialMocap 框在「面部捕捉」面板；`load_from_blender` 还带体形、相机和道具；两个执行脚本的工具只写“默认关（见 6.2 节）”。形态键怎么送、`export_to_daz` 送什么，第 134、148 项已经改对。
- 规范：`FORMAT.md` 的 `cameras` 两个方向都有；`acceptance-ai.md` 里 `accept install --only` 只有 `fresh`、`window`。
- `crates/AGENTS.md`：2026-12-07 真实安装时换掉了什么，挪进 `history.md` 的 mcp 6；`tool-choice-check` 一行去掉。
- `accept blender|daz <项>` 开始前先 `cargo build -p ropeway`，编不过就什么都不启动（退出码 2）。`ROPEWAY_EXE` 指定了程序时不编，DAZ 开着时里面跑的 `daz-check` 也不编。
- 删掉 `xtask/src/tool_choice.rs`（762 行）和它的命令。以前的记录在 `work\tool-choice\`，没有动。
- 报告末尾的精简：S 表五处和 T 表的 S4 前几项已经顺手做了；这次多去掉 `engine.py` 一个没用的 `import`。T 表的 S1–S3（`exporter.py`、`dbb_import.js`，一共约 15 行）没有做：这一项不改那两个文件。

检查：

- 服务程序源码里临时加一个标记再跑 `accept blender 3 --only background --versions 5.3`：指定旧程序时（等于以前的做法）标记不在程序里，不指定时在，两次都是 9 条全过；故意写错语法，退出码 2，没有启动 Blender。
- `cargo xtask check`。

原来的范围和验收（从规划挪来）：

1. 说明书里过时的 7 处、规范里的两处改对；“脚本默认关”只说两遍；`crates\AGENTS.md` 里的历史挪走。
2. `accept` 开始前先编一次服务程序；删掉 `tool-choice-check`（762 行）。
3. S、T、E 报告末尾小表里行为不变的精简，碰到哪个文件就顺手做。

验收：`cargo xtask check`；改旧一份源码后跑 `accept`，用的是新编的程序。
