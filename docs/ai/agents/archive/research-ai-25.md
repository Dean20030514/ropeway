# 调研第二部分第二十五节：补充调研（2026-12-17 第十七轮，第 45、46 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做第 35–44 项（照原顺序）和四个新候选（把接口清单发给 Ferry、清理 `work/`、AGENTS.md 精简、Blender 渲染可中止），要求先上 GitHub、X 等平台调研。五个只读代理：选题前一个（12-14 以来的总体变化），选题后四个（batch 和紧凑 JSON、Rust 脚本和测试、`.pyd`/静态库/双击入口、Blender 渲染中止）。只看第二十四节（12-16）以后的变化。X 用 `site:x.com`、`site:twitter.com` 搜了五次都没有结果。

**版本**：都没变。Blender `v5.2.6`、`v5.3.1` 打标签后两条发布分支都没有新提交，没有 5.2.7、5.3.2 的日期；#167406、#167012 的修复仍只在 main。DAZ 更新日志最新仍是私有频道的 33617。Rust 1.100.1、三个 crate、PyO3 0.30.1、Node 26.15.0、Python 3.15.3（12-08）、Codex 0.178.0（之后只有 alpha）、Claude Code 2.1.351 都是最新。

**规范和客户端**

- MCP 规范仓库 12-14 以后只合了文档；SEP-3646（stdio 上跑 HTTP/2）、SEP-3313（结构化的工具失败分类）、SEP-3635（文件上传下载）都没合。
- 以前没记的 Events 扩展（`io.modelcontextprotocol/events`，SEP-3415，11-28 合入，Beta）：Claude Code 2.1.349 起可订阅服务器事件（`CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS=1`，只限 Pro/Max/Ultra 的交互式终端，服务器要是 2026-07-28 修订版）。对本项目：长任务做完可以推事件、不用模型轮询 `wait_for_job`，但只有 Claude Code 的测试版支持；stdio 上怎么投递没核实。<https://github.com/modelcontextprotocol/ext-events>、<https://code.claude.com/docs/en/mcp>
- Claude Code：2.1.347 起 MCP tasks 能在 fork 和桌面版的子代理里用；2.1.349 修了编辑工具把写下的 `\uXXXX` 转义变成真字符（AGENTS.md 里 `.dsa` 那条警告说的现象；别的客户端和旧版仍可能有，警告留着）。
- Codex：#68549（12-16）本地 stdio 服务器断开后同一线程里一直报 `Transport closed`，不会自己重启；#68785（12-17，Windows 桌面版）子代理在 code-mode 里调本地 stdio MCP 卡 15–30 分钟。Cursor 12-07 以后没有 MCP 的改动。

**同类项目**

- BIKO-Dev3D/rust-blender-mcp-pro（12-14 新建，基于 EL4CTEO 的，作者自测、没核实）：初始工具定义 2,454 token（EL4CTEO 0.5.7 是 19,495），靠一个按关键词找工具、按字段取 schema 的 `pro_info`；结果改成摘要后一次测试少 12% token；建 100 个立方体，一段脚本 13 ms、batch 333 ms。
- blender-mcp-turbo v1.0.0（12-17）：工具列表 16.4 kB（Lab MCP 19.8、mcp-for-blender 31）；作者承认自己的回复比 mcp-for-blender 长。
- ahujasid/mcp-for-blender #478（12-16）：stdio 服务器一启动就去连 Blender，客户端只为列工具启动它也会连。本项目核过：`initialize`、`server/discover`、`tools/list` 不碰信箱（`rust/src/server.rs` 的 `initialize`、`discover`、`tools_list`）。
- EL4CTEO/rust-blender-mcp 12-17 被一位贡献者开了约 25 个 issue 和 PR，大多是结果报告不准：同样的调用再来一次仍报“有改动”（#72、#73）、明确传空的 `select.indices` 作用到整个网格（#69）、改复制体的关键帧悄悄改了原来的 action（#66）、帧范围被夹紧后仍报请求的范围（#61）。给第 35 项：没改动就报没改动，空列表不等于全部，报读回的实际值。
- DAZ 侧：daz-script-server PR #92 仍没合，新开 PR #91（自带安装器）；没有新的 DAZ MCP。

