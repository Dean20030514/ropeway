# mcp 第 30 项：服务器和安装程序改写成 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：服务器和安装程序改写成 Rust 的 `dbmcp.exe`：30.1 服务器（`d5e5d5a`），30.2 安装程序和照 `tomllib` 手写的 TOML 解析（`9ce4977`），30.3 发布包直接调 exe、删掉 Python 版（`add0a98`），30.4 工具定义以 `protocol/tools-<app>.json` 为源（`c48faf7`）。两段固定会话和 Python 版逐字节相同（`tests/golden/session-<app>.txt`）。
- 规则（当时的 `protocol/SPEC.md`）：S1
- 验收记录：`accept_item6.py` 50 项、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器、`tools/codex_lease_check.py`（见历史）

## 30. 服务器和安装程序改写成 Rust（单独一次改动）

- 来由：全局约定“编程语言”（2026-12-09）要求能用 Rust 就用 Rust，每轮开工列出重构候选；用户 12-10 选“排进规划，单独做”。这和 AGENTS.md 的人类裁决（2026-12-05）“MCP 服务器只用 Python 标准库”冲突：用户 12-10 确认了本规划，新裁决记进 AGENTS.md，规则和命令随 30.3 改。
- 范围：
  - 改写：服务器（`server.py`、`catalog.py`、`content.py`、入口，和服务器用到的 `mailbox.py`、`records.py` 那一半，约 2,100 行 Python）和安装程序（`installer.py`、两个入口，约 1,100 行），合成一个程序 `dbmcp.exe`：`dbmcp serve --app daz|blender`、`dbmcp install|uninstall|status`。
  - 不改：Blender 扩展（Blender 只认 Python），它用的 `records.py`、`mailbox.py`、`pyrun.py` 留一份 Python；DAZ 工具脚本（DAZ Script）；DAZ 插件（C++，DS6 SDK 和 Qt）。信箱规则于是有 Python、C++、Rust 三份实现，靠规格和测试保持一致。
  - 发布包和 `install.cmd`、`status.cmd`、`uninstall.cmd` 直接调 `dbmcp.exe`，不再找 Python；各客户端的登记改成 exe 的绝对路径。用户不必装 Python；只用 DAZ、没装 Blender 也没装 Python 的用户也能装。
- 做法：
  - Rust 1.100.1，edition 2024；外部 crate 只用 `serde_json`、读 `.duf` 的 `flate2`、读注册表和提权的 `windows-sys`（用户 12-10 选），都用当前最新稳定版。不用 MCP SDK：两代协议照现在的规格手写。
  - 分三步，每步单独提交：30.1 服务器，现有经 stdio 的黑盒测试（`test_stdio`、`test_server`、`test_send`、`test_tool_definitions` 等）改成对着 exe 跑；直接导入 Python 内部函数的测试改成黑盒测试或 Rust 单元测试，每条规则仍有点名它的测试（`test_spec_sync` 也扫 Rust 测试）。30.2 安装程序，`test_installer` 改成经命令行驱动。30.3 打包、文档、删掉被替换的 Python 代码。
  - `tools/check.py` 加 `cargo test -j 4` 和构建；`cargo build -j 4`。
- 验收：
  - `tools/list`、`server/discover` 和每个工具的回复和 Python 版逐字相同（对照脚本两边各跑一遍现有测试用例）；现有测试全过，不删测试、不改断言（改的只是启动方式）。
  - 实测：`accept_item6.py`（安装、`status.cmd`），第 12 项（两边送一次）在 5.2.5、5.3.1 上，`claude_code_check.ps1` 两个服务器各一次，Codex 共用进程的租约测试。
  - 已知问题加一条：`dbmcp.exe` 没签名，和 DAZ 插件一样可能被智能应用控制拦，也可能被杀毒软件误报。
