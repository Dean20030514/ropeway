# mcp 第 26 项：安装自检和排错

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：安装自检：`status.cmd` 逐项 ✓/✗/!/–，✗ 附修法，有问题时退出码 1；服务器找不到程序时提示运行它；12-09 在真实环境只读跑过一次。
- 验收记录：`install-runs/item6-20261208-232011.json`

## 26. 安装自检和排错

- 现状：`install.cmd status`（`installer.status`）只列各项装了没有，不查对不对，退出码总是 0；发布包没有单独的自检入口；服务器找不到 DAZ 或 Blender 时只说“请打开，并确认插件已启用”。同类项目的安装和连接失败是最常见的问题（调研第二十一节）。
- 做法：`status` 改成自检，只读不修（修就重跑 `install.cmd`）。逐项 ✓ 或 ✗，✗ 后面一句修法；有 ✗ 时退出码 1，末尾报“N 个问题”：
  - 服务器：装着的文件和发布包相同；登记用的 Python 还在、版本够。
  - 四个客户端：没登记、登记的 Python 或服务器路径不存在、参数不对、同名登记是别的程序（照 unity-mcp 那样分状态）。
  - Blender 每个装了的版本：扩展装了、启用了、版本和服务器相同（升级 Blender 后扩展留在旧版本配置里的情况）；Ferry 的 `dbb_bridge` 版本（联动工具要 0.2.0 起，`update` 要 0.3.0 起）。
  - DAZ：插件在、和发布包相同；Ferry 的 DAZ 脚本在内容目录里、版本。
  - 正在运行：信箱里 DAZ、Blender 有没有新鲜的 presence。
  - 智能应用控制开着时提醒（先核实注册表位置，核实不了就不做这一条）。
  - 发布包加 `status.cmd`（双击运行，结束时暂停）；服务器“没有找到正在监听的 DAZ/Blender”的报错加一句运行自检的命令。
- 验收：
  - 测试在临时 home 里逐个造出每种问题，`status` 报出对应的 ✗ 和修法、退出码 1；全部正常时只有 ✓、退出码 0；负向对照（去掉某项检查，造出的问题就漏报，测试变红）。
  - `accept_item6.py` 加 `status.cmd`；在用户真实环境只读跑一次 `status`，结果给用户看（跑之前在对话里问：它读真实的客户端配置和 Blender 配置）。
- 进展（2026-12-08，代码和本地测试完成）：
  - `installer.status` 改成自检，只读。每项一行：✓ 正常，✗ 有问题（下一行“修法：……”），! 值得知道但不算问题，– 没有或不需要；有 ✗ 时退出码 1，末行“发现 N 个问题”，没有时“没有发现问题。”。查：服务器文件和发布包逐个比对、安装用的 Python；四个客户端每个配置文件里 `daz`、`blender` 分五种状态（没登记、别的程序、Python 不存在、服务器文件不存在或是另一份、参数不对）和 Python 版本；每个 Blender（Program Files 里找到的加上装过的）的扩展装没装、启没启用、版本是否等于服务器；
    DAZ 插件在不在、是否和发布包相同；Ferry 在 DAZ 内容目录（照 Ferry 安装器读 `HKCU\Software\DAZ\Studio6` 的 `ContentDir0…`，没有时用两个默认库）和各 Blender 里的版本（没装 –，早于 0.2.0 ✗，0.2.x !）；信箱里在监听的 DAZ、Blender 和它们的插件版本（和服务器不同时 !，提示重开）；智能应用控制开着时 !。Claude Code 项目里的同名本地登记从 ✗ 改成 ! 提醒（只影响那个项目）。
  - 智能应用控制的注册表位置已核实：微软《Test your app with Smart App Control》用 `...\Control\CI\Policy` 的 `VerifiedAndReputablePolicyState`（0 关、1 开、2 评估，评估不拦），本机读到 0（没开）。
  - 发布包加 `status.cmd`；服务器“没有找到正在监听的 DAZ Studio/Blender”的报错加一句：运行发布包里的 `status.cmd`，或给出用当前 Python 运行装着的 `dbmcp_install.py status` 的完整命令。
  - 测试 `test_installer.py` 的 `TestStatus`：在临时 home 里装好一整套（四个客户端、Blender 5.3 加 Ferry 0.3.0、DAZ 插件、Ferry 的 DAZ 脚本），全部正常时只有 ✓/–、退出码 0、配置文件不变；逐个造出 17 种问题，各报出对应的 ✗ 和修法、退出码 1；6 种只该提醒的情况报 !、退出码 0；测试里不读真实注册表。负向对照 21 项（去掉任一项检查、退出码恒为 0、去掉服务器报错里的提示），测试都变红。读扩展状态的 Blender 脚本在 5.2.5、5.3.1 的临时配置里试过：空配置、装了本项目扩展和 Ferry 0.3.0 两种情况都读对。
  - 《安装与使用》的“查看状态”改成“自检和排错”，README 加一句，更新日志记上。
  - 实测：`accept_item6.py --no-daz` 用新构建的发布包跑过，42 项全过（`work/install-runs/item6-20261208-232011.json`）：装好后 `status.cmd` 退出码 0、“没有发现问题。”，服务器、四个客户端（dsh 两个配置档）、Blender 5.2 和 5.3 的扩展、DAZ 插件都是 ✓，Claude Code 项目里的本地 `daz` 是 !，三处没装 Ferry 是 –。（这次没跑 DAZ 那段：它要装发布包里的插件，本轮装着的是开发版 `114bb79f`。）
  - 真实环境（2026-12-09，用户在对话里同意“跑真实自检”）：用新构建的发布包的 `status.cmd`，在桌面应用的包外启动（`Win32_Process Create`）。第一次在查 DAZ 里的 Ferry 时崩溃：`daz_content_dirs` 先按 `ContentDir` 后面的数字给 `HKCU\Software\DAZ\Studio6` 的全部值排序、再筛选，真实的键里有别的值，排序就出错；单元测试只走测试模式，碰不到这一支。
    改成先筛后排，加 `test_content_dirs_from_the_registry`（负向对照：换回原写法就报错）和 `test_smart_app_control_from_the_registry`（另一支只在真实环境走的读注册表）。重跑：退出码 1，发现 1 个问题，即装着的服务器（12-07 的构建）和发布包里的不同，修法是运行发布包的 `install.cmd`；
    其余都是 ✓：四个客户端（dsh 两个配置档）都登记了 `daz` 和 `blender`，Blender 5.2、5.3 的扩展 0.2.0 已安装并启用、Ferry 0.3.0，DAZ 插件与发布包相同，DAZ 内容目录里 Ferry 0.3.0；DAZ 和 Blender 当时都没在监听，智能应用控制关着（没有提示）。跑完核对：Blender 5.2、5.3 的 `userpref.blend` 修改时间没变，`%TEMP%` 里没有 `quit.blend`。
  - 局限：Blender 扩展只比版本号，开发期间版本一直是 0.2.0，所以真实配置里 12-07 的旧构建也报 ✓；正式发布时每版的版本号不同，不受影响。
