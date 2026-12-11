# 规划

> 状态：第 1–14 项已完成（2026-12-05 至 12-07）。第 15–22 项 2026-12-07 已确认；到 2026-12-08：第 15、17–22 项完成（第 17 项换装了 Blender 5.3.1）；到 2026-12-09：第 23 项完成（实测已合并重跑；审阅发现的缺陷 B 已实测，怎么改待用户决定），第 24、25 项完成，第 26 项完成（12-09 在用户真实环境只读自检过一次）；第 16 项推送日之前的部分完成（12-08 补了许可声明头，做完了发布预备），推送日（12-10）的步骤待做；第 23–26 项和第 16 项的“发布预备”2026-12-08 起草，同日已确认。第 27–30 项 2026-12-10 起草，同日已确认，按 27 → 30 → 28 → 29 做；12-10 没有发布 0.2.0，第 16 项推送日的步骤留到 12-20。第 27 项 12-10 完成（`6dec938`）；第 30 项进行中，30.1（Rust 服务器）、30.2（Rust 安装程序）12-11 完成，30.3（打包、文档、删掉 Python 版）12-11 完成，实测验收通过；收尾时用户定了（“已答复（2026-12-11）”）：12-20 首次公开发布 main，版本号 0.3.0；删掉 `catalog.py`（30.4，12-11 完成）；Ferry 的衣服选项排成第 31 项（草稿待确认）。顺序 30.4 → 28 → 29 → 31，下一项是 28。各批规划的确认经过见文末的“已答复”。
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

### 第 15–26 项（已完成，第 16 项推送日的步骤除外）

原文（做法、进展、实测记录）2026-12-10 原样移到 [`plan-history.md`](plan-history.md) 的“第 15–26 项”一节（第 16 项还有推送日的步骤，留在下面）。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 15 | 规划、调研和 AGENTS.md 瘦身：`plan.md` 133.6 → 30.0 KB（第 1–14 项移到历史），`AGENTS.md` 23,212 → 18,375 字节（验收命令移到 `acceptance.md`），新增 `调研-要点.md`。 | — | 核对脚本（临时文件夹） |
| 17 | Blender 5.3.1：核对官方 SHA-256 后装进 Program Files 替换 5.3.0；测试和文档改到 5.3.1，#167406 仍在。 | — | `blender-runs/item4b-20261208-213928`、`item9a-20261208-214144`、`item13-20261208-214330` |
| 18 | 代码精简（实省约 50 行，拆了四个长函数）；兼容旧版 Bridge 的分支换成版本检查（要 Ferry 0.2.0 或更新）。 | D11、D12、B13、B14 | `blender-runs/item4b-20261208-000851`、`item9a-20261208-001042`、`item13-20261208-001205`；DAZ 端随第 22 项 |
| 19 | 跟进 Ferry 0.2.0：`export_to_blender` 加 `simulation`（dForce 顶点缓存）和 `without_figure`；`import_daz_package` 报 `attached_to`；联动工具带 `bridge_version`，两边不同时给 `note`。 | D11、D12、B13、B14、S18 | `daz-runs/item19-20261208-005240.json`、`item19-20261208-005734.json` |
| 20 | Codex 共用服务器进程：实现 `codex/connection-lease`，`use_instance` 的选择、任务和确认令牌按租约分开；Codex 升到 0.174.0 实测。 | S19 | `test_connection_leases`；`codex exec` 实测（见历史） |
| 21 | DAZ 弹窗可见：presence 的 `busy_reason` 带弹窗的标题、正文、按钮（只读，不点），Blender 带模态算子名。 | M3、M6、M13、D2、B2、S11 | `daz-runs/item2-20261208-020536.json`、`blender-runs/item3-20261208-022556` |
| 22 | 第三批工具：DAZ `find_properties`、`set_surface`，Blender `set_modifiers`（只有 apply 要令牌）、`edit_shader`；形变旋钮写成 `修改器名/Value`。 | D8、D17、D18、D19、B20、B21、S16 | `daz-runs/item22-20261208-020817.json`、`blender-runs/item22-20261208-023432`、`tool-choice/20261208-024743-after-item22-placeholders.json` |
| 23 | 代码第二轮精简，修了审阅发现的缺陷 A、C、D；B（DAZ 浮点颜色）实测后改为按线性 0–1 读写、8 位颜色按 gamma 2.2 换算。 | B20、S19、D3、D8、D19 | 第 25 项后合并重跑（见历史）、`daz-runs/item9b-20261209-003859.json` |
| 24 | 再省 token：共有的话改在 `instructions` 里说一次，读工具的结果去掉默认值（S20）；模型读到的工具定义 DAZ −12.9%、Blender −8.4%，读结果合计 −61.6%。 | S9、S15、S20、D3、D18、B3 | `tool-choice/20261208-220530-after-item24-descriptions.json`、`daz-runs/item24-20261208-225305.json` |
| 25 | 跟进 Ferry 0.3.0（格式 0.11）：`update`（`pose`、`sliders`）和导入结果的 `updated`；之后跟进 Ferry 0.4.0 的相机、灯光和环境（`all_cameras`、`all_lights`、`set_camera`、`set_world`），`set_environment` 一并建色调映射节点。 | D11、B13、S18 | `daz-runs/item25-20261208-230235.json`、`item25-20261208-230514.json`、`item5a-20261209-083939.json`、`blender-runs/item5a-20261209-072228` |
| 26 | 安装自检：`status.cmd` 逐项 ✓/✗/!/–，✗ 附修法，有问题时退出码 1；服务器找不到程序时提示运行它；12-09 在真实环境只读跑过一次。 | — | `install-runs/item6-20261208-232011.json` |

真实环境 12-09 装的是 main `ed74e58` 构建的开发版（插件 `82AA0238…`，服务器和 Blender 扩展同一个发布包）。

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

- 2026-12-11 改（见第 27–30 项的“发布”）：12-20 发的是 main 的 0.3.0，上面 `release-0.2` 分支的步骤作废（分支和 `work/release-0.2` 留着备查）。推送日之前做：版本号改到 0.3.0（`src/dbmcp/__init__.py`、`rust/Cargo.toml`、`daz/plugin/CMakeLists.txt`、Blender 扩展的 manifest）；重编 DAZ 插件和 Blender 扩展，经同意把新插件装进真实 DAZ（用户点 UAC，装前备份）；`build_release.py` 打 0.3.0 包；重跑第 6 项（带 DAZ）、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器和 `tools/codex_lease_check.py`；更新日志的 0.2.0 一节注明没有公开发布。推送日当天的顺序照上面，只是标签是 `v0.3.0`、发布包是 0.3.0。

