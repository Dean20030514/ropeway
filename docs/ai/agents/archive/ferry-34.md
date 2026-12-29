# Ferry 第 34 项：DAZ Script 的重复

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-18，范围 1 887a7ad，范围 2 332ba55），一处偏离（用户批准，“已答复”第 55 条）：剩下的两份 PNG 块遍历不合并，留给第 38 项。原文和对照记录在 `history.md`。

## 34. DAZ Script 的重复

- 来源：候选第 17 条（26.2 只能在 DAZ 里验证、没合并的部分；清单在 `history.md` 26.2 一节）。
- 范围：
  1. `dbb_link.js` 用的 `asciiJson`、`folderOf`、`readText`、`writeText`、`PLUGIN_VERSION` 挪进新模块 `dbb_util.js`；`dbb_export.js` 照旧导出同名（DazBlenderMCP 调它的公开名字），`dbb_link.js` 不再载入 3542 行的 `dbb_export.js`（第 32 项的轮询也受益）。
  2. 26.2 留下的重复：`dbb_export.js` 相机和灯光的父对象、动画采样，`dbb_import.js` 的几个设置函数，`Send to Blender.dsa` 的 `shapesOn`；DAZ 一侧的测试里 G9 记录函数（合成 `tests/daz/g9_lib.js`）、三份 `waitFor`、三份 PNG 块遍历、`sliders_g9.dsa` 的 readJob/stepper/finish；`render_compare.dsa` 和 `iray_lib.js` 先查清为何各留一份。
  - 合并的函数不带状态（`require()` 一次运行里每个文件只载一次，模块级状态会变成共用）；“旧导出器”对照改为复制整个文件夹；安装器、发布包审计和 DAZ汉化 的字符串检查覆盖新文件。
- 验收：
  1. 受影响的实测在独立 DAZ 实例里重跑，结果与改前逐项相同；`node --check`、`cargo xtask check` 通过，测试数不减。
  2. 负向对照：去掉 `dbb_export.js` 时 `dbb_link.js` 仍能载入。
  3. 行数变化写进记录。
- 代价：几次独立 DAZ 实例的实测。排在第 32 项前。
- 已完成（2026-12-18，范围 1 887a7ad，范围 2 332ba55）：一处偏离（用户批准，
- 进展（2026-12-18）：范围 1 做完，没有偏离。新模块 `dbb_util.js`（51 行，无状态）放 `asciiJson`、`writeText`、`readText`、`folderOf`、`PLUGIN_VERSION`；`dbb_export.js` 从它取这四个函数、照旧导出同名，自己的 `const PLUGIN_VERSION = "0.4.0";` 一行留着（DazBlenderMCP 的安装程序和验收 daz19 从这一行读版本），3716 → 3692 行；`dbb_link.js` 只载入 `dbb_util.js`（457 → 458 行）。
  `xtask release` 的版本一致检查加上 `dbb_util.js`（负向对照：把它的版本改成 0.4.9 时 `versions_agree` 变红）。发布包和安装器照整个文件夹复制，不用改；DAZ汉化 的检查读整个文件夹。验收 2：`tests/daz/link_alone.dsa`（命令见 `acceptance-commands.md`）8 项全过，去掉 `dbb_export.js` 后 `dbb_link.js` 载入、发出、列出、读回、领取请求，处理时写回失败的回复（载入器要导出器）；
  负向对照用改前的脚本，`dbb_link.js` 载入失败（“Could not load module at: ./dbb_export.js”）。回归：`tests/link_camera.py`（相机、灯光一键发送 4 轮）、`tests/link_g9.py`（G9 往返）全过。“旧导出器”对照的取法写进 `acceptance-commands.md`（有 `dbb_util.js` 的提交要取整个文件夹）。
