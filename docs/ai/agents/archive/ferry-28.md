# Ferry 第 28 项：插件信箱改用 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-17，0fe88a0、e075868），没有偏离（“已答复”第 45 条）。遗留：`THIRD-PARTY-NOTICES.md` 补一句插件 DLL 也编进了 Rust 标准库，并入第 16 项的发布步骤。

## 28. 插件信箱改用 Rust（R4，范围开工前定）

- 范围：`daz/plugin/src/DbbMailbox.*`（259 行，只用 Qt 做文件读写和 JSON，不调 DS6 SDK）改成 Rust 静态库，经 C ABI 链进 DLL；监视、菜单和 DAZ 主线程那部分（DS6 SDK）留在 C++。开工前定：用 `cxx` 还是纯 `extern "C"`，CMake 怎样调 cargo（Corrosion 或自定义命令），CRT 和 panic 处理（Rust 的 panic 越过 `extern "C"` 会直接让 DAZ 退出，要 `catch_unwind`）。DazBlenderMCP 的 C++ 副本 `DbmcpMailbox.*` 怎样跟，写成文字问它的会话。调研的看法是这部分收益小（DLL 构建多一套 Rust，逻辑只有约 200 行），排期按用户的选择不变。
- 2026-12-17 DazBlenderMCP 会话来信：它的第 43 项（`DbmcpMailbox` 改 Rust 静态库）是同一件事，代码仍各自一份；谁先开工，就把定下的做法（C 接口、CMake 调 cargo、CRT、`catch_unwind`）告诉对方。
- 2026-12-17 定范围（用户在对话里确认草稿，“已答复”第 45 条；做法照 DazBlenderMCP 调研第二十四、二十五节和本项目调研第 16 节）：
  - 范围：删掉 `DbbMailbox.cpp`（199 行）和 C++ 测试 `DbbMailboxTest.cpp`（200 行）的现有内容，换成 Rust crate `daz/plugin/mailbox`（`dbb-mailbox`，静态库，加进 Cargo 工作区）。`DbbMailbox.h` 留成很薄的 C++ 包装（QString 与 UTF-8 互转后调 C 接口），`DbbPlugin.cpp` 基本不动；定时器、菜单、DAZ 主线程那部分照旧是 C++。行为不变：信箱格式 0.2、在场文件、认领标记、回复都和现在一样，SPEC.md “Mailbox” 只改参考实现的列表。纯替换，不夹带功能改动。
  - 做法：
    1. 纯 `extern "C"`，不用 `cxx`：十来个函数，传 UTF-8 指针加长度，Rust 分配的字符串由 Rust 的函数释放。
    2. 只用 Rust 标准库：认领标记用 `create_new`（Windows 上即 `CREATE_NEW`），JSON 只写不读、自己写；DLL 里不加第三方 crate。
    3. CMake 用 `add_custom_command`/`add_custom_target` 调 `cargo build --release`，不加 Corrosion；系统库清单配置时用 `rustc --print native-static-libs` 取，去掉 `msvcrt`，运行库交给 C++ 目标（`/MD`，不开 `+crt-static`）；不加 `/WHOLEARCHIVE`，一个 DLL 只链这一个 Rust 静态库。
    4. 每个导出函数包 `catch_unwind`，出错返回错误码和消息（没接住的 panic 越过 `extern "C"` 会直接结束 DAZ）。
  - 测试：C++ 测试的用例改写成 Rust 测试（随 `cargo xtask check` 跑）；另留一个很小的 C++ 测试，经头文件把每个 C 函数调一次（含中文路径）；给 Python 校验器的样本由它经 C 接口调 Rust 库写出。`build-daz-plugin` 先编 Rust 库再编 DLL。
  - 验收：
    1. `cargo xtask check` 全过；负向对照：认领改成非独占时并发认领的测试变红，去掉 `catch_unwind` 时会 panic 的测试让测试进程中止，在场文件改坏一个字段时 Python 校验器报错。
    2. `cargo xtask build-daz-plugin` 编出 DLL 并过 C++ 测试，导出函数不变；记下 DLL 大小和导入表的变化（只能多出系统 DLL，不能有调试版运行库）。
    3. 实测（独立 DAZ 实例）：新 DLL 按常设同意复制进 `plugins`（用户点 UAC），复制前后都先给 DazBlenderMCP 会话发消息、等它的 DAZ 测试跑完；`tests/link_g9.py --plugin`、`--quick --plugin`、`quick_action.dsa {"plugin": true}` 通过（在场文件、认领、回复、关掉 DAZ 时删掉在场文件）。
    4. 旧实现删干净：`git grep` 不再有旧文件名（`history.md` 除外），AGENTS.md、SPEC.md、`acceptance-commands.md` 跟着改。
  - 验收后真实 `plugins` 里装回 0.4.0 的 DLL（SHA256 29DED2AC…，与 `%LOCALAPPDATA%\Ferry\install.json` 对得上）。
  - 定下的做法写成文字发给 DazBlenderMCP 会话（只发消息，不改它的文件）。
