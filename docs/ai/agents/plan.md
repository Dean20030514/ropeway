# 规划

> 状态：**已确认（2026-12-04）**，用户在对话里确认（“确认，开始第 1 项”）。同日起草，并写入用户对 4 个问题的答复。

内容来自用户 2026-12-04 在对话里的要求和选择（做 DAZ→Blender、Blender→DAZ 两个插件，两个同时起步，一个仓库放两个），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的地方写成文末的待答问题。

## 目标

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 现状（2026-12-07）

- 没有 Git remote，提交都在本地。
- 第 1–12 项都已完成（提交号见下面各规划项）。各项的范围和验收原文、完成记录、验收数字、偏离和已知局限挪到了 `docs/ai/agents/history.md`（2026-12-07，第 13.1 项）；面向用户的已知局限在 `docs/安装与使用.md` 第 7 节。
- Ferry 0.2.0 经用户在对话里同意（“装 0.2.0”）装在真实环境：DAZ 脚本在第一个内容目录、插件 DLL 在 Program Files、Blender 5.2 和 5.3 的扩展已启用，记录在 `%LOCALAPPDATA%\Ferry\install.json`。装着时 `tests/menu_actions.py`、`tests/link_g9.py --installed` 和 `tests/accept_release.py`（不带 `--no-daz`）拒绝运行（`tests/_real_daz.py`）。
- 第 13–16 项（2026-12-07）：范围、顺序和验收已确认（“已答复”第 18 条），开工前调研见 `docs/调研-2026-12.md` 第 13 节。第 13 项已完成（13.1 5e237e2，13.2 bf7dd7c）；第 14 项已完成（14.2 验收 3 在 0.3.0 装进真实环境后通过）；第 15 项已完成（写文件 2 秒的口径见“已答复”第 21 条）；第 16 项（16.1–16.4 已在本机完成；建仓库、推送、发布 Release 和第一次 CI 运行等推送日 2026-12-10，每步经用户确认）。
  - 13.1：已完成。plan.md 30.6 KB（原 148 KB），live-testing.md 25.6 KB（原 93 KB），挪出的内容在 `history.md`（132 KB）和 `platform-facts.md`（68 KB）；核对脚本确认原文每一行都还在，只有 9 行是有意改的指针（“见下文”改成指向新文件、DazScriptServer 已删除的说明）；17 处代码注释和文档里的旧位置改到新文件；AGENTS.md 15.5 KB。
  - 13.2：已完成（2026-12-08）。扩展不再带 `synth.py`（`tests/test_release.py` 核对，去掉排除时变红）；删了 3 个没有生产调用的 `formula` 函数和 5 个没人引用的脚本（含 DazScriptServer 探测）；importer、exporter 里与 `pose` 重复的矩阵函数和 DAZ 脚本里两份 `settle`、`folderOf` 合并；Blender 测试的收尾、DAZ 蒙皮模型等辅助函数收进 `_ext.finish` 和 `_checks.py`，20 个 `.dsa` 的读作业、记步骤和收尾收进 `tests/daz/harness.js`（`daz_run.ps1` 把它复制到运行文件夹）。共加 382 行、删 1506 行（生产代码 +34 −91）。验证：`check.py` 295×3（原记 296：那次运行时工作区里已有 14.1 的一个新测试）；22 个合成测试和 22 个改过的 G9 脚本在 5.2、5.3 跑过（烘焙第二步按设计只用 5.2），20 个改过的 `.dsa` 都在独立实例里跑过（25 次运行，建的 `Bx*` 实例都已删除），只有 `probe_undo.dsa` 第 5 轮的 3 个 locked 用例报 `getAllBones` 不是函数，与改动前最后一次运行（2026-12-06）相同，是这个探测原有的问题。偏离（实现细节，未改范围）：`tests/daz/menu_actions.dsa` 和 `tests/accept_release.py` 里的同类重复没改，真实环境装着 Ferry 时它们拒绝运行，改了无法验证；`tests/blender/link_g9.py` 在流程中途写结果，收尾保持原样。
  - 14.1：已完成（2026-12-08，在 bf7dd7c 之后的提交）。人物带 Ferry 的 Rigify 控制骨架时照常挂衣服（网格仍由 DAZ 骨骼变形）；衣服自带的骨骼没有控制器，提示一句；人物网格改由别的 Rigify 骨架（数据上有 Rigify 的 `rig_id`）变形时不挂，说明原因。合成样例（新的 63 根 G9 骨骼的棍人和带袖口骨骼、修正形变的衬衫，`tests/blender/test_rigify_attach_synth.py`，5.2、5.3）：控制器随机摆 3 个姿势（10°/20°/35°，IK、FK 混用），挂上的衬衫与整包导入、DAZ 骨骼摆同样姿势的衬衫最大差 2.4–3.6e-5 cm，修正形变值相同；改前的载入器 11 项变红；负向对照（拿掉匹配）差 > 1 cm。实测（`check_attach_g9.py`，run `20261208-004342-Attach`，5.2、5.3）：G9 转 Rigify 后只发 G9 Base Shirt，挂上，控制器摆 3 个姿势衬衫动了 11–102 cm，与不转 Rigify 时最大差 6.0e-5 cm（门限 0.001 cm）。`check.py` 296×3。待用户确认：验收第 1 条的 Rigify 一句没写数，合成测试用 1e-4 cm 而不是前一句的 1e-5 cm：Blender 用单精度存米，1.4 m 高处一步就是 1.2e-5 cm，人体尺寸达不到 1e-5 cm（立方体样例在原点附近才行）。
  - 14.2：验收 1、2 已通过（2026-12-08，在 14.1 之后的提交）；验收 3 通过（2026-12-08，用户同意把 0.3.0 发布包装进真实环境后；“已答复”第 21 条）：独立实例 QuickPose（run `20261208-054132-QuickPose`）跑 `tests/daz/quick_action.dsa` 带 `{"plugin": true}`，日志有 `plugin 0.3.0 started`，`File > Send To` 下有 Send to Blender...、Load from Blender...、Send to Blender、Send Pose to Blender 四项，两个一键项都触发，插件经 `DBB_SCRIPTS` 找到仓库的 `Send to Blender.dsa` 并按 `-noPrompt` 记“was not run”；不存在的动作名返回空（负向对照）。DAZ 端：对话框 “Pose and animation only”、插件一键 “Send Pose to Blender”、`exportPackage({poseOnly})`；Blender 端 `update.py`；交换格式 0.11（规则 26）。合成（`test_pose_update_synth.py`，5.2、5.3）：立方体 3 个姿势与整包导入差 0.0，滑块相同，不导入任何东西；动画在 5 帧与整包导入相同，新动作带自己的槽位、原动作保留；原动作和形态键动作挪开并提示；一步撤销回到更新前（更新移动 11.3 cm，撤销后差 0.0）；缺的骨骼和滑块写出个数和名字；空场景、体形改过 0.002 cm、两个人物都没选时拒绝且不改场景，选中一个时只改它；负向对照：拿掉身份核对后改过体形的人物被摆了姿势，Rigify 下只摆 DAZ 骨骼时差 > 1 cm。Rigify：3 个姿势和一段动画与不转 Rigify 的整包导入差 ≤ 1e-4 cm；随机姿势不动手指第一节、拇指第一节和掌骨（10.4 控制器的已知局限，2026-12-08 实测，见 `platform-facts.md` “Rigify and Daz animation”）。实测（run `20261208-023338-Pose`，`pose_g9.dsa` + `check_pose_g9.py`，5.2.5、5.3.0，26 项）：整包导出 33.9 s、90.3 MB，只发姿势 1.6 s、1.2 MB；Blender 摆姿势 0.13–0.16 s（整包导入 3.1 s）；3 个姿势（pose2 只选衬衫发送，pose3 带 hip、肩的平移和节点移动）7 个物体与 DAZ 最大差 1.9e-4 cm；30 帧动画抽 5 帧最大差 2.2e-4 cm；拨过身体形变后只发姿势被拒绝（l_bigtoe2 的关节移动），场景不变；负向对照：静止对 pose1 差 34.8 cm，动画错一帧差 53.3 cm；`Send to Blender.dsa` 只发姿势写出的物体文件与 pkg-pose1 逐字节相同。实测时查出并修好两处：被驱动的骨骼通道（扭转骨、眼睑、胸肌、跖骨）的控制值里含用户自己转的那部分，导入时写成驱动里的常数，更新改不动，19 根骨骼差 0.03–1.4 cm：更新时重建这些驱动（合成测试加了一条，修前红 0.41 cm）；Genesis 9 Mouth 的舌头关节中心跟着脚趾的修正形变走，更新时被误判成“衣服换过”而不摆：由 `driven_pivots` 移动的中心不再比较（修前每次都提示，修后 143 根骨骼都摆、嘴差 1.8e-4 cm）。只作记录：G9 转 Rigify 后发 pose1 差 0.31 cm，在拇指（同上局限）。没测到：DAZ 里摆了舌头的姿势（走同一条路径，实测时舌头没动）；没导出的滑块组的值写在整包导入的驱动常数里，更新改不了（14.3 补发滑块组时一起看）。`check.py` 298×3。
  - 14.3：已完成（2026-12-08，在 14.2 之后的提交）。DAZ 端：对话框 “Add the ticked pose controls to the figure already in Blender”（只勾要补的组，不记住）、`exportPackage({slidersOnly})`：按只选这几组的整包导出算形变和公式，只留表情形变，不带网格、材质、权重和动画，身份同 14.2 但测量时所有可做滑块的控制都在 0，抽样点含这几组形变动到的每个顶点。Blender 端 `update.apply_slider_updates`：整包导入时把每个网格的公式（控制、形变种类、被驱动通道、偏移、中心、骨架、姿势）存进 `dbb_formulas`，补发时按控制 id 合并（已有滑块保留；新滑块进来；新公式替换旧公式或常数，保留导入时的值），同名形态键就地改写、新的加上，补辅助骨骼，重建 ARKit（保留用户的值）和人物及衣服的全部驱动；只发姿势时也刷新存下的公式和姿势。交换格式 0.11 规则 26 加 `update` “sliders”。合成（`test_slider_update_synth.py`，5.2、5.3，24 项）：先整包导入一组再补发另一组（两种顺序，以及都不勾再补两组）在 3 组滑块值下与一次整包导入差 ≤ 7.5e-7 cm，场景里一份人物，约束顺序、辅助骨骼、形态键名相同；用户拨过的滑块值保留；同一包再补一次就地更新；拒绝 3 种（导入时没存公式、公式用到人物没有的骨骼、要补的滑块已烘进中心），拒绝时场景不变；衣服不在场景里时提示并跳过；一步撤销；负向对照：拿掉合并后差 > 0.1 cm。实测（run `20261208-032019-TopUp`，`topup_g9.dsa` + `check_topup_g9.py`，5.2.5、5.3.0，11 项）：G9 带 G9 Base Shirt 随机摆姿势、WaistBend 0.3，整包发除 Visemes 外的 14 组（90.4 MB，40.7 s），再只补发 Visemes（12.2 MB，18.7 s；Blender 1.65 s，17 个新滑块，130 个形态键就地改写、0 个新加：口型公式用的是已有的 FACS 形变）；6 个口型拨到 3 个值，7 个物体与 DAZ 最大差 1.7–2.2e-4 cm；WaistBend 保留 0.3；`Send to Blender.dsa` 补发写出的物体文件与 pkg-top 逐字节相同；整包发送时 vW 在 0.5 的再补发被拒绝（l_lipcorner 的关节移动），场景不变；负向对照：不补发时差 0.66 cm。已知局限：整包发送时要补的组须在 0（拨过的已烘进静止形状和姿势，前者被身份核对拒绝，只烘进姿势的偏移查不出）；Geograft、外壳、发束不补发；衣服按名字、资源路径、顶点数找。`check.py` 300×3。
  - 15.1：已完成（2026-12-08，在 14.3 之后的提交）。基线：`tests/daz/perf_g9.dsa`（G9 单独、15 组 398 个滑块，run `20261208-032913-Perf`）：包 80.3 MB，DAZ 导出 22.2 s（第二次 20.2 s），其中 prime 13.3 s（每次导出都重来）、写文件 4.7 s；`check_perf_g9.py` 用 25cf64e 的代码（`git archive` 导出后运行）导入 3 次取最快：读包 1.45 s、总共 2.41 s（5.2.5，5.3.0 相同），峰值内存约 690 MB。与调研时（5.18 s、读包 3.35 s）不同，第 15 项的验收以这次为基线。做法：`schema.check_type` 遇到基础类型（vec2、vec3、delta、weight、polygon、integer、number、string、boolean 及其嵌套数组）的数组先整块查（类型集合、长度集合、最小最大值、求和是否有限），过不了才逐个查，报错文字不变；`_object_rules` 的面、面组、材质、UV、权重、形变下标同样先整块比。结果：校验 0.96 → 0.22 s，读包 1.45 → 0.71 s，导入总共 2.41 → 1.69 s（−30%），5.2、5.3 导入结果与基线逐位相同（顶点、边、面、UV、形态键、权重、驱动、骨骼、自定义属性的 float32 字节哈希）。测试：`BlockCheckTest`（600 次确定性随机破坏，整块与逐个的报错逐条相同；整块比较的下标报错仍指出第一处），负向对照：整块的有限值检查失效时 15 处变红，去掉面组下标的负数检查时变红；指纹的负向对照（`--nudge 1` 挪一个顶点 1e-6 m）变红。顺带修好：超出浮点范围的整数（JSON 可以写出）原来让校验抛 `OverflowError`，现在报“expected number”。`check.py` 303×3。
  - 15.2：已完成（2026-12-08，在 15.1 之后的提交）。建网格时顶点、面、UV、面组、材质下标交给 `foreach_set` 的是 `array("f")`/`array("i")`（坐标换算收进 `axes.points_to_blender_flat`，与 `point_to_blender` 逐位相同）；形态键改由 `importer.key_coordinates` 用 numpy 算：基础形状每个网格转一次 float64，每个形态键按下标一次加上全部增量（同样的 double 算式，规则 9 保证下标不重复），最后 `astype(float32)` 一次舍入；补发滑块组读回参考形状也用 float32 数组。中途试过对每个形态键 `array("f", 列表)`：Blender 的 `foreach_set` 快了（0.145 → 0.014 s），但 Python 层逐个转换更慢，建网格一段反而 0.43 → 0.55 s，改用 numpy。结果（同一基线，5.2.5、5.3.0）：建网格和形态键 0.43–0.47 → 0.27–0.30 s，导入总共 2.41 → 1.54–1.57 s（−35%），导入结果与基线逐位相同。测试：`test_axes` 新增展平换算逐位相同；`test_import_synth.py` 新增 `shape_keys_exact`（3000 个顶点、1250 个增量，与旧写法写进形态键后读回的 float32 字节相同）和负向对照（一个增量挪 1e-4 cm 后不同）；全部 Blender 合成测试 5.2、5.3。实测数字写进 `platform-facts.md` “Package reading and import speed”。`check.py` 304×3。
  - 15.3：已完成（2026-12-08，在 15.2 之后的提交）。每个物体的大数组（顶点、面、面组、材质下标、UV 坐标和角、蒙皮权重、形变增量）改存 `objects/<id>.bin`，JSON 里对应字段只留 `{offset, count}`（Block）；读包时先把数组放回原处再校验，之后的代码看到的物体记录不变。顶点 float64、UV、权重、增量 float32、下标 uint32，小端（“已答复”第 19 条）；交换格式仍是 0.11（未发布），规格 `format/SPEC.md` “Array files”、Block 记录、规则 27。Python `src/dbb_format/arrays.py`，`package.read_object` 供烘焙读单个物体；试过读包时关掉 Python 的循环垃圾回收（再快 0.07 s），但它把回收挪到后面，`test_ifacialmocap_synth.py` 在 5.3 上 5 次有 3 次第一段录制丢一格（改前 6 次、不关回收 3 次都没有），没有保留，记进 `platform-facts.md`。DAZ 端 `encodeArrays` 用 `DzFile.writeBytes` 写，旧包的 `objects/*.bin` 随 `*.json` 一起清掉；`timings.write_parts` 给写出阶段分段计时。合成数据里衬衫的 Grin 增量改成 ±1.125（float32 精确值），合成物体读回逐值相等（`test_arrays.py` 核对）。结果（G9，398 个滑块，5.2.5、5.3.0）：交换数据 51.4 → 15.5 MB（0.30×，验收按交换数据算），读包 0.71–0.74 → 0.45–0.47 s（三次取最快；单次 0.45–0.52 s，余量很薄），导入总共 1.54–1.57 → 1.18–1.28 s（比基线 2.41 s 降 47–51%），第一次导入峰值内存 688–695 → 694–707 MB；同一份 DAZ 导出（基线那次的包改写成数组文件，`work/perf-15.3-same-data`）导入结果与基线逐位相同。DAZ 新代码重新导出（run `20261208-042648-Perf`）与基线那次逐值相同，只有一些形变和公式输入的顺序不同（两次 DAZ 会话列出的顺序不同，改前就如此），所以逐位比较用同一份导出。DAZ 写出阶段 4.7 → 3.1–3.4 s：编码 0.15–0.19 s、写文件 0.03 s，其余是读骨骼和权重 2.0–2.3 s、网格 0.5–0.6 s（会话里第一次导出另有 0.72 s 合成眼睛贴图），“DAZ 写文件不超过 2 秒”这条按写出阶段算还没达到，留到 15.4。测试：`test_arrays.py`（往返、字节布局、Block 的 7 种错误、strict 下的未知字段、面角数越界、二进制里的 NaN、超界权重和下标、缺文件、`read_object`），`check.py` 315×3，全部 Blender 合成测试 5.2、5.3。
  - 15.4：已完成（2026-12-08，在 15.3 之后的提交）。prime：要 prime 的形态一次全部设好、事件循环只转一轮（原来每个形态转一轮，343 个用 12.6–13.3 s，跟随物体已有投影时也一样）；被别的形态压在 0 的那个（343 个里 1 个）照旧单独转一轮。prime 13.3 → 1.4 s（同会话第二次 0.27–0.30 s）。蒙皮权重：`getFloatWeight` 每个权重图只查一次方法（每次调用都查方法占了约 3/4 的时间），2.0–2.3 → 0.67–0.92 s；网格循环同样改了，没有可测的收益（时间花在读 `DzFacet` 字段）。G9（398 个滑块）整次导出 21.0 → 8.4 s（第二次 19.2 → 6.2 s），写出阶段 3.1–3.4 → 2.59 s（会话第一次，其中 0.71 s 是 DAZ 合成眼睛贴图）/ 1.65 s（第二次）。导出内容不变：新旧两次导出按名字排序后 12 个文件逐字节相同；`probe_prime_batch.dsa` 在批量 prime 后再把 G9 的 1205 个形态逐个 prime 一遍，导出的形态和数值不变（多出的只是不在导出范围内的形体形态投到跟随物体上的副本，以及它们连到 Mouth 舌头中心的 74 个控件）。没用 `getNumAffected()` 提前停止扫描（实测 212 个绑定都准，但计数若过时会无声丢权重，只再省约 1/3）。撤销栈：导入后推一步撤销多占 134–136 MB（形态键 109 MB），推完的工作集仍低于导入本身的峰值，插件这边没有可降的（除非导入不可撤销），记进 `platform-facts.md`。实测：第 12 项 12.1（`link_g9.py --quick`、`quick_send_dialog.py`）、12.4（`attach_g9.dsa` 带全部滑块组，脚本 574 → 166 s，`check_attach_g9.py` 5.2、5.3）通过，另跑 8.1 几何嫁接（`export_graft.dsa`、`check_graft.py`）通过；`check.py` 315×3。第 15 项验收：交换数据 0.30×、读包 0.44–0.47 s、导入降约 50%、结果与改前逐值相同（按名字排序后逐字节）都已达到；“DAZ 写文件不超过 2 秒”第二次导出 1.65 s 达到，会话第一次 2.59 s 未达到；用户裁定不算 DAZ 合成贴图的时间（“已答复”第 21 条），第一次为 2.59 − 0.71 ≈ 1.88 s，达到。第 15 项完成。
  - 15.5：已完成（2026-12-08，规划外加做，用户批准，“已答复”第 23 条）。15.4 的“方法只查一次”用到读形变增量（`readDeltas`）；控件阶段只问形变有没有落在网格上的增量，改为找到第一个就停（`hasDeltas`），不再读出全部增量。同日对照（改前的提交检出到 `work/` 下的 `git worktree` 跑 `perf_g9.dsa`，run `20261208-055617-PerfBase`；改后 `20261208-055336-Perf`），会话第一次/第二次导出：控件 2.22/2.32 → 1.70/0.63 s，形变 2.30/2.85 → 1.26/1.16 s，整次 10.4/7.7 → 6.5/3.1 s（15.4 那次是 8.4/6.2 s）；写出阶段的网格和权重也变快了，代码没改，可能是少建临时对象，没证实。导出内容不变：与改前两次运行的包逐字段比较（增量逐值；比较脚本改一个增量就报不等），0 处差异。没另跑第 12 项和 8.1 的实测：改动只换了读增量的调用方式，加一处等价的判断。发布包随 16.4 重建时已带上这项改动，并已重装进真实环境（见 16.4 状态）。
