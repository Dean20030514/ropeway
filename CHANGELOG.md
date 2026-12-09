# 改动记录

版本号同时适用于 DAZ 端脚本、DAZ 端插件和 Blender 扩展：两边请用同一个发布包安装。交换包格式有自己的版本号（`format/SPEC.md`“Versions”）。

## 未发布（下一版 0.4.0）

- 修正多 UV 集：人物的材质用的不是默认 UV 集时（如 Genesis 3/8 角色的皮肤换成角色自己的 UV 集），以前只导出默认那套，贴图对不上（Genesis 3 Female 的 Genevieve 7：17000 个面里 16210 个的 UV 不对，最多差 0.017，4K 贴图上约 71 像素）。现在导出每个材质实际用的 UV 集，Blender 里各材质接到自己那套；材质要的 UV 集网格上没有、或超过 Blender 每个网格 8 套的上限时导入会提示；回传 DAZ 的置换贴图也烘在各材质自己的 UV 上。所有材质都用默认 UV 集的人物（如 Genesis 9）导出结果逐字节不变。
- 修正姿势预设翻倍：Blender 回传 DAZ 的姿势预设（含动画）以前写的是画面上的值，在 DAZ 里直接双击载入时，由公式驱动的部分会再加一次——Genesis 9 的扭转骨骼转两倍、眼睛从 −3° 变成 −6°、眼睑和胸部偏移翻倍（经 `Load from Blender` 载入时会被修正，所以以前只有双击才出错）。现在预设里每个通道写“画面上的值减去公式加上的部分”，被驱动通道写用户自己拨的部分，双击载入和 `Load from Blender` 都与 Blender 里一样；交换包另记下画面上的值，`Load from Blender` 只在 DAZ 显示得不一样时（如人物发过来之后又改过）才修正。DAZ 导出时把不随姿势和滑块变的公式部分（如没勾成滑块时 Genesis 9 眼睛的 −3°/+3°、拨过的姿势控制）也作为常数偏移带到 Blender。
  - 已知限制：0.4.0 之前导入 Blender 的人物没有常数偏移，回传的预设双击载入时这些部分（发送时没勾成滑块的姿势控制，如眼睛的 −3°/+3°）仍会翻倍（`Load from Blender` 照常修正）；只发姿势也补不上，重新从 DAZ 整个发送一次人物即可。更早（0.3.0 之前）不带公式导入的人物，回传时提示这一点并照旧写画面上的值。
- 关节限位：DAZ 里开着限位的旋转通道（Genesis 9 每根骨骼三个轴都有）随人物导出，Blender 里的 DAZ 骨骼加 Limit Rotation 约束，按 DAZ 的方式夹住：滑块和公式加上去之后再夹，修正形变和被驱动的骨骼读夹住后的角度，回传 DAZ 的姿势也是夹住后的值。以前 Blender 里能把骨骼转过 DAZ 允许的范围，回传后 DAZ 夹住，姿势和修正形变都与 Blender 不同。导入选项 “Use Daz Limits” 默认开；侧栏 Daz 面板的 “Daz Limits On/Off” 一键开关；DAZ 里改过限位后只发一次姿势，Blender 就换成新的（0.4.0 之前导入的人物也是这样加上限位）。
  - 已知限制：Rigify 控制器没有限位，加 Ferry 的 Rigify 控制骨架时会关掉 DAZ 骨骼的限位（否则骨骼停在限位、网格跟不上控制器；侧栏可再打开）；只由公式驱动的通道（如眼睑）关掉限位后仍按导出时的范围夹；大腿、上臂这类三个轴的范围加起来很大的骨骼，个别极端姿势下 Blender 分解出的欧拉角可能和 DAZ 的不同。
- 修正 Rigify 手部：加了 Ferry 的 Rigify 控制骨架后，手指和拇指第一节的扭转以前会丢掉（Rigify 让第一节对准下一节，只留弯曲），拇指挂在手掌下而不是手下。DAZ 姿势里转过手指的人物发到 Blender 后指尖差到 0.3 cm 左右；在 Blender 里转手掌控制器时拇指也跟着动（转 30° 时拇指尖移动 3.9 cm）。现在第一节加了只取扭转的约束，拇指挂到手下，手部每根骨骼与不加 Rigify 时相差不到 0.0002 cm。
  - 已知限制：0.4.0 之前生成的控制骨架照旧，要新手部请重新从 DAZ 发送人物后再添加控制骨架（只删掉控制骨架物体再添加不行，DAZ 骨骼上会留下旧的约束）。Genesis 9 手指第一节在 DAZ 里只允许扭转 ±5°（第二、三节不允许扭转），在 Rigify 控制器上扭得更多时，回传 DAZ 后若 DAZ 开着限位会被夹住。
