# 规划

> 状态（2026-12-17 第二次整理）：第 1–15、17–34、36、37、39、40、42、45、46 项完成；第 35 项（batch）2026-12-17 量过后不做：模型已经并行发调用，没有可省的。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 37 项 2026-12-17 完成：单元级黑盒测试和十六批实测驱动都改成了 Rust。第 47–54 项和第 41 项的扩大 2026-12-17 晚起草、同晚确认（“已答复（2026-12-17 晚）”）；第 47–51 项 2026-12-17 完成；还没做的顺序 52 → 41 → 43 → 44 → 53，第 54 项由用户定时间。第 55–58 项（两个仓库合成一个）2026-12-17 晚起草、同晚确认（“已答复（2026-12-17 晚，两个仓库合并）”）：接下来的顺序 55 → 56 → 52 → 57 → 41 → 58 → 53。第 55 项：脚本 12-18 演练过、Ferry 的会话审过，用户同意挪；下一步关掉两个会话，在 `DAZ\` 开新会话跑（“已答复（2026-12-18，挪文件夹）”）。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去；第 28、29、31、32 项和 12-10 以前的“已答复” 2026-12-16 移过去；第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复” 2026-12-17 移过去；第 35、36、40、42、45、46 项，第 37 项第一至十二批的进展，第 35–46 项各批的引言，12-16 的“已答复”和 12-17 上午整理的“下一轮的候选” 2026-12-17 晚移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

规划的内容来自用户在对话里的话和选择、DazBlenderBridge 规划里的相关决定，以及 `docs/调研-2026-12.md` 的调研（先读 `docs/调研-要点.md`）。没有用户原话支撑的选择写成文末的待答问题。

## 目标

1. 让 AI 助手经 MCP 操作 DAZ Studio 6（“AI to DAZ”）和 Blender 5.x（“AI to Blender”）。
2. 完全不依赖 DazScriptServer 和它所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥（包括 Blender Lab 官方的 MCP 服务器）。
3. 通道和 DazBlenderBridge 第 7 项的一键发送共用一种格式（它的规划写明，第 7 项的通道按能给本项目复用来设计）。

## 方案

- **MCP 服务器**：一个 Python 程序，只用标准库，经 stdio 和 MCP 客户端通信，同时实现 2025-11-25（`initialize` 握手）和 2026-07-28（每个请求带 `_meta`，`server/discover`）两代协议，因为现有客户端还在用旧版。同一个程序登记成两个服务器（DAZ 一个、Blender 一个，用启动参数区分），只用其中一个时不占另一个的上下文。
  - 2026-12-11 改（第 30 项，用户 12-10 确认，AGENTS.md 人类裁决）：服务器和安装程序合成一个 Rust 程序 `dbmcp.exe`，crate 只用 `serde_json`、`flate2`、`windows-sys`，仍不用 MCP SDK，两代协议照旧；用户不必装 Python。工具定义和服务器说明以 `protocol/tools-<app>.json` 为源（30.4）。Blender 扩展和它带的 Python 模块仍是 Python。
- **服务器到 DAZ/Blender 的通道**：沿用 DazBlenderBridge 第 7 项的“信箱”文件夹：请求、回执、presence 都是小 JSON 文件，独占创建标记文件认领（原写“原子改名认领”，第 1 项实测改名不排他后改掉），每个 DAZ/Blender 进程有自己的 presence。不开端口、不用令牌，Blender 扩展也不需要 `network` 权限；信任边界是用户自己的文件夹。在第 7 项的 `import_package` 之外加“调用工具”的消息，大结果（截图、渲染图）写成文件、回执里给路径。
- **DAZ 端**：本项目自己的 C++ 插件 `dsp_DazBlenderMCP.dll`（DS6 SDK）监视信箱，DAZ 一开就在监听；信箱核心从 DazBlenderBridge 的 `DbbMailbox` 拷贝过来（文件头注明来源）。工具的实现都是 DAZ Script，由插件在主线程运行；有弹窗、忙碌光标或正在渲染时先不认领。（2026-12-05 改，原为“先用常驻 DAZ Script 循环，以后再加插件”，见 `plan-history.md` 的“已答复（2026-12-05）”第 1 条。）
- **Blender 端**：一个 Blender 扩展，用 `bpy.app.timers` 轮询信箱（不开线程）；另给测试和无头使用提供 `blender -b --command` 的阻塞循环入口，因为后台模式下计时器不触发。
  - 2026-12-06 改（用户在对话里选择“加心跳线程”）：工具运行超过 5 秒时，另一个线程每 5 秒重写 presence 并标为忙，只写文件、不调 `bpy`，和 DAZ 插件的做法一致。原因：渲染占住主线程，presence 超过 20 秒不更新，服务器就当 Blender 已关掉；实测 Blender 渲染时放开 GIL（5.3 秒的 Cycles 渲染里线程最大间隔 0.26 秒）。代价：Blender 端多一个线程。没选的一条：不开线程，渲染限时压到 15 秒。
- **工具**：少而准，按档位分组，默认只开常用的一档，避免工具说明占满上下文。每个工具标只读、可撤销、破坏性三类之一；破坏性的需要确认；每次操作在 DAZ/Blender 里留一条撤销记录。原始脚本执行（DAZ Script / Python）默认关，由用户在 DAZ/Blender 端的设置里手动打开，整个会话有效；客户端自己对每次工具调用的批准照旧。不做任何联网下载；从场景读出的文本标成不可信数据并限长。
  - 档位推迟（2026-12-05，用户选择“暂不分档”）：4a 之后 DAZ 服务器 13 个工具（4b 之后 Blender 服务器 14 个），Claude Code、Codex 都按需载入工具说明，先全部提供；工具说明的总长由测试把关。以后要分档时用启动参数选，因为 Codex、Cursor 不理会运行中的工具列表变化（调研第十二节）。
  - 2026-12-07 定（第 14 项，用户选择“不分档”）：不分档，靠各客户端按需载入工具说明；每个说明的第一句能单独成立，总长由预算把关（第 22 项起 DAZ ≤ 23,000、Blender ≤ 24,000 字符）。
- **版本**：DAZ Studio 6.26 起；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。
- **客户端**：先支持 Claude Code、Codex、Cursor；dsh 的登记方式还没查，Claude 桌面版以后再说。
  - 2026-12-07（第 6 项）：dsh 也已支持，四个客户端由安装程序登记；Claude 桌面版仍未做。
  - 2026-12-11（第 28 项）：Claude 桌面版也由安装程序登记，共五个客户端。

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

真实环境（2026-12-16）：服务器 `dbmcp.exe`（`AF721B57…`）、Blender 5.2/5.3 扩展和 DAZ 插件 `CAE1FCAD…` 都是 main `cd7af55`（第 33、34 项）构建的开发版，版本号仍写 0.2.0；用户 12-16 在对话里同意（“装”）。装法：`build_daz_plugin.py`、`build_blender_ext.py --zip`、`cargo build --release` 的产物放进 `work\real-install\20261216-cd7af55\`（只有安装程序要的 exe、`blender\`、`daz\`，不是发布包），在包外运行它的 `dbmcp.exe install --yes --skip clients,daz`（五个客户端的登记路径不变，没重写），插件另由 UAC 复制；装前备份在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261216-224343`（服务器、`install.json`、两个扩展和 `userpref.blend`），旧插件 `ACE111A4` 在 `work\dll-backup\dsp_DazBlenderMCP-installed-20261216-2244.dll`。包外自检“没有发现问题”，Ferry 0.4.0 在 DAZ 和两个 Blender 里都在。开着的 AI 客户端还在用改了名的旧服务器（`dbmcp-old-*.exe`），重开后才用新的，旧文件下次安装时删。之前（12-11）：服务器和扩展是 `17c0416`，插件 `ACE111A4…`（`4e34d8d`，12-10 装）。

### 16. 首次公开发布（2026-12-16 暂停）

- 2026-12-16 暂停（用户在对话里说“在我要求发布之前，不考虑发布的事”，“已答复（2026-12-16，本轮选题）”）：版本号、打包、建仓库、推送日的步骤都不做，等用户要求发布时再定。原来的步骤（12-11 定的 0.3.0、推送日当天的顺序、和公开 Ferry 对齐的文档）和 12-11 Ferry 的来信 2026-12-17 原样移到了 `plan-history.md`。
- 仍然成立的：和 Ferry 的会话约好，本项目动 `C:\Program Files\DAZ 3D\DAZStudio6\plugins` 前先通知它、装完再报，它动真实环境时也一样（12-11）；DAZ 和 Blender 两边要装同一版 Ferry（交换格式 0.11、0.12 互相拒绝），文档的写法已答复 AA 定了、到发布时做；重跑验收用的 Ferry 快照是 `git archive e410500`（`work/bridge-e410500`）。

### 第 27、30 项（已完成）

来由、做法、进展和实测记录 2026-12-11 原样移到了 [`plan-history.md`](plan-history.md) 的“第 16、27、30 项”一节。第 27–30 项 2026-12-10 起草、同日确认（“已答复（2026-12-10）”，在历史里）。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 27 | 用 Ferry `a2dcc68`（格式 0.12）全面联测：5a–5d、12、19、24、25 在 Blender 5.2.5、5.3.1 上全过（`6dec938`）。5b、5d 的检查改成先用姿势资源的 `shown` 覆盖预设值（Ferry `70fa29e` 起预设写骨骼自己的值）。插件 `ACE111A4` 经同意装进真实 DAZ。 | — | `daz-runs/item5a-20261210-223331.json`、`blender-runs/item5a-20261210-223550`、`daz-runs/item5b-20261210-224159.json` |
| 30 | 服务器和安装程序改写成 Rust 的 `dbmcp.exe`：30.1 服务器（`d5e5d5a`），30.2 安装程序和照 `tomllib` 手写的 TOML 解析（`9ce4977`），30.3 发布包直接调 exe、删掉 Python 版（`add0a98`），30.4 工具定义以 `protocol/tools-<app>.json` 为源（`c48faf7`）。两段固定会话和 Python 版逐字节相同（`tests/golden/session-<app>.txt`）。 | S1 | `accept_item6.py` 50 项、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器、`tools/codex_lease_check.py`（见历史） |

### 第 28、29、31、32 项（2026-12-11 完成）

原文（做法、进展、实测记录）2026-12-16 原样移到了 [`plan-history.md`](plan-history.md) 的“第 28、29、31、32 项”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 28 | 安装程序登记 Claude 桌面版（`claude-desktop`：按三处位置找在用的配置，只替换 `daz`、`blender`，写前留 `.bak`，开着时提示完全退出再打开）；在真实配置上量过，桌面版运行时不会盖掉安装程序的改动；真实环境装了 `17c0416` 的发布包，在桌面版的聊天里调通两边的 `get_app_info`（`17c0416`）。 | — | `install-runs/item6-20261211-042413.json`、`desktop-measure/log.json` |
| 29 | 简便化 a–d：a 重启和版本提醒（`c108b20`）；b 自检读代码完整性日志的 3077 事件，报插件被拦（`575b32a`，只用样例测过）；c `run_blender_python` 载入了文件时在结果里说明（`edeb293`）；d 中止 DAZ 的 Iray 渲染：`<id>.stop` 标记、`wait_for_job` 的 `cancel`、转任务前的 `notifications/cancelled`（`7241b2c`）。Blender 的渲染没法从外部中止，写进规格。 | S21、B5、M17、S12、S17、D10、B11、M14 | `blender-runs/item29-20261211-054538`、`daz-runs/20261211-095000-Item29d` |
| 31 | `export_to_daz` 加 `smoothing`、`face_groups`、`content_type`（Ferry 0.4.0 的衣服选项，按 `plan_clothing` 的签名探测）；`load_from_blender` 的衣服行带读回的平滑和内容类型（`17d8ada`）。 | B14、D12 | `blender-runs/item5b-20261211-101406`、`daz-runs/item5b-20261211-101501.json` |
| 32 | Codex 升到 0.177.1，租约检查通过；`work/` 6.4 → 1.55 GB：两个作废分支打成 bundle 后删掉工作树和分支，删掉没被引用的运行目录和旧的 Ferry 快照（`87e1dd4`）。 | — | `codex-lease-20261211-092327`、`cleanup-20261211.txt` |

### 第 33、34、39 项（2026-12-16 完成）

原文（做法、进展、实测记录、和做法的出入）2026-12-17 原样移到了 [`plan-history.md`](plan-history.md) 的“第 33、34、39 项”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 33 | 跟进 Ferry 的身材滑块（它的 21.1、21.2c）：`export_to_blender` 的 `sliders` 认身材组（`/Actor/...`，`"all"` 不含，Ferry 没有 `shapeGroups` 时报要 0.4.0）；`load_from_blender` 加 `shape` 开关和 `shapes` 行；Blender 端写包后调 `shape_sent`。验收改成只拨滑块时姿势更新被拒、应用身材后接受（用户确认）（`9a36ff3`）。 | D11、D12、B14 | `daz-runs/item33-20261216-215135.json`、`item33-20261216-215254.json` |
| 34 | 相机回 DAZ（Ferry 19.3）：`export_to_daz` 加 `cameras`（只有相机时经 `plan_cameras`）；`load_from_blender` 加 `cameras`、`set_camera`，载入前记下不在撤销里的视口相机和渲染设置，失败时恢复、成功时在 `scene.before` 给出原值；DAZ 端按 Ferry ≥ 0.4.0 判断，不是按功能探测（交付时报告）（`cd7af55`）。 | B14、D12 | `daz-runs/item34-20261216-223037.json`、`item34-20261216-223158.json` |
| 39 | Blender 5.2.6（Ferry 的会话换的）、Codex 0.178.0、Claude Code 2.1.351；描述现状的 5.2.5 改成 5.2.6；经同意删掉 `Blender 5.2.3-old`（`54d36bb`）。 | — | `blender-runs/item4b-20261216-212340`、`item9a-20261216-212524`、`item13-20261216-212650`、`codex-lease-20261216-212832` |

