# 调研第二部分第十一节：补充调研（2026-12-05 第四轮，第 3 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：两路并行，GitHub 和 projects.blender.org 源码（`gh api` 读文件，不克隆）、论坛和网页。X 只用网页搜索（`site:x.com blender mcp`、`blender mcp claude`、`"blender lab" mcp`），收录到几条帖子摘要，没打开 x.com；Reddit 没抓取；blender.org 各站点对抓取返回 403，相关说法来自搜索摘要或 Lab 仓库里的 RST 文档副本。

**同类 Blender MCP 的做法**（[Lab 官方 blender_mcp](https://projects.blender.org/lab/blender_mcp)、[ahujasid/mcp-for-blender](https://github.com/ahujasid/mcp-for-blender)（原 blender-mcp，为区别于官方改名）、[djeada/blender-mcp-server](https://github.com/djeada/blender-mcp-server)、[PatrykIti/blender-ai-mcp](https://github.com/PatrykIti/blender-ai-mcp)、[dcc-mcp-blender](https://github.com/dcc-mcp/dcc-mcp-blender)）

- 调度：都不在线程里碰 `bpy`。Lab 用一个 `persistent=True` 计时器轮询非阻塞 socket（忙时 0.05 s，空闲 5 s 后退到 1 s），后台模式用 `register_cli_command` 加阻塞循环；ahujasid 早先从网络线程注册计时器，回调被静默丢掉、Windows 上卡死（[68349a2](https://github.com/ahujasid/mcp-for-blender/commit/68349a2)），后改成队列加一个常驻计时器。djeada 的无头模式是“一条命令一个进程，读请求 JSON、写回执 JSON”，和本项目的信箱最接近。本项目：一个常驻计时器每 0.1 s 看收件箱，`blender -b --command dbmcp` 走阻塞循环（SPEC.md B1、B2）。
- 场景摘要和结果大小：Lab 列出整棵集合树、不封顶（1,670 个物体约 904 KB，[Lab #54](https://projects.blender.org/lab/blender_mcp/issues/54)），找不到物体时列出全部名字；ahujasid 只给前 10 个；djeada 有 `limit`/`offset`。
  ahujasid [#347](https://github.com/ahujasid/mcp-for-blender/issues/347) 统计 72 个 Claude Code 会话：日常结果都小，坏情况是脚本一次打印 580 个物体（12 万字符），客户端拒收、模型分块重跑，截断长结果后这类任务省 81%。本项目：摘要默认 200 个、最多 1000，详情里的列表各 50 个封顶，Python 的值和打印各 2 万字符封顶，找不到物体时最多列 10 个候选（B3、B5）。
- 截图：Lab 和本项目一样用 `screen.screenshot_area` 加 `temp_override`，取最大的 3D 视口，用 `imbuf` 缩小；它早期总拍 `areas[0]`，拍错编辑器（[Lab #6](https://projects.blender.org/lab/blender_mcp/issues/6)）。
  ahujasid 改用 `GPUOffScreen.draw_view3d`，因为窗口不在前台时 `screenshot_area` 会返回黑图（[#266](https://github.com/ahujasid/mcp-for-blender/issues/266)、[blender #98462](https://projects.blender.org/blender/blender/issues/98462)）；代价是 Cycles 渲染着色下离屏什么都不画，行序和色彩管理要自己处理。本项目先用 `screenshot_area`，全黑帧报错（B4）。
- 执行 Python：Lab 每次新命名空间、不预先导入 `bpy`（智能体常因此出错，[Lab #55](https://projects.blender.org/lab/blender_mcp/issues/55)），自带的 “WeakSandbox” 拦 `sys.exit`、`wm.quit_blender` 和恢复出厂设置，源码里自称不算沙盒；
  ahujasid 捕获 `BaseException`（含 `SystemExit`），并在 3D 视口的上下文覆盖下运行（[#429](https://github.com/ahujasid/mcp-for-blender/issues/429)：计时器里没有 `context.object`，依赖上下文的 `bpy.ops` 失败）。它的 AST 黑名单被绕过：把图像编辑器偏好设成 `/bin/sh` 再调 `image.external_edit`（[#447](https://github.com/ahujasid/mcp-for-blender/issues/447)，仍未关）。
  djeada 每次改动后 `ed.undo_push`（[#60](https://github.com/djeada/blender-mcp-server/issues/60)：不推撤销时一次撤销回滚了整个搭建）。本项目：默认关，开关在 Blender 侧栏、只管本次会话；每次新命名空间并预先给 `bpy`、`C`、`D`；捕获 `BaseException`；在 3D 视口覆盖下运行；每次调用后推一步撤销（B5）。
- 计时器里建数据而不推撤销，之后 Ctrl+Z 会崩（5.1.2–5.3.0，[blender #166983](https://projects.blender.org/blender/blender/issues/166983)，核心开发者关为“不保证能用”）。

**别人踩过的坑**

- 计时器回调抛异常会被注销，桥随之失效；非 persistent 的计时器在打开文件后被删（[djeada #6](https://github.com/djeada/blender-mcp-server/issues/6)）；`read_factory_settings`、`read_userpref` 会停用扩展（[ahujasid #437](https://github.com/ahujasid/mcp-for-blender/issues/437)）。
- 后台模式下计时器不触发（[ahujasid #251](https://github.com/ahujasid/mcp-for-blender/issues/251)）；启用了用户扩展的 `-b` 不退出（[Lab #72](https://projects.blender.org/lab/blender_mcp/issues/72)）。
- Lab 声明 `network` 权限并按 `online_access` 把关，关掉联网时静默失效（[Lab #45](https://projects.blender.org/lab/blender_mcp/issues/45)）；本项目只声明 `files`。
- 升级 Blender 5.2→5.3 后扩展静默不载入，症状只有超时（[ahujasid #431](https://github.com/ahujasid/mcp-for-blender/issues/431)）；本项目没有 presence 时几秒内返回清楚的错误（S11）。
- Flatpak 的私有 `/tmp`、WSL 和 Docker 的路径让服务器看不到 Blender 写的截图文件（[ahujasid #372](https://github.com/ahujasid/mcp-for-blender/issues/372)）；本项目的截图作为回执的附件写进信箱文件夹，不走系统临时目录；Blender 看不到信箱时整个通道都不通，服务器按 S11 报告没有正在监听的 Blender。
- Windows 智能应用控制拦 `uv.exe` 和未签名的 exe（Lab #65、#75）；本项目的服务器只用标准库。两个 Blender 在 Windows 上能同时绑 9876 端口（[Lab #63](https://projects.blender.org/lab/blender_mcp/issues/63)）；信箱靠独占标记认领、presence 区分实例。

**Blender 5.x API**：5.1 起 Python 3.13、有 `bpy.app.handlers.exit_pre`；5.2 LTS 加 `Window.screenshot()`（直接返回像素，不用文件）和 `imbuf` 的格式转换、质量参数、按缓冲区读像素；5.3 加只读的 `window_manager.undo_stack`。计时器、`screenshot_area`、`temp_override` 在 5.x 没有变化。本项目用 5.2 起都有的 `screenshot_area` 加 `imbuf`，`Window.screenshot()` 等黑图问题出现时再看。

**官方态度**：Lab 的 MCP 从 Lab 自己的扩展仓库发布，不在 extensions.blender.org；那里没有 MCP 扩展，也没找到专门针对 AI 的规则，审核会标出 `exec()`/`eval()` 和 `threading`。2026-05-01 Blender 把 Anthropic 的开发基金会员改成捐赠，并表示没有计划在 Blender 里集成生成式 AI（[blender.org](https://www.blender.org/news/upcoming-blender-development-fund-and-ai-policies/)）。
Lab [#4](https://projects.blender.org/lab/blender_mcp/issues/4)（一位做 3D 智能体的开发者）说 50 多个细工具浪费 token、常选错工具，改成“执行代码 + 每步截图 + 场景摘要”后更好，这支持本项目少而准的工具集。

**本项目实测发现（第 3 项，2026-12-05）**

- 渲染结束后 `RENDER_OT_render` 这个模态操作符要等下一次输入事件才退出，没人动鼠标时一直留在 `window.modal_operators` 里（5.2 和 5.3 都是）；只按模态操作符判忙会一直报忙，所以不算这类只盯任务的操作符（B2）。
- 带窗口的 Blender 退出时把 `quit.blend` 写进系统 `%TEMP%`（自动保存也在那里），测试进程会覆盖用户自己的“恢复上次会话”文件；测试驱动给每个 Blender 单独设 `TEMP`/`TMP`。
- 新的用户配置首次启动会弹 Quick Setup 欢迎窗，`screenshot_area` 拍的是窗口上实际画出的内容，弹窗也会拍进去。
- `ImBuf.planes` 只读；渲染窗口是临时 screen，带着它做 `temp_override` 会报错，要跳过 `screen.is_temporary` 的窗口；`-b` 下文件里仍有 screen，`screenshot_area` 的 poll 失败，要先查 `bpy.app.background`。
- 窗口在后台（`--no-window-focus`，被别的窗口挡着）时 `screenshot_area` 没出现黑图；最小化的情况没测。

**留给用户自己在 X 和 Reddit 上搜的关键词**：X 上 `blender mcp`、`"blender lab" mcp`、`mcp-for-blender`、`blender "claude code"`、`blender mcp screenshot`（网页搜索收录到的摘要：ahujasid 的改名公告、官方 Lab MCP 在 macOS 上配 Claude Code 的经验帖、提醒两个插件共用 9876 端口的配置指南、一条说模型写的 Blender Python 用错版本的帖子）；Reddit 的 r/blender、r/blenderhelp 里搜 `MCP`、`Claude`、`blender lab mcp`。
