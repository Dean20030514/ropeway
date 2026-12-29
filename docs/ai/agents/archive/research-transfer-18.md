# 调研第三部分第 18 节：第二轮：25.2、29.2、第 30–32 项，候选第 16、17 条（2026-12-17）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了 25.2+29.2、30、31、32 和候选第 16–18 条（plan.md “已答复”第 48 条）。四路只读子代理（29.2/25.2；30；31、32 和候选 17；候选 16），没开浏览器、没克隆、没跑 DAZ 和 Blender。X 只用网页搜索，四路的 `site:x.com` 都是 0 条；
可以自己搜的词：“blender foreach_set slow”“pyo3 blender extension”“genesis 9 mixamo foot sliding blender”“Daz Studio Smart App Control plugin”“daz geograft morph blender”。12-17 以来四个方向的新需求都是 0（DAZ 论坛 Blender 版块最后活动 12-05；DazToBlender、daz-script-server、Diffeomorphic 的 issue 12-16 以后没有更新）。

29.2（读写核心换 Rust）：

- PyO3 0.30.1 在 abi3（3.11 起）下能实现缓冲协议（`__getbuffer__`），但没有安全的零复制 memoryview 辅助（issue #5871 开着，PR #5937 2026-08 关闭未合并）；`PyBytes::new_with` 分配一次并先填零，再由闭包写入。0.30.0 把 `PyBuffer::as_slice` 标为不安全、弃用（#6381）。
- Blender 的 `foreach_set`/`foreach_get`（`bpy_rna.cc`，5.2、5.3 与 main 相同，读源码，没实测）：只认既是缓冲又是序列的对象，长度取 `PySequence_Size`，格式的第一个字符要和属性的类型完全一致才走整块复制，否则逐项写入（不报错）。所以 `bytes` 要用一维的 `memoryview(b).cast('f')` 之类交过去；`'<f'` 这种带前缀的格式也走慢路径。
- 无符号属性（`MeshLoop.vertex_index`、`MeshPolygon.loop_start`、`loop_total`、`material_index`、`MeshEdge.vertices`）要 `'I'`。Blender #167412（2026-11-30，开着）：有符号的缓冲写无符号属性走逐项路径，约慢 300 倍；Windows 上 numpy 的 int32 报 `'l'`。仓库里 `importer.py` 给这几个属性传的是 `array("i")`，`bake.py`、`hdshape.py`、`hair.py` 用 `np.int32` 接 `foreach_get`：结果对，只是慢（读源码推断，没测）。
- 建议：Rust 里算好、`PyBytes::new_with` 一次复制返回；Python 一侧一律一维 `memoryview(...).cast(<字母>)`，`co`、`vector`、UV 用 `'f'`，无符号的网格属性用 `'I'`，INT 属性用 `'i'`，加一个按表核对每个字段格式字母的测试（写错字母时变红）。1106 个形态键逐个生成、写完就丢，一次全生成会让峰值内存变高（验收要求不高于现在）。`__getbuffer__` 先不做（要写 unsafe，只省一次复制）。
- JSON：serde_json 1.0.157 开 `float_roundtrip` 逐位准确；simd-json 不保证浮点数逐位相同，不用；jiter 0.21.0、sonic-rs 0.5.12 没核实。12-17 测到的“只解析 JSON 时 Rust 慢”（0.053 对 0.023 s）多半花在把 `Value` 建成 Python 对象上，不是解析；不加依赖的办法：Rust 在 `Value` 上校验，Python 的记录仍由 C 实现的 `json.loads` 建，要测。
- 做法相同的先例：lasa01/Plumber 1.2.1（2026-06，PyO3 abi3）把 `.pyd` 直接放在扩展文件夹里，`unregister()` 时把载入的 `.pyd` 改名移开，解决 Windows 上更新扩展时文件被锁（Blender 重装扩展前先改名旧目录，有文件开着就失败，#128175；wheel 的 `.libs` 被锁另有 #165623）。

25.2（扩展组装换 Rust）：Blender 的 `extension build` 把文件放在 zip 根下、没有目录项、跳过链接、deflate 9 级；安装时接受根下或一层文件夹里的清单，平台不符时拒绝，`zipfile.extract` 逐项核对 CRC（读源码）。仓库里的 `xtask/src/zip.rs` 写法（本地头里写大小、不用数据描述符、不用 ZIP64、只给非 ASCII 名字设 UTF-8 标志、没有目录项）与之相容。`--zip` 照旧交给 Blender 校验和打包，与旧脚本一致。

