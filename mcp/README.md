# DazBlenderMCP

让 AI 助手经 MCP 操作 DAZ Studio 6 和 Blender 5.x（“AI to DAZ”和“AI to Blender”）。用自己的本机通道，不依赖 DazScriptServer 及其所有 DAZ 实例共用的 API 令牌，也不依赖其他第三方桥。

> **English:** MCP servers for DAZ Studio 6 and Blender 5.x over a local mailbox, without DazScriptServer. One program, `dbmcp.exe` (Rust), is the installer and is registered as two servers, `daz` and `blender`; DAZ Studio 6.26+ gets a C++ plugin and Blender 5.2+ an extension. Windows only. To install, download `DazBlenderMCP-<version>.zip` from Releases, close DAZ Studio and Blender, and run `install.cmd`. The documentation is in Chinese.

## 状态

0.2.0：DAZ 端 22 个工具、Blender 端 23 个，每个都在独立的 DAZ Studio 6.26 实例和 Blender 5.2.5、5.3.0 的临时配置里实测验收过，Blender 5.3.1、5.2.6 出来后又分别在 5.3.1、5.2.6 上重跑了主要的验收。还没公开发布。正在做的 0.5.0 两边各加两个工具（表里标着 0.5.0），还在实测。各版本的改动见 [`CHANGELOG.md`](CHANGELOG.md)，规划和每项的验收记录见 [`docs/ai/agents/plan.md`](docs/ai/agents/plan.md)。

## 工具

两边都有 `list_instances`（列出开着的 DAZ Studio 或 Blender）和 `use_instance`（同时开着几个时选定一个；只开一个时不用选），以及 `get_app_info`（连接和版本信息；DAZ 还列出内容目录）。

超过约 50 秒还没完成的调用（比如长渲染）会先返回 `running` 和一个 `job`，再用两边都有的 `wait_for_job` 取结果，每次最多等 45 秒；这样 Codex、dsh 这些每次调用只等 60 秒的客户端也不会超时。支持 MCP Tasks 的客户端（Claude Code）改用协议自己的任务：它自己等结果，AI 不用反复来取。DAZ 的渲染任务可以用 `wait_for_job` 加 `cancel` 中止（文件里留着已经渲染出的画面）；Blender 的渲染只有用 Cycles、`max_seconds` 超过 50 时能中止，别的会渲染完。

### DAZ Studio（服务器 `daz`）

| 工具 | 做什么 |
|---|---|
| `get_scene_summary` | 按树的顺序列出场景里的节点：人物、道具、相机、灯光、组，骨骼只计数。 |
| `get_node_details` | 一个节点的父子、变换、对象和属性（默认只列改过的）。 |
| `capture_viewport` | 截视口画面，按 `max_size` 缩小后返回图片。 |
| `run_daz_script` | 执行一段 DAZ Script，整段一步撤销。默认关，要你在 DAZ 菜单 Connect > Ropeway 里自己打开，只管本次运行。 |
| `search_content` | 在内容库里按路径里的词搜 `.duf` 素材，可按种类筛；在服务器里跑，不占 DAZ。 |
| `load_content` | 合并载入素材，或把姿势、表情、角色预设套到指定节点。 |
| `set_properties` | 一次改多个属性，按内部名找，超出限位的值夹到限位。 |
| `set_keyframes` | 给数字属性（形变、骨骼旋转、位移等）在指定帧打关键帧，或删掉一段帧里的关键帧；可一起设帧率、动画范围和当前帧，插值默认 TCB，可选线性、常量。 |
| `find_properties` | 按词找属性（标签、内部名、分组、形变所在的修改器名），给出能交给 `set_properties`、`set_keyframes` 的写法。（0.5.0） |
| `set_surface` | 查看、修改材质表面的数值、颜色和贴图，一步撤销。（0.5.0） |
| `create_node` | 加相机、聚光灯、点光源、平行光或空节点；聚光灯和点光源开好光度模式。 |
| `frame_camera` | 让相机对准、框住指定节点，可让视口透过它看；灯光只转向。 |
| `render_image` | 用 Iray 渲染到新的 PNG 或 JPEG，默认限时 20 秒，最多 1 小时，用户的渲染设置不变。 |
| `export_to_blender` | 用 DazBlenderBridge 把人物连同衣服、头发导出成交换包，可带动画和 dForce 模拟结果；只给衣服时单独送，到 Blender 挂到已导入的人物上；`update` 只送姿势或补滑杆组，更新 Blender 里已有的同一人物。 |
| `load_from_blender` | 用 DazBlenderBridge 载入 Blender 送回的交换包：形变、姿势（可带动画）、置换贴图、衣服。 |
| `set_environment` | 设 Iray 环境：模式、HDRI 文件、强度、穹顶旋转、是否画出穹顶；场景还没有环境节点时新建一个。 |
| `export_file` | 用 DAZ 自己的导出器把节点导出成 FBX 或 OBJ，不弹选项框，列出写下的文件。 |
| `save_scene` | 把场景存成 `.duf`（等于“另存为”），或存回原处。 |
| `delete_nodes` | 删除节点，连同挂在它下面的骨骼、道具和穿着的衣物。 |
| `send_to_blender` | 一次调用送到 Blender：先在 DAZ 里 `export_to_blender`，再让 Blender `import_daz_package`。 |

