# mcp 第 37 项：黑盒测试改成 Rust 集成测试

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：对着 exe 的黑盒测试和实测驱动改成 Rust：单元级五批（`20e6fc7`–`7f92cf1`，`rust/tests/*.rs`），实测驱动十六批（`cargo xtask accept <side> <item>`，`0cc5fcb`–`2865755`）；每批和 Python 版的记录逐条比过、有负向对照，并删掉对应的 Python。`tests/` 里剩宿主语言的部分（`test_daz_tools.py` 由第 52 项在 12-18 改成 `rust/tests/daz_tools.rs`）。
- 验收记录：各批的记录见历史

## 37. 黑盒测试改成 Rust 集成测试（单独一次改动，可分批）

- 范围：对着 exe 的单元级黑盒测试约 3,000 行：`test_server`、`test_send`、`test_stdio`、`test_parity` 和 `parity_session.py`（金样不变）、`test_installer`、`test_tool_definitions`（含写 `tool_schemas.json` 的 `--update`）、`test_release`（随第 36 项进 xtask），以及只给它们用的辅助（`exe_server.py`、`long_call.py`、`tooldefs.py` 的相应部分）→ `rust/tests/*.rs`。分批时每批交付那部分的 Python 已删掉。
- 2026-12-11 扩大（用户选“第 37 项一并改”，待答问题 Y）：实测验收的驱动和检查脚本（`tests/blender/accept_*.py`、`claude_item11.py`，`tests/daz/accept_*.py`、`check_*.py`，`tests/install/*.py`，和它们用的 `mcp_client.py`、`anim_preset.py`、`tooldefs.py` 等，约 1 万行）也改成 Rust（`xtask` 的子命令或 `rust/tests` 里默认跳过的实测）。
  宿主语言的留着：在 Blender 里运行的场景脚本（`tests/blender/*_scene.py`，要 `bpy`）、DAZ 脚本（`tests/daz/*.dsa`）。验收另加：每项实测用新的 Rust 驱动重跑一遍（第 2–5d、9、11–13、19、22、24、25、29 项和第 6 项，Blender 5.2.6、5.3.1；2026-12-16 随第 39 项从 5.2.5 改），结果和最近一次 Python 驱动的记录逐项对上；这一批按实测项分批交付，每批删掉对应的 Python。代价：工作量约是只改单元级黑盒测试的三倍，重跑实测要好几个小时的 DAZ 和 Blender。
- 留 Python 的：Blender 扩展和它带的模块的测试（`test_blender_ext`、`test_mailbox`、`test_records`、`test_pyrun`：要在 Blender 自带的 Python 上跑）；DAZ 工具脚本的 Node 测试（`test_daz_tools`）；`test_spec_sync`、`test_license_headers`（查文档和文件头，不是黑盒测试）；`test_toml_cases.py`（用 Python 的 `tomllib` 当参照录 `toml_cases.json`，参照只能是 Python）；假 DAZ/Blender `fakeapp.py`（它代表 Python 的 Blender 端，用的就是扩展里的 `mailbox.py`，Rust 测试起它，所以跑测试仍要 Python）。
  - 2026-12-17 改（2026-12-17 确认；用户在对话里选“并进第 37、42 项”）：`test_spec_sync.py`（100 行）、`test_license_headers.py`（94 行）只查文档和文件头、不调宿主 API，按全局约定“编程语言”也改成 Rust 测试，随本项删掉 Python 版（`test_spec_sync` 照旧扫剩下的 Python 测试和新的 Rust 测试）；`fakeapp.py` 改到第 42 项。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：规划没写到的一笔：现在的 Python 黑盒测试在测试进程里直接起 Python 的 `mailbox.Listener`（`test_server` 13 次自定义 `tools=`、直接调 `mailbox.*` 27 次，`test_send` 11、9 次，`parity_session` 起 3 个），Rust 这边只有服务器那一半的信箱代码。第 42 项先做的话，Rust 测试直接在进程里用它做出的监听端；
  照原顺序的话，要先把 `fakeapp.py` 扩成能按脚本给处理函数、伪造进程号、同时起多个实例的子进程（到第 42 项再删）。顺序见待答问题 AE。金样重写开关改用环境变量（libtest 不认 `-- --update`）；实测驱动的 Rust 客户端多线程并发调用，用 `Mutex` 加 `Condvar`，Blender 和检查脚本的进程用 Drop 守卫和 Job Object。
- 做法：`CARGO_BIN_EXE_dbmcp` 起 exe，读线程按 id 等回复；每个测试一个临时目录；金样比较带重写开关；只用标准库和现有三个 crate（不加开发依赖）；测试名带规则编号，`test_spec_sync` 照旧扫 Rust 测试。
- 验收：移植前后测试和断言一一对应（对照表写进进展）；不删测试、不放宽断言；负向对照：照 Python 版当时的负向对照各改一处，Rust 测试变红；`cargo xtask check` 全过。

