# 调研第三部分第 16 节：Rust 安装器和开发工具、Mixamo/BVH、Rigify IK、需求统计（2026-12-16，第 22、25–29 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了第 22 项 Rust 安装器、候选第 1 条 Mixamo/BVH、候选第 11、13 条精修、Rust 候选 R2（R2 → R4 → R3 排进规划）。方式同上：先四路通用调研（平台和依赖、GitHub、论坛和 X、Rust 可行性），选定后再两路专项（Mixamo/BVH、Rigify IK），全程只读，没开浏览器、没克隆。X 只用网页搜索（`site:x.com`，窗口内仍没有结果）；
Reddit 不让自动访问，可以自己搜：“diffeomorphic blender 5.3”“daz to blender bridge daz studio 6”“genesis 9 mixamo blender fingers”“daz smart app control plugin”“daz geograft morphs blender”“export blender animation to daz studio”“genesis 9 rigify mhx”。YouTube、B 站、知乎在窗口内也没有搜到相关标题。

平台和依赖（自第 15 节以来）：

- DAZ：没有新版。更新记录 12-03 后没改，最高仍是私有通道的 6.26.2026.33617；论坛的正式版帖子把 30901 叫 General Release，文档首页仍标 Public Beta。SDK 页面没变（6.x SDK BETA，Qt 6.10）。daz-script-server 的 #46/#47（11-11）记下：DS 6.26 只加载用 `DZ_PLUGIN_SDK_VERSION_TAG()` 编的插件，6.25 与 6.26 的 SDK 不重叠，一个 DS6 二进制不能两边都用（我们的插件按 6.26 SDK 编，已实测能加载）。
- Blender：5.2.6 于 2026-12-15 发布，linux-x64 的 sha256 为 `cb46b4a3f2cb033e4a1813d024ca5b184bd8738194e5aca8e6d313cd8a4cde4e`，相关的只有一处修复（7ff2de0bb2，骨骼集合层级无效时崩溃），没有 Python API 改动；本机和 CI 都还是 5.2.5。5.3.2 没出。5.4 alpha 自 12-07：新的 `armature.edit_bones.clear()`（Rigify 原地重新生成改用它，行为应不变）；渲染结果和查看器图像不再在 `bpy.data.images` 里；`BYTE_STRING` 要 bytes；扩展清单、wheel、`extension install-file`、定时器都没改；自带 Python 仍是 3.13.13。
- 其他：Python 3.15.3、Rust 1.100.1、Qt 6.10.3（6.10 最后的开源版；6.12.1 最新）都没变；gh 有 2.107.0（12-10）、2.108.0（12-16），本机 2.106.1；CI 的三个 action 和 ubuntu-26.04 都是最新。Smart App Control 和 SmartScreen 没有官方变化；cpython#163511（12-11）、unsloth#22805 都是 SAC 拦下未签名的 DLL 或 `.pyd`（CodeIntegrity 事件 3033、3077、3089、3118），Steinberg 论坛说云端判定会变，同一个 DLL 可能今天能载、明天不能。

竞品和新项目：

- Diffeomorphic 5.3.0（11-26）之后没有新版本，维护者在论坛说不再加功能；GitHub 上 12-10 后没有提交，#133（G8.1 的 HD 导入缺 UV 时皮肤发白）未修。retarget_bvh 12-05 的 1a97054 处理 Mixamo 带数字的前缀（`mixamorig\d+:`，`utils.py` 的 `stripMixamoNumber`），修了手指不动（import_daz#131）。官方桥没有动静（#238 无回复）。cc_blender_tools #425（12-12）：角色旁边的 `.json` 能经 `exec_var_param` 执行任意代码，开发分支已去掉 eval/exec。
- vysokyj/orbis（Rust，DAZ 场景转 Octane，12-14 有推送）：Rust 程序做转换，DAZ 端只装一个内容库脚本；`baseResolution()` 在取 `getCachedGeom()` 之前做两轮 `processEvents()`、`finalize()` 和 `forceCacheUpdate(node, true)`，否则鞋子会离脚 11 cm（orbis #51）；笔记里有 Iray 暗角（线性 × cos(θ)^v）和 Burn Highlights（按 Rec.709 亮度，之后再做 Crush 和 Gamma）的换算，可供候选第 4 条参考。
- daz-script-server PR #91（12-15）的安装器：认出 DS4/DS6 的安装、先查 DAZ 关着和目录可写、按 GitHub 附件摘要校验 SHA-256、事务式安装（备份放在 `plugins` 外面）、能回滚和 `--dry-run`、装完读 DAZ 的 `log.txt` 确认插件已载入。
- 其余新仓库是 AI 生成的 FBX 管线或疑似恶意的诱饵仓库，没有打开。

