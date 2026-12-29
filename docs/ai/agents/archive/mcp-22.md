# mcp 第 22 项：第三批工具

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：第三批工具：DAZ `find_properties`、`set_surface`，Blender `set_modifiers`（只有 apply 要令牌）、`edit_shader`；形变旋钮写成 `修改器名/Value`。
- 规则（当时的 `protocol/SPEC.md`）：D8、D17、D18、D19、B20、B21、S16
- 验收记录：`daz-runs/item22-20261208-020817.json`、`blender-runs/item22-20261208-023432`、`tool-choice/20261208-024743-after-item22-placeholders.json`

## 22. 第三批工具（用户选了 a–d 四个都做，预算 DAZ ≤ 23,000、Blender ≤ 24,000 字符）

- 候选（调研第二十节）：
  - a. DAZ `find_properties`（只读）：按词搜属性，几个词都要出现在标签、内部名或分组路径里。列出节点、内部名、标签、分组、当前值和默认值。
    - 能找到修改器上的形变：它们的内部名都叫 `Value`，G9 上有 1208 个重名，现在的工具只能靠标签，按名字找不到。
    - 返回能直接交给 `set_properties`、`set_keyframes` 的写法，这两个工具要能收这种写法。
    - 重名全部列出，不猜。
  - b. DAZ `set_surface`：读、改人物或道具材质的表面属性，如颜色、数值和贴图。贴图文件必须存在，因为 DAZ 遇到缺文件会弹框。一步撤销。
  - c. Blender `set_modifiers`：加、改、删、排序修改器，按 RNA 校验，失败整体还原，一步撤销。
    - “应用”按破坏性对待，走预览加令牌。
    - 网格有形态键或数据被共用时拒绝并说明：DAZ 来的人物都有形态键，`modifier_apply` 会失败。
  - d. Blender 着色节点编辑：参考 djeada 的补丁式编辑，先在副本上试，失败不改。工作量最大，起草时建议留到下一轮，用户选了本轮就做。
