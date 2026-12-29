# Ropeway

DAZ Studio 6 和 Blender 5.2+ 之间的索道，一个发布包，两样用处：

- **互传**：来回传人物、形变、姿势、动画、相机和灯光；两个程序都开着时，一键就能送到对面。
- **AI 助手**：让 Claude Code、Claude 桌面版、Codex、Cursor、dsh 等支持 MCP 的客户端操作 DAZ Studio 和 Blender。

> **English:** Ropeway for Daz Studio and Blender: move figures, morphs, poses, animation, cameras and lights between Daz Studio 6.26+ and Blender 5.2+, and let AI assistants operate both over MCP (two servers, `daz` and `blender`, through a local mailbox, without DazScriptServer). Windows only. To install, unblock and unzip `Ropeway-<version>.zip`, close Daz Studio and Blender, and double-click `ropeway.exe`. The documentation is in Chinese.

> DAZ Studio 是 DAZ 3D 的商标，Blender 是 Blender 基金会的商标。Ropeway 是独立项目，与它们没有关系。

它由 Ferry（原 DazBlenderBridge）和 DazBlenderMCP 两个项目合成，版本号从 0.5.0 接着数，还没有公开发布。各版本的改动见 [`CHANGELOG.md`](CHANGELOG.md)。

## 要求

- Windows 10 或 11（64 位）。
- DAZ Studio 6.26 或更新（不支持 4.x），和/或 Blender 5.2 或更新（5.2 和 5.3 都测过）。互传两个都要；AI 助手只用其中一个也行。

## 安装、使用和卸载

解除 `Ropeway-<版本>.zip` 的锁定再解压，关掉 DAZ Studio 和 Blender，双击 `ropeway.exe`：直接按回车全装，选 2 只装互传，选 3 检查哪里不对，选 4 卸载。装着旧版 Ferry 或 DazBlenderMCP 的直接装新的。步骤、更新、手动安装、检查和排错、每个功能怎么用，见[《安装与使用》](docs/安装与使用.md)（发布包里也有）。

DAZ 插件、`ropeway.exe` 和 Blender 扩展里的编译模块都没有代码签名：Windows 11 的 Smart App Control（智能应用控制）开着时会拦下它们，见《安装与使用》第 8 节。

## 互传

支持哪些人物（男女都是；Genesis 2 和更早的没有试过）：

| 功能 | Genesis 9 | Genesis 8.1、8 | Genesis 3 |
|---|---|---|---|
| 人物、衣服、姿势、表情和姿势滑块、材质送到 Blender | 支持 | 支持 | 支持 |
| 动画、只发姿势、补发滑块、更新体形和材质 | 支持 | 支持 | 支持 |
| 雕刻、姿势、动画回到 DAZ | 支持 | 支持 | 支持 |
| 套用 Mixamo、BVH 动作 | 支持 | 支持 | 支持 |
| Blender 里做的衣服回到 DAZ | 支持 | 支持，投影模板少 | 支持，投影模板少 |
| Rigify 控制骨架 | 支持 | 支持 | 支持 |
| ARKit 52 个名字、面捕、烘形态键 | 支持 | 8.1 支持；8 只是接近，51 个 | 只是接近，50 个 |

**DAZ → Blender**（DAZ 里 `File > Send To > Send to Blender...`）

- Genesis 9、8.1、8、3 人物（见下面的表）连同贴合的衣服、眼睛、睫毛、口腔、眉毛：网格、骨骼、姿势、材质（Iray Uber / PBRSkin 换成 Cycles、EEVEE 都能用的节点）。
- 形变变成形态键；随姿势变化的修正形变（JCM）由驱动自动拨动，Blender 里摆姿势时和 DAZ 算出的一致。
- 表情和身体的姿势控制（如 Smile、Blink）在 Blender 里做成能拨的滑块；另有 ARKit 的面捕名字（Genesis 9、8.1 全部 52 个，8 和 3 用相近的控制项拼）。
- Geograft 和隐藏面、外壳头发和描边、dForce 生成头发和 Strand-Based Hair、HD 形变（多级精度修改器）。
- 相机、灯光和 Iray 环境（HDRI 球幕、太阳和天空、曝光）。
- 时间轴动画逐帧带过去；dForce 的模拟结果作为网格缓存播放，一个姿势也行，发送时可以先替你跑一次模拟。
- 可选加一副 Rigify 控制骨架，并把 DAZ 带来的动画转到控制器上继续编辑。