**Rust 脚本和测试（第 36、37 项）**

- Ferry 12-16 做完了同一件事（它的 25.1，`79b920e`，同样只用三个 crate），`DazBlenderBridge\xtask\src\` 里能搬的：`zip.rs`（284 行，固定时间 1980-01-01、UTF-8 文件名标志、读取端校验 CRC，测试里有 `testzip()` 的负向对照；条目按完整路径排序，和旧 Python 脚本的顺序不同，新旧包要按内容比）；SHA-256（它的 `crates/sha256`，144 行；`dbmcp.exe` 用不到，放进 xtask 就行）；
  `win.rs`（259 行，本身就是从本项目 `rust/src/win.rs` 改来的：进程列表、等退出、注册表、`RegDeleteTreeW`）；`util.rs`（310 行：`TempDir`、参数解析、带超时的 `run_captured`、按 `CommandLineToArgvW` 加引号）；`daz_run.rs`（690 行：外层经 Windows PowerShell 的 `Invoke-CimMethod` 在 MSIX 包外起内层，`compare_shared`、`new_items` 用假快照的单元测试）；
  `blender.rs`、`blender_run.rs`、`check.rs`、`daz_plugin.rs`、`release.rs`。要改的：实例前缀 `Bx` 换 `Mc`；环境变量（`DBMCP_LISTEN=0` 只在 `--no-listen` 时设，加 `DBMCP_SCRIPTS`，`DBB_MAILBOX` 指运行目录，`DBB_SCRIPTS` 取 `-BridgeScripts`）；补上 Ferry 没有的 `-ThenTimeoutSec`、`-ThenAtStart`、`-Prompts`、`daz.pid`，Blender 运行补设 `TEMP`/`TMP`。
  Ferry 没用 Job Object（只杀直接子进程），要照 cargo 的 `src/util/job.rs` 自己写约 40 行。
- 工作区放在哪：Ferry 在仓库根建了虚拟工作区（根 `.cargo/config.toml` 设别名和 `jobs = 4`）。本项目照做的话 `Cargo.lock` 挪到根、`[profile.release]` 挪到根 manifest、根配置设 `target-dir = "build/rust"`，`build_release.py` 列 crate 的办法要改成按包名找；另两种（`rust/` 里带根包的工作区，只能在 `rust\` 里跑；根配置用 `--manifest-path` 的别名，两份配置要保持一致）各有限制。`CARGO_BIN_EXE_dbmcp` 只在 dbmcp 自己的集成测试里有，xtask 要先 `cargo build -p dbmcp` 再找 exe。
- Ferry 踩过的坑：只改注释时 MSBuild 不重新链接，DLL 的修改时间比源文件旧，按修改时间判断的打包会拒绝（本项目 `build_release.py` 同样是按修改时间）；Ferry 改成编完、测试通过后写 `built-from-sources.txt`（DLL 的 SHA-256），打包时对得上就算新。CMake 把 `DAZ_SDK_DIR` 记在缓存里。WMI 只能经 PowerShell 调。`codex` 是 npm 的 `codex.cmd`，带空格的提示词会碰上 BatBadBut：改调 `node …\@openai\codex\bin\codex.js` 或包里自带的 exe。
- 测试写法：rust-blender-mcp 的 `crates/server/tests/e2e.rs`（开发依赖只有 `serde_json`，读线程加 `mpsc`、`recv_timeout`，Drop 时杀子进程，要真 Blender 的标 `#[ignore]`）；ast-sgrep 的测试工具包（每次读有上限，环境变量只设给子进程：进程级 `set_var` 在并行测试之间串，edition 2024 里也是 unsafe）。cargo 自己在 Job Object 里（`KILL_ON_JOB_CLOSE`），Ctrl-C 会杀整棵树，但超时和正常结束不会。libtest 不认 `-- --update`：金样重写开关改用环境变量或 xtask 子命令。
- 规划里没写到的工作量：现在的 Python 黑盒测试在测试进程里直接起 Python 的 `mailbox.Listener`（`test_server` 13 次自定义 `tools=`、直接调 `mailbox.*` 27 次；`test_send` 11 次、9 次；`parity_session` 起 3 个监听端），还顺带在 Blender 自带的 Python 上跑过一遍。Rust 这边只有服务器那一半的信箱代码，所以第 37 项要么把 `fakeapp.py` 扩成能按脚本给处理函数、伪造进程号、同时起多个实例的子进程，要么等第 42 项做出 Rust 的监听端后在测试进程里直接用。
- 实测驱动（`mcp_client.py` 155 行）的 Rust 版：多个线程并发调用，`mpsc` 只有一个接收者，改用 `Mutex` 加 `Condvar`；PNG 读像素用 `flate2` 的 `ZlibDecoder` 加五种行过滤（约 50 行）；Blender 进程用 Drop 守卫，会再起子进程的（检查脚本、node、codex）起来后马上放进 Job Object。

