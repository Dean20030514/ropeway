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
- 做完的：第 1–28、30、31、33、34、36、39 项，29.1–29.3，第 16 项只剩发布步骤（暂停）。还没做的：第 32、35 项和 29.4，顺序 32 → 35.0 → 29.4；第 38 项并进根目录 68.3。整体顺序和全部候选看仓库根目录的规划 [`../../../../docs/ai/agents/plan.md`](../../../../docs/ai/agents/plan.md) 开头的两张表；根目录第 67 项把本规划没做完的项挪过去，在那之前本规划照旧有效。做完的项的原文、完成记录和答复在 `docs/ai/agents/history.md`；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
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
- 29.3 的完成记录（C1–C4，和旧版的差异）2026-12-23 挪到了 `history.md`。

### 第 30–32 项（2026-12-17 起草，同日确认）

用户 2026-12-17 在对话里选了候选第 15、9、5 条（“已答复”第 40 条），同日确认对话里的草稿，排在第 29 项之后，按第 30、31、32 项的顺序做（“已答复”第 43 条）。调研见 `docs/调研-2026-12.md` 第 17 节。交换格式预计不变；第 32 项要改 SPEC.md “Mailbox”，开工前先问 DazBlenderMCP。

### 30. 安装器诊断

- 已完成（2026-12-18，80b0991、f13a7e0）：`ferry-install diagnose` 只读检查脚本、插件、DAZ 日志、Blender 扩展、智能应用控制和代码完整性事件；真实环境只读跑过一次，七项都通过。范围、验收和已知局限在 `history.md`。
### 31. Geograft 形变跟随宿主

- 已完成（2026-12-18，4923598），没有偏离：载入后移植物的形变跟着宿主走，不再叠成双倍。实测数字在 `history.md`。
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

- 已完成（2026-12-18，范围 1 887a7ad，范围 2 332ba55），一处偏离（用户批准，“已答复”第 55 条）：剩下的两份 PNG 块遍历不合并，留给第 38 项。原文和对照记录在 `history.md`。
### 35. 套用动作的脚步锁定（先测量）

- 来源：候选第 16 条；调研第 18 节（和 DAZ 相关的需求约 1 处，建议先测现在的滑步）。
- 35.0（本轮只做这一步）：生成已知脚印和着地帧的合成走路 BVH（Mixamo 命名，和第 27 项的合成测试放在一起），套到改了大小腿比例、髋宽、脚长的合成 G9、G8 上，量着地帧脚的水平位移和入地深度（Blender 5.2、5.3）。都 < 1 cm：记为结论，不再做；否则起草 35.1 请用户确认。
- 35.1（凭测量再定，草拟）：`apply_motion` 加 `foot_lock`（默认关，`in_place` 时跳过并提示）；脚踝、脚趾分开检测（高度 < 约 5 cm 且水平速度 < 约 15 cm/s，中值滤波，短于 3 帧的段丢掉），锁在该段平均位置（漂移超过 10 cm 不锁），前后约 0.15 s 平滑过渡，逐帧解析两段 IK（保持原膝盖平面）加防入地；不动髋，不留辅助骨骼和约束，不拉伸腿。计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
- 验收（35.0）：滑步和入地的数字写进记录；负向对照：故意不按髋高缩放时滑步变大。
- 代价：合成测试约一两百行。

### 36. 导入时无符号属性用 `'I'`

- 已完成（2026-12-17），没变快，按验收第 1 条撤回代码；探针 `tests/blender/probe_buffer_formats.py` 和 `platform-facts.md` 里的数字保留，格式表后来用进了 29.2 的整块字节接口。数字和撤回的改动在 `history.md`。

### 37. 并入 DazBlenderMCP

