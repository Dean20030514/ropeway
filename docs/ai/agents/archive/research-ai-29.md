# 调研第二部分第二十九节：补充调研（2026-12-23 第二十一轮，第 54、64 项，逆7、逆8）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

查 GitHub、官方文档、规范仓库和论坛（X 只看搜索引擎搜到的公开帖），由只读子代理做，没动仓库、没启动 DAZ 和 Blender。产品名、规则文件和命名的调研是本文件第四部分。

**第 64 项：Tasks 还是 Events**

- [Claude Code 的 MCP 文档](https://code.claude.com/docs/en/mcp)（12-23 读）写明：等自己发起的长任务的结果用 Tasks，不用 Events。
- Events：规范 12-18 以来没变（[ext-events](https://github.com/modelcontextprotocol/ext-events) `537c03d081`）。Claude Code 里要设 `CLAUDE_CODE_EXPERIMENTAL_MCP_EVENTS=1`、claude.ai 的 Pro/Max/Ultra 登录、本机交互终端、不开 Code Mode；没有用户消息时回应 20 次后停。服务器自己引发的事件能把模型一遍遍叫醒（[claude-code#117938](https://github.com/anthropics/claude-code/issues/117938)，约 85 秒 12 次）。Codex 0.180.0 只给托管的应用用。官方的一致性测试还没合并，也不测 stdio。
- Tasks（[ext-tasks](https://github.com/modelcontextprotocol/ext-tasks) `specification/2026-07-28/tasks.md`，`09781e8`，12-07）：客户端在每次请求自己的能力里带 `io.modelcontextprotocol/tasks`，服务器才可以回 `resultType: "task"`；没带的请求绝不能回。Claude Code 终端 2.1.304 起、桌面版的本机会话 2.1.331 起默认开，自己轮询 `tasks/get`，把普通的工具结果交给模型；文档要求结果至少留一小时。
  Codex、Cursor、VS Code 不支持（[支持表](https://modelcontextprotocol.io/extensions/client-matrix)，12-21；Codex 0.180.0 起支持，表里还没有它那一行，见第三十节）。
- 没写清的：任务做完时会话正空着，Claude Code 会不会自己接着说。同一页既说把结果给 Claude，又说“Ask Claude for the result”。要实测（同日用 `claude -p` 加 stream-json 测了：会自己接着说，见规划历史第 64 项；普通的 `claude -p` 每次调用不带标记，不走任务）。
- Claude Code 自己也会把超过两分钟的 MCP 调用挪到后台；本服务器 50 秒就转任务，碰不到它。

**第 54 项：Code Mode 和预览**

- Claude Code 的 [Code Mode](https://code.claude.com/docs/en/code-mode) 是实验功能，默认关；Codex 0.180.0 里除 `gpt-5.5` 外的模型都是 `code_mode_only`，所以这个风险在 Codex 里已经是默认情况。
- Claude Code 的 auto 模式只在开头审一遍代码，看不到运行时才算出来的值（令牌就是）。带 `requiresUserInteraction` 的工具照样停下来问；要令牌的工具里只有 `set_modifiers` 没带。
- 确认框里是参数，不是预览的内容（[claude-code#104728](https://github.com/anthropics/claude-code/issues/104728)，2.1.309，一人报告）。
- 按参数写的 `ask` 规则（2.1.352 起，[权限文档](https://code.claude.com/docs/en/permissions)）：`mcp__blender__set_modifiers(confirm:*)` 只在带令牌的那次问；没给的参数永远不匹配。上一节说“带括号的 `mcp__` 规则会被跳过”已经过时。
- Codex 的“这次会话都允许”按工具名记，不看参数（[mcp_tool_call.rs](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/core/src/mcp_tool_call.rs)）：在预览那次选了它，确认那次就不再问。设 `approval_mode = "prompt"` 就每次都问。
- 能把预览放到用户眼前的只有 MCP 的表单（elicitation）；`-p` 会取消它，dsh 显示不了。改成表单加令牌兜底是设计改动，由用户定。
- 别处的例子：预览令牌被模型在同一轮里用掉（Zscaler 的文档自己承认）；用户按了“保留”，模型后来仍用了那张卡片的令牌（chickpea PR #716，改法是拒绝时作废令牌）。[arXiv 2611.02527](https://arxiv.org/html/2611.02527) 的结论：决定来自模型之外，确认才有用。
- `cargo xtask fakeapp` 没有删除、没有预览，不能当第 54 项的材料；另写了一个小服务器，见规划。

**逆7：没有窗口时画视口**（Blender 5.2.6、5.3.1 源码）

- `gpu.init()`（5.2 起，[#155400](https://projects.blender.org/blender/blender/pulls/155400)）之后，`GPUOffScreen.draw_view3d()` 在 `blender -b` 里能画，不需要窗口；
  已有三个项目这样用（其中 [rustblender](https://github.com/bearcraft-studios/rustblender/blob/86f796ebf0c303e115ec1d98a2e8d25d1f7a63e5/tools/viewport_reference.py) 在 5.3 上）。画之前要 `view_layer.update()`；矩阵要自己算，`RegionView3D` 里存的是上次画的；区域取最后一个 `WINDOW`（四格视图时 `region_3d` 属于它）。
- 默认后端：Windows 上 5.2 是 OpenGL，5.3 是 Vulkan。
- 没有能用的 GPU 时，Blender 多半直接崩溃，`try` 拦不住（源码的路径和一条公开帖一致，没实测）。
- 视口设成 Rendered 而引擎是 Cycles 时什么都画不出来（外部引擎要窗口）。
- 画不出：小工具手柄、区域里的文字、统计信息、Python 画的东西、相机的背景图（[#147746](https://projects.blender.org/blender/blender/issues/147746)）。正交的顶、前视图可能没有网格。
- `render.opengl` 和截图在后台都不行；Workbench 的正式渲染也要 GPU，不能当没有 GPU 时的后路。

**逆8：`--disable-depsgraph-on-file-load`**

- 更正：它是 4.4 加的（[#131978](https://projects.blender.org/blender/blender/pulls/131978)），不是 5.2。只在 `-b`、`-c` 时有效，作用是载入文件后不马上求值；渲染会自己建依赖图，所以渲染的子进程用它是安全的。载入后直接读 `matrix_world` 的代码会读到单位矩阵，所以后台的 MCP 实例不能加。
- PR 里的数字：一个制作文件从 26.5 秒到 3.5 秒，一般的文件约 2%。

**留给用户自己在 X 上搜的关键词**：`Claude Code MCP tasks "tasks/get"`、`"code mode" confirm token bypass`、`Codex "allow for this session" MCP`、`blender "gpu.init" background draw_view3d`。
