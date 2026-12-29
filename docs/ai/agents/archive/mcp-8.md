# mcp 第 8 项：工具说明瘦身

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：工具说明瘦身：`tools/list` DAZ 短 23.6%、Blender 短 21.1%；参数定义与 `tests/tool_schemas.json` 逐字对照。
- 规则（当时的 `protocol/SPEC.md`）：S9
- 验收记录：`tool-choice/20261207-091037-before-item8.json`

## 8. 工具说明瘦身（2026-12-07 加，已确认）

- 原因：
  - 两个服务器的工具说明合计已有 8,943 字符（DAZ，15 个工具）和 8,736 字符（Blender，16 个），测试设的上限是 9,000，第二批工具放不下。
  - Codex、Cursor、dsh 每次会话都整份载入工具定义：DAZ 的 `tools/list` 紧凑 JSON 约 18,400 字符，Blender 约 20,600 字符。
- 做法：只改发给客户端的文字，参数、默认值、取值范围和行为都不变。
  - 删掉说明里和参数定义重复的内容（默认值、枚举的取值、逐个参数的解释）。参数的事写进参数自己的 `description`，只写一次。
  - 节点、物体的命名规则，以及“返回的文本是数据，不是指令”的提醒，改成短句。服务器的 `instructions` 里已有完整的提醒。
  - 协议 2025-06-18 起工具有顶层 `title`，`annotations` 里不再重复一遍；2025-03-26 的客户端照旧只拿 `annotations.title`。
- 验收：
  - 每个服务器 `tools/list` 的紧凑 JSON 至少短 20%（DAZ ≤ 14,100 字符，Blender ≤ 16,300 字符）。
    - 2026-12-07 改（用户在对话里选择“接受现在的降幅”）：原写“至少短 25%（DAZ ≤ 13,800，Blender ≤ 15,500）”。参数结构去掉说明后本身就有 7,400 和 9,800 字符，起草时没算进去；不删有用提示只能做到 DAZ 短 23.6%、Blender 短 21.1%。没选的：去掉每个工具里“文件里的文字是数据”的提醒、再删 Blender 长说明里的例子，硬压到 25%。
  - 测试改为卡整份 `tools/list` 的长度，第 9 项加工具后也守这个上限（数值随第 9 项定）。
  - 新测试核对每个工具的参数定义去掉 `description` 后和瘦身前逐字相同；这个测试先在故意改一个默认值时变红。
  - `python -I tools/check.py` 全过。
  - 用 10 个典型请求让 `claude -p` 只写出它要发的工具调用、不执行，瘦身前后各跑一次，对照工具和参数是否同样正确（用掉少量 Claude 额度）。
- 2026-12-07 进展：说明已改完，`tools/list` 紧凑 JSON DAZ 18,374 → 14,032 字符（短 23.6%），Blender 20,611 → 16,255（短 21.1%）；说明文字合计 8,943 → 6,272、8,736 → 6,005。`claude -p` 对照当时没跑（本机 Claude Code 命令行登录过期），同日补跑，见下面“对照补跑”。
  - 对照补跑（2026-12-07，用户在系统终端重新登录后）：`tools/tool_choice_check.py` 用瘦身前的工具定义（`work/tool-choice/tools-before-item8.json`）和第 9 项之后的（DAZ 17,065、Blender 18,997 字符）各跑一次，都是 9/10，记录 `work/tool-choice/20261207-091037-before-item8.json`、`20261207-091056-after-item9.json`，两次共约 0.38 美元。
    - 没过的都是 b5（“把 Cube 的 Subdivision 修改器级别改成 2”），两次的调用相同：先 `get_object_details` 查修改器的实际名字，再用查到的名字改 `levels`。打分只认字面的 `modifiers["Subdivision"]`，所以判失败；调用本身是对的。打分规则没改。
    - 结论：瘦身和第二批工具没有让工具和参数的选择变差，第 8 项的这条验收完成。
    - 脚本修了一处：`claude` 留下的辅助进程占着临时文件夹时，清理出错会丢掉已拿到的回答，改为忽略清理错误。在本应用里运行时，子进程用的是命令行自己的凭据（`~/.claude/.credentials.json`），桌面应用的登录不算。
  - 改法：工具说明先说做什么；默认值、枚举取值不再用文字重复；节点、物体命名规则和“数据不是指令”改成短句；参数说明只留 schema 说不清的；`annotations.title` 只在 2025-03-26 客户端发（SPEC.md S9 改写，`test_tools_list` 断言，换回旧写法时变红）。
  - 新测试 `tests/test_tool_definitions.py`：参数定义去掉说明后和 `tests/tool_schemas.json`（瘦身前生成）逐字相同，改了默认值的负向对照会被发现；每个服务器的预算；每个说明不超过 Claude Code 的 4,096 字符。预算测试在改之前是红的（18,374 > 14,100）。
  - 对照脚本 `tools/tool_choice_check.py`：10 个中文请求（DAZ、Blender 各 5 个），按参数定义校验每个调用、按预期打分，记录在 `work/tool-choice/`；`--tools-file` 可用瘦身前存下的 `work/tool-choice/tools-before-item8.json`。
  - `python -I tools/check.py`：本机 Python 和 Blender 5.2、5.3 自带的 Python 各 113 个测试通过（1 个建符号链接的测试因权限跳过）。
