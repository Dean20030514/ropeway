# 第 64 项：长任务用 MCP Tasks 回

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：长调用按 MCP 的 Tasks 扩展回任务，Claude Code 自己等、自己接着说；不支持的客户端不变。用户那一次还没试。
- 规则（当时的 `protocol/SPEC.md`）：S22
- 验收记录：`blender-runs/claude-item11-20261223-124505`

## 64. 长任务用 MCP Tasks 回（2026-12-23 从 “MCP Events” 改来）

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

2026-12-23 完成（验收第 2 条的用户那一次当时还没做，2026-12-24 补上，见本项末尾）：

- 规则写成规格 S22，对照 ext-tasks 提交 `09781e8` 的 `specification/2026-07-28/tasks.md`。实现全在 `rust/src/server.rs`：任务就是原来的任务，换成 128 位的随机 id、记下是哪个会话的，结果留一小时（原来的任务 30 分钟），取多少次都行；`wait_for_job` 拿任务的 id 也能取，取了不会用掉。没带标记的请求和旧协议回的内容不变。
- 单元和黑盒测试：`tests/server.rs` 新加 `tasks_extension`、`tasks_refused`，`discover` 加了声明。13 条负向对照（不声明；没带标记也回任务；没带标记、旧协议、别的会话也能用 `tasks/*`；`job-` 开头的 id 也能当任务取；只留 30 分钟；永远不忘；`wait_for_job` 取走后没了；`tasks/cancel` 什么都不做；不能停的工具也去停；短 id；不写 `resultType`）全部变红。其中“不能停的工具也去停”第一次没变红，补了断言。黄金记录按 AGENTS.md 重录，两份各只差 `server/discover` 一行。
- 真实的 Claude Code 2.1.352 加 Blender 5.3.1，90 秒的 Cycles 渲染，`cargo xtask accept blender 11-claude --tasks`：8 条全过，跑了两次。约 50 秒时 Claude Code 收到任务，这一轮就结束了；会话空着，它自己约每 2 秒查一次 `tasks/get`；渲染完 2–3 秒后它自己开了新的一轮，说出文件和用时，全程没有调用 `wait_for_job`。所以调研里没查清的那件事（空闲时会不会自己接着说）在 `claude -p` 里是会的。
- 要不要任务由客户端每次调用自己定：普通的 `claude -p "……"` 连接时声明支持，但 `tools/call` 里不带标记（抓下来的原文，文档也这么写），所以还是任务号加 `wait_for_job`；不带 `--tasks` 的同一个验收照旧 8 条全过，正好是对照。`claude -p` 要走任务，得用 `--input-format stream-json`、设 `CLAUDE_AUTO_BACKGROUND_TASKS=1`，而且任务做完之前不能关掉输入。
- 费用（同样的问法各一次）：走任务 0.048 美元，不走任务 0.135 美元；没有重复量，缓存命中也不同，只当参考。
- 记录：`work/blender-runs/claude-item11-20261223-123659`（任务号）、`-124240` 和 `-124505`（任务；`-124240` 那次的两条红是还没改的旧断言）。

2026-12-24 补完验收第 2 条（交互式会话里让 AI 渲一张超过 50 秒的图，不插话），第 64 项到此做完：

- 两次都是真实的 Blender 5.3.1 开场场景、Cycles、上限 90 秒、装好的服务器，都由 AI 打开、测完关掉（桌面版那次用户答“你来开，测完关掉”；终端这次用户说“执行第 1 步”，步骤里写明先打开 Blender）；脚本和图在 `work\item64-live\`。
- 终端的交互式会话（`claude` 2.1.352，Opus 5.5，在 Claude 桌面版的终端面板里启动，自动模式），用上了 Tasks，通过：
  - 50 秒时 Claude Code 收到任务，放到后台，AI 说“渲染完我会收到通知”，17:17:18 这一轮结束，会话空着。
  - 图 17:18:11 写好，2 秒后（17:18:13）Claude Code 自己开了新的一轮，17:18:24 报告文件、尺寸和用时。没有人插话，全程没有调用 `wait_for_job`。所以空闲的交互式会话也会自己接着说，和 `claude -p` 一样。
- 桌面版 Code 标签页的本机会话，没用上 Tasks，但也自己接着说了：
  - 做法：用户在 Claude 桌面版 Code 标签页的本机会话里下的指令（Claude Code 2.1.355），真实的 Blender 5.3.1 开场场景（用户同意：“你来开，测完关掉”），Cycles、上限 90 秒。文件在 `work\item64-live\`。
  - 结果：AI 没等人插话就取到结果并接着说了，但走的不是 Tasks。50 秒时服务器回的是任务号，AI 在同一轮里调用一次 `wait_for_job`（等了 41 秒）取到图；渲染用了 92.7 秒。
  - 服务器没有做错：S22 只在这次调用带着 Tasks 标记时才回任务，而它没带。客户端日志里协商的协议是 2026-07-28。
  - 为什么没带，没有确认。[官方文档](https://code.claude.com/docs/en/mcp.md)（“MCP tasks in VS Code and the desktop app”）说桌面版本机会话从 2.1.331 起可以有，列出的原因里：版本够；没有设关掉它的变量，也没有关遥测；“来自 `claude_desktop_config.json` 的服务器没有”看来不适用，会话把 `blender` 列为用户登记的服务器（`~/.claude.json` 里也有同名的一份）；“更新后的第一个会话可能没有”没法核对。文档说还不行就换终端会话。

## 64. MCP Events：长任务做完时推事件（候选 f）

- 2026-12-18（根目录 AQ）：排在根目录 68.1（原第 41 项第三批）之后，在等 Ferry 32、35.0、29.4 的那段时间里做。

- 调研（第二十七节）：SEP-3415 11-19 定稿，扩展本身是 Beta，只用于 2026-07-28 协议。服务器在 `server/discover` 的 `capabilities.extensions["io.modelcontextprotocol/events"]` 里声明，`events/list` 列出事件和投递方式；stdio 上 push 是客户端发一个一直开着的 `events/stream` 请求，服务器发 `notifications/events/active`、`.../event` 和必须的 `.../heartbeat`；
  poll 是 `events/poll`。客户端不会向没声明的服务器发 `events/*`，和 `wait_for_job` 并存不影响别的客户端。支持的只有 Claude Code 测试版（2.1.345 起，要 claude.ai 的 Pro/Max/Ultra 登录、本机交互终端、不开 Code Mode；订阅总要用户同意；连续约 20 轮没有用户消息后暂停投递）；Codex、Cursor 不支持。
- 做法：一种事件 `job_finished`（任务 id、工具、结果是成功、失败还是取消；不带结果本身，模型照旧用 `wait_for_job` 取），只在 2026-07-28 协议下声明；支持 push 和 poll；`events/stream` 不占住处理别的请求；规格加 S 系列规则。
- 验收：Rust 黑盒测试（声明、`events/list`、订阅后任务做完收到事件、心跳、取消订阅、旧协议下不声明、没订阅时行为不变）和负向对照；用户在自己的终端里用 Claude Code 测试版实测一次（要满足它的登录条件），看任务做完后不用轮询就接着做。
- 代价：服务器多一套长开的请求和通知；只有 Claude Code 测试版用得上，扩展还是 Beta，下一版规范（2027-03-30）可能再改。
- 待答问题 AP：推荐照做，排在第 41 项之后。另一种：暂缓到有第二个客户端支持。
