# 调研第二部分第二十七节：补充调研（2026-12-18 第十九轮，第 59–65 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做规划里的第 56、52、57、41、58、53、54 项和候选 q、r、o、n、m、f、p，要求先上 GitHub、X 等平台调研。六个只读代理（选题前一个查第 56 项，选题后五个：第 57 项的两份代码、第 41 和 52 项、第 58 项和 p、第 54 项和 f、n、候选 m）；Ferry 的会话另派一个查第 56 项，结论相同，补充的几处记在下面。X 用 `site:x.com` 搜了十几次，都没有相关的帖子；Reddit 拒绝自动访问，没查；projects.blender.org、docs.blender.org 的页面对抓取返回 403，改读 GitHub 上的源码和 `/api/v1`。

**第 56 项：一个 Cargo 工作区**（rust-lang/cargo 的文档和 issue；本机 cargo 1.100.1）

- 依赖特性按一次调用里选中的包合并（`--workspace` 或多个 `-p`），分开调用不合并（<https://doc.rust-lang.org/cargo/reference/resolver.html#features>）；`resolver.feature-unification` 仍不稳定（#14774）。所以两边的 check 都要改成按包列出，不能用 `--workspace`：`mcp\xtask\src\check.rs:43`、`bridge\xtask\src\check.rs:52`、AGENTS.md 里的 `cargo test --workspace`。Ferry 的会话在临时合并的工作区里量过：按两边各自的包列表解析，特性和今天相同（只差 indexmap 的版本）；只有 bridge 跑整个工作区时多 5 个 `windows-sys` 特性。
- 两份 `Cargo.lock` 差两个包：indexmap 2.14.2（本项目）对 2.15.0（Ferry）、zlib-rs 0.6.9 对 0.6.10，其余 32 个相同。本项目 12-18 先单独升到和 Ferry 一样（都是 crates.io 的最新版）。
- `[profile]` 只认根工作区；按包覆盖不能设 `panic`、`lto`、`rpath`（<https://doc.rust-lang.org/cargo/reference/profiles.html>）。本项目根清单有 `lto = true`、`codegen-units = 1`、`strip = true`，Ferry 没有：要么根目录用默认的 `release` 另加 `mcp-release`（本项目的产物挪到 `build\rust\mcp-release`，`pyd.rs`、`release.rs` 跟着改），要么共用本项目的设置（Ferry 的 `_core.pyd`、`ferry-install.exe`、`dbb_mailbox.lib` 会变）。Cargo 1.100 里按包覆盖不继承 `strip`，1.101（12-24）修。
- 同名的目标在一个工作区里报 “output filename collision”（#6313），Windows 上两边同时链接会 LNK1104：两个 `xtask` 包改名后 exe 也分开（`mcp-xtask.exe`、`bridge-xtask.exe`）。先例：CarlKCarlK/device-envoy 一个根工作区三个 xtask，各子目录的别名 `run --manifest-path xtask/Cargo.toml --`。
- 逐字节比较产物要两次都带 `-Clink-arg=/Brepro`（普通构建的 exe、DLL 带链接时间戳）；panic 的位置字符串会多一层 `mcp\`、`bridge\`。
- 写死的路径：本项目 `check.rs:60`、`pyd.rs:64`、`release.rs:415`、`claude_check.rs:22`、`DBMCP_EXE` 的默认值，`pyd.rs:23`、`:104` 读 `<root>/Cargo.lock` 算 `.pyd` 的构建号；`accept\blender5.rs:138` 和 `tests\blender\item5a_scene.py:49` 设 `CARGO_TARGET_DIR=bridge\target`，合并后要去掉。
  `cargo metadata --no-deps` 在子目录里报的 `workspace_root`、`target_directory` 是根目录的，可以用它取路径。编译目录里有旧的 exe、DLL，路径漏改会悄悄用上旧文件：负向对照先把旧目录改名。合并后只给 bridge 做快照就没有 `Cargo.toml` 了，要快照整个仓库。

**第 57 项：两份代码**（只读对照两边的源码和 git 历史）

- SHA-256：Ferry `crates\sha256`（130 行，`ferry-sha256`）和本项目 `xtask\src\sha256.rs`（133 行）逐字节相同，测试也相同；`dbmcp.exe` 不用 SHA-256。
- zip：两份写入部分相同（Ferry 260 行、本项目 238 行），Ferry 多 `names()` 和一个靠环境变量开的样本测试，本项目的 `crc32` 也给第 22 项算 PNG 的 CRC。都只在 xtask 里。
- Windows 辅助：四份（`rust\src\win.rs` 349 行、Ferry 安装程序的 `win.rs` 251 行、两边 xtask 的 `win.rs` 各 232 行）加本项目的 Job Object（`job.rs` 73 行）。读注册表四份、两种返回形状：xtask 把别的类型写成 `"type N: <hex>"`，daz-run 拿它比较 DazScriptServer 的设置前后，合并后要保留类型和字节。查进程四种写法，`local_time` 四份。Ferry 的要在 Linux 的 CI 上编（`cfg(windows)` 加替身），本项目只在 Windows 上编；时间格式两边不同。只有本项目有这些函数的测试。
- daz-run：本项目的（778 行）是 Ferry 的（652 行）的超集：`Options` 来回传、`--then-check`、`--then-timeout`、检查在 Job Object 里跑、写 `daz.pid`。两边不同的：实例前缀 `Bx`/`Mc`、内层进程的环境变量名、怎样定信箱和脚本（Ferry 读 `job.json`，本项目用参数）、Ferry 往运行目录拷 `harness.js`、`leftAfterCleanup`（Ferry 有任何 `Bx*` 残留就判失败，本项目只看本次的实例）、未知参数（Ferry 忽略，本项目拒绝）。两边的 `util.rs`（279、292 行）也几乎相同，不在范围里。
- 信箱（等 Ferry 第 32 项）：Ferry 的是只有 DAZ 收件一端的静态库，只用标准库，手写 JSON，格式 0.2；本项目的 `mailbox\` 是服务器和监听两端都有的 rlib，用 `serde_json`。能共用的是只用标准库的收件核心：做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280：同时声明 `staticlib` 和 `rlib` 两种都会编；#3169：不能依赖只有 staticlib 的 crate；Firefox 的 `gkrust` 是这种做法）。
- 建议顺序：sha256（约 −135 行）→ zip（约 −235）→ Windows 辅助（约 −530，会动两个发给用户的 exe）→ daz-run（约 −600，两边各起一次隔离 DAZ），共约 −1,500 行；放在根目录的 `crates\`。

**第 41 项：重复代码检测和 Clippy**

- jscpd 5.4.4（12-17 发布）：Windows 二进制约 9.3 MB 的压缩包，不用编译；5.4 起 `--similarity` 对 Rust 做函数级比较（跳过测试），`--ignore-identifiers` 认改了名的重复，`--max-gap-lines` 认差几行的。注意：按词元比较时去不掉文件里的 `#[cfg(test)]`（#1104）；二进制没签名，应用控制会拦（#1373，本机智能应用控制关着）；72 个文件开头的版权注释相同，要用 `--mode weak`。一次就能做按词元和按函数两种，规划里的 cargo-dupes（0.2.1，2 月以后没更新，#43 把不同的 async 块报成完全相同，要编译）不用了。similarity-rs 0.5.0、dupehound 0.1.2 也有，没有更好。
- Clippy（1.100.1）一次性的检查：用 `CLIPPY_CONF_DIR` 指向临时文件夹里的 `clippy.toml`（`too-many-lines-threshold = 80`），`cargo clippy --workspace --all-targets -- -W clippy::too_many_lines -W clippy::needless_pass_by_value -W clippy::redundant_clone -W clippy::match_same_arms -W clippy::branches_sharing_code …`，不改仓库的配置。
- 预扫：Blender 驱动的 `window_run` 7 份、`background_phase` 5 份（第 4b、9a 项的只差调哪些组），`run.ready(&inst, 120.0)` 15 处，`Client::new(&root` 16 处；DAZ 驱动的 19 个 `check_main` 已经很薄。小函数：`py_literal` 2 份相同、`same_path`、`same_file` 各 4 份、`days_from_civil` 3 份（两种写法）、`truthy` 6 份（安装程序那份和其余五份含义不同）。规划里的数字过时了：`py_str` 现在只有 1 份，`xtask\src` 是 60 个文件 23,604 行。

