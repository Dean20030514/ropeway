# 规划

> 状态（2026-12-18 第三次整理）：第 1–15、17–34、36、37、39、40、42、45–52、59–63 项完成；第 35 项（batch）2026-12-17 量过后不做。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 55–58 项（两个仓库合成一个）2026-12-18 移到了仓库根目录的规划（[`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)）：第 55 项 12-18 把两个仓库合成了 `DazBlender`（本项目在它的 `mcp\`，剩用户的两步），原第 43 项并进第 57 项，原第 44 项并进第 58 项。12-18 用户选了本轮的任务，据此起草的第 59–64 项和新顺序同日确认（文末“已答复（2026-12-18，本轮选题）”，待答问题 AM、AO、AP）：还没做的顺序 57 → 41 → 64 → 58 → 65 → 53（2026-12-18 再改，见下一段；第 57 项 12-18 只剩信箱部分，等 Ferry 第 32 项；第 41 项 12-18 开工，进展见该项末尾；第 56–58、65 项在根目录的规划里，第 56 项 12-18 由 Ferry 的会话做完，`a20627d`；第 61 项经用户同意提到第 52 项之前做完；第 62 项照 AO 不改代码），第 54 项由用户定时间；根目录第 65 项（候选 p）照 AN 排在第 58 项之后。12-17 及以前各批规划的确认经过在 `plan-history.md` 的各节“已答复”，以后的写在文末；没排进规划的见“下一轮的候选”。
>
> 2026-12-18 再改（用户确认根目录第 66–74 项“合成一个产品”，根目录待答问题 AQ、AR，答“照推荐确认”）：第 41 项第三批变成根目录 68.1，第 57 项的信箱部分、第 58、65 项并进根目录第 69、72、70–71 项，第 53 项由根目录第 74 项替代。还没做的顺序：根目录 66 → 67 → 68.1，等 Ferry 32 → 35.0 → 29.4 的时候做第 64、54 项，再接根目录 68.2 → 74。根目录第 67 项把本规划没做完的项挪进根目录那一份，在那之前本规划照旧管本项目的项。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去；第 28、29、31、32 项和 12-10 以前的“已答复” 2026-12-16 移过去；第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复” 2026-12-17 移过去；第 35、36、40、42、45、46 项，第 37 项第一至十二批的进展，第 35–46 项各批的引言，12-16 的“已答复”和 12-17 上午整理的“下一轮的候选” 2026-12-17 晚移过去。第 37 项的进展、第 47–51 项、第 37 项和第 47–54 项的引言、12-17 的两节“已答复”、12-17 晚的“下一轮的候选”和之前的状态行 2026-12-18 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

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
| 46 | Blender 渲染可中止：Cycles 且 `max_seconds` 大于 50 秒时在子 Blender 里渲染，`.stop` 标记、`wait_for_job` 的 `cancel`、`notifications/cancelled` 经 SIGINT 停下，宽限 45 秒（第 63 项 12-18 改成 55 秒）、留半成品；每张多花 1.9–4.1 秒（`2497bb8`；测试计时后来改成从假子进程的阶段算，`b1ddd1a`、`bd50406`）。 | B11、M17、S12、S17 | `blender-runs/item46-20261217-063440`、`item46-20261217-111246` |

### 第 37、47–51 项（2026-12-17 完成）

原文（做法、进展、对照表、实测记录、和规划的出入）2026-12-18 原样移到了 [`plan-history.md`](plan-history.md) 的“第 37、47–51 项……”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 37 | 对着 exe 的黑盒测试和实测驱动改成 Rust：单元级五批（`20e6fc7`–`7f92cf1`，`rust/tests/*.rs`），实测驱动十六批（`cargo xtask accept <side> <item>`，`0cc5fcb`–`2865755`）；每批和 Python 版的记录逐条比过、有负向对照，并删掉对应的 Python。`tests/` 里剩宿主语言的部分（`test_daz_tools.py` 由第 52 项在 12-18 改成 `rust/tests/daz_tools.rs`）。 | — | 各批的记录见历史 |
| 47 | Codex 0.179.0、Claude Code 2.1.352；租约检查 6 项、两边的 `claude-code-check` 通过。 | — | `codex-lease-20261217-154936` |
| 48 | 文件头检查扩到 `.rs`，改编的写法也认 “Adapted from Ferry's”、跨行和小写；补了 3 个文件的注释（`33193c5`）。 | — | 单元测试和负向对照 |
| 49 | Blender 实测收尾：别的会话的 Blender 来去只记 note，检查改成“本次启动的（含渲染子进程）都已退出”（`faba842`）。 | — | `blender-runs/item4b-20261217-155732` |
| 50 | 子进程渲染时的心跳：加 `DBMCP_PRESENCE_LOG` 诊断（`5e1515e`），20 次渲染没复现 13.1 秒，Blender 写的间隔都在 5.2 秒内；第 11 项的检查改按 presence 自己的 `updated` 判断（用户批准的验收口径偏离，`3bd0718`）。当初的原因没查清。 | B2 | `blender-runs/item11-20261217-163500` 等五次 |
| 51 | Blender 工具 `apply_motion`：用 Ferry 的 `motion` 把 BVH、FBX 套到 Ferry 导入的人物上，一步撤销，可只 `preview`；Blender 预算 25,250、21,530（`e0af107`）。FBX、Rigify 控制骨架上的转移没实测。 | B22 | `blender-runs/item51-20261217-171707`、`daz-runs/item51-20261217-171931.json` |

### 第 41、43、44、52–54 项（已确认，还没做）

- 来由：第 41、43、44 项 2026-12-16 起草并确认，2026-12-17 补进调研得出的做法；第 52–54 项和第 41 项的扩大 2026-12-17 晚起草、同晚确认（各批引言的原文在 `plan-history.md`）。第 43、44 项 2026-12-17 晚分别并进根目录规划的第 57、58 项，下面留着它们的做法和调研，开工时照那两项做。
- 每项单独一次改动；替换类的在同一次改动里删掉旧实现、它的测试和用法（全局约定“编程语言”）。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：第 51 项后是 `tools/list` DAZ ≤ 20,550、Blender ≤ 25,250 字符，模型读到的 ≤ 17,100、≤ 21,530（`rust/tests/tool_definitions.rs`）。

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
- 2026-12-18 加（调研第二十七节，草稿，待确认）：
  - 排在根目录规划的第 56、57 项之后：第 56 项改 xtask 的包名和输出路径，第 57 项把 SHA-256、zip、Windows 辅助、daz-run 挪进共用的 crate，精简的是挪完以后的代码。
  - 重复代码只用 `npx --yes jscpd@5.4.4`（Windows 二进制约 9.3 MB，下载前问；`--format rust --mode weak --ignore-identifiers --max-gap-lines 2 --similarity 0.8`，报告写进会话的临时文件夹），不再用 cargo-dupes（2 月以后没更新，有把不同代码报成完全相同的缺陷，还要编译）。另用 Clippy 一次性开几条检查（`CLIPPY_CONF_DIR` 指向临时文件夹，不改仓库的配置；Clippy 要编译，算重任务）。
  - 预扫得到的（12-18）：Blender 驱动的 `window_run` 7 份、`background_phase` 5 份，`run.ready(&inst, 120.0)` 15 处、`Client::new(&root` 16 处；`py_literal` 2 份、`same_path`、`same_file` 各 4 份、`days_from_civil` 3 份；`truthy` 6 份，安装程序那份和其余五份含义不同。上面 12-17 写的 `py_str` 三份现在只剩一份；`xtask/src` 现在 60 个文件 23,604 行。
- 进展（2026-12-18，开工时用户答了两件，见文末“已答复（2026-12-18，第 41 项开工）”）：
  - 扫描：`npx --yes jscpd@5.4.4 --format rust --mode weak --ignore-identifiers --max-gap-lines 2 --similarity 0.8`，扫 `rust/src`、`mailbox/src`、`xtask/src`、`pyd/src` 和根目录的 `crates\`（72 个文件 35,999 行），找到 197 处重复、1,670 行（4.64%），报告在会话的临时文件夹，不进仓库。大头在 `xtask/src/accept` 的实测驱动；`rust/src`、`mailbox/src` 里只有零星几处。
  - 第一批（服务器、安装程序、信箱 crate）：
    - `truthy` 6 份合成 `mailbox/src/text.rs` 一份，照 Python 的含义（用户定的；安装程序那份原来把空数组、空对象和 0.0 当真，调用处只读 Blender 探测脚本给的 `True`/`False`，行为实际不变）；`xtask` 的 `live` 和黑盒测试的 `common` 转引它。
    - 规则 S20 的 `lean` 两份（`rust/src/content.rs`、`xtask/src/live/mod.rs`，后者原来因为用不了服务器的模块才另写一份）合成 `text.rs` 一份，测试用例并在一起。
    - 安装程序的日期换算改用信箱 crate 那份（`mailbox::civil`、`days_from_civil`）；黑盒测试 `rust/tests/installer.rs` 里那份照旧留着：它是算期望值的独立参照。
    - 安装程序：读安装记录里的列表三处合成 `listed`；`Client` 读配置文件里的登记三处合成 `servers_in`；DAZ 插件装、卸时“没权限就弹 UAC”合成 `as_admin`；Blender 扩展的装、卸命令合成 `blender_extension`。
    - 服务器：选实例两处（本 app 的 `instance`、另一个 app 的 `peer`）合成 `pick`，查忙和查工具合成 `ready`；`send_to_blender`/`send_to_daz` 两步的失败合成 `failed`（工具报错和 isError 的结果原来就以同一段文字到模型那里）。
    - 没合并的：`listener.rs` 的重复都是测试开头的两行，合并省不了几行，还要动规则测试；`win::civil` 和信箱 crate 的 `civil` 各一份（信箱 crate 也编进 `mailbox.pyd`，不为这十几行加依赖）。
    - 行数：改到的 9 个文件非空行 7,550 → 7,438（净删 112 行）；`rust/src` 6,100 → 5,980 行，`xtask/src` 22,342 → 22,256 行，`mailbox/src` 2,483 → 2,596 行（多的是挪进来的两个函数和测试）。
    - 检查：
      - `cargo xtask check` 全过：Rust 349 条（原 347 条：挪走 1 条重复的 `lean` 测试，新加 3 条），Python 三种各 60 条；金样（`parity`）不变。
      - 负向对照：把合并出的 7 处各改坏一处，5 处有测试变红。`listed` 原来没有测试，补了一条，补后改坏也变红。
      - `blender_extension` 拼的命令行原来就没有自动测试（安装程序的测试里 Blender 只是个空文件）。一次性核对：编一个记录参数的替身 `blender.exe`，在临时目录里装、卸各一次，收到的参数和改前的写法逐项相同；改坏它（去掉 `--background`）时核对也能看出来。
  - 第二批（12-18，提交见 git log）：
    - 拆过长的函数：`server.rs` 的 `call_app`（115 行）拆出选目标实例的 `target` 和隔一阵清理一次信箱的 `sweep_now_and_then`。其余超过 60 行的（`installer.rs` 的 `main` 是一路往下的参数解析，`toml.rs` 是照 `tomllib` 移植的解析器）不拆。
    - `xtask`：读 `Cargo.toml` 版本号的三份（`fakeapp`、`pyd`、`release`）合成 `release::crate_version`；`license_headers` 读文件再查头的循环两份合成 `problems`。
    - 规划 12-17 点名、第一批没合的：Claude Code 的装、卸不是同一个骨架（装时不看 `claude mcp remove` 的退出码，装完统一核对），合了就改了行为；`toml_header`/`toml_path` 照的是 Python 安装程序的正则逐行扫，`toml.rs` 的 `parse_key` 照的是 `tomllib`，两者对带转义的键结果不同，也不合；“正在运行的 exe 挪到一边”早已是一个 `aside`。
    - 补的测试：服务器发送前清理信箱（规则 M14，“至多每分钟一次”的两半原来都没有服务器这一层的测试，改坏任一半都变红）；`problems` 报出每个坏文件和读不了的文件（原来的循环改成什么都不报也照样全绿）。
    - 检查：`cargo xtask check` 全过，Rust 351 条、Python 三种各 60 条，金样不变；4 处负向对照都变红。
    - 行数：6 个文件 +81/−50，多的是两条测试和拆出来的两个函数的文档；生产代码本身持平。
  - 剩下的是实测驱动的共用骨架（第三批）：jscpd 扫出驱动之间 149 处重复、1,363 行，最大一处 37 行，多数 8–20 行，散在约 25 个驱动里；合并后按规划要逐项重跑实测。
  - 第三批 12-18 问过，用户答“做，但是现在先不做，我累了，想休息了”（见文末“已答复（2026-12-18，第 41 项第三批）”）：下次开工先做它，开工时先问范围（问时给的做法写在那一节），再告诉 bridge 那边要占用 Daz 和 Blender。第 41 项做完之前不开始第 64 项。
  - 2026-12-18 起（用户确认根目录第 66–74 项，根目录待答问题 AQ）：第三批变成根目录第 68.1 项，只动 `xtask`，不用等别的项；开工时照旧先问范围。根目录 68.2 把两个 xtask 合成一个时连同它一起挪。第 64 项排在 68.1 之后。

### 43. DAZ 插件的信箱核心改成 Rust（2026-12-17 晚并进根目录规划的第 57 项）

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

### 44. 安装、自检、卸载的双击入口改由 exe 处理（2026-12-17 晚并进根目录规划的第 58 项）

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

### 第 52–54 项（2026-12-17 晚起草，同晚确认）

来由和当时的顺序（第 47–51 项 12-17 做完）原样移到了 `plan-history.md`。第 52 项原定接在根目录规划的第 56 项之后，2026-12-18 提到第 56 项之前（不碰 Cargo 文件，待答问题 AM，同日确认）；第 53 项在第 58 项之后（待答问题 AH）；第 54 项由用户定时间。

### 52. `test_daz_tools.py` 改成 Rust 测试（Rust 重构候选，排在第 37 项之后）

- 范围：`tests/test_daz_tools.py`（2,066 行）经 Node 跑 DAZ 工具脚本（`dbmcp_tools.dsa`，代替 DAZ 的是 `daz_stub.js`）、对照结果。改成 Rust 测试，起 `node` 跑同一个桩和脚本，删掉 Python 版；没有 `node` 时照旧跳过。参数检查的参照：Rust 版直接用服务器的 `catalog`（`#[path]` 引进来），`tooldefs.py` 留给 `test_blender_ext`。
- 验收：测试和断言一一对应（对照表写进进展），不删、不放宽；负向对照照 Python 版当时的各改一处变红；`cargo xtask check` 全过。
- 2026-12-18 加（调研第二十七节）：Python 版 `DazScriptTest` 37 个（没有 node 时跳过）、`CatalogTest` 3 个，621 个断言；每次调用写 `case.json`，`node daz_stub.js dbmcp_tools.dsa case.json`，60 秒限时，要求退出码 0、stdout 是一个 JSON。
  - Rust 版一个 Python 方法对一个 `#[test]`；没有 node 时打印一句后提前返回（libtest 没有运行时跳过）；限时照 `xtask/src/util.rs` 的 `run_fed`；`catalog` 照 `xtask/src/main.rs` 用 `#[path]` 引进来。
  - 对照表里要写明的出入：catalog 的报错里参数名用双引号、`tooldefs.py` 用单引号（3 条预期文字）；Python 里 `2 == 2.0`、serde_json 里不等，数值一律按 `as_f64` 比（7 处）；没有正则 crate，10 处正则改成手写判断（不用 `catalog::search`：它对编不出的模式返回真）；stdout 按 UTF-8 解码。
  - 不碰 Cargo 文件，排在根目录规划的第 56 项（Ferry 的会话做）之前。
- 2026-12-18 完成：
  - `tests/test_daz_tools.py`（2,066 行，不算空行，下同）改成 `rust/tests/daz_tools.rs`（2,902 行），Python 版删掉；`tooldefs.py` 去掉只有它用的 `DAZ_ENV_MODES`。Rust 版用服务器的 `catalog`（`#[path]` 引进来，它自带的 3 个单元测试也编进这个测试程序，共 43 个）。改了指向旧文件的地方：`AGENTS.md`（第 59 项那句现在说的是 Rust 版）、`SPEC.md` 的 D19、`daz_stub.js`、`xtask/src/accept/daz5d.rs` 的注释。
  - 对照表：40 个测试同名一一对应（Python 的方法名就是 Rust 的函数名）；断言 622 条一一对应：测试体里 618 条，每个测试的条数相同（脚本按测试逐个数过，写法不同的两处 `assertAlmostEqual` → `assert_almost_equal`、`keys.get("Still")` → `check(&keys["Still"], …)` 逐条看过），辅助函数 `run_tool`/`ok`/`text`/`error` 里 4 条（规划写的 621 没算 Python 的那一处裸 `assert`）。点名的规则 26 条、52 处，两边相同。
  - 和 Python 版的出入（都不放宽）：目录的参数检查报错里参数名用双引号（`check_arguments` 的预期文字）；数值按值比，两个整数直接比、否则按 `f64`，布尔不等于数（Python 里 `True == 1`）；正则改成手写判断（时间戳、16 位十六进制、`DbmcpPlugin.cpp` 里工具名的解析）；`assertAlmostEqual` 照样把差值舍到 7 位小数，差值恰好是 0.5e-7 时 Rust 的 `round` 判不等、Python 的 `round`（四舍六入五成双）判相等，只会更严；`subTest` 改成循环，第一处失败就停；`case.json` 写成紧凑的 UTF-8（桩用 `JSON.parse` 读，和原来等价）；只在 `PATH` 里找 `node.exe`（Python 的 `shutil.which` 还认 `PATHEXT`）。原来就有的空检查照原样留着：`set_environment` 的模式列表和 `render_image` 的 `max_seconds` 上限是和同一份 JSON 里读出的值比（Python 版比的 `tooldefs` 常量也是从那份 JSON 读的）。
  - 测试：`cargo test --package dbmcp --test daz_tools` 43 个全过（5.6 秒），没有警告；`PATH` 去掉 Node 后 37 个脚本测试都说“跳过”、3 个目录测试和 3 个单元测试照跑。负向对照 9 处（关掉原始脚本开关、相机排到灯光前、先按标签再按名字找节点、出错时不撤销、不查全黑帧、时间轴不恢复播放范围、载入种类去掉 `shape`、目录里 `max_size` 上限 1568 → 1567、插件的工具名单少 `frame_camera`），每处在 Python 版和 Rust 版上各跑一遍：都变红，变红的测试两边完全相同（共 18 个测试次）；改前基线两边全绿。删掉 Python 版后 `cargo xtask check` 全过：Rust 测试都过，Python 本机 3.15.3、Blender 5.2、5.3 的 3.13.13 各 59 条（少了这 40 条），Blender 的两种各跳过原有的 TOML 1.0 一条；第 59 项留着没跑的这次检查也就跑过了。

### 53. 真实环境更新到当前 main（候选 k；不是发布）

- 2026-12-18 起（根目录 AQ）：由根目录第 74 项（真实环境换成合并后的产品）替代，不再单独做。在那之前要更新真实环境的话，照下面的装法，每次在对话里问。

- 做法：照 12-16 的装法：`build-daz-plugin`、`build-blender-ext --zip`、`cargo build --release` 的产物放进 `work\real-install\<日期>-<提交>\`（只有安装程序要的 exe、`blender\`、`daz\`），装前备份，在包外运行 `dbmcp.exe install --yes --skip clients,daz`，插件另由 UAC 复制（复制前后告诉 Ferry 的会话）；包外自检。每次装都先在对话里问。
- 时机（待答问题 AH）：建议第 44 项之后装一次，含第 43 项的新插件。另一种：现在先装服务器和扩展（插件仍是 `CAE1FCAD`，不用动），第 43 项之后再装插件。第 44 项并进第 58 项之后，就是第 58 项之后（根目录规划的顺序）。
- 验收：包外自检“没有发现问题”；AI 客户端里两边 `get_app_info` 通；Ferry 在 DAZ 和两个 Blender 里都在。
- 代价：开着的 Blender 要重启才用上新扩展（`mailbox.pyd`）；开着的 AI 客户端重开才用上新服务器；智能应用控制开着时 `.pyd` 载不进（本机关着）。

### 54. 实测 Code Mode 能不能绕过预览（候选 e）

- 2026-12-18（根目录 AQ）：照旧由用户定时间；根目录建议放在等 Ferry 32、35.0、29.4 的那段时间里。

- 现状：删除、覆盖、`set_modifiers` 的应用先回预览和一次性令牌，模型再带令牌调用一次才执行（S16）。调研（第二十六节）：Code Mode 里每个内层调用照常按工具名过 `deny`/`ask` 规则和 PreToolUse 钩子，会询问的模式下每个内层调用都问；auto 模式下分类器审整段代码、看不到运行时算出的值，所以一段代码可以先取预览、再带令牌确认，中间没人看预览。设置文件里的 `ask`/`deny` 规则只认 MCP 工具名、不认参数（带括号的 `mcp__` 规则被跳过），分不出预览和确认。文档里有两条可能的出路，都没写在 Code Mode 里是否生效：工具定义带 `_meta["anthropic/requiresUserInteraction"]: true` 时 Claude Code 每次调用都弹确认（auto、bypass 也弹，`-p` 里直接拒绝）；Claude Code 在终端和桌面版的 Code 页支持 MCP elicitation（表单和 URL 两种，`-p` 里服务器的请求被取消），服务器可以直接问用户，不经模型。
- 做法：
  1. 备材料：临时配置（工作目录外的临时文件）只连本服务器和假 DAZ（`cargo xtask fakeapp`），提示词让模型删一个节点；用户在自己的终端里用 `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 claude --mcp-config <临时文件>` 分别在默认模式和 auto 模式下跑，对话记录存下。
  2. 同一份材料再各跑一次两种对照（只在临时的测试服务器上，不改正式的工具定义）：要令牌的工具带 `requiresUserInteraction`；确认改由服务器发 elicitation 表单问用户。看哪种在 Code Mode 里真的拦得住。
  3. 看预览和确认是不是在同一段代码里、用户有没有看到预览，结论写进本项；能绕过的话，按第 2 步的结果另起草修法给用户定（只有 Claude Code 认的写法，别的客户端照旧用令牌）。
- 验收：两种模式、三种写法的记录和结论；正式代码不改。
- 2026-12-18 加（调研第二十七节）：上面“现状”写的两条出路，第一条本项目早就用了：要令牌的工具都带 `_meta["anthropic/requiresUserInteraction"]: true`，只有 `set_modifiers` 没带（它只有 apply 要令牌；12-18 核对 `protocol/tools-*.json`）。Code Mode 的文档（12-18）写 auto、bypass 模式下这类调用照样弹确认，2.1.329 的更新日志也说脚本会等 MCP 表单和总要询问的确认。所以实测要看的变成：确认框给用户看的是参数还是预览的内容；`set_modifiers` 的 apply 在 auto 模式下会不会不问就执行；Claude Code 2.1.352 起设置里的 `ask` 规则能按一个参数写（如 `mcp__blender__set_modifiers(confirm:*)`），实测它是否只在带令牌的那次询问。第 2 步的 `requiresUserInteraction` 对照因此不用另做，改成实测这条按参数的 `ask` 规则；elicitation 那种照旧。

### 第 59–64 项（2026-12-18 起草，同日确认）

- 来由：用户 2026-12-18 在对话里选了本轮做规划里的第 56、52、57、41、58、53、54 项和候选 q、r、o、n、m、f、p（都是全选，见“已答复（2026-12-18，本轮选题）”）。调研见 `docs/调研-2026-12.md` 第二十七节。r、q、o、n、m、f 起草成第 59–64 项；p 改的是两边的产品，起草成根目录规划的第 65 项。
- 第 56 项由 Ferry 的会话做（用户在它那边选的，它 12-18 转达），排在它的第 31、34 项之后；它提交之前本项目不动 `Cargo.toml`、`.cargo`、xtask 的包名。本项目先把锁文件里的 indexmap、zlib-rs 升到和它一样（`6008e22`，全局约定的小版本升级）。
  - 12-18 做完（`a20627d`，记录在根目录规划第 56 项）：构建目录 `..\target`，发布用 `--profile mcp-release`，xtask 改名 `mcp-xtask`，测试按包列出；本项目的命令和 AGENTS.md 由它一起改了。本会话随后在新布局上跑 `cargo xtask check`：全过，Rust 339 条（xtask 127），Python 三种各 60 条，和它报的相同。旧的 `build\rust` 它挪成了 `build\rust.old56`（3.0 GB）；12-18 用户答“移到回收站”，已移。
- 顺序（待答问题 AM；根目录第 65 项按 AN 插在 58 之后；61 提到 52 之前，见第 61 项）：59 → 60 → 61 → 52 → 62 → 63 →（等第 56 项提交）→ 57 → 41 → 64 → 58 → 65 → 53；第 54 项由用户定时间（材料随时可备）。
  - 59、60 只动文档和忽略的文件；52、61、62、63 不碰 Cargo 文件，在第 56 项之前做。第 52 项因此从原来的“第 56 项之后”提前到它之前。
  - 57、41 大改 xtask，等第 56 项提交；41 在 57 之后，精简的是挪完以后的代码。
  - 64 写在精简过的 `server.rs` 上，放在 41 之后；58、53 照原顺序。

### 59. AGENTS.md 去重、去旧（候选 r）

- 现状：本文件 22,915 字节，加根目录的 5,380 共 28,295（上限 30,000）。和根目录重复的：“Repository conventions”的语言、提交说明、换行三条，安全一节的“没有远端”。过时的：`DbmcpMailbox` 那条的 “plan item 43 replaces it”（第 43 项并进了根目录第 57 项）；2026-12-16 裁决末尾的 “Until each item lands … Item 42 landed on 2026-12-17”（第 43、44 项并进第 57、58 项）；`blender-run` 后面的 “its `tools/blender_run.py` until its commit `79b920e`”。命令表里的 `cargo test --workspace` 留给第 56 项改。
- 做法：重复的删掉（本文件开头已写明根目录的规则同样适用）；过时的改成现状；人类裁决的原文留着，只在后面注明后来的变化。只动 AGENTS.md。
- 验收：报告前后字节数，根目录加本文件 ≤ 30,000；`cargo xtask check` 照过。
- 2026-12-18 完成：本文件 22,915 → 22,478 字节，加根目录的 5,380 共 27,858。删了和根目录重复的：“Repository conventions”的三条（改成一句指向根目录，只留本项目多出的：给中文用户的工具消息用中文，规格、工具名和说明用英文；“Sibling repositories”里还引用这一节）、安全一节的“没有远端”、“Blender and Daz live checks are heavy …”一句。改成现状的：`DbmcpMailbox` 由根目录第 57 项取代；2026-12-16 裁决后注明第 43、44 项并进根目录第 57、58 项（裁决原文不动），它引的“已答复（2026-12-16）”在 `plan-history.md`；`blender-run` 后删了旧的 `tools/blender_run.py` 说明；插件“will load”改成“loads”；按需阅读索引里 `plan-history.md` 的范围改成第 1–37、39、40、42、45–51 项和到 12-17 的答复。命令表的 `cargo test --workspace` 留给第 56 项（第 56 项改成按包列出，`a20627d`）。`cargo xtask check` 不读 AGENTS.md，和第 52 项的改动一起跑（本项单独跑要一次原生构建，Ferry 的会话正在跑 DAZ）。

### 60. 清理 `work/`（候选 q）

- 现状：5.27 GB（第 45 项 12-17 清完是 119 MB）：DAZ 运行 3.7 GB（第 24 项每次约 246 MB、第 19 项约 200 MB、第 5a 项约 116 MB 等）、Blender 运行 845 MB、Ferry 快照 `bridge-ec36b75`、`bridge-1559cab` 共 613 MB（合并后实测直接用 `..\bridge`，用不着快照）。
- 做法：照第 45 项的三类列清单 `work/cleanup-20261218.txt`：A 规划、历史、`acceptance.md`、调研和被引用的记录都没提到的；B 被引用的运行里能重建的（导出包、Blender 的 `temp/`、复制进去的扩展）；C 用不着的 Ferry 快照（`git archive` 能重建）。`dll-backup`、`real-install` 和所有记录、日志、截图、渲染图留着。清单给用户看过再移进回收站，不永久删除。
- 验收：清单里的都移走、没有失败；规划、历史、`acceptance.md` 引用的路径都还在（脚本核对）；报告前后大小。
- 2026-12-18 完成：一次性脚本按上面三类算出清单 `work/cleanup-20261218.txt`：A 35 处 284 MB（没被引用的运行，多是 12-17 重跑留下的；“被引用”包括被引用的记录里写到的运行目录，清理清单本身不算记录），B 340 处 4,052 MB（导出包 152 处 2,706 MB，Blender 的 `temp/` 94 处 1,118 MB、里面是 `quit.blend` 和自动保存，复制进去的扩展 94 处 228 MB），C 6 处 619 MB（Ferry 快照 `bridge-1559cab`、`bridge-ec36b75`、`bridge-f6c3612` 和它们的日志，提交都在本仓库；`item24-before`、`item24-scripts`）。和做法不同的两处：`bridge-e410500`（4 MB，Ferry 0.4.0，和真实环境装的同版，本文件“仍然成立的”一条点了名）留着；第 46 项的运行和 `measure-46`、`probe-46` 整份留给第 63 项。文档（两边的规划、历史、`acceptance.md`、调研、`bridge/docs`）点名的 190 处 `work` 路径里，落在清单里的只有 C 类那 5 处（能重建）。用户看过清单后选“移到回收站（推荐）”：381 处全部移进回收站，没有缺失或失败，`work/` 从 5,268 MB 降到 313 MB；`git status` 不变（`work/` 不进仓库）。

### 61. `mailbox.pyd` 只留扩展用的（候选 o）

- 现状：`pyd/src/lib.rs`（487 行）导出 14 个函数、2 个类。扩展（`listen.py`）只用 `Listener` 和 `default_root`（12-18 核对）；`send`、`wait`、`take_reply`、`listeners` 只有 `test_pyd.py` 用，`inbox_path` 还有 `test_blender_ext.py`；`utc`、`parse_utc`、`presence_path`、`request_path`、`is_listening`、`withdraw`、`is_claimed`、`read_result` 没有 Python 使用者。
- 做法：删掉扩展不用的导出和它们的包装；两个测试从 Python 一侧给 `Listener` 发请求、读回执，改成照 `protocol/SPEC.md` 直接写请求文件、读回执文件（标准库 `json`），不再借 `.pyd` 里服务器那端的函数。规格不变。
- 验收：`cargo xtask check` 全过（三种 Python）；两个测试的用例数和断言不减；负向对照：请求文件少一个必填字段时监听端拒收、测试变红；报告删了多少行、`.pyd` 小了多少；Blender 第 3 项实测在 5.3.1 上重跑一次。
- 代价：测试里多一个写请求文件的小函数，重复了规格的一部分（也正好从外面查规格）。
- 换序（2026-12-18，用户在对话里选“先做第 61 项（推荐）”）：第 52 项的子代理还要 60–90 分钟，两项改的文件不重叠，本项提到第 52 项之前做、先提交。
- 2026-12-18 完成：
  - `pyd/src/lib.rs` 534 → 351 行：删了 `utc`、`parse_utc`、`presence_path`、`inbox_path`、`request_path`、`listeners`、`is_listening`、`send`、`withdraw`、`is_claimed`、`take_reply`、`wait`、`read_result` 和常量 `REFRESH_S`、`STALE_S`、`CLAIM_WAIT_S`，`Listener` 的 `presence()`、`pending()`、`heartbeat_s` 读写（构造参数 `heartbeat_s` 留着）。留下 `Listener`、`Call`、`default_root`、`APPS`、`BUILD`、`__version__`，和做法不同的一处：`MailboxError` 也留着，留下的 `start()`、`tick()` 会抛它。release 版 `mailbox.pyd` 748,544 → 647,680 字节（−13.5%），debug 版 1,587,200 → 1,410,048。
  - 测试：`_support.py` 加了照规格写请求、读回执和在场文件的几个函数（M2、M4、M6、M8、M11；+86 行），`test_pyd.py` 和 `test_blender_ext.py` 改用它们。和验收不同的一处：测 `wait()` 把回调的异常交回调用者的那条随 `wait()` 删了（规则 M9 在 `mailbox/src/listener.rs` 照样有测试）；新加一条：请求缺 Request 表里九个必填字段中的任何一个都回 `internal`，字段齐全的照常执行。用例数 9 条不变。
  - `cargo xtask check` 全过（本机 Python 3.15.3、Blender 5.2、5.3 的 3.13.13 各 99 条，Blender 的两种各跳过原有的 TOML 1.0 一条）。负向对照：让测试写的请求缺 `sender`，`test_pyd.py` 9 条里 6 条变红；不缺时 9 条全过。
  - Blender 第 3 项实测 `cargo xtask accept blender 3 --versions 5.3`（5.3.1，带窗口和后台各一次）33 条全过，它起的 Blender 都已退出，用户的配置文件夹没变；记录在 `work/blender-runs/item3-20261218-034550`。

### 62. 让模型用用户的语言回答（候选 n）

- 调研（第二十七节）：MCP 官方博客（2025-11-03）和 2026-07-28 的 schema 都说 `instructions` 只写怎样用好这个服务器，不写一般的行为要求；anthropics/claude-code#96326 实测把仓库和工具输出译成韩文，夹英文的比例不变（夹的多是工具调用之间的进度说明），“总用韩文回答”一类的话仍有 6–11/16 次漏；Claude 桌面版据报不把本机服务器的 `instructions` 传给模型（#113458）。没找到英文工具说明导致英文回答的报告。
- 待答问题 AO：推荐不加，记下理由。另一种：照做并实测：两边的 `instructions` 各加一句（约 60 字符，预算跟着加），用第 35 项的中文提示在 Claude Code 上前后各跑 5 次，统计回答的语言；没有变化就撤回。
- 2026-12-18 完成：用户答 AO “不加，记下理由”。服务器的 `instructions` 和工具说明不加回答语言的要求，理由是上面的调研；以后有英文说明导致英文回答的实测或报告再提。

### 63. 第 46 项的遗留（候选 m）

- 调研（第二十七节）：第 46 项留下的四对图像素完全相同，只差 PNG 的文字块：`Date`、`File`（子进程写的是已删掉的临时副本 `results\<id>\scene.blend`）、`RenderTime` 和 Cycles 的三个耗时字段（没有开关）；驱动里的 `same_bytes` 只记在说明里，不是检查。停止延迟：后台模式下 Cycles 每批最长约 30 秒，取消要等这一批跑完；GPU 加复杂场景、关掉自适应采样时一批可能好几分钟，超过 45 秒宽限就被结束、没有半成品；取消后的半成品不降噪。推断：子进程读的是保存过的 `userpref.blend`，会话里改了没保存的 Cycles 设备设置它看不到。
- 做法：
  1. 第 46 项的实测加一条检查：子进程和本进程渲染的像素相同（拼起 IDAT 块解压后比较，用 `flate2`，写在 xtask 里）；说明里列出不同的文字字段。
  2. 规格 B11 写明子进程图的文字块和本进程不同（哪几个字段、为什么），不改代码。
  3. 量停止延迟：从子进程日志里相邻两条 “Sample n/N” 算每批的时长，CPU 上自适应采样开、关各一次；本机有能用的 GPU 时用 `--cycles-device` 再各一次。数字写进本项和规格 B11。
  4. 查子进程拿不拿得到会话里没保存的 Cycles 设备设置；拿不到就随命令传过去，扩展的单元测试覆盖。
- 验收：新检查在 5.2.6、5.3.1 上通过；负向对照：子进程的图换成改了一个像素的，检查变红；第 3、4 步的数字和结论写进本项；第 4 步改了代码的话第 46 项实测重跑。
- 代价：几次 90 秒以上的 Cycles 渲染（重任务，跑前告诉 Ferry 的会话）。
- 2026-12-18 先量了第 3、4 步（Ferry 让出空档时做的，只量、不改代码；一次性脚本在会话的临时目录，结果在 `work/blender-runs/measure-63-20261218-032850/summary.json`）：
  - 5.3 的子进程日志里没有 “Sample n/N” 行，改用 `render_stats` 处理函数记每次进度的时刻。场景：1280×720，次表面、玻璃、体积雾，4096 样本，不降噪，`--factory-startup` 加临时配置；20 秒（一次 75 秒）时照 `renderchild.py` 发一次 SIGINT。
  - 不开自适应采样时每批样本数翻倍（1、2、4……），一批的时长跟着翻倍，到约 30 秒的目标封顶但会超：5.3.1 CPU（Ryzen 9 9955HX）64→128 用 8.7 秒，128→256 用 17.3 秒，256→512 用 35.8 秒，512→768 用 36.9 秒；20 秒时停，14.5 秒后才停下，75 秒时停，31.8 秒后。5.2.6 CPU 64→128 用 12.3 秒，20 秒时停，4.2 秒后。5.3.1 OptiX（RTX 5070 笔记本）512→1024 用 10.4 秒，20 秒时停，0.96 秒后（那一批正要结束）。
  - 开自适应采样（Blender 默认开）时 64 样本以后每批 16 样本：CPU 约 1 秒一批，20 秒时停，0.5 秒后；OptiX 4096 样本 12.9 秒就渲完。
  - 结论：停下要等当前这一批跑完，最坏约等于最长的一批，CPU 不开自适应采样时约 37 秒；规格 B11 写的“约 30 秒”要改，45 秒的宽限只剩约 8 秒余量，机器忙时可能超过、被结束而没有半成品。改不改宽限，做第 3 步时定。
  - 第 4 步：5.2.6、5.3.1 都是：保存的偏好里计算设备是 CUDA、会话里改成 OptiX 没保存时，子进程拿到的是 CUDA；场景的 `cycles.device`（GPU）存在 `.blend` 里，带得过去。所以要随命令把计算设备类型和选用的设备传给子进程（做法第 4 步）；规格 B11 的“用用户的偏好设置”改成“用保存过的偏好设置”，或者传过去后照实写。
- 2026-12-18 完成：
  - 第 1 步：`xtask/src/live/mod.rs` 加 `same_pixels`（拼起 IDAT 解压、去掉滤波后逐行比，透明度也比，文字块、滤波方式和压缩级别不管）和 `png_text`（列出 tEXt 块），`png_pixels` 改成在同一个 `png_lines` 上取 RGB。第 46 项实测在“子进程渲染和本进程一样”之后加一条“子进程的图和本进程的像素相同、只差 PNG 文字字段”，记录里列出值不同的字段和 `same_bytes`。负向对照用实测那条检查的同一个函数 `compare_renders`（`accept/blender46.rs` 的单元测试）：一个像素改一个字节（只改透明度、只改红色）、图多一行、不是 PNG，都判不同。
  - 第 2 步：规格 B11 写明子进程的图像素和本进程相同，只差子进程写的文字字段。实测各次不同的字段：`Date`、`File` 每次都有；`RenderTime` 和 Cycles 的 `cycles.ViewLayer.render_time`、`synchronization_time`、`total_time` 值碰巧相同时就不算（5.2.6 带窗口 6 个，5.2.6 后台 2 个，5.3.1 带窗口 5 个，5.3.1 后台 3 个）。
  - 第 3 步：数字见上面先量的一节，规格 B11 改成“自适应采样（Blender 默认）时 CPU 约 1 秒一批，不开时翻倍到约 37 秒，OptiX 约 10 秒”。宽限 45 → 55 秒：最坏约 37 秒时 45 秒只剩 8 秒余量，55 秒有 18 秒，而且仍在调用的超时内（3600 + 240 + 55 = 3895 < 3900）；`render.py`、驱动里的常量和 `test_blender_ext` 的下限（≥ 37 + 15）跟着改。`wait_for_job` 的说明“in up to 30 s”改成等长的“in up to 60 s”：Blender 工具说明的预算（待答问题 X 的答复）正好用满，“in up to a minute”多 4 个字符，`tool_definitions` 就不过；golden `session-blender.txt` 照 AGENTS.md 重录，只差这一处。
  - 第 4 步：`render.py` 把本会话 Cycles 的计算设备类型和 `use` 为真的设备 id 写成 JSON，加在子进程命令行的最后；`renderchild.py` 渲染前设好并 `refresh_devices()`，设不上（这个 Blender 没有这种类型）就用保存的、结果里加一条说明，`child.json` 记下实际用的设备。实测（一次性脚本，`work/blender-runs/prefs-63-20261218-042043`，5.2.6、5.3.1，临时配置、不加 `--factory-startup`）：保存 CUDA 后在后台模式改成 OptiX、不保存就退出，`userpref.blend` 的哈希不变、再读还是 CUDA，所以子进程设的不会写进用户保存的偏好；仓库的 `renderchild.py` 带 OptiX 参数渲染，记录里是 OptiX 和那张卡（设备 id 带空格，经 `subprocess` 的命令行引号传过去没问题），不带参数时用保存的。`tests/fakerender.py` 加 Cycles 偏好的替身（保存的是 CUDA 的第一块卡，不认得的类型报 `TypeError`），`test_blender_ext` 新加 `test_the_sessions_cycles_devices`：传 OptiX 时子进程用 OptiX；本会话没有 Cycles 插件时不传、用保存的；类型不认得时用保存的并有说明；负向对照：父进程不传、子进程不设，都是保存的 CUDA。
  - 测试：xtask 单元测试 125 条（新加 4 条）、`cargo xtask check` 全过（Python 本机 3.15.3、Blender 5.2、5.3 的 3.13.13 各 60 条，Blender 的两种各跳过原有的 TOML 1.0 一条）。第 46 项实测重跑 `cargo xtask accept blender 46 --versions 5.2,5.3`：55 条全过（原来 51 条，加了每次一条像素检查），记录在 `work/blender-runs/item46-20261218-042941`；子进程每张多花 1.6–2.9 秒；`cancel` 和 `notifications/cancelled` 在 5 秒时发出后 7.4–10.8 秒停下；它起的 Blender 都已退出，用户的配置文件夹和 `quit.blend` 没变。

### 64. MCP Events：长任务做完时推事件（候选 f）

- 2026-12-18（根目录 AQ）：排在根目录 68.1（原第 41 项第三批）之后，在等 Ferry 32、35.0、29.4 的那段时间里做。

- 调研（第二十七节）：SEP-3415 11-19 定稿，扩展本身是 Beta，只用于 2026-07-28 协议。服务器在 `server/discover` 的 `capabilities.extensions["io.modelcontextprotocol/events"]` 里声明，`events/list` 列出事件和投递方式；stdio 上 push 是客户端发一个一直开着的 `events/stream` 请求，服务器发 `notifications/events/active`、`.../event` 和必须的 `.../heartbeat`；poll 是 `events/poll`。客户端不会向没声明的服务器发 `events/*`，和 `wait_for_job` 并存不影响别的客户端。支持的只有 Claude Code 测试版（2.1.345 起，要 claude.ai 的 Pro/Max/Ultra 登录、本机交互终端、不开 Code Mode；订阅总要用户同意；连续约 20 轮没有用户消息后暂停投递）；Codex、Cursor 不支持。
- 做法：一种事件 `job_finished`（任务 id、工具、结果是成功、失败还是取消；不带结果本身，模型照旧用 `wait_for_job` 取），只在 2026-07-28 协议下声明；支持 push 和 poll；`events/stream` 不占住处理别的请求；规格加 S 系列规则。
- 验收：Rust 黑盒测试（声明、`events/list`、订阅后任务做完收到事件、心跳、取消订阅、旧协议下不声明、没订阅时行为不变）和负向对照；用户在自己的终端里用 Claude Code 测试版实测一次（要满足它的登录条件），看任务做完后不用轮询就接着做。
- 代价：服务器多一套长开的请求和通知；只有 Claude Code 测试版用得上，扩展还是 Beta，下一版规范（2027-03-30）可能再改。
- 待答问题 AP：推荐照做，排在第 41 项之后。另一种：暂缓到有第二个客户端支持。

### 第 55–58 项：两个仓库合成一个（2026-12-18 移到仓库根目录的规划）

原文（来由、对照表、第 55–58 项的做法和验收）连同它们的“已答复”（2026-12-17 晚、2026-12-18）和待答问题 AI–AL，2026-12-18 原样移到仓库根目录的 [`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)：根目录一份管合并和跨两边的项，两边各留自己的（待答问题 AL）。整体顺序照旧 55 → 56 → 52 → 57 → 41 → 58 → 53；2026-12-18 改成 59 → 60 → 52 → 61 → 62 → 63 → 56 → 57 → 41 → 64 → 58 → 53（待答问题 AM，同日确认，见“第 59–64 项”）；同日再改成根目录第 66–74 项的顺序（根目录 AQ，见文首状态的第二段）。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-18 整理，同日用户选题后再整理：上次列的 f、m、n、o、p、q、r 用户全选了（第 59–64 项和根目录规划的第 65 项草稿），原文在 `plan-history.md` 和本文件的 git 历史。版本在本机查，行数用 `git ls-files` 数非空行。

- 不在本轮的：
  - 根目录第 55 项剩用户的两步：Claude Code、Codex 第一次在 `DazBlender` 里开时点信任（会话照旧从 `DAZ\` 开，可能一直用不着）；DAZ汉化 的 7 行旧路径，等它开会话时转过去（12-18 它没有会话在跑）。
  - 暂停：第 16、38 项（等用户要求发布）。
- 新候选：
  - s. 下一版 MCP 规范（定在 2027-03-30）出来后对照一次：Events 扩展转没转正、协议版本、Claude 桌面版是否把本机服务器的 `instructions` 传给模型（据报不传，#113458）。规范出来前不用做。
- Rust 重构候选（全局约定“编程语言”每轮列出）：
  - 已排进规划：插件的信箱核心 `DbmcpMailbox.*` 479 行加 C++ 测试 344 行（第 57 项）；三个 `.cmd` 43 行（第 58 项）。`test_daz_tools.py` 12-18 由第 52 项改成 Rust（`rust/tests/daz_tools.rs`）。
  - 调宿主 API，留原语言（“绝对用不了”的第一种）：Blender 扩展 `blender/`（4,466 行，调 `bpy`）和随它发的 `src/dbmcp`（220 行）；DAZ 工具脚本（2,986 行）和实测用的 `.dsa`（1,888 行）；插件里调 DS6 SDK 的 C++（去掉信箱核心 880 行）；在 Blender 里跑的场景脚本（905 行）；Node 桩 `daz_stub.js`（1,106 行，代替 DAZ Script）；要在 Blender 自带 Python 上跑的扩展测试（`test_blender_ext` 1,751、`test_pyd` 196、`test_pyrun` 109 行，辅助 `_support.py` 156、`tooldefs.py` 122、`fakerender.py` 72 行）。
  - 参照只能是 Python（第三种）：`test_toml_cases.py`（158 行，用 `tomllib` 录 `toml_cases.json`）。
- 依赖（全局约定，2026-12-18 在本机查）：Rust 1.100.1（`rustup check` 是最新）、`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、PyO3 0.30.1、Codex 0.179.0、Claude Code 2.1.352、Blender 5.2.6 和 5.3.1（GitHub 镜像的标签）都是最新；Node 26.15.0、Python 3.15.3 同 12-17（当时查过是最新）。直接依赖没有要升的；锁文件里的间接依赖 indexmap、zlib-rs 落后于 crates.io 和 Ferry 的锁文件，12-18 升到 2.15.0、0.6.10（`6008e22`，为第 56 项合锁文件先对齐）。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：2026-12-10 用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形，当晚没发）；2026-12-16 发布暂停，等用户要求发布时再问。
- S–AH 都已答复，问时的原文和答复在 `plan-history.md`；AI–AL 在仓库根目录的规划。
- AM、AO、AP 2026-12-18 同日答复，见“已答复（2026-12-18，本轮选题）”。问时的原文：
  - AM. 第 59–64 项的草稿和新顺序（59 → 60 → 52 → 61 → 62 → 63 →（等第 56 项）→ 57 → 41 → 64 → 58 → 53，第 54 项由用户定时间）：推荐照草稿确认。第 62、64 项的做法另见 AO、AP。
  - AO. 第 62 项（让模型用用户的语言回答）：推荐不加，把调研的理由记进本项就结束（官方建议 `instructions` 不写一般行为要求；实测类似的话仍常漏；Claude 桌面版可能根本不传）。另一种：加一句再前后各跑 5 次量，没有变化就撤回。
  - AP. 第 64 项（MCP Events）：推荐照做，排在第 41 项之后。另一种：暂缓到有第二个客户端支持（12-17 晚列候选时的建议；现在只有 Claude Code 测试版支持，扩展仍是 Beta）。
- AN. 候选 p（一个插件、一个扩展）：起草成根目录规划的第 65 项，问题在那里；Ferry 的会话补充后同日问了，用户答“排在第 58 项之后做”（根目录规划第 65 项）。

## 已答复（2026-12-18，本轮选题）

用户 12-18 的话：“继续推进/精修/简便化……先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”整理规划（`8a67de5`）后问了四组，用户都是全选：

- 规划里待做的：第 56 项（一个 Cargo 工作区）、第 52 项（`test_daz_tools` 改 Rust）、第 57 项（两边的代码合一份）、第 41 项（Rust 代码精简）。
- 要用户参与的：第 58 项（安装程序和发布包）、第 53 项（真实环境更新）、第 54 项（Code Mode 实测）；没选“都先不做”。
- 小候选：q（清理 `work/`）、r（AGENTS.md 去重去旧）、o（删 `.pyd` 里测试专用的函数）、n（让模型用用户的语言回答）。
- 其他候选：m（查第 46 项的遗留）、f（MCP Events 扩展）、p（插件和扩展合成一个）；没选“都留到以后”。
- 第 56 项由 Ferry 的会话做：用户在它那边选的，它 12-18 转达，排在它的第 31、34 项之后。
- 调研（GitHub、X、论坛和官方文档）12-18 做完，写在 `docs/调研-2026-12.md` 第二十七节；据此起草第 59–64 项和根目录规划的第 65 项，写进第 41、52、54 项的补充，确认前不按它们推进（待答问题 AM–AP）。
- 同日问了三件，用户都选了推荐的：
  - AM：“照草稿确认（推荐）”：第 59–64 项和第 41、52、54 项的补充照草稿，顺序 59 → 60 → 52 → 61 → 62 → 63 →（等第 56 项）→ 57 → 41 → 64 → 58 → 53，第 54 项由用户定时间。没选的：确认但第 52 项留在第 56 项之后；先不确认。
  - AO：“不加，记下理由（推荐）”：第 62 项只记调研的理由，不改服务器。没选的：加一句再实测。
  - AP：“照做，排在 41 之后（推荐）”。没选的：暂缓到有第二个客户端支持。

## 已答复（2026-12-18，第 41 项开工）

第 41 项开工时问了两件，用户都选了推荐的：

- 下载 jscpd：“下载并扫一次（推荐）”。问的时候说明了：主包约 29 KB，Windows 二进制包压缩约 9.3 MB、解压约 48 MB，放进 npm 缓存；只扫一次，报告不进仓库。没选的：不下载，只合并规划里列出的几处。
- `truthy`：“统一成 Python 语义（推荐）”。问的时候说明了：安装程序那份把空数组、空对象和 0.0 当真，其余 5 份当假；它只用在 Blender 探测脚本返回的 `installed`、`enabled`、`ferry_installed` 上，三个都是 Python 的 `True`/`False`，碰不到这个差别。没选的：保持现状，只在报告里记一笔。

## 已答复（2026-12-18，第 41 项第三批）

第二批提交后问第三批（实测驱动的共用骨架）怎么做，用户答：“做，但是现在先不做，我累了，想休息了”。下面三种都没选，范围下次开工时再问。问的时候给的三种（行数和时间是按上次各项实测记录估的）：

- 只合规划点名的两类（推荐）：Blender 驱动的 `window_run`（7 份）、`background_phase`（5 份）和 Daz 驱动 `main` 里相同的收尾检查，估计减 250–300 行；重跑 Blender 3、4b、9a、11、13、22、46 和 Daz 4a、9b、19、22、29d、5b、5d、51，共 15 项，约 35 分钟，加上准备约 1 小时。
- 全部照规划合：估计减 400–500 行，重跑约 30 项（Blender 12 项、Daz 18 项，含第 2 项的五次 Daz 运行），约 1.5–2 小时。
- 第三批不做：记下理由，以后写新驱动时再抽共用部分。
