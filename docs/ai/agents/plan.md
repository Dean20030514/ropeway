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
| 4 | mcp 64 | MCP Tasks：代码、测试和 `claude -p` 实测做完了（2026-12-23） | 只剩用户在自己的终端或桌面版里试一次 |
| 4 | mcp 54 | 实测 Code Mode 能不能绕过预览 | 要用户在自己的终端里跑 |
| 11 | 73 | 名字、文档和剩下的挪动 | 全仓库改路径 |
| 12 | 74 | 真实环境换成合并后的产品 | 每一步在对话里问，UAC 由用户点 |

暂停，等用户要求发布：mcp 第 16、38 项，Ferry 第 16 项。

## 候选（2026-12-23 从三处合到这里）

还不是规划项；选中的先起草范围和验收，用户确认后才排进去。编号沿用原来的，做完或排进规划的删去。

| 编号 | 做什么 | 2026-12-23 核对的结果 | 代价 |
|---|---|---|---|
| 逆1 | 量 C++ 整块读取（权重、形变、顶点）比脚本快多少，稳定超过约 1 s 才谈下沉 | 没变。没有选进第 70 项，所以那次重编没有带测量入口 | 中：重编插件、隔离 DAZ，复制 DLL 要点 UAC |
| B3 | DAZ 自带衣服的网格平滑在 Blender 里近似（需求约 5） | 没变 | 中 |
| B7 | aniBlock、材质和灯光的动画（需求约 4） | 没变；aniBlock 没有公开的解析实现 | 大 |
| B6 | 身材滑块全勾时的导入和播放性能（需求 1–2） | 没变 | 中 |
| B2、B4 | 灯光从 Blender 回 DAZ；色调映射更像 Iray（需求都是 0） | 没变 | 中 |
| B8 | 用真实的面捕录制、Mixamo FBX 核对 | 等用户提供文件 | 小 |
| HD | 查 Ferry 8.3 的 HD 检查（`check_hd.py`）为什么有点超限 | 2026-12-23 第 71 项时发现：Blender 5.2.6 和 5.3.1 里姿势归零后，161 万个点有 16 个差到 0.0038 cm（限 0.001 cm）；导入时写进去的误差仍是 0.00004 cm。第 71 项之前的扩展结果一样，从什么时候开始的没查。肉眼看不出 | 小：先查是检查没归零干净还是扩展的事 |
| s | 对照下一版 MCP 规范 | 2027-03-30 才出，之前不用做 | 小 |
| 维护 | 清理 `bridge\work`（2.7 GB，其中 `daz-runs` 2.6 GB） | 依赖、Rust、Blender 都是最新稳定版（`libc` 2026-12-23 升到 0.2.192）。`bridge\work\target.old56`、`mcp\build\rust.old56` 已经不在了 | 小；清单先给用户看 |

B 开头的是 Ferry 规划原来的功能候选第 2–4、6–8 条。逆2–逆5 属于 `DAZ汉化`，在它自己的规划里。

逆1 的依据和验收雏形在 [`docs/调研-逆向-2026-12-18.md`](../../调研-逆向-2026-12-18.md) 第五节。

已拒绝，不再每轮提：DAZ 4.24、DazScriptServer、写 `.dhdm`、DIM 包、extensions.blender.org、代码签名、发布告（Ferry `history.md` 的“已答复”第 2、8、10、15、20 条）。

### 剩下的非 Rust 代码（全局约定每轮列出；非空行，2026-12-23 数）