- 进展（2026-12-17；各批的做法、对照表、负向对照和与原版的出入原样移到了 `plan-history.md`）：
  - 单元级黑盒测试五批全部改完，`tests/` 里对着 exe 的 Python 测试已经没有了：查文档和文件头（`20e6fc7`）、stdio 和对照会话（`19875c4`）、工具定义（`58277ab`）、服务器和两步发送（`ff65153`）、安装程序（`7f92cf1`）。
  - 实测驱动十六批，命令是 `cargo xtask accept <side> <item>`（运行中的 DAZ 检查是 `accept daz-check <项>`），检查名和顺序照原样，每批都和 Python 版的记录逐条比过：Blender 第 3、4b、46、9a、11、13、29、22、5a–5d 项（`0cc5fcb`–`aa78020`），DAZ 第 2、4a、11、13、22、5a–5d、9b、29d 项（`0c884ee`–`56f2b79`），DAZ 第 12、25、33、34 项（第十三批，`4a70e13`）、第 24 项（第十四批，`980f375`）、第 19 项（第十五批，`c42a065`）、第 6 项安装验收（第十六批），四批见下。
  - 第十三批（2026-12-17，DAZ 第 12、25、33、34 项）：
    - 做了什么：`tests/daz/accept_item12.py`、`accept_item25.py`、`accept_item33.py`、`accept_item34.py` 和 `check_item25.py`、`check_item33.py`、`check_item34.py` 改写成 `xtask/src/accept/daz12.rs`、`daz25.rs`、`daz33.rs`、
      `daz34.rs`（`cargo xtask accept daz 12|25|33|34 [--bridge <repo>] [--blender 5.2|5.3] [--repo-scripts]`，运行中的检查是 `accept daz-check <项>`），检查的名字和顺序照原样。四项共用的驱动、在检查里起 Blender 的 `Side`（一次性 profile 和临时文件夹，收尾查用户的 profile、`quit.blend` 和别的 Blender）、等 `wait_for_job` 的长调用 `long_on` 在 `daz12.rs`；
      第 25 项的 `Fig` 和姿势比较给第 33、34 项复用。`live/blender.rs` 加了在指定目录建运行的 `Run::at`，`blender5b.rs` 的形态键常量改成模块内公开。删掉上面七个 Python 文件、只剩它们在用的 `check_item5b.py` 和 `tests/blender/accept_item5b.py`，以及没有导入者的 `tests/long_call.py`（共 1,257 行，数非空行，同上面的“剩下的”）；
      `check_item12.py` 删到第 19、24 项还用的部分（245 → 135 行），`accept_item24.py` 自己带上 `BLENDERS`。Rust 四个文件 1,365 行。文档：acceptance.md 四行，三个 Python 文件的说明，`item5a_scene.dsa` 一处注释。
    - 对照：同一个插件（`CAE1FCAD`），Bridge 用 Ferry `1559cab` 的 `git archive`（`work/bridge-1559cab`，它的 `_core.pyd` 在副本里编，输出目录也在副本里），每次起一个隔离 Daz 和一个一次性 profile 的 Blender。
      第 12 项 33 条（5.3，`work/daz-runs/item12-20261217-174055.json`），第 25 项 5.3、5.2 各 35 条（`item25-20261217-174240.json`、`item25-20261217-174414.json`），第 33 项各 39 条（`item33-20261217-174542.json`、`item33-20261217-174706.json`），第 34 项各 47 条（`item34-20261217-174844.json`、`item34-20261217-174949.json`），全过。
      和最近一次 Python 记录（第 12、25 项是 12-08 的 `item12-20261208-022435`、`item25-20261208-230235`，第 25 项 5.2 那份已不在 `work` 里，也和它比；第 33、34 项是 12-16 的四份）逐条同名、同序、同结果，记录的键和调用的工具序列相同；第 33 项读到的 17 个形态组和各滑块拨到 1 时网格的位移、第 34 项相机的偏差（都是 0）也相同。12-08 的 Python 记录少 `blender`、`repo_scripts` 两个顶层键，删前的 Python 驱动已经记它们。
      第 33 项挑的两个滑块今天在 5.3、5.2 上都是 Kat、Amala，12-16 的 Python 在 5.3 上是 Kat、Amala，在 5.2 上是 Amala、Kat：两边都按 Blender 里滑块列表的顺序取前两个，顺序随导出变，不是移植造成的。每次都由驱动删掉了实例目录和注册表键；跑之前告诉了 Ferry 会话。
    - 负向对照：每个模块改坏一条预期，各起一次 Daz（Blender 5.3）：第 12 项 DAZ 读到的形态值预期加 0.05、第 25 项整体平移的预期从约 30 cm 改成约 40 cm、第 33 项拒绝理由里找的文字多一个词、第 34 项撤销后渲染尺寸的预期换成横屏的，都只有那一条变红、退出码 1（`item12-20261217-175106.json`、`item25-20261217-175204.json`、`item33-20261217-175308.json`、`item34-20261217-175420.json`），已还原并重新编译（还原用的是改之前的备份，哈希一致；复制保留了旧的修改时间，cargo 一开始没重编，改了时间后重编）。
    - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
  - 第十四批（2026-12-17，DAZ 第 24 项）：
    - 做了什么：`tests/daz/accept_item24.py`、`check_item24.py` 改写成 `xtask/src/accept/daz24.rs`（`cargo xtask accept daz 24 [--before <commit>] [--bridge <repo>] [--blender 5.2|5.3]`，运行中的检查是 `accept daz-check 24`），46 条检查的名字和顺序照原样；比较的部分（叶子、S20 可省的键、B3 的截断、`json.dumps` 的写法）照原版，单元测试的用例拿 Python 原版函数跑过、结果相同。
      “改前”的服务器仍是 `c524579` 的 Python 服务器（`git archive` 出来的旧代码，作为对照基准，属于全局约定里“关键依赖只有别的语言有”）。`daz5a.rs` 加了带任意 daz-run 参数的 `drive_mode_with`（`--scripts-folder`），`load_shirt` 返回衣服的路径；`live/client.rs` 加了用别的命令起服务器的 `Client::command`。删掉这两个 Python 文件和只剩它在用的 `tests/daz/accept_item5a.py`（共 392 行，数非空行）；Rust 481 行。文档：acceptance.md 一行和开头一段，`daz_run.rs` 一处注释，三个 Python 文件的说明。
    - 和原版的出入：Blender 那半“改前”的加载方式。原版把 `c524579` 的 `tools.py`、`check.py` 作为今天扩展包里的子模块加载；第 42 项（今天）把扩展的 `dbmcp.mailbox` 换成了 Rust 的 `mailbox.pyd`，没有 `ToolError`，旧 `tools.py` 导入失败。今天用 Python 版跑，DAZ 那半全过、Blender 那半 11 次“改前”调用全失败（34 过 12 不过，`work/daz-runs/item24-20261217-180024.json`）。
      改成把 `c524579` 的整个扩展连同它那时的 `dbmcp` 包（纯标准库）作为一个独立的包加载（不跑它的 `__init__`，不注册），“改前”的回答完全由旧代码给出，不再和今天的模块混用（12-08 那次是旧 `tools.py`、`check.py` 配当时的其他模块）。先在 Python 版里这样改了再跑：46 条全过（`item24-20261217-180329.json`），检查名和顺序与 12-08 的记录（`item24-20261208-225305.json`）一致；总长度 124,754 → 45,774（短 63.3%；
      12-08 是 124,907 → 47,945，61.6%），DAZ 22,429 → 17,190，Blender 102,325 → 28,584。然后照这个做法移植。
    - 对照：同一个插件（`CAE1FCAD`），Bridge 用 `work/bridge-1559cab`，Blender 5.3。Rust 版和今天改过的 Python 版逐条同名同序；22 次调用改前改后的字符数和丢失项、Blender 的物体列表、三组总数、50 次调用的工具和服务器、记录的键都相同。
      前两次 Rust 运行（`item24-20261217-180905.json`、`item24-20261217-181345.json`）都只有最后一条 “Blenders this run did not start are still running, untouched” 不过：DazBlenderBridge 会话在连续跑它的 Blender 后台测试（`test_ifacialmocap_synth.py`、`test_rigify_hands_synth.py`），开始时在跑的那个中途自己退出了；
      用户在对话里选“请 Ferry 暂停后重跑”：Ferry 会话暂停后重跑，46 条全过（`item24-20261217-181731.json`），与 Python 记录的上述各项都相同。验收说明开头写了这一条：起检查时不要有别的 Blender 在跑。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
    - 负向对照：把目标临时改成 70%，只有“at least 70% shorter”一条变红，退出码 1（`item24-20261217-181922.json`），随后还原。
  - 第十五批（2026-12-17，DAZ 第 19 项）：
    - 做了什么：`tests/daz/accept_item19.py`、`check_item19.py` 改写成 `xtask/src/accept/daz19.rs`（`cargo xtask accept daz 19 [--bridge <repo>] [--versions 5.2,5.3]`，运行中的检查是 `accept daz-check 19`），80 条检查的名字和顺序照原样；
      两台 Blender 各自的 `DBB_MAILBOX`、在 `checkSeconds` 前结束本检查起的 Blender 的看门狗、按步骤和按 Blender 分别兜住失败（只有 start、load_figure、load_shirt、simulate 失败才停）都照原版。`daz.rs` 加了 `daz_within`（dForce 模拟要等得更久）和驱动共用的内容库检查 `Driven::content_check`（从 `daz22.rs` 原样挪过来，第 22 项改用它）；
      `daz12.rs` 读 Blender 的三个函数改成按客户端调用（`py_on`、`state_on`、`after_undo_on`）；`daz24.rs` 的 `py_repr` 公开，用来拼 Python 代码。
      删掉这两个文件和只剩它们在用的 `tests/daz/check_item12.py`、`check_item5a.py`、`accept_item2.py`，Blender 侧的 `tests/blender/accept_item3.py`、`accept_item4b.py`、`accept_item5a.py`（8 个文件 1,634 行，数非空行），`tests/daz` 下不再有 Python；Rust 951 行。文档：acceptance.md 一行，SPEC.md 一处引用，`item4b_scene.py`、`item5a_scene.py`、`item19_scene.dsa`、`mcp_client.py` 的说明。
    - 和原版的出入：两台 Blender 的窗口错开摆（原版传了位置参数但没用上，两个窗口叠在一起）；Blender 服务器的客户端名是 `live-check-<版本>`（原来 `check_item19-<版本>`）；其余与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
    - 对照：插件 `CAE1FCAD`（装的和 build 的相同），Bridge 用 `work/bridge-1559cab`，Blender 5.2.6 和 5.3.1 同时开。这一项 12-08 以后没跑过（那两次各开一台 Blender，52 条），先用 Python 版跑了一次：80 条全过（`work/daz-runs/item19-20261217-182535.json`）。
      Rust 版 80 条全过（`item19-20261217-183645.json`）：检查名和顺序、记录的键、8 次发送的键、两台 Blender 的标签、`not_attachable`、两帧的误差（都是 1.1e-5 cm）和缓存大小（3,757,712 字节）都相同，15 次调用去掉运行目录和 pid 后相同。两次都记了一条说明：DazBlenderBridge 会话的 Blender 测试在这期间来去（这一项只记说明，不用它暂停）。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。第 22 项没有重跑：它的内容库检查是原样挪进共用函数的，第 19 项的运行跑过这个函数。
    - 负向对照：把认 `next` 的文字临时改成 “already imported!”，只有那一条变红，退出码 1（`item19-20261217-183845.json`），随后还原。
  - 第十六批（2026-12-17，第 6 项安装验收）：
    - 做了什么：`tests/install/accept_item6.py`、`check_item6_daz.py` 改写成 `xtask/src/accept/install6.rs`（`cargo xtask accept install 6 [--package <release folder>] [--no-daz] [--keep]`，DAZ 开着时的检查是 `accept daz-check 6`），55 条检查的名字和顺序照原样。
      读 Codex 的 `config.toml` 用 dbmcp.exe 自己的 TOML 读取器（`rust/src/toml.rs`，照 `tomllib` 移植），用 `#[path]` 编进 xtask，不另写一份（它的单元测试因此在 xtask 里也跑一遍）；dsh 补丁里的参数列表照原版的正则读，单元测试的用例拿 Python 原版跑过、结果相同。删掉这两个文件和只剩它们在用的 `tests/mcp_client.py`（3 个文件 781 行，数非空行）；`tests/` 下的 Python 只剩 Blender 场景脚本、`test_*.py` 和它们的辅助。
      Rust 970 行（含单元测试）。文档：acceptance.md 一行（加了一句：有 Blender 或 DAZ 开着时它不跑，要先请别的会话暂停测试），`item6_daz.dsa` 的说明。
    - 和原版的出入：截下的输出照 Python 的 `text=True` 把 `\r\n` 换成 `\n`（第一次 Rust 运行 `item6-20261217-185654.json` 没换，55 条也全过，但 `install.cmd` 用 `echo` 写的那一行比 Python 版多一个 `\r`；改后重跑）；中途出错时照样写记录，记录里多一个 `error` 键（原版抛异常、不打印结论）；其余与前几批相同。
    - 对照：发布包用当前代码重新构建（`cargo xtask build-release`；DLL 是 `CAE1FCAD`，和已装的相同，DAZ 那段不用装）。这一项 12-11 以后没跑过，先用 Python 版跑：55 条全过（`work/install-runs/item6-20261217-184807.json`）。Rust 版 55 条全过（`item6-20261217-185843.json`）：检查名和顺序（pid、运行目录统一后）、记录的键、8 步的退出码、6 个客户端的登记、每一步安装程序的输出文字（运行目录和时间统一后）都相同。
      这一项要求全程没有 Blender 和 DAZ 在跑：每次跑之前请 Ferry 会话暂停测试，跑完告诉它。用户真实的登记、Blender profile、DAZ 插件目录和 `~/.dazblendermcp` 前后相同（检查之一）。
    - 负向对照：把“登记的 exe 是不是那个文件”改成按字面比路径（Cursor 拿到的是带空格路径的 8.3 短名），只有 `daz`、`blender` 两条登记检查变红，退出码 1（`item6-20261217-185945.json`），随后还原。
  - 收尾时查的：
    - 第 42 项记的 `mailbox.pyd` 服务器那端的函数（第十六批后按 `mailbox.<名字>` 查）：扩展只用 `Listener` 和 `default_root`（`listen.py`）；`send`、`wait`、`take_reply`、`listeners` 只剩 `test_pyd.py` 用来从 Python 一侧给 `Listener` 发请求，`inbox_path` 还有 `test_blender_ext.py`；`utc`、`parse_utc`、`presence_path`、`request_path`、`withdraw`、`is_claimed`、`read_result` 没有 Python 使用者。删不删由用户定，见“下一轮的候选” o。
    - 第四批待查的心跳中断（Blender 5.3.1 上一次 13.1 秒没更新 presence）由第 50 项查过，见第 50 项。

