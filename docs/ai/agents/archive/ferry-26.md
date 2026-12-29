# Ferry 第 26 项：Rigify IK 偏差的根因、重复审计

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-17）：26.1（adef5b1）根因是 `_align_ik` 先设第一个 IK 控制器，改成先放主控制器，G9 基线的 IK 从 3.03 cm 降到 0.0136 cm；26.2（6a4d0a5、94b380c、e28654d）合并重复的测试和产品辅助函数，测试数不变，+500/−679 行。偏离和已知局限见“已答复”第 41、42 条。

## 26. 精修：Rigify IK 偏差的根因、重复审计

- 26.1 原候选第 13 条：查 10.4 的转换在随机 IK 动画上差约 3 cm 的根因。基线：`tests/blender/apply_shape_g9.py`（G9 `pkg-v1`，随机 Rigify 动画烘到 DAZ 骨骼、重建、转回）在 IK 状态下 l_upperarm 第 6 帧关节差 3.03 cm，FK 0.0027 cm；10.4 实测用的 DAZ 原生动画在 IK 下 ≤ 0.01 cm；没修过（“已答复”第 35 条）。
  先用合成人物（`test_shape_rigify_synth.py` 那种）在无头 Blender 里复现，再按调研列出的机制逐个对照（第 16 节）。查到后能修就修，修不了记为已知局限，写明数字和原因。修了的验收：随机 IK 动画下 IK 状态的关节与 DAZ 骨骼 ≤ 0.01 cm（10.4 实测 DAZ 原生动画的口径），做不到的部分写明原因；撤掉修复时变红；10.4、21.2b 的合成验收照旧通过。
- 26.1 根因已查清并修好（2026-12-17）：`_align_ik` 先设第一个 IK 控制器、后放主控制器，第一个控制器从前面帧的关键帧留下的目标位置起步；改成先放主控制器。新验收 `tests/blender/test_rigify_ik_synth.py` 在 5.2.6、5.3.1 通过，撤掉修复时变红；G9 基线的 IK 从 3.03 cm 降到 0.0136 cm（弯曲的肢体 0.0043 cm）。数字、已知局限和试过没保留的做法在 `history.md`。10.4 的 G9 验收（重新导出 10.1 的动画）照旧通过。21.2 的 `rigify_ik_fk` 改按 26.1 的限值判（2026-12-17 偏离，用户批准，见“已答复”第 41 条）。往静止弯曲反方向弯的肢体可能卡在伸直处，用户选择接受，记为已知局限（“已答复”第 42 条）。26.1 完成。
- 26.2 原候选第 11 条：第 17–21 项新加的代码和测试做一次重复审计（13.2 之后测试约 3.9 万行；2026-12-16 是 4.0 万行：Python 2.64 万，其中在 Blender 里跑的 1.61 万，DAZ Script 1.39 万）：重复的辅助函数（载入 G9 包、顶点和骨骼比对、随机身材和姿势、找 run 目录）、死代码、只用一次的抽象，合并进现有的共享模块（`tests/_support.py`、`tests/blender/_ext.py` 等）。不改行为：`check` 和受影响的合成测试在 5.2、5.3 照旧通过，测试数不减（合并掉的写明）；行数变化写进记录；只改到实机验收脚本的共用部分时跑它们的合成部分，实机部分写明没重跑。
- 26.2 已完成（2026-12-17）。
  - 改动：
    - Rigify 的测量、体型人物的随机身材和姿势、`.f32` 写出、穿插比例、JSON 读取和 `carried` 都合并进共享模块：`tests/blender/_checks.py`、`tests/_support.py`、`synth.py`。
    - 产品代码里相机和灯光的挂父对象、聚光灯衰减节点、动画曲线查找合并，行为不变。
    - 删掉了 `sliders.shape_ids` 等死代码。
  - 结果：测试数不变，合计 +500/−679 行。`check` 和受影响的 15 个合成测试在 5.2.6、5.3.1 通过；21.2、10.4 的 Blender 一侧在实机数据上重跑，结果和合并前逐项相同。
  - 没合并的：会改行为的几处，和只能在 DAZ 里验证的 DAZ Script 重复。清单和原因见 `history.md`。
  - 另外发现：10.1 的 `check_anim_g9.py` 从 18.2 起 `static_as_before` 一项失败（8 位颜色换算改了），原来就有，不属于本项。同日用户同意另行修好：这项也放过 18.2 改过的颜色，并加了负向对照，见 `history.md`。

