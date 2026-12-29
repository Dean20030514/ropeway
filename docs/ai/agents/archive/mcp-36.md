# mcp 第 36 项：构建和驱动脚本改成 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：构建和驱动脚本改成 `cargo xtask`（八个子命令，只用三个 crate，zip、SHA-256 等改自 Ferry，进程树用 Job Object），仓库根改成虚拟工作区，`tools/` 的八个脚本删掉（`8e1b3a6`）。
- 验收记录：`daz-runs/item2-20261217-080501.json`、`codex-lease-20261217-080131`、`tool-choice/20261217-080205-after-item36-rust.json`

## 36. 构建和驱动脚本改成 Rust（单独一次改动）

- 范围：`tools/` 里的 `check.py`、`build_release.py`、`build_blender_ext.py`、`build_daz_plugin.py`、`codex_lease_check.py`、`tool_choice_check.py`、`daz_run.ps1`、`claude_code_check.ps1`（约 1,230 行）改成工作区里的 `xtask` crate（不进发布包），用 `cargo xtask <命令>` 跑。同一次改动里删掉旧脚本，改 AGENTS.md 的命令表、`acceptance.md`、调用它们的测试和文档。
- 只用标准库和现有三个 crate，不加依赖：zip 用 `flate2` 的 `DeflateEncoder` 和 `Crc` 手写，SHA-256 手写（已知向量测），进程树用 Job Object，注册表清理用 `windows-sys`。`.cmd` 只给简单参数（BatBadBut 以后 `Command` 会拒绝转义不了的参数）。
- 不改：实测验收脚本（Python，`daz-run` 的 `-Then` 照旧跑它们，见待答问题 Y）；Ferry 的 `build_blender_ext.assemble()` 照旧经 Python 调。
  - 2026-12-17 记（读 Ferry 的规划）：Ferry 第 25.2 项要把它的 `tools/build_blender_ext.py` 换成 `cargo xtask build-blender-ext --out <folder>`，先把替代用法写成文字发给本项目会话，本项目改好它再删。本项目在用它的是 Blender 实测的场景脚本（`tests/blender/item*_scene.py` 的 `assemble()`、`EXT_ID`）和第 5a–5c、12、19、24 项检查里的存在判断；到时照它的用法改，不等第 36、37 项。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：
  - 搬 Ferry 12-16 做好的 xtask 模块（`zip.rs`、SHA-256、`win.rs`、`util.rs`、`daz_run.rs`、`blender_run.rs`、`daz_plugin.rs`、`release.rs` 等，同样只用三个 crate；文件头写明改自 Ferry），改实例前缀 `Mc`、本项目的环境变量和 `daz_run.ps1` 多出的参数（`-ThenTimeoutSec`、`-ThenAtStart`、`-Prompts`、`daz.pid`），Blender 运行补设 `TEMP`/`TMP`；进程树照 cargo 的 `job.rs` 用 Job Object（Ferry 没有）。
  - 工作区照 Ferry 放在仓库根：根 `Cargo.toml` 是虚拟工作区（成员 `rust`、`xtask`），`Cargo.lock` 和 `[profile.release]` 挪到根，根 `.cargo/config.toml` 设别名、`jobs = 4`、`target-dir = "build/rust"`（产物位置不变），命令都在仓库根跑；列 crate 的办法改成按包名找。
  - 打包判断 DLL 新旧不再看修改时间（只改注释时 MSBuild 不重新链接）：`build-daz-plugin` 编完、测试通过后记下 DLL 的 SHA-256，`build-release` 对得上就算新（Ferry 的做法）。
  - `codex` 是 npm 的 `codex.cmd`，带空格的提示词会碰上 BatBadBut：改调 `node … @openai/codex/bin/codex.js` 或包里自带的 exe。
  - zip 条目按完整路径排序，和旧脚本的顺序不同：新旧发布包按内容逐文件比。
