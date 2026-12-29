# Ferry 第 11 项：打包、安装和发布

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-07）：11.1（27be1b5）、11.2（2e5a8e8）、11.3（54905e1）、验收（b85d4f4）；范围见“已答复”第 15 条。

## 11. 打包、安装和发布

- 2026-12-05 起编号由 10 改为 11。

- Blender 扩展 zip；DAZ 脚本的安装包（解压到内容目录或 DIM 包，方式待定）；中文 README 和使用说明；许可和第三方声明。
- 验收：在干净的 Blender 配置和独立 DAZ 实例里按说明安装、使用、卸载都正常；发布按全局约定在推送日、经用户批准后做。
- 范围、做法和验收（2026-12-07，用户在对话里选择，见“已答复”第 15 条；依据 `docs/调研-2026-12.md` 第 11 节）：对外名称 Ferry，仓库文件夹、扩展 id `dbb_bridge`、DLL 名、`DBB_*` 变量和各公共接口都不改；一键安装加插件菜单，不做 DIM 包；Blender 扩展只经 GitHub Releases 发布；加 GPLv3 第 7 节链接例外，发布包带预编译的插件 DLL；第一版 0.1.0。子项按顺序，各自提交：
  - 11.1 菜单与版本提示：插件在 `&File/Send To` 下加“Send to Blender...”“Load from Blender...”，运行内容目录里的脚本，找不到时点了弹出说明；两端互相显示对方的插件版本（在线状态里已有），不一致时提示用同一个发布包重装。交换格式和信箱格式不变。
  - 11.2 发布包和安装程序：`tools/build_release.py` 生成 `release/Ferry-<版本>.zip` 和 `.sha256`，包里有 `install.cmd`、`uninstall.cmd`（含 status）、Blender 扩展 zip、DAZ 脚本、插件 DLL、文档、许可、`SHA256SUMS.txt`。安装程序只用 Python 标准库：DAZ 脚本进 DAZ 的第一个内容目录的 `Scripts/DazBlenderBridge`，DLL 进 `plugins`（弹 UAC），本机每个 5.2 起的 Blender 装扩展并启用；哪个程序开着就跳过哪一步；卸载只删自己装的。zip 里另留可手动解压的 `Content` 文件夹。
  - 11.3 文档与许可：中文 `README.md`、`docs/安装与使用.md`（逐个功能写怎么用）、`CHANGELOG.md`；`LICENSE`（GPL-3.0）、`LICENSE-EXCEPTION.txt`、`THIRD-PARTY-NOTICES.md`（含 Qt 的 LGPL 声明）；对外名称换成 Ferry。
  - 验收：
    1. 发布包：Blender 5.3 的 `extension validate` 通过；`SHA256SUMS.txt` 对得上；包里没有 SDK、素材和 `__pycache__`。
    2. 安装程序的单元测试：测试模式下没重定向的步骤拒绝执行；DAZ 或 Blender 开着时跳过对应步骤；卸载不动内容目录里别人的文件和别的扩展；每条守护拿掉后测试变红。
    3. 干净的 Blender 5.2 和 5.3（临时配置）：装后扩展已启用，导入 G9 包与仓库版本逐点相同；卸载后扩展和它的用户数据都没了。
    4. 独立 DAZ 实例加临时内容目录：装后 `File > Send To` 下有两个菜单项；只用装好的文件（不经 `DBB_SCRIPTS`）跑一次 G9 往返（DAZ 发送 → 装好的 Blender 导入 → 回传 → Load from Blender），结果同第 7 项；卸载后脚本都没了。DLL 的卸载只在临时 `plugins` 目录里测，删真实 Program Files 里的 DLL 要用户另批。
    5. 3、4 按《安装与使用》里写的步骤走。
  - 不在验收内：建 GitHub 仓库、推送、发 Release（推送日、经用户批准）；装进用户真实的 DAZ 和 Blender（验收后另问）。新 DLL 按长期同意装进 Program Files 后，用户自己的 DAZ 里也会出现这两个菜单项，脚本装进内容库之前点了只弹说明。

## 完成记录

