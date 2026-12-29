# mcp 第 6 项：安装、登记和发布

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：发布包、`install.cmd`/`uninstall.cmd`、四个客户端登记、GPLv3 第 7 节例外、更新日志；真实环境已装并替换了 DazScriptServer。剩建仓库和发布（推送日）。
- 验收记录：`install-runs/item6-20261207-084703.json`

## 6. 安装、登记和发布

- 安装方式；Claude Code、Codex、Cursor 的登记说明（Cursor 在 Windows 上命令路径带空格会被拆开），开工时查 dsh 怎么登记；中文 README 和使用说明；许可和第三方声明。
- 验收：在干净的 Blender 配置、独立 DAZ 实例和临时的客户端配置里按说明安装、使用、卸载都正常；发布按全局约定在推送日、经用户批准后做。
- 2026-12-07 定范围（调研见 `docs/调研-2026-12.md` 第十七节）。用户在对话里做了这些选择：
  - 安装形态选“发布 zip + 安装脚本”，默认步骤选“全做，可用参数跳过”，DAZ 插件许可选“加 GPLv3 第 7 节链接例外”。
  - 舍弃 DazScriptServer，直接替换它的登记，名字沿用 `daz`。Blender 端登记成 `blender`，Blender Lab 官方连接器不动。
- 发布包 `DazBlenderMCP-<版本>.zip`，由 `tools/build_release.py` 生成到 `release/`。包里有：
  - 服务器、DAZ 插件、Blender 扩展；
  - `install.cmd`、`uninstall.cmd`、`install.py`；
  - 中文《安装与使用》、`LICENSE`、第三方声明、`SHA256SUMS.txt`。
- `install.cmd` 先找 Python（依次试 `py -3`、`python`、Blender 自带的，要 3.13 或更新），再运行 `install.py install`。默认做全部步骤，`--skip` 可跳过：
  - 服务器复制到 `%USERPROFILE%\.dazblendermcp\server`，和信箱放在一起。登记用这个 Python 的绝对路径。
  - 客户端：登记本机检测到的 Claude Code（用户作用域，经 `claude mcp` 命令）、Codex（`config.toml`）、Cursor/Grok Build（`~/.cursor/mcp.json`）、dsh（各配置档的 `cordis.patch.yml`）。
    - 登记名用 `daz` 和 `blender`，已有的同名登记直接替换。
    - 改文件前留备份，写完再解析一遍核对，只动这两项；文件解析不了时不改并说明。
    - 被项目级的同名登记盖住时，在结果里报出来。
  - Blender：给本机每个 5.2 起的版本装扩展并启用。Blender 开着时跳过这一步并说明。
  - DAZ：把插件复制进 DAZ 的 plugins 文件夹，需要时弹一次 UAC。DAZ 开着时跳过。
- `uninstall.cmd` 撤掉以上各项。`install.py status` 列出各处的状态。
- 许可：仓库仍是 GPL-3.0-or-later，另加一条 GPLv3 第 7 节附加许可，允许 DAZ 插件和 DAZ Studio 及其 SDK 的库链接、一起分发。
  - 第三方声明列出 Qt（LGPL-3.0，由 DAZ Studio 提供，不随包分发）、DAZ Studio SDK（不随包分发），以及从 DazBlenderBridge 拷来的代码。
  - DazBlenderBridge 的插件有同样的问题，以文字告诉它的会话。
- 本轮收尾在用户的真实环境里装一次，同时替换 DazScriptServer 那一套（用户 2026-12-07 选择）：
  - dsh 里的 `mcp-daz` 条目。
  - `E:/game` 项目在 Claude Code 本地作用域里的 `daz`：删掉，让用户作用域的生效。
  - dsh 技能 `daz-studio`：按新工具改写，改前备份。
  - DAZ 插件文件夹里的 DazScriptServer 插件：先备份到工作区外再删，由用户点 UAC。它的令牌文件和注册表设置不动。
- 验收的环境：
  - 家目录放在路径带空格和中文的临时文件夹里。
  - Claude Code、Codex、dsh 用各自的环境变量指到临时目录。
  - Blender 用临时的 `BLENDER_USER_RESOURCES`。
  - DAZ 插件装进临时的 plugins 文件夹。检查“能用”时用独立 DAZ 实例，它加载的是已装好的同一个 DLL（逐字节比对）。
