# 规划

> 状态（2026-12-11 整理）：第 1–15、17–27、30 项完成（第 30 项：服务器和安装程序改写成 Rust 的 `dbmcp.exe`）。第 28、29 项完成（12-11：28 在桌面版聊天里实测，29d 中止 DAZ 渲染）；第 16 项改成 12-20 推送日首次公开发布 main 的 0.3.0，推送日之前的本地步骤还没做。第 27–30 项 2026-12-10 起草、同日确认，顺序 27 → 30 → 28 → 29，第 31 项排在 29 之后。第 32–38 项 2026-12-11 起草（用户选的本轮任务），同日连同第 31 项确认（“确认，功能先”，待答问题 W–Z 的答复见“已答复（2026-12-11 第二组）”），顺序 32 → 29d → 31 → 33 → 34 → 35 → 第 16 项推送日之前的步骤 → 12-20 发布 → 36 → 37 → 38；第 32、29d、31 项 12-11 完成，下一项是 33。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

规划的内容来自用户在对话里的话和选择、DazBlenderBridge 规划里的相关决定，以及 `docs/调研-2026-12.md` 的调研（先读 `docs/调研-要点.md`）。没有用户原话支撑的选择写成文末的待答问题。

## 目标

1. 让 AI 助手经 MCP 操作 DAZ Studio 6（“AI to DAZ”）和 Blender 5.x（“AI to Blender”）。
2. 完全不依赖 DazScriptServer 和它所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥（包括 Blender Lab 官方的 MCP 服务器）。
3. 通道和 DazBlenderBridge 第 7 项的一键发送共用一种格式（它的规划写明，第 7 项的通道按能给本项目复用来设计）。

## 方案

- **MCP 服务器**：一个 Python 程序，只用标准库，经 stdio 和 MCP 客户端通信，同时实现 2025-11-25（`initialize` 握手）和 2026-07-28（每个请求带 `_meta`，`server/discover`）两代协议，因为现有客户端还在用旧版。同一个程序登记成两个服务器（DAZ 一个、Blender 一个，用启动参数区分），只用其中一个时不占另一个的上下文。
  - 2026-12-11 改（第 30 项，用户 12-10 确认，AGENTS.md 人类裁决）：服务器和安装程序合成一个 Rust 程序 `dbmcp.exe`，crate 只用 `serde_json`、`flate2`、`windows-sys`，仍不用 MCP SDK，两代协议照旧；用户不必装 Python。工具定义和服务器说明以 `protocol/tools-<app>.json` 为源（30.4）。Blender 扩展和它带的 Python 模块仍是 Python。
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

真实环境（2026-12-11）：服务器 `dbmcp.exe` 和 Blender 扩展是 main `17c0416` 构建的发布包装的（版本号仍写 0.2.0），DAZ 插件是 `4e34d8d` 编的 `ACE111A4…`（12-10 装）。

### 16. 首次公开发布 0.3.0（12 月 20 日推送日）

