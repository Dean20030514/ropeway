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
- 第 1–24 项、25.1、26.1、26.2、27、28 和 29.1 都已完成，提交号见下面各规划项；还没做的是第 16 项的发布步骤（等用户要求）、25.2（等 DazBlenderMCP 不再调 `build_blender_ext.py`）、第 29 项的 29.2–29.4（2026-12-16 起草，同日确认；2026-12-17 测量后定了范围和四批，29.1 同日完成，下一步是 29.2）和第 30–32 项（2026-12-17 起草，同日确认）。2026-12-16 另把 Blender 5.2 从 5.2.5 升到 5.2.6（本机和 CI，“已答复”第 37 条）。各项的范围、做法和验收原文、完成记录（验收数字、偏离、已知局限）和对应的“已答复”在 `docs/ai/agents/history.md`（第 13.1 项起，2026-12-07、12-10、12-11、12-16、12-17 五次挪过去）；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
- 依赖（2026-12-17 查）：`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1（第 29 项起，只用在 `crates/dbb-format-py`）都是 crates.io 上的最新稳定版；Rust 1.100.1（`rustup check` 最新）、Python 3.15.3。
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
- 剩下（不在验收内；用户要求发布时再做，“已答复”第 38 条；当天须是推送日，每步经用户确认）：建 GitHub 仓库 `ferry-3d`（不可变发布由用户在仓库设置里打开）；推送 main（提交已是 GitHub noreply 地址）和两个标签：`v0.3.0` 打在第 17 项第一处代码改动之前的提交 a12ed97，`v0.4.0` 打在发布提交 e410500（之后的提交只改文档）；各建草稿 Release（`gh release create --draft --verify-tag`）传发布包，核对附件名和摘要，先发布 v0.3.0（`--latest=false`）再发布 v0.4.0（`--latest`），用 `gh api repos/<owner>/ferry-3d/releases/latest` 核对；看第一次 CI 运行。不可变发布下标签不能重用，附件错了只能出新版本。原定 2026-12-10，用户当天选了先做第 19.3、20、21.0 项，改到 2026-12-20（“已答复”第 28 条），2026-12-16 又改为等用户要求（第 38 条）；改成两个版本是第 24 项定的（原文在 `history.md`）。到时若已有更新的版本，发哪几个版本再问。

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

用户 2026-12-16 在对话里选了本轮四项（“已答复”第 36 条），同日确认第 22、25、26、28、29 项的草稿和下面的顺序（“已答复”第 37 条）：第 22 项 Rust 安装器、候选第 1 条 Mixamo/BVH、候选第 11、13 条精修、Rust 候选 R2；Rust 候选按 R2 → R4 → R3 排进规划。调研见 `docs/调研-2026-12.md` 第 16 节。建议顺序：25.1 → 22 → 26 → 27，25.2 等 DazBlenderMCP 改好再做，28、29 排在之后。和原规划的出入：第 22 项原排在第 21 项之后，现在挪到 25.1 之后，因为全局约定“新功能落在还没替换的部分时先替换那部分”，第 22 项要在 `build_release.py` 里加编 exe 的步骤，而它属于 R2；26 在 27 前，因为套上的动画要经 10.4 的转换到 Rigify，IK 那 3 cm 的根因先查清。各项改动单独提交，替换（25、28、29）不和功能改动混在一起。交换格式这轮预计不变；变的话按 SPEC.md “Versions” 另问。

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

### 26. 精修：Rigify IK 偏差的根因、重复审计

- 26.1 原候选第 13 条：查 10.4 的转换在随机 IK 动画上差约 3 cm 的根因。基线：`tests/blender/apply_shape_g9.py`（G9 `pkg-v1`，随机 Rigify 动画烘到 DAZ 骨骼、重建、转回）在 IK 状态下 l_upperarm 第 6 帧关节差 3.03 cm，FK 0.0027 cm；10.4 实测用的 DAZ 原生动画在 IK 下 ≤ 0.01 cm；没修过（“已答复”第 35 条）。先用合成人物（`test_shape_rigify_synth.py` 那种）在无头 Blender 里复现，再按调研列出的机制逐个对照（第 16 节）。查到后能修就修，修不了记为已知局限，写明数字和原因。修了的验收：随机 IK 动画下 IK 状态的关节与 DAZ 骨骼 ≤ 0.01 cm（10.4 实测 DAZ 原生动画的口径），做不到的部分写明原因；撤掉修复时变红；10.4、21.2b 的合成验收照旧通过。
- 26.1 根因已查清并修好（2026-12-17）：`_align_ik` 先设第一个 IK 控制器、后放主控制器，第一个控制器从前面帧的关键帧留下的目标位置起步；改成先放主控制器。新验收 `tests/blender/test_rigify_ik_synth.py` 在 5.2.6、5.3.1 通过，撤掉修复时变红；G9 基线的 IK 从 3.03 cm 降到 0.0136 cm（弯曲的肢体 0.0043 cm）。数字、已知局限和试过没保留的做法在 `history.md`。10.4 的 G9 验收（重新导出 10.1 的动画）照旧通过。21.2 的 `rigify_ik_fk` 改按 26.1 的限值判（2026-12-17 偏离，用户批准，见“已答复”第 41 条）。往静止弯曲反方向弯的肢体可能卡在伸直处，用户选择接受，记为已知局限（“已答复”第 42 条）。26.1 完成。
- 26.2 原候选第 11 条：第 17–21 项新加的代码和测试做一次重复审计（13.2 之后测试约 3.9 万行；2026-12-16 是 4.0 万行：Python 2.64 万，其中在 Blender 里跑的 1.61 万，DAZ Script 1.39 万）：重复的辅助函数（载入 G9 包、顶点和骨骼比对、随机身材和姿势、找 run 目录）、死代码、只用一次的抽象，合并进现有的共享模块（`tests/_support.py`、`tests/blender/_ext.py` 等）。不改行为：`check` 和受影响的合成测试在 5.2、5.3 照旧通过，测试数不减（合并掉的写明）；行数变化写进记录；只改到实机验收脚本的共用部分时跑它们的合成部分，实机部分写明没重跑。
- 26.2 已完成（2026-12-17）。
  - 改动：
    - Rigify 的测量、体型人物的随机身材和姿势、`.f32` 写出、穿插比例、JSON 读取和 `carried` 都合并进共享模块：`tests/blender/_checks.py`、`tests/_support.py`、`synth.py`。
    - 产品代码里相机和灯光的挂父对象、聚光灯衰减节点、动画曲线查找合并，行为不变。
    - 删掉了 `sliders.shape_ids` 等死代码。
  - 结果：测试数不变，合计 +500/−679 行。`check` 和受影响的 15 个合成测试在 5.2.6、5.3.1 通过；21.2、10.4 的 Blender 一侧在实机数据上重跑，结果和合并前逐项相同。
  - 没合并的：会改行为的几处，和只能在 DAZ 里验证的 DAZ Script 重复。清单和原因见 `history.md`。
  - 另外发现：10.1 的 `check_anim_g9.py` 从 18.2 起 `static_as_before` 一项失败（8 位颜色换算改了），原来就有，不属于本项。同日用户同意另行修好：这项也放过 18.2 改过的颜色，并加了负向对照，见 `history.md`。

### 27. Mixamo、BVH 动画套到 Genesis

- 2026-12-16 用户在对话里确认草稿，不加脚步锁定；骨骼名表和名字规整先用 Python 写在扩展里，第 29 项时一起换成 Rust（记为偏离）；没有用户的 Mixamo 文件，FBX 读入只按调研处理、记为没实测（“已答复”第 39 条）。
- 2026-12-17 用户在对话里批准两处偏离（“已答复”第 44 条），下面“做法”里的校准一条已按此改写：
  - 不建辅助骨骼和复制旋转约束，也不用 visual keying 烘焙，改为逐帧直接算同一个公式后打关键帧。原因：公式相同，结果也相同；不会留下辅助骨骼或约束；更快；源文件朝向不同时在公式里转一下即可，不用改源骨架物体。实测：Blender 导出的 BVH 是 Z 轴朝上，Mixamo、CMU 的是 Y 轴朝上。
  - 参考姿势：不固定摆成 T，改为把目标的上臂和大腿转到源文件静止姿势里对应骨骼的方向（关节到下一个关节）。源是 T 姿势时就是 T。原因：Genesis 自己导出的 A 姿势 BVH 只有这样才能套回自己 ≤ 0.01°。

- 来源：候选第 1 条；2025-09 以来论坛约 15 处、GitHub 3 处需求，是候选里最多的（`docs/调研-2026-12.md` 第 16 节）。
- 目标：在 Blender 里把 Mixamo（FBX 或 BVH）和常见 BVH（CMU、DAZ 风格命名）的动画套到 Ferry 导入的 Genesis 9、8、3 上（含手指），烘成 DAZ 骨骼上的关键帧，再用现有的 Blender → DAZ 动画导出（10.2）发回 DAZ；人物有 Ferry 的 Rigify 控制骨架时，用 10.4 的转换放到控制器上（第 26.1 项先查清 IK 的偏差）。
- 做法（照 Diffeomorphic retarget_bvh 的校准办法，用 Blender 自己的导入器读文件；原写“用约束和烘焙实现”，2026-12-17 改为直接算，见上）：
  - 读入用 Blender 自带的导入器（BVH `import_anim.bvh`；FBX 用 5.x 默认的 `wm.fbx_import`，Mixamo 文件的比例和绑定姿势不对时再试旧导入器），不自己解析文件。
  - 认骨骼：骨骼名表（Mixamo，含 `mixamorig`、`mixamorigN:` 和无前缀；CMU；DAZ 风格 BVH；Genesis 9、8、3 本身），按名字自动认；认不出的列在面板里，可手动指定。
  - 校准（2026-12-17 改写，见上）：
    - 先把源转到和目标同样的朝上、朝前方向。
    - 参考姿势：目标的上臂、大腿转到源文件静止姿势里对应骨骼的方向，其余骨骼保持静止姿势。
    - 每帧：目标骨骼的世界旋转 = 源骨骼相对静止姿势的世界旋转 × 目标骨骼在参考姿势下的世界旋转，换成 DAZ 骨骼的局部值打关键帧。
    - 髋部另外跟位置，位移按两边髋高的比缩放。
    - 一次撤销能撤回。
  - Genesis 8、3 的 Bend/Twist：绕骨骼轴的转动放到 `*Twist` 骨骼上（照 Diffeomorphic 的 `FixGenesis38`）；Genesis 9 的扭转骨骼由 DAZ 的公式驱动，不直接写。
  - 手指：Mixamo 和 Genesis 都是 3 节，拇指单独校准（2026-12-17：按“已答复”第 44 条的参考姿势，拇指和上臂、大腿以外的骨骼一样保持静止姿势，不再单独校准；合成验收里拇指同样 ≤ 0.01°）。根运动：保留，或“原地”（去掉水平位移）。
  - Mixamo 没带蒙皮下载的文件没有绑定姿势（静止姿势就是文件里的姿势）：认出时提示改用带蒙皮的下载。
- 不做：脚步锁定和接触修正（toyxyz 那种，以后另议）；面部动画；自己写 BVH 或 FBX 的解析；测试和仓库里放 Mixamo 或 CMU 的文件（只用测试自己生成的数据）。
- 验收：
  1. 合成（5.2、5.3）：测试自己生成 Mixamo 命名、T 姿势、比例接近 Genesis 的源骨架和随机动画（含手指），写成 BVH 再用 Blender 导入，套到合成 Genesis 人物上：每帧每根对应骨骼的世界朝向与按同一校准公式独立算出的参考差 ≤ 0.01°，髋部位移按髋高比缩放（≤ 1e-4 cm）；A 姿势目标上手臂的世界方向与源相同；G8 那种 Bend/Twist 骨骼的扭转只在 `*Twist` 上；同一骨架套回自己（Genesis → BVH → Genesis）每根骨骼 ≤ 0.01°。负向对照：不校准、不缩放、不拆扭转各自变红。
  2. 实测（独立 DAZ 实例，5.2、5.3）：G9 和 G8 Female 从 DAZ 发过来，套上合成的 Mixamo 命名 BVH 和 Blender 从 G9 自身动画导出的 BVH，回传 DAZ：每帧骨骼头与 Blender ≤ 0.001 cm（10.2 的口径）；有 Rigify 时转到控制器后 FK ≤ 0.001 cm（10.4 的口径）。没有真实的 Mixamo 文件：FBX 的读入（比例、绑定姿势）记为没实测。
  3. 套用的用时（30 秒、30 fps 的动画）写进记录。
- 和全局约定的出入（用户批准，“已答复”第 39 条）：除了调 Blender 的部分，不依赖宿主的只有骨骼名表和名字规整（估计几十行），按全局约定应用 Rust；但扩展里要用 Rust，先得有第 29 项的 wheel（按平台编译，SAC 也拦未签名的 `.pyd`）。所以先用 Python 写在扩展里，第 29 项时一起换成 Rust。
- 27 已完成（2026-12-17）：
  - 验收 1：合成验收在 5.2.6、5.3.1 通过，最多 1.4e-4°、髋部 7.5e-5 cm，负向对照都变红。
  - 验收 2：G9 和 G8 Female 在 DAZ 里每帧与 Blender 最多差 0.0004 cm，Rigify 的 FK 8.6e-5 cm。FBX 记为没实测。
  - 验收 3：30 秒、30 fps 的动作套到 G9 用 0.56–0.63 s。
  - 实测中修了两处：
    - 导入器建的驱动有依赖环（G8 跖骨晚一帧）；
    - 套用后要逐帧修正，因为 DAZ 的公式在关键帧之后还会改姿势（G9 眼睛的常量 3°、G8 跖骨）。
  - 数字、已知局限和改动在 `history.md`。

### 28. 插件信箱改用 Rust（R4，范围开工前定）

- 范围：`daz/plugin/src/DbbMailbox.*`（259 行，只用 Qt 做文件读写和 JSON，不调 DS6 SDK）改成 Rust 静态库，经 C ABI 链进 DLL；监视、菜单和 DAZ 主线程那部分（DS6 SDK）留在 C++。开工前定：用 `cxx` 还是纯 `extern "C"`，CMake 怎样调 cargo（Corrosion 或自定义命令），CRT 和 panic 处理（Rust 的 panic 越过 `extern "C"` 会直接让 DAZ 退出，要 `catch_unwind`）。DazBlenderMCP 的 C++ 副本 `DbmcpMailbox.*` 怎样跟，写成文字问它的会话。调研的看法是这部分收益小（DLL 构建多一套 Rust，逻辑只有约 200 行），排期按用户的选择不变。
- 2026-12-17 DazBlenderMCP 会话来信：它的第 43 项（`DbmcpMailbox` 改 Rust 静态库）是同一件事，代码仍各自一份；谁先开工，就把定下的做法（C 接口、CMake 调 cargo、CRT、`catch_unwind`）告诉对方。
- 2026-12-17 定范围（用户在对话里确认草稿，“已答复”第 45 条；做法照 DazBlenderMCP 调研第二十四、二十五节和本项目调研第 16 节）：
  - 范围：删掉 `DbbMailbox.cpp`（199 行）和 C++ 测试 `DbbMailboxTest.cpp`（200 行）的现有内容，换成 Rust crate `daz/plugin/mailbox`（`dbb-mailbox`，静态库，加进 Cargo 工作区）。`DbbMailbox.h` 留成很薄的 C++ 包装（QString 与 UTF-8 互转后调 C 接口），`DbbPlugin.cpp` 基本不动；定时器、菜单、DAZ 主线程那部分照旧是 C++。行为不变：信箱格式 0.2、在场文件、认领标记、回复都和现在一样，SPEC.md “Mailbox” 只改参考实现的列表。纯替换，不夹带功能改动。
  - 做法：
    1. 纯 `extern "C"`，不用 `cxx`：十来个函数，传 UTF-8 指针加长度，Rust 分配的字符串由 Rust 的函数释放。
    2. 只用 Rust 标准库：认领标记用 `create_new`（Windows 上即 `CREATE_NEW`），JSON 只写不读、自己写；DLL 里不加第三方 crate。
    3. CMake 用 `add_custom_command`/`add_custom_target` 调 `cargo build --release`，不加 Corrosion；系统库清单配置时用 `rustc --print native-static-libs` 取，去掉 `msvcrt`，运行库交给 C++ 目标（`/MD`，不开 `+crt-static`）；不加 `/WHOLEARCHIVE`，一个 DLL 只链这一个 Rust 静态库。
    4. 每个导出函数包 `catch_unwind`，出错返回错误码和消息（没接住的 panic 越过 `extern "C"` 会直接结束 DAZ）。
  - 测试：C++ 测试的用例改写成 Rust 测试（随 `cargo xtask check` 跑）；另留一个很小的 C++ 测试，经头文件把每个 C 函数调一次（含中文路径）；给 Python 校验器的样本由它经 C 接口调 Rust 库写出。`build-daz-plugin` 先编 Rust 库再编 DLL。
  - 验收：
    1. `cargo xtask check` 全过；负向对照：认领改成非独占时并发认领的测试变红，去掉 `catch_unwind` 时会 panic 的测试让测试进程中止，在场文件改坏一个字段时 Python 校验器报错。
    2. `cargo xtask build-daz-plugin` 编出 DLL 并过 C++ 测试，导出函数不变；记下 DLL 大小和导入表的变化（只能多出系统 DLL，不能有调试版运行库）。
    3. 实测（独立 DAZ 实例）：新 DLL 按常设同意复制进 `plugins`（用户点 UAC），复制前后都先给 DazBlenderMCP 会话发消息、等它的 DAZ 测试跑完；`tests/link_g9.py --plugin`、`--quick --plugin`、`quick_action.dsa {"plugin": true}` 通过（在场文件、认领、回复、关掉 DAZ 时删掉在场文件）。
    4. 旧实现删干净：`git grep` 不再有旧文件名（`history.md` 除外），AGENTS.md、SPEC.md、`acceptance-commands.md` 跟着改。
  - 验收后真实 `plugins` 里装回 0.4.0 的 DLL（SHA256 29DED2AC…，与 `%LOCALAPPDATA%\Ferry\install.json` 对得上）。
  - 定下的做法写成文字发给 DazBlenderMCP 会话（只发消息，不改它的文件）。
- 28 已完成（2026-12-17），没有偏离：
  - 验收 1：`cargo xtask check` 通过，三个负向对照都变红。
  - 验收 2：DLL 编出、C++ 测试通过，导出不变；DLL 从 108,032 字节变成 325,632 字节，导入只多了 3 个系统 DLL，没有调试版运行库。
  - 验收 3：三条实测在独立实例里通过，之后装回了 0.4.0 的 DLL（哈希核对相同），前后都告诉了 DazBlenderMCP。
  - 验收 4：旧的 `DbbMailbox.cpp` 已删，文档跟着改了。
  - 遗留：`THIRD-PARTY-NOTICES.md` 只写了安装程序编进 Rust 标准库，插件 DLL 现在也编进了，下次做发布时补一句（草稿定的是这次不动）。
  - 数字、改动和已知局限在 `history.md`。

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
  - DazBlenderMCP：其余名字不变；从 29.1 起它从本仓库 `src` 导入时要先编好模块；29.2 它用正则读的版本号那行换位置，`tools/validate.py` 换成 `cargo xtask validate`；29.4 `synth` 的几个函数换成 `cargo xtask synth`。每处删除前先把替代用法写成文字发给它的会话，等它改好再删。
- 29.1 已完成（2026-12-17，本地三个提交 7262f13、f788062 和这条记录所在的提交：按全局规则每次交付的生产代码不超过约 4000 行，按模块拆开，每个提交删掉它替换的旧 Python 和旧测试）：
  - 验收 1：`cargo xtask check` 通过（Rust 测试 209 个，Python 测试 278 个，三个 Python 各跑一遍）；`tests/blender` 的 39 个合成测试在 5.2.6、5.3.1 全过；`tools/build_blender_ext.py --zip` 构建的 zip 用 Blender 自己的安装操作装进临时配置（`tests/blender/check_ext_zip.py`，以后每批照跑），5.2、5.3 都能启用，模块从扩展目录载入；负向对照：去掉 `sys.modules` 注册时 `tests/test_core.py` 两个测试变红，坏掉的模块让扩展拒绝启用并说明原因（`tests/blender/test_core_load.py`）。Linux 还没验证：没有 Git remote，CI 一次也没跑过。
  - 做法第 2 条的“5.2 要在 29.1 实测”：Blender 5.2.6 上扩展目录直接带 `.pyd` 能装、能启用、能载入，和 5.3 一样。
  - 没有偏离规划。实现中定的：`cargo xtask check` 先编模块再跑 `cargo test`（xtask 有个测试经 `dbb_format.schema` 校验信箱样本，全新检出时还没有模块，旧模块又会过时）；`tests/blender/_ext.py` 每个 Blender 进程只组装一次扩展（Windows 锁着已载入的 `.pyd`，第二次组装删不掉它，7 个合成测试因此报 `PermissionError`）。
  - 和旧版的差异（旧的 Python 测试和差分对照都过了，差异在它们没覆盖的地方，列在 `history.md`；用户接受记为已知局限，“已答复”第 47 条）：PNG 解码出的像素相同、压缩出的字节不同；numpy 标量回来是 Python 数；灯光记录里的 NaN 和无穷大报 `ValueError`；格式不对的输入报的消息不同；私有辅助函数没了；`check_erc.py --negative` 停用（候选 R5）。
  - 数字、改动和已知局限在 `history.md`。

### 第 30–32 项（2026-12-17 起草，同日确认）

用户 2026-12-17 在对话里选了候选第 15、9、5 条（“已答复”第 40 条），同日确认对话里的草稿，排在第 29 项之后，按第 30、31、32 项的顺序做（“已答复”第 43 条）。调研见 `docs/调研-2026-12.md` 第 17 节。交换格式预计不变；第 32 项要改 SPEC.md “Mailbox”，开工前先问 DazBlenderMCP。

### 30. 安装器诊断

- 来源：候选第 15 条（桥的安装和版本问题论坛约 15、GitHub 约 5）。
- 范围：`ferry-install`（Rust，第 22 项）加只读的 `diagnose` 子命令：`plugins` 里有没有 DLL、哈希与安装记录是否一致；DAZ 的 `log.txt` 里插件是载入成功还是失败；Smart App Control 的状态（`VerifiedAndReputablePolicyState`），以及 CodeIntegrity 事件 3077 里有没有我们的 DLL；脚本是否在 DAZ 的第一个内容目录；每个 Blender 5.2+ 是否装上并启用了扩展。输出中文结论和下一步建议，什么都不改。思路参照 daz-script-server PR #91 的 `verify.py`（AGPL，只借思路），DazBlenderMCP `installer.rs` 里能用的函数照它的写法另写一份。顺带在真实的 `plugins` 文件夹里核对第 22 项留下的问题（DAZ 在 UAC 提示期间启动时）。
- 验收：
  1. 每一项检查在临时目录重定向下（同第 22 项的 `--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`）各有正常、缺失、被拦三种情形的单元测试（`cargo test`）；负向对照：把每项判断改坏一处，测试变红。
  2. 在真实环境只读跑一次（每次先问），结论写进记录。
- 代价：约 300–500 行 Rust；SAC 在本机关着，“被拦”只能用伪造的事件日志测，记为没实测。

### 31. Geograft 形变跟随宿主

- 来源：候选第 9 条（第 8 项的已知局限；论坛、GitHub 各 4）。
- 范围：做法 A。`dbb_import.js`（DAZ Script，调 DAZ 的接口）载入时，移植物上的形变若 `getFollowProperty()` 指向宿主的同名形变，就把移植物自己的值设成 0，由 DAZ 的 auto-follow 跟随宿主；其余照旧，不改交换格式。原因（调研第 17 节）：auto-follow 是加法，现在载入器把移植物自己的值也设成包里的值，值 0.5 时可能叠成双倍。
- 验收：
  1. 独立 DAZ 实例里宿主的值取 1、0.5、0.25、0，移植物的跟随值等于宿主的值（不叠加）；存进临时内容目录再载入，结果相同。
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

## 候选（还没排进规划；2026-12-17 整理）

每轮从这里和规划里待做的项选任务；选中的再起草范围和验收，用户在对话里确认后才排进规划。来源：`docs/安装与使用.md` 第 7 节的已知局限、`docs/调研-2026-12.md` 的需求统计（括号里是第 16 节 2025-09 至 12-16 按不同来源数的需求；12-17 核对没有新增）、各项记录里留下的问题。编号沿用，做完或排进规划的删去（2026-12-16 删去第 1、10、11、13、14 条和“发布”一行，分别做进或排进第 22–24、26、27 项；2026-12-17 新加第 15 条，同日删去第 5、9、15 条，排进第 32、31、30 项）。

- 规划里待做，按建议顺序：29 交换格式库换 Rust（29.1 → 29.4）→ 30 安装器诊断 → 31 Geograft 形变跟随宿主 → 32 不靠 DLL 的接收端（26.1、26.2、27、28 已完成）。25.2 等 DazBlenderMCP：它 12-16 的规划（它的第 36 项）仍写“Ferry 的 `build_blender_ext.assemble()` 照旧经 Python 调”，它有 13 个测试文件引用这个脚本，替代用法还没发给它的会话。第 16 项的发布步骤等用户要求（“已答复”第 38 条）。
- 功能：
  2. 灯光从 Blender 回 DAZ（19.3 只做相机；需求 0）。
  3. DAZ 自带衣服的网格平滑在 Blender 里近似：G9 Base Shirt 在一个大幅度姿势下 8038 个顶点里 49 个穿进身体超过 0.1 cm，DAZ 渲染里没有（约 5，多是旁及）。
  4. 色调映射更像 Iray：Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 现在不换算，视图变换不改（19.2 的偏离，“已答复”第 27 条；需求 0；vysokyj/orbis 的笔记有暗角和 Burn Highlights 的换算可参考，调研第 16 节）。
  6. 身材滑块的性能：全勾时导入 1.0 → 3.9 s，只动骨骼的动画 706–808 → 278–284 fps（1–2）。
  7. aniBlock、材质和灯光的动画（现在 aniBlock 要先在 DAZ 里烘成关键帧，材质和灯光动画不导出；约 4）。
  8. 面捕用真实录制核对左右和头部轴向（9.3 只用合成数据，“已答复”第 13 条；1；要用户提供真实录制）。
- 精修与简便化：（2026-12-17 第 12 条清理 `work/` 和 Blender 5.2.5 备份已做完，见“已答复”第 40 条；暂无别的。）
- Rust 重构候选（全局约定每轮列出；2026-12-17 重列，行数是仓库里的行数）：
  - 已排进规划（2026-12-16 用户选“R2→R4→R3 依次排进”，“已答复”第 36 条）：R1 安装器是第 22 项（已完成）；R2 开发工具是第 25 项（25.1 已完成，剩 `tools/build_blender_ext.py` 53 行，即 25.2）；R4 信箱 `DbbMailbox.*`（259 行 C++，另有测试 `DbbMailboxTest.cpp` 200 行）是第 28 项（已完成，2026-12-17）；R3 交换格式库 `src/dbb_format`（9487 行，其中测试数据 `synth.py` 2181 行）连同 `tools/validate.py`、`tools/fake_ifacialmocap.py`（142 行）和测它们的 `tests/test_*.py` 是第 29 项（2026-12-17 定范围）。
  - R5（还没排）：DAZ 跑完后核对结果和造任务的 `tests/daz/*.py`（25 个，3765 行，其中 17 个引用 `dbb_format`）；顶层的实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`、`_support.py`，7 个，892 行）；`tests/test_*.py` 里不测 `dbb_format` 的 4 个（`test_build_blender_ext.py`、`test_live_scripts.py`、`test_real_daz.py`、`test_render_job.py`，327 行）。都不调宿主 API。2026-12-17 定第 29 项范围时用户确认不放进第 29 项（“已答复”第 46 条）：它们照旧经 Python 接口读包，第 29 项之后可以整块换。驱动和不读包的核对脚本不依赖 R3，也可以先换。29.1 起 `tests/daz/check_erc.py --negative` 停用（它靠替换 `formula` 的 Python 函数做负向对照，`formula` 换成 Rust 后替换不起作用，现在以 2 退出），换 `check_erc.py` 时恢复。
  - 引导：`packaging/install.cmd`、`uninstall.cmd`（24 行，只调 `ferry-install.exe`，供双击）。
  - 绝对用不了（要调宿主 API）：DAZ 端脚本 `daz/*.js`、`*.dsa`（5799 行，DAZ Script）；插件的其余部分（`DbbPlugin`、`DbbActions`，389 行，DS6 SDK 的 C++/Qt），以及 Rust 信箱库给它们用的 Qt 包装 `DbbMailbox.h`（162 行）和经它调 C 接口的 C++ 测试（146 行）；Blender 扩展 `blender/dbb_bridge`（8449 行，`bpy`）；在 Blender 里跑的测试（`tests/blender`，16065 行 Python）和在 DAZ 里跑的测试（`tests/` 下的 `.dsa`、`.js`，14151 行）。
- 已拒绝，不再每轮提：DAZ 4.24 支持（2026-12-04，“已答复”第 2 条）；DazScriptServer（12-05，第 8 条）；写 `.dhdm`（12-05，第 10 条）；DIM 包、extensions.blender.org（12-07，第 15 条）；代码签名、发布告（12-08，第 20 条；发布告是“暂不”）。

## 已答复（用户在对话里选择）

第 1–35 条（已完成各项的答复）2026-12-11、2026-12-16 和 2026-12-17 原样挪到 `docs/ai/agents/history.md` 的“已答复”一节，编号不变；这里留下与第 16 项和进行中的第 25–32 项有关的第 36–46 条。

36. 2026-12-16 这一轮（用户在对话里选择）：
   - 本轮任务：“第 22 项 Rust 安装器”“候选 1 Mixamo/BVH 套到 Genesis”“精修：候选 11、13”“Rust R2：开发工具换 Rust”，四项全选。范围和验收起草后经用户在对话里确认再排进规划。
   - Rust 重构候选排期：“R2→R4→R3 依次排进”。没选“排 R2、R4，R3 暂缓”和“都暂缓”。
   - 第 22 项的 CI：“本机编，CI 只在 ubuntu 检查”（对 Windows 目标 `cargo check`，跑与平台无关的单元测试）。没选“每月定时在 Windows runner 编并测”。
   - 第 22 项的测试：“改写成 Rust 等价测试”。没选“留作驱动 exe 的 Python 黑盒测试”。

37. 2026-12-16 对本轮草稿的答复（用户在对话里选择）：
   - 第 22、25、26、28、29 项草稿和顺序“确认，按草稿和顺序做”：25.1 → 22 → 26 → 27，25.2 等 DazBlenderMCP 改好再做，28、29 排在后面、开工前定范围；exe 叫 `ferry-install.exe`。没选“确认，但第 22 项先做”和“先只确认 25.1”。
   - Blender 5.2.6（12-15 发布，本机和 CI 都是 5.2.5）：“下官方安装包，我点 UAC，CI 一起改”，单独一次改动。没选“这轮不升”。本机的 5.2 是解压包装的（卸载记录里只有 5.3.1 的 MSI），所以用同一来源的官方 zip 照原样替换，旧文件夹改名留作备份（8f149db）。
38. 发布（2026-12-16，用户在对话里声明）：“在我要求发布之前，不考虑发布的事”。第 16 项的发布步骤不再排在推送日 2026-12-20，等用户要求时再做；各项的范围和验收里不再安排发布、版本号或发布说明，用发布包做的安装验收（如第 22 项验收 3）照旧。
39. 第 27 项草稿（2026-12-16，用户在对话里选择）：“确认，按草稿做”，没选“确认，加上脚步锁定”。骨骼名表和名字规整：“先用 Python，第 29 项时一起换”，记为对全局约定（新功能落在还没替换的部分时先替换）的偏离；没选“先做第 29 项的 wheel”。Mixamo 文件：“没有，只用合成数据”，FBX 读入的比例和绑定姿势记为没实测。

40. 2026-12-17 这一轮（用户在对话里选择）：
   - 规划项：“26 IK 根因+重复审计”“27 Mixamo/BVH 套到 Genesis”“28 插件信箱换 Rust”“29 交换格式库换 Rust”，四项全选，按建议顺序 26 → 27 → 28 → 29。
   - 候选：“15 安装器诊断”“9 Geograft 形变联动”“5 不靠 DLL 的接收”，范围和验收起草后经用户在对话里确认再排进规划。没选“本轮不加候选”。
   - 清理（候选第 12 条）：“都删”。已删 `work/` 里的旧实测输出（27.95 GB → 0.57 GB），留下本轮要用的 `daz-runs/20261211-113019-Shape212`（26.1 的基线包 `pkg-v1`）、`daz-runs/20261216-223904-LinkG9`（`accept_release.py` 取的最新 G9 包）和 `real-install`（真实环境的安装记录）；`Blender 5.2.5-old` 经 UAC（用户点“是”）删掉。没选“这轮不清理”“只删 work 里的旧 run”。
   - 第 25 项验收 2 的措辞：“改成实测结果”（原待答问题第 1 条）。没选“保留原文，记为偏离”。

41. 21.2 的 IK 判定（2026-12-17，用户在对话里选择）：“按 26.1 的限值判”。`apply_shape_g9.py` 的 `rigify_ik_fk` 不再要求应用体型后的 IK 误差与基线之差 ≤ 0.02 cm（第 35 条），改为应用后和基线都按 26.1 的限值：DAZ 骨骼弯 0.5° 以上的肢体（及肢体以外的骨骼）关节 ≤ 0.01 cm，更直的 ≤ 0.2 cm。原因：26.1 修好之后两边不再共有约 3 cm 的同一个偏差，剩下的差在接近伸直的膝盖上（应用后 0.0538 cm、基线 0.0136 cm，弯 0.29°），是 IK 求解器在伸直附近停在近处，与体型无关。没选“只比弯曲的肢体”（弯曲的肢体与基线之差 ≤ 0.02 cm，接近伸直的只记录）。

42. 26.1 的反向弯曲（2026-12-17，用户在对话里选择，原待答问题第 1 条）：“接受，记为局限”。DAZ 骨骼往骨架静止弯曲的反方向弯时，Blender 的 IK 求解器可能停在伸直处（随机幅度 45° 时 60 帧有 1 帧，肘弯 61°，差 15 cm；15° 时 120 帧没有），记为第 26 项的已知局限，不再处理；FK 不受影响，转换后四肢留在 FK。没选“所有骨架的下段 `MCH-*_ik` 固定预弯 30°”（实测 180 帧没有这种帧，但改变所有骨架的静止姿势）和“再找更广的办法”。

43. 候选第 15、9、5 条的草稿（2026-12-17，用户在对话里选择，原待答问题第 1 条）：“确认，排在 29 后面”。按对话里的草稿排成第 30 项（安装器诊断）、第 31 项（Geograft 形变跟随宿主）、第 32 项（不靠 DLL 的接收端）。没选“先不加”。

44. 第 27 项的两处偏离（2026-12-17，用户在对话里选择）：
    - 套用方式：“改成直接算”，没选“照规划用约束”。
    - 参考姿势：“对齐源的静止姿势”，没选“固定摆成 T 姿势”。
    - 写进第 27 项。

45. 第 28 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，写进第 28 项。验收后真实 `plugins` 里装回 0.4.0 的 DLL；没选“确认，但留新 DLL”。

46. 第 29 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，没选“先不做”。确认的草稿写进第 29 项，包括：新加 PyO3 依赖（只用在 `crates/dbb-format-py`）；编好的模块直接放进扩展包、不用 wheel（对第 29 项原文的偏离）；`tests/daz/*.py` 和 7 个实测驱动不放进第 29 项（候选 R5）；分 29.1–29.4 四批。

47. 29.1 和旧版的差异（2026-12-17，用户在对话里选择）：“接受，记为局限”，没选“先逐条说明”。PNG 压缩出的字节不同、numpy 标量回来是 Python 数、灯光记录里的 NaN 和无穷大报 `ValueError`、格式不对的输入报的消息不同、私有辅助函数没了、`check_erc.py --negative` 停用（候选 R5 时恢复），都记为已知局限（`history.md` 29.1 一节）。

## 待答问题

（没有待答的问题。）

第 1–3、5、6 条（2026-12-11 之前）已答（“已答复”第 20、24、29 条），原第 4 条改为第 1 条；同日新加的第 2–4 条（21.2、第 23–24 项的草稿和验收方式）已答（“已答复”第 34 条），删去。2026-12-16：原第 1 条（第 22 项草稿）、新加的“R2–R4 怎么排”和“第 25–29 项草稿”已答（“已答复”第 36、37 条），删去；第 1 条换成第 27 项，同日已答（第 39 条），删去。2026-12-17：新加的第 1 条（第 25 项验收 2 的措辞）已答（第 40 条），删去；同日新加的第 1 条（26.1 的反向弯曲）已答（第 42 条），删去，原第 2 条改为第 1 条；它（候选第 15、9、5 条的草稿）同日已答（第 43 条），删去。
