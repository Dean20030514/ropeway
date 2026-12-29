# 调研第三部分第 7 节：一键发送（2026-12-05，第 7 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读，没有安装或运行任何第三方东西。标“未核实”的只有搜索摘要、没有一手证据。

别人怎么让另一个程序“马上导入”：

- **GoB（ZBrush↔Blender，[JoseConseco/GoB](https://github.com/JoseConseco/GoB)，GPL-3.0）**：不用网络。Blender 里一个 `bpy.app.timers` 定时器轮询 `GoZ_ObjectList.txt` 的修改时间，有新文件就导入；界面上一个开关打开“自动载入”，另一个按钮手动导入一次。扩展清单只声明 `files` 权限。
- **官方 DazToBlender**：DAZ 插件导出 FBX 后写一个批处理去启动 Blender 并跑导入脚本，是“启动并导入”，没有常驻监听（`DzBlenderAction.cpp`，只看了搜索命中）。
- **blender-mcp（[ahujasid/blender-mcp](https://github.com/ahujasid/blender-mcp)）**：后台线程开 socket，主线程用 `bpy.app.timers` 取队列执行；默认只绑 localhost，绑外网要用户在偏好里明确打开。读到的部分没看到令牌（未核实）。
- **DazScriptServer（[bluemoonfoundry/daz-script-server](https://github.com/bluemoonfoundry/daz-script-server)，v2.19.0，AGPL-3.0，第三方，不是 Daz 官方）**：DS 里的 HTTP 服务，`/execute` 跑 DAZ Script，`/status`、`/health` 不要令牌，其余要 `~/.daz3d/dazscriptserver_token.txt` 里的令牌（所有 DAZ 实例共用）；脚本出错也回 HTTP 200；有对话框时回 423 `MODAL_BLOCKED`，主线程忙回 503。固定一个端口，多个实例会抢。用户决定不用它（history.md“已答复”8）。

Blender 扩展的规矩（[扩展手册](https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/advanced/extensions/addons.rst)、[审核准则](https://projects.blender.org/blender/blender-developer-docs/raw/branch/main/docs/features/extensions/moderation/guidelines.md)）：

- 用网络要在清单 `[permissions]` 里声明 `network` 并检查 `bpy.app.online_access`；准则说“不应依赖外部服务器（localhost 可以）”，功能必须自包含。localhost 监听要不要开 `online_access`，文档没说（未核实）。
- 只写 `bpy.utils.extension_path_user` 之下（准则原话针对扩展自己的数据），不改 `sys.path`，不自带更新器，许可必须 GPL-3.0-or-later。
- 文件信箱不碰网络，这些问题都不存在，是本项选文件信箱的原因之一。

DAZ 端能用什么（DS 6.26 实测，`tests/daz/probe_timer.dsa`、`probe_resident.dsa`、`probe_paths.dsa`（已删，在 git 历史里））：

- `DzHttpHelper` 在 6.26 里存在（`doSynchronousRequest`、`setPort` 等）；有人用常驻 `.dsa` 加 `DzHttpHelper` 长轮询做 MCP（[ianscrivener/daz3d-dsa-mcp](https://github.com/ianscrivener/daz3d-dsa-mcp)，未核实能在 6.26 跑）。
- **纯 DAZ Script 没法常驻监听**：`DzTimer` 在脚本返回后就不再触发；脚本一直不返回、循环 `processEvents()` 可以（12 s 里最长卡 58 ms），但那样菜单脚本就一直占着。DAZ 端的自动载入因此要靠自己的 C++ 插件（用户裁决 2026-12-05），没有插件时由“Load from Blender”取走 Blender 发来的最新一份。
- `App.getTempPath()` 是这个 DAZ 实例自己的临时目录；系统临时目录要用 `new DzDir(App.getHomePath()).tempPath()`。`DzDir.rename` 在源不存在或目标已存在时失败，可以拿来做原子认领。

需求：2020 年的论坛帖说没有一键往返，只指向 GoB_DS 和 mcjTeleBlender（[帖](https://www.daz3d.com/forums/discussion/519546/creating-and-sending-morphs-from-blender-back-to-daz3d)）；Daz 员工说官方桥“不是 GoZ 那样的东西”（[帖](https://www.daz3d.com/forums/discussion/comment/8866171/)）；2025–26 年仍有形变往返的抱怨（只有搜索摘要）。DazToBlender 和 Diffeomorphic 的 issue 里搜 GoZ、round trip、live link 都没有结果。

X（Twitter）：按全局约定只用网页搜索。以下关键词**一条 X 结果都没有**，需要的话请自己在 X 上搜：
`site:x.com daz script server`、`site:x.com daz blender one click`、`site:x.com GoB blender zbrush bridge`、`site:x.com daz studio blender round trip morph`。
