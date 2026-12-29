# 调研第二部分第二十二节：补充调研（2026-12-10 第十四轮，第 27–30 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了本轮做的事（用最新 Ferry 全面联测、支持 Claude 桌面版、按调研做简便化，Rust 重构排进规划单独做），要求先上 GitHub、X 等平台调研。四个只读代理并行：同类项目、协议和客户端、上游版本、X 和论坛。只看第二十一节（12-08）以后的变化。

**版本**

- Blender：没有比 5.2.5、5.3.1 更新的（GitHub 镜像标签 `v5.3.1` 12-07、`v5.2.5` 11-23）。里程碑写 5.2.6 计划 2026-12-15，没有 5.3.2 的里程碑。5.4：Beta 2027-02-03，发布 2027-05-11；之后 5.5 LTS（2027-11-09）。5.4 的 Python API 说明里唯一的破坏性改动是 `StringProperty(subtype='BYTE_STRING')` 要 bytes；计时器、`screenshot_area`、扩展清单、撤销都没改。
  main 仍带 Python 3.13.13。#167406 已关（12-03，PR !167508 只进 main，写明不回补），5.2 LTS 的维护任务 #161229 也没提它，5.2.6 预计不含。blender.org、download.blender.org、developer.blender.org 对代理回 403，用的是 projects.blender.org 的 API 和镜像。
- DAZ Studio：公开测试版仍是 6.26.2026.30901（帖子标题“Updated November 05, 2026”），正式版 6.26；更新记录最高仍是私有版 33617、32300，没有新条目；SDK 没变（最后要求重编的是 27200）。DAZ 自带的 Qt 是 6.10.3（9715 那次更新），所以插件继续用 6.10.3 编，不跟 Qt 最新的 6.12.1。
- Python 3.15.3（12-08）是最新稳定版，本机就是；Node 26 LTS 最新 26.15.0（12-07），本机 26.14.0；Visual Studio 2026 最新 18.13.0（12-08），本机 18.12.1；Rust 1.100.1，本机就是（`rustup check`）。
- Windows：智能应用控制 10 月的更新曾让开关变灰（KB5127648，10-28、11-10 的更新修好）；微软的说明仍是“未知、没签名的代码”被拦，不给单个程序例外，没说签名程序载入的 DLL 怎么算（没核实）。MSIX 的 AppData 和 HKCU 虚拟化没变。

**协议和客户端**