- 第 17–21 项（2026-12-08）：范围、顺序和验收已确认（“已答复”第 24 条），开工前调研见 `docs/调研-2026-12.md` 第 14 节；交换格式在第一个改格式的子项升 0.12。
  - 17.1：已完成（2026-12-08，本地提交）。探测（run `20261208-212617-UvSets`，`probe_uvsets.dsa` + `check_uvsets.py`）：每个材质按自己的 “UV Set” 属性取 UV 集，`getActiveUVSet` 与属性一致，`getMapIndex` 逐角与素材库 DSON 相同（最大 2.4e-7），结论写进 `platform-facts.md` “UV sets”。DAZ 端 `exportMesh` 默认那套照旧放第一，再加材质用到的其他 UV 集，当前 UV 集取用到它的面最多的那套；Blender 端每个材质接自己那套，缺的提示一次，超过 8 套保留当前那套和用得最多的、提示其余；烘焙用各材质自己的 UV 层和贴片；SPEC 改了 `uv_sets`、`active_uv_set` 和置换贴图的说法。偏离（实现细节）：规划写“材质记 `uv_set`”，没加字段：材质原有的 “UV Set” 属性就是 UV 集的名字，0.11 的读取端已按它接 UV Map，所以 17.1 不改格式、不升版本，0.12 留到 17.2。合成（`test_uvsets_synth.py`，5.2.5、5.3.1）：两套坐标和接缝都不同的 UV 各接到自己的材质、逐值相同，缺的 UV 集提示一次，10 套时保留 8 套并提示，烘焙读的是各材质自己的 UV；负向对照：换回改前的 importer、shading、bake 后 3 项变红，10 套时报错。实测（run `20261208-214315-UvExport`，`export_uvsets.dsa` + `check_export_uvsets.py`）：G3F + Genevieve 7 导出的 Base Female、Genevieve 7 两套与 DSON 逐角最大差 2.4e-7，指甲换成 Base Female 的混用同样；G9 + Laura 的 12 个物体文件与改前逐字节相同（新导出在旧导出之后再导一次 2465 ms，旧 2550 ms）；负向对照：改前导出只有 Base Female，与 Genevieve 7 差 0.016。改前 G3F 17000 个面里 16210 个的 UV 不对，最大距离 0.017（4K 约 71 像素；调研记录写的 0.024 已更正）。第 5 项 G3F 渲染对比重跑（run `20261208-214617-Render`，5.2.5、5.3.1）：各项检查通过，亮度比与 12-05 几乎相同（眼睛 Cycles 1.18、EEVEE 1.57，睫毛 1.42、2.07，全身皮肤 Cycles 1.17–1.29、EEVEE 1.25–1.40）：这些指标按区域取平均，对 UV 摆位不敏感，第 18 项的逐通道比和样板会更敏感；只跑 G3F 时负向对照 “eyes_not_dark_or_glowing_cycles” 红不了（原来只有 G9 变红），按 live-testing 的说明要跑全部案例。`check.py` 319×3。
  - 17.2：已完成（2026-12-08，本地提交）。格式升到 0.12（本轮唯一一次）：`AssetEntry.shown`（规则 28，只给姿势资源，列出画面值与预设值不同的通道，1 个值或每帧一个）。Blender 端 `exporter.own_channels` 用导入时保留的公式（`sliders.own_pose`）把每个通道写成“显示值 − 公式部分”，被驱动通道在公式能还原显示值时写用户自己的部分；没有保留公式的人物照旧写显示值并提示。DAZ 端导出把非零常数公式作为常数偏移通道带出；`Load from Blender` 载入后只修正与 `shown`（否则预设值）不符的通道，对旧式预设照样修正。偏离（实现细节）：规划举例“G9 眼睛的 −3/+3”，实测整组导出滑块时眼睛的 −3/+3 来自滑块 `facs_ctrl_EyeRestingFocalPoint`，由滑块公式覆盖，没有常数通道；常数通道出现在没导出成滑块的姿势控制上（`pkg-plain`：G9 37 个，含眼睛，Mouth 3 个）。合成：`OwnPoseTest`（立方体人物，扭转、常数、偏移、限位和乘法各一例，20 个随机姿势按 DAZ 规则 clamp(raw + 公式) 回到显示值 1e-9）随 `check.py` 在 5.2、5.3 的 Python 里跑；`test_slider_export_synth`、`test_export_synth`、`test_animation_export_synth`（5.2.5、5.3.1）按同一规则逐顶点 1e-4 cm，`shown` 正确；负向对照：旧预设扭转 2 倍、常数 6°，Blender 里差 1.2–1.3 cm；26 个合成测试全过。实测（独立实例）：9.1 导出重跑（run `20261208-221653-Sliders`），9.1 检查（`20261208-222038-Sliders`）最坏 0.00036 cm、`plain` 回归 0.000085 cm；9.2 往返（`20261208-222158-Sliders`）Load from Blender 和双击直接载入（openFile，不修正）各 49 个组合都在 0.001 cm 内（最坏 0.00035 cm），旧式“显示值”预设经 Load from Blender 0.0002 cm、双击 1.72 cm；10.2 动画（`20261208-222530-AnimToDaz`，不含插件那一段）全过，按双击方式逐帧设预设值 14 帧最坏 0.00064 cm（原来这是负向对照），旧式预设每帧差 1.59–2.67 cm；第 4 项（`20261208-222719-Export` + `load_g9.dsa`）138 根骨骼最坏 3.6e-5°，1380 个通道无偏差（31 个按 `shown` 比对）。没跑：9.3a/9.3d 的 ARKit 往返、10.2 的插件那一段（信箱未改）。已知限制（CHANGELOG 写了第一条）：0.4.0 之前导入的人物没有常数偏移，回传预设双击时这些通道仍翻倍（Load from Blender 照常修正）；姿势更新（`_keep_pose`）不把更新包的常数偏移并进保留的公式，是同一限制，重新整个发送人物即可。`check.py` 326×3。
  - 17.3：已完成（2026-12-08，本地提交）。格式仍是 0.12（与 17.2 同一次升级）：`Bone.rotation_limits`（规则 29，轴 → [最小, 最大]，度，DAZ 的轴；SPEC 新增“Limits”一节，“Sliders”里“不模拟限位”一句改为旋转限位已模拟、平移限位不模拟；顺带把 SPEC 标题和 `format_version` 行漏改的 0.11 改成 0.12）。DAZ 端按场景实例的 `isClamped()` 导出每根骨骼的旋转限位（G9 138 根骨骼 414 个通道全有）。Blender 端每根有限位的骨骼加 Limit Rotation “DBB Limits”（局部空间、骨骼自己的欧拉顺序、旧式按数值夹、按骨骼的通道映射换轴和符号），顺序在滑块旋转/位移之后、中心移动那一对之前（`order_constraints`）；人物带的衣服自己的骨骼（含单独发送后追加到已有人物的衣服）也加，开关跟人物一致；姿势更新带来 DAZ 当时的限位。导入选项 “Use Daz Limits” 默认开，侧栏 “Daz Limits On/Off” 一键切换（选骨架或网格都行），中文翻译齐。偏离（实现细节，写进 CHANGELOG 已知局限）：加 Rigify 时 `add_rigify` 把 DAZ 骨骼的限位关掉（结果多 `daz_limits_off`），因为控制器没有限位，DAZ 骨骼停在限位上会让网格跟不上控制器，侧栏可再打开；只由公式驱动的通道（扭转、眼睑等）关掉限位后仍被驱动器按控制的范围夹住；大范围骨骼超限后可能分解成另一组欧拉角。合成（5.2.5、5.3.1）：新 `test_limits_synth`：约束设置和顺序；限位内开关前后 0.0 cm；上身超 X 限位 3.9e-6 cm，扭转和修正形变读到夹住的角（BendFix 0.6576，不夹 0.888）；导出的通道夹在 49.9999993°，载回 1.2e-6 cm；两边都关 3.3e-6 cm；下身 170° 对 −95..50 夹到 50（9.2e-6 cm）；切换、导入选项、姿势更新、衣服追加（开/关各一例）。负向对照：限位放在中心移动之后 0.41 cm（远超 1e-4 cm 容差，但低于规划括号里的 1 cm：差值取决于合成立方体滑块移动中心的量）、新式夹法 18.9 cm、衣服追加时不加限位，各自变红。27 个合成测试全过（`test_ifacialmocap_synth` 在 5.3 全量跑时失败一次、单独重跑通过，UDP 时序）。实测（独立实例）：9.1 导出 `20261208-225902-Sliders`，Blender 检查两个版本通过（导入 143 根骨骼有限位，滑块检查先关掉）；DAZ 检查 `20261208-230358-Sliders` 全过：`limits-on`（头、上臂、手指各超限 20°，眼睑由头部表情驱动到限位）0.000188 cm，`limits-off` 0.000173 cm，负向对照（Blender 关、DAZ 开）20.15 cm；原有组合最坏 0.00036 cm、Rigify 0.00036 cm、回归 0.00015 cm。偏离（实现细节）：规划写“超出眼睑限位的姿势”，眼睑是被驱动通道，用户自己的值碰不到它的限位，实测改为由表情把它驱动到限位。DAZ 事实：只 `setIsClamped(false)` 不重新求值骨骼，同值重设时留着夹过的姿势（第一次检查 `limits-off` 差 20.15 cm 即此），检查里改值再改回解决，写进 platform-facts。回归重跑：10.2（Blender 端 + `20261208-230642-AnimToDaz`，不含插件那一段）全过，原有组合每帧 0.001 cm 内；第 3 项 `20261208-230826-Export` + `check_g9` 通过；第 4 项 `load_g9` 全过，138 根骨骼最坏 4.6e-5°，1380 个通道无偏差（32 个按 `shown`，都不在限位上）；14.2 `20261208-231119-Pose` 通过（三次更新和动画 ≤ 0.0003 cm）；第 6 项 `20261208-231306-Jcm` 全过（原生最坏 6.49e-5、Rigify 3.06e-5，0 个超 0.001，负向对照 70.8/59.3；Blender 端先关限位）；10.1 `20261208-231458-Anim` 通过，其中“静态导出与改前相同”改为读 `.bin` 数组后逐记录比对、允许 `node` 和 `rotation_limits` 两个后加字段（原来逐字节比对，15.3 把数组移到 `.bin` 后必然失败，而 15.3 之后没重跑过 10.1），并加负向对照（不允许 `rotation_limits` 时变红）；10.4 通过，导入时 143 根有限位、加 Rigify 后关掉。没跑：9.2 往返（预设写法未改）、9.3a/9.3d、10.2 的插件那一段（信箱未改）。`check.py` 327×3。
  - 17.4：已完成（2026-12-09，本地提交）。`rigify_rig.py`：模板骨架的 `thumb.01` 改挂到 `hand`（`THUMB_PARENT`；`super_palm` 只列没有 rig 类型的兄弟骨骼，手掌不受影响）；生成后给十个第一节的 ORG 骨骼加 “DBB finger twist”（Copy Rotation 只取 Y，YXZ，Replace，自定义空间 `MCH-<f>.01`）：Rigify 的 `super_finger` 让第一节复制拉伸骨骼，拉伸骨骼只取控制器的位置和缩放再对准下一节，丢了扭转；在拉伸骨骼自己的空间里控制器的转动只剩 Y 扭转，原样补回。骨架记 `dbb_rigify_version` = 2，旧骨架照旧；`add_rigify` 的结果多 `finger_twist`。合成（新 `test_rigify_hands_synth`，5.2.5、5.3.1）：手部 40 根骨骼各轴转 30°（240 个姿势）与只摆 DAZ 骨骼最坏 8.3e-5 cm，扭转加弯曲 5e-5 cm，20 个随机姿势 1.43e-4 cm，5 帧动画 1.67e-4 cm；在 Blender 里把食指的手掌控制器转 30°，拇指尖不动（食指尖动 9.32 cm）。负向对照：去掉扭转约束 0.25/0.25/0.147 cm（食指、小指、拇指），拇指挂回手掌时拇指尖跟着动 3.92 cm，各自变红。偏离（验收数字，用户未另行批准，在此报告）：(1) 随机姿势和动画的容差是 2e-4 cm 而不是规划的 1e-4：多出来的是最深链末端的 float32 累积（手指不摆时同样 1.4e-4 cm，各骨骼角度逐一相等），已诊断证实；(2) 去掉扭转约束的负向对照实测 0.25 cm，远超容差但不到规划写的 > 1 cm：第二、三节跟着各自的控制器，只丢第一节的扭转；(3) 拇指挂法的负向对照改在 Blender 里转手掌控制器测：DAZ 姿势按世界矩阵逐层摆控制器，拇指挂在哪里都对得上，挂法只影响在 Blender 里摆的姿势。规划外修复（17.4 复跑发现的既有缺陷，单独提交）：9.1 的 DAZ 检查（`20261208-234736-Sliders`）rigify-14 差 0.0025 cm：左上臂中间轴 89.88°（自身 24° 加 Arms Front-Back 65.9°）接近万向锁，`rotation.channels_from_matrix` 用 asin 求中间角、第一和第三个角各自从乘了 cos(b) 的元素求，把 Blender 单精度姿势的噪声放大约 1/cos(b) 倍；改为 atan2 加同一行求 cos(b)、第三个角按第一个角从整幅元素求（同 Eigen）、万向锁按 cos(b) 判断，`test_rotation` 加带噪声的近万向锁一例（改前 9.5e-4，现 < 1e-6），写进 platform-facts。实测（独立实例）：9.1 Blender 端重新生成两个版本通过，DAZ 检查 `20261209-000017-Sliders` 全过（Rigify 最坏 0.00046 cm，rigify-14 由 0.0025 降到 0.00046；原生 0.00034、限位 0.0002、回归 0.00015 cm）；10.2 Blender 端重新生成，`20261209-000219-AnimToDaz` 全过（Rigify 每帧最坏 0.00052 cm，不含插件那一段）；14.2 `check_pose_g9` 在 `20261208-231119-Pose` 上 Rigify 一行改为检查项（`rigify_pose1_as_daz`），0.0003 cm（改前只报告，0.31 cm）；第 6 项 `20261208-234647-Jcm` 全过（原生最坏 6.49e-5、Rigify 3.06e-5，96 个修正形变拨到 0.05 以上，原来 97 个；负向对照 70.8/67.3）；10.4 通过（FK 1.24e-4 cm，IK 关节 0.00455 cm）；12.3 `rigify_auto`、9.3b 面捕通过；12.4/14.1 重新导出 `20261209-000637-Attach`，12.4 全过，14.1 原来不过（0.69/10.7/12.4 cm）：17.3 起加 Rigify 会关掉 DAZ 骨骼的限位，而对照用的不加 Rigify 的人物限位开着，随机姿势被夹（17.3 时没重跑 14.1），检查改为对照人物也关限位，限位开着留作负向对照，结果 6.0e-5/6.0e-5/8.3e-5 cm。文档：CHANGELOG（Rigify 手部、万向锁精度）、`安装与使用.md` 已知局限（Rigify 手部；顺带改正 17.2、17.3 时漏改的两条：限位不导出、双击预设翻倍）、platform-facts、live-testing。已知局限：旧骨架不能原地升级（删掉骨架物体再加会在 DAZ 骨骼上留下同名旧约束，`arkit_bake`、`capture` 按名字找约束），要重新从 DAZ 发送人物后再加；G9 手指第一节在 DAZ 里扭转只允许 ±5°（第二、三节为 0），控制器上扭得更多回传后 DAZ 开着限位会夹住。全部 27 个 Blender 合成测试在旋转修正之后 5.2.5、5.3.1 通过，其中两处：`test_pose_update_synth` 的 Rigify 动画 1.07e-4 cm，超了原容差 1e-4（换回改前的 `rigify_rig.py` 是 9.54e-5，换回改前的 `rotation.py` 仍是 1.07e-4：十个扭转约束多出的求值步骤让 float32 多了约一格），容差改为与手部测试相同的 2e-4（偏离 (4)，原因同 (1)）；`test_ifacialmocap_synth` 整轮跑时两个版本第一段录制各丢一格（最大间隔 0.8、2.8 帧，应为 0.4），单独重跑两个版本通过，UDP 时序，与本项无关。旋转修正之后重跑 14.2 `check_pose_g9`、10.4、`test_driver_euler`，通过，数字不变；第 6 项、12.3、9.3b 在修正之前跑，没重跑（修正只改变接近万向锁的矩阵的结果）。没跑：9.2 往返、9.3a/9.3d、10.2 的插件那一段。`check.py` 328×3。
  - 18.1：已完成（2026-12-09，本地提交；只改测试）。`tests/blender/render_compare.py`：第 18 项的遮罩按镂空算（镂空 ≤ 0.5 的地方算后面的表面，`mask-cutout-*`）；第 5 项原有的眼睛、睫毛检查照旧用接受时的遮罩。每个比值按各自渲染器的穹顶逐通道归一，皮肤另查逐通道。样板（`make_render_job.py --set swatches`，16 个：球、3 mm 和 1 cm 的盒子、平板；OBJ 和条纹高度图由仓库生成，`test_render_job.py`）：DAZ 端载入后套 DAZ 自带的 Iray Uber 或 PBRSkin 预设，每个属性设好后回读（超出限位的先放开限位，同角色预设；PBRSkin 的 SSS Color 是 8 位颜色，按 gamma 2.2 设），三种渲染 full、nospec（高光层全关）、notrans；平板在天空光下，其余在均匀穹顶下。偏离（实现细节）：(1) “去透射”做成把表面下的体积改成全吸收（Transmitted Color 0.001、距离 0.01）：直接关透射会改掉 Scatter & Transmit 给漫射瓣的权重，全吸收时表面的权重不变，只看它反射多少；(2) 每个样板一个相机，互相隔 40 cm（邻居占天空不到 1%）；(3) 角色的凹凸细节改了测法：原来取脸部镜头亮度的带通量，实测把凹凸 ×3 只改变它不到 10%（均匀穹顶下漫反射几乎显不出凹凸，0.5 mm 的像素把毛孔平均掉），改为天空光下的脸颊特写（约 0.17 mm/像素），DAZ 导出后把人物和跟随人物的凹凸、法线、细节法线全关掉再渲染一张，Iray 和 Blender 各自比“有凹凸减无凹凸”的带通量（σ1–4 像素），颜色纹理在差里抵消。负向对照（每个在旧配方上通过的检查都要在对照下变红）：样板底色 ×1.3（原来 ×1.15，EEVEE 1.003 × 1.15 还在 ±15% 内）、高光 ×1.5、凹凸 ×2，5.2.5、5.3.1 各 20 个全红；角色底色 ×0.5、凹凸 ×3、眼睛和睫毛的旧做法，全红。没变红的对照都落在本来就红的检查上（如 PBRSkin nospec 0.786 × 1.3 落进范围），18.2 把它们改进范围后再看。
    旧配方的基线（样板 run `20261209-004734-Swatch`，角色 `20261209-010354-Render`，5.2.5 与 5.3.1 相差不到 0.01，下面写 Cycles/EEVEE，Blender 比 Iray）：穹顶标定 Iray 0.751、Blender 0.749。样板：uber-diffuse 1.011/1.003；只散射 0.999/0.969；Scatter & Transmit 1.35/1.31，全吸收时 1.40/1.40（漫射瓣权重太亮，18.2 的按像素拆分）；Scatter & Transmit Intensity 1.016/0.985。高光部分（full 减 nospec）：Uber 高光层 2.41/2.17、权重 0.5 时 3.25/3.18（Blender 不按权重缩），top coat 2.19/2.03，双瓣 1.14/1.03；nospec 都在 1.01。PBRSkin full 0.86/0.89、nospec 0.79/0.78（RGB 0.82/0.78/0.73）、全吸收 1.16/1.14，高光部分 34/50（Iray 开着高光遮蔽时几乎没有高光；关掉遮蔽的 full 0.93/0.96）。薄板：PBRSkin 3 mm 0.73/0.70、1 cm 0.69/0.76，Uber 3 mm 1.67/0.95。凹凸：128 像素的图 0.64/0.70，512 像素 2.17/2.37：Iray 的凹凸幅度随贴图像素大小变（两张图像素大小差 4 倍，幅度差 3.35 倍），Blender 不变，18.2 的“值 × 2 × 像素大小”由此而来；平板噪声底 Iray 8e-5。EEVEE 在天空光下的平板亮 18–21%（均匀穹顶下 1.00）。角色：G9 Laura 皮肤 Cycles 0.92–1.04、EEVEE 1.00–1.05（通过），Head 逐通道 0.95/1.09/1.20 蓝通道超出；眼睛 Cycles 1.02、EEVEE 1.67，睫毛 1.20、6.4（原遮罩 1.12、2.16）；凹凸细节 0.05/0.0（旧配方不导出 PBRSkin 的 Detail Normal Map，G9 的头只有它）。Genevieve 7 皮肤 Cycles 1.17–1.45、EEVEE 1.25–1.76，耳朵 1.81/2.29；眼睛 1.18/1.55，睫毛 1.58/4.2（原遮罩 1.41、2.07）；凹凸细节 2.26/2.17–2.31（与 512 像素样板的 2.17 相符）。第 5 项原有检查和负向对照照旧通过。
    18.2 要多做一处（属规划“色彩空间的导出只在样板测出差别时做（进 0.12）”）：DAZ 的 8 位颜色属性按 gamma 2.2 换算（DazBlenderMCP 的实测，样板回读确认），`dbb_export.js` 仍按 sRGB 换算（PBRSkin 的 SSS Color 等），SPEC 也写的是 sRGB，随 18.2 改。实测：DAZ 独立实例 `Swatch`、`Render`（用完已删，只剩用户的 Public Build），Blender 5.2.5、5.3.1；`check.py` 334×3。
  - 18.2：已完成（2026-12-09，本地提交）；验收有三处没达到，用户同日接受为偏离（“已答复”第 25 条）。配方版本 2（`material.py` `RECIPE_VERSION`，材质记 `dbb_recipe`，已有材质不重建）。做法：(1) Scatter & Transmit 按像素拆漫射权重（(1 − 透射权重) × 底色平均，Intensity 取最大，色调 = 底色 / 最大）；半透明表面下的体积按 Iray 的表面—体积模型折成 Base Color：R + (1 − w)²T²K / (1 − RK)，K 是体积的内反射率（Kokhanovsky 近似，g −0.7 时比蒙特卡洛低 2–5%）。(2) 高光层 F90 = 权重：权重 × F90 不到 1 时是同一组输入的第二个 Principled（Specular IOR Level = F0 / F90 / 0.08）按权重 × F90 混在上面；涂层 Coat Weight = 权重 × F90；双瓣的两瓣各一个 Principled，按比例混；GGX 改单次散射；Roughness Squared 关时开方；玻璃仍是一个 Principled。(3) Iray 层下比 Blender 暗（`LAYER_DARKENING`，样板测出：Uber 0.050，PBRSkin 双瓣 0.072、涂层 0.055，按权重 × F90；体积部分 Uber 高光 2 次、PBRSkin 双瓣 1.75 次、涂层 3 次）。(4) Uber 双瓣比例方向：比例是第 2 瓣的份额（样板反射曲线：法向和掠射都像以平滑瓣为主；按 MDL 的读法（第 1 瓣份额）高光只有 Iray 的 0.80，旧做法一个加权粗糙度 1.14，两瓣 1.03）。(5) PBRSkin 高光遮蔽（Ambient Occlusion Weight 只在带贴图时起作用，没贴图的样板是全遮蔽）、Detail Normal Map（Normal Map 没图时单用，有图时按世界空间 n1 + n2 − N 合成）。(6) 凹凸距离 = 值 × 2 × 像素大小（像素大小按网格面积 / UV 面积和贴图宽 × 贴片数，导入时逐网格设）。(7) SSS 半径逐通道乘透射色（透射色带贴图时乘它的数值）；薄壁材质 Thickness 接 0 加 SLAB；导入人物时开 EEVEE 光线追踪（`report.scene["eevee_use_raytracing"]`，同发丝）。(8) 颜色导出 gamma 2.2（上一条），样板 148 个颜色回读最坏差 0.0053。检查：样板的高光部分（full − nospec，分母取 max(|Iray|, 0.1 × Iray nospec)，`SPEC_FLOOR`）、薄板、凹凸各一项；对照改了倍数：高光 ×3（原 ×1.5：Principled 加强高光时底下同时变暗，×1.5 落在带内）、薄板底色 ×0.5、样板凹凸 ×3（原 ×2：Cycles 128 像素条纹 ×2 只长 1.44 倍）；合成 `test_materials_synth` 加第二瓣和薄壁 Thickness 两项，临时去掉这两个功能时都变红。
    结果（样板 run `20261209-012243-Swatch`，人物 `20261209-012352-Render`；5.2.5 与 5.3.1 相差 ≤ 0.01；Cycles/EEVEE，Blender 比 Iray）。样板：漫射和 Scatter & Transmit 0.985–1.011/0.975–1.003，全吸收 0.984–0.986/0.984–0.986；高光部分 Uber 0.93–1.03/0.92–1.01，PBRSkin 0.93–1.07/1.10–1.52；PBRSkin 整体 0.96–1.02/0.97–1.01；薄板 PBRSkin 3 mm 0.90/0.87、10 mm 0.86/0.94，Uber 3 mm 0.96/0.97；凹凸 128 像素 0.90/1.06、512 像素 0.95/0.95。人物：G9 Laura 皮肤 0.92–1.00/0.95–0.98，逐通道 0.88–1.09，眼睛 1.07/1.22，睫毛 1.05/1.66，凹凸细节 1.27/0.76；Genevieve 7 皮肤 0.92–1.01/0.95–1.08，耳朵 0.93/1.10，逐通道 0.88–1.05，眼睛 1.18/1.09，睫毛 1.22/1.95，凹凸细节 1.03/1.10。G9 超过 ±5% 的变动都有样板对应：EEVEE 皮肤 −5%～−7%（PBRSkin 高光样板的高光部分旧配方 34.6/51.3 倍，现 1.07/1.16；另开了光追）、睫毛 Cycles −12%（uber-glossy 样板 2.41 → 0.96）、EEVEE 眼睛 −27%（薄壁 Thickness 加光追）、凹凸细节 0.05 → 1.27（凹凸样板 0.64/2.17 → 0.90/0.95）。旧配方上（18.1 的配方、同一 run）：样板新检查 38 项红，只有 uber-dual-lobe 的 EEVEE 高光本来就在带内（对照下变红）；人物 28 项红。负向对照全部变红（Genevieve 7 的 eyes_not_dark 对照按设计在 G9 上变红）。
    没达到（偏离，用户 2026-12-09 接受，“已答复”第 25 条；渲染对比里这三项检查的范围不变，照旧报不过）：(a) EEVEE 睫毛 1.66–1.96（验收 0.75–1.35）：EEVEE 对薄镂空卡片的反射没有遮挡，关掉睫毛高光 G9 降到 0.95，屏幕追踪厚度 1.0 和 Fast GI 都不改变结果；第 5 项时就记过“EEVEE 里被遮挡的表面最多亮 2.2 倍”。用户要求再试（2026-12-09）：只给 EEVEE 的材质输出里按 AO 节点把睫毛压暗（AO²，黑色部分带同样的镂空），G9 1.67 → 1.37、G3 1.96 → 1.66，AO 半径 0.1 m 和 0.3 m 结果相同（屏幕空间 AO 到头）；Cycles 里睫毛的高光部分约为 EEVEE 的四分之一，反射光线多被叠在一起的睫毛卡片挡住，EEVEE 追踪不到。没改导入器。(b) EEVEE 下半透明 PBRSkin 的高光部分 1.16/1.43/1.52（±15%）：Cycles 的随机游走让高光层削弱 SSS 两次，EEVEE 一次，一个 Base Color 只能顾一边，按 Cycles 定；这几个样板在 EEVEE 的整体亮度 0.97–1.01。(c) PBRSkin 10 mm 薄板 Cycles 0.86（0.90–1.25）：Cycles 的薄板连全吸收都只有 0.80–0.82，同材质的球 0.99，不是几何（随机游走在球和盒子上一样），原因没查到；人物的耳朵通过。实现细节的偏离：(4) 的方向按实测；(3) 的额外变暗规划没写，由样板测出；(7) 透射色带贴图时用乘数着色（Genevieve 7 的耳朵原来 1.43、偏蓝）；检查对照的倍数。跑过：`test_material` 34 项；Blender 合成 materials、import、strands、uvsets、graft、shell、hd（5.2、5.3）；渲染对比样板和人物（5.2、5.3）；`check.py` 340×3。
  - 19.1：已完成（2026-12-09，本地提交）；偏离用户同日接受（“已答复”第 26 条，见本条末尾）。探测（`probe_cameras.dsa`）定下属性名（`Aperature` 是 F/Stop，`Depth of Field` 是对焦距离，Pixel Size 是 `DzInt2Property`，只能用 `getInt2Value` 读）。Iray 实测（run `20261209-040837-Camera`，`make_camera_job.py` + `camera_compare.dsa`，每个镜头 60 个随机分布的发光标记点，共 32 个镜头和帧，不用 DAZ 内容）定下相机模型 `src/dbb_format/camera.py`：Frame Width 是画面的高（横、竖、方图都一样，Blender 传感器适配“垂直”）；镜头平移每毫米把画面移 focal/20 − frame_width/2160 毫米（35/50/85 mm、36/24 mm 画面高拟合到 0.001 内），正交相机不受平移影响（0.06 像素）；正交视野高 34 × 对焦距离 / 焦距 厘米；景深等于 Cycles 薄透镜取 F/Stop / 10（实测 9.99）；渲染尺寸取相机的 Pixel Size（勾了 Local Dimensions）或渲染设置的；Iray 不裁剪。DAZ 端：选中的相机从节点里分出来，改动前读好（父级和父骨骼、渲染尺寸、视口当前相机记为 active），动画逐帧采世界矩阵、焦距、对焦距离、F 值；只发姿势或补发滑块时不带相机并提示；`exportPackage` 结果加 `cameras`。Blender 端 `cameras.py` 建相机（垂直适配、平移、正交、景深、光圈叶片、裁剪 0.01–10000 m、挂到骨骼或物体），打动画关键帧；导入选项 “Set Active Camera”（默认开）把 active 那台（没有就第一台）设为场景相机并改渲染尺寸；`import_package` 加 `set_camera`，结果加 `cameras`；导入提示和一键回复写相机数。交换格式 0.12（Camera、CameraAnimation 记录，规则 30），SPEC “Cameras” 写了实测规则。验收 1（合成，`test_camera_synth.py`，5.2.5、5.3.1）：15 台随机相机（三种画幅、平移、正交）导入后 `world_to_camera_view` 与模型 `project()` 最坏 7e-4 像素（容差 2e-3），挂骨骼、场景相机、动画逐帧对上；负向对照（横图用自动适配差 329 像素、竖图用水平适配、平移符号反、静音关键帧）各自变红；`test_schema` 的 `test_30_cameras` 校验拒绝坏的父级和父骨骼、为 0 的焦距等、长度不符的动画、两台 active、更新包和回 DAZ 的包里的相机。验收 2（相机部分，`camera_compare.py`，5.2.5、5.3.1）：Iray 与 Cycles 的标记点质心最坏 0.78 像素（中位 0.01–0.11），18/50/135 mm、36/24 mm 画面高、三种画幅、平移、正交（含带平移的）、挂在运动物体上的相机、动画 3 帧都在内；景深模糊直径比 0.996–1.010（f/16、f/32，100/250/400 cm）；负向对照：自动适配 38 像素、F 值不除以 10 时比值约 0.1。两个标记点在一种渲染里连成一团、另一种里分开时（抗锯齿不同，50 mm 竖图 57 对 58 个）质心差 2.4 像素，比较改为只配对面积相近的标记点（面积比 0.6–1.6），并要求至少八成标记点配上（实际最少 96.6%）。验收 3（`tests/link_camera.py`，5.2.5、5.3.1）：只选一台相机（场景里另有一个没选的节点），按插件一键发送的方式经测试信箱发送，Blender 只建了这台相机、设为场景相机、渲染尺寸与 DAZ 相同，DAZ 日志里两次状态栏消息、没有消息框；第一次跑时测试脚本自身出错、没发出去，这项检查和 Blender 两轮都报失败（检查能抓到发送失败）。另跑：全部 29 个 Blender 合成测试（5.2、5.3）、`check.py` 342×3、G9 往返 `link_g9.py`：第一次（`20261209-043948-LinkG9`）通道比对报 5.2、5.3 各有扭转骨骼和跖骨通道不符，姿势本身对（骨骼头最坏 7e-5 cm）：17.2 起预设写的是用户自己的部分，当时改了 `load_g9.dsa` 的比对，漏了 `link_g9.dsa`；规划外修复（单独提交）照 `load_g9.dsa` 按清单的 `shown` 比，复跑 `20261209-044141-LinkG9` 全过（32 个通道按 `shown` 比）。偏离（用户 2026-12-09 接受）：(1) 验收 1 的 “1e-6 像素” 做不到：Blender 的 `world_to_camera_view` 和物体矩阵是单精度，800 像素宽的图上最好约 7e-4 像素，容差用 2e-3；(2) “竖图用自动适配时测试变红” 不成立：传感器宽也设成 Frame Width 时，自动适配在竖图上恰好是对的，改为横图自动适配、竖图水平适配两个对照；(3) “裁剪”：DAZ 相机没有裁剪面，Iray 也不裁剪，Blender 固定 0.01–10000 m；(4) “选中的相机（或全部）”：只做了选中的相机，没有 “全部相机” 选项（用户 2026-12-09 选“先补全部相机选项”，已补，见下）；(5) “往返相同”和“Blender 回 DAZ 再渲染 ≤ 1 像素”属于 19.3，留到 19.3。补做“全部相机”（2026-12-09，本地提交，“已答复”第 26 条）：`exportPackage` 加选项 `allCameras`（场景里所有相机，和选中的去重合并；什么都没选也行；只发姿势和补发滑块时不起作用、不提示），模块导出 `sceneCameras()`（场景节点里的相机，视口自己的 Perspective 等视图不是场景节点）；发送对话框加 “Export every camera in the scene, not only the selected ones”（记住设置，一键发送沿用，只发姿势或补发滑块时变灰）；什么都没选时只有一键发送存了这个设置、或场景里有相机（打开对话框）才不拦。实测 `tests/link_camera.py` 改成两轮（run `20261209-044901-LinkCamera`，5.2.5、5.3.1）：场景两台相机加一个普通节点，5.2 那轮只选一台、不勾全部，包里只有这一台；5.3 那轮什么都不选、勾全部，两台都进包、普通节点没进；两边 Blender 只有包里的相机、场景相机和渲染尺寸对，DAZ 日志两条状态栏消息、没有消息框。两轮对比即开关的对照（关时另一台不进包）。实现细节：正交相机忽略平移按 Iray 实测；标记点按面积配对；带 Local Dimensions 的镜头用新相机默认的 1800×1200（`setInt2Value` 各种写法都被拒绝，`setValue` 会把两个值设成一样）。
  - 19.2：实现完成，验收在 Blender 5.2.5、5.3.1 上通过，偏离待用户决定（2026-12-09，本地提交）。DAZ 端：选中的灯光（点光、聚光、平行光）随人物、道具、相机进包，只选灯光也能发送；`exportPackage` 加 `allLights` 和 `sceneLights()`，结果加 `lights`；发送对话框加 “Export every light in the scene, not only the selected ones”；环境（HDRI、强度、色调、Dome Rotation/Orientation、Draw Dome、Environment Mode、太阳和天空）和色调映射写进包。规划外修复：`DzLight` 也是 `DzCamera`，19.1 的“全部相机”和相机分拣会把灯光当相机导出，改为先认灯光。Blender 端 `lighting.py`：按 Iray 实测换算的灯光（面光、带半径的点光、聚光的 Beam Exponent 衰减用灯光着色器、IES、双面、色温、Illumination、Render Emitter、Light Portal，挂骨骼或物体），世界环境（映射方向、Draw Dome 关时相机看不到球幕，Dome Only/Sun-Sky Only 时灯光不参与渲染，太阳和天空用 Blender 天空纹理），色调映射换算成曝光；导入选项 “Set World and Exposure”（默认开），`import_package` 加 `set_world`，结果加 `lights` 和 `scene` 的 `world`、`exposure`。材质发光按实测单位换算（以前 lm、W 一律当强度 1、cd/m² 按 1500 为 1），带发光色温；包里的属性按标签存，标签带单位（`Emission Temperature (K)`），第一次验收时因此漏了色温，已修并改测试用真标签。实测定下的系数都记在 `platform-facts.md` “Lights and environment”（模型 `src/dbb_format/lights.py`）：Iray 的像素值约是 cd/m² × 19980 × cm² Factor（Film ISO 0 时与快门、光圈无关；以前记的 4.03e4 是错的），ISO 大于 0 时按 2.688 × ISO/100 × (128/快门) × (8/光圈)² × cm²；关闭色调映射时同一比例但输出不带 gamma；IES 光型 Iray 按物理光源的光通量缩放，Cycles 把文件的坎德拉乘 4π/177.83 换成瓦（Cycles 源码，实测 0.0708）；Blender 天空 `sun_rotation` 0 朝 +Y、90° 朝 +X。验收 1（合成，`test_lights.py`、`test_lights_synth.py`，5.2.5、5.3.1）：各类灯光的功率、色温、轴向、环境映射、曝光、发光单位、开关选项；负向对照各自变红。验收 2（灯光部分，独立实例 run `20261209-064506-Light` 88 张，`light_compare.py` 5.2.5、5.3.1，两个版本各自渲染、比值相同）：灰平面亮度比 Cycles/Iray：点光、聚光、矩形、圆盘、球、平行光 × 1500/6000 lm × 100/200 cm 为 0.999–1.006，非光度模式 0.987–1.012，近处、双面朝上、圆盘 40×10、球 10×40 为 1.001–1.009；聚光光斑（30°/指数 4、60°/1、60°/20、120°/4）各点比值 0.985–1.022；色温 2700/6500/9000 K 色度差 ≤ 0.0075，彩色灯 ≤ 0.016，2700 K 发光 ≤ 0.013；色调映射 ISO 200、快门 1/64、f/4 为 0.996，关闭 0.989，ISO 0（1 s f/1 和 Daz 默认快门光圈）0.997；发光 cd/m²、kcd/m²、lm、W 为 1.002；环境球三种旋转和朝向 × 6 个方向，象限色差 ≤ 0.006（容差 0.05；第一轮的超差是 Iray 截顶，曝光调低后消失）；正午太阳方向差 0.12°。负向对照：曝光留 0 时比值 0.013，去掉球幕旋转色差 0.54–1.05，去掉聚光衰减光斑边缘比值 1.7 起发散，去掉色温色度差 0.24–4.25。IES：环形和均匀光型、1500/6000 lm、非光度模式 1.002–1.003（探测 run `20261209-061852-Light` 里 Cycles 都是 Iray 的 0.0708 倍，按 Cycles 源码的常数 4π/177.83 改正）。一键发送（`tests/link_camera.py` 加了两轮，run `20261209-065737-LinkCamera`，5.2.5、5.3.1）：只选一盏灯、勾“全部灯光”发给 5.2，什么都不选、勾“全部灯光”发给 5.3，两盏灯都到、各一次，没有相机；原来两轮相机照旧通过，勾“全部相机”时灯光不进包（修之前灯光会当相机进包）；DAZ 日志四条状态栏消息、没有消息框。另跑：全部 30 个 Blender 合成测试（5.2、5.3）、`check.py` 354×3。提交后补修（DazBlenderMCP 会话指出）：导入换上 “Daz Environment” 后，场景原来的世界环境没有使用者，存盘再打开就丢了（5.2、5.3 复现）；现在它没有别的使用者时加假用户保留，`test_lights_synth.py` 的 `own_world_kept` 先红后绿。前两轮的问题（run `20261209-060510-Light`、`20261209-061340-Light`）：灯光被当成相机导出、2700 K 发光没带色温、环境球部分视图 Iray 截顶、天空的太阳方向反了、IES 暗 14 倍，都已改正并复跑。偏离（待用户决定）：(1) 近似、只记录不检查：圆柱 Light Geometry（Blender 没有圆柱面光，按同面积矩形 × 0.40，0.93–1.10）；非光度模式的聚光（60°/指数 4 为 1.008，90°/指数 1 为 0.826，两张图定不出规律）；太阳和天空（Blender 天空纹理，正午按实测校准 0.998，早上 9 点 0.763）；带面积形状的聚光变成同尺寸的聚光；(2) 色调映射只换算成曝光，Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 等曲线不换算，Blender 的视图变换不改（默认 AgX），画面观感与 Iray 不同、亮度量级相同；关闭色调映射时 Iray 输出不带 gamma，Blender 只设比例；(3) EEVEE 没有聚光的 Beam Exponent 衰减和 IES 光型（灯光着色器只在 Cycles 起作用），是硬边光锥和均匀点光。
