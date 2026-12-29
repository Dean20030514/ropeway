# 调研第三部分第 1–4 节：互传，第一轮（2026-12-04）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

本轮开工前在 GitHub、DAZ 论坛、BlenderArtists、Blender 开发者文档和 X 上调研的结论。每条结论附来源；标“未核实”的没有找到一手证据。

调研方式与局限：

- GitHub 用 `gh` 读仓库、发布和 issue；论坛和文档用网页搜索和抓取。全程只读，没有安装或运行任何东西。
- X（Twitter）：按全局约定只用网页搜索，不用已登录的浏览器。以下关键词**一条 X 结果都没有**，需要的话请自己在 X 上搜：
  `DazToBlender`、`"daz to blender"`、`diffeomorphic daz`、`"daz studio 6"`、`daz blender bridge`、`daz3d blender diffeomorphic genesis 9`。
- Reddit 拒绝自动访问，没有查到；YouTube 评论也没查到。

## 1. 现有工具的状态

#### 官方 Daz to Blender Bridge（[daz3d/DazToBlender](https://github.com/daz3d/DazToBlender)，282 星）

- 方向：DAZ→Blender；旧版附带“To Daz Morph”导出 OBJ
- 许可：Apache-2.0
- 最近动态：最后发布 2024.2.17（2024-11-26），最后提交 2025-05-07，149 个未关 issue
- DS6：没有：C++ 插件按 DS 4.5 SDK + Qt 4.8.1 编译，找不到 DS6 分支；版主 2026-03 确认桥没更新（[帖](https://www.daz3d.com/forums/discussion/comment/9467691)）
- Blender 5.x：没有：对话框只列到 4.5 LTS，插件还在用 5.0 已删除的 `action.fcurves`

#### 官方共用库 [daz3d/DazBridgeUtils](https://github.com/daz3d/DazBridgeUtils)

- 方向：所有官方桥共用的 C++ 库（DTU 写出、形变选择、细分烘焙）
- 许可：Apache-2.0
- 最近动态：main 2025-05-08；`pipeline-updates-2025` 分支 2026-01-01
- DS6：没有

#### Diffeomorphic DAZ Importer（[Diffeomorphic/import_daz](https://github.com/Diffeomorphic/import_daz)，202 星，2026-04 从 Bitbucket 迁来）

- 方向：双向：Python 直接解析 .duf/.dsf，DAZ 端脚本 `export_to_blender.dsa` 另写 `.dbz` 补充 DS 算好的数据（含 HD）；可写回 DSON 形变、姿势、UV
- 许可：GPL-2.0-or-later
- 最近动态：5.3.0（2026-11-26）；[发布帖](https://diffeomorphic.blogspot.com/2026/11/diffeomorphic-add-ons-version-530.html)称今后**不再积极开发**，只修 Blender 兼容；维护者说“对加新功能不太感兴趣”（#128）
- DS6：可用：维护者确认菜单在 DS6 能用（#27，2026-06-19）
- Blender 5.x：每个小版本跟一次；5.2 时 Rigify、形变面板、Geograft 合并都坏过（#88 #92 #100 #120）

#### [bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)

- 方向：DS 内的 HTTP 服务，执行 DAZ Script 返回 JSON（本机已装）
- 许可：AGPL-3.0
- 最近动态：v2.19.0（2026-12-03）
- DS6：DS4 和 DS 6.26 都有构建

#### [Juraji/daz-materials-to-blender](https://github.com/Juraji/daz-materials-to-blender)（7 星）

- 方向：读 .duf 里的材质，套到自己导入的 FBX/OBJ 上
- 许可：GPL-3.0
- 最近动态：2026-04，实验性
- Blender 5.x：未核实

#### [dufman-legacy](https://github.com/MidnightArrowStudios/dufman-legacy)

- 方向：Python DSON 解析器（几何、修改器、节点、UV）
- 许可：MIT
- 最近动态：2026-11-30 已归档，作者改用 Haxe 重写

#### [beiller/pydaz](https://github.com/beiller/pydaz)

- 方向：独立的 DSON 解析器，导出 glTF，带 Iray 材质提取
- 许可：无许可文件
- 最近动态：2026-11

#### [bluemoonfoundry/daz-bridge-usd](https://github.com/bluemoonfoundry/daz-bridge-usd)

- 方向：早期的 DS 插件，写 USD
- 许可：无许可文件
- 最近动态：2026-05
- DS6：未核实

#### [jfmherokiller/blender-daz-exporter](https://github.com/jfmherokiller/blender-daz-exporter)

- 方向：Blender→DAZ：写 .duf（网格、Iray Uber 材质、骨骼权重、形变）
- 许可：**无许可文件**（保留所有权利，只能参考）
- 最近动态：2026-08，1 星
- DS6：README 称在 DS6 往返测试过（未核实）

#### Matronius “Blender to Daz Studio Plugin”（[RenderHub](https://www.renderhub.com/matroniusltd/blender-to-daz-studio-plugin-3-8-61)）

- 方向：Blender→DAZ，付费 $49.99
- 许可：商业
- DS6：只列 DS 4.23+
- Blender 5.x：只到 4.4；明确不支持 G8/G9

#### Sagan（Alembic 导出）

- 方向：DAZ→Blender
- 最近动态：作者不打算支持 DS6
- DS6：否

#### StrandBridge

- 方向：DS6 毛发→Blender 5.2
- 最近动态：抢先体验，只传静态毛发
- DS6：是
- Blender 5.x：5.2

结论：两个主流工具一个停更、一个转入维护；**DS6 + Blender 5.x 目前没有一个完整、积极维护的方案**。论坛用户原话：现在只有社区方案还跟得上（[2026-12-03](https://www.daz3d.com/forums/discussion/772291/daz-to-blender-5)）。

## 2. 用户痛点（按来源数量排）

DAZ→Blender：

1. **工具跟不上版本**（官方桥约 7 个来源；Diffeomorphic 每个 Blender 小版本都坏，约 8 个来源）。
2. **Genesis 9 的骨骼、姿势、JCM/表情不准**（约 6 个来源）：G9 姿势错位（官方 #227）、骨架与网格错位（#206）、JCM 开关被忽略（Diffeomorphic #116）、烘焙修正值错误（#125，维护者自称“记不清每部分在做什么”）、转 Rigify 后 JCM 丢失。
3. **材质不像 Iray**（约 5 个来源）：皮肤被当成 IrayUber 而不是 PBRSkin、Cycles 里眼睛和睫毛发黑（官方 #228 #231）、G9 头发导入是黑的。
4. **Geograft 接缝和形变**（约 5 个来源，Diffeomorphic #84 有 22 条评论）。
5. **安装和配置**（约 4–5 个来源）：DIM 装完 Blender 里看不到、OneDrive 路径出错、内容根目录找不到素材。
6. **慢、文件大**（约 3 个来源，较旧）：带很多形变时导入 5–10 分钟，一个带衣服头发的 G8 角色占 9 GB 内存。

Blender→DAZ（需求最多的是形变往返，2025–26 年约 6 个帖子）：

1. **形变回 DAZ 时“geometry did not match”**：顶点数或顺序被动态拓扑、细分修改器、缩放和坐标轴设置改掉（[论坛](https://www.daz3d.com/forums/discussion/comment/9508276/)）；Morph Loader 的缩放预设、反向变形选项让人困惑；回来的形变缩得极小或错位。
2. **想要 GoZ 那样一键往返**：更新已有滑块而不是新建，不丢已有形变。
3. **HD 形变**：只能靠第三方插件，文档少。
4. **姿势和动画回 DAZ**：Diffeomorphic 只能从它自己的 MHX/Rigify 骨架导出；想把 Blender 做的 G9 动画存成 .duf。
5. **衣服**：Blender 做的衣服进 DAZ 靠 Transfer Utility 绑定，容易出接缝和鼓包；带骨骼的 FBX 导入 DS 不可靠。

用户愿望清单（社区调研汇总）：DS6 + Blender 5 持续兼容；G9 骨骼/JCM/表情正确且转 Rigify 后不丢；一键形变往返；默认就接近 Iray 的皮肤、眼睛、睫毛；Geograft 无缝；任意骨架的姿势和动画回 DAZ；导入后再加衣服、带骨骼的毛发；安装简单、可挑形变以控制体积。

技术难点（来自两个工具的 issue，“DTB”指官方桥，“D”指 Diffeomorphic）：

- 骨骼与姿势：G9 骨架与网格错位（[DTB#206](https://github.com/daz3d/DazToBlender/issues/206)）；G9 姿势错（[DTB#227](https://github.com/daz3d/DazToBlender/issues/227)，DtbImports.py 里 `version[0]>=3 and version[1]>=6` 的判断在 4.0–4.5、5.0–5.5 都不成立，推测是原因）；
  两个工具的骨骼静止朝向不一致（[D#99](https://github.com/Diffeomorphic/import_daz/issues/99)）；限制约束误夹合法姿势（[D#115](https://github.com/Diffeomorphic/import_daz/issues/115)）；缩放过的角色骨架错（[DTB#65](https://github.com/daz3d/DazToBlender/issues/65)、[D#113](https://github.com/Diffeomorphic/import_daz/issues/113)）。
- JCM/ERC 公式：`push`/`neg` 项丢失（[D#125](https://github.com/Diffeomorphic/import_daz/issues/125)、[#109](https://github.com/Diffeomorphic/import_daz/issues/109)）；spline_tcb 只是近似（[D#114](https://github.com/Diffeomorphic/import_daz/issues/114)）；
  G9 修正形变的开关和枢轴（[D#116](https://github.com/Diffeomorphic/import_daz/issues/116)、[#118](https://github.com/Diffeomorphic/import_daz/issues/118)）；名字截断造成驱动循环（[D#110](https://github.com/Diffeomorphic/import_daz/issues/110)）；球关节取欧拉角让修正形变跳变（[D#85](https://github.com/Diffeomorphic/import_daz/issues/85)）；
  官方桥里 G9 的 JCM 不起作用（[DTB#170](https://github.com/daz3d/DazToBlender/issues/170)）。
- 材质：眼睛靠材质名列表识别，一个拼写错误虹膜就变成皮肤着色器（[DTB#236](https://github.com/daz3d/DazToBlender/issues/236)）；置换设置在 4.x 无效（[DTB#235](https://github.com/daz3d/DazToBlender/issues/235)）；Principled BSDF 4.0 改接口名靠版本分支处理。
- 头发：strand/dForce 头发没有蒙皮或要绕路（[DTB#207](https://github.com/daz3d/DazToBlender/issues/207)、[#210](https://github.com/daz3d/DazToBlender/issues/210)），官方的 Alembic 头发分支一直没发布。
- Geograft：接缝、滑块失效（[D#84](https://github.com/Diffeomorphic/import_daz/issues/84)、[#124](https://github.com/Diffeomorphic/import_daz/issues/124)、[#94](https://github.com/Diffeomorphic/import_daz/issues/94)），5.2 改几何节点接口顺序后又坏（[D#120](https://github.com/Diffeomorphic/import_daz/issues/120)）。
- HD 与细分：官方桥烘焙细分，很吃内存；Diffeomorphic 要靠 DS 端导出 HD；导入后形状略有偏移（[DTB#169](https://github.com/daz3d/DazToBlender/issues/169)）。

可以做得更好的地方（三路调研的共同结论）：

1. DS6 没有积极维护的官方路线。只用 DAZ Script 做 DAZ 端（Diffeomorphic 的做法）可以绕开 Alpha 版 SDK 和每个 SDK 版本都要重编的问题。
2. 准确性靠对照 DS 来测：Diffeomorphic 的公式翻译在 G9 和 HD 上反复出错。从一开始就做“同一姿势下 DS 算出的值与 Blender 的值逐项比较”的测试，或者直接导出 DS 算好的结果，而不是重写每个 ERC 算子。
3. 小而只面向 Blender 5.x 的插件：用 slot 动作、扩展清单、按名字找几何节点接口，Principled 之后再接 OpenPBR。
4. 形变回 DAZ 的头号问题是顶点数和顺序对不上：DAZ→Blender 时保留原始顶点顺序和基础分辨率网格，回传前先校验，就能从根上避免。
5. 头发、HD 形变、Geograft 在所有工具里都弱，是最明显的空白。

## 3. 平台事实

DAZ Studio 6：

- 正式版 6.25.2026.14722（2026-06-04）；本机 6.26.2026.30901（2026-11-10 正式版），带 Qt 6.10.3（[更新日志](https://docs.daz3d.com/public/software/dazstudio/6/change_log)）。
- 脚本引擎从 ECMAScript 5.1 换成 ES7（class、let/const、箭头函数、Promise），支持 CommonJS `require()` 和 `.mjs`，`include()` 已弃用；6.26.2026.28203 起顶层 `this` 是 `module.exports`，新增 `DzJSONHelper`（[技术要点](https://www.daz3d.com/blog/daz-studio-6-technical-highlights)）。DUF 格式版本 0.6.2.0。
- C++ SDK（[SKU 57703](https://www.daz3d.com/daz-studio-6-sdk)）免费但标为 Alpha/Beta，要另装 Qt 6.10；6.26.2026.27900 起插件必须按新 SDK 重编，否则拒绝加载；`DzSkeleton` 的 SDK 项已移除。DS4 插件不能在 DS6 用。
- 命令行（DS4 文档，DS6 是否全部有效未核实）：`-scriptArg`、`-scriptArgsFile`、`-noPrompt`、`-noDefaultScene`、`-instanceName`、`-headless`；作为参数传入的 `.dsa` 会在启动时运行。
- `DzMorphLoader` 可脚本调用（`createMorph`、`createMorphFromMesh`、`setReverseDeformations` 等，[API](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/morphloader_dz)）。
- 本机已装的 **DazScriptServer**（[bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)，AGPL-3.0 加 SDK 链接例外，客户端 SDK 为 MIT，v2.19.0 发布于 2026-12-03）：在 `127.0.0.1:18811` 提供 HTTP，`POST /execute` 执行脚本并返回结果；令牌在 `%USERPROFILE%\.daz3d\dazscriptserver_token.txt`；脚本在主线程串行执行，需要界面，不能无头运行。

Blender 5.x：

- 5.2 LTS（2026-07-14，支持到 2028-07）；5.3（2026-11-10）是最新稳定版；5.4 在 alpha。
- 插件用扩展格式（`blender_manifest.toml`，`schema_version = "1.0.0"`），Python 3.13 起（5.1）。
- 5.0 起移除旧 Action API（`action.fcurves` 等），改用 slot 和 channelbag；`Material.use_nodes` 恒为 True；BGL 移除。5.1–5.3 没有找到影响形态键、Principled BSDF 接口名、骨骼集合的改动；Principled BSDF 现在基于 OpenPBR。5.2 给 Principled BSDF 加了"Thin Wall"输入，5.3 加了两个色散输入；Base Color、Metallic、Roughness、Alpha、Normal 在 5.2、5.3 都没变。5.4 另加一个独立的 OpenPBR 节点（Diffeomorphic #128 是请求支持这个节点的功能需求，不是故障；2026-12-05 更正）。
- 5.0 起 FBX 默认用 C++ 的 ufbx 导入器（`bpy.ops.wm.fbx_import`），Python 版标为旧版；导出仍是 Python 插件。新导入器对形态键和蒙皮权重的支持未核实。
- Blender 本身没有 DSON 读写。

## 4. 许可与使用条款

- DAZ 内容做渲染和自用在标准 EULA 内；放进发布的游戏或应用要 Interactive License（[说明](https://www.daz3d.com/interactive-license-info)）。
- Genesis 网格不能以 OBJ 等形式再分发；形变应以依赖基础角色的 .dsf 形变资产分享（[旧帖](https://www.daz3d.com/forums/discussion/comment/489889/)）。
- 论坛有人引用 EULA 禁止把 DAZ 内容用于“AI 引擎或系统”（未对照现行 EULA 核实）。
- 对设计的约束：插件只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格；不把用户内容发到任何云服务；测试素材用本仓库自己生成的，不提交用户素材库里的文件。
- Blender 插件实际上要用 GPL 兼容许可；直接复制 Diffeomorphic 代码就得用 GPL-2.0-or-later 或更高版本。官方桥是 Apache-2.0，可以复用（Apache-2.0 能并入 GPL-3.0，不能并入仅 GPL-2.0 的代码）。
