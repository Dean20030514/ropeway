# 调研第三部分第 9 节：可调表情滑块（2026-12-06，第 9 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读：GitHub 经 `gh api` 和浅克隆到会话临时目录（读完删除，没进仓库，没装没编），论坛和博客经网页搜索。没有下载 Daz 内容；转载 Daz `.dsf` 的第三方仓库没有打开。本机数字来自 `tests/daz/probe_erc.dsa`（第 6 项）和新写的 `tests/daz/probe_pivot.dsa`。

现状：

- 两个现成工具都停了：Diffeomorphic 5.3.0（2026-11-26）起只做兼容修复，不加功能（[博客](https://diffeomorphic.blogspot.com/)）；官方桥最后一次发布 2024-11、最后一次推送 2025-09，用户说在 DS6 和 Blender 5.1 里装不上（[帖](https://www.daz3d.com/forums/discussion/763981)）。新出的付费工具说明有需求：DazFace Pro（2026-07，表情库、强度、区域遮罩、左右不对称、2D 面板，依赖 Diffeomorphic）、RealFace Rig（2026-11，烘出 52 个 ARKit 形态键）。
- DS6 去掉了 Mimic，DAZ 里没有自带的口型同步了（[DS6 技术要点](https://www.daz3d.com/blog/daz-studio-6-technical-highlights)）。

用户需求（2024–2026，按独立来源数排）：

1. 表情、FACS、口型在 Blender 里和 DAZ 一样（约 13 处）：枢轴移动被丢掉（Diffeomorphic [#118](https://github.com/Diffeomorphic/import_daz/issues/118)）、形变被载入两次导致口型过强（[#9](https://github.com/Diffeomorphic/import_daz/issues/9)）、整批载入时下颌坏掉（[#20](https://github.com/Diffeomorphic/import_daz/issues/20)）、
   牙齿被推后（[#18](https://github.com/Diffeomorphic/import_daz/issues/18)）、双向滑块的骨骼部分只在 0..+1 起作用（官方桥 [#216](https://github.com/daz3d/DazToBlender/issues/216)）。
2. 性能和只载入需要的形变（约 9 处）：几百个驱动拖慢视图，Diffeomorphic 要用户“优化驱动”“禁用驱动”（[博客](https://diffeomorphic.blogspot.com/2025/01/viewport-performance.html)）；形态键每个存整份顶点。
3. ARKit 52 面捕（约 8 处）：Live Link Face、Face Cap 的名字区分大小写；G9 把很多 FACS 并成双向滑块，G8 时代的映射表失效；各项目的 G9 映射表互相矛盾（Diffeomorphic `facs_tools/data/facs/genesis9.json` 与 daz-script-server 的设计稿不一致）。
4. 转 Rigify 后表情还在，脸部骨骼还能手动摆（约 8 处）：官方桥 [#172](https://github.com/daz3d/DazToBlender/issues/172)、[#49](https://github.com/daz3d/DazToBlender/issues/49)（维护者：被驱动的骨骼没法再动画，所以不支持）。
5. 身材滑块在 Blender 里拨、衣服跟随、回传 DAZ（约 8 处）；Diffeomorphic 维护者的建议是身材（actor）形变烘进去，只载入姿势类形变。
6. 好用的控制界面：2D 面板、表情库、分组和搜索（约 7 处）；300 多个 FACS 滑块翻不过来（[帖](https://www.daz3d.com/forums/discussion/comment/9156621)）。
7. 口型同步（约 7 处），Mimic 没了以后更急。

做法：

- Diffeomorphic（GPL-2.0+，读源码 `9db185b`）：每个 DAZ 属性一个用户滑块（骨架物体上的自定义属性，可覆盖）和一个由驱动算出的“最终值”（骨架数据上）；用户自己也说这套 raw/final 不直观。滑块驱动骨骼时用“Make All Bones Posable”：原骨骼改名 `X(drv)` 隐藏，新建同名骨骼 `X`，用 Copy Transforms（LOCAL、Before Original）叠上 `X(drv)`，即矩阵相乘，不是 DS 的按通道相加。表达式全是 Blender 能不经 Python 求值的简单表达式，过长的拆成 SUM 驱动。标准载入关掉 ERC，枢轴（center_point/end_point）移动一律丢掉；维护者认为 Blender 不能驱动骨骼头部，建议把 FACS 烘成形态键（#118）。
- 官方桥：形变是网格物体上的自定义属性驱动形态键，不支持直接驱动骨骼的形变；导出时可以锁住骨骼的 origin/end，相当于压掉枢轴移动。
- MustardUI（GPL-3.0）在 Diffeomorphic 的最终值上再叠一个面部控制板；Diffeomorphic 的 `facs_tools` 把面捕写到用户滑块上而不是骨骼上。
- Blender 5.x：简单表达式支持四则、比较、条件、`min/max/abs/sin/cos/.../clamp/lerp/smoothstep`，不支持 `**`，最长 255 字符；Python 表达式要全局锁。Copy Rotation 的 Add 模式按指定欧拉顺序把分量相加（[API](https://docs.blender.org/api/current/bpy.types.CopyRotationConstraint.html)）；Copy Transforms 的 Before/After Original (Full) 是矩阵左乘、右乘。姿势库只存骨骼变换，存不了自定义属性。5.0 起 `bpy.props` 定义的属性和 ID 属性分开存。5.3（2026-11-10）没有驱动、形态键、自定义属性的破坏性改动。

本机实测（G9 默认角色，DS 6.26）：

- 可见控制按类：脸部（`/Pose Controls/Head/...`，表情、FACS、口型、舌头、眼睛）283 个，驱动 49 个骨骼通道和 371 个形变（共 20.6 万个增量）；身体姿势控制（手、脚、躯干、四肢、颈、胸）106 个，驱动 145 个通道和 14 个形变；身材（`/Actor/...`）193 个，驱动 121 个通道（118 个是缩放）和 272 个形变。每个通道最多 6 个直接输入、链深最多 4 层。
- 枢轴（`tests/daz/probe_pivot.dsa`，run 20261206-011531-Pivot）：143 根骨骼的 origin、end 共 834 个属性有公式，全是 DeltaAdd，没有公式改骨骼朝向。脸部控制在 389 次设值里有 233 次移动关节中心，中位 0.29 cm，最大 2.2 cm（舌头）、1.4 cm（嘴唇）、1.1 cm（脸颊），其中 122 例同一个控制既转骨骼又移它的中心；身体姿势控制只有胸部的 6 个移动中心（最多 0.42 cm）；身材最多 23 cm（腿长比例），整副骨架都动。
- 枢轴移动可以精确换成平移：DAZ 的骨骼变换是 `W_parent · T(c + t) · R · S · T(-c)`，中心 c 移动 Δ 后等于 `W_parent · T(c + t + (I - R·S)Δ) · R · S · T(-c)`，子骨骼跟着同一个矩阵走。Blender 里在骨骼的约束栈上用两根只带平移 ±Δ 的隐藏骨骼做 `T(Δ) · L · T(-Δ)`（Before/After Original (Full)），不用正余弦表达式。

结论：做法按 `docs/ai/agents/history.md` 第 9 项和“已答复”第 12 条：脸部和身体姿势控制做成能拨的滑块，用户照旧直接摆原骨骼，滑块的部分放在隐藏辅助骨骼上按欧拉分量叠加（与 DS 的“通道 = 用户值 + 公式值”一致），枢轴移动按上面的等价做法；身材保持导出时固定。

X（Twitter）：`site:x.com genesis 9 expressions blender`、`site:x.com daz facs blender`、`site:x.com diffeomorphic face`，以及限定 x.com 的“genesis 9 blender facial expressions daz”“daz to blender face mocap shape keys”，只返回营销帖。Diffeomorphic #34 引用了一条用 Blender“Sample Sound Frequencies”节点驱动口型的 X 帖子，没有打开。
需要的话请自己在 X 上搜：“Genesis 9 FACS Blender”“Daz lipsync Blender”“Sample Sound Frequencies lipsync”。Reddit 不让自动访问，关键词：“Genesis 9 Blender expressions”“Diffeomorphic FACS”“Daz Rigify expressions lost”“Daz ARKit blendshapes Blender”。

### 9.2 滑块回传 DAZ（2026-12-06，开工前补充）

方式同上：GitHub 经 `gh api` 取文件到会话临时目录读完删除，论坛、DSON 规范经网页搜索；本机只读看了一个 DAZ 自带的 G9 表情预设（`MEF 01.duf`，没复制进仓库）。

- 写法：DS 的姿势预设把形变写成 `name://@selection#<属性名>:?value/value`、`keys [[0, v]]`，骨骼通道写成 `name://@selection/<骨骼>:?rotation/x/value`；`name` 按节点的 name 匹配（[DSON 寻址](http://docs.daz3d.com/doku.php/public/dson_spec/format_description/asset_addressing/start)）。本机 G9 表情预设里属性名带空格，按 URL 编码写（`#Manic%20EF%2001`）。
  官方桥的导入只认这些格式，跳过 `#` 形变条目（[DTB Poses.py](https://github.com/daz3d/DazToBlender/blob/master/Blender/appdata_common/Blender%20Foundation/Blender/BLENDER_VERSION/scripts/addons/DTB/Poses.py)）。
- 存的是用户自己的值：论坛说姿势预设总是存 raw 值（[帖](https://www.daz3d.com/forums/discussion/comment/8875146)），DS 载入后再加上 ERC 公式的部分，所以滑块只写用户值，写最终值会翻倍。DS 自己的 Save Pose Preset 只存 Pose 类（Pose Controls），不存 `/Actor` 身材（[帖](https://www.daz3d.com/forums/discussion/comment/6660631)），和第 9 项“身材烘死”一致。
- 限位：超出限位时 DS 按首选项弹窗、关掉限位或夹住显示值；姿势预设改不了限位，只有场景文件能带 `clamped`（[帖](https://www.daz3d.com/forums/discussion/comment/1015997)）。
- 跟随物体：`auto_follow` 的通道在贴合时自动接到主角色上（[DSON channel](http://docs.daz3d.com/doku.php/public/dson_spec/object_definitions/channel/start)），所以主角色的滑块会带动 G9 Mouth 等；论坛报过 G9 Mouth 缺“Auto Follow Tongue Twist”，是 DAZ 内容的问题（[帖](https://www.daz3d.com/forums/discussion/comment/9068391)）。
- 别的工具：官方桥没有回传。Diffeomorphic 的 Save Pose Preset（`export_tools/pose_preset.py`，`9db185b`）写用户值，默认连没用的形变也写 0（把 DS 里残留的值清掉）；有驱动的骨骼通道整条跳过（避免翻倍，但用户自己摆的那部分也丢了）；不写跟随物体；wiki 提醒 ERC 只是近似（[wiki](https://github.com/Diffeomorphic/import_daz/wiki/Export_Save_Pose_Preset)）。形变的 id 和 name 可能不同，有产品 L/R id 对调，载成了镜像的控制（Diffeomorphic #1127、#1473，只见到搜索摘要）。
- 要防的坑和本项目的做法：同时被 ERC 驱动的通道不能翻倍（滑块写用户值，骨骼通道写显示值、由“从 Blender 载入”减去公式部分）；每个滑块都写，包括 0；写属性名，不写 id 或标签；只写能摆的骨骼，不写辅助骨骼；锁住的骨骼（G9 眉毛）由载入器临时解锁；载入器直接对角色设值，不依赖当前选中的是不是角色。
- 本项目特有的一处：滑块移动关节中心时，骨骼通道要按移动后的中心量，否则 DS 里会再移一次（合成测试里差 0.6 cm）。

X：`site:x.com` 的“genesis 9 arkit blender”“daz facs live link face blender”“daz pose preset blender export expression duf”都没有 x.com 结果。需要的话请自己在 X 上搜：“Daz pose preset from Blender”“Genesis 9 ARKit”“Genesis 9 Live Link Face Blender”“Daz FACS mocap Blender”“Face Mojo Genesis 9”。
Reddit 关键词：“Daz expression pose preset limits”“Daz Blender pose back to Daz”“Genesis 9 ARKit blendshapes”“Diffeomorphic Live Link Face”。

### 9.3 ARKit 名字层（预研，2026-12-06）

和 9.2 同一批调研，留给 9.3 开工时用，映射表要对照第 9.1 项本机导出的 G9 控制清单逐条核对。

- 名字：Apple 是 52 个小驼峰名（`eyeBlinkLeft`…`tongueOut`），左右按脸本身算（[Apple](https://developer.apple.com/documentation/arkit/arfaceanchor/blendshapelocation)）；Live Link Face 的 CSV 是大驼峰，列顺序和 Apple 不同（`JawRight,JawLeft`），后面还有 9 列头和眼的旋转（[blender_livelinkface，MIT](https://github.com/nmfisher/blender_livelinkface)）。所以按名字不按列号对，大小写不敏感，再认 `_L/_R`。Rokoko、Faceit 这类工具驱动的是网格形态键，要接它们得给一个带 52 个同名形态键的代理物体。
- 映射来源：Diffeomorphic `data/facs/genesis9.json`（GPL-2.0+，对可见控制，带正负号）；DazToRoblox `PluginData/Daz_FACS_List.json`（Apache-2.0，DAZ 自己的，给出双向控制的符号约定）；daz-script-server 的设计稿（AGPL-3.0-only，只作参考，只对 `facs_bs_*` 形变，绕开了下颌、眼睛的骨骼部分）。三者在 eyeWide、browDown（`facs_bs_` 前缀有无）、jawLeft/Right、mouthLeft/Right 等处不一致。双向控制：ARKit→G9 取 正−负 再夹到滑块范围；G9→ARKit 拆成 max(v,0)、max(−v,0)。
- 坑：眼睛可能被 eyeLook 控制和 Live Link 的眼睛旋转列驱动两次；Diffeomorphic 表里有错（browInnerUp 对到 BrowDown、noseFlankRaiseRight 对到左边、EyeLookIn 对到 EyeLookDown）；JawForward-Recess 的后缩、BrowSqueeze、大部分舌头控制没有 ARKit 来源。
- 许可：名字对应基本是事实，最稳的是按本机 G9 控制清单和 Apple 的名字自己做表，注明参考了 Diffeomorphic 和 DazToRoblox。

开工前调研（2026-12-06，9.3 选定后）。方式同上：GitHub 经 `gh api`，论坛经网页搜索；映射表对照第 9.2 项验收导出的 398 个 G9 滑块 id（run 20261206-060317-Sliders），符号对照用户素材库里 G9 自己的 `.dsf` 公式（只读，没复制）。

- 映射（读过的版本：Diffeomorphic `9db185b`、DazToRoblox `479c65e`、daz-script-server `b46d41b`）：52 个名字的推荐目标全在导出清单里，共 46 个 id。规则：单侧的 ARKit 形状对可见的单侧 `facs_bs_*:Value` 形变；两侧的（browInnerUp、cheekPuff、mouthClose/Funnel/Pucker/Roll*/Shrug*）对 DAZ 自己用来同时驱动两侧的 `Genesis9:facs_ctrl_*`；
  方向成对的对带符号的控制：`JawLeft-Right`、`MouthLeft-Right`、`JawForward-Recess` 正为左、前；`EyeLookUp-Down*` 正为上；左眼 `facs_ctrl_EyeLookSide-SideLeft:Value`（只有这种 id 写法）正为向内，右眼 `Genesis9:facs_ctrl_EyeLookSide-SideRight` 正为向外。
- 左右：Apple 的 Left 是脸自己的左边（`eyeLookInLeft` 是左眼向右看）；G9 的 `l_*` 骨骼在 +X、角色面向 +Z，`facs_bs_JawLeft` 把下颌往 +X 推，所以不用对调。各来源都按 Left→Left。没用真实录制核实。
- 更正预研：browDown 的“前缀不同”不是冲突（`facs_BrowDownLeft` 是同一个形变的文件 id）；下颌、嘴的左右方向各家一致，差别只在用可见的带符号控制还是隐藏的单向形变；Diffeomorphic 的 EyeLookIn→EyeLookDown 错在 `livelink.json` 而不是 `genesis9.json`，browInnerUp→BrowDown 只影响非 ARKit 的拆分名；DazToRoblox 的 `Daz_FACS_List.json` 是 Roblox 的 50 个姿势，不是 ARKit 映射，唯一的额外字段是只作用于下一个形变的权重。
- 真冲突和取舍：eyeLook\* 用带符号的眼球控制，不用 daz-script-server 的 `facs_bs_EyeLook*`（只动眼睑，不转眼球；两者同时写会让眼睑形状加两次）；eyeWide 用 `facs_ctrl_EyeWide*`（daz-script-server 说没有对应，不对）；mouthPucker 用 `facs_ctrl_MouthPucker`（同时带嘴唇前伸，只用 Purse 是扁嘟嘴）；tongueOut 用 `Genesis9:facs_bs_TongueOut`（自动跟随到 Genesis 9 Mouth）。
- 眼睛的幅度：滑块 ±1 是上下 20°、左右 30°；眼睑的隐藏修正在上 20°、下 30°、内 20°、外 30° 时到满，所以 ±1 时向下只到 0.67、向内超出被夹住。
- 输入：Live Link Face CSV（Diffeomorphic 忽略时间码、一行一帧，末尾 9 列是头和两眼的旋转）；Face Cap TXT（`bs,` 表头、`k,` 行，毫秒时间戳、头部位置和欧拉角、眼睛 x/y、权重，名字用 `_L/_R`）；iFacialMocap 有官方开发者文档（UDP，向手机 49983 端口握手，文本帧 `name-value|…`，值 0–100，60 fps，[文档](https://www.ifacialmocap.com/for-developer/)），只用标准库能做；
  Live Link Face 的 UDP 是逆向出来的（[shun126 接收器](https://github.com/shun126/livelinkface_arkit_receiver)，GPL-3.0）；MediaPipe 是 `_neutral` 加 51 个名字，没有 tongueOut；Audio2Face-3D 2025-09 开源但要 CUDA 和 TensorRT。
- 需求（近一年，按独立来源数）：音频口型同步 3、实时预览 3、导出 ARKit 形态键 2、回传 DAZ 1、录制 CSV 导入 1、给 Faceit/Rokoko 的代理形态键 0。新竞品 FaceMocap Studio（2026-11，在 DAZ 里用摄像头做 G8/G9 面捕，存 .duf）。
- 坑：眼睛被 eyeLook 形状和眼球旋转列驱动两次（Diffeomorphic 和 shun126 默认都关掉眼球旋转）；LLF 头部俯仰与眼睛俯仰符号相反、横屏时俯仰和偏航对调；LLF 把 MouthLeft/Right 左右对调（nmfisher 加了对调开关）；CSV 时间码对不上视频；LLF 没有中性姿势校准，常见做法是在第 1 帧打一个中性姿势；Diffeomorphic 把头部旋转按 head 0.15、颈 0.4、0.4、腹 0.05 分配。
- 版本复查（同日）：Blender 仍是 5.2.5、5.3.0（Python 3.13.13），5.2 LTS 下一版约 12-15；DS 公开版仍是 6.26.2026.30901，更新日志里还没公开的 32300 修了 Script IDE 里 `require()` 的相对路径等问题，本仓库没用到受影响的接口，SDK 最低版本没变，插件暂不重编。
- X：`site:x.com` 的“Daz Genesis 9 Blender face mocap ARKit”“Daz3D Live Link Face”“Diffeomorphic facecap livelink”“Genesis 9 VRChat perfect sync”都没有结果，需要的话请自己在 X 上搜这些关键词。