### Blender（服务器 `blender`）

| 工具 | 做什么 |
|---|---|
| `get_scene_summary` | 文件、帧范围、渲染设置、选择和按树的顺序列出的物体。 |
| `get_object_details` | 一个物体的变换、修改器、约束、材质、动画和它的数据。 |
| `capture_viewport` | 截 3D 视图画面，按 `max_size` 缩小后返回图片。后台运行的 Blender（没有窗口）也能截：直接画出来，没有标题栏和操作手柄；要有能用的显卡。 |
| `run_blender_python` | 执行一段 Python，整段一步撤销。默认关，要你在 3D 视图侧栏的 Ropeway 页里自己打开，只管本次运行。 |
| `create_object` | 加几何体、空物体、相机或灯光，默认值与添加菜单一致，可对准别的物体。 |
| `set_properties` | 按 RNA 路径一次改多个属性（变换、可见性、灯光相机、修改器、渲染设置）。 |
| `set_keyframes` | 按 RNA 路径在指定帧打关键帧（变换、骨骼、形态键、灯光相机等），或删掉一段帧里的关键帧；可一起设帧率、帧范围和当前帧，插值可选贝塞尔、线性、常量。 |
| `rename_items` | 成对批量改名（物体、数据、材质、集合），可先预览。 |
| `set_material` | 新建或复用一个 Principled BSDF 材质并指定给物体。 |
| `edit_shader` | 查看或补丁式修改材质的着色节点，先在副本上试，全部成功才改。（0.5.0） |
| `set_modifiers` | 加、改、删、排序修改器，或应用一个修改器（先预览，再确认）。（0.5.0） |
| `frame_camera` | 让相机对准、框住指定物体，可设成场景相机；灯光只转向。 |
| `render_image` | 用 EEVEE、Cycles 或 Workbench 渲染到新的 PNG 或 JPEG，Cycles 默认限时 20 秒，最多 1 小时，场景的渲染设置不变。 |
| `check_scene` | 只读检查：没人用的数据、缺材质、缺失或绝对路径的文件、没应用的缩放、重名、非流形网格。 |
| `import_daz_package` | 用 DazBlenderBridge 导入 DAZ 导出的交换包，可带动画、时间轴和布料模拟的顶点缓存；单独送来的衣服挂到场景里已有的人物上。 |
| `export_to_daz` | 用 DazBlenderBridge 把人物送回 DAZ：形态键、姿势（可带动画）、雕刻烘焙的置换贴图，或当衣服的网格。 |
| `apply_motion` | 用 DazBlenderBridge 把 `.bvh`、`.fbx` 动作（Mixamo 等）套到导入的人物上：按名字认骨骼，每帧一个关键帧，有 Rigify 控制骨架时转到控制器上；可以只预览认出的骨骼，也可以手动改对应。送回 DAZ 用 `export_to_daz` 的动画。 |
| `set_world` | 把世界设成纯色或 HDRI（文件，或 Blender 自带的 8 张之一），可设强度、旋转。 |
| `export_file` | 把物体导出成 FBX、glTF/GLB、OBJ 或 USD，列出写下的文件。 |
| `save_file` | 存 `.blend`（另存为，或存副本），或存回原处。 |
| `delete_objects` | 删除物体（默认连同子物体）。 |
| `send_to_daz` | 一次调用送回 DAZ：先在 Blender 里 `export_to_daz`，再让 DAZ `load_from_blender`。 |

