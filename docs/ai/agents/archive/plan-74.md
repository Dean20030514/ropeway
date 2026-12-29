# 第 74 项：真实环境换成合并后的产品

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 74. 真实环境换成合并后的产品（2026-12-24 完成）

- 用户原话：“执行第 74 步，然后停止：真实环境换成合并后的产品：卸掉 Ferry 0.4.0 和旧开发版，装上 Ropeway”。提交：`2fa218e`（删 `accept daz 24`）和它后面的一个（规则和文档）。装进去的包是从 `2fa218e` 打的，解开的一份在 `work\real-install\20261223-2fa218e\package`。
- 真实环境现在有什么：
  - DAZ 插件：`dsp_Ropeway.dll`（SHA-256 开头 `E3A757F7`，736,768 字节）；`dsp_DazBlenderBridge.dll`（`29DED2AC`）和 `dsp_DazBlenderMCP.dll`（`CAE1FCAD`）拿掉了。别家的插件没有动。
  - DAZ 脚本：`文档\DAZ 3D\Studio\My Library\Scripts\Ropeway` 6 个文件；`Scripts\DazBlenderBridge` 拿掉了。
  - Blender 5.2、5.3：扩展 `ropeway` 0.5.0，已启用；`dbb_bridge` 和 `dazblender_mcp` 拿掉了，两个旧扩展的设置接了过来。
  - 服务器：`%USERPROFILE%\.ropeway\server\ropeway.exe`（`7D62A490`，2,139,648 字节）；信箱 `%USERPROFILE%\.ropeway\mailbox`。`%USERPROFILE%\.dazblendermcp` 和 `%LOCALAPPDATA%\Ferry` 删掉了（先备份）。
  - AI 客户端：Claude Code、Claude 桌面版、Codex、Cursor、dsh（desktop、web 两个 profile）里的 `daz`、`blender` 指向新的服务器；每个配置文件旁边有一份 `<文件名>.bak-20261224-ropeway`。
  - DAZ 菜单：AI 脚本开关从 `Connect > DazBlenderMCP` 挪到 `Connect > Ropeway`，做法是改 `%APPDATA%\DAZ 3D\Studio6\menus.dsx` 里那个子菜单的标签（一行）：菜单位置存在用户的文件里，插件只在动作还没有位置时放一次。
