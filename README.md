# Ropeway

DAZ Studio 6 和 Blender 5.2+ 之间的索道，一个发布包，两样用处：

- **互传**：来回传人物、形变、姿势、动画、相机和灯光；两个程序都开着时，一键就能送到对面。
- **AI 助手**：让 Claude Code、Claude 桌面版、Codex、Cursor、dsh 等支持 MCP 的客户端操作 DAZ Studio 和 Blender。

> **English:** Ropeway for Daz Studio and Blender: move figures, morphs, poses, animation, cameras and lights between Daz Studio 6.26+ and Blender 5.2+, and let AI assistants operate both over MCP (two servers, `daz` and `blender`, through a local mailbox, without DazScriptServer). Windows only. The documentation is in Chinese.
>
> **No release yet: source only, there is nothing to download and install.** Once there is one: unblock and unzip `Ropeway-<version>.zip`, close Daz Studio and Blender, and double-click `ropeway.exe`. What can be built without the Daz Studio SDK is under [开发](#开发).

> DAZ Studio 是 DAZ 3D 的商标，Blender 是 Blender 基金会的商标。Ropeway 是独立项目，与它们没有关系。

它由 Ferry（原 DazBlenderBridge）和 DazBlenderMCP 两个项目合成，版本号从 0.5.0 接着数，还没有发布版：现在只有源码，构建发布包的命令见 [`AGENTS.md`](AGENTS.md) 的 Commands。各版本的改动见 [`CHANGELOG.md`](CHANGELOG.md)。

## 要求

- Windows 10 或 11（64 位）。
- DAZ Studio 6.26 或更新（不支持 4.x），和/或 Blender 5.2 或更新（5.2 和 5.3 都测过）。互传两个都要；AI 助手只用其中一个也行。

## 安装、使用和卸载

**还没有发布，现在只有源码**，下面说的 zip 还下载不到；自己能编出什么见[开发](#开发)一节。

解除 `Ropeway-<版本>.zip` 的锁定再解压，关掉 DAZ Studio 和 Blender，双击 `ropeway.exe`：直接按回车全装，选 2 只装互传，选 3 检查哪里不对，选 4 卸载。怎么装、怎么开始、出了问题怎么办，见[《安装与使用》](docs/安装与使用.md)；每个选项的细节、已知局限和手动安装见[《参考》](docs/参考.md)。两份发布包里都有。

DAZ 插件、`ropeway.exe` 和 Blender 扩展里的编译模块都没有代码签名：Windows 11 的 Smart App Control（智能应用控制）开着时会拦下它们，见《安装与使用》5.1 节。

## 互传

Genesis 9、8.1、8、3 的男女人物都支持，个别功能在 8 和 3 上差一些，见[《参考》](docs/参考.md) 7.3 节；Genesis 2 和更早的、Genesis 以外的都没有试过。

**DAZ → Blender**（DAZ 里 `File > Send To > Send to Blender...`）

- 人物连同贴合的衣服、眼睛、睫毛、口腔、眉毛：网格、骨骼、姿势、材质（Iray Uber / PBRSkin 换成 Cycles、EEVEE 都能用的节点）。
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
- 52 个 ARKit 形态键随导出的 FBX 给别的软件用（见《参考》4.3 节）。

**导出到 Unity、Unreal**

- 把人物写成 FBX：DAZ 的骨骼、现在的体形、焊好的 Geograft、52 个面捕形态和关节修正形态，另附一个说明修正形态怎么带动的 JSON；可带动画。材质烘成基础色、法线和遮罩贴图（2K 或 4K，按引擎的通道排法）。还没有在两个引擎里试过（见《参考》4.4 节）。

## AI 助手的工具

两个服务器，`daz` 和 `blender`。你用平常的话说要做什么，AI 自己挑工具：

- **看**：列出场景、查一个物体的细节、截视口、找属性和滑块、在内容库里搜素材（可以带预览图）、检查 Blender 场景。
- **改**：载入素材、调属性和滑块、打关键帧、改材质、加灯光和相机、对准相机、把道具挂到手上、设环境、存姿势。
- **出**：渲染、导出 FBX、OBJ、glTF 或 USD、存场景。
- **互传**：一次调用把人物从 DAZ 送到 Blender，或者送回来。

每个工具做什么见[《参考》](docs/参考.md) 6.1 节。

会改场景的工具每次调用都可以一步撤销；覆盖文件、删除和应用修改器分两步，先预览、再带一次性令牌确认；Claude Code 这类能显示表单的客户端直接弹表单问你。撤销的例外、确认的细节和哪些文件夹不能写，见《参考》6.2 节。`export_to_blender`、`load_from_blender`、`import_daz_package`、`export_to_daz`、`apply_motion` 和两个 `send_to_*` 用的就是上面的互传；`send_to_*` 要 DAZ 和 Blender 都开着。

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

没有 DS6 SDK（要用你自己的 DAZ 账号下载）也能编出互传用的两样：`cargo xtask build-blender-ext --zip` 打包的 Blender 扩展（要装着 Blender 5.3），和不用编译的 `daz/scripts`（里面的文件复制到 DAZ 内容目录的 `Scripts\Ropeway`）。装法见[《参考》](docs/参考.md) 1.4 节。少了 DAZ 插件，DAZ 里没有菜单项，也不会自动载入，要在内容库里双击脚本；AI 助手操作不了 DAZ Studio。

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
