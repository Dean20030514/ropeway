# 调研第五部分第二节：DAZ Studio 6 这一侧

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

## 二、DAZ Studio 6 这一侧

### 2.1 原生 SDK 的批量读取：头文件和导出都在（本机只读实测）

本机 SDK：`C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio 6.26+ BETA SDK Latest\include\`。下面行号都指这个目录里的同名文件。

| 数据 | 公开 C++ 接口 | 相对 DAZ Script 多出来的 |
|---|---|---|
| 蒙皮权重 | `DzWeightMap::getFloatWeights(DzTSimpleArray<float>&)`、`getWeights()`/`getConstWeights()` 返回 `unsigned short*`、`getAffectedIndices()`、`getAffectedWeights()`、`getNumAffected()`（`dzweightmap.h:212–239`）；`DzWeightMap::normalizeMaps` | 脚本只有 `getFloatWeight(k)`/`getNumAffected()`/`hasNonZeroWeight()`；现在导出 2.34M 个权重实测 0.67–0.92 s，且没有整块读。C++ 可一次拿原始量化数组或浮点数组，也能拿稀疏非零索引 |
| 普通形变增量 | `DzMorphDeltas::getDeltas()`、`getDelta(i)`、`addDeltas(const DzMorphDelta*, int)` 及两个数组重载、`applyDeltas(...)`；`DzMorphDelta { int m_vertIdx; DzPnt3 m_vals; unsigned char m_ignoreDelta; }`（`dzmorphdeltas.h:51–64, 105–110, 153–155`） | 脚本逐条 `getDeltaIndex/getDeltaVec` 能拿到同样的值，C++ 直接读结构体数组。**数据不缺，缺的是吞吐**；`m_ignoreDelta` 是脚本没露出的细节 |
| HD 形变 | `DzMorphDeltas::getHDUrl()`、`getMaxFacetVertexLevel()` 是脚本可见的；`getFacetVertexDeltas(int level)` 标 `internal use only`，`DzFacetVertexDeltas` 在公开头文件里只有前向声明（`dzmorphdeltas.h:43, 148–169`） | `DzCore.dll` 导出里有约 45 个 `DzFacetVertexDeltas` 成员（见 2.3），是脚本没有的原始 HD 增量通路，但无公开布局，风险高 |
| 顶点/面/法线/UV | `DzVertexMesh::getVerticesPtr()` 返回 `DzPnt3*`、`getVertexFlagsPtr()`；`DzFacetMesh::getFacetsPtr()`、`getNormalsPtr()`、`getEdgesPtr()`、`getVertexOffsetsToFacetIndices(...)`、`getUVs()`；`DzFacet` 含 4 个顶点/UV/法线/边索引加材质、面组、cage 索引（`dzvertexmesh.h:97–138`、`dzfacetmesh.h:450–480, 628–636`、`dzface.h:214–232`）；`DzMap::getFloatArrayPtr()`、`getPnt2ArrayPtr()` | 脚本已有对应 getter，**拓扑语义没有新增**，C++ 可整块遍历/拷贝，不用每次调用创建 `DzVec3` 包装 |
| 修改器求值控制 | `DzObject::buildFilteredGeometry(DzNode*, DzAbstractBuildGeometryFilter*, bool, DzVertexMeshPtr&)`、`buildShallowCopyFilteredGeometry`；过滤器虚接口 `acceptModifier/acceptWSModifier/applyWSTransform`；内置 `DzNoFilterBuildGeometryFilter`、`DzLocalSpaceBuildGeometryFilter`、`DzBuildMorphOnlyGeometryFilter`（`dzobject.h:111–112, 239–283`）；`DzShape::getModifiableGeom(bool, DzVertexMesh*)` | **脚本完全没有**：可选只要 morph 不要 skin、要局部空间，用来隔离各层误差 |
| 骨架/节点 | `DzSkeleton::getAllBones(DzBoneList&)`、`DzNode::getWSTransform(DzVec3&, DzQuat&, DzMatrix3&)` 及带 time 的重载、`getLocalTransform`（`dzskeleton.h:124–136`、`dznode.h:246–250, 313–334`） | 脚本有对应物；C++ 可省矩阵分解、按时间直接求值 |
| 导出/导入框架 | `DzExporter::writeFile`、DzExportMgr；`DzGeometryImporter::readFile(filename, QList<DzShapePtr>&)` 是纯 C++ 重载（`dzexporter.h:44–69`、`dzexportmgr.h:44–90`、`dzgeometryimporter.h:57–68`） | 没有现成的「全保真 Daz→Blender」函数；`DzExporter` 只是格式插件基类，替代不了自己的格式逻辑 |

已有的耗时基线（`platform-facts.md:1304–1343`，实测）：优化后 G9 398 滑块包首次/二次导出 6.5 / 3.1 s；权重 0.67–0.92 s 之后还约 0.44–0.51 s；网格 0.21–0.23 s；priming 批量 0.27–1.4 s；首次材质合成约 0.71 s（第二次 0.05 s）。HD 到 level 3：缓存本身约 1.8 s，脚本 `getVertex()` 读约 161 万顶点 3.5 s，facets 再 16 s 未用，整包 HD 额外 5–7 s（`platform-facts.md:477–500`）。

据此的**诚实判断**（估算，不是实测）：只把权重、顶点、morph delta 的读取循环换成原生批量，普通 G9 包大概省 0.5–1.5 s 量级，不会把 3–6 s 变成「瞬时」；想大改观必须连二进制序列化一起搬到原生，维护面最大。收益上限最高的是 HD level 3 的大网格读取（3.5 s 是明确大头）和重滑块包。**建议是有边界的实验**：在现有插件加一个不进入发行流程的测量入口，用公开 raw-pointer API 对同一个 G9 场景测普通包、重滑块包、HD3 三档；收益稳定超过约 1 s 再谈把哪一段下沉到 C++。

外部现成范本（都未在本机复现）：

- [DazToHue/DazToHue-Daz-Plugins](https://github.com/DazToHue/DazToHue-Daz-Plugins)（Apache-2.0，最后推送 2026-12-15）：同一套代码用 `DAZ_SDK_VERSION` 切 DS4/Qt4 和 DS6/Qt6，读视口缓存网格写 Alembic：`getCachedGeom()` → `getVerticesPtr()`/`getFacetsPtr()`，`DzFacet` 的 `m_vertIdx/m_uvwIdx/m_materialIdx` 直取，
  `getUVs()->getPnt2ArrayPtr()` 取 UV；视口细分读 `DzShape` 的 `lodlevel`、`SubDIALevel`。它的 [`.ai/gotchas-sdk.md`](https://github.com/DazToHue/DazToHue-Daz-Plugins/blob/main/.ai/gotchas-sdk.md) 是本轮信息量最大的第三方避坑记录，见 2.4。
- [bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server) `GeometryExport.cpp`（注释称源自 BlackByteDE fork）：`DzSkeleton::getObject()->getCurrentShape()` → `DzObject::forceCacheUpdate(fig)` → `getCachedGeom()`，`getVerticesPtr()` 批量取变形后顶点；
  `DzFacetMesh::findMaterialGroup(name)`、`DzMaterialFaceGroup::getIndex(i)` 取材质面组顶点子集；`DzBone::getWSPos()`；通道覆盖用 `DzMorph::getValueChannel()`、`DzFloatProperty::setValue/getLocalValue/isKey`，结束恢复。仓库 LICENSE 是 AGPL-3.0（SDK 链接例外），**只借思路**。
  它的 v2.20.0（2026-12-05）CHANGELOG 有 `/geometry/frames` 的注释基准：着装的 Genesis 8 约 9 ms/帧，等价 DazScript 循环约 232 ms/帧，数值逐位一致——这是第三方自报，未在本机复现，但给出了要分开测的量：求值/强制刷新、拷贝、IPC。
- 官方 [daz3d/DazBridgeUtils](https://github.com/daz3d/DazBridgeUtils)（Apache-2.0，最后推送 2026-01-01）里有 JCM 自动链接、ERC Links/SubLinks、dual-quaternion→linear-blend 差形变烘焙、权重图重排、HD 烘焙；但导出到磁盘仍委托内置 `DzFbxExporter`，不是原生快速通道；dForce 只是元数据骨架（`ExportDForce=false`，属性转储处是 TODO）。
  [daz3d/StudioFbxImporter](https://github.com/daz3d/StudioFbxImporter)（Apache-2.0，2022 后未更新）是原生**写入**的完整范例：`new DzFacetMesh`、`setVertexArray`、`getUVs()->getPnt2ArrayPtr()`、`addFacet`、`setFacetMesh`、`new DzMorph` + `getDeltas()->addDeltas(indexes, deltas, false)`、
  `DzSkinBinding`/`DzBoneBinding`/`DzWeightMap::getWeights()` 写 `unsigned short`、`DzFloatProperty::setValue(dsTime, ...)` 写关键帧。它只读第一套 UV、n-gon 三角扇拆、无切线，且是 DS4 时代的代码，DS6 下要先核对头文件和导出。

### 2.2 `DzCore.dll` 导出表（本机只读实测）

纯 C 解析 PE 导出目录：`DzCore.dll` 78,335,488 字节，**46,990 个导出，全部有名、无转发**；46,989 个是 MSVC 修饰 C++ 名，唯一未修饰的是 `getDzOAuth`；约 1,819 条是 RTTI/虚表类，粗略 928 个修饰作用域在 SDK `include` 里找不到同名声明（模板/嵌套名解析有误差，只用于判断「内部符号很多」，不是 API 清单）。
关键字粗计：`Simulation` 1,067、`MDL` 214、`Importer` 176、`Exporter` 140、`FacetVertex` 138、`Anim` 129、`MorphDeltas` 118、`VertexEdit` 64、`Timeline` 14、`Iray` 3；`DForce`、`AniBlock`、`DzAnimation`、`QTranslator` 为 0。

值得注意的非公开或半公开导出（名字用同机 `undname.exe` 还原，未调用）：

- `DzFacetVertexDeltas`：约 45 个成员，`const float* getDelta(int) const`、`DzFacetVertexDelta* getDeltas()`、`getNumDeltas()`、`getFacetCount()`、`getVertexDeltaIndex(int)`、`addDeltas(const DzFacetVertexDelta*, int)`、`static unsigned int apply(DzFacetMesh&, DzFacetVertexDeltas&, float)`、`calculateFacetVertexDeltas(...)`、`createFromMorphDeltas(const DzMorphDeltas*, DzFacetMesh*)`。原始 HD 增量最直接的线索，无公开布局。
- `DzDualQuatAccumulator`（11 个导出：`getMaxBonesPerVertex()`、`initFromBindSet(...)`、`flatten(...)`）配合导出的私有 `DzSkinBinding::applyDualQuatGeneral/applyBlend`，可能帮助解出带缩放混合时的双四元数蒙皮规则——bridge 现在有「IK stretch 时必须关缩放」一类局限，若解出是理论收益；逆向成本高、ABI 脆弱。
- `DzProjection`/`DzProjectionMapper`/`DzProjectionMap`：`initializeProjection`、`projectMorph(DzMorphDeltas*)`、`projectWeights`、`projectUVSet`、`projectBoneBinding` 等。理论上能不靠事件循环 priming 直接做投影，但对象布局未知，价值中高、风险高。
- `DzGeometryUtility`（法线、面顶点索引等 48 个）、`DzConditionalGraftModifier`、`DzRegionMapMorph`、`DzMaskedMorph`、`DzLineTessellationModifier`、`DzChannelAnimation/DzChannelKey`（只有少量构造和 `getSourceFile`，不像完整动画 API）、`DzMorphLoader`（约 238 个导出）。

别把 `DzCore` 导出当成整个 Daz 的能力：`dsp_dzirayrenderer.dll`、`dsp_dzdynamics.dll`、`dsp_dztimeline.dll`、`dsp_dzfbxexporter.dll`、`dsp_dzobjexporter.dll`、`dsp_dzgoz.dll`、`dsp_dztransferutility.dll` 只有 3 个加载导出（`dzPluginSDKVersionTag/getPluginDefinition/getSDKVersion`）；
`DzCore` 里 Iray 只有 `setIrayInfo`、`convertUberIrayMaterial` 等 3 处命中，没有可调用的 Iray 渲染器/MDL 编译器公共接口。唯一异常是 `dsp_dzshadermixerbase.dll` 约 17,807 个导出（大量生成的 `dzmdl` brick、`DzIrayUberMaterialPropertyAccessor` getter），偏材质参数访问器。

### 2.3 SDK 版本与 ABI（外部资料，开源项目实测 + 官方 changelog）

- Daz 官方 [DS6 变更日志](https://docs.daz3d.com/public/software/dazstudio/6/change_log)（2025–2026，持续更新，官方自称 sanitized、部分私有内容未列）记录：6.26.2026.26715 起 SDK 升到 6.26.2026.27200，更早 SDK 编的插件必须重编；6.26.2026.27900 起要求插件带 `DzPluginSDKVersionTag`。
- [daz-script-server CHANGELOG](https://github.com/bluemoonfoundry/daz-script-server/blob/master/CHANGELOG.md) 与 Daz 论坛开发者帖：Studio 6.26 只加载 SDK ≥ 6.26.2026.27900 编的插件，6.25 拒绝新 SDK 编的插件，没有一个 DS6 二进制能同时服务两代；第三方开发者也报告重编的插件在旧版报 “Made for a newer version of Daz Studio”。
- 对本项目：支持范围本就是 Daz Studio 6.26+，方向一致；含义是**每个 DS 小版本发布都预留重编和回归窗口**，发布产物按版本区分。DAZ汉化 的运行时插件和两个 DAZ 插件都受影响。

### 2.4 原生路径和脚本的坑（外部实测记录，本机未复现；走相关路径前对照）

来自 DazToHue `.ai/gotchas-sdk.md`（作者在 DS 4.24、6.25 beta 实测）与 daz-script-server CHANGELOG：

- SDK6 头声明了 `DzScript::call()`，但 `dzcore` 不导出该符号，链接 LNK2019；SDK6 的 `DzScript` 析构受保护，要堆分配后 `ref()/unref()`；`DzFileIOSettings` 同样。加载器按纯 C 名解析 `getSDKVersion`/`getPluginDefinition`，DS6 只自动加载 `dsp_*.dll`。
- `DzScript::result()` 在 SDK4 是 `QVariant`，SDK6 是 `QJSValue`。
- **FBX 导出器清 morph 通道**：`DzFbxExporter` 在 `doAnims=true` 时会临时清零带键的 morph 通道再写网格，返回前恢复；作者在 1312 个属性里发现 5 个带键 morph、13 个服装/植皮/壳上无键的 auto-follow 副本曾被移动。`doMorphs` 不能规避，`lock()` 只挡部分写入。
- **DS6 缓存滞后**：`dzScene->setFrame()` 后网格求值延迟，`getCachedGeom()` 可能读到落后数帧的结果，`processEvents()` 也刷不出来；应在每次读前 `DzObject::forceCacheUpdate(node)`。同一作者报告对 strand-based hair 调它会挂死 DS6（>8 分钟），所以相关修复后来被 [revert（e24d4a0e）](https://github.com/DazToHue/DazToHue-Daz-Plugins/commit/e24d4a0e659d810edceb91922338d782f52f086a)，当前 main 没有逐帧强制刷新。**这条对「原生批量读动画网格」是前置风险**，要先按节点类型实测。
- daz-script-server 实测：`doRender()` 的 C++ 签名返回 `bool` 但文档没写 Returns，用户在 UI 中途取消仍报成功；可靠判据是 `DzRenderMgr.renderFinished(bool)` 信号；**DS6 脚本里 `mgr["renderFinished(bool)"]` 是 undefined**，链式 `.connect()` 会在 `doRender()` 前抛异常；Qt6 的 `Dz3DViewport` 没有 `updateGL()`，要用 `update()`；
  插件路由回复走 `set_content(const char*)` 会截断在第一个 NUL，要显式传长度；`DzScene.getSkeletonList()` 在高并发脚本调用下偶发漏项，要重试。这些是否已在 mcp 的渲染/截图实现里处理，没有逐条核对代码，列作检查项。
- `for...in` 在 DS6 会枚举到 `inherits/className/deleteLater/name` 等继承成员；daz-script-server 报告 **CRLF 脚本的 `__filename/__dirname/exports/require/module` 为空**，从 Script IDE 直接运行也无法定位同目录模块，改 LF-only 正常（Ticket #504845）。本仓库 `.js` 按约定是 LF，风险低，仍可作巡检项。

官方 changelog 里对 mcp 可能有用、本轮未实测的脚本能力（均为外部资料）：`DzJSONHelper` 原生解析明文/gzip JSON/DSON（避免大文件 `JSON.parse` 崩溃）、`DzJsonReader` 提速；`DzAction::triggerWithSettings(const QVariantMap&)` 可无对话框触发一批 UI 动作（Duplicate Node(s)、Convert Prop to Figure、Auto-Fit 等）；
6.26.2026.28722 新增 Auto-Fit “Fit Only”、`AddonLoadFilter` 正则控制加载时自动载入的 Morphs/UV add-on 文件；`App.uiLanguage`、`DzApp.getUiLanguage()/setUiLanguage()`；`Image.pixelData()/setPixelData()`、`ByteArray.toArrayBuffer()`。

### 2.5 HD 形变与 `.dhdm`（外部源码；只登记，不改既有裁决）

- 现状：bridge 已有裁决 2026-12-05「Blender→Daz 的 HD 不写 `.dhdm`（PA 专属、逆向格式、EULA 条款），改用基础分辨率 morph 加烘焙法线/置换贴图」，方向不变。
- 新情报：GitLab [x190/daz-dhdm-gen](https://gitlab.com/x190/daz-dhdm-gen)（GPL-3.0，2023-02 建，最后活动 2025-08）是唯一找到的公开写入实现：Blender 插件 + C++ DLL，把基网格与高清雕刻结果写成 `.dhdm` 和配套 `.dsf`。`DhdmWriter` 用 OpenSubdiv Catmull-Clark 逐级细分，把每级顶点与编辑后 HD 的差投影到基面/子面的局部切向基，按基面分组写位移；
  要求 base 顶点数与 Daz 一致、Multires 级数匹配，顶点索引要先用它自己的 `operator_match_gen.py` 匹配。文件头 `magic1=0xd0d0d0d0, nr_levels, magic2=0x3f800000, nr_levels2`，每级 `LevelHeader{nr_faces, level, nrDisplacements, size}`，位移小端打包（level<4 14 字节，level≥4 16 字节）。是否被 DS6.26 正确识别、应用、再导出，**未测**。
- [edolstra/dhdm](https://github.com/edolstra/dhdm)（GPL-3.0，20★，最后推送 2022-01）：读 `.dhdm` 与 `.dsf` base morph，合成并按 OpenSubdiv 细分，输出切向空间位移 PNG（每通道 16 bit，值域 −0.5..0.5）或 OBJ；README 自认部分基向量是猜的。
- 结论：这证明技术上有路，但涉及许可、EULA、细分拓扑严格匹配和 DS6 兼容，**不是可以顺手做的事**；是否重议裁决由用户定，本报告不建议改。

### 2.6 aniBlock、dForce、DBR 等

- 本轮没有找到公开可用的 `.dbr` 解析器，也没有 aniBlock 或 dForce 缓存的独立开源格式库。Diffeomorphic wiki 把 aniBlock 称为未文档化二进制、只能先在 Daz 里 Bake 成关键帧；官方论坛管理员答复 aniMate 尚未登陆 DS6（第三方 GoFigure 插件，需等 SDK 和开发者意愿）；dForce 在 DazBridgeUtils 里只有骨架、DazPilot 也绕回 DazScript。
- 务实路线：调 Daz 自身模拟/烘焙，再用批量原生读取结果；别为直接逆向 aniBlock/dForce 缓存低估工作量。