- 本机：DAZ Studio 6.26.2026.30901（Qt 6.10.3）；DazScriptServer 已于 2026-12-07 由 DazBlenderMCP 会话经用户同意从插件目录删掉（本项目只读核对过，`daz_run.ps1` 对它的设置和令牌的比对仍保留）；Blender 5.2（有用户配置）和 5.3；Python 3.15；Visual Studio 2026（MSVC 14.52，自带 CMake 4.3，不在 PATH 上）；Qt 6.10.3 msvc2022_64 开发包在 `%USERPROFILE%\Qt\6.10.3\msvc2022_64`（qtbase、qtdeclarative、qt5compat，2026-12-05 经用户同意下载并核对 SHA1）；DS6 SDK 由用户用 DAZ Install Manager 装在 `C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio 6.26+ BETA SDK Latest`（2026-12-05，只读引用）。
- 素材库（只读用于实测）：Genesis 9 基础角色及 Starter Essentials（衣服、dForce 头发、眉毛、Geograft），Genesis 3 Female（含 Genevieve 7），Genesis 2 Female，Genesis 8 Female。第 5 项开工时（2026-12-05）`data/DAZ 3D/Genesis 8` 下只有形变，没有基础角色本体；8.2 实测时（同日）发现 `Genesis 8/Female/Genesis8Female.dsf` 已在库里（文件时间 2026-12-05 06:17），载入 Strand-Based Hair 样本时 DS 会自动带出 Genesis 8 Female。Genesis 8 Male 没有查。