- 代价：重写约 3,200 行 Python（估计 Rust 4,500–6,000 行）和相关测试的启动方式，信箱规则多一份实现；移植期间（估计几天）不加新功能。
- 进展（2026-12-11，30.1 服务器完成）：
  - `rust/`：`dbmcp.exe serve --app daz|blender [--mailbox]`（`serve` 可省），模块 `pyjson`（照 Python 的 `json.dumps`、`repr`、`%g` 写数字和字符串）、`records`、`mailbox`（服务器那一半）、`catalog`、`content`、`server`、`main`，约 3,500 行（含单元测试）；crate 只用 `serde_json`（`preserve_order`）和 `flate2`，`windows-sys` 随 30.2 加。工具定义由 `tools/export_catalog.py` 从 `catalog.py` 写成 `protocol/tools-<app>.json`，exe 编进去；`test_tool_definitions` 查两者一致。
  - 测试：设 `DBMCP_EXE` 时 `test_server`、`test_send`、`test_stdio`、`test_parity` 对 exe 跑（`tests/exe_server.py` 代理；Python 服务器上直接改的属性经隐藏的 `--test-hooks` / `dbmcp/test` 设）；不设时照旧测 Python 版，`tools/check.py` 两种都跑，另跑 `cargo build`、`cargo test`。Rust 单元测试 17 项，其中 `records_match_the_spec` 直接读 `SPEC.md` 的记录表比对；`test_spec_sync` 也扫 Rust 的测试模块。
  - 逐字对照：没有逐个用例两边对比，改成两段固定会话（`tests/parity_session.py`：DAZ 78 步、Blender 9 步，覆盖错误输入、三代协议、`tools/list`、参数检查的各种报错、无实例和多实例、忙碌弹窗、预览令牌、长文截断、图片、发送两步、租约、内容搜索），Python 版录成 `tests/golden/session-<app>.txt`，exe 逐字节相同；三个 Python（3.15、Blender 5.2/5.3 的 3.13）下 Python 版也和录的相同。负向对照：exe 里改一条报错的一个字，对照报出那一行。时间相关的回复（进度通知、转后台任务、无人认领、取消）不在会话里，由 `test_server` 在两种模式下查行为。
  - 和 Python 版的有意差异：没找到程序时提示的自检命令写 exe 自己（`"<dbmcp.exe>" status`）；`status` 子命令 30.2 才有，在那之前这句提示不可用（exe 还没装到任何地方）。
  - 测试的改动（只在 exe 模式分支，Python 模式的断言不变）：`test_server` 的内部错误改用 `fail_next` 钩子触发（原来 mock `catalog.public`），自检提示按上一条的写法匹配；`test_stdio` 的 fd 1 防护测试在 exe 模式跳过（Python 专有）；`test_send` 的“两次请求相同”不再比 `sender_pid`，改成逐个断言每个请求的 `sender_pid` 是发出它的服务器进程（比原来严）。
  - 留给 30.2 / 30.3：内容目录里的目录联接（junction）Python 会走进去，Rust 当链接跳过，要用 `windows-sys` 读重解析标签后改成一样；应用回复里的 `NaN`/`Infinity` 和超出 64 位的整数 Python 能解析、Rust 不能（只影响预览、发送两步、内容搜索这些服务器要重写回复的地方）。
- 进展（2026-12-11，30.2 安装程序完成）：
  - `dbmcp install|uninstall|status`、`dbmcp --version`：`installer.rs` 照 `installer.py` 移植（选项相同，另有只在 `--home` 下可用的隐藏测试选项 `--test-running`、`--test-blender-state`、`--test-sac`），`win.rs` 包 `windows-sys` 的注册表、UAC 提权、进程列表、控制台判断、8.3 短路径、本地时间和重解析标签。
  - TOML：Codex 的 `config.toml` 改完要能解析且只差我们那两项，Python 版靠 `tomllib`。三个 crate 里没有 TOML 解析器，加 crate 算偏离，于是照 Python 3.15 `tomllib`（TOML 1.1）手写了 `toml.rs`；`tests/test_toml_cases.py` 的约 90 段 TOML（Codex 配置、各种键、字符串、数字、日期、表数组和大量报错）由 `tomllib` 录成 `tests/toml_cases.json`，Rust 单元测试逐条比对值和报错位置。
  - 因为服务器变成了 exe，安装程序有四处和 Python 版不同：各客户端登记 `dbmcp.exe` 的绝对路径（Cursor 遇到带空格的路径用 8.3 短路径）；AI 客户端正开着、`dbmcp.exe` 删不掉时改名让开（`dbmcp-old-*.exe`，下次安装时删），卸载时移到临时文件夹（`dbmcp-removed-*.exe`），12-11 实测运行中的 exe 删不掉、能改名；自检运行装好的 exe 一次读版本，并和发布包里的逐字节比；认得 0.2.0 装的 Python 版（服务器文件夹和登记），自检报“旧版（Python）”，安装时替换掉。Python 相关的自检项（Python 版本、找不到 Python）去掉了。
  - 测试：Rust 单元测试共 45 项（安装部分移植了 `TestCodex`、`TestCursor`、`TestDsh`、防护、提权失败、找 Blender、注册表解析）；新的 `tests/test_installer_exe.py`（12 项，`tools/check.py` 的 exe 测试清单里）从命令行驱动 exe：完整安装和卸载、替换旧 Python 版、运行中的 exe、解析不了的文件、防护、自检的 17 种问题和 6 种提示。Claude Code 用 PATH 上的 `claude.cmd` 替身，验证 JSON 参数经 cmd.exe 原样到达。`test_installer.py` 测的是 Python 安装程序，留到 30.3 删 Python 代码时一起删。
  - 顺带修了 30.1：`serde_json` 默认读数字会差最后一位（`6.626e-34` 读成 `6.626000000000001e-34`），开 `float_roundtrip`；对照会话加了这个数和浮点数的边界值，重录 `session-daz.txt`（负向对照：关掉这个特性对照失败）。内容搜索改成和 `os.walk` 一样走进目录联接（单元测试，负向对照过）。
  - 留给 30.3：`NaN`/`Infinity` 和超出 64 位的整数（同上）；`accept_item6.py` 和真实安装还是 Python 版的流程，随打包一起改。
