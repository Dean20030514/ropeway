# 规划

> 状态：第 1–14 项已完成（2026-12-05 至 12-07）。第 15–22 项 2026-12-07 已确认；到 2026-12-08：第 15、17–22 项完成（第 17 项换装了 Blender 5.3.1）；到 2026-12-09：第 23 项完成（实测已合并重跑；审阅发现的缺陷 B 已实测，怎么改待用户决定），第 24、25 项完成，第 26 项完成（12-09 在用户真实环境只读自检过一次）；第 16 项推送日之前的部分完成（12-08 补了许可声明头，做完了发布预备），推送日（12-10）的步骤待做；第 23–26 项和第 16 项的“发布预备”2026-12-08 起草，同日已确认。各批规划的确认经过见文末的“已答复”。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）。要查某项当时怎么做、为什么这样做，读那里对应的一节。

规划的内容来自用户在对话里的话和选择、DazBlenderBridge 规划里的相关决定，以及 `docs/调研-2026-12.md` 的调研（先读 `docs/调研-要点.md`）。没有用户原话支撑的选择写成文末的待答问题。

## 目标

1. 让 AI 助手经 MCP 操作 DAZ Studio 6（“AI to DAZ”）和 Blender 5.x（“AI to Blender”）。
2. 完全不依赖 DazScriptServer 和它所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥（包括 Blender Lab 官方的 MCP 服务器）。
3. 通道和 DazBlenderBridge 第 7 项的一键发送共用一种格式（它的规划写明，第 7 项的通道按能给本项目复用来设计）。

## 方案

- **MCP 服务器**：一个 Python 程序，只用标准库，经 stdio 和 MCP 客户端通信，同时实现 2025-11-25（`initialize` 握手）和 2026-07-28（每个请求带 `_meta`，`server/discover`）两代协议，因为现有客户端还在用旧版。同一个程序登记成两个服务器（DAZ 一个、Blender 一个，用启动参数区分），只用其中一个时不占另一个的上下文。
- **服务器到 DAZ/Blender 的通道**：沿用 DazBlenderBridge 第 7 项的“信箱”文件夹：请求、回执、presence 都是小 JSON 文件，独占创建标记文件认领（原写“原子改名认领”，第 1 项实测改名不排他后改掉），每个 DAZ/Blender 进程有自己的 presence。不开端口、不用令牌，Blender 扩展也不需要 `network` 权限；信任边界是用户自己的文件夹。在第 7 项的 `import_package` 之外加“调用工具”的消息，大结果（截图、渲染图）写成文件、回执里给路径。
- **DAZ 端**：本项目自己的 C++ 插件 `dsp_DazBlenderMCP.dll`（DS6 SDK）监视信箱，DAZ 一开就在监听；信箱核心从 DazBlenderBridge 的 `DbbMailbox` 拷贝过来（文件头注明来源）。工具的实现都是 DAZ Script，由插件在主线程运行；有弹窗、忙碌光标或正在渲染时先不认领。（2026-12-05 改，原为“先用常驻 DAZ Script 循环，以后再加插件”，见“已答复”第 1 条。）
- **Blender 端**：一个 Blender 扩展，用 `bpy.app.timers` 轮询信箱（不开线程）；另给测试和无头使用提供 `blender -b --command` 的阻塞循环入口，因为后台模式下计时器不触发。
  - 2026-12-06 改（用户在对话里选择“加心跳线程”）：工具运行超过 5 秒时，另一个线程每 5 秒重写 presence 并标为忙，只写文件、不调 `bpy`，和 DAZ 插件的做法一致。原因：渲染占住主线程，presence 超过 20 秒不更新，服务器就当 Blender 已关掉；实测 Blender 渲染时放开 GIL（5.3 秒的 Cycles 渲染里线程最大间隔 0.26 秒）。代价：Blender 端多一个线程。没选的一条：不开线程，渲染限时压到 15 秒。
- **工具**：少而准，按档位分组，默认只开常用的一档，避免工具说明占满上下文。每个工具标只读、可撤销、破坏性三类之一；破坏性的需要确认；每次操作在 DAZ/Blender 里留一条撤销记录。原始脚本执行（DAZ Script / Python）默认关，由用户在 DAZ/Blender 端的设置里手动打开，整个会话有效；客户端自己对每次工具调用的批准照旧。不做任何联网下载；从场景读出的文本标成不可信数据并限长。
  - 档位推迟（2026-12-05，用户选择“暂不分档”）：4a 之后 DAZ 服务器 13 个工具（4b 之后 Blender 服务器 14 个），Claude Code、Codex 都按需载入工具说明，先全部提供；工具说明的总长由测试把关。以后要分档时用启动参数选，因为 Codex、Cursor 不理会运行中的工具列表变化（调研第十二节）。
  - 2026-12-07 定（第 14 项，用户选择“不分档”）：不分档，靠各客户端按需载入工具说明；每个说明的第一句能单独成立，总长由预算把关（第 22 项起 DAZ ≤ 23,000、Blender ≤ 24,000 字符）。
- **版本**：DAZ Studio 6.26 起；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。
- **客户端**：先支持 Claude Code、Codex、Cursor；dsh 的登记方式还没查，Claude 桌面版以后再说。
  - 2026-12-07（第 6 项）：dsh 也已支持，四个客户端由安装程序登记；Claude 桌面版仍未做。

## 规划项（按顺序）

### 第 1–14 项（已完成）

每项的做法、验收经过和实测发现见 [`plan-history.md`](plan-history.md) 的同名一节。规则编号指 `protocol/SPEC.md`；记录都在 `work/` 下（不进仓库）。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 1 | 信箱规格（格式 0.1）和只用标准库的 MCP 服务器，支持两代协议。实测发现改名认领在 Windows 上不互斥，改用独占创建的 `.claim` 标记，Bridge 也跟着改了。 | M1–M16、S1–S14 | 本地测试 |
| 2 | DAZ 插件 `dsp_DazBlenderMCP.dll`（信箱核心拷自 Bridge 的 `DbbMailbox`），工具脚本编进 DLL；`DBMCP_MAILBOX`、`DBMCP_LISTEN=0`。 | D1–D6 | `daz-runs/item2-20261205-122147.json` |
| 3 | Blender 扩展 `dazblender_mcp`：计时器轮询，后台模式 `-b --command dbmcp`；工具运行超过 5 秒时心跳线程写 presence。 | B1–B6 | `blender-runs/item3-20261205-221727` |
| 4a | DAZ 第一批：`search_content`、`load_content`、`set_properties`、`create_node`、`frame_camera`、`render_image`。 | D7–D10、S15 | `daz-runs/item4a-20261206-004340.json` |
| 4b | Blender 第一批：`create_object`、`set_properties`、`rename_items`、`set_material`、`frame_camera`、`render_image`、`check_scene`；Blender 5.2 升到 5.2.5。 | B7–B12 | `blender-runs/item4b-20261206-020308` |
| 5a | DAZ→Blender：`export_to_blender`、`import_daz_package`（经 Bridge）。导出留下值为 0 的自动跟随形变，用户接受。 | D11、B13 | `daz-runs/item5a-20261206-062252.json`、`blender-runs/item5a-20261206-062526` |
| 5b | Blender→DAZ：`export_to_daz`、`load_from_blender`。撤销后形变和适配好的衣服留下，用户接受。 | D12、B14 | `blender-runs/item5b-20261206-081815`、`daz-runs/item5b-20261206-194843.json` |
| 5c | 动画 DAZ→Blender（Bridge 交换格式 0.10）。 | D11、B13 | `daz-runs/item5c-20261207-015506.json`、`blender-runs/item5c-20261207-015645` |
| 5d | 动画 Blender→DAZ（Bridge 第 10.2 项，`57d57e2` 起）。 | D12、B14 | `blender-runs/item5d-20261207-052658`、`daz-runs/item5d-20261207-052528.json` |
| 6 | 发布包、`install.cmd`/`uninstall.cmd`、四个客户端登记、GPLv3 第 7 节例外、更新日志；真实环境已装并替换了 DazScriptServer。剩建仓库和发布（推送日）。 | — | `install-runs/item6-20261207-084703.json` |
| 7 | 并入第 2 项。 | — | — |
| 8 | 工具说明瘦身：`tools/list` DAZ 短 23.6%、Blender 短 21.1%；参数定义与 `tests/tool_schemas.json` 逐字对照。 | S9 | `tool-choice/20261207-091037-before-item8.json` |
| 9 | 第二批：`set_world`/`set_environment`、`export_file`、`save_file`/`save_scene`、`delete_objects`/`delete_nodes`；覆盖和删除走预览加一次性令牌。 | S16、B15–B18、D13–D16 | `blender-runs/item9a-20261207-072357`、`daz-runs/item9b-20261207-082326.json` |
| 10 | 补测第 6 项：UAC 复制插件、Python 路径带空格、Cursor 本体连接、资源管理器双击安装。 | — | `install-runs/item6-20261207-084841.json` |
| 11 | 长调用：超过 50 秒转后台，`wait_for_job` 取结果，进度通知；渲染最长 1 小时。 | S17 | `blender-runs/item11-20261207-093729`、`daz-runs/item11-20261207-094115.json` |
| 12 | `send_to_blender`、`send_to_daz`：一次调用做完导出和导入。 | S18 | `daz-runs/item12-20261207-095933.json` |
| 13 | 两边的 `set_keyframes`；`get_node_details`、`get_object_details` 报键数和首末帧。 | D17、B19 | `blender-runs/item13-20261207-103902`、`daz-runs/item13-20261207-105208.json` |
| 14 | 不分档：dsh 登记写 `toolLoading: on-demand`，每个说明的第一句 ≤ 157 字符；预算 DAZ ≤ 20,000、Blender ≤ 22,000 字符。 | S9 | `install-runs/item6-20261207-111108.json` |

第 11–14 项提交后（`179c23a`），真实环境用重打的 0.2.0 发布包重装过一次（`e1f609c`）。

### 第 15–22 项（2026-12-07 起草，同日已确认）

- 来由：用户 2026-12-07 在对话里选了本轮做七件事：跟进 Ferry 0.2.0、升级 Blender 5.3.1、第三批工具、DAZ 弹窗可见、规划和调研瘦身、代码精简、发布前体检。调研见 `docs/调研-2026-12.md` 第二十节。
- 第 20 项（Codex 共用服务器进程）是调研里的新发现，不在用户选的七件事里；用户在对话里选了做（待答问题 I）。
- 顺序：15 → 16 → 17 → 18 → 19 → 20 → 21 → 22。
  - 先瘦身（15）：之后每项开工都要读规划，越早做越省。
  - 体检（16）要赶在 12 月 10 日推送日之前。
  - 先装 Blender 5.3.1（17），之后各项的 Blender 实测都跑在 5.2.5 和 5.3.1 上。
  - 精简（18）放在加功能之前，后面的改动在精简过的代码上做。
  - 18、21、22 都改 DAZ 插件里编进去的工具脚本：只在第 22 项做完后重编、重装一次（装之前在对话里征得同意，用户点 UAC），DAZ 端的实测合在那时一起跑。
- 发布：12 月 10 日发的 0.2.0 是现在已验收的内容（加第 15、16 项的文档改动），第 17–22 项进 0.3.0（用户选择，待答问题 G）。

### 15. 规划、调研和 AGENTS.md 瘦身

- 现状：
  - `plan.md` 117 KB（736 行），每次开工都要读，第 1–14 项的进展和实测记录占了大半。
  - 调研 `docs/调研-2026-12.md` 约 125 KB，按需读某一节。
  - `AGENTS.md` 23 KB，每次会话全量加载，其中 19 行是只在重跑某项验收时才用的命令。
- 做法：
  - 规划：第 1–14 项各压成两三行（做了什么、规则编号、验收记录在哪）。原文一字不改移到 `docs/ai/agents/plan-history.md`，规划里链过去。“已答复”和“待答问题”留在规划里。
  - 调研：原文件不动，因为规划和历史按节引用它。新增 `docs/调研-要点.md`，每节一两句仍然有效的结论。`AGENTS.md` 的索引改成先读要点，再按需读原文的某一节。
  - `AGENTS.md`：按规划项的验收命令（第 2–13 项的验收那些行）移到 `docs/ai/agents/acceptance.md`，命令表只留日常用的。索引登记它和触发条件（“重跑某项验收时”）。
- 验收：
  - `plan.md` ≤ 35 KB，`AGENTS.md` ≤ 18 KB，`调研-要点.md` ≤ 12 KB。
  - 小脚本核对：旧 `plan.md` 的每个非空行都原样出现在新 `plan.md` 或 `plan-history.md` 里；`AGENTS.md` 移走的行都在 `acceptance.md` 里。
  - 改到的文档里的相对链接都能打开；`python -I tools/check.py` 全过。
- 进展（2026-12-07，完成）：
  - `plan.md` 133.6 KB → 30.0 KB：第 1–14 项改成一张表（做了什么、规则、验收记录），原文由脚本原样移到 `plan-history.md`（109 KB）。`方案` 里被后来的决定取代的两处（按档位分组、dsh 没查）原文不动，各加一行带日期的说明。
  - `AGENTS.md` 23,212 → 18,375 字节：16 行“Plan item N acceptance”原样移到 `docs/ai/agents/acceptance.md`（按项排序），命令表后加一句指过去，索引加了 `plan-history.md`、`acceptance.md`，调研那行改成先读要点。
  - `docs/调研-要点.md` 12,001 字节（子代理按原文起草，逐节核对过）：二十节各 1–4 条仍成立的结论，被取代的写明取代者。
  - 核对脚本（`verify.py`，在临时文件夹）：旧 `plan.md` 806 个非空行都在新 `plan.md` 或 `plan-history.md` 里；旧 `AGENTS.md` 只有改写的调研索引那一行不在，其余都在新 `AGENTS.md` 或 `acceptance.md` 里。负向对照：从历史文件删掉一行，脚本报出那一行并退出 1。
  - 八份改到的文档里相对链接都能打开；`python -I tools/check.py` 三个 Python 各 137 项通过（1 项跳过）。没有测试读这几份文档。
  - 和写法的出入：大小按 KiB 算（`AGENTS.md` 17.9 KiB、要点 11.7 KiB）。

### 16. 发布前体检（12 月 10 日推送日之前）

- 推送日之前做（不推送）：
  - 上传清单：仓库跟踪的 116 个文件逐个过一遍：有没有不该公开的（测试夹具都由本仓库生成，不含 DAZ 内容）、有没有该跟踪却漏了的。另加发布包和 `.sha256` 两个附件。
  - 个人信息：2026-12-07 已查过跟踪的文件和全部历史，没有本机用户名路径、邮箱或令牌。但提交作者是用户的真名和学校邮箱，公开仓库会带出去。
    - 用户选择（待答问题 H）：第一次推送前，在本地把全部提交的作者改成 GitHub 的 noreply 地址，以后的提交也用它。
    - noreply 地址要用户给出 GitHub 账号后才能定，所以改写放在推送日当天、推送之前做。改写前在工作区外备份整个仓库。
    - 改写后提交号会变：做一张新旧提交号对照表，规划和记录里引用的本仓库提交号按表一起改。DazBlenderBridge 的提交号不受影响。
  - 已知问题加一条：DAZ 插件没有签名，开着 Windows“智能应用控制”时可能被拦下（同类项目 dcc-mcp-blender #387、Blender Lab #65 的本机模块遇到过；Blender 扩展是纯 Python，不受影响）。写进《安装与使用》和更新日志；本机没开这个功能，不实测。
  - README 开头加一段英文简介，和起草的仓库简介一致。
  - 重打发布包，重跑 `tests/install/accept_item6.py --no-daz`：DLL 没变，只有包里的文档变了。