### 第 35、36、40、42、45、46 项（2026-12-17 完成，第 35 项量过不做）

原文（做法、进展、实测记录、和规划的出入）2026-12-17 晚原样移到了 [`plan-history.md`](plan-history.md) 的“第 35、36、40、42、45、46 项，第 37 项第一至十二批……”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 35 | batch 先量：Claude Code 2.1.351（Opus 5.5）四个多步任务共 15 轮、18 次改场景，模型已把彼此独立的改动放在同一轮并行发出，batch 只能省 1 轮；用户选“停下，记量过不做”。Codex、Cursor、dsh 和更小的模型没量（`a208ffb`）。 | — | `work/measure-35/` |
| 36 | 构建和驱动脚本改成 `cargo xtask`（八个子命令，只用三个 crate，zip、SHA-256 等改自 Ferry，进程树用 Job Object），仓库根改成虚拟工作区，`tools/` 的八个脚本删掉（`8e1b3a6`）。 | — | `daz-runs/item2-20261217-080501.json`、`codex-lease-20261217-080131`、`tool-choice/20261217-080205-after-item36-rust.json` |
| 40 | 工具结果改用紧凑 JSON，删掉照 Python 写法的 `pyjson.rs`（Rust 少 292 行），报错改用 JSON 引号；实测记录里的结果短 6.6%，样本的输入 token 约少 6.0%；金样有意重录（`c2e446a`）。 | S13 | 一次性脚本的对照（见历史） |
| 42 | Blender 扩展的信箱改成 PyO3 的 `mailbox.pyd`：工作区加 `mailbox`（`dbmcp-mailbox`）、`pyd` 两个 crate，删掉 `mailbox.py`、`records.py`、`fakeapp.py` 和它们的测试；载不进时分三种说明，扩展更新后不重启时报要重启（`9350143`、`e7dda2b`）。 | — | `blender-runs/item3-20261217-090151`、`item4b-20261217-090304` |
| 45 | 收拾：接口清单发给 Ferry（它已收到，记进它的第 25.2、28、29 项）；`work/` 346 处移进回收站，2,084 → 119 MB；AGENTS.md 21,873 → 21,096 字节（`19ba16e`、`38f96ea`）。 | — | `work/cleanup-20261217.txt` |
| 46 | Blender 渲染可中止：Cycles 且 `max_seconds` 大于 50 秒时在子 Blender 里渲染，`.stop` 标记、`wait_for_job` 的 `cancel`、`notifications/cancelled` 经 SIGINT 停下，宽限 45 秒、留半成品；每张多花 1.9–4.1 秒（`2497bb8`；测试计时后来改成从假子进程的阶段算，`b1ddd1a`、`bd50406`）。 | B11、M17、S12、S17 | `blender-runs/item46-20261217-063440`、`item46-20261217-111246` |

### 第 37、41、43、44 项（已确认，第 37 项进行中）

- 来由：第 39–44 项 2026-12-16 起草并确认，第 45、46 项和调研得出的做法 2026-12-17 补进来并确认（“已答复（2026-12-17）”）；各批引言的原文在 `plan-history.md`。顺序 45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44，剩下 37 → 41 → 43 → 44。
- 每项单独一次改动；替换类的（43、44）在同一次改动里删掉旧实现、它的测试和用法（全局约定“编程语言”）。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：第 46 项后是 `tools/list` DAZ ≤ 20,550、Blender ≤ 24,015 字符，模型读到的 ≤ 17,100、≤ 20,430（`rust/tests/tool_definitions.rs`）。

### 37. 黑盒测试改成 Rust 集成测试（单独一次改动，可分批）

