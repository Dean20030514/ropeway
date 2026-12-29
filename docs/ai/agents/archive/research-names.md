# 调研第四部分：产品名和标识（第 66 项）、规则文件和目录（第 67 项），2026-12-23

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

两路只读子代理查的：GitHub（API、代码搜索、议题）、crates.io、PyPI、npm、MCP 注册表、Blender 扩展站的接口（1,649 个扩展）、DAZ 论坛、官方文档。没有打开 X，只用网页搜索查。mcp 和 Ferry 各项的调研是第二、第三部分。

## 一、候选名查重

| 名字 | 查到的 | 结论 |
|---|---|---|
| Ferry | GitHub 上名字带它的仓库 5,090 个；搜 “ferry agent” 207 个、“ferry mcp” 35 个；MCP 注册表 24 条；crates.io、PyPI、npm 都被占；`FERRY_HOME`、`FERRY_CONFIG` 在别人的代码里有 846、335 处 | 没有 DAZ、Blender 工具用它，但在 AI 工具里很挤 |
| DazBlender | 注册表都空着 | 不能当产品名：同时含两家的商标，Blender 的政策不许用在产品、应用和域名里 |
| **Ropeway** | 59 个仓库，最多 3 星，多是真的索道和游戏模组；crates.io、PyPI、npm、MCP 注册表都空着（12-23 自己又查了一遍，三个包注册表都是 404） | 选它。弱点：网页搜索出来的多是真索道，对外要写全 “Ropeway for Daz Studio and Blender” |
| Wayspan | 0 个仓库，注册表都空着 | 可用；生造词，容易被当成 Wingspan |
| Linkspan | 两个刚开始的同名项目，都做 AI 应用连接 | 以后容易撞 |
| Cableway、Crossquay | 空着 | 可用，不如 Ropeway 好记 |
| Tandem、Causeway、Gangway、Skybridge、Footbridge | 都有较大的同名项目，后三个就在 MCP 里 | 不用 |

- 商标政策：[blender.org 的政策页](https://www.blender.org/about/trademark-policy/)拒绝自动访问（403），内容看的是别人的引文（[scenario-labs/blender-plugin#11](https://github.com/scenario-labs/blender-plugin/issues/11)）：描述性地写 “for Blender” 可以，当名字不行。DAZ 没找到公开的命名规定。
- 因为这个改名的先例：BlenderKit → Blendkit、BlenderBIM → Bonsai、blender-mcp → mcp-for-blender（[议题 366](https://github.com/ahujasid/mcp-for-blender/issues/366)，2026-09）。
- 没查：各国商标注册库、Renderosity、Reddit。

## 二、改名的代价（别人的经验）

- Blender 没有“新 id 替代旧 id”的机制，偏好按包名存：换 id 就是装一个新扩展。BlenderBIM 改 id 后，旧扩展留在磁盘上不能正常停用（[IfcOpenShell#5422](https://github.com/IfcOpenShell/IfcOpenShell/issues/5422)）。所以旧扩展由我们的安装程序卸，偏好由它先复制。
- DAZ 的插件换 DLL 名，旧文件不会自己消失：DazToBlender 连着四个版本提醒用户手工删旧的（[2022.1.10](https://github.com/daz3d/DazToBlender/releases/tag/2022.1.10) 起）。
- 重新登记 AI 客户端时丢掉用户的环境变量，是 mcp-for-blender 出过的错（[PR 422](https://github.com/ahujasid/mcp-for-blender/pull/422)）。
- 变量改名的项目多会让旧名再用一段时间（[CodeWhale 的改名说明](https://raw.githubusercontent.com/Hmbown/CodeWhale/main/docs/REBRAND.md)）。
- 公开以后只改显示名、不改 id 最省事（Blendkit 的 id 还是 `blenderkit`），所以 id 要在第一次公开发布前定。

## 三、规则文件和目录（第 67 项）

- Codex 只加载从项目根（有 `.git` 的那层）到启动目录这条路上的 AGENTS.md。从 `C:\Users\16097\Desktop\DAZ` 启动时，`DAZ\` 没有 `.git`，本仓库的规则一条也不加载；从 `DazBlender\` 启动时加载根目录那份，`mcp\`、`bridge\` 里的要自己去读。
- Claude Code 在读到子目录里的文件时才加载那个子目录的规则，压缩后会丢；根目录的规则里因此写着“压缩后重读”。
- 目录：成员多的 Cargo 工作区多半把所有 crate 放进 `crates\`，工作区写成 `members = ["crates/*", "xtask"]`。
- 挪文件：只 `git mv` 的提交和改内容的提交分开，`git log --follow` 和 `git blame` 才跟得住。
