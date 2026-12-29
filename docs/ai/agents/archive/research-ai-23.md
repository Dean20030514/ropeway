# 调研第二部分第二十三节：补充调研（2026-12-11 第十五轮，本轮规划项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做的事（中止 DAZ 渲染、0.3.0 发布预备、第 31 项衣服选项、跟进 Ferry 身材滑块、相机回 DAZ、batch 工具、公开后加 CI、升级 Codex、清理 `work/`、构建脚本和黑盒测试都改成 Rust），要求先上 GitHub、X 等平台调研。六个只读代理：开工前两个（版本和客户端、同类项目和社区），选题后四个（中止渲染和客户端取消、batch、Rust 测试和构建脚本和 CI、Ferry 本地接口）。只看第二十二节（12-10）以后的变化。X 用 `site:x.com` 搜了五次都没有结果，Reddit 拒绝自动访问，projects.blender.org 和 DAZ 论坛有时 403 或超时。

**版本**

- Blender：5.2.6 没出，5.2 LTS 里程碑仍定 12-15（16 个未关的问题）；没有 5.3.2。#167406 已关，修复 `!167508`（12-03）只进 main。#167012（计时器里开 `show_region_hud` 崩溃）已关，修复提交没找到。#166983 按“不是缺陷”关掉：在 Python 里建或删 ID 不推撤销步，撤销时崩溃是预期内的，要靠调用方自己避免。
- DAZ Studio：没找到比 6.26.2026.30901 新的公开版本，SDK 没变。
- MCP 规范：`2026-07-28` 之后没有新版本；草案只把 OAuth 客户端元数据文档引用升到 draft-03，并把误删的 `_meta` 加回 `CreateMessage`、`Elicit`、`ListRoots`（#3468），都不涉及 stdio 服务器。
- Rust 1.100.1 仍是最新，1.101 按六周节奏约 12-24；`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0 都是最新。

**客户端**

- Claude Code 最新 2.1.345（12-10，本机 2.1.337）：唤醒后本机 MCP 长调用不再超时；Windows 上本机 Python MCP 服务器起子进程（如 Git）时工具不再卡住；结果里很多图片时不再被截断；失败结果里的图片模型能看到了。工具输出上限没变。
- Codex 最新稳定版 0.177.1（12-11，本机 0.174.0）。0.176.0 起拒绝 `server/discover` 的旧服务器也能连（#65734）；对话范围的 MCP 工具批准（#65348）；审批默认交给用户（#66480）；历史里限长工具调用的参数和错误（#66519）。没有改 MCP 超时或取消。`codex/connection-lease` 仍在 `codex-mcp/src/connection_pool.rs`。未关的 #65055 是 node_repl 的租约上限，和本项目无关。
- 取消：
  - Codex 的 `rmcp-client/src/request_cancellation.rs` 在本地丢掉等回复的 future 时发 `notifications/cancelled`，测试里断言了，所以用户中断会到 stdio 服务器。
  - Claude Code：#51073（5 月按 not_planned 关）里用户取消的调用记了 “-32001 user-cancel”，说明会发通知；随后服务器迟到的回复让它以 “unknown message ID” 断开 stdio 重连。#104714（12-08，未关）：转后台的 MCP 调用 `TaskStop` 报成功，服务器照跑，没确认发通知。桌面版 60 秒切断调用并发取消（#105524）。Cursor 没查到。
  - 规范：2025-11-25 要接收方尽量停下、不回复，发送方忽略迟到的回复；2026-07-28 要求 stdio 客户端取消时必须发 `notifications/cancelled`，服务器不该回复被取消的请求。
- 并行调用：Claude Code 会并行调工具；有报告说并行读 stdio 回复时 JSON 坏掉、多个对话共用一个 stdio 服务器时互相阻塞（第三方镜像的 issue，没读全文）。

**同类项目**

- MictlanLabs/Daz3D-MCP v1.0.4（12-09）：卸载内容包不再删掉原本就在库里的文件；续渲时逐张检查图片、记进 `render-manifest.json`；错误保留 code、hint、candidates、details。PR #6（未合并）：`#<elementID>` 和路径找节点，重名报 `ambiguous` 并列候选（DS6 没有 `getElementID()`，属性叫 `elementID`）；
  渲染任务带 id、心跳、`render_job_status`、`render_job_stop` 和续渲，停止用 `~/.daz3d-mcp/jobs/<id>.stop` 标记（和本项目选的做法相同），只在两帧或两个镜头之间停，不打断正在跑的 Iray；本机记录用了哪些工具和参数名（不记值）；`daz3d-mcp catalog` 量出 67 个工具 92.4 KB，其中约 10 KB 是 pydantic 的 `title`。PR #7 修 Antigravity 的配置位置；v1.0.2 修过 Claude 桌面版商店版的配置位置（`Claude-Data`）。
