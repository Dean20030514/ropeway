# mcp 第 25 项：跟进 Ferry 0.3.0

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：跟进 Ferry 0.3.0（格式 0.11）：`update`（`pose`、`sliders`）和导入结果的 `updated`；之后跟进 Ferry 0.4.0 的相机、灯光和环境（`all_cameras`、`all_lights`、`set_camera`、`set_world`），`set_environment` 一并建色调映射节点。
- 规则（当时的 `protocol/SPEC.md`）：D11、B13、S18
- 验收记录：`daz-runs/item25-20261208-230235.json`、`item25-20261208-230514.json`、`item5a-20261209-083939.json`、`blender-runs/item5a-20261209-072228`

## 25. 跟进 Ferry 0.3.0（交换格式 0.11）

- 来由：“下一轮的候选”第一条；用户 2026-12-08 选了做。真实环境装的已是 Ferry 0.3.0（格式 0.11）。
- 必须跟：测试里写死的格式 0.10（`tests/daz_stub.js` 两处 `FORMAT_VERSION`、`tests/daz/check_item5c.py`、`tests/blender/accept_item5d.py`、`tests/test_daz_tools.py` 三处）改成跟 Bridge 的版本走；工具本身照旧不写死格式号。
- 新功能：
  - `export_to_blender`、`send_to_blender` 加一个 `update` 参数：`"pose"` 只送姿势、滑杆值、变换和动画（给了 `animation` 时），更新 Blender 里已有的同一人物；`"sliders"` 给已有人物加 `sliders` 指定的滑杆组（只写表情形变）。两者都要 Ferry 0.3.0 或更新，更旧的拒绝并提示。`"sliders"` 不给 `sliders`、或和 `animation` 一起给时拒绝（Ferry 也拒绝）。
  - 用一个枚举而不是照 Ferry 用 `poseOnly`、`slidersOnly` 两个布尔：两者互斥，一个参数说明更短，也给不出矛盾的组合。
  - `import_daz_package` 的结果报出 `updated`：更新了哪个人物、什么（姿势或滑杆）、骨骼和滑杆数、缺的骨骼和滑杆、搁置了哪些动作。人物不在或形状变了时 Ferry 什么都不改，原样报出并建议先整个送一次。
- 验收：
  - 本地测试：两种更新、旧版 Ferry 被拒、参数冲突被拒、导入结果的 `updated`；去掉版本检查时测试变红（负向对照）。
  - 实测（重编、重装插件后）：隔离 DAZ 里把 G9 整个送进 Blender（5.2.5、5.3.1 各一次）→ 在 DAZ 里改姿势 → `send_to_blender` 带 `update: "pose"` → Blender 里骨架姿势和 DAZ 一致、没有新网格、一步撤销复原；`"sliders"` 同样走一遍。用 Ferry 0.3.0（`99e3900` 或更新）重跑第 5a、5b、5c、5d、12 项验收。
  - SPEC（D11、B13、S18）同步，参数快照更新，预算按第 24 项定的新值。
