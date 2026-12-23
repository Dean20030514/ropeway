# 规划历史：第 1–14 项

第 15 项（2026-12-07）把 `plan.md` 里已完成的第 1–14 项原样移到这里，一字未改；规划里只留一览表。下面依次是：当时规划开头的状态行和来由、2026-12-05 的现状、第 1–14 项的原文。文中的“本规划”“上面”指当时的 `plan.md`。

## 当时的状态行和来由

> 状态：**已确认**（2026-12-05）。同日起草，用户对 8 个待答问题选择“按你的推荐定”；随后按新事实修订（DAZ 端改用本项目自己的 C++ 插件，见“已答复”第 1、8 条），用户在对话里选择“修订并确认规划，做第 1 项”。
>
> 2026-12-07 新增第 6 项“发布收尾”和第 8–10 项，同日**已确认**：用户在对话里选了本轮做“第二批工具”“工具说明瘦身 + README 整理”“发布准备”“补测安装的未实测项”四件事；对草稿的问题选择四组工具全做、“预览 + 一次性令牌”、“新文件直存，覆盖要确认”，并选择“确认，先做 Blender”（见“已答复”2026-12-07）。顺序：第 8 项 → 第 9 项（9a Blender、9b DAZ）→ 第 6 项发布收尾 → 第 10 项。
>
> 2026-12-07 起草第 11–14 项，同日**已确认**：用户在对话里对待答问题 C、D、E 都选了推荐的答案，并选“确认，先做第 11 项”（见“已答复”2026-12-07 第二组）。顺序：第 11 → 12 → 13 → 14 项。
>
> 2026-12-07 起草第 15–22 项，同日**已确认**：用户在对话里选“确认，先做第 15 项”，对待答问题 G–K 的回答见“已答复”2026-12-07 第三组。顺序：第 15 → 22 项。

内容来自用户 2026-12-05 在对话里的话和选择（“完全摆脱” DazScriptServer 和它的 API 令牌，自己做 AI to DAZ 和 AI to Blender；一个仓库 `DazBlenderMCP`；GPL-3.0-or-later；本轮先建项目骨架；8 个待答问题按推荐定），DazBlenderBridge 规划里的相关决定（第 7 项的信箱通道按能给本项目复用来设计），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的选择写成文末的待答问题。

## 现状（2026-12-05）

