# 用户真实环境里装过的构建（2026-12-07 至 29）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 真实环境更新到第 75–86 项（2026-12-24 完成）

- 用户在对话里被问“要我把你真实的 DAZ、Blender 和 AI 客户端更新到本轮的版本吗？”，答“更新”。包从 `9ded1ba` 打，版本号还是 0.5.0；解开的一份、脚本和每一步的日志在 `work\real-install\20261224-9ded1ba\`。
- 换了什么：DAZ 插件（SHA-256 开头 `F0C37C1C`，735,232 字节，原来 `E3A757F7`）、`Scripts\Ropeway`（6 个文件变成 8 个）、Blender 5.2 和 5.3 的扩展、服务器（`F6373C93`，2,187,264 字节，原来 `7D62A490`）。UAC 由用户点了一次。
- 没变的：别家的插件；五个 AI 客户端的登记。桌面版的配置文件被重写了一次，只多一个换行（它自己存的没有结尾换行），随后它自己又写了一遍。Blender 5.2 的 `userpref.blend` 重存过，2295 项设置逐项相同。
- 备份：`文档\Ropeway 备份\20261224-153704\`（154 个文件，逐个比过哈希）：旧的插件、脚本、服务器、`install.json`、两个 Blender 的扩展和 `userpref.blend`、`menus.dsx`。
- 装的时候 AI 客户端开着，旧服务器改名为 `ropeway-old-20261224-153723-57456-0.exe` 留在服务器文件夹里，客户端重开后再安装时会删掉。
- 检查：装之前 `cargo xtask build-daz-plugin`、`cargo xtask build-release`、`cargo xtask accept install --only fresh --no-daz` 都退出 0；装之后 `ropeway status`“没有发现问题。”。新插件在隔离的 DAZ 里：`accept link --quick --plugin`（82 秒）、`accept daz 19`（`20261224-154008-Item19`，用仓库里的工具脚本）、`accept daz 2 --only tools`（`item2-20261224-154249`，用编进插件的那份）都通过；插件里编入的工具脚本和仓库里的逐字节相同。
- 真实环境里的实测（2026-12-24 16:48–16:50；用户被问“要我打开你真实的 DAZ 和 Blender 实测一次互传，测完关掉吗？”，答“你来开，测完关掉”。空场景，自己生成的一个 20 厘米立方体，场景和文件都没有保存；脚本、截图和前后两份快照在 `work\real-install\20261224-9ded1ba\live\`）：
  - DAZ 6.26.2026.30901 载入新插件（`F0C37C1C`），没有弹出任何提示；菜单和第 74 项验收时逐项相同；主窗口还是中文。
  - `get_app_info`：Claude Code、Cursor、Codex 三份真实配置里登记的命令各起一次服务器，DAZ（24 个工具）、Blender 5.2.6 和 5.3.1（26 个工具）都答了。
  - DAZ → Blender：立方体送到 5.2.6 和 5.3.1，自动导入，都是 8 个顶点、0.2 米，两边都没有警告。Blender → DAZ：两个版本各送一台相机，都在 0.3 秒内到了 DAZ。
  - `Send to Blender...` 的新对话框打开看过后取消；正文是英文（`DAZ汉化` 还没补）。
  - 关掉后比了 502 项（配置文件、已装的文件、`HKCU\Software\DAZ\Studio6` 的值）：Blender 两个版本一个都没变；DAZ 退出时重写的 `menus.dsx`、`actions.dsx`、`toolbars.dsx`、`layout.dsx`、`RecentFiles.txt` 放回了实测前的样子。留下的只有 DAZ 自己的日志、`dazstudio.dau`、`local.dzwb`、启动次数，和新对话框的大小位置（`WindowGeometries\RopewaySendToBlender`，四个值，打开对话框就会记）。
- 没有做：真实环境里没有传过角色、衣服和动画，也没有跑 dForce（这些只在隔离的 DAZ 里测过）；Claude 桌面版和 dsh 里的实际调用没有试。

## 真实环境更新到第 88–93 项（2026-12-24 完成）

- 用户被问“要不要把 Ropeway 和汉化的新版本装进你真实的 Daz、Blender 和 AI 客户端？”，选了“安装新版本”。包从 `2c295b8` 打，版本号还是 0.5.0；解开的一份、脚本和每一步的日志在 `work\real-install\20261224-2c295b8\`。同一次也更新了汉化（记在 `DAZ汉化` 的 `history.md`）。
- 换了什么：DAZ 插件（SHA-256 开头 `7D92C9BA`，731,136 字节，原来 `F0C37C1C`）、`Scripts\Ropeway` 的 7 个文件（共 8 个）、Blender 5.2 和 5.3 的扩展、服务器（`0EEFB015`，2,309,120 字节，原来 `F6373C93`）。UAC 由用户点了一次。上次留下的旧服务器删掉了，这次的改名为 `ropeway-old-20261224-231907-37192-0.exe`，客户端重开后再安装时会删掉。
- 没变的：别家的插件、两个 Blender 的 `userpref.blend`、DAZ 的菜单、工具栏和启动脚本；五个 AI 客户端都还登记着。
- 备份：`文档\Ropeway 备份\20261224-231847\`（188 个文件，逐个比过哈希）。
- 检查：装之前 `build-daz-plugin`、`build-release` 退出 0；装之后 `ropeway status`“没有发现问题。”，`accept install --only fresh --no-daz` 退出 0。
- 第 88–93 项里等换 DLL 的正式验收都退出 0，在隔离的 DAZ 和临时的 Blender 配置里：`accept daz 29d`（`item29d-20261224-231959`，含渲染进度）、`accept daz 5a`（`item5a-20261224-232134`）、`accept blender 5a`（55 条，`item5a-20261224-232330`）、`accept link --quick --plugin`、`accept daz 19`（`item19-20261224-232446`）、`accept daz 2`（`item2-20261224-232734`）。
- 没有做：没有打开真实的 DAZ 和 Blender；Claude 桌面版等客户端要重开才会用上新服务器。

## 真实环境更新到第 94–116 项（2026-12-29 完成）

- 用户被问“要把新版装进你真实的 DAZ、Blender 和 AI 客户端吗？”，答“装新版（含 DAZ 汉化，你点一次 UAC），再用隔离的 DAZ 跑挂到手上、存姿势和导出的验收”。包从 `6875345` 打，版本号还是 0.5.0，含第 87、94–116 项；解开的一份、脚本和每一步的日志在 `work\real-install\20261229-6875345\`。同一次也更新了汉化（记在 `DAZ汉化` 的 `history.md`）。
- 换了什么：DAZ 插件（SHA-256 开头 `40713ED1`，735,232 字节，原来 `7D92C9BA`）、`Scripts\Ropeway` 的 6 个文件（共 8 个）、Blender 5.2 和 5.3 的扩展、服务器（`4A93B33E`，2,432,512 字节，原来 `0EEFB015`）。UAC 由用户点了一次。上次留下的旧服务器删掉了，这次的改名为 `ropeway-old-20261229-114632-54568-0.exe`，客户端重开后再安装时会删掉。
- 没变的：别家的插件、两个 Blender 的 `userpref.blend`、DAZ 的菜单、工具栏和启动脚本；五个 AI 客户端都还登记着。dsh 桌面版的配置被重写了一次，只变了两行的空格和一个空行（它自己 12-25 存过，格式不同），旁边有 `.bak-20261229-ropeway`。
- 备份：`文档\Ropeway 备份\20261229-114611\`（168 个文件，逐个比过哈希）。
- 检查：装之前 `build-release` 退出 0；装之后 `ropeway status`“没有发现问题。”；隔离的 DAZ 里 `accept daz 104` 和 `accept daz 5a` 退出 0（第 104 项）。
- 没有做：没有打开真实的 DAZ 和 Blender；Claude 桌面版等客户端要重开才会用上新服务器；这次没有跑 `accept install`，也没有重跑 `accept blender 5a`。

## 真实环境更新到第 117–129 项（2026-12-29 晚完成）

- 用户说“装新版（含 DAZ 汉化，我来点 UAC）”。包从 `5c7e083` 打，版本号还是 0.5.0；解开的一份、脚本和每一步的日志在 `work\real-install\20261229-5c7e083\`。同一次也更新了汉化（记在 `DAZ汉化` 的 `history.md`）。
- 换了什么：DAZ 插件（SHA-256 开头 `3630415B`，738,304 字节，原来 `40713ED1`）、`Scripts\Ropeway`（6 个文件换了，多一个 `dbb_sent.js`，共 9 个）、Blender 5.2 和 5.3 的扩展、服务器（`14F05B64`，2,371,584 字节，原来 `4A93B33E`）。UAC 由用户点了一次。
- 第一次有的：`.ropeway\server` 里现在留着整个发布包的文件（第 124 项）。旧服务器还被开着的 AI 客户端用着，改名留在那里，客户端重开后再安装时删掉。
- 没变的：别家的插件，两个 Blender 的 `userpref.blend`，DAZ 的菜单、工具栏、自定义动作和启动脚本；五个 AI 客户端都还登记着，桌面版的配置重写了一次，登记没有变。
- 备份：`文档\Ropeway 备份\20261229-172544\`（200 个文件，逐个比过哈希）。
- 装之后 `ropeway status`“没有发现问题。”。
- 新插件在隔离的 DAZ 里跑了第 120、121 项欠的：`accept menu`、`accept daz 104`、`5a`、`13`、`29d`、`4a` 和 `accept install --only fresh`（含 `accept link --installed`：真实的 Genesis 9 只用装好的文件往返 Blender 5.2、5.3，由插件自己载入）退出码都是 0。
- 其中 `daz 104` 第一次没过：第 121 项把覆盖姿势文件的询问改成写人物的标签和编号（“Genesis 9”（编号 762）），验收还在找内部名 `Genesis9`。改的是验收，产品没有变；重跑通过。
- 第 118 项插件的那一半用一次性脚本测了（`20261229-174350-Closed118`）：DAZ 关着时送出的包留在 `unsent/daz`，新插件监听着，空场景 12 秒、有 Genesis 9 时 12 秒都没有动它；同一个请求放进 `inbox/daz`，插件 0.4 秒载入（正向对照）。
- 没有做：没有打开真实的 DAZ 和 Blender；AI 客户端要重开才会用上新服务器。

## 真实环境更新到第 130–141 项（2026-12-29 夜完成）

- 用户被问“要把新版装进你真实的 DAZ、Blender 和 AI 客户端吗？”，答“装新版，我点 UAC”。包从 `c30faf4` 打，版本号还是 0.5.0；解开的一份、脚本和每一步的日志在 `work\real-install\20261229-c30faf4\`。同一次也更新了汉化（记在 `DAZ汉化` 的 `history.md`）。
- 换了什么：DAZ 插件（SHA-256 开头 `3BFC0C74`，738,816 字节，原来 `3630415B`）、`Scripts\Ropeway` 的 7 个文件（共 9 个）、Blender 5.2 和 5.3 的扩展（各多一个 `ai\values.py`）、服务器（`DCBEBE90`，2,541,056 字节，原来 `14F05B64`）。UAC 由用户点了一次。
- 服务器文件夹里现在有三份改了名的旧服务器：开着的 AI 客户端还在用，客户端重开后再安装时删掉。
- 没变的：别家的插件，两个 Blender 的 `userpref.blend`，DAZ 的菜单、工具栏、自定义动作和启动脚本，`.claude.json` 和 Cursor 的配置。
- 客户端的登记内容都没变。Codex 和 dsh 的配置里去掉了旧的标记注释（第 135 项），dsh 桌面版那份另有两行的空格变了；桌面版的配置又为补一个结尾换行重写了一次（候选 审14）。
- 备份：`文档\Ropeway 备份\20261229-220244\`（227 个文件，逐个比过哈希），这次多了 `Studio6 Public Build` 文件夹和 `dzInstall.ini`。
- 装之后 `ropeway status`“没有发现问题。”。
- 新插件在隔离的 DAZ 里跑了第 137 项欠的 `accept daz 2`（`item2-20261229-220944.json`）：渲染时来的第二个请求等 2.4 秒后执行，忙碌光标下等满 10 秒才说忙，弹着对话框时马上拒绝。第一次没过，因为用了 `target\debug` 里合入第 137 项之前编的服务器；`cargo build -p ropeway` 后整组重跑通过（候选 验2）。
- 同一晚还跑了 `accept menu`、`accept daz 4a`、`13`、`29d`、`104`、`5a` 和 `accept install --only fresh`（含 `accept link --installed`：真实的 Genesis 9 只用装好的文件往返 Blender 5.2、5.3），退出码都是 0。跑完后没有留下测试实例；再比一次装好的文件，变的只有两个 Claude 程序自己又存过的配置。
- 没有做：没有打开真实的 DAZ 和 Blender；AI 客户端要重开才会用上新服务器。

## mcp 的构建，2026-12-09

真实环境 12-09 装的是 main `ed74e58` 构建的开发版（插件 `82AA0238…`，服务器和 Blender 扩展同一个发布包）。

## mcp 的 0.2.0 发布包，2026-12-07

第 11–14 项提交后（`179c23a`），真实环境用重打的 0.2.0 发布包重装过一次（`e1f609c`）。

## mcp 的构建，2026-12-16

真实环境（2026-12-16）：服务器 `dbmcp.exe`（`AF721B57…`）、Blender 5.2/5.3 扩展和 DAZ 插件 `CAE1FCAD…` 都是 main `cd7af55`（第 33、34 项）构建的开发版，版本号仍写 0.2.0；用户 12-16 在对话里同意（“装”）。
装法：`build_daz_plugin.py`、`build_blender_ext.py --zip`、`cargo build --release` 的产物放进 `work\real-install\20261216-cd7af55\`（只有安装程序要的 exe、`blender\`、`daz\`，不是发布包），在包外运行它的 `dbmcp.exe install --yes --skip clients,daz`（五个客户端的登记路径不变，没重写），插件另由 UAC 复制；
装前备份在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261216-224343`（服务器、`install.json`、两个扩展和 `userpref.blend`），旧插件 `ACE111A4` 在 `work\dll-backup\dsp_DazBlenderMCP-installed-20261216-2244.dll`。包外自检“没有发现问题”，Ferry 0.4.0 在 DAZ 和两个 Blender 里都在。开着的 AI 客户端还在用改了名的旧服务器（`dbmcp-old-*.exe`），重开后才用新的，旧文件下次安装时删。之前（12-11）：服务器和扩展是 `17c0416`，插件 `ACE111A4…`（`4e34d8d`，12-10 装）。

