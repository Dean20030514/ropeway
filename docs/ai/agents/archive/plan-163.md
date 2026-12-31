# 第 163 项：开发测试更快（验3）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做成的样子：

- 整套 `tests/blender`（5.2 和 5.3 一起）从 420–490 秒降到 348 秒（2026-12-30 同一台电脑，146 次运行；期间多了两个新测试）。
- `test_ifacialmocap_synth.py` 的模拟流 60 → 20 秒（`--seconds` 可改），两个反向对照照样变红；`test_rigify_hands_synth.py` 一个姿势同时转两只手；`test_foot_slide.py` 改名 `check_foot_slide.py`，不跟着整套跑；`test_render_child.py` 只在两处真的起子进程。
- `daz-run --prompts` 等 DAZ 自己关的时间 90 → 20 秒。
- `accept` 只组装一次扩展交给五个场景脚本，跑验收时改 Rust 源码不再互相影响。

原来的规划（草稿 2026-12-30 晚经用户确认，已答复 BM）：

1. `test_ifacialmocap_synth.py` 的模拟流 60 → 20 秒；`test_rigify_hands_synth.py` 一个姿势同时转两只手；`test_foot_slide.py` 改名 `check_foot_slide.py`，不再跟着整套跑。
2. `daz-run --prompts` 等 DAZ 自己关的时间 90 → 20 秒。
3. `accept` 只组装一次扩展交给五个场景脚本，跑验收时改 Rust 源码不再互相影响。
4. `test_render_child.py` 只在两处真的起子进程，其余比对开关值。

验收：整套 Blender 测试改前改后各计时一次，写进归档；`test_ifacialmocap_synth.py` 的两个反向对照照样变红；断言一条不少。