- 28 已完成（2026-12-17），没有偏离：
  - 验收 1：`cargo xtask check` 通过，三个负向对照都变红。
  - 验收 2：DLL 编出、C++ 测试通过，导出不变；DLL 从 108,032 字节变成 325,632 字节，导入只多了 3 个系统 DLL，没有调试版运行库。
  - 验收 3：三条实测在独立实例里通过，之后装回了 0.4.0 的 DLL（哈希核对相同），前后都告诉了 DazBlenderMCP。
  - 验收 4：旧的 `DbbMailbox.cpp` 已删，文档跟着改了。
  - 遗留：`THIRD-PARTY-NOTICES.md` 只写了安装程序编进 Rust 标准库，插件 DLL 现在也编进了，下次做发布时补一句（草稿定的是这次不动）。
  - 数字、改动和已知局限在 `history.md`。

## 28. 插件信箱改用 Rust：完成记录（范围和验收在下文“规划项原文（第 25–29 项的总说明，第 26–28 项）”）

- 2026-12-17，按用户确认的草稿做（“已答复”第 45 条），没有偏离。定下的四条做法开工时写成文字发给了 DazBlenderMCP 会话（它的第 43 项是同一件事），实测的 DLL 大小和导入表也发了过去。
- 改动：
  - 新 crate `daz/plugin/mailbox`（`dbb-mailbox`，静态库，只用标准库，测试另用 `serde_json` 读回）：`src/mailbox.rs` 是规则（UTC 时间、默认文件夹、请求 id、认领标记、在场文件、待处理列表、回复），`src/lib.rs` 是 14 个 `extern "C"` 函数，`include/dbb_mailbox.h` 是它们的 C 声明。要和原来 Qt 算的一样的地方照 Qt 写：路径清理照 `QDir::cleanPath`，系统临时文件夹照 `QDir::tempPath`（Windows 上把 8.3 短名展开），隐藏文件照 `QDir::Files` 跳过，非有限的秒数照 Qt 写 `null`。JSON 自己写（键的顺序和缩进与 Qt 的不同，读的一方不受影响）。
  - `DbbMailbox.cpp` 删掉；`DbbMailbox.h` 改成内联的 Qt 包装，接口不变，`DbbPlugin.cpp` 没改。`kRefreshMs` 留在头文件（定时器用），其余常量只在 Rust 里。
  - `DbbMailboxTest.cpp` 换成 4 个用例：经包装把每个 C 函数调一次（中文文件夹）；`root()` 与 `QDir::cleanPath` 一致（`DbbPlugin` 拿两者比较，不一致时会每 5 秒判成“信箱换了”）；默认文件夹与 Qt 算的相同；给 Python 校验器写样本。
  - CMake：`add_custom_target` 每次构建都调 `cargo build --package dbb-mailbox --release --locked --target-dir build/daz-plugin/rust`（cargo 自己判断要不要重编）；系统库在配置时由 rustc 对空静态库列出（`kernel32 ntdll userenv ws2_32 dbghelp synchronization`），去掉 `/defaultlib:msvcrt`；`dbb_mailbox` 成了 INTERFACE 库。Cargo 工作区加上这个 crate，所以 `cargo xtask check` 和 Linux 上的 CI 都跑它的测试。
  - 文档：AGENTS.md 两处（DazBlenderMCP 复制的是原来的 C++ 版；改信箱核心要在提交里点名 DazBlenderMCP）和命令表一行、SPEC.md “Mailbox” 的实现列表、`acceptance-commands.md` 三行、`platform-facts.md` 插件一节一条。