## Ferry 0.2.0 和 0.3.0，2026-12-07 至 08

- Ferry 0.2.0 经用户在对话里同意（“装 0.2.0”）装在真实环境：DAZ 脚本在第一个内容目录、插件 DLL 在 Program Files、Blender 5.2 和 5.3 的扩展已启用，记录在 `%LOCALAPPDATA%\Ferry\install.json`。装着时 `tests/menu_actions.py`、`tests/link_g9.py --installed` 和 `tests/accept_release.py`（不带 `--no-daz`）拒绝运行（`tests/_real_daz.py`）。

## Ferry 0.4.0，2026-12-11

- Ferry 0.4.0 经用户在对话里同意装在真实环境（2026-12-11 19:31，先经同意卸掉了 2026-12-08 装的 0.3.0）：DAZ 脚本在第一个内容目录、插件 DLL 在 Program Files、Blender 5.2 和 5.3 的扩展已启用，记录在 `%LOCALAPPDATA%\Ferry\install.json`（2026-12-16 第 22 项验收 3 时经同意用 `ferry-install.exe` 卸下脚本和插件再装回，文件与原来相同，记录由 exe 重写）。装着时 `tests/menu_actions.py`、`tests/link_g9.py --installed` 和 `tests/accept_release.py`（不带 `--no-daz`）拒绝运行（`tests/_real_daz.py`）。
