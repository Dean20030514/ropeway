# 调研第三部分第 22 节：第六轮：Iray 进度和截图、MCP Skills、骨骼上的道具、静态运行库；汉化那边的界面文字和安装程序（2026-12-24）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

三路只读子代理查资料（GitHub、官方文档、论坛；X 只用网页搜索，搜不到和 DAZ 有关的新东西），主会话在隔离的 DAZ 6.26 和 Blender 5.2.6、5.3.1 里探测。结论用在第 88–93 项和 `DAZ汉化` 的第 6–11 项；做法和数字在两边的 `history.md`，这里只记来源和实测推翻的猜测。

DAZ 场景的还原点（没有做，规划“搁着的”一表）：

- [MictlanLabs/Daz3D-MCP #10](https://github.com/MictlanLabs/Daz3D-MCP/pull/10)（12-22 合并，说明里写没在真的 DAZ 里跑过）：先给用户的场景文件改名，存完再改回来，中途崩溃靠一个记录文件补救。[daz-script-server #78](https://github.com/bluemoonfoundry/daz-script-server/issues/78)：同类的“另存副本”盖掉了一个用户的原文件。
- 实测：指望过的静默另存（`DzSceneAssetFilter.doSave`）同样会改当前场景的文件名、清掉“未保存”标记，所以没有不动用户文件的办法。没有找到直接要这个功能的用户。

Iray 渲染进度：

- [daz-script-server #94](https://github.com/bluemoonfoundry/daz-script-server/pull/94) 每秒去找进度窗口里的标签，再读 `log.txt` 末尾的收敛百分比。DS6 没有查进度的接口；日志里的百分比大约每次翻倍才来一条，而且 `DAZ汉化` 会把窗口里的字翻成中文。
- 实测：`App` 的 `infoMessage` 信号在 `doRender()` 期间就会送来 Iray 的阶段、迭代数和收敛百分比，窗口和日志都不用读。

视口用 Iray 时的截图：

- [daz-script-server #90](https://github.com/bluemoonfoundry/daz-script-server/issues/90)：他们截到的是灰模，办法是临时换成别的显示方式再换回来，每次都会重启用户的 Iray 预览。
- 实测：我们的截图另有一个毛病，图里带透明通道，存成 JPG 时背景变成黑白噪点；去掉透明通道就好了。

MCP Skills：

- 规范是 [ext-skills](https://github.com/modelcontextprotocol/ext-skills)（[概览](https://modelcontextprotocol.io/extensions/skills/overview)），要协议 2026-07-28。
  Claude Code 的要求和限制见 [MCP](https://code.claude.com/docs/en/mcp)、[Skills](https://code.claude.com/docs/en/skills) 和[写法](https://claude.com/docs/connectors/building/skills)：终端、VS Code 和桌面版的 Code 标签页能用，`claude -p` 不能；每份的名字和说明每轮都占上下文。Codex 写着“计划中”，Cursor 没有列出。
- 别家多是把说明文件装进客户端，没有见到经 MCP 提供的。需求的证据很薄（Hacker News 上[一位用户](https://news.ycombinator.com/item?id=50443618)自己留着一份反复用），所以只做了三份短的。

姿势和道具：

- Rigify 之后姿势丢失：[Diffeomorphic #44](https://github.com/Diffeomorphic/import_daz/issues/44) 的作者说带缩放的形变和 IK 本来就不能完全对上，“继承缩放”要关。没有找到同样毛病的 Blender 缺陷报告。
- 手里的道具：Diffeomorphic 和 DazToBlender 都是把物体挂到骨骼上，前者自己算父级的逆矩阵。我们沿用相机和灯光的办法：先挂上，再写世界矩阵，由 Blender 自己算。

Rust 1.101 和不带 VC++ 运行库的 exe：

- [1.101.0](https://github.com/rust-lang/rust/releases/tag/1.101.0) 当天发布，稳定了 `trim-paths`。`RUSTFLAGS` 环境变量会让配置文件里的 `+crt-static` 悄悄失效，所以打包时用 `--config` 传，并在发布检查里看导入表。
- 没签名的 Rust 程序偶尔被 Defender 误报（[论坛](https://users.rust-lang.org/t/trojan-win32-bearfoos-a-ml/137445)、[wezterm #5074](https://github.com/wez/wezterm/issues/5074)），没有公认的编译选项能避免；没签名的文件每个新版本都从零积累 [SmartScreen 信誉](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)。
- `rustup` 用 [`/DEPENDENTLOADFLAG:0x800`](https://github.com/rust-lang/rustup/blob/master/build.rs) 让 DLL 只从 System32 加载，汉化的安装程序照做了。

`DAZ汉化`（细节在它的 `docs/原理与验证.md`）：

- 整段报告按行翻译、占位符不跨行，是对照 [dazstudio-chinese-ui-plugin](https://github.com/Veylorni-x/dazstudio-chinese-ui-plugin)、[XUnity.AutoTranslator](https://github.com/bbepis/XUnity.AutoTranslator)、[pixinsight-zh-cn](https://github.com/bibilabu777/pixinsight-zh-cn) 和 [ida-zh-cn](https://github.com/3641397194-wq/ida-zh-cn/blob/main/docs/how-it-works.md) 定的：替换句子里的片段会弄坏标题，正则让一个占位符吞掉几行。
- Qt 的[官方中文](https://github.com/qt/qttranslations/blob/v6.10.3/translations/qtbase_zh_CN.ts)是全的（1,786 条），但标点和用词不合本项目的规范，没有带。
- 猜测“快捷键里的键名被翻成首页、左侧”，实测是真的，已改。猜测“刷新相机方块只要 `invalidateTexture` 再 `update()`”，实测不起作用（3D 视图是单独的 OpenGL 窗口），要调视口的 `updateView`。
- DAZ 自己的语言设置（`App.uiLanguage`、`-language`）没有找到任何公开项目在用。实测：运行时改了只改值，菜单不重建；`-language zh_CN` 有效。
- 2026-12-04 以后没有新的 DAZ 汉化项目或版本。[DS MultiLang](https://www.renderhub.com/dayin/dy-multi-language-plugin-for-daz-studio-4-24-1) 仍是 1.0。

没查到或没查成的：Reddit（搜索工具进不去）、知乎、贴吧和 CSDN（拒绝自动读取）；搜索摘要里的说法没有打开核实的，这里都没有写。