## 37. 黑盒测试改成 Rust 集成测试（进展）

- 2026-12-17 第一批（查文档和文件头的两个测试）：
  - 做了什么：`tests/test_spec_sync.py`、`test_license_headers.py` 改写成 xtask 里只在 `cargo test` 时编译的测试模块 `xtask/src/spec_sync.rs`、`license_headers.rs`，Python 版删掉，AGENTS.md、SPEC 里指向它们的地方改了。
  - 对照表：`test_every_rule_is_tested` → `every_rule_is_tested`，`test_checks_see_a_change` → `the_checks_see_a_change`，`test_every_source_file_starts_with_the_header` → `every_source_file_starts_with_the_header`，
    `test_the_check_refuses_a_missing_or_wrong_header` → `the_check_refuses_a_missing_or_wrong_header`，断言逐条对应。正则改成手写的匹配，另加 `the_patterns_read_as_the_python_ones`，它的期望用原来的 Python 正则核对过。扫的范围照旧，另加以后放集成测试的 `rust/tests/`（整份扫）。
  - 负向对照：临时加一个没有文件头的 `.py`、给 SPEC 加一条没人测的规则 M99，两个测试都变红；还原后通过。
  - 发现（没改，交给用户）：文件头检查不含 `.rs`（写它时还没有 Rust 代码）。按现在的规则查，30 个 `.rs` 里有 13 个对不上：改自 Ferry 的 xtask 模块写的是 “Adapted from Ferry's xtask”，`mailbox.rs`、`listener.rs` 写的是小写的 “adapted from DazBlenderBridge's”，规则只认 “Adapted from DazBlenderBridge”。
  - `cargo xtask check` 通过：xtask 47 个 Rust 测试，三个 Python 各 164 个。
- 2026-12-17 第二批（stdio 和对照会话）：
  - 做了什么：`tests/test_stdio.py`、`test_parity.py`、`parity_session.py` 改写成 dbmcp 包的集成测试 `rust/tests/stdio.rs`、`parity.rs`，Python 版删掉。公共部分在 `rust/tests/common/`：起 exe 的 `Proc`（读线程按行收 stdout）、临时目录、给 `serve --catalog` 的额外工具（照 `tooldefs.tool()` 的键序）、用信箱 crate 的 Listener 起假程序的 `Fake`。
    假工具从 `xtask/src/fakeapp.rs` 挪到 `rust/tests/common/fake.rs`，xtask 用 `#[path]` 引同一份，不留两份。金样不变。重录改成 `$env:DBMCP_RECORD_GOLDEN=1; cargo test --package dbmcp --test parity`，重录一次金样零差异。
  - 对照表：`test_session_over_stdio` → `session_over_stdio`，`test_stdin_close_withdraws_calls_in_flight` → `stdin_close_withdraws_calls_in_flight`，`test_daz_session`、`test_blender_session` → `daz_session_writes_the_golden_bytes`、`blender_session_writes_the_golden_bytes`，断言逐条对应；对照会话的每一步、假程序的回复和归一化规则照搬。
    另加两个守护测试：`the_stdout_check_sees_a_bad_line`、`the_normalizing_matches_the_python_patterns`（手写的匹配对照原来的正则）。
  - 和原版的出入：假程序 get_app_info 原样转出的那段 JSON 里，浮点数照 Python 的写法给（`PYTHON_FLOATS`，用 Python 核对过），其余回复服务器会重新写，用 serde_json 写；路径替换用 serde_json 的转义（原来是 Python 的 `ensure_ascii`，路径是 ASCII 时两者一样）。
  - 负向对照：去掉服务器 stdin 关闭时的撤回（`server.rs` 的 `e.set()`），`stdin_close_withdraws_calls_in_flight` 变红（收件箱里还剩 1 个）；金样改一个字节，`blender_session_writes_the_golden_bytes` 变红并指出第 1 行第 62 个字符；还原后通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 6 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 160 个。
