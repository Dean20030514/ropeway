# mcp 第 52 项：`test_daz_tools.py` 改成 Rust 测试

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：`test_daz_tools.py` 改成 `rust/tests/daz_tools.rs`：40 个测试、622 条断言一一对应，9 处负向对照两版变红的测试相同（`2543ae2`）。
- 验收记录：对照表见历史

## 52. `test_daz_tools.py` 改成 Rust 测试（Rust 重构候选，排在第 37 项之后）

- 范围：`tests/test_daz_tools.py`（2,066 行）经 Node 跑 DAZ 工具脚本（`dbmcp_tools.dsa`，代替 DAZ 的是 `daz_stub.js`）、对照结果。改成 Rust 测试，起 `node` 跑同一个桩和脚本，删掉 Python 版；没有 `node` 时照旧跳过。参数检查的参照：Rust 版直接用服务器的 `catalog`（`#[path]` 引进来），`tooldefs.py` 留给 `test_blender_ext`。
- 验收：测试和断言一一对应（对照表写进进展），不删、不放宽；负向对照照 Python 版当时的各改一处变红；`cargo xtask check` 全过。
- 2026-12-18 加（调研第二十七节）：Python 版 `DazScriptTest` 37 个（没有 node 时跳过）、`CatalogTest` 3 个，621 个断言；每次调用写 `case.json`，`node daz_stub.js dbmcp_tools.dsa case.json`，60 秒限时，要求退出码 0、stdout 是一个 JSON。
  - Rust 版一个 Python 方法对一个 `#[test]`；没有 node 时打印一句后提前返回（libtest 没有运行时跳过）；限时照 `xtask/src/util.rs` 的 `run_fed`；`catalog` 照 `xtask/src/main.rs` 用 `#[path]` 引进来。
  - 对照表里要写明的出入：catalog 的报错里参数名用双引号、`tooldefs.py` 用单引号（3 条预期文字）；Python 里 `2 == 2.0`、serde_json 里不等，数值一律按 `as_f64` 比（7 处）；没有正则 crate，10 处正则改成手写判断（不用 `catalog::search`：它对编不出的模式返回真）；stdout 按 UTF-8 解码。
  - 不碰 Cargo 文件，排在根目录规划的第 56 项（Ferry 的会话做）之前。
- 2026-12-18 完成：
  - `tests/test_daz_tools.py`（2,066 行，不算空行，下同）改成 `rust/tests/daz_tools.rs`（2,902 行），Python 版删掉；`tooldefs.py` 去掉只有它用的 `DAZ_ENV_MODES`。Rust 版用服务器的 `catalog`（`#[path]` 引进来，它自带的 3 个单元测试也编进这个测试程序，共 43 个）。改了指向旧文件的地方：`AGENTS.md`（第 59 项那句现在说的是 Rust 版）、`SPEC.md` 的 D19、`daz_stub.js`、`xtask/src/accept/daz5d.rs` 的注释。
  - 对照表：40 个测试同名一一对应（Python 的方法名就是 Rust 的函数名）；断言 622 条一一对应：测试体里 618 条，每个测试的条数相同（脚本按测试逐个数过，写法不同的两处 `assertAlmostEqual` → `assert_almost_equal`、`keys.get("Still")` → `check(&keys["Still"], …)` 逐条看过），辅助函数 `run_tool`/`ok`/`text`/`error` 里 4 条（规划写的 621 没算 Python 的那一处裸 `assert`）。点名的规则 26 条、52 处，两边相同。
  - 和 Python 版的出入（都不放宽）：目录的参数检查报错里参数名用双引号（`check_arguments` 的预期文字）；数值按值比，两个整数直接比、否则按 `f64`，布尔不等于数（Python 里 `True == 1`）；正则改成手写判断（时间戳、16 位十六进制、`DbmcpPlugin.cpp` 里工具名的解析）；`assertAlmostEqual` 照样把差值舍到 7 位小数，差值恰好是 0.5e-7 时 Rust 的 `round` 判不等、Python 的 `round`（四舍六入五成双）判相等，只会更严；`subTest` 改成循环，第一处失败就停；
    `case.json` 写成紧凑的 UTF-8（桩用 `JSON.parse` 读，和原来等价）；只在 `PATH` 里找 `node.exe`（Python 的 `shutil.which` 还认 `PATHEXT`）。原来就有的空检查照原样留着：`set_environment` 的模式列表和 `render_image` 的 `max_seconds` 上限是和同一份 JSON 里读出的值比（Python 版比的 `tooldefs` 常量也是从那份 JSON 读的）。
  - 测试：`cargo test --package dbmcp --test daz_tools` 43 个全过（5.6 秒），没有警告；`PATH` 去掉 Node 后 37 个脚本测试都说“跳过”、3 个目录测试和 3 个单元测试照跑。
    负向对照 9 处（关掉原始脚本开关、相机排到灯光前、先按标签再按名字找节点、出错时不撤销、不查全黑帧、时间轴不恢复播放范围、载入种类去掉 `shape`、目录里 `max_size` 上限 1568 → 1567、插件的工具名单少 `frame_camera`），每处在 Python 版和 Rust 版上各跑一遍：都变红，变红的测试两边完全相同（共 18 个测试次）；改前基线两边全绿。删掉 Python 版后 `cargo xtask check` 全过：Rust 测试都过，Python 本机 3.15.3、Blender 5.2、5.3 的 3.13.13 各 59 条（少了这 40 条），Blender 的两种各跳过原有的 TOML 1.0 一条；第 59 项留着没跑的这次检查也就跑过了。
