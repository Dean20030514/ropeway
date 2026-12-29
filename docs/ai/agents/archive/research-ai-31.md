# 调研第二部分第三十一节：补充调研（2026-12-24 第二十三轮，第 87 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

只查了确认时弹表单（MCP elicitation）这一件事。写“源码”的看的是标签 `rust-v0.180.0` 下的文件；写“本机日志”的是 mcp 54 的 `work\item54\runs`。

**协议**（[MRTR](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/basic/patterns/mrtr.mdx)、[elicitation](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/docs/specification/2026-07-28/client/elicitation.mdx)）

- 2026-07-28 里服务器不能再中途发请求：`tools/call` 回 `resultType: "input_required"`，带 `inputRequests` 和 `requestState`；客户端问完用户，用新的请求号重发同一个调用，带上 `inputResponses` 和 `requestState`。原来的请求到此结束，所以等用户的时间不占调用时限。
- 服务器只能发客户端声明过的种类。`requestState` 要当成不可信的输入：防篡改、带期限、绑定原来的请求；只能用一次的，由服务器自己保证。
- 服务器不能假定客户端会照办或重试。

**Codex 0.180.0**（源码）

- `rmcp-client/src/request_input.rs` 已经实现 `input_required` 的来回，有测试 `mcp_2026_mrtr.rs`；[#40657](https://github.com/openai/codex/issues/40657)（报 Unexpected response type）是 0.149 时的，issue 还开着。第十二节表里那一格过时了。
- 新协议的总开关默认关，但连本机的 stdio 服务器会先探测新版；本机日志里 0.180.0 连假服务器用的就是 2026-07-28。
- 普通表单不交给审查模型：没有特定标记时 `guardian_elicitation_review_request` 回 `NotRequested`，接着显示给用户。审批策略为 `never` 时直接拒绝；`codex exec` 直接取消；完全放行（Full access）时只自动接受没有字段的表单。
- 旧协议里等用户回答时，调用时限暂停计时（`active_time_timeout`）。
- 终端界面里的是非题显示成 True 和 False；没写 `default` 时光标在 True 上，写了 `false` 就停在 False。`requestedSchema` 顶层带 `title` 或 `description` 会解析失败、当作取消（[#60158](https://github.com/openai/codex/issues/60158) 的评论，0.167）。
- Codex 终端版 2026-12-29 实测：显示，选 False 和 True 各一次都按回答办；`codex exec` 实测见下面。

**Claude Code**

- 终端版：本机日志 6 次都显示，人回答用了 3.7 到 32 秒。
- 桌面版 Code 标签页（[#105334](https://github.com/anthropics/claude-code/issues/105334)，还开着）：声明支持表单，却不显示，直接回 `decline`；12-07 有人在 2.1.337 上量到 5 和 12 毫秒，两代协议都这样。`claude -p` 回的是 `cancel`。官方文档写的“卡片”只说云端会话。更新日志到 2.1.358 没提这个问题；本机桌面版（2.1.355）2026-12-24 实测：不显示，30 毫秒内回 `cancel`；`claude -p`（2.1.358）4 毫秒，`codex exec`（0.180.0）1 毫秒，也都是 `cancel`（`history.md` 第 87 项）。
- VS Code：2.1.339 起新界面能回答表单，要打开 `claudeCode.newLook`（[#98256](https://github.com/anthropics/claude-code/issues/98256)，12-09 关闭）。