- 2026-12-17 第三批（工具定义）：
  - 做了什么：`tests/test_tool_definitions.py` 改写成 `rust/tests/tool_definitions.rs`，Python 版删掉；`tests/tooldefs.py` 里只有它用的 `text_of`、`public` 一起删掉。`tooldefs.py` 其余部分留着：留在 Python 的 `test_blender_ext`、`test_daz_tools` 要用它的常量和参数检查参照，`test_server` 和实测驱动还在用 `tool()`、`tools()`。重写快照改成 `$env:DBMCP_UPDATE_SCHEMAS=1; cargo test --package dbmcp --test tool_definitions`，重写一次 `tool_schemas.json` 零差异。
  - 对照表：`test_arguments_match_the_snapshot`、`test_snapshot_comparison_catches_a_changed_default`、`test_files_keep_their_layout`、`test_definitions_have_the_servers_form`、`test_form_check_sees_a_broken_definition`（11 处手改照搬）、`test_budget`、`test_first_sentence_fits_the_on_demand_catalog`、
    `test_catalog_text_cuts_as_dsh_does` → 去掉 `test_` 前缀的同名 Rust 测试，断言逐条对应；`tool()` 的重建照原来的动态写法（缺字段、非布尔值、真假判断）。另加 `the_layout_check_sees_a_duplicate_key_and_another_indent`、`the_sizes_are_counted_as_before`（DAZ 20,548、17,097，Blender 24,011、20,427，和 Python 版量的一样）。
  - 和原版的出入：排版的参照从 Python 的 `json.dumps(indent=2)` 换成 serde_json 的输出（快照一格缩进），两者只在 1e-4 以下、1e16 以上的浮点数写法不同，现在的文件里只有 0.05、3900.0、600.0，两种写法一样；比较用 serde_json 的严格相等（Python 认为 1 和 1.0 相等），比原来严。
  - 负向对照：`tools-daz.json` 里 `get_scene_summary` 的 `max_nodes` 默认值 200 改成 201，`arguments_match_the_snapshot` 变红；还原后通过。
  - 顺带：本文件“工具定义预算”一条还写着第 34 项后的数，按第 46 项的记录改成 Blender ≤ 24,015、≤ 20,430。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 16 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 152 个。
- 2026-12-17 第四批（服务器和两步发送）：
  - 做了什么：`tests/test_server.py`、`test_send.py` 改写成 `rust/tests/server.rs`、`send.rs`，只给它们用的 `tests/exe_server.py` 一起删掉。`rust/tests/common/harness.rs` 接替 `exe_server.py` 和原来的 `Harness`：带 `--test-hooks` 起 exe，stdout 读线程把隐藏方法 `dbmcp/test` 的回复和别的消息分开放，stderr 另收；
    假 DAZ/Blender 用信箱 crate 的 `Listener` 在测试进程里每 10 ms 跑一拍，处理函数、进程号、忙碌状态、插件版本照原来的关键字给。`tooldefs.py` 删掉只有它们用的 `tool()`、`CONFIRM`、`ASK_USER` 和三段共有说明（`CALL_NOTE`、`NODE_NOTE`、`OBJECT_NOTE`，搬成 `server.rs` 的常量），以及早已没人用的 `instructions()`、`JOB_WAIT_S`（`long_call.py` 的注释改指 `tools-daz.json`）。`long_call.py` 只有第 11 项的两个实测驱动在用，随它们那一批改。
  - 对照表：`test_server.py` 的 26 个、`test_send.py` 的 11 个测试 → 去掉 `test_` 前缀的同名 Rust 测试（如 `test_connection_leases` → `connection_leases`，`test_send_to_blender_is_the_two_calls` → `send_to_blender_is_the_two_calls`），断言逐条对应，规则编号照原来的注释写。
  - 和原版的出入：
    - 原来直接取 `r["result"]["isError"]`、`os.listdir(...)`，字段或目录不在就出错；Rust 版用 `ok()`（`isError` 在且为 false）、`empty_dir()`（目录在且为空），一样严。
    - 时钟：原来给一个函数，`exe_server.py` 换算成偏移再交给 exe；Rust 版直接给偏移（确认令牌过期那处从“现在”算，原来从预览时算，差几毫秒，结果相同）。
    - 假工具抛 `ToolError` 改成返回 `Outcome::Error`；`busy` 返回字典的改成 `Busy::Reason`，返回别的真值（`"rendering"`、`True`）的改成 `Busy::Plain`，和 `mailbox.pyd` 原来的换算一样。
    - 查共有说明时原来在 `json.dumps(t)` 里找，现在在 serde_json 的紧凑输出里找；工具定义全是 ASCII（S14），这几个短语两种写法一样。图片的 base64 手写解码（不加依赖）。
    - 比原来多查两处：`instances` 读回设下的 `selected`；`cancelling_a_job` 查假渲染看到的 `.stop` 标记至少 3 个。
  - 负向对照：去掉服务器合并两步结果时删掉 `next` 的那行（`server.rs` 的 `m.shift_remove("next")`），`send_to_blender_is_the_two_calls` 变红；确认令牌有效期 300 秒改成 3000，`confirmation` 变红（`expires_in_s` 3000 对 300）；还原后通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 53 个集成测试，mailbox 46 个，xtask 47 个；三个 Python 各 115 个。
- 2026-12-17 第五批（安装程序）：
  - 做了什么：`tests/test_installer.py` 改写成 `rust/tests/installer.rs`，单元级黑盒测试到此全部是 Rust。假的 `claude` 原来是一段 Python，现在 `claude.cmd` 调测试程序自己的 `stub_claude`（只认 `claude.cmd` 设的环境变量，平时一启动就返回），经 cmd.exe 收到的参数照样记进 `calls.jsonl`、照样改 `.claude.json`。
    `tests/install/accept_item6.py` 原来从 `test_installer` 导入五个配置常量，现在把它们原样写在自己里面（逐字比过），它随现场驱动那一批改。`tests/_support.py` 删掉从此没人用的 `EXE`；`AGENTS.md` 的命令表和测试说明、`protocol/SPEC.md` 说规则由哪些测试覆盖的那句跟着改。`.cargo/config.toml` 加 `[env] RUST_TEST_THREADS = "4"`：libtest 默认按 CPU 线程数（本机 32）同时跑测试，集成测试每个都要起 exe，按全局规则限到 4 个。
  - 对照表：`TestCommandLine` 2 个、`TestPackageScripts` 2 个、`TestGuards` 2 个、`TestInstallAndUninstall` 6 个、`TestStatus` 5 个，共 17 个测试 → 去掉 `test_` 前缀的同名 Rust 测试；`setUp` 和 `Setup` 变成 `Scripts`、`Flow`、`Setup` 三个结构；`PROBLEMS` 23 条、`NOTES` 8 条照原样逐条搬，`subTest` 换成 `sub_tests`（每条都跑，最后列出没通过的几条）。另加 `the_dates_read_as_pythons`，用 Python `datetime` 算好的几个值核对手写的日期换算。
  - 和原版的出入：
    - Codex 的 `config.toml` 原来用 `tomllib` 读出两个服务器的命令、参数和两个超时；现在整份文本逐字节比（原样留下的部分加安装程序的那一段，路径按 TOML 规范转义），比原来严。
    - 旧版（Python）登记里的 `python.exe` 原来用跑测试的解释器，现在是临时主目录里一个空的 `python.exe`：安装程序认旧版服务器只看参数里的 `dbmcp_server.py`。
    - 本地日期（备份文件名里的 `%Y%m%d`）和事件的本地时间原来用 `time.strftime`/`time.localtime`，现在用 `GetLocalTime` 和它与 UTC 的差，不调安装程序用的 `FileTimeToLocalFileTime`；事件的 UTC 时间、`saxutils.escape`、`os.path.samefile`（换成 canonicalize 后比）、`os.utime`（`File::set_times`）都在测试里手写，不加依赖。
    - 跑程序时 stdout 照原来严格按 UTF-8 解码；stderr 改成宽松解码。原来跑三个 `.cmd` 时根本不看 stderr，cmd.exe 自己的提示是控制台代码页。
  - 负向对照：`TOOL_TIMEOUT_S` 120 改成 121，`install_registers_everywhere_and_uninstall_takes_it_away` 变红（Codex 那段文本不同）；智能应用控制的提示从“状态为 1”改成“至少为 1”，`smart_app_control_state` 变红（状态 2 时也提示了）；还原后 `git diff` 里 `rust/src/installer.rs` 没有改动，两个测试都通过。
  - `cargo xtask check` 通过：dbmcp 50 个单元测试加 72 个集成测试（安装程序 19 个），mailbox 46 个，xtask 47 个；三个 Python 各 98 个（少的 17 个就是搬走的安装程序测试），用时 148 秒（上一批 235 秒）。之后 stderr 改成宽松解码，单独重跑安装程序测试 19 个通过，`cargo clippy --package dbmcp --tests` 没有警告。
