# 第 146 项：安装程序的 5 处（审18）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 备份（S4）：`clients::save` 存下整份旧文件，名字 `<原文件名>.bak-<日期>-ropeway`，已有内容不同的就加 `-2`、`-3`，内容相同就不重复存；换掉别的程序的登记时（`replaces`）当天已有备份也要存。结果写明换掉的是谁、存在哪个文件。Claude Code 的 `claude_save` 用同一个函数。
- 没变就不碰（审14）：`servers_json` 比解析后的内容，dsh 用 `dsh_says` 比安装程序写的那几项，都不看排版。没变时不写、不备份、不叫人重开 Claude 桌面版。JSON 文件末尾有没有换行照原样。Claude Code 用它自己的命令，仍然每次重新登记。
- dsh（S8）：它从上到下读列表，关掉服务器的那一条（`id` 加 `disabled`）只对排在它上面的行有效；以前把登记挪到文件末尾，关掉就失效了。现在在原位改，行里自己加的 `env`、`disabled` 都带过来；卸载时连同关掉它的那一条一起删，别人的开关不动。
- Blender（S6）：`uninstall` 的安装记录留下没点名的那些；`missing` 说出记着、现在找不到的。
- 安装记录（S11 后一半）：`env::write_whole` 换文件时会等，配置文件和记录共用。
- 旧代码反证（2026-12-30）：产品代码换回旧的，`tests.rs` 里 6 个新测试全红；换回来 118 个全过。
- 改了三处旧断言，都是上面写明的新行为：JSON 末尾没有换行的照旧没有；登记没变时的那句话；dsh 的登记留在原位。
- 实跑：`cargo test -p dazblender-installer` 118 过，`cargo test -p ropeway --test installer` 21 过，`cargo xtask accept install --only fresh,window --no-daz` PASS（124 秒，记录 `work\install-runs\20261230-003509.json`），真实的登记、Blender 配置、DAZ 插件和脚本都没动。
- 限制：dsh 那部分按它的写法用文件测，没有在真的 dsh 里开关一次。

原来的范围和验收（从规划挪来）：

1. 换掉别的程序的同名登记之前，另存一份含有它的备份，同一天也不例外；消息里点名换掉的是谁（S4）。
2. 登记没有变就不碰文件：Claude 桌面版、Cursor 按解析后的内容比（审14），dsh 也按内容比。
3. dsh：在原来的位置改自己那一行，用户在 dsh 里关掉的服务器更新以后仍是关的；卸载时连同开关那一行一起删（S8，调研发现原因是挪到了文件末尾）。
4. 只卸一个 Blender 时不忘记其余的，找不到的说出来（S6）；写安装记录时也等杀毒软件放手（S11 后一半）。

验收：每条一个 `cargo test -p installer` 的测试；`accept install --only fresh,window --no-daz` 过。
