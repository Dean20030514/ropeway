# 规划

> 状态（2026-12-23）：两边和共用的规划合成了这一份（第 67 项）。做完的项、用户的答复和以前的状态，共用的在 [`history.md`](history.md)，AI 操作的在 [`mcp/docs/ai/agents/plan-history.md`](../../../mcp/docs/ai/agents/plan-history.md)，传送的在 [`bridge/docs/ai/agents/history.md`](../../../bridge/docs/ai/agents/history.md)。
>
> 编号沿用原来的：不带前缀的是共用的（55–74），“mcp N”是 AI 操作那边的（`mcp\`），“Ferry N”是传送那边的（`bridge\`）。mcp 各项里的文件路径相对 `mcp\`，Ferry 各项里的相对 `bridge\`；移来的原文里，“本项目”指它自己那一边。

内容来自用户在对话里的话和选择，加上调研；没有用户原话支撑的写成文末的待答问题。草稿经用户在对话里确认后才算规划。

## 目标

把两样功能做成一个产品，名字叫 Ropeway（第 66 项）；终点的八条见“第 66–74 项”。两样功能各自的目标照旧：

AI 操作（原 DazBlenderMCP）：

1. 让 AI 助手经 MCP 操作 DAZ Studio 6（“AI to DAZ”）和 Blender 5.x（“AI to Blender”）。
2. 完全不依赖 DazScriptServer 和它所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥（包括 Blender Lab 官方的 MCP 服务器）。
3. 通道和 DazBlenderBridge 第 7 项的一键发送共用一种格式（它的规划写明，第 7 项的通道按能给本项目复用来设计）。

传送（原 Ferry）：

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 还没做的（2026-12-23 核对）

现在只有一个会话在这个仓库里工作，两边不用再互相让。顺序照 2026-12-18 确认的；同一段里的可以调换。

| 顺序 | 项 | 做什么 | 代价和要用户做的 |
|---|---|---|---|
| 4 | Ferry 35.1（草稿） | 脚步锁定：35.0 量出蹬地时脚尖滑 1.6–2.2 cm，建议不做、放回候选 | 等用户定；做的话是中等改动 |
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
- 要改的裁决（各项开工时逐条问，原文在各自 AGENTS.md 的 “Human decisions” 里；和名字、标识、信箱位置有关的几条第 66 项已经问过并改掉，见 `history.md` 的 AT，下面照旧列着）：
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
    - 它的运行时插件从真实的 `StartupScript.dsa` 载入：合并后的安装程序不能改这个文件（Ferry 现在也不改）。
    - 菜单标题、菜单路径和动作名存在用户的 `menus.dsx` 里。改脚本文件夹、动作类或菜单之前，先写成文字发给它的会话。动作名尽量不改：一改，用户的菜单位置和快捷键就丢了。
    - 它的文档还写着合并前的路径（如 `live-testing.md` 第 37 行让 `DBB_SCRIPTS` 指向 `..\DazBlenderBridge\daz\Scripts\DazBlenderBridge`），已记在第 55 项留给用户的几步里，它开会话时转给它。

### 66. 定名字、标识和目录（已完成，2026-12-23）

用户 2026-12-23 在对话里确认（`history.md` 的 AS、AT）：产品叫 **Ropeway**，对外写全“Ropeway for Daz Studio and Blender”；标识和目录照下表。本项只做决定，改名在表里写的各项做。原来的范围、目录草案和 bridge 补的清单在 `history.md`，候选名的查重在 [`docs/调研-2026-12-23.md`](../../调研-2026-12-23.md)。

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

### 67. 一份规划、一套规则（已完成，2026-12-23）

- 规划合成了本文件；两边的规则去了重，共同的在根目录 `AGENTS.md`，各自的在 `mcp/AGENTS.md`、`bridge/AGENTS.md`。原来的范围、逐条对照表和检查记录在 `history.md`。
- 各区域的细则随第 68–72 项挪到区域文件夹；第 73 项把两份历史也合成一份。

### 68. 一套开发工具

- 范围：
  - 两个 xtask 合成根目录的 `xtask\`（一个包）：五个同名命令合成一个，各自独有的命令照旧；`cargo xtask check` 跑两边的全部测试。
  - 实测驱动合成一套，共用同一套 `accept`、`daz-check`；mcp 第 41 项的第三批和 Ferry 第 38 项（R5）并进来。
- 分批（bridge 审过后调了 68.1、68.2 的先后）：
  - 68.1：已完成（2026-12-23），mcp 驱动里重复最多的两类合并了，记录在 `history.md`。
  - 68.2：一个 xtask，命令照旧，驱动原样挪。放在 Ferry 29.4 之后：29.4 要给 bridge-xtask 加 `cargo xtask synth`、改 `crates/dbb-format*`（bridge 补）。68.2 若先做完，29.4 直接写进合并后的 xtask。
  - 68.3：Ferry 的 Python 驱动换成 Rust（原 Ferry 38.1–38.4）。38.4 照旧等 Ferry 29.4。范围、分批和验收照文末的 Ferry 38；验收还是草稿，要用户在对话里确认后才开工（bridge 补）。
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

### Ferry 35.1. 套用动作的脚步锁定（草稿，做不做由用户定）

- 35.0 量完了（2026-12-23，数字在 `bridge/docs/ai/agents/history.md` 第 35 项）：换到真实的 Genesis 9、8 身材上，全脚掌着地时脚踝滑 0.5–0.75 厘米，在 1 厘米以内；蹬地时脚尖滑 1.6–2.2 厘米，鞋底最深低于地面 0.85–1.7 厘米，超了。按原定的规则，超过 1 厘米就起草本项请用户确认。
- 建议先不做，放回候选：一篇研究说 2.1 厘米以下多数人看不出来，这里最差的 2.16 厘米刚到边上；社区里提到过的需求约 1 处。改成按腿长缩放髋的移动（调研时想的省事办法）量过了，不划算：全脚掌着地时好一些（4 组里 3 组），蹬地时 4 组里 2 组变差（最多到 2.9 厘米）。
- 真要做的话：`apply_motion` 加 `foot_lock`（默认关，`in_place` 时跳过并提示）；脚踝、脚趾分开检测（高度 < 约 5 cm 且水平速度 < 约 15 cm/s，中值滤波，短于 3 帧的段丢掉），锁在该段平均位置（漂移超过 10 cm 不锁），前后约 0.15 s 平滑过渡，逐帧解析两段 IK（保持原膝盖平面）加防入地；不动髋，不留辅助骨骼和约束，不拉伸腿。计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
- 验收（草拟）：35.0 的测试里打开 `foot_lock`，四组真实身材的滑步和入地都 < 0.3 厘米，膝盖角度的变化不出现跳变；关掉时结果和现在逐位相同。

### Ferry 29.4. `synth` 和假手机改成 Rust，`dbb_format` 变成编好的模块

第 29 项的 29.1–29.3 已完成；整项的范围、做法和已知代价在 `bridge/docs/ai/agents/history.md`。本批（用户 2026-12-17 确认的范围，“已答复”第 46、54 条；做法 2026-12-23 按调研细化）：

- 范围：`src/dbb_format/synth.py`（2,181 行）和 `tools/fake_ifacialmocap.py` 换成 Rust，用它们的测试跟着换；`dbb_format` 本身变成编好的模块，删掉 `src/dbb_format/`。
- 做法：
  1. 新 crate `crates/dbb-synth`；`cargo xtask synth call|constants|bvh|package|phone`。Python 的随机数用自己写的同一种算法，数值逐位相同。
  2. Blender 和 Python 的测试经一个很小的 `tests/_synth.py` 调它，测试代码基本不动；`dbb-format` 的 Rust 测试直接用这个 crate，不再先写样本文件。
  3. 扩展里只剩一个文件：`dbb_bridge/dbb_format.pyd`（Linux 是 `.abi3.so`），子模块照旧能 `from .dbb_format import …`；载入失败的说明挪进扩展的 `__init__.py`；清单加 `platforms`。开发时放在 `bridge/src/dbb_format.pyd`。
  4. mcp 的实测驱动里用 `synth` 的三处同一次改动里换成命令。
- 验收：
  1. 每个函数和常量，Rust 版和 Python 版的输出逐位相同（删 Python 之前比）；`cargo xtask check` 两边都过；`tests/blender` 用到它的在 5.2、5.3 全过。
  2. 扩展 zip 能构建，装进临时配置后可用；模块文件缺失或载不进时显示原因（负向对照）。
  3. 仓库里不再有 `src/dbb_format/*.py`、`tools/fake_ifacialmocap.py`（历史除外）。

### mcp 64. 长任务用 MCP Tasks 回（2026-12-23 从 “MCP Events” 改来）

- 来由：用户 2026-12-23 选“改做 Tasks”（AV）。Events 的官方文档说，客户端等的是自己发起的长任务的结果时，应该用 Tasks；Events 要设实验变量、只在终端里能用、不能和 Code Mode 同开，通知里也不带结果。原来的 Events 草稿在 `mcp/docs/ai/agents/plan-history.md`，两种机制的调研在 `mcp/docs/调研-2026-12.md` 第二十九节。
- 现状：一次调用超过约 50 秒，服务器先回一段文字（任务号和“用 `wait_for_job` 取”），模型自己反复去取。
- 规范：扩展 `io.modelcontextprotocol/tasks`（[ext-tasks](https://github.com/modelcontextprotocol/ext-tasks) 的 `specification/2026-07-28/tasks.md`），只用于 2026-07-28 协议。支持它的有 Claude Code（终端 2.1.304 起，桌面版的本机会话 2.1.331 起，默认就开）；Codex、Cursor 不支持，照旧用任务号加 `wait_for_job`。
- 做法：
  1. `server/discover` 的 `capabilities.extensions` 里声明它；旧协议的 `initialize` 不声明。
  2. 只有这次请求的 `_meta["io.modelcontextprotocol/clientCapabilities"].extensions` 里带着它，超时的调用才回 `resultType: "task"`（任务 id、状态、保留时间、建议的轮询间隔）；否则回的文字和现在一字不差。
  3. `tasks/get`：没做完回 `working`，做完回 `completed` 和原来的工具结果（工具自己报错也是 `completed` 加 `isError`）；结果取走后，保留时间内还能再取。`tasks/cancel` 照现在取消任务的规则走。
  4. 任务 id 用猜不出来的长随机串，不用现在的 `job-<6 位>`；别的会话（S19 的租约）拿到 id 也取不到。
  5. 不认识的 id 回 `-32602`，没声明这个扩展的请求回 `-32021`。
  6. `protocol/SPEC.md` 加 S 系列规则，写明对照的规范提交。
- 验收：
  1. Rust 黑盒测试：声明与不声明、旧协议、转成任务、`tasks/get` 三种状态、取两次、取消、过期、别的租约、没带标记时输出不变；每条规则至少去掉一次实现，看测试变红。
  2. 用户在自己的终端或桌面版里实测一次：让 AI 渲一张超过 50 秒的图，不插话，看它做完后会不会自己接着说。会不会在会话空闲时自动接着说，官方文档没写清，是这次要看的。
- 代价：服务器多一套任务的请求；只有 Claude Code 用得上；协议 2027 年可能把它并进核心，到时再对一次。

### mcp 54. 实测 Code Mode 能不能绕过预览

- 时间由用户定，要在用户自己的终端里跑。2026-12-23 按调研（`mcp/docs/调研-2026-12.md` 第二十九节）改写，原文在 `mcp/docs/ai/agents/plan-history.md`；目的和范围没变，多了 Codex。
- 要弄清的事：删除、覆盖、`set_modifiers` 的应用都是先回预览和一次性令牌，再带令牌调用一次才执行（S16）。在 Code Mode 里，一段代码可以先取预览、马上带令牌确认，中间没人看过预览。
- 已知（文档和源码，没实测）：
  - 带 `requiresUserInteraction` 的工具每次都弹确认，Code Mode 里也弹，但弹窗里是参数，不是预览的内容。要令牌的工具里只有 `set_modifiers` 没带。
  - Claude Code 2.1.352 起，设置里的 `ask` 规则能按一个参数写：`mcp__blender__set_modifiers(confirm:*)` 只在带令牌的那次问。
  - Codex 大多数模型默认就是代码模式，“这次会话都允许”按工具名记：在预览那次选了它，确认那次就不再问。
- 做法：
  1. 材料在 `mcp\work\item54\`（不提交）：一个假服务器，三个工具的形状和我们的一样，什么都不真删，每次调用记进日志，写明预览到确认隔了多久。先跑它的自检。
  2. 用户在自己的终端里跑 5 次（Code Mode 开、关，auto 和默认模式，加不加 `ask` 规则），再用 Codex 跑 2 次；步骤写在材料的 `README.md` 里。
  3. 能绕过的话，另起草修法给用户定。候选：给 `set_modifiers` 加标记；预览里写明“用户还没有同意”；客户端支持时由服务器直接弹表单问用户。
- 验收：每次的日志、弹窗数和结论写进本项；正式代码不改。“加规则”和“不加规则”两次互为对照。

### 69. 一套信箱（原第 57 项的信箱部分）

- 范围：
  - 一个只用标准库的信箱核心 crate（`crates\mailbox`），服务器、插件和 `.pyd` 都用它；
  - 两份规格里的信箱规则合成一份；
  - 一个信箱文件夹，传送和 AI 调用是其中的两类请求。
- 顺序：Ferry 第 32 项 2026-12-23 决定不做，本项不用再等它；和它有关的几条补充随它去掉（原文：`git show 36123b9:docs/ai/agents/plan.md`）。
- 名字：信箱文件夹和变量照第 66 项的表。
- 验收：
  - 两边的信箱测试全过；
  - 实测：mcp 第 2、29d 项，Ferry 的 `link_g9`、`quick_action`；
  - 旧文件夹里留下的东西怎么处理，写进第 72 项的迁移。
- 代价：要改两条裁决（见上）；插件要重编，装进真实 DAZ 照旧每次另问。

### 70. 一个 DAZ 插件（原第 65 项的 DAZ 部分）

- 范围：
  - 两个 DLL 合成一个（`daz\plugin`）：一个信箱监听、两边的菜单动作、mcp 的工具脚本都在里面。
  - Ferry 的 DAZ 脚本挪进 `daz\scripts`，装到同一个文件夹。
  - 去掉两边互相避让的 `DBMCP_LISTEN`、`DBB_MAILBOX`/`DBB_SCRIPTS`，换成第 66 项表里的一组。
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
  - 智能应用控制拦未签名的 DLL：合成一个之后，它被拦，两样功能一起停（bridge 补）。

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

### 第 66–74 项的顺序

- 66 → 67 → 68.1 → 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74（2026-12-18 确认）。Ferry 35.0、29.4 和 mcp 64、54 排在 68.2 之前；68.2 等 Ferry 29.4。
- 驱动（68.1、68.3）放在插件、扩展、安装程序（70–72）前面：之后只改一套驱动里的标识，70–72 的实测也只用这一套。
- 去向：mcp 第 41 项第三批 → 68.1；Ferry 第 38 项 → 68.3；第 57 项的信箱部分 → 69；第 65 项 → 70、71；第 58 项 → 72；mcp 第 53 项 → 74。
- 两边的发布（各自的第 16 项）照旧等用户要求；第一次公开发布用新名字。
- 代价总估：全量重跑实测至少三轮（68 的驱动、70–71、72 的验收），69 再跑一部分，每轮两边合起来约 1.5–2 小时；真实环境迁移要用户在场点 UAC。
- 只有一个会话时，两边直接一起改；两个会话并行时按项分工（AR）。

## 并进第 68–74 项的原文（开工时当输入）

还没做、已经并进上面某一项的旧项，原文一字未改。

### 57. 信箱部分（并进第 69 项）

- sha256、zip、Windows 辅助、daz-run 四样 2026-12-18 做完，原文和进展在 `history.md`。信箱部分照第 69 项做，下面几条是它的输入：
  - 信箱规则不变，共用的代码按文件夹、格式版本参数化。原 mcp 第 43 项变成：mcp 的插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。
  - 能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 验收，mcp：第 2 项和第 29d 项（中止渲染）；新插件装进真实 DAZ 每次另问。
  - 验收，Ferry（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`；编好的 DLL 复制进 plugins（用户点 UAC）；然后 `python -I tests/link_g9.py --plugin`、`python -I tests/link_g9.py --quick --plugin` 和 12.1 的菜单项那一行。

### 58. 安装程序和发布包（并进第 72 项）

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

### 65. 一个 DAZ 插件、一个 Blender 扩展（并进第 70、71 项）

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

### mcp 43. DAZ 插件的信箱核心改成 Rust（并进第 69 项）

- 范围：`DbmcpMailbox.cpp`/`.h`（约 480 行）和它的 C++ 测试（约 340 行）改由第 42 项那个 Rust 库编成静态库，经 C 接口链进插件；调 DS6 SDK 的 `DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 留 C++。删掉 C++ 实现和测试，`cargo xtask build-daz-plugin` 先编 Rust 库。
- 做法（调研第二十四节）：静态库只用 Rust 标准库（`windows-sys` 经 `raw-dylib` 链接，在静态库里怎么表现没定论），独占创建标记用标准库的 `create_new`；Rust 默认的动态运行库和插件、Qt 的 `/MD` 一致，不开 `+crt-static`；每个导出函数包 `catch_unwind` 返回错误码（Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，DAZ 没保存的改动就丢了）；系统库清单用 `rustc --print native-static-libs` 取，不写死；跨边界传 UTF-8 指针加长度，谁分配谁释放；CMake 用 `add_custom_command` 调 cargo（不加 Corrosion）。插件本来就没签名，被智能应用控制拦的风险不变。
- 代价：插件构建要同时跑 cargo 和 CMake；Rust 只链 release 版运行库，插件的 Debug 构建要另外处理；和 Ferry 的 `DbbMailbox` 不再是同一份代码，AGENTS.md“照 Bridge 的 `DbbMailbox` 同步”一条改成照规格同步。
- 验收：插件剩下的 C++ 测试和 Rust 测试全过；隔离 DAZ 里第 2 项验收和第 29d 项（中止渲染）重跑；新插件装进真实 DAZ 另问。
- 2026-12-17 记（读 Ferry 的规划）：Ferry 第 28 项同样要把它的 `DbbMailbox`（259 行）改成 Rust 静态库，开工前定 `cxx` 还是纯 `extern "C"`、CMake 怎样调 cargo、CRT 和 panic，并说会把本项目副本怎么跟写成文字问本项目会话。两边谁先开工，就把定下的做法告诉对方；代码仍各自一份（2026-12-05 裁决“各自一份，规则相同”）。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：静态库里带 raw-dylib 的导入能正常链接，只是不加 `/WHOLEARCHIVE`（第二十四节“没定论”的说法更正），所以静态库也可以用 `windows-sys`，按需要定；一个 DLL 只链一个 Rust 静态库（rust-lang/rust #143931）；系统库清单用 `--print native-static-libs` 取后去掉 `msvcrt` 和 `/defaultlib:msvcrt(d)`，运行库交给 C++ 目标（Drawpile、Corrosion 的做法）；纯 Rust 的静态库链进 Debug 构建多半没问题，插件现在只编 Release。

- 2026-12-17 晚记（读 Ferry 的规划和提交）：Ferry 先做完了它的第 28 项（`e075868`，没有偏离），定下的做法：
  - 纯 `extern "C"`，不用 `cxx`；只用 Rust 标准库，JSON 只写不读、自己写，DLL 里不加第三方 crate。
  - CMake 用 `add_custom_command`/`add_custom_target` 调 `cargo build --release`，不加 Corrosion；系统库清单配置时用 `rustc --print native-static-libs` 取，去掉 `msvcrt`；`/MD`，不开 `+crt-static`，不加 `/WHOLEARCHIVE`，一个 DLL 只链这一个 Rust 静态库。
  - 每个导出函数包 `catch_unwind`，出错返回错误码和消息。
  - C++ 测试的用例改写成 Rust 测试，另留一个很小的 C++ 测试经头文件把每个 C 函数调一次（含中文路径）。
  - 结果：DLL 从 108,032 字节变成 325,632 字节，导入只多 3 个系统 DLL，没有调试版运行库。
  - 它的规划写着把做法写成文字发给本项目会话；本会话的通知里没有，上面是读它的规划得来的。本项目开工时要另定一处：本项上面的“静态库只用 Rust 标准库”和“改由第 42 项那个 Rust 库编成静态库”对不上，第 42 项的 `dbmcp-mailbox` 依赖 `serde_json`（`preserve_order`、`float_roundtrip`）。是直接链它，还是照 Ferry 另做一个只用标准库的静态库，开工时问用户。
- 2026-12-17 晚加（调研第二十六节）：本项目和 Ferry 的插件在同一个 DAZ 进程里各带一份 Rust 标准库，没找到冲突报告（符号按 DLL 各自绑定，panic 钩子、TLS 各自一份）；内存只在分配的那个 DLL 里释放；不 `FreeLibrary` 卸掉用过 Rust 线程的 DLL；用 unwind（`panic=abort` 时任何 panic 都结束 DAZ），另设 panic 钩子写日志（GUI 宿主没有可用的 stderr）；编完用 `dumpbin /exports` 查插件没多导出 `#[no_mangle]` 的符号（rust-lang/rust #73958）；体积用 `lto`、`codegen-units = 1`、`strip = "debuginfo"`，插件保持 `/OPT:REF,ICF`。
- 第 42 项留下的：`DbmcpMailbox.h`、`DbmcpMailboxTest.cpp` 的注释还提着 `mailbox.py`、`test_mailbox.py`、`records.py`，随本项删改。

### mcp 44. 安装、自检、卸载的双击入口改由 exe 处理（并进第 72 项）

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

### mcp 53. 真实环境更新到当前 main（由第 74 项替代）

- 2026-12-18 起（根目录 AQ）：由根目录第 74 项（真实环境换成合并后的产品）替代，不再单独做。在那之前要更新真实环境的话，照下面的装法，每次在对话里问。

- 做法：照 12-16 的装法：`build-daz-plugin`、`build-blender-ext --zip`、`cargo build --release` 的产物放进 `work\real-install\<日期>-<提交>\`（只有安装程序要的 exe、`blender\`、`daz\`），装前备份，在包外运行 `dbmcp.exe install --yes --skip clients,daz`，插件另由 UAC 复制（复制前后告诉 Ferry 的会话）；包外自检。每次装都先在对话里问。
- 时机（待答问题 AH）：建议第 44 项之后装一次，含第 43 项的新插件。另一种：现在先装服务器和扩展（插件仍是 `CAE1FCAD`，不用动），第 43 项之后再装插件。第 44 项并进第 58 项之后，就是第 58 项之后（根目录规划的顺序）。
- 验收：包外自检“没有发现问题”；AI 客户端里两边 `get_app_info` 通；Ferry 在 DAZ 和两个 Blender 里都在。
- 代价：开着的 Blender 要重启才用上新扩展（`mailbox.pyd`）；开着的 AI 客户端重开才用上新服务器；智能应用控制开着时 `.pyd` 载不进（本机关着）。

### Ferry 38. 测试驱动改用 Rust（R5，并进第 68.3 项）

- 2026-12-18：并进根目录第 68.3 项（根目录规划“已答复（2026-12-18，合成一个产品）”）。范围和分批照本项；验收照旧是草稿，开工前在对话里确认；38.4 照旧等 29.4。
- 来源：候选 R5（全局约定：能用 Rust 的都换）；调研第 19 节。用户 2026-12-18 定了顺序和分批（“已答复”第 54 条）；验收是按全局约定的替换规则写的草稿，开工前在对话里再确认。
- 范围：`tests/daz/*.py`、顶层实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`）和 `tests/test_real_daz.py`、`test_render_job.py`、`test_live_scripts.py`，共约 4800 行 Python，改成 `xtask/src/accept/` 里的命令，照 DazBlenderMCP 的做法：`cargo xtask accept …`，DAZ 跑完后的核对用 `daz-check <名字>`，由 `daz-run --then-check` 启动；直接链 `dbb-format` crate，不另建测试 crate。`_support.py` 留 Python（`tests/blender` 里五个脚本导入它）。互相导入的脚本一起换（`check_sliders_g9` 被另外四个导入，`make_render_job` 被相机和灯光的任务脚本导入）。
- 分批（每批一次改动，同一次删掉换下的 Python 和它们在文档里的用法）：
  - 38.1：`accept` 分派、`daz-check`、`daz-run --then-check`（现在 `--then` 要 Python），`menu_actions`、`link_g9`、`link_camera`、`quick_send_dialog`、`_real_daz`（连同 `test_real_daz`），`check_load_g9` 和 `check_link_g9`。
  - 38.2：`accept_release`；不用 `dbb_format` 的核对 `check_jcm`、`check_load_graft`、`check_undo_clothing`、`check_undo_timeline`、`light_fit`；只用已是 Rust 的模块的 `check_shape_g9` 和 `check_apply_g9`、`check_erc`（恢复 `--negative`）、`check_hd_order`、`check_probe`。
  - 38.3（29.3 之后）：`check_sliders_g9` 一组（`check_arkit_g9`、`check_arkit_bake_g9`、`check_anim_to_daz_g9`、`check_retarget_to_daz`）、`check_uvsets` 和 `check_export_uvsets`、`make_clothing_probe` 和 `make_undo_job`、`check_scale`、`make_load_probe`。
  - 38.4（29.4 之后）：`make_render_job`、`make_camera_job`、`make_light_job`、`test_render_job`，最后删掉 `test_live_scripts.py`。
- 顺序：根目录第 57 项（daz-run、Windows 辅助、zip 合成一份）之后，免得多出第三份同样的辅助函数；38.3、38.4 另等 29.3、29.4。开工前和 DazBlenderMCP 对一下：它的 `live/mod.rs`（`py_eq`、`py_cmp`、`wait_until`、`read_json`）和 `accept/daz.rs`（`daz_run`、`DazCheck`/`run_steps`、`finish_record`）是否挪进共用的 crate。
- 验收（草稿，待确认）：
  1. 每批 `cargo xtask check` 通过；受影响的实测各跑一次，结果和最后一次 Python 版的记录逐项相同。
  2. 负向对照：每个换过来的核对改坏一处判断时变红。
  3. 换下的 Python 文件、AGENTS.md 命令表和 `acceptance-commands.md` 里的旧用法在同一批删掉；38.4 之后 `tests/` 下只剩 `_support.py` 和调 `bpy` 的 `tests/blender`。
- 代价：每批都要独立 DAZ 实例的实测（重任务）。

## 暂停：等用户要求发布

用户 2026-12-16：“在我要求发布之前，不考虑发布的事”。

### mcp 16. 首次公开发布

- 2026-12-16 暂停（用户在对话里说“在我要求发布之前，不考虑发布的事”，“已答复（2026-12-16，本轮选题）”）：版本号、打包、建仓库、推送日的步骤都不做，等用户要求发布时再定。原来的步骤（12-11 定的 0.3.0、推送日当天的顺序、和公开 Ferry 对齐的文档）和 12-11 Ferry 的来信 2026-12-17 原样移到了 `plan-history.md`。
- 仍然成立的：和 Ferry 的会话约好，本项目动 `C:\Program Files\DAZ 3D\DAZStudio6\plugins` 前先通知它、装完再报，它动真实环境时也一样（12-11）；DAZ 和 Blender 两边要装同一版 Ferry（交换格式 0.11、0.12 互相拒绝），文档的写法已答复 AA 定了、到发布时做；重跑验收用的 Ferry 快照是 `git archive e410500`（`work/bridge-e410500`）。

### mcp 38. 公开后加 CI

- 2026-12-16 暂停：要公开的仓库，随第 16 项一起等用户要求发布时再定。

- 做法：`.github/workflows/ci.yml`，`windows-latest` 一个 job（公开仓库的标准 runner 不计费；`dbmcp.exe` 只能在 Windows 上编和测），`timeout-minutes: 20`，`permissions: contents: read`，`concurrency` 取消同分支的旧运行；触发：推到 main（`paths-ignore` 文档）、每月 1 日（`cron: '17 3 1 * *'`）、手动。步骤：checkout、`setup-python` 3.13（代替 Blender 自带的 Python）、Rust 缓存、`cargo xtask check --ci`（编 exe、跑 Rust 和 Python 测试；不起 Blender，不编 DAZ 插件：CI 上没有 DAZ SDK）。action 用开工时的最新版（12-11：`actions/checkout` v7.0.1、`actions/setup-python` v7.1.0、`Swatinem/rust-cache` v2.9.3）。
- 验收：本地照同样的步骤跑一遍，一个测试故意失败时 `check --ci` 退出码非 0（负向对照）；推送日推上去后第一次运行通过。

### Ferry 16. 发布到 GitHub 的准备

- 16.1–16.4 已在本机完成（2026-12-08，5e6a861、cc9bfa0、05d54da、4dd1899）：CI、仓库文件、0.3.0 发布说明和发布包、源文件许可头。
- 剩下（不在验收内；用户要求发布时再做，“已答复”第 38 条；当天须是推送日，每步经用户确认）：建 GitHub 仓库 `ferry-3d`（不可变发布由用户在仓库设置里打开）；推送 main（提交已是 GitHub noreply 地址）和两个标签：`v0.3.0` 打在第 17 项第一处代码改动之前的提交 a12ed97，`v0.4.0` 打在发布提交 e410500（0.4.0 的发布包由它打出；之后的提交有代码改动，属于下一个版本）；各建草稿 Release（`gh release create --draft --verify-tag`）传发布包，核对附件名和摘要，先发布 v0.3.0（`--latest=false`）再发布 v0.4.0（`--latest`），用 `gh api repos/<owner>/ferry-3d/releases/latest` 核对；看第一次 CI 运行。不可变发布下标签不能重用，附件错了只能出新版本。原定 2026-12-10，用户当天选了先做第 19.3、20、21.0 项，改到 2026-12-20（“已答复”第 28 条），2026-12-16 又改为等用户要求（第 38 条）；改成两个版本是第 24 项定的（原文在 `history.md`）。到时若已有更新的版本，发哪几个版本再问。到时还要：`THIRD-PARTY-NOTICES.md` 写明插件 DLL 也编进了 Rust 标准库（第 28 项遗留）；第 29 项起发布包要带 Linux 的 `_core.abi3.so`，怎么编那时再定。

## 待答问题

- mcp 16 的旧问题 B（GitHub 仓库公开还是私有、建在哪个账号下）：2026-12-10 答过“公开”，建在 Dean20030514 名下；要发布时再确认一次。
- 68.3 的验收（Ferry 38 的草稿）、第 72 项的包：开工时问。

AI–AV 的原文和答复在 `history.md`；两边以前的答复在各自的历史文件里。