**第 52 项：`test_daz_tools.py`**

- Python 版：`DazScriptTest` 37 个测试（没有 node 时跳过）、`CatalogTest` 3 个，207 处调用工具、621 个断言。每次调用写一个 `case.json`，`node daz_stub.js dbmcp_tools.dsa case.json`，60 秒限时，要求退出码 0、stdout 是一个 JSON。
- Rust 版：libtest 没有运行时跳过（rust-lang/rust#68007），没有 node 时打印一句后提前返回；限时照 `xtask\src\util.rs` 的 `run_fed`；`catalog` 照 `xtask\src\main.rs` 用 `#[path]` 引进来；一个 Python 方法对一个 `#[test]`。坑：catalog 报错里参数名用双引号、`tooldefs.py` 用单引号（3 条预期文字会变）；Python 里 `2 == 2.0`、serde_json 里不等（7 处断言），数值按 `as_f64` 比；没有正则 crate，10 处正则手写判断（`catalog::search` 对编不出的模式返回真，不能拿来断言）；stdout 按 UTF-8 解码。

**第 58 项和候选 p：产品形态**

- DAZ 官方的桥是每个目标软件一个产品，共用代码靠静态链接的 `DazBridgeUtils`（静态链接时“MUST”用自己的命名空间）；DAZ 插件自己装 Blender 插件。Diffeomorphic 4.3.0 把互相依赖的两个插件并回主插件，理由是插件间依赖太麻烦。mcp-for-blender 一个命令行做全部：登记客户端、装并启用插件，改名后旧名照样能用，`update` 把旧配置换过来并留 `.bak`。DAZ 论坛的抱怨是 Blender 插件不出现、装到哪个 Blender 不清楚、卸载不干净，不是一个包还是两个。
- Blender 扩展换 id 等于装一个新扩展，旧的留着、偏好不带过去，没有改名迁移的机制；同名的类会冲突。DAZ 里可以单独停用某个第三方插件（Help > About Installed Plugins），合成一个 DLL 就没法单独停用；没找到加载两个 DLL 的代价。
- Ferry 也有两个 `.cmd`（`install.cmd`、`uninstall.cmd`），第 58 项要换掉的是五个。
- 双击 exe：别的 Rust、Go 工具多用 `GetConsoleProcessList == 1`，有的再看标准输入输出没被重定向（vmlab #44、bilterm #91）；从浏览器的下载列表或 SmartScreen 的“仍要运行”启动时父进程不是资源管理器，所以只看进程数（amanuensis #783）；rustup-init 不判断，Windows 上一律等回车。Windows Terminal 当默认终端时，接过来的会话进程退出就关窗口（microsoft/terminal #13325），这时进程数是不是 1 没找到第一手证据，要在本机实测。
- 建议：第 58 项一个包、一个安装程序、两部分可选（Ferry 是基础，MCP 默认装），DLL 名、扩展 id、信箱文件夹都不改；成功和失败都等回车。候选 p 现在不做：好处是少加载一个 DLL 和一个扩展，没找到实测的代价；坏处是强制重装、旧的 DLL 和扩展和 `menus.dsx` 里的菜单要清、偏好丢失、DAZ 和 Blender 两边版本不同的过渡期、不能单独停用。

