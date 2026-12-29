# 第 124 项：装新版 Blender 不用再找安装包（装1）（2026-12-29 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 提交 `f4cdf62`。`crates/installer/src/server.rs` 的 `keep()`：`.ropeway\server` 里放 `ropeway.exe` 和 `Content`、`daz`、`blender` 三个文件夹；从那里启动时不再复制；包里没有的文件夹，旧的一份删掉。
- 只装互传、不装 AI 服务器时也留着 `ropeway.exe`，所以“装没装服务器”只看安装记录里的 `exe`，不看文件在不在。
- 双击启动时当前文件夹就是它自己所在的文件夹，Windows 不让删，卸载先离开那里（去掉这一步，测试以 os error 32 变红）。
- 卸载时写了 `--blender` 算“只卸一部分”，会留下 `.ropeway`；不写时按安装记录找到两个 Blender。
- 验收：安装程序单元测试 85、`ropeway --test installer` 21；`accept install --only fresh --no-daz` 通过，里面新加三条（先装一个 Blender、删掉发布包、从装好的那份补装第二个、再从那里卸载干净）。没有在真实环境里装过。

原来的范围和验收（从规划挪来）：

安装程序把要装的文件留一份在装好的 `ropeway.exe` 旁边，以后双击它就能给新的 Blender 版本装上或修复。去掉“等有签名的版本”那半句（代码签名 2026-12-07 已决定不做）。

验收：安装程序的单元测试；`accept install --only fresh` 加一步：装好以后删掉解压的包，再给第二个 Blender 版本装上。