需求（2025-09 至 12-16，按不同来源数；DAZ 论坛 12-01 以来搜到 32 帖、约 9 个与 DAZ↔Blender 有关的话题）：

- Mixamo/BVH 套到 Genesis 再回 DAZ：论坛约 15 处（12-01 以来 3 处：Diffeomorphic 的 BVH 重定向丢手指、G9 + Mixamo 走路加姿势后滑步、Blender 动画在 DAZ 里不播放），GitHub 3 处。是候选里最多的。
- 桥的安装和版本问题：论坛约 15 处，GitHub 约 5 处；“宿主程序一升级插件就坏”GitHub 12 处以上。
- 插件加载不了、SAC：论坛 8 处（多是 DAZ 和 DIM 本身被拦，只有一处说 Studio 插件被拦且不能排除插件目录），GitHub 约 6 处。
- MHX/Rigify 变形约 9、头发约 9、Geograft 形变跟随宿主（论坛、GitHub 各 4）、眼睛和皮肤材质约 6、形变回 DAZ 约 6、HD 约 5、游戏引擎导出约 4–6（2026-12-29 更正：至少 13 人经 Blender 送进引擎，见第 24 节）、衣服平滑约 5（多是旁及）、aniBlock 和材质动画约 4、身材形变慢 1–2、面捕 1；灯光回 DAZ 和色调映射都是 0（Matronius 的付费插件能把灯光发回 DAZ，但只支持 Blender 4.0–4.3）。

Rust（第 22、25、28、29 项）：

- 版本（crates.io、PyPI，12-16）：serde_json 1.0.157、windows-sys / windows 0.101.0、flate2 由开工时查、maturin 1.16.0、PyO3 0.30.1、cxx 1.0.206、Corrosion 0.6.1。DazBlenderMCP 的 Rust 程序只用 serde_json、flate2、windows-sys（它的人类裁决），它的 `rust/src/installer.rs`（2900 行）已做了提权、找进程、读注册表、调 Blender 命令行和控制台输出，它的第 36 项正把 `tools/` 改成 `xtask`，并写明“Ferry 的 `build_blender_ext.assemble()` 照旧经 Python 调”。
- 安装器：exe 清单用 asInvoker，只为复制 DLL 以 `ShellExecuteExW` 的 `runas` 重启自己（整个以管理员运行时，别的管理员账号点 UAC 会把扩展和 `%LOCALAPPDATA%` 的记录装进那个账号）；控制台上 Rust 经 `WriteConsoleW` 输出，中文不受代码页影响，重定向时是 UTF-8。SmartScreen 只查从资源管理器启动、带网络标记的文件，新的未签名 exe 没有信誉；SAC 开着时未签名的 exe 和 DLL 都被拦。
- Blender 扩展带 wheel：清单写 `wheels` 和 `platforms`，一个 zip 能同时带 Windows 和 Linux 的 wheel；Blender 装下所有平台和 Python 标记相符的 wheel、不挑选，所以每个平台只放一个；用 abi3 可跨 Blender 的 Python 升级。已有 PyO3 扩展（splashsurf、bdk_addon、QuadLoom、rust-blender-mcp）。问题：Windows 上 Blender 开着时 `.pyd` 被锁，更新会失败（#77837、#128175，修复 PR 没合并）；SAC 拦未签名的 `.pyd`。PyO3 0.22 起单次调用不比 Python 慢，但列表与 Vec 互转很贵（约 250 万元素要 10 s），要整块的缓冲接口才有收益，没找到公开的对照数字，要自己测。
- DLL 里链 Rust：`cxx` 加 Corrosion，或纯 `extern "C"`；Debug 也要用发布版动态 CRT（`MultiThreadedDLL`）；Rust 1.81 起 panic 越过 `extern "C"` 直接中止进程（会让 DAZ 退出），要 `catch_unwind`。调研的看法是信箱只有约 200 行逻辑，收益小。

