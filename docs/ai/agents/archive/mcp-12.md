# mcp 第 12 项：常用流程一句话

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：`send_to_blender`、`send_to_daz`：一次调用做完导出和导入。
- 规则（当时的 `protocol/SPEC.md`）：S18
- 验收记录：`daz-runs/item12-20261207-095933.json`

## 12. 常用流程一句话（已确认，2026-12-07 完成）

- 现状：在 DAZ 和 Blender 之间送一次东西要调用两次：`export_to_blender` 再 `import_daz_package`，反方向是 `export_to_daz` 再 `load_from_blender`。模型要自己把清单路径从一边抄到另一边。
- 做法（形式：合并工具，用户选择，见“已答复”）：
  - DAZ 服务器加 `send_to_blender`：先在 DAZ 里导出，再让 Blender 导入，一次调用完成。
    - 参数分 `export` 和 `import` 两组，原样交给两个现有工具，按它们的参数定义校验，说明里不再重复一遍。
    - `blender_pid` 可选，只开着一个 Blender 时不用给。
  - Blender 服务器加 `send_to_daz`：先 `export_to_daz`，再 `load_from_blender`，同样分两组，`daz_pid` 可选。
  - 共同规则：
    - 服务器自己经信箱找另一边的实例。两步各是各自程序里的一步撤销，和分开调用时一样。
    - 第一步失败时不发第二步。第二步失败时，结果写明交换包在哪、怎么单独重试。
    - 超过 50 秒时按第 11 项转后台。
- 验收：
  - 本地：假的 DAZ 和假的 Blender 同时在信箱上。
    - 两步发出的请求和分开调用时逐字相同。
    - 以下情况都报清楚：另一边没开、开了好几个、第一步失败、第二步失败。
    - 有负向对照。
  - 实测：独立 DAZ 实例加 Blender 5.3（临时配置）。
    - G9 加一件衣服，一次调用送到 Blender，建出的物体和第 5a 项分两步送时相同。
    - 再从 Blender 一次调用送回一个形态键，DAZ 里的形变值一致。
- 代价：只改服务器，DAZ 插件和 Blender 扩展都不用改。
- 进展（2026-12-07，完成）：
  - 实现：规则 S18（`protocol/SPEC.md`）。两个工具在服务器里跑，和别的调用一样超过 50 秒转后台。实现细节：
    - `export` 组按第一个工具的参数定义校验，问题写成 `export.<参数>`；`import` 组用第二个工具的参数定义，去掉 `manifest`（服务器从第一步结果填上）。
    - 先查另一边：没开、开了好几个却没给 pid、给的 pid 不在监听、正忙、插件里没有第二个工具，都在第一步之前拒绝，什么都不导出。
    - 结果是 `{export, import, blender_pid 或 daz_pid}`，`export` 里去掉“再去另一边导入”的提示。
    - 第二步失败时写明交换包的位置，以及怎么用另一边服务器的工具单独重试。
  - 本地：`tests/test_send.py` 8 项：两个方向发出的请求都和分开调用逐字相同；先查另一边；另一边正忙或插件太旧；参数校验；某一步失败；导出结果没有清单；超时转后台。负向对照三处都变红：去掉先查另一边、去掉 `export` 组校验、让服务器不转后台。
  - 实测（`tests/daz/accept_item12.py`：独立实例 McItem12，加 Blender 5.3.0 临时配置；记录 `work/daz-runs/item12-20261207-095933.json`）33 项全过：
    - 分两步送：`export_to_blender` 19.1 秒，`import_daz_package` 2.3 秒。在 Blender 里撤销一步复原后，`send_to_blender` 一次送 19.3 秒。两种送法的两步结果逐项相同（包里 7 个对象，Blender 建出 8 个物体，集合 Genesis 9），Blender 场景状态也相同；DAZ 场景和撤销记录都没变。
    - 在 Blender 里给 Genesis 9 Mesh 加形态键 McBelly，值 0.7，`send_to_daz` 一次送 0.7 秒。DAZ 里 Genesis 9 上的形变值是 0.7，载入是一步撤销；Blender 场景没变。
    - 用户的 Blender 配置和系统临时文件夹里的 quit.blend 都没变。实例用完已删，真实配置未变。
    - 两次一次送都不到 50 秒，转后台只在本地测试里验证过。
