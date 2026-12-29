# 第 84 项：送出前跑 dForce（新2）（2026-12-24 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 新模块 `daz/scripts/dbb_simulate.js`，DAZ 对话框、`dbb_export.js` 的 `simulate` 和 AI 工具都用它。对话框里是 “Run dForce first and send the clothing as it drapes (seconds for a pose, often minutes for an animation)”，默认不勾、不记住；AI 工具 `export_to_blender` 加 `simulate`，`simulation` 不再必须和 `animation` 一起。
- 摆好的一个姿势也能带走垂好的衣服：交换包里是只有一帧的时间线，Blender 里每一帧都是这个形状，场景的帧率、帧范围和动作不动。包里只多了一种用法，格式版本仍是 0.12。
- Genesis 9 加 LVA 上衣实测（隔离的 DAZ，运行 `20261224-134117-Simulate`；Blender 5.2.6 和 5.3.1）：姿势和 30 帧动画，每个点离 DAZ 最多 0.00013 cm；不模拟差 13.7 cm，缓存错一帧差 2.2 cm。前后八次导出，dForce 的 17 个设置、时间、两个范围、选择、关键帧、撤销记录逐项相同，失败的两次也一样。模拟一个姿势 10–12 秒，30 帧约 14 秒。
- **实测抓到一个会弄丢用户设置的问题，已修**：脚本调用 dForce 引擎的 `getPropertyHolder()`，或者对它的属性调用 `getOwner()`，之后 DAZ 会把整份 dForce 设置删掉，要重启才回来。改成从模拟管理器的元素列表里取，连续模拟十次设置都在（`platform-facts.md` “Daz: dForce simulation”，探针 `tests/daz/probe_sim_settings.dsa`）。以前的几个测试脚本也这样取，一并改了；它们只在隔离的 DAZ 里跑过，用户的 DAZ 没受影响。
- 用户在 DAZ 的进度窗口里按取消，只用替身测过（`tests/daz_simulate.js`）：脚本按不了那个按钮。
- `accept daz 19`（AI 工具，隔离的 DAZ 和两个版本的 Blender）通过：`simulate` 模拟期间 DAZ 仍被认作开着，结果里写明模拟留在 DAZ 场景里、用 Clear Simulation Data 清掉。

原来的范围和验收（从规划挪来）：

已经在隔离的 DAZ 里量过（LVA 上衣）：当前帧 6–16 秒，30 帧约 12 秒；跑完才返回，成没成功看得出来；没有能模拟的东西时不弹窗；**开始以后脚本停不了它**；撤销不回模拟的结果，只能清除。

- DAZ 的发送对话框加一个勾选“先跑 dForce”，默认不勾；AI 工具 `export_to_blender` 加同样的选项。两边用同一份脚本。
- 摆好的一个姿势也能把垂下来的衣服带走，不用再假装成动画（现在 `simulation` 必须和 `animation` 一起）。
- 跑之前先看有没有能模拟的东西：没有就说明一句，照常发送。跑完把模拟的设置、时间、播放范围和选择放回原样。
- 模拟失败、用户按了取消，或者衣服飞了（离摆好的姿势超过 30 cm），就不发送，说明原因。
- 结果里写明：DAZ 场景里留着这次模拟的结果，怎么清掉。工具说明里写明开始以后停不了，这段时间 DAZ 不回应别的调用。
- 不做：加 dForce 修改器、调布料参数、模拟头发、单独的模拟工具。

验收：摆好的姿势和 30 帧动画，Blender 里每个点离 DAZ 不超过 0.001 cm（负向对照：不模拟差 1 cm 以上，缓存错一帧也不过）；设置、时间、范围、选择、关键帧前后逐项相同，失败时也一样；没有 dForce 物体、衣服飞了（把界限临时调小来测）各一次；AI 工具那条在模拟期间不被误判成 DAZ 没了；`accept daz 19` 照过。
