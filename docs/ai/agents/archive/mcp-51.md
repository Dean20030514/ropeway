# mcp 第 51 项：动画套用工具

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：Blender 工具 `apply_motion`：用 Ferry 的 `motion` 把 BVH、FBX 套到 Ferry 导入的人物上，一步撤销，可只 `preview`；Blender 预算 25,250、21,530（`e0af107`）。FBX、Rigify 控制骨架上的转移没实测。
- 规则（当时的 `protocol/SPEC.md`）：B22
- 验收记录：`blender-runs/item51-20261217-171707`、`daz-runs/item51-20261217-171931.json`

## 51. 动画套用工具（候选 a）

- 现状：Ferry 第 27 项（12-17，`bdf9f3d`）在 Blender 扩展的 `motion` 模块里做了：`load_motion(context, path)`（用 Blender 自带的导入器读 `.bvh`、`.fbx`，返回动作骨架和警告）、`match_bones(motion, figure)`（按名字认骨骼，返回认出的、没认出的）、`mapping_of`、
  `apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None, …)`（逐帧算、每帧一个线性关键帧，替换范围内原有的键，有 Ferry 的 Rigify 控制骨架时转到控制器上，返回报告）、`figure_of(obj)`、`MotionError`。还不在它 AGENTS.md 的公共接口表里。真实环境装的 Ferry 0.4.0 没有这个模块。
- 调研（第二十六节）：rust-blender-mcp-pro 的 `retarget`（`preview|check|bake`，源和目标都要已在场景里，目标已有动画、有约束、缩放不均时拒绝，`check` 报最大角度误差）；MifBlender 的 `retarget_action`（能自己读 FBX，失败时撤回新动作和姿势，误差超过 1° 警告）；djeada 的 `humanoid_retarget`（默认不覆盖已有动作）。DAZ 端 `DzBvhImporter` 总弹模态框（daz-mcp-server 因此拒收 `.bvh`），所以只在 Blender 端做，送回 DAZ 用现有的 `send_to_daz`（动画，第 5d 项）。论坛 12 月以来没找到经 AI 套动作的需求；Ferry 自己的调研里套 Mixamo 是需求最多的一条。
- 做法：
  - Blender 端加工具 `apply_motion`：`file`（`.bvh`/`.fbx` 的绝对路径）、`figure`（Ferry 导入的人物：骨架、它的网格或 Rigify 控制骨架都行，按 `figure_of` 认）、`in_place`、`frame_start`/`frame_end`、`bones`（可选，手动补的对应 `{动作骨骼: 人物骨骼}`）、`preview`（只读入、认骨骼，报认出和没认出的，不打关键帧）。
  - 一次撤销步：`load_motion` → `match_bones`（加上 `bones`）→ `apply_motion`；做完删掉读入的动作骨架和它的动作，失败时撤回关键帧和读入的东西。结果报帧范围、键数、认出/没认出/由公式驱动的骨骼、警告、用时、是否转到了 Rigify，带 `bridge_version`（同 `import_daz_package`）。
  - 人物在这个范围里原有的关键帧会被替换：工具标“可撤销”，说明里写明；原来有键时结果里报替换了多少。
  - 找不到 Ferry、或它没有 `motion` 模块时报清楚要哪个 Ferry（按模块探测，不按版本号）。
  - 先给 Ferry 的会话发文字：本项目要用的名字和结果的键，请它列进公共接口，改名前先告知。
  - 规格加规则（B 系列）；工具定义预算按待答问题 X。