- 第 11 项（2026-12-07）：已完成，11.1（27be1b5）、11.2（2e5a8e8）、11.3（54905e1）和验收工具（1cf6118）各自本地提交，没有偏离规划。范围、子项、做法和验收已确认（“已答复”第 15 条）。开工前调研见 `docs/调研-2026-12.md` 第 11 节。建 GitHub 仓库、推送、发 Release 和装进用户真实的 DAZ、Blender 不在验收内，另问。
  2026-12-07 用户在对话里同意后，用 `install.cmd --yes`（在 Claude 应用的包外运行）把 0.1.0 装进了真实环境：脚本进第一个内容目录，DLL 本来就是发布包里的（只登记），Blender 5.2、5.3 的真实配置装上并启用扩展，原有扩展仍启用；记录在 `%LOCALAPPDATA%\Ferry\install.json`。装着时菜单检查和发布验收的 DAZ 部分会先拒绝运行（`tests/_real_daz.py`，用户同意这样改）。
  - 验收 1：`python -I tools/build_release.py` 生成 `release/Ferry-0.1.0.zip`，Blender 5.3 的 `extension validate` 通过，审计（无 SDK、DAZ 内容、`__pycache__`，扩展 zip 内同样）和 `SHA256SUMS.txt` 通过；七处版本号一致（含 CHANGELOG 最新一条）。
  - 验收 2：`tests/test_installer.py` 16 个测试通过；11 条守护逐条拿掉后对应测试都变红（测试模式下没重定向的三步各一条、DAZ 和 Blender 开着时跳过、卸载只删没改过的记录文件、不删整个文件夹、不动别的扩展、记录指向内容目录外时拒绝）。
  - 验收 3（run 20261207-071258，`tests/accept_release.py --no-daz`，Blender 5.2.5 和 5.3.0）：解压 zip、`install.cmd`、`install.cmd status`、`uninstall.cmd` 全部退出码 0；装后扩展在偏好设置里已启用、从临时配置加载；导入 G9 包（run 20261207-035222-Sim2 的 pkg-sim，7 个物体、首末两帧共 368512 个顶点位置）与仓库版本逐点相同（最大差 0.0；负向对照：改一个坐标 7e-9 或改材质都判失败）；卸载后脚本、DLL、两个配置的扩展和用户数据、安装记录都没了；用户真实的内容目录、`%LOCALAPPDATA%\Ferry`、两个 Blender 配置的扩展列表和偏好设置、Program Files 的 DLL 前后一致。
  - 验收 4 和 11.1 的菜单实测（run 20261207-072556，`tests/accept_release.py` 完整跑，22 项全过；Program Files 里的 DLL 与发布包里的相同，由用户复制）：独立实例 BxMenuActions 里两个菜单项都在 `File > Send To`（分组 Bridges），映射装好的内容目录前点了记录“没找到”，映射后从装好的文件夹找到脚本（`-noPrompt` 下只记录不运行），插件随即用装好的 `Load from Blender.dsa` 监听测试信箱；
    BxLinkG9 只用装好的文件（不经 `DBB_SCRIPTS`，Blender 用装好的扩展）跑 G9 往返，5.2、5.3 两轮的检查全过，同第 7 项；卸载后脚本、临时 `plugins` 里的 DLL 都没了，两个实例的文件夹和注册表键都已删除。第一次完整跑（run 20261207-071946）有两项检查本身过严，功能都正常：DS 6.26 的 `addContentDirectory(dir, false)` 映射成功也返回 false，改为按 `findFile` 判断；“内容目录不在 work/ 下”一项豁免安装模式故意映射的那个目录（负向对照：多一个 work/ 下的目录、或映射的脚本找不到，仍判失败）。
  - 验收 5：验收工具按《安装与使用》的步骤走：核对 `.sha256`、解压、DAZ 和 Blender 关着时运行 `install.cmd`、`install.cmd status`、在两端使用、`uninstall.cmd`；区别只在测试模式把位置重定向到临时文件夹，并用 `--yes` 跳过确认。没测到的：真的双击 `install.cmd`（确认和暂停）、真实位置下的 UAC 提权、找不到脚本时点菜单弹出的说明框（`-noPrompt` 下 DAZ 遇到对话框会退出）、没有 Python 时改用 Blender 自带 Python 的分支。
  - 对外名称换成 Ferry 的范围：扩展名、导入操作的说明、插件的作者和说明。插件名仍是 “DazBlenderBridge”（测试按它找插件），扩展 id、DLL、`DBB_*`、信箱文件夹、设置键、形变分组和内容目录里的文件夹、DazBlenderMCP 测试比对的报错原文都不改。
