# Ferry 第 8 项：服装、Geograft、头发、HD 形变

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-05/06）：8.1（cbc2822）、8.2（8d52998、0faa631、7f1afdf、7e0d0cc、1533422）、8.3（a704886、ce672ac）、8.4（fa0ce98）；范围和做法见“已答复”第 9–11 条。

## 8. 服装、Geograft、头发、HD 形变

- 范围（2026-12-05，用户在对话里选择四块都做，见“已答复”第 9 条）：Geograft 与隐藏面、头发、HD 形变、Blender 做的衣服回 DAZ。
- 以下子项、顺序和验收 2026-12-05 起草，同日用户在对话里确认（“确认，按这个顺序”，见“已答复”第 10 条；依据 `docs/调研-2026-12.md` 第 8 节）。每个子项单独提交，Blender 5.2 和 5.3 各验收一次，DAZ 用 DS 6.26 独立实例；测试素材只读，不提交。

### 8.1 Geograft 与隐藏面

- DAZ 端：导出每个 Geograft 的顶点配对和它在宿主上隐藏的面（交换格式升 0.4）。
- Blender 端：宿主和 Geograft 仍是两个物体、各按 DAZ 原始顶点顺序；隐藏面用几何节点按面属性非破坏地去掉；配对顶点贴到宿主上，权重和形态键取宿主的；接缝处法线连续。
- 回传：跨接缝雕刻后，宿主和 Geograft 各写一个同名 .dsf 形变，DAZ 一次载入；顶点校验照旧拒收改过拓扑的网格。
- 验收（G9 加 Genesis 9 Toon Eye Socket：挂在身体上、隐藏 398 个面；G9 Base Shorts 加 Toon Base Shorts Geograft：挂在衣服上、不隐藏面）：隐藏的面与 DS 一致；静止和 3 个姿势下，两个物体的顶点与 DS 焊接后的网格相差不超过 0.001 cm，配对顶点与宿主对应顶点重合；接缝顶点的法线与焊成一个网格后算出的相差不超过 1°；跨接缝的形变回 DAZ 后，DS 焊接网格上的位置与 Blender 相差不超过 0.001 cm。

### 8.2 头发

- 四类分别处理：网格（卡片）头发（已能导入，补材质：镂空、Cycles 透明反弹至少 32、Iray Dual Lobe 等头发材质的识别）；dForce 生成头发（引导线加生成器，如 G9 Pixie）和 Strand-Based Hair：DAZ 端在静止姿势下读 DS 生成的发丝，Blender 端建 Hair Curves，贴在头皮或发帽上随姿势走，Cycles 用 Principled Hair BSDF、EEVEE 给替代；几何外壳（剃发、妆面等）：Blender 里做成随宿主变形的外壳物体。
- 验收（G9 Pixie、Eirgrid、Mavick、BJ Shaved Hair V3；SBH 用 G8 Strand-Based Hair Mohawk，本机没有 G8 基础角色，能不能套到 G9 上开工时实测，不行再请用户定）：发丝数和每根的点数与 DS 生成的一致，静止时发丝上的点与 DS 相差不超过 0.01 cm；3 个姿势下发根与 DS 相差不超过 0.05 cm（发梢由各自的跟随方式决定，不比）；外壳顶点数与宿主一致，随姿势走的误差不超过 0.001 cm；Iray 与 Cycles、EEVEE 对比图存档，头发区域亮度比（按第 5 项的口径）在 0.6–3.0 之间，不发黑。
- 2026-12-05 偏离，用户批准（见“已答复”第 11 条）：(1) 外壳的位置验收改为：面数、顶点数、材质与 DS 完全一致；画出的顶点与 DS 最大相差不超过 2×偏移 + 0.001 cm，中位误差不超过 0.005 cm，且不超过不推出时的 1/4。原因：DS 推外壳用的是它自己的法线，Blender 复现不出来（试过的做法见 `docs/ai/agents/live-testing.md`“Daz: hair and shells”）。(2) SBH 套不到 G9 上（DS 6.26 实测），改在随样本载入的 Genesis 8 Female 上验收，只读。
  (3) dForce 生成头发的姿势验收改为：3 个姿势下 99% 的发根与 DS 相差不超过 0.05 cm，所有发根不超过 0.5 cm；静止时所有点不超过 0.01 cm 不变，SBH 仍按原口径。原因：DS 把每根引导线生成的 8 根渲染发丝当作一个刚体搬动，所用变换和发帽上任何一种面的坐标系都对不上（`tests/daz/probe_guides.dsa`，做法见 `docs/ai/agents/live-testing.md`“Daz: hair and shells”）。
  (4) 发丝着色改为：Cycles 和 EEVEE 共用按 Daz MDL 近似的表面节点，不用 Principled Hair BSDF；导入发丝时打开 EEVEE 光线追踪。原因：按 Principled Hair BSDF 的做法渲染对比不过（Pixie Cycles 2.92–3.51、Mohawk EEVEE 4.47–5.41，Mohawk 在 Cycles 里发红），详见“已答复”第 11 条。