**第 54 项、候选 f、n：客户端**（code.claude.com 文档 12-18 版、Claude Code 更新日志、modelcontextprotocol 仓库）

- Code Mode：文档写 auto 和 bypass 模式下 “Some calls still prompt you, such as the actions no mode auto-approves”，权限模式的文档把带 `requiresUserInteraction` 的 MCP 工具列在里面；2.1.329 的更新日志说 Code Mode 的脚本等 MCP 表单或总要询问的确认时不再到十分钟就停，所以脚本里会弹确认。确认框里答“否”或 Esc 整段停下，带说明的“否”只拒这一次。
  2.1.352 起设置文件的 `deny`、`ask` 规则能按 MCP 工具的一个参数写（如 `mcp__github__create_pull_request(repo:acme*)`；权限文档还写着带括号的 `mcp__` 规则会被跳过，比更新日志旧）。PreToolUse 钩子超时仍拒绝，其他失败从 2.1.329 起放行（除非设 `"onFailure": "block"`）。没找到脚本先取预览令牌再确认的报告。本项目要令牌的工具都带 `requiresUserInteraction`，只有 `set_modifiers` 没带（它只有 apply 要令牌，12-18 已核）。Codex 也有 Code Mode，MCP 调用走普通的调用路径。
- MCP Events（SEP-3415）：SEP 11-19 定稿，扩展本身是 Beta，只用于 2026-07-28 及以后的协议（要 `server/discover`）。服务器在 `server/discover` 的 `capabilities.extensions["io.modelcontextprotocol/events"]` 里声明，`events/list` 列出事件和投递方式（`poll`、`push`、`webhook`）；
  stdio 上 push 是客户端发一个一直开着的 `events/stream` 请求，服务器发 `notifications/events/active`、`.../event`、必须的 `.../heartbeat`。客户端不能向没声明的服务器发 `events/*`，所以和 `wait_for_job` 并存不影响别的客户端。支持的客户端只有 Claude Code 测试版（2.1.345 起，要 claude.ai 的 Pro/Max/Ultra 登录、本机交互终端、不开 Code Mode；stdio 也行；订阅总要询问）；Codex 源码里没有，Cursor 不支持。
  用户报告：同时提供时 Claude Code 用 push；连续约 20 轮没有用户消息后暂停投递（#118151）；企业版不能用（#118209）。
