# mcp 第 33 项：跟进 Ferry 的身材滑块

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：跟进 Ferry 的身材滑块（它的 21.1、21.2c）：`export_to_blender` 的 `sliders` 认身材组（`/Actor/...`，`"all"` 不含，Ferry 没有 `shapeGroups` 时报要 0.4.0）；`load_from_blender` 加 `shape` 开关和 `shapes` 行；Blender 端写包后调 `shape_sent`。验收改成只拨滑块时姿势更新被拒、应用身材后接受（用户确认）（`9a36ff3`）。
- 规则（当时的 `protocol/SPEC.md`）：D11、D12、B14
- 验收记录：`daz-runs/item33-20261216-215135.json`、`item33-20261216-215254.json`

## 33. 跟进 Ferry 的身材滑块

- 现状：Ferry `6b6ae58`（它的 21.1）起 `shapeGroups(nodes)` 列出身材组（`[{key, count, morphs, bytes, helpers}]`，键形如 `/Actor/Head/Face`），它们的键和表情滑块组一样放进 `exportPackage` 的 `sliders`；`sliderGroups` 不再含它们。本项目 `export_to_blender` 的 `sliders` 只按 `sliderGroups` 核对（`dbmcp_tools.dsa` 的 `sliderKeys`），身材组的键现在会被拒。
- 做法：有 `shapeGroups` 时 `sliders` 也认身材组的键（写法照现在表情滑块组的，开工时核对两种键不会撞）；`"all"` 不含身材组（每组让包大约一半、导入慢约 4 倍，Ferry 自己默认不勾），要身材组得逐个写；`update: "sliders"` 带身材组时事先拒绝并说明（现在报的是“没有导出东西”）。模型从哪里知道有哪些身材组，照现在表情滑块组的告诉方式做。Ferry 没有 `shapeGroups` 时，身材组键报“要更新的 Ferry”。
- 验收：DAZ 工具脚本的 Node 测试（`tests/daz_stub.js` 加 `shapeGroups`）和负向对照；规格 D11、工具说明同步；隔离实测：G9 带一个身材组发到 Blender 5.2.6、5.3.1，导入后拨这个滑块网格跟着变。（2026-12-16 改：5.2.5 改成 5.2.6，随第 39 项。）
- 范围扩大（2026-12-11，用户在对话里选“并进第 33 项”）：Ferry 的会话通知，它的 21.2c（`372cfca`，本地 main 未推送，交换格式仍是 0.12，和它本轮未发布的同一次升级合并）改了本项目直接调用的接口，反方向（Blender 送回 DAZ）也要跟进。原因：12-20 的发布已经要求 Ferry 0.4.0（第 31 项），21.2c 若也进 0.4.0，不跟进的话用 0.4.0 从 Blender 送回 DAZ 会出两个问题：下次导出重发身材，DAZ 发回的姿势更新因“身材不同”被拒。
  Ferry 会话同日答复：按它的规划（它的用户 12-11 确认），21.2c 进 0.4.0，之后是它的第 24 项（0.4.0 发布准备），计划 12-20 推送日发布；都要等 21.2 实机验收通过、它的用户逐步确认，21.2c 撤出 0.4.0 或发布日期变了会再通知。它确认了下面的核对：`shape_sent` 从 0.4.0 才有，按 `hasattr` 判断着调；不调时下次导出重发身材预设，用户在 Blender 里应用过身材时 DAZ 发回的姿势更新还会被拒（报错说明原因）；DAZ 端不传 `shape` 时 `loadPackage` 默认载入身材，`shapes` 只是多出的信息。它的实机验收（隔离 DAZ、Blender 5.2/5.3）12-11 在跑。
  - 现状（12-11 只读核对）：骨架的身材滑块和 DAZ 已知的身材不同时，Ferry 的 `plan_export` 对任何带骨架的导出都多写一个身材预设 `<content_dir>/People/<人物 label>/Shapes/<author>/<label> shape.duf`，manifest 在姿势之前加一项 `type: "shape"`（`target_geometry_url`、`value` 为 null），`report["shape"] = {sliders, sent, warnings}`。
    `bridge.py` 的 `export_to_daz` 自己调 `plan_export` 再 `write_export`（先查目标文件再写），没调 Ferry 新的 `exporter.shape_sent(obj, report)`；身材文件在 content_dir 下，已自动进“已存在要 `replace`”的检查；Blender 端没按 `type` 列白名单；`slider_values`、`set_daz_shape` 本项目没用到。DAZ 端 `load_from_blender` 的 `LOAD_KINDS` 没有 `shape`，身材资产照样交给 `loadPackage` 按它的默认值载入，但结果不列身材，也没有开关。
  - 做法：Blender 端 `write_export` 成功后，Ferry 有 `shape_sent` 就调（照第 31 项按函数是否存在判断，旧版不调），`report["shape"]["warnings"]` 并进结果的 warnings，结果加 `shape`（写入的滑块数、发出的滑块）。DAZ 端 `load_from_blender` 加 `shape` 开关（默认 true，`LOAD_KINDS` 加 `shape`，交给 `loadPackage`），结果加 `shapes` 行（`name`、`figure`、`channels`、`sliders`、`changed`、`unlocked`，旧版 Ferry 的结果没有就不列），“没有可载入的”提示带上身材。规格 B14、D12，工具说明同步；工具定义预算按实测提高。
  - 验收：`test_blender_ext` 覆盖有、无 `shape_sent` 两种 Ferry 和警告合并；`test_daz_tools` 覆盖 `shapes` 行和 `shape: false`；负向对照（去掉 `shape_sent` 调用、去掉 `shape` 过滤）测试变红。实测用 Ferry 含 21.2c 的最新提交的 `git archive` 快照：Blender 5.2.5、5.3.1 导入 G9 后拨身材滑块再 `export_to_daz`，包里有身材资产，再导一次不重发；隔离 DAZ 里 `load_from_blender` 载入身材并列出，之后 `send_to_blender` 带 `update: "pose"` 不被拒。
  - 2026-12-16 加（调研第二十四节，随第 39–44 项确认）：Blender 改用 5.2.6；再送一次时只拨另一个身材滑块、把第一个归零，DAZ 里第一个读回 0（Diffeomorphic 的导出默认写零值，不写的话预设清不掉它）；结果里列出 Ferry 报的锁住或被夹住的控制（`unlocked`、`changed`）。DAZ 读回的值和 Blender 不符时先报给 Ferry 的会话，不在本项目里绕。