- 2026-12-17 实测第一批（第 3 项，Blender）：
  - 分批：按实测项逐个改，每批删掉这一项自己的 Python 检查；还有别的 Python 驱动在导入的公共部分，随最后一个导入它的驱动一起删，每批交付时被替换的那一项只剩 Rust。
  - 做了什么：新加 `cargo xtask accept <side> <item>`（`xtask/src/accept/`），第一项 `accept blender 3` 由 `tests/blender/accept_item3.py` 改写成 `xtask/src/accept/blender3.rs`（443 行）。
    各驱动共用的部分放在 `xtask/src/live/`：`client.rs` 是 `tests/mcp_client.py` 的 `Client`（起 `dbmcp.exe serve`，按 id 收回复、记通知），`blender.rs` 是 `accept_item3.py` 的 `Run`、`Instance`、用户配置快照和正在跑的 Blender，`mod.rs` 放按 Python 规则判断真假和相等的函数、`lean` 的副本、PNG 和 JPEG 的尺寸与像素，
    还有按 `json.dump(indent=1, ensure_ascii=False)` 格式写 `check.json` 的函数。`accept_item3.py` 从 446 行删到 105 行，只留其他 Python 驱动还在导入的 `blender_exe`、`profile_snapshot`、`blender_pids`、`Instance` 和 `Run`。`item3_scene.py` 的说明和 `acceptance.md` 第 3 项那行改成新命令。`spec_sync` 也扫 `xtask/src/accept/`，`protocol/SPEC.md` 说规则由哪些测试覆盖的那句跟着改。`job::Tree` 标成 `Send`/`Sync`，才能放进几个线程共用的 `Proc`。
  - 对照：55 条检查，名字和顺序都照原样。在 Blender 5.2.6 和 5.3.1 上带窗口跑，再在 5.3 上跑后台模式，55 条全过，用时 70 秒，记录在 `work\blender-runs\item3-20261217-103936`。和最近一次 Python 记录 `item3-20261217-090151` 逐条比过名字、顺序和是否通过，完全相同。结束时的 Blender 列表里多了一个不是本次启动的进程（pid 45216，查看时已经退出），没有碰它。
  - 和原版的出入：
    - 输出和记录里的细节按 JSON 写，Python 版是 `repr`（`True`、`None`、单引号）；检查名不变。
    - 某个阶段中途 panic（相当于 Python 版没接住的异常）时，记一条失败的 “the run ends without an error”，收尾的两条检查照样跑。Python 版也会跑完收尾检查，但没有这一条失败记录，异常是在写完记录后才抛出的。
    - 每个 Blender 放进一个 job 对象，驱动提前结束时连它起的进程一起结束；Python 版只结束 Blender 本身。
    - 不认识的选项直接报用法，退出码 2；Python 版会忽略它们。
    - `lean` 是 `rust/src/content.rs` 里那个函数的副本：那个文件依赖 exe 的其他模块，没法用 `#[path]` 引进来。`tooldefs.tools` 换成用 `#[path]` 引进来的 `catalog`。
  - 负向对照：去掉 S20 “数据名和物体名相同时不给”这条预期，只跑后台阶段，“scene summary as Blender reads it (rules B3 and S20)” 变红（7 条通过、1 条失败）。还原后重新编译。
  - `cargo xtask check`：第一次跑时，本机 Python 上第 46 项的 `test_a_stop_before_the_render_renders_nothing` 用了 2.505 秒，超过 2.5 秒的上限。这次改动没有碰它：单独跑 6 次每次约 1.3 秒，整个 `RenderChildTest` 跑 3 次都通过。重跑整个检查通过：dbmcp 50 个单元测试加 72 个集成测试，mailbox 46 个，xtask 52 个（新增 5 个），三个 Python 各 98 个，用时 163 秒。这个上限在机器忙时偏紧，记作残余风险，没有放宽。
- 2026-12-17 实测第二批（第 4b 项，Blender）：
  - 做了什么：`tests/blender/accept_item4b.py` 改写成 `xtask/src/accept/blender4b.rs`（`cargo xtask accept blender 4b`）。`live/mod.rs` 加了 Python 的 `d.get`、`in`、`sorted()` 的顺序和 `str()`；`Run::guarded` 加了一个参数，收尾时也比系统临时文件夹的 `quit.blend`；第 3 项和第 4b 项的 `--only`、`--versions` 和找不到 Blender 的处理合进 `accept::blender_options`。
    `accept_item4b.py` 从 721 行删到 138 行，只留其他驱动还在用的部分：`Tester` 的通用方法（check、group、tool、data、py、state、after_undo、refused）、`Run` 的 `__init__` 和 `launch`，以及 `diff`、`close`、`srgb_to_linear`、`stat_or_none`、`SCENE`、`SYSTEM_QUIT`、`STATE`。删的时候按 ast 逐项保留，七个导入它的驱动都还能导入。`item4b_scene.py` 的说明和 `acceptance.md` 第 4b 项那行改成新命令。
  - 对照：102 条检查，名字和顺序都照原样。在 Blender 5.2.6、5.3.1 上带窗口跑，再在 5.3 上跑后台模式，102 条全过，用时 100 秒，记录在 `work\blender-runs\item4b-20261217-110135`。和 Python 记录 `item4b-20261217-090304` 逐条比过，完全相同。
  - 第一次重跑时（`item4b-20261217-105954`）窗口阶段 95 条全过，后台 Blender 却装不上扩展：跑到一半我改了 xtask 的源文件，场景脚本里嵌套的 `cargo xtask build-blender-ext` 于是去重编正在运行的 `xtask.exe`，被拒绝访问。Python 驱动跑的时候 `xtask.exe` 不在运行，所以没有这个问题。这条约束写进了 `acceptance.md`：`accept` 运行期间不改 xtask 的源文件。
  - 和原版的出入：与第一批相同（细节按 JSON 写，panic 记成失败的检查，job 对象，不认识的选项）。另外，组里中途出错时，失败检查的细节是 panic 的文字（如 `Problem: …`、`no "x" in …`），Python 版是 `类型名: 信息`。
  - 负向对照：把预期的 `non_manifold` 去掉 `Wire Thing`，只跑后台阶段，check_scene 的前两条变红（8 条通过、2 条失败），细节里写着 `non_manifold: ["Open Plane"] -> ["Open Plane","Wire Thing"]`。还原后重新编译。
- 2026-12-17 实测第三批（第 46 项，Blender；共用部分拆出）：
  - 做了什么：
    - 各驱动共用的部分从 `blender4b.rs` 拆到 `xtask/src/accept/scene.rs`：`Tester`（check、group、tool、data、py、state、after_undo、refused）、`STATE`、`diff` 等小函数、`watch_presence`、场景脚本路径，再加两个各驱动都要的步骤：`allow_python`（侧栏开关打开 Python）和 `quits`（退出，`quit.blend` 落在运行文件夹里）。第 4b 项自己的检查改成接收 `t: &mut Tester` 的普通函数，后面的驱动照这个写。各驱动的 `window_run` 仍各写各的：邮箱目录名、服务器日志名、收尾的检查各不相同。
    - `tests/blender/accept_item46.py` 改写成 `xtask/src/accept/blender46.rs`（`cargo xtask accept blender 46`），删掉 Python 版，没有别的文件导入它。为它加了 `win::processes`（进程和父进程）、`Client::with_args`（`--test-hooks`）、`Client::send`、`Client::answered`。
    - `protocol/SPEC.md` 的 Blender 一节还写着 `tests/blender/accept_item3.py` 和 `accept_item4b.py`，是第一、二批漏改的，这次改成新命令。
  - 对照：第 46 项 51 条检查，名字和顺序照原样，在 Blender 5.2.6、5.3.1 上各跑一次带窗口和后台，全过，用时 784 秒，记录在 `work\blender-runs\item46-20261217-111246`，和 Python 记录 `item46-20261217-063440` 逐条比过，完全相同。拆分后重跑第 4b 项 102 条全过（`item4b-20261217-111105`），和 Python 记录相同。
  - 和原版的出入：Python 版每次查子进程都启动一个 PowerShell 跑 CIM 查询（约 1 秒），Rust 版每 50 毫秒取一次进程快照。子进程渲染比进程内多出的时间从 1.9–4.1 秒降到 1.4–2.3 秒，取消后停下用的时间从 8.1–10.8 秒变成 7.4–8.7 秒，都在宽限期内。
  - 负向对照：把子进程渲染预期的 PNG 尺寸改成 320×181，只跑 5.3 的后台阶段，“a Cycles render with max_seconds over 50 runs in a child Blender ...” 变红（14 条通过、1 条失败）。还原后重新编译。
