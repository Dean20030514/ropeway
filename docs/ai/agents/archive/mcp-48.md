# mcp 第 48 项：文件头检查加上 `.rs`

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：文件头检查扩到 `.rs`，改编的写法也认 “Adapted from Ferry's”、跨行和小写；补了 3 个文件的注释（`33193c5`）。
- 验收记录：单元测试和负向对照

## 48. 文件头检查加上 `.rs`（候选 g）

- 现状：`xtask/src/license_headers.rs` 查 `.py`、`.ps1`、`.cpp`、`.h`、`.dsa`、`.js`、`.cmd`、`.def` 和 `CMakeLists.txt`，不查 `.rs`。73 个 `.rs` 第一行都是 SPDX 行；改自 Ferry 的那些在注释里写 “Adapted from Ferry's xtask”、“adapted from DazBlenderBridge's”（小写），规则只认 “Adapted from DazBlenderBridge”，所以查 `.rs` 时它们不算改编，Ferry 的版权行（它们都带了）会被当成多出来的一行。
- 做法：规则认的改编写法加上 “Adapted from Ferry's …” 和小写开头的，检查扩到 `.rs`（前缀 `// `）；按扩了以后的检查改对不上的文件头，只动注释。
- 验收：`cargo xtask check` 通过；负向对照：一个 `.rs` 去掉 SPDX 行、一个改自 Ferry 的去掉 Ferry 版权行、一个没改编的加上 Ferry 版权行，各自变红。
- 做了（2026-12-17）：检查扩到 `.rs`（前缀 `// `）。认改编的方式改成：前 40 行去掉行首的注释符号（`//`、`//!`、`///`、`#`、`;`），连成一行、不分大小写，找 “adapted from DazBlenderBridge” 或 “adapted from Ferry's”，所以跨行（`blender.rs` 的 “Adapted from” 在行末、“Ferry's” 在下一行）和小写开头（`listener.rs`、`mailbox.rs`、`daz_run.rs`、`main.rs`）都认。检查自己的注释改了说法，免得把自己算成改编的。
  扩了以后 73 个 `.rs` 里 70 个已经对，`sha256.rs`、`win.rs`、`zip.rs` 只写了 “Ferry's …”，没写 “Adapted from”，Ferry 的版权行因此成了多出来的一行；三个文件的注释补上 “Adapted from”，只动注释。单元测试加了 `.rs` 的写法、跨行、小写、只提到 Ferry 不算改编，`kept` 加了 `rust/src/main.rs`、`xtask/src/license_headers.rs`。
  - 负向对照（真改文件再还原）：没补注释前 3 个文件变红（151 个源文件里 3 个）；`rust/src/toml.rs` 去掉 SPDX 行、`xtask/src/blender.rs`（跨行的写法）和 `mailbox/src/listener.rs`（小写的写法）去掉 Ferry 版权行、`rust/src/server.rs` 加上 Ferry 版权行，各自退出码 101 并报出那个文件；还原后 `git status` 里这四个文件没有改动。
