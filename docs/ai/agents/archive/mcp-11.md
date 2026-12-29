# mcp 第 11 项：长调用不卡 60 秒

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：长调用：超过 50 秒转后台，`wait_for_job` 取结果，进度通知；渲染最长 1 小时。
- 规则（当时的 `protocol/SPEC.md`）：S17
- 验收记录：`blender-runs/item11-20261207-093729`、`daz-runs/item11-20261207-094115.json`

## 11. 长调用不卡 60 秒（已确认，2026-12-07 完成）

- 现状：两边的 `render_image` 最多渲 40 秒。服务器最多等回执 55 秒，超时就报错，之后到的结果会被丢掉。
- 调研结论：Claude Code 能等很久，Codex、dsh、Cursor CLI 默认都是 60 秒。进度通知只有 Claude Code 和 Cursor IDE 认。四个客户端都能用的只有“先开始、再取结果”。
- 做法：
  - 转后台：服务器等回执超过 50 秒时不再报错，而是先返回一个正常结果 `{"status": "running", "job": "<id>", ...}`，写明怎么取结果。
    - 服务器在后台接着等。拿到回执后先留着（图片文件留在信箱的结果文件夹里），取走后删掉；没人取的，完成后 30 分钟删掉。
    - 所有经信箱的工具都这样，不只渲染。
  - `wait_for_job`：两边各加一个服务器工具，按 `job` 最多等 50 秒。拿到了就返回和直接调用相同的结果，图片也在；还没完就再回 `running`；`job` 不认识、过期或已取走时说清楚。
  - 渲染时长：`render_image` 的 `max_seconds` 上限从 40 提到 3600，默认 20 不变。请求的截止时间按 `max_seconds` 加启动余量计算。
  - 进度通知：调用带 `progressToken` 时，服务器每 5 秒发一次 `notifications/progress`，内容是已等的秒数；渲染时总数是 `max_seconds`。
  - 规格：规则写进 `protocol/SPEC.md`，每条都有测试。
- 不做的：
  - MCP tasks 扩展：只有 Claude Code 支持，协议 2027 年可能把它放回核心，到时再看。
  - 转后台以后的取消：渲染到 `max_seconds` 会自己停；转后台之前的取消照旧有效。
- 验收：
  - 本地（假应用端回得慢）：
    - 第一次调用在约 50 秒时返回 `running`，`wait_for_job` 拿到的内容和直接调用的逐字相同。
    - 只有带 `progressToken` 的调用才发进度通知。
    - `job` 不认识、过期或已取走时被拒绝。
    - 负向对照：去掉转后台后测试变红。
  - Blender 5.2、5.3（临时配置）：Cycles 渲染约 90 秒。
    - 第一次调用返回 `running`，之后 `wait_for_job` 拿到的预览和文件一致。
    - 渲染期间 presence 照常更新并标为忙，别的调用报“正忙”；渲染设置照旧还原。
  - DAZ 独立实例：Iray 渲染约 90 秒，要求同 Blender。DAZ 端的工具脚本本来不限 `max_seconds`，所以用已装的 0.2.0 插件，不用重装。
  - Claude Code：用 `claude -p` 和临时配置，让它真跑一次约 90 秒的 Blender 渲染，看它会不会接着调 `wait_for_job` 拿到结果。会用掉少量额度。
- 代价：服务器和 Blender 扩展要改。
- 进展（2026-12-07，完成）：
  - 实现：规则 S17（`protocol/SPEC.md`）。几处实现细节和上面的写法不同：
    - `wait_for_job` 每次最多等 45 秒（上面写 50 秒）：它自己也要在 60 秒内返回，留出余量。
    - 结果读进服务器内存，信箱里不留文件（上面写图片留在结果文件夹）；取一次就删，完成后 30 分钟过期，最多留 50 个，服务器退出即丢。
    - 进度通知的 `message` 写已运行秒数和渲染时限，不带 `total`：渲染加上启动和存盘常超过 `max_seconds`，带了会超过 100%。
    - 请求截止时间：`render_image` 按 3600 + 300 秒，其他工具 600 秒。
  - 顺带修的两处：
    - 信箱清扫期限从 1 小时改为 2 小时：渲染的截止时间 3900 秒超过 1 小时，渲染途中请求会被清掉。加了测试：所有截止时间都短于清扫期限。
    - 转后台的调用，请求 id 被新调用复用时，旧 job 结束不再删掉新调用的取消登记（测试，负向对照变红）。
  - 本地：`tests/test_server.py` 的 `test_long_calls`；负向对照（转后台改成空操作）变红；`python -I tools/check.py` 三个 Python 各 124 项全过。
  - Blender 5.2.5、5.3.0（`tests/blender/accept_item11.py`，记录 `work/blender-runs/item11-20261207-093729`）27 项全过：
    - 50.0 秒回 `running`，期间别的调用立即报“正忙”。
    - 第一次 `wait_for_job`（等 20 秒）再回 `running`，第二次拿到结果；预览和文件尺寸一致。
    - Cycles 实际 91.1 / 90.7 秒；presence 心跳最大间隔 5.2 秒，一直标为忙；渲染设置复原；进度通知 9 条，逐条递增。
    - 第一次跑时 90 秒的渲染在第一次 `wait_for_job`（45 秒）里就完成了，没测到“再回 running”，于是改成第一次只等 20 秒后重跑。
  - DAZ 独立实例 McItem11（已装的 0.2.0 插件，`tests/daz/accept_item11.py`，记录 `work/daz-runs/item11-20261207-094115.json`）21 项全过：
    - G9，1920×1080，Iray 实际 93.2 秒；预览 1024×576。
    - 为了让 Iray 只按时限停，测试把这个实例的 Max Samples 调到 25000（它的上限），关掉 Rendering Quality。实例用完已删，真实配置未变。
  - Claude Code（`tests/blender/claude_item11.py`，记录 `work/blender-runs/claude-item11-20261207-094606`）8 项全过：
    - 提示词没提 `wait_for_job`；它拿到 `running` 后自己调了一次就拿到结果，回答给出文件和 96.4 秒。
    - 花费约 $0.11。`claude -p` 在 `~/.claude/projects` 下留了一个这次临时目录的会话记录文件夹。