### 第 27–30 项（2026-12-10 起草，同日已确认）

- 来由：用户 2026-12-10 在对话里选了本轮做“用最新 Ferry 全面联测”“支持 Claude 桌面版”“按调研结果做简便化”，Rust 重构选“排进规划，单独做”。没选：当晚（推送日）发布 0.2.0，第 16 项推送日的步骤留到下一个推送日 12-20。调研见 `docs/调研-2026-12.md` 第二十二节。草稿看过后的答复见“已答复（2026-12-10）”。
- 顺序：27 → 30 → 28 → 29（用户选“Rust 提前到 27 之后”）。
  - 联测（27）先做：只验证现有代码，查出的问题先修，也给 Rust 移植留一份基准结果。
  - Rust（30）接着做：28、29 对服务器和安装程序的改动直接写成 Rust，不用移植两次。代价：移植期间没有新功能。没选的顺序：27 → 28 → 29 → 30（28、29 先用 Python 做，再一起移植）。
  - 27 要重编 DAZ 插件：`c60bf08` 以后工具脚本改过，装着的 `82AA0238` 比 `daz/plugin` 旧。装进真实 DAZ 的 plugins 之前在对话里征得同意（用户点 UAC），装前备份。28、29 若再改工具脚本，就在 29 做完后再重编一次。
- 开工前（全局约定“依赖版本”）：用户同意把本机 Node 26.14.0 升到最新 LTS 26.15.0、Visual Studio 2026 18.12.1 升到 18.13.0。Python 3.15.3、Rust 1.100.1、Blender 5.2.5 和 5.3.1 已是最新；Blender 5.2.6 计划 12-15 发布，出来后再问。Qt 留在 6.10.3：DAZ Studio 6 自带的就是它，插件必须一致。另照第 15 项的做法给规划瘦身（用户同意，规划外）：完成的第 15、17–26 项原样移到 `plan-history.md`。
- 发布：12-20 推送日按第 16 项发 0.2.0（仓库公开，建在 Dean20030514 名下：用户 12-10 选的，当时问的是当晚发布的情形）；27–29 项进 0.3.0；Rust 版进哪个版本，第 30 项做完时再问。
  - 2026-12-11 改（第 30 项收尾，用户在对话里选，“已答复（2026-12-11）”S、T）：12-20 首次公开发布 main，版本号 0.3.0，即 Rust 版加上更新日志“0.3.0（未发布）”那批改动；0.2.0 不公开发布，`release-0.2` 分支不再发。第 28、29 项（和确认后的第 31 项）在 12-20 前做完就一起发，没做完的进 0.4.0。原因：用户要首发就是 Rust 版，而 main 上 Rust 版和 0.3.0 的改动分不开；叫 0.3.0 不用重排更新日志。代价：版本号改到 0.3.0 后 DAZ 插件和 Blender 扩展都要重编，发布前的实测要把新插件装进真实 DAZ（到时单独问）。

### 27. 用最新 Ferry 全面联测

- 现状：主线已跟到 Ferry 0.4.0 的相机、灯光、环境和色调映射（第 25 项的补充），但这些都是一块一块实测的；完整的 5a–5d、12、19、24、25 项验收最后一次是 12-08 用 Ferry 0.3.0（`758cf5e`）跑的。Ferry 之后有 18 个提交（到 `a2dcc68`，格式 0.12，`PLUGIN_VERSION` 仍是 0.3.0）：旋转限制（`6aeb0bd`，导入时给有限制的骨骼加 “DBB Limits” 约束，默认开）、Euler 分解、手指、颜色和材质（`549bf72`）、相机（19.1）、灯光和环境（19.2）、Blender→DAZ 相机的格式部分（19.3，暂停）。
- 做法：
  - Ferry 用开工时它已提交的最新版本，`git archive` 到 `work\bridge-<提交>`（它的会话可能正在改工作区）；DAZ 插件按上面重编、经同意后装上，DAZ 端不再用 `--repo-scripts`。
  - 按依赖顺序跑，Blender 端都在 5.2.5 和 5.3.1 上：5a（DAZ main、missing、cameras → Blender）→ 5b（Blender → DAZ）→ 5c → 5d → 12 → 19 → 24 → 25。新插件顺带回归 DAZ 端第 2 项（modal）、4a、9b、13、22。
  - 不过的分三类处理：本项目工具的问题当场修（加测试和负向对照）；检查脚本跟不上 Ferry 的新行为（如摆过限位的姿势被夹住）就改检查，在进展里写明为什么；Ferry 的问题写成文字发给它的会话，不改它的文件。
  - 避开 Ferry 会话的实测时段：`daz_run.ps1` 退出码 3（有 DAZ 开着）时先问，别的会话的 Blender 来去只记注释。
