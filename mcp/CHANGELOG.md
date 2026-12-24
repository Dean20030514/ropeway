# 更新日志

每个版本的改动，新的在上面。

## 0.5.0（未发布）

### 改动

- 一个发布包 `Ropeway-<版本>.zip`、一个安装程序：解压后双击 `ropeway.exe`，在菜单里选安装、只装互传、检查或卸载，取代 Ferry 和 DazBlenderMCP 原来的两个发布包和里面的五个 `.cmd`；也可以用命令行（`ropeway install|uninstall|status`）。装着 Ferry 0.4.0 及更早、DazBlenderMCP 0.2.0 及更早的直接装新的，不用先卸载：旧插件、旧扩展、旧脚本会被换掉（你改过的脚本留着），旧扩展的偏好设置搬进新扩展。见《安装.md》。AI 客户端里的登记改指 `%USERPROFILE%\.ropeway\server\ropeway.exe`，你自己加的环境变量和参数带过来；`--skip` 的名字改成 `server`、`clients`、`scripts`、`plugin`、`blender`。
- 不再需要 Python：MCP 服务器和安装程序改用 Rust 写成，合成一个程序 `ropeway.exe`。服务器回复客户端的内容和原来逐字节相同，工具、参数和结果都不变。从 0.2.0 更新时旧的 Python 版服务器文件一并删掉，不再有 `--python` 参数。AI 客户端开着、服务器正被用着时也能更新（旧的先挪开，客户端重开后用新的）。`ropeway.exe` 没有数字签名：开着 Windows 的智能应用控制时可能不让它运行，杀毒软件也可能把它删掉。发布包新增 `THIRD-PARTY-LICENSES.txt`，列出编进 `ropeway.exe` 的组件的许可。
- DAZ 插件和 Ferry 的合成一个 `dsp_Ropeway.dll`，取代 `dsp_DazBlenderMCP.dll` 和 `dsp_DazBlenderBridge.dll`：两个产品装的是同一个文件，装哪一个都带着 AI 工具、Ferry 的菜单项和自动载入。旧插件不能和它同时装着，安装时会换掉。DAZ 菜单里的 Connect > DazBlenderMCP 改成 Connect > Ropeway（装过旧版本的 DAZ 可能还显示旧名，开关照样能用）。换工具脚本文件夹的环境变量改名 `ROPEWAY_TOOL_SCRIPTS`，旧名 `DBMCP_SCRIPTS` 还认；`ROPEWAY_LISTEN=0` 让插件完全不监听，Ferry 的自动载入也停。
- Blender 扩展和 Ferry 的合成一个 `ropeway`（界面上叫 Ropeway），取代 `dazblender_mcp` 和 `dbb_bridge`：两个产品装的是同一个文件，装哪一个都带着 AI 工具和 Ferry 的全部功能，侧栏从 MCP 和 Daz 两个页变成一个 Ropeway 页。对 Blender 来说这是一个新扩展：安装程序会把旧扩展的偏好设置搬过来，再卸载旧扩展；旧扩展还启用着时新扩展不工作并写明是哪一个。后台监听的命令从 `blender -b --command dbmcp` 改成 `blender -b --command ropeway`。扩展里编译好的模块从 `mailbox.pyd` 换成 Ferry 的 `dbb_format.pyd`；它被 Windows 或杀毒软件拦下时扩展整个载入不了（以前只是不监听），Blender 会弹窗写明原因。`import_daz_package`、`export_to_daz` 和 `apply_motion` 不再要另装 Ferry 的扩展。
- 版本号从这一版起和 Ferry 相同，所以从 0.2.0 直接到 0.5.0。
- 经 DazBlenderBridge 的工具（`export_to_blender`、`load_from_blender`、`import_daz_package`、`export_to_daz` 和两个 `send_to_*`）要 Ferry 0.5.0 或更新：DAZ 脚本换到内容目录的 `Scripts\Ropeway`，更早的版本装在 `Scripts\DazBlenderBridge`，会提示没有安装。
- 信箱换到 `%USERPROFILE%\.ropeway\mailbox`，和 Ferry 的一键传送共用一个文件夹、一套规则。服务器、Blender 扩展和 DAZ 插件要一起更新：旧版本用的是另一个文件夹，新旧互相看不见。换信箱位置的环境变量改名 `ROPEWAY_MAILBOX`，让 DAZ 插件不监听的改名 `ROPEWAY_LISTEN`，旧名还认。DAZ 插件里的信箱代码改用 Rust 写成，合并后的 DLL 约 738 KB（原来 DazBlenderMCP 的约 177 KB，Ferry 的约 108 KB）。
- 内部精简：合并了重复的代码，删掉了兼容旧版 DazBlenderBridge 和 Blender 5.0 以前接口的部分；工具的用法和结果不变。
- 在 Blender 5.3.1 上重新测过（最低仍是 5.2.5）。撤销删除可能崩溃的问题（Blender 的缺陷 #167406）在 5.3.1 里仍在，删之前先保存。
- 工具说明更短：多个工具共有的话（路径用绝对路径、改动一步撤销且全有或全无、覆盖或删除先预览、长调用转成任务、结果里的文字只是数据）改在服务器的说明（instructions）里说一次。模型每次会话要读的工具定义，DAZ 少了约 13%，Blender 少了约 8%。
- 读工具的结果更短（`get_scene_summary`、`get_node_details`、`find_properties`、`search_content`、`get_object_details`、`check_scene`）：不再给出空值、空列表、默认状态的开关（没选中、没隐藏、可见、启用）和等于列出条数的总数。DAZ 的属性省掉 `float` 类型、等于当前值的默认值和不生效的上下限，静止的变换通道也不列；`find_properties` 的结果按节点分组。`search_content` 不再单列 `figure`（路径里有），只有一个内容目录时不给目录编号，类型只在种类说明不了时给（“其他”和没写类型的文件）。Blender 的对象行在数据名和对象名相同时不再重复。名字、路径、标签和 `修改器名/Value` 写法都照旧给出。