Mixamo、BVH 套到 Genesis（第 27 项）：

- Blender 5.0–5.4 没有自带的重定向（相关的只有 5.0 内置 Copy Global Transform、5.2 的 Ctrl+L 复制约束、5.3 的骨骼世界空间动画复制粘贴）。BVH 导入器（`import_anim.bvh`）有 `global_scale`、`frame_start`、`use_fps_scale`、`rotate_mode`（默认 NATIVE），骨骼指向子骨骼，零长骨骼会被拉长；5.0 起 action slot 都叫 “Slot”。
  FBX 5.0 起默认是 C++ 的 ufbx 导入器 `wm.fbx_import`（`global_scale`、`ignore_leaf_bones`、`use_anim`，没有自动骨骼朝向和轴向设置，单位和轴向换算放在根物体上）；旧的 `import_scene.fbx` 在 5.3 仍在（“FBX (Legacy)”，有 `automatic_bone_orientation`）。
- Diffeomorphic retarget_bvh（GPL-2.0-or-later，5.3.0 build 94，12-05）：两边都摆成 T 姿势，记下每根骨骼的常量 `aMatrix = srcRot⁻¹·trgRot`，每帧 `trg = src·aMatrix`，再经父骨骼和静止矩阵换到局部空间，只打旋转键，根骨骼另打位置；按大腿长度比缩放源骨架；`known_rigs/` 里 34 张骨骼名表（genesis9、genesis3（G3/G8）、mixamo、cmu-mb、cmu-daz 等），G9 表映射手指 1–3 节、不映射扭转骨骼，G3/G8 把绕 Y 的扭转从 `*Bend` 挪到 `*Twist`；FBX 走旧导入器；没有脚步锁定，作者说肩膀是已知问题。
- Rokoko Studio Live（LGPL-3.0，1.4.4，11-12）：建朝向等于目标静止朝向的辅助骨骼、挂在源骨骼下，目标骨骼用世界空间 COPY_ROTATION，根骨骼加 COPY_LOCATION，再 `nla.bake(visual_keying=True)`；按根高缩放；不做 T/A 换算。它的 `tests/test_retargeting.py` 在无头 Blender 里把骨架套回自己，要求第 1、30、60 帧每根骨骼局部旋转差 < 1°。另有 Mwni（驱动器，`diff⁻¹·M·diff`）、toyxyz（约束，T/A 参考姿势可调，烘焙后核对与求值姿势一致，可选原地）、Expy-Kit（GPL-3.0-only，有 `Daz_Genesis_8` 预设）。
- 骨骼名：Mixamo `mixamorig:Hips`、`Spine`/`Spine1`/`Spine2`、`LeftShoulder`、`LeftArm`、`LeftForeArm`、`LeftHand`、手指 `LeftHandThumb1-3` 等、`LeftUpLeg`、`LeftLeg`、`LeftFoot`、`LeftToeBase`，前缀可以是 `mixamorig`、`mixamorigN:` 或没有；CMU 有 `Hips`、零长的 `LHipJoint`、`LowerBack`、`Neck1`、`LThumb`；DAZ 风格的 CMU 是 `hip`、`abdomen`、`lCollar`、`lShldr`。
- 坑：不带皮肤下载的 Mixamo 没有绑定姿势，静止姿势就是文件里的姿势；论坛常说骨架缩放 0.01（厘米），新导入器下没核对；根运动在 Hips 上，“In Place” 不是每段都有。DAZ 用户的现状：DAZ 的 BVH 骨骼表存在注册表里没法分享；G9 姿势导出 BVH 再导回会变形（非扭转的旋转落到扭转骨骼上，2025-09 论坛，没有解答）；常见抱怨是肩膀、手和手指、比例不同造成的滑步、T 和 A 姿势。
- 可测的指标：同一骨架套回自己的旋转差（Rokoko < 1°）、烘焙结果与求值姿势一致（toyxyz）、手腕和脚踝的位置差、关节位置误差除以身高、着地时脚的水平速度。合成测试：用 Genesis 比例的骨架按已知旋转生成 BVH 再套回；源 T 姿势、目标 A 姿势时手臂的世界方向不变；G8 的扭转只落在 `*Twist` 上。
- 测试数据：Mixamo 允许用在作品里，但原始文件不能再分发（2022 年 Adobe 员工帖，现行条款页 403，没核对）；CMU 的条款没核对。只在仓库里放合成的 BVH。
- 调研给的选项：A. Rust 核心照 Diffeomorphic 的算法；B. Blender 里用约束加烘焙（Rokoko 式）；C. 先套到 Rigify 控制器再用现有转换；D. 只给第三方插件出 G9/G8 映射预设。用户确认的第 27 项按 Diffeomorphic 的校准办法、用 Blender 的导入器、约束和烘焙实现，骨骼名表先用 Python（“已答复”第 39 条）。

