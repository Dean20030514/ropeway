# 规划

> 状态：**已确认**（2026-12-05）。同日起草，用户对 8 个待答问题选择“按你的推荐定”；随后按新事实修订（DAZ 端改用本项目自己的 C++ 插件，见“已答复”第 1、8 条），用户在对话里选择“修订并确认规划，做第 1 项”。
>
> 2026-12-07 新增第 6 项“发布收尾”和第 8–10 项，同日**已确认**：用户在对话里选了本轮做“第二批工具”“工具说明瘦身 + README 整理”“发布准备”“补测安装的未实测项”四件事；对草稿的问题选择四组工具全做、“预览 + 一次性令牌”、“新文件直存，覆盖要确认”，并选择“确认，先做 Blender”（见“已答复”2026-12-07）。顺序：第 8 项 → 第 9 项（9a Blender、9b DAZ）→ 第 6 项发布收尾 → 第 10 项。
>
> 2026-12-07 起草第 11–14 项，同日**已确认**：用户在对话里对待答问题 C、D、E 都选了推荐的答案，并选“确认，先做第 11 项”（见“已答复”2026-12-07 第二组）。顺序：第 11 → 12 → 13 → 14 项。

内容来自用户 2026-12-05 在对话里的话和选择（“完全摆脱” DazScriptServer 和它的 API 令牌，自己做 AI to DAZ 和 AI to Blender；一个仓库 `DazBlenderMCP`；GPL-3.0-or-later；本轮先建项目骨架；8 个待答问题按推荐定），DazBlenderBridge 规划里的相关决定（第 7 项的信箱通道按能给本项目复用来设计），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的选择写成文末的待答问题。

## 目标

1. 让 AI 助手经 MCP 操作 DAZ Studio 6（“AI to DAZ”）和 Blender 5.x（“AI to Blender”）。
2. 完全不依赖 DazScriptServer 和它所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥（包括 Blender Lab 官方的 MCP 服务器）。
3. 通道和 DazBlenderBridge 第 7 项的一键发送共用一种格式（它的规划写明，第 7 项的通道按能给本项目复用来设计）。

## 现状（2026-12-05）

- 只有骨架：`AGENTS.md`、`CLAUDE.md`、`README.md`、`LICENSE`（GPL-3.0）、调研报告和本规划草稿。git 已初始化，没有提交，没有 remote。
- DazBlenderBridge 第 7 项已完成并提交（`6789f20`）：信箱规格（它的 `format/SPEC.md` “Mailbox”，信箱格式 0.1）、Python 参考实现 `src/dbb_format/mailbox.py`、Blender 端监听，以及 DAZ 端的 C++ 插件 `dsp_DazBlenderBridge.dll`（DS6 SDK 6.26.2026.27900，VS 2026 加 Qt 6.10.3 编译；信箱核心 `daz/plugin/src/DbbMailbox.*` 只用 Qt Core，带 10 个单元测试；有弹窗、忙碌光标或正在渲染时不动）。用户已领到 SDK，插件已装进 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`。
- 本机：DAZ Studio 6.26.2026.30901（Qt 6.10.3）；Blender 5.2、5.3；Python 3.15.2；本机的 Claude 已连着 Blender Lab 官方 MCP（无认证，TCP 9876）。

## 方案

- **MCP 服务器**：一个 Python 程序，只用标准库，经 stdio 和 MCP 客户端通信，同时实现 2025-11-25（`initialize` 握手）和 2026-07-28（每个请求带 `_meta`，`server/discover`）两代协议，因为现有客户端还在用旧版。同一个程序登记成两个服务器（DAZ 一个、Blender 一个，用启动参数区分），只用其中一个时不占另一个的上下文。
- **服务器到 DAZ/Blender 的通道**：沿用 DazBlenderBridge 第 7 项的“信箱”文件夹：请求、回执、presence 都是小 JSON 文件，独占创建标记文件认领（原写“原子改名认领”，第 1 项实测改名不排他后改掉），每个 DAZ/Blender 进程有自己的 presence。不开端口、不用令牌，Blender 扩展也不需要 `network` 权限；信任边界是用户自己的文件夹。在第 7 项的 `import_package` 之外加“调用工具”的消息，大结果（截图、渲染图）写成文件、回执里给路径。
- **DAZ 端**：本项目自己的 C++ 插件 `dsp_DazBlenderMCP.dll`（DS6 SDK）监视信箱，DAZ 一开就在监听；信箱核心从 DazBlenderBridge 的 `DbbMailbox` 拷贝过来（文件头注明来源）。工具的实现都是 DAZ Script，由插件在主线程运行；有弹窗、忙碌光标或正在渲染时先不认领。（2026-12-05 改，原为“先用常驻 DAZ Script 循环，以后再加插件”，见“已答复”第 1 条。）
- **Blender 端**：一个 Blender 扩展，用 `bpy.app.timers` 轮询信箱（不开线程）；另给测试和无头使用提供 `blender -b --command` 的阻塞循环入口，因为后台模式下计时器不触发。
  - 2026-12-06 改（用户在对话里选择“加心跳线程”）：工具运行超过 5 秒时，另一个线程每 5 秒重写 presence 并标为忙，只写文件、不调 `bpy`，和 DAZ 插件的做法一致。原因：渲染占住主线程，presence 超过 20 秒不更新，服务器就当 Blender 已关掉；实测 Blender 渲染时放开 GIL（5.3 秒的 Cycles 渲染里线程最大间隔 0.26 秒）。代价：Blender 端多一个线程。没选的一条：不开线程，渲染限时压到 15 秒。
- **工具**：少而准，按档位分组，默认只开常用的一档，避免工具说明占满上下文。每个工具标只读、可撤销、破坏性三类之一；破坏性的需要确认；每次操作在 DAZ/Blender 里留一条撤销记录。原始脚本执行（DAZ Script / Python）默认关，由用户在 DAZ/Blender 端的设置里手动打开，整个会话有效；客户端自己对每次工具调用的批准照旧。不做任何联网下载；从场景读出的文本标成不可信数据并限长。
  - 档位推迟（2026-12-05，用户选择“暂不分档”）：4a 之后 DAZ 服务器 13 个工具（4b 之后 Blender 服务器 14 个），Claude Code、Codex 都按需载入工具说明，先全部提供；工具说明的总长由测试把关。以后要分档时用启动参数选，因为 Codex、Cursor 不理会运行中的工具列表变化（调研第十二节）。
- **版本**：DAZ Studio 6.26 起；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。
- **客户端**：先支持 Claude Code、Codex、Cursor；dsh 的登记方式还没查，Claude 桌面版以后再说。

## 规划项（按顺序）

### 1. 通道规格和 MCP 服务器核心

- 写通道规格 `protocol/SPEC.md`（英文）：在 DazBlenderBridge “Mailbox” 的基础上加工具调用的请求和回执、错误、超时、取消、大结果走文件。
  - 2026-12-05 改（用户在对话里选择“各自一份，规则相同”）：原写“两个仓库共用这一份格式”。设计下来两边只有文件规则相同（先写 `.tmp` 再改名、改名认领、presence 心跳），消息内容不同；两个 DAZ 插件不能共用一个收件箱；Claude、Codex 桌面版是 MSIX 打包程序，它们启动的服务器写进 AppData（含 `%TEMP%`，未核实）的文件 DAZ、Blender 可能看不到。所以本仓库的规格自成一体，写明哪几条规则与 DazBlenderBridge 信箱 0.1 相同，共用规则以后要改时两边手动同步；信箱默认放 `%USERPROFILE%\.dazblendermcp\mailbox`。
- MCP 服务器（标准库，stdio，两代协议）：`tools/list`、`tools/call`、取消；按 presence 找到正在监听的 DAZ/Blender 实例，有多个时可以指定；对方不在时立即给出清楚的错误。要放进 Blender 扩展的信箱代码在 Blender 自带的 Python 3.13 上也要能跑。
- 一个只用于测试的假应用端，模拟 DAZ/Blender 读信箱、回结果。
- 验收：
  - 自测全部通过，每条规格都有测试覆盖，并有负向对照（如往 stdout 混入非 MCP 内容、认领竞争时两个接收者、超时不撤回）会变红。
  - 用官方 Python SDK 的客户端（临时虚拟环境，不进仓库）分别按 2025-11-25 和 2026-07-28 连上服务器，列出工具，经假应用端调用成功。
  - Claude Code 用项目作用域的临时 `.mcp.json` 登记后能调用（用完删掉，不改用户的全局配置）。
- 进展（2026-12-05）：已完成，验收全部通过。
  - 规格 `protocol/SPEC.md`（信箱格式 `dazblender-mcp-mailbox` 0.1，规则 M1–M16、S1–S14）；代码 `src/dbmcp/`（`records`、`mailbox`、`catalog`、`server`），启动入口 `src/dbmcp_server.py`；假应用端 `tests/fakeapp.py`。工具先只有 `list_instances`、`use_instance`、`get_app_info` 三个，其余随第 2、3 项加。
  - 自测：`python -I tools/check.py` 在本机 Python 3.15.2 和 Blender 5.2、5.3 自带的 3.13.13 上各 48 个测试通过（1 个建符号链接的测试因权限跳过）；每条规则都有测试点名，`tests/test_spec_sync.py` 检查。负向对照：不独占的认领让两个接收者都拿到请求、认领和撤回两边都“赢”；去掉撤回后请求留在收件箱；去掉 stdout 保护后杂讯混进 stdout；规格表格或规则少测都会被同步检查发现。
  - 实测发现：DazBlenderBridge 信箱 0.1 的“改名认领、删除撤回”在 Windows 上不互斥（两个线程改名同一文件，2000 个里 940–1250 个两边都成功；改名和删除两边都成功 23–33 个）。本项目改用独占创建的标记文件 `<id>.claim` 仲裁，同样的实验重复 0 次（SPEC.md M7、M9）。经用户同意转告后，DazBlenderBridge 在 `2b8f8dc` 也改用同样的标记（它的信箱升到 0.2），两边相同的规则因此多了认领和撤回。用户随后再次确认规格“继续各自一份”（2026-12-05）：信箱位置、收件箱结构、消息内容和版本仍然不同。
  - 官方 SDK 验收：`mcp` 2.3.0（临时虚拟环境，不进仓库）的 `Client` 以 `legacy`（协商到 2025-11-25）、固定 `2026-07-28`、`auto`（先探测 discover）三种方式连上，列出工具，经假 DAZ 调通 `get_app_info`，未知工具和错误参数按规范报错，信箱无残留。
  - Claude Code 验收：`pwsh -NoProfile -File tools\claude_code_check.ps1`，Claude Code 2.1.287 启动服务器、调用 `get_app_info`，答出假 DAZ 的 pid，信箱无残留（第一次因本机 CLI 登录过期失败，用户重新登录后通过）。用的是 `--mcp-config` 临时文件加 `--strict-mcp-config`，没写项目的 `.mcp.json`：同样不碰用户配置，还省去项目服务器的信任确认，属于验收做法的细节调整。

### 2. AI to DAZ 最小可用版

- DAZ 端插件 `dsp_DazBlenderMCP.dll`：监听信箱、写 presence、在主线程运行工具的 DAZ Script、回执；工具：场景摘要、节点详情、视口截图、执行 DAZ Script（默认关）。插件装进 DAZ 的 plugins 文件夹（用户真实的 DAZ 也会载入它）前先在对话里征得同意。
- 插件认两个环境变量：`DBMCP_MAILBOX`（信箱位置，同 SPEC.md M1）和 `DBMCP_LISTEN=0`（载入但完全不监听：不写 presence、不认领）。DAZ汉化 和 DazBlenderBridge 的测试实例也会载入本插件，靠这两个变量避开（2026-12-05 加入，用户批准；原因：兄弟仓库的协调请求，见 AGENTS.md “Sibling repositories”）。DAZ 端界面在代码里用英文，由 DAZ汉化 在绘制时翻译；工具按 `getName()` 和枚举序号找节点和属性，不按标签。
- 验收（DS 6.26 独立实例）：经 MCP 调每个工具，结果与 DAZ 里直接读的一致；执行脚本关着时被拒绝；插件监听期间 DAZ 界面照常响应，Iray 渲染、模态对话框出现时监听不死锁、不丢请求（实测记录）；DAZ 没开时 MCP 调用在几秒内返回清楚的错误；设了 `DBMCP_LISTEN=0` 的实例不写 presence、不认领；DazScriptServer 的设置和令牌文件前后不变；实例文件夹和注册表键清理干净。
- 进展（2026-12-05）：已完成，验收全部通过。用户在对话里同意安装（“安装并实测”，之后选“本轮验收内都可重装”），DLL 装进了 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`；修复后共装过 5 版，最终验收用的是第 5 版（SHA-256 `26fccb30…`，DLL 内置的工具脚本）。
  - 实测验收：`python -I tests/daz/accept_item2.py` 五轮全部通过（记录 `work/daz-runs/item2-20261205-122147.json`）：tools（每个工具的结果与 DAZ 自己读到的一致，执行脚本关着时被拒）、raw（开关打开后的值、打印、报错行号、一步撤销；Iray 渲染 2.0 秒期间第二个调用 0.0 秒被以“正忙”拒绝，presence 最大间隔 2.03 秒，渲染后照常响应）、off（`DBMCP_LISTEN=0` 不写 presence、不认领）、modal（模态对话框期间报忙、不认领，关掉后恢复）、cursor（别的脚本转事件循环时调用正常返回、不死锁；它设了忙碌光标时报忙、不认领）。每轮后 DAZ 关闭时 presence 和空收件箱被删，MCP 调用几秒内返回“没有找到正在监听”；真实配置、DazScriptServer 的设置和令牌文件不变；实例文件夹和注册表键已删。“界面照常响应”没有单独测界面延迟，依据是间接的：插件空闲时每 100 ms 只查一次信箱，测试对话框的计时器按时关掉了对话框，场景脚本的事件循环照常运转。
  - 实测发现并修好的问题：①工具一结束客户端马上发下一个请求会被误判为忙（presence 还没改回空闲），改为插件先把 presence 写成实际状态再写回执（SPEC.md D2）；②DS 6.26 的 `Object.prototype` 上挂着 Qt 信号名的只读访问器（如 `selected`），对普通对象赋这些键会被静默忽略，摘要和详情里的“选中”因此一直丢失，工具脚本的结果对象改用无原型对象；③DAZ Script 6.25 起每个对象都有 `className()`，`run_daz_script` 曾把普通对象和数组误当成 DAZ 对象描述，已改。另外：脚本里的忙碌光标随脚本结束而清除，原来“工具里设光标”的测法不成立，改由场景脚本自己持有光标来测（cursor 轮）。
  - 下面是开工时的记录。
  - 插件 `daz/plugin/`：信箱核心 `DbmcpMailbox.*` 从 DazBlenderBridge 的 `DbbMailbox`（`2b8f8dc`）改写，文件头注明来源；`DbmcpPlugin.cpp` 在主线程用计时器每次认领一个请求，有弹窗、忙碌光标、进度条、渲染、载入或清空场景时不认领；presence 由单独的心跳线程写，工具长时间占住主线程（如渲染）时 presence 照常更新并标为忙，服务器不会误判 DAZ 已关。原始脚本开关是菜单 Connect > DazBlenderMCP > Allow AI Scripts (This Session)，默认关、只管本次会话，开关本身在 C++ 里把关。
  - 工具（DAZ Script，`daz/plugin/scripts/dbmcp_tools.dsa`，编进 DLL 的资源；`DBMCP_SCRIPTS` 可改用仓库里的副本调试）：`get_scene_summary`、`get_node_details`（节点可按 `#id`、完整路径、名字、标签指定，有歧义时列出候选）、`capture_viewport`（JPEG/PNG，全黑帧报错）、`run_daz_script`（每次一步撤销，出错时回行号和出错前的打印）；另有第 1 项的 `get_app_info`。规格 `protocol/SPEC.md` 新增 DAZ 端规则 D1–D5。
  - 本地检查：`python -I tools/build_daz_plugin.py` 编出插件并跑 C++ 单元测试（12 项通过，信箱样本经 Python 校验器检查）；DAZ Script 工具在 Node 下用替身对象测（`tests/daz_stub.js`、`tests/test_daz_tools.py`，没有 node 时跳过）。负向对照：对工具脚本做 6 处变异（去掉原始脚本开关、相机排到灯光前、按标签代替名字找节点、出错时不收撤销、不查全黑帧、按显示值算“已改动”），每处都有测试变红。
  - 实测工具：`tools\daz_run.ps1`（独立实例 `Mc<Name>`，从 DazBlenderBridge 的驱动改写）和 `tests/daz/accept_item2.py`（五轮：tools、raw、off、modal、cursor，对照上面的验收标准逐条记录）。

