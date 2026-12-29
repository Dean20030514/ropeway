# 调研第二部分第十六节：补充调研（2026-12-06 第八轮，第 5b 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：两路并行，只读。一路读本机 DazBlenderBridge 的 Blender→DAZ 代码（`2026-12-06` 的 `6e2ec47`，工作区干净）；另一路查 GitHub（`gh search`、`gh api`）、Daz 文档和论坛、BlenderArtists、Diffeomorphic 的 GitHub 仓库。X 和 Reddit 只用网页搜索（`site:x.com`、`site:reddit.com` 加 daz blender morph 等词），都没有收录到内容，没打开 x.com。标 [摘要] 的只看了搜索摘要。

**Bridge 的入口（本项调用的）**

- Blender 端（扩展 `dbb_bridge`）：
  - `exporter.export_to_daz(context, obj, content_dir, package_dir, **options)`：`plan_export` 加 `write_export`。
    - 形变写到 `<内容目录>/data/<人物的文件夹>/Morphs/<作者>/<名字>.dsf`，姿势写到 `People/<标签>/Poses/<作者>/<名字>.duf`，贴图写到 `Runtime/Textures/<作者>/<标签>/<名字>_<材质>_<时间>.png`。作者默认 `DazBlenderBridge`。
    - 交换包只有清单，方向 `blender_to_daz`，格式 0.9。
    - 写之前先校验整个包。要拒绝的情况：
      - 内容目录不存在，或交换包放在内容目录里；
      - 顶点数或面的顺序变了（会提示是不是应用了细分）；
      - 开着 Dynamic Topology；
      - 形态键不存在或是 Basis，两个形态键变成同一个名字，形态键没有移动任何顶点；
      - 名字已是 DAZ 自带的形变；
      - 送姿势但没有骨架；
      - 什么都没选。
    - 同名的形变或姿势文件不查、直接覆盖（Bridge 的按钮反复送同一个形态键时靠这个）。
  - `clothing.export_clothing(context, obj, figure, content_dir, package_dir, projection, save_asset)`：`plan_clothing` 加 `write_export`。
    - 只收 Blender 里做的网格；人物要在静止姿势，网格偏离超过 0.01 cm 就拒绝。
    - 衣服网格写进交换包的 `clothing/` 文件夹。`saved_path` 指向内容目录里的 `People/<标签>/Clothing/<作者>/<名字>.duf`，已存在时只给一条警告。
  - 烘焙：2048² 实测 4.3 秒（Bridge 规划 8.3），贴图尺寸只能是 512、1024、2048、4096。
  - Bridge 自己的操作符都不带撤销标志；函数本身也不推撤销步，烘焙时临时改的东西事后还原。
- DAZ 端：`dbb_import.js` 的 `loadPackage({manifest, figure, morphs, pose, maps, clothing})`，按形变、姿势、置换贴图、衣服的顺序载入。
  - 不弹任何对话框：Transfer Utility 设了 `setSilentImporters`；没用 Morph Loader；存衣服资产用 `DzNodeSupportAssetFilter`，并设了 `RunSilent`。
  - 自身不记撤销；选中状态事后还原。
  - 单个资产失败时记进 `warnings`，`ok` 为 false，其余照常载入。
  - 读清单（`readManifest`）时要求格式版本等于 0.9、方向是 `blender_to_daz`，不符就抛错。
  - 衣服存到 `data/<作者>/Clothing/<名字>/` 和 `saved_path`，已存在的照样覆盖。
  - 形变已在人物上、而且就是同一个文件时，原地换掉增量，不新建形变。
  - 内容目录没映射时，形变按文件 URL 载入，下次打开场景就没了，并给一条警告。
  - 实测耗时：形变 0.2–0.4 秒，姿势 0.25–0.5 秒，一件衣服（含 Transfer Utility 和存资产）约 0.3 秒。

**现成做法**

