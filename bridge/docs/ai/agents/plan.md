# 规划

> 状态：**已确认（2026-12-04）**，用户在对话里确认（“确认，开始第 1 项”）。同日起草，并写入用户对 4 个问题的答复。

内容来自用户 2026-12-04 在对话里的要求和选择（做 DAZ→Blender、Blender→DAZ 两个插件，两个同时起步，一个仓库放两个），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的地方写成文末的待答问题。

## 目标

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 现状（2026-12-18）

- 没有 Git remote，提交都在本地。第 16 项剩下的发布步骤（0.3.0、0.4.0 两个版本）等用户要求发布时再做：用户 2026-12-16 在对话里声明“在我要求发布之前，不考虑发布的事”（“已答复”第 38 条），原定的推送日 2026-12-20 取消。
- 已完成：第 1–28、30、31、33、34、36、39 项（第 16 项只剩发布步骤），29.1–29.3；提交号见各规划项。第 37 项（并入 DazBlenderMCP）按根目录规划 [`../../../../docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md) 的第 55–58 项做：两个仓库 2026-12-18 已合成 `DazBlender`，本仓库是它的 `bridge\`，第 55 项只剩用户自己的几步。2026-12-18 起终点改成一个产品：根目录第 66–74 项，用户在 DazBlenderMCP 的会话里确认（“照推荐确认”，根目录规划“已答复（2026-12-18，合成一个产品）”），本规划在根目录第 67 项把它并进根目录那一份之前照旧有效。待做：29.4、第 32、35 项，顺序 32 → 35.0 → 29.4（“已答复”第 49、55、56 条，合并后的调整见第 37 项），只改 `bridge\`；第 38 项并进根目录 68.3；根目录 68.2（一个 xtask）排在 29.4 之后，它若先做完，29.4 的 `synth` 直接写进合并后的 xtask；35.0 之后若有 35.1，写进合并后的规划。这三项做完后两个会话按规划项分工，不再按子目录分（根目录 AR）。2026-12-18 这一轮（“已答复”第 53 条）：第 30 项的验收 2（已做完）、第 31 项（已做完）、第 34 项先做（不等根目录第 56 项，用户批准的偏离；已做完），第 39 项提前做（等根目录第 56 项时，第 56 条；已做完），然后本会话做根目录第 56 项（一个 Cargo 工作区；已做完，记录在根目录规划第 56 项），再 29.3（已做完）；调研之后（第 19 节，“已答复”第 54 条）：候选 R5 排成第 38 项，在根目录第 57 项之后；`tools/fake_ifacialmocap.py` 从 29.3 挪到 29.4。第 16 项的发布步骤等用户要求。各项的范围、做法和验收原文、完成记录（验收数字、偏离、已知局限）和对应的“已答复”在 `docs/ai/agents/history.md`（第 13.1 项起挪过去七次，最近一次是 2026-12-18 第三次整理）；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
- 依赖（2026-12-18 本轮开始时查，与 12-17 相同）：`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1（只用在 `crates/dbb-format-py`）都是 crates.io 上的最新稳定版；Rust 1.100.1（`rustup check` 最新）、Python 3.15.3；Blender 5.2.6 和 5.3.1（5.2 在 2026-12-16 从 5.2.5 升，本机和 CI，“已答复”第 37 条）。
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

用户 2026-12-16 选定、同日确认草稿和顺序（“已答复”第 36、37 条，在 `history.md`）；除第 29 项的 29.4 外都已完成，原文（含这一节原来的总说明）和完成记录在 `history.md`。各项改动单独提交，替换（25、28、29）不和功能改动混在一起。

### 25. 开发工具改用 Rust（R2）

- 已完成（25.1 2026-12-16，79b920e；25.2 2026-12-17，DazBlenderMCP 在它的 cc3f5a7 改用替代用法之后删掉 `tools/build_blender_ext.py`、`tools/validate.py`）：`tools/` 的构建和驱动脚本换成 `cargo xtask`；验收 2 的措辞按实测改（“已答复”第 40 条）。范围、验收和完成记录在 `history.md`。

### 26. 精修：Rigify IK 偏差的根因、重复审计

- 已完成（2026-12-17）：26.1（adef5b1）根因是 `_align_ik` 先设第一个 IK 控制器，改成先放主控制器，G9 基线的 IK 从 3.03 cm 降到 0.0136 cm；26.2（6a4d0a5、94b380c、e28654d）合并重复的测试和产品辅助函数，测试数不变，+500/−679 行。偏离和已知局限见“已答复”第 41、42 条。

### 27. Mixamo、BVH 动画套到 Genesis

- 已完成（2026-12-17，bdf9f3d）：两处偏离（逐帧直接算、参考姿势对齐源的静止姿势，“已答复”第 44 条）；没有真实的 Mixamo 文件，FBX 的读入记为没实测（第 39 条，候选第 8 条）。

### 28. 插件信箱改用 Rust（R4）

- 已完成（2026-12-17，0fe88a0、e075868），没有偏离（“已答复”第 45 条）。遗留：`THIRD-PARTY-NOTICES.md` 补一句插件 DLL 也编进了 Rust 标准库，并入第 16 项的发布步骤。

### 29. 交换格式库改用 Rust（R3，范围开工前定）

- 2026-12-17 定范围（用户在对话里确认草稿，“已答复”第 46 条）：
  - 范围：`src/dbb_format` 全部模块，`tools/validate.py`、`tools/fake_ifacialmocap.py`，以及这些模块在 `tests/test_*.py` 里的测试（改写成 Rust 测试）。`tests/daz/*.py`（3765 行）和 7 个实测驱动（892 行）不在本项，照旧经 Python 接口读包，以后另排（候选 R5）。`tests/blender` 调 `bpy`，留 Python。
  - 做法：
    1. 两个 crate：`crates/dbb-format`（纯 Rust，逻辑和 `cargo test`）、`crates/dbb-format-py`（PyO3 0.30.1，abi3 最低 3.13，编成 Python 模块）。PyO3 只用在后者（新依赖，用户批准）；serde_json 开 `float_roundtrip`。
    2. 编好的模块直接放进扩展包，Windows 的 `.pyd` 和 Linux 的 `.abi3.so` 放在同一个 zip，不用 wheel。偏离（用户批准）：原范围用 wheel（`history.md`）；改的原因是开发、测试和扩展里的导入路径一致，wheel 会装成 Blender 共享目录里的顶层模块；代价是这不是 Blender 手册写的做法，5.2 要在 29.1 实测。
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
- 29.1、29.2 已完成（2026-12-17；29.1 7262f13、f788062、6c6ef6f，29.2 7585a11、b0cc0af、2a36c8d；都没有偏离，和旧版的差异记为局限，“已答复”第 47 条）。29.3 已完成（2026-12-18，C1–C4 四次提交，记录在下面；`tools/fake_ifacialmocap.py` 挪到 29.4 是用户批准的偏离，其余没有偏离）。剩 29.4。原范围（用 wheel）、开工前的对照测量、DazBlenderMCP 当时用到的名字和两批的完成摘要在 `history.md`。
- 2026-12-18 改（用户批准，“已答复”第 54 条；调研第 19 节）：`tools/fake_ifacialmocap.py` 从 29.3 挪到 29.4，和 `synth` 一起换：它的帧来自 `synth.capture_curves`，Rust 版要 `synth` 的样本和发出内容的记录，`tests/blender/test_ifacialmocap_synth.py` 对时间敏感。29.3 分四次提交：C1 SHA-1 加 `pose`、`camera`、`sliders`、`dson`；C2 `arkit`、`facecap`、`ifacialmocap`、`animation`；C3 `material`；C4 `mailbox`（接到 `daz/plugin/mailbox`，在第 32 项前）。`sliders.property_name` 的 SHA-1、`dson.file_url` 的转义（同 `urllib.parse.quote`，DazBlenderMCP 依赖）要逐位一致。
- 29.3 C1（2026-12-18，75019ac）：SHA-1 和 `pose`、`camera`、`sliders`、`dson` 换成 Rust；旧模块和 `tests/test_{pose,camera,sliders,dson}.py` 删掉，原有测试改写成 `crates/dbb-format/tests/{pose,camera,sliders,dson}.rs`（60 个），只有 Python 看得到的部分（名字、签名、类型、异常、传 None 和传默认值的区别）在 `tests/test_core.py`；synth 的样本由 `tests/fixture_{pose,sliders,dson}.py` 写出。删之前新模块跑通了旧的 Python 测试（test_pose 18、test_camera 3、test_sliders 9、test_dson 26、test_shape_synth 8）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（26564 次，比较返回值、异常和对参数的改动；含 Bone、BonePose 记录各缺一个字段时每个函数的结果），只有 `read_dson` 读坏文件的 6 次不同，见下面第 1 条。和旧版的差异记为局限，不算偏离：
  1. `read_dson`：坏 JSON、坏 UTF-8 报 `ValueError`（旧版是它的子类 `JSONDecodeError`、`UnicodeDecodeError`），截断的 gzip 报 `zlib.error`（旧版 `EOFError`），超过 64 位的整数不收。本仓库和 DazBlenderMCP 都没有按这些类型捕获的地方。
  2. `write_dson(compress=True)` 写出的压缩字节和 Python 的 `gzip.compress` 不同（另一个 deflate 编码器）；头 10 字节和解压后的内容相同，同一份数据每次写出的字节相同。
  3. 显式传 `object_matrix=None` 当作单位矩阵（旧版报错，没有调用方这样传）；传入的记录在调用开始时整个转换一次，不改调用方的对象；缺的字段和转换出错的字段到读它的地方才报错，和旧版报错的位置相同（只看缺字段时；字段内容有误时可能比旧版早一步报出）。tests/blender 第一遍跑出 `test_animation_export_synth` 拿不带 `parent` 的骨骼调 `local_matrix` 失败，改成这样后补了 `fields_are_read_where_used`。
  4. `content_asset_id` 在 Windows 上比较路径时按 Rust 的规则转小写，少数字符可能和 Windows 自己的规则（`LCMapStringEx`）不同。
  5. 删掉的名字：`dson.NAME_PATTERN`、`FOLDER_PATTERN`（正则常量）、`camera._C` 以及各模块的私有名字和导入的名字（如 `utc_now`），本仓库和 DazBlenderMCP 都没有在模块外用到；`pose._scale_free` 暂时留给 `animation.py`，C2 删掉。
  6. 报错消息以 Python 3.13（Blender 自带的版本）为准；系统 Python 3.15 的除零消息和 gzip 头的 XFL 字节本身就和 3.13 不同。
- 29.3 C2（2026-12-18，4472a86）：`arkit`、`facecap`、`ifacialmocap`、`animation` 换成 Rust；旧模块、`tests/test_{arkit,animation,facecap}.py` 和 `test_ifacialmocap.py` 的 FrameTest 删掉，改写成 `crates/dbb-format/tests/{arkit,facecap,ifacialmocap,animation}.rs`（34 个）；PhoneTest 测的是 29.4 才换的 `tools/fake_ifacialmocap.py`，挪到 `tests/test_fake_ifacialmocap.py`；只有 Python 看得到的部分（`parse_frame` 收 bytes 和 bytearray、`swap_sides` 搬的是原来的列表对象、`layer` 调用时才读模块的 `GENESIS9`、`driven` 是 set、`chains` 和 CSV 的异常原样传出、胜出的界限按原值返回）在 `tests/test_core.py`，新加的几条各用一次变异证明会变红；synth 的样本由 `tests/fixture_{animation,facecap,ifacialmocap}.py` 写出。删之前新模块跑通了旧的 Python 测试（test_arkit 7、test_animation 9、test_facecap 14、test_ifacialmocap 6）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（13899 次，含随机生成的录制文件、iFacialMocap 帧的字节扰动、`figure_keys` 各字段损坏），格式正确的输入全部一致，103 次不同都在坏输入上。和旧版的差异记为局限，不算偏离：
  1. 该是列表的地方传 str 或 dict 报 TypeError（旧版有的把 str 当字符序列照样算出结果，如 `series("ab", 2)`、`channel_record(key, "ab")`、`to_properties` 的 `names` 是 str）；`same`、`varies` 遇到非空 str 报 TypeError（旧版无限递归，报 RecursionError）；`slots` 的 `previous` 只收整数。
  2. 错类型参数的报错类型或文字和旧版不同（如 ValueError 变 TypeError，KeyError 显示 `'1'` 而不是 `1`）；超过 64 位的整数按浮点算（`facecap.frames`、`timecode_rate`）或报 OverflowError（`slots`）。
  3. 删掉的名字：`facecap._rx`、`_ry`、`_rz`、`_BY_LOWER`、`_TIMECODE`，`animation._closure`、`_flat`、`_uniform_scale`，C1 留下的 `pose._scale_free`；本仓库和 DazBlenderMCP 都没有在模块外用到。
  4. 顺带改了前几批的报错：“对象没有某属性”一类现在是 AttributeError，和旧 Python 一样（`camera`、`dson`、`lights` 自 29.1、C1 起报成 TypeError）；报错消息里 `repr` 的不可打印字符按 `str.isprintable`（Unicode 15.1，同 Python 3.13）转义成 `\xNN`、`\uNNNN`；拆包非序列的消息改成 Python 的 “cannot unpack non-iterable … object”；`_csv.Error` 的类名原来写错（`module '_csv' has no attribute 'error'`），C2 才第一次用到，已改。
- 29.3 C3（2026-12-18，22e9923）：`material` 换成 Rust（`crates/dbb-format/src/material.rs`）；旧模块和 `tests/test_material.py` 删掉，原有测试改写成 `crates/dbb-format/tests/material.rs`（39 个，另加了体积、光泽层和双瓣高光取较强的一个、玻璃折进双瓣高光、Weighted 混合、未知亮度单位的警告、坏记录的报错、`resolve` 的调用顺序和它抛出的异常）。通道树的 8 个类（`Value` … `Quotient`）在 `crates/dbb-format-py/src/material.rs` 里是 Python 类：构造时的转换同旧版，字段可读可改，按类型和字段比较，不可哈希，`repr`、`copy`、`pickle` 照旧；每次调用把树转换给 crate 再转回来，贴图和树里不是通道的对象原样带回。只有 Python 看得到的部分在 `tests/test_core.py`，对新加的检查和 Rust 测试做了 12 个变异，11 个使测试变红；“去掉 `__hash__ = None`”那个仍是绿的（PyO3 给实现了 `__richcmp__` 的类自动设成不可哈希），那几行因此删掉。删之前新模块跑通了旧的 Python 测试（test_material 34 个，它的辅助函数要用的 `_mul` 等私有函数从旧模块借来）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块逐个调用对照（44106 次：随机材质记录，含坏值和坏结构；换 `resolve` 和 `resolve` 的调用顺序；随机通道树上的各个函数、`==`、`repr`；构造函数和常量），53 次不同，都是值为超过 64 位整数（`10**30`）的坏记录，换成 64 位以内的整数后 0 次不同。和旧版的差异记为局限，不算偏离：
  1. 属性值或颜色分量是超过 64 位的整数时不当数用，按缺省值算（旧版换成浮点数）；`Value.v` 是含 NaN 的元组时按值比较（旧版元组比较先看是不是同一个对象，所以同一个 NaN 算相等）。
  2. `Mono.mode` 不是 str、`Value.v` 被改成浮点和元组以外的值时报 TypeError（旧版前者当 "average" 算，后者到算术时才出错）；树深超过约 200 层报 RecursionError（旧版约 1000 层）；空 `Sum` 的值和整数元组的 `_reduce(…, "max")` 是浮点（旧版是 int）。
  3. `recipe` 的 `resolve` 缺省是 None，意思同旧版的 `lambda path: path`（旧版显式传 None 会在第一张贴图处报错）。
  4. 通道节点每次是新建的：旧版有的函数原样返回传入的节点（如 `_times(a, Value(1.0))` 就是 `a`），现在返回相等的新节点；贴图路径和非通道对象仍是原对象。
  5. 对通道类求哈希的报错消息带模块名（`unhashable type: 'dbb_format.material.Value'`，旧版是 `'Value'`）。坏属性值（str、list、tuple）取 `"value"` 时的 TypeError 按 Python 的原话，在 `material.rs` 里单独处理（`record::field` 对它们的消息是 “object is not subscriptable”，其他模块没改）。
  6. 删掉的名字：`volume`（第一个参数是 `_Props`）、`_Props`、`_mul`、`_div`、`_add`、`_sub`、`_lerp`、`_product` 和 `_uber` 等私有函数；本仓库和 DazBlenderMCP 都没有在模块和它的测试以外用到。`shading.py` 用的 `_reduce`、`_mean`、`_times`、`_one_minus`、`_mix`、`_sum`、`_mono`、`_quotient` 保留。
- 29.3 C4（2026-12-18）：`mailbox` 换成 Rust（`crates/dbb-format/src/mailbox.rs`，绑定在 `crates/dbb-format-py/src/mailbox.rs`），29.3 至此做完。两端共用的规则（请求 id、认领标记和独占创建、收件箱里哪些文件算请求、UTC 时间的写法、默认信箱目录）直接用插件的 `daz/plugin/mailbox`（`dbb_mailbox::mailbox`）：它多编一个 `rlib`，`mailbox` 模块公开，拆出 `take_marker`、`unclaimed` 两个函数，插件自己的 `claim`、`pending` 改用它们，行为不变。旧模块和 `tests/test_mailbox.py` 删掉，原有测试改写成 `crates/dbb-format/tests/mailbox.rs`（20 个，含认领对认领、认领对撤回两组各 1000 次的竞争；另加了同一文件时间按名字排、隐藏文件和目录不算请求、`utc` 和 `parse_utc` 的边界、时钟或 sleep 出错时 `wait` 停下）；只有 Python 看得到的部分（参数按旧版转换：`dict(sender)`、`int(pid)`、`str(message)`、`float(seconds)`；`claim` 返回传入的同一个路径对象；自带的 `sleep` 收到原来的 `poll` 对象；写不了时报 OSError，坏消息报 MailboxError；`wait` 缺省用真的时钟和 sleep）在 `tests/test_core.py`。对新代码做了 17 个变异（crate 9 个、绑定 7 个，另把插件核心的独占创建改成普通创建：两组竞争 1000 次里分别有 1000 次、712 次两边都赢），全部使测试变红；变异恢复后要刷新文件的修改时间（`Copy-Item` 带回备份的旧时间，cargo 会沿用变异后的编译结果，这次碰到一回，刷新后重跑全过）。删之前新模块跑通了旧的 Python 测试（test_mailbox 15 个，系统 Python 3.15 和 Blender 的 3.13 上都过；它用到的私有函数 `_write` 按旧版写了替身，`default_root` 的比较改成先 `normcase`）；另用 Blender 自带的 Python 3.13 把 git 里的旧模块和新模块对照（24346 次：路径函数、`utc`、`parse_utc`、`new_request` 的随机输入；200 个随机信箱目录各复制两份，旧模块和新模块各操作一份，比较返回值、异常和操作后的目录内容，含坏 JSON、无效消息、过期在场文件、隐藏文件、目录、杂项文件、`wait` 的三种结局），1970 次不同，都属于下面第 1–5 条。和旧版的差异记为局限，不算偏离：
  1. `default_root()` 是插件找的那个目录的写法：`/` 分隔、长文件名、系统临时目录按 `GetTempPath`（先看 `TMP`，同插件的 Qt；旧版按 `tempfile`，先看 `TMPDIR`、`TEMP`，变量不同时两端会找不同的目录）；这些变量一致时和旧版是同一个目录。`tests/blender` 里比较信箱目录的地方本来就先 `normcase`。
  2. `pending` 按插件的规则认请求：隐藏文件、名为 `<id>.json` 的目录、id 为 `.` 或 `..` 的文件、名字不是 UTF-8 的文件不算（旧版都算，id 为 `.` 的那种还能被认领；对照里 738 次）。
  3. `utc` 的范围是 1–9999 年，超出报 ValueError，超出 64 位 time_t 报 OverflowError（同旧版）；旧版在 Windows 上 3000 年以后和接近 1 年时报 OSError（平台 `gmtime` 的限制，对照里 579 次）。
  4. `parse_utc` 只认 `utc()` 和 JavaScript `toISOString()` 那一类扩展格式：`YYYY-MM-DD`、任一分隔字符、`HH[:MM[:SS[.或,小数]]]`、`Z` 或 `±HH[:]MM`；基本格式（`20261205T131530Z`）、周日期、只有小时或带秒的偏移、偏移前有空格、分钟是 60 的偏移报 ValueError（旧版能读，270 次），没有偏移的时间也报 ValueError（旧版当本地时间读，87 次），两边都拒绝的输入有的报错文字不同（290 次）。唯一的调用方 `listeners` 读的 `updated` 先经过 schema 校验，只会是扩展格式。
  5. `other_versions` 只收 str 的 `plugin_version`（别的类型报 TypeError，旧版原样返回；`listeners` 给的在场记录经过校验，都是 str）。
  6. `wait` 的 `clock`、`sleep` 缺省是 None，意思同旧版的 `time.monotonic`、`time.sleep`（sleep 时释放 GIL）；`new_id` 末尾 8 位十六进制来自系统随机源做键的哈希（加计数器、时间和进程号），不是 `secrets`，只用来防重名；`now`、`stale_s`、`max_age_s` 传错类型时的 TypeError 是 PyO3 的文字（“argument 'now': …”）。
  7. 删掉的名字：私有的 `_check_app`、`_write`、`_take_marker`、`_remove` 和导入的模块（`datetime`、`os`、`secrets`、`tempfile`、`time`、`package`、`schema`）；本仓库和 DazBlenderMCP 都没有在模块和它的测试以外用到。

### 第 30–32 项（2026-12-17 起草，同日确认）

用户 2026-12-17 在对话里选了候选第 15、9、5 条（“已答复”第 40 条），同日确认对话里的草稿，排在第 29 项之后，按第 30、31、32 项的顺序做（“已答复”第 43 条）。调研见 `docs/调研-2026-12.md` 第 17 节。交换格式预计不变；第 32 项要改 SPEC.md “Mailbox”，开工前先问 DazBlenderMCP。

### 30. 安装器诊断

- 来源：候选第 15 条（桥的安装和版本问题论坛约 15、GitHub 约 5）。
- 范围：`ferry-install`（Rust，第 22 项）加只读的 `diagnose` 子命令：`plugins` 里有没有 DLL、与发布包里的 DLL 是否相同（同 `status`；原写“哈希与安装记录是否一致”，但 `install.json` 只记路径，2026-12-17 改，用户批准，“已答复”第 49 条）；DAZ 的 `log.txt` 里插件是载入成功还是失败；Smart App Control 的状态（`VerifiedAndReputablePolicyState`），以及 CodeIntegrity 事件 3077 里有没有我们的 DLL；脚本是否在 DAZ 的第一个内容目录；每个 Blender 5.2+ 是否装上并启用了扩展。输出中文结论和下一步建议，什么都不改。思路参照 daz-script-server PR #91 的 `verify.py`（AGPL，只借思路），DazBlenderMCP `installer.rs` 里能用的函数照它的写法另写一份。顺带在真实的 `plugins` 文件夹里核对第 22 项留下的问题（DAZ 在 UAC 提示期间启动时）。
- 验收：
  1. 每一项检查在临时目录重定向下（同第 22 项的 `--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`）各有正常、缺失、被拦三种情形的单元测试（`cargo test`）；负向对照：把每项判断改坏一处，测试变红。
  2. 在真实环境只读跑一次（每次先问），结论写进记录。
- 代价：约 300–500 行 Rust；SAC 在本机关着，“被拦”只能用伪造的事件日志测，记为没实测。
- 已完成（2026-12-18）：验收 1 见“进展”一条，验收 2 见下一条。
- 验收 2（2026-12-18，用户在对话里同意本轮跑，“已答复”第 53 条）：从桌面应用的包外（`Win32_Process.Create`）跑 `target\debug\ferry-install.exe diagnose --package release\Ferry-0.4.0`，退出码 0，3.4 s，跑前告诉了 DazBlenderMCP 的会话、当时没有 DAZ 或 Blender 开着。七项都是 ✓：脚本 5 个文件与发布包相同；插件与发布包相同；DAZ 日志里最近一次启动（2026-12-11 10:34:26）载入了插件 0.3.0；Blender 5.2、5.3 的扩展已安装、启用并载入；智能应用控制关着；代码完整性最近 0 条拦截。前后核对 227 个文件（安装记录、`plugins` 里两个 DLL、DAZ 日志、两个 Blender 的 `config` 和 `extensions`、真实脚本）的 SHA-256，都没变。发现一处并修正：DAZ 日志那项把 0.4.0 装上之前的那次启动报成 ✓（真实 DAZ 自 12-11 上午起没开过）；改成插件文件比日志新时报 “!”，提示重开 DAZ Studio 才会载入现在的插件（`diagnose.rs` 成功分支加上原来只在“日志没提到插件”时做的时间比较；新测试照这次的真实情况造日志，去掉判断时变红，复原后 `cargo test -p ferry-install` 38 + 5 个通过）。修正后没有再在真实环境跑（再跑要另问）。
- 进展（2026-12-17）：验收 1 完成，验收 2 等用户同意。`ferry-install diagnose`（`install.cmd diagnose`）按顺序查脚本、插件、DAZ 日志里最近一次启动、每个 Blender 的扩展、智能应用控制、代码完整性事件 3077，什么都不改，有问题时退出码 1。实现中比范围原文多了三处（2026-12-18 用户确认，算进范围，“已答复”第 53 条）：Blender 一项另查扩展是否载入（`addon_utils.check`：编译模块被拦时扩展启用了却载入不了）；事件 3077 也查每个 Blender 扩展的 `_core.pyd`（第 29 项起扩展带编译模块）；脚本不在第一个内容目录、却在别的内容目录里时说明在哪。事件的解析参照 DazBlenderMCP `installer.rs`（其第 29b 项）另写。测试模式下不读真实的 DAZ 设置、DAZ 日志（新加测试用的 `--appdata`）、智能应用控制和事件日志。生产代码约 740 行（diagnose.rs 503 行，win.rs 的注册表和事件日志读取 127 行），比估计多。测试：每项检查正常、缺失、被拦的单元测试，`install.cmd diagnose`（测试模式）；改坏 21 处判断，每处都有测试变红，复原后哈希相同；真 Blender 5.2、5.3 在临时配置里实测“载入”判断（默认跳过的集成测试，见 `acceptance-commands.md`）：好的扩展报已载入，`_core.pyd` 换成垃圾后报“已启用，但载入失败”。已知局限：`ferry-install.exe` 没有签名，按 `docs/安装与使用.md` 第 7 节的推断，智能应用控制开着时它本身也运行不了，诊断只在评估模式、杀毒软件或其他策略拦截时帮得上；代码完整性只看最近 200 条拦截事件。

### 31. Geograft 形变跟随宿主

- 来源：候选第 9 条（第 8 项的已知局限；论坛、GitHub 各 4）。
- 范围：做法 A。`dbb_import.js`（DAZ Script，调 DAZ 的接口）载入时，移植物上的形变若 `getFollowProperty()` 指向宿主的同名形变，就把移植物自己的值设成 0，由 DAZ 的 auto-follow 跟随宿主；其余照旧，不改交换格式。原因（调研第 17 节）：auto-follow 是加法，现在载入器把移植物自己的值也设成包里的值，值 0.5 时可能叠成双倍。
- 2026-12-17 改做法（用户批准，“已答复”第 49 条；调研第 18 节）：先设宿主、`processEvents()`，再把移植物形变的原始值设成“原始值 + 目标值 − `getValue()`”（`dbb_import.js` 对骨骼通道已这样做）；只有 auto-follow 时就是上面的设 0，另外覆盖跟随的“重定向”模式（`FollowRedirect`）和经 ERC 驱动两边的预设。实测先探每个移植物的 `getFollowMode()`，形变的 `getFollowValue`、`isDynamicallyAutoFollow`、`getAutoFollowTargetUri`、控制器数，以及 `getValue()` 包不包括跟随值。
- 验收：
  1. 独立 DAZ 实例里宿主的值取 1、0.5、0.25、0，移植物的跟随值等于宿主的值（不叠加；值 1 可能被限位夹住，以 0.25、0.5 为准）；存进临时内容目录再载入，结果相同。
  2. 负向对照：现在的载入器在 0.5 时叠成双倍；`setCanAutoFollow(false)` 时不跟随。
  3. 只用 DAZ 自带的 G9 移植物（只读）。
- 代价：改动小；要一次独立 DAZ 实例的实测。
- 已完成（2026-12-18），没有偏离：`dbb_import.js` 先给包里所有形变设值、settle，再给跟随别的属性的形变（`getFollowProperty()` 非空）设“显示值等于包里的值”的自身值（`showValue`，临时关掉限位，同 `applyPose` 的 `setShown`）；不改交换格式，`loadPackage` 结果的键不变。实测（隔离 DAZ，`tests/daz/graft_follow.dsa`，DAZ 里自检，命令见 `acceptance-commands.md`；样本按第 8.1 项重新生成：`export_graft.dsa`，再用 Blender 5.2、5.3 跑 `export_graft_to_daz.py`，共 4 个包）：
  - 探到的（写进 `platform-facts.md` “Daz: geografts”）：`getValue()` 包括跟随值，= 自身值 + `getFollowValue()`（宿主值减默认值），再夹到 0–1；`pointersAreEqual(跟随的属性, 宿主的形变)` 为真；移植物人物的 `getFollowModeControl()` 是 0（“Redirect Transforms”）；`getScaledFollowValue()` 要参数，没用。
  - 改前（基线，同一脚本）：值 1、0 通过（1 被限位盖住），0.5 时移植物显示 1、多移 0.2 cm，0.25 时显示 0.5；载入后宿主改成 0.25，移植物显示 0.75；存盘再开移植物仍是 1。
  - 改后 48 项全过：值 1、0.5、0.25、0 时两边都显示该值、各按自己的增量移动（误差 ≤ 0.00004 cm），移植物自身值都是 0；载入后宿主改值移植物跟着变；4 个包都在 0.5 时存成场景、清空后再开，值和形状不变（≤ 0.00005 cm）。负向对照：把移植物自身值设成包里的值（改前的做法）时 0.5 叠成 1、不跟随；关掉 `canAutoFollow` 时不跟随：两项检查都变红。
  - 回归：第 8.1 项回传验收（`load_graft.dsa` + `check_load_graft.py`）全过，焊接网格误差 0.00004 cm；宿主设 0 时移植物现在回到 0（改前停在 1）。只动 G9 自身形变的验收（第 4 项等）没有重跑：根人物的形变没有跟随链接，不走新分支。
  - 和验收原文的出入：场景存在运行文件夹里（形变文件在 Blender 写的临时内容目录），不是存进内容目录。
  - 顺带发现的旧问题（不在本项，没改）：同一形态键第二次发送时载入器替换增量，之后 DAZ 把这个形变的 `assetUri` 改成 `#名字`，第三次发送被拒（“already a morph …; rename the shape key”）；包的内容目录在 DAZ 里登记过时，人物载入就带上这个形变，第二次发送就被拒。实测记录在 `graft_follow.dsa` 的 info `resend_*` 和 `platform-facts.md`。

### 32. 不靠插件 DLL 的接收端

- 来源：候选第 5 条（Smart App Control 拦下未签名的 DLL 时；SAC 论坛 8、GitHub 约 6）。
- 范围：做法 B。一个“开始接收”脚本（DAZ Script，调 DAZ 的接口）用 `DzCallBack` 加挂在主窗口下的 `DzTimer`（防回收），每 500 ms 跑一次 `dbb_listen_tick.dsa`（防重入，模态框、进度条、载入中都跳过），每 5 s 写一次在线状态，每次认领一个请求，交给 `link.handleClaimed`；插件已在听或回调已存在时拒绝启动；“停止接收”脚本删掉回调。没有 DLL 时没有 File > Send To 菜单项，也不经 `StartupScript.dsa` 自动启动。
- 验收：
  1. 独立 DAZ 实例里（`DBB_SCRIPTS` 指向不存在的文件夹，插件不接管信箱）Blender → DAZ 来回通过；用时、CPU、内存写进记录；关 DAZ 后 10 s 内退出；插件在听时拒绝启动。
  2. 负向对照：不挂父对象的定时器被回收后不再接收。
- 代价：在线状态拿不到进程号，要改 SPEC.md “Mailbox”（影响 DazBlenderMCP，开工前把改法写成文字问它的会话）；嵌套执行可能死锁（daz-script-server `MainThreadCall.h`），要实测；SAC 在本机关着，被拦的情形测不了。第 28 项改的是插件里的信箱代码，与这里的脚本接收端互不替代，开工时对一下两边对信箱的写法。
- 2026-12-17 调研第 18 节补充的做法要点：回调用 `DzCallBack`（属于 `DzCallBackMgr`，脚本结束后还在），名字 `Ferry.listen`、组 `Ferry`，`setConnection(…, garbageCollect=true)`，`setScript(<.dsa 的绝对路径>, false)`；每次进来先停定时器、`finally` 里再开，状态放在回调对象的动态属性上；忙碌时（`App.hasActiveModalWidget()`、进度条、`Scene.isLoading()`、渲染中、`App.isClosing()`）跳过；先用 `DzDir` 看收件箱，有请求才载入 `dbb_link.js`。12-05 的定时器探测失败多半是脚本结束时 `connect()` 的连接被释放，探测时分开试从文件、嵌入代码和 `setScriptFunction` 三种。排在 29.3 之后（“已答复”第 49 条）。

### 第 33–36 项（2026-12-17 第二轮起草，同日确认）

用户 2026-12-17 选了候选第 18、17、16 条和调研第 18 节的一处新发现，同日确认对话里的草稿（“已答复”第 48、49 条，第 48 条在 `history.md`）。第 33、36 项已完成，原文在 `history.md`；第 34、35 项的位置见“现状”的顺序。

### 33. 登记 `motion` 公共接口

- 已完成（2026-12-17）：AGENTS.md 登记了 `motion` 的公共接口，同日回信 DazBlenderMCP 会话。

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
- 已完成（2026-12-18，范围 1 887a7ad，范围 2 332ba55）：一处偏离（用户批准，
- 进展（2026-12-18）：范围 1 做完，没有偏离。新模块 `dbb_util.js`（51 行，无状态）放 `asciiJson`、`writeText`、`readText`、`folderOf`、`PLUGIN_VERSION`；`dbb_export.js` 从它取这四个函数、照旧导出同名，自己的 `const PLUGIN_VERSION = "0.4.0";` 一行留着（DazBlenderMCP 的安装程序和验收 daz19 从这一行读版本），3716 → 3692 行；`dbb_link.js` 只载入 `dbb_util.js`（457 → 458 行）。`xtask release` 的版本一致检查加上 `dbb_util.js`（负向对照：把它的版本改成 0.4.9 时 `versions_agree` 变红）。发布包和安装器照整个文件夹复制，不用改；DAZ汉化 的检查读整个文件夹。验收 2：`tests/daz/link_alone.dsa`（命令见 `acceptance-commands.md`）8 项全过，去掉 `dbb_export.js` 后 `dbb_link.js` 载入、发出、列出、读回、领取请求，处理时写回失败的回复（载入器要导出器）；负向对照用改前的脚本，`dbb_link.js` 载入失败（“Could not load module at: ./dbb_export.js”）。回归：`tests/link_camera.py`（相机、灯光一键发送 4 轮）、`tests/link_g9.py`（G9 往返）全过。“旧导出器”对照的取法写进 `acceptance-commands.md`（有 `dbb_util.js` 的提交要取整个文件夹）。
- 进展（2026-12-18，范围 2）：除“三份 PNG 块遍历”外做完，那一处按用户决定留给第 38 项（见最后一条）。
  - 产品脚本：`dbb_export.js` 相机和灯光共用 `parentOf`，`differs`、`series` 提到模块级（动画采样一处），两处导出号共用 `exportedId`；`dbb_import.js` 合出 `withLimitsOff`、`presetTargets`、`misses`、`outsideLimits`、`limitsNote`、`warnMissing`、`setPropValue`，`withUnlocked` 返回是否上过锁（`cameraProp` 的报错不同，没合）；`Send to Blender.dsa` 的 `slidersOff`、`shapesOn` 共用 `savedKeys`、`saveKeys`。行数 3692 → 3683、1421 → 1409、398 → 401，合计 5511 → 5493。没有新的界面字符串。
  - 测试：G9 记录函数（`followersOf`、`propOf`、`baseCached`、`record`、`readJson`）合成 `tests/daz/g9_lib.js`（123 行，无状态），三份的差别改成选项：记录的模型固定还是每次重找、带不带跟随模型自己的骨骼、不在基础精度时改回还是报错；`sliders_g9`、`anim_to_daz_g9`、`shape_g9` 用它。三份 `waitFor` 进 `harness.js`，`sliders_g9`、`anim_to_daz_g9` 自己的 readJob、stepper、finish 换成 `harness.js` 的。六个测试脚本 1924 → 1667 行，加上 `g9_lib.js` 净减 134 行。其余脚本的 `record(state)`、`record(frame)` 记的东西不同，不算同一个函数，没动。
  - `render_compare.dsa` 和 `iray_lib.js`：提交记录里没写为什么各留一份。两份的 Iray 设置确实不同：`render_compare.dsa` 的直接读任务文件、总画穹顶、存色调映射、把设置写进 `result.json`，渲染尺寸是正方形；合并会改它的输出，还要重跑第 18 项的 Iray 验收。按范围只查清，不合并。
  - 验收 1，产品脚本：新对照测试 `tests/daz/same_scripts.dsa`（命令见 `acceptance-commands.md`），改前（887a7ad 的脚本）对改后 15 项全过（运行 `20261218-035520-SameScripts`）：同一会话里 G9 加 Toon Base Shorts、手臂关键帧、挂在头部骨骼上焦距打关键帧的相机、挂在左手的聚光灯、点光、挂在相机上的平行光，新旧导出的 22 个文件相同；三个 Blender→Daz 包（变形加姿势、带 82 条限位提示的动画姿势、体型加姿势）新旧各载入一次，结果和约 1 万个数值属性相同；衣服平滑设置相同。负向对照（去掉骨骼父对象、留一个通道不上锁、布尔值取反）`export_same_files`、`load_1_same_scene`、`load_2_same_scene`、`smoothing_same` 变红。第一次跑时三个包的清单还是合并前的路径，新旧都没载入成功，“相同”是空比较：为此加了 `load_<k>_ok`（每次都要成功并载入了东西），包复制到 `work/item34-pkgs` 改路径后重跑（取法写进 `acceptance-commands.md`）。
  - 验收 1，测试脚本：`sliders_g9`（导出模式）、`anim_to_daz_g9`（G9 的重定向组合，5.3）、`shape_g9`（back 模式，5.3.1 的组合）各用旧版和新版跑一次，输出逐个文件比较：`anim_to_daz_g9` 除一次载入的耗时外 65 个文件逐字节相同；`sliders_g9`、`shape_g9` 的记录在 1e-4 cm 内相同（最大 4e-5 cm），导出的包只差顺序和 `.bin` 偏移。同一份 `dbb_export.js` 在两次 Daz 会话之间就是这样（记进 `platform-facts.md`），不是测试改动带来的。`tests/link_camera.py`、`tests/link_g9.py` 重跑全过。比较两次运行的脚本是一次性的，没进仓库。
  - `node --check` 全部通过；`cargo xtask check` 通过（三个 Python 各 190 个测试；这次没有增删 Rust 和 Python 测试）。
  - 偏离（用户批准，“已答复”第 55 条）：三份 PNG 块遍历只剩两份 Python（第三份已在第 29 项换成 Rust 的 `png.rs`）：`tests/daz/light_fit.py` 读 Iray 的 8 位彩色 PNG、处理五种行过滤，`tests/test_render_job.py` 只读自己写的未过滤灰度 PNG，相同的只有约 8 行读数据块的循环；第 38 项要把这些测试驱动换成 Rust（`light_fit` 在 38.2，`test_render_job` 在 38.4）。不合并，留给第 38 项。

### 35. 套用动作的脚步锁定（先测量）

- 来源：候选第 16 条；调研第 18 节（和 DAZ 相关的需求约 1 处，建议先测现在的滑步）。
- 35.0（本轮只做这一步）：生成已知脚印和着地帧的合成走路 BVH（Mixamo 命名，和第 27 项的合成测试放在一起），套到改了大小腿比例、髋宽、脚长的合成 G9、G8 上，量着地帧脚的水平位移和入地深度（Blender 5.2、5.3）。都 < 1 cm：记为结论，不再做；否则起草 35.1 请用户确认。
- 35.1（凭测量再定，草拟）：`apply_motion` 加 `foot_lock`（默认关，`in_place` 时跳过并提示）；脚踝、脚趾分开检测（高度 < 约 5 cm 且水平速度 < 约 15 cm/s，中值滤波，短于 3 帧的段丢掉），锁在该段平均位置（漂移超过 10 cm 不锁），前后约 0.15 s 平滑过渡，逐帧解析两段 IK（保持原膝盖平面）加防入地；不动髋，不留辅助骨骼和约束，不拉伸腿。计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
- 验收（35.0）：滑步和入地的数字写进记录；负向对照：故意不按髋高缩放时滑步变大。
- 代价：合成测试约一两百行。

### 36. 导入时无符号属性用 `'I'`

- 已完成（2026-12-17），没变快，按验收第 1 条撤回代码；探针 `tests/blender/probe_buffer_formats.py` 和 `platform-facts.md` 里的数字保留，格式表后来用进了 29.2 的整块字节接口。数字和撤回的改动在 `history.md`。

### 37. 并入 DazBlenderMCP（按根目录规划的第 55–58、66–74 项做）

- 2026-12-17 两个会话各起草一份合并方案，用户定下用 DazBlenderMCP 的第 55–58 项（“已答复”第 51、52 条），2026-12-18 移到根目录规划 [`../../../../docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md)。这边的草稿怎么作废、补进它草稿的四点、第 55 项里这边做的事和实测在 `history.md`。
- 2026-12-18 两个仓库已合成 `DazBlender`（这边的挪动提交 `b5167a7`，合并提交 `32a4a8b`，这边跟着改的 `b6c09ee`）；第 55 项只剩用户的几步，见根目录规划。合并后什么时候可以直接改 `..\mcp`：根目录 AGENTS.md（AK）。
- 这边的顺序：原定根目录第 55、56 项做完之前第 31 项起暂停，之后 31 → 34 → 29.3 → 32 → 35.0 → 29.4。2026-12-18 用户批准第 31、34 项不等第 56 项先做（两项只改 DAZ Script、不碰 crate，“已答复”第 53 条）；第 56 项由本会话接着做，29.3 起照旧等它做完。第 57 项的信箱部分排在这边第 32 项之后。第 38 项（R5）排在根目录第 57 项之后（“已答复”第 54 条）。
- 挪后要记得的：第一次 `cargo xtask build-daz-plugin` 要给 `--sdk`（或设 `DAZ_SDK_DIR`，SDK 在 `C:\Users\Public\Documents\My DAZ 3D Library\` 下）：挪的时候删了 CMake 缓存，不给就只编信箱核心和它的测试、不编插件。`work\` 里 12 个运行记录写着旧的绝对路径，拿 `--run` 重新核对它们可能找不到文件；新的运行不受影响。
- 2026-12-18 终点改成一个产品（根目录第 66–74 项：一个名字、一个安装程序和发布包、一个 DAZ 插件和脚本文件夹、一个 Blender 扩展、一套信箱、一套开发工具、一份规划和规则；这边的会话审过草稿，补充标“bridge 补”，同日用户在 DazBlenderMCP 的会话里确认，见根目录规划“已答复（2026-12-18，合成一个产品）”）。这边的影响：第 38 项并进根目录 68.3；根目录第 57 项的信箱部分并进第 69 项，照旧等这边第 32 项；根目录 68.2 排在 29.4 之后；根目录第 67 项（一份规划）挪本文件时两边约好暂停。这边各裁决（2026-12-05、07、08、17）在对应的根目录项开工时逐条问，问之前照旧有效。

### 38. 测试驱动改用 Rust（R5，2026-12-18 起草）

- 2026-12-18：并进根目录第 68.3 项（根目录规划“已答复（2026-12-18，合成一个产品）”）。范围和分批照本项；验收照旧是草稿，开工前在对话里确认；38.4 照旧等 29.4。
- 来源：候选 R5（全局约定：能用 Rust 的都换）；调研第 19 节。用户 2026-12-18 定了顺序和分批（“已答复”第 54 条）；验收是按全局约定的替换规则写的草稿，开工前在对话里再确认。
- 范围：`tests/daz/*.py`、顶层实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`）和 `tests/test_real_daz.py`、`test_render_job.py`、`test_live_scripts.py`，共约 4800 行 Python，改成 `xtask/src/accept/` 里的命令，照 DazBlenderMCP 的做法：`cargo xtask accept …`，DAZ 跑完后的核对用 `daz-check <名字>`，由 `daz-run --then-check` 启动；直接链 `dbb-format` crate，不另建测试 crate。`_support.py` 留 Python（`tests/blender` 里五个脚本导入它）。互相导入的脚本一起换（`check_sliders_g9` 被另外四个导入，`make_render_job` 被相机和灯光的任务脚本导入）。
- 分批（每批一次改动，同一次删掉换下的 Python 和它们在文档里的用法）：
  - 38.1：`accept` 分派、`daz-check`、`daz-run --then-check`（现在 `--then` 要 Python），`menu_actions`、`link_g9`、`link_camera`、`quick_send_dialog`、`_real_daz`（连同 `test_real_daz`），`check_load_g9` 和 `check_link_g9`。
  - 38.2：`accept_release`；不用 `dbb_format` 的核对 `check_jcm`、`check_load_graft`、`check_undo_clothing`、`check_undo_timeline`、`light_fit`；只用已是 Rust 的模块的 `check_shape_g9` 和 `check_apply_g9`、`check_erc`（恢复 `--negative`）、`check_hd_order`、`check_probe`。
  - 38.3（29.3 之后）：`check_sliders_g9` 一组（`check_arkit_g9`、`check_arkit_bake_g9`、`check_anim_to_daz_g9`、`check_retarget_to_daz`）、`check_uvsets` 和 `check_export_uvsets`、`make_clothing_probe` 和 `make_undo_job`、`check_scale`、`make_load_probe`。
  - 38.4（29.4 之后）：`make_render_job`、`make_camera_job`、`make_light_job`、`test_render_job`，最后删掉 `test_live_scripts.py`。
- 顺序：根目录第 57 项（daz-run、Windows 辅助、zip 合成一份）之后，免得多出第三份同样的辅助函数；38.3、38.4 另等 29.3、29.4。开工前和 DazBlenderMCP 对一下：它的 `live/mod.rs`（`py_eq`、`py_cmp`、`wait_until`、`read_json`）和 `accept/daz.rs`（`daz_run`、`DazCheck`/`run_steps`、`finish_record`）是否挪进共用的 crate。
- 验收（草稿，待确认）：
  1. 每批 `cargo xtask check` 通过；受影响的实测各跑一次，结果和最后一次 Python 版的记录逐项相同。
  2. 负向对照：每个换过来的核对改坏一处判断时变红。
  3. 换下的 Python 文件、AGENTS.md 命令表和 `acceptance-commands.md` 里的旧用法在同一批删掉；38.4 之后 `tests/` 下只剩 `_support.py` 和调 `bpy` 的 `tests/blender`。
- 代价：每批都要独立 DAZ 实例的实测（重任务）。

### 39. 同一个形态键再发回 DAZ（2026-12-18 起草，同日确认；已完成，2026-12-18）

- 来源：第 31 项实测时发现的原有问题（`platform-facts.md` “Daz: geografts” 一节最后一条，`graft_follow.dsa` 的 `resend_*`）；用户 2026-12-18 决定排成规划项（“已答复”第 55 条），同日确认做法和验收草稿，并提前到根目录第 56 项和 29.3 之前做（第 56 条）。
- 问题：从包载入的形变，`assetUri` 是它的文件；载入器替换过一次它的形变量后，`assetUri` 变成 `#<名字>`，载入器认不出这是自己写的，再发同一个形态键就拒绝（“already a morph ...; rename the shape key”）。内容目录没登记时第三次发送被拒；登记过时 DAZ 随人物载入这个形变，第二次发送就被拒。
- 范围：载入器判断“这是 Ferry 写的形变”改为不只看 `assetUri`（依据开工前先测：形变所在的文件、`DazBlenderBridge` 文件夹、或包里记下的 id），用户自己的同名形变照旧拒绝。
- 验收：
  1. 独立实例里同一个形态键连续发回三次，内容目录登记和不登记各一遍：每次都更新原来的形变，不报错、不多出形变；用户自己的同名形变照旧拒绝。
  2. 负向对照：换回旧的判断时，上面那次被拒。
  3. `cargo xtask check` 通过；第 31 项（`graft_follow.dsa`）和 `tests/link_g9.py` 的实测重跑，结果与改前相同（原写 9.2，用户批准改成 `link_g9`：9.2 的往返包只有姿势预设和滑块值，不经过形变载入，“已答复”第 57 条）。
- 代价：独立 DAZ 实例的实测。
- 完成情况（本地提交 250e644）：
  - 实测（`tests/daz/resend_morph.dsa`，改前载入器 run 20261218-042749）：`assetUri` 除了文件和 `#名字`，场景存盘再读回后还会变成 `<场景>.duf#名字`；每种形式下控制的分组都是文件里的 `/Morphs/DazBlenderBridge`。不登记、每次换内容目录时，旧判断第二次就拒绝（问题一栏只写了第三次）。
  - 改动：`dbb_import.js` 新增 `ferryMorph`：`.dsf` 的 URI 是包里的文件，或结尾是包里记下的资产 id（任何内容目录下同一位置）；其他 URI（`#名字`、场景文件）要求分组是 `/Morphs/DazBlenderBridge`。`graft_follow.dsa` 一处注释跟着改。
  - 验收 1：run 20261218-044135-ResendMorph 61 项全过：固定内容目录、每次换内容目录、登记过的内容目录各连发三次（形变量 ×1、×0.5、×2），存场景读回再发一次（×1.5），每次一个形变、形变量误差不超过 1.2e-7 cm、数值对；用户自己的同名形变（别的文件夹和分组；刚载入、场景里改过、改过后存场景读回）都被拒，形变量不变。约 114 秒。
  - 验收 2：改前的脚本（run 20261218-044348-ResendMorphNeg）19 项失败，都是第一次更新之后和读回之后的发送；另做了一个一律当成 Ferry 的变异版（run 20261218-044600-ResendMorphMut），恰好失败用户形变的 6 项。
  - 验收 3：`cargo xtask check` 通过（190 个 Python 测试 × 3 个 Python，Rust 全过）；`graft_follow.dsa`（run 20261218-044802）48 项全过，`result.json` 除 `resend_*` 外与改前通过的 run 20261218-032411 相同，存的场景只差保存时间和移植短裤上多边形组、材质组的顺序（同一套组），`resend_*` 里宿主和移植物三次都更新成功；`tests/link_g9.py`（run 20261218-045004，Blender 5.2 和 5.3）通过，DAZ 结果与第 34 项时的 run 20261218-040608 只差消息 id、进程号和耗时。`link_g9` 每轮的形变名不同，只走形变第一次载入的路径。
  - 已知局限：形变没改过就随场景存盘时 `assetUri` 是什么没测（走 `.dsf` 那条判断才对）；用户自己的形变若也放在分组 `/Morphs/DazBlenderBridge` 里、URI 又不是 `.dsf`，会被当成 Ferry 的。

## 候选（还没排进规划；2026-12-18 第三次整理）

每轮从这里和规划里待做的项选任务；选中的再起草范围和验收，用户在对话里确认后才排进规划。来源：`docs/安装与使用.md` 第 7 节的已知局限、`docs/调研-2026-12.md` 的需求统计（括号里是第 16 节 2025-09 至 12-16 按不同来源数的需求）、各项记录里留下的问题。编号沿用，做完或排进规划的删去（哪次删了哪条见 `git log -p` 这一节）。

- 规划里待做：见“现状”的顺序。
- 功能：
  2. 灯光从 Blender 回 DAZ（19.3 只做相机；需求 0）。
  3. DAZ 自带衣服的网格平滑在 Blender 里近似：G9 Base Shirt 在一个大幅度姿势下 8038 个顶点里 49 个穿进身体超过 0.1 cm，DAZ 渲染里没有（约 5，多是旁及）。
  4. 色调映射更像 Iray：Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 现在不换算，视图变换不改（19.2 的偏离，“已答复”第 27 条；需求 0；vysokyj/orbis 的笔记有暗角和 Burn Highlights 的换算可参考，调研第 16 节）。
  6. 身材滑块的性能：全勾时导入 1.0 → 3.9 s，只动骨骼的动画 706–808 → 278–284 fps（1–2）。
  7. aniBlock、材质和灯光的动画（现在 aniBlock 要先在 DAZ 里烘成关键帧，材质和灯光动画不导出；约 4）。
  8. 用用户的真实文件核对：面捕录制的左右和头部轴向（9.3 只用合成数据，“已答复”第 13 条；需求 1）；Mixamo FBX 的比例和绑定姿势（第 27 项没有真实文件，FBX 读入记为没实测，“已答复”第 39 条）。都要用户提供文件，只读，不进仓库。
- 精修与简便化：暂无。
- Rust 重构候选（全局约定每轮列出；2026-12-18 重列，按 `git ls-files` 数非空行，和 12-17 的总行数数法不同，不能直接比）：
  - 已排进规划：R1 安装器（第 22 项）、R2 开发工具（第 25 项）、R4 信箱（第 28 项）已完成；R3 交换格式库是第 29 项，29.1–29.3 已完成，剩 `src/dbb_format` 1959 行：29.4 的测试数据 `synth.py` 1920 行、`__init__.py` 39 行；`tools/fake_ifacialmocap.py` 92 行（29.4）；测它们的 `tests/test_{synth,shape_synth,fake_ifacialmocap}.py` 3 个 221 行，29.4 前给 Rust 测试造样本的 `tests/fixture_*.py`、`synth_fixtures.py` 13 个 417 行（2026-12-18 C4 后数）。
  - R5（2026-12-18 排成第 38 项，“已答复”第 54 条）：DAZ 跑完后核对结果和造任务的 `tests/daz/*.py`（26 个，3812 行）；顶层的实测驱动 `accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`、`_support.py`（7 个，902 行）；`tests/test_*.py` 里不测 `dbb_format` 的 `test_live_scripts.py`、`test_real_daz.py`、`test_render_job.py`（3 个，239 行）。都不调宿主 API。用户确认第 29 项范围时定下不放进第 29 项（“已答复”第 46 条）：它们照旧经 Python 接口读包，第 29 项之后可以整块换；驱动和不读包的核对脚本不依赖 R3，也可以先换。29.1 起 `tests/daz/check_erc.py --negative` 停用（靠替换 `formula` 的 Python 函数做负向对照），换 `check_erc.py` 时恢复。
  - 引导：`packaging/install.cmd`、`uninstall.cmd`（只调 `ferry-install.exe`，供双击）。
  - 绝对用不了（要调宿主 API）：DAZ 端脚本 `daz/Scripts`（5799 行，DAZ Script）；插件的其余部分 `DbbPlugin`、`DbbActions`（389 行，DS6 SDK 的 C++/Qt），Rust 信箱库给它们用的 Qt 包装 `DbbMailbox.h`（139 行）和经它调 C 接口的 C++ 测试（127 行）；Blender 扩展 `blender/dbb_bridge`（9220 行，`bpy`）；在 Blender 里跑的测试 `tests/blender`（17552 行 Python）；在 DAZ 里跑的测试（`tests/` 下的 `.dsa` 13966 行、`.js` 241 行）。
  - 已经是 Rust 的：`crates/`（17981 行）、`daz/plugin/mailbox`（1017 行）、`packaging/installer`（3284 行）、`xtask`（3215 行）。
- 已拒绝，不再每轮提：DAZ 4.24 支持（2026-12-04，“已答复”第 2 条）；DazScriptServer（12-05，第 8 条）；写 `.dhdm`（12-05，第 10 条）；DIM 包、extensions.blender.org（12-07，第 15 条）；代码签名、发布告（12-08，第 20 条；发布告是“暂不”）。代码签名那条拒绝时只关系到 DAZ 插件（安装器是第 22 项后来加的）；第 29 项起 Blender 侧整个受 Smart App Control 影响，用户 12-17 确认第 29 项时接受了这个代价（第 46 条），所以不重提，有新证据（例如用户反馈被拦）再议。

## 已答复（用户在对话里选择）

第 1–37、39–45、47、48、50–52 条（已完成各项的答复）在 `docs/ai/agents/history.md` 的“已答复”一节，编号不变（2026-12-11 起挪过去五次，最近一次 2026-12-18 挪去第 36、37、40、43、47、48、50–52 条）；这里留下与第 16 项和进行中的第 29–32、34、35 项有关的第 38、46、49 条，以及本轮的第 53–57 条。

38. 发布（2026-12-16，用户在对话里声明）：“在我要求发布之前，不考虑发布的事”。第 16 项的发布步骤不再排在推送日 2026-12-20，等用户要求时再做；各项的范围和验收里不再安排发布、版本号或发布说明，用发布包做的安装验收（如第 22 项验收 3）照旧。

46. 第 29 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，没选“先不做”。确认的草稿写进第 29 项，包括：新加 PyO3 依赖（只用在 `crates/dbb-format-py`）；编好的模块直接放进扩展包、不用 wheel（对第 29 项原文的偏离）；`tests/daz/*.py` 和 7 个实测驱动不放进第 29 项（候选 R5）；分 29.1–29.4 四批。

49. 第二轮调研之后（2026-12-17，用户在对话里选择）：
   - 顺序：“加做 29.3，排在 32 前”：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0，29.4 留到以后。第 32 项要改在场文件的进程号，碰到 29.3 才换的 `mailbox.py`，按全局约定先换；30、31 不碰 Python 部分，提到 29.3、29.4 之前，是对第 43 条“排在 29 后面”的偏离。没选“照原顺序做完整个 29”和“32 先做，在 Python 里改”。
   - 第 30 项的 DLL 核对：“和发布包里的 DLL 比”（同 `status`），不改安装记录格式；对第 30 项原文“哈希与安装记录是否一致”的偏离（`install.json` 只记路径）。没选“安装记录加 DLL 哈希”。
   - 第 31 项的做法：“按差值设”（先设宿主，再把移植物形变的原始值设成原始值 + 目标值 − 当前值；只有 auto-follow 时等于原文的设 0），对第 31 项原文做法 A 的偏离。没选“照规划设 0”。
   - 新草稿：“33 登记 motion 接口”“34 DAZ Script 重复审计”“35 脚步锁定（先测）”“36 导入无符号缓冲”，四条全选，按对话里的草稿排成第 33–36 项。

53. 2026-12-18 这一轮（用户在对话里选择，规划第三次整理 a1b3bfa 之后）：
   - 本轮任务：“第 56 项 Cargo 工作区（推荐）”“31+34 不等 56 先做”“29.3 格式库第三批”“R5 测试驱动换 Rust”，四项全选。第 56 项是根目录规划的项，由本会话做，开工前告诉 DazBlenderMCP 的会话。“31+34 不等 56 先做”是对第 37 项“根目录第 55、56 项做完之前第 31 项起暂停”的偏离（用户批准）：两项只改 DAZ Script，不碰 crate，和第 56 项碰不上；29.3 改 crate，照旧等第 56 项。R5 还没排进规划，范围和验收起草后经用户在对话里确认再排。
   - 第 30 项：“确认三处，本轮跑验收 2（推荐）”：实现中多做的三处（Blender 扩展是否载入、事件 3077 也查扩展的 `_core.pyd`、脚本不在第一个内容目录时说明在哪）算进范围；验收 2 本轮在真实环境只读跑一次（会启动真实的 Blender 5.2、5.3 读配置，什么都不改），跑前和 DazBlenderMCP 的会话错开重任务。没选“确认三处，验收 2 以后再跑”“先逐条说明三处再定”。
   - 候选清理：“都保留”，功能候选第 2–4、6–8 条原样留着。没选删第 2、3、4 条。
   - 调研：开工前先在 GitHub、X、论坛查（同第 36、40、48 条的做法），结果补进 `docs/调研-2026-12.md` 第 19 节。

54. 第三轮调研之后（2026-12-18，用户在对话里选择；调研第 19 节）：
   - 根目录第 56 项的 release 配置：“默认 release + mcp-release（推荐）”：根清单的 release 保持默认（Ferry 的产物不变），另加继承它的 `mcp-release`，放 DazBlenderMCP 现在的 lto、`codegen-units = 1`、strip，它的发布构建改用这个；写进根目录规划第 56 项。没选“两边共用 mcp 的设置”。
   - R5：“排在根目录 57 之后（推荐）”，分四批，排成第 38 项。没选“56 之后马上做 R5.1/R5.2”“本轮不排”。第 38 项的验收是按全局约定写的草稿，开工前再确认。
   - 29.3：“挪到 29.4（推荐）”：`tools/fake_ifacialmocap.py` 和 `synth` 一起在 29.4 换，对第 29 项分批的偏离（用户批准）。没选“留在 29.3”。
   - 第 34 项：“都不做（推荐）”：只做合并本身，不加检查 `require` 路径和导出名的 xtask，不改 `dbb_export.js` 对没有来源的公式报 “ERC type not supported” 的措辞。没选“只改警告措辞”“加 require 检查”“两样都做”。

55. 第 34 项收尾时（2026-12-18，用户在对话里选择）：
   - PNG 块遍历：“留给第 38 项（推荐）”：剩下的两份 Python（`light_fit.py`、`test_render_job.py`）不合并，第 38 项换成 Rust 时一起处理，是对第 34 项范围的偏离（用户批准）。没选“现在合并”。
   - 第 31 项发现的再发同一形态键被拒：“加成新规划项，排在 29.3 后（推荐）”，排成第 39 项，做法和验收是草稿，开工前确认。没选“本轮在 56 之前先修”“只记为已知局限”。

56. 等根目录第 56 项时（2026-12-18，用户在对话里选择）：DazBlenderMCP 的会话要第 56 项等它的第 63 项提交后再动（约 2.5 小时），29.3 又排在 56 之后；用户选“确认草稿，先做 39”：第 39 项的做法和验收草稿确认，提前到 56 和 29.3 之前做（对第 55 条顺序的偏离，用户批准；第 39 项只改 DAZ Script，不碰 crate 和 Cargo 文件）。没选“不调换，等 56”。

57. 第 39 项的回归（2026-12-18，用户在对话里选择）：“换成 link_g9（推荐）”：验收第 3 条的 9.2 换成 `tests/link_g9.py`（G9 往返时把 Blender 改过的形变送回 DAZ，经过 `loadMorph`），是对确认过的验收的偏离（用户批准）；9.2 的往返包只有姿势预设和滑块值，不经过形变载入。没选“两个都跑”“照原验收”。

## 待答问题

- 第 38 项（R5）的验收草稿：开工前（根目录第 57 项之后）在对话里确认（“已答复”第 54 条只定了顺序和分批）。

其余各条都已答复（见“已答复”和 `history.md`；第 37 项的 AI–AL 在根目录规划）。