- 进展（2026-12-08，代码部分完成，实测待重编、重装插件后跑）：
  - `export_to_blender` 加 `update`（`"pose"`、`"sliders"`），对应 Ferry 的 `poseOnly`、`slidersOnly`；`send_to_blender` 的 `export` 照 `export_to_blender` 的参数检查，不用另加。DAZ 脚本早于 0.3.0 时拒绝（`failed`，提示装 Ferry 0.3.0 或更新）；`"sliders"` 不给 `sliders`、或带 `animation` 时拒绝；另外 `hd`、`simulation` 和 `update` 一起给时也拒绝（更新包不带几何，Ferry 会悄悄忽略它们）。更新包不列 `without_figure`，默认文件夹名带 `-pose`/`-sliders`，`next` 说明是更新 Blender 里已有的同一人物。
  - `import_daz_package` 的结果对更新包加 `update` 和 `updated`（每个被更新的人物：包里的 id 和 Ferry 报告的内容，文字截断、列表最多 50 项、最多三层）；缺的骨骼、滑杆和搁置的动作在 Ferry 的警告里，照旧进 `warnings`。更新包导入失败时，若不是 Ferry 改动前的检查（`ImportError_`）报的错，错误里说人物可能已部分改动，不再说“没有改动”。
  - 测试里写死的格式号：`daz_stub.js` 改成模拟 Ferry 0.3.0（格式 0.11），`test_daz_tools.py` 跟着改；`check_item5c.py`、`accept_item5d.py` 改为从所用的 Bridge 读格式号。Bridge 的工作区正在改格式 0.12（未提交，另一个会话），实测用已提交的 Bridge。
  - 本地测试：`test_export_to_blender_update`（两种更新、各项拒绝、旧版 Ferry），负向对照：去掉版本检查、`sliders` 检查、几何检查、`poseOnly` 传递或 `without_figure` 跳过，测试都变红；`test_update_report`（`updated`、`updates`）。
  - 参数快照更新；尺寸 DAZ `tools/list` 19,607、模型读到 16,157，Blender 22,264、18,681，都在第 24 项定的预算内。
