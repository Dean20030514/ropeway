# 历史记录

做完的规划项的索引，和用户的全部答复。还没做的在 [`plan.md`](plan.md)；每一项的原文（范围、验收、量到的数字、偏离）在 [`archive/`](archive/)，一项一个文件，只作查阅。2026-12-29（第 127 项）从一份 1.3 MB 的文件拆开。

## 怎么查

不用通读：搜一次，读一段。

| 要找的 | 搜什么 |
|---|---|
| 一个规划项 | 在本文件搜 `第 104 项**`、`mcp 22**`、`Ferry 21.2**`（两个星号去掉重名的引用），得到结果、现在在哪和归档文件 |
| 用户的一条答复 | 在本文件搜 `已答复 AQ：`、`mcp 已答复 K：`、`Ferry 已答复 29：` |
| 一项的细节、数字、当时的命令 | 读它的归档文件：`archive/plan-104.md`、`archive/mcp-22.md`、`archive/ferry-21.md` |
| 一个词出现在哪一项 | 在 `docs/ai/agents/archive` 里搜 |
| 一项的日期和提交 | 第 120 项起：日期在归档文件的标题里，提交用 `git log --oneline --grep "item 124"` 找（搜到几个时，看哪个写着这一项）。更早的、mcp 和 Ferry 的，大多写在条目里 |
| 一项的代码 | `git show <提交>`；文件挪过位置，用 `git log --follow -- <路径>` |

编号有三套，各管各的：

| 编号 | 写法 | 归档文件 |
|---|---|---|
| 共用的（第一部分，第 55 项起） | `plan item N`、`root plan item N`；答复按字母 AI–BM | `plan-N.md` |
| mcp（第二部分，part 2，AI 助手，第 1–54 项） | `mcp N`、`mcp plan item N`；答复 1–8 和字母 A–AP | `mcp-N.md` |
| Ferry（第三部分，part 3，互传，第 1–39 项） | `Ferry N`、`Ferry plan item N`；答复 1–57 | `ferry-N.md` |