- 修正接近万向锁时的精度：骨骼的中间轴转到接近 ±90° 时（如上臂前后转 24° 再加 Arms Front-Back 滑块的 66°），从 Blender 姿势算 DAZ 通道的误差会被放大，回传 DAZ 后手的位置差约 0.0025 cm；现在用数值稳定的分解，同一姿势差 0.0005 cm。
- 材质更像 Iray：按 Iray 渲染的对照样板重新校准皮肤、高光和凹凸。Genesis 3/8 角色（Scatter & Transmit）的皮肤以前在 Blender 里亮 17–76%、耳朵亮 1.8–2.3 倍，现在 Cycles 里皮肤在 Iray 的 0.92–1.01、耳朵 0.93；Genesis 9 角色变化在 3% 内（EEVEE 暗 5–7%，更接近 Iray）。另有：
  - 高光层按 Iray 的权重和掠射角强度做（以前权重 0.3 的高光在 Blender 里和权重 1 一样亮）；双瓣高光的两瓣各用自己的粗糙度；PBRSkin 的高光遮蔽（带遮蔽贴图时）和 Detail Normal Map 也导入了。
  - 凹凸强度按 Iray 的算法随贴图像素大小变化（以前 Genesis 9 的脸几乎没有毛孔起伏，Genesis 3 的偏强一倍）。
  - 导入人物时打开 EEVEE 的光线追踪（以前只在有发丝时打开），睫毛、贴图卡片等薄壁材质在 EEVEE 里按单层表面处理，眼睛在 EEVEE 里不再发亮。
  - DAZ 的 8 位颜色属性（如 PBRSkin 的 SSS Color）按 DAZ 自己的 gamma 2.2 换算（以前按 sRGB，暗色偏差最大约 0.005）。
  - 只影响新导入的材质，场景里已有的材质不变（材质上记着配方版本 `dbb_recipe`）。
  - 已知限制：EEVEE 里睫毛比 Iray 亮 1.7–2 倍（EEVEE 对薄卡片的反射没有遮挡，Cycles 里 1.05–1.22）；EEVEE 里半透明皮肤上的高光部分偏亮（皮肤整体亮度差 4% 内）；很薄的 SSS 物体在 Cycles 里比 Iray 暗 10–14%。
- 相机 DAZ → Blender：选中的相机随人物和道具一起发送，也可以只选相机发送；发送对话框勾 “Export every camera in the scene, not only the selected ones” 时场景里所有相机都发送（什么都不选也行，一键发送沿用这个设置）。Blender 里的画面与 Iray 渲染一致：焦距、画面高（Frame Width 是画面的高，横图竖图都一样）、镜头平移、正交相机、景深（对焦距离、F 值、光圈叶片）、相机自己的渲染尺寸（Use Local Dimensions）或渲染设置的尺寸；挂在人物骨骼或物体上的相机照样挂上；时间轴动画逐帧带上位置、焦距、对焦距离和 F 值。实测 Iray 与 Cycles 渲染同一批标记点，位置差不到 0.8 像素，景深模糊大小差 1% 内。导入选项 “Set Active Camera”（默认开）把 DAZ 视口正在用的相机（没有就是第一个）设为场景相机，并把渲染尺寸改成它的。
  - 已知限制：DAZ 的相机没有裁剪面，Blender 里固定为 0.01–10000 米；DAZ 的正交相机不受镜头平移影响（Iray 实测如此），Blender 里也不平移；只发姿势时不带相机。
