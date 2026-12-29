# Ferry 第 20 项：Blender 做的衣服：平滑与防穿插

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-10，6bf028e，面组提示 db27837）：验收 2 裙子一条按偏离接受（“已答复”第 29 条）。

## 20. Blender 做的衣服：平滑与防穿插

- 先探测：平滑在 Interactive Update 关着时是否进入 Ferry 读的几何（Diffeomorphic #98 的风险）。
- DAZ 端适配后按 DAZ 自带衣服的设置加平滑（开、Base Shape Matching、迭代 2、碰撞对象为所穿的人物、碰撞迭代 3），内容类型按衣服种类（`Follower/Wardrobe/...`）；Blender 导出选项：平滑开关、类型、迭代、是否与人物碰撞（默认同上），记住上次的选择。
- 面组：可选“保留 Blender 的面组”，默认关（开了在 DAZ 里点衣服不能选中骨骼）。
- 肚脐偏差：先做负向对照（`body_bs_Navel_HD3` 为 0 时适配），确认原因后写进已知局限；精确贴合（隐藏形变）只在用户要求时做。改正 `platform-facts.md` 里 G9 Base Shorts 的平滑记录。
- 验收：
  1. 合成：写出的衣服 `.duf` 有平滑修改器，各通道值和碰撞对象的结构与 DAZ 自带衣服相同（结构从 DAZ 自带文件重新只读核对），错一个值时测试变红；面组选项开时保留名字。
  2. 实测（独立实例，5.2、5.3）：现有上衣和裙子在静止和 3 个姿势（种子 12345）下，穿进身体超过 0.1 cm 的顶点比不加平滑时少，且比例不高于 DAZ 的 G9 Base Shirt 开平滑时（改前 pose3：上衣 10/352、裙子 5/544）；静止时与 Blender 原形的偏差不增加，或写明原因；新场景里载入衣服后碰撞对象是 G9。
  3. 肚脐负向对照的数字写进 `history.md`。

## 完成记录

- 第 20 项：已完成（2026-12-10，6bf028e 和面组提示的提交）；验收 2 裙子一条用户按偏离接受（plan.md“已答复”第 29 条）。探测（`probe_smoothing.dsa`，run 20261210-225218-Smooth）：G9 Base Shirt、Shorts 的平滑修改器开着（Base Shape Matching、迭代 2、碰撞 Genesis 9、碰撞 3 次、Interactive Update 关），改正了 `platform-facts.md` 里 Shorts“Enable Smoothing 0”的旧记录；
  Interactive Update 关时 `getCachedGeom` 是未平滑的形状，Iray 照样渲染平滑（关、开渲染一致，与不平滑差 358 个通道值）；Daz to Blender 的包从来不带 DAZ 的平滑。格式 0.12 的衣服记录加 `smoothing`、`face_groups`、`content_type`；Blender 导出对话框加对应选项；DAZ 端适配时 `setAddSmoothModifier`、按名字设通道、`setCollisionItem(人物)`，设内容类型，逐项回读不符就提示。
  验收（DS 6.26 独立实例 BxClothFig、BxClothFit，Blender 5.2、5.3；run 20261210-231226-ClothFig、20261210-231949-ClothFit）：
  - 1 合成（`test_schema.py`、`test_clothing_synth.py`）：默认值与 DAZ 自带衣服相同，选项写进清单，错的迭代次数、内容类型被拒；实测检查的负向对照（期望的迭代改成 3、内容类型改成 Pant、面组改成人物的）对应 4 项变红。DAZ 写出的平滑结构（`.duf` 里只有 Collision Item 通道）由 DAZ 自己存资产时写，重新载入后碰撞对象是新场景的 G9（两版各 72 项检查，71 项过）。
  - 2 实测：穿进身体超过 0.1 cm 的顶点，平滑后对平滑前：上衣 pose3 0/352 对 10，裙子 pose3 1/544 对 5，静止和 pose1、2 都是 0；G9 Base Shirt 平滑后四个状态都是 0。裙子那个顶点在大腿中部、深 3.75 cm（碰撞 10 次时 4.09 cm，换面组设置 4.04 cm）。静止时平滑把开口边缘往里拉（上衣 0.26 cm、裙子 0.24 cm），离边缘两圈以外不到 0.002 cm。
  - 3 肚脐负向对照：默认 Genesis 9 的 `body_bs_Navel_HD3` 是 1（另两个 Navel 形变是 0），调成 0 后适配，上衣偏差 0.161 → 0.00003 cm，裙子 0.058 → 0.000015 cm：0.16 cm 就是这个形变经投影带过来的，写进使用说明第 7 节。
  - 另测得：用 Dress Loose 投影模板时，保留 Blender 面组（`setTransferFaceGroups(false)`）在 DAZ 里变形不同（pose3 1.09 cm，pose1、2 0.16 cm，静止 0）；权重来自人物时不变（1e-5 cm 以下）。
  - 按用户答复：保留面组又用投影模板时，Blender 导出对话框显示提示，导出和 DAZ 载入各给一条警告（合成测试有负向对照；run 20261210-234129-ClothFit 里只有裙子收到，两版 72 项检查全过，裙子 pose3 那 1 个顶点按已接受的偏离计）。
