# 第 82 项：跟进 Codex 0.180.0 和 Blender 5.4（AI1）（2026-12-24 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 照 Codex 0.180.0 的源码写了消息重放测试 `crates\ropeway\tests\codex.rs`（3 个）：先 `server/discover`，调用声明 Tasks，50 秒后拿到任务，每 2 秒 `tasks/get`，取消时发 `notifications/cancelled` 或 `tasks/cancel`，对话结束时释放租约。
- 任务状态里的秒数 10 秒一跳（50、60、70……）。规格改对两处：Codex 给每次调用的时限（我们登记的是 120 秒，不是 60 秒），支持 Tasks 的客户端加上 Codex；README 一处同样的说法也改了。
- Blender 5.4：渲染结果改归场景所有，但按名字取的写法特意留着，`render_image` 不用改，只记进规格；等 5.4 有测试版再跑测试。
- 本机 Codex 从 0.179.0 升到 0.180.0（终端面板里 `npm i -g @openai/codex@0.180.0`）。
- 真 Codex 实测（临时的 `-c` 登记，没有改 `config.toml`；临时信箱、假 DAZ）：
  - `cargo xtask codex-lease-check` 加了一次 75 秒的渲染，9 项全过（`work\codex-lease-20261224-115815`）：它自己等任务、取结果，没有调 `wait_for_job`；`codex exec` 印三行进度（50、60、70 秒）。
  - 中途取消（`codex app-server` 的 `turn/interrupt`，和按 Esc 是同一个中断；一次性脚本）：开始 15 秒后取消，发来 `notifications/cancelled`；62 秒后取消，发来 `tasks/cancel`。两次假 DAZ 都在 0.1 秒内收到停止。

原来的范围和验收（从规划挪来）：

- Codex 0.180.0 起支持 MCP Tasks，和我们的实现逐条对得上，没有要改的行为。补一个照 Codex 的消息顺序重放的测试；任务状态里的秒数改成 10 秒一跳，免得它每 2 秒印一行；改对规格里两处过时的说法。
- 把本机的 Codex 从 0.179.0 升到 0.180.0（用户选本项时已知道；Codex 开着就先不升），在它里面实测一次超过 50 秒的调用和一次中途取消。用临时的配置，不登记到真实的 Codex。
- Blender 5.4：`render_image` 不会坏（按名字取的写法特意留着），这次只记进规格，等 5.4 出测试版再跑测试。

验收：重放测试；真的 Codex 里等到结果、取消后假程序收到停止。