- 只有骨架：`AGENTS.md`、`CLAUDE.md`、`README.md`、`LICENSE`（GPL-3.0）、调研报告和本规划草稿。git 已初始化，没有提交，没有 remote。
- DazBlenderBridge 第 7 项已完成并提交（`278851d`）：信箱规格（它的 `format/SPEC.md` “Mailbox”，信箱格式 0.1）、Python 参考实现 `src/dbb_format/mailbox.py`、Blender 端监听，以及 DAZ 端的 C++ 插件 `dsp_DazBlenderBridge.dll`（DS6 SDK 6.26.2026.27900，VS 2026 加 Qt 6.10.3 编译；信箱核心 `daz/plugin/src/DbbMailbox.*` 只用 Qt Core，带 10 个单元测试；有弹窗、忙碌光标或正在渲染时不动）。用户已领到 SDK，插件已装进 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`。
- 本机：DAZ Studio 6.26.2026.30901（Qt 6.10.3）；Blender 5.2、5.3；Python 3.15.2；本机的 Claude 已连着 Blender Lab 官方 MCP（无认证，TCP 9876）。

## 第 1–14 项原文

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
  - 实测发现：DazBlenderBridge 信箱 0.1 的“改名认领、删除撤回”在 Windows 上不互斥（两个线程改名同一文件，2000 个里 940–1250 个两边都成功；改名和删除两边都成功 23–33 个）。本项目改用独占创建的标记文件 `<id>.claim` 仲裁，同样的实验重复 0 次（SPEC.md M7、M9）。经用户同意转告后，DazBlenderBridge 在 `029c519` 也改用同样的标记（它的信箱升到 0.2），两边相同的规则因此多了认领和撤回。用户随后再次确认规格“继续各自一份”（2026-12-05）：信箱位置、收件箱结构、消息内容和版本仍然不同。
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
  - 插件 `daz/plugin/`：信箱核心 `DbmcpMailbox.*` 从 DazBlenderBridge 的 `DbbMailbox`（`029c519`）改写，文件头注明来源；`DbmcpPlugin.cpp` 在主线程用计时器每次认领一个请求，有弹窗、忙碌光标、进度条、渲染、载入或清空场景时不认领；presence 由单独的心跳线程写，工具长时间占住主线程（如渲染）时 presence 照常更新并标为忙，服务器不会误判 DAZ 已关。原始脚本开关是菜单 Connect > DazBlenderMCP > Allow AI Scripts (This Session)，默认关、只管本次会话，开关本身在 C++ 里把关。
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
  - Bridge 会话已把本项调用的函数写进它的 AGENTS.md，当公开接口维护（它的用户同意；Bridge 本地提交 fd7c08c、c4a0fc3、6e2ec47）。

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
  - 这三个 Blender 端函数原先不在 Bridge 的公开接口名单上，经文字请求，Bridge 已登记（2026-12-06，它的提交 `627d08c`）。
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
  - DAZ 侧：`python -I tests/daz/accept_item5b.py` 39 项全过（记录 `work/daz-runs/item5b-20261206-194843.json`，用 Bridge 的 `a087fd2`；之前用旧载入器的一次是 `item5b-20261206-082928.json`；独立实例 McItem5b 和 McItem5bNone，用完删掉）。载入的是 Blender 5.3 侧经 MCP 导出的三个包。
    - 人物包：形变 McBelly 的值是 0.7，姿势预设的 1380 个通道与 DAZ 里读到的一致；结果标明内容目录没有映射，并带上 Bridge 的提示。
    - 烘焙包：贴图挂在 Body 材质的 Displacement Strength 上，范围与包一致，别的材质不变。
    - 衣服包：由 Transfer Utility 适配到 G9（误差 0.044 cm，15 根骨骼），存成可穿戴资产。再次载入被拒，`replace` 后覆盖并列出。每次载入不到 1 秒。
    - 拒绝以下情况，都什么都不改：相对路径、`..`、不存在的路径、别的文件、没有清单的文件夹、5a 的包（方向不对）、版本或格式不对的包。场景里没有人物时载入失败，场景不变。中途失败（贴图已挂上，衣服文件不存在）时整步撤回，材质和全部值回到原样。
    - 撤销：每次载入是一步撤销。不一致的有两处。
      - 人物包撤销后所有值回到原样，但载入的形变 McBelly 和嘴部自动跟随建的一个修正形变留在人物上（值 0，不改形状）：DAZ 用 `openFile` 合并文件时不进撤销栈。
      - 衣服包：起初（Bridge 旧载入器）撤销后适配好的衣服没了，衣服的原始网格却回到场景根上。以文字告诉 Bridge 会话后，它查明 Transfer Utility 会丢掉同一个撤销步里在它之前记录的所有撤销项（所以同一次载入里衣服之前的改动也撤不回），改为锁住撤销栈完成整个衣服步骤（它的提交 `a087fd2`）。现在撤销后适配好的衣服留在场景里，不再冒出原始网格，其余改动正常撤回。
      - 用户裁决（2026-12-06）：形变残留接受并记录；衣服先是接受“原始网格回来”，Bridge 改了以后改为接受“适配好的衣服留下”（SPEC.md D12、工具说明、README）。验收按实测断言只留下这些，形变的值都为 0；用旧载入器的记录核对过，新断言会判失败。
    - 没有 Bridge 脚本时说明 Bridge 没装、什么都不改（负向对照是主运行）。
  - 实测发现并修好的问题：
    - Bridge 的烘焙经骨骼矩阵还原姿势，通道值的最后几位会变（直接调用 Bridge 实测：14 根骨骼，最大差 5.96e-08）。工具改为在 Bridge 算完之后把人物的每个姿势通道精确设回原值（SPEC.md B14），已以文字告诉 Bridge 会话。Bridge 随后经它的用户同意修好了（它的提交 `048b389`，接口不变）；工具里的设回保留，用户装的可能是旧版 Bridge。
    - 验收脚本的问题，已改正：
      - 比较 DSON 时没去掉 `asset_info.modified` 时间。
      - 场景状态带原始值，超出结果的 4 万字符上限；改为只回摘要，原始值留在 Blender 里。
      - `-0.0` 和 `0.0` 的摘要不同。
      - DAZ 侧查姿势通道时，穿戴物骨架里的同名骨骼让查找落空；改为取人物自己的骨骼。
      - 同一个交接包第二次跑 DAZ 侧时，上次存下的衣服让载入被拒；驱动改为先删掉上次 DAZ 运行存进临时内容目录的衣服。
  - 没实测的，只在本地测试里过了参数：`projection` 用模板、`save_clothing: false`、DAZ 端的 `figure` 参数、`morphs`/`pose`/`maps`/`clothing` 设为 false。内容目录已映射的情况也没实测（避免写进用户的内容库）。

#### 5c. 动画（DazBlenderBridge 交换格式 0.10）

- 2026-12-07 加入规划：用户在对话里选择“加进规划并做”。
  - 起因：Bridge 第 10.1 项（它的提交 `ee1dab9`）把动画加进了交换格式 0.10。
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
- 进展（2026-12-07）：已完成，验收全部通过，用的是 Bridge 的 `ee1dab9`。新编的 DLL 经用户在对话里同意（“只装 DLL 再验收”）装进了 DAZ 插件文件夹（SHA-256 `c0b933c0…`）。提交（`27d4af9`）后，经用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是同一版本，没弹 UAC；`install.cmd status` 显示四个客户端的登记都指向本项目。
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

- 2026-12-07 加入规划：Bridge 会话通知它的第 10.2 项（提交 `205002e`）后，用户在对话里选择“加进规划并做”。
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
- 撤销实测和用户裁决（2026-12-07）：用 Bridge `205002e` 试跑时，载入成功后撤销一步，关键帧、帧率、动画范围和当前时间都回来了，但原来比包的帧范围宽的播放范围被截到包的末帧（24 fps 下的 [2000, 12000] 变成 [2000, 4640]）。原因是 DAZ 撤销时先恢复播放范围，这时动画范围还没恢复，播放范围就被截断了；载入失败时取消撤销步骤也一样。
  - 按本项的规定报告用户，用户在对话里选“请 Bridge 修（推荐）”。修法以文字发给 Bridge 会话，它在提交 `57d57e2` 改了 `setTimeline` 的顺序：先把动画范围扩成新旧并集，再设播放范围，最后设新的动画范围。它自己也实测过，并有旧版本做负向对照。
  - 本项要求 Bridge `57d57e2` 及以后的版本。工具在载入失败时自己还原时间轴的代码保留，给更早的加载器兜底；它的负向对照在本地测试里。
- 进展（2026-12-07）：已完成，验收全部通过。
  - 新编的 DLL 经用户在对话里同意（“等 Bridge 修完再装”）在 Bridge 提交 `57d57e2` 之后装进 DAZ 插件文件夹（SHA-256 `c183d762…`）。
  - 提交 `0025f72` 后，用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`，退出码 0：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是同一版本，没弹 UAC。`install.cmd status` 显示四个客户端的登记都指向本项目；装好的服务器 `catalog.py` 和两个 Blender 版本的扩展 `bridge.py` 与仓库里的相同。
  - Blender 侧：`python -I tests/blender/accept_item5d.py` 31 项全过（记录 `work/blender-runs/item5d-20261207-052658`，Bridge `57d57e2`）。Blender 5.2.5 和 5.3.0 各一个带窗口的实例，导入第 5c 项动画包（场景变为 30 fps、第 0–29 帧、当前第 12 帧）后导出：
    - `animation: true`：姿势预设有 1390 个通道，其中 618 个逐帧有值；清单和结果的时间轴是 30 fps、第 0–29 帧、当前第 12 帧，人物节点的移动也在里面。第 5c 项 DAZ 打的关键帧值原样回来：左上臂 Z 第 10 帧 -40、右大腿 X 第 8 帧 -30、髋 Y 位移第 29 帧 -5、人物 X 位移第 29 帧 40。
    - 文件和时间轴与直接调用 Bridge 的 `plan_export` 一致，通过 `validate.py --strict`。导出用时不到 1 秒。
    - 导出前后当前帧、时间轴、姿势、所有关键帧和数据块数都不变，也不加撤销步骤。
    - `frame_start: 5, frame_end: 14` 导出第 5–14 帧，数值与整段导出的第 5–14 帧相同；不带动画的导出（负向对照）没有时间轴，数值等于第 12 帧的。
    - 只给 `animation` 不给 `pose`、不带动画却给帧参数、空范围、给衣服加动画，都按 `invalid_arguments` 拒绝；负数帧和小数帧被服务器的参数校验拦下。这些情况都什么也不写。
  - DAZ 侧：`python -I tests/daz/accept_item5d.py` 27 项全过（记录 `work/daz-runs/item5d-20261207-052528.json`，独立实例 McItem5d，用完删掉）。载入的是 Blender 侧 04:22 那轮导出的包：从 `205002e` 到 `57d57e2`，Bridge 的导出器和包的写法都没变。场景是 G9，时间轴设为 24 fps、动画范围第 0–100 帧、播放范围第 10–60 帧、当前第 7 帧，左上臂 Z 在第 5、40 帧有关键帧。
    - 故意让第二个姿势预设缺一帧（第一个已经打上关键帧、时间轴也已经改了）：经工具载入时报失败，关键帧和时间轴都原样；直接调用 Bridge 的加载器再取消撤销步骤，也都原样。
    - 动画包：载入用时 0.61 秒，DAZ 变为 30 fps、动画和播放范围第 0–29 帧、当前第 12 帧。在第 0、5、8、10、12、20、29 帧上，1390 个通道都显示预设的值，没有被挡住的通道。往返值误差在 1e-5 以内。范围外的旧关键帧保留，范围内的被替换。撤销一步后关键帧和时间轴完全复原。
    - 第 5–14 帧的包：DAZ 变为第 5–14 帧、当前第 12 帧，抽样帧的值都对。静态姿势包（负向对照）：结果没有时间轴，DAZ 的时间轴不变。
  - 试跑中发现并改掉的问题：
    - 只给 `animation` 时，工具先报“nothing to send”。改成先说要加 `pose: true`，并加了源码顺序断言，修之前这条断言会失败。
    - 验收脚本有两处写错：负数帧和小数帧的拒绝信息格式判断错了；负向对照按“取消撤销不碰时间轴”来预期，与实测不符。
  - 没实测的情况只有本地测试（含负向对照）：
    - Bridge 的 `plan_export` 没有动画参数时，`export_to_daz` 拒绝；
    - DAZ 加载器早于第 10.2 项时，`load_from_blender` 拒绝；
    - 加载器在 `205002e` 到 `57d57e2` 之间时，工具在载入失败后自己还原时间轴。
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
  - 弹 UAC 复制插件：完成。用户在对话里同意“真实重装 0.2.0”后，在应用外运行 0.2.0 发布包的 `install.cmd --yes`，退出码 0，用户点了 UAC；装好的 DLL 和发布包里的逐字节相同（SHA-256 `0873210d…`）。应用外运行 `install.cmd status`：四个客户端的登记都指向本项目，Blender 5.2、5.3 的扩展已启用，插件与发布包里的相同。只读检查真实的 5.2、5.3：`dazblender_mcp` 和 DazBlenderBridge 的 `dbb_bridge` 都启用并能加载。原来装着的 9b 版 DLL 没另外备份：和它同源的提交是 `35d9446`，可以重编。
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
  - 第 11–14 项一起提交（`179c23a`，提交前 `check.py` 三个 Python 各 137 项通过）后，用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`，退出码 0：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是第 13 项那版（`e8214090…`），没弹 UAC；Codex、Cursor 的登记内容没变，没有改写。`install.cmd status` 显示四个客户端的登记都指向本项目；装好的服务器和两个 Blender 版本的扩展与发布包、仓库逐字节相同，dsh 两个配置档的 `daz`、`blender` 都带 `toolLoading: on-demand`。当时 DazBlenderBridge 的会话开着一个 `BxLinkG9` 测试实例，没有碰它。

## 第 15–26 项（2026-12-10 从 plan.md 原样移来）

第 16 项仍在 `plan.md`（推送日的步骤没做完）。下面是第 15–22 项、第 23–26 项两批的说明和各项原文，以及当时“下一轮的候选”一节。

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

## 第 16、27、30 项（2026-12-11 从 plan.md 原样移来）

第 27、30 项完成后，它们的原文和第 16 项的旧原文（`release-0.2` 那套步骤 12-11 作废，规划里改写成发布 0.3.0 的步骤），连同当时的状态行、一览表后的一句说明和已答完的待答问题 F，原样移到这里，一字未改。文中的“本规划”“上面”指当时的 `plan.md`。

<!-- 当时的状态行 -->

> 状态：第 1–14 项已完成（2026-12-05 至 12-07）。第 15–22 项 2026-12-07 已确认；到 2026-12-08：第 15、17–22 项完成（第 17 项换装了 Blender 5.3.1）；到 2026-12-09：第 23 项完成（实测已合并重跑；审阅发现的缺陷 B 已实测，怎么改待用户决定），第 24、25 项完成，第 26 项完成（12-09 在用户真实环境只读自检过一次）；第 16 项推送日之前的部分完成（12-08 补了许可声明头，做完了发布预备），推送日（12-10）的步骤待做；第 23–26 项和第 16 项的“发布预备”2026-12-08 起草，同日已确认。第 27–30 项 2026-12-10 起草，同日已确认，按 27 → 30 → 28 → 29 做；12-10 没有发布 0.2.0，第 16 项推送日的步骤留到 12-20。第 27 项 12-10 完成（`6dec938`）；第 30 项进行中，30.1（Rust 服务器）、30.2（Rust 安装程序）12-11 完成，30.3（打包、文档、删掉 Python 版）12-11 完成，实测验收通过；收尾时用户定了（“已答复（2026-12-11）”）：12-20 首次公开发布 main，版本号 0.3.0；删掉 `catalog.py`（30.4，12-11 完成）；Ferry 的衣服选项排成第 31 项（草稿待确认）。顺序 30.4 → 28 → 29 → 31，下一项是 28。各批规划的确认经过见文末的“已答复”。

<!-- 当时第 15–26 项一览表后的说明 -->

真实环境 12-09 装的是 main `ed74e58` 构建的开发版（插件 `82AA0238…`，服务器和 Blender 扩展同一个发布包）。

<!-- 16. 发布前体检（当时的原文） -->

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

<!-- 第 27–30 项的来由和第 27 项 -->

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

<!-- 第 30 项 -->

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

<!-- 当时的待答问题 F -->

- F. 依赖：Blender 5.3.1 今天出现在 builder.blender.org，但还没有公告和标签。按全局约定应该升到最新稳定版。等公告出来后升级（装在 Program Files，要你同意），之后的实测改用 5.3.1。
  - 2026-12-07 第二十节调研：发布分支已有 “5.3.1 release” 提交，builder 列为 Stable，仍没有标签和公告。第 17 项开工时再查。
  - 2026-12-08 第二十一节调研：标签、发布说明和下载都有了，见第 17 项进展。

<!-- 2026-12-11 选进第 32–38 项的“下一轮的候选”原文 -->

2026-12-11：下面的候选用户全选了，排成第 32–38 项（相机回 DAZ 是第 34 项，身材滑块第 33 项，和 Ferry 对齐并进第 16 项，清理 `work/` 和升级 Codex 是第 32 项，CI 第 38 项，两项 Rust 重构是第 36、37 项）；原文留在这里到第 32–38 项确认为止。依赖一条里没选的：Claude Code 2.1.337 落后于 2.1.345（它自己更新）；Blender 5.2.6 出来后再问。

- `export_to_daz` 和 `send_to_daz` 带上 Blender 的相机（2026-12-10 第 27 项期间记下）：Ferry `6bfb697`（19.3，本地提交）新增 `exporter.plan_export(..., cameras=())`、`plan_cameras`、`export_cameras`，DAZ 端 `loadPackage()` 读 `manifest.cameras`（选项 `cameras`、`camera`，结果多 `cameras[]` 和 `scene`；视口相机和渲染尺寸不在撤销步里）。只新增接口，不跟进也不影响现有工具。
- 跟进 Ferry 21.1 的身材滑块（2026-12-11 整理时记下）：Ferry `6b6ae58`（本地提交，格式仍 0.12）新增 `shapeGroups(nodes)`，列出身材组（控制数、形态键数、内存、辅助骨骼数），它们的键和表情滑块组一样放进 `exportPackage` 的 `sliders`。本项目 `export_to_blender` 的 `sliders` 只按 `sliderGroups` 核对（`dbmcp_tools.dsa` 的 `sliderKeys`），身材组的键现在会被拒。
- 0.3.0 和公开的 Ferry 对齐（2026-12-11 整理时记下，可并进第 16 项）：Ferry 的规划 12-20 在 `a12ed97` 打 `v0.3.0`（格式 0.11），0.4.0（格式 0.12）发布另问。本项目的 `all_cameras`、`all_lights`（DAZ）和 `set_camera`、`set_world`（Blender）要 Ferry 0.4.0，装 0.3.0 时会清楚地拒绝并让用户装 0.4.0，但公开的 0.4.0 那时还没有；《安装与使用》第 10 行还写“DazBlenderBridge 0.2.0 或更新”，和 README 的“Ferry 0.3.0 或更新”不一致。
- 整理 `work/`（2026-12-11 整理时记下）：约 6.1 GB，其中 `daz-runs` 3.3 GB、`item24` 工作树 1.5 GB、`blender-runs` 1.1 GB、`release-0.2` 工作树 0.3 GB。`release-0.2` 分支 12-11 起作废（第 16 项写“留着备查”），`item24` 分支停在 `c60bf08`。删工作树、分支或旧记录都要用户同意。
- 公开后加 CI（2026-12-11 整理时记下）：12-20 公开后没有任何自动检查。`dbmcp.exe` 只能在 Windows 上编和测，所以要 Windows runner；公开仓库用 GitHub 托管的 runner 不计费，仍照全局约定（触发方式、`concurrency`、`timeout-minutes`、定时每月 1 日）。
- 依赖（全局约定，2026-12-11 查）：Rust 1.100.1、`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、Node 26.15.0、Python 3.15.3 都是最新稳定版，`cargo update --dry-run` 没有可升的；Rust 1.101 约 12-24。本机 Codex 0.174.0 落后于 0.177.1（12-11），Claude Code 2.1.337 落后于 2.1.345：升级后重跑 `tools/codex_lease_check.py`。Blender 5.2.6 的里程碑定在 12-15，发布后再问；#167406 的修复（`!167508`）只进了 main，还没核对 5.2.6、5.3.2 是否带上。
- Rust 重构候选（全局约定“编程语言”，2026-12-11 列）：还不是 Rust 的部分里，Blender 扩展（`blender/` 约 3,900 行、随扩展发的 `src/dbmcp` 约 870 行）只能是 Python，DAZ 工具脚本（约 2,740 行 DAZ Script）和 DAZ 插件（C++，DS6 SDK、Qt）受宿主限制，都不重构。能改的两块：
  - 构建和驱动脚本：`tools/*.py` 6 个约 880 行（`check.py`、`build_release.py`、`build_blender_ext.py`、`build_daz_plugin.py` 等）和 `tools/*.ps1` 2 个约 350 行（`daz_run.ps1`、`claude_code_check.ps1`），估计 Rust 1,500 行左右。收益小：只在开发机上跑，测试本来就要 Python（扩展的测试必须在 Blender 自带的 Python 上跑），换掉后仍离不开 Python。
  - 对着 exe 的黑盒测试：`tests/` 里约 2 万行 Python 中只测 exe 的那部分，可改成 Rust 集成测试。代价大（几天），扩展那一半仍是 Python，测试会分成两种语言。

