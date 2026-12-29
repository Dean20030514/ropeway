# 第 56 项：一个 Cargo 工作区

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 做法：根目录一个 `Cargo.toml`（两边共 10 个 crate）、一个 `Cargo.lock`、一个 `.cargo\config.toml`（输出目录、`-j 4`、测试线程 4）。两个都叫 `xtask` 的包改名（如 `mcp-xtask`、`bridge-xtask`），子目录的 `.cargo\config.toml` 只留别名，在各自子目录里 `cargo xtask <命令>` 照旧；写死输出目录的代码跟着改：本项目的 `build\rust`；
  Ferry 补：Ferry 写死 `target` 的不止 `xtask/src/pymodule.rs:35`（有 `CARGO_TARGET_DIR` 时用它），还有 `crates/dbb-format/tests/common/mod.rs:102`（`CARGO_MANIFEST_DIR/../../target/synth-fixtures`）、`tests/synth_fixtures.py`（默认写 `target/synth-fixtures`）、`xtask/src/check.rs`（注释和调 `synth_fixtures` 的地方）、
  `xtask/src/release.rs:547`（`root/target/<triple>/release/ferry-install.exe`）；各自的 check 只跑自己的 crate。
- 验收：两边的 check 全过；`cargo tree -p dbmcp` 仍然没有 PyO3；两边编出的 exe、`.pyd`、DLL 和改前相同，或只差嵌进去的路径（逐个列出）。
- 时机（Ferry 补）：Ferry 等本项做完才接着做它的 crate（29.3、29.4），两边碰不上。
- 2026-12-18 定（用户在 Ferry 的会话里选，Ferry 规划“已答复”第 54 条；调研见 Ferry 的调研第 19 节）：`[profile]` 只读根清单，`release` 保持默认（Ferry 的产物不变），另加 `[profile.mcp-release]`（`inherits = "release"`，`lto = true`、`codegen-units = 1`、`strip = true`，即本项目现在的 release），本项目的发布构建改用 `--profile mcp-release`。没选两边共用本项目的设置（Ferry 的 DLL、`.pyd`、`ferry-install.exe` 都会变）。验收里“编出的产物和改前相同”照旧：本项目按 `mcp-release` 比。
- 完成（2026-12-18，Ferry 的会话；mcp 的会话交出 `mcp\`（它的第 63 项提交 `ef03e81` 之后）、不跑重任务，做完给它发了改过的命令）：
  - 根目录：`Cargo.toml`（10 个 crate、`resolver = "3"`、`[profile.mcp-release]`）、`Cargo.lock`（拷 mcp 的，离线补解析：34 个 crates.io 的包，名字、版本、校验和与两份旧锁文件的并集相同，没有重复的版本）、`.cargo\config.toml`（`target-dir = "target"`、`jobs = 4`、`RUST_TEST_THREADS = "4"`）、`.gitignore`（`/target/`）。两边的 `Cargo.toml`、`Cargo.lock` 删掉，`.cargo\config.toml` 只留别名；包名 `mcp-xtask`、`bridge-xtask`。
  - 两边 xtask 加 `util::workspace_root()`、`util::target_dir()`（有 `CARGO_TARGET_DIR` 时用它），和一个测试：测试程序自己就在 `target_dir()` 里（没有工作区时是红的）。各自的 `check` 只测自己的包（`-p`，不用 `--workspace`：它会把另一边的依赖特性合进来）。
  - 本项目：`dbmcp.exe` 从 `target\debug` 找（`check`、live 的客户端、`claude-code-check`、Codex 租约的提示）；`build-release` 和 `.pyd` 的发布构建用 `--profile mcp-release`，在 `target\mcp-release`；`.pyd` 的构建号改成对根目录的 `Cargo.lock` 求哈希（它的测试拷这份锁文件，另加一条：锁文件变了构建号就变），所以这次构建号会变一次。
    `bridge_cargo` 和 `tests/blender/item5a_scene.py` 原来一律设 `CARGO_TARGET_DIR=<bridge>\target`，改成只对 `..\bridge` 以外的 `--bridge` 文件夹设：快照照旧编进它自己的 `target`，`..\bridge` 用工作区的（新测试；一律设变量时它是红的）。`acceptance.md` 写了第 56 项之后的快照怎么做（从根目录整个 `git -C .. archive`，传它的 `bridge`）。
  - Ferry：`check` 测 `bridge-xtask`、`ferry-install`、`ferry-sha256`、`dbb-mailbox`、`dbb-format`；`pymodule`、`build-release` 用 `util::target_dir()`；synth 的样本写到根目录的 `target\synth-fixtures`（`tests/synth_fixtures.py`、`crates/dbb-format/tests/common/mod.rs`）。
  - 负向对照：跑检查前把旧的输出目录挪开（`mcp\build\rust` → `mcp\build\rust.old56`，`bridge\target` → `bridge\work\target.old56`），之后两处都没有重新生成。
  - 检查：mcp 的 `cargo xtask check` 退出码 0：Rust 338 个过（xtask 126 个，多了上面的测试），Python 每种 60 个，跳过 0/1/1，同改前；改了 `bridge_cargo` 后重跑：退出码 0，Rust 339 个（xtask 127 个），Python 同上；`cargo xtask build-blender-ext --out <临时文件夹>` 退出码 0，`mailbox.pyd` 按 `--profile mcp-release` 编（构建号 `0.2.0-8df5637bddff08f5`）。
    `build-release` 没跑（发布的事等用户要求），它的 cargo 命令在下面的产物对比里跑过。Ferry 的退出码 0：Rust 338 个过（多了上面的测试）、1 个忽略，Python 每种 190 个、不跳过，同改前。`cargo tree -p dbmcp` 没有 PyO3（`cargo tree -p dbmcp-pyd` 有 `pyo3 v0.30.1`，对照）。
  - 产物对比（`/Brepro`、固定的 `DBMCP_MAILBOX_BUILD`，每次编进新的目标目录；本项目改前 `--release`、改后 `--profile mcp-release`）：五个都和改前不是逐字节相同。
    - 大小：`dbmcp.exe` 1,818,624、`mailbox.pyd` 647,680 字节不变；`ferry-install.exe` 802,304 → 802,816、`_core.pyd` 2,150,912 → 2,151,424（各多 512）；`dbb_mailbox.lib`（DAZ 插件链的静态库）13,432,568 → 13,433,398。
    - 改前的提交在仓库外另签出一份再编，五个和第一次逐字节相同；改后编两次也相同：构建是确定的，和签出放在哪无关，差别只来自工作区的布局。
    - 原因：cargo 交给 rustc 的 79 条命令，把目标目录、签出目录、源码路径前多出的 `mcp\`/`bridge\`、本项目的配置目录名（`release` → `mcp-release`）和 cargo 的哈希换成占位符之后完全相同（`opt-level=3`、`codegen-units=1`、`strip=symbols` 等照旧）。31 个依赖的 `-C metadata` 哈希不变，我们自己的 8 个 crate 变了：cargo 按包相对工作区根的路径算这个哈希。
    - 嵌进去的路径：panic 位置里的源码路径多了一层，如 `mailbox\src\mailbox.rs` → `mcp\mailbox\src\mailbox.rs`、`crates\dbb-format\src\arrays.rs` → `bridge\crates\dbb-format\src\arrays.rs`。
      改后用 `--remap-path-prefix` 去掉这一层再编：`_core.pyd` 的大小回到改前，`mailbox.pyd` 只剩两个 hashbrown 版本的路径对调了位置，其余几个是同样的字符串换了顺序（crate 哈希变了，符号和代码的排列跟着变），`.lib` 里符号名中的 crate 哈希不同（如 `Cs7L9U74IykIP_11dbb_mailbox` → `CsaI3KtgtKq6c_11dbb_mailbox`），换成占位符后还差由它派生的 LLVM 符号后缀（`.llvm.<数字>`）和跟着变的成员大小、节的排列。差别里的路径只有 crates.io 的依赖和 `rust\src\server.rs` 这些两边都有的，换了位置。
    - DAZ 插件的 DLL 没重编：要 DS6 SDK 和一次 C++ 构建，它链的 Rust 部分就是上面的 `dbb_mailbox.lib`，CMake 调 cargo 的命令照旧（在 `bridge\daz\plugin\mailbox` 里 `cargo build --package dbb-mailbox --release --locked`，比较时照这条编的）。
  - 和验收不同的一处：验收写“和改前相同，或只差嵌进去的路径”，实际还差 crate 哈希，它由路径算出来，跟着路径变；编译设置、源码和依赖版本都相同。
  - 没改的：`bridge\.github\workflows\ci.yml` 第 102 行在 `bridge\` 里跑 `cargo check --locked --workspace --exclude dbb-format-py`：子目录里的 CI 本来不跑，Ferry 的 CI 随它第 16、38 项暂停，恢复时挪到根目录再改（第 55 项已记）。
  - 旧的输出目录（`mcp\build\rust.old56` 3.0 GB、`bridge\work\target.old56` 1.4 GB）留着，删不删问用户。`mcp\build\rust.old56`：12-18 用户在 mcp 的会话里答“移到回收站”，已移（8,597 个文件，3.01 GB）；`bridge\work\target.old56` 还没问。