- 2026-12-17 实测第四批（第 9a、11、13、29 项，Blender）：
  - 做了什么：`tests/blender/accept_item9a.py`、`accept_item11.py`、`claude_item11.py`、`accept_item13.py`、`accept_item29.py` 改写成 `xtask/src/accept/blender9a.rs`、`blender11.rs`、`blender11claude.rs`、`blender13.rs`、`blender29.rs`（`cargo xtask accept blender 9a|11|11-claude|13|29`），删掉 Python 版，没有别的文件导入它们。
    长调用的共用部分 `tests/long_call.py` 改写成 `xtask/src/live/long_call.rs`，为此 `Client` 加了 `progress()`；Daz 第 11 项的检查还在用 Python 版，等它改完再删。`--versions` 的解析拆成 `blender_versions()`（第 11、29 项没有 `--only`）。文档：acceptance.md 四行、SPEC.md 两处、`item29_scene.py` 和 `tests/test_blender_ext.py` 里的说明。
  - 对照：Blender 5.2.6、5.3.1，9a 117 条、13 条 42 条、29 条 37 条、11-claude 8 条全过（`item9a-20261217-113403`、`item13-20261217-113907`、`item29-20261217-114026`、`claude-item11-20261217-114109`）。和最近一次完整的 Python 记录（`item9a-20261208-214144`、`item13-20261208-214330`、`item29-20261211-054538`、`claude-item11-20261207-094606`）逐条比过，检查名里的版本号 5.2.5、5.3.0 换成 5.2.6、5.3.1 后完全相同。
  - 第 11 项 27 条：第一次（`item11-20261217-113532`）5.3.1 上 “the presence stayed fresh and said busy during the whole render” 不过：渲染期间 presence 最长 13.1 秒没更新，阈值 7.5 秒，同一次 5.2.6 是 5.15 秒。只跑 5.3 重跑（`item11-20261217-114353`）全过，最长 5.16 秒。判断逻辑和 Python 版相同。第 46 项以后这次 90 秒的渲染走子进程（Blender 日志里有 `Saved copy as "scene.blend"`），而 Python 版最近的记录（12-07）早于第 46 项，所以子进程渲染时偶发的心跳中断是新出现的。记为待查，阈值没有放宽。
  - 负向对照：9a 把 save_file 预期的 `overwritten` 改成 false，只跑 5.3 后台（8 过 1 不过）；13 把后台 keys 的个数改成 [6, 3]（5 过 1 不过）；29 把提示词“已不在监听”改坏，只跑 5.3（17 过 2 不过）；第 11 项的心跳检查在上面第一次实测时自己变红过。11-claude 没做负向对照（要用 Claude 额度），它解析 stream-json 的部分有单元测试。都已还原并重新编译。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查，job 对象）。9a、13 两个文件允许了 clippy 的 `approx_constant`：0.7071、1.5708、0.7854 是 Python 版发送和比对的值，换成常量会改变发出去的数。第 29 项的窗口位置用 `Run::launch` 的 (60, 60, 1100×700)，Python 版是 (80, 80, 1000×650)。
  - 测试改动：`xtask/src/license_headers.rs` 的 `every_source_file_starts_with_the_header` 原先要求列出的文件超过 100 个，用来确认 `git ls-files` 确实列出了仓库文件。这批删掉 5 个 Python 文件后只剩 99 个（`.rs` 不在这项检查里），测试变红。改成要求列表里有四份留在宿主语言里的文件（Blender 扩展和 `src/dbmcp` 的 `__init__.py`、`dbmcp_tools.dsa`、`DbmcpPlugin.cpp`），这样之后每批删 Python 都不会再碰到它。负向对照：把其中一份换成不存在的文件名，测试变红。
- 2026-12-17 实测第五批（第 22 项，Blender）：
  - 做了什么：`tests/blender/accept_item22.py` 改写成 `xtask/src/accept/blender22.rs`（`cargo xtask accept blender 22`），115 条检查的名字和顺序照原样，删掉 Python 版，没有别的文件导入它。整场景的状态照旧由 Blender 写进运行目录的文件再读回（`run_blender_python` 的结果有 20,000 字符上限）；其他会话的 Blender 来去记成 notes，和探测结果一起写进 check.json。文档：acceptance.md 一行、SPEC.md 一处、`item22_scene.py` 的两处说明。
  - 对照：先跑 Rust 版（`item22-20261217-114854`），紧接着在同一份代码上跑 Python 版（`item22-20261217-115102`），Blender 5.2.6、5.3.1 带窗口和 5.3.1 后台，两边都是 115 条全过、3 条 notes（这两版 Blender 没有探测的不可复制修改器类型，相应检查跳过），逐条比过完全相同，record 的键也相同。用时 128 秒和 124 秒。
  - 负向对照：把后台阶段 edit_shader 预期的贴图名改成 tiny2.png，只跑 5.3 后台，“without a window edit_shader patches ...” 变红（20 过 1 不过）。已还原并重新编译。
  - 和原版的出入：notes 里内嵌的 JSON 由 serde_json 写，分隔符和 Python 的 `json.dumps` 不同（逗号和冒号后没有空格），只影响说明文字，不影响判断。
- 2026-12-17 实测第六批（第 5a、5b 项，Blender）：
  - 做了什么：`tests/blender/accept_item5a.py`、`accept_item5b.py` 的驱动改写成 `xtask/src/accept/blender5a.rs`、`blender5b.rs`（`cargo xtask accept blender 5a`、`5b`），5a 到 5d 共用的部分放在 `blender5.rs`（带窗口启动、DBB_MAILBOX 和 DBMCP_BRIDGE_REPO、选项、Tester）；`live/blender.rs` 的 `Run` 加了 `env`，让驱动给之后启动的 Blender 多设几个变量。
    检查的名字和顺序、发给 Blender 的 Python 代码照原样。两个 Python 文件不能整个删：Python 版 5c、5d 和 `tests/daz/check_item12.py`（以及基于它的 19、25、33、34）还导入它们的 Run、Tester、STATE、SHAPE_AND_POSE、COMPARE 等，所以只删掉 5a、5b 自己的检查和入口，留下共用部分（5a 从 572 行减到 139 行，5b 从 679 行减到 212 行），照第 4b 项的做法，等最后一个导入者改完再删。
    文档：acceptance.md 两行、SPEC.md 一处、`item5a_scene.py` 和 `accept_item4b.py`、`accept_item5c.py`、`accept_item5d.py` 的说明，`tests/test_blender_ext.py` 两处注释。
  - DazBlenderBridge 的 Python 部分照旧经子进程调用：相机和灯光的合成包（`dbb_format.synth`）、扩展的组装（`tools/build_blender_ext.py`），属于“关键依赖只有别的语言有”。Ferry 正把 `dbb_format` 改成 Rust，对照用它已提交的 `f6c3612`，用 `git archive` 导出到 `work/bridge-f6c3612`，两边都传 `--bridge`，不碰它的工作区。
  - 对照：先 Rust 后 Python，同一份代码，Blender 5.2.6 和 5.3.1。5a 两边 55 条全过（`item5a-20261217-121526`、`121556`），5b 两边 59 条全过（`item5b-20261217-121623`、`121703`），逐条比过完全相同，record.json 的键相同，5b 的 handoff.json 结构相同。用时 5a 32 秒和 28 秒，5b 38 秒和 43 秒。
  - 负向对照：只跑 5.3。5a 把灯光的预期行数改成 6，“set_world false brings the lights ...” 变红（28 过 1 不过）；5b 把烘焙贴图的预期尺寸改成 1024，“bake_detail sends the sculpted bump ...” 变红（30 过 1 不过）。都已还原并重新编译。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）。