- 实测（2026-12-08，`tests/daz/accept_item25.py`，插件 `114bb79f`，Bridge `758cf5e` 的 `git archive`）：Blender 5.3.1 和 5.2.5 各 35 项全过（`work/daz-runs/item25-20261208-230235.json`、`item25-20261208-230514.json`）。整个送一次 → 摆姿势后带 `update: "pose"` 送（约 1.6 秒）：骨架姿势和 DAZ 一致、没有新物体、一步撤销复原，`import_daz_package` 再导一次同样；整个送一次摆好姿势的人物，骨骼和骨架变换与更新的那个一致；`update: "sliders"` 加一组表情滑杆（约 4 秒）：同样的物体、骨架多了滑杆、网格多了形态键，一步撤销复原。
  - 前两次没跑通是检查脚本的问题，不是工具的：读骨骼姿势的结果超过 `run_blender_python` 的 20,000 字符上限（改成写进文件）；每次 `run_blender_python` 本身也是一步撤销，导入后读了两三次再“撤销一步”只撤掉了一次读（改成连读的几步一起撤）。第 12 项的检查是导入后马上撤销，所以没碰到。
  - 用 Ferry 0.3.0 重跑（2026-12-08，Bridge `758cf5e` 的 `git archive`，插件 `114bb79f`，Blender 5.2.5、5.3.1）：第 5a、5b、5c、5d、12 项全过。DAZ 端 `work/daz-runs/item5a-20261208-234453.json`、`item5b-20261208-234949.json`、`item5c-20261208-235105.json`、`item5d-20261208-235301.json`、`item12-20261208-235349.json`；
    Blender 端 `work/blender-runs/item5a-20261208-234842`（31 项）、`item5b-20261208-234906`（47）、`item5c-20261208-235155`（31）、`item5d-20261208-235234`（31）。第 25 项完成。
  - 待跟进（Ferry 本地提交 `6aeb0bd`，第 17.3 项，格式仍 0.12，2026-12-08 由它的会话告知）：骨骼带 `rotation_limits`，Blender 导入时给有限制的骨骼加 “DBB Limits” 旋转限制约束（默认开）。改用这一版 Ferry 实测时，在 Blender 里摆出超出 DAZ 限制的姿势会被夹住，`export_to_daz` 写回的是夹住后的值；有验收故意摆过界并和关掉限制的 DAZ 比较时，导入后调 `importer.set_limits(arm, False)`。限制以内的姿势不变。现在实测用的 `758cf5e`（0.3.0）没有这项。
  - 已核对、不用改（Ferry 本地提交 `549bf72`，第 18.2 项，格式仍 0.12，2026-12-09 由它的会话告知）：8 位颜色按 gamma 2.2 转线性（暗部最多差约 0.005）；导入人物时 `report["scene"]` 也带 `eevee_use_raytracing`；材质的高光层权重小于 1 时多一个 Principled BSDF（标签 “Specular lobe”）。本项目：`import_daz_package` 原样转出 `scene_changes`，5a 验收已按 `eevee_use_raytracing` 的前后值核对；
    没有验收核对 Ferry 导出的颜色值；4b、9a、22 读写的是本项目自己建的材质；`set_material` 只认接在输出 Surface 上的 Principled BSDF，混了高光层的 Ferry 材质按“自带节点”处理（只指定、不改），符合规则 B10。改用这一版 Ferry 重跑 5a–5d、12、19、24 时照常比对即可。
  - 待跟进（Ferry 本地提交 `d46cccb`，第 19.1 项，插件 0.4.0、格式仍 0.12，2026-12-09 由它的会话告知；读了它的 `cameras.py` 核实）：DAZ 相机进交换包。`exportPackage` 会带上选中的相机（只选相机也能导出），结果多 `cameras`；`import_package` 多一个参数 `set_camera`（默认开），会把包里的活动相机设为场景相机，并改 `render.resolution_x/y`、`pixel_aspect_x/y`，写进 `report["scene"]`；结果多 `cameras`。装着的 Ferry 0.3.0 没有这些，现在不受影响。用上 0.4.0 后本项目：
    - 缺口：`bridge.py` 的 `SCENE_SETTINGS` 没有 `scene.camera` 和这四项分辨率设置，导入在设好相机之后失败时，新相机被删掉、场景相机变空、分辨率不还原，违背规则 B13“改过的场景设置放回去”。修法：把这五项加进 `SCENE_SETTINGS`（对 0.3.0 也无害），加单元测试。
    - 信息不全：`import_daz_package` 结果里相机那一行的 `package_id` 为空（相机在 `report["cameras"]`，不在 `report["objects"]`）；`export_to_blender` 的结果不列相机；“没有可导出的”提示没提相机；`set_camera` 没开放（旧版 Ferry 不认这个参数，要按版本判断）。5a 验收的 `scene_changes` 只允许两项，导出的包含相机时会误判，目前的包不含相机。
    - 规划外，用户在对话里决定“现在就补”（2026-12-09），四处都做了：`SCENE_SETTINGS` 加场景相机和四项分辨率设置；相机行带包里的编号；`import_daz_package`（和 `send_to_blender` 的 `import`）加 `set_camera`，默认开，只交给认这个参数的导入器（按 `import_package` 的参数表判断，旧版不送）；`export_to_blender` 的结果在有相机时列出 `cameras`（id、标签、是否有动画，最多 50 个），没有可导出的提示提到相机。规格 D11、B13 和更新日志同步。
    - 工具说明因此超出第 24 项定的预算（DAZ `tools/list` 19,740/19,700；Blender 22,405/22,300，模型读到的 18,822/18,700）。用户选“调高预算”（2026-12-09）：DAZ 19,750，Blender 22,420、模型读到的 18,830，别的工具说明不动。
    - 本地测试：`test_importer_options`、`test_camera_rows`、`test_import_undo` 加断言，`test_export_to_blender` 加相机和提示文字；五处负向对照（去掉旧版判断、相机编号、还原清单、结果里的相机、提示文字）都变红。`tools/check.py` 三个 Python 各 186 项通过。
    - 实测（5a 验收加了“相机”一组：用 `--bridge` 那份 Ferry 自己的 `dbb_format` 写一个只含两台相机的包）：用 Ferry `9d8794b`（`git archive` 导出到 `work\bridge-9d8794b`）跑，相机这组在 Blender 5.2.5、5.3.1 上 6 项都过，负向对照（把还原清单换回旧的）确实留下了改过的分辨率（`work/blender-runs/item5a-20261209-045556`）。
      同一次另有 6 项失败，都因为 5a 用的 DAZ 包是 12-08 用 Ferry 0.3.0 导出的格式 0.11，新 Ferry 只读 0.12，和这次改动无关。用 Ferry 0.3.0（`work\bridge-758cf5e`）重跑整套：31 项全过，相机组跳过，说明旧版收不到 `set_camera`（`item5a-20261209-045640`）。
    - 没做：没有用 0.4.0 重新导出 5a 的 DAZ 包、跑完整的 5a（灯光跟进时补上，见下）；DAZ 导出的相机包没有再导进 Blender（Blender 端用 Ferry 自己造的相机包验过）。真实环境装着的服务器、插件和扩展都还是这些改动之前的构建，装上 Ferry 0.4.0 之前没有影响。
    - `all_cameras`（Ferry `f9856ed` 给 `exportPackage` 加的 `allCameras`，同日它的会话告知）：用户决定“现在就加”（2026-12-09）。`export_to_blender` 加 `all_cameras`（默认 false）：场景里的相机全部并进去，不给节点、不选也行（默认文件夹名退回 `Cameras`）；和 `update` 一起给时拒绝（Ferry 会悄悄忽略）；DAZ 脚本没有 `sceneCameras` 时拒绝（`failed`，提示装 Ferry 0.4.0）。
      按功能探测而不按版本号：Ferry `9d8794b` 的 DAZ 脚本 `PLUGIN_VERSION` 仍是 0.3.0。规格 D11、更新日志同步。DAZ 端长度又超 76 个字符（19,826/19,750，模型读到的 16,376/16,300），用户选“再调高预算”：19,830、16,380。
    - 本地测试：新测试 `test_export_to_blender_all_cameras`，`test_export_to_blender_update` 加一条拒绝；五处负向对照（旧版判断、`allCameras` 传递、更新时拒绝、不选也能导、默认文件夹名）都变红。`tools/check.py` 三个 Python 各 187 项通过。
    - 实测（DAZ 端 5a 验收加 `cameras` 运行，实例 `McItem5aCams`，不载入内容，`--bridge work\bridge-9d8794b --repo-scripts`，装着的插件 `82AA0238` 与 `build` 相同）：17 项全过（`work/daz-runs/item5a-20261209-051049.json`）。用 `create_node` 建两台相机、不选，`all_cameras` 导出两台，结果、清单和 Ferry 的校验器（`--strict`）都对，场景和撤销记录没变；只给一台相机时只导这一台；两种拒绝都不写文件；默认文件夹 `Cameras-<时间>` 在文档文件夹里，测完删掉；实例文件夹和注册表项已清理。
    - 灯光和环境（Ferry `32484a5`，它的规划 19.2，2026-12-09 它的会话告知，在它本地未推送）：用户决定“现在就跟进”（2026-12-09）。核对它的提交时记下的影响（跟进前）：
      - Blender 端 `import_package` 加了 `set_world=True`（默认开）。除更新包外，它导出的每个包都带 Iray 环境和色调映射，所以装上 0.4.0 后 `import_daz_package` 每次导入都会把场景的世界换成新建的“Daz Environment”，并改 `view_settings.exposure`；工具没有关掉它的选项。
      - 导入失败时（按代码推断；跟进后实测的负向对照证实）：`Snapshot.restore` 删掉新建的世界后场景的 `world` 是空的，原来的世界不在 `SCENE_SETTINGS` 里，不会放回，曝光也不恢复。
      - 我们回报后 Ferry 修了一处（`dbdaea3`，同日）：换掉的世界没有别的使用者时，Blender 5.2、5.3 保存再打开会丢掉它（它实测复现），现在给它加假用户；导入结果不变，`scene["world"]` 仍是 [原名, 新名]。跟进时，失败恢复除了放回场景的世界，还要撤掉这个假用户（`use_fake_user` 是世界自己的属性，`Snapshot` 现在不记）。
      - 导入结果：灯光对象出现在 `objects` 里（`type` 为 LIGHT），`package_id` 为空（它的 `lights` 结果给的是 `objects` 列表，不是 `object`），不会出错。
      - DAZ 端：`allLights`、`sceneLights()` 没开放，结果里的 `lights[]` 被忽略。只选中一盏灯调用 `export_to_blender` 时 Ferry 会把它当灯光导出，我们的结果里却既没有对象也没有灯光。
      - 它修了 19.1 的错误：灯光（DzLight 也是 DzCamera）以前会被 `allCameras` 当成相机。本项目 `all_cameras` 的实测场景里没有灯光，结论不变。
      - 自发光强度换了含义（按单位换算，它的配方版本 3）：本项目代码不计算发光，不用改。
    - 跟进：Blender 端 `SCENE_SETTINGS` 加 `("", "world")`、`("view_settings", "exposure")`，`Snapshot` 记下原来世界的 `use_fake_user`，失败时放回；`import_daz_package`（和 `send_to_blender` 的 `import`）加 `set_world`（默认 true，按签名探测，旧版不传）；灯光行带包内 id，双面灯的两盏都带。DAZ 端 `export_to_blender` 加 `all_lights`（默认 false；和 `update` 一起给时拒绝；
      DAZ 脚本没有 `sceneLights` 时 `failed`，提示装 Ferry 0.4.0），结果用 `lights` 列出（id、label），不给节点时默认文件夹叫 `Lights`（同时给 `all_cameras` 时仍叫 `Cameras`），“没东西可导”的提示加上灯光。规格 D11、B13 和更新日志同步。
    - 工具说明长度：DAZ 端 19,949（模型读到 16,499），Blender 端 22,535（18,952），各超预算约 120 字；用户选“再调高预算”（2026-12-09）：DAZ 19,950 / 16,500，Blender 22,540 / 18,960。
    - 本地测试：新测试 `test_export_to_blender_all_lights`、`test_camera_and_light_rows`（原 `test_camera_rows`），扩充 `test_importer_options`、`test_import_undo`、`test_export_to_blender_update`。11 处负向对照都变红；其中一处对照起初写错（往 `NEWER_OPTIONS` 加 `subdivision` 检验不出东西），改成从选项表拿掉 `set_world` 后变红。`tools/check.py` 三个 Python 各 188 项通过。
    - 实测，DAZ 端（`--bridge work\bridge-dbdaea3 --repo-scripts`，装着的插件 `82AA0238` 与 `build` 相同；cameras 轮加一盏点光，再测 `all_lights`）：main、missing 两轮全过，main 用 Ferry 0.12 导出了新的 Genesis 9 包（`work/daz-runs/20261209-071839-Item5a/pkg-mcp`）。cameras 轮第一次有一项失败：只放灯光的包里环境和色调映射都是 null。
      原因是新场景还没用 Iray 渲染过，没有 Environment Options 节点（规格 D10），这时 Ferry 导出 null、不给警告；是检查的前提写错了。改成先用 `set_environment` 建环境节点后重跑 27 项全过（`work/daz-runs/item5a-20261209-072148.json`）：`all_cameras` 不再把灯光当相机，`all_lights` 只导灯光，包里的环境和设的一致，校验器（`--strict`）、单给一盏灯、两种拒绝、默认文件夹 `Lights-<时间>` 都对。色调映射仍是 null，只记录。隔离实例的文件夹和注册表项都已清理。
    - 实测，Blender 端（上面的新包，`--bridge work\bridge-dbdaea3`，5.2.5 和 5.3.1）：55 项全过（`work/blender-runs/item5a-20261209-072228`）；相机那次没做的“用 0.4.0 导出的包跑完整 5a”由此补上。灯光组用 Ferry 的方块人加四盏测试灯、环境和色调映射：五个灯光对象带包内 id（含双面灯背面）；默认 `set_world` 换上“Daz Environment”，曝光 0 变 1.4265，原来的“World”带上假用户；一次撤销全部回去；`set_world` false 不动世界和曝光；植入在 `set_world` 之后的失败，世界、假用户、曝光都放回，没有留下灯光；负向对照（换回只含相机设置的旧表）场景失去世界。
    - Ferry `ede25bd`（同日它的会话告知，在它本地未推送）核对后本项目不用改代码。我们用到的接口没变：`import_package` 签名，`allLights`、`lights` 结果、`sceneLights`。逐条核对：
      - 我们回报的“没渲染过的场景导出环境和色调映射为 null、没有警告”：它保持这个行为，只改了注释。加警告会让新场景的每次一键发送都弹报告，所以不加。
      - SunSky 加可选的 `sun_disk_intensity`：本项目不读 SunSky。
      - 圆柱灯导入成发光的管状网格，仍列在它的 `lights` 结果里：我们的灯光行照样带包内 id；`get_object_details` 和场景概要只在类型为 LIGHT 时读灯光数据，不受影响。
      - 带形状的测光聚光灯改成面光；“Sun-Sky”世界改成两个天空纹理加混合节点：我们的 `set_world` 只改简单结构的世界，其他结构的世界保留原样（加假用户），给场景新建一个世界（规格 B15），不受影响。
      - 它建议 `set_environment` 顺便建 `DzTonemapperNode`，让导出带上色调映射。用户选“现在就加”（2026-12-09），已加，见下一条。DS6 SDK 的 DAZ Script 文档里没有这个类（`DzEnvironmentNode` 也没有，我们按 `typeof` 判断后使用），它在隔离实例里实测 `Scene.addNode(new DzTonemapperNode())` 可用。
    - `set_environment` 建色调映射节点（2026-12-09，用户选“现在就加”；规划外的小改动，起因是 Ferry `ede25bd` 的建议）：场景没有 Iray 的 Tonemapper Options 节点时，和环境节点在同一个撤销步骤里一并建好，用类的默认值；结果加 `tonemapper_created`；DAZ 的脚本里没有这个类时照样设置环境，并在 notes 里说明导出不带色调映射。工具说明改写后反而短了 3 个字符（DAZ 端 19,946，可见 16,496），预算不动。
      - 测试：`test_set_environment` 加新建、已有节点不重建、没有类时的说明，参数被拒时不建节点；负向对照（去掉建节点、已有节点照建、不查类、去掉说明、结果写死）各自变红。
      - 实测：`tests/daz/probe_tonemapper.dsa`（隔离实例 McTone，run `20261209-083859-Tone`）对比脚本新建的节点和新场景第一次 Iray 渲染时 DAZ 自己建的节点，13 个值完全相同（Burn Highlights 1、Crush Blacks 0、ISO 100、快门 128、光圈 8、Gamma 2.2 等），所以之后在 DAZ 里渲染观感不变。
        DAZ 界面的“新建色调映射节点”动作没测：它弹出起名对话框，`-noPrompt` 的 DAZ 随即自己退出（run `20261209-083821-Tone`，驱动照常清理，真实配置未变）。9b 复跑 43 项通过（run `item9b-20261209-083344`）：两个节点同一步建好，一次撤销都撤掉。5a 相机和灯光那一轮用 Ferry `ede25bd`（`--bridge work\bridge-ede25bd`）27 项通过（`item5a-20261209-083939`），包里的 `tone_mapping` 从 null（改动前 `item5a-20261209-072148`）变成完整的色调映射。