**Blender → DAZ**（Blender 里“发送到 DAZ”，DAZ 里 `File > Send To > Load from Blender...`）

- 在 Blender 里雕刻的形状回到 DAZ 变成带滑块的形变；摆好的姿势变成姿势预设。
- 在 Blender 里做的衣服回到 DAZ 成为能贴合、能存成资产的衣服。
- 多级精度上的雕刻细节烘成置换贴图，接到 DAZ 的材质上。
- 相机的位置、焦距和景深，可带动画。
- Blender 里新做的物体当道具：材质、贴图、位置、朝向和父子关系都带过去，可以选存进 DAZ 内容库。
- Blender 里的动画（原生骨骼、Rigify、经约束带动的骨架、ARKit 面捕）逐帧回到 DAZ 的时间轴。

**面捕**

- 导入 Live Link Face 的 CSV 和 Face Cap 的 TXT，写成 ARKit 滑块的关键帧。
- 实时接收 iFacialMocap（局域网 UDP），可录成关键帧。
- 把 ARKit 名字烘成同名的形态键，方便导出 FBX 给别的软件用。

**导出到 Unity、Unreal**

- 把人物写成 FBX：DAZ 的骨骼、现在的身材、焊好的 Geograft、52 个面捕形态和关节修正形态，另附一个说明修正形态怎么带动的 JSON；可带动画。材质烘成基础色、法线和遮罩贴图（2K 或 4K，按引擎的通道排法）。还没有在两个引擎里试过（见《安装与使用》4.4 节）。

## AI 助手的工具

两边都有 `list_instances`（列出开着的 DAZ Studio 或 Blender）和 `use_instance`（同时开着几个时选定一个；只开一个时不用选），以及 `get_app_info`（连接和版本信息；DAZ 还列出内容目录）。

超过约 50 秒还没完成的调用（比如长渲染）会先返回 `running` 和一个 `job`，再用两边都有的 `wait_for_job` 取结果，每次最多等 45 秒；这样 dsh、Cursor 命令行版这些每次调用只等 60 秒的客户端也不会超时。支持 MCP Tasks 的客户端（Claude Code、Codex 0.180.0 起）改用协议自己的任务：它自己等结果，AI 不用反复来取。DAZ 的渲染任务可以用 `wait_for_job` 加 `cancel` 中止（文件里留着已经渲染出的画面）；Blender 的渲染只有用 Cycles、`max_seconds` 超过 50 时能中止，别的会渲染完。

**DAZ Studio（服务器 `daz`）**