**batch（第 35 项）**

- DAZ：本机 SDK 文档（`DAZScript\class_dz_undo_stack.html`、`include\dzundostack.h`）写明 `cancelHold()` 结束 hold 后立即撤销、回到配对的 `beginHold` 之前，`dropHold()` 保留改动、不进撤销栈；Global 的 `beginUndo`/`acceptUndo`/`cancelUndo`/`dropUndo` 在脚本结束时自动关掉 hold。
  论坛 2022-03 有一条同样的说明（<https://www.daz3d.com/forums/discussion/comment/7405771>）。嵌套 hold 的行为文档和网上都没写：本项目每个工具各开一个 hold（`dbmcp_tools.dsa` 的 `withUndo`），batch 里应让它直接执行、只由 batch 开一个 hold；实测用 `getNumUndoItems()`、`getUndoCaption()` 断言撤销项多 1 个或不变。
  不进撤销栈的改动 cancel 撤不回：`frame_camera` 改的视口相机、`load_from_blender` 的 D12 部分；论坛 2025-02 还报过 Duplicate 不进撤销（<https://www.daz3d.com/forums/discussion/comment/9063606>）。
- Blender：本项目现在各工具自己记撤回清单（edit、modifiers、shader、anim），失败时自己退回，成功后 `tools.push_undo` 推一步撤销（后台模式跳过）。rust-blender-mcp 0.5.7 的回滚是先 `ed.undo_push("MCP failed step")` 再 `ed.undo()`（步骤只跑本体、成功时推一个步；前后拍场景快照、列出没撤掉的；原子模式拒绝打开和新建文件，保存只许最后一步）。这条路的代价：历史里留一个可重做的失败步；
  `ed.undo` 重新载入 memfile 后手里的 bpy 引用全部失效（blender-mcp-turbo 用一个计数检测）；用户关了全局撤销时走不通。另一条路是把各工具现有的撤回清单倒序串起来，不重新载入，但每个能进 batch 的工具都要交出自己的撤回清单。blender-mcp-turbo 1.0.0 的 `run` 失败不回滚，只报第几步。
- 别的：ue-mcp 的 `editor(batch)` 最多 256 步、先逐步检查、有一步不行整批拒绝，拒绝嵌套、脚本、撤销和对话框类动作，回复带 `completedCalls`、`failedIndex`。Claude Code 的实验性 Code Mode（`CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=1`，只限终端交互，不支持 `-p`、桌面版）让模型写 JS 一次调多个工具，等于客户端自己的 batch；非 auto 模式下每个调用照常询问。没实测的风险：一段代码能先取预览令牌、再带令牌确认，用户看不到预览（涉及所有要令牌的工具，不只是 batch）。Agent SDK 文档：标了 `readOnlyHint` 的工具并行跑、改场景的串行跑。
- 量法：`tools/tool_choice_check.py` 现在不连 MCP，让模型写出“会怎么调”，只记每个请求的调用和通过与否，没记 `usage`、`num_turns`。要量真实的往返和 token：每个任务单独一次 `claude -p`，`--mcp-config` 指向临时配置，`--allowedTools mcp__daz__*`（`-p` 默认手动审批），`--output-format stream-json --verbose`；
  数 tool_use 块和不同的 message.id，记 result 里的 `usage`、`modelUsage`、`num_turns`（同一次回复里并行的调用算一个 turn，每步的 output_tokens 是占位值、以 result 为准）。工具定义默认延迟载入，对比的两次要设成一样。文档说 `--bare` 以后可能成为 `-p` 的默认、不用订阅登录，到时脚本要跟着改。

