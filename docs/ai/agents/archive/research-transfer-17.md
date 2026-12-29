# 调研第三部分第 17 节：增量调研、候选第 5、9、15 条、Rigify IK 的实测（2026-12-17，第 26–29 项推进前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了 26 → 27 → 28 → 29，并要先为候选第 15、9、5 条起草范围和验收（“已答复”第 40 条）。方式同上：两路增量调研（GitHub；平台、论坛和 X），再三路候选专项，全程只读，没开浏览器、没克隆。X 只用网页搜索（`site:x.com` 只返回 daz3d.com 的页面，记 0）；Reddit 关键词同第 16 节，另加 “daz iray look blender cycles”。

增量（自第 16 节）：

- 版本都没变：DAZ 公开版仍是 6.26.2026.30901；Blender 最新 5.2.6、5.3.1，没有 5.2.7、5.3.2，5.4 alpha 12-16 以来没有碰骨架、IK、Rigify、BVH/FBX 导入、扩展、wheel 或定时器的提交（只有动画内部的 animfilter 改造和清理关键帧的修复）；Python 3.15.3、Rust 1.100.1、serde_json 1.0.157、flate2 1.1.11、windows-sys 0.101.0 不变；gh 2.108.0（本机 2.106.1）；CI 的 action 和 ubuntu-26.04 镜像都是最新。
- GitHub：只有 daz-script-server PR #92（12-15）：渲染前记下渲染类型、渲染器和视口相机，覆盖后在 `finally` 里还原，可供我们插件的脚本执行参考。Diffeomorphic（最后推送 12-10）、retarget_bvh（12-05）、官方桥（2025-09）、cc_blender_tools（#426 与我们无关）、orbis、Rokoko 都没有相关变化。toyxyz 和 CloudRig 的仓库名猜错（404），没查到。
- SAC：没有官方变化；新增 Anki 26.09.3、ST Edge AI Core 两处未签名 `.pyd` 被拦（CodeIntegrity 3077），同第 16 节的模式，仍只有签名或关掉 SAC。
- 需求（12-16 以后几乎没有新帖，DAZ 论坛 Blender 版块最后活动在 12-05）：DS6 用的 DAZ→Blender 桥约 3 处、Mixamo/BVH 套到 Genesis 4 处、Rigify 与 MHX 的 IK/FK 3 处、Geograft 形变跟随宿主 3 处、衣服穿插 2 处、Blender→DAZ 形变 1 处、头发和灯光回 DAZ 0。Diffeomorphic 开发者在论坛说 Rigify 要先把四肢预弯（“optimize pose for IK”），MHX 不用（discussion/637286），与下面第 26.1 项的实测相合。

候选第 15 条（安装器诊断）：日志位置、PR #91 的 `verify.py` 的思路（AGPL，只借思路）、SAC 的注册表值 `VerifiedAndReputablePolicyState`、CodeIntegrity 事件 3077，以及 DazBlenderMCP `installer.rs` 里能复用的函数；草稿在对话里，用户确认后再写进规划。

候选第 9 条（Geograft 形变跟随宿主）：

- DAZ 的 auto-follow 是加法：跟随者的值加上（宿主值 − 默认值）。Ferry 在移植物上写同名的 auto-follow 形变；2026-12-05 记下的“不跟随”多半是因为 `dbb_import.js` 载入时把每个形变（包括移植物自己的）都设成包里的值，`load_graft.dsa` 只把宿主的设成 0：移植物自己 1 加宿主 0 还是 1。潜在问题：值 0.5 时移植物可能叠成双倍（验收只用了 1.0，夹紧把它盖住了）。
- DAZ 自带的 G3 生殖器 28 个形变全是 auto-follow，没有公式；Golden Palace 151/151。
- 建议做法 A：`getFollowProperty()` 指向宿主同名形变时，载入器把移植物自己的值设 0，其余照旧，不改格式。做法 C：移植物没有自己的键时隐藏 Ferry 做的只管接缝的形变。
- 隔离 DAZ 的核对：值取 1、0.5、0.25、0，读 `getValue`、`getRawValue`、`getFollowValue`、`getFollowProperty`、`canAutoFollow`；负向对照：现在的载入器在 0.5 时叠成双倍、`setCanAutoFollow(false)`；在临时内容目录里存了再载入。需求自 2025-09 有 4 个来源（论坛 9392561、9547806，Diffeomorphic #94、#124）。

候选第 5 条（不靠 DLL 的接收端）：

