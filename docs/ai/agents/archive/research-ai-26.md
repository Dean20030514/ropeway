# 调研第二部分第二十六节：补充调研（2026-12-17 第十八轮，第 47–54 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做第 37 项剩下的、第 41、43、44 项，八个新候选（a 动画套用、e Code Mode、g 文件头、h 心跳、i 实测误报、j 升级、k 真实环境、l 精简扩大）和 `test_daz_tools.py` 改 Rust，要求先上 GitHub、X 等平台调研。四个只读代理：选题前两个（GitHub：套动作的 MCP 工具、Blender 线程卡住、12-17 以来的变化；X 和论坛：需求、Code Mode、DAZ 新版），选题后两个（Claude Code 的 Code Mode、权限和 elicitation；
Codex 0.179.0、Rust 重复代码检测、两个 Rust 静态库）。只看第二十五节（12-17 上午）以后的变化。X 用 `site:x.com`、`site:twitter.com` 搜了五次都没有结果；Reddit 没返回页面；HN 没有相关的。

**需求（12-01 以来）**：很少。

- DAZ 论坛 “DAZ Director Plugin (WIP)” 一帖：用户用 bluemoonfoundry 的 MCP（Cursor）让 G9 坐到椅子上约 4 分钟、摆一桌约 3 分钟，嫌摆姿势慢；开发者说部分是模型在重复做没有确定性工具的事，12-08 的 0.11 做了提速（<https://www.daz3d.com/forums/discussion/comment/9552111/>）。同帖 12-05：用 MCP 约 2 分钟给一套公寓道具重新挂父级。
- daz-script-server #90（12-13）：视口渲染改了 `renderType` 不还原，用户下一次渲染变成截图；PR #92（12-15）修。本项目 `render_image` 渲染后按 `restoreRenderState` 还原渲染类型（已核，`dbmcp_tools.dsa`）。
- 同仓库 PR #91（12-15）带安装器：区分 DS4/DS6、核对版本和哈希，把 DS 6.25 钉在 v2.9.3，说明 6.25 编的 DLL 在 6.26 载不进（和第二节一致）；签名步骤写了但没开。
- 智能应用控制拦 Blender 或 DAZ 的 DLL、`.pyd`：0 处；别的软件有（Anki 的 `.pyd`、Steinberg 的 VST3，日期没核）。
- 经 AI 把 Mixamo、BVH 套到 Genesis：12-01 以来 0 处；最近一帖（5–6 月）只讲手工做法，DS6 没有 aniMate 2（<https://www.daz3d.com/forums/discussion/comment/9546391/>）。
- 竞品：daz-mcp-server v0.11.0（12-06）；daz-script-server 和 dazpy 2.20.0（12-06，新的 `sit_on` 让人物坐到沙发、长椅、床上，dForce 衣服跟着垂下）；SceneAgent MCP Pro（商业，签名的安装器，120 个工具）。BlenderArtists 12 月没有 AI、MCP 的帖子。

**套动作做成 MCP 工具（第 51 项）**

- BIKO-Dev3D/rust-blender-mcp-pro 0.6.0（12-14，`aa15037`，读过代码）的 `retarget`：`action: preview|check|bake`，源和目标都是场景里已有的骨架，不读文件；按规整后的名字自动对骨骼（去掉 `mixamorig:`、`DEF-`、左右标记，近义词），有歧义就拒绝烘焙；脊柱节数不同时重采样；髋部位移按髋高比缩放。拒绝：目标已有动画、目标骨骼有约束或不继承旋转、缩放不均或有切变、没对上的骨骼有姿势偏移、`pose_position` 不是 POSE、超过 1 万帧或 50 万采样。烘焙写 Blender 5 的分层动作，`foreach_set` 写线性四元数键并修正四元数翻转，之后恢复当前帧；`check` 重新求值，报最大角度、最差的骨骼和帧、髋部误差。
- mifsopo1/MifBlender 1.3–1.5.1（11 月，读过代码）的 `retarget_action`：WORLD 模式把各骨骼相对静止姿势的世界旋转变化加到目标的静止姿势上（A 姿势的动作能套到 T 姿势的骨架）；另一模式能自己读 FBX，导入的 FBX 动作相对它自己的绑定姿势（修之前姿势偏出 43–75 米）。报每根骨骼的最大误差，超过 1° 警告；出错时撤回新动作和姿势；每帧 `keyframe_insert`（慢）。
- djeada/blender-mcp-server 0.4.1（12-14）的 `humanoid_retarget`：`compare`、`retarget`，`replace=false` 拒绝覆盖，目标上的 IK 约束先静音并在结果里列出；PR #118 自称每帧误差小于 0.05°，名字只在改过名的骨架上测过，不认 Rigify 的 `DEF-`。
- 别照抄：harveyxiacn/blender-mcp-ai 按骨骼名直接拷 F 曲线，不管静止姿势。
- 坑：BVH 的帧时间 0.033333 让最后一键落在 29.9997，取整会丢最后一帧（Ferry 的 `source_frames` 已处理）；toyxyz 的套动作插件在 5.3.1 上碰到盆骨和脊柱是兄弟骨骼时报错（Genesis 的 hip 下 pelvis 和 abdomenLower 也是兄弟；Ferry 第 27 项在 G9、G8 上实测能套）。
- DAZ 端：daz-mcp-server 的 `daz_load_file` 拒收 `.bvh`：`DzBvhImporter` 总弹模态框，会卡住服务器、可能让 DAZ 崩；dazpy 的示例自己解析 BVH、逐帧 `setValue`，没有静止姿势补偿。所以第 51 项只在 Blender 端套，回 DAZ 走 `send_to_daz`。