**紧凑 JSON（第 40 项）**：12-14 以后没找到 Claude 分词器下的测量；terse-mcp 0.52.2（12-08）用 cl100k 比的是缩进对紧凑（436 对 232 token），说对已经紧凑的结果几乎省不了。输入 token 对同样的输入是确定的：改前改后用同一版 `claude -p` 各跑一次，比 `input + cache_creation + cache_read` 就行，不用多次平均。

**Rust 替换和精简（第 41–44 项）**

- `.pyd` 直接放进扩展（第 42 项）：EL4CTEO/rust-blender-mcp 就这样做（PyO3 0.30、`abi3-py311`、`generate-import-lib`；`.pyd` 和 `__init__.py` 放一起，`importlib.import_module(".bmcp_bridge", __package__)`；manifest 的 `platforms` 先写占位再按平台替换）。两点照做：`register()` 在 `bpy.app.background` 下不载入 `.pyd`（装扩展的后台 Blender 不能占着它）；
  Blender 开着并已载入模块时安装直接拒绝。本项目的安装程序和自检都开后台 Blender（`installer.rs` 的 `install_blender`、`blender_state`），所以后台模式不载入 `.pyd`，否则覆盖安装会留下被挪开的旧文件。Blender 5.2.6 的 `wheel_manager.py` 把所有扩展的 wheel 解进同一个 `site-packages`，同名的只留最新版，注释里说自己维护扩展的可以把模块做成扩展的子模块、不用 wheel；扩展构建对二进制文件没有限制。
  PyO3 的顶层模块走多阶段初始化，关掉再启用扩展会再执行模块，但 DLL 和 Rust 的静态数据（线程、`OnceLock`）都还在：`unregister` 要停掉 Rust 那边的线程。两个扩展各带一份 PyO3 的 cdylib（本项目的 `.pyd`、Ferry 第 29 项的 wheel）可以共存，`#[pyclass]` 跨 cdylib 是不同的类型，两边之间只传 str、bytes、dict（本项目本来只调 Ferry 的 Python 接口）。
- 静态库链进插件（第 43 项）：rust-lang/rust #110489 是“标准库改用 raw-dylib”的跟踪单，没有进展（第二十四节的说法更正）；boltffi #1116（12-16，rustc 1.98，MSVC）实测静态库里带 raw-dylib 的导入成员（标准库自己也带），正常链接没问题，只有加 `/WHOLEARCHIVE` 才报 LNK2005：不加就行，只用标准库也躲不开 raw-dylib。rust-lang/rust #143931：一个 MSVC 二进制链两个 Rust 静态库会报符号重复，一个 DLL 只链一个。
  CMake 接 cargo 的实例：tdesktop 的 `lib_widget_helper_rust.cmake`（12-16，Qt + MSVC，`add_custom_command` 加 stamp 和 DEPFILE，导入成 IMPORTED STATIC；系统库写死成 `--print native-static-libs` 去掉 `/defaultlib:libcmt` 的结果）；Drawpile 的 `Cargo.cmake`（配置时对空 crate 跑 `--print=native-static-libs` 写进缓存，`msvcrt` 换成按配置选）；
  Corrosion 过滤掉 `msvcrt` 和 `/defaultlib:msvcrt(d)`，运行库交给 C++ 目标。Corrosion 的常见问题说纯 Rust 的静态库链进 `/MDd` 的 Debug 程序多半没问题，只有 Rust 库里编了 C/C++（cc、cxx）才冲突；插件现在只编 Release。这也给 Ferry 第 28 项“`cxx` 还是纯 `extern "C"`”一个依据：倾向后者。
- 双击入口（第 44 项）：WeFlow PR #987（11-20，Windows 11）实测经 ShellExecute 交给 Windows Terminal 时 `GetConsoleProcessList` 只返回自己、判为双击，在 PowerShell、Git Bash 里大于 1（测的不是资源管理器的双击本身，但是同一条路）；vmlab #40（12-11）另加“标准输入输出没被重定向”的条件。Windows Terminal 的 `closeOnExit` 默认 automatic，交接过来的会话出错退出会直接关窗口：出错时也要等回车。
  本机 `HKCU\Console\%%Startup` 的两项都是全零（交给 Windows 决定），装了 Windows Terminal 1.25.3131.0，可以在本机实测。`installer.rs` 21 处、`server.rs` 2 处提到 `install.cmd`/`uninstall.cmd`，要一起改。