- 能换的都换完了：mcp 插件的 C++ 信箱核心（第 69 项）、五个 `.cmd`（第 72 项）。
- 调宿主 API，留原语言：Blender 扩展 13,931 行 Python（第 71 项起是一个）；DAZ 端脚本 8,819 行；DAZ 插件的 C++/Qt 约 850 行；在 Blender 或 DAZ 里跑的测试（Ferry `tests/blender` 17,552 行 Python，两边 `.dsa` 16,596 行）；mcp 的 `daz_stub.js` 和要在 Blender 自带 Python 上跑的测试。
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
  | 安装程序 | `dbmcp.exe install`（在 `rust/src` 的 5,986 行里），加三个 `.cmd` | `ferry-install.exe`（`packaging/` 3,134 行），加两个 `.cmd` |
  | 实测驱动 | `cargo xtask accept`（Rust，`xtask/src/accept`） | 同一个 `accept`（`xtask/src/accept/bridge`，68.3 起；换掉了 4,881 行 Python） |
  | 测试 | `rust/tests` 6,994 行，`tests` 9,180 行 | `tests/blender` 17,552 行 Python，在 Blender 里用 bpy 跑（宿主语言，留 Python）；`tests/daz` 15,074 行 `.dsa`/`.js`，留着 |
  | 规则和规划 | AGENTS.md 22,759 字节，规划 80,153 字节 | AGENTS.md 22,657 字节，规划 75,148 字节 |
  | CI | 没有（只在 Windows 上编和测） | 根目录 `.github/workflows/ci.yml`（68.2 挪过来）：Linux 上测 Ferry 这一侧 |
  | 真实环境 | 开发版 `cd7af55`：服务器、Blender 5.2 和 5.3 里各一份扩展、插件 `CAE1FCAD`；五个 AI 客户端已登记 | Ferry 0.4.0：5 个脚本、DLL `29DED2AC`、扩展 `dbb_bridge` 0.4.0（在 Blender 5.2、5.3 两个配置里启用）；安装记录 `%LOCALAPPDATA%\Ferry\install.json`（版本、安装时间、DLL 路径、脚本文件夹和 5 个文件的 SHA-256、两个 `blender.exe` 的路径；扩展没记哈希和配置路径） |

  只有一份、但第 66 项的目录要给它位置的：交换格式，`crates/dbb-format` 25,556 行、`crates/dbb-format-py` 5,968 行、`format/SPEC.md`。

  表里 bridge 一列，以及“测试”“CI”两行和交换格式这一段，12-18 由 bridge 的会话照代码核对、补充（bridge 补）。

  已经是一份的：仓库和历史（第 55 项）、Cargo 工作区（第 56 项）、根目录 `crates\` 里的 sha256、zip、win、daz-run（第 57 项）、规划和规则（第 67 项）、开发工具 `xtask\`（68.2）、信箱（第 69 项：规格 `spec\MAILBOX.md`，核心 `crates\mailbox`、`crates\mailbox-c`，一个文件夹）。
- 要改的裁决（各项开工时逐条问，原文在各自 AGENTS.md 的 “Human decisions” 里；和名字、标识、信箱位置有关的几条第 66 项已经问过并改掉，见 `history.md` 的 AT，下面照旧列着）：
  - Ferry 2026-12-07：公开名 Ferry；扩展 id `dbb_bridge`、`dsp_DazBlenderBridge.dll`、`DBB_*` 变量和公共接口都不改名；发布包带 `install.cmd`/`uninstall.cmd`。
  - Ferry 2026-12-08：GitHub 仓库名 `ferry-3d`。
  - mcp 2026-12-05：`protocol/SPEC.md` 各自一份（同日再确认“继续各自一份”）；信箱文件夹 `%USERPROFILE%\.dazblendermcp\mailbox`。第 69 项已经改掉。
  - mcp 2026-12-07：发布包带三个 `.cmd`；服务器装到 `%USERPROFILE%\.dazblendermcp\server`。
  - 根目录 2026-12-17（AJ、AL）：两个子目录并列，两边各留规划，两个会话并行。
  - bridge AGENTS.md 里给 mcp 用的公共接口：Blender 端的第 71 项起是同一个扩展里的内部接口，那一节已改写；DAZ 端的照旧列着。
  - bridge 补：
    - Ferry 2026-12-05：用自己的 C++ 插件做通道，信箱规格在 Ferry 的 `format/SPEC.md`；复制 Ferry 自己编的 DLL 的长期许可；DAZ 端界面留英文，由 DAZ汉化 翻译（这一条建议保留）。
    - Ferry 2026-12-07 还有：不做 DIM 包；扩展只经 GitHub Releases 发；GPLv3 第 7 条例外，发布包带编好的 DLL。
    - Ferry 2026-12-08 还有：第一个公开版本 0.3.0（由第 66 项的版本规则替代）；提交用 GitHub 的 noreply 地址（第一次推送前改写历史）；不可变的 release；不做代码签名。
    - Ferry 2026-12-17（第 29 项）：编译模块直接放进扩展文件夹，一个 zip 里同时带 `.pyd` 和 `.abi3.so`，不用 wheel。第 71 项定：保留。
- 各项共同的做法：
  - 每合一样，就在根目录的最终位置做出合并后的那一份。同一次改动里删掉两边的旧实现、测试和文档里的旧用法（全局约定：不留两套并行的实现）。`mcp\`、`bridge\` 里剩下的，由最后一项挪完。
  - 每项开工前照旧调研（GitHub、论坛）。做法和验收开工时可以细化，改范围要先问。
  - 重任务两边合起来一次只跑一组。动真实环境的每一步都在对话里问（第 74 项）。
  - DAZ汉化（12-18 bridge 更正、补充）：
    - 它的扫描器（`tools/scan_daz.py`）读的是 DAZ 自己的资源。Ferry 的字符串靠运行时检查发现（`tools/test_runtime.ps1` 找没有译文就画出来的字），不读 Ferry 的脚本文件夹（第 70 项起是 `daz/scripts`）；它的译文里还没有 Ferry 的条目。
    - 真正连着的：它给自己启动的每个 DAZ 设 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`（一个空文件夹）和 `DBMCP_LISTEN=0`（它的 AGENTS.md 第 23 行）。第 69、70 项改了名，旧名照认，它不用跟着改；以后不再认旧名时，它启动 DAZ 的办法要在同一步跟着改，先告诉它。它的 `Zh*` 实例也载入我们的 DLL。
    - 它的运行时插件从真实的 `StartupScript.dsa` 载入：合并后的安装程序不能改这个文件（Ferry 现在也不改）。
    - 菜单标题、菜单路径和动作名存在用户的 `menus.dsx` 里。改脚本文件夹、动作类或菜单之前，先写成文字发给它的会话。动作名尽量不改：一改，用户的菜单位置和快捷键就丢了。
    - 它的文档还写着合并前的路径（如 `live-testing.md` 第 37 行让 `DBB_SCRIPTS` 指向 `..\DazBlenderBridge\daz\Scripts\DazBlenderBridge`），已记在第 55 项留给用户的几步里，它开会话时转给它。

