# 调研第五部分第一节：结论速览

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户本轮只选了一件事：**逆向 DAZ 和 Blender 里对我们两个项目有价值的内容**。这里的「两个项目」按工作区里的两个仓库理解：`DazBlender`（`mcp\` 和 `bridge\`，后者即 Ferry）和 `..\DAZ汉化`，两边都覆盖。

做法：五个只读子代理并行，分别查 GitHub、X（只用搜索引擎查公开帖，不登录）、DAZ 官方论坛、Reddit、官方文档和 Blender 源码/发布说明；本机只读侦察了 DS6 SDK 头文件、`DzCore.dll` 导出表、Daz 安装目录、两个项目的现有代码。全程没有启动 DAZ 或 Blender，没有安装、构建或改代码。下面的数字分三种，分别标明：**本机只读实测**（静态）、**外部资料**（附链接，可信度单独写）、**待实测**（没人跑过或本项目还没跑过）。前人的实测（`bridge\docs\ai\agents\platform-facts.md` 和两份 `调研-2026-12.md`）只引用不重复。

许可提醒：`bluemoonfoundry/daz-script-server` 是 AGPL-3.0，只能借思路，代码不能并入；`DazToHue`、`DazBridgeUtils`、`StudioFbxImporter` 是 Apache-2.0，可参考或按许可复用；`daz-dhdm-gen`、`edolstra/dhdm`、`import_daz` 是 GPL 系。`Veylorni-x/dazstudio-chinese-ui-plugin` 按项目规则只作机制参考，它的词库不作译文依据、不作依赖。

---

## 一、结论速览

| 优先级 | 发现 | 归属 | 证据强度 | 建议 |
|---|---|---|---|---|
| 1 | 原生 C++ SDK 的公开头文件里有整块读取权重、形变增量、顶点、面、法线的接口；`DzCore.dll` 导出齐全。脚本没有这些，逐项慢 | DazBlender（bridge 导出、mcp 工具） | 头文件与导出本机只读实测；提速未测 | 候选：在现有插件里加一次性实验入口量收益，不重写导出器 |
| 2 | DAZ汉化 已知局限「切语言后视口视图名、相机方块不变」：`DzCameraCube::textureInvalidated` 等导出都在，可能只加刷新调用就能解决 | DAZ汉化 | 符号本机只读实测；效果据上游源码自述、未实测 | 候选：小改 + 隔离实例切换回归 |
| 3 | 现有扫描器只扫 `plugins\*.dll` 顶层和 `resources` 三类文件：漏了官方子目录插件（PowerPose 抽样缺 59 条、DrawStyles 缺 7 条）、`docs\inlineHelp\*.dsx`、`RootCategories.txt` 等分类文件 | DAZ汉化 | 本机只读实测（抽样） | 候选：扩扫描器，先只报告不自动翻 |
| 4 | Daz 安装里没有 Qt 官方中文，自带的 `qt_*_en.qm` 是 33 字节部署占位；词库缺带 `&` 的精确键；上游接了 Qt 官方 `qtbase_zh_CN` 等补标准对话框和右键菜单 | DAZ汉化 | 本机词库/文件实测 + 外部源码 | 候选：评估接入或抽取缺条；注意 EN 模式和许可 |
| 5 | DS6 自带本地化底座：`DzApp.getUiLanguage()/setUiLanguage()`、脚本属性 `uiLanguage`、`-language` 参数、每个 locale 目录可放多个语言文件、`resources\language\<locale>\*.qm` | DAZ汉化 | 官方 changelog + `DzCore.dll` 导出本机确认；行为未测 | 假说：隔离实例试能否部分走官方机制 |
| 6 | Blender 的 `foreach_get/set` 只有 buffer 格式字符和属性原生类型**完全一致**才走整块拷贝，其余静默逐项转换；`ShapeKey.points` 比 `.data` 快得多；桥接代码仍有 2 处直接 `.data` | bridge | 官方源码与官方基准；本地两处本机实测 | 小改：换成 `.points`、审计 dtype/连续性 |
| 7 | Blender 5.0 起 Action 必须经 slot → channelbag 访问，直接赋 `ad.action` 可能留下 `action_slot = None`；一个 Action 仍只能一层 | mcp、bridge | 官方文档与源码；本地代码已用新 API（本机核对） | 巡检：复制、重赋 Action 的路径显式设 slot |
| 8 | DS6 原生/FBX 路径的坑：`setFrame()` 后 `getCachedGeom()` 可能读到旧帧，需 `forceCacheUpdate(node)`，但对 strand-based hair 会挂起；FBX 导出器 `doAnims=true` 会临时清零带键的 morph 通道 | bridge、mcp | 第三方开源项目实测记录；本机未复现 | 走原生/FBX 路径前先对照；动画缓存加验证 |
| 9 | HD 形变回写有公开工具 `x190/daz-dhdm-gen`（GitLab，GPL-3.0）证明了 `.dhdm` 的写入布局；另有 `edolstra/dhdm` 解析。**与 2026-12-05「不写 `.dhdm`」的裁决冲突，只登记不改** | bridge | 外部源码；未实测 | 仅供用户了解，现有裁决照旧 |
| 10 | Blender 5.2 新增 `Window.screenshot()`（只能交互模式用）和 `gpu.init()`（为 `--background` 初始化 GPU）；能否在 `-b` 下用已保存的 SpaceView3D 离屏画出完整视口未测 | mcp | 官方源码与说明；三方部分实测 | 假说：隔离无头脚本验证，成功才考虑替现有截图 |
| 11 | 外部格局：Diffeomorphic 5.3.0 宣布只做维护、不再积极加新功能；`daz-script-server` v2.20.0 原生批量导出形变帧的注释基准约 9 ms/帧对 DazScript 232 ms/帧；商业汉化插件 DS MultiLang 6（$5，9 种语言）已上市 | 两个项目 | 官方博客/仓库/商品页，未独立实测 | 情报和对照，不是本轮要做的改动 |
