# Ferry 第 29 项：交换格式库改用 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 29. 交换格式库改用 Rust：原范围、开工前的对照测量、两批的完成摘要（定下的范围仍在 `plan.md` 第 29 项）

- 范围：`src/dbb_format`（7759 行，不调 `bpy`），连同 `tools/validate.py`、`tools/fake_ifacialmocap.py`，做成 PyO3 的 Python 扩展模块，以 wheel 打进 Blender 扩展（`blender_manifest.toml` 的 `wheels`、`platforms`，Windows 和 Linux 各一个 abi3 wheel）。开工前先测：照搬现有的列表接口几乎没有收益、可能更慢，要改成整块的字节缓冲接口才快，先做一次对照测量再定范围和分批。
  已知的代价：Windows 上 Blender 开着时 `.pyd` 被锁，更新扩展会失败（我们的安装器本来就要求关掉 Blender）；Smart App Control 拦未签名的 `.pyd`（与 DLL 相同）；DazBlenderMCP 调这里的公共接口；不在 Blender 里跑的 1.03 万行 Python 测试要一起改写。
- 2026-12-17 DazBlenderMCP 会话发来它直接用到的名字（它的 main 57ce219，经它的用户同意；第 25.2 项也用）：开工前对照，保留这些名字，或先把替代用法写成文字发给它，它改好再删。扩展运行时（按启用的 `dbb_bridge` 模块名导入）：`dbb_format.schema` 的 `FORMAT`、`FORMAT_VERSION`、`is_compatible`，`dbb_format.dson.DsonError`；
  `exporter.plan_export`、`plan_cameras`、`write_export`、`shape_sent`、`figure_parts`、`PLUGIN_VERSION`、`ExportError_`，`clothing.plan_clothing`、`ClothingError`，`importer.import_package`（按签名探测可选参数）。它的实测脚本：`dbb_format.dson.read_dson`、`dbb_format.axes` 的 `point_to_daz`、`DAZ_TO_BLENDER_SCALE`；
  从本仓库 `src` 直接导入 `dbb_format.package.write_package(folder, manifest, objects)` 和 `dbb_format.synth` 的 `cube_figure_package`、`camera`、`look_at`、`add_cube_lights`；按正则读 `src/dbb_format/schema.py` 的 `FORMAT_VERSION = "..."` 一行；把 `python -I tools/validate.py <包>` 当脚本跑；`tools/build_blender_ext.py` 的 `assemble(repo)`、`EXT_ID`，以及好几项检查里“这个文件在不在”的判断。
- 2026-12-17 对照测量（临时原型，PyO3 0.30.1 + serde_json，不进仓库）：G9 形态包 `work/daz-runs/20261211-113019-Shape212/pkg-full-v0`（8 个对象、1106 个形态、174 万条增量，数组文件 33.2 MB），Blender 5.3 的 Python 3.13（5.2 相近），5 次取最快：读到记录 Python 0.85 s，Rust 照搬列表 0.41 s，Rust 整块字节 0.065 s；校验 0.56 s（数组部分约 0.47 s）；
  导入器算全部形态键坐标从列表 0.29 s、从字节 0.04 s（float32 逐位相同）；内存（系统 Python，tracemalloc）列表 394 MB、Rust 列表 401 MB、字节 48.5 MB。serde_json 要开 `float_roundtrip`，否则 9 个浮点数末位不同，开了以后逐项相同；只解析 JSON 时 Rust 反而慢（0.053 对 0.023 s）。
  Blender 5.3 实测扩展包目录里直接放 `.pyd`（不用 wheel）：`extension validate`、`build` 通过，zip 里带着 `.pyd` 和 `.so`，装进临时配置后以 `bl_ext.user_default.dbb_bridge.dbb_format.<模块>` 载入。库现在 9487 行（上面的 7759 行是旧数，`synth.py` 2181 行），对应测试 31 个文件约 6280 行。
- 29.2 已完成（2026-12-17，7585a11、b0cc0af、2a36c8d，没有偏离）：`schema`、`arrays`、`package`、`hd`、`pointcache` 换成 Rust，旧 `.py` 和旧测试已删；`read_package(..., buffers=True)` 给导入器整块的数组。验收：`cargo xtask check`、两版 `tests/blender`、`check_ext_zip.py` 通过；
  G9 读包加校验 0.446 → 0.050 s（5.2.6）、0.441 → 0.063 s（5.3.1），导入结果逐项相同，首次导入峰值 711 → 568 MB、704 → 554 MB。`tools/validate.py` 和 `tools/build_blender_ext.py` 等 DazBlenderMCP 改完再删（见 25.2；同日它改完后已删）。数字、差异和局限在 `history.md`。
- 29.1 已完成（2026-12-17，7262f13、f788062、6c6ef6f，没有偏离）：9 个模块换成 Rust；`cargo xtask check`、`tests/blender` 的 39 个合成测试（5.2.6、5.3.1）、扩展 zip 装进临时配置（`tests/blender/check_ext_zip.py`，以后每批照跑）都通过，5.2 上扩展目录直接带 `.pyd` 能用（做法第 2 条要的实测）。Linux 和 CI 没验证（没有 Git remote）。和旧版的差异记为已知局限（08d13f2，“已答复”第 47 条）。实现中定的做法、数字和局限在 `history.md`。

## 29. 交换格式库改用 Rust（R3，范围开工前定）

