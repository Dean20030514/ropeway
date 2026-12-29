# 第 73 项：名字、文档和剩下的挪动

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 73. 名字、文档和剩下的挪动（2026-12-23 完成）

- 用户原话：“执行第 73 步，然后停止：名字、文档和剩下的挪动”。提交：`14999d4`（只挪文件，366 个）和它后面的两个（名字和路径；文档和规则）。
- 结果：
  - 目录：`mcp\`、`bridge\` 没有了。`mcp\rust` → `crates\ropeway`，`bridge\crates\*` → `crates\`，`mcp\protocol`、`bridge\format` → `spec\`（`SERVER.md`、`FORMAT.md`、`tools-<app>.json`），两边的 `tests\` 合成一个，编好的 Python 模块在 `build\python\`。不提交的输出也挪了，一个没删：两边的 `work\` → `work\`，旧编译结果 → `work\old-builds\`，旧发布包 → `release\`。
  - `cargo xtask` 不再看在哪个文件夹里跑；`daz-run` 的第一个参数写明是哪一种，`ai`（`Mc*` 实例）或 `transfer`（`Bx*` 实例）；`--bridge` 改成 `--transfer`，`--bridge-scripts` 改成 `--transfer-scripts`。
  - 名字：代码、规格、界面文字和提示里的产品名都是 Ropeway；说两半时用“互传”（the transfer）和“AI 助手”（the AI tools）。跟着变的有：MCP 服务器报的名字 `ropeway-daz`、`ropeway-blender`，没指定位置时写到 `文档\Ropeway\renders`、`exports`，互传的默认导出文件夹 `Ropeway\Exports`，撤销记录的名字 “Ropeway …”，插件的临时文件夹 `%TEMP%\ropeway`，信箱里程序报的 `app` 值。工具定义只变了说明文字（DAZ 少 56 字节，Blender 少 18 字节），名字和参数没变。
  - 版权行：505 个文件里的“… and Ferry contributors”“… and DazBlenderMCP contributors”都换成“… and Ropeway contributors”，一个文件一行；检查（`xtask/src/license_headers.rs`）不认旧的。许可例外文本只有根目录一份 `LICENSE-EXCEPTION.txt`，发布包里也是一份。
  - 文档：README、`CHANGELOG.md`、`docs/安装与使用.md`（第 1 章是原来的 `docs/安装.md`）、`docs/调研.md`（五份合成，481 KB）、本文件（三份历史加 Ferry 的发布说明）各一份。
  - 规则：根目录 `AGENTS.md` 23.7 KB，`crates/`、`daz/`、`blender/` 各一份 3–5 KB；旧规则文件里用反引号标出的名字逐个查过，新文件里找不到的都是换了位置或写法的路径和命令，没有丢规则。
  - `ci.yml`：触发路径和开头的注释换成新位置（用户同意，见“已答复（2026-12-23，第 73 项）”）；运行步骤没动。
- 留着旧名字的地方和原因（`git grep -nE "DazBlenderMCP|DazBlenderBridge|dazblender_mcp|dbb_bridge|Ferry"`）：
  - 历史：本文件、`docs/调研.md`、`CHANGELOG.md` 的旧版本；代码注释和规格里的 `mcp plan item N`、`Ferry plan item N`、`Ferry commit <提交>`、`Ferry 0.4.0`。
  - 迁移：`crates/installer`、`xtask/src/accept/install`、`crates/ropeway/tests/installer.rs`、扩展的 `OLD_EXTENSIONS`（旧扩展启用着时说出名字）和它的测试、`docs/安装与使用.md` 讲从旧版升级的几处；四个旧环境变量名照认。
  - 存在用户文件里的（第 66 项定的不改名）：作者名和内容文件夹 `DazBlenderBridge`（形变、姿势、服装、贴图），`Dbb…Action`、`DbmcpAllowScriptsAction`，`*.dbb_*` 操作符和 `dbb_*` 属性。
  - 表里没有、这次定的，理由相同或不值得改：DAZ 里记着用户上次选项的设置组 `DazBlenderBridge/SendToBlender`、`/LoadFromBlender`（改了用户的选项就丢）；工具结果里的字段 `bridge_version`（MCP 客户端看得到的接口）；crate 和模块名（`dazblender-*`、`dbb-*`、`dbmcp_tools.dsa`）；只在代码里的变量名。
  - `accept daz 24` 比的是合并前的提交，里面写的是那些提交里的路径。
- 做的时候发现并改好的：改名规则把 `accept daz 5a` 发给场景脚本的操作名 `bridge_export` 也改了，脚本那头没改，DAZ 实测会失败；把所有改动过的字符串逐个列出来对了一遍，只有这一处两头不一致。
- 检查（退出码都是 0，除了写明的）：
  - 根目录 `cargo xtask check --require-blender`，最后一次改代码之后跑的：Rust 939 个；Python 92 × 3 个（原来两边的 61 和 31 个，一个在 Blender 的 Python 3.13 里跳过，原来就是）。前一次跑时 `crates/ropeway/tests/server.rs` 的 `cancelling_a_job` 超时失败过一次：测试只给假插件 0.3 秒接手请求，机器忙就可能不够；这部分代码没有变，单独重复 8 次都过，整套重跑也过。测试没有改。Rust 比第 72 项少 1 个：两个项目各一种版权头的检查合成了一个。
  - `cargo tree -p ropeway` 里没有 PyO3；`ci.yml` 里给 Windows 目标的编译命令在本机跑过；`x86_64-unknown-linux-musl` 的类型检查通过；给 Linux 编的测试程序在 WSL 里跑过，543 个全过（其中 3 个按编译时的 Windows 路径找仓库里的文件，跑的时候给它们造了这个路径）。
  - `cargo xtask build-daz-plugin`（C++ 测试 4 + 8 个）、`cargo xtask build-release`（Blender 5.3.1 重编扩展 zip，审核通过；测完删掉了）。
  - `cargo xtask accept install --no-daz`：第一次 122 项里 12 项没过，都是实测脚本还在等旧的服务器名 `dazblender-mcp-blender`；改了那一行，`--only fresh` 重跑全过，其余四段没有受影响。
  - Blender 5.2.6 和 5.3.1：`tests/blender/test_*.py` 41 个 × 2 全过；`accept blender 3`、`4b`、`9a`（只跑后台模式）、`5a`、`5b`、`51` 全过。扩展的 171 条中文译文都还对得上代码里的英文原文。
  - 隔离的 DAZ（装着的旧 DLL 没有动）：`accept link-camera`、`accept quick-dialog`、`tests/daz/undo_clothing.dsa` 加 `daz-check undo-clothing` 全过。
  - `parity.rs` 的两份录音重录了：差别只有服务器名、说明文字里的产品名和两条旧的版本说明。
- 没有跑：
  - 要装着新 DLL 才能跑的 DAZ 实测（`accept daz *`、`accept menu`、`accept link --plugin`）：没有换真实的 `plugins`，随第 74 项。工具脚本里改的是文字和默认文件夹，Node 上的测试（`daz_tools.rs`）过了。
  - `accept blender` 开窗口的那几段；用额度的 `claude-code-check`、`codex-lease-check`、`tool-choice-check`（工具名和参数没变，说明文字只换了产品名）。
  - CI 本身（没有推送）。
- 真实环境：没有动。

原来的范围和验收（从规划挪来）：

- 范围：
  - 照第 66 项的表改代码里的名字、版权行和版权头检查。
  - README、安装与使用、CHANGELOG、调研、历史各合成一份。
  - `mcp\`、`bridge\` 里剩下的部分（服务器、交换格式 crate、测试、文档）挪到最终位置，删掉这两个子目录；AGENTS.md 的按需阅读索引跟着改。
  - 版权行里的 “Ferry contributors” 和 `LICENSE-EXCEPTION.txt`：一个 DLL 一份例外文本（bridge 补）。
- 验收：
  - `cargo xtask check` 照过。
  - 仓库里的旧名字只剩历史记录和迁移代码，列出剩下的位置。
  - 挪的时候两个会话都停下（同第 55 项）。

第 66–74 项开头的来由、现状表和要改的裁决（从规划挪来，写的是 2026-12-18 的情况，都已处理完）：

- 来由：用户 2026-12-18 在 mcp 的会话里说“我预想的是合并完，mcp和bridge完成融合在一起，但目前看来有点偏差”。听了现状后，用户要“起草一份以“一个产品”为终点的融合规划”。现状是：仓库、Cargo 工作区和四样共用代码已经合了；产品、插件、扩展、信箱、安装程序、开发工具、规则和规划还是两份。第 55–58 项 2026-12-17 定的是“一个仓库、两个项目”：两个子目录并列，两个会话并行，两边各留规划，信箱规格各自一份。本节把终点改成一个产品。经 bridge 的会话审过，用户 12-18 确认（AQ、AR，“照推荐确认”）。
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

## 73. 名字、文档和剩下的挪动（已完成，2026-12-23）

- `mcp\`、`bridge\` 没有了：Rust 代码在 `crates\`，规格和工具定义在 `spec\`，测试在 `tests\`，开发工具在 `xtask\`，输出在 `build\`、`work\`、`release\`、`dist\`。README、安装与使用、CHANGELOG、调研、历史、许可例外文本各一份；规则是根目录一份加三个区域各一份。
- 代码和文档里的产品名是 Ropeway；还留着旧名字的位置和原因列在 `history.md` 第 73 项。原来的范围、检查和实测也在那里。