- bluemoonfoundry/daz-script-server v2.20.0（12-06）：DS6 6.26 实测 33 项通过；取消渲染在主线程里 `isRendering()` 后 `getActiveRenderer()->killRender()`，任务记为 cancelled；它的实测记录说 `DzRenderMgr` 里只有 `DzIrayRenderer`，Filament 不是 `DzRenderer`，`killRender` 只管 Iray。
- EL4CTEO/rust-blender-mcp 0.5.5（12-08）：架构和本项目最像（Rust、每次改动一步撤销）。
  - `batch`（0.5.0 起）：`{steps:[{op, args, id?}], atomic（默认 true）, dry_run, expected_revision, label}`，最多 200 步，不能嵌套。先逐步检查参数、只读模式和 Python 策略，有一步不行就一步都不做，列出问题。原子模式合成一步撤销，失败用 Blender 的撤销回滚，前后各拍一次场景快照，回滚没清干净就列出来；原子模式里拒绝打开和新建文件（会清撤销历史）；导出和保存写的文件不回滚。回复：总述、每步一行（限 4,000 字符）、成功时的场景变化。没有逐步确认，Python 步骤照单独调用的策略。README 的数字是 100 个立方体 246 ms 对 mcp-for-blender 的 540 ms，没有 token 数据。
  - 渲染：后台 Blender 进程，`render action=start|status|cancel|image`，取消只在两格或两帧之间生效；MCP 调用方取消时给对应 id 发 Cancel 帧。
- CoplayDev/unity-mcp `batch_execute`：`commands:[{tool, params}]`，默认最多 25、上限 100，不原子，标 `destructiveHint`，结果每次都要用户批准（#1288 抱怨每次都问）；#756 批量时把嵌套参数里键名的下划线去掉了，弄坏了调用。
- ahujasid/blender-mcp：#460（12-09）运行中换 Blender 实例或端口，建议登记 pid、端口、打开的文件并加列出实例的工具（本项目已有 `list_instances`、`use_instance`）；#447、#449 经图片编辑器的外部编辑偏好绕过安全模式（12-03 修）；#451 插件的 `.mcp.json` 指向没提交的轮子；#463 `read_homefile` 后同一脚本里 `active_object` 不可用。
- dcc-mcp-blender 0.2.31（12-11）：在 win64 上核对上游核心的 Authenticode 签名（#392）；headless 启动前停掉已有的插件 UI 服务器（#393）。youichi-uda/blender-mcp-pro 1.4.1 带 Agent Skills 和 `.mcpb`。商业版 SceneAgent MCP Pro 宣传 120 个工具、每次改动可撤销、不执行脚本。
- 没找到新的把 DAZ 和 Blender 经 AI 串起来的项目。

**Ferry 的本地接口**（只读 `05c64d0`，工作区干净）

- 版本：`PLUGIN_VERSION` 三处都还是 0.3.0，`FORMAT_VERSION` 0.12（从 `70fa29e` 起），下面三样都没升版本号，所以只能逐个功能探测。公开的 Ferry 0.3.0 读格式 0.11，`readManifest` 拒绝所有 0.12 的包；0.12 的读取端在某功能之前编的，会不声不响地忽略它的字段。AGENTS.md 的公共接口表列了 `shapeGroups`，没列 `plan_cameras`、`export_cameras`、载入器的 `cameras`/`camera` 选项和平滑字段（只在提交说明里）。
- 衣服（`6bf028e`、`db27837`）：`plan_clothing(..., smoothing=DEFAULT_SMOOTHING, face_groups="figure", content_type="Follower/Wardrobe")`，`DEFAULT_SMOOTHING` 是 `{"type":"base_shape_matching","iterations":2,"collide":True,"collision_iterations":3}`，`None` 不加平滑；
  类型 `base_shape_matching`/`generic`，内容类型 14 种（`Follower/Wardrobe` 或其下）；迭代 1–100，碰撞迭代 0–100（碰撞时至少 1），违反时 `ClothingError`；`face_groups="blender"` 配投影模板时给警告。
  DAZ 端 `clothing[]` 结果多 `smoothing`（`enabled`、`type`、`iterations`、`collision_item`、`collision_iterations`、`interactive_update`，或 null）和 `content_type`；载入衣服仍不在撤销里。探测：`plan_clothing` 的签名里有 `smoothing`，DAZ 端有 `smoothClothing`。