- 范围：对着 exe 的单元级黑盒测试约 3,000 行：`test_server`、`test_send`、`test_stdio`、`test_parity` 和 `parity_session.py`（金样不变）、`test_installer`、`test_tool_definitions`（含写 `tool_schemas.json` 的 `--update`）、`test_release`（随第 36 项进 xtask），以及只给它们用的辅助（`exe_server.py`、`long_call.py`、`tooldefs.py` 的相应部分）→ `rust/tests/*.rs`。分批时每批交付那部分的 Python 已删掉。
- 2026-12-11 扩大（用户选“第 37 项一并改”，待答问题 Y）：实测验收的驱动和检查脚本（`tests/blender/accept_*.py`、`claude_item11.py`，`tests/daz/accept_*.py`、`check_*.py`，`tests/install/*.py`，和它们用的 `mcp_client.py`、`anim_preset.py`、`tooldefs.py` 等，约 1 万行）也改成 Rust（`xtask` 的子命令或 `rust/tests` 里默认跳过的实测）。宿主语言的留着：在 Blender 里运行的场景脚本（`tests/blender/*_scene.py`，要 `bpy`）、DAZ 脚本（`tests/daz/*.dsa`）。验收另加：每项实测用新的 Rust 驱动重跑一遍（第 2–5d、9、11–13、19、22、24、25、29 项和第 6 项，Blender 5.2.6、5.3.1；2026-12-16 随第 39 项从 5.2.5 改），结果和最近一次 Python 驱动的记录逐项对上；这一批按实测项分批交付，每批删掉对应的 Python。代价：工作量约是只改单元级黑盒测试的三倍，重跑实测要好几个小时的 DAZ 和 Blender。
- 留 Python 的：Blender 扩展和它带的模块的测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`：要在 Blender 自带的 Python 上跑）；DAZ 工具脚本的 Node 测试（`test_daz_tools`）；`test_spec_sync`、`test_license_headers`（查文档和文件头，不是黑盒测试）；`test_toml_cases.py`（用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python）；假 DAZ/Blender `fakeapp.py`（它代表 Python 的 Blender 端，用的就是扩展里的 `mailbox.py`，Rust 测试起它，所以跑测试仍要 Python）。
  - 2026-12-17 改（2026-12-17 确认；用户在对话里选“并进第 37、42 项”）：`test_spec_sync.py`（100 行）、`test_license_headers.py`（94 行）只查文档和文件头、不调宿主 API，按全局约定“编程语言”也改成 Rust 测试，随本项删掉 Python 版（`test_spec_sync` 照旧扫剩下的 Python 测试和新的 Rust 测试）；`fakeapp.py` 改到第 42 项。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：规划没写到的一笔：现在的 Python 黑盒测试在测试进程里直接起 Python 的 `mailbox.Listener`（`test_server` 13 次自定义 `tools=`、直接调 `mailbox.*` 27 次，`test_send` 11、9 次，`parity_session` 起 3 个），Rust 这边只有服务器那一半的信箱代码。第 42 项先做的话，Rust 测试直接在进程里用它做出的监听端；照原顺序的话，要先把 `fakeapp.py` 扩成能按脚本给处理函数、伪造进程号、同时起多个实例的子进程（到第 42 项再删）。顺序见待答问题 AE。金样重写开关改用环境变量（libtest 不认 `-- --update`）；实测驱动的 Rust 客户端多线程并发调用，用 `Mutex` 加 `Condvar`，Blender 和检查脚本的进程用 Drop 守卫和 Job Object。
- 做法：`CARGO_BIN_EXE_dbmcp` 起 exe，读线程按 id 等回复；每个测试一个临时目录；金样比较带重写开关；只用标准库和现有三个 crate（不加开发依赖）；测试名带规则编号，`test_spec_sync` 照旧扫 Rust 测试。
- 验收：移植前后测试和断言一一对应（对照表写进进展）；不删测试、不放宽断言；负向对照：照 Python 版当时的负向对照各改一处，Rust 测试变红；`cargo xtask check` 全过。

- 进展（2026-12-17；各批的做法、对照表、负向对照和与原版的出入原样移到了 `plan-history.md`）：
  - 单元级黑盒测试五批全部改完，`tests/` 里对着 exe 的 Python 测试已经没有了：查文档和文件头（`20e6fc7`）、stdio 和对照会话（`19875c4`）、工具定义（`58277ab`）、服务器和两步发送（`ff65153`）、安装程序（`7f92cf1`）。
  - 实测驱动十六批，命令是 `cargo xtask accept <side> <item>`（运行中的 DAZ 检查是 `accept daz-check <项>`），检查名和顺序照原样，每批都和 Python 版的记录逐条比过：Blender 第 3、4b、46、9a、11、13、29、22、5a–5d 项（`0cc5fcb`–`aa78020`），DAZ 第 2、4a、11、13、22、5a–5d、9b、29d 项（`0c884ee`–`56f2b79`），DAZ 第 12、25、33、34 项（第十三批，`4a70e13`）、第 24 项（第十四批，`980f375`）、第 19 项（第十五批，`c42a065`）、第 6 项安装验收（第十六批），四批见下。
  - 第十三批（2026-12-17，DAZ 第 12、25、33、34 项）：
    - 做了什么：`tests/daz/accept_item12.py`、`accept_item25.py`、`accept_item33.py`、`accept_item34.py` 和 `check_item25.py`、`check_item33.py`、`check_item34.py` 改写成 `xtask/src/accept/daz12.rs`、`daz25.rs`、`daz33.rs`、`daz34.rs`（`cargo xtask accept daz 12|25|33|34 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`，运行中的检查是 `accept daz-check <项>`），检查的名字和顺序照原样。四项共用的驱动、在检查里起 Blender 的 `Side`（一次性 profile 和临时文件夹，收尾查用户的 profile、`quit.blend` 和别的 Blender）、等 `wait_for_job` 的长调用 `long_on` 在 `daz12.rs`；第 25 项的 `Fig` 和姿势比较给第 33、34 项复用。`live/blender.rs` 加了在指定目录建运行的 `Run::at`，`blender5b.rs` 的形态键常量改成模块内公开。删掉上面七个 Python 文件、只剩它们在用的 `check_item5b.py` 和 `tests/blender/accept_item5b.py`，以及没有导入者的 `tests/long_call.py`（共 1,257 行，数非空行，同上面的“剩下的”）；`check_item12.py` 删到第 19、24 项还用的部分（245 → 135 行），`accept_item24.py` 自己带上 `BLENDERS`。Rust 四个文件 1,365 行。文档：acceptance.md 四行，三个 Python 文件的说明，`item5a_scene.dsa` 一处注释。
    - 对照：同一个插件（`CAE1FCAD`），Bridge 用 Ferry `1559cab` 的 `git archive`（`work/bridge-1559cab`，它的 `_core.pyd` 在副本里编，输出目录也在副本里），每次起一个隔离 Daz 和一个一次性 profile 的 Blender。第 12 项 33 条（5.3，`work/daz-runs/item12-20261217-174055.json`），第 25 项 5.3、5.2 各 35 条（`item25-20261217-174240.json`、`item25-20261217-174414.json`），第 33 项各 39 条（`item33-20261217-174542.json`、`item33-20261217-174706.json`），第 34 项各 47 条（`item34-20261217-174844.json`、`item34-20261217-174949.json`），全过。和最近一次 Python 记录（第 12、25 项是 12-08 的 `item12-20261208-022435`、`item25-20261208-230235`，第 25 项 5.2 那份已不在 `work` 里，也和它比；第 33、34 项是 12-16 的四份）逐条同名、同序、同结果，记录的键和调用的工具序列相同；第 33 项读到的 17 个形态组和各滑块拨到 1 时网格的位移、第 34 项相机的偏差（都是 0）也相同。12-08 的 Python 记录少 `blender`、`repo_scripts` 两个顶层键，删前的 Python 驱动已经记它们。第 33 项挑的两个滑块今天在 5.3、5.2 上都是 Kat、Amala，12-16 的 Python 在 5.3 上是 Kat、Amala，在 5.2 上是 Amala、Kat：两边都按 Blender 里滑块列表的顺序取前两个，顺序随导出变，不是移植造成的。每次都由驱动删掉了实例目录和注册表键；跑之前告诉了 Ferry 会话。
    - 负向对照：每个模块改坏一条预期，各起一次 Daz（Blender 5.3）：第 12 项 DAZ 读到的形态值预期加 0.05、第 25 项整体平移的预期从约 30 cm 改成约 40 cm、第 33 项拒绝理由里找的文字多一个词、第 34 项撤销后渲染尺寸的预期换成横屏的，都只有那一条变红、退出码 1（`item12-20261217-175106.json`、`item25-20261217-175204.json`、`item33-20261217-175308.json`、`item34-20261217-175420.json`），已还原并重新编译（还原用的是改之前的备份，哈希一致；复制保留了旧的修改时间，cargo 一开始没重编，改了时间后重编）。
    - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
  - 第十四批（2026-12-17，DAZ 第 24 项）：
    - 做了什么：`tests/daz/accept_item24.py`、`check_item24.py` 改写成 `xtask/src/accept/daz24.rs`（`cargo xtask accept daz 24 [--before <commit>] [--bridge <repo>] [--blender 5.2|5.3]`，运行中的检查是 `accept daz-check 24`），46 条检查的名字和顺序照原样；比较的部分（叶子、S20 可省的键、B3 的截断、`json.dumps` 的写法）照原版，单元测试的用例拿 Python 原版函数跑过、结果相同。“改前”的服务器仍是 `c524579` 的 Python 服务器（`git archive` 出来的旧代码，作为对照基准，属于全局约定里“关键依赖只有别的语言有”）。`daz5a.rs` 加了带任意 daz-run 参数的 `drive_mode_with`（`--scripts-folder`），`load_shirt` 返回衣服的路径；`live/client.rs` 加了用别的命令起服务器的 `Client::command`。删掉这两个 Python 文件和只剩它在用的 `tests/daz/accept_item5a.py`（共 392 行，数非空行）；Rust 481 行。文档：acceptance.md 一行和开头一段，`daz_run.rs` 一处注释，三个 Python 文件的说明。
    - 和原版的出入：Blender 那半“改前”的加载方式。原版把 `c524579` 的 `tools.py`、`check.py` 作为今天扩展包里的子模块加载；第 42 项（今天）把扩展的 `dbmcp.mailbox` 换成了 Rust 的 `mailbox.pyd`，没有 `ToolError`，旧 `tools.py` 导入失败。今天用 Python 版跑，DAZ 那半全过、Blender 那半 11 次“改前”调用全失败（34 过 12 不过，`work/daz-runs/item24-20261217-180024.json`）。改成把 `c524579` 的整个扩展连同它那时的 `dbmcp` 包（纯标准库）作为一个独立的包加载（不跑它的 `__init__`，不注册），“改前”的回答完全由旧代码给出，不再和今天的模块混用（12-08 那次是旧 `tools.py`、`check.py` 配当时的其他模块）。先在 Python 版里这样改了再跑：46 条全过（`item24-20261217-180329.json`），检查名和顺序与 12-08 的记录（`item24-20261208-225305.json`）一致；总长度 124,754 → 45,774（短 63.3%；12-08 是 124,907 → 47,945，61.6%），DAZ 22,429 → 17,190，Blender 102,325 → 28,584。然后照这个做法移植。
    - 对照：同一个插件（`CAE1FCAD`），Bridge 用 `work/bridge-1559cab`，Blender 5.3。Rust 版和今天改过的 Python 版逐条同名同序；22 次调用改前改后的字符数和丢失项、Blender 的物体列表、三组总数、50 次调用的工具和服务器、记录的键都相同。前两次 Rust 运行（`item24-20261217-180905.json`、`item24-20261217-181345.json`）都只有最后一条 “Blenders this run did not start are still running, untouched” 不过：DazBlenderBridge 会话在连续跑它的 Blender 后台测试（`test_ifacialmocap_synth.py`、`test_rigify_hands_synth.py`），开始时在跑的那个中途自己退出了；用户在对话里选“请 Ferry 暂停后重跑”：Ferry 会话暂停后重跑，46 条全过（`item24-20261217-181731.json`），与 Python 记录的上述各项都相同。验收说明开头写了这一条：起检查时不要有别的 Blender 在跑。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
    - 负向对照：把目标临时改成 70%，只有“at least 70% shorter”一条变红，退出码 1（`item24-20261217-181922.json`），随后还原。
  - 第十五批（2026-12-17，DAZ 第 19 项）：
    - 做了什么：`tests/daz/accept_item19.py`、`check_item19.py` 改写成 `xtask/src/accept/daz19.rs`（`cargo xtask accept daz 19 [--bridge <repo>] [--versions 5.2,5.3]`，运行中的检查是 `accept daz-check 19`），80 条检查的名字和顺序照原样；两台 Blender 各自的 `DBB_MAILBOX`、在 `checkSeconds` 前结束本检查起的 Blender 的看门狗、按步骤和按 Blender 分别兜住失败（只有 start、load_figure、load_shirt、simulate 失败才停）都照原版。`daz.rs` 加了 `daz_within`（dForce 模拟要等得更久）和驱动共用的内容库检查 `Driven::content_check`（从 `daz22.rs` 原样挪过来，第 22 项改用它）；`daz12.rs` 读 Blender 的三个函数改成按客户端调用（`py_on`、`state_on`、`after_undo_on`）；`daz24.rs` 的 `py_repr` 公开，用来拼 Python 代码。删掉这两个文件和只剩它们在用的 `tests/daz/check_item12.py`、`check_item5a.py`、`accept_item2.py`，Blender 侧的 `tests/blender/accept_item3.py`、`accept_item4b.py`、`accept_item5a.py`（8 个文件 1,634 行，数非空行），`tests/daz` 下不再有 Python；Rust 951 行。文档：acceptance.md 一行，SPEC.md 一处引用，`item4b_scene.py`、`item5a_scene.py`、`item19_scene.dsa`、`mcp_client.py` 的说明。
    - 和原版的出入：两台 Blender 的窗口错开摆（原版传了位置参数但没用上，两个窗口叠在一起）；Blender 服务器的客户端名是 `live-check-<版本>`（原来 `check_item19-<版本>`）；其余与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
    - 对照：插件 `CAE1FCAD`（装的和 build 的相同），Bridge 用 `work/bridge-1559cab`，Blender 5.2.6 和 5.3.1 同时开。这一项 12-08 以后没跑过（那两次各开一台 Blender，52 条），先用 Python 版跑了一次：80 条全过（`work/daz-runs/item19-20261217-182535.json`）。Rust 版 80 条全过（`item19-20261217-183645.json`）：检查名和顺序、记录的键、8 次发送的键、两台 Blender 的标签、`not_attachable`、两帧的误差（都是 1.1e-5 cm）和缓存大小（3,757,712 字节）都相同，15 次调用去掉运行目录和 pid 后相同。两次都记了一条说明：DazBlenderBridge 会话的 Blender 测试在这期间来去（这一项只记说明，不用它暂停）。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。第 22 项没有重跑：它的内容库检查是原样挪进共用函数的，第 19 项的运行跑过这个函数。
    - 负向对照：把认 `next` 的文字临时改成 “already imported!”，只有那一条变红，退出码 1（`item19-20261217-183845.json`），随后还原。
  - 第十六批（2026-12-17，第 6 项安装验收）：
    - 做了什么：`tests/install/accept_item6.py`、`check_item6_daz.py` 改写成 `xtask/src/accept/install6.rs`（`cargo xtask accept install 6 [--package <release folder>] [--no-daz] [--keep]`，DAZ 开着时的检查是 `accept daz-check 6`），55 条检查的名字和顺序照原样。读 Codex 的 `config.toml` 用 dbmcp.exe 自己的 TOML 读取器（`rust/src/toml.rs`，照 `tomllib` 移植），用 `#[path]` 编进 xtask，不另写一份（它的单元测试因此在 xtask 里也跑一遍）；dsh 补丁里的参数列表照原版的正则读，单元测试的用例拿 Python 原版跑过、结果相同。删掉这两个文件和只剩它们在用的 `tests/mcp_client.py`（3 个文件 781 行，数非空行）；`tests/` 下的 Python 只剩 Blender 场景脚本、`test_*.py` 和它们的辅助。Rust 970 行（含单元测试）。文档：acceptance.md 一行（加了一句：有 Blender 或 DAZ 开着时它不跑，要先请别的会话暂停测试），`item6_daz.dsa` 的说明。
    - 和原版的出入：截下的输出照 Python 的 `text=True` 把 `\r\n` 换成 `\n`（第一次 Rust 运行 `item6-20261217-185654.json` 没换，55 条也全过，但 `install.cmd` 用 `echo` 写的那一行比 Python 版多一个 `\r`；改后重跑）；中途出错时照样写记录，记录里多一个 `error` 键（原版抛异常、不打印结论）；其余与前几批相同。
    - 对照：发布包用当前代码重新构建（`cargo xtask build-release`；DLL 是 `CAE1FCAD`，和已装的相同，DAZ 那段不用装）。这一项 12-11 以后没跑过，先用 Python 版跑：55 条全过（`work/install-runs/item6-20261217-184807.json`）。Rust 版 55 条全过（`item6-20261217-185843.json`）：检查名和顺序（pid、运行目录统一后）、记录的键、8 步的退出码、6 个客户端的登记、每一步安装程序的输出文字（运行目录和时间统一后）都相同。这一项要求全程没有 Blender 和 DAZ 在跑：每次跑之前请 Ferry 会话暂停测试，跑完告诉它。用户真实的登记、Blender profile、DAZ 插件目录和 `~/.dazblendermcp` 前后相同（检查之一）。
    - 负向对照：把“登记的 exe 是不是那个文件”改成按字面比路径（Cursor 拿到的是带空格路径的 8.3 短名），只有 `daz`、`blender` 两条登记检查变红，退出码 1（`item6-20261217-185945.json`），随后还原。
  - 收尾时查的：
    - 第 42 项记的 `mailbox.pyd` 服务器那端的函数（第十六批后按 `mailbox.<名字>` 查）：扩展只用 `Listener` 和 `default_root`（`listen.py`）；`send`、`wait`、`take_reply`、`listeners` 只剩 `test_pyd.py` 用来从 Python 一侧给 `Listener` 发请求，`inbox_path` 还有 `test_blender_ext.py`；`utc`、`parse_utc`、`presence_path`、`request_path`、`withdraw`、`is_claimed`、`read_result` 没有 Python 使用者。删不删由用户定，见“下一轮的候选” o。
    - 第四批待查的心跳中断（Blender 5.3.1 上一次 13.1 秒没更新 presence）由第 50 项查过，见第 50 项。

### 38. 公开后加 CI（2026-12-16 暂停）

- 2026-12-16 暂停：要公开的仓库，随第 16 项一起等用户要求发布时再定。

- 做法：`.github/workflows/ci.yml`，`windows-latest` 一个 job（公开仓库的标准 runner 不计费；`dbmcp.exe` 只能在 Windows 上编和测），`timeout-minutes: 20`，`permissions: contents: read`，`concurrency` 取消同分支的旧运行；触发：推到 main（`paths-ignore` 文档）、每月 1 日（`cron: '17 3 1 * *'`）、手动。步骤：checkout、`setup-python` 3.13（代替 Blender 自带的 Python）、Rust 缓存、`cargo xtask check --ci`（编 exe、跑 Rust 和 Python 测试；不起 Blender，不编 DAZ 插件：CI 上没有 DAZ SDK）。action 用开工时的最新版（12-11：`actions/checkout` v7.0.1、`actions/setup-python` v7.1.0、`Swatinem/rust-cache` v2.9.3）。
- 验收：本地照同样的步骤跑一遍，一个测试故意失败时 `check --ci` 退出码非 0（负向对照）；推送日推上去后第一次运行通过。

### 41. Rust 代码精简

- 范围：`rust/src`（12-16 共 7,755 行），重点 `installer.rs`（2,900 行）、`server.rs`（1,399 行）。第 30 项是照 Python 逐段移植的，按 Rust 的写法合并重复、拆过长的函数，照第 18、23 项的做法。
- 验收：行为不变：金样不变（第 40 项之后的）、全部测试照过，不改断言；报告删了多少行；审阅发现的缺陷另列，由用户定修不修。
- 2026-12-17 加（调研第二十五节只读扫的，2026-12-17 确认）：先合并这五处：读配置、解析登记的循环（`installer.rs` 的 `Client::install`、`uninstall`、`registered`）；骨架相同的安装和卸载三对（DAZ、Blender、Claude Code）；安装记录里读字符串数组三遍、“正在运行的 exe 挪到一边”两遍；跨文件重复的小函数（`py_str` 三份、`days_from_civil` 两份，`toml_header`/`toml_path` 和 `toml.rs` 的 `parse_key`）；`server.rs` 里选实例、查忙三处，失败转结果两处。已知的缺陷候选：`truthy` 有两份、含义不一致（`installer.rs` 把空数组、空对象和 0.0 当真，`server.rs` 当假），开工时查清各自的调用处再报给用户定。

- 2026-12-17 晚记：`rust/src` 现在 6,450 行（第 40 项删了 `pyjson.rs`，第 42 项把信箱、记录和 `text` 挪进 `mailbox/`），`installer.rs` 2,904 行、`server.rs` 1,392 行。
- 2026-12-17 晚起草、同晚确认（候选 l）：范围扩到 `mailbox/src`（5 个文件 2,388 行）和 `xtask/src`（51 个文件约 1.88 万行：实测驱动是逐段照 Python 移植的，各驱动的 `window_run`、收尾检查各写各的）。排在第 37、52 项之后，这样精简的是全部移植完的代码。
  - 做法：先用重复代码检测工具扫一次（一次性，不进仓库，见调研第二十六节：`npx jscpd@5.4.4`，格式 `rust`，约 10 MB 的下载，先问；要函数级的第二意见再 `cargo install cargo-dupes`，编译算重任务），按扫出的重复从大到小合并；`xtask` 的实测驱动只合并共用的骨架，不改检查名、顺序和判断（改了就要重跑那一项的实测，按项列出、照做）。
  - 验收另加：`xtask` 的单元测试照过；合并了共用骨架的实测驱动各在隔离环境里重跑一次，检查名、顺序、结果和合并前的记录逐条相同。

### 43. DAZ 插件的信箱核心改成 Rust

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

### 44. 安装、自检、卸载的双击入口改由 exe 处理

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

### 第 47–54 项（2026-12-17 晚起草，同晚确认）

