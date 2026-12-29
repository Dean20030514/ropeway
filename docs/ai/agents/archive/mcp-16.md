# mcp 第 16 项：发布前体检，首次公开发布（2026-12-16 暂停）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## mcp 16. 首次公开发布

- 2026-12-16 暂停（用户在对话里说“在我要求发布之前，不考虑发布的事”，“已答复（2026-12-16，本轮选题）”）：版本号、打包、建仓库、推送日的步骤都不做，等用户要求发布时再定。原来的步骤（12-11 定的 0.3.0、推送日当天的顺序、和公开 Ferry 对齐的文档）和 12-11 Ferry 的来信 2026-12-17 原样移到了 `history.md` 第二部分。
- 仍然成立的：和 Ferry 的会话约好，本项目动 `C:\Program Files\DAZ 3D\DAZStudio6\plugins` 前先通知它、装完再报，它动真实环境时也一样（12-11）；DAZ 和 Blender 两边要装同一版 Ferry（交换格式 0.11、0.12 互相拒绝），文档的写法已答复 AA 定了、到发布时做；重跑验收用的 Ferry 快照是 `git archive e410500`（`work/bridge-e410500`）。

## 16. 发布前体检（12 月 10 日推送日之前）

- 推送日之前做（不推送）：
  - 上传清单：仓库跟踪的 116 个文件逐个过一遍：有没有不该公开的（测试夹具都由本仓库生成，不含 DAZ 内容）、有没有该跟踪却漏了的。另加发布包和 `.sha256` 两个附件。
  - 个人信息：2026-12-07 已查过跟踪的文件和全部历史，没有本机用户名路径、邮箱或令牌。但提交作者是用户的真名和学校邮箱，公开仓库会带出去。
    - 用户选择（待答问题 H）：第一次推送前，在本地把全部提交的作者改成 GitHub 的 noreply 地址，以后的提交也用它。
    - noreply 地址要用户给出 GitHub 账号后才能定，所以改写放在推送日当天、推送之前做。改写前在工作区外备份整个仓库。
    - 改写后提交号会变：做一张新旧提交号对照表，规划和记录里引用的本仓库提交号按表一起改。DazBlenderBridge 的提交号不受影响。
  - 已知问题加一条：DAZ 插件没有签名，开着 Windows“智能应用控制”时可能被拦下（同类项目 dcc-mcp-blender #387、Blender Lab #65 的本机模块遇到过；Blender 扩展是纯 Python，不受影响）。写进《安装与使用》和更新日志；本机没开这个功能，不实测。
  - README 开头加一段英文简介，和起草的仓库简介一致。
  - 重打发布包，重跑 `tests/install/accept_item6.py --no-daz`：DLL 没变，只有包里的文档变了。
