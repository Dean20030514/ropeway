# 调研第二部分第二十四节：补充调研（2026-12-16 第十六轮，第 39–44 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

开工前两个只读代理（GitHub 上的同类项目、规范和客户端；网页、X 和论坛上的版本和社区），用户选题后四个（身材和相机回 DAZ、首次公开发布、工具结果的 JSON 写法、Rust 替换和代码签名）。选题后用户说“在我要求发布之前，不考虑发布的事”，发布那一路中途停掉，代码签名那一条也撤了，所以这一节没有发布的结论。只看第二十三节（12-11）以后的变化。X 用 `site:x.com` 搜了十几次都没有结果；DAZ 论坛的页面抓取返回 404，blender.org 各站返回 403，相关结论只来自搜索摘要或源码。

**版本**

- Blender 5.2.6 LTS：GitHub 镜像 12-14 打了 `v5.2.6`（比 5.2.5 多 42 个提交），12-15 发布。#167406（`4f6fd4486e`，12-03）和 #167012（`3fa9c60bbf`，11-27）的修复只在 main，5.2.6、5.3.1 都没带；#166983 没有相关提交。5.3 分支 5.3.1 之后没有提交，没有 5.3.2 的日期。12-16 Ferry 的会话经它的用户同意，把本机的 `Blender 5.2` 换成官方 zip 的 5.2.6（sha256 `005457c5…`），5.2.5 留在 `Blender 5.2.5-old`；自带 Python 仍是 3.13.13。
- DAZ Studio：官方更新日志在 30901 之后只有私有频道的 32300（加 `DzViewportMgr`、`DzController`、`DzFileIO` 的接口；改了父节点的自动跟随属性和 ERC 链接）和 33617（修 `DzScript`、`DzClassFactory`、`DzSceneHelper.createMorph()`），都没说要重编插件。<https://docs.daz3d.com/public/software/dazstudio/6/change_log>
- DAZ 6.26 自带的 `dsp_dzaichatpane.dll` 是 AI 聊天面板（本机读字符串：内嵌 Intercom 网页、`api.daz3d.com/help`），只回答使用问题，不操作场景，没有 MCP。`dsp_DazAISceneEnhancer.dll` 网上和 GitHub 都没找到。
- MCP 规范：仍是 2026-07-28，下一版目标 2027-03-30（重点是 `content` 和 `structuredContent` 的关系、分批载入工具）。SEP-3646（stdio 上跑 HTTP/2，12-11 提出）若通过会在新版去掉 `notifications/cancelled`，旧的 stdio 照旧可用；现在不用跟。
- 本机：Rust 1.100.1、三个 crate、Node 26.15.0（LTS）都是最新；Codex 最新 0.178.0（本机 0.177.1），Claude Code 最新 2.1.351（本机 PATH 上 2.1.337）。

**客户端**

- Claude Code（<https://code.claude.com/docs/en/changelog>）：2.1.346 起转后台的 MCP 结果也照 5 万字符的规则存成文件（`_meta["anthropic/maxResultSizeChars"]` 能提到 50 万，2.1.91 就有）；2.1.349 起一个工具定义坏了不再丢掉整个服务器的工具列表。#117027（12-14，Windows 桌面版）：`inputSchema` 顶层用 `anyOf`/`oneOf` 的工具丢掉全部字段；#117717（12-16）：结果带 `structuredContent` 时只给模型它（本项目不带，第十节）。
- Codex 0.178.0（12-15）：0.176 起拒绝 `server/discover` 的旧服务器又能连上；#67723（12-13）不回 discover 的服务器会卡住（本项目会回）；#68412（12-16）不可信服务器标了 `readOnlyHint` 就不问；#68525、#68129：Windows 上 stdio 子进程重复、越积越多（本项目一个信箱上多个服务器进程本来就行）。
- Cursor：12-07 以后没有客户端 MCP 的改动。

**同类项目**

