# 调研第三部分第 8 节：Geograft、头发、HD 形变、服装回 DAZ（2026-12-05，第 8 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读；第三方代码只经 `gh api` 读，放在会话临时目录，没有进仓库。标“未核实”的没有一手证据。

本机素材（只读）：

- Geograft（几何里带 `vertex_pairs` 的）：Genesis 9 Toon Eye Socket（挂在 G9 身体上，116 对顶点，隐藏 398 个面）、Toon Base Shorts Geograft（挂在 G9 Base Shorts 上，106 对，不隐藏面）、Cayman Legacy UVs Geografts（挂在 G9 上，2330 对，隐藏 2152 个面）；G3 的 Genitalia 两个。
- 头发：G9 Base dForce Pixie Hair 是“dForce 生成头发”（`polyline_list` 引导线 23.6 万个点，加 `dynamic_generate_hair`、`line_tessellation` 修改器）；Eirgrid（网格加 dForce）、Mavick（网格，Iray Dual Lobe 材质）是网格头发；BJ Shaved Hair V3、Toon Base Anime Hair 是几何外壳（`studio/node/shell`）。真正的 Strand-Based Hair（`studio/node/strand_hair`）只有 dForce Starter Essentials 里 G8 的 Mohawk，本机没有 G8 基础角色。G9 纤维眉毛是普通网格。
- HD：`data/DAZ 3D/Genesis 9/Base/Morphs` 下有 51 个 `.dhdm`。
- DS6 SDK 头文件（只读）：`DzGraftingFigureShape` 有脚本可调用的 `getOriginalToWeldMeshList()`、`getWeldMeshToOriginalList()`、`hasWeldedFollowers()`；`DzShape` 有 `getAssemblyGeometry()`；`DzMorphDeltas` 有 `getHDUrl()`、`getMaxFacetVertexLevel()`，HD 增量本身只有 C++ 能读（标 internal）；`DzFacetMesh` 能读 polyline。本仓库导出器读的是 `shape.getGeometry()`（原始网格），所以挂了 Geograft 的宿主仍按原始顶点顺序导出，Geograft 作为单独的跟随物体导出，只是隐藏面没标、接缝没处理。

Geograft：

