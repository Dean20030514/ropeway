# mcp 第 29 项：按调研结果简便化

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：简便化 a–d：a 重启和版本提醒（`c108b20`）；b 自检读代码完整性日志的 3077 事件，报插件被拦（`575b32a`，只用样例测过）；c `run_blender_python` 载入了文件时在结果里说明（`edeb293`）；d 中止 DAZ 的 Iray 渲染：`<id>.stop` 标记、`wait_for_job` 的 `cancel`、转任务前的 `notifications/cancelled`（`7241b2c`）。Blender 的渲染没法从外部中止，写进规格。
- 规则（当时的 `protocol/SPEC.md`）：S21、B5、M17、S12、S17、D10、B11、M14
- 验收记录：`blender-runs/item29-20261211-054538`、`daz-runs/20261211-095000-Item29d`

## 29. 按调研结果简便化（用户选了 a–d 四条都做，写在 Rust 的服务器和安装程序里；2026-12-11 完成）

- 候选（来源见调研第二十二节）：
  - a. 重启和版本提醒：服务器记下每个对话上次用的 DAZ、Blender 进程；两次调用之间它重启过（进程号或启动时间变了）时，回复里说明，并提醒没保存的改动可能已丢。两端插件版本和服务器不同时，每个进程提醒一次（现在只有自检报）。
  - b. 自检报出插件被拦：读 Windows 代码完整性日志里点名 `dsp_DazBlenderMCP.dll` 的 3077 事件，报 ✗ 和修法（关智能应用控制，或等签名版）。本机没开这个功能，造不出真事件，只能用样例测；写明没实测。（2026-12-11 用户确认改：原文还要读 3089，但 3089 只记签名信息、不写文件名，插件本来就没签名，读它给不出新信息。）
  - c. 原始 Python 重置文件后的保护：先实测 `read_homefile`、`read_factory_settings`、打开别的文件对监听和上下文的影响（同类项目 #437、#463、Lab #33 出过事），再定是事先拒绝、事后在结果里说明，还是让监听自己恢复。
  - d. 中止正在跑的渲染：先查 DAZ（`DzRenderMgr`）和 Blender 能不能从外部安全地中止渲染，可行再加 `wait_for_job` 的取消；不可行就在规格里写明。（2026-12-11 用户确认扩大：客户端在调用转成任务之前取消（如按 Esc）也中止 DAZ 的渲染，否则 DAZ 会一直渲染到 `max_seconds`、期间一直忙。）
  - 没选的（起草时就不建议）：每个工具加 `instance` 参数（49 个工具的参数说明各长约 100 字符，Codex 的共用进程已有租约）；Skills 扩展（只有 Claude Code 支持，在 `initialize` 开始的连接上能不能用没核实）；Blender 改共用数据的提醒（`set_properties`、`set_keyframes` 已经报 `shared`）。