**Blender 线程卡住（第 50 项）**：GitHub 上没找到 `save_as_mainfile`、等子进程或计时器期间 Python 线程停 10 秒以上的报告。

- Blender 源码（main，12 月）：启动后放开 GIL（`bpy_interface.cc`）；每个 `bpy.ops.*` 运行时放开（`bpy_operator_function.cc`，含 `save_as_mainfile`）；`scene.frame_set`、`depsgraph.update` 等少数 RNA 函数也放开，其余 RNA 和 C 扩展调用持着 GIL。`Popen.poll`、`time.sleep` 放开。
- 本项目的心跳线程是纯 Rust 线程、不要 GIL（已核，`listener.rs`），要查的是写文件失败（现在静默跳过）、锁、磁盘或杀毒、CPU 被子 Blender 占满。
- 别人的做法：rust-blender-mcp 的看门狗是纯 Rust 线程，阻塞的管道收发包在 `py.detach` 里；erland/blender-workspace 说 Blender 里的心跳只能尽力而为，另有 15 秒的租约。
- blender-mcp-turbo 1.0.0–1.0.3（12-17）的第二个 Blender：副本 `compress=False`、`--background`、`stdin=PIPE`（父进程没了子进程跟着退）、`CREATE_NO_WINDOW`，不降低子进程优先级。它另发现渲染进行中写场景或推撤销步会让 Blender 崩（2 次里 2 次），改成等 `bpy.app.is_job_running("RENDER")`、20 秒后拒绝；长渲染发不带总量、只带已用秒数的 `notifications/progress`。

**Code Mode 和确认（第 54 项）**（code.claude.com 的 code-mode、permissions、mcp、hooks 文档）

- 内层调用：会询问的模式下每个内层调用照常询问；auto 和 bypass 下整段代码可以不问就跑完；auto 的分类器审的是整段代码，看不到运行时算出的值。控制内层调用要用工具原名写 `deny`/`ask` 规则和 PreToolUse 钩子，钩子没跑完默认拒绝。文档没明说 MCP 内层调用的钩子收到的是不是全部参数（Bash 的例子看得出是真实输入），要实测。
- 规则：设置文件里带括号的 `mcp__` 规则会被跳过，`ask`/`deny` 对 MCP 工具只认名字；按参数拒绝只能用命令行的 `--disallowedTools`。
- `_meta["anthropic/requiresUserInteraction"]: true` 的工具每次调用都弹确认，`acceptEdits`、`auto`、`bypassPermissions` 下也弹，允许规则跳不过；`dontAsk` 和 `-p` 里直接拒绝（除非 SDK 的 `canUseTool` 放行）。没说在 Code Mode 里是否生效。
- elicitation：终端里表单和 URL 两种都支持，云端会话显示成卡片（在 claude.ai/code 或桌面版 Code 页里打开云端会话时；桌面版的本机会话不显示，见第三十一节），VS Code 2.1.346 起支持表单；`-p` 和 Agent SDK 里服务器的请求被取消。2026-07-28 修订版上声明 `elicitation: {form: {}, url: {}}`，2025-11-25 及更早的 stdio 服务器从 2.1.287 起也声明。Code Mode 不支持的功能里没列 elicitation，但没说对话框会不会出现。`Elicitation` 钩子可以不弹框直接拒绝。
- 注解：`readOnlyHint`、`idempotentHint` 只影响并行和断线重试；文档里没有 `destructiveHint`。
- Claude Code 2.1.352 还不在文档的更新日志里（最新 2.1.351，“Bug fixes and reliability improvements”）。2.1.340–2.1.349 与 MCP、Windows 有关的：慢回复后工具一直不可用、Windows 上本机 Python MCP 服务器起别的程序时卡住（2.1.340 修）；超过 5 万字符的结果存成文件（2.1.346，`anthropic/maxResultSizeChars`）；MCP tasks（2.1.347）；Events 测试版（2.1.349，Code Mode 下不支持）。
- Events：SEP-3415 已定稿（Final），扩展仍是 Beta；社区的客户端表列了 ChatGPT、OpenCode 等 7 个，Claude Code 那行还空着；StackOne（12-09）数 39 个客户端里 5 个支持。Claude Code 的 #118209（企业版拿不到订阅工具）、#118285（要 `-p` 里也能订阅）都是 12-17 开的。

