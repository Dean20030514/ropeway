# 规划

> 状态：**已确认（2026-12-04）**，用户在对话里确认（“确认，开始第 1 项”）。同日起草，并写入用户对 4 个问题的答复。

内容来自用户 2026-12-04 在对话里的要求和选择（做 DAZ→Blender、Blender→DAZ 两个插件，两个同时起步，一个仓库放两个），以及同日的调研（`docs/调研-2026-12.md`）。没有用户原话支撑的地方写成文末的待答问题。

## 目标

1. 在 DAZ Studio 6 和 Blender 5.x 之间双向传递内容：DAZ→Blender 带过去角色、骨骼、权重、姿势、形变和材质；Blender→DAZ 带回形变、姿势，以后再加道具和服装。
2. 两个方向共用一种交换格式。DAZ→Blender 时保留 DAZ 的原始顶点顺序和角色身份，Blender→DAZ 回传前据此校验，从根上避免“geometry did not match”。
3. 跟得上版本：不依赖 Alpha 版的 DS6 C++ SDK；每个规划项都在当前支持的 DAZ 和 Blender 版本上实测。（2026-12-05 改，用户批准，见“已答复”第 8 条：DAZ 端的本机通道用一个自己写的小 C++ 插件，依赖 DS6 SDK；导出、载入等其余功能仍是 DAZ Script，插件没装或加载失败时照常走文件交换。）
4. 准确性对照 DS 来测：同一场景、同一姿势下，DS 算出的顶点、骨骼和形变值与 Blender 里的逐项比较，误差有明确上限。
5. 尊重 DAZ 内容的许可：只输出依赖原角色的增量（.dsf 形变、.duf 预设），不打包 DAZ 网格，不把用户内容发到任何云服务。

## 现状（2026-12-05）

- 没有 Git remote，提交都在本地。
- 第 1、2 项于 2026-12-05 本地提交（e6ae940）。
- 第 3 项（2026-12-05）：已完成，本地提交（3dc2b24），验收口径经用户确认（见“已答复”第 5 条）。
  - DAZ 端：导出模块 `daz/Scripts/DazBlenderBridge/dbb_export.js`，菜单脚本 `Send to Blender.dsa`（对话框选文件夹和要导出成形态键的形变，记住设置；别的脚本可传参跳过对话框）。G9 加一件衣服导出一次约 4–5 秒，大部分花在写 JSON（约 30 MB）。
  - Blender 端：扩展 `blender/dbb_bridge`（File > Import > Daz Exchange Package），导入同一包约 0.6 秒；`python -I tools/build_blender_ext.py --zip` 校验并打包通过。
  - 验收（G9 基础角色加 G9 Base Shirt，连同 G9 自带的睫毛、泪膜、眼球、口腔、眉毛 5 个跟随物体；Blender 5.2.3 和 5.3.0 结果相同，限值 0.001 cm）：顶点数全部一致；静止形状最大误差 4.4e-5 cm；5 个形变值为 1 时最大 4.4e-5 cm；3 个姿势下 138 根骨骼的头和末端点最大 5.6e-5 cm；DS 与 Blender 同一相机的截图并排存在 `work/daz-runs/<时间>-Export/`（不提交）。命令：`tests/daz/export_g9.dsa` 加 `tests/blender/check_g9.py`（见 `live-testing.md`）。
  - 摆姿势后的顶点差到 0.42 cm，主要因为 JCM 没导出（第 6 项）；DAZ 双四元数蒙皮和 Blender 保持体积蒙皮的差别没有单独量过。
  - 新发现：DAZ 的 auto-follow 投影形变在事件循环里才生成，导出前先 `processEvents()`，并把要导出的形变拨到 1 让 DAZ 生成后再拨回（跟随物体上会留下这些 auto-follow 形变，DAZ 自己拨滑块时也会加）。G9 载入时眼球有 ERC 驱动的 ±3° 会聚，连带眼睑矫正形变，静止形状按"骨骼通道原始值为 0"量，保留这部分。
  - 已知局限：修正形变不随姿势变（第 6 项）；材质只接基础通道（第 5 项），DAZ 临时目录里的分层贴图（如眼睛）导入时找不到会提示；Blended 蒙皮按双四元数近似；Geograft、隐藏面、挂在骨骼上的道具、`inherits_scale` 都还没处理。
