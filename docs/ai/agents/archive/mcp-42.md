# mcp 第 42 项：Blender 扩展的信箱模块改成 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Blender 扩展的信箱改成 PyO3 的 `mailbox.pyd`：工作区加 `mailbox`（`dbmcp-mailbox`）、`pyd` 两个 crate，删掉 `mailbox.py`、`records.py`、`fakeapp.py` 和它们的测试；载不进时分三种说明，扩展更新后不重启时报要重启（`9350143`、`e7dda2b`）。
- 验收记录：`blender-runs/item3-20261217-090151`、`item4b-20261217-090304`

## 42. Blender 扩展的信箱模块改成 Rust

- 范围：扩展带的 `src/dbmcp/mailbox.py`、`records.py`（约 710 行）改成 Rust 的 Python 扩展模块（`.pyd`），和服务器共用信箱、记录的 Rust 代码（工作区里一个库 crate）。`pyrun.py` 执行用户的 Python，留着。同一次改动里删掉两个 Python 模块，`test_mailbox`、`test_records` 改成 Rust 测试加经 `.pyd` 的少量测试，`fakeapp.py` 和打包改用 `.pyd`。
- 做法（调研第二十四节）：`.pyd` 直接放在扩展包里，manifest 写 `platforms = ["windows-x64"]`（不用 wheel；`--split-platforms` 只按平台筛 wheel，别的文件都进包）；按稳定 ABI 编（`abi3-py313`，Blender 5.2、5.3 都带 `python3.dll`，以后 Blender 换 Python 小版本也能用）。扩展的 `.py` 和 `.pyd` 互查版本：Windows 上载入的 `.pyd` 卸不掉，更新扩展后旧的留在内存里到 Blender 重启（Blender 自己会先改名、下次启动再删），版本不符时说明要重启 Blender。传进传出都是 UTF-8 字符串或字节，接口只有几个函数。
- 代价：`.pyd` 没签名，开着智能应用控制时 Blender 载不进来（调研：智能应用控制拦的是被载入的模块，宿主签了名也拦；现在纯 Python 的 Blender 端不受影响，本机智能应用控制关着、测不到）：扩展载不进 `.pyd` 时清楚报错，自检报 ✗ 和修法，写进已知问题。扩展变成只给 Windows x64 的平台包。
- 用 PyO3（用户 2026-12-16 选“用 PyO3 0.30.1”，推荐的是手写稳定接口）：只有编 `.pyd` 的 crate 依赖 PyO3 和它带的 crate，`dbmcp.exe` 仍只用三个 crate（`cargo tree` 核对）；开工时先查 PyO3 当前稳定版；`THIRD-PARTY-NOTICES.md` 的 crate 表随 `.pyd` 补上。
- 验收：`cargo xtask check` 全过；Blender 5.2.6、5.3.1 里扩展照常监听，第 3、4b 项实测重跑；更新扩展（新 `.pyd`）不重启时报出要重启；负向对照：信箱规则改坏一处，Rust 测试和 Blender 实测都报出。
- 2026-12-17 加（2026-12-17 确认；用户在对话里选“并进第 37、42 项”）：信箱变成 Rust 以后，假 DAZ/Blender `tests/fakeapp.py`（96 行）也改成 Rust 的测试程序（直接用那个库 crate），同一次改动里删掉；经 `.pyd` 的那几个测试照旧在 Blender 自带的 Python 上跑。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：照 rust-blender-mcp 的做法（`.pyd` 和 `__init__.py` 放一起，`importlib.import_module(".<name>", __package__)`）；后台模式（`bpy.app.background`）不载入 `.pyd`，因为安装程序和自检都开后台 Blender，载入了会让覆盖安装留下被挪开的旧文件，`--command dbmcp` 的无头监听例外（它要用信箱）；`unregister` 停掉 Rust 那边的线程（关掉再启用扩展会再执行模块，但 DLL 和静态数据还在）；和 Ferry 第 29 项的 wheel 各带一份 PyO3，两边只传 str、bytes、dict。
- 2026-12-17 完成：
  - 做了什么：
    - 工作区加两个成员：`mailbox`（库 crate `dbmcp-mailbox`：`records.rs`、`mailbox.rs`、`text.rs` 从 `rust/src` 挪来，新写监听端 `listener.rs`，工具运行时由它的线程写心跳）和 `pyd`（`dbmcp-pyd`，PyO3 0.30.1，`abi3-py313`，编出 `mailbox.pyd`）。`dbmcp.exe` 改用这个库，`cargo tree -p dbmcp` 里没有 PyO3，外部 crate 仍是 `serde_json`、`flate2`、`windows-sys` 和它们的依赖。
    - 删掉 `src/dbmcp/mailbox.py`、`records.py`、`tests/fakeapp.py`、`test_mailbox.py`、`test_records.py`：前两个测试文件的用例改写进 `listener.rs`、`records.rs`（mailbox crate 共 46 个测试）；要经 `.pyd` 才测得到的写成 `tests/test_pyd.py`（9 个：工具的结果和异常、值的转换、忙碌原因、Python 占着时的心跳、构建核对、从 `test_mailbox` 挪来的 `listen.busy()`）。
      假应用改成 `cargo xtask fakeapp`，`claude-code-check`、`codex-lease-check` 改用它；Python 黑盒测试的假工具挪进 `tests/_support.py`，第 37 项再改。
    - `src/dbmcp/__init__.py` 留下 `ToolError`、`text`、`image` 和载入函数 `load_mailbox()`。`.pyd` 在开始监听时才载入，后台 Blender 只有 `--command dbmcp` 会载入。载不进时分三种说明（被 Windows 拦下、缺文件、要重启 Blender）；载入的构建和扩展里的 `mailbox.build` 不符时也说要重启。原因显示在侧栏 MCP 页，带中文翻译。
    - `build-blender-ext` 编 release 版 `.pyd`（`--debug` 给测试用），写 `mailbox.build`（版本加源码 SHA-256 的前 16 位）；manifest 加 `platforms = ["windows-x64"]`，zip 名不变。`check` 先编 debug 版放到 `src/dbmcp/mailbox.pyd`（git 忽略），已被载入的旧文件先改名挪开。
    - 自检：Blender 扩展的 `mailbox.pyd` 有代码完整性事件 3077 时报 ✗ 和修法（沿用第 29b 项的检查）；“智能应用控制开着”的提示也提到 `mailbox.pyd`。
    - `THIRD-PARTY-NOTICES.md` 补上 `.pyd` 带进来的 13 个 crate（PyO3 的宏和构建脚本用的 crate 也列上）。`release.rs` 从 `dbmcp`、`dbmcp-pyd` 两处起算 crate；许可里用 AND 另加许可的（`unicode-ident` 的 `AND Unicode-3.0`），那份许可文本一起附上。
    - 文档：AGENTS.md（命令表，信箱和 `.pyd` 的规则）、SPEC（参考实现）、《安装与使用》（智能应用控制；在开着的 Blender 里直接更新扩展要重启）。
  - 和规划的出入（交付时报告）：
    - 接口不止“几个函数”：`.pyd` 有 `Listener`、`Call` 两个类，还有服务器那端的 `send`、`wait`、`listeners` 等十几个函数，传的是 str、bytes、dict。服务器那端的函数是给还没改成 Rust 的 Python 黑盒测试和 DAZ 实测驱动用的，第 37 项以后能删多少到时再看。
    - 更新日志没改：发布的事暂停中，已知问题只写进《安装与使用》。
    - 对照会话 `session-daz.txt` 重录了一行：工具返回非法结果时，报错里的值改为按 JSON 加引号（`"../outside.png"`，原来是 Python 的 `'../outside.png'`），和服务器其余报错的写法一致。
    - DAZ 插件 `DbmcpMailbox.h`、`DbmcpMailboxTest.cpp` 的注释还提着 `mailbox.py`、`test_mailbox.py`、`records.py`：改 `daz/plugin` 下的文件会让装着的 DLL 算作过期，留到第 43 项替换信箱核心时一起改。
  - 验收：
    - `cargo xtask check` 通过：Rust 测试 dbmcp 50 个、mailbox 46 个、xtask 42 个；Python 3.15.3 和 Blender 5.2、5.3 的 Python 3.13.13 各 168 个（原来 195 个：删掉 `test_mailbox` 26 个、`test_records` 9 个、`test_spec_sync` 的表格对照 1 个，加 `test_pyd` 9 个）。
    - 第 3 项实测 55 项、第 4b 项实测 102 项全过（Blender 5.2.6、5.3.1，窗口和后台模式；`blender-runs/item3-20261217-090151`、`item4b-20261217-090304`）。
    - 不重启更新：在后台 Blender 5.2、5.3 里先装 A 并监听，再原地装构建不同的 B（另编的 `.pyd`）。Blender 装上了 B 的文件；旧的监听停了，在场文件也删了；重新导入拿到的还是内存里 A 的模块（构建 `7c6e0b84…`），扩展不监听，报“Restart Blender to finish updating DazBlenderMCP”。
    - `build-blender-ext --zip`：Blender 5.3 的 `extension validate`、`build` 通过，zip 名仍是 `dazblender_mcp-0.2.0.zip`。
    - 负向对照：
      - 心跳不写（规则 B2）：Rust 测试 2 个失败；第 4b 项窗口模式（5.3）的“渲染期间在场文件保持新”失败（间隔 8.51 s），其余 48 项通过。
      - 关掉自检的新检查，新加的测试失败；`THIRD-PARTY-NOTICES.md` 没补时，`the_notices_list_the_crates_in_the_exe` 列出缺的 13 个 crate。
    - 没测：智能应用控制拦 `.pyd`（本机关着），自检这项只用样例事件测过。
