# Ferry 第 33 项：登记 `motion` 公共接口

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-17）：AGENTS.md 登记了 `motion` 的公共接口，同日回信 DazBlenderMCP 会话。

## 33. 登记 `motion` 公共接口

- 来源：候选第 18 条；DazBlenderMCP 会话 2026-12-17 来信（它的第 51 项要在 Blender 端加 `apply_motion` 工具）。
- 范围：AGENTS.md “Sibling repositories”的公共接口里加上 `blender/dbb_bridge/motion.py` 的 `load_motion(context, path)` → `(armature, warnings)`、`match_bones(motion, figure)`（`retarget.bone_map` 的结果加 `driven`）、`mapping_of(motion, figure)`、
  `apply_motion(context, motion, figure, mapping=None, in_place=False, frame_start=None, frame_end=None)`（其余关键字参数不承诺）和报告键 `warnings`、`frames`、`first`、`last`、`bones`、`twist_bones`、`keys`、`in_place`、`seconds`（`rigify` 只在转到 Rigify 时有）、`figure_of(obj)`、`MotionError`；改完回信 DazBlenderMCP。不改代码。
- 验收：AGENTS.md ≤ 30000 字节；回信已发。
- 代价：以后改这些名字或返回结构要先告诉 DazBlenderMCP。
- 已完成（2026-12-17）：AGENTS.md 登记了上面的名字（20312 字节），同日回信 DazBlenderMCP 会话，并告诉它本轮的顺序和第 32 项要改 SPEC.md “Mailbox”。
