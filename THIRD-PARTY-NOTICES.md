# 第三方声明

Ropeway（由 Ferry 和 DazBlenderMCP 合成）以 GPL-3.0-or-later 发布（见 `LICENSE`），另加一条 GPLv3 第 7 节附加许可（见 `LICENSE-EXCEPTION-Ferry.txt` 和 `LICENSE-EXCEPTION-DazBlenderMCP.txt`，内容相同，分别对应两部分的代码；仓库里是 `bridge`、`mcp` 文件夹下的 `LICENSE-EXCEPTION.txt`），允许 DAZ 端插件和 DAZ Studio 及其 SDK 链接、一起分发。每个源码文件开头都写明许可（SPDX 标识）、版权人和这条附加许可。

## 不随发布包分发的组件

| 组件 | 许可 | 怎么用到 |
|---|---|---|
| DAZ Studio 6（含 DzCore 库） | DAZ 3D 的最终用户许可协议 | DAZ 端插件 `dsp_Ropeway.dll` 运行时链接 DAZ Studio 的库，由用户自己安装的 DAZ Studio 提供；DAZ 端脚本在 DAZ Studio 里运行。 |
| DAZ Studio SDK（DS6 SDK 6.26） | DAZ 3D 的 SDK 许可 | 编译插件时只用到 SDK 的头文件、导入库和宏，SDK 本身不放进仓库、不随包分发。 |
| Qt 6（Core、Gui、Widgets） | LGPL-3.0 | 插件运行时动态链接 DAZ Studio 自带的 Qt 6 库，发布包不含 Qt，也没有改动 Qt。编译时用的是 Qt 6.10.3 开发包的头文件和工具（moc）。按 LGPL-3.0，你可以换用自己编译的兼容 Qt 库；Qt 的源代码和许可见 https://www.qt.io/licensing 和 https://code.qt.io 。 |
| Blender 5.2 及以上 | GPL-2.0-or-later（Blender 的 Python API 以 GPL 发布） | Blender 扩展 `ropeway` 在用户安装的 Blender 里运行，发布包不含 Blender。 |

## 编进 ropeway.exe、Blender 扩展和 DAZ 插件的组件

安装程序和给 AI 助手用的服务器 `ropeway.exe`、Blender 扩展里的编译模块 `dbb_format`（`dbb_format.pyd` 和 `dbb_format.abi3.so`），以及 DAZ 插件 `dsp_Ropeway.dll` 里的信箱库，都用 Rust 写成，编进了 Rust 标准库（MIT OR Apache-2.0）和下表的 crate（构建 `dbb_format` 时用到的宏和构建脚本 crate 也列在内；三者各只用到其中一部分）。每一项的许可全文在发布包的 `THIRD-PARTY-LICENSES.txt` 里，由 `cargo xtask build-release` 从各 crate 的源码生成（可选 MIT 的按 MIT 分发，许可里用 AND 另加的一并附上）；它也核对这张表和实际编进去的 crate 一致。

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

## 参考过、没有拿代码的项目

- Daz 3D 的 Daz to Blender 桥（daz3d/DazToBlender，Apache-2.0）和 Diffeomorphic DAZ Importer（GPL-2.0-or-later）：材质换算、骨骼和形变的做法只作参考，没有拿它们的代码（`bridge/crates/dbb-format/src/material.rs` 开头注明）。
- ARKit 52 个面捕名字是 Apple ARKit 的公开名称（`ARFaceAnchor.BlendShapeLocation`）；与 Genesis 9 滑块的对应表由本项目自己从 DAZ Studio 导出的数据做出，和 Diffeomorphic 的 `data/facs/genesis9.json`、daz3d/DazToRoblox（Apache-2.0）对照过（`bridge/crates/dbb-format/src/arkit.rs` 开头注明）。
- iFacialMocap 的 UDP 收发格式按其公开说明实现，没有用它的代码。

## DAZ 内容

发布包和仓库里都没有 DAZ 3D 或其他商家的几何体、贴图、形变或 `.duf`/`.dsf` 文件。测试用的样例由本仓库自己的工具生成。