- 推送日当天，经用户在对话里批准：建仓库、推送、打标签、发 Release，按第 6 项“发布收尾”的起草执行。仓库公开还是私有、建在哪个账号下，见待答问题 B。
- 验收：上传清单和扫描结果给用户过目；`accept_item6.py` 全过；`build_release.py` 照旧校验版本和更新日志。
- 进展（2026-12-07，推送日之前的部分完成；推送日当天的步骤待做）：
  - 上传清单：跟踪 116 个文件，第 15 项新增 3 个（`plan-history.md`、`acceptance.md`、`调研-要点.md`）。没有 DAZ 内容、SDK 文件或二进制；`build/`、`dist/`、`release/`、`work/` 都在 `.gitignore` 里。
  - 扫描：跟踪的文件、新文件和全部历史里没有本机用户名、邮箱、令牌或私钥。只有 `E:/game` 这个本机路径：`AGENTS.md` 和 `plan-history.md` 里是当时删掉那条登记的记录，`tests/test_installer.py`、`tests/install/accept_item6.py` 里是假的项目路径。它只透露本机有这样一个项目，交给用户决定改不改。
  - 已知问题：《安装与使用》“安装”一节和更新日志各加一条（DAZ 插件没签名，智能应用控制可能拦下；没实测）。README 开头加了英文简介。
  - 重打发布包（`release/DazBlenderMCP-0.2.0.zip`，220,902 字节）后，`tests/install/accept_item6.py --no-daz` 全过（`work/install-runs/item6-20261207-235028.json`）；`check.py` 三个 Python 各 137 项通过。
  - 推送日当天还要做：用户给出 GitHub 账号和公开与否（待答问题 B）→ 备份仓库 → 改写提交作者 → 按对照表改提交号 → 更新日志写上日期、重打发布包 → 给用户看最终上传清单 → 经批准后建仓库、推送、发 Release。
  - 0.2.0 不含第 17 项以后的改动（待答问题 G）：第 15、16 项单独提交；发布时从这个提交开 `release-0.2` 分支，在分支上写更新日志的日期、打 `v0.2.0` 标签，用分支上的代码打发布包，再把日期这一处改动合回主线。
    - 第 15、16 项的提交是 `7d6c041`。发布包里的 DLL 不能用 `build/` 里的：那里现在是第 21、22 项的新版。要么在 `release-0.2` 的工作树里重编，要么用 `work/dll-backup/dsp_DazBlenderMCP-installed-20261208-0159.dll`（第 13 项那版，SHA-256 `e8214090…`，就是 0.2.0 验收和 12-07 打包时用的）；`build_release.py` 拒绝比 `daz/plugin` 旧的 DLL，打包前核对哈希。
    - 用户真实 DAZ 的 plugins 里现在是第 21、22 项的开发版（`0d91f968…`，版本号仍写 0.2.0）；真实环境的服务器和 Blender 扩展是 0.2.0 发布包装的。两者兼容（新插件多出的 presence 字段旧服务器照收，新工具旧服务器不提供）。
- 补充（2026-12-08，许可声明头）：Ferry 的 `4dd1899` 在每个源码文件开头加了许可声明（第 7 节附加许可只有版权人能给，FSF 建议每个文件都写），那个会话来信告知。用户选择“加，照 Ferry 的样式”。
  - 已做：113 个源码文件（Python、DAZ Script、JavaScript、C++、PowerShell、`.cmd`、`.def`、`CMakeLists.txt`）开头加 `SPDX-License-Identifier: GPL-3.0-or-later`、`Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors` 和指向 `LICENSE-EXCEPTION.txt` 的第 7 节说明，`.dsa` 的文件类型行和 `.cmd` 的 `@echo off` 仍在第一行，之后空一行。改写自 Ferry 的 9 个文件（信箱的 C++ 和 Python、`CMakeLists.txt`、四个构建和检查脚本、C++ 信箱测试）另加 Ferry 的版权行。只加注释，代码不变。
  - 新测试 `tests/test_license_headers.py` 查跟踪的和还没暂存的新文件，缺了就失败并给出该写的几行；加声明头之前它报 113 个文件不合格（负向对照），测试里另有缺行、换版权人、少空行、注释符号不对、漏写或多写 Ferry 行等反例。
  - 推送日要做：`release-0.2` 分支（从 `7d6c041` 开）也照样加，0.2.0 才带上声明头。做法是把这个测试带到分支上，按它补齐再跑一遍；不用 cherry-pick，`7d6c041` 之后新增的文件在分支上不存在。工具脚本 `dbmcp_tools.dsa` 编进 DLL，加了注释后 `build_release.py` 会拒绝旧 DLL，所以发布包的 DLL 要在分支上重编，不能再用 `e8214090` 那份备份。