- 来由：用户 2026-12-17 晚在对话里选了本轮做第 37 项剩下的、第 41、43、44 项，新候选 a、e、g、h、i、j、k、l 全选，`test_daz_tools.py` 改 Rust 选“单独排一项，放在 37 之后”（“已答复（2026-12-17 晚）”）。调研见 `docs/调研-2026-12.md` 第二十六节。l 写进了第 41 项。
- 顺序（待答问题 AG，用户选了这个）：47 → 48 → 49 → 50 → 51 → 37 → 52 → 41 → 43 → 44 → 53；54 要用户在自己的终端里试，测试材料先备好，什么时候试由用户定。
  - 47–49 在前：都小；47 让之后的客户端检查用上新版，48、49 改的是之后每批都要过的检查。
  - 50、51 在 37 之前：功能和缺陷先（12-16 用户选过“功能先”）；它们改的是 Blender 扩展（宿主代码，不换语言），实测驱动直接写成 Rust。51 要等 Ferry 把接口列成公共接口，先发文字给它，等回复期间做 47–50。
  - 52 紧跟 37（用户选的）；41 在 37、52 之后，精简全部移植完的代码；43 用精简过的信箱库；53 最后一次装齐（含第 43 项的新插件，少一次 UAC）。

### 47. 升级 Codex 0.179.0、Claude Code 2.1.352（候选 j）

- 做法：照第 39 项，在终端面板里（应用包外，避免写进桌面版虚拟化的 `%APPDATA%`）`npm i -g @openai/codex@0.179.0`、`claude update`；描述现状的版本号改掉，当时的实测记录照实保留。两版的改动（调研第二十六节）：Codex 0.179.0 没有影响 `~/.codex/config.toml` 里 stdio 服务器的改动，`codex/connection-lease` 没改，#68549（断开后一直 `Transport closed`）仍没修；Claude Code 2.1.352 还不在更新日志里。
- 验收：`codex --version`、`claude --version`；`cargo xtask codex-lease-check` 6 项、`cargo xtask claude-code-check` 两个服务器各一次（用 Claude 额度）。
- 完成（2026-12-17）：在终端面板里 `npm i -g @openai/codex@0.179.0`（“changed 2 packages”），`codex --version` 是 `codex-cli 0.179.0`；`claude update` 从 2.1.351 升到 2.1.352。本会话里看到的也是这两个版本。`cargo xtask codex-lease-check` 6 项全过、退出码 0（`work/codex-lease-20261217-154936`，方法依次是 `server/discover`、`tools/list`、`codex/connection/open`、三次 `tools/call`）；`cargo xtask claude-code-check --app daz`、`--app blender` 都是 PASS、退出码 0，信箱没有残留。仓库里提到 0.178.0、2.1.351 的都是当时的记录，没有描述现状的版本号要改，所以只改了规划。

### 48. 文件头检查加上 `.rs`（候选 g）

- 现状：`xtask/src/license_headers.rs` 查 `.py`、`.ps1`、`.cpp`、`.h`、`.dsa`、`.js`、`.cmd`、`.def` 和 `CMakeLists.txt`，不查 `.rs`。73 个 `.rs` 第一行都是 SPDX 行；改自 Ferry 的那些在注释里写 “Adapted from Ferry's xtask”、“adapted from DazBlenderBridge's”（小写），规则只认 “Adapted from DazBlenderBridge”，所以查 `.rs` 时它们不算改编，Ferry 的版权行（它们都带了）会被当成多出来的一行。
- 做法：规则认的改编写法加上 “Adapted from Ferry's …” 和小写开头的，检查扩到 `.rs`（前缀 `// `）；按扩了以后的检查改对不上的文件头，只动注释。
- 验收：`cargo xtask check` 通过；负向对照：一个 `.rs` 去掉 SPDX 行、一个改自 Ferry 的去掉 Ferry 版权行、一个没改编的加上 Ferry 版权行，各自变红。
- 做了（2026-12-17）：检查扩到 `.rs`（前缀 `// `）。认改编的方式改成：前 40 行去掉行首的注释符号（`//`、`//!`、`///`、`#`、`;`），连成一行、不分大小写，找 “adapted from DazBlenderBridge” 或 “adapted from Ferry's”，所以跨行（`blender.rs` 的 “Adapted from” 在行末、“Ferry's” 在下一行）和小写开头（`listener.rs`、`mailbox.rs`、`daz_run.rs`、`main.rs`）都认。检查自己的注释改了说法，免得把自己算成改编的。扩了以后 73 个 `.rs` 里 70 个已经对，`sha256.rs`、`win.rs`、`zip.rs` 只写了 “Ferry's …”，没写 “Adapted from”，Ferry 的版权行因此成了多出来的一行；三个文件的注释补上 “Adapted from”，只动注释。单元测试加了 `.rs` 的写法、跨行、小写、只提到 Ferry 不算改编，`kept` 加了 `rust/src/main.rs`、`xtask/src/license_headers.rs`。
  - 负向对照（真改文件再还原）：没补注释前 3 个文件变红（151 个源文件里 3 个）；`rust/src/toml.rs` 去掉 SPDX 行、`xtask/src/blender.rs`（跨行的写法）和 `mailbox/src/listener.rs`（小写的写法）去掉 Ferry 版权行、`rust/src/server.rs` 加上 Ferry 版权行，各自退出码 101 并报出那个文件；还原后 `git status` 里这四个文件没有改动。

### 49. 实测里“本次没启动的 Blender”改成说明（候选 i）

- 现状：Blender 实测驱动共用的收尾（`xtask/src/live/blender.rs` 的 `Run`）有一条检查“Blenders this run did not start are still running, untouched”：开始时在的别的 `blender.exe` 结束时都要还在。别的会话在运行期间关掉自己的 Blender，这条就失败（第 35、36、37 项都碰到过）；第 22 项的驱动已改成记进 notes，只在没有变化时记这条检查。驱动只结束自己 job 对象里的进程，别人的进程本来就碰不到。
- 做法：共用的收尾照第 22 项：别的 Blender 来去记进 notes（走了哪些、来了哪些、还在哪些），检查改成“本次启动的 Blender 都已退出”（它们的进程号都不在了）；第 29 项驱动里单独打印的那段一起改。检查名变了的，在对照记录里写明。
- 验收：单元测试（假的进程列表：别人的退出、新来一个时通过并记 notes；本次启动的还在时失败）；负向对照：把本次启动的进程算成别人的，检查变红；第 4b 项在 Blender 5.3 上重跑一次。
- 做了（2026-12-17）：`Run` 加了共用的 `end_blenders`：先结束本次启动的 Blender（只结束自己的 job 对象），最多等 10 秒，再检查 “the Blenders this run started, and those they started, have all exited”：按父进程号认本次启动的和它们启动的（第 46 项渲染用的子 Blender 也算），一个都不在才算过。别的会话的 Blender 走了、来了，只记一条 note（走了哪些、来了哪些、还在哪些），写进 check.json 的 `notes`。`guarded`（第 3、4b、5a–5d、9a、11、13、46 项和 11-claude 的驱动）和第 29 项的驱动都改用它；第 29 项原来只打印别人的进程号。检查名变了：原来的 “Blenders this run did not start are still running, untouched” 换成上面这条。第 22 项的驱动照旧（它本来就记 notes，只在没变化时记原来那条检查）。Python 的 `check_item12.py`、`check_item19.py` 里也有原来那条检查，第 37 项移植时照新的写法。
  - 单元测试：别人的走了、来了一个，本次的已退出：没有本次的残留，note 写明 went、came、still；没变化时没有 note；本次的一个还在、本次的已退出但它的渲染子进程和孙进程还在：都认成本次的，不算别人新来的。负向对照：把认本次进程的函数改成什么都不认，第二个测试变红（退出码 101），还原后通过。
  - 实测：`cargo xtask accept blender 4b --versions 5.3` 56 项全过、退出码 0（`work/blender-runs/item4b-20261217-155732`），新检查 “pids [22072, 43036]; still running []”，期间没有别的 Blender 来去，没有 note。`cargo xtask check` 通过。

### 50. 子进程渲染时心跳中断：查因再修（候选 h）

- 现状：第 37 项第四批，Blender 5.3.1 上第 11 项 90 秒的渲染走子进程（第 46 项），presence 一次 13.1 秒没更新（阈值 7.5 秒，超过 20 秒服务器就当 Blender 已关掉）；只跑 5.3 重跑最长 5.16 秒。心跳线程是信箱库里的纯 Rust 线程（`mailbox/src/listener.rs` 的 `Heartbeat`）：每秒醒一次，离上次写满 5 秒就写，写失败不记、等下一拍；不需要 GIL，只和宿主线程共用一把状态锁。调研（第二十六节）：`bpy.ops.*` 运行时放开 GIL（含 `save_as_mainfile`），`Popen.poll`、`time.sleep` 也放开；可能卡住的是持着 GIL 的 C 调用、磁盘或杀毒的争用、CPU 被子 Blender 的 32 个渲染线程占满。
- 做法：
  1. 先查：给心跳加只在测试时打开的诊断（每次写的时刻、耗时、失败原因，写进运行目录的日志，不改 presence 的格式），在 5.3.1、5.2.6 上把第 11 项的 90 秒子进程渲染各连跑 5 次，同时记子 Blender 的 CPU 占用；结果报给用户。
  2. 再按原因定修法，候选：写失败时短间隔重试、不等下一拍；子 Blender 以低于正常的优先级运行（`BELOW_NORMAL_PRIORITY_CLASS`，用户的界面也不卡）；心跳线程提高优先级。改了规则的（B2、B11），规格同步。
- 验收：修后同样条件连跑 5 次，presence 最长间隔都在阈值内；负向对照：撤掉修法，同样条件能复现。复现不出来时如实报告，只留诊断、不改行为，记为没查清。
- 代价：十几次 90 秒的 Blender 渲染；可能复现不出来。
- 第 1 步做了（2026-12-17）：
  - 诊断：信箱库的 `Listener` 读 `DBMCP_PRESENCE_LOG`（没设就不记），每写一次 presence 记一行 JSON（谁写的：心跳还是宿主线程、时刻、耗时、失败原因），每次工具运行的开始和结束、醒晚超过 1 秒或等锁超过 1 秒的心跳也各记一行；presence 的格式没变。实测驱动给每个 Blender 设成它目录里的 `presence-log.jsonl`。第 11 项的驱动在渲染期间每秒记整台机器的 CPU 占用、这个 Blender 和它启动的 blender.exe（渲染子进程）各占多少（`win.rs` 的 `cpu_seconds`、`system_cpu_seconds`），结束后从日志算出 Blender 自己写的最长间隔，都写进那条检查的说明和 record.json。单元测试：信箱库一条（宿主和心跳各自记、写失败记原因、没设就不记；负向对照：去掉记录那一行就变红），驱动一条（按时间窗算间隔，失败的写不算）。
  - 10 次渲染（`cargo xtask accept blender 11 --versions 5.2,5.3` 连跑 5 次，`work/blender-runs/item11-20261217-160954`、`161325`、`161653`、`162017`、`162407`，每次 27 项全过）：Blender 自己写的最长间隔 5.05–5.18 秒，没有一次写失败，没有醒晚或等锁的心跳；读的一方（驱动每 0.1 秒读一次）看到的最长间隔 5.15–7.31 秒，三次超过 6.6 秒（5.3.1 的 7.31、两边的 6.82 和 6.62）。渲染期间整台机器 CPU 平均 97–98%、最高 100%，渲染子进程平均占全部逻辑处理器的 79–86%，父 Blender 不到 1%。13.1 秒没有复现。
  - 结论：心跳在满负荷下照常写，读的一方的间隔比写的一方长 1.5–2.2 秒，是驱动的读线程在 CPU 满载时被耽误了；当初的 13.1 秒多半也在读的一方，但没有复现，不能算查清。服务器按 presence 自己的 `updated` 判断过期（M6，20 秒），不受读得晚的影响。
- 第 2 步（2026-12-17，用户在对话里选“检查改按 Blender 写的时间”；这是改了验收口径的偏离，同时获批）：心跳和渲染都不改；第 11 项那条检查改用服务器的口径：渲染期间每 0.1 秒读到的 presence，按它自己的 `updated` 算都不超过 7.5 秒老，presence 日志里 Blender 写的最长间隔也在 7.5 秒内；读的间隔和 CPU 只写进说明。单元测试 `fresh_means_every_read_young_and_every_write_close`；负向对照：去掉“每次读到的都不太老”或“写的间隔在限内”任一条，测试变红（exit 101），已还原。规格 B2 补了这次实测和 `DBMCP_PRESENCE_LOG`。
- 完成（2026-12-17）：修后同样条件连跑 5 次（`work/blender-runs/item11-20261217-163500`、`163820`、`164146`、`164513`、`164846`，每次 27 项全过）：读到的 presence 最老 5.30–5.63 秒，Blender 写的最长间隔 5.07–5.15 秒，没有写失败、没有醒晚的心跳；读的间隔最长一次 6.58 秒（那时读到的 presence 只有 5.3 秒老）。规划写的负向对照“撤掉修法能复现”做不到：13.1 秒在前后 20 次渲染里都没再出现，所以那次的原因没有查清，只能说 20 次里心跳都没断过；再出现时看那次运行目录里的 `presence-log.jsonl`。
### 51. 动画套用工具（候选 a）

