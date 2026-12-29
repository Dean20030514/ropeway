# 第 57 项：两边各一份的代码合成一份（含原第 43 项）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 2026-12-18 起（AQ）：sha256、zip、win、daz-run 已做完；剩下的信箱部分并进第 69 项，照第 69 项做。

- 范围（开工时重量）：信箱核心（本项目 `mailbox/` 和插件的 C++ `DbmcpMailbox`，Ferry `daz/plugin/mailbox`）、SHA-256（Ferry `crates/sha256` 和本项目改自它的一份）、Windows 辅助（注册表、进程快照、Job Object）、zip、隔离 DAZ 的运行器（两边各一个 `daz-run`）。
- 做法：每样一次改动，一个 crate 换掉两份，同一次改动里删掉两边的旧实现和测试。信箱规则不变，共用的代码按文件夹、格式版本参数化（规格仍各自一份）。原第 43 项变成：本项目插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；第 43 项记的“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。信箱部分排在 Ferry 第 32 项（不靠插件 DLL 的接收端，改信箱规格）之后，其余几样不用等。
- 验收：每样换完两边的测试全过，用到它的实测各重跑一次；报告删了多少行。信箱部分：
  - 本项目：第 2 项和第 29d 项（中止渲染）的验收；新插件装进真实 DAZ 每次另问。
  - Ferry 补（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`（C++ 测试、`dumpbin /exports` 和 `/dependents`）；编好的 DLL 复制进 plugins（Ferry 的 DLL 有长期同意，用户点 UAC）；
    然后 `python -I tests/link_g9.py --plugin`、`python -I tests/link_g9.py --quick --plugin`，和 12.1 的菜单项那一行（`daz-run tests\daz\quick_action.dsa`，`{"plugin": true}`）。`link_g9` 同时起 DAZ 和 Blender，每次算一组重任务。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 量过的：SHA-256 两份逐字节相同，测试也相同（约 −135 行）；zip 写入部分相同，Ferry 多 `names()` 和一个样本测试，本项目的 `crc32` 还给第 22 项算 PNG 的 CRC（约 −235）；Windows 辅助四份（`rust\src\win.rs`、Ferry 安装程序的 `win.rs`、两边 xtask 的 `win.rs`）加本项目的 Job Object（约 −530，动两个发给用户的 exe）；daz-run 本项目的是 Ferry 的超集（约 −600，两边各起一次隔离 DAZ）。共约 −1,500 行，放在根目录的 `crates\`，顺序 sha256 → zip → Windows 辅助 → daz-run。
  - 注意：读注册表的两种返回形状里，xtask 把别的类型写成 `"type N: <hex>"`，daz-run 拿它比较 DazScriptServer 的设置前后，合并后要保留类型和字节；Ferry 的要在 Linux 的 CI 上编（`cfg(windows)` 加替身），本项目只在 Windows 上编；只有本项目有这些函数的测试。
  - 信箱（照旧等 Ferry 第 32 项）：能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 开工时要定的（两边的会话对过，拿不准的问用户）：`leftAfterCleanup` 用哪种（Ferry 有任何 `Bx*` 残留就判失败，本项目只看本次的实例）；Ferry 的 daz-run 用不用 Job Object、`--then-check`；未知参数忽略还是拒绝；根目录 `crates\` 的版权头检查归谁（两边的 `license_headers` 现在只查自己的子目录）；两边几乎相同的 `util.rs`（279、292 行）要不要一起合。Ferry 在起草它的 R5（Python 的驱动改成 Rust），和 daz-run 那一样可能重叠，开工前对一下。
  - Ferry 补（12-18）：合 daz-run 可以；Ferry 更严的 `leftAfterCleanup` 留作一个选项（它的实测规则：一轮里建的每个 `Bx*` 文件夹和注册表键事后都要删掉）；Job Object 和 `daz.pid` 它那边也要。用户已把 R5 排在本项之后（Ferry 第 38 项）：本项目 `xtask/src/live/mod.rs` 的 `py_eq`、`py_cmp`、`wait_until`、`read_json` 和 `accept/daz.rs` 的 `daz_run`、`DazCheck`/`run_steps`、`finish_record` 是在本项挪进共用的 crate，还是以后再挪，R5 开工前两边定下。
- 2026-12-18 开工前两边定下（mcp 的会话提的，Ferry 的会话同日逐条答应）：
  - 分工：sha256 → zip → Windows 辅助 → daz-run 四样由 mcp 的会话做，每样一次提交，两边一起改（答复 AK）。动 Ferry 的哪些文件先告诉它，提交前它不碰这些文件；和它进行中的改动撞上的（`bridge\crates\dbb-format\Cargo.toml`、`bridge\xtask\src\check.rs`）先说，它提交或交过来。要跑 Ferry 的隔离 DAZ 时用 `Bx*` 实例，照它的 `live-testing.md`，只删自己建的，先告诉它。信箱部分照旧等 Ferry 第 32 项。
  - 位置和名字：根目录的 `crates\<名字>`，包名 `dazblender-sha256`、`dazblender-zip`、`dazblender-win`、`dazblender-daz-run`，库名照旧用短的（`sha256`、`zip`、`win`）；共用的文件带两边的版权行。
  - 依赖：共用的 crate 只用 `serde_json`、`flate2`、`windows-sys`（Ferry 的规则）；Ferry 的 xtask 和安装程序仍要能在 Linux 的 CI 上编（`cfg(windows)` 加替身）。
  - 测试和版权头：两边的 `check` 都用 `-p` 测每个共用的 crate。Ferry 没有版权头检查，mcp 的 `license_headers` 扩到 `..\crates`。
  - daz-run：`leftAfterCleanup` 默认用 mcp 的（只看本次的实例），Ferry 更严的规则作选项；Ferry 的也用 Job Object 和 `daz.pid`；选项取两边的并集（mcp 的 `--then-check`、`--then-timeout`，Ferry 的 `--then` 加 `--python`）；不认得的参数照旧拒绝（两边现在都拒绝）；两份 `util.rs` 只挪 daz-run 用到的，其余各留一份，不在本项；R5 用的那几个函数留给 R5（Ferry 第 38 项，排在本项之后）。
- 进展：
  - sha256（2026-12-18，mcp 的会话）：Ferry 的 `bridge\crates\sha256`（`ferry-sha256`）挪成根目录的 `crates\sha256`（`dazblender-sha256`，库名照旧 `sha256`，调用的代码不用改）；mcp 的 `xtask\src\sha256.rs` 删掉（147 行，非空 133，除注释外和 Ferry 的相同），两份测试相同，现在只在共用的 crate 里跑。
    mcp 的 `license_headers` 加查 `crates\`（两行版权、两边的 `LICENSE-EXCEPTION.txt`），负向对照：去掉 `crates\sha256\src\lib.rs` 的一行版权，新测试就报错。两边 `cargo xtask check` 全过：mcp Rust 340 条（xtask 126，少了挪走的 2 条、多了 1 条新的），Python 三种各 60 条；bridge Rust 435 条、1 条照旧忽略，Python 三种各 108 条。共用的 crate 不用任何依赖，Linux 上照旧能编（没实测，Ferry 的 CI 暂停中）。
  - zip（2026-12-18，mcp 的会话）：两边 xtask 的 `zip.rs` 合成根目录的 `crates\zip`（`dazblender-zip`，库名 `zip`），以 Ferry 的为准（多 `names()`）；为了给别的 crate 用，`add_with_crc`、`read` 改成公开的，样本名改成中性的 `Package-0.1.0`，用 Python 核对的测试改成经标准输入传 zip、自己在 PATH 上找 python；新加 `names_lists_a_zip_file`。
    删掉 mcp 的 260 行（非空 238）、Ferry 的 284 行（非空 260），共用的 287 行（非空 262）。Ferry 的 `samples_for_blender` 照原样挪进它的 `xtask/src/blender_ext.rs`，`acceptance-commands.md` 改成 `cargo test -p bridge-xtask samples_for_blender`（Ferry 要求）。写出的字节不变：改前改后各用 `samples_for_blender` 把组装好的扩展（22 个文件）打成三个 zip，SHA-256 都相同。
    两边 `cargo xtask check` 全过：mcp Rust 341 条、Python 三种各 60 条；bridge Rust 498 条、1 条照旧忽略，Python 三种各 61 条。
  - Windows 辅助（2026-12-18，mcp 的会话，Ferry 的会话当天认可方案）：四份合成根目录的 `crates\win`（`dazblender-win`，库名 `win`）：mcp 的 `rust\src\win.rs`（非空 349 行）、`xtask\src\win.rs`（232），Ferry 安装程序的（251）、xtask 的（232），共 1,064 行变成 687 行。
    函数名、参数和行为照旧，只有三处不同：注册表只留一个读取函数，安装程序的 `registry_values`（`RegValue` 不变）和 xtask 的 `"type N: hex"` 形状（改名 `registry_json`）都从它转出；进程快照合成一段；`local_stamp` 用 xtask 的 `T` 格式，Ferry 安装程序写进 `install.json` 的空格格式改在那一处自己拼（`status` 照原样显示它）。非 Windows 上每个函数都有替身，`local_time` 返回真实的 UTC 时间。
    两个 exe 和 Ferry 的 xtask 不再直接依赖 windows-sys；mcp 的 xtask 只为 `job.rs`、`pyd.rs` 留四个特性；dbmcp 的黑盒测试自己读系统时钟，windows-sys 留作它的开发依赖。新旧对照（只读）：同一时刻用四份旧代码和新 crate 各读一次，DazScriptServer 的键（两边 daz-run 前后比较的那个）17 个值相同、转成的 JSON 文本相同；其他注册表键、`Software\DAZ` 的子键、进程、时间戳、事件日志等也相同。
    crate 里 8 条测试（mcp 原有 4 条，新加 4 条），负向对照改坏 4 处都变红。两边 `cargo xtask check` 全过：mcp Rust 345 条、Python 三种各 60 条；bridge Rust 506 条、1 条照旧忽略，Python 三种各 61 条。`cargo check --tests --target x86_64-unknown-linux-musl`（ferry-install、bridge-xtask、dazblender-win，只检查不链接）通过、没有警告。
    Ferry 安装程序的实测 `cargo test -p ferry-install --test install_cmd -- --ignored`（真 Blender 5.2、5.3，测试配置）通过。mcp 的第 6 项验收 `accept install 6` 没跑：它测的是 `build-release` 打出的发布包（用户没让做发布工作），DAZ 那步还要把 DLL 装进 Program Files；`dbmcp.exe` 用到的每个 Windows 调用都在上面的新旧对照里。Job Object 留到 daz-run 一起挪。下一样是 daz-run。
  - daz-run（2026-12-18，mcp 的会话；Ferry 的会话当天认可方案并提了条件，自己跑了 Bx 那次实测）：两边 xtask 的 `daz_run.rs`（mcp 非空 778 行、Ferry 651）合成根目录的 `crates\daz-run`（`dazblender-daz-run`，库名 `daz_run`），每边只留一个 `Side`（实例前缀、`--then-timeout` 的默认值、`--then-check` 的命令、能否 `--prompts`、收尾时查什么、自己的选项、要复制进运行目录的文件）和给 Daz 与检查的环境变量函数（mcp 非空 123 行、
    Ferry 124，Ferry 的 `job_environment` 和它的测试没动）。照上面的决定：`leftAfterCleanup` 分 `Cleanup::Instance`（mcp，只看本次实例）和 `Cleanup::Prefix`（Ferry，任何 `Bx*` 留下都算失败，照旧）；Ferry 也有了 Job Object 和 `daz.pid`；选项取并集，未知参数两边都带用法说明拒绝。
    Ferry 的条件：它那边不收 `--then-check`（等它第 38.1 项，crate 里不写死 mcp 的命令）和 `--prompts`（`tests/quick_send_dialog.py` 的负向对照靠 `-noPrompt`，也不能弹出改进计划的同意框，那是用户自己的选择）；`--then-timeout` 默认 120 秒（原来写死的值）；它的 Python 驱动解析的输出（`run folder: ` 那行、运行目录名、Daz 在运行的那行和退出码 3、`then.txt (exit N):`）一字不变。
    另外两处小改：外层等待上限是 timeout + then-timeout + 180 秒（Ferry 原来是 timeout + 180）；内层进程的环境变量名统一成 `DAZ_RUN_INNER_COMMAND`、`DAZ_RUN_INNER_CWD`。
    daz-run 用到的辅助函数（`which`、`python`、`require_python`、`take_flag`、`take_value`、`wait_for`、`iso_utc`、`ascii_json`、`quote_arg`、`slashes`、`env_nonempty`）挪进 `daz_run::util`，两边 `util.rs` 转引各自命令用到的那些，调用处不改，测试跟着挪；`win::civil` 改成公开的。
    mcp 的 `xtask\src\job.rs`（Job Object，非空 72 行）挪进 `crates\win`，叫 `win::ProcessTree`（非 Windows 上返回错误 50），测试跟着挪；mcp 的 xtask 只为 `pyd.rs` 留 windows-sys 的两个特性，Ferry 的 xtask 不再直接依赖 `win`。Ferry 的 `live-testing.md` 第 13 行和 AGENTS.md 的 daz-run 一行补了新选项（Ferry 要求放进同一个提交）。共删非空约 1,800 行、加约 1,340 行。
    crate 9 条测试，`crates\win` 多 1 条（挪来的 Job Object 测试）；负向对照改坏 4 处（不收 `--prompts`、不收 `--then-check`、`Cleanup::Prefix`、拒绝多余参数）都有测试变红。两边 `cargo xtask check` 全过：mcp Rust 347 条、Python 三种各 60 条；bridge Rust 510 条、1 条照旧忽略，Python 三种各 61 条。musl 的 `cargo check`（加了 `-p dazblender-daz-run`）通过、没有警告，Linux 上没跑测试。
    实测各一次隔离 Daz，都加了会话临时目录里的一个只读 `--then` 检查（`daz.pid` 是正在跑的 DAZStudio.exe、两个信箱都在运行目录里、检查在 Job Object 里）：mcp 的 `McTone57`（`probe_tonemapper.dsa --no-listen`）和 Ferry 的 `BxQuickAction57`（`quick_action.dsa`，`{"plugin": true}`，它 `acceptance-commands.md` 第 91 行的验收）都是退出码 0、检查退出码 0，`RecentFiles.txt` 改了已还原，
    DazScriptServer 的设置和令牌文件没变，实例的目录和键已删、没有残留；Ferry 那次的两个一键动作都在 File > Send To 里，日志里有“prompts are off (-noPrompt)”那行，装着的 DLL 照旧是 `29DED2AC`。这两次 Daz 也在作业对象里（内层进程本身就在一个里面），所以“检查在 Job Object 里”这次实测分辨不出来，靠的是 `crates\win` 里杀进程树的那条测试。第 57 项剩下信箱那部分，等 Ferry 第 32 项。