- DAZ 6.26 SDK 文档里的 `DzCallBackMgr`/`DzCallBack` 能在信号触发时（脚本返回之后）运行一个脚本文件；我们以前的 `probe_timer.dsa` 只试过 JS 函数，没试过这个。
- 做法 B：`DzCallBack` 加挂在主窗口下的 `DzTimer`（防回收），每 500 ms 跑一次 `dbb_listen_tick.dsa`（防重入、模态框、进度条、载入中都跳过），每 5 s 写一次在线状态，每次认领一个请求，交给 `link.handleClaimed`；插件已载入或回调已存在时拒绝启动；“停止”脚本删掉回调。做法 A（退路）：`processEvents` 循环加停止文件、`aboutToClose`、`App.isClosing`；风险是 DAZ 关不掉（论坛 8113621）、嵌套 `DzScript::execute` 死锁（daz-script-server `MainThreadCall.h:70-75`）。
- 待定：没有 DLL 就没有 File > Send To 菜单项；在线状态没有取进程号的接口（改 SPEC “Mailbox” 会影响 DazBlenderMCP）；不经 `StartupScript.dsa` 自动启动。
- 测试计划：`tests/daz/probe_callback.dsa` 经 `cargo xtask daz-run --instance Callback`，`DBB_SCRIPTS` 指向不存在的文件夹，`DBB_MAILBOX`/`DBMCP_MAILBOX` 指向草稿目录，`DBMCP_LISTEN=0`；负向对照是不挂父对象的定时器；量时间、CPU、内存，试嵌套执行、Blender→DAZ 来回、`MainWindow.close` 10 s 内退出、插件在听时拒绝。SAC 在本机关着，测不了。

第 26.1 项的实测（合成人物，Blender 5.2.6、5.3.1；数字和事实写在 `platform-facts.md` “Rigify and Daz animation”，记录在 `history.md`）：

- 根因不在第 16 节列的六种机制里，而在 Ferry 自己的 `_align_ik`：第一个 IK 控制器（`upper_arm_ik`、`thigh_ik`）挂在 `MCH-*_ik_swing` 下，后者朝向链的目标；先设第一个控制器、后放主控制器时，它从前面那些帧的关键帧留下的目标位置起步，随机动画上关节最多差 9.8 cm，同一段动画再转一次又落到别处。先放主控制器后修好，撤掉修复时测试变红。
- 剩下两类都来自 Blender 的旧 IK 求解器从 IK 前的姿势起步：链接近伸直时停在近处（弯 0.02° 的膝盖 0.099 cm）；姿势往静止弯曲的反方向弯时可能停在伸直处（45° 随机幅度下 60 帧有 1 帧，肘弯 61°，差 15 cm；15° 幅度 120 帧没有）。试过预弯 5°、15°、30°（30° 在 180 帧里没有这种帧，但源动画也是在预弯的骨架上做的，而且会改变所有骨架）、按 FK 的弯向预判、停滞时把第一个控制器转半圈，都没有保留，待用户定。

第 27 项开工前的专项（2026-12-17，接着第 16 节的预研；两路只读子代理：GitHub 源码，论坛和 X；没开浏览器、没克隆）：

- X：`site:x.com` 的网页搜索 0 条。Reddit 不让自动访问，可以自己搜：“mixamorig1 blender”“genesis 9 mixamo fingers”“daz bvh twist bones arms broken”“diffeomorphic retarget shoulders”。
- Diffeomorphic retarget_bvh 的细节：校准矩阵 `aMatrix = srcRot_T⁻¹·trgRot_T`，两边的 T 姿势来自固定的表；按大腿长度缩放；`FixGenesis38` 把欧拉 Y 的 F 曲线从 `*Bend` 挪到 `*Twist`；前缀用正则 `^mixamorig\d+:` 去掉。Rokoko：辅助骨骼加 COPY_ROTATION 再烘焙，按髋高之比缩放。
- 论坛上的坑，按出现次数排：肩膀和 Bend/Twist；手指和拇指；比例和髋高（滑步）；两边静止姿势不同（T 和 A）；根运动；DAZ 的关节限位；Mixamo 的前缀；回传 DAZ。
- 新出现的：GitHub 上 Bulletproof-Retarget（11-03）、toyxyz-blender-retargeter（11-12）；renderhub 上付费的 “Animation Bridge”（2026-08）。都没读源码。
- 据此定的做法：用户批准逐帧直接算、参考姿势对齐源的静止方向（history.md “已答复”第 44 条）。Bend/Twist 按转动本身拆成摆动和绕骨骼轴的扭转，扭转放到 `*Twist` 上；DAZ 骨骼的欧拉顺序都是先转 Y，这时和 `FixGenesis38` 挪 Y 曲线的结果一样。缩放用髋高之比（Rokoko 的做法），不用大腿长度。实测结果和 Blender 的 BVH、FBX 导入器的行为见 `docs/ai/agents/platform-facts.md` “Motion files”。