- 验收：扩展单元测试（假的 Ferry `motion`：参数检查、找不到人物、没有 `motion` 模块、`preview` 不打键、失败时撤回并删掉动作骨架）和负向对照；隔离实测（Blender 5.2.6、5.3.1；Ferry 快照用含第 27 项的提交，导入前先 `cargo xtask pymodule` 编它的模块）：用 Ferry 测试生成的 Mixamo 命名 BVH 套到第 5a 项送来的 G9 上，键数、帧范围、认出的骨骼和直接调 Ferry 的结果相同，一次撤销全撤回；再 `send_to_daz` 回隔离 DAZ（第 5d 项的口径）。Rust 驱动。
- 代价：真实环境要 Ferry 装上含第 27 项的版本才能用（Ferry 的发布也暂停着，装不装由用户和 Ferry 的会话定）；FBX 没实测（没有 Mixamo 文件，测试只用生成的数据）；工具定义多约 1,000 字符；Ferry 快照要编 Rust 模块（重任务）。
- 完成（2026-12-17）：Blender 扩展加 `apply_motion`（`bridge.py`，规格 B22），`anim.py` 抽出 `points_of`/`put_points` 两个函数，`Undo` 和这次的 `Keys` 共用。Ferry 的会话把要用的名字和结果的键列进了它的公共接口（它的 `d5c8de4`、`1559cab`，后者是测试数据 `mixamo_skeleton`、`random_motion`、`bvh_text`）。
  - 实现上的调整：`bones` 写成 `[动作骨骼, 人物骨骼]` 对的列表，不是规划写的 `{动作骨骼: 人物骨骼}`。原因是服务器的参数检查只认 `additionalProperties: false`，查不了任意键的对象；对的列表也更短。人物骨骼写 `""` 表示不用这根。
  - 预算：按待答问题 X，Blender 的 tools/list 从 24,011 到 25,246 字符（+1,235；模型读到的 20,427 → 21,527），预算调到 25,250 和 21,530。
  - 扩展单元测试 `test_apply_motion` 用假的 Ferry `motion` 和 Blender 跑，覆盖：参数检查、找不到人物、没有 `motion` 模块或缺名字、`bones` 覆盖和拒绝、`preview` 不打键、读入和打键失败时撤回、成功时删掉读入的东西、恢复选择、一步撤销。
  - 负向对照：测试里两处，即不撤回关键帧、预览也打键；真改 `bridge.py` 再还原四处，即预览不撤回读入的东西、`bones` 不去掉被占的人物骨骼、成功时不恢复选择、预览判断写错。每处都变红。
  - Blender 实测：`work/blender-runs/item51-20261217-171707`，5.2.6 和 5.3.1 共 55 项全过。Ferry 是 `1559cab`，它的 `blender/` 和 `src/` 没有未提交的改动；它的 `_core.pyd` 已编好、载得进，所以没在它的工作区里跑 `cargo xtask pymodule`。
    - 用 Ferry 的 synth 生成 52 个关节、24 帧的 Mixamo 命名 BVH，套到第 5a 项送来的 G9 上：认出 52 根骨骼，24 帧，3816 个键，和同一场景里直接调 Ferry 的结果相同。比较的是各动作关键帧的摘要、时间轴、姿势、旋转模式和数据块数。
    - 人物原有的髋部键，范围内的被替换，`replaced_keys` 报 3；第 200 帧的键留着；时间轴改成第 1–24 帧，并在 `scene_changes` 里报出。读入的骨架和动作删掉了，选择恢复，一次撤销全部撤回。
    - 拒绝的 13 种情况都不改场景、不加撤销步。
    - 让 Ferry 的 Rigify 那一步在关键帧写完之后失败：关键帧、时间轴、选择都撤回。负向对照是让 `Keys.restore` 什么都不做，这时关键帧留着被改的样子。
    - `export_to_daz` 带动画：1380 个通道，每帧都有值，和 Ferry 的 `plan_export` 相同，它的校验程序（`--strict`）通过。
  - DAZ 实测：按第 5d 项的口径分两步，Blender 端 `export_to_daz`，DAZ 端 `load_from_blender`。`work/daz-runs/item51-20261217-171931.json` 17 项全过：30 fps，第 1–24 帧，抽查的 5 帧上 DAZ 显示的值和预设相同，没有被挡住的通道；一次撤销把关键帧和时间轴都撤回。实例 `McItem51` 的文件夹和注册表键已删。
  - 第一轮实测（`item51-20261217-171533`、`item51-20261217-171818.json`）有 4 项和 2 项没过，都是驱动自己的判断写错了：服务器参数检查的拒绝码是“参数不对”；清单里的 `fps` 写成 30.0。改完重跑就过了。
  - 没测的：FBX，因为没有 Mixamo 下载的文件；Rigify 控制骨架上的转移。真实环境装的 Ferry 0.4.0 没有 `motion` 模块，在那里调用会报要装带它的 Ferry。