## 26.1 Rigify IK 偏差的根因：完成记录（范围和验收在下文“规划项原文（第 25–29 项的总说明，第 26–28 项）”）

- 2026-12-17。复现：合成人物（`synth.person_shape_package`）照 `apply_shape_g9.py` 的办法做随机 Rigify 动画（每个控制器 ±15°、`_ik` 控制器 ±5 cm、IK/FK 随机）、烘到 DAZ 骨骼、重建、转回，`tests/blender/probe_rigify_ik.py` 逐帧逐肢体记录。Blender 5.2.6 与 5.3.1 的数字逐项相同。
- 根因：`_align_ik` 先按 FK 第一根骨骼设链的第一个控制器（`upper_arm_ik`、`thigh_ik`），再放主控制器。第一个控制器挂在 `MCH-*_ik_swing` 下，后者朝向链的目标，所以它从前面那些帧的关键帧留下的目标位置起步：三个种子的关节在 IK 下差 1.8、9.8、6.3 cm，同一段动画转第二次，肘部和第一次差 9.8 cm。第 16 节列的六种机制（插值、离开铰链、拉伸、伸直、ORG 链轴、Rigify 的容差）都不是主因。修复：先放主控制器，再设第一个控制器（`rigify_rig.py` 8 行）。
- 验收：`tests/blender/test_rigify_ik_synth.py`（新，三个种子：20261212、3000、1，幅度 15°）在 5.2.6、5.3.1 通过：FK 0.00014 cm；IK 下弯 0.5° 以上的肢体最多 0.0039 cm（≤ 0.01）；更直的肢体最多 0.099 cm（膝盖弯 0.02°，限 0.2）；同一段动画转两次相差最多 0.001 cm（限 0.01）；负向对照：不对齐 IK 控制器时差 83 cm。在修复前的代码上测试变红（关节差 1.8、9.8、6.3 cm，第二次转换差 9.8 cm）。扫描（`probe_rigify_ik.py`，幅度 15° 的 20 个种子共 120 帧）：弯曲的肢体都 ≤ 0.01 cm，接近伸直的最多 0.08 cm（弯 0.06°）。
- G9（`apply_shape_g9.py` 的基线，`pkg-v1`，`work/daz-runs/20261211-113019-Shape212`）：IK 关节从 3.03 cm 降到 0.0136 cm（r_shin 第 4 帧，弯 0.287°）；弯曲的肢体最多 0.0043 cm（l_arm 第 1 帧，弯 91.6°）；FK 0.00011 cm。
  `apply_shape_g9.py` 在 5.2.6、5.3.1 都只差 `rigify_ik_fk` 一项：它要求应用体型后的 IK 误差与基线之差 ≤ 0.02 cm（21.2，“已答复”第 35 条，当时两边都是约 3 cm 的同一个偏差），现在应用后 0.0538 cm、基线 0.0136 cm，都在接近伸直的 r_shin 第 4 帧，差 0.040 cm；按弯曲分开记录：弯曲的肢体应用前 0.0043、后 0.0059 cm，接近伸直的 0.0136、0.0538 cm。
  2026-12-17 偏离，用户批准（“已答复”第 41 条）：这项改为应用后和基线都按 26.1 的限值判（弯曲的 ≤ 0.01 cm，更直的 ≤ 0.2 cm），在 5.2.6、5.3.1 的 15 项都通过；负向对照：修复前的代码在新判定下失败（基线弯曲的肢体 2.05 cm，应用后 3.04 cm；旧判定下两边之差 0.01 cm，反而通过）。DAZ 一侧的回传检查（`shape_g9.dsa` mode "back"、`check_apply_g9.py`）读的是这个脚本里与 Rigify 无关的部分，没有重跑。