- 现状：Ferry 第 27 项（12-17，`bdf9f3d`）在 Blender 扩展的 `motion` 模块里做了：`load_motion(context, path)`（用 Blender 自带的导入器读 `.bvh`、`.fbx`，返回动作骨架和警告）、`match_bones(motion, figure)`（按名字认骨骼，返回认出的、没认出的）、`mapping_of`、`apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None, …)`（逐帧算、每帧一个线性关键帧，替换范围内原有的键，有 Ferry 的 Rigify 控制骨架时转到控制器上，返回报告）、`figure_of(obj)`、`MotionError`。还不在它 AGENTS.md 的公共接口表里。真实环境装的 Ferry 0.4.0 没有这个模块。
- 调研（第二十六节）：rust-blender-mcp-pro 的 `retarget`（`preview|check|bake`，源和目标都要已在场景里，目标已有动画、有约束、缩放不均时拒绝，`check` 报最大角度误差）；MifBlender 的 `retarget_action`（能自己读 FBX，失败时撤回新动作和姿势，误差超过 1° 警告）；djeada 的 `humanoid_retarget`（默认不覆盖已有动作）。DAZ 端 `DzBvhImporter` 总弹模态框（daz-mcp-server 因此拒收 `.bvh`），所以只在 Blender 端做，送回 DAZ 用现有的 `send_to_daz`（动画，第 5d 项）。论坛 12 月以来没找到经 AI 套动作的需求；Ferry 自己的调研里套 Mixamo 是需求最多的一条。
- 做法：
  - Blender 端加工具 `apply_motion`：`file`（`.bvh`/`.fbx` 的绝对路径）、`figure`（Ferry 导入的人物：骨架、它的网格或 Rigify 控制骨架都行，按 `figure_of` 认）、`in_place`、`frame_start`/`frame_end`、`bones`（可选，手动补的对应 `{动作骨骼: 人物骨骼}`）、`preview`（只读入、认骨骼，报认出和没认出的，不打关键帧）。
  - 一次撤销步：`load_motion` → `match_bones`（加上 `bones`）→ `apply_motion`；做完删掉读入的动作骨架和它的动作，失败时撤回关键帧和读入的东西。结果报帧范围、键数、认出/没认出/由公式驱动的骨骼、警告、用时、是否转到了 Rigify，带 `bridge_version`（同 `import_daz_package`）。
  - 人物在这个范围里原有的关键帧会被替换：工具标“可撤销”，说明里写明；原来有键时结果里报替换了多少。
  - 找不到 Ferry、或它没有 `motion` 模块时报清楚要哪个 Ferry（按模块探测，不按版本号）。
  - 先给 Ferry 的会话发文字：本项目要用的名字和结果的键，请它列进公共接口，改名前先告知。
  - 规格加规则（B 系列）；工具定义预算按待答问题 X。
- 验收：扩展单元测试（假的 Ferry `motion`：参数检查、找不到人物、没有 `motion` 模块、`preview` 不打键、失败时撤回并删掉动作骨架）和负向对照；隔离实测（Blender 5.2.6、5.3.1；Ferry 快照用含第 27 项的提交，导入前先 `cargo xtask pymodule` 编它的模块）：用 Ferry 测试生成的 Mixamo 命名 BVH 套到第 5a 项送来的 G9 上，键数、帧范围、认出的骨骼和直接调 Ferry 的结果相同，一次撤销全撤回；再 `send_to_daz` 回隔离 DAZ（第 5d 项的口径）。Rust 驱动。
- 代价：真实环境要 Ferry 装上含第 27 项的版本才能用（Ferry 的发布也暂停着，装不装由用户和 Ferry 的会话定）；FBX 没实测（没有 Mixamo 文件，测试只用生成的数据）；工具定义多约 1,000 字符；Ferry 快照要编 Rust 模块（重任务）。
- 完成（2026-12-17）：Blender 扩展加 `apply_motion`（`bridge.py`，规格 B22），`anim.py` 抽出 `points_of`/`put_points` 两个函数，`Undo` 和这次的 `Keys` 共用。Ferry 的会话把要用的名字和结果的键列进了它的公共接口（它的 `d5c8de4`、`1559cab`，后者是测试数据 `mixamo_skeleton`、`random_motion`、`bvh_text`）。
  - 实现上的调整：`bones` 写成 `[动作骨骼, 人物骨骼]` 对的列表，不是规划写的 `{动作骨骼: 人物骨骼}`。原因是服务器的参数检查只认 `additionalProperties: false`，查不了任意键的对象；对的列表也更短。人物骨骼写 `""` 表示不用这根。
  - 预算：按待答问题 X，Blender 的 tools/list 从 24,011 到 25,246 字符（+1,235；模型读到的 20,427 → 21,527），预算调到 25,250 和 21,530。
  - 扩展单元测试 `test_apply_motion` 用假的 Ferry `motion` 和 Blender 跑，覆盖：参数检查、找不到人物、没有 `motion` 模块或缺名字、`bones` 覆盖和拒绝、`preview` 不打键、读入和打键失败时撤回、成功时删掉读入的东西、恢复选择、一步撤销。
  - 负向对照：测试里两处，即不撤回关键帧、预览也打键；真改 `bridge.py` 再还原四处，即预览不撤回读入的东西、`bones` 不去掉被占的人物骨骼、成功时不恢复选择、预览判断写错。每处都变红。
  - Blender 实测：`work/blender-runs/item51-20261217-171707`，5.2.6 和 5.3.1 共 55 项全过。Ferry 是 `1559cab`，它的 `blender/` 和 `src/` 没有未提交的改动；它的 `_core.pyd` 已编好、载得进，所以没在它的工作区里跑 `cargo xtask pymodule`。
    - 用 Ferry 的 synth 生成 52 个关节、24 帧的 Mixamo 命名 BVH，套到第 5a 项送来的 G9 上：认出 52 根骨骼，24 帧，3816 个键，和同一场景里直接调 Ferry 的结果相同。比较的是各动作关键帧的摘要、时间轴、姿势、旋转模式和数据块数。
    - 人物原有的髋部键，范围内的被替换，`replaced_keys` 报 3；第 200 帧的键留着；时间轴改成第 1–24 帧，并在 `scene_changes` 里报出。读入的骨架和动作删掉了，选择恢复，一次撤销全部撤回。
    - 拒绝的 13 种情况都不改场景、不加撤销步。
    - 让 Ferry 的 Rigify 那一步在关键帧写完之后失败：关键帧、时间轴、选择都撤回。负向对照是让 `Keys.restore` 什么都不做，这时关键帧留着被改的样子。
    - `export_to_daz` 带动画：1380 个通道，每帧都有值，和 Ferry 的 `plan_export` 相同，它的校验程序（`--strict`）通过。
  - DAZ 实测：按第 5d 项的口径分两步，Blender 端 `export_to_daz`，DAZ 端 `load_from_blender`。`work/daz-runs/item51-20261217-171931.json` 17 项全过：30 fps，第 1–24 帧，抽查的 5 帧上 DAZ 显示的值和预设相同，没有被挡住的通道；一次撤销把关键帧和时间轴都撤回。实例 `McItem51` 的文件夹和注册表键已删。
  - 第一轮实测（`item51-20261217-171533`、`item51-20261217-171818.json`）有 4 项和 2 项没过，都是驱动自己的判断写错了：服务器参数检查的拒绝码是“参数不对”；清单里的 `fps` 写成 30.0。改完重跑就过了。
  - 没测的：FBX，因为没有 Mixamo 下载的文件；Rigify 控制骨架上的转移。真实环境装的 Ferry 0.4.0 没有 `motion` 模块，在那里调用会报要装带它的 Ferry。
### 52. `test_daz_tools.py` 改成 Rust 测试（Rust 重构候选，排在第 37 项之后）

- 范围：`tests/test_daz_tools.py`（2,066 行）经 Node 跑 DAZ 工具脚本（`dbmcp_tools.dsa`，代替 DAZ 的是 `daz_stub.js`）、对照结果。改成 Rust 测试，起 `node` 跑同一个桩和脚本，删掉 Python 版；没有 `node` 时照旧跳过。参数检查的参照：Rust 版直接用服务器的 `catalog`（`#[path]` 引进来），`tooldefs.py` 留给 `test_blender_ext`。
- 验收：测试和断言一一对应（对照表写进进展），不删、不放宽；负向对照照 Python 版当时的各改一处变红；`cargo xtask check` 全过。

### 53. 真实环境更新到当前 main（候选 k；不是发布）