- MCP 规范：`2026-07-28` 之后没有新版本，下一版 2027-03-30，约 2027 年 1 月中软冻结；草案只多了 `ElicitResult` 等处的可选 `_meta`（#3469）。相关 SEP（2848、1913、3635 文件上传下载）都没接受。我们的文档漏了已定稿的 Skills 扩展 `io.modelcontextprotocol/skills`（SEP-2640）：服务器在 `server/discover` 里声明，实现 `skills/list`、`skills/get` 和 `skill://` 资源，每个文件带 SHA-256；Claude Code 2.1.331 起支持（终端和桌面版 Code 标签页，不含 `-p` 和桌面版聊天）。
- 确认：规范讨论 #3589 认为表单的 `accept` 只证明客户端发了、不证明人看过；Codex 在权限全自动（Full access）时自动接受 `properties` 为空的表单（`elicitation.rs`，#66715）；桌面版 Code 标签页仍自动拒绝表单（#105334）。“预览 + 一次性令牌”照旧，真正的关口是客户端在执行那次调用上的询问：Claude Code 的 `requiresUserInteraction`、Codex 的 `destructiveHint`（0.176.0 起审批默认又交给用户，撤回了 0.175 的 Guardian 默认，#66480）。
- Claude Code 2.1.341（`latest`，12-09）：修了电脑睡眠唤醒后本机 MCP 长调用超时、工具大时“Prompt is too long”（#102389）、图片从对话里丢失。`readOnlyHint` 的工具会和别的只读调用并行跑。Windows 桌面版 Code 标签页：一个 stdio 服务器 77 个工具只有 7 个到了模型（#114473），工具搜索开着仍全部预载（#111283）。
- Claude 桌面版（Windows）：
  - 官方文档只写 `%APPDATA%\Claude\claude_desktop_config.json`；社区说 MSIX 版在 `%LOCALAPPDATA%\Packages\Claude_<包号>\LocalCache\Roaming\Claude\`，“编辑配置”打开的是错的文件（#26073 仍开着）。
  - 本机实测（12-10）：正在用的配置在 `%LOCALAPPDATA%\Claude-Data\claude_pzs8sxrjxfjjc\claude_desktop_config.json`（22 KB，运行中的桌面版 21:58 刚写过；同目录的 `README.txt` 说这里存本 Windows 账户的设置和登录，卸载也不删）；`LocalCache\Roaming\Claude\` 里那份 10-28 以后没再改过；`%APPDATA%\Claude\` 不存在。所以三处都可能有，要找当前在用的那份。
  - `.mcpb`：桌面版只自带 Node，官方“强烈”建议 Node；`python` 类型用用户自己的 Python，`uv` 类型（清单 0.4）还是试验性的；目录已不收 MCPB，本机服务器改走插件。`.mcpb` 扩展会起两个服务器进程（一个给模型、一个给 MCP App），都用 2025-11-25，都不声明表单（#114333）。`${__dirname}` 解析出的路径 `py.exe` 看不到（#47977，是否修了没核实）。结论：写配置文件，不打 `.mcpb`。
- Codex 0.176.0（12-10）：stdio 探测失败时退回 `initialize`（#65734）；Windows 上 0.175 偶尔和只会 2026-07-28 的 stdio 服务器协商失败（-32022，#66803），本项目两代都实现，不受影响。Cursor 3.33 的“Always Run”也批准已在等的请求；Cursor CLI 在 Windows 上给 stdio 服务器的环境变量只有基本的一组加 `env` 块（没有 `PATHEXT`、`ComSpec`、`TMP`、`ProgramData`，有 `USERPROFILE`、`TEMP`）。dsh 12-05 以后没有新版本。

**同类项目**

- ahujasid/mcp-for-blender（PyPI 2.5.2）：付费生成（Meshy、Tripo、Hyper3D、World Labs）、Claude Code 插件、可改监听地址；修了坏脚本和恢复出厂设置后套接字还活着（#429、#437），安全模式拦文件载入算子的 `use_scripts`（#445），Blender 忙或连不上时说清楚。维护者说不做异步任务和取消（#430）。新问题：运行中换 Blender 实例（#460）、`read_homefile` 后同一脚本里的上下文失效（#463，5.3.1）、两边消息结尾符不一致服务器退出（#448）、插件指向没提交的轮子（#451）、11 个刷星的假仓库带窃密木马（#440）、要离线自带的道具库（#438）；PR #461 加游戏绑定的权重检查。最多评论的仍是安装和连接失败。
- Blender Lab MCP：09-29 以后没有提交；新问题有 macOS 上桌面版连接器装不上（#78）、智能应用控制拦 `uv.exe`（#75）、商店版 Blender 丢 stdout（#69）。dcc-mcp-blender（已迁到 dcc-mcp 组织，v0.2.30）：智能应用控制开着时 Windows 代码完整性拦它没签名的 `_core.pyd`（事件 3077、3089，#387）。
  rust-blender-mcp：v0.5.0 把 27 个工具并成 21 个，加 `batch`（最多 200 个调用、先检查、一步撤销、`dry_run`、`expected_revision`）；v0.5.5 每个工具可选 `instance`（进程号），列表超过约 100 KB 给 `next_offset`。djeada/blender-mcp-server 0.3.0：改被多个物体共用的灯光数据要 `shared_data` 写明 `update_all` 或 `make_single_user`，不认识的参数直接拒。
- DAZ：MictlanLabs/Daz3D-MCP v1.0.4（12-09）：`#id` 和路径找节点、重名标签报错并列出候选（和本项目一样）；渲染任务带心跳和 `abandoned`、可 `render_job_stop`，任务在跑时拒绝改场景的工具；本机记录用了哪些参数名；量 `tools/list` 成本的命令；安装时下载 DLL。bluemoonfoundry daz-mcp-server 0.11.0：186 个工具、默认只开 11 个；`daz_get_dialog`/`daz_respond_to_dialog` 加记住的自动关闭规则；
  每个工具分开报“等主线程”和“脚本执行”的耗时；渲染前按视锥剔除；`daz_sit_on` 加 dForce 垂挂。商业版 SceneAgent MCP Pro：120 个工具，没有脚本工具，每个操作分只读、可撤销、破坏性，破坏性的要确认，安装程序签了名。
