# mcp 第 31 项：Blender 做的衣服送回 DAZ 时可选平滑、面组和内容类型

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：`export_to_daz` 加 `smoothing`、`face_groups`、`content_type`（Ferry 0.4.0 的衣服选项，按 `plan_clothing` 的签名探测）；`load_from_blender` 的衣服行带读回的平滑和内容类型（`17d8ada`）。
- 规则（当时的 `protocol/SPEC.md`）：B14、D12
- 验收记录：`blender-runs/item5b-20261211-101406`、`daz-runs/item5b-20261211-101501.json`

## 31. Blender 做的衣服送回 DAZ 时可选平滑、面组和内容类型（2026-12-11 起草，同日确认；同日完成）

- 来由：Ferry `6bf028e`（它的第 20 项，交换格式 0.12）起，Blender 做的衣服送回 DAZ 时默认加 DAZ 的网格平滑（Base Shape Matching、2 次迭代、和人物碰撞、碰撞 3 次），还能选保留 Blender 的面组、设内容类型（Follower/Wardrobe…）；清单里不写这几项时照旧载入。本项目的 `export_to_daz`、`send_to_daz` 不暴露这些选项，只能用 Ferry 的默认值。用户 12-11 选“排进规划，29 之后做”。
- 做法：`export_to_daz`（和 `send_to_daz` 的导出那一步）加可选参数：平滑（开关，以及 Ferry 允许的类型、迭代次数、碰撞、碰撞迭代）、面组（人物的或 Blender 的）、内容类型，传给 Ferry 写进清单；Ferry 不认得这些选项（交换格式 0.12 以前）时拒绝并提示装新版 Ferry。`load_from_blender` 的结果带上 DAZ 端读回的平滑设置。参数怎么分（一个对象还是几个平铺参数）和选项名，开工时读 Ferry 的 `format/SPEC.md` 和 `plan_clothing` 再定；参数说明要在工具定义的预算内。
- 验收：单元测试和负向对照（选项写进清单、旧 Ferry 被拒）；第 5b 项验收在 5.2.5、5.3.1 上加“关平滑”和“保留 Blender 面组”两组；规格（B14、D12）和更新日志同步。
- 2026-12-11 调研后补（调研第二十三节“Ferry 的本地接口”）：Ferry 的 `plan_clothing(..., smoothing=DEFAULT_SMOOTHING, face_groups="figure", content_type="Follower/Wardrobe")`，`smoothing` 是 `{type, iterations, collide, collision_iterations}` 或 `None`（不加平滑）；版本号仍是 0.3.0，按 `plan_clothing` 的签名里有没有 `smoothing` 探测，不按版本。DAZ 端 `clothing[]` 的结果多 `smoothing`、`content_type`，接进 `clothingRow`。用户 12-11 选了本轮做（草稿随第 32–38 项一起确认）。
- 进度（2026-12-11）：
  - 参数：`export_to_daz` 加三个平铺参数（`send_to_daz` 的 `export` 照用）。`smoothing` 是布尔或对象：`true`（默认）用 Ferry 的默认平滑，`false` 不加，对象（`type`、`iterations`、`collide`、`collision_iterations`）只改给出的几项、其余取 `plan_clothing` 签名里的默认值；`face_groups` 是 `figure`/`blender`；
    `content_type` 限定以 `Follower/Wardrobe` 开头（细的格式由 Ferry 校验，报错原样转给模型）。只有给了的才传给 `plan_clothing`，不给时照旧用 Ferry 自己的默认值；`plan_clothing` 签名里没有给出的选项时报 `failed`，提示装 Ferry 0.4.0 或更新（和相机、灯光的提示一致；Ferry 的插件版本号还写着 0.3.0，格式已是 0.12）。导出结果里衣服那一行带上清单里的这三项；
    `load_from_blender` 的衣服行带上 Ferry 读回的平滑（启用、类型、迭代、碰撞对象、碰撞迭代、交互更新）和内容类型，旧 Ferry 不给就不列。和原文的出入：原文写“保留 Blender 的面组”，Ferry 实际保留的是衣服自己的一个面组（以对象名命名，Blender 4.0 起没有面映射），工具说明、规格和更新日志按实际写。
  - 测试：`test_blender_ext.test_clothing_options`（新旧两种 `plan_clothing` 签名、平滑的合并、结果行），参数检查的好坏例子，和 Ferry `schema.py` 的平滑类型、面组列表对照；`test_daz_tools` 的 `load_from_blender` 加新旧两种 Ferry 的衣服结果。负向对照 10 处（旧 Ferry 不拒绝、`false` 不传 `None`、对象替换默认值、改动 Ferry 的默认值、导出不传选项、结果行不带、人物导出也收这些选项、DAZ 行不带平滑、总带内容类型、丢掉碰撞对象）都变红。工具定义：Blender `tools/list` 22,535 → 23,382 字符（模型读到的 18,952 → 19,799），预算按待答问题 X 的答复提到 23,390 和 19,800。
  - 规格 B14、D12，更新日志同步。第 5b 项验收加“衣服选项”组：Blender 端再导出两次（关平滑；保留自己的面组、内容类型 `Follower/Wardrobe/Shirt`、平滑迭代 4 次），和 Ferry 的 `plan_clothing` 同参数的结果逐文件比对，超范围的选项被拒且不写文件；DAZ 端载入这两个包，核对读回的平滑、内容类型和面组，默认那个包也核对 Ferry 的默认平滑。
  - 实测（2026-12-11，Ferry 用它最新提交 `235f91a` 的 `git archive` 快照 `work\bridge-235f91a`，它的工作区有别的会话没提交的改动）：Blender 端 `work\blender-runs\item5b-20261211-101406` 59 项全过（5.2.5、5.3.1）；
    DAZ 端 `work\daz-runs\item5b-20261211-101501.json` 32 项全过（隔离实例 McItem5b，插件 `ACE111A4` 加 `--repo-scripts`，`--only main`：`missing` 那次和本项无关，没重跑）。默认的衣服读回 Base Shape Matching、迭代 2、碰撞对象 Genesis 9、碰撞迭代 3、内容类型 `Follower/Wardrobe`；关平滑的读回 `null`，面组是 `McTop`、`spine1`–`spine3`（Transfer Utility 换上了人物的区域）；
    保留面组的只有 `McTop` 一个面组、迭代 4、内容类型 `Follower/Wardrobe/Shirt`。前一次 Blender 端（`item5b-20261211-101248`）没先编译 `dbmcp.exe`，服务器还是旧的工具定义、不认 `smoothing`，作废。