- bluemoonfoundry/daz-mcp-server 0.11.0（12-06）：186 个工具分 compact（11 个）和 desktop（25 个）两档，报每个工具的排队和执行时间。本项目 12-07 定了不分档（第十四项），模型读到的工具定义 DAZ 约 1.7 万、Blender 约 2 万字符，没有新证据，不跟。
- EL4CTEO/rust-blender-mcp v0.5.7（12-14）的 `batch`：先全部检查、有一步不行就一步不做；`dry_run`、原子或顺序两种模式、上限 200 步；原子模式拒绝打开或新建文件，0.5.7 起只许最后一步保存；步骤里不认识的参数报错；回滚后列出没撤掉的改动。mifsopo1/MifBlender 1.5.5（12-12）修了 batch 里失败的脚本步骤被报成成功。给第 35 项：先全查、未知参数报错、失败就整个调用报错、回滚后说清剩下什么；`steps` 用平铺的数组，顶层不用 `anyOf`。
- bluemoonfoundry/daz-script-server #90（12-13）、PR #92（12-15，未合并）：渲染的临时设置把 `renderType` 从 Iray 改成了截图渲染、还改了视口相机；PR 在 `finally` 里恢复 `opts.renderType`、`renderMgr.getActiveRenderer()` 和活动视口的相机。给第 34 项。
- 别的：WojciechKownacki/blender-mcp-turbo（Rust，12-17 v1.0.0，`run` 一次多步、一步撤销，README 写明 exe 没签名、智能应用控制可能拦）；DRincs-Productions/daz-mcp（10 月，有 scene batch 和相机状态工具，0 星）；RenderHub 上收费的 SceneAgent MCP Pro（DS 6.25 起、120 个工具、每次调用一步撤销、不带 Blender）。没找到新的 DAZ MCP 服务器，也没有做 Genesis 9 身材或 Blender→DAZ 相机的。
- token：MindStudio 的一篇实测说一次 Claude 加 Blender MCP 的会话两小时用掉 Max 套餐约 60% 的额度；StraySpark 估每个工具定义约 430 token。

**身材送回 DAZ（第 33 项）**：下面多是 Ferry 内部写预设的做法，本项目只调它的接口。

- Diffeomorphic 自己的 Blender→DAZ 导出（`export_tools/pose_preset.py`，2026-01-31）默认写进没用到的形变（值 0），否则预设不会把它们清零；默认写各控制自己的值，不写最终值（ERC 驱动的会算两遍）。给第 33 项的验收：第二次只拨另一个滑块、第一个归零再送，DAZ 里第一个读回 0。
- 锁住的属性载入预设时跳过；Diffeomorphic #118（10-21）：G9 公式输出约 82% 是关节中心和端点，身材会移动关节；DazToBlender #193（2024，未关）官方桥不随形变移动骨骼。给第 33 项：载入后看 Ferry 结果里的 `unlocked`、`changed`，之后 DAZ 发回姿势更新要能过。
- Diffeomorphic #132（12-06）：修改器公式里空的 `push` 地址让导入中止。

**相机回 DAZ（第 34 项）**：换算在 Ferry 的 `dbb_format/camera.py` 里，验收照 Ferry 19.3 的容差。

- Diffeomorphic `camera.py`（12-10）按竖直方向对应（`sensor_fit='VERTICAL'`、`sensor_height` 等于 DAZ 的 Frame Width），DzCamera 的文档却说视场角按 Frame Width 横向算，两者矛盾；f 值 Blender 是 DAZ 的十分之一（Diffeomorphic #43，06-26 修）；DAZ 的 Lens Shift 单位是毫米，Blender 的 shift 是画幅的比例；相机的“Use Local Dimensions”和自己的像素尺寸会盖过渲染设置；“Point At”通道会盖过旋转。给第 34 项：实测横幅和竖幅各一次。
- 载入不在撤销里的 DAZ 状态：照 daz-script-server PR #92 记下 `renderType`、活动渲染器、活动视口的相机，再加上 `imageSize`、宽高比和是否锁定比例；载入失败时恢复，或在结果里给出原值。

**工具结果的 JSON 写法（第 40 项）**

- 没找到 `", "` 和 `","` 的 token 对比；公开的数字都是缩进对一行。按 tiktoken 的分词规则推算（没实跑），GPT 的分词器里去掉的空格几乎每个都省一个 token，可能比省的字符（本机估 6.4%）还多；Claude 的分词器不公开（Opus 4.7 换过一次），要实测。
- 准确性：arXiv 2508.13666（2025-08）去掉代码里的空白省了约 24.5% 的输入、通过率没明显变化；没找到紧凑 JSON 让模型读错嵌套结果的证据。
- 别人的做法：GitHub MCP 服务器、rmcp、FastMCP 都写紧凑 JSON；官方 Python SDK 和 blender-mcp 的分支写缩进的。Anthropic 的“Writing effective tools for agents”（2025-09-11）不定格式，大头在内容（简略模式、去掉没用的 ID、分页）。TOON：Apify（10-30）比紧凑 JSON 时平的表短 35%、嵌套的反而长 15%，A/B 看不出差别，又改回 JSON；不适合场景数据。
- 客户端：Claude Code 按字符数把超过 5 万的结果存成文件，Codex 按 token 从中间截断：两边都是越短越好。没找到会把 JSON 文字重新排版后再给模型的客户端。结论：改成紧凑写法，`ensure_ascii=False` 照旧。

