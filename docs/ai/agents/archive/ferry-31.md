# Ferry 第 31 项：Geograft 形变跟随宿主

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-18，4923598），没有偏离：载入后移植物的形变跟着宿主走，不再叠成双倍。实测数字在 `history.md`。

## 31. Geograft 形变跟随宿主

- 来源：候选第 9 条（第 8 项的已知局限；论坛、GitHub 各 4）。
- 范围：做法 A。`dbb_import.js`（DAZ Script，调 DAZ 的接口）载入时，移植物上的形变若 `getFollowProperty()` 指向宿主的同名形变，就把移植物自己的值设成 0，由 DAZ 的 auto-follow 跟随宿主；其余照旧，不改交换格式。原因（调研第 17 节）：auto-follow 是加法，现在载入器把移植物自己的值也设成包里的值，值 0.5 时可能叠成双倍。
- 2026-12-17 改做法（用户批准，“已答复”第 49 条；调研第 18 节）：先设宿主、`processEvents()`，再把移植物形变的原始值设成“原始值 + 目标值 − `getValue()`”（`dbb_import.js` 对骨骼通道已这样做）；只有 auto-follow 时就是上面的设 0，另外覆盖跟随的“重定向”模式（`FollowRedirect`）和经 ERC 驱动两边的预设。实测先探每个移植物的 `getFollowMode()`，形变的 `getFollowValue`、`isDynamicallyAutoFollow`、`getAutoFollowTargetUri`、控制器数，以及 `getValue()` 包不包括跟随值。
- 验收：
  1. 独立 DAZ 实例里宿主的值取 1、0.5、0.25、0，移植物的跟随值等于宿主的值（不叠加；值 1 可能被限位夹住，以 0.25、0.5 为准）；存进临时内容目录再载入，结果相同。
  2. 负向对照：现在的载入器在 0.5 时叠成双倍；`setCanAutoFollow(false)` 时不跟随。
  3. 只用 DAZ 自带的 G9 移植物（只读）。
- 代价：改动小；要一次独立 DAZ 实例的实测。
- 已完成（2026-12-18），没有偏离：`dbb_import.js` 先给包里所有形变设值、settle，再给跟随别的属性的形变（`getFollowProperty()` 非空）设“显示值等于包里的值”的自身值（`showValue`，临时关掉限位，同 `applyPose` 的 `setShown`）；不改交换格式，`loadPackage` 结果的键不变。实测（隔离 DAZ，`tests/daz/graft_follow.dsa`，DAZ 里自检，命令见 `acceptance-commands.md`；样本按第 8.1 项重新生成：`export_graft.dsa`，再用 Blender 5.2、5.3 跑 `export_graft_to_daz.py`，共 4 个包）：
  - 探到的（写进 `platform-facts.md` “Daz: geografts”）：`getValue()` 包括跟随值，= 自身值 + `getFollowValue()`（宿主值减默认值），再夹到 0–1；`pointersAreEqual(跟随的属性, 宿主的形变)` 为真；移植物人物的 `getFollowModeControl()` 是 0（“Redirect Transforms”）；`getScaledFollowValue()` 要参数，没用。
  - 改前（基线，同一脚本）：值 1、0 通过（1 被限位盖住），0.5 时移植物显示 1、多移 0.2 cm，0.25 时显示 0.5；载入后宿主改成 0.25，移植物显示 0.75；存盘再开移植物仍是 1。
  - 改后 48 项全过：值 1、0.5、0.25、0 时两边都显示该值、各按自己的增量移动（误差 ≤ 0.00004 cm），移植物自身值都是 0；载入后宿主改值移植物跟着变；4 个包都在 0.5 时存成场景、清空后再开，值和形状不变（≤ 0.00005 cm）。负向对照：把移植物自身值设成包里的值（改前的做法）时 0.5 叠成 1、不跟随；关掉 `canAutoFollow` 时不跟随：两项检查都变红。
  - 回归：第 8.1 项回传验收（`load_graft.dsa` + `check_load_graft.py`）全过，焊接网格误差 0.00004 cm；宿主设 0 时移植物现在回到 0（改前停在 1）。只动 G9 自身形变的验收（第 4 项等）没有重跑：根人物的形变没有跟随链接，不走新分支。
  - 和验收原文的出入：场景存在运行文件夹里（形变文件在 Blender 写的临时内容目录），不是存进内容目录。
  - 顺带发现的旧问题（不在本项，没改）：同一形态键第二次发送时载入器替换增量，之后 DAZ 把这个形变的 `assetUri` 改成 `#名字`，第三次发送被拒（“already a morph …; rename the shape key”）；包的内容目录在 DAZ 里登记过时，人物载入就带上这个形变，第二次发送就被拒。实测记录在 `graft_follow.dsa` 的 info `resend_*` 和 `platform-facts.md`。