| 工具 | 做什么 |
|---|---|
| `get_scene_summary` | 按树的顺序列出场景里的节点：人物、道具、相机、灯光、组，骨骼只计数。 |
| `get_node_details` | 一个节点的父子、变换、对象和属性（默认只列改过的）。 |
| `capture_viewport` | 截视口画面，按 `max_size` 缩小后返回图片。 |
| `run_daz_script` | 执行一段 DAZ Script，整段一步撤销。默认关，要你在 DAZ 菜单 Connect > Ropeway 里自己打开，只管本次运行。 |
| `search_content` | 在内容库里按路径里的词搜 `.duf` 素材，可按种类筛；加 `previews` 能附上前几条的预览图（最多 12 张，默认不带）；在服务器里跑，不占 DAZ。 |
| `load_content` | 合并载入素材，或把姿势、表情、角色预设套到指定节点。 |
| `set_properties` | 一次改多个属性，按内部名找，超出限位的值夹到限位。 |
| `set_keyframes` | 给数字属性（形变、骨骼旋转、位移等）在指定帧打关键帧，或删掉一段帧里的关键帧；可一起设帧率、动画范围和当前帧，插值默认 TCB，可选线性、常量。 |
| `find_properties` | 按词找属性（标签、内部名、分组、形变所在的修改器名），给出能交给 `set_properties`、`set_keyframes` 的写法。 |
| `set_surface` | 查看、修改材质表面的数值、颜色和贴图，一步撤销。 |
| `create_node` | 加相机、聚光灯、点光源、平行光或空节点；聚光灯和点光源开好光度模式。 |
| `set_parent` | 把东西挂到骨骼（例如手）或别的节点上，跟着一起动；也能取下。默认留在原地，也可以给出相对手的位置和角度。 |
| `frame_camera` | 让相机对准、框住指定节点，可让视口透过它看；灯光只转向。 |
| `render_image` | 用 Iray 渲染到新的 PNG 或 JPEG，默认限时 20 秒，最多 1 小时，用户的渲染设置不变。渲染时报告准备阶段、迭代次数和收敛百分比。 |
| `export_to_blender` | 把人物连同衣服、头发导出成交换包，可带动画和 dForce 模拟结果（可以先跑模拟）；只给衣服时单独送，到 Blender 挂到已导入的人物上；`update` 只送姿势或补滑杆组，更新 Blender 里已有的同一人物。 |
| `load_from_blender` | 载入 Blender 送回的交换包：形变、姿势（可带动画）、置换贴图、衣服。 |
| `set_environment` | 设 Iray 环境：模式、HDRI 文件、强度、穹顶旋转、是否画出穹顶；场景还没有环境节点时新建一个。 |
| `export_file` | 用 DAZ 自己的导出器把节点导出成 FBX 或 OBJ，不弹选项框，列出写下的文件。 |
| `save_scene` | 把场景存成 `.duf`（等于“另存为”），或存回原处。 |
| `save_pose` | 把人物当前这一帧的姿势（连同表情）存成姿势预设，能套到同一代的别的人物上；不含人物站的位置、体形和手里的东西。 |
| `delete_nodes` | 删除节点，连同挂在它下面的骨骼、道具和穿着的衣物。 |
| `send_to_blender` | 一次调用送到 Blender：先在 DAZ 里 `export_to_blender`，再让 Blender `import_daz_package`。 |

**Blender（服务器 `blender`）**

| 工具 | 做什么 |
|---|---|
| `get_scene_summary` | 文件、帧范围、渲染设置、选择和按树的顺序列出的物体。 |
| `get_object_details` | 一个物体的变换、修改器、约束、材质、动画和它的数据；`sliders` 按名字或分组找 DAZ 人物的滑块和 ARKit 名字，给出路径、当前值和范围。 |
| `capture_viewport` | 截 3D 视图画面，按 `max_size` 缩小后返回图片。后台运行的 Blender（没有窗口）也能截：直接画出来，没有标题栏和操作手柄；要有能用的显卡。 |
| `run_blender_python` | 执行一段 Python，整段一步撤销。默认关，要你在 3D 视图侧栏的 Ropeway 页里自己打开，只管本次运行。 |
| `create_object` | 加几何体、空物体、相机或灯光，默认值与添加菜单一致，可对准别的物体。 |
| `set_properties` | 按 RNA 路径一次改多个属性（变换、可见性、灯光相机、修改器、渲染设置、DAZ 人物的滑块）。 |
| `set_keyframes` | 按 RNA 路径在指定帧打关键帧（变换、骨骼、形态键、DAZ 人物的滑块、灯光相机等），或删掉一段帧里的关键帧；可一起设帧率、帧范围和当前帧，插值可选贝塞尔、线性、常量。 |
| `rename_items` | 成对批量改名（物体、数据、材质、集合），可先预览。 |
| `set_material` | 新建或复用一个 Principled BSDF 材质并指定给物体。 |
| `edit_shader` | 查看或补丁式修改材质的着色节点，先在副本上试，全部成功才改。 |
| `set_modifiers` | 加、改、删、排序修改器，或应用一个修改器（先预览，再确认）。 |
| `frame_camera` | 让相机对准、框住指定物体，可设成场景相机；灯光只转向。 |
| `render_image` | 用 EEVEE、Cycles 或 Workbench 渲染到新的 PNG 或 JPEG，Cycles 默认限时 20 秒，最多 1 小时，场景的渲染设置不变。 |
| `check_scene` | 只读检查：没人用的数据、缺材质、缺失或绝对路径的文件、没应用的缩放、重名、非流形网格。 |
| `import_daz_package` | 导入 DAZ 导出的交换包，可带动画、时间轴和布料模拟的顶点缓存；单独送来的衣服挂到场景里已有的人物上；`update_figure`、`update_materials` 更新已有人物的体形、材质，不另外多造一个。 |
| `export_to_daz` | 把人物送回 DAZ：形态键、姿势（可带动画）、雕刻烘焙的置换贴图，或当衣服、当道具的网格。 |
| `apply_motion` | 把 `.bvh`、`.fbx` 动作（Mixamo 等）套到导入的人物上：按名字认骨骼，每帧一个关键帧，有 Rigify 控制骨架时转到控制器上；可以只预览认出的骨骼，也可以手动改对应。送回 DAZ 用 `export_to_daz` 的动画。 |
| `set_world` | 把世界设成纯色或 HDRI（文件，或 Blender 自带的 8 张之一），可设强度、旋转。 |
| `export_file` | 把物体导出成 FBX、glTF/GLB、OBJ 或 USD，列出写下的文件。 |
| `save_file` | 存 `.blend`（另存为，或存副本），或存回原处。 |
| `delete_objects` | 删除物体（默认连同子物体）。 |
| `send_to_daz` | 一次调用送回 DAZ：先在 Blender 里 `export_to_daz`，再让 DAZ `load_from_blender`。 |