### 3. AI to Blender 最小可用版

- 扩展：监听信箱、写 presence；工具：场景摘要、物体详情、视口截图、执行 Python（默认关）。
- 验收（Blender 5.2 和 5.3 各一次，`--factory-startup` 加临时配置）：经 MCP 调每个工具，结果与直接读 `bpy` 一致；执行 Python 关着时被拒绝；同时开两个 Blender 时能分别指定；Blender 没开时 MCP 调用在几秒内返回清楚的错误；测试全程没碰用户的 Blender 配置和正在运行的 Blender。
- 进展（2026-12-05）：已完成，验收全部通过。扩展没有装进用户真实的 Blender 配置，实测用的 Blender 都由测试自己启动（5.2.3 LTS、5.3），用户的 Blender 和 Blender Lab MCP 都没碰。
  - 实测验收：`python -I tests/blender/accept_item3.py`。window 段（5.2 和 5.3 同时开，带窗口，各用 `--factory-startup` 和临时 `BLENDER_USER_RESOURCES`）47 项全过，记录 `work/blender-runs/item3-20261205-221727/check.json`；background 段（`blender -b --command dbmcp`）5.3、5.2 各 8 项全过，记录 `item3-20261205-221815`、`item3-20261205-222207`。内容：每个工具的结果与场景脚本直接读 `bpy` 的一致（摘要的树顺序、文件、活动物体和选择、截断；物体详情的变换、修改器、约束、材质、形态键、自定义属性截断；按精确名、大小写唯一名找物体，歧义时列候选，不在本场景时说明）；截图 JPEG 和 PNG 尺寸正确，PNG 里视口背景（场景脚本涂成品红）占 80%；执行 Python 关着时被拒，用户在侧栏打开后返回值和打印、报错带行号和出错前的打印、`sys.exit()` 不会关掉 Blender、一次调用一步撤销；模态操作符期间报忙，结束后恢复；工具启动的渲染马上显示忙，渲染完恢复；两个 Blender 不指定时要求 `use_instance`，指定后分别调通；Blender 退出时删掉 presence 和收件箱，之后选过实例的客户端和新客户端都在几秒内得到清楚的错误；信箱无残留，用户的 Blender 配置文件夹前后不变，别的 Blender 进程（DazBlenderBridge 会话的无头检查）没动。
  - 实测发现并修好的问题：①渲染结束后 `RENDER_OT_render` 这个模态操作符要等下一次鼠标或键盘事件才退出，没人动鼠标时 Blender 一直显示忙（5.2 和 5.3 都会），改为不算只盯渲染、烘焙任务的模态操作符，任务本身仍算忙（SPEC.md B2）；②渲染窗口是临时 screen，带着它做上下文覆盖会报错，改为跳过临时窗口；③`ImBuf.planes` 只读，去掉了赋值；④后台模式下文件里仍有 screen，截图的 poll 失败，改为先查后台模式再报错。
  - 测试本身的问题：①带窗口的 Blender 退出时把 `quit.blend` 写进系统 `%TEMP%`，那是用户“恢复上次会话”用的文件，本轮前几次实测覆盖了它（最后一次 22:08）；驱动改为给每个测试 Blender 单独设 `TEMP`/`TMP`，之后 `quit.blend` 都写在本次记录文件夹里。②新配置首次启动的 Quick Setup 欢迎窗挡住了视口，截图检查却算通过；改为在测试配置里关掉欢迎窗，并解码 PNG 核对视口背景色（负向对照：灰色图占比 0）。
  - 开工时的记录：扩展 `blender/dazblender_mcp/`（`listen.py` 监听和忙碌判断，`tools.py` 工具，`__init__.py` 偏好、3D 视图侧栏 MCP 面板和开关），`tools/build_blender_ext.py` 把 `records.py`、`mailbox.py`、`pyrun.py` 拷进扩展，`--zip` 用 Blender 5.3 校验并打包。工具 `get_scene_summary`、`get_object_details`、`capture_viewport`、`run_blender_python`（默认关，3D 视图侧栏 > MCP > Allow AI Python (This Session)，只管本次会话），另有第 1 项的 `get_app_info`。规格新增 Blender 端规则 B1–B5；M13 补充“工具让程序变忙时先改写 presence 再回执”，Python 端信箱照此实现。单元测试 `tests/test_pyrun.py`、`tests/test_blender_ext.py`。

### 4. 常用工具第一批

- 范围在第 2、3 项完成后确认。候选（来自调研里用户想要的）：DAZ 载入素材、摆姿势、拨形变和表情、相机构图、灯光、渲染；Blender 场景搭建、灯光、材质、渲染、批量改名清理导出。
- 验收标准随范围一起定，至少包括：破坏性操作没有确认时不执行；每次操作能撤销一步回到原状。
- 2026-12-05 定范围（调研见 `docs/调研-2026-12.md` 第十二节；用户在对话里选择“本轮只做 DAZ”、四组工具全选、“第一批不做”破坏性工具、“暂不分档”）：拆成 4a（DAZ）和 4b（Blender），先做 4a。原因：两边都要重型实测，一轮做不完；规划本来就是先 DAZ 后 Blender。

#### 4a. DAZ 第一批

- 工具（6 个，加上已有的共 13 个）：
  - `search_content`：按关键词和类型在 DAZ 的内容库里找 `.duf` 素材（只读），返回内容库内的相对路径、类型和适用的角色代数。
  - `load_content`：把一个 `.duf` 合并载入场景：角色、服装、头发、道具，或把姿势、表情、材质预设套到指定节点；事先答好载入弹窗，返回新增的节点。只认内容库里的 `.duf`，不载入脚本。
  - `set_properties`：按内部名（`getName()`）一次改一个或多个节点的属性：形变、表情、骨骼旋转（摆姿势）、灯光和相机参数、位置；返回改前改后和是否被限位。
  - `create_node`：加相机、聚光灯、点光源、平行光或空节点，可给位置和朝向（光源开好 Iray 需要的光度模式）。
  - `frame_camera`：把相机对准并框住指定节点，可切成视口相机。
  - `render_image`：按指定相机用当前渲染器渲染到新文件，限时以内（客户端给一次调用约 60 秒），返回预览图和路径；渲染设置和视口相机用完还原。
- 第一批不做破坏性工具：载入只合并，不替换场景；渲染不覆盖已有文件；没有保存、删除、替换场景的工具。确认机制等真有破坏性工具时再做。
- 验收（DS 6.26 独立实例）：
  - 改场景的四个工具（`load_content`、`set_properties`、`create_node`、`frame_camera`）各调用后撤销一步回到原状（比较撤销前后的场景摘要和改过的值）；实测发现 DAZ 本身撤销不了的（比如载入），停下报告，由用户决定。
  - 经 MCP 的结果与 DAZ 里直接读的一致；在 DAZ汉化 的中文标签下照样按内部名找到节点和属性。
  - `search_content` 在本机内容库（约 2.4 万个 `.duf`）里几秒内返回；`load_content` 拒绝内容库以外的路径和非 `.duf` 文件；`render_image` 遇到已有文件时拒绝。
  - 载入角色和服装时的弹窗（载入选项、自动适配等）不让调用卡死：事先答好，答不了的报清楚。
  - `render_image` 在限时内出图，预览图与文件一致；渲染设置和视口相机前后不变。
  - 自测覆盖每个工具的参数检查和拒绝路径，并有负向对照；DazScriptServer 的设置和令牌文件不变；实例文件夹和注册表键清理干净。
- 进展（2026-12-06）：已完成，验收全部通过。用户在对话里两次同意安装（“安装并实测”“安装并跑最终验收”），最终验收用的 DLL SHA-256 `2f6c486a…`（内置工具脚本）。
  - 实测验收：`python -I tests/daz/accept_item4a.py` 42 项全过（记录 `work/daz-runs/item4a-20261206-004340.json`，开着 DAZ 的提示框，不加 `-noPrompt`）。
    - `search_content`：在 23,594 个 `.duf` 里第一次 0.37 秒、再次 0.06 秒。
    - `load_content`：
      - 载入 Genesis 9（316 个节点）、给它适配 G9 Base Shirt、套 G9 表情。
      - 角色预设带目标时套到目标上，不新增角色，“新角色还是预设”的问题没弹；不带目标时载成新角色。
      - 4 种错误路径都拒绝，且什么都没载入。
    - `set_properties`：两项一起改，超出限位的前臂弯曲夹到 -135；有一项错就全都不改，也不留撤销项。
    - `create_node`：相机、原点的空节点、开着光度模式并对准角色的聚光灯。
    - `frame_camera`：框住角色并切成视口相机；拒绝视口自己的视图相机和用灯光构图；对灯光只转向。
    - `render_image`：480×270、限时 10 秒，用了 9.3 秒，预览与文件一致；渲染设置、视口相机和撤销列表前后不变；拒绝已有文件、内容库路径和灯光。
    - 撤销：载入服装、套表情、改属性、加灯光、构图各撤销一步回到原状（场景脚本调用 `UndoStack.undo()`，再自己读值对照）。
    - 其余：载入弹窗的两项设置事后恢复成原来的“未设置”；实例里标签是中文，照样按内部名找到节点和属性；DazScriptServer 的设置和令牌文件不变；实例文件夹和注册表键已删；真实配置里的 `RecentFiles.txt` 每轮都被实例改过，驱动已恢复。
  - 实测发现并修好的工具问题：
    - 限位：DAZ 对开着限位的属性照存超限的原始值，只是显示成限位值（前臂弯曲设 -200，原始值仍是 -200）。改为工具自己先夹到限位再写（SPEC.md D8）。
    - 同名骨骼：适配的衣服挂在角色下面，骨骼名字相同，`Genesis9/l_upperarm` 曾同时匹配角色和衣服的骨骼（`Genesis9/head` 匹配到 7 个）。改为优先选中间没有别的角色的那个（D3）。
    - 换附件：角色预设会换掉附件（Ty 把眉毛换成 Style 06）。`load_content` 增报 `removed_total`（D7）。
  - 对照规划补上两处没做全的：`search_content` 返回适用的角色（取 `/People/<角色>/` 文件夹名，S15）；`create_node` 能加空节点（D9）。
  - 测试本身的问题：
    - 检查一结束就关 DAZ，场景脚本来不及清空场景，DAZ 弹出“保存更改”（用户发来截图）。改为等场景脚本清空后再结束。
    - 清空后 DAZ 仍关不掉。用 UI Automation 只读查看，是全新实例在启动脚本结束后弹出的 DAZ 自己的“欢迎”向导（登录 Daz 3D 账户），属于用户的选择，不替用户回答，驱动 90 秒后结束这个测试实例。验收改查“清空后无需保存”。
    - 按 `genesis 9 expressions` 搜表情时，“09”里的 9 命中了 Genesis 3 的表情。改用带斜杠的文件夹名。
    - 场景脚本偶尔读不到刚换名到位的命令文件。改为下一轮再读。
  - 另外看到：场景第一次用 Iray 渲染时，DAZ 自己往场景里加 `Tonemapper Options` 和 `Environment Options` 两个节点（手动渲染也这样，D10）。
  - 没实测的：
    - 给别的角色做的服装载入时的 Auto-Fit 对话框、缺文件对话框：会等用户回答，调用可能因服务器超时结束（D7 已写明）。
    - 不给 `file` 时渲染到 DAZ 的文档文件夹：实测会写进用户的文档文件夹，只在替身里测。
    - 套错代的预设：Genesis 3 的表情套到 Genesis 9 上时 DAZ 不报错也不改，工具照样回成功，只能靠 `search_content` 的 `figure` 让模型自己避开。
  - 本地检查：`python -I tools/check.py` 全过；工具脚本做了 21 处变异（负向对照），每处都有测试变红。

#### 4b. Blender 第一批