## 方案

- **DAZ 端**：纯 DAZ Script（DS6 的 ES7 引擎），装成菜单动作，不写 C++ 插件。导出“DS 算好的结果”：基础分辨率网格（原始顶点顺序）、UV、材质分组、骨骼（关节中心、末端、朝向、旋转顺序）、蒙皮权重、当前姿势、选中形变的增量、材质参数和贴图路径，以及角色身份（DSON 资产 URL、顶点数）。Blender→DAZ 方向的 DAZ 脚本负责把 .dsf/.duf 载入当前场景。（2026-12-05 起另有一个小 C++ 插件只管本机通道，见第 7 项和“已答复”第 8 条。）
- **Blender 端**：一个 Blender 扩展（`blender_manifest.toml`），最低 5.2 LTS，测试 5.2 和 5.3。导入交换包；导出时直接写 DSON（JSON，可 gzip）的 .dsf 形变和 .duf 姿势预设，不走 OBJ + Morph Loader。
- **交换包**：一个文件夹，`manifest.json` 加几何和数据文件，带格式版本号；规格写在仓库里，两端各有读写实现，Python 一侧有一份独立的参考实现和自测。
- **连接方式**：先只做文件交换。一键“发送到 Blender / 发送到 DAZ”（经 DazScriptServer 的 HTTP 接口触发对方）放到后面的规划项，而且只作可选功能，因为它是 AGPL 的第三方插件。（2026-12-05 改，用户批准，见“已答复”第 8 条：第 7 项不用 DazScriptServer，改用自己的通道：本机“信箱”文件夹，Blender 端由扩展的定时器轮询，DAZ 端由自己写的小 C++ 插件监视；交换包仍是唯一的数据，通道只负责通知对方导入。）
- **代码来源**：自己写。官方桥（Apache-2.0）和 Diffeomorphic（GPL-2.0-or-later）只作参考；确需复用代码时在文件头标明来源和许可，许可要与本仓库兼容。

