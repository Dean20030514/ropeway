# Ferry 第 22 项：安装器改用 Rust

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-16，00696ae；验收 3 和两处修正 dd04458、a7e4726）：`ferry-install.exe` 替换 `install.py`，验收 1–3 通过（候选第 14 条并入）。遗留：DAZ 在 UAC 提示期间启动时把插件一步留到以后的修复，只在测试里验证过。范围、做法、验收和完成记录在 `history.md`。

## 22. 安装器改用 Rust

- 2026-12-10 加入（“已答复”第 28 条：用户选“排进规划”；全局约定“能用 Rust 就用 Rust”）。2026-12-16 用户在对话里确认草稿（含下面两条补充）和顺序，exe 叫 `ferry-install.exe`（“已答复”第 37 条）。
- 现状：`packaging/install.py`（519 行，只用标准库）由 `install.cmd` 找 Python 3.13 以上运行（`py`、`python`，再找 Blender 自带的）；装 DAZ 脚本、插件 DLL（UAC 提权复制）、每个 Blender 5.2+ 的扩展（调 Blender 命令行），记录在 `%LOCALAPPDATA%\Ferry\install.json`。
- 做法：新建 `packaging/installer/`（一个 Rust crate），编出单个 `ferry-install.exe`，行为与 `install.py` 一一对应：`install`、`uninstall`、`status`，`--package`、`--skip`，测试用的重定向（`--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`），没重定向的步骤照旧拒绝，DAZ 或 Blender 开着时拒绝，提示中文；记录文件格式不变（0.3.0 用 `install.py` 装的能用 exe 卸载）。
  `install.cmd`、`uninstall.cmd` 改成直接调 exe，不再找 Python。`cargo xtask build-release`（25.1 起替代 `tools/build_release.py`）编 exe（`cargo build --release -j 4`）、放进发布包并核对版本。依赖开工时查最新稳定版。
- 收益：用户不用有 Python（现在没有 Python 也没有 Blender 时装不了）；不再依赖 `chcp` 和 Python 的控制台编码。代价：多一套 Rust 构建（本机有 cargo 1.100.1；CI 要在 Windows runner 上编或交叉编译，耗额度）；exe 和 DLL 一样没有代码签名，SmartScreen 和 Smart App Control 可能拦（文档写明）；约 700–900 行 Rust 替换 519 行 Python。
- 2026-12-16 按全局约定补进草稿（2026-12-11 收紧：重构改完只剩 Rust，不留备用实现）：exe 通过下面验收 1、2 之后，同一次改动里删掉 `install.py`、只测它的 Python 测试、`install.cmd` 里找 Python 的部分，以及 AGENTS.md、`docs/` 里的 Python 用法；候选第 14 条（升级时清掉旧版独有的脚本）一起做。
- 2026-12-16 用户的答复写进草稿（“已答复”第 36 条）：exe 在本机编，CI 只在 ubuntu 上对 Windows 目标跑 `cargo check`、并跑与平台无关的单元测试，不用 Windows runner；`tests/test_installer.py` 先用来证明 exe 与 `install.py` 行为相同，再改写成 Rust 的等价测试（`cargo test`，临时目录重定向），和 `install.py` 一起删掉。
  另按调研（`docs/调研-2026-12.md` 第 16 节）：crate 放进第 25 项的 Cargo 工作区，`cargo xtask build-release` 编 exe；能复用 DazBlenderMCP 的 Rust 安装器（`rust/src/installer.rs`，同为 GPL-3.0-or-later，同一作者）里提权、找进程、控制台输出的写法，照搬的函数在文件头写明来源；exe 清单用 asInvoker，只为复制 DLL 那一步以参数重启自己并提权（整个以管理员运行时，用别的管理员账号点 UAC 会把 Blender 扩展和记录装进那个账号）；
  中文经 `WriteConsoleW` 输出，不再要 `chcp`。排在第 25.1 项之后（`build-release` 先是 Rust）。