第 30 项（安装器诊断）：

- SAC：注册表 `HKLM\SYSTEM\CurrentControlSet\Control\CI\Policy` 的 `VerifiedAndReputablePolicyState`，0 关、1 开、2 评估（只查不拦），微软文档 2026-09-21 写明；`citool.exe -lp` 也能看。KB5079391（2026-03）起关掉后能再打开，文字里不再写“关掉后不能再开”。`Get-MpComputerStatus` 的 `SmartAppControlState` 只在第三方页面出现，不用。
- 代码完整性日志（`Microsoft-Windows-CodeIntegrity/Operational`）：3077 拦下、3076 只记录（评估模式）、3033 校验失败（随 3077）、3089 签名信息（没有文件名）；字段 `File Name`（`\Device\HarddiskVolumeN\…` 形式）、`Process Name`、`PolicyName`。参考 openai/codex 的 `doctor`（Apache-2.0，2026-08）：XPath 按事件号和时间筛，文件名在程序里比；读不到日志时报“查不了”。普通权限能不能读这个日志没核实，真实环境只读跑那次用 `wevtutil gl` 看。
- DAZ 日志：`%APPDATA%\DAZ 3D\Studio6\log.txt`（实例是 `Studio6 [名字]`）。本机 6.26.2026.30901 的原文：载入成功 `dsp_DazBlenderBridge.dll successfully loaded`，此外有 `is manually disabled`、`is disabled by evaluation condition`、`skipped`；版本不对时 `cannot be loaded - it was made for an unsupported version of Daz Studio`（daz-script-server #45）。被代码完整性拦下时写什么没查到。只看最后一次启动、按 DLL 全名匹配。
- Blender 扩展装没装看 `extensions/user_default/dbb_bridge/blender_manifest.toml`；启没启用只记在 `config/userpref.blend`（不压缩，`bAddon.module`，约 120 行 Rust 能读）。没有偏好文件即出厂设置，没启用；Blender 开着时可能还没存。
- DazBlenderMCP 的安装器（它的第 29b 项）已有读 SAC、读事件、时间换算的函数，照写法另写一份。和规划的出入：第 30 项写“哈希与安装记录是否一致”，但 `install.json` 只记插件的路径，没有哈希（`packaging/installer/src/installer.rs:804`），现在的 `status` 是拿发布包里的 DLL 比。

第 31 项（Geograft 形变跟随宿主；DS 6.26 SDK 文档只读核对，没摘录）：

- auto-follow 是加法：跟随值 = 宿主值 − 默认值，再受限位和控制器约束，所以值 1 时可能被夹住，看不出叠加，要用 0.25、0.5 测。
- 跟随有两种模式（`DzSkeleton.FollowMode`）：`FollowAuto` 复制同名属性的值，`FollowRedirect` 把跟随者自己的 ERC 输入临时指向宿主的同名属性；G9 移植物用哪种没查到。Platinum Palace 有移植物和宿主同名的形变和经 ERC 驱动两边的“预设”控制器（Diffeomorphic #124，2026-11）。
- 调研建议把做法 A 换成更一般的规则：先设宿主、`processEvents()`，再把移植物形变的原始值设成 `原始值 + 目标值 − getValue()`（`dbb_import.js` 对骨骼通道已经这样做）；只有 auto-follow 时它就等于 A 的“设 0”。这是对规划做法的改动，要用户定。
- 实测时加探：每个移植物的 `getFollowMode()`，形变的 `getFollowValue`、`isDynamicallyAutoFollow`、`getAutoFollowTargetUri`、控制器数；`getValue()` 包不包括跟随值；存进临时内容目录再载入后的值和跟随关系。

第 32 项（不靠 DLL 的接收端）：