## 第 28、29、31、32 项和 12-10 以前的“已答复”（2026-12-16 从 plan.md 原样移来）

第 28、29、31、32 项 2026-12-11 完成后，它们的原文，连同当时的状态行、改动前的两句说明、第 32–38 项引言里过时的预算一条、12-10 以前（第 1–30 项的问题）的“已答复”和当时的“下一轮的候选”，原样移到这里，一字未改。文中的“本规划”“上面”“下面”“文末”指当时的 `plan.md`。

<!-- 当时的状态行 -->

> 状态（2026-12-11 整理）：第 1–15、17–27、30 项完成（第 30 项：服务器和安装程序改写成 Rust 的 `dbmcp.exe`）。第 28、29 项完成（12-11：28 在桌面版聊天里实测，29d 中止 DAZ 渲染）；第 16 项改成 12-20 推送日首次公开发布 main 的 0.3.0，推送日之前的本地步骤还没做。第 27–30 项 2026-12-10 起草、同日确认，顺序 27 → 30 → 28 → 29，第 31 项排在 29 之后。第 32–38 项 2026-12-11 起草（用户选的本轮任务），同日连同第 31 项确认（“确认，功能先”，待答问题 W–Z 的答复见“已答复（2026-12-11 第二组）”），顺序 32 → 29d → 31 → 33 → 34 → 35 → 第 16 项推送日之前的步骤 → 12-20 发布 → 36 → 37 → 38；第 32、29d、31 项 12-11 完成，下一项是 33。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。

<!-- 当时的两句说明（规划开头、第 27、30 项一节） -->

> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

