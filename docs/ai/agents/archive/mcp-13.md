# mcp 第 13 项：动画关键帧工具

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：两边的 `set_keyframes`；`get_node_details`、`get_object_details` 报键数和首末帧。
- 规则（当时的 `protocol/SPEC.md`）：D17、B19
- 验收记录：`blender-runs/item13-20261207-103902`、`daz-runs/item13-20261207-105208.json`

## 13. 动画关键帧工具（已确认，2026-12-07 完成）

- 现状：
  - 动画只能经 DazBlenderBridge 往返，或者开原始脚本自己写。
  - DAZ 的 `set_properties` 在有动画的场景里会在当前帧打键，和在界面里拖滑块一样，但说明里没写。
- 工具：两边各加一个 `set_keyframes`。
  - DAZ：
    - `keys`：节点、属性内部名、帧、值。节点和属性按 `set_properties` 的规则找，值夹到限位。
    - `remove`：节点、属性、帧范围（含两端）。
    - `interpolation`：linear、constant、tcb，不给时用场景的默认值。
    - `timeline`：帧率、动画范围、播放范围、当前帧。按 Bridge 的顺序设：先放宽，再收窄。
  - Blender：
    - `keys`：物体、RNA 路径、帧、值。路径规则同 `set_properties`，包括骨骼 `pose.bones["x"]` 和形态键 `data.shape_keys.key_blocks["x"].value`。
    - `remove`、`interpolation`（bezier、linear、constant）。
    - `timeline`：帧率、起止帧、当前帧，按不会互相推的顺序设。
  - 两边共同的规则：
    - 先全部校验，有一项错就什么都不改。
    - 一次调用是一步撤销；失败时不留下新建的动作或键。
    - 返回每个键改前、改后的值，以及时间轴的改动。
  - 读：DAZ 的 `get_node_details` 给有键的属性加上键数和首末帧。Blender 的 `get_object_details` 已经列出动画，缺键数和首末帧就补上。
  - DAZ `set_properties` 在有动画时打键的行为写进说明和 SPEC，行为本身不改。
- 验收：
  - DAZ 独立实例，用 G9：
    - 在几帧上给骨骼旋转、位移和一个形变打键，逐帧读出的值和给的一致。
    - 删键、改时间轴之后，撤销一步完全复原。旧的播放范围比新范围宽时，撤销后也要复原。
    - 有一项错时什么都不改。
  - Blender 5.2、5.3（临时配置）：
    - 物体变换、骨骼旋转（欧拉和四元数两种）、形态键各打键，读出的值一致。
    - 撤销一步复原，包括新建的动作。有一项错时不留下空动作。
    - 后台模式也能用。
  - 本地测试覆盖参数检查和拒绝路径，并有负向对照。
- 代价：DAZ 插件要重编并安装（要你同意，你点 UAC），Blender 扩展也要改。
- 进展（2026-12-07，完成）：
  - 实现：规则 D17、B19（`protocol/SPEC.md`），D3、D8、B3 补了键数和首末帧。几处实现细节和上面的写法不同：
    - `remove` 不单列，放进 `keys` 的每一项里（同一项先删后打），为了守住说明的总长预算。
    - DAZ 不给 `interpolation` 时是 DAZ 自己的默认 TCB（上面写“场景的默认值”，DAZ 没有场景级的设置）。
    - DAZ 的节点写法说明（`#<id>`、路径、名字或标签）从每个工具的说明挪进 DAZ 服务器的 instructions，和 Blender 的物体写法说明一样只写一次，也是为了预算。
    - Blender 的 `set_keyframes` 除物体模式外也允许姿态模式（给骨骼打键时常在姿态模式）。
  - 预算：加工具后 Blender 的 `tools/list` 是 22,216 字符，超了 22,000。用户在对话里选“压缩说明，守住 22,000”：只改了几个说明的措辞，没删参数和安全提示，现在 DAZ 19,364、Blender 21,994。
  - 本地：`tests/test_daz_tools.py` 新增三项（打键、时间轴、先全部校验），`tests/test_blender_ext.py` 核对 Blender 端的插值和上限与目录一致；DAZ 端七处负向对照都变红。
  - DAZ 插件重编（SHA-256 `e8214090…`），用户在对话里同意后装进插件文件夹，用户点了 UAC，装好的和编出的逐字节相同。
  - Blender 5.2.5、5.3.0 和 5.3.0 后台模式（`tests/blender/accept_item13.py`，记录 `work/blender-runs/item13-20261207-103902`）42 项全过：
    - 物体位置和 hide_render、骨骼四元数和欧拉的一项、形态键、相机焦距各自落在自己数据块的动作和槽上；焦距 0.5 按限位变成 1，结果里带 `requested`。
    - 删键、删光形态键的键（F 曲线一起删，动作留着）、各自一步撤销复原；第一次调用撤销一步后没有动作、没有键，时间轴和值复原，当前帧也回到 1。
    - 中途失败（第三项的枚举值 Blender 不认，前两项和时间轴已经改了）全部还原，不留撤销步骤；各种错误参数都被拒绝，什么都不变。
    - 姿态模式能打键，不给插值时是 Bezier；编辑模式被拒绝。后台模式能打键和设时间轴。
  - DAZ 独立实例 McItem13（`tests/daz/accept_item13.py`，记录 `work/daz-runs/item13-20261207-105208.json`）30 项全过：
    - 24 fps、0–12 帧、当前帧 12；XTranslate、l_forearm YRotate（-200 夹到限位 -135）、面部控制项 `facs_ctrl_MouthSmileWiden` 的键和 DAZ 自己读到的一致，新键是 linear；只在第 6 帧打键的控制项在第 0 帧留下旧值的键（TCB）。
    - `get_node_details` 列出键数和首末帧；第 12 帧上 `set_properties` 会打键（`keyed_frame` 12），撤销一步复原。
    - 删键、删光键各自一步撤销复原；删光键后 DAZ 一个键都不剩（`getNumKeys()` 0），值为 0，stub 已照此改。
    - 撤销第一次调用：时间轴（30 fps、0–30 帧、当前帧 0）和所有键都复原；有一项错时什么都不变，不留撤销步骤。
    - 第一次跑失败过一次：验收脚本挑了 modifier 上的形变值属性，它们的内部名都叫 `Value`（1208 个重名，只能按标签找），改成挑人物身上有唯一内部名的控制项后重跑通过。实例用完已删，真实配置未变。
