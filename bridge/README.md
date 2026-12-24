# Ferry

在 DAZ Studio 6 和 Blender 5.2+ 之间来回传人物、形变、姿势和动画。两边各有一个插件，用同一种交换包；两个程序都开着时，一键就能送到对面。

> DAZ Studio 是 DAZ 3D 的商标，Blender 是 Blender 基金会的商标。Ferry 是独立项目，与它们没有关系。

## 能做什么

DAZ → Blender（DAZ 里 `File > Send To > Send to Blender...`）

- Genesis 9 人物（也试过 Genesis 8、Genesis 3）连同贴合的衣服、眼睛、睫毛、口腔、眉毛：网格、骨骼、姿势、材质（Iray Uber / PBRSkin 换成 Cycles、EEVEE 都能用的节点）。
- 形变变成形态键；随姿势变化的修正形变（JCM）由驱动自动拨动，Blender 里摆姿势时和 DAZ 算出的一致。
- 表情和身体的姿势控制（如 Smile、Blink）在 Blender 里做成能拨的滑块；Genesis 9 另有 ARKit 52 个面捕名字。
- Geograft 和隐藏面、外壳头发和描边、dForce 生成头发和 Strand-Based Hair、HD 形变（多级精度修改器）。
- 时间轴动画逐帧带过去；dForce 的模拟结果作为网格缓存播放。
- 可选加一副 Rigify 控制骨架，并把 DAZ 带来的动画转到控制器上继续编辑。

Blender → DAZ（Blender 里“发送到 Daz”，DAZ 里 `File > Send To > Load from Blender...`）

- 在 Blender 里雕刻的形状回到 DAZ 变成带滑块的形变；摆好的姿势变成姿势预设。
- 在 Blender 里做的衣服回到 DAZ 成为能贴合、能存成资产的衣服。
- 多级精度上的雕刻细节烘成法线或置换贴图，接到 DAZ 的材质上。
- Blender 里的动画（原生骨骼、Rigify、经约束带动的骨架、ARKit 面捕）逐帧回到 DAZ 的时间轴。

面捕

- 导入 Live Link Face 的 CSV 和 Face Cap 的 TXT，写成 ARKit 滑块的关键帧。
- 实时接收 iFacialMocap（局域网 UDP），可录成关键帧。
- 给 Genesis 9 烘出 52 个 ARKit 同名形态键，方便导出 FBX 给别的软件用。

## 要求

- Windows 10/11。
- DAZ Studio 6.26 或更新（不支持 4.x）。
- Blender 5.2 或更新（5.2 和 5.3 都测过）。

## 安装、使用和卸载

从 GitHub Releases 下载 `Ferry-<版本>.zip`，解压后双击 `install.cmd`（它运行包里的安装程序 `ferry-install.exe`，不用另装 Python）。它把：

- DAZ 脚本复制进 DAZ Studio 的第一个内容目录的 `Scripts/Ropeway`；
- DAZ 插件 `dsp_Ropeway.dll` 复制进 DAZ Studio 的 `plugins` 文件夹（会弹出 UAC，点“是”）；DazBlenderMCP 装的是同一个插件；
- Blender 扩展 `ropeway` 装进本机每个 5.2 以上的 Blender 并启用；DazBlenderMCP 装的是同一个扩展。

DAZ Studio 或 Blender 开着时对应的一步会跳过，关掉后再运行一次即可。`uninstall.cmd` 只删安装时放进去的东西；`install.cmd status` 查看装到了哪里。

- 解压前先解除锁定（右键 zip > 属性 > 勾选“解除锁定”，或 PowerShell 里 `Unblock-File`），否则双击 `install.cmd` 会被 Windows 拦下或要你确认。
- DAZ 插件和安装程序都没有代码签名。Windows 11 的 Smart App Control（智能应用控制）开着时它们会被拦下：`install.cmd` 运行不了（按《安装与使用》1.3 手动安装），一键互传和 `File > Send To` 下的菜单项不能用，从内容库运行脚本导出、导入照常（见《安装与使用》第 7 节）。
- 下一个版本起 Blender 扩展带一个编译好的模块 `dbb_format.pyd`（Linux 是 `dbb_format.abi3.so`，同样没有签名）。它被拦下时扩展整个加载不了，Blender 弹窗写明 “Ropeway's compiled module (dbb_format) did not load” 和原因；这时只能关掉 Smart App Control，或者先不升级（见《安装与使用》第 7 节）。

每个功能怎么用、选项是什么意思，见 [安装与使用](docs/安装与使用.md)。

## 数据和隐私

两个程序之间只经本机的一个文件夹（你的用户文件夹下的 `.ropeway\mailbox`）传递，不联网。唯一的网络功能是 iFacialMocap 实时接收：只在你点“开始接收”后监听你填的 UDP 端口。

## 许可

GPL-3.0-or-later（`LICENSE`），另加一条 GPLv3 第 7 节附加许可（`LICENSE-EXCEPTION.txt`），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。第三方组件见 `THIRD-PARTY-NOTICES.md`，改动记录见 `CHANGELOG.md`。

## 开发

规则、命令和测试见 `AGENTS.md`，规划见仓库根目录的 `docs/ai/agents/plan.md`，交换格式见 `format/SPEC.md`。