- 验收的内容：
  - 按说明运行 `install.cmd`。
    - 四个客户端都登记上；预先放进去的同名旧登记被替换，其他条目不变。
    - `claude mcp list` 显示已连接。
    - 用各客户端配置里登记的命令启动服务器，经 MCP 调到 Blender 5.2、5.3 和独立 DAZ 实例，`get_app_info` 回来的 pid 对得上。
  - Blender 5.2、5.3 都装上并启用了扩展。Blender 或 DAZ 开着时跳过对应步骤并说明（负向对照）。
  - 运行 `uninstall.cmd` 之后，登记、扩展、插件和 `.dazblendermcp` 都没了，其他条目不变。
  - 拒绝的情况：Python 版本太低；配置文件解析不了（如 `mcp.json` 带注释、`config.toml` 语法错）时不写这个文件并说明；给了 `--home` 却没把某个客户端、Blender 或 DAZ 的位置一起指到临时目录时，拒绝这一步。
  - 用户的真实配置、Blender 配置和 DAZ 都不变，临时目录清理干净。
  - 发布（建 GitHub 仓库、推送、发 Release）不在本轮验收内，按全局约定在推送日、经用户批准后做。
- 2026-12-07 进展：安装、登记、卸载和发布包已完成，临时环境验收通过，真实环境也装好了，剩下发布。
  - 真实环境（用户在对话里回答“装吧”）：
    - `install.cmd` 在 Claude 应用外运行，各步都完成。四个客户端（dsh 的 desktop 和 web 两个配置档都算）登记的都是本项目，`claude mcp list` 显示已连接，Blender 5.2、5.3 的扩展已启用；插件本来就和发布包里的相同。
    - dsh desktop 里 DazScriptServer 的 `mcp-daz` 已被替换。删掉了 `E:/game` 的 Claude Code 本地 `daz`。
    - 改写了 dsh 技能 `daz-studio`：去掉了只给 DazScriptServer 用的 `scripts`、`templates`。
    - 经 UAC 删掉了 `dsp_DazScriptServer-ds6.26-windows.dll`，令牌文件和注册表设置没动。
    - 技能和插件删改前的原件备份在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261207\`；配置文件的备份是同目录的 `*.bak-20261207-dbmcp`。
  - 已写好的部分：
    - 安装程序 `src/dbmcp/installer.py`，入口 `install.cmd`、`uninstall.cmd`、`install.py`。
    - `tools/build_release.py`。
    - 中文《安装与使用》（`docs/安装与使用.md`）、`LICENSE-EXCEPTION.txt`、`THIRD-PARTY-NOTICES.md`。
  - 单元测试 `tests/test_installer.py` 共 21 个。六条守护逐条拿掉后，测试都会变红：
    - Claude Code、Blender 的测试模式重定向；
    - dsh 多行条目拒绝；
    - Cursor 不改无关文件；
    - DAZ 开着时跳过；
    - Codex 改完再解析核对。
  - 验收 `tests/install/accept_item6.py` 50 项全过，记录在 `work/install-runs/item6-20261207-010141.json`。覆盖了上面“验收的内容”的每一条：
    - 每个客户端登记的命令都连到了 Blender 5.2、5.3 和独立 DAZ 实例；
    - DAZ 开着时安装会跳过 DAZ 这一步。
  - 实测发现并修好的问题：
    - Windows 把 NUL 也当成终端。安装程序在没人能回答时问“继续吗”，读到 EOF 就崩了。改为看控制台模式，读到 EOF 时按“不继续”处理。
    - 测试模式下 Blender 各版本共用一份临时配置，和真实环境不一致。改为每个版本一个子文件夹。
    - 卸载会留下安装程序自己新建、只剩空内容的配置文件。改为删掉这个文件。
  - 没实测的：
    - Cursor 本体按 `mcp.json` 启动服务器。只验证了 `mcp.json` 里的命令本身能连上。
    - Python 路径带空格时用的 8.3 短路径。
    - 弹 UAC 复制插件：DLL 已和装好的相同，没有弹。
    - 在资源管理器里双击运行：验收是用 `cmd /s /c` 运行的。
- 发布收尾（2026-12-07 加，已确认；用户在对话里选了“发布准备”）：
  - 放在第 8、9 项之后做，第一次公开发布就带上第二批工具。版本号见待答问题 A。
  - README 的“状态”一节改成按工具的一览（每个工具一句话，分 DAZ 和 Blender 两张表），规划项的流水账只留在本规划里；《安装与使用》同步新工具。
  - 新增中文更新日志 `CHANGELOG.md`，发布包里带一份；`build_release.py` 校验更新日志里有本版本的条目。
  - 起草 GitHub 仓库的简介、主题词和第一个 Release 的说明（取自更新日志）。
  - 建仓库、推送、发 Release 都要等推送日（每月 10、20、30 号），并经用户在对话里批准；仓库公开还是私有、建在哪个账号下见待答问题 B。
  - 验收：发布包按第 6 项的临时环境验收（`tests/install/accept_item6.py`）重跑通过；上传前把要上传的文件清单给用户过目。
  - 2026-12-07 进展：版本号定为 0.2.0（用户选择，见“已答复”），服务器、Blender 扩展清单和 DAZ 插件的 `CMakeLists.txt` 一起改。
    - README 的“状态”改成按工具的两张表；撤销的例外、覆盖和删除的两步确认、不能写的文件夹这些使用须知只写在《安装与使用》的“使用”一节（发布包里有它，没有 README），README 链过去。
    - 新增 `CHANGELOG.md`，0.2.0 是第一条，标“未发布”。`build_release.py` 在插件版本和服务器不同、或更新日志没有本版本的条目时拒绝生成，并把本版本的条目另存成 `release/DazBlenderMCP-<版本>-notes.md`，给 Release 当说明。
    - 新测试 `tests/test_release.py`（5 个）：版本一致、条目解析、拒绝的两种情况、发布包带更新日志、《安装与使用》写的是本版本的 zip 名。5 道守护逐个拿掉后测试都变红。
    - 验收先失败了一次（`work/install-runs/item6-20261207-083853.json`）：测试模式下 Blender 5.3 没启用扩展。原因：`BLENDER_USER_RESOURCES` 指向的文件夹不存在时，Blender 5.2.5、5.3.0 不用它，改读用户真实的偏好设置；真实配置今天装了 DazBlenderBridge 的 `dbb_bridge`，临时配置里没有这个模块。安装程序在测试模式下拼出的按版本子文件夹事先没建。改为先建文件夹（`installer.py` 的 `blender_environ`，单元测试加了断言，拿掉后变红）；
      验收脚本和三个 Blender 验收脚本也先建好配置文件夹（后者用 `--factory-startup`，没受影响，没重跑）。真实配置没被写过：两个 `userpref.blend` 还是 Ferry 安装时的，应用的虚拟化目录里也没有写入。真实安装不设这个变量，不受影响。
    - 修好后重打发布包，`tests/install/accept_item6.py` 全部 50 项通过（`work/install-runs/item6-20261207-084703.json`，带独立 DAZ 实例，用的是装好的 0.2.0 DLL）。
  - 起草（推送日给用户确认后再用）：
    - 仓库简介：“让 AI 助手经 MCP 操作 DAZ Studio 6 和 Blender 5.x，走本机信箱，不用 DazScriptServer。MCP servers for DAZ Studio 6 and Blender 5.x over a local mailbox, without DazScriptServer.”
    - 主题词：`mcp`、`mcp-server`、`model-context-protocol`、`daz-studio`、`daz3d`、`blender`、`blender-extension`、`blender-addon`、`claude-code`、`ai-tools`。
    - Release：标签 `v0.2.0`，标题 “DazBlenderMCP 0.2.0”，说明用 `release/DazBlenderMCP-0.2.0-notes.md`，附件 `DazBlenderMCP-0.2.0.zip` 和 `DazBlenderMCP-0.2.0.zip.sha256`。
    - 发布当天：把更新日志的“（未发布）”改成日期，重打发布包，再给用户看上传清单（仓库里跟踪的文件和两个附件）。
