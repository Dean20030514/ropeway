# 规划（仓库根目录：合并和跨两边的项）

> 状态（2026-12-23 整理）：第 55–57 项做完（第 57 项只剩信箱部分，并进第 69 项；第 55 项只剩用户第一次在 `DazBlender` 里开 Claude Code、Codex 时点信任）。第 66–74 项（合成一个产品）2026-12-18 确认；第 66 项 2026-12-23 做完（产品叫 Ropeway，标识照那一项的表）。第 58、65 项并进第 70–72 项，原文留着当输入。做完的项、用户的答复和以前的状态行在 [`history.md`](history.md)。
>
> 三份规划还没做的事和全部候选，2026-12-23 起只在下面两张表里列，每轮从这里选；各项的做法和验收仍在各自的规划里，第 67 项再把它们挪到一起。
>
> 本文件管两个仓库的合并和以后跨两边的项；两边自己的项照旧在 [`mcp/docs/ai/agents/plan.md`](../../../mcp/docs/ai/agents/plan.md)、[`bridge/docs/ai/agents/plan.md`](../../../bridge/docs/ai/agents/plan.md)（待答问题 AL）。第 55–58 项、它们的两节“已答复”和待答问题 AI–AL 是 2026-12-17 晚在 DazBlenderMCP 的规划里起草和确认的，2026-12-18 原样移到这里，编号照旧。移来的原文里：“本项目”指 DazBlenderMCP（`mcp\`），没标哪边的项号（52、41、43、44、53 等）是它的规划项，“Ferry 第 N 项”是 `bridge\` 的；文件路径相对 `mcp\`，标了 Ferry 的相对 `bridge\`。

## 还没做的（2026-12-23 核对）

现在只有一个会话在这个仓库里工作，两边不用再互相让。顺序照 2026-12-18 确认的；同一段里的可以调换。

| 顺序 | 项 | 做什么 | 代价和要用户做的 |
|---|---|---|---|
| 2 | 67 | 三份规划合成一份，两份规则去重 | 只改文档；要逐条对照表，保证不丢规则 |
| 3 | 68.1 | mcp 实测驱动合并共用骨架（原 mcp 第 41 项第三批） | 重跑 15 项实测约 1 小时，或约 30 项 1.5–2 小时；开工时先选范围 |
| 4 | Ferry 35.0 | 只量 `apply_motion` 的滑步和脚入地，都小于 1 cm 就结束 | Blender 无头实测 |
| 4 | Ferry 29.4 | `synth`、`fake_ifacialmocap` 改成 Rust，删掉 `src/dbb_format` 的 Python | 约 2,000 行 Python 加测试；Blender 实测 |
| 4 | mcp 64 | MCP Tasks：长任务按协议的任务回，客户端自己等结果 | 只有 Claude Code 支持；要用户在自己的终端里实测一次 |
| 4 | mcp 54 | 实测 Code Mode 能不能绕过预览 | 要用户在自己的终端里跑 |
| 5 | 68.2 | 两个 xtask 合成一个 | 等 Ferry 29.4；动 CI 文件，先问 |
| 6 | 68.3 | Ferry 的 Python 实测驱动改成 Rust（4,881 行） | 分四批，每批隔离 DAZ 实测；验收是草稿，开工前确认 |
| 7 | 69 | 一套信箱 | 插件重编 |
| 8–10 | 70、71、72 | 一个 DAZ 插件、一个 Blender 扩展、一个安装程序和发布包 | 名字照 66 的表；全量实测 |
| 11 | 73 | 名字、文档和剩下的挪动 | 全仓库改路径 |
| 12 | 74 | 真实环境换成合并后的产品 | 每一步在对话里问，UAC 由用户点 |

暂停，等用户要求发布：mcp 第 16、38 项，Ferry 第 16 项。

## 候选（2026-12-23 从三处合到这里）

还不是规划项；选中的先起草范围和验收，用户确认后才排进去。编号沿用原来的，做完或排进规划的删去。

| 编号 | 做什么 | 2026-12-23 核对的结果 | 代价 |
|---|---|---|---|
| 逆6 | 形态键改用 `.points` 整块读写 | 只剩两处：`arkit_bake.py:166`、`importer.py:596–599`，都有现成的 `_key_points` 可用。重新赋 Action 的地方（`arkit_bake.py:75–77`、`update.py:67–68`）已显式设槽，不用改 | 小：几行，加一次前后对照 |
| 逆1 | 量 C++ 整块读取（权重、形变、顶点）比脚本快多少，稳定超过约 1 s 才谈下沉 | 没变。插件在第 70 项要合并重编，测量入口放在那时做可以少编一次 | 中：重编插件、隔离 DAZ，复制 DLL 要点 UAC |
| 逆7 | Blender 后台模式下出视口图 | 现在后台模式直接报“没有视口可截”（`tools.py` 的 `capture_viewport`），做成了是新能力 | 中：先写隔离的无头原型，不成就记结论 |
| 逆8 | 量 `--disable-depsgraph-on-file-load` 省多少载入时间 | 原来三条只剩这一条：自定义属性是遍历 `keys()`，没有按下标取；`set_modifiers` 不改几何节点的输入 | 小：只量 |
| B3 | DAZ 自带衣服的网格平滑在 Blender 里近似（需求约 5） | 没变 | 中 |
| B7 | aniBlock、材质和灯光的动画（需求约 4） | 没变；aniBlock 没有公开的解析实现 | 大 |
| B6 | 身材滑块全勾时的导入和播放性能（需求 1–2） | 没变 | 中 |
| B2、B4 | 灯光从 Blender 回 DAZ；色调映射更像 Iray（需求都是 0） | 没变 | 中 |
| B8 | 用真实的面捕录制、Mixamo FBX 核对 | 等用户提供文件 | 小 |
| s | 对照下一版 MCP 规范 | 2027-03-30 才出，之前不用做 | 小 |
| 维护 | 清理 `bridge\work`（2.7 GB，其中 `daz-runs` 2.6 GB）；锁文件 `libc` 0.2.191 → 0.2.192 | 其余依赖、Rust、Blender 都是最新稳定版。`bridge\work\target.old56`、`mcp\build\rust.old56` 已经不在了 | 小；清单先给用户看 |

B 开头的是 Ferry 规划原来的功能候选第 2–4、6–8 条。逆2–逆5 属于 `DAZ汉化`，在它自己的规划里。

逆6、逆1、逆7、逆8 的依据和验收雏形在 [`docs/调研-逆向-2026-12-18.md`](../../调研-逆向-2026-12-18.md) 第五节。

已拒绝，不再每轮提：DAZ 4.24、DazScriptServer、写 `.dhdm`、DIM 包、extensions.blender.org、代码签名、发布告（Ferry `history.md` 的“已答复”第 2、8、10、15、20 条）。

### 剩下的非 Rust 代码（全局约定每轮列出；非空行，2026-12-23 数）

- 已排进规划：Ferry `src/dbb_format` 1,959 行和 `tools/fake_ifacialmocap.py` 92 行（29.4）；Ferry 的 Python 实测驱动 4,881 行（68.3）；mcp 插件的 C++ 信箱核心和测试约 820 行（69）；五个 `.cmd` 68 行（72）。
- 调宿主 API，留原语言：两个 Blender 扩展 13,704 行 Python（加随扩展发的 `src/dbmcp` 220 行）；DAZ 端脚本 8,819 行；两个插件其余的 C++/Qt 约 1,580 行；在 Blender 或 DAZ 里跑的测试（Ferry `tests/blender` 17,552 行 Python，两边 `.dsa` 16,596 行）；mcp 的 `daz_stub.js` 和要在 Blender 自带 Python 上跑的测试。
- 参照只能是 Python：mcp `test_toml_cases.py` 158 行。

## 规划项（按顺序）

### 57. 两边各一份的代码合成一份（只剩信箱部分，并进第 69 项）

- sha256、zip、Windows 辅助、daz-run 四样 2026-12-18 做完，原文和进展在 `history.md`。信箱部分照第 69 项做，下面几条是它的输入：
  - 信箱规则不变，共用的代码按文件夹、格式版本参数化。原 mcp 第 43 项变成：mcp 的插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。
  - 能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 验收，mcp：第 2 项和第 29d 项（中止渲染）；新插件装进真实 DAZ 每次另问。
  - 验收，Ferry（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`；编好的 DLL 复制进 plugins（用户点 UAC）；然后 `python -I tests/link_g9.py --plugin`、`python -I tests/link_g9.py --quick --plugin` 和 12.1 的菜单项那一行。