- 验收：上面每项在两个 Blender 版本上全过，记录逐项写进进展；隔离实例的文件夹和注册表项都清理掉；用户的 Blender 配置、`quit.blend`、DAZ 配置和内容库没变。
- 进展（2026-12-10）：
  - 准备：VS 2026 升到 18.13.0（MSVC 14.52.37025），Node 已是 26.15.0（另一会话 12-10 升的）。插件用 `4e34d8d` 重编，C++ 测试 14 + 7 全过；用户同意后装进真实 DAZ 的 plugins（用户点 UAC），SHA-256 `ACE111A4…`，旧的 `82AA0238` 备份在 `work\dll-backup\dsp_DazBlenderMCP-installed-20261210-2220.dll`。Ferry 用 `a2dcc68` 的 `git archive` 快照 `work\bridge-a2dcc68`（格式 0.12）。
  - 5a：DAZ 端 main、missing、cameras 全过（`work\daz-runs\item5a-20261210-223331.json`）；Blender 端 5.2.5、5.3.1 共 55 项全过（`work\blender-runs\item5a-20261210-223550`）。
  - 5b：Blender 端 47 项全过；DAZ 端第一次 1 项不过：载入人物包后两根上臂扭转骨的 XRotate（-11.25、-3.75）和两只眼睛的 YRotate（∓3）与姿势预设里的值（0）不同。原因是 Ferry `70fa29e`（12-08，格式 0.12）起预设写骨骼自己的值，ERC 公式加上去的部分由姿势资源的 `shown`（Ferry SPEC 第 28 条）给出，Ferry 的加载器按它校正；DAZ 显示的值正是 `shown` 的值，行为正确，是检查过时。改检查：`check_item5b.pose_values` 和 `tests/anim_preset.preset_series`（5d 用）先用 `shown` 覆盖预设值再比较；离线核对这 4 个通道的 `shown` 正好是 -11.25、-3.75、-3、+3，不用 `shown` 时就是这次的失败（负向对照）。重跑全过（`item5b-20261210-224159.json`）。
  - 5c：DAZ 端全过，Blender 端 31 项全过。5d：Blender 端 31 项全过，DAZ 端全过（三个包都带 `shown`，改过的检查被用到）。
  - 12、24、25 各在 5.3.1 和 5.2.5 上跑一次，19 两个版本同开：全过（第 19 项 1 条备注：DAZ 启动时刷新内容库根目录的修改时间，下面没有文件变动）。第 24 项精简结果的长度：DAZ 少 22%，Blender 少 70%，合计少 62%。
  - 和 Ferry 会话的 DAZ 实测撞了两次（`daz_run.ps1` 退出码 3）：两次都是它的隔离实例（如 `BxCamBack`），会自己结束。没有先问用户，而是等 DAZ 空闲 30 秒再启动（和上面“先问”的写法不一致，交付时已说明）；没有见到用户的真实 DAZ 开着。
  - Ferry 会话联测期间在本地提交了 `6bfb697`（19.3，Blender 相机回 DAZ）：只新增接口，本轮没有跟进；`export_to_daz` 带相机列为下一轮候选。

### 28. 支持 Claude 桌面版