### 8.3 HD 形变

- DAZ→Blender：DAZ 端在高分辨率、细分级数 L 下读出 DS 细分后的网格（零姿势，形变取当前值），用二进制写进交换包；Blender 端加与 DS 细分规则一致的多级精度修改器，把这个形状套上去。基础网格不变，第 4 项的形变回传照常可用。
- Blender→DAZ（用户选择，“已答复”第 10 条）：不写 `.dhdm`。回传基础分辨率形变（第 4 项的做法），多级精度上的雕刻细节烘成法线或置换贴图，接到 DAZ 里这个角色的材质上；细节不能当滑块拨。验收：烘出的贴图在 DAZ 里接到对应材质通道上，同一镜头 Iray 与 Blender 的对比图存档。
- 验收（带 HD 的 G9 角色，如 Laura G9）：细分后顶点数一致；多级精度最高级的顶点位置与 DS 相差不超过 0.001 cm；改了基础网格拓扑时照旧拒收；导出、导入时间和包大小记录在案（不设限）。

### 8.4 Blender 做的衣服回 DAZ

- Blender 端：选中的新网格（不是从 DAZ 导入的）写成静态 DSON 道具（几何、UV、材质分组、基础材质），连同要穿到的角色。
- DAZ 端：载入后由脚本驱动 DAZ 的 Transfer Utility，从 G9 传骨骼、权重、区域和自动跟随，贴到角色上；可选存成内容库资产（测试时用临时内容目录）。手写贴身衣物 DSON 只作备选。
- 验收（测试用的一件上衣和一条裙子在测试时由本仓库工具围着 G9 现场生成，不提交）：顶点数、UV、材质分组与 Blender 一致；3 个姿势下衣服跟着动，穿进身体超过 0.1 cm 的顶点比例记录在案并与 DAZ 自己对同一网格跑 Transfer Utility 的结果相同；拨动一个身材形变时衣服跟随；存成资产后在新场景里载入照样贴身；再导回 Blender 时顶点与 DS 相差不超过 0.001 cm。

## 完成记录