- 别的 DCC：Unreal_mcp（PR #766，12-11）在编辑器两次调用之间重启过时，第一条回复说明并列出丢掉的没保存的改动；unity-mcp #1537：Codex 把项目 `.codex/config.toml` 和用户级的逐键合并，用户级是 stdio、项目级写了 `url` 时这个项目里所有对话都坏，状态检查却仍报“已配置”；#1511 日志涨到 116 GB。分发上 `.mcpb` 和 Claude Code 插件常见，失败都出在运行时依赖上（#451、Lab #78、rust #42），本项目只用标准库，避开了这类问题。

**X 和论坛**

- X：`site:x.com` 的搜索一条帖子都没有；只间接看到 Trendshift 记的一条 11-21 的帖子（mcp-for-blender-pro 三天约 1,077 星）。
- 用户最常说的：token 消耗（MindStudio 两小时用掉 Max 计划会话额度的约 60%，05-01）；模型说做完了其实没对，要截图核对（HN 12-03、11-20）；摆姿势慢且不稳定，坐姿的手臂不对、为挪一只手臂重写脚本（DAZ Director 帖 11-28/29）；DAZ 到 Blender 在 Blender 5 上断（官方桥不会更新，Diffeomorphic 要开发版；DAZ 论坛 12-03/04）；导入走样（G9 头发导进来是黑的、某个笑的表情不生效、形变不传到 geograft）；Blender 改的形状回到 DAZ 滑杆上（这是 Ferry 的方向）；
  安装和连接（DS6 插件在 DIM 里找不到、ahujasid #219 反复断连）；繁琐的场景活（内容库自然语言搜索、灯光、构图、HDRI 曝光、批量改名、场景诊断）。BlenderArtists 的版主 12-04 关了一个“Blender x Claude 工作流”帖，说论坛是给人做的作品的。
- 要联网下载的（本项目不做）：Mixamo 动画、文字生成 PBR 材质、天气光照数据、AI 生成模型和素材搜索、商店和 DIM 安装。

**对第 27–30 项的启示**

- 第 27 项（联测）：Ferry 当前 `a2dcc68`（格式 0.12，`PLUGIN_VERSION` 仍 0.3.0），0.3.0 之后 18 个提交，含旋转限制（`6aeb0bd`）、颜色和材质（`549bf72`）、相机（19.1）、灯光和环境（19.2）、Blender→DAZ 相机的格式部分（19.3，暂停）。工作区干净。
- 第 28 项（Claude 桌面版）：写配置文件、不打 `.mcpb`；找当前在用的那份配置（`Claude-Data`、`LocalCache`、`%APPDATA%` 三处）；桌面版聊天用 2025-11-25、没有表单，“预览 + 令牌”照用。
- 第 29 项（简便化）的候选：重启提示（Unreal_mcp）；服务器和两端插件版本不一致时在结果里提醒（ahujasid #448）；自检读代码完整性事件说出插件被拦（dcc-mcp #387）；Blender 改共用数据时说明或要求写明（djeada）；原始 Python 里重置文件后监听还在、上下文不失效（ahujasid #437、#463，Lab #33）；中止正在跑的渲染（ahujasid #430、MictlanLabs）；每个工具可选 `instance`（rust v0.5.5，代价是每个工具的参数都变长）；Skills 扩展（只 Claude Code）。
- 第 30 项（Rust）：同类项目里用了运行时依赖的都在分发上出过问题；Rust 编出的单个 exe 同样没签名，智能应用控制照样会拦（和 DAZ 插件一样，写进已知问题）。

**没核实的**：blender.org 的公告（403）；DAZ 论坛最新的帖子（页面不显示帖子）；#167012 是否回补；签名程序载入的没签名 DLL 是否被智能应用控制拦；桌面版 `claude_desktop_config.json` 里登记的服务器是否声明表单；Skills 在用 `initialize` 开始的连接上能否用；MSIX 包号在别的机器上是否相同。

**留给用户自己在 X 上搜的关键词**：`blender mcp`、`"blender connector" claude`、`claude code blender`、`"daz studio" mcp`、`daz3d claude`、`daz to blender diffeomorphic`、`"daz studio 6" blender`、`genesis 9 blender`。