- 12-05 的定时器探测失败，原因多半是脚本结束时 `connect()` 建的连接被释放，不能说明定时器被回收。`DzCallBack` 属于 `DzCallBackMgr`，脚本结束后还在；`setConnection(sender, signal, garbageCollect)`、`setScript(文件, false)`、`setBlockedDuringSceneLoad`、动态属性都能用。从文件跑的回调每次是新的模块，要跨次保存的状态放在回调对象上；`setScriptFunction` 的闭包在启动脚本重跑时有风险。
- 脚本能查的忙碌状态：`App.hasActiveModalWidget()`、`progressIsActive()`、`backgroundProgressIsActive()`、`Scene.isLoading()`、渲染中、`App.isClosing()`；查不到弹出菜单和忙碌光标（插件的 `uiBusy()` 查这两样），所以比插件少判一些。
- 重入：定时器会在嵌套的事件循环里触发（DazBlenderMCP 测到渲染中触发），每次进来先停定时器、`finally` 里再开，再加一个动态属性标记。死锁只在跨线程调用时出现，在 GUI 线程的回调里直接调 `link.handleClaimed` 避开。（2026-12-23 更正：不对。别人记录的死锁是主线程上脚本套脚本：外层脚本在渲染，进度条处理事件时又起了一个脚本，等同一把锁。DS4 上实测过，DS6 上不知道。）
- 开销：`dbb_link.js` 为了 5 个小函数要载入 3542 行的 `dbb_export.js`；每 500 ms 一次时应先用 `DzDir` 看收件箱，有请求才载入。判断插件在不在：`App.getPluginMgr().findPlugin(...)` 的状态，加上在场文件。没找到只靠脚本轮询的先例，也没有 CPU 和稳定性的数字。
- 实测才知道的：挂在主窗口下的 `DzTimer` 脚本结束后还在不在；别的脚本跑着时回调会不会推迟；CPU 和延迟；开着定时器时 DAZ 能否正常关闭。

候选第 17 条（DAZ Script 的重复）：`require()` 在一次运行里每个文件只载一次（不管路径怎么写），`DzScript.execute` 起的脚本另有一份缓存，载入时抛错的模块不缓存；模块状态不跨运行。合并的风险：模块级的状态会变成共用（`dbb_export.js` 有 `let keyJournal`），合并的辅助函数必须没有状态；用“旧导出器”做对照的测试只复制单个文件，`dbb_export.js` 引用同目录的新模块后要复制整个文件夹；升级时旧版独有的文件留下（候选 14 的清理）要确认安装记录列了新文件。建议先把 `dbb_link.js` 用的 5 个函数挪进一个小模块，`dbb_export.js` 照旧导出同名函数（DazBlenderMCP 调它的公开名字），第 32 项也受益。

候选第 16 条（脚步锁定）：

- 现有做法：toyxyz（GPL-3.0-or-later，0.4.38）不按时段检测着地，逐帧把目标脚踝放到源脚踝按同一比例缩放的位置，再加“脚不入地”；Bulletproof-Retarget（清单写 GPL-3.0，仓库没有 LICENSE，只借思路）抬高骨盆防穿地；Diffeomorphic retarget_bvh、Rokoko、Expy Kit 都没有；Unreal 的 Speed Planting 按源脚的速度低于阈值时钉住 IK 目标，用弹簧放开。
  按时段锁脚的开源实现：kinesia（CC0-1.0，2026-12：最低点 < 6 cm 且速度 < 0.9 m/s、中值滤波、锁在这段的平均位置、漂移超过 10 cm 不锁、修正最多 15 cm、0.15 s 线性过渡）、Holden Motion-Matching（MIT）。算法：Kovar 等 2002 “Footskate cleanup”（脚跟、脚掌分开约束，三次过渡，解析的两段 IK）。
- 合 Ferry 的做法（第 27 项“不留辅助骨骼”的规则）：只绕膝盖铰链改小腿角、转大腿对准、绕髋到目标的连线扭转保持原来的膝盖平面，脚给公式算出的世界朝向；把这些当成 `motion.py` 里的目标世界旋转，之后 G8 的扭转拆分和 G9 的公式修正照旧。
- 可测的指标：着地帧脚的水平速度、入地深度、和源动画的距离。合成测试：生成已知脚印和着地帧的走路 BVH。
- 需求：和 DAZ 相关的约 1 处（第 16 节已数），GitHub 0。调研建议先测现在的滑步有多大，不到约 1 cm 就不值得做。按全局约定，检测和 IK 的计算放进 `crates/dbb-format`（Rust），`motion.py` 只留调 `bpy` 的部分。
