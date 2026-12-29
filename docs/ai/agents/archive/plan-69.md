# 第 69 项：一套信箱

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 69. 一套信箱（原第 57 项的信箱部分、mcp 第 43 项，2026-12-23 完成）

- 用户原话：“执行第 69 步，然后停止：一套信箱：信箱核心、规格、文件夹各合成一份，插件重编”。开工前问的四条在下面的“已答复（2026-12-23，第 69 项）”。
- 结果：
  - 规格：`spec\MAILBOX.md`，格式 `ropeway-mailbox` 0.1，规则 M1–M19。两份旧规格里的信箱部分删掉，只留指过去的一句。
  - 核心：`crates\mailbox`（`mcp\mailbox` 挪过来，加上传送用的 `import_package` 请求），`dbmcp.exe`、`mailbox.pyd`、`dbb_format.pyd`、xtask 都用它。两个插件用 `crates\mailbox-c`：同一个核心编成静态库，外面是 C 接口和一个 Qt 头文件。
  - 删掉的：mcp 的 C++ 核心 `DbmcpMailbox` 和测试，Ferry 的 `daz\plugin\mailbox`、`DbbMailbox.h` 和测试，`dbb-format` 里的信箱模块和它的样例检查（核心自己拒绝不合规格的消息）。
  - 文件夹：`%USERPROFILE%\.ropeway\mailbox`。AI 调用发到 `inbox/daz-<pid>`，传送的包发到 `inbox/daz`，互不抢。两个插件在同一个 DAZ 里各写一份在场记录，到第 70 项合成一份。
  - 变量：`ROPEWAY_MAILBOX`、`ROPEWAY_LISTEN`、`ROPEWAY_PRESENCE_LOG`。旧名都照认，新旧都设时用新的。
  - `ci.yml`：触发路径、包名、`ROPEWAY_BLENDER_ROOT` 一次改完，`xtask` 里认旧名的那一处删掉。
  - 发布工具：许可表的核对加上编进插件的 crate；信箱 crate 改了而插件没重编时，`build-release` 拒绝打包。
- 行为上的变化：
  - 交给 DAZ Script 的参数，键的顺序现在和客户端写的一样（以前按字母排）；
  - 工具的结果文件夹建不出来时，错误码是 `failed`，以前是 `internal`；
  - 在场记录的 `started` 是监听开始的时间，不是第一次写记录的时间；
  - 过期的请求和回复，每个监听启动时都会清（以前只有 mcp 的服务器清）；
  - Ferry 的 Python 模块 `dbb_format.mailbox` 换了接口（`PackageListener`），`schema.validate_mailbox_message` 和 `MAILBOX_*` 没有了，mcp 没用过它们；
  - DAZ 脚本的一句报错从 “is not a DazBlenderBridge mailbox message” 改成 “is not a mailbox message”（DAZ汉化 没有它的译文）。
- 检查：
  - 根目录 `cargo xtask check --require-blender`，退出码 0（Rust 943 个测试，其中信箱核心 76 个、C 接口 6 个；Python 63 × 3 和 31 × 3 个）。
  - Linux：`x86_64-unknown-linux-musl` 上类型检查没有警告；信箱的测试程序交叉编译后在 WSL 里跑，80 个全过。
  - `cargo xtask build-daz-plugin`（两边，带 SDK）退出码 0，Qt 测试全过。`dumpbin`：两个 DLL 都只导出原来的三个函数。大小：mcp 177,152 → 709,120 字节，Ferry 108,032 → 665,600 字节。
  - Blender 5.2、5.3：`test_link_synth.py`、`test_content_dirs_synth.py`、mcp 的 `accept blender 3`（63 项），退出码 0。
  - 隔离 DAZ，退出码都是 0：Ferry 的 `accept link`、`link-camera`、`link --plugin`（`link_g9`）、`link --quick`（`quick_action`）；mcp 的 `accept daz 2`（76 项）、`29d`（17 项），另加 `12`（33 项）和 `19`（81 项），这两项里两个插件和 Blender 同时用一个信箱。
  - 负向对照：认领标记不用独占创建，4 个认领测试变红；去掉 `catch_unwind`，测试进程直接结束。