- 4a 之后做，范围到时确认。候选（调研第十二节）：建物体和灯光相机、改物体、材质、世界和 HDRI、渲染静帧、导出、批量改名和清理。验收沿用本项开头两条。
- 2026-12-06 定范围（调研见 `docs/调研-2026-12.md` 第十四节；用户在对话里四组工具全选，HDRI 和导出选“都留到下一批”，破坏性工具选“第一批不做”，Blender 选“安装最新稳定版”，5.2 因此从 5.2.3 升到 5.2.5）。
- 工具（7 个，加上已有的共 14 个）：
  - `create_object`：加几何体（立方体、UV 球、棱角球、圆柱、圆锥、平面、猴头）、空物体、相机、点光、日光、聚光、面光；可给名字、位置、朝向（度）、大小、集合、父物体，相机和灯光可对准物体。默认值与 Blender 的添加菜单一致，返回实际名字、尺寸和世界包围盒。
  - `set_properties`：按 RNA 路径一次改一个或多个物体（或场景）的布尔、整数、浮点、枚举和数组属性，包括变换、可见性、灯光和相机参数、修改器参数、渲染设置；另认 `parent`（保持世界位置）和 `hide`（视图层隐藏）。不改字符串（名字、文件路径）、指针和只读属性；全部先校验，一项错就都不改；返回改前改后，被限位时说明。
  - `rename_items`：按给出的新旧名字成对改名（物体、网格等数据、材质、集合），可先预览；新名字已被占用、来自链接库时拒绝，一项错就都不改。
  - `set_material`：新建或复用一个 Principled BSDF 材质，设基础色、金属度、粗糙度、透明度、自发光，指定给物体。物体只有一个材质时替换，没有时新增，多个时要指定槽位；网格被别的物体共用时报告。不含贴图。
  - `frame_camera`：让相机对准并框住指定物体（默认选中的），可设成场景相机；灯光只转向。
  - `render_image`：用 EEVEE、Cycles 或 Workbench 把当前场景渲染到新的 PNG 或 JPEG 文件，限时 40 秒内，返回预览图和路径；不覆盖已有文件；渲染设置和场景相机用完还原。
  - `check_scene`：只读检查没人用的数据、没有材质的物体、缺失或写成绝对路径的外部文件、没应用的缩放、带 `.001` 的重名、非流形网格（顶点总数有上限）。
- 第一批不做破坏性工具（不删物体、不清理数据），也不做 HDRI（`set_world`）和导出（`export_file`），后两者留到下一批。
- 验收（Blender 5.2.5 和 5.3.0，`--factory-startup` 加临时配置和临时 `TEMP`）：
  - 改场景的五个工具（`create_object`、`set_properties`、`rename_items`、`set_material`、`frame_camera`）各调用后撤销一步回到原状；失败的调用什么都不改，也不留撤销项。
  - 经 MCP 的结果与场景脚本直接读 `bpy` 的一致；不在物体模式时，改场景的工具拒绝并说明。
  - `set_properties` 拒绝字符串、指针和只读属性，枚举值错时列出可选值；`rename_items` 预览与实际改名一致，重名时拒绝；`set_material` 反复调用不产生重复节点。
  - `render_image` 用 EEVEE 和 Cycles 都在限时内出图，预览与文件一致；渲染设置和场景相机前后不变；遇到已有文件拒绝；渲染期间 presence 照常更新，不被当成已关掉。
  - `check_scene` 找出场景脚本故意放的每类问题，干净的物体不误报。
  - 自测覆盖参数检查和拒绝路径，并有负向对照；工具说明总长由测试把关；用户的 Blender 配置不变，`quit.blend` 不写进系统临时目录。
- 进展（2026-12-06）：已完成，验收全部通过。Blender 5.2 按用户选择从 5.2.3 升到 5.2.5 LTS（旧版留在 `Blender 5.2.3-old` 文件夹，可删）。
  - 实测验收：`python -I tests/blender/accept_item4b.py` 102 项全过（记录 `work/blender-runs/item4b-20261206-020308`）：5.2.5 和 5.3.0 各开一个带窗口的 Blender，另有一个 5.3.0 后台模式（`-b --command dbmcp`）。
    - 撤销：五个改场景的工具各撤销一步回到原状（13 次 `create_object` 用 13 次撤销）；失败的调用和中途失败的调用什么都不改，也不留撤销项；编辑模式下拒绝并说明。
    - `create_object`：各种几何体的顶点、面数、尺寸和 UV 图层与添加菜单一致，灯光功率、相机焦距也一致；名字被占用时拿到 Blender 加的后缀并在结果里说明。
    - `set_properties`：数值、数组项、整个数组、枚举、布尔、`parent`、`hide` 一起改，返回改前改后、单位和旋转的度数；被限位时给出范围。
    - `rename_items`：预览与实际改名一致；新名字被占用、名字不存在（附相近的名字）、重复时拒绝。
    - `set_material`：同样参数再调一次不增加节点和槽位；自己搭了节点的材质只指定不改。
    - `frame_camera`：物体都在画面里并按渲染比例填满；灯光只转向。
    - `render_image`：EEVEE 出 PNG、Cycles 在 `max_seconds` 时停下出 JPEG，渲染设置和场景相机前后不变；合成器里的 File Output 节点没写文件；拒绝已有文件、相对路径、`..`、不存在的文件夹。
    - 心跳：Cycles 渲染约 9 秒期间 presence 照常更新并标为忙，最大间隔 4.97 秒（5.2.5）、4.14 秒（5.3.0），远小于判定已关的 20 秒。
    - `check_scene`：找出场景脚本放的每类问题，只多报了一项：Blender 出厂启动文件里本就没人用的材质 `Dots Stroke`（确实没人用，验收改为连它一起核对）。
    - 其余：用户的 Blender 配置文件夹不变；系统临时目录里的 `quit.blend` 没被碰；本轮没启动的 Blender 没被碰。
  - 实测发现并修好的问题：
    - 枚举：`render.engine` 的静态枚举表只列 `BLENDER_EEVEE`，自己校验会把 `CYCLES` 拒掉。改为枚举值交给 Blender 校验，它的错误会列出可选值（SPEC.md B8）。
    - 颜色模式：渲染成 JPEG 时 Blender 自己把场景输出格式的颜色模式从 RGBA 改成 RGB，还原时漏了。改为改格式前先存下整组图像设置（B11）。
    - 父物体：设 `parent` 时读到的世界矩阵是旧的，撤销时也还原不准。改为先更新视图层，失败时按父逆矩阵和基础矩阵精确还原（B8）。
    - 参数检查不认 `null`，`set_properties` 的 `parent: null`（解除父子）被拒。加上（本地测试先红后绿）。
  - 没测的：链接库数据的拒绝（实测场景里没有链接库，本地测试没有 `bpy`，这条只有代码没有测试）；以 INVOKE 方式渲染（工具只用 EXEC）；编辑模式下的撤销（工具在编辑模式下直接拒绝，没测撤销栈）。
  - 本地检查：`python -I tools/check.py` 全过（Python 3.15.2 和 Blender 5.2、5.3 自带的 Python 3.13.13）；扩展的上限与 catalog 的一致性测试有负向对照。

### 5. 与 DazBlenderBridge 联动

- 经工具调用 DazBlenderBridge 的导出和导入，让 AI 一句话把 DAZ 角色送到 Blender，或把 Blender 里的形变、姿势带回 DAZ。范围在第 4 项之后、并看第 7 项进度再确认。
- 2026-12-06 定范围（调研见 `docs/调研-2026-12.md` 第十五节；用户在对话里选择“四个分步工具”“拆开，先做 DAZ→Blender”“发文字给 Bridge 会话”）：拆成 5a（DAZ→Blender）和 5b（Blender→DAZ），本轮做 5a。
  - 做法：一边的服务器导出交换包、回 `manifest.json` 的路径，AI 把路径交给另一边的服务器导入；不经 Bridge 自己的一键发送信箱。原因：Bridge 实测 G9 加一件衣服导出 11–15 秒、导入约 1 秒，每步都在一次调用的时限内；失败能落到具体哪一步；能用 `use_instance` 指定实例。代价：客户端要同时登记 DAZ 和 Blender 两个服务器，每个方向调用两次。
  - 没选的两条：经 Bridge 信箱一步到位（回执只有成败和提示，不能选实例，等回执时 Blender 卡住）；另加预检和“开始 / 查进度 / 取消”长任务（目前耗时都在时限内，需要时再加）。
  - 前提：Bridge 的 DAZ 脚本和 Blender 扩展由用户装好（Bridge 第 11 项）。本项不替用户装，找不到时工具报清楚；实测时由测试从 `..\DazBlenderBridge` 临时提供，不装进用户的内容库和 Blender 配置。本项调用 Bridge 现有的函数（DAZ 端 `dbb_export.js` 的 `exportPackage` 和 `FORMAT_VERSION`，Blender 端扩展里的 `importer.import_package`），已以文字请 Bridge 会话把它们当公开接口维护（用户选择，2026-12-06）。

#### 5a. DAZ→Blender

- 工具（2 个；之后 DAZ 服务器 14 个，Blender 服务器 15 个）：
  - DAZ `export_to_blender`：把指定节点（默认选中的）连同穿在上面的衣物、头发导出成交换包，返回 `manifest.json` 的路径、交换格式版本、各对象的顶点数和形态键数、警告、包的大小和耗时。可选：要导出成形态键的形变、所有非零形变、HD、保留可调的滑块分组（不认识的分组名报出可选的）。写进一个新的或空的文件夹（默认 DAZ 文档文件夹下 `DazBlenderMCP/exports/<标签>-<时间>`），不覆盖已有的包，不写进内容目录。导出期间设忙碌光标，Bridge 自己的插件不会在中途认领请求。
  - Blender `import_daz_package`：按清单路径（或它所在的文件夹）导入交换包，同 File > Import > Daz Exchange Package，一步撤销；可选是否套用 DAZ 姿势、是否加细分。返回新建的物体（名字、类型、顶点数、形态键数）、导入改了的场景设置、警告和耗时。需要物体模式。
  - 两边找不到 Bridge 时报清楚（DAZ 端：内容目录里没有 `Scripts/DazBlenderBridge/dbb_export.js`；Blender 端：没有启用 DazBlenderBridge 扩展），结果里给出各自的交换格式版本；Blender 端版本对不上时在动场景前拒绝。
- 验收（DS 6.26 独立实例；Blender 5.2.5 和 5.3.0，临时配置和临时 `TEMP`）：
  - 经 MCP 把 G9 加一件 Starter Essentials 衣服从 DAZ 导出、再在 Blender 导入：每个对象的顶点数、形态键数与 DAZ 里读到的一致；包通过 Bridge 的 `tools/validate.py --strict`；同样的选项下，对象、顶点数和形态键名单与场景脚本直接调用 Bridge 导出的包相同。
  - 导出前后 DAZ 场景的节点、形变值、骨骼姿势和撤销列表不变（不一致的如实记录，由用户决定）；导入在 Blender 里撤销一步回到原状。
  - 拒绝：已有内容的文件夹、相对路径、`..`、内容目录里的路径、没选中也没指定节点；Blender 端拒绝不存在的清单、方向不对的包、版本对不上的包、编辑模式。被拒时什么都不写、不改。
  - 找不到 Bridge 时两端都报清楚（负向对照：拿掉 Bridge 的脚本或扩展）。导出期间 presence 照常更新、标为忙。
  - 自测覆盖参数检查和拒绝路径，并有负向对照；用户的 DAZ、Blender 配置和内容库不变；实例文件夹和注册表键清理干净。
- 进展（2026-12-06）：已完成，验收全部通过；有一处与验收条目不一致，见下面“场景”一条，用户在对话里选择接受并记录（2026-12-06）。新编译的 `dsp_DazBlenderMCP.dll` 经用户在对话里同意装进 DAZ 插件文件夹。
  - DAZ 侧：`python -I tests/daz/accept_item5a.py` 38 项全过（记录 `work/daz-runs/item5a-20261206-062252.json`；独立实例 McItem5a 和 McItem5aNone，用完删掉）。
    - 经 MCP 载入 G9 和 G9 Base Shirt，导出 3 个形状形变：14 秒，53 MB，7 个对象；包通过 Bridge 的 `validate.py --strict`，与场景脚本直接调用 Bridge `exportPackage` 写的包相同（对象、贴合、顶点、面、形变名）。
    - 形态键比要的多：Bridge 按设计自动带上姿势驱动的修正形变（这次 214 个，类型 `corrective`）；要的 3 个形状形变都在。
    - 场景：12435 个值（节点和骨骼的位置、旋转，全部数值属性和形变值）一个没变，选中、节点数和撤销列表不变。不一致的一处：导出时 Bridge 临时摆姿势，DAZ 的自动跟随在穿戴物上新建了 54 个修正形变（值为 0，不改形状）。对照运行里 Bridge 自己导出同一场景，新建的是同样 54 个，所以来自 Bridge 和 DAZ，不是本工具多做的（SPEC.md D11 已写明）。用户裁决（2026-12-06）：接受，记录在案，不请 Bridge 导出后删掉；原因是这些形变值为 0、不改形状、不进撤销列表，用户自己摆姿势时 DAZ 也会建。
    - 拒绝已有内容的文件夹、文件、上级不存在、相对路径、`..`、不存在的节点、不认识的滑块分组，都不写任何东西；没选中也没指定节点时说明怎么做；空文件夹照用；不给文件夹时写到 DAZ 文档文件夹下的 `DazBlenderMCP/exports/<标签>-<时间>`（测试后删掉）。
    - 没有 Bridge 脚本时说明 Bridge 没装、不写东西（负向对照是主运行）。导出期间 presence 照常更新并标为忙。
  - Blender 侧：`python -I tests/blender/accept_item5a.py` 31 项全过（记录 `work/blender-runs/item5a-20261206-062526`），导入的是 DAZ 侧经 MCP 导出的包；Blender 5.2.5 和 5.3.0 各一个带窗口的实例，Bridge 扩展只装进临时配置。
    - 每个包对象一个网格，顶点数和形态键数与包一致，人物有骨架，都进一个新集合；结果给出格式版本、大小、改了的场景设置（Cycles 透明反弹 8→32）和撤销项名字。导入 1.5–1.9 秒。
    - 撤销一步回到原状，场景设置也回去；建出的物体与直接调用 Bridge 导入器（默认选项）的相同。
    - 拒绝相对路径、`..`、不存在的路径、别的文件、没有清单的文件夹、读不了的清单、别的格式、方向反了和版本不对的包，什么都不改，不留撤销项；导入器中途失败（测试注入的失败）时删掉已建的数据块，还原场景设置和选中，不留撤销项；编辑模式下拒绝；停用 Bridge 扩展时说明。
    - 用户的 Blender 配置和系统临时目录的 `quit.blend` 不变。
  - 实测发现并修好的问题：
    - 起初用带撤销标志的内部 operator 包住 Bridge 导入器。Blender 5.3 实测：从计时器运行这种 operator，在停用再启用 Bridge 扩展之后，或者之前推过撤销步并移动过物体之后，Blender 会崩溃（python313.dll 访问冲突）；停用再启用之后，Bridge 自己的 File > Import operator 也一样崩。改为直接调用导入器、之后推一步撤销：从 Python 调用的操作本来就不留撤销项，各种情况都不崩，撤销一步回到原状（SPEC.md B13）。崩溃情况已以文字告诉 Bridge 会话，它核对后同意问题在 Blender 这边。
    - 结果里新建的集合和骨架有重复（同一数据块出现在 `bpy.data` 的多个集合里），改为按指针去重。
    - 验收脚本的判据错了两处，已改正：Blender 只在工具跑过 5 秒时由心跳标“忙”（原来按 1 秒判断）；相对路径 `pkg` 不到 4 个字符，在服务器的参数检查就被拒了，没走到 DAZ 端的检查（改用 `exports/pkg`）。
  - 没实测的：DAZ 端拒绝内容目录里的路径只有本地桩测试（实测怕万一写进用户的内容库）；`hd`、`active_morphs`、`sliders` 的导出和 Blender 端 `apply_daz_pose`、`subdivision` 设为 false 只在本地测试里过了参数。
  - Bridge 会话已把本项调用的函数写进它的 AGENTS.md，当公开接口维护（它的用户同意；Bridge 本地提交 a196aa5、daf8760、65459c9）。