- 进展（2026-12-18，范围 2）：除“三份 PNG 块遍历”外做完，那一处按用户决定留给第 38 项（见最后一条）。
  - 产品脚本：`dbb_export.js` 相机和灯光共用 `parentOf`，`differs`、`series` 提到模块级（动画采样一处），两处导出号共用 `exportedId`；`dbb_import.js` 合出 `withLimitsOff`、`presetTargets`、`misses`、`outsideLimits`、`limitsNote`、`warnMissing`、`setPropValue`，`withUnlocked` 返回是否上过锁（`cameraProp` 的报错不同，没合）；`Send to Blender.dsa` 的 `slidersOff`、`shapesOn` 共用 `savedKeys`、`saveKeys`。行数 3692 → 3683、1421 → 1409、398 → 401，合计 5511 → 5493。没有新的界面字符串。
  - 测试：G9 记录函数（`followersOf`、`propOf`、`baseCached`、`record`、`readJson`）合成 `tests/daz/g9_lib.js`（123 行，无状态），三份的差别改成选项：记录的模型固定还是每次重找、带不带跟随模型自己的骨骼、不在基础精度时改回还是报错；`sliders_g9`、`anim_to_daz_g9`、`shape_g9` 用它。
    三份 `waitFor` 进 `harness.js`，`sliders_g9`、`anim_to_daz_g9` 自己的 readJob、stepper、finish 换成 `harness.js` 的。六个测试脚本 1924 → 1667 行，加上 `g9_lib.js` 净减 134 行。其余脚本的 `record(state)`、`record(frame)` 记的东西不同，不算同一个函数，没动。
  - `render_compare.dsa` 和 `iray_lib.js`：提交记录里没写为什么各留一份。两份的 Iray 设置确实不同：`render_compare.dsa` 的直接读任务文件、总画穹顶、存色调映射、把设置写进 `result.json`，渲染尺寸是正方形；合并会改它的输出，还要重跑第 18 项的 Iray 验收。按范围只查清，不合并。
  - 验收 1，产品脚本：新对照测试 `tests/daz/same_scripts.dsa`（命令见 `acceptance-commands.md`），改前（887a7ad 的脚本）对改后 15 项全过（运行 `20261218-035520-SameScripts`）：同一会话里 G9 加 Toon Base Shorts、手臂关键帧、挂在头部骨骼上焦距打关键帧的相机、挂在左手的聚光灯、点光、挂在相机上的平行光，新旧导出的 22 个文件相同；三个 Blender→Daz 包（变形加姿势、带 82 条限位提示的动画姿势、体型加姿势）新旧各载入一次，结果和约 1 万个数值属性相同；
    衣服平滑设置相同。负向对照（去掉骨骼父对象、留一个通道不上锁、布尔值取反）`export_same_files`、`load_1_same_scene`、`load_2_same_scene`、`smoothing_same` 变红。第一次跑时三个包的清单还是合并前的路径，新旧都没载入成功，“相同”是空比较：为此加了 `load_<k>_ok`（每次都要成功并载入了东西），包复制到 `work/item34-pkgs` 改路径后重跑（取法写进 `acceptance-commands.md`）。
  - 验收 1，测试脚本：`sliders_g9`（导出模式）、`anim_to_daz_g9`（G9 的重定向组合，5.3）、`shape_g9`（back 模式，5.3.1 的组合）各用旧版和新版跑一次，输出逐个文件比较：`anim_to_daz_g9` 除一次载入的耗时外 65 个文件逐字节相同；`sliders_g9`、`shape_g9` 的记录在 1e-4 cm 内相同（最大 4e-5 cm），导出的包只差顺序和 `.bin` 偏移。同一份 `dbb_export.js` 在两次 Daz 会话之间就是这样（记进 `platform-facts.md`），不是测试改动带来的。`tests/link_camera.py`、`tests/link_g9.py` 重跑全过。比较两次运行的脚本是一次性的，没进仓库。
  - `node --check` 全部通过；`cargo xtask check` 通过（三个 Python 各 190 个测试；这次没有增删 Rust 和 Python 测试）。
  - 偏离（用户批准，“已答复”第 55 条）：三份 PNG 块遍历只剩两份 Python（第三份已在第 29 项换成 Rust 的 `png.rs`）：`tests/daz/light_fit.py` 读 Iray 的 8 位彩色 PNG、处理五种行过滤，`tests/test_render_job.py` 只读自己写的未过滤灰度 PNG，相同的只有约 8 行读数据块的循环；第 38 项要把这些测试驱动换成 Rust（`light_fit` 在 38.2，`test_render_job` 在 38.4）。不合并，留给第 38 项。
