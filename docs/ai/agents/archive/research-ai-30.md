# 调研第二部分第三十节：补充调研（2026-12-24 第二十二轮，第 75–86 项起草前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

五路只读子代理查 GitHub、源码、官方文档和论坛（X 只看搜索引擎搜到的公开帖，Reddit 不让自动访问）。互传的部分在第三部分第 21 节。写“源码”的都看过对应标签下的文件，没写“实测”的都没在本机跑过。

**Codex 0.180.0 和 Tasks**（标签 `rust-v0.180.0`；[#68372](https://github.com/openai/codex/pull/68372)、[#68972](https://github.com/openai/codex/pull/68972)）

- Tasks 没有单独的开关。stdio 上先发 `server/discover`（约 3 秒的窗口），服务器列了 `io.modelcontextprotocol/tasks` 就在 `tools/call`、`tasks/get`、`tasks/cancel` 的 `_meta` 里带上这个能力，`codex/connectionLease` 也一起带。和 `spec/SERVER.md` S22、`server.rs` 逐条对过，没有不一致。
- 每隔服务器给的 `pollIntervalMs` 问一次，没有总时限；一次 `tasks/get` 失败，整个调用就算失败。`tool_timeout_sec`（我们登记 120，代码默认 300）先管 `tools/call` 到被接受为止，再管每一次 `tasks/get`。
- 按 Esc 或卸载时发 `tasks/cancel`。模型看不到任务号、`statusMessage` 和 `wait_for_job`，只看到最后的结果。
- `statusMessage` 每变一次，`codex exec` 就多印一行；我们的里面有秒数，每 2 秒变一次。改成 10 秒一跳就安静了。
- 0.180.0 里还有一个 Windows 上的管道竞争：偶尔第一次读 stdio 服务器就失败，重开 Codex 能好；0.181 的预发布版修了（[#69874](https://github.com/openai/codex/pull/69874)）。它从 0.179.0 之前就有，升级不会更糟。
- 0.180.0 起，合条件的 workspace-write 会话默认由一个模型代替用户审批（[#68884](https://github.com/openai/codex/pull/68884)）：预览可能没有人看过，和 mcp 54 有关。
- 升级：npm 全局装的用 `codex update` 或 `npm install -g @openai/codex`，先关掉 Codex。

其他客户端 12-18 以来在 Tasks 上没有动静。VS Code 1.151.1 还是旧协议的实验性任务，dsh 的文档写明不支持。

**Blender 5.4**（`main`，12-24；5.4 是 Alpha，计划 2027-05 发布）

- [#167202](https://projects.blender.org/blender/blender/pulls/167202)：每个场景自己有一张渲染结果 `scene.render_image`，不在 `bpy.data` 里了。`bpy.data.images` 的按名字查找特意留了一条路：先查真的列表，再查场景的渲染结果，所以 `images["Render Result"]`、`.get("Render Result")`、`in` 都能用；遍历、`len`、`keys()` 里没有它了。`save_render(scene=…)` 存的是给它的那个场景的结果。
- 图像一开始就在，`.get()` 不再返回 None；没有像素时改由 `save_render` 报错。
- 其他和我们有关的只有一处：Cycles 默认的体积反弹从 0 改成 4，带体积的渲染可能更亮。Python 仍是 3.13。

**在 Windows 上找 Blender**

- 微软商店版有两个：`BlenderFoundation.Blender_ppwjx1n5r4v9t`（5.3.1）和 `BlenderFoundation.Blender5.2LTS_ppwjx1n5r4v9t`（5.2.6）。程序在 `WindowsApps` 下，直接启动报“拒绝访问”；能用的别名只有 `blender-launcher.exe`，在 `%LOCALAPPDATA%\Microsoft\WindowsApps\<家族名>\`，用户可以在系统设置里关掉。
- 经别名启动时参数和退出码都传得过去，标准输出和错误输出永远是空的（[lab/blender_mcp#69](https://projects.blender.org/lab/blender_mcp/issues/69)、[blender#103485](https://projects.blender.org/blender/blender/issues/103485)）；要读结果只能让脚本写文件。
- 它的 AppData 被重定向：新文件进 `%LOCALAPPDATA%\Packages\<家族名>\LocalCache\Roaming\…`，Blender 自己报的还是 `%APPDATA%`（[mcp-for-blender#480](https://github.com/ahujasid/mcp-for-blender/issues/480)）。
- 别的装法：官方 MSI 和登记过的压缩包版在注册表 `Software\Classes\blender.<X.Y>\shell\open\command` 里有路径（本机的 5.2、5.3 都有）；Steam 版是应用 365670，库的位置在 `steamapps\libraryfolders.vdf`。没登记的压缩包版只能由用户给路径。

**等用户关掉程序再装**

- DAZ 关掉窗口后还会在后台收尾，论坛上报过 10 秒到半小时（4.x，[帖子](https://www.daz3d.com/forums/discussion/comment/7501841)）。DLL 还被占着时的错误和没有权限的错误一样，会白弹一次 UAC，所以要先确认进程没了。
- Scoop 的做法是列出正在运行的程序然后停下；没有找到“等着，关了就接着装”的现成例子。

**Blender 界面文字的翻译**（5.3.1 和 5.2.6 源码）

- `layout.operator(text=…)` 和加进“文件 > 导入/导出”的项查 `"Operator"` 上下文；`label`、`prop`、面板标题、提示、报告查 `"*"`。没有兜底（[#153911](https://projects.blender.org/blender/blender/issues/153911) 就是这种情况）。固定文字的 `self.report` 会自动查词表；拼出来的句子要先翻译格式串再填。`popup_menu` 的标题和 `description()` 的返回值不翻译。
- 语言设成“自动”时，`messages.cc` 从系统语言拼出的语言号是 `zh_Hans`，手选简体中文是 `zh_HANS`；插件的词表按字面比较，所以只登记 `zh_HANS` 的插件在“自动”时还是英文。super_io、PolyQuilt、popoti_align_helper 两个上下文都登记，没有一个登记 `zh_Hans`。实测（12-24，5.2.6 和 5.3.1，本机中文 Windows）：“自动”时 `bpy.app.translations.locale` 是 `zh_Hans`，只登记 `zh_HANS` 的词表一条都查不到，而 Blender 自己的界面是中文；两个语言号、两个上下文都登记就都对。
- 操作符的选项在同一次运行里会记住：成功结束才存，换选中的物体不清，打开文件才清；带 `SKIP_SAVE` 的不记。从面板用 `bpy.ops` 调的操作符既不取也不存，除非第二个位置参数给 `True`。
- 5.3 的 `UILayout.label_multiline` 会自动换行，5.2 没有，要自己量宽度。

**导入失败时清干净**

- 不要用撤销：失败的改动没有自己的一步，`ed.undo` 会连用户上一步一起退掉；先压一步再撤，会留下一个坏的“重做”，还要把整个人物拷进撤销内存。
- 用前后对比加 `batch_remove`：按 `ID.session_uid` 记，不按指针（地址会被重用）。它连带删掉用了这些数据的物体，所以导入中途不能把新数据挂到旧物体上。
- `temp_override(window=…)` 决定导入落在哪个场景里；计时器里的上下文是第一个窗口。

**DAZ Script 的对话框和进度**（本机 6.26 的 SDK 文档；意译）

- 进度用全局的 `startProgress`、`stepProgress`、`setProgressInfo`、`progressIsCancelled`、`finishProgress`；可以嵌套，每个开始都要有结束。
- 脚本里没有能折叠的分组框，用能勾选的 `DzGroupBox` 加 `visible`、`adjustSize()`。没起名字的对话框共用一份记住的位置和大小（[论坛，DAZ 员工](https://www.daz3d.com/forums/discussion/comment/609316/)）。
