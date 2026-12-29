# mcp 第 45 项：收拾：Ferry 接口清单、清理 `work/`、AGENTS.md 精简

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：收拾：接口清单发给 Ferry（它已收到，记进它的第 25.2、28、29 项）；`work/` 346 处移进回收站，2,084 → 119 MB；AGENTS.md 21,873 → 21,096 字节（`19ba16e`、`38f96ea`）。
- 验收记录：`work/cleanup-20261217.txt`

## 45. 收拾：Ferry 接口清单、清理 `work/`、AGENTS.md 精简

- a. 接口清单：12-17 已发给 Ferry 的会话（进了它的消息队列，没确认读到）：本项目 Blender 端直接用的 `dbb_format.schema`（`FORMAT`、`FORMAT_VERSION`、`is_compatible`）、`dbb_format.dson.DsonError`，`exporter`、`clothing`、`importer` 的函数，实测用的 `dbb_format.package`、`synth`、`axes`、`dson.read_dson`、`schema.py` 里的版本行、`tools/validate.py` 和 `tools/build_blender_ext.py`；请它在 R3（第 29 项）、25.2 之前保留这些名字或先发替代用法。不等它回复。
- b. 清理 `work/`（12-17 共 2.04 GB）：
  - 没被引用的（规划、历史、`acceptance.md`、调研写到的名字，加上被写到的记录里指向的，都算引用）：12-17 算出 68 项、约 89 MB，删掉。
  - 被引用的运行目录（约 1.9 GB）留下记录、日志、截图和渲染图，删掉能由验收重新生成的大文件：导出包 `pkg-*`（里面有 DAZ 授权内容的贴图和网格）、Blender 的 `quit.blend` 和 `temp/`、运行时复制进去的扩展和 `__pycache__`。12-17 按扩展名估约 1.5 GB（`.png` 697 MB 里截图和渲染图要分开，执行时按路径分）。
  - 旧的 Ferry 快照 `bridge-235f91a`、`bridge-db27837`（重跑用 `bridge-e410500`），验收时会重建的 `item24-before`、`item24-scripts`：各自先查有没有被引用。
  - 留着：`bridge-e410500`、`dll-backup`、`real-install`。清单先给用户过目，同意后删，删了什么写进 `work/cleanup-20261217.txt`。
- c. AGENTS.md 精简：“Human decisions”里已被后来的裁决取代的原文（2026-12-05 的“Python standard library only … no `mcp` SDK”、2026-12-10 的 “stay Python” 和 “until item 30 lands … the Python rules above apply”）缩成现行的一句，原文留在 git 历史和 `plan-history.md` 的“已答复”；顺带核对其余条目是否还对得上代码。不改规则的意思。
- 验收：b 删后列出删了什么、腾出多少，`git status` 不变（`work/` 不进仓库）；c 报 `(Get-Item AGENTS.md).Length`，AGENTS.md 的 diff 单独列给用户过目，`test_spec_sync`、`test_license_headers` 照过。
- 完成（2026-12-17）：
  - a：清单 12-17 发出。Ferry 同日回复已收到：记进它规划的第 28、29 项（还有 25.2），没列进它 AGENTS.md 公共接口表的名字也补上了。要换其中任何一个，它会先发文字过来，现在什么都不改。它的第 28 项对应本项目的第 43 项，两边谁先开工，谁就把定下的做法告诉对方。
  - b：删前按引用重算一遍，没被引用的仍是 68 项、89 MB；两个旧 Ferry 快照的提交 `235f91a`、`db27837` 都在 Ferry 的 main 上，`item24-*` 由 `accept_item24.py` 每次重建，所以一并删。被引用运行目录里能重生成的共 274 处、1.87 GB：导出包 78 个 1.39 GB，`temp/` 98 个 380 MB（里面全是 `quit.blend` 和自动保存），`user/extensions` 98 个 103 MB。
    导出包除了 `pkg*`，还包括 Item5a 的 `empty`、Probe9b/9c 的 `exp*`，以及 Blender 端的 `out/*`、`cameras`、`lights`，都是带 `manifest.json` 的交换格式包。清单给用户过目后，用户选“移到回收站（推荐）”。346 处全部移进回收站，没有缺失或失败；`work/` 从 2,084 MB 降到 119 MB，`git status` 不变。清单和结果记在 `work/cleanup-20261217.txt`。
  - c：提交 `19ba16e`，用户看过 diff 后选“提交（推荐）”，AGENTS.md 从 21,873 字节减到 21,096 字节：
    - 12-05 那条去掉了“Python standard library only”，原始脚本默认关挪回八个答复里，删掉两条已经兑现的先后次序（先做哪三个客户端、先 DAZ 后 Blender）。
    - 12-06 撤销那条只留现行结论。
    - 12-07 的“用 Python 绝对路径注册”改成“按绝对路径注册”。
    - 12-10、12-16 改写成已经落地的现状，写明 `pyrun.py` 仍是 Python。
    - 其余条目和代码核对过：写到的路径、安装器的参数和客户端、三个 crate 都对得上。`test_spec_sync`、`test_license_headers` 照过。