- DSON：`graft` 写在 Geograft 自己的几何里，`vertex_count`/`poly_count` 是宿主的，`vertex_pairs` 是 [Geograft 顶点, 宿主顶点]，`hidden_polys` 是挂上后宿主要隐藏的面（[graft](https://docs.daz3d.com/public/dson_spec/object_definitions/graft/start)）。DS 在内存里焊接，不改文件；宿主的形变按投影带到 Geograft 上，Geograft 自带同名形变时用它自己的（[Geo-grafting](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/terms/geo-grafting/start)）。
- 脚本接口：`DzFigure` 有 `getNumWeldPoints()`、`getFollowerWeldIndex(i)`、`getFollowTargetWeldIndex(i)`、`getNumFollowTargetHiddenFaces()`（[DzFigure](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/figure_dz)）；
  DS 6.25 的更新日志说 `DzFigure` 加了 `getFollowTargetHiddenFaces()`，脚本能不能调用未核实。`getCachedGeom()` 给的是焊接后的网格，宿主顶点在前、Geograft 的在后（Daz 员工的论坛答复，[2012](https://www.daz3d.com/forums/discussion/comment/130433/)、[2014](https://www.daz3d.com/forums/discussion/comment/670788)）；6.26 里配对顶点是否去掉、隐藏面是删掉还是只打标记，未核实。
- Diffeomorphic（GPL-2.0+）：破坏性合并（配对顶点吸到身体上、删掉隐藏区域、合并重叠点），每个顶点记下原编号，能**载入**形变，但导出形变时按合并后的编号写，回不去 DAZ；另有几何节点的非破坏合并。
  问题：接缝（[#84](https://github.com/Diffeomorphic/import_daz/issues/84)）、合并后形变丢失（[#94](https://github.com/Diffeomorphic/import_daz/issues/94)）、5.2 几何节点接口变化崩溃（[#120](https://github.com/Diffeomorphic/import_daz/issues/120)）、同名形变出重复滑块（[#124](https://github.com/Diffeomorphic/import_daz/issues/124)，未关）。官方桥在 FBX 里直接带焊接后的宿主，删掉重复的 Geograft 节点。
- 论坛 2025–26：Blender 做的 Geograft 形变在 Morph Loader Pro 里“炸开”（[帖](https://www.daz3d.com/forums/discussion/comment/9392561)），合并后自定义修正形变丢失（[帖](https://www.daz3d.com/forums/discussion/comment/9547806/)）。
- 结论：Blender 里宿主和 Geograft 保持两个物体、各按 DAZ 原始顶点顺序；隐藏面用几何节点按面属性删（Mask 修改器按顶点组，会连带删掉共用边界点的可见面）；配对顶点贴到宿主上，权重和形态键取宿主的；回传时宿主、Geograft 各写一个同名形变。

头发：

- 三类：网格（卡片）头发、旧式 dForce 生成头发（引导线加生成修改器）、Strand-Based Hair（`DzStrandHairNode`，没有公开文档）。G9 商店的新头发多是 SBH（[例](https://www.daz3d.com/dforce-morgan-hair-for-genesis-9)，比例未核实）。
- 读发丝：Diffeomorphic 和官方桥都用 `forceCacheUpdate` 后 `getCachedGeom()` 读 polyline（[脚本](https://github.com/Diffeomorphic/import_daz/blob/master/to_daz_studio/Scripts/Diffeomorphic/export_to_blender.dsa)）。读到的是摆了姿势、世界坐标的；线细分面数要 0 或 1，否则读到管子；预览密度可能低于渲染。宽度、纤维 UV 没有现成接口。一个 1760 万点的头发导出约 12 分钟（[#102](https://github.com/Diffeomorphic/import_daz/issues/102)）。
- 官方桥的 Alembic 头发分支（2025-07/08，未发布）由 C++ 写曲线，发根 UV 用最近 3 个身体顶点的重心坐标，不写宽度和材质（DazBridgeUtils，Apache-2.0）。StrandBridge（[itch](https://mimmo3d.itch.io/strandbridge)，抢先体验，$35，DS 6.25 + Blender 5.2）把渲染发丝重建成 Hair Curves，基于 Diffeomorphic。
- Blender 5.2：`hair_curves.new`、`add_curves`，属性 `position`、`radius`（没有这个属性时半径 0.005 m，要改；[#164853](https://projects.blender.org/blender/blender/issues/164853)）、`surface_uv_coordinate`；
  `Deform Curves on Surface` 要求宿主两端都有同一 UV、求值后的宿主有 `rest_position`、UV 不重叠，宿主的细分修改器 UV 平滑设为无（[节点源码](https://projects.blender.org/blender/blender/src/branch/blender-v5.2-release/source/blender/nodes/geometry/nodes/node_geo_deform_curves_on_surface.cc)）。
  它按原始网格（形态键、修改器之前）到求值网格的变化带动发丝，所以发丝要按宿主静止的 Basis 形状存。Principled Hair BSDF 只有 Cycles 能用，EEVEE 要另给替代输出（[限制](https://projects.blender.org/blender/blender-manual/src/branch/main/manual/render/eevee/limitations/nodes_support.rst)）。
- 材质：OmniHair（NVIDIA MDL）的黑色素、红色素、粗糙度、IOR、偏移与 Principled Hair（Chiang）几乎一一对应（[说明](https://docs-prod.omniverse.nvidia.com/materials-and-rendering/latest/templates/OmniHair.html)），DS 里的属性名和数值尺度未核实。Cycles 头发发黑多因透明反弹默认 8 次，Diffeomorphic 至少设 32。
- 论坛：官方桥只带过来发帽和白材质，没有发丝（[帖](https://www.daz3d.com/forums/discussion/comment/9266371)）；Diffeomorphic 的 SBH 材质只是近似（[帖](https://www.daz3d.com/forums/discussion/comment/9378386)）。

头发（8.2 开工时补充，2026-12-05）：

- 论坛 2025–26 的抱怨，按独立来源数排：导入后发黑、发白、像塑料或只有发梢有颜色（6 处，如 [帖](https://www.daz3d.com/forums/discussion/comment/9443111)、[帖](https://www.daz3d.com/forums/discussion/comment/9539516)）；Diffeomorphic 的 Make Hair 失败、崩溃或转出空曲线（6 处，其 GitHub #1、#71、#89、#121 均已修）；头发重、卡（4 处）；Blender 里没有好用的头发动力学（4 处）；SBH 过来不是发丝（3 处）；转换后的胡须不跟表情（2 处）。用户想要：易用的头发动力学、OmniHair Root-Tip Blend 着色器、更接近 Iray 的头发着色、保留原发型的样子。
- 2026-10 以后：StrandBridge 仍是 0.1.0 抢先体验，页面只说 dForce 发丝，不提 SBH 和网格头发，没有评论；它在 RenderHub 的页面已 404。Diffeomorphic 5.3.0（2026-11-26）没有头发改动。第三方 Alembic 导出器 Sagan 5（2026-07）加了 SBH 转 Hair Curves。
- 读发丝：Diffeomorphic 和官方桥的头发分支都读摆了姿势的世界坐标，不还原静止姿势；本仓库先把姿势归零再读（`tests/daz/export_strands.dsa`）。
  社区整理的类型列表（[daz-vscode-dsa-support](https://github.com/rarens/daz-vscode-dsa-support)，DS 版本不明，未核实）里 `DzStrandHairNode` 有 `setPreviewPreRenderHairs`、`setRenderPercent`、`setRenderLineTessellationSides`，`DzDForceHairFollowModifier` 有 `getBaseCorrespondenceMesh()`、`getHairMeshAssociation`；发丝数不能用脚本设（daz-mcp-server 2026-11 实测）。
- Blender：5.0 起 EEVEE 对 Catmull-Rom 曲线每段画 12 份，2900 万点时画不出来（[#159987](https://projects.blender.org/blender/blender/issues/159987)），发丝用 POLY；EEVEE 里的 Principled Hair BSDF 只是由 Color 驱动的漫反射；
  Deform Curves on Surface 每次求值都重建 UV 反查，成本随宿主面数（含细分）增长（[#100805](https://projects.blender.org/blender/blender/issues/100805)，重做方案 [#106713](https://projects.blender.org/blender/blender/issues/106713) 未完成）；逐点用 Python 改曲线在撤销后会出错（[#144646](https://projects.blender.org/blender/blender/issues/144646)），用 `foreach_*` 批量读写。
- 着色：G9 基础头发和纤维眉毛预设用 OmniHair Root-Tip Blend（通道名来自第三方镜像，未核实）；NVIDIA 的 OmniHairBase 用 Chiang 模型，黑色素系数和 Blender 相同，映射关系未核实。Daz 官方 DazToUnity 读 Blended Dual Lobe Hair 的通道（[DTUConverter.cs](https://github.com/daz3d/DazToUnity/blob/HEAD/UnityPlugin/Scripts/Editor/DTUConverter.cs#L2077-L2116)）。
- 结论：不用 Deform Curves on Surface（要宿主有不重叠的 UV，每次求值重建 UV 反查），自己用几何节点按发帽三角形带动发丝；实测 DS 按引导线把 8 根渲染发丝整体搬动，规则复现不了，发根误差的取舍见 `docs/ai/agents/history.md`“已答复”第 11 条。

HD 形变：

- 存储：`.dsf` 的形变里有未写进规范的 `hd_url` 指向 `.dhdm`；`.dhdm` 是未公开的二进制，按宿主的面、子面四叉树路径和切线空间存位移，格式靠逆向（[edolstra/dhdm](https://github.com/edolstra/dhdm)，GPL-3.0，作者说有些细节是猜的）。
- 读：DS 里切到 High Resolution 和细分级数 L 后 `getCachedGeom()` 是细分并带 HD 的网格；Diffeomorphic 的 DS 脚本就这样导出“HD 形状”（当前取值和姿势下的整体结果，不是逐个 HD 形变），它的说明提醒时间和体积会大几个数量级。G8F 在 2、3、4 级约 26 万、105 万、419 万顶点，G9 估计约 0.4M、1.6M、6.4M。
- 细分一致性：官方桥按 OpenSubdiv Catmark、边界 EDGE_ONLY 细分；Blender 对应 `boundary_smooth='ALL'`、`uv_smooth='PRESERVE_CORNERS'`。DS 的细分顶点顺序推测是 OpenSubdiv 的均匀细分顺序，Blender 的不同，要建对应表（推测，未核实）。官方桥 [#169](https://github.com/daz3d/DazToBlender/issues/169) 的偏移是在 High Resolution 下导出基础网格造成的。
- 写：Daz 开发者说 Morph Loader Pro 能建 HD 形变，但只开放给签了额外条款的 PA（[#135](https://github.com/daz3d/DazToBlender/issues/135)）；公开脚本接口没有 HD。第三方写 `.dhdm` 的有 Xin 的 daz-dhdm-gen（GPL-3）、intenzo 的 G9 HD 插件（$25，2026-08）、SubDMorphLoader（DS 插件）。Daz 内容 EULA 有禁止逆向工程的条款（[EULA](https://www.daz3d.com/eula)）。
- 结论：DAZ→Blender 的 HD 形状可行（读 DS 细分后的网格，套到多级精度上）；Blender→DAZ 要自己写猜出来的 `.dhdm`，技术上有人做到，但有许可和兼容风险。
- 论坛 2025–26：HD 形状和 HD 形变分不清，Blender 里没有 HD 形态键，多级精度“没反应”、教程过时（[帖](https://www.daz3d.com/forums/discussion/comment/9111216)、[帖](https://www.daz3d.com/forums/discussion/comment/9440331)）。
- 8.3 开工时补查（2026-12-05，读 Blender 5.2 源码、Diffeomorphic、DazBridgeUtils，只读）：
  - Blender 把外来形状套到多级精度上，能用的只有 `multires_reshape`：只读源物体的顶点位置、只核对顶点数，顺序必须是 Blender 自己的细分顺序（先基础顶点，再按边号每条边的中间点、从边的第一个顶点走起，再每个四边形内部的网格逐行），位移按当时变形后的基础网格（形态键、骨架）存，所以要在静止姿势下套；没有直接写多级精度网格的 Python 接口。
  - Diffeomorphic 的做法是在 Blender 里用 DS 的 HD 网格重建一个基础网格（`multires_rebuild_subdiv`），只用顶点、边、面数做“指纹”校验；挂了 Geograft 的网格重建会失败（它 2026 年的 issue #50）。本项目改用 reshape，基础网格保持 DAZ 原样（形态键、权重和第 4 项回传都靠它）。
  - DazBridgeUtils 用 OpenSubdiv `RefineUniform`（Catmark）细分，再按序号把权重写进 DAZ 自己导出的 HD FBX，说明两边顺序相同；本项目在 G9 上逐面核对过（见 `docs/ai/agents/platform-facts.md`“Daz: HD shapes”）。
  - Blender→DAZ 烘焙：5.2 里多级精度烘焙仍在（`scene.render.bake.use_multires`，法线、置换、矢量置换），法线贴图是 OpenGL（+Y）约定；论坛说 DAZ 法线也是 OpenGL 绿通道（无官方文档，未核实）。Iray Uber 置换：黑对 Minimum、白对 Maximum，单位 cm，Strength 保持 1，最小最大要对称。
  - X 上 `site:x.com` 又试了三组 HD 相关关键词，没有结果。

服装回 DAZ：

- Transfer Utility 能脚本调用：`DzTransferUtility`（4.6 起，插件启用时才有），`setSource`、`setTarget`、`setSourceBaseCurrent`、`setAdjustTargetBase`（反向源形状）、`setTransferBinding`、`setTransferFaceGroups`、`setTransferRegionGroups`、`setFitToFigure`、`setAddSmoothModifier`、`setProjectionTemplatePath`、
  `doTransfer()`（[API](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/transferutility_dz)）。形变列表要给名字，给对象时 `doTransfer()` 返回 true 却什么都没做（[帖](https://www.daz3d.com/forums/discussion/224746/transfer-utility)）；
  `doTransfer()` 会把目标重建成新节点（[daz-mcp-server](https://github.com/bluemoonfoundry/daz-mcp-server)，MIT）。G9 默认源形状是中间形，要设成当前形状；裙子权重差，要投影模板。
- 手写贴身衣物 DSON：`skin_binding`、`conform_target` 在规范里，但 `skin_settings`、跟随投影选项等不在；唯一公开的手写尝试（[jfmherokiller](https://github.com/jfmherokiller/blender-daz-exporter)，无许可，只作参考）接连遇到静默失败，最后改成脚本里先把道具转成人物再调 Transfer Utility。手写的 Iray Uber 材质在 DS 里可能变成默认材质，它的做法是先套 Uber 预设再逐通道赋值（未核实）。
- 现有工具：Matronius 插件（$49.99）不支持 G8/G9 直接导出；Seamster（$64.99）是 Transfer Utility 的前端；Diffeomorphic 不导出服装。
- 论坛：缩放和导入预设不对、裙子穿模、要在零形状上建模、FBX 骨骼不可靠（[帖](https://www.daz3d.com/forums/discussion/611931/importing-a-suit-from-blender-need-help-with-transfer-utility)、[帖](https://www.daz3d.com/forums/discussion/comment/9296631)）。
- 结论：Blender 端写静态 DSON 道具，DAZ 端脚本调 Transfer Utility 生成骨架副本、绑定、区域和自动跟随；手写贴身衣物 DSON 只作备选。

服装回 DAZ（8.4 开工时补查，2026-12-05/06，只读；结论经 `tests/daz/probe_clothing.dsa` 实测，实测结果见 `format/SPEC.md`“Clothing”和 `docs/ai/agents/platform-facts.md`）：

- DS 6.x 更新日志（[change log](https://docs.daz3d.com/_export/xhtml/public/software/dazstudio/6/change_log)，各条所属构建号有出入）没有一条提 Transfer Utility、`DzTransferUtility` 或“Figure/Prop Asset”。相关的只有：OBJ 导入加了 `IncludeO`（读 `o` 语句）；Auto-Fit 加“Fit Only”；自动跟随属性跟着它所挂的骨骼走；
  Convert Prop to Figure 默认改用“General Weight Mapping”。G9 Starter Essentials 的工具脚本 2026-07-06 为 DS 6 更新过（[readme 86958](https://docs.daz3d.com/public/read_me/index/86958/start)）。
- G9 官方投影模板：Bodysuit Loose/Tight、Dress Loose/Tight、Footwear（2024-10 更新），路径 `data/DAZ 3D/Genesis 9/Base/Tools/Projection Templates/G9 <种类>/`，没有“Skirt”；本机另有 Long Gloves。用模板时 Transfer Utility 会把模板的形变（含用户没有的角色）作为 0% 形变存进来，要关掉“From Projection Template”，即 `setTransferTemplateMorphs(false)`（[帖](https://www.daz3d.com/forums/discussion/comment/9369281)，2025-11）。
- G9 的基础形状是男女混合形；在女性形上建模的衣服会带上隐藏的投影形变（`BaseFeminine_body_bs_Body`）并在胯部起棱，论坛的补救是 Dress Loose 加距离容差 0.11，或用 Morph Loader 以反向变形重载原 OBJ（[帖](https://www.daz3d.com/forums/discussion/comment/8171996)，2023-05；[帖](https://www.daz3d.com/forums/discussion/comment/8722321)，2024-05）。本仓库实测：拟合时开着 BaseFeminine 并勾“Reverse Source Shape From Target”，衣服离建模位置 0.77 cm，写进规格作已知局限。
- 穿模：很多 G9 衣服没加平滑修改器（Smoothing），加上能解决大部分（[帖](https://www.daz3d.com/forums/discussion/611466)，2022-12）；`DzMeshSmoothModifier` 默认 Base Shape Matching、平滑 2 次、权重 0.5、碰撞 3 次，没有量穿模深度的接口（[API](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/object_index/meshsmoothmodifier_dz)）。所以验收里穿模比例自己算（到最近身体面的有符号距离），两边都不加平滑。
- 存资产：脚本用 `DzNodeSupportAssetFilter`，`RunSilent` 是字符串 "yes"，必须给 `BaseDataPath`（否则错误 98），几何和绑定写到 `<BaseDataPath>/data/<Vendor>/<Product>/<Item>/`（daz-mcp-server 分支的说明，MIT，[SKILL_DAZSCRIPT.md](https://github.com/BlackByteDE/daz-mcp-server/blob/202f6c545013fa9b1c284ec2e85b942691edc050/SKILL_DAZSCRIPT.md#L226-L262)）。自动跟随形变不存，载入时重新生成（论坛，较旧）。
- 脚本调用 Transfer Utility 的现成代码：daz-mcp-server 分支（MIT，6.25 实测）说 `doTransfer()` 把目标重建成 DzFigure，旧的脚本对象失效，要按标签重新找（[代码](https://github.com/BlackByteDE/daz-mcp-server/blob/675f593d894923c385722262dc3a9f4e7567ad67/src/vangard_daz_mcp/_registry.py#L7021-L7075)）；GenNext（Apache-2.0，2019）的设置最全；
  没人用 `getTargetOutputFigure()`。本仓库在 6.26 实测：`getTargetOutputFigure()` 可用；输出的名字是“道具名_顶点数”，标签是道具的**名字**（不是原标签）；脚本对象的默认值与对话框不同（绑定、拟合、面组都关），所以每项都显式设置。
- OBJ 导入的键（[官方样例](https://docs.daz3d.com/public/software/dazstudio/4/referenceguide/scripting/api_reference/samples/file_io/import_obj_silent/start)）：`Preset`、`Scale`（每个文件单位多少厘米）、三个轴和反向、`IncludeVT/G/Usemtl/Mtllib`、`RunSilent`。实测 DS 会沿用上次的预设（本机是 Bryce，比例 243.84），所以每个键都显式设置。
- 手写道具 DSON：jfmherokiller（无许可，只作参考）的材质进 DS 后是默认材质；本仓库写 `extra` 里的 `studio/material/uber_iray` 后，实测是 Iray Uber，数值都在。
- 工具：没有官方的 Blender→DAZ 服装桥；Matronius（2025）不支持 G8/G9 直接导出；ClipFix（Blender 插件，约 2026-11，$15）按间隙着色并在 10 个测试姿势下报告穿模；DS 的 Intersection Detector（2026-12-03，$12）只标出相交，不给深度。
- X 和 Reddit：`site:x.com transfer utility daz`、`site:x.com blender clothing genesis 9`、`site:x.com daz studio 6 clothing blender`、`site:reddit.com daz transfer utility blender clothing genesis 9` 都没有返回 X 或 Reddit 页面。

X（Twitter）：按全局约定只用网页搜索。以下关键词**一条 X 结果都没有**，需要的话请自己在 X 上搜：
`site:x.com daz geograft blender`、`site:x.com genesis 9 geograft`、`site:x.com daz hair blender`、`site:x.com strand based hair blender`、`site:x.com dforce hair blender`、`site:x.com daz hd morph blender`、`site:x.com dhdm`、`site:x.com blender clothing daz studio`、`site:x.com transfer utility daz`；8.2 开工时又试了 `site:x.com strandbridge`，同样没有结果。Reddit 各试一次，搜索工具没有返回 Reddit 页面。
