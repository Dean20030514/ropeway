# 调研第五部分第五、六、七节：候选、待实测的假说、没核实的

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

## 五、候选项（草稿，等用户选；未写进规划）

按「真实价值 × 代价」排序。每项只给方向、依据和验收雏形；选中后再起草范围和验收并请用户确认。

| 编号 | 做什么 | 归属 | 代价 | 验收雏形 / 门槛 |
|---|---|---|---|---|
| 逆1 | **原生批量只读测量**：在现有 Daz C++ 插件加不进发行流程的实验入口，对同一 G9 场景用 `getFloatWeights`/`getAffectedIndices/Weights`、`getDeltas()`、`getVerticesPtr()`、`getNormalsPtr()`、`getUVs()` 与现有脚本逐项对时对值；分普通包、重滑块包、HD level 3 三档；同时验证 `forceCacheUpdate` 在 G9、带 smoothing 衣物、SBH 上的行为 | bridge、mcp | 中：需隔离 DAZ 实例和一次插件重编；不碰发行 | 数值与现导出逐位一致；报告每档毫秒数；只有收益稳定 >约 1 s 才起草「把哪一段下沉到 C++/Rust 序列化」。不改 `platform-facts.md` 的既有数字 |
| 逆2 | **DAZ汉化 视口 HUD 即时切换**：`GetProcAddress` 取 `Dz3DViewport::getCameraCube`、`DzCameraCube::textureInvalidated`，切语言和首次就绪后遍历 `QApplication::allWidgets()` 刷新 + `update()`；负向对照保留旧行为 | DAZ汉化 | 低到中（几十行 + 隔离实例回归） | 中→EN→中连续切换，视口视图名和相机方块字跟着变；多视口、无该符号的旧版 Dll 静默跳过；现有绘制钩子回归 |
| 逆3 | **DAZ汉化 扫描器补盲**：子目录官方插件（PowerPose、DrawStyles 等）、`inlineHelp\*.dsx` 的 toolTip/statusTip、分类资源叶名；先只报告缺失，确认是 UI 文本再收词库 | DAZ汉化 | 低到中 | 负向对照：未补前报出 PowerPose 59 条、DrawStyles 7 条（数字以重扫为准）；`build.py --check` 照过；新版本 `--diff` 能看见帮助/分类增删 |
| 逆4 | **DAZ汉化 Qt 官方标准翻译**：先离线用 `lconvert`/词库做差集，决定是随包带 Qt 官方 `.qm`（门控加载、EN 模式不残留中文、声明许可）还是只抽缺条并入自有词库；并做 `drawStaticText/drawTextItem` 记录模式看是否命中新文本 | DAZ汉化 | 低到中 | 标准对话框/右键菜单/消息框详情按钮中文；EN 模式全英文；`&Copy` 等带助记符键命中；许可声明随包；若记录模式显示新钩子没命中任何新文本，就不留这两钩 |
| 逆5 | **官方 i18n 探测**（隔离 `Zh*` 实例，只读日志）：`-language zh_CN`、`App.uiLanguage`、`getUiLanguage()`、`resources\language\<locale>` 多文件；结论写回 DAZ汉化 `docs\原理与验证.md` 或本报告 | DAZ汉化 | 低（一次隔离运行） | 日志出现 `Override Language:`/`Loaded Translator:` 等；记录是否真切换了界面、对现有 `.qm` 有无冲突；不成功就结束，不替换现有机制 |
| 逆6 | **Blender 批量接口巡检**：`arkit_bake.py:166`、`importer.py:596–598` 换 `kb.points`；审计所有 `foreach_get/set` 的 dtype、连续性、长度（float64/int64/转置视图会静默走慢路径）；核 anim 路径的 `ad.action_slot` 显式赋值 | bridge、mcp | 低 | 同一 G9 包导入/烘焙结果逐字节或逐值相同、基准有差或记「无显著差」；不保留无收益的改动 |
| 逆7 | **Blender 后台截图原型**（验证 H5）：隔离无头脚本 `gpu.init()` + `GPUOffScreen` + 从 `bpy.data.screens` 取 `SpaceView3D/Region` 调 `draw_view3d`；交互分支改 `Window.screenshot()` 写 `imbuf` 免临时文件；成功才替现有路径 | mcp | 中 | 独立子进程 `-b --factory-startup` 出 PNG 且非空、像素与前台对照；失败记「不行」并保留现路径 |
| 逆8 | **mcp 无头加载与属性工具体检**：量 `--disable-depsgraph-on-file-load` 对代表 blend 的加载时间；通用属性工具只暴露 Custom Properties 并 `list(keys)`；若编辑 GN 修改器改读 `properties.inputs/outputs` | mcp | 低到中 | 加载时间与修改器求值结果对照；键/值语义与 5.2/5.3 一致 |

不建议立项、但值得记住的：