- 2026-12-17 定范围（用户在对话里确认草稿，“已答复”第 46 条）：
  - 范围：`src/dbb_format` 全部模块，`tools/validate.py`、`tools/fake_ifacialmocap.py`，以及这些模块在 `tests/test_*.py` 里的测试（改写成 Rust 测试）。`tests/daz/*.py`（3765 行）和 7 个实测驱动（892 行）不在本项，照旧经 Python 接口读包，以后另排（候选 R5）。`tests/blender` 调 `bpy`，留 Python。
  - 做法：
    1. 两个 crate：`crates/dbb-format`（纯 Rust，逻辑和 `cargo test`）、`crates/dbb-format-py`（PyO3 0.30.1，abi3 最低 3.13，编成 Python 模块）。PyO3 只用在后者（新依赖，用户批准）；serde_json 开 `float_roundtrip`。
    2. 编好的模块直接放进扩展包，Windows 的 `.pyd` 和 Linux 的 `.abi3.so` 放在同一个 zip，不用 wheel。偏离（用户批准）：原范围用 wheel（`history.md`）；改的原因是开发、测试和扩展里的导入路径一致，wheel 会装成 Blender 共享目录里的顶层模块；代价是这不是 Blender 手册写的做法，5.2 要在 29.1 实测。
    3. Python 接口的名字和模块路径不变（DazBlenderMCP 用的那些照旧可用）；子模块注册进 `sys.modules`，`import …dbb_format.schema` 也能用。
    4. 大数组走整块字节：`read_package` 加一个选项让数组以整块字节返回，导入器、`hdshape`、`bake` 用它，直接交给 `foreach_set`；坐标轴换算、形态键求和、UV 展开等计算移到 Rust。默认仍返回列表。
    5. 模块载入失败（Smart App Control、平台不对、文件被锁）时，扩展显示原因。
    6. 构建：`cargo xtask check` 先编模块，放进 `src/dbb_format/`（不提交）；`assemble()` 把模块拷进扩展；Linux 的 `.so` 由 CI 编。
  - 分批（每批的 Rust 版先跑通被替换模块原有的 Python 测试，证明行为一致，再在同一批删掉旧 Python 模块和这些测试，改成 Rust 测试）：
    - 29.1 底座，加上不依赖别的模块的 `axes`、`rotation`、`subd`、`formula`、`lights`、`png`、`retarget`、`shells`、`strands`（1830 行，测试 1427 行）；第 27 项留下的骨骼名表和名字规整（`retarget`）在这一批换成 Rust。
    - 29.2 读写核心 `schema`、`arrays`、`package`、`hd`、`pointcache`（2176 行，测试约 2000 行），整块字节接口，`tools/validate.py` 改成 `cargo xtask validate`。
    - 29.3 其余：`dson`、`material`、`camera`、`pose`、`sliders`、`arkit`、`facecap`、`ifacialmocap`、`animation`、`mailbox`（3274 行，测试约 2390 行；`mailbox` 和插件共用 `daz/plugin/mailbox`），`tools/fake_ifacialmocap.py`。
    - 29.4 `synth`（2181 行）改成 `cargo xtask synth`；`dbb_format` 本身变成编好的模块，删掉 `src/dbb_format/`。
  - 验收：
    1. 每批：`cargo xtask check` 通过；`tests/blender` 在 5.2、5.3 全过；扩展 zip 能构建，装进临时配置后可用；负向对照（例如去掉 `sys.modules` 注册时对应的测试变红）；Linux 等下一个推送日由 CI 验证。
    2. 29.2 另加：`work/` 里所有现有包新旧两版读出的记录完全相同，造出的测试包新旧两版写出的字节相同；G9 性能测试（`tests/blender/check_perf_g9.py`）在 5.2、5.3 读包加校验至少快 3 倍，导入结果不变，首次导入的峰值内存不高于现在。
    3. 29.4 之后仓库里不再有 `src/dbb_format/*.py`、`tools/validate.py`、`tools/fake_ifacialmocap.py`（`history.md` 除外）。
  - 已知代价：开着 Smart App Control 时，Blender 侧整个用不了（现在是纯 Python，SAC 下能用），只显示说明；Blender 开着时更新不了扩展；发布包要带 Linux 模块，等用户要发布时再定怎么编；工作量约 9500 行库代码加约 6000 行测试，分多次会话做。
  - DazBlenderMCP：其余名字不变；从 29.1 起它从本仓库 `src` 导入时要先编好模块；29.2 它用正则读的版本号那行换位置，`tools/validate.py` 换成 `cargo xtask validate`；29.4 `synth` 的几个函数换成 `cargo xtask synth`（2026-12-17 它的第 51 项又加了 `mixamo_skeleton`、`random_motion`、`bvh_text`，29.4 的替代用法要包括这三个）。每处删除前先把替代用法写成文字发给它的会话，等它改好再删。
- 29.1、29.2 已完成（2026-12-17；29.1 7262f13、f788062、6c6ef6f，29.2 7585a11、b0cc0af、2a36c8d；都没有偏离，和旧版的差异记为局限，“已答复”第 47 条）。29.3 已完成（2026-12-18，C1–C4 四次提交，记录在下面；`tools/fake_ifacialmocap.py` 挪到 29.4 是用户批准的偏离，其余没有偏离）。剩 29.4。原范围（用 wheel）、开工前的对照测量、DazBlenderMCP 当时用到的名字和两批的完成摘要在 `history.md`。
- 2026-12-18 改（用户批准，“已答复”第 54 条；调研第 19 节）：`tools/fake_ifacialmocap.py` 从 29.3 挪到 29.4，和 `synth` 一起换：它的帧来自 `synth.capture_curves`，Rust 版要 `synth` 的样本和发出内容的记录，`tests/blender/test_ifacialmocap_synth.py` 对时间敏感。29.3 分四次提交：C1 SHA-1 加 `pose`、`camera`、`sliders`、`dson`；
  C2 `arkit`、`facecap`、`ifacialmocap`、`animation`；C3 `material`；C4 `mailbox`（接到 `daz/plugin/mailbox`，在第 32 项前）。`sliders.property_name` 的 SHA-1、`dson.file_url` 的转义（同 `urllib.parse.quote`，DazBlenderMCP 依赖）要逐位一致。
- 29.3 的完成记录（C1–C4，和旧版的差异）2026-12-23 挪到了 `history.md`。