### 58. 安装程序和发布包（含原第 44 项）

- 2026-12-18 起（AQ）：并进第 72 项。下面问产品形态和名字的两条移到第 66 项：形态定为一个包、一个安装程序，名字在第 66 项定。

- 开工时先问用户产品形态：两个发布包，各自的安装程序共用代码；还是一个包、一个安装程序、两样可选。现在是 Ferry 的 `ferry-install.exe` 和本项目的 `dbmcp.exe install` 两套，加上本项目的三个 `.cmd`（原第 44 项）。
- 公开名字 “Ferry”（Ferry 2026-12-07 的裁决）留不留，同时问：用户 2026-12-18 在 mcp 的会话里问合成一个仓库后是不是就不用叫 Ferry 了，听了现状（仓库里 557 个文件有 428 个带这个名字，多是版权行；还有 `ferry-install.exe`、发布包名、定下的 GitHub 仓库名 `ferry-3d`、真实环境装着的 0.4.0）后答“第 58 项时一起定”。在那之前产品名、代码和文件照旧；会话对用户说话时把这一边叫“bridge 那边”。
- 不是发布：只改安装程序和包的构建，发布照旧等用户要求。
- 验收：本项目 `cargo xtask accept install 6`；Ferry 补：`cargo test -p ferry-install`（含 `--ignored` 的真实 Blender 测试）和它第 22 项的发布验收 `python -I tests/accept_release.py`（重任务；要编好的 DLL 和 `cargo xtask build-release` 的发布包）。真实环境装不装另问（第 53 项）。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 要换掉的 `.cmd` 是五个：本项目的三个，加 Ferry 的 `install.cmd`、`uninstall.cmd`。
  - 双击 exe：别的 Rust、Go 工具多用 `GetConsoleProcessList == 1` 判断；从浏览器的下载列表或 SmartScreen 启动时父进程不是资源管理器，所以只看进程数；rustup-init 不判断，一律等回车。Windows Terminal 当默认终端时这个值是多少没找到第一手证据，开工时在本机实测。成功和失败都等回车。
  - 产品形态开工时照旧先问。调研的建议：一个包、一个安装程序、两部分可选（Ferry 是基础，MCP 默认装），DLL 名、扩展 id、信箱文件夹都不改。参照：mcp-for-blender 一个命令行做全部（登记客户端、装并启用插件、`update` 换旧配置并留 `.bak`）；DAZ 官方的桥每个目标软件一个产品，共用代码静态链接（`DazBridgeUtils`）；DAZ 论坛的抱怨是插件不出现、装到哪个 Blender 不清楚、卸载不干净，不是一个包还是两个。
  - Ferry 补（12-18）：换掉 Ferry 的 `install.cmd`、`uninstall.cmd`、只发一个包，改的是 Ferry 2026-12-07 的裁决（发布包带 `install.cmd`/`uninstall.cmd`），要用户按 Ferry 的裁决另行同意；Ferry 那边的验收是它第 22 项的 `tests/accept_release.py`，要先卸掉真实环境里的 0.4.0，每次都问。

### 65. 一个 DAZ 插件、一个 Blender 扩展（候选 p，2026-12-18 起草，同日确认排在第 58 项之后）

- 2026-12-18 起（AQ）：并进第 70、71 项；AN 定的“先量两个 DLL 的代价”改成在第 70 项的验收里量一次。下面的 Ferry 补照旧有效，第 70–72 项开工时照它做。