- 灯光和环境 DAZ → Blender：选中的灯光随人物、道具和相机一起发送，也可以只选灯光发送；发送对话框勾 “Export every light in the scene, not only the selected ones” 时场景里所有灯光都发送。点光、聚光、平行光，点光的 Light Geometry（矩形、圆盘、球、圆柱）都带上，亮度、颜色和色温按 Iray 实测换算，聚光的光锥和衰减、双面、IES 光型、Illumination、Render Emitter、Light Portal 也带上，挂在骨骼或物体上的灯光照样挂上。DAZ 的 Iray 环境（HDRI 的强度、色调、旋转和朝向，Draw Dome，Environment Mode）成为 Blender 的世界环境，太阳和天空换成 Blender 的天空纹理、太阳在 DAZ 算出的位置；色调映射的 ISO、快门、光圈和 cm² Factor 换算成 Blender 的曝光。导入选项 “Set World and Exposure”（默认开；场景原来的世界环境加假用户保留，存盘后也在）。实测（同一个灰平面，Iray 与 Blender 5.2、5.3 的 Cycles 对比）：各类灯光（点光、聚光、平行光、矩形、圆盘、球）在两种光通量和两个距离下亮度差 1% 以内，聚光光斑 2% 以内，色温和彩色灯的颜色差 2% 以内，环境球各方向颜色差 1% 以内，太阳方向差 0.12°，IES 光型 0.3% 以内，色调映射的 ISO、快门、光圈和关闭色调映射 1.1% 以内。
- 材质发光按 Iray 实测的单位换算：以前把 1500 cd/m² 当作强度 1、lm 和 W 一律当作强度 1，发光色温也没带，Blender 里发光物体的亮度可能差几个数量级。现在 cd/m²、kcd/m²、cd/ft²、cd/cm² 按比例换算，lm 按表面积摊开，W 乘发光效能，并带上发光色温（2700 K 的灯片在 Blender 里也是暖色）。只影响新导入的材质。
  - 已知限制：圆柱形的 Light Geometry 在 Blender 里是同面积的面光（亮度差约 10%）；非光度模式的聚光、早上的太阳和天空是近似（Blender 的天空纹理，正午亮度对上，早上 9 点暗约 24%）；色调映射只换算成曝光，Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 不换算，Blender 的视图变换不改（默认 AgX），画面观感与 Iray 不同；关闭色调映射时 Iray 输出不带 gamma，Blender 只设亮度比例；聚光的 Beam Exponent 衰减和 IES 光型只在 Cycles 里有，EEVEE 里是硬边光锥和均匀的点光；灯光不能从 Blender 发回 DAZ。

## 0.3.0

第一个公开版本，包含下面 0.2.0 的全部内容，另有这些改动：

- 追加衣服和头发时，人物转过 Ferry 的 Rigify 控制骨架也能挂上，跟着控制器动；衣服自带的骨骼（裙摆、飘带）只跟着 DAZ 骨骼，没有控制器，导入时提示。人物的网格改由别的工具做的 Rigify 骨架变形时不挂，提示原因。
- 只发姿势和动画：人物已在 Blender 里时，DAZ 端 `File > Send To > Send Pose to Blender`（或对话框里勾 “Pose and animation only”）只发姿势、滑块值、位置和动画，不带网格；Blender 认出场景里的那个人物，把姿势摆到它的骨骼、衣服骨骼和 Rigify 控制器上，动画写进新动作（原动作保留）。认不出（没有、体形改过）时什么都不改，提示先整个发送。
- 补发滑块组：人物导入时没勾的姿势控制组，事后在 DAZ 发送对话框里只勾这几组，再勾 “Add the ticked pose controls to the figure already in Blender”，Blender 把它们加到场景里那个人物和挂着的衣服上（形态键、滑块、驱动、辅助骨骼），已有的滑块保留用户拨的值，不重复导入人物。整个发送时这几组的滑块须为 0，否则拒绝并说明；Geograft、外壳和发束不在补发范围内。
- Blender 导入更快：读交换包时整块校验，建网格和形态键用 float32 缓冲，大数组改存二进制；Genesis 9（398 个滑块）读包 1.45 → 约 0.46 秒、导入 2.41 → 约 1.2 秒，导入结果逐位不变。
- 交换包变小：顶点、面、UV、权重和形变增量存进每个物体的二进制文件（`objects/<id>.bin`）；Genesis 9（398 个滑块）的交换数据 51.4 → 15.5 MB（DAZ 生成的贴图另算，不变）。
- DAZ 导出更快：让贴合物体生成跟随形变时一次设好所有形变、只等 DAZ 处理一轮，读蒙皮权重和形变也更快；Genesis 9（398 个滑块）导出 21.0 → 约 6.5 秒（同一会话再导出 19.2 → 约 3.1 秒），导出内容不变。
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
