# 第 89 项：升级 Rust 到 1.101，`ropeway.exe` 不再依赖 VC++ 运行库（2026-12-24 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 本机工具链是 1.101.0，10 个 `Cargo.toml` 的 `rust-version` 都改成 1.101。
- `ropeway.exe` 把 C++ 运行库编进去（只在打包时用 `--config` 加 `+crt-static`；DAZ 插件里的静态库必须跟着 `/MD`，`dbb_format` 由带着运行库的 Blender 加载，都不变），大小从 2,187,264 到 2,272,768 字节。根 `Cargo.toml` 的 release 配置加 `trim-paths = "object"`，插件 DLL 和 `dbb_format` 里的编译机路径也没有了。
- 发布检查（`xtask/src/release/mod.rs` 的 `audit`）多两条：三个编译出来的文件里不能有编译机的文件夹（cargo 的包目录、用户文件夹、仓库），`ropeway.exe` 里不能有 `VCRUNTIME140`、`api-ms-win-crt-`。
- 和验收字面的一处差别：exe 里仍有一处 `C:\Users\Public…`，是程序自己用的默认内容库位置，不是编译机的路径，所以检查找的是编译机的文件夹，不是整个 `C:\Users\`。
- 检查：同一天早些时候打的包（`release\Ropeway-0.5.0`）对新检查变红 8 处，重打后变绿；`cargo xtask build-daz-plugin`、`build-release`、`check` 都退出 0。没有在一台没装过 VC++ 运行库的电脑上试过，依据是导入表。

原来的范围和验收（从规划挪来）：

现在的 `ropeway.exe` 依赖 `VCRUNTIME140.dll`，没装过 VC++ 运行库的电脑打不开；文件里还带着编译机的用户路径。1.101（2026-12-24 发布）稳定了去掉路径的 `trim-paths`。

验收：本机工具链和各 `Cargo.toml` 的 `rust-version` 都是 1.101；exe 的导入表里没有 `VCRUNTIME140` 和 `api-ms-win-crt-*`，文件里搜不到 `C:\Users\`，两条都写进发布检查，对现在的 exe 会变红；`cargo xtask check` 和插件编译通过。