- 推送日当天，经用户在对话里批准：建仓库、推送、打标签、发 Release，按第 6 项“发布收尾”的起草执行。仓库公开还是私有、建在哪个账号下，见待答问题 B。
- 验收：上传清单和扫描结果给用户过目；`accept_item6.py` 全过；`build_release.py` 照旧校验版本和更新日志。
- 进展（2026-12-07，推送日之前的部分完成；推送日当天的步骤待做）：
  - 上传清单：跟踪 116 个文件，第 15 项新增 3 个（`plan-history.md`、`acceptance.md`、`调研-要点.md`）。没有 DAZ 内容、SDK 文件或二进制；`build/`、`dist/`、`release/`、`work/` 都在 `.gitignore` 里。
  - 扫描：跟踪的文件、新文件和全部历史里没有本机用户名、邮箱、令牌或私钥。只有 `E:/game` 这个本机路径：`AGENTS.md` 和 `plan-history.md` 里是当时删掉那条登记的记录，`tests/test_installer.py`、`tests/install/accept_item6.py` 里是假的项目路径。它只透露本机有这样一个项目，交给用户决定改不改。
  - 已知问题：《安装与使用》“安装”一节和更新日志各加一条（DAZ 插件没签名，智能应用控制可能拦下；没实测）。README 开头加了英文简介。
  - 重打发布包（`release/DazBlenderMCP-0.2.0.zip`，220,902 字节）后，`tests/install/accept_item6.py --no-daz` 全过（`work/install-runs/item6-20261207-235028.json`）；`check.py` 三个 Python 各 137 项通过。
  - 推送日当天还要做：用户给出 GitHub 账号和公开与否（待答问题 B）→ 备份仓库 → 改写提交作者 → 按对照表改提交号 → 更新日志写上日期、重打发布包 → 给用户看最终上传清单 → 经批准后建仓库、推送、发 Release。
  - 0.2.0 不含第 17 项以后的改动（待答问题 G）：第 15、16 项单独提交；发布时从这个提交开 `release-0.2` 分支，在分支上写更新日志的日期、打 `v0.2.0` 标签，用分支上的代码打发布包，再把日期这一处改动合回主线。
    - 第 15、16 项的提交是 `7d6c041`。发布包里的 DLL 不能用 `build/` 里的：那里现在是第 21、22 项的新版。要么在 `release-0.2` 的工作树里重编，要么用 `work/dll-backup/dsp_DazBlenderMCP-installed-20261208-0159.dll`（第 13 项那版，SHA-256 `e8214090…`，就是 0.2.0 验收和 12-07 打包时用的）；`build_release.py` 拒绝比 `daz/plugin` 旧的 DLL，打包前核对哈希。
    - 用户真实 DAZ 的 plugins 里现在是第 21、22 项的开发版（`0d91f968…`，版本号仍写 0.2.0）；真实环境的服务器和 Blender 扩展是 0.2.0 发布包装的。两者兼容（新插件多出的 presence 字段旧服务器照收，新工具旧服务器不提供）。
- 补充（2026-12-08，许可声明头）：Ferry 的 `4dd1899` 在每个源码文件开头加了许可声明（第 7 节附加许可只有版权人能给，FSF 建议每个文件都写），那个会话来信告知。用户选择“加，照 Ferry 的样式”。
  - 已做：113 个源码文件（Python、DAZ Script、JavaScript、C++、PowerShell、`.cmd`、`.def`、`CMakeLists.txt`）开头加 `SPDX-License-Identifier: GPL-3.0-or-later`、`Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors` 和指向 `LICENSE-EXCEPTION.txt` 的第 7 节说明，`.dsa` 的文件类型行和 `.cmd` 的 `@echo off` 仍在第一行，之后空一行。改写自 Ferry 的 9 个文件（信箱的 C++ 和 Python、`CMakeLists.txt`、四个构建和检查脚本、C++ 信箱测试）另加 Ferry 的版权行。只加注释，代码不变。
  - 新测试 `tests/test_license_headers.py` 查跟踪的和还没暂存的新文件，缺了就失败并给出该写的几行；加声明头之前它报 113 个文件不合格（负向对照），测试里另有缺行、换版权人、少空行、注释符号不对、漏写或多写 Ferry 行等反例。
  - 推送日要做：`release-0.2` 分支（从 `7d6c041` 开）也照样加，0.2.0 才带上声明头。做法是把这个测试带到分支上，按它补齐再跑一遍；不用 cherry-pick，`7d6c041` 之后新增的文件在分支上不存在。工具脚本 `dbmcp_tools.dsa` 编进 DLL，加了注释后 `build_release.py` 会拒绝旧 DLL，所以发布包的 DLL 要在分支上重编，不能再用 `e8214090` 那份备份。
- 发布预备（2026-12-08 起草，同日已确认）：用户 12-08 选“0.2.0 发布预备”，把推送日之前能在本地做的提前做，不推送。
  - 用 `git worktree` 在 `work/release-0.2`（不进仓库）从 `7d6c041` 开 `release-0.2` 分支；分支上带上 `tests/test_license_headers.py`，按它补齐 0.2.0 各文件的声明头。
  - README 和《安装与使用》写明联动工具要装 Ferry 0.3.0（它的 GitHub 仓库 ferry-3d，地址推送日定），主线和分支都改：公开用户能拿到的最早 Ferry 是 0.3.0（交换格式 0.11）。
  - 核对 0.2.0 配 Ferry 0.3.0 能用：0.2.0 的代码没有第 18 项的版本检查，还留着兼容旧版 Bridge 的分支。分支上的本地测试全过之后，用分支上重编的 DLL、Ferry 0.3.0（Bridge 的 `99e3900` 或更新）和 Blender 5.2.5、5.3.1 重跑第 12 项验收（`send_to_blender`、`send_to_daz`）。不通时把修法作为 0.2.0 的补丁提交在分支上，改动大就先停下问用户。
  - 分支上重编 DLL，`build_release.py` 打 0.2.0 包（更新日志先不写日期），跑 `tests/install/accept_item6.py --no-daz`。
  - 推送日当天剩：改写提交作者（用户选了提前做，见“已答复”M）→ 按对照表改提交号 → 更新日志写日期、重打发布包 → 给用户看最终上传清单 → 经批准后建仓库、推送、打标签、发 Release。
  - 验收：分支上 `python -I tools/check.py` 三个 Python 全过（含声明头测试）；第 12 项验收在 5.2.5、5.3.1 上通过；`accept_item6.py --no-daz` 全过；发布包里 DLL 的 SHA-256 和分支上编出的相同，写进进展。
  - 进展（2026-12-08，改写提交作者完成）：
    - 先提交规划和调研（`check.py` 三个 Python 各 171 项通过），整个历史备份成 git bundle（`%USERPROFILE%\Documents\DazBlenderMCP 备份\20261208\DazBlenderMCP-before-author-rewrite.bundle`，`git bundle verify` 通过，另存了改写前的 `.git/config`）。
    - `git filter-branch` 把 42 个提交的作者和提交者邮箱改成 noreply 地址，提交说明里引用本仓库的 3 个旧提交号换成新号；本仓库 `user.email` 设成 noreply 地址。旧历史留在 `refs/original/refs/heads/main`，推送成功后删。
    - 核对脚本（在临时文件夹）：42 个提交逐个比，内容树、作者名、作者和提交时间都没变，邮箱全是 noreply，提交说明只差引用的提交号；新的 7、8 位短号在本仓库唯一，也不是 DazBlenderBridge、DAZ汉化 任何提交的前缀。新旧对照表 `work/commit-map-20261208.tsv`（不进仓库）。
    - 跟踪的文件里引用本仓库旧提交号的 10 处（`plan.md`、`plan-history.md`）按表换成新号；`work/` 里的记录不改。兄弟仓库只有 DazBlenderBridge 的 `platform-facts.md` 引用了 `29c0a32`（现在是 `7af401c`），按用户的决定以文字发给了它正在工作的会话。
  - 进展（2026-12-08，推送日之前的发布预备完成）：
    - `release-0.2` 分支（`work/release-0.2`）两个提交：`a966f35` 补齐 99 个文件的声明头、README 和《安装与使用》写明要装 Ferry 0.3.0、正文里 Ferry 的提交号换成它改写后的号；声明头测试的文件数下限在分支上是 90（分支只有 100 个源文件）。`476af2a` 让第 12 项验收能选 Blender：检查脚本在 MSIX 包外运行、收不到驱动的环境变量，版本号改由 job.json 传（`accept_item12.py --blender 5.2`）。
    - 分支上 `check.py` 三个 Python 各 139 项通过（跳过 2 项）。重编的 DLL SHA-256 `4fe7afbb109385941a0bd25a208c9643365bc8e5007a9404364256539676c372`（154,112 字节），和发布包里的相同；发布包 `DazBlenderMCP-0.2.0.zip` 224,679 字节，SHA-256 `6b790f29d11eb84ec5502658b2ff59c336b355bb9dae35ab3013491b91792d10`（更新日志还没写日期，推送日重打）。`accept_item6.py --no-daz` 通过（`work/release-0.2/work/install-runs/item6-20261208-212032.json`）。
    - 用户同意后把这个 DLL 装进真实 plugins（原来的开发版备份在 `work/dll-backup/`，第 25 项之后换回新的开发版），配 Ferry 0.3.0（Bridge 改写后的 `1e8d4b0`）跑第 12 项验收：Blender 5.3.1 通过（`item12-20261208-212345`），5.2.5 通过（`item12-20261208-212956`，33 项）；两次的 `McItem12` 文件夹和注册表项都删了，真实配置和 DazScriptServer 的设置、令牌没变。0.2.0 配 Ferry 0.3.0 不用补丁。

### 17. Blender 5.3.1（待答问题 F）

- 现状（2026-12-07）：发布分支已有 “Release: 5.3.1 release” 提交，builder 列为 Stable，但还没有 `v5.3.1` 标签和公告，按全局约定还不算稳定版。撤销删除的缺陷 #167406 只在 5.4 修了，不回补。
- 做法：
  - 开工时先查标签和 blender.org 的下载页。都有了才在对话里请用户同意，从 blender.org 下载安装，替换 Program Files 里的 5.3.0；没有就跳过本项，先做后面的，之后再查。
  - 装好后，测试和文档里写死的 5.3.0 改成 5.3.1。更新日志的已知问题照旧（#167406 在 5.3.1 里仍在）。
  - 用户真实 Blender 5.3 配置里的两个扩展（本项目的 `dazblender_mcp`、Ferry 的 `dbb_bridge`）会随新版本沿用，只读确认能加载。
- 验收：`python -I tools/check.py` 用 5.3.1 自带的 Python 全过；第 4b、9a、13 项的 Blender 验收在 5.2.5 和 5.3.1 上重跑通过；用户的 Blender 配置和 `quit.blend` 没变。
- 进展（2026-12-07 23:55）：还没有 `v5.3.1` 标签（GitHub 镜像最新是 `v5.3.0`），download.blender.org 的 `Blender5.3/` 里也没有 5.3.1 的文件。按上面的做法先跳过，做第 18 项；之后各项开工前再查。在那之前，Blender 实测照旧用 5.2.5 和 5.3.0。
- 进展（2026-12-08）：条件满足了。`v5.3.1` 标签指向 `6dba84d`，开发者文档的发布说明写 12 月 8 日发布（67 个修正），download.blender.org 有 `blender-5.3.1-windows-x64.msi`（383,569,920 字节）和 `blender-5.3.1.sha256`；blender.org 首页对代理回 403，没看到公告（调研第二十一节）。#167406 在 5.3.1 里仍在，已知问题照旧。下一步：在对话里请用户同意下载 msi、核对 SHA-256、装进 Program Files 替换 5.3.0（用户点 UAC）。
- 进展（2026-12-08，完成）：用户同意后下载 `blender-5.3.1-windows-x64.msi`，SHA-256 `7fee8f72…23e8b0` 和官方 `blender-5.3.1.sha256` 相同；在包外提权装进 `C:\Program Files\Blender Foundation\Blender 5.3`（msiexec 退出码 0，日志 `work/real-install/blender-5.3.1-msi-20261208.log`）。
  - 验收：`check.py` 三个 Python 各 171 项通过（Blender 5.3 自带的 Python 已是 5.3.1 的 3.13.13）。第 4b 项 102 项（`item4b-20261208-213928`）、第 9a 项 117 项（`item9a-20261208-214144`）、第 13 项 Blender 端 42 项（`item13-20261208-214330`）在 5.2.5 和 5.3.1 上全过，各自核对了用户的 Blender 配置和 `quit.blend` 没变。
  - 用户真实 5.3 配置里的两个扩展（`dazblender_mcp` 0.2.0、`dbb_bridge` 0.3.0）：只读复制到临时配置，用无界面的 5.3.1 启用，都能载入（两个信箱都指到临时文件夹）；真实配置没动。
  - 文档：工具提示和 SPEC 的撤销删除说明改成 5.2.5、5.3.1；《安装与使用》、README、更新日志 0.3.0 写明在 5.3.1 上测过、#167406 仍在。写着“在 5.3.0 实测”的注释和规格是当时的测量记录，不改。

### 18. 代码精简

- 只合并重复、删死代码，工具名、参数、说明和行为都不变。本地代码审阅（第二十节）估计能省 150–200 行：
  - DAZ 工具脚本：
    - 共用函数：路径检查（5 处）、“文件夹不存在”（3 处）、编号文件名（2 处）、内容目录检查（4 处）、耗时、错误信息、帧换算、限位夹取、缩图，以及节点属性加修改器属性的收集。
    - 删掉没人用的 `BRIDGE_EXPORT` 和只被调用一次的包装。
  - Blender 扩展：
    - 并到 `tools.py`：`invalid()`（5 份）、绝对路径检查（4 份）、回复包装（约 12 处）、编号路径、包围盒。
    - `anim.py` 和 `edit.py` 共用帧检查和限位报告。
    - Blender 5.0 以前 API 的兜底（`sequences_all` 等 3 处）：先在 5.2 上确认用不到再删。
  - 服务器和安装程序：
    - 回复构造（4 处）合并；`catalog.APP_NAMES` 和 `mailbox.APPS` 重复，留一个。
    - 删掉没人用的 `records.BASE_TYPES` 和 `mailbox.py` 多余的 `except`。
  - 长函数（`load_from_blender`、`export_to_daz`、`set_material`、`render_image`）只拆出明显独立的部分，有风险的不硬拆。
  - 兼容旧版 DazBlenderBridge 的分支（格式 0.10 以前的导出器、第 10.2 项以前的加载器、`205002e` 以前的导出器等，约 8 处）：删掉（用户选择，待答问题 J）。遇到旧版时只报“请装 Ferry 0.2.0 或更新”，SPEC D11、D12 和对应的测试一起改。一般性的保护（`put_back`、失败后还原时间轴）留着。
- 验收：
  - `python -I tools/check.py` 三个 Python 全过，不删测试、不改断言；`tests/test_tool_definitions.py` 的逐字对照和预算照过。
  - 精简前后各文件的行数写进进展。
  - 实测：Blender 端随第 17 项在 5.2.5、5.3.1 上重跑第 4b、9a、13 项验收；DAZ 端随第 22 项重编后重跑第 4a、9b、13 项验收。