## 规划项（按顺序）

第 1–12 项的原文见 `docs/ai/agents/history.md`，这里只留状态。

### 1. 交换格式 v0 与 Python 公共库

- 已完成（2026-12-04，272d8e5）：规格 `format/SPEC.md` 和 Python 公共库 `src/dbb_format/`。

### 2. 测试驱动（Blender 无头运行、DAZ 独立实例）

- 已完成（2026-12-04，272d8e5）：`tools/blender_run.py`、`tools/daz_run.ps1`。

### 3. DAZ→Blender 最小可用版

- 已完成（2026-12-05，6a2eab6）：几何、骨骼、权重、姿势、形变到 Blender；验收口径见“已答复”第 5 条。

### 4. Blender→DAZ 最小可用版

- 已完成（2026-12-05，0b57f95）：形变 `.dsf` 和姿势 `.duf` 回 DAZ。

### 5. 材质还原

- 已完成（2026-12-05，6dad263）。偏离（用户批准）：第二个角色换成 Genesis 3 Female 加 Genevieve 7（“已答复”第 6 条）。

### 6. JCM、修正形变和表情

- 已完成（2026-12-05，d95f05c），含 Rigify 控制骨架。偏离（用户批准）：表情滑块固定成常量，可调滑块移到第 9 项（“已答复”第 7 条）。

### 7. 一键发送（可选，经自己的本机通道）

- 已完成（2026-12-05，278851d、029c519）：本机信箱加自己写的 C++ 插件，不用 DazScriptServer（“已答复”第 8 条）。

### 8. 服装、Geograft、头发、HD 形变

- 已完成（2026-12-05/06）：8.1（cbc2822）、8.2（8d52998、0faa631、7f1afdf、7e0d0cc、1533422）、8.3（a704886、ce672ac）、8.4（fa0ce98）；范围和做法见“已答复”第 9–11 条。

### 9. 可调表情滑块

- 已完成（2026-12-06）：9.1（a81ed57）、9.2（a144ebf）、9.3a–9.3d（5d96d81、910000d、b316273、0d147da）；范围和做法见“已答复”第 12–13 条。

### 10. 动画双向

- 已完成（2026-12-07）：10.1（ee1dab9）、10.2（205002e）、10.3（b245c4a）、10.4（dfc22fb）；做法和偏离见“已答复”第 14 条。

### 11. 打包、安装和发布

- 已完成（2026-12-07）：11.1（27be1b5）、11.2（2e5a8e8）、11.3（54905e1）、验收（b85d4f4）；范围见“已答复”第 15 条。

### 12. 使用简便化

- 已完成（2026-12-07，版本 0.2.0）：12.1（ff2a7ac、227697a）、12.2（af3b8fc）、12.3（b788ba6）、12.4（5980142、0497b0a）；范围和偏离见“已答复”第 16–17 条。

### 13. 文档与代码精修

- 2026-12-07 加入（用户在对话里选了“四项全做”，范围、顺序和验收见“已答复”第 18 条；依据 `docs/调研-2026-12.md` 第 13 节）。不改功能，公共接口不动。子项按顺序，各自提交：
  - 13.1 文档瘦身：plan.md “现状”里各项的完成记录挪进 `docs/ai/agents/history.md`（归档，查某项的来历和验收细节时读），plan.md 只留目标、方案、规划项（已完成的各留一两行状态和提交号）、已答复、待答；live-testing.md 拆成启动 DAZ 或 Blender 前必读的安全和驱动部分，与按功能分节的平台实测事实（新文件，改到那块功能时读）；AGENTS.md 的按需阅读索引随之改，并登记 DazBlenderMCP 实际在用、原来没登记的接口（`exporter.figure_parts`、`exporter.ExportError_`、`clothing.ClothingError`、`dson.DsonError`、`dson.read_dson`、`tools/build_blender_ext.py` 的 `assemble()` 和 `EXT_ID`）。
  - 13.2 代码精简：`src/dbb_format/synth.py` 不再打进 Blender 扩展（只有测试和工具用它）；删没有生产调用的函数（`formula.control_expression`、`formula.source_key`；`formula.driver_expression` 的测试改用 `plan_drivers`）；合并重复的小函数（importer、exporter 里与 `pose` 模块重复的矩阵函数，DAZ 脚本里两份 `settle`、`folderOf`）；测试里重复的辅助函数、Blender 测试脚本相同的收尾、几份 DAZ 蒙皮模型收进共用模块；删没有命令和文档引用的 `tests/daz/probe_export.dsa`、`tests/daz/smoke.dsa`、`tests/blender/smoke.py`，以及 DazScriptServer 的探测脚本（`platform-facts.md` 里的记录保留成文字）。30 个 `probe_*.dsa` 是规格和文档引用的实测证据，保留。
  - 验收：
    1. plan.md 不超过 40 KB，live-testing.md（必读部分）不超过 30 KB；脚本核对挪动前原文的每一行都还在某个文件里（标题和索引行除外）；AGENTS.md 不超过 30,000 字节。
    2. `tools/check.py` 全过；改到的 Blender 测试脚本在 5.2、5.3 跑过；改到的 DAZ 脚本在独立实例里跑一次。
    3. 扩展 zip 里没有 `synth.py`，Blender 5.3 的 `extension validate` 通过；交付时列出删了多少行。

### 14. 增量更新已有人物

- 2026-12-07 加入（同第 13 项）。人物已在 Blender 里时，DAZ 端只发变了的部分。子项按顺序，各自提交：
  - 14.1 Rigify 骨架上挂衣服：Ferry 的 Rigify 控制骨架不改 DAZ 骨骼的名字，网格仍由 DAZ 骨骼变形（经约束跟随控制器），所以放开 12.4 “人物转成了 Rigify 控制骨架就不挂”这一条；衣服自带的新骨骼跟着 DAZ 骨骼动，没有 Rigify 控制器（提示一句）。不是 Ferry 转的 Rigify（找不到 DAZ 骨骼）照旧不挂并说明原因。
  - 14.2 只发姿势和动画：DAZ 发送对话框加“只发姿势和动画”，`File > Send To` 加一键 “Send Pose to Blender”；包里每个人物只有身份（同 12.4：名字、资源路径、顶点数、关节位置、抽样顶点）、姿势、滑块值、节点变换和动画，不带网格（交换格式升 0.11，与第 15 项合并一次）。Blender 端按身份找场景里的人物（有好几个时要用户先选中一个，不替用户猜），把姿势摆到 DAZ 骨骼和挂着的衣服骨骼上、写回滑块值；转过 Rigify 的摆到控制器上（复用 10.4）；动画写进新动作、显式建槽位，原动作保留、可撤销；对不上的骨骼和滑块在提示里写出个数和名字。找不到人物就报错“先整个发送”，不导入任何东西。
  - 14.3 补发滑块组：导入时没勾的滑块组，DAZ 端事后只发这几组（对话框里选，身份同 14.2），Blender 端加到已有人物和挂着的衣服上：形态键、控制、驱动、辅助骨骼，同名的就地更新、不重复加；公式用到人物没有的控制或骨骼时拒绝并说明。
  - 验收：
    1. 合成数据（5.2、5.3）：先整包导入，再导入只含姿势、只含动画、只含补发滑块组的包，结果与一次整包导入同样内容的逐点相同（1e-5 cm），场景里只有一份人物；Ferry 的 Rigify 骨架上挂衣服后 3 个姿势与不转 Rigify 时相同。负向对照：拿掉身份核对时测试变红；人物改过体形时拒绝。
    2. 实测（独立 DAZ 实例，5.2、5.3 各一次）：G9 先整个发过去，再只发 3 个姿势和一段动画，与 DAZ 的几何误差不超过 0.001 cm；补发一组滑块后拨到 3 个值与 DAZ 相同（0.001 cm）；转 Rigify 后只发 G9 Base Shirt，挂上并跟着控制器动。
    3. 新菜单项的检查同 12.1（经 `DBB_SCRIPTS`；真实环境装着 Ferry 时菜单检查拒绝运行，改用 `tests/daz/quick_action.dsa`）。

### 15. 性能与包体积