- **整包导出器搬 C++**：普通包只省约 0.5–1.5 s 量级，必须连序列化一起搬，维护面大；先看逆1 的数字。
- **直接逆 aniBlock、dForce 缓存、DBR**：没有公开解析实现，Daz 自己才稳；走 Daz 模拟/烘焙再读。
- **QML/QRC 解包、QtREAnalyzer、blf/gpu 自绘文本**：本机 Daz 本体证据显示收益低或无。
- **`.dhdm` 回写**：有外部 GPL 实现可参考，但与既有裁决冲突、风险高，仅在用户主动要求重议时再调研。

---

## 六、待实测假说（按优先序，本轮都未运行 DAZ/Blender）

1. **原生批量只读收益**（逆1）：普通 G9 包、重滑块包、HD3 的脚本读取时间对 C++ raw-pointer 读取时间；`getFloatWeights`/`getAffectedIndices` 与逐项 `getFloatWeight` 值一致；`getDeltas()` 与 `getDeltaIndex/getDeltaVec` 一致。
2. **视口 HUD 刷新**（逆2）：只调 `textureInvalidated()+update()` 是否足够让中英切换后视图名/相机方块更新；若仍停原语言，再测 `drawTextItem/drawStaticText`/相机纹理钩子。
3. **`forceCacheUpdate`**：DS6.26 本机 `setFrame()` 后不调用与调用后的帧顶点哈希差异；G9、smoothing 衣物、strand-based hair（谨慎，作者报告会挂起，隔离且带超时）；若成立，原生动画读要对每个节点每帧强制刷新并跳过 SBH。
4. **官方 i18n**（逆5）：`-language zh_CN` 的拼写、`uiLanguage` 即时性、对我们的 `.qm` 有没有帮助。
5. **后台截图**（逆7）：`gpu.init()` 后 `draw_view3d` 能否在 `--background` 用保存屏幕的 SpaceView3D/Region 画出完整视口；`Window.screenshot()` 在交互模式的像素布局（底到顶）与格式。
6. **Blender 静默慢路径**（逆6）：同一 100k 顶点网格用 np.float32 C 连续、float64、转置/步长切片、Python list 调 `foreach_set` 的耗时和值正确性；`.points` 对 `.data` 在本项目 G9/ARKit 烘焙上的整体收益。
7. **Action slot**（逆6）：给已绑定过的多槽 Action 设 `ad.action = act` 后 `action_slot` 是否 None、对象是否完全不动；显式设槽后是否生效；NLA strip 的自动选槽。
8. **`.dhdm` 布局只读核对**：任一本机合法 HD morph `.dsf` 内存解压取 `hd_url`，看同名 `.dhdm` 前 16 字节是否为 `0xd0d0d0d0, nr_levels, 0x3f800000, nr_levels`（只读，不写内容库）。
9. **Diffeo 5.3.0 在 Blender 5.3 的 Rigify/Mixamo 是否真修好**、以及官方 DazToBlender 能否在 DS6 加载：只作对照，不用作 Ferry 的依赖。

## 七、没核实的

- 所有第三方自报数字（daz-script-server 的 9 ms/帧对 232 ms/帧、DazToHue 的 FBX 清零与 SBH 挂起、DY 商业插件的功能与崩溃归因、Diffeomorphic 的版本声明）都没在本机复现。
- `DzCore.dll` 内部导出（`DzFacetVertexDeltas`、`DzDualQuatAccumulator`、`DzProjection` 等）只确认符号存在，没在运行时调用过；对象布局、ABI、DS6.26 下实际可用性未知。
- `InlineHelp` 和分类资源里缺的文字是否真在 DS6 当前界面出现、是否属于应保留的数据，未在隔离实例确认。
- 官方 `-language`/`uiLanguage` 的真实行为、Qt 官方 `.qm` 与项目自定义 `.qm` 混装时的优先级、EN 模式是否残留中文，未实测。
- Daz 本体是否实际实例化 QQuickWidget、原生 `MessageBoxW`/原生文件对话框具体出现在哪些调用点：只从导入表/静态文件推断。
- 本机 `mcp` 代码里 `require()`/CRLF、`renderFinished(bool)`、`updateGL()` 等是否已处理，本轮只核对了 DAZ汉化 的钩子表和 bridge 的 Blender 代码关键行，没有逐条审 mcp 代码。
- 本轮没查 dsh 与 DAZ/Blender 的逆向；没查 X 上的付费/登录内容。

**留给用户自己在 X 上搜的关键词**：`Daz Studio 6 SDK plugin DzPluginSDKVersionTag`、`DazToHue Daz Studio 6 Alembic`、`DS MultiLang Daz Studio 6`、`Daz Studio uiLanguage -language`、`Blender gpu.init background draw_view3d`、`Blender 5.2 ShapeKey points foreach_set`。