- 验收：每个子命令做的事和旧脚本相同：`build-release` 打的发布包和旧脚本打的逐文件相同（zip 里的时间戳除外）、SHA-256 文件格式相同；`check` 跑出同样的测试数；`daz-run` 在隔离 DAZ 里跑一次第 2 项验收并清理干净；`claude-code-check` 两个服务器各一次；`build-daz-plugin` 编出的插件 C++ 测试通过。负向对照：zip 里写错一个 CRC，Python 的 `zipfile.testzip()` 报错。（2026-12-16 改，用户选“只要求 zipfile 报错”：原文还要求 Blender 的 `extension validate` 报错，Ferry 同日实测它只读 `blender_manifest.toml`，别的条目 CRC 写错也通过。）
- 2026-12-17 完成：
  - 做了什么：
    - 仓库根是虚拟工作区（成员 `rust`、`xtask`），`Cargo.lock` 和 `[profile.release]` 挪到根，根 `.cargo/config.toml` 设别名、`jobs = 4`、`target-dir = "build/rust"`。
    - `xtask` 有八个子命令：`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run`、`claude-code-check`、`codex-lease-check`、`tool-choice-check`。
    - `tools/` 的八个脚本和 `tests/test_release.py` 删掉，后者的 6 个测试改写进 `release.rs`。
    - 调用它们的测试（`tests/_support.py`、Blender 场景脚本的 `install()`、DAZ 的验收驱动）、AGENTS.md、README、`acceptance.md`、SPEC、`THIRD-PARTY-NOTICES.md` 和插件里的注释都改成 `cargo xtask`。
    - 只用三个 crate。zip、SHA-256 等模块改自 Ferry，`win.rs` 去掉了非 Windows 的替身。
    - 服务器的 `catalog`、`mailbox`、`records`、`text` 经 `#[path]` 编进来，插件样例改由 Rust 的 `records.rs` 检查（原来是 Python 的 `records.py`）。
  - 和规划的出入（交付时报告）：
    - `daz-run` 的内层仍经 `powershell.exe` 的一行 `Invoke-CimMethod Win32_Process Create` 在包外启动：`windows-sys` 没有 COM 接口。
    - DLL 新旧的判断：`build-daz-plugin` 编完、测试通过后写戳记，戳记里有 DLL 的 SHA-256。戳记对得上这个 DLL 时，`build-release` 用戳记的时间和 `daz/plugin` 的修改时间比，所以只改了注释时重编一次就行。规划原文是“对得上就算新”，这里还要求戳记不早于源码。
    - 另加的：
      - `--then` 检查超时，用 Job Object 结束它整个进程树；
      - 残留检查只看本次的 `Mc` 实例；
      - `claude-code-check` 等假应用出现在信箱里（最多 30 s），不再固定睡 800 ms；
      - `tool-choice-check --rescore <记录>` 按现在的评分器重算旧记录。
    - 工作区构建嵌入的源码路径从 `src\` 变成 `rust\src\`，所以 `dbmcp.exe` 的字节和旧脚本打的不同，大小相同。
    - 发布包只是按验收在本机打的，没有发布，也没有安装（第 16 项暂停中）。
  - 验收：
    - `build-release` 的包和旧脚本打的逐文件比：13 个文件里 11 个相同，不同的是 `dbmcp.exe` 和它在 `SHA256SUMS.txt` 里那一行（原因见上）。
      - 发布版 exe 跑 `test_parity`、`test_server` 都通过。
      - zip 的 13 个条目通过 `testzip`，`.sha256` 格式相同。
    - `check`：dbmcp 60 个、xtask 48 个 Rust 测试，Python 3.15.3 和 Blender 5.2、5.3 的 Python 3.13.13 各 195 个（原来 201 个，减去移走的 6 个）。
    - `build-blender-ext` 组装出的 18 个文件和旧脚本的相同。
    - `build-daz-plugin` 的 14 + 7 个 C++ 测试通过，改注释后重编出的 DLL 仍是 `CAE1FCAD…`。
    - `daz-run`：第 2 项验收五次运行 76 项全过（`daz-runs/item2-20261217-080501.json`），实例的文件夹和键都已删除。
    - 客户端检查：
      - `claude-code-check` 两个服务器各一次通过；
      - `codex-lease-check` 6 项通过（`codex-lease-20261217-080131`），调用序列和 12-16 的 Python 版记录相同；
      - `tool-choice-check` 14/14（`tool-choice/20261217-080205-after-item36-rust.json`）。
      - 这次的记录和 8 份旧记录，用旧 Python 评分器和 `--rescore` 各打一次分，逐行相同。
    - 从 Blender 里调 `cargo xtask build-blender-ext`：第 3 项验收的后台模式（5.3）有 7 项通过（`blender-runs/item3-20261217-081025`）。
      - 没过的一项是“本次没启动的 Blender 原样在运行”：别的会话的 Blender 在运行期间从 46684 换成了 43756。第 35 项量的时候也碰到过，和本项无关。
    - 负向对照：
      - zip 里写错一个 CRC，Python 的 `zipfile.testzip()` 报错；
      - 只结束子进程时孙进程还在，Job Object 能把它一起结束。
