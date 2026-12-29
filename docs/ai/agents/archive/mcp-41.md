# mcp 第 41 项：Rust 代码精简

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Rust 代码精简，前两批：`truthy` 6 份合成一份，`lean`、日期换算、安装程序和服务器里的重复各合成一处，`call_app` 拆开；净删 112 行，补了 5 条测试（`1ec36de`、`7d223ef`）。第三批（实测驱动的共用骨架）变成根目录 68.1。
- 规则（当时的 `protocol/SPEC.md`）：M14
- 验收记录：单元测试和负向对照

## 41. Rust 代码精简

- 范围：`rust/src`（12-16 共 7,755 行），重点 `installer.rs`（2,900 行）、`server.rs`（1,399 行）。第 30 项是照 Python 逐段移植的，按 Rust 的写法合并重复、拆过长的函数，照第 18、23 项的做法。
- 验收：行为不变：金样不变（第 40 项之后的）、全部测试照过，不改断言；报告删了多少行；审阅发现的缺陷另列，由用户定修不修。
- 2026-12-17 加（调研第二十五节只读扫的，2026-12-17 确认）：先合并这五处：读配置、解析登记的循环（`installer.rs` 的 `Client::install`、`uninstall`、`registered`）；骨架相同的安装和卸载三对（DAZ、Blender、Claude Code）；安装记录里读字符串数组三遍、“正在运行的 exe 挪到一边”两遍；跨文件重复的小函数（`py_str` 三份、`days_from_civil` 两份，`toml_header`/`toml_path` 和 `toml.rs` 的 `parse_key`）；
  `server.rs` 里选实例、查忙三处，失败转结果两处。已知的缺陷候选：`truthy` 有两份、含义不一致（`installer.rs` 把空数组、空对象和 0.0 当真，`server.rs` 当假），开工时查清各自的调用处再报给用户定。

- 2026-12-17 晚记：`rust/src` 现在 6,450 行（第 40 项删了 `pyjson.rs`，第 42 项把信箱、记录和 `text` 挪进 `mailbox/`），`installer.rs` 2,904 行、`server.rs` 1,392 行。
- 2026-12-17 晚起草、同晚确认（候选 l）：范围扩到 `mailbox/src`（5 个文件 2,388 行）和 `xtask/src`（51 个文件约 1.88 万行：实测驱动是逐段照 Python 移植的，各驱动的 `window_run`、收尾检查各写各的）。排在第 37、52 项之后，这样精简的是全部移植完的代码。
  - 做法：先用重复代码检测工具扫一次（一次性，不进仓库，见调研第二十六节：`npx jscpd@5.4.4`，格式 `rust`，约 10 MB 的下载，先问；要函数级的第二意见再 `cargo install cargo-dupes`，编译算重任务），按扫出的重复从大到小合并；`xtask` 的实测驱动只合并共用的骨架，不改检查名、顺序和判断（改了就要重跑那一项的实测，按项列出、照做）。
  - 验收另加：`xtask` 的单元测试照过；合并了共用骨架的实测驱动各在隔离环境里重跑一次，检查名、顺序、结果和合并前的记录逐条相同。
- 2026-12-18 加（调研第二十七节，草稿，待确认）：
  - 排在根目录规划的第 56、57 项之后：第 56 项改 xtask 的包名和输出路径，第 57 项把 SHA-256、zip、Windows 辅助、daz-run 挪进共用的 crate，精简的是挪完以后的代码。
  - 重复代码只用 `npx --yes jscpd@5.4.4`（Windows 二进制约 9.3 MB，下载前问；`--format rust --mode weak --ignore-identifiers --max-gap-lines 2 --similarity 0.8`，报告写进会话的临时文件夹），不再用 cargo-dupes（2 月以后没更新，有把不同代码报成完全相同的缺陷，还要编译）。另用 Clippy 一次性开几条检查（`CLIPPY_CONF_DIR` 指向临时文件夹，不改仓库的配置；Clippy 要编译，算重任务）。
  - 预扫得到的（12-18）：Blender 驱动的 `window_run` 7 份、`background_phase` 5 份，`run.ready(&inst, 120.0)` 15 处、`Client::new(&root` 16 处；`py_literal` 2 份、`same_path`、`same_file` 各 4 份、`days_from_civil` 3 份；`truthy` 6 份，安装程序那份和其余五份含义不同。上面 12-17 写的 `py_str` 三份现在只剩一份；`xtask/src` 现在 60 个文件 23,604 行。