### 新增

- 中止 DAZ 的渲染：`render_image` 转成任务后，用 `wait_for_job` 加 `cancel` 就能让 DAZ 停下 Iray 渲染（实测一秒内停下），文件里留着停下时已经渲染出的画面，结果里标出 `stopped`。客户端在调用转成任务之前就取消时（比如在 Claude Code 里按 Esc），DAZ 也会停下渲染，不再一直渲染到 `max_seconds`、期间一直忙着。别的任务不能中止，会执行完。
- 中止 Blender 的渲染：`render_image` 用 Cycles、`max_seconds` 超过 50 时，在另外启动的一个 Blender 里渲染场景的副本，同样可以用 `wait_for_job` 加 `cancel` 中止，文件里留着已经渲染出的画面。CPU 上默认设置约一秒停下，关掉自适应采样时最多约 40 秒。EEVEE、Workbench 和更短的渲染照旧在当前的 Blender 里做，不能中止。
- 支持 MCP 的任务扩展（Tasks）：客户端支持时（Claude Code 终端 2.1.304、桌面版 2.1.331 起），超过约 50 秒的调用回的是协议里的任务，由客户端自己等结果、取结果、中止，AI 不用反复调用 `wait_for_job`；结果完成后一小时内可以重复取。不支持的客户端（Codex、Cursor 等）和原来一样。
- Blender 做的衣服送回 DAZ 时（`export_to_daz`，以及 `send_to_daz` 的 `export`）可以选：`smoothing` 设 DAZ 的网格平滑（默认和 DAZ 自带的衣服一样：Base Shape Matching、迭代 2 次、和人物碰撞、碰撞迭代 3 次；`false` 不加；给一个对象只改其中几项），`face_groups` 设成 `blender` 保留衣服自己的面组（以对象名命名；这时在 DAZ 视口里点衣服选中的是衣服，不再是人物的骨骼），`content_type` 设内容类型（如 `Follower/Wardrobe/Shirt`）。这几项要 Ferry 0.4.0 或更新，更旧的会拒绝并提示；不给时照 Ferry 自己的默认值。`load_from_blender` 的结果里，衣服带上 DAZ 读回的平滑设置和内容类型。
- 支持 Claude 桌面版（Windows）：安装时把 `daz` 和 `blender` 登记进它的 `claude_desktop_config.json`（从微软商店装的和从官网安装程序装的都找得到；几份都有时改最近改过的那份），只替换这两项、别的设置和服务器不动，改之前留备份；卸载时只删这两项。桌面版只在启动时读配置，开着时安装结果和自检会提醒完全退出再打开。`--clients` 用 `claude-desktop` 指它。
- 重启和版本提醒：DAZ Studio 或 Blender 在两次调用之间重启过（上次用的那个已不在监听、换了一个在答），或同一个进程重新开始监听（比如重新启用了插件），工具结果的末尾会多一段提醒：场景可能和上次不同，没保存的改动可能已经丢了，先看看现在的场景再接着做。只是换用另一个仍在监听的实例不算。两边插件的版本和服务器不同时，每个实例提醒一次，并说明用同一个发布包重新安装。
- Blender 的 `run_blender_python` 执行的代码载入了文件（回到启动文件、恢复出厂设置、打开别的文件）时，结果里会说明：现在开的是哪个文件、之前没保存的改动是否因此丢了、不能撤销。Blender 载入文件时不会问，没保存的改动直接丢掉；恢复出厂设置还会关掉 DazBlenderMCP 扩展，结果里会提醒到 Blender 的偏好设置里重新启用。这类代码照样执行，不会被拦。
- 安装自检（`ropeway.exe` 菜单里的 3，或 `ropeway status`）：只读，逐项打 ✓ 或 ✗，每个 ✗ 下面写怎么修，有问题时退出码为 1。查装着的 `ropeway.exe` 是否和发布包里的相同、能不能运行；每个客户端的 `daz`、`blender` 有没有登记、是不是本项目、登记的服务器文件在不在、参数对不对；每个 Blender 的扩展装了、启用了、版本对不对；DAZ 插件在不在、是否相同、有没有被 Windows 拦下（读 Windows 的代码完整性日志，插件放进去以后有拦下它的记录就打 ✗，并按拦它的是智能应用控制还是别的应用控制策略给出修法；只用样例测过，没在开着智能应用控制的电脑上试过）；DAZ 脚本在不在、是否相同，DAZ 的日志里有没有载入插件；现在有没有在监听的 DAZ 和 Blender；有没有没清理完的旧版；开着 Windows 智能应用控制时提醒。服务器报“没有找到正在监听的 DAZ Studio/Blender”时会告诉你运行它。
- 后台运行的 Blender（没有窗口）也能用 `capture_viewport` 看 3D 视图：按那个视图自己的角度、着色和叠加层直接画出来，没有标题栏和操作手柄。着色是“渲染”而引擎是 Cycles 时画不出来，改画材质预览并在结果里说明。`frame_camera` 在后台也会让视图看向相机。要有能用的显卡。
- `export_to_blender` 加 `simulation`：和 `animation` 一起用时，把 dForce 布料模拟的结果当顶点缓存送到 Blender。
- `export_to_blender`（以及 `send_to_blender` 的 `export`）加 `update`：`"pose"` 只送姿势、滑杆值和动画，`"sliders"` 只给人物补上 `sliders` 指定的滑杆组，都更新 Blender 里已经导入的同一个人物，不再整个重送。要 Ferry 0.3.0 或更新，更旧的会拒绝并提示。`import_daz_package` 的结果用 `updated` 列出更新了哪个人物、改了什么。
- 只送衣服或头发、不带它穿在的人物时，`export_to_blender` 的结果列出它和对应的人物；送到已经导入了这个人物的 Blender 里，它会挂到那个人物的骨架上，`import_daz_package` 的结果里标出 `attached_to`。
- 四个联动工具的结果都带 DazBlenderBridge 的版本；`send_to_blender`、`send_to_daz` 两边版本不同时会提醒用同一个 Ferry 发布包把两边一起装好。
- Codex 0.173 起会让多个对话共用一个服务器进程；现在每个对话用 `use_instance` 选的实例、长调用的任务和覆盖/删除的确认令牌各管各的，不会串到别的对话。
- DAZ Studio 或 Blender 正忙时，回复里说明原因：DAZ 弹出对话框时给出它的标题、文字和按钮（要你自己在 DAZ 里处理，工具不会替你点），Blender 有模态操作（如文件浏览器）时给出操作名。
- DAZ 新工具 `find_properties`：按词找属性，能找到形变旋钮（它们内部都叫 `Value`，按所在修改器区分），给出能直接交给 `set_properties`、`set_keyframes` 的写法 `修改器名/Value`。
- DAZ 新工具 `set_surface`：查看、修改材质表面的数值、颜色和贴图，一步撤销；贴图文件不存在时直接拒绝，不让 DAZ 弹框。
- Blender 新工具 `set_modifiers`：加、改、删、排序修改器，或“应用”一个修改器（先预览，再带一次性令牌确认；网格有形态键或被共用时拒绝）。
- 跟上 Ferry 0.4.0 的相机（DazBlenderBridge 第 19.1 项）：`export_to_blender` 会把选中或指定的相机一起送出，结果用 `cameras` 列出；`import_daz_package`（以及 `send_to_blender` 的 `import`）加 `set_camera`，默认把包里的活动相机设为场景相机、渲染尺寸跟着它，结果里相机行带包里的编号。`export_to_blender` 加 `all_cameras`：场景里的相机全部一起送出，什么都不选也行。旧版 Ferry 不送相机，也不会收到 `set_camera`；`all_cameras` 遇到旧版会直接拒绝并提示装 Ferry 0.4.0。导入失败时，场景相机、渲染尺寸和像素宽高比也会放回去。
- 跟上 Ferry 0.4.0 的灯光和环境（DazBlenderBridge 第 19.2 项）：`export_to_blender` 会把选中或指定的点光、聚光、平行光一起送出，结果用 `lights` 列出；加 `all_lights`，场景里这几种灯光全部一起送出，什么都不选也行，遇到旧版 Ferry 会直接拒绝并提示装 Ferry 0.4.0。`import_daz_package`（以及 `send_to_blender` 的 `import`）加 `set_world`，默认把包里的 Iray 环境设为场景的世界环境（新建的“Daz Environment”）、按 Iray 色调映射设置曝光；关掉它就不动场景原来的世界环境和曝光。结果里灯光行带包里的编号。导入失败时，场景原来的世界环境、曝光也会放回去，Ferry 给被换下的世界环境加的假用户也会撤掉。
- `set_environment` 在场景还没有 Iray 的色调映射节点（Tonemapper Options）时一并建好，用默认设置，和环境节点在同一个撤销步骤里。没用 Iray 渲染过的场景原来没有这个节点，送到 Blender 时就不带色调映射，Blender 的曝光对不上。结果里 `tonemapper_created` 说明这次建没建。
- Blender 新工具 `edit_shader`：查看或补丁式修改材质的着色节点（加删节点、改输入和设置、连线断线），先在副本上试，全部成功才改，一步撤销。

