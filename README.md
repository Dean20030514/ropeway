# DazBlenderMCP

让 AI 助手经 MCP 操作 DAZ Studio 6 和 Blender 5.x（“AI to DAZ”和“AI to Blender”）。用自己的本机通道，不依赖 DazScriptServer 及其所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥。

## 状态

第 1 项（通道规格和 MCP 服务器核心）已完成：服务器已能和 MCP 客户端对话（新旧两代协议），经本机信箱把工具调用交给 DAZ 或 Blender。

第 2 项（DAZ 端插件 `dsp_DazBlenderMCP.dll`）已完成，在独立 DAZ 实例里实测验收通过。工具有场景摘要、节点详情、视口截图和执行 DAZ Script（默认关，要你在 DAZ 菜单 Connect > DazBlenderMCP 里自己打开，只管本次会话）。

第 3 项（Blender 扩展 `dazblender_mcp`，Blender 5.2 起）已完成，在 Blender 5.2 和 5.3 的临时配置里实测验收通过。工具有场景摘要、物体详情、视口截图和执行 Python（默认关，要你在 3D 视图侧栏 MCP 页里自己打开，只管本次会话）；无头使用时可以 `blender -b --command dbmcp`。

第 4 项的 DAZ 部分（4a，第一批常用工具）已完成，在独立 DAZ 实例里实测验收通过。新增 6 个工具：
- `search_content`：在内容库里按文件夹名和文件名搜素材，在 MCP 服务器里跑，不占 DAZ。
- `load_content`：合并载入素材，或把姿势、表情、角色预设套到指定节点。
- `set_properties`：一次改多个属性，按内部名找，超出限位的值夹到限位。
- `create_node`：加相机、灯光或空节点，聚光灯和点光源开好光度模式。
- `frame_camera`：让相机对准、框住指定节点。
- `render_image`：用 Iray 渲染到新文件，限时 40 秒内，用户的渲染设置不变。

第 4 项的 Blender 部分（4b，第一批常用工具）已完成，在 Blender 5.2.5 和 5.3.0 的临时配置里实测验收通过。新增 7 个工具：
- `create_object`：加几何体、空物体、相机或灯光，默认值与 Blender 的添加菜单一致，可对准别的物体。
- `set_properties`：按 RNA 路径一次改多个属性（变换、可见性、灯光相机、修改器、渲染设置），另认 `parent` 和 `hide`。
- `rename_items`：成对批量改名（物体、数据、材质、集合），可先预览。
- `set_material`：新建或复用一个 Principled BSDF 材质并指定给物体。
- `frame_camera`：让相机对准、框住指定物体，可设成场景相机；灯光只转向。
- `render_image`：用 EEVEE、Cycles 或 Workbench 渲染到新的 PNG 或 JPEG，限时 40 秒内，场景的渲染设置不变。
- `check_scene`：只读检查没人用的数据、缺材质、缺失或绝对路径的文件、没应用的缩放、`.001` 重名、非流形网格。

第 5 项的 DAZ→Blender 部分（5a）已完成，在独立 DAZ 实例和 Blender 5.2.5、5.3.0 的临时配置里实测验收通过。两边各新增 1 个工具，调用 DazBlenderBridge（需要你装好它的 DAZ 脚本和 Blender 扩展）：
- DAZ `export_to_blender`：把选中的人物连同衣服、头发导出成交换包，返回 `manifest.json` 的路径；只写进新的或空的文件夹，不写进内容库。
- Blender `import_daz_package`：按这个路径导入，一步撤销。

第 5 项的 Blender→DAZ 部分（5b）也已完成，同样实测验收通过。两边再各新增 1 个工具，同样调用 DazBlenderBridge：
- Blender `export_to_daz`：把从 DAZ 导入的人物送回去，可带形态键（写成形变）、当前姿势（写成姿势预设）、多级精度上的雕刻（烘焙成置换贴图）；给出 `figure` 时把 Blender 里做的网格当衣服送回。必须指定 `content_dir`（形变、姿势和贴图写进去）；同名文件已存在时拒绝，`replace: true` 才覆盖。场景不变。
- DAZ `load_from_blender`：按清单路径把交换包载入当前场景，衣服由 Transfer Utility 适配到人物并存成资产；整次载入一步撤销，中途失败时撤回已改的部分；报告内容目录有没有在 DAZ 里映射。撤销有两处例外：载入的形变留在人物上，值回到 0；适配好的衣服留在场景里，不要就手动删掉（需要 DazBlenderBridge 提交 `1f405f8` 及以后的版本；更早的版本撤销后冒出来的是衣服未适配的原始网格）。

第 5 项的动画部分（5c）也已完成，同样实测验收通过，需要 DazBlenderBridge 写交换格式 0.10 及以后的版本：
- DAZ `export_to_blender` 加 `animation: true` 时把播放范围逐帧导出（骨骼、形变、位置）；场景的关键帧、当前时间和撤销列表不变。装的 Bridge 太旧时拒绝并说明。
- Blender `import_daz_package` 默认给导入的骨架打上关键帧，并把场景的帧率、帧范围和当前帧改成包里的；`set_timeline: false` 保留场景的时间轴（关键帧按场景帧率换算），`animation: false` 不导动画。撤销一步全部回去，导入中途失败时时间轴也还原。