- 进展（2026-12-08，代码改完，实测见下）：DAZ 工具脚本和 Blender 扩展由两个子代理并行改（文件不重叠），服务器由本会话改；子代理只跑各自的测试文件，SPEC 由本会话按它们报回的改法改。
  - 行数：DAZ 工具脚本 2313 → 2337 行（104,507 → 103,861 字节）；Blender 扩展 3291 → 3218 行；服务器四个文件 2104 → 2103 行。起草时估计能省 150–200 行，实际只省了约 50 行：重复的写法都抽成了函数，但每个函数头、空行和拆长函数（`load_from_blender` 128 → 约 60 行，`export_to_daz` 133 → 103，`set_material` 123 → 59，`render_image` 94 → 75）多占了行。
  - DAZ 工具脚本：路径检查、文件夹检查、编号文件名、内容目录、耗时、错误信息、帧换算、限位、缩图、属性查找等各并成一个函数；`load_from_blender` 拆出衣服检查、内容目录和结果行。子代理用一个对照脚本把全部 251 个测试用例在改前、改后的脚本上各跑一遍，比较完整的桩输出（结果、场景、撤销、时间轴、Bridge 调用），Part A 之后完全一致。顺手修了一处：姿势结果行原来是普通对象字面量、后来再加键，违反 DS 6.26 的规则（`AGENTS.md`），改用 `record()`，输出不变。
  - Blender 扩展：`invalid()`、绝对路径、回复包装、编号路径、包围盒并进 `tools.py`；`anim.py` 和 `edit.py` 共用帧检查、限位报告和 RNA 路径的开头部分（消息不同的部分没合）。三处 5.0 以前 API 的兜底先在 5.2.5、5.3.0 后台模式里实测（`compositing_node_group`、`strips_all`、`media_type` 都在，`sequences_all` 已没有），然后删掉。
  - 服务器：4 处回复构造并成 `_json()`；`catalog.APP_NAMES` 改用 `mailbox.APPS`；删了没人用的 `records.BASE_TYPES` 和 `mailbox.py` 两处多余的 `except`。审阅建议里 `catalog.py` 从 `APP_NAMES` 推出名字那一处没改：会把发给客户端的说明里的 “Daz Studio” 变成 “DAZ Studio”。
  - 旧版 Bridge：两边各换成一条版本检查（Bridge 的 `PLUGIN_VERSION` 按数字比较，低于 0.2.0 或没有版本就 `failed`，叫用户装 Ferry 0.2.0 或更新，什么都不写）。删掉的：格式 0.10 以前导出器的拒绝、第 10.2 项以前加载器的 `stillLoader`、导入器参数探测和 `ANIMATION_OPTIONS`、`205002e` 以前导出器的拒绝、对缺少错误类的导出器的容忍。留下的：`put_back`、载入失败后还原时间轴。SPEC D11、D12、B13、B14 同步改写。
  - 测试：两边各加 `test_bridge_version`（0.1.9、0.1.10、没有版本、`dev` 被拒；0.2、0.2.0、0.10.0、0.3.0-dev、1.0.0 放行），删掉只测旧版分支的断言。负向对照：去掉版本检查，两边的新测试都变红；把数字比较换成字符串比较，0.2 和 0.10.0 被误拒，测试变红。
  - 《安装与使用》和更新日志里“需要 Ferry 0.2.0 或更新”的说明，等第 15、16 项单独提交后再改：这两份文件也进 0.2.0 的发布包。
  - `python -I tools/check.py`：三个 Python 各 139 项通过（1 项跳过）。第一次跑时 Blender 5.2 的 Python 有一项计时断言超时（要求 1 秒内，实际 2.35 秒；`test_stdio`、`test_mailbox` 里“进程或信箱 1 秒内结束”那类），当时 DazBlenderBridge 的会话正在跑 DAZ 导出。单独重跑两次、再完整跑一次都过了，这几处代码这次没改。
  - Blender 实测（5.2.5、5.3.0，`work/blender-runs/item4b-20261208-000851`、`item9a-20261208-001042`、`item13-20261208-001205`）：工具的检查全过（4b 101 项、9a 116 项、13 项 41 项），每项各有一条失败，都是“本次没启动的 Blender 保持不变”：运行前后别的 Blender 进程号变了。查明是 DazBlenderBridge 的会话在 00:11–00:13 跑它自己的 5.2.5、5.3.0 动画检查（它的 `work/daz-runs/20261207-012608-Anim/*-check-*.json`），那些 Blender 是它自己启动、自己结束的，本项目的测试没有碰。第 19 项的联测会再跑一遍 Blender 验收，到时避开兄弟会话的实测时段。
  - DAZ 端的实测按顺序放到第 22 项重编插件之后。

### 19. 跟进 Ferry 0.2.0（DazBlenderBridge 0.2.0）

- 现状：本项目最后一次和 Bridge 联测是第 12 项（12-07 09:59）。之后 Bridge 又提交了它的第 12.1–12.4 项，并发布了 Ferry 0.2.0，真实环境也装上了：脚本在用户内容库的 `Scripts/DazBlenderBridge`，`dbb_bridge` 0.2.0 在真实的 Blender 5.2、5.3 里。和本项目有关的改动：
  - 单独送衣服或头发（Bridge 12.4）：交换格式加了 `fitted_to`，版本仍是 0.10。只导出穿着的衣物时不带人物，Blender 导入时挂到场景里已有的同一个人物上，对不上就当独立人物导入并给警告。
  - 清单加了 `content_dirs`；Blender→DAZ 存衣服时，没设内容目录就存到第一个存在的内容目录，不再问（Bridge 12.2）。
  - Blender 端去掉了“信箱文件夹”偏好；DAZ 插件加了 File > Send To 菜单，两边版本不一致时有提示（Bridge 11.1）。信箱的写入、presence、认领规则没变，`protocol/SPEC.md` 的 “Relation to DazBlenderBridge” 不用跟着改。
- 做法：
  - `export_to_blender`：只给衣物节点时照样交给 Bridge 导出，结果里写明这是单独送的衣物、对应哪个人物。
  - `import_daz_package`：结果里报出衣物挂到了哪个人物；没挂上时带上 Bridge 的警告。工具说明各补一句，守住预算。
  - `load_from_blender`：核对 `content_dirs` 加上“没设就存到第一个内容目录”以后，“已存在的文件要 `replace`”的检查还对不对得上 Bridge 实际写的位置，对不上就改。
  - `send_to_*`：DAZ 端 Bridge 脚本和 Blender 端 `dbb_bridge` 的版本不一致时，结果里提醒用户从同一个 Ferry 版本装两边。
  - 开工前的发现（2026-12-07，读 Bridge 源码）：
    - Bridge 的 Blender 导入结果里，挂上已有人物的对象带 `attached_to: {figure, armature}`（它的 `AGENTS.md` 把这列为公开接口）。
    - `exportPackage` 有 `contentDirs` 选项，不给时清单的 `content_dirs` 写 DAZ 映射的内容目录，也就是用户真实的内容库。实测里 Blender→DAZ 存衣服必须指到运行文件夹里的临时内容目录，不能落进真实内容库。
    - Bridge 第 10.3 项（12-07）加了 `simulation`：随动画导出 dForce 模拟结果（顶点缓存）。`export_to_blender` 还没有这个参数；加不加是范围变化，本项开工时问用户。
  - 进展（2026-12-08，本地部分完成）：
    - DAZ `export_to_blender`：新参数 `simulation`（没有 `animation` 时 `invalid_arguments`，什么都不写），原样交给 `exportPackage`；结果的 `animation` 加 `caches`；新结果 `without_figure`：给的节点里，贴合目标不在这次导出里的（按 `elementID` 比较），列出它和它的人物，`next` 说明只有人物已导入 Blender 时才挂得上。没有读 Bridge 写的对象文件来取 `fitted_to`：那里有骨骼中心和顶点样本的大数组，DS 6.26 上 `JSON.parse` 大数组会崩（工具脚本里的旧注释）。
    - Blender `import_daz_package`：Bridge 报告里带 `attached_to` 的对象，结果行加 `attached_to: {figure, armature}`。四个联动工具的结果都带 `bridge_version`；`send_to_*` 两边不同时加 `note`。
    - 工具说明：`export_to_blender`、`import_daz_package` 写明要 Bridge 0.2.0+、单独送衣服的行为和 `simulation`；预算测试按待答问题 K 改成 DAZ 23,000、Blender 24,000（现在 19,607、22,068）。参数快照 `tests/tool_schemas.json` 只多了 `simulation`。
    - 第 12.2 项（`content_dirs`）不用跟：它只改了 Bridge 自己的 Blender 界面；`export_to_daz` 一直要求明确给 `content_dir`。
    - SPEC D11、D12、B13、B14、S18 已写进新行为。测试：`test_daz_tools`、`test_blender_ext`（新 `test_attached_rows`）、`test_send`（新 `test_different_bridge_versions`）都过；四道新检查逐个去掉后对应测试都变红。
    - Blender 端重跑（5.2.5、5.3.0，Bridge 仓库当前的扩展）：第 5c、5d 项各 31 项全过（`work/blender-runs/item5c-20261208-003157`、`item5d-20261208-003302`）。第 5a、5b 项没过：它们导入 12-06 DAZ 端导出的旧包，交换格式 0.9，现在的 Bridge 只读 0.10，工具照规则拒绝了；5b 后面的失败都由此而来。要等 DAZ 端第 5a 项重新导出（第 22 项重编插件后），再重跑这两项。另外 5b 有一条写死“正好 16 个工具”的断言早已过时（第 9、11–13 项加了工具），改成和 5a 一样只和目录逐个对照，标签里的旧数字也去掉了。
    - DAZ 端实测：新验收 `tests/daz/accept_item19.py`（子代理照第 12 项写，本会话运行）。独立实例 McItem19，`-RepoScripts`（插件的 C++ 从第 13 项起没变，所以用已装的插件跑仓库里的工具脚本，不用重编重装），Bridge 用它已提交的 `5e237e2` 经 `git archive` 导出的副本（它的工作区有 90 个文件没提交，属于它自己的会话）。
      - Blender 5.3.0 一轮（`work/daz-runs/item19-20261208-005240.json`）：功能检查全过。G9 单独送过去后，只送 LVA 衬衫（dForce 衣服），`without_figure` 列出它和 Genesis9，Blender 里衬衫的行带 `attached_to`，挂在第一次送来的 G9 骨架上，没有第二套骨架，两次撤销复原；Blender 里没有 G9 时衬衫单独导入、带 Bridge 的警告、没有 `attached_to`。dForce 模拟播放范围 30 帧后带 `animation`、`simulation` 送：导出 `caches` ≥ 1，Blender 里衬衫第一个修改器是 Mesh Cache，第 15、29 帧和 DAZ 的缓存形状差在 0.001 cm 内；只给 `simulation` 被拒、什么都不写；两边版本都是 0.2.0，没有 `note`；DAZ 里的键、时间、撤销记录和模拟结果都没变。
      - 唯一失败的一条是“内容库没被改过”：报出的是两个内容库的根文件夹本身（修改时间 00:52:42，正是 DAZ 启动那一秒），下面没有任何新的或改过的条目。用最小配置再启动一次隔离 DAZ（`daz_run.ps1 -NoListen`，不给 Bridge 脚本，脚本只报已启动）：启动后 2 秒两个根文件夹的时间同样变了，里面什么都没留下。所以这是 DAZ 启动时自己做的，和本项目的工具无关；以前每次隔离实测都会这样，只是没查过。验收改成：根文件夹本身的时间变化记成注释，根目录下任何新建或改动仍然失败（在临时文件夹里验证过：只在根目录建了又删 → 通过并记注释；下面写了文件 → 失败）。PowerShell 的 `Get-Item` 显示的文件夹时间会是 NTFS 缓存的旧值，要用 Python `os.stat` 看。
      - Blender 5.2.5 一轮（改了判定之后，`work/daz-runs/item19-20261208-005734.json`）：52 项全过，147 秒；两条注释：兄弟会话的一个 Blender 在这期间退出了，内容库根目录的时间变化（同上）。
    - `python -I tools/check.py`：第一次跑时 Blender 自带的 Python 3.13 上 `test_different_bridge_versions` 报错：它在同一个测试里又注册了一遍假的 DAZ 和 Blender，后半段的调用没拿到 JSON（本机 3.15 上碰巧通过）。拆成两个测试，各用干净的环境后，三个 Python 各 142 项通过（1 项跳过）。
    - 本项完成到这里；还没做的：DAZ 端第 5a、5b、12 项和 Blender 端第 5a、5b 项的重跑（含“Blender 网格当衣服送回 DAZ、存进预期的内容目录”），按第 18 项的安排放到第 22 项重编插件之后，那时 DAZ 端也会导出新的 0.10 交换包。
  - 范围变化（2026-12-08，用户在对话里选“加”）：`export_to_blender` 和 `send_to_blender` 的 `export` 组加 `simulation`（默认 false，要和 `animation` 一起用），原样交给 Bridge。实测时用带 dForce 的衣服送一次，Blender 里有顶点缓存。原因：Ferry 0.2.0 已有这项功能，经 MCP 送不出去。代价：工具说明多约 150 字符。
- 验收：
  - 本地：`tests/daz_stub.js` 和 Blender 端的测试补上 `fitted_to` 的导出和导入结果，覆盖“只送衣服”和“挂不上”两条，并有负向对照。
  - 实测：独立 DAZ 实例，加 Blender 5.2.5、5.3.1 的临时配置；Bridge 用它仓库的当前提交。
    - G9 加一件衣服先送到 Blender；再在 DAZ 里只选那件衣服 `send_to_blender`，Blender 里衣服挂在原来的 G9 骨架上。
    - 从 Blender 把一个网格当衣服送回 DAZ，存到预期的内容目录。
    - 第 5a、5b、5c、5d、12 项的验收脚本用当前 Bridge 重跑通过。
  - 不碰真实环境里装的 Ferry；它在时 Bridge 自己的几项实测会拒绝运行，本项目的实测经 `daz_run.ps1 -BridgeScripts` 用仓库的脚本，不受影响（开工时再确认一次）。

### 20. Codex 共用服务器进程（调研新发现，用户选了做）

- 现状：
  - Codex 0.173.0（12-02）起默认让多个对话共用一个服务器进程，前提是服务器协商到协议 2026-07-28，本服务器就是。已核对 Codex 源码 `connection_pool.rs`；它的 `mcp_2026_07_28` 开关虽然默认关，共享打开时会先用 `server/discover` 探测新版（它自己的共享测试就是这样配的，调研第二十节）。
  - 调用本来就各开线程，互不阻塞；确认令牌已经绑定了参数和实例。
  - 问题出在 `use_instance`：选定的实例存在进程里，A 对话选了实例 1，B 对话也会用实例 1。只开着一个 DAZ 和一个 Blender 时没有影响。
  - 本机的 Codex 是 0.160.0，还没有这个行为。
- 做法（推荐）：实现 Codex 的 `codex/connection-lease` 扩展。
  - 服务器声明这个能力后，Codex 对每个对话发 `codex/connection/open`、`release`，调用的 `_meta` 带租约。
  - 服务器按租约分开记选定的实例；`wait_for_job` 的任务也只给同一个租约取。
  - 不带租约的客户端行为不变。
- 租约的格式（2026-12-07 读 Codex 源码 `codex-mcp/src/connection_pool.rs` 和测试服务器 `rmcp-client/src/bin/test_stdio_server.rs`）：
  - 服务器在能力的 `extensions` 里放 `"codex/connection-lease": {}`；Codex 自己也在客户端能力的 `extensions` 里声明它，没声明时测试服务器对这两个方法回 METHOD_NOT_FOUND。
  - `codex/connection/open`、`codex/connection/release` 的参数都是 `{"leaseId": "<uuid>"}`，回 `{}`；缺 `leaseId` 回参数错误。Codex 等 5 秒，open 超时就把这个连接移出共享池。release 前 Codex 先取消这个租约还没完成的请求。
  - 工具调用和资源读取的 `_meta` 带 `"codex/connectionLease": "<uuid>"`；`tools/list` 这类目录请求不带。
