# 第 151 项：去掉「烘焙 ARKit 形态键」按钮（简16）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做法和结果：

- 侧栏「面部捕捉」面板和 物体 菜单里的按钮、它的操作（`object.dbb_bake_arkit`）、翻译和提示都去掉了。以前烘出来、存在 `.blend` 里的副本是普通网格，不受影响。
- `arkit_bake.py` 里只剩引擎导出要用的部分（人物单独放进一个场景、放到静止姿势、量完放回去），改名 `measure.py`。
- 两个测试（`test_arkit_bake_synth.py`、`check_arkit_bake_g9.py`）和 `accept daz-check` 里读后者结果的那一种一起删掉。
- 《参考》4.3 改成替代做法：导出给 Unity 的 FBX 里就有这 52 个；要在 Blender 里继续做，在空白文件里导入那个 FBX；VRM 用 VRM Add-on for Blender 的 “Add ARkit / PerfectSync Custom Expressions”。最后一步按它 4.10.8 版的代码写的（`work\audit-20261229d\research-engine-names.md`），没有试过。

检查：

- 先搬测试再删：`tests/blender/_engine.py` 的 `check_read_back` 用 Blender 自带的 `wm.fbx_import` 把导出的文件读回来，逐个名字和人物拨到 1 时比。生成的人物上 52 个名字各有各的形状，5.2.6 和 5.3.1 上最多差 0.000014 cm；Genesis 9 上 52 个都在，最多差 0.00014 cm。
- 反证：导出时把两个名字的形状对调，检查变红；任意两个名字的形状至少差 0.13 cm（生成的人物）、0.32 cm（Genesis 9）。
- 旧测试里的一例（正在改一段 NLA、姿势模式、骨架停在静止、名字手动拨过，全都同时）搬进了 `test_engine_edges_synth.py`。

原来的范围和验收（从规划挪来）：

删按钮、它独用的代码和两个测试；引擎导出共用的部分留下。先把“导出的 FBX 用 `wm.fbx_import` 读回来，52 个键逐个比对”搬进引擎导出的测试，再删。《参考》4.3 改成替代做法：导出给 Unity，在空白文件里导入那个 FBX，再用 VRM 插件加 ARKit 表情。

验收：搬过去的测试在两个版本上过，故意弄错一个键会变红；代码和文档里没有剩下的引用。
