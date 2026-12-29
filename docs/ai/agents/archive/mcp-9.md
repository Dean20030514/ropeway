# mcp 第 9 项：常用工具第二批

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：第二批：`set_world`/`set_environment`、`export_file`、`save_file`/`save_scene`、`delete_objects`/`delete_nodes`；覆盖和删除走预览加一次性令牌。
- 规则（当时的 `protocol/SPEC.md`）：S16、B15–B18、D13–D16
- 验收记录：`blender-runs/item9a-20261207-072357`、`daz-runs/item9b-20261207-082326.json`

## 9. 常用工具第二批（2026-12-07 加，已确认）

- 来由：第 4 项两次把世界和 HDRI、导出、破坏性工具（保存、删除）留到“下一批”，用户 2026-12-07 选了做第二批。调研见 `docs/调研-2026-12.md` 第十八节。用户选择四组工具全做（“已答复”2026-12-07）。
- 世界和 HDRI：
  - Blender `set_world`：
    - 设纯色或 HDRI。HDRI 给绝对路径，或 Blender 自带的 8 张 studio light 之一的名字。可设强度、绕竖轴的旋转、对相机是否可见。
    - 世界是自定义节点、几个场景共用或链接来的时，不改它，另建一个新世界，旧的加假用户留着，结果里说明。
    - 一步撤销。
  - DAZ `set_environment`：
    - 设 Iray 环境：模式（按序号）、HDRI 文件、强度、穹顶旋转、是否画出穹顶。
    - 文件不存在时拒绝：`setMap` 遇到不存在的文件会弹模态框。
    - 场景里还没有环境设置的节点时新建一个；能不能新建要实测。
    - 一步撤销。
- 导出 `export_file`（两边都有）：
  - Blender：FBX、glTF/GLB、OBJ、USD。默认导出选中的物体，也可以指定。`options` 按导出器自己的 RNA 属性校验，路径类的选项拒绝。
  - DAZ：FBX、OBJ。默认导出选中的节点。一律静默导出（`RunSilent`），选项按 `getDefaultOptions` 列出的名字校验。
  - 目标文件或会连带写出的文件（`.mtl`、`.bin`、贴图）已存在时拒绝，要覆盖得给 `replace`，并走下面的确认。
  - 结果列出写下的每个文件。场景不变，临时改的选择恢复原样。
- 保存（Blender `save_file`、DAZ `save_scene`）：存到新文件时直接存，覆盖已有文件（包括当前打开的那个）时走确认（用户选择“新文件直存，覆盖要确认”）。DAZ 的 `saveScene(路径)` 等于“另存为”，场景以后就存到新位置；File > Save 的缩略图提示会卡住保存，要实测避开。
- 删除（Blender `delete_objects`、DAZ `delete_nodes`）：
  - 先预览会一起删掉的东西：子物体、穿在人物上的衣物、只被它用到的数据。
  - 按不可撤销对待，一律走确认。原因：DAZ 的移除可能撤销不了，Blender 5.2.5、5.3.0 在重新打开的文件里撤销删除有已知缺陷（#167406）。结果里提醒先保存。
  - DAZ 先实测 `DzDeleteAction` 放在 `beginHold` 里能否撤销，能的话照样走确认，但结果里写明能撤销。
- 确认（用户选择“预览 + 一次性令牌”）：
  - 会覆盖文件或删除东西的调用分两步。不带 `confirm` 时只预览，列出会删掉、会覆盖什么，并返回一次性令牌；带上 `confirm: "<令牌>"` 再调一次才执行。
  - 令牌绑定这次的参数和实例，5 分钟内有效，只能用一次。执行前再核对预览之后场景和目标文件没变。原因：Codex 可能让多个对话共用一个服务器进程。
  - 这些工具标 `destructiveHint: true`，另加 Claude Code 的 `_meta["anthropic/requiresUserInteraction"]: true`，在 auto、bypass 模式下也会问用户。
  - 不做 elicitation：好几个客户端不显示就拒绝，还要为两代协议写两套。
  - 规则写进 `protocol/SPEC.md`，每条有测试。