## 29.1 交换格式库改用 Rust 第一批：完成记录（范围和验收在 `plan.md` 第 29 项）

- 2026-12-17，按用户确认的草稿做（plan.md “已答复”第 46 条），没有偏离。本地三个提交，按全局规则每次交付的生产代码不超过约 4000 行拆开：7262f13（底座加 `axes`、`rotation`、`shells`、`strands`、`png`、`subd`）、f788062（`lights`、`retarget`）、第三个（`formula`、验收和文档）。每个提交删掉它替换的旧 Python 模块和旧测试，各自跑过 `cargo xtask check`，前两个各在 5.2、5.3 跑过 `test_core_load.py`。
- 改动：
  - `crates/dbb-format`（纯 Rust，依赖 `serde_json`、`flate2`）：9 个模块，生产代码 4086 行（另有单元测试 541 行）。`num` 照 Python 算：int 和 float 分开、`sum()`、`**`、`%`、`min`/`max`，math 函数走同一个 C 库，`repr` 和 `round` 一样；`text` 是 Python 的 `isspace`、`isdecimal`、`splitlines`、`split()`、`strip()`、`float(str)`、`repr`，字符表取自 Python 3.13.13。所以结果和旧版逐位相同，旧版给 int 的地方也给 int。
  - `crates/dbb-format-py`（PyO3 0.30.1，abi3 最低 3.13，2162 行）：模块 `dbb_format._core`，9 个子模块保留旧模块的函数、签名（12 个函数加了 `text_signature`，`inspect.signature` 和旧版相同）、常量、异常和 Python 类型（tuple、list、`array.array` 的类型码、调用方传进来的对象原样交回）。`src/dbb_format/__init__.py` 先载入它，把子模块按旧名字注册进 `sys.modules`，`from . import axes`、`from .subd import grid`、`bl_ext.user_default.dbb_bridge.dbb_format.axes` 都照旧能用。
  - 载入失败：`dbb_format` 报带 `name` 的 `ImportError`，说明原因（Blender 的 `addon_utils.enable` 遇到 `name` 为 `None` 时自己崩掉，实测出来的）；扩展打印出来，有窗口时弹出 “Ferry could not load”。
  - 构建：`cargo xtask pymodule` 编到 `src/dbb_format/_core.pyd`（Linux `_core.abi3.so`，不提交）；`cargo xtask check` 先编模块，再跑 `cargo test`（不含 `dbb-format-py`）和三个 Python 的测试；`tools/build_blender_ext.py` 把模块拷进扩展，没有就拒绝；CI 在 Linux 上编 `.so`，Windows 那一步类型检查不含绑定层。扩展 zip 从 0.4.0 的 247,126 字节变成 775,834 字节（`_core.pyd` 1,282,048 字节）。
  - 测试：旧的 9 个 `tests/test_<模块>.py` 改写成 `crates/dbb-format/tests/<模块>.rs`（99 个用例，和原来的测试方法一一对应，共 2986 行；`subd` 原来钉死的摘要换成同一组索引字节的 SHA-256，值由旧代码算出；`strands` 的包测试挪到 `tests/test_package.py`）；新加 `tests/test_core.py`（只有 Python 看得到的部分：注册、签名、常量和类型、异常、`OSError` 带的文件名）和 `tests/blender/test_core_load.py`（坏模块和真模块各启用一次，再停用、启用一次）。
  - 文档：AGENTS.md（命令表两行，`src/dbb_format` 和扩展两条）、README、`安装与使用.md`（Smart App Control、升级前先关 Blender）、SPEC.md 和 `platform-facts.md` 里的实现路径、`acceptance-commands.md` 三行，`check_erc.py` 的说明。
- 行为对照：换之前，旧的 Python 测试对 Rust 模块全部通过；差分对照（旧模块对 Rust 模块，随机输入和边界输入，3 个种子，每个约 3 万次调用，用 Blender 5.2、5.3 的 Python 和 Python 3.15）结果逐位相同，类型也相同。
- 验收：
  1. `cargo xtask check` 退出码 0，先删掉编好的模块、像全新检出那样跑：Rust 测试 209 个，Python 测试 278 个，三个 Python 各一遍（本轮开始时是 362 个）。
  2. `tests/blender` 的 39 个合成测试在 5.2.6、5.3.1 全过（13:27–13:36，逐个跑）。
  3. `python -I tools/build_blender_ext.py --zip` 退出码 0；zip 由新加的 `tests/blender/check_ext_zip.py`（29.2–29.4 每批照跑）用 Blender 自己的安装操作（`extensions.package_install_files`）装进 `blender-run` 的临时配置，5.2、5.3 都已启用，`_core.pyd` 从临时配置的扩展目录载入，9 个子模块已注册，没有旧的 `.py`，调用正常。做法第 2 条要求的 5.2 实测就是这一条和 `test_core_load.py`。
  4. 负向对照：去掉 `sys.modules` 注册，`tests/test_core.py` 的两个测试报 `No module named 'dbb_format.subd'`；模块换成坏文件时扩展拒绝启用，报出原因，别的模块一个也没载入（`test_core_load.py`）；`_ext.install` 每次都重新组装时（修正前），7 个合成测试报 `PermissionError`；`check_ext_zip.py` 装 0.4.0 的 zip（没有模块）时变红，没有模块时 `build_blender_ext.py --zip` 拒绝（退出码 1）。
  5. Linux：没有 Git remote，CI 一次也没跑过，`.so` 没在本机编过。
