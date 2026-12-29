# Ferry 第 25 项：开发工具改用 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（25.1 2026-12-16，79b920e；25.2 2026-12-17，DazBlenderMCP 在它的 cc3f5a7 改用替代用法之后删掉 `tools/build_blender_ext.py`、`tools/validate.py`）：`tools/` 的构建和驱动脚本换成 `cargo xtask`；验收 2 的措辞按实测改（“已答复”第 40 条）。范围、验收和完成记录在 `history.md`。

## 25. 开发工具改用 Rust（R2）

- 范围：`tools/` 里不调宿主 API 的构建和驱动脚本，共 774 行：`check.py`（47）、`build_release.py`（182）、`build_daz_plugin.py`（103）、`blender_run.py`（96）、`blender_paths.py`（29）、`build_blender_ext.py`（53）、`daz_run.ps1`（264）。改成仓库根 Cargo 工作区里的 `xtask` crate（不进发布包），用 `cargo xtask <命令>` 跑（`.cargo/config.toml` 别名）。`validate.py` 和 `fake_ifacialmocap.py` 只是包着 `dbb_format` 的函数、给它的测试造数据，跟着 R3（第 29 项）走。
- 分两批，各自一次改动，每批的旧脚本当场删掉：
  - 25.1：除 `build_blender_ext.py` 外的六个。`build-release` 暂时调 `python -I tools/build_blender_ext.py` 组装扩展（它在 25.2 才换）。改 AGENTS.md 的命令表、`live-testing.md`、`acceptance-commands.md`、测试文件头的 “Run:” 行和 CI（ubuntu 上装 Rust 工具链，`cargo xtask check --require-blender`）；`tests/test_release.py`、`tests/test_blender_paths.py` 改写成 `cargo test`。
  - 25.2：`build_blender_ext.py`。它是 DazBlenderMCP 在用的公共接口（`assemble()`、`EXT_ID`；它的第 36 项写明照旧经 Python 调）：先把替代用法 `cargo xtask build-blender-ext --out <folder>` 写成文字发给它的会话，它改好后再删；`tests/blender/_ext.py` 改为由 `blender-run` 先组装扩展、经环境变量告诉测试。
- 依赖：开工时查最新稳定版；只用 `serde_json`、`flate2`、`windows-sys`，与 DazBlenderMCP 相同（zip 用 `flate2` 写，时间戳固定）。
- 收益：开发工具只剩 Rust，与第 22 项共用工作区；`daz_run.ps1` 的进程、注册表和文件比对有了单元测试。代价：CI 多装 Rust 工具链（ubuntu，约 1 分钟，可缓存）；Python 单元测试仍要 Python，`cargo xtask check` 只是换了启动器；在 Blender 里跑的测试本来就是 Python。
- 验收：
  1. 每个子命令做的事与旧脚本相同：`build-release` 打出的发布包与旧脚本打的逐文件相同（zip 里的时间戳除外），审计照旧；`check` 跑出同样的测试数，并跑 `cargo test`；`blender-run` 在 5.2、5.3 各跑通一个合成测试；`daz-run` 在独立 DAZ 实例里跑一次冒烟脚本并清理干净；`build-daz-plugin` 编出的 DLL 与旧脚本编的一样能过 C++ 测试。
  2. 负向对照：`daz-run` 对 DazScriptServer 设置和令牌的比对、对新增 `Studio6 [*]` 文件夹和注册表键的归属判断，用假快照的单元测试证明会报错（不碰真实设置）；zip 里写错一个 CRC 时 Python 的 `zipfile.testzip()` 报错；Blender 的 `extension validate` 只在 `blender_manifest.toml` 的 CRC 错时报错（2026-12-16 实测，记为实测结果；2026-12-17 由“Blender 的 `extension validate` 报错”改，用户批准，“已答复”第 40 条）。
  3. `git grep` 不再有旧脚本名（`history.md` 等归档文字除外）；CI 的命令在本机跑通（推送日才看 CI）。