- 旧注释里不带名字的 `plan item N`（N ≤ 54）是哪一套：`spec/SERVER.md`、`crates/ropeway`、`crates/installer`、`blender/ropeway/ai` 里是 mcp，`spec/FORMAT.md`、`crates/dbb-*`、`daz/scripts`、`blender/ropeway` 其余部分里是 Ferry，别处看那段代码属于哪一半。
- 代码里的 `history.md "已答复" N` 都是 Ferry 已答复 N。归档里的“见‘已答复’第 N 条”指它自己那一套的。
- 一项分成几个子项时（`Ferry 8.2`、`mcp 5a`），原文在上一级的文件里，在文件里再搜 `8.2`。
- 归档里的产品名和路径是当时的：Ferry 就是 DazBlenderBridge（互传），DazBlenderMCP 是 AI 助手；`mcp\`、`bridge\` 是第 73 项之前的两个子目录（文件后来去了哪里：`git log --follow`，或看提交 `14999d4`）；“本文件”“本规划”“本仓库”指当时那一份。旧名 → 新名的表在 `archive/plan-66.md`。
- 不属于某一项的：各轮的来由和引言在 `archive/rounds-plan.md`、`archive/rounds-mcp.md`、`archive/rounds-ferry.md`；用户真实环境里装过的构建在 `archive/real-setup.md`；当时本机的程序和素材库（旧的“现状”）在 `archive/machine.md`；当时没选的候选和拆分时从旧状态里留下的几条在 `archive/kept-notes.md`；从现行文档里挪出来的旧情况（旧提交里的路径、装过的 Blender、DazScriptServer 等）在 `archive/old-state.md`；调研的归档以 `research-` 开头，索引在 [`docs/调研.md`](../../调研.md)。
- 新做完一项时：在下面的索引加一条（编号和结果，不写日期和提交），原文从 `plan.md` 挪进 `archive/plan-N.md`，标题里写完成日期，用户的答复加进“用户的答复”。一行不超过 500 个字符：Claude Code 的 Grep 不显示更长的行。

## 索引：每个做完的规划项

每条：编号、名称，量到的或值得知道的结果，“现在”是今天写着这件事的地方（不是每条都有），最后是原文所在的归档文件。第 119 项及以前的、mcp 和 Ferry 的，大多在名称或子项后面还写着日期和提交。

### 共用（第一部分：合成一个仓库和一个产品，第 55 项起）

代码里写作 `plan item N`、`root plan item N`（N ≥ 55）。第 59–64 项当时在 AI 助手的规划里，也写作 mcp 59–64。

- **第 55 项** 合成一个仓库，行为不变（2026-12-18，`03cf7a5`、`b5167a7`、`32a4a8b`）：两个仓库并列挪进 `DazBlender`，历史都保留。现在：本文件“合并之前的历史”。全文 `archive/plan-55.md`
- **第 56 项** 一个 Cargo 工作区（2026-12-18，`a20627d`）：一个 `Cargo.toml`、`Cargo.lock`、`target\`，加 `mcp-release` 配置；改前改后的产物逐个比过。现在：`Cargo.toml`、`.cargo/config.toml`。全文 `archive/plan-56.md`
- **第 57 项** 两边各一份的代码合成一份（2026-12-18，`5ccb9f1`、`8ddf7d9`、`b7474b9`、`d823578`）：SHA-256、zip、Windows 辅助、`daz-run` 四样；信箱那部分并进第 69 项。原 mcp 43 并在里面。现在：`crates/sha256`、`crates/win`、`xtask/src/zip.rs`、`xtask/src/daz_run`。全文 `archive/plan-57.md`
- **第 58 项** 一套安装程序和发布包：并进第 72 项，原来的写法在 `archive/plan-72.md`
- **第 59 项** AGENTS.md 去重、去旧（2026-12-18，`09dab48`）：22,915 → 22,478 字节。全文 `archive/plan-59.md`
- **第 60 项** 清理 `work/`（2026-12-18，`45e562e`）：5,268 → 313 MB，移进回收站。全文 `archive/plan-60.md`
- **第 61 项** `mailbox.pyd` 只留扩展用的导出（2026-12-18，`c072b1d`）：小 13.5%。那个模块后来并进 `dbb_format`（第 71 项）。全文 `archive/plan-61.md`
- **第 62 项** 要不要让模型用用户的语言回答（2026-12-18）：不加，理由记在全文里（已答复 AO）。全文 `archive/plan-62.md`
- **第 63 项** mcp 46 的遗留（2026-12-18，`ef03e81`）：子进程渲染的像素和本进程相同，没保存的 Cycles 设备设置也传过去，停止宽限 45 → 55 秒。现在：`spec/SERVER.md` B11，`blender/ropeway/ai/renderchild.py`。全文 `archive/plan-63.md`
- **第 64 项** 长调用按 MCP 的 Tasks 扩展回任务（2026-12-23，`9a7076f`；用户那一次 2026-12-24，`96abbfa`、`7b6c09c`）：Claude Code 自己等、自己接着说；原来的 MCP Events 不做（已答复 AV）。现在：`spec/SERVER.md` S22。全文 `archive/plan-64.md`
- **第 65 项** 一个 DAZ 插件、一个 Blender 扩展：并进第 70、71 项
- **第 66 项** 定名字、标识和目录（2026-12-23，`f64c839`）：产品叫 Ropeway；旧名 → 新名的表（标识、文件夹、环境变量 `ROPEWAY_*`、仓库名 `ropeway`）、保留旧名的清单、版本号规则（一个号，从 0.5.0 起）都在全文里。全文 `archive/plan-66.md`
- **第 67 项** 一份规划、一套规则（2026-12-23，`d718eb2`）：全文里有旧规则逐条去了哪里的对照表。全文 `archive/plan-67.md`
- **第 68 项** 开发工具合成一套，分三步，都在 `archive/plan-68.md`：
  - **第 68.1 项** AI 助手实测驱动的共用骨架（2026-12-23，`641c254`；原 mcp 41 第三批）。现在：`xtask/src/live`
  - **第 68.2 项** 两个 `xtask` 合成一个，CI 挪到根目录（2026-12-23，`822bb96`、`43fcfbe`）。现在：`xtask/`、`.github/workflows/ci.yml`
  - **第 68.3 项** 互传的 Python 实测驱动改成 Rust（2026-12-23，`7c7461d`、`387f51d`、`af412c4`、`b586ecd`；原 Ferry 38，R5）。现在：`xtask/src/accept/transfer`
- **第 69 项** 一套信箱（2026-12-23，`6c763b9`、`4704abb`；原第 57 项的信箱部分、mcp 43）：AI 调用和传包共用 `%USERPROFILE%\.ropeway\mailbox`，格式名 `ropeway-mailbox`。现在：`spec/MAILBOX.md`、`crates/mailbox`、`crates/mailbox-c`。全文 `archive/plan-69.md`
- **第 70 项** 一个 DAZ 插件（2026-12-23，`1969e91`、`b5a105c`）：`dsp_Ropeway.dll` 和 `Scripts\Ropeway`，版本 0.5.0。现在：`daz/plugin`、`daz/scripts`。全文 `archive/plan-70.md`
- **第 71 项** 一个 Blender 扩展（2026-12-23，`a4befb2`、`3ac8b6c`、`3ae2f7c`）：标识 `ropeway`，编好的模块只有 `dbb_format`，旧扩展启用着时什么都不做。现在：`blender/ropeway`。全文 `archive/plan-71.md`
- **第 72 项** 一个安装程序和发布包（2026-12-23，`f41ba4e`、`5ea3e41`；原第 58 项、mcp 44）：双击 `ropeway.exe` 出菜单，没有 `.cmd`，检查合成一个 `status`。现在：`crates/installer`、`xtask/src/release`。全文 `archive/plan-72.md`
- **第 73 项** 名字、文档和剩下的挪动（2026-12-23，`14999d4`、`7089361`、`f4de0db`）：按功能分文件夹，三份历史、五份调研各合成一份；全文里有留着旧名字的地方和原因。全文 `archive/plan-73.md`
- **第 74 项** 用户的真实环境换成 Ropeway（2026-12-23 至 24，`2fa218e`、`1d11003`、`0e15450`；原 mcp 53）：六步换装、备份的位置、验收。之后的更新在 `archive/real-setup.md`。全文 `archive/plan-74.md`
- **第 75 项** 修互传和工具里的缺陷（2026-12-24，`63eb86e`）：五处。全文 `archive/plan-75.md`
  - **第 75.5 项** 其中第 5 条：导入、载入做到一半失败时，两边都整个退回。现在：`blender/ropeway/rollback.py`、`daz/scripts/dbb_import.js`
- **第 76 项** 删死代码和重复的代码（2026-12-24，`4629b08`）：约 1,300 行；没删的（相似的测试小函数、旧探测脚本）写了理由。全文 `archive/plan-76.md`
- **第 77 项** `dbb_format` 只留扩展用到的名字（2026-12-24，`d43fe29`）：改掉 2026-12-17“Python 接口的名字不变”（已答复 AW）。现在：`crates/dbb-format-py`，`tests/test_core.py` 看着。全文 `archive/plan-77.md`
- **第 78 项** 剩下的计算换成 Rust（2026-12-24，`8e4cd4e`）：结果逐位相同，动画烘焙 13 → 2 秒。现在：`crates/dbb-format/src/bake.rs`、`drivers.rs`、`sliders.rs`、`calls.rs`。全文 `archive/plan-78.md`
- **第 79 项** Blender 的提示全说中文（2026-12-24，`1e76f5c`）。现在：`blender/ropeway/language.py`，`tests/test_language.py` 看着。全文 `archive/plan-79.md`
- **第 80 项** 少点几下（2026-12-24，`cf04d5e`）：发送对话框重排、进度和取消、没人接的包下次再收，一键发送只在第一次换世界和曝光（已答复 AY）。现在：`daz/scripts/dbb_dialog.js`，`spec/MAILBOX.md` M18、M20。全文 `archive/plan-80.md`
- **第 81 项** 安装程序和文档（2026-12-24，`7ecc03d`）：等开着的程序关掉、找到更多位置的 Blender、使用说明改正。现在：`crates/installer`。全文 `archive/plan-81.md`
- **第 82 项** 跟进 Codex 0.180.0 和 Blender 5.4（2026-12-24，`9a30fbb`）：Codex 自己等长调用；对着录下的会话回放测试。现在：`crates/ropeway/tests/codex.rs`，`spec/SERVER.md` S17、S19。全文 `archive/plan-82.md`
- **第 83 项** 改了体形的人物重发，不丢 Blender 里做的改动（2026-12-24，`58ad050`）。现在：`spec/FORMAT.md`“Shape updates”、`blender/ropeway/resend.py`、`blender/ropeway/sent.py`。全文 `archive/plan-83.md`
- **第 84 项** 送出前在 DAZ 里跑 dForce（2026-12-24，`e068514`）。现在：`daz/scripts/dbb_simulate.js`，`platform-facts.md`“Daz: dForce simulation”。全文 `archive/plan-84.md`
- **第 85 项** DAZ 衣服在 Blender 里不穿进身体（2026-12-24，`94566a4`）：渲染时把衣服的点推到皮肤外。现在：`blender/ropeway/collide.py`，`spec/FORMAT.md`“Mesh smoothing”。全文 `archive/plan-85.md`
- **第 86 项** 清理本机的旧输出（2026-12-24，`9ded1ba`）：用户看过清单后永久删掉 38.8 GB；第 75–86 项共同的规则也在这里。全文 `archive/plan-86.md`
- **第 87 项** 删除、覆盖之前弹表单给用户看（代码 2026-12-25 `6ce6105`，实测 2026-12-29 `5f08d17`、`7d391ed`；已答复 BB）：各客户端显示表单的实测结果。现在：`spec/SERVER.md` S16、S24，`crates/ropeway/src/question.rs`。全文 `archive/plan-87.md`
- **第 88 项** 修独立审查查出的问题，审1（2026-12-24，`4e5d194`、`f4c3628`）：10 处缺陷加 27 处小问题。全文 `archive/plan-88.md`
- **第 89 项** Rust 1.101，`ropeway.exe` 不再依赖 VC++ 运行库（2026-12-24，`61233df`）：静态 CRT、`trim-paths`。现在：`xtask/src/release/mod.rs`、`Cargo.toml`。全文 `archive/plan-89.md`
- **第 90 项** 加 Rigify 骨架时保住姿势，道具挂在拿它的骨骼上（2026-12-24，`25a8722`）：`parent_bone`。现在：`spec/FORMAT.md`“Rules across fields”规则 34、`blender/ropeway/rigify_rig.py`、`blender/ropeway/animation.py`。全文 `archive/plan-90.md`
- **第 91 项** 两个检查（2026-12-24，`9040722`）：HD 细节导入后和 DAZ 一致；Iray 预览的视口截图不带透明底。现在：`tests/blender/check_hd.py`，`spec/SERVER.md` D4。全文 `archive/plan-91.md`
- **第 92 项** Iray 渲染时报进度（2026-12-24，`a854e9b`）。现在：`spec/MAILBOX.md` M21，`spec/SERVER.md` S17、S22。全文 `archive/plan-92.md`
- **第 93 项** MCP 服务器带三份流程说明（2026-12-24，`102f906`）。现在：`spec/skills/`，`spec/SERVER.md` S23。全文 `archive/plan-93.md`
- **第 94 项** 检查提速和清理（2026-12-25，`0a8feeb`）：`cargo xtask check` 各段同时跑，约 50 秒；`blender-run` 可以给文件夹。现在：`xtask/src/check.rs`、`xtask/src/blender_run.rs`。全文 `archive/plan-94.md`
- **第 95 项** 手里拿的东西，不管先选谁都对（2026-12-25，`1dc2671`）：只发姿势、静止导入、挂在发丝头发上都管。现在：`blender/ropeway/animation.py`、`blender/ropeway/update.py`。全文 `archive/plan-95.md`
- **第 96 项** 雕刻送回 DAZ 以后还能接着用（2026-12-25，`23862a6`）。现在：`spec/FORMAT.md`“Sculpts”、`blender/ropeway/sculpts.py`。全文 `archive/plan-96.md`
- **第 97 项** DAZ 里隐藏的，到 Blender 里也隐藏（2026-12-25，`b736671`）。现在：`spec/FORMAT.md`“Hidden things”、`blender/ropeway/hidden.py`。全文 `archive/plan-97.md`
- **第 98 项** 群组和实例（2026-12-25，`586b9d4`）。现在：`spec/FORMAT.md`“Groups and instances”、`blender/ropeway/groups.py`。全文 `archive/plan-98.md`
- **第 99 项** 一批小改动（2026-12-25，`84a50cb`）：dForce 衣服按垂着的样子送、一次导出多个形态键、没存盘的贴图也送。现在：`blender/ropeway/uber.py`。全文 `archive/plan-99.md`
- **第 100 项** 更新已有人物的材质（2026-12-25，`76fd7d1`）。现在：`spec/FORMAT.md`“Material updates”、`blender/ropeway/looks.py`。全文 `archive/plan-100.md`
- **第 101 项** Blender 里做的道具送进 DAZ（2026-12-25，`1c14938`）。现在：`spec/FORMAT.md`“Props”、`blender/ropeway/props.py`，`platform-facts.md`“Daz: props made in Blender”。全文 `archive/plan-101.md`
- **第 102 项** AI 能拨人物的滑块和表情（2026-12-25，`49dae2f`）。现在：`spec/SERVER.md` B23、`blender/ropeway/ai/sliders.py`。全文 `archive/plan-102.md`
- **第 103 项** `search_content` 带缩略图（2026-12-25，`40c6bb3`）。现在：`spec/SERVER.md` S15、`crates/ropeway/src/content.rs`。全文 `archive/plan-103.md`
- **第 104 项** 放到手上（`set_parent`）、存姿势预设（`save_pose`）（2026-12-29，`7274271`，记录 `c98967d`）。现在：`spec/SERVER.md` D20、D21，`platform-facts.md`“Daz: parenting and pose presets”。全文 `archive/plan-104.md`
- **第 105 项** Genesis 8、8.1、3 逐项测，修掉缺陷（2026-12-25，`52278e5`）。现在：`platform-facts.md`“Genesis 8, 8.1 and 3 beside Genesis 9”，`tests/blender/check_generations.py`。全文 `archive/plan-105.md`
- **第 106 项** Rigify 控制骨架支持 Genesis 8、8.1、3（2026-12-29，`a4b67d4`，记录 `277fdc7`）：以 DAZ 的姿势为准（已答复 BC）。现在：`blender/ropeway/rigify_rig.py`。全文 `archive/plan-106.md`
- **第 107 项** 面捕和 ARKit 表情支持 Genesis 8.1、8、3（2026-12-25，`48d032c`）。现在：`spec/FORMAT.md`“ARKit names”，`platform-facts.md`“ARKit names on Genesis 8 and 3”。全文 `archive/plan-107.md`
- **第 108 项** 修独立审查查出的问题，审3（2026-12-29，`12f3c8e`）：T1–T5、A7、F1–F8。全文 `archive/plan-108.md`
- **第 109 项** 对话框再简化（2026-12-29，`3e55dc7`）：dForce 三个勾合成一个列表，导入先选“新人物 / 更新已有的人物”，少用的收进“高级”。现在：`daz/scripts/dbb_dialog.js`、`blender/ropeway/daz.py`。全文 `archive/plan-109.md`
- **第 110 项** 合并重复的规则，两段 Python 换成 Rust（2026-12-29，`9120e4e`）：读工具的精简规则只有一份，道具的网格换算和材质比较挪进 Rust。现在：`spec/SERVER.md` S20、`crates/dbb-format/src/looks.rs`。全文 `archive/plan-110.md`
- **第 111 项** 两个一模一样的人物，只发姿势时按 DAZ 里的名字认（2026-12-29，`768090a`）。现在：`spec/FORMAT.md`“Pose updates”。全文 `archive/plan-111.md`
- **第 112 项** 身上有 Geograft 的人物，发丝也跟着头皮动（2026-12-29，`768090a`）。现在：`blender/ropeway/hair.py`。全文 `archive/plan-112.md`
- **第 113 项** 导入灯光时颜色和 DAZ Studio 一致（2026-12-29，`abea448`；默认开，已答复 BD）。现在：`spec/FORMAT.md`“Lights and environment”、`blender/ropeway/lighting.py`。全文 `archive/plan-113.md`
- **第 114 项** 导出给 Unity、Unreal：一个 FBX（2026-12-29，`2b82fc1`、`7cbf9b2`；已答复 BE）。现在：`spec/ENGINE.md`、`blender/ropeway/engine.py`。全文 `archive/plan-114.md`
- **第 115 项** 导出给 Unity、Unreal：贴图（2026-12-29，`a42b55d`）。现在：`spec/ENGINE.md`“The pictures”、`blender/ropeway/engine_textures.py`。全文 `archive/plan-115.md`
- **第 116 项** DAZ 里动了、但带不过来的，发送时说清楚（2026-12-29，`3f540d9`；只提醒，已答复 BF）。现在：`daz/scripts/dbb_export.js`。全文 `archive/plan-116.md`
- **第 117 项** 带 Rigify 控制骨架的人物：第二次搬动画、删掉再加、改名和复制、改缩放都对（2026-12-29，`6e1ac3b`）。控制骨架和人物顺着约束互找，只在场景里的才算。现在：`blender/ropeway/rig_pair.py`、`rigify_rig.py`。全文 `archive/plan-117.md`
- **第 118 项** DAZ 没开或场景不对时，Blender 发来的包不丢，由 Load from Blender 再给；同名人物不覆盖、不认错（2026-12-29，`01e7330`；并入审5）。现在：`spec/MAILBOX.md` M14、M19、M20，`blender/ropeway/daz.py`，`daz/scripts/dbb_link.js`。全文 `archive/plan-118.md`
- **第 119 项** 导出给 Unity、Unreal：场景一定复原，文件和看到的一样，带不出去的都点名（2026-12-29，`09dd85d`；审7）。形态键在文件里从 0 开始（以前是 100%）。现在：`spec/ENGINE.md`、`blender/ropeway/engine.py`、`engine_textures.py`、`measure.py`。全文 `archive/plan-119.md`
- **第 120 项** 删掉从 Ferry、DazBlenderMCP 换过来的代码：安装程序不再找旧产品，环境变量只剩一个名字，`accept install` 只剩 fresh、window；净删约 1,100 行。全文 `archive/plan-120.md`
- **第 121 项** AI 存姿势、挂到手上：写明是哪个人物，PowerPose 的表情不再丢，可以不带表情，旧文件先挪开再换；锁着、限着的道具不再悄悄跳开；从一只手直接换到另一只手留在原地。全文 `archive/plan-121.md`
- **第 122 项** 一个勾出图像 DAZ：灯光、相机、环境、曝光和正在看的视角一起带；第一次发到新建的 Blender 文件时藏起自带的方块、灯和相机；渲染引擎不是 Cycles 时给一个按钮。全文 `archive/plan-122.md`
- **第 123 项** Blender 侧栏重新排过：发送、连接状态在最上面，面部捕捉单独一个面板；消息分成警告和说明，能展开、能关掉；手动导入和一键发送同一条规则；菜单和提示换成看得懂的话。全文 `archive/plan-123.md`
- **第 124 项** 安装程序把发布包里的文件留在自己旁边：以后换 Blender 版本、补装某一步都不用再找下载的包。全文 `archive/plan-124.md`
- **第 125 项** 同一个人物送了两次时问要不要更新原来那个；发送时的选择记在人物身上；人物摆着姿势也能一键发送衣服。全文 `archive/plan-125.md`
- **第 126 项** 检查从 68 秒降到 46 秒，删掉再也跑不了的验收步骤和没人调用的函数，补“改了哪个工具、跑哪项验收”的表。全文 `archive/plan-126.md`
- **第 127 项** 给 agent 看的文档瘦身（2026-12-29；文2）：做完的项一项一个文件放进 `archive/`，每行不超过 500 个字符，出处能不能找到由 `xtask/src/docs.rs` 的测试看着。全文 `archive/plan-127.md`
- **第 128 项** 删掉没有文件再提到的 103 次隔离 DAZ 测试输出（5.1 GB），`target\debug` 没有动。全文 `archive/plan-128.md`
- **第 129 项** 说明书分成两份：《安装与使用》（上手，17 KB）和《参考》（细节，93 KB）；测试核对「」里的名字。全文 `archive/plan-129.md`
- **第 130 项** 旧版导入的人物用一句话拒绝（`importer.OLDER`），为它留的兼容代码删掉；`accept blender 11-claude` 删掉。全文 `archive/plan-130.md`
- **第 131 项** 每个包各在自己的文件夹里（`link.free_folder`，规则 M20），`Load from Blender` 一次全部载入；内容库里别人的同名文件不覆盖（`ropeway_owner`，`FORMAT.md` "Names in the content library"）；衣服再发一次换掉旧的。全文 `archive/plan-131.md`
- **第 132 项** 发回 DAZ 的形变、姿势、相机、凹多边形和 Blender 里看到的一样；形变的滑块范围跟着换；整个人物挪过，只送姿势时也跟着挪。全文 `archive/plan-132.md`
- **第 133 项** 靠贴图 Alpha 镂空的材质在 DAZ 里也镂空；衣服的材质、UV 图和物体重名不出错；别处有同名旧形变文件时用这次发的。全文 `archive/plan-133.md`
- **第 134 项** DAZ 第一次一键发送不弹框；Blender 一键发送带上所有改过的形态键，发完留在原来的模式；“更新原来那个”连一起来的相机、灯、道具也收掉。全文 `archive/plan-134.md`
- **第 135 项** 安装、更新、卸载只动自己的登记；换文件先写好新的再换上；一处失败不挡别处。全文 `archive/plan-135.md`
- **第 136 项** “检查”先列有问题的，每个带修法；正常的合成一行，没装、没开的合成一行。全文 `archive/plan-136.md`
- **第 137 项** AI 工具不再对没生效的改动报成功；忙一小会儿自动等；睡眠醒来不丢任务；刚装的内容马上搜得到（改到信箱，要换 DLL）。全文 `archive/plan-137.md`
- **第 138 项** 没开细分的道具、盔甲，DAZ 里的硬边在 Blender 里也是硬边；人物、衣服、连在身上的部件不标。全文 `archive/plan-138.md`
- **第 139 项** 给 Unity、Unreal 的文件：贴图不互相覆盖，看不见的面不写，带不进去的都点名，长名字和重名不出错。全文 `archive/plan-139.md`
- **第 140 项** 动画核对的上限改成 0.002 cm；iFacialMocap 的测试不再量真实时间。全文 `archive/plan-140.md`
- **第 141 项** 没人用的代码、重复的检查和过时的话删掉；根 `AGENTS.md` 21,288 → 19,285 字节；实测精度挪到 `accuracy.md`。全文 `archive/plan-141.md`
- **第 142 项** 一键发送不再把 Genesis 9 名字里带 `-` 的 13 个自带表情当成雕刻送回去。全文 `archive/plan-142.md`
- **第 143 项** 互传的 8 处：连发两次时的位置、「Load All」各归各的人物、换衣服时保住挂在上面的东西、道具的文件名、复制品、同名物体、改名后的形态键、动态拓扑的提示。全文 `archive/plan-143.md`
- **第 144 项** AI 工具：中途失败时真的退回原样（曲线、旋转、没打关键帧的数值），驱动器或动画占着的属性不再报成功，贴图按实际用途判断颜色还是数据。全文 `archive/plan-144.md`
- **第 145 项** 引擎导出：带顶点组的修正形态照权重导出，同名材质分得开，叫 root 的骨骼改名；嵌套太深的 JSON 报错而不是让 Blender 退出；超过 63 字节的形变名照样能动。全文 `archive/plan-145.md`
- **第 146 项** 安装程序：换掉别的程序的登记前总会存一份并点名，登记没变就不碰文件，dsh 里关掉的服务器更新后仍是关的，只卸一个 Blender 时不忘记其余的，写记录时等杀毒软件放手。全文 `archive/plan-146.md`
- **第 147 项** 侧栏和对话框少几步：送过的衣服再送不弹对话框，只送了一帧时说一句，「带选项发送...」默认勾上一键会送的，“立即发送”的勾去掉；还修了改过形状的衣服再送、DAZ 仍显示旧网格。全文 `archive/plan-147.md`
- **第 148 项** 对 AI 说“把我的改动送回 DAZ”，一次调用就够：什么都不点名时送侧栏按钮会送的，不写内容目录时存到按钮用的那个，结果写明送了什么、留下什么。全文 `archive/plan-148.md`
- **第 149 项** 道具再发一次，换掉 DAZ 里旧的那个：按包里和节点上的记号认，正好一个才换；DAZ 里的位置、父级、名字和挂着的东西留下，形状和材质用 Blender 的。现在：`spec/FORMAT.md`“Props”。全文 `archive/plan-149.md`
- **第 150 项** DAZ 对话框里少三个勾：全部相机、全部灯光、用这个场景的光都归「Same picture in Blender」，或选中再送；以前记住的设置不再起作用。现在：`daz/scripts/dbb_dialog.js`。全文 `archive/plan-150.md`
- **第 151 项** 去掉「烘焙 ARKit 形态键」按钮：别的软件用导出给 Unity 的 FBX，里面有这 52 个；引擎导出的测试把它们读回来逐个比。改了 Ferry 9.3d。现在：`blender/ropeway/measure.py`、《参考》4.3。全文 `archive/plan-151.md`
- **第 152 项** 说明书和规范里过时的几处改对；`accept` 先编一次服务程序；删掉 `tool-choice-check`。现在：`xtask/src/accept/mod.rs` 的 `server_built`。全文 `archive/plan-152.md`
- **第 153 项** 量了社区报过的四种情况（人物缩放、8.1 的 HD 和两套 UV、Rigify 后的手指滑块、整个挪动），修好两处，两处列成候选。现在：`accuracy.md`、`tests/blender/check_reported.py`。全文 `archive/plan-153.md`
- **第 154 项** 删掉没有文件再提到的 115 次隔离 DAZ 测试输出（3.32 GB，2026-12-29 删的，2026-12-30 核对后归档）。全文 `archive/plan-154.md`
- **第 155 项** 在 Blender 里按过撤销再发，DAZ 里也对：“DAZ 已经有它”的记号另记一份，撤销、重做以后写回去；从 DAZ 来的更新撤销后再发一次，也收得进来。现在：`blender/ropeway/sent.py`、《参考》3.3。全文 `archive/plan-155.md`
- **第 156 项** 同名的链接物体和本地物体、中间改了名的道具、链接物体重开文件以后，都不再认错。现在：`blender/ropeway/sent.py`、`link.py`、《参考》3.7。全文 `archive/plan-156.md`
- **第 157 项** AI 工具 7 处：DAZ 没载入成功时记号退回去，换父级时逐帧留在原位、做不到就拒绝，再发衣服只给一次 `replace`。现在：`spec/SERVER.md` B8、B14、S18。全文 `archive/plan-157.md`
- **第 158 项** 安装程序：Claude Code 的登记没变就不重新登记；换了服务程序照样提醒重开桌面版；`status` 照实说桌面版搬走前的旧配置。现在：`crates/installer/src/clients.rs`。全文 `archive/plan-158.md`
- **第 159 项** 发过的道具再发时直接送，用上次的“存进内容库”选择，结果写明换掉了哪几个；改了第 101、148 项的弹框。现在：《参考》3.2、3.7。全文 `archive/plan-159.md`
- **第 160 项** 「Load from Blender」全部顺利时不弹窗，状态栏写一句带数量的话。现在：`daz/scripts/dbb_link.js` 的 `quietLoad`、《参考》3.6。全文 `archive/plan-160.md`
- **第 161 项** Rigify 骨架照 DAZ 的轴弯：Genesis 9 的手肘从差 1.1 cm 到 0.004 cm，各代手指离 DAZ 的轴 0.7° 以内；以前加的骨架不变。改了用户 2026-12-07 的“自转按 Rigify 的铰链”和第 106 项的“Genesis 9 不动”。现在：`accuracy.md`“手肘和手指的轴”。全文 `archive/plan-161.md`
- **第 162 项** 加了 Rigify 以后手指停在 DAZ 的限位，其余骨头的照旧关。现在：`importer.set_limits`、《参考》7.1。全文 `archive/plan-162.md`
- **第 163 项** 开发测试更快：整套 Blender 测试从 420–490 秒降到 348 秒；`accept` 只组装一次扩展，跑验收时改 Rust 源码不再互相影响。现在：`acceptance-transfer.md`。全文 `archive/plan-163.md`
- **第 164 项** 说明书、README 写明还没有发布、只有源码，以及不装 DAZ SDK 能编出哪些；11 处过时说法改对，约 50 行旧情况挪进 `archive/old-state.md`。全文 `archive/plan-164.md`
- **逆6** 形态键整块读写（2026-12-23，`bc2acb5`、`d859cbd`）：导入、导出按整块字节。现在：`platform-facts.md`“Package reading and import speed”。全文 `archive/plan-逆6.md`
- **逆7** 后台模式下看 3D 视口（2026-12-23，`5a8594b`）：离屏画视口。现在：`blender/ropeway/ai/offscreen.py`，`spec/SERVER.md` B4。全文 `archive/plan-逆7.md`
- **逆8** Blender 的 `--disable-depsgraph-on-file-load`（2026-12-23，`fa2895b`）：量过，不用。全文 `archive/plan-逆8.md`

第 66–74 项、Ferry 35.1、mcp 16、mcp 38、Ferry 16 在规划里剩下的原文（2026-12-24 挪来）按项分开了：在各自的文件里，第 66–74 项共同的那部分在 `archive/rounds-plan.md`，Ferry 35.1 的草稿在 `archive/ferry-35.md`，mcp 16、mcp 38、Ferry 16 在 `archive/mcp-16.md`、`archive/mcp-38.md`、`archive/ferry-16.md`。

### mcp（第二部分，part 2：AI 助手，第 1–54 项）

代码里写作 `mcp plan item N`；`spec/SERVER.md`、`crates/ropeway`、`crates/installer`、`blender/ropeway/ai` 里不带名字的 `plan item N`（N ≤ 54）也是它。第 59–64 项在上一节。规则编号（M、S、D、B）现在在 `spec/MAILBOX.md` 和 `spec/SERVER.md`。

- **mcp 1** 信箱规格和 MCP 服务器核心（2026-12-05，`8adad90`）：在 Windows 上改名认领不互斥，改用独占创建的 `.claim`。现在：M1–M16、S1–S14。全文 `archive/mcp-1.md`
- **mcp 2** DAZ 插件和它的工具脚本，最小可用版（2026-12-05，`9cbe961`、`7af401c`）。现在：D1–D6、`daz/plugin`。全文 `archive/mcp-2.md`
- **mcp 3** Blender 扩展的最小可用版（2026-12-05，`c2ebcd6`）：计时器轮询，后台模式，心跳线程。现在：B1–B6。全文 `archive/mcp-3.md`
- **mcp 4** 常用工具第一批，全文 `archive/mcp-4.md`：
  - **mcp 4a** DAZ：`search_content`、`load_content`、`set_properties`、`create_node`、`frame_camera`、`render_image`（2026-12-06，`841bf75`）。现在：D7–D10、S15
  - **mcp 4b** Blender：`create_object`、`set_properties`、`rename_items`、`set_material`、`frame_camera`、`render_image`、`check_scene`（2026-12-06，`2fcd177`）。现在：B7–B12
- **mcp 5** 和互传联动，全文 `archive/mcp-5.md`：
  - **mcp 5a** DAZ → Blender：`export_to_blender`、`import_daz_package`（2026-12-06，`587d293`）；值为 0 的自动跟随形变留下，用户接受。现在：D11、B13
  - **mcp 5b** Blender → DAZ：`export_to_daz`、`load_from_blender`（2026-12-06，`c7de86c`）；撤销后形变和衣服留下，用户接受。现在：D12、B14
  - **mcp 5c** 动画 DAZ → Blender（2026-12-07，`27d4af9`）
  - **mcp 5d** 动画 Blender → DAZ（2026-12-07，`0025f72`）
- **mcp 6** 发布包、安装、四个客户端的登记、第 7 节许可例外（2026-12-07，`18b79f8`、`0081314`）：真实环境第一次装上，换掉了 DazScriptServer：去掉 Claude Code 在 `E:/game` 的本地登记 `daz`，改写 dsh 的技能 `daz-studio`，删掉 `dsp_DazScriptServer-ds6.26-windows.dll`（备份在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261207\`；它的令牌和注册表设置没动）。现在：`crates/installer`。全文 `archive/mcp-6.md`
- **mcp 7** 并入 mcp 2。`archive/mcp-7.md`
- **mcp 8** 工具说明瘦身（2026-12-07，`6354501`）：DAZ 短 23.6%、Blender 短 21.1%。现在：S9。全文 `archive/mcp-8.md`
- **mcp 9** 常用工具第二批，覆盖和删除要预览加令牌，全文 `archive/mcp-9.md`：
  - **mcp 9a** Blender：`set_world`、`export_file`、`save_file`、`delete_objects`（2026-12-07，`1e21834`）。现在：S16、B15–B18
  - **mcp 9b** DAZ：`set_environment`、`export_file`、`save_scene`、`delete_nodes`（2026-12-07，`35d9446`）。现在：S16、D13–D16
- **mcp 10** 补测 mcp 6 没实测的安装情形（2026-12-07，`b0b5f4a`）：UAC、Python 路径带空格、Cursor、双击安装。全文 `archive/mcp-10.md`
- **mcp 11** 长调用不卡 60 秒（2026-12-07，`179c23a`）：超过 50 秒转后台，`wait_for_job`、进度通知。现在：S17。全文 `archive/mcp-11.md`
- **mcp 12** `send_to_blender`、`send_to_daz` 一次做完导出和导入（2026-12-07，`179c23a`）。现在：S18。全文 `archive/mcp-12.md`
- **mcp 13** 两边的 `set_keyframes`（2026-12-07，`179c23a`）。现在：D17、B19。全文 `archive/mcp-13.md`
- **mcp 14** 工具不分档，改用各客户端的按需载入，卡住每个说明的第一句（2026-12-07，`179c23a`）。现在：S9。全文 `archive/mcp-14.md`
- **mcp 15** 规划、调研和 AGENTS.md 瘦身（2026-12-08，`7d6c041`）。全文 `archive/mcp-15.md`
- **mcp 16** 发布前体检和首次公开发布：体检和预备做完（2026-12-08，`7d6c041`、`a0b54d0`），发布 2026-12-16 暂停。现在：`plan.md` 最后的“暂停”一节。全文 `archive/mcp-16.md`
- **mcp 17** Blender 5.3.1（2026-12-08，`c167ab4`）：核对官方 SHA-256 后替换 5.3.0（待答问题 F）。全文 `archive/mcp-17.md`
- **mcp 18** 代码精简，去掉兼容旧版 Bridge 的分支（2026-12-08，`feef0c0`）。全文 `archive/mcp-18.md`
- **mcp 19** 跟进 Ferry 0.2.0：`simulation`、`without_figure`、`attached_to`、`bridge_version`（2026-12-08，`f8e90c9`）。现在：D11、D12、B13、B14、S18。全文 `archive/mcp-19.md`
- **mcp 20** Codex 的几个对话共用一个服务器进程时，按租约分开（2026-12-08，`e02aa00`、`4503a14`）。现在：S19。全文 `archive/mcp-20.md`
- **mcp 21** DAZ 弹窗可见（2026-12-08，`2663366`、`c46e17a`）：`busy_reason` 带弹窗的标题、正文和按钮，只读不点。现在：M13、S11、D2、B2。全文 `archive/mcp-21.md`
- **mcp 22** 第三批工具：`find_properties`、`set_surface`、`set_modifiers`、`edit_shader`（2026-12-08，`2663366`、`c46e17a`、`d865972`）。现在：D18、D19、B20、B21。全文 `archive/mcp-22.md`
- **mcp 23** 代码第二轮精简，修缺陷 A、C、D，DAZ 颜色按线性 0–1 读写（2026-12-08 至 09，`9a70d95`、`b52cc27`）。现在：D3、D8、D19、S19、B20。全文 `archive/mcp-23.md`
- **mcp 24** 再省 token：共有的话只在 `instructions` 里说一次，读工具的结果去掉默认值（2026-12-08，`af5cf71`、`a1d3689`）。现在：S9、S15、S20。全文 `archive/mcp-24.md`
- **mcp 25** 跟进 Ferry 0.3.0：`update` 和导入结果的 `updated`；随后的相机、灯光、环境（2026-12-08 至 09，`c524579`、`1391de4`、`a672ec6`、`01675b7`）。全文里还有 Ferry 会话的几封来信。现在：D11、B13、S18。全文 `archive/mcp-25.md`
- **mcp 26** 安装自检和排错（2026-12-08 至 09，`de4b08e`、`f59cc2f`）：现在的 `ropeway status`，`crates/installer/src/status.rs`。全文 `archive/mcp-26.md`
- **mcp 27** 用最新 Ferry 全面联测（2026-12-10，`6dec938`）：插件 `ACE111A4` 经同意装进真实 DAZ。全文 `archive/mcp-27.md`
- **mcp 28** 支持 Claude 桌面版（2026-12-11，`17c0416`、`81e67de`）：怎么找在用的配置、量过它不会盖掉安装程序的改动。现在：`crates/installer/src/clients.rs`。全文 `archive/mcp-28.md`
- **mcp 29** 按调研结果简便化，全文 `archive/mcp-29.md`：
  - **mcp 29a** 重启和版本提醒（2026-12-11，`c108b20`）。现在：S21
  - **mcp 29b** 自检报出被 Windows 拦下的 DAZ 插件（2026-12-11，`575b32a`）。现在：`crates/installer/src/status.rs`
  - **mcp 29c** `run_blender_python` 载入了文件时说明（2026-12-11，`edeb293`）。现在：B5
  - **mcp 29d** 中止 DAZ 的 Iray 渲染（2026-12-11，`7241b2c`）：`<id>.stop`、`wait_for_job` 的 `cancel`。现在：M17、S12、S17、D10
- **mcp 30** 服务器和安装程序改写成 Rust，全文 `archive/mcp-30.md`：
  - **mcp 30.1** 服务器（2026-12-11，`d5e5d5a`）。现在：`crates/ropeway`
  - **mcp 30.2** 安装程序和手写的 TOML 解析（2026-12-11，`9ce4977`）。现在：`crates/installer`
  - **mcp 30.3** 发布包直接调 exe，删掉 Python 版（2026-12-11，`add0a98`）
  - **mcp 30.4** 工具定义以 JSON 为源（2026-12-11，`c48faf7`）。现在：`spec/tools-daz.json`、`spec/tools-blender.json`
- **mcp 31** Blender 做的衣服送回 DAZ 可选平滑、面组和内容类型（2026-12-11，`17d8ada`）。现在：B14、D12。全文 `archive/mcp-31.md`
- **mcp 32** Codex 0.177.1，清理 `work/`（2026-12-11，`87e1dd4`）。全文 `archive/mcp-32.md`
- **mcp 33** 跟进身材滑块（2026-12-16，`9a36ff3`）：`sliders` 认身材组，`load_from_blender` 加 `shape`。现在：D11、D12、B14。全文 `archive/mcp-33.md`
- **mcp 34** 相机回 DAZ（2026-12-16，`cd7af55`）。现在：B14、D12。全文 `archive/mcp-34.md`
- **mcp 35** 一次调用做多步改动（batch）：量过不做（2026-12-17，`a208ffb`），模型自己已经并行发调用。全文 `archive/mcp-35.md`
- **mcp 36** 构建和驱动脚本改成 `cargo xtask`（2026-12-17，`8e1b3a6`）。现在：`xtask/`。全文 `archive/mcp-36.md`
- **mcp 37** 黑盒测试和实测驱动改成 Rust（2026-12-17，单元级 `20e6fc7`–`7f92cf1`，实测驱动 `0cc5fcb`–`2865755`）：每批和 Python 版逐条比过。现在：`crates/ropeway/tests`、`xtask/src/accept`。全文 `archive/mcp-37.md`
- **mcp 38** 公开后加 CI：暂停，没做。现在：`plan.md` 最后一节。`archive/mcp-38.md`
- **mcp 39** Blender 5.2.6、Codex 0.178.0、Claude Code 2.1.351（2026-12-16，`54d36bb`）。全文 `archive/mcp-39.md`
- **mcp 40** 工具结果改用紧凑 JSON（2026-12-17，`c2e446a`）。现在：S13。全文 `archive/mcp-40.md`
- **mcp 41** Rust 代码精简，前两批（2026-12-18，`1ec36de`、`7d223ef`）；第三批变成第 68.1 项。全文 `archive/mcp-41.md`
- **mcp 42** Blender 扩展的信箱改成 Rust 模块（2026-12-17，`9350143`、`e7dda2b`）：模块载不进时分三种说明。那个模块后来并进 `dbb_format`（第 71 项）。全文 `archive/mcp-42.md`
- **mcp 43** 两边的信箱核心合一：并进第 57 项，再并进第 69 项。`archive/plan-69.md`
- **mcp 44** 安装程序合一：并进第 58 项，再并进第 72 项。`archive/plan-72.md`
- **mcp 45** 收拾：接口清单、清理 `work/`、AGENTS.md 精简（2026-12-17，`19ba16e`、`38f96ea`）。全文 `archive/mcp-45.md`
- **mcp 46** Blender 渲染可中止（2026-12-17，`2497bb8`）：长的 Cycles 渲染在子 Blender 里跑，经 SIGINT 停下，留半成品。现在：B11、M17、S12、S17、`blender/ropeway/ai/render.py`。全文 `archive/mcp-46.md`
- **mcp 47** Codex 0.179.0、Claude Code 2.1.352（2026-12-17，`c5cb928`）。全文 `archive/mcp-47.md`
- **mcp 48** 文件头检查加上 `.rs`（2026-12-17，`33193c5`）。现在：`xtask/src/license_headers.rs`。全文 `archive/mcp-48.md`
- **mcp 49** 实测时别的会话的 Blender 来去只记一句（2026-12-17，`faba842`）。全文 `archive/mcp-49.md`
- **mcp 50** 子进程渲染时心跳中断：查因（2026-12-17，`5e1515e`、`3bd0718`）：20 次没复现，当初的原因没查清；`ROPEWAY_PRESENCE_LOG` 诊断留着。现在：B2。全文 `archive/mcp-50.md`
- **mcp 51** `apply_motion`：BVH、FBX 动作套到人物上（2026-12-17，`e0af107`）。现在：B22。全文 `archive/mcp-51.md`
- **mcp 52** `test_daz_tools.py` 改成 Rust 测试（2026-12-18，`2543ae2`）。现在：`crates/ropeway/tests/daz_tools.rs`。全文 `archive/mcp-52.md`
- **mcp 53** 真实环境更新：由第 74 项替代。`archive/plan-74.md`
- **mcp 54** Codex 的 Code Mode 能不能绕过预览（2026-12-24，`419aaa3`）：结果表和各客户端的表现在全文里；之后用第 87 项的表单解决。全文 `archive/mcp-54.md`

### Ferry（第三部分，part 3：互传，第 1–39 项）

代码里写作 `Ferry plan item N`、`Ferry item N`；`spec/FORMAT.md`、`daz/scripts`、`crates/dbb-*`、`blender/ropeway` 其余部分里不带名字的 `plan item N`（N ≤ 39）也是它。`platform-facts.md` 的小节标题里写着每一节量自哪一项。

- **Ferry 1** 交换格式 v0 和 Python 公共库（2026-12-04，`272d8e5`）。现在：`spec/FORMAT.md`、`crates/dbb-format`。全文 `archive/ferry-1.md`
- **Ferry 2** 测试驱动：无头 Blender、独立 DAZ 实例（2026-12-04，`272d8e5`）。记着 DazScriptServer 端口那次事故。现在：`live-testing.md`、`xtask/src/daz_run`、`xtask/src/blender_run.rs`。全文 `archive/ferry-2.md`
- **Ferry 3** DAZ → Blender 最小可用版（2026-12-05，`6a2eab6`；口径见 Ferry 已答复 5）。现在：`daz/scripts/dbb_export.js`、`blender/ropeway/importer.py`。全文 `archive/ferry-3.md`
- **Ferry 4** Blender → DAZ 最小可用版：形变 `.dsf`、姿势 `.duf`（2026-12-05，`0b57f95`）。现在：`blender/ropeway/exporter.py`、`daz/scripts/dbb_import.js`。全文 `archive/ferry-4.md`
- **Ferry 5** 材质还原（2026-12-05，`6dad263`）。现在：`crates/dbb-format/src/material.rs`、`blender/ropeway/shading.py`。全文 `archive/ferry-5.md`
- **Ferry 6** 修正形变随姿势走，Rigify 控制骨架（2026-12-05，`d95f05c`）。现在：`spec/FORMAT.md`“Controls”、`blender/ropeway/rigify_rig.py`。全文 `archive/ferry-6.md`
- **Ferry 7** 一键发送：本机信箱加自己写的插件（2026-12-05，`278851d`、`029c519`）。现在：`spec/MAILBOX.md`、`daz/plugin`、`blender/ropeway/link.py`。全文 `archive/ferry-7.md`
- **Ferry 8** 服装、Geograft、头发、HD 形变，全文 `archive/ferry-8.md`：
  - **Ferry 8.1** Geograft 与隐藏面（2026-12-05，`cbc2822`）。现在：`spec/FORMAT.md`“Geografts”
  - **Ferry 8.2** 头发和外壳（2026-12-05，`8d52998`、`0faa631`、`7f1afdf`、`7e0d0cc`、`1533422`；验收见 Ferry 已答复 11）。现在：`spec/FORMAT.md`“Shells”“Strands”、`blender/ropeway/hair.py`
  - **Ferry 8.3** HD 形变和置换贴图（2026-12-05，`a704886`、`ce672ac`）。现在：`spec/FORMAT.md`“HD shapes”“Displacement maps”、`blender/ropeway/hdshape.py`
  - **Ferry 8.4** Blender 做的衣服回 DAZ（2026-12-06，`fa0ce98`）。现在：`spec/FORMAT.md`“Clothing”、`blender/ropeway/clothing.py`
- **Ferry 9** 可调表情滑块，全文 `archive/ferry-9.md`：
  - **Ferry 9.1** 滑块和它的求值（2026-12-06，`a81ed57`、`2b65d2a`）。现在：`spec/FORMAT.md`“Sliders”、`crates/dbb-format/src/sliders.rs`
  - **Ferry 9.2** 滑块值回 DAZ（2026-12-06，`a144ebf`）。现在：`platform-facts.md`“Slider values back to Daz”
  - **Ferry 9.3** ARKit 52 名字层，分 9.3a–9.3d（范围和验收见 Ferry 已答复 13）
  - **Ferry 9.3a** 名字层（2026-12-06，`5d96d81`）。现在：`spec/FORMAT.md`“ARKit names”、`crates/dbb-format/src/arkit.rs`
  - **Ferry 9.3b** 导入面捕录制（2026-12-06，`910000d`）。现在：`crates/dbb-format/src/facecap.rs`
  - **Ferry 9.3c** iFacialMocap 实时驱动（2026-12-06，`b316273`）。现在：`blender/ropeway/live.py`
  - **Ferry 9.3d** 烘出 52 个 ARKit 形态键（2026-12-06，`0d147da`）。第 151 项去掉了按钮：导出给 Unity 的 FBX 里有这 52 个
- **Ferry 10** 动画双向，全文 `archive/ferry-10.md`：
  - **Ferry 10.1** DAZ → Blender 逐帧（2026-12-07，`ee1dab9`）。现在：`spec/FORMAT.md`“Animation”、`blender/ropeway/animation.py`
  - **Ferry 10.2** Blender → DAZ 逐帧（2026-12-07，`205002e`）。现在：`platform-facts.md`“Daz: animation from Blender”
  - **Ferry 10.3** dForce 结果 → 顶点缓存（2026-12-07，`b245c4a`）。现在：`spec/FORMAT.md`“Vertex caches”
  - **Ferry 10.4** DAZ 动画转到 Rigify 控制器（2026-12-07，`dfc22fb`）。现在：`platform-facts.md`“Rigify and Daz animation”
- **Ferry 11** 打包、安装和发布（2026-12-07，`b85d4f4`；范围见 Ferry 已答复 15），全文 `archive/ferry-11.md`：
  - **Ferry 11.1** 插件的菜单项和版本提示（2026-12-07，`27be1b5`）
  - **Ferry 11.2** 发布包和安装程序（2026-12-07，`2e5a8e8`），后来由 Ferry 22、第 72 项换掉
  - **Ferry 11.3** 文档和许可（2026-12-07，`54905e1`）
- **Ferry 12** 使用简便化，版本 0.2.0，全文 `archive/ferry-12.md`：
  - **Ferry 12.1** 一键发送沿用上次的设置（2026-12-07，`ff2a7ac`、`227697a`）。现在：`daz/scripts/dbb_link.js`
  - **Ferry 12.2** 存进包里写明的内容目录，不再问（2026-12-07，`af3b8fc`）。现在：`daz/scripts/dbb_import.js`
  - **Ferry 12.3** Blender 一侧更顺手（2026-12-07，`b788ba6`）
  - **Ferry 12.4** 只送衣服或头发，挂到已有的人物上（2026-12-07，`5980142`、`0497b0a`）。现在：`spec/FORMAT.md`“Fitted to a figure not in the package”
- **Ferry 13** 文档与代码精修，全文 `archive/ferry-13.md`：
  - **Ferry 13.1** 拆规划和 live-testing（2026-12-07，`5e237e2`）
  - **Ferry 13.2** 代码和测试精简（2026-12-08，`bf7dd7c`）
- **Ferry 14** 增量更新已有人物，全文 `archive/ferry-14.md`：
  - **Ferry 14.1** 人物带 Rigify 骨架时照常挂衣服（2026-12-08，`08ad548`）
  - **Ferry 14.2** 只发姿势和动画（2026-12-08，`4b242d6`）。现在：`spec/FORMAT.md`“Pose updates”、`blender/ropeway/update.py`
  - **Ferry 14.3** 补发滑块组（2026-12-08，`25cf64e`）。现在：`spec/FORMAT.md`“Slider updates”
- **Ferry 15** 性能与包体积，数字在 `platform-facts.md`“Package reading and import speed”，全文 `archive/ferry-15.md`：
  - **Ferry 15.1** 读包时整块校验（2026-12-08，`2dc0b9b`）
  - **Ferry 15.2** 建网格用 float32 缓冲（2026-12-08，`cb29ccb`）
  - **Ferry 15.3** 大数组改存二进制（2026-12-08，`68de911`；偏离见 Ferry 已答复 19）。现在：`spec/FORMAT.md`“Array files”
  - **Ferry 15.4** DAZ 导出：形变一次备好，权重读得更快（2026-12-08，`5328150`）
  - **Ferry 15.5** DAZ 导出：形变增量读得更快（2026-12-08，`8846f9c`）
- **Ferry 16** 发布到 GitHub 的准备：准备做完，发布 2026-12-16 暂停（Ferry 已答复 38）。现在：`plan.md` 最后一节。全文 `archive/ferry-16.md`：
  - **Ferry 16.1** CI 和 Linux 上的 Blender 路径（2026-12-08，`5e6a861`）
  - **Ferry 16.2** 问题表单、SECURITY、CONTRIBUTING（2026-12-08，`cc9bfa0`）
  - **Ferry 16.3** 0.3.0 发布包（2026-12-08，`05d54da`），没有公开发布
  - **Ferry 16.4** 源文件许可头（2026-12-08，`4dd1899`；Ferry 已答复 22）
- **Ferry 17** 精度修正，全文 `archive/ferry-17.md`：
  - **Ferry 17.1** 导出材质用到的每个 UV 集（2026-12-08，`758cf5e`）。现在：`platform-facts.md`“Daz: UV sets”
  - **Ferry 17.2** 姿势预设写用户自己的值（2026-12-08，`70fa29e`）：`AssetEntry.shown`，格式 0.12。现在：`spec/FORMAT.md`“AssetEntry”
  - **Ferry 17.3** 关节限位（2026-12-08，`6aeb0bd`）。现在：`spec/FORMAT.md`“Limits”，`platform-facts.md`“Joint limits in Daz and Blender”
  - **Ferry 17.4** Rigify 手指扭转、拇指挂在手上（2026-12-09，`5f2bab0`；万向锁附近稳定分解 `12d0cfe`）。现在：`blender/ropeway/rigify_rig.py`
- **Ferry 18** 材质校准，数字在 `platform-facts.md`“Iray materials in Blender”，全文 `archive/ferry-18.md`：
  - **Ferry 18.1** 样板场景和按镂空算的遮罩（2026-12-09，`6503c64`）
  - **Ferry 18.2** 配方版本 2（2026-12-09，`549bf72`、`434907b`；三处偏离见 Ferry 已答复 25）。现在：`crates/dbb-format/src/material.rs`
- **Ferry 19** 相机与灯光，全文 `archive/ferry-19.md`：
  - **Ferry 19.1** 相机 DAZ → Blender（2026-12-09，`d46cccb`、`f9856ed`）。现在：`spec/FORMAT.md`“Cameras”，`platform-facts.md`“Cameras”
  - **Ferry 19.2** 灯光、环境、色调映射（2026-12-09，`32484a5`、`dbdaea3`、`ede25bd`；偏离见 Ferry 已答复 27）。现在：`spec/FORMAT.md`“Lights and environment”、`blender/ropeway/lighting.py`
  - **Ferry 19.3** 相机 Blender → DAZ（2026-12-09 至 10，`a2dcc68`、`6bfb697`）。现在：`blender/ropeway/cameras.py`，`platform-facts.md`“Daz: cameras from Blender”
- **Ferry 20** Blender 做的衣服：平滑与防穿插（2026-12-10，`6bf028e`、`db27837`；Ferry 已答复 29）。现在：`spec/FORMAT.md`“Mesh smoothing”，`platform-facts.md`“Daz: mesh smoothing”。全文 `archive/ferry-20.md`
- **Ferry 21** 身材滑块可调，全文 `archive/ferry-21.md`：
  - **Ferry 21.0** 探测 G9 的身材控制（2026-12-10，`32bab13`）。现在：`platform-facts.md`“Daz: shape (`/Actor`) controls”
  - **Ferry 21.1** 身材滑块在 Blender 里可调（2026-12-11，`6b6ae58`；容差见 Ferry 已答复 30–32）。现在：`spec/FORMAT.md`“Sliders”、`blender/ropeway/shapes.py`
  - **Ferry 21.2** 应用到静止姿势，实机验收和修正（2026-12-11，`3b78ceb`；Ferry 已答复 35、41）
  - **Ferry 21.2a** 应用身材（2026-12-11，`235f91a`）
  - **Ferry 21.2b** Rigify 原地重建（2026-12-11，`00ec22b`）
  - **Ferry 21.2c** 身材回 DAZ 成预设（2026-12-11，`372cfca`）
- **Ferry 22** 安装器改用 Rust（2026-12-16，`00696ae`、`dd04458`、`a7e4726`；原候选第 14 条并入）：后来并进第 72 项。现在：`crates/installer`。全文 `archive/ferry-22.md`
- **Ferry 23** `live-testing.md` 瘦身，验收命令挪出（2026-12-11，`f6e90c2`）。现在：`acceptance-transfer.md`。全文 `archive/ferry-23.md`
- **Ferry 24** 0.4.0 发布准备（2026-12-11，`e410500`、`929b3a4`、`cce18cd`）：没有公开发布，装进过真实环境。全文 `archive/ferry-24.md`
- **Ferry 25** 开发工具改用 Rust，全文 `archive/ferry-25.md`：
  - **Ferry 25.1** 六个脚本换成 `cargo xtask`（2026-12-16，`79b920e`；验收措辞见 Ferry 已答复 40）。现在：`xtask/`，`platform-facts.md`“Zip files: what checks a CRC”
  - **Ferry 25.2** 扩展的组装换成 `build-blender-ext`（2026-12-17，`065e34b`、`964b7a9`）。现在：`xtask/src/blender_ext.rs`
- **Ferry 26** 精修，全文 `archive/ferry-26.md`：
  - **Ferry 26.1** Rigify IK 偏差的根因（2026-12-17，`adef5b1`）：先放主控制器；限值见 Ferry 已答复 41、42。现在：`platform-facts.md`“Rigify and Daz animation”
  - **Ferry 26.2** 合并重复的测试和产品代码（2026-12-17，`6a4d0a5`、`94b380c`、`e28654d`）
- **Ferry 27** Mixamo、BVH 动画套到 Genesis（2026-12-17，`bdf9f3d`；偏离见 Ferry 已答复 44）。现在：`blender/ropeway/motion.py`、`crates/dbb-format/src/retarget.rs`，`platform-facts.md`“Motion files”。全文 `archive/ferry-27.md`
- **Ferry 28** 插件信箱改用 Rust（2026-12-17，`0fe88a0`、`e075868`）。现在：`crates/mailbox-c`（第 69 项合并）。全文 `archive/ferry-28.md`
- **Ferry 29** 交换格式库改用 Rust（范围见 Ferry 已答复 46），全文 `archive/ferry-29.md`：
  - **Ferry 29.1** 第一批，和旧版的差异见 Ferry 已答复 47（2026-12-17，`7262f13`、`f788062`、`6c6ef6f`）
  - **Ferry 29.2** `schema`、`package` 等，整块字节接口（2026-12-17，`7585a11`、`b0cc0af`、`2a36c8d`）
  - **Ferry 29.3** 其余模块，C1–C4，每批和旧版的差异（2026-12-18，`75019ac`、`4472a86`、`22e9923`、`d49eb15`）
  - **Ferry 29.4** `synth` 和假手机，`dbb_format` 变成编好的模块（2026-12-23，`3047313`、`f9d936c`）。现在：`crates/dbb-synth`、`crates/dbb-format-py`
- **Ferry 30** 安装器诊断（2026-12-17 至 18，`80b0991`、`f13a7e0`）：并进 `ropeway status`（第 72 项）。全文 `archive/ferry-30.md`
- **Ferry 31** Geograft 形变跟随宿主，不叠成双倍（2026-12-18，`4923598`）。现在：`daz/scripts/dbb_import.js`。全文 `archive/ferry-31.md`
- **Ferry 32** 不靠插件 DLL 的接收端：不做（2026-12-23，已答复 AU），做法要点留着。`archive/ferry-32.md`
- **Ferry 33** 登记 `motion` 公共接口（2026-12-17，`d5c8de4`）。全文 `archive/ferry-33.md`
- **Ferry 34** DAZ Script 的重复合成一份（2026-12-18，`887a7ad`、`332ba55`；Ferry 已答复 55）。现在：`daz/scripts/dbb_util.js`。全文 `archive/ferry-34.md`
- **Ferry 35** 套用动作的脚步锁定，全文 `archive/ferry-35.md`：
  - **Ferry 35.0** 量脚步滑动（2026-12-23，`dd08a85`）：最差 2.16 cm。现在：`tests/blender/check_foot_slide.py`
  - **Ferry 35.1** 脚步锁定的草稿：搁着，在 `plan.md` 的“搁着的”表里
- **Ferry 36** 导入时无符号属性用 `'I'`（2026-12-17，`3b921db`）：没变快，代码撤回，格式表用进了 29.2。全文 `archive/ferry-36.md`
- **Ferry 37** 并入 DazBlenderMCP：按第 55–58、66–74 项做。`archive/ferry-37.md`
- **Ferry 38** 测试驱动改用 Rust（R5）：并进第 68.3 项。`archive/plan-68.md`
- **Ferry 39** 同一个形态键可以反复发回 DAZ（2026-12-18，`250e644`）。现在：`daz/scripts/dbb_import.js`。全文 `archive/ferry-39.md`

## 用户的答复

原话和当时的记录，编号和文字都没有改；只有很长的行折开了，标题里冒号后面的短句是整理时加的。“状态”一行也是整理时加的（2026-12-29）：只写后来的答复或现行文件明说了的，没有这一行的就是没找到后来的改动，不等于核对过仍然有效。“用户已同意”只对当时那件事有效（根 `AGENTS.md` 的安全规则）。

### 已答复（2026-12-30 晚，第 155–164 项）

- 本轮做什么：用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”
- 选了哪些：四个多选框每个都全选（审19–审22、简18、简19、验3、文4、控1、控2、公2、清3，`DAZ汉化` 的扫1、语H、文H）。公2 打开两个公开仓库的“私密漏洞报告”，清3 删旧测试输出，当晚做完。

#### 已答复 BM：第 155–164 项的草稿

**BM**（第 155–164 项和 `DAZ汉化` 第 23–25 项的草稿）：“按草稿开工（推荐）”。选项里写明：逐项改、逐项测、本地提交；装进真实的 DAZ 和 Blender、推送到 GitHub，等做完再单独问。同时答的两条：

- 控1，调查时发现手指的轴也不对：“手肘和手指一起改（推荐）”。改了用户 2026-12-07 的“IK 只对齐关节位置，自转按 Rigify 的铰链”和第 106 项的“Genesis 9 不动”。
- 控2：“改对转轴后再做（推荐）”。只留手指和拇指的限位；真人物上量出来皮肤仍会和控制器错开时停下来告诉用户。量出来没有错开。

### 已答复（2026-12-30，源码公开）

#### 已答复 BL：仓库公开，推送 main

**BL**：用户说“今天好像可以推送”，被问“要我在你的 GitHub 账号下建两个私有仓库，并把两边的 main 推上去吗？”，答“不私有，开源”。

- 建公开仓库 `Dean20030514/ropeway`，只推 `main`，Actions 关着，不打标签，不发版本；“在我要求发布之前，不考虑发布的事”仍有效。
- 推送前按公开的标准查了 `main` 上每个文件的每个版本：没有密钥、真实邮箱、DAZ 内容、SDK 文件；有本机的用户文件夹名（`C:\Users\16097`）。
- 提交邮箱都是 GitHub noreply 地址（mcp 已答复 H、M）；一部分旧提交的作者名是真名，照 2026-12-18 的答复没有改。
- `DAZ汉化` 有 26 个提交是学校邮箱：用户答“换掉再推”，改写以后同一天公开在 `Dean20030514/DazStudioZhCN`。它的提交编号全变了，新旧对照表在 `文档\Ropeway 备份\20261230-DAZ汉化-git\`。

### 已答复（2026-12-29 深夜，第 142–154 项）

- 本轮做什么：用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”

#### 已答复 BJ：选了哪些候选

**BJ**（四个多选框，每个都全选）：

- 修缺陷：互传 9 处（审15、审16）、AI 工具 7 处（审17）、引擎导出和坏文件（引4、审12）、安装程序 5 处（审18）。
- 简化：侧栏和对话框少几步（简12）、AI 一次送回 DAZ（简13）、说明书和开发工具（文3、验2）、量一遍社区报过的问题（量1）。
- 改以前的决定或去掉功能：道具再发就换掉旧的（简14，改第 101 项）、DAZ 对话框少三个勾（简15）、去掉「烘焙 ARKit 形态键」（简16，改 Ferry 9.3d）、AI 可以不写内容目录（简17）。
- `DAZ汉化` 的语F、语G、装B，和清掉旧的测试输出（清2）。

#### 已答复 BK：第 142–154 项的草稿

**BK**（第 142–154 项和 `DAZ汉化` 第 20–22 项的草稿）：“按草稿开工（推荐）”。选项里写明：每项一个本地提交，不推送，不换 DLL。同时答的三条：

- 「Load All」里几个人物的包各放到谁身上：“先按名字找（推荐）”。没选的：照旧放到选中的，只提醒。一次只载入一个包时仍以选中的为准。
- `work\daz-runs` 里 115 个旧测试输出（3.32 GB）：“全部删掉（推荐）”。
- 做完并通过检查后装不装进真实的 DAZ、Blender 和 AI 客户端：“做完就装（推荐）”。选项里写明：先备份；DAZ 或 Blender 开着就等用户关；汉化一起更新。只对这一轮的构建有效。

### 已答复（2026-12-29 夜，第 130–141 项）

- 本轮做什么：用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”

#### 已答复 BH：选了哪些候选

**BH**（四个多选框，每个都全选）：

- 修错：审8、审9、审10、审11。
- 画面和引擎：画1、引3、画2、验1。验1 的选项里写明：动画核对的上限从 0.001 cm 放宽到 0.002 cm，ifacialmocap 的测试改用模拟时钟。
- 简化：简10、精5、装3、`DAZ汉化` 的公1（安装程序也照顾公开测试版）。
- 改以前的决定：DAZ 第一次一键发送不再弹设置框（改 Ferry 12.1）；Blender 一键发送把改过的形态键都发出去；删掉旧构建导入的 `.blend` 的兼容代码；删掉 `accept blender 11-claude`。

这是选任务，不是确认草稿，也不是同意装进真实环境。

#### 已答复 BI：第 130–141 项的草稿

**BI**（第 130–141 项和 `DAZ汉化` 第 18–19 项的草稿）：“按草稿开工（推荐）”。同时答的三条：

- 衣服改完再发，DAZ 里已有同名那件时：“换掉旧的（推荐）”。没选的：两件都留，提醒一句。
- 人物在 Blender 里整个挪过，再只发姿势时：“跟着挪，并说一句（推荐）”。没选的：不挪，只提醒。
- 启动一次公开测试版实测汉化：“可以，只用隔离实例（推荐）”。

选项里写明：不推送，不装进真实的 DAZ/Blender。
### 已答复（2026-12-29 晚，第 117–129 项）

- 本轮做什么：用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查”。在选择框里选了除 引2 和 公1 外的全部候选：审4–审7、简7–简9、装1、文1、精3、精4、文2、清1，`DAZ汉化` 的词1–词3。

#### 已答复 BG：第 117–129 项的草稿

**BG**（第 117–129 项和 `DAZ汉化` 第 15–17 项的草稿）：“按草稿开工”。随草稿一起接受的改变：

- DAZ 关着时送出的道具、相机不再在 DAZ 启动时自己载入（第 118 项）。
- 同名的人物再次整个发送，写进“名字 (2)”，不覆盖第一个（第 118 项）。
- 引擎导出去掉“ARKit Shapes”“Corrective Shapes”两个勾，一直带上（第 119 项）。
- 五个旧变量名、从 Ferry 和 DazBlenderMCP 换过来的代码全删，改掉 2026-12-23 “旧名字至少再认一个版本”的决定（第 120 项）。
- 汉化安装时不再清理旧的中文菜单（`DAZ汉化` 第 15 项）。

另外要征求同意的：删旧的测试输出（第 128 项，先给清单）；装进真实的 DAZ、Blender 和 AI 客户端。

### 已答复（2026-12-29，第 104、106、108–116 项）

- 本轮做什么：用户说“继续推进/精修/简便化本项目”，在选择框里把列出的全选了：规划里剩下的第 87、104、106 项和 `DAZ汉化` 第 12–14 项；候选审3、简6、简5、语E、姿2、发1、B4、引1、B7。新的草稿：“按草稿开工”。

#### 已答复 BC：第 106 项：弯骨和扭骨不能都对时，以谁为准

**BC**（第 106 项，一个控制器同时带弯骨和扭骨时，关节位置和转动不能都对）：“以 DAZ 的姿势为准（推荐）”。选项里写的误差是手腕 0.655 cm、手肘 0.488、膝盖 0.417（男），做出来手离控制器比这大，见第 106 项。没选的：手脚贴住控制器（网格和 DAZ 差这些数，DAZ 也摆不出那个姿势）。

#### 已答复 BD：第 113 项：颜色和 DAZ Studio 一致，默认开不开

**BD**（第 113 项，“颜色和 DAZ Studio 一致”默认开不开）：“默认开（推荐）”。取代第三部分“已答复”第 27 条里“视图变换不动”那一半。没选的：默认关。

#### 已答复 BE：第 114 项：目标 5 不许带走 DAZ 网格

状态：有效：`plan.md` 的目标第 5 条。

**BE**（第 114 项，目标 5 不许带走 DAZ 网格）：“只给本地导出放开（推荐）”。没选的：不放开，两项引擎导出就不做。

#### 已答复 BF：第 116 项的范围

**BF**（第 116 项的范围）：“只做提醒（推荐）”。灯光、材质动画和 aniBlock 都不带。没选的：连灯光动画一起带（要改交换格式）；整项不做。

### 已答复（2026-12-24，第 87 项）

#### 已答复 BB：表单被客户端自己拒绝时怎么办

状态：已实施：代码 2026-12-25、实测 2026-12-29，见 `archive/plan-87.md`。

**BB**：桌面版 Code 标签页这类客户端自己把表单拒绝掉、用户根本没看到时，怎么办？推荐退回“预览 + 令牌”；另一种是一律不执行（更严，但在桌面版里就不能让 AI 删除、覆盖或应用修改器）。用户确认草稿时没有另选，按推荐；随后整项搁着，没有实施。

### 已答复（2026-12-24，第 75–86 项）

#### 已答复 AW：本轮做什么

AW（本轮做什么）：候选里除 AI2、B7、HD 以外的 12 项都选了：修1、精1、语1、精2；简1、简2、简3、维护；新1、AI1、新2、B3。提交方式：“每项一次（推荐）”，不推送。选“精2”时选项里写明要改 2026-12-17 “Python 接口的名字不变”的裁决。

#### 已答复 AX：范围和验收的草稿

AX（范围和验收的草稿）：“照做，但那两段也换 Rust”。草稿建议把 `ai\edit.py` 解析属性路径、`ai\transfer.py` 选导出种类两小段（约 60 行）留在 Python，因为换了更长、又没有计算；用户选了也换。没选的：照草稿做；先只做 75–81。

#### 已答复 AY：一键发送换不换世界、曝光和相机

AY（一键发送换掉 Blender 场景的世界、曝光和相机，2026-12-09 定的默认）：“只在第一次换（推荐）”。场景里还没有 DAZ 送来的内容时才换。没选的：照旧每次都换；从不换。

#### 已答复 AZ：`daz-run`、`zip` 并进 `xtask`

AZ（`crates\daz-run`、`crates\zip` 并进 `xtask`，要改 `ci.yml` 里的两个包名）：“可以改（推荐）”。

#### 已答复 BA：更新 Blender 里已有的人物怎么触发

BA（第 83 项“更新 Blender 里已有的人物”怎么触发）：“对话框里单独选（推荐）”。没选的：一键发送认出同一个人物就自动更新。

### 已答复（2026-12-23，第 74 项）

状态：“每次问”仍有效：根 `AGENTS.md` 的安全规则。

- 换装的六步（备份；换 DLL，要点 UAC；用隔离的 DAZ 实测；换脚本；换 Blender 5.2、5.3 的扩展并把设置接过来；五个 AI 客户端改登记，删掉旧的安装文件夹）：“同意，全部做（推荐）”。选项里写明任何一步出错就停下，备份能放回去。
- 真机验收怎么做：“你来开，测完关掉（推荐）”：用用户真实的配置启动，空场景里只放一个立方体来回传，不保存，测完关掉。
- 复制自己编的 DLL 的长期许可（2026-12-05）要不要延续到合并后的 `dsp_Ropeway.dll`：“不延续，每次问（推荐）”。原因：这一个 DLL 同时管互传和 AI 工具，单独换它会和脚本、扩展、服务器的版本对不上。
- 顺带的两件：“挪 AI 脚本开关的菜单（推荐）”“删掉 accept daz 24（推荐）”，两样都选了。

### 已答复（2026-12-23，第 73 项）

- `ci.yml` 的触发路径和注释（`bridge/format/SPEC.md`、`bridge/CHANGELOG.md` 挪走了，`docs/安装与使用.md` 是测试要读的）：“改，跟本项一起提交（推荐）”。

### 已答复（2026-12-23，第 72 项）

状态：有效：根 `AGENTS.md` 2026-12-23（第 72 项）的裁决。

- 包的形态：“zip，双击 ropeway.exe（推荐）”：`Ropeway-<版本>.zip`，没有 `.cmd`；解压后双击出菜单，做完等回车；命令行也能用。改掉两边 2026-12-07 的“发布包带 `install.cmd`/`uninstall.cmd`”。
- 默认装哪些：“默认全装，可只装互传（推荐）”：直接按回车全装，菜单第二项只装互传、不装 AI 助手；任何一部分都可以 `--skip`；没检测到 AI 客户端时只装服务器，不报错。
- 只读检查：“合成一个 status（推荐）”：两边查的合在一起，每个问题下面写修法；`diagnose` 照样认，做同一件事。
- 安装实测里 DAZ 那一段什么时候跑（做完其他检查后问的）：“并进第 74 项（推荐）”。它要把新 DLL 放进真实的 `plugins`；第 74 项本来就要装，先只装插件、跑这一段、再装其余部分，不用临时换一次。
- `ci.yml` 第 103 行的包名 `ferry-install`：“改，跟本项一起提交（推荐）”，换成 `dazblender-installer`。

### 已答复（2026-12-23，第 70 项）

状态：版本号和 Connect 菜单两条有效：根 `AGENTS.md` 2026-12-23（第 70 项）的裁决。换 DLL 每次另问（“已答复（2026-12-23，第 74 项）”）。

- 怎么实测：“临时换真实的 DLL（推荐）”：先备份，把真实 `plugins` 文件夹里的两个旧 DLL 拿走、放入新的一个，测完换回并核对哈希；两次 UAC 由用户点。
- 版本号：“现在全部改 0.5.0（推荐）”。只改号，不发布。
- Connect 菜单：“改成 Ropeway（推荐）”：AI 脚本开关放到 `Connect > Ropeway`；`File > Send To` 和动作类的名字不变。用户的 DAZ 把旧位置存在 `menus.dsx` 里，要不要挪到第 74 项再问。

### 已答复（2026-12-23，第 69 项）

状态：前两条有效：根 `AGENTS.md` 2026-12-23（第 69 项）的裁决。换 DLL 每次另问（“已答复（2026-12-23，第 74 项）”）。

- 改两条裁决：“同意，都改（推荐）”。规则合成一份 `spec\MAILBOX.md`，AI 调用和传送共用 `%USERPROFILE%\.ropeway\mailbox`，新格式名 `ropeway-mailbox` 0.1，旧文件夹不读。改掉 mcp 2026-12-05 的“各自一份，规则相同”和它自己的信箱文件夹。
- 核心带不带 JSON：“核心带 serde_json（推荐）”。插件里也带上，每个 DLL 大约多 270 KB。改掉规划原写的“只用标准库”。
- 怎么实测：“临时换真实的 DLL”。没选的是复制一份 DAZ 文件夹来测。
- `ci.yml`：“一次改完（推荐）”，不加新任务，不改触发频率。

### 已答复（2026-12-23，本轮选题和定名）

本轮开头用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”整理后（`36123b9`）问的：

- 本轮任务：全选了。根目录 66、67、68.1（只合重复最多的两类，重跑 15 项）；Ferry 35.0、29.4、32；mcp 54、64；候选 逆6、逆7、逆8 和“维护”（清单先给用户看）。
- 提交：“都提交，每项一次（推荐）”：每项做完、检查通过后在本地 `main` 上提交一次，不推送。

调研之后问的：

#### 已答复 AS：产品名

状态：有效：根 `AGENTS.md` 2026-12-23 的裁决。

AS（产品名）：“Ropeway（推荐）”。没选的：继续叫 Ferry；Wayspan。改掉 Ferry 2026-12-07 “公开名 Ferry”。

#### 已答复 AT：标识和目录

状态：有效：根 `AGENTS.md` 2026-12-23 的裁决；表在 `archive/plan-66.md`。

AT（标识和目录）：“照表（推荐）”，表在规划第 66 项。没选的：服务器和安装程序放顶层文件夹；只改对外的名字。改掉的旧裁决：Ferry 2026-12-07 的“扩展 id、DLL 名、`DBB_*` 不改名”，2026-12-08 的仓库名 `ferry-3d` 和“第一个公开版本 0.3.0”（版本从 0.5.0 起），mcp 2026-12-05 的信箱位置 `%USERPROFILE%\.dazblendermcp\mailbox` 和变量名、2026-12-07 的安装位置。改名落地之前（第 69–73 项）代码照旧。

#### 已答复 AU：Ferry 32，不靠插件 DLL 的接收端

状态：有效：`plan.md` 的“已拒绝”（2026-12-29）。

AU（Ferry 第 32 项，不靠插件 DLL 的接收端）：“不做，记下原因（推荐）”。原因：智能应用控制拦得住未签名的 DLL，多半也拦得住 Blender 扩展里同样未签名的 `_core.pyd`，那时 Blender 发不出东西，接收端帮不上忙。没选的：只测脚本能不能常驻；改个用途照做。有人只被拦了 DLL 时再捡起来，做法和调研在 Ferry 的 `docs/调研-2026-12.md`。

#### 已答复 AV：第 64 项，MCP Events 还是 Tasks

状态：有效：`plan.md` 的“已拒绝”（2026-12-29）；Tasks 已做完（第 64 项）。

AV（mcp 第 64 项）：“改做 Tasks（推荐）”，不做 Events。没选的：照原计划做 Events；两个都先不做。

### 已答复（2026-12-18，合成一个产品）

用户说“我预想的是合并完，mcp和bridge完成融合在一起，但目前看来有点偏差”，听了现状后要“起草一份以“一个产品”为终点的融合规划”。草稿 `9cf6342` 发给 bridge 的会话审，用户答“等 bridge 审完”；审稿写进 `1ce3600` 后问 AQ、AR，用户答：“照推荐确认”。

- 这次确认的是终点、各项和顺序。“要改的裁决”里列的旧裁决（Ferry 2026-12-05、07、08、17，mcp 2026-12-05、07，根目录 AJ、AL）各在对应的项开工时逐条问，问之前照旧有效。各项的做法和验收开工时可以细化，改范围要先问。
- 第 67 项做完之前，两边照旧各有自己的规划：mcp 规划跟着改了顺序和第 41、53、54、64 项的去向；bridge 规划里第 37、38 项的去向由 bridge 的会话改。

#### 已答复 AQ：第 66–74 项的终点和顺序

状态：已完成：第 66–74 项 2026-12-24 做完。它取代所有“两个项目并列”的旧裁决（根 `AGENTS.md` 2026-12-18）。

AQ：第 66–74 项照草稿，终点 1–8 全做，顺序照“第 66–74 项的顺序和对已排各项的影响”。没选的：只做产品层（第 67、68 项不做，开发工具、规则和规划维持两份）；先不确认。

问时的原文：

AQ（2026-12-18，第 66–74 项的草稿）：

- 推荐：照草稿确认，终点 1–8 全做，顺序照“第 66–74 项的顺序”那一节。
- 另一种：只做产品层，即第 66、69–72、74 项（名字、信箱、插件、扩展、安装程序和发布包、真实环境）；开发工具、规则和规划维持两份，第 67、68 项不做，第 41 项第三批和 Ferry 第 38 项照原样。
- 另一种：先不确认。

#### 已答复 AR：两个会话怎么分工

状态：有效：根 `AGENTS.md`“Working in this repository”。

AR：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分，每项开工时在本规划里写明由谁做。没选的：从第 67 项起只留一个会话。

问时的原文：

AR（2026-12-18，会话）：

- 推荐：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分；每项开工时在本规划里写明由谁做。
- 另一种：从第 67 项起只留一个会话。

### 已答复（2026-12-18，插件和扩展合成一个）

#### 已答复 AN：第 65 项排在哪

状态：被取代：第 65 项并进第 70、71 项（已答复 AQ）。

AN（12-18 同日答复：“排在第 58 项之后做”，见第 65 项）。问时的原文：第 65 项（候选 p）：推荐现在不做，第 57、58 项做完再定，第一次公开发布前再看一次。另一种：排在第 58 项之后做，开工前先量。

问时的原文：

候选 p（一个插件、一个扩展）：起草成根目录规划的第 65 项，问题在那里；Ferry 的会话补充后同日问了，用户答“排在第 58 项之后做”（根目录规划第 65 项）。

### 已答复（2026-12-18，挪文件夹）

状态：“照旧从 DAZ 开”“用全局的名字”有效：根 `AGENTS.md` 2026-12-18 的裁决。

第 55 项的脚本演练过、Ferry 的会话审过之后问的：

- 挪不挪、怎么跑：“同意，在 DAZ 开新会话来跑”：两个会话都关掉后，用户在 `C:\Users\16097\Desktop\DAZ`（不在两个文件夹里）开一个新会话，由它跑 `merge55.ps1 -Phase all` 和 `verify55.ps1`，再照第 55 项往下做。没选的：用户自己在终端跑；先不挪。那个新会话要用户在它的对话里亲口要它跑，本节和记忆里写的“同意”不算授权（全局规则）。
- 以后从哪开会话：“照旧从 DAZ 开”：记忆目录不变，不用迁。没选的：从 `DazBlender\mcp`、`bridge` 开（AGENTS.md 一开会话就加载，但记忆要复制过去）。
- 提交作者（用户在 Ferry 的会话里答，Ferry 的会话 12-18 转达）：“用全局的名字”：合并后的仓库不设本地 `user.name`，旧提交不改。

### 已答复（2026-12-17 晚，两个仓库合并）

用户同时向本会话和 Ferry 的会话提出“要不两个项目合并吧，感觉重合程度不低啊”，两边各起草了一份；两边的会话都更倾向对方的方案，用户在 Ferry 的会话里看了对照表，答“按这张表定”（Ferry 的会话转达），本会话据此改好草稿（`183f0c2`）后在对话里问了两件事：

#### 已答复 AI：第 55–58 项的草稿和顺序

状态：部分被取代：第 57 项的信箱部分起，顺序被已答复 AQ 改掉。

草稿和顺序（AI）：“确认，接着做 55、56（推荐）”：第 55–58 项照草稿，顺序 55 → 56 → 52 → 57 → 41 → 58 → 53，54 照旧由用户定；第 55 项挪文件夹前在对话里再问一次。对照表定的 AJ（并列的 `DazBlender\bridge`、`DazBlender\mcp`）、AL（根目录一份规划，两边各留自己的）随草稿一并确认。没选的：先做第 52 项再合；先不推进。

问时的原文：

草稿和顺序：推荐照草稿，四处替换做完就做第 55、56 项。另一种：先做完第 52 项（独立的）再合。

#### 已答复 AJ：根目录的布局

状态：被取代：`bridge\`、`mcp\` 两个文件夹 2026-12-23 按功能重排（已答复 AQ、AT，第 73 项）。

根目录：用户在 Ferry 的会话里按对照表选了 `DazBlender\bridge`、`DazBlender\mcp`（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：沿用 `DazBlenderMCP` 或 `DazBlenderBridge` 当根目录。

#### 已答复 AK：改对方子目录里的文件

状态：部分被取代：两个会话改成按项分工，不再按子目录（已答复 AR）。

AK：“要同一次提交的可直接改（推荐）”：合并后一个会话要改另一边子目录里的文件，凡是两边要在同一次提交里一起改的，可以直接改，动手前先告诉对方的会话；其余照旧写成文字发给对方。改掉 2026-12-05 的“对方要的改动写成文字发给它的会话”（第 55 项写进根 AGENTS.md）。没选的：照旧一律发文字。

问时的原文：

合并后改对方子目录里的文件：推荐“要两边在同一次提交里改的，可以直接改，动手前告诉对方的会话”。另一种：照旧一律写成文字发给对方的会话。

#### 已答复 AL：几份规划

状态：被取代：规划合成一份（已答复 AQ，第 67 项）。

规划：用户在 Ferry 的会话里按对照表选了根目录一份、两边各留自己的（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：现在就把两份合成一份。

### mcp 已答复（2026-12-05，用户在对话里对 8 个待答问题选择“按你的推荐定”）

#### mcp 已答复 1：DAZ 端怎么监听

状态：部分被取代：头一句“先用常驻 DAZ Script”同日被下面那条改成自己的 C++ 插件；插件后来合成一个（第 70 项）。

DAZ 端监听：先用常驻 DAZ Script 循环，以后加 C++ 插件作为升级，两者共用同一个信箱协议。原因：现在没有 SDK 也能开工；SDK 是 beta，DS6 各版本之间插件不保证兼容，DAZ 每次更新都可能要重编。

- 2026-12-05 改（用户在对话里选择“本项目自己的 C++ 插件”）：DazBlenderBridge 第 7 项已用 DS6 SDK 编出插件并实测，SDK 和编译环境都有了，所以 DAZ 端直接用本项目自己的插件 `dsp_DazBlenderMCP.dll`，拷贝它的信箱核心，不再先做常驻脚本，少做一套实现。代价不变：DAZ 每次更新都可能要重编插件。没选的两条：扩展 DazBlenderBridge 的插件（少装一个 DLL，但两个仓库耦合）；照原计划先做常驻脚本。

#### mcp 已答复 2：MCP 服务器用什么写

状态：服务器 2026-12-11 改写成 Rust（mcp 30），依赖见 mcp 已答复 O。

MCP 服务器只用标准库，不用官方 SDK（`mcp` 2.3.0）。原因：和 DazBlenderBridge 一致，不用建虚拟环境、不带依赖；代价是两代协议和以后的规范变化要自己跟。

#### mcp 已答复 3：版本范围

状态：有效：根 `AGENTS.md` 的裁决。

版本范围沿用 DazBlenderBridge：DAZ Studio 6.26 起；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。

#### mcp 已答复 4：登记成两个服务器

同一个程序登记成 DAZ、Blender 两个服务器，只用其中一个时省上下文。

#### mcp 已答复 5：原始脚本执行默认关

原始脚本执行默认关，由用户在 DAZ/Blender 端的设置里手动打开，整个会话有效；客户端对每次调用的批准照旧。

#### mcp 已答复 6：先支持哪些客户端

先支持 Claude Code、Codex、Cursor；dsh 的登记方式还没查。

#### mcp 已答复 7：先做哪边

第 1 项之后先做 DAZ（第 2 项），再做 Blender（第 3 项）：出发点就是摆脱 DazScriptServer，Blender 端用户已有官方方案能先用着。

#### mcp 已答复 8：Ferry 第 7 项的信箱代码

DazBlenderBridge 第 7 项：选的是“把它未提交的信箱代码先在本地提交保存，第 7 项暂停，等本项目第 1 项定下通道格式后直接复用”。执行时发现另一个会话正在推进第 7 项，除 DAZ 端插件外都已做完并实测，所以本会话没有替它提交，也没有改它的规划。

- 后续（2026-12-05）：第 7 项已由那个会话完成并提交（`278851d`），DAZ 端用的是 C++ 插件。原来的待答问题“是否改为复用本项目的常驻脚本监听”不再需要回答，已删去。

### mcp 已答复（2026-12-07，第 6 项发布收尾和第 8–10 项）

状态：“预览 + 一次性令牌”仍是退路，`set_modifiers` 只有“应用”要令牌（下面第三组的补充）；2026-12-25 起先弹表单给用户看（第 87 项，已答复 BB）。

用户在对话里先选了本轮做四件事（第二批工具、工具说明瘦身 + README 整理、发布准备、补测安装的未实测项），再对草稿的问题作答：

- 第二批做哪几组工具：四组全做（世界和 HDRI、导出、保存、删除）。
- 破坏性操作怎么确认：“预览 + 一次性令牌”，加 Claude Code 的 `requiresUserInteraction`。没选的：只用 `confirm: true` 参数（模型可以不预览就执行）；另加 elicitation（多数客户端不显示就拒绝，两代协议要写两套）。
- 保存的语义：“新文件直存，覆盖要确认”。没选的：只能存到新文件、任何已有文件都不覆盖。
- 规划：“确认，先做 Blender”。原因：Blender 改了不用重装插件、不用点 UAC，实测快；DAZ 之后做，正好和第 10 项的重装一起。没选的：先做 DAZ。

#### mcp 已答复 A：第一次公开发布的版本号

状态：被取代：0.2.0 → 0.3.0（mcp 已答复 T）→ 从 0.5.0 起（已答复 AT）。

待答问题 A（第一次公开发布的版本号）：0.2.0，和本机已装的 0.1.0 区分开（用户在对话里选择，第 9 项做完后）。

### mcp 已答复（2026-12-07 第二组，第 11–14 项）

用户在对话里选了本轮做四件事（长渲染不卡 60 秒、工具分档省上下文、常用流程一句话、动画关键帧工具），并要求补跑第 8 项的 `claude -p` 对照；看过草稿后对三个问题都选了推荐的答案：

- 规划：确认草稿，按 11 → 12 → 13 → 14 的顺序做，先做第 11 项。

#### mcp 已答复 C：mcp 12 的做法

第 12 项做成合并工具 `send_to_blender`、`send_to_daz`。没选的：合并工具再加 MCP prompts；只做 prompts。原因：prompts 只有 Claude Code 和 Cursor 支持，还要用户自己用斜杠命令调用。

#### mcp 已答复 D：mcp 14 分不分档

第 14 项不分档，改用各客户端的按需载入（dsh 登记写 `toolLoading: on-demand`），并卡住每个说明的第一句。没选的：用启动参数分档；按需载入再加运行中切换。

#### mcp 已答复 E：工具说明的预算

状态：被取代：预算先被 mcp 已答复 K 提高，再被 mcp 已答复 X 改成按实测提高。

工具说明的预算提到 DAZ ≤ 20,000、Blender ≤ 22,000 字符。没选的：守住 18,000、19,000，靠删说明腾地方。

### mcp 已答复（2026-12-07，Blender 5.3.1）

#### mcp 已答复 F：什么时候升级

状态：已完成：mcp 17（2026-12-08）。

依赖：Blender 5.3.1 今天出现在 builder.blender.org，但还没有公告和标签。按全局约定应该升到最新稳定版。等公告出来后升级（装在 Program Files，要你同意），之后的实测改用 5.3.1。

- 2026-12-07 第二十节调研：发布分支已有 “5.3.1 release” 提交，builder 列为 Stable，仍没有标签和公告。第 17 项开工时再查。
- 2026-12-08 第二十一节调研：标签、发布说明和下载都有了，见第 17 项进展。

### mcp 已答复（2026-12-07 第三组，第 15–22 项）

用户在对话里选了本轮做七件事（跟进 Ferry 0.2.0、升级 Blender 5.3.1、第三批工具、DAZ 弹窗可见、规划和调研瘦身、代码精简、发布前体检），看过草稿后选“确认，先做第 15 项”，并回答了五个问题：

- 补充（2026-12-08，第 19、20、22 项做的时候问的）：
  - 第 19 项给 `export_to_blender` 加 `simulation`（用户选“加”）。没选的：不加。
  - 第 20 项升级本机 Codex（0.160.0 → 0.174.0）并实测（用户选“升级并实测”）。没选的：不升级，只做本地测试。
  - 第 21、22 项新编的 DAZ 插件装进 plugins 文件夹，本轮验收内重装不再问（每次仍由用户点 UAC）（用户选“装，本轮可重装”）。没选的：只装这一次；先别装。
  - 第 22 项工具选择对照的 d1、b2：修判定，认可说明允许的 `<from call N>` 占位，再跑（用户选“修判定再跑”）。没选的：接受现状、记录在案。
  - `set_modifiers` 只有“应用”要预览加令牌，不加 Claude Code 每次都问的标记（用户选“只有应用要令牌”），改了 2026-12-07“预览 + 一次性令牌，加 requiresUserInteraction”在这个工具上的做法。原因：多数调用只是加、改修改器，每次都问太烦。代价：Claude Code 自动模式下模型能自己预览并确认一次“应用”（应用可一步撤销）。没选的：按原决定每次都问；把“应用”拆成单独的 `apply_modifiers`（要再提约 600 字符预算）。

#### mcp 已答复 G：12 月 10 日发布的内容

状态：被取代：12 月 10 日没有发布（见 mcp 已答复 T；2026-12-16 起暂停）。

12 月 10 日发布的内容：发现在已验收的 0.2.0（加第 15、16 项的文档改动），第 17–22 项进 0.3.0。没选的：等第 17–22 项做完再发（要等 20 号）。

#### mcp 已答复 H：提交作者

状态：提前做了，见 mcp 已答复 M。

提交作者：第一次推送前在本地把全部提交的作者改写成 GitHub 的 noreply 地址，以后也用它。没选的：只改以后的提交；保持现状。

#### mcp 已答复 I：mcp 20 做不做

第 20 项（Codex 共用服务器进程）：做，按 Codex 的连接租约分开记选定的实例。没选的：只在《安装与使用》里写明怎么关掉共用；不做。

#### mcp 已答复 J：兼容旧版 Bridge 的分支

兼容旧版 DazBlenderBridge 的分支：第 18 项删掉，一般性的保护留着。没选的：都留着。

#### mcp 已答复 K：第三批工具和预算

状态：部分被取代：预算被 mcp 已答复 X 改成按实测提高。

第三批工具：a `find_properties`、b `set_surface`、c `set_modifiers`、d 着色节点编辑四个都做（起草时建议 d 留到下一轮）；预算提到 DAZ ≤ 23,000、Blender ≤ 24,000 字符。没选的：守住原来的上限。

### mcp 已答复（2026-12-08，第 16 项发布预备和第 23–26 项）

用户在对话里选了本轮做六件事（Blender 5.3.1、跟进 Ferry 0.3.0、0.2.0 发布预备、代码第二轮精简、安装自检和排错、再省 token），看过草稿后选“确认，按顺序开工”，并回答了：

- 第 17 项：同意从 download.blender.org 下载 `blender-5.3.1-windows-x64.msi`，核对官方 SHA-256 后原地升级 Program Files 里的 5.3.0（用户点 UAC）。没选的：先不装。
- 补充（发布预备做的时候问的）：
  - 第 12 项实测要把被测的插件装进真实 DAZ 的 plugins：用户选“同意，本轮可重装”，现在装 `release-0.2` 编的 0.2.0 插件，第 25 项后装新编的开发版时不再问（每次仍由用户点 UAC，装前备份）。没选的：只装这一次；不装、跳过这次实测。
  - 第 23 项的只读审阅顺带发现 4 个潜在缺陷（A `set_modifiers` 先应用再加同类修改器时名字撞上；B DAZ 节点上的浮点颜色两种读法；C Codex 租约 id 只在 open/release 时限长；D `get_node_details` 的贴图路径分隔符和别的工具不同）：用户选“修 A、C、D，B 先实测”，并进第 23 项。没选的：四个都修；只记录不修。

#### mcp 已答复 L：省 token 的目标

省 token 的目标：说明各减 ≥ 15%、常用读工具的结果合计短 ≥ 25%。没选的：保守的 10% 和 15%；激进的 25% 和 40%。

L 的补充（第 24 项做的时候问的）：只删说明到不了 `tools/list` 各减 15%（两轮后 DAZ −10.9%、Blender −7.2%，剩下的大头是参数 schema 和 annotations、title，工具选择对照仍 14/14）。用户选“按模型读到的量验收”：改用模型实际读到的部分（名字、说明、参数 schema）衡量，接受当时的结果（DAZ −12.9%、Blender −8.4%），预算改成实测值加第 25 项新参数的余量。没选的：再删 annotations 里和 MCP 默认值相同的提示（模型读到的不变）；继续砍说明到 −15%（要删约三分之一的说明，工具选择可能变差）。

#### mcp 已答复 M：改写提交作者

状态：有效：根 `AGENTS.md` 的裁决（提交用 GitHub noreply 地址）。

改写提交作者：随发布预备提前做，用 `148300263+Dean20030514@users.noreply.github.com`（和 Ferry 相同），本仓库以后的提交直接用它。没选的：推送日当天做。

### mcp 已答复（2026-12-10，仓库公开还是私有）

#### mcp 已答复 B：GitHub 仓库

状态：仍是公开、`Dean20030514` 名下（根 `AGENTS.md`、`plan.md` 的“暂停”一节）；仓库名见已答复 AT。

GitHub 仓库公开还是私有、建在哪个账号下：发布前（推送日）再问。

- 2026-12-10：用户选“公开”，建在 Dean20030514 名下（问的是当晚发布的情形；当晚没发）。
- 2026-12-16：发布暂停，等用户要求发布时再问。

### mcp 已答复（2026-12-10，第 27–30 项）

用户在对话里选了本轮做“用最新 Ferry 全面联测”“支持 Claude 桌面版”“按调研结果做简便化”，Rust 重构“排进规划，单独做”（没选当晚发布 0.2.0）；看过草稿后选“确认，Rust 提前到 27 之后”，并回答了：

#### mcp 已答复 N：mcp 29 做哪几条

第 29 项做 a–d 四条（起草建议 a、b、c，d 先查可行性）。

#### mcp 已答复 O：Rust 用哪些 crate

状态：有效（根 `AGENTS.md`）；只有编 Blender 模块的 crate 另外可以用 PyO3（mcp 已答复 AD）。

Rust 用 `serde_json`、`flate2`、`windows-sys`。没选的：只用标准库。

#### mcp 已答复 P：顺序

顺序 27 → 30 → 28 → 29。没选的：27 → 28 → 29 → 30（起草时的建议）。

#### mcp 已答复 Q：升级 Node 和 Visual Studio

开工前把本机 Node 升到 26.15.0、Visual Studio 2026 升到 18.13.0。

#### mcp 已答复 R：规划瘦身

规划瘦身（规划外）：完成的第 15、17–26 项和当时的“下一轮的候选”原样移到 `plan-history.md`，规划里留一张表；第 16 项推送日的步骤没做完，留在规划里。`plan.md` 121.8 KB → 45.0 KB，核对脚本确认旧规划的每个非空行都在新规划或历史里（负向对照：从历史里删一行，脚本报出那一行）。

### mcp 已答复（2026-12-11，第 30 项收尾）

第 30 项做完后按规划问了三件事；看到 main 上 Rust 版和“0.3.0（未发布）”的改动分不开，又补问了版本号：

#### mcp 已答复 S：Rust 版进哪个版本

状态：被取代：发布 2026-12-16 暂停（“mcp 已答复（2026-12-16，本轮选题）”，Ferry 已答复 38）。

Rust 版进哪个版本：12-20 直接发 Rust 版。没选的：0.2.0 照旧从 `release-0.2` 发 Python 版，Rust 进 0.3.0（问时的建议）。

#### mcp 已答复 T：首发版本号

状态：被取代：第一个公开版本从 0.5.0 起（已答复 AT）。

首发版本号：0.3.0，发 main 的全部，0.2.0 不公开发布（问时的建议）。没选的：叫 0.2.0，把“0.3.0（未发布）”并进 0.2.0 的更新日志。见第 27–30 项的“发布”和第 16 项的改动。

#### mcp 已答复 U：`catalog.py`

`catalog.py`：删掉，工具定义以 JSON 为源（第 30.4 项）。没选的：留着（问时的建议）。

#### mcp 已答复 V：衣服的平滑、面组、内容类型

Ferry 的衣服平滑、面组、内容类型：排进规划，第 29 项之后做（第 31 项，草稿待确认）。没选的：暂不加。

### mcp 已答复（2026-12-11 第二组，本轮选题）

2026-12-11：当时列的候选用户全选了，排成第 32–38 项（清理 `work/` 和升级 Codex 第 32 项，身材滑块第 33 项，相机回 DAZ 第 34 项，两项 Rust 重构第 36、37 项，CI 第 38 项，和公开 Ferry 对齐并进第 16 项）；原文移到 `plan-history.md`“第 16、27、30 项”一节末尾。没选的只剩依赖里的两条：Claude Code 2.1.337 落后于 2.1.345（它自己更新）；Blender 5.2.6 计划 12-15 发布，出来后再问。

开工时整理了规划和候选，用户在对话里选了：

- 规划里的：第 29d 项（中止 DAZ 渲染）、0.3.0 发布预备（第 16 项推送日之前的步骤，含和公开 Ferry 对齐）、第 31 项（衣服选项）。
- 新候选（全选）：跟进 Ferry 身材滑块、相机回 DAZ、batch 一次多步、公开后加 CI。
- 清理和升级：升级 Codex 到 0.177.1、清理 `work/`（删前列清单过目）。
- Rust 重构候选（全局约定每轮列出）：“都重构”，即构建和驱动脚本、对着 exe 的黑盒测试都改成 Rust。没选的：都不重构（问时的建议，理由是测试本来就要 Python，换掉后仍离不开 Python）；只改构建脚本；只改黑盒测试。
- 这些排成第 32–38 项，第 29d、31、16 项补了调研后的做法。
- 看过草稿后选“确认，功能先”，并回答了：

#### mcp 已答复 W：要 Ferry 新接口的三项

状态：部分被取代：12-20 的发布取消（“mcp 已答复（2026-12-16，本轮选题）”）。

要 Ferry 新接口的第 31、33、34 项：12-20 前照做，按功能探测，文档写明要更新的 Ferry；Ferry 12-20 发不发 0.4.0 由用户在 Ferry 的会话里定。没选的：放到 12-20 之后、进本项目 0.4.0。

#### mcp 已答复 X：工具定义预算

工具定义预算：每项按实测提高，交付时报告加了多少。没选的：守住现有上限、删别的说明腾地方。

#### mcp 已答复 Y：实测验收脚本改不改 Rust

实测验收脚本：第 37 项一并改成 Rust。没选的：这轮不改、以后分批（问时的建议）。

#### mcp 已答复 Z：顺序

状态：被取代：顺序 2026-12-16 重新问过（mcp 已答复 AB）。

顺序：功能先，Rust 重构和 CI 在 12-20 发布之后。没选的：Rust 重构先。

#### mcp 已答复 AA：文档写哪一版 Ferry

状态：部分被取代：12-20 的发布取消（“mcp 已答复（2026-12-16，本轮选题）”）；2026-12-24 起两样是一个产品。

（12-11 Ferry 来信后补问：Ferry 0.3.0 和 0.4.0 互相拒绝对方的包、两边要装同一版，12-20 两版同时发、0.4.0 为最新）文档写同一版：README、《安装与使用》、CHANGELOG 写“DAZ 和 Blender 两边装同一版 Ferry；0.4.0 能用全部功能，0.3.0 只能用其中一部分”，代码照旧按功能探测、旧版清楚拒绝（问时的建议，在第 16 项推送日之前的文档步骤里做）。没选的：直接要求 Ferry 0.4.0、删掉按功能探测的分支（代码更简单，但 Ferry 0.4.0 推迟发布时本项目会要求一个还没公开的版本）。

### mcp 已答复（2026-12-16，本轮选题）

状态：发布暂停仍有效：根 `AGENTS.md` 2026-12-16 的裁决。

开工时整理了规划和候选（12-10 以前的“已答复”移到了 `plan-history.md`），用户在对话里选了：

- 规划里的：第 33、34 项和发布准备（第 16 项推送日之前的步骤），第 35 项（batch）挪进 0.4.0（问时的推荐）。没选的：照原顺序全做（含第 35 项）；只做发布准备。
- 新候选（全选）：Blender 5.2.6、升级 Codex 和 Claude Code、工具结果改紧凑 JSON、“发布后：签名、代码精简”。
- Rust 重构候选：“都换（发布后）”：扩展的 `mailbox.py`、`records.py`，DAZ 插件的信箱核心，发布包的三个 `.cmd` 都换成 Rust，改了 2026-12-10 的人类裁决（扩展带的 Python 模块仍是 Python）。没选的：都维持（问时的推荐，理由是没签名的 `.pyd` 会被智能应用控制拦、要加 PyO3、插件的信箱核心和 Ferry 那份不再相同）；只换 DAZ 插件的信箱核心。
- 随后（同日，调研开始之后）：“在我要求发布之前，不考虑发布的事”。所以第 16 项的发布步骤、第 38 项（公开后加 CI）、代码签名都暂停，不再拿 12-20 排别的项；第 35 项挪后和“功能先”的顺序原本都是为了 12-20，重新问（待答问题 AB、AC）。
- 调研后起草第 39–44 项（第 33、34 项加了调研得出的检查），同日问了四件事，用户选：
  - 草稿：“确认（推荐）”。没选的：先不确认。

- 第 33 项做完后（同日）问了四件事，用户都选了推荐：
  - 第 33 项的验收：“确认（推荐）”：载入身材之后的姿势更新，只拨滑块没应用身材时被拒（原因清楚）、应用身材之后接受，两种都测（第 33 项“和原验收的出入”）。没选的：要求只拨也不被拒（要 Ferry 改它的导入）。
  - 删掉 `Blender 5.2.3-old`：“删（推荐）”，当天删了（第 39 项）。没选的：先留着。
  - 第 33 项的新版装进真实环境：“34 做完一起装（推荐）”，到时再问。没选的：现在就装；本轮不装。
  - 第 36 项的负向对照：“只要求 zipfile 报错（推荐）”（Ferry 2026-12-16 实测：Blender 5.2.6、5.3.1 的 `extension validate` 只读 `blender_manifest.toml`，别的条目 CRC 写错也通过）。没选的：到第 36 项再说。

#### mcp 已答复 AB：顺序

状态：被取代：顺序被 mcp 已答复 AE 改掉。

AB 顺序：“功能先（推荐）”：39 → 33 → 34 →（35）→ 40 → 36 → 37 → 41 → 42 → 43 → 44。没选的：“替换先”，39 → 40 → 36 → 37 → 33 → 34 → …，第 33、34 项的实测检查直接写成 Rust，代价是它们晚好几天。

#### mcp 已答复 AC：mcp 35 排在哪

状态：已完成：mcp 35 量过不做（“mcp 已答复（2026-12-17，本轮选题）”）。

AC 第 35 项：“放回 34 之后（推荐）”。没选的：排到第 44 项之后。

#### mcp 已答复 AD：mcp 42 的 `.pyd` 用什么编

状态：有效：根 `AGENTS.md` 仍只让 `crates/dbb-format-py` 用 PyO3。

AD 第 42 项的 `.pyd`：“用 PyO3 0.30.1”。推荐的是手写 CPython 稳定接口（`extern "C"` 加 `raw-dylib` 链 `python3.dll`，不加 crate）；问时写明了 PyO3 要加 `pyo3`、`pyo3-ffi`、`pyo3-macros`（带 `syn`、`quote`、`proc-macro2`、`heck`）、`pyo3-build-config`（带 `target-lexicon`）、`libc`、`once_cell`，改掉 2026-12-10“只用三个 crate”的裁决。这一条只放开编 `.pyd` 的 crate，`dbmcp.exe` 仍是三个（AGENTS.md 人类裁决 2026-12-16）。

### mcp 已答复（2026-12-17，本轮选题）

状态：宽限 45 秒后来改成 55 秒（第 63 项）。

开工时整理了规划和候选（第 33、34、39 项、第 16 项暂停前的步骤和 12-11 的“已答复”移到了 `plan-history.md`），用户在对话里选了：

- 规划里的：第 35 项（batch）、第 40 项（紧凑 JSON）、第 36、37 项（脚本和测试改 Rust）、第 41–44 项（精简和替换），全选。
- 新候选（全选）：把接口清单发给 Ferry、清理 `work/`、AGENTS.md 精简、Blender 渲染可中止（起草时建议不做）。
- Rust 重构候选：“并进第 37、42 项（推荐）”：`test_spec_sync.py`、`test_license_headers.py` 随第 37 项、`fakeapp.py` 随第 42 项改成 Rust。没选的：单独排一项；暂缓。
- 调研（第二十五节）后起草第 45、46 项，把调研得出的做法补进第 35–37、41–44 项，问了四件事，用户都选了推荐：
  - 草稿：“确认（推荐）”。没选的：先不确认。

  - 规划和调研的改动：“提交（推荐）”，和各项的代码改动分开。
- 第 45 项做的时候问了两件事，用户都选了推荐：`work/` 的删除清单“移到回收站（推荐）”，没选的是永久删除、先不删；AGENTS.md 精简“提交（推荐）”，没选的是先不提交。
- 第 35 项量完问了一件事：四个任务 15 轮里只能省 1 轮，用户选“停下，记量过不做（推荐）”。没选的：再用一个小模型（haiku）量一次再定；照做 batch（为了一步撤销和整体回滚，偏离“没有可省的就停下”）。
- 第 46 项量完问了默认：子进程每张图多 2–4 秒、多约 0.4–0.6 GB，用户选“只在长渲染走子进程（推荐）”：Cycles 且 `max_seconds` 大于 50 秒。没选的：总走子进程；做成参数，默认本进程。
- 第 46 项探 SIGINT 时发现 Cycles 要 10–30 秒才停，问了宽限：用户选“宽限 45 秒，留半成品（推荐）”。没选的：照规划 10 秒；不发 SIGINT，直接结束进程。

#### mcp 已答复 AE：顺序

状态：被取代：顺序被 mcp 已答复 AG 改掉。

AE 顺序：“42 挪到 37 前（推荐）”：45 → 35 → 46 → 40 → 36 → 42 → 37 → 41 → 43 → 44。和 12-16 确认的顺序不同：第 37 项的 Rust 测试要 Rust 的信箱监听端，第 42 项正好做出它；代价是第 42 项的共用库从没精简过的代码里抽，第 41 项再一起精简。没选的：照 12-16 的原顺序，第 37 项先写一个能按脚本控制的 Python `fakeapp.py`。

#### mcp 已答复 AF：mcp 46 的做法

AF 第 46 项：“子进程，先量再定默认（推荐）”。没选的：做成参数、默认照旧；本进程借 `fluid.pause_bake()` 的副作用。

### mcp 已答复（2026-12-17 晚，本轮选题）

开工时整理了规划和候选（第 35、36、40、42、45、46 项，第 37 项第一至十二批的进展，各批引言，12-16 的“已答复”和上午的候选移到了 `plan-history.md`，`e5ab4a9`），用户在对话里选了：

- 规划里的：第 37 项剩下的实测驱动（问时的推荐）、第 41、43、44 项，全选。
- 小的新候选（全选）：h 查子进程渲染心跳中断（问时的推荐）、i 实测误报改成说明、g 文件头检查加上 `.rs`、j 升级 Codex 和 Claude Code。
- 较大或要用户参与的新候选（全选）：a 动画套用工具、k 真实环境更新到当前 main、l 精简扩到 `xtask` 和 `mailbox`、e 实测 Code Mode 绕过预览。
- Rust 重构候选：`test_daz_tools.py` 改 Rust 选“单独排一项，放在 37 之后（推荐）”。没选的：暂缓，记下日期和理由。
- 调研（第二十六节）后起草第 47–54 项和第 41 项的扩大（`69c8981`），问了三件事，用户都选了推荐：
  - 草稿：“确认，照草稿推进（推荐）”。没选的：确认但去掉几项；先不推进。

- 2026-12-17 晚用户选了：规划里待做的全部，新候选 a、e、g、h、i、j、k、l 和 `test_daz_tools.py` 改 Rust，成了第 47–54 项和第 41 项的扩大（同晚确认）。没选的 f、m、n 留到下一轮。

#### mcp 已答复 AG：顺序

状态：被取代：顺序被 mcp 已答复 AM、已答复 AQ 改掉。

AG 顺序：“小项和功能先（推荐）”：47 → 48 → 49 → 50 → 51 → 37 → 52 → 41 → 43 → 44 → 53。没选的：替换先（37 → 52 → 41 → 43 → 44 在前）。

#### mcp 已答复 AH：mcp 53 装几次

状态：被取代：mcp 53 由第 74 项替代（已答复 AQ）。

AH 第 53 项：“第 44 项之后装一次（推荐）”，连第 43 项的新插件一起装，每次装之前仍在对话里问。没选的：分两次装（现在先装服务器和扩展）。

### mcp 已答复（2026-12-18，本轮选题）

用户 12-18 的话：“继续推进/精修/简便化……先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”整理规划（`8a67de5`）后问了四组，用户都是全选：

- 规划里待做的：第 56 项（一个 Cargo 工作区）、第 52 项（`test_daz_tools` 改 Rust）、第 57 项（两边的代码合一份）、第 41 项（Rust 代码精简）。
- 要用户参与的：第 58 项（安装程序和发布包）、第 53 项（真实环境更新）、第 54 项（Code Mode 实测）；没选“都先不做”。
- 小候选：q（清理 `work/`）、r（AGENTS.md 去重去旧）、o（删 `.pyd` 里测试专用的函数）、n（让模型用用户的语言回答）。
- 其他候选：m（查第 46 项的遗留）、f（MCP Events 扩展）、p（插件和扩展合成一个）；没选“都留到以后”。
- 第 56 项由 Ferry 的会话做：用户在它那边选的，它 12-18 转达，排在它的第 31、34 项之后。
- 调研（GitHub、X、论坛和官方文档）12-18 做完，写在 `docs/调研-2026-12.md` 第二十七节；据此起草第 59–64 项和根目录规划的第 65 项，写进第 41、52、54 项的补充，确认前不按它们推进（待答问题 AM–AP）。
- 同日问了三件，用户都选了推荐的：

#### mcp 已答复 AM：mcp 59–64 的草稿和顺序

状态：部分被取代：之后的顺序被已答复 AQ 改掉。

AM：“照草稿确认（推荐）”：第 59–64 项和第 41、52、54 项的补充照草稿，顺序 59 → 60 → 52 → 61 → 62 → 63 →（等第 56 项）→ 57 → 41 → 64 → 58 → 53，第 54 项由用户定时间。没选的：确认但第 52 项留在第 56 项之后；先不确认。

问时的原文：

第 59–64 项的草稿和新顺序（59 → 60 → 52 → 61 → 62 → 63 →（等第 56 项）→ 57 → 41 → 64 → 58 → 53，第 54 项由用户定时间）：推荐照草稿确认。第 62、64 项的做法另见 AO、AP。

根目录规划里的写法：

AM（mcp 规划）：mcp 的第 59–64 项草稿和新顺序，连同第 57、58 项的 12-18 补充；12-18 同日确认（“照草稿确认（推荐）”）。

#### mcp 已答复 AO：第 62 项加不加

AO：“不加，记下理由（推荐）”：第 62 项只记调研的理由，不改服务器。没选的：加一句再实测。

问时的原文：

第 62 项（让模型用用户的语言回答）：推荐不加，把调研的理由记进本项就结束（官方建议 `instructions` 不写一般行为要求；实测类似的话仍常漏；Claude 桌面版可能根本不传）。另一种：加一句再前后各跑 5 次量，没有变化就撤回。

#### mcp 已答复 AP：第 64 项 MCP Events

状态：被取代：改做 Tasks，不做 Events（已答复 AV）。

AP：“照做，排在 41 之后（推荐）”。没选的：暂缓到有第二个客户端支持。

问时的原文：

第 64 项（MCP Events）：推荐照做，排在第 41 项之后。另一种：暂缓到有第二个客户端支持（12-17 晚列候选时的建议；现在只有 Claude Code 测试版支持，扩展仍是 Beta）。

### mcp 已答复（2026-12-18，第 41 项开工）

第 41 项开工时问了两件，用户都选了推荐的：

- 下载 jscpd：“下载并扫一次（推荐）”。问的时候说明了：主包约 29 KB，Windows 二进制包压缩约 9.3 MB、解压约 48 MB，放进 npm 缓存；只扫一次，报告不进仓库。没选的：不下载，只合并规划里列出的几处。
- `truthy`：“统一成 Python 语义（推荐）”。问的时候说明了：安装程序那份把空数组、空对象和 0.0 当真，其余 5 份当假；它只用在 Blender 探测脚本返回的 `installed`、`enabled`、`ferry_installed` 上，三个都是 Python 的 `True`/`False`，碰不到这个差别。没选的：保持现状，只在报告里记一笔。

### mcp 已答复（2026-12-18，第 41 项第三批）

第二批提交后问第三批（实测驱动的共用骨架）怎么做，用户答：“做，但是现在先不做，我累了，想休息了”。下面三种都没选，范围下次开工时再问。问的时候给的三种（行数和时间是按上次各项实测记录估的）：

- 只合规划点名的两类（推荐）：Blender 驱动的 `window_run`（7 份）、`background_phase`（5 份）和 Daz 驱动 `main` 里相同的收尾检查，估计减 250–300 行；重跑 Blender 3、4b、9a、11、13、22、46 和 Daz 4a、9b、19、22、29d、5b、5d、51，共 15 项，约 35 分钟，加上准备约 1 小时。
- 全部照规划合：估计减 400–500 行，重跑约 30 项（Blender 12 项、Daz 18 项，含第 2 项的五次 Daz 运行），约 1.5–2 小时。
- 第三批不做：记下理由，以后写新驱动时再抽共用部分。

### Ferry 已答复（原 plan.md，第 1–57 条，编号不变）

#### Ferry 已答复 1：技术路线

状态：部分被取代：“DAZ 端纯 DAZ Script”被 Ferry 已答复 8 推翻（通道改用自己写的 C++ 插件）。

技术路线：自己写，DAZ 端纯 DAZ Script，Blender 端只面向 5.x 的扩展；官方桥和 Diffeomorphic 只作参考（不 fork Diffeomorphic，不移植官方 C++ 桥）。

#### Ferry 已答复 2：版本范围

状态：有效：根 `AGENTS.md` 的裁决、`plan.md` 的“已拒绝”（2026-12-29）。

版本范围：DAZ Studio 只支持 6.26 及以后；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。不支持 DS 4.24。

#### Ferry 已答复 3：许可与发布

状态：有效：根 `AGENTS.md` 的裁决。

许可与发布：整个仓库 GPL-3.0-or-later；以后发到 `Dean20030514` 名下的公开仓库，推送按全局约定在推送日、经用户批准。

#### Ferry 已答复 4：实测素材

状态：有效：根 `AGENTS.md` 的安全规则；能读哪些内容以那里为准（2026-12-25 又加过）。

实测素材：允许只读使用用户素材库里的 Genesis 9、Starter Essentials、Genesis 8 等内容；不提交进仓库，不写进用户素材库，回传的形变只写到临时内容目录。

#### Ferry 已答复 5：Ferry 3 的验收口径

第 3 项验收口径（2026-12-05，用户在对话里确认“可以，按这个口径”）：(1) “顶点位置”按静止姿势比，摆姿势后的顶点误差等第 6 项的 JCM 一起解决；(2) “骨骼头尾”的尾按 DAZ 的末端点比，Blender 骨骼的尾端放在扭转轴上（长度为中心到末端的距离，官方桥和 Diffeomorphic 也这样），这个位置也按同一变换核对；(3) 并排截图只存在 `work/`，不进仓库。

#### Ferry 已答复 6：Ferry 5 验收的第二个角色

第 5 项验收的第二个角色（2026-12-05，用户在对话里选择“用 G3 女性代替”）：本机素材库没有 G8 基础角色（`data/DAZ 3D/Genesis 8` 下只有形变），改用 Genesis 3 Female 加 Genevieve 7。它的皮肤是 Iray Uber，正好补上 G9 PBRSkin 之外的那一类。只读使用，不提交。

#### Ferry 已答复 7：Ferry 6 的范围

第 6 项范围（2026-12-05，用户在对话里选择“修正形变+姿势驱动骨骼”和“本项加 Rigify 控制骨架”）：G9 上表情、身材等控制滑块驱动的骨骼通道有 316 个，做成可调滑块会锁住用户自己摆姿势的轴，所以本项先只做随姿势变化的修正，表情滑块按当前值固定；Rigify 控制骨架并入本项，验收的 20 个以上姿势也在 Rigify 骨架上做。

#### Ferry 已答复 8：Ferry 7 的通道：不用 DazScriptServer

状态：有效：根 `AGENTS.md` 的安全规则、`plan.md` 的“已拒绝”（不用 DazScriptServer）。插件后来合成一个（第 70 项）。

第 7 项的通道（2026-12-05，用户在对话里选择）：

- 不用 DazScriptServer（“不用，先做自己的通道”）。它是 bluemoonfoundry 的第三方插件（AGPL），不是 Daz 官方的，调用还要读所有 DAZ 实例共用的 API 令牌。
- DAZ 端的通道“自己写 C++ 插件”，推翻 2026-12-04“DAZ 端只用 DAZ Script、不写 C++ 插件、不用 DS6 SDK”中关于插件和 SDK 的部分。同日实测过另一条路：DAZ Script 的 `DzTimer` 在脚本返回后不再触发，常驻脚本循环可行，但用户选了更稳的插件。代价：SDK 是 Alpha/Beta，要用户用自己的 Daz 账号领取；另要 Qt 6.10.3 的 msvc 开发包；SDK 变了插件要重编。所以插件只管通道，其余照旧是 DAZ Script。
- “AI to DAZ”和“AI to Blender”（经 MCP 让 AI 助手操作 DAZ 和 Blender）是和 DazBlenderBridge、DAZ汉化同级的新项目，不是本仓库的规划项，在第 7 项之后紧接着开始。第 7 项的通道按能给它复用来设计。

#### Ferry 已答复 9：Ferry 8 的范围

第 8 项的范围和表情滑块（2026-12-05，用户在对话里选择）：第 8 项“Geograft 与隐藏面、头发、HD 形变、Blender 做的衣服回 DAZ”四块都做；可调表情滑块在第 8 项之后单列一项（新第 9 项，原第 9、10 项顺延为第 10、11 项）。

#### Ferry 已答复 10：Ferry 8 的子项和做法，不写 `.dhdm`

状态：有效：不写 `.dhdm` 还在 `plan.md` 的“已拒绝”里（2026-12-29）。

第 8 项的子项和做法（2026-12-05，用户在对话里选择）：

- 子项、顺序和验收按草稿确认（“确认，按这个顺序”）：8.1 Geograft 与隐藏面 → 8.2 头发 → 8.3 HD 形变 → 8.4 Blender 做的衣服回 DAZ。
- Blender→DAZ 的 HD 形变“烘成贴图”：不写 `.dhdm`（DAZ 只给签了额外条款的 PA 开放 HD 形变制作，`.dhdm` 是逆向猜出的格式，Daz 内容 EULA 有禁止逆向工程的条款），回传基础分辨率形变，细节烘成法线或置换贴图。
- 实测素材：第三方 G9 头发（Eirgrid、Mavick、BJ Shaved Hair V3）和 G8 的 Strand-Based Hair Mohawk 同样“只读、不提交、不写入素材库”（“可以，只读使用”）。

#### Ferry 已答复 11：Ferry 8.2 的验收和做法

8.2 的验收和做法（2026-12-05，用户在对话里选择）：

- 外壳精度“放宽验收”：保留用 Blender 法线推出的简单做法，位置验收改为最大误差不超过 2×偏移 + 0.001 cm、中位误差不超过 0.005 cm。DS 的法线不是由顶点位置按常见权重算出的（实测与 7 种权重、细分极限面法线都对不上），把 DS 静止时的推出方向导出再随姿势转动也只把卡通描边的超差顶点从约 68% 降到约 11%，最大误差仍约 0.18 cm，所以没有采用。
- SBH“在 G8F 上测”：Strand-Based Hair Mohawk 在 DS 6.26 里套不到 Genesis 9（`setTargetNode` 后目标为空），用随样本载入的 Genesis 8 Female 验收，只读使用，不提交。
- dForce 生成头发“放宽姿势验收”：3 个姿势下发根 99% 不超过 0.05 cm、最大不超过 0.5 cm（原为全部不超过 0.05 cm），只用于 dForce 生成头发。实测 G9 Pixie 每根发丝跟着发根所在三角形走，发根中位误差 0.00005 cm、99% 在 0.015–0.043 cm 以内、最大 0.075–0.36 cm。DS 按引导线把 8 根渲染发丝整体搬动（组内残差 0.00002 cm），Blender 与 DS 摆出的发帽一致；但最近三角形、最近四边形、按引导线发根段选面、插值顶点法线这几类坐标系都复现不了它的变换，少数组的旋转与发根处表面相差 30–93°，即使直接用 DS 的旋转，平移仍差约 0.2 cm，所以没有继续追。
- 发丝着色“改用实验做法”：Cycles 不用 Principled Hair BSDF，和 EEVEE 共用按 Daz MDL 近似的表面节点（Iray 也是用表面的 MDL 给发丝着色）；导入发丝时打开 EEVEE 的光线追踪（屏幕空间，Blender 默认的方式）；渲染对比里“Cycles 透明反弹至少 32”只在导入带镂空材质时检查。原因：Principled Hair BSDF 的颜色是一簇头发多次散射后的整体颜色，Daz 给的是单根发丝表面的颜色，按原做法 Pixie 在 Cycles 里偏浅透光（亮度比 2.92–3.51），Mohawk 发红；EEVEE 不开光线追踪时发丝之间不互相遮挡，Mohawk 偏亮发平（4.47–5.41）。代价：Cycles 里没有真正的头发散射模型（毛躁、背光透亮等效果弱一些），导入会改场景的 EEVEE 设置，EEVEE 渲染变慢。

#### Ferry 已答复 12：Ferry 9 的范围、做法和验收

状态：部分被取代：身材滑块“保持固定”被 Ferry 已答复 24 推翻。

第 9 项的范围、做法和验收（2026-12-06，用户在对话里选择）：

- 范围选“脸部表情”“身体姿势控制”“ARKit 52 面捕名字层”。
- 身材滑块“保持固定”：照旧在 DAZ 里定好再发送，导出时烘进网格和骨架；记作对规划原文“表情、身材滑块”的偏离。
- 导出量“发送时按组勾选”：形态键每个存整份顶点，G9 脸部全部约 370 个、约 110 MB 内存，所以由用户在 DAZ 的发送对话框里按组选，记住上次的选择，第一次全勾。
- 验收草稿“确认，按这个做”（见规划项第 9 条第 1–6 条），连同做法：用户照旧直接摆原骨骼，滑块的部分放在隐藏辅助骨骼上按欧拉分量叠加，关节中心移动用两根隐藏骨骼精确等价。ARKit 层的验收不在这份草稿里，9.3 开工前再确认。

#### Ferry 已答复 13：Ferry 9.3 的范围和验收

9.3 的范围和验收（2026-12-06，用户在对话里选择）：

- 除核心的名字层和回传外，“录制导入 CSV/TXT”“实时预览 iFacialMocap”“导出 52 个 ARKit 形态键”“头部旋转写到头颈骨骼”四项都做。后三项超出规划原文“名字层”的范围，经用户选择并入本项；调研里的需求数：实时预览 3 处、导出形态键 2 处、录制导入 1 处。
- 名字层和录制导入的验收草稿“确认，按这个做”；三项扩展的子项顺序（9.3a–9.3d）和验收草稿“确认，按这个做”（见规划项第 9 条“9.3 的子项和验收”）。
- 测试数据“只用合成数据”：不用真实录制，左右方向写进已知局限，导入时提供左右对调开关。

#### Ferry 已答复 14：Ferry 10 的范围、做法和验收

第 10 项的范围、做法和验收（2026-12-07，用户在对话里选择）：

- 范围四块都做：“10.1 DAZ→Blender 动画”“10.2 Blender→DAZ 动画”“10.3 dForce 模拟结果→Blender”“10.4 DAZ 动画转到 Rigify”。
- 关键帧“逐帧烘焙”（不保留 DAZ 原关键帧的时间和插值）；帧率“跟随来源”（不重采样）。
- 验收和接口改动“确认，按草稿做”（见规划项第 10 条）：交换格式升 0.10，公共接口只加可选参数，默认行为不变。
- 10.4 的手部扭转“加前臂扭转控制器”（2026-12-07）：第 6 项让 DAZ 前臂的扭转等于手的扭转，DAZ 动画里手相对前臂的扭转在 Rigify 下摆不出来（试转时右前臂轴外的点差 5.2 cm）。每只手臂加一个可见的 `forearm_twist.L/.R`，只能绕前臂轴转，值为 0 时与第 6 项相同；转动画时手相对前臂的扭转键在它上面。代价：改了第 6 项的骨架，第 6 项的检查要重跑。
- 10.4 的 IK“以 FK 为准”（2026-12-07）：转完后四肢留在 FK（每帧 0.001 cm 内），IK 的键只对齐关节位置，自转按 Rigify 的铰链来，偏差写进已知局限。起因：Rigify 自带的 IK 对齐在 DAZ 动画上差 2–3.5 cm（手臂）到 26 cm（人物走远时的腿），自己按整块矩阵迭代又发散。
- 10.4 的 IK 关节容差“放宽到 0.01 cm”（2026-12-07）：迭代到 16 轮、取最好的一轮都压不到 0.001 cm，根因是 Blender 的 IK 求解器只精确到约 0.00002 cm，腿接近伸直时在膝盖放大 20–100 倍（实测最大约 0.006 cm）。FK 仍按 0.001 cm。
- 10.4 之后补跑第 9 项时，9.3a 核对里的双四元数蒙皮差异“记为已知局限”（2026-12-07）：`rigify-20-amp30-posed` 中骨盆和左大腿扭转骨相对转了约 172°，Blender 的 Preserve Volume 与 DAZ 选半球的规则不同，37 个顶点差 0.62 cm（见第 10 项状态里的“补跑第 9 项时发现”）。检查和验收口径都不改，这一组照旧判失败。原因：Blender 自带的蒙皮做不到与 DAZ 一致（顶点组按权重从大到小排也还差 0.065 cm）。

#### Ferry 已答复 15：Ferry 11 的范围、名称、发布渠道

状态：部分被取代：公开名 Ferry 被已答复 AS 改成 Ropeway，“标识、DLL 名、`DBB_*` 不改”被已答复 AT 改掉，`install.cmd` 被“已答复（2026-12-23，第 72 项）”改掉。不做 DIM 包、不投 extensions.blender.org 仍有效（`plan.md` 的“已拒绝”）。

第 11 项的范围、做法和验收（2026-12-07，用户在对话里选择）：

- 对外名称“自创名，不带商标”，选了“Ferry”（候选 Ferry、Tandem）。原因：Blender 商标政策不许产品名用“Blender”，现名又像官方的“Daz to Blender Bridge”。仓库文件夹、扩展 id `dbb_bridge`、DLL 名和 `DBB_*` 变量不改（DazBlenderMCP 依赖它们）。原“待答问题”第 1 条就此答复。
- DAZ 端“一键安装+插件菜单”：`install.cmd` 把脚本放进 DAZ 的第一个内容目录，DLL 复制进 `plugins`（UAC），本机每个 5.2+ 的 Blender 装扩展；插件在 `File > Send To` 下加两个菜单项；`uninstall.cmd` 全部撤掉。不做 DIM 包。
- Blender 端“只发 GitHub Releases”：不建 GitHub Pages 扩展仓库，不投 extensions.blender.org。
- 子项、许可和验收“确认，按草稿做”（见规划项第 11 条）：加 GPLv3 第 7 节链接例外（同 DazBlenderMCP），发布包带预编译 DLL，第一版 0.1.0。

#### Ferry 已答复 16：Ferry 12 的范围、做法和验收

第 12 项的范围、做法和验收（2026-12-07，用户在对话里选择）：

- 本轮任务“使用简便化”（候选还有代码精简、性能与包体积、发布到 GitHub）。规划原有 11 项都已完成，本项是规划外新加的一项。
- 子项 12.1–12.4 都做（12.4 追加衣服原标“可选”，也选了）。
- 回传自动用的内容目录“排第一的那个”：DAZ 内容目录管理器里排第一的，与 `install.cmd` 装脚本的位置相同；不弹框，提示写明位置（没选“第一次仍弹框、预先填好”）。
- 版本号“升到 0.2.0”：0.1.0 没发布，但已装进用户的真实环境，升版后开发期间真实 DAZ 加载新 DLL 时，版本握手会如实提示两端不同。
- 验收草稿“确认，按草稿做”（见规划项第 12 条）；12.4 的做法和验收开工前另行确认。

#### Ferry 已答复 17：Ferry 12 做到一半时的决定

第 12 项做到一半时的决定（2026-12-07，用户在对话里选择）：

- 12.2 的格式版本“保持 0.10”：只加可选字段（同 10.2、10.3 的先例），旧读者忽略它，真实环境装的 0.1.0 也能读新包；规划原写升 0.11，但 0.x 要求次版本相同，升了旧包就读不了，与验收 2 冲突。12.4 加的字段照此办理。没选“升 0.11 并兼容读 0.10”（要改公共接口 `is_compatible`）和“严格升 0.11”。
- 12.4 的做法和验收“按草稿做”（见规划项 12.4 和验收 4）；没选“只选衣服时连人物一起导出”（不改格式、核对更准，但每次都导出整个人物）和“本轮不做”。
- 验收 1 “按实测改写”：`-noPrompt` 下只有对话框窗口会让 DAZ 退出，MessageBox 立刻按默认答复并记进日志，所以没弹框改为看日志判断。

#### Ferry 已答复 18：Ferry 13–16 的范围和顺序

第 13–16 项的范围、顺序、做法和验收（2026-12-07，用户在对话里选择）：

- 本轮任务“四项全做”：代码与文档精修、增量更新已有人物、性能与包体积、发布到 GitHub 的准备。规划原有 12 项都已完成，四项都是规划外新加的。
- 顺序和验收“按草稿做”：13 精修 → 14 增量更新 → 15 性能 → 16 发布准备（0.3.0）；没选“性能放到增量更新前面”。
- 交换格式“合并只升一次到 0.11”：14.2 只发姿势的包不带网格、15.3 大数组改存二进制都要改格式，两项一起升；真实环境装的 0.2.0 读新包会提示版本不符，验收后重装（另问）；DazBlenderMCP 跟着改。没选“不改格式”（只发姿势时照旧导出整个人物，包的大小不变）。
- 第 14 项三块都做：Rigify 骨架上挂衣服、只发姿势和动画、补发滑块组。
- 精修时删两类脚本：没有命令和文档引用的测试脚本，和 DazScriptServer 的探测脚本；30 个 `probe_*.dsa` 保留。

#### Ferry 已答复 19：Ferry 15.3 的两处偏离

15.3 的两处偏离（2026-12-08，用户在对话里选择）：

- 顶点“用 float64”：Daz 导出的静止形状有 10966 个值不是精确的 float32（JS 里用 double 算出），G9 顶点存 float32 时导入后 721 个顶点坐标、27503 个形态键坐标差 1 个 float32 步长，过不了“导入结果逐位相同”；只有顶点存 float64（G9 包多约 0.5 MB），形变增量、权重、UV、下标照规划用 float32/uint32（实测无损）。没选“照规划全用 float32、验收放宽到 1 个步长”。
- 包体积“只算交换数据”：G9 测试包 80.3 MB 里 28.9 MB 是 Daz 生成的眼睛贴图 PNG，二进制化不改它们；“降到 1/3 以下”按 objects（交换数据）算，贴图另列。没选“整个包都要 1/3 以下”（要另想办法压贴图，超出 15.3）。

#### Ferry 已答复 20：Ferry 16：首发版本、仓库名、邮箱、签名

状态：部分被取代：首发版本 0.3.0 和仓库名 `ferry-3d` 被已答复 AT 改成 0.5.0 起、`ropeway`。不可变发布、noreply 邮箱、不做代码签名、不发布告仍有效（`plan.md` 的“暂停”一节）。

第 16 项开工时问的几件事（2026-12-08，用户在对话里选择）：

- 首发版本“0.3.0”：0.1.0、0.2.0 只在本机试装过，CHANGELOG 的 0.2.0 改标“没有公开发布”，AGENTS.md 的“第一版 0.1.0”改掉。没选“1.0.0”。
- 仓库名“ferry-3d”。没选 `ferry-figures`、`ferry-character-bridge`、`ferry`（重名多）。
- 提交邮箱“改成 noreply”：第一次推送前把本地历史里的作者和提交者邮箱改成 GitHub 的 noreply 地址（哈希会变，规划里记的哈希对照更新）。没选“保持现在的邮箱”。
- 发布设置只选“开不可变发布”（先建草稿 Release、传文件，再发布；仓库设置由用户打开）；不做代码签名，暂不发布告。

#### Ferry 已答复 21：Ferry 15 “写文件不超过 2 秒”的口径

第 15 项验收“DAZ 写文件不超过 2 秒”的口径（2026-12-08，用户在对话里选择）：不算 DAZ 自己合成贴图的时间（写出阶段的 materials 部分，G9 会话第一次导出 0.71 s，任何导出方式都要花）；G9 第一次 2.59 − 0.71 ≈ 1.88 s，第二次 1.65 s，都达到。没选“按第二次导出算”和“继续压缩”（`getNumAffected` 提前结束有无声丢权重的风险；C++ 批量读要推翻“导出只用 DAZ Script”）。同日用户同意把 0.3.0 装进真实环境，补跑 14.2 验收 3。

#### Ferry 已答复 22：源文件许可头

源文件许可头（2026-12-08，用户在对话里选择）：写进规划“加成 16.4”（没选单列成新的一项）；版权行“两者都写”，即 `Copyright (C) 2026 Dean20030514 and Ferry contributors`（没选只写 `Dean20030514` 或只写 `Ferry contributors`）；范围“一起加”：Python、DAZ Script、C++ 之外，`CMakeLists.txt`、`.def`、`install.cmd`、`uninstall.cmd`、`daz_run.ps1` 也加。

#### Ferry 已答复 23：Ferry 15.5

DAZ 导出控件和形变阶段提速（2026-12-08，用户在对话里选“好，在这里做”）：把 15.4 的提速做法用到控件和形变两个阶段，规划外加做，记为 15.5；导出内容必须不变。

#### Ferry 已答复 24：Ferry 17–21

第 17–21 项（2026-12-08，用户在对话里选择）：

- 本轮任务：精度修正四项（“多 UV 集”“关节限位”“姿势预设翻倍”“Rigify 手部”）和新功能四项（“相机与灯光”“身材滑块可调”“材质更像 Iray”“Blender 衣服平滑防穿插”）全选。规划原有 16 项之外新加。
- 规划草稿“按草稿做”：顺序、范围和验收照第 17–21 项；没选“另加 Mixamo/BVH 套到 Genesis”和“先只确认第 17 项”。
- 身材滑块“同意，分阶段做”：推翻 2026-12-06 的“身材滑块保持固定”（第 12 条）；21.0 探测后凭数字再确认 21.1 的范围，21.2 的验收在 21.0 之后定。没选“只做 21.0 探测”和“本轮不做”。
- 交换格式“合并升一次到 0.12”：第一个改格式的子项时升，本轮其余改动都进 0.12，插件版本 0.4.0（发布另问）。没选“在 0.11 里加可选字段”。
- Blender 5.3.1：用户选“下官方安装包、用户点 UAC”；核对时发现本机 Blender 5.3 已于 2026-12-08 03:53 装成 5.3.1（卸载记录 5.3.1），没有下载安装。

#### Ferry 已答复 25：Ferry 18.2 没达到的三项验收

18.2 没达到的三项验收（2026-12-09，用户在对话里选择）：先选“先再试睫毛”（EEVEE 专用输出按 AO 压暗，G9 1.37、G3 1.66，仍不够，没改导入器），再选“接受，做第 19 项”：(a) EEVEE 睫毛 1.66–1.96、(b) EEVEE 下半透明 PBRSkin 样板的高光部分 1.16–1.52、(c) PBRSkin 10 mm 薄板 Cycles 0.86 按偏离接受，原因是 EEVEE 的引擎限制（a、b）和查不到原因的薄板差距（c），见 18.2 的“没达到”。没选“加 AO 但仍记偏离”。

#### Ferry 已答复 26：Ferry 19.1 的偏离

19.1 的偏离（2026-12-09，用户在对话里选择）：先选“先补全部相机选项”，偏离 (4) 改为补做 `allCameras`（见 19.1）；再选“接受，做 19.2”：(1) 合成投影容差 2e-3 像素（单精度）、(2) 自动适配的对照改为横图自动适配和竖图水平适配、(3) 裁剪固定 0.01–10000 m、(5) 往返和回 DAZ 再渲染留到 19.3，按偏离接受。

#### Ferry 已答复 27：Ferry 19.2 的偏离

状态：部分被取代：“视图变换不动”被已答复 BD（第 113 项）取代。

（其中“视图变换不动”2026-12-29 被根目录第 113 项取代，问题 BD）19.2 的偏离（2026-12-09，用户在对话里选择）：先选“先补近似项”，偏离 (1) 的四项实测后改了模型（见 19.2 补近似项）；再选“接受，做 19.3”：(2) 色调映射只换算成曝光（Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 不换算，视图变换不改，默认 AgX）、(3) EEVEE 里没有聚光的 Beam Exponent 衰减和 IES 光型，以及补近似项后仍记录的近似（球形和圆柱形聚光按矩形拟合、双面圆柱灯亮 1.60 倍、太阳低于 2° 没校准、SS Haze 等天空设置不带、EEVEE 里面状聚光没有光锥、圆管灯没实测），按偏离接受。没选“先补 (2)(3)”。

#### Ferry 已答复 28：2026-12-10 这一轮

状态：部分被取代：推送日 2026-12-20 的安排被 Ferry 已答复 38 取消。

2026-12-10 这一轮（用户在对话里选择）：

- 任务：“做完 19.3 相机回 DAZ”“第 20 项衣服平滑防穿插”“第 21.0 身材滑块探测”。没选“今晚发布 0.3.0”（当天是推送日，本机时间 21:5x）：第 16 项剩下的推送步骤改到下一个推送日 2026-12-20。
- 精修“瘦身 plan.md”：照 13.1 的做法，第 13–18 项的原文和第 13–19.2 项的完成记录挪进 `history.md`（39.5 KB，原 114 KB；核对脚本确认原文每一行都还在，只有 3 处标题和指针是有意改的）。没选“这轮不做”。
- Rust 重构候选（全局约定每轮列出）：安装器 `packaging/install.py` 改成 Rust 单文件 exe，“排进规划”，新加第 22 项，排在第 21 项之后（草稿待确认）。没选“不排进规划”。

#### Ferry 已答复 29：2026-12-10 收尾：Ferry 20、21.1、19.3

2026-12-10 同一轮收尾（用户在对话里选择）：

- 第 20 项验收第 2 条裙子那条（pose3 平滑后 1/544 个顶点在大腿里，G9 Base Shirt 是 0）：“接受并写进已知局限”，按偏离接受，第 20 项记为完成；实测检查对裙子 pose3 至多允许这 1 个（`check_clothing_g9.py` `ACCEPTED_INSIDE`）。没选“继续调平滑”“换比较标准”。
- “保留 Blender 的面组”在投影模板下改变 DAZ 的变形（pose3 1.09 cm）：“保留，对话框加提示”：Blender 导出对话框显示一行提示、导出和 DAZ 载入时各给一条警告。没选“只写在说明里”“去掉这个选项”。
- 第 21.1 项范围：“按规划做，睫毛类照旧烘进”：21.0 没发现朝向和分轴缩放，范围不变；只作用于睫毛、卡通眼等贴合人物的 30 个身材控制不做成滑块，导出时照旧烘进网格。没选“睫毛类也做滑块”“先不做 21.1”。
- 19.3 验收第 2 条的比较口径（剔除质心窗口里有邻近标记的光的标记）：“接受这个口径”。没选“改测试场景后重跑”。

#### Ferry 已答复 30：Ferry 21.1：骨骼末端

21.1 里骨骼末端怎么随滑块走（2026-12-11，用户在对话里选择）：“写进包，21.2 再用”：DAZ 把身材滑块驱动的末端公式写进包（`DrivenPivot.point` 为 `end`），Blender 存在人物上，留给 21.2 重建静止姿势时用；末端不移动顶点，也不改骨骼头，所以 21.1 里 Blender 骨骼的显示长度和朝向停在发送时的身材，验收 2 的“骨骼头”照比，末端只核对存下的公式。

#### Ferry 已答复 31：Ferry 21.1 验收 1 的容差

21.1 验收 1 在 Blender 里的容差（2026-12-11，用户在对话里选择）：“改为 2e-4 cm”。原写 1e-5 cm；合成人物（约 40 cm 高，对象带旋转和缩放）在 Blender 里最大差 1.13e-4 cm，发送时的身材也有 5.7e-5 cm，是 float32 的下限（只改对象缩放、数学上网格不变时，骨架形变后的网格坐标也变 9e-5 cm）；`pose.py` 自身的比对保持 1e-9 cm。

#### Ferry 已答复 32：Ferry 21.1 验收 2 的容差

21.1 验收 2 的实测容差（2026-12-11，用户在对话里选择）：“接受，容差改 0.02 cm”。原写拨身材后 0.001 cm、发送时的身材值下与改前 0.0005 cm；实测 G9 的 25 组顶点最大 0.0175 cm、骨骼头 0.0132 cm，发送时的身材值下 0.0138 cm（嘴的 tongue05），各组差不多、不随身材和姿势幅度变大。来源是 Blender 局部空间约束在 G9 深骨链上累积的 float32 误差：只静音中心约束对降到 0.0008–0.0014 cm，再把缩放挪到骨骼自身通道降到 6e-5 cm；
这两种做法一个违反“原骨骼通道不加驱动”（2026-12-06），一个在发送值处也去不掉（发送时的辅助缩放本身不为 1）。不勾身材组时仍按 0.0005 cm（实测通过）；修正形变 1e-3、12.4 和 14.3（Blender 对 Blender）的 0.001 cm 不变；双四元数混合缩放的顶点照旧单列。没选“先试一种改法再量”（中心约束对换成单个位置约束，预计只减半）和“改成按按钮重建骨架”（不能实时拨、不能做动画）。

#### Ferry 已答复 33：2026-12-11 这一轮

2026-12-11 这一轮（用户在对话里选择）：

- 规划整理（用户要求“先整理并清理规划/所有候选项”）：第 19–20 项的原文和“已答复”第 1–23、25–27 条原样挪进 `history.md`，编号不变（plan.md 45 KB → 约 27 KB；核对脚本确认原文每一行都还在，只有有意改写的“现状”、待答问题和标题不在）；新加“候选”一节。
- 任务“按推荐做”：21.2 应用到静止姿势、候选第 10 条 `live-testing.md` 瘦身、0.4.0 发布准备。没选“只做 21.2”。后两项在规划外，范围和验收起草后经用户在对话里确认再排进规划。

#### Ferry 已答复 34：2026-12-11 对草稿的答复

2026-12-11 对本轮草稿的答复（用户在对话里选择）：

- 21.2 “确认，按草稿做”：21.2a 应用身材、21.2b Rigify 原地重建、21.2c 身材预设回 DAZ，验收照草稿。没选“先只做 21.2a”。
- Rigify 控制骨架上已有动画时“烘到 DAZ 骨骼再转回”（用 10.4 的转换）。没选“拒绝应用并提示”。
- 第 23、24 项“两项都确认”，顺序 23 → 21.2 → 24。没选“只做 23，24 先不做”。
- 第 24 项验收 2 的 DAZ 部分“临时卸掉 0.3.0，验收后装 0.4.0”：卸载和安装每步另问，UAC 由用户点。没选“只跑 Blender 部分”。

#### Ferry 已答复 35：Ferry 21.2 实测中的两处

状态：部分被取代：Rigify 的 IK 判定口径被 Ferry 已答复 41 改掉。

21.2 实测中的两处（2026-12-11，用户在对话里选择）：

- 14.3 补发滑块组在 BaseAnime 这类身材下被误拒（21.1 就有：补组包按第 26 条不带身材组，读眼睛静止转角和身材滑块的 BaseAnime 眼部形态在那边是修正形态、静止网格取 0，Blender 里的人物取 base 0.0968，样本差 0.0041 cm）：“现在修”：Blender 的贴合检查按导入时存下的形态，把这类形态从 base 退回 0 再比一次（精确抵消，0.001 cm 容差不变），不改交换格式。没选“记为已知局限”。
- Rigify 的 IK/FK 检查（随机 IK 动画下 IK 状态的关节与 DAZ 关键帧差约 3 cm，不应用身材的基线同样 3.03 cm）：“按基线口径验收”：21.2 只验应用身材不让 IK 变差（与基线之差 ≤ 0.02 cm，21.1 的容差），FK 仍按基线加 0.001 cm；那 3 cm 记为 10.4 转换在随机 IK 动画上的现象，排进候选另查（候选第 13 条）。没选“先查清 3 cm 的根因”。

#### Ferry 已答复 36：2026-12-16 这一轮

2026-12-16 这一轮（用户在对话里选择）：

- 本轮任务：“第 22 项 Rust 安装器”“候选 1 Mixamo/BVH 套到 Genesis”“精修：候选 11、13”“Rust R2：开发工具换 Rust”，四项全选。范围和验收起草后经用户在对话里确认再排进规划。
- Rust 重构候选排期：“R2→R4→R3 依次排进”。没选“排 R2、R4，R3 暂缓”和“都暂缓”。
- 第 22 项的 CI：“本机编，CI 只在 ubuntu 检查”（对 Windows 目标 `cargo check`，跑与平台无关的单元测试）。没选“每月定时在 Windows runner 编并测”。
- 第 22 项的测试：“改写成 Rust 等价测试”。没选“留作驱动 exe 的 Python 黑盒测试”。

#### Ferry 已答复 37：2026-12-16 对草稿的答复

状态：部分被取代：exe 名 `ferry-install.exe` 被“已答复（2026-12-23，第 72 项）”改掉（只有一个 `ropeway.exe`）。

2026-12-16 对本轮草稿的答复（用户在对话里选择）：

- 第 22、25、26、28、29 项草稿和顺序“确认，按草稿和顺序做”：25.1 → 22 → 26 → 27，25.2 等 DazBlenderMCP 改好再做，28、29 排在后面、开工前定范围；exe 叫 `ferry-install.exe`。没选“确认，但第 22 项先做”和“先只确认 25.1”。
- Blender 5.2.6（12-15 发布，本机和 CI 都是 5.2.5）：“下官方安装包，我点 UAC，CI 一起改”，单独一次改动。没选“这轮不升”。本机的 5.2 是解压包装的（卸载记录里只有 5.3.1 的 MSI），所以用同一来源的官方 zip 照原样替换，旧文件夹改名留作备份（8f149db）。

#### Ferry 已答复 38：发布暂停

状态：有效：根 `AGENTS.md` 2026-12-16 的裁决、`plan.md` 的“暂停”一节。

发布（2026-12-16，用户在对话里声明）：“在我要求发布之前，不考虑发布的事”。第 16 项的发布步骤不再排在推送日 2026-12-20，等用户要求时再做；各项的范围和验收里不再安排发布、版本号或发布说明，用发布包做的安装验收（如第 22 项验收 3）照旧。

#### Ferry 已答复 39：Ferry 27 的草稿

第 27 项草稿（2026-12-16，用户在对话里选择）：“确认，按草稿做”，没选“确认，加上脚步锁定”。骨骼名表和名字规整：“先用 Python，第 29 项时一起换”，记为对全局约定（新功能落在还没替换的部分时先替换）的偏离；没选“先做第 29 项的 wheel”。Mixamo 文件：“没有，只用合成数据”，FBX 读入的比例和绑定姿势记为没实测。

#### Ferry 已答复 40：2026-12-17 这一轮

2026-12-17 这一轮（用户在对话里选择）：

- 规划项：“26 IK 根因+重复审计”“27 Mixamo/BVH 套到 Genesis”“28 插件信箱换 Rust”“29 交换格式库换 Rust”，四项全选，按建议顺序 26 → 27 → 28 → 29。
- 候选：“15 安装器诊断”“9 Geograft 形变联动”“5 不靠 DLL 的接收”，范围和验收起草后经用户在对话里确认再排进规划。没选“本轮不加候选”。
- 清理（候选第 12 条）：“都删”。已删 `work/` 里的旧实测输出（27.95 GB → 0.57 GB），留下本轮要用的 `daz-runs/20261211-113019-Shape212`（26.1 的基线包 `pkg-v1`）、`daz-runs/20261216-223904-LinkG9`（`accept_release.py` 取的最新 G9 包）和 `real-install`（真实环境的安装记录）；`Blender 5.2.5-old` 经 UAC（用户点“是”）删掉。没选“这轮不清理”“只删 work 里的旧 run”。
- 第 25 项验收 2 的措辞：“改成实测结果”（原待答问题第 1 条）。没选“保留原文，记为偏离”。

#### Ferry 已答复 41：Ferry 21.2 的 IK 判定

21.2 的 IK 判定（2026-12-17，用户在对话里选择）：“按 26.1 的限值判”。`apply_shape_g9.py` 的 `rigify_ik_fk` 不再要求应用体型后的 IK 误差与基线之差 ≤ 0.02 cm（第 35 条），改为应用后和基线都按 26.1 的限值：DAZ 骨骼弯 0.5° 以上的肢体（及肢体以外的骨骼）关节 ≤ 0.01 cm，更直的 ≤ 0.2 cm。原因：26.1 修好之后两边不再共有约 3 cm 的同一个偏差，剩下的差在接近伸直的膝盖上（应用后 0.0538 cm、基线 0.0136 cm，弯 0.29°），是 IK 求解器在伸直附近停在近处，与体型无关。没选“只比弯曲的肢体”（弯曲的肢体与基线之差 ≤ 0.02 cm，接近伸直的只记录）。

#### Ferry 已答复 42：Ferry 26.1 的反向弯曲

26.1 的反向弯曲（2026-12-17，用户在对话里选择，原待答问题第 1 条）：“接受，记为局限”。DAZ 骨骼往骨架静止弯曲的反方向弯时，Blender 的 IK 求解器可能停在伸直处（随机幅度 45° 时 60 帧有 1 帧，肘弯 61°，差 15 cm；15° 时 120 帧没有），记为第 26 项的已知局限，不再处理；FK 不受影响，转换后四肢留在 FK。没选“所有骨架的下段 `MCH-*_ik` 固定预弯 30°”（实测 180 帧没有这种帧，但改变所有骨架的静止姿势）和“再找更广的办法”。

#### Ferry 已答复 43：Ferry 30–32 的草稿

状态：部分被取代：“排在 29 后面”被 Ferry 已答复 49 改掉；其中的 Ferry 32 后来不做（已答复 AU）。

候选第 15、9、5 条的草稿（2026-12-17，用户在对话里选择，原待答问题第 1 条）：“确认，排在 29 后面”。按对话里的草稿排成第 30 项（安装器诊断）、第 31 项（Geograft 形变跟随宿主）、第 32 项（不靠 DLL 的接收端）。没选“先不加”。

#### Ferry 已答复 44：Ferry 27 的两处偏离

第 27 项的两处偏离（2026-12-17，用户在对话里选择）：

- 套用方式：“改成直接算”，没选“照规划用约束”。
- 参考姿势：“对齐源的静止姿势”，没选“固定摆成 T 姿势”。
- 写进第 27 项。

#### Ferry 已答复 45：Ferry 28 的草稿

第 28 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，写进第 28 项。验收后真实 `plugins` 里装回 0.4.0 的 DLL；没选“确认，但留新 DLL”。

#### Ferry 已答复 46：Ferry 29 的草稿

状态：部分被取代：Ferry 29 草稿里“Python 接口的名字不变”被已答复 AW（第 77 项）改掉。

第 29 项草稿（2026-12-17，用户在对话里选择）：“确认，按草稿做”，没选“先不做”。确认的草稿写进第 29 项，包括：新加 PyO3 依赖（只用在 `crates/dbb-format-py`）；编好的模块直接放进扩展包、不用 wheel（对第 29 项原文的偏离）；`tests/daz/*.py` 和 7 个实测驱动不放进第 29 项（候选 R5）；分 29.1–29.4 四批。

#### Ferry 已答复 47：Ferry 29.1 和旧版的差异

29.1 和旧版的差异（2026-12-17，用户在对话里选择）：“接受，记为局限”，没选“先逐条说明”。PNG 压缩出的字节不同、numpy 标量回来是 Python 数、灯光记录里的 NaN 和无穷大报 `ValueError`、格式不对的输入报的消息不同、私有辅助函数没了、`check_erc.py --negative` 停用（候选 R5 时恢复），都记为已知局限（`history.md` 29.1 一节）。

#### Ferry 已答复 48：2026-12-17 第二轮

2026-12-17 第二轮（用户在对话里选择，规划整理 9960da9 之后）：

- 规划项：“25.2+29.2”“30 安装器诊断”“31 Geograft 跟随宿主”“32 不靠 DLL 的接收端”，四项全选。
- 候选：“18 通知 MCP 第 27 项”“17 DAZ Script 重复审计”“16 脚步锁定”，三条全选；范围和验收起草后经用户在对话里确认再排进规划。没选“本轮不加候选”。
- 调研：开工前先在 GitHub、X、论坛查（同第 36、40 条的做法），各项的结果补进 `docs/调研-2026-12.md` 第 18 节。

#### Ferry 已答复 49：第二轮调研之后

状态：部分被取代：其中的 Ferry 32 后来不做（已答复 AU）。

第二轮调研之后（2026-12-17，用户在对话里选择）：

- 顺序：“加做 29.3，排在 32 前”：33 → 36 → 25.2+29.2 → 30 → 31 → 34 → 29.3 → 32 → 35.0，29.4 留到以后。第 32 项要改在场文件的进程号，碰到 29.3 才换的 `mailbox.py`，按全局约定先换；30、31 不碰 Python 部分，提到 29.3、29.4 之前，是对第 43 条“排在 29 后面”的偏离。没选“照原顺序做完整个 29”和“32 先做，在 Python 里改”。
- 第 30 项的 DLL 核对：“和发布包里的 DLL 比”（同 `status`），不改安装记录格式；对第 30 项原文“哈希与安装记录是否一致”的偏离（`install.json` 只记路径）。没选“安装记录加 DLL 哈希”。
- 第 31 项的做法：“按差值设”（先设宿主，再把移植物形变的原始值设成原始值 + 目标值 − 当前值；只有 auto-follow 时等于原文的设 0），对第 31 项原文做法 A 的偏离。没选“照规划设 0”。
- 新草稿：“33 登记 motion 接口”“34 DAZ Script 重复审计”“35 脚步锁定（先测）”“36 导入无符号缓冲”，四条全选，按对话里的草稿排成第 33–36 项。

#### Ferry 已答复 50：合并两个项目

合并两个项目（2026-12-17，第 30 项提交之后）：用户问“要不两个项目合并吧，感觉重合程度不低啊”；对话里的建议是先合仓库、不合产品，分两步；用户选“起草合并规划”，草稿是第 37 项（e33b3c6）。

#### Ferry 已答复 51：两份合并草稿

状态：部分被取代：两边并列、各管各的子目录和规划，被已答复 AQ、AR 取代（根 `AGENTS.md` 2026-12-18）。

两份合并草稿（2026-12-17）：DazBlenderMCP 的会话也起草了一份（它规划的第 55–58 项），两个会话都倾向对方的。对话里按逐条比较的表定：布局用它的（`DazBlender\bridge`、`DazBlender\mcp` 并列：嵌在对方根目录下会继承对方的 `.cargo\config.toml` 和 AGENTS.md，当晚它那边已因此被覆盖过一次 `xtask.exe`）；两个会话并行、各管自己的子目录（它的）；根目录一份规划管合并和跨两边的事，两边各留自己的（它的）；共用代码写成具体规划项（它的第 57、58 项）；合并历史的做法两份相同；这边补四点（见第 37 项）。用户选“按这张表定”，没选“我来逐条定”。这边第 37 项的草稿作废，改成指向它的第 55–58 项。

#### Ferry 已答复 52：合并规划的确认

状态：部分被取代：同 Ferry 已答复 51，两个会话改成按项分工（已答复 AR）。

合并规划的确认（2026-12-17，在 DazBlenderMCP 的会话里答，它的会话转达，原话记在它的 3ddf55e）：草稿和顺序答“确认，接着做 55、56（推荐）”，没选“先做第 52 项再合”“先不推进”；AJ、AL 随草稿一并确认。AK 答“要同一次提交的可直接改（推荐）”，没选“照旧一律发文字”：合并后一个会话可以直接改另一边子目录里要在同一次提交里一起改的文件，动手前先告诉对方的会话，其余照旧发文字；第 55 项把它写进根 AGENTS.md，改掉 2026-12-05 的“对方要的改动写成文字发给它的会话”。

#### Ferry 已答复 53：2026-12-18 这一轮

2026-12-18 这一轮（用户在对话里选择，规划第三次整理 a1b3bfa 之后）：

- 本轮任务：“第 56 项 Cargo 工作区（推荐）”“31+34 不等 56 先做”“29.3 格式库第三批”“R5 测试驱动换 Rust”，四项全选。第 56 项是根目录规划的项，由本会话做，开工前告诉 DazBlenderMCP 的会话。“31+34 不等 56 先做”是对第 37 项“根目录第 55、56 项做完之前第 31 项起暂停”的偏离（用户批准）：两项只改 DAZ Script，不碰 crate，和第 56 项碰不上；29.3 改 crate，照旧等第 56 项。R5 还没排进规划，范围和验收起草后经用户在对话里确认再排。
- 第 30 项：“确认三处，本轮跑验收 2（推荐）”：实现中多做的三处（Blender 扩展是否载入、事件 3077 也查扩展的 `_core.pyd`、脚本不在第一个内容目录时说明在哪）算进范围；验收 2 本轮在真实环境只读跑一次（会启动真实的 Blender 5.2、5.3 读配置，什么都不改），跑前和 DazBlenderMCP 的会话错开重任务。没选“确认三处，验收 2 以后再跑”“先逐条说明三处再定”。
- 候选清理：“都保留”，功能候选第 2–4、6–8 条原样留着。没选删第 2、3、4 条。
- 调研：开工前先在 GitHub、X、论坛查（同第 36、40、48 条的做法），结果补进 `docs/调研-2026-12.md` 第 19 节。

#### Ferry 已答复 54：第三轮调研之后

状态：部分被取代：Ferry 38（R5）变成第 68.3 项。`mcp-release` 配置仍有效（根 `AGENTS.md`）。

第三轮调研之后（2026-12-18，用户在对话里选择；调研第 19 节）：

- 根目录第 56 项的 release 配置：“默认 release + mcp-release（推荐）”：根清单的 release 保持默认（Ferry 的产物不变），另加继承它的 `mcp-release`，放 DazBlenderMCP 现在的 lto、`codegen-units = 1`、strip，它的发布构建改用这个；写进根目录规划第 56 项。没选“两边共用 mcp 的设置”。
- R5：“排在根目录 57 之后（推荐）”，分四批，排成第 38 项。没选“56 之后马上做 R5.1/R5.2”“本轮不排”。第 38 项的验收是按全局约定写的草稿，开工前再确认。
- 29.3：“挪到 29.4（推荐）”：`tools/fake_ifacialmocap.py` 和 `synth` 一起在 29.4 换，对第 29 项分批的偏离（用户批准）。没选“留在 29.3”。
- 第 34 项：“都不做（推荐）”：只做合并本身，不加检查 `require` 路径和导出名的 xtask，不改 `dbb_export.js` 对没有来源的公式报 “ERC type not supported” 的措辞。没选“只改警告措辞”“加 require 检查”“两样都做”。

#### Ferry 已答复 55：Ferry 34 收尾时

状态：部分被取代：Ferry 39 的先后被 Ferry 已答复 56 改掉。

第 34 项收尾时（2026-12-18，用户在对话里选择）：

- PNG 块遍历：“留给第 38 项（推荐）”：剩下的两份 Python（`light_fit.py`、`test_render_job.py`）不合并，第 38 项换成 Rust 时一起处理，是对第 34 项范围的偏离（用户批准）。没选“现在合并”。
- 第 31 项发现的再发同一形态键被拒：“加成新规划项，排在 29.3 后（推荐）”，排成第 39 项，做法和验收是草稿，开工前确认。没选“本轮在 56 之前先修”“只记为已知局限”。

#### Ferry 已答复 56：等第 56 项时

等根目录第 56 项时（2026-12-18，用户在对话里选择）：DazBlenderMCP 的会话要第 56 项等它的第 63 项提交后再动（约 2.5 小时），29.3 又排在 56 之后；用户选“确认草稿，先做 39”：第 39 项的做法和验收草稿确认，提前到 56 和 29.3 之前做（对第 55 条顺序的偏离，用户批准；第 39 项只改 DAZ Script，不碰 crate 和 Cargo 文件）。没选“不调换，等 56”。

#### Ferry 已答复 57：Ferry 39 的回归

第 39 项的回归（2026-12-18，用户在对话里选择）：“换成 link_g9（推荐）”：验收第 3 条的 9.2 换成 `tests/link_g9.py`（G9 往返时把 Blender 改过的形变送回 DAZ，经过 `loadMorph`），是对确认过的验收的偏离（用户批准）；9.2 的往返包只有姿势预设和滑块值，不经过形变载入。没选“两个都跑”“照原验收”。

## 已知局限

这里按功能列出各项做完时留下、现在仍成立的局限和没测过的情形，每条后面是写着原话和数字的归档文件。给用户看的那份在《参考》7.1 节（`docs/参考.md`，搜 `已知局限`），量到的平台行为在 `platform-facts.md`。归档里还有当时的局限后来已经解决的，以这里和规格为准。

**滑块、身材、表情**

- 身材滑块的三类偏差（骨骼末端、修正值、角度）都来自 Blender 约束的单精度，用户放宽了容差（Ferry 已答复 30–32）：`archive/ferry-21.md`
- 只重建随姿势变化的修正形变；没勾成滑块的表情和身材按发送时的值固定：`archive/ferry-6.md`、`archive/ferry-9.md`
- 静止时导出的包缺少被乘法因子压成 0 的组合修正在跟随物体上的投影（短裤 21 个对 23 个）：`archive/ferry-8.md`（8.2、8.3 的记录）
- 比例类形变不移动关节，要在 DAZ 里另做 Adjust Rigging to Shape：`archive/ferry-4.md`
- ARKit 名字的左右方向按 Apple 文档推定，眼球幅度按系数 1 对；没有真机录制核实：`archive/ferry-9.md`
- Genesis 8、3 的眼睛往一边最多 20°、上下 16°，有些控制项左右不分：`archive/plan-107.md`
- 面捕录制的头部轴向、横屏录制的偏航俯仰没有用真实文件核对；实时预览没有用真手机试：`archive/ferry-9.md`
- AI 拨滑块（`ai/sliders.py`）：Rigify 骨架和锁定的滑块只用生成的数据测过：`archive/plan-102.md`

**姿势、骨骼、Rigify**

- 相邻骨骼相对转到接近 180° 时，Blender 的双四元数蒙皮和 DAZ 不同（0.62 cm，37 个顶点）：`archive/ferry-10.md`
- 缩放了的骨骼和转动的相邻骨骼混合的区域有差（手腕 0.006 cm）：`archive/ferry-10.md`（10.1）
- 平移限位不导出；Rigify 控制器不加限位：`archive/ferry-17.md`（17.3）
- Rigify 的 IK 求解器从 IK 前的姿势起步：往静止弯曲的反方向弯时可能停在伸直处，用户接受（Ferry 已答复 42）：`archive/ferry-26.md`
- Genesis 8.1、8、3 加 Rigify 后，扭转时手脚离开控制器一点（以 DAZ 为准，已答复 BC）；上臂到正前、正后 90° 附近时肩部皮肤会很快翻过去：`archive/plan-106.md`
- 舌头：口型滑块缩放舌头的骨骼，Genesis 8、3 上最多差 0.07 cm：`archive/plan-105.md`
- 贴合物体自己的骨骼（Genesis 9 的舌头）不进姿势预设：`archive/ferry-4.md`、`archive/ferry-9.md`（9.2）
- 道具只沿一个轴缩放、方向又转过时是斜切的，Blender 的物体表示不了：`archive/plan-90.md`

**动画和动作**

- 灯光、材质、环境的动画不导出，发送时点名提醒（已答复 BF）；aniBlock 要先烘成关键帧：`archive/plan-116.md`、`archive/ferry-10.md`
- dForce 的结果是顶点缓存，只传形状，之后改姿势不跟着动：`archive/ferry-10.md`（10.3）
- 在 Blender 里给不是滑块的 DAZ 形变做的动画不带回；骨架物体没动时不写人物节点：`archive/ferry-10.md`（10.2）
- 套用动作没有用真实的 Mixamo 文件测过；拇指按静止姿势套；不做脚步锁定（草稿搁着），最差滑动 2.16 cm：`archive/ferry-27.md`、`archive/ferry-35.md`
- `apply_motion` 没测过 FBX 和 Rigify 骨架上的转移：`archive/mcp-51.md`
- 带动画导出后切回原帧，有关键帧的属性上没打关键帧的手动改动会被盖掉：`archive/mcp-5.md`（5d）

**衣服、头发、Geograft、HD**

- 衣服推出皮肤只推点：细分后落在两点之间的面仍可能碰到皮肤；带模拟结果的、碰撞对象没一起发送的不推：`archive/plan-85.md`
- 裙子在腿抬得很高时平滑推不出来，用户接受（Ferry 已答复 29）：`archive/ferry-20.md`
- Transfer Utility 之后肚脐附近差约 0.16 cm；投影模板只实测过人物本身和 G9 Dress Loose：`archive/ferry-8.md`（8.4）
- 没有存进内容库的衣服，或存的文件夹没有登记在 DAZ 里时，撤销后贴合的衣服留在场景里（用户接受）；存进内容库的可以撤销：`archive/ferry-8.md`、`archive/mcp-5.md`（5b）、`archive/plan-131.md`
- 外壳里 push 修正器做的描边不导出，只提示；HD 形状只核对过多级精度最高的一级：`archive/ferry-8.md`
- 烘焙只烘选中的角色网格，不烘 Geograft 和跟随物体；只写置换贴图，不写法线贴图：`archive/ferry-8.md`（8.3）
- 用户自己的形变放在分组 `/Morphs/DazBlenderBridge`、URI 又不是 `.dsf` 时，会被当成 Ropeway 送的：`archive/ferry-39.md`
- 送过的雕刻在 Blender 里撤销或改了键名再送，DAZ 里会多一个形变：`archive/plan-96.md`

**场景、道具、材质、灯光**

- 整个人物隐藏时，更新体形、追加带骨骼的衣服要先让它显示：`archive/plan-97.md`
- 实例自己的动画不送；手里拿东西的人物，实例的中心点和人物不同时东西的位置不精确：`archive/plan-98.md`
- 影片、图像序列、UDIM 贴图组不送（有提示）：`archive/plan-99.md`
- 更新材质按同名表面认；Blender 里改过的材质不动，要跟上 DAZ 得先删掉：`archive/plan-100.md`
- 没有存进内容库的道具，保存的 DAZ 场景里贴图指向交换包文件夹；几何节点生成的实例不送：`archive/plan-101.md`
- 材质是换算：Scatter & Transmit、高光、顶涂、凹凸都是近似；EEVEE 里被遮住的地方偏亮：`archive/ferry-5.md`、`archive/ferry-18.md`（Ferry 已答复 25）
- 灯光只从 DAZ 到 Blender；球形、圆柱形聚光按矩形近似，太阳低于 2° 没有校准：`archive/ferry-19.md`（Ferry 已答复 27）

**导出给 Unity、Unreal**

- 没有在 Unity、Unreal 里试过；ARKit 形态是直线位移；身材滑块让相邻骨骼缩放不同时，交界处最多差约 0.23 cm：`archive/plan-114.md`、`archive/plan-115.md`

**AI 助手**

- 没有可用显卡的电脑上后台截视口，Blender 自己可能崩溃，拦不住（SPEC B4 写明）：`archive/plan-逆7.md`
- 渲染可中止：GPU 和大场景下的停止延迟没量：`archive/mcp-46.md`
- 套错代的预设（Genesis 3 的表情套 Genesis 9）DAZ 不报错，工具照样回成功：`archive/mcp-4.md`（4a）
- 确认表单没有在 VS Code 里测过；别的会话发起的那一轮，桌面版会自动取消表单：`archive/plan-87.md`
- 心跳中断那次的原因没有查清，留了诊断开关 `ROPEWAY_PRESENCE_LOG`：`archive/mcp-50.md`

**和旧的 Python 版的差异（用户接受，Ferry 已答复 47）**

- PNG 像素相同、压缩字节不同；numpy 标量传进去回来是 Python 数；灯光记录里的 NaN、无穷大报 `ValueError`；格式不对时报的消息不同：`archive/ferry-29.md`（29.1，29.2 和 29.3 各有一段“和旧版的差异”）

**没测过的平台**

- Linux 的 `.abi3.so` 没在本机编过，CI 一次也没跑过（2026-12-30 起有公开的远端，Actions 关着）；Smart App Control 开着时没测：`archive/ferry-29.md`、`archive/ferry-28.md`

## 合并之前的历史（2026-12-25 从根 `AGENTS.md` 挪来）

- 2026-12-18 以前是两个仓库（合并提交 `32a4a8b`；挪动提交 `mcp\` 是 `03cf7a5`、`bridge\` 是 `b5167a7`），到 2026-12-23 是同一个仓库里的两个文件夹：`14999d4` 把文件挪到现在的位置，`14999d4^` 是最后一个两边都在的提交。两边的历史都没有改写（用户裁决 2026-12-17）：提交号没变过，合并之前的提交，根目录就是其中一个项目的文件。
- 一个文件跨挪动的历史：`git log --follow -- <路径>`，`git blame` 也会跟。不带 `--follow` 的 `git log -- <路径>` 停在挪动那一次；`Cargo.toml` 这类根目录的路径会把两个项目的旧提交混在一起，要给出提交：`git log <旧提交> -- <路径>`。
- `<rev>:<路径>` 从那个提交的根算起。在子目录里跑 `git archive <rev> <路径>` 则从当前目录算，所以在根目录跑；两个日期之间的提交写 `<提交>:mcp` 或 `<提交>:bridge`。
- 检出旧提交得到旧的布局：用 `git worktree add <仓库外的临时文件夹> <提交>` 看，看完 `git worktree remove`。
- 合并前的备份（`..\DazBlender-premerge\`：旧的 `.git`、bundle 和合并脚本）2026-12-18 进了回收站，里面没有独有的东西。mcp 的 `29c0a32`、`476af2a`、`a966f35` 从来不在它的 main 上：`29c0a32`（2026-12-08 改写之前的编号）的树等于 `7af401c`；`476af2a` 和 `a966f35`（放弃的 `release-0.2` 分支）在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211\release-0.2.bundle`。
- 更早的规则文件：`git show 36123b9:AGENTS.md`（还有 `:mcp/AGENTS.md`、`:bridge/AGENTS.md`；第 67 项之前）、`5ea3e41` 的同样三个路径（第 73 项之前）；每条规则去了哪里在本文件里搜。
