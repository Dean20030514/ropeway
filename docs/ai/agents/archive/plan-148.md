# 第 148 项：对 AI 说“把我的改动送回 DAZ”，一次调用就够（简13、简17）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做法和结果：

- 什么算没点名：`crates/dbb-format/src/calls.rs` 的 `export_kind` 多一类 `changes`（没有 `figure`、`props`、`cameras`，`shape_keys`、`pose`、`bake_detail` 也没给或是默认值）。`pose` 在工具定义里不再写默认值。只给 `animation: true` 照旧拒绝，请它连 `pose: true` 一起给。
- 送什么：`blender/ropeway/ai/transfer.py` 的 `own_changes` 用侧栏按钮的同一批函数（`daz.export_defaults`、`exporter.keys_at_once`、`daz._left_still`、选中的相机），所以两边不会各说各的。和按钮唯一的差别：点中的形态键送过又没改时不再送一次，写进 `not_sent`。
- Basis 上的雕刻也送（`sculpts.BasisToKey`），成了一个形态键，单独一步撤销；被拒绝或失败时原样退回。点了名的调用照旧不动它，只提醒。
- 雕刻、编辑、姿态模式里都能用，和按钮一样；送完还在原来的模式。点了名的调用照旧只认物体模式。规划没写这条：说“把我的改动送回 DAZ”时人多半正在雕刻或摆姿势，不这样一次调用就不够。
- 活动的是相机时只送选中的相机，和按钮一样，交换包文件夹可以不写。在 Blender 里做的网格、灯光、什么都没选时拒绝，并列出场景里的人物。
- 内容目录：`save_target`。`content_dir_from` 是 `this call`、`Blender's preferences` 或 `the figure's package from Daz Studio`。存进内容库的道具只看偏好设置。
- 只更新姿势：两份工具说明、技能 `blender-round-trip` 都写了；`send_to_blender` 的结果在带了 `sliders`、`morphs` 或 `active_morphs` 时多一个 `pose_update`（`crates/ropeway/src/server.rs`），里面的 `export` 可以照抄。用户从 DAZ 菜单发的默认是全部滑块组，说明里写了 `['all']`。`export_to_blender` 自己的结果没有这一项：它在插件里，等下次换 DLL（`asSent` 已经有了，插件还没用它）。
- 工具说明加了这些，别处写短，没有超出预算：DAZ 22,595 字符（模型读 18,829），Blender 25,752（22,033）。

检查：

- `tests/blender/test_ai_send_changes_synth.py`（新，5.2.6、5.3.1 都过；旧代码上每一步都红）：连着两次空调用都成功，默认值写出来也算没点名，别的工程的同名文件逐字节没变，Basis、Multires、动画、四种模式、三种内容目录、拒绝的情况。
- `crates/ropeway/tests/send.rs` 两个新用例；`tests/test_blender_ext.py`、`tests/test_core.py`、`tool_definitions.rs` 跟着改。
- `cargo xtask accept blender 5b`：退出码 0（`work/blender-runs/item5b-20261230-012614`），新的一步在真的 Genesis 9 上从雕刻模式连着空调用两次。这一步开始前先把偏好设置指到本次运行自己的内容目录，并清掉导入的包里记着的目录：那是用户真实的内容库。
- `cargo xtask check` 退出码 0；`cargo xtask blender-run --version all tests/blender` 146 次全过（420 秒，第 147、148 项都在内）。
- 没跑：两个程序同时开着的 `accept daz 12`（不带 `export` 的 `send_to_daz` 由 `send.rs` 的假程序测过）。

原来的范围和验收（从规划挪来）：

1. `send_to_daz` 什么都不点名时，送侧栏按钮会送的那些，并说明送了什么、留下什么。`pose: false` 这类写出来的默认值也算没点名；在 Blender 里做的网格不猜，请 AI 点名。
2. 不写 `content_dir` 时用侧栏按钮用的那个文件夹，结果里写出完整路径和它从哪来；没有可用的就拒绝，并说怎么得到一个。
3. 这种调用可以换掉同一个人物自己以前存的文件，并列出来；别人的文件仍然不碰。
4. 只更新姿势时要带上和整个人物那次一样的 `sliders`：写进工具说明和技能，第一次发送的结果里也写出来。代码那一半等下次换 DLL。

验收：B14 和工具说明跟着改；合成测试含“连着两次空调用都成功”“别人的同名文件逐字节没变”；`accept blender 5b` 过。