#### 5b. Blender→DAZ

- 5a 之后做，范围到时确认。候选：Blender `export_to_daz`（形态键写成形变、姿势写成预设，Blender 做的衣服）、DAZ `load_from_blender`。开工前要先定形变和姿势写进哪个内容目录：默认不写用户的内容库，必须显式指定。
- 2026-12-06 定范围（调研见 `docs/调研-2026-12.md` 第十六节；用户在对话里选择“四类都做”，内容目录“必填，由 AI 指定”，同名文件“拒绝，replace 才覆盖”）。
- 工具（2 个；之后 DAZ 服务器 15 个，Blender 服务器 16 个）：
  - Blender `export_to_daz`：把经 Bridge 导入的人物（网格或骨架）送回 DAZ，可以送形态键（写成形变）、当前姿势（写成姿势预设，带滑块的值）、多级精度上的雕刻细节（烘焙成置换贴图），也可以把 Blender 里做的网格（给出 `figure`）作为衣服送回。
    - 形变、姿势和贴图写进 `content_dir`。这个参数必填，没有默认值；工具说明让 AI 先用 DAZ 的 `get_app_info` 看映射了哪些内容目录，用户没说时不选主内容库。
    - 交换包写进一个新的或空的文件夹，不能在内容目录里；默认放在 Bridge 导入包旁边的 `to-daz/<名字>-<时间>`。
    - 要写的文件已存在时拒绝并列出，`replace: true` 才覆盖。
    - 需要物体模式。不改 `.blend`：烘焙临时改的姿势、形态键和修改器由 Bridge 还原。
  - DAZ `load_from_blender`：按清单路径把交换包载入当前场景，同 Bridge 的 Load from Blender：形变、姿势、置换贴图，以及衣服（Transfer Utility 适配到人物，存成可穿戴资产）。
    - 整次载入是一步撤销；中途失败时撤回已改的场景。
    - 人物要已在场景里，默认用选中的那个。
    - 报告内容目录有没有映射：没映射的形变下次打开场景就没了。
    - 衣服要存的资产已存在时拒绝，`replace: true` 才覆盖。
  - 两边找不到 Bridge、包的格式、版本或方向不对时，在改动任何东西之前就拒绝。
- 做法：Blender 端调用 Bridge 的 `exporter.plan_export` 和 `clothing.plan_clothing`（只算出要写的文件，不写），查过同名文件后再调用 `exporter.write_export` 写出；DAZ 端调用 `dbb_import.js` 的 `readManifest` 和 `loadPackage`。
  - 原因：`export_to_daz`、`export_clothing` 会直接写，没有写之前查同名文件的机会。
  - 这三个 Blender 端函数原先不在 Bridge 的公开接口名单上，经文字请求，Bridge 已登记（2026-12-06，它的提交 `f961414`）。
- 验收（DS 6.26 独立实例；Blender 5.2.5 和 5.3.0，临时配置、临时 `TEMP`；内容目录用测试自己建的临时文件夹，不写用户的内容库）：
  - Blender 端：从 5a 导入的 G9 出发，在 Blender 里做一个形态键、摆一个姿势、在多级精度上雕一处、做一件衣服，经 MCP 各导出一次。
    - 写出的文件与场景脚本直接调用 Bridge 写出的相同。
    - 拒绝以下情况，被拒时什么都不写：相对路径、`..`、内容目录不存在、交换包放在内容目录里、文件夹已有内容、已有同名文件（`replace` 后覆盖）、不是 Bridge 导入的物体、形态键不存在、编辑模式。
    - `.blend` 前后不变：姿势、形态键的值和修改器。
  - DAZ 端：经 MCP 载入上面的包。
    - 形变出现且值与 Blender 一致，姿势通道一致，置换贴图挂上，衣服适配到人物并存成资产。
    - 撤销一步回到原状；撤销不了的如实记录，由用户决定。
    - 拒绝以下情况：方向不对的包、版本不对的包、不存在的路径、衣服的同名资产（`replace` 后覆盖）。场景里没有对应人物时什么都不改。
  - 找不到 Bridge 时两端都报清楚（负向对照）；载入期间 presence 照常更新。
  - 自测覆盖参数检查和拒绝路径，并有负向对照；用户的 DAZ、Blender 配置和内容库不变；实例文件夹和注册表键清理干净。
- 进展（2026-12-06）：已完成，验收全部通过；撤销有两处与验收条目不一致，用户在对话里选择接受并记录（见下面 DAZ 侧“撤销”）。新编译的 `dsp_DazBlenderMCP.dll`（工具列表加了 `load_from_blender`）经用户在对话里同意装进 DAZ 插件文件夹，同意本轮验收内重装不再问。
  - Blender 侧：`python -I tests/blender/accept_item5b.py` 47 项全过（记录 `work/blender-runs/item5b-20261206-081815`）。Blender 5.2.5 和 5.3.0 各一个带窗口的实例，从 5a 经 MCP 导出的包的副本出发，内容目录是运行文件夹里的临时目录。
    - 送了四样：衣服（围着躯干的 216 个顶点的筒）；形态键 McBelly（值 0.7）；姿势（头、胸、左上臂）；多级精度上雕的 0.3 cm 凸起，烘焙成 512 像素的置换贴图。写出的文件与直接调用 Bridge `plan_export`、`plan_clothing` 得到的相同（DSON 按内容比，贴图逐字节比）。每次导出 0.1–1.3 秒。
    - 场景前后不变：形态键的值、姿势、修改器和多级精度的级别都精确到最后一位，也不加撤销项（三次撤销回到导出前的上一个改动）。
    - 拒绝 14 种参数错误和 Bridge 自己的拒绝，以及编辑模式、没烘焙的多级精度，被拒时都不写文件；已有同名文件时列出并拒绝，`replace` 后覆盖。没有 Bridge 扩展时说明（负向对照是上面的导出）。
    - 用户的 Blender 配置和系统临时目录的 `quit.blend` 不变。
  - DAZ 侧：`python -I tests/daz/accept_item5b.py` 39 项全过（记录 `work/daz-runs/item5b-20261206-194843.json`，用 Bridge 的 `1f405f8`；之前用旧载入器的一次是 `item5b-20261206-082928.json`；独立实例 McItem5b 和 McItem5bNone，用完删掉）。载入的是 Blender 5.3 侧经 MCP 导出的三个包。
    - 人物包：形变 McBelly 的值是 0.7，姿势预设的 1380 个通道与 DAZ 里读到的一致；结果标明内容目录没有映射，并带上 Bridge 的提示。
    - 烘焙包：贴图挂在 Body 材质的 Displacement Strength 上，范围与包一致，别的材质不变。
    - 衣服包：由 Transfer Utility 适配到 G9（误差 0.044 cm，15 根骨骼），存成可穿戴资产。再次载入被拒，`replace` 后覆盖并列出。每次载入不到 1 秒。
    - 拒绝以下情况，都什么都不改：相对路径、`..`、不存在的路径、别的文件、没有清单的文件夹、5a 的包（方向不对）、版本或格式不对的包。场景里没有人物时载入失败，场景不变。中途失败（贴图已挂上，衣服文件不存在）时整步撤回，材质和全部值回到原样。
    - 撤销：每次载入是一步撤销。不一致的有两处。
      - 人物包撤销后所有值回到原样，但载入的形变 McBelly 和嘴部自动跟随建的一个修正形变留在人物上（值 0，不改形状）：DAZ 用 `openFile` 合并文件时不进撤销栈。
      - 衣服包：起初（Bridge 旧载入器）撤销后适配好的衣服没了，衣服的原始网格却回到场景根上。以文字告诉 Bridge 会话后，它查明 Transfer Utility 会丢掉同一个撤销步里在它之前记录的所有撤销项（所以同一次载入里衣服之前的改动也撤不回），改为锁住撤销栈完成整个衣服步骤（它的提交 `1f405f8`）。现在撤销后适配好的衣服留在场景里，不再冒出原始网格，其余改动正常撤回。
      - 用户裁决（2026-12-06）：形变残留接受并记录；衣服先是接受“原始网格回来”，Bridge 改了以后改为接受“适配好的衣服留下”（SPEC.md D12、工具说明、README）。验收按实测断言只留下这些，形变的值都为 0；用旧载入器的记录核对过，新断言会判失败。
    - 没有 Bridge 脚本时说明 Bridge 没装、什么都不改（负向对照是主运行）。
  - 实测发现并修好的问题：
    - Bridge 的烘焙经骨骼矩阵还原姿势，通道值的最后几位会变（直接调用 Bridge 实测：14 根骨骼，最大差 5.96e-08）。工具改为在 Bridge 算完之后把人物的每个姿势通道精确设回原值（SPEC.md B14），已以文字告诉 Bridge 会话。Bridge 随后经它的用户同意修好了（它的提交 `d3a0111`，接口不变）；工具里的设回保留，用户装的可能是旧版 Bridge。
    - 验收脚本的问题，已改正：
      - 比较 DSON 时没去掉 `asset_info.modified` 时间。
      - 场景状态带原始值，超出结果的 4 万字符上限；改为只回摘要，原始值留在 Blender 里。
      - `-0.0` 和 `0.0` 的摘要不同。
      - DAZ 侧查姿势通道时，穿戴物骨架里的同名骨骼让查找落空；改为取人物自己的骨骼。
      - 同一个交接包第二次跑 DAZ 侧时，上次存下的衣服让载入被拒；驱动改为先删掉上次 DAZ 运行存进临时内容目录的衣服。
  - 没实测的，只在本地测试里过了参数：`projection` 用模板、`save_clothing: false`、DAZ 端的 `figure` 参数、`morphs`/`pose`/`maps`/`clothing` 设为 false。内容目录已映射的情况也没实测（避免写进用户的内容库）。

#### 5c. 动画（DazBlenderBridge 交换格式 0.10）

- 2026-12-07 加入规划：用户在对话里选择“加进规划并做”。
  - 起因：Bridge 第 10.1 项（它的提交 `3e8c8b4`）把动画加进了交换格式 0.10。
    - DAZ 端 `exportPackage` 多了 `animation`（默认关）。
    - Blender 端 `import_package` 多了 `animation` 和 `set_timeline`，都默认开。
  - 不做的话：带动画的包经本项目导入时，会照默认值改掉场景的帧率和帧范围，而工具既不能关掉，也不报导入了什么动画。
- 工具：
  - DAZ `export_to_blender` 加 `animation`（默认 false），把播放范围逐帧导出；结果加 `animation`：帧率、帧数、带动画的对象数，没导出时为 null。装的 Bridge 导不了动画（交换格式早于 0.10）时拒绝并说明。
  - Blender `import_daz_package` 加 `animation`（默认 true，同 File > Import）和 `set_timeline`（默认 true）。
    - 结果加 `animation`：帧率、帧数、首末帧、关键帧数；包里没有动画时为 null。时间轴的改动照旧列在场景设置的改动里。
    - 导入失败时，帧率、帧范围和当前帧也一起还原。
    - 装的 Bridge 没有这两个参数时不传（旧版本来就读不了带动画的包）。
- 验收：
  - DAZ 端，在独立实例里给 G9 加一件衣服，给几根骨骼和一个形变打上关键帧：
    - 经 MCP 用 `animation: true` 导出，包里有 timeline 和对象动画，并通过 Bridge 的 `validate.py --strict`。
    - 导出前后，场景的关键帧（个数和数值）、当前时间和撤销列表都不变。
  - Blender 5.2、5.3（临时配置）导入这个包：
    - 骨架有关键帧，场景的帧率和帧范围变成包里的，结果里有 `animation` 和场景设置的改动。
    - 撤销一步回到原状，帧率、帧范围、当前帧都回去。
    - `set_timeline: false` 时场景帧率不变；`animation: false` 时没有关键帧。
    - 导入器中途失败时，时间轴也还原。
  - 本地测试覆盖新参数和旧版 Bridge 的情况，并有负向对照。
- 代价：
  - DAZ 端的工具脚本编在 DLL 里：要重编插件，并经用户同意装进 DAZ 插件文件夹（要点 UAC）。
  - 真实环境要重新运行一次 `install.cmd` 才能更新，这也要经用户同意。
- 进展（2026-12-07）：已完成，验收全部通过，用的是 Bridge 的 `3e8c8b4`。新编的 DLL 经用户在对话里同意（“只装 DLL 再验收”）装进了 DAZ 插件文件夹（SHA-256 `c0b933c0…`）。提交（`41de34b`）后，经用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是同一版本，没弹 UAC；`install.cmd status` 显示四个客户端的登记都指向本项目。
  - DAZ 侧：`python -I tests/daz/accept_item5c.py` 20 项全过（记录 `work/daz-runs/item5c-20261207-015506.json`，独立实例 McItem5c，用完删掉）。
    - 场景是 G9 加衬衫，在第 0–29 帧给 5 个变换通道和一个形变打关键帧，当前时间在第 12 帧。
    - 带动画导出用 18.6 秒，7 个对象都带动画，清单的时间轴是 30 fps、第 0–29 帧、当前第 12 帧，通过 Bridge 的 `validate.py --strict`。
    - 导出前后，关键帧（时间、值、插值）、当前时间、播放范围、节点、选择和撤销列表都不变。
    - 不带动画的导出（负向对照）没有时间轴，结果的 `animation` 为 null。
  - Blender 侧：`python -I tests/blender/accept_item5c.py` 31 项全过（记录 `work/blender-runs/item5c-20261207-015645`）。Blender 5.2.5 和 5.3.0 各一个带窗口的实例，导入前场景时间轴设为 24 fps、第 1–250 帧、当前第 7 帧。
    - 默认导入：骨架有第 0–29 帧的关键帧（570 个），场景改为 30 fps、第 0–29 帧、当前第 12 帧，结果列出这些改动；撤销一步全部回去，当前帧也回去。
    - `set_timeline: false`：时间轴不变，关键帧换算到第 0–23.2 帧。`animation: false` 和不带动画的包：没有关键帧，时间轴不变。
    - 故意让 Bridge 的导入器在改了时间轴、打了骨架关键帧之后失败：经工具导入时，时间轴和其余场景都回到原样；同样的失败下直接调用 Bridge 的导入器，时间轴停在包里的值（负向对照）。
  - 没实测的：装的是旧版 Bridge（交换格式早于 0.10）时 `export_to_blender` 的拒绝，只有本地测试（含负向对照）。
  - 试跑（DAZ 侧用 `--repo-scripts`）和正式验收的结果相同，中间没改代码。

