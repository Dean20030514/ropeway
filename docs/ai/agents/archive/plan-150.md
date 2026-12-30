# 第 150 项：DAZ 对话框里少三个勾（简15）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做法和结果：

- 对话框（`daz/scripts/dbb_dialog.js`）去掉「Export every camera in the scene」「Export every light in the scene」「Use this scene's lighting, exposure and camera in Blender」。「Advanced options」括号里不再写相机和灯光。
- 要带场景里全部灯光、相机，或者要 Blender 换成这里的环境、曝光、相机和渲染尺寸，就勾「Same picture in Blender」；只要其中几个，在 DAZ 里选中再送（可以多选，相机和灯光单独送也行）。
- 以前记住的 `allCameras`、`allLights` 不再读、也不再写：一键发送只带选中的，“高级”不再因为它们自动展开。注册表里留着的旧值不起作用，不去删。
- 什么都没选时：对话框照旧能开（可以勾 Same picture，包写到 `Scene`）；一键发送一律请你先选。以前勾着“每台相机”时，一键在什么都没选时也会发。
- `along(options)` 不再要 `dbb`；导出模块、`Send to Blender.dsa` 给别的脚本用的 `allCameras`、`allLights`、`replaceLook` 和 AI 工具的 `all_cameras`、`all_lights` 不变。

检查：

- `tests/daz_transfer.js`：改了一例、加了一例（什么都没选），两例对改之前的脚本是红的。
- `accept link-camera` 仍是四轮，改成“选中什么就送什么”：一台相机、两台、一盏灯、两盏，存着旧设置（两项都是“开”），退出码 0。原来的后两轮靠那两个勾，已经没有了。
- 隔离 DAZ：`send_dialog.dsa`、`send_dialog_shown.dsa`、`same_picture.dsa`、`drape_g9.dsa` 退出码都是 0。

原来的范围和验收（从规划挪来）：

去掉「每台相机」「每盏灯」「用这个场景的光、曝光和相机」，用「Same picture in Blender」或先选中再送；以前记住的这三项设置不再起作用。AI 工具的 `all_cameras`、`all_lights` 不变。

验收：`tests\daz_transfer.js`、对话框的隔离实测、`accept link-camera` 剩下的几轮过；说明书跟着改。