- 发布预备（2026-12-08 起草，同日已确认）：用户 12-08 选“0.2.0 发布预备”，把推送日之前能在本地做的提前做，不推送。
  - 用 `git worktree` 在 `work/release-0.2`（不进仓库）从 `7d6c041` 开 `release-0.2` 分支；分支上带上 `tests/test_license_headers.py`，按它补齐 0.2.0 各文件的声明头。
  - README 和《安装与使用》写明联动工具要装 Ferry 0.3.0（它的 GitHub 仓库 ferry-3d，地址推送日定），主线和分支都改：公开用户能拿到的最早 Ferry 是 0.3.0（交换格式 0.11）。
  - 核对 0.2.0 配 Ferry 0.3.0 能用：0.2.0 的代码没有第 18 项的版本检查，还留着兼容旧版 Bridge 的分支。分支上的本地测试全过之后，用分支上重编的 DLL、Ferry 0.3.0（Bridge 的 `99e3900` 或更新）和 Blender 5.2.5、5.3.1 重跑第 12 项验收（`send_to_blender`、`send_to_daz`）。不通时把修法作为 0.2.0 的补丁提交在分支上，改动大就先停下问用户。
  - 分支上重编 DLL，`build_release.py` 打 0.2.0 包（更新日志先不写日期），跑 `tests/install/accept_item6.py --no-daz`。
  - 推送日当天剩：改写提交作者（用户选了提前做，见“已答复”M）→ 按对照表改提交号 → 更新日志写日期、重打发布包 → 给用户看最终上传清单 → 经批准后建仓库、推送、打标签、发 Release。
  - 验收：分支上 `python -I tools/check.py` 三个 Python 全过（含声明头测试）；第 12 项验收在 5.2.5、5.3.1 上通过；`accept_item6.py --no-daz` 全过；发布包里 DLL 的 SHA-256 和分支上编出的相同，写进进展。
  - 进展（2026-12-08，改写提交作者完成）：
    - 先提交规划和调研（`check.py` 三个 Python 各 171 项通过），整个历史备份成 git bundle（`%USERPROFILE%\Documents\DazBlenderMCP 备份\20261208\DazBlenderMCP-before-author-rewrite.bundle`，`git bundle verify` 通过，另存了改写前的 `.git/config`）。
    - `git filter-branch` 把 42 个提交的作者和提交者邮箱改成 noreply 地址，提交说明里引用本仓库的 3 个旧提交号换成新号；本仓库 `user.email` 设成 noreply 地址。旧历史留在 `refs/original/refs/heads/main`，推送成功后删。
    - 核对脚本（在临时文件夹）：42 个提交逐个比，内容树、作者名、作者和提交时间都没变，邮箱全是 noreply，提交说明只差引用的提交号；新的 7、8 位短号在本仓库唯一，也不是 DazBlenderBridge、DAZ汉化 任何提交的前缀。新旧对照表 `work/commit-map-20261208.tsv`（不进仓库）。
    - 跟踪的文件里引用本仓库旧提交号的 10 处（`plan.md`、`plan-history.md`）按表换成新号；`work/` 里的记录不改。兄弟仓库只有 DazBlenderBridge 的 `platform-facts.md` 引用了 `29c0a32`（现在是 `7af401c`），按用户的决定以文字发给了它正在工作的会话。
  - 进展（2026-12-08，推送日之前的发布预备完成）：
    - `release-0.2` 分支（`work/release-0.2`）两个提交：`a966f35` 补齐 99 个文件的声明头、README 和《安装与使用》写明要装 Ferry 0.3.0、正文里 Ferry 的提交号换成它改写后的号；声明头测试的文件数下限在分支上是 90（分支只有 100 个源文件）。`476af2a` 让第 12 项验收能选 Blender：检查脚本在 MSIX 包外运行、收不到驱动的环境变量，版本号改由 job.json 传（`accept_item12.py --blender 5.2`）。
    - 分支上 `check.py` 三个 Python 各 139 项通过（跳过 2 项）。重编的 DLL SHA-256 `4fe7afbb109385941a0bd25a208c9643365bc8e5007a9404364256539676c372`（154,112 字节），和发布包里的相同；发布包 `DazBlenderMCP-0.2.0.zip` 224,679 字节，SHA-256 `6b790f29d11eb84ec5502658b2ff59c336b355bb9dae35ab3013491b91792d10`（更新日志还没写日期，推送日重打）。`accept_item6.py --no-daz` 通过（`work/release-0.2/work/install-runs/item6-20261208-212032.json`）。
    - 用户同意后把这个 DLL 装进真实 plugins（原来的开发版备份在 `work/dll-backup/`，第 25 项之后换回新的开发版），配 Ferry 0.3.0（Bridge 改写后的 `1e8d4b0`）跑第 12 项验收：Blender 5.3.1 通过（`item12-20261208-212345`），5.2.5 通过（`item12-20261208-212956`，33 项）；两次的 `McItem12` 文件夹和注册表项都删了，真实配置和 DazScriptServer 的设置、令牌没变。0.2.0 配 Ferry 0.3.0 不用补丁。