- 预算：原来 DAZ 已用 19,379 / 20,000、Blender 21,990 / 22,000 字符；用户选择提到 DAZ ≤ 23,000、Blender ≤ 24,000。Blender 要加 c、d 两个工具，可能放不下；放不下时带着实际字数再问用户。
- 进展（2026-12-08，代码和单元测试完成，实测待做）：DAZ 两个工具和 Blender 两个工具由两个子代理并行编写，本会话核对、写 SPEC、更新参数快照、跑测试。
  - DAZ `find_properties`（D18）、`set_surface`（D19）。形变旋钮的写法定为 `<修改器名>/<属性名>`（如 `body_bs_Smile/Value`），和 `get_node_details` 给的 owner 加 name 一致；`set_properties`、`set_keyframes` 的查找顺序改为：精确名字 → 这种写法 → 忽略大小写 → 标签，精确名字优先，原来能找到的照旧找到（D8、D17 已改）。顺手修了一处已有缺陷：`set_keyframes` 原来按 `getName()` 判断“同一属性写了两次”，两个不同的形变旋钮（都叫 `Value`）会被误拒。
  - Blender `set_modifiers`（B20）、`edit_shader`（B21）。`set_modifiers` 只有含 `apply` 的调用走预览加令牌（S16），其他调用直接执行，工具不带 `requiresUserInteraction`：用户 2026-12-08 在对话里选“只有应用要令牌”，改了 2026-12-07 的决定（见“已答复”第三组补充）。`apply` 遇到形态键、数据共用、链接库时拒绝。`edit_shader` 先在材质副本上试全部操作，都成功才改真材质；节点类型限 45 种；共用材质要 `allow_shared`；输出没接 Surface 时警告。
  - 说明总长：DAZ 21,748 / 23,000，Blender 23,977 / 24,000（为放进上限，Blender 两个工具的参数定义省掉了部分 `required`、长度限制，改由扩展自己检查）。参数快照只增加这 4 个工具，已有工具的参数定义没有变化。
  - 测试：`test_daz_tools` 33 项（4 处负向对照变红），`test_blender_ext` 20 项（3 处负向对照变红，另有测试内的对照）。`python -I tools/check.py` 三个 Python 各 169 项通过（1 项跳过）。
  - DAZ 实测（新插件，新验收 `python -I tests/daz/accept_item22.py`，子代理照第 13 项写，开着 DAZ 的提示框；记录 `work/daz-runs/item22-20261208-020817.json`）：第一次就 52 项全过。
    G9 加 G9 Base Shirt：`find_properties` 的条数、每行的标签、类型、值、默认值、隐藏标志和 DAZ 自己读的一致（按节点、带不带隐藏的都比过），形变旋钮以 `<修改器>/Value` 出现，和 `get_node_details` 过滤 smile 的结果顺序一致，骨骼 l_forearm 找到 Bend 和限位，`max_results`、`only_changed`（撤销后又为空）都对；
    两个旋钮的写法一起给 `set_properties`、一起给 `set_keyframes`，DAZ 读回的值和键都对，各一步撤销复原，单写 `Value` 被拒且给出写法示例；`set_surface` 列出各表面（Body、Head 是 Iray Uber），改 Body 的 Glossy Roughness 0.3 和 Diffuse Color [1,0.2,0.2]、加贴图再去掉，DAZ 读回都对，每次一步撤销；缺贴图文件被拒，期间 presence 从没出现 `dialog`、调用后立即不忙；未知表面、未知属性被拒、什么都不变。内容库只有根文件夹时间变了（注释，见第 19 项）。
  - Blender 实测（新验收 `python -I tests/blender/accept_item22.py`，子代理照第 9a 项写）：第一次（`work/blender-runs/item22-20261208-022851`）70 过 21 不过，全是驱动的问题，不是工具的：
    - 读整个场景状态的值超过 `run_blender_python` 2 万字符的上限（B5），回来的是截断的文字，按 3 项解包就报错；后台模式没报错，但比较的是两段截断文字，可能把不同的状态当成相同。改为由 Blender 把状态写进运行文件夹里的 JSON 文件，驱动再读。
    - 驱动假定有一种修改器 `modifier_copy` 复制不了；5.2.5、5.3.0 里试过的 COLLISION、SOFT_BODY、CLOTH、DYNAMIC_PAINT 都能复制，没有这样的类型。这一项改为记注释跳过（工具里“把这次应用放到最后”的那条路实测不到，只有单元测试）。
    - `ShaderNodeBsdfGlossy`：Blender 4.0 起和各向异性合并，添加菜单仍用这个名字，`nodes.new` 建出的是 `ShaderNodeBsdfAnisotropic`（5.3.0 实测）。工具报告的是实际类型，白名单保留菜单上的名字；验收认可这个别名。
    - 分组出错时记录里加上出错的位置（traceback 最后三帧）。
    - 改完后 5.2.5、5.3.0 窗口模式和 5.3.0 后台模式（`item22-20261208-023432`）115 项全过，3 条注释是上面那项跳过。实测到的：骨架修改器的 `object` 设成网格，Blender 自己不报错、悄悄不设，工具读回发现后拒绝；用眼睛图标隐藏的物体可以“应用”，一步撤销复原；`move` 把 SOFT_BODY 挪到细分后面被 Blender 拒绝，工具整体回滚。
  - 推迟的重跑（新插件，Bridge 用它 `08ad548` 经 `git archive` 导出的副本）：DAZ 第 4a、9b、13 项（`work/daz-runs/item4a-20261208-021123.json`、`item9b-20261208-021349.json`、`item13-20261208-021556.json`），第 5a（DAZ `item5a-20261208-021631.json`、Blender `item5a-20261208-021847` 31 项）、5b（Blender `item5b-20261208-021921` 47 项、
    DAZ `item5b-20261208-022000.json`）、5c（Blender `item5c-20261208-022230` 31 项、DAZ 见下）、5d（Blender `item5d-20261208-022326` 31 项、DAZ `item5d-20261208-022355.json`）、12 项（`item12-20261208-022435.json`）全过；第 3 项（第 21 项 Blender 的模态一轮，`item3-20261208-022556`）55 项全过。
    第 5c 项 DAZ 端第一次没过：它断言动画摘要正好是帧率、帧数、对象数三项，第 19 项加了 `caches`；改成也核对 `caches` 为 0（没开模拟），重跑通过（`item5c-20261208-022738.json`）。这一轮 DAZ 端重新导出了 0.10 的包，第 19 项里因旧包是 0.9 没过的 Blender 端 5a、5b 也随之通过。
  - 工具选择对照（`tools/tool_choice_check.py`，`claude -p` 只写调用不执行）：加了 4 个请求（d6 找微笑旋钮 → `find_properties`，d7 改 Body 光泽粗糙度 → `set_surface`，b6 加倒角修改器 → `set_modifiers`，b7 改材质 Paint 的粗糙度 → `edit_shader`）；b5（改细分级别）的判定像第 12 项改 d4 那样，`set_modifiers` 加 `set_properties` 改高度也算对；说明里写死的“十个请求”改成“这些请求”，场景里加了材质 Paint。
    新判定先用手写的对错调用离线核对，11 个用例全对（含 6 个负向对照）。真跑两次（`work/tool-choice/20261208-023922-after-item22.json`、`20261208-024014-after-item22-rerun.json`，各约 0.24 美元）都是 12/14：4 个新请求和 b5 都过；
    d1、b2 两次都没过，原因相同：模型先读（d1 `get_node_details` 读 l_upperarm 的旋转，b2 `get_scene_summary`），再把要写的值写成说明允许的占位文字（“<from call 1: …>”），落在数字、列表的位置上，按参数定义判为不合格；工具和目标都选对了。上次（第 14 项之后）原有 10 个全过，这次原有 10 个过 8 个，规划“原有请求的结果不比上次差”这条按字面没达到；判定规则没有为此放宽。怎么处理问用户。
    - 用户选“修判定再跑”（2026-12-08）。判定改为认可说明里允许的占位：值写成 `<from call N…>` 且 N 指向本请求里更早的调用时，参数类型检查不算它错；d1 认可“值是写明 45 的占位、属性是写明旋转的占位，都来自更早一次读左上臂的调用”；b2 认可“改名单是写明 Cube 和 Box 的占位，来自更早的 `get_scene_summary`，且只预览”；b5 认可“修改器名是写明 subdivision 的占位，来自更早一次 `get_object_details` 读 Cube”（嵌在路径里或给 `set_modifiers`）。只认 `<from call N` 开头的写法。
    - 离线核对：手写 29 个用例（d1 11、b2 6、b5 9、参数检查 3）全部判对，其中 19 个负向对照（占位指向后面的调用或没有更早的调用、没写 45、没提旋转或细分、读的是别的骨骼、没写 Cube/Box、不是预览、预览后又真改、级别或高度错、只改级别没改高度、随便写的文字）都判失败；第一组 11 个用例照旧全对。
    - 再跑一次（`work/tool-choice/20261208-024743-after-item22-placeholders.json`，约 0.24 美元）：d1、b2 都过，13/14，b5 这次把修改器名的占位嵌进了属性路径（`modifiers["<from call 1: …Subdivision…>"].levels`），当时的判定还不认；补上 b5 的认可后，今天三次的记录重判都是 14/14。
      旧记录重判（只看原有 10 个）：第 8 项之前那份 b5 由不过变过（规划历史里写过那次的调用本身是对的，也是嵌在路径里的占位），第 14 项之后那份 d4 由不过变过（第 14 项改过的判定，当时已重判 10/10），第 9 项之后那份仍 9/10：它的 b5 占位写成 `<Subdivision modifier name from call 1>`，不是规定的写法，照旧判不过。
  - 新插件（第 21、22 项）编译通过、C++ 测试全过；用户在对话里选“装，本轮可重装”后提权复制进 plugins 文件夹，用户点了 UAC，装好的和编出的逐字节相同（SHA-256 `0d91f968…`）；原来的第 13 项版本（`e8214090…`）备份在 `work/dll-backup/dsp_DazBlenderMCP-installed-20261208-0159.dll`。
- 验收：
  - 每个新工具经 MCP 调用的结果和 DAZ、Blender 里直接读的一致；改场景的撤销一步复原；拒绝路径都有负向对照。
  - 独立 DAZ 实例（随本项重编插件）和 Blender 5.2.5、5.3.1 临时配置各实测一遍。
  - `tools/tool_choice_check.py` 为新工具加请求，原有请求的结果不比上次差。