来由、做法、进展和实测记录 2026-12-11 原样移到了 [`plan-history.md`](plan-history.md) 的“第 16、27、30 项”一节。第 27–30 项 2026-12-10 起草、同日确认（“已答复（2026-12-10）”）；第 28、29 项还没做完，留在下面。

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

<!-- 当时第 32–38 项引言里的预算一条 -->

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

<!-- 当时的“下一轮的候选” -->

2026-12-11：当时列的候选用户全选了，排成第 32–38 项（清理 `work/` 和升级 Codex 第 32 项，身材滑块第 33 项，相机回 DAZ 第 34 项，两项 Rust 重构第 36、37 项，CI 第 38 项，和公开 Ferry 对齐并进第 16 项）；原文移到 `plan-history.md`“第 16、27、30 项”一节末尾。没选的只剩依赖里的两条：Claude Code 2.1.337 落后于 2.1.345（它自己更新）；Blender 5.2.6 计划 12-15 发布，出来后再问。

12-08 的那几封来信原样移到了 `plan-history.md`（都已由第 25 项处理）。

## 第 33、34、39 项，第 16 项和第 32–38 项引言的旧文，12-11 的“已答复”（2026-12-17 从 plan.md 原样移来）

第 33、34、39 项 2026-12-16 完成后，它们的原文，连同当时的状态行、第 16 项暂停前的步骤和 12-11 Ferry 的来信、第 32–38 项的引言（来由、顺序、Ferry、预算）、2026-12-11 的两组“已答复”和 2026-12-16 整理的“下一轮的候选”，原样移到这里，一字未改。文中的“本规划”“上面”“下面”“文末”指当时的 `plan.md`。

<!-- 当时的状态行 -->

> 状态（2026-12-16 整理）：第 1–15、17–32 项完成（第 28 项 Claude 桌面版、第 29 项简便化 a–d、第 31 项衣服选项、第 32 项升级 Codex 和清理 `work/`，都在 12-11 完成）。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 39–44 项 12-16 起草，用户同日在对话里确认（见“已答复（2026-12-16）”）；顺序 39 → 33 → 34 → 35 → 40 → 36 → 37 → 41 → 42 → 43 → 44；第 39、33、34 项 12-16 完成，下一项是 35。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。

<!-- 第 16 项（当时的全文） -->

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

<!-- 第 32–38 项的引言 -->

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

<!-- 第 39–44 项一节里的第 39 项 -->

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

## 第 35、36、40、42、45、46 项，第 37 项第一至十二批，第 35–46 项各批的引言，12-16 的“已答复”（2026-12-17 晚从 plan.md 原样移来）

第 35、36、40、42、45、46 项 2026-12-17 完成（第 35 项量过不做）、第 37 项做到第十二批后，它们的原文，连同当时的状态行、第 35–38 项、第 39–44 项、第 45、46 项各批的引言、2026-12-16 的“已答复”和 2026-12-17 上午整理的“下一轮的候选”，原样移到这里，一字未改。第 37 项的范围、做法和验收还在 `plan.md`，这里只有各批的进展。文中的“本规划”“上面”“下面”“文末”指当时的 `plan.md`。

<!-- 当时的状态行 -->

> 状态（2026-12-17 整理）：第 1–15、17–34、36、39、40、42、45、46 项完成（第 33、34、39 项 2026-12-16 完成，第 36、40、42、45、46 项 2026-12-17 完成）。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 35 项（batch）2026-12-17 量过后不做：模型已经并行发调用，没有可省的（见该项）。已确认、还没做的是第 37、41、43、44 项。2026-12-17 起草第 45、46 项、把调研得出的做法补进第 35–37、41–44 项，用户同日确认，并把第 42 项挪到第 37 项之前（“已答复（2026-12-17）”）：顺序 45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44，下一项是 37。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。

<!-- 第 35–38 项的引言（当时的全文） -->

### 第 35–38 项（2026-12-11 起草，同日已确认）

- 来由和当时的顺序（功能先，赶 12-20）在 `plan-history.md`；12-16 起顺序以“第 39–44 项”一节为准，第 38 项暂停。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：第 46 项后是 `tools/list` DAZ ≤ 20,550、Blender ≤ 24,015 字符，模型读到的 ≤ 17,100、≤ 20,430（第 34 项后 Blender 是 23,820、20,240；`rust/tests/tool_definitions.rs`，第 37 项前是 `tests/test_tool_definitions.py`）。

<!-- 第 35 项（当时的全文） -->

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

<!-- 第 36 项（当时的全文） -->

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

<!-- 第 37 项第一至十二批的进展（当时的全文；第 37 项本身还在 plan.md） -->

### 37. 黑盒测试改成 Rust 集成测试（进展）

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

<!-- 第 39–44 项的引言（当时的全文） -->

### 第 39–44 项（2026-12-16 起草，同日确认）

- 来由：用户 2026-12-16 在对话里选了本轮做第 33、34 项（第 35 项挪后）和下面的新候选全选；Rust 重构候选选“都换”；随后说“在我要求发布之前，不考虑发布的事”（第 16、38 项和代码签名因此暂停）。见“已答复（2026-12-16）”。调研见 `docs/调研-2026-12.md` 第二十四节。
- 顺序（用户 2026-12-16 选“功能先”，第 35 项“放回 34 之后”）：39 → 33 → 34 → 35 → 40 → 36 → 37 → 41 → 42 → 43 → 44。
  - 39 在前：第 33、34 项的实测直接在 Blender 5.2.6 上跑，不用再重跑一遍。
  - 33、34 在 Rust 重构之前：它们改的是 Blender 扩展和 DAZ 工具脚本（宿主语言，不换），单元测试在留 Python 的 `test_blender_ext`、`test_daz_tools` 里，只有实测驱动里加的几十行检查要等第 37 项再移植一遍；真实环境装的开发版在 Blender 里应用过身材后送回 DAZ 有已知问题（第 16 项的记录），第 33 项做完才能装上修好的版本。
  - 40 在 36、37 之前：它要重录金样，第 37 项的 Rust 测试直接对新金样。
  - 41 在 37 之后：精简时两套测试都在；42、43 在 41 之后：它们把信箱和记录的代码抽成服务器、Blender 扩展、DAZ 插件共用的 Rust 库，在精简过的代码上抽。
- 每项单独一次改动；替换类的（42–44）在同一次改动里删掉旧实现、它的测试和用法（全局约定“编程语言”）。

<!-- 第 40 项（当时的全文） -->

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

<!-- 第 42 项（当时的全文） -->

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

<!-- 第 45、46 项的引言（当时的全文） -->

### 第 45、46 项（2026-12-17 起草，同日确认）

- 来由：用户 2026-12-17 在对话里选了本轮做规划里的第 35–44 项（照原顺序）和四个新候选全选（把接口清单发给 Ferry、清理 `work/`、AGENTS.md 精简、Blender 渲染可中止；最后一条起草时建议不做），Rust 重构候选选“并进第 37、42 项”（已写进那两项）。调研见 `docs/调研-2026-12.md` 第二十五节，调研得出的做法也补进了第 35–37、41–44 项（各标“2026-12-17 加”）。
- 顺序（用户 2026-12-17 选“42 挪到 37 前（推荐）”，“已答复（2026-12-17）”）：45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44。
  - 45 在前：收拾不碰代码，腾出的空间和精简过的 AGENTS.md 之后都用得上。
  - 46 紧跟 35：功能先（12-16 用户选的“功能先”），两项都改 Blender 扩展的宿主代码；46 不改 `mailbox.py`，不受“先替换再加功能”的约束。
  - 42 挪到 37 之前（和 12-16 确认的顺序不同）：第 37 项的 Rust 测试要 Rust 的信箱监听端，第 42 项正好做出它；照原顺序要先给第 37 项写一个能按脚本控制的 Python `fakeapp.py`，到第 42 项再删。代价：第 42 项抽出的共用库是从没精简过的代码里抽的，第 41 项再一起精简。

<!-- 第 45 项（当时的全文） -->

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

<!-- 第 46 项（当时的全文） -->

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

<!-- 2026-12-16 的“已答复”（当时的全文） -->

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

<!-- 2026-12-17 上午整理的“下一轮的候选”（当时的全文） -->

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

## 第 37、47–51 项，第 37 项和第 47–54 项的引言，12-17 的两节“已答复”和 12-17 晚的“下一轮的候选”（2026-12-18 从 plan.md 原样移来）

第 37 项（12-17 做完全部十六批）和第 47–51 项（12-17 做完）在 plan.md 里各留一行表格。下面依次是：整理前的状态行；第 37 项那一节的引言（“第 37、41、43、44 项”，第 41、43、44 项本身留在 plan.md）；第 37 项全文；第 47–54 项的引言（第 52–54 项本身留在 plan.md）；第 47–51 项全文；12-17 晚和 12-17 的“已答复”；12-17 晚的“下一轮的候选”；当时的“待答问题”。

