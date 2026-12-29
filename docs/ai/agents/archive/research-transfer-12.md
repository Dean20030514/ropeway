# 调研第三部分第 12 节：使用简便化（2026-12-07，第 12 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，三路并行，全程只读：GitHub 经 `gh`（没克隆）；DAZ 论坛、BlenderArtists、Blender 开发文档经网页抓取；Bitbucket、developer.blender.org、cgchannel 和部分 DAZ 论坛页拒绝自动抓取，只看到搜索摘要的标“未核实”；X 只用网页搜索，没开浏览器；Reddit 不让自动访问。

平台和竞品的新变化（自第 11 节以来）：

- DAZ：公开版仍是 6.26.2026.30901。私有通道又出了 6.26.2026.32300 和 33617（[更新记录](https://docs.daz3d.com/public/software/dazstudio/6/change_log)，页面 2026-12-03 改过，两版都没写日期）。32300 修了挂在人物或骨骼上的 Strand-Based Hair 在渲染、**导出**、预览时父级变换被套两次的问题，还改了脚本里包装对象（`new Number()`）传给 `DzSettings.fromMap()`、`DzSettingsHelper.set()`、`DzMap.setValue()` 的读法。等它公开后要重测第 8.2 项（AGENTS.md：新 DAZ 版本要重编、重测）。SDK 页面没变。
- Blender：5.4 在 alpha，2027-02-03 进 beta，2027-05-11 发布（[里程碑](https://projects.blender.org/blender/blender/milestone/52)）；5.2.6 预计 2026-12-15，5.3.1 还没定。5.4 目前的 Python 改动里，`FCurve.is_valid` 弃用（恒为 True），另加独立的 OpenPBR BSDF 节点；形态键、驱动、骨骼集合、Rigify、动作 slot、网格缓存、扩展清单都没有改动（扫了 2026-11-15 到 12-07 的 711 个提交）。本仓库没有用 `FCurve.is_valid`，也不改修改器或约束的名字（2026-12-02 修的“改修改器名会连带改掉驱动目标骨骼名”影响不到）。
- 竞品：Diffeomorphic 5.3.0（2026-11-26）之后只做兼容维护，新加的“Volume Skin”皮肤用 236 个 G8/8.1/9 角色的 DAZ 渲染图标定；官方桥和 DazBridgeUtils 没有新动态；DazScriptServer 到 v2.20.0；StrandBridge 的 RenderHub 页面 404；新出现 DAZ Asset Management 0.2.1（建在 Diffeomorphic 之上，从 DAZ 智能内容发资产进 Blender 资产库，[手册](https://github.com/Shoe-Lac3/dam-manual)，许可不明）。

用户在简便性上的抱怨（2026 年为主）：

- 设置藏在偏好设置的开关后面，用户以为功能“没了”（[论坛 775666](https://www.daz3d.com/forums/discussion/775666/several-diffeomorphic-questions-uv-maps-custom-morph-categories)）；一个默认没勾的选项让人查了两周。
- 预设不会记住，每次都要重选（[论坛 769341](https://www.daz3d.com/forums/discussion/769341/diffeomorphic-easy-import-default-settings)）。
- 顺序固定：先载入形变再转 Rigify、先合并 Geograft 再传形态键，顺序错了没有提示或直接出 Python 报错。
- 增量添加：角色已在 Blender 里，再加一套衣服或一个姿势要约 8 步，或者整个重新导出（[论坛 769636](https://www.daz3d.com/forums/discussion/769636/diffeomorphic-workflow)、[765041](https://www.daz3d.com/forums/discussion/765041/importing-new-outfits-for-a-daz-model-imported-into-blender)）；第 11 节记下的另一路调研也有约 6 处同类需求。
- 内容库路径出错时静默少导东西（马鞍和缰绳没了，重存“根路径”才好，[论坛 773186](https://www.daz3d.com/forums/discussion/773186/diffeomorphic-and-daz-horse)）。
- 两端要各自装、各自升级，版本对不上时不知道哪边旧（[Diffeomorphic #88](https://github.com/Diffeomorphic/import_daz/issues/88)）。

同类工具里证明可行的做法：

1. **交换包自带上下文，接收方不用设置**：Diffeomorphic 2025-05 起把内容根目录写进 .dbz，“存根路径”“载入根路径”两步就没了（官方博客，未核实）；GoZ 按物体名对应；CC 的工具带 JSON 附件。
2. **沿用上次设置一键发送，只在真有歧义时问**：GoZ 只在第一次选目标程序、拓扑变了时问“重投影还是替换”（[Maxon 帮助](https://help.maxon.net/zbr/en-us/Content/html/user-guide/zbrush-other-programs/goz/workflow/workflow.html)）；Blender 的界面准则说先按上次的设置执行、再在“调整上次操作”面板里改，模态对话框只用于丢数据和安全（human interface guidelines 的 paradigms、dialogs 两页）。
3. **自动接收开关加看得见的状态**：GoB 的 Import 开关、Zbrush Bridge 的 Auto-Sync，和我们的信箱一样。
4. **装好就能用**：官方桥“装上了却要自己去偏好设置启用”是最多人放弃的地方（[DTB #167](https://github.com/daz3d/DazToBlender/issues/167)）。CC 工具提示“Rigify add-on is not installed”，其实是没启用，用户找了几天（[cc_blender_tools #277](https://github.com/soupday/cc_blender_tools/issues/277)）。
5. **报错写出缺什么和另一条路**：send2ue 的“请在 Unreal 里启用 Groom 插件，或关掉 Groom 导入设置”（[#533](https://github.com/poly-hammer/BlenderTools/issues/533)）。

反面：大的选项对话框、看不懂的形变挑选（[DTB #11](https://github.com/daz3d/DazToBlender/issues/11)）；手填、格式脆弱的路径；可选功能默认开着、出错时挡住全部导出；旧版本或旧配置悄悄生效（[DTB #149](https://github.com/daz3d/DazToBlender/issues/149)）；静默失败。

对照 Ferry 0.1.0 的现状（读代码和《安装与使用》）：DAZ→Blender 每次 3 次点击、2 个对话框（8 项的设置框和结果框）；第一次 Blender→DAZ 要在对话框里填内容目录，而 `install.cmd` 早已从注册表读到了它（`ContentDir0`）；加 Rigify 控制骨架前要自己去偏好设置启用 Rigify；偏好设置里的“信箱文件夹”DAZ 端跟不上，一改两边就互相看不见；“发送到 Daz”等 DAZ 回复时用 `sleep` 阻塞界面，最长约 70 秒；再发一件衣服时会再导入一整个人物。

结论：做法按 `docs/ai/agents/history.md` 第 12 项和“已答复”第 16 条。

X：`site:x.com` 搜“daz blender”“diffeomorphic”“daz to blender”“daz3d blender”“genesis 9 blender”，没有相关结果（只有 2020、2025 年的旧帖）。Reddit 可以自己搜：“Blender 5 daz bridge”“Diffeomorphic 5.3”“Daz Studio 6 Blender”“Genesis 9 Rigify”“StrandBridge”。
