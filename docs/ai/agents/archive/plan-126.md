# 第 126 项：检查和验收瘦身（精4）（2026-12-29 完成）

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

- 提交 `cdf0290`。`cargo xtask check` 同一个 Python 版本只跑一遍；少了任何一个 Blender 仍报错。
- `accept menu`、`accept link --installed`、`accept install` 的 DAZ 部分认得“装的就是本仓库这一份”（`real_daz.rs` 的 `Real`），不再一律退出码 2。用户装的还是 `6875345`，所以这几项要等下次装进去以后才跑得了。
- `daz 11` 删掉，留 `blender 11`：两个走的是同一段服务器代码。`acceptance-ai.md` 的表由 `every_tool_has_its_acceptance` 核对，少一行、写了不存在的验收都会变红。
- 有意留着的：`folded_expression`（只有测试用，但它是三行的外壳）；`dbmcp_tools.dsa` 里和互传脚本重复的 `constrainSetting`、`slashes`（它编在 DLL 里，不能依赖脚本文件夹里的版本；`slashes` 三处的含义也略有不同）；`ropeway diagnose`（用户裁决）。
- 实跑：`UvExport`、`Anim`、`Shape211` 导出和反向核对都通过，`check_shape_g9.py` 两个 Blender 都过；动画的核对见下一条。两个 Blender 各 65 个生成数据脚本，130 次里 128 次过。
- 没过的两次（5.2、5.3 各一次）都是 `test_ifacialmocap_synth.py` 的 `first_recording_steady`：帧没有丢，只是偶尔有一帧晚 1/60 秒，同一份代码连跑三次两次不过、一次过。接收代码这一项没有动，测试量的是实时间隔，受机器负载影响。没有放宽。
- 动画核对 `check_anim_g9.py` 只有 `every_frame` 没过：第 61 帧舌头一个顶点差 0.00105 cm，门槛 0.001。二分到 `1dc2671`（第 95 项）：人物的缩放全程是 1（误差 1e-7 以内）时不再打关键帧。补回这几条，这一帧是 0.00045 cm，全程最大 0.00096。差的只是单精度的最后一位，不是动画变差；代码和门槛都没有动，列为候选 验1。

原来的范围和验收（从规划挪来）：

1. 同一个 Python 版本只跑一遍 Python 测试（5.2 和 5.3 现在都是 3.13）；少了任何一个 Blender 时仍要报错。
2. 删掉再也跑不了的验收步骤（和格式 0.9、0.11 的旧导出程序比较的）；因为装了真实副本而一直退出码 2 的 `accept menu`、`accept link --installed`，改成认得“装的就是本仓库这一份”。
3. 删掉 DazScriptServer 的看守（它 2026-12-07 已经拿掉）；规则“不碰它的设置和令牌”留着。
4. `daz 11` 和 `blender 11` 只留一个；补一张“改了哪个工具，跑哪项验收”的表。
5. 没有人调用的函数、几处重复的小函数、一百多条“从某某文件移植来”的注释。

验收：`cargo xtask check` 退出码 0，记下前后用时；留下的验收各跑过一次。