- 不做：图形界面、自动更新、DIM 包。
- 验收：
  1. `tests/test_installer.py` 的全部场景对 exe 也跑一遍（临时目录重定向），装上的文件、记录文件和退出码与 `install.py` 相同；负向对照：没重定向的步骤、DAZ 开着时都被拒。
  2. 用 `install.py` 装的 0.3.0 记录，exe 能读出并卸载干净。
  3. `tests/accept_release.py` 用新发布包通过（Blender 5.2、5.3，独立 DAZ 实例）。DAZ 部分要真实环境里没有 Ferry 的脚本：先经同意卸掉真实环境的 0.4.0，验收后再装，每步另问（同第 24 项）。
- 验收 1、2 已完成（2026-12-16）：`packaging/installer`（`ferry-install` crate，约 1490 行，测试 680 行）和共用的 `crates/sha256`；`install.py`、`tests/test_installer.py`（16 个测试）已删，改成 25 个单元测试加 4 个经 `install.cmd` 的测试（`cargo test`）；`install.cmd`、`uninstall.cmd` 只调 exe。
  依赖 serde_json 1.0.157（`preserve_order`，记录的键序不变）、windows-sys 0.101.0。`cargo xtask build-release` 编 exe（`--target x86_64-pc-windows-msvc`）、按 `cargo metadata` 核对 `THIRD-PARTY-NOTICES.md` 的 crate 表、生成 `THIRD-PARTY-LICENSES.txt`，审计要求两者都在，版本核对加上 crate 的版本；CI 加 Windows 目标的 `cargo check`。候选第 14 条一起做：升级时删掉旧记录独有且没改过的脚本（名字不分大小写），改过的留着。验收结果：
  1. 比对脚本把 `test_installer.py` 的 15 个场景和下面两个 0.3.0 场景对 `install.py` 和 release 版 exe 各跑一遍，各在自己的临时目录（`--data`、`--content-dir`、`--daz-plugins`、`--program-files`、`BLENDER_USER_RESOURCES`、`TEMP` 都重定向，真实的 Blender 5.2.6、5.3.1 加一个假的 4.5）：17 个场景的退出码、输出（换行符统一后）、装上的文件和哈希、记录全同；
     没重定向的三步各被拒、DAZ 或 Blender 开着（用改名的 `PING.EXE` 当替身）时对应的步骤跳过，两边一样；跑前跑后真实环境的记录、脚本、插件和两个 Blender 配置未变。负向对照：把五条守护、升级清理、名字比较、`inside` 判断、提权子命令的文件名检查、记录外目录的拒绝、记录缩进各改坏一处，对应测试都变红（11 处）；`build-release` 的 crate 表核对、依赖种类和工作区成员的筛选、审计要求、版本核对改坏后也都变红（6 处）。
  2. 0.3.0 发布包自带的 `install.py`（与删掉前的相同）装进临时目录后，exe 的 `status` 读出 0.3.0 的记录，`uninstall` 删掉脚本、插件、两个 Blender 的扩展和记录，只剩 Blender 自己的缓存文件（`install.py` 卸载后也一样）；先装 0.3.0 再用 exe 装 0.4.0 再卸载同样干净。
  - 试打发布包（原 0.4.0 包先挪开，打完删掉、放回，哈希核对未变）：审计通过，比原包多 `ferry-install.exe`、`THIRD-PARTY-LICENSES.txt`，少 `install.py`；DLL、脚本、扩展包等 11 个文件与原包相同。打包时发现 `build-release` 按 DLL 的修改时间判断它是否比 `daz/plugin` 新，25.1 只改了两行注释，MSBuild 不重新链接，`build-daz-plugin` 也消不掉这个拦截；改为 `build-daz-plugin` 带 SDK 编完并通过测试后在构建目录写 `built-from-sources.txt`（DLL 的 SHA-256），`build-release` 在它对得上当前 DLL 时用它的时间（去掉哈希核对后测试变红）。
  - 与 `install.py` 的差别：提权时以参数重启 exe 自己（UAC 里显示的是没有签名的 `ferry-install.exe`，不再是 `cmd.exe`）；`inside` 按路径分段比较（`install.py` 比字符串开头，`Scripts2` 会被当成 `Scripts` 里面）；记录里含 `/`、`\`、`:` 或 `..` 的名字跳过不删；命令行不认 argparse 的选项缩写；系统错误的说明文字是 Rust 的；安装中途按 Ctrl+C 不写记录。
  3. 2026-12-16 经用户在对话里同意（“同意，开始验收 3”：用新 exe 卸掉再装回真实的 DAZ 脚本和插件，Blender 不动，UAC 由用户点）：新包照上面的办法试打（原包挪开、打完放回，哈希未变），安装程序都从桌面应用外启动（`Win32_Process.Create`）。
     - 新包的 `uninstall.cmd --skip blender`：真实脚本删掉、记录随之更新；插件一步报“没有删掉”：UAC 点了“是”，提权进程跑完了，DLL 还在，当时 exe 没有带回提权进程的退出码。系统日志（CodeIntegrity、AppLocker、Defender）没有拦截记录，没有进程加载着这个 DLL，Administrators 对它有完全控制权限，也没有 VirtualStore 副本。同一个 exe 的同一条隐藏删除命令从管理员 PowerShell 启动时删掉了它（退出码 0，多弹了一次 UAC）。exe 改为让隐藏命令以系统错误码退出、提示里写出提权进程报告了什么（负向对照：改回只返回 1 时测试变红）。
     - 根因（同日查清）：DazBlenderMCP 的隔离 Daz（`work\daz-runs\20261216-223037-Item34`，22:30:37–22:31:26）正好在这一步（22:30:24–22:31:19）中间启动，加载了 `plugins` 里的这个 DLL。exe 看 Daz 有没有开着是在弹 UAC 之前，Daz 是 UAC 提示弹着时才起来的；被加载的文件谁都删不掉，管理员也一样，Windows 报的是“拒绝访问”，和权限不够时一样（本机实测：正在运行的程序文件删除时报 0x80070005；被加载的文件写入时报“正在使用”）。
       事后排查时那个 Daz 已经退出，所以什么也没查到。修复：插件一步复制或删除失败、文件还是原样时，再看一次 Daz：开着就把这一步留到以后（“DAZ Studio 正开着：关掉所有 DAZ Studio 后再运行一次”，退出码 0），不再报一个说不出原因的失败。测试 `daz_started_during_the_plugin_step_skips_it` 在 Windows 上让 DLL 变成一个正在运行的程序（PING.EXE 的副本），在 Linux 上用只读文件夹，再模拟 Daz 在 UAC 提示期间启动；整个去掉复查、或三处调用各去掉一处时测试都变红，Daz 没开着时照旧报失败。
     - `install.cmd --skip scripts,blender` 装回插件：提权复制成功，哈希与原来相同。
     - `tests/accept_release.py --zip <新包> --upgrade-from release/Ferry-0.3.0.zip`（run 20261216-223747；第一次启动时有一个别人的 Blender 开着，退出码 2，它退出后重跑）：31 项全过。0.3.0 的 `install.py` 先装，新 exe 原地升级，两个 Blender 的扩展偏好保留，菜单检查和 G9 来回通过，卸载干净，真实环境不变；`BxMenuActions`、`BxLinkG9` 已删，没有新增项。
     - `install.cmd --skip plugin,blender` 装回脚本。前后对比：真实脚本、`plugins` 里 58 个 DLL、两个 Blender 配置都相同；记录内容相同，`scripts` 挪到最后，安装时间变成 2026-12-16 22:40:37。
     - 遗留：修复只在测试里验证过，没有在真实的 `plugins` 文件夹里再跑一次（要再卸装一次真实插件，还要碰巧有 Daz 在 UAC 提示期间启动）。