- 做法：照 12-16 的装法：`build-daz-plugin`、`build-blender-ext --zip`、`cargo build --release` 的产物放进 `work\real-install\<日期>-<提交>\`（只有安装程序要的 exe、`blender\`、`daz\`），装前备份，在包外运行 `dbmcp.exe install --yes --skip clients,daz`，插件另由 UAC 复制（复制前后告诉 Ferry 的会话）；包外自检。每次装都先在对话里问。
- 时机（待答问题 AH）：建议第 44 项之后装一次，含第 43 项的新插件。另一种：现在先装服务器和扩展（插件仍是 `CAE1FCAD`，不用动），第 43 项之后再装插件。
- 验收：包外自检“没有发现问题”；AI 客户端里两边 `get_app_info` 通；Ferry 在 DAZ 和两个 Blender 里都在。
- 代价：开着的 Blender 要重启才用上新扩展（`mailbox.pyd`）；开着的 AI 客户端重开才用上新服务器；智能应用控制开着时 `.pyd` 载不进（本机关着）。

### 54. 实测 Code Mode 能不能绕过预览（候选 e）

- 现状：删除、覆盖、`set_modifiers` 的应用先回预览和一次性令牌，模型再带令牌调用一次才执行（S16）。调研（第二十六节）：Code Mode 里每个内层调用照常按工具名过 `deny`/`ask` 规则和 PreToolUse 钩子，会询问的模式下每个内层调用都问；auto 模式下分类器审整段代码、看不到运行时算出的值，所以一段代码可以先取预览、再带令牌确认，中间没人看预览。设置文件里的 `ask`/`deny` 规则只认 MCP 工具名、不认参数（带括号的 `mcp__` 规则被跳过），分不出预览和确认。文档里有两条可能的出路，都没写在 Code Mode 里是否生效：工具定义带 `_meta["anthropic/requiresUserInteraction"]: true` 时 Claude Code 每次调用都弹确认（auto、bypass 也弹，`-p` 里直接拒绝）；Claude Code 在终端和桌面版的 Code 页支持 MCP elicitation（表单和 URL 两种，`-p` 里服务器的请求被取消），服务器可以直接问用户，不经模型。
- 做法：
  1. 备材料：临时配置（工作目录外的临时文件）只连本服务器和假 DAZ（`cargo xtask fakeapp`），提示词让模型删一个节点；用户在自己的终端里用 `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 claude --mcp-config <临时文件>` 分别在默认模式和 auto 模式下跑，对话记录存下。
  2. 同一份材料再各跑一次两种对照（只在临时的测试服务器上，不改正式的工具定义）：要令牌的工具带 `requiresUserInteraction`；确认改由服务器发 elicitation 表单问用户。看哪种在 Code Mode 里真的拦得住。
  3. 看预览和确认是不是在同一段代码里、用户有没有看到预览，结论写进本项；能绕过的话，按第 2 步的结果另起草修法给用户定（只有 Claude Code 认的写法，别的客户端照旧用令牌）。
- 验收：两种模式、三种写法的记录和结论；正式代码不改。

### 第 55–58 项：两个仓库合成一个（2026-12-17 晚起草，同晚确认）

- 来由：用户 2026-12-17 晚同时向本会话和 Ferry 的会话提出“要不两个项目合并吧，感觉重合程度不低啊”，两边各起草了一份（Ferry 的是它规划的第 37 项，`e33b3c6`）。用户在 Ferry 的会话里看了两份的对照表，答“按这张表定”（Ferry 的会话 12-17 晚转达）：本节是唯一的合并规划，Ferry 的第 37 项改成指向本节，Ferry 提的四处补进本节（下面标“Ferry 补”）。同晚用户在本会话里确认（“已答复（2026-12-17 晚，两个仓库合并）”）；挪文件夹前在对话里再问一次。
- 对照表定下的（用户在 Ferry 的会话里答，本会话确认草稿时一并确认了）：
  - 布局：并列的 `DazBlender\bridge`、`DazBlender\mcp`（待答问题 AJ）。理由：一个仓库套在另一个仓库的根目录里，会继承那个根目录的 `.cargo\config.toml` 和 AGENTS.md，12-17 晚 `xtask.exe` 被覆盖就是这样来的。
  - 会话：两个会话并行，各在自己的子目录里，提交限定路径；DAZ、Blender 的重实测两边合起来仍然一次只跑一组。
  - 规划：根目录一份，管合并和跨两边的项；两边各留自己的（待答问题 AL）。
  - 共用的代码排成具体的项（第 57、58 项），不留作“以后的候选”。
  - 历史：两边各加一个“挪进子目录”的提交，再 `--allow-unrelated-histories` 合并（两份草稿相同）。
- AI（顺序）、AK（改对方子目录里的文件）同晚在本会话里答了，见“已答复”。
- 为什么（12-17 晚查的，行数是 `git ls-files` 的非空行）：
  - 核心功能不重：本项目的服务器（`rust/` 10,541 行）、DAZ 工具脚本（2,986 行）、Blender 工具（4,466 行）；Ferry 的格式库（`crates/` 18,037 行）、DAZ 脚本（`daz/Scripts` 5,799 行，其中 `dbb_export.js` 3,542 行）、Blender 扩展（`blender/dbb_bridge` 9,220 行）。Ferry 的数是它的会话在 `752d0ba` 上数的。
  - 重的是基础设施，两边各一份：信箱核心（本项目 `mailbox/` 2,483 行 Rust 加插件里约 480 行 C++，Ferry `daz/plugin/mailbox` 1,017 行 Rust，规则靠手工同步）；两个 DAZ 插件（每个 DAZ 实例都加载两个，所以要 `DBMCP_LISTEN`、`DBB_MAILBOX` 这些互相避让的变量）；两个 Blender 扩展；两套安装程序（Ferry `packaging/` 3,368 行，本项目 `installer.rs` 2,904 行，互相照着改写）；两套 xtask（`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run` 五个同名，zip、SHA-256、进程树、扩展打包互相改写）；两份隔离规则。依赖版本两边已经一样（`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1）。
  - 协调成本：本项目 58 个文件 619 行提到 DazBlenderBridge，Ferry 30 个文件 149 行提到本项目（`752d0ba`；它的代码里没有指向本项目的路径）。本项目的 `export_to_blender`、`load_from_blender`、`send_to_daz`、`apply_motion` 调 Ferry 的代码，Ferry 每改一次接口就要发消息约用法、按功能探测、做 `git archive` 快照，实测时还要请对方暂停测试。12-17 晚的事故：快照放在本项目 `work\` 下，cargo 顺着上级目录读到本项目的 `.cargo\config.toml`，Ferry 的 `xtask.exe` 覆盖了本项目的（已重编复原）。
  - 现在合最省：两边都没有远端、没发布过、没有标签；两边的安装记录里都没有仓库路径（已查），真实环境不受影响。
- 要改的裁决（AGENTS.md “Human decisions”、“Sibling repositories”）：2026-12-05 “两个仓库并列”（第 55 项改）；2026-12-05 “对方要的改动写成文字发给它的会话”（待答问题 AK）。“`protocol/SPEC.md` 各自一份”（2026-12-05，同日再确认）这次不动：只共用代码，信箱的文件夹、格式版本照旧各自一份，要不要合成一份放在候选 p。
- 顺序（待答问题 AI 的推荐）：先做完手上 Ferry 25.2、29.2 的四处替换（Ferry 等它删旧文件，第 55 项的负向对照也要用到它），然后 55 → 56 → 52 → 57 → 41 → 58 → 53；54 照旧由用户定。原第 43 项并进第 57 项，原第 44 项并进第 58 项。55、56 放前面：之后每一项都省掉跨仓库的协调。
  - Ferry 补：Ferry 等第 55、56 项做完才接着做，顺序 31、34（只改 DAZ Script），然后 29.3、32、35.0、29.4；所以第 56 项碰不上 Ferry 改 crate。第 57 项的信箱部分排在 Ferry 第 32 项之后（它改 SPEC.md “Mailbox”：在场文件拿不到进程号）。
- 每项开工前照本轮的做法先调研（GitHub、论坛）。

### 55. 合成一个仓库，行为不变

- 准备：
  - 两边各自做完手上的一项并提交：本项目是四处替换；Ferry 没有进行中的改动（HEAD `964b7a9`：它 12-17 晚收到本项目的 `cc3f5a7` 后删了 `tools/validate.py`、`tools/build_blender_ext.py` 和它们的测试，第 25.2 项做完）。两边在各自的 HEAD 上跑 `cargo xtask check`，记下测试数和跳过数做基线。
  - 基线（12-17 晚）：本项目 `3ddf55e`：Rust 289 个测试全过；Python 每种 99 个，本机 Python 不跳过，Blender 5.2、5.3 的 Python 各跳过 1 个。Ferry `964b7a9`（之后的 `acc4bf8` 只改文档）：Rust 337 个过、1 个忽略（`ferry-install` 的真 Blender 测试，`--ignored` 才跑）；Python 每种 190 个，不跳过。挪之前哪边再有提交就重跑那边的。
  - Ferry 补：两个会话都先结束。Windows 不让改名正在用的文件夹，两个会话的工作目录就在这两个文件夹里；用户关掉两个会话后挪文件夹，再在新路径开新会话。还会占着文件夹的（Ferry 的会话 12-18 列的）：桌面应用 Terminal 面板里工作目录在里面的标签、编辑器和 rust-analyzer、资源管理器窗口、从里面起的 DAZ 或 Blender；Defender、搜索索引偶尔短暂占住一个文件，脚本挪回原处后再跑一次就行。
- 做法：
  - 布局：新根目录 `C:\Users\16097\Desktop\DAZ\DazBlender`，下面 `bridge\`（原 DazBlenderBridge）和 `mcp\`（本项目），两边的内容原样。两个文件夹在同一个盘里改名挪进去，忽略的 `work\`（本项目 4.6 GB、Ferry 1.6 GB，规划里引用的运行记录在里面）、`build\`、`target\` 跟着走（缓存里有绝对路径，会重编）。
  - Ferry 补：CMake 的缓存记着绝对路径（两边的 `build\daz-plugin\CMakeCache.txt` 都有 `CMAKE_HOME_DIRECTORY`，指向原来的 `...\DazBlenderBridge\daz\plugin`、`...\DazBlenderMCP\daz\plugin`），CMake 不接受别的文件夹的缓存：第一次重编插件之前删掉挪过去的两个 `build\daz-plugin`（脚本只删缓存，编好的插件留着：Ferry 的 `link_g9 --plugin` 拿它和装好的比）。Ferry 的 xtask 从这份缓存读 `DAZ_SDK_DIR`，缓存删掉后它第一次 `build-daz-plugin` 要给 `--sdk` 或设 `DAZ_SDK_DIR`（SDK 在 `C:\Users\Public\Documents\My DAZ 3D Library\` 下）。
  - 历史：不改写，两边原来的提交号都不变，规划和记录里引用的提交号照样能查。12-17 晚定的做法（演练过，见下）是一次性的辅助脚本 `merge55.ps1`，和核对脚本 `verify55.ps1` 放在仓库旁的 `C:\Users\16097\Desktop\DAZ\DazBlender-premerge\`（不进仓库）。`pwsh -NoProfile -File merge55.ps1 -Phase all` 一次跑完两步，工作目录不能在两个文件夹里（脚本会查）：
    - 建库（`-Phase build`，只读两个旧仓库）：两边要在 main 上、没有未提交的文件、没有 stash、标签和别的工作树；各打一个 `git bundle --all` 放进 `DazBlender-premerge\`。在 `DazBlender\` 新建仓库，`fetch` 两边的 main，用临时索引（`GIT_INDEX_FILE`、`read-tree --prefix=<子目录>/`、`write-tree`、`commit-tree`）给两边各做一个只改路径的单亲提交“挪进子目录”，再做一个双亲的合并提交（第一个亲本 mcp，第二个 bridge；和 `merge --allow-unrelated-histories` 的结果相同）。不用在旧仓库里 `git mv`，两个文件夹一个文件都不动。核对：`main:mcp`、`main:bridge` 的树哈希等于两边 HEAD 的，文件数相同，两个亲本的上一个提交就是两边的 HEAD。提交作者用全局的 git 名字，新仓库不设本地 `user.name`（“已答复（2026-12-18，挪文件夹）”，脚本核对）；Ferry 那边的挪动提交和合并提交的标题也写它的第 37 项。
    - 搬（`-Phase move`，两个会话都关掉后）：再查一遍两边干净、HEAD 没变，两个文件夹改名挪进 `DazBlender\`，各自的旧 `.git` 挪到 `DazBlender-premerge\<子目录>.git`（留在子目录里，git 会把它当成嵌套的仓库）；`git reset` 之后 `git status` 必须是空的，`rev-parse --show-toplevel` 是 `DazBlender`。任何一步失败就把已经挪过去的挪回原处。最后删掉写着旧路径的 CMake 缓存（`CMakeCache.txt` 和它旁边的 `CMakeFiles`），编好的插件留着。然后在两边各跑 `cargo clean -p <自己的包>`（本项目 `dbmcp`、`dbmcp-mailbox`、`dbmcp-pyd`、`xtask`，Ferry 六个），依赖的编译结果不删：12-18 用一个小 crate 实测，文件夹挪过之后 cargo 把旧的编译结果照样算作最新（0.01 秒 “Finished”），编进去的 `env!("CARGO_MANIFEST_DIR")` 还是旧路径，`clean -p` 之后才是新的；两边 xtask 的 `util::root()` 和几个测试都靠它（Ferry 的会话提的，它记过一次同样的事故）。
  - 根目录只放：`.gitattributes`（同两边：LF，`*.ps1`、`*.cmd` 用 CRLF）、`AGENTS.md`（两边共有的安全规则、提交规则和按需阅读索引，两边 AGENTS.md 里重复的条目移过来）、`CLAUDE.md`（一行 `@AGENTS.md`）、`README.md`、根规划（本节和以后跨两边的项）。两边各自的 `AGENTS.md`、规划、`.cargo`、`Cargo.toml`、`xtask` 本项不动。
  - 两个会话共用一个仓库：各在自己的子目录里工作；提交一律 `git commit -F <文件> -- <路径>`（只提交这些路径，不会带上对方暂存的；它取的是这些路径在工作区里的整个文件，没暂存的改动也进去，12-17 晚实测：只想提交一个文件的一部分时先 `git apply --cached` 暂存那几块，再不带路径提交）；不用 `stash`、`reset --hard`、`checkout -- .`；DAZ、Blender 的重实测两边合起来一次只跑一组，跑之前告诉对方。写进根 AGENTS.md。
  - 跟着改的（合并之后单独一个提交）：
    - 本项目找 Ferry 的默认路径（`tests/test_blender_ext.py` 的 `BRIDGE_REPO`，`xtask/src/accept/blender5.rs`、`daz5a.rs` 里 `--bridge` 的默认值 `..\DazBlenderBridge`）改成 `..\bridge`；实测不再做快照，直接用同一次提交的 `bridge\`（仍可用 `--bridge` 指定别的）。
    - `daz24.rs` 的 `extract` 在本仓库根目录对固定的旧提交（`BEFORE`，`c524579`）跑 `git archive <提交> src blender daz/plugin/scripts`：演练实测合并后在 `mcp\` 里对合并前的提交归档，退出码 128（路径相对 `mcp/`，旧提交没有这一层）。改成在仓库顶层跑：合并前的提交照原路径，合并后的用 `<提交>:mcp`。`blender51.rs` 的 `git -C <bridge> status -- blender src`、`license_headers.rs` 的 `ls-files` 演练里照常。Ferry 的代码不调 git（查过）。
    - Ferry 里写作路径的 `..\DazBlenderMCP` 只有它 AGENTS.md 的一行（Ferry 的会话查过；它的 `docs/ai/agents` 提到本项目，但不是路径），改成 `..\mcp`。本项目文档里写作路径的 `..\DazBlenderBridge`（AGENTS.md 等）改成 `..\bridge`。
    - 写作路径的 `..\DAZ汉化` 改成 `..\..\DAZ汉化`：本项目 AGENTS.md 2 行；Ferry 4 处（AGENTS.md 2 行，`docs/ai/agents/live-testing.md`、`platform-facts.md` 各 1 行）。
    - Ferry 的 `acceptance-commands.md` 第 123 行对合并前的提交跑 `git archive`，在 `bridge\` 里会退出 128（同上）；第 59、110 行的 `git cat-file blob <提交>:<路径>` 照常。Ferry 的会话在挪后的改路径提交里改。
    - `work\` 里有些运行记录写着它自己的绝对路径（Ferry 12 个）：拿 `--run` 重新核对这些旧记录可能找不到文件；新的运行不受影响，不改。
    - Ferry 的 `.github` 在子目录里不会跑（现在没有远端，CI 随第 16、38 项暂停，恢复时挪到根目录）。
  - 本机的其它地方：Claude Code 的项目记忆里有几条记着这两个仓库的路径，挪完更新；会话照旧从 `DAZ\` 开（“已答复（2026-12-18，挪文件夹）”），记忆目录不变，只改记忆里写的路径。挪后 Claude Code、Codex 各问一次信任 `DazBlender`，由用户点。DAZ汉化 有 3 个文件 25 行提到这两个仓库，写成文字发给它的会话。
- 调研（12-17 晚，两个子代理查 git、Cargo、Claude Code、Codex 的文档和 issue）：
  - 单亲的“挪进子目录”提交再合并，保留原提交号，`log --follow` 和 `blame` 都追得到挪之前。`git subtree add`、`read-tree` 子树合并把改名放进合并提交，`--follow` 追不过去；`filter-repo --to-subdirectory-filter` 改写全部提交号。
  - 合并后在根目录跑路径限定的 `git log -- <旧的根目录路径>`（如 `Cargo.toml`）会混进两边的历史：查旧提交用 `git log <旧提交> -- <路径>` 或 `--follow <子目录>/<文件>`；签出一个合并前的提交得到旧布局、没有另一边，要看旧版本用 `git worktree add`。写进根 AGENTS.md。
  - 子目录里的 `.gitignore`、`.gitattributes` 照旧按自己所在的目录生效（`[attr]` 宏只在根目录生效，两边都没用）；根目录自己的文件要根目录的 `.gitattributes`。
  - 在子目录里跑的 `git ls-files`、`git archive` 只管这个子目录，路径相对它；`rev-parse --show-toplevel` 变成 `DazBlender`。两边都没有标签、stash、钩子、`info/exclude`、别的工作树；本项目的仓库配置只有 `user.name`、`user.email` 要带到新仓库。
  - Windows：文件夹里有一个打开的文件，或者某个进程的工作目录在里面，改名就被拒（“Access … is denied”）；查是谁占着用资源监视器（CPU 页“关联的句柄”）或 Process Explorer。路径：最长的本项目 190 个字符、Ferry 187 个（都在忽略的 `work\`、`target\` 里），挪后各加 2；`LongPathsEnabled` 已经是 1。
  - Cargo 从当前目录往上读每一层的 `.cargo\config.toml`（深的优先，数组拼接，相对路径相对那个 `.cargo` 的上一层）。`DAZ\`、`DazBlender\` 都没有 `.cargo`，所以第 55 项之后两边照旧。第 56 项要用的：两个叫 `xtask` 的包在一个工作区里是硬错误，要改名；输出目录和 `jobs` 放根目录的 `.cargo`，子目录只留字符串写的别名；两份 `Cargo.lock` 不能拼接，拷一份到根目录再 `cargo check` 补解析，`cargo tree -d` 看重复的版本；`[profile]` 只在根工作区生效，包路径变了会整个重编。
  - Claude Code：会话记录按开会话的文件夹存，项目记忆按 git 仓库存：从 `DazBlender\` 或它的子目录开的会话共用一份新的 `~/.claude/projects/C--Users-16097-Desktop-DAZ-DazBlender/memory`（空的），从 `DAZ\` 开的照旧用现在这份。`~/.claude.json`、Codex 的 `config.toml` 都没有记着这两个仓库路径的条目；挪后 Claude Code、Codex 各问一次信任 `DazBlender`。桌面应用里开在已经不在的文件夹的会话只能“选文件夹”分叉成新会话；旧会话记录用 `claude --resume <id>` 还能打开，不要复制。Codex 把仓库根到当前目录的 AGENTS.md 合计限制在 32 KiB（本项目的 22,568 字节，验收里的 30,000 字节已经覆盖）。
- 演练（12-17 晚，用两个仓库的克隆，在会话的临时文件夹里）：建库、搬、核对全过。负向对照：另起一个进程占住 Ferry 克隆里的一个文件，第二个文件夹改名被拒，脚本把已经挪过去的本项目文件夹和它的 `.git` 挪回了原处；放开后再跑就过了。`verify55.ps1` 核对的：
  - 两边文档里写的提交号（本项目 144 个、Ferry 117 个）凡是在原来主线上的，合并后都还指向同一个提交，没有变成有歧义的短号；本项目的 `29c0a32`、`476af2a`、`a966f35` 本来就不在主线上（改写前的旧号和删掉的 `release-0.2` 分支），留在备份的旧 `.git` 和 `release-0.2.bundle` 里。
  - 两边各三个文件 `log --follow` 追到挪之前的每个提交，`blame` 第一行和合并前是同一个提交。
  - 子目录里的 `ls-files`（本项目 169 个、Ferry 376 个）和 `archive HEAD` 路径相对子目录；对合并前的提交，在子目录里 `archive` 退出码 128。
  - `check-attr`：`*.cmd` 是 crlf，`*.rs` 是 lf。
  - Cargo：本项目的工作区是 `mcp\`、输出目录 `mcp\build\rust`，Ferry 的是 `bridge\`、`bridge\target`。
- 验收：
  - 两段历史都在：两边各抽三个旧提交号能解析（本项目 `2865755`、`c42a065`、`e5ab4a9`，Ferry `80b0991`、`ec36b75`、`1559cab`）；`git log --follow` 能从子目录里的文件追到它最早的提交。`verify55.ps1` 全过（演练里核对的那几样，对真的旧 `.git`）。
  - 合并提交里两个子目录的内容和合并前两边的 HEAD 相同，用树哈希核对：`git rev-parse <本项目合并前的 HEAD>^{tree}` 等于 `git rev-parse HEAD:mcp`，`bridge` 同样。
  - 两边的 `cargo xtask check` 全过，测试数和跳过数与准备时的基线相同。
  - Ferry 补的负向对照：先只合并、不改路径，本项目的 `test_bridge_lists_match` 跳过（“DazBlenderBridge is not next to this repository”）；改了路径后照常运行、通过。这要先做完四处替换（12-17 晚它还读 Ferry 已删的 `schema.py`，本来就跳过）。
  - 跨两边的实测：本项目 `accept blender 5d`（用 bridge 的扩展打包和校验）、`accept daz 5a`；Ferry 选的：`bridge\` 里的 `cargo xtask check`，`cargo test -p ferry-install --test install_cmd -- --ignored`（真的 Blender 5.2、5.3，测试 profile，约 20 秒），`cargo xtask build-blender-ext --zip` 之后 `cargo xtask blender-run --version all tests/blender/check_ext_zip.py`。
  - 根 AGENTS.md 加上任一子目录的 AGENTS.md ≤ 30,000 字节（现在两份各约 22 KB，所以重复的条目要移到根目录，根目录的要短）。
  - 真实环境前后相同；旧的 `.git` 和原来的两个文件夹删不删问用户。
- 代价：两个会话要先结束、挪完在新路径重开，中间要停一段（估计半天以内，没量过）；以后两个会话共用一个仓库和一个暂存区。

### 56. 一个 Cargo 工作区

- 做法：根目录一个 `Cargo.toml`（两边共 10 个 crate）、一个 `Cargo.lock`、一个 `.cargo\config.toml`（输出目录、`-j 4`、测试线程 4）。两个都叫 `xtask` 的包改名（如 `mcp-xtask`、`bridge-xtask`），子目录的 `.cargo\config.toml` 只留别名，在各自子目录里 `cargo xtask <命令>` 照旧；写死输出目录的代码跟着改：本项目的 `build\rust`；Ferry 补：Ferry 写死 `target` 的不止 `xtask/src/pymodule.rs:35`（有 `CARGO_TARGET_DIR` 时用它），还有 `crates/dbb-format/tests/common/mod.rs:102`（`CARGO_MANIFEST_DIR/../../target/synth-fixtures`）、`tests/synth_fixtures.py`（默认写 `target/synth-fixtures`）、`xtask/src/check.rs`（注释和调 `synth_fixtures` 的地方）、`xtask/src/release.rs:547`（`root/target/<triple>/release/ferry-install.exe`）；各自的 check 只跑自己的 crate。
- 验收：两边的 check 全过；`cargo tree -p dbmcp` 仍然没有 PyO3；两边编出的 exe、`.pyd`、DLL 和改前相同，或只差嵌进去的路径（逐个列出）。
- 时机（Ferry 补）：Ferry 等本项做完才接着做它的 crate（29.3、29.4），两边碰不上。

### 57. 两边各一份的代码合成一份（含原第 43 项）

- 范围（开工时重量）：信箱核心（本项目 `mailbox/` 和插件的 C++ `DbmcpMailbox`，Ferry `daz/plugin/mailbox`）、SHA-256（Ferry `crates/sha256` 和本项目改自它的一份）、Windows 辅助（注册表、进程快照、Job Object）、zip、隔离 DAZ 的运行器（两边各一个 `daz-run`）。
- 做法：每样一次改动，一个 crate 换掉两份，同一次改动里删掉两边的旧实现和测试。信箱规则不变，共用的代码按文件夹、格式版本参数化（规格仍各自一份）。原第 43 项变成：本项目插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；第 43 项记的“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。信箱部分排在 Ferry 第 32 项（不靠插件 DLL 的接收端，改信箱规格）之后，其余几样不用等。
- 验收：每样换完两边的测试全过，用到它的实测各重跑一次；报告删了多少行。信箱部分：
  - 本项目：第 2 项和第 29d 项（中止渲染）的验收；新插件装进真实 DAZ 每次另问。
  - Ferry 补（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`（C++ 测试、`dumpbin /exports` 和 `/dependents`）；编好的 DLL 复制进 plugins（Ferry 的 DLL 有长期同意，用户点 UAC）；然后 `python -I tests/link_g9.py --plugin`、`python -I tests/link_g9.py --quick --plugin`，和 12.1 的菜单项那一行（`daz-run tests\daz\quick_action.dsa`，`{"plugin": true}`）。`link_g9` 同时起 DAZ 和 Blender，每次算一组重任务。

