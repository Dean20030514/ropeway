# 调研第二部分第十五节：补充调研（2026-12-06 第七轮，第 5 项定范围前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方法：两路并行，只读：跨软件传送和 DAZ→Blender 的现成做法与常见故障（`gh api`、GitHub issue、DAZ 论坛、BlenderArtists、Diffeomorphic 的 Bitbucket），版本和客户端的长调用处理（`gh api` 读标签和源码、官方文档、Cursor 论坛）；另读本机 DazBlenderBridge 的规划、`format/SPEC.md` 和它的导出导入入口。X 只用网页搜索（`site:x.com`），没有收录到内容；Reddit 跳过。

**现成做法**

- 没找到任何 MCP 或 AI 工具做 DAZ→Blender 传送（与第一节一致）。通用的多软件网关都让 AI 自己串“导出一步、导入一步”：Meshy DCC Core 一个网关按实例分发、有等待运行中请求的工具，事后读场景核对（[文档](https://docs.meshy.ai/en/webapp/plugins/meshy-dcc/introduction)）；DaleVoges/dcc-mcp-bridges 每个软件一个服务器，没有传送工具。
- 耗时长的操作都用任务句柄：dcc-mcp-core 立即回 `{job_id, status}`，再发进度、可取消（[#318](https://github.com/dcc-mcp/dcc-mcp-core/issues/318)）；Unity MCP 的 `import_model` 分 `import`、`status`、`cancel` 三种动作。
- 官方 Daz Bridge 和 Diffeomorphic 都是两步：前者 `DzBridgeAction` 非交互导出到文件夹，Blender 再导入（[DazBridgeUtils](https://github.com/daz3d/DazBridgeUtils)）；后者 `export_to_blender.dsa` 写 `.dbz`，再由 `daz.easy_import_daz` 读入。
- bluemoonfoundry/daz-mcp-server（DazScriptServer 上的）已有 `daz_export_fbx`、`daz_export_obj`，标成破坏性，只在高级档提供；12-02 加了 `daz_save_pose_preset`，并修了“Transfer Utility 后目标换了 elementID，要按标签重找”。官方 DazToBlender 10-01 后无提交；Blender Lab MCP 9-29 后无提交；ahujasid 的新提交与导出无关。

**常见故障（工具结果里该报出的）**

- 官方桥的 issue（[DazToBlender](https://github.com/daz3d/DazToBlender/issues)）：眼睛发黑 #231、形变出错或列表为空 #230 #225 #226、着色器不对 #228、姿势不准 #227 #219、G9 骨架错位 #206、发丝没绑定 #207、贴图丢失 #209、导出路径在不存在的 OneDrive 里 #221。DAZ 论坛：形变只到主网格、不到睫毛和衣服（[518206](https://www.daz3d.com/forums/discussion/518206)）。
- 大小和时间：Diffeomorphic 导入 G9 212 秒、G8 43 秒，因为每个形态键都是整份顶点（[#1677](https://bitbucket.org/Diffeomorphic/import_daz/issues/1677)）。Bridge 自己的记录：带滑块的包 80.8 MB，HD 19 MB，Pixie 发丝 39.6 MB。
- 两端版本：Bridge 的交换格式在 0.x，读方只读同一个 MAJOR.MINOR（现在 0.9，还在升）。DAZ 端 `dbb_export.js` 导出 `FORMAT_VERSION`，Blender 端扩展里的 `dbb_format.schema.FORMAT_VERSION`，对不上时 `read_package` 拒绝。
- Blender→DAZ（5b 用）：顶点数或顺序被细分、睫毛、缩放改过时“几何不匹配”（[375296](https://www.daz3d.com/forums/discussion/375296)）；关节限位、旋转顺序、扭转骨让姿势偏（[Diffeomorphic #374](https://bitbucket.org/Diffeomorphic/import_daz/issues/374)）。Bridge 已拒收改过拓扑的网格。
- 没找到有人要“AI 驱动的 DAZ→Blender”的帖子，需求证据只有用户自己的规划。

**本机 Bridge 的入口（2026-12-06 读）**

- DAZ 端：`Send to Blender.dsa` 可传参跳过对话框，但 DS 6.26 里 `DzScript.result()` 返回 null，拿不到报告，要直接 `require` `dbb_export.js` 调 `exportPackage({folder, nodes, morphs, activeMorphs, hd, sliders})`，它返回 `{ok, folder, objects, warnings, timings}`。同一文件夹已有交换包时它会删掉旧的对象文件再写。Bridge 自己的插件按内容目录里的 `Scripts/DazBlenderBridge/...` 找脚本，测试时用 `DBB_SCRIPTS`。
- Blender 端：扩展模块（`bl_ext.<仓库>.dbb_bridge`）的 `importer.import_package(folder, context, apply_daz_pose, subdivision)` 返回对象、材质、警告、耗时和它改了的场景设置；`import_scene.dbb_package` 算子只 `report()`，拿不到这些。
- 耗时（Bridge 规划记录）：G9 加一件衣服导出 11–15 秒（其中 auto-follow 8.7 秒），Blender 导入约 1 秒；带滑块导出两份包约 50 秒脚本时间。
- 重入：Bridge 的 DAZ 插件在有弹窗、忙碌光标或渲染时不认领。导出会处理事件，工具若不设忙碌光标，它可能在中途认领 Blender 发来的请求、套着跑另一个脚本（读代码的推断，未实测）。本项目的工具导出期间设忙碌光标即可，不用改 Bridge。
- 真实环境：用户的内容库里没有 Bridge 的 DAZ 脚本，真实 Blender 配置里没有它的扩展（Bridge 第 11 项打包安装还没做）。

**版本**（第 5 项开工时）

- Blender 5.2.5 和 5.3.0 仍是最新（5.3 分支 12-03 还在修，可能出 5.3.1；main 是 5.4 alpha）；DS6 公开测试版仍是 6.26.2026.30901（内部版 32300 修了 Alembic 导出的贴图文件夹名）；Python 3.15.2；MCP 规范 2026-07-28 之后没有新版，下一版定在 2027-03-30，Tasks 计划从扩展并入规范。本项目无第三方依赖，这一轮不用升级。

**长调用**

- Claude Code 2.1.337：总时限 `MCP_TOOL_TIMEOUT` 默认约 28 小时，进度通知不延长它；空闲时限 stdio 30 分钟，进度会重置；超过 2 分钟的调用转后台（`-p` 和子代理里不转）；MCP Tasks 只在 2026-07-28 连接、请求声明了扩展时用。
- Codex 0.174.0：代码里默认 300 秒（`tool_timeout_sec` 可改），进度只记日志、不重置；不支持 Tasks（[#48617](https://github.com/openai/codex/issues/48617)）；0.180.0 起支持，见第三十节。
- Cursor：IDE 约 60 分钟、会按进度重置；命令行（ACP）固定 60 秒、不认进度，官方 10-02 说不打算改（[论坛](https://forum.cursor.com/t/agent-acp-mcp-tools-call-times-out-at-60s-with-no-way-to-configure-it/163925)）。
- 结论：要在所有客户端里可用，一次调用仍按 55 秒内返回；更长的操作只能拆成“开始”和“查状态”两个工具。

**对第 5 项的决定**（用户 2026-12-06 在对话里选择）：四个分步工具，由 AI 把清单路径从 DAZ 服务器传给 Blender 服务器，不经 Bridge 的一键发送信箱；拆成 5a（DAZ→Blender）和 5b（Blender→DAZ），本轮做 5a；以文字请 Bridge 会话把被调用的函数当公开接口维护。没选的：经 Bridge 信箱一步到位（回执只有成败和提示、不能选实例、等回执时 Blender 卡住）；另加预检和长任务三件套（目前耗时都在时限内）。见规划第 5 项。

**没核实的**：Bridge 导出带滑块、多个角色时的耗时；Bridge 插件在导出中途认领请求的风险（只读了代码）；官方桥确实没有 Blender→DAZ；Cursor IDE 空闲时限的长度；Codex 300 秒是否就是发布版的行为；Diffeomorphic 是否支持 Blender 5.3。

**留给用户自己在 X 上搜的关键词**：`"Daz to Blender" AI`、`Daz Blender MCP`、`Diffeomorphic Claude`、`"Daz Studio" agent Blender`。