- 现状：安装程序登记 Claude Code、Codex、Cursor、dsh，Claude 桌面版（Windows）没做。本机实测（12-10）：桌面版在用的配置是 `%LOCALAPPDATA%\Claude-Data\claude_<包号>\claude_desktop_config.json`；MSIX 包的 `LocalCache\Roaming\Claude\` 里那份 10-28 以后没再改过；`%APPDATA%\Claude\` 不存在（非 MSIX 安装和官方文档用它）。桌面版聊天用协议 2025-11-25、不声明表单；`.mcpb` 只自带 Node，`python` 类型用用户自己的 Python（调研第二十二节）。
- 做法：
  - 安装程序加客户端 `claude-desktop`：按 `Claude-Data\claude_*`、`Packages\Claude_*\LocalCache\Roaming\Claude`、`%APPDATA%\Claude` 的顺序找在用的配置（几处都有时取最近修改的，另外几处在自检里报 !），在 `mcpServers` 下写 `daz`、`blender`，和别的客户端一样写 `dbmcp.exe` 的绝对路径（本项在第 30 项之后，写在 Rust 的安装程序里），只替换同名的两项、别的原样留着，写前留 `.bak`；`--clients` 认这个名字；卸载只删我们那两项；桌面版开着时提示“重启 Claude 桌面版后生效”。
  - 自检照别的客户端分五种状态，另报“桌面版开着、改动要重启才生效”。
  - 不打 `.mcpb` 包（理由见调研第二十二节）。
  - 先量桌面版运行时会不会把内存里的配置写回、盖掉安装程序的改动：在临时配置上量不了，经同意后在真实配置上量（先备份）；会盖掉就改成要求先关桌面版。
- 验收：
  - 单元测试在临时 home 里覆盖三种位置、几处都有、都没有、配置里已有别的服务器和别的键；安装、卸载、自检的结果和退出码；负向对照（去掉找位置的某一支、写时丢了别的键、卸载多删）测试变红。
  - `accept_item6.py` 加桌面版那段（临时配置）。
  - 实测：经同意写进真实配置后，由用户重启 Claude 桌面版（会中断正在运行的会话，本会话也在其中，放在本项最后），在一次聊天里调 DAZ 和 Blender 的 `get_app_info`。
- 进展（2026-12-11，`17c0416`）：
  - 安装程序加客户端 `claude-desktop`（“Claude 桌面版”）：按上面的顺序找配置，几份都有时改最近修改的，别的在自检里报 !；测试模式（`--home`）只在临时 home 的 `AppData` 下找。写 `command`、`args`（照官方文档不写 `type`），只替换 `daz`、`blender`，写前留当天的 `.bak`；卸载只删我们那两项（每份找到的配置都删）。桌面版只在启动时读配置：安装、卸载时它开着就提示“完全退出再打开”，自检在配置比桌面版启动晚改过时报 !。桌面版和 Claude Code 的进程都叫 `claude.exe`，按路径分（`WindowsApps\Claude_*` 或 `AnthropicClaude`；桌面版自带的 Claude Code 在 `Claude-Data\claude_*\claude-code` 下），`win.rs` 加 `processes_named()`（路径和启动时间）。测试用 `--test-desktop none|<秒>` 代替真进程。
  - 测试：Rust 新增 6 项（共 56）；负向对照：去掉 `Packages` 那一支、写时丢掉别的服务器、卸载时把别的也删了，各自让桌面版的测试变红。`test_installer` 加桌面版的安装、卸载、提醒、官网安装程序装的（没有配置文件）、自检的两种问题和两种提醒。`tools/check.py` 退出码 0（各 178 项）。
  - `accept_item6.py` 加桌面版那段（临时 home 里的 `Claude-Data` 配置，带旧 `daz`、别的服务器和设置）：全过，55 项（`work\install-runs\item6-20261211-042413.json`，带 DAZ；经桌面版的登记连上 Blender 5.2、5.3 和隔离的 DAZ；用户真实的各处登记前后没变，真实的桌面版配置比的是 `mcpServers`，因为桌面版开着时自己会改这个文件）。
  - 真实配置上的测量（用户 12-11 在对话里选“同意测量”，“量完没问题就装”）：先备份（`work\desktop-measure\claude_desktop_config.before.json`），04:28:08 在包外（`Win32_Process Create`）往 `mcpServers` 加无害的探针 `dbmcp-probe`（`where.exe`），照桌面版自己的排版写（`indent=2`、不转义中文、末尾不换行）。桌面版 04:34:18、04:34:30 两次重写这个文件，都只改了 `preferences`，探针两次都在：它是读了文件再改再写，不会盖掉安装程序加的登记。所以不改成“要求先关桌面版”，照现在的“开着就提示完全退出再打开”。随后只删掉探针，文件和测量前逐键相同、排版不变。记录 `work\desktop-measure\log.json`。之前（12-11 的 04:10、04:23）已见过桌面版开着时重写这个文件，所以要量。
  - 真实安装（同一答复）：04:35 在包外跑本次发布包（`17c0416` 构建，`dbmcp.exe` SHA-256 `81C89EA7…`）的 `dbmcp.exe install --yes --skip daz`，退出码 0；装前把 10 处（Claude Code、桌面版、Codex、Cursor、两份 dsh 配置，旧服务器文件夹和 `install.json`，两个 Blender 扩展）备份到 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211-043502`。服务器从 12-09 的 Python 版换成 `dbmcp.exe`（文件夹里旧的 Python 文件已删）；五个客户端都登记它；Blender 5.2、5.3 的扩展更新。DAZ 插件没动（仍是 `ACE111A4`，与包里相同）。自检退出码 0，“没有发现问题”，两条 !：`Packages` 里那份旧配置；桌面版在改动前打开。按真实桌面版配置里的命令起服务器：握手、`tools/list`（daz 24、blender 25 个工具）都正常，DAZ、Blender 没开时 `get_app_info` 回“没有找到正在监听的 …”。输出在 `work\desktop-measure\`。
  - 顺带发现：dsh 的 desktop 配置里，旧的 Python 版登记被 dsh 改写成多行的 `args: [ … ]`，`dsh_servers` 只读单行，认不出它是旧版，安装时多报一句“替换了原来的 daz, blender”（结果正确：别的条目都在，只是 `mcp-daz`、`mcp-blender` 挪到了末尾）。只影响从 Python 版升级（0.2.0 没公开发布过，只有本机）；新登记的 `command` 就是 `dbmcp.exe`，`is_ours` 认它时不看 `args`。不修。
  - 剩下：用户完全退出桌面版再打开，打开自己的 DAZ Studio 和 Blender，在桌面版的一次聊天里调两边的 `get_app_info`。

### 29. 按调研结果简便化（用户选了 a–d 四条都做，写在 Rust 的服务器和安装程序里）

- 候选（来源见调研第二十二节）：
  - a. 重启和版本提醒：服务器记下每个对话上次用的 DAZ、Blender 进程；两次调用之间它重启过（进程号或启动时间变了）时，回复里说明，并提醒没保存的改动可能已丢。两端插件版本和服务器不同时，每个进程提醒一次（现在只有自检报）。
  - b. 自检报出插件被拦：读 Windows 代码完整性日志里点名 `dsp_DazBlenderMCP.dll` 的 3077 事件，报 ✗ 和修法（关智能应用控制，或等签名版）。本机没开这个功能，造不出真事件，只能用样例测；写明没实测。（2026-12-11 用户确认改：原文还要读 3089，但 3089 只记签名信息、不写文件名，插件本来就没签名，读它给不出新信息。）
  - c. 原始 Python 重置文件后的保护：先实测 `read_homefile`、`read_factory_settings`、打开别的文件对监听和上下文的影响（同类项目 #437、#463、Lab #33 出过事），再定是事先拒绝、事后在结果里说明，还是让监听自己恢复。
  - d. 中止正在跑的渲染：先查 DAZ（`DzRenderMgr`）和 Blender 能不能从外部安全地中止渲染，可行再加 `wait_for_job` 的取消；不可行就在规格里写明。（2026-12-11 用户确认扩大：客户端在调用转成任务之前取消（如按 Esc）也中止 DAZ 的渲染，否则 DAZ 会一直渲染到 `max_seconds`、期间一直忙。）
  - 没选的（起草时就不建议）：每个工具加 `instance` 参数（49 个工具的参数说明各长约 100 字符，Codex 的共用进程已有租约）；Skills 扩展（只有 Claude Code 支持，在 `initialize` 开始的连接上能不能用没核实）；Blender 改共用数据的提醒（`set_properties`、`set_keyframes` 已经报 `shared`）。
- 验收：选中的每条有单元测试和负向对照；规格（S、B、D 规则）和更新日志同步；工具说明的总长仍在预算内；涉及 DAZ 或 Blender 行为的（a、c、d）各有一次隔离实测。
- 进度（2026-12-11）：
  - a 代码完成（`c108b20`）：规格 S21。服务器按租约记下上次用的实例（进程号和启动时间）；上次那个已不在监听、换了一个在答，或同一进程重新开始监听时，在结果最后加一段文字提醒；插件版本和服务器不同时每个实例提醒一次。S18 的对端和服务器自己的工具不加。测试 `test_restart_and_version_notes`，负向对照 3 处（不提醒、换实例也算重启、版本每次都提醒）都变红。parity 的金样只把服务器版本号换成 `<version>`（8 行），重录过。隔离实测和 c 一起在 Blender 里做，还没做。
  - b 完成：自检读代码完整性日志最新的 200 条 3077 事件，文件名（`\Device\HarddiskVolumeN\…`）的盘符以后和装着的插件相同、时间不早于插件放进去（修改和创建时间取晚的）的，报 ✗；策略名以 `VerifiedAndReputable` 开头的是智能应用控制，它现在关着就不报；修法分智能应用控制、别的策略、没写策略名三种。测试用 `--test-ci-events`（只在 `--home` 下能用）喂样例事件：`TestStatus` 的问题表 3 条和 `test_a_blocked_plugin_is_told_only_while_it_applies`；Rust 单元测试解析事件 XML、UTC 时间和日期换算，并读本机 System 日志的 6013 验证读日志这段能走通。负向对照 4 处（不查、不看时间、不比文件名、不管智能应用控制已关）都变红。本机没开智能应用控制，没有真事件，没实测。规格不管安装器，同步的是更新日志和《安装与使用》。
  - b 和规划原文的出入：原文写读 3077、3089 两种事件，实际只读 3077（3089 只记签名信息，不写文件名，要靠 `Correlation ActivityID` 和 3077 对上）。用户 12-11 确认按实际改原文。
  - c 实测（`work\measure-29c\`，Blender 5.2.5、5.3.1，各三个隔离实例，带窗口）：`run_blender_python` 执行 `read_homefile()` 或 `open_mainfile()` 约 0.2 s 返回 `done`；持久的计时器让监听照常，原始 Python 开关也还开着，但场景整个换掉，没保存的改动不提示就丢了，也撤销不了，结果里什么都没说。`read_factory_settings()` 同样换掉场景，还把偏好设置重置为出厂值，DazBlenderMCP 扩展随之被关掉、停止监听（回复照样写回，`printed` 里只有 “stopped listening”），之后的调用报“没有找到正在监听的 Blender”。用户 12-11 选“事后说明”：执行期间留意 Blender 载入文件，结果里写明现在开的是哪个文件、之前没保存的改动是否丢了、不能撤销；扩展被关掉时说明偏好被重置、要在 Blender 里重新启用。不拦代码，也不自动恢复监听。
  - c 完成：`run_blender_python` 执行期间挂一个持久的 `load_pre` 处理器，记下每次载入前文件有没有没保存的改动；载入过文件时结果加 `notes`（失败时附在错误信息后），说法在 `pyrun.load_notes`。规格 B5、更新日志同步；工具说明没改。测试 `test_pyrun` 一条、`test_blender_ext.RawPythonTest` 两条，负向对照 4 处（不挂处理器、处理器不摘、失败时不说明、不管监听是否停了）都变红。隔离实测 `tests/blender/accept_item29.py`（登记在 acceptance.md）：5.2.5、5.3.1 共 37 项全过，记录 `work\blender-runs\item29-20261211-054538\`。
  - a 的隔离实测在 c 的测量里一起做了，`accept_item29.py` 里也逐项断言了，两版 Blender 都对：换了进程的 Blender 第一次调用带“已不在监听”的提醒；同一进程重新启用扩展后第一次调用带“重新开始了监听”的提醒，第二次不再重复。
  - d 调查：Blender 的渲染在主线程阻塞运行，没有能从 Python 中止它的接口（Blender 开发者 2013 年在 bf-python 邮件列表上说过没有办法，之后也没加），只能写进规格。DAZ 可以：`DzRenderer::killRender()` 和渲染窗口的“取消”走同一条路，`doRender()` 随后返回 false，工具本来就会收尾；工具脚本在 `doRender()` 期间的嵌套事件循环里能用 `DzTimer` 查停止标记，不必改插件的 C++。用户 12-11 选照方案做：信箱加 `<id>.stop` 标记，DAZ 的 `wait_for_job` 加 `cancel`，客户端在转成任务之前取消也放标记。

### 30. 服务器和安装程序改写成 Rust（单独一次改动）

- 来由：全局约定“编程语言”（2026-12-09）要求能用 Rust 就用 Rust，每轮开工列出重构候选；用户 12-10 选“排进规划，单独做”。这和 AGENTS.md 的人类裁决（2026-12-05）“MCP 服务器只用 Python 标准库”冲突：用户 12-10 确认了本规划，新裁决记进 AGENTS.md，规则和命令随 30.3 改。
- 范围：
  - 改写：服务器（`server.py`、`catalog.py`、`content.py`、入口，和服务器用到的 `mailbox.py`、`records.py` 那一半，约 2,100 行 Python）和安装程序（`installer.py`、两个入口，约 1,100 行），合成一个程序 `dbmcp.exe`：`dbmcp serve --app daz|blender`、`dbmcp install|uninstall|status`。
  - 不改：Blender 扩展（Blender 只认 Python），它用的 `records.py`、`mailbox.py`、`pyrun.py` 留一份 Python；DAZ 工具脚本（DAZ Script）；DAZ 插件（C++，DS6 SDK 和 Qt）。信箱规则于是有 Python、C++、Rust 三份实现，靠规格和测试保持一致。
  - 发布包和 `install.cmd`、`status.cmd`、`uninstall.cmd` 直接调 `dbmcp.exe`，不再找 Python；各客户端的登记改成 exe 的绝对路径。用户不必装 Python；只用 DAZ、没装 Blender 也没装 Python 的用户也能装。
- 做法：
  - Rust 1.100.1，edition 2024；外部 crate 只用 `serde_json`、读 `.duf` 的 `flate2`、读注册表和提权的 `windows-sys`（用户 12-10 选），都用当前最新稳定版。不用 MCP SDK：两代协议照现在的规格手写。
  - 分三步，每步单独提交：30.1 服务器，现有经 stdio 的黑盒测试（`test_stdio`、`test_server`、`test_send`、`test_tool_definitions` 等）改成对着 exe 跑；直接导入 Python 内部函数的测试改成黑盒测试或 Rust 单元测试，每条规则仍有点名它的测试（`test_spec_sync` 也扫 Rust 测试）。30.2 安装程序，`test_installer` 改成经命令行驱动。30.3 打包、文档、删掉被替换的 Python 代码。
  - `tools/check.py` 加 `cargo test -j 4` 和构建；`cargo build -j 4`。
- 验收：
  - `tools/list`、`server/discover` 和每个工具的回复和 Python 版逐字相同（对照脚本两边各跑一遍现有测试用例）；现有测试全过，不删测试、不改断言（改的只是启动方式）。
  - 实测：`accept_item6.py`（安装、`status.cmd`），第 12 项（两边送一次）在 5.2.5、5.3.1 上，`claude_code_check.ps1` 两个服务器各一次，Codex 共用进程的租约测试。
  - 已知问题加一条：`dbmcp.exe` 没签名，和 DAZ 插件一样可能被智能应用控制拦，也可能被杀毒软件误报。
- 代价：重写约 3,200 行 Python（估计 Rust 4,500–6,000 行）和相关测试的启动方式，信箱规则多一份实现；移植期间（估计几天）不加新功能。
- 进展（2026-12-11，30.1 服务器完成）：
  - `rust/`：`dbmcp.exe serve --app daz|blender [--mailbox]`（`serve` 可省），模块 `pyjson`（照 Python 的 `json.dumps`、`repr`、`%g` 写数字和字符串）、`records`、`mailbox`（服务器那一半）、`catalog`、`content`、`server`、`main`，约 3,500 行（含单元测试）；crate 只用 `serde_json`（`preserve_order`）和 `flate2`，`windows-sys` 随 30.2 加。工具定义由 `tools/export_catalog.py` 从 `catalog.py` 写成 `protocol/tools-<app>.json`，exe 编进去；`test_tool_definitions` 查两者一致。
  - 测试：设 `DBMCP_EXE` 时 `test_server`、`test_send`、`test_stdio`、`test_parity` 对 exe 跑（`tests/exe_server.py` 代理；Python 服务器上直接改的属性经隐藏的 `--test-hooks` / `dbmcp/test` 设）；不设时照旧测 Python 版，`tools/check.py` 两种都跑，另跑 `cargo build`、`cargo test`。Rust 单元测试 17 项，其中 `records_match_the_spec` 直接读 `SPEC.md` 的记录表比对；`test_spec_sync` 也扫 Rust 的测试模块。
  - 逐字对照：没有逐个用例两边对比，改成两段固定会话（`tests/parity_session.py`：DAZ 78 步、Blender 9 步，覆盖错误输入、三代协议、`tools/list`、参数检查的各种报错、无实例和多实例、忙碌弹窗、预览令牌、长文截断、图片、发送两步、租约、内容搜索），Python 版录成 `tests/golden/session-<app>.txt`，exe 逐字节相同；三个 Python（3.15、Blender 5.2/5.3 的 3.13）下 Python 版也和录的相同。负向对照：exe 里改一条报错的一个字，对照报出那一行。时间相关的回复（进度通知、转后台任务、无人认领、取消）不在会话里，由 `test_server` 在两种模式下查行为。
  - 和 Python 版的有意差异：没找到程序时提示的自检命令写 exe 自己（`"<dbmcp.exe>" status`）；`status` 子命令 30.2 才有，在那之前这句提示不可用（exe 还没装到任何地方）。
  - 测试的改动（只在 exe 模式分支，Python 模式的断言不变）：`test_server` 的内部错误改用 `fail_next` 钩子触发（原来 mock `catalog.public`），自检提示按上一条的写法匹配；`test_stdio` 的 fd 1 防护测试在 exe 模式跳过（Python 专有）；`test_send` 的“两次请求相同”不再比 `sender_pid`，改成逐个断言每个请求的 `sender_pid` 是发出它的服务器进程（比原来严）。
  - 留给 30.2 / 30.3：内容目录里的目录联接（junction）Python 会走进去，Rust 当链接跳过，要用 `windows-sys` 读重解析标签后改成一样；应用回复里的 `NaN`/`Infinity` 和超出 64 位的整数 Python 能解析、Rust 不能（只影响预览、发送两步、内容搜索这些服务器要重写回复的地方）。
- 进展（2026-12-11，30.2 安装程序完成）：
  - `dbmcp install|uninstall|status`、`dbmcp --version`：`installer.rs` 照 `installer.py` 移植（选项相同，另有只在 `--home` 下可用的隐藏测试选项 `--test-running`、`--test-blender-state`、`--test-sac`），`win.rs` 包 `windows-sys` 的注册表、UAC 提权、进程列表、控制台判断、8.3 短路径、本地时间和重解析标签。
  - TOML：Codex 的 `config.toml` 改完要能解析且只差我们那两项，Python 版靠 `tomllib`。三个 crate 里没有 TOML 解析器，加 crate 算偏离，于是照 Python 3.15 `tomllib`（TOML 1.1）手写了 `toml.rs`；`tests/test_toml_cases.py` 的约 90 段 TOML（Codex 配置、各种键、字符串、数字、日期、表数组和大量报错）由 `tomllib` 录成 `tests/toml_cases.json`，Rust 单元测试逐条比对值和报错位置。
  - 因为服务器变成了 exe，安装程序有四处和 Python 版不同：各客户端登记 `dbmcp.exe` 的绝对路径（Cursor 遇到带空格的路径用 8.3 短路径）；AI 客户端正开着、`dbmcp.exe` 删不掉时改名让开（`dbmcp-old-*.exe`，下次安装时删），卸载时移到临时文件夹（`dbmcp-removed-*.exe`），12-11 实测运行中的 exe 删不掉、能改名；自检运行装好的 exe 一次读版本，并和发布包里的逐字节比；认得 0.2.0 装的 Python 版（服务器文件夹和登记），自检报“旧版（Python）”，安装时替换掉。Python 相关的自检项（Python 版本、找不到 Python）去掉了。
  - 测试：Rust 单元测试共 45 项（安装部分移植了 `TestCodex`、`TestCursor`、`TestDsh`、防护、提权失败、找 Blender、注册表解析）；新的 `tests/test_installer_exe.py`（12 项，`tools/check.py` 的 exe 测试清单里）从命令行驱动 exe：完整安装和卸载、替换旧 Python 版、运行中的 exe、解析不了的文件、防护、自检的 17 种问题和 6 种提示。Claude Code 用 PATH 上的 `claude.cmd` 替身，验证 JSON 参数经 cmd.exe 原样到达。`test_installer.py` 测的是 Python 安装程序，留到 30.3 删 Python 代码时一起删。
  - 顺带修了 30.1：`serde_json` 默认读数字会差最后一位（`6.626e-34` 读成 `6.626000000000001e-34`），开 `float_roundtrip`；对照会话加了这个数和浮点数的边界值，重录 `session-daz.txt`（负向对照：关掉这个特性对照失败）。内容搜索改成和 `os.walk` 一样走进目录联接（单元测试，负向对照过）。
  - 留给 30.3：`NaN`/`Infinity` 和超出 64 位的整数（同上）；`accept_item6.py` 和真实安装还是 Python 版的流程，随打包一起改。
- 进展（2026-12-11，30.3 打包、文档、删掉 Python 版）：
  - 发布包：`dbmcp.exe` 放在包的根目录，`install.cmd`、`status.cmd`、`uninstall.cmd` 直接调它；包里没有它时说明原因（可能被杀毒软件或智能应用控制删掉）并退出 2。`packaging/install.py` 删掉。`tools/build_release.py` 先 `cargo build --release -j 4`，核对 `rust/Cargo.toml` 的版本，生成 `THIRD-PARTY-LICENSES.txt`（Rust 标准库和编进 exe 的 18 个 crate 的许可全文，从各 crate 的源码读，提供 MIT 的按 MIT 分发），并核对 `THIRD-PARTY-NOTICES.md` 的 crate 表和编进 exe 的一致（`test_release` 也查，负向对照是一组多一个、少一个的假数据）。
  - 删掉：`src/dbmcp/server.py`、`content.py`、`installer.py`、`src/dbmcp_server.py`、`src/dbmcp_install.py`、`tests/noisy_server.py`。`catalog.py` 留着：它是 exe 编进去的工具定义的来源（`tools/export_catalog.py`），删不删在第 30 项收尾时问。内容搜索的种类表从 `content.py` 挪进 `catalog.py`（`CONTENT_KINDS`），Rust 单元测试查它和 `content.rs` 的 `KINDS` 一致。
  - 测试：全部对着 exe 跑（`DBMCP_EXE`，默认 `build/rust/debug/dbmcp.exe`）；`tools/check.py` 先编 exe、跑 Rust 单元测试，再在三个 Python 下跑全部测试，不再有“Python 版”一轮。删掉或换掉的测试：Python 服务器的 fd 1 防护测试（防护随 Python 版一起没了，SPEC S1 改成 exe 只从一处写标准输出）；`test_content.py` 的 4 项移植成 Rust 单元测试，照旧点名规则 S15、S20；Python 安装程序的 `test_installer.py` 由 30.2 的 exe 测试（改名为 `test_installer.py`）和 Rust 单元测试取代。`parity_session.py --record` 改成从 exe 录，只在有意改动回复时用。
  - `accept_item6.py` 改成装 exe：“Python 太旧被拒”换成“发布包里没有 dbmcp.exe”，`--python` 去掉，登记查 `dbmcp.exe serve --app <app>`（按文件比，Cursor 拿到的是 8.3 短路径）；`check_item6_daz.py`、`claude_code_check.ps1`、`claude_item11.py`、`mcp_client.py` 改成启动 exe。
  - 文档：AGENTS.md 的命令和相关规则，SPEC（服务器启动命令、S1、内容种类表的位置），README，《安装与使用》（去掉 Python 要求、`--python` 和“用哪个 Python”，手动登记写 exe，已知问题加上 exe 没签名），更新日志（记在 0.3.0 下；Rust 版进哪个版本收尾时问），THIRD-PARTY-NOTICES。
  - 实测验收（2026-12-11，都对着 exe）：
    - `claude_code_check.ps1`：`-App daz`、`-App blender` 各一次，Claude Code 经临时配置调到假程序，exit 0。
    - 第 12 项（`accept_item12.py`，Ferry 用 `db27837` 的 `git archive` 快照，它的工作区有别的会话没提交的改动）：Blender 5.3.1、5.2.5 各一次，两边互送都过（各 33 项），exit 0。
    - 第 6 项（`accept_item6.py`，发布包按 `build_release.py` 的步骤生成到 `work/release-30.3/`，没覆盖 `release/` 里 12-07 的 0.2.0 包）：缺 exe 的包被拒、坏配置、测试模式防护、Blender 开着跳过；安装后四个客户端（dsh 两个配置档）都登记了 `dbmcp.exe serve --app <app>`，`claude mcp list` 连上，`status.cmd` 没发现问题；每个登记的命令都连到 Blender 5.2、5.3 和隔离的 DAZ；DAZ 开着时跳过插件；卸载后各文件回到原样；用户的真实配置前后不变。50 项全过，exit 0。
    - Codex 共用进程的租约（新加的 `tools/codex_lease_check.py`，12-08 那次没留脚本）：Codex 0.174.0 经 `server/discover` 拿到 `codex/connection-lease`，发 `codex/connection/open`，三次 `tools/call` 都带这个租约，选中 pid 小的假 DAZ，答案就是它，exit 0。
  - 已知差异，不修：应用回复里的 `NaN`、`Infinity` exe 读不了。只有 Blender 端会写出它们（DAZ 的 `JSON.stringify` 写成 null），也只影响服务器要读回复内容的地方：预览里有它时不发令牌，覆盖或删除就做不成，属于安全的失败；发送两步的第一步结果里有它时报“没有 manifest”。超出 64 位的整数读成浮点数，写回时会丢位数。Python 版能读，但它写出的 `NaN` 本来也不是合法的 JSON。

- 30.4（2026-12-11 加，用户选“删掉，改以 JSON 为源”，“已答复（2026-12-11）”U）：删 `src/dbmcp/catalog.py` 和 `tools/export_catalog.py`，工具定义和服务器说明以 `protocol/tools-<app>.json` 为源，直接改它（exe 编进去）。测试里用到的部分（取工具和说明、给测试造额外工具、参数检查、各个枚举常量）改由读这两个 JSON 的测试辅助模块提供，常量从 schema 的枚举里取；`test_tool_definitions` 的格式和预算检查改成查 JSON。
  - 验收：`tools/check.py` 全过；测试只换取定义的来源，不删、不放宽断言（只测 `catalog.py` 自身的测试随它删掉的，交付时列出）；对照会话逐字节不变。负向对照：改 JSON 里一个工具的说明，exe 的 `tools/list` 跟着变，对照会话报出那一行。
  - 进展（2026-12-11，完成）：
    - 删掉 `src/dbmcp/catalog.py`、`tools/export_catalog.py`。新的 `tests/tooldefs.py` 读两个 JSON，提供 `tools()`、`instructions()`、`public()`、`check_arguments()`（参数检查的参照，`rust/src/catalog.rs` 照它写）、造额外工具的 `tool()` 和测试用到的常量；常量从 schema 里取（如 `MAX_KEYS` 是 `set_keyframes` 的 `frames.maxItems`），`STUDIO_LIGHTS`、`EXPORT_FORMATS` 从工具说明里取，说明改了格式就报错。删之前核对过：两边的工具、说明、`tool()`、`public()`、参数检查的结果和 24 个共有常量都相同。23 个测试和脚本改成导入它，断言没改。
    - 删掉的测试：`test_rust_catalog_is_the_python_one`（JSON 和 `catalog.py` 一致；没有 `catalog.py` 了）。新加：`test_files_keep_their_layout`（JSON 照 `json.dumps(indent=2)` 排版，重复的键也会被查出）、`test_definitions_have_the_servers_form`（每个定义都是 `tool()` 能造出的样子：annotations、`additionalProperties`、要确认的工具的 `confirm` 和 `_meta`、`_export` 指向本服务器的 app 工具；`set_modifiers` 按 B20 不带 `_meta`）、`test_form_check_sees_a_broken_definition`（负向对照：11 种手改各自都被报出）。`CONTENT_KINDS` 不要了：`rust/src/content.rs` 的测试直接拿 JSON 的枚举和 `KINDS` 比。
    - 验收：`tools/check.py` 退出码 0（Rust 50 项；Python 3.15.3、Blender 5.2、5.3 的 Python 3.13.13 各 176 项）。不在 unittest 里的 16 个实测脚本逐个导入通过（没跑实测）。负向对照：把 `get_app_info` 说明里的 connection 改成 link 后重编，`test_parity` 报出 `session-daz` 里的这一行，恢复重编后通过；在 `tools-blender.json` 里加一个重复的 `app` 键，排版检查报错。
    - `AGENTS.md`：命令表里“改 `catalog.py` 后导出”一行换成“直接改 JSON”；2026-12-10 的人类裁决补上 30.4。
### 31. Blender 做的衣服送回 DAZ 时可选平滑、面组和内容类型（2026-12-11 起草，待用户确认）

- 来由：Ferry `6bf028e`（它的第 20 项，交换格式 0.12）起，Blender 做的衣服送回 DAZ 时默认加 DAZ 的网格平滑（Base Shape Matching、2 次迭代、和人物碰撞、碰撞 3 次），还能选保留 Blender 的面组、设内容类型（Follower/Wardrobe…）；清单里不写这几项时照旧载入。本项目的 `export_to_daz`、`send_to_daz` 不暴露这些选项，只能用 Ferry 的默认值。用户 12-11 选“排进规划，29 之后做”。
- 做法：`export_to_daz`（和 `send_to_daz` 的导出那一步）加可选参数：平滑（开关，以及 Ferry 允许的类型、迭代次数、碰撞、碰撞迭代）、面组（人物的或 Blender 的）、内容类型，传给 Ferry 写进清单；Ferry 不认得这些选项（交换格式 0.12 以前）时拒绝并提示装新版 Ferry。`load_from_blender` 的结果带上 DAZ 端读回的平滑设置。参数怎么分（一个对象还是几个平铺参数）和选项名，开工时读 Ferry 的 `format/SPEC.md` 和 `plan_clothing` 再定；参数说明要在工具定义的预算内。
- 验收：单元测试和负向对照（选项写进清单、旧 Ferry 被拒）；第 5b 项验收在 5.2.5、5.3.1 上加“关平滑”和“保留 Blender 面组”两组；规格（B14、D12）和更新日志同步。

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

## 已答复（2026-12-10，第 27–30 项）

用户在对话里选了本轮做“用最新 Ferry 全面联测”“支持 Claude 桌面版”“按调研结果做简便化”，Rust 重构“排进规划，单独做”（没选当晚发布 0.2.0）；看过草稿后选“确认，Rust 提前到 27 之后”，并回答了：

- N. 第 29 项做 a–d 四条（起草建议 a、b、c，d 先查可行性）。
- O. Rust 用 `serde_json`、`flate2`、`windows-sys`。没选的：只用标准库。
- P. 顺序 27 → 30 → 28 → 29。没选的：27 → 28 → 29 → 30（起草时的建议）。
- Q. 开工前把本机 Node 升到 26.15.0、Visual Studio 2026 升到 18.13.0。
- R. 规划瘦身（规划外）：完成的第 15、17–26 项和当时的“下一轮的候选”原样移到 `plan-history.md`，规划里留一张表；第 16 项推送日的步骤没做完，留在规划里。`plan.md` 121.8 KB → 45.0 KB，核对脚本确认旧规划的每个非空行都在新规划或历史里（负向对照：从历史里删一行，脚本报出那一行）。

## 已答复（2026-12-11，第 30 项收尾）

第 30 项做完后按规划问了三件事；看到 main 上 Rust 版和“0.3.0（未发布）”的改动分不开，又补问了版本号：

- S. Rust 版进哪个版本：12-20 直接发 Rust 版。没选的：0.2.0 照旧从 `release-0.2` 发 Python 版，Rust 进 0.3.0（问时的建议）。
- T. 首发版本号：0.3.0，发 main 的全部，0.2.0 不公开发布（问时的建议）。没选的：叫 0.2.0，把“0.3.0（未发布）”并进 0.2.0 的更新日志。见第 27–30 项的“发布”和第 16 项的改动。
- U. `catalog.py`：删掉，工具定义以 JSON 为源（第 30.4 项）。没选的：留着（问时的建议）。
- V. Ferry 的衣服平滑、面组、内容类型：排进规划，第 29 项之后做（第 31 项，草稿待确认）。没选的：暂不加。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

- `export_to_daz` 和 `send_to_daz` 带上 Blender 的相机（2026-12-10 第 27 项期间记下）：Ferry `6bfb697`（19.3，本地提交）新增 `exporter.plan_export(..., cameras=())`、`plan_cameras`、`export_cameras`，DAZ 端 `loadPackage()` 读 `manifest.cameras`（选项 `cameras`、`camera`，结果多 `cameras[]` 和 `scene`；视口相机和渲染尺寸不在撤销步里）。只新增接口，不跟进也不影响现有工具。

12-08 的那几封来信原样移到了 `plan-history.md`（都已由第 25 项处理）。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
- F. 依赖：Blender 5.3.1 今天出现在 builder.blender.org，但还没有公告和标签。按全局约定应该升到最新稳定版。等公告出来后升级（装在 Program Files，要你同意），之后的实测改用 5.3.1。
  - 2026-12-07 第二十节调研：发布分支已有 “5.3.1 release” 提交，builder 列为 Stable，仍没有标签和公告。第 17 项开工时再查。
  - 2026-12-08 第二十一节调研：标签、发布说明和下载都有了，见第 17 项进展。