- 实测发现并改掉的：`accept link` 放进去的“过期请求”原来设成两天前，新规则启动时就把超过 36 小时的清掉了，“没人认领它”因此测不到；改成 30 小时前。
- 真实环境：照用户选的“临时换真实的 DLL”，备份后把两个新 DLL 放进 `plugins`（`5E56C9E2`、`4D7186E7`），跑完换回原来的（`CAE1FCAD`、`29DED2AC`），哈希核对过。17:49 到 18:12，约 23 分钟：换回时的 UAC 第一回没有点成，第二回点成。事后核对：没有留下测试实例，真实的默认信箱没有被建出来。
- 跑不了的旧对照：`accept daz 24` 拿旧提交的工具脚本作对照，第 69 项之前的提交没有新信箱，现在会拒绝（退出码 2）。建议第 74 项时删掉它。

原来的范围和验收（从规划挪来）：

- 范围：
  - 一个只用标准库的信箱核心 crate（`crates\mailbox`），服务器、插件和 `.pyd` 都用它；
  - 两份规格里的信箱规则合成一份；
  - 一个信箱文件夹，传送和 AI 调用是其中的两类请求。
- 顺序：Ferry 第 32 项 2026-12-23 决定不做，本项不用再等它；和它有关的几条补充随它去掉（原文：`git show 36123b9:docs/ai/agents/plan.md`）。
- 名字：信箱文件夹和变量照第 66 项的表。
- 验收：
  - 两边的信箱测试全过；
  - 实测：mcp 第 2、29d 项，Ferry 的 `link_g9`、`quick_action`；
  - 旧文件夹里留下的东西怎么处理，写进第 72 项的迁移。
- 代价：要改两条裁决（见上）；插件要重编，装进真实 DAZ 照旧每次另问。

并进来的第 57 项信箱部分（从规划挪来）：

- sha256、zip、Windows 辅助、daz-run 四样 2026-12-18 做完，原文和进展在 `history.md`。信箱部分照第 69 项做，下面几条是它的输入：
  - 信箱规则不变，共用的代码按文件夹、格式版本参数化。原 mcp 第 43 项变成：mcp 的插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。
  - 能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 验收，mcp：第 2 项和第 29d 项（中止渲染）；新插件装进真实 DAZ 每次另问。
  - 验收，Ferry（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`；编好的 DLL 复制进 plugins（用户点 UAC）；然后 `cargo xtask accept link --plugin`、`cargo xtask accept link --quick --plugin` 和 12.1 的菜单项那一行。

并进来的 mcp 第 43 项（从规划挪来）：

- 范围：`DbmcpMailbox.cpp`/`.h`（约 480 行）和它的 C++ 测试（约 340 行）改由第 42 项那个 Rust 库编成静态库，经 C 接口链进插件；调 DS6 SDK 的 `DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 留 C++。删掉 C++ 实现和测试，`cargo xtask build-daz-plugin` 先编 Rust 库。
- 做法（调研第二十四节）：静态库只用 Rust 标准库（`windows-sys` 经 `raw-dylib` 链接，在静态库里怎么表现没定论），独占创建标记用标准库的 `create_new`；Rust 默认的动态运行库和插件、Qt 的 `/MD` 一致，不开 `+crt-static`；每个导出函数包 `catch_unwind` 返回错误码（Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，DAZ 没保存的改动就丢了）；系统库清单用 `rustc --print native-static-libs` 取，不写死；跨边界传 UTF-8 指针加长度，谁分配谁释放；CMake 用 `add_custom_command` 调 cargo（不加 Corrosion）。插件本来就没签名，被智能应用控制拦的风险不变。
- 代价：插件构建要同时跑 cargo 和 CMake；Rust 只链 release 版运行库，插件的 Debug 构建要另外处理；和 Ferry 的 `DbbMailbox` 不再是同一份代码，AGENTS.md“照 Bridge 的 `DbbMailbox` 同步”一条改成照规格同步。
- 验收：插件剩下的 C++ 测试和 Rust 测试全过；隔离 DAZ 里第 2 项验收和第 29d 项（中止渲染）重跑；新插件装进真实 DAZ 另问。
- 2026-12-17 记（读 Ferry 的规划）：Ferry 第 28 项同样要把它的 `DbbMailbox`（259 行）改成 Rust 静态库，开工前定 `cxx` 还是纯 `extern "C"`、CMake 怎样调 cargo、CRT 和 panic，并说会把本项目副本怎么跟写成文字问本项目会话。两边谁先开工，就把定下的做法告诉对方；代码仍各自一份（2026-12-05 裁决“各自一份，规则相同”）。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：静态库里带 raw-dylib 的导入能正常链接，只是不加 `/WHOLEARCHIVE`（第二十四节“没定论”的说法更正），所以静态库也可以用 `windows-sys`，按需要定；一个 DLL 只链一个 Rust 静态库（rust-lang/rust #143931）；系统库清单用 `--print native-static-libs` 取后去掉 `msvcrt` 和 `/defaultlib:msvcrt(d)`，运行库交给 C++ 目标（Drawpile、Corrosion 的做法）；纯 Rust 的静态库链进 Debug 构建多半没问题，插件现在只编 Release。

