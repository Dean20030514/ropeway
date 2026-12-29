# Ferry 第 30 项：安装器诊断

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-18，80b0991、f13a7e0）：`ferry-install diagnose` 只读检查脚本、插件、DAZ 日志、Blender 扩展、智能应用控制和代码完整性事件；真实环境只读跑过一次，七项都通过。范围、验收和已知局限在 `history.md`。

## 30. 安装器诊断

- 来源：候选第 15 条（桥的安装和版本问题论坛约 15、GitHub 约 5）。
- 范围：`ferry-install`（Rust，第 22 项）加只读的 `diagnose` 子命令：`plugins` 里有没有 DLL、与发布包里的 DLL 是否相同（同 `status`；原写“哈希与安装记录是否一致”，但 `install.json` 只记路径，2026-12-17 改，用户批准，“已答复”第 49 条）；DAZ 的 `log.txt` 里插件是载入成功还是失败；Smart App Control 的状态（`VerifiedAndReputablePolicyState`），以及 CodeIntegrity 事件 3077 里有没有我们的 DLL；
  脚本是否在 DAZ 的第一个内容目录；每个 Blender 5.2+ 是否装上并启用了扩展。输出中文结论和下一步建议，什么都不改。思路参照 daz-script-server PR #91 的 `verify.py`（AGPL，只借思路），DazBlenderMCP `installer.rs` 里能用的函数照它的写法另写一份。顺带在真实的 `plugins` 文件夹里核对第 22 项留下的问题（DAZ 在 UAC 提示期间启动时）。
- 验收：
  1. 每一项检查在临时目录重定向下（同第 22 项的 `--data`、`--content-dir`、`--daz-plugins`、`BLENDER_USER_RESOURCES`）各有正常、缺失、被拦三种情形的单元测试（`cargo test`）；负向对照：把每项判断改坏一处，测试变红。
  2. 在真实环境只读跑一次（每次先问），结论写进记录。
- 代价：约 300–500 行 Rust；SAC 在本机关着，“被拦”只能用伪造的事件日志测，记为没实测。
- 已完成（2026-12-18）：验收 1 见“进展”一条，验收 2 见下一条。
- 验收 2（2026-12-18，用户在对话里同意本轮跑，“已答复”第 53 条）：从桌面应用的包外（`Win32_Process.Create`）跑 `target\debug\ferry-install.exe diagnose --package release\Ferry-0.4.0`，退出码 0，3.4 s，跑前告诉了 DazBlenderMCP 的会话、当时没有 DAZ 或 Blender 开着。七项都是 ✓：脚本 5 个文件与发布包相同；插件与发布包相同；DAZ 日志里最近一次启动（2026-12-11 10:34:26）载入了插件 0.3.0；
  Blender 5.2、5.3 的扩展已安装、启用并载入；智能应用控制关着；代码完整性最近 0 条拦截。前后核对 227 个文件（安装记录、`plugins` 里两个 DLL、DAZ 日志、两个 Blender 的 `config` 和 `extensions`、真实脚本）的 SHA-256，都没变。发现一处并修正：DAZ 日志那项把 0.4.0 装上之前的那次启动报成 ✓（真实 DAZ 自 12-11 上午起没开过）；改成插件文件比日志新时报 “!”，提示重开 DAZ Studio 才会载入现在的插件（`diagnose.rs` 成功分支加上原来只在“日志没提到插件”时做的时间比较；
  新测试照这次的真实情况造日志，去掉判断时变红，复原后 `cargo test -p ferry-install` 38 + 5 个通过）。修正后没有再在真实环境跑（再跑要另问）。
- 进展（2026-12-17）：验收 1 完成，验收 2 等用户同意。`ferry-install diagnose`（`install.cmd diagnose`）按顺序查脚本、插件、DAZ 日志里最近一次启动、每个 Blender 的扩展、智能应用控制、代码完整性事件 3077，什么都不改，有问题时退出码 1。实现中比范围原文多了三处（2026-12-18 用户确认，算进范围，“已答复”第 53 条）：Blender 一项另查扩展是否载入（`addon_utils.check`：编译模块被拦时扩展启用了却载入不了）；
  事件 3077 也查每个 Blender 扩展的 `_core.pyd`（第 29 项起扩展带编译模块）；脚本不在第一个内容目录、却在别的内容目录里时说明在哪。事件的解析参照 DazBlenderMCP `installer.rs`（其第 29b 项）另写。测试模式下不读真实的 DAZ 设置、DAZ 日志（新加测试用的 `--appdata`）、智能应用控制和事件日志。生产代码约 740 行（diagnose.rs 503 行，win.rs 的注册表和事件日志读取 127 行），比估计多。测试：每项检查正常、缺失、被拦的单元测试，`install.cmd diagnose`（测试模式）；
  改坏 21 处判断，每处都有测试变红，复原后哈希相同；真 Blender 5.2、5.3 在临时配置里实测“载入”判断（默认跳过的集成测试，见 `acceptance-commands.md`）：好的扩展报已载入，`_core.pyd` 换成垃圾后报“已启用，但载入失败”。已知局限：`ferry-install.exe` 没有签名，按 `docs/安装与使用.md` 第 7 节的推断，智能应用控制开着时它本身也运行不了，诊断只在评估模式、杀毒软件或其他策略拦截时帮得上；代码完整性只看最近 200 条拦截事件。