- 10.4（重新导出 10.1 的 G9 动画，独立实例 `BxAnim`，`work/daz-runs/20261217-072034-Anim`；`check_rigify_anim_g9.py`）在 5.2.6、5.3.1 的 12 项都通过，与原记录一致：FK 0.00049 cm，IK 下关节 0.0042 cm（左膝第 87 帧；原记录 0.0042 cm，第 89 帧），IK 下全部点 52 cm（大小腿的自转，只记录；原记录 83 cm），三个负向对照 4.2 cm 以上。21.2b、手、姿势更新、衣物附着、体型应用、体型预设、体型滑块的合成测试照旧通过。
- 已知局限（写进 `platform-facts.md` “Rigify and Daz animation”）：Blender 的旧 IK 求解器从 IK 前的姿势起步。链接近伸直时停在近处（弯 0.02° 的膝盖 0.099 cm）；姿势往骨架静止弯曲的反方向弯时可能停在伸直处：幅度 45° 的 10 个种子 60 帧里有 1 帧（种子 1500 第 1 帧，肘弯 61°，差 15.3 cm），另有 1 帧是源动画自己的 IK 没收敛（种子 3500 第 4 帧，3.9 cm），幅度 15° 的 120 帧里没有。
  试过、没保留的：给下段 `MCH-*_ik` 骨骼固定预弯 5°、15°、30°（30° 时 180 帧里没有这种帧，但源动画也是在预弯的骨架上做的，IK 下静止姿势偏 0.005 cm，且改变所有骨架；15° 留下一帧 3.3 cm）；按 FK 的弯向预判预弯方向（更差，最多 9.7 cm）；一轮没有进展时把第一个控制器转半圈（没有帮助）；每轮把第一个控制器挪回关节窝、`CONSTANT` 改 0、按通道原样恢复最好的一轮（在先放主控制器之后没有可测的作用，撤回）。2026-12-17 用户选择接受，记为局限，不再处理（“已答复”第 42 条）。

## 26.2 重复审计：完成记录（范围和验收在下文“规划项原文（第 25–29 项的总说明，第 26–28 项）”）

- 2026-12-17。范围：第 17–21 项的提交（758cf5e..3b78ceb）和 26.1 新加的测试。三个只读子代理分别查在 Blender 里跑的测试、DAZ 一侧的测试和产品代码，逐条核对后再合并。
- 合并进共享模块的：
  - `tests/blender/_checks.py`：
    - Rigify 的测量函数，原来在 `test_shape_rigify_synth.py`、`apply_shape_g9.py`、`test_rigify_ik_synth.py`、`probe_rigify_ik.py` 里各写一份：`RIGIFY_LIMBS`、`STRAIGHT_DEG`、两个 IK 限值、`armature_op`、`key_random_rigify`、`switch_all`、`OwnPose`、`deform_matrices`、`deform_error`、`converted_error`、`frames_state`、`kept_error`、`rigify_limb_of`、`ik_joints_by_bend`、`judged_by_bend`。
    - 给体型人物设滑块、摆姿势的 `put_shape_pose`（两个体型合成测试）。
    - `write_f32`（3 处）、`blend_size`（2 处，参数改成整条路径）。
    - `inside_share` 和 `displacement`（`check_clothing_g9.py`、`check_smoothing_probe.py`）。
    - 共享版把弯曲度先取整到 0.001° 再分组，和 `test_rigify_ik_synth.py` 原来的写法一样；`apply_shape_g9.py` 原来不取整，只有弯在 [0.4995°, 0.5°) 的肢体会分到不同的组，G9 和合成测试里都没有这样的帧。
  - `src/dbb_format/synth.py`：`random_shape`、`random_shape_pose`（两个体型合成测试各有一份，取随机数的顺序不变）。
  - `tests/_support.py`：`load_json`（7 个检查脚本）和 `carried`（3 个）。`tests/blender/_ext.py` 把 `tests/` 加到路径末尾；DAZ 一侧的两个检查改为由 `_support` 设置 `src/`。
  - `tests/daz/make_light_job.py`：原有两份 `add`、两份 `ph`、三份穹顶镜头循环，各合并成一份。四种模式（默认、`--followup`、`--accept`、`--only`）改前改后生成的 `job.json` 和其余文件逐字节相同。
  - 产品代码，行为不变：
    - 相机和灯光共用挂父对象和报告条目的函数（`cameras.place`、`cameras.parent_entry`）。
    - 两种聚光灯共用衰减节点（`lighting._spot_falloff`，节点和创建顺序不变），找 Emission 节点的三处共用 `_emission`。
    - `rigify_rig._curves` 改用 `_channelbag`，`shapes._scale_curves` 改用 `rigify_rig._curves`。
    - `camera._C` 改用 `axes._C`。
