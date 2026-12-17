# 规划

> 状态（2026-12-17 整理）：第 1–15、17–34、36、39、40、42、45、46 项完成（第 33、34、39 项 2026-12-16 完成，第 36、40、42、45、46 项 2026-12-17 完成）。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 35 项（batch）2026-12-17 量过后不做：模型已经并行发调用，没有可省的（见该项）。已确认、还没做的是第 37、41、43、44 项。2026-12-17 起草第 45、46 项、把调研得出的做法补进第 35–37、41–44 项，用户同日确认，并把第 42 项挪到第 37 项之前（“已答复（2026-12-17）”）：顺序 45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44，下一项是 37。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去；第 28、29、31、32 项和 12-10 以前的“已答复” 2026-12-16 移过去；第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复” 2026-12-17 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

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

### 第 35–38 项（2026-12-11 起草，同日已确认）

- 来由和当时的顺序（功能先，赶 12-20）在 `plan-history.md`；12-16 起顺序以“第 39–44 项”一节为准，第 38 项暂停。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：第 46 项后是 `tools/list` DAZ ≤ 20,550、Blender ≤ 24,015 字符，模型读到的 ≤ 17,100、≤ 20,430（第 34 项后 Blender 是 23,820、20,240；`rust/tests/tool_definitions.rs`，第 37 项前是 `tests/test_tool_definitions.py`）。

### 35. batch：一次调用做多步改动

- 先量：用 `tools/tool_choice_check.py`（`claude -p`，用 Claude 额度）挑 3–4 个常见的多步任务（摆场景、打灯、改材质），数模型现在连着调改场景工具的次数和 token。没有可省的就停下报告，不往下做。
- 做法（照 rust-blender-mcp 的 `batch`，调研第二十三节）：两个服务器各加 `batch`，`steps: [{tool, arguments}]`，最多 25 步。
  - 只放不需要令牌的改场景工具和读工具；删除、覆盖、`set_modifiers` 的应用（要令牌的）、原始脚本、渲染和会转后台的工具、`send_to_*`、嵌套 `batch` 都拒绝，有一步不许就一步不做、列出原因。原因：客户端只对整个 batch 问一次，放进来就绕过了令牌确认。
  - 按顺序在 DAZ/Blender 里跑，合成一步撤销；某步失败就撤回前面的改动，报出哪一步、什么原因。每步参数原样交给那个工具；结果每步一段、限长，总长封顶。注解不标破坏性（破坏性的进不来）。
  - 撤回的做法要先实测：DAZ 用 `UndoStack` 的 hold 包住全部步骤、失败时 cancel，Blender 一次撤销步、失败时退回 batch 之前（#167406 只影响重新打开的文件里撤销删除，删除进不来）。
- 验收：单元测试和负向对照（不许的工具进得来、某步失败后前面的改动留下、参数被改动各自变红）；规格加规则；预算按待答问题 X；隔离实测：两边各跑一个 5 步的 batch 和一个第 3 步失败的 batch，失败那次场景和之前一样、成功那次一次撤销全撤回；同样的任务再跑一次 `tool_choice_check.py`，记下往返次数和 token 的变化。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：
  - 量法：`tool_choice_check.py` 现在不连 MCP、只让模型写出“会怎么调”，没记 token。改成每个任务单独一次真的 `claude -p`（`--mcp-config` 指向临时配置、`--allowedTools mcp__<app>__*`、`--output-format stream-json --verbose`），数调用次数，记结果里的 `usage`、`num_turns`；对比的两次工具定义的载入方式一样。
  - DAZ：只由 batch 开一个 hold，batch 里的工具不再各开（嵌套 hold 的行为查不到）；失败时 `cancelHold()` 撤回；实测用撤销项的个数断言“多 1 个或不变”。不进撤销的改动撤不回：`frame_camera`（视口相机）不放进来，别的这样的工具开工时逐个核对。
  - Blender：失败时倒序执行各工具现有的撤回清单，不用 `ed.undo`（重新载入后手里的引用全部失效，用户关了全局撤销时也走不通）；成功时推一个撤销步。
  - 结果：每步报读回的实际值，没改动报没改动，空列表不当成“全部”（rust-blender-mcp 12-17 一批这类 issue）。
- 2026-12-17 量过，不做（用户在对话里选“停下，记量过不做（推荐）”）：
  - 量法：Claude Code 2.1.351（模型 Opus 5.5），每个任务一次真的 `claude -p`，只连本服务器，用临时配置、不开内置工具、禁用原始脚本，记录 stream-json。
    - Blender 端用后台 5.3 跑第 4b 项的场景，每个任务起一个。
    - DAZ 端用隔离实例 McItem35，载入 Genesis 9；每个任务做完，删掉它加的节点。
    - 量具是会话里的一次性脚本 `work/measure-35/measure.py`，不进仓库；记录和对话记录也在那个文件夹里。
  - 结果：模型把彼此独立的改动放在同一轮里并行发出，四个任务共 15 轮、18 次改场景，batch 只能省 1 轮（约 1–1.5 万个缓存读的 token、3–5 秒），四次合计约 0.45 美元。
    - b1，Blender 摆展台、上三种材质：3 轮，4 个 `create_object` 一轮发出，3 个 `set_material` 一轮发出，能省 1 轮。
    - b2，Blender 三点布光、改背景：4 轮，前 3 轮是读，改动一轮发出。
    - d1，DAZ 三点布光：5 轮。3 盏灯一轮发出，之后先查属性名，再一轮设亮度。
    - d2，DAZ 加相机、改环境、改表面：3 轮，改动一轮发出。
  - 没量的：Codex、Cursor、dsh 和更小的模型会不会并行发调用。以后接入不并行调用的客户端或模型时再量，量具照上面的做法。
  - 量具里的“别的 Blender 没被动过”这项两次报失败：运行期间别处的 `blender.exe` 进程号一直在变（05:54 是 24384，之后依次是 40188、12248、3324、27664）。量具只结束自己起的进程。
  - 顺带看到：d2 的回答是英文，提示是中文。

### 36. 构建和驱动脚本改成 Rust（单独一次改动）

- 范围：`tools/` 里的 `check.py`、`build_release.py`、`build_blender_ext.py`、`build_daz_plugin.py`、`codex_lease_check.py`、`tool_choice_check.py`、`daz_run.ps1`、`claude_code_check.ps1`（约 1,230 行）改成工作区里的 `xtask` crate（不进发布包），用 `cargo xtask <命令>` 跑。同一次改动里删掉旧脚本，改 AGENTS.md 的命令表、`acceptance.md`、调用它们的测试和文档。
- 只用标准库和现有三个 crate，不加依赖：zip 用 `flate2` 的 `DeflateEncoder` 和 `Crc` 手写，SHA-256 手写（已知向量测），进程树用 Job Object，注册表清理用 `windows-sys`。`.cmd` 只给简单参数（BatBadBut 以后 `Command` 会拒绝转义不了的参数）。
- 不改：实测验收脚本（Python，`daz-run` 的 `-Then` 照旧跑它们，见待答问题 Y）；Ferry 的 `build_blender_ext.assemble()` 照旧经 Python 调。
  - 2026-12-17 记（读 Ferry 的规划）：Ferry 第 25.2 项要把它的 `tools/build_blender_ext.py` 换成 `cargo xtask build-blender-ext --out <folder>`，先把替代用法写成文字发给本项目会话，本项目改好它再删。本项目在用它的是 Blender 实测的场景脚本（`tests/blender/item*_scene.py` 的 `assemble()`、`EXT_ID`）和第 5a–5c、12、19、24 项检查里的存在判断；到时照它的用法改，不等第 36、37 项。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：
  - 搬 Ferry 12-16 做好的 xtask 模块（`zip.rs`、SHA-256、`win.rs`、`util.rs`、`daz_run.rs`、`blender_run.rs`、`daz_plugin.rs`、`release.rs` 等，同样只用三个 crate；文件头写明改自 Ferry），改实例前缀 `Mc`、本项目的环境变量和 `daz_run.ps1` 多出的参数（`-ThenTimeoutSec`、`-ThenAtStart`、`-Prompts`、`daz.pid`），Blender 运行补设 `TEMP`/`TMP`；进程树照 cargo 的 `job.rs` 用 Job Object（Ferry 没有）。
  - 工作区照 Ferry 放在仓库根：根 `Cargo.toml` 是虚拟工作区（成员 `rust`、`xtask`），`Cargo.lock` 和 `[profile.release]` 挪到根，根 `.cargo/config.toml` 设别名、`jobs = 4`、`target-dir = "build/rust"`（产物位置不变），命令都在仓库根跑；列 crate 的办法改成按包名找。
  - 打包判断 DLL 新旧不再看修改时间（只改注释时 MSBuild 不重新链接）：`build-daz-plugin` 编完、测试通过后记下 DLL 的 SHA-256，`build-release` 对得上就算新（Ferry 的做法）。
  - `codex` 是 npm 的 `codex.cmd`，带空格的提示词会碰上 BatBadBut：改调 `node … @openai/codex/bin/codex.js` 或包里自带的 exe。
  - zip 条目按完整路径排序，和旧脚本的顺序不同：新旧发布包按内容逐文件比。