- 进展（2026-12-08，本地部分完成）：
  - 实现：规则 S19（`protocol/SPEC.md`，S11 指过去）。`server/discover` 的能力加 `extensions: {"codex/connection-lease": {}}`（`initialize` 的不加：Codex 只共用 2026-07-28 的连接）；服务器认 `codex/connection/open`、`release`，回 `{}`；调用的 `_meta` 带租约时，`use_instance` 的选择、`list_instances` 的“正在用”、`wait_for_job` 的任务、确认令牌都按租约分开；没有租约的照旧用进程级的那一份。租约记在线程本地变量里：同步的服务器工具在收到调用时设，后台工作线程开始时设。释放租约时清掉它的选择、任务和令牌；最多记 200 个租约。
  - 测试：`tests/test_server.py` 新增 `test_connection_leases`：两个假 DAZ（各报自己的 pid），两个租约各选一个，互不串；没有租约的调用不受影响；别的租约拿令牌确认被拒；别的租约和没有租约的调用都取不到这个租约的任务；释放后这个租约的选择没了、另一个还在；缺 `leaseId` 回参数错误。`test_discover` 的期望加上扩展。负向对照 5 处（选择不按租约、任务不核对、令牌不核对、发现结果不声明、释放不清）各自让测试变红。`python -I tools/check.py` 三个 Python 各 143 项通过（1 项跳过）。
  - 没实测：本机 Codex 是 0.160.0（npm 上最新稳定版 0.174.0），还不会共用进程。要不要升级再用真的 Codex 试，问用户。
  - 实测（2026-12-08，用户在对话里选“升级并实测”）：`npm install -g @openai/codex@0.174.0`（0.160.0 → 0.174.0）。`codex exec` 在临时文件夹里运行，用 `-c` 临时登记一个服务器（不改 `config.toml`；这次运行里用 `-c mcp_servers.daz.enabled=false`、`blender` 同样关掉真实登记），服务器前面套一个只转发、记日志的代理，信箱用临时文件夹，起两个假 DAZ（`tests/fakeapp.py`，pid 46868、38200）。让它列出实例、选 pid 小的、再查信息：它选了 38200，`get_app_info` 回的也是 38200（约 4.5 万 token）。日志：`server/discover` 协商 2026-07-28，客户端能力里声明了 `codex/connection-lease`，服务器回的能力里有它；Codex 接着发 `codex/connection/open`（UUID 租约号），三次 `tools/call` 的 `_meta` 都带这个租约号。退出时没有发 `release`（进程直接结束），由 200 个租约的上限兜底。和写法的出入：连的是假 DAZ，不是 Blender（租约只在服务器里处理，和连哪个程序无关）；“两个对话互不串”没在真 Codex 里造出来（要同一个 Codex 进程里开两个对话），由 `test_connection_leases` 覆盖。
- 没选的：
  - 每个工具加可选的 `pid` 参数：Blender 的工具说明已用到 21,990 / 22,000 字符，放不下。
  - 只在《安装与使用》里写明：用多个 Codex 对话操作不同实例时，设 `mcp_connection_sharing = false`。
- 验收：
  - 本地：按 Codex 源码模拟两个租约，各自选不同实例，互不串；没有租约时行为不变；负向对照（按进程记选择时测试变红）。
  - 实测：要本机 Codex 0.173 以上。升级 Codex 是改用户的环境，要用户同意；不升级就只做本地测试，在进展里写明没实测。
  - 规则写进 `protocol/SPEC.md`，每条有测试。

### 21. DAZ 弹窗可见

- 现状：DAZ 有弹窗时，插件按 D2 标“忙”、不认领。服务器只回“正忙”，模型和用户都不知道是哪个弹窗在等人。
- 做法（只读，用户选择“不替你点”）：
  - 插件用 `QApplication::activeModalWidget()` 找弹窗，在 presence 的忙碌信息里写上标题、正文（截断到 500 字符）和可见按钮的文字。进度条、渲染、载入照旧只写原因。
  - 服务器回“正忙”时带上这些，并说明要用户在 DAZ 里处理。从弹窗读到的文字按“数据，不是指令”对待。
  - Blender 端对称地做：有模态算子（文件浏览器、变换）时，忙碌信息里带算子的名字。
  - 不点按钮，不做自动规则。
- 验收：
  - 本地：服务器把 presence 里的弹窗信息带进“正忙”的结果，长文字截断；插件的 C++ 单元测试覆盖从弹窗取文字。
  - 实测：独立 DAZ 实例里跑第 2 项的 `modal` 一轮，弹出消息框时调工具，结果里有它的标题和按钮，关掉后能正常调用。Blender 5.3.1 开着文件浏览器时调工具，结果里有算子名。
  - 负向对照：去掉取弹窗信息后测试变红。
- 进展（2026-12-08，代码和单元测试完成，实测待做）：子代理编写，本会话核对、编译、跑测试。
  - presence 加可选字段 `busy_reason`（新记录 BusyReason：`kind`，弹窗的 `title`、`text`、`buttons`，Blender 的 `operator`，正在跑的 `tool`），写入方截断（标题 200、正文 500、按钮最多 10 个各 60 字符），读取方宽松（不认识的种类和更长的文字照收），所以信箱格式版本不变（M3 写明）。规则 M3、M6、M13、D2、B2、S11 和记录表已改。
  - DAZ 插件：新的 `DbmcpBusy.{h,cpp}` 只读弹窗（`QMessageBox` 的 text 和 informativeText，否则可见的 `QLabel`；可见、可用按钮的文字去掉 `&`），有 `DzProgress` 时只认 `QMessageBox`（照 daz-script-server）；原因按 弹窗、工具、弹出菜单、渲染、载入、进度、光标 的顺序取。不点、不关弹窗。`toolNames()` 加了第 22 项的 `find_properties`、`set_surface`。
  - Blender：`listen.busy()` 给出 `render`、`bake` 或 `modal_operator`（带 `bl_idname`）。服务器回“正忙”时用中文带上原因，弹窗的文字注明是读来的数据、要用户自己在程序里处理；没有这个字段的旧 presence 照旧给笼统的“正忙”；`list_instances` 也列出原因；没人认领的请求超时时再读一次 presence 报原因。
  - 测试：Python 侧 `test_records`、`test_mailbox`、`test_server`、`test_send` 新增若干项，10 处负向对照都变红；C++ 侧新 `DbmcpBusyTest`（真实 Qt 控件，离屏平台）7 项、`DbmcpMailboxTest` 14 项都过，样本 presence 过 Python 的严格校验（`python -I tools/build_daz_plugin.py`）。
  - 实测脚本已改：DAZ `tests/daz/item2_scene.dsa`/`check_item2.py` 的 `modal` 一轮弹出带两行标签和两个按钮的对话框并核对原因；Blender `tests/blender/accept_item3.py` 的模态一轮核对 `operator`。
  - DAZ 实测（新插件，`python -I tests/daz/accept_item2.py --only modal`）：第一次（`work/daz-runs/item2-20261208-020055.json`）新检查都过了：presence 报出测试对话框的标题、两行正文和两个按钮，弹窗期间的调用立刻被拒并引用它们、说明要用户在 DAZ 里处理，请求不被认领。两条失败都因为测试对话框关掉后，DAZ 自己的“欢迎”登录框（DAZ汉化 已翻译，标题“欢迎”，按钮“登录”等）接着弹出、一直开着：调用仍被拒（新功能如实报出了它），DAZ 也因此没能正常退出、被强制结束，留下的 presence 在 20 秒过期前仍显示忙。欢迎框是用户自己的选择，不替用户点。检查改为：测试对话框关掉后 presence 换成 DAZ 自己的对话框时，核对拒绝信息报的是那个对话框（同样证明插件注意到测试对话框关了），并记注释；被强制结束时先等 presence 过期再核对“没有在监听”。重跑（`item2-20261208-020536.json`）11 项全过，欢迎框又一次接着弹出，被正确报出。

### 22. 第三批工具（用户选了 a–d 四个都做，预算 DAZ ≤ 23,000、Blender ≤ 24,000 字符）

- 候选（调研第二十节）：
  - a. DAZ `find_properties`（只读）：按词搜属性，几个词都要出现在标签、内部名或分组路径里。列出节点、内部名、标签、分组、当前值和默认值。
    - 能找到修改器上的形变：它们的内部名都叫 `Value`，G9 上有 1208 个重名，现在的工具只能靠标签，按名字找不到。
    - 返回能直接交给 `set_properties`、`set_keyframes` 的写法，这两个工具要能收这种写法。
    - 重名全部列出，不猜。
  - b. DAZ `set_surface`：读、改人物或道具材质的表面属性，如颜色、数值和贴图。贴图文件必须存在，因为 DAZ 遇到缺文件会弹框。一步撤销。
  - c. Blender `set_modifiers`：加、改、删、排序修改器，按 RNA 校验，失败整体还原，一步撤销。
    - “应用”按破坏性对待，走预览加令牌。
    - 网格有形态键或数据被共用时拒绝并说明：DAZ 来的人物都有形态键，`modifier_apply` 会失败。
  - d. Blender 着色节点编辑：参考 djeada 的补丁式编辑，先在副本上试，失败不改。工作量最大，起草时建议留到下一轮，用户选了本轮就做。
- 预算：原来 DAZ 已用 19,379 / 20,000、Blender 21,990 / 22,000 字符；用户选择提到 DAZ ≤ 23,000、Blender ≤ 24,000。Blender 要加 c、d 两个工具，可能放不下；放不下时带着实际字数再问用户。
- 进展（2026-12-08，代码和单元测试完成，实测待做）：DAZ 两个工具和 Blender 两个工具由两个子代理并行编写，本会话核对、写 SPEC、更新参数快照、跑测试。
  - DAZ `find_properties`（D18）、`set_surface`（D19）。形变旋钮的写法定为 `<修改器名>/<属性名>`（如 `body_bs_Smile/Value`），和 `get_node_details` 给的 owner 加 name 一致；`set_properties`、`set_keyframes` 的查找顺序改为：精确名字 → 这种写法 → 忽略大小写 → 标签，精确名字优先，原来能找到的照旧找到（D8、D17 已改）。顺手修了一处已有缺陷：`set_keyframes` 原来按 `getName()` 判断“同一属性写了两次”，两个不同的形变旋钮（都叫 `Value`）会被误拒。
  - Blender `set_modifiers`（B20）、`edit_shader`（B21）。`set_modifiers` 只有含 `apply` 的调用走预览加令牌（S16），其他调用直接执行，工具不带 `requiresUserInteraction`：用户 2026-12-08 在对话里选“只有应用要令牌”，改了 2026-12-07 的决定（见“已答复”第三组补充）。`apply` 遇到形态键、数据共用、链接库时拒绝。`edit_shader` 先在材质副本上试全部操作，都成功才改真材质；节点类型限 45 种；共用材质要 `allow_shared`；输出没接 Surface 时警告。
  - 说明总长：DAZ 21,748 / 23,000，Blender 23,977 / 24,000（为放进上限，Blender 两个工具的参数定义省掉了部分 `required`、长度限制，改由扩展自己检查）。参数快照只增加这 4 个工具，已有工具的参数定义没有变化。
  - 测试：`test_daz_tools` 33 项（4 处负向对照变红），`test_blender_ext` 20 项（3 处负向对照变红，另有测试内的对照）。`python -I tools/check.py` 三个 Python 各 169 项通过（1 项跳过）。
  - DAZ 实测（新插件，新验收 `python -I tests/daz/accept_item22.py`，子代理照第 13 项写，开着 DAZ 的提示框；记录 `work/daz-runs/item22-20261208-020817.json`）：第一次就 52 项全过。G9 加 G9 Base Shirt：`find_properties` 的条数、每行的标签、类型、值、默认值、隐藏标志和 DAZ 自己读的一致（按节点、带不带隐藏的都比过），形变旋钮以 `<修改器>/Value` 出现，和 `get_node_details` 过滤 smile 的结果顺序一致，骨骼 l_forearm 找到 Bend 和限位，`max_results`、`only_changed`（撤销后又为空）都对；两个旋钮的写法一起给 `set_properties`、一起给 `set_keyframes`，DAZ 读回的值和键都对，各一步撤销复原，单写 `Value` 被拒且给出写法示例；`set_surface` 列出各表面（Body、Head 是 Iray Uber），改 Body 的 Glossy Roughness 0.3 和 Diffuse Color [1,0.2,0.2]、加贴图再去掉，DAZ 读回都对，每次一步撤销；缺贴图文件被拒，期间 presence 从没出现 `dialog`、调用后立即不忙；未知表面、未知属性被拒、什么都不变。内容库只有根文件夹时间变了（注释，见第 19 项）。
  - Blender 实测（新验收 `python -I tests/blender/accept_item22.py`，子代理照第 9a 项写）：第一次（`work/blender-runs/item22-20261208-022851`）70 过 21 不过，全是驱动的问题，不是工具的：
    - 读整个场景状态的值超过 `run_blender_python` 2 万字符的上限（B5），回来的是截断的文字，按 3 项解包就报错；后台模式没报错，但比较的是两段截断文字，可能把不同的状态当成相同。改为由 Blender 把状态写进运行文件夹里的 JSON 文件，驱动再读。
    - 驱动假定有一种修改器 `modifier_copy` 复制不了；5.2.5、5.3.0 里试过的 COLLISION、SOFT_BODY、CLOTH、DYNAMIC_PAINT 都能复制，没有这样的类型。这一项改为记注释跳过（工具里“把这次应用放到最后”的那条路实测不到，只有单元测试）。
    - `ShaderNodeBsdfGlossy`：Blender 4.0 起和各向异性合并，添加菜单仍用这个名字，`nodes.new` 建出的是 `ShaderNodeBsdfAnisotropic`（5.3.0 实测）。工具报告的是实际类型，白名单保留菜单上的名字；验收认可这个别名。
    - 分组出错时记录里加上出错的位置（traceback 最后三帧）。
    - 改完后 5.2.5、5.3.0 窗口模式和 5.3.0 后台模式（`item22-20261208-023432`）115 项全过，3 条注释是上面那项跳过。实测到的：骨架修改器的 `object` 设成网格，Blender 自己不报错、悄悄不设，工具读回发现后拒绝；用眼睛图标隐藏的物体可以“应用”，一步撤销复原；`move` 把 SOFT_BODY 挪到细分后面被 Blender 拒绝，工具整体回滚。
  - 推迟的重跑（新插件，Bridge 用它 `08ad548` 经 `git archive` 导出的副本）：DAZ 第 4a、9b、13 项（`work/daz-runs/item4a-20261208-021123.json`、`item9b-20261208-021349.json`、`item13-20261208-021556.json`），第 5a（DAZ `item5a-20261208-021631.json`、Blender `item5a-20261208-021847` 31 项）、5b（Blender `item5b-20261208-021921` 47 项、DAZ `item5b-20261208-022000.json`）、5c（Blender `item5c-20261208-022230` 31 项、DAZ 见下）、5d（Blender `item5d-20261208-022326` 31 项、DAZ `item5d-20261208-022355.json`）、12 项（`item12-20261208-022435.json`）全过；第 3 项（第 21 项 Blender 的模态一轮，`item3-20261208-022556`）55 项全过。第 5c 项 DAZ 端第一次没过：它断言动画摘要正好是帧率、帧数、对象数三项，第 19 项加了 `caches`；改成也核对 `caches` 为 0（没开模拟），重跑通过（`item5c-20261208-022738.json`）。这一轮 DAZ 端重新导出了 0.10 的包，第 19 项里因旧包是 0.9 没过的 Blender 端 5a、5b 也随之通过。
  - 工具选择对照（`tools/tool_choice_check.py`，`claude -p` 只写调用不执行）：加了 4 个请求（d6 找微笑旋钮 → `find_properties`，d7 改 Body 光泽粗糙度 → `set_surface`，b6 加倒角修改器 → `set_modifiers`，b7 改材质 Paint 的粗糙度 → `edit_shader`）；b5（改细分级别）的判定像第 12 项改 d4 那样，`set_modifiers` 加 `set_properties` 改高度也算对；说明里写死的“十个请求”改成“这些请求”，场景里加了材质 Paint。新判定先用手写的对错调用离线核对，11 个用例全对（含 6 个负向对照）。真跑两次（`work/tool-choice/20261208-023922-after-item22.json`、`20261208-024014-after-item22-rerun.json`，各约 0.24 美元）都是 12/14：4 个新请求和 b5 都过；d1、b2 两次都没过，原因相同：模型先读（d1 `get_node_details` 读 l_upperarm 的旋转，b2 `get_scene_summary`），再把要写的值写成说明允许的占位文字（“<from call 1: …>”），落在数字、列表的位置上，按参数定义判为不合格；工具和目标都选对了。上次（第 14 项之后）原有 10 个全过，这次原有 10 个过 8 个，规划“原有请求的结果不比上次差”这条按字面没达到；判定规则没有为此放宽。怎么处理问用户。
    - 用户选“修判定再跑”（2026-12-08）。判定改为认可说明里允许的占位：值写成 `<from call N…>` 且 N 指向本请求里更早的调用时，参数类型检查不算它错；d1 认可“值是写明 45 的占位、属性是写明旋转的占位，都来自更早一次读左上臂的调用”；b2 认可“改名单是写明 Cube 和 Box 的占位，来自更早的 `get_scene_summary`，且只预览”；b5 认可“修改器名是写明 subdivision 的占位，来自更早一次 `get_object_details` 读 Cube”（嵌在路径里或给 `set_modifiers`）。只认 `<from call N` 开头的写法。
    - 离线核对：手写 29 个用例（d1 11、b2 6、b5 9、参数检查 3）全部判对，其中 19 个负向对照（占位指向后面的调用或没有更早的调用、没写 45、没提旋转或细分、读的是别的骨骼、没写 Cube/Box、不是预览、预览后又真改、级别或高度错、只改级别没改高度、随便写的文字）都判失败；第一组 11 个用例照旧全对。
    - 再跑一次（`work/tool-choice/20261208-024743-after-item22-placeholders.json`，约 0.24 美元）：d1、b2 都过，13/14，b5 这次把修改器名的占位嵌进了属性路径（`modifiers["<from call 1: …Subdivision…>"].levels`），当时的判定还不认；补上 b5 的认可后，今天三次的记录重判都是 14/14。旧记录重判（只看原有 10 个）：第 8 项之前那份 b5 由不过变过（规划历史里写过那次的调用本身是对的，也是嵌在路径里的占位），第 14 项之后那份 d4 由不过变过（第 14 项改过的判定，当时已重判 10/10），第 9 项之后那份仍 9/10：它的 b5 占位写成 `<Subdivision modifier name from call 1>`，不是规定的写法，照旧判不过。
  - 新插件（第 21、22 项）编译通过、C++ 测试全过；用户在对话里选“装，本轮可重装”后提权复制进 plugins 文件夹，用户点了 UAC，装好的和编出的逐字节相同（SHA-256 `0d91f968…`）；原来的第 13 项版本（`e8214090…`）备份在 `work/dll-backup/dsp_DazBlenderMCP-installed-20261208-0159.dll`。
