# Ferry 第 5 项：材质还原

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-05，6dad263）。偏离（用户批准）：第二个角色换成 Genesis 3 Female 加 Genevieve 7（“已答复”第 6 条）。

## 5. 材质还原

- 按着色器类型（Iray Uber、PBRSkin、眼睛、睫毛等）而不是材质名识别，转成 Principled BSDF；皮肤次表面、眼睛的透明层、睫毛的透明度单独处理。Blender 提供 OpenPBR 节点后再评估切换。
- 验收：G9 基础角色和一个 G8 角色在固定灯光下的 Iray 与 Cycles/EEVEE 对比图存档；眼睛和睫毛在 Cycles、EEVEE 都不发黑；材质名被改过的角色识别结果不变。（2026-12-05 偏离，用户批准：本机没有 G8 基础角色，第二个角色换成 Genesis 3 Female 加 Genevieve 7，见“已答复”第 6 条。）

## 完成记录

- 第 5 项（2026-12-05）：已完成，本地提交。有一处经用户批准的偏离：验收的第二个角色由 G8 角色换成 Genesis 3 Female 加 Genevieve 7（见“已答复”第 6 条）。
  - 交换格式升到 0.2：包里可以有 `textures/` 文件夹，DAZ 临时目录里的分层贴图（Layered Image Editor 合成的，如 G9 的眼睛，这次 3 张 26.5 MB）由导出端拷进包里；8 位颜色属性改成和其他颜色一样写线性值（0.1 写的是 sRGB）。
  - 识别：`src/dbb_format/material.py` 只看着色器类型（Iray Uber、PBRSkin，其余按通用处理）和参数值，不看材质名，分成薄壁折射、实心玻璃、镂空、皮肤、薄壁透光、不透明 6 类，算出 Principled BSDF 配方；Blender 端 `blender/dbb_bridge/shading.py` 按配方连节点。G9 Laura 的 18 个材质：PBRSkin 皮肤 11、镂空 4、薄壁折射 3；G3F Genevieve 7 的 17 个：Uber 皮肤 10、不透明 3、镂空 2、薄壁折射 1、薄壁透光 1。
  - 皮肤：亮度和次表面尺度按 Iray 的体积参数算。吸收、散射系数照 DS 自带的 Iray Uber、PBRSkin MDL 源文件的定义（只读，没有复制）；底色 = (1 − 透射权重) × 底色贴图 + (1 − w_d)² × K × 透射色²，K 是 Jensen 偶极子的内部漫反射率；次表面尺度取约化平均自由程。第一次实机对比时皮肤比 Iray 亮 3–4 倍（G9）和约 1.8 倍（G3F），G3F 还因为 5 cm 的次表面尺度在眼周、嘴周出暗斑；改后的数值见下。
  - 眼睛：薄壁折射做成透明直通加高光层，Cycles 里不投玻璃阴影，EEVEE 不开光线追踪折射也能看到虹膜。睫毛用镂空透明度。
  - 验收：Iray 由 DS 6.26 脚本在独立实例里渲染，均匀穹顶亮度 0.75，色调映射标定成线性，400 采样。Blender 5.2.3 和 5.3.0 用同样的穹顶和 DAZ 的相机渲染，Cycles 用 OptiX 256 采样、不降噪，EEVEE 64 采样。两个 Blender 版本的比值相差不到 0.01。
    - 对比图（Iray | Cycles | EEVEE；全身、脸、眼睛三个镜头，另加负向对照）存在 `work/daz-runs/20261205-030859-Render/<角色>/compare-<523|530>-*.png`，不提交。
    - 每个材质都分了类，贴图全部找到（含分层贴图）。把每个材质改成另一个材质的名字，配方不变。
    - 穹顶亮度 Blender/Iray 为 0.998。
    - 眼睛镜头里眼睛区域的亮度比（Blender/Iray，各自先除以穹顶亮度）：Cycles G9 1.02、G3F 1.18；EEVEE G9 1.62、G3F 1.57。睫毛：Cycles 1.12、1.42；EEVEE 2.16、2.08。都高于“不发黑”的下限 0.6，眼睛也低于上限 3.0（EEVEE 里折射角膜会发亮）。
    - 皮肤（全身镜头，只记录，不设限）：G9 Cycles 0.92–1.02、EEVEE 1.00–1.04；G3F Cycles 1.17–1.29、EEVEE 1.25–1.40。
    - 负向对照：薄壁折射换成普通 Principled 透射、去掉镂空透明度后，四条检查各至少在一个角色上变红：眼睛 Cycles 0.51（G9）；眼睛 EEVEE 26.0（G9）和 7.4（G3F），都是发亮；睫毛 Cycles 0.31 和 0.14；睫毛 EEVEE 0.56（G3F）。两个新的皮肤单元测试换回旧公式后都失败。
  - 命令见 `live-testing.md`；98 个自测在本机 Python 和 Blender 5.2、5.3 自带的 Python 上都通过。
  - 已知局限：
    - G3F 皮肤比 Iray 亮 1.2–1.3 倍，耳朵约 1.8 倍。Base Color Effect 为 Scatter & Transmit 时漫反射份额用固定亮度 0.3 近似；K 是解析近似，不是 Diffeomorphic PR #127 那样的随机游走。
    - EEVEE 没有光线追踪遮蔽，睫毛、眼窝这些被遮住的地方比 Iray 亮约 1.5–2.2 倍。
    - 对比在基础分辨率（不细分）下做。高光、顶涂、凹凸是近似换算，没有单独和 Iray 对比。
    - OpenPBR 节点只有 Blender 5.4（Alpha）才有，等 5.4 正式版再评估。
