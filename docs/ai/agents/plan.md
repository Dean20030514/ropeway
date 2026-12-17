# 规划

> 状态（2026-12-16 整理）：第 1–15、17–32 项完成（第 28 项 Claude 桌面版、第 29 项简便化 a–d、第 31 项衣服选项、第 32 项升级 Codex 和清理 `work/`，都在 12-11 完成）。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 39–44 项 12-16 起草，用户同日在对话里确认（见“已答复（2026-12-16）”）；顺序 39 → 33 → 34 → 35 → 40 → 36 → 37 → 41 → 42 → 43 → 44；第 39、33、34 项 12-16 完成，下一项是 35。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去；第 28、29、31、32 项和 12-10 以前的“已答复” 2026-12-16 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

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

### 16. 首次公开发布 0.3.0（12 月 20 日推送日）（2026-12-16 暂停）

- 2026-12-16 暂停（用户在对话里说“在我要求发布之前，不考虑发布的事”，“已答复（2026-12-16）”）：下面发布的步骤（版本号、打包、建仓库、推送日）都不做，也不再拿 12-20 排别的项，等用户要求发布时再定。下面和发布无关、仍然成立的：和 Ferry 会话约好的装插件前后通知（动 `C:\Program Files\DAZ 3D\DAZStudio6\plugins` 前先通知、装完再报），重跑验收用的 Ferry 快照 `git archive e410500`，真实环境装的是第 31、33 项之前的开发版。

