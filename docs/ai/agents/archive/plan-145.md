# 第 145 项：引擎导出和坏文件（引4、审12）（2026-12-30 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 顶点组：`engine.py` 用了 `sent.group_weights` 却没导入 `sent`，带顶点组的修正形态一导出就是 NameError。新的 `tests/test_names.py` 扫扩展的每个文件，找读得到却没定义的名字。
- 同名材质：`engine_textures.Materials.free_material` 不烘贴图时也用；给 Unreal 的名字又多换掉 `\ * ? < >`。`spec\ENGINE.md` 按 Unreal 5.9 的源码写：第二个会叫 `<名字>_ncl_1`，2025 年底以前的版本才合成一个（读源码，没有试）。
- `Earlier.unread`：读不懂的 `.materials.json` 挡住清理时，结果里点名。叫 `root` 的骨骼在 FBX 和 JSON 里都是 `root_2`。挂在骨骼上的组实例保住原来的偏斜，偏斜丢了会说。
- `json.rs` 的 `DEPTH` = 128：DAZ 自己的文件最深 13 层（量了 3854 个），本项目的包最深 10 层，`serde_json` 也停在 128。
- 超过 63 字节的形变名：`package::read_package` 给出形态键能有的名字（前 54 字节加 `~` 加 SHA-1 前 8 位）；用户自己的雕刻保留原名。
- 复核时多修两处：只更新体形时，新来的长名雕刻会 KeyError（`resend.py`）；AI 工具先用 Python 的 json 读清单，太深时冒出 RecursionError（`ai/transfer.py`）。两条都先看到红。
- 旧代码反证（5.3，2026-12-30）：旧 Rust 让 Blender 栈溢出退出（EXCEPTION_STACK_OVERFLOW）；只把 Python 换回旧的，`test_engine_edges_synth.py` 7 条、`test_long_names_synth.py` 4 条失败；`test_groups_synth.py` 2 条失败。
- 改之后：九个合成测试在 5.2.6、5.3.1 上都过；`cargo test -p dbb-format`、`test_names.py`、`test_language.py` 过。
- 子代理写的两条预期实跑后改了：FBX 里也列出没动、只有法线变了的邻近点（Blender 的导出器如此），只比会动的；只更新体形时本来就有一句“left out: Hat”。
- 限制：没有在 Unity、Unreal 里试；以前导入的人物要重新导入，长名形变才会动；名字超过 63 字节的雕刻在 DAZ 里打的动画没有关键帧。

原来的范围和验收（从规划挪来）：

1. 修正形态带顶点组时照权重导出，不再报错停下（S3）；加一条检查，扫出 Python 里没有定义的名字，这一处就能查出来。
2. `Skin.001` 和 `Skin_001` 换掉字符以后仍是两个名字。`spec\ENGINE.md` 里“Unreal 会合成一个”的说法改掉：5.9 会自己改名，旧版本才会合成。说明里加一句：两个人物导进 Unreal 时各用一个文件夹。
3. 读不懂的 `.materials.json` 挡住清理旧图时说一句；叫 `root` 的骨骼和组导出的两处小错（旧报告第 18、19 行）。
4. 嵌套太深的 JSON 报一句话，不让 Blender 退出；超过 63 字节的形变名字在 Blender 里照样能动。

验收：每条一个合成测试；一半权重的顶点组导出后，偏移是手算的值；2 万层的 JSON 在两个版本的 Blender 里只报错。