反方向的动画（5d）也已完成，同样实测验收通过，需要 DazBlenderBridge 提交 `e957bb7` 及以后的版本（第 10.2 项加了动画，这个提交让撤销能把时间轴完整撤回）：
- Blender `export_to_daz` 加 `pose: true, animation: true` 时把姿势逐帧写成带关键帧的姿势预设，默认导出场景的帧范围（开了预览范围时用预览范围），可用 `frame_start`、`frame_end` 指定；场景的当前帧、姿势、关键帧和撤销列表不变。装的 Bridge 太旧时拒绝并说明。
- DAZ `load_from_blender` 载入这种包时逐帧打关键帧，并把 DAZ 的帧率、动画范围、播放范围和当前帧改成包里的；结果列出时间轴、每个姿势的帧数和关键帧数，以及因限位等原因没达到预设值的通道。撤销一步时关键帧和时间轴都回去；载入中途失败时也都还原。

第 9 项的 Blender 部分（9a，第二批常用工具）已完成，在 Blender 5.2.5 和 5.3.0 的临时配置里实测验收通过。新增 4 个工具：
- `set_world`：把世界设成纯色或 HDRI（绝对路径，或 Blender 自带的 8 张之一），可设强度、绕竖轴的旋转、Cycles 相机里看不看得见；世界是自定义的、几个场景共用或链接来的时不改它，另建一个新世界。一步撤销。
- `export_file`：把选中的或指定的物体（默认连同子物体）导出成 FBX、glTF/GLB、OBJ 或 USD，列出写下的每个文件；导出选项按导出器自己的属性校验，不收路径。场景不变。
- `save_file`：存到新文件时直接存；覆盖已有文件（包括当前打开的）时先预览再确认。
- `delete_objects`：删除物体（默认连同子物体），一律先预览会删掉什么、还有谁引用着它们，再确认。

第 9 项的 DAZ 部分（9b）也已完成，在独立 DAZ 实例里实测验收通过（开着 DAZ 的提示框，没有弹窗卡住）。新增 4 个工具：
- `set_environment`：设 Iray 环境：模式、HDRI 文件、强度、穹顶旋转、是否画出穹顶。场景还没有 Environment Options 节点时（第一次 Iray 渲染前都没有）新建一个，撤销时一起撤掉。HDRI 文件不存在时先拒绝，不让 DAZ 弹提示框。一步撤销。
- `export_file`：用 DAZ 自己的导出器把选中的或指定的节点导出成 FBX 或 OBJ，不弹选项框，列出写下的文件。OBJ 带上挂在节点下的东西，FBX 带上人物身上的衣物；不另写贴图文件夹。选项按导出器自己的选项名和类型校验。场景、选择和撤销列表不变。
- `save_scene`：存成 `.duf`（等于“另存为”，之后场景就存在那里），或存回原处；新文件直接存，覆盖已有文件（包括当前打开的和 DAZ 一起写的两张缩略图）时先预览再确认。
- `delete_nodes`：删除节点，连同挂在它下面的骨骼、道具和穿着的衣物；一律先预览会删掉什么、还有谁贴合在它上面或指着它，再确认。一步撤销，撤销后衣物照样贴合在人物上。

覆盖文件或删除东西的调用分两步：第一次只预览，并给一个一次性令牌；带上 `confirm: "<令牌>"` 再调一次才执行。令牌 5 分钟内有效，只能用一次；参数改了、换了实例，或者预览之后场景、目标文件变了，都不执行。Claude Code 每次调用这几个工具（两边的导出、保存、删除）前都会问你，自动模式下也一样。

会改场景的工具每次调用都可以一步撤销（`load_from_blender` 的例外见上）。删除在 Blender 5.2.5、5.3.0 里撤销可能崩溃（重新打开过的文件，Blender 的缺陷 #167406），删之前先保存。

第 6 项（安装、登记和发布）：发布包和安装脚本已写好，见下面“安装”；还没公开发布。

## 安装

下载发布包 `DazBlenderMCP-<版本>.zip`，解压后关掉 DAZ Studio 和 Blender，双击 `install.cmd`。它把服务器装到 `%USERPROFILE%\.dazblendermcp`，登记到本机的 Claude Code、Codex、Cursor（Grok Build）和 dsh（名字 `daz` 和 `blender`），给 Blender 5.2 起的各版本装上扩展，把插件复制进 DAZ Studio（会弹一次 UAC）。卸载运行 `uninstall.cmd`。详细说明、参数和手动登记见 [`docs/安装与使用.md`](docs/安装与使用.md)（发布包里也有一份）。

- 规划：[`docs/ai/agents/plan.md`](docs/ai/agents/plan.md)（已确认）
- 通道规格（英文）：[`protocol/SPEC.md`](protocol/SPEC.md)
- 调研：[`docs/调研-2026-12.md`](docs/调研-2026-12.md)

## 试一试（开发用）

只需要 Python 3.13 或更新版本，不装任何依赖。

```powershell
python -I tools/check.py
```

编译 DAZ 端插件并跑它的单元测试（需要 DS6 SDK、Visual Studio 2026 和 Qt 6.10.3；只编译，不安装）：

```powershell
python -I tools/build_daz_plugin.py
```

组装 Blender 扩展（加 `--zip` 用 Blender 5.3 校验并打包到 `dist/`；只打包，不安装）：

```powershell
python -I tools/build_blender_ext.py --zip
```

生成发布包（先编好 DAZ 端插件；会用 Blender 5.3 重新打包扩展；只生成到 `release/`，不安装）：

```powershell
python -I tools/build_release.py
```

用 Claude Code 端到端试一次（会用掉一点 Claude 额度；只用临时配置，不改你的 MCP 设置）：

```powershell
pwsh -NoProfile -File tools\claude_code_check.ps1
```

## 许可

GPL-3.0-or-later，见 [`LICENSE`](LICENSE)。另加 GPLv3 第 7 节附加许可，允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发，见 [`LICENSE-EXCEPTION.txt`](LICENSE-EXCEPTION.txt)；第三方组件见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。