- 进展（2026-12-16）：完成（`9a36ff3`）；验收补的一步用户同日确认（“已答复（2026-12-16，本轮选题）”）。
  - 改动：`sliderKeys` 认身材组的键（`/Actor/...`，开头的 `/` 可省；带 `/` 写时先找身材组，表情滑块组 `/Pose Controls/Actor/...` 去掉前缀后同名也不会撞），`"all"` 不含；只在要身材组或要列出可用组时才调 `shapeGroups`（它要量每个身材键）；不认识的组名的报错把身材组也列出来，模型由此知道有哪些；Ferry 没有 `shapeGroups` 时报“要 Ferry 0.4.0”；`update: "sliders"` 带身材组事先拒绝。
    `load_from_blender` 加 `shape` 开关，结果在 `poses` 前加 `shapes` 行。Blender 端 `shape_sent`：`write_export` 之后有就调，没有或调失败给警告（下次导出会重发），结果加 `shape`。规格 D11、D12、B14，四个工具的说明；预算 DAZ 20,250/16,800、Blender 23,500/19,920（实测 20,244/16,793、23,495/19,912）；工具清单变了，parity 金样从 exe 重录（只差说明和 `shape` 参数）。
  - 测试：`test_daz_tools` 39 项、`test_blender_ext` 29 项等全过；负向对照 9 处改动（去掉身材组查找、去掉 `update` 拒绝、`"all"` 混入身材组、不把 `shape` 交给载入器、`LOAD_KINDS` 去掉 `shape`、旧版载入器也列 `shapes`、不调 `shape_sent`、丢掉身材警告、结果不带 `shape`）在绿的基线上全部变红。
  - 实测（Ferry `e410500` 的 `git archive` 快照 `work/bridge-e410500`，安装的插件 ACE111A4 加 `-RepoScripts`）：`python -I tests/daz/accept_item33.py --bridge work/bridge-e410500 --blender 5.3|5.2 --repo-scripts`，5.3.1、5.2.6 各 39 项全过（`daz-runs/item33-20261216-215135.json`、`item33-20261216-215254.json`，各约 70 秒）。
    G9 有 17 个身材组；带 `/Actor/People/Feminine` 发到 Blender，5 个身材滑块拨到 1 网格最多移动 2.2–11.4 cm；拨一个（5.3 是 Kat，5.2 是 Amala）送回，包里身材预设在姿势之前，DAZ 读回 1，`shapes` 行 `channels 5, sliders 5, changed 0, unlocked 0`；再导一次不重发；第二次把第一个归零、拨另一个，DAZ 读回 0 和 1。
  - 和原验收的出入（2026-12-16 用户确认）：原文写“载入身材之后 `send_to_blender` 带 `update: "pose"` 不被拒”。实测只拨滑块、没在 Blender 里“应用身材”时，Ferry 有意拒绝（它自己的验收 `pose_at_shape_sent_refused`；上面 12-11 记的 Ferry 答复也是按“应用过身材”说的），报错原话说明要先应用；本项目把原因原样转给模型、Blender 不变。检查改成两种都测：只拨时被拒且原因清楚，应用身材（Ferry 的 `dbb_apply_shape`）之后同样的姿势更新被接受（143 根骨骼）。
  - 第 16 项记的问题（真实环境的开发版在 Blender 里应用身材后送回 DAZ）这次修好；装进真实环境等第 34 项做完一起装，到时再问（用户 2026-12-16 选“34 做完一起装”）。第 34 项做完后用户同意（“装”），12-16 装好，见上面的“真实环境”。