- 没找到任何 MCP 或 AI 工具做 Blender→DAZ。新出现的 `DRincs-Productions/daz-mcp`（12-04 有推送）建在 daz-mcp-server 之上，没有 Blender 方向。`jfmherokiller/blender-daz-exporter`（2026-08）从 Blender 直接写 `.duf`，面向自制骨架，不针对 Genesis。
- daz-mcp-server（bluemoonfoundry，12-03 后无提交）用 DAZ Script 走 Morph Loader Pro 和存资产，踩过的坑如下（[morph.py](https://github.com/bluemoonfoundry/daz-mcp-server/blob/main/src/daz_mcp_server/tools/morph.py)、[_registry.py](https://github.com/bluemoonfoundry/daz-mcp-server/blob/main/src/daz_mcp_server/_registry.py)，2026-12-02）：
  - 名字重了会弹出阻塞的改名框，`RunSilent` 和覆盖模式都管不住，只能事先避开重名。
  - 存形变资产时，节点不是从已存的 `.dsf` 来的，就会弹出“Resource Error”模态框。
  - 同名 `.dsf` 直接覆盖。
  - 各个保存过滤器的 `RunSilent` 类型不一样（布尔、字符串 "yes"、整数 1）。
  - Bridge 直接写 `.dsf`，不走 Morph Loader，这些坑都碰不到。
- daz-script-server 2.20.0（12-05、12-06）新增“查看和回答阻塞对话框”的接口，可以给本项目以后处理模态框作参考。
- DS6 更新日志：6.26.2026.29621 修了“重新载入时，自动载入的附加形变顶掉同名的 Auto-Fit 形变”，所以形变名还要避开附加形变的名字。同一版加了 Auto-Fit 的“Fit Only”，Auto-Fit 自成一步撤销。没有 Transfer Utility 的条目（[change log](https://docs.daz3d.com/_export/xhtml/public/software/dazstudio/6/change_log)）。
- Diffeomorphic：它的骨架有非零的静止旋转（hip −90° 等），Bridge 的骨架没有，姿势换算要知道骨架是谁建的（[#99](https://github.com/Diffeomorphic/import_daz/issues/99)，2026-09-23）。本项只收 Bridge 导入的物体，Bridge 已按此拒收。它在 Bitbucket 上的旧 issue 已打不开（[#122](https://github.com/Diffeomorphic/import_daz/issues/122)，2026-11-04），上一轮引用的 #374 也一样。

**常见故障（工具结果里该报出的）**

- 形变放在没映射的内容目录里，或者没存成资产，重新打开场景就没了（[论坛](https://www.daz3d.com/forums/discussion/comment/176403/) [摘要]）。Bridge 已对此给出警告，本项把是否映射放进结果。
- 衣服不跟脚本建的形变走，除非形变开了 auto-follow（[论坛 2017](https://www.daz3d.com/forums/discussion/comment/2658956)）。Bridge 写的形变已经开了（`dson.py` 的 `auto_follow: True`）。
- 在摆了姿势的人物上做的形态键是相对静止姿势算的，需要反向变形（[摘要]）；Bridge 的衣服导出因此要求人物在静止姿势。
- 用户想要 GoZ 那样的来回传送：Bridge 只做单向，送回 DAZ 的形变会变形或变回默认姿势（[论坛](https://hpclscruffy.daz3d.com/forums/discussion/comment/8287796/) [摘要]）；2023 年有人问怎样把姿势送回 DAZ，没人回答（[626836](https://www.daz3d.com/forums/discussion/626836/)）。

**版本**：Blender 仍是 5.3.0 和 5.2.5（GitHub 镜像上没有 5.3.1、5.2.6 的标签）；DS6 文档页列的公开测试版仍是 6.26.2026.30901，更新日志里多了两个没标注的版本 32300、33617（33617 加了 `DzScript.setFilename()`）；MCP 规范仍是 2026-07-28。本项目没有第三方依赖，这一轮不用升级。

**对第 5b 项的决定**（用户 2026-12-06 在对话里选择）：四类都做（形变、姿势、烘焙、衣服）；`content_dir` 必填，由 AI 指定；要写的文件已存在时拒绝，`replace: true` 才覆盖。没选的：
- 范围只做形变和姿势，或只多加烘焙；
- 默认放进一个专用文件夹（偏离规划“必须显式指定”）；
- 照 Bridge 直接覆盖，或者一律拒绝、只能换名。

见规划第 5b 项。

**没核实的**：DS6 上 Morph Loader Pro 的改名框是否还在（本项不用它）；`DzPoseAssetFilter` 在 DS6 上能否无界面保存（本项不用它）；Transfer Utility 在 DS6 上有没有特别的表现（论坛没有报告，靠 Bridge 的实测）；32300、33617 是否公开。

**留给用户自己在 X、Reddit 上搜的关键词**：`daz blender morph back`、`blender shape key to daz morph`、`blender pose to daz`、`diffeomorphic save pose preset`、`transfer utility blender clothing`。
