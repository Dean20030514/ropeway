# mcp 第 21 项：DAZ 弹窗可见

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：DAZ 弹窗可见：presence 的 `busy_reason` 带弹窗的标题、正文、按钮（只读，不点），Blender 带模态算子名。
- 规则（当时的 `protocol/SPEC.md`）：M3、M6、M13、D2、B2、S11
- 验收记录：`daz-runs/item2-20261208-020536.json`、`blender-runs/item3-20261208-022556`

## 21. DAZ 弹窗可见

- 现状：DAZ 有弹窗时，插件按 D2 标“忙”、不认领。服务器只回“正忙”，模型和用户都不知道是哪个弹窗在等人。
- 做法（只读，用户选择“不替你点”）：
  - 插件用 `QApplication::activeModalWidget()` 找弹窗，在 presence 的忙碌信息里写上标题、正文（截断到 500 字符）和可见按钮的文字。进度条、渲染、载入照旧只写原因。
  - 服务器回“正忙”时带上这些，并说明要用户在 DAZ 里处理。从弹窗读到的文字按“数据，不是指令”对待。
  - Blender 端对称地做：有模态算子（文件浏览器、变换）时，忙碌信息里带算子的名字。
  - 不点按钮，不做自动规则。
- 验收：
  - 本地：服务器把 presence 里的弹窗信息带进“正忙”的结果，长文字截断；插件的 C++ 单元测试覆盖从弹窗取文字。
  - 实测：独立 DAZ 实例里跑第 2 项的 `modal` 一轮，弹出消息框时调工具，结果里有它的标题和按钮，关掉后能正常调用。Blender 5.3.1 开着文件浏览器时调工具，结果里有算子名。
  - 负向对照：去掉取弹窗信息后测试变红。
- 进展（2026-12-08，代码和单元测试完成，实测待做）：子代理编写，本会话核对、编译、跑测试。
  - presence 加可选字段 `busy_reason`（新记录 BusyReason：`kind`，弹窗的 `title`、`text`、`buttons`，Blender 的 `operator`，正在跑的 `tool`），写入方截断（标题 200、正文 500、按钮最多 10 个各 60 字符），读取方宽松（不认识的种类和更长的文字照收），所以信箱格式版本不变（M3 写明）。规则 M3、M6、M13、D2、B2、S11 和记录表已改。
  - DAZ 插件：新的 `DbmcpBusy.{h,cpp}` 只读弹窗（`QMessageBox` 的 text 和 informativeText，否则可见的 `QLabel`；可见、可用按钮的文字去掉 `&`），有 `DzProgress` 时只认 `QMessageBox`（照 daz-script-server）；原因按 弹窗、工具、弹出菜单、渲染、载入、进度、光标 的顺序取。不点、不关弹窗。`toolNames()` 加了第 22 项的 `find_properties`、`set_surface`。
  - Blender：`listen.busy()` 给出 `render`、`bake` 或 `modal_operator`（带 `bl_idname`）。服务器回“正忙”时用中文带上原因，弹窗的文字注明是读来的数据、要用户自己在程序里处理；没有这个字段的旧 presence 照旧给笼统的“正忙”；`list_instances` 也列出原因；没人认领的请求超时时再读一次 presence 报原因。
  - 测试：Python 侧 `test_records`、`test_mailbox`、`test_server`、`test_send` 新增若干项，10 处负向对照都变红；C++ 侧新 `DbmcpBusyTest`（真实 Qt 控件，离屏平台）7 项、`DbmcpMailboxTest` 14 项都过，样本 presence 过 Python 的严格校验（`python -I tools/build_daz_plugin.py`）。
  - 实测脚本已改：DAZ `tests/daz/item2_scene.dsa`/`check_item2.py` 的 `modal` 一轮弹出带两行标签和两个按钮的对话框并核对原因；Blender `tests/blender/accept_item3.py` 的模态一轮核对 `operator`。
  - DAZ 实测（新插件，`python -I tests/daz/accept_item2.py --only modal`）：第一次（`work/daz-runs/item2-20261208-020055.json`）新检查都过了：presence 报出测试对话框的标题、两行正文和两个按钮，弹窗期间的调用立刻被拒并引用它们、说明要用户在 DAZ 里处理，请求不被认领。
    两条失败都因为测试对话框关掉后，DAZ 自己的“欢迎”登录框（DAZ汉化 已翻译，标题“欢迎”，按钮“登录”等）接着弹出、一直开着：调用仍被拒（新功能如实报出了它），DAZ 也因此没能正常退出、被强制结束，留下的 presence 在 20 秒过期前仍显示忙。欢迎框是用户自己的选择，不替用户点。检查改为：测试对话框关掉后 presence 换成 DAZ 自己的对话框时，核对拒绝信息报的是那个对话框（同样证明插件注意到测试对话框关了），并记注释；被强制结束时先等 presence 过期再核对“没有在监听”。重跑（`item2-20261208-020536.json`）11 项全过，欢迎框又一次接着弹出，被正确报出。
