# mcp 第 20 项：Codex 共用服务器进程

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Codex 共用服务器进程：实现 `codex/connection-lease`，`use_instance` 的选择、任务和确认令牌按租约分开；Codex 升到 0.174.0 实测。
- 规则（当时的 `protocol/SPEC.md`）：S19
- 验收记录：`test_connection_leases`；`codex exec` 实测（见历史）

## 20. Codex 共用服务器进程（调研新发现，用户选了做）

- 现状：
  - Codex 0.173.0（12-02）起默认让多个对话共用一个服务器进程，前提是服务器协商到协议 2026-07-28，本服务器就是。已核对 Codex 源码 `connection_pool.rs`；它的 `mcp_2026_07_28` 开关虽然默认关，共享打开时会先用 `server/discover` 探测新版（它自己的共享测试就是这样配的，调研第二十节）。
  - 调用本来就各开线程，互不阻塞；确认令牌已经绑定了参数和实例。
  - 问题出在 `use_instance`：选定的实例存在进程里，A 对话选了实例 1，B 对话也会用实例 1。只开着一个 DAZ 和一个 Blender 时没有影响。
  - 本机的 Codex 是 0.160.0，还没有这个行为。
- 做法（推荐）：实现 Codex 的 `codex/connection-lease` 扩展。
  - 服务器声明这个能力后，Codex 对每个对话发 `codex/connection/open`、`release`，调用的 `_meta` 带租约。
  - 服务器按租约分开记选定的实例；`wait_for_job` 的任务也只给同一个租约取。
  - 不带租约的客户端行为不变。
- 租约的格式（2026-12-07 读 Codex 源码 `codex-mcp/src/connection_pool.rs` 和测试服务器 `rmcp-client/src/bin/test_stdio_server.rs`）：
  - 服务器在能力的 `extensions` 里放 `"codex/connection-lease": {}`；Codex 自己也在客户端能力的 `extensions` 里声明它，没声明时测试服务器对这两个方法回 METHOD_NOT_FOUND。
  - `codex/connection/open`、`codex/connection/release` 的参数都是 `{"leaseId": "<uuid>"}`，回 `{}`；缺 `leaseId` 回参数错误。Codex 等 5 秒，open 超时就把这个连接移出共享池。release 前 Codex 先取消这个租约还没完成的请求。
  - 工具调用和资源读取的 `_meta` 带 `"codex/connectionLease": "<uuid>"`；`tools/list` 这类目录请求不带。
- 进展（2026-12-08，本地部分完成）：
  - 实现：规则 S19（`protocol/SPEC.md`，S11 指过去）。`server/discover` 的能力加 `extensions: {"codex/connection-lease": {}}`（`initialize` 的不加：Codex 只共用 2026-07-28 的连接）；服务器认 `codex/connection/open`、`release`，回 `{}`；调用的 `_meta` 带租约时，`use_instance` 的选择、`list_instances` 的“正在用”、`wait_for_job` 的任务、确认令牌都按租约分开；没有租约的照旧用进程级的那一份。租约记在线程本地变量里：同步的服务器工具在收到调用时设，后台工作线程开始时设。释放租约时清掉它的选择、任务和令牌；最多记 200 个租约。
  - 测试：`tests/test_server.py` 新增 `test_connection_leases`：两个假 DAZ（各报自己的 pid），两个租约各选一个，互不串；没有租约的调用不受影响；别的租约拿令牌确认被拒；别的租约和没有租约的调用都取不到这个租约的任务；释放后这个租约的选择没了、另一个还在；缺 `leaseId` 回参数错误。`test_discover` 的期望加上扩展。负向对照 5 处（选择不按租约、任务不核对、令牌不核对、发现结果不声明、释放不清）各自让测试变红。`python -I tools/check.py` 三个 Python 各 143 项通过（1 项跳过）。
  - 没实测：本机 Codex 是 0.160.0（npm 上最新稳定版 0.174.0），还不会共用进程。要不要升级再用真的 Codex 试，问用户。
  - 实测（2026-12-08，用户在对话里选“升级并实测”）：`npm install -g @openai/codex@0.174.0`（0.160.0 → 0.174.0）。`codex exec` 在临时文件夹里运行，用 `-c` 临时登记一个服务器（不改 `config.toml`；这次运行里用 `-c mcp_servers.daz.enabled=false`、`blender` 同样关掉真实登记），服务器前面套一个只转发、记日志的代理，信箱用临时文件夹，起两个假 DAZ（`tests/fakeapp.py`，pid 46868、38200）。
    让它列出实例、选 pid 小的、再查信息：它选了 38200，`get_app_info` 回的也是 38200（约 4.5 万 token）。日志：`server/discover` 协商 2026-07-28，客户端能力里声明了 `codex/connection-lease`，服务器回的能力里有它；Codex 接着发 `codex/connection/open`（UUID 租约号），三次 `tools/call` 的 `_meta` 都带这个租约号。退出时没有发 `release`（进程直接结束），由 200 个租约的上限兜底。
    和写法的出入：连的是假 DAZ，不是 Blender（租约只在服务器里处理，和连哪个程序无关）；“两个对话互不串”没在真 Codex 里造出来（要同一个 Codex 进程里开两个对话），由 `test_connection_leases` 覆盖。
- 没选的：
  - 每个工具加可选的 `pid` 参数：Blender 的工具说明已用到 21,990 / 22,000 字符，放不下。
  - 只在《安装与使用》里写明：用多个 Codex 对话操作不同实例时，设 `mcp_connection_sharing = false`。
- 验收：
  - 本地：按 Codex 源码模拟两个租约，各自选不同实例，互不串；没有租约时行为不变；负向对照（按进程记选择时测试变红）。
  - 实测：要本机 Codex 0.173 以上。升级 Codex 是改用户的环境，要用户同意；不升级就只做本地测试，在进展里写明没实测。
  - 规则写进 `protocol/SPEC.md`，每条有测试。