- 2026-12-07 加入（同第 13 项）。调研时实测（`docs/调研-2026-12.md` 第 13 节）：G9 带 398 个滑块的包 61.9 MB，Blender 导入 5.2 秒（读包 3.4 秒，其中逐元素校验约 1.4 秒）；DAZ 导出 15–21 秒（prime 8.6 秒、写文件 4.3–5.1 秒）；形变增量存成 JSON，每个约 69 字节；改用 float32 对 DAZ 数据无损。子项按顺序，各自提交：
  - 15.1 读包校验改成整块检查（长度、下标范围、递增、有限值），不改格式。
  - 15.2 Blender 建网格和形态键改用 float32 缓冲。
  - 15.3 大数组（顶点、面、UV、权重、形变增量）改存二进制旁文件（uint32、float32，小端；顶点 float64，2026-12-08 用户批准，见“已答复”第 19 条），JSON 只留元数据和位置；交换格式升 0.11（与 14.2 合并一次）；DAZ 端用已实测过的 `DzFile.writeBytes`。DazBlenderMCP 跟着改：把改动写成文字发给它的会话。
  - 15.4 查 DAZ 导出里 prime 的 8.6 秒和导入时撤销栈多占的那份内存，能降就降，查到的写进平台实测事实。
  - 不做：float16 和量化（误差 1e-3–2e-3 cm，超过 0.001 cm）、zstd 压缩（DAZ 写不了）、少给头发投影形变（改行为，另议）。
  - 验收：同一 G9（398 个滑块）场景前后对比：包体积（交换数据，不含贴图；2026-12-08 用户批准，见“已答复”第 19 条）降到 1/3 以下，Blender 读包不超过 0.5 秒，导入总时间降 40% 以上，DAZ 写文件不超过 2 秒；导入结果与改前逐值相同（float32 位级）；现有测试和第 12 项的实测照旧通过；数字写进 CHANGELOG。

### 16. 发布到 GitHub 的准备

- 2026-12-07 加入（同第 13 项）。版本升到 0.3.0（发布包、两端插件、CHANGELOG 一起）。子项：
  - 16.1 CI：`.github/workflows/ci.yml` 一个 ubuntu job，推到 main 时、每月 1 日定时、手动触发；`tools/check.py` 用 runner 的 Python 和 Blender 5.2、5.3 的 Linux 版（缓存）跑，另跑 `extension validate`；`concurrency` 取消旧运行，设 `timeout-minutes`，只改文档的提交跳过（不跳过 `format/SPEC.md`，规格同步测试读它）。工具加上 Linux 的 Blender 路径。DLL 在 CI 里编不了（SDK 不能上传），发布包照旧在本机生成。
  - 16.2 仓库文件：issue 表单（收集 Ferry、DAZ、Blender、Windows 版本和日志，提醒不要附 DAZ 素材）、`SECURITY.md`、`CONTRIBUTING.md`（贡献按 GPL-3.0-or-later 加第 7 节例外）；README 和《安装与使用》写明下载后先解除锁定（`Unblock-File`），以及 Windows 的 Smart App Control 开着时未签名的 DLL 会被拦（一键互传不能用，文件交换照常）。
  - 16.3 发布说明和 0.3.0 发布包。
  - 16.4 源文件许可头（2026-12-08 加入，用户批准，见“已答复”第 22 条；原 16.1–16.3 没有这一条）：每个源文件（Python、DAZ Script `.dsa`/`.js`、C++，以及 `CMakeLists.txt`、`.def`、`install.cmd`、`uninstall.cmd`、`daz_run.ps1`）开头加三行：`SPDX-License-Identifier: GPL-3.0-or-later`、`Copyright (C) 2026 Dean20030514 and Ferry contributors`、指向 `LICENSE-EXCEPTION.txt` 的第 7 节附加许可。原因：第 7 节附加许可只有版权人能给，FSF 建议每个文件都写上声明，链接 DAZ Studio 的 C++ 插件尤其需要；第一次推送前加，公开的历史里就不会有没声明的版本。`.dsa`/`.js` 的 filetype 行和 `.cmd` 的 `@echo off` 仍在第 1 行，`.ps1`、`.cmd` 保持 CRLF。验收：这些受跟踪的源文件都有这三行；`tools/check.py` 通过；DLL 重编、C++ 测试通过；0.3.0 发布包重建并通过审计。
  - 16.1 状态（2026-12-08，在 15.4 之后的提交）：`.github/workflows/ci.yml` 一个 `ubuntu-26.04` job（`ubuntu-latest` 现在就是它），推到 main（只改文档时跳过，`format/SPEC.md` 和 `CHANGELOG.md` 除外：测试读它们）、每月 1 日、手动；`concurrency` 取消旧运行，`timeout-minutes: 20`，只读权限。Python 3.15；Blender 5.2.5（只取它的 Python）和 5.3.1 的官方 Linux 版，按官方 SHA256 核对后缓存；`check.py --require-blender`（找不到 Blender 的 Python 时失败，不再只警告）和 `build_blender_ext.py --zip`（Blender 自己的 `extension validate`）。Blender 路径收进 `tools/blender_paths.py`（Windows 安装目录；Linux `<DBB_BLENDER_ROOT 或 /opt/blender>/Blender <版本>/`），`test_blender_paths.py` 测两边。WSL 的 Ubuntu 24.04 上跑单元测试发现 1 处 Linux 才有的错：`dson.file_url` 把 `C:/...` 当相对路径，改为带盘符的 Windows 路径在任何系统上都按绝对路径处理（Windows 上结果不变；旧写法在 Linux 上让 2 个测试变红）。实测：本机 `check.py` 319×3；WSL 上 319 个测试通过（2 个仅限 Windows 的跳过），用系统 Python 冒充 Blender 的目录结构跑 `check.py --require-blender` 三套都过；`build_blender_ext.py --zip` 本机通过。未验证：工作流本身（第一次运行在推送日推送后看）。
  - 16.2 状态（2026-12-08）：`.github/ISSUE_TEMPLATE/bug.yml` 一个问题报告表单（Ferry、DAZ、Blender、Windows 版本，哪一部分，人物代数，Smart App Control 状态，DAZ 日志，Blender 控制台输出，`install.cmd status`；开头和结尾的必勾项提醒不要附 DAZ 素材、交换包和含 DAZ 人物的 .blend；安全问题指向私下报告）；`SECURITY.md`（GitHub 私下漏洞报告，不留邮箱；范围：读交换包、信箱文件夹、iFacialMocap 端口、安装脚本）；`CONTRIBUTING.md`（提交即同意按 GPL-3.0-or-later 加第 7 节附加许可授权；不提交 DAZ 素材和 SDK 文件）。README 和《安装与使用》（1.2 第 1 步、第 7 节、第 8 节）写了解压前解除锁定和 Smart App Control。Smart App Control 拦插件是按微软的规则推断，文档里写明没实测。表单用 PyYAML 解析并核对字段结构，没在 GitHub 上看渲染（建仓库后看）。仓库建好后要在设置里打开 Private vulnerability reporting，`SECURITY.md` 才有效。
  - 16.3 状态（2026-12-08）：版本 0.2.0 → 0.3.0（扩展清单、`exporter.PLUGIN_VERSION`、两个 DAZ 脚本、插件 CMake、两个实测脚本；`build_release.versions()` 加上 `tests/link_g9.py`，免得下次漏改）；CHANGELOG 的 0.3.0 写明是第一个公开版本，0.2.0 改标“没有公开发布”；发布说明 `docs/发布说明-0.3.0.md`（GitHub Release 正文）。DLL 重编（C++ 测试 11 项通过，SHA256 `BD544646…`）。`release/Ferry-0.3.0.zip` 321927 字节，审计通过，SHA256 `f134c98d…`。发布包验收 `tests/accept_release.py --no-daz --g9 <15.4 的 G9 包>` 19 项全过（真实环境装着 0.2.0，DAZ 那半按规则拒跑）。第一次跑时 5.3 的扩展没启用：查明 `BLENDER_USER_RESOURCES` 指向的文件夹不存在时，Blender 5.2、5.3 都会读用户真实的偏好设置（见 platform-facts），安装器测试模式和 `tools/blender_run.py` 改为先建好文件夹，`test_installer` 加断言（去掉修复时变红）；真实安装不设这个变量，不受影响。提交邮箱已改成 noreply（2026-12-08，`git filter-branch`，本仓库 `user.email` 也设了；76 个提交逐个核对树、作者名和时间不变，提交信息和规划文档里的旧哈希按对照表换成新的；旧历史留在 `refs/original/refs/heads/main`，推送成功后删）。0.3.0 已装进真实环境（2026-12-08 05:40，用户在对话里同意，发布包的 `install.cmd --yes`，插件一步用户点了 UAC；`install.cmd status`：脚本 5/5、插件与发布包相同、Blender 5.2/5.3 已安装并启用，扩展清单 0.3.0），替换了 0.2.0。推送日的步骤（每步经用户确认）：用户建公开仓库 `ferry-3d` 并在设置里打开 Private vulnerability reporting 和不可变发布 → 推送 main → 建草稿 Release（标签 `v0.3.0`，正文用发布说明，附 `Ferry-0.3.0.zip` 和 `.sha256`）→ 发布 → 看第一次 CI。
  - 16.4 状态（2026-12-08）：229 个受跟踪的源文件加了三行许可头（Python 156、`.dsa` 58、`.js` 4、C++ 6，另有 `CMakeLists.txt`、`.def`、两个 `.cmd`、`daz_run.ps1`），只加注释，不改代码；`.dsa`/`.js` 的 filetype 行和 `.cmd` 的 `@echo off` 仍在第 1 行，`.ps1`、`.cmd` 仍是 CRLF。核对脚本加之前报 229 个缺少、加之后 0 个（负向对照）。工作区当时有别的会话未提交的改动（15.5），所以测试和打包都用“8846f9c 加许可头”这棵树（`git archive` 导出到临时目录）：`check.py` 319×3；插件在导出目录里编（C++ 测试 11 项通过，DLL SHA256 `74E548D6…`，同一份也放进了仓库的 `build/daz-plugin`）；发布包重建并通过审计，`release/Ferry-0.3.0.zip` 327962 字节，SHA256 `718e31ef…`，替换 16.3 那份（`f134c98d…`）。重建的发布包已重装进真实环境（2026-12-08 06:50，用户在对话里选“重建后重装”；发布包文件夹先与 zip 逐个文件核对相同，再运行它的 `install.cmd --yes`，插件一步用户点了 UAC）：装上的 5 个脚本、DLL 和 Blender 5.2/5.3 扩展的 38 个文件与发布包逐字节相同；`install.cmd status` 重装前对插件只报“已安装”，重装后报“与发布包里的相同”。重装前没有把内容库里的旧脚本和安装记录里的哈希核对（安装会直接覆盖用户改过的脚本），旧文件已被覆盖，无法补查。DazBlenderMCP 改写过去的 `DbmcpMailbox.*` 没动，许可头文字发给了它的会话。
  - 验收：本机生成 0.3.0 发布包并通过审计；工具的 Linux 路径有单元测试；工作流按全局约定核对（触发方式、并发、超时、每月定时、只用 ubuntu）；第一次 CI 运行在推送日推送后看结果。
  - 开工时再问用户：仓库名（“Ferry”在 GitHub 上重名多）、提交邮箱（现在的提交用的不是 noreply 地址，推送后公开）、要不要代码签名、要不要开不可变发布、在哪里发布告。AGENTS.md 写“第一版 0.1.0”，CHANGELOG 写“0.2.0 是第一个公开版本”，两处不一致，定下首发版本时一起改。
  - 不在验收内：建 GitHub 仓库、推送、发 Release（推送日、经用户批准）；新版本装进用户真实环境（验收后另问）。

### 第 17–21 项

2026-12-08 起草，同日用户在对话里确认（“已答复”第 24 条）。用户在对话里选了本轮 8 项：多 UV 集、关节限位、姿势预设翻倍、Rigify 手部、相机与灯光、身材滑块可调、材质更像 Iray、Blender 衣服平滑防穿插。都在规划原有 16 项之外。调研见 `docs/调研-2026-12.md` 第 14 节。顺序：17 精度修正（改动小、风险低；多 UV 集是已确认的错误）→ 18 材质（需求最多，要用 17.1 修好的 UV 重测 G3F）→ 19 相机灯光（与 18 共用渲染对比和线性色调映射）→ 20 衣服平滑 → 21 身材滑块（最大、要推翻一条决定）。

格式和版本：本轮改格式的子项（17.1、17.2、17.3、19、20、21，18 若导出贴图色彩空间）合并只升一次到 0.12，在第一个改格式的子项升；插件版本 0.4.0（发布另问）。原因：0.3.0 按 0.11 在 2026-12-10 发布，只含相机的包会被 0.11 的规则 2 拒绝，改了含义的姿势预设 0.11 的载入器会算错。DazBlenderMCP 跟着改（写成文字发给它的会话）；公共接口（`exportPackage` 的选项和结果、`import_package` 的参数和结果、新的导出函数）的改动在提交和报告里写明。推送日 `v0.3.0` 标签打在本轮第一处代码改动之前的提交上。

### 17. 精度修正

- 子项按顺序，各自提交：
  - 17.1 多 UV 集：先在独立实例里探测 `getActiveUVSet`、`getUVSet`、`getMapIndex` 在 DS 6.26 上的结果，与素材库 DSON 的 UV 集逐角比对。DAZ 端导出每个材质实际用的 UV 集（默认那套照旧放第一，全用默认的包逐字节不变），材质记 `uv_set`；Blender 端按它接 UV Map 和法线贴图节点，找不到时提示，超过 8 套时保留用得最多的 8 套并提示，烘焙用各材质自己的 UV 层和贴片；改正 SPEC 里 “active UV set” 的说法。
  - 17.2 姿势预设只写用户自己的值：Blender→DAZ 的姿势预设（含动画）每个通道写“显示值 − 公式部分”，被驱动通道显式写用户自己的部分；DAZ 导出时把常数公式（如 G9 眼睛的 −3/+3）作为常数偏移通道带出；`Load from Blender` 载入新预设后只在与显示值不符时修正。
  - 17.3 关节限位：DAZ 导出每根骨骼场景实例上开着的旋转限位；Blender 在 DAZ 骨骼上加 Limit Rotation（旧式按数值夹，放在滑块约束之后、中心移动之前）；导入选项 “Use Daz limits” 默认开，侧栏可一键关；Rigify 控制器不加限位（写进已知局限）。
  - 17.4 Rigify 手部：生成后给手指和拇指的第一节加只取扭转的约束，模板骨架里拇指改挂到手；新骨架带版本标记，旧骨架照旧；第 6、10.4 项的检查重跑。