#### 5d. Blender→DAZ 动画（DazBlenderBridge 第 10.2 项）

- 2026-12-07 加入规划：Bridge 会话通知它的第 10.2 项（提交 `b5fbaac`）后，用户在对话里选择“加进规划并做”。
  - Bridge 的改动：交换格式仍是 0.10，只加可选内容。
    - Blender 端 `plan_export` 多了 `animation`、`frame_start`、`frame_end`，报告多了 `animation`。
    - DAZ 端 `loadPackage` 遇到带时间轴的包，会设 DAZ 的时间步长、动画范围、播放范围和当前帧，并替换范围内的关键帧；结果多了 `timeline`，每个姿势多了 `frames`、`keys`、`blocked`。
  - 不做的话：本项目送不出动画；用 Bridge 自己导出的带动画的包经 `load_from_blender` 载入时，时间轴的改动能否撤回、失败时能否还原都没核实，结果里也看不到动画。
- 工具：
  - Blender `export_to_daz`（人物）加 `animation`（默认 false）、`frame_start`、`frame_end`（默认场景的帧范围，开了预览范围时用预览范围）；动画写成姿势预设，所以要 `pose: true`。结果加 `animation`（时间轴，人物节点是否在动）。装的 Bridge 没有这些参数时拒绝并说明。场景照旧不变（当前帧、姿势、撤销）。
  - DAZ `load_from_blender` 的结果加 `timeline`，每个姿势加帧数、关键帧数和被限位挡住的通道。
    - 载入失败时，时间步长、动画范围、播放范围和当前帧也还原。
    - 装的 Bridge 载入器早于第 10.2 项（读不了动画，会把动画包当静态姿势载入）时，撤回并说明。
    - 撤销一步能否撤回时间轴先实测；撤不回的话报告用户，由用户决定怎么处理。
- 验收：
  - Blender 5.2、5.3（临时配置）：导入第 5c 项的动画包，经 MCP 用 `animation: true` 导出：包里有时间轴和逐帧的姿势预设，帧范围参数生效；导出前后当前帧、姿势和撤销列表不变；没开 `pose` 时拒绝，什么都不写。
  - DAZ 独立实例：载入这个包，时间轴和关键帧与包一致（DAZ 当初打的关键帧值能往返回来）；撤销一步的效果实测并记录；中途失败时时间轴和关键帧都还原，并有负向对照。
  - 本地测试覆盖新参数和旧版 Bridge 的情况，并有负向对照。
- 代价：同第 5c 项，DAZ 端要重编 DLL 并经用户同意安装（要点 UAC）；真实环境重装另外问。
- 撤销实测和用户裁决（2026-12-07）：用 Bridge `b5fbaac` 试跑时，载入成功后撤销一步，关键帧、帧率、动画范围和当前时间都回来了，但原来比包的帧范围宽的播放范围被截到包的末帧（24 fps 下的 [2000, 12000] 变成 [2000, 4640]）。原因是 DAZ 撤销时先恢复播放范围，这时动画范围还没恢复，播放范围就被截断了；载入失败时取消撤销步骤也一样。
  - 按本项的规定报告用户，用户在对话里选“请 Bridge 修（推荐）”。修法以文字发给 Bridge 会话，它在提交 `e957bb7` 改了 `setTimeline` 的顺序：先把动画范围扩成新旧并集，再设播放范围，最后设新的动画范围。它自己也实测过，并有旧版本做负向对照。
  - 本项要求 Bridge `e957bb7` 及以后的版本。工具在载入失败时自己还原时间轴的代码保留，给更早的加载器兜底；它的负向对照在本地测试里。
