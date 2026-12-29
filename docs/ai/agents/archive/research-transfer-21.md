# 调研第三部分第 21 节：第五轮：重发改过的人物、dForce、衣服的网格平滑（2026-12-24）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

只读子代理查资料，主会话在 Blender 5.2.6、5.3.1（合成的人物）和一个隔离的 DAZ 6.26（Genesis 9）里各跑了一次探测；脚本和原始数据在 `work\audit-20261224\`（不提交）。

重发改过的人物，别人怎么做：

- Reallusion 的 [cc_blender_tools](https://raw.githubusercontent.com/soupday/cc_blender_tools/main/link.py) 功能最接近：问一句“人物已经在了，要换掉吗”，或者按名字只换选中的部分；不查用户改过什么。Diffeomorphic 没有就地更新，只有几个手工工具（按名字复制材质、把新体形做成形态键）。GoB 只在拓扑完全一样时就地写坐标，否则重建，[#527](https://github.com/JoseConseco/GoB/issues/527) 就是重建时丢了顶点组。
- 最清楚的是 Unreal 的三方比较：上次送来的、这次送来的、编辑器里现在的；[可以选](https://dev.epicgames.com/documentation/en-us/unreal-engine/python-api/class/ReimportStrategyFlags)“除了编辑器里改过的，都照新的来”。
- 结论：按稳定的身份认，不按名字；拓扑一样才就地改；把上次送来的存下来；绝不不声不响地替换。
- 需求是真的，但不多，多在 2020–2023 年：最常要留住的是材质和头发（[769636](https://www.daz3d.com/forums/discussion/769636/diffeomorphic-workflow)、[6055152](https://www.daz3d.com/forums/discussion/comment/6055152)、[BlenderArtists](https://blenderartists.org/t/daz-importer/684697?page=34)）。反面例子：Reallusion 的“发送动作”盖掉了用户在 Blender 里重做的动画（[17502](https://discussions.reallusion.com/t/morph-slider-animation-lost-in-blender/17502)）。

重发改过的人物，我们现在（实测，两个版本结果相同）：

- 整个重发从不更新，总是另造一整套（骨架、网格、材质、集合都带 `.001`），用户加的形态键、修改器、改过的材质都留在旧的那个上。之后再发姿势：体形没变时报“2 figures … fit: select the one …”，变了时只认新的。
- 在 Basis 上动一个被抽样的顶点（大约每 13 个里有 1 个），以后发姿势、补滑块、单独送衣服都会被拒，还误说是在 DAZ 里改过。要存一份“DAZ 上次送来的静止形状”才分得清。
- 读代码：重发会清空同一个包文件夹里的 `textures`，旧人物的合成贴图可能因此丢失；烘焙高模细节时读的参照也会换成新的。

跑 dForce：

- MictlanLabs/Daz3D-MCP（12-22 合并，没在真的 DAZ 里试过）和 bluemoonfoundry 的 daz-mcp-server 都加了模拟工具。用户在 X 上要的多是反方向：[把动画带进 DAZ 烘焙衣服](https://x.com/sizeking3d/status/1923441644415729838)。
- 论坛：准备阶段按“取消”没用，主阶段要等下一次中断才停（[702091](https://www.daz3d.com/forums/discussion/702091/why-does-dforce-simulation-ignore-the-cancel-button)、[379081](https://www.daz3d.com/forums/discussion/379081/cancel-dforce-simulation-calculation)）。dForce 按开始时的形状算边长，所以要从中性姿势开始（[7217181](https://www.daz3d.com/forums/discussion/comment/7217181)）。
- 实测（6.26，LVA 上衣，隔离实例；三次运行）：
  - `simulate()` 跑完才返回，返回 `DzError`：0 是成功，98 是没有能模拟的东西（236 毫秒，不弹窗，`simulationError` 带原因）。以前记的“立刻返回”不对，或者只在有窗口提示时才是那样。`simulationFinished(bool)` 会来。
  - 当前帧 5.7–15.7 秒（第一次慢），10 帧 7.4 秒，30 帧 11.5 秒，比 12-07 记的（53 秒、134 秒）快得多；衣服从摆好的姿势垂下来，最多移动 6.9 cm。
  - 运行时脚本里的定时器一次都不触发。准备阶段（约 5.7 秒）什么信号都没有；主阶段每帧发几次 `Scene.timeChanged`，脚本在里面能做事（数帧、报进度）。
  - 在那里调 `cancelProgress()` 没用：dForce 用的是后台进度（`progressIsActive()` 假，`backgroundProgressIsActive()` 真）。`cancelBackgroundProgress()` 也没用：两次都照样算完，返回 0。所以脚本停不了它，只剩用户自己按进度窗里的“取消”（没测）。
  - 模拟不进撤销：放在撤销块里，撤销后形状不变；`clearSimulation()` 才回到原样（差 0）。没有 dForce 的场景里调它，`-noPrompt` 下不弹窗。
  - `engine.simulate(nodes, [], settings)` 传一份普通对象的设置，三分多钟没回来，只好结束那个隔离实例：不用它，改设置走面板那份再放回。
  - 当前帧模拟完，把播放范围设成一帧再导出，现在的导出器就把垂下来的衣服当一帧的缓存带走，没有警告。
衣服的网格平滑：

- DAZ 的“基础形状匹配”用金字塔坐标，和碰撞修正交替做，Blender 没有一样的修改器。最接近的是缩裹（Shrinkwrap，最近表面点，“外侧”），只推进到身体里面的点；“表面外侧”会把整件衣服吸到身上，不能用。Diffeomorphic 不自动做，只给一个手动按钮（最近表面点、外侧、2 毫米）。
- 实测（G9 基础上衣和短裤，三个随机姿势，最大 ±45°；穿进身体超过 0.1 cm 的点数，和 DAZ 平滑后形状的平均距离）：

  | | 现在 | 缩裹 留 0 | 缩裹 留 0.05 cm | 缩裹 留 0.2 cm | 校正平滑 0.5×2 | 校正平滑加缩裹 0.1 |
  |---|---|---|---|---|---|---|
  | 上衣，姿势 3 | 49 点，0.0436 cm | 0，0.0424 | 0，0.0421 | 0，0.0439 | 55，0.034 | 0，0.0327 |
  | 短裤，姿势 3 | 61 点，0.0415 cm | 0，0.0395 | 0，0.0421 | 3，0.0614 | 48，0.0475 | 1，0.0528 |
  | 上衣，静止 | 0，0.0026 | 0，0.0025 | 0，0.0024 | 0，0.0043 | 0，0.0026 | 0，0.0026 |
  | 短裤，静止 | 2，0.0233 | 0，0.0222 | 0，0.0252 | 0，0.0431 | 2，0.0233 | 0，0.0302 |

  “现在”那一列的 49 和 61 与 2026-12-08 记的一样。结论：只加一个缩裹、留 0.05 cm，穿帮就没了，离 DAZ 的形状不比现在远；校正平滑对上衣好一点、对短裤差一点，不值得加。最大的差距（1.05 cm、1.38 cm）没有变小：它补的是碰撞，不是平滑。
