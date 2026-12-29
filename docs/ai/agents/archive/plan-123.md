# 第 123 项：Blender 侧栏和提示（简8）（2026-12-29 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 提交 `9386fe9`。`importer.Report` 分 `warn` 和 `note`：说明进 `notes`，也仍在 `warnings` 里，所以 AI 工具看到的和以前一样；回给 DAZ 的只有警告（`spec/MAILBOX.md` M18）。导出端同样分（`dbb_export.js` 的 `note`，返回值里的 `notes`），`link.quietSend` 只看真正的警告，DAZ 的报告框分 “Warnings:”“Notes:” 两段。
- 最常见的一条 “… scale x follows a slider; its current value is used” 每次发送变形过的 Genesis 都有，以前每次都弹报告框，现在算说明。
- 用 Blender 自带翻译里没有的词：自带的翻译赢过扩展的（“Pose”“Shape”会变成别的叫法），所以写 “Daz Pose”“Body Shape”。`layout.panel()` 只能放在面板的根布局里。
- 测试：`tests/blender/test_sidebar_synth.py`（先红后绿）和共用的面板替身 `tests/blender/_layout.py`；`tests/daz_transfer.js` 32 例。

原来的范围和验收（从规划挪来）：

1. 主面板先是发送按钮，再是一行连接状态；开关只在关着时显示。
2. 面捕单独一个面板，引擎导出、限位、加控制骨架收进“人物”小节，两个都默认收起。
3. 提示收成“3 条说明”，能展开、能关掉，图标分清说明、警告和失败；无害的说明不再弹 DAZ 的报告框。
4. 导入对话框：“世界、相机、颜色”三个勾默认等于“场景里还没有 DAZ 的东西”，和一键发送一条规则；其余能事后改的折叠。
5. 菜单名改成看得懂的；“发到 DAZ”对送不了的东西变灰并说明原因。
6. 审查列的十几条提示补上“接下来怎么办”。
7. 中文一个东西一个叫法：姿势、体形、滑块、内容目录。

验收：Blender 生成数据测试查面板画出的内容和各条提示；`tests/test_language.py` 通过；在真的 Blender 窗口里截图看一遍。