- 验收：每个子命令做的事和旧脚本相同：`build-release` 打的发布包和旧脚本打的逐文件相同（zip 里的时间戳除外）、SHA-256 文件格式相同；`check` 跑出同样的测试数；`daz-run` 在隔离 DAZ 里跑一次第 2 项验收并清理干净；`claude-code-check` 两个服务器各一次；`build-daz-plugin` 编出的插件 C++ 测试通过。负向对照：zip 里写错一个 CRC，Python 的 `zipfile.testzip()` 报错。（2026-12-16 改，用户选“只要求 zipfile 报错”：原文还要求 Blender 的 `extension validate` 报错，Ferry 同日实测它只读 `blender_manifest.toml`，别的条目 CRC 写错也通过。）
- 2026-12-17 完成：
  - 做了什么：
    - 仓库根是虚拟工作区（成员 `rust`、`xtask`），`Cargo.lock` 和 `[profile.release]` 挪到根，根 `.cargo/config.toml` 设别名、`jobs = 4`、`target-dir = "build/rust"`。
    - `xtask` 有八个子命令：`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run`、`claude-code-check`、`codex-lease-check`、`tool-choice-check`。
    - `tools/` 的八个脚本和 `tests/test_release.py` 删掉，后者的 6 个测试改写进 `release.rs`。
    - 调用它们的测试（`tests/_support.py`、Blender 场景脚本的 `install()`、DAZ 的验收驱动）、AGENTS.md、README、`acceptance.md`、SPEC、`THIRD-PARTY-NOTICES.md` 和插件里的注释都改成 `cargo xtask`。
    - 只用三个 crate。zip、SHA-256 等模块改自 Ferry，`win.rs` 去掉了非 Windows 的替身。
    - 服务器的 `catalog`、`mailbox`、`records`、`text` 经 `#[path]` 编进来，插件样例改由 Rust 的 `records.rs` 检查（原来是 Python 的 `records.py`）。
  - 和规划的出入（交付时报告）：
    - `daz-run` 的内层仍经 `powershell.exe` 的一行 `Invoke-CimMethod Win32_Process Create` 在包外启动：`windows-sys` 没有 COM 接口。
    - DLL 新旧的判断：`build-daz-plugin` 编完、测试通过后写戳记，戳记里有 DLL 的 SHA-256。戳记对得上这个 DLL 时，`build-release` 用戳记的时间和 `daz/plugin` 的修改时间比，所以只改了注释时重编一次就行。规划原文是“对得上就算新”，这里还要求戳记不早于源码。
    - 另加的：
      - `--then` 检查超时，用 Job Object 结束它整个进程树；
      - 残留检查只看本次的 `Mc` 实例；
      - `claude-code-check` 等假应用出现在信箱里（最多 30 s），不再固定睡 800 ms；
      - `tool-choice-check --rescore <记录>` 按现在的评分器重算旧记录。
    - 工作区构建嵌入的源码路径从 `src\` 变成 `rust\src\`，所以 `dbmcp.exe` 的字节和旧脚本打的不同，大小相同。
    - 发布包只是按验收在本机打的，没有发布，也没有安装（第 16 项暂停中）。
  - 验收：
    - `build-release` 的包和旧脚本打的逐文件比：13 个文件里 11 个相同，不同的是 `dbmcp.exe` 和它在 `SHA256SUMS.txt` 里那一行（原因见上）。
      - 发布版 exe 跑 `test_parity`、`test_server` 都通过。
      - zip 的 13 个条目通过 `testzip`，`.sha256` 格式相同。
    - `check`：dbmcp 60 个、xtask 48 个 Rust 测试，Python 3.15.3 和 Blender 5.2、5.3 的 Python 3.13.13 各 195 个（原来 201 个，减去移走的 6 个）。
    - `build-blender-ext` 组装出的 18 个文件和旧脚本的相同。
    - `build-daz-plugin` 的 14 + 7 个 C++ 测试通过，改注释后重编出的 DLL 仍是 `CAE1FCAD…`。
    - `daz-run`：第 2 项验收五次运行 76 项全过（`daz-runs/item2-20261217-080501.json`），实例的文件夹和键都已删除。
    - 客户端检查：
      - `claude-code-check` 两个服务器各一次通过；
      - `codex-lease-check` 6 项通过（`codex-lease-20261217-080131`），调用序列和 12-16 的 Python 版记录相同；
      - `tool-choice-check` 14/14（`tool-choice/20261217-080205-after-item36-rust.json`）。
      - 这次的记录和 8 份旧记录，用旧 Python 评分器和 `--rescore` 各打一次分，逐行相同。
    - 从 Blender 里调 `cargo xtask build-blender-ext`：第 3 项验收的后台模式（5.3）有 7 项通过（`blender-runs/item3-20261217-081025`）。
      - 没过的一项是“本次没启动的 Blender 原样在运行”：别的会话的 Blender 在运行期间从 46684 换成了 43756。第 35 项量的时候也碰到过，和本项无关。
    - 负向对照：
      - zip 里写错一个 CRC，Python 的 `zipfile.testzip()` 报错；
      - 只结束子进程时孙进程还在，Job Object 能把它一起结束。

### 37. 黑盒测试改成 Rust 集成测试（单独一次改动，可分批）

- 范围：对着 exe 的单元级黑盒测试约 3,000 行：`test_server`、`test_send`、`test_stdio`、`test_parity` 和 `parity_session.py`（金样不变）、`test_installer`、`test_tool_definitions`（含写 `tool_schemas.json` 的 `--update`）、`test_release`（随第 36 项进 xtask），以及只给它们用的辅助（`exe_server.py`、`long_call.py`、`tooldefs.py` 的相应部分）→ `rust/tests/*.rs`。分批时每批交付那部分的 Python 已删掉。
- 2026-12-11 扩大（用户选“第 37 项一并改”，待答问题 Y）：实测验收的驱动和检查脚本（`tests/blender/accept_*.py`、`claude_item11.py`，`tests/daz/accept_*.py`、`check_*.py`，`tests/install/*.py`，和它们用的 `mcp_client.py`、`anim_preset.py`、`tooldefs.py` 等，约 1 万行）也改成 Rust（`xtask` 的子命令或 `rust/tests` 里默认跳过的实测）。宿主语言的留着：在 Blender 里运行的场景脚本（`tests/blender/*_scene.py`，要 `bpy`）、DAZ 脚本（`tests/daz/*.dsa`）。验收另加：每项实测用新的 Rust 驱动重跑一遍（第 2–5d、9、11–13、19、22、24、25、29 项和第 6 项，Blender 5.2.6、5.3.1；2026-12-16 随第 39 项从 5.2.5 改），结果和最近一次 Python 驱动的记录逐项对上；这一批按实测项分批交付，每批删掉对应的 Python。代价：工作量约是只改单元级黑盒测试的三倍，重跑实测要好几个小时的 DAZ 和 Blender。
- 留 Python 的：Blender 扩展和它带的模块的测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`：要在 Blender 自带的 Python 上跑）；DAZ 工具脚本的 Node 测试（`test_daz_tools`）；`test_spec_sync`、`test_license_headers`（查文档和文件头，不是黑盒测试）；`test_toml_cases.py`（用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python）；假 DAZ/Blender `fakeapp.py`（它代表 Python 的 Blender 端，用的就是扩展里的 `mailbox.py`，Rust 测试起它，所以跑测试仍要 Python）。
  - 2026-12-17 改（2026-12-17 确认；用户在对话里选“并进第 37、42 项”）：`test_spec_sync.py`（100 行）、`test_license_headers.py`（94 行）只查文档和文件头、不调宿主 API，按全局约定“编程语言”也改成 Rust 测试，随本项删掉 Python 版（`test_spec_sync` 照旧扫剩下的 Python 测试和新的 Rust 测试）；`fakeapp.py` 改到第 42 项。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：规划没写到的一笔：现在的 Python 黑盒测试在测试进程里直接起 Python 的 `mailbox.Listener`（`test_server` 13 次自定义 `tools=`、直接调 `mailbox.*` 27 次，`test_send` 11、9 次，`parity_session` 起 3 个），Rust 这边只有服务器那一半的信箱代码。第 42 项先做的话，Rust 测试直接在进程里用它做出的监听端；照原顺序的话，要先把 `fakeapp.py` 扩成能按脚本给处理函数、伪造进程号、同时起多个实例的子进程（到第 42 项再删）。顺序见待答问题 AE。金样重写开关改用环境变量（libtest 不认 `-- --update`）；实测驱动的 Rust 客户端多线程并发调用，用 `Mutex` 加 `Condvar`，Blender 和检查脚本的进程用 Drop 守卫和 Job Object。
- 做法：`CARGO_BIN_EXE_dbmcp` 起 exe，读线程按 id 等回复；每个测试一个临时目录；金样比较带重写开关；只用标准库和现有三个 crate（不加开发依赖）；测试名带规则编号，`test_spec_sync` 照旧扫 Rust 测试。
- 验收：移植前后测试和断言一一对应（对照表写进进展）；不删测试、不放宽断言；负向对照：照 Python 版当时的负向对照各改一处，Rust 测试变红；`cargo xtask check` 全过。
- 2026-12-17 第一批（查文档和文件头的两个测试）：
  - 做了什么：`tests/test_spec_sync.py`、`test_license_headers.py` 改写成 xtask 里只在 `cargo test` 时编译的测试模块 `xtask/src/spec_sync.rs`、`license_headers.rs`，Python 版删掉，AGENTS.md、SPEC 里指向它们的地方改了。
  - 对照表：`test_every_rule_is_tested` → `every_rule_is_tested`，`test_checks_see_a_change` → `the_checks_see_a_change`，`test_every_source_file_starts_with_the_header` → `every_source_file_starts_with_the_header`，`test_the_check_refuses_a_missing_or_wrong_header` → `the_check_refuses_a_missing_or_wrong_header`，断言逐条对应。正则改成手写的匹配，另加 `the_patterns_read_as_the_python_ones`，它的期望用原来的 Python 正则核对过。扫的范围照旧，另加以后放集成测试的 `rust/tests/`（整份扫）。
  - 负向对照：临时加一个没有文件头的 `.py`、给 SPEC 加一条没人测的规则 M99，两个测试都变红；还原后通过。
  - 发现（没改，交给用户）：文件头检查不含 `.rs`（写它时还没有 Rust 代码）。按现在的规则查，30 个 `.rs` 里有 13 个对不上：改自 Ferry 的 xtask 模块写的是 “Adapted from Ferry's xtask”，`mailbox.rs`、`listener.rs` 写的是小写的 “adapted from DazBlenderBridge's”，规则只认 “Adapted from DazBlenderBridge”。
  - `cargo xtask check` 通过：xtask 47 个 Rust 测试，三个 Python 各 164 个。
- 2026-12-17 第二批（stdio 和对照会话）：
  - 做了什么：`tests/test_stdio.py`、`test_parity.py`、`parity_session.py` 改写成 dbmcp 包的集成测试 `rust/tests/stdio.rs`、`parity.rs`，Python 版删掉。公共部分在 `rust/tests/common/`：起 exe 的 `Proc`（读线程按行收 stdout）、临时目录、给 `serve --catalog` 的额外工具（照 `tooldefs.tool()` 的键序）、用信箱 crate 的 Listener 起假程序的 `Fake`。假工具从 `xtask/src/fakeapp.rs` 挪到 `rust/tests/common/fake.rs`，xtask 用 `#[path]` 引同一份，不留两份。金样不变。重录改成 `$env:DBMCP_RECORD_GOLDEN=1; cargo test --package dbmcp --test parity`，重录一次金样零差异。
  - 对照表：`test_session_over_stdio` → `session_over_stdio`，`test_stdin_close_withdraws_calls_in_flight` → `stdin_close_withdraws_calls_in_flight`，`test_daz_session`、`test_blender_session` → `daz_session_writes_the_golden_bytes`、`blender_session_writes_the_golden_bytes`，断言逐条对应；对照会话的每一步、假程序的回复和归一化规则照搬。另加两个守护测试：`the_stdout_check_sees_a_bad_line`、`the_normalizing_matches_the_python_patterns`（手写的匹配对照原来的正则）。
  - 和原版的出入：假程序 get_app_info 原样转出的那段 JSON 里，浮点数照 Python 的写法给（`PYTHON_FLOATS`，用 Python 核对过），其余回复服务器会重新写，用 serde_json 写；路径替换用 serde_json 的转义（原来是 Python 的 `ensure_ascii`，路径是 ASCII 时两者一样）。
  - 负向对照：去掉服务器 stdin 关闭时的撤回（`server.rs` 的 `e.set()`），`stdin_close_withdraws_calls_in_flight` 变红（收件箱里还剩 1 个）；金样改一个字节，`blender_session_writes_the_golden_bytes` 变红并指出第 1 行第 62 个字符；还原后通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 6 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 160 个。
- 2026-12-17 第三批（工具定义）：
  - 做了什么：`tests/test_tool_definitions.py` 改写成 `rust/tests/tool_definitions.rs`，Python 版删掉；`tests/tooldefs.py` 里只有它用的 `text_of`、`public` 一起删掉。`tooldefs.py` 其余部分留着：留在 Python 的 `test_blender_ext`、`test_daz_tools` 要用它的常量和参数检查参照，`test_server` 和实测驱动还在用 `tool()`、`tools()`。重写快照改成 `$env:DBMCP_UPDATE_SCHEMAS=1; cargo test --package dbmcp --test tool_definitions`，重写一次 `tool_schemas.json` 零差异。
  - 对照表：`test_arguments_match_the_snapshot`、`test_snapshot_comparison_catches_a_changed_default`、`test_files_keep_their_layout`、`test_definitions_have_the_servers_form`、`test_form_check_sees_a_broken_definition`（11 处手改照搬）、`test_budget`、`test_first_sentence_fits_the_on_demand_catalog`、`test_catalog_text_cuts_as_dsh_does` → 去掉 `test_` 前缀的同名 Rust 测试，断言逐条对应；`tool()` 的重建照原来的动态写法（缺字段、非布尔值、真假判断）。另加 `the_layout_check_sees_a_duplicate_key_and_another_indent`、`the_sizes_are_counted_as_before`（DAZ 20,548、17,097，Blender 24,011、20,427，和 Python 版量的一样）。
  - 和原版的出入：排版的参照从 Python 的 `json.dumps(indent=2)` 换成 serde_json 的输出（快照一格缩进），两者只在 1e-4 以下、1e16 以上的浮点数写法不同，现在的文件里只有 0.05、3900.0、600.0，两种写法一样；比较用 serde_json 的严格相等（Python 认为 1 和 1.0 相等），比原来严。
  - 负向对照：`tools-daz.json` 里 `get_scene_summary` 的 `max_nodes` 默认值 200 改成 201，`arguments_match_the_snapshot` 变红；还原后通过。
  - 顺带：本文件“工具定义预算”一条还写着第 34 项后的数，按第 46 项的记录改成 Blender ≤ 24,015、≤ 20,430。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 16 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 152 个。
- 2026-12-17 第四批（服务器和两步发送）：
  - 做了什么：`tests/test_server.py`、`test_send.py` 改写成 `rust/tests/server.rs`、`send.rs`，只给它们用的 `tests/exe_server.py` 一起删掉。`rust/tests/common/harness.rs` 接替 `exe_server.py` 和原来的 `Harness`：带 `--test-hooks` 起 exe，stdout 读线程把隐藏方法 `dbmcp/test` 的回复和别的消息分开放，stderr 另收；假 DAZ/Blender 用信箱 crate 的 `Listener` 在测试进程里每 10 ms 跑一拍，处理函数、进程号、忙碌状态、插件版本照原来的关键字给。`tooldefs.py` 删掉只有它们用的 `tool()`、`CONFIRM`、`ASK_USER` 和三段共有说明（`CALL_NOTE`、`NODE_NOTE`、`OBJECT_NOTE`，搬成 `server.rs` 的常量），以及早已没人用的 `instructions()`、`JOB_WAIT_S`（`long_call.py` 的注释改指 `tools-daz.json`）。`long_call.py` 只有第 11 项的两个实测驱动在用，随它们那一批改。
  - 对照表：`test_server.py` 的 26 个、`test_send.py` 的 11 个测试 → 去掉 `test_` 前缀的同名 Rust 测试（如 `test_connection_leases` → `connection_leases`，`test_send_to_blender_is_the_two_calls` → `send_to_blender_is_the_two_calls`），断言逐条对应，规则编号照原来的注释写。
  - 和原版的出入：
    - 原来直接取 `r["result"]["isError"]`、`os.listdir(...)`，字段或目录不在就出错；Rust 版用 `ok()`（`isError` 在且为 false）、`empty_dir()`（目录在且为空），一样严。
    - 时钟：原来给一个函数，`exe_server.py` 换算成偏移再交给 exe；Rust 版直接给偏移（确认令牌过期那处从“现在”算，原来从预览时算，差几毫秒，结果相同）。
    - 假工具抛 `ToolError` 改成返回 `Outcome::Error`；`busy` 返回字典的改成 `Busy::Reason`，返回别的真值（`"rendering"`、`True`）的改成 `Busy::Plain`，和 `mailbox.pyd` 原来的换算一样。
    - 查共有说明时原来在 `json.dumps(t)` 里找，现在在 serde_json 的紧凑输出里找；工具定义全是 ASCII（S14），这几个短语两种写法一样。图片的 base64 手写解码（不加依赖）。
    - 比原来多查两处：`instances` 读回设下的 `selected`；`cancelling_a_job` 查假渲染看到的 `.stop` 标记至少 3 个。
  - 负向对照：去掉服务器合并两步结果时删掉 `next` 的那行（`server.rs` 的 `m.shift_remove("next")`），`send_to_blender_is_the_two_calls` 变红；确认令牌有效期 300 秒改成 3000，`confirmation` 变红（`expires_in_s` 3000 对 300）；还原后通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 53 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 115 个。
- 2026-12-17 第五批（安装程序）：
  - 做了什么：`tests/test_installer.py` 改写成 `rust/tests/installer.rs`，单元级黑盒测试到此全部是 Rust。假的 `claude` 原来是一段 Python，现在 `claude.cmd` 调测试程序自己的 `stub_claude`（只认 `claude.cmd` 设的环境变量，平时一启动就返回），经 cmd.exe 收到的参数照样记进 `calls.jsonl`、照样改 `.claude.json`。`tests/install/accept_item6.py` 原来从 `test_installer` 导入五个配置常量，现在把它们原样写在自己里面（逐字比过），它随现场驱动那一批改。`tests/_support.py` 删掉从此没人用的 `EXE`；`AGENTS.md` 的命令表和测试说明、`protocol/SPEC.md` 说规则由哪些测试覆盖的那句跟着改。`.cargo/config.toml` 加 `[env] RUST_TEST_THREADS = "4"`：libtest 默认按 CPU 线程数（本机 32）同时跑测试，集成测试每个都要起 exe，按全局规则限到 4 个。
  - 对照表：`TestCommandLine` 2 个、`TestPackageScripts` 2 个、`TestGuards` 2 个、`TestInstallAndUninstall` 6 个、`TestStatus` 5 个，共 17 个测试 → 去掉 `test_` 前缀的同名 Rust 测试；`setUp` 和 `Setup` 变成 `Scripts`、`Flow`、`Setup` 三个结构；`PROBLEMS` 23 条、`NOTES` 8 条照原样逐条搬，`subTest` 换成 `sub_tests`（每条都跑，最后列出没通过的几条）。另加 `the_dates_read_as_pythons`，用 Python `datetime` 算好的几个值核对手写的日期换算。
  - 和原版的出入：
    - Codex 的 `config.toml` 原来用 `tomllib` 读出两个服务器的命令、参数和两个超时；现在整份文本逐字节比（原样留下的部分加安装程序的那一段，路径按 TOML 规范转义），比原来严。
    - 旧版（Python）登记里的 `python.exe` 原来用跑测试的解释器，现在是临时主目录里一个空的 `python.exe`：安装程序认旧版服务器只看参数里的 `dbmcp_server.py`。
    - 本地日期（备份文件名里的 `%Y%m%d`）和事件的本地时间原来用 `time.strftime`/`time.localtime`，现在用 `GetLocalTime` 和它与 UTC 的差，不调安装程序用的 `FileTimeToLocalFileTime`；事件的 UTC 时间、`saxutils.escape`、`os.path.samefile`（换成 canonicalize 后比）、`os.utime`（`File::set_times`）都在测试里手写，不加依赖。
    - 跑程序时 stdout 照原来严格按 UTF-8 解码；stderr 改成宽松解码。原来跑三个 `.cmd` 时根本不看 stderr，cmd.exe 自己的提示是控制台代码页。
  - 负向对照：`TOOL_TIMEOUT_S` 120 改成 121，`install_registers_everywhere_and_uninstall_takes_it_away` 变红（Codex 那段文本不同）；智能应用控制的提示从“状态为 1”改成“至少为 1”，`smart_app_control_state` 变红（状态 2 时也提示了）；还原后 `git diff` 里 `rust/src/installer.rs` 没有改动，两个测试都通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 72 个集成测试（安装程序 19 个），mailbox 46 个，xtask 47 个；三个 Python 各 98 个（少的 17 个就是搬走的安装程序测试），用时 148 秒（上一批 235 秒）。之后 stderr 改成宽松解码，单独重跑安装程序测试 19 个通过，`cargo clippy --package dbmcp --tests` 没有警告。
- 2026-12-17 实测第一批（第 3 项，Blender）：
  - 分批：按实测项逐个改，每批删掉这一项自己的 Python 检查；还有别的 Python 驱动在导入的公共部分，随最后一个导入它的驱动一起删，每批交付时被替换的那一项只剩 Rust。
  - 做了什么：新加 `cargo xtask accept <side> <item>`（`xtask/src/accept/`），第一项 `accept blender 3` 由 `tests/blender/accept_item3.py` 改写成 `xtask/src/accept/blender3.rs`（443 行）。各驱动共用的部分放在 `xtask/src/live/`：`client.rs` 是 `tests/mcp_client.py` 的 `Client`（起 `dbmcp.exe serve`，按 id 收回复、记通知），`blender.rs` 是 `accept_item3.py` 的 `Run`、`Instance`、用户配置快照和正在跑的 Blender，`mod.rs` 放按 Python 规则判断真假和相等的函数、`lean` 的副本、PNG 和 JPEG 的尺寸与像素，还有按 `json.dump(indent=1, ensure_ascii=False)` 格式写 `check.json` 的函数。`accept_item3.py` 从 446 行删到 105 行，只留其他 Python 驱动还在导入的 `blender_exe`、`profile_snapshot`、`blender_pids`、`Instance` 和 `Run`。`item3_scene.py` 的说明和 `acceptance.md` 第 3 项那行改成新命令。`spec_sync` 也扫 `xtask/src/accept/`，`protocol/SPEC.md` 说规则由哪些测试覆盖的那句跟着改。`job::Tree` 标成 `Send`/`Sync`，才能放进几个线程共用的 `Proc`。
  - 对照：55 条检查，名字和顺序都照原样。在 Blender 5.2.6 和 5.3.1 上带窗口跑，再在 5.3 上跑后台模式，55 条全过，用时 70 秒，记录在 `work\blender-runs\item3-20261217-103936`。和最近一次 Python 记录 `item3-20261217-090151` 逐条比过名字、顺序和是否通过，完全相同。结束时的 Blender 列表里多了一个不是本次启动的进程（pid 45216，查看时已经退出），没有碰它。
  - 和原版的出入：
    - 输出和记录里的细节按 JSON 写，Python 版是 `repr`（`True`、`None`、单引号）；检查名不变。
    - 某个阶段中途 panic（相当于 Python 版没接住的异常）时，记一条失败的 “the run ends without an error”，收尾的两条检查照样跑。Python 版也会跑完收尾检查，但没有这一条失败记录，异常是在写完记录后才抛出的。
    - 每个 Blender 放进一个 job 对象，驱动提前结束时连它起的进程一起结束；Python 版只结束 Blender 本身。
    - 不认识的选项直接报用法，退出码 2；Python 版会忽略它们。
    - `lean` 是 `rust/src/content.rs` 里那个函数的副本：那个文件依赖 exe 的其他模块，没法用 `#[path]` 引进来。`tooldefs.tools` 换成用 `#[path]` 引进来的 `catalog`。
  - 负向对照：去掉 S20 “数据名和物体名相同时不给”这条预期，只跑后台阶段，“scene summary as Blender reads it (rules B3 and S20)” 变红（7 条通过、1 条失败）。还原后重新编译。
  - `cargo xtask check`：第一次跑时，本机 Python 上第 46 项的 `test_a_stop_before_the_render_renders_nothing` 用了 2.505 秒，超过 2.5 秒的上限。这次改动没有碰它：单独跑 6 次每次约 1.3 秒，整个 `RenderChildTest` 跑 3 次都通过。重跑整个检查通过：dbmcp 50 个单元测试加 72 个集成测试，mailbox 46 个，xtask 52 个（新增 5 个），三个 Python 各 98 个，用时 163 秒。这个上限在机器忙时偏紧，记作残余风险，没有放宽。
- 2026-12-17 实测第二批（第 4b 项，Blender）：
  - 做了什么：`tests/blender/accept_item4b.py` 改写成 `xtask/src/accept/blender4b.rs`（`cargo xtask accept blender 4b`）。`live/mod.rs` 加了 Python 的 `d.get`、`in`、`sorted()` 的顺序和 `str()`；`Run::guarded` 加了一个参数，收尾时也比系统临时文件夹的 `quit.blend`；第 3 项和第 4b 项的 `--only`、`--versions` 和找不到 Blender 的处理合进 `accept::blender_options`。`accept_item4b.py` 从 721 行删到 138 行，只留其他驱动还在用的部分：`Tester` 的通用方法（check、group、tool、data、py、state、after_undo、refused）、`Run` 的 `__init__` 和 `launch`，以及 `diff`、`close`、`srgb_to_linear`、`stat_or_none`、`SCENE`、`SYSTEM_QUIT`、`STATE`。删的时候按 ast 逐项保留，七个导入它的驱动都还能导入。`item4b_scene.py` 的说明和 `acceptance.md` 第 4b 项那行改成新命令。
  - 对照：102 条检查，名字和顺序都照原样。在 Blender 5.2.6、5.3.1 上带窗口跑，再在 5.3 上跑后台模式，102 条全过，用时 100 秒，记录在 `work\blender-runs\item4b-20261217-110135`。和 Python 记录 `item4b-20261217-090304` 逐条比过，完全相同。
  - 第一次重跑时（`item4b-20261217-105954`）窗口阶段 95 条全过，后台 Blender 却装不上扩展：跑到一半我改了 xtask 的源文件，场景脚本里嵌套的 `cargo xtask build-blender-ext` 于是去重编正在运行的 `xtask.exe`，被拒绝访问。Python 驱动跑的时候 `xtask.exe` 不在运行，所以没有这个问题。这条约束写进了 `acceptance.md`：`accept` 运行期间不改 xtask 的源文件。
  - 和原版的出入：与第一批相同（细节按 JSON 写，panic 记成失败的检查，job 对象，不认识的选项）。另外，组里中途出错时，失败检查的细节是 panic 的文字（如 `Problem: …`、`no "x" in …`），Python 版是 `类型名: 信息`。
  - 负向对照：把预期的 `non_manifold` 去掉 `Wire Thing`，只跑后台阶段，check_scene 的前两条变红（8 条通过、2 条失败），细节里写着 `non_manifold: ["Open Plane"] -> ["Open Plane","Wire Thing"]`。还原后重新编译。
- 2026-12-17 实测第三批（第 46 项，Blender；共用部分拆出）：
  - 做了什么：
    - 各驱动共用的部分从 `blender4b.rs` 拆到 `xtask/src/accept/scene.rs`：`Tester`（check、group、tool、data、py、state、after_undo、refused）、`STATE`、`diff` 等小函数、`watch_presence`、场景脚本路径，再加两个各驱动都要的步骤：`allow_python`（侧栏开关打开 Python）和 `quits`（退出，`quit.blend` 落在运行文件夹里）。第 4b 项自己的检查改成接收 `t: &mut Tester` 的普通函数，后面的驱动照这个写。各驱动的 `window_run` 仍各写各的：邮箱目录名、服务器日志名、收尾的检查各不相同。
    - `tests/blender/accept_item46.py` 改写成 `xtask/src/accept/blender46.rs`（`cargo xtask accept blender 46`），删掉 Python 版，没有别的文件导入它。为它加了 `win::processes`（进程和父进程）、`Client::with_args`（`--test-hooks`）、`Client::send`、`Client::answered`。
    - `protocol/SPEC.md` 的 Blender 一节还写着 `tests/blender/accept_item3.py` 和 `accept_item4b.py`，是第一、二批漏改的，这次改成新命令。
  - 对照：第 46 项 51 条检查，名字和顺序照原样，在 Blender 5.2.6、5.3.1 上各跑一次带窗口和后台，全过，用时 784 秒，记录在 `work\blender-runs\item46-20261217-111246`，和 Python 记录 `item46-20261217-063440` 逐条比过，完全相同。拆分后重跑第 4b 项 102 条全过（`item4b-20261217-111105`），和 Python 记录相同。
  - 和原版的出入：Python 版每次查子进程都启动一个 PowerShell 跑 CIM 查询（约 1 秒），Rust 版每 50 毫秒取一次进程快照。子进程渲染比进程内多出的时间从 1.9–4.1 秒降到 1.4–2.3 秒，取消后停下用的时间从 8.1–10.8 秒变成 7.4–8.7 秒，都在宽限期内。
  - 负向对照：把子进程渲染预期的 PNG 尺寸改成 320×181，只跑 5.3 的后台阶段，“a Cycles render with max_seconds over 50 runs in a child Blender ...” 变红（14 条通过、1 条失败）。还原后重新编译。
- 2026-12-17 实测第四批（第 9a、11、13、29 项，Blender）：
  - 做了什么：`tests/blender/accept_item9a.py`、`accept_item11.py`、`claude_item11.py`、`accept_item13.py`、`accept_item29.py` 改写成 `xtask/src/accept/blender9a.rs`、`blender11.rs`、`blender11claude.rs`、`blender13.rs`、`blender29.rs`（`cargo xtask accept blender 9a|11|11-claude|13|29`），删掉 Python 版，没有别的文件导入它们。长调用的共用部分 `tests/long_call.py` 改写成 `xtask/src/live/long_call.rs`，为此 `Client` 加了 `progress()`；Daz 第 11 项的检查还在用 Python 版，等它改完再删。`--versions` 的解析拆成 `blender_versions()`（第 11、29 项没有 `--only`）。文档：acceptance.md 四行、SPEC.md 两处、`item29_scene.py` 和 `tests/test_blender_ext.py` 里的说明。
  - 对照：Blender 5.2.6、5.3.1，9a 117 条、13 条 42 条、29 条 37 条、11-claude 8 条全过（`item9a-20261217-113403`、`item13-20261217-113907`、`item29-20261217-114026`、`claude-item11-20261217-114109`）。和最近一次完整的 Python 记录（`item9a-20261208-214144`、`item13-20261208-214330`、`item29-20261211-054538`、`claude-item11-20261207-094606`）逐条比过，检查名里的版本号 5.2.5、5.3.0 换成 5.2.6、5.3.1 后完全相同。
  - 第 11 项 27 条：第一次（`item11-20261217-113532`）5.3.1 上 “the presence stayed fresh and said busy during the whole render” 不过：渲染期间 presence 最长 13.1 秒没更新，阈值 7.5 秒，同一次 5.2.6 是 5.15 秒。只跑 5.3 重跑（`item11-20261217-114353`）全过，最长 5.16 秒。判断逻辑和 Python 版相同。第 46 项以后这次 90 秒的渲染走子进程（Blender 日志里有 `Saved copy as "scene.blend"`），而 Python 版最近的记录（12-07）早于第 46 项，所以子进程渲染时偶发的心跳中断是新出现的。记为待查，阈值没有放宽。
  - 负向对照：9a 把 save_file 预期的 `overwritten` 改成 false，只跑 5.3 后台（8 过 1 不过）；13 把后台 keys 的个数改成 [6, 3]（5 过 1 不过）；29 把提示词“已不在监听”改坏，只跑 5.3（17 过 2 不过）；第 11 项的心跳检查在上面第一次实测时自己变红过。11-claude 没做负向对照（要用 Claude 额度），它解析 stream-json 的部分有单元测试。都已还原并重新编译。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查，job 对象）。9a、13 两个文件允许了 clippy 的 `approx_constant`：0.7071、1.5708、0.7854 是 Python 版发送和比对的值，换成常量会改变发出去的数。第 29 项的窗口位置用 `Run::launch` 的 (60, 60, 1100×700)，Python 版是 (80, 80, 1000×650)。
  - 测试改动：`xtask/src/license_headers.rs` 的 `every_source_file_starts_with_the_header` 原先要求列出的文件超过 100 个，用来确认 `git ls-files` 确实列出了仓库文件。这批删掉 5 个 Python 文件后只剩 99 个（`.rs` 不在这项检查里），测试变红。改成要求列表里有四份留在宿主语言里的文件（Blender 扩展和 `src/dbmcp` 的 `__init__.py`、`dbmcp_tools.dsa`、`DbmcpPlugin.cpp`），这样之后每批删 Python 都不会再碰到它。负向对照：把其中一份换成不存在的文件名，测试变红。
- 2026-12-17 实测第五批（第 22 项，Blender）：
  - 做了什么：`tests/blender/accept_item22.py` 改写成 `xtask/src/accept/blender22.rs`（`cargo xtask accept blender 22`），115 条检查的名字和顺序照原样，删掉 Python 版，没有别的文件导入它。整场景的状态照旧由 Blender 写进运行目录的文件再读回（`run_blender_python` 的结果有 20,000 字符上限）；其他会话的 Blender 来去记成 notes，和探测结果一起写进 check.json。文档：acceptance.md 一行、SPEC.md 一处、`item22_scene.py` 的两处说明。
  - 对照：先跑 Rust 版（`item22-20261217-114854`），紧接着在同一份代码上跑 Python 版（`item22-20261217-115102`），Blender 5.2.6、5.3.1 带窗口和 5.3.1 后台，两边都是 115 条全过、3 条 notes（这两版 Blender 没有探测的不可复制修改器类型，相应检查跳过），逐条比过完全相同，record 的键也相同。用时 128 秒和 124 秒。
  - 负向对照：把后台阶段 edit_shader 预期的贴图名改成 tiny2.png，只跑 5.3 后台，“without a window edit_shader patches ...” 变红（20 过 1 不过）。已还原并重新编译。
  - 和原版的出入：notes 里内嵌的 JSON 由 serde_json 写，分隔符和 Python 的 `json.dumps` 不同（逗号和冒号后没有空格），只影响说明文字，不影响判断。
- 2026-12-17 实测第六批（第 5a、5b 项，Blender）：
  - 做了什么：`tests/blender/accept_item5a.py`、`accept_item5b.py` 的驱动改写成 `xtask/src/accept/blender5a.rs`、`blender5b.rs`（`cargo xtask accept blender 5a`、`5b`），5a 到 5d 共用的部分放在 `blender5.rs`（带窗口启动、DBB_MAILBOX 和 DBMCP_BRIDGE_REPO、选项、Tester）；`live/blender.rs` 的 `Run` 加了 `env`，让驱动给之后启动的 Blender 多设几个变量。检查的名字和顺序、发给 Blender 的 Python 代码照原样。两个 Python 文件不能整个删：Python 版 5c、5d 和 `tests/daz/check_item12.py`（以及基于它的 19、25、33、34）还导入它们的 Run、Tester、STATE、SHAPE_AND_POSE、COMPARE 等，所以只删掉 5a、5b 自己的检查和入口，留下共用部分（5a 从 572 行减到 139 行，5b 从 679 行减到 212 行），照第 4b 项的做法，等最后一个导入者改完再删。文档：acceptance.md 两行、SPEC.md 一处、`item5a_scene.py` 和 `accept_item4b.py`、`accept_item5c.py`、`accept_item5d.py` 的说明，`tests/test_blender_ext.py` 两处注释。
  - DazBlenderBridge 的 Python 部分照旧经子进程调用：相机和灯光的合成包（`dbb_format.synth`）、扩展的组装（`tools/build_blender_ext.py`），属于“关键依赖只有别的语言有”。Ferry 正把 `dbb_format` 改成 Rust，对照用它已提交的 `f6c3612`，用 `git archive` 导出到 `work/bridge-f6c3612`，两边都传 `--bridge`，不碰它的工作区。
  - 对照：先 Rust 后 Python，同一份代码，Blender 5.2.6 和 5.3.1。5a 两边 55 条全过（`item5a-20261217-121526`、`121556`），5b 两边 59 条全过（`item5b-20261217-121623`、`121703`），逐条比过完全相同，record.json 的键相同，5b 的 handoff.json 结构相同。用时 5a 32 秒和 28 秒，5b 38 秒和 43 秒。
  - 负向对照：只跑 5.3。5a 把灯光的预期行数改成 6，“set_world false brings the lights ...” 变红（28 过 1 不过）；5b 把烘焙贴图的预期尺寸改成 1024，“bake_detail sends the sculpted bump ...” 变红（30 过 1 不过）。都已还原并重新编译。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
- 2026-12-17 实测第七批（第 5c、5d 项，Blender）：
  - 做了什么：`tests/blender/accept_item5c.py`（234 行）、`accept_item5d.py`（324 行）改写成 `xtask/src/accept/blender5c.rs`、`blender5d.rs`（`cargo xtask accept blender 5c`、`5d`），Python 版删掉。`blender5.rs` 的 `T5` 加了 `carry`（一组检查留给后面几组的值，如 5d 的动画序列）。5d 读姿势预设的部分（原来用 `tests/anim_preset.py`）在 Rust 里重写成 `preset_series`，帧号照 Python 的 `round()` 取偶；`anim_preset.py` 留着给 Daz 侧的 `check_item5d.py`。共用的 Python 再减：`accept_item4b.py` 只剩 `diff`、`stat_or_none`（172 → 31 行），`accept_item5b.py` 只剩 Genesis 9 的名字、`CONSTANTS`、`SHAPE_AND_POSE`（212 → 53 行），`accept_item5a.py` 的 Tester 只留 Daz 侧检查调用的 `tool`、`py`、`state`、`after_undo`（139 → 116 行）；三者都只剩 `tests/daz/check_item12.py`（和基于它的 19、25、33、34）导入。文档：`tests/daz/accept_item5c.py`、`accept_item5d.py`、`check_item5c.py`、`check_item5d.py`、`tests/anim_preset.py` 的说明和两处提示。
  - Daz 侧仍是 Python 驱动（之后一批）：先跑 `tests/daz/accept_item5c.py`（McItem5c，20 条全过，61 秒，`work/daz-runs/item5c-20261217-123355.json`）做出 pkg-anim、pkg-still；Blender 两边跑完后，用 Rust 驱动写的 handoff 跑 `tests/daz/accept_item5d.py`（McItem5d，27 条全过，41 秒，`item5d-20261217-124029.json`），Rust 的 handoff 和 Daz 侧接得上。两次都由驱动删掉了实例目录和注册表键；跑之前和之后都告诉了 Ferry 会话。
  - 对照：先 Rust 后 Python，同一份代码，Blender 5.2.6 和 5.3.1，Bridge 照旧是 `work/bridge-f6c3612`。5c 两边 31 条全过（`item5c-20261217-123518`、`123553`，34 秒和 41 秒），逐条相同，record.json 的键相同。5d 两边都是 29 过 2 不过（`item5d-20261217-123634`、`123700`），逐条相同（失败的两条也一样），record.json 的键和 handoff.json 的结构相同。
  - 5d 那两条失败的原因：第 40 项（`c2e446a`）把服务器消息里参数名的引号从 Python 的 `'frame_start'` 改成 JSON 的 `"frame_start"`（SPEC.md S13），而 5d 上次实测在 12-08，这条检查还按旧写法找，过时了，不是移植引起的。Rust 版改成找服务器现在的整句 `argument "frame_start" must be at least 0`、`argument "frame_end" must be a integer`（比原来的 `'frame_end' must be a` 更严），重跑 31 条全过（`item5d-20261217-123903`，24 秒）。别的实测驱动和检查没有按旧引号找服务器消息的（`test_blender_ext`、`test_daz_tools` 里的单引号是 Python 参照检查器 `tooldefs.check` 自己的写法，和服务器无关）。
  - 负向对照：只跑 5.3。5c 把包里当前帧的预期从 12 改成 13，“the scene takes the package's frame rate ...” 和直接调用 Bridge 导入器那条变红（15 过 2 不过）；5d 把 l_upperarm 第 10 帧的预期从 -40.0 改成 -40.2（容差 0.05），“the preset has a value at every frame ...” 变红，导入那条因共用 5c 的时间轴常量也变红（15 过 2 不过）。都已还原并重新编译。
  - 和原版的出入：与前几批相同；5d 的期望文字按上面改了。
- 2026-12-17 实测第八批（第 2 项，Daz）：
  - 做了什么：`tests/daz/accept_item2.py`（180 行）和 `check_item2.py`（492 行）改写成 `xtask/src/accept/daz2.rs`（`cargo xtask accept daz 2`，运行中的检查是 `accept daz-check 2 <运行目录>`），Daz 各项共用的部分放在 `daz.rs`（装的插件是不是这次编的、插件在 presence 里列的工具、以子进程直接跑本程序的 `daz-run`、运行目录里的 job、pid、信箱、客户端和 check.json）。`daz-run` 加了 `--then-check <项>`：内层用同一个程序跑 Rust 检查，不经 cargo，所以跑的时候不会触发重新编译。检查的名字和顺序照原样，只有找不到 check.json 时那条改名为 “the check (accept daz-check 2) ran”。删掉 `check_item2.py`；`accept_item2.py` 还有 15 个 Python 驱动导入它的 `ROOT`、`BUILT`、`INSTALLED`、`DRIVER`、`digest`，只留这几个（180 → 23 行），等最后一个导入者改完再删。文档：acceptance.md 一行、SPEC.md 两处、`item2_scene.dsa` 两处注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`，装的就是这次编的），五轮各起一次隔离 Daz（McItem2Tools、Raw、Off、Modal、Cursor）。两边都是 76 条全过（`work/daz-runs/item2-20261217-131236.json`、`item2-20261217-131747.json`），每轮逐条相同，每轮的键和 record 的键相同。Rust 版各轮 28、27、32、132、52 秒。modal 一轮两边都碰到 DAZ 自己的欢迎框接着弹出、实例 90 秒后被强制结束（和 12-08 记录的一样，不替用户点），检查照预期报出了它。每次都由驱动删掉了实例目录和注册表键；跑之前告诉了 Ferry 会话。
  - 负向对照：只跑 tools 一轮，把 “summary counts” 的骨骼数预期加 1，这条变红（25 过 1 不过，`item2-20261217-132249.json`），已还原。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）；不认识的选项直接拒绝（原版忽略）。
- 2026-12-17 实测第九批（第 4a、11、13 项，Daz）：
  - 做了什么：`tests/daz/accept_item4a.py`、`accept_item11.py`、`accept_item13.py` 和 `check_item13.py` 改写成 `xtask/src/accept/daz4a.rs`、`daz11.rs`、`daz13.rs`（`cargo xtask accept daz 4a|11|13`，运行中的检查是 `accept daz-check <项>`）。和场景脚本 `item4a_scene.dsa` 往来的部分（cmd/ack 文件、按步骤跑、失败的 must 跳过后面的检查、最后写 stop.json 再等 result.json）和驱动这边共用的部分（写 job、跑 daz-run、并入内层检查、清理检查、写记录）放进 `daz.rs`，第 11、13 项共用一个驱动。检查的名字和顺序照原样。`check_item4a.py`、`check_item11.py` 先留着：第 22 项的 Python 检查继承它们，下一批改第 22 项时一起删。文档：acceptance.md 三行、SPEC.md 两处，`item4a_scene.dsa`、`daz_stub.js`、`accept_item22.py` 各一处注释，`check_item4a.py`、`check_item11.py` 的说明各加一段。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），每项各起一次隔离 Daz（McItem4a、McItem11、McItem13）。六次全过：第 4a 项两边 42 条（`work/daz-runs/item4a-20261217-133638.json`、`item4a-20261217-133917.json`），第 11 项 21 条（`item11-20261217-134148.json`、`item11-20261217-134354.json`，Iray 约 93 秒，心跳最大间隔约 5 秒），第 13 项 30 条（`item13-20261217-134605.json`、`item13-20261217-134643.json`）；三项都是逐条同名、同序、同结果，记录的键相同。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：第 13 项把前臂 YRotate 第二个键的预期从 20 改成 21，只有这一条变红（`item13-20261217-135057.json`，退出码 1），已还原。
  - 和原版的出入：与前几批相同。
- 2026-12-17 实测第十批（第 22 项，Daz）：
  - 做了什么：`tests/daz/accept_item22.py` 和 `check_item22.py` 改写成 `xtask/src/accept/daz22.rs`（`cargo xtask accept daz 22 [--repo-scripts]`，运行中的检查是 `accept daz-check 22`），52 条检查的名字和顺序照原样；同一批删掉只剩它在用的 `check_item4a.py`、`check_item11.py`。`daz.rs` 加了检查的 notes、带准备和收尾的 `run_steps_with`（第 22 项一步失败只记下、接着跑下一步，start、prepare 除外）、扫内容目录改动的 `changed_since`（只读，不跟链接和 junction；文件夹的时间读它自己的）、两个默认内容库和 Daz 进程列表，驱动的记录可带 notes；看 presence 的线程在被看的调用 panic 时也会停（第 11 项也用上）。`accept_item19.py` 自己的 `changed_since`、`daz_pids` 留到第 19 项那批。文档：acceptance.md 一行、SPEC.md 一处，`item22_scene.dsa`、`item4a_scene.dsa` 注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），各起一次隔离 Daz（McItem22）。两边都是 52 条全过（`work/daz-runs/item22-20261217-135815.json`、`item22-20261217-140023.json`），逐条同名、同序、同结果，记录的键相同；选到的三个 dial、默认范围找到的 6 条、内容目录扫描的 156338 个条目、缺失贴图时 presence 的变化都一样。两边都只有一条说明：两个默认内容库根目录自己的修改时间变了（Daz 启动时就会这样，12-08 记过），下面没有新建或改动。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：把 Body 的 Glossy Roughness 预期从 0.3 改成 0.31，只有 set_surface 那一条变红（`item22-20261217-140250.json`，退出码 1），已还原；`changed_since` 的单元测试去掉顶层目录去重后变红。
  - 和原版的出入：与前几批相同；说明里列表的写法是 JSON（原版是 Python 的 repr）。
- 2026-12-17 实测第十一批（第 5a–5d 项，Daz）：
  - 做了什么：`tests/daz/accept_item5a.py`–`accept_item5d.py` 和 `check_item5a.py`–`check_item5d.py` 改写成 `xtask/src/accept/daz5a.rs`–`daz5d.rs`（`cargo xtask accept daz 5a|5b|5c|5d`，运行中的检查是 `accept daz-check 5a` 等），检查的名字和顺序照原样。四项共用的驱动（每个 mode 起一次 Daz，检查名加 mode 前缀，记录按 mode 存）和检查的辅助（看 presence、Bridge 的校验器、指纹对比、读包）在 `daz5a.rs`，载入的辅助（handoff、姿势预设、复制包、一步失败接着跑下一步）在 `daz5b.rs`，5c、5d 复用；读姿势预设和调 Bridge 校验器的代码与 Blender 侧的 `blender5d.rs` 共用（`preset_series` 加了 `shown`，新增 `validate_in`）。`daz.rs` 加了打印并写记录的 `finish_record`，`Driven::finish` 也改用它。删掉 `accept_item5b.py`、`accept_item5c.py`、`accept_item5d.py`、`check_item5c.py`、`check_item5d.py` 和只剩 5d 在用的 `tests/anim_preset.py`；`accept_item5a.py`（`drive`，第 12、24 项用）、`check_item5a.py`（`Check` 等，第 12、19 项用）、`check_item5b.py`（`UNDO`、`lookup`、`pose_values`、`same_path`，第 12、33、34 项用）只删掉自己的入口，等那几项那批再删。文档：acceptance.md 四行、SPEC.md 一处、`item5a_scene.dsa` 注释，Blender 侧四个驱动的提示和注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`）、同一个 Bridge 快照（`work/bridge-f6c3612`），5b、5d 用 Blender 侧今天上午留下的 handoff（`item5b-20261217-121911`、`item5d-20261217-124002`）。5a 两边 65 条全过（main、missing、cameras 三次 Daz；`work/daz-runs/item5a-20261217-142951.json`、`item5a-20261217-143147.json`），5b 42 条（main、missing；`item5b-20261217-143334.json`、`item5b-20261217-143435.json`；12-11 那次 Python 记录只跑了 main，所以和今天的 Python 比），5c 20 条（`item5c-20261217-143540.json`、`item5c-20261217-143623.json`），5d 27 条（`item5d-20261217-143702.json`、`item5d-20261217-143738.json`）。每一对逐条同名、同序、同结果，记录的键相同；5c 的时间轴和带动画的物体，5d 的起始时间轴、取样的 1390 个通道、往返的值和截掉的通道也一样。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：每个模块改坏一条预期（5a cameras 的环境强度 2.5 改 2.6、5b 衣物的内容类型、5c 清单时间轴的当前帧、5d 静态姿势通道数的下限），各起一次 Daz，都只有那一条变红、退出码 1（`item5a-20261217-143900.json`、`item5b-20261217-143925.json`、`item5c-20261217-144006.json`、`item5d-20261217-144045.json`），已还原。
  - 和原版的出入：与前几批相同。Bridge 的校验器是 Ferry 仓库里的 Python 程序（`tools/validate.py`），和 Blender 侧一样用子进程调用。
- 2026-12-17 实测第十二批（第 9b、29d 项，Daz）：
  - 做了什么：`tests/daz/accept_item9b.py`、`check_item9b.py` 改写成 `xtask/src/accept/daz9b.rs`（`cargo xtask accept daz 9b [--repo-scripts]`），`tests/daz/check_item29d.py` 改写成 `daz29d.rs`（`cargo xtask accept daz 29d [--repo-scripts]`），检查的名字和顺序照原样，Python 版删掉。第 29d 项原来没有驱动，直接用 `daz-run --then` 跑检查脚本，记录只在运行目录的 `check.json`；现在和其他项一样有驱动，记录写进 `work/daz-runs/item29d-<time>.json`，驱动多了三条收尾检查（场景脚本把 Iray 设好、真实配置和 DazScriptServer 的设置与令牌未变、实例目录和注册表键已删）。29d 的检查在一步失败后补记一条 “later checks skipped”：原版遇到 Stop（如 `finished` 等不到结果）什么都不记，前面全过时会误报通过。文档：acceptance.md 两行、SPEC.md 一处、两个场景脚本的注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），各起一次隔离 Daz。9b 两边 43 条全过（`work/daz-runs/item9b-20261217-145710.json`、`item9b-20261217-145925.json`），逐条同名、同序、同结果，记录的键相同，37 次工具调用的顺序和参数一样（只差运行目录和每次的确认令牌），导出的 OBJ、FBX 大小相同。（12-09 那次 Python 记录还没有 Tonemapper 的几条，所以和今天的 Python 比。）29d 两边检查脚本的 14 条全过（`item29d-20261217-150140.json`、Python 的 `work/daz-runs/20261217-150309-Item29d/check.json`），逐条一致，记录的键和调用的工具相同；两次停止都在 1 秒内（Rust 0.3、0.4 秒，Python 0.5、0.5 秒）。已装插件从 29d 之后的提交构建，两边都没加 `--repo-scripts`。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：9b 把 FBX 的大小下限从 1 MB 改成 100 MB、29d 把被取消调用的停止时限改成 0 秒，各起一次 Daz，都只有那一条变红、退出码 1（`item9b-20261217-150511.json`、`item29d-20261217-150727.json`），已还原。
  - 和原版的出入：与前几批相同；29d 见上。

### 38. 公开后加 CI（2026-12-16 暂停）

- 2026-12-16 暂停：要公开的仓库，随第 16 项一起等用户要求发布时再定。

- 做法：`.github/workflows/ci.yml`，`windows-latest` 一个 job（公开仓库的标准 runner 不计费；`dbmcp.exe` 只能在 Windows 上编和测），`timeout-minutes: 20`，`permissions: contents: read`，`concurrency` 取消同分支的旧运行；触发：推到 main（`paths-ignore` 文档）、每月 1 日（`cron: '17 3 1 * *'`）、手动。步骤：checkout、`setup-python` 3.13（代替 Blender 自带的 Python）、Rust 缓存、`cargo xtask check --ci`（编 exe、跑 Rust 和 Python 测试；不起 Blender，不编 DAZ 插件：CI 上没有 DAZ SDK）。action 用开工时的最新版（12-11：`actions/checkout` v7.0.1、`actions/setup-python` v7.1.0、`Swatinem/rust-cache` v2.9.3）。
- 验收：本地照同样的步骤跑一遍，一个测试故意失败时 `check --ci` 退出码非 0（负向对照）；推送日推上去后第一次运行通过。

### 第 39–44 项（2026-12-16 起草，同日确认）

- 来由：用户 2026-12-16 在对话里选了本轮做第 33、34 项（第 35 项挪后）和下面的新候选全选；Rust 重构候选选“都换”；随后说“在我要求发布之前，不考虑发布的事”（第 16、38 项和代码签名因此暂停）。见“已答复（2026-12-16）”。调研见 `docs/调研-2026-12.md` 第二十四节。
- 顺序（用户 2026-12-16 选“功能先”，第 35 项“放回 34 之后”）：39 → 33 → 34 → 35 → 40 → 36 → 37 → 41 → 42 → 43 → 44。
  - 39 在前：第 33、34 项的实测直接在 Blender 5.2.6 上跑，不用再重跑一遍。
  - 33、34 在 Rust 重构之前：它们改的是 Blender 扩展和 DAZ 工具脚本（宿主语言，不换），单元测试在留 Python 的 `test_blender_ext`、`test_daz_tools` 里，只有实测驱动里加的几十行检查要等第 37 项再移植一遍；真实环境装的开发版在 Blender 里应用过身材后送回 DAZ 有已知问题（第 16 项的记录），第 33 项做完才能装上修好的版本。
  - 40 在 36、37 之前：它要重录金样，第 37 项的 Rust 测试直接对新金样。
  - 41 在 37 之后：精简时两套测试都在；42、43 在 41 之后：它们把信箱和记录的代码抽成服务器、Blender 扩展、DAZ 插件共用的 Rust 库，在精简过的代码上抽。
- 每项单独一次改动；替换类的（42–44）在同一次改动里删掉旧实现、它的测试和用法（全局约定“编程语言”）。

### 40. 工具结果改用紧凑 JSON

- 现状：工具结果的文字照 Python `json.dumps(value, ensure_ascii=False)` 写，逗号、冒号后带空格；`rust/src/pyjson.rs`（316 行）照 Python 写数字、字符串和报错里的 `repr()`，是第 30 项为了和 Python 版逐字节相同留下的。JSON-RPC 消息和信箱记录本来就是紧凑写法。
- 做法：模型读到的结果文字改成紧凑写法；只为照 Python 写法存在的部分（浮点的 `repr`、`%g`、`repr()`）换成 Rust 的写法，报错文字跟着变的地方同步测试；安装程序写的配置文件照旧缩进。规格里写到结果格式的地方同步。
- 量：改前后拿 `work/` 实测记录里的结果和两段对照会话比字符数；token 用一次 `tools/tool_choice_check.py`（`claude -p`，用 Claude 额度）对照改前后的输入 token。12-16 估的是字符短 6.4%。
- 验收：金样有意重录（提交里说明）；`tools/check.py` 全过；负向对照：结果文字里留一处空格，对照会话报出那一行。
- 和规划的出入（2026-12-17 记，交付时报告）：`tool_choice_check.py` 只把工具定义和请求发给模型，不发工具结果，也不记 token，量不出结果文字的变化。改用同样的 `claude -p`（无工具、无 MCP、临时文件夹）直接发两份结果文字，对比输入 token。一次性脚本，不进仓库。
- 完成（2026-12-17）：
  - 服务器：
    - `pyjson.rs`（341 行）删掉，换成 73 行的 `text.rs`。剩下的是：JSON 引号、确认令牌用的排序键、按字符数的长度和截断。
    - 其余 JSON 都用 serde_json 自己的写法：结果、JSON-RPC 消息和信箱记录都是 `to_string()`，安装程序的文件用 `to_string_pretty()`（`install.json` 从缩进 1 格变成 2 格）。
    - 报错里照 Python `repr()` 写的单引号、`None`、`True`、元组都换成 JSON，比如 `missing argument "pid"`、`must be one of [512,1024]`、TOML 的 `Cannot declare "a" twice`。
    - 分钟数和秒数用 Rust 的 `{}` 写，浮点用 serde_json 的写法（`1e-05` 写成 `0.00001`，`1.5e-07` 写成 `1.5e-7`）。
    - Rust 一共少 292 行。
  - Blender 端：`reply`、`run_blender_python` 的值，以及 `custom_value` 的长度判断都改用紧凑写法。DAZ 端的 `JSON.stringify` 本来就是紧凑的。
  - 测试数据：假应用 `fakeapp.py` 和对照会话里假的应用回复也改紧凑。`parity_session.py` 的 `<token>`、`<version>` 替换规则原来只认带空格的写法，改成两种都认；重录后占位符的个数和原来一样，连录两次结果相同。
  - 规格 S13 写明结果用紧凑 JSON、报错用 JSON 引号；AGENTS.md 那句“金样录自 Python 版”顺手改了（规则文件改动）。
  - 量（数字来自上面那个一次性脚本）：
    - 字符：`work/` 60 份实测记录的 1366 条结果短 6.6%，单份 2.5–10.1%。对照会话 daz 那段的 13 个 JSON 结果块从 4,154 字符变成 3,825，短 7.9%；全部 47 个文字块只短 0.7%，因为大头是一个 40,000 字符的文本块。Blender 那段没有 JSON 结果块。
    - token：Opus 5.5，从上面的结果里取了约 8 万字符的样本，`claude -p` 各发一次。带空格的 45,347 个、紧凑的 42,647 个，少 2,700 个；去掉两边相同的提示约 650 个后，约少 6.0%（同一样本字符少 7.0%）。
  - 测试：
    - 金样重录，提交里说明。
    - `test_server` 四处断言跟着引号改了。
    - Rust 单元测试改成新写法：`catalog` 加了 enum 的报错，`text` 测紧凑、排序键和引号。
    - 新增 `test_blender_ext` 的 `test_results_are_compact_json` 和 `test_pyrun` 的一条断言。
    - 负向对照各自变红：服务器结果里留一个 `, `，对照会话报出 daz 第 111 行；Blender 的 `reply` 或 `pyrun` 改回带空格，对应的新测试失败。
    - `cargo xtask check` 全过。

### 41. Rust 代码精简

- 范围：`rust/src`（12-16 共 7,755 行），重点 `installer.rs`（2,900 行）、`server.rs`（1,399 行）。第 30 项是照 Python 逐段移植的，按 Rust 的写法合并重复、拆过长的函数，照第 18、23 项的做法。
- 验收：行为不变：金样不变（第 40 项之后的）、全部测试照过，不改断言；报告删了多少行；审阅发现的缺陷另列，由用户定修不修。
- 2026-12-17 加（调研第二十五节只读扫的，2026-12-17 确认）：先合并这五处：读配置、解析登记的循环（`installer.rs` 的 `Client::install`、`uninstall`、`registered`）；骨架相同的安装和卸载三对（DAZ、Blender、Claude Code）；安装记录里读字符串数组三遍、“正在运行的 exe 挪到一边”两遍；跨文件重复的小函数（`py_str` 三份、`days_from_civil` 两份，`toml_header`/`toml_path` 和 `toml.rs` 的 `parse_key`）；`server.rs` 里选实例、查忙三处，失败转结果两处。已知的缺陷候选：`truthy` 有两份、含义不一致（`installer.rs` 把空数组、空对象和 0.0 当真，`server.rs` 当假），开工时查清各自的调用处再报给用户定。

### 42. Blender 扩展的信箱模块改成 Rust

- 范围：扩展带的 `src/dbmcp/mailbox.py`、`records.py`（约 710 行）改成 Rust 的 Python 扩展模块（`.pyd`），和服务器共用信箱、记录的 Rust 代码（工作区里一个库 crate）。`pyrun.py` 执行用户的 Python，留着。同一次改动里删掉两个 Python 模块，`test_mailbox`、`test_records` 改成 Rust 测试加经 `.pyd` 的少量测试，`fakeapp.py` 和打包改用 `.pyd`。
- 做法（调研第二十四节）：`.pyd` 直接放在扩展包里，manifest 写 `platforms = ["windows-x64"]`（不用 wheel；`--split-platforms` 只按平台筛 wheel，别的文件都进包）；按稳定 ABI 编（`abi3-py313`，Blender 5.2、5.3 都带 `python3.dll`，以后 Blender 换 Python 小版本也能用）。扩展的 `.py` 和 `.pyd` 互查版本：Windows 上载入的 `.pyd` 卸不掉，更新扩展后旧的留在内存里到 Blender 重启（Blender 自己会先改名、下次启动再删），版本不符时说明要重启 Blender。传进传出都是 UTF-8 字符串或字节，接口只有几个函数。
- 代价：`.pyd` 没签名，开着智能应用控制时 Blender 载不进来（调研：智能应用控制拦的是被载入的模块，宿主签了名也拦；现在纯 Python 的 Blender 端不受影响，本机智能应用控制关着、测不到）：扩展载不进 `.pyd` 时清楚报错，自检报 ✗ 和修法，写进已知问题。扩展变成只给 Windows x64 的平台包。
- 用 PyO3（用户 2026-12-16 选“用 PyO3 0.30.1”，推荐的是手写稳定接口）：只有编 `.pyd` 的 crate 依赖 PyO3 和它带的 crate，`dbmcp.exe` 仍只用三个 crate（`cargo tree` 核对）；开工时先查 PyO3 当前稳定版；`THIRD-PARTY-NOTICES.md` 的 crate 表随 `.pyd` 补上。
- 验收：`cargo xtask check` 全过；Blender 5.2.6、5.3.1 里扩展照常监听，第 3、4b 项实测重跑；更新扩展（新 `.pyd`）不重启时报出要重启；负向对照：信箱规则改坏一处，Rust 测试和 Blender 实测都报出。
- 2026-12-17 加（2026-12-17 确认；用户在对话里选“并进第 37、42 项”）：信箱变成 Rust 以后，假 DAZ/Blender `tests/fakeapp.py`（96 行）也改成 Rust 的测试程序（直接用那个库 crate），同一次改动里删掉；经 `.pyd` 的那几个测试照旧在 Blender 自带的 Python 上跑。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：照 rust-blender-mcp 的做法（`.pyd` 和 `__init__.py` 放一起，`importlib.import_module(".<name>", __package__)`）；后台模式（`bpy.app.background`）不载入 `.pyd`，因为安装程序和自检都开后台 Blender，载入了会让覆盖安装留下被挪开的旧文件，`--command dbmcp` 的无头监听例外（它要用信箱）；`unregister` 停掉 Rust 那边的线程（关掉再启用扩展会再执行模块，但 DLL 和静态数据还在）；和 Ferry 第 29 项的 wheel 各带一份 PyO3，两边只传 str、bytes、dict。
- 2026-12-17 完成：
  - 做了什么：
    - 工作区加两个成员：`mailbox`（库 crate `dbmcp-mailbox`：`records.rs`、`mailbox.rs`、`text.rs` 从 `rust/src` 挪来，新写监听端 `listener.rs`，工具运行时由它的线程写心跳）和 `pyd`（`dbmcp-pyd`，PyO3 0.30.1，`abi3-py313`，编出 `mailbox.pyd`）。`dbmcp.exe` 改用这个库，`cargo tree -p dbmcp` 里没有 PyO3，外部 crate 仍是 `serde_json`、`flate2`、`windows-sys` 和它们的依赖。
    - 删掉 `src/dbmcp/mailbox.py`、`records.py`、`tests/fakeapp.py`、`test_mailbox.py`、`test_records.py`：前两个测试文件的用例改写进 `listener.rs`、`records.rs`（mailbox crate 共 46 个测试）；要经 `.pyd` 才测得到的写成 `tests/test_pyd.py`（9 个：工具的结果和异常、值的转换、忙碌原因、Python 占着时的心跳、构建核对、从 `test_mailbox` 挪来的 `listen.busy()`）。假应用改成 `cargo xtask fakeapp`，`claude-code-check`、`codex-lease-check` 改用它；Python 黑盒测试的假工具挪进 `tests/_support.py`，第 37 项再改。
    - `src/dbmcp/__init__.py` 留下 `ToolError`、`text`、`image` 和载入函数 `load_mailbox()`。`.pyd` 在开始监听时才载入，后台 Blender 只有 `--command dbmcp` 会载入。载不进时分三种说明（被 Windows 拦下、缺文件、要重启 Blender）；载入的构建和扩展里的 `mailbox.build` 不符时也说要重启。原因显示在侧栏 MCP 页，带中文翻译。
    - `build-blender-ext` 编 release 版 `.pyd`（`--debug` 给测试用），写 `mailbox.build`（版本加源码 SHA-256 的前 16 位）；manifest 加 `platforms = ["windows-x64"]`，zip 名不变。`check` 先编 debug 版放到 `src/dbmcp/mailbox.pyd`（git 忽略），已被载入的旧文件先改名挪开。
    - 自检：Blender 扩展的 `mailbox.pyd` 有代码完整性事件 3077 时报 ✗ 和修法（沿用第 29b 项的检查）；“智能应用控制开着”的提示也提到 `mailbox.pyd`。
    - `THIRD-PARTY-NOTICES.md` 补上 `.pyd` 带进来的 13 个 crate（PyO3 的宏和构建脚本用的 crate 也列上）。`release.rs` 从 `dbmcp`、`dbmcp-pyd` 两处起算 crate；许可里用 AND 另加许可的（`unicode-ident` 的 `AND Unicode-3.0`），那份许可文本一起附上。
    - 文档：AGENTS.md（命令表，信箱和 `.pyd` 的规则）、SPEC（参考实现）、《安装与使用》（智能应用控制；在开着的 Blender 里直接更新扩展要重启）。
  - 和规划的出入（交付时报告）：
    - 接口不止“几个函数”：`.pyd` 有 `Listener`、`Call` 两个类，还有服务器那端的 `send`、`wait`、`listeners` 等十几个函数，传的是 str、bytes、dict。服务器那端的函数是给还没改成 Rust 的 Python 黑盒测试和 DAZ 实测驱动用的，第 37 项以后能删多少到时再看。
    - 更新日志没改：发布的事暂停中，已知问题只写进《安装与使用》。
    - 对照会话 `session-daz.txt` 重录了一行：工具返回非法结果时，报错里的值改为按 JSON 加引号（`"../outside.png"`，原来是 Python 的 `'../outside.png'`），和服务器其余报错的写法一致。
    - DAZ 插件 `DbmcpMailbox.h`、`DbmcpMailboxTest.cpp` 的注释还提着 `mailbox.py`、`test_mailbox.py`、`records.py`：改 `daz/plugin` 下的文件会让装着的 DLL 算作过期，留到第 43 项替换信箱核心时一起改。
  - 验收：
    - `cargo xtask check` 通过：Rust 测试 dbmcp 50 个、mailbox 46 个、xtask 42 个；Python 3.15.3 和 Blender 5.2、5.3 的 Python 3.13.13 各 168 个（原来 195 个：删掉 `test_mailbox` 26 个、`test_records` 9 个、`test_spec_sync` 的表格对照 1 个，加 `test_pyd` 9 个）。
    - 第 3 项实测 55 项、第 4b 项实测 102 项全过（Blender 5.2.6、5.3.1，窗口和后台模式；`blender-runs/item3-20261217-090151`、`item4b-20261217-090304`）。
    - 不重启更新：在后台 Blender 5.2、5.3 里先装 A 并监听，再原地装构建不同的 B（另编的 `.pyd`）。Blender 装上了 B 的文件；旧的监听停了，在场文件也删了；重新导入拿到的还是内存里 A 的模块（构建 `7c6e0b84…`），扩展不监听，报“Restart Blender to finish updating DazBlenderMCP”。
    - `build-blender-ext --zip`：Blender 5.3 的 `extension validate`、`build` 通过，zip 名仍是 `dazblender_mcp-0.2.0.zip`。
    - 负向对照：
      - 心跳不写（规则 B2）：Rust 测试 2 个失败；第 4b 项窗口模式（5.3）的“渲染期间在场文件保持新”失败（间隔 8.51 s），其余 48 项通过。
      - 关掉自检的新检查，新加的测试失败；`THIRD-PARTY-NOTICES.md` 没补时，`the_notices_list_the_crates_in_the_exe` 列出缺的 13 个 crate。
    - 没测：智能应用控制拦 `.pyd`（本机关着），自检这项只用样例事件测过。

### 43. DAZ 插件的信箱核心改成 Rust

- 范围：`DbmcpMailbox.cpp`/`.h`（约 480 行）和它的 C++ 测试（约 340 行）改由第 42 项那个 Rust 库编成静态库，经 C 接口链进插件；调 DS6 SDK 的 `DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 留 C++。删掉 C++ 实现和测试，`cargo xtask build-daz-plugin` 先编 Rust 库。
- 做法（调研第二十四节）：静态库只用 Rust 标准库（`windows-sys` 经 `raw-dylib` 链接，在静态库里怎么表现没定论），独占创建标记用标准库的 `create_new`；Rust 默认的动态运行库和插件、Qt 的 `/MD` 一致，不开 `+crt-static`；每个导出函数包 `catch_unwind` 返回错误码（Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，DAZ 没保存的改动就丢了）；系统库清单用 `rustc --print native-static-libs` 取，不写死；跨边界传 UTF-8 指针加长度，谁分配谁释放；CMake 用 `add_custom_command` 调 cargo（不加 Corrosion）。插件本来就没签名，被智能应用控制拦的风险不变。
- 代价：插件构建要同时跑 cargo 和 CMake；Rust 只链 release 版运行库，插件的 Debug 构建要另外处理；和 Ferry 的 `DbbMailbox` 不再是同一份代码，AGENTS.md“照 Bridge 的 `DbbMailbox` 同步”一条改成照规格同步。
- 验收：插件剩下的 C++ 测试和 Rust 测试全过；隔离 DAZ 里第 2 项验收和第 29d 项（中止渲染）重跑；新插件装进真实 DAZ 另问。
- 2026-12-17 记（读 Ferry 的规划）：Ferry 第 28 项同样要把它的 `DbbMailbox`（259 行）改成 Rust 静态库，开工前定 `cxx` 还是纯 `extern "C"`、CMake 怎样调 cargo、CRT 和 panic，并说会把本项目副本怎么跟写成文字问本项目会话。两边谁先开工，就把定下的做法告诉对方；代码仍各自一份（2026-12-05 裁决“各自一份，规则相同”）。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：静态库里带 raw-dylib 的导入能正常链接，只是不加 `/WHOLEARCHIVE`（第二十四节“没定论”的说法更正），所以静态库也可以用 `windows-sys`，按需要定；一个 DLL 只链一个 Rust 静态库（rust-lang/rust #143931）；系统库清单用 `--print native-static-libs` 取后去掉 `msvcrt` 和 `/defaultlib:msvcrt(d)`，运行库交给 C++ 目标（Drawpile、Corrosion 的做法）；纯 Rust 的静态库链进 Debug 构建多半没问题，插件现在只编 Release。

### 44. 安装、自检、卸载的双击入口改由 exe 处理

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

### 第 45、46 项（2026-12-17 起草，同日确认）

- 来由：用户 2026-12-17 在对话里选了本轮做规划里的第 35–44 项（照原顺序）和四个新候选全选（把接口清单发给 Ferry、清理 `work/`、AGENTS.md 精简、Blender 渲染可中止；最后一条起草时建议不做），Rust 重构候选选“并进第 37、42 项”（已写进那两项）。调研见 `docs/调研-2026-12.md` 第二十五节，调研得出的做法也补进了第 35–37、41–44 项（各标“2026-12-17 加”）。
- 顺序（用户 2026-12-17 选“42 挪到 37 前（推荐）”，“已答复（2026-12-17）”）：45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44。
  - 45 在前：收拾不碰代码，腾出的空间和精简过的 AGENTS.md 之后都用得上。
  - 46 紧跟 35：功能先（12-16 用户选的“功能先”），两项都改 Blender 扩展的宿主代码；46 不改 `mailbox.py`，不受“先替换再加功能”的约束。
  - 42 挪到 37 之前（和 12-16 确认的顺序不同）：第 37 项的 Rust 测试要 Rust 的信箱监听端，第 42 项正好做出它；照原顺序要先给第 37 项写一个能按脚本控制的 Python `fakeapp.py`，到第 42 项再删。代价：第 42 项抽出的共用库是从没精简过的代码里抽的，第 41 项再一起精简。

### 45. 收拾：Ferry 接口清单、清理 `work/`、AGENTS.md 精简

- a. 接口清单：12-17 已发给 Ferry 的会话（进了它的消息队列，没确认读到）：本项目 Blender 端直接用的 `dbb_format.schema`（`FORMAT`、`FORMAT_VERSION`、`is_compatible`）、`dbb_format.dson.DsonError`，`exporter`、`clothing`、`importer` 的函数，实测用的 `dbb_format.package`、`synth`、`axes`、`dson.read_dson`、`schema.py` 里的版本行、`tools/validate.py` 和 `tools/build_blender_ext.py`；请它在 R3（第 29 项）、25.2 之前保留这些名字或先发替代用法。不等它回复。
- b. 清理 `work/`（12-17 共 2.04 GB）：
  - 没被引用的（规划、历史、`acceptance.md`、调研写到的名字，加上被写到的记录里指向的，都算引用）：12-17 算出 68 项、约 89 MB，删掉。
  - 被引用的运行目录（约 1.9 GB）留下记录、日志、截图和渲染图，删掉能由验收重新生成的大文件：导出包 `pkg-*`（里面有 DAZ 授权内容的贴图和网格）、Blender 的 `quit.blend` 和 `temp/`、运行时复制进去的扩展和 `__pycache__`。12-17 按扩展名估约 1.5 GB（`.png` 697 MB 里截图和渲染图要分开，执行时按路径分）。
  - 旧的 Ferry 快照 `bridge-235f91a`、`bridge-db27837`（重跑用 `bridge-e410500`），验收时会重建的 `item24-before`、`item24-scripts`：各自先查有没有被引用。
  - 留着：`bridge-e410500`、`dll-backup`、`real-install`。清单先给用户过目，同意后删，删了什么写进 `work/cleanup-20261217.txt`。
- c. AGENTS.md 精简：“Human decisions”里已被后来的裁决取代的原文（2026-12-05 的“Python standard library only … no `mcp` SDK”、2026-12-10 的 “stay Python” 和 “until item 30 lands … the Python rules above apply”）缩成现行的一句，原文留在 git 历史和 `plan-history.md` 的“已答复”；顺带核对其余条目是否还对得上代码。不改规则的意思。
- 验收：b 删后列出删了什么、腾出多少，`git status` 不变（`work/` 不进仓库）；c 报 `(Get-Item AGENTS.md).Length`，AGENTS.md 的 diff 单独列给用户过目，`test_spec_sync`、`test_license_headers` 照过。
- 完成（2026-12-17）：
  - a：清单 12-17 发出。Ferry 同日回复已收到：记进它规划的第 28、29 项（还有 25.2），没列进它 AGENTS.md 公共接口表的名字也补上了。要换其中任何一个，它会先发文字过来，现在什么都不改。它的第 28 项对应本项目的第 43 项，两边谁先开工，谁就把定下的做法告诉对方。
  - b：删前按引用重算一遍，没被引用的仍是 68 项、89 MB；两个旧 Ferry 快照的提交 `235f91a`、`db27837` 都在 Ferry 的 main 上，`item24-*` 由 `accept_item24.py` 每次重建，所以一并删。被引用运行目录里能重生成的共 274 处、1.87 GB：导出包 78 个 1.39 GB，`temp/` 98 个 380 MB（里面全是 `quit.blend` 和自动保存），`user/extensions` 98 个 103 MB。导出包除了 `pkg*`，还包括 Item5a 的 `empty`、Probe9b/9c 的 `exp*`，以及 Blender 端的 `out/*`、`cameras`、`lights`，都是带 `manifest.json` 的交换格式包。清单给用户过目后，用户选“移到回收站（推荐）”。346 处全部移进回收站，没有缺失或失败；`work/` 从 2,084 MB 降到 119 MB，`git status` 不变。清单和结果记在 `work/cleanup-20261217.txt`。
  - c：提交 `19ba16e`，用户看过 diff 后选“提交（推荐）”，AGENTS.md 从 21,873 字节减到 21,096 字节：
    - 12-05 那条去掉了“Python standard library only”，原始脚本默认关挪回八个答复里，删掉两条已经兑现的先后次序（先做哪三个客户端、先 DAZ 后 Blender）。
    - 12-06 撤销那条只留现行结论。
    - 12-07 的“用 Python 绝对路径注册”改成“按绝对路径注册”。
    - 12-10、12-16 改写成已经落地的现状，写明 `pyrun.py` 仍是 Python。
    - 其余条目和代码核对过：写到的路径、安装器的参数和客户端、三个 crate 都对得上。`test_spec_sync`、`test_license_headers` 照过。

### 46. Blender 渲染可中止

- 现状：`render_image`（`blender/dazblender_mcp/render.py`）在主线程里阻塞地 `bpy.ops.render.render()`，Cycles 的时间上限是 `max_seconds`（默认 20，最长 1 小时）；规格 B11 写明 Blender 的渲染没法从外部中止，`.stop` 标记（M17）、`wait_for_job` 的 `cancel` 和 `notifications/cancelled` 只对 DAZ 有效（第 29d 项）。调研第二十五节：同一个 Blender 进程里 Python 停不了正在跑的渲染（模拟 Esc 也不行）；后台进程里任意线程发一次 SIGINT 能让渲染在下一次检查时停下（每个进程只能一次，第二次会结束进程）；`fluid.pause_bake()` 的副作用能在界面模式下停住 `INVOKE_DEFAULT` 的渲染，但依赖一个无关算子、要异步的监听端、作业结束前碰画面会崩，不用。
- 先量：隔离的 Blender 5.2.6、5.3.1 里载入一个经 Ferry 导入的 G9 场景（第 5a 项的包），Cycles、EEVEE 各渲染一张，比本进程渲染和下面的子进程渲染多花的时间（存副本、子进程载入）和峰值内存（两个进程合计）。结果报给用户，由用户定默认：总走子进程、只在长渲染时走（比如 `max_seconds` 大于 50 秒，会转后台任务的那种）、还是做成参数由模型选。
- 做法（子进程）：
  - `render_image` 照现在设好临时设置，`save_as_mainfile(copy=True)` 把场景存进这次请求的结果文件夹，立刻恢复设置；没保存的图像改动子进程看不到，有时在结果里提醒。
  - 起 `bpy.app.binary_path -b <副本> --python-expr <渲染并 save_render>`：载入用户的偏好（GPU 设置和插件；后台模式下本扩展不自己监听），`TEMP`/`TMP` 照 AGENTS.md 只对这个进程改；主线程每 0.1 秒看一次 `<root>/inbox/blender-<pid>/<id>.stop`（用现有的 `mailbox.inbox_path` 算，不改 `mailbox.py`）和子进程状态，心跳线程照常写 presence。
  - 要停时经 stdin 告诉子进程，子进程里一个线程 `signal.raise_signal(SIGINT)`，渲染返回 `CANCELLED`，半成品照样存下，结果写 `stopped: true`（和 DAZ 第 29d 项一致）；宽限 10 秒还没退就结束进程。父进程没了，stdin 断开，子进程随之退出。无头模式（`--command dbmcp`）走同一套。
  - 副本和半成品在结果文件夹里，随服务器清理信箱时删掉（M14）；存副本前查磁盘余量。
  - 规格 B11、M17 和 `render_image`、`wait_for_job` 的说明同步；工具定义预算按待答问题 X。
- 验收：扩展测试（假的子进程）和负向对照（不看 `.stop`、不发 SIGINT、宽限后不结束进程、停下后不存半成品各自变红）；隔离实测（Blender 5.2.6、5.3.1，界面和无头各一次）：一个时间上限 120 秒的 Cycles 渲染，开始约 5 秒后经 `wait_for_job` 的 `cancel` 停，再经 `notifications/cancelled` 停一次：几秒内返回 `stopped`、半成品文件在、之后的工具调用照常、没有留下 Blender 子进程和副本；不停的渲染出图尺寸、相机和本进程渲染一致；量到的开销写进记录。
- 代价：每次渲染多存一份 `.blend`（DAZ 场景可能几百 MB）、子进程重新载入（EEVEE 重编着色器、Cycles 重建 BVH、重读贴图）、两个进程的内存和显存；界面里的 Render Result 不更新（工具本来就返回文件和预览）；子进程载入用户插件可能有副作用。
- 2026-12-17 量过：
  - 条件：后台 Blender 5.2.6、5.3.1，第 5a 项的 G9 包，即 `20261210-223331-Item5a/pkg-mcp`，第 45b 项清理时进了回收站，量前从回收站还原。场景是 7 个网格、约 5 万顶点、24 张贴图，副本 8.2 MB。图 640×360；Cycles 用 CPU、32 采样，EEVEE 用默认设置。
  - 子进程不加 `--factory-startup`，载入临时配置里存下的偏好，两个扩展都载入了，两条路径出的图字节数相同。
  - 量具是一次性脚本 `work/measure-46/`，不进仓库，记录也在那里。
  - 存副本 0.03 秒，子进程启动加载 1.3–3.4 秒。
  - 多花的时间：Cycles 5.2 从 1.96 秒到 4.26 秒，5.3 从 1.88 秒到 4.88 秒；EEVEE 5.2 从 3.00 秒到 7.41 秒，5.3 从 2.33 秒到 5.27 秒。
  - 峰值内存（子进程加父进程）：Cycles 从 1.97 GB 到 2.37 GB（5.2）、从 1.96 GB 到 2.39 GB（5.3）；EEVEE 从 2.81 GB 到 3.31 GB（5.2）、从 3.22 GB 到 3.79 GB（5.3）。多出的就是父进程常驻的那份场景。
  - 没量的：大场景、GPU、界面模式。
- 默认（用户 2026-12-17 选“只在长渲染走子进程（推荐）”）：Cycles 且 `max_seconds` 大于 50 秒才走子进程，也就是会转后台任务、能经 `wait_for_job` 停的那种；其余照旧在本进程。EEVEE 和 Workbench 没有时间上限，仍在本进程，仍停不了，规则 B11 对它们照旧。验收里“不停的渲染和本进程一致”照这个默认核对。
- 偏离（用户 2026-12-17 批准）：宽限从 10 秒改成 45 秒，验收里的“几秒内返回 stopped”改成“宽限内返回”。
  - 起因：动手前先探了 SIGINT 这条路（调研第二十五节记着它没在 Blender 里实测过）。探针是 `work/probe-46/`，不进仓库。条件是后台 Blender、640×360、CPU、关自适应采样、时限 60 秒。
  - 线程里发的 SIGINT 能停下 Cycles，返回 `CANCELLED`，半成品存得下。但要等 Cycles 当前这一批做完才停。
  - 5.3.1：1、3、6、20 秒发出，分别在 30.0、13.4、30.4、30.6 秒停下。5.2.6：3、6 秒发出，在 14.4、14.2 秒停下。也就是从发出到停下最长约 30 秒。
  - 渲染开始前发的 SIGINT 会被渲染自己复位、丢掉（照样渲满 60 秒）；在 `render_pre` 里发则立刻停，没有像素，存不了文件。代码两种时机都处理了。
  - 规划原写的宽限 10 秒，多数时候会在 Cycles 停下之前结束进程，半成品就没了。
  - 用户选“宽限 45 秒，留半成品（推荐）”。没选的：照规划宽限 10 秒（停得快，多半没有半成品）；不发 SIGINT，直接结束进程（永远没有半成品）。
- 完成（2026-12-17）：
  - 代码：
    - `render.py`：Cycles 且 `max_seconds` 大于 50 时设好临时设置，查磁盘余量，把副本存进结果文件夹，立刻恢复设置，再起子进程。主线程每 0.1 秒看一次 `.stop` 标记；到了 `max_seconds` 加 240 秒也会请子进程停。宽限 45 秒，结束后删副本、临时文件夹和标记。结果开头写 `stopped`，`file` 可为 null。
    - 新文件 `renderchild.py`：在子进程里渲染、存图、写记录。收到 stdin 的 `stop` 发一次 SIGINT；渲染前收到的停止改在 `render_pre` 里发，或者干脆不渲染；stdin 断开就退出。
    - Blender 的 `render_image` 加 `_stop`，`wait_for_job` 加 `cancel`（不再标只读）。服务器代码本来就按定义处理，只改了一句注释。
    - 规格 B11、M17、S12、S17 同步。
  - 工具定义预算（待答问题 X）：Blender `tools/list` 从 23,819 到 24,011 字符，模型读到的从 20,236 到 20,427，各 +192，全是 `wait_for_job` 的 `cancel` 和它的说明；`render_image` 的说明没加字。预算按实测提高到 24,015 和 20,430。金样 `session-blender.txt` 重录，只变了 `wait_for_job` 那一行。
  - 扩展测试：`tests/fakerender.py` 是假的子 Blender，照实测仿 SIGINT 处理和分批检查，跑真的 `renderchild.py`。`test_blender_ext.py` 的 `RenderChildTest` 有 8 个测试，负向对照 5 个，各自变红：
    - 不看 `.stop`；
    - 子进程不发 SIGINT；
    - 宽限后不结束进程；
    - 停下后不存半成品；
    - 不在 `render_pre` 里补发。

    目录检查另外核对三件事：50 秒门槛和服务器的 `DETACH_S` 一致，`_stop` 和 `cancel` 都在，宽限大于 30 秒。
  - 隔离实测：`tests/blender/accept_item46.py`，记录在 `work/blender-runs/item46-20261217-063440/`，51 项全过。Blender 5.2.6、5.3.1，界面和无头各一次，用第 4b 项的场景。
    - 不停的子进程渲染和本进程的尺寸、相机、采样一致。字节不同，原因没查。可能的一个原因：这个场景故意放了一张丢了文件、但内存里还有像素的图，子进程只能读盘。第 46 项先量时用的 G9 场景，两条路径出的图字节相同。
    - 场景设置、文件名、未保存状态、最近文件都不变。
    - 多花 1.9–4.1 秒。
    - 开始约 5 秒后经 `wait_for_job` 的 `cancel` 停：8.1–10.8 秒后返回 `stopped`，半成品在。经 `notifications/cancelled` 停：8.2–9.4 秒后 Blender 空闲，半成品在，没有回答。
    - 之后的调用照常；没有留下子进程和副本；用户的 Blender 配置和 `quit.blend` 没动。
  - 没做的：GPU 和大场景下的停止延迟没量。
- 2026-12-17 修测试（第 37 项第七批时发现）：`RenderChildTest` 里三个测试按父进程开始后的固定秒数（0.3–0.8 秒）发停止，假子进程从启动到开始渲染要 0.5 秒到 1 秒多，机器忙时停止落到了别的阶段：“停下后存半成品”在三个 Python 上都失败，同一进程里第二次以后的渲染尤其常见（三次里一次）。“只存完成的渲染”“不发 SIGINT”两个负向对照这时也会因为停在渲染开始前而照样通过，验证不到要验的东西。改法：`fakerender.py` 把进入的阶段（starting、rendering）写进 `FAKE_PHASES` 文件，测试等子进程到了该阶段再计时发停止；耗时上限改成从发出停止算起，和原来的上限等价（停下存半成品 1 秒内、渲染开始时停 2 秒内即宽限前、不停的子进程宽限 1 秒后 2 秒内结束）。对照：启动人为拖慢 1.5 秒时，旧计时存不下半成品，新计时存下（发出停止后 0.14 秒返回）；改后整个类连跑 5 次全过，`cargo xtask check` 通过。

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

## 已答复（2026-12-16，本轮选题）

开工时整理了规划和候选（12-10 以前的“已答复”移到了 `plan-history.md`），用户在对话里选了：

- 规划里的：第 33、34 项和发布准备（第 16 项推送日之前的步骤），第 35 项（batch）挪进 0.4.0（问时的推荐）。没选的：照原顺序全做（含第 35 项）；只做发布准备。
- 新候选（全选）：Blender 5.2.6、升级 Codex 和 Claude Code、工具结果改紧凑 JSON、“发布后：签名、代码精简”。
- Rust 重构候选：“都换（发布后）”：扩展的 `mailbox.py`、`records.py`，DAZ 插件的信箱核心，发布包的三个 `.cmd` 都换成 Rust，改了 2026-12-10 的人类裁决（扩展带的 Python 模块仍是 Python）。没选的：都维持（问时的推荐，理由是没签名的 `.pyd` 会被智能应用控制拦、要加 PyO3、插件的信箱核心和 Ferry 那份不再相同）；只换 DAZ 插件的信箱核心。
- 随后（同日，调研开始之后）：“在我要求发布之前，不考虑发布的事”。所以第 16 项的发布步骤、第 38 项（公开后加 CI）、代码签名都暂停，不再拿 12-20 排别的项；第 35 项挪后和“功能先”的顺序原本都是为了 12-20，重新问（待答问题 AB、AC）。
- 调研后起草第 39–44 项（第 33、34 项加了调研得出的检查），同日问了四件事，用户选：
  - 草稿：“确认（推荐）”。没选的：先不确认。
  - AB 顺序：“功能先（推荐）”：39 → 33 → 34 →（35）→ 40 → 36 → 37 → 41 → 42 → 43 → 44。没选的：“替换先”，39 → 40 → 36 → 37 → 33 → 34 → …，第 33、34 项的实测检查直接写成 Rust，代价是它们晚好几天。
  - AC 第 35 项：“放回 34 之后（推荐）”。没选的：排到第 44 项之后。
  - AD 第 42 项的 `.pyd`：“用 PyO3 0.30.1”。推荐的是手写 CPython 稳定接口（`extern "C"` 加 `raw-dylib` 链 `python3.dll`，不加 crate）；问时写明了 PyO3 要加 `pyo3`、`pyo3-ffi`、`pyo3-macros`（带 `syn`、`quote`、`proc-macro2`、`heck`）、`pyo3-build-config`（带 `target-lexicon`）、`libc`、`once_cell`，改掉 2026-12-10“只用三个 crate”的裁决。这一条只放开编 `.pyd` 的 crate，`dbmcp.exe` 仍是三个（AGENTS.md 人类裁决 2026-12-16）。
- 第 33 项做完后（同日）问了四件事，用户都选了推荐：
  - 第 33 项的验收：“确认（推荐）”：载入身材之后的姿势更新，只拨滑块没应用身材时被拒（原因清楚）、应用身材之后接受，两种都测（第 33 项“和原验收的出入”）。没选的：要求只拨也不被拒（要 Ferry 改它的导入）。
  - 删掉 `Blender 5.2.3-old`：“删（推荐）”，当天删了（第 39 项）。没选的：先留着。
  - 第 33 项的新版装进真实环境：“34 做完一起装（推荐）”，到时再问。没选的：现在就装；本轮不装。
  - 第 36 项的负向对照：“只要求 zipfile 报错（推荐）”（Ferry 2026-12-16 实测：Blender 5.2.6、5.3.1 的 `extension validate` 只读 `blender_manifest.toml`，别的条目 CRC 写错也通过）。没选的：到第 36 项再说。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-16 列的候选用户都选了（第 39–44 项），那一节的原文在 `plan-history.md`。下面是 2026-12-17 整理的：版本在本机查，Ferry 的部分读它的规划和提交，行数用 `git ls-files` 数。

- 规划里待做（已确认）：顺序 35 → 40 → 36 → 37 → 41 → 42 → 43 → 44。
  - 35 batch：先用 `tool_choice_check.py` 量 3–4 个多步任务（`claude -p`，用 Claude 额度），没有可省的就停下报告。
  - 40 工具结果改紧凑 JSON：要重录金样，排在 36、37 之前。
  - 36 构建和驱动脚本改成 `cargo xtask`（`tools/` 里 Python 875 行、PowerShell 350 行）。
  - 37 黑盒测试和实测驱动改成 Rust（约 1.3 万行；每项实测用新驱动重跑，要好几个小时的 DAZ 和 Blender）。
  - 41 Rust 代码精简（`rust/src` 7,755 行）。
  - 42 扩展的 `mailbox.py`、`records.py`（713 行）改成 PyO3 的 `.pyd`；43 DAZ 插件的信箱核心改成 Rust 静态库；44 三个 `.cmd`（43 行）改由 exe 处理。
  - 暂停：第 16、38 项（等用户要求发布）。
- Ferry 那边（它 12-16 确认的顺序 25.1 → 22 → 26 → 27，25.2 等本项目，28、29 在后；25.1 的 `cargo xtask` 和 22 的 Rust 安装器 `ferry-install.exe` 已做完）：
  - 本项目的自检按 Blender 扩展和 DAZ 脚本认 Ferry，不读它的安装记录，它换安装器不影响本项目（12-17 读 `installer.rs`）。
  - 25.2 要删掉它的 `tools/build_blender_ext.py`，本项目的实测在用（见第 36 项的 12-17 记）。它发来替代用法时插在当前项之前改，工作量小。
  - 27（Mixamo、BVH 动画套到 Genesis）做完后，Blender 端可以加一个工具调它：等它做完、看了接口再起草。
  - 28 和本项目第 43 项是同一件事（见第 43 项的 12-17 记）。
  - 29 把 `dbb_format` 做成 PyO3 wheel。本项目 Blender 端直接用它的 `dbb_format.schema`（`FORMAT`、`FORMAT_VERSION`、`is_compatible`）和 `dbb_format.dson.DsonError`，实测还用 `package`、`synth` 和 `tools/validate.py`：它开工前应把这份清单发给它的会话，请它保留这些名字或告知替代。
- 新候选（12-17 列的 b 清理 `work/`、c AGENTS.md 精简、d Blender 渲染可中止和“把接口清单发给 Ferry”用户都选了，成了第 45、46 项）：
  - a. 跟进 Ferry 27 的动画套用（等 Ferry，见上）。
  - e. 实测 Claude Code 的实验性 Code Mode（`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`，只在交互终端里能用，要用户来试）：一段代码能不能先取删除或覆盖的预览令牌、再带令牌确认，而用户看不到预览。能的话要改“预览 + 一次性令牌”的做法（调研第二十五节，没实测）。涉及确认破坏性操作的安全边界。
  - f. MCP Events 扩展（SEP-3415，Beta）：长任务做完时推事件、不用模型轮询 `wait_for_job`。只有 Claude Code 的测试版支持（`CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS=1`，要 2026-07-28 修订版），stdio 上怎么投递没核实；建议等它转正或有第二个客户端支持。
- 依赖（全局约定，12-17 在本机查）：Rust 1.100.1、`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、PyO3 0.30.1、Node 26.15.0、Python 3.15.3、Codex 0.178.0、Claude Code 2.1.351、Blender 5.2.6 和 5.3.1 都是最新，没有要升的。
- Rust 重构候选（全局约定“编程语言”每轮列出）：
  - 已排进规划：`tools/`（第 36 项）；黑盒测试和实测驱动（第 37 项）；扩展的 `mailbox.py`、`records.py`（第 42 项）；插件的信箱核心（第 43 项）；三个 `.cmd`（第 44 项）。
  - 调宿主 API，留原语言（“绝对用不了”的第一种）：Blender 扩展 `blender/`（4,017 行 Python，调 `bpy`）和随它发的 `pyrun.py`（150 行，执行用户的 Python）；DAZ 工具脚本（2,986 行）和实测用的 `.dsa`（1,868 行）；插件里调 DS6 SDK 的 C++（插件共 1,703 行，去掉信箱核心和它的测试约 880 行）；在 Blender 里跑的场景脚本；Node 桩 `daz_stub.js`（1,106 行，代替的是 DAZ Script）；要在 Blender 自带 Python 上跑的扩展测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`）。
  - 第 37 项写了留 Python、但不属于“绝对用不了”的，按全局约定提出来：`test_spec_sync.py`（100 行）、`test_license_headers.py`（94 行）只查文档和文件头，可以改成 Rust 测试，建议并进第 37 项；`fakeapp.py`（96 行）用的是扩展的 `mailbox.py`，第 42 项后信箱已是 Rust，可以改成 Rust 的测试程序，建议并进第 42 项。`test_toml_cases.py`（158 行）用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python（第三种），留着。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
  - 2026-12-16：发布暂停，等用户要求发布时再问。
- AB、AC、AD（2026-12-16）同日答复，见“已答复（2026-12-16，本轮选题）”；S–AA（2026-12-11）的答复 2026-12-17 移到了 `plan-history.md`。
- AE、AF（2026-12-17）同日答复，见“已答复（2026-12-17，本轮选题）”。