- 验收：
  1. 合成（5.2、5.3）：两套 UV 集（坐标和接缝都不同）的包导入后每个材质接到自己那套、坐标逐值相同，9 套时不出错并提示，烘焙落在材质自己的 UV 上；姿势预设按 DAZ 的规则 clamp(raw + 公式) 回到显示值（1e-6），扭转骨骼、常数公式、偏移通道、限位处各一例；限位内的姿势不变（1e-6 cm），超限时修正形变读到夹住的值、导出的通道也夹住；Rigify 手部每根手骨各轴 ±30°、20 个随机姿势和 5 帧动画与只摆 DAZ 骨骼相同（1e-4 cm）。负向对照：旧导出（默认 UV 集）、旧预设（扭转 2 倍、眼睛 −6）、限位放在中心移动之后或用新式夹法、去掉扭转约束（> 1 cm），各自变红。
  2. 实测（独立 DAZ 实例，5.2、5.3）：G3F + Genevieve 7 导出的 UV 与素材库的 Genevieve 7 逐角相同，另做一例指甲换成 Base Female 的混用；G9 Laura 的包与改前逐字节相同；第 5 项 G3F 渲染对比重跑（基线会变）。在 DAZ 里直接载入 Ferry 写的姿势预设（双击的路径）与 Blender 逐顶点相同（0.001 cm），`Load from Blender` 的已有验收照旧通过。超出头、眼睑、上臂、手指限位的姿势与 DAZ（限位开）相同（0.001 cm），两边都关掉限位时也相同。手部姿势（拇指、手指第一节扭转、掌骨）在 Rigify 骨架上 0.001 cm，`check_pose_g9.py` 的 Rigify 一行改为检查项。
  3. `tools/check.py` 全过；第 6、10.4、14.2 项受影响的检查重跑通过。

### 18. 材质校准

- 先改测量，再逐项改配方；只影响新导入，不重建已有材质（材质记配方版本）。子项按顺序，各自提交：
  - 18.1 测量：渲染对比的材质遮罩按镂空算（镂空为 0 的材质不计）；仓库工具生成的样板场景（球和薄板：三种 Base Color Effect、高光层权重、双瓣比例、PBRSkin 高光遮蔽、已知像素密度的凹凸、3 mm 和 1 cm 的 SSS 薄板）；去高光、去透射的分项渲染；逐通道比。
  - 18.2 配方：Scatter & Transmit 按像素拆分；导入人物时 EEVEE 开光线追踪（记进 `report.scene`，同发丝），薄壁材质 Thickness 0 加 SLAB；高光层 F90 = 权重（Uber 高光层、双瓣、PBRSkin 高光遮蔽）；Uber 双瓣的比例方向；PBRSkin 的 Detail Normal Map；凹凸距离 = 值 × 2 × 像素大小；耳朵等薄处的 SSS 半径按透射色着色。
  - 不做：OpenPBR（等 Blender 5.4，2027-05）。贴图色彩空间的导出只在样板测出差别时做（进 0.12）。
- 验收：
  1. 样板：Cycles 漫射和 Scatter & Transmit ±5%、高光 ±10%，EEVEE ±15%。
  2. G9 Laura、G3F Genevieve 7（用 17.1 之后的 UV），5.2、5.3：皮肤每个材质 Cycles 0.90–1.10、EEVEE 0.85–1.20；耳朵等薄处 Cycles ≤ 1.25；眼睛、睫毛（按镂空的遮罩）Cycles 0.8–1.25、EEVEE 0.75–1.35；皮肤逐通道 ±15%；凹凸细节比 0.75–1.33。G9 变动超过 ±5% 要有样板解释。
  3. 每个新检查先在旧配方上变红；`tools/check.py` 全过。

### 19. 相机与灯光

- 子项按顺序，各自提交：
  - 19.1 相机 DAZ→Blender：选中的相机（或全部）进包，只选相机也能发送；焦距、画面高、对焦距离、F 值、镜头平移、裁剪、渲染尺寸，相机动画（逐帧，含焦距）；导入选项“设为当前相机和渲染尺寸”。
  - 19.2 灯光和环境 DAZ→Blender：点光、聚光、平行光、面光（Light Geometry）、色温、双面、IES；环境 HDRI（强度、旋转、朝向）、天空；色调映射对应到 Blender 曝光。各类灯光的 lm→W 系数和材质发光各单位逐类实测定下，记进 `platform-facts.md`。
  - 19.3 相机 Blender→DAZ：DAZ 端载入时新建或按名字更新相机节点，带渲染尺寸和动画；不写进内容库。灯光回 DAZ 不在本项。
- 验收：
  1. 合成：DAZ 的相机模型与 Blender 视平面的投影逐点相同（1e-6 像素），横图、竖图、方图、平移、随机朝向；往返相同；竖图用自动适配时测试变红；校验拒绝坏的父级、为 0 的焦距、长度不符的动画。
  2. 实测（独立实例，5.2、5.3）：发光标记点在 Iray 和 Cycles 渲染里质心差 ≤ 1 像素（18/50/135 mm、两种画面高、三种画幅、平移、挂在物体上、动画 3 帧）；Blender 回 DAZ 再渲染 ≤ 1 像素；景深模糊直径在 3 个距离 ±10%；灰平面在每类灯光、两种光通量和两个距离下亮度比 ±5%，聚光光斑 ±10%，三种色温的颜色 ±3%；环境球 6 个方向的平均色相同（定下方向和旋转符号）。
  3. 只选相机时经信箱一键发送成功。

### 20. Blender 做的衣服：平滑与防穿插

- 先探测：平滑在 Interactive Update 关着时是否进入 Ferry 读的几何（Diffeomorphic #98 的风险）。
- DAZ 端适配后按 DAZ 自带衣服的设置加平滑（开、Base Shape Matching、迭代 2、碰撞对象为所穿的人物、碰撞迭代 3），内容类型按衣服种类（`Follower/Wardrobe/...`）；Blender 导出选项：平滑开关、类型、迭代、是否与人物碰撞（默认同上），记住上次的选择。
- 面组：可选“保留 Blender 的面组”，默认关（开了在 DAZ 里点衣服不能选中骨骼）。
- 肚脐偏差：先做负向对照（`body_bs_Navel_HD3` 为 0 时适配），确认原因后写进已知局限；精确贴合（隐藏形变）只在用户要求时做。改正 `platform-facts.md` 里 G9 Base Shorts 的平滑记录。
- 验收：
  1. 合成：写出的衣服 `.duf` 有平滑修改器，各通道值和碰撞对象的结构与 DAZ 自带衣服相同（结构从 DAZ 自带文件重新只读核对），错一个值时测试变红；面组选项开时保留名字。
  2. 实测（独立实例，5.2、5.3）：现有上衣和裙子在静止和 3 个姿势（种子 12345）下，穿进身体超过 0.1 cm 的顶点比不加平滑时少，且比例不高于 DAZ 的 G9 Base Shirt 开平滑时（改前 pose3：上衣 10/352、裙子 5/544）；静止时与 Blender 原形的偏差不增加，或写明原因；新场景里载入衣服后碰撞对象是 G9。
  3. 肚脐负向对照的数字写进 `history.md`。

### 21. 身材滑块可调

- 推翻 2026-12-06 “身材滑块保持固定”（“已答复”第 12 条和 AGENTS.md 的人类裁决），用户 2026-12-08 在对话里同意分阶段做（“已答复”第 24 条）。子项按顺序，各自提交：
  - 21.0 探测（不改格式）：盘点用户素材库的身材控制（通道种类、是否线性、朝向和分轴缩放）；无头 Blender 里用合成数据测骨骼缩放的反向补偿；静止姿势下缩放后的双四元数蒙皮与 DAZ 的差；辅助骨骼数和帧率的估算。结果决定 21.1 的范围，再请用户确认。
  - 21.1 原骨架上的身材滑块：DAZ 发送对话框单列“身材组”，默认不勾，显示每组的形态键数、内存和辅助骨骼数；人物和贴合衣服的形变、关节中心和末端、hip 平移、骨骼和人物的整体缩放、受身材控制的修正形变都随滑块走；静止姿势按发送时的身材值；转过 Rigify 的人物拨身材时提示并锁住。
  - 21.2 应用到静止姿势：一个按钮按当前身材值重建骨骼静止位置、重置辅助骨骼常数、重建 Rigify（复用 10.4 的转换），并把身材回传 DAZ（身材预设）。验收在 21.0 之后定。
  - 不做：没选的身材组（照旧烘进网格）；没做过 ERC Freeze 的 Adjust Rigging；第三方形变驱动的朝向和分轴缩放（21.0 若发现很多再议）；拨身材后衣服的 DAZ 平滑。
- 验收（21.1）：
  1. 合成：带顶点、中心、末端、hip、骨骼缩放（子骨骼不继承）、人物缩放和“修正 × 身材”修正形变的人物，随机身材 × 姿势与 `pose.py` 的参考相同（1e-5 cm）；负向对照：拿掉中心移动、缩放补偿、身材门控各自变红。
  2. 实测（独立实例，5.2、5.3）：G9 带 Base Proportion、BaseFeminine/Masculine、一个角色控制器和 Base Shorts/Shirt，25 组身材 × 姿势与 DAZ 每个顶点和骨骼头 ≤ 0.001 cm（骨骼缩放不同处双四元数混合的顶点单列为已知局限并给出数字），修正形变 ≤ 1e-3；发送时的身材值下与改前 ≤ 0.0005 cm；导入时间、包大小、帧率写进记录。
  3. 第 12.4、14.2、14.3 项在拨过身材后照旧通过或明确拒绝。

## 已答复（用户在对话里选择；第 1–4 条 2026-12-04）

1. 技术路线：自己写，DAZ 端纯 DAZ Script，Blender 端只面向 5.x 的扩展；官方桥和 Diffeomorphic 只作参考（不 fork Diffeomorphic，不移植官方 C++ 桥）。
2. 版本范围：DAZ Studio 只支持 6.26 及以后；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。不支持 DS 4.24。
3. 许可与发布：整个仓库 GPL-3.0-or-later；以后发到 `Dean20030514` 名下的公开仓库，推送按全局约定在推送日、经用户批准。
4. 实测素材：允许只读使用用户素材库里的 Genesis 9、Starter Essentials、Genesis 8 等内容；不提交进仓库，不写进用户素材库，回传的形变只写到临时内容目录。
5. 第 3 项验收口径（2026-12-05，用户在对话里确认“可以，按这个口径”）：(1) “顶点位置”按静止姿势比，摆姿势后的顶点误差等第 6 项的 JCM 一起解决；(2) “骨骼头尾”的尾按 DAZ 的末端点比，Blender 骨骼的尾端放在扭转轴上（长度为中心到末端的距离，官方桥和 Diffeomorphic 也这样），这个位置也按同一变换核对；(3) 并排截图只存在 `work/`，不进仓库。
6. 第 5 项验收的第二个角色（2026-12-05，用户在对话里选择“用 G3 女性代替”）：本机素材库没有 G8 基础角色（`data/DAZ 3D/Genesis 8` 下只有形变），改用 Genesis 3 Female 加 Genevieve 7。它的皮肤是 Iray Uber，正好补上 G9 PBRSkin 之外的那一类。只读使用，不提交。
7. 第 6 项范围（2026-12-05，用户在对话里选择“修正形变+姿势驱动骨骼”和“本项加 Rigify 控制骨架”）：G9 上表情、身材等控制滑块驱动的骨骼通道有 316 个，做成可调滑块会锁住用户自己摆姿势的轴，所以本项先只做随姿势变化的修正，表情滑块按当前值固定；Rigify 控制骨架并入本项，验收的 20 个以上姿势也在 Rigify 骨架上做。
8. 第 7 项的通道（2026-12-05，用户在对话里选择）：
   - 不用 DazScriptServer（“不用，先做自己的通道”）。它是 bluemoonfoundry 的第三方插件（AGPL），不是 Daz 官方的，调用还要读所有 DAZ 实例共用的 API 令牌。
   - DAZ 端的通道“自己写 C++ 插件”，推翻 2026-12-04“DAZ 端只用 DAZ Script、不写 C++ 插件、不用 DS6 SDK”中关于插件和 SDK 的部分。同日实测过另一条路：DAZ Script 的 `DzTimer` 在脚本返回后不再触发，常驻脚本循环可行，但用户选了更稳的插件。代价：SDK 是 Alpha/Beta，要用户用自己的 Daz 账号领取；另要 Qt 6.10.3 的 msvc 开发包；SDK 变了插件要重编。所以插件只管通道，其余照旧是 DAZ Script。
   - “AI to DAZ”和“AI to Blender”（经 MCP 让 AI 助手操作 DAZ 和 Blender）是和 DazBlenderBridge、DAZ汉化同级的新项目，不是本仓库的规划项，在第 7 项之后紧接着开始。第 7 项的通道按能给它复用来设计。

9. 第 8 项的范围和表情滑块（2026-12-05，用户在对话里选择）：第 8 项“Geograft 与隐藏面、头发、HD 形变、Blender 做的衣服回 DAZ”四块都做；可调表情滑块在第 8 项之后单列一项（新第 9 项，原第 9、10 项顺延为第 10、11 项）。

10. 第 8 项的子项和做法（2026-12-05，用户在对话里选择）：
   - 子项、顺序和验收按草稿确认（“确认，按这个顺序”）：8.1 Geograft 与隐藏面 → 8.2 头发 → 8.3 HD 形变 → 8.4 Blender 做的衣服回 DAZ。
   - Blender→DAZ 的 HD 形变“烘成贴图”：不写 `.dhdm`（DAZ 只给签了额外条款的 PA 开放 HD 形变制作，`.dhdm` 是逆向猜出的格式，Daz 内容 EULA 有禁止逆向工程的条款），回传基础分辨率形变，细节烘成法线或置换贴图。
   - 实测素材：第三方 G9 头发（Eirgrid、Mavick、BJ Shaved Hair V3）和 G8 的 Strand-Based Hair Mohawk 同样“只读、不提交、不写入素材库”（“可以，只读使用”）。

11. 8.2 的验收和做法（2026-12-05，用户在对话里选择）：
   - 外壳精度“放宽验收”：保留用 Blender 法线推出的简单做法，位置验收改为最大误差不超过 2×偏移 + 0.001 cm、中位误差不超过 0.005 cm。DS 的法线不是由顶点位置按常见权重算出的（实测与 7 种权重、细分极限面法线都对不上），把 DS 静止时的推出方向导出再随姿势转动也只把卡通描边的超差顶点从约 68% 降到约 11%，最大误差仍约 0.18 cm，所以没有采用。
   - SBH“在 G8F 上测”：Strand-Based Hair Mohawk 在 DS 6.26 里套不到 Genesis 9（`setTargetNode` 后目标为空），用随样本载入的 Genesis 8 Female 验收，只读使用，不提交。
   - dForce 生成头发“放宽姿势验收”：3 个姿势下发根 99% 不超过 0.05 cm、最大不超过 0.5 cm（原为全部不超过 0.05 cm），只用于 dForce 生成头发。实测 G9 Pixie 每根发丝跟着发根所在三角形走，发根中位误差 0.00005 cm、99% 在 0.015–0.043 cm 以内、最大 0.075–0.36 cm。DS 按引导线把 8 根渲染发丝整体搬动（组内残差 0.00002 cm），Blender 与 DS 摆出的发帽一致；但最近三角形、最近四边形、按引导线发根段选面、插值顶点法线这几类坐标系都复现不了它的变换，少数组的旋转与发根处表面相差 30–93°，即使直接用 DS 的旋转，平移仍差约 0.2 cm，所以没有继续追。
   - 发丝着色“改用实验做法”：Cycles 不用 Principled Hair BSDF，和 EEVEE 共用按 Daz MDL 近似的表面节点（Iray 也是用表面的 MDL 给发丝着色）；导入发丝时打开 EEVEE 的光线追踪（屏幕空间，Blender 默认的方式）；渲染对比里“Cycles 透明反弹至少 32”只在导入带镂空材质时检查。原因：Principled Hair BSDF 的颜色是一簇头发多次散射后的整体颜色，Daz 给的是单根发丝表面的颜色，按原做法 Pixie 在 Cycles 里偏浅透光（亮度比 2.92–3.51），Mohawk 发红；EEVEE 不开光线追踪时发丝之间不互相遮挡，Mohawk 偏亮发平（4.47–5.41）。代价：Cycles 里没有真正的头发散射模型（毛躁、背光透亮等效果弱一些），导入会改场景的 EEVEE 设置，EEVEE 渲染变慢。