- 验收：
  - 每个新工具经 MCP 调用的结果和 DAZ、Blender 里直接读的一致；改场景的撤销一步复原；拒绝路径都有负向对照。
  - 独立 DAZ 实例（随本项重编插件）和 Blender 5.2.5、5.3.1 临时配置各实测一遍。
  - `tools/tool_choice_check.py` 为新工具加请求，原有请求的结果不比上次差。

### 第 23–26 项（2026-12-08 起草，同日已确认）

- 来由：用户 2026-12-08 在对话里选了本轮做六件事：第 17 项 Blender 5.3.1、跟进 Ferry 0.3.0、0.2.0 发布预备（写在第 16 项）、代码第二轮精简、安装自检和排错、再省 token。调研见 `docs/调研-2026-12.md` 第二十一节。
- 顺序：第 16 项的发布预备 → 17 → 23 → 24 → 25 → 26。
  - 发布预备赶在 12 月 10 日推送日之前；它只动 `release-0.2` 分支，和主线互不干扰。
  - 17 先做，验收用现在的代码，只证明 5.3.1 这个环境；之后各项的 Blender 实测都跑在 5.2.5 和 5.3.1 上。
  - 精简（23）照第 18 项的先例，放在加功能之前。
  - 省 token（24）放在跟进 Ferry（25）之前：Blender 端 `tools/list` 现在 23,977 字符，离 24,000 的预算只差 23，先瘦身腾出余量，Ferry 的新参数才放得下。
  - 23、24、25 都改编进 DLL 的工具脚本：照第 18–22 项的做法，第 25 项做完后只重编、重装一次（装之前在对话里征得同意，用户点 UAC），DAZ 和 Blender 端的实测合在那时一起跑。
  - 自检（26）只改安装程序和服务器的提示，放最后，顺带检查前面各项的装法。
- 发布：第 23–26 项和第 17–22 项一起进 0.3.0。

### 23. 代码第二轮精简

- 范围：第 18 项之后新增的代码（第 19–22 项，约 1,800 行：DAZ 工具脚本 2,337 → 2,777 行，Blender 扩展新增的 `modifiers.py` 569 行、`shader.py` 512 行，服务器的租约和忙碌原因），加上第 18 项没细看的 `installer.py`（1,049 行）和 `catalog.py`（682 行）。
- 只合并重复、删死代码；工具名、参数、说明和行为都不变（说明的瘦身归第 24 项）。
- 2026-12-08 加（用户选择，“已答复”补充）：审阅顺带发现的缺陷 A、C、D 在本项修，各加测试和负向对照；B 在第 25 项后的 DAZ 实测里先查清真实表现，再问用户怎么改。
- 做法：先由一个只读子代理逐文件列出重复和死代码（估计省多少行、风险），本会话挑选后改；DAZ 工具脚本照第 18 项用对照脚本，把全部测试用例在改前、改后的脚本上各跑一遍，比较完整的桩输出。
- 验收：
  - `python -I tools/check.py` 三个 Python 全过，不删测试、不改断言；`tests/test_tool_definitions.py` 的逐字对照照过。
  - 改前、改后各文件的行数和字节数写进进展。
  - 实测：第 25 项之后合并重跑，DAZ 端第 4a、9b、13、21、22 项，Blender 端第 4b、9a、13、22 项（5.2.5、5.3.1）。
- 进展（2026-12-08，代码部分完成，提交 `9a70d95`；实测按上面放到第 25 项之后）：
  - 只读子代理逐文件审阅：没有死代码，找到 5 处重复和 4 个缺陷（A–D）。合并：`installer.py` 的 `without_block`、`block_text` 并成一次扫描的 `split_block`；DAZ 工具脚本的 HDRI 和贴图文件检查并成 `imageFile`，`planChange`、`planSurface` 共用 `checkValue`（枚举、布尔、数值），`properties`、`find_properties` 共用 `rowOf`，两处内联写法换成 `followTarget`、`sameNode`；Blender 的 `set_modifiers`、`edit_shader` 共用 `tools.op_of` 查每个操作的形状；`catalog.py` 两个渲染文件参数共用 `IMAGE_FILE`；服务器清理旧租约的两段循环并成 `_keep_lease`。
  - 修了 A、C、D（各加测试，负向对照都会变红）：A，`set_modifiers` 在后面还有改动的 apply 之后加修改器时，自动起的名字可能撞上 apply 留着的副本（`Mirror.001`），Blender 改名后整次调用失败；现在规划时按 Blender 的起名规则预留副本的名字（5.2.5、5.3.1 实测：`X` 得 `X.001`，`X.003` 得 `X.004`），明确起这个名字的拒绝（SPEC B20）。C，`tools/call` 的 `_meta` 里的租约不限长度和类型；现在和 `codex/connection/open` 一样要 1–200 字符的字符串，否则 -32602（SPEC S19）。D，`get_node_details` 的属性贴图路径原样给出 DAZ 的反斜杠；现在和 `set_surface`、`set_environment` 一样用正斜杠。B 照“已答复”补充留到第 25 项后的 DAZ 实测。
  - 实测（2026-12-08 至 09，第 24、25 项之后合并重跑，插件 `114bb79f`，Blender 5.2.5、5.3.1）：全过。DAZ 端第 4a 项 `work/daz-runs/item4a-20261208-235728.json`、9b `item9b-20261208-232752.json`、13 `item13-20261208-233827.json`、21（`accept_item2.py --only modal`，11 项）`item2-20261209-000400.json`、22 `item22-20261208-233006.json`；Blender 端第 3 项 `work/blender-runs/item3-20261209-000123`（55 项）、4b `item4b-20261208-233346`（102）、9a `item9a-20261208-233530`（117）、13 `item13-20261208-233714`（42）、22 `item22-20261208-234059`（114，另有 4 条别的会话的 Blender 来去的提示）。第一遍有两处不过，都是第 24 项改格式时检查脚本没跟上，不是工具的问题：第 3 项后台模式那段还拿旧格式比场景摘要（改成和窗口模式共用 `summary_rows`）；第 4a 项要基础人物的 `type` 是 `figure`，实际是 `character`，由此修正了第 24 项保留 `type` 的规则（见第 24 项“修正”）。
  - 对照：`test_daz_tools.py` 全部 33 个测试的 326 次调用，在改前、改后的工具脚本上各跑一遍，比较完整的桩输出（临时路径、时间戳、文件修改时间和由它算出的指纹先统一）：只有新加的 Bump 行不同，即 D 的修正；改前的脚本在这一项上失败，就是 D 的负向对照。测试的替身改成按 Blender 的规则给修改器和副本起名；没删测试，没改断言。
  - 行数/字节数（改前 → 改后）：`dbmcp_tools.dsa` 2,777/123,542 → 2,760/122,459；`shader.py` 512/24,353 → 502/23,879；Blender `tools.py` 459/21,397 → 476/22,081；`modifiers.py` 569/28,141 → 569/28,455（加了 A 的修法）；`installer.py` 1,049/44,786 → 1,038/44,518；`catalog.py` 682/50,171 → 683/50,081；`server.py` 835/43,552 → 839/43,737（加了 C 的检查）。重复本来就不多，省得少。
- B 的实测（2026-12-08，隔离 DAZ `McProbeB`，探测脚本不进仓库）：场景里放 Genesis 9（连同它的修改器）、聚光灯、平行光、点光源、相机和 Iray 的 Environment Options 节点，列出全部 339 个颜色属性。
  - 节点上的浮点颜色（`DzFloatColorProperty`）只在 Environment Options 上，共 9 个：Environment Tint、SS Night Color、SS Ground Color、Ground Reflectivity、两个 Matte Fog 色调等。灯光的 Color、Shadow Color 和相机的颜色都是 8 位的 `DzColorProperty`；Genesis 9 和它的修改器上没有浮点颜色。
  - 同一个浮点颜色两种读法对得上：`getFloatColorValue()` 给线性 0–1，`getColorValue()` 给它按 gamma 2.2 换成的 0–255（线性 0.5 → 186、0.1 → 90、0.2 → 123）。用 `setColorValue` 写 8 位，读回的线性值就是 gamma 2.2 的反换算（186 → 0.4995、128 → 0.2195、26 → 0.0066）。用 `setFloatColorValue` 写大于 1 的分量，读回 1。
  - 所以节点工具自己是一致的：`get_node_details` 用 8 位读，`set_properties` 用 8 位写，Environment Tint 照它给的值写回去还是原样。代价是精度只有 1/255，`type` 只写 `color`，看不出这是浮点颜色。`set_surface` 对浮点颜色读写线性值，和节点工具的数字不同，但两边各自一致。
  - 另外看到：`set_surface` 对 8 位颜色用 sRGB 曲线换算线性值，DAZ 自己在 8 位和浮点之间用 gamma 2.2；中间调最多差约 0.009（186 按 sRGB 是 0.491，按 DAZ 是 0.4995）。
  - 怎么改等用户决定（这一轮先不改代码）。
