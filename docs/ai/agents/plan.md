# 规划

> 状态：**已确认（2026-12-04）**，用户在对话里确认（“确认，开始第 1 项”）。同日起草，并写入用户对 4 个问题的答复。

内容来自用户 2026-12-04 在对话里的要求和选择（做 DAZ→Blender、Blender→DAZ 两个插件，两个同时起步，一个仓库放两个），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的地方写成文末的待答问题。

## 目标

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 现状（2026-12-16）

- 没有 Git remote，提交都在本地。第 16 项剩下的发布步骤（0.3.0、0.4.0 两个版本）等用户要求发布时再做：用户 2026-12-16 在对话里声明“在我要求发布之前，不考虑发布的事”（“已答复”第 38 条），原定的推送日 2026-12-20 取消。
- 第 1–21、23、24 项都已完成，提交号见下面各规划项；还没做的是第 16 项的发布步骤（等用户要求）和本轮的第 25.2、26–29 项（2026-12-16 起草，同日确认；25.1 和第 22 项同日完成）。本轮另把 Blender 5.2 从 5.2.5 升到 5.2.6（本机和 CI，“已答复”第 37 条），单独一次改动。各项的范围、做法和验收原文、完成记录（验收数字、偏离、已知局限）和对应的“已答复”在 `docs/ai/agents/history.md`（第 13.1 项起，2026-12-07、12-10、12-11、12-16 四次挪过去）；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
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

- 2026-12-10 加入（“已答复”第 28 条：用户选“排进规划”；全局约定“能用 Rust 就用 Rust”）。2026-12-16 用户在对话里确认草稿（含下面两条补充）和顺序，exe 叫 `ferry-install.exe`（“已答复”第 37 条）。
- 现状：`packaging/install.py`（519 行，只用标准库）由 `install.cmd` 找 Python 3.13 以上运行（`py`、`python`，再找 Blender 自带的）；装 DAZ 脚本、插件 DLL（UAC 提权复制）、每个 Blender 5.2+ 的扩展（调 Blender 命令行），记录在 `%LOCALAPPDATA%\Ferry\install.json`。
- 做法：新建 `packaging/installer/`（一个 Rust crate），编出单个 `ferry-install.exe`，行为与 `install.py` 一一对应：`install`、`uninstall`、`status`，`--package`、`--skip`，测试用的重定向（`--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`），没重定向的步骤照旧拒绝，DAZ 或 Blender 开着时拒绝，提示中文；记录文件格式不变（0.3.0 用 `install.py` 装的能用 exe 卸载）。`install.cmd`、`uninstall.cmd` 改成直接调 exe，不再找 Python。`cargo xtask build-release`（25.1 起替代 `tools/build_release.py`）编 exe（`cargo build --release -j 4`）、放进发布包并核对版本。依赖开工时查最新稳定版。
- 收益：用户不用有 Python（现在没有 Python 也没有 Blender 时装不了）；不再依赖 `chcp` 和 Python 的控制台编码。代价：多一套 Rust 构建（本机有 cargo 1.100.1；CI 要在 Windows runner 上编或交叉编译，耗额度）；exe 和 DLL 一样没有代码签名，SmartScreen 和 Smart App Control 可能拦（文档写明）；约 700–900 行 Rust 替换 519 行 Python。
- 2026-12-16 按全局约定补进草稿（2026-12-11 收紧：重构改完只剩 Rust，不留备用实现）：exe 通过下面验收 1、2 之后，同一次改动里删掉 `install.py`、只测它的 Python 测试、`install.cmd` 里找 Python 的部分，以及 AGENTS.md、`docs/` 里的 Python 用法；候选第 14 条（升级时清掉旧版独有的脚本）一起做。
- 2026-12-16 用户的答复写进草稿（“已答复”第 36 条）：exe 在本机编，CI 只在 ubuntu 上对 Windows 目标跑 `cargo check`、并跑与平台无关的单元测试，不用 Windows runner；`tests/test_installer.py` 先用来证明 exe 与 `install.py` 行为相同，再改写成 Rust 的等价测试（`cargo test`，临时目录重定向），和 `install.py` 一起删掉。另按调研（`docs/调研-2026-12.md` 第 16 节）：crate 放进第 25 项的 Cargo 工作区，`cargo xtask build-release` 编 exe；能复用 DazBlenderMCP 的 Rust 安装器（`rust/src/installer.rs`，同为 GPL-3.0-or-later，同一作者）里提权、找进程、控制台输出的写法，照搬的函数在文件头写明来源；exe 清单用 asInvoker，只为复制 DLL 那一步以参数重启自己并提权（整个以管理员运行时，用别的管理员账号点 UAC 会把 Blender 扩展和记录装进那个账号）；中文经 `WriteConsoleW` 输出，不再要 `chcp`。排在第 25.1 项之后（`build-release` 先是 Rust）。
- 不做：图形界面、自动更新、DIM 包。
- 验收：
  1. `tests/test_installer.py` 的全部场景对 exe 也跑一遍（临时目录重定向），装上的文件、记录文件和退出码与 `install.py` 相同；负向对照：没重定向的步骤、DAZ 开着时都被拒。
  2. 用 `install.py` 装的 0.3.0 记录，exe 能读出并卸载干净。
  3. `tests/accept_release.py` 用新发布包通过（Blender 5.2、5.3，独立 DAZ 实例）。DAZ 部分要真实环境里没有 Ferry 的脚本：先经同意卸掉真实环境的 0.4.0，验收后再装，每步另问（同第 24 项）。
