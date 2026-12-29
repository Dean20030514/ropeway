# Ferry 第 2 项：测试驱动

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-04，272d8e5）：`tools/blender_run.py`、`tools/daz_run.ps1`。2026-12-16 第 25.1 项换成 `cargo xtask blender-run`、`cargo xtask daz-run`。

## 2. 测试驱动（Blender 无头运行、DAZ 独立实例）

- Blender：在 5.2 和 5.3 上无头运行测试脚本（`--factory-startup`，临时 `BLENDER_USER_RESOURCES`），退出码表示结果。
- DAZ：在包外启动 `-instanceName Bx<Name>` 独立实例，启动脚本加 `-scriptArg` 执行测试脚本、结果写文件；跑前备份、跑后比对真实配置的 `customactions.dsx` 和 `RecentFiles.txt`；跑完删除实例文件夹和注册表键。试验 DazScriptServer 能否在独立实例里用（端口与用户正在跑的 DAZ 冲突时怎么办）。
- 摸底：DS6 的 DAZ Script 能否读到形变增量、蒙皮权重、骨骼朝向，速度如何（G9 基础网格约 2.5 万顶点）。读不到的项写进规格的已知局限，并据此调整第 3 项。
- 验收：两个驱动各跑通一个冒烟脚本，返回正确结果和退出码；一轮之后没有残留的 `Studio6 [Bx*]` 文件夹和 `Studio6[Bx*]` 键，真实配置文件与跑前一致；摸底结论写进 `docs/ai/agents/live-testing.md`。

## 完成记录

- 第 2 项（2026-12-04）：已完成。
  - Blender 驱动 `tools/blender_run.py`、DAZ 驱动 `tools/daz_run.ps1` 都跑通了冒烟脚本，故意做错的脚本都返回失败；每轮之后没有残留的独立实例文件夹和注册表键。测试脚本经命令行的 .dsa 文件加旁边的 `job.json` 传参，没用 `-scriptArg`（实现细节）。
  - 摸底：形变增量、蒙皮权重、骨骼朝向、旋转顺序、资产 URL、UV、材质都读得到，没有要写进已知局限的项，第 3 项不用调整。G9 读全部权重约 1.8 秒，载入全部 1207 个形变的增量约 5.7 秒。
  - 新发现写进了规格：DAZ 的四元数是 Hamilton 四元数的共轭，骨骼旋转公式已用 4 根摆过姿势的 G9 骨骼核对（`src/dbb_format/rotation.py`）；DAZ Script 的 DzFile 按 Latin-1 写文本，交换包 JSON 一律转义成纯 ASCII。
  - DazScriptServer 能在独立实例里用：用户设置里开着“面板打开时自动启动”，实例自己就会起服务；`/health` 返回 200，不带令牌的 `/execute` 返回 401。它的设置和令牌所有实例共用。
  - 事故：第一次试 DazScriptServer 时测试调用了 `setPort(18899)`，DAZ 关闭时插件把它写回共用设置，用户真实 DAZ 的服务端口从 18811 变成了 18899。经用户在对话里同意，已于同日在包外写回 18811 并读回核对。驱动已改成每轮前后比对这份设置和令牌文件，变了就判失败。
