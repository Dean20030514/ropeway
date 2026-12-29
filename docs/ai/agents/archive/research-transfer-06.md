# 调研第三部分第 6 节：JCM 与修正形变（2026-12-05，第 6 项开工前）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

方式同上，全程只读。有一个第三方 GitHub 仓库转载了 DAZ 的 G8/G9 DSF 文件，许可存疑，只用来看公式结构，没有留存，也不进仓库；测试只用本机已装的内容。

DSON 与运行时：

- DSON 公式是 RPN 栈（push、mult、spline_tcb 等），合成规则为“加法段之和 × 乘法段之积”；实际文件写的是 `"stage":"mult"`，不是规范里的 `"multiply"`（[规范](https://docs.daz3d.com/doku.php/public/dson_spec/object_definitions/formula/start)）。载入后变成 ERC 链接：加法段 type 5，乘法段 type 3（官方桥 [#175](https://github.com/daz3d/DazToBlender/issues/175)）。脚本里拿不到段（stage）。
- G9 基础修正（116 个 DSF）有四种写法：线性 `k × 通道` 再夹到 0–1；t=c=b=0 的 TCB 样条；组合（`CTRLMD_*` 修改器相乘）；每个都乘一道 `body_ctrl_basejointcorrectives` 闸门（默认 1）。Flex 肌肉乘 `FlexionAutoStrength`，默认 0，所以基础 G9 上 Flex 修正恒为 0。扭转骨由父骨通道驱动（如 `l_upperarmtwist1.x = -0.75 × l_upperarm.x`）。
- DS 用骨骼欧拉通道的 `getValue()`（含 ERC 和限位）驱动 JCM，不是摆动/扭转分解。G9 的旋转顺序：大腿/小腿/脊柱/颈 YZX，上臂 XYZ，前臂 XZY，脚 ZYX，眼 ZXY。上臂 Y（-110..40）是中间轴，大腿 Z=90 正好是 YZX 的万向节奇点：Blender 端必须按骨骼自己的顺序读欧拉角。

现有工具：

- Diffeomorphic 用 LOCAL_SPACE 加显式欧拉顺序读骨骼，表达式是 smoothstep 叠加或分段线性，限 255 字符；它的 smoothstep 近似对 TCB 最多差 0.117（[#114](https://github.com/Diffeomorphic/import_daz/issues/114)，未修）。转 Rigify 后把驱动改读 ORG/DEF 骨骼并改成 SWING_TWIST_Y，复合旋转下与 DAZ 欧拉不等；映射不到骨骼的驱动被静默删除（`fix.py`）。
- 官方桥写死轴和符号表，DeltaAdd 写成 `x*(scalar+addend)`（错），样条只取两个键、没有 TCB；Rigify 路径同样靠固定表（#151 左右前臂不对称、#175 组合链接递归）。
- 没找到公开的“按姿势采样 DS 再拟合驱动”的做法。本项因此用实测定规则（`tests/daz/probe_erc.dsa`），驱动表达式按样条精确展开，再逐姿势与 DS 对比验收（`docs/ai/agents/platform-facts.md`“Daz: ERC formulas”）。

X（Twitter）：按全局约定只用网页搜索。以下关键词**一条 X 结果都没有**，需要的话请自己在 X 上搜：
`site:x.com genesis 9 jcm blender`、`daz corrective morphs blender rigify`、`diffeomorphic daz importer drivers JCM`、`daz studio ERC formula corrective export`、`daz studio 6 blender`、`daz to blender bridge 2026`、`diffeomorphic blender 5.3`、`daz morph blender sculpt round trip`。