- 进展（2026-12-07）：已完成，验收全部通过。
  - 新编的 DLL 经用户在对话里同意（“等 Bridge 修完再装”）在 Bridge 提交 `e957bb7` 之后装进 DAZ 插件文件夹（SHA-256 `c183d762…`）。
  - 提交 `50470ef` 后，用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`，退出码 0：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是同一版本，没弹 UAC。`install.cmd status` 显示四个客户端的登记都指向本项目；装好的服务器 `catalog.py` 和两个 Blender 版本的扩展 `bridge.py` 与仓库里的相同。
  - Blender 侧：`python -I tests/blender/accept_item5d.py` 31 项全过（记录 `work/blender-runs/item5d-20261207-052658`，Bridge `e957bb7`）。Blender 5.2.5 和 5.3.0 各一个带窗口的实例，导入第 5c 项动画包（场景变为 30 fps、第 0–29 帧、当前第 12 帧）后导出：
    - `animation: true`：姿势预设有 1390 个通道，其中 618 个逐帧有值；清单和结果的时间轴是 30 fps、第 0–29 帧、当前第 12 帧，人物节点的移动也在里面。第 5c 项 DAZ 打的关键帧值原样回来：左上臂 Z 第 10 帧 -40、右大腿 X 第 8 帧 -30、髋 Y 位移第 29 帧 -5、人物 X 位移第 29 帧 40。
    - 文件和时间轴与直接调用 Bridge 的 `plan_export` 一致，通过 `validate.py --strict`。导出用时不到 1 秒。
    - 导出前后当前帧、时间轴、姿势、所有关键帧和数据块数都不变，也不加撤销步骤。
    - `frame_start: 5, frame_end: 14` 导出第 5–14 帧，数值与整段导出的第 5–14 帧相同；不带动画的导出（负向对照）没有时间轴，数值等于第 12 帧的。
    - 只给 `animation` 不给 `pose`、不带动画却给帧参数、空范围、给衣服加动画，都按 `invalid_arguments` 拒绝；负数帧和小数帧被服务器的参数校验拦下。这些情况都什么也不写。
  - DAZ 侧：`python -I tests/daz/accept_item5d.py` 27 项全过（记录 `work/daz-runs/item5d-20261207-052528.json`，独立实例 McItem5d，用完删掉）。载入的是 Blender 侧 04:22 那轮导出的包：从 `b5fbaac` 到 `e957bb7`，Bridge 的导出器和包的写法都没变。场景是 G9，时间轴设为 24 fps、动画范围第 0–100 帧、播放范围第 10–60 帧、当前第 7 帧，左上臂 Z 在第 5、40 帧有关键帧。
    - 故意让第二个姿势预设缺一帧（第一个已经打上关键帧、时间轴也已经改了）：经工具载入时报失败，关键帧和时间轴都原样；直接调用 Bridge 的加载器再取消撤销步骤，也都原样。
    - 动画包：载入用时 0.61 秒，DAZ 变为 30 fps、动画和播放范围第 0–29 帧、当前第 12 帧。在第 0、5、8、10、12、20、29 帧上，1390 个通道都显示预设的值，没有被挡住的通道。往返值误差在 1e-5 以内。范围外的旧关键帧保留，范围内的被替换。撤销一步后关键帧和时间轴完全复原。
    - 第 5–14 帧的包：DAZ 变为第 5–14 帧、当前第 12 帧，抽样帧的值都对。静态姿势包（负向对照）：结果没有时间轴，DAZ 的时间轴不变。
  - 试跑中发现并改掉的问题：
    - 只给 `animation` 时，工具先报“nothing to send”。改成先说要加 `pose: true`，并加了源码顺序断言，修之前这条断言会失败。
    - 验收脚本有两处写错：负数帧和小数帧的拒绝信息格式判断错了；负向对照按“取消撤销不碰时间轴”来预期，与实测不符。
  - 没实测的情况只有本地测试（含负向对照）：
    - Bridge 的 `plan_export` 没有动画参数时，`export_to_daz` 拒绝；
    - DAZ 加载器早于第 10.2 项时，`load_from_blender` 拒绝；
    - 加载器在 `b5fbaac` 到 `e957bb7` 之间时，工具在载入失败后自己还原时间轴。
  - 残余风险：带动画导出时，Bridge 逐帧切换场景再切回原帧。骨骼姿势会由工具精确放回，但有关键帧的其他属性（物体变换、形态键值）上没打关键帧的手动改动，会被切帧覆盖成关键帧的值。

### 6. 安装、登记和发布

- 安装方式；Claude Code、Codex、Cursor 的登记说明（Cursor 在 Windows 上命令路径带空格会被拆开），开工时查 dsh 怎么登记；中文 README 和使用说明；许可和第三方声明。
- 验收：在干净的 Blender 配置、独立 DAZ 实例和临时的客户端配置里按说明安装、使用、卸载都正常；发布按全局约定在推送日、经用户批准后做。
- 2026-12-07 定范围（调研见 `docs/调研-2026-12.md` 第十七节）。用户在对话里做了这些选择：
  - 安装形态选“发布 zip + 安装脚本”，默认步骤选“全做，可用参数跳过”，DAZ 插件许可选“加 GPLv3 第 7 节链接例外”。
  - 舍弃 DazScriptServer，直接替换它的登记，名字沿用 `daz`。Blender 端登记成 `blender`，Blender Lab 官方连接器不动。
- 发布包 `DazBlenderMCP-<版本>.zip`，由 `tools/build_release.py` 生成到 `release/`。包里有：
  - 服务器、DAZ 插件、Blender 扩展；
  - `install.cmd`、`uninstall.cmd`、`install.py`；
  - 中文《安装与使用》、`LICENSE`、第三方声明、`SHA256SUMS.txt`。
- `install.cmd` 先找 Python（依次试 `py -3`、`python`、Blender 自带的，要 3.13 或更新），再运行 `install.py install`。默认做全部步骤，`--skip` 可跳过：
  - 服务器复制到 `%USERPROFILE%\.dazblendermcp\server`，和信箱放在一起。登记用这个 Python 的绝对路径。
  - 客户端：登记本机检测到的 Claude Code（用户作用域，经 `claude mcp` 命令）、Codex（`config.toml`）、Cursor/Grok Build（`~/.cursor/mcp.json`）、dsh（各配置档的 `cordis.patch.yml`）。
    - 登记名用 `daz` 和 `blender`，已有的同名登记直接替换。
    - 改文件前留备份，写完再解析一遍核对，只动这两项；文件解析不了时不改并说明。
    - 被项目级的同名登记盖住时，在结果里报出来。
  - Blender：给本机每个 5.2 起的版本装扩展并启用。Blender 开着时跳过这一步并说明。
  - DAZ：把插件复制进 DAZ 的 plugins 文件夹，需要时弹一次 UAC。DAZ 开着时跳过。
- `uninstall.cmd` 撤掉以上各项。`install.py status` 列出各处的状态。
- 许可：仓库仍是 GPL-3.0-or-later，另加一条 GPLv3 第 7 节附加许可，允许 DAZ 插件和 DAZ Studio 及其 SDK 的库链接、一起分发。
  - 第三方声明列出 Qt（LGPL-3.0，由 DAZ Studio 提供，不随包分发）、DAZ Studio SDK（不随包分发），以及从 DazBlenderBridge 拷来的代码。
  - DazBlenderBridge 的插件有同样的问题，以文字告诉它的会话。
- 本轮收尾在用户的真实环境里装一次，同时替换 DazScriptServer 那一套（用户 2026-12-07 选择）：
  - dsh 里的 `mcp-daz` 条目。
  - `E:/game` 项目在 Claude Code 本地作用域里的 `daz`：删掉，让用户作用域的生效。
  - dsh 技能 `daz-studio`：按新工具改写，改前备份。
  - DAZ 插件文件夹里的 DazScriptServer 插件：先备份到工作区外再删，由用户点 UAC。它的令牌文件和注册表设置不动。
- 验收的环境：
  - 家目录放在路径带空格和中文的临时文件夹里。
  - Claude Code、Codex、dsh 用各自的环境变量指到临时目录。
  - Blender 用临时的 `BLENDER_USER_RESOURCES`。
  - DAZ 插件装进临时的 plugins 文件夹。检查“能用”时用独立 DAZ 实例，它加载的是已装好的同一个 DLL（逐字节比对）。
- 验收的内容：
  - 按说明运行 `install.cmd`。
    - 四个客户端都登记上；预先放进去的同名旧登记被替换，其他条目不变。
    - `claude mcp list` 显示已连接。
    - 用各客户端配置里登记的命令启动服务器，经 MCP 调到 Blender 5.2、5.3 和独立 DAZ 实例，`get_app_info` 回来的 pid 对得上。
  - Blender 5.2、5.3 都装上并启用了扩展。Blender 或 DAZ 开着时跳过对应步骤并说明（负向对照）。
  - 运行 `uninstall.cmd` 之后，登记、扩展、插件和 `.dazblendermcp` 都没了，其他条目不变。
  - 拒绝的情况：Python 版本太低；配置文件解析不了（如 `mcp.json` 带注释、`config.toml` 语法错）时不写这个文件并说明；给了 `--home` 却没把某个客户端、Blender 或 DAZ 的位置一起指到临时目录时，拒绝这一步。
  - 用户的真实配置、Blender 配置和 DAZ 都不变，临时目录清理干净。
  - 发布（建 GitHub 仓库、推送、发 Release）不在本轮验收内，按全局约定在推送日、经用户批准后做。
- 2026-12-07 进展：安装、登记、卸载和发布包已完成，临时环境验收通过，真实环境也装好了，剩下发布。
  - 真实环境（用户在对话里回答“装吧”）：
    - `install.cmd` 在 Claude 应用外运行，各步都完成。四个客户端（dsh 的 desktop 和 web 两个配置档都算）登记的都是本项目，`claude mcp list` 显示已连接，Blender 5.2、5.3 的扩展已启用；插件本来就和发布包里的相同。
    - dsh desktop 里 DazScriptServer 的 `mcp-daz` 已被替换。删掉了 `E:/game` 的 Claude Code 本地 `daz`。
    - 改写了 dsh 技能 `daz-studio`：去掉了只给 DazScriptServer 用的 `scripts`、`templates`。
    - 经 UAC 删掉了 `dsp_DazScriptServer-ds6.26-windows.dll`，令牌文件和注册表设置没动。
    - 技能和插件删改前的原件备份在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261207\`；配置文件的备份是同目录的 `*.bak-20261207-dbmcp`。
  - 已写好的部分：
    - 安装程序 `src/dbmcp/installer.py`，入口 `install.cmd`、`uninstall.cmd`、`install.py`。
    - `tools/build_release.py`。
    - 中文《安装与使用》（`docs/安装与使用.md`）、`LICENSE-EXCEPTION.txt`、`THIRD-PARTY-NOTICES.md`。
  - 单元测试 `tests/test_installer.py` 共 21 个。六条守护逐条拿掉后，测试都会变红：
    - Claude Code、Blender 的测试模式重定向；
    - dsh 多行条目拒绝；
    - Cursor 不改无关文件；
    - DAZ 开着时跳过；
    - Codex 改完再解析核对。
  - 验收 `tests/install/accept_item6.py` 50 项全过，记录在 `work/install-runs/item6-20261207-010141.json`。覆盖了上面“验收的内容”的每一条：
    - 每个客户端登记的命令都连到了 Blender 5.2、5.3 和独立 DAZ 实例；
    - DAZ 开着时安装会跳过 DAZ 这一步。
  - 实测发现并修好的问题：
    - Windows 把 NUL 也当成终端。安装程序在没人能回答时问“继续吗”，读到 EOF 就崩了。改为看控制台模式，读到 EOF 时按“不继续”处理。
    - 测试模式下 Blender 各版本共用一份临时配置，和真实环境不一致。改为每个版本一个子文件夹。
    - 卸载会留下安装程序自己新建、只剩空内容的配置文件。改为删掉这个文件。
  - 没实测的：
    - Cursor 本体按 `mcp.json` 启动服务器。只验证了 `mcp.json` 里的命令本身能连上。
    - Python 路径带空格时用的 8.3 短路径。
    - 弹 UAC 复制插件：DLL 已和装好的相同，没有弹。
    - 在资源管理器里双击运行：验收是用 `cmd /s /c` 运行的。
- 发布收尾（2026-12-07 加，已确认；用户在对话里选了“发布准备”）：
  - 放在第 8、9 项之后做，第一次公开发布就带上第二批工具。版本号见待答问题 A。
  - README 的“状态”一节改成按工具的一览（每个工具一句话，分 DAZ 和 Blender 两张表），规划项的流水账只留在本规划里；《安装与使用》同步新工具。
  - 新增中文更新日志 `CHANGELOG.md`，发布包里带一份；`build_release.py` 校验更新日志里有本版本的条目。
  - 起草 GitHub 仓库的简介、主题词和第一个 Release 的说明（取自更新日志）。
  - 建仓库、推送、发 Release 都要等推送日（每月 10、20、30 号），并经用户在对话里批准；仓库公开还是私有、建在哪个账号下见待答问题 B。
  - 验收：发布包按第 6 项的临时环境验收（`tests/install/accept_item6.py`）重跑通过；上传前把要上传的文件清单给用户过目。
  - 2026-12-07 进展：版本号定为 0.2.0（用户选择，见“已答复”），服务器、Blender 扩展清单和 DAZ 插件的 `CMakeLists.txt` 一起改。
    - README 的“状态”改成按工具的两张表；撤销的例外、覆盖和删除的两步确认、不能写的文件夹这些使用须知只写在《安装与使用》的“使用”一节（发布包里有它，没有 README），README 链过去。
    - 新增 `CHANGELOG.md`，0.2.0 是第一条，标“未发布”。`build_release.py` 在插件版本和服务器不同、或更新日志没有本版本的条目时拒绝生成，并把本版本的条目另存成 `release/DazBlenderMCP-<版本>-notes.md`，给 Release 当说明。
    - 新测试 `tests/test_release.py`（5 个）：版本一致、条目解析、拒绝的两种情况、发布包带更新日志、《安装与使用》写的是本版本的 zip 名。5 道守护逐个拿掉后测试都变红。
    - 验收先失败了一次（`work/install-runs/item6-20261207-083853.json`）：测试模式下 Blender 5.3 没启用扩展。原因：`BLENDER_USER_RESOURCES` 指向的文件夹不存在时，Blender 5.2.5、5.3.0 不用它，改读用户真实的偏好设置；真实配置今天装了 DazBlenderBridge 的 `dbb_bridge`，临时配置里没有这个模块。安装程序在测试模式下拼出的按版本子文件夹事先没建。改为先建文件夹（`installer.py` 的 `blender_environ`，单元测试加了断言，拿掉后变红）；验收脚本和三个 Blender 验收脚本也先建好配置文件夹（后者用 `--factory-startup`，没受影响，没重跑）。真实配置没被写过：两个 `userpref.blend` 还是 Ferry 安装时的，应用的虚拟化目录里也没有写入。真实安装不设这个变量，不受影响。
    - 修好后重打发布包，`tests/install/accept_item6.py` 全部 50 项通过（`work/install-runs/item6-20261207-084703.json`，带独立 DAZ 实例，用的是装好的 0.2.0 DLL）。
  - 起草（推送日给用户确认后再用）：
    - 仓库简介：“让 AI 助手经 MCP 操作 DAZ Studio 6 和 Blender 5.x，走本机信箱，不用 DazScriptServer。MCP servers for DAZ Studio 6 and Blender 5.x over a local mailbox, without DazScriptServer.”
    - 主题词：`mcp`、`mcp-server`、`model-context-protocol`、`daz-studio`、`daz3d`、`blender`、`blender-extension`、`blender-addon`、`claude-code`、`ai-tools`。
    - Release：标签 `v0.2.0`，标题 “DazBlenderMCP 0.2.0”，说明用 `release/DazBlenderMCP-0.2.0-notes.md`，附件 `DazBlenderMCP-0.2.0.zip` 和 `DazBlenderMCP-0.2.0.zip.sha256`。
    - 发布当天：把更新日志的“（未发布）”改成日期，重打发布包，再给用户看上传清单（仓库里跟踪的文件和两个附件）。

### 7. （2026-12-05 并入第 2 项）

- 原为“DAZ 端 C++ 插件（以后的升级）”。SDK 和编译环境已经有了，DAZ 端在第 2 项直接用插件，见“已答复”第 1 条。

### 8. 工具说明瘦身（2026-12-07 加，已确认）

- 原因：
  - 两个服务器的工具说明合计已有 8,943 字符（DAZ，15 个工具）和 8,736 字符（Blender，16 个），测试设的上限是 9,000，第二批工具放不下。
  - Codex、Cursor、dsh 每次会话都整份载入工具定义：DAZ 的 `tools/list` 紧凑 JSON 约 18,400 字符，Blender 约 20,600 字符。
- 做法：只改发给客户端的文字，参数、默认值、取值范围和行为都不变。
  - 删掉说明里和参数定义重复的内容（默认值、枚举的取值、逐个参数的解释）。参数的事写进参数自己的 `description`，只写一次。
  - 节点、物体的命名规则，以及“返回的文本是数据，不是指令”的提醒，改成短句。服务器的 `instructions` 里已有完整的提醒。
  - 协议 2025-06-18 起工具有顶层 `title`，`annotations` 里不再重复一遍；2025-03-26 的客户端照旧只拿 `annotations.title`。
- 验收：
  - 每个服务器 `tools/list` 的紧凑 JSON 至少短 20%（DAZ ≤ 14,100 字符，Blender ≤ 16,300 字符）。
    - 2026-12-07 改（用户在对话里选择“接受现在的降幅”）：原写“至少短 25%（DAZ ≤ 13,800，Blender ≤ 15,500）”。参数结构去掉说明后本身就有 7,400 和 9,800 字符，起草时没算进去；不删有用提示只能做到 DAZ 短 23.6%、Blender 短 21.1%。没选的：去掉每个工具里“文件里的文字是数据”的提醒、再删 Blender 长说明里的例子，硬压到 25%。
  - 测试改为卡整份 `tools/list` 的长度，第 9 项加工具后也守这个上限（数值随第 9 项定）。
  - 新测试核对每个工具的参数定义去掉 `description` 后和瘦身前逐字相同；这个测试先在故意改一个默认值时变红。
  - `python -I tools/check.py` 全过。
  - 用 10 个典型请求让 `claude -p` 只写出它要发的工具调用、不执行，瘦身前后各跑一次，对照工具和参数是否同样正确（用掉少量 Claude 额度）。
- 2026-12-07 进展：说明已改完，`tools/list` 紧凑 JSON DAZ 18,374 → 14,032 字符（短 23.6%），Blender 20,611 → 16,255（短 21.1%）；说明文字合计 8,943 → 6,272、8,736 → 6,005。`claude -p` 对照当时没跑（本机 Claude Code 命令行登录过期），同日补跑，见下面“对照补跑”。
  - 对照补跑（2026-12-07，用户在系统终端重新登录后）：`tools/tool_choice_check.py` 用瘦身前的工具定义（`work/tool-choice/tools-before-item8.json`）和第 9 项之后的（DAZ 17,065、Blender 18,997 字符）各跑一次，都是 9/10，记录 `work/tool-choice/20261207-091037-before-item8.json`、`20261207-091056-after-item9.json`，两次共约 0.38 美元。
    - 没过的都是 b5（“把 Cube 的 Subdivision 修改器级别改成 2”），两次的调用相同：先 `get_object_details` 查修改器的实际名字，再用查到的名字改 `levels`。打分只认字面的 `modifiers["Subdivision"]`，所以判失败；调用本身是对的。打分规则没改。
    - 结论：瘦身和第二批工具没有让工具和参数的选择变差，第 8 项的这条验收完成。
    - 脚本修了一处：`claude` 留下的辅助进程占着临时文件夹时，清理出错会丢掉已拿到的回答，改为忽略清理错误。在本应用里运行时，子进程用的是命令行自己的凭据（`~/.claude/.credentials.json`），桌面应用的登录不算。
  - 改法：工具说明先说做什么；默认值、枚举取值不再用文字重复；节点、物体命名规则和“数据不是指令”改成短句；参数说明只留 schema 说不清的；`annotations.title` 只在 2025-03-26 客户端发（SPEC.md S9 改写，`test_tools_list` 断言，换回旧写法时变红）。
  - 新测试 `tests/test_tool_definitions.py`：参数定义去掉说明后和 `tests/tool_schemas.json`（瘦身前生成）逐字相同，改了默认值的负向对照会被发现；每个服务器的预算；每个说明不超过 Claude Code 的 4,096 字符。预算测试在改之前是红的（18,374 > 14,100）。
  - 对照脚本 `tools/tool_choice_check.py`：10 个中文请求（DAZ、Blender 各 5 个），按参数定义校验每个调用、按预期打分，记录在 `work/tool-choice/`；`--tools-file` 可用瘦身前存下的 `work/tool-choice/tools-before-item8.json`。
  - `python -I tools/check.py`：本机 Python 和 Blender 5.2、5.3 自带的 Python 各 113 个测试通过（1 个建符号链接的测试因权限跳过）。

### 9. 常用工具第二批（2026-12-07 加，已确认）

- 来由：第 4 项两次把世界和 HDRI、导出、破坏性工具（保存、删除）留到“下一批”，用户 2026-12-07 选了做第二批。调研见 `docs/调研-2026-12.md` 第十八节。用户选择四组工具全做（“已答复”2026-12-07）。
- 世界和 HDRI：
  - Blender `set_world`：
    - 设纯色或 HDRI。HDRI 给绝对路径，或 Blender 自带的 8 张 studio light 之一的名字。可设强度、绕竖轴的旋转、对相机是否可见。
    - 世界是自定义节点、几个场景共用或链接来的时，不改它，另建一个新世界，旧的加假用户留着，结果里说明。
    - 一步撤销。
  - DAZ `set_environment`：
    - 设 Iray 环境：模式（按序号）、HDRI 文件、强度、穹顶旋转、是否画出穹顶。
    - 文件不存在时拒绝：`setMap` 遇到不存在的文件会弹模态框。
    - 场景里还没有环境设置的节点时新建一个；能不能新建要实测。
    - 一步撤销。
- 导出 `export_file`（两边都有）：
  - Blender：FBX、glTF/GLB、OBJ、USD。默认导出选中的物体，也可以指定。`options` 按导出器自己的 RNA 属性校验，路径类的选项拒绝。
  - DAZ：FBX、OBJ。默认导出选中的节点。一律静默导出（`RunSilent`），选项按 `getDefaultOptions` 列出的名字校验。
  - 目标文件或会连带写出的文件（`.mtl`、`.bin`、贴图）已存在时拒绝，要覆盖得给 `replace`，并走下面的确认。
  - 结果列出写下的每个文件。场景不变，临时改的选择恢复原样。
- 保存（Blender `save_file`、DAZ `save_scene`）：存到新文件时直接存，覆盖已有文件（包括当前打开的那个）时走确认（用户选择“新文件直存，覆盖要确认”）。DAZ 的 `saveScene(路径)` 等于“另存为”，场景以后就存到新位置；File > Save 的缩略图提示会卡住保存，要实测避开。
- 删除（Blender `delete_objects`、DAZ `delete_nodes`）：
  - 先预览会一起删掉的东西：子物体、穿在人物上的衣物、只被它用到的数据。
  - 按不可撤销对待，一律走确认。原因：DAZ 的移除可能撤销不了，Blender 5.2.5、5.3.0 在重新打开的文件里撤销删除有已知缺陷（#167406）。结果里提醒先保存。
  - DAZ 先实测 `DzDeleteAction` 放在 `beginHold` 里能否撤销，能的话照样走确认，但结果里写明能撤销。
- 确认（用户选择“预览 + 一次性令牌”）：
  - 会覆盖文件或删除东西的调用分两步。不带 `confirm` 时只预览，列出会删掉、会覆盖什么，并返回一次性令牌；带上 `confirm: "<令牌>"` 再调一次才执行。
  - 令牌绑定这次的参数和实例，5 分钟内有效，只能用一次。执行前再核对预览之后场景和目标文件没变。原因：Codex 可能让多个对话共用一个服务器进程。
  - 这些工具标 `destructiveHint: true`，另加 Claude Code 的 `_meta["anthropic/requiresUserInteraction"]: true`，在 auto、bypass 模式下也会问用户。
  - 不做 elicitation：好几个客户端不显示就拒绝，还要为两代协议写两套。
  - 规则写进 `protocol/SPEC.md`，每条有测试。
- 拆分：9a Blender、9b DAZ，各自实测验收；先做 9a（用户选择“确认，先做 Blender”）。
- 工具说明：第二批加完后，每个服务器的 `tools/list` 仍守第 8 项定的上限，初定 DAZ ≤ 18,000、Blender ≤ 19,000 字符，即比瘦身前还短。
- 验收：
  - 每个新工具经 MCP 调用的结果和 DAZ、Blender 里直接读的一致。改场景的工具撤销一步回到原状；删除按预览和确认的规则测，DAZ 能撤销的也测撤销。
  - 负向对照，以下情况都不执行：不带令牌、令牌过期、令牌已用过、参数改了、预览之后场景或目标文件变了、目标文件已存在又没给 `replace`。每条守护拿掉后对应的测试变红。
  - 以下情况给出清楚的报错：HDRI 文件不存在、世界是共用的、导出选项不认识。DAZ 不弹模态框、不卡住。
  - Blender 5.2、5.3 和独立 DAZ 实例里各实测一遍，不碰用户的配置和正在运行的 DAZ、Blender。
  - DAZ 的验收要装新编的插件：每次装之前在对话里征得同意，用户点 UAC。
- 进度（2026-12-07）：
  - 9a（Blender）完成：`set_world`、`export_file`、`save_file`、`delete_objects`，规则 `protocol/SPEC.md` S16、B15 到 B18。实测 `python -I tests/blender/accept_item9a.py`（`work/blender-runs/item9a-20261207-072357`）117 项全过：Blender 5.2.5、5.3.0 有窗口，5.3.0 无窗口；用户的 Blender 配置和 `quit.blend` 没动。
  - 负向对照：服务器的 5 道守护（参数、只用一次、过期、实例、把指纹交给程序）逐个拿掉后 `test_server.py` 的 `test_confirmation` 变红。Blender 端在仓库副本里改代码跑 5.3：去掉“先预览”和“覆盖要 replace”后 17 项变红，去掉指纹核对后 3 项“预览之后有变动”的检查变红。令牌过期只在单元测试里测，实测要等 5 分钟。
  - 工具说明：Blender `tools/list` 18,997 字符（上限 19,000），DAZ 14,032 没变。为了压进上限，Blender 各工具里重复的“按名字找物体”说明改在服务器的 `instructions` 里说一次。
  - 和规划写法的出入（实现细节，不改范围）：`visible_to_camera` 只对 Cycles 有效，实测 EEVEE 不认，工具说明和 SPEC 里写明；`export_file`、`save_file` 存新文件时不用令牌，但带 Claude Code 的 `requiresUserInteraction`，Claude Code 每次都会问用户。
  - 9b（DAZ）完成：`set_environment`、`export_file`、`save_scene`、`delete_nodes`，规则 `protocol/SPEC.md` D13 到 D16，S9、S16 加上 DAZ 的三个确认工具。先在隔离 DAZ 里跑了两次探针（`work/daz-runs/20261207-073459-Probe9b`、`20261207-073840-Probe9c`），把规划里“要实测”的几处定下来：新场景在第一次 Iray 渲染前没有环境节点，`new DzEnvironmentNode()` 加进场景能在撤销步里新建；环境贴图是带贴图的浮点属性，只能用 `setMap`；`Scene.removeNode` 放在撤销步里能一步撤回人物、骨骼和贴合的衣物；`saveScene(路径)` 不弹框。实测 `python -I tests/daz/accept_item9b.py`（`work/daz-runs/item9b-20261207-082326.json`，开着 DAZ 的提示框）38 项全过；用户真实配置里的 `RecentFiles.txt` 被保存改动后由驱动脚本还原，其余没动。安装新编的 DLL 经用户在对话里同意（2026-12-07），原来的 0.1.0 发布版 DLL 备份在 `work/dll-backup`。
  - 负向对照：DAZ 脚本的 14 道守护（指纹核对、先预览、删除和覆盖保存要预览、覆盖要 replace、`RunSilent`、贴图文件夹、恢复选择、内容目录、HDRI 不存在、新建环境节点、嵌套目标、贴合关系、骨骼）逐个拿掉后对应的单元测试变红。
  - 工具说明：DAZ `tools/list` 17,065 字符（上限 18,000），Blender 18,997 没变。
  - 和规划写法的出入（实现细节，不改范围）：删除用 `Scene.removeNode` 而不是 `DzDeleteAction`（两者实测都能撤销，前者不依赖界面动作）；结果里写明一步撤销能恢复，仍一律走确认。DAZ 导出强制关掉贴图文件夹和 Maya 脚本，只写目标文件和 OBJ 的 `.mtl`；文本类选项只收三个轴向。`save_scene` 不拒绝内容目录（用户本来就把场景存在那里），`export_file` 拒绝。

### 10. 补测第 6 项没实测的（2026-12-07 加，已确认）

- 放在第 9 项之后：第 9 项会改 DAZ 插件，真实环境本来就要重装一次，弹 UAC 复制插件正好在这次重装里测。
- 四项：
  - Cursor 本体按 `mcp.json` 启动服务器：只读查看 Cursor 的 MCP 状态或日志，确认 `daz`、`blender` 已连上。要用户打开 Cursor，或同意读它的日志文件夹。
  - Python 路径带空格（8.3 短路径）：在第 6 项的临时环境验收里，改用路径带空格的 Python（Blender 自带的 `C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe`）安装。四个客户端登记的命令都能启动服务器并连到 Blender。
  - 弹 UAC 复制插件：真实环境重装时由 `install.py` 经 UAC 复制新的 DLL，用户点 UAC。之后 DLL 和发布包里的逐字节相同。真实安装每次都要先在对话里征得同意。
  - 在资源管理器里双击 `install.cmd`：由用户自己双击，看窗口里的提示、`install.py status` 的结果。
- 验收：四项各有记录；发现的问题当场修好并补测试。
- 2026-12-07 进展：
  - 弹 UAC 复制插件：完成。用户在对话里同意“真实重装 0.2.0”后，在应用外运行 0.2.0 发布包的 `install.cmd --yes`，退出码 0，用户点了 UAC；装好的 DLL 和发布包里的逐字节相同（SHA-256 `0873210d…`）。应用外运行 `install.cmd status`：四个客户端的登记都指向本项目，Blender 5.2、5.3 的扩展已启用，插件与发布包里的相同。只读检查真实的 5.2、5.3：`dazblender_mcp` 和 DazBlenderBridge 的 `dbb_bridge` 都启用并能加载。原来装着的 9b 版 DLL 没另外备份：和它同源的提交是 `7304697`，可以重编。
  - Python 路径带空格：完成。`tests/install/accept_item6.py` 加了 `--python`，用 Blender 5.3 自带的 `C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe` 安装，42 项全过（`work/install-runs/item6-20261207-084841.json`，不带 DAZ）。Cursor 登记的是 8.3 短路径 `C:\PROGRA~1\BLENDE~1\BLENDE~1.3\…`，其他客户端是完整路径；每个客户端登记的命令都启动了服务器，连到 Blender 5.2、5.3。
  - Cursor 本体按 `mcp.json` 启动服务器：完成。用户在对话里选“现在测”后打开了 Cursor；只读查看它的日志 `%APPDATA%\Cursor\logs\20261207T085403`：`mcp-server-user-daz.log`、`mcp-server-user-blender.log` 都有 “Successfully connected to stdio server”，服务器自报 “dbmcp 0.2.0”。服务器写到 stderr 的启动提示被 Cursor 标成 `[error]`，不是故障。
  - 在资源管理器里双击 `install.cmd`：完成。用户自己双击 0.2.0 发布包的 `install.cmd`，回报窗口里全是 ✓；安装记录的时间更新为 08:57:38。之后在应用外运行 `install.cmd status`：四个客户端都登记的是本项目，Blender 5.2、5.3 的扩展已启用，插件与发布包里的相同。
  - 第 10 项四条都已完成。

### 第 11–14 项（2026-12-07 起草，同日已确认）

- 来由：用户 2026-12-07 在对话里选了本轮做四件事：长渲染不卡 60 秒、工具分档省上下文、常用流程一句话、动画关键帧工具。调研见 `docs/调研-2026-12.md` 第十九节。
- 顺序：第 11 → 12 → 13 → 14 项。用户列的顺序里分档排第二，草稿把它挪到最后，因为第 12、13 项会加工具，分档或预算要等工具定下来再定。
- DAZ 插件：只有第 13 项要重编。重编后装进 DAZ 插件文件夹要先在对话里征得同意，并由用户点 UAC。真实环境要不要重装，每项做完时另外问。

### 11. 长调用不卡 60 秒（已确认，2026-12-07 完成）

- 现状：两边的 `render_image` 最多渲 40 秒。服务器最多等回执 55 秒，超时就报错，之后到的结果会被丢掉。
- 调研结论：Claude Code 能等很久，Codex、dsh、Cursor CLI 默认都是 60 秒。进度通知只有 Claude Code 和 Cursor IDE 认。四个客户端都能用的只有“先开始、再取结果”。
- 做法：
  - 转后台：服务器等回执超过 50 秒时不再报错，而是先返回一个正常结果 `{"status": "running", "job": "<id>", ...}`，写明怎么取结果。
    - 服务器在后台接着等。拿到回执后先留着（图片文件留在信箱的结果文件夹里），取走后删掉；没人取的，完成后 30 分钟删掉。
    - 所有经信箱的工具都这样，不只渲染。
  - `wait_for_job`：两边各加一个服务器工具，按 `job` 最多等 50 秒。拿到了就返回和直接调用相同的结果，图片也在；还没完就再回 `running`；`job` 不认识、过期或已取走时说清楚。
  - 渲染时长：`render_image` 的 `max_seconds` 上限从 40 提到 3600，默认 20 不变。请求的截止时间按 `max_seconds` 加启动余量计算。
  - 进度通知：调用带 `progressToken` 时，服务器每 5 秒发一次 `notifications/progress`，内容是已等的秒数；渲染时总数是 `max_seconds`。
  - 规格：规则写进 `protocol/SPEC.md`，每条都有测试。
- 不做的：
  - MCP tasks 扩展：只有 Claude Code 支持，协议 2027 年可能把它放回核心，到时再看。
  - 转后台以后的取消：渲染到 `max_seconds` 会自己停；转后台之前的取消照旧有效。
- 验收：
  - 本地（假应用端回得慢）：
    - 第一次调用在约 50 秒时返回 `running`，`wait_for_job` 拿到的内容和直接调用的逐字相同。
    - 只有带 `progressToken` 的调用才发进度通知。
    - `job` 不认识、过期或已取走时被拒绝。
    - 负向对照：去掉转后台后测试变红。
  - Blender 5.2、5.3（临时配置）：Cycles 渲染约 90 秒。
    - 第一次调用返回 `running`，之后 `wait_for_job` 拿到的预览和文件一致。
    - 渲染期间 presence 照常更新并标为忙，别的调用报“正忙”；渲染设置照旧还原。
  - DAZ 独立实例：Iray 渲染约 90 秒，要求同 Blender。DAZ 端的工具脚本本来不限 `max_seconds`，所以用已装的 0.2.0 插件，不用重装。
  - Claude Code：用 `claude -p` 和临时配置，让它真跑一次约 90 秒的 Blender 渲染，看它会不会接着调 `wait_for_job` 拿到结果。会用掉少量额度。
- 代价：服务器和 Blender 扩展要改。
- 进展（2026-12-07，完成）：
  - 实现：规则 S17（`protocol/SPEC.md`）。几处实现细节和上面的写法不同：
    - `wait_for_job` 每次最多等 45 秒（上面写 50 秒）：它自己也要在 60 秒内返回，留出余量。
    - 结果读进服务器内存，信箱里不留文件（上面写图片留在结果文件夹）；取一次就删，完成后 30 分钟过期，最多留 50 个，服务器退出即丢。
    - 进度通知的 `message` 写已运行秒数和渲染时限，不带 `total`：渲染加上启动和存盘常超过 `max_seconds`，带了会超过 100%。
    - 请求截止时间：`render_image` 按 3600 + 300 秒，其他工具 600 秒。
  - 顺带修的两处：
    - 信箱清扫期限从 1 小时改为 2 小时：渲染的截止时间 3900 秒超过 1 小时，渲染途中请求会被清掉。加了测试：所有截止时间都短于清扫期限。
    - 转后台的调用，请求 id 被新调用复用时，旧 job 结束不再删掉新调用的取消登记（测试，负向对照变红）。
  - 本地：`tests/test_server.py` 的 `test_long_calls`；负向对照（转后台改成空操作）变红；`python -I tools/check.py` 三个 Python 各 124 项全过。
  - Blender 5.2.5、5.3.0（`tests/blender/accept_item11.py`，记录 `work/blender-runs/item11-20261207-093729`）27 项全过：
    - 50.0 秒回 `running`，期间别的调用立即报“正忙”。
    - 第一次 `wait_for_job`（等 20 秒）再回 `running`，第二次拿到结果；预览和文件尺寸一致。
    - Cycles 实际 91.1 / 90.7 秒；presence 心跳最大间隔 5.2 秒，一直标为忙；渲染设置复原；进度通知 9 条，逐条递增。
    - 第一次跑时 90 秒的渲染在第一次 `wait_for_job`（45 秒）里就完成了，没测到“再回 running”，于是改成第一次只等 20 秒后重跑。
  - DAZ 独立实例 McItem11（已装的 0.2.0 插件，`tests/daz/accept_item11.py`，记录 `work/daz-runs/item11-20261207-094115.json`）21 项全过：
    - G9，1920×1080，Iray 实际 93.2 秒；预览 1024×576。
    - 为了让 Iray 只按时限停，测试把这个实例的 Max Samples 调到 25000（它的上限），关掉 Rendering Quality。实例用完已删，真实配置未变。
  - Claude Code（`tests/blender/claude_item11.py`，记录 `work/blender-runs/claude-item11-20261207-094606`）8 项全过：
    - 提示词没提 `wait_for_job`；它拿到 `running` 后自己调了一次就拿到结果，回答给出文件和 96.4 秒。
    - 花费约 $0.11。`claude -p` 在 `~/.claude/projects` 下留了一个这次临时目录的会话记录文件夹。

### 12. 常用流程一句话（已确认，2026-12-07 完成）

- 现状：在 DAZ 和 Blender 之间送一次东西要调用两次：`export_to_blender` 再 `import_daz_package`，反方向是 `export_to_daz` 再 `load_from_blender`。模型要自己把清单路径从一边抄到另一边。
- 做法（形式：合并工具，用户选择，见“已答复”）：
  - DAZ 服务器加 `send_to_blender`：先在 DAZ 里导出，再让 Blender 导入，一次调用完成。
    - 参数分 `export` 和 `import` 两组，原样交给两个现有工具，按它们的参数定义校验，说明里不再重复一遍。
    - `blender_pid` 可选，只开着一个 Blender 时不用给。
  - Blender 服务器加 `send_to_daz`：先 `export_to_daz`，再 `load_from_blender`，同样分两组，`daz_pid` 可选。
  - 共同规则：
    - 服务器自己经信箱找另一边的实例。两步各是各自程序里的一步撤销，和分开调用时一样。
    - 第一步失败时不发第二步。第二步失败时，结果写明交换包在哪、怎么单独重试。
    - 超过 50 秒时按第 11 项转后台。
- 验收：
  - 本地：假的 DAZ 和假的 Blender 同时在信箱上。
    - 两步发出的请求和分开调用时逐字相同。
    - 以下情况都报清楚：另一边没开、开了好几个、第一步失败、第二步失败。
    - 有负向对照。
  - 实测：独立 DAZ 实例加 Blender 5.3（临时配置）。
    - G9 加一件衣服，一次调用送到 Blender，建出的物体和第 5a 项分两步送时相同。
    - 再从 Blender 一次调用送回一个形态键，DAZ 里的形变值一致。
- 代价：只改服务器，DAZ 插件和 Blender 扩展都不用改。
- 进展（2026-12-07，完成）：
  - 实现：规则 S18（`protocol/SPEC.md`）。两个工具在服务器里跑，和别的调用一样超过 50 秒转后台。实现细节：
    - `export` 组按第一个工具的参数定义校验，问题写成 `export.<参数>`；`import` 组用第二个工具的参数定义，去掉 `manifest`（服务器从第一步结果填上）。
    - 先查另一边：没开、开了好几个却没给 pid、给的 pid 不在监听、正忙、插件里没有第二个工具，都在第一步之前拒绝，什么都不导出。
    - 结果是 `{export, import, blender_pid 或 daz_pid}`，`export` 里去掉“再去另一边导入”的提示。
    - 第二步失败时写明交换包的位置，以及怎么用另一边服务器的工具单独重试。
  - 本地：`tests/test_send.py` 8 项：两个方向发出的请求都和分开调用逐字相同；先查另一边；另一边正忙或插件太旧；参数校验；某一步失败；导出结果没有清单；超时转后台。负向对照三处都变红：去掉先查另一边、去掉 `export` 组校验、让服务器不转后台。
  - 实测（`tests/daz/accept_item12.py`：独立实例 McItem12，加 Blender 5.3.0 临时配置；记录 `work/daz-runs/item12-20261207-095933.json`）33 项全过：
    - 分两步送：`export_to_blender` 19.1 秒，`import_daz_package` 2.3 秒。在 Blender 里撤销一步复原后，`send_to_blender` 一次送 19.3 秒。两种送法的两步结果逐项相同（包里 7 个对象，Blender 建出 8 个物体，集合 Genesis 9），Blender 场景状态也相同；DAZ 场景和撤销记录都没变。
    - 在 Blender 里给 Genesis 9 Mesh 加形态键 McBelly，值 0.7，`send_to_daz` 一次送 0.7 秒。DAZ 里 Genesis 9 上的形变值是 0.7，载入是一步撤销；Blender 场景没变。
    - 用户的 Blender 配置和系统临时文件夹里的 quit.blend 都没变。实例用完已删，真实配置未变。
    - 两次一次送都不到 50 秒，转后台只在本地测试里验证过。

### 13. 动画关键帧工具（已确认，2026-12-07 完成）

- 现状：
  - 动画只能经 DazBlenderBridge 往返，或者开原始脚本自己写。
  - DAZ 的 `set_properties` 在有动画的场景里会在当前帧打键，和在界面里拖滑块一样，但说明里没写。
- 工具：两边各加一个 `set_keyframes`。
  - DAZ：
    - `keys`：节点、属性内部名、帧、值。节点和属性按 `set_properties` 的规则找，值夹到限位。
    - `remove`：节点、属性、帧范围（含两端）。
    - `interpolation`：linear、constant、tcb，不给时用场景的默认值。
    - `timeline`：帧率、动画范围、播放范围、当前帧。按 Bridge 的顺序设：先放宽，再收窄。
  - Blender：
    - `keys`：物体、RNA 路径、帧、值。路径规则同 `set_properties`，包括骨骼 `pose.bones["x"]` 和形态键 `data.shape_keys.key_blocks["x"].value`。
    - `remove`、`interpolation`（bezier、linear、constant）。
    - `timeline`：帧率、起止帧、当前帧，按不会互相推的顺序设。
  - 两边共同的规则：
    - 先全部校验，有一项错就什么都不改。
    - 一次调用是一步撤销；失败时不留下新建的动作或键。
    - 返回每个键改前、改后的值，以及时间轴的改动。
  - 读：DAZ 的 `get_node_details` 给有键的属性加上键数和首末帧。Blender 的 `get_object_details` 已经列出动画，缺键数和首末帧就补上。
  - DAZ `set_properties` 在有动画时打键的行为写进说明和 SPEC，行为本身不改。
- 验收：
  - DAZ 独立实例，用 G9：
    - 在几帧上给骨骼旋转、位移和一个形变打键，逐帧读出的值和给的一致。
    - 删键、改时间轴之后，撤销一步完全复原。旧的播放范围比新范围宽时，撤销后也要复原。
    - 有一项错时什么都不改。
  - Blender 5.2、5.3（临时配置）：
    - 物体变换、骨骼旋转（欧拉和四元数两种）、形态键各打键，读出的值一致。
    - 撤销一步复原，包括新建的动作。有一项错时不留下空动作。
    - 后台模式也能用。
  - 本地测试覆盖参数检查和拒绝路径，并有负向对照。
- 代价：DAZ 插件要重编并安装（要你同意，你点 UAC），Blender 扩展也要改。
- 进展（2026-12-07，完成）：
  - 实现：规则 D17、B19（`protocol/SPEC.md`），D3、D8、B3 补了键数和首末帧。几处实现细节和上面的写法不同：
    - `remove` 不单列，放进 `keys` 的每一项里（同一项先删后打），为了守住说明的总长预算。
    - DAZ 不给 `interpolation` 时是 DAZ 自己的默认 TCB（上面写“场景的默认值”，DAZ 没有场景级的设置）。
    - DAZ 的节点写法说明（`#<id>`、路径、名字或标签）从每个工具的说明挪进 DAZ 服务器的 instructions，和 Blender 的物体写法说明一样只写一次，也是为了预算。
    - Blender 的 `set_keyframes` 除物体模式外也允许姿态模式（给骨骼打键时常在姿态模式）。
  - 预算：加工具后 Blender 的 `tools/list` 是 22,216 字符，超了 22,000。用户在对话里选“压缩说明，守住 22,000”：只改了几个说明的措辞，没删参数和安全提示，现在 DAZ 19,364、Blender 21,994。
  - 本地：`tests/test_daz_tools.py` 新增三项（打键、时间轴、先全部校验），`tests/test_blender_ext.py` 核对 Blender 端的插值和上限与目录一致；DAZ 端七处负向对照都变红。
  - DAZ 插件重编（SHA-256 `e8214090…`），用户在对话里同意后装进插件文件夹，用户点了 UAC，装好的和编出的逐字节相同。
  - Blender 5.2.5、5.3.0 和 5.3.0 后台模式（`tests/blender/accept_item13.py`，记录 `work/blender-runs/item13-20261207-103902`）42 项全过：
    - 物体位置和 hide_render、骨骼四元数和欧拉的一项、形态键、相机焦距各自落在自己数据块的动作和槽上；焦距 0.5 按限位变成 1，结果里带 `requested`。
    - 删键、删光形态键的键（F 曲线一起删，动作留着）、各自一步撤销复原；第一次调用撤销一步后没有动作、没有键，时间轴和值复原，当前帧也回到 1。
    - 中途失败（第三项的枚举值 Blender 不认，前两项和时间轴已经改了）全部还原，不留撤销步骤；各种错误参数都被拒绝，什么都不变。
    - 姿态模式能打键，不给插值时是 Bezier；编辑模式被拒绝。后台模式能打键和设时间轴。
  - DAZ 独立实例 McItem13（`tests/daz/accept_item13.py`，记录 `work/daz-runs/item13-20261207-105208.json`）30 项全过：
    - 24 fps、0–12 帧、当前帧 12；XTranslate、l_forearm YRotate（-200 夹到限位 -135）、面部控制项 `facs_ctrl_MouthSmileWiden` 的键和 DAZ 自己读到的一致，新键是 linear；只在第 6 帧打键的控制项在第 0 帧留下旧值的键（TCB）。
    - `get_node_details` 列出键数和首末帧；第 12 帧上 `set_properties` 会打键（`keyed_frame` 12），撤销一步复原。
    - 删键、删光键各自一步撤销复原；删光键后 DAZ 一个键都不剩（`getNumKeys()` 0），值为 0，stub 已照此改。
    - 撤销第一次调用：时间轴（30 fps、0–30 帧、当前帧 0）和所有键都复原；有一项错时什么都不变，不留撤销步骤。
    - 第一次跑失败过一次：验收脚本挑了 modifier 上的形变值属性，它们的内部名都叫 `Value`（1208 个重名，只能按标签找），改成挑人物身上有唯一内部名的控制项后重跑通过。实例用完已删，真实配置未变。

