# Ferry 第 3 项：DAZ→Blender 最小可用版

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-05，6a2eab6）：几何、骨骼、权重、姿势、形变到 Blender；验收口径见“已答复”第 5 条。

## 3. DAZ→Blender 最小可用版

- DAZ 端导出：选中的角色（含已穿戴的衣物作为独立物体）和静态道具，按“方案”所列内容写交换包。
- Blender 端导入：网格、UV、带 DAZ 旋转顺序的骨架、权重、形态键、当前姿势、基础材质（漫反射、法线、粗糙度、金属度、透明度贴图接到 Principled BSDF），单位和坐标轴换算。
- 验收（Genesis 9 基础角色加一件 Starter Essentials 衣服，Blender 5.2 和 5.3 各一次）：顶点数相同，顶点位置与 DS 算出的相差不超过 0.01 mm；3 个测试姿势下各骨骼头尾的世界坐标相差不超过 0.01 mm；选中的 5 个形变在值为 1 时顶点位置也满足同样误差；DS 与 Blender 同角度截图并排存档。

## 完成记录

- 第 3 项（2026-12-05）：已完成，本地提交（6a2eab6），验收口径经用户确认（见“已答复”第 5 条）。
  - DAZ 端：导出模块 `daz/Scripts/DazBlenderBridge/dbb_export.js`，菜单脚本 `Send to Blender.dsa`（对话框选文件夹和要导出成形态键的形变，记住设置；别的脚本可传参跳过对话框）。G9 加一件衣服导出一次约 4–5 秒，大部分花在写 JSON（约 30 MB）。
  - Blender 端：扩展 `blender/dbb_bridge`（File > Import > Daz Exchange Package），导入同一包约 0.6 秒；`python -I tools/build_blender_ext.py --zip` 校验并打包通过。
  - 验收（G9 基础角色加 G9 Base Shirt，连同 G9 自带的睫毛、泪膜、眼球、口腔、眉毛 5 个跟随物体；Blender 5.2.3 和 5.3.0 结果相同，限值 0.001 cm）：顶点数全部一致；静止形状最大误差 4.4e-5 cm；5 个形变值为 1 时最大 4.4e-5 cm；3 个姿势下 138 根骨骼的头和末端点最大 5.6e-5 cm；DS 与 Blender 同一相机的截图并排存在 `work/daz-runs/<时间>-Export/`（不提交）。命令：`tests/daz/export_g9.dsa` 加 `tests/blender/check_g9.py`（见 `live-testing.md`）。
  - 摆姿势后的顶点差到 0.42 cm，主要因为 JCM 没导出（第 6 项）；DAZ 双四元数蒙皮和 Blender 保持体积蒙皮的差别没有单独量过。
  - 新发现：DAZ 的 auto-follow 投影形变在事件循环里才生成，导出前先 `processEvents()`，并把要导出的形变拨到 1 让 DAZ 生成后再拨回（跟随物体上会留下这些 auto-follow 形变，DAZ 自己拨滑块时也会加）。G9 载入时眼球有 ERC 驱动的 ±3° 会聚，连带眼睑矫正形变，静止形状按"骨骼通道原始值为 0"量，保留这部分。
  - 已知局限：修正形变不随姿势变（第 6 项）；材质只接基础通道（第 5 项），DAZ 临时目录里的分层贴图（如眼睛）导入时找不到会提示；Blended 蒙皮按双四元数近似；Geograft、隐藏面、挂在骨骼上的道具、`inherits_scale` 都还没处理。