**Rust 替换（第 42–44 项）**

- Blender 扩展里的 `.pyd`：manifest 的 `platforms` 可写 `windows-x64`；`--split-platforms` 只按平台筛 wheel，别的文件（裸的 `.pyd` 也算）都进包，所以不用 wheel。本机 Blender 5.2、5.3 都带 `python3.dll`：按稳定 ABI（`abi3-py313`）编，以后 Blender 换 Python 小版本也能用。extensions.blender.org 要代码可审阅，编译好的模块上架可能有麻烦（本项目不上架）。Windows 上载入的 `.pyd` 卸不掉：Blender 2024 年起先改名、下次启动再删（`fc6a99e0d2`、`1563ba7e6c`），更新后旧的留在内存里到重启。
- PyO3 0.30.1（10-14）运行时要 `libc`、`once_cell`、`pyo3-ffi`、`pyo3-macros`（带 `proc-macro2`、`quote`、`syn`、`heck`），构建时要 `pyo3-build-config`（带 `target-lexicon`）。不用 PyO3 也行：`pyo3-ffi` 的说明里有最小的 `PyInit_*` 例子，orjson 3.13.0 只用 `pyo3-ffi`；手写 `extern "C"` 加 `#[link(name = "python3", kind = "raw-dylib")]`、只用稳定 ABI 的函数，不加 crate，引用计数、异常和放开 GIL 自己管。
- 智能应用控制拦的是被载入的模块，宿主签了名也拦：python/cpython #163511（12-11，和本机同为 26300 版本）里没签名的 `tcl90.dll` 在 `python.exe` 下被拦，事件 3077/3118；MQL5 论坛（11-20 至 12-16）报没签名的 `.pyd` 被拦。没有按程序放行的开关；25H2 起关掉后可以再打开。DAZ 插件本来就没签名，里面链 Rust 静态库风险不变；Blender 端现在是纯 Python，换成 `.pyd` 是新增的风险。本机智能应用控制关着（`VerifiedAndReputablePolicyState` 为 0），测不到。
- 静态库链进 MSVC 的 DLL：Rust 默认动态运行库，和 `/MD`、Qt msvc2022_64 一致，不开 `+crt-static`；Rust 只链 release 版运行库，`/MDd` 的 Debug 构建会冲突。Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，导出函数要包 `catch_unwind`。静态库不带系统库，清单用 `--print native-static-libs` 取；`windows-sys` 0.61 起经 `windows-link` 用 `raw-dylib`，它在静态库里的表现 rust-lang/rust #110489 还没定论，静态库只用标准库。CMake 用 `add_custom_command` 调 cargo 即可，Corrosion v0.6.1（01-17）也行。
- 双击入口：不带参数、`GetConsoleProcessList` 只有自己时就是从资源管理器双击的（Raymond Chen 2016-01-25），`cmd /c` 下大于 1；微软文档说这个函数“不推荐”、没有虚拟终端的对应。2025 年秋起 SmartScreen 对 `.cmd`、`.bat` 回“不支持”，下载来的 `.cmd` 出老式的“打开文件”提示；没签名的 exe 出“未知发布者”提示；开着智能应用控制时带网络标记的 `.cmd` 直接被拦、exe 由它查。Windows 自带的解压会把网络标记带给解出的文件，7-Zip 默认不带。只用一个 exe 做入口，不另出小 exe。

**没核实的**：Claude 分词器下紧凑 JSON 省多少 token（第 40 项实测）；DAZ Frame Width 是横向还是竖向、Lens Shift 的单位（第 34 项实测）；Windows Terminal 当默认终端时双击判断；`raw-dylib` 在 MSVC 链的静态库里能不能用；Rust 代码让插件 DLL 大多少；DAZ 6.26 的更新日志本身。

**留给用户自己在 X 上搜的关键词**：`Daz Studio MCP`、`Blender MCP December 2026`、`Daz to Blender bridge Genesis 9`、`"Daz Studio" AI agent Claude`、`Blender MCP tokens tool calls batch`、`Genesis 9 morphs Blender shape keys`、`Blender camera export to Daz Studio`、`"blender-mcp" Claude Code`。Reddit 上可以试 `Daz Studio MCP`、`Genesis 9 shape keys Blender`、`Blender MCP token usage`、`MCP batch tool calls`。