- 2026-12-11 改（见第 27–30 项的“发布”）：12-20 发的是 main 的 0.3.0，上面 `release-0.2` 分支的步骤作废（分支和 `work/release-0.2` 留着备查）。推送日之前做：版本号改到 0.3.0（`src/dbmcp/__init__.py`、`rust/Cargo.toml`、`daz/plugin/CMakeLists.txt`、Blender 扩展的 manifest）；重编 DAZ 插件和 Blender 扩展，经同意把新插件装进真实 DAZ（用户点 UAC，装前备份）；`build_release.py` 打 0.3.0 包；
  重跑第 6 项（带 DAZ）、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器和 `tools/codex_lease_check.py`；更新日志的 0.2.0 一节注明没有公开发布。推送日当天的顺序照上面，只是标签是 `v0.3.0`、发布包是 0.3.0。

## 16. 首次公开发布 0.3.0（12 月 20 日推送日）（2026-12-16 暂停）

- 2026-12-16 暂停（用户在对话里说“在我要求发布之前，不考虑发布的事”，“已答复（2026-12-16）”）：下面发布的步骤（版本号、打包、建仓库、推送日）都不做，也不再拿 12-20 排别的项，等用户要求发布时再定。下面和发布无关、仍然成立的：和 Ferry 会话约好的装插件前后通知（动 `C:\Program Files\DAZ 3D\DAZStudio6\plugins` 前先通知、装完再报），重跑验收用的 Ferry 快照 `git archive e410500`，真实环境装的是第 31、33 项之前的开发版。

