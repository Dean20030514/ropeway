# 第三方声明

DazBlenderMCP 以 GPL-3.0-or-later 发布（见 `LICENSE`），另加一条 GPLv3 第 7 节附加许可（见 `LICENSE-EXCEPTION.txt`），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。每个源码文件开头都写明许可（SPDX 标识）、版权人和这条附加许可。

## 不随发布包分发的组件

| 组件 | 许可 | 怎么用到 |
|---|---|---|
| DAZ Studio 6（含 DzCore 库） | DAZ 3D 的最终用户许可协议 | DAZ 端插件 `dsp_DazBlenderMCP.dll` 运行时链接 DAZ Studio 的库，由用户自己安装的 DAZ Studio 提供。 |
| DAZ Studio SDK（DS6 SDK 6.26） | DAZ 3D 的 SDK 许可 | 编译插件时只用到 SDK 的头文件和宏，SDK 本身不放进仓库、不随包分发。 |
| Qt 6（Core、Gui、Widgets 等） | LGPL-3.0 | 插件运行时链接 DAZ Studio 自带的 Qt 库，发布包不含 Qt。 |
| Blender 5.2 及以上 | GPL-2.0-or-later（Blender 的 Python API 以 GPL 发布） | Blender 扩展 `dazblender_mcp` 在用户安装的 Blender 里运行，发布包不含 Blender。 |

| DazBlenderBridge | GPL-3.0-or-later | `export_to_blender`、`import_daz_package`、`export_to_daz`、`load_from_blender` 四个工具调用用户另装的 DazBlenderBridge，发布包不含它。 |

## 编进 dbmcp.exe 和 mailbox.pyd 的组件

MCP 服务器和安装程序 `dbmcp.exe`，以及 Blender 扩展里的邮箱模块 `mailbox.pyd`，都用 Rust 写成，编进了 Rust 标准库（MIT OR Apache-2.0）和下列 crate（构建 `mailbox.pyd` 时用到的宏和构建脚本 crate 也列在内）。每个的许可文本在发布包的 `THIRD-PARTY-LICENSES.txt` 里（由 `cargo xtask build-release` 从各 crate 的源码生成；提供 MIT 的按 MIT 分发，许可里用 AND 另加的许可一并附上）。

| crate | 版本 | 许可 |
|---|---|---|
| adler2 | 2.0.1 | 0BSD OR MIT OR Apache-2.0 |
| cfg-if | 1.0.5 | MIT OR Apache-2.0 |
| crc32fast | 1.5.6 | MIT OR Apache-2.0 |
| equivalent | 1.0.3 | Apache-2.0 OR MIT |
| flate2 | 1.1.11 | MIT OR Apache-2.0 |
| foldhash | 0.2.0 | Zlib |
| hashbrown | 0.17.2 | MIT OR Apache-2.0 |
| heck | 0.5.0 | MIT OR Apache-2.0 |
| indexmap | 2.15.0 | Apache-2.0 OR MIT |
| itoa | 1.0.19 | MIT OR Apache-2.0 |
| libc | 0.2.192 | MIT OR Apache-2.0 |
| memchr | 2.8.4 | Unlicense OR MIT |
| miniz_oxide | 0.9.1 | MIT OR Zlib OR Apache-2.0 |
| once_cell | 1.21.4 | MIT OR Apache-2.0 |
| proc-macro2 | 1.0.107 | MIT OR Apache-2.0 |
| pyo3 | 0.30.1 | MIT OR Apache-2.0 |
| pyo3-build-config | 0.30.1 | MIT OR Apache-2.0 |
| pyo3-ffi | 0.30.1 | MIT OR Apache-2.0 |
| pyo3-macros | 0.30.1 | MIT OR Apache-2.0 |
| pyo3-macros-backend | 0.30.1 | MIT OR Apache-2.0 |
| quote | 1.0.47 | MIT OR Apache-2.0 |
| serde_core | 1.0.230 | MIT OR Apache-2.0 |
| serde_json | 1.0.157 | MIT OR Apache-2.0 |
| simd-adler32 | 0.3.10 | MIT |
| syn | 3.0.10 | MIT OR Apache-2.0 |
| target-lexicon | 0.13.6 | Apache-2.0 WITH LLVM-exception |
| unicode-ident | 1.0.27 | (MIT OR Apache-2.0) AND Unicode-3.0 |
| windows-link | 0.101.0 | MIT OR Apache-2.0 |
| windows-sys | 0.101.0 | MIT OR Apache-2.0 |
| zlib-rs | 0.6.10 | Zlib |
| zmij | 1.0.23 | MIT |

## 从 DazBlenderBridge 改写来的代码

以下文件改写自同一作者的 DazBlenderBridge（GPL-3.0-or-later，发布名 Ferry），各文件开头注明了来源，许可声明里另带 Ferry 的版权行：

- `mailbox/src/mailbox.rs` 和 `listener.rs`（编进 `dbmcp.exe` 和随 Blender 扩展分发的 `mailbox.pyd`）：信箱的写入、在线和认领规则（来自它当时的 `src/dbb_format/mailbox.py`，2026-12-18 起它也改成了 Rust，提交 `d49eb15`）。
- DAZ 端插件的信箱核心 `DbmcpMailbox`（来自 `daz/plugin/src/DbbMailbox.*`，提交 `029c519`）。
- DazBlender 根目录的 `crates/win`（编进 `dbmcp.exe`）：Windows 调用（注册表、进程、UAC、事件日志等）。2026-12-18 起两边共用这一份（根目录规划第 57 项），由本项目的 `rust/src/win.rs` 和 Ferry 安装程序、两边 xtask 里的几份合成。

仓库里另有几个构建和测试脚本改写自 DazBlenderBridge，不随发布包分发。