### 14. 工具上下文（原“工具分档”，已确认，2026-12-07 完成）

- 调研后的变化：
  - 四个客户端都已经能按需载入工具说明：Claude Code 和 Codex 一律延迟载入；Cursor CLI 用到时才载入；dsh 要在登记里写 `toolLoading: on-demand`，写了以后只列每个工具说明的第一行（最多 160 字符）。
  - 用启动参数分档，模型就看不到没开的那一档；运行中切换只有 Claude Code 和 dsh 认。
- 做法（不分档，用户选择，见“已答复”）：
  - 安装程序给 dsh 登记时写 `toolLoading: on-demand`。
  - 每个工具说明的第一句能单独成立，不超过 160 字符，由测试把关。
  - `tools/list` 的总长继续由预算把关，上限提到 DAZ ≤ 20,000、Blender ≤ 22,000 字符（用户选择）。第 11–13 项加工具时就按这个上限。
- 没选的两条：
  - 按原来的选择分档：用启动参数 `--tools core|all`，安装程序默认登记 core 一档（大约 10 个工具），要用全部工具就得重新登记。
  - 按需载入，再加运行中切换（`enable_tools` 加 `tools/list_changed`），但只有 Claude Code 和 dsh 认。
- 验收：
  - dsh 的登记在临时环境里带上 `toolLoading: on-demand`，第 6 项的安装验收（`tests/install/accept_item6.py`）照样全过。
  - 每个说明的第一句都不超过 160 字符，测试先在超长时变红。
  - 两个服务器的 `tools/list` 都守住新的上限。
  - 再跑一次第 8 项的 `tools/tool_choice_check.py`，结果不比这次补跑（9/10）差。