- 验收：选中的每条有单元测试和负向对照；规格（S、B、D 规则）和更新日志同步；工具说明的总长仍在预算内；涉及 DAZ 或 Blender 行为的（a、c、d）各有一次隔离实测。
- 进度（2026-12-11）：
  - a 代码完成（`c108b20`）：规格 S21。服务器按租约记下上次用的实例（进程号和启动时间）；上次那个已不在监听、换了一个在答，或同一进程重新开始监听时，在结果最后加一段文字提醒；插件版本和服务器不同时每个实例提醒一次。S18 的对端和服务器自己的工具不加。测试 `test_restart_and_version_notes`，负向对照 3 处（不提醒、换实例也算重启、版本每次都提醒）都变红。parity 的金样只把服务器版本号换成 `<version>`（8 行），重录过。隔离实测和 c 一起在 Blender 里做，还没做。
  - b 完成：自检读代码完整性日志最新的 200 条 3077 事件，文件名（`\Device\HarddiskVolumeN\…`）的盘符以后和装着的插件相同、时间不早于插件放进去（修改和创建时间取晚的）的，报 ✗；策略名以 `VerifiedAndReputable` 开头的是智能应用控制，它现在关着就不报；修法分智能应用控制、别的策略、没写策略名三种。测试用 `--test-ci-events`（只在 `--home` 下能用）喂样例事件：`TestStatus` 的问题表 3 条和 `test_a_blocked_plugin_is_told_only_while_it_applies`；
    Rust 单元测试解析事件 XML、UTC 时间和日期换算，并读本机 System 日志的 6013 验证读日志这段能走通。负向对照 4 处（不查、不看时间、不比文件名、不管智能应用控制已关）都变红。本机没开智能应用控制，没有真事件，没实测。规格不管安装器，同步的是更新日志和《安装与使用》。
  - b 和规划原文的出入：原文写读 3077、3089 两种事件，实际只读 3077（3089 只记签名信息，不写文件名，要靠 `Correlation ActivityID` 和 3077 对上）。用户 12-11 确认按实际改原文。
  - c 实测（`work\measure-29c\`，Blender 5.2.5、5.3.1，各三个隔离实例，带窗口）：`run_blender_python` 执行 `read_homefile()` 或 `open_mainfile()` 约 0.2 s 返回 `done`；持久的计时器让监听照常，原始 Python 开关也还开着，但场景整个换掉，没保存的改动不提示就丢了，也撤销不了，结果里什么都没说。
    `read_factory_settings()` 同样换掉场景，还把偏好设置重置为出厂值，DazBlenderMCP 扩展随之被关掉、停止监听（回复照样写回，`printed` 里只有 “stopped listening”），之后的调用报“没有找到正在监听的 Blender”。用户 12-11 选“事后说明”：执行期间留意 Blender 载入文件，结果里写明现在开的是哪个文件、之前没保存的改动是否丢了、不能撤销；扩展被关掉时说明偏好被重置、要在 Blender 里重新启用。不拦代码，也不自动恢复监听。
  - c 完成：`run_blender_python` 执行期间挂一个持久的 `load_pre` 处理器，记下每次载入前文件有没有没保存的改动；载入过文件时结果加 `notes`（失败时附在错误信息后），说法在 `pyrun.load_notes`。规格 B5、更新日志同步；工具说明没改。测试 `test_pyrun` 一条、`test_blender_ext.RawPythonTest` 两条，负向对照 4 处（不挂处理器、处理器不摘、失败时不说明、不管监听是否停了）都变红。隔离实测 `tests/blender/accept_item29.py`（登记在 acceptance.md）：5.2.5、5.3.1 共 37 项全过，记录 `work\blender-runs\item29-20261211-054538\`。
  - a 的隔离实测在 c 的测量里一起做了，`accept_item29.py` 里也逐项断言了，两版 Blender 都对：换了进程的 Blender 第一次调用带“已不在监听”的提醒；同一进程重新启用扩展后第一次调用带“重新开始了监听”的提醒，第二次不再重复。
  - d 调查：Blender 的渲染在主线程阻塞运行，没有能从 Python 中止它的接口（Blender 开发者 2013 年在 bf-python 邮件列表上说过没有办法，之后也没加），只能写进规格。DAZ 可以：`DzRenderer::killRender()` 和渲染窗口的“取消”走同一条路，`doRender()` 随后返回 false，工具本来就会收尾；工具脚本在 `doRender()` 期间的嵌套事件循环里能用 `DzTimer` 查停止标记，不必改插件的 C++。用户 12-11 选照方案做：信箱加 `<id>.stop` 标记，DAZ 的 `wait_for_job` 加 `cancel`，客户端在转成任务之前取消也放标记。
  - d 的做法（2026-12-11 调研后补，调研第二十三节）：工具脚本在 `doRender()` 的嵌套事件循环里用 `DzTimer` 查标记，先 `isRendering()` 再 `killRender()`（只管 Iray，Filament/OpenGL 不在内，规格写明）；Iray 停下要几秒，真正结束前 `wait_for_job` 报“正在停止”；最终状态按标记定，不靠 `doRender()` 的返回值；取消后输出文件有没有、是什么样，实测后在结果里如实说；任务开始和结束时都删 `.stop`；重复取消无害，没有在渲染时明说。
    客户端在转任务前发 `notifications/cancelled` 时放标记、不回复（Claude Code 收到迟到的回复会断开 stdio，#51073），已经做完的结果丢掉；请求 id 按原样比（可能是 0 或字符串），不认识的不报错。Claude Code 转后台再停止不一定发取消（#104714），所以 `cancel` 照做。
  - d 探测（2026-12-11，`tests/daz/probe_render_stop.dsa`，隔离实例 McStop，记录 `work\daz-runs\20261211-093323-Stop\`）：`DzTimer` 在 `doRender()` 期间每 0.25 s 照常触发；空场景 Iray（关掉收敛、时限 60 s）渲染 5 s 时 `killRender()`，0.17 s 后停下，Iray 还在准备时（第一次触发，0.24 s）调用也在 0.9 s 内停下；两次 `doRender()` 都返回 false，输出文件都在（320×240，能读）；没在渲染时调用 `killRender()` 不报错、没影响。
  - d 完成（代码）：规格 M17（新）、S12、S17、D10、B11、M14 和信箱的目录说明同步。信箱加 `<id>.stop`：服务器只在请求还在时放，拿到回执后删；DAZ 的 `render_image` 在渲染前看到标记就不渲染（`stopped` true、`file` null），渲染时由 `DzTimer` 每 0.25 s 查一次、`isRendering()` 时 `killRender()` 一次，结果按是否真的叫停定（不看 `doRender()` 的返回值），`stopped` true 加 Iray 写出的文件和预览；结束时删标记。
    服务器：工具定义的 `_stop` 标出能中止的工具（只有 DAZ 的 `render_image`）；`notifications/cancelled` 时请求已被认领就放标记，照旧不回复；DAZ 的 `wait_for_job` 加 `cancel`（Blender 的没有），能中止的任务放标记后照常等，停下前回 `status` `stopping`；已经完成的任务照给结果并说明没有中止；不能中止的报错、任务留着。插件的 C++ 没改：标记路径由脚本按 `resultsDir`（`<信箱>/results/<id>`）和 `pid` 算出。
    和调研第二十三节的出入：没有在任务开始时删 `.stop`（标记按请求 id 分开，不会停掉下一次渲染；开始时删反而会丢掉认领后马上来的取消），改成开始前看到标记就不渲染。
  - 测试：Rust 单元测试 2 条（`stop_markers`、`a_cancelled_wait_says_whether_it_was_claimed`，共 62 条）；`test_server` 2 条（`test_cancelling_a_job`、`test_cancelling_a_call_stops_it`，假渲染工具 `draw`），负向对照 6 处（取消不放标记、不能中止的不拒绝、没有 `stopping`、太晚不说明、回执后不删标记、`wait_for_job` 不放标记）都变红；
    `test_daz_tools.test_render_image_stops`（桩加 `DzTimer`、`connect`、`killRender`、`DzFile.remove`），负向对照 5 处（渲染前不查、计时器不启动、按 `doRender()` 定结果、不删标记、不叫停）都变红。工具定义：DAZ 的 `wait_for_job` 加 `cancel`，`readOnlyHint` 改 false（它能中止渲染；Codex 只在 `destructiveHint`/`openWorldHint` 时问，不多问）；`tools/list` DAZ 19,949 → 20,096 字符（模型读到的 16,499 → 16,645），预算按待答问题 X 的答复提到 20,100 和 16,650。
  - d 隔离实测（2026-12-11，`tests/daz/check_item29d.py`，实例 McItem29d，装着的插件 `ACE111A4` 加 `-RepoScripts`，记录 `work\daz-runs\20261211-095000-Item29d\`）14 项全过：载入 Genesis 9 后 1280×720、`max_seconds` 600 的 Iray 渲染 50 s 转成任务，`wait_for_job` 加 `cancel` 后 0.7 s 拿到 `stopped` true 的结果（文件是渲染了 50.6 s 的画面，带预览）；
    另一次渲染 5 s 时发 `notifications/cancelled`，0.8 s 后 DAZ 空闲，调用没有回复，文件已写出；两次都没留下 `.stop`；之后服务器和 DAZ 照常应答。命令登记在 `acceptance.md`。