- 备份：`文档\Ropeway 备份\20261223-235745\`（226 个文件，逐个比过哈希）：两个旧 DLL、旧脚本、`.dazblendermcp`、`Ferry`、两个 Blender 的旧扩展和 `userpref.blend`、`menus.dsx`。放回去：关掉 DAZ、Blender 和 AI 客户端，运行 `ropeway.exe uninstall`，再把各文件夹拷回原位、换回 `.bak-20261224-ropeway`；新旧 DLL 不能同时在 `plugins` 里。
- 做法：六步都在 Claude 桌面版的 MSIX 包外面做（`work\real-install\20261223-2fa218e\outside.ps1`，每一步写自己的日志和退出码；有 DAZ 或 Blender 开着就不做），只有换 DLL 要管理员权限，UAC 由用户点。
- 真实环境里的验收（2026-12-24 00:31–00:37；空场景，自己生成的一个 20 厘米立方体，什么都没有保存）：
  - `ropeway status`：“没有发现问题。”，验收后又跑了一次，相同。
  - DAZ 6.26.2026.30901 启动，日志里 `dsp_Ropeway.dll successfully loaded`、`Ropeway: plugin 0.5.0 started`、`listening on C:/Users/16097/.ropeway/mailbox`。
  - `get_app_info`：用 Claude Code、Cursor、Codex 三份真实配置里登记的命令各起一次服务器，DAZ（24 个工具）、Blender 5.2.6 和 5.3.1（26 个工具）都答了，插件和扩展都报 0.5.0。
  - DAZ → Blender：装好的 `Send to Blender.dsa` 把立方体送到 Blender 5.2.6 和 5.3.1，不用点任何东西就导入了，都是 8 个顶点、0.2 米。
  - Blender → DAZ：立方体按设计不能送回 DAZ（能送的是角色、服装、相机），所以送的是 Blender 开场的相机，两个版本各一台，0.3 秒内到了 DAZ。
  - 菜单：`File > Send To` 下四项、`Connect > Ropeway` 下一项，没有 `DazBlenderMCP`。`Send to Blender` 第一次打开的是选项对话框（真实配置里没有存过上次的选项，照设计如此），看过后取消。
  - DAZ汉化：主窗口、菜单、各面板都是中文，和以前一样；我们的对话框正文是英文，也和以前一样（它的规划第 6 项还没做）。
  - 关掉后比了 154 个配置文件：DAZ 退出时重写了几个界面文件，其中有它自己的 Face Transfer 面板（旧版插件被 DAZ 按条件停用，12-02 起的日志都这样）的几行；这几个文件（`menus.dsx`、`actions.dsx`、`toolbars.dsx`、`layout.dsx`、`RecentFiles.txt`）放回了验收前的样子。Blender 的“恢复上次会话”文件没有被写。
- 验收里出的两件事，都是实测脚本的，产品没有改：生成的立方体文件里材质和 UV 用了同一个 ID，DAZ 弹出“发现重复的 ID”，点了确定继续；给 DAZ 的一条命令引号写错，重发了一次。
- 删掉 `accept daz 24`：它拿合并前的两个提交比界面和行为，第 70 项之后两边都已经不在，跑不起来了（用户同意，见“已答复（2026-12-23，第 74 项）”）。`py_repr` 和它的测试挪到 `xtask/src/live/mod.rs`；`daz-run ai` 去掉只有它用的 `--scripts-folder`。
- 检查（退出码都是 0）：
  - `cargo xtask check --require-blender`：Rust 936 个，Python 92 × 3 个。Rust 比第 73 项少 3 个，是随 `accept daz 24` 删掉的。
  - `cargo xtask build-daz-plugin`（C++ 测试过）、`cargo xtask build-release`（审核通过）。
  - `cargo xtask accept install --only fresh`，不带 `--no-daz`（209 秒）：第 72 项欠的 DAZ 那一段过了。其余四段（`ferry`、`mcp`、`both`、`window`）第 73 项带 `--no-daz` 跑过。
  - 隔离的 DAZ 加新 DLL：`accept menu`，`accept link --plugin`，`accept link --quick --plugin`，`accept quick-dialog`，`accept link-camera`，`accept daz` 的 2、4a、5a、5b、5c、5d、9b、11、12、13、19、22、25、29d、33、34、51（5b、5d 先跑 `accept blender` 的同名项，5.2 和 5.3），全过；5b 之后的几条在真实环境换好、验收完之后跑。
- 没有跑：`accept install` 不带 `--no-daz` 的其余四段；`accept blender` 的其他项（扩展的代码从第 73 项起没有变）；用额度的几个检查（`accept blender 11-claude`、`claude-code-check`、`codex-lease-check`、`tool-choice-check`）；Claude 桌面版、dsh 里的实际调用（登记在，要重开才读）；CI（没有推送）。
- 以后要注意：`Scripts\Ropeway` 装着的时候，`accept menu`、`accept link --installed` 和不带 `--no-daz` 的 `accept install` 会拒绝运行（隔离实例和用户的 DAZ 共用内容目录，分不清测的是哪一份）。
- 换装之后发现的误报（2026-12-24，规划外的小修，用户在对话里选“修掉误报”）：
  - 现象：用户重开 Claude 桌面版之后，`status` 仍说它是在配置“改动之前打开的”。桌面版 07:23:51 启动，它的 `claude_desktop_config.json` 07:23:57 又被改写（只有 `preferences` 和我们的登记跟换装前的备份不同），而 `status` 比的是这个文件的修改时间。mcp 第 28 项已经量到桌面版会自己重写这个文件，当时只核对了不会盖掉登记。
  - 改法：`install` 真的改动了桌面版的登记时，把时间记进 `install.json` 的 `desktop_registered`（Unix 秒），`status` 拿它和桌面版的启动时间比；登记没有变就不更新，没有这一项（以前装的、手工登记的）就不提示。
  - 测试：`claude_desktop_open_is_told_to_restart` 加了“桌面版启动后自己改写了文件”一段，在旧代码上先变红；单元测试 `desktop_opened_before_the_change_is_said` 改成按安装记录判断。
  - 真实环境里的 `ropeway.exe` 没有换，那条误报会一直在，直到下次更新。

原来的范围和验收（从规划挪来）：

- 范围：卸掉 Ferry 0.4.0 和 mcp 的开发版，装上合并后的产品。装前备份；每一步都在对话里问，UAC 由用户点。删旧脚本、写新脚本都是写内容库，删旧 DLL 也要另外同意，每次都问；动手前告诉 DAZ汉化 的会话（bridge 补）。迁移由第 72 项的 `ropeway install` 做，它先列出要换掉的旧东西再动手；在临时环境里试过的情形见 `history.md` 第 72 项。
- 开工时问（第 70 项留下的；`accept daz 24` 从第 69 项起默认的对照跑不了，删不删也一起问）：
  - Ferry 2026-12-05 的长期许可（复制自己新编的 `dsp_DazBlenderBridge.dll`）算不算合并后的 `dsp_Ropeway.dll`。问之前每次都问。
  - AI 脚本开关在用户的 `menus.dsx` 里记着旧位置 `DazBlenderMCP` 子菜单，换了 DLL 多半还显示在那里（开关照常能用）；要不要挪到 `Connect > Ropeway`。
- 验收：
  - `ropeway status` 没有报问题；
  - 第 72 项留下的 DAZ 那一段（用户 2026-12-23 定在这里跑，省一次临时换 DLL）：`cargo xtask accept install --only fresh`（不带 `--no-daz`）全过。它要真实的 `plugins` 里是同一个发布包的 DLL，真实的内容目录里还没有 `Scripts\Ropeway`（有就拒绝运行），所以先 `ropeway install --skip server,scripts,blender` 只装插件，跑完这一段，再装其余部分；
  - 真实 DAZ 和 Blender 5.2、5.3 里，一键传送和 AI 客户端的 `get_app_info` 都能用；
  - DAZ汉化 照常工作。

mcp 第 53 项的原文（由本项替代，从规划挪来）：

- 2026-12-18 起（根目录 AQ）：由根目录第 74 项（真实环境换成合并后的产品）替代，不再单独做。在那之前要更新真实环境的话，照下面的装法，每次在对话里问。

- 做法：照 12-16 的装法：`build-daz-plugin`、`build-blender-ext --zip`、`cargo build --release` 的产物放进 `work\real-install\<日期>-<提交>\`（只有安装程序要的 exe、`blender\`、`daz\`），装前备份，在包外运行 `dbmcp.exe install --yes --skip clients,daz`，插件另由 UAC 复制（复制前后告诉 Ferry 的会话）；包外自检。每次装都先在对话里问。
- 时机（待答问题 AH）：建议第 44 项之后装一次，含第 43 项的新插件。另一种：现在先装服务器和扩展（插件仍是 `CAE1FCAD`，不用动），第 43 项之后再装插件。第 44 项并进第 58 项之后，就是第 58 项之后（根目录规划的顺序）。
- 验收：包外自检“没有发现问题”；AI 客户端里两边 `get_app_info` 通；Ferry 在 DAZ 和两个 Blender 里都在。
- 代价：开着的 Blender 要重启才用上新扩展（`mailbox.pyd`）；开着的 AI 客户端重开才用上新服务器；智能应用控制开着时 `.pyd` 载不进（本机关着）。

## 74. 真实环境换成合并后的产品（已完成，2026-12-24）

- 用户真实的环境从 Ferry 0.4.0 和 DazBlenderMCP 0.2.0 的开发版换成了 Ropeway 0.5.0（提交 `2fa218e` 打的包）。装了什么、备份在哪、怎么放回、验收结果和用户的答复在 `history.md` 第 74 项。
- 以后再换真实环境里的任何一部分，照旧每次先问；`dsp_Ropeway.dll` 没有长期许可（用户 2026-12-23）。
- 规划外的小修（用户 2026-12-24 同意：“修掉误报”）：`status` 不再把刚重开的 Claude 桌面版说成“改动之前打开的”。真实环境里装的还是没有这个修正的 `2fa218e`。经过在 `history.md` 第 74 项末尾。