会改场景的工具每次调用都可以一步撤销；覆盖文件、删除和应用修改器分两步，先预览、再带一次性令牌确认；Claude Code 这类能显示表单的客户端直接弹表单问你。撤销的例外、确认的细节和哪些文件夹不能写，见[《安装与使用》](docs/安装与使用.md)第 6 节。`export_to_blender`、`load_from_blender`、`import_daz_package`、`export_to_daz`、`apply_motion` 和两个 `send_to_*` 用的就是上面的互传；`send_to_*` 要 DAZ 和 Blender 都开着。

## 数据和隐私

DAZ Studio、Blender 和 MCP 服务器之间只经本机的一个文件夹（你的用户文件夹下的 `.ropeway\mailbox`）传递，不联网。唯一的网络功能是 iFacialMocap 实时接收：只在你点“开始接收”后监听你填的 UDP 端口。AI 助手的工具返回的内容（场景里的名字、截图、渲染）会交给你用的 AI 客户端，由它按自己的规则处理。

## 开发

需要 Rust（`rustup` 装的稳定版）和 Python 3.13 或更新版本（测试只用标准库）。开发工具都是 `cargo xtask <命令>`，`cargo xtask` 列出全部；只编译和测试，不安装，不动你的 DAZ Studio 和 Blender：

```powershell
cargo xtask check
```

上面这条编译并跑全部单元测试。其他常用的：

| 命令 | 做什么 |
|---|---|
| `cargo xtask build-daz-plugin` | 编译 DAZ 端插件并跑它的单元测试（需要 DS6 SDK、Visual Studio 2026 和 Qt 6.10.3）。 |
| `cargo xtask build-blender-ext --zip` | 组装 Blender 扩展，用 Blender 5.3 校验、试装到临时配置并打包到 `dist/`。 |
| `cargo xtask build-release` | 生成发布包到 `release/`（先编好 DAZ 端插件）。 |
| `cargo xtask claude-code-check` | 用 Claude Code 端到端试一次（会用掉一点 Claude 额度；只用临时配置）。 |

| 文件夹 | 内容 |
|---|---|
| `daz/` | DAZ 端：插件 `dsp_Ropeway.dll`（C++）和 DAZ Script |
| `blender/ropeway/` | Blender 扩展（Python），AI 助手的工具在它的 `ai/` 里 |
| `crates/` | Rust 代码：MCP 服务器和安装程序（`ropeway.exe`）、交换格式、信箱 |
| `spec/` | 规格（英文）：交换格式 `FORMAT.md`、信箱 `MAILBOX.md`、MCP 服务器和工具 `SERVER.md` |
| `tests/`、`xtask/` | 测试；开发工具和实测 |

规划见 [`docs/ai/agents/plan.md`](docs/ai/agents/plan.md)，以前每一项怎么做的、量到了什么见 [`docs/ai/agents/history.md`](docs/ai/agents/history.md) 和它旁边的 `archive`，调研见 [`docs/调研.md`](docs/调研.md)，参与贡献见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，安全问题见 [`SECURITY.md`](SECURITY.md)。

## 许可

GPL-3.0-or-later（[`LICENSE`](LICENSE)），另加一条 GPLv3 第 7 节附加许可（[`LICENSE-EXCEPTION.txt`](LICENSE-EXCEPTION.txt)），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。第三方组件见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。