- 实测中发现：
  - `cargo xtask check` 原来先跑 `cargo test` 再编模块。xtask 的 `daz_plugin` 有个测试用 `dbb_format.schema` 校验信箱样本，拿到的是上一次编的模块；全新检出时根本没有模块，CI 第一次跑就会红。改成先编模块。
  - 一个 Blender 进程载入过扩展后，Windows 锁着 `_core.pyd`，再组装一次扩展删不掉它（`PermissionError`）。用户这边是已知代价“Blender 开着时更新不了扩展”；测试里多次 `fresh()` 的脚本因此失败，`tests/blender/_ext.py` 改成每个进程只组装一次（源码在一次运行里不变）。
  - Copy-Item 复原的文件带着旧的修改时间，cargo 判成没改、不重编（第 28 项记过的坑又碰到一次）：拆提交时从备份放回的 `lib.rs` 没被重编，模块里少了 `formula`。把修改时间改成现在后正常。
- 和旧版的差异（旧测试和差分对照没覆盖到的地方；用户 2026-12-17 在对话里选“接受，记为局限”，plan.md “已答复”第 47 条）：
  - PNG 解码出的像素相同，压缩出的字节不同（`flate2`，不是 zlib）。只有 Blender 端的 `bake.py` 写 PNG，测试包不写，29.2 的“写出的字节相同”不受影响。
  - numpy 标量传进去，回来的是 Python 数。
  - `strands.write`、`png.write_gray16` 先编码再开文件（编码出错时不会留下空文件）。
  - 灯光记录里的 NaN、无穷大报 `ValueError`（记录经 JSON 读进 Rust；DAZ 的 `JSON.stringify` 本来就写不出它们）。
  - 格式不对的输入报的消息不同；`axes.vector_to_blender([1, 'a', 2])` 原来返回 `(1, -2, 'a')`，现在报 `TypeError`。
  - 旧模块的私有辅助函数（`_mul3`、`_expand` 等）没了，本仓库和 DazBlenderMCP 里都没有用到的地方。
  - `tests/daz/check_erc.py --negative` 停用（以 2 退出；它靠替换 `formula` 的 Python 函数做负向对照），换 `check_erc.py` 时恢复（候选 R5）。
- 没测到：有窗口时的弹窗（只在无头 Blender 里跑过，那里只打印）；Linux 的 `.so` 和 CI；Smart App Control 开着时的表现（本机没开，代价照第 29 项写的）。在 Windows 上本地编的 zip 只有 `.pyd`，发布包要带 Linux 模块，等用户要发布时再定。

## 29.2 交换格式库改用 Rust 第二批：完成记录（范围和验收在 `plan.md` 第 29 项）

- 2026-12-17，按用户确认的草稿做（plan.md “已答复”第 46 条），没有偏离。本地三个提交，按全局规则每次交付的生产代码不超过约 4000 行拆开：7585a11（crate 里的 `value`、`json`、`schema`、`arrays` 和它们的 Rust 测试，Python 不动）、b0cc0af（`hd`、`pointcache`、`package`，五个模块的绑定，删掉旧 `.py` 和旧测试，`cargo xtask validate`）、2a36c8d（做法第 4 条的整块字节接口，功能改动单独一个提交）。每个提交各自跑过 `cargo xtask check`，后两个各在 5.2、5.3 跑过 `tests/blender` 和 `check_ext_zip.py`。
- 改动：
  - `crates/dbb-format`：`value`（读写器之间传的 JSON 值；数组文件里的数组保持读进来的样子，`Arr`）、`json`（照 `json.dumps`/`json.loads`：分隔符、`ensure_ascii`、浮点数的 `repr`、Python 的报错文字）、`schema`（`RECORDS` 和校验器）、`arrays`、`hd`、`pointcache`、`package`、`buffers`（给 Blender 的缓冲），生产代码 4233 行（旧的 5 个 Python 模块 2176 行；`schema` 2262 行，校验器的报错要逐字和旧版相同）。
  - `crates/dbb-format-py`：五个模块照旧名字注册（1113 行）；签名、常量、异常、Python 类型（`hd`、`pointcache` 给 `array('f')`，`check_type`、`decode` 改调用方传进来的列表，`PackageError.errors`，`Package`）不变。
  - 整块字节接口（2a36c8d）：`package.read_package(folder, strict=False, buffers=False)`、`read_object(..., buffers=False)`；`buffers=True` 时数组文件里的数组是 `arrays.Buffer`：读起来和默认给的列表一样（长度、下标和切片、迭代、`==`，第一次用时才做出列表并留着），只读，`copy`/`deepcopy` 给它自己，写回包、交给校验器时直接用里面的数组。
    `arrays.blender_points`、`loops`、`uv_loops`、`face_values`、`key_coordinates` 从它（或列表）直接做出 `foreach_set` 整块复制的缓冲，格式照第 36 项的表（`'f'`；`vertex_index`、`loop_start`、`material_index` 用 `'I'`，INT 属性用 `'i'`），算法和导入器原来用列表、numpy 算的逐位相同；`subd.blender_order`、`hd.vertex_count`、`shells.drawn_faces` 遇到 `Buffer` 直接读。
    导入器、`hdshape`（经导入器的记录）、`bake` 用它；`importer.key_coordinates` 换成 `arrays.key_coordinates`，`update.py` 传 numpy 的 float64 基准照样能用。
  - `cargo xtask validate <folder> [--strict]` 换掉 `python -I tools/validate.py`（输出行、退出码 0/1/2 相同）；`tools/validate.py` 改成调 Rust 的薄壳，只为 DazBlenderMCP 留着，等它改完再删。`cargo xtask build-daz-plugin` 校验信箱样本改用 crate 的校验器，不再起 Python。
  - 测试：`tests/test_schema.py`、`test_spec_sync.py`、`test_arrays.py`、`test_hd.py`、`test_pointcache.py`、`test_package.py` 改写成 `crates/dbb-format/tests/` 的 `schema.rs`、`schema_rules.rs`、`spec_sync.rs`、`arrays.rs`、`hd.rs`、`pointcache.rs`、`package.rs`（3719 行，和原来的测试方法一一对应）。
    `synth` 到 29.4 才换，Rust 测试要的样本由 `tests/fixture_<组>.py` 照原测试的造法做出、`tests/synth_fixtures.py` 写到 `target/synth-fixtures/<组>.json`，`cargo xtask check` 在 `cargo test` 前先写；只测 `synth` 自己的四个检查挪到 `tests/test_synth.py`；只有 Python 看得到的部分进 `tests/test_core.py`（含字节接口的 `test_buffers`）。
    `test_core.py` 原来用 `schema.formula is formula` 证明“Python 模块导入 Rust 模块拿到的是注册的那个”，`schema` 自己成了 Rust，改用 `mailbox.package`、`mailbox.schema`。`test_import_synth.py` 的形态键逐位检查改调 `arrays.key_coordinates`。
  - 文档：SPEC.md（记录表和校验器、读写器在哪）、AGENTS.md（DazBlenderMCP 用的版本号那行、三个列表、`cargo xtask validate`；命令表和 synth 样本一条）、`ci.yml` 和插件测试的注释、`platform-facts.md` 读包一节。
