# 改动记录

版本号同时适用于 DAZ 端脚本、DAZ 端插件和 Blender 扩展：两边请用同一个发布包安装。交换包格式有自己的版本号（`format/SPEC.md`“Versions”）。

## 0.3.0

第一个公开版本，包含下面 0.2.0 的全部内容，另有这些改动：

- 追加衣服和头发时，人物转过 Ferry 的 Rigify 控制骨架也能挂上，跟着控制器动；衣服自带的骨骼（裙摆、飘带）只跟着 DAZ 骨骼，没有控制器，导入时提示。人物的网格改由别的工具做的 Rigify 骨架变形时不挂，提示原因。
- 只发姿势和动画：人物已在 Blender 里时，DAZ 端 `File > Send To > Send Pose to Blender`（或对话框里勾 “Pose and animation only”）只发姿势、滑块值、位置和动画，不带网格；Blender 认出场景里的那个人物，把姿势摆到它的骨骼、衣服骨骼和 Rigify 控制器上，动画写进新动作（原动作保留）。认不出（没有、体形改过）时什么都不改，提示先整个发送。
- 补发滑块组：人物导入时没勾的姿势控制组，事后在 DAZ 发送对话框里只勾这几组，再勾 “Add the ticked pose controls to the figure already in Blender”，Blender 把它们加到场景里那个人物和挂着的衣服上（形态键、滑块、驱动、辅助骨骼），已有的滑块保留用户拨的值，不重复导入人物。整个发送时这几组的滑块须为 0，否则拒绝并说明；Geograft、外壳和发束不在补发范围内。
- Blender 导入更快：读交换包时整块校验，建网格和形态键用 float32 缓冲，大数组改存二进制；Genesis 9（398 个滑块）读包 1.45 → 约 0.46 秒、导入 2.41 → 约 1.2 秒，导入结果逐位不变。
- 交换包变小：顶点、面、UV、权重和形变增量存进每个物体的二进制文件（`objects/<id>.bin`）；Genesis 9（398 个滑块）的交换数据 51.4 → 15.5 MB（DAZ 生成的贴图另算，不变）。
- DAZ 导出更快：让贴合物体生成跟随形变时一次设好所有形变、只等 DAZ 处理一轮，读蒙皮权重也更快；Genesis 9（398 个滑块）导出 21.0 → 8.4 秒（同一会话再导出 19.2 → 6.2 秒），导出内容不变。
- 交换包格式升到 0.11（只发姿势的包、补发滑块组的包、二进制数组文件）；0.2.0 读不了新包，两端请用同一个发布包安装。
- 文档：下载后先解除锁定再解压；DAZ 插件没有代码签名，Windows 11 的 Smart App Control 开着时会被拦下（一键互传不能用，从内容库运行脚本照常）。仓库加了问题报告表单、`SECURITY.md`（私下报告安全问题）和 `CONTRIBUTING.md`。

## 0.2.0（没有公开发布）

只在本机试装过（0.1.0 也是）。

- DAZ → Blender：Genesis 9 等人物连同贴合物体的网格、骨骼、姿势、材质；形变变成形态键；随姿势变化的修正形变由驱动拨动；表情和身体姿势控制做成能拨的滑块，Genesis 9 加 ARKit 52 个名字；Geograft 和隐藏面、外壳头发、dForce 生成头发、Strand-Based Hair、HD 形变；时间轴动画和 dForce 模拟结果。
- Blender → DAZ：形变和姿势预设；Blender 里做的衣服；HD 细节烘成法线或置换贴图；动画。
- Rigify 控制骨架，DAZ 动画转到 Rigify 控制器。
- 面捕：导入 Live Link Face CSV 和 Face Cap TXT，iFacialMocap 实时接收，烘焙 52 个 ARKit 形态键。
- 一键互传：两边经本机信箱文件夹互送，DAZ 端插件收到 Blender 发来的东西时自动载入；两边显示对方的插件版本，不一致时提示用同一个发布包重装。
- DAZ 插件在 `File > Send To` 下加“Send to Blender...”和“Load from Blender...”。
- DAZ 端一键发送：`File > Send To > Send to Blender`（不带省略号）沿用上次的设置直接发送，一切顺利时不弹结果框，结果写在状态栏和日志里；DAZ→Blender 由 3 次点击、2 个对话框变成 1 次点击。
- 发布包：`install.cmd` 一键安装（DAZ 脚本、DAZ 插件、每个 Blender 5.2+ 的扩展），`uninstall.cmd` 只删自己装的，`install.cmd status` 查看状态。
- 回传不用先设内容目录：DAZ 导出时把内容目录写进交换包，Blender 回传时偏好设置没填就用排第一的、存在的那个（与 `install.cmd` 装脚本的位置相同），不弹框，侧栏和结果提示写明存到哪里。
- Blender 端少了几步：加 Rigify 控制骨架时 Rigify 没启用就自动启用；“发送到 Daz”写完文件就返回，不再等 DAZ 回复卡住界面，回复到了显示在侧栏；偏好设置去掉“信箱文件夹”（要换位置用两边都认的环境变量 `DBB_MAILBOX`）。
- 追加衣服和头发：人物已在 Blender 里时，DAZ 里只选新穿上的衣服或贴合头发发送，Blender 把它挂到那个人物的骨架上，跟着人物的姿势和形态键动；对不上（没有这个人物、体形改过等）时单独导入并提示原因。
- 交换包格式 0.10。
