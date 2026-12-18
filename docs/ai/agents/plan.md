# 规划

> 状态：**已确认（2026-12-04）**，用户在对话里确认（“确认，开始第 1 项”）。同日起草，并写入用户对 4 个问题的答复。

内容来自用户 2026-12-04 在对话里的要求和选择（做 DAZ→Blender、Blender→DAZ 两个插件，两个同时起步，一个仓库放两个），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的地方写成文末的待答问题。

## 目标

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 现状（2026-12-17）

- 没有 Git remote，提交都在本地。第 16 项剩下的发布步骤（0.3.0、0.4.0 两个版本）等用户要求发布时再做：用户 2026-12-16 在对话里声明“在我要求发布之前，不考虑发布的事”（“已答复”第 38 条），原定的推送日 2026-12-20 取消。
- 已完成：第 1–24、26–28、33、36 项（第 16 项只剩发布步骤），25.1，29.1，29.2；提交号见各规划项。待做：25.2 的验收 3（等 DazBlenderMCP 改完，见第 25 项）、29.3、29.4、第 30–32、34、35 项，本轮顺序 33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0（“已答复”第 49 条）；第 30 项的验收 2 等用户同意；第 37 项（并入 DazBlenderMCP）是草稿，待用户确认（“待答问题”第 1–6 条），确认前第 31 项起暂停；第 16 项的发布步骤等用户要求。各项的范围、做法和验收原文、完成记录（验收数字、偏离、已知局限）和对应的“已答复”在 `docs/ai/agents/history.md`（第 13.1 项起挪过去六次，最近一次是 2026-12-17 第二次整理）；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
- 依赖（2026-12-17 查，同日第二轮开始时再查，相同）：`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1（只用在 `crates/dbb-format-py`）都是 crates.io 上的最新稳定版；Rust 1.100.1（`rustup check` 最新）、Python 3.15.3；Blender 5.2.6 和 5.3.1（5.2 在 2026-12-16 从 5.2.5 升，本机和 CI，“已答复”第 37 条）。
- 交换格式 0.12、插件 0.4.0：发布包 `release/Ferry-0.4.0.zip` 已备好并验收（第 24 项），还没发布。
- Ferry 0.4.0 经用户在对话里同意装在真实环境（2026-12-11 19:31，先经同意卸掉了 2026-12-08 装的 0.3.0）：DAZ 脚本在第一个内容目录、插件 DLL 在 Program Files、Blender 5.2 和 5.3 的扩展已启用，记录在 `%LOCALAPPDATA%\Ferry\install.json`（2026-12-16 第 22 项验收 3 时经同意用 `ferry-install.exe` 卸下脚本和插件再装回，文件与原来相同，记录由 exe 重写）。装着时 `tests/menu_actions.py`、`tests/link_g9.py --installed` 和 `tests/accept_release.py`（不带 `--no-daz`）拒绝运行（`tests/_real_daz.py`）。
- 本机：DAZ Studio 6.26.2026.30901（Qt 6.10.3）；DazScriptServer 已于 2026-12-07 由 DazBlenderMCP 会话经用户同意从插件目录删掉（本项目只读核对过，`cargo xtask daz-run` 对它的设置和令牌的比对仍保留）；Blender 5.2（有用户配置）和 5.3；Python 3.15；Visual Studio 2026（MSVC 14.52，自带 CMake 4.3，不在 PATH 上）；Qt 6.10.3 msvc2022_64 开发包在 `%USERPROFILE%\Qt\6.10.3\msvc2022_64`（qtbase、qtdeclarative、qt5compat，2026-12-05 经用户同意下载并核对 SHA1）；DS6 SDK 由用户用 DAZ Install Manager 装在 `C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio 6.26+ BETA SDK Latest`（2026-12-05，只读引用）。
- 素材库（只读用于实测）：Genesis 9 基础角色及 Starter Essentials（衣服、dForce 头发、眉毛、Geograft），Genesis 3 Female（含 Genevieve 7），Genesis 2 Female，Genesis 8 Female。第 5 项开工时（2026-12-05）`data/DAZ 3D/Genesis 8` 下只有形变，没有基础角色本体；8.2 实测时（同日）发现 `Genesis 8/Female/Genesis8Female.dsf` 已在库里（文件时间 2026-12-05 06:17），载入 Strand-Based Hair 样本时 DS 会自动带出 Genesis 8 Female。Genesis 8 Male 没有查。

## 方案

- **DAZ 端**：纯 DAZ Script（DS6 的 ES7 引擎），装成菜单动作，不写 C++ 插件。导出“DS 算好的结果”：基础分辨率网格（原始顶点顺序）、UV、材质分组、骨骼（关节中心、末端、朝向、旋转顺序）、蒙皮权重、当前姿势、选中形变的增量、材质参数和贴图路径，以及角色身份（DSON 资产 URL、顶点数）。Blender→DAZ 方向的 DAZ 脚本负责把 .dsf/.duf 载入当前场景。（2026-12-05 起另有一个小 C++ 插件只管本机通道，见第 7 项和“已答复”第 8 条。）
- **Blender 端**：一个 Blender 扩展（`blender_manifest.toml`），最低 5.2 LTS，测试 5.2 和 5.3。导入交换包；导出时直接写 DSON（JSON，可 gzip）的 .dsf 形变和 .duf 姿势预设，不走 OBJ + Morph Loader。
- **交换包**：一个文件夹，`manifest.json` 加几何和数据文件，带格式版本号；规格写在仓库里，两端各有读写实现，Python 一侧有一份独立的参考实现和自测。
- **连接方式**：先只做文件交换。一键“发送到 Blender / 发送到 DAZ”（经 DazScriptServer 的 HTTP 接口触发对方）放到后面的规划项，而且只作可选功能，因为它是 AGPL 的第三方插件。（2026-12-05 改，用户批准，见“已答复”第 8 条：第 7 项不用 DazScriptServer，改用自己的通道：本机“信箱”文件夹，Blender 端由扩展的定时器轮询，DAZ 端由自己写的小 C++ 插件监视；交换包仍是唯一的数据，通道只负责通知对方导入。）
- **代码来源**：自己写。官方桥（Apache-2.0）和 Diffeomorphic（GPL-2.0-or-later）只作参考；确需复用代码时在文件头标明来源和许可，许可要与本仓库兼容。

## 规划项（按顺序）

第 1–21、23、24 项的原文（范围、做法、验收和完成记录）见 `docs/ai/agents/history.md`，这里只留状态。

### 1. 交换格式 v0 与 Python 公共库

- 已完成（2026-12-04，272d8e5）：规格 `format/SPEC.md` 和 Python 公共库 `src/dbb_format/`。

### 2. 测试驱动（Blender 无头运行、DAZ 独立实例）

- 已完成（2026-12-04，272d8e5）：`tools/blender_run.py`、`tools/daz_run.ps1`。2026-12-16 第 25.1 项换成 `cargo xtask blender-run`、`cargo xtask daz-run`。

### 3. DAZ→Blender 最小可用版

- 已完成（2026-12-05，6a2eab6）：几何、骨骼、权重、姿势、形变到 Blender；验收口径见“已答复”第 5 条。

### 4. Blender→DAZ 最小可用版

- 已完成（2026-12-05，0b57f95）：形变 `.dsf` 和姿势 `.duf` 回 DAZ。

### 5. 材质还原

- 已完成（2026-12-05，6dad263）。偏离（用户批准）：第二个角色换成 Genesis 3 Female 加 Genevieve 7（“已答复”第 6 条）。

### 6. JCM、修正形变和表情

- 已完成（2026-12-05，d95f05c），含 Rigify 控制骨架。偏离（用户批准）：表情滑块固定成常量，可调滑块移到第 9 项（“已答复”第 7 条）。

### 7. 一键发送（可选，经自己的本机通道）

- 已完成（2026-12-05，278851d、029c519）：本机信箱加自己写的 C++ 插件，不用 DazScriptServer（“已答复”第 8 条）。

### 8. 服装、Geograft、头发、HD 形变

- 已完成（2026-12-05/06）：8.1（cbc2822）、8.2（8d52998、0faa631、7f1afdf、7e0d0cc、1533422）、8.3（a704886、ce672ac）、8.4（fa0ce98）；范围和做法见“已答复”第 9–11 条。

### 9. 可调表情滑块

- 已完成（2026-12-06）：9.1（a81ed57）、9.2（a144ebf）、9.3a–9.3d（5d96d81、910000d、b316273、0d147da）；范围和做法见“已答复”第 12–13 条。

### 10. 动画双向

- 已完成（2026-12-07）：10.1（ee1dab9）、10.2（205002e）、10.3（b245c4a）、10.4（dfc22fb）；做法和偏离见“已答复”第 14 条。

### 11. 打包、安装和发布

- 已完成（2026-12-07）：11.1（27be1b5）、11.2（2e5a8e8）、11.3（54905e1）、验收（b85d4f4）；范围见“已答复”第 15 条。

### 12. 使用简便化

- 已完成（2026-12-07，版本 0.2.0）：12.1（ff2a7ac、227697a）、12.2（af3b8fc）、12.3（b788ba6）、12.4（5980142、0497b0a）；范围和偏离见“已答复”第 16–17 条。

### 13. 文档与代码精修

- 已完成（2026-12-08，13.1 5e237e2，13.2 bf7dd7c）：plan.md 和 live-testing.md 瘦身、拆出 `history.md` 和 `platform-facts.md`；扩展不带 `synth.py`，删去无用代码。

### 14. 增量更新已有人物

- 已完成（2026-12-08，14.1 08ad548，14.2 4b242d6，14.3 25cf64e）：Rigify 骨架上挂衣服、只发姿势和动画、补发滑块组。

### 15. 性能与包体积

- 已完成（2026-12-08，15.1 2dc0b9b，15.2 cb29ccb，15.3 68de911，15.4 5328150，15.5 8846f9c）：整块校验、float32 缓冲、二进制旁文件（交换格式 0.11）、DAZ 导出提速。

### 16. 发布到 GitHub 的准备

- 16.1–16.4 已在本机完成（2026-12-08，5e6a861、cc9bfa0、05d54da、4dd1899）：CI、仓库文件、0.3.0 发布说明和发布包、源文件许可头。
- 剩下（不在验收内；用户要求发布时再做，“已答复”第 38 条；当天须是推送日，每步经用户确认）：建 GitHub 仓库 `ferry-3d`（不可变发布由用户在仓库设置里打开）；推送 main（提交已是 GitHub noreply 地址）和两个标签：`v0.3.0` 打在第 17 项第一处代码改动之前的提交 a12ed97，`v0.4.0` 打在发布提交 e410500（0.4.0 的发布包由它打出；之后的提交有代码改动，属于下一个版本）；各建草稿 Release（`gh release create --draft --verify-tag`）传发布包，核对附件名和摘要，先发布 v0.3.0（`--latest=false`）再发布 v0.4.0（`--latest`），用 `gh api repos/<owner>/ferry-3d/releases/latest` 核对；看第一次 CI 运行。不可变发布下标签不能重用，附件错了只能出新版本。原定 2026-12-10，用户当天选了先做第 19.3、20、21.0 项，改到 2026-12-20（“已答复”第 28 条），2026-12-16 又改为等用户要求（第 38 条）；改成两个版本是第 24 项定的（原文在 `history.md`）。到时若已有更新的版本，发哪几个版本再问。到时还要：`THIRD-PARTY-NOTICES.md` 写明插件 DLL 也编进了 Rust 标准库（第 28 项遗留）；第 29 项起发布包要带 Linux 的 `_core.abi3.so`，怎么编那时再定。

### 17. 精度修正

- 已完成（2026-12-08 至 09，17.1 758cf5e，17.2 70fa29e，17.3 6aeb0bd，17.4 5f2bab0，与 12d0cfe：欧拉分量在万向锁附近稳定分解）：多 UV 集、姿势预设只写用户自己的值（交换格式 0.12）、关节限位、Rigify 手部扭转。

### 18. 材质校准

- 已完成（2026-12-09，18.1 6503c64，18.2 549bf72、434907b）：按镂空算的遮罩和样板场景、配方版本 2；三处偏离见“已答复”第 25 条。

### 19. 相机与灯光

- 已完成（2026-12-09 至 10）：19.1（d46cccb、f9856ed）、19.2（32484a5、dbdaea3、ede25bd）、19.3（a2dcc68、6bfb697）；偏离见“已答复”第 26、27、29 条。

### 20. Blender 做的衣服：平滑与防穿插

- 已完成（2026-12-10，6bf028e，面组提示 db27837）：验收 2 裙子一条按偏离接受（“已答复”第 29 条）。

### 21. 身材滑块可调

- 已完成（2026-12-10 至 11）：21.0（32bab13）、21.1（6b6ae58）、21.2a（235f91a）、21.2b（00ec22b）、21.2c（372cfca）、21.2 实机验收和修正（3b78ceb）。推翻 2026-12-06 的“身材滑块保持固定”（“已答复”第 24 条）；范围、容差和偏离见“已答复”第 29–32、34、35 条。

### 22. 安装器改用 Rust

- 已完成（2026-12-16，00696ae；验收 3 和两处修正 dd04458、a7e4726）：`ferry-install.exe` 替换 `install.py`，验收 1–3 通过（候选第 14 条并入）。遗留：DAZ 在 UAC 提示期间启动时把插件一步留到以后的修复，只在测试里验证过。范围、做法、验收和完成记录在 `history.md`。

### 23. `live-testing.md` 瘦身

- 已完成（2026-12-11，f6e90c2）：43.3 KB → 8.6 KB，各项验收命令挪到 `acceptance-commands.md`。

### 24. 0.4.0 发布准备

- 已完成（2026-12-11，e410500；验收和安装记录 929b3a4、cce18cd）：版本 0.4.0、发布说明、`release/Ferry-0.4.0.zip`，验收 1–3 通过，经用户同意装进真实环境。发布步骤并入第 16 项（用户要求发布时）。

### 第 25–29 项（2026-12-16 起草，同日确认）

用户 2026-12-16 选定、同日确认草稿和顺序（“已答复”第 36、37 条）；第 22、26、27、28 项和 25.1、29.1 已完成，原文（含这一节原来的总说明）和完成记录在 `history.md`。各项改动单独提交，替换（25、28、29）不和功能改动混在一起。

### 25. 开发工具改用 Rust（R2）

- 范围：`tools/` 里不调宿主 API 的构建和驱动脚本，共 774 行：`check.py`（47）、`build_release.py`（182）、`build_daz_plugin.py`（103）、`blender_run.py`（96）、`blender_paths.py`（29）、`build_blender_ext.py`（53）、`daz_run.ps1`（264）。改成仓库根 Cargo 工作区里的 `xtask` crate（不进发布包），用 `cargo xtask <命令>` 跑（`.cargo/config.toml` 别名）。`validate.py` 和 `fake_ifacialmocap.py` 只是包着 `dbb_format` 的函数、给它的测试造数据，跟着 R3（第 29 项）走。
- 分两批，各自一次改动，每批的旧脚本当场删掉：
  - 25.1：除 `build_blender_ext.py` 外的六个。`build-release` 暂时调 `python -I tools/build_blender_ext.py` 组装扩展（它在 25.2 才换）。改 AGENTS.md 的命令表、`live-testing.md`、`acceptance-commands.md`、测试文件头的 “Run:” 行和 CI（ubuntu 上装 Rust 工具链，`cargo xtask check --require-blender`）；`tests/test_release.py`、`tests/test_blender_paths.py` 改写成 `cargo test`。
  - 25.2：`build_blender_ext.py`。它是 DazBlenderMCP 在用的公共接口（`assemble()`、`EXT_ID`；它的第 36 项写明照旧经 Python 调）：先把替代用法 `cargo xtask build-blender-ext --out <folder>` 写成文字发给它的会话，它改好后再删；`tests/blender/_ext.py` 改为由 `blender-run` 先组装扩展、经环境变量告诉测试。
- 依赖：开工时查最新稳定版；只用 `serde_json`、`flate2`、`windows-sys`，与 DazBlenderMCP 相同（zip 用 `flate2` 写，时间戳固定）。
- 收益：开发工具只剩 Rust，与第 22 项共用工作区；`daz_run.ps1` 的进程、注册表和文件比对有了单元测试。代价：CI 多装 Rust 工具链（ubuntu，约 1 分钟，可缓存）；Python 单元测试仍要 Python，`cargo xtask check` 只是换了启动器；在 Blender 里跑的测试本来就是 Python。
- 验收：
  1. 每个子命令做的事与旧脚本相同：`build-release` 打出的发布包与旧脚本打的逐文件相同（zip 里的时间戳除外），审计照旧；`check` 跑出同样的测试数，并跑 `cargo test`；`blender-run` 在 5.2、5.3 各跑通一个合成测试；`daz-run` 在独立 DAZ 实例里跑一次冒烟脚本并清理干净；`build-daz-plugin` 编出的 DLL 与旧脚本编的一样能过 C++ 测试。
  2. 负向对照：`daz-run` 对 DazScriptServer 设置和令牌的比对、对新增 `Studio6 [*]` 文件夹和注册表键的归属判断，用假快照的单元测试证明会报错（不碰真实设置）；zip 里写错一个 CRC 时 Python 的 `zipfile.testzip()` 报错；Blender 的 `extension validate` 只在 `blender_manifest.toml` 的 CRC 错时报错（2026-12-16 实测，记为实测结果；2026-12-17 由“Blender 的 `extension validate` 报错”改，用户批准，“已答复”第 40 条）。
  3. `git grep` 不再有旧脚本名（`history.md` 等归档文字除外）；CI 的命令在本机跑通（推送日才看 CI）。
- 25.1 已完成（2026-12-16，79b920e）：`xtask` 的 `check`、`blender-run`、`daz-run`、`build-daz-plugin`、`build-release` 五个子命令，旧的六个脚本已删；验收结果在 `history.md`。验收 2 的 Blender 那一半前提不成立（`extension validate` 只查清单的 CRC），2026-12-17 按实测改了措辞（“已答复”第 40 条）。
- 25.2 现在可以开工（2026-12-17 只读核对 DazBlenderMCP 的规划第 36 项）：它在等这边发替代用法，收到后“插在当前项之前改，工作量小”。它在用的：`tests/blender/item*_scene.py` 的 `assemble()`、`EXT_ID`，`tests/daz/accept_item12.py`、`accept_item19.py`、`accept_item24.py` 和 `xtask/src/accept/blender5a.rs`–`blender5c.rs` 里“`tools/build_blender_ext.py` 在不在”的判断。29.2 也要换掉它用的两处（`schema.py` 的版本行、`tools/validate.py`），两项的替代用法可以一次发过去，它只改一轮。
- 25.2 进度（2026-12-17）：替代用法已和 29.2 的两处一起发给 DazBlenderMCP 会话，它回复等这边发一个提交号（25.2 和 29.2 都进 main 之后），收到后四处一次改完，再把它的提交号发回来。Rust 版 `cargo xtask build-blender-ext [--out <folder>] [--zip]`（`xtask/src/blender_ext.rs`）已接上：`blender-run` 先组装一次、经 `DBB_EXTENSION` 告诉 `tests/blender/_ext.py`，`build-release` 和 CI 改调它，测试改写成 `cargo test -p xtask blender_ext`。`tools/build_blender_ext.py` 和 `tests/test_build_blender_ext.py` 本仓库已不再用，只为 DazBlenderMCP 留着，等它发回提交号后一起删，验收 3 到那时才算完。

### 26. 精修：Rigify IK 偏差的根因、重复审计

- 已完成（2026-12-17）：26.1（adef5b1）根因是 `_align_ik` 先设第一个 IK 控制器，改成先放主控制器，G9 基线的 IK 从 3.03 cm 降到 0.0136 cm；26.2（6a4d0a5、94b380c、e28654d）合并重复的测试和产品辅助函数，测试数不变，+500/−679 行。偏离和已知局限见“已答复”第 41、42 条。

### 27. Mixamo、BVH 动画套到 Genesis

- 已完成（2026-12-17，bdf9f3d）：两处偏离（逐帧直接算、参考姿势对齐源的静止姿势，“已答复”第 44 条）；没有真实的 Mixamo 文件，FBX 的读入记为没实测（第 39 条，候选第 8 条）。

### 28. 插件信箱改用 Rust（R4）

- 已完成（2026-12-17，0fe88a0、e075868），没有偏离（“已答复”第 45 条）。遗留：`THIRD-PARTY-NOTICES.md` 补一句插件 DLL 也编进了 Rust 标准库，并入第 16 项的发布步骤。

### 29. 交换格式库改用 Rust（R3，范围开工前定）

- 范围：`src/dbb_format`（7759 行，不调 `bpy`），连同 `tools/validate.py`、`tools/fake_ifacialmocap.py`，做成 PyO3 的 Python 扩展模块，以 wheel 打进 Blender 扩展（`blender_manifest.toml` 的 `wheels`、`platforms`，Windows 和 Linux 各一个 abi3 wheel）。开工前先测：照搬现有的列表接口几乎没有收益、可能更慢，要改成整块的字节缓冲接口才快，先做一次对照测量再定范围和分批。已知的代价：Windows 上 Blender 开着时 `.pyd` 被锁，更新扩展会失败（我们的安装器本来就要求关掉 Blender）；Smart App Control 拦未签名的 `.pyd`（与 DLL 相同）；DazBlenderMCP 调这里的公共接口；不在 Blender 里跑的 1.03 万行 Python 测试要一起改写。
- 2026-12-17 DazBlenderMCP 会话发来它直接用到的名字（它的 main 57ce219，经它的用户同意；第 25.2 项也用）：开工前对照，保留这些名字，或先把替代用法写成文字发给它，它改好再删。扩展运行时（按启用的 `dbb_bridge` 模块名导入）：`dbb_format.schema` 的 `FORMAT`、`FORMAT_VERSION`、`is_compatible`，`dbb_format.dson.DsonError`；`exporter.plan_export`、`plan_cameras`、`write_export`、`shape_sent`、`figure_parts`、`PLUGIN_VERSION`、`ExportError_`，`clothing.plan_clothing`、`ClothingError`，`importer.import_package`（按签名探测可选参数）。它的实测脚本：`dbb_format.dson.read_dson`、`dbb_format.axes` 的 `point_to_daz`、`DAZ_TO_BLENDER_SCALE`；从本仓库 `src` 直接导入 `dbb_format.package.write_package(folder, manifest, objects)` 和 `dbb_format.synth` 的 `cube_figure_package`、`camera`、`look_at`、`add_cube_lights`；按正则读 `src/dbb_format/schema.py` 的 `FORMAT_VERSION = "..."` 一行；把 `python -I tools/validate.py <包>` 当脚本跑；`tools/build_blender_ext.py` 的 `assemble(repo)`、`EXT_ID`，以及好几项检查里“这个文件在不在”的判断。
- 2026-12-17 对照测量（临时原型，PyO3 0.30.1 + serde_json，不进仓库）：G9 形态包 `work/daz-runs/20261211-113019-Shape212/pkg-full-v0`（8 个对象、1106 个形态、174 万条增量，数组文件 33.2 MB），Blender 5.3 的 Python 3.13（5.2 相近），5 次取最快：读到记录 Python 0.85 s，Rust 照搬列表 0.41 s，Rust 整块字节 0.065 s；校验 0.56 s（数组部分约 0.47 s）；导入器算全部形态键坐标从列表 0.29 s、从字节 0.04 s（float32 逐位相同）；内存（系统 Python，tracemalloc）列表 394 MB、Rust 列表 401 MB、字节 48.5 MB。serde_json 要开 `float_roundtrip`，否则 9 个浮点数末位不同，开了以后逐项相同；只解析 JSON 时 Rust 反而慢（0.053 对 0.023 s）。Blender 5.3 实测扩展包目录里直接放 `.pyd`（不用 wheel）：`extension validate`、`build` 通过，zip 里带着 `.pyd` 和 `.so`，装进临时配置后以 `bl_ext.user_default.dbb_bridge.dbb_format.<模块>` 载入。库现在 9487 行（上面的 7759 行是旧数，`synth.py` 2181 行），对应测试 31 个文件约 6280 行。
- 2026-12-17 定范围（用户在对话里确认草稿，“已答复”第 46 条）：
  - 范围：`src/dbb_format` 全部模块，`tools/validate.py`、`tools/fake_ifacialmocap.py`，以及这些模块在 `tests/test_*.py` 里的测试（改写成 Rust 测试）。`tests/daz/*.py`（3765 行）和 7 个实测驱动（892 行）不在本项，照旧经 Python 接口读包，以后另排（候选 R5）。`tests/blender` 调 `bpy`，留 Python。
  - 做法：
    1. 两个 crate：`crates/dbb-format`（纯 Rust，逻辑和 `cargo test`）、`crates/dbb-format-py`（PyO3 0.30.1，abi3 最低 3.13，编成 Python 模块）。PyO3 只用在后者（新依赖，用户批准）；serde_json 开 `float_roundtrip`。
    2. 编好的模块直接放进扩展包，Windows 的 `.pyd` 和 Linux 的 `.abi3.so` 放在同一个 zip，不用 wheel。偏离（用户批准）：上面的原文用 wheel；改的原因是开发、测试和扩展里的导入路径一致，wheel 会装成 Blender 共享目录里的顶层模块；代价是这不是 Blender 手册写的做法，5.2 要在 29.1 实测。
    3. Python 接口的名字和模块路径不变（DazBlenderMCP 用的那些照旧可用）；子模块注册进 `sys.modules`，`import …dbb_format.schema` 也能用。
    4. 大数组走整块字节：`read_package` 加一个选项让数组以整块字节返回，导入器、`hdshape`、`bake` 用它，直接交给 `foreach_set`；坐标轴换算、形态键求和、UV 展开等计算移到 Rust。默认仍返回列表。
    5. 模块载入失败（Smart App Control、平台不对、文件被锁）时，扩展显示原因。
    6. 构建：`cargo xtask check` 先编模块，放进 `src/dbb_format/`（不提交）；`assemble()` 把模块拷进扩展；Linux 的 `.so` 由 CI 编。
  - 分批（每批的 Rust 版先跑通被替换模块原有的 Python 测试，证明行为一致，再在同一批删掉旧 Python 模块和这些测试，改成 Rust 测试）：
    - 29.1 底座，加上不依赖别的模块的 `axes`、`rotation`、`subd`、`formula`、`lights`、`png`、`retarget`、`shells`、`strands`（1830 行，测试 1427 行）；第 27 项留下的骨骼名表和名字规整（`retarget`）在这一批换成 Rust。
    - 29.2 读写核心 `schema`、`arrays`、`package`、`hd`、`pointcache`（2176 行，测试约 2000 行），整块字节接口，`tools/validate.py` 改成 `cargo xtask validate`。
    - 29.3 其余：`dson`、`material`、`camera`、`pose`、`sliders`、`arkit`、`facecap`、`ifacialmocap`、`animation`、`mailbox`（3274 行，测试约 2390 行；`mailbox` 和插件共用 `daz/plugin/mailbox`），`tools/fake_ifacialmocap.py`。
    - 29.4 `synth`（2181 行）改成 `cargo xtask synth`；`dbb_format` 本身变成编好的模块，删掉 `src/dbb_format/`。
  - 验收：
    1. 每批：`cargo xtask check` 通过；`tests/blender` 在 5.2、5.3 全过；扩展 zip 能构建，装进临时配置后可用；负向对照（例如去掉 `sys.modules` 注册时对应的测试变红）；Linux 等下一个推送日由 CI 验证。
    2. 29.2 另加：`work/` 里所有现有包新旧两版读出的记录完全相同，造出的测试包新旧两版写出的字节相同；G9 性能测试（`tests/blender/check_perf_g9.py`）在 5.2、5.3 读包加校验至少快 3 倍，导入结果不变，首次导入的峰值内存不高于现在。
    3. 29.4 之后仓库里不再有 `src/dbb_format/*.py`、`tools/validate.py`、`tools/fake_ifacialmocap.py`（`history.md` 除外）。
  - 已知代价：开着 Smart App Control 时，Blender 侧整个用不了（现在是纯 Python，SAC 下能用），只显示说明；Blender 开着时更新不了扩展；发布包要带 Linux 模块，等用户要发布时再定怎么编；工作量约 9500 行库代码加约 6000 行测试，分多次会话做。
  - DazBlenderMCP：其余名字不变；从 29.1 起它从本仓库 `src` 导入时要先编好模块；29.2 它用正则读的版本号那行换位置，`tools/validate.py` 换成 `cargo xtask validate`；29.4 `synth` 的几个函数换成 `cargo xtask synth`（2026-12-17 它的第 51 项又加了 `mixamo_skeleton`、`random_motion`、`bvh_text`，29.4 的替代用法要包括这三个）。每处删除前先把替代用法写成文字发给它的会话，等它改好再删。
- 29.2 已完成（2026-12-17，7585a11、b0cc0af、2a36c8d，没有偏离）：`schema`、`arrays`、`package`、`hd`、`pointcache` 换成 Rust，旧 `.py` 和旧测试已删；`read_package(..., buffers=True)` 给导入器整块的数组。验收：`cargo xtask check`、两版 `tests/blender`、`check_ext_zip.py` 通过；G9 读包加校验 0.446 → 0.050 s（5.2.6）、0.441 → 0.063 s（5.3.1），导入结果逐项相同，首次导入峰值 711 → 568 MB、704 → 554 MB。`tools/validate.py` 和 `tools/build_blender_ext.py` 等 DazBlenderMCP 改完再删（见 25.2）。数字、差异和局限在 `history.md`。
- 29.1 已完成（2026-12-17，7262f13、f788062、6c6ef6f，没有偏离）：9 个模块换成 Rust；`cargo xtask check`、`tests/blender` 的 39 个合成测试（5.2.6、5.3.1）、扩展 zip 装进临时配置（`tests/blender/check_ext_zip.py`，以后每批照跑）都通过，5.2 上扩展目录直接带 `.pyd` 能用（做法第 2 条要的实测）。Linux 和 CI 没验证（没有 Git remote）。和旧版的差异记为已知局限（08d13f2，“已答复”第 47 条）。实现中定的做法、数字和局限在 `history.md`。

### 第 30–32 项（2026-12-17 起草，同日确认）

用户 2026-12-17 在对话里选了候选第 15、9、5 条（“已答复”第 40 条），同日确认对话里的草稿，排在第 29 项之后，按第 30、31、32 项的顺序做（“已答复”第 43 条）。调研见 `docs/调研-2026-12.md` 第 17 节。交换格式预计不变；第 32 项要改 SPEC.md “Mailbox”，开工前先问 DazBlenderMCP。

### 30. 安装器诊断

- 来源：候选第 15 条（桥的安装和版本问题论坛约 15、GitHub 约 5）。
- 范围：`ferry-install`（Rust，第 22 项）加只读的 `diagnose` 子命令：`plugins` 里有没有 DLL、与发布包里的 DLL 是否相同（同 `status`；原写“哈希与安装记录是否一致”，但 `install.json` 只记路径，2026-12-17 改，用户批准，“已答复”第 49 条）；DAZ 的 `log.txt` 里插件是载入成功还是失败；Smart App Control 的状态（`VerifiedAndReputablePolicyState`），以及 CodeIntegrity 事件 3077 里有没有我们的 DLL；脚本是否在 DAZ 的第一个内容目录；每个 Blender 5.2+ 是否装上并启用了扩展。输出中文结论和下一步建议，什么都不改。思路参照 daz-script-server PR #91 的 `verify.py`（AGPL，只借思路），DazBlenderMCP `installer.rs` 里能用的函数照它的写法另写一份。顺带在真实的 `plugins` 文件夹里核对第 22 项留下的问题（DAZ 在 UAC 提示期间启动时）。
- 验收：
  1. 每一项检查在临时目录重定向下（同第 22 项的 `--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`）各有正常、缺失、被拦三种情形的单元测试（`cargo test`）；负向对照：把每项判断改坏一处，测试变红。
  2. 在真实环境只读跑一次（每次先问），结论写进记录。
- 代价：约 300–500 行 Rust；SAC 在本机关着，“被拦”只能用伪造的事件日志测，记为没实测。
- 进展（2026-12-17）：验收 1 完成，验收 2 等用户同意。`ferry-install diagnose`（`install.cmd diagnose`）按顺序查脚本、插件、DAZ 日志里最近一次启动、每个 Blender 的扩展、智能应用控制、代码完整性事件 3077，什么都不改，有问题时退出码 1。实现中比范围原文多了三处，待用户确认：Blender 一项另查扩展是否载入（`addon_utils.check`：编译模块被拦时扩展启用了却载入不了）；事件 3077 也查每个 Blender 扩展的 `_core.pyd`（第 29 项起扩展带编译模块）；脚本不在第一个内容目录、却在别的内容目录里时说明在哪。事件的解析参照 DazBlenderMCP `installer.rs`（其第 29b 项）另写。测试模式下不读真实的 DAZ 设置、DAZ 日志（新加测试用的 `--appdata`）、智能应用控制和事件日志。生产代码约 740 行（diagnose.rs 503 行，win.rs 的注册表和事件日志读取 127 行），比估计多。测试：每项检查正常、缺失、被拦的单元测试，`install.cmd diagnose`（测试模式）；改坏 21 处判断，每处都有测试变红，复原后哈希相同；真 Blender 5.2、5.3 在临时配置里实测“载入”判断（默认跳过的集成测试，见 `acceptance-commands.md`）：好的扩展报已载入，`_core.pyd` 换成垃圾后报“已启用，但载入失败”。已知局限：`ferry-install.exe` 没有签名，按 `docs/安装与使用.md` 第 7 节的推断，智能应用控制开着时它本身也运行不了，诊断只在评估模式、杀毒软件或其他策略拦截时帮得上；代码完整性只看最近 200 条拦截事件。

### 31. Geograft 形变跟随宿主

- 来源：候选第 9 条（第 8 项的已知局限；论坛、GitHub 各 4）。
- 范围：做法 A。`dbb_import.js`（DAZ Script，调 DAZ 的接口）载入时，移植物上的形变若 `getFollowProperty()` 指向宿主的同名形变，就把移植物自己的值设成 0，由 DAZ 的 auto-follow 跟随宿主；其余照旧，不改交换格式。原因（调研第 17 节）：auto-follow 是加法，现在载入器把移植物自己的值也设成包里的值，值 0.5 时可能叠成双倍。
- 2026-12-17 改做法（用户批准，“已答复”第 49 条；调研第 18 节）：先设宿主、`processEvents()`，再把移植物形变的原始值设成“原始值 + 目标值 − `getValue()`”（`dbb_import.js` 对骨骼通道已这样做）；只有 auto-follow 时就是上面的设 0，另外覆盖跟随的“重定向”模式（`FollowRedirect`）和经 ERC 驱动两边的预设。实测先探每个移植物的 `getFollowMode()`，形变的 `getFollowValue`、`isDynamicallyAutoFollow`、`getAutoFollowTargetUri`、控制器数，以及 `getValue()` 包不包括跟随值。
- 验收：
  1. 独立 DAZ 实例里宿主的值取 1、0.5、0.25、0，移植物的跟随值等于宿主的值（不叠加；值 1 可能被限位夹住，以 0.25、0.5 为准）；存进临时内容目录再载入，结果相同。
  2. 负向对照：现在的载入器在 0.5 时叠成双倍；`setCanAutoFollow(false)` 时不跟随。
  3. 只用 DAZ 自带的 G9 移植物（只读）。
- 代价：改动小；要一次独立 DAZ 实例的实测。

### 32. 不靠插件 DLL 的接收端

- 来源：候选第 5 条（Smart App Control 拦下未签名的 DLL 时；SAC 论坛 8、GitHub 约 6）。
- 范围：做法 B。一个“开始接收”脚本（DAZ Script，调 DAZ 的接口）用 `DzCallBack` 加挂在主窗口下的 `DzTimer`（防回收），每 500 ms 跑一次 `dbb_listen_tick.dsa`（防重入，模态框、进度条、载入中都跳过），每 5 s 写一次在线状态，每次认领一个请求，交给 `link.handleClaimed`；插件已在听或回调已存在时拒绝启动；“停止接收”脚本删掉回调。没有 DLL 时没有 File > Send To 菜单项，也不经 `StartupScript.dsa` 自动启动。
- 验收：
  1. 独立 DAZ 实例里（`DBB_SCRIPTS` 指向不存在的文件夹，插件不接管信箱）Blender → DAZ 来回通过；用时、CPU、内存写进记录；关 DAZ 后 10 s 内退出；插件在听时拒绝启动。
  2. 负向对照：不挂父对象的定时器被回收后不再接收。
- 代价：在线状态拿不到进程号，要改 SPEC.md “Mailbox”（影响 DazBlenderMCP，开工前把改法写成文字问它的会话）；嵌套执行可能死锁（daz-script-server `MainThreadCall.h`），要实测；SAC 在本机关着，被拦的情形测不了。第 28 项改的是插件里的信箱代码，与这里的脚本接收端互不替代，开工时对一下两边对信箱的写法。
- 2026-12-17 调研第 18 节补充的做法要点：回调用 `DzCallBack`（属于 `DzCallBackMgr`，脚本结束后还在），名字 `Ferry.listen`、组 `Ferry`，`setConnection(…, garbageCollect=true)`，`setScript(<.dsa 的绝对路径>, false)`；每次进来先停定时器、`finally` 里再开，状态放在回调对象的动态属性上；忙碌时（`App.hasActiveModalWidget()`、进度条、`Scene.isLoading()`、渲染中、`App.isClosing()`）跳过；先用 `DzDir` 看收件箱，有请求才载入 `dbb_link.js`。12-05 的定时器探测失败多半是脚本结束时 `connect()` 的连接被释放，探测时分开试从文件、嵌入代码和 `setScriptFunction` 三种。排在 29.3 之后（“已答复”第 49 条）。

### 第 33–36 项（2026-12-17 第二轮起草，同日确认）

用户 2026-12-17 选了候选第 18、17、16 条和调研第 18 节的一处新发现，同日确认对话里的草稿（“已答复”第 48、49 条）。本轮顺序：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0，29.4 留到以后。

### 33. 登记 `motion` 公共接口

- 来源：候选第 18 条；DazBlenderMCP 会话 2026-12-17 来信（它的第 51 项要在 Blender 端加 `apply_motion` 工具）。
- 范围：AGENTS.md “Sibling repositories”的公共接口里加上 `blender/dbb_bridge/motion.py` 的 `load_motion(context, path)` → `(armature, warnings)`、`match_bones(motion, figure)`（`retarget.bone_map` 的结果加 `driven`）、`mapping_of(motion, figure)`、`apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None)`（其余关键字参数不承诺）和报告键 `warnings`、`frames`、`first`、`last`、`bones`、`twist_bones`、`keys`、`in_place`、`seconds`（`rigify` 只在转到 Rigify 时有）、`figure_of(obj)`、`MotionError`；改完回信 DazBlenderMCP。不改代码。
- 验收：AGENTS.md ≤ 30000 字节；回信已发。
- 代价：以后改这些名字或返回结构要先告诉 DazBlenderMCP。
- 已完成（2026-12-17）：AGENTS.md 登记了上面的名字（20312 字节），同日回信 DazBlenderMCP 会话，并告诉它本轮的顺序和第 32 项要改 SPEC.md “Mailbox”。

### 34. DAZ Script 的重复

- 来源：候选第 17 条（26.2 只能在 DAZ 里验证、没合并的部分；清单在 `history.md` 26.2 一节）。
- 范围：
  1. `dbb_link.js` 用的 `asciiJson`、`folderOf`、`readText`、`writeText`、`PLUGIN_VERSION` 挪进新模块 `dbb_util.js`；`dbb_export.js` 照旧导出同名（DazBlenderMCP 调它的公开名字），`dbb_link.js` 不再载入 3542 行的 `dbb_export.js`（第 32 项的轮询也受益）。
  2. 26.2 留下的重复：`dbb_export.js` 相机和灯光的父对象、动画采样，`dbb_import.js` 的几个设置函数，`Send to Blender.dsa` 的 `shapesOn`；DAZ 一侧的测试里 G9 记录函数（合成 `tests/daz/g9_lib.js`）、三份 `waitFor`、三份 PNG 块遍历、`sliders_g9.dsa` 的 readJob/stepper/finish；`render_compare.dsa` 和 `iray_lib.js` 先查清为何各留一份。
  - 合并的函数不带状态（`require()` 一次运行里每个文件只载一次，模块级状态会变成共用）；“旧导出器”对照改为复制整个文件夹；安装器、发布包审计和 DAZ汉化 的字符串检查覆盖新文件。
- 验收：
  1. 受影响的实测在独立 DAZ 实例里重跑，结果与改前逐项相同；`node --check`、`cargo xtask check` 通过，测试数不减。
  2. 负向对照：去掉 `dbb_export.js` 时 `dbb_link.js` 仍能载入。
  3. 行数变化写进记录。
- 代价：几次独立 DAZ 实例的实测。排在第 32 项前。

### 35. 套用动作的脚步锁定（先测量）

- 来源：候选第 16 条；调研第 18 节（和 DAZ 相关的需求约 1 处，建议先测现在的滑步）。
- 35.0（本轮只做这一步）：生成已知脚印和着地帧的合成走路 BVH（Mixamo 命名，和第 27 项的合成测试放在一起），套到改了大小腿比例、髋宽、脚长的合成 G9、G8 上，量着地帧脚的水平位移和入地深度（Blender 5.2、5.3）。都 < 1 cm：记为结论，不再做；否则起草 35.1 请用户确认。
- 35.1（凭测量再定，草拟）：`apply_motion` 加 `foot_lock`（默认关，`in_place` 时跳过并提示）；脚踝、脚趾分开检测（高度 < 约 5 cm 且水平速度 < 约 15 cm/s，中值滤波，短于 3 帧的段丢掉），锁在该段平均位置（漂移超过 10 cm 不锁），前后约 0.15 s 平滑过渡，逐帧解析两段 IK（保持原膝盖平面）加防入地；不动髋，不留辅助骨骼和约束，不拉伸腿。计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
- 验收（35.0）：滑步和入地的数字写进记录；负向对照：故意不按髋高缩放时滑步变大。
- 代价：合成测试约一两百行。

### 36. 导入时无符号属性用 `'I'`

- 来源：调研第 18 节：Blender 的 `foreach_set`/`foreach_get` 只有格式字母与属性类型完全一致才整块复制，否则逐项（Blender #167412）；`importer.py` 给无符号的 `vertex_index`、`loop_start`、`material_index` 传 `array("i")`，`bake.py`、`hdshape.py`、`hair.py` 用 `np.int32` 接 `foreach_get`（Windows 上是 `'l'`）。
- 范围：改成与属性匹配的类型（`array("I")`、`np.uintc`/`np.intc`），结果不变。扩展本来就是 `bpy`，按全局约定属于小改动，照原语言改。29.2 的字节接口用同一张格式表。
- 验收：
  1. G9 性能测试（`tests/blender/check_perf_g9.py`）在 5.2、5.3 改前改后各测一次，导入结果逐项相同，用时写进记录；没变快就记下数字、撤回。
  2. 加一个按表核对各字段格式字母的测试；负向对照：写错一个字母时变红。
- 代价：小。
- 已完成（2026-12-17），没变快，按第 1 条撤回：
  - 先实测（`tests/blender/probe_buffer_formats.py`，5.2.6、5.3.1 结果相同）：无符号 INT 属性要 `'I'`，其他 INT 要 `'i'`，浮点要 `'f'`。`edges.vertices`、`loop_start` 用对的字母快 100–300 倍；`vertex_index`、`loop_total`、`material_index`、三角形的 `vertices` 走取值函数，也快约一倍；Windows 上 numpy 的 `int32` 是 `'l'`，任何属性都不对。
  - 做了一版：格式表 `buffers.FORMATS`，改了 `importer`、`bake`、`hdshape`、`hair`、`shading`。按表核对 RNA 类型的 Blender 测试两版都通过，`I`、`i`、`f` 各写错一个时变红；静态检查扫出改前的 15 处。六个合成测试通过，G9 导入结果与改前逐项相同。
  - G9 用时：改前、改后在空闲的机器上连着测（第一次测改后时 DazBlenderMCP 在渲染，CPU 满载，那组不算）。网格阶段 5.2 0.259 → 0.256 s，5.3 0.265 → 0.251 s；总时间 1.226 → 1.256 s、1.247 → 1.231 s，都在三次之间的波动以内。G9 包只有 3.6 万面、14.4 万角，按探针的速率只省 2–3 ms。
  - 代码已撤回，扩展与 `d5c8de4` 相同；保留探针和 `platform-facts.md` 里的数字。整套改动（含两个测试）存在本机的 `work/item36-buffers.patch`（`work/` 不进 git），29.2 的字节接口要用这张格式表时可以从这里取回。

### 第 37 项（2026-12-17 起草，草稿，待用户确认）

用户 2026-12-17 问“要不两个项目合并吧，感觉重合程度不低啊”，看过对话里的分析后选“起草合并规划”（“已答复”第 50 条）。下面是草稿：用户在对话里确认之前不按它推进，本轮顺序也不变；要一起回答的是文末“待答问题”第 1–6 条。DazBlenderMCP 的规划和规则由它的会话在确认后照着改（全局约定：不改兄弟仓库的文件）。

### 37. 并入 DazBlenderMCP（先合仓库，不合产品）

- 来源：用户 2026-12-17 的提议。两边的重合（2026-12-17 只读查过 `..\DazBlenderMCP`，main `2865755`，145 个提交，169 个文件）：
  - DAZ 插件两个（`dsp_DazBlenderBridge.dll`、`dsp_DazBlenderMCP.dll`），都用 DS6 SDK、都没签名。信箱核心是从这边拷过去的，两份信箱规范（这边 `format/SPEC.md`“Mailbox”，它的 `protocol/SPEC.md`）靠手工同步；两边现在各有一个 Rust 信箱库（这边 `daz/plugin/mailbox`，它的 `mailbox/` 和 `pyd/`）。
  - 安装程序两个，都是 Rust（`ferry-install.exe`，它的 `dbmcp.exe install`）。第 30 项解析代码完整性事件那部分，就是照它的 `installer.rs` 另写了一份。
  - 开发工具两套 xtask，`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run` 五个同名；它跑 Blender 测试还要回这边调 `cargo xtask blender-run`。
  - 它直接调这边几十个接口（AGENTS.md“Sibling repositories”里的清单），它的 59 个文件提到这边。每改一个接口都要发消息、等它改完（25.2 的验收 3 就在等），两边的 DAZ、Blender 实测还要互相暂停。
  - 依赖完全相同：`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1，edition 2024，`rust-version` 1.100。许可证都是 GPL-3.0-or-later 加同样的第 7 节例外（只是程序名不同），作者相同；两边都没有 Git remote，都没公开发布。
  - 不重合的：用户不同（Ferry 给手动互传的人，MCP 给用 AI 客户端的人）；MCP 自己的服务器（`rust/`）、Blender 扩展 `dazblender_mcp`、MCP 协议和客户端登记。
- 原来的裁决：DazBlenderMCP 的 AGENTS.md 2026-12-05 定“`DazBlenderMCP` 单独一个仓库，在 `..\DazBlenderBridge` 旁边”，同日两次确认它的 `protocol/SPEC.md`“各自一份，规则相同”。当时 MCP 还没开工；现在它依赖这边几十个接口，拷了信箱核心和安装程序的写法，两边都以 Rust 为主。本项改掉第一条；第二条留到 37.4 再定。
- 范围：只合仓库。两个产品、两个 DLL、两个 Blender 扩展、两个安装程序和发布包都不变，公开名 Ferry、扩展 id、`DBB_*` 和 `DBMCP_*` 变量、实例前缀 `Bx` 和 `Mc` 也不变；真实环境里装的东西不动，不重装。
- 做法：分四步，前三步各自单独提交、单独验收。
  - 37.0 准备（不改代码）：两边各自做完手上的一项并提交，包括它改用 25.2、29.2 的替代用法（2026-12-17 已发给它；它的 `test_bridge_lists_match` 现在还读已删的 `schema.py`，所以跳过）；之后 DazBlenderMCP 的会话不再改它的目录。两边在各自的 HEAD 上跑 `cargo xtask check`，记下测试数和跳过数做基线。只读核对真实环境里装的东西没有指向两个仓库目录的：`%LOCALAPPDATA%\Ferry\install.json`、`%USERPROFILE%\.dazblendermcp\server`、五个客户端的登记、两个 Blender 里的扩展。
  - 37.1 搬进来，保留历史：在 DazBlenderMCP 的临时克隆里（原目录不动）用一个提交把全部文件 `git mv` 到 `mcp/`，这边 `git fetch` 这个临时克隆，再 `git merge --allow-unrelated-histories`。它的提交都留在历史里，`git log --follow mcp/<文件>` 能追到旧路径，不用另装 `git filter-repo`。合并提交里 `mcp/` 的内容和它的 HEAD 逐字节相同，用树哈希核对（`git rev-parse <它的 HEAD>^{tree}` 等于 `git rev-parse HEAD:mcp`）。随后单独一个提交，只改搬家逼着改的地方：它按“仓库的上一级目录里的 `DazBlenderBridge`”找这边的地方（`tests/test_blender_ext.py` 的 `BRIDGE_REPO`，`xtask/src/accept/blender5.rs`、`daz5a.rs` 里传给 `DBMCP_BRIDGE_REPO` 的默认值；搬进 `mcp/` 后会指到不存在的 `DazBlenderBridge\DazBlenderBridge`）改成仓库根目录；根目录 `Cargo.toml` 加 `exclude = ["mcp"]`（开工时先在临时目录里试 cargo 认不认这样嵌套的工作区，不认就把 37.2 并进这一步）。`mcp/` 这一步先保留自己的 Cargo 工作区（在 `mcp/` 里运行 cargo）、AGENTS.md、规划、许可证例外和 CHANGELOG。
  - 37.2 一个工作区、一套 xtask：`mcp/` 的四个包并进根工作区，共用一个 `Cargo.lock` 和一个 target 目录。它的 `xtask` 包并进这边的 `xtask`，因为一个工作区里不能有两个同名的包。五个同名命令各合成一个，按产品区分；具体写法开工时定，例如 `cargo xtask check` 两边都跑、`build-daz-plugin --product ferry|mcp`。只有一边有的命令照搬。AGENTS.md 里“`pyo3` 只许 `crates/dbb-format-py` 用”改成也许 `mcp/pyd` 用。
  - 37.3 一份规则、一份规划：
    - 根目录只留一份 AGENTS.md。两边重复的部分（真实环境的安全规则、DAZ汉化、提交和语言约定）合成一份，长的移进 `docs/ai/agents/`。全局约定要求根 AGENTS.md ≤ 30,000 字节，Codex 还把根目录到当前目录的所有 AGENTS.md 合计限在 32 KiB；现在两份加起来约 44,400 字节（这边 21,851，它 22,568），所以 `mcp/AGENTS.md` 不能整份留着。
    - “DazBlenderMCP 直接调用这些”那段公开接口清单，改成仓库内部的约束，由 MCP 的测试守住。
    - 规划合成一份：MCP 的规划项保留原编号，加前缀写成“M41”“M43”，不重新编号，两边历史记录里的引用都还对得上；它的 `plan-history.md`（412 KB）原样移到 `docs/ai/agents/`。
    - 两边的人类裁决都留下，带原日期。
  - 37.4 不在本项里做，只列成候选，以后逐条起草、确认：
    - 一份信箱库和规范，反转 2026-12-05 的“各自一份”。它的 M43 要把 DAZ 插件的信箱核心换成 Rust，M43 开工前先定这条。
    - 安装程序共用代码，或一个安装程序装两个产品（少一个没签名的 exe）。
    - 一个 DAZ 插件（少一个没签名的 DLL；要重装真实环境）。
    - Blender 和 DAZ 侧去掉 MCP 检查 Ferry 版本的门槛（`BRIDGE_MIN`、`BRIDGE_LEAST` 等）：两边总是一起发布时用不着。
    - 一个发布包。
    - 小的重复：`sha256`、`days_from_civil` 等（它的 M41 列过一部分）。
- 对进行中工作的影响：这边 25.2 的验收 3（它改用 Rust 的替代用法，这边删旧脚本）在 37.1 之后变成同一个仓库里的一次改动。这边的第 31、34、29.3、32、35.0 项和它的 M52 → M41 → M43 → M44 → M53 都排在 37.3 之后；第 32 项改 SPEC.md“Mailbox”、M43 换信箱核心，届时都在一个仓库里改。
- 验收：
  1. 37.1：合并提交里 `mcp/` 的树和它的 HEAD 相同，`git log` 里有两边的全部提交。两边的 `cargo xtask check` 都通过，测试数和跳过数与 37.0 的基线相同；`mcp/` 里找不到按上一级目录找这边的写法。负向对照：只合并、不改路径时，它的 `test_bridge_lists_match` 跳过（“DazBlenderBridge is not next to this repository”），改了路径后照基线运行。
  2. 37.2：在根目录跑一次 `cargo xtask check` 就跑完两边的全部测试，测试数等于 37.0 两边之和；它的实测驱动（`cargo xtask accept ...`）照旧能启动，只跑一个轻量的，重的等用到时再跑。
  3. 37.3：根 AGENTS.md ≤ 30,000 字节，根目录到任一子目录的 AGENTS.md 合计 ≤ 32 KiB。两边的每条人类裁决和每个规划项在合并后的文件里都找得到，按日期和编号逐条核对，核对清单写进记录。
  4. 每一步都不碰真实环境。`..\DazBlenderMCP` 原目录保留到 37.3 验收之后，删不删由用户定：它的 `work/` 里有不进 git 的实测记录、真实环境的安装包和 DLL 备份。
- 代价：
  - 37.1 的合并提交很大（它的 169 个文件），但内容不变，靠树哈希核对。
  - 37.2 要改两套 xtask 的命令，以及文档里的用法；37.3 主要是改文档。
  - 合并期间两边都不能做别的改动。
  - 合并后每次 `cargo xtask check` 都跑两边的测试，比现在慢（这边 37 秒）。

## 候选（还没排进规划；2026-12-17 第二次整理）

每轮从这里和规划里待做的项选任务；选中的再起草范围和验收，用户在对话里确认后才排进规划。来源：`docs/安装与使用.md` 第 7 节的已知局限、`docs/调研-2026-12.md` 的需求统计（括号里是第 16 节 2025-09 至 12-16 按不同来源数的需求；12-17 核对没有新增）、各项记录里留下的问题。编号沿用，做完或排进规划的删去（2026-12-16 删去第 1、10、11、13、14 条和“发布”一行，分别做进或排进第 22–24、26、27 项；2026-12-17 新加第 15 条，同日删去第 5、9、15 条，排进第 32、31、30 项；同日第二次整理：第 27 项没实测的 Mixamo FBX 并进第 8 条，新加第 16–18 条，同日排成第 35、34、33 项删去）。

- 规划里待做，按本轮顺序（“已答复”第 49 条）：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0；之后 29.4。25.2、29.2 都要 DazBlenderMCP 改用法（见第 25 项的 25.2 一条），替代用法一次写成文字发给它的会话，它改好后再删旧的。第 16 项的发布步骤等用户要求（“已答复”第 38 条）。
- 功能：
  2. 灯光从 Blender 回 DAZ（19.3 只做相机；需求 0）。
  3. DAZ 自带衣服的网格平滑在 Blender 里近似：G9 Base Shirt 在一个大幅度姿势下 8038 个顶点里 49 个穿进身体超过 0.1 cm，DAZ 渲染里没有（约 5，多是旁及）。
  4. 色调映射更像 Iray：Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 现在不换算，视图变换不改（19.2 的偏离，“已答复”第 27 条；需求 0；vysokyj/orbis 的笔记有暗角和 Burn Highlights 的换算可参考，调研第 16 节）。
  6. 身材滑块的性能：全勾时导入 1.0 → 3.9 s，只动骨骼的动画 706–808 → 278–284 fps（1–2）。
  7. aniBlock、材质和灯光的动画（现在 aniBlock 要先在 DAZ 里烘成关键帧，材质和灯光动画不导出；约 4）。
  8. 用用户的真实文件核对：面捕录制的左右和头部轴向（9.3 只用合成数据，“已答复”第 13 条；需求 1）；Mixamo FBX 的比例和绑定姿势（第 27 项没有真实文件，FBX 读入记为没实测，“已答复”第 39 条）。都要用户提供文件，只读，不进仓库。
- 精修与简便化：（2026-12-17 第 12 条清理已做完；第 16、17、18 条同日排成第 35、34、33 项，“已答复”第 49 条；暂无别的。）
- Rust 重构候选（全局约定每轮列出；2026-12-17 第二次重列，行数是仓库里的总行数）：
  - 已排进规划（2026-12-16 用户选“R2→R4→R3 依次排进”，“已答复”第 36 条）：R1 安装器是第 22 项（已完成）；R2 开发工具是第 25 项（25.1 已完成，剩 `tools/build_blender_ext.py` 77 行，即 25.2）；R4 信箱是第 28 项（已完成）；R3 交换格式库是第 29 项（29.1 已完成），剩 `src/dbb_format` 7677 行（其中测试数据 `synth.py` 2181 行）、`tools/validate.py` 和 `tools/fake_ifacialmocap.py`（142 行），以及测它们的 `tests/test_*.py`（约 4770 行）。
  - R5（还没排）：DAZ 跑完后核对结果和造任务的 `tests/daz/*.py`（26 个，4314 行）；顶层的实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`、`_support.py`，7 个，1027 行）；`tests/test_*.py` 里不测 `dbb_format` 的 4 个（`test_build_blender_ext.py`、`test_live_scripts.py`、`test_real_daz.py`、`test_render_job.py`，334 行）。都不调宿主 API。2026-12-17 定第 29 项范围时用户确认不放进第 29 项（“已答复”第 46 条）：它们照旧经 Python 接口读包，第 29 项之后可以整块换。驱动和不读包的核对脚本不依赖 R3，也可以先换。29.1 起 `tests/daz/check_erc.py --negative` 停用（它靠替换 `formula` 的 Python 函数做负向对照，`formula` 换成 Rust 后替换不起作用，现在以 2 退出），换 `check_erc.py` 时恢复。
  - 引导：`packaging/install.cmd`、`uninstall.cmd`（26 行，只调 `ferry-install.exe`，供双击）。
  - 绝对用不了（要调宿主 API）：DAZ 端脚本 `daz/*.js`、`*.dsa`（6110 行，DAZ Script）；插件的其余部分（`DbbPlugin`、`DbbActions`，443 行，DS6 SDK 的 C++/Qt），以及 Rust 信箱库给它们用的 Qt 包装 `DbbMailbox.h`（162 行）和经它调 C 接口的 C++ 测试（146 行）；Blender 扩展 `blender/dbb_bridge`（10435 行，`bpy`）；在 Blender 里跑的测试（`tests/blender`，19850 行 Python）和在 DAZ 里跑的测试（`tests/` 下的 `.dsa`、`.js`，14769 行）。2026-12-17 上午那次列的数与这里的数法不同（同一提交 775c04f 上 DAZ 脚本按总行数是 6110 行，那次记 5799 行），不能直接比。
  - 已经是 Rust 的：`crates/`、`daz/plugin/mailbox`、`packaging/installer`、`xtask`。
- 已拒绝，不再每轮提：DAZ 4.24 支持（2026-12-04，“已答复”第 2 条）；DazScriptServer（12-05，第 8 条）；写 `.dhdm`（12-05，第 10 条）；DIM 包、extensions.blender.org（12-07，第 15 条）；代码签名、发布告（12-08，第 20 条；发布告是“暂不”）。代码签名那条拒绝时只关系到 DAZ 插件（安装器是第 22 项后来加的）；第 29 项起 Blender 侧整个受 Smart App Control 影响，用户 12-17 确认第 29 项时接受了这个代价（第 46 条），所以不重提，有新证据（例如用户反馈被拦）再议。

## 已答复（用户在对话里选择）

第 1–35 条和第 39、41、42、44、45 条（已完成各项的答复）2026-12-11、2026-12-16 和 2026-12-17 原样挪到 `docs/ai/agents/history.md` 的“已答复”一节，编号不变；这里留下与第 16 项和进行中的第 25、29–32 项有关的第 36–38、40、43、46、47 条。

36. 2026-12-16 这一轮（用户在对话里选择）：
   - 本轮任务：“第 22 项 Rust 安装器”“候选 1 Mixamo/BVH 套到 Genesis”“精修：候选 11、13”“Rust R2：开发工具换 Rust”，四项全选。范围和验收起草后经用户在对话里确认再排进规划。
   - Rust 重构候选排期：“R2→R4→R3 依次排进”。没选“排 R2、R4，R3 暂缓”和“都暂缓”。
   - 第 22 项的 CI：“本机编，CI 只在 ubuntu 检查”（对 Windows 目标 `cargo check`，跑与平台无关的单元测试）。没选“每月定时在 Windows runner 编并测”。
   - 第 22 项的测试：“改写成 Rust 等价测试”。没选“留作驱动 exe 的 Python 黑盒测试”。

37. 2026-12-16 对本轮草稿的答复（用户在对话里选择）：
   - 第 22、25、26、28、29 项草稿和顺序“确认，按草稿和顺序做”：25.1 → 22 → 26 → 27，25.2 等 DazBlenderMCP 改好再做，28、29 排在后面、开工前定范围；exe 叫 `ferry-install.exe`。没选“确认，但第 22 项先做”和“先只确认 25.1”。
   - Blender 5.2.6（12-15 发布，本机和 CI 都是 5.2.5）：“下官方安装包，我点 UAC，CI 一起改”，单独一次改动。没选“这轮不升”。本机的 5.2 是解压包装的（卸载记录里只有 5.3.1 的 MSI），所以用同一来源的官方 zip 照原样替换，旧文件夹改名留作备份（8f149db）。
38. 发布（2026-12-16，用户在对话里声明）：“在我要求发布之前，不考虑发布的事”。第 16 项的发布步骤不再排在推送日 2026-12-20，等用户要求时再做；各项的范围和验收里不再安排发布、版本号或发布说明，用发布包做的安装验收（如第 22 项验收 3）照旧。

40. 2026-12-17 这一轮（用户在对话里选择）：
   - 规划项：“26 IK 根因+重复审计”“27 Mixamo/BVH 套到 Genesis”“28 插件信箱换 Rust”“29 交换格式库换 Rust”，四项全选，按建议顺序 26 → 27 → 28 → 29。
   - 候选：“15 安装器诊断”“9 Geograft 形变联动”“5 不靠 DLL 的接收”，范围和验收起草后经用户在对话里确认再排进规划。没选“本轮不加候选”。
   - 清理（候选第 12 条）：“都删”。已删 `work/` 里的旧实测输出（27.95 GB → 0.57 GB），留下本轮要用的 `daz-runs/20261211-113019-Shape212`（26.1 的基线包 `pkg-v1`）、`daz-runs/20261216-223904-LinkG9`（`accept_release.py` 取的最新 G9 包）和 `real-install`（真实环境的安装记录）；`Blender 5.2.5-old` 经 UAC（用户点“是”）删掉。没选“这轮不清理”“只删 work 里的旧 run”。
   - 第 25 项验收 2 的措辞：“改成实测结果”（原待答问题第 1 条）。没选“保留原文，记为偏离”。

43. 候选第 15、9、5 条的草稿（2026-12-17，用户在对话里选择，原待答问题第 1 条）：“确认，排在 29 后面”。按对话里的草稿排成第 30 项（安装器诊断）、第 31 项（Geograft 形变跟随宿主）、第 32 项（不靠 DLL 的接收端）。没选“先不加”。

46. 第 29 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，没选“先不做”。确认的草稿写进第 29 项，包括：新加 PyO3 依赖（只用在 `crates/dbb-format-py`）；编好的模块直接放进扩展包、不用 wheel（对第 29 项原文的偏离）；`tests/daz/*.py` 和 7 个实测驱动不放进第 29 项（候选 R5）；分 29.1–29.4 四批。

47. 29.1 和旧版的差异（2026-12-17，用户在对话里选择）：“接受，记为局限”，没选“先逐条说明”。PNG 压缩出的字节不同、numpy 标量回来是 Python 数、灯光记录里的 NaN 和无穷大报 `ValueError`、格式不对的输入报的消息不同、私有辅助函数没了、`check_erc.py --negative` 停用（候选 R5 时恢复），都记为已知局限（`history.md` 29.1 一节）。

48. 2026-12-17 第二轮（用户在对话里选择，规划整理 9960da9 之后）：
   - 规划项：“25.2+29.2”“30 安装器诊断”“31 Geograft 跟随宿主”“32 不靠 DLL 的接收端”，四项全选。
   - 候选：“18 通知 MCP 第 27 项”“17 DAZ Script 重复审计”“16 脚步锁定”，三条全选；范围和验收起草后经用户在对话里确认再排进规划。没选“本轮不加候选”。
   - 调研：开工前先在 GitHub、X、论坛查（同第 36、40 条的做法），各项的结果补进 `docs/调研-2026-12.md` 第 18 节。

49. 第二轮调研之后（2026-12-17，用户在对话里选择）：
   - 顺序：“加做 29.3，排在 32 前”：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0，29.4 留到以后。第 32 项要改在场文件的进程号，碰到 29.3 才换的 `mailbox.py`，按全局约定先换；30、31 不碰 Python 部分，提到 29.3、29.4 之前，是对第 43 条“排在 29 后面”的偏离。没选“照原顺序做完整个 29”和“32 先做，在 Python 里改”。
   - 第 30 项的 DLL 核对：“和发布包里的 DLL 比”（同 `status`），不改安装记录格式；对第 30 项原文“哈希与安装记录是否一致”的偏离（`install.json` 只记路径）。没选“安装记录加 DLL 哈希”。
   - 第 31 项的做法：“按差值设”（先设宿主，再把移植物形变的原始值设成原始值 + 目标值 − 当前值；只有 auto-follow 时等于原文的设 0），对第 31 项原文做法 A 的偏离。没选“照规划设 0”。
   - 新草稿：“33 登记 motion 接口”“34 DAZ Script 重复审计”“35 脚步锁定（先测）”“36 导入无符号缓冲”，四条全选，按对话里的草稿排成第 33–36 项。

50. 合并两个项目（2026-12-17，第 30 项提交之后）：用户问“要不两个项目合并吧，感觉重合程度不低啊”；对话里的建议是先合仓库、不合产品，分两步；用户选“起草合并规划”，草稿是第 37 项，待确认。

## 待答问题

第 37 项（并入 DazBlenderMCP）的草稿，确认时一起回答：

1. 目录：MCP 搬进 `mcp/`，Ferry 留在根目录（推荐：这边的路径、AGENTS.md 里的接口、测试和真实环境的安装记录都不用改）；还是两边都进子目录（`ferry/`、`mcp/`），根目录只放共用的东西。
2. 名字：仓库文件夹仍叫 `DazBlenderBridge`，两个产品名 Ferry 和 DazBlenderMCP 不变（推荐）；还是改名。
3. 会话：合并后由一个会话负责整个仓库（推荐：不再互相暂停、发消息）；还是两个会话按区域在同一个仓库里做（要另定谁改哪些文件，同一时间只有一个能跑 DAZ 或 Blender）。
4. 时机：确认后就开始，这边没有进行中的改动（第 31 项还没动），等它做完手上的一项，37.0–37.3 连着做完，再继续两边的规划（推荐）；还是等两边本轮都做完再合。
5. 规划编号：MCP 的项保留原号、加“M”前缀（推荐）；还是统一重新编号。
6. 原 `..\DazBlenderMCP` 目录：37.3 验收后再问删不删，在那之前原样留着（推荐）；还是一直留着。

第 1–3、5、6 条（2026-12-11 之前）已答（“已答复”第 20、24、29 条），原第 4 条改为第 1 条；同日新加的第 2–4 条（21.2、第 23–24 项的草稿和验收方式）已答（“已答复”第 34 条），删去。2026-12-16：原第 1 条（第 22 项草稿）、新加的“R2–R4 怎么排”和“第 25–29 项草稿”已答（“已答复”第 36、37 条），删去；第 1 条换成第 27 项，同日已答（第 39 条），删去。2026-12-17：新加的第 1 条（第 25 项验收 2 的措辞）已答（第 40 条），删去；同日新加的第 1 条（26.1 的反向弯曲）已答（第 42 条），删去，原第 2 条改为第 1 条；它（候选第 15、9、5 条的草稿）同日已答（第 43 条），删去。
