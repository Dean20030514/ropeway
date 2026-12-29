# 第 68 项：开发工具和实测驱动合成一套（2026-12-23 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 68.1. mcp 实测驱动共用的骨架（2026-12-23 完成）

- 范围照用户选的“只合点名的两类，重跑 15 项”（原 mcp 第 41 项第三批），只动 `mcp/xtask/src`：
  - Blender 一个版本的一次会话：起一个带窗口或后台的 Blender，等它监听，连上服务器，跑这一项自己的检查，再查它退出时收走在场文件。原来 7 个驱动各写一遍，现在是 `accept/scene.rs` 的 `window_session`、`background_session`、`two_phases`、`listed_names`。
  - DAZ 一项的收尾：读 `result.json`、查场景已清空、查真实配置没变、记下别的会话新建的东西；4a、9b 两项整个驱动相同，合成 `daz.rs` 的 `drive_prompted`。
- 代码少了约 150 行（17 个文件，加 295、删 448，含说明注释）。没合的：各项自己的检查、参数和只有一处用的步骤。
- 验收：检查名、顺序、结果和 12-17、12-18 的记录逐条比。重跑了 16 项：Blender 3、4b、5c、9a、11、13、22，DAZ 4a、5a、5c、9b、11、13、19、22、29d，全部退出码 0，没有失败的检查。15 项逐条相同；DAZ 19 多一条“没启动的 Blender 都还在”：这条只在运行期间没有别的 Blender 开关时才查，12-17 那次有（当时记成了提示），与这次改动无关。改动前的 Blender 5c 需要 DAZ 5c 先导出的包，所以多跑了一项 DAZ 5c。
- 负向对照：比对脚本把一条检查改名后报“不同”。

## 68.2. 两个 xtask 合成一个，CI 挪到根目录（2026-12-23 完成）

