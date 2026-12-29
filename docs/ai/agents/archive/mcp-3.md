# mcp 第 3 项：AI to Blender 最小可用版

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Blender 扩展 `dazblender_mcp`：计时器轮询，后台模式 `-b --command dbmcp`；工具运行超过 5 秒时心跳线程写 presence。
- 规则（当时的 `protocol/SPEC.md`）：B1–B6
- 验收记录：`blender-runs/item3-20261205-221727`

## 3. AI to Blender 最小可用版

- 扩展：监听信箱、写 presence；工具：场景摘要、物体详情、视口截图、执行 Python（默认关）。
- 验收（Blender 5.2 和 5.3 各一次，`--factory-startup` 加临时配置）：经 MCP 调每个工具，结果与直接读 `bpy` 一致；执行 Python 关着时被拒绝；同时开两个 Blender 时能分别指定；Blender 没开时 MCP 调用在几秒内返回清楚的错误；测试全程没碰用户的 Blender 配置和正在运行的 Blender。
- 进展（2026-12-05）：已完成，验收全部通过。扩展没有装进用户真实的 Blender 配置，实测用的 Blender 都由测试自己启动（5.2.3 LTS、5.3），用户的 Blender 和 Blender Lab MCP 都没碰。
  - 实测验收：`python -I tests/blender/accept_item3.py`。window 段（5.2 和 5.3 同时开，带窗口，各用 `--factory-startup` 和临时 `BLENDER_USER_RESOURCES`）47 项全过，记录 `work/blender-runs/item3-20261205-221727/check.json`；background 段（`blender -b --command dbmcp`）5.3、5.2 各 8 项全过，记录 `item3-20261205-221815`、`item3-20261205-222207`。
    内容：每个工具的结果与场景脚本直接读 `bpy` 的一致（摘要的树顺序、文件、活动物体和选择、截断；物体详情的变换、修改器、约束、材质、形态键、自定义属性截断；按精确名、大小写唯一名找物体，歧义时列候选，不在本场景时说明）；截图 JPEG 和 PNG 尺寸正确，PNG 里视口背景（场景脚本涂成品红）占 80%；执行 Python 关着时被拒，用户在侧栏打开后返回值和打印、报错带行号和出错前的打印、`sys.exit()` 不会关掉 Blender、一次调用一步撤销；模态操作符期间报忙，结束后恢复；工具启动的渲染马上显示忙，渲染完恢复；
    两个 Blender 不指定时要求 `use_instance`，指定后分别调通；Blender 退出时删掉 presence 和收件箱，之后选过实例的客户端和新客户端都在几秒内得到清楚的错误；信箱无残留，用户的 Blender 配置文件夹前后不变，别的 Blender 进程（DazBlenderBridge 会话的无头检查）没动。
  - 实测发现并修好的问题：①渲染结束后 `RENDER_OT_render` 这个模态操作符要等下一次鼠标或键盘事件才退出，没人动鼠标时 Blender 一直显示忙（5.2 和 5.3 都会），改为不算只盯渲染、烘焙任务的模态操作符，任务本身仍算忙（SPEC.md B2）；②渲染窗口是临时 screen，带着它做上下文覆盖会报错，改为跳过临时窗口；③`ImBuf.planes` 只读，去掉了赋值；④后台模式下文件里仍有 screen，截图的 poll 失败，改为先查后台模式再报错。
  - 测试本身的问题：①带窗口的 Blender 退出时把 `quit.blend` 写进系统 `%TEMP%`，那是用户“恢复上次会话”用的文件，本轮前几次实测覆盖了它（最后一次 22:08）；驱动改为给每个测试 Blender 单独设 `TEMP`/`TMP`，之后 `quit.blend` 都写在本次记录文件夹里。②新配置首次启动的 Quick Setup 欢迎窗挡住了视口，截图检查却算通过；改为在测试配置里关掉欢迎窗，并解码 PNG 核对视口背景色（负向对照：灰色图占比 0）。
  - 开工时的记录：扩展 `blender/dazblender_mcp/`（`listen.py` 监听和忙碌判断，`tools.py` 工具，`__init__.py` 偏好、3D 视图侧栏 MCP 面板和开关），`tools/build_blender_ext.py` 把 `records.py`、`mailbox.py`、`pyrun.py` 拷进扩展，`--zip` 用 Blender 5.3 校验并打包。
    工具 `get_scene_summary`、`get_object_details`、`capture_viewport`、`run_blender_python`（默认关，3D 视图侧栏 > MCP > Allow AI Python (This Session)，只管本次会话），另有第 1 项的 `get_app_info`。规格新增 Blender 端规则 B1–B5；M13 补充“工具让程序变忙时先改写 presence 再回执”，Python 端信箱照此实现。单元测试 `tests/test_pyrun.py`、`tests/test_blender_ext.py`。