**Codex 0.179.0、重复代码、两个 Rust 静态库（第 47、41、43 项）**

- Codex 0.179.0（12-17 22:51 UTC 发布，0.178.0 是 12-15）：没有会影响 `~/.codex/config.toml` 里 stdio 服务器的改动（`mcp_servers` 的格式、工具超时都没变；唯一的弃用提示是命令行 `-c` 覆盖，#68347）。旧协议下 stdio 回复过大时只让那一次调用失败（`response_too_large`），同一连接的下一次照常（#68335，rmcp 3.14.0）；旧协议一行上限 16 MiB，2026-07-28 修订版 8 MiB。
  工具说明跨轮复用，收到 `notifications/tools/list_changed` 或服务器就绪时才刷新（#68098；本项目运行中不改工具列表）。`codex/connection-lease`（`connection_pool.rs`）这版没改。#68549（stdio 服务器断开后同一线程里一直 `Transport closed`）仍没修。Windows：离线沙箱在 `allow_local_binding` 关着时用 WFP 拦本机回环（#68345），只影响沙箱里连 localhost 的命令。<https://github.com/openai/codex/releases/tag/rust-v0.179.0>
- 找 Rust 重复代码（不给项目加依赖）：jscpd v5（`npx jscpd@5.4.4`，12-17 发布，引擎已改成 Rust，npm 包带 Windows x64 的原生程序，约 10 MB，格式有 `rust`，报复制粘贴块的文件和行号，可出 JSON）；PMD CPD 7.30.0（135 MB 的 zip，要 Java，本机有 Java 25）；similarity-rs 0.5.0（只能从源码编，Beta）；cargo-dupes 0.2.1（10 星，`cargo install`，按函数找完全相同和相近的）。
  Clippy 只查单个函数里的重复（`match_same_arms`、`branches_sharing_code` 等）。一次性扫推荐 jscpd（不编译、不要 Java）；要函数级的第二意见再 `cargo install cargo-dupes`（编译算重任务）。
- 插件链 Rust 静态库（第 43 项）：两个 DLL 各带一份 Rust 标准库（本项目和 Ferry 的插件在同一个 DAZ 进程里）没找到冲突报告：符号按 DLL 各自绑定，panic 钩子、TLS 各自一份；#143931 只管同一次链接里的两个静态库。分配器：跨 DLL 释放曾崩（#131468，2024-11 修了），仍然只在分配的那个 DLL 里释放。TLS：1.98 起线程局部的析构走 FLS 回调（#148799），本机 1.100.1；别 `FreeLibrary` 卸掉还有 Rust 线程用过的 DLL。
  `panic=abort` 时任何 panic 都结束 DAZ：用 unwind，每个导出函数 `catch_unwind`，另设 panic 钩子写日志（GUI 宿主没有可用的 stderr）。`#[no_mangle]` 的符号可能被导出到最终 DLL（#73958）：用 `dumpbin /exports` 查。体积：`lto`、`codegen-units = 1`、`strip = "debuginfo"`，插件保持 `/OPT:REF,ICF`。

**DAZ 版本**：12-14 以来没有新公开版和 SDK 公告；公开测试版帖仍是 6.26.2026.30901（11-05 更新），正式版帖 11-10 以后没改，“33617” 在能搜到的页面里没有。测试版帖第 90–91 页没加载出帖子，12-14 到 12-17 有没有新帖排除不了。

**12-17 的其他变化**：marble810/blender-mcp-connect #16：Windows 上连一个已关掉的本机端口要约 2 秒，先按进程号剔掉死实例（17.9 → 1.1 秒），查进程号用 `OpenProcess` 而不是 `os.kill`（Windows 上会结束目标进程）。本项目不连端口、按 presence 的时间判断，不受影响。rust-blender-mcp 12-17 又开了约 15 个动画和网格结果不准的 issue（如 #66：改复制体的键悄悄改了原动作）。文件信箱、确认令牌方面没有新东西。

**没核实的**：心跳中断的原因（第 50 项先查）；Code Mode 里钩子收到的参数、`requiresUserInteraction` 和 elicitation 是否生效（第 54 项实测）；FBX 动作的读入（Ferry 没有 Mixamo 文件）；BIKO、djeada 的误差数字（作者自报）。

**留给用户自己在 X 上搜的关键词**：`"Daz Studio" MCP`、`"Blender MCP" retarget`、`Mixamo "Genesis 9" AI`、`Claude Code "code mode" MCP approval`、`MCP elicitation confirm destructive`。