- 拆分：9a Blender、9b DAZ，各自实测验收；先做 9a（用户选择“确认，先做 Blender”）。
- 工具说明：第二批加完后，每个服务器的 `tools/list` 仍守第 8 项定的上限，初定 DAZ ≤ 18,000、Blender ≤ 19,000 字符，即比瘦身前还短。
- 验收：
  - 每个新工具经 MCP 调用的结果和 DAZ、Blender 里直接读的一致。改场景的工具撤销一步回到原状；删除按预览和确认的规则测，DAZ 能撤销的也测撤销。
  - 负向对照，以下情况都不执行：不带令牌、令牌过期、令牌已用过、参数改了、预览之后场景或目标文件变了、目标文件已存在又没给 `replace`。每条守护拿掉后对应的测试变红。
  - 以下情况给出清楚的报错：HDRI 文件不存在、世界是共用的、导出选项不认识。DAZ 不弹模态框、不卡住。
  - Blender 5.2、5.3 和独立 DAZ 实例里各实测一遍，不碰用户的配置和正在运行的 DAZ、Blender。
  - DAZ 的验收要装新编的插件：每次装之前在对话里征得同意，用户点 UAC。
- 进度（2026-12-07）：
  - 9a（Blender）完成：`set_world`、`export_file`、`save_file`、`delete_objects`，规则 `protocol/SPEC.md` S16、B15 到 B18。实测 `python -I tests/blender/accept_item9a.py`（`work/blender-runs/item9a-20261207-072357`）117 项全过：Blender 5.2.5、5.3.0 有窗口，5.3.0 无窗口；用户的 Blender 配置和 `quit.blend` 没动。
  - 负向对照：服务器的 5 道守护（参数、只用一次、过期、实例、把指纹交给程序）逐个拿掉后 `test_server.py` 的 `test_confirmation` 变红。Blender 端在仓库副本里改代码跑 5.3：去掉“先预览”和“覆盖要 replace”后 17 项变红，去掉指纹核对后 3 项“预览之后有变动”的检查变红。令牌过期只在单元测试里测，实测要等 5 分钟。
  - 工具说明：Blender `tools/list` 18,997 字符（上限 19,000），DAZ 14,032 没变。为了压进上限，Blender 各工具里重复的“按名字找物体”说明改在服务器的 `instructions` 里说一次。
  - 和规划写法的出入（实现细节，不改范围）：`visible_to_camera` 只对 Cycles 有效，实测 EEVEE 不认，工具说明和 SPEC 里写明；`export_file`、`save_file` 存新文件时不用令牌，但带 Claude Code 的 `requiresUserInteraction`，Claude Code 每次都会问用户。
  - 9b（DAZ）完成：`set_environment`、`export_file`、`save_scene`、`delete_nodes`，规则 `protocol/SPEC.md` D13 到 D16，S9、S16 加上 DAZ 的三个确认工具。先在隔离 DAZ 里跑了两次探针（`work/daz-runs/20261207-073459-Probe9b`、`20261207-073840-Probe9c`），把规划里“要实测”的几处定下来：新场景在第一次 Iray 渲染前没有环境节点，`new DzEnvironmentNode()` 加进场景能在撤销步里新建；
    环境贴图是带贴图的浮点属性，只能用 `setMap`；`Scene.removeNode` 放在撤销步里能一步撤回人物、骨骼和贴合的衣物；`saveScene(路径)` 不弹框。实测 `python -I tests/daz/accept_item9b.py`（`work/daz-runs/item9b-20261207-082326.json`，开着 DAZ 的提示框）38 项全过；用户真实配置里的 `RecentFiles.txt` 被保存改动后由驱动脚本还原，其余没动。安装新编的 DLL 经用户在对话里同意（2026-12-07），原来的 0.1.0 发布版 DLL 备份在 `work/dll-backup`。
  - 负向对照：DAZ 脚本的 14 道守护（指纹核对、先预览、删除和覆盖保存要预览、覆盖要 replace、`RunSilent`、贴图文件夹、恢复选择、内容目录、HDRI 不存在、新建环境节点、嵌套目标、贴合关系、骨骼）逐个拿掉后对应的单元测试变红。
  - 工具说明：DAZ `tools/list` 17,065 字符（上限 18,000），Blender 18,997 没变。
  - 和规划写法的出入（实现细节，不改范围）：删除用 `Scene.removeNode` 而不是 `DzDeleteAction`（两者实测都能撤销，前者不依赖界面动作）；结果里写明一步撤销能恢复，仍一律走确认。DAZ 导出强制关掉贴图文件夹和 Maya 脚本，只写目标文件和 OBJ 的 `.mtl`；文本类选项只收三个轴向。`save_scene` 不拒绝内容目录（用户本来就把场景存在那里），`export_file` 拒绝。