## Ferry 的来信（当时放在“下一轮的候选”一节里）

> 2026-12-08：下面这条（Ferry 0.3.0）用户选了做，起草为第 25 项；下面保留来信时的原文。

- DazBlenderBridge 的 `4b242d6`（它的第 14.2 项，2026-12-08 本地提交，那个会话来信说明）：交换格式 0.10 → 0.11（0.x 只认同一小版本：0.11 的读取方拒绝 0.10 的包，装着的 Ferry 0.2.0 也拒绝新包）；`exportPackage` 新增 `poseOnly`（只写姿势、滑杆值、节点变换和动画，不写网格；人物带 `Object.update_of`，结果的 `objects[]` 多 `update`）；Blender 的 `import_package` 对这种包只给场景里已有的同一人物摆姿势，结果的 `objects[]` 带 `updated`，人物不在或形状变了时抛 `importer.ImportError_`、什么都不改。
  - 必须跟的：测试里写死 0.10 的断言（如 `tests/daz/check_item5c.py`、`tests/daz_stub.js` 的 `FORMAT_VERSION`），下次用 Bridge 新提交实测前改；工具本身按 Bridge 自己的 `is_compatible` 和版本判断，不写死格式号。
  - 可选的新功能：`export_to_blender` 和 `send_to_blender` 加 `poseOnly`（只送姿势，Blender 里更新已有人物），`import_daz_package` 的结果报出 `updated`。
  - 同一会话又来信：`25cf64e`（它的第 14.3 项，格式仍 0.11）给 `exportPackage` 加 `slidersOnly`（给 Blender 里已有的人物追加滑杆组，只写表情形变；没有滑杆可加时拒绝），结果的 `objects[].update` 可为 `"sliders"`，更新类的 `vertices` 为 0；Blender 的结果 `update` 可为 `"sliders"`，`updated` 带新控制项、键、辅助骨骼等；人物不在、是旧版导入的、或公式读不到控制项时抛 `ImportError_`、什么都不改；完整导入会在网格上存 `dbb_formulas`。它确认 `PLUGIN_VERSION` 和 `attached_to` 没变。
    - 已核实（读它 `25cf64e` 的 `update.py`）：更新类的报告条目也带 `object`（已有人物的网格名），所以现在的 `import_daz_package` 遇到这种包不会出错，只是结果里“新物体”为 0、不报更新了什么；可选功能里一并加 `slidersOnly` 和报出 `updated`。
  - 第三封来信：`68de911`（它的第 15.3 项，格式仍 0.11，`PLUGIN_VERSION` 不变）把每个物体的大数组（`Mesh.vertices`、`faces`、`face_group_indices`、`face_materials`，`UVSet.coords`、`face_indices`，`Skin.weights`，`Morph.deltas`）挪进 `objects/<id>.bin`，`objects/<id>.json` 里这些字段换成 `{"offset", "count"}`；`read_package`/`read_object` 读出来的形状不变，`exportPackage`、`import_package` 的参数和结果不变。
    - 已查（2026-12-08）：工具代码不直接读物体文件；DAZ 端算包大小（`folderBytes`）数整个文件夹，`.bin` 已算在内。测试里只有 `tests/daz/check_item5a.py` 用 `len(rec["mesh"]["faces"])` 数面，在新包上会得 2，已改为认 `count`（用 Bridge 的 `write_package` 写的包验证，旧写法作负向对照）。其他直接读物体文件的测试只取 `vertex_count`、`label`、`type`、`morphs[].name/kind`、`cache`、`fitted_to`，不受影响。
  - 第四封来信（2026-12-08）：Bridge 推送前把全部 76 个提交的作者改成 GitHub noreply，提交号全变（内容树、文件、日期不变）；`05d54da` 把 `PLUGIN_VERSION` 升到 0.3.0，格式仍 0.11。0.3.0 是它第一个公开版本，GitHub 仓库名 ferry-3d。
    - 已做（2026-12-08）：本仓库文件里引用的 16 个 Bridge 旧提交号按它给的对照表换成新号（每对都核对过内容树相同、新号在它的 main 上、和本仓库的提交号不重名）；提交说明里的旧号不改。我们的版本检查是“≥ 0.2.0”，0.3.0 照样通过；提示语“Ferry 0.2.0 或更新”仍然成立。
    - 发布时要考虑：README 和《安装与使用》没说联动工具要到哪里装 Ferry。0.2.0 没有公开发布过，公开用户拿到的最早是 0.3.0（ferry-3d）。推送日（第 16 项）写发布说明时问用户要不要加上这条。
