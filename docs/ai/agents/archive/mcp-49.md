# mcp 第 49 项：实测里“本次没启动的 Blender”改成说明

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Blender 实测收尾：别的会话的 Blender 来去只记 note，检查改成“本次启动的（含渲染子进程）都已退出”（`faba842`）。
- 验收记录：`blender-runs/item4b-20261217-155732`

## 49. 实测里“本次没启动的 Blender”改成说明（候选 i）

- 现状：Blender 实测驱动共用的收尾（`xtask/src/live/blender.rs` 的 `Run`）有一条检查“Blenders this run did not start are still running, untouched”：开始时在的别的 `blender.exe` 结束时都要还在。别的会话在运行期间关掉自己的 Blender，这条就失败（第 35、36、37 项都碰到过）；第 22 项的驱动已改成记进 notes，只在没有变化时记这条检查。驱动只结束自己 job 对象里的进程，别人的进程本来就碰不到。
- 做法：共用的收尾照第 22 项：别的 Blender 来去记进 notes（走了哪些、来了哪些、还在哪些），检查改成“本次启动的 Blender 都已退出”（它们的进程号都不在了）；第 29 项驱动里单独打印的那段一起改。检查名变了的，在对照记录里写明。
- 验收：单元测试（假的进程列表：别人的退出、新来一个时通过并记 notes；本次启动的还在时失败）；负向对照：把本次启动的进程算成别人的，检查变红；第 4b 项在 Blender 5.3 上重跑一次。
- 做了（2026-12-17）：`Run` 加了共用的 `end_blenders`：先结束本次启动的 Blender（只结束自己的 job 对象），最多等 10 秒，再检查 “the Blenders this run started, and those they started, have all exited”：按父进程号认本次启动的和它们启动的（第 46 项渲染用的子 Blender 也算），一个都不在才算过。别的会话的 Blender 走了、来了，只记一条 note（走了哪些、来了哪些、还在哪些），写进 check.json 的 `notes`。
  `guarded`（第 3、4b、5a–5d、9a、11、13、46 项和 11-claude 的驱动）和第 29 项的驱动都改用它；第 29 项原来只打印别人的进程号。检查名变了：原来的 “Blenders this run did not start are still running, untouched” 换成上面这条。第 22 项的驱动照旧（它本来就记 notes，只在没变化时记原来那条检查）。Python 的 `check_item12.py`、`check_item19.py` 里也有原来那条检查，第 37 项移植时照新的写法。
  - 单元测试：别人的走了、来了一个，本次的已退出：没有本次的残留，note 写明 went、came、still；没变化时没有 note；本次的一个还在、本次的已退出但它的渲染子进程和孙进程还在：都认成本次的，不算别人新来的。负向对照：把认本次进程的函数改成什么都不认，第二个测试变红（退出码 101），还原后通过。
  - 实测：`cargo xtask accept blender 4b --versions 5.3` 56 项全过、退出码 0（`work/blender-runs/item4b-20261217-155732`），新检查 “pids [22072, 43036]; still running []”，期间没有别的 Blender 来去，没有 note。`cargo xtask check` 通过。
