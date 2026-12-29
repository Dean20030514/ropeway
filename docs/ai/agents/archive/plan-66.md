# 第 66 项：定名字、标识和目录（2026-12-23 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 66. 定名字、标识和目录：定下之前的原文（2026-12-23 挪来）

- 范围：做一张“旧 → 新”对照表，包括：
  - 产品名、DLL 名、Blender 扩展 id、DAZ 脚本文件夹；
  - 信箱文件夹和环境变量（`DBMCP_*`、`DBB_*`）；
  - 安装位置和安装记录（`%USERPROFILE%\.dazblendermcp`、`%LOCALAPPDATA%\Ferry`）；
  - 发布包名；版本号从几开始（不发布，只定规则）；
  - 目录布局。
- 目录草案（开工时细化）：
  - `crates\`：全部 Rust 库（交换格式、信箱、sha256、zip、win、daz-run）；
  - `server\`：MCP 服务器，原 `mcp\rust`；
  - `installer\`、`daz\plugin`、`daz\scripts`、`blender\<扩展 id>`、`xtask\`、`tests\`、`spec\`、`docs\`。
- 名字：用户 2026-12-18 问过“现在合为一个仓库了，就不用叫Ferry了吧”，当时答“第 58 项时一起定”，现在提到本项来定。开工时先查候选名在 GitHub、Blender 扩展站、DAZ 商店和论坛上有没有撞名，再请用户在两种里选：
  - 起新名字；
  - 整个产品沿用 Ferry：12-18 数过，仓库里约 428 个文件带这个名字，多是版权行；GitHub 仓库名已定为 `ferry-3d`。
- bridge 补（对照表还要有的）：
  - 存在用户数据里的名字，每个写明保留还是迁移：
    - DAZ `menus.dsx` 里的动作类：`DbbSendToBlenderAction`、`DbbLoadFromBlenderAction`、`DbbQuickSendToBlenderAction`、`DbbQuickSendPoseToBlenderAction`（在 `&File/Send To` 下）；
    - Blender 快捷键认的操作符 id：`*.dbb_*`，约 20 个，如 `export_scene.dbb_send_to_daz`、`import_scene.dbb_package`、`object.dbb_apply_motion`；
    - 扩展偏好按模块名存（`DBB_Preferences`：`content_dir`、`listen_for_daz` 等），换 id 就丢，除非迁移时先从旧扩展读出来。
  - 被工具解析的名字：`ferry-install diagnose` 认 DAZ 日志里的 “DazBlenderBridge: plugin <v> started”（`bridge/packaging/installer/src/installer/diagnose.rs` 第 198 行）和 “dsp_DazBlenderBridge.dll successfully loaded”，给的建议里写着 `dsp_DazBlenderBridge`。DLL 名和日志前缀一改，第 70、72 项跟着改。
  - Ferry 第 32 项的 DzCallBack（`Ferry.listen`，组 `Ferry`）。
  - 版本规则要说清迁移中两端版本不一样时各自怎么做：
    - 在场记录（presence）带版本，监听方遇到别的版本会警告；清单带插件版本；`build-release` 检查版本一致。迁移中 0.4.0 的 Blender 端可能遇到合并后的 DLL。
    - 交换格式的兼容（`is_compatible`）和产品版本是两回事。
    - 合并后的安装程序若把 Ferry 当成自己的旧版，版本号从 0.4.0 以上开始。
  - 目录要给交换格式（`crates/dbb-format*`、`src/dbb_format`、`format/SPEC.md`）留位置。
- 验收：用户在对话里确认对照表，表写进本项；上面“要改的裁决”里和名字、标识有关的几条一并问。
- 代价：本项只做决定；第 70–74 项照这张表改。

## 66. 定名字、标识和目录（已完成，2026-12-23）

用户 2026-12-23 在对话里确认（`history.md` 的 AS、AT）：产品叫 **Ropeway**，对外写全“Ropeway for Daz Studio and Blender”；标识和目录照下表。本项只做决定，改名在表里写的各项做。原来的范围、目录草案和 bridge 补的清单在 `history.md`，候选名的查重在 [`docs/调研.md`](../../../调研.md) 第四部分。

| 是什么 | 旧 | 新 | 在哪项改 |
|---|---|---|---|
| 产品名 | Ferry、DazBlenderMCP | Ropeway | 73（已改） |
| DAZ 插件 | `dsp_DazBlenderBridge.dll`、`dsp_DazBlenderMCP.dll`；`DzPlugin` 名和日志前缀 `DazBlenderBridge`、`DazBlenderMCP` | `dsp_Ropeway.dll`；`Ropeway` | 70（已改） |
| DAZ 脚本文件夹 | `Scripts\DazBlenderBridge` | `Scripts\Ropeway` | 70（已改） |
| Blender 扩展 id 和名字 | `dbb_bridge`（Ferry）、`dazblender_mcp` | `ropeway`（Ropeway） | 71（已改） |
| 信箱 | `<GetTempPath>\DazBlenderBridge\mailbox`、`%USERPROFILE%\.dazblendermcp\mailbox` | `%USERPROFILE%\.ropeway\mailbox` | 69（已改） |
| 安装位置和记录 | `%USERPROFILE%\.dazblendermcp`、`%LOCALAPPDATA%\Ferry\install.json` | `%USERPROFILE%\.ropeway\` | 72（已改） |
| 程序 | `dbmcp.exe`、`ferry-install.exe`、五个 `.cmd` | `ropeway.exe` | 72（已改） |
| 发布包 | `Ferry-<版本>.zip`、mcp 的发布包 | `Ropeway-<版本>.zip` | 72（已改） |
| GitHub 仓库（还没建） | `ferry-3d` | `ropeway` | 发布时 |
| 版权行 | “… and Ferry contributors”、“… and DazBlenderMCP contributors” | “… and Ropeway contributors” | 73（已改） |

环境变量（旧名至少再认一个版本，新旧都设时用新的）：

| 旧 | 新 | 在哪项改 |
|---|---|---|
| `DBB_MAILBOX`、`DBMCP_MAILBOX` | `ROPEWAY_MAILBOX` | 69（已改，旧名还认） |
| `DBMCP_LISTEN` | `ROPEWAY_LISTEN` | 69（已改，旧名还认） |
| `DBMCP_PRESENCE_LOG` | `ROPEWAY_PRESENCE_LOG` | 69（已改；旧名第 76 项起不认） |
| `DBB_SCRIPTS`（传送的脚本在哪） | `ROPEWAY_SCRIPTS` | 70（已改，旧名还认） |
| `DBMCP_SCRIPTS`（调试用：工具脚本的替身） | `ROPEWAY_TOOL_SCRIPTS` | 70（已改） |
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