- 精简的重点（第 41 项，只读扫的前 5 处）：读配置、解析登记的循环写了几遍（`installer.rs` 的 `Client::install`、`uninstall`、`registered`）；安装和卸载两两成对、骨架相同（DAZ、Blender、Claude Code 三对）；安装记录里读字符串数组三遍、“正在运行的 exe 挪到一边”两遍；仿 Python 的小函数跨文件重复（`py_str` 三份、`days_from_civil` 两份，`toml_header`/`toml_path` 和 `toml.rs` 的 `parse_key` 功能重复）；`server.rs` 里选实例、查忙三处，失败转结果两处。`truthy` 有两份、含义不一致：`installer.rs` 把空数组、空对象和 0.0 当真，`server.rs` 当假，作为缺陷另列给用户定。

**Blender 渲染可中止（第 46 项）**：源码看的是 GitHub 镜像的 `v5.3.1`，同几处在 `v5.2.6` 核过，逻辑相同。

- 所有停止都落到全局的 `G.is_break`：阻塞式渲染的 `render_break` 只看它（`render_internal.cc`），作业式渲染另看作业自己的 stop 标志。Python 没有直接的接口：`bpy.app` 只有 `is_job_running`；状态栏的 X 调的 `WM_jobs_stop_all_from_owner` 只在 C 里；`render_cancel` handler 是事后通知，`RenderEngine.test_break` 只读；`render.view_cancel` 只关渲染窗口、不停渲染（BlenderArtists 2020）。
- 模拟 Esc 走不通：Esc 在 GHOST 层设 `G.is_break`；Win32 下键盘只走 `WM_INPUT`，PostMessage 发的 Esc 被忽略；SendInput 要 Blender 在前台，会打到用户正用的窗口；`Window.event_simulate` 要 `--enable-event-simulate` 启动，那时真实输入全被丢掉，模拟事件也不经过设标志的那段。
- 唯一一个 Python 能调、又会设 `G.is_break` 的算子是 `bpy.ops.fluid.pause_bake()`（poll 只要活动物体可编辑，exec 只要它带 Fluid 域修改器：一个不链进场景的临时域物体加 `temp_override` 就能触发），但只能在主线程空闲时调，前提是用 `INVOKE_DEFAULT` 启动渲染：监听端要支持异步完成的工具，渲染期间用户能改场景，作业真正结束前碰画面会崩（blender-mcp-turbo 记过），还依赖一个无关算子的副作用。
- 后台模式（`-b`）：Blender 在初始化 Python 之前就装好自己的 SIGINT 处理（`creator.cc`，处理函数设 `G.is_break`），CPython 只接管还是默认处理的 SIGINT，不覆盖它；Blender 和 `python313.dll` 共用 `ucrtbase.dll`，信号表是同一份。所以任何线程调 `signal.raise_signal(signal.SIGINT)` 等于在控制台按 Ctrl+C，渲染在下一次检查时停下、返回 `CANCELLED`，Render Result 里留着半成品。
  每个进程只能用一次：运行库调处理函数前会把它复位成默认（以退出码 3 结束进程），Blender 的处理函数第二次触发会 `exit(2)`。界面模式下 SIGINT 归 Python 管，只会在主线程回到 Python 时抛 KeyboardInterrupt，停不了渲染。第 46 项 2026-12-17 在 5.2.6、5.3.1 上实测：后台模式成立，但 Cycles 要等当前这一批做完才停，从发出到停下最长约 30 秒；渲染开始前发的会被渲染自己复位、丢掉，在 `render_pre` 里发则立刻停。