- 2026-12-11 改（第 30 项收尾，用户在对话里选，“已答复（2026-12-11）”S、T）：首次公开发布 main，版本号 0.3.0（Rust 版加上更新日志“0.3.0（未发布）”那批改动）；0.2.0 不公开发布，`release-0.2` 分支的步骤作废（分支和 `work/release-0.2` 留着备查）。第 28、29 项（和确认后的第 31 项）在 12-20 前做完就一起发，没做完的进 0.4.0。旧原文（12-07 的上传清单和扫描、12-08 的提交作者改写和 `release-0.2` 发布预备）在 `plan-history.md` 的“第 16、27、30 项”一节。
- 推送日之前做（不推送）：版本号改到 0.3.0（`src/dbmcp/__init__.py`、`rust/Cargo.toml`、`daz/plugin/CMakeLists.txt`、Blender 扩展的 manifest）；重编 DAZ 插件和 Blender 扩展，经同意把新插件装进真实 DAZ（用户点 UAC，装前备份）；`build_release.py` 打 0.3.0 包；重跑第 6 项（带 DAZ）、第 12 项（5.2.5、5.3.1）、`claude_code_check.ps1` 两个服务器和 `tools/codex_lease_check.py`；更新日志的 0.2.0 一节注明没有公开发布。
- 推送日当天，经用户在对话里批准：更新日志写上日期、重打发布包 → 给用户看最终上传清单和个人信息扫描（12-07 的扫描只剩 `E:/game` 一处交用户定）→ 建仓库（公开，建在 Dean20030514 名下，见待答问题 B）、推送、打 `v0.3.0` 标签、发 Release → 推送成功后删掉 `refs/original/refs/heads/main`（12-08 改写提交作者时留下的旧历史；之后的提交都已用 noreply 地址）。
- 验收：上传清单和扫描结果给用户过目；`accept_item6.py`（带 DAZ）、第 12 项和两个客户端检查全过；`build_release.py` 照旧校验版本、更新日志和第三方许可表。
- 2026-12-11 加（用户选“0.3.0 发布预备”，含和公开 Ferry 对齐）：Ferry 12-20 在 `a12ed97` 发 0.3.0（格式 0.11），本项目要 Ferry 主线新接口的选项（`all_cameras`、`all_lights`、`set_camera`、`set_world`，和第 31、33、34 项加的）在公开的 Ferry 上会被拒；README、《安装与使用》和工具说明写清哪些选项要更新的 Ferry（见待答问题 W），《安装与使用》第 10 行的“DazBlenderBridge 0.2.0 或更新”改成和 README 一致。
- 2026-12-11 Ferry 来信（它的 0.4.0 已在本地备好，`e410500`，没推送），改变了上一条的前提：
  - Ferry 计划 12-20（推送日，每步由它的用户确认）同时发 `v0.3.0` 和 `v0.4.0`，0.4.0 是最新版、当天取代 0.3.0。所以公开的 Ferry 会有 0.4.0，第 31、33、34 项和 `all_cameras` 等选项在它上面能用。
  - 交换格式 0.11（Ferry 0.3.0）和 0.12（0.4.0）互相拒绝对方的包（主版本为 0 时要求次版本相同）：DAZ 和 Blender 两边必须装同一版 Ferry。本项目的检查（Blender 端 `BRIDGE_MIN` 0.2.0，DAZ 端 `BRIDGE_UPDATES` 0.3.0）放得过混装，混装时到格式检查才拒绝（`bridge.py` 的 `read_manifest`：“export it again with the DazBlenderBridge Daz scripts that match”）。README、CHANGELOG 写的是“Ferry 0.3.0 或更新”，《安装与使用》写的是“0.2.0 或更新”。用户选文档写同一版、代码照旧（已答复 AA）。
  - 0.3.0 以来 Ferry 公开接口的变化（`a12ed97..e410500`）和本项目的对应：相机、灯光、世界（19.1、19.2）已跟进；相机回 DAZ（19.3）是第 34 项；衣服选项（20）是第 31 项；身材组（21.1）和身材送回 DAZ（21.2c）是第 33 项；17.2–17.4、18.2 和 21.2 的实机修正（`3b78ceb`，限位通道不再给警告）只改 Ferry 内部行为，本项目的测试不匹配限位警告（12-11 查过），验收比的是 Ferry 自己同一调用的输出。
  - Ferry 0.4.0 的 DAZ 发布验收要把真实环境里的 Ferry 0.3.0 卸掉一阵再装 0.4.0（每步问它的用户，12-11 还没开始）。卸掉期间要真实环境里有 Ferry 的实测找不到它；它和本项要把新插件装进真实 DAZ 的步骤都写 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`，开工前先和 Ferry 的会话对好时间，不同时进行。
    12-11 两边约定：Ferry 动真实环境（卸 0.3.0、把 0.4.0 的 DLL 拷进 plugins、在隔离的 Bx 实例里跑 DAZ 部分的发布验收、经它的用户同意装 0.4.0）前后各发一条消息给本项目会话；本项目装 `dsp_DazBlenderMCP.dll` 前先通知 Ferry 的会话，装完再报一次，没报完它就等着；它开始了还没报结束时，本项目也等。
    12-11 当天它做完了（经它的用户同意）：卸掉 0.3.0，plugins 里换成 0.4.0 的 DLL（SHA-256 `29DED2AC…`），隔离 Bx 实例里的 DAZ 发布验收通过，再把 0.4.0 装进真实环境（脚本 5 个在第一个内容目录的 `Scripts\DazBlenderBridge`，`dbb_bridge` 0.4.0 在真实 Blender 5.2、5.3 启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）；`dazblender_mcp` 两边仍启用。它说 12-20 之前不再动真实环境。
    真实环境里本项目装的还是第 31、33 项之前的开发版：Blender 端 `export_to_daz` 不调 `shape_sent`，在 Blender 里应用过身材后从 Blender 送回 DAZ，下次会重发身材、DAZ 发回的姿势更新被拒，到第 33 项装上为止。
  - 重跑验收要固定的 Ferry 快照时用 `git archive e410500`（它说接口到此为止）。