- 行为对照（换之前，旧 Python 模块对 Rust 模块）：`work/daz-runs` 里 59 个包严格、不严格各读一遍，118 个结果完全相同（116 个读出、2 个报错相同）；Python 测试套件写出的 222 个文件逐字节相同（清单的 `created` 除外）；随机变异的 16,200 个记录结果相同，只有旧代码抛出 `KeyError`/`TypeError` 的 59 个，新代码报成错误列表；`cargo xtask validate` 和 `tools/validate.py` 在 6 个真实包上输出和退出码相同。
- 验收：
  1. `cargo xtask check` 退出码 0：Rust 测试 325 个，Python 测试 193 个，三个 Python 各一遍。
  2. `tests/blender` 的 39 个合成测试：第二个提交在 5.2.6、5.3.1 全过（18:03–18:33，逐个跑；中间按 DazBlenderMCP 的请求停了约 8 分钟）；第三个提交在两版上 38 个全过，`test_ifacialmocap_synth.py` 在 5.2 失败一次（同下面“实测中发现”第 3 条，18:37–18:40 和 DazBlenderMCP 的运行重叠），空闲时两版各重跑两次都过。
  3. `cargo xtask build-blender-ext --zip` 退出码 0，`check_ext_zip.py` 在 5.2、5.3 装上、启用，14 个子模块已注册、能用（第二、第三个提交各一次；第三个的 zip 1,048,227 字节）。
  4. G9 性能测试（`check_perf_g9.py`，run `20261217-160458-Perf`，和第 36 项撤回后的 `perf-before2` 比，三次取最快）：读包加校验 5.2.6 0.446 → 0.050 s（8.9 倍）、5.3.1 0.441 → 0.063 s（7.0 倍），六次里最慢的 0.079 s 也快 5.6 倍；导入结果逐项相同（`same_result`）；首次导入的峰值内存 711 → 568 MB、704 → 554 MB；整个导入 1.226 → 0.801 s、1.247 → 0.908 s。
  5. 负向对照：`buffers.rs` 的 `blender_points` 去掉 -Z 的负号，`buffers.rs` 的单元测试（退出码 101）和 `tests/test_core.py` 的 `test_buffers` 变红；`read_package` 不理 `buffers=True` 时 `test_buffers` 变红（每次重编模块）；复原后源码的 SHA-256 与改前相同，测试通过。`test_import_synth.py` 的形态键逐位检查照旧有它的扰动对照。
  6. Linux：没有 Git remote，CI 没跑过。
- 实测中发现：
  - 拆提交用的 git worktree 和主目录共用了 target 目录：cargo 给工作区成员的产物不按源码路径区分，主目录接着用了 worktree 编的旧 `dbb-format`（源码的修改时间更早，判成不用重编），xtask 编不过；`ferry-install` 的测试程序里写死了 worktree 的路径（`CARGO_MANIFEST_DIR`），worktree 删掉后报找不到 `install.cmd`。`cargo clean -p` 工作区的 6 个包后恢复。以后 worktree 用自己的 target。
  - 性能测试受机器负载影响很大：DazBlenderMCP 的 Daz 和两个 Blender 在跑时，同一份代码的 drivers 阶段 0.69 s、pose 0.046 s，空闲时 0.42–0.45 s、0.026 s（读包也从 0.05 s 变成 0.07 s）。和第 36 项一样，只有空闲时测的那组算数。
  - `test_ifacialmocap_synth.py` 在第二、第三个提交的两轮里各失败一次（5.3、5.2，`first_recording_steady`，帧间隔 0.8 而不是 0.4），两次都正赶上 DazBlenderMCP 的 Daz、Blender 在跑；空闲时重跑都过（第三个提交两版各两次，记下的垃圾回收每次最长 2.8 ms，没有全量回收）。`platform-facts.md` 记过它对主线程停顿敏感：机器忙时也会这样，不是 29.2 的改动引起的。
- 和旧版的差异（都不影响合法的包读出和写出的内容）：超过 64 位的整数报 “expected integer”（Python 当整数检查）；`\u` 转义出的单个代理项被拒；非 str 的字典键照 `json.dumps` 转换；`is_compatible` 的 `own` 不合法时报 “not a version: 'x'”（旧版是 `int()` 的报错）；`load_json` 拒绝 NaN；`read_package` 跳过校验器已报出的坏 `strands`、`hd`、`cache` 记录，校验器对旧版抛 `KeyError`/`TypeError` 的坏输入报错误；
  `ABSOLUTE_PATH_PATTERN`、`VERSION_PATTERN`、`NAME_PATTERN`、`CONTENT_TYPE_PATTERN`、`SHOWN_URL_PATTERN` 和 `pointcache.HEADER` 没有了（只在旧模块里用，DazBlenderMCP 不用），私有函数也没有了。