### 58. 安装程序和发布包（含原第 44 项）

- 开工时先问用户产品形态：两个发布包，各自的安装程序共用代码；还是一个包、一个安装程序、两样可选。现在是 Ferry 的 `ferry-install.exe` 和本项目的 `dbmcp.exe install` 两套，加上本项目的三个 `.cmd`（原第 44 项）。
- 不是发布：只改安装程序和包的构建，发布照旧等用户要求。
- 验收：本项目 `cargo xtask accept install 6`；Ferry 补：`cargo test -p ferry-install`（含 `--ignored` 的真实 Blender 测试）和它第 22 项的发布验收 `python -I tests/accept_release.py`（重任务；要编好的 DLL 和 `cargo xtask build-release` 的发布包）。真实环境装不装另问（第 53 项）。

## 已答复（2026-12-18，挪文件夹）

第 55 项的脚本演练过、Ferry 的会话审过之后问的：

- 挪不挪、怎么跑：“同意，在 DAZ 开新会话来跑”：两个会话都关掉后，用户在 `C:\Users\16097\Desktop\DAZ`（不在两个文件夹里）开一个新会话，由它跑 `merge55.ps1 -Phase all` 和 `verify55.ps1`，再照第 55 项往下做。没选的：用户自己在终端跑；先不挪。那个新会话要用户在它的对话里亲口要它跑，本节和记忆里写的“同意”不算授权（全局规则）。
- 以后从哪开会话：“照旧从 DAZ 开”：记忆目录不变，不用迁。没选的：从 `DazBlender\mcp`、`bridge` 开（AGENTS.md 一开会话就加载，但记忆要复制过去）。
- 提交作者（用户在 Ferry 的会话里答，Ferry 的会话 12-18 转达）：“用全局的名字”：合并后的仓库不设本地 `user.name`，旧提交不改。

## 已答复（2026-12-17 晚，两个仓库合并）

用户同时向本会话和 Ferry 的会话提出“要不两个项目合并吧，感觉重合程度不低啊”，两边各起草了一份；两边的会话都更倾向对方的方案，用户在 Ferry 的会话里看了对照表，答“按这张表定”（Ferry 的会话转达），本会话据此改好草稿（`183f0c2`）后在对话里问了两件事：

- 草稿和顺序（AI）：“确认，接着做 55、56（推荐）”：第 55–58 项照草稿，顺序 55 → 56 → 52 → 57 → 41 → 58 → 53，54 照旧由用户定；第 55 项挪文件夹前在对话里再问一次。对照表定的 AJ（并列的 `DazBlender\bridge`、`DazBlender\mcp`）、AL（根目录一份规划，两边各留自己的）随草稿一并确认。没选的：先做第 52 项再合；先不推进。
- AK：“要同一次提交的可直接改（推荐）”：合并后一个会话要改另一边子目录里的文件，凡是两边要在同一次提交里一起改的，可以直接改，动手前先告诉对方的会话；其余照旧写成文字发给对方。改掉 2026-12-05 的“对方要的改动写成文字发给它的会话”（第 55 项写进根 AGENTS.md）。没选的：照旧一律发文字。

## 已答复（2026-12-17 晚，本轮选题）

开工时整理了规划和候选（第 35、36、40、42、45、46 项，第 37 项第一至十二批的进展，各批引言，12-16 的“已答复”和上午的候选移到了 `plan-history.md`，`e5ab4a9`），用户在对话里选了：

- 规划里的：第 37 项剩下的实测驱动（问时的推荐）、第 41、43、44 项，全选。
- 小的新候选（全选）：h 查子进程渲染心跳中断（问时的推荐）、i 实测误报改成说明、g 文件头检查加上 `.rs`、j 升级 Codex 和 Claude Code。
- 较大或要用户参与的新候选（全选）：a 动画套用工具、k 真实环境更新到当前 main、l 精简扩到 `xtask` 和 `mailbox`、e 实测 Code Mode 绕过预览。
- Rust 重构候选：`test_daz_tools.py` 改 Rust 选“单独排一项，放在 37 之后（推荐）”。没选的：暂缓，记下日期和理由。
- 调研（第二十六节）后起草第 47–54 项和第 41 项的扩大（`69c8981`），问了三件事，用户都选了推荐：
  - 草稿：“确认，照草稿推进（推荐）”。没选的：确认但去掉几项；先不推进。
  - AG 顺序：“小项和功能先（推荐）”：47 → 48 → 49 → 50 → 51 → 37 → 52 → 41 → 43 → 44 → 53。没选的：替换先（37 → 52 → 41 → 43 → 44 在前）。
  - AH 第 53 项：“第 44 项之后装一次（推荐）”，连第 43 项的新插件一起装，每次装之前仍在对话里问。没选的：分两次装（现在先装服务器和扩展）。

## 已答复（2026-12-17，本轮选题）

开工时整理了规划和候选（第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复”移到了 `plan-history.md`），用户在对话里选了：