- 2026-12-11 改（第 30 项收尾，用户在对话里选，“已答复（2026-12-11）”S、T）：首次公开发布 main，版本号 0.3.0（Rust 版加上更新日志“0.3.0（未发布）”那批改动）；0.2.0 不公开发布，`release-0.2` 分支的步骤作废（分支和 `work/release-0.2` 留着备查）。第 28、29 项（和确认后的第 31 项）在 12-20 前做完就一起发，没做完的进 0.4.0。旧原文（12-07 的上传清单和扫描、12-08 的提交作者改写和 `release-0.2` 发布预备）在 `plan-history.md` 的“第 16、27、30 项”一节。
- 推送日之前做（不推送）：版本号改到 0.3.0（`src/dbmcp/__init__.py`、`rust/Cargo.toml`、`daz/plugin/CMakeLists.txt`、Blender 扩展的 manifest）；重编 DAZ 插件和 Blender 扩展，经同意把新插件装进真实 DAZ（用户点 UAC，装前备份）；`build_release.py` 打 0.3.0 包；重跑第 6 项（带 DAZ）、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器和 `tools/codex_lease_check.py`；更新日志的 0.2.0 一节注明没有公开发布。
- 推送日当天，经用户在对话里批准：更新日志写上日期、重打发布包 → 给用户看最终上传清单和个人信息扫描（12-07 的扫描只剩 `E:/game` 一处交用户定）→ 建仓库（公开，建在 Dean20030514 名下，见待答问题 B）、推送、打 `v0.3.0` 标签、发 Release → 推送成功后删掉 `refs/original/refs/heads/main`（12-08 改写提交作者时留下的旧历史；之后的提交都已用 noreply 地址）。
- 验收：上传清单和扫描结果给用户过目；`accept_item6.py`（带 DAZ）、第 12 项和两个客户端检查全过；`build_release.py` 照旧校验版本、更新日志和第三方许可表。
- 2026-12-11 加（用户选“0.3.0 发布预备”，含和公开 Ferry 对齐）：Ferry 12-20 在 `a12ed97` 发 0.3.0（格式 0.11），本项目要 Ferry 主线新接口的选项（`all_cameras`、`all_lights`、`set_camera`、`set_world`，和第 31、33、34 项加的）在公开的 Ferry 上会被拒；README、《安装与使用》和工具说明写清哪些选项要更新的 Ferry（见待答问题 W），《安装与使用》第 10 行的“DazBlenderBridge 0.2.0 或更新”改成和 README 一致。
- 2026-12-11 Ferry 来信（它的 0.4.0 已在本地备好，`e410500`，没推送），改变了上一条的前提：
  - Ferry 计划 12-20（推送日，每步由它的用户确认）同时发 `v0.3.0` 和 `v0.4.0`，0.4.0 是最新版、当天取代 0.3.0。所以公开的 Ferry 会有 0.4.0，第 31、33、34 项和 `all_cameras` 等选项在它上面能用。
  - 交换格式 0.11（Ferry 0.3.0）和 0.12（0.4.0）互相拒绝对方的包（主版本为 0 时要求次版本相同）：DAZ 和 Blender 两边必须装同一版 Ferry。本项目的检查（Blender 端 `BRIDGE_MIN` 0.2.0，DAZ 端 `BRIDGE_UPDATES` 0.3.0）放得过混装，混装时到格式检查才拒绝（`bridge.py` 的 `read_manifest`：“export it again with the DazBlenderBridge Daz scripts that match”）。README、CHANGELOG 写的是“Ferry 0.3.0 或更新”，《安装与使用》写的是“0.2.0 或更新”。怎么写见待答问题 AA。
  - 0.3.0 以来 Ferry 公开接口的变化（`a12ed97..e410500`）和本项目的对应：相机、灯光、世界（19.1、19.2）已跟进；相机回 DAZ（19.3）是第 34 项；衣服选项（20）是第 31 项；身材组（21.1）和身材送回 DAZ（21.2c）是第 33 项；17.2–17.4、18.2 和 21.2 的实机修正（`3b78ceb`，限位通道不再给警告）只改 Ferry 内部行为，本项目的测试不匹配限位警告（12-11 查过），验收比的是 Ferry 自己同一调用的输出。
  - Ferry 0.4.0 的 DAZ 发布验收要把真实环境里的 Ferry 0.3.0 卸掉一阵再装 0.4.0（每步问它的用户，12-11 还没开始）。卸掉期间要真实环境里有 Ferry 的实测找不到它；它和本项要把新插件装进真实 DAZ 的步骤都写 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`，开工前先和 Ferry 的会话对好时间，不同时进行。12-11 两边约定：Ferry 动真实环境（卸 0.3.0、把 0.4.0 的 DLL 拷进 plugins、在隔离的 Bx 实例里跑 DAZ 部分的发布验收、经它的用户同意装 0.4.0）前后各发一条消息给本项目会话；本项目装 `dsp_DazBlenderMCP.dll` 前先通知 Ferry 的会话，装完再报一次，没报完它就等着；它开始了还没报结束时，本项目也等。12-11 当天它做完了（经它的用户同意）：卸掉 0.3.0，plugins 里换成 0.4.0 的 DLL（SHA-256 `29DED2AC…`），隔离 Bx 实例里的 DAZ 发布验收通过，再把 0.4.0 装进真实环境（脚本 5 个在第一个内容目录的 `Scripts\DazBlenderBridge`，`dbb_bridge` 0.4.0 在真实 Blender 5.2、5.3 启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）；`dazblender_mcp` 两边仍启用。它说 12-20 之前不再动真实环境。真实环境里本项目装的还是第 31、33 项之前的开发版：Blender 端 `export_to_daz` 不调 `shape_sent`，在 Blender 里应用过身材后从 Blender 送回 DAZ，下次会重发身材、DAZ 发回的姿势更新被拒，到第 33 项装上为止。
  - 重跑验收要固定的 Ferry 快照时用 `git archive e410500`（它说接口到此为止）。

### 第 27、30 项（已完成）

来由、做法、进展和实测记录 2026-12-11 原样移到了 [`plan-history.md`](plan-history.md) 的“第 16、27、30 项”一节。第 27–30 项 2026-12-10 起草、同日确认（“已答复（2026-12-10）”）；第 28、29 项还没做完，留在下面。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 27 | 用 Ferry `a2dcc68`（格式 0.12）全面联测：5a–5d、12、19、24、25 在 Blender 5.2.5、5.3.1 上全过（`6dec938`）。5b、5d 的检查改成先用姿势资源的 `shown` 覆盖预设值（Ferry `70fa29e` 起预设写骨骼自己的值）。插件 `ACE111A4` 经同意装进真实 DAZ。 | — | `daz-runs/item5a-20261210-223331.json`、`blender-runs/item5a-20261210-223550`、`daz-runs/item5b-20261210-224159.json` |
| 30 | 服务器和安装程序改写成 Rust 的 `dbmcp.exe`：30.1 服务器（`d5e5d5a`），30.2 安装程序和照 `tomllib` 手写的 TOML 解析（`9ce4977`），30.3 发布包直接调 exe、删掉 Python 版（`add0a98`），30.4 工具定义以 `protocol/tools-<app>.json` 为源（`c48faf7`）。两段固定会话和 Python 版逐字节相同（`tests/golden/session-<app>.txt`）。 | S1 | `accept_item6.py` 50 项、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器、`tools/codex_lease_check.py`（见历史） |

### 28. 支持 Claude 桌面版（2026-12-11 完成）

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
  - 2026-12-11 用户重启了桌面版（08:49 启动，晚于 04:35 的安装），打开自己的 DAZ Studio 和 Blender 后，经用户要求在桌面版的“代码”标签页（走 Claude Code 的登记，命令同是 `%USERPROFILE%\.dazblendermcp\server\dbmcp.exe`）里调了两边的 `get_app_info`：DAZ Studio 6.26.2026.30901、插件 0.2.0；Blender 5.3.1、扩展 0.2.0；没有版本提醒。两个程序没开时两边都回“没有找到正在监听的 …”，带自检命令。桌面版的 MCP 日志文件夹（`Claude-Data\claude_*\logs`）是空的，没法从日志看出聊天那边的连接。还剩：在桌面版的一次聊天（不是“代码”标签页）里调一次，确认走桌面版自己的登记。
  - 完成（2026-12-11）：用户关掉再打开 DAZ Studio 和 Blender（10:34），在桌面版的一次聊天里调了两边的 `get_app_info`（截图）：DAZ Studio 6.26.2026.30901、插件 0.2.0、pid 31148；Blender 5.3.1、扩展 0.2.0、pid 39684，带界面；两边原始脚本关着、信箱同为 `%USERPROFILE%\.dazblendermcp\mailbox`。进程号和信箱里的在线记录 `daz-31148.json`、`blender-39684.json` 对得上。

### 29. 按调研结果简便化（用户选了 a–d 四条都做，写在 Rust 的服务器和安装程序里；2026-12-11 完成）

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
  - d 的做法（2026-12-11 调研后补，调研第二十三节）：工具脚本在 `doRender()` 的嵌套事件循环里用 `DzTimer` 查标记，先 `isRendering()` 再 `killRender()`（只管 Iray，Filament/OpenGL 不在内，规格写明）；Iray 停下要几秒，真正结束前 `wait_for_job` 报“正在停止”；最终状态按标记定，不靠 `doRender()` 的返回值；取消后输出文件有没有、是什么样，实测后在结果里如实说；任务开始和结束时都删 `.stop`；重复取消无害，没有在渲染时明说。客户端在转任务前发 `notifications/cancelled` 时放标记、不回复（Claude Code 收到迟到的回复会断开 stdio，#51073），已经做完的结果丢掉；请求 id 按原样比（可能是 0 或字符串），不认识的不报错。Claude Code 转后台再停止不一定发取消（#104714），所以 `cancel` 照做。
  - d 探测（2026-12-11，`tests/daz/probe_render_stop.dsa`，隔离实例 McStop，记录 `work\daz-runs\20261211-093323-Stop\`）：`DzTimer` 在 `doRender()` 期间每 0.25 s 照常触发；空场景 Iray（关掉收敛、时限 60 s）渲染 5 s 时 `killRender()`，0.17 s 后停下，Iray 还在准备时（第一次触发，0.24 s）调用也在 0.9 s 内停下；两次 `doRender()` 都返回 false，输出文件都在（320×240，能读）；没在渲染时调用 `killRender()` 不报错、没影响。
  - d 完成（代码）：规格 M17（新）、S12、S17、D10、B11、M14 和信箱的目录说明同步。信箱加 `<id>.stop`：服务器只在请求还在时放，拿到回执后删；DAZ 的 `render_image` 在渲染前看到标记就不渲染（`stopped` true、`file` null），渲染时由 `DzTimer` 每 0.25 s 查一次、`isRendering()` 时 `killRender()` 一次，结果按是否真的叫停定（不看 `doRender()` 的返回值），`stopped` true 加 Iray 写出的文件和预览；结束时删标记。服务器：工具定义的 `_stop` 标出能中止的工具（只有 DAZ 的 `render_image`）；`notifications/cancelled` 时请求已被认领就放标记，照旧不回复；DAZ 的 `wait_for_job` 加 `cancel`（Blender 的没有），能中止的任务放标记后照常等，停下前回 `status` `stopping`；已经完成的任务照给结果并说明没有中止；不能中止的报错、任务留着。插件的 C++ 没改：标记路径由脚本按 `resultsDir`（`<信箱>/results/<id>`）和 `pid` 算出。和调研第二十三节的出入：没有在任务开始时删 `.stop`（标记按请求 id 分开，不会停掉下一次渲染；开始时删反而会丢掉认领后马上来的取消），改成开始前看到标记就不渲染。
  - 测试：Rust 单元测试 2 条（`stop_markers`、`a_cancelled_wait_says_whether_it_was_claimed`，共 62 条）；`test_server` 2 条（`test_cancelling_a_job`、`test_cancelling_a_call_stops_it`，假渲染工具 `draw`），负向对照 6 处（取消不放标记、不能中止的不拒绝、没有 `stopping`、太晚不说明、回执后不删标记、`wait_for_job` 不放标记）都变红；`test_daz_tools.test_render_image_stops`（桩加 `DzTimer`、`connect`、`killRender`、`DzFile.remove`），负向对照 5 处（渲染前不查、计时器不启动、按 `doRender()` 定结果、不删标记、不叫停）都变红。工具定义：DAZ 的 `wait_for_job` 加 `cancel`，`readOnlyHint` 改 false（它能中止渲染；Codex 只在 `destructiveHint`/`openWorldHint` 时问，不多问）；`tools/list` DAZ 19,949 → 20,096 字符（模型读到的 16,499 → 16,645），预算按待答问题 X 的答复提到 20,100 和 16,650。
  - d 隔离实测（2026-12-11，`tests/daz/check_item29d.py`，实例 McItem29d，装着的插件 `ACE111A4` 加 `-RepoScripts`，记录 `work\daz-runs\20261211-095000-Item29d\`）14 项全过：载入 Genesis 9 后 1280×720、`max_seconds` 600 的 Iray 渲染 50 s 转成任务，`wait_for_job` 加 `cancel` 后 0.7 s 拿到 `stopped` true 的结果（文件是渲染了 50.6 s 的画面，带预览）；另一次渲染 5 s 时发 `notifications/cancelled`，0.8 s 后 DAZ 空闲，调用没有回复，文件已写出；两次都没留下 `.stop`；之后服务器和 DAZ 照常应答。命令登记在 `acceptance.md`。

### 31. Blender 做的衣服送回 DAZ 时可选平滑、面组和内容类型（2026-12-11 起草，同日确认；同日完成）

- 来由：Ferry `6bf028e`（它的第 20 项，交换格式 0.12）起，Blender 做的衣服送回 DAZ 时默认加 DAZ 的网格平滑（Base Shape Matching、2 次迭代、和人物碰撞、碰撞 3 次），还能选保留 Blender 的面组、设内容类型（Follower/Wardrobe…）；清单里不写这几项时照旧载入。本项目的 `export_to_daz`、`send_to_daz` 不暴露这些选项，只能用 Ferry 的默认值。用户 12-11 选“排进规划，29 之后做”。
- 做法：`export_to_daz`（和 `send_to_daz` 的导出那一步）加可选参数：平滑（开关，以及 Ferry 允许的类型、迭代次数、碰撞、碰撞迭代）、面组（人物的或 Blender 的）、内容类型，传给 Ferry 写进清单；Ferry 不认得这些选项（交换格式 0.12 以前）时拒绝并提示装新版 Ferry。`load_from_blender` 的结果带上 DAZ 端读回的平滑设置。参数怎么分（一个对象还是几个平铺参数）和选项名，开工时读 Ferry 的 `format/SPEC.md` 和 `plan_clothing` 再定；参数说明要在工具定义的预算内。
- 验收：单元测试和负向对照（选项写进清单、旧 Ferry 被拒）；第 5b 项验收在 5.2.5、5.3.1 上加“关平滑”和“保留 Blender 面组”两组；规格（B14、D12）和更新日志同步。
- 2026-12-11 调研后补（调研第二十三节“Ferry 的本地接口”）：Ferry 的 `plan_clothing(..., smoothing=DEFAULT_SMOOTHING, face_groups="figure", content_type="Follower/Wardrobe")`，`smoothing` 是 `{type, iterations, collide, collision_iterations}` 或 `None`（不加平滑）；版本号仍是 0.3.0，按 `plan_clothing` 的签名里有没有 `smoothing` 探测，不按版本。DAZ 端 `clothing[]` 的结果多 `smoothing`、`content_type`，接进 `clothingRow`。用户 12-11 选了本轮做（草稿随第 32–38 项一起确认）。
- 进度（2026-12-11）：
  - 参数：`export_to_daz` 加三个平铺参数（`send_to_daz` 的 `export` 照用）。`smoothing` 是布尔或对象：`true`（默认）用 Ferry 的默认平滑，`false` 不加，对象（`type`、`iterations`、`collide`、`collision_iterations`）只改给出的几项、其余取 `plan_clothing` 签名里的默认值；`face_groups` 是 `figure`/`blender`；`content_type` 限定以 `Follower/Wardrobe` 开头（细的格式由 Ferry 校验，报错原样转给模型）。只有给了的才传给 `plan_clothing`，不给时照旧用 Ferry 自己的默认值；`plan_clothing` 签名里没有给出的选项时报 `failed`，提示装 Ferry 0.4.0 或更新（和相机、灯光的提示一致；Ferry 的插件版本号还写着 0.3.0，格式已是 0.12）。导出结果里衣服那一行带上清单里的这三项；`load_from_blender` 的衣服行带上 Ferry 读回的平滑（启用、类型、迭代、碰撞对象、碰撞迭代、交互更新）和内容类型，旧 Ferry 不给就不列。和原文的出入：原文写“保留 Blender 的面组”，Ferry 实际保留的是衣服自己的一个面组（以对象名命名，Blender 4.0 起没有面映射），工具说明、规格和更新日志按实际写。
  - 测试：`test_blender_ext.test_clothing_options`（新旧两种 `plan_clothing` 签名、平滑的合并、结果行），参数检查的好坏例子，和 Ferry `schema.py` 的平滑类型、面组列表对照；`test_daz_tools` 的 `load_from_blender` 加新旧两种 Ferry 的衣服结果。负向对照 10 处（旧 Ferry 不拒绝、`false` 不传 `None`、对象替换默认值、改动 Ferry 的默认值、导出不传选项、结果行不带、人物导出也收这些选项、DAZ 行不带平滑、总带内容类型、丢掉碰撞对象）都变红。工具定义：Blender `tools/list` 22,535 → 23,382 字符（模型读到的 18,952 → 19,799），预算按待答问题 X 的答复提到 23,390 和 19,800。
  - 规格 B14、D12，更新日志同步。第 5b 项验收加“衣服选项”组：Blender 端再导出两次（关平滑；保留自己的面组、内容类型 `Follower/Wardrobe/Shirt`、平滑迭代 4 次），和 Ferry 的 `plan_clothing` 同参数的结果逐文件比对，超范围的选项被拒且不写文件；DAZ 端载入这两个包，核对读回的平滑、内容类型和面组，默认那个包也核对 Ferry 的默认平滑。
  - 实测（2026-12-11，Ferry 用它最新提交 `235f91a` 的 `git archive` 快照 `work\bridge-235f91a`，它的工作区有别的会话没提交的改动）：Blender 端 `work\blender-runs\item5b-20261211-101406` 59 项全过（5.2.5、5.3.1）；DAZ 端 `work\daz-runs\item5b-20261211-101501.json` 32 项全过（隔离实例 McItem5b，插件 `ACE111A4` 加 `--repo-scripts`，`--only main`：`missing` 那次和本项无关，没重跑）。默认的衣服读回 Base Shape Matching、迭代 2、碰撞对象 Genesis 9、碰撞迭代 3、内容类型 `Follower/Wardrobe`；关平滑的读回 `null`，面组是 `McTop`、`spine1`–`spine3`（Transfer Utility 换上了人物的区域）；保留面组的只有 `McTop` 一个面组、迭代 4、内容类型 `Follower/Wardrobe/Shirt`。前一次 Blender 端（`item5b-20261211-101248`）没先编译 `dbmcp.exe`，服务器还是旧的工具定义、不认 `smoothing`，作废。

### 第 32–38 项（2026-12-11 起草，同日已确认）

- 来由：用户 2026-12-11 在对话里选了本轮做：规划里的第 29d、16（0.3.0 发布预备）、31 项；新候选全选（跟进 Ferry 身材滑块、相机回 DAZ、batch、公开后加 CI）；升级 Codex 到 0.177.1、清理 `work/`；Rust 重构候选选“都重构”（构建和驱动脚本、对着 exe 的黑盒测试；起草时建议都不重构）。见“已答复（2026-12-11 第二组）”。调研见 `docs/调研-2026-12.md` 第二十三节。
- 顺序（用户选“功能先”，待答问题 Z）：32 → 29d → 31 → 33 → 34 → 35 → 第 16 项推送日之前的步骤（12-18 前开始）→ 12-20 发布 → 36 → 37 → 38（下一个推送日 12-30 推上去）。
  - 功能先做，赶 12-20 的 0.3.0；Rust 重构用户看不见，放在发布之后，免得发布前测试大换血。代价：29d、31、33–35 新加的测试先写成 Python，第 37 项再移植一遍（估计几百行）。
  - 没选的顺序：先做 36、37（新功能的测试直接写成 Rust），代价是这些功能多半赶不上 12-20。见待答问题 Z。
  - 12-20 前做不完的进 0.4.0（第 16 项已定）。
- Ferry：第 31、33、34 项要 Ferry 主线的新接口（格式 0.12，版本号仍写 0.3.0），Ferry 的规划 12-20 只发 0.3.0（格式 0.11），0.4.0 发布另问（12-11 Ferry 来信改为 12-20 同时发 0.3.0 和 0.4.0，见第 16 项）。三项都按功能探测（不按版本号），Ferry 没有时清楚地拒绝、说要更新的 Ferry。实测用 Ferry 开工时最新提交的 `git archive` 快照（它的会话可能正在改工作区）。见待答问题 W。
- 工具定义预算现在几乎用满（`tools/list` DAZ 19,949/19,950、Blender 22,535/22,540 字符；模型读到的 16,499/16,500、18,952/18,960）。本轮的新参数和 batch 估计 DAZ 加约 1,500、Blender 加约 2,500 字符。见待答问题 X。

### 32. 升级 Codex，清理 `work/`（2026-12-11 完成）

- Codex：本机 0.174.0 是 npm 全局装的，升到 0.177.1（`npm i -g @openai/codex@0.177.1`），再跑 `tools/codex_lease_check.py`。
- `work/`（约 6.1 GB）：先列清单给用户过目，同意后删：
  - 作废的工作树和分支：`work/release-0.2`（`release-0.2`，`476af2a`）、`work/item24`（`item24`，`c60bf08`）。删前把两个分支打成 git bundle，放进 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211\`，`git bundle verify` 通过再删。
  - `daz-runs`、`blender-runs` 里没被 `plan.md`、`plan-history.md`、`acceptance.md`、更新日志引用的运行目录（约 3.2 GB、0.9 GB）；被引用的记录和它们的目录留着。`bridge-*` 快照只留最新的一份。
- 验收：bundle 校验通过；`git worktree list` 只剩主工作区；`work/` 前后的大小写进进展；核对脚本按文档里的引用逐个查，被引用的都还在（负向对照：清单里混进一个被引用的，脚本报出它）；`codex_lease_check.py` 在 0.177.1 上退出码 0。
- 进展（2026-12-11，完成）：
  - Codex：`npm i -g @openai/codex@0.177.1` 退出码 0，`codex --version` 是 `codex-cli 0.177.1`；`codex_lease_check.py` 6 项全过、退出码 0（`work\codex-lease-20261211-092327`）。
  - 清单 `work\cleanup-20261211.txt`，用户 12-11 同意“照清单删”。两个分支打成 bundle（`item24.bundle` 是 `c60bf08`，已并入 main；`release-0.2.bundle` 是 `476af2a`，带两个没进 main 的 0.2.0 发版提交 `a966f35`、`476af2a`），`git bundle verify` 都通过。文档引用、只在工作树 `work/` 里的 21 份记录移到主 `work/` 的同一位置（`tool-choice\20261208-220530-after-item24-descriptions.json` 主 `work/` 已有、内容相同，没移）；然后 `git worktree remove`（不加 force）删掉两个工作树，删掉两个分支，`git worktree list` 只剩主工作区。文档引用的 `daz-runs/20261207-012608-Anim` 清理前就哪里都没有。
  - 删掉 110 项（3.11 GB）：没被引用的 `daz-runs`、`blender-runs` 运行目录和旧的 `bridge-1e8d4b0`、`bridge-a2dcc68`。`work/` 约 6.4 GB（工作树 1.73 GB 加上主 `work/` 4.66 GB）→ 1.55 GB；留下 `daz-runs` 16 个目录和全部记录 JSON、`blender-runs` 36 个目录、`bridge-db27837`。
  - 核对：删前用一次性脚本（会话临时目录里，没进仓库）按现在的文档逐个重查删除清单（时间戳、路径名、位置、最新快照），退出码 0。负向对照：被引用的 `daz-runs/20261209-071839-Item5a`、运行目录以外的 `work/item24`、最新快照 `bridge-db27837` 混进清单都被报出。它还报出 `plan-history.md` 提到的 `work\bridge-a2dcc68`（12-10 实测用的 Ferry 快照）：`a2dcc68` 在 Ferry 的 main 上，`git archive a2dcc68` 能重做，照清单删了；不在 Ferry main 上的快照不放行（也做了对照）。

### 33. 跟进 Ferry 的身材滑块

- 现状：Ferry `6b6ae58`（它的 21.1）起 `shapeGroups(nodes)` 列出身材组（`[{key, count, morphs, bytes, helpers}]`，键形如 `/Actor/Head/Face`），它们的键和表情滑块组一样放进 `exportPackage` 的 `sliders`；`sliderGroups` 不再含它们。本项目 `export_to_blender` 的 `sliders` 只按 `sliderGroups` 核对（`dbmcp_tools.dsa` 的 `sliderKeys`），身材组的键现在会被拒。
- 做法：有 `shapeGroups` 时 `sliders` 也认身材组的键（写法照现在表情滑块组的，开工时核对两种键不会撞）；`"all"` 不含身材组（每组让包大约一半、导入慢约 4 倍，Ferry 自己默认不勾），要身材组得逐个写；`update: "sliders"` 带身材组时事先拒绝并说明（现在报的是“没有导出东西”）。模型从哪里知道有哪些身材组，照现在表情滑块组的告诉方式做。Ferry 没有 `shapeGroups` 时，身材组键报“要更新的 Ferry”。
- 验收：DAZ 工具脚本的 Node 测试（`tests/daz_stub.js` 加 `shapeGroups`）和负向对照；规格 D11、工具说明同步；隔离实测：G9 带一个身材组发到 Blender 5.2.5、5.3.1，导入后拨这个滑块网格跟着变。
- 范围扩大（2026-12-11，用户在对话里选“并进第 33 项”）：Ferry 的会话通知，它的 21.2c（`372cfca`，本地 main 未推送，交换格式仍是 0.12，和它本轮未发布的同一次升级合并）改了本项目直接调用的接口，反方向（Blender 送回 DAZ）也要跟进。原因：12-20 的发布已经要求 Ferry 0.4.0（第 31 项），21.2c 若也进 0.4.0，不跟进的话用 0.4.0 从 Blender 送回 DAZ 会出两个问题：下次导出重发身材，DAZ 发回的姿势更新因“身材不同”被拒。Ferry 会话同日答复：按它的规划（它的用户 12-11 确认），21.2c 进 0.4.0，之后是它的第 24 项（0.4.0 发布准备），计划 12-20 推送日发布；都要等 21.2 实机验收通过、它的用户逐步确认，21.2c 撤出 0.4.0 或发布日期变了会再通知。它确认了下面的核对：`shape_sent` 从 0.4.0 才有，按 `hasattr` 判断着调；不调时下次导出重发身材预设，用户在 Blender 里应用过身材时 DAZ 发回的姿势更新还会被拒（报错说明原因）；DAZ 端不传 `shape` 时 `loadPackage` 默认载入身材，`shapes` 只是多出的信息。它的实机验收（隔离 DAZ、Blender 5.2/5.3）12-11 在跑。
  - 现状（12-11 只读核对）：骨架的身材滑块和 DAZ 已知的身材不同时，Ferry 的 `plan_export` 对任何带骨架的导出都多写一个身材预设 `<content_dir>/People/<人物 label>/Shapes/<author>/<label> shape.duf`，manifest 在姿势之前加一项 `type: "shape"`（`target_geometry_url`、`value` 为 null），`report["shape"] = {sliders, sent, warnings}`。`bridge.py` 的 `export_to_daz` 自己调 `plan_export` 再 `write_export`（先查目标文件再写），没调 Ferry 新的 `exporter.shape_sent(obj, report)`；身材文件在 content_dir 下，已自动进“已存在要 `replace`”的检查；Blender 端没按 `type` 列白名单；`slider_values`、`set_daz_shape` 本项目没用到。DAZ 端 `load_from_blender` 的 `LOAD_KINDS` 没有 `shape`，身材资产照样交给 `loadPackage` 按它的默认值载入，但结果不列身材，也没有开关。
  - 做法：Blender 端 `write_export` 成功后，Ferry 有 `shape_sent` 就调（照第 31 项按函数是否存在判断，旧版不调），`report["shape"]["warnings"]` 并进结果的 warnings，结果加 `shape`（写入的滑块数、发出的滑块）。DAZ 端 `load_from_blender` 加 `shape` 开关（默认 true，`LOAD_KINDS` 加 `shape`，交给 `loadPackage`），结果加 `shapes` 行（`name`、`figure`、`channels`、`sliders`、`changed`、`unlocked`，旧版 Ferry 的结果没有就不列），“没有可载入的”提示带上身材。规格 B14、D12，工具说明同步；工具定义预算按实测提高。
  - 验收：`test_blender_ext` 覆盖有、无 `shape_sent` 两种 Ferry 和警告合并；`test_daz_tools` 覆盖 `shapes` 行和 `shape: false`；负向对照（去掉 `shape_sent` 调用、去掉 `shape` 过滤）测试变红。实测用 Ferry 含 21.2c 的最新提交的 `git archive` 快照：Blender 5.2.5、5.3.1 导入 G9 后拨身材滑块再 `export_to_daz`，包里有身材资产，再导一次不重发；隔离 DAZ 里 `load_from_blender` 载入身材并列出，之后 `send_to_blender` 带 `update: "pose"` 不被拒。

### 34. 相机回 DAZ

- 现状：Ferry `6bfb697`（它的 19.3）起，Blender 端 `plan_export(..., cameras=())`、只送相机的 `plan_cameras(...)`（不要 `content_dir`），DAZ 端 `loadPackage` 认 `cameras`、`camera` 两个选项，结果多 `cameras[]` 和 `scene`；视口相机和渲染尺寸不在撤销里。
- 做法：Blender `export_to_daz`（和 `send_to_daz`）加 `cameras`（相机物体名的列表）：有人物时经 `plan_export`，只有相机时经 `plan_cameras`，`camera_warnings` 并进 `warnings`。DAZ `load_from_blender`（和 `send_to_daz` 的 `import`）加 `cameras`（默认载入）和 `set_camera`（照 B13 的命名，传给载入器的 `camera`），结果带相机和 `scene`；只有相机的包不再报“没有可载入的”；时间轴快照算上有动画的相机；载入失败时视口相机和渲染尺寸是恢复还是只在说明里写明，开工时实测后定（写进 D12）。Ferry 没有这些接口时清楚地拒绝。
- 验收：Blender 扩展测试和 DAZ Node 测试，负向对照；规格 B14、D12、S18 同步；隔离实测：Blender 5.2.5、5.3.1 各送一次“人物加相机”和“只有相机”到隔离 DAZ，相机的焦距、位置、渲染尺寸在 Ferry 19.3 验收的容差内。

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
- 验收：每个子命令做的事和旧脚本相同：`build-release` 打的发布包和旧脚本打的逐文件相同（zip 里的时间戳除外）、SHA-256 文件格式相同；`check` 跑出同样的测试数；`daz-run` 在隔离 DAZ 里跑一次第 2 项验收并清理干净；`claude-code-check` 两个服务器各一次；`build-daz-plugin` 编出的插件 C++ 测试通过。负向对照：zip 里写错一个 CRC，Python 的 `zipfile` 和 Blender 的 `extension validate` 报错。

### 37. 黑盒测试改成 Rust 集成测试（单独一次改动，可分批）

- 范围：对着 exe 的单元级黑盒测试约 3,000 行：`test_server`、`test_send`、`test_stdio`、`test_parity` 和 `parity_session.py`（金样不变）、`test_installer`、`test_tool_definitions`（含写 `tool_schemas.json` 的 `--update`）、`test_release`（随第 36 项进 xtask），以及只给它们用的辅助（`exe_server.py`、`long_call.py`、`tooldefs.py` 的相应部分）→ `rust/tests/*.rs`。分批时每批交付那部分的 Python 已删掉。
- 2026-12-11 扩大（用户选“第 37 项一并改”，待答问题 Y）：实测验收的驱动和检查脚本（`tests/blender/accept_*.py`、`claude_item11.py`，`tests/daz/accept_*.py`、`check_*.py`，`tests/install/*.py`，和它们用的 `mcp_client.py`、`anim_preset.py`、`tooldefs.py` 等，约 1 万行）也改成 Rust（`xtask` 的子命令或 `rust/tests` 里默认跳过的实测）。宿主语言的留着：在 Blender 里运行的场景脚本（`tests/blender/*_scene.py`，要 `bpy`）、DAZ 脚本（`tests/daz/*.dsa`）。验收另加：每项实测用新的 Rust 驱动重跑一遍（第 2–5d、9、11–13、19、22、24、25、29 项和第 6 项，Blender 5.2.5、5.3.1），结果和最近一次 Python 驱动的记录逐项对上；这一批按实测项分批交付，每批删掉对应的 Python。代价：工作量约是只改单元级黑盒测试的三倍，重跑实测要好几个小时的 DAZ 和 Blender。
- 留 Python 的：Blender 扩展和它带的模块的测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`：要在 Blender 自带的 Python 上跑）；DAZ 工具脚本的 Node 测试（`test_daz_tools`）；`test_spec_sync`、`test_license_headers`（查文档和文件头，不是黑盒测试）；`test_toml_cases.py`（用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python）；假 DAZ/Blender `fakeapp.py`（它代表 Python 的 Blender 端，用的就是扩展里的 `mailbox.py`，Rust 测试起它，所以跑测试仍要 Python）。
- 做法：`CARGO_BIN_EXE_dbmcp` 起 exe，读线程按 id 等回复；每个测试一个临时目录；金样比较带重写开关；只用标准库和现有三个 crate（不加开发依赖）；测试名带规则编号，`test_spec_sync` 照旧扫 Rust 测试。
- 验收：移植前后测试和断言一一对应（对照表写进进展）；不删测试、不放宽断言；负向对照：照 Python 版当时的负向对照各改一处，Rust 测试变红；`cargo xtask check` 全过。

### 38. 公开后加 CI

- 做法：`.github/workflows/ci.yml`，`windows-latest` 一个 job（公开仓库的标准 runner 不计费；`dbmcp.exe` 只能在 Windows 上编和测），`timeout-minutes: 20`，`permissions: contents: read`，`concurrency` 取消同分支的旧运行；触发：推到 main（`paths-ignore` 文档）、每月 1 日（`cron: '17 3 1 * *'`）、手动。步骤：checkout、`setup-python` 3.13（代替 Blender 自带的 Python）、Rust 缓存、`cargo xtask check --ci`（编 exe、跑 Rust 和 Python 测试；不起 Blender，不编 DAZ 插件：CI 上没有 DAZ SDK）。action 用开工时的最新版（12-11：`actions/checkout` v7.0.1、`actions/setup-python` v7.1.0、`Swatinem/rust-cache` v2.9.3）。
- 验收：本地照同样的步骤跑一遍，一个测试故意失败时 `check --ci` 退出码非 0（负向对照）；推送日推上去后第一次运行通过。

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

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-11：当时列的候选用户全选了，排成第 32–38 项（清理 `work/` 和升级 Codex 第 32 项，身材滑块第 33 项，相机回 DAZ 第 34 项，两项 Rust 重构第 36、37 项，CI 第 38 项，和公开 Ferry 对齐并进第 16 项）；原文移到 `plan-history.md`“第 16、27、30 项”一节末尾。没选的只剩依赖里的两条：Claude Code 2.1.337 落后于 2.1.345（它自己更新）；Blender 5.2.6 计划 12-15 发布，出来后再问。

12-08 的那几封来信原样移到了 `plan-history.md`（都已由第 25 项处理）。

## 待答问题

- AA.（2026-12-11，第 16 项，Ferry 来信后）Ferry 0.3.0 和 0.4.0 互相拒绝对方的包、两边要装同一版，12-20 两版同时发、0.4.0 为最新。本项目对 Ferry 版本怎么要求：
  - 建议：文档（README、《安装与使用》、CHANGELOG）写“DAZ 和 Blender 两边装同一版 Ferry；0.4.0 能用全部功能，0.3.0 只能用其中一部分”，代码照旧按功能探测、旧版清楚拒绝。代价最小，Ferry 0.4.0 推迟发布也不受影响。
  - 另一种：直接要求 Ferry 0.4.0（两边的最低版本提到 0.4.0），删掉第 31、33、34 项和 `update` 的按功能探测分支，代码和说明更简单；代价是 Ferry 0.4.0 如果没在 12-20 发出来，本项目就要求一个还没公开的版本。
- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