- 进展（2026-12-07，完成）：
  - 截断规则按 dsh 源码（deepseek-harness `packages/mcp/mcp-client/src/tool-loading.ts`）核对：取说明的第一行，合并空白，超过 160 字符时只留前 157 个再加 “...”。所以测试卡的是 157，不是上面写的 160：第一句正好 158–160 字符时会被截掉句号。
  - `tests/test_tool_definitions.py` 新增两项：每个工具的第一句大写开头、完整出现在 dsh 目录显示的文字里；另一项是负向对照（157 放得下，158 被截，160 整行显示，只看第一行，`e.g.` 不算句号）。改写前第一项变红，DAZ 12 个、Blender 11 个工具超长（`wait_for_job` 和 `send_*` 两边共用）。
  - 改写只动措辞：多数是把第一句后的冒号、分号改成句号，`get_scene_summary` 改成 “Start here: summarize …”，`set_environment`、`check_scene`、`set_world` 调了语序；参数和安全提示一条没删。改完 DAZ 19,379、Blender 21,990 字符，守住上限；最长的第一句 DAZ 143、Blender 150。
  - 安装程序给 dsh 的登记加 `toolLoading: on-demand`（`installer.py` 的 `dsh_text`），单元测试先红后绿；《安装与使用》写明这一点。README 和更新日志补了第 11–13 项漏写的内容（`set_keyframes` 两行、工具数 22/23、`wait_for_job`、`send_*`）。
  - `python -I tools/check.py`：三个 Python 各 137 项通过（1 项跳过）。
  - 重打发布包后，`tests/install/accept_item6.py`（记录 `work/install-runs/item6-20261207-111108.json`）50 项全过，含新加的 dsh 按需载入检查。第一次跑 49/50：Claude Code 升到 2.1.337 后，`claude mcp list` 只在信任过的文件夹里检查服务器，临时配置里没有信任记录，显示 “Not checked (folder not trusted)”。验收脚本改为在临时配置里信任它运行的那个文件夹；先用小实验做了对照（不信任 Not checked，信任后 Connected）。
  - `tools/tool_choice_check.py`（记录 `work/tool-choice/20261207-111233-after-item14.json`，约 0.21 美元）：按原判定 9/10，没过的 d4 其实答对了，模型用的是第 12 项新增的 `send_to_blender`（`export.active_morphs: true`），原判定写于第 8 项，只认分两步送。判定改为两种送法都认（三个负向对照都判失败）后，同一份记录重判 10/10；前两次记录重判仍是 9/10（b5）。上次没过的 b5 这次过了。只跑了一次，模型的回答本身有波动。
  - 第 11–14 项一起提交（`ca740fe`，提交前 `check.py` 三个 Python 各 137 项通过）后，用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`，退出码 0：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是第 13 项那版（`e8214090…`），没弹 UAC；Codex、Cursor 的登记内容没变，没有改写。`install.cmd status` 显示四个客户端的登记都指向本项目；装好的服务器和两个 Blender 版本的扩展与发布包、仓库逐字节相同，dsh 两个配置档的 `daz`、`blender` 都带 `toolLoading: on-demand`。当时 DazBlenderBridge 的会话开着一个 `BxLinkG9` 测试实例，没有碰它。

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
   - 后续（2026-12-05）：第 7 项已由那个会话完成并提交（`6789f20`），DAZ 端用的是 C++ 插件。原来的待答问题“是否改为复用本项目的常驻脚本监听”不再需要回答，已删去。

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

## 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
- F. 依赖：Blender 5.3.1 今天出现在 builder.blender.org，但还没有公告和标签。按全局约定应该升到最新稳定版。等公告出来后升级（装在 Program Files，要你同意），之后的实测改用 5.3.1。