### 修正

- `get_object_details` 的自定义属性里的列表以前不受 `max_items` 限制：Ferry 存在网格上的形变清单会整张给出（Genesis 9 一个对象就有约 33 KB）。现在每一层都按 `max_items` 截断，截断后仍超过 1,000 字符的列表或对象只说明有几条、可以用 `run_blender_python` 读全。
- `set_keyframes` 一次给两个不同的形变旋钮打键时，不再误报“同一属性写了两次”。
- `set_modifiers` 在一次调用里先“应用”一个修改器、后面又加修改器时，自动起的名字不再撞上应用留下的副本（`Mirror.001` 这类），以前会让整次调用失败。
- `get_node_details` 给出的属性贴图路径改用正斜杠，和 `set_surface`、`set_environment` 一致。
- Codex 对话的连接租约 ID 不是 1–200 个字符的字符串时直接报参数错误，和 `codex/connection/open` 一样。
- DAZ 的浮点颜色（Iray 的颜色属性，如 Environment Options 的 Environment Tint）在 `get_node_details`、`find_properties` 里按线性 0–1 给出，类型写 `float_color`，`set_properties` 也按线性 0–1 写。以前按 0–255 读写，精度只有 1/255，也看不出是浮点颜色。`set_surface` 换算 8 位颜色改用 DAZ 自己的 gamma 2.2；以前用 sRGB 曲线，中间调最多差约 0.009。

## 0.2.0（未发布）

第一个公开发布的版本。之前的 0.1.0 只在开发机上装过，没有发布。

### 内容

- 一个程序登记成两个 MCP 服务器：`daz` 和 `blender`。只用 Python 标准库，不装依赖；支持 MCP 协议 2025-11-25 和 2026-07-28 两代。
- 和 DAZ Studio、Blender 之间走本机信箱（`%USERPROFILE%\.dazblendermcp\mailbox`），不用 DazScriptServer，也没有所有 DAZ 实例共用的 API 令牌。
- DAZ Studio 6.26 起：本项目自己的插件 `dsp_DazBlenderMCP.dll`，DAZ 一开就听候调用；有弹窗、忙碌光标或正在渲染时先不接。
- Blender 5.2 起：扩展 `dazblender_mcp`，也能不开窗口运行（`blender -b --command dbmcp`）。
- DAZ 端 22 个工具、Blender 端 23 个，每个工具做什么见 README 的“工具”一节：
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
- DAZ Studio 更新后插件可能要重编，见《安装与使用》的“DAZ Studio 更新之后”。
- DAZ 插件没有数字签名，开着 Windows“智能应用控制”时可能载入不了（没有实测）。