- 第 4 项（2026-12-05）：已完成，本地提交，没有偏离规划。
  - Blender 端：File > Export > Daz Morph and Pose（`blender/dbb_bridge/exporter.py`）。选一个形态键写成 .dsf 形变（名字由形态键名换成字母数字下划线，滑块标签就是形态键名，默认分组 `/Morphs/DazBlenderBridge`），当前姿势写成 .duf 姿势预设（角色的全部骨骼、每根 10 个通道），写到用户选的内容目录，同时在内容目录外写一个 blender_to_daz 交换包列出这些文件。内容目录在设置里记住。导出前在编辑/雕刻模式下也会先切回物体模式，读到的是最新改动。
  - 拒绝导出且不写任何文件的情况：顶点数变了（多了按细分级数推算并提示“像是应用了 N 级细分”，少了提示删点/减面/重构网格）、顶点数相同但面或顶点顺序变了（导入时记下拓扑指纹，导出时比对）、多级精度修改器、动态拓扑、名字和 DAZ 已有形变重名、形态键没有移动任何顶点、交换包放在内容目录里。
  - DAZ 端：模块 `daz/Scripts/DazBlenderBridge/dbb_import.js` 和菜单脚本 `Load from Blender.dsa`（选交换包的 manifest.json，记住上次的位置）。新形变经交换包里一个小加载器 .duf 挂到场景里对应的角色上（按几何资产匹配；有多个时用选中的那个），出现滑块；同一形变再次导出后重新载入时就地替换增量；姿势先套预设，再逐通道校正到预设的值（锁定通道临时解锁，ERC 加上去的部分扣掉，被限位挡住的列在提示里）。
  - 验收（G9，源角色是第 3 项导出的 pose1 包；Blender 5.2.3 和 5.3.0 各导出一个包，在同一个独立 DAZ 实例里先后载入）：形变值为 1 时 712 个被移动的顶点与 Blender 形态键最大相差 2.3e-5 cm（限值 0.001 cm），其余顶点不动；滑块标签、分组、范围 0–1、取值 0.8 都对；138 根骨骼旋转最大相差 9.3e-6°（限值 0.1°），骨骼头部最大 3.1e-5 cm，预设里 1380 个通道全部到位；同一包再载入一次时形变就地替换（仍是一个修改器）。G9 网格倒排顶点顺序、删一个点都被拒绝，提示写明原因，没有写文件；DAZ 端对顶点数不符和场景里没有对应角色的形变也拒绝，什么都不载入。测试全程没有往用户素材库写东西，`work/` 也不是 DAZ 的内容目录。命令见 `live-testing.md`。
  - 比对脚本做过负向对照：增量偏 0.002 cm、某根骨骼多转 0.15°、骨骼头移 0.02 cm、缺少拒收提示、分组改错，都会判失败。
  - 第 1 项写出的 .dsf/.duf 这次在 DS 里实际载入过：.dsf 场景实例的 id 原来和资产 id 相同，DAZ 报“Duplicate id”，已改成 DAZ 自带文件的 `<名字>-1`。
  - 已知局限：内容目录没有加进 DAZ 的内容目录管理器时，形变只在当前场景有效，下次载入角色不会自动带上（载入时会提示）；保存场景后再打开的情况没有测。直接在内容库里双击姿势预设（不经 Load from Blender）时，ERC 驱动的通道（G9 眼球会聚）会多出一份。比例类形变不会移动关节（DAZ 里要另做 Adjust Rigging to Shape）。衣服等跟随物体自带的骨骼（如口腔的舌头）不进姿势预设。超出 DAZ 限位的通道只提示，不关限位。不支持 HD 形变。别的脚本经 `DzScript.execute()` 调用菜单脚本时拿不到返回的报告（DS 6.26 的 `result()` 是 null），要报告的直接调用模块。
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
- 第 6 项（2026-12-05）：已完成，本地提交。有一处经用户批准的偏离：只重建随姿势变化的修正，表情滑块固定成常量，可调滑块移到后面的规划项；另加 Rigify 控制骨架（见规划项第 6 条和“已答复”第 7 条）。
  - 交换格式升到 0.3：角色带上 `controls`（DAZ 的 ERC 公式图，只含姿势能影响到的部分）和 `driven_channels`，修正形变是 `kind` 为 `corrective` 的形变，不计入静止形状。公式规则在 DS 6.26 实测：值 = clamp((原始值 + Σ加法输入) × Π乘法输入, 最小, 最大)，TCB 样条按两端斜率 0 的 Hermite 分段（`format/SPEC.md` “Controls”，`src/dbb_format/formula.py`）。
  - DAZ 端：导出模块读出公式图，G9 上 115 个修正形变、30 个随姿势变的骨骼通道（扭转骨、跖骨、眼睑、胸肌）。表情、身材滑块驱动的 316 个通道按导出时的值写成常量。G9 加一件衣服导出约 15 秒（第 3 项时 4–5 秒），多出的大部分是让 DAZ 为衣服生成修正形变的 auto-follow（8.7 秒）。
  - Blender 端：导入时给修正形变的形态键和被驱动的骨骼通道加驱动，全部是简单表达式（不跑 Python，不需要信任脚本），最长 243 个字符（Blender 超过 255 会静默截断，导入时检查）。新命令“物体 > 添加 Rigify 控制骨架 (Daz)”：由 G9 骨骼生成 metarig 再生成 Rigify（躯干、四肢、手指、头颈），63 根 DAZ 骨骼经辅助骨跟随，其余（扭转骨、跖骨、脚趾、胸肌、脸、眼睛）跟父骨骼和驱动走。
  - 验收（Blender 5.2.3 和 5.3.0 结果相同，DS 6.26 独立实例）：在 Blender 里摆姿势、记下 DAZ 通道和每个修正值，再把通道套到 DAZ 的 G9 上读 DAZ 自己算的值。原生骨骼 31 个姿势（16 个随机、3 个中间轴过 90°、12 个落在样条关键点上），Rigify 24 个姿势（控制器随机旋转、IK 目标随机移动、IK/FK 随机切换），每个姿势比 115 个修正形变和 30 个驱动通道。全部在 0.001 以内：修正形变最差 9.3e-5（Rigify），驱动通道按角度的相对值算，最差是 18.67° 处差 0.0013°。DAZ 里原生姿势有 111 个修正形变超过 0.05，Rigify 姿势有 97 个，都真正被拨动了。
  - 第 3 项留下的摆姿势后顶点误差（见“已答复”第 5 条）：用 0.3 格式重新导出第 3 项的包后，pose1 下 G9 顶点与 DS 最大相差 8.6e-5 cm（第 3 项时 0.42 cm），第 3 项其余检查照常通过。第 4 项的 Blender→DAZ 验收也用新包重跑，结果与第 4 项时相同（形变增量 2.3e-5 cm，骨骼旋转 9.3e-6°，1380 个通道全部到位，拒收检查都对）。
  - 负向对照：姿势错位配对后最大差 70.8（原生）和 42.7（Rigify），判失败；合成测试里去掉修正驱动，顶点差 0.58 cm，去掉骨骼驱动差 0.73 cm，都判失败。
  - 第一次实测没过，查到两处已修好：(1) G9 眼睛的 Y 轴有非姿势 ERC 加的 ∓3°，比对脚本按 `Load from Blender` 的做法调原始值，让通道显示值等于目标；(2) Rigify 姿势下 Blender 驱动读到的欧拉角和导出器算的不是同一组解（Auto 模式取离骨骼自身欧拉角最近的那组，中间角可以过 90°），导出器改成按同一规则选解（`rotation.channels_near`），Blender→DAZ 的姿势预设也因此在上臂抬过 90° 时原样带回。
  - 命令见 `live-testing.md`；128 个自测在本机 Python 上通过，`tools/check.py` 另在 Blender 5.2、5.3 自带的 Python 上跑。
  - 已知局限：
    - DAZ 的关节限位没有导出，Blender 里超出限位的姿势会把修正形变拨得比 DAZ 允许的更远（验收时 DAZ 端关掉了限位和锁定）。
    - 表情滑块是常量，在 Blender 里调不了（后面的规划项）。
    - Rigify 下手腕扭转经一个只复制手部 Y 轴扭转（YXZ 分解）的约束交给 DAZ 前臂，再由驱动分给扭转骨，是近似；它影响姿势看起来怎样，不影响修正值和 DAZ 的一致性。
    - 部分 G9 Flex 肌肉形变 DAZ 会读成公式的两倍（见 `live-testing.md`），基础 G9 上它们都是 0。