- 来由：用户 12-18 在 mcp 的会话里选了候选 p（mcp 规划的“已答复（2026-12-18，本轮选题）”）。改的是两个产品的标识，所以写在根目录。12-17 晚列候选时的建议是第 57、58 项做完、量过再定。
- 现状：每个 DAZ 实例都加载两个插件（`dsp_DazBlenderMCP.dll`、`dsp_DazBlenderBridge.dll`），所以要 `DBMCP_LISTEN`、`DBB_MAILBOX` 这些互相避让的变量；Blender 两个扩展（`dazblender_mcp`、`dbb_bridge`）；信箱规格各自一份（2026-12-05 的裁决“各自一份”，同日再确认）。
- 调研（mcp 的调研第二十七节）：Blender 扩展换 id 等于装一个新扩展，旧的留着、偏好不带过去，没有改名迁移的机制，同名的类会冲突；DAZ 里可以单独停用某个第三方插件（Help > About Installed Plugins），合成一个 DLL 就不能单独停用；没找到加载两个 DLL 的实测代价；Diffeomorphic 4.3.0 把互相依赖的两个插件并回了主插件，理由是插件间依赖太麻烦。
- 好处：少加载一个 DLL 和一个扩展，避让变量可以去掉，用户少装一样。坏处：真实环境要重装，旧的 DLL、扩展和 `menus.dsx` 里的菜单要清，偏好丢失；DAZ 和 Blender 两边版本不同的过渡期；不能单独停用；要改 2026-12-05 “各自一份”的裁决。
- Ferry 补（12-18，它也建议先不做）：
  - 真实环境：装着 Ferry 0.4.0（脚本在第一个内容目录，`dsp_DazBlenderBridge.dll` `29DED2AC` 在 Program Files，扩展 `dbb_bridge` 0.4.0 在真实的 Blender 5.2、5.3 配置里启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）。换标识就要全部卸掉重装，每一步在对话里问；`install.json` 和 `ferry-install status/diagnose` 按旧名字找，要有迁移的办法。
  - 公共接口（`bridge\AGENTS.md` 的 “Sibling repositories”）：扩展 id `dbb_bridge`（模块路径 `bl_ext.user_default.dbb_bridge.*`，`cargo xtask build-blender-ext --out` 写 `<folder>/dbb_bridge`）、`DBB_MAILBOX`/`DBB_SCRIPTS`、DAZ 脚本名 `dbb_export.js`/`dbb_import.js` 都在里面；本项目是主要使用者，合成一个扩展也要改本项目的导入和探测。
  - DAZ汉化（12-18 bridge 更正：它的扫描器读 DAZ 自己的资源，Ferry 的字符串靠运行时检查发现，不读这个文件夹；它和两边真正连着的地方见第 66–74 项“各项共同的做法”）：它的字符串检查读 `daz/Scripts/DazBlenderBridge/`，译文按 Ferry 的英文界面文字对应；Ferry 的菜单标题和动作名存在用户的 `menus.dsx` 里（动作类改名会丢掉用户的菜单位置和快捷键，菜单路径改了或译了会让 DAZ 加出重复的菜单）。改脚本文件夹或动作名要发消息给 DAZ汉化 的会话，并重跑它的检查。
  - 裁决：Ferry 2026-12-07（公开名 Ferry；扩展 id、DLL 名、`DBB_*` 和公共接口不改名；发布包带 `install.cmd`/`uninstall.cmd`；只在 GitHub Releases 发布）和 2026-12-05（信箱规格在 Ferry 的 `format/SPEC.md`，格式共用；Ferry 第 32 项会改）。许可证相容（都是 GPL-3.0-or-later 加给 DAZ 的第 7 条例外），不是障碍。
  - 智能应用控制：Ferry 第 29 项之后两个产品的 Blender 端都带编译的模块（Ferry 的 `dbb_format\_core.pyd`、本项目的 `mailbox.pyd`），合成一个扩展不会减少它能拦的东西，只减少 DAZ 端的 DLL 数。
  - 换标识最便宜的时候是 Ferry 第一次公开发布之前（0.3.0、0.4.0 编好了没发，装过的只有用户的真实环境）：除了第 57、58 项之后，第一次公开发布前（Ferry 第 16 项、本项目第 16 项）也要再看一次。
- 用户裁决（2026-12-18，AN）：“排在第 58 项之后做”，没选推荐的“现在不做，之后再看”。第 58 项之后开工：先实测加载两个 DLL 的代价（DAZ 启动时间、内存），再起草做法和验收（含上面 Ferry 补的迁移、公共接口、DAZ汉化 几条），经用户确认后才做；要改的 2026-12-05 和 Ferry 2026-12-07 的裁决，那时一并问。
- 验收：开工前起草。

### 第 66–74 项：合成一个产品（2026-12-18 起草，同日确认）

- 来由：用户 2026-12-18 在 mcp 的会话里说“我预想的是合并完，mcp和bridge完成融合在一起，但目前看来有点偏差”。听了现状后，用户要“起草一份以“一个产品”为终点的融合规划”。现状是：仓库、Cargo 工作区和四样共用代码已经合了；产品、插件、扩展、信箱、安装程序、开发工具、规则和规划还是两份。第 55–58 项 2026-12-17 定的是“一个仓库、两个项目”：两个子目录并列，两个会话并行，两边各留规划，信箱规格各自一份。本节把终点改成一个产品。经 bridge 的会话审过，用户 12-18 确认（AQ、AR，“照推荐确认”）。
- 终点（全部做完时）：
  1. 一个名字：产品、发布包、安装程序和文档都用同一个名字（第 66 项定）。
  2. 一个发布包、一个安装程序：装、卸、查状态、诊断都用一个 exe。传送（原 Ferry）和 AI 操作（原 DazBlenderMCP）是同一个包里的两部分；登记 AI 客户端那一步可以跳过。
  3. DAZ 里一个插件 DLL、一个脚本文件夹；Blender 里一个扩展。
  4. 一套信箱：一份规格、一个核心 crate、一个文件夹。传送和 AI 调用是其中的两类请求。
  5. 一套开发工具：一个 xtask，一个 `check` 跑全部测试；一套 Rust 写的实测驱动。
  6. 一套规则、一份规划：
     - 根目录 AGENTS.md 放共同的安全规则和命令，不超过 30,000 字节；各区域的细则放在区域文件夹的 AGENTS.md 里。
     - 规划只剩根目录这一份，两边做完的项挪进历史文件。
  7. 目录按功能分，不按来源分（草案见第 66 项）。
  8. 给用户看的文档各一份：README、安装与使用、CHANGELOG。
  - 不变的：两样功能本身，包括交换包格式、MCP 的工具和两个服务器名 `daz`、`blender`。交换包的格式版本照 SPEC 的规则走，不因为合并而升级。
