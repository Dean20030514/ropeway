# 调研第三部分第 11 节：打包、安装和发布（2026-12-07，第 11 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读：GitHub 经 `gh`（另浅克隆过一个 wiki 到临时目录，看完删了）；blender.org、docs.blender.org、extensions.blender.org 对自动抓取返回 403，改读 projects.blender.org 上的源文件和 GitHub 镜像；X 只用网页搜索，没开浏览器；Reddit 不让自动访问。标“未核实”的只有搜索摘要。

DAZ 端怎么分发：

- DIM 包：zip 里 `Manifest.dsx`（`File TARGET=Application|Content`）加 `Supplement.dsx`（[清单](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/package_manifest/start)）。
  文件名必须符合 `^([A-Z][0-9A-Z]{0,6})(?=\d{8})(\d{8})(-(\d{2}))?_([0-9A-Za-z]+)\.zip$`，IM、DZ、DAZ、DAZ3D、TAFI 前缀归 Daz（[命名](https://docs.daz3d.com/public/software/install_manager/referenceguide/tech_articles/package_naming/start)）；
  第三方包改成这种名字、放进 `C:\Users\Public\Documents\DAZ 3D\InstallManager\Downloads` 后 DIM 才认（[论坛](https://www.daz3d.com/forums/discussion/comment/9522306/)）。Daz Central 已停，DIM 1.4.1.93（2026-01）有“DAZ Studio 2025(6)”标签，默认不勾。
- 官方桥（2024-11，没有 DS6 版）发 `IM000708xx` 的 DIM 包加一个 `DOUBLE_CLICK_ME_*.dsa`（把包拷进 DIM 下载目录）；菜单是 C++ `DzAction`，`getActionGroup()` 为 "Bridges"，`getDefaultMenuPath()` 为 `&File/Send To`（[DzBridgeAction.h](https://github.com/daz3d/DazBridgeUtils/blob/main/include/DzBridgeAction.h)）。
- DS6 第三方插件（DazScriptServer、[DY Megascans Bridge](https://www.renderhub.com/dayin/dy-megascans-bridge-for-daz-studio-6-26)）都是裸 DLL 或 zip，用户自己拷进 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`，卸载就是删掉；没找到每用户的插件目录，只能放 Program Files（要管理员权限）。DS 6.26 只载入用 SDK ≥ 6.26.2026.27900 编的插件（[daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)）。
- 纯脚本工具：Diffeomorphic 让用户把 `Scripts` 拷进任一内容目录，再跑 `setup_menus.dsa`（`DzActionMgr.addCustomAction` 加 `insertCustomAction`，存进配置里的 `customactions.dsx`、`menus.dsx`），DS6 可用（[#27](https://github.com/Diffeomorphic/import_daz/issues/27)）。
- 当前 DAZ：6.26 正式版 2026-11-10；私有通道最新 6.26.2026.33617（[更新记录](https://docs.daz3d.com/public/software/dazstudio/6/change_log)）。

Blender 端：

- 清单 1.0.0 不许空值；`tagline` 和每条权限说明不超过 64 个字符、以字母或数字结尾；`copyright` 写成“年份 名字”；`platforms` 只在带二进制时写（[schema](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/features/extensions/schema/1.0.0.md)）。命令：`blender --command extension build|validate|server-generate`。
- Install from Disk 装的扩展收不到更新；静态仓库（`server-generate` 生成 `index.json`，放 GitHub Pages 就行）在 Blender 里添加一次后能检查更新。卸载会删掉扩展目录和 `extensions/.user/<仓库>/<id>`。
- extensions.blender.org：只收 GPL-3.0-or-later，不许自动更新器，联网要看 `bpy.app.online_access`；条款要求扩展不依赖 Blender 以外的组件，依赖 DAZ 的桥可能被拒。
- 版本：5.3.0（2026-11-09）是当前版本，5.2.5 LTS（2026-11-23），5.2.6 预计 2026-12-15，5.4 预计 2027-05-11（[里程碑](https://projects.blender.org/api/v1/repos/blender/blender/milestones?state=open)）。

命名：

- Blender 商标政策不许产品名用“Blender”，“for Blender”描述用法可以（未核实）；BlenderKit 2026-06 为此改名 BlendKit（[BlenderNation](https://www.blendernation.com/2026/06/24/goodbye-blenderkit-hello-blendkit/)）。
- Daz 没有公开的品牌规范；DAZ、Genesis 像是注册商标（未核实）。先例：Diffeomorphic 的扩展名 "DAZ Importer"，StrandBridge、DazFace Pro、RealFace Rig。现名 DazBlenderBridge 两个商标都带，又像官方的“Daz to Blender Bridge”。
- 名字查重（2026-12-07）：Ferry、Tandem 在 Daz/Blender 圈里没有同名工具；Relay 是 Meta 的知名框架。

许可：

- SDK 是专有的，GPL 插件要和它链接、一起分发，需要 GPLv3 第 7 节的附加许可（[GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#GPLIncompatibleLibs)）；DazScriptServer 的 LICENSE 和 DazBlenderMCP 的 `LICENSE-EXCEPTION.txt` 都这么做。只有版权人能加，要在接受外部贡献之前。
- DLL 用了 Qt 头文件里的内联和模板代码，即使不带 Qt 的 DLL 也要显著声明 Qt 按 LGPL 使用并附许可文本（[Qt](https://www.qt.io/licensing/open-source-lgpl-obligations)）。

安装方面的抱怨（新到旧）：DS6 的 Scripts 工具栏看不到 Diffeomorphic 的“Setup Menus”，要从内容库运行（2026-06，#27）；DIM 装了桥 DS6 里却没有（插件要重编，[763981](https://www.daz3d.com/forums/discussion/763981/)）；“装了但 Send To 里没有”，要按 F3 在 Bridges 组里把动作拖进菜单（[768271](https://www.daz3d.com/forums/discussion/768271/)）；
OneDrive 重定向“文档”后导出出错（[DTB #204](https://github.com/daz3d/DazToBlender/issues/204)、[#221](https://github.com/daz3d/DazToBlender/issues/221)）；要手动安装说明（#203、#205）；Blender 里看不到插件（#167）；菜单安装因配置文件不存在失败（#118）。
另：DAZ 和 Blender 两端怎么各自升级（[Diffeomorphic 5.3 帖 p5](https://www.daz3d.com/forums/discussion/689606/diffeomorphic-add-ons-version-5-3-0-released/p5)，2026-12-03 至 05，答复是“删旧的、放新的”）。没找到抱怨要管理员权限的。

精简与打磨的需求（同日另一路调研，供以后挑选，不在第 11 项）：重复发送会丢掉 Blender 端的改动、加衣服要绕路（约 6 处；竞品 [Sync Studio](https://schlongborn.itch.io/sync-studio-for-daz-and-blender) 拿“增量添加、只拉形变”做卖点）；皮肤和色调不像 Iray（约 5 处，多是 G8.1 Uber 皮肤，[Diffeomorphic #129](https://github.com/Diffeomorphic/import_daz/issues/129)）；步骤多、选项多、默认值不对（约 6 处）；
两端升级、版本对不上（约 5 处）；相机和灯光不传（我们连静态的也不传）；G8.1 的 ARKit 名字层。关节限位、极端姿势的蒙皮差、ARKit 键不带 JCM、iFacialMocap 的 TCP 都没找到用户报告。

结论：做法按 `docs/ai/agents/history.md` 第 11 项和“已答复”第 15 条：对外名称 Ferry（内部 id 不变）；发布 zip 带 `install.cmd`/`uninstall.cmd`，一次装好、升好两端（DAZ 脚本进第一个内容目录，插件 DLL 进 `plugins`，本机每个 5.2+ 的 Blender 装扩展）；插件在 `&File/Send To` 下加两个菜单项；两端互相显示插件版本；只发 GitHub Releases；加 GPLv3 第 7 节链接例外。

X：`site:x.com` 搜“daz blender bridge install”“"daz studio 6" plugin install”“diffeomorphic install”“daz to blender”“genesis 9 blender rigify”“daz studio 6 blender”，没有 x.com 的结果。需要的话请自己在 X 上搜这几个词。
