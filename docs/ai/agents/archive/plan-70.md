# 第 70 项：一个 DAZ 插件

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 70. 一个 DAZ 插件（原第 65 项的 DAZ 部分，2026-12-23 完成）

- 用户原话：“执行第 70 步，然后停止：一个 DAZ 插件：两个 DLL 合成 dsp_Ropeway.dll，脚本装到同一个文件夹”。开工前问的三条在下面的“已答复（2026-12-23，第 70 项）”。提交：`1969e91`（只挪文件）、`b5a105c`。
- 结果：
  - 插件：`daz\plugin` 编出 `dsp_Ropeway.dll`，一个监听、一份在场记录 `daz-<pid>.json`，两边的菜单动作和 mcp 的工具脚本都在里面。两边原来的插件删掉。动作类的名字和 GUID 不变，日志前缀是 `Ropeway: `。
  - 脚本：Ferry 的 DAZ 脚本在 `daz\scripts`，安装程序装到 `Scripts\Ropeway`；插件的菜单项、mcp 的 `export_to_blender`、`load_from_blender`、`send_to_blender` 和两个安装程序都改到新文件夹找。
  - 变量：`ROPEWAY_SCRIPTS`、`ROPEWAY_TOOL_SCRIPTS`；旧名照认，都设时用新的。
  - 菜单：`Connect > Ropeway` 下是 AI 脚本开关；`File > Send To` 不变。
  - 版本：服务器、两个扩展、两个安装程序、脚本和插件都是 0.5.0（mcp 原来是 0.2.0，Ferry 是 0.4.0），没有发布。
  - 两个安装程序：装的都是 `dsp_Ropeway.dll`；`plugins` 里还有旧 DLL 时拒绝装，`status`、`diagnose` 报出来；卸载时提醒这个 DLL 两样功能共用。
  - 开发工具：`cargo xtask build-daz-plugin` 在哪个文件夹里跑都一样，输出到根目录 `build\daz-plugin`；两边的 `build-release` 和实测都用它。旧的输出文件夹 `mcp\build\daz-plugin`、`bridge\build\daz-plugin` 没有删（不在仓库里）。
- 行为上的变化：
  - `ROPEWAY_LISTEN=0`（旧名 `DBMCP_LISTEN`）现在连传送的包也不收；以前只关 AI 调用。
  - 在场记录里 `import_package` 只在找得到 `Load from Blender.dsa` 时才有。
  - 去掉了 Ferry 的隐藏设置 `DazBlenderBridge/Link` 里的 `mailbox`：它只有脚本认，插件从来不认，改了它两头就对不上。
  - 用新的 `uninstall.cmd` 卸 Ferry 0.3、0.4：脚本会删，旧的插件 DLL 只报出名字，要用它自己那一版的卸载程序（到第 72 项的迁移为止）。
  - 装在旧文件夹 `Scripts\DazBlenderBridge` 的脚本，新插件和 mcp 的工具都不找。
