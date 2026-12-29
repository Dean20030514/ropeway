# 调研第二部分第三十二节：补充调研（2026-12-25 第二十四轮，第 87、102–104 项）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

五路只读子代理查 GitHub、官方文档和论坛（X 只用网页搜索，没有搜到相关的帖子），主会话在本机实测。互传和汉化的部分在第三部分第 23 节。

**表单在哪里会显示**（[文档](https://claude.com/docs/connectors/building/elicitation)、[更新日志](https://claude.com/docs/cowork/claude-desktop-changelog.md)、[#105334](https://github.com/anthropics/claude-code/issues/105334) 和本机日志）

- Claude Code 终端版、VS Code 扩展、桌面版的 Code 标签页会显示；`claude -p`、定时任务、`codex exec` 没有人能回答；桌面版聊天里登记在配置文件里的本机服务器不会收到表单能力。
- 本机实测（桌面版 19.56994.1，Claude Code 2.1.355）：用户看着那个会话、那一轮由用户发起时弹出来了，换行保留、内容能滚动，开着 5 分 48 秒没有超时；另外两次用户看着别的会话、那一轮由另一个会话发起，13 和 30 毫秒就自动取消。2026-12-29 分开测了（桌面版 20.3155.1，2.1.358）：由另一个会话发起、会话开在并排的窗格里，39 毫秒取消；用户发起后切到别的会话，6 分钟没有取消。起作用的是那一轮由谁发起。
- 终端把提示裁成 3 行（[#102766](https://github.com/anthropics/claude-code/issues/102766)），所以前三行放数量、名字和连带影响。

**表单怎么写**

- 是非题不设成必填、默认“否”：各客户端对必填的是非题处理不同；longbridge 的服务器遇到过用户没勾就点接受、以为没反应。
- 结构定义的最外层只放 `type` 和 `properties`：Codex 遇到 `title`、`description` 就解析失败，用户什么也看不到（[openai/codex#60158](https://github.com/openai/codex/issues/60158)）。没有字段的表单在完全放行时会被自动接受。
- 自动回答的快慢：本机 1–39 毫秒，别人报告过 400、550、620–1,080 毫秒；人最快 1.8 秒。取 1.5 秒。`decline` 和 `cancel` 都可能是自动的，只看名字分不出。
- 表单加令牌的组合别家也用：longbridge（两步口令）、epimethian、zscaler（令牌）；supabase 在客户端弹不出时照样执行，filesystem 直接拒绝。
- 拒绝时要说清“问过了、问的什么、结果怎样”，不然 AI 当成无缘无故的失败（[supabase/mcp#457](https://github.com/supabase/mcp/issues/457)）。

**放到手上、存姿势预设**（第 104 项，还没做）

- 实测：`parent.addNodeChild(node, true)` 保持世界位置，返回 0；从一只手的骨头直接换到另一只手也行，一步撤销、重做都对；挂到自己或下级返回 96。
- 姿势预设用 `DzPoseAssetFilter`，`NodeNames` 写法不对时返回 0 却存出空文件，所以要读回来数条数（bluemoonfoundry/daz-mcp-server 的文档也记了这个坑；98 是没有指明节点，528 是空路径）。只存一帧要 `SaveCurFrame`，形变归在骨架那一项下。
- 用户常要的还有“道具加握姿”一起存的穿戴预设（`DzWearablesAssetFilter`，`NodeNames` 用显示名称，要唯一），留作以后的一步。
- 顺带：`dbmcp_tools.dsa` 里渲染收尾的 `quiet()` 挪到 `finally` 的最后（怀疑，没有实测出问题）。
