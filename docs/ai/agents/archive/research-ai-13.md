# 调研第二部分第十三节：没核实的

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

- DS6 内部测试版 32300、33617 的日期和变更条目的确切归属；33617 的脚本 API 新增是否需要新 SDK。
- DS6 上 `captureImage()` 返回空图（Filament 视口）的说法；daz-script-server 异步任务能否嵌进正在运行的同步脚本（只是读代码的推断）。
- Claude Code 怎么把图片计入 `MAX_MCP_OUTPUT_TOKENS`；Codex 当前模型的默认截断长度；Cursor 的大小限制。
- blender.org Lab 页面原文（抓取返回 403）。
- dcc-mcp-blender、seehiong 是否查 Origin；ahujasid 的 safe mode 是否覆盖插件的 socket。
- DS6 上再次启动 `DAZStudio.exe` 带 `.dsa` 是否转给正在运行的实例；`DzProcess`、`DzHttpHelper` 在 DS6 上的实际表现。
- 27900 版 SDK 编的插件能否在本机 30901 版 DAZ 上加载。
- zeromcp 等零依赖实现是否支持 2026-07-28。
- Cursor 官方文档里的配置位置。
- Blender 窗口最小化时 `screenshot_area` 和 `Window.screenshot()` 是否返回黑图；`gpu.init()` 能否让 `-b` 下的离屏截图可用。
- [blender #167012](https://projects.blender.org/blender/blender/issues/167012)（计时器里没有区域时设 `show_region_hud` 崩溃，5.2.3 和 5.3.0）是否修好。（2026-12-06 第十四节：11-27 只修进 main，没回移到 5.2、5.3 分支，5.2.5 和 5.3.0 仍会崩。）
- X 上的帖子只看了搜索摘要，没打开原帖。
- 给别的角色做的服装载入时的 Auto-Fit 对话框、缺文件对话框在 `load_content` 里的实际表现（第 4a 项没实测）；DAZ 有没有办法在载入前判断姿势、表情预设适用哪一代角色（现在只看 `/People/<角色>/` 文件夹名）。
