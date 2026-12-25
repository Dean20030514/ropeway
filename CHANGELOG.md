# 更新日志

版本号同时适用于 `ropeway.exe`、DAZ 插件、DAZ 脚本和 Blender 扩展：都用同一个发布包安装。交换包格式有自己的版本号（`spec/FORMAT.md`“Versions”）。

0.5.0 是合成一个产品之后的第一个版本。之前是两个项目：互传叫 Ferry（更早叫 DazBlenderBridge），AI 助手叫 DazBlenderMCP，它们各自的版本列在后面。

## 0.5.0（未发布）

### 合成一个产品

- Ferry 和 DazBlenderMCP 合成 **Ropeway**：一个发布包 `Ropeway-<版本>.zip`、一个安装程序。解压后双击 `ropeway.exe`，在菜单里选安装、只装互传、检查或卸载，取代原来的两个发布包和里面的五个 `.cmd`；也可以用命令行（`ropeway install|uninstall|status`，原来的 `diagnose` 并进了 `status`）。
- 装着 Ferry 0.4.0 及更早、DazBlenderMCP 0.2.0 及更早的直接装新的，不用先卸载：旧插件、旧扩展、旧脚本会被换掉（你改过的脚本留着），旧扩展的偏好设置搬进新扩展，AI 客户端里的登记改指 `%USERPROFILE%\.ropeway\server\ropeway.exe`，你自己加的环境变量和参数带过来。见《安装与使用》1.4 节。安装记录从 `%LOCALAPPDATA%\Ferry` 换到 `%USERPROFILE%\.ropeway`；`--skip` 的名字改成 `server`、`clients`、`scripts`、`plugin`、`blender`。
- DAZ 插件合成一个 `dsp_Ropeway.dll`，取代 `dsp_DazBlenderBridge.dll` 和 `dsp_DazBlenderMCP.dll`：`File > Send To` 下的菜单项和自动载入不变，AI 工具的开关从 Connect > DazBlenderMCP 换到 Connect > Ropeway（装过旧版本的 DAZ 可能还显示旧名，开关照样能用）。旧插件不能和它同时装着，安装时会换掉。
- Blender 扩展合成一个 `ropeway`（界面上叫 Ropeway），取代 `dbb_bridge` 和 `dazblender_mcp`，侧栏从 Daz 和 MCP 两个标签变成一个 Ropeway 标签。要留意：
  - 对 Blender 来说这是一个新扩展。安装程序会把旧扩展的偏好设置（DAZ 内容目录、接收开关）搬过来，再卸载旧扩展；不用安装程序、自己从磁盘装扩展的，要先在 编辑 > 偏好设置 > 获取扩展 里卸载旧的再重启 Blender，偏好设置也要重新填。旧扩展还启用着时新扩展不工作，侧栏写明是哪一个。
  - 原来绑在按钮和菜单项上的快捷键照旧能用（操作的名字没改）。
  - Blender 开着时更新扩展，要重启才用上新版本，没重启时扩展不工作并写明原因。
  - 后台监听的命令从 `blender -b --command dbmcp` 改成 `blender -b --command ropeway`。扩展里编译好的模块只有一个 `dbb_format.pyd`；它被 Windows 或杀毒软件拦下时扩展整个载入不了，Blender 会弹窗写明原因。
