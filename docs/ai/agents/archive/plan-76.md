# 第 76 项：删死代码和重复的代码（精1）（2026-12-24 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 删掉约 1,300 行（155 个文件，+1,000/−2,360，含挪动后改的行）：五个没人启动的探测和检查脚本、测试辅助里没人用的函数、`daz-run --then`、合并前的在线文件名写法、`DBMCP_PRESENCE_LOG`、`send_to_daz(wait=True)`；`crates\daz-run`、`crates\zip` 并进 `xtask`（`src/daz_run/driver.rs`、`src/zip.rs`），`ci.yml` 第 104 行去掉这两个包名；71 个测试脚本开头写错的 `daz-run` 命令改对。
- 扩展里两半各写一份的小函数合成一份：`importer.activate`、`importer.daz_rig`、`importer.deformed_meshes`、`rigify_rig.channelbag`、`shading.named_attribute`、`exporter.is_inside`、`exporter.export_warnings`。最后一个统一了一处措辞：雕刻细节没送出去时，两边都说“… above the base level is not sent (怎么送)”。
- 测试工具里五份写 PNG 的代码合成 `crates/ropeway/tests/common/fake.rs` 里的一份；Python 里第二份工具参数检查删掉，它断言的 52 种调用搬到 `tool_definitions.rs`，对着服务器真正用的 `catalog.rs`。
- `dbmcp_tools.dsa` 里五处对旧版互传脚本的兼容换成一条：脚本和插件的版本要一样，否则 `failed` 并提示运行 `ropeway.exe`。后果有两个：只更新了脚本、插件还没换时 AI 的导出和载入会拒绝（菜单和一键发送不受影响）；以后版本号升高，带 `--repo-scripts` 的实测要先装同版本的 DLL。`accept daz … --transfer <旧快照>` 因此没有用处了，一并去掉。
- 规划之外顺手做的一件（第 75 项留下的问题“能不能合”）：AI 工具 `load_from_blender` 自己的那份退回删掉，改用加载模块的 `loadOrPutBack`，失败后和 `Load from Blender` 一样完整放回。规格 D11、D12 跟着改。
- 没做：`daz\plugin` 的 C++ 没动，所以 DLL 不用重编；测试脚本里相似的小函数没有合（规划写明不做）。
- 检查（退出码都是 0）：`cargo xtask check`；`cargo check -p xtask --all-targets --target x86_64-unknown-linux-musl`；`tests/blender` 43 份合成测试在 5.2.6 和 5.3.1 上全过；`cargo xtask accept blender 5b`；隔离 DAZ 四次（现在装着的 0.5.0 DLL 加仓库里的脚本）：`accept daz 5a --repo-scripts`、`accept daz 5b --repo-scripts`（各有一次“没装脚本”的对照）、`daz-run transfer` 跑 `link_alone.dsa`（驱动挪了位置之后）。工具列表的黄金文件没变。版本检查那条测了旧、新、`0.1`、没有版本、`dev` 都拒绝，相同的接受。

原来的范围和验收（从规划挪来）：

- 删：没人启动的五个探测和检查脚本、测试辅助里没人用的函数、`daz-run --then`、合并前的在线文件名写法、`DBMCP_PRESENCE_LOG`、`send_to_daz(wait=True)`。四个旧变量名留着：`DAZ汉化` 和迁移实测（`accept install` 装旧版）还要用。
- 合并：互传和 AI 两半各写一份的小函数；测试工具里五份写 PNG 的代码；测试里第二份参数检查。
- `dbmcp_tools.dsa` 里对旧版互传脚本的逐项兼容（五处），换成一条“脚本和插件的版本要一样”。后果：脚本比插件新时 AI 的导出、载入也会拒绝，并提示关掉 DAZ 再运行一次安装程序；菜单和一键发送不受影响。
- 改对 74 个测试脚本开头写错的命令，和几处指向已不存在的文件的注释。
- `crates\daz-run`、`crates\zip` 各只有一个调用者，并进 `xtask`，`ci.yml` 第 104 行跟着去掉这两个包名（AZ）。
- 不做：把几十个测试脚本里相似的小函数合起来（要全部重跑实测才能证明没改坏）、删只作依据的旧探测脚本。

验收：对外行为不变（合成测试全过，工具列表的黄金文件不变）；版本检查那条测旧、新、没有版本和相同四种；隔离 DAZ 跑一次 AI 工具的导出和载入（用现在装着的 DLL 加仓库里的脚本，不装新 DLL）；列出删掉的行数。