- 删掉的死代码：
  - `sliders.shape_ids`：全仓库没有引用，DazBlenderMCP 也没有。
  - `lighting._math` 的 `b=None` 分支。
  - `test_camera_export_synth.py` 没用到的 `Matrix` 导入和 `files`。同文件没用到的 `pts` 保留了调用：它取 90 个随机数，后面取到的随机数靠它才不变。
  - `apply_shape_g9.py` 的 `skels`，`check_shape_g9.py` 里会被覆盖的 `pose2 = None`。
  - `camera_compare.dsa` 里没人读的 `tm`（调用本身留着）。
- 有意没合并的：
  - 合并后行为会变：
    - `lights.euler_xyz` 和 `rotation.channels_from_matrix`：万向锁附近换算结果不同。
    - 相机打关键帧和 `animation.key_objects`：相机按通道跳过不动的值，物体是整个跳过。
    - 体型滑块的几处统计：缺省值一处是 0，一处是 `s["value"]`。
    - `camera._inverse` 和 `pose.mat_inverse`：奇异矩阵报的错不同。
    - 几份图像读取和 Cycles 设置：翻转、精度、亮度还是 RGB、色彩空间、GPU 各不相同。
    - 随机生成 DAZ 相机：取随机数的顺序不同。
    - `check_sliders_g9.py` 的随机姿势：合并后测试组合会变。
  - 只能在 DAZ 里验证的：
    - 产品代码：`dbb_export.js` 里相机和灯光的父对象、动画采样，`dbb_import.js` 的几个设置函数，`Send to Blender.dsa` 的 `shapesOn`。
    - DAZ 一侧的测试：
      - `render_compare.dsa` 和 `iray_lib.js`：`iray_lib.js` 写明前者自己留一份，但没写原因。
      - G9 记录函数：可以合并成 `tests/daz/g9_lib.js`。
      - 三份 `waitFor`，三份 PNG 块遍历。
      - `sliders_g9.dsa` 自己写的 readJob、stepper、finish。
      - `link_camera.py` 和 `link_g9.py` 的实机运行器。
    - 合并这些都要在独立实例里重跑对应脚本（有的要 Iray 渲染），留到以后。
  - 这次没动的小重复：
    - `__init__.py` 里两个导出操作的帧范围；
    - `rigify_rig.check_rebuild`/`rebuild` 和 `check`/`add_rigify` 重复的步骤；
    - `importer` 和 `shapes` 里几处 5–8 行的重复。
- 行数（相对 1cb52fe）：

  | 部分 | 改动前 | 改动后 | 变化 |
  |---|---|---|---|
  | 在 Blender 里跑的测试 | 16599 | 16441 | −158 |
  | DAZ 一侧的 Python | 3765 | 3741 | −24 |
  | DAZ Script 测试 | 13910 | 13909 | −1 |
  | `tests/` 顶层（`_support.py`） | — | — | +14 |
  | `blender/dbb_bridge` | 8453 | 8435 | −18 |
  | `src/dbb_format`（`synth.py` 的两个随机函数） | 7759 | 7767 | +8 |

  合计 +500 / −679 行。测试数不变：cargo 27+4+2+35+0，unittest 350（三个 Python）；没有删掉或合并掉测试。
- 验证：
  - `cargo xtask check` exit 0（cargo 27+4+2+35+0，unittest 350×3）。
  - 受影响的 15 个合成测试在 5.2.6、5.3.1 都通过：相机、相机导出、灯光、导入、21.2b、26.1 的 IK、Rigify 附着、手、姿势更新、滑块更新、体型应用、体型滑块、体型预设、动画、面捕。26.1 的数字和原记录相同：FK 0.00014 cm，弯曲的肢体 0.0039，接近伸直的 0.099，转两次相差 0.001，负向对照 83 cm。
  - 改过的 28 个 Python 文件用一次性脚本查了未定义的名字和没用到的导入，查出两处并已修好：`lighting.py` 留下的 `C` 导入；`check_sliders_g9.py` 的 `snapshot` 还要用写出的顶点数组，所以 `write_f32` 改成返回它。
  - `camera_compare.dsa` 过了 `node --check`。
