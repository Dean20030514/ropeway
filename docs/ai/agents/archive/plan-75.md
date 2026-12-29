# 第 75 项：修互传和工具里的缺陷（修1）（2026-12-24 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 退回只有一份：Blender 的三条路都走新的 `blender/ropeway/rollback.py`（AI 工具原来自己的那份挪过去，补上三样它没有的：被接上衣服的那副骨架，编辑模式，撤销时间线外的选择）；DAZ 端是 `dbb_import.js` 的 `loadOrPutBack`，`Load from Blender` 的手选、待收和插件自动载入都用它。AI 工具 `load_from_blender` 编在 DLL 里，自己的那份退回没有动（第 76 项再看能不能合）。
- `Load from Blender` 因此是全有或全无：以前包里有一样载入不了，其余的照样留下。
- 量到的：DAZ 取消撤销块之后还留着合并进来的形变、自动跟随加到穿戴物上的同名形变、适配好的衣服、原地换掉的形变数据、视口相机和渲染尺寸；锁住撤销栈再逐样去掉，14,335 条场景指纹逐条相同，用户自己的上一步撤销还在（`platform-facts.md`“Daz: undo”）。
- 做的时候另外发现并修掉的两个缺陷：
  - AI 工具导入失败时，若选中的物体里有刚被删掉的，恢复选择会抛 `AttributeError`，用户的选择丢了，报错文字也不对（`view_layer.objects` 在 `batch_remove` 之后、视图层更新之前会列出 `None`）。
  - 当前时间不在第 0 帧时在 DAZ 里载入衣服，摆过姿势的骨骼（实测 20 根）各多一个关键帧：静止姿势那一步没有走导出器的“记下关键帧、用完放回”。
- 检查（退出码都是 0）：`cargo xtask check`；`tests/blender` 43 份合成测试在 5.2.6 和 5.3.1 上全过；`cargo xtask accept blender 5a`（带窗口，55 项，Genesis 9 真包：三条路失败后场景相同，再撤销退的是自己的上一步）；`cargo xtask accept blender 5c`；隔离 DAZ 四次：`tests/daz/failed_load.dsa`（15 项）、`undo_timeline.dsa`、`undo_clothing.dsa`（没有带 `--baseline`）、`link_alone.dsa`。改之前的红：两份新的 Blender 测试分别红 13 和 11 项，`failed_load.dsa` 用 `f005d11` 的脚本红 9 项。
- 没做到的：给已有人物补发姿势或滑块组的包，中途失败时那个人物可能只改了一部分（提示里照实说，返回 `FINISHED` 留下撤销步）；已经存进内容库的服装文件不删（提示里列出路径）。
- DAZ 端新文字（英文，给 `DAZ汉化`）：`Blender's warnings:`；`... and N more`（原有）；`Daz Studio could not load the package: … . The scene was put back.`（可能接 `, except …`、`The clothing files it saved stay: ….`）。原因里可能是 `there is nothing in it to load`。去掉了 `Daz Studio loaded nothing` 和 `loading failed: …`。
  `, except …` 后面列的是：`new objects`、`new morphs`、`the shape of morphs loaded before`、`the timeline`、`the viewport camera`、`the render size`、`the selection`。
- Blender 端新文字（对话框里“跳过了哪个形态键”、“... and N more”）还没有中文，第 79 项一起做。

原来的范围和验收（从规划挪来）：

已在 Blender 5.2.6、5.3.1 里复现（DAZ 弹窗那一半和 DAZ 端的退回还没有）。

1. Blender 的导入警告在 DAZ 的弹窗和 Blender 侧栏里都看得到（前 12 条，其余写条数）。
2. 选中 Rigify 控制骨架时，发回 DAZ 照样找得到人物。
3. 点中的是 DAZ 自带的形态键，或者不动任何顶点的键，默认跳过并在结果里说明，姿势照发；明确指名要导出它时照旧拒绝。
4. 导出对话框不再带着上一个人物的形态键、姿势名、文件夹和帧范围；其他选项照旧记住。
5. 导入中途失败，两边都退回原样：Blender 的三条路（一键、导入对话框、AI 工具）共用一份退回；衣服接到已有人物上失败时，那个人物的骨骼和限制也退回；DAZ 的 `Load from Blender` 失败时场景、时间轴、相机和渲染设置退回。退不干净时如实说。
6. 第一个窗口没有 3D 视图时用别的窗口的（两份实现合成一份）。
7. `set_material` 给共用网格的几个物体只加一个槽。

验收：上面每条一个测试，改之前红、改之后绿；坏包导入后，物体、网格、骨架、材质、集合、世界和选择与导入前逐项相同，再按一次撤销，退的是用户自己的上一步；隔离 DAZ 一次：弹窗里有 Blender 的警告，载入坏包后场景指纹不变。