- 2026-12-17 实测第七批（第 5c、5d 项，Blender）：
  - 做了什么：`tests/blender/accept_item5c.py`（234 行）、`accept_item5d.py`（324 行）改写成 `xtask/src/accept/blender5c.rs`、`blender5d.rs`（`cargo xtask accept blender 5c`、`5d`），Python 版删掉。`blender5.rs` 的 `T5` 加了 `carry`（一组检查留给后面几组的值，如 5d 的动画序列）。
    5d 读姿势预设的部分（原来用 `tests/anim_preset.py`）在 Rust 里重写成 `preset_series`，帧号照 Python 的 `round()` 取偶；`anim_preset.py` 留着给 Daz 侧的 `check_item5d.py`。
    共用的 Python 再减：`accept_item4b.py` 只剩 `diff`、`stat_or_none`（172 → 31 行），`accept_item5b.py` 只剩 Genesis 9 的名字、`CONSTANTS`、`SHAPE_AND_POSE`（212 → 53 行），`accept_item5a.py` 的 Tester 只留 Daz 侧检查调用的 `tool`、`py`、`state`、`after_undo`（139 → 116 行）；三者都只剩 `tests/daz/check_item12.py`（和基于它的 19、25、33、34）导入。
    文档：`tests/daz/accept_item5c.py`、`accept_item5d.py`、`check_item5c.py`、`check_item5d.py`、`tests/anim_preset.py` 的说明和两处提示。
  - Daz 侧仍是 Python 驱动（之后一批）：先跑 `tests/daz/accept_item5c.py`（McItem5c，20 条全过，61 秒，`work/daz-runs/item5c-20261217-123355.json`）做出 pkg-anim、pkg-still；Blender 两边跑完后，用 Rust 驱动写的 handoff 跑 `tests/daz/accept_item5d.py`（McItem5d，27 条全过，41 秒，`item5d-20261217-124029.json`），Rust 的 handoff 和 Daz 侧接得上。两次都由驱动删掉了实例目录和注册表键；跑之前和之后都告诉了 Ferry 会话。
  - 对照：先 Rust 后 Python，同一份代码，Blender 5.2.6 和 5.3.1，Bridge 照旧是 `work/bridge-f6c3612`。5c 两边 31 条全过（`item5c-20261217-123518`、`123553`，34 秒和 41 秒），逐条相同，record.json 的键相同。5d 两边都是 29 过 2 不过（`item5d-20261217-123634`、`123700`），逐条相同（失败的两条也一样），record.json 的键和 handoff.json 的结构相同。
  - 5d 那两条失败的原因：第 40 项（`c2e446a`）把服务器消息里参数名的引号从 Python 的 `'frame_start'` 改成 JSON 的 `"frame_start"`（SPEC.md S13），而 5d 上次实测在 12-08，这条检查还按旧写法找，过时了，不是移植引起的。
    Rust 版改成找服务器现在的整句 `argument "frame_start" must be at least 0`、`argument "frame_end" must be a integer`（比原来的 `'frame_end' must be a` 更严），重跑 31 条全过（`item5d-20261217-123903`，24 秒）。别的实测驱动和检查没有按旧引号找服务器消息的（`test_blender_ext`、`test_daz_tools` 里的单引号是 Python 参照检查器 `tooldefs.check` 自己的写法，和服务器无关）。
  - 负向对照：只跑 5.3。5c 把包里当前帧的预期从 12 改成 13，“the scene takes the package's frame rate ...” 和直接调用 Bridge 导入器那条变红（15 过 2 不过）；5d 把 l_upperarm 第 10 帧的预期从 -40.0 改成 -40.2（容差 0.05），“the preset has a value at every frame ...” 变红，导入那条因共用 5c 的时间轴常量也变红（15 过 2 不过）。都已还原并重新编译。
  - 和原版的出入：与前几批相同；5d 的期望文字按上面改了。