- 子进程渲染的先例：rust-blender-mcp 的 `render action=start` 先 `save_as_mainfile(copy=True)` 写检查点，再起 `blender --background <检查点> --python-expr …`，取消就杀进程、删掉 `.bmcp_part` 半成品，启动前查磁盘余量（默认 2 GB 加检查点大小）；blender-mcp-turbo 只有动画放进第二个 Blender（`compress=False`，没保存的脏图像另存成 `.npy` 在子进程里灌回，用 stdin 管道让父进程一死子进程也退出）。
  代价（都没对 DAZ 场景实测）：每次多写一份 `.blend`（DAZ 场景可能几百 MB）；子进程重新载入（EEVEE 重编着色器、Cycles 重建 BVH、重读贴图）；内存和显存翻倍；子进程要载入用户偏好（GPU 设置和插件，不能 `--factory-startup`）；界面里的 Render Result 不更新；没保存的图像改动子进程看不到。
- 本项目的情况：`render_image`（`blender/dazblender_mcp/render.py`）在主线程 `bpy.ops.render.render()`，结果不是 `FINISHED` 就报失败；`Call` 带信箱根目录和请求 id，`<root>/inbox/blender-<pid>/<id>.stop` 用现有的 `mailbox.inbox_path` 就能算出，不用改 `mailbox.py`；后台模式下扩展不自己监听（要 `--command dbmcp`），子进程不会误开监听。
- 顺带：Blender main 12-15 改了 Render Result 和 Viewer 图像的管理（`395ff99655`、`1a03794ac3`），`bpy.data.images["Render Result"]` 的写法只部分兼容，5.4 要留意（2026-12-24 查清：`.get()` 也照样能用，见第三十节）。

**对本轮的启示**

- 第 35 项：DAZ 只开一层 hold，batch 里的工具不再各开；Blender 失败时倒序执行各工具现有的撤回清单（不走 `ed.undo`）；不进撤销的改动（`frame_camera` 的视口相机等）不放进来或在结果里写明；结果报读回的实际值，没改动报没改动。量法改成每个任务一次真的 `claude -p`，记 `usage`、`num_turns`、调用次数。
- 第 36 项：搬 Ferry 的 xtask 模块（文件头写明来源），补 Job Object；工作区照 Ferry 放在仓库根（`Cargo.lock`、`[profile.release]` 挪过去，`target-dir` 仍是 `build/rust`）；打包判断 DLL 新旧改用编完时记下的 SHA-256；`codex` 不经 `.cmd` 调。
- 第 37 项：要 Rust 的信箱监听端（现在测试在进程里起 Python 的），第 42 项先做就有；金样重写开关改用环境变量。
- 第 41 项：先合并上面列的五处重复；`truthy` 两份含义不一致，另列给用户定。
- 第 42 项：照 rust-blender-mcp 直接放 `.pyd`；后台模式不载入；`unregister` 停掉 Rust 的线程。第 43 项：不加 `/WHOLEARCHIVE`，一个 DLL 只链一个 Rust 静态库，系统库清单去掉 `msvcrt` 那两项。第 44 项：加“标准输入输出没被重定向”，出错也等回车，在本机实测 Windows Terminal。
- 第 46 项：最小的真能中途停下的做法是子进程 `blender -b` 渲染、要停时子进程自己发一次 SIGINT、宽限后结束进程；开销要先在 G9 场景上量。
- 候选：Code Mode 下预览和确认能不能在一段代码里串起来（要用户在交互终端里试）；Events 扩展（只有 Claude Code 测试版）。

**没核实的**：DAZ 嵌套 hold、cancel 后有没有重做项；Blender 后台模式下 `undo_push` 能不能用（rust-blender-mcp 和本项目的说法相反）；`pause_bake` 那条路没在 Blender 里实测（SIGINT 那条第 46 项测过，见上），运行库复位处理函数只来自微软文档；子进程渲染在 G9 场景上的开销；从资源管理器真双击时的计数；更新扩展后再载入是否仍拿到旧 `.pyd`；本项目的插件链上 raw-dylib 后能否链接；Code Mode 能否串起预览和确认；Events 在 stdio 上的投递；BIKO、turbo 的数字（作者自报）。projects.blender.org 仍返回 403。

**留给用户自己在 X 上搜的关键词**：`"Daz Studio" MCP`、`"Blender MCP" batch`、`rust-blender-mcp`、`blender "cancel render" python`、`blender mcp render cancel`、`Claude Code "code mode" MCP`、`MCP events extension`。
