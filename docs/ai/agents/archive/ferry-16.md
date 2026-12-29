# Ferry 第 16 项：发布到 GitHub 的准备

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## Ferry 16. 发布到 GitHub 的准备

- 16.1–16.4 已在本机完成（2026-12-08，5e6a861、cc9bfa0、05d54da、4dd1899）：CI、仓库文件、0.3.0 发布说明和发布包、源文件许可头。
- 剩下（不在验收内；用户要求发布时再做，“已答复”第 38 条；当天须是推送日，每步经用户确认）：建 GitHub 仓库 `ferry-3d`（不可变发布由用户在仓库设置里打开）；推送 main（提交已是 GitHub noreply 地址）和两个标签：`v0.3.0` 打在第 17 项第一处代码改动之前的提交 a12ed97，`v0.4.0` 打在发布提交 e410500（0.4.0 的发布包由它打出；之后的提交有代码改动，属于下一个版本）；
  各建草稿 Release（`gh release create --draft --verify-tag`）传发布包，核对附件名和摘要，先发布 v0.3.0（`--latest=false`）再发布 v0.4.0（`--latest`），用 `gh api repos/<owner>/ferry-3d/releases/latest` 核对；看第一次 CI 运行。不可变发布下标签不能重用，附件错了只能出新版本。
  原定 2026-12-10，用户当天选了先做第 19.3、20、21.0 项，改到 2026-12-20（“已答复”第 28 条），2026-12-16 又改为等用户要求（第 38 条）；改成两个版本是第 24 项定的（原文在 `history.md`）。到时若已有更新的版本，发哪几个版本再问。到时还要：`THIRD-PARTY-NOTICES.md` 写明插件 DLL 也编进了 Rust 标准库（第 28 项遗留）；第 29 项起发布包要带 Linux 的 `_core.abi3.so`，怎么编那时再定。

## 16. 发布到 GitHub 的准备