- 验收 1、2 已完成（2026-12-16）：`packaging/installer`（`ferry-install` crate，约 1490 行，测试 680 行）和共用的 `crates/sha256`；`install.py`、`tests/test_installer.py`（16 个测试）已删，改成 25 个单元测试加 4 个经 `install.cmd` 的测试（`cargo test`）；`install.cmd`、`uninstall.cmd` 只调 exe。依赖 serde_json 1.0.157（`preserve_order`，记录的键序不变）、windows-sys 0.101.0。`cargo xtask build-release` 编 exe（`--target x86_64-pc-windows-msvc`）、按 `cargo metadata` 核对 `THIRD-PARTY-NOTICES.md` 的 crate 表、生成 `THIRD-PARTY-LICENSES.txt`，审计要求两者都在，版本核对加上 crate 的版本；CI 加 Windows 目标的 `cargo check`。候选第 14 条一起做：升级时删掉旧记录独有且没改过的脚本（名字不分大小写），改过的留着。验收结果：
  1. 比对脚本把 `test_installer.py` 的 15 个场景和下面两个 0.3.0 场景对 `install.py` 和 release 版 exe 各跑一遍，各在自己的临时目录（`--data`、`--content-dir`、`--daz-plugins`、`--program-files`、`BLENDER_USER_RESOURCES`、`TEMP` 都重定向，真实的 Blender 5.2.6、5.3.1 加一个假的 4.5）：17 个场景的退出码、输出（换行符统一后）、装上的文件和哈希、记录全同；没重定向的三步各被拒、DAZ 或 Blender 开着（用改名的 `PING.EXE` 当替身）时对应的步骤跳过，两边一样；跑前跑后真实环境的记录、脚本、插件和两个 Blender 配置未变。负向对照：把五条守护、升级清理、名字比较、`inside` 判断、提权子命令的文件名检查、记录外目录的拒绝、记录缩进各改坏一处，对应测试都变红（11 处）；`build-release` 的 crate 表核对、依赖种类和工作区成员的筛选、审计要求、版本核对改坏后也都变红（6 处）。
  2. 0.3.0 发布包自带的 `install.py`（与删掉前的相同）装进临时目录后，exe 的 `status` 读出 0.3.0 的记录，`uninstall` 删掉脚本、插件、两个 Blender 的扩展和记录，只剩 Blender 自己的缓存文件（`install.py` 卸载后也一样）；先装 0.3.0 再用 exe 装 0.4.0 再卸载同样干净。
  - 试打发布包（原 0.4.0 包先挪开，打完删掉、放回，哈希核对未变）：审计通过，比原包多 `ferry-install.exe`、`THIRD-PARTY-LICENSES.txt`，少 `install.py`；DLL、脚本、扩展包等 11 个文件与原包相同。打包时发现 `build-release` 按 DLL 的修改时间判断它是否比 `daz/plugin` 新，25.1 只改了两行注释，MSBuild 不重新链接，`build-daz-plugin` 也消不掉这个拦截；改为 `build-daz-plugin` 带 SDK 编完并通过测试后在构建目录写 `built-from-sources.txt`（DLL 的 SHA-256），`build-release` 在它对得上当前 DLL 时用它的时间（去掉哈希核对后测试变红）。
  - 与 `install.py` 的差别：提权时以参数重启 exe 自己（UAC 里显示的是没有签名的 `ferry-install.exe`，不再是 `cmd.exe`）；`inside` 按路径分段比较（`install.py` 比字符串开头，`Scripts2` 会被当成 `Scripts` 里面）；记录里含 `/`、`\`、`:` 或 `..` 的名字跳过不删；命令行不认 argparse 的选项缩写；系统错误的说明文字是 Rust 的；安装中途按 Ctrl+C 不写记录。
  3. 2026-12-16 经用户在对话里同意（“同意，开始验收 3”：用新 exe 卸掉再装回真实的 DAZ 脚本和插件，Blender 不动，UAC 由用户点）：新包照上面的办法试打（原包挪开、打完放回，哈希未变），安装程序都从桌面应用外启动（`Win32_Process.Create`）。
     - 新包的 `uninstall.cmd --skip blender`：真实脚本删掉、记录随之更新；插件一步报“没有删掉”：UAC 点了“是”，提权进程跑完了，DLL 还在，当时 exe 没有带回提权进程的退出码。系统日志（CodeIntegrity、AppLocker、Defender）没有拦截记录，没有进程加载着这个 DLL，Administrators 对它有完全控制权限，也没有 VirtualStore 副本。同一个 exe 的同一条隐藏删除命令从管理员 PowerShell 启动时删掉了它（退出码 0，多弹了一次 UAC）。exe 改为让隐藏命令以系统错误码退出、提示里写出提权进程报告了什么（负向对照：改回只返回 1 时测试变红）。
     - 根因（同日查清）：DazBlenderMCP 的隔离 Daz（`work\daz-runs\20261216-223037-Item34`，22:30:37–22:31:26）正好在这一步（22:30:24–22:31:19）中间启动，加载了 `plugins` 里的这个 DLL。exe 看 Daz 有没有开着是在弹 UAC 之前，Daz 是 UAC 提示弹着时才起来的；被加载的文件谁都删不掉，管理员也一样，Windows 报的是“拒绝访问”，和权限不够时一样（本机实测：正在运行的程序文件删除时报 0x80070005；被加载的文件写入时报“正在使用”）。事后排查时那个 Daz 已经退出，所以什么也没查到。修复：插件一步复制或删除失败、文件还是原样时，再看一次 Daz：开着就把这一步留到以后（“DAZ Studio 正开着：关掉所有 DAZ Studio 后再运行一次”，退出码 0），不再报一个说不出原因的失败。测试 `daz_started_during_the_plugin_step_skips_it` 在 Windows 上让 DLL 变成一个正在运行的程序（PING.EXE 的副本），在 Linux 上用只读文件夹，再模拟 Daz 在 UAC 提示期间启动；整个去掉复查、或三处调用各去掉一处时测试都变红，Daz 没开着时照旧报失败。
     - `install.cmd --skip scripts,blender` 装回插件：提权复制成功，哈希与原来相同。
     - `tests/accept_release.py --zip <新包> --upgrade-from release/Ferry-0.3.0.zip`（run 20261216-223747；第一次启动时有一个别人的 Blender 开着，退出码 2，它退出后重跑）：31 项全过。0.3.0 的 `install.py` 先装，新 exe 原地升级，两个 Blender 的扩展偏好保留，菜单检查和 G9 来回通过，卸载干净，真实环境不变；`BxMenuActions`、`BxLinkG9` 已删，没有新增项。
     - `install.cmd --skip plugin,blender` 装回脚本。前后对比：真实脚本、`plugins` 里 58 个 DLL、两个 Blender 配置都相同；记录内容相同，`scripts` 挪到最后，安装时间变成 2026-12-16 22:40:37。
     - 遗留：修复只在测试里验证过，没有在真实的 `plugins` 文件夹里再跑一次（要再卸装一次真实插件，还要碰巧有 Daz 在 UAC 提示期间启动）。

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
  2. 负向对照：`daz-run` 对 DazScriptServer 设置和令牌的比对、对新增 `Studio6 [*]` 文件夹和注册表键的归属判断，用假快照的单元测试证明会报错（不碰真实设置）；zip 里写错一个 CRC 时 Python 的 `zipfile` 和 Blender 的 `extension validate` 报错。
  3. `git grep` 不再有旧脚本名（`history.md` 等归档文字除外）；CI 的命令在本机跑通（推送日才看 CI）。
- 25.1 已完成（2026-12-16）：`xtask` crate 有 `check`、`blender-run`、`daz-run`、`build-daz-plugin`、`build-release` 五个子命令（`blender_paths.py` 并进 `xtask/src/blender.rs`），旧的六个脚本和 `tests/test_release.py`、`tests/test_blender_paths.py` 已删，它们的 11 个测试改成 `cargo test`（共 30 项）；`build_blender_ext.py` 去掉对 `blender_paths` 的引用，自带 Blender 5.3 的路径规则到 25.2，`ExtensionTest` 暂放 `tests/test_build_blender_ext.py`。验收结果：
  1. 0.4.0 发布包新旧各打一次（`--no-blender-build`，原包先移开、打完放回，哈希核对未变）：文件夹 18 个文件哈希全同，zip 18 项内容全同，只差时间戳（新的固定为 1980-01-01），两边审计都通过；`check` 先跑 `cargo test`，再在三个 Python 下各跑 366 个单元测试（原 375，减去移到 Rust 的 11 个，加 2 个）；`blender-run` 在 5.2.6、5.3.1 跑通 `test_vertex_cache_synth.py`；`daz-run` 跑 `tests/daz/export_no_env.dsa`（实例 NoEnv）退出 0，跑 `tests/daz/probe_paths.dsa` 带 `--then` 退出 1（结果里的两项探测错误与 12-05 旧驱动的那次相同），两次实例文件夹和注册表键都已删、`newItems` 为空、DazScriptServer 设置和令牌未变、`RecentFiles.txt` 已还原；`build-daz-plugin` 编出的 DLL 与旧脚本编的同样大小（108032 字节），C++ 测试 11 项全过，样本过 Python 校验。
  2. 负向对照：假快照单元测试证明共享设置或令牌变了会让运行失败、只认 `Bx<Name>` 为本次实例（`Mc*`、`Zh*`、别的 `Bx*` 只列不删）；把比对、归属判断、CRC 写法或 CRC 检查改坏后对应测试都变红；有 `DAZStudio.exe` 进程时退出 3。zip 写错 CRC：Python 的 `testzip()` 都报错；Blender 的 `extension validate`（5.2.6、5.3.1）只在 `blender_manifest.toml` 的 CRC 错时报错，别的文件 CRC 错照样通过，因为它只读清单（`platform-facts.md` “Zip files”）。这一半验收的前提不成立，记为实测结果，验收措辞待用户确认。
  3. `git grep` 只剩本文件和 `history.md` 里描述被替换脚本的文字；CI 改为装 Rust 稳定版、缓存 `target`、跑 `cargo xtask check --require-blender`，本机跑通，`python -I tools/build_blender_ext.py --zip` 也跑通（`dist` 里的 0.4.0 扩展包先备份、跑完放回）；CI 本身等推送日。

### 26. 精修：Rigify IK 偏差的根因、重复审计

- 26.1 原候选第 13 条：查 10.4 的转换在随机 IK 动画上差约 3 cm 的根因。基线：`tests/blender/apply_shape_g9.py`（G9 `pkg-v1`，随机 Rigify 动画烘到 DAZ 骨骼、重建、转回）在 IK 状态下 l_upperarm 第 6 帧关节差 3.03 cm，FK 0.0027 cm；10.4 实测用的 DAZ 原生动画在 IK 下 ≤ 0.01 cm；没修过（“已答复”第 35 条）。先用合成人物（`test_shape_rigify_synth.py` 那种）在无头 Blender 里复现，再按调研列出的机制逐个对照（第 16 节）。查到后能修就修，修不了记为已知局限，写明数字和原因。修了的验收：随机 IK 动画下 IK 状态的关节与 DAZ 骨骼 ≤ 0.01 cm（10.4 实测 DAZ 原生动画的口径），做不到的部分写明原因；撤掉修复时变红；10.4、21.2b 的合成验收照旧通过。
- 26.2 原候选第 11 条：第 17–21 项新加的代码和测试做一次重复审计（13.2 之后测试约 3.9 万行；2026-12-16 是 4.0 万行：Python 2.64 万，其中在 Blender 里跑的 1.61 万，DAZ Script 1.39 万）：重复的辅助函数（载入 G9 包、顶点和骨骼比对、随机身材和姿势、找 run 目录）、死代码、只用一次的抽象，合并进现有的共享模块（`tests/_support.py`、`tests/blender/_ext.py` 等）。不改行为：`check` 和受影响的合成测试在 5.2、5.3 照旧通过，测试数不减（合并掉的写明）；行数变化写进记录；只改到实机验收脚本的共用部分时跑它们的合成部分，实机部分写明没重跑。

### 27. Mixamo、BVH 动画套到 Genesis

- 2026-12-16 用户在对话里确认草稿，不加脚步锁定；骨骼名表和名字规整先用 Python 写在扩展里，第 29 项时一起换成 Rust（记为偏离）；没有用户的 Mixamo 文件，FBX 读入只按调研处理、记为没实测（“已答复”第 39 条）。

- 来源：候选第 1 条；2025-09 以来论坛约 15 处、GitHub 3 处需求，是候选里最多的（`docs/调研-2026-12.md` 第 16 节）。
- 目标：在 Blender 里把 Mixamo（FBX 或 BVH）和常见 BVH（CMU、DAZ 风格命名）的动画套到 Ferry 导入的 Genesis 9、8、3 上（含手指），烘成 DAZ 骨骼上的关键帧，再用现有的 Blender → DAZ 动画导出（10.2）发回 DAZ；人物有 Ferry 的 Rigify 控制骨架时，用 10.4 的转换放到控制器上（第 26.1 项先查清 IK 的偏差）。
- 做法（照 Diffeomorphic retarget_bvh 的校准办法，用 Blender 自己的导入器、约束和烘焙实现）：
  - 读入用 Blender 自带的导入器（BVH `import_anim.bvh`；FBX 用 5.x 默认的 `wm.fbx_import`，Mixamo 文件的比例和绑定姿势不对时再试旧导入器），不自己解析文件。
  - 认骨骼：骨骼名表（Mixamo，含 `mixamorig`、`mixamorigN:` 和无前缀；CMU；DAZ 风格 BVH；Genesis 9、8、3 本身），按名字自动认；认不出的列在面板里，可手动指定。
  - 校准：把源和目标摆到同一个参考姿势（T 姿势；Genesis 的静止姿势是 A 姿势，自动把上臂、大腿摆到 T），在这个姿势下给每对骨骼建一根辅助骨骼（目标骨骼的朝向，挂在源骨骼下）；目标骨骼用世界空间的复制旋转跟着它，髋部另外跟位置，位移按两边髋高的比缩放；然后烘焙（visual keying）到 DAZ 骨骼，删掉辅助骨骼和约束。一次撤销能撤回。
  - Genesis 8、3 的 Bend/Twist：绕骨骼轴的转动放到 `*Twist` 骨骼上（照 Diffeomorphic 的 `FixGenesis38`）；Genesis 9 的扭转骨骼由 DAZ 的公式驱动，不直接写。
  - 手指：Mixamo 和 Genesis 都是 3 节，拇指单独校准。根运动：保留，或“原地”（去掉水平位移）。
  - Mixamo 没带蒙皮下载的文件没有绑定姿势（静止姿势就是文件里的姿势）：认出时提示改用带蒙皮的下载。
- 不做：脚步锁定和接触修正（toyxyz 那种，以后另议）；面部动画；自己写 BVH 或 FBX 的解析；测试和仓库里放 Mixamo 或 CMU 的文件（只用测试自己生成的数据）。
- 验收：
  1. 合成（5.2、5.3）：测试自己生成 Mixamo 命名、T 姿势、比例接近 Genesis 的源骨架和随机动画（含手指），写成 BVH 再用 Blender 导入，套到合成 Genesis 人物上：每帧每根对应骨骼的世界朝向与按同一校准公式独立算出的参考差 ≤ 0.01°，髋部位移按髋高比缩放（≤ 1e-4 cm）；A 姿势目标上手臂的世界方向与源相同；G8 那种 Bend/Twist 骨骼的扭转只在 `*Twist` 上；同一骨架套回自己（Genesis → BVH → Genesis）每根骨骼 ≤ 0.01°。负向对照：不校准、不缩放、不拆扭转各自变红。
  2. 实测（独立 DAZ 实例，5.2、5.3）：G9 和 G8 Female 从 DAZ 发过来，套上合成的 Mixamo 命名 BVH 和 Blender 从 G9 自身动画导出的 BVH，回传 DAZ：每帧骨骼头与 Blender ≤ 0.001 cm（10.2 的口径）；有 Rigify 时转到控制器后 FK ≤ 0.001 cm（10.4 的口径）。没有真实的 Mixamo 文件：FBX 的读入（比例、绑定姿势）记为没实测。
  3. 套用的用时（30 秒、30 fps 的动画）写进记录。
- 和全局约定的出入（用户批准，“已答复”第 39 条）：除了调 Blender 的部分，不依赖宿主的只有骨骼名表和名字规整（估计几十行），按全局约定应用 Rust；但扩展里要用 Rust，先得有第 29 项的 wheel（按平台编译，SAC 也拦未签名的 `.pyd`）。所以先用 Python 写在扩展里，第 29 项时一起换成 Rust。

### 28. 插件信箱改用 Rust（R4，范围开工前定）

- 范围：`daz/plugin/src/DbbMailbox.*`（259 行，只用 Qt 做文件读写和 JSON，不调 DS6 SDK）改成 Rust 静态库，经 C ABI 链进 DLL；监视、菜单和 DAZ 主线程那部分（DS6 SDK）留在 C++。开工前定：用 `cxx` 还是纯 `extern "C"`，CMake 怎样调 cargo（Corrosion 或自定义命令），CRT 和 panic 处理（Rust 的 panic 越过 `extern "C"` 会直接让 DAZ 退出，要 `catch_unwind`）。DazBlenderMCP 的 C++ 副本 `DbmcpMailbox.*` 怎样跟，写成文字问它的会话。调研的看法是这部分收益小（DLL 构建多一套 Rust，逻辑只有约 200 行），排期按用户的选择不变。

### 29. 交换格式库改用 Rust（R3，范围开工前定）

- 范围：`src/dbb_format`（7759 行，不调 `bpy`），连同 `tools/validate.py`、`tools/fake_ifacialmocap.py`，做成 PyO3 的 Python 扩展模块，以 wheel 打进 Blender 扩展（`blender_manifest.toml` 的 `wheels`、`platforms`，Windows 和 Linux 各一个 abi3 wheel）。开工前先测：照搬现有的列表接口几乎没有收益、可能更慢，要改成整块的字节缓冲接口才快，先做一次对照测量再定范围和分批。已知的代价：Windows 上 Blender 开着时 `.pyd` 被锁，更新扩展会失败（我们的安装器本来就要求关掉 Blender）；Smart App Control 拦未签名的 `.pyd`（与 DLL 相同）；DazBlenderMCP 调这里的公共接口；不在 Blender 里跑的 1.03 万行 Python 测试要一起改写。

## 候选（还没排进规划；2026-12-16 整理）

每轮从这里和规划里待做的项选任务；选中的再起草范围和验收，用户在对话里确认后才排进规划。来源：`docs/安装与使用.md` 第 7 节的已知局限、`docs/调研-2026-12.md` 的需求统计、各项记录里留下的问题。编号沿用，做完或排进规划的删去（2026-12-16 删去第 10 条和“发布”一行：都已在第 23、24 项做完；同日删去第 1 条（第 27 项）、第 11、13 条（第 26 项）、第 14 条（并入第 22 项））。

- 规划里待做：第 16 项的发布步骤（等用户要求，“已答复”第 38 条）；第 22、25–29 项（本轮）。
- 功能：
  2. 灯光从 Blender 回 DAZ（19.3 只做相机）。
  3. DAZ 自带衣服的网格平滑在 Blender 里近似：G9 Base Shirt 在一个大幅度姿势下 8038 个顶点里 49 个穿进身体超过 0.1 cm，DAZ 渲染里没有。
  4. 色调映射更像 Iray：Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 现在不换算，视图变换不改（19.2 的偏离，“已答复”第 27 条）。
  5. 不靠插件 DLL 的接收：Smart App Control 拦下未签名的 DLL 时，DAZ 端改由常驻脚本轮询信箱（2026-12-05 实测 `processEvents()` 循环可行，见 `history.md` 第 7 项）。
  6. 身材滑块的性能：全勾时导入 1.0 → 3.9 s，只动骨骼的动画 706–808 → 278–284 fps。
  7. aniBlock、材质和灯光的动画（现在 aniBlock 要先在 DAZ 里烘成关键帧，材质和灯光动画不导出）。
  8. 面捕用真实录制核对左右和头部轴向（9.3 只用合成数据，“已答复”第 13 条）。
  9. Geograft 上同名形变的滑块联动：DAZ 里宿主和 Geograft 的同名形变是两个滑块，拨宿主的不带动 Geograft（第 8 项的已知局限，`history.md`）。
- 精修与简便化：
  12. 清理 `work/`：27.9 GB、50 个 run 目录的旧实测输出（2026-12-16 量；不进仓库，`history.md` 只记 run 编号；删除前另问）。
- Rust 重构候选（全局约定每轮列出；2026-12-16 按 2026-12-11 收紧后的全局约定重列，行数是仓库里的行数）。12-11 这里写的“`src/dbb_format` 只能是 Python，`tools/` 和 `tests/` 的 Python 测的就是这份参考实现”与收紧后的约定不符：不调宿主 API 的逻辑要用 Rust，以独立程序或 FFI 扩展接入。2026-12-16 用户选“R2→R4→R3 依次排进”：R2 是第 25 项，R4 第 28 项，R3 第 29 项（“已答复”第 36 条）。
  - R1. 安装器 `packaging/install.py`（519 行）：已是第 22 项。
  - R2. 开发工具 `tools/*.py`（8 个，628 行：`check`、`build_release`、`build_blender_ext`、`build_daz_plugin`、`blender_run`、`blender_paths`、`validate`、`fake_ifacialmocap`）和测试驱动 `tools/daz_run.ps1`（264 行）：不调宿主 API，能换。代价小；`validate.py` 只是调 `dbb_format` 的校验，跟着 R3 走；`check.py` 跑的是 Python 单元测试，换了也只是启动器。
  - R3. 交换格式库 `src/dbb_format`（7759 行，其中测试数据 `synth.py` 1717 行）：不调 `bpy`，可做成 Rust 的 Python 扩展模块（PyO3 wheel）打进 Blender 扩展。代价大：扩展从纯 Python 变成按平台编译的 wheel（Windows、CI 的 Linux 各一份），Blender 扩展的 Python 代码频繁调用它，不在 Blender 里跑的 1.03 万行 Python 测试大多测的是它，要一起改写；DazBlenderMCP 也调这里的函数（公共接口）。
  - R4. 插件里的信箱 `DbbMailbox.*`（259 行 C++）：不调 DS6 SDK，可做成 Rust 静态库链进 DLL（DazBlenderMCP 已有 Rust 的 `rust/src/mailbox.rs`）。代价：DLL 构建多一套 Rust；它是与 DazBlenderMCP 共用的核心，改动要发给它的会话。
  - 绝对用不了（要调宿主 API）：DAZ 端脚本 `daz/*.js`、`*.dsa`（5799 行，DAZ Script）；插件的其余部分（`DbbPlugin`、`DbbActions`，389 行，DS6 SDK 的 C++/Qt）；Blender 扩展 `blender/dbb_bridge`（8449 行，`bpy`）；在 Blender 里跑的测试（`tests/blender`，1.61 万行 Python）和在 DAZ 里跑的测试（`tests/*.dsa`，1.39 万行）。
- 已拒绝，不再每轮提：DAZ 4.24 支持（2026-12-04，“已答复”第 2 条）；DazScriptServer（12-05，第 8 条）；写 `.dhdm`（12-05，第 10 条）；DIM 包、extensions.blender.org（12-07，第 15 条）；代码签名、发布告（12-08，第 20 条；发布告是“暂不”）。

## 已答复（用户在对话里选择）

第 1–27、29–35 条（已完成各项的答复）2026-12-11 和 2026-12-16 原样挪到 `docs/ai/agents/history.md` 的“已答复”一节，编号不变；这里留下与进行中的第 16、22 项有关的第 28 条。

28. 2026-12-10 这一轮（用户在对话里选择）：
   - 任务：“做完 19.3 相机回 DAZ”“第 20 项衣服平滑防穿插”“第 21.0 身材滑块探测”。没选“今晚发布 0.3.0”（当天是推送日，本机时间 21:5x）：第 16 项剩下的推送步骤改到下一个推送日 2026-12-20。
   - 精修“瘦身 plan.md”：照 13.1 的做法，第 13–18 项的原文和第 13–19.2 项的完成记录挪进 `history.md`（39.5 KB，原 114 KB；核对脚本确认原文每一行都还在，只有 3 处标题和指针是有意改的）。没选“这轮不做”。
   - Rust 重构候选（全局约定每轮列出）：安装器 `packaging/install.py` 改成 Rust 单文件 exe，“排进规划”，新加第 22 项，排在第 21 项之后（草稿待确认）。没选“不排进规划”。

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

## 待答问题

（没有待答的问题。）

第 1–3、5、6 条（2026-12-11 之前）已答（“已答复”第 20、24、29 条），原第 4 条改为第 1 条；同日新加的第 2–4 条（21.2、第 23–24 项的草稿和验收方式）已答（“已答复”第 34 条），删去。2026-12-16：原第 1 条（第 22 项草稿）、新加的“R2–R4 怎么排”和“第 25–29 项草稿”已答（“已答复”第 36、37 条），删去；第 1 条换成第 27 项，同日已答（第 39 条），删去。