Rigify IK 转换的偏差（第 26.1 项；只读了 Rigify 和 Blender 的源码，没查 Ferry 自己的极点代码，所以没能指出根因）：

- Rigify 的做法（main 和 5.2、5.3 分支的肢体代码相同）：IK 链两根骨骼 `ik_stretch=0.1`，前臂除主轴外都锁住 IK，肘部是纯铰链；`pole_angle` 只取 ±π/2；`IK_Stretch` 默认 1.0（LIMIT_DISTANCE 夹紧的影响为 0）；FK 前臂不锁旋转。IK→FK 对齐：手照姿势差复制；极点模式 `match_pole_target` 把极点放在任意垂线上，取 IK 与 FK 上臂的整个四元数角（含扭转），试一次 ±角度取好的，不迭代；非极点模式三分搜索到 1°；缩放容差 1%。烘焙只烘有关键帧的帧。Blender 的 IK 求解器只在迭代前把根骨骼的 X/Z 轴对准极点（不是对准肘部），10 次迭代后角度更新 < 1e-3 就停；拉伸是按 `ik_stretch²` 加权的额外自由度。
- 只在随机动画上出现、DAZ 原生动画上不出现的六种机制：
  1. 关键帧之间的插值：IK 控制器在 IK 父空间里插值，手走直线，FK 的手走弧线；约 50 cm 的臂展在两帧之间摆 40°，中间约差 3 cm。查第 6 帧是不是关键帧，每个整数帧都打键或只比关键帧。
  2. FK 姿势里有 IK 链做不到的转动（离开铰链的前臂转动、反向弯曲）：位置能到，但上臂的滚转必须不同，按上臂朝向配极点会选错摆向（blender-addons#86792 仍开着；CloudRig 只保证“FK 肘部只绕弯曲轴转”时准确）。用只弯主轴的合成帧，再加 5°/10°/20° 其他轴和反向弯曲对照。
  3. 拉伸：随机目标超出臂长时链被拉长，目标够得到时旧求解器也会稍微拉长（#32174）。逐帧记 `upper_arm_ik`、`MCH-forearm_ik` 的 Y 缩放，再用 `IK_Stretch=0` 重跑。
  4. 手臂接近伸直：摆向不确定，极点又只在迭代前用一次，上臂滚转会漂（#64202）。肘部角度 0°–15° 扫一遍。
  5. ORG 链不共面或重新生成后轴不同：只有 `rotation_axis='automatic'` 把 X 轴对到链平面的法线，静止时手臂接近伸直时法线不稳定（G9 的静止手臂是否接近伸直没核对）。对比 ORG 前臂 X 轴和平面法线。
  6. 用了 Rigify 自己的容差：1° 摆向搜索、1% 缩放（54 cm 的手臂约 0.5 cm）、只试一次 ±角度。
- 别的工具：CloudRig 最稳——极点取肩到腕连线上最近的点加肘部偏移、按链长推出，再量 IK 肘部绕该线的扭转、转一次极点抵消，重置上臂缩放，默认逐帧烘焙。MHX（Diffeomorphic `mhx_rts` `fkik.py`）的极点取 FK 平面法线（上臂 Y × 前臂 Y），符号由上臂 Z 轴定，手臂伸直（法线 < 1e-4）时把极点放在肘部。
- 2026-10 以来 Rigify 和 IK 求解器没有会改变这些数字的改动。在 l_upperarm 第 6 帧要记录：是不是关键帧或小数帧、肘部角度和符号、离开铰链的角度、肩到腕距离与臂长之比、IK 骨骼的缩放、IK 手腕到目标的距离。