> 状态（2026-12-17 第二次整理）：第 1–15、17–34、36、37、39、40、42、45、46 项完成；第 35 项（batch）2026-12-17 量过后不做：模型已经并行发调用，没有可省的。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 37 项 2026-12-17 完成：单元级黑盒测试和十六批实测驱动都改成了 Rust。第 47–54 项和第 41 项的扩大 2026-12-17 晚起草、同晚确认（“已答复（2026-12-17 晚）”）；第 47–51 项 2026-12-17 完成；还没做的顺序 52 → 41 → 43 → 44 → 53，第 54 项由用户定时间。第 55–58 项（两个仓库合成一个）2026-12-17 晚起草、同晚确认，2026-12-18 移到仓库根目录的规划（[`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)）：接下来的顺序 55 → 56 → 52 → 57 → 41 → 58 → 53。第 55 项：12-18 两个仓库合成了 `DazBlender`，本项目在它的 `mcp\` 里，进展见根目录的规划。各批规划的确认经过见文末的“已答复”，没排进规划的见“下一轮的候选”。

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

### 待答问题（2026-12-17 晚的写法）

- B. GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。
  - 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
  - 2026-12-16：发布暂停，等用户要求发布时再问。
- AB、AC、AD（2026-12-16）同日答复，见 `plan-history.md` 的“已答复（2026-12-16，本轮选题）”；S–AA（2026-12-11）的答复 2026-12-17 移到了 `plan-history.md`。
- AE、AF（2026-12-17）同日答复，见“已答复（2026-12-17，本轮选题）”。
- AG、AH（2026-12-17 晚）同晚答复，见“已答复（2026-12-17 晚，本轮选题）”。
- AI–AL（2026-12-17 晚，第 55–58 项的草稿）同晚答复；问时的原文和答复 2026-12-18 移到仓库根目录的规划。

## 第 41、52、59–63 项，第 55–58 项的指引，12-18 的三节“已答复”、待答问题和候选（2026-12-23 从 plan.md 原样移来）

依次是：当时的状态行、第 41、52 项、第 59–64 项的引言、第 59–63 项、第 55–58 项的指引、“下一轮的候选”、“待答问题”和三节“已答复”。

> 状态（2026-12-18 第三次整理）：第 1–15、17–34、36、37、39、40、42、45–52、59–63 项完成；第 35 项（batch）2026-12-17 量过后不做。第 16 项（首次公开发布）和第 38 项（公开后加 CI）2026-12-16 暂停：用户说“在我要求发布之前，不考虑发布的事”。第 55–58 项（两个仓库合成一个）2026-12-18 移到了仓库根目录的规划（[`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)）：第 55 项 12-18 把两个仓库合成了 `DazBlender`（本项目在它的 `mcp\`，剩用户的两步），原第 43 项并进第 57 项，原第 44 项并进第 58 项。12-18 用户选了本轮的任务，据此起草的第 59–64 项和新顺序同日确认（文末“已答复（2026-12-18，本轮选题）”，待答问题 AM、AO、AP）：还没做的顺序 57 → 41 → 64 → 58 → 65 → 53（2026-12-18 再改，见下一段；第 57 项 12-18 只剩信箱部分，等 Ferry 第 32 项；第 41 项 12-18 开工，进展见该项末尾；第 56–58、65 项在根目录的规划里，第 56 项 12-18 由 Ferry 的会话做完，`a20627d`；第 61 项经用户同意提到第 52 项之前做完；第 62 项照 AO 不改代码），第 54 项由用户定时间；根目录第 65 项（候选 p）照 AN 排在第 58 项之后。12-17 及以前各批规划的确认经过在 `plan-history.md` 的各节“已答复”，以后的写在文末；没排进规划的见“下一轮的候选”。
>
> 2026-12-18 再改（用户确认根目录第 66–74 项“合成一个产品”，根目录待答问题 AQ、AR，答“照推荐确认”）：第 41 项第三批变成根目录 68.1，第 57 项的信箱部分、第 58、65 项并进根目录第 69、72、70–71 项，第 53 项由根目录第 74 项替代。还没做的顺序：根目录 66 → 67 → 68.1，等 Ferry 32 → 35.0 → 29.4 的时候做第 64、54 项，再接根目录 68.2 → 74。根目录第 67 项把本规划没做完的项挪进根目录那一份，在那之前本规划照旧管本项目的项。
>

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

### 64. 长任务用 MCP Tasks 回（2026-12-23 从 “MCP Events” 改来）

原来的范围（2026-12-23 从根目录规划挪来）：

- 来由：用户 2026-12-23 选“改做 Tasks”（AV）。Events 的官方文档说，客户端等的是自己发起的长任务的结果时，应该用 Tasks；Events 要设实验变量、只在终端里能用、不能和 Code Mode 同开，通知里也不带结果。原来的 Events 草稿在 `mcp/docs/ai/agents/plan-history.md`，两种机制的调研在 `mcp/docs/调研-2026-12.md` 第二十九节。
- 现状：一次调用超过约 50 秒，服务器先回一段文字（任务号和“用 `wait_for_job` 取”），模型自己反复去取。
- 规范：扩展 `io.modelcontextprotocol/tasks`（[ext-tasks](https://github.com/modelcontextprotocol/ext-tasks) 的 `specification/2026-07-28/tasks.md`），只用于 2026-07-28 协议。支持它的有 Claude Code（终端 2.1.304 起，桌面版的本机会话 2.1.331 起，默认就开）；Codex、Cursor 不支持，照旧用任务号加 `wait_for_job`。
- 做法：
  1. `server/discover` 的 `capabilities.extensions` 里声明它；旧协议的 `initialize` 不声明。
  2. 只有这次请求的 `_meta["io.modelcontextprotocol/clientCapabilities"].extensions` 里带着它，超时的调用才回 `resultType: "task"`（任务 id、状态、保留时间、建议的轮询间隔）；否则回的文字和现在一字不差。
  3. `tasks/get`：没做完回 `working`，做完回 `completed` 和原来的工具结果（工具自己报错也是 `completed` 加 `isError`）；结果取走后，保留时间内还能再取。`tasks/cancel` 照现在取消任务的规则走。
  4. 任务 id 用猜不出来的长随机串，不用现在的 `job-<6 位>`；别的会话（S19 的租约）拿到 id 也取不到。
  5. 不认识的 id 回 `-32602`，没声明这个扩展的请求回 `-32021`。
  6. `protocol/SPEC.md` 加 S 系列规则，写明对照的规范提交。
- 验收：
  1. Rust 黑盒测试：声明与不声明、旧协议、转成任务、`tasks/get` 三种状态、取两次、取消、过期、别的租约、没带标记时输出不变；每条规则至少去掉一次实现，看测试变红。
  2. 用户在自己的终端或桌面版里实测一次：让 AI 渲一张超过 50 秒的图，不插话，看它做完后会不会自己接着说。会不会在会话空闲时自动接着说，官方文档没写清，是这次要看的。
- 代价：服务器多一套任务的请求；只有 Claude Code 用得上；协议 2027 年可能把它并进核心，到时再对一次。

2026-12-23 完成（验收第 2 条的用户那一次还没做，留在根目录规划里）：

- 规则写成规格 S22，对照 ext-tasks 提交 `09781e8` 的 `specification/2026-07-28/tasks.md`。实现全在 `rust/src/server.rs`：任务就是原来的任务，换成 128 位的随机 id、记下是哪个会话的，结果留一小时（原来的任务 30 分钟），取多少次都行；`wait_for_job` 拿任务的 id 也能取，取了不会用掉。没带标记的请求和旧协议回的内容不变。
- 单元和黑盒测试：`tests/server.rs` 新加 `tasks_extension`、`tasks_refused`，`discover` 加了声明。13 条负向对照（不声明；没带标记也回任务；没带标记、旧协议、别的会话也能用 `tasks/*`；`job-` 开头的 id 也能当任务取；只留 30 分钟；永远不忘；`wait_for_job` 取走后没了；`tasks/cancel` 什么都不做；不能停的工具也去停；短 id；不写 `resultType`）全部变红。其中“不能停的工具也去停”第一次没变红，补了断言。黄金记录按 AGENTS.md 重录，两份各只差 `server/discover` 一行。
- 真实的 Claude Code 2.1.352 加 Blender 5.3.1，90 秒的 Cycles 渲染，`cargo xtask accept blender 11-claude --tasks`：8 条全过，跑了两次。约 50 秒时 Claude Code 收到任务，这一轮就结束了；会话空着，它自己约每 2 秒查一次 `tasks/get`；渲染完 2–3 秒后它自己开了新的一轮，说出文件和用时，全程没有调用 `wait_for_job`。所以调研里没查清的那件事（空闲时会不会自己接着说）在 `claude -p` 里是会的。
- 要不要任务由客户端每次调用自己定：普通的 `claude -p "……"` 连接时声明支持，但 `tools/call` 里不带标记（抓下来的原文，文档也这么写），所以还是任务号加 `wait_for_job`；不带 `--tasks` 的同一个验收照旧 8 条全过，正好是对照。`claude -p` 要走任务，得用 `--input-format stream-json`、设 `CLAUDE_AUTO_BACKGROUND_TASKS=1`，而且任务做完之前不能关掉输入。
- 费用（同样的问法各一次）：走任务 0.048 美元，不走任务 0.135 美元；没有重复量，缓存命中也不同，只当参考。
- 记录：`work/blender-runs/claude-item11-20261223-123659`（任务号）、`-124240` 和 `-124505`（任务；`-124240` 那次的两条红是还没改的旧断言）。

### 第 55–58 项：两个仓库合成一个（2026-12-18 移到仓库根目录的规划）

原文（来由、对照表、第 55–58 项的做法和验收）连同它们的“已答复”（2026-12-17 晚、2026-12-18）和待答问题 AI–AL，2026-12-18 原样移到仓库根目录的 [`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)：根目录一份管合并和跨两边的项，两边各留自己的（待答问题 AL）。整体顺序照旧 55 → 56 → 52 → 57 → 41 → 58 → 53；2026-12-18 改成 59 → 60 → 52 → 61 → 62 → 63 → 56 → 57 → 41 → 64 → 58 → 53（待答问题 AM，同日确认，见“第 59–64 项”）；同日再改成根目录第 66–74 项的顺序（根目录 AQ，见文首状态的第二段）。

## 下一轮的候选（还不是规划项，下一轮开工时由用户选）

2026-12-18 整理，同日用户选题后再整理；当晚逆向调研后再整理一次：上次列的 f、m、n、o、p、q、r 用户全选了（第 59–64 项和根目录规划的第 65 项草稿），原文在 `plan-history.md` 和本文件的 git 历史。版本在本机查，行数用 `git ls-files` 数非空行。逆向调研新增的候选见下面的逆7、逆8（逆1 在 bridge 规划的候选里，两边共用；逆2–逆5 在 DAZ汉化 的规划里），原文在 `docs/调研-逆向-2026-12-18.md`。

- 不在本轮的：
  - 根目录第 55 项剩用户的一步：Claude Code、Codex 第一次在 `DazBlender` 里开时点信任（会话照旧从 `DAZ\` 开，可能一直用不着）。DAZ汉化 的 7 行旧路径 12-18 由本会话改好，记在根目录规划第 55 项末尾。
  - 暂停：第 16、38 项（等用户要求发布）。
- 新候选：
  - s. 下一版 MCP 规范（定在 2027-03-30）出来后对照一次：Events 扩展转没转正、协议版本、Claude 桌面版是否把本机服务器的 `instructions` 传给模型（据报不传，#113458）。规范出来前不用做。
  - 逆7. Blender 后台截图原型（`docs/调研-逆向-2026-12-18.md` 第 3.5 节、候选逆7）：在隔离的无头脚本里验证 5.2 的 `gpu.init()` 加 `gpu.types.GPUOffScreen.draw_view3d` 能否用保存屏幕里的 `SpaceView3D/Region` 在 `-b` 下画出完整视口；交互分支改用 5.2 的 `Window.screenshot()` 直接写 `imbuf`，免掉临时 PNG（它在后台模式抛错）。独立子进程出图并与现有前台截图对照，成功才替现有路径，失败记结论并保留现状。
  - 逆8. mcp 无头加载与属性工具体检（报告第 3.6 节、候选逆8）：量 `--disable-depsgraph-on-file-load`（5.2，官方标临时选项）对代表 blend 的加载时间；通用属性工具只把 Custom Properties 当用户属性（5.0 起 `bpy.props` 与它分家），`keys()` 是视图要先 `list()`；若工具会编辑几何节点修改器，5.2 起改读 `modifier.properties.inputs/outputs`。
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

## `plan.md` 剩下的部分（2026-12-23 挪来，根目录第 67 项）

三份规划合成根目录的一份时，`plan.md` 里没有原样搬过去的部分都在这里，一字未改（只把标题降了一级）：当时的状态行、方案、做完各项的一览表、第 54、64 项改写之前的原文。“目标”和第 16、38、43、44、53 项原样在根目录的规划里。

> 状态（2026-12-23 整理）：做完的是第 1–15、17–34、36、37、39–42、45–52、59–63 项（第 41 项的第三批变成根目录 68.1）；第 35 项量过后不做。还没做的：第 64 项（MCP Events）和第 54 项（Code Mode 实测，由用户定时间）。第 43、44、53 项并进根目录第 69、72、74 项，原文留着当那三项的输入。第 16、38 项暂停，等用户要求发布。
>
> 顺序和全部候选看仓库根目录的规划 [`docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md) 开头的两张表。根目录第 67 项把本规划没做完的项挪过去，在那之前本规划照旧管本项目的项。
>
> 第 1–14 项的完整进展、实测记录、负向对照和当时的状态说明，原样移到了 [`plan-history.md`](plan-history.md)（第 15 项，2026-12-07）；第 15–26 项 2026-12-10 移过去；第 27、30 项、第 16 项作废的旧步骤和之前的状态行 2026-12-11 移过去；第 28、29、31、32 项和 12-10 以前的“已答复” 2026-12-16 移过去；第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复” 2026-12-17 移过去；第 35、36、40、42、45、46 项，第 37 项第一至十二批的进展，第 35–46 项各批的引言，12-16 的“已答复”和 12-17 上午整理的“下一轮的候选” 2026-12-17 晚移过去。第 37 项的进展、第 47–51 项、第 37 项和第 47–54 项的引言、12-17 的两节“已答复”、12-17 晚的“下一轮的候选”和之前的状态行 2026-12-18 移过去。第 41、52、59–63 项、12-18 的“已答复”和候选 2026-12-23 移过去。要查某项当时怎么做、为什么这样做，读那里对应的一节。

规划的内容来自用户在对话里的话和选择、DazBlenderBridge 规划里的相关决定，以及 `docs/调研-2026-12.md` 的调研（先读 `docs/调研-要点.md`）。没有用户原话支撑的选择写成文末的待答问题。

### 方案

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

### 规划项（按顺序）

#### 第 1–14 项（已完成）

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

#### 第 15–26 项（已完成，第 16 项推送日的步骤除外）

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

#### 第 27、30 项（已完成）

来由、做法、进展和实测记录 2026-12-11 原样移到了 [`plan-history.md`](plan-history.md) 的“第 16、27、30 项”一节。第 27–30 项 2026-12-10 起草、同日确认（“已答复（2026-12-10）”，在历史里）。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 27 | 用 Ferry `a2dcc68`（格式 0.12）全面联测：5a–5d、12、19、24、25 在 Blender 5.2.5、5.3.1 上全过（`6dec938`）。5b、5d 的检查改成先用姿势资源的 `shown` 覆盖预设值（Ferry `70fa29e` 起预设写骨骼自己的值）。插件 `ACE111A4` 经同意装进真实 DAZ。 | — | `daz-runs/item5a-20261210-223331.json`、`blender-runs/item5a-20261210-223550`、`daz-runs/item5b-20261210-224159.json` |
| 30 | 服务器和安装程序改写成 Rust 的 `dbmcp.exe`：30.1 服务器（`d5e5d5a`），30.2 安装程序和照 `tomllib` 手写的 TOML 解析（`9ce4977`），30.3 发布包直接调 exe、删掉 Python 版（`add0a98`），30.4 工具定义以 `protocol/tools-<app>.json` 为源（`c48faf7`）。两段固定会话和 Python 版逐字节相同（`tests/golden/session-<app>.txt`）。 | S1 | `accept_item6.py` 50 项、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器、`tools/codex_lease_check.py`（见历史） |

#### 第 28、29、31、32 项（2026-12-11 完成）

原文（做法、进展、实测记录）2026-12-16 原样移到了 [`plan-history.md`](plan-history.md) 的“第 28、29、31、32 项”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 28 | 安装程序登记 Claude 桌面版（`claude-desktop`：按三处位置找在用的配置，只替换 `daz`、`blender`，写前留 `.bak`，开着时提示完全退出再打开）；在真实配置上量过，桌面版运行时不会盖掉安装程序的改动；真实环境装了 `17c0416` 的发布包，在桌面版的聊天里调通两边的 `get_app_info`（`17c0416`）。 | — | `install-runs/item6-20261211-042413.json`、`desktop-measure/log.json` |
| 29 | 简便化 a–d：a 重启和版本提醒（`c108b20`）；b 自检读代码完整性日志的 3077 事件，报插件被拦（`575b32a`，只用样例测过）；c `run_blender_python` 载入了文件时在结果里说明（`edeb293`）；d 中止 DAZ 的 Iray 渲染：`<id>.stop` 标记、`wait_for_job` 的 `cancel`、转任务前的 `notifications/cancelled`（`7241b2c`）。Blender 的渲染没法从外部中止，写进规格。 | S21、B5、M17、S12、S17、D10、B11、M14 | `blender-runs/item29-20261211-054538`、`daz-runs/20261211-095000-Item29d` |
| 31 | `export_to_daz` 加 `smoothing`、`face_groups`、`content_type`（Ferry 0.4.0 的衣服选项，按 `plan_clothing` 的签名探测）；`load_from_blender` 的衣服行带读回的平滑和内容类型（`17d8ada`）。 | B14、D12 | `blender-runs/item5b-20261211-101406`、`daz-runs/item5b-20261211-101501.json` |
| 32 | Codex 升到 0.177.1，租约检查通过；`work/` 6.4 → 1.55 GB：两个作废分支打成 bundle 后删掉工作树和分支，删掉没被引用的运行目录和旧的 Ferry 快照（`87e1dd4`）。 | — | `codex-lease-20261211-092327`、`cleanup-20261211.txt` |

#### 第 33、34、39 项（2026-12-16 完成）

原文（做法、进展、实测记录、和做法的出入）2026-12-17 原样移到了 [`plan-history.md`](plan-history.md) 的“第 33、34、39 项”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 33 | 跟进 Ferry 的身材滑块（它的 21.1、21.2c）：`export_to_blender` 的 `sliders` 认身材组（`/Actor/...`，`"all"` 不含，Ferry 没有 `shapeGroups` 时报要 0.4.0）；`load_from_blender` 加 `shape` 开关和 `shapes` 行；Blender 端写包后调 `shape_sent`。验收改成只拨滑块时姿势更新被拒、应用身材后接受（用户确认）（`9a36ff3`）。 | D11、D12、B14 | `daz-runs/item33-20261216-215135.json`、`item33-20261216-215254.json` |
| 34 | 相机回 DAZ（Ferry 19.3）：`export_to_daz` 加 `cameras`（只有相机时经 `plan_cameras`）；`load_from_blender` 加 `cameras`、`set_camera`，载入前记下不在撤销里的视口相机和渲染设置，失败时恢复、成功时在 `scene.before` 给出原值；DAZ 端按 Ferry ≥ 0.4.0 判断，不是按功能探测（交付时报告）（`cd7af55`）。 | B14、D12 | `daz-runs/item34-20261216-223037.json`、`item34-20261216-223158.json` |
| 39 | Blender 5.2.6（Ferry 的会话换的）、Codex 0.178.0、Claude Code 2.1.351；描述现状的 5.2.5 改成 5.2.6；经同意删掉 `Blender 5.2.3-old`（`54d36bb`）。 | — | `blender-runs/item4b-20261216-212340`、`item9a-20261216-212524`、`item13-20261216-212650`、`codex-lease-20261216-212832` |

#### 第 35、36、40、42、45、46 项（2026-12-17 完成，第 35 项量过不做）

原文（做法、进展、实测记录、和规划的出入）2026-12-17 晚原样移到了 [`plan-history.md`](plan-history.md) 的“第 35、36、40、42、45、46 项，第 37 项第一至十二批……”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 35 | batch 先量：Claude Code 2.1.351（Opus 5.5）四个多步任务共 15 轮、18 次改场景，模型已把彼此独立的改动放在同一轮并行发出，batch 只能省 1 轮；用户选“停下，记量过不做”。Codex、Cursor、dsh 和更小的模型没量（`a208ffb`）。 | — | `work/measure-35/` |
| 36 | 构建和驱动脚本改成 `cargo xtask`（八个子命令，只用三个 crate，zip、SHA-256 等改自 Ferry，进程树用 Job Object），仓库根改成虚拟工作区，`tools/` 的八个脚本删掉（`8e1b3a6`）。 | — | `daz-runs/item2-20261217-080501.json`、`codex-lease-20261217-080131`、`tool-choice/20261217-080205-after-item36-rust.json` |
| 40 | 工具结果改用紧凑 JSON，删掉照 Python 写法的 `pyjson.rs`（Rust 少 292 行），报错改用 JSON 引号；实测记录里的结果短 6.6%，样本的输入 token 约少 6.0%；金样有意重录（`c2e446a`）。 | S13 | 一次性脚本的对照（见历史） |
| 42 | Blender 扩展的信箱改成 PyO3 的 `mailbox.pyd`：工作区加 `mailbox`（`dbmcp-mailbox`）、`pyd` 两个 crate，删掉 `mailbox.py`、`records.py`、`fakeapp.py` 和它们的测试；载不进时分三种说明，扩展更新后不重启时报要重启（`9350143`、`e7dda2b`）。 | — | `blender-runs/item3-20261217-090151`、`item4b-20261217-090304` |
| 45 | 收拾：接口清单发给 Ferry（它已收到，记进它的第 25.2、28、29 项）；`work/` 346 处移进回收站，2,084 → 119 MB；AGENTS.md 21,873 → 21,096 字节（`19ba16e`、`38f96ea`）。 | — | `work/cleanup-20261217.txt` |
| 46 | Blender 渲染可中止：Cycles 且 `max_seconds` 大于 50 秒时在子 Blender 里渲染，`.stop` 标记、`wait_for_job` 的 `cancel`、`notifications/cancelled` 经 SIGINT 停下，宽限 45 秒（第 63 项 12-18 改成 55 秒）、留半成品；每张多花 1.9–4.1 秒（`2497bb8`；测试计时后来改成从假子进程的阶段算，`b1ddd1a`、`bd50406`）。 | B11、M17、S12、S17 | `blender-runs/item46-20261217-063440`、`item46-20261217-111246` |

#### 第 37、47–51 项（2026-12-17 完成）

原文（做法、进展、对照表、实测记录、和规划的出入）2026-12-18 原样移到了 [`plan-history.md`](plan-history.md) 的“第 37、47–51 项……”一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 37 | 对着 exe 的黑盒测试和实测驱动改成 Rust：单元级五批（`20e6fc7`–`7f92cf1`，`rust/tests/*.rs`），实测驱动十六批（`cargo xtask accept <side> <item>`，`0cc5fcb`–`2865755`）；每批和 Python 版的记录逐条比过、有负向对照，并删掉对应的 Python。`tests/` 里剩宿主语言的部分（`test_daz_tools.py` 由第 52 项在 12-18 改成 `rust/tests/daz_tools.rs`）。 | — | 各批的记录见历史 |
| 47 | Codex 0.179.0、Claude Code 2.1.352；租约检查 6 项、两边的 `claude-code-check` 通过。 | — | `codex-lease-20261217-154936` |
| 48 | 文件头检查扩到 `.rs`，改编的写法也认 “Adapted from Ferry's”、跨行和小写；补了 3 个文件的注释（`33193c5`）。 | — | 单元测试和负向对照 |
| 49 | Blender 实测收尾：别的会话的 Blender 来去只记 note，检查改成“本次启动的（含渲染子进程）都已退出”（`faba842`）。 | — | `blender-runs/item4b-20261217-155732` |
| 50 | 子进程渲染时的心跳：加 `DBMCP_PRESENCE_LOG` 诊断（`5e1515e`），20 次渲染没复现 13.1 秒，Blender 写的间隔都在 5.2 秒内；第 11 项的检查改按 presence 自己的 `updated` 判断（用户批准的验收口径偏离，`3bd0718`）。当初的原因没查清。 | B2 | `blender-runs/item11-20261217-163500` 等五次 |
| 51 | Blender 工具 `apply_motion`：用 Ferry 的 `motion` 把 BVH、FBX 套到 Ferry 导入的人物上，一步撤销，可只 `preview`；Blender 预算 25,250、21,530（`e0af107`）。FBX、Rigify 控制骨架上的转移没实测。 | B22 | `blender-runs/item51-20261217-171707`、`daz-runs/item51-20261217-171931.json` |

#### 第 41、52、59–63 项（2026-12-18 完成）

原文（做法、进展、实测记录、和做法的出入）2026-12-23 原样移到了 [`plan-history.md`](plan-history.md) 的最后一节。

| 项 | 做了什么 | 规则 | 验收记录 |
|---|---|---|---|
| 41 | Rust 代码精简，前两批：`truthy` 6 份合成一份，`lean`、日期换算、安装程序和服务器里的重复各合成一处，`call_app` 拆开；净删 112 行，补了 5 条测试（`1ec36de`、`7d223ef`）。第三批（实测驱动的共用骨架）变成根目录 68.1。 | M14 | 单元测试和负向对照 |
| 52 | `test_daz_tools.py` 改成 `rust/tests/daz_tools.rs`：40 个测试、622 条断言一一对应，9 处负向对照两版变红的测试相同（`2543ae2`）。 | — | 对照表见历史 |
| 59 | AGENTS.md 去重、去旧，22,915 → 22,478 字节（`09dab48`）。 | — | — |
| 60 | `work/` 清理，5,268 → 313 MB，381 处移进回收站（`45e562e`）。 | — | `work/cleanup-20261218.txt` |
| 61 | `mailbox.pyd` 只留扩展用的导出，小了 13.5%；测试改成照规格直接写请求、读回执（`c072b1d`）。 | M2、M4、M6、M8、M11 | `blender-runs/item3-20261218-034550` |
| 62 | 不在 `instructions` 里加回答语言的要求（用户答 AO），理由见历史。 | — | — |
| 63 | 子进程渲染的像素和本进程相同，加了检查；会话里没保存的 Cycles 设备设置传给子进程；停止宽限 45 → 55 秒（`ef03e81`）。 | B11 | `blender-runs/item46-20261218-042941` |
| 64 | 长调用按 MCP 的 Tasks 扩展回任务，Claude Code 自己等、自己接着说；不支持的客户端不变。用户那一次还没试。 | S22 | `blender-runs/claude-item11-20261223-124505` |

#### 第 43、44、53、54 项（已确认，还没做）

- 来由：第 41、43、44 项 2026-12-16 起草并确认，2026-12-17 补进调研得出的做法；第 52–54 项和第 41 项的扩大 2026-12-17 晚起草、同晚确认（各批引言的原文在 `plan-history.md`）。第 43、44 项 2026-12-17 晚分别并进根目录规划的第 57、58 项，下面留着它们的做法和调研，开工时照那两项做。
- 每项单独一次改动；替换类的在同一次改动里删掉旧实现、它的测试和用法（全局约定“编程语言”）。
- 工具定义预算（待答问题 X：每项按实测提高，交付时报告加了多少）：第 51 项后是 `tools/list` DAZ ≤ 20,550、Blender ≤ 25,250 字符，模型读到的 ≤ 17,100、≤ 21,530（`rust/tests/tool_definitions.rs`）。

#### 第 52–54 项（2026-12-17 晚起草，同晚确认）

来由和当时的顺序（第 47–51 项 12-17 做完）原样移到了 `plan-history.md`。第 52 项原定接在根目录规划的第 56 项之后，2026-12-18 提到第 56 项之前（不碰 Cargo 文件，待答问题 AM，同日确认）；第 53 项在第 58 项之后（待答问题 AH）；第 54 项由用户定时间。

#### 54. 实测 Code Mode 能不能绕过预览（候选 e）

- 2026-12-18（根目录 AQ）：照旧由用户定时间；根目录建议放在等 Ferry 32、35.0、29.4 的那段时间里。

- 现状：删除、覆盖、`set_modifiers` 的应用先回预览和一次性令牌，模型再带令牌调用一次才执行（S16）。调研（第二十六节）：Code Mode 里每个内层调用照常按工具名过 `deny`/`ask` 规则和 PreToolUse 钩子，会询问的模式下每个内层调用都问；auto 模式下分类器审整段代码、看不到运行时算出的值，所以一段代码可以先取预览、再带令牌确认，中间没人看预览。设置文件里的 `ask`/`deny` 规则只认 MCP 工具名、不认参数（带括号的 `mcp__` 规则被跳过），分不出预览和确认。文档里有两条可能的出路，都没写在 Code Mode 里是否生效：工具定义带 `_meta["anthropic/requiresUserInteraction"]: true` 时 Claude Code 每次调用都弹确认（auto、bypass 也弹，`-p` 里直接拒绝）；Claude Code 在终端和桌面版的 Code 页支持 MCP elicitation（表单和 URL 两种，`-p` 里服务器的请求被取消），服务器可以直接问用户，不经模型。
- 做法：
  1. 备材料：临时配置（工作目录外的临时文件）只连本服务器和假 DAZ（`cargo xtask fakeapp`），提示词让模型删一个节点；用户在自己的终端里用 `CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1 claude --mcp-config <临时文件>` 分别在默认模式和 auto 模式下跑，对话记录存下。
  2. 同一份材料再各跑一次两种对照（只在临时的测试服务器上，不改正式的工具定义）：要令牌的工具带 `requiresUserInteraction`；确认改由服务器发 elicitation 表单问用户。看哪种在 Code Mode 里真的拦得住。
  3. 看预览和确认是不是在同一段代码里、用户有没有看到预览，结论写进本项；能绕过的话，按第 2 步的结果另起草修法给用户定（只有 Claude Code 认的写法，别的客户端照旧用令牌）。
- 验收：两种模式、三种写法的记录和结论；正式代码不改。
- 2026-12-18 加（调研第二十七节）：上面“现状”写的两条出路，第一条本项目早就用了：要令牌的工具都带 `_meta["anthropic/requiresUserInteraction"]: true`，只有 `set_modifiers` 没带（它只有 apply 要令牌；12-18 核对 `protocol/tools-*.json`）。Code Mode 的文档（12-18）写 auto、bypass 模式下这类调用照样弹确认，2.1.329 的更新日志也说脚本会等 MCP 表单和总要询问的确认。所以实测要看的变成：确认框给用户看的是参数还是预览的内容；`set_modifiers` 的 apply 在 auto 模式下会不会不问就执行；Claude Code 2.1.352 起设置里的 `ask` 规则能按一个参数写（如 `mcp__blender__set_modifiers(confirm:*)`），实测它是否只在带令牌的那次询问。第 2 步的 `requiresUserInteraction` 对照因此不用另做，改成实测这条按参数的 `ask` 规则；elicitation 那种照旧。

#### 64. MCP Events：长任务做完时推事件（候选 f）

- 2026-12-18（根目录 AQ）：排在根目录 68.1（原第 41 项第三批）之后，在等 Ferry 32、35.0、29.4 的那段时间里做。

- 调研（第二十七节）：SEP-3415 11-19 定稿，扩展本身是 Beta，只用于 2026-07-28 协议。服务器在 `server/discover` 的 `capabilities.extensions["io.modelcontextprotocol/events"]` 里声明，`events/list` 列出事件和投递方式；stdio 上 push 是客户端发一个一直开着的 `events/stream` 请求，服务器发 `notifications/events/active`、`.../event` 和必须的 `.../heartbeat`；poll 是 `events/poll`。客户端不会向没声明的服务器发 `events/*`，和 `wait_for_job` 并存不影响别的客户端。支持的只有 Claude Code 测试版（2.1.345 起，要 claude.ai 的 Pro/Max/Ultra 登录、本机交互终端、不开 Code Mode；订阅总要用户同意；连续约 20 轮没有用户消息后暂停投递）；Codex、Cursor 不支持。
- 做法：一种事件 `job_finished`（任务 id、工具、结果是成功、失败还是取消；不带结果本身，模型照旧用 `wait_for_job` 取），只在 2026-07-28 协议下声明；支持 push 和 poll；`events/stream` 不占住处理别的请求；规格加 S 系列规则。
- 验收：Rust 黑盒测试（声明、`events/list`、订阅后任务做完收到事件、心跳、取消订阅、旧协议下不声明、没订阅时行为不变）和负向对照；用户在自己的终端里用 Claude Code 测试版实测一次（要满足它的登录条件），看任务做完后不用轮询就接着做。
- 代价：服务器多一套长开的请求和通知；只有 Claude Code 测试版用得上，扩展还是 Beta，下一版规范（2027-03-30）可能再改。
- 待答问题 AP：推荐照做，排在第 41 项之后。另一种：暂缓到有第二个客户端支持。

### 下一轮的候选

2026-12-23 并到仓库根目录规划的“候选”一节，剩下的非 Rust 代码也列在那里。

### 待答问题

- B. GitHub 仓库公开还是私有、建在哪个账号下：2026-12-10 用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形，当晚没发）；2026-12-16 发布暂停，等用户要求发布时再问。

其余都已答复，原文在 `plan-history.md` 和根目录的 `history.md`。
