# 调研第三部分第 5 节：材质还原（2026-12-05，第 5 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上（GitHub 用 `gh`，论坛和文档用网页搜索和抓取，全程只读）。Diffeomorphic 的旧 Bitbucket 跟踪器已 404（2026-04 迁到 GitHub），标“摘要”的只来自搜索摘要；docs.blender.org 返回 403，Blender 的说法取自 projects.blender.org 的原始文件。

皮肤：

- 最新也最有分量的证据是 Diffeomorphic [PR #127](https://github.com/Diffeomorphic/import_daz/pull/127)（2026-11-18 合入）：旧做法把透射色按 T^3.5 混进底色，新做法改成 T² × K。K 是皮肤内部的漫反射率，导入时按透射色/距离（吸收）、SSS 颜色或 SSS Amount/距离（散射）和 SSS Direction（各向异性）用固定种子的随机游走算出。Iray Uber 非薄壁时漫反射份额是 1 − 透射权重 × 贴图。
  236 个 G8/8.1/9 角色上 Cycles 对 Iray 的色差中位数（ΔE）：PBRSkin 3.52→1.93，Iray Uber 3.02→1.44；EEVEE 与 Cycles 相差 ΔE 0.5 以内。后续 [PR #130](https://github.com/Diffeomorphic/import_daz/pull/130)（未合入）和设计讨论 [#129](https://github.com/Diffeomorphic/import_daz/issues/129)。
- 同作者[博客](https://diffeomorphic.blogspot.com/2026/11/better-skin-materials.html)（2026-11-24）：旧做法让 PBRSkin 偏红、Uber 皮肤偏暗或偏亮；体积皮肤只在 Cycles 能用，EEVEE 里发雾。一个网格上多个体积材质会出接缝（blender #101061），[wiki](https://github.com/Diffeomorphic/import_daz/wiki/Material_Methods) 建议合成一个 UDIM 材质或改用 SSS；同页说 Filmic 比 AgX 更接近 DS。
- 旧经验（摘要，约 2021–2023）：Iray 距离除以 100（厘米→米）；次表面半径 ≈ 颜色 × 0.02；维护者原话大意是“精确转换做不到”。
- 官方桥在 4.2 上 EEVEE 皮肤发红，原因是 Uber 节点组里隐藏的 Principled 次表面设成了 1%（[BlenderArtists](https://blenderartists.org/t/daz-studio-2-blender-4-2-and-the-iray-ubershader-eevee-not-working/1538909)）。
- 本项目的做法：同样用 T² × K 的形式，但 K 用 Jensen 偶极子的总漫反射率按约化反照率解析算出（不做随机游走），系数取自本机 DS 着色器目录里 Iray Uber 和 PBRSkin 的 MDL 源文件（只读，没有复制）：Uber 的散射系数是 SSS Amount（彩色模式下是 SSS 颜色）/距离，PBRSkin 是 −ln(SSS 颜色)/距离且距离再乘 0.01。

眼睛、睫毛：

- 眼睛发黑的常见原因：角膜/EyeMoisture 不透明、透射或 IOR 设错、Cycles 的透射光程数不够、缺巩膜材质（[2025-07 帖](https://www.daz3d.com/forums/discussion/comment/9227831)）。离原点很远时近重合的壳层出黑圈，Iray 和 Cycles 都有（[帖](https://www.daz3d.com/forums/discussion/669581)）。
- EEVEE 不能叠多层折射壳，角膜折射是“EEVEE 的限制”；薄壁的眼表湿润层要用无体积的电介质菲涅尔；G9 泪膜用透明度贴图控制折射，在 EEVEE 里不行（均为摘要）。
- 睫毛用 Hashed/Dithered 而不是 Alpha Blend（摘要）。Blender 手册：Dithered 是唯一兼容光线追踪和渲染通道的模式；Cycles 里头发和睫毛发黑要把透明反弹次数提到 32–128（[帖](https://www.daz3d.com/forums/discussion/comment/9393746)，摘要）。

Blender 5.x 与 OpenPBR：

- 5.2 的 EEVEE 去掉了 Far Thickness（它会造成暗晕），能量守恒修正后有些场景会变暗；5.3 修了远离原点的 Dithered 线状瑕疵（[5.2 说明](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.2/eevee.md)）。没找到 5.x 上针对 DAZ 内容的回归报告。
- 5.4（Alpha，到 2027-02-03）加入独立的 OpenPBR 节点（规范 v1.1.2，[说明](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.4/rendering.md)）；Diffeomorphic 维护者在 #128 里暂不支持。它把次表面颜色和透射分开，更贴近 Uber/PBRSkin，但只有 5.4 有，规划第 5 项写的“Blender 提供 OpenPBR 节点后再评估”留到 5.4 正式版。

版本复查：Blender 5.3 仍是最新稳定版；DAZ 更新日志在 30901 之后还有 6.26.2026.32300 和 33617，这三个都列在“Private Build Channel”标题下，最后的公开正式版是 6.25.2026.14722（页面是分段读的，未核实；第 3 节把 30901 写成正式版可能不对）；Diffeomorphic 5.3.0（2026-11-26）后只有一个提交；官方桥最后提交仍是 2025-05-07。

X（Twitter）：按全局约定只用网页搜索。以下关键词**一条 X 结果都没有**，需要的话请自己在 X 上搜：
`site:x.com daz blender materials`、`site:x.com daz iray cycles skin`、`site:x.com genesis 9 blender eyes`、`site:x.com diffeomorphic daz importer`。
