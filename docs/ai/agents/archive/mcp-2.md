# mcp 第 2 项：AI to DAZ 最小可用版

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：DAZ 插件 `dsp_DazBlenderMCP.dll`（信箱核心拷自 Bridge 的 `DbbMailbox`），工具脚本编进 DLL；`DBMCP_MAILBOX`、`DBMCP_LISTEN=0`。
- 规则（当时的 `protocol/SPEC.md`）：D1–D6
- 验收记录：`daz-runs/item2-20261205-122147.json`

## 2. AI to DAZ 最小可用版

- DAZ 端插件 `dsp_DazBlenderMCP.dll`：监听信箱、写 presence、在主线程运行工具的 DAZ Script、回执；工具：场景摘要、节点详情、视口截图、执行 DAZ Script（默认关）。插件装进 DAZ 的 plugins 文件夹（用户真实的 DAZ 也会载入它）前先在对话里征得同意。
- 插件认两个环境变量：`DBMCP_MAILBOX`（信箱位置，同 SPEC.md M1）和 `DBMCP_LISTEN=0`（载入但完全不监听：不写 presence、不认领）。DAZ汉化 和 DazBlenderBridge 的测试实例也会载入本插件，靠这两个变量避开（2026-12-05 加入，用户批准；原因：兄弟仓库的协调请求，见 AGENTS.md “Sibling repositories”）。DAZ 端界面在代码里用英文，由 DAZ汉化 在绘制时翻译；工具按 `getName()` 和枚举序号找节点和属性，不按标签。
- 验收（DS 6.26 独立实例）：经 MCP 调每个工具，结果与 DAZ 里直接读的一致；执行脚本关着时被拒绝；插件监听期间 DAZ 界面照常响应，Iray 渲染、模态对话框出现时监听不死锁、不丢请求（实测记录）；DAZ 没开时 MCP 调用在几秒内返回清楚的错误；设了 `DBMCP_LISTEN=0` 的实例不写 presence、不认领；DazScriptServer 的设置和令牌文件前后不变；实例文件夹和注册表键清理干净。
- 进展（2026-12-05）：已完成，验收全部通过。用户在对话里同意安装（“安装并实测”，之后选“本轮验收内都可重装”），DLL 装进了 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`；修复后共装过 5 版，最终验收用的是第 5 版（SHA-256 `26fccb30…`，DLL 内置的工具脚本）。
  - 实测验收：`python -I tests/daz/accept_item2.py` 五轮全部通过（记录 `work/daz-runs/item2-20261205-122147.json`）：tools（每个工具的结果与 DAZ 自己读到的一致，执行脚本关着时被拒）、raw（开关打开后的值、打印、报错行号、一步撤销；
    Iray 渲染 2.0 秒期间第二个调用 0.0 秒被以“正忙”拒绝，presence 最大间隔 2.03 秒，渲染后照常响应）、off（`DBMCP_LISTEN=0` 不写 presence、不认领）、modal（模态对话框期间报忙、不认领，关掉后恢复）、cursor（别的脚本转事件循环时调用正常返回、不死锁；它设了忙碌光标时报忙、不认领）。每轮后 DAZ 关闭时 presence 和空收件箱被删，MCP 调用几秒内返回“没有找到正在监听”；真实配置、DazScriptServer 的设置和令牌文件不变；实例文件夹和注册表键已删。“界面照常响应”没有单独测界面延迟，依据是间接的：插件空闲时每 100 ms 只查一次信箱，测试对话框的计时器按时关掉了对话框，场景脚本的事件循环照常运转。
  - 实测发现并修好的问题：①工具一结束客户端马上发下一个请求会被误判为忙（presence 还没改回空闲），改为插件先把 presence 写成实际状态再写回执（SPEC.md D2）；②DS 6.26 的 `Object.prototype` 上挂着 Qt 信号名的只读访问器（如 `selected`），对普通对象赋这些键会被静默忽略，摘要和详情里的“选中”因此一直丢失，工具脚本的结果对象改用无原型对象；③DAZ Script 6.25 起每个对象都有 `className()`，`run_daz_script` 曾把普通对象和数组误当成 DAZ 对象描述，已改。另外：脚本里的忙碌光标随脚本结束而清除，原来“工具里设光标”的测法不成立，改由场景脚本自己持有光标来测（cursor 轮）。
  - 下面是开工时的记录。
  - 插件 `daz/plugin/`：信箱核心 `DbmcpMailbox.*` 从 DazBlenderBridge 的 `DbbMailbox`（`029c519`）改写，文件头注明来源；`DbmcpPlugin.cpp` 在主线程用计时器每次认领一个请求，有弹窗、忙碌光标、进度条、渲染、载入或清空场景时不认领；presence 由单独的心跳线程写，工具长时间占住主线程（如渲染）时 presence 照常更新并标为忙，服务器不会误判 DAZ 已关。原始脚本开关是菜单 Connect > DazBlenderMCP > Allow AI Scripts (This Session)，默认关、只管本次会话，开关本身在 C++ 里把关。
  - 工具（DAZ Script，`daz/plugin/scripts/dbmcp_tools.dsa`，编进 DLL 的资源；`DBMCP_SCRIPTS` 可改用仓库里的副本调试）：`get_scene_summary`、`get_node_details`（节点可按 `#id`、完整路径、名字、标签指定，有歧义时列出候选）、`capture_viewport`（JPEG/PNG，全黑帧报错）、`run_daz_script`（每次一步撤销，出错时回行号和出错前的打印）；另有第 1 项的 `get_app_info`。规格 `protocol/SPEC.md` 新增 DAZ 端规则 D1–D5。
  - 本地检查：`python -I tools/build_daz_plugin.py` 编出插件并跑 C++ 单元测试（12 项通过，信箱样本经 Python 校验器检查）；DAZ Script 工具在 Node 下用替身对象测（`tests/daz_stub.js`、`tests/test_daz_tools.py`，没有 node 时跳过）。负向对照：对工具脚本做 6 处变异（去掉原始脚本开关、相机排到灯光前、按标签代替名字找节点、出错时不收撤销、不查全黑帧、按显示值算“已改动”），每处都有测试变红。
  - 实测工具：`tools\daz_run.ps1`（独立实例 `Mc<Name>`，从 DazBlenderBridge 的驱动改写）和 `tests/daz/accept_item2.py`（五轮：tools、raw、off、modal、cursor，对照上面的验收标准逐条记录）。
