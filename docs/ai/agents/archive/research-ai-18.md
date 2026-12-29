# 调研第二部分第十八节：补充调研（2026-12-07 第十轮，第 8、9 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：两路并行，只读：GitHub（`gh api` 读源码和 issue，钉在具体提交上）；论坛、发布说明和客户端文档（网页抓取；developer.blender.org 返回 403，改读 projects.blender.org 上 developer-docs 仓库的原始 markdown）。X 只用网页搜索，4 次 `site:x.com` 搜索都没有收录到帖子，没打开 x.com；Reddit 跳过。

**用户和事故（10 月到 12 月）**

- DazPilot 帖子（[DAZ 论坛](https://www.daz3d.com/forums/discussion/764791/daz-pilot-just-launched-daz-mcp-for-using-daz-with-ai-models)）：File > Save 弹出的缩略图提示会卡住远程保存；作者建议跑会删东西的脚本前先保存，“因为撤销可能失败”。
- 付费的 [SceneAgent MCP Plugin Edition](https://www.renderhub.com/auravix-studio/sceneagent-mcp-plugin-edition-for-daz-studio-4-and-6)（09-30）也把工具分成只读、可撤销、破坏性三类，说破坏性的要“明确确认”，没说怎么确认；没有 HDRI、导出、保存工具。
- Blender Lab MCP（[issue 列表](https://projects.blender.org/api/v1/repos/lab/blender_mcp/issues?state=all)）：#69 启动器吞掉 stdout 时调用报假错误，客户端重试“会重复导出或写文件”；#77 有人要撤销集成、权限和只读模式。
- [MeltFlex 实测](https://www.meltflexai.com/blog/connect-claude-to-blender)（10-13）：布置一个房间约 0.7 美元；打灯仍要人判断；官方服务器没有 HDRI 工具；建议在副本上工作。
- BlenderArtists、devtalk、HN 上 10–12 月没有新内容，也没有新的“代理删了我的东西”报告。

**同类项目的做法**

- Blender：
  - ahujasid/mcp-for-blender：09-30 起只剩 12 个给模型的工具，导出改走执行代码；没有删除、保存工具和确认。导入 HDRI 改为每次新建一个 World，不再清空 `worlds[0]` 的节点（注释说旧做法毁掉手搭的节点且没有撤销步，`addon.py` `69efd71`，12-04）。
  - Blender Lab MCP v1.0.3（09-11）：没有世界、导出、删除、保存工具，只在服务器说明里写“不经确认不做破坏性修改”。
  - blenderwright v3.1.1（11-18）：`export_file`、`save_file`、`delete_object`、`set_world_background` 都不确认、不查覆盖，README 写明没有撤销集成。值得学的一点：导出选项按导出器自己的 RNA 属性校验，拒绝字符串类型（路径）的选项。
  - [djeada/blender-mcp-server](https://github.com/djeada/blender-mcp-server/blob/main/docs/tools.md) v0.3.0（12-01）最谨慎：世界是自定义、共用或链接的时候 `blender_world_set` 返回冲突，由调用方选 `new_world`（旧世界加假用户保留）或 `replace`，每次一步撤销；保存覆盖别的已有文件要 `overwrite=true`，打开文件要 `discard_changes=true`，还原要 `confirm`。
  - PatrykIti/blender-ai-mcp 用 elicitation，客户端不支持时退回一个 `{"status": "needs_input", ...}` 的结果。
- DAZ：
  - dazpy（bluemoonfoundry/daz-script-server `b46d41b`，12-06）：环境设置的持有者先找场景里 `inherits("DzEnvironmentNode")` 的节点，再到 `App.getRenderMgr().getRenderElementObjects()` 里按类、按标签 “Environment Options”、按序号 3 找；
    `findProperty("Environment Mode").setValue(0..3)`（0 穹顶和场景、1 只有穹顶、2 太阳和天空、3 只有场景），`findProperty("Environment Map").setMap(路径)`。
    它的 [HDRI 设计文档](https://github.com/bluemoonfoundry/daz-script-server/blob/main/docs/superpowers/specs/2026-08-07-dazpy-hdri-environment-design.md)：`setMap` 给不存在的路径会弹模态框，一次实测把 DAZ 弄崩了；属性还有 `Draw Dome`、`Environment Intensity`、`Dome Rotation`、`Environment Lighting Resolution`。
  - 导出：`App.getExportMgr().findExporterByClassName("DzFbxExporter"|"DzObjExporter")`，`new DzFileIOSettings()`，`getDefaultOptions(settings)`，`setIntValue("RunSilent", 1)`（不设就弹选项框），`writeFile(路径, settings)`。
    FBX 的选项名两处说法不一：Daz 官方示例 “Silent FBX Export” 用 `doSelected`、`doFigures`、`doMorphs` 等，dazpy 用 `IncludeSelectedOnly`、`IncludeFigures`，DS6 认哪套要实测；OBJ 的 `SelectedOnly`、`IgnoreInvisible`、`CollectMaps` 两处一致。
  - 保存：`Scene.saveScene(路径)`；SDK 参考写明给了文件名就成了场景以后的保存位置（等于“另存为”），文件名为空又没保存过时会弹框。DAZ 只在作者名和偏好设置里的一致时才让覆盖保存场景（[论坛](https://www.daz3d.com/forums/discussion/comment/7290276)，保护商店文件）。bluemoonfoundry 修“另存副本”的事故（#79，12-01）用的是先把原文件拷到一边、存完再放回。
  - 删除：MictlanLabs 的 `node_delete.dsa` 注释说 DS6 一移除节点就销毁它，人物会带走穿在上面的东西，没有撤销；bluemoonfoundry 的 `daz_delete_node` 说只能从文件重新载入恢复。SDK 里有 `DzDeleteAction`（“Delete the Selected Item(s)”），放在 `beginHold` 里能不能撤销没人测过。
  - MictlanLabs 的 `environment_set.dsa` 在没有持有者时自己 `new DzEnvironmentNode()` 加进场景，但它按标签找属性，在 DAZ汉化 下会失效。
- 工具说明的预算：bluemoonfoundry 的 CI 限默认档的工具定义合计 18,000 字符、单个工具 6,000 字符，示例挪进单独的指南文件（`tests/test_profile_budget.py`，12-06）。

**版本和缺陷**

- DS6 更新日志最新列到 6.26.2026.33617（本机 30901）。29621 到 33617 之间没有环境、导出、脚本保存相关的条目。32300 修了两个和删除有关的问题：删相机或灯光、清空场景时每个视口多出一个隐藏的 UV 视图；正在拖动时删节点视口卡在快速绘制。30901 仍有这两个问题。29621 让 Auto-Fit 成为单独的撤销步，`DzAssetIOMgr` 新增 `ShowLoadOptionsDialog` 载入选项。
- Blender 5.3：World、导出器、保存的 Python API 没变；新增只读的 `window_manager.undo_stack`，可以核对工具确实压了撤销步。5.3 核心：编辑模式下也记全局撤销；新的项目系统和 `{project_root}` 路径模板；保存时只写直接链接的打包 ID。glTF 导出加了 KTX2，没有参数改名。5.4 是 alpha（到 2027-02-03），Python API 只弃用了笔刷字段，FBX 导入默认开 “Auto Bone Orientation”。5.3.1 还没出。
- Blender 5.0 起 `world.use_nodes` 是空操作，`worlds.new()` 自带节点树；`wm.usd_export` 去掉了 `export_textures`、`visible_objects_only`。
- [blender #167406](https://projects.blender.org/blender/blender/issues/167406)（11-30）：保存后重新打开的文件里，撤销或重做删除物体会静默恢复错的 ID 指针，或者崩溃；5.2.5、5.3.0 都有，12-03 的修复只进了 main。删除物体的撤销因此不能当成安全网。
- [blender #166158](https://projects.blender.org/blender/blender/issues/166158)：材质连了输出节点的 Thickness 时 glTF 导出后退出崩溃，5.2.5 已修。

**MCP 客户端**

- Claude Code（[MCP 文档](https://code.claude.com/docs/en/mcp)，12-07 读）：服务器说明和预先载入的工具说明截到 4,096 字符，经工具搜索载入的截到 16,384；工具搜索只匹配前 4,096 字符；工具可用 `_meta["anthropic/alwaysLoad"]` 不延迟载入。`-p` 和 SDK 里 elicitation 被取消，`requiresUserInteraction` 的工具在 `-p` 和 `dontAsk` 模式下被拒。
  elicitation 只在终端里能用：桌面版 Code 页自动拒绝（[#105334](https://github.com/anthropics/claude-code/issues/105334)，12-07 在 2.1.337 复现），VS Code 扩展自动拒绝（[#98256](https://github.com/anthropics/claude-code/issues/98256)），`.mcpb` 扩展拿不到这项能力（[#114333](https://github.com/anthropics/claude-code/issues/114333)）。
- Codex 0.172–0.174（11-24 到 12-04）：stdio 服务器默认延迟启动；`mcp_connection_sharing` 默认开，服务器协商到 2026-07-28 时多个对话共用一个服务器进程（[#57211](https://github.com/openai/codex/pull/57211)、[#62552](https://github.com/openai/codex/pull/62552)；`mcp_2026_07_28` 开关仍默认关，本项目会不会被共用是推断）。
  审批策略为 never 和 `codex exec` 时 elicitation 不问就回 `decline`，和用户拒绝分不出来（[#30978](https://github.com/openai/codex/issues/30978)，[#60400](https://github.com/openai/codex/issues/60400) 按设计关闭）。
- Cursor：开多个窗口时 elicitation 请求会发错窗口并被自动拒绝（论坛 165391，08 月）；藏在折叠行里的表单 60 秒超时，官方说 11-19 前已修（论坛 172829）。说明截到 6,500 字符是 2025-12 的说法，现在的版本没核实。
- MCP 2026-07-28：工具调用中的 elicitation 以 `InputRequiredResult` 返回、客户端带 `inputResponses` 重试，和 2025-11-25 由服务器发 `elicitation/create` 是两套路径。提案 SEP-1862（注解按参数变化）09-02 关闭，没有采纳。

**对第 8、9 项的启示**

- 确认不能只靠 elicitation：好几个客户端不显示就拒绝，回来的结果和用户拒绝一样，支持两代协议还要写两套。破坏性操作用工具自己的参数把关（先预览、凭一次性令牌执行；令牌绑定参数和实例、短时有效、只用一次，因为 Codex 可能多个对话共用一个进程），Claude Code 再加 `requiresUserInteraction`。
- 世界和 HDRI：Blender 不清空已有的世界，自定义、共用或链接的世界另建新的；DAZ 按类找环境持有者、按内部名找属性、模式按序号，`setMap` 之前先查文件存在，持有者在第一次 Iray 渲染前是否存在要实测。
- 导出和保存：目标已存在时拒绝，除非明确要求覆盖；列出写下的每个文件（OBJ 的 `.mtl`、glTF 的 `.bin` 和贴图、USD 的 `textures/`）。Blender 的导出选项按导出器的 RNA 校验；DAZ 一律设 `RunSilent`，选项名先用 `getDefaultOptions` 列出来再校验。DAZ 的 `saveScene(路径)` 等于“另存为”。
- 删除：DAZ 的移除可能撤销不了，Blender 在重新打开的文件里撤销删除有已知缺陷，所以删除按不可撤销对待，走确认，结果建议先保存。
- 工具说明：每个工具的说明控制在 4,096 字符以内，搜索会用到的词放在开头；给整份工具定义设预算并由测试把关。

**没核实的**：DS6 认哪套 FBX 选项名；`DzDeleteAction` 在 `beginHold` 里能否撤销；环境持有者在第一次 Iray 渲染前是否存在；Codex 是否真会共用本项目的服务器进程；Cursor 现在的说明长度上限；DAZ 4.24 在 2025-12-29 的 4.24.0.4 之后有没有新版（只看了搜索摘要）。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `"blender mcp"`、`"daz studio" claude`、`claude blender HDRI`；Reddit 的 r/Daz3D 里搜 `MCP`、`Claude`、`HDRI script`、`save scene script`、`SceneAgent`，r/blender 里搜 `MCP deleted`、`MCP export`、`claude connector HDRI`。