- DazBlenderMCP：`schema.py` 删了，它的 `test_bridge_lists_match` 改前会跳过，`xtask/src/accept/blender5d.rs` 的 `bridge_format()` 改前会报错（找不到 `schema.py`）；替代用法在第三个提交后连同 25.2 的一起发给它的会话。
- 没测到：Linux 的 `.so` 和 CI；`dson.topology_fingerprint` 还是 Python，导入时对 `Buffer` 的面逐个读（做出列表），29.3 换成 Rust 时直接读。

## 29.3 的完成记录

- 29.3 C1（2026-12-18，75019ac）：SHA-1 和 `pose`、`camera`、`sliders`、`dson` 换成 Rust；旧模块和 `tests/test_{pose,camera,sliders,dson}.py` 删掉，原有测试改写成 `crates/dbb-format/tests/{pose,camera,sliders,dson}.rs`（60 个），只有 Python 看得到的部分（名字、签名、类型、异常、传 None 和传默认值的区别）在 `tests/test_core.py`；
  synth 的样本由 `tests/fixture_{pose,sliders,dson}.py` 写出。删之前新模块跑通了旧的 Python 测试（test_pose 18、test_camera 3、test_sliders 9、test_dson 26、test_shape_synth 8）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（26564 次，比较返回值、异常和对参数的改动；含 Bone、BonePose 记录各缺一个字段时每个函数的结果），只有 `read_dson` 读坏文件的 6 次不同，见下面第 1 条。和旧版的差异记为局限，不算偏离：
  1. `read_dson`：坏 JSON、坏 UTF-8 报 `ValueError`（旧版是它的子类 `JSONDecodeError`、`UnicodeDecodeError`），截断的 gzip 报 `zlib.error`（旧版 `EOFError`），超过 64 位的整数不收。本仓库和 DazBlenderMCP 都没有按这些类型捕获的地方。
  2. `write_dson(compress=True)` 写出的压缩字节和 Python 的 `gzip.compress` 不同（另一个 deflate 编码器）；头 10 字节和解压后的内容相同，同一份数据每次写出的字节相同。
  3. 显式传 `object_matrix=None` 当作单位矩阵（旧版报错，没有调用方这样传）；传入的记录在调用开始时整个转换一次，不改调用方的对象；缺的字段和转换出错的字段到读它的地方才报错，和旧版报错的位置相同（只看缺字段时；字段内容有误时可能比旧版早一步报出）。tests/blender 第一遍跑出 `test_animation_export_synth` 拿不带 `parent` 的骨骼调 `local_matrix` 失败，改成这样后补了 `fields_are_read_where_used`。
  4. `content_asset_id` 在 Windows 上比较路径时按 Rust 的规则转小写，少数字符可能和 Windows 自己的规则（`LCMapStringEx`）不同。
  5. 删掉的名字：`dson.NAME_PATTERN`、`FOLDER_PATTERN`（正则常量）、`camera._C` 以及各模块的私有名字和导入的名字（如 `utc_now`），本仓库和 DazBlenderMCP 都没有在模块外用到；`pose._scale_free` 暂时留给 `animation.py`，C2 删掉。
  6. 报错消息以 Python 3.13（Blender 自带的版本）为准；系统 Python 3.15 的除零消息和 gzip 头的 XFL 字节本身就和 3.13 不同。
- 29.3 C2（2026-12-18，4472a86）：`arkit`、`facecap`、`ifacialmocap`、`animation` 换成 Rust；旧模块、`tests/test_{arkit,animation,facecap}.py` 和 `test_ifacialmocap.py` 的 FrameTest 删掉，改写成 `crates/dbb-format/tests/{arkit,facecap,ifacialmocap,animation}.rs`（34 个）；
  PhoneTest 测的是 29.4 才换的 `tools/fake_ifacialmocap.py`，挪到 `tests/test_fake_ifacialmocap.py`；只有 Python 看得到的部分（`parse_frame` 收 bytes 和 bytearray、`swap_sides` 搬的是原来的列表对象、`layer` 调用时才读模块的 `GENESIS9`、`driven` 是 set、`chains` 和 CSV 的异常原样传出、胜出的界限按原值返回）在 `tests/test_core.py`，新加的几条各用一次变异证明会变红；
  synth 的样本由 `tests/fixture_{animation,facecap,ifacialmocap}.py` 写出。删之前新模块跑通了旧的 Python 测试（test_arkit 7、test_animation 9、test_facecap 14、test_ifacialmocap 6）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（13899 次，含随机生成的录制文件、iFacialMocap 帧的字节扰动、`figure_keys` 各字段损坏），格式正确的输入全部一致，103 次不同都在坏输入上。和旧版的差异记为局限，不算偏离：
  1. 该是列表的地方传 str 或 dict 报 TypeError（旧版有的把 str 当字符序列照样算出结果，如 `series("ab", 2)`、`channel_record(key, "ab")`、`to_properties` 的 `names` 是 str）；`same`、`varies` 遇到非空 str 报 TypeError（旧版无限递归，报 RecursionError）；`slots` 的 `previous` 只收整数。
  2. 错类型参数的报错类型或文字和旧版不同（如 ValueError 变 TypeError，KeyError 显示 `'1'` 而不是 `1`）；超过 64 位的整数按浮点算（`facecap.frames`、`timecode_rate`）或报 OverflowError（`slots`）。
  3. 删掉的名字：`facecap._rx`、`_ry`、`_rz`、`_BY_LOWER`、`_TIMECODE`，`animation._closure`、`_flat`、`_uniform_scale`，C1 留下的 `pose._scale_free`；本仓库和 DazBlenderMCP 都没有在模块外用到。
  4. 顺带改了前几批的报错：“对象没有某属性”一类现在是 AttributeError，和旧 Python 一样（`camera`、`dson`、`lights` 自 29.1、C1 起报成 TypeError）；报错消息里 `repr` 的不可打印字符按 `str.isprintable`（Unicode 15.1，同 Python 3.13）转义成 `\xNN`、`\uNNNN`；拆包非序列的消息改成 Python 的 “cannot unpack non-iterable … object”；`_csv.Error` 的类名原来写错（`module '_csv' has no attribute 'error'`），C2 才第一次用到，已改。