- 2026-12-17 晚记（读 Ferry 的规划和提交）：Ferry 先做完了它的第 28 项（`e075868`，没有偏离），定下的做法：
  - 纯 `extern "C"`，不用 `cxx`；只用 Rust 标准库，JSON 只写不读、自己写，DLL 里不加第三方 crate。
  - CMake 用 `add_custom_command`/`add_custom_target` 调 `cargo build --release`，不加 Corrosion；系统库清单配置时用 `rustc --print native-static-libs` 取，去掉 `msvcrt`；`/MD`，不开 `+crt-static`，不加 `/WHOLEARCHIVE`，一个 DLL 只链这一个 Rust 静态库。
  - 每个导出函数包 `catch_unwind`，出错返回错误码和消息。
  - C++ 测试的用例改写成 Rust 测试，另留一个很小的 C++ 测试经头文件把每个 C 函数调一次（含中文路径）。
  - 结果：DLL 从 108,032 字节变成 325,632 字节，导入只多 3 个系统 DLL，没有调试版运行库。
  - 它的规划写着把做法写成文字发给本项目会话；本会话的通知里没有，上面是读它的规划得来的。本项目开工时要另定一处：本项上面的“静态库只用 Rust 标准库”和“改由第 42 项那个 Rust 库编成静态库”对不上，第 42 项的 `dbmcp-mailbox` 依赖 `serde_json`（`preserve_order`、`float_roundtrip`）。是直接链它，还是照 Ferry 另做一个只用标准库的静态库，开工时问用户。
- 2026-12-17 晚加（调研第二十六节）：本项目和 Ferry 的插件在同一个 DAZ 进程里各带一份 Rust 标准库，没找到冲突报告（符号按 DLL 各自绑定，panic 钩子、TLS 各自一份）；内存只在分配的那个 DLL 里释放；不 `FreeLibrary` 卸掉用过 Rust 线程的 DLL；用 unwind（`panic=abort` 时任何 panic 都结束 DAZ），另设 panic 钩子写日志（GUI 宿主没有可用的 stderr）；编完用 `dumpbin /exports` 查插件没多导出 `#[no_mangle]` 的符号（rust-lang/rust #73958）；体积用 `lto`、`codegen-units = 1`、`strip = "debuginfo"`，插件保持 `/OPT:REF,ICF`。
- 第 42 项留下的：`DbmcpMailbox.h`、`DbmcpMailboxTest.cpp` 的注释还提着 `mailbox.py`、`test_mailbox.py`、`records.py`，随本项删改。

## 69. 一套信箱（已完成，2026-12-23）

- 规格 `spec\MAILBOX.md`，核心 `crates\mailbox`，两个插件经 `crates\mailbox-c`（Rust 静态库）用它；传送和 AI 调用是同一个文件夹 `%USERPROFILE%\.ropeway\mailbox` 里的两类请求。原来的范围、用户的答复和检查记录在 `history.md`。
