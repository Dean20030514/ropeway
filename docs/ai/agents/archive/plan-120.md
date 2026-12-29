# 第 120 项：删掉从 Ferry、DazBlenderMCP 换过来的代码（精3，换 DLL）（2026-12-29 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 提交 `fb54c7c`。守护测试 `no_old_variable_name_is_left`（`xtask/src/docs.rs`）先红（60 多处）后绿。
- 行为变化：`dbmcp.exe` 的登记现在算别的程序的（安装时整条替换，卸载时留下）。
- DAZ汉化 的五个启动脚本（`work\zh6\lang10.ps1`、`menus12.ps1`、`work\gp\prep.ps1`、`work\tp\prep.ps1`、`work\ss-test\run.ps1`）都改成设新变量名；后三个以前什么都没设，启动的 DAZ 会去听用户真实的信箱。
- 新 DLL 已编译，C++ 测试通过；在真的 DAZ 里加载、收发要等装进 `plugins` 才能测（隔离实例也从那里加载），和 `accept daz 104` 一起放在安装之后。

原来的范围和验收（从规划挪来）：

安装程序里找旧版、删旧版的部分，扩展里的旧扩展检查，五个旧变量名（`DBB_MAILBOX`、`DBB_SCRIPTS`、`DBMCP_MAILBOX`、`DBMCP_LISTEN`、`DBMCP_SCRIPTS`），以及它们的测试、验收和文档，约 950 行。

- 改掉 2026-12-23 “旧名字至少再认一个版本”的决定（用户 2026-12-29 选这一项时选项里写明了）：从来没有公开发布过，本机也没有旧版的痕迹。
- **先改** `DAZ汉化` 的两个测试脚本（`work\zh6\lang10.ps1`、`menus12.ps1`）和它的 `live-testing.md`：它们只设旧变量名，不先改的话，启动的 DAZ 会去听用户真实的信箱。
- 场景和扩展里存着的旧属性名（`dbb_*`）不动，那是用户文件里的数据。
- 加一个小测试：旧变量名再出现在代码里就变红。防的是真出过的事：审查列的清单漏了一个变量和约 20 处。

验收：`cargo xtask check` 退出码 0；`accept install --only fresh` 通过；两个仓库和它们的 `work\` 脚本里搜不到旧变量名（历史文档除外）；新 DLL 在隔离的 DAZ 里能加载、能收发。