- 进展（2026-12-11，30.3 打包、文档、删掉 Python 版）：
  - 发布包：`dbmcp.exe` 放在包的根目录，`install.cmd`、`status.cmd`、`uninstall.cmd` 直接调它；包里没有它时说明原因（可能被杀毒软件或智能应用控制删掉）并退出 2。`packaging/install.py` 删掉。
    `tools/build_release.py` 先 `cargo build --release -j 4`，核对 `rust/Cargo.toml` 的版本，生成 `THIRD-PARTY-LICENSES.txt`（Rust 标准库和编进 exe 的 18 个 crate 的许可全文，从各 crate 的源码读，提供 MIT 的按 MIT 分发），并核对 `THIRD-PARTY-NOTICES.md` 的 crate 表和编进 exe 的一致（`test_release` 也查，负向对照是一组多一个、少一个的假数据）。
  - 删掉：`src/dbmcp/server.py`、`content.py`、`installer.py`、`src/dbmcp_server.py`、`src/dbmcp_install.py`、`tests/noisy_server.py`。`catalog.py` 留着：它是 exe 编进去的工具定义的来源（`tools/export_catalog.py`），删不删在第 30 项收尾时问。内容搜索的种类表从 `content.py` 挪进 `catalog.py`（`CONTENT_KINDS`），Rust 单元测试查它和 `content.rs` 的 `KINDS` 一致。
  - 测试：全部对着 exe 跑（`DBMCP_EXE`，默认 `build/rust/debug/dbmcp.exe`）；`tools/check.py` 先编 exe、跑 Rust 单元测试，再在三个 Python 下跑全部测试，不再有“Python 版”一轮。删掉或换掉的测试：Python 服务器的 fd 1 防护测试（防护随 Python 版一起没了，SPEC S1 改成 exe 只从一处写标准输出）；`test_content.py` 的 4 项移植成 Rust 单元测试，照旧点名规则 S15、S20；Python 安装程序的 `test_installer.py` 由 30.2 的 exe 测试（改名为 `test_installer.py`）和 Rust 单元测试取代。`parity_session.py --record` 改成从 exe 录，只在有意改动回复时用。
  - `accept_item6.py` 改成装 exe：“Python 太旧被拒”换成“发布包里没有 dbmcp.exe”，`--python` 去掉，登记查 `dbmcp.exe serve --app <app>`（按文件比，Cursor 拿到的是 8.3 短路径）；`check_item6_daz.py`、`claude_code_check.ps1`、`claude_item11.py`、`mcp_client.py` 改成启动 exe。
  - 文档：AGENTS.md 的命令和相关规则，SPEC（服务器启动命令、S1、内容种类表的位置），README，《安装与使用》（去掉 Python 要求、`--python` 和“用哪个 Python”，手动登记写 exe，已知问题加上 exe 没签名），更新日志（记在 0.3.0 下；Rust 版进哪个版本收尾时问），THIRD-PARTY-NOTICES。
  - 实测验收（2026-12-11，都对着 exe）：
    - `claude_code_check.ps1`：`-App daz`、`-App blender` 各一次，Claude Code 经临时配置调到假程序，exit 0。
    - 第 12 项（`accept_item12.py`，Ferry 用 `db27837` 的 `git archive` 快照，它的工作区有别的会话没提交的改动）：Blender 5.3.1、5.2.5 各一次，两边互送都过（各 33 项），exit 0。
    - 第 6 项（`accept_item6.py`，发布包按 `build_release.py` 的步骤生成到 `work/release-30.3/`，没覆盖 `release/` 里 12-07 的 0.2.0 包）：缺 exe 的包被拒、坏配置、测试模式防护、Blender 开着跳过；安装后四个客户端（dsh 两个配置档）都登记了 `dbmcp.exe serve --app <app>`，`claude mcp list` 连上，`status.cmd` 没发现问题；每个登记的命令都连到 Blender 5.2、5.3 和隔离的 DAZ；DAZ 开着时跳过插件；卸载后各文件回到原样；用户的真实配置前后不变。50 项全过，exit 0。
    - Codex 共用进程的租约（新加的 `tools/codex_lease_check.py`，12-08 那次没留脚本）：Codex 0.174.0 经 `server/discover` 拿到 `codex/connection-lease`，发 `codex/connection/open`，三次 `tools/call` 都带这个租约，选中 pid 小的假 DAZ，答案就是它，exit 0。
  - 已知差异，不修：应用回复里的 `NaN`、`Infinity` exe 读不了。只有 Blender 端会写出它们（DAZ 的 `JSON.stringify` 写成 null），也只影响服务器要读回复内容的地方：预览里有它时不发令牌，覆盖或删除就做不成，属于安全的失败；发送两步的第一步结果里有它时报“没有 manifest”。超出 64 位的整数读成浮点数，写回时会丢位数。Python 版能读，但它写出的 `NaN` 本来也不是合法的 JSON。