- 进展（2026-12-18，开工时用户答了两件，见文末“已答复（2026-12-18，第 41 项开工）”）：
  - 扫描：`npx --yes jscpd@5.4.4 --format rust --mode weak --ignore-identifiers --max-gap-lines 2 --similarity 0.8`，扫 `rust/src`、`mailbox/src`、`xtask/src`、`pyd/src` 和根目录的 `crates\`（72 个文件 35,999 行），找到 197 处重复、1,670 行（4.64%），报告在会话的临时文件夹，不进仓库。大头在 `xtask/src/accept` 的实测驱动；`rust/src`、`mailbox/src` 里只有零星几处。
  - 第一批（服务器、安装程序、信箱 crate）：
    - `truthy` 6 份合成 `mailbox/src/text.rs` 一份，照 Python 的含义（用户定的；安装程序那份原来把空数组、空对象和 0.0 当真，调用处只读 Blender 探测脚本给的 `True`/`False`，行为实际不变）；`xtask` 的 `live` 和黑盒测试的 `common` 转引它。
    - 规则 S20 的 `lean` 两份（`rust/src/content.rs`、`xtask/src/live/mod.rs`，后者原来因为用不了服务器的模块才另写一份）合成 `text.rs` 一份，测试用例并在一起。
    - 安装程序的日期换算改用信箱 crate 那份（`mailbox::civil`、`days_from_civil`）；黑盒测试 `rust/tests/installer.rs` 里那份照旧留着：它是算期望值的独立参照。
    - 安装程序：读安装记录里的列表三处合成 `listed`；`Client` 读配置文件里的登记三处合成 `servers_in`；DAZ 插件装、卸时“没权限就弹 UAC”合成 `as_admin`；Blender 扩展的装、卸命令合成 `blender_extension`。
    - 服务器：选实例两处（本 app 的 `instance`、另一个 app 的 `peer`）合成 `pick`，查忙和查工具合成 `ready`；`send_to_blender`/`send_to_daz` 两步的失败合成 `failed`（工具报错和 isError 的结果原来就以同一段文字到模型那里）。
    - 没合并的：`listener.rs` 的重复都是测试开头的两行，合并省不了几行，还要动规则测试；`win::civil` 和信箱 crate 的 `civil` 各一份（信箱 crate 也编进 `mailbox.pyd`，不为这十几行加依赖）。
    - 行数：改到的 9 个文件非空行 7,550 → 7,438（净删 112 行）；`rust/src` 6,100 → 5,980 行，`xtask/src` 22,342 → 22,256 行，`mailbox/src` 2,483 → 2,596 行（多的是挪进来的两个函数和测试）。
    - 检查：
      - `cargo xtask check` 全过：Rust 349 条（原 347 条：挪走 1 条重复的 `lean` 测试，新加 3 条），Python 三种各 60 条；金样（`parity`）不变。
      - 负向对照：把合并出的 7 处各改坏一处，5 处有测试变红。`listed` 原来没有测试，补了一条，补后改坏也变红。
      - `blender_extension` 拼的命令行原来就没有自动测试（安装程序的测试里 Blender 只是个空文件）。一次性核对：编一个记录参数的替身 `blender.exe`，在临时目录里装、卸各一次，收到的参数和改前的写法逐项相同；改坏它（去掉 `--background`）时核对也能看出来。
  - 第二批（12-18，提交见 git log）：
    - 拆过长的函数：`server.rs` 的 `call_app`（115 行）拆出选目标实例的 `target` 和隔一阵清理一次信箱的 `sweep_now_and_then`。其余超过 60 行的（`installer.rs` 的 `main` 是一路往下的参数解析，`toml.rs` 是照 `tomllib` 移植的解析器）不拆。
    - `xtask`：读 `Cargo.toml` 版本号的三份（`fakeapp`、`pyd`、`release`）合成 `release::crate_version`；`license_headers` 读文件再查头的循环两份合成 `problems`。
    - 规划 12-17 点名、第一批没合的：Claude Code 的装、卸不是同一个骨架（装时不看 `claude mcp remove` 的退出码，装完统一核对），合了就改了行为；`toml_header`/`toml_path` 照的是 Python 安装程序的正则逐行扫，`toml.rs` 的 `parse_key` 照的是 `tomllib`，两者对带转义的键结果不同，也不合；“正在运行的 exe 挪到一边”早已是一个 `aside`。
    - 补的测试：服务器发送前清理信箱（规则 M14，“至多每分钟一次”的两半原来都没有服务器这一层的测试，改坏任一半都变红）；`problems` 报出每个坏文件和读不了的文件（原来的循环改成什么都不报也照样全绿）。
    - 检查：`cargo xtask check` 全过，Rust 351 条、Python 三种各 60 条，金样不变；4 处负向对照都变红。
    - 行数：6 个文件 +81/−50，多的是两条测试和拆出来的两个函数的文档；生产代码本身持平。
  - 剩下的是实测驱动的共用骨架（第三批）：jscpd 扫出驱动之间 149 处重复、1,363 行，最大一处 37 行，多数 8–20 行，散在约 25 个驱动里；合并后按规划要逐项重跑实测。
  - 第三批 12-18 问过，用户答“做，但是现在先不做，我累了，想休息了”（见文末“已答复（2026-12-18，第 41 项第三批）”）：下次开工先做它，开工时先问范围（问时给的做法写在那一节），再告诉 bridge 那边要占用 Daz 和 Blender。第 41 项做完之前不开始第 64 项。
  - 2026-12-18 起（用户确认根目录第 66–74 项，根目录待答问题 AQ）：第三批变成根目录第 68.1 项，只动 `xtask`，不用等别的项；开工时照旧先问范围。根目录 68.2 把两个 xtask 合成一个时连同它一起挪。第 64 项排在 68.1 之后。