- 测试：Rust 17 个，原 C++ 测试的 9 个用例都在（UTC、默认文件夹、请求 id、在场文件、待处理的顺序和年龄和名字、只认领一次、两线程 1000 次抢认领、回复、给校验器的样本改由 C++ 测试写），另加 Qt 的路径清理、隐藏文件、JSON 转义、建不了文件夹、经 C 接口走一遍、panic 两个、每个导出都经 `guard()`、头文件声明齐全。C++ 测试 4 个用例。
- 验收：
  1. `cargo xtask check` 退出码 0：cargo 17+27+4+2+35，Python 362 个 ×3。负向对照：认领改成非独占（`create` 加 `truncate`）时 `claim_once`、`claim_race` 变红（1000 次里两边都认领成功 1000 次）；`guard()` 去掉 `catch_unwind` 时测试进程中止（“panic in a function that cannot unwind”）；在场文件的 `format_version` 写成数字时校验器报 “format_version: expected string”，`build-daz-plugin` 退出码 1（先试的是把 `pid` 写成字符串，C++ 测试先变红，没走到校验器）。
  2. `cargo xtask build-daz-plugin --sdk <SDK>` 退出码 0（VS 2026 / MSVC 14.52，Rust 1.100.1）：DLL 325,632 字节（0.4.0 是 108,032，多出的是标准库的格式化和 panic 代码，没开体积优化），SHA256 CC0C9190…；导出的 3 个函数不变（Rust 的导出函数不出现在 DLL 的导出表里）；导入多了 `bcryptprimitives.dll`、`ntdll.dll`、`api-ms-win-core-synch-l1-2-0.dll`，都是系统 DLL，没有调试版运行库，`MSVCP140`、`VCRUNTIME140`、`VCRUNTIME140_1` 和两个 `api-ms-win-crt` 照旧。
  3. 实测：新 DLL 按常设同意提权复制进 `plugins`（用户点 UAC），复制前后都告诉了 DazBlenderMCP 会话（它当时没有 DAZ 在跑，等到“装回”才跑）。`tests/link_g9.py --plugin`（run 20261217-104032-LinkG9）、`--quick --plugin`（20261217-104150-LinkG9，两轮一键发送都没有消息框和对话框）、`quick_action.dsa {"plugin": true}`（20261217-104257-QuickAction，4 个菜单项都在 `&File/Send To`）都退出码 0：
     插件启动、在测试信箱上监听、每个请求认领后载入并回复（0.3 s）、关掉 DAZ 时停止监听并删掉在场文件；日志里没有信箱库的警告。三次的实例文件夹和注册表键都已删（`instanceRemoved`，`newItems` 为空）。之后提权装回 0.4.0 的 DLL（`release/Ferry-0.4.0` 里的，SHA256 29DED2AC…，108,032 字节，与装之前相同），再告诉 DazBlenderMCP。
  4. `git grep` 除 `history.md` 和 `plan.md` 第 28 项的范围说明外不再有 `DbbMailbox.cpp`；`DbbMailbox.h`、`DbbMailboxTest.cpp` 留着，内容换成了包装和 C++ 测试。
- 实测中发现：负向对照后用 Copy-Item 复原文件会留下旧的修改时间，cargo 判成没改、不重编，下一次构建悄悄留着改坏的代码（这次重编出的 DLL 还带着改坏的 `format_version`，被样本校验拦下）。把文件的修改时间改成现在后重编。写进了 `acceptance-commands.md`，也告诉了 DazBlenderMCP。
- 没测到、已知局限：
  - 信箱库的测试在 Linux 上没在本机跑过（CI 会跑；只用标准库，Windows 专有的部分有 `cfg`）。
  - 路径里有不成对的 UTF-16 代理项时（Windows 允许这种文件名），转成 UTF-8 会被替换；原来的 C++ 一路用宽字符。请求 id 只有 ASCII，只涉及信箱文件夹本身的路径。
  - `THIRD-PARTY-NOTICES.md` 写的是安装程序编进了 Rust 标准库，现在插件 DLL 也编进了（许可全文发布包里本来就有）；草稿定的是这个文件不动，下次做发布时补一句。
  - DLL 大了约 3 倍。