- 第 8 项（2026-12-05）：范围、子项、顺序和验收已确认（“已答复”第 9、10 条）。开工前调研见 `docs/调研-2026-12.md` 第 8 节。
  - 8.1 Geograft 与隐藏面：已完成，本地提交。交换格式升 0.4（`Object.graft`、Graft 记录、规则 16）。DAZ 端导出顶点配对和隐藏面；Blender 端宿主和 Geograft 仍是两个物体，宿主上加几何节点修改器“Daz Geografts”（在骨架之后、细分之前）把 Geograft 焊进来：配对顶点取宿主的位置，隐藏面去掉，接缝按一个网格算法线和细分，Geograft 物体隐藏；回传时宿主和 Geograft 各写一个同名形变（同一文件夹里文件名加物体名），DAZ 一次载入。
  - 验收中发现并补上的缺口（第 6 项只覆盖了 G9 自己的修正形变）：衣服自带的随姿势修正形变（G9 Base Shorts 的 `body_cbs_thigh_z24n_l` 等 4 个，G9 上没有）原先不导出，摆姿势后短裤与 DS 差到 0.45 cm。现在跟随物体也导出自己的修正形变公式，Blender 端给它们加驱动；跟随物体的同名形变改为跟随它直接贴合的对象（Geograft 跟衣服、衣服跟身体，规格规则 13 本来这样写，导入器原先一律跟根角色）。
  - 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 结果相同，限值 0.001 cm）：隐藏的面与 DS 一致（眼窝 398 个，短裤 0 个）；静止和 3 个随机姿势（10°、30°、45° 加髋部平移）下焊接网格的顶点与 DS 焊接网格最大相差 1.3e-4 cm（眼窝）、5.7e-5 cm（短裤），面一致，配对顶点在宿主顶点上；接缝顶点法线与焊成一个网格后算出的最大差 0.06°。跨接缝的形变（宿主和 Geograft 各一个 3 cm 范围、0.4 cm 的凸起）回 DAZ 后，DS 焊接网格的移动与 Blender 最大相差 3.8e-5 cm（眼窝 3426 个顶点）、1.1e-5 cm（短裤 364 个）；两个形变拨回 0 后回到载入前的形状。
  - 负向对照：宿主单独（不焊接）时接缝法线差 54°–166°；去掉宿主或 Geograft 任一侧的移动，回传误差 0.4 cm；补修正形变前的那轮短裤 0.45 cm；合成样例里关掉跟随物体的修正驱动、关掉回传时对 Geograft 的顶点校验，对应检查都失败。
  - 8.2 头发，外壳部分：已完成，本地提交。交换格式升 0.5（`Object.shell`、Shell 记录、规则 17）。DAZ 端导出外壳的目标、偏移、每个目标材质对应的外壳材质（隐藏的为 null）和目标面组的显示开关；Blender 端外壳是空网格物体加几何节点修改器“Daz Shell”：取目标变形后的网格，沿法线推出偏移，去掉材质或面组被隐藏的面，换上外壳的材质。
    验收按 2026-12-05 改过的口径（见规划项 8.2 和“已答复”第 11 条）：BJ Shaved Hair V3（G9 上）和卡通头发描边（头发上），静止和 3 个随机姿势下，Blender 5.2.3 和 5.3.0 结果相同；面数与 DS 画出的面一致（剃发要同时看材质和面组），顶点数一致，最大误差 0.0094 cm（偏移 0.005）、0.195 cm（偏移 0.1），中位误差 7e-5–1e-4 cm、0.0016–0.0017 cm。
  - 8.2 头发，卡片头发材质：已完成，本地提交。识别 Daz 的（Blended）Dual Lobe Hair，按它的 MDL 做成两层着色的光泽（高光层、头发层）叠在半漫反射半透射的底层上，再按镂空混透明，发根到发梢的颜色按 Daz 的 bias/gain 曲线取平均；有透明材质时 Cycles 透明反弹至少 32。Iray 对比（Mavick、Eirgrid、BJ Shaved Hair V3，脸、背后两个镜头，Blender 5.2.3 和 5.3.0 结果相同）：头发区域亮度比 Cycles 0.99–1.24，EEVEE 1.13–2.49，都在 0.6–3.0 内；
    改之前 Mavick 是 Cycles 2.43–4.29、EEVEE 5.89–10.6。EEVEE 下层层发片之间不互相遮挡穹顶光，卡片头发偏亮偏平（Mavick 单个材质最高 4.8）。对比图在 `work/daz-runs/20261205-102830-Render/<头发>/compare-<523|530>-*.png`，不提交。
  - 8.2 头发，dForce 生成头发：已完成，本地提交。交换格式升 0.6（`Object.strands`、Strands 记录、规则 18、二进制 `strands/<id>.bin`）。DAZ 端在静止姿势下打开渲染发丝预览，读 DS 画出的渲染发丝写成二进制（Pixie：174040 根、324 万点、39.6 MB，约 8–11 s）；Blender 端建 Hair Curves（POLY，半径按材质的 Line Start/End Width (mm)，材质在 Cycles 和 EEVEE 里共用卡片头发那套表面节点；
    原为 Cycles 用 Principled Hair BSDF，2026-12-05 按渲染对比改掉，见“已答复”第 11 条），每根发丝绑到发帽细分前离发根最近的三角形，几何节点修改器“Daz Strands”随发帽的姿势和形变带动。验收（G9 加 Pixie，Blender 5.2.3 和 5.3.0 结果相同）：发丝数、每根点数、材质分组、宽度与 DS 一致；静止时所有点最大误差 0.00004 cm；3 个姿势下发根误差中位 0.00005 cm、99% 在 0.015–0.043 cm、最大 0.075–0.36 cm，按 2026-12-05 放宽的口径通过（见规划项 8.2 和“已答复”第 11 条）。导入约 1.8 s（发丝 0.64 s）。渲染对比见下两条。
  - 8.2 头发，Strand-Based Hair：导出、导入和位置验收已完成，本地提交；渲染对比见下一条。交换格式不变（同样写成 Strands 记录，`surface` 是它套上的角色）。DAZ 端读取时临时打开“Preview PR Hairs”、把渲染线的边数设为 1，处理一次事件后从缓存读出折线（默认 3 边时 DS 给的是管子或空缓存），读完放回原值；材质宽度的标签不带 “(mm)”，Blender 端两种标签都认。
    验收（随样本载入的 Genesis 8 Female 加 G8F Strand-Based Hair Mohawk，按原口径，Blender 5.2.3 和 5.3.0 结果相同）：29790 根、280909 点、材质分组和宽度与 DS 一致；静止时所有点最大误差 0.00004 cm；3 个姿势下所有发根最大误差 0.00013 cm（限值 0.05 cm）。导入约 0.9 s（发丝 0.13 s）。
  - 8.2 发丝的渲染对比：已完成，本地提交（2026-12-05）。按用户选的做法（见“已答复”第 11 条）：发丝在 Cycles 和 EEVEE 里共用按 Daz MDL 近似的表面节点，导入发丝时打开 EEVEE 的屏幕空间光线追踪；渲染对比里“Cycles 透明反弹至少 32”只在导入带镂空材质时检查，带发丝时检查导入打开了 EEVEE 光线追踪。Iray 对比（`tests/daz/make_render_job.py --set strands`；这轮还带着 Mavick；脸、背后两个镜头；Blender 5.2.3 和 5.3.0 结果相同；
    图在 `work/daz-runs/20261205-113712-Render/<头发>/compare-<523|530>-*.png`，不提交）：头发区域亮度比 Pixie Cycles 1.13–1.18、EEVEE 0.87–1.00，Mohawk Cycles 1.69、EEVEE 1.53–2.20，Mavick Cycles 1.03–1.11、EEVEE 2.34–2.49，都在 0.6–3.0 内。
    负向对照：按原做法着色（Cycles 用 Principled Hair BSDF 接 Daz 的颜色，EEVEE 不开光线追踪），Pixie Cycles 2.82–3.52（背后超出），Mohawk EEVEE 4.47–5.41（超出），Mohawk 在 Cycles 里发红；Mavick 在原有两种对照下都不超出（卡片头发的对照靠 Eirgrid、剃发，见卡片头发那条）。
  - 8.3 HD 形变，DAZ→Blender：已完成，本地提交（2026-12-05）；Blender→DAZ（烘焙贴图）见后面两条。交换格式升 0.7（`Object.hd`、HD 记录、规则 19、二进制 `hd/<id>.bin`）。
    DAZ 端在“Send to Blender”勾“Export HD detail”（默认不勾，记住选择）时，对开着 HD 形变的物体在静止姿势下切到 High Resolution、细分级数取开着的 HD 形变的最高级，处理一次事件后读缓存网格（DS 只在事件循环里细分），按记录的 `world_matrix` 换回物体空间写成二进制，读完放回分辨率、细分级数（存取自身值，G9 的渲染级数有 ERC 加的 1）和姿势。
    DS 的细分顶点顺序是 OpenSubdiv 的均匀细分顺序，在 G9 的 1–3 级逐面核对过（`src/dbb_format/subd.py`、`tests/daz/check_hd_order.py`）。Blender 端在骨架之后加多级精度修改器“Daz HD”细分到该级，在导入最后把骨架临时放回静止姿势，用 `multires_reshape` 按 Blender 自己的细分顺序（`subd.blender_order()`）把形状套上去；基础网格不变，第 4 项的形变回传照常可用（检查放行“Daz HD”，别的多级精度修改器照旧拒收，回传时提示多级精度上的雕刻不写出）。挂了 Geograft 的宿主、发丝绑着的物体不套 HD（多级精度前面不能有几何节点），照旧加细分修改器并提示。
  - 8.3 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 结果相同，`tests/daz/export_hd.dsa` + `tests/blender/check_hd.py`，run 20261205-222029-Hd）：测试素材是 G9 基础角色自带的两个 HD 形变（`body_bs_Navel_HD3`、`head_bs_MouthRealism_HD3`，都到 3 级），规划写的是“如 Laura G9”，本机按带 HD 的 G9 角色验收。细分后顶点数一致（1610192）；Blender 细分出的面经顺序表换号后与 DS 的面完全相同；
    多级精度最高级与 DS 最大相差 0.0000358 cm（限值 0.001），G9 Mouth 同为 0.0000358 cm；导出时角色处在随机姿势、或角色节点平移 50 cm 并转 30°，写出的点与原位静止时相差不超过 0.000107 cm（float32 世界坐标的舍入）；HD 形变全关时不写 HD 记录；DAZ 的分辨率、细分级数和姿势导出后复原。改了基础网格拓扑照旧拒收（`tests/blender/test_export_synth.py` 的拒收检查不变）。
    时间和大小：G9 的 HD 文件 19.3 MB（加 Mouth 3.8 MB），整包导出 13.8–15.9 s（其中 HD 5.2–7.4 s）；Blender 导入 8.7 s（多级精度细分 4.1 s、套形状 3.6 s，顺序表 1.0 s）。
  - 8.3 负向对照：Blender 自己的 Catmull-Clark（细分修改器 3 级、不用极限面）与 DS 的 HD 点最大相差 4.9 cm、638093 个点超过 0.001 cm；DS 里 HD 形变开和关，3 级网格上 20153 个顶点移动超过 0.0001 cm、最大 1.09 cm；合成样例里把 Blender 的边全部反向，面对不上；在姿势下套形状，回到静止时差 6.8 cm。
  - 8.3 Blender→DAZ（烘焙贴图）：已完成，本地提交（2026-12-05）。交换格式仍是 0.7（未发布，并入）：回传资产新增 `displacement` 类型（`material`、`displacement_min/max`、`detail_level`，规则 20），贴图是 16 位灰度 PNG（`src/dbb_format/png.py`），写到内容目录 `Runtime/Textures/<作者>/<角色>/`，文件名带时间。Blender 端导出对话框有多级精度修改器时显示“Bake Sculpted Detail”和贴图尺寸（512–4096，默认 2048；
    用户自己加的多级精度默认勾上，导入带的“Daz HD”默认不勾）；`bake.py` 在静止姿势、形态键取导入时的值（新加的形态键取 0，它们照旧走形变）下，量雕刻后最高级与参照形状沿参照法线的差，按材质光栅化成贴图（UV 取各材质所在 UDIM 格内的位置）。参照形状：带“Daz HD”时用交换包里 DS 自己的 HD 点，所以 DAZ 原有的 HD 细节不会重复烘进去；用户自己的多级精度用 Blender 的细分（细分修改器、极限面，与多级精度未雕刻时相差 1.3e-7 cm）。
    DAZ 端“Load from Blender”把贴图接到该材质 Iray Uber 的 Displacement Strength（gamma 1、强度 1），设好最小/最大置换和 SubD Displacement Level（细节级数减渲染细分级数）；原有置换贴图被替换时提示。
  - 8.3 Blender→DAZ 验收（DS 6.26 独立实例 BxBake、BxBake2，Blender 5.2.3 和 5.3.0 结果相同；`tests/daz/make_render_job.py --set bake` + `render_compare.dsa` + `tests/blender/bake_live.py`；
    run 20261205-230415-Bake、20261205-230641-Bake2）：G9 在 High Resolution 带 HD 形状导出，Blender 里在腹部沿法线雕 0.25 cm 的同心环（8075 个 3 级顶点，环区包住肚脐的 HD 细节），2048² 烘焙 4.3 s，只写出 Body 一张图；在雕刻顶点的 UV 处取图，与雕刻值相差中位 0.0005 cm、p95 0.0066 cm（取最近像素）；Body 其余 227490 个顶点处最大 0.00004 cm（肚脐的 HD 细节没有进图）。
    DAZ 里载入后贴图只在 Body 的 Displacement Strength 上（gamma 1、强度 1、±0.248 cm、SubD Displacement Level 0 = 3 − 渲染级数 3），其余 6 个材质不变。同一镜头、同一天空光下，Iray 雕刻前后的亮度变化与 Cycles 的在环区相关系数 0.987，变化幅度 0.00774 对 0.00780；环区变化是区外（渲染噪声）的 15.7 倍。
    对比图 `work/daz-runs/20261205-230415-Bake/bake-5.2/compare-5.2.png`（Iray 前 | Iray 后 | Cycles 前 | Cycles 后；G9 渲染图，不提交）。合成样例（`tests/blender/test_bake_synth.py`）另查：没雕刻时不出图（只导出贴图时报错，带姿势时提示）；姿势、形态键值和修改器显示烘焙后复原；负向对照：带“Daz HD”的物体改用 Blender 细分作参照，DAZ 的 HD 凸起和形状进图（4.6 cm）；不回静止姿势差 5.3 cm；不复原形态键值差 7.3 cm。
  - 8.4 Blender 做的衣服回 DAZ：已完成，本地提交（2026-12-06）。开工前调研见 `docs/调研-2026-12.md` 第 8 节“服装回 DAZ”及 8.4 补查。交换格式升 0.8（回传资产新增 `clothing` 类型，字段 `projection`、`saved_path`，规则 21，包里的 `clothing/` 文件夹）。
    Blender 端“文件 > 导出 > Daz 服装”（选中的是 Blender 里做的网格时，“发送到 Daz”也走这里）：取视图里看到的网格（修改器、形态键求值后），按人物网格物体的相对位置换到人物静止空间，写成静态 DSON 道具 `.duf`（几何、每个角的 UV、每个材质槽一个材质组、Principled 换算的 Iray Uber 数值，多于 4 角的面拆成三角扇，镜像变换时翻转绕序）；对话框选人物和权重来源（人物本身或 G9 的 6 种投影模板），可选让 DAZ 存成资产。
    DAZ 端“Load from Blender”打开道具，把人物骨骼和节点通道临时放回静止值，按显式设置（绑定、面组、区域组、选择图开，形变和模板形变关，贴合并挂到人物，勾“Reverse Source Shape From Target”）跑 Transfer Utility，结果改回 Blender 里的名字和标签，再放回姿势；离建模位置超过 0.1 cm 时提示；要求存资产时用 `DzNodeSupportAssetFilter` 存到内容目录 `People/<人物>/Clothing/<作者>/`（同时生成可穿戴预设）。手写贴身衣物 DSON 的备选没用上。
  - 验收中发现并修掉：DAZ 的静止姿势只把骨骼自身的值归零，控制器加的部分保留（G9 的眼球停在 3°），导入的 G9 因此总有两根骨骼“摆了姿势”，原来按骨骼矩阵判断的静止检查会拒收每一个默认 G9；改成估算姿势让人物网格移动了多少（按顶点权重混合摆过的变形骨骼，超过 0.01 cm 才拒收），眼球在身体网格上没有权重，放行。Transfer Utility 的输出标签是道具的名字而不是标签，载入器改回原标签；载入器报告里的骨骼数原来总是 0（脚本里没有 `getNumBones`），改用 `getAllBones()`。
  - 验收（DS 6.26 独立实例 BxClothFig、BxClothFit，Blender 5.2.3 和 5.3.0；`tests/daz/export_g9_rest.dsa` → `tests/blender/make_clothing_g9.py` → `tests/daz/fit_clothing_g9.dsa` → `tests/blender/check_clothing_g9.py`；run 20261206-001159-ClothFig、20261206-003204-ClothFit）：两版 Blender 各 56 项检查全过，数字相同。
    测试衣物由 `make_clothing_g9.py` 围着默认 G9 生成：上衣 352 顶点、320 面（材质组 TopFabric、TopTrim，权重来自人物本身），裙子 544 顶点、512 面（SkirtFabric、SkirtHem，G9 Dress Loose 模板）；生成器自查静止时没有顶点在身体里（负向对照：早先 128 顶点的上衣有 4 个顶点在身体里，自查不通过）。对照组是 DAZ 自己对同一网格跑 Transfer Utility：同一网格用 OBJ 导入 DS（导入选项全部显式，顶点顺序不变），再用同样的设置跑。
    - DS 里的顶点数、面、每个角的 UV（误差 0）、材质组与 Blender 一致；面组被 Transfer Utility 换成人物的区域（上衣 l_pectoral、r_pectoral、spine1–3），材质组保留。
    - 穿进身体超过 0.1 cm 的顶点（到最近身体面的有符号距离）：静止、姿势 1、姿势 2、身材形变下两件都是 0；姿势 3（种子 12345、幅度 45°，加髋部平移）上衣 10/352（2.84%）、裙子 5/544（0.92%）。每个状态的个数都与对照组相同，顶点与对照组最大相差 0.00018 cm。
    - 姿势 1–3 下最大位移：上衣 2.2、8.4、36.1 cm，裙子 17.4、32.6、41.4 cm。身材形变 BaseMasculine 拨到 1 时，上衣移动 1.92 cm、裙子 2.19 cm。
    - 存成资产后在新场景载入（只映射临时内容目录）：静止、姿势 1、身材形变下与原贴合结果最大相差 0.00005 cm。
    - 再导回 Blender：两件衣服和对照组在 5 个状态下与 DS 最大相差 0.000057 cm（限值 0.001）。
    - 离建模位置：上衣最大 0.161 cm（6 个顶点超过 0.01 cm，中位 0.0000034 cm），裙子 0.058 cm（2 个顶点），都在肚脐附近，与对照组相同；载入器报告的值与测得值一致，上衣超过 0.1 cm 时提示。
    - 时间：载入一件衣服（含 Transfer Utility 和存资产）约 0.3 s，每个状态整包导出约 9 s，整个 DAZ 脚本 138 s。
    - 看过数据后才定的两条口径：离建模位置不设限，只记录并核对与对照组、载入器报告一致（0.16 cm 与 DAZ 自己的结果相同）；重新载入在身材形变下限值放宽到 0.01 cm（自动跟随形变不随资产保存，载入时重新投影；定限值时依据的旧一轮上衣为 0.0021 cm，最终一轮 0.00005 cm），静止和姿势 1 仍是 0.001 cm。
    - 其他负向对照：合成样例里不允许任何姿势偏差时，只摆了无权重骨骼的人物被拒收（`test_clothing_synth.py` 只有这一项变红）；旧一轮 run 上载入器报告检查变红（骨骼数 0）。
  - 已知局限（8.4）：Transfer Utility 勾“Reverse Source Shape From Target”后，默认 G9 上肚脐附近的顶点离建模位置 0.16 cm（上衣）、0.058 cm（裙子），DAZ 自己跑同样设置结果相同；推测来自默认开着的肚脐 HD 形变的基础形状，未核实。Blender 里的面组不保留（被换成人物的区域）。投影模板只验过人物本身和 G9 Dress Loose，其余 5 种模板和 G9 以外的人物没有实测。存成的资产要在映射过的内容目录里 DAZ 才找得到；
    测试只用了临时目录，`addContentDirectory(dir, false)` 只在本次会话有效。交换格式 0.8 要求 DAZ 脚本和 Blender 扩展一起更新。不加平滑修改器：姿势 3 下上衣 2.8%、裙子 0.9% 的顶点穿进身体超过 0.1 cm（与 DAZ 自己的结果相同），需要时由用户在 DAZ 里加平滑或改衣服。静止检查按基础网格的顶点位置、用线性混合估算姿势带来的位移，不考虑双四元数蒙皮，也不看形态键和其他修改器。
  - 2026-12-06 修正（第 8.4 项完成后的修复，规划外；DazBlenderMCP 报告、用户经主会话发起，用户批准“按建议修”）：载入衣服后撤销，未贴合的道具回到场景根。
    - 原因（DS 6.26 实测，`tests/daz/probe_undo.dsa` 五轮）：Transfer Utility 会丢掉所在 hold 里在它之前记录的所有撤销项（嵌套 hold 也挡不住），在它之后的保留，包括它自己“移除原道具”的那一项。所以把 `loadPackage` 包在一个 hold 里（DazBlenderMCP 的做法）时，撤销会把道具加回来；载入器“放回静止姿势”那一步被丢掉、“放回姿势”那一步保留，人物停在静止姿势；同一 hold 里在衣服之前记录的形变、姿势、贴图和调用方自己的改动都撤不回去。DAZ 对 Transfer Utility 的重做也有问题：贴合物体回来了，骨骼却不在场景里，再撤销一次留下 138 根散骨。“Load from Blender”原来不开 hold，撤销只撤掉 DAZ 自己记的那条“加载”，看起来什么都没变。
    - 改法：`dbb_import.js` 的 `loadClothing` 整个在锁住的撤销栈里做（打开道具、静止姿势、Transfer Utility、改名、放回姿势、存资产），这一步什么都不记录，Transfer Utility 也就丢不掉别的；“Load from Blender”的整个载入合成一个撤销步骤（`beginUndo()`/`acceptUndo("Load from Blender")`）。没采用的做法见 `docs/ai/agents/live-testing.md`“Daz: undo”：其中保留原道具（`setRemoveOriginalTarget(false)`）能让撤销干净，但贴合结果比默认 Transfer Utility 偏 0.124 cm，会破坏 8.4 与 DAZ 自己结果一致的验收。
    - 验收（DS 6.26 独立实例 BxUndoCloth；`tests/daz/make_undo_job.py` 生成的包，416 顶点的裙子加 5 根骨骼的姿势预设，不含 DAZ 内容；`tests/daz/undo_clothing.dsa` + `tests/daz/check_undo_clothing.py`）：随机摆姿势的 G9，一个 hold 里先移动一个载入器不碰的空节点再载入整包，撤销、重做、再撤销。
      旧代码（run 20261206-193734-UndoCloth）11 项失败：道具回到场景根、空节点的改动和姿势没撤回（差 15°）、重做后姿势差 13.5°、再撤销留下 138 根散骨，“Load from Blender”撤销后姿势差 54.6°。改后（run 20261206-193937-UndoCloth）全部通过：撤销后没有道具，空节点和姿势回到载入前（差 0），贴合的衣服留着、只有自己的 18 根骨骼；重做与载入后相同；“Load from Blender”是一个名为“Load from Blender”的撤销步骤，撤销后姿势复原；
      贴合误差与旧代码那一轮逐位相同（0.111465 cm）。`tools/check.py` 的 236 个自测在三个 Python 上通过。两轮后独立实例的文件夹和注册表键都已删除，`RecentFiles.txt` 被改后已还原。
    - 影响：DazBlenderMCP 的 `tests/daz/check_item5b.py` 断言了撤销后多出未贴合的道具（`node_count` 比载入前多 1），要改成断言没有道具、贴合的衣服留着，并重跑 `accept_item5b.py`。`loadPackage` 的参数和返回值不变。
    - 已知局限：载入衣服不能撤销，撤销后贴合的衣服留在场景里，要手动删除；只载入衣服时“Load from Blender”仍会推一个撤销项（里面记了什么、撤销它有什么效果未查）；撤销测试的包只有姿势预设和衣服，形变和置换贴图在同一 hold 里的撤销没有实测。
  - 已知局限：DAZ 里同名形变在宿主和 Geograft 上是两个滑块，拨宿主的那个不会带动 Geograft 一侧（实测 DAZ 给了跟随链接但取值不跟）；静止时导出的包缺少被乘法因子压成 0 的组合修正形变在跟随物体上的投影（短裤 21 个对姿势下的 23 个），在 Blender 里摆到这些组合时衣服少这一份修正；push 修正器（卡通描边壳）不导出，只提示；HD 形状只核对了多级精度最高级，较低的级别是 Blender 自己由最高级推出来的，没有和 DS 的同级网格比。烘焙只烘选中的角色网格（Geograft 和跟随物体不烘）；“Daz HD”上高于 HD 级数的细节不烘（提示）；
    只写置换贴图，不写法线贴图；用户自己的多级精度以 Blender 的细分为参照，DS 自己的细分与它在 G9 上的差没有查（第一部分的负向对照里 Blender 非极限面细分与 DS 的 HD 点差到 4.9 cm，原因未查），这条路径只在合成样例上验过；没做“贴图 gamma 保持自动”的负向对照，gamma 1 是否必需未实测。