- 规划里的：第 35 项（batch）、第 40 项（紧凑 JSON）、第 36、37 项（脚本和测试改 Rust）、第 41–44 项（精简和替换），全选。
- 新候选（全选）：把接口清单发给 Ferry、清理 `work/`、AGENTS.md 精简、Blender 渲染可中止（起草时建议不做）。
- Rust 重构候选：“并进第 37、42 项（推荐）”：`test_spec_sync.py`、`test_license_headers.py` 随第 37 项、`fakeapp.py` 随第 42 项改成 Rust。没选的：单独排一项；暂缓。
- 调研（第二十五节）后起草第 45、46 项，把调研得出的做法补进第 35–37、41–44 项，问了四件事，用户都选了推荐：
  - 草稿：“确认（推荐）”。没选的：先不确认。
  - AE 顺序：“42 挪到 37 前（推荐）”：45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44。和 12-16 确认的顺序不同：第 37 项的 Rust 测试要 Rust 的信箱监听端，第 42 项正好做出它；代价是第 42 项的共用库从没精简过的代码里抽，第 41 项再一起精简。没选的：照 12-16 的原顺序，第 37 项先写一个能按脚本控制的 Python `fakeapp.py`。
  - AF 第 46 项：“子进程，先量再定默认（推荐）”。没选的：做成参数、默认照旧；本进程借 `fluid.pause_bake()` 的副作用。
  - 规划和调研的改动：“提交（推荐）”，和各项的代码改动分开。
- 第 45 项做的时候问了两件事，用户都选了推荐：`work/` 的删除清单“移到回收站（推荐）”，没选的是永久删除、先不删；AGENTS.md 精简“提交（推荐）”，没选的是先不提交。
- 第 35 项量完问了一件事：四个任务 15 轮里只能省 1 轮，用户选“停下，记量过不做（推荐）”。没选的：再用一个小模型（haiku）量一次再定；照做 batch（为了一步撤销和整体回滚，偏离“没有可省的就停下”）。
- 第 46 项量完问了默认：子进程每张图多 2–4 秒、多约 0.4–0.6 GB，用户选“只在长渲染走子进程（推荐）”：Cycles 且 `max_seconds` 大于 50 秒。没选的：总走子进程；做成参数，默认本进程。
- 第 46 项探 SIGINT 时发现 Cycles 要 10–30 秒才停，问了宽限：用户选“宽限 45 秒，留半成品（推荐）”。没选的：照规划 10 秒；不发 SIGINT，直接结束进程。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-17 上午列的候选（第 45、46 项和并进第 37、42 项的 Rust 重构）用户都选了，那一节的原文在 `plan-history.md`。下面是 2026-12-17 晚整理的：版本在本机查，Ferry 的部分读它的规划和提交（到 `08d13f2`），行数用 `git ls-files` 数。

- 2026-12-17 晚用户选了：规划里待做的全部，新候选 a、e、g、h、i、j、k、l 和 `test_daz_tools.py` 改 Rust，成了第 47–54 项和第 41 项的扩大（同晚确认）。没选的 f、m、n 留到下一轮。

- 规划里待做（12-17 晚整理时）：顺序 37 → 41 → 43 → 44。
  - 37 剩下的：DAZ 第 12、19、24、25、33、34 项（3,043 行）和第 6 项安装验收（647 行），最后删公共的 Python。估计还要两三批，第 12、19、24 项要同时起 DAZ 和 Blender。
  - 41 Rust 代码精简：`rust/src` 6,450 行；调研列了五处重复，`truthy` 两份含义不一致（作为缺陷另报）。
  - 43 DAZ 插件信箱核心改 Rust 静态库：Ferry 已做完同一件事，做法照它（见第 43 项的 12-17 晚记）。
  - 44 三个 `.cmd`（43 行）改由 exe 处理。
  - 暂停：第 16、38 项（等用户要求发布）。
- Ferry 那边：
  - 第 27 项（Mixamo、BVH 动画套到 Genesis）12-17 做完：Blender 扩展里的 `motion.apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None, …)`，还不在它 AGENTS.md 的公共接口里。见新候选 a。
  - 第 28 项做完，见第 43 项。
  - 第 29 项（`dbb_format` 改 Rust，分四批）29.1 做完：从它的 `src` 导入 `dbb_format` 前要先 `cargo xtask pymodule`。29.2 做完（`7585a11`、`b0cc0af`、`2a36c8d`，`ec36b75` 记完成）：版本行和三个列表挪进 `crates/dbb-format/src/schema.rs`，`tools/validate.py` 换成 `cargo xtask validate`。29.4 会把 `synth` 换成 `cargo xtask synth`，删前先发替代用法过来。
  - 第 30 项（安装器诊断）照本项目 `installer.rs` 的函数另写一份，不影响本项目。第 32 项（不靠插件 DLL 的接收端）要改 SPEC.md “Mailbox”（在场文件拿不到进程号），开工前会问本项目。25.2 做完（`065e34b`）：它的扩展改由 `cargo xtask build-blender-ext --out` 组装。
  - 12-17 晚本项目改用 25.2、29.2 的替代用法，共四处：组装 Ferry 的扩展（`item5a_scene.py`）、“Bridge 在不在”的检查（看 `xtask/src/blender_ext.rs`，第 5d 项看 `validate.rs`）、格式版本（读 `schema.rs`，`test_bridge_lists_match` 也读它的三个列表）、校验（`cargo xtask validate`）。在 Ferry 的仓库里跑的 cargo 都设 `CARGO_TARGET_DIR=<它>\target`。实测改用快照 `work/bridge-ec36b75`（模块已编好，编法见 acceptance.md）。本项目的提交是 `cc3f5a7`，Ferry 随后在 `964b7a9` 删了旧脚本。
- 新候选：
  - a. 动画套用工具（Ferry 第 27 项已做完）：Blender 端加一个工具，把 BVH 动作（FBX 的读入 Ferry 没实测）套到 Ferry 导入的 Genesis 9、8、3 上，参数大致是源文件、目标人物、原地、帧范围；可接着用 `send_to_daz` 发回 DAZ。要先请 Ferry 把 `apply_motion` 和它的结果列进公共接口。
  - e. 实测 Claude Code 的实验性 Code Mode（`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`，只在交互终端里能用，要用户来试）：一段代码能不能先取删除或覆盖的预览令牌、再带令牌确认，而用户看不到预览。能的话要改“预览 + 一次性令牌”的做法（调研第二十五节，没实测）。涉及确认破坏性操作的安全边界。
  - f. MCP Events 扩展（SEP-3415，Beta）：长任务做完时推事件、不用模型轮询 `wait_for_job`。只有 Claude Code 的测试版支持，建议等它转正或有第二个客户端支持。
  - g. 文件头检查加上 `.rs`（第 37 项第一批发现，交给用户）：检查现在不看 `.rs`；当时 30 个 `.rs` 里 13 个按现在的规则对不上（改自 Ferry 的写 “Adapted from Ferry's xtask”，`mailbox.rs`、`listener.rs` 写小写的 “adapted from DazBlenderBridge's”），之后又加了几十个 `.rs`，开工时重数。改法：规则也认改自 Ferry 的写法、大小写统一，检查扩到 `.rs`。改动小。
  - h. 子进程渲染时心跳偶发中断（第 37 项第四批）：Blender 5.3.1 上一次 13.1 秒没更新 presence（阈值 7.5 秒；同一次 5.2.6 是 5.15 秒，只跑 5.3 重跑是 5.16 秒），超过 20 秒服务器就当 Blender 已关掉。先复现、找原因（存副本或等子进程时是否占着 GIL，还是别的会话的负载），再定修法。
  - i. 实测检查“本次没启动的 Blender 原样在运行”在别的会话开关 Blender 时误报失败（第 35、36、37 项都碰到过；第 22 项的 Rust 驱动已改成只记 notes）：其余驱动统一改成 notes，只把“本次启动的都已退出”当检查。改动小。
  - j. 升级 Codex 0.179.0、Claude Code 2.1.352（npm 的 latest；本机是 0.178.0、2.1.351），升完重跑 `cargo xtask codex-lease-check`、`claude-code-check`。
  - k. 真实环境更新到当前 main（每次装都要在对话里同意，不是发布）：真实环境装的是 `cd7af55`（12-16），之后第 40、42、46 项改了服务器和 Blender 扩展（扩展带上了 `mailbox.pyd`，开着的 Blender 装完要重启）；插件仍是 `CAE1FCAD`，不用动。
  - l. 第 41 项扩大范围：原范围只有 `rust/src`；`xtask/src` 现在 51 个文件、约 1.88 万行（实测驱动逐段照 Python 移植，各驱动的 `window_run` 各写各的），`mailbox/src` 2,388 行。
  - m. 第 46 项的遗留：不停的子进程渲染和本进程渲染字节不同（尺寸、相机、采样一致），原因没查；GPU 和大场景下的停止延迟没量。
  - o. `mailbox.pyd` 里只剩测试在用的函数（第 37 项收尾时查的，见第 37 项的“收尾时查的”）：服务器那端的 `send`、`wait`、`take_reply`、`listeners` 只有 `test_pyd.py` 用，另有 7 个函数没有 Python 使用者。删掉能让扩展带的模块小一些、少几条要维护的测试；但 `test_pyd.py` 要换个法子从 Python 一侧给 `Listener` 发请求（比如直接写请求文件）。也可以留着当测试工具。
  - p. 一个 DAZ 插件、一个 Blender 扩展、信箱规格合成一份（第 55–58 项草稿里留下的）：每个 DAZ 只加载一个 DLL，用户少装一样；但改的是两个产品的标识（扩展 id `dbb_bridge`、`dazblender_mcp`，DLL 名，信箱文件夹），真实环境要重装。第 57、58 项做完、量过再定。Ferry 第 37 项草稿还列了：去掉 MCP 检查 Ferry 版本的门槛（`BRIDGE_MIN`、`BRIDGE_LEAST` 等；两边总在同一次提交里时实测用不着，但用户装的 Ferry 版本仍可能不同）、一个发布包（第 58 项先定形态）。
  - n. 第 35 项顺带看到的：中文提示得到了英文回答（d2）。服务器的 `instructions` 和工具说明都是英文；要不要加一句“用用户的语言回答”，加了占预算。
- 依赖（全局约定，12-17 晚在本机查）：Rust 1.100.1、`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、PyO3 0.30.1、Node 26.15.0、Python 3.15.3、Blender 5.2.6 和 5.3.1（GitHub 镜像的标签）都是最新；Codex 0.179.0、Claude Code 2.1.352 有新版（候选 j）。
- Rust 重构候选（全局约定“编程语言”每轮列出）：
  - 已排进规划：实测驱动剩下的部分（第 37 项）；插件的信箱核心（`DbmcpMailbox.*` 479 行加 C++ 测试，第 43 项）；三个 `.cmd`（第 44 项）。
  - 调宿主 API，留原语言（“绝对用不了”的第一种）：Blender 扩展 `blender/`（4,236 行，调 `bpy`）和随它发的 `src/dbmcp`（220 行：载入 `.pyd` 的 `__init__.py`、执行用户 Python 的 `pyrun.py`）；DAZ 工具脚本（2,986 行）和实测用的 `.dsa`（1,870 行）；插件里调 DS6 SDK 的 C++（`daz/plugin/src` 1,198 行，去掉信箱核心约 720 行）；在 Blender 里跑的场景脚本（912 行）；Node 桩 `daz_stub.js`（1,106 行，代替 DAZ Script）；要在 Blender 自带 Python 上跑的扩展测试（`test_blender_ext` 1,553、`test_pyd` 178、`test_pyrun` 109 行，和它们用的 `_support.py`、`tooldefs.py`、假子 Blender `fakerender.py`）。
  - 按全局约定提出来、以前写成留 Python 的：`test_daz_tools.py`（2,066 行）只是经 Node 跑 DAZ 工具脚本、对照结果，不调宿主 API，可以改成 Rust 测试（`std::process` 起 node）；它用的 `tooldefs.py` 参数检查参照 `test_blender_ext` 也在用，要两边各一份或改成数据文件。建议单独排一项，放在第 37 项之后。`test_toml_cases.py`（158 行）用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python（第三种），留着。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
  - 2026-12-16：发布暂停，等用户要求发布时再问。
- AB、AC、AD（2026-12-16）同日答复，见 `plan-history.md` 的“已答复（2026-12-16，本轮选题）”；S–AA（2026-12-11）的答复 2026-12-17 移到了 `plan-history.md`。
- AE、AF（2026-12-17）同日答复，见“已答复（2026-12-17，本轮选题）”。
- AG、AH（2026-12-17 晚）同晚答复，见“已答复（2026-12-17 晚，本轮选题）”。
- AI–AL（2026-12-17 晚，第 55–58 项的草稿）同晚答复，见“已答复（2026-12-17 晚，两个仓库合并）”。问时的原文：
  - AI. 草稿和顺序：推荐照草稿，四处替换做完就做第 55、56 项。另一种：先做完第 52 项（独立的）再合。
  - AJ. 根目录：用户在 Ferry 的会话里按对照表选了 `DazBlender\bridge`、`DazBlender\mcp`（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：沿用 `DazBlenderMCP` 或 `DazBlenderBridge` 当根目录。
  - AK. 合并后改对方子目录里的文件：推荐“要两边在同一次提交里改的，可以直接改，动手前告诉对方的会话”。另一种：照旧一律写成文字发给对方的会话。
  - AL. 规划：用户在 Ferry 的会话里按对照表选了根目录一份、两边各留自己的（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：现在就把两份合成一份。