- 在实机数据上重跑（只用 Blender，不开 DAZ）：
  - 下面的“逐项相同”都是不跳过任何键比两份结果 JSON 得出的，计时以外的差别都列在这里。
  - `apply_shape_g9.py`（21.2，`Shape212`）：5.2.6、5.3.1 的 15 项都通过，测量数字和合并前在 1e-9 以内相同。除计时外的差别只有两处：
    - `.blend` 大小差几百字节；
    - 误差并列最大的骨骼名字不同。这些骨骼的误差都是 2.4e-5 cm，是单精度在这个量级上的最小刻度。
  - `check_rigify_anim_g9.py`（10.4，`20261217-072034-Anim`）：12 项都通过，数字相同。除计时外只有 Rigify 随机起的按钮操作名不同。
  - `probe_rigify_ik.py`：在 5.3 跑通。
  - `check_anim_g9.py`（10.1，同一次运行）：5.2.6、5.3.1 都只有 `static_as_before` 一项失败。合并前（1cb52fe）的版本在同一次运行上也只失败这一项，两边结果除计时外逐项相同，所以是原来就有的问题。
    - 原因：这项要求新导出的 `pkg-static` 和第 10 项之前的导出器写的 `pkg-old` 除 `node`、`rotation_limits` 外逐项相同。18.2 把 8 位颜色改成按 gamma 2.2 换算（本文件 18.2），G9 眼睛和口腔的 SSS Color 因此差 0.002–0.008。
    - 18.2 之后，这项检查这是第一次在新导出的包上跑，所以之前没发现。
    - 不属于本项。同日用户在对话里同意另行修好（“现在修”），见下一条。
- 10.1 检查的修复（2026-12-17，用户同意，单独一次提交，属于对已完成的第 10.1 项验收的改动）：
  - 改法：`check_anim_g9.py` 的 `static_as_before` 也放过 18.2 改过的 8 位颜色。条件很严：两边的值必须能由同一个 8 位值分别得到，旧包按 sRGB 曲线，新包按 gamma 2.2，误差限 1e-9。差一个 8 位值就不放过。
  - 新负向对照 `negative_static_colour`：把一个颜色挪 0.002，检查必须变红。
  - 原来的负向对照 `negative_static_limits`（不允许旋转限制不同）在 18.2 之后靠颜色差异才通过，并没有测到旋转限制；修好颜色之后它重新测到了。
  - 结果：在 `20261217-072034-Anim` 上，5.2.6、5.3.1 的 21 项都通过，放过的正好是眼睛（左、右）、口腔、牙齿 4 个 SSS Color。其余结果和修复前除计时外相同。
- 没重跑的：
  - DAZ 一侧的 `tests/daz/check_shape_g9.py`、`check_sliders_g9.py`：只改了 `load_json`、`carried` 从哪里来。21.1、9.1、9.2 的检查运行已经不在 `work/daz-runs` 里，只确认了两个脚本能导入、`carried` 的结果正确。
  - 其余改了共用部分的实机验收脚本，Blender 一侧的 `check_shape_g9.py`、`check_sliders_g9.py`、`check_clothing_g9.py`、`check_smoothing_probe.py`、`check_pose_g9.py`、`check_topup_g9.py`、`check_sim_g9.py`、`check_perf_g9.py`：没有对应的运行目录，没有重跑，只做了名字检查。
  - `camera_compare.dsa`：没在 DAZ 里跑。
- 遗漏（2026-12-17，做第 27 项实机验收时发现，单独一次提交修好）：
  - 合并 `load_json` 时漏改了四个 DAZ 一侧的检查脚本：`check_anim_to_daz_g9.py`（10.2）、`check_arkit_g9.py`、`check_arkit_bake_g9.py` 从 `check_sliders_g9` 导入 `load`，`check_apply_g9.py` 从 `check_shape_g9` 导入 `load`，这两个模块里已经没有 `load` 了，四个脚本一运行就报 ImportError。上面的"名字检查"只查了改过的 28 个文件，没查导入它们的文件。
  - 改法：四个脚本改为 `from _support import load_json as load`。
  - 新测试 `tests/test_live_scripts.py`：逐个导入 `tests/daz/` 下有 main 保护的脚本（只导入，不运行），随 `cargo xtask check` 跑。负向对照：改之前跑，正好这四个（加上导入 `check_anim_to_daz_g9` 的新脚本）报错。