- 2026-12-07 加入（同第 13 项）。版本升到 0.3.0（发布包、两端插件、CHANGELOG 一起）。子项：
  - 16.1 CI：`.github/workflows/ci.yml` 一个 ubuntu job，推到 main 时、每月 1 日定时、手动触发；`tools/check.py` 用 runner 的 Python 和 Blender 5.2、5.3 的 Linux 版（缓存）跑，另跑 `extension validate`；`concurrency` 取消旧运行，设 `timeout-minutes`，只改文档的提交跳过（不跳过 `format/SPEC.md`，规格同步测试读它）。工具加上 Linux 的 Blender 路径。DLL 在 CI 里编不了（SDK 不能上传），发布包照旧在本机生成。
  - 16.2 仓库文件：issue 表单（收集 Ferry、DAZ、Blender、Windows 版本和日志，提醒不要附 DAZ 素材）、`SECURITY.md`、`CONTRIBUTING.md`（贡献按 GPL-3.0-or-later 加第 7 节例外）；README 和《安装与使用》写明下载后先解除锁定（`Unblock-File`），以及 Windows 的 Smart App Control 开着时未签名的 DLL 会被拦（一键互传不能用，文件交换照常）。
  - 16.3 发布说明和 0.3.0 发布包。
  - 16.4 源文件许可头（2026-12-08 加入，用户批准，见“已答复”第 22 条；原 16.1–16.3 没有这一条）：每个源文件（Python、DAZ Script `.dsa`/`.js`、C++，以及 `CMakeLists.txt`、`.def`、`install.cmd`、`uninstall.cmd`、`daz_run.ps1`）开头加三行：`SPDX-License-Identifier: GPL-3.0-or-later`、`Copyright (C) 2026 Dean20030514 and Ferry contributors`、
    指向 `LICENSE-EXCEPTION.txt` 的第 7 节附加许可。原因：第 7 节附加许可只有版权人能给，FSF 建议每个文件都写上声明，链接 DAZ Studio 的 C++ 插件尤其需要；第一次推送前加，公开的历史里就不会有没声明的版本。`.dsa`/`.js` 的 filetype 行和 `.cmd` 的 `@echo off` 仍在第 1 行，`.ps1`、`.cmd` 保持 CRLF。验收：这些受跟踪的源文件都有这三行；`tools/check.py` 通过；DLL 重编、C++ 测试通过；0.3.0 发布包重建并通过审计。
  - 16.1 状态（2026-12-08，在 15.4 之后的提交）：`.github/workflows/ci.yml` 一个 `ubuntu-26.04` job（`ubuntu-latest` 现在就是它），推到 main（只改文档时跳过，`format/SPEC.md` 和 `CHANGELOG.md` 除外：测试读它们）、每月 1 日、手动；`concurrency` 取消旧运行，`timeout-minutes: 20`，只读权限。Python 3.15；Blender 5.2.5（只取它的 Python）和 5.3.1 的官方 Linux 版，按官方 SHA256 核对后缓存；
    `check.py --require-blender`（找不到 Blender 的 Python 时失败，不再只警告）和 `build_blender_ext.py --zip`（Blender 自己的 `extension validate`）。Blender 路径收进 `tools/blender_paths.py`（Windows 安装目录；Linux `<DBB_BLENDER_ROOT 或 /opt/blender>/Blender <版本>/`），`test_blender_paths.py` 测两边。
    WSL 的 Ubuntu 24.04 上跑单元测试发现 1 处 Linux 才有的错：`dson.file_url` 把 `C:/...` 当相对路径，改为带盘符的 Windows 路径在任何系统上都按绝对路径处理（Windows 上结果不变；旧写法在 Linux 上让 2 个测试变红）。实测：本机 `check.py` 319×3；WSL 上 319 个测试通过（2 个仅限 Windows 的跳过），用系统 Python 冒充 Blender 的目录结构跑 `check.py --require-blender` 三套都过；`build_blender_ext.py --zip` 本机通过。未验证：工作流本身（第一次运行在推送日推送后看）。
  - 16.2 状态（2026-12-08）：`.github/ISSUE_TEMPLATE/bug.yml` 一个问题报告表单（Ferry、DAZ、Blender、Windows 版本，哪一部分，人物代数，Smart App Control 状态，DAZ 日志，Blender 控制台输出，`install.cmd status`；开头和结尾的必勾项提醒不要附 DAZ 素材、交换包和含 DAZ 人物的 .blend；安全问题指向私下报告）；`SECURITY.md`（GitHub 私下漏洞报告，不留邮箱；范围：读交换包、信箱文件夹、iFacialMocap 端口、安装脚本）；
    `CONTRIBUTING.md`（提交即同意按 GPL-3.0-or-later 加第 7 节附加许可授权；不提交 DAZ 素材和 SDK 文件）。README 和《安装与使用》（1.2 第 1 步、第 7 节、第 8 节）写了解压前解除锁定和 Smart App Control。Smart App Control 拦插件是按微软的规则推断，文档里写明没实测。表单用 PyYAML 解析并核对字段结构，没在 GitHub 上看渲染（建仓库后看）。仓库建好后要在设置里打开 Private vulnerability reporting，`SECURITY.md` 才有效。
  - 16.3 状态（2026-12-08）：版本 0.2.0 → 0.3.0（扩展清单、`exporter.PLUGIN_VERSION`、两个 DAZ 脚本、插件 CMake、两个实测脚本；`build_release.versions()` 加上 `tests/link_g9.py`，免得下次漏改）；CHANGELOG 的 0.3.0 写明是第一个公开版本，0.2.0 改标“没有公开发布”；发布说明 `docs/发布说明-0.3.0.md`（GitHub Release 正文）。DLL 重编（C++ 测试 11 项通过，SHA256 `BD544646…`）。
    `release/Ferry-0.3.0.zip` 321927 字节，审计通过，SHA256 `f134c98d…`。发布包验收 `tests/accept_release.py --no-daz --g9 <15.4 的 G9 包>` 19 项全过（真实环境装着 0.2.0，DAZ 那半按规则拒跑）。
    第一次跑时 5.3 的扩展没启用：查明 `BLENDER_USER_RESOURCES` 指向的文件夹不存在时，Blender 5.2、5.3 都会读用户真实的偏好设置（见 platform-facts），安装器测试模式和 `tools/blender_run.py` 改为先建好文件夹，`test_installer` 加断言（去掉修复时变红）；真实安装不设这个变量，不受影响。提交邮箱已改成 noreply（2026-12-08，`git filter-branch`，本仓库 `user.email` 也设了；
    76 个提交逐个核对树、作者名和时间不变，提交信息和规划文档里的旧哈希按对照表换成新的；旧历史留在 `refs/original/refs/heads/main`，推送成功后删）。0.3.0 已装进真实环境（2026-12-08 05:40，用户在对话里同意，发布包的 `install.cmd --yes`，插件一步用户点了 UAC；`install.cmd status`：脚本 5/5、插件与发布包相同、Blender 5.2/5.3 已安装并启用，扩展清单 0.3.0），替换了 0.2.0。
    推送日的步骤（每步经用户确认）：用户建公开仓库 `ferry-3d` 并在设置里打开 Private vulnerability reporting 和不可变发布 → 推送 main → 建草稿 Release（标签 `v0.3.0`，正文用发布说明，附 `Ferry-0.3.0.zip` 和 `.sha256`）→ 发布 → 看第一次 CI。
  - 16.4 状态（2026-12-08）：229 个受跟踪的源文件加了三行许可头（Python 156、`.dsa` 58、`.js` 4、C++ 6，另有 `CMakeLists.txt`、`.def`、两个 `.cmd`、`daz_run.ps1`），只加注释，不改代码；`.dsa`/`.js` 的 filetype 行和 `.cmd` 的 `@echo off` 仍在第 1 行，`.ps1`、`.cmd` 仍是 CRLF。核对脚本加之前报 229 个缺少、加之后 0 个（负向对照）。
    工作区当时有别的会话未提交的改动（15.5），所以测试和打包都用“8846f9c 加许可头”这棵树（`git archive` 导出到临时目录）：`check.py` 319×3；插件在导出目录里编（C++ 测试 11 项通过，DLL SHA256 `74E548D6…`，同一份也放进了仓库的 `build/daz-plugin`）；发布包重建并通过审计，`release/Ferry-0.3.0.zip` 327962 字节，SHA256 `718e31ef…`，替换 16.3 那份（`f134c98d…`）。
    重建的发布包已重装进真实环境（2026-12-08 06:50，用户在对话里选“重建后重装”；发布包文件夹先与 zip 逐个文件核对相同，再运行它的 `install.cmd --yes`，插件一步用户点了 UAC）：装上的 5 个脚本、DLL 和 Blender 5.2/5.3 扩展的 38 个文件与发布包逐字节相同；`install.cmd status` 重装前对插件只报“已安装”，重装后报“与发布包里的相同”。重装前没有把内容库里的旧脚本和安装记录里的哈希核对（安装会直接覆盖用户改过的脚本），旧文件已被覆盖，无法补查。DazBlenderMCP 改写过去的 `DbmcpMailbox.*` 没动，许可头文字发给了它的会话。
  - 验收：本机生成 0.3.0 发布包并通过审计；工具的 Linux 路径有单元测试；工作流按全局约定核对（触发方式、并发、超时、每月定时、只用 ubuntu）；第一次 CI 运行在推送日推送后看结果。
  - 开工时再问用户：仓库名（“Ferry”在 GitHub 上重名多）、提交邮箱（现在的提交用的不是 noreply 地址，推送后公开）、要不要代码签名、要不要开不可变发布、在哪里发布告。AGENTS.md 写“第一版 0.1.0”，CHANGELOG 写“0.2.0 是第一个公开版本”，两处不一致，定下首发版本时一起改。
  - 不在验收内：建 GitHub 仓库、推送、发 Release（推送日、经用户批准）；新版本装进用户真实环境（验收后另问）。

## 确认的情况（2026-12-07）

- 第 13–16 项（2026-12-07）：范围、顺序和验收已确认（“已答复”第 18 条），开工前调研见 `docs/调研-2026-12.md` 第 13 节。进行中：第 13 项。