- 29.3 C3（2026-12-18，22e9923）：`material` 换成 Rust（`crates/dbb-format/src/material.rs`）；旧模块和 `tests/test_material.py` 删掉，原有测试改写成 `crates/dbb-format/tests/material.rs`（39 个，另加了体积、光泽层和双瓣高光取较强的一个、玻璃折进双瓣高光、Weighted 混合、未知亮度单位的警告、坏记录的报错、`resolve` 的调用顺序和它抛出的异常）。
  通道树的 8 个类（`Value` … `Quotient`）在 `crates/dbb-format-py/src/material.rs` 里是 Python 类：构造时的转换同旧版，字段可读可改，按类型和字段比较，不可哈希，`repr`、`copy`、`pickle` 照旧；每次调用把树转换给 crate 再转回来，贴图和树里不是通道的对象原样带回。只有 Python 看得到的部分在 `tests/test_core.py`，对新加的检查和 Rust 测试做了 12 个变异，11 个使测试变红；
  “去掉 `__hash__ = None`”那个仍是绿的（PyO3 给实现了 `__richcmp__` 的类自动设成不可哈希），那几行因此删掉。删之前新模块跑通了旧的 Python 测试（test_material 34 个，它的辅助函数要用的 `_mul` 等私有函数从旧模块借来）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（44106 次：随机材质记录，含坏值和坏结构；换 `resolve` 和 `resolve` 的调用顺序；随机通道树上的各个函数、`==`、`repr`；构造函数和常量），53 次不同，都是值为超过 64 位整数（`10**30`）的坏记录，换成 64 位以内的整数后 0 次不同。和旧版的差异记为局限，不算偏离：
  1. 属性值或颜色分量是超过 64 位的整数时不当数用，按缺省值算（旧版换成浮点数）；`Value.v` 是含 NaN 的元组时按值比较（旧版元组比较先看是不是同一个对象，所以同一个 NaN 算相等）。
  2. `Mono.mode` 不是 str、`Value.v` 被改成浮点和元组以外的值时报 TypeError（旧版前者当 "average" 算，后者到算术时才出错）；树深超过约 200 层报 RecursionError（旧版约 1000 层）；空 `Sum` 的值和整数元组的 `_reduce(…, "max")` 是浮点（旧版是 int）。
  3. `recipe` 的 `resolve` 缺省是 None，意思同旧版的 `lambda path: path`（旧版显式传 None 会在第一张贴图处报错）。
  4. 通道节点每次是新建的：旧版有的函数原样返回传入的节点（如 `_times(a, Value(1.0))` 就是 `a`），现在返回相等的新节点；贴图路径和非通道对象仍是原对象。
  5. 对通道类求哈希的报错消息带模块名（`unhashable type: 'dbb_format.material.Value'`，旧版是 `'Value'`）。坏属性值（str、list、tuple）取 `"value"` 时的 TypeError 按 Python 的原话，在 `material.rs` 里单独处理（`record::field` 对它们的消息是 “object is not subscriptable”，其他模块没改）。
  6. 删掉的名字：`volume`（第一个参数是 `_Props`）、`_Props`、`_mul`、`_div`、`_add`、`_sub`、`_lerp`、`_product` 和 `_uber` 等私有函数；本仓库和 DazBlenderMCP 都没有在模块和它的测试以外用到。`shading.py` 用的 `_reduce`、`_mean`、`_times`、`_one_minus`、`_mix`、`_sum`、`_mono`、`_quotient` 保留。