- 2026-12-11 改（第 30 项收尾，用户在对话里选，“已答复（2026-12-11）”S、T）：首次公开发布 main，版本号 0.3.0（Rust 版加上更新日志“0.3.0（未发布）”那批改动）；0.2.0 不公开发布，`release-0.2` 分支的步骤作废（分支和 `work/release-0.2` 留着备查）。第 28、29 项（和确认后的第 31 项）在 12-20 前做完就一起发，没做完的进 0.4.0。旧原文（12-07 的上传清单和扫描、12-08 的提交作者改写和 `release-0.2` 发布预备）在 `plan-history.md` 的“第 16、27、30 项”一节。
- 推送日之前做（不推送）：版本号改到 0.3.0（`src/dbmcp/__init__.py`、`rust/Cargo.toml`、`daz/plugin/CMakeLists.txt`、Blender 扩展的 manifest）；重编 DAZ 插件和 Blender 扩展，经同意把新插件装进真实 DAZ（用户点 UAC，装前备份）；`build_release.py` 打 0.3.0 包；重跑第 6 项（带 DAZ）、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器和 `tools/codex_lease_check.py`；更新日志的 0.2.0 一节注明没有公开发布。
- 推送日当天，经用户在对话里批准：更新日志写上日期、重打发布包 → 给用户看最终上传清单和个人信息扫描（12-07 的扫描只剩 `E:/game` 一处交用户定）→ 建仓库（公开，建在 Dean20030514 名下，见待答问题 B）、推送、打 `v0.3.0` 标签、发 Release → 推送成功后删掉 `refs/original/refs/heads/main`（12-08 改写提交作者时留下的旧历史；之后的提交都已用 noreply 地址）。
- 验收：上传清单和扫描结果给用户过目；`accept_item6.py`（带 DAZ）、第 12 项和两个客户端检查全过；`build_release.py` 照旧校验版本、更新日志和第三方许可表。
- 2026-12-11 加（用户选“0.3.0 发布预备”，含和公开 Ferry 对齐）：Ferry 12-20 在 `a12ed97` 发 0.3.0（格式 0.11），本项目要 Ferry 主线新接口的选项（`all_cameras`、`all_lights`、`set_camera`、`set_world`，和第 31、33、34 项加的）在公开的 Ferry 上会被拒；README、《安装与使用》和工具说明写清哪些选项要更新的 Ferry（见待答问题 W），《安装与使用》第 10 行的“DazBlenderBridge 0.2.0 或更新”改成和 README 一致。
- 2026-12-11 Ferry 来信（它的 0.4.0 已在本地备好，`e410500`，没推送），改变了上一条的前提：
  - Ferry 计划 12-20（推送日，每步由它的用户确认）同时发 `v0.3.0` 和 `v0.4.0`，0.4.0 是最新版、当天取代 0.3.0。所以公开的 Ferry 会有 0.4.0，第 31、33、34 项和 `all_cameras` 等选项在它上面能用。
  - 交换格式 0.11（Ferry 0.3.0）和 0.12（0.4.0）互相拒绝对方的包（主版本为 0 时要求次版本相同）：DAZ 和 Blender 两边必须装同一版 Ferry。本项目的检查（Blender 端 `BRIDGE_MIN` 0.2.0，DAZ 端 `BRIDGE_UPDATES` 0.3.0）放得过混装，混装时到格式检查才拒绝（`bridge.py` 的 `read_manifest`：“export it again with the DazBlenderBridge Daz scripts that match”）。README、CHANGELOG 写的是“Ferry 0.3.0 或更新”，《安装与使用》写的是“0.2.0 或更新”。用户选文档写同一版、代码照旧（已答复 AA）。
  - 0.3.0 以来 Ferry 公开接口的变化（`a12ed97..e410500`）和本项目的对应：相机、灯光、世界（19.1、19.2）已跟进；相机回 DAZ（19.3）是第 34 项；衣服选项（20）是第 31 项；身材组（21.1）和身材送回 DAZ（21.2c）是第 33 项；17.2–17.4、18.2 和 21.2 的实机修正（`3b78ceb`，限位通道不再给警告）只改 Ferry 内部行为，本项目的测试不匹配限位警告（12-11 查过），验收比的是 Ferry 自己同一调用的输出。
  - Ferry 0.4.0 的 DAZ 发布验收要把真实环境里的 Ferry 0.3.0 卸掉一阵再装 0.4.0（每步问它的用户，12-11 还没开始）。卸掉期间要真实环境里有 Ferry 的实测找不到它；它和本项要把新插件装进真实 DAZ 的步骤都写 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`，开工前先和 Ferry 的会话对好时间，不同时进行。12-11 两边约定：Ferry 动真实环境（卸 0.3.0、把 0.4.0 的 DLL 拷进 plugins、在隔离的 Bx 实例里跑 DAZ 部分的发布验收、经它的用户同意装 0.4.0）前后各发一条消息给本项目会话；本项目装 `dsp_DazBlenderMCP.dll` 前先通知 Ferry 的会话，装完再报一次，没报完它就等着；它开始了还没报结束时，本项目也等。12-11 当天它做完了（经它的用户同意）：卸掉 0.3.0，plugins 里换成 0.4.0 的 DLL（SHA-256 `29DED2AC…`），隔离 Bx 实例里的 DAZ 发布验收通过，再把 0.4.0 装进真实环境（脚本 5 个在第一个内容目录的 `Scripts\DazBlenderBridge`，`dbb_bridge` 0.4.0 在真实 Blender 5.2、5.3 启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）；`dazblender_mcp` 两边仍启用。它说 12-20 之前不再动真实环境。真实环境里本项目装的还是第 31、33 项之前的开发版：Blender 端 `export_to_daz` 不调 `shape_sent`，在 Blender 里应用过身材后从 Blender 送回 DAZ，下次会重发身材、DAZ 发回的姿势更新被拒，到第 33 项装上为止。
  - 重跑验收要固定的 Ferry 快照时用 `git archive e410500`（它说接口到此为止）。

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

### 第 32–38 项（2026-12-11 起草，同日已确认）

- 来由：用户 2026-12-11 在对话里选了本轮做：规划里的第 29d、16（0.3.0 发布预备）、31 项；新候选全选（跟进 Ferry 身材滑块、相机回 DAZ、batch、公开后加 CI）；升级 Codex 到 0.177.1、清理 `work/`；Rust 重构候选选“都重构”（构建和驱动脚本、对着 exe 的黑盒测试；起草时建议都不重构）。见“已答复（2026-12-11 第二组）”。调研见 `docs/调研-2026-12.md` 第二十三节。
- 顺序（用户选“功能先”，待答问题 Z）：32 → 29d → 31 → 33 → 34 → 35 → 第 16 项推送日之前的步骤（12-18 前开始）→ 12-20 发布 → 36 → 37 → 38（下一个推送日 12-30 推上去）。2026-12-16：第 16、38 项暂停，这个顺序的依据（赶 12-20）没了，新的顺序见第 39–44 项和待答问题 AB。
  - 功能先做，赶 12-20 的 0.3.0；Rust 重构用户看不见，放在发布之后，免得发布前测试大换血。代价：29d、31、33–35 新加的测试先写成 Python，第 37 项再移植一遍（估计几百行）。
  - 没选的顺序：先做 36、37（新功能的测试直接写成 Rust），代价是这些功能多半赶不上 12-20。见待答问题 Z。
  - 12-20 前做不完的进 0.4.0（第 16 项已定）。
- Ferry：第 31、33、34 项要 Ferry 主线的新接口（格式 0.12，版本号仍写 0.3.0），Ferry 的规划 12-20 只发 0.3.0（格式 0.11），0.4.0 发布另问（12-11 Ferry 来信改为 12-20 同时发 0.3.0 和 0.4.0，见第 16 项）。三项都按功能探测（不按版本号），Ferry 没有时清楚地拒绝、说要更新的 Ferry。实测用 Ferry 开工时最新提交的 `git archive` 快照（它的会话可能正在改工作区）。见待答问题 W。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：12-11 第 29d、31 项后是 `tools/list` DAZ ≤ 20,100、Blender ≤ 23,390 字符，模型读到的 ≤ 16,650、≤ 19,800（`tests/test_tool_definitions.py`）。

### 33. 跟进 Ferry 的身材滑块

- 现状：Ferry `6b6ae58`（它的 21.1）起 `shapeGroups(nodes)` 列出身材组（`[{key, count, morphs, bytes, helpers}]`，键形如 `/Actor/Head/Face`），它们的键和表情滑块组一样放进 `exportPackage` 的 `sliders`；`sliderGroups` 不再含它们。本项目 `export_to_blender` 的 `sliders` 只按 `sliderGroups` 核对（`dbmcp_tools.dsa` 的 `sliderKeys`），身材组的键现在会被拒。
- 做法：有 `shapeGroups` 时 `sliders` 也认身材组的键（写法照现在表情滑块组的，开工时核对两种键不会撞）；`"all"` 不含身材组（每组让包大约一半、导入慢约 4 倍，Ferry 自己默认不勾），要身材组得逐个写；`update: "sliders"` 带身材组时事先拒绝并说明（现在报的是“没有导出东西”）。模型从哪里知道有哪些身材组，照现在表情滑块组的告诉方式做。Ferry 没有 `shapeGroups` 时，身材组键报“要更新的 Ferry”。
- 验收：DAZ 工具脚本的 Node 测试（`tests/daz_stub.js` 加 `shapeGroups`）和负向对照；规格 D11、工具说明同步；隔离实测：G9 带一个身材组发到 Blender 5.2.6、5.3.1，导入后拨这个滑块网格跟着变。（2026-12-16 改：5.2.5 改成 5.2.6，随第 39 项。）
- 范围扩大（2026-12-11，用户在对话里选“并进第 33 项”）：Ferry 的会话通知，它的 21.2c（`372cfca`，本地 main 未推送，交换格式仍是 0.12，和它本轮未发布的同一次升级合并）改了本项目直接调用的接口，反方向（Blender 送回 DAZ）也要跟进。原因：12-20 的发布已经要求 Ferry 0.4.0（第 31 项），21.2c 若也进 0.4.0，不跟进的话用 0.4.0 从 Blender 送回 DAZ 会出两个问题：下次导出重发身材，DAZ 发回的姿势更新因“身材不同”被拒。Ferry 会话同日答复：按它的规划（它的用户 12-11 确认），21.2c 进 0.4.0，之后是它的第 24 项（0.4.0 发布准备），计划 12-20 推送日发布；都要等 21.2 实机验收通过、它的用户逐步确认，21.2c 撤出 0.4.0 或发布日期变了会再通知。它确认了下面的核对：`shape_sent` 从 0.4.0 才有，按 `hasattr` 判断着调；不调时下次导出重发身材预设，用户在 Blender 里应用过身材时 DAZ 发回的姿势更新还会被拒（报错说明原因）；DAZ 端不传 `shape` 时 `loadPackage` 默认载入身材，`shapes` 只是多出的信息。它的实机验收（隔离 DAZ、Blender 5.2/5.3）12-11 在跑。
  - 现状（12-11 只读核对）：骨架的身材滑块和 DAZ 已知的身材不同时，Ferry 的 `plan_export` 对任何带骨架的导出都多写一个身材预设 `<content_dir>/People/<人物 label>/Shapes/<author>/<label> shape.duf`，manifest 在姿势之前加一项 `type: "shape"`（`target_geometry_url`、`value` 为 null），`report["shape"] = {sliders, sent, warnings}`。`bridge.py` 的 `export_to_daz` 自己调 `plan_export` 再 `write_export`（先查目标文件再写），没调 Ferry 新的 `exporter.shape_sent(obj, report)`；身材文件在 content_dir 下，已自动进“已存在要 `replace`”的检查；Blender 端没按 `type` 列白名单；`slider_values`、`set_daz_shape` 本项目没用到。DAZ 端 `load_from_blender` 的 `LOAD_KINDS` 没有 `shape`，身材资产照样交给 `loadPackage` 按它的默认值载入，但结果不列身材，也没有开关。
  - 做法：Blender 端 `write_export` 成功后，Ferry 有 `shape_sent` 就调（照第 31 项按函数是否存在判断，旧版不调），`report["shape"]["warnings"]` 并进结果的 warnings，结果加 `shape`（写入的滑块数、发出的滑块）。DAZ 端 `load_from_blender` 加 `shape` 开关（默认 true，`LOAD_KINDS` 加 `shape`，交给 `loadPackage`），结果加 `shapes` 行（`name`、`figure`、`channels`、`sliders`、`changed`、`unlocked`，旧版 Ferry 的结果没有就不列），“没有可载入的”提示带上身材。规格 B14、D12，工具说明同步；工具定义预算按实测提高。
  - 验收：`test_blender_ext` 覆盖有、无 `shape_sent` 两种 Ferry 和警告合并；`test_daz_tools` 覆盖 `shapes` 行和 `shape: false`；负向对照（去掉 `shape_sent` 调用、去掉 `shape` 过滤）测试变红。实测用 Ferry 含 21.2c 的最新提交的 `git archive` 快照：Blender 5.2.5、5.3.1 导入 G9 后拨身材滑块再 `export_to_daz`，包里有身材资产，再导一次不重发；隔离 DAZ 里 `load_from_blender` 载入身材并列出，之后 `send_to_blender` 带 `update: "pose"` 不被拒。
  - 2026-12-16 加（调研第二十四节，随第 39–44 项确认）：Blender 改用 5.2.6；再送一次时只拨另一个身材滑块、把第一个归零，DAZ 里第一个读回 0（Diffeomorphic 的导出默认写零值，不写的话预设清不掉它）；结果里列出 Ferry 报的锁住或被夹住的控制（`unlocked`、`changed`）。DAZ 读回的值和 Blender 不符时先报给 Ferry 的会话，不在本项目里绕。
- 进展（2026-12-16）：完成（`9a36ff3`）；验收补的一步用户同日确认（“已答复（2026-12-16，本轮选题）”）。
  - 改动：`sliderKeys` 认身材组的键（`/Actor/...`，开头的 `/` 可省；带 `/` 写时先找身材组，表情滑块组 `/Pose Controls/Actor/...` 去掉前缀后同名也不会撞），`"all"` 不含；只在要身材组或要列出可用组时才调 `shapeGroups`（它要量每个身材键）；不认识的组名的报错把身材组也列出来，模型由此知道有哪些；Ferry 没有 `shapeGroups` 时报“要 Ferry 0.4.0”；`update: "sliders"` 带身材组事先拒绝。`load_from_blender` 加 `shape` 开关，结果在 `poses` 前加 `shapes` 行。Blender 端 `shape_sent`：`write_export` 之后有就调，没有或调失败给警告（下次导出会重发），结果加 `shape`。规格 D11、D12、B14，四个工具的说明；预算 DAZ 20,250/16,800、Blender 23,500/19,920（实测 20,244/16,793、23,495/19,912）；工具清单变了，parity 金样从 exe 重录（只差说明和 `shape` 参数）。
  - 测试：`test_daz_tools` 39 项、`test_blender_ext` 29 项等全过；负向对照 9 处改动（去掉身材组查找、去掉 `update` 拒绝、`"all"` 混入身材组、不把 `shape` 交给载入器、`LOAD_KINDS` 去掉 `shape`、旧版载入器也列 `shapes`、不调 `shape_sent`、丢掉身材警告、结果不带 `shape`）在绿的基线上全部变红。
  - 实测（Ferry `e410500` 的 `git archive` 快照 `work/bridge-e410500`，安装的插件 ACE111A4 加 `-RepoScripts`）：`python -I tests/daz/accept_item33.py --bridge work/bridge-e410500 --blender 5.3|5.2 --repo-scripts`，5.3.1、5.2.6 各 39 项全过（`daz-runs/item33-20261216-215135.json`、`item33-20261216-215254.json`，各约 70 秒）。G9 有 17 个身材组；带 `/Actor/People/Feminine` 发到 Blender，5 个身材滑块拨到 1 网格最多移动 2.2–11.4 cm；拨一个（5.3 是 Kat，5.2 是 Amala）送回，包里身材预设在姿势之前，DAZ 读回 1，`shapes` 行 `channels 5, sliders 5, changed 0, unlocked 0`；再导一次不重发；第二次把第一个归零、拨另一个，DAZ 读回 0 和 1。
  - 和原验收的出入（2026-12-16 用户确认）：原文写“载入身材之后 `send_to_blender` 带 `update: "pose"` 不被拒”。实测只拨滑块、没在 Blender 里“应用身材”时，Ferry 有意拒绝（它自己的验收 `pose_at_shape_sent_refused`；上面 12-11 记的 Ferry 答复也是按“应用过身材”说的），报错原话说明要先应用；本项目把原因原样转给模型、Blender 不变。检查改成两种都测：只拨时被拒且原因清楚，应用身材（Ferry 的 `dbb_apply_shape`）之后同样的姿势更新被接受（143 根骨骼）。
  - 第 16 项记的问题（真实环境的开发版在 Blender 里应用身材后送回 DAZ）这次修好；装进真实环境等第 34 项做完一起装，到时再问（用户 2026-12-16 选“34 做完一起装”）。第 34 项做完后用户同意（“装”），12-16 装好，见上面的“真实环境”。

### 34. 相机回 DAZ

- 现状：Ferry `6bfb697`（它的 19.3）起，Blender 端 `plan_export(..., cameras=())`、只送相机的 `plan_cameras(...)`（不要 `content_dir`），DAZ 端 `loadPackage` 认 `cameras`、`camera` 两个选项，结果多 `cameras[]` 和 `scene`；视口相机和渲染尺寸不在撤销里。
- 做法：Blender `export_to_daz`（和 `send_to_daz`）加 `cameras`（相机物体名的列表）：有人物时经 `plan_export`，只有相机时经 `plan_cameras`，`camera_warnings` 并进 `warnings`。DAZ `load_from_blender`（和 `send_to_daz` 的 `import`）加 `cameras`（默认载入）和 `set_camera`（照 B13 的命名，传给载入器的 `camera`），结果带相机和 `scene`；只有相机的包不再报“没有可载入的”；时间轴快照算上有动画的相机；载入失败时视口相机和渲染尺寸是恢复还是只在说明里写明，开工时实测后定（写进 D12）。Ferry 没有这些接口时清楚地拒绝。
- 验收：Blender 扩展测试和 DAZ Node 测试，负向对照；规格 B14、D12、S18 同步；隔离实测：Blender 5.2.5、5.3.1 各送一次“人物加相机”和“只有相机”到隔离 DAZ，相机的焦距、位置、渲染尺寸在 Ferry 19.3 验收的容差内。
- 2026-12-16 加（调研第二十四节，随第 39–44 项确认）：Blender 改用 5.2.6；实测横幅、竖幅渲染尺寸各一次（DAZ 的 Frame Width 是横向还是竖向，资料互相矛盾）；载入前记下不在撤销里的 DAZ 状态（`renderType`、活动渲染器、活动视口的相机、图像尺寸、宽高比、是否锁定比例，照 daz-script-server PR #92），载入失败时恢复，成功时在结果里给出原值；相机开着“Use Local Dimensions”或用了“Point At”时在结果里说明。换算本身不对时报给 Ferry 的会话。
- 进展（2026-12-16）：完成。
  - 改动：Blender `export_to_daz` 加 `cameras`（相机物体名，最多 20 个，去重，不是相机的拒绝）。和 `shape_keys`/`pose`/`bake_detail` 一起时交给 `plan_export` 的 `cameras`；单独给时是第三种（只有相机）：经 `plan_cameras`，要 `folder`，只认 `animation`、`frame_start`、`frame_end`（`content_dir` 可给可不给，其他选项拒绝）；不和衣服一起。`content_dir` 因此从 schema 的必填里去掉，改由代码对人物和衣服要求。Ferry 的导出器没有 `plan_cameras` 或 `plan_export` 不收 `cameras` 时，规划前就报“要 Ferry 0.4.0”。`camera_warnings` 并进警告（排在最后，和 Ferry 自己的导出一样），结果加 `cameras` 行（包里的 id、名字、标签、是否动画）和总数。DAZ `load_from_blender` 加 `cameras`、`set_camera`（默认都开，交给载入器的 `cameras`、`camera`）：只有相机的包可以载入；有动画的相机也先记时间轴；`set_camera` 时载入前读视口相机、图像尺寸、宽高比、是否锁定比例、General Render 的 Constrain Proportions、渲染类型和活动渲染器，载入失败时按序恢复（恢复不了的写进报错），成功时结果的 `scene.before` 给出原值；相机行带 `local_dimensions`、`point_at`，各自也给一条警告；载入器结果里没有相机时警告“没载入”。规格 B14、D12；S18 是通用转发（`import` 原样交给 `load_from_blender`），不用改。预算 DAZ 20,550/17,100、Blender 23,820/20,240（实测 20,548/17,097、23,819/20,236，各 +304、+324）；parity 金样从 exe 重录（只差说明和参数）。
  - 和做法的出入（实现细节，交付时报告）：上面第 123 行写三项“都按功能探测（不按版本号）”。Blender 端照做；DAZ 端 Ferry 的 `dbb_import.js` 没有随 19.3 新增的导出函数可探测，交换格式也仍是 0.12（旧载入器读得进去、只是不载入相机），所以改按 `PLUGIN_VERSION` ≥ 0.4.0 判断，载入前拒绝；另加一道载入后的检查（包里有相机、结果里没有就警告），兜住版本号已是 0.4.0 但还没有 19.3 的开发版。
  - 测试：`test_daz_tools` 40 项（新 `test_load_from_blender_cameras`）、`test_blender_ext` 30 项（新 `test_export_cameras`）；`tools/check.py` 三个 Python 各 192 项全过。负向对照 28 处改动在绿的基线上全部变红（DAZ 16 处：只有相机报没有可载入、`cameras: false` 不起作用、不把两个选项交给载入器、不读状态、不恢复、恢复漏了渲染器/渲染类型/宽高比/Constrain Proportions/视口相机、没有版本拒绝、动画相机不记时间轴、不报 Point At、不报 Local Dimensions、没有 `before`、没有“没载入”警告；Blender 12 处：只有相机当成人物、不要 `folder`、衣服收相机、收别的选项、人物不要 `content_dir`、不查物体类型、不去重、不查 Ferry 接口、根本不问、人物不带相机、丢掉相机警告、结果不带相机）。
  - 实测（Ferry `e410500` 快照 `work/bridge-e410500`，安装的插件 ACE111A4 加 `-RepoScripts`）：`python -I tests/daz/accept_item34.py --bridge work/bridge-e410500 --blender 5.3|5.2 --repo-scripts`，5.3.1、5.2.6 各 47 项全过（`daz-runs/item34-20261216-223037.json`、`item34-20261216-223158.json`，各约 50 秒）。人物加 35 mm 相机、横幅 1920×1080 一次送回：姿势和相机都载入，视口换成这台相机，图像尺寸 1920×1080，`before` 和 DAZ 里读到的一致（新实例：视口“透视视图”、770×852、宽高比 385:426、两种锁定都开、渲染类型 2、NVIDIA Iray）；只有 85 mm 相机、竖幅 1080×1920 再送一次：包里没有资产，`before` 是上一次留下的。两台相机在 DAZ 里的位置、焦距、Frame Width 和包里的记录一致（偏差 0，Ferry 载入器回读的容差是 0.01 cm 和千分之一）；横幅、竖幅的 Frame Width 都和 Ferry 写的一致（Ferry 定的是“画面高”，它 19.3 用 Iray 对 Cycles 的渲染验过，这里没再渲染）。把第一个包的姿势改成找不到人物：Ferry 载入器照样载入并显示了相机、再报失败，本项目撤销并恢复，之后视口相机和全部渲染设置都和之前一样，报错里没有“恢复不了”的项。之后撤销一步：只有相机那次载入建的相机没了，图像尺寸留着（不在撤销里），视口换回另一台相机。
  - 顺带看到的（Ferry 的行为，没改）：`showCamera` 只设图像尺寸，宽高比还是原来的 385:426，两种锁定比例都留在关着的状态；渲染出来是设的尺寸（Ferry 19.3 实测），但之后用户在渲染设置里重新打开锁定比例时尺寸可能按旧比例变。结果的 `before` 写明了原来的值。

### 35. batch：一次调用做多步改动

- 先量：用 `tools/tool_choice_check.py`（`claude -p`，用 Claude 额度）挑 3–4 个常见的多步任务（摆场景、打灯、改材质），数模型现在连着调改场景工具的次数和 token。没有可省的就停下报告，不往下做。
- 做法（照 rust-blender-mcp 的 `batch`，调研第二十三节）：两个服务器各加 `batch`，`steps: [{tool, arguments}]`，最多 25 步。
  - 只放不需要令牌的改场景工具和读工具；删除、覆盖、`set_modifiers` 的应用（要令牌的）、原始脚本、渲染和会转后台的工具、`send_to_*`、嵌套 `batch` 都拒绝，有一步不许就一步不做、列出原因。原因：客户端只对整个 batch 问一次，放进来就绕过了令牌确认。
  - 按顺序在 DAZ/Blender 里跑，合成一步撤销；某步失败就撤回前面的改动，报出哪一步、什么原因。每步参数原样交给那个工具；结果每步一段、限长，总长封顶。注解不标破坏性（破坏性的进不来）。
  - 撤回的做法要先实测：DAZ 用 `UndoStack` 的 hold 包住全部步骤、失败时 cancel，Blender 一次撤销步、失败时退回 batch 之前（#167406 只影响重新打开的文件里撤销删除，删除进不来）。
- 验收：单元测试和负向对照（不许的工具进得来、某步失败后前面的改动留下、参数被改动各自变红）；规格加规则；预算按待答问题 X；隔离实测：两边各跑一个 5 步的 batch 和一个第 3 步失败的 batch，失败那次场景和之前一样、成功那次一次撤销全撤回；同样的任务再跑一次 `tool_choice_check.py`，记下往返次数和 token 的变化。

### 36. 构建和驱动脚本改成 Rust（单独一次改动）

- 范围：`tools/` 里的 `check.py`、`build_release.py`、`build_blender_ext.py`、`build_daz_plugin.py`、`codex_lease_check.py`、`tool_choice_check.py`、`daz_run.ps1`、`claude_code_check.ps1`（约 1,230 行）改成工作区里的 `xtask` crate（不进发布包），用 `cargo xtask <命令>` 跑。同一次改动里删掉旧脚本，改 AGENTS.md 的命令表、`acceptance.md`、调用它们的测试和文档。
- 只用标准库和现有三个 crate，不加依赖：zip 用 `flate2` 的 `DeflateEncoder` 和 `Crc` 手写，SHA-256 手写（已知向量测），进程树用 Job Object，注册表清理用 `windows-sys`。`.cmd` 只给简单参数（BatBadBut 以后 `Command` 会拒绝转义不了的参数）。
- 不改：实测验收脚本（Python，`daz-run` 的 `-Then` 照旧跑它们，见待答问题 Y）；Ferry 的 `build_blender_ext.assemble()` 照旧经 Python 调。
- 验收：每个子命令做的事和旧脚本相同：`build-release` 打的发布包和旧脚本打的逐文件相同（zip 里的时间戳除外）、SHA-256 文件格式相同；`check` 跑出同样的测试数；`daz-run` 在隔离 DAZ 里跑一次第 2 项验收并清理干净；`claude-code-check` 两个服务器各一次；`build-daz-plugin` 编出的插件 C++ 测试通过。负向对照：zip 里写错一个 CRC，Python 的 `zipfile.testzip()` 报错。（2026-12-16 改，用户选“只要求 zipfile 报错”：原文还要求 Blender 的 `extension validate` 报错，Ferry 同日实测它只读 `blender_manifest.toml`，别的条目 CRC 写错也通过。）

### 37. 黑盒测试改成 Rust 集成测试（单独一次改动，可分批）

- 范围：对着 exe 的单元级黑盒测试约 3,000 行：`test_server`、`test_send`、`test_stdio`、`test_parity` 和 `parity_session.py`（金样不变）、`test_installer`、`test_tool_definitions`（含写 `tool_schemas.json` 的 `--update`）、`test_release`（随第 36 项进 xtask），以及只给它们用的辅助（`exe_server.py`、`long_call.py`、`tooldefs.py` 的相应部分）→ `rust/tests/*.rs`。分批时每批交付那部分的 Python 已删掉。
- 2026-12-11 扩大（用户选“第 37 项一并改”，待答问题 Y）：实测验收的驱动和检查脚本（`tests/blender/accept_*.py`、`claude_item11.py`，`tests/daz/accept_*.py`、`check_*.py`，`tests/install/*.py`，和它们用的 `mcp_client.py`、`anim_preset.py`、`tooldefs.py` 等，约 1 万行）也改成 Rust（`xtask` 的子命令或 `rust/tests` 里默认跳过的实测）。宿主语言的留着：在 Blender 里运行的场景脚本（`tests/blender/*_scene.py`，要 `bpy`）、DAZ 脚本（`tests/daz/*.dsa`）。验收另加：每项实测用新的 Rust 驱动重跑一遍（第 2–5d、9、11–13、19、22、24、25、29 项和第 6 项，Blender 5.2.5、5.3.1），结果和最近一次 Python 驱动的记录逐项对上；这一批按实测项分批交付，每批删掉对应的 Python。代价：工作量约是只改单元级黑盒测试的三倍，重跑实测要好几个小时的 DAZ 和 Blender。
- 留 Python 的：Blender 扩展和它带的模块的测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`：要在 Blender 自带的 Python 上跑）；DAZ 工具脚本的 Node 测试（`test_daz_tools`）；`test_spec_sync`、`test_license_headers`（查文档和文件头，不是黑盒测试）；`test_toml_cases.py`（用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python）；假 DAZ/Blender `fakeapp.py`（它代表 Python 的 Blender 端，用的就是扩展里的 `mailbox.py`，Rust 测试起它，所以跑测试仍要 Python）。
- 做法：`CARGO_BIN_EXE_dbmcp` 起 exe，读线程按 id 等回复；每个测试一个临时目录；金样比较带重写开关；只用标准库和现有三个 crate（不加开发依赖）；测试名带规则编号，`test_spec_sync` 照旧扫 Rust 测试。
- 验收：移植前后测试和断言一一对应（对照表写进进展）；不删测试、不放宽断言；负向对照：照 Python 版当时的负向对照各改一处，Rust 测试变红；`cargo xtask check` 全过。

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

### 39. 依赖升级：Blender 5.2.6、Codex、Claude Code

- Blender 5.2.6 LTS（12-15 发布，比 5.2.5 多 42 个提交）：2026-12-16 Ferry 的会话来信，它的用户同意后由它来换：本机的 5.2 是 zip 解开的，它把 `Blender 5.2` 文件夹改名 `Blender 5.2.5-old`，把核对过 sha256 的官方 `blender-5.2.6-windows-x64.zip` 解到原来的 `Blender 5.2`（用户点 UAC），路径和 5.2 的用户配置不变；换的时候本项目不启动 Blender 5.2 和它自带的 Python，等它报完。本项目只做：核对装好的版本和自带的 Python，测试、文档、AGENTS.md 里写 5.2.5 的地方改成 5.2.6（扩展 manifest 的最低版本 5.2.0 不变）；12-06 留下的 `Blender 5.2.3-old` 是本项目的，经同意删掉（`Blender 5.2.5-old` 是 Ferry 的，不动）。#167406、#167012 的修复不在 5.2.6 里，已知问题照旧。
- Codex：`npm i -g @openai/codex@0.178.0`。Claude Code：`claude update`（12-16 最新 2.1.351）。
- 验收：`tools/check.py` 在 Blender 5.2.6 的 Python 上全过；第 4b、9a、13 项的 Blender 实测在 5.2.6 上重跑（照第 17 项）；`tools/codex_lease_check.py` 和 `claude_code_check.ps1` 两个服务器各一次。
- 进展（2026-12-16）：完成。`Blender 5.2.3-old`（`blender --version` 核对是 5.2.3 LTS，902 MB，没有进程在用）经用户同意（“删（推荐）”）用管理员权限删掉，用户点了 UAC；`Blender 5.2.5-old` 是 Ferry 的，没动。
  - Ferry 的会话换好了 5.2：`blender --version` 是 `Blender 5.2.6 LTS`（build 2026-12-15），自带 Python 3.13.13；`Blender 5.2.5-old` 是 Ferry 留的。
  - Codex、Claude Code 在终端面板里升级（应用包外面，避免写进 Claude 桌面版虚拟化的 `%APPDATA%`）：`npm i -g @openai/codex@0.178.0` 后 `codex --version` 是 `codex-cli 0.178.0`；`claude update` 从 2.1.337 升到 2.1.351。本会话里看到的也是这两个版本。
  - 写 5.2.5 的地方：大多是当时的实测记录（“在 5.2.5 上量过”），照实保留；描述现状的三处改了：`files.py` 的 `UNDO_NOTE`（`delete_objects` 预览里的提示）、规格 B18、`docs/安装与使用.md`，都改成“Blender 5.2、5.3 里可能崩溃（#167406，5.2.6、5.3.1 都还没修）”；README 加了在 5.2.6 上重跑过。`CHANGELOG.md` 没改：发布说明等用户要求发布时再写。
  - `python -I tools/check.py` 退出码 0，三个 Python（3.15.3、Blender 5.2.6 和 5.3 自带的 3.13.13）各 187 个测试。
  - Blender 5.2.6 实测：`accept_item4b.py --versions 5.2` 56 项全过（`work/blender-runs/item4b-20261216-212340`）；`accept_item9a.py --versions 5.2` 63 项全过（`item9a-20261216-212524`）；`accept_item13.py --versions 5.2` 24 项全过（`item13-20261216-212650`）。三次都核对了用户的 Blender 配置和 `quit.blend` 没被碰。
  - 客户端：`codex_lease_check.py` 6 项全过（Codex 0.178.0，`work/codex-lease-20261216-212832`）；`claude_code_check.ps1 -App daz`、`-App blender` 都是 PASS（Claude Code 2.1.351），信箱没有残留。

### 40. 工具结果改用紧凑 JSON

- 现状：工具结果的文字照 Python `json.dumps(value, ensure_ascii=False)` 写，逗号、冒号后带空格；`rust/src/pyjson.rs`（316 行）照 Python 写数字、字符串和报错里的 `repr()`，是第 30 项为了和 Python 版逐字节相同留下的。JSON-RPC 消息和信箱记录本来就是紧凑写法。
- 做法：模型读到的结果文字改成紧凑写法；只为照 Python 写法存在的部分（浮点的 `repr`、`%g`、`repr()`）换成 Rust 的写法，报错文字跟着变的地方同步测试；安装程序写的配置文件照旧缩进。规格里写到结果格式的地方同步。
- 量：改前后拿 `work/` 实测记录里的结果和两段对照会话比字符数；token 用一次 `tools/tool_choice_check.py`（`claude -p`，用 Claude 额度）对照改前后的输入 token。12-16 估的是字符短 6.4%。
- 验收：金样有意重录（提交里说明）；`tools/check.py` 全过；负向对照：结果文字里留一处空格，对照会话报出那一行。

### 41. Rust 代码精简

- 范围：`rust/src`（12-16 共 7,755 行），重点 `installer.rs`（2,900 行）、`server.rs`（1,399 行）。第 30 项是照 Python 逐段移植的，按 Rust 的写法合并重复、拆过长的函数，照第 18、23 项的做法。
- 验收：行为不变：金样不变（第 40 项之后的）、全部测试照过，不改断言；报告删了多少行；审阅发现的缺陷另列，由用户定修不修。

### 42. Blender 扩展的信箱模块改成 Rust

- 范围：扩展带的 `src/dbmcp/mailbox.py`、`records.py`（约 710 行）改成 Rust 的 Python 扩展模块（`.pyd`），和服务器共用信箱、记录的 Rust 代码（工作区里一个库 crate）。`pyrun.py` 执行用户的 Python，留着。同一次改动里删掉两个 Python 模块，`test_mailbox`、`test_records` 改成 Rust 测试加经 `.pyd` 的少量测试，`fakeapp.py` 和打包改用 `.pyd`。
- 做法（调研第二十四节）：`.pyd` 直接放在扩展包里，manifest 写 `platforms = ["windows-x64"]`（不用 wheel；`--split-platforms` 只按平台筛 wheel，别的文件都进包）；按稳定 ABI 编（`abi3-py313`，Blender 5.2、5.3 都带 `python3.dll`，以后 Blender 换 Python 小版本也能用）。扩展的 `.py` 和 `.pyd` 互查版本：Windows 上载入的 `.pyd` 卸不掉，更新扩展后旧的留在内存里到 Blender 重启（Blender 自己会先改名、下次启动再删），版本不符时说明要重启 Blender。传进传出都是 UTF-8 字符串或字节，接口只有几个函数。
- 代价：`.pyd` 没签名，开着智能应用控制时 Blender 载不进来（调研：智能应用控制拦的是被载入的模块，宿主签了名也拦；现在纯 Python 的 Blender 端不受影响，本机智能应用控制关着、测不到）：扩展载不进 `.pyd` 时清楚报错，自检报 ✗ 和修法，写进已知问题。扩展变成只给 Windows x64 的平台包。
- 用 PyO3（用户 2026-12-16 选“用 PyO3 0.30.1”，推荐的是手写稳定接口）：只有编 `.pyd` 的 crate 依赖 PyO3 和它带的 crate，`dbmcp.exe` 仍只用三个 crate（`cargo tree` 核对）；开工时先查 PyO3 当前稳定版；`THIRD-PARTY-NOTICES.md` 的 crate 表随 `.pyd` 补上。
- 验收：`tools/check.py` 全过；Blender 5.2.6、5.3.1 里扩展照常监听，第 3、4b 项实测重跑；更新扩展（新 `.pyd`）不重启时报出要重启；负向对照：信箱规则改坏一处，Rust 测试和 Blender 实测都报出。

### 43. DAZ 插件的信箱核心改成 Rust

- 范围：`DbmcpMailbox.cpp`/`.h`（约 480 行）和它的 C++ 测试（约 340 行）改由第 42 项那个 Rust 库编成静态库，经 C 接口链进插件；调 DS6 SDK 的 `DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 留 C++。删掉 C++ 实现和测试，`build_daz_plugin.py` 先编 Rust 库。
- 做法（调研第二十四节）：静态库只用 Rust 标准库（`windows-sys` 经 `raw-dylib` 链接，在静态库里怎么表现没定论），独占创建标记用标准库的 `create_new`；Rust 默认的动态运行库和插件、Qt 的 `/MD` 一致，不开 `+crt-static`；每个导出函数包 `catch_unwind` 返回错误码（Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，DAZ 没保存的改动就丢了）；系统库清单用 `rustc --print native-static-libs` 取，不写死；跨边界传 UTF-8 指针加长度，谁分配谁释放；CMake 用 `add_custom_command` 调 cargo（不加 Corrosion）。插件本来就没签名，被智能应用控制拦的风险不变。
- 代价：插件构建要同时跑 cargo 和 CMake；Rust 只链 release 版运行库，插件的 Debug 构建要另外处理；和 Ferry 的 `DbbMailbox` 不再是同一份代码，AGENTS.md“照 Bridge 的 `DbbMailbox` 同步”一条改成照规格同步。
- 验收：插件剩下的 C++ 测试和 Rust 测试全过；隔离 DAZ 里第 2 项验收和第 29d 项（中止渲染）重跑；新插件装进真实 DAZ 另问。

### 44. 安装、自检、卸载的双击入口改由 exe 处理

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。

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

## 已答复（2026-12-11，第 30 项收尾）

第 30 项做完后按规划问了三件事；看到 main 上 Rust 版和“0.3.0（未发布）”的改动分不开，又补问了版本号：

- S. Rust 版进哪个版本：12-20 直接发 Rust 版。没选的：0.2.0 照旧从 `release-0.2` 发 Python 版，Rust 进 0.3.0（问时的建议）。
- T. 首发版本号：0.3.0，发 main 的全部，0.2.0 不公开发布（问时的建议）。没选的：叫 0.2.0，把“0.3.0（未发布）”并进 0.2.0 的更新日志。见第 27–30 项的“发布”和第 16 项的改动。
- U. `catalog.py`：删掉，工具定义以 JSON 为源（第 30.4 项）。没选的：留着（问时的建议）。
- V. Ferry 的衣服平滑、面组、内容类型：排进规划，第 29 项之后做（第 31 项，草稿待确认）。没选的：暂不加。

## 已答复（2026-12-11 第二组，本轮选题）

开工时整理了规划和候选，用户在对话里选了：

- 规划里的：第 29d 项（中止 DAZ 渲染）、0.3.0 发布预备（第 16 项推送日之前的步骤，含和公开 Ferry 对齐）、第 31 项（衣服选项）。
- 新候选（全选）：跟进 Ferry 身材滑块、相机回 DAZ、batch 一次多步、公开后加 CI。
- 清理和升级：升级 Codex 到 0.177.1、清理 `work/`（删前列清单过目）。
- Rust 重构候选（全局约定每轮列出）：“都重构”，即构建和驱动脚本、对着 exe 的黑盒测试都改成 Rust。没选的：都不重构（问时的建议，理由是测试本来就要 Python，换掉后仍离不开 Python）；只改构建脚本；只改黑盒测试。
- 这些排成第 32–38 项，第 29d、31、16 项补了调研后的做法。
- 看过草稿后选“确认，功能先”，并回答了：
  - W. 要 Ferry 新接口的第 31、33、34 项：12-20 前照做，按功能探测，文档写明要更新的 Ferry；Ferry 12-20 发不发 0.4.0 由用户在 Ferry 的会话里定。没选的：放到 12-20 之后、进本项目 0.4.0。
  - X. 工具定义预算：每项按实测提高，交付时报告加了多少。没选的：守住现有上限、删别的说明腾地方。
  - Y. 实测验收脚本：第 37 项一并改成 Rust。没选的：这轮不改、以后分批（问时的建议）。
  - Z. 顺序：功能先，Rust 重构和 CI 在 12-20 发布之后。没选的：Rust 重构先。
  - AA.（12-11 Ferry 来信后补问：Ferry 0.3.0 和 0.4.0 互相拒绝对方的包、两边要装同一版，12-20 两版同时发、0.4.0 为最新）文档写同一版：README、《安装与使用》、CHANGELOG 写“DAZ 和 Blender 两边装同一版 Ferry；0.4.0 能用全部功能，0.3.0 只能用其中一部分”，代码照旧按功能探测、旧版清楚拒绝（问时的建议，在第 16 项推送日之前的文档步骤里做）。没选的：直接要求 Ferry 0.4.0、删掉按功能探测的分支（代码更简单，但 Ferry 0.4.0 推迟发布时本项目会要求一个还没公开的版本）。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-11 列的候选用户全选了（第 32–38 项），原文和 12-16 之前的这一节在 `plan-history.md`。下面是 2026-12-16 整理的（版本在本机查，别的来自同日的调研）。用户同日选了（“已答复（2026-12-16）”）：依赖、紧凑 JSON、Rust 代码精简、Rust 重构候选里能换的三处，排成第 39–44 项（草稿）；随后发布暂停，“时间”一条作废，代码签名暂停。

- 时间：离 12-20 推送日还有 12-17、12-18、12-19 三天。还没做的已确认项是第 33、34、35 项和第 16 项推送日之前的步骤（12-18 前开始）。12-11 那轮一天做完了第 32、29d、31 三项，照这个速度刚好排得下、没有余量；拖了的话，第 35 项最先挪进 0.4.0。
- 依赖（全局约定）：
  - Blender 5.2.6 LTS：12-14 打了标签（比 5.2.5 多 42 个提交）；下载页和 sha256 拒绝自动抓取，要手动核对。照第 17 项的做法：核对官方 SHA-256 后装进 Program Files 替换 5.2.5（用户点 UAC），测试和文档改到 5.2.6，12-06 留下的 `Blender 5.2.3-old` 文件夹（当时记“可删”）经同意一并删掉。#167406、#167012 的修复只进了 main，5.2.6、5.3.1 都没带，已知问题照旧。5.3 没有新版。
  - Codex 0.178.0（本机 0.177.1）：升级后重跑 `tools/codex_lease_check.py`，可以并进第 16 项推送日之前的重跑。
  - Claude Code 2.1.351（本机 PATH 上的是 2.1.337，没有自己更新）：`claude update`，第 16 项的 `claude_code_check.ps1` 用新版跑。
  - Rust 1.100.1、三个 crate、Node 26.15.0（LTS）都是最新；Rust 1.101 约 12-24。DAZ 公开版仍是 30901，私有频道的 32300、33617 没说要重编插件。
- 工具结果改用紧凑 JSON（12-16 读代码时记下）：工具结果的文字照 Python `json.dumps` 的默认写法，逗号、冒号后带空格；`rust/src/pyjson.rs`（316 行）照 Python 写数字和字符串，是第 30 项为了和 Python 版逐字节相同留下的，Python 版删掉以后没有别的读者需要这种写法。拿 `work/` 里 49 份实测记录中的结果估：紧凑写法短 6.4%（单份 5–10%）；token 省得更少，因为空格常和后面的词并成一个 token。代价：金样重录，第 37 项照新金样移植。起草时建议发布后再说。
- 代码签名（12-16 调研记下，发布后）：12-05 至 12-16 又有好几个项目报智能应用控制拦没签名的程序，它没有按程序放行的开关。开源项目可以申请 SignPath Foundation 免费签名，但要从公开仓库的 CI 构建：`dbmcp.exe` 能在 CI 上编（第 38 项），DAZ 插件要有许可的 DS6 SDK、CI 上编不了，所以大概只签得了 exe；Microsoft 的 Artifact Signing 收费、要 Azure 身份验证。发布包已经带 `SHA256SUMS.txt` 和 zip 的 `.sha256`。
- Rust 代码精简（12-16 记下）：第 30 项是照 Python 逐段移植的（为了逐字节相同），没有按 Rust 重新整理过（`installer.rs` 2,900 行、`server.rs` 1,399 行）。发布后做一轮，行为和金样不变。
- Rust 重构候选（全局约定“编程语言”每轮列出，12-16 数的行数）：
  - 已排进规划：构建和驱动脚本（`tools/`，约 1,230 行，第 36 项）；对着 exe 的黑盒测试和实测驱动（第 37 项）。
  - 调宿主 API，留原语言：Blender 扩展（约 3,930 行 Python，调 `bpy`）和随它发的 `pyrun.py`（150 行，执行用户的 Python）；DAZ 工具脚本（约 2,810 行 DAZ Script）和实测用的 `.dsa`（约 1,830 行）；DAZ 插件里调 DS6 SDK 的部分（`DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 等约 600 行 C++）；在 Blender 里跑的场景脚本；`test_daz_tools` 用的 Node 桩 `daz_stub.js`（约 1,050 行：被测的是 DAZ Script）。
  - 不调宿主 API、按全局约定该换的，和 2026-12-10 的人类裁决（AGENTS.md：Blender 扩展和它带的 Python 模块仍是 Python）相冲，按全局约定“用户裁决”一条提出来，由用户定：
    - 扩展带的 `mailbox.py`、`records.py`（约 710 行）：用 Rust 写成 Python 扩展模块（`.pyd`）。代价：要加 PyO3（偏离“只用三个 crate”）或手写 CPython 接口；`.pyd` 没签名，开着智能应用控制时 Blender 载不进来，现在纯 Python 的 Blender 端不受它影响；扩展要按平台打包。起草时建议维持原裁决。
    - DAZ 插件的信箱核心 `DbmcpMailbox.cpp`/`.h`（约 480 行，用 Qt 的文件和 JSON 类，拷自 Ferry 的 `DbbMailbox`）和它的 C++ 测试（约 340 行）：Rust 静态库经 C 接口链进插件。代价：插件构建要同时跑 cargo 和 CMake、对齐 MSVC 运行库；和 Ferry 那份不再是同一份代码，人工同步信箱规则时难对照。起草时建议维持。
    - 发布包的 `install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）：给双击用的入口，只转调 `dbmcp.exe`。换掉要让 exe 自己分辨双击和客户端启动（现在不带参数就是 `serve`），或者多发几个 exe。起草时建议不换。
- 调研里看到、不建议跟进的：bluemoonfoundry 的 daz-mcp-server 0.11.0（12-06）把 186 个工具分成 11 个、25 个两档（本项目 12-07 定了不分档，DAZ、Blender 两个服务器模型读到的工具定义各约 1.7 万、2 万字符，没有新证据）；DAZ 6.26 自带的 AI 聊天面板（`dsp_dzaichatpane.dll`）是内嵌 Intercom 网页的帮助聊天，不操作场景；Blender→DAZ 的相机没有别的工具在做。

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
  - 2026-12-16：发布暂停，等用户要求发布时再问。
- AB、AC、AD（2026-12-16）同日答复，见“已答复（2026-12-16，本轮选题）”。