- 现状（2026-12-18，`git ls-files` 的非空行）：

  | 还是两份的 | mcp | bridge |
  |---|---|---|
  | DAZ 插件 | `dsp_DazBlenderMCP.dll`：C++ 1,198 行，工具脚本 2,986 行编进 DLL | `dsp_DazBlenderBridge.dll`：C++ 536 行（另有 CMake 88 行）；脚本（`daz/Scripts`，5,833 行）装成第一个内容目录里 `Scripts\DazBlenderBridge` 的 5 个文件 |
  | Blender 扩展 | `dazblender_mcp`，4,511 行 | `dbb_bridge`，9,220 行（只算 `blender\`） |
  | 信箱 | `mailbox/` 2,611 行加 `pyd/` 345 行；文件夹 `%USERPROFILE%\.dazblendermcp\mailbox`，变量 `DBMCP_MAILBOX` | `daz/plugin/mailbox` 1,096 行；文件夹 `<GetTempPath>\DazBlenderBridge\mailbox`（先看 TMP），变量 `DBB_MAILBOX`；插件另按 `DBB_SCRIPTS` 找 `Load from Blender.dsa` |
  | 规格 | `protocol/SPEC.md` | `format/SPEC.md`（其中 “Mailbox” 一节） |
  | 安装程序 | `dbmcp.exe install`（在 `rust/src` 的 5,986 行里），加三个 `.cmd` | `ferry-install.exe`（`packaging/` 3,134 行），加两个 `.cmd` |
  | 开发工具 | `mcp-xtask` 22,286 行，命令：accept、build-blender-ext、build-daz-plugin、build-release、check、claude-code-check、codex-lease-check、daz-run、fakeapp、lease-proxy、tool-choice-check | `bridge-xtask` 2,110 行，命令：blender-run、build-blender-ext、build-daz-plugin、build-release、check、daz-run、pymodule、validate（Ferry 29.4 加 `synth`，38.1 加 `accept`、`daz-check`）；另有 4,881 行 Python 实测驱动（Ferry 第 38 项要换掉：顶层 9 个文件 1,069 行，`tests/daz` 里 26 个 `.py` 3,812 行） |
  | 测试 | `rust/tests` 6,994 行，`tests` 9,180 行 | `tests/blender` 17,552 行 Python，在 Blender 里用 bpy 跑（宿主语言，留 Python）；`tests/daz` 18,886 行，其中 `.dsa`/`.js` 留着，`.py` 见上一行 |
  | 规则和规划 | AGENTS.md 22,759 字节，规划 80,153 字节 | AGENTS.md 22,657 字节，规划 75,148 字节 |
  | CI | 没有 | `bridge/.github/workflows/ci.yml` 和 `ISSUE_TEMPLATE/bug.yml`：放在子目录里，合并后不会跑（第 55 项记过） |
  | 真实环境 | 开发版 `cd7af55`：服务器、Blender 5.2 和 5.3 里各一份扩展、插件 `CAE1FCAD`；五个 AI 客户端已登记 | Ferry 0.4.0：5 个脚本、DLL `29DED2AC`、扩展 `dbb_bridge` 0.4.0（在 Blender 5.2、5.3 两个配置里启用）；安装记录 `%LOCALAPPDATA%\Ferry\install.json`（版本、安装时间、DLL 路径、脚本文件夹和 5 个文件的 SHA-256、两个 `blender.exe` 的路径；扩展没记哈希和配置路径） |

  只有一份、但第 66 项的目录要给它位置的：交换格式，`crates/dbb-format` 25,556 行、`crates/dbb-format-py` 5,968 行、`src/dbb_format` 1,959 行（Ferry 29.4 之前含 `synth.py`）、`format/SPEC.md` 1,467 行（其中 “Mailbox” 一节）。

  表里 bridge 一列，以及“测试”“CI”两行和交换格式这一段，12-18 由 bridge 的会话照代码核对、补充（bridge 补）。

  已经是一份的：仓库和历史（第 55 项）、Cargo 工作区（第 56 项）、根目录 `crates\` 里的 sha256、zip、win、daz-run（第 57 项）。
- 要改的裁决（各项开工时逐条问，原文在各自 AGENTS.md 的 “Human decisions” 里）：
  - Ferry 2026-12-07：公开名 Ferry；扩展 id `dbb_bridge`、`dsp_DazBlenderBridge.dll`、`DBB_*` 变量和公共接口都不改名；发布包带 `install.cmd`/`uninstall.cmd`。
  - Ferry 2026-12-08：GitHub 仓库名 `ferry-3d`。
  - mcp 2026-12-05：`protocol/SPEC.md` 各自一份（同日再确认“继续各自一份”）；信箱文件夹 `%USERPROFILE%\.dazblendermcp\mailbox`。
  - mcp 2026-12-07：发布包带三个 `.cmd`；服务器装到 `%USERPROFILE%\.dazblendermcp\server`。
  - 根目录 2026-12-17（AJ、AL）：两个子目录并列，两边各留规划，两个会话并行。
  - bridge AGENTS.md 里给 mcp 用的公共接口，合并后变成内部接口，那一节要改写。
  - bridge 补：
    - Ferry 2026-12-05：用自己的 C++ 插件做通道，信箱规格在 Ferry 的 `format/SPEC.md`；复制 Ferry 自己编的 DLL 的长期许可；DAZ 端界面留英文，由 DAZ汉化 翻译（这一条建议保留）。
    - Ferry 2026-12-07 还有：不做 DIM 包；扩展只经 GitHub Releases 发；GPLv3 第 7 条例外，发布包带编好的 DLL。
    - Ferry 2026-12-08 还有：第一个公开版本 0.3.0（由第 66 项的版本规则替代）；提交用 GitHub 的 noreply 地址（第一次推送前改写历史）；不可变的 release；不做代码签名。
    - Ferry 2026-12-17（第 29 项）：编译模块直接放进扩展文件夹，一个 zip 里同时带 `_core.pyd` 和 `_core.abi3.so`，不用 wheel。第 71 项要明说保留还是改。
- 各项共同的做法：
  - 每合一样，就在根目录的最终位置做出合并后的那一份。同一次改动里删掉两边的旧实现、测试和文档里的旧用法（全局约定：不留两套并行的实现）。`mcp\`、`bridge\` 里剩下的，由最后一项挪完。
  - 每项开工前照旧调研（GitHub、论坛）。做法和验收开工时可以细化，改范围要先问。
  - 重任务两边合起来一次只跑一组。动真实环境的每一步都在对话里问（第 74 项）。
  - DAZ汉化（12-18 bridge 更正、补充）：
    - 它的扫描器（`tools/scan_daz.py`）读的是 DAZ 自己的资源。Ferry 的字符串靠运行时检查发现（`tools/test_runtime.ps1` 找没有译文就画出来的字），不读 `bridge/daz/Scripts`；它的译文里还没有 Ferry 的条目。
    - 真正连着的：它给自己启动的每个 DAZ 设 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`（一个空文件夹）和 `DBMCP_LISTEN=0`（它的 AGENTS.md 第 23 行）。第 66、70 项改名或去掉这些变量时，它启动 DAZ 的办法要在同一步跟着改，先告诉它。它的 `Zh*` 实例也载入这两个 DLL。
    - 它的运行时插件从真实的 `StartupScript.dsa` 载入：合并后的安装程序不能改这个文件（Ferry 现在不改，Ferry 第 32 项也排除了经它自动启动）。
    - 菜单标题、菜单路径和动作名存在用户的 `menus.dsx` 里。改脚本文件夹、动作类或菜单之前，先写成文字发给它的会话。动作名尽量不改：一改，用户的菜单位置和快捷键就丢了。
    - 它的文档还写着合并前的路径（如 `live-testing.md` 第 37 行让 `DBB_SCRIPTS` 指向 `..\DazBlenderBridge\daz\Scripts\DazBlenderBridge`），已记在第 55 项留给用户的几步里，它开会话时转给它。