- 两个仓库 2026-12-18 已合成 `DazBlender`，之后照根目录规划的第 66–74 项合成一个产品。本节原文在 `history.md`；这边各裁决（2026-12-05、07、08、17）在对应的根目录项开工时逐条问，问之前照旧有效。
- 重编插件要记得：第一次 `cargo xtask build-daz-plugin` 要给 `--sdk`（或设 `DAZ_SDK_DIR`，SDK 在 `C:\Users\Public\Documents\My DAZ 3D Library\` 下），不给就只编信箱核心和它的测试。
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

### 39. 同一个形态键再发回 DAZ

- 已完成（2026-12-18，250e644）：载入器除了文件路径，也按分组 `/Morphs/DazBlenderBridge` 认出自己写的形变，同一个形态键可以反复发回。原文、实测和已知局限在 `history.md`。
## 候选

2026-12-23 并到仓库根目录规划的“候选”一节（原来的功能候选第 2–4、6–8 条编成 B2–B8），剩下的非 Rust 代码和已拒绝的也列在那里。
## 已答复（用户在对话里选择）

第 1–37、39–45、47、48、50–53、55–57 条（已完成各项的答复）在 `docs/ai/agents/history.md` 的“已答复”一节，编号不变（2026-12-11 起挪过去六次，最近一次 2026-12-23 挪去第 53、55–57 条）；这里留下和还没做的项有关的第 38、46、49、54 条。

38. 发布（2026-12-16，用户在对话里声明）：“在我要求发布之前，不考虑发布的事”。第 16 项的发布步骤不再排在推送日 2026-12-20，等用户要求时再做；各项的范围和验收里不再安排发布、版本号或发布说明，用发布包做的安装验收（如第 22 项验收 3）照旧。

46. 第 29 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，没选“先不做”。确认的草稿写进第 29 项，包括：新加 PyO3 依赖（只用在 `crates/dbb-format-py`）；编好的模块直接放进扩展包、不用 wheel（对第 29 项原文的偏离）；`tests/daz/*.py` 和 7 个实测驱动不放进第 29 项（候选 R5）；分 29.1–29.4 四批。

49. 第二轮调研之后（2026-12-17，用户在对话里选择）：
   - 顺序：“加做 29.3，排在 32 前”：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0，29.4 留到以后。第 32 项要改在场文件的进程号，碰到 29.3 才换的 `mailbox.py`，按全局约定先换；30、31 不碰 Python 部分，提到 29.3、29.4 之前，是对第 43 条“排在 29 后面”的偏离。没选“照原顺序做完整个 29”和“32 先做，在 Python 里改”。
   - 第 30 项的 DLL 核对：“和发布包里的 DLL 比”（同 `status`），不改安装记录格式；对第 30 项原文“哈希与安装记录是否一致”的偏离（`install.json` 只记路径）。没选“安装记录加 DLL 哈希”。
   - 第 31 项的做法：“按差值设”（先设宿主，再把移植物形变的原始值设成原始值 + 目标值 − 当前值；只有 auto-follow 时等于原文的设 0），对第 31 项原文做法 A 的偏离。没选“照规划设 0”。
   - 新草稿：“33 登记 motion 接口”“34 DAZ Script 重复审计”“35 脚步锁定（先测）”“36 导入无符号缓冲”，四条全选，按对话里的草稿排成第 33–36 项。

54. 第三轮调研之后（2026-12-18，用户在对话里选择；调研第 19 节）：
   - 根目录第 56 项的 release 配置：“默认 release + mcp-release（推荐）”：根清单的 release 保持默认（Ferry 的产物不变），另加继承它的 `mcp-release`，放 DazBlenderMCP 现在的 lto、`codegen-units = 1`、strip，它的发布构建改用这个；写进根目录规划第 56 项。没选“两边共用 mcp 的设置”。
   - R5：“排在根目录 57 之后（推荐）”，分四批，排成第 38 项。没选“56 之后马上做 R5.1/R5.2”“本轮不排”。第 38 项的验收是按全局约定写的草稿，开工前再确认。
   - 29.3：“挪到 29.4（推荐）”：`tools/fake_ifacialmocap.py` 和 `synth` 一起在 29.4 换，对第 29 项分批的偏离（用户批准）。没选“留在 29.3”。
   - 第 34 项：“都不做（推荐）”：只做合并本身，不加检查 `require` 路径和导出名的 xtask，不改 `dbb_export.js` 对没有来源的公式报 “ERC type not supported” 的措辞。没选“只改警告措辞”“加 require 检查”“两样都做”。

## 待答问题

- 第 38 项（R5）的验收草稿：开工前（根目录第 57 项之后）在对话里确认（“已答复”第 54 条只定了顺序和分批）。

其余各条都已答复（见“已答复”和 `history.md`；第 37 项的 AI–AL 在根目录规划）。
