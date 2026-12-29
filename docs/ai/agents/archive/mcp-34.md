# mcp 第 34 项：相机回 DAZ

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：相机回 DAZ（Ferry 19.3）：`export_to_daz` 加 `cameras`（只有相机时经 `plan_cameras`）；`load_from_blender` 加 `cameras`、`set_camera`，载入前记下不在撤销里的视口相机和渲染设置，失败时恢复、成功时在 `scene.before` 给出原值；DAZ 端按 Ferry ≥ 0.4.0 判断，不是按功能探测（交付时报告）（`cd7af55`）。
- 规则（当时的 `protocol/SPEC.md`）：B14、D12
- 验收记录：`daz-runs/item34-20261216-223037.json`、`item34-20261216-223158.json`

## 34. 相机回 DAZ

- 现状：Ferry `6bfb697`（它的 19.3）起，Blender 端 `plan_export(..., cameras=())`、只送相机的 `plan_cameras(...)`（不要 `content_dir`），DAZ 端 `loadPackage` 认 `cameras`、`camera` 两个选项，结果多 `cameras[]` 和 `scene`；视口相机和渲染尺寸不在撤销里。
- 做法：Blender `export_to_daz`（和 `send_to_daz`）加 `cameras`（相机物体名的列表）：有人物时经 `plan_export`，只有相机时经 `plan_cameras`，`camera_warnings` 并进 `warnings`。DAZ `load_from_blender`（和 `send_to_daz` 的 `import`）加 `cameras`（默认载入）和 `set_camera`（照 B13 的命名，传给载入器的 `camera`），结果带相机和 `scene`；只有相机的包不再报“没有可载入的”；时间轴快照算上有动画的相机；载入失败时视口相机和渲染尺寸是恢复还是只在说明里写明，开工时实测后定（写进 D12）。Ferry 没有这些接口时清楚地拒绝。
- 验收：Blender 扩展测试和 DAZ Node 测试，负向对照；规格 B14、D12、S18 同步；隔离实测：Blender 5.2.5、5.3.1 各送一次“人物加相机”和“只有相机”到隔离 DAZ，相机的焦距、位置、渲染尺寸在 Ferry 19.3 验收的容差内。
- 2026-12-16 加（调研第二十四节，随第 39–44 项确认）：Blender 改用 5.2.6；实测横幅、竖幅渲染尺寸各一次（DAZ 的 Frame Width 是横向还是竖向，资料互相矛盾）；载入前记下不在撤销里的 DAZ 状态（`renderType`、活动渲染器、活动视口的相机、图像尺寸、宽高比、是否锁定比例，照 daz-script-server PR #92），载入失败时恢复，成功时在结果里给出原值；相机开着“Use Local Dimensions”或用了“Point At”时在结果里说明。换算本身不对时报给 Ferry 的会话。
- 进展（2026-12-16）：完成。
  - 改动：Blender `export_to_daz` 加 `cameras`（相机物体名，最多 20 个，去重，不是相机的拒绝）。和 `shape_keys`/`pose`/`bake_detail` 一起时交给 `plan_export` 的 `cameras`；单独给时是第三种（只有相机）：经 `plan_cameras`，要 `folder`，只认 `animation`、`frame_start`、`frame_end`（`content_dir` 可给可不给，其他选项拒绝）；不和衣服一起。`content_dir` 因此从 schema 的必填里去掉，改由代码对人物和衣服要求。
    Ferry 的导出器没有 `plan_cameras` 或 `plan_export` 不收 `cameras` 时，规划前就报“要 Ferry 0.4.0”。`camera_warnings` 并进警告（排在最后，和 Ferry 自己的导出一样），结果加 `cameras` 行（包里的 id、名字、标签、是否动画）和总数。DAZ `load_from_blender` 加 `cameras`、`set_camera`（默认都开，交给载入器的 `cameras`、`camera`）：只有相机的包可以载入；有动画的相机也先记时间轴；
    `set_camera` 时载入前读视口相机、图像尺寸、宽高比、是否锁定比例、General Render 的 Constrain Proportions、渲染类型和活动渲染器，载入失败时按序恢复（恢复不了的写进报错），成功时结果的 `scene.before` 给出原值；相机行带 `local_dimensions`、`point_at`，各自也给一条警告；载入器结果里没有相机时警告“没载入”。规格 B14、D12；S18 是通用转发（`import` 原样交给 `load_from_blender`），不用改。
    预算 DAZ 20,550/17,100、Blender 23,820/20,240（实测 20,548/17,097、23,819/20,236，各 +304、+324）；parity 金样从 exe 重录（只差说明和参数）。
  - 和做法的出入（实现细节，交付时报告）：上面第 123 行写三项“都按功能探测（不按版本号）”。Blender 端照做；DAZ 端 Ferry 的 `dbb_import.js` 没有随 19.3 新增的导出函数可探测，交换格式也仍是 0.12（旧载入器读得进去、只是不载入相机），所以改按 `PLUGIN_VERSION` ≥ 0.4.0 判断，载入前拒绝；另加一道载入后的检查（包里有相机、结果里没有就警告），兜住版本号已是 0.4.0 但还没有 19.3 的开发版。
  - 测试：`test_daz_tools` 40 项（新 `test_load_from_blender_cameras`）、`test_blender_ext` 30 项（新 `test_export_cameras`）；`tools/check.py` 三个 Python 各 192 项全过。
    负向对照 28 处改动在绿的基线上全部变红（DAZ 16 处：只有相机报没有可载入、`cameras: false` 不起作用、不把两个选项交给载入器、不读状态、不恢复、恢复漏了渲染器/渲染类型/宽高比/Constrain Proportions/视口相机、没有版本拒绝、动画相机不记时间轴、不报 Point At、不报 Local Dimensions、没有 `before`、没有“没载入”警告；Blender 12 处：只有相机当成人物、不要 `folder`、衣服收相机、收别的选项、人物不要 `content_dir`、不查物体类型、不去重、不查 Ferry 接口、根本不问、人物不带相机、丢掉相机警告、结果不带相机）。
  - 实测（Ferry `e410500` 快照 `work/bridge-e410500`，安装的插件 ACE111A4 加 `-RepoScripts`）：`python -I tests/daz/accept_item34.py --bridge work/bridge-e410500 --blender 5.3|5.2 --repo-scripts`，5.3.1、5.2.6 各 47 项全过（`daz-runs/item34-20261216-223037.json`、`item34-20261216-223158.json`，各约 50 秒）。
    人物加 35 mm 相机、横幅 1920×1080 一次送回：姿势和相机都载入，视口换成这台相机，图像尺寸 1920×1080，`before` 和 DAZ 里读到的一致（新实例：视口“透视视图”、770×852、宽高比 385:426、两种锁定都开、渲染类型 2、NVIDIA Iray）；只有 85 mm 相机、竖幅 1080×1920 再送一次：包里没有资产，`before` 是上一次留下的。两台相机在 DAZ 里的位置、焦距、Frame Width 和包里的记录一致（偏差 0，Ferry 载入器回读的容差是 0.01 cm 和千分之一）；
    横幅、竖幅的 Frame Width 都和 Ferry 写的一致（Ferry 定的是“画面高”，它 19.3 用 Iray 对 Cycles 的渲染验过，这里没再渲染）。把第一个包的姿势改成找不到人物：Ferry 载入器照样载入并显示了相机、再报失败，本项目撤销并恢复，之后视口相机和全部渲染设置都和之前一样，报错里没有“恢复不了”的项。之后撤销一步：只有相机那次载入建的相机没了，图像尺寸留着（不在撤销里），视口换回另一台相机。
  - 顺带看到的（Ferry 的行为，没改）：`showCamera` 只设图像尺寸，宽高比还是原来的 385:426，两种锁定比例都留在关着的状态；渲染出来是设的尺寸（Ferry 19.3 实测），但之后用户在渲染设置里重新打开锁定比例时尺寸可能按旧比例变。结果的 `before` 写明了原来的值。