- 29.3 C4（2026-12-18）：`mailbox` 换成 Rust（`crates/dbb-format/src/mailbox.rs`，绑定在 `crates/dbb-format-py/src/mailbox.rs`），29.3 至此做完。
  两端共用的规则（请求 id、认领标记和独占创建、收件箱里哪些文件算请求、UTC 时间的写法、默认信箱目录）直接用插件的 `daz/plugin/mailbox`（`dbb_mailbox::mailbox`）：它多编一个 `rlib`，`mailbox` 模块公开，拆出 `take_marker`、`unclaimed` 两个函数，插件自己的 `claim`、`pending` 改用它们，行为不变。
  旧模块和 `tests/test_mailbox.py` 删掉，原有测试改写成 `crates/dbb-format/tests/mailbox.rs`（20 个，含认领对认领、认领对撤回两组各 1000 次的竞争；另加了同一文件时间按名字排、隐藏文件和目录不算请求、`utc` 和 `parse_utc` 的边界、时钟或 sleep 出错时 `wait` 停下）；只有 Python 看得到的部分（参数按旧版转换：`dict(sender)`、`int(pid)`、`str(message)`、`float(seconds)`；`claim` 返回传入的同一个路径对象；
  自带的 `sleep` 收到原来的 `poll` 对象；写不了时报 OSError，坏消息报 MailboxError；`wait` 缺省用真的时钟和 sleep）在 `tests/test_core.py`。对新代码做了 17 个变异（crate 9 个、绑定 7 个，另把插件核心的独占创建改成普通创建：两组竞争 1000 次里分别有 1000 次、712 次两边都赢），全部使测试变红；变异恢复后要刷新文件的修改时间（`Copy-Item` 带回备份的旧时间，cargo 会沿用变异后的编译结果，这次碰到一回，刷新后重跑全过）。
  删之前新模块跑通了旧的 Python 测试（test_mailbox 15 个，系统 Python 3.15 和 Blender 的 3.13 上都过；它用到的私有函数 `_write` 按旧版写了替身，`default_root` 的比较改成先 `normcase`）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块对照（24346 次：路径函数、`utc`、`parse_utc`、`new_request` 的随机输入；
  200 个随机信箱目录各复制两份，旧模块和新模块各操作一份，比较返回值、异常和操作后的目录内容，含坏 JSON、无效消息、过期在场文件、隐藏文件、目录、杂项文件、`wait` 的三种结局），1970 次不同，都属于下面第 1–5 条。和旧版的差异记为局限，不算偏离：
  1. `default_root()` 是插件找的那个目录的写法：`/` 分隔、长文件名、系统临时目录按 `GetTempPath`（先看 `TMP`，同插件的 Qt；旧版按 `tempfile`，先看 `TMPDIR`、`TEMP`，变量不同时两端会找不同的目录）；这些变量一致时和旧版是同一个目录。`tests/blender` 里比较信箱目录的地方本来就先 `normcase`。
  2. `pending` 按插件的规则认请求：隐藏文件、名为 `<id>.json` 的目录、id 为 `.` 或 `..` 的文件、名字不是 UTF-8 的文件不算（旧版都算，id 为 `.` 的那种还能被认领；对照里 738 次）。
  3. `utc` 的范围是 1–9999 年，超出报 ValueError，超出 64 位 time_t 报 OverflowError（同旧版）；旧版在 Windows 上 3000 年以后和接近 1 年时报 OSError（平台 `gmtime` 的限制，对照里 579 次）。
  4. `parse_utc` 只认 `utc()` 和 JavaScript `toISOString()` 那一类扩展格式：`YYYY-MM-DD`、任一分隔字符、`HH[:MM[:SS[.或,小数]]]`、`Z` 或 `±HH[:]MM`；基本格式（`20261205T131530Z`）、周日期、只有小时或带秒的偏移、偏移前有空格、分钟是 60 的偏移报 ValueError（旧版能读，270 次），没有偏移的时间也报 ValueError（旧版当本地时间读，87 次），两边都拒绝的输入有的报错文字不同（290 次）。唯一的调用方 `listeners` 读的 `updated` 先经过 schema 校验，只会是扩展格式。
  5. `other_versions` 只收 str 的 `plugin_version`（别的类型报 TypeError，旧版原样返回；`listeners` 给的在场记录经过校验，都是 str）。
  6. `wait` 的 `clock`、`sleep` 缺省是 None，意思同旧版的 `time.monotonic`、`time.sleep`（sleep 时释放 GIL）；`new_id` 末尾 8 位十六进制来自系统随机源做键的哈希（加计数器、时间和进程号），不是 `secrets`，只用来防重名；`now`、`stale_s`、`max_age_s` 传错类型时的 TypeError 是 PyO3 的文字（“argument 'now': …”）。
  7. 删掉的名字：私有的 `_check_app`、`_write`、`_take_marker`、`_remove` 和导入的模块（`datetime`、`os`、`secrets`、`tempfile`、`time`、`package`、`schema`）；本仓库和 DazBlenderMCP 都没有在模块和它的测试以外用到。

## 29.4 `synth` 和假手机改成 Rust，`dbb_format` 变成编好的模块（2026-12-23 完成）

- 范围和做法（用户 2026-12-17 确认的范围，“已答复”第 46、54 条；做法 2026-12-23 按 `docs/调研-2026-12.md` 第 20 节细化，没有偏离）：
  1. 新 crate `crates/dbb-synth`（4,859 行，含测试），`cargo xtask synth call|constants|bvh|package|phone`。Python 的随机数用自己写的同一种算法（MT19937），数值逐位相同。
  2. Blender 和 Python 的测试经 `tests/_synth.py` 调它；`dbb-format` 的 Rust 测试直接用这个 crate，不再先写样本文件（`tests/fixture_*.py`、`synth_fixtures.py` 删了）。
  3. 扩展里只剩一个文件 `dbb_bridge/dbb_format.pyd`（Linux 是 `dbb_format.abi3.so`），开发时在 `src/dbb_format.pyd`；子模块由模块自己登记进 `sys.modules`；载入失败的说明在扩展的 `__init__.py`；清单加了 `platforms`。
  4. DazBlenderMCP 的实测驱动里用 `synth` 的三处（51、5a 的相机和灯光）同一次改动里换成命令。
- 验收：
  1. 删 Python 之前比了 5,220 次调用（每个函数和常量），没有一处不同；任一边改坏一处，比较就变红。`cargo xtask check` 两边都过；`tests/blender` 的 40 个在 5.2.6、5.3.1 全过，第一步和第二步之后各跑一遍；mcp 的 `accept blender 51`、`5a`、`5b` 是 55、55、59 条全过。
  2. 扩展 zip 能构建，装进临时配置可用（`check_ext_zip.py`）；模块文件是垃圾或缺失时，启用扩展报 “Ferry's compiled module (dbb_format) did not load” 加原因（`test_core_load.py`，两种都测）；`ferry-install diagnose` 的真实 Blender 测试也过。负向对照：去掉 `sys.modules` 登记，`test_core.py` 有 3 个错误；留着带 `__init__.py` 的旧文件夹，它也变红，`cargo xtask pymodule` 会把旧文件夹删掉。
  3. 仓库里没有 `src/dbb_format/*.py` 和 `tools/fake_ifacialmocap.py` 了。
- 没验的：Linux 上的模块和 `platforms` 的效果，等下一次 CI；`.github/workflows/ci.yml` 第 5 行的注释还是旧路径，和 68.2 的 CI 改动一起改（动 CI 先问用户）。
- 代价：测试每次调用起一个进程，约 17 毫秒；用得最多的 `test_rigify_hands_synth.py` 从约 83 秒变成约 92 秒。
- 顺带修了一个测试：`test_ifacialmocap_synth.py` 的 `first_recording_steady` 在改之前就会偶发变红（旧版 6 次里 1 次，换 Rust 后 14 次里 4 次）。原因是它模拟的卡顿写着 50 毫秒，实际是 55 毫秒，等着的最新一帧有时超过半格，录制就跳一格。改回 50 毫秒后 12 次全过，两个负向对照照样变红。