- 第 7 项（2026-12-05）：已完成，两个方向都是一键。通道是本机信箱加自己写的 C++ 插件（见规划项第 7 条和“已答复”第 8 条）。
  - 实测：DS 6.26 里 `DzTimer` 只在脚本运行期间触发，脚本返回后不再触发（`tests/daz/probe_timer.dsa`）。不返回的脚本循环（`processEvents()` 加 `sleep(20)`）12 秒里跑了 409 轮，最长间隔 58 ms；信箱里的请求文件在下一轮就被发现；循环期间能执行别的脚本。`DzHttpHelper` 存在，连接被拒时 37 ms 内返回错误（`tests/daz/probe_resident.dsa`）。
  - 已做：信箱规格（`format/SPEC.md`“Mailbox”，信箱格式 0.1）和 Python 参考实现 `src/dbb_format/mailbox.py`；Blender 端默认开着“监听 DAZ Studio”，3D 视图侧栏 Daz 页有监听开关、状态和“发送到 Daz”按钮；DAZ 端 `dbb_link.js`，“Send to Blender”在 Blender 监听时让它马上导入，“Load from Blender”有待载入的包时先问要不要载入它，不弹文件框。
  - 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 各一轮，`tests/link_g9.py`）：DAZ 一键发给 Blender，Blender 导入 G9 并回执（含导出约 11–13 秒）；Blender 雕刻、改姿势后点“发送到 Daz”，DAZ 点 Load from Blender 直接载入（约 0.3 秒）。结果与第 4 项相同：形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm，1380 个通道全部到位，唯一的提示是“不是内容目录”。没人监听、在线状态过期时提示“Blender 没在监听”且什么都不写；有在线状态却没人认领时 10 秒后撤回（测试里 3 秒）；超过一天的请求和名字不对的文件原样不动；默认信箱在系统临时目录，两端一致。
  - 负向对照：认领改成复制（非原子）后信箱单元测试 2 个失败；把一轮结果的形变增量改 0.1 mm、骨骼转 0.2°、回执改成失败、撤回改成未撤回，检查都判失败。
  - 插件的信箱核心（`daz/plugin/src/DbbMailbox.*`，只用 Qt Core，不依赖 SDK）已写好：在线状态、按时间排序的待处理请求、原子认领（`MoveFileExW` 不覆盖）、回执。`python -I tools/build_daz_plugin.py` 用 VS 2026 和 Qt 6.10.3 编译并跑 10 个单元测试，测试写出的在线状态和回执再过一遍 Python 校验器。负向对照：认领改成可覆盖后 `claimOnce` 失败；样例去掉 pid、时间去掉 Z、id 为 `..`、留下 .tmp，校验都报错。
  - DAZ 插件 `dsp_DazBlenderBridge.dll`（`daz/plugin/src/DbbPlugin.cpp`，DS6 SDK 6.26.2026.27900，用户用 DIM 装在公共素材库，只读引用、不进仓库）：每 0.5 秒看一次收件箱，每 5 秒刷新在线状态；有弹窗、忙碌光标或正在渲染时不动；认领后运行 Load from Blender（`{claimed, mailbox}`），脚本没写回执就由插件回一个失败；找不到 Load from Blender.dsa 时不写在线状态、不认领，请求留给手动载入。已装进 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`（用户长期同意）。用户真实 DAZ 的素材库里没装本仓库的脚本，所以真实 DAZ 里插件只记一行“started”，不监听。
  - 验收（插件，`tests/link_g9.py --plugin`，DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 各一轮）：Blender 点“发送到 Daz”，插件认领并载入，按钮 0.4–0.8 秒内拿到回执（“loaded”），DAZ 载入 0.2–0.3 秒，测试脚本没点 Load from Blender。结果与第 4 项相同：形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm，1380 个通道全部到位。插件的在线状态通过规格校验；超过一天的请求和名字不对的文件原样不动；DAZ 关闭时插件停止监听并删掉在线状态。不带 `--plugin` 时插件被 `daz_run.ps1` 压住（只记“started”），Blender 发送状态为“pending”，Load from Blender 照常载入，同样全部通过。
  - 负向对照：插件模式下发送状态、在线状态的检查在不带插件的那轮数据上都会失败；把结果里 DAZ 实例看到的 `DBB_MAILBOX` 改成共享信箱，`default_is_test_mailbox` 判失败。
  - 实测：DAZ 的日志有缓冲，进程被结束时最后几分钟的日志会丢，所以插件每写一行就 `flushLogBuffer()`。
  - 2026-12-05 修正（第 7 项完成后的修复，不属于第 8 项；用户经主会话发起）：认领和撤回改成独占创建标记文件，信箱格式升 0.2。
    - 原因：0.1 认领靠改名（`<id>.json` → `<id>.json.claimed`）、撤回靠删除，在 Windows 上都不排他，两个接收方可能载入同一个包，发送方也可能撤回已被认领的请求。DazBlenderMCP 会话先测出（2000 次里同一文件两次改名都成功 940–1250 次，改名和删除都成功 23–33 次）；本仓库旧代码实测（NTFS，两个线程同时操作同一请求，各 1000 次）：Python `os.rename` 两个都成功 980 次，认领和撤回都成功 57 次；C++ `MoveFileExW` 1000 次全部两个都成功。
    - 改法（`format/SPEC.md`“Mailbox”“Versions”）：认领和撤回都改成独占创建空标记 `<id>.claim`（Python `O_CREAT|O_EXCL`，C++ `CreateFileW` 的 `CREATE_NEW`，DAZ Script `DzFile.open(0x0040 | DzFile.WriteOnly)`，即 `QIODevice::NewOnly`），只有一方建得成；请求留在原处，回执写完后先删请求再删标记；接收方跳过有标记的请求；标记存在或请求已不在都算已认领。规则与 DazBlenderMCP 的 M7/M9 相同。0.1 的发送方会删掉 0.2 接收方正在处理的请求，两版不能共用信箱，所以升版本，互不读对方的消息。
    - 另外 `tools/daz_run.ps1` 给独立实例的 DAZ 设 `DBMCP_MAILBOX`（运行文件夹下的 `dbmcp-mailbox`）和 `DBMCP_LISTEN=0`，DazBlenderMCP 的插件（本机还没装）在本仓库的测试实例里不碰用户的 MCP 信箱，也不监听；`DBB_MAILBOX`、`DBB_SCRIPTS` 的含义不变。
    - 验收：新加的并发测试（`tests/test_mailbox.py` 的认领对认领、认领对撤回，`DbbMailboxTest::claimRace`）在旧代码上失败（数字同上），改后通过；负向对照：标记不带 `O_EXCL` 创建时，1000 次里两个都成功 1000 次和 837 次。`tools/check.py` 的 143 个自测在三个 Python 上通过；插件带 SDK 编译，11 个 C++ 测试通过，新 DLL 已装进插件目录（哈希与构建一致）。实机（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0）：`tests/link_g9.py --plugin` 52 项检查全过，插件认领并载入（DAZ 载入 0.24–0.25 秒），形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm；新的 `claimMarker` 检查证实 DAZ Script 的 NewOnly 标记独占（第二次认领、撤回已认领的请求都失败，撤回后的请求认领不到，信箱不留文件），DAZ 看到了 `DBMCP_LISTEN=0`。不带插件的 `tests/link_g9.py` 51 项全过：Load from Blender 由 DAZ Script 认领 Blender 的请求并载入（0.20–0.29 秒），误差与上面相同。两轮后独立实例的文件夹和注册表键都已删除，`RecentFiles.txt` 被改后已还原，DazScriptServer 的设置和令牌文件不变。
    - 影响：DazBlenderMCP 复制了 `daz/plugin/src/DbbMailbox.*`（`claim()` 改为返回请求本身的路径、请求留在原处，新增 `markerPath()`、`finish()`，`kClaimed` 换成 `kClaim`，`kVersion` 为 0.2），它的 `protocol/SPEC.md`“Relation to DazBlenderBridge”里“改名认领、删除撤回”的说法随之过时。
- 第 8 项（2026-12-05）：范围、子项、顺序和验收已确认（“已答复”第 9、10 条）。开工前调研见 `docs/调研-2026-12.md` 第 8 节。
  - 8.1 Geograft 与隐藏面：已完成，本地提交。交换格式升 0.4（`Object.graft`、Graft 记录、规则 16）。DAZ 端导出顶点配对和隐藏面；Blender 端宿主和 Geograft 仍是两个物体，宿主上加几何节点修改器“Daz Geografts”（在骨架之后、细分之前）把 Geograft 焊进来：配对顶点取宿主的位置，隐藏面去掉，接缝按一个网格算法线和细分，Geograft 物体隐藏；回传时宿主和 Geograft 各写一个同名形变（同一文件夹里文件名加物体名），DAZ 一次载入。
  - 验收中发现并补上的缺口（第 6 项只覆盖了 G9 自己的修正形变）：衣服自带的随姿势修正形变（G9 Base Shorts 的 `body_cbs_thigh_z24n_l` 等 4 个，G9 上没有）原先不导出，摆姿势后短裤与 DS 差到 0.45 cm。现在跟随物体也导出自己的修正形变公式，Blender 端给它们加驱动；跟随物体的同名形变改为跟随它直接贴合的对象（Geograft 跟衣服、衣服跟身体，规格规则 13 本来这样写，导入器原先一律跟根角色）。
  - 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 结果相同，限值 0.001 cm）：隐藏的面与 DS 一致（眼窝 398 个，短裤 0 个）；静止和 3 个随机姿势（10°、30°、45° 加髋部平移）下焊接网格的顶点与 DS 焊接网格最大相差 1.3e-4 cm（眼窝）、5.7e-5 cm（短裤），面一致，配对顶点在宿主顶点上；接缝顶点法线与焊成一个网格后算出的最大差 0.06°。跨接缝的形变（宿主和 Geograft 各一个 3 cm 范围、0.4 cm 的凸起）回 DAZ 后，DS 焊接网格的移动与 Blender 最大相差 3.8e-5 cm（眼窝 3426 个顶点）、1.1e-5 cm（短裤 364 个）；两个形变拨回 0 后回到载入前的形状。
  - 负向对照：宿主单独（不焊接）时接缝法线差 54°–166°；去掉宿主或 Geograft 任一侧的移动，回传误差 0.4 cm；补修正形变前的那轮短裤 0.45 cm；合成样例里关掉跟随物体的修正驱动、关掉回传时对 Geograft 的顶点校验，对应检查都失败。
  - 8.2 头发，外壳部分：已完成，本地提交。交换格式升 0.5（`Object.shell`、Shell 记录、规则 17）。DAZ 端导出外壳的目标、偏移、每个目标材质对应的外壳材质（隐藏的为 null）和目标面组的显示开关；Blender 端外壳是空网格物体加几何节点修改器“Daz Shell”：取目标变形后的网格，沿法线推出偏移，去掉材质或面组被隐藏的面，换上外壳的材质。验收按 2026-12-05 改过的口径（见规划项 8.2 和“已答复”第 11 条）：BJ Shaved Hair V3（G9 上）和卡通头发描边（头发上），静止和 3 个随机姿势下，Blender 5.2.3 和 5.3.0 结果相同；面数与 DS 画出的面一致（剃发要同时看材质和面组），顶点数一致，最大误差 0.0094 cm（偏移 0.005）、0.195 cm（偏移 0.1），中位误差 7e-5–1e-4 cm、0.0016–0.0017 cm。
  - 8.2 头发，卡片头发材质：已完成，本地提交。识别 Daz 的（Blended）Dual Lobe Hair，按它的 MDL 做成两层着色的光泽（高光层、头发层）叠在半漫反射半透射的底层上，再按镂空混透明，发根到发梢的颜色按 Daz 的 bias/gain 曲线取平均；有透明材质时 Cycles 透明反弹至少 32。Iray 对比（Mavick、Eirgrid、BJ Shaved Hair V3，脸、背后两个镜头，Blender 5.2.3 和 5.3.0 结果相同）：头发区域亮度比 Cycles 0.99–1.24，EEVEE 1.13–2.49，都在 0.6–3.0 内；改之前 Mavick 是 Cycles 2.43–4.29、EEVEE 5.89–10.6。EEVEE 下层层发片之间不互相遮挡穹顶光，卡片头发偏亮偏平（Mavick 单个材质最高 4.8）。对比图在 `work/daz-runs/20261205-102830-Render/<头发>/compare-<523|530>-*.png`，不提交。
  - 8.2 头发，dForce 生成头发：已完成，本地提交。交换格式升 0.6（`Object.strands`、Strands 记录、规则 18、二进制 `strands/<id>.bin`）。DAZ 端在静止姿势下打开渲染发丝预览，读 DS 画出的渲染发丝写成二进制（Pixie：174040 根、324 万点、39.6 MB，约 8–11 s）；Blender 端建 Hair Curves（POLY，半径按材质的 Line Start/End Width (mm)，材质在 Cycles 和 EEVEE 里共用卡片头发那套表面节点；原为 Cycles 用 Principled Hair BSDF，2026-12-05 按渲染对比改掉，见“已答复”第 11 条），每根发丝绑到发帽细分前离发根最近的三角形，几何节点修改器“Daz Strands”随发帽的姿势和形变带动。验收（G9 加 Pixie，Blender 5.2.3 和 5.3.0 结果相同）：发丝数、每根点数、材质分组、宽度与 DS 一致；静止时所有点最大误差 0.00004 cm；3 个姿势下发根误差中位 0.00005 cm、99% 在 0.015–0.043 cm、最大 0.075–0.36 cm，按 2026-12-05 放宽的口径通过（见规划项 8.2 和“已答复”第 11 条）。导入约 1.8 s（发丝 0.64 s）。渲染对比见下两条。
  - 8.2 头发，Strand-Based Hair：导出、导入和位置验收已完成，本地提交；渲染对比见下一条。交换格式不变（同样写成 Strands 记录，`surface` 是它套上的角色）。DAZ 端读取时临时打开“Preview PR Hairs”、把渲染线的边数设为 1，处理一次事件后从缓存读出折线（默认 3 边时 DS 给的是管子或空缓存），读完放回原值；材质宽度的标签不带 “(mm)”，Blender 端两种标签都认。验收（随样本载入的 Genesis 8 Female 加 G8F Strand-Based Hair Mohawk，按原口径，Blender 5.2.3 和 5.3.0 结果相同）：29790 根、280909 点、材质分组和宽度与 DS 一致；静止时所有点最大误差 0.00004 cm；3 个姿势下所有发根最大误差 0.00013 cm（限值 0.05 cm）。导入约 0.9 s（发丝 0.13 s）。
  - 8.2 发丝的渲染对比：已完成，本地提交（2026-12-05）。按用户选的做法（见“已答复”第 11 条）：发丝在 Cycles 和 EEVEE 里共用按 Daz MDL 近似的表面节点，导入发丝时打开 EEVEE 的屏幕空间光线追踪；渲染对比里“Cycles 透明反弹至少 32”只在导入带镂空材质时检查，带发丝时检查导入打开了 EEVEE 光线追踪。Iray 对比（`tests/daz/make_render_job.py --set strands`；这轮还带着 Mavick；脸、背后两个镜头；Blender 5.2.3 和 5.3.0 结果相同；图在 `work/daz-runs/20261205-113712-Render/<头发>/compare-<523|530>-*.png`，不提交）：头发区域亮度比 Pixie Cycles 1.13–1.18、EEVEE 0.87–1.00，Mohawk Cycles 1.69、EEVEE 1.53–2.20，Mavick Cycles 1.03–1.11、EEVEE 2.34–2.49，都在 0.6–3.0 内。负向对照：按原做法着色（Cycles 用 Principled Hair BSDF 接 Daz 的颜色，EEVEE 不开光线追踪），Pixie Cycles 2.82–3.52（背后超出），Mohawk EEVEE 4.47–5.41（超出），Mohawk 在 Cycles 里发红；Mavick 在原有两种对照下都不超出（卡片头发的对照靠 Eirgrid、剃发，见卡片头发那条）。
  - 8.3 HD 形变，DAZ→Blender：已完成，本地提交（2026-12-05）；Blender→DAZ（烘焙贴图）见后面两条。交换格式升 0.7（`Object.hd`、HD 记录、规则 19、二进制 `hd/<id>.bin`）。DAZ 端在“Send to Blender”勾“Export HD detail”（默认不勾，记住选择）时，对开着 HD 形变的物体在静止姿势下切到 High Resolution、细分级数取开着的 HD 形变的最高级，处理一次事件后读缓存网格（DS 只在事件循环里细分），按记录的 `world_matrix` 换回物体空间写成二进制，读完放回分辨率、细分级数（存取自身值，G9 的渲染级数有 ERC 加的 1）和姿势。DS 的细分顶点顺序是 OpenSubdiv 的均匀细分顺序，在 G9 的 1–3 级逐面核对过（`src/dbb_format/subd.py`、`tests/daz/check_hd_order.py`）。Blender 端在骨架之后加多级精度修改器“Daz HD”细分到该级，在导入最后把骨架临时放回静止姿势，用 `multires_reshape` 按 Blender 自己的细分顺序（`subd.blender_order()`）把形状套上去；基础网格不变，第 4 项的形变回传照常可用（检查放行“Daz HD”，别的多级精度修改器照旧拒收，回传时提示多级精度上的雕刻不写出）。挂了 Geograft 的宿主、发丝绑着的物体不套 HD（多级精度前面不能有几何节点），照旧加细分修改器并提示。
  - 8.3 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 结果相同，`tests/daz/export_hd.dsa` + `tests/blender/check_hd.py`，run 20261205-222029-Hd）：测试素材是 G9 基础角色自带的两个 HD 形变（`body_bs_Navel_HD3`、`head_bs_MouthRealism_HD3`，都到 3 级），规划写的是“如 Laura G9”，本机按带 HD 的 G9 角色验收。细分后顶点数一致（1610192）；Blender 细分出的面经顺序表换号后与 DS 的面完全相同；多级精度最高级与 DS 最大相差 0.0000358 cm（限值 0.001），G9 Mouth 同为 0.0000358 cm；导出时角色处在随机姿势、或角色节点平移 50 cm 并转 30°，写出的点与原位静止时相差不超过 0.000107 cm（float32 世界坐标的舍入）；HD 形变全关时不写 HD 记录；DAZ 的分辨率、细分级数和姿势导出后复原。改了基础网格拓扑照旧拒收（`tests/blender/test_export_synth.py` 的拒收检查不变）。时间和大小：G9 的 HD 文件 19.3 MB（加 Mouth 3.8 MB），整包导出 13.8–15.9 s（其中 HD 5.2–7.4 s）；Blender 导入 8.7 s（多级精度细分 4.1 s、套形状 3.6 s，顺序表 1.0 s）。
  - 8.3 负向对照：Blender 自己的 Catmull-Clark（细分修改器 3 级、不用极限面）与 DS 的 HD 点最大相差 4.9 cm、638093 个点超过 0.001 cm；DS 里 HD 形变开和关，3 级网格上 20153 个顶点移动超过 0.0001 cm、最大 1.09 cm；合成样例里把 Blender 的边全部反向，面对不上；在姿势下套形状，回到静止时差 6.8 cm。
  - 8.3 Blender→DAZ（烘焙贴图）：已完成，本地提交（2026-12-05）。交换格式仍是 0.7（未发布，并入）：回传资产新增 `displacement` 类型（`material`、`displacement_min/max`、`detail_level`，规则 20），贴图是 16 位灰度 PNG（`src/dbb_format/png.py`），写到内容目录 `Runtime/Textures/<作者>/<角色>/`，文件名带时间。Blender 端导出对话框有多级精度修改器时显示“Bake Sculpted Detail”和贴图尺寸（512–4096，默认 2048；用户自己加的多级精度默认勾上，导入带的“Daz HD”默认不勾）；`bake.py` 在静止姿势、形态键取导入时的值（新加的形态键取 0，它们照旧走形变）下，量雕刻后最高级与参照形状沿参照法线的差，按材质光栅化成贴图（UV 取各材质所在 UDIM 格内的位置）。参照形状：带“Daz HD”时用交换包里 DS 自己的 HD 点，所以 DAZ 原有的 HD 细节不会重复烘进去；用户自己的多级精度用 Blender 的细分（细分修改器、极限面，与多级精度未雕刻时相差 1.3e-7 cm）。DAZ 端“Load from Blender”把贴图接到该材质 Iray Uber 的 Displacement Strength（gamma 1、强度 1），设好最小/最大置换和 SubD Displacement Level（细节级数减渲染细分级数）；原有置换贴图被替换时提示。
  - 8.3 Blender→DAZ 验收（DS 6.26 独立实例 BxBake、BxBake2，Blender 5.2.3 和 5.3.0 结果相同；`tests/daz/make_render_job.py --set bake` + `render_compare.dsa` + `tests/blender/bake_live.py`；run 20261205-230415-Bake、20261205-230641-Bake2）：G9 在 High Resolution 带 HD 形状导出，Blender 里在腹部沿法线雕 0.25 cm 的同心环（8075 个 3 级顶点，环区包住肚脐的 HD 细节），2048² 烘焙 4.3 s，只写出 Body 一张图；在雕刻顶点的 UV 处取图，与雕刻值相差中位 0.0005 cm、p95 0.0066 cm（取最近像素）；Body 其余 227490 个顶点处最大 0.00004 cm（肚脐的 HD 细节没有进图）。DAZ 里载入后贴图只在 Body 的 Displacement Strength 上（gamma 1、强度 1、±0.248 cm、SubD Displacement Level 0 = 3 − 渲染级数 3），其余 6 个材质不变。同一镜头、同一天空光下，Iray 雕刻前后的亮度变化与 Cycles 的在环区相关系数 0.987，变化幅度 0.00774 对 0.00780；环区变化是区外（渲染噪声）的 15.7 倍。对比图 `work/daz-runs/20261205-230415-Bake/bake-5.2/compare-5.2.png`（Iray 前 | Iray 后 | Cycles 前 | Cycles 后；G9 渲染图，不提交）。合成样例（`tests/blender/test_bake_synth.py`）另查：没雕刻时不出图（只导出贴图时报错，带姿势时提示）；姿势、形态键值和修改器显示烘焙后复原；负向对照：带“Daz HD”的物体改用 Blender 细分作参照，DAZ 的 HD 凸起和形状进图（4.6 cm）；不回静止姿势差 5.3 cm；不复原形态键值差 7.3 cm。
  - 已知局限：DAZ 里同名形变在宿主和 Geograft 上是两个滑块，拨宿主的那个不会带动 Geograft 一侧（实测 DAZ 给了跟随链接但取值不跟）；静止时导出的包缺少被乘法因子压成 0 的组合修正形变在跟随物体上的投影（短裤 21 个对姿势下的 23 个），在 Blender 里摆到这些组合时衣服少这一份修正；push 修正器（卡通描边壳）不导出，只提示；HD 形状只核对了多级精度最高级，较低的级别是 Blender 自己由最高级推出来的，没有和 DS 的同级网格比。烘焙只烘选中的角色网格（Geograft 和跟随物体不烘）；“Daz HD”上高于 HD 级数的细节不烘（提示）；只写置换贴图，不写法线贴图；用户自己的多级精度以 Blender 的细分为参照，DS 自己的细分与它在 G9 上的差没有查（第一部分的负向对照里 Blender 非极限面细分与 DS 的 HD 点差到 4.9 cm，原因未查），这条路径只在合成样例上验过；没做“贴图 gamma 保持自动”的负向对照，gamma 1 是否必需未实测。
- 第 1 项（2026-12-04）：已完成。
  - 规格 `format/SPEC.md`（格式 0.1）和 Python 公共库 `src/dbb_format/`（读写、校验、坐标换算、DSON 写出、测试样例）已写好。
  - 47 个自测在本机 Python 3.15、Blender 5.2 和 5.3 自带的 Python 3.13 上都通过（`tools/check.py`）。故意弄坏 7 处（校验、规格同步、跨字段规则、坐标轴、四元数、形变 parent、顶点数检查），对应测试都会失败。
  - .dsf/.duf 的字段是对照 DAZ 自带的 G9 形变和姿势文件的结构逐项检查的，还没有在 DS 里实际载入过，留到第 4 项验收。
  - G9 量级（2.56 万顶点、60 个形变）读写加校验各约 0.5 秒，4.7 MB。
- 第 2 项（2026-12-04）：已完成。
  - Blender 驱动 `tools/blender_run.py`、DAZ 驱动 `tools/daz_run.ps1` 都跑通了冒烟脚本，故意做错的脚本都返回失败；每轮之后没有残留的独立实例文件夹和注册表键。测试脚本经命令行的 .dsa 文件加旁边的 `job.json` 传参，没用 `-scriptArg`（实现细节）。
  - 摸底：形变增量、蒙皮权重、骨骼朝向、旋转顺序、资产 URL、UV、材质都读得到，没有要写进已知局限的项，第 3 项不用调整。G9 读全部权重约 1.8 秒，载入全部 1207 个形变的增量约 5.7 秒。
  - 新发现写进了规格：DAZ 的四元数是 Hamilton 四元数的共轭，骨骼旋转公式已用 4 根摆过姿势的 G9 骨骼核对（`src/dbb_format/rotation.py`）；DAZ Script 的 DzFile 按 Latin-1 写文本，交换包 JSON 一律转义成纯 ASCII。
  - DazScriptServer 能在独立实例里用：用户设置里开着“面板打开时自动启动”，实例自己就会起服务；`/health` 返回 200，不带令牌的 `/execute` 返回 401。它的设置和令牌所有实例共用。
  - 事故：第一次试 DazScriptServer 时测试调用了 `setPort(18899)`，DAZ 关闭时插件把它写回共用设置，用户真实 DAZ 的服务端口从 18811 变成了 18899。经用户在对话里同意，已于同日在包外写回 18811 并读回核对。驱动已改成每轮前后比对这份设置和令牌文件，变了就判失败。
- 本机：DAZ Studio 6.26.2026.30901（Qt 6.10.3），已装 DazScriptServer（DS 6.26 构建）；Blender 5.2（有用户配置）和 5.3；Python 3.15；Visual Studio 2026（MSVC 14.52，自带 CMake 4.3，不在 PATH 上）；Qt 6.10.3 msvc2022_64 开发包在 `%USERPROFILE%\Qt\6.10.3\msvc2022_64`（qtbase、qtdeclarative、qt5compat，2026-12-05 经用户同意下载并核对 SHA1）；DS6 SDK 由用户用 DAZ Install Manager 装在 `C:\Users\Public\Documents\My DAZ 3D Library\Daz Studio 6.26+ BETA SDK Latest`（2026-12-05，只读引用）。
- 素材库（只读用于实测）：Genesis 9 基础角色及 Starter Essentials（衣服、dForce 头发、眉毛、Geograft），Genesis 3 Female（含 Genevieve 7），Genesis 2 Female，Genesis 8 Female。第 5 项开工时（2026-12-05）`data/DAZ 3D/Genesis 8` 下只有形变，没有基础角色本体；8.2 实测时（同日）发现 `Genesis 8/Female/Genesis8Female.dsf` 已在库里（文件时间 2026-12-05 06:17），载入 Strand-Based Hair 样本时 DS 会自动带出 Genesis 8 Female。Genesis 8 Male 没有查。

## 方案

- **DAZ 端**：纯 DAZ Script（DS6 的 ES7 引擎），装成菜单动作，不写 C++ 插件。导出“DS 算好的结果”：基础分辨率网格（原始顶点顺序）、UV、材质分组、骨骼（关节中心、末端、朝向、旋转顺序）、蒙皮权重、当前姿势、选中形变的增量、材质参数和贴图路径，以及角色身份（DSON 资产 URL、顶点数）。Blender→DAZ 方向的 DAZ 脚本负责把 .dsf/.duf 载入当前场景。（2026-12-05 起另有一个小 C++ 插件只管本机通道，见第 7 项和“已答复”第 8 条。）
- **Blender 端**：一个 Blender 扩展（`blender_manifest.toml`），最低 5.2 LTS，测试 5.2 和 5.3。导入交换包；导出时直接写 DSON（JSON，可 gzip）的 .dsf 形变和 .duf 姿势预设，不走 OBJ + Morph Loader。
- **交换包**：一个文件夹，`manifest.json` 加几何和数据文件，带格式版本号；规格写在仓库里，两端各有读写实现，Python 一侧有一份独立的参考实现和自测。
- **连接方式**：先只做文件交换。一键“发送到 Blender / 发送到 DAZ”（经 DazScriptServer 的 HTTP 接口触发对方）放到后面的规划项，而且只作可选功能，因为它是 AGPL 的第三方插件。（2026-12-05 改，用户批准，见“已答复”第 8 条：第 7 项不用 DazScriptServer，改用自己的通道：本机“信箱”文件夹，Blender 端由扩展的定时器轮询，DAZ 端由自己写的小 C++ 插件监视；交换包仍是唯一的数据，通道只负责通知对方导入。）
- **代码来源**：自己写。官方桥（Apache-2.0）和 Diffeomorphic（GPL-2.0-or-later）只作参考；确需复用代码时在文件头标明来源和许可，许可要与本仓库兼容。

## 规划项（按顺序）

### 1. 交换格式 v0 与 Python 公共库

- 写出交换包规格（`format/SPEC.md`，英文）：清单字段、单位（DAZ 厘米、Y 轴向上 → Blender 米、Z 轴向上的换算放在 Blender 端）、几何、骨骼、权重、姿势、形变、材质、角色身份、版本号与兼容规则。
- Python 参考实现（只用标准库）：读写交换包、校验；DSON 写出：.dsf 形变资产、.duf 姿势预设。
- 验收：`python -I` 跑自测全部通过；用生成的小样例（自建立方体“角色”，不含 DAZ 内容）往返读写结果一致；写出的 .dsf/.duf 字段对照 DSON 规格逐项检查；规格里每个字段都有自测覆盖到。

### 2. 测试驱动（Blender 无头运行、DAZ 独立实例）

- Blender：在 5.2 和 5.3 上无头运行测试脚本（`--factory-startup`，临时 `BLENDER_USER_RESOURCES`），退出码表示结果。
- DAZ：在包外启动 `-instanceName Bx<Name>` 独立实例，启动脚本加 `-scriptArg` 执行测试脚本、结果写文件；跑前备份、跑后比对真实配置的 `customactions.dsx` 和 `RecentFiles.txt`；跑完删除实例文件夹和注册表键。试验 DazScriptServer 能否在独立实例里用（端口与用户正在跑的 DAZ 冲突时怎么办）。
- 摸底：DS6 的 DAZ Script 能否读到形变增量、蒙皮权重、骨骼朝向，速度如何（G9 基础网格约 2.5 万顶点）。读不到的项写进规格的已知局限，并据此调整第 3 项。
- 验收：两个驱动各跑通一个冒烟脚本，返回正确结果和退出码；一轮之后没有残留的 `Studio6 [Bx*]` 文件夹和 `Studio6[Bx*]` 键，真实配置文件与跑前一致；摸底结论写进 `docs/ai/agents/live-testing.md`。

### 3. DAZ→Blender 最小可用版

- DAZ 端导出：选中的角色（含已穿戴的衣物作为独立物体）和静态道具，按“方案”所列内容写交换包。
- Blender 端导入：网格、UV、带 DAZ 旋转顺序的骨架、权重、形态键、当前姿势、基础材质（漫反射、法线、粗糙度、金属度、透明度贴图接到 Principled BSDF），单位和坐标轴换算。
- 验收（Genesis 9 基础角色加一件 Starter Essentials 衣服，Blender 5.2 和 5.3 各一次）：顶点数相同，顶点位置与 DS 算出的相差不超过 0.01 mm；3 个测试姿势下各骨骼头尾的世界坐标相差不超过 0.01 mm；选中的 5 个形变在值为 1 时顶点位置也满足同样误差；DS 与 Blender 同角度截图并排存档。

### 4. Blender→DAZ 最小可用版

- Blender 端导出：从第 3 项导入的角色上把一个形态键写成 .dsf 形变资产（名字、分组、目标角色取自交换包），把当前姿势写成 .duf 姿势预设；写到用户选的内容目录（测试时是临时目录）。顶点数或顺序与原角色不符时拒绝导出并说明原因（细分、动态拓扑等修改器的情况单独提示）。
- DAZ 端：在当前场景载入形变（出现可调的滑块）、套用姿势。
- 验收（G9 基础角色，Blender 5.2 和 5.3 各一次）：形变值为 1 时 DS 里的顶点位置与 Blender 形态键相差不超过 0.01 mm；滑块名字和分组正确；姿势套用后各骨骼旋转相差不超过 0.1°；改动过顶点数的网格被拒绝且提示清楚；测试全程没有写进用户的素材库。

### 5. 材质还原

- 按着色器类型（Iray Uber、PBRSkin、眼睛、睫毛等）而不是材质名识别，转成 Principled BSDF；皮肤次表面、眼睛的透明层、睫毛的透明度单独处理。Blender 提供 OpenPBR 节点后再评估切换。
- 验收：G9 基础角色和一个 G8 角色在固定灯光下的 Iray 与 Cycles/EEVEE 对比图存档；眼睛和睫毛在 Cycles、EEVEE 都不发黑；材质名被改过的角色识别结果不变。（2026-12-05 偏离，用户批准：本机没有 G8 基础角色，第二个角色换成 Genesis 3 Female 加 Genevieve 7，见“已答复”第 6 条。）

### 6. JCM、修正形变和表情

- 先导出 DS 算好的修正结果或采样，再决定在 Blender 里用驱动重建到什么程度；不追求重写全部 ERC 算子。
- 验收：一组（至少 20 个）测试姿势下，Blender 里各修正形变的值与 DS 相差不超过 0.001；转到 Rigify 后同样满足。
- 2026-12-05 偏离，用户批准（见“已答复”第 7 条）：本项只重建随姿势变化的部分，即全部由姿势驱动的修正形变（G9 约 100 个，含 Flex 肌肉和角色自带的修正）和 30 个由姿势驱动的骨骼通道（扭转骨、跖骨、眼睑、胸肌）；表情滑块按导出时 DAZ 里的取值固定成常量。可调的表情滑块移到后面的规划项，放在哪一项在第 6 项完成后与第 8 项一起确认。本项另加“添加 Rigify 控制骨架”：由 G9 骨骼生成 metarig 再生成 Rigify（躯干、四肢、手指、头颈，不含脸部），DAZ 原骨骼作为变形骨用约束跟随，驱动仍读 DAZ 骨骼。

### 7. 一键发送（可选，经自己的本机通道）

- 两端各加“发送到对方”按钮：检测到对方在监听时，自动导出并触发对方导入；检测不到就退回文件交换。
- 2026-12-05 改，用户批准（见“已答复”第 8 条）：不用 DazScriptServer。通道是本机一个“信箱”文件夹，请求、回执和在线状态都是小 JSON 文件（规格写进 `format/SPEC.md`）。Blender 端由扩展的定时器轮询；DAZ 端由自己写的小 C++ 插件（DS6 SDK）监视信箱，收到请求就运行本仓库的 DAZ Script 载入交换包。插件没装时，DAZ 里点 Load from Blender 直接载入最近一份待载入的包，不再弹文件框。通道按能给 AI to DAZ / AI to Blender 项目复用来设计。
- 验收：在独立实例里一键往返一次形变，结果与第 4 项相同；对方没在监听时提示清楚，不报错。

### 8. 服装、Geograft、头发、HD 形变

- 范围（2026-12-05，用户在对话里选择四块都做，见“已答复”第 9 条）：Geograft 与隐藏面、头发、HD 形变、Blender 做的衣服回 DAZ。
- 以下子项、顺序和验收 2026-12-05 起草，同日用户在对话里确认（“确认，按这个顺序”，见“已答复”第 10 条；依据 `docs/调研-2026-12.md` 第 8 节）。每个子项单独提交，Blender 5.2 和 5.3 各验收一次，DAZ 用 DS 6.26 独立实例；测试素材只读，不提交。

#### 8.1 Geograft 与隐藏面

- DAZ 端：导出每个 Geograft 的顶点配对和它在宿主上隐藏的面（交换格式升 0.4）。
- Blender 端：宿主和 Geograft 仍是两个物体、各按 DAZ 原始顶点顺序；隐藏面用几何节点按面属性非破坏地去掉；配对顶点贴到宿主上，权重和形态键取宿主的；接缝处法线连续。
- 回传：跨接缝雕刻后，宿主和 Geograft 各写一个同名 .dsf 形变，DAZ 一次载入；顶点校验照旧拒收改过拓扑的网格。
- 验收（G9 加 Genesis 9 Toon Eye Socket：挂在身体上、隐藏 398 个面；G9 Base Shorts 加 Toon Base Shorts Geograft：挂在衣服上、不隐藏面）：隐藏的面与 DS 一致；静止和 3 个姿势下，两个物体的顶点与 DS 焊接后的网格相差不超过 0.001 cm，配对顶点与宿主对应顶点重合；接缝顶点的法线与焊成一个网格后算出的相差不超过 1°；跨接缝的形变回 DAZ 后，DS 焊接网格上的位置与 Blender 相差不超过 0.001 cm。

#### 8.2 头发

- 四类分别处理：网格（卡片）头发（已能导入，补材质：镂空、Cycles 透明反弹至少 32、Iray Dual Lobe 等头发材质的识别）；dForce 生成头发（引导线加生成器，如 G9 Pixie）和 Strand-Based Hair：DAZ 端在静止姿势下读 DS 生成的发丝，Blender 端建 Hair Curves，贴在头皮或发帽上随姿势走，Cycles 用 Principled Hair BSDF、EEVEE 给替代；几何外壳（剃发、妆面等）：Blender 里做成随宿主变形的外壳物体。
- 验收（G9 Pixie、Eirgrid、Mavick、BJ Shaved Hair V3；SBH 用 G8 Strand-Based Hair Mohawk，本机没有 G8 基础角色，能不能套到 G9 上开工时实测，不行再请用户定）：发丝数和每根的点数与 DS 生成的一致，静止时发丝上的点与 DS 相差不超过 0.01 cm；3 个姿势下发根与 DS 相差不超过 0.05 cm（发梢由各自的跟随方式决定，不比）；外壳顶点数与宿主一致，随姿势走的误差不超过 0.001 cm；Iray 与 Cycles、EEVEE 对比图存档，头发区域亮度比（按第 5 项的口径）在 0.6–3.0 之间，不发黑。
- 2026-12-05 偏离，用户批准（见“已答复”第 11 条）：(1) 外壳的位置验收改为：面数、顶点数、材质与 DS 完全一致；画出的顶点与 DS 最大相差不超过 2×偏移 + 0.001 cm，中位误差不超过 0.005 cm，且不超过不推出时的 1/4。原因：DS 推外壳用的是它自己的法线，Blender 复现不出来（试过的做法见 `docs/ai/agents/live-testing.md`“Daz: hair and shells”）。(2) SBH 套不到 G9 上（DS 6.26 实测），改在随样本载入的 Genesis 8 Female 上验收，只读。(3) dForce 生成头发的姿势验收改为：3 个姿势下 99% 的发根与 DS 相差不超过 0.05 cm，所有发根不超过 0.5 cm；静止时所有点不超过 0.01 cm 不变，SBH 仍按原口径。原因：DS 把每根引导线生成的 8 根渲染发丝当作一个刚体搬动，所用变换和发帽上任何一种面的坐标系都对不上（`tests/daz/probe_guides.dsa`，做法见 `docs/ai/agents/live-testing.md`“Daz: hair and shells”）。(4) 发丝着色改为：Cycles 和 EEVEE 共用按 Daz MDL 近似的表面节点，不用 Principled Hair BSDF；导入发丝时打开 EEVEE 光线追踪。原因：按 Principled Hair BSDF 的做法渲染对比不过（Pixie Cycles 2.92–3.51、Mohawk EEVEE 4.47–5.41，Mohawk 在 Cycles 里发红），详见“已答复”第 11 条。

#### 8.3 HD 形变

- DAZ→Blender：DAZ 端在高分辨率、细分级数 L 下读出 DS 细分后的网格（零姿势，形变取当前值），用二进制写进交换包；Blender 端加与 DS 细分规则一致的多级精度修改器，把这个形状套上去。基础网格不变，第 4 项的形变回传照常可用。
- Blender→DAZ（用户选择，“已答复”第 10 条）：不写 `.dhdm`。回传基础分辨率形变（第 4 项的做法），多级精度上的雕刻细节烘成法线或置换贴图，接到 DAZ 里这个角色的材质上；细节不能当滑块拨。验收：烘出的贴图在 DAZ 里接到对应材质通道上，同一镜头 Iray 与 Blender 的对比图存档。
- 验收（带 HD 的 G9 角色，如 Laura G9）：细分后顶点数一致；多级精度最高级的顶点位置与 DS 相差不超过 0.001 cm；改了基础网格拓扑时照旧拒收；导出、导入时间和包大小记录在案（不设限）。

#### 8.4 Blender 做的衣服回 DAZ

- Blender 端：选中的新网格（不是从 DAZ 导入的）写成静态 DSON 道具（几何、UV、材质分组、基础材质），连同要穿到的角色。
- DAZ 端：载入后由脚本驱动 DAZ 的 Transfer Utility，从 G9 传骨骼、权重、区域和自动跟随，贴到角色上；可选存成内容库资产（测试时用临时内容目录）。手写贴身衣物 DSON 只作备选。
- 验收（测试用的一件上衣和一条裙子在测试时由本仓库工具围着 G9 现场生成，不提交）：顶点数、UV、材质分组与 Blender 一致；3 个姿势下衣服跟着动，穿进身体超过 0.1 cm 的顶点比例记录在案并与 DAZ 自己对同一网格跑 Transfer Utility 的结果相同；拨动一个身材形变时衣服跟随；存成资产后在新场景里载入照样贴身；再导回 Blender 时顶点与 DS 相差不超过 0.001 cm。

### 9. 可调表情滑块

- 2026-12-05 新增，用户选择放在第 8 项之后单列（见“已答复”第 9 条）：第 6 项按常量固定的表情、身材滑块，在 Blender 里做成能拨的控制。范围和验收在开工前确认。

### 10. 动画双向

- 范围在第 8、9 项之后另行确认。（2026-12-05 起编号由 9 改为 10。）

### 11. 打包、安装和发布

- 2026-12-05 起编号由 10 改为 11。

- Blender 扩展 zip；DAZ 脚本的安装包（解压到内容目录或 DIM 包，方式待定）；中文 README 和使用说明；许可和第三方声明。
- 验收：在干净的 Blender 配置和独立 DAZ 实例里按说明安装、使用、卸载都正常；发布按全局约定在推送日、经用户批准后做。

## 已答复（用户在对话里选择；第 1–4 条 2026-12-04）

1. 技术路线：自己写，DAZ 端纯 DAZ Script，Blender 端只面向 5.x 的扩展；官方桥和 Diffeomorphic 只作参考（不 fork Diffeomorphic，不移植官方 C++ 桥）。
2. 版本范围：DAZ Studio 只支持 6.26 及以后；Blender 最低 5.2 LTS，5.2 和 5.3 都实测。不支持 DS 4.24。
3. 许可与发布：整个仓库 GPL-3.0-or-later；以后发到 `Dean20030514` 名下的公开仓库，推送按全局约定在推送日、经用户批准。
4. 实测素材：允许只读使用用户素材库里的 Genesis 9、Starter Essentials、Genesis 8 等内容；不提交进仓库，不写进用户素材库，回传的形变只写到临时内容目录。
5. 第 3 项验收口径（2026-12-05，用户在对话里确认“可以，按这个口径”）：(1) “顶点位置”按静止姿势比，摆姿势后的顶点误差等第 6 项的 JCM 一起解决；(2) “骨骼头尾”的尾按 DAZ 的末端点比，Blender 骨骼的尾端放在扭转轴上（长度为中心到末端的距离，官方桥和 Diffeomorphic 也这样），这个位置也按同一变换核对；(3) 并排截图只存在 `work/`，不进仓库。
6. 第 5 项验收的第二个角色（2026-12-05，用户在对话里选择“用 G3 女性代替”）：本机素材库没有 G8 基础角色（`data/DAZ 3D/Genesis 8` 下只有形变），改用 Genesis 3 Female 加 Genevieve 7。它的皮肤是 Iray Uber，正好补上 G9 PBRSkin 之外的那一类。只读使用，不提交。
7. 第 6 项范围（2026-12-05，用户在对话里选择“修正形变+姿势驱动骨骼”和“本项加 Rigify 控制骨架”）：G9 上表情、身材等控制滑块驱动的骨骼通道有 316 个，做成可调滑块会锁住用户自己摆姿势的轴，所以本项先只做随姿势变化的修正，表情滑块按当前值固定；Rigify 控制骨架并入本项，验收的 20 个以上姿势也在 Rigify 骨架上做。
8. 第 7 项的通道（2026-12-05，用户在对话里选择）：
   - 不用 DazScriptServer（“不用，先做自己的通道”）。它是 bluemoonfoundry 的第三方插件（AGPL），不是 Daz 官方的，调用还要读所有 DAZ 实例共用的 API 令牌。
   - DAZ 端的通道“自己写 C++ 插件”，推翻 2026-12-04“DAZ 端只用 DAZ Script、不写 C++ 插件、不用 DS6 SDK”中关于插件和 SDK 的部分。同日实测过另一条路：DAZ Script 的 `DzTimer` 在脚本返回后不再触发，常驻脚本循环可行，但用户选了更稳的插件。代价：SDK 是 Alpha/Beta，要用户用自己的 Daz 账号领取；另要 Qt 6.10.3 的 msvc 开发包；SDK 变了插件要重编。所以插件只管通道，其余照旧是 DAZ Script。
   - “AI to DAZ”和“AI to Blender”（经 MCP 让 AI 助手操作 DAZ 和 Blender）是和 DazBlenderBridge、DAZ汉化同级的新项目，不是本仓库的规划项，在第 7 项之后紧接着开始。第 7 项的通道按能给它复用来设计。

9. 第 8 项的范围和表情滑块（2026-12-05，用户在对话里选择）：第 8 项“Geograft 与隐藏面、头发、HD 形变、Blender 做的衣服回 DAZ”四块都做；可调表情滑块在第 8 项之后单列一项（新第 9 项，原第 9、10 项顺延为第 10、11 项）。

10. 第 8 项的子项和做法（2026-12-05，用户在对话里选择）：
   - 子项、顺序和验收按草稿确认（“确认，按这个顺序”）：8.1 Geograft 与隐藏面 → 8.2 头发 → 8.3 HD 形变 → 8.4 Blender 做的衣服回 DAZ。
   - Blender→DAZ 的 HD 形变“烘成贴图”：不写 `.dhdm`（DAZ 只给签了额外条款的 PA 开放 HD 形变制作，`.dhdm` 是逆向猜出的格式，Daz 内容 EULA 有禁止逆向工程的条款），回传基础分辨率形变，细节烘成法线或置换贴图。
   - 实测素材：第三方 G9 头发（Eirgrid、Mavick、BJ Shaved Hair V3）和 G8 的 Strand-Based Hair Mohawk 同样“只读、不提交、不写入素材库”（“可以，只读使用”）。

11. 8.2 的验收和做法（2026-12-05，用户在对话里选择）：
   - 外壳精度“放宽验收”：保留用 Blender 法线推出的简单做法，位置验收改为最大误差不超过 2×偏移 + 0.001 cm、中位误差不超过 0.005 cm。DS 的法线不是由顶点位置按常见权重算出的（实测与 7 种权重、细分极限面法线都对不上），把 DS 静止时的推出方向导出再随姿势转动也只把卡通描边的超差顶点从约 68% 降到约 11%，最大误差仍约 0.18 cm，所以没有采用。
   - SBH“在 G8F 上测”：Strand-Based Hair Mohawk 在 DS 6.26 里套不到 Genesis 9（`setTargetNode` 后目标为空），用随样本载入的 Genesis 8 Female 验收，只读使用，不提交。
   - dForce 生成头发“放宽姿势验收”：3 个姿势下发根 99% 不超过 0.05 cm、最大不超过 0.5 cm（原为全部不超过 0.05 cm），只用于 dForce 生成头发。实测 G9 Pixie 每根发丝跟着发根所在三角形走，发根中位误差 0.00005 cm、99% 在 0.015–0.043 cm 以内、最大 0.075–0.36 cm。DS 按引导线把 8 根渲染发丝整体搬动（组内残差 0.00002 cm），Blender 与 DS 摆出的发帽一致；但最近三角形、最近四边形、按引导线发根段选面、插值顶点法线这几类坐标系都复现不了它的变换，少数组的旋转与发根处表面相差 30–93°，即使直接用 DS 的旋转，平移仍差约 0.2 cm，所以没有继续追。
   - 发丝着色“改用实验做法”：Cycles 不用 Principled Hair BSDF，和 EEVEE 共用按 Daz MDL 近似的表面节点（Iray 也是用表面的 MDL 给发丝着色）；导入发丝时打开 EEVEE 的光线追踪（屏幕空间，Blender 默认的方式）；渲染对比里“Cycles 透明反弹至少 32”只在导入带镂空材质时检查。原因：Principled Hair BSDF 的颜色是一簇头发多次散射后的整体颜色，Daz 给的是单根发丝表面的颜色，按原做法 Pixie 在 Cycles 里偏浅透光（亮度比 2.92–3.51），Mohawk 发红；EEVEE 不开光线追踪时发丝之间不互相遮挡，Mohawk 偏亮发平（4.47–5.41）。代价：Cycles 里没有真正的头发散射模型（毛躁、背光透亮等效果弱一些），导入会改场景的 EEVEE 设置，EEVEE 渲染变慢。

## 待答问题

1. 插件的对外名称：要避开 DAZ 的商标“Daz to Blender Bridge”，第 11 项发布前再定，可以吗？