- 用户原话：“执行第 5 步，然后停止：68.2：两个 xtask 合成一个，CI 文件挪到根目录并改两处”。
- 布局：`mcp\xtask`、`bridge\xtask` 合成根目录的 `xtask\`，一个包、一个 `xtask.exe`；`cargo xtask` 的别名只剩根目录 `.cargo\config.toml` 里的一份（cargo 会往上层找，在 `mcp\`、`bridge\` 里照样能用）。先一次提交只 `git mv`，再一次提交改内容，这样 `git log --follow` 跟得住。
- 命令：原来的每一条都还在，写法不变。两边都有的 5 条（`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run`）看在哪个文件夹里运行：`mcp\` 里做 mcp 的，`bridge\` 里做 Ferry 的，在根目录两边依次都做（`xtask/src/side.rs`）。例外：`daz-run` 在根目录会拒绝，因为实例前缀、信箱变量两边不同；`build-daz-plugin --out` 在根目录也拒绝，否则两个插件会编进同一个文件夹。新增的只有这些：Ferry 的 `build-blender-ext` 也认 `--debug`（没有作用，它的模块总是 release 版）。
- 合掉的重复代码：`util`、`blender`、`blender_ext`、`daz_plugin`、`check`，和 `release` 里两边相同的部分（许可证清单、`SHA256SUMS`、打 zip、读版本号）。两边真正不同的放在 `release/mcp.rs`、`release/bridge.rs`、`daz_run/mcp.rs`、`daz_run/bridge.rs`。xtask 两边合计少了约 430 行。驱动原样挪，只改了找 Ferry 的 xtask 的地方（现在在 `bridge\` 旁边；旧提交的 `--bridge` 快照自带的也认）。
- 平台：mcp 的部分只在 Windows 上编译（`#[cfg(windows)]`），Linux 上编的、测的和以前一样只有 Ferry 那一侧；在 Linux 的根目录运行会说明跳过了 mcp，在 `mcp\` 里运行则退出码 2，不会假装通过。
- 变量：构建和测试用的 17 个 `DBB_*`、`DBMCP_*` 改名 `ROPEWAY_*`，不留旧名（第 66 项的表）。例外是 `DBB_BLENDER_ROOT`：`ci.yml` 还在设它，而用户只准了改两处，所以 `xtask/src/blender.rs` 先认新名、再认这个旧名。
- CI：`bridge/.github` 挪到根目录；`ci.yml` 改了用户准的两处（`cargo check` 从 `--workspace` 改成 `-p` 列表，注释里模块的旧路径）。还没改的列在规划第 68 项。
- 检查：
  - 测试：改前两个 xtask 有 116 + 43 = 159 个测试，现在也是 159 个：两边重复的 5 个合掉了（超时的程序会被结束、编到哪个文件夹、构建戳只对自己的 DLL 有效、选 MIT 许可、mcp 的“Blender 在哪”），新加 5 个（看文件夹分两侧、根目录两侧都做、两种布局都找得到 Ferry 的 xtask、`check` 测到工作区的每个包、Blender 运行记录写在 mcp 那侧）。其余包的测试数没变：mcp 214、Ferry 469、`crates\` 24。Python：mcp 63、Ferry 48，各在 3 个 Python 上跑。
  - 整套：根目录 `cargo xtask check --require-blender` 跑了四次：前三次各只有 1 个测试失败（三次都不是同一个，见下面“顺带发现”），第四次全过，退出码 0（146 秒；Rust 865 个，Python 63 和 48 个，各 3 个 Python）。`mcp\` 和 `bridge\` 里也各跑过一次 `cargo xtask check --only-this-python`，都通过。
  - 实测抓到一个检查没抓到的错：合并时把 mcp 的 Blender 运行记录写到了 `bridge\work\blender-runs`，而 DAZ 那侧的验收从 `mcp\work\blender-runs` 找交接文件。改成读写共用一个函数（`live/blender.rs` 的 `runs`），加了测试，改回错的那侧会变红。
  - 命令：25 种写法（每条旧命令至少一次，三个文件夹里）的退出码都和预期一致。两个插件从零编译并跑过自带的测试，两个发布包从零打成，`SHA256SUMS` 全对，Ferry 包的审计通过；和上一次的包比，多出和少掉的文件都来自两次打包之间的功能提交。旧的 `build`、`dist`、`release` 打包前先挪开，之后原样放回。
  - 真 Blender（5.2.6、5.3.1，隔离实例）：`blender-run --version all` 跑 `test_ifacialmocap_synth.py` 通过；`accept blender` 5a（55 条）和 5d（31 条）全过，检查名和顺序与改之前的记录逐条相同，它们会反过来调用 Ferry 的 xtask。
  - 隔离 DAZ：两侧各跑一次 `daz-run`（mcp 用 `item29d_scene.dsa`，Ferry 用 `probe_timer.dsa`），退出码 0，实例都清掉了；`accept daz` 5d 读到 Blender 那侧留下的交接文件，通过。
  - 负向对照 10 个，每个都先确认改动落下、变红，再还原变绿：xtask 或 `crates\` 的文件缺许可证文件头、驱动里写了 `SPEC.md` 没有的规则、两边的许可证清单各少一个包、两边 `CMakeLists.txt` 的版本号各改错、工作区多一个或少一个包、mcp 扩展的 id 改错。
  - Linux 只做了类型检查（`x86_64-unknown-linux-musl`，没有警告），没有跑测试：WSL 里没有装 cargo。`ci.yml` 改过的那条命令在本机跑过，退出码 0；CI 本身没有跑过。
- 顺带发现（没改）：三个测试在整套检查里各失败过 1 次，都是时间卡得紧。它们和被测的文件这次都没有动过（和改之前逐字节相同）；后两次失败时，同一套 Python 测试从 25 秒左右变成 45–57 秒，多半是机器忙：随后查到另一个会话正在同一台电脑上跑大量短进程。
  - `mcp/tests/test_blender_ext.py` 的 `test_a_render_past_its_limit_is_stopped`：只给子进程 1 秒来启动并渲出东西。让子进程启动时多花 1.2 秒，2 次都是同样的失败；单独跑 12 次全过。
  - 同一文件的 `test_a_stop_saves_what_was_rendered`：要求停下后 1 秒内结束，那次用了 1.18 秒。
  - `mcp/rust/tests/stdio.rs` 的 `stdin_close_withdraws_calls_in_flight`：之后单独跑 30 次、8 个并行跑 240 次都没有再现，原因没有查实。客户端断开后服务器最多等 0.2 秒撤回请求（`CLOSE_WAIT_S`；Claude Code 0.3 秒后结束整个进程树），机器忙的时候可能来不及。

## 68.3. Ferry 的 Python 实测驱动改成 Rust（原 Ferry 第 38 项，2026-12-23 完成）

- 用户原话：“执行第 1 步，然后停止：Ferry 的 Python 实测驱动改成 Rust（4,881 行），分四批；验收还是草稿，开工前确认”。开工前在对话里定了三条：对照用“同一份输入各跑一遍”；没有 Ferry 才能跑的两条用“临时卸载 Ferry 再装回”；`tests\` 里“留 3 个，多改 1 个”。
- 结果：`bridge\tests\daz` 不再有 Python，`bridge\tests` 顶层只剩 `_support.py`、`_synth.py`、`test_core.py`。`bridge\` 里的 `cargo xtask accept` 有 `menu`、`link`、`link-camera`、`quick-dialog`、`release` 五个自己起 DAZ 的驱动，`daz-check` 20 个核对（`daz-run --then-check <名字>` 也能起），`make-job` 6 种任务。代码在 `xtask/src/accept/bridge/`，29 个文件、非空 7,588 行（含 86 个测试），比换掉的 Python 长。四次提交：`7c7461d`、`387f51d`、`af412c4` 和第四批。
- 对照（同一份输入各跑一遍）：
  - 核对脚本：35 组（一个核对加它的运行文件夹和选项），34 组两版的检查名、顺序、结果、数值、退出码和写出的文件相同。剩下的一组是 `erc --negative`：Python 版从 29.1 起就跑不了（它要的公式模块已经是 Rust），Rust 版恢复了，两条错误的规则都如预期不通过。
  - 生成任务：18 种写法，生成的文件相同（去掉写着生成者的那行注释和时间）。
  - 自己起 DAZ 的驱动：7 种用法两版各实测一次，检查和记录相同，退出码都是 0。
  - `tests/blender/camera_back.py` 原来导入 `make_camera_job.py`，现在读 `accept make-job camera` 写的 `markers.obj`。Blender 5.2、5.3 里改前改后的包相同（时间除外），渲染图每张 36 万像素里最多 2 个差超过 0.001（坐标在 OBJ 里是 6 位小数）。
- 负向对照：每个核对、驱动和任务各改坏一处判断或一个值，都变红；`light-fit` 只量数值，没有判断，改坏后数值变了。
- 没有 Ferry 的环境：用户点了一次 UAC，16:09:37 到 16:16:53，约 7 分钟。没有真的卸载：把编好的测试版 DLL 临时换进 `plugins`，把真实内容库里 Ferry 的脚本文件夹挪开，跑完换回；Blender 的配置和安装记录没有碰。事后核对 DLL（`29DED2AC`）、5 个脚本、两个 Blender 的设置和扩展、`plugins` 的文件，都和之前相同。
- 今天的数据上两版都红、和这次改动无关的：`arkit-g9` 的检查组（`rigify-20-amp30-posed`，已知局限）、`retarget-to-daz` 的一组、三个旧的 LinkG9 运行，还有 `export-uvsets`（它要的旧导出器得先把 `FORMAT_VERSION` 改成今天的，而且 G9 的 6 个文件因后来的规划项已经不同；写在 `acceptance-commands.md` 那一行）。
- 和 Python 版不同的地方（不影响判断）：出错退出时退出码是 101，不是 1；失败的运行里，无穷大在 JSON 里写成 null。
- 检查：每批提交前在根目录跑 `cargo xtask check`，退出码 0；第四批加 `--require-blender`，退出码 0。
- 顺带发现（没改）：`daz-run --then <check.py>` 现在没有人用，留着给临时脚本；`bridge/tests/_support.py` 里 `sample_d2b`、`validate_root`、`get_path`、`strip_type`、`iter_records` 在这次之前就没有人用了。

原来的范围、分批和验收（从规划挪来）：

- 2026-12-18：并进根目录第 68.3 项（根目录规划“已答复（2026-12-18，合成一个产品）”）。范围和分批照本项。
- 来源：候选 R5（全局约定：能用 Rust 的都换）；调研第 19 节。用户 2026-12-18 定了顺序和分批（“已答复”第 54 条）；验收按全局约定的替换规则起草，用户 2026-12-23 开工前确认，改动写在下面各条里。
- 范围：`tests/daz/*.py`、顶层实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`）和 `tests/test_real_daz.py`、`test_render_job.py`、`test_live_scripts.py`、`test_daz_versions.py`（最后一个 2026-12-23 用户确认时加进来，45 行，改成 `dbb-format` 的测试），共约 4900 行 Python，
  改成 `xtask/src/accept/` 里的命令，照 DazBlenderMCP 的做法：`cargo xtask accept …`，DAZ 跑完后的核对用 `daz-check <名字>`，由 `daz-run --then-check` 启动；直接链 `dbb-format` crate，不另建测试 crate。`_support.py` 留 Python（`tests/blender` 里五个脚本导入它）。互相导入的脚本一起换（`check_sliders_g9` 被另外四个导入，`make_render_job` 被相机和灯光的任务脚本导入）。
- 分批（每批一次改动，同一次删掉换下的 Python 和它们在文档里的用法）：
  - 38.1：`accept` 分派、`daz-check`、`daz-run --then-check`（现在 `--then` 要 Python），`menu_actions`、`link_g9`、`link_camera`、`quick_send_dialog`、`_real_daz`（连同 `test_real_daz`），`check_load_g9` 和 `check_link_g9`。完成（2026-12-23）；`accept_release` 从 38.2 提前到这批（它导入 `_real_daz` 并启动其中两个驱动，互相导入的一起换），`test_daz_versions` 也在这批。
  - 38.2：不用 `dbb_format` 的核对 `check_jcm`、`check_load_graft`、`check_undo_clothing`、`check_undo_timeline`、`light_fit`；只用已是 Rust 的模块的 `check_shape_g9` 和 `check_apply_g9`、`check_erc`（恢复 `--negative`）、`check_hd_order`、`check_probe`。完成（2026-12-23）。
  - 38.3（29.3 之后）：`check_sliders_g9` 一组（`check_arkit_g9`、`check_arkit_bake_g9`、`check_anim_to_daz_g9`、`check_retarget_to_daz`）、`check_uvsets` 和 `check_export_uvsets`、`make_clothing_probe` 和 `make_undo_job`、`check_scale`、`make_load_probe`。完成（2026-12-23）。
  - 38.4：（29.4 已完成）`make_render_job`、`make_camera_job`、`make_light_job`、`test_render_job`，最后删掉 `test_live_scripts.py`。完成（2026-12-23）；`tests/blender/camera_back.py` 原来导入 `make_camera_job`，改成读 `accept make-job camera` 写的 markers.obj。
- 顺序：根目录第 57 项（daz-run、Windows 辅助、zip 合成一份）之后，免得多出第三份同样的辅助函数。开工前和 DazBlenderMCP 对一下：它的 `live/mod.rs`（`py_eq`、`py_cmp`、`wait_until`、`read_json`）和 `accept/daz.rs`（`daz_run`、`DazCheck`/`run_steps`、`finish_record`）是否挪进共用的 crate。
- 验收（用户 2026-12-23 在对话里确认）：
  1. 每批 `cargo xtask check` 通过。对照用同一份输入各跑一遍（原草稿是和最后一次 Python 版的记录比）：核对脚本对同一个 DAZ 运行文件夹先跑 Python 版再跑 Rust 版，检查名、顺序、结果、数值、退出码和写出的文件相同；生成任务的脚本比生成的文件；自己起 DAZ 的驱动两版各实测一次。
  2. 负向对照：每个换过来的核对改坏一处判断时变红。
  3. 换下的 Python 文件、AGENTS.md 命令表和 `acceptance-commands.md` 里的旧用法在同一批删掉。`tests/` 下留下的 Python 是 `_support.py`、`_synth.py`、`test_core.py` 和 `tests/blender`（原草稿只留 `_support.py`；`_synth.py`、`test_core.py` 测的是 Blender 载入的扩展模块，给 `tests/blender` 用）。
  4. 菜单项（11.1）和发布包验收的 DAZ 部分要在没有装 Ferry 的真实环境里跑：用户同意为此临时卸载 Ferry，跑完装回同一版（0.4.0），UAC 由用户点；只限这一次。
- 代价：每批都要独立 DAZ 实例的实测（重任务）。

## 68. 一套开发工具

- 范围：
  - 两个 xtask 合成根目录的 `xtask\`（一个包）：已完成（68.2）。
  - 实测驱动合成一套，共用同一套 `accept`、`daz-check`；mcp 第 41 项的第三批和 Ferry 第 38 项（R5）并进来：已完成（68.1、68.3）。
- 分批（bridge 审过后调了 68.1、68.2 的先后）：
  - 68.1：已完成（2026-12-23），mcp 驱动里重复最多的两类合并了，记录在 `history.md`。
  - 68.2：已完成（2026-12-23），一个 xtask，CI 挪到了根目录，记录在 `history.md`。
  - 68.3：已完成（2026-12-23），Ferry 的 Python 驱动换成了 Rust（原 Ferry 38.1–38.4），记录在 `history.md`。
  - 不换的：`tests/blender` 的 Python 和 `tests/daz` 的 `.dsa`/`.js` 在宿主里跑，留着。
- CI 在 Linux 上从根目录跑 `cargo xtask check --require-blender` 和 `cargo xtask build-blender-ext --zip`，后面各项改完都要照常能跑。
- `ci.yml` 里还没改的，第一次推送之前要再问用户：只改 MCP 服务器（`crates/ropeway`）的提交也会触发，而 Linux 上测不到它。可以用 `paths:` 排除，或者另加 Windows 任务（mcp 第 16 项）。路径随第 73 项改成了新位置。
- 验收：
  - 68.1、68.2、68.3 都已验收，见 `history.md`。本项只剩上面 `ci.yml` 的一条。
