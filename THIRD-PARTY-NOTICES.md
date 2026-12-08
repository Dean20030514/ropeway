# 第三方声明

DazBlenderMCP 以 GPL-3.0-or-later 发布（见 `LICENSE`），另加一条 GPLv3 第 7 节附加许可（见 `LICENSE-EXCEPTION.txt`），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。每个源码文件开头都写明许可（SPDX 标识）、版权人和这条附加许可。

## 不随发布包分发的组件

| 组件 | 许可 | 怎么用到 |
|---|---|---|
| DAZ Studio 6（含 DzCore 库） | DAZ 3D 的最终用户许可协议 | DAZ 端插件 `dsp_DazBlenderMCP.dll` 运行时链接 DAZ Studio 的库，由用户自己安装的 DAZ Studio 提供。 |
| DAZ Studio SDK（DS6 SDK 6.26） | DAZ 3D 的 SDK 许可 | 编译插件时只用到 SDK 的头文件和宏，SDK 本身不放进仓库、不随包分发。 |
| Qt 6（Core、Gui、Widgets 等） | LGPL-3.0 | 插件运行时链接 DAZ Studio 自带的 Qt 库，发布包不含 Qt。 |
| Blender 5.2 及以上 | GPL-2.0-or-later（Blender 的 Python API 以 GPL 发布） | Blender 扩展 `dazblender_mcp` 在用户安装的 Blender 里运行，发布包不含 Blender。 |
| Python 3.13 及以上 | PSF License | MCP 服务器和安装脚本只用标准库，由用户安装的 Python（或 Blender 自带的 Python）运行，发布包不含 Python。 |
| DazBlenderBridge | GPL-3.0-or-later | `export_to_blender`、`import_daz_package`、`export_to_daz`、`load_from_blender` 四个工具调用用户另装的 DazBlenderBridge，发布包不含它。 |

## 从 DazBlenderBridge 改写来的代码

以下文件改写自同一作者的 DazBlenderBridge（GPL-3.0-or-later，发布名 Ferry），各文件开头注明了来源，许可声明里另带 Ferry 的版权行：

- `server/dbmcp/mailbox.py`：信箱的写入、在线和认领规则（来自 `src/dbb_format/mailbox.py`）。
- DAZ 端插件的信箱核心 `DbmcpMailbox`（来自 `daz/plugin/src/DbbMailbox.*`，提交 `029c519`）。

仓库里另有几个构建和测试脚本改写自 DazBlenderBridge，不随发布包分发。