会改场景的工具每次调用都可以一步撤销；覆盖文件和删除分两步，先预览、再带一次性令牌确认。撤销的例外、确认的细节和哪些文件夹不能写，见[《安装与使用》](docs/安装与使用.md)的“使用”一节。`export_to_blender`、`load_from_blender`、`import_daz_package`、`export_to_daz`、`apply_motion` 和两个 `send_to_*` 需要另外装好 DazBlenderBridge；`send_to_*` 还要 DAZ 和 Blender 都开着。

## 安装

下载发布包 `DazBlenderMCP-<版本>.zip`，解压后关掉 DAZ Studio 和 Blender，双击 `install.cmd`。它把服务器装到 `%USERPROFILE%\.dazblendermcp`，登记到本机的 Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）和 dsh（名字 `daz` 和 `blender`），给 Blender 5.2 起的各版本装上扩展，把插件复制进 DAZ Studio（会弹一次 UAC）。连不上时双击 `status.cmd` 自检，它只读，逐项说哪里不对、怎么修。卸载运行 `uninstall.cmd`。详细说明、参数和手动登记见 [`docs/安装与使用.md`](docs/安装与使用.md)（发布包里也有一份）。

在 DAZ 和 Blender 之间送人物、姿势和动画的工具（`export_to_blender`、`import_daz_package`、`export_to_daz`、`load_from_blender`、两个 `send_to_*`）另外要用 Ferry 0.5.0 或更新（GitHub 上的 ferry-3d 仓库，即 DazBlenderBridge）的发布包装好 DAZ 那边的脚本。Blender 这边不用另装：两个项目用的是同一个扩展，Ferry 的导入、导出和套动作（`apply_motion`）都在里面。

- 规划：[`docs/ai/agents/plan.md`](../docs/ai/agents/plan.md)（仓库根目录，两边一份）
- 通道规格（英文）：[`protocol/SPEC.md`](protocol/SPEC.md)
- 调研：[`docs/调研-2026-12.md`](docs/调研-2026-12.md)

## 试一试（开发用）

需要 Python 3.13 或更新版本（测试只用标准库）和 Rust（`rustup` 装的稳定版）。开发工具都是 `cargo xtask <命令>`，在仓库根目录运行。下面这条先编译 `dbmcp.exe`（MCP 服务器和安装程序）并跑单元测试，再拿它跑全部测试：

```powershell
cargo xtask check
```

编译 DAZ 端插件并跑它的单元测试（需要 DS6 SDK、Visual Studio 2026 和 Qt 6.10.3；只编译，不安装）：

```powershell
cargo xtask build-daz-plugin
```

组装 Blender 扩展（加 `--zip` 用 Blender 5.3 校验、试装到临时配置并打包到仓库根目录的 `dist/`；不动你的 Blender）：

```powershell
cargo xtask build-blender-ext --zip
```

生成发布包（先编好 DAZ 端插件；会编译发布版 `dbmcp.exe`、用 Blender 5.3 重新打包扩展；只生成到 `release/`，不安装）：

```powershell
cargo xtask build-release
```

用 Claude Code 端到端试一次（会用掉一点 Claude 额度；只用临时配置，不改你的 MCP 设置）：

```powershell
cargo xtask claude-code-check
```

## 许可

GPL-3.0-or-later，见 [`LICENSE`](LICENSE)。另加 GPLv3 第 7 节附加许可，允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发，见 [`LICENSE-EXCEPTION.txt`](LICENSE-EXCEPTION.txt)；第三方组件见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。
