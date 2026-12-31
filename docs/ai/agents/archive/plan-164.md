# 第 164 项：文档和没用的代码（文4）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

做成的样子：

- README（中英文）、《安装与使用》、《参考》、`CHANGELOG.md`、`SECURITY.md`、`CONTRIBUTING.md` 和问题模板写明还没有发布、只有源码；不装 DAZ SDK 能编出服务程序、交换格式的模块和 Blender 扩展，编不出 DAZ 插件的 DLL。
- `simplify.md` 列的 11 处过时说法改对；`acceptance-transfer.md` 开头加了“改了什么就跑什么”的表；挪走的原文在 [`old-state.md`](old-state.md)。
- `history.md` 的索引只写编号和结果，日期在归档的标题里，提交用 `git log --grep` 找；第 120 项起几条缺的句号补上了。
- 删了没人用的参数、常量和译文。
- 《参考》加了两句：送回 DAZ 前不用先烘焙；Genesis 以外的人物没有试过。

第一次发布时要把这些“还没有发布”的句子去掉，清单在 `plan.md` 的“第一次公开发布”一节。

原来的规划（草稿 2026-12-30 晚经用户确认，已答复 BM）：

1. README（中英文）、《安装与使用》、《参考》、`CHANGELOG.md` 写明“还没有发布，只有源码”，以及不装 DAZ SDK 能编出哪些；`SECURITY.md`、`CONTRIBUTING.md`、问题模板跟着改对。
2. 改掉 `simplify.md` 列的 11 处过时说法；`acceptance-transfer.md` 开头加“改了什么就跑什么”的表；纯历史约 50 行挪进归档；`history.md` 索引的规矩改成和实际一致。
3. 删约 15 行没人用的参数、常量和译文。
4. 《参考》补两句用户常问的：加了 Rigify 骨架，送回 DAZ 前不用先烘焙；Genesis 以外的人物没有试过。

验收：`cargo xtask check`；文档测试通过；归档里能找到挪走的每一段。