### 66. 定名字、标识和目录（已完成，2026-12-23）

用户 2026-12-23 在对话里确认（`history.md` 的 AS、AT）：产品叫 **Ropeway**，对外写全“Ropeway for Daz Studio and Blender”；标识和目录照下表。本项只做决定，改名在表里写的各项做。原来的范围、目录草案和 bridge 补的清单在 `history.md`，候选名的查重在 [`docs/调研-2026-12-23.md`](../../调研-2026-12-23.md)。

| 是什么 | 旧 | 新 | 在哪项改 |
|---|---|---|---|
| 产品名 | Ferry、DazBlenderMCP | Ropeway | 73 |
| DAZ 插件 | `dsp_DazBlenderBridge.dll`、`dsp_DazBlenderMCP.dll`；`DzPlugin` 名和日志前缀 `DazBlenderBridge`、`DazBlenderMCP` | `dsp_Ropeway.dll`；`Ropeway` | 70（已改） |
| DAZ 脚本文件夹 | `Scripts\DazBlenderBridge` | `Scripts\Ropeway` | 70（已改） |
| Blender 扩展 id 和名字 | `dbb_bridge`（Ferry）、`dazblender_mcp` | `ropeway`（Ropeway） | 71 |
| 信箱 | `<GetTempPath>\DazBlenderBridge\mailbox`、`%USERPROFILE%\.dazblendermcp\mailbox` | `%USERPROFILE%\.ropeway\mailbox` | 69（已改） |
| 安装位置和记录 | `%USERPROFILE%\.dazblendermcp`、`%LOCALAPPDATA%\Ferry\install.json` | `%USERPROFILE%\.ropeway\` | 72 |
| 程序 | `dbmcp.exe`、`ferry-install.exe`、五个 `.cmd` | `ropeway.exe` | 72 |
| 发布包 | `Ferry-<版本>.zip`、mcp 的发布包 | `Ropeway-<版本>.zip` | 72 |
| GitHub 仓库（还没建） | `ferry-3d` | `ropeway` | 发布时 |
| 版权行 | “… and Ferry contributors”、“… and DazBlenderMCP contributors” | “… and Ropeway contributors” | 73 |

环境变量（旧名至少再认一个版本，新旧都设时用新的）：

| 旧 | 新 | 在哪项改 |
|---|---|---|
| `DBB_MAILBOX`、`DBMCP_MAILBOX` | `ROPEWAY_MAILBOX` | 69（已改，旧名还认） |
| `DBMCP_LISTEN` | `ROPEWAY_LISTEN` | 69（已改，旧名还认） |
| `DBMCP_PRESENCE_LOG` | `ROPEWAY_PRESENCE_LOG` | 69（已改，旧名还认） |
| `DBB_SCRIPTS`（传送的脚本在哪） | `ROPEWAY_SCRIPTS` | 70 |
| `DBMCP_SCRIPTS`（调试用：工具脚本的替身） | `ROPEWAY_TOOL_SCRIPTS` | 70 |
| 构建和测试用的（`DBB_BLENDER_ROOT`、`DBMCP_QT_DIR` 等） | 同名的 `ROPEWAY_*`，不留旧名 | 68.2（已改；`ci.yml` 里的 `DBB_BLENDER_ROOT` 随第 69 项换掉） |

- 旧名为什么要再认：DAZ汉化 的 `Zh*` 实例靠这四个变量让我们的 DLL 避开用户的真实信箱；新 DLL 不认旧名的话，它一跑测试就会监听真实信箱。第 70 项动手前先告诉它的会话。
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
  - 两个 xtask 合成根目录的 `xtask\`（一个包）：已完成（68.2）。
  - 实测驱动合成一套，共用同一套 `accept`、`daz-check`；mcp 第 41 项的第三批和 Ferry 第 38 项（R5）并进来：已完成（68.1、68.3）。
- 分批（bridge 审过后调了 68.1、68.2 的先后）：
  - 68.1：已完成（2026-12-23），mcp 驱动里重复最多的两类合并了，记录在 `history.md`。
  - 68.2：已完成（2026-12-23），一个 xtask，CI 挪到了根目录，记录在 `history.md`。
  - 68.3：已完成（2026-12-23），Ferry 的 Python 驱动换成了 Rust（原 Ferry 38.1–38.4），记录在 `history.md`。
  - 不换的：`tests/blender` 的 Python 和 `tests/daz` 的 `.dsa`/`.js` 在宿主里跑，留着。
- CI 在 Linux 上从根目录跑 `cargo xtask check --require-blender` 和 `cargo xtask build-blender-ext --zip`，后面各项改完都要照常能跑。
- `ci.yml` 里还没改的，第一次推送之前要再问用户：只改 `mcp\` 的提交也会触发，而 Linux 上测不到 mcp。可以用 `paths:` 排除 `mcp/**`，或者另加 mcp 的 Windows 任务（mcp 第 16 项）。触发路径和 `DBB_BLENDER_ROOT` 两条随第 69 项改掉了。
- 验收：
  - 68.1、68.2、68.3 都已验收，见 `history.md`。本项只剩上面 `ci.yml` 的一条。

### Ferry 35.1. 套用动作的脚步锁定（草稿，做不做由用户定）

- 35.0 量完了（2026-12-23，数字在 `bridge/docs/ai/agents/history.md` 第 35 项）：换到真实的 Genesis 9、8 身材上，全脚掌着地时脚踝滑 0.5–0.75 厘米，在 1 厘米以内；蹬地时脚尖滑 1.6–2.2 厘米，鞋底最深低于地面 0.85–1.7 厘米，超了。按原定的规则，超过 1 厘米就起草本项请用户确认。
- 建议先不做，放回候选：一篇研究说 2.1 厘米以下多数人看不出来，这里最差的 2.16 厘米刚到边上；社区里提到过的需求约 1 处。改成按腿长缩放髋的移动（调研时想的省事办法）量过了，不划算：全脚掌着地时好一些（4 组里 3 组），蹬地时 4 组里 2 组变差（最多到 2.9 厘米）。
- 真要做的话：`apply_motion` 加 `foot_lock`（默认关，`in_place` 时跳过并提示）；脚踝、脚趾分开检测（高度 < 约 5 cm 且水平速度 < 约 15 cm/s，中值滤波，短于 3 帧的段丢掉），锁在该段平均位置（漂移超过 10 cm 不锁），前后约 0.15 s 平滑过渡，逐帧解析两段 IK（保持原膝盖平面）加防入地；不动髋，不留辅助骨骼和约束，不拉伸腿。计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
- 验收（草拟）：35.0 的测试里打开 `foot_lock`，四组真实身材的滑步和入地都 < 0.3 厘米，膝盖角度的变化不出现跳变；关掉时结果和现在逐位相同。

### mcp 64. 长任务用 MCP Tasks 回（只剩用户试一次）

- 2026-12-23 做完代码、测试和自动实测，原来的范围和结果在 `mcp/docs/ai/agents/plan-history.md` 第 64 项。
- 还没做的是验收第 2 条：用户在自己的终端或桌面版里，让 AI 渲一张超过 50 秒的图，不插话，看它做完后会不会自己接着说。`claude -p` 里真的渲了两次，都是自己接着说的；交互式会话没试过。用户真实环境里装的还是旧的服务器，要等下次装新版（装之前照规则先问）之后才能试。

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

### 69. 一套信箱（已完成，2026-12-23）

- 规格 `spec\MAILBOX.md`，核心 `crates\mailbox`，两个插件经 `crates\mailbox-c`（Rust 静态库）用它；传送和 AI 调用是同一个文件夹 `%USERPROFILE%\.ropeway\mailbox` 里的两类请求。原来的范围、用户的答复和检查记录在 `history.md`。
- 真实环境没有换：装着的仍是旧版，两边各用自己的旧文件夹，到第 74 项一起换。只换其中一样会让它和另一头互相看不见。

### 70. 一个 DAZ 插件（已完成，2026-12-23）

- `daz\plugin` 编出 `dsp_Ropeway.dll`，两边原来的两个 DLL 不再有；Ferry 的 DAZ 脚本在 `daz\scripts`，装到 `Scripts\Ropeway`；所有版本号是 0.5.0（没有发布）。原来的范围、用户的答复、检查和合并前后的启动时间、内存在 `history.md`。
- 真实环境没有换：装着的仍是旧版的两个 DLL 和旧脚本文件夹，到第 74 项一起换。新旧 DLL 不能同时在 `plugins` 里。

### 71. 一个 Blender 扩展（已完成，2026-12-23）

- `blender\ropeway`（id `ropeway`，名字 Ropeway）：两边原来的两个扩展不再有；一个监听、一个编译模块 `dbb_format`、侧栏一个标签。`blender -b --command dbmcp` 改成 `--command ropeway`。原来的范围、检查和实测在 `history.md`。
- 真实环境没有换：Blender 5.2、5.3 里装着的仍是旧版的两个扩展，到第 74 项一起换。旧扩展还启用着时新扩展不工作，侧栏写明是哪一个。

### 72. 一个安装程序和发布包（已完成，2026-12-23）

- 一个发布包 `Ropeway-<版本>.zip`，一个安装程序 `ropeway.exe`（也是 MCP 服务器）：双击出菜单（安装、只装互传、检查、卸载），命令行 `ropeway install|uninstall|status`，五部分 `server`、`clients`、`scripts`、`plugin`、`blender` 都可以跳过。没有 `.cmd`。安装说明是 `docs\安装.md`。原来的范围、检查和实测在 `history.md`。
- 2026-12-23 用户定的三处，改了草稿：
  - 包的形态：“zip，双击 ropeway.exe”，不带 `.cmd`（改掉两边 2026-12-07 的“发布包带 `install.cmd`/`uninstall.cmd`”）。
  - 默认全装，菜单第二项只装互传。
  - `diagnose` 并进 `status`，四个命令变成三个：两边原来各查一部分，合起来是同一件事；打 `diagnose` 照样认。
- 没验证的：安装实测里 DAZ 那一段（用装好的脚本和登记，DAZ 的菜单、一键互传、五个客户端连得上；DAZ 开着时安装程序跳过插件）。它要把新 DLL 放进真实的 `plugins`，用户 2026-12-23 定“并进第 74 项”。
- 真实环境没有换，到第 74 项用这个安装程序迁移。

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

- 范围：卸掉 Ferry 0.4.0 和 mcp 的开发版，装上合并后的产品。装前备份；每一步都在对话里问，UAC 由用户点。删旧脚本、写新脚本都是写内容库，删旧 DLL 也要另外同意，每次都问；动手前告诉 DAZ汉化 的会话（bridge 补）。迁移由第 72 项的 `ropeway install` 做，它先列出要换掉的旧东西再动手；在临时环境里试过的情形见 `history.md` 第 72 项。
- 开工时问（第 70 项留下的）：
  - Ferry 2026-12-05 的长期许可（复制自己新编的 `dsp_DazBlenderBridge.dll`）算不算合并后的 `dsp_Ropeway.dll`。问之前每次都问。
  - AI 脚本开关在用户的 `menus.dsx` 里记着旧位置 `DazBlenderMCP` 子菜单，换了 DLL 多半还显示在那里（开关照常能用）；要不要挪到 `Connect > Ropeway`。
- 验收：
  - `ropeway status` 没有报问题；
  - 第 72 项留下的 DAZ 那一段（用户 2026-12-23 定在这里跑，省一次临时换 DLL）：`cargo xtask accept install --only fresh`（不带 `--no-daz`）全过。它要真实的 `plugins` 里是同一个发布包的 DLL，真实的内容目录里还没有 `Scripts\Ropeway`（有就拒绝运行），所以先 `ropeway install --skip server,scripts,blender` 只装插件，跑完这一段，再装其余部分；
  - 真实 DAZ 和 Blender 5.2、5.3 里，一键传送和 AI 客户端的 `get_app_info` 都能用；
  - DAZ汉化 照常工作。

### 第 66–74 项的顺序

- 66 → 67 → 68.1 → 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74（2026-12-18 确认）。66 到 72 和 Ferry 35.0、29.4 已完成（2026-12-23）；mcp 64、54 只剩用户那一步，不挡后面的项。
- 驱动（68.1、68.3）放在插件、扩展、安装程序（70–72）前面：之后只改一套驱动里的标识，70–72 的实测也只用这一套。
- 去向：mcp 第 41 项第三批 → 68.1；Ferry 第 38 项 → 68.3；第 57 项的信箱部分 → 69；第 65 项 → 70、71；第 58 项 → 72；mcp 第 53 项 → 74。
- 两边的发布（各自的第 16 项）照旧等用户要求；第一次公开发布用新名字。
- 代价总估：全量重跑实测至少三轮（68 的驱动、70–71、72 的验收），69 再跑一部分，每轮两边合起来约 1.5–2 小时；真实环境迁移要用户在场点 UAC。
- 只有一个会话时，两边直接一起改；两个会话并行时按项分工（AR）。

## 并进第 74 项的原文（开工时当输入）

还没做、已经并进上面某一项的旧项，原文一字未改。（第 58、65 项和 mcp 第 44 项随第 72 项挪进了 `history.md`。）

### mcp 53. 真实环境更新到当前 main（由第 74 项替代）

- 2026-12-18 起（根目录 AQ）：由根目录第 74 项（真实环境换成合并后的产品）替代，不再单独做。在那之前要更新真实环境的话，照下面的装法，每次在对话里问。

- 做法：照 12-16 的装法：`build-daz-plugin`、`build-blender-ext --zip`、`cargo build --release` 的产物放进 `work\real-install\<日期>-<提交>\`（只有安装程序要的 exe、`blender\`、`daz\`），装前备份，在包外运行 `dbmcp.exe install --yes --skip clients,daz`，插件另由 UAC 复制（复制前后告诉 Ferry 的会话）；包外自检。每次装都先在对话里问。
- 时机（待答问题 AH）：建议第 44 项之后装一次，含第 43 项的新插件。另一种：现在先装服务器和扩展（插件仍是 `CAE1FCAD`，不用动），第 43 项之后再装插件。第 44 项并进第 58 项之后，就是第 58 项之后（根目录规划的顺序）。
- 验收：包外自检“没有发现问题”；AI 客户端里两边 `get_app_info` 通；Ferry 在 DAZ 和两个 Blender 里都在。
- 代价：开着的 Blender 要重启才用上新扩展（`mailbox.pyd`）；开着的 AI 客户端重开才用上新服务器；智能应用控制开着时 `.pyd` 载不进（本机关着）。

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

AI–AV 的原文和答复在 `history.md`；两边以前的答复在各自的历史文件里。
