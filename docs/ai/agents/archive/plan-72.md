# 第 72 项：一个安装程序和发布包

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 72. 一个安装程序和发布包（原第 58 项，2026-12-23 完成）

- 用户原话：“执行第 72 步，然后停止：一个安装程序和发布包（开工时先问包的形态）”。问的三件事见“已答复（2026-12-23，第 72 项）”。提交：`f41ba4e`（只挪文件）和它后面的一个。
- 结果：
  - `crates\installer`（包 `dazblender-installer`）是唯一的安装程序，编进 `ropeway.exe`。`ropeway.exe` 就是原来的 `dbmcp.exe`（crate `mcp\rust`，包名 `ropeway`），`ferry-install.exe` 和五个 `.cmd` 删掉。装在 `%USERPROFILE%\.ropeway\server`，记录是 `%USERPROFILE%\.ropeway\install.json`。
  - 命令 `install`、`uninstall`、`status`（`diagnose` 是它的别名），五部分 `server`、`clients`、`scripts`、`plugin`、`blender`，`--skip` 跳过；跳过 `server` 就也不登记客户端。没检测到 AI 客户端时只装服务器，不算错。
  - 双击：没有参数、控制台里只有自己（`GetConsoleProcessList`）、标准输入输出都是控制台时出菜单，做完（成功或失败）等回车。别的情况没有参数就是用法错误，退出码 2。在 zip 里直接双击时资源管理器只解压 exe 一个文件：它说先解压整个 zip，什么都不改。
  - `status` 一次查两边原来各查的那些：服务器、每个客户端的登记、每个 Blender 里的扩展、DAZ 脚本和插件、DAZ 日志、智能应用控制、代码完整性日志、在监听的程序和版本、旧版剩下的东西、旧的环境变量名；每个 ✗ 下面写修法。
  - 迁移：认出 Ferry（`%LOCALAPPDATA%\Ferry`）和 DazBlenderMCP（`%USERPROFILE%\.dazblendermcp`）的旧插件、旧扩展、旧脚本、登记、记录和信箱，装之前列出来。脚本按记录里的 SHA-256 比对，改过的留着并写明；旧扩展启用着时先读它的偏好，再卸，再写进 `ropeway`；登记里用户加的环境变量和参数带过去；旧文件夹最后删，还有一部分没换掉或有旧程序在监听就留着、说原因。
  - 发布包：`cargo xtask build-release` 只有一个，在哪个文件夹里跑都一样，输出到根目录 `release\`；两份 crate 表合成根目录的 `THIRD-PARTY-NOTICES.md`；包里的安装说明是新写的 `docs\安装.md`，两边原来的“安装与使用”只留用法。
  - 实测：`cargo xtask accept install` 取代 mcp 的 `accept install 6` 和 Ferry 的 `accept release`，多了三种迁移和真的双击。
- 和规划不同的地方：四个命令变成三个（用户定的）；安装程序的 crate 在 `crates\installer`，不是规划写的 `installer\`（第 66 项的目录写的是全部 Rust 代码在 `crates\`）。
- 调研（开工前）：
  - 智能应用控制拦从网上下载的 `.bat`、`.cmd`：<https://support.microsoft.com/en-us/topic/smart-app-control-has-blocked-an-app-with-a-dangerous-file-extension-60343058-66f2-4548-b978-e484e13abe89>。
    没签名、带“来自网络”标记的 exe 由 SmartScreen 弹“仍要运行”：<https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation>、<https://textslashplain.com/2016/04/04/downloads-and-the-mark-of-the-web/>。所以 `.cmd` 不比 exe 好过，多一个 `.cmd` 没有好处。
  - 双击的判断：<https://devblogs.microsoft.com/oldnewthing/20160125-00/?p=92922>。本机实测（Windows Terminal 当默认终端也一样）：从资源管理器启动时控制台里只有它自己。
  - 没核实：下载的 `.cmd` 实际弹哪一个窗口。
- 检查（都在最后一次改代码之后跑的，退出码都是 0，除了写明的）：
  - 根目录 `cargo xtask check --require-blender`：Rust 940 个；Python 61 × 3 和 31 × 3 个（有一个在 Blender 的 Python 3.13 里跳过，原来就是）。之后只改了安装程序的一处测试（下面 Linux 那条），`cargo test -p dazblender-installer` 重跑 79 个全过。`cargo tree -p ropeway` 里没有 PyO3。
  - `cargo xtask build-daz-plugin`（插件只改了一句提示里的安装程序名字），`cargo xtask build-release`（Blender 5.3.1 重编扩展 zip，审核通过，`Ropeway-0.5.0.zip` 3,196,780 字节）。
  - `cargo xtask accept install --no-daz`：五段 122 项全过，记录 `bridge\work\install-runs\20261223-222601.json`。
    - `fresh`：拒绝的几种情形（没解压、客户端配置坏了、少给测试路径、Blender 开着）；装进空的家目录，六处客户端登记，真的 `claude mcp list` 连得上；每处登记的 `blender` 命令连到 5.2 和 5.3；装好的扩展导入 Genesis 9，和仓库里的结果一样；编译模块坏了 `status` 说得出，重装修好；卸载后什么都不剩。
    - `ferry`、`mcp`、`both`：先用 Ferry 0.4.0 和 mcp `cd7af55` 自己的安装程序装进临时环境，`status` 报出旧版，再装 Ropeway：偏好在真的 Blender 5.2、5.3 里搬了过来，用户加的参数和环境变量还在，改过的脚本留着，旧程序还在监听时先不删、说出是哪个，结束后再运行一次就删；最后没有旧文件（装之前先核对“找旧文件”的检查确实找得到它们）。
    - `window`：从资源管理器真的双击：开自己的窗口、出菜单、答错再问、在解压不全的文件夹里说明原因并等回车。
    - 真实环境（登记、Blender 配置、`plugins`、脚本、程序文件夹）前后一致。
  - `both` 第一次有 2 项没过，都是实测脚本自己的错：假装的“旧程序在监听”记录只写了一次，过 20 秒就算结束；要改的脚本名字写错（0.4.0 里没有 `dbb_util.js`）。改好后重跑全过。
  - Linux：`x86_64-unknown-linux-musl` 的类型检查通过；把编好的测试程序放进 WSL（Ubuntu 24.04）跑，安装程序 77 个里 1 个没过：测试用 `set_readonly(false)` 时在 Linux 上把“占着的文件”放开了，Windows 上没有影响。改了测试，再跑 77 个全过；`crates\` 的信箱、sha256、zip、win 也全过。旧安装程序的同一个测试也是这样写的。
  - `ci.yml` 第 103 行改完后的命令在本机跑过。CI 本身还没有跑过（没有推送）。
  - 没有跑：DAZ 那一段（装好的脚本和登记在 DAZ 里能不能用），见“已答复（2026-12-23，第 72 项）”，并进第 74 项。没有在开着智能应用控制的电脑上试过。
- 真实环境：没有动。

原来的范围和验收（从规划挪来）：

- 范围：
  - `dbmcp.exe install` 和 `ferry-install.exe` 合成一个 exe（`installer\`）：install、uninstall、status、diagnose，各部分都可以跳过。
  - 五个 `.cmd` 换掉（原第 44 项；双击 exe 的做法照第 58 项的调研）。
  - 一个发布包。
  - 迁移：认出 Ferry 0.4.0（`install.json`）和 mcp 的安装记录，卸掉旧 DLL、旧扩展、旧脚本，把 AI 客户端的登记改指到新 exe。
- 不是发布：只改安装程序和发布包的构建。
- bridge 补（迁移和清单）：
  - 脚本在用户的内容库里（`My Library\Scripts\DazBlenderBridge`），删或写都算写内容库，每次都问。先按 `install.json` 里的 SHA-256 比对：0.4.0 的安装程序覆盖时不查用户改过没有。
  - 扩展：记录里没有配置路径，经记下的每个 `blender.exe` 去卸；要留偏好就先复制出来。第 71 项量到的：
    - 旧扩展的偏好（Ferry 的 `content_dir`、`listen_for_daz`，mcp 的监听开关）只有在旧扩展启用着、它的偏好类还注册着的时候读得到：先读，再卸，再写进 `ropeway` 的偏好。`extension_path_user` 的数据也跟着扩展 id 走。
    - 不能在 `ropeway` 自己的 `register()` 里卸旧扩展；由安装程序在另起的 Blender 里做，做完那个 Blender 就退出。
    - 现在两个安装程序装的是同一个 `ropeway-<版本>.zip`，碰到启用着的旧扩展只在结果里写明要用户自己卸；`status`、`diagnose` 也报。合成一个安装程序时换成直接迁移。
  - 旧 DLL：删要用户每次同意（长期许可只管把新编的 DLL 复制进去）；也告诉 DAZ汉化，它的 `Zh*` 实例载入这些 DLL。
  - 记录：新记录写好、迁移成功后才删 `%LOCALAPPDATA%\Ferry\install.json`；在那之前 `status`、`diagnose` 要报出旧的那份。
  - 旧信箱文件夹有两个：`<GetTempPath>\DazBlenderBridge\mailbox` 和 `%USERPROFILE%\.dazblendermcp\mailbox`（第 69 项）。
    - 新版不读它们。里面只有临时的请求、回复、结果图和在场记录，不搬。
    - 装好新版后，没有旧程序在监听（在场记录都超过 20 秒没更新）才删；还有就说出是哪个程序、进程号多少，请用户关掉它再运行一次。
    - `status`、`diagnose` 看到旧文件夹里还有新鲜的在场记录，就报“这一头还是旧版，两边互相看不见”。只更新了一头时，用户看到的只是“对方没在接收”，这条是唯一的线索。
    - 环境变量 `DBB_MAILBOX`、`DBMCP_MAILBOX` 设着的话提醒改名：新版照认。
  - 卸载时，新信箱 `%USERPROFILE%\.ropeway\mailbox` 没有程序监听才删。现在两个卸载程序都留着它，因为另一样可能还在用。
  - 第三方声明：Ferry 的发布审核检查它的 crate 表等于编进 `ferry-install.exe` 的 crate，一个安装程序就只有一张表；只作参考的说明（DazToBlender、Diffeomorphic、ARKit 的名字）留着。第 69 项起两边的表也核对编进插件的 crate；第 71 项起也核对编进扩展的 `dbb_format` 的 crate（带 PyO3）。
- 验收：
  - mcp 的 `accept install 6`；
  - Ferry 的 `cargo test -p ferry-install`（含 `--ignored`），以及 `cargo xtask accept release`（在 `bridge\` 里）合并后的等价验收；
  - 在测试环境里，从 Ferry 0.4.0 和 mcp 开发版各迁移一次，迁移后不留旧文件。
- 代价：重任务；验收要先在测试环境里装好旧版。

并进来的旧项的原文（从规划挪来）：

### 58. 安装程序和发布包

- 2026-12-18 起（AQ）：并进第 72 项。下面问产品形态和名字的两条移到第 66 项：形态定为一个包、一个安装程序，名字在第 66 项定。

- 开工时先问用户产品形态：两个发布包，各自的安装程序共用代码；还是一个包、一个安装程序、两样可选。现在是 Ferry 的 `ferry-install.exe` 和本项目的 `dbmcp.exe install` 两套，加上本项目的三个 `.cmd`（原第 44 项）。
- 公开名字 “Ferry”（Ferry 2026-12-07 的裁决）留不留，同时问：用户 2026-12-18 在 mcp 的会话里问合成一个仓库后是不是就不用叫 Ferry 了，听了现状（仓库里 557 个文件有 428 个带这个名字，多是版权行；还有 `ferry-install.exe`、发布包名、定下的 GitHub 仓库名 `ferry-3d`、真实环境装着的 0.4.0）后答“第 58 项时一起定”。在那之前产品名、代码和文件照旧；会话对用户说话时把这一边叫“bridge 那边”。
- 不是发布：只改安装程序和包的构建，发布照旧等用户要求。
- 验收：本项目 `cargo xtask accept install 6`；Ferry 补：`cargo test -p ferry-install`（含 `--ignored` 的真实 Blender 测试）和它第 22 项的发布验收 `cargo xtask accept release`（重任务；要编好的 DLL 和 `cargo xtask build-release` 的发布包）。真实环境装不装另问（第 53 项）。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 要换掉的 `.cmd` 是五个：本项目的三个，加 Ferry 的 `install.cmd`、`uninstall.cmd`。
  - 双击 exe：别的 Rust、Go 工具多用 `GetConsoleProcessList == 1` 判断；从浏览器的下载列表或 SmartScreen 启动时父进程不是资源管理器，所以只看进程数；rustup-init 不判断，一律等回车。Windows Terminal 当默认终端时这个值是多少没找到第一手证据，开工时在本机实测。成功和失败都等回车。
  - 产品形态开工时照旧先问。调研的建议：一个包、一个安装程序、两部分可选（Ferry 是基础，MCP 默认装），DLL 名、扩展 id、信箱文件夹都不改。参照：mcp-for-blender 一个命令行做全部（登记客户端、装并启用插件、`update` 换旧配置并留 `.bak`）；DAZ 官方的桥每个目标软件一个产品，共用代码静态链接（`DazBridgeUtils`）；DAZ 论坛的抱怨是插件不出现、装到哪个 Blender 不清楚、卸载不干净，不是一个包还是两个。
  - Ferry 补（12-18）：换掉 Ferry 的 `install.cmd`、`uninstall.cmd`、只发一个包，改的是 Ferry 2026-12-07 的裁决（发布包带 `install.cmd`/`uninstall.cmd`），要用户按 Ferry 的裁决另行同意；Ferry 那边的验收是它第 22 项的 `tests/accept_release.py`，要先卸掉真实环境里的 0.4.0，每次都问。

### 65. 一个 DAZ 插件、一个 Blender 扩展（并进第 70–72 项）

- 2026-12-18 起（AQ）：并进第 70、71 项；AN 定的“先量两个 DLL 的代价”改成在第 70 项的验收里量一次。下面的 Ferry 补照旧有效，第 70–72 项开工时照它做。

- 来由：用户 12-18 在 mcp 的会话里选了候选 p（mcp 规划的“已答复（2026-12-18，本轮选题）”）。改的是两个产品的标识，所以写在根目录。12-17 晚列候选时的建议是第 57、58 项做完、量过再定。
- 现状：每个 DAZ 实例都加载两个插件（`dsp_DazBlenderMCP.dll`、`dsp_DazBlenderBridge.dll`），所以要 `DBMCP_LISTEN`、`DBB_MAILBOX` 这些互相避让的变量；Blender 两个扩展（`dazblender_mcp`、`dbb_bridge`）；信箱规格各自一份（2026-12-05 的裁决“各自一份”，同日再确认）。
- 调研（mcp 的调研第二十七节）：Blender 扩展换 id 等于装一个新扩展，旧的留着、偏好不带过去，没有改名迁移的机制，同名的类会冲突；DAZ 里可以单独停用某个第三方插件（Help > About Installed Plugins），合成一个 DLL 就不能单独停用；没找到加载两个 DLL 的实测代价；Diffeomorphic 4.3.0 把互相依赖的两个插件并回了主插件，理由是插件间依赖太麻烦。
- 好处：少加载一个 DLL 和一个扩展，避让变量可以去掉，用户少装一样。坏处：真实环境要重装，旧的 DLL、扩展和 `menus.dsx` 里的菜单要清，偏好丢失；DAZ 和 Blender 两边版本不同的过渡期；不能单独停用；要改 2026-12-05 “各自一份”的裁决。
- Ferry 补（12-18，它也建议先不做）：
  - 真实环境：装着 Ferry 0.4.0（脚本在第一个内容目录，`dsp_DazBlenderBridge.dll` `29DED2AC` 在 Program Files，扩展 `dbb_bridge` 0.4.0 在真实的 Blender 5.2、5.3 配置里启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）。换标识就要全部卸掉重装，每一步在对话里问；`install.json` 和 `ferry-install status/diagnose` 按旧名字找，要有迁移的办法。
  - 公共接口（`bridge\AGENTS.md` 的 “Sibling repositories”）：扩展 id `dbb_bridge`（模块路径 `bl_ext.user_default.dbb_bridge.*`，`cargo xtask build-blender-ext --out` 写 `<folder>/dbb_bridge`）、`DBB_MAILBOX`/`DBB_SCRIPTS`、DAZ 脚本名 `dbb_export.js`/`dbb_import.js` 都在里面；本项目是主要使用者，合成一个扩展也要改本项目的导入和探测。
  - DAZ汉化（12-18 bridge 更正：它的扫描器读 DAZ 自己的资源，Ferry 的字符串靠运行时检查发现，不读这个文件夹；它和两边真正连着的地方见第 66–74 项“各项共同的做法”）：它的字符串检查读 `daz/Scripts/DazBlenderBridge/`，译文按 Ferry 的英文界面文字对应；Ferry 的菜单标题和动作名存在用户的 `menus.dsx` 里（动作类改名会丢掉用户的菜单位置和快捷键，菜单路径改了或译了会让 DAZ 加出重复的菜单）。改脚本文件夹或动作名要发消息给 DAZ汉化 的会话，并重跑它的检查。
  - 裁决：Ferry 2026-12-07（公开名 Ferry；扩展 id、DLL 名、`DBB_*` 和公共接口不改名；发布包带 `install.cmd`/`uninstall.cmd`；只在 GitHub Releases 发布）和 2026-12-05（信箱规格在 Ferry 的 `format/SPEC.md`，格式共用；Ferry 第 32 项会改）。许可证相容（都是 GPL-3.0-or-later 加给 DAZ 的第 7 条例外），不是障碍。
  - 智能应用控制：Ferry 第 29 项之后两个产品的 Blender 端都带编译的模块（Ferry 的 `dbb_format.pyd`、本项目的 `mailbox.pyd`），合成一个扩展不会减少它能拦的东西，只减少 DAZ 端的 DLL 数。
  - 换标识最便宜的时候是 Ferry 第一次公开发布之前（0.3.0、0.4.0 编好了没发，装过的只有用户的真实环境）：除了第 57、58 项之后，第一次公开发布前（Ferry 第 16 项、本项目第 16 项）也要再看一次。
- 用户裁决（2026-12-18，AN）：“排在第 58 项之后做”，没选推荐的“现在不做，之后再看”。第 58 项之后开工：先实测加载两个 DLL 的代价（DAZ 启动时间、内存），再起草做法和验收（含上面 Ferry 补的迁移、公共接口、DAZ汉化 几条），经用户确认后才做；要改的 2026-12-05 和 Ferry 2026-12-07 的裁决，那时一并问。
- 验收：开工前起草。

### mcp 44. 安装、自检、卸载的双击入口改由 exe 处理

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

## 72. 一个安装程序和发布包（已完成，2026-12-23）

- 一个发布包 `Ropeway-<版本>.zip`，一个安装程序 `ropeway.exe`（也是 MCP 服务器）：双击出菜单（安装、只装互传、检查、卸载），命令行 `ropeway install|uninstall|status`，五部分 `server`、`clients`、`scripts`、`plugin`、`blender` 都可以跳过。没有 `.cmd`。安装说明在 `docs\安装与使用.md` 第 1 章。原来的范围、检查和实测在 `history.md`。
- 2026-12-23 用户定的三处，改了草稿：
  - 包的形态：“zip，双击 ropeway.exe”，不带 `.cmd`（改掉两边 2026-12-07 的“发布包带 `install.cmd`/`uninstall.cmd`”）。
  - 默认全装，菜单第二项只装互传。
  - `diagnose` 并进 `status`，四个命令变成三个：两边原来各查一部分，合起来是同一件事；打 `diagnose` 照样认。
- 安装实测里 DAZ 那一段随第 74 项跑过了（2026-12-24）。
