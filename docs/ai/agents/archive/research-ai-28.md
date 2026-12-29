# 调研第二部分第二十八节：补充调研（2026-12-18 第二十轮，逆向 DAZ 和 Blender）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户本轮只选了一件事：「逆向 DAZ 和 Blender 里对我们两个项目有价值的内容」。五个只读子代理并行查了 GitHub、X（搜索引擎的公开帖）、DAZ 官方论坛、官方文档和 Blender 源码，本机只读核对了 DS6 SDK 头文件、`DzCore.dll` 导出表、Daz 安装目录与两个项目的现有代码；没有启动 DAZ 或 Blender，没有改代码。范围覆盖 `DazBlender`（`mcp\`、`bridge\`）和 `..\DAZ汉化` 两边。

全文是本文件第五部分：结论速览、DAZ 原生 SDK 与 `DzCore.dll` 内部导出、Blender 5.x 内部（`foreach` 静默慢路径、`ShapeKey.points`、Action slot、`msgbus`/定时器、扩展 ABI、后台截图）、DAZ汉化 的本地化机制（官方 `uiLanguage`/`-language` 底座、竞品 DS MultiLang、绘制钩子盲区、扫描器漏扫的官方子目录插件与帮助/分类资源）、八条候选（逆1–逆8，未写进规划）和九条待实测假说。最值得先看的三条：原生 C++ 批量只读权重/形变增量/顶点（头文件与导出都在，收益未测）；
DAZ汉化 调 `DzCameraCube::textureInvalidated` 刷新视口 HUD 可能消掉既有「视口视图名不随语言切换」局限；扫描器漏了 `plugins\PowerPose`、`plugins\DzDrawStyles` 等官方子目录插件（抽样缺 59、7 条）及 `inlineHelp`、分类资源。