- 25.1 已完成（2026-12-16，79b920e）：`xtask` 的 `check`、`blender-run`、`daz-run`、`build-daz-plugin`、`build-release` 五个子命令，旧的六个脚本已删；验收结果在 `history.md`。验收 2 的 Blender 那一半前提不成立（`extension validate` 只查清单的 CRC），2026-12-17 按实测改了措辞（“已答复”第 40 条）。
- 25.2 现在可以开工（2026-12-17 只读核对 DazBlenderMCP 的规划第 36 项）：它在等这边发替代用法，收到后“插在当前项之前改，工作量小”。它在用的：`tests/blender/item*_scene.py` 的 `assemble()`、`EXT_ID`，`tests/daz/accept_item12.py`、`accept_item19.py`、`accept_item24.py` 和 `xtask/src/accept/blender5a.rs`–`blender5c.rs` 里“`tools/build_blender_ext.py` 在不在”的判断。29.2 也要换掉它用的两处（`schema.py` 的版本行、`tools/validate.py`），两项的替代用法可以一次发过去，它只改一轮。
- 25.2 进度（2026-12-17）：替代用法已和 29.2 的两处一起发给 DazBlenderMCP 会话，它回复等这边发一个提交号（25.2 和 29.2 都进 main 之后），收到后四处一次改完，再把它的提交号发回来。
  Rust 版 `cargo xtask build-blender-ext [--out <folder>] [--zip]`（`xtask/src/blender_ext.rs`）已接上：`blender-run` 先组装一次、经 `DBB_EXTENSION` 告诉 `tests/blender/_ext.py`，`build-release` 和 CI 改调它，测试改写成 `cargo test -p xtask blender_ext`。`tools/build_blender_ext.py` 和 `tests/test_build_blender_ext.py` 本仓库已不再用，只为 DazBlenderMCP 留着，等它发回提交号后一起删，验收 3 到那时才算完。
- 25.2 已完成（2026-12-17，提交“Remove the Python tools DazBlenderMCP no longer uses”）：DazBlenderMCP 在它的 cc3f5a7 改用了四处替代用法（`cargo xtask build-blender-ext --out`、`xtask/src/blender_ext.rs` 在不在、`schema.rs` 的版本行和三个列表、`cargo xtask validate`），它的 `cargo xtask check` 通过，`accept blender 5d` 在 5.2.6、
  5.3.1 上 31/31（对着本仓库 ec36b75 的快照）。随后删掉 `tools/build_blender_ext.py`、`tests/test_build_blender_ext.py`（3 个测试）和 29.2 留下的 `tools/validate.py`，AGENTS.md 公共接口里的“留到它改完”两处改成已替换。验收 3 完成，第 25 项全部完成。

## 25.1 开发工具改用 Rust：完成记录（范围和验收在 `plan.md` 第 25 项）

- 25.1 已完成（2026-12-16）：`xtask` crate 有 `check`、`blender-run`、`daz-run`、`build-daz-plugin`、`build-release` 五个子命令（`blender_paths.py` 并进 `xtask/src/blender.rs`），旧的六个脚本和 `tests/test_release.py`、`tests/test_blender_paths.py` 已删，它们的 11 个测试改成 `cargo test`（共 30 项）；`build_blender_ext.py` 去掉对 `blender_paths` 的引用，自带 Blender 5.3 的路径规则到 25.2，`ExtensionTest` 暂放 `tests/test_build_blender_ext.py`。验收结果：
  1. 0.4.0 发布包新旧各打一次（`--no-blender-build`，原包先移开、打完放回，哈希核对未变）：文件夹 18 个文件哈希全同，zip 18 项内容全同，只差时间戳（新的固定为 1980-01-01），两边审计都通过；`check` 先跑 `cargo test`，再在三个 Python 下各跑 366 个单元测试（原 375，减去移到 Rust 的 11 个，加 2 个）；`blender-run` 在 5.2.6、5.3.1 跑通 `test_vertex_cache_synth.py`；
     `daz-run` 跑 `tests/daz/export_no_env.dsa`（实例 NoEnv）退出 0，跑 `tests/daz/probe_paths.dsa` 带 `--then` 退出 1（结果里的两项探测错误与 12-05 旧驱动的那次相同），两次实例文件夹和注册表键都已删、`newItems` 为空、DazScriptServer 设置和令牌未变、`RecentFiles.txt` 已还原；`build-daz-plugin` 编出的 DLL 与旧脚本编的同样大小（108032 字节），C++ 测试 11 项全过，样本过 Python 校验。
  2. 负向对照：假快照单元测试证明共享设置或令牌变了会让运行失败、只认 `Bx<Name>` 为本次实例（`Mc*`、`Zh*`、别的 `Bx*` 只列不删）；把比对、归属判断、CRC 写法或 CRC 检查改坏后对应测试都变红；有 `DAZStudio.exe` 进程时退出 3。zip 写错 CRC：Python 的 `testzip()` 都报错；Blender 的 `extension validate`（5.2.6、5.3.1）只在 `blender_manifest.toml` 的 CRC 错时报错，别的文件 CRC 错照样通过，因为它只读清单（`platform-facts.md` “Zip files”）。这一半验收的前提不成立，记为实测结果，验收措辞待用户确认。
  3. `git grep` 只剩本文件和 `history.md` 里描述被替换脚本的文字；CI 改为装 Rust 稳定版、缓存 `target`、跑 `cargo xtask check --require-blender`，本机跑通，`python -I tools/build_blender_ext.py --zip` 也跑通（`dist` 里的 0.4.0 扩展包先备份、跑完放回）；CI 本身等推送日。