12. 第 9 项的范围、做法和验收（2026-12-06，用户在对话里选择）：
   - 范围选“脸部表情”“身体姿势控制”“ARKit 52 面捕名字层”。
   - 身材滑块“保持固定”：照旧在 DAZ 里定好再发送，导出时烘进网格和骨架；记作对规划原文“表情、身材滑块”的偏离。
   - 导出量“发送时按组勾选”：形态键每个存整份顶点，G9 脸部全部约 370 个、约 110 MB 内存，所以由用户在 DAZ 的发送对话框里按组选，记住上次的选择，第一次全勾。
   - 验收草稿“确认，按这个做”（见规划项第 9 条第 1–6 条），连同做法：用户照旧直接摆原骨骼，滑块的部分放在隐藏辅助骨骼上按欧拉分量叠加，关节中心移动用两根隐藏骨骼精确等价。ARKit 层的验收不在这份草稿里，9.3 开工前再确认。

13. 9.3 的范围和验收（2026-12-06，用户在对话里选择）：
   - 除核心的名字层和回传外，“录制导入 CSV/TXT”“实时预览 iFacialMocap”“导出 52 个 ARKit 形态键”“头部旋转写到头颈骨骼”四项都做。后三项超出规划原文“名字层”的范围，经用户选择并入本项；调研里的需求数：实时预览 3 处、导出形态键 2 处、录制导入 1 处。
   - 名字层和录制导入的验收草稿“确认，按这个做”；三项扩展的子项顺序（9.3a–9.3d）和验收草稿“确认，按这个做”（见规划项第 9 条“9.3 的子项和验收”）。
   - 测试数据“只用合成数据”：不用真实录制，左右方向写进已知局限，导入时提供左右对调开关。

14. 第 10 项的范围、做法和验收（2026-12-07，用户在对话里选择）：
   - 范围四块都做：“10.1 DAZ→Blender 动画”“10.2 Blender→DAZ 动画”“10.3 dForce 模拟结果→Blender”“10.4 DAZ 动画转到 Rigify”。
   - 关键帧“逐帧烘焙”（不保留 DAZ 原关键帧的时间和插值）；帧率“跟随来源”（不重采样）。
   - 验收和接口改动“确认，按草稿做”（见规划项第 10 条）：交换格式升 0.10，公共接口只加可选参数，默认行为不变。
   - 10.4 的手部扭转“加前臂扭转控制器”（2026-12-07）：第 6 项让 DAZ 前臂的扭转等于手的扭转，DAZ 动画里手相对前臂的扭转在 Rigify 下摆不出来（试转时右前臂轴外的点差 5.2 cm）。每只手臂加一个可见的 `forearm_twist.L/.R`，只能绕前臂轴转，值为 0 时与第 6 项相同；转动画时手相对前臂的扭转键在它上面。代价：改了第 6 项的骨架，第 6 项的检查要重跑。
   - 10.4 的 IK“以 FK 为准”（2026-12-07）：转完后四肢留在 FK（每帧 0.001 cm 内），IK 的键只对齐关节位置，自转按 Rigify 的铰链来，偏差写进已知局限。起因：Rigify 自带的 IK 对齐在 DAZ 动画上差 2–3.5 cm（手臂）到 26 cm（人物走远时的腿），自己按整块矩阵迭代又发散。
   - 10.4 的 IK 关节容差“放宽到 0.01 cm”（2026-12-07）：迭代到 16 轮、取最好的一轮都压不到 0.001 cm，根因是 Blender 的 IK 求解器只精确到约 0.00002 cm，腿接近伸直时在膝盖放大 20–100 倍（实测最大约 0.006 cm）。FK 仍按 0.001 cm。
   - 10.4 之后补跑第 9 项时，9.3a 核对里的双四元数蒙皮差异“记为已知局限”（2026-12-07）：`rigify-20-amp30-posed` 中骨盆和左大腿扭转骨相对转了约 172°，Blender 的 Preserve Volume 与 DAZ 选半球的规则不同，37 个顶点差 0.62 cm（见第 10 项状态里的“补跑第 9 项时发现”）。检查和验收口径都不改，这一组照旧判失败。原因：Blender 自带的蒙皮做不到与 DAZ 一致（顶点组按权重从大到小排也还差 0.065 cm）。

15. 第 11 项的范围、做法和验收（2026-12-07，用户在对话里选择）：
   - 对外名称“自创名，不带商标”，选了“Ferry”（候选 Ferry、Tandem）。原因：Blender 商标政策不许产品名用“Blender”，现名又像官方的“Daz to Blender Bridge”。仓库文件夹、扩展 id `dbb_bridge`、DLL 名和 `DBB_*` 变量不改（DazBlenderMCP 依赖它们）。原“待答问题”第 1 条就此答复。
   - DAZ 端“一键安装+插件菜单”：`install.cmd` 把脚本放进 DAZ 的第一个内容目录，DLL 复制进 `plugins`（UAC），本机每个 5.2+ 的 Blender 装扩展；插件在 `File > Send To` 下加两个菜单项；`uninstall.cmd` 全部撤掉。不做 DIM 包。
   - Blender 端“只发 GitHub Releases”：不建 GitHub Pages 扩展仓库，不投 extensions.blender.org。
   - 子项、许可和验收“确认，按草稿做”（见规划项第 11 条）：加 GPLv3 第 7 节链接例外（同 DazBlenderMCP），发布包带预编译 DLL，第一版 0.1.0。

16. 第 12 项的范围、做法和验收（2026-12-07，用户在对话里选择）：
   - 本轮任务“使用简便化”（候选还有代码精简、性能与包体积、发布到 GitHub）。规划原有 11 项都已完成，本项是规划外新加的一项。
   - 子项 12.1–12.4 都做（12.4 追加衣服原标“可选”，也选了）。
   - 回传自动用的内容目录“排第一的那个”：DAZ 内容目录管理器里排第一的，与 `install.cmd` 装脚本的位置相同；不弹框，提示写明位置（没选“第一次仍弹框、预先填好”）。
   - 版本号“升到 0.2.0”：0.1.0 没发布，但已装进用户的真实环境，升版后开发期间真实 DAZ 加载新 DLL 时，版本握手会如实提示两端不同。
   - 验收草稿“确认，按草稿做”（见规划项第 12 条）；12.4 的做法和验收开工前另行确认。

17. 第 12 项做到一半时的决定（2026-12-07，用户在对话里选择）：
   - 12.2 的格式版本“保持 0.10”：只加可选字段（同 10.2、10.3 的先例），旧读者忽略它，真实环境装的 0.1.0 也能读新包；规划原写升 0.11，但 0.x 要求次版本相同，升了旧包就读不了，与验收 2 冲突。12.4 加的字段照此办理。没选“升 0.11 并兼容读 0.10”（要改公共接口 `is_compatible`）和“严格升 0.11”。
   - 12.4 的做法和验收“按草稿做”（见规划项 12.4 和验收 4）；没选“只选衣服时连人物一起导出”（不改格式、核对更准，但每次都导出整个人物）和“本轮不做”。
   - 验收 1 “按实测改写”：`-noPrompt` 下只有对话框窗口会让 DAZ 退出，MessageBox 立刻按默认答复并记进日志，所以没弹框改为看日志判断。

18. 第 13–16 项的范围、顺序、做法和验收（2026-12-07，用户在对话里选择）：
   - 本轮任务“四项全做”：代码与文档精修、增量更新已有人物、性能与包体积、发布到 GitHub 的准备。规划原有 12 项都已完成，四项都是规划外新加的。
   - 顺序和验收“按草稿做”：13 精修 → 14 增量更新 → 15 性能 → 16 发布准备（0.3.0）；没选“性能放到增量更新前面”。
   - 交换格式“合并只升一次到 0.11”：14.2 只发姿势的包不带网格、15.3 大数组改存二进制都要改格式，两项一起升；真实环境装的 0.2.0 读新包会提示版本不符，验收后重装（另问）；DazBlenderMCP 跟着改。没选“不改格式”（只发姿势时照旧导出整个人物，包的大小不变）。
   - 第 14 项三块都做：Rigify 骨架上挂衣服、只发姿势和动画、补发滑块组。
   - 精修时删两类脚本：没有命令和文档引用的测试脚本，和 DazScriptServer 的探测脚本；30 个 `probe_*.dsa` 保留。
19. 15.3 的两处偏离（2026-12-08，用户在对话里选择）：
   - 顶点“用 float64”：Daz 导出的静止形状有 10966 个值不是精确的 float32（JS 里用 double 算出），G9 顶点存 float32 时导入后 721 个顶点坐标、27503 个形态键坐标差 1 个 float32 步长，过不了“导入结果逐位相同”；只有顶点存 float64（G9 包多约 0.5 MB），形变增量、权重、UV、下标照规划用 float32/uint32（实测无损）。没选“照规划全用 float32、验收放宽到 1 个步长”。
   - 包体积“只算交换数据”：G9 测试包 80.3 MB 里 28.9 MB 是 Daz 生成的眼睛贴图 PNG，二进制化不改它们；“降到 1/3 以下”按 objects（交换数据）算，贴图另列。没选“整个包都要 1/3 以下”（要另想办法压贴图，超出 15.3）。
20. 第 16 项开工时问的几件事（2026-12-08，用户在对话里选择）：
   - 首发版本“0.3.0”：0.1.0、0.2.0 只在本机试装过，CHANGELOG 的 0.2.0 改标“没有公开发布”，AGENTS.md 的“第一版 0.1.0”改掉。没选“1.0.0”。
   - 仓库名“ferry-3d”。没选 `ferry-figures`、`ferry-character-bridge`、`ferry`（重名多）。
   - 提交邮箱“改成 noreply”：第一次推送前把本地历史里的作者和提交者邮箱改成 GitHub 的 noreply 地址（哈希会变，规划里记的哈希对照更新）。没选“保持现在的邮箱”。
   - 发布设置只选“开不可变发布”（先建草稿 Release、传文件，再发布；仓库设置由用户打开）；不做代码签名，暂不发布告。
21. 第 15 项验收“DAZ 写文件不超过 2 秒”的口径（2026-12-08，用户在对话里选择）：不算 DAZ 自己合成贴图的时间（写出阶段的 materials 部分，G9 会话第一次导出 0.71 s，任何导出方式都要花）；G9 第一次 2.59 − 0.71 ≈ 1.88 s，第二次 1.65 s，都达到。没选“按第二次导出算”和“继续压缩”（`getNumAffected` 提前结束有无声丢权重的风险；C++ 批量读要推翻“导出只用 DAZ Script”）。同日用户同意把 0.3.0 装进真实环境，补跑 14.2 验收 3。
22. 源文件许可头（2026-12-08，用户在对话里选择）：写进规划“加成 16.4”（没选单列成新的一项）；版权行“两者都写”，即 `Copyright (C) 2026 Dean20030514 and Ferry contributors`（没选只写 `Dean20030514` 或只写 `Ferry contributors`）；范围“一起加”：Python、DAZ Script、C++ 之外，`CMakeLists.txt`、`.def`、`install.cmd`、`uninstall.cmd`、`daz_run.ps1` 也加。
23. DAZ 导出控件和形变阶段提速（2026-12-08，用户在对话里选“好，在这里做”）：把 15.4 的提速做法用到控件和形变两个阶段，规划外加做，记为 15.5；导出内容必须不变。
24. 第 17–21 项（2026-12-08，用户在对话里选择）：
   - 本轮任务：精度修正四项（“多 UV 集”“关节限位”“姿势预设翻倍”“Rigify 手部”）和新功能四项（“相机与灯光”“身材滑块可调”“材质更像 Iray”“Blender 衣服平滑防穿插”）全选。规划原有 16 项之外新加。
   - 规划草稿“按草稿做”：顺序、范围和验收照第 17–21 项；没选“另加 Mixamo/BVH 套到 Genesis”和“先只确认第 17 项”。
   - 身材滑块“同意，分阶段做”：推翻 2026-12-06 的“身材滑块保持固定”（第 12 条）；21.0 探测后凭数字再确认 21.1 的范围，21.2 的验收在 21.0 之后定。没选“只做 21.0 探测”和“本轮不做”。
   - 交换格式“合并升一次到 0.12”：第一个改格式的子项时升，本轮其余改动都进 0.12，插件版本 0.4.0（发布另问）。没选“在 0.11 里加可选字段”。
   - Blender 5.3.1：用户选“下官方安装包、用户点 UAC”；核对时发现本机 Blender 5.3 已于 2026-12-08 03:53 装成 5.3.1（卸载记录 5.3.1），没有下载安装。
25. 18.2 没达到的三项验收（2026-12-09，用户在对话里选择）：先选“先再试睫毛”（EEVEE 专用输出按 AO 压暗，G9 1.37、G3 1.66，仍不够，没改导入器），再选“接受，做第 19 项”：(a) EEVEE 睫毛 1.66–1.96、(b) EEVEE 下半透明 PBRSkin 样板的高光部分 1.16–1.52、(c) PBRSkin 10 mm 薄板 Cycles 0.86 按偏离接受，原因是 EEVEE 的引擎限制（a、b）和查不到原因的薄板差距（c），见 18.2 的“没达到”。没选“加 AO 但仍记偏离”。
26. 19.1 的偏离（2026-12-09，用户在对话里选择）：先选“先补全部相机选项”，偏离 (4) 改为补做 `allCameras`（见 19.1）；再选“接受，做 19.2”：(1) 合成投影容差 2e-3 像素（单精度）、(2) 自动适配的对照改为横图自动适配和竖图水平适配、(3) 裁剪固定 0.01–10000 m、(5) 往返和回 DAZ 再渲染留到 19.3，按偏离接受。
## 待答问题

1. （已答，见“已答复”第 20 条）GitHub 仓库名：`ferry-3d`。
2. （已答，见“已答复”第 24 条）第 17–21 项的草稿、身材滑块、交换格式、Blender 5.3.1。