### 66. 定名字、标识和目录（已完成，2026-12-23）

用户 2026-12-23 在对话里确认（`history.md` 的 AS、AT）：产品叫 **Ropeway**，对外写全“Ropeway for Daz Studio and Blender”；标识和目录照下表。本项只做决定，改名在第 69–73 项做。原来的范围、目录草案和 bridge 补的清单在 `history.md`，候选名的查重在 [`docs/调研-2026-12-23.md`](../../调研-2026-12-23.md)。

| 是什么 | 旧 | 新 | 在哪项改 |
|---|---|---|---|
| 产品名 | Ferry、DazBlenderMCP | Ropeway | 73 |
| DAZ 插件 | `dsp_DazBlenderBridge.dll`、`dsp_DazBlenderMCP.dll`；`DzPlugin` 名和日志前缀 `DazBlenderBridge`、`DazBlenderMCP` | `dsp_Ropeway.dll`；`Ropeway` | 70 |
| DAZ 脚本文件夹 | `Scripts\DazBlenderBridge` | `Scripts\Ropeway` | 70 |
| Blender 扩展 id 和名字 | `dbb_bridge`（Ferry）、`dazblender_mcp` | `ropeway`（Ropeway） | 71 |
| 信箱 | `<GetTempPath>\DazBlenderBridge\mailbox`、`%USERPROFILE%\.dazblendermcp\mailbox` | `%USERPROFILE%\.ropeway\mailbox` | 69 |
| 安装位置和记录 | `%USERPROFILE%\.dazblendermcp`、`%LOCALAPPDATA%\Ferry\install.json` | `%USERPROFILE%\.ropeway\` | 72 |
| 程序 | `dbmcp.exe`、`ferry-install.exe`、五个 `.cmd` | `ropeway.exe` | 72 |
| 发布包 | `Ferry-<版本>.zip`、mcp 的发布包 | `Ropeway-<版本>.zip` | 72 |
| GitHub 仓库（还没建） | `ferry-3d` | `ropeway` | 发布时 |
| 版权行 | “… and Ferry contributors”、“… and DazBlenderMCP contributors” | “… and Ropeway contributors” | 73 |

环境变量（旧名至少再认一个版本，新旧都设时用新的）：

| 旧 | 新 | 在哪项改 |
|---|---|---|
| `DBB_MAILBOX`、`DBMCP_MAILBOX` | `ROPEWAY_MAILBOX` | 69 |
| `DBMCP_LISTEN` | `ROPEWAY_LISTEN` | 69 |
| `DBMCP_PRESENCE_LOG` | `ROPEWAY_PRESENCE_LOG` | 69 |
| `DBB_SCRIPTS`（传送的脚本在哪） | `ROPEWAY_SCRIPTS` | 70 |
| `DBMCP_SCRIPTS`（调试用：工具脚本的替身） | `ROPEWAY_TOOL_SCRIPTS` | 70 |
| 构建和测试用的（`DBB_BLENDER_ROOT`、`DBMCP_QT_DIR` 等） | 同名的 `ROPEWAY_*`，不留旧名 | 68.2 |

- 旧名为什么要再认：DAZ汉化 的 `Zh*` 实例靠这四个变量让我们的 DLL 避开用户的真实信箱；新 DLL 不认旧名的话，它一跑测试就会监听真实信箱。第 69、70 项动手前先告诉它的会话。
- 不改名：
  - MCP 服务器名 `daz`、`blender`；
  - 存在用户文件里的：DAZ 动作类 `Dbb…Action`、`DbmcpAllowScriptsAction` 和 `File > Send To` 菜单路径（`menus.dsx`），Blender 操作符 `*.dbb_*`（用户自己的快捷键），`.blend` 里 40 多个 `dbb_*` 属性，存进内容库的 DSON 的作者名、形变文件夹 `…/Morphs/DazBlenderBridge/` 和同名的分组（载入器靠它认出自己写的形变）；
  - 交换格式的名字和它自己的版本号；
  - 只在代码里出现的模块名（`dbb_format` 等）和 crate 名：挪目录时顺手定，不算对外标识。
- 版本：所有部分用一个号，从 0.5.0 起（高于装着的 Ferry 0.4.0）。扩展 id 从第一次公开发布起不再改（Blender 没有“新 id 替代旧 id”的机制）。
- 迁移（第 72 项）：Blender 不会带过偏好，安装程序先读出旧扩展的偏好，再卸掉两个旧扩展、两个旧 DLL 和旧脚本；改登记 AI 客户端时把原来的 `env` 和参数带过去（mcp-for-blender 的 PR 422 就丢过）。
- 目录：
  - `crates\`：全部 Rust 代码，库（交换格式、信箱、sha256、zip、win、daz-run）、MCP 服务器和安装程序都在里面；`xtask\`；
  - `daz\plugin`、`daz\scripts`；`blender\ropeway`；
  - `spec\`（交换格式和信箱的规格）、`tests\`、`docs\`。
  - 挪文件的提交只 `git mv`，改内容放在下一个提交，历史才跟得住。
- 没核实：没查商标注册库（美国、欧盟、中国）；blender.org 的商标政策页拒绝自动访问，读到的是别处的引文。第一次公开发布前再看一次。

### 67. 一份规划、一套规则

- 范围：
  - 规划：
    - 两边规划里没做完的项挪进根目录这一份，编号照旧，标明原来是哪边的第几项。
    - 做完的项和“已答复”挪进两边的历史文件（mcp 的 `plan-history.md`、bridge 的 `history.md`），第 73 项再合成一份。
    - 两边的 `plan.md` 只留一行，指向根目录。
  - 规则：
    - 两边 AGENTS.md 里相同的规则合进根目录一份：真实环境的安全规则、隔离实例、内容库、DazScriptServer、Blender 的隔离、MSIX、提交和推送。
    - 各自的命令表和区域规则先留在 `mcp\AGENTS.md`、`bridge\AGENTS.md`，随第 68–72 项挪到区域文件夹。
    - 根目录 AGENTS.md 不超过 30,000 字节；根目录加上任何一个子目录的合计不超过 32 KiB（Codex 的限制）。
- 验收：
  - 做一张逐条对照表：旧文件里的每条规则 → 新位置，或者删掉的理由。两个会话各自核对没丢规则。
  - 核对字节数。
  - 两边 `cargo xtask check` 照过（`spec_sync`、`license_headers` 这类读文档的测试）。
- 代价：只改文档。挪的时候两边都不提交规划，在对话里约时间（同第 55 项的做法）。

### 68. 一套开发工具

- 范围：
  - 两个 xtask 合成根目录的 `xtask\`（一个包）：五个同名命令合成一个，各自独有的命令照旧；`cargo xtask check` 跑两边的全部测试。
  - 实测驱动合成一套，共用同一套 `accept`、`daz-check`；mcp 第 41 项的第三批和 Ferry 第 38 项（R5）并进来。
- 分批（bridge 审过后调了 68.1、68.2 的先后）：
  - 68.1：mcp 驱动共用的骨架（原第 41 项第三批）。只动 `mcp\xtask`，不用等别的项；68.2 再连同它一起挪。范围开工时先问，12-18 问时给的三种（行数和时间是估的）：只合点名的两类（推荐，`window_run` 7 份、`background_phase` 5 份和 Daz 驱动 `main` 的收尾检查，减 250–300 行，重跑 15 项约 1 小时）；全部合（减 400–500 行，重跑约 30 项，1.5–2 小时）；不做，以后写新驱动时再抽。用户当时答“做，但是现在先不做”，原文在 mcp 的 `plan-history.md` 最后一节。
  - 68.2：一个 xtask，命令照旧，驱动原样挪。放在 Ferry 29.4 之后：29.4 要给 bridge-xtask 加 `cargo xtask synth`、改 `crates/dbb-format*`（bridge 补）。68.2 若先做完，29.4 直接写进合并后的 xtask。
  - 68.3：Ferry 的 Python 驱动换成 Rust（原 Ferry 38.1–38.4）。38.4 照旧等 Ferry 29.4。Ferry 第 38 项的验收还是草稿，要用户在对话里确认后才开工，68.3 也照这条（bridge 补）。
  - 不换的：`tests/blender` 的 Python 和 `tests/daz` 的 `.dsa`/`.js` 在宿主里跑，留着。
- CI（bridge 补；第 55 项记过 `.github` 在子目录里不会跑）：
  - `bridge/.github` 挪到根目录。`ci.yml` 第 102 行的 `cargo check --locked --workspace --exclude dbb-format-py` 现在也会检查 mcp 的 crate，同一次改动里改成 `-p` 列表。这是 CI 核心的改动，动手前先问用户；第一次推送若在 68.2 之前，就单独先做这一步。
  - Linux 上要照常能跑的：
    - `cargo xtask check --require-blender`：Blender 5.2、5.3 放在 `$HOME/blender`，由 `DBB_BLENDER_ROOT` 指定；
    - `pymodule` 编出 `_core.abi3.so`，`build-blender-ext --zip` 打出同时带 `_core.pyd` 和 `_core.abi3.so` 的 zip；
    - 安装程序和 xtask 在 Windows 以外能编（win、daz-run 的替身）。
  - 合并后的 `check` 是两边之和：照全局约定留在一个 job 里，注意 CI 分钟数。
- 验收：
  - 两边原有的每个命令都还在，或者列出改成了哪个。
  - `check` 的测试数等于两边之和。
  - 68.1、68.3 改过的每个驱动在隔离环境里重跑一次，检查名、顺序和结果和改前的记录逐条相同（原第 41 项、Ferry 第 38 项的验收）。
- 代价：68.1、68.3 要把两边大部分实测各重跑一次。mcp 的约 30 项，按 12-17、12-18 的记录约 1 小时；Ferry 的照它第 38 项。

### 69. 一套信箱（原第 57 项的信箱部分）

- 范围：
  - 一个只用标准库的信箱核心 crate（`crates\mailbox`），服务器、插件和 `.pyd` 都用它；
  - 两份规格里的信箱规则合成一份；
  - 一个信箱文件夹，传送和 AI 调用是其中的两类请求。
- 顺序：等 Ferry 第 32 项，它要改 SPEC 的 “Mailbox”。
- bridge 补（Ferry 第 32 项带来的）：
  - 现在 SPEC 规定在场记录是 `presence/<app>-<pid>.json`，`pid` 是必填的正整数；第 32 项的脚本接收端拿不到 DAZ 的 pid，要一种不带 pid 的在场记录（换文件名，或者 pid 可选）。合并的规格要收进这条，mcp 那份跟着改；措辞 bridge 在第 32 项开工前发来。
  - 第 32 项的接收端在插件监听时拒绝启动；第 70 项之后它要认得合并后 DLL 的监听。
  - 第 32 项那条不靠 DLL 的路只接传送的请求：mcp 的工具脚本编在 DLL 里。它要不要也接 AI 的请求（工具脚本改成文件），在本项和第 70 项定。
- 验收：
  - 两边的信箱测试全过；
  - 实测：mcp 第 2、29d 项，Ferry 的 `link_g9`、`quick_action`；
  - 旧文件夹里留下的东西怎么处理，写进第 72 项的迁移。
- 代价：要改两条裁决（见上）；插件要重编，装进真实 DAZ 照旧每次另问。

### 70. 一个 DAZ 插件（原第 65 项的 DAZ 部分）

- 范围：
  - 两个 DLL 合成一个（`daz\plugin`）：一个信箱监听、两边的菜单动作、mcp 的工具脚本都在里面。
  - Ferry 的 DAZ 脚本挪进 `daz\scripts`，装到同一个文件夹。
  - 去掉两边互相避让的 `DBMCP_LISTEN`、`DBB_MAILBOX`/`DBB_SCRIPTS`，或者换成新的一组。
- 验收：
  - 两边插件的 C++ 测试和 `dumpbin`；
  - 实测：mcp 第 2、12、29d 项，Ferry 的 `menu_actions`、`link_g9`、`quick_action`；
  - DAZ汉化 的检查照过；
  - 量一次合并前后 DAZ 的启动时间和内存，写进记录（原第 65 项要量的）。
- bridge 补：
  - mcp 找 `dbb_export.js` 的办法和插件找 `Load from Blender.dsa` 一样（内容目录，或 `DBB_SCRIPTS`）：脚本文件夹挪了或改名，mcp 的查找和安装程序一起改。
  - 过渡期：两个 DLL 注册同样的动作类会冲突，所以迁移先卸旧 DLL，卸的时候不能有 DAZ 在跑，隔离实例也算（12-16 一个隔离 DAZ 占着 DLL，卸载删不掉）。
  - `ferry-install diagnose` 认的日志行和 DLL 名跟着改（见第 66 项）。
  - Ferry 12-05 的长期许可只管复制 Ferry 自己新编的 DLL；合并后的 DLL 算不算，在本项或第 74 项问用户。
- 代价：
  - `menus.dsx` 里的菜单：动作名不改就不会丢。
  - 合成一个 DLL 之后，就不能再单独停用其中一边。
  - Ferry 第 32 项是因为智能应用控制拦未签名的 DLL 才做的。合成一个 DLL 后，它被拦，两样功能一起停（bridge 补）。

### 71. 一个 Blender 扩展（原第 65 项的 Blender 部分）

- 范围：
  - `dazblender_mcp`、`dbb_bridge` 合成一个扩展，id 照第 66 项定的。
  - mcp 的工具改成直接调扩展里的模块，不再按 `bl_ext.user_default.dbb_bridge` 去找。
  - 编译模块（`mailbox.pyd`、`_core.pyd`）合成一个还是留两个，开工时量了再定；同时明说 Ferry 2026-12-17 的裁决（一个 zip 里带 `.pyd` 和 `.abi3.so`，不用 wheel）保留还是改。
- bridge 补：
  - Linux：合并后的扩展在 Linux 的检查里也要能载入。mcp 的 `mailbox.pyd` 要有 Linux 版，或者在 Windows 以外不导入它。
  - 新旧扩展同时启用会注册失败（操作符 id 相同）。快捷键按操作符 id 认，id 不改就保得住；偏好要在卸旧扩展之前读出来（见第 66 项）。
- 验收：
  - 两边的 Blender 实测：mcp 的 3、4b、5a–5d、9a、11、13、22、29、46、51；Ferry 照它的验收命令。
  - 旧扩展还在时的行为（第 72 项负责卸掉它）。
- 代价：Blender 换扩展 id 等于装一个新扩展，偏好设置带不过去（调研第二十七节），要在用户文档里写清楚。

### 72. 一个安装程序和发布包（原第 58 项）

- 范围：
  - `dbmcp.exe install` 和 `ferry-install.exe` 合成一个 exe（`installer\`）：install、uninstall、status、diagnose，各部分都可以跳过。
  - 五个 `.cmd` 换掉（原第 44 项；双击 exe 的做法照第 58 项的调研）。
  - 一个发布包。
  - 迁移：认出 Ferry 0.4.0（`install.json`）和 mcp 的安装记录，卸掉旧 DLL、旧扩展、旧脚本，把 AI 客户端的登记改指到新 exe。
- 不是发布：只改安装程序和发布包的构建。
- bridge 补（迁移和清单）：
  - 脚本在用户的内容库里（`My Library\Scripts\DazBlenderBridge`），删或写都算写内容库，每次都问。先按 `install.json` 里的 SHA-256 比对：0.4.0 的安装程序覆盖时不查用户改过没有。
  - 扩展：记录里没有配置路径，经记下的每个 `blender.exe` 去卸；要留偏好就先复制出来。
  - 旧 DLL：删要用户每次同意（长期许可只管把新编的 DLL 复制进去）；也告诉 DAZ汉化，它的 `Zh*` 实例载入这些 DLL。
  - 记录：新记录写好、迁移成功后才删 `%LOCALAPPDATA%\Ferry\install.json`；在那之前 `status`、`diagnose` 要报出旧的那份。
  - `<GetTempPath>\DazBlenderBridge\mailbox` 里只有临时的请求和在场记录，没有程序监听后可以不管。
  - Ferry 第 32 项新加的 DAZ 脚本（“Start receiving”、“Stop receiving”、`dbb_listen_tick.dsa`）要进安装程序的文件清单、`install.json` 和发布审核；有对话框的话，DAZ汉化 也要译。
  - 第三方声明：Ferry 的发布审核检查它的 crate 表等于编进 `ferry-install.exe` 的 crate，一个安装程序就只有一张表；只作参考的说明（DazToBlender、Diffeomorphic、ARKit 的名字）留着。
- 验收：
  - mcp 的 `accept install 6`；
  - Ferry 的 `cargo test -p ferry-install`（含 `--ignored`），以及 `tests/accept_release.py` 合并后的等价验收；
  - 在测试环境里，从 Ferry 0.4.0 和 mcp 开发版各迁移一次，迁移后不留旧文件。
- 代价：重任务；验收要先在测试环境里装好旧版。

### 73. 名字、文档和剩下的挪动

- 范围：
  - 照第 66 项的表改代码里的名字、版权行和版权头检查。
  - README、安装与使用、CHANGELOG、调研、历史各合成一份。
  - `mcp\`、`bridge\` 里剩下的部分（服务器、交换格式 crate、测试、文档）挪到最终位置，删掉这两个子目录；AGENTS.md 的按需阅读索引跟着改。
  - 版权行里的 “Ferry contributors” 和 `LICENSE-EXCEPTION.txt`：一个 DLL 一份例外文本（bridge 补）。
- 验收：
  - `cargo xtask check` 照过。
  - 仓库里的旧名字只剩历史记录和迁移代码，列出剩下的位置。
  - 挪的时候两个会话都停下（同第 55 项）。

### 74. 真实环境换成合并后的产品（替代 mcp 第 53 项）

- 范围：卸掉 Ferry 0.4.0 和 mcp 的开发版，装上合并后的产品。装前备份；每一步都在对话里问，UAC 由用户点。删旧脚本、写新脚本都是写内容库，删旧 DLL 也要另外同意，每次都问；动手前告诉 DAZ汉化 的会话（bridge 补，迁移的细节见第 72 项）。
- 验收：
  - `status`、`diagnose` 没有报问题；
  - 真实 DAZ 和 Blender 5.2、5.3 里，一键传送和 AI 客户端的 `get_app_info` 都能用；
  - DAZ汉化 照常工作。

### 第 66–74 项的顺序和对已排各项的影响（2026-12-18 随本节一起确认）

- 顺序：66 → 67 → 68.1 → 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74。
  - 驱动（68.1、68.3）放在插件、扩展、安装程序（70–72）前面：之后只改一套驱动里的标识；70–72 的实测也只用这一套。
  - bridge 的会话照旧做它手上的 Ferry 32 → 35.0 → 29.4，只改 `bridge\`。68.2、68.3 等 29.4，69 等 32。
  - bridge 补（和 bridge 手上各项的先后）：
    - 66 只做决定，随时可以做。
    - 67 要挪 bridge 的规划，Ferry 32 也要改 bridge 的规划、`daz/Scripts` 和 SPEC：67 在两边约好的停顿里做。
    - 顺序是一条线，68.2 以后都要等 Ferry 32、35.0、29.4。等的时候 mcp 这边能做的：66、67、68.1，以及 mcp 第 64、54 项。
    - Ferry 35.0 只量；要是接着做 35.1，写进合并后的规划。
- 会话（AR，12-18 确认）：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分；每项开工时在本规划里写明由谁做。在那之前照旧：bridge 的会话只改 `bridge\`；mcp 的会话做 66、68.1 和 mcp 的项；67 在两边约好的停顿里做。
- 对已排各项的影响：
  - mcp 第 41 项第三批 → 68.1。用户 12-18 答过“做，但是现在先不做”，并进来照样做，不用等别的项。
  - Ferry 第 38 项 → 68.3。
  - 根目录第 57 项的信箱部分 → 69；第 58 项 → 72；第 65 项 → 70、71。AN 定的“先量再起草”，改成在第 70 项的验收里量一次。
  - mcp 第 53 项 → 74。
  - mcp 第 64、54 项：只改服务器和规格，可以插在任何两项之间做，建议放在等 Ferry 32、35.0、29.4 的那段时间里。
  - Ferry 第 35.0、29.4、32 项照旧。
  - 两边的发布（各自的第 16 项）照旧等用户要求；第一次公开发布用新名字。
- 代价总估：
  - 全量重跑实测至少三轮（68 的驱动、70–71、72 的验收），69 再跑一部分。按 12-17、12-18 的记录，每轮两边合起来约 1.5–2 小时。
  - 真实环境迁移要用户在场点 UAC。

## 待答问题

没有等用户答的问题。AI–AV 的原文和答复在 `history.md`；68.3 的验收、第 72 项的包，各在开工时问。