- 30.4（2026-12-11 加，用户选“删掉，改以 JSON 为源”，“已答复（2026-12-11）”U）：删 `src/dbmcp/catalog.py` 和 `tools/export_catalog.py`，工具定义和服务器说明以 `protocol/tools-<app>.json` 为源，直接改它（exe 编进去）。测试里用到的部分（取工具和说明、给测试造额外工具、参数检查、各个枚举常量）改由读这两个 JSON 的测试辅助模块提供，常量从 schema 的枚举里取；`test_tool_definitions` 的格式和预算检查改成查 JSON。
  - 验收：`tools/check.py` 全过；测试只换取定义的来源，不删、不放宽断言（只测 `catalog.py` 自身的测试随它删掉的，交付时列出）；对照会话逐字节不变。负向对照：改 JSON 里一个工具的说明，exe 的 `tools/list` 跟着变，对照会话报出那一行。
  - 进展（2026-12-11，完成）：
    - 删掉 `src/dbmcp/catalog.py`、`tools/export_catalog.py`。新的 `tests/tooldefs.py` 读两个 JSON，提供 `tools()`、`instructions()`、`public()`、`check_arguments()`（参数检查的参照，`rust/src/catalog.rs` 照它写）、造额外工具的 `tool()` 和测试用到的常量；
      常量从 schema 里取（如 `MAX_KEYS` 是 `set_keyframes` 的 `frames.maxItems`），`STUDIO_LIGHTS`、`EXPORT_FORMATS` 从工具说明里取，说明改了格式就报错。删之前核对过：两边的工具、说明、`tool()`、`public()`、参数检查的结果和 24 个共有常量都相同。23 个测试和脚本改成导入它，断言没改。
    - 删掉的测试：`test_rust_catalog_is_the_python_one`（JSON 和 `catalog.py` 一致；没有 `catalog.py` 了）。新加：`test_files_keep_their_layout`（JSON 照 `json.dumps(indent=2)` 排版，重复的键也会被查出）、`test_definitions_have_the_servers_form`（每个定义都是 `tool()` 能造出的样子：annotations、`additionalProperties`、要确认的工具的 `confirm` 和 `_meta`、
      `_export` 指向本服务器的 app 工具；`set_modifiers` 按 B20 不带 `_meta`）、`test_form_check_sees_a_broken_definition`（负向对照：11 种手改各自都被报出）。`CONTENT_KINDS` 不要了：`rust/src/content.rs` 的测试直接拿 JSON 的枚举和 `KINDS` 比。
    - 验收：`tools/check.py` 退出码 0（Rust 50 项；Python 3.15.3、Blender 5.2、5.3 的 Python 3.13.13 各 176 项）。不在 unittest 里的 16 个实测脚本逐个导入通过（没跑实测）。负向对照：把 `get_app_info` 说明里的 connection 改成 link 后重编，`test_parity` 报出 `session-daz` 里的这一行，恢复重编后通过；在 `tools-blender.json` 里加一个重复的 `app` 键，排版检查报错。
    - `AGENTS.md`：命令表里“改 `catalog.py` 后导出”一行换成“直接改 JSON”；2026-12-10 的人类裁决补上 30.4。
