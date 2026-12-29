# 调研第三部分第 13 节：精修、增量更新、性能、发布准备（2026-12-07，第 13–16 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，五路并行，全程只读：GitHub 经 `gh api`（没克隆）；Blender 源码经 projects.blender.org 的 Gitea 接口（网页和 blender.org/download 对自动抓取返回 403）；DAZ 论坛、BlenderArtists、微软和 GitHub 文档经网页抓取；X 只用网页搜索（`site:x.com` 搜“daz blender”“diffeomorphic”“genesis 9 blender”，没有结果），没开浏览器；Reddit 不让自动访问，可以自己搜：“Blender 5.3.1 daz”“Diffeomorphic 5.3 update”“Genesis 9 add outfit to existing Blender figure”“daz to blender pose only”。另有一路只读审计本仓库的代码。

平台和竞品（自第 12 节以来）：

- DAZ：公开版仍是 6.26.2026.30901，更新记录还是 2026-12-03 那版，32300、33617 没有转公开；SDK 页面没变。插件不用重编。
- Blender：5.3.1 的发布提交已在 `blender-v5.3-release` 分支（6dba84d904，未打标签，回移的都是 EEVEE、读文件加固和骨骼集合崩溃修复，不动 Python 接口）；5.2.6 的里程碑是 2026-12-15。5.4 alpha 新增的 Python 改动只有 `StringProperty(subtype='BYTE_STRING')` 要求 `bytes`，本仓库没用。两个小版本出来后重跑测试。
- 竞品：Diffeomorphic 5.3.0 之后没有新版本，12-06 新开、12-07 修好两个问题（修正器公式里空的 `push` URL 让导入中止的 #132；HD 网格缺 G8.1 的 UV 集的 #133，[链接](https://github.com/Diffeomorphic/import_daz/issues/133)）；官方桥、DazBridgeUtils 没有新动态；bluemoonfoundry 另有 `daz-mcp-server` v0.11.0（与 DazBlenderMCP 相关）。新仓库 Phrenosynthe/autonomic（12-08，GPL-3.0，Blender 5.1+ 扩展）在已有动画上烘呼吸、视线和眨眼，认 G8/G9 骨骼名和 ARKit 通道，与 Ferry 互补。
- 论坛：Blender 分类 12-05 之后没有新帖；[“DAZ to Blender 5”](https://www.daz3d.com/forums/discussion/772291/daz-to-blender-5)（12-04）说官方桥不支持 Blender 5，变通是在 4.3 里导入再用 5.2 打开；Diffeomorphic 5.3.0 的帖子里有人问 Windows 上两端怎么一起升级。
- 待核实：`dbb_export.js` 只写几何体当前的 UV 集，各表面用不同 UV 集的人物（如 G8.1）可能不对，值得实测（来自 Diffeomorphic #133 的推断）。

增量更新（人物已在 Blender 里，只发姿势、动画、形变，或给转过 Rigify 的人物加衣服）：

- Diffeomorphic：套姿势和动作时目标就是当前选中的物体，不核对身份；骨骼名先查转换表（骨架类型不同时，如 `genesis9-rigify2.json` 把 `l_upperarm` 映到 `upper_arm_fk.L`），再按真名、大小写和左右猜，对不上的只打在控制台；Rigify/MHX 上先切到 FK 再给 FK 控制器打键。给已有网格加形变只按顶点数匹配，不符就报“Vertex count mismatch”；
  衣服上的形变按就近传递，出过嘴部形变落到眼睛上（[#21](https://github.com/Diffeomorphic/import_daz/issues/21)）、宿主和 Geograft 同名形变出两个死滑块（[#124](https://github.com/Diffeomorphic/import_daz/issues/124)）。
  转 Rigify 只给转换时已在的网格改顶点组名（`DEF-`），维护者建议最后再转（[#95](https://github.com/Diffeomorphic/import_daz/issues/95)），转后合并的衣服摆姿势时出错（[论坛 668921](https://www.daz3d.com/forums/discussion/668921/diffeo-rigify-or-mhx-and-merge-rigs)）。
- 官方桥：DazBridgeUtils 有 Pose、Animation 类型，Blender 桥把 Pose 关了，动画包没有套到已有人物的路径；它的“Import Pose”按物体名在下拉框里选人物，只读第一帧、跳过形变通道，G9 姿势出错（[#227](https://github.com/daz3d/DazToBlender/issues/227)），转 Rigify 后表情驱动丢失（[#172](https://github.com/daz3d/DazToBlender/issues/172)）。
- CC 工具（cc_blender_tools）：Data Link 先按 link id、再按名字找角色；动作只复制目标上存在的通道（对不上的静默丢掉），自己建槽位；转过 Rigify 的角色烘焙重定向到控制器。出过只读四元数、欧拉控制器（肩）的旋转全丢的问题（[#397](https://github.com/soupday/cc_blender_tools/issues/397)）。
- GoB：按物体名匹配，拓扑（含面）完全相同时才保留顶点、只写新坐标，否则重建网格，因为按下标保留权重可能“静默地挂到别的顶点上”（[#527](https://github.com/JoseConseco/GoB/issues/527)）。
- Blender 5.x 动作槽位：给 `animation_data.action` 赋值时只按上次用的槽位名、与 ID 同名的槽位、唯一一个没用过的槽位自动选，否则这个 ID 不动；要显式设 `action_slot`，形态键要在 `mesh.shape_keys` 自己的 AnimData 上建 KEY 槽位；5.0 起没有 `action.fcurves`，用 `anim_utils.action_ensure_channelbag_for_slot`（[5.0 说明](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/release_notes/5.0/python_api.md)）。
- 对 Ferry：Ferry 的 Rigify 控制骨架不改 DAZ 骨骼名，网格仍由 DAZ 骨骼变形（`rigify_rig.py` 开头的说明），12.4 只因 `dbb_rigify` 拒绝挂载，所以“Rigify 上挂衣服”基本是放开这条；身份核对沿用 12.4（别的工具都不核对，这是错位的来源）；有好几个时要用户选，不替用户猜；动作显式建槽位；对不上的骨骼和滑块报出来，不静默丢掉；不按就近传递给衣服加形变。

性能与包体积（用 Blender 5.3 自带的 Python 量 `work/daz-runs/` 里已有的包，没启动 Blender 和 DAZ）：

- 现状：形变增量存成 JSON `[i,dx,dy,dz]`，每个约 69 字节；G9 物体 22.1 MB，其中形变 15.6 MB（341 个、22.7 万个增量，只占稠密数组的 2.6%）；Mavick 头发（43.4 万顶点、108 个投影形变）151 MB。带 398 个滑块的 G9 导入共 5.18 秒，读包 3.35 秒（61.9 MB 的包 `read_package` 2.24 秒，其中解析 0.87 秒、纯 Python 的逐元素校验约 1.4 秒）、建网格 0.90 秒、驱动 0.77 秒。DAZ 导出 15.3–20.8 秒，其中 prime（auto-follow）8.6 秒、写文件 4.3–5.1 秒。
- 无损：把 178 万个增量、权重和 UV 都转成 float32，一个值都没变（DAZ 的数据本来就是 float32），静止顶点最多变 4.5e-8 cm。float16 误差 9.7e-4 cm（G9）到 1.95e-3 cm（头发），超出 0.001 cm 的验收；按 1e-5 cm 步长的 int16 范围不够。
- Blender：`foreach_set` 只有缓冲区是 float32 时才直接拷贝，Python 列表和 float64 数组逐项转换（`bpy_rna.cc` 的 `foreach_compat_buffer`），标准库 `array('f')` 也算；实测建形态键 G9 86 → 6 毫秒、19 个形变的头发 551 → 44 毫秒。5.2、5.3 都自带 numpy 2.3.4 和 zstandard 0.25.0。到 5.3 为止没有稀疏形态键（2025-01 开发会议提过）；
  5.1 把形态键求值提速 2.3–4 倍（[#149405](https://projects.blender.org/blender/blender/issues/149405)）。形态键内存是稠密的：G9 103 MB，Mavick 头发 562 MB（填充率 2.1%）。导入操作注册了撤销，撤销栈可能多存一份形态键（未核实，要量峰值内存）。
- 竞品：Diffeomorphic 用 Python `json` 解析 gzip 的 .dsf，只缓存基础人物的；只对移动 20% 以上顶点的形变用 numpy，其余逐顶点加；每个形变两个 Python 驱动；论坛 2024-12 报“5–10 分钟”、CPU 约 3%（[帖子](https://www.daz3d.com/forums/discussion/714736/diffeomorphic-super-slow-import-speed)）。官方桥走 FBX 加 DTU；Blender FBX 导入器的 numpy 补丁对脸部形态键只快 1–3 倍（[PR #104491](https://projects.blender.org/blender/blender-addons/pulls/104491)）。“9 GB 内存”一说只见于搜索摘要（未核实）。
- DAZ Script：`DzMorphDeltas` 只有按下标的 `getDeltaIndex`/`getDeltaVec`，没有批量读；`DzFile.writeBytes(ArrayBuffer)` 已实测（330 万个点填充 0.4 秒、写 0.1 秒，见 platform-facts）；`DzGZFile` 不能直接写二进制。
- 排序后的做法：大数组改二进制旁文件（无损，G9 形变 15.6 → 3.6 MB，读包估计 0.3 秒以内，要升格式）；整块校验（约省 1.4 秒，不改格式）；float32 缓冲；查 prime 和撤销栈；压缩只作可选（字节重排后 zstd-3 再小 2.5 倍，但 DAZ 写不了）；不做 float16 和量化。

发布到 GitHub：

- CI：actions/checkout v7.0.1、actions/cache v6.1.0、actions/setup-python v7.1.0（2026-12-07 查的最新版）。Blender Linux 版从 `download.blender.org/release/Blender5.x/blender-5.x.y-linux-x64.tar.xz` 下载（约 370–390 MB，旁边有 `.sha256`），按确切版本缓存，下载要重试（对非浏览器客户端偶尔 403）；缓存 7 天不用就被清，每月跑一次基本都要重下。公开仓库的标准 runner 免费，仍按全局约定省额度。
  `tools/check.py`、`blender_run.py`、`build_blender_ext.py` 现在只认 Windows 的 Blender 目录结构。DLL 编不了（SDK 不能上传），发布包在本机生成，先建草稿 Release 再发布（不可变发布要求这个顺序）。
- Windows：资源管理器解压会把“来自网络”的标记带给解压出的文件，下载的 `.cmd` 会弹“Windows 已保护你的电脑”（更多信息 → 仍要运行）；先对 zip 运行 `Unblock-File`。Smart App Control（Windows 11）拦来自网络的 `.cmd`、`.bat`、`.dll` 且不能放行，并检查每个加载的 DLL（[说明](https://textslashplain.com/2026/04/28/smart-app-control/)），推断它开着时未签名的插件 DLL 加载不了：一键互传不能用，文件交换照常。`.cmd` 不能签名。
  SignPath Foundation 要求可验证地从源码构建、没有专有组件，用 SDK 在本机编的 DLL 大概不符合；Azure Artifact Signing 基础版每月 9.99 美元，个人开发者只限美国和加拿大，验证 1–30 个工作日。
- 仓库文件：issue 表单收集 Ferry、DAZ、Blender、Windows 版本、方向、人物代数、Smart App Control 状态、DAZ 日志和 Blender 控制台输出，提醒不要附 DAZ 素材；SECURITY.md 开私下报告；CONTRIBUTING 写明贡献按 GPL-3.0-or-later 加第 7 节例外（只有版权人能给例外，FSF 建议每个文件写声明，`daz/plugin/src` 还没有文件头）。
- 名称：没有叫 Ferry 的 Blender 扩展、DAZ 插件或有名的插件；GitHub 上“ferry”重名多（lanyulei/ferry 6.6k 星、WeChatFerry 等）。候选仓库名 `ferry-3d`、`ferry-figures`、`ferry-character-bridge`、`ferry`，描述里写“for Daz Studio and Blender”，加 topics。Blender 扩展条款说扩展名不要带“Blender”，没找到 DAZ 的商标使用政策。
- 发布告：DAZ 论坛的 [Freebies](https://www.daz3d.com/forums/categories/freebies) 或 Blender 讨论区（链到别的商店算商业帖会被删）；BlenderArtists 的 [Released Add-ons and Extensions](https://blenderartists.org/c/resources/released-scripts-and-themes/50)，要标免费或商业。
- 要用户定的：仓库名；提交邮箱（现在的提交不是 noreply 地址，推送后公开）；首发版本号（AGENTS.md 与 CHANGELOG 不一致）；是否开不可变发布；是否代码签名；在哪里发布告。

本仓库代码审计（只读，没跑测试）：

- 生产代码已经很紧：没有 Blender 5.2、DS 6.26 以下或旧格式版本的代码，也没有开关；能删的约 70 行（`formula.control_expression`、`formula.source_key` 没有生产调用，`formula.driver_expression` 只剩测试在用；importer、exporter 里几个与 `pose` 模块重复的矩阵小函数；DAZ 脚本里两份 `settle`、`folderOf`）。
- `src/dbb_format/synth.py`（882 行测试数据生成器）随扩展发布，但扩展里没人用它。
- 测试约 700–1000 行可省：23 个 Blender 测试脚本结尾 4 行相同；DAZ 的蒙皮模型抄了 4 份、骨骼误差循环 5 份；`chunk` 抄了 7 次等；21 个 `.dsa` 的 `readJob` 相同。没有引用的脚本：`tests/daz/probe_export.dsa`、`tests/daz/smoke.dsa`、`tests/blender/smoke.py`、DazScriptServer 的探测脚本。
- DazBlenderMCP 实际用到的接口比 AGENTS.md 登记的多：`exporter.figure_parts`、`exporter.ExportError_`、`clothing.ClothingError`、`dson.DsonError`、`dson.read_dson`、`tools/build_blender_ext.py` 的 `assemble()` 和 `EXT_ID`。

结论：做法按 `docs/ai/agents/history.md` 第 13–16 项和“已答复”第 18 条。