- 身材滑块（`6b6ae58`）：`shapeGroups(nodes)` 返回按键排序的 `[{key, count, morphs, bytes, helpers}]`，键形如 `/Actor/Head/Face`；`sliderGroups` 不再含身材组；`slidersOnly` 带 `/Actor/` 键时返回 `ok:false` 和警告（不抛异常）。实测成本：包 39.9 → 61.6 MB，导入 1.0 → 3.9 s，Ferry 自己的对话框默认不勾。导回 DAZ 的姿势预设不带身材滑块，`pose_warnings` 里提醒。探测：有 `shapeGroups` 函数。
- 相机回 DAZ（`a2dcc68`、`6bfb697`）：`plan_export(..., cameras=())`（仍要有人物资产），只送相机用 `plan_cameras(context, cameras, package_dir, animation, frame_start, frame_end, report)`（不要 `content_dir`，没给相机时 `ExportError_`）；`report` 多 `cameras`、`camera_warnings`。
  DAZ 端 `loadPackage` 选项 `cameras:false` 不载相机、`camera:false` 不改视口和渲染尺寸（默认都开）；结果多 `cameras[]`（`id`、`name`、`label`、`created`、`animated`、`frames`、`problems`）和 `scene`（`camera`、`render_size`）。视口相机、渲染尺寸（连同它关掉的“约束比例”）不在撤销里，撤销会删掉载入时新建的相机。旧载入器忽略这些选项，只有相机的包会 `ok:false`。

**社区**：没签名的 exe 在 Claude 的 Windows-MCP 扩展上报 os error 4551（应用控制策略），报告人建议改经 `uvx` 启动；智能应用控制不给单个文件例外，没签名的 DLL 报“此应用的一部分被阻止”；Antigravity 2.1.1 同样被拦。DAZ 论坛：“Render can't be canceled”、“Stopping a render”、Filament/OpenGL 渲染取消各有帖子；脚本连续渲染时按取消只停当前一张，脚本要自己设停止标记；Iray 取消要等当前一批算完，要几秒；渲染窗口取消后可“继续”（Resume）；有一帖标题是“取消新窗口渲染时 DAZ 崩溃”（没读）。取消后输出文件写不写、`doRender()` 返回什么，没找到确证，要实测。

**Rust 构建脚本、测试和 CI**

- cargo xtask：工作区成员 `xtask` 加 `.cargo/config.toml` 的 `[alias] xtask = "run --package xtask --"`，cargo 和 rust-analyzer 都这么用；做成单独的 crate，构建和打包的代码不进发给用户的 `dbmcp.exe`。
- 只用标准库和现有三个 crate 就够：`flate2` 导出 `Crc`（CRC32）和 `DeflateEncoder`，自己写 zip 的本地头、中央目录和结尾记录（约 120 行）；SHA-256 手写约 50 行，用已知向量测（或 CNG 的 `BCryptHash`，经 `windows-sys`）；进程树用 Job Object（`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`，cargo 自己这么做，约 40 行）；删注册表项用 `RegDeleteTreeW`。
- Windows 上的坑：BatBadBut（CVE-2024-24576）以后 `Command` 给 `.cmd`/`.bat` 转义，转不了就在启动时报 `InvalidInput`，所以直接调 `.exe`，`claude.cmd` 这类只给简单参数；`Command::new("claude")` 只找 `.exe`；子进程的工作目录和参数不支持超长路径，临时目录要短；清空环境后要补 `SystemRoot`。
- 黑盒测试：集成测试（`tests/*.rs`）里用 `env!("CARGO_BIN_EXE_dbmcp")` 起 exe，读线程把每行经 `mpsc` 送回，按 id `recv_timeout` 等回复（rust-blender-mcp 的 `crates/server/tests/e2e.rs` 正是这样，开发依赖只有 `serde_json`）；每个测试自己的临时目录（进程号加计数），金样比较带重写开关，金样文件在 `.gitattributes` 里标 `-text`；共用资源加 `static Mutex`。rmcp 的测试基于 tokio，只能借鉴按行为分文件的命名。
- CI：公开仓库用标准的 GitHub 托管 runner 不计费，大 runner 计费。`windows-latest` 是 Windows Server 2025（镜像 20261129），自带 Rust 1.100.1、rustup 1.29.3、Python 3.12.10；VS 的版本在换（`windows-2025-vs2026` 标签 12-01 起弃用），没核实现在是哪版；没有 DAZ SDK，编不了 DAZ 插件。
  最新版：`actions/checkout` v7.0.1、`actions/setup-python` v7.1.0、`Swatinem/rust-cache` v2.9.3、`actions/cache` v6.1.0、`actions/upload-artifact` v7.0.2。Blender 5.2.5 的 Windows zip 约 387 MiB，冷下载重；Ferry 的 CI 在 Linux 上下载 `.tar.xz`、核对 SHA-256、5.2 只解出 `5.2/python`，按版本缓存。Windows 上的替代是 `setup-python` 3.13（和 Blender 自带的 3.13.13 一致）测纯 Python 模块。