- 2026-12-17 实测第八批（第 2 项，Daz）：
  - 做了什么：`tests/daz/accept_item2.py`（180 行）和 `check_item2.py`（492 行）改写成 `xtask/src/accept/daz2.rs`（`cargo xtask accept daz 2`，运行中的检查是 `accept daz-check 2 <运行目录>`），Daz 各项共用的部分放在 `daz.rs`（装的插件是不是这次编的、插件在 presence 里列的工具、以子进程直接跑本程序的 `daz-run`、运行目录里的 job、pid、信箱、客户端和 check.json）。
    `daz-run` 加了 `--then-check <项>`：内层用同一个程序跑 Rust 检查，不经 cargo，所以跑的时候不会触发重新编译。检查的名字和顺序照原样，只有找不到 check.json 时那条改名为 “the check (accept daz-check 2) ran”。删掉 `check_item2.py`；`accept_item2.py` 还有 15 个 Python 驱动导入它的 `ROOT`、`BUILT`、`INSTALLED`、`DRIVER`、`digest`，只留这几个（180 → 23 行），等最后一个导入者改完再删。文档：acceptance.md 一行、SPEC.md 两处、`item2_scene.dsa` 两处注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`，装的就是这次编的），五轮各起一次隔离 Daz（McItem2Tools、Raw、Off、Modal、Cursor）。两边都是 76 条全过（`work/daz-runs/item2-20261217-131236.json`、`item2-20261217-131747.json`），每轮逐条相同，每轮的键和 record 的键相同。Rust 版各轮 28、27、32、132、52 秒。modal 一轮两边都碰到 DAZ 自己的欢迎框接着弹出、实例 90 秒后被强制结束（和 12-08 记录的一样，不替用户点），检查照预期报出了它。每次都由驱动删掉了实例目录和注册表键；跑之前告诉了 Ferry 会话。
  - 负向对照：只跑 tools 一轮，把 “summary counts” 的骨骼数预期加 1，这条变红（25 过 1 不过，`item2-20261217-132249.json`），已还原。
  - 和原版的出入：与前几批相同（细节按 JSON 写，panic 记成失败的检查）；不认识的选项直接拒绝（原版忽略）。
- 2026-12-17 实测第九批（第 4a、11、13 项，Daz）：
  - 做了什么：`tests/daz/accept_item4a.py`、`accept_item11.py`、`accept_item13.py` 和 `check_item13.py` 改写成 `xtask/src/accept/daz4a.rs`、`daz11.rs`、`daz13.rs`（`cargo xtask accept daz 4a|11|13`，运行中的检查是 `accept daz-check <项>`）。
    和场景脚本 `item4a_scene.dsa` 往来的部分（cmd/ack 文件、按步骤跑、失败的 must 跳过后面的检查、最后写 stop.json 再等 result.json）和驱动这边共用的部分（写 job、跑 daz-run、并入内层检查、清理检查、写记录）放进 `daz.rs`，第 11、13 项共用一个驱动。检查的名字和顺序照原样。`check_item4a.py`、`check_item11.py` 先留着：第 22 项的 Python 检查继承它们，下一批改第 22 项时一起删。
    文档：acceptance.md 三行、SPEC.md 两处，`item4a_scene.dsa`、`daz_stub.js`、`accept_item22.py` 各一处注释，`check_item4a.py`、`check_item11.py` 的说明各加一段。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），每项各起一次隔离 Daz（McItem4a、McItem11、McItem13）。六次全过：第 4a 项两边 42 条（`work/daz-runs/item4a-20261217-133638.json`、`item4a-20261217-133917.json`），第 11 项 21 条（`item11-20261217-134148.json`、`item11-20261217-134354.json`，Iray 约 93 秒，心跳最大间隔约 5 秒），
    第 13 项 30 条（`item13-20261217-134605.json`、`item13-20261217-134643.json`）；三项都是逐条同名、同序、同结果，记录的键相同。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：第 13 项把前臂 YRotate 第二个键的预期从 20 改成 21，只有这一条变红（`item13-20261217-135057.json`，退出码 1），已还原。
  - 和原版的出入：与前几批相同。
- 2026-12-17 实测第十批（第 22 项，Daz）：
  - 做了什么：`tests/daz/accept_item22.py` 和 `check_item22.py` 改写成 `xtask/src/accept/daz22.rs`（`cargo xtask accept daz 22 [--repo-scripts]`，运行中的检查是 `accept daz-check 22`），52 条检查的名字和顺序照原样；同一批删掉只剩它在用的 `check_item4a.py`、`check_item11.py`。
    `daz.rs` 加了检查的 notes、带准备和收尾的 `run_steps_with`（第 22 项一步失败只记下、接着跑下一步，start、prepare 除外）、扫内容目录改动的 `changed_since`（只读，不跟链接和 junction；文件夹的时间读它自己的）、两个默认内容库和 Daz 进程列表，驱动的记录可带 notes；看 presence 的线程在被看的调用 panic 时也会停（第 11 项也用上）。`accept_item19.py` 自己的 `changed_since`、`daz_pids` 留到第 19 项那批。文档：acceptance.md 一行、SPEC.md 一处，`item22_scene.dsa`、`item4a_scene.dsa` 注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），各起一次隔离 Daz（McItem22）。两边都是 52 条全过（`work/daz-runs/item22-20261217-135815.json`、`item22-20261217-140023.json`），逐条同名、同序、同结果，记录的键相同；选到的三个 dial、默认范围找到的 6 条、内容目录扫描的 156338 个条目、缺失贴图时 presence 的变化都一样。两边都只有一条说明：两个默认内容库根目录自己的修改时间变了（Daz 启动时就会这样，12-08 记过），下面没有新建或改动。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：把 Body 的 Glossy Roughness 预期从 0.3 改成 0.31，只有 set_surface 那一条变红（`item22-20261217-140250.json`，退出码 1），已还原；`changed_since` 的单元测试去掉顶层目录去重后变红。
  - 和原版的出入：与前几批相同；说明里列表的写法是 JSON（原版是 Python 的 repr）。
- 2026-12-17 实测第十一批（第 5a–5d 项，Daz）：
  - 做了什么：`tests/daz/accept_item5a.py`–`accept_item5d.py` 和 `check_item5a.py`–`check_item5d.py` 改写成 `xtask/src/accept/daz5a.rs`–`daz5d.rs`（`cargo xtask accept daz 5a|5b|5c|5d`，运行中的检查是 `accept daz-check 5a` 等），检查的名字和顺序照原样。
    四项共用的驱动（每个 mode 起一次 Daz，检查名加 mode 前缀，记录按 mode 存）和检查的辅助（看 presence、Bridge 的校验器、指纹对比、读包）在 `daz5a.rs`，载入的辅助（handoff、姿势预设、复制包、一步失败接着跑下一步）在 `daz5b.rs`，5c、5d 复用；读姿势预设和调 Bridge 校验器的代码与 Blender 侧的 `blender5d.rs` 共用（`preset_series` 加了 `shown`，新增 `validate_in`）。
    `daz.rs` 加了打印并写记录的 `finish_record`，`Driven::finish` 也改用它。删掉 `accept_item5b.py`、`accept_item5c.py`、`accept_item5d.py`、`check_item5c.py`、`check_item5d.py` 和只剩 5d 在用的 `tests/anim_preset.py`；
    `accept_item5a.py`（`drive`，第 12、24 项用）、`check_item5a.py`（`Check` 等，第 12、19 项用）、`check_item5b.py`（`UNDO`、`lookup`、`pose_values`、`same_path`，第 12、33、34 项用）只删掉自己的入口，等那几项那批再删。文档：acceptance.md 四行、SPEC.md 一处、`item5a_scene.dsa` 注释，Blender 侧四个驱动的提示和注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`）、同一个 Bridge 快照（`work/bridge-f6c3612`），5b、5d 用 Blender 侧今天上午留下的 handoff（`item5b-20261217-121911`、`item5d-20261217-124002`）。5a 两边 65 条全过（main、missing、cameras 三次 Daz；`work/daz-runs/item5a-20261217-142951.json`、`item5a-20261217-143147.json`），5b 42 条（main、missing；
    `item5b-20261217-143334.json`、`item5b-20261217-143435.json`；12-11 那次 Python 记录只跑了 main，所以和今天的 Python 比），5c 20 条（`item5c-20261217-143540.json`、`item5c-20261217-143623.json`），5d 27 条（`item5d-20261217-143702.json`、`item5d-20261217-143738.json`）。每一对逐条同名、同序、同结果，记录的键相同；5c 的时间轴和带动画的物体，5d 的起始时间轴、取样的 1390 个通道、往返的值和截掉的通道也一样。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：每个模块改坏一条预期（5a cameras 的环境强度 2.5 改 2.6、5b 衣物的内容类型、5c 清单时间轴的当前帧、5d 静态姿势通道数的下限），各起一次 Daz，都只有那一条变红、退出码 1（`item5a-20261217-143900.json`、`item5b-20261217-143925.json`、`item5c-20261217-144006.json`、`item5d-20261217-144045.json`），已还原。
  - 和原版的出入：与前几批相同。Bridge 的校验器是 Ferry 仓库里的 Python 程序（`tools/validate.py`），和 Blender 侧一样用子进程调用。
- 2026-12-17 实测第十二批（第 9b、29d 项，Daz）：
  - 做了什么：`tests/daz/accept_item9b.py`、`check_item9b.py` 改写成 `xtask/src/accept/daz9b.rs`（`cargo xtask accept daz 9b [--repo-scripts]`），`tests/daz/check_item29d.py` 改写成 `daz29d.rs`（`cargo xtask accept daz 29d [--repo-scripts]`），检查的名字和顺序照原样，Python 版删掉。
    第 29d 项原来没有驱动，直接用 `daz-run --then` 跑检查脚本，记录只在运行目录的 `check.json`；现在和其他项一样有驱动，记录写进 `work/daz-runs/item29d-<time>.json`，驱动多了三条收尾检查（场景脚本把 Iray 设好、真实配置和 DazScriptServer 的设置与令牌未变、实例目录和注册表键已删）。29d 的检查在一步失败后补记一条 “later checks skipped”：原版遇到 Stop（如 `finished` 等不到结果）什么都不记，前面全过时会误报通过。文档：acceptance.md 两行、SPEC.md 一处、两个场景脚本的注释。
  - 对照：先 Rust 后 Python，同一个插件（`CAE1FCAD`），各起一次隔离 Daz。9b 两边 43 条全过（`work/daz-runs/item9b-20261217-145710.json`、`item9b-20261217-145925.json`），逐条同名、同序、同结果，记录的键相同，37 次工具调用的顺序和参数一样（只差运行目录和每次的确认令牌），导出的 OBJ、FBX 大小相同。（12-09 那次 Python 记录还没有 Tonemapper 的几条，所以和今天的 Python 比。）
    29d 两边检查脚本的 14 条全过（`item29d-20261217-150140.json`、Python 的 `work/daz-runs/20261217-150309-Item29d/check.json`），逐条一致，记录的键和调用的工具相同；两次停止都在 1 秒内（Rust 0.3、0.4 秒，Python 0.5、0.5 秒）。已装插件从 29d 之后的提交构建，两边都没加 `--repo-scripts`。每次都由驱动删掉了实例目录和注册表键；跑之前和之后告诉了 Ferry 会话。
  - 负向对照：9b 把 FBX 的大小下限从 1 MB 改成 100 MB、29d 把被取消调用的停止时限改成 0 秒，各起一次 Daz，都只有那一条变红、退出码 1（`item9b-20261217-150511.json`、`item29d-20261217-150727.json`），已还原。
  - 和原版的出入：与前几批相同；29d 见上。