- 和规划不同的一处：`part`（一个进程里的第二份在场记录）只从 C 库和 Qt 头文件里去掉了，信箱核心和 `spec\MAILBOX.md` 的 M6 还留着：Blender 里现在也是两个扩展各有一个监听（`blender-<pid>.json`、`blender-<pid>-packages.json`），第 71 项合成一个扩展后再去掉。
- 检查：
  - 根目录 `cargo xtask check --require-blender`，退出码 0（两边的 Rust 测试；Python 63 × 3 和 31 × 3 个）；Linux 目标（`x86_64-unknown-linux-musl`）上类型检查没有警告。
  - `cargo xtask build-daz-plugin` 退出码 0，没有编译警告；C++ 测试 `RopewayMailboxTest` 4 个、`DbmcpBusyTest` 8 个全过。
  - `dumpbin`：只导出原来的三个函数；738,304 字节，原来两个分开是 665,600 和 709,120 字节（真实环境里装着的旧版是 108,032 和 177,152 字节）。导入的模块没有超出原来两个之和。
  - 隔离 DAZ，退出码都是 0：mcp 的 `accept daz 2`（76 项）、`29d`（17 项）、`12`（33 项）；Ferry 的 `accept menu`（`menu_actions`，14 项）、`accept link --plugin`（`link_g9`，Blender 5.2 和 5.3）、`accept link --quick`（一键发送，Blender 5.2 和 5.3），另跑了一次 `quick_action.dsa`（四个菜单项都在 `File > Send To`，插件都找得到脚本）。
  - 只设旧变量名：临时改 `daz-run`，去掉 `ROPEWAY_*`，只给 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`（DAZ汉化 的 `Zh*` 实例就是这样设的），插件在临时信箱上监听，也收传送的包；再加 `DBMCP_LISTEN=0`，日志写 “not listening (DBMCP_LISTEN=0)”，不写在场记录。跑完改回，真实的默认信箱没有被建出来。
  - DAZ汉化 自己的检查没有跑：`tools\test_runtime.ps1` 用的是替身 `DAZStudio.exe`，不载入我们的 DLL，也不读我们的脚本，本项改了什么它都看不出来。它和我们真正连着的是上一条的四个变量。它的第 6 项（翻译我们的对话框）还没做。
- 启动时间和内存（隔离实例，各跑 5 次，第 1 次是冷启动，下面是后 4 次的中位数；两边都在监听）：

  | | 两个旧 DLL | `dsp_Ropeway.dll` |
  |---|---|---|
  | 日志第一行到 “DAZ Studio started” | 6.12 s（5.82–6.50） | 4.80 s（4.72–5.90） |
  | 其中 “Loading plugins...” 之前 | 4.36 s | 3.31 s |
  | 冷启动那一次 | 16.64 s | 4.55 s（文件已在缓存里，不能和左边比） |
  | 私有内存，空闲 12 秒后 | 1,245 MB（1,239–1,256） | 1,244 MB（1,234–1,263） |

  结论：内存没有差别，启动没有变慢。快了的 1.3 s 里约 1 s 在载入插件之前，那时我们的 DLL 还没有载入，是机器当时的快慢。载入插件到启动完成这一段，中位数从 1.82 s（1.75–1.93）到 1.56 s（1.40–1.64）；同一批里载入插件之前的那段也快了约四分之一，所以这 0.26 s 也不能说是合并省下的。“旧 DLL”用的是真实环境装着的那两个（第 69 项之前的版本），不是第 69 项编的那两个。
- 真实环境：照用户选的“临时换真实的 DLL”。备份后拿走 `29DED2AC`（Ferry）和 `CAE1FCAD`（mcp），放入 `dsp_Ropeway.dll`（`8D48DE5C`）；测完删掉它、放回那两个，哈希和整个 `plugins` 文件夹的清单都核对过，和之前相同。18:56 到 19:11，约 15 分钟，两次 UAC 都是用户点的。事后没有留下测试实例。

原来的范围和验收（从规划挪来）：

- 范围：
  - 两个 DLL 合成一个（`daz\plugin`）：一个信箱监听、两边的菜单动作、mcp 的工具脚本都在里面。
  - Ferry 的 DAZ 脚本挪进 `daz\scripts`，装到同一个文件夹。
  - 去掉两边互相避让的变量：信箱在第 69 项合成了一个，剩 `ROPEWAY_LISTEN` 和 `DBB_SCRIPTS`、`DBMCP_SCRIPTS`，照第 66 项的表换。
  - 两个插件现在各有一个监听，在同一个进程里写两份在场记录（`daz-<pid>.json`、`daz-<pid>-packages.json`）；合成一个监听后，去掉 `spec\MAILBOX.md` 里 M6 的 `part`。
- 验收：
  - 两边插件的 C++ 测试和 `dumpbin`；
  - 实测：mcp 第 2、12、29d 项，Ferry 的 `menu_actions`、`link_g9`、`quick_action`；
  - DAZ汉化 的检查照过；
  - 量一次合并前后 DAZ 的启动时间和内存，写进记录（原第 65 项要量的）。
- bridge 补：
  - mcp 找 `dbb_export.js` 的办法和插件找 `Load from Blender.dsa` 一样（内容目录，或 `DBB_SCRIPTS`）：脚本文件夹挪了或改名，mcp 的查找和安装程序一起改。
  - 过渡期：两个 DLL 注册同样的动作类会冲突，所以迁移先卸旧 DLL，卸的时候不能有 DAZ 在跑，隔离实例也算（12-16 一个隔离 DAZ 占着 DLL，卸载删不掉）。
  - `ferry-install diagnose` 认的日志行和 DLL 名跟着改（见第 66 项）。
  - Ferry 12-05 的长期许可只管复制 Ferry 自己新编的 DLL；合并后的 DLL 算不算，在本项或第 74 项问用户。
- 代价：
  - `menus.dsx` 里的菜单：动作名不改就不会丢。
  - 合成一个 DLL 之后，就不能再单独停用其中一边。
  - 智能应用控制拦未签名的 DLL：合成一个之后，它被拦，两样功能一起停（bridge 补）。

## 70. 一个 DAZ 插件（已完成，2026-12-23）

- `daz\plugin` 编出 `dsp_Ropeway.dll`，两边原来的两个 DLL 不再有；Ferry 的 DAZ 脚本在 `daz\scripts`，装到 `Scripts\Ropeway`；所有版本号是 0.5.0（没有发布）。原来的范围、用户的答复、检查和合并前后的启动时间、内存在 `history.md`。