- 服务器的 `instructions`：Claude Code 传给模型，截到 4,096 字符；Claude 桌面版对本机 stdio 服务器据报不传（#113458，12-02，未修，没实测）；Codex 把它当成这个服务器的工具命名空间的说明。“用用户的语言回答”：没找到英文工具说明导致英文回答的报告；anthropics/claude-code#96326 实测把仓库和工具输出译成韩文不改变夹英文的比例，夹的多是工具调用之间的进度说明；MCP 官方博客（2025-11-03）和 2026-07-28 的 schema 都说 `instructions` 只写怎样用好这个服务器，不写一般的行为要求。
- 规范：下一版 2027-03-30（软冻结 2027-01-15），12-18 还没有排进去的 SEP；路线图要改 `tools/call` 的结果形状（同时有 `content` 和 `structuredContent` 让人困惑）、可能弃用内容注解、加 ETag 缓存。Codex 0.179.0 之后只有 0.180.0 的 alpha。

**候选 m：第 46 项的遗留**（本机比较第 46 项留下的图；Blender 5.2、5.3 发布分支的源码）

- 子进程和本进程渲染的四对图像素完全相同：解压后的图像数据、除文字块以外的所有块都逐字节相同，不同的只有 PNG 的 `tEXt`：`Date`、`File`（子进程写的是已删掉的临时副本 `results\<id>\scene.blend`，正好多 44 字节）、`RenderTime`、Cycles 的 `render_time`、`total_time`、`synchronization_time`。标准的字段各有 `use_stamp_*` 开关，Cycles 的三个耗时字段没有开关（`session.cpp` 的 `stamp_view_layer_metadata`），所以光靠设置做不到逐字节相同。第 46 项的驱动比的是文件字节（`same_bytes` 只记在说明里，不是检查）。比较像素的便宜办法：拼起所有 IDAT 块解压后比较（`flate2`），相等就是像素相同。
- 不能完全确定的来源：同一张 GPU 上反复渲染有细小差别（#101726）；CPU 和 GPU 结果不同（#70501）。子进程读的是保存过的 `userpref.blend`，会话里改了没保存的设备、线程设置它看不到（推断）。
- 停止延迟：SIGINT 设 `G.is_break`，用户取消在两批采样之间才看，正在跑的一批要跑完；取消后不再降噪，半成品没降噪；已经开始的 OIDN 降噪不会被打断。`-b` 下 Cycles 是无界面模式，显示刷新间隔 30 秒（界面里 1–2 秒）；GPU 的批大小上限对无界面模式不适用（PR #122543），只受剩下的时限约束；自适应采样（默认开）每 16 个采样一批。所以 CPU 上实测的最长约 30 秒对得上；GPU、低占用的复杂场景、关掉自适应采样时一批可能好几分钟，超过 45 秒的宽限就被结束、没有半成品。
  载入 GPU 内核时取消有卡住的报告（#74992、#120800；#98941 未修：GPU 取消“最长几分钟”）。量法：子进程日志里相邻两条 “Sample n/N” 的间隔就是一批的长度，不用真的取消；`--cycles-device CUDA|OPTIX|HIP` 指定设备。

**没核实的**：Windows Terminal 接管时 `GetConsoleProcessList` 的值（第 58 项实测）；Code Mode 里确认框给用户看的是参数还是预览、2.1.352 的按参数规则是否生效（第 54 项实测）；Claude 桌面版是否真的丢掉 `instructions`；Claude Code 的 Events 支持哪几种投递方式；本机有没有能做 GPU 渲染的显卡（候选 m 开工时查）。

**留给用户自己在 X 上搜的关键词**：`Claude Code "code mode" requiresUserInteraction`、`"MCP events" stdio`、`Claude Desktop MCP instructions ignored`、`cargo workspace merge xtask`、`Cycles cancel GPU slow`。