**对本轮的启示**

- 中止渲染：在主线程里先 `isRendering()` 再 `killRender()`；Iray 停下要几秒，结果在真正结束前报“正在停止”；最终状态按停止标记定，不靠 `doRender()` 的返回值；取消后输出文件有没有写、写了什么，实测后在结果里如实说；任务开始和结束时都删掉 `.stop`，免得残留的标记停掉下一次渲染；重复取消无害，没有在渲染时明说；Filament/OpenGL 不在 `killRender` 之内，规格写明。客户端在转任务前取消时写标记、不回复（Claude Code 收到迟到的回复会断开 stdio），已经做完的结果直接丢掉；请求 id 可能是 0 或字符串，按原样比；不认识的 id 不报错。Claude Code 转后台再 `TaskStop` 不一定发取消，所以 `wait_for_job` 的 `cancel` 要留着，结果写明发生了什么。
- batch：照 rust-blender-mcp 的“先全部检查、一步撤销、失败回滚”；要令牌的工具（删除、覆盖、应用修改器）、原始脚本、渲染和别的会转后台的工具、打开或新建文件、嵌套 batch 都不许放进去，因为客户端只对整个 batch 问一次；每步参数原样转交（unity-mcp #756）；步数上限比 200 小（unity 默认 25）；每步结果限长、总长封顶。工具定义预算现在几乎用满（DAZ 19,950、Blender 22,540 字符），batch 的说明和宽松的 `steps` schema 估计每个服务器 600–1,200 字符。收益没有实测：独立的读操作客户端已能并行调，batch 只在多步改动互不依赖时省往返，值得先量模型连着调的频率。
- Rust：`xtask` crate（`check`、`build-release`、`build-blender-ext`、`build-daz-plugin`、`daz-run`、`claude-code-check` 等子命令），黑盒测试进 `rust/tests/*.rs`，测 Blender 扩展所带模块的 Python 测试留着（必须在 Blender 自带的 Python 上跑）；`test_spec_sync` 照旧扫 Rust 测试名。
- CI：`windows-latest` 一个 job，`push` 到 main（`paths-ignore` 文档）、每月 1 日定时、手动触发，`concurrency` 取消旧的，`timeout-minutes`，`permissions: contents: read`；Python 部分用 `setup-python` 3.13。
- 发布：没签名的 exe 和 DLL 可能被智能应用控制拦（os error 4551、事件 3077），已在已知问题和自检里（第 29b 项）。

**没核实的**：`killRender` 后 `doRender()` 的返回值和输出文件；“取消新窗口渲染时崩溃”那帖的内容；Cursor 取消时发不发通知；Claude Code 按 Esc 在 2.1.345 上实际发什么（可用记录消息的探针服务器实测）；`windows-latest` 现在的 VS 版本；rust-blender-mcp batch 里删除类步骤怎么确认。

**留给用户自己在 X 上搜的关键词**：`"daz studio" mcp`、`daz3d claude`、`blender mcp batch`、`rust-blender-mcp`、`"cancel render" blender mcp`、`cargo xtask windows`。