- DAZ 脚本换到内容目录的 `Scripts\Ropeway`（以前是 `Scripts\DazBlenderBridge`），内容库里也在 Scripts > Ropeway 下。
- 信箱换到用户文件夹下的 `.ropeway\mailbox`，互传和 AI 工具共用一个文件夹、一套规则（以前一个在系统临时文件夹下的 `DazBlenderBridge\mailbox`，一个在 `.dazblendermcp\mailbox`）。DAZ 和 Blender 两边要一起更新：新旧版本互相看不见，会提示对方没在接收。
- 环境变量改名：`ROPEWAY_MAILBOX`（换信箱位置）、`ROPEWAY_LISTEN`（设为 0 时 DAZ 插件完全不监听，自动载入也停）、`ROPEWAY_SCRIPTS`（换互传脚本的文件夹）、`ROPEWAY_TOOL_SCRIPTS`（换 AI 工具脚本的文件夹）；旧名 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBMCP_LISTEN`、`DBB_SCRIPTS`、`DBMCP_SCRIPTS` 还认。DAZ 端一个没有界面的设置（`DazBlenderBridge/Link` 里的 `mailbox`）去掉了。
- 界面、提示和撤销记录里的名字都换成 Ropeway：AI 工具在 DAZ 和 Blender 撤销列表里的步骤叫“Ropeway <工具名>”，AI 客户端里两个服务器显示为“Ropeway for DAZ Studio”“Ropeway for Blender”（登记的名字仍是 `daz` 和 `blender`）。DAZ 端没指定位置的交换包、渲染图写到 `文档\DAZ 3D\Studio6\Ropeway\` 下（以前是同一处的 `DazBlenderBridge\` 和 `DazBlenderMCP\`，旧文件夹不动）。写进内容目录的文件夹名 `DazBlenderBridge`（形变、姿势、服装、身材预设和贴图）不改，旧场景照常找得到。

### 改动

- 不再需要 Python：MCP 服务器和安装程序改用 Rust 写成，就是 `ropeway.exe` 一个程序。从 DazBlenderMCP 0.2.0 更新时旧的 Python 版服务器文件一并删掉，不再有 `--python` 参数。AI 客户端开着、服务器正被用着时也能更新（旧的先挪开，客户端重开后用新的）。`ropeway.exe` 没有数字签名：开着 Windows 的智能应用控制时可能不让它运行，杀毒软件也可能把它删掉。发布包新增 `THIRD-PARTY-LICENSES.txt`，列出编进去的组件的许可。
- DAZ 插件里的信箱代码改用 Rust 写成，合并后的 DLL 约 738 KB（原来两个分别约 108 KB 和 177 KB）。
- Blender 的界面是中文时，扩展的按钮、菜单、操作结果、错误、警告和侧栏里的消息都是中文，语言设成“自动”也一样（以前只有一部分标签有中文，“自动”时全是英文）；侧栏里的长句子自动换行。给 AI 工具和系统控制台的仍是英文。
- 互传少点几下：
  - DAZ 的 `Send to Blender...` 对话框重排：先选发什么（整个人物、只发姿势和动画、补发滑块组），常用的勾选在下面，文件夹、HD、形变名和 dForce 收进 **Advanced**。
  - 导出和等 Blender 时有进度窗口，可以取消。写文件之前取消什么都不留下；写文件时取消，包会写完整，只是不通知 Blender。
  - Blender 没开、没在接收或正忙而没接手的包，之后在侧栏点“导入发来的包”就能导入，不用自己找 `manifest.json`（一天内有效，只留最近一个）。Blender 正忙时，DAZ 的提示说明它在忙什么。
  - 一键导入只在场景里还没有 DAZ 送来的内容时，才换场景的世界环境、曝光、相机和渲染尺寸，之后不再动它们。要再换，在对话框里勾 “Use this scene's lighting, exposure and camera in Blender”，或用 文件 > 导入。
  - Blender 侧栏加了“带选项发送...”；选中还没有控制骨架的 Genesis 9 时有“添加 Rigify 控制骨架”，点中人物的网格也能用，人物带动画时一起转过去（可以不勾）。
  - DAZ 内容目录只有在导出对话框里改过才记进偏好设置，一键发送不再写它。侧栏的“AI 助手”面板默认收起。
- 安装和卸载要改 DAZ Studio 或 Blender 里的东西、而它还开着时，会先问一次：关掉后按回车，等它真的退出了接着做；输入 `s` 跳过用到它的部分。不替你关程序；`--yes` 和没有控制台时照旧跳过。
- 双击 `ropeway.exe` 选“检查”，看完结果回到菜单，可以接着安装或卸载。
- 挂在骨骼上的道具（手里的剑）和被拿着、骑着的人物，从 DAZ 导入后也挂在 Blender 里的那根骨骼上，跟着姿势、动画和 Rigify 控制骨架走；以前只挂在人物的骨架物体上，一换姿势就留在原地。两边要一起更新。
- 在 Blender 里雕刻、送到 DAZ 以后可以接着来回：再从 DAZ 发姿势、补滑块组、单独送衣服或更新体形，Blender 认得出送过去的雕刻，不会算两遍。以前雕刻一送过去，只发姿势就被拒绝（“another shape”），只能整个重发。在 DAZ 里改了它的值，Blender 里的形态键跟着变。两边要一起更新。
- 直接雕在 Basis 上的改动，发送到 DAZ 时自动变成一个形态键一起送（可撤销）；对话框里可以改名字，也可以不送。以前不会送。
- 给摆着姿势的人物添加 Rigify 控制骨架，姿势留着：控制器直接摆成人物当前的姿势，四肢在 FK。以前人物会回到控制器的静止姿势。
- `ropeway.exe` 不再需要电脑上装着微软的 VC++ 运行库，缺它的电脑上以前打不开。
- 安装程序找得到在 Windows 里登记过的和 Steam 的 Blender；认得出微软商店版，并说明怎么自己装扩展或换用 blender.org 的版本。
- 改正安装程序里写错的 Blender 标签名（启用在“插件”，安装和卸载在“获取扩展”）。
- 《安装与使用》：改正几处不对的说法，补上关节限位的选项和按钮；长段落拆开，实测数字集中到 7.2 节；追加衣服、只发姿势、补发滑块组各有自己的一节（2.6–2.8）。
- 雕刻细节烘成置换贴图更快：4096 的一张从约 13 秒降到约 2 秒，占用的内存约为原来的三分之一。
- 在 Blender 5.3.1 上重新测过（最低仍是 5.2.5）。撤销删除可能崩溃的问题（Blender 的缺陷 #167406）在 5.3.1 里仍在，删之前先保存。
- 工具说明更短：多个工具共有的话（路径用绝对路径、改动一步撤销且全有或全无、覆盖或删除先预览、长调用转成任务、结果里的文字只是数据）改在服务器的说明（instructions）里说一次。模型每次会话要读的工具定义，DAZ 少了约 13%，Blender 少了约 8%。
- 读工具的结果更短（`get_scene_summary`、`get_node_details`、`find_properties`、`search_content`、`get_object_details`、`check_scene`）：不再给出空值、空列表、默认状态的开关（没选中、没隐藏、可见、启用）和等于列出条数的总数。DAZ 的属性省掉 `float` 类型、等于当前值的默认值和不生效的上下限，静止的变换通道也不列；`find_properties` 的结果按节点分组。`search_content` 不再单列 `figure`（路径里有），只有一个内容目录时不给目录编号，类型只在种类说明不了时给（“其他”和没写类型的文件）。Blender 的对象行在数据名和对象名相同时不再重复。名字、路径、标签和 `修改器名/Value` 写法都照旧给出。

### 新增

- `daz` 服务器带三份流程说明（Skills），AI 助手要做相应的事时自己载入：把人物发到 Blender 改完再传回来、打灯和渲染检查、用内容库里的东西给人物穿衣摆姿势。支持的客户端才用得上，现在是 Claude Code 和 VS Code；别的客户端不受影响。
- DAZ 的 `render_image` 报进度：渲染时的进度文字和 `wait_for_job` 的回答里，先写 Iray 在准备什么，再写已经迭代多少次、画面收敛了百分之几。收敛的百分比不是还剩多久：渲染通常按时限结束。
- 改了体形再发送，不用重做 Blender 里的工作：DAZ 的 `Send to Blender...` 对话框多一个选择 “Update the shape of the figure already in Blender”，Blender 就地把场景里那个人物（网格、形态键、关节、驱动、Rigify 控制骨架和衣服）换成新体形。你加的形态键、在 Basis 上雕的改动、权重、修改器、材质、约束和动画都留着，可以一步撤销。文件 > 导入 里也有同样的选项。材质、HD 细节、头发和道具这次不更新。见《安装与使用》2.9 节。
- 中止 DAZ 的渲染：`render_image` 转成任务后，用 `wait_for_job` 加 `cancel` 就能让 DAZ 停下 Iray 渲染（实测一秒内停下），文件里留着停下时已经渲染出的画面，结果里标出 `stopped`。客户端在调用转成任务之前就取消时（比如在 Claude Code 里按 Esc），DAZ 也会停下渲染，不再一直渲染到 `max_seconds`、期间一直忙着。别的任务不能中止，会执行完。
- 中止 Blender 的渲染：`render_image` 用 Cycles、`max_seconds` 超过 50 时，在另外启动的一个 Blender 里渲染场景的副本，同样可以用 `wait_for_job` 加 `cancel` 中止，文件里留着已经渲染出的画面。CPU 上默认设置约一秒停下，关掉自适应采样时最多约 40 秒。EEVEE、Workbench 和更短的渲染照旧在当前的 Blender 里做，不能中止。
- 支持 MCP 的任务扩展（Tasks）：客户端支持时（Claude Code 终端 2.1.304、桌面版 2.1.331 起，Codex 0.180.0 起），超过约 50 秒的调用回的是协议里的任务，由客户端自己等结果、取结果、中止，AI 不用反复调用 `wait_for_job`；结果完成后一小时内可以重复取。Codex 里按 Esc 会让 DAZ 或 Blender 停下能中止的渲染。任务的进度 10 秒一跳（50、60、70 秒……），`codex exec` 不会每 2 秒印一行。不支持的客户端（Cursor 等）和原来一样。
- Blender 做的衣服送回 DAZ 时（`export_to_daz`，以及 `send_to_daz` 的 `export`）可以选：`smoothing` 设 DAZ 的网格平滑（默认和 DAZ 自带的衣服一样：Base Shape Matching、迭代 2 次、和人物碰撞、碰撞迭代 3 次；`false` 不加；给一个对象只改其中几项），`face_groups` 设成 `blender` 保留衣服自己的面组（以对象名命名；这时在 DAZ 视口里点衣服选中的是衣服，不再是人物的骨骼），`content_type` 设内容类型（如 `Follower/Wardrobe/Shirt`）；不给时照互传自己的默认值。`load_from_blender` 的结果里，衣服带上 DAZ 读回的平滑设置和内容类型。
- 支持 Claude 桌面版（Windows）：安装时把 `daz` 和 `blender` 登记进它的 `claude_desktop_config.json`（从微软商店装的和从官网安装程序装的都找得到；几份都有时改最近改过的那份），只替换这两项、别的设置和服务器不动，改之前留备份；卸载时只删这两项。桌面版只在启动时读配置，开着时安装结果和自检会提醒完全退出再打开。`--clients` 用 `claude-desktop` 指它。
- 重启和版本提醒：DAZ Studio 或 Blender 在两次调用之间重启过（上次用的那个已不在监听、换了一个在答），或同一个进程重新开始监听（比如重新启用了插件），工具结果的末尾会多一段提醒：场景可能和上次不同，没保存的改动可能已经丢了，先看看现在的场景再接着做。只是换用另一个仍在监听的实例不算。两边插件的版本和服务器不同时，每个实例提醒一次，并说明用同一个发布包重新安装。
- Blender 的 `run_blender_python` 执行的代码载入了文件（回到启动文件、恢复出厂设置、打开别的文件）时，结果里会说明：现在开的是哪个文件、之前没保存的改动是否因此丢了、不能撤销。Blender 载入文件时不会问，没保存的改动直接丢掉；恢复出厂设置还会关掉 Ropeway 扩展，结果里会提醒到 Blender 的偏好设置里重新启用。这类代码照样执行，不会被拦。
- 安装自检（`ropeway.exe` 菜单里的 3，或 `ropeway status`）：只读，逐项打 ✓ 或 ✗，每个 ✗ 下面写怎么修，有问题时退出码为 1。查装着的 `ropeway.exe` 是否和发布包里的相同、能不能运行；每个客户端的 `daz`、`blender` 有没有登记、是不是本项目、登记的服务器文件在不在、参数对不对；每个 Blender 的扩展装了、启用了、版本对不对；DAZ 插件在不在、是否相同、有没有被 Windows 拦下（读 Windows 的代码完整性日志，插件放进去以后有拦下它的记录就打 ✗，并按拦它的是智能应用控制还是别的应用控制策略给出修法；只用样例测过，没在开着智能应用控制的电脑上试过）；DAZ 脚本在不在、是否相同，DAZ 的日志里有没有载入插件；现在有没有在监听的 DAZ 和 Blender；有没有没清理完的旧版；开着 Windows 智能应用控制时提醒。服务器报“没有找到正在监听的 DAZ Studio/Blender”时会告诉你运行它。
- 后台运行的 Blender（没有窗口）也能用 `capture_viewport` 看 3D 视图：按那个视图自己的角度、着色和叠加层直接画出来，没有标题栏和操作手柄。着色是“渲染”而引擎是 Cycles 时画不出来，改画材质预览并在结果里说明。`frame_camera` 在后台也会让视图看向相机。要有能用的显卡。
- 送出前先跑 dForce：DAZ 的 `Send to Blender...` 对话框加 “Run dForce first …”，发过去的衣服就是垂好的样子。摆好的一个姿势也能这样发，不用再做成动画。模拟失败、被你取消，或者衣服飞了（离姿势超过 30 cm），就不发送并说明原因。见《安装与使用》2.1 节。
- DAZ 衣服在 Blender 里少穿进身体：DAZ 里开着网格平滑、和人物碰撞的衣服，导入时加一个缩裹修改器，渲染时把陷进身体的点推出来，什么姿势、哪一帧都管用。视口里默认关着（开着播放会慢到两三倍），要看就在修改器面板里点亮。不想要就关掉导入选项“衣服不穿进身体”，或在修改器面板里删掉。见《安装与使用》2.2 节和 7.1 节。
- `export_to_blender` 加 `simulation`（把 dForce 已经模拟好的形状当顶点缓存送到 Blender，和 `animation` 一起用时带每一帧，否则只带现在这一帧）和 `simulate`（先跑 dForce 再送；开始以后停不了，这段时间 DAZ 不回应别的调用）。
- `export_to_blender`（以及 `send_to_blender` 的 `export`）加 `update`：`"pose"` 只送姿势、滑杆值和动画，`"sliders"` 只给人物补上 `sliders` 指定的滑杆组，都更新 Blender 里已经导入的同一个人物，不再整个重送。`import_daz_package` 的结果用 `updated` 列出更新了哪个人物、改了什么。
- 只送衣服或头发、不带它穿在的人物时，`export_to_blender` 的结果列出它和对应的人物；送到已经导入了这个人物的 Blender 里，它会挂到那个人物的骨架上，`import_daz_package` 的结果里标出 `attached_to`。
- `export_to_blender`、`import_daz_package`、`export_to_daz`、`load_from_blender` 的结果都带互传的版本；`send_to_blender`、`send_to_daz` 两边版本不同时会提醒用同一个发布包把两边一起装好。
- Codex 0.173 起会让多个对话共用一个服务器进程；现在每个对话用 `use_instance` 选的实例、长调用的任务和覆盖/删除的确认令牌各管各的，不会串到别的对话。
- DAZ Studio 或 Blender 正忙时，回复里说明原因：DAZ 弹出对话框时给出它的标题、文字和按钮（要你自己在 DAZ 里处理，工具不会替你点），Blender 有模态操作（如文件浏览器）时给出操作名。
- DAZ 新工具 `find_properties`：按词找属性，能找到形变旋钮（它们内部都叫 `Value`，按所在修改器区分），给出能直接交给 `set_properties`、`set_keyframes` 的写法 `修改器名/Value`。
- DAZ 新工具 `set_surface`：查看、修改材质表面的数值、颜色和贴图，一步撤销；贴图文件不存在时直接拒绝，不让 DAZ 弹框。
- Blender 新工具 `set_modifiers`：加、改、删、排序修改器，或“应用”一个修改器（先预览，再带一次性令牌确认；网格有形态键或被共用时拒绝）。
- 相机：`export_to_blender` 会把选中或指定的相机一起送出，结果用 `cameras` 列出；`import_daz_package`（以及 `send_to_blender` 的 `import`）加 `set_camera`，默认把包里的活动相机设为场景相机、渲染尺寸跟着它，结果里相机行带包里的编号。`export_to_blender` 加 `all_cameras`：场景里的相机全部一起送出，什么都不选也行。导入失败时，场景相机、渲染尺寸和像素宽高比也会放回去。
- 灯光和环境：`export_to_blender` 会把选中或指定的点光、聚光、平行光一起送出，结果用 `lights` 列出；加 `all_lights`，场景里这几种灯光全部一起送出，什么都不选也行。`import_daz_package`（以及 `send_to_blender` 的 `import`）加 `set_world`，默认把包里的 Iray 环境设为场景的世界环境（新建的“Daz Environment”）、按 Iray 色调映射设置曝光；关掉它就不动场景原来的世界环境和曝光。结果里灯光行带包里的编号。导入失败时，场景原来的世界环境、曝光也会放回去，导入时给被换下的世界环境加的假用户也会撤掉。
- `set_environment` 在场景还没有 Iray 的色调映射节点（Tonemapper Options）时一并建好，用默认设置，和环境节点在同一个撤销步骤里。没用 Iray 渲染过的场景原来没有这个节点，送到 Blender 时就不带色调映射，Blender 的曝光对不上。结果里 `tonemapper_created` 说明这次建没建。
- Blender 新工具 `edit_shader`：查看或补丁式修改材质的着色节点（加删节点、改输入和设置、连线断线），先在副本上试，全部成功才改，一步撤销。

### 修正

- Genesis 3 弯膝盖时，膝盖的修正形变在 Blender 里没有建成（公式比 Blender 允许的 255 个字符长），和 DAZ 差到 0.54 cm。现在放不下的公式自动拆开，差 0.003 cm 以内。
- Blender 里开着“手臂前后”“弯腰”这类姿势滑块时套用动作，手指等骨骼会乱转（最多差 180°）。Genesis 9、8、3 都会碰到，现在转到动作要求的方向。
- 在 DAZ 里载入 Blender 做的衣服时，人物如果是用姿势滑块摆的姿势（比如手臂抬着），衣服会按抬着的手臂适配，袖子最多偏了 31 cm。现在适配前把姿势滑块也归零，适配完放回去。
- 几个中文名字的形态键送到 DAZ 时都叫 `Morph`，后送的盖掉先送的。现在各是一个形变，滑块上仍显示中文名；拉丁字母的名字不变。以前送过中文名的，再送一次会多一个新形变，旧的 `Morph` 在 DAZ 里调成 0 就行。
- 手里拿着或骑着的人物：和拿它的人物一起只发姿势时，不会再摆在拿它的人物换姿势之前的位置上。
- 整个发送时先选道具、后选人物，道具照样挂在手上（以前会断开，单独留在场景里）。
- 挂在 dForce 头发骨骼上的东西（发夹）会让 Blender 拒绝整个包。现在照常导入，东西挂在头发物体上，并提示一句。
- 导入时不勾“套用 DAZ 姿势”，手里的道具和挂在骨骼上的相机、灯光跟着手走，不再留在半空。
- 给 AI 助手的流程说明里，几处照着写会被拒绝的调用改对了（送回姿势和动画要给内容目录，单独送相机要给文件夹，查属性要给关键词）。
- 给 AI 助手的说明里，骨骼路径的例子写错了（应是 `Genesis9/l_upperarm`，节点名里没有空格），照着写会先报一次“no node”。
- DAZ 视口开着 NVIDIA Iray 预览时，`capture_viewport` 存成 JPEG 的图背景不再是黑白噪点。刚切到 Iray、画面还是灰模时，结果里会说明预览可能刚开始，过几秒再截。
- 挂在骨骼上的相机和灯光，那根骨骼被身材滑块转动或移动过时，位置也对了（以前按没拨滑块的位置摆）。
- 在 Basis 上雕过之后，从 DAZ 只发姿势、补发滑块组或单独送衣服，不再被误判成“在 DAZ 里改过”而拒绝或接不上（新导入的人物；以前导入的照旧）。
- 应用身材、补发滑块组之后，你自己加在骨头上的约束不再被挪到 DAZ 的限位和辅助约束前面。
- 应用过身材（或更新过体形）的人物烘 HD 雕刻细节时，按 HD 导入时的身材量，不再把身材的变化烘进贴图。
- 导入中途失败时两边都退回原样：以前只有 AI 工具会退，一键发送和“导入 DAZ 交换包”失败后会留下做了一半的物体，DAZ 的 `Load from Blender` 会留下已经载入的那部分。现在新建的物体、改过的场景设置、时间轴、相机、渲染尺寸和选择都退回，衣服接到已有人物上失败时那副骨架也还原，提示里写明已退回；再按一次撤销，退的是你自己的上一步。`Load from Blender` 现在是全有或全无：包里有一样载入不了，其余的也不留下。例外：给已有人物补发姿势或滑块组中途失败时，那个人物可能改了一部分；已经存进内容库的服装文件不删。两种情况提示里都会写明。
- AI 工具 `load_from_blender` 失败时，和 `Load from Blender` 菜单一样把场景完整放回去（以前会留下合并进来的形变、自动跟随加上的同名形变和适配好的衣服），结果里写明放回了什么、有没有放不回的。
- AI 的导出和载入（`export_to_blender`、`load_from_blender`、`send_to_blender`、`send_to_daz`）要求 DAZ 脚本和 DAZ 插件是同一个版本，不同就拒绝并提示重新运行 `ropeway.exe`。只更新了脚本、插件因为 DAZ 开着还没换时会遇到：关掉 DAZ 再运行一次安装程序就好。菜单和一键发送不受影响。
- 一键发送时 Blender 的导入警告在 DAZ 的结果对话框和 Blender 侧栏里都看得到（以前只在 Blender 的系统控制台里）。
- 选中 Rigify 控制骨架时，发送到 DAZ 照样找得到它控制的人物。
- 发送到 DAZ 时，点中的形态键是 DAZ 自带的或不动任何顶点，就跳过它、照发姿势，并说明跳过了哪个（以前整次发送被拒绝）；在导出对话框里指名要它时照旧拒绝。
- 导出对话框不再带着上一个人物的形态键、姿势名、文件夹和帧范围，其他选项照旧记住。
- Blender 开着几个窗口、第一个没有 3D 视图时，一键导入改用有 3D 视图的那个窗口。
- `set_material` 给共用一个网格的几个物体加材质时只加一个材质槽。
- 当前时间不在第 0 帧时在 DAZ 里载入 Blender 做的服装，摆过姿势的骨骼上不再多出一个关键帧。
- `get_object_details` 的自定义属性里的列表以前不受 `max_items` 限制：互传存在网格上的形变清单会整张给出（Genesis 9 一个对象就有约 33 KB）。现在每一层都按 `max_items` 截断，截断后仍超过 1,000 字符的列表或对象只说明有几条、可以用 `run_blender_python` 读全。
- `set_keyframes` 一次给两个不同的形变旋钮打键时，不再误报“同一属性写了两次”。
- `set_modifiers` 在一次调用里先“应用”一个修改器、后面又加修改器时，自动起的名字不再撞上应用留下的副本（`Mirror.001` 这类），以前会让整次调用失败。
- `get_node_details` 给出的属性贴图路径改用正斜杠，和 `set_surface`、`set_environment` 一致。
- Codex 对话的连接租约 ID 不是 1–200 个字符的字符串时直接报参数错误，和 `codex/connection/open` 一样。
- DAZ 的浮点颜色（Iray 的颜色属性，如 Environment Options 的 Environment Tint）在 `get_node_details`、`find_properties` 里按线性 0–1 给出，类型写 `float_color`，`set_properties` 也按线性 0–1 写。以前按 0–255 读写，精度只有 1/255，也看不出是浮点颜色。`set_surface` 换算 8 位颜色改用 DAZ 自己的 gamma 2.2；以前用 sRGB 曲线，中间调最多差约 0.009。

## Ferry 0.4.0

与 0.3.0 同日发布，取代 0.3.0：新装直接装 0.4.0，装过 0.3.0 的用 0.4.0 的 `install.cmd` 升级即可。交换包格式升到 0.12：DAZ 和 Blender 两端都要是 0.4.0，0.3.0 的一端会提示版本不同。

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
- 相机 Blender → DAZ：选中相机点 **发送到 Daz（Send to Daz）** 按当前帧发送；文件 > 导出 > Daz 相机（Daz Cameras）可带动画（位置、焦距、对焦距离、F 值逐帧打关键帧，DAZ 时间轴跟着改）；导出形变和姿势时也可以勾 “Selected Cameras” 一起发送。从 DAZ 导入的相机按名字更新原来那台（挂在人物或物体上的照样挂着），其余新建；Blender 的场景相机成为 DAZ 视口的相机，渲染尺寸跟着改。任一种传感器适配、镜头平移、正交相机、景深（含对焦物体、对焦骨骼）都换算成 DAZ 的设置，载入后逐项回读核对。实测（Blender 5.2、5.3 各 13 张，Iray 对 Cycles）标记点位置最多差 0.67 像素。
  - 已知限制：全景相机不导出；像素不是方的时提示（DAZ 渲染方像素）；镜头平移、画面高、景深开关、光圈叶片 DAZ 不能打关键帧，动画里变化时按当前帧的值；撤销能删掉新建的相机，视口相机和渲染尺寸不撤回。
- DAZ 导出色调映射时，取不到 Burn Highlights、Crush Blacks 的后备值改成 DS 6.26 的默认 1 和 0（以前是 0.25 和 0.2）。
- 灯光和环境 DAZ → Blender：选中的灯光随人物、道具和相机一起发送，也可以只选灯光发送；发送对话框勾 “Export every light in the scene, not only the selected ones” 时场景里所有灯光都发送。点光、聚光、平行光，点光的 Light Geometry（矩形、圆盘、球、圆柱）都带上，亮度、颜色和色温按 Iray 实测换算，聚光的光锥和衰减、双面、IES 光型、Illumination、Render Emitter、Light Portal 也带上，挂在骨骼或物体上的灯光照样挂上。DAZ 的 Iray 环境（HDRI 的强度、色调、旋转和朝向，Draw Dome，Environment Mode）成为 Blender 的世界环境，太阳和天空换成 Blender 的天空纹理、太阳在 DAZ 算出的位置，天空和太阳的颜色、亮度按太阳高度逐通道校准到 Iray（SS Sun Disk Intensity 也带上）；圆柱形的 Light Geometry 按 Iray 的样子建成发光的圆管，带矩形或圆盘形状的聚光变成按聚光光型发光的面光；色调映射的 ISO、快门、光圈和 cm² Factor 换算成 Blender 的曝光。导入选项 “Set World and Exposure”（默认开；场景原来的世界环境加假用户保留，存盘后也在）。实测（同一个灰平面，Iray 与 Blender 5.2、5.3 的 Cycles 对比）：各类灯光（点光、聚光、平行光、矩形、圆盘、球）在两种光通量和两个距离下亮度差 1% 以内，聚光光斑 2% 以内，色温和彩色灯的颜色差 2% 以内，环境球各方向颜色差 1% 以内，太阳方向差 0.12°，IES 光型 0.3% 以内，色调映射的 ISO、快门、光圈和关闭色调映射 1.1% 以内，圆柱灯 1% 以内，非光度模式和带形状的聚光 1.3% 以内（光斑 5% 以内），太阳和天空（太阳高度 3°–85°）亮度 4% 以内、颜色差 1.2% 以内。
- 材质发光按 Iray 实测的单位换算：以前把 1500 cd/m² 当作强度 1、lm 和 W 一律当作强度 1，发光色温也没带，Blender 里发光物体的亮度可能差几个数量级。现在 cd/m²、kcd/m²、cd/ft²、cd/cm² 按比例换算，lm 按表面积摊开，W 乘发光效能，并带上发光色温（2700 K 的灯片在 Blender 里也是暖色）。只影响新导入的材质。
  - 已知限制：球形和圆柱形的聚光按矩形聚光近似；双面圆柱灯在 Blender 里偏亮（约 1.6 倍）；太阳低于 2° 时没有校准，SS Haze 等天空的其余设置不带；色调映射只换算成曝光，Burn Highlights、Crush Blacks、Saturation、Gamma、Vignetting 不换算，Blender 的视图变换不改（默认 AgX），画面观感与 Iray 不同；关闭色调映射时 Iray 输出不带 gamma，Blender 只设亮度比例；聚光的 Beam Exponent 衰减、带形状的聚光的光锥和 IES 光型只在 Cycles 里有，EEVEE 里是硬边光锥、不带光锥的面光和均匀的点光，圆柱灯的发光网格在 EEVEE 里没有实测；灯光不能从 Blender 发回 DAZ。
- Blender 做的衣服在 DAZ 里加网格平滑：适配后按 DAZ 自带衣服（G9 Base Shirt）的设置加平滑修改器（保持原形、迭代 2 次、与所穿人物碰撞 3 次、Interactive Update 关），存成资产后在新场景里载入照样与人物碰撞。实测 Genesis 9 摆大幅度姿势时，测试上衣穿进身体超过 0.1 cm 的顶点从 10 个降到 0 个，宽松裙子从 5 个降到 1 个。导出对话框新增选项：平滑开关、类型（保持原形或通用）、迭代次数、是否与人物碰撞、碰撞次数，DAZ 内容类型（衬衫、裤子、裙子等，DAZ 内容库按它分类；以前一律记为 Follower），保留 Blender 的面组（默认关：换成人物的面组，和 DAZ 自带衣服一样）。同一个 Blender 会话里沿用上次的选择。
  - 已知限制：DAZ 视口默认不显示平滑（Iray 渲染时生效，和 DAZ 自带衣服一样）；平滑会把开口边缘静止时往里拉约 0.25 cm；宽松裙子在腿抬得很高时个别顶点仍在腿里；用裙子类投影模板时勾“保留 Blender 的面组”会改变 DAZ 里的变形（导出对话框和 DAZ 载入时会提示）。肚脐附近 0.16 cm 的偏差查明是默认 Genesis 9 开着的肚脐形变带来的（见使用说明第 7 节）。
  - 交换格式 0.12 的衣服记录新增 `smoothing`、`face_groups`、`content_type`（都可省略，省略时同以前）。
- 身材滑块：发送对话框新增 “Shape controls to keep adjustable in Blender”，按组列出身材（`/Actor`）控制，写明每组的滑块数、形态键数、内存和辅助骨骼数，默认不勾。勾了的组在 Blender 的 Daz 滑块面板里能拨：人物和贴合衣服的形状、关节中心和末端、hip 平移、骨骼和人物的整体缩放、受身材控制的修正形变都跟着变，静止姿势是发送时的身材；“Daz 滑块归零”回到发送时的身材。没勾的组和以前一样按当前值烘进形状，发送结果不变。加 Rigify 控制骨架后身材滑块锁住（控制骨架按发送时的体形生成）。实测（Genesis 9 带短裤、上衣，17 个身材组、117 个滑块全勾，Blender 5.2、5.3）：25 组身材 × 姿势与 DAZ 的顶点最大差 0.0175 cm、骨骼头 0.013 cm，修正形变值 1.3e-6；发送时的身材下与以前烘进的结果差 0.014 cm，不勾身材组时完全照旧；包 39.9 → 61.6 MB，导入 1.0 → 3.9 s，只动骨骼的动画 706–808 → 278–284 fps。
  - 已知限制：只影响睫毛、卡通眼这类跟随物体的身材控制照旧烘进并提示；按轴缩放的骨骼不随身材滑块变（提示）；直接挂在骨架物体上（不挂骨骼）的物体不随人物的整体缩放变；补发滑块不能加身材组，要整个发送；勾了身材组的人物有约 0.02 cm 的误差（Blender 约束在深骨链上的单精度误差，嘴唇、手指、舌头处最大）；骨骼缩放不同处双四元数混合的顶点摆姿势后与 DAZ 有差别（45° 时最大 0.21 cm）。
  - 交换格式 0.12 的控制新增 `shape`、关节记录新增 `point: "end"`、人物记录新增 `scale_channels`，表情形变新增 `base`（都可省略，省略时同以前）。
- 应用身材到静止姿势：Daz 滑块面板新增按钮 **应用身材到静止姿势（Apply Shape to Rest Pose）**，身材滑块拨得与发送时不同时可用。按下后人物（连同贴合的衣服、Geograft）的静止骨骼、网格和所有形态键都换成当前身材，和“在 DAZ 里拨到同一组值再整个发送过来”的结果相同；之后“Daz 滑块归零”回到应用后的身材，一次撤销能撤回。有 Ferry 的 Rigify 控制骨架时先点 **解锁身材（Unlock Shape）** 再拨，应用时控制骨架按新体形原地重新生成，控制器上原有的动画先烘到 DAZ 骨骼、重新生成后再转回控制器。之后从 Blender 发回 DAZ（一键发送或导出）时，身材与 DAZ 那边不同就另附一个身材预设（DAZ 内容库里在人物的 Shapes 下，可以单独双击载入），DAZ 先载入身材再载入姿势，DAZ 自己的公式移动关节。实测（Genesis 9 带短裤、上衣，全部 117 个身材滑块，Blender 5.2、5.3，5 组随机身材）：应用后静止骨骼与 DAZ 整个发送的差不到 0.00003 cm，摆姿势后顶点 0.0025 cm 内；应用用时约 4 秒（带 Rigify 约 9 秒）；发回 DAZ 后身材滑块值完全相同，顶点 0.0072 cm 内，双击两个预设与 `Load from Blender` 结果相同。
  - 已知限制：控制骨架上的 IK 动画转回后成了 FK 关键帧；控制骨架和 DAZ 骨骼原来的动作（另存为 “… before shape”）带假用户保留；用户自己在控制骨架上加的骨骼和约束重新生成后不在了；身材预设的文件名每个人物固定，每次发送覆盖上一次的；应用过身材、DAZ 那边还没有这个身材时，从 DAZ 只发姿势或补发滑块会被拒绝、追加的衣服单独导入，提示身材是在 Blender 里应用的（先从 Blender 发回一次，或从 DAZ 整个发送人物）；应用过身材的人物烘 HD 细节没有实测。
- 修正：人物带 Base Anime 这类角色（形变同时读眼睛的静止转角和身材）并勾了身材组发送时，之后补发姿势控制组会被误拒，提示人物已改过；现在能补发。
- `Load from Blender` 不再为单精度误差报“超出限位”：Blender 算出的值超出 DAZ 限位不到 0.01（cm 或度）时（如 Genesis 9 锁定在 0 的面部骨骼平移上 0.0007 cm 的误差），按双击载入的方式留在限位上，不解锁写入，也不提示。

## Ferry 0.3.0

第一个公开版本，包含下面 0.2.0 的全部内容，另有这些改动：

- 追加衣服和头发时，人物转过 Ferry 的 Rigify 控制骨架也能挂上，跟着控制器动；衣服自带的骨骼（裙摆、飘带）只跟着 DAZ 骨骼，没有控制器，导入时提示。人物的网格改由别的工具做的 Rigify 骨架变形时不挂，提示原因。
- 只发姿势和动画：人物已在 Blender 里时，DAZ 端 `File > Send To > Send Pose to Blender`（或对话框里勾 “Pose and animation only”）只发姿势、滑块值、位置和动画，不带网格；Blender 认出场景里的那个人物，把姿势摆到它的骨骼、衣服骨骼和 Rigify 控制器上，动画写进新动作（原动作保留）。认不出（没有、体形改过）时什么都不改，提示先整个发送。
- 补发滑块组：人物导入时没勾的姿势控制组，事后在 DAZ 发送对话框里只勾这几组，再勾 “Add the ticked pose controls to the figure already in Blender”，Blender 把它们加到场景里那个人物和挂着的衣服上（形态键、滑块、驱动、辅助骨骼），已有的滑块保留用户拨的值，不重复导入人物。整个发送时这几组的滑块须为 0，否则拒绝并说明；Geograft、外壳和发束不在补发范围内。
- Blender 导入更快：读交换包时整块校验，建网格和形态键用 float32 缓冲，大数组改存二进制；Genesis 9（398 个滑块）读包 1.45 → 约 0.46 秒、导入 2.41 → 约 1.2 秒，导入结果逐位不变。
- 交换包变小：顶点、面、UV、权重和形变增量存进每个物体的二进制文件（`objects/<id>.bin`）；Genesis 9（398 个滑块）的交换数据 51.4 → 15.5 MB（DAZ 生成的贴图另算，不变）。
- DAZ 导出更快：让贴合物体生成跟随形变时一次设好所有形变、只等 DAZ 处理一轮，读蒙皮权重和形变也更快；Genesis 9（398 个滑块）导出 21.0 → 约 6.5 秒（同一会话再导出 19.2 → 约 3.1 秒），导出内容不变。
- 交换包格式升到 0.11（只发姿势的包、补发滑块组的包、二进制数组文件）；0.2.0 读不了新包，两端请用同一个发布包安装。
- 文档：下载后先解除锁定再解压；DAZ 插件没有代码签名，Windows 11 的 Smart App Control 开着时会被拦下（一键互传不能用，从内容库运行脚本照常）。仓库加了问题报告表单、`SECURITY.md`（私下报告安全问题）和 `CONTRIBUTING.md`。

## Ferry 0.2.0（没有公开发布）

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

## DazBlenderMCP 0.2.0（未发布）

第一个公开发布的版本。之前的 0.1.0 只在开发机上装过，没有发布。

### 内容

- 一个程序登记成两个 MCP 服务器：`daz` 和 `blender`。只用 Python 标准库，不装依赖；支持 MCP 协议 2025-11-25 和 2026-07-28 两代。
- 和 DAZ Studio、Blender 之间走本机信箱（`%USERPROFILE%\.dazblendermcp\mailbox`），不用 DazScriptServer，也没有所有 DAZ 实例共用的 API 令牌。
- DAZ Studio 6.26 起：本项目自己的插件 `dsp_DazBlenderMCP.dll`，DAZ 一开就听候调用；有弹窗、忙碌光标或正在渲染时先不接。
- Blender 5.2 起：扩展 `dazblender_mcp`，也能不开窗口运行（`blender -b --command dbmcp`）。
- DAZ 端 22 个工具、Blender 端 23 个，每个工具做什么见 README 的“AI 助手的工具”一节：
  - 读场景和节点（物体）、截视口、改属性、打关键帧、加相机和灯光、让相机对准、渲染；
  - DAZ 搜内容库、载入素材；Blender 批量改名、材质、场景检查；
  - 环境和世界（HDRI）、导出文件、保存场景、删除；
  - 经 DazBlenderBridge 在两边之间送人物、形变、姿势和动画、置换贴图、衣服；`send_to_blender`、`send_to_daz` 一次调用做完导出和导入。
- 超过约 50 秒的调用（比如长渲染）先返回一个任务，用 `wait_for_job` 取结果；Codex、dsh 这些每次调用只等 60 秒的客户端也不会超时。
- 会改场景的调用都能一步撤销。覆盖文件和删除分两步：先预览，再带一次性令牌确认；Claude Code 每次都会问你。
- 执行任意 DAZ Script 或 Blender Python 的工具默认关，要你在 DAZ 或 Blender 里自己打开，只管本次运行。
- 发布包：`install.cmd` 装服务器，登记到 Claude Code、Codex、Cursor（Grok Build）和 dsh（dsh 按需载入工具说明），给 Blender 装扩展，把插件复制进 DAZ（弹一次 UAC）；`uninstall.cmd` 全部撤掉。

### 已知问题

- 只支持 Windows。
- Blender 5.2.5、5.3.0 里撤销删除可能崩溃（重新打开过的文件，Blender 的缺陷 #167406）。删之前先保存。
- 撤销 `load_from_blender` 后，载入的形变留在人物上（值回到 0），适配好的衣服留在场景里。
- `export_to_blender` 可能在穿着的衣物上留下值为 0 的自动跟随形变。
- DAZ Studio 更新后插件可能要重编，见《安装与使用》1.8 节。
- DAZ 插件没有数字签名，开着 Windows“智能应用控制”时可能载入不了（没有实测）。