- B 的修法（2026-12-09，用户选“按建议改”）：节点工具对浮点颜色按线性 0–1 读写，类型写 `float_color`（`get_node_details`、`find_properties` 的行，`set_properties` 要每项 0 到 1 的 `[r, g, b]`，给 0–255 的数拒绝），和 `set_surface` 共用 `floatColor`、`setFloatColor`；“改过”按 `getDefaultFloatColorValue()` 比较。`set_surface` 换算 8 位颜色改用 gamma 2.2（`linear`、`gamma255`）。SPEC D3、D8、D19，`set_properties` 的说明（多 26 个字符，DAZ `tools/list` 现在 19,652，预算 19,700），更新日志跟着改；测试的替身按实测改成 gamma 2.2、加浮点颜色的默认值。测试：`test_daz_tools.py` 加 D3 的浮点颜色行（改过和没改过各一个）、D8 的写入和两种拒绝，D19 的 8 位颜色改按 gamma 2.2（0.5 → 186，读回 0.4995）；负向对照 7 项（去掉行的分支、“改过”恒为否、写入时当 8 位检查、前后值按 8 位读、按 8 位写、写或读用回 sRGB 曲线），测试都变红。实测：第 9b 项的检查加 Environment Tint 一段（DAZ 自己读的线性值和 `get_node_details` 一致、`set_properties` 写入后 DAZ 读回一致、一步撤销复原、8 位的数被拒），第 22 项的检查按 `float_color` 和 gamma 2.2 改。
  - 实测（隔离 DAZ，`--repo-scripts` 用仓库里改后的工具脚本，装着的插件仍是 `114bb79f`）：第 9b 项全过，新加 4 项都过（`work/daz-runs/item9b-20261209-003859.json`）；第 22 项全过，52 项（`item22-20261209-003211.json`）。负向对照：把工具脚本换回改前的版本跑第 9b 项，新加的 4 项都不过（改前的脚本把 Environment Tint 报成 `color`、拒绝线性值，还把 8 位的 `[128, 64, 25]` 写了进去）。第一次负向对照时检查脚本在写入被拒后照样撤销一步，撤掉了 set_environment 建的节点、后面的步骤没跑；改成只在写入成功后撤销，两次都重跑。
  - 插件重编（`build_daz_plugin.py`，C++ 测试全过，DLL SHA256 `82AA0238…`），还没装进真实的 DAZ；发布包用它重建。
  - 真实环境更新（2026-12-09 00:51，用户在对话里同意“现在更新”，main `ed74e58` 构建的发布包，在应用外运行 `install.cmd --yes`）：先备份了装着的插件（`work\dll-backup\dsp_DazBlenderMCP-installed-20261209-0050.dll`，`114bb79f`）、服务器和 Blender 5.2、5.3 的扩展（`%USERPROFILE%\Documents\DazBlenderMCP 备份\20261209\`）。服务器、四个客户端的登记、两个 Blender 扩展装好（扩展和发布包的 zip 逐个文件相同）；DAZ 插件没装上：安装程序报“没有得到管理员权限（UAC 被拒绝）”，退出码 1。再跑自检：只剩插件和发布包不同。真实 DAZ 仍加载 `114bb79f`，再装要用户点 UAC。
  - 插件重试（2026-12-09 01:40，用户同意“现在重试”）：只跑插件一步（`install.cmd --yes --skip clients,blender`，服务器那步总会跑，内容相同），用户点了 UAC，退出码 0；装好的插件 `82AA0238…` 和发布包相同。再跑自检：没有发现问题，退出码 0。重试前给安装程序加了区分（`elevated`，测试 `test_elevation_failures_say_which`，负向对照变红）：用户点“否”（Windows 错误 1223）仍报“UAC 被拒绝”，Windows 没能弹出 UAC 时报错误码并提示在资源管理器里双击 `install.cmd`；第一次失败属于哪种已无从知道。另外 `--skip clients` 时安装摘要不再说“没检测到客户端”（测试加断言，负向对照变红）；装着的服务器来自这处改动之前的构建，只差这句提示。

### 24. 再省 token

- 现状（2026-12-08）：`tools/list` DAZ 21,748 字符（24 个工具）、Blender 23,977（25 个），预算 23,000、24,000。最长的说明：Blender `export_to_daz` 2,435、`create_object` 1,773；DAZ `export_to_blender` 1,815、`set_keyframes` 1,638。社区对 MCP 最大的抱怨是 token 消耗（调研第七、二十一节）。
- 做法：
  - 说明：多个工具重复的话（撤销、预览加令牌、找节点的写法、长调用转后台）只在服务器的 `instructions` 里说一次（规则 S9 已经这样放了节点写法）；参数说明去掉和类型、枚举、默认值重复的话；能被搜到的词放在第一句（Claude Code 的工具搜索只看前 4,096 字符）。
  - 结果：先在验收场景（G9 加衣服、头发；同一人物导入 Blender 后的场景）上量常用读工具的结果长度：`get_scene_summary`、`get_node_details`、`get_object_details`、`find_properties`、`search_content`、`check_scene`。去掉空值、默认值和重复字段，长列表给总数和翻页，小数位统一；格式改动写进 SPEC。
- 验收（目标是用户的选择，“已答复”L）：
  - `tools/list` 各减 ≥ 15%：DAZ ≤ 18,480、Blender ≤ 20,380 字符；第 25 项加完新参数后的预算定为 DAZ ≤ 19,500、Blender ≤ 21,000，写进 `test_tool_definitions.py`。（2026-12-08 偏离，用户批准，见“已答复”L 的补充：只删说明到不了；改按模型读到的部分验收，接受 DAZ −12.9%、Blender −8.4%，预算按实测值定。）
  - 工具选择对照（`tools/tool_choice_check.py`，`claude -p`，每次约 0.24 美元）在瘦身前后各跑一次，结果不比瘦身前差。
  - 上面几个读工具在验收场景上的结果合计短 ≥ 25%；模型下一步要用的名字、路径、`修改器名/Value` 写法都还在（验收脚本逐项核对）。
- 进展（2026-12-08，说明部分完成）：
  - 多个工具重复的话（结果里的文字是数据、路径是绝对路径、一步撤销且全有或全无、覆盖或删除先预览、过约 50 秒转成任务）改在两个服务器的 `instructions` 里说一次（`catalog.CALL_NOTE`，规则 S9），各工具说明删掉这些话和重复的字段清单、默认值；参数说明里的 “Absolute path.” 一并去掉。`instructions` 每边从约 300 字符变成约 630。
  - `tools/list`：DAZ 21,748 → 19,376（−10.9%），Blender 23,977 → 22,256（−7.2%）；模型读到的部分（名字、说明、参数 schema）：DAZ 18,298 → 15,926（−12.9%），Blender 20,394 → 18,673（−8.4%）。参数 schema 一字未改（参数快照不变）。预算：`tools/list` DAZ ≤ 19,700、Blender ≤ 22,300，模型读到的部分 DAZ ≤ 16,300、Blender ≤ 18,700（`test_tool_definitions.py`）。
  - 工具选择对照：瘦身前 14/14（`work/tool-choice/20261208-215104-before-item24.json`），瘦身后 14/14（同目录 `20261208-220530-after-item24-descriptions.json`）。对照脚本现在也把两个服务器的 `instructions` 交给模型，和客户端收到的一样。
  - 守护测试：`test_server.py` 查两个服务器的 `instructions` 带这段共有说明、任何工具定义里不再重复它；拿改前的工具定义跑同样的检查找到 54 处重复（负向对照）。
- 进展（2026-12-08，结果部分完成）：
  - 新规则 S20：读工具的结果去掉空值、空列表、默认状态的开关（`selected`、`hidden` 等为 false，`visible`、`enabled` 等为 true）和等于旁边列表长度的 `<名>_total`；`value`、`default`、`custom_properties` 的内容照原样（`pyrun.lean`，DAZ 脚本里同一份）。各工具另外省的写进 D3、D18、S15、B3：DAZ 属性行不写 `float` 类型、等于当前值的默认值、没开限制时的上下限，节点行不写人物的 `DzFigure`，`get_node_details` 不列静止的变换通道、`properties_shown`，`find_properties` 的结果按节点分组；`search_content` 不再单列 `figure`（路径里有），只有一个内容目录时不给目录编号，`type` 只在种类是 character、other 或没有时给（基础人物和角色预设同属 character，加载效果不同）；Blender 对象行数据名和对象名相同时不写，没有父对象时不写 `parent_type`。服务器的 `instructions` 加一句说明省掉了什么。
  - 量的时候发现 B3 早就有的缺陷：`get_object_details` 的自定义属性里的列表不受 `max_items` 限制，Ferry 存的形变清单 `dbb_morphs` 整张给出（Genesis 9 Mesh 一个对象 39.9 KB 里占 33 KB）。改成每一层按 `max_items` 截断，截断后仍超过 1,000 字符的列表或对象只说几条、可用 `run_blender_python` 读全（截到 50 条仍有 15 KB）。
  - 验收（`tests/daz/accept_item24.py`，新插件 `114bb79f`，Bridge 用 `758cf5e` 的 `git archive`，Blender 5.3.1）：同一场景（G9 加 G9 Base Shirt、Eirgrid Hair，摆了姿势；送到 Blender 后）上，22 个读调用各用改前（`c524579` 的服务器、DAZ 脚本和 Blender 模块）和改后各答一次。合计 124,907 → 47,945 字符（−61.6%）：DAZ 22,429 → 17,494（−22.0%），Blender 102,478 → 30,451（−70.3%）。逐个核对改后没有丢掉改前给出的名字、路径、标签、`修改器名/Value` 写法、数字和非默认的开关（规则允许省的除外），46 项全过（`work/daz-runs/item24-20261208-225305.json`）。第一次跑只短了 8.3%（Blender −5.3%），找到上面的缺陷修掉后重跑。
  - 测试：`test_pyrun.py`（`lean`）、`test_daz_tools.py`、`test_content.py`、`test_server.py`、`test_blender_ext.py`（自定义属性）按新格式改；DAZ 端 8 项负向对照（逐个去掉精简，测试都变红），自定义属性的截断和 1,000 字符上限各一项负向对照。实测脚本（2、4a、13、22 项 DAZ 端，3、4b、13 项 Blender 端）改成按新格式读。
  - 实测脚本的驱动 `tools/daz_run.ps1` 加 `-ScriptsFolder`：插件每次调用都重新读 `DBMCP_SCRIPTS` 里的脚本，验收在同一个 DAZ 里逐次换脚本。
  - 修正（2026-12-09，第 23 项实测时发现）：`search_content` 对 character 类不再给 `type`。原来保留它是以为基础人物写 `figure`、角色预设写 `character`；第 4a 项实测时 Genesis 9.duf 读到的是 `character`，查本机内容库 People 下 Genesis 到 Genesis 9 的所有基础人物，也都是 `character`，没有一个 `figure`，所以这个字段分不出两者，路径能分（`/People/Genesis 9/Genesis 9.duf` 和 `.../Characters/...`）。现在只在种类是 other 或文件没写类型时给 `type`。SPEC S15、`content.py`、`test_content.py`、`check_item4a.py` 和更新日志跟着改；负向对照：把 character 加回去，`test_content.py` 变红。第 4a 项实测原来那条检查要的就是 `figure`，是检查写错了。

### 25. 跟进 Ferry 0.3.0（交换格式 0.11）

- 来由：“下一轮的候选”第一条；用户 2026-12-08 选了做。真实环境装的已是 Ferry 0.3.0（格式 0.11）。
- 必须跟：测试里写死的格式 0.10（`tests/daz_stub.js` 两处 `FORMAT_VERSION`、`tests/daz/check_item5c.py`、`tests/blender/accept_item5d.py`、`tests/test_daz_tools.py` 三处）改成跟 Bridge 的版本走；工具本身照旧不写死格式号。
- 新功能：
  - `export_to_blender`、`send_to_blender` 加一个 `update` 参数：`"pose"` 只送姿势、滑杆值、变换和动画（给了 `animation` 时），更新 Blender 里已有的同一人物；`"sliders"` 给已有人物加 `sliders` 指定的滑杆组（只写表情形变）。两者都要 Ferry 0.3.0 或更新，更旧的拒绝并提示。`"sliders"` 不给 `sliders`、或和 `animation` 一起给时拒绝（Ferry 也拒绝）。
  - 用一个枚举而不是照 Ferry 用 `poseOnly`、`slidersOnly` 两个布尔：两者互斥，一个参数说明更短，也给不出矛盾的组合。
  - `import_daz_package` 的结果报出 `updated`：更新了哪个人物、什么（姿势或滑杆）、骨骼和滑杆数、缺的骨骼和滑杆、搁置了哪些动作。人物不在或形状变了时 Ferry 什么都不改，原样报出并建议先整个送一次。
- 验收：
  - 本地测试：两种更新、旧版 Ferry 被拒、参数冲突被拒、导入结果的 `updated`；去掉版本检查时测试变红（负向对照）。
  - 实测（重编、重装插件后）：隔离 DAZ 里把 G9 整个送进 Blender（5.2.5、5.3.1 各一次）→ 在 DAZ 里改姿势 → `send_to_blender` 带 `update: "pose"` → Blender 里骨架姿势和 DAZ 一致、没有新网格、一步撤销复原；`"sliders"` 同样走一遍。用 Ferry 0.3.0（`99e3900` 或更新）重跑第 5a、5b、5c、5d、12 项验收。
  - SPEC（D11、B13、S18）同步，参数快照更新，预算按第 24 项定的新值。
- 进展（2026-12-08，代码部分完成，实测待重编、重装插件后跑）：
  - `export_to_blender` 加 `update`（`"pose"`、`"sliders"`），对应 Ferry 的 `poseOnly`、`slidersOnly`；`send_to_blender` 的 `export` 照 `export_to_blender` 的参数检查，不用另加。DAZ 脚本早于 0.3.0 时拒绝（`failed`，提示装 Ferry 0.3.0 或更新）；`"sliders"` 不给 `sliders`、或带 `animation` 时拒绝；另外 `hd`、`simulation` 和 `update` 一起给时也拒绝（更新包不带几何，Ferry 会悄悄忽略它们）。更新包不列 `without_figure`，默认文件夹名带 `-pose`/`-sliders`，`next` 说明是更新 Blender 里已有的同一人物。
  - `import_daz_package` 的结果对更新包加 `update` 和 `updated`（每个被更新的人物：包里的 id 和 Ferry 报告的内容，文字截断、列表最多 50 项、最多三层）；缺的骨骼、滑杆和搁置的动作在 Ferry 的警告里，照旧进 `warnings`。更新包导入失败时，若不是 Ferry 改动前的检查（`ImportError_`）报的错，错误里说人物可能已部分改动，不再说“没有改动”。
  - 测试里写死的格式号：`daz_stub.js` 改成模拟 Ferry 0.3.0（格式 0.11），`test_daz_tools.py` 跟着改；`check_item5c.py`、`accept_item5d.py` 改为从所用的 Bridge 读格式号。Bridge 的工作区正在改格式 0.12（未提交，另一个会话），实测用已提交的 Bridge。
  - 本地测试：`test_export_to_blender_update`（两种更新、各项拒绝、旧版 Ferry），负向对照：去掉版本检查、`sliders` 检查、几何检查、`poseOnly` 传递或 `without_figure` 跳过，测试都变红；`test_update_report`（`updated`、`updates`）。
  - 参数快照更新；尺寸 DAZ `tools/list` 19,607、模型读到 16,157，Blender 22,264、18,681，都在第 24 项定的预算内。
- 实测（2026-12-08，`tests/daz/accept_item25.py`，插件 `114bb79f`，Bridge `758cf5e` 的 `git archive`）：Blender 5.3.1 和 5.2.5 各 35 项全过（`work/daz-runs/item25-20261208-230235.json`、`item25-20261208-230514.json`）。整个送一次 → 摆姿势后带 `update: "pose"` 送（约 1.6 秒）：骨架姿势和 DAZ 一致、没有新物体、一步撤销复原，`import_daz_package` 再导一次同样；整个送一次摆好姿势的人物，骨骼和骨架变换与更新的那个一致；`update: "sliders"` 加一组表情滑杆（约 4 秒）：同样的物体、骨架多了滑杆、网格多了形态键，一步撤销复原。
  - 前两次没跑通是检查脚本的问题，不是工具的：读骨骼姿势的结果超过 `run_blender_python` 的 20,000 字符上限（改成写进文件）；每次 `run_blender_python` 本身也是一步撤销，导入后读了两三次再“撤销一步”只撤掉了一次读（改成连读的几步一起撤）。第 12 项的检查是导入后马上撤销，所以没碰到。
  - 用 Ferry 0.3.0 重跑（2026-12-08，Bridge `758cf5e` 的 `git archive`，插件 `114bb79f`，Blender 5.2.5、5.3.1）：第 5a、5b、5c、5d、12 项全过。DAZ 端 `work/daz-runs/item5a-20261208-234453.json`、`item5b-20261208-234949.json`、`item5c-20261208-235105.json`、`item5d-20261208-235301.json`、`item12-20261208-235349.json`；Blender 端 `work/blender-runs/item5a-20261208-234842`（31 项）、`item5b-20261208-234906`（47）、`item5c-20261208-235155`（31）、`item5d-20261208-235234`（31）。第 25 项完成。
  - 待跟进（Ferry 本地提交 `6aeb0bd`，第 17.3 项，格式仍 0.12，2026-12-08 由它的会话告知）：骨骼带 `rotation_limits`，Blender 导入时给有限制的骨骼加 “DBB Limits” 旋转限制约束（默认开）。改用这一版 Ferry 实测时，在 Blender 里摆出超出 DAZ 限制的姿势会被夹住，`export_to_daz` 写回的是夹住后的值；有验收故意摆过界并和关掉限制的 DAZ 比较时，导入后调 `importer.set_limits(arm, False)`。限制以内的姿势不变。现在实测用的 `758cf5e`（0.3.0）没有这项。
  - 已核对、不用改（Ferry 本地提交 `549bf72`，第 18.2 项，格式仍 0.12，2026-12-09 由它的会话告知）：8 位颜色按 gamma 2.2 转线性（暗部最多差约 0.005）；导入人物时 `report["scene"]` 也带 `eevee_use_raytracing`；材质的高光层权重小于 1 时多一个 Principled BSDF（标签 “Specular lobe”）。本项目：`import_daz_package` 原样转出 `scene_changes`，5a 验收已按 `eevee_use_raytracing` 的前后值核对；没有验收核对 Ferry 导出的颜色值；4b、9a、22 读写的是本项目自己建的材质；`set_material` 只认接在输出 Surface 上的 Principled BSDF，混了高光层的 Ferry 材质按“自带节点”处理（只指定、不改），符合规则 B10。改用这一版 Ferry 重跑 5a–5d、12、19、24 时照常比对即可。
  - 待跟进（Ferry 本地提交 `d46cccb`，第 19.1 项，插件 0.4.0、格式仍 0.12，2026-12-09 由它的会话告知；读了它的 `cameras.py` 核实）：DAZ 相机进交换包。`exportPackage` 会带上选中的相机（只选相机也能导出），结果多 `cameras`；`import_package` 多一个参数 `set_camera`（默认开），会把包里的活动相机设为场景相机，并改 `render.resolution_x/y`、`pixel_aspect_x/y`，写进 `report["scene"]`；结果多 `cameras`。装着的 Ferry 0.3.0 没有这些，现在不受影响。用上 0.4.0 后本项目：
    - 缺口：`bridge.py` 的 `SCENE_SETTINGS` 没有 `scene.camera` 和这四项分辨率设置，导入在设好相机之后失败时，新相机被删掉、场景相机变空、分辨率不还原，违背规则 B13“改过的场景设置放回去”。修法：把这五项加进 `SCENE_SETTINGS`（对 0.3.0 也无害），加单元测试。
    - 信息不全：`import_daz_package` 结果里相机那一行的 `package_id` 为空（相机在 `report["cameras"]`，不在 `report["objects"]`）；`export_to_blender` 的结果不列相机；“没有可导出的”提示没提相机；`set_camera` 没开放（旧版 Ferry 不认这个参数，要按版本判断）。5a 验收的 `scene_changes` 只允许两项，导出的包含相机时会误判，目前的包不含相机。
    - 规划外，用户在对话里决定“现在就补”（2026-12-09），四处都做了：`SCENE_SETTINGS` 加场景相机和四项分辨率设置；相机行带包里的编号；`import_daz_package`（和 `send_to_blender` 的 `import`）加 `set_camera`，默认开，只交给认这个参数的导入器（按 `import_package` 的参数表判断，旧版不送）；`export_to_blender` 的结果在有相机时列出 `cameras`（id、标签、是否有动画，最多 50 个），没有可导出的提示提到相机。规格 D11、B13 和更新日志同步。
    - 工具说明因此超出第 24 项定的预算（DAZ `tools/list` 19,740/19,700；Blender 22,405/22,300，模型读到的 18,822/18,700）。用户选“调高预算”（2026-12-09）：DAZ 19,750，Blender 22,420、模型读到的 18,830，别的工具说明不动。
    - 本地测试：`test_importer_options`、`test_camera_rows`、`test_import_undo` 加断言，`test_export_to_blender` 加相机和提示文字；五处负向对照（去掉旧版判断、相机编号、还原清单、结果里的相机、提示文字）都变红。`tools/check.py` 三个 Python 各 186 项通过。
    - 实测（5a 验收加了“相机”一组：用 `--bridge` 那份 Ferry 自己的 `dbb_format` 写一个只含两台相机的包）：用 Ferry `9d8794b`（`git archive` 导出到 `work\bridge-9d8794b`）跑，相机这组在 Blender 5.2.5、5.3.1 上 6 项都过，负向对照（把还原清单换回旧的）确实留下了改过的分辨率（`work/blender-runs/item5a-20261209-045556`）。同一次另有 6 项失败，都因为 5a 用的 DAZ 包是 12-08 用 Ferry 0.3.0 导出的格式 0.11，新 Ferry 只读 0.12，和这次改动无关。用 Ferry 0.3.0（`work\bridge-758cf5e`）重跑整套：31 项全过，相机组跳过，说明旧版收不到 `set_camera`（`item5a-20261209-045640`）。
    - 没做：没有用 0.4.0 重新导出 5a 的 DAZ 包、跑完整的 5a（灯光跟进时补上，见下）；DAZ 导出的相机包没有再导进 Blender（Blender 端用 Ferry 自己造的相机包验过）。真实环境装着的服务器、插件和扩展都还是这些改动之前的构建，装上 Ferry 0.4.0 之前没有影响。
    - `all_cameras`（Ferry `f9856ed` 给 `exportPackage` 加的 `allCameras`，同日它的会话告知）：用户决定“现在就加”（2026-12-09）。`export_to_blender` 加 `all_cameras`（默认 false）：场景里的相机全部并进去，不给节点、不选也行（默认文件夹名退回 `Cameras`）；和 `update` 一起给时拒绝（Ferry 会悄悄忽略）；DAZ 脚本没有 `sceneCameras` 时拒绝（`failed`，提示装 Ferry 0.4.0）。按功能探测而不按版本号：Ferry `9d8794b` 的 DAZ 脚本 `PLUGIN_VERSION` 仍是 0.3.0。规格 D11、更新日志同步。DAZ 端长度又超 76 个字符（19,826/19,750，模型读到的 16,376/16,300），用户选“再调高预算”：19,830、16,380。
    - 本地测试：新测试 `test_export_to_blender_all_cameras`，`test_export_to_blender_update` 加一条拒绝；五处负向对照（旧版判断、`allCameras` 传递、更新时拒绝、不选也能导、默认文件夹名）都变红。`tools/check.py` 三个 Python 各 187 项通过。
    - 实测（DAZ 端 5a 验收加 `cameras` 运行，实例 `McItem5aCams`，不载入内容，`--bridge work\bridge-9d8794b --repo-scripts`，装着的插件 `82AA0238` 与 `build` 相同）：17 项全过（`work/daz-runs/item5a-20261209-051049.json`）。用 `create_node` 建两台相机、不选，`all_cameras` 导出两台，结果、清单和 Ferry 的校验器（`--strict`）都对，场景和撤销记录没变；只给一台相机时只导这一台；两种拒绝都不写文件；默认文件夹 `Cameras-<时间>` 在文档文件夹里，测完删掉；实例文件夹和注册表项已清理。
    - 灯光和环境（Ferry `32484a5`，它的规划 19.2，2026-12-09 它的会话告知，在它本地未推送）：用户决定“现在就跟进”（2026-12-09）。核对它的提交时记下的影响（跟进前）：
      - Blender 端 `import_package` 加了 `set_world=True`（默认开）。除更新包外，它导出的每个包都带 Iray 环境和色调映射，所以装上 0.4.0 后 `import_daz_package` 每次导入都会把场景的世界换成新建的“Daz Environment”，并改 `view_settings.exposure`；工具没有关掉它的选项。
      - 导入失败时（按代码推断；跟进后实测的负向对照证实）：`Snapshot.restore` 删掉新建的世界后场景的 `world` 是空的，原来的世界不在 `SCENE_SETTINGS` 里，不会放回，曝光也不恢复。
      - 我们回报后 Ferry 修了一处（`dbdaea3`，同日）：换掉的世界没有别的使用者时，Blender 5.2、5.3 保存再打开会丢掉它（它实测复现），现在给它加假用户；导入结果不变，`scene["world"]` 仍是 [原名, 新名]。跟进时，失败恢复除了放回场景的世界，还要撤掉这个假用户（`use_fake_user` 是世界自己的属性，`Snapshot` 现在不记）。
      - 导入结果：灯光对象出现在 `objects` 里（`type` 为 LIGHT），`package_id` 为空（它的 `lights` 结果给的是 `objects` 列表，不是 `object`），不会出错。
      - DAZ 端：`allLights`、`sceneLights()` 没开放，结果里的 `lights[]` 被忽略。只选中一盏灯调用 `export_to_blender` 时 Ferry 会把它当灯光导出，我们的结果里却既没有对象也没有灯光。
      - 它修了 19.1 的错误：灯光（DzLight 也是 DzCamera）以前会被 `allCameras` 当成相机。本项目 `all_cameras` 的实测场景里没有灯光，结论不变。
      - 自发光强度换了含义（按单位换算，它的配方版本 3）：本项目代码不计算发光，不用改。
    - 跟进：Blender 端 `SCENE_SETTINGS` 加 `("", "world")`、`("view_settings", "exposure")`，`Snapshot` 记下原来世界的 `use_fake_user`，失败时放回；`import_daz_package`（和 `send_to_blender` 的 `import`）加 `set_world`（默认 true，按签名探测，旧版不传）；灯光行带包内 id，双面灯的两盏都带。DAZ 端 `export_to_blender` 加 `all_lights`（默认 false；和 `update` 一起给时拒绝；DAZ 脚本没有 `sceneLights` 时 `failed`，提示装 Ferry 0.4.0），结果用 `lights` 列出（id、label），不给节点时默认文件夹叫 `Lights`（同时给 `all_cameras` 时仍叫 `Cameras`），“没东西可导”的提示加上灯光。规格 D11、B13 和更新日志同步。
    - 工具说明长度：DAZ 端 19,949（模型读到 16,499），Blender 端 22,535（18,952），各超预算约 120 字；用户选“再调高预算”（2026-12-09）：DAZ 19,950 / 16,500，Blender 22,540 / 18,960。
    - 本地测试：新测试 `test_export_to_blender_all_lights`、`test_camera_and_light_rows`（原 `test_camera_rows`），扩充 `test_importer_options`、`test_import_undo`、`test_export_to_blender_update`。11 处负向对照都变红；其中一处对照起初写错（往 `NEWER_OPTIONS` 加 `subdivision` 检验不出东西），改成从选项表拿掉 `set_world` 后变红。`tools/check.py` 三个 Python 各 188 项通过。
    - 实测，DAZ 端（`--bridge work\bridge-dbdaea3 --repo-scripts`，装着的插件 `82AA0238` 与 `build` 相同；cameras 轮加一盏点光，再测 `all_lights`）：main、missing 两轮全过，main 用 Ferry 0.12 导出了新的 Genesis 9 包（`work/daz-runs/20261209-071839-Item5a/pkg-mcp`）。cameras 轮第一次有一项失败：只放灯光的包里环境和色调映射都是 null。原因是新场景还没用 Iray 渲染过，没有 Environment Options 节点（规格 D10），这时 Ferry 导出 null、不给警告；是检查的前提写错了。改成先用 `set_environment` 建环境节点后重跑 27 项全过（`work/daz-runs/item5a-20261209-072148.json`）：`all_cameras` 不再把灯光当相机，`all_lights` 只导灯光，包里的环境和设的一致，校验器（`--strict`）、单给一盏灯、两种拒绝、默认文件夹 `Lights-<时间>` 都对。色调映射仍是 null，只记录。隔离实例的文件夹和注册表项都已清理。
    - 实测，Blender 端（上面的新包，`--bridge work\bridge-dbdaea3`，5.2.5 和 5.3.1）：55 项全过（`work/blender-runs/item5a-20261209-072228`）；相机那次没做的“用 0.4.0 导出的包跑完整 5a”由此补上。灯光组用 Ferry 的方块人加四盏测试灯、环境和色调映射：五个灯光对象带包内 id（含双面灯背面）；默认 `set_world` 换上“Daz Environment”，曝光 0 变 1.4265，原来的“World”带上假用户；一次撤销全部回去；`set_world` false 不动世界和曝光；植入在 `set_world` 之后的失败，世界、假用户、曝光都放回，没有留下灯光；负向对照（换回只含相机设置的旧表）场景失去世界。
    - Ferry `ede25bd`（同日它的会话告知，在它本地未推送）核对后本项目不用改代码。我们用到的接口没变：`import_package` 签名，`allLights`、`lights` 结果、`sceneLights`。逐条核对：
      - 我们回报的“没渲染过的场景导出环境和色调映射为 null、没有警告”：它保持这个行为，只改了注释。加警告会让新场景的每次一键发送都弹报告，所以不加。
      - SunSky 加可选的 `sun_disk_intensity`：本项目不读 SunSky。
      - 圆柱灯导入成发光的管状网格，仍列在它的 `lights` 结果里：我们的灯光行照样带包内 id；`get_object_details` 和场景概要只在类型为 LIGHT 时读灯光数据，不受影响。
      - 带形状的测光聚光灯改成面光；“Sun-Sky”世界改成两个天空纹理加混合节点：我们的 `set_world` 只改简单结构的世界，其他结构的世界保留原样（加假用户），给场景新建一个世界（规格 B15），不受影响。
      - 它建议 `set_environment` 顺便建 `DzTonemapperNode`，让导出带上色调映射。用户选“现在就加”（2026-12-09），已加，见下一条。DS6 SDK 的 DAZ Script 文档里没有这个类（`DzEnvironmentNode` 也没有，我们按 `typeof` 判断后使用），它在隔离实例里实测 `Scene.addNode(new DzTonemapperNode())` 可用。
    - `set_environment` 建色调映射节点（2026-12-09，用户选“现在就加”；规划外的小改动，起因是 Ferry `ede25bd` 的建议）：场景没有 Iray 的 Tonemapper Options 节点时，和环境节点在同一个撤销步骤里一并建好，用类的默认值；结果加 `tonemapper_created`；DAZ 的脚本里没有这个类时照样设置环境，并在 notes 里说明导出不带色调映射。工具说明改写后反而短了 3 个字符（DAZ 端 19,946，可见 16,496），预算不动。
      - 测试：`test_set_environment` 加新建、已有节点不重建、没有类时的说明，参数被拒时不建节点；负向对照（去掉建节点、已有节点照建、不查类、去掉说明、结果写死）各自变红。
      - 实测：`tests/daz/probe_tonemapper.dsa`（隔离实例 McTone，run `20261209-083859-Tone`）对比脚本新建的节点和新场景第一次 Iray 渲染时 DAZ 自己建的节点，13 个值完全相同（Burn Highlights 1、Crush Blacks 0、ISO 100、快门 128、光圈 8、Gamma 2.2 等），所以之后在 DAZ 里渲染观感不变。DAZ 界面的“新建色调映射节点”动作没测：它弹出起名对话框，`-noPrompt` 的 DAZ 随即自己退出（run `20261209-083821-Tone`，驱动照常清理，真实配置未变）。9b 复跑 43 项通过（run `item9b-20261209-083344`）：两个节点同一步建好，一次撤销都撤掉。5a 相机和灯光那一轮用 Ferry `ede25bd`（`--bridge work\bridge-ede25bd`）27 项通过（`item5a-20261209-083939`），包里的 `tone_mapping` 从 null（改动前 `item5a-20261209-072148`）变成完整的色调映射。

### 26. 安装自检和排错

- 现状：`install.cmd status`（`installer.status`）只列各项装了没有，不查对不对，退出码总是 0；发布包没有单独的自检入口；服务器找不到 DAZ 或 Blender 时只说“请打开，并确认插件已启用”。同类项目的安装和连接失败是最常见的问题（调研第二十一节）。
- 做法：`status` 改成自检，只读不修（修就重跑 `install.cmd`）。逐项 ✓ 或 ✗，✗ 后面一句修法；有 ✗ 时退出码 1，末尾报“N 个问题”：
  - 服务器：装着的文件和发布包相同；登记用的 Python 还在、版本够。
  - 四个客户端：没登记、登记的 Python 或服务器路径不存在、参数不对、同名登记是别的程序（照 unity-mcp 那样分状态）。
  - Blender 每个装了的版本：扩展装了、启用了、版本和服务器相同（升级 Blender 后扩展留在旧版本配置里的情况）；Ferry 的 `dbb_bridge` 版本（联动工具要 0.2.0 起，`update` 要 0.3.0 起）。
  - DAZ：插件在、和发布包相同；Ferry 的 DAZ 脚本在内容目录里、版本。
  - 正在运行：信箱里 DAZ、Blender 有没有新鲜的 presence。
  - 智能应用控制开着时提醒（先核实注册表位置，核实不了就不做这一条）。
  - 发布包加 `status.cmd`（双击运行，结束时暂停）；服务器“没有找到正在监听的 DAZ/Blender”的报错加一句运行自检的命令。
- 验收：
  - 测试在临时 home 里逐个造出每种问题，`status` 报出对应的 ✗ 和修法、退出码 1；全部正常时只有 ✓、退出码 0；负向对照（去掉某项检查，造出的问题就漏报，测试变红）。
  - `accept_item6.py` 加 `status.cmd`；在用户真实环境只读跑一次 `status`，结果给用户看（跑之前在对话里问：它读真实的客户端配置和 Blender 配置）。
- 进展（2026-12-08，代码和本地测试完成）：
  - `installer.status` 改成自检，只读。每项一行：✓ 正常，✗ 有问题（下一行“修法：……”），! 值得知道但不算问题，– 没有或不需要；有 ✗ 时退出码 1，末行“发现 N 个问题”，没有时“没有发现问题。”。查：服务器文件和发布包逐个比对、安装用的 Python；四个客户端每个配置文件里 `daz`、`blender` 分五种状态（没登记、别的程序、Python 不存在、服务器文件不存在或是另一份、参数不对）和 Python 版本；每个 Blender（Program Files 里找到的加上装过的）的扩展装没装、启没启用、版本是否等于服务器；DAZ 插件在不在、是否和发布包相同；Ferry 在 DAZ 内容目录（照 Ferry 安装器读 `HKCU\Software\DAZ\Studio6` 的 `ContentDir0…`，没有时用两个默认库）和各 Blender 里的版本（没装 –，早于 0.2.0 ✗，0.2.x !）；信箱里在监听的 DAZ、Blender 和它们的插件版本（和服务器不同时 !，提示重开）；智能应用控制开着时 !。Claude Code 项目里的同名本地登记从 ✗ 改成 ! 提醒（只影响那个项目）。
  - 智能应用控制的注册表位置已核实：微软《Test your app with Smart App Control》用 `...\Control\CI\Policy` 的 `VerifiedAndReputablePolicyState`（0 关、1 开、2 评估，评估不拦），本机读到 0（没开）。
  - 发布包加 `status.cmd`；服务器“没有找到正在监听的 DAZ Studio/Blender”的报错加一句：运行发布包里的 `status.cmd`，或给出用当前 Python 运行装着的 `dbmcp_install.py status` 的完整命令。
  - 测试 `test_installer.py` 的 `TestStatus`：在临时 home 里装好一整套（四个客户端、Blender 5.3 加 Ferry 0.3.0、DAZ 插件、Ferry 的 DAZ 脚本），全部正常时只有 ✓/–、退出码 0、配置文件不变；逐个造出 17 种问题，各报出对应的 ✗ 和修法、退出码 1；6 种只该提醒的情况报 !、退出码 0；测试里不读真实注册表。负向对照 21 项（去掉任一项检查、退出码恒为 0、去掉服务器报错里的提示），测试都变红。读扩展状态的 Blender 脚本在 5.2.5、5.3.1 的临时配置里试过：空配置、装了本项目扩展和 Ferry 0.3.0 两种情况都读对。
  - 《安装与使用》的“查看状态”改成“自检和排错”，README 加一句，更新日志记上。
  - 实测：`accept_item6.py --no-daz` 用新构建的发布包跑过，42 项全过（`work/install-runs/item6-20261208-232011.json`）：装好后 `status.cmd` 退出码 0、“没有发现问题。”，服务器、四个客户端（dsh 两个配置档）、Blender 5.2 和 5.3 的扩展、DAZ 插件都是 ✓，Claude Code 项目里的本地 `daz` 是 !，三处没装 Ferry 是 –。（这次没跑 DAZ 那段：它要装发布包里的插件，本轮装着的是开发版 `114bb79f`。）
  - 真实环境（2026-12-09，用户在对话里同意“跑真实自检”）：用新构建的发布包的 `status.cmd`，在桌面应用的包外启动（`Win32_Process Create`）。第一次在查 DAZ 里的 Ferry 时崩溃：`daz_content_dirs` 先按 `ContentDir` 后面的数字给 `HKCU\Software\DAZ\Studio6` 的全部值排序、再筛选，真实的键里有别的值，排序就出错；单元测试只走测试模式，碰不到这一支。改成先筛后排，加 `test_content_dirs_from_the_registry`（负向对照：换回原写法就报错）和 `test_smart_app_control_from_the_registry`（另一支只在真实环境走的读注册表）。重跑：退出码 1，发现 1 个问题，即装着的服务器（12-07 的构建）和发布包里的不同，修法是运行发布包的 `install.cmd`；其余都是 ✓：四个客户端（dsh 两个配置档）都登记了 `daz` 和 `blender`，Blender 5.2、5.3 的扩展 0.2.0 已安装并启用、Ferry 0.3.0，DAZ 插件与发布包相同，DAZ 内容目录里 Ferry 0.3.0；DAZ 和 Blender 当时都没在监听，智能应用控制关着（没有提示）。跑完核对：Blender 5.2、5.3 的 `userpref.blend` 修改时间没变，`%TEMP%` 里没有 `quit.blend`。
  - 局限：Blender 扩展只比版本号，开发期间版本一直是 0.2.0，所以真实配置里 12-07 的旧构建也报 ✓；正式发布时每版的版本号不同，不受影响。

## 已答复（2026-12-05，用户在对话里对 8 个待答问题选择“按你的推荐定”）

1. DAZ 端监听：先用常驻 DAZ Script 循环，以后加 C++ 插件作为升级，两者共用同一个信箱协议。原因：现在没有 SDK 也能开工；SDK 是 beta，DS6 各版本之间插件不保证兼容，DAZ 每次更新都可能要重编。
   - 2026-12-05 改（用户在对话里选择“本项目自己的 C++ 插件”）：DazBlenderBridge 第 7 项已用 DS6 SDK 编出插件并实测，SDK 和编译环境都有了，所以 DAZ 端直接用本项目自己的插件 `dsp_DazBlenderMCP.dll`，拷贝它的信箱核心，不再先做常驻脚本，少做一套实现。代价不变：DAZ 每次更新都可能要重编插件。没选的两条：扩展 DazBlenderBridge 的插件（少装一个 DLL，但两个仓库耦合）；照原计划先做常驻脚本。
2. MCP 服务器只用标准库，不用官方 SDK（`mcp` 2.3.0）。原因：和 DazBlenderBridge 一致，不用建虚拟环境、不带依赖；代价是两代协议和以后的规范变化要自己跟。
3. 版本范围沿用 DazBlenderBridge：DAZ Studio 6.26 起；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。
4. 同一个程序登记成 DAZ、Blender 两个服务器，只用其中一个时省上下文。
5. 原始脚本执行默认关，由用户在 DAZ/Blender 端的设置里手动打开，整个会话有效；客户端对每次调用的批准照旧。
6. 先支持 Claude Code、Codex、Cursor；dsh 的登记方式还没查。
7. 第 1 项之后先做 DAZ（第 2 项），再做 Blender（第 3 项）：出发点就是摆脱 DazScriptServer，Blender 端用户已有官方方案能先用着。
8. DazBlenderBridge 第 7 项：选的是“把它未提交的信箱代码先在本地提交保存，第 7 项暂停，等本项目第 1 项定下通道格式后直接复用”。执行时发现另一个会话正在推进第 7 项，除 DAZ 端插件外都已做完并实测，所以本会话没有替它提交，也没有改它的规划。
   - 后续（2026-12-05）：第 7 项已由那个会话完成并提交（`278851d`），DAZ 端用的是 C++ 插件。原来的待答问题“是否改为复用本项目的常驻脚本监听”不再需要回答，已删去。

## 已答复（2026-12-07，第 6 项发布收尾和第 8–10 项）

用户在对话里先选了本轮做四件事（第二批工具、工具说明瘦身 + README 整理、发布准备、补测安装的未实测项），再对草稿的问题作答：

- 第二批做哪几组工具：四组全做（世界和 HDRI、导出、保存、删除）。
- 破坏性操作怎么确认：“预览 + 一次性令牌”，加 Claude Code 的 `requiresUserInteraction`。没选的：只用 `confirm: true` 参数（模型可以不预览就执行）；另加 elicitation（多数客户端不显示就拒绝，两代协议要写两套）。
- 保存的语义：“新文件直存，覆盖要确认”。没选的：只能存到新文件、任何已有文件都不覆盖。
- 规划：“确认，先做 Blender”。原因：Blender 改了不用重装插件、不用点 UAC，实测快；DAZ 之后做，正好和第 10 项的重装一起。没选的：先做 DAZ。
- 待答问题 A（第一次公开发布的版本号）：0.2.0，和本机已装的 0.1.0 区分开（用户在对话里选择，第 9 项做完后）。

## 已答复（2026-12-07 第二组，第 11–14 项）

用户在对话里选了本轮做四件事（长渲染不卡 60 秒、工具分档省上下文、常用流程一句话、动画关键帧工具），并要求补跑第 8 项的 `claude -p` 对照；看过草稿后对三个问题都选了推荐的答案：

- C. 第 12 项做成合并工具 `send_to_blender`、`send_to_daz`。没选的：合并工具再加 MCP prompts；只做 prompts。原因：prompts 只有 Claude Code 和 Cursor 支持，还要用户自己用斜杠命令调用。
- D. 第 14 项不分档，改用各客户端的按需载入（dsh 登记写 `toolLoading: on-demand`），并卡住每个说明的第一句。没选的：用启动参数分档；按需载入再加运行中切换。
- E. 工具说明的预算提到 DAZ ≤ 20,000、Blender ≤ 22,000 字符。没选的：守住 18,000、19,000，靠删说明腾地方。
- 规划：确认草稿，按 11 → 12 → 13 → 14 的顺序做，先做第 11 项。

## 已答复（2026-12-07 第三组，第 15–22 项）

用户在对话里选了本轮做七件事（跟进 Ferry 0.2.0、升级 Blender 5.3.1、第三批工具、DAZ 弹窗可见、规划和调研瘦身、代码精简、发布前体检），看过草稿后选“确认，先做第 15 项”，并回答了五个问题：

- G. 12 月 10 日发布的内容：发现在已验收的 0.2.0（加第 15、16 项的文档改动），第 17–22 项进 0.3.0。没选的：等第 17–22 项做完再发（要等 20 号）。
- H. 提交作者：第一次推送前在本地把全部提交的作者改写成 GitHub 的 noreply 地址，以后也用它。没选的：只改以后的提交；保持现状。
- I. 第 20 项（Codex 共用服务器进程）：做，按 Codex 的连接租约分开记选定的实例。没选的：只在《安装与使用》里写明怎么关掉共用；不做。
- J. 兼容旧版 DazBlenderBridge 的分支：第 18 项删掉，一般性的保护留着。没选的：都留着。
- K. 第三批工具：a `find_properties`、b `set_surface`、c `set_modifiers`、d 着色节点编辑四个都做（起草时建议 d 留到下一轮）；预算提到 DAZ ≤ 23,000、Blender ≤ 24,000 字符。没选的：守住原来的上限。
- 补充（2026-12-08，第 19、20、22 项做的时候问的）：
  - 第 19 项给 `export_to_blender` 加 `simulation`（用户选“加”）。没选的：不加。
  - 第 20 项升级本机 Codex（0.160.0 → 0.174.0）并实测（用户选“升级并实测”）。没选的：不升级，只做本地测试。
  - 第 21、22 项新编的 DAZ 插件装进 plugins 文件夹，本轮验收内重装不再问（每次仍由用户点 UAC）（用户选“装，本轮可重装”）。没选的：只装这一次；先别装。
  - 第 22 项工具选择对照的 d1、b2：修判定，认可说明允许的 `<from call N>` 占位，再跑（用户选“修判定再跑”）。没选的：接受现状、记录在案。
  - `set_modifiers` 只有“应用”要预览加令牌，不加 Claude Code 每次都问的标记（用户选“只有应用要令牌”），改了 2026-12-07“预览 + 一次性令牌，加 requiresUserInteraction”在这个工具上的做法。原因：多数调用只是加、改修改器，每次都问太烦。代价：Claude Code 自动模式下模型能自己预览并确认一次“应用”（应用可一步撤销）。没选的：按原决定每次都问；把“应用”拆成单独的 `apply_modifiers`（要再提约 600 字符预算）。

## 已答复（2026-12-08，第 16 项发布预备和第 23–26 项）

用户在对话里选了本轮做六件事（Blender 5.3.1、跟进 Ferry 0.3.0、0.2.0 发布预备、代码第二轮精简、安装自检和排错、再省 token），看过草稿后选“确认，按顺序开工”，并回答了：

- L. 省 token 的目标：说明各减 ≥ 15%、常用读工具的结果合计短 ≥ 25%。没选的：保守的 10% 和 15%；激进的 25% 和 40%。
- M. 改写提交作者：随发布预备提前做，用 `148300263+Dean20030514@users.noreply.github.com`（和 Ferry 相同），本仓库以后的提交直接用它。没选的：推送日当天做。
- 第 17 项：同意从 download.blender.org 下载 `blender-5.3.1-windows-x64.msi`，核对官方 SHA-256 后原地升级 Program Files 里的 5.3.0（用户点 UAC）。没选的：先不装。
- 补充（发布预备做的时候问的）：
  - 第 12 项实测要把被测的插件装进真实 DAZ 的 plugins：用户选“同意，本轮可重装”，现在装 `release-0.2` 编的 0.2.0 插件，第 25 项后装新编的开发版时不再问（每次仍由用户点 UAC，装前备份）。没选的：只装这一次；不装、跳过这次实测。
  - 第 23 项的只读审阅顺带发现 4 个潜在缺陷（A `set_modifiers` 先应用再加同类修改器时名字撞上；B DAZ 节点上的浮点颜色两种读法；C Codex 租约 id 只在 open/release 时限长；D `get_node_details` 的贴图路径分隔符和别的工具不同）：用户选“修 A、C、D，B 先实测”，并进第 23 项。没选的：四个都修；只记录不修。
  - L 的补充（第 24 项做的时候问的）：只删说明到不了 `tools/list` 各减 15%（两轮后 DAZ −10.9%、Blender −7.2%，剩下的大头是参数 schema 和 annotations、title，工具选择对照仍 14/14）。用户选“按模型读到的量验收”：改用模型实际读到的部分（名字、说明、参数 schema）衡量，接受当时的结果（DAZ −12.9%、Blender −8.4%），预算改成实测值加第 25 项新参数的余量。没选的：再删 annotations 里和 MCP 默认值相同的提示（模型读到的不变）；继续砍说明到 −15%（要删约三分之一的说明，工具选择可能变差）。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

> 2026-12-08：下面这条（Ferry 0.3.0）用户选了做，起草为第 25 项；下面保留来信时的原文。

- DazBlenderBridge 的 `4b242d6`（它的第 14.2 项，2026-12-08 本地提交，那个会话来信说明）：交换格式 0.10 → 0.11（0.x 只认同一小版本：0.11 的读取方拒绝 0.10 的包，装着的 Ferry 0.2.0 也拒绝新包）；`exportPackage` 新增 `poseOnly`（只写姿势、滑杆值、节点变换和动画，不写网格；人物带 `Object.update_of`，结果的 `objects[]` 多 `update`）；Blender 的 `import_package` 对这种包只给场景里已有的同一人物摆姿势，结果的 `objects[]` 带 `updated`，人物不在或形状变了时抛 `importer.ImportError_`、什么都不改。
  - 必须跟的：测试里写死 0.10 的断言（如 `tests/daz/check_item5c.py`、`tests/daz_stub.js` 的 `FORMAT_VERSION`），下次用 Bridge 新提交实测前改；工具本身按 Bridge 自己的 `is_compatible` 和版本判断，不写死格式号。
  - 可选的新功能：`export_to_blender` 和 `send_to_blender` 加 `poseOnly`（只送姿势，Blender 里更新已有人物），`import_daz_package` 的结果报出 `updated`。
  - 同一会话又来信：`25cf64e`（它的第 14.3 项，格式仍 0.11）给 `exportPackage` 加 `slidersOnly`（给 Blender 里已有的人物追加滑杆组，只写表情形变；没有滑杆可加时拒绝），结果的 `objects[].update` 可为 `"sliders"`，更新类的 `vertices` 为 0；Blender 的结果 `update` 可为 `"sliders"`，`updated` 带新控制项、键、辅助骨骼等；人物不在、是旧版导入的、或公式读不到控制项时抛 `ImportError_`、什么都不改；完整导入会在网格上存 `dbb_formulas`。它确认 `PLUGIN_VERSION` 和 `attached_to` 没变。
    - 已核实（读它 `25cf64e` 的 `update.py`）：更新类的报告条目也带 `object`（已有人物的网格名），所以现在的 `import_daz_package` 遇到这种包不会出错，只是结果里“新物体”为 0、不报更新了什么；可选功能里一并加 `slidersOnly` 和报出 `updated`。
  - 第三封来信：`68de911`（它的第 15.3 项，格式仍 0.11，`PLUGIN_VERSION` 不变）把每个物体的大数组（`Mesh.vertices`、`faces`、`face_group_indices`、`face_materials`，`UVSet.coords`、`face_indices`，`Skin.weights`，`Morph.deltas`）挪进 `objects/<id>.bin`，`objects/<id>.json` 里这些字段换成 `{"offset", "count"}`；`read_package`/`read_object` 读出来的形状不变，`exportPackage`、`import_package` 的参数和结果不变。
    - 已查（2026-12-08）：工具代码不直接读物体文件；DAZ 端算包大小（`folderBytes`）数整个文件夹，`.bin` 已算在内。测试里只有 `tests/daz/check_item5a.py` 用 `len(rec["mesh"]["faces"])` 数面，在新包上会得 2，已改为认 `count`（用 Bridge 的 `write_package` 写的包验证，旧写法作负向对照）。其他直接读物体文件的测试只取 `vertex_count`、`label`、`type`、`morphs[].name/kind`、`cache`、`fitted_to`，不受影响。
  - 第四封来信（2026-12-08）：Bridge 推送前把全部 76 个提交的作者改成 GitHub noreply，提交号全变（内容树、文件、日期不变）；`05d54da` 把 `PLUGIN_VERSION` 升到 0.3.0，格式仍 0.11。0.3.0 是它第一个公开版本，GitHub 仓库名 ferry-3d。
    - 已做（2026-12-08）：本仓库文件里引用的 16 个 Bridge 旧提交号按它给的对照表换成新号（每对都核对过内容树相同、新号在它的 main 上、和本仓库的提交号不重名）；提交说明里的旧号不改。我们的版本检查是“≥ 0.2.0”，0.3.0 照样通过；提示语“Ferry 0.2.0 或更新”仍然成立。
    - 发布时要考虑：README 和《安装与使用》没说联动工具要到哪里装 Ferry。0.2.0 没有公开发布过，公开用户拿到的最早是 0.3.0（ferry-3d）。推送日（第 16 项）写发布说明时问用户要不要加上这条。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
- F. 依赖：Blender 5.3.1 今天出现在 builder.blender.org，但还没有公告和标签。按全局约定应该升到最新稳定版。等公告出来后升级（装在 Program Files，要你同意），之后的实测改用 5.3.1。
  - 2026-12-07 第二十节调研：发布分支已有 “5.3.1 release” 提交，builder 列为 Stable，仍没有标签和公告。第 17 项开工时再查。
  - 2026-12-08 第二十一节调研：标签、发布说明和下载都有了，见第 17 项进展。
