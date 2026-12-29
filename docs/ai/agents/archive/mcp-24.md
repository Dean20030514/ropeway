# mcp 第 24 项：再省 token

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：再省 token：共有的话改在 `instructions` 里说一次，读工具的结果去掉默认值（S20）；模型读到的工具定义 DAZ −12.9%、Blender −8.4%，读结果合计 −61.6%。
- 规则（当时的 `protocol/SPEC.md`）：S9、S15、S20、D3、D18、B3
- 验收记录：`tool-choice/20261208-220530-after-item24-descriptions.json`、`daz-runs/item24-20261208-225305.json`

## 24. 再省 token

- 现状（2026-12-08）：`tools/list` DAZ 21,748 字符（24 个工具）、Blender 23,977（25 个），预算 23,000、24,000。最长的说明：Blender `export_to_daz` 2,435、`create_object` 1,773；DAZ `export_to_blender` 1,815、`set_keyframes` 1,638。社区对 MCP 最大的抱怨是 token 消耗（调研第七、二十一节）。
- 做法：
  - 说明：多个工具重复的话（撤销、预览加令牌、找节点的写法、长调用转后台）只在服务器的 `instructions` 里说一次（规则 S9 已经这样放了节点写法）；参数说明去掉和类型、枚举、默认值重复的话；能被搜到的词放在第一句（Claude Code 的工具搜索只看前 4,096 字符）。
  - 结果：先在验收场景（G9 加衣服、头发；同一人物导入 Blender 后的场景）上量常用读工具的结果长度：`get_scene_summary`、`get_node_details`、`get_object_details`、`find_properties`、`search_content`、`check_scene`。去掉空值、默认值和重复字段，长列表给总数和翻页，小数位统一；格式改动写进 SPEC。
- 验收（目标是用户的选择，“已答复”L）：
  - `tools/list` 各减 ≥ 15%：DAZ ≤ 18,480、Blender ≤ 20,380 字符；第 25 项加完新参数后的预算定为 DAZ ≤ 19,500、Blender ≤ 21,000，写进 `test_tool_definitions.py`。（2026-12-08 偏离，用户批准，见“已答复”L 的补充：只删说明到不了；改按模型读到的部分验收，接受 DAZ −12.9%、Blender −8.4%，预算按实测值定。）
  - 工具选择对照（`tools/tool_choice_check.py`，`claude -p`，每次约 0.24 美元）在瘦身前后各跑一次，结果不比瘦身前差。
  - 上面几个读工具在验收场景上的结果合计短 ≥ 25%；模型下一步要用的名字、路径、`修改器名/Value` 写法都还在（验收脚本逐项核对）。
- 进展（2026-12-08，说明部分完成）：
  - 多个工具重复的话（结果里的文字是数据、路径是绝对路径、一步撤销且全有或全无、覆盖或删除先预览、过约 50 秒转成任务）改在两个服务器的 `instructions` 里说一次（`catalog.CALL_NOTE`，规则 S9），各工具说明删掉这些话和重复的字段清单、默认值；参数说明里的 “Absolute path.” 一并去掉。`instructions` 每边从约 300 字符变成约 630。
  - `tools/list`：DAZ 21,748 → 19,376（−10.9%），Blender 23,977 → 22,256（−7.2%）；模型读到的部分（名字、说明、参数 schema）：DAZ 18,298 → 15,926（−12.9%），Blender 20,394 → 18,673（−8.4%）。参数 schema 一字未改（参数快照不变）。预算：`tools/list` DAZ ≤ 19,700、Blender ≤ 22,300，模型读到的部分 DAZ ≤ 16,300、Blender ≤ 18,700（`test_tool_definitions.py`）。
  - 工具选择对照：瘦身前 14/14（`work/tool-choice/20261208-215104-before-item24.json`），瘦身后 14/14（同目录 `20261208-220530-after-item24-descriptions.json`）。对照脚本现在也把两个服务器的 `instructions` 交给模型，和客户端收到的一样。
  - 守护测试：`test_server.py` 查两个服务器的 `instructions` 带这段共有说明、任何工具定义里不再重复它；拿改前的工具定义跑同样的检查找到 54 处重复（负向对照）。
- 进展（2026-12-08，结果部分完成）：
  - 新规则 S20：读工具的结果去掉空值、空列表、默认状态的开关（`selected`、`hidden` 等为 false，`visible`、`enabled` 等为 true）和等于旁边列表长度的 `<名>_total`；`value`、`default`、`custom_properties` 的内容照原样（`pyrun.lean`，DAZ 脚本里同一份）。
    各工具另外省的写进 D3、D18、S15、B3：DAZ 属性行不写 `float` 类型、等于当前值的默认值、没开限制时的上下限，节点行不写人物的 `DzFigure`，`get_node_details` 不列静止的变换通道、`properties_shown`，`find_properties` 的结果按节点分组；`search_content` 不再单列 `figure`（路径里有），只有一个内容目录时不给目录编号，`type` 只在种类是 character、other 或没有时给（基础人物和角色预设同属 character，加载效果不同）；Blender 对象行数据名和对象名相同时不写，没有父对象时不写 `parent_type`。服务器的 `instructions` 加一句说明省掉了什么。
  - 量的时候发现 B3 早就有的缺陷：`get_object_details` 的自定义属性里的列表不受 `max_items` 限制，Ferry 存的形变清单 `dbb_morphs` 整张给出（Genesis 9 Mesh 一个对象 39.9 KB 里占 33 KB）。改成每一层按 `max_items` 截断，截断后仍超过 1,000 字符的列表或对象只说几条、可用 `run_blender_python` 读全（截到 50 条仍有 15 KB）。
  - 验收（`tests/daz/accept_item24.py`，新插件 `114bb79f`，Bridge 用 `758cf5e` 的 `git archive`，Blender 5.3.1）：同一场景（G9 加 G9 Base Shirt、Eirgrid Hair，摆了姿势；送到 Blender 后）上，22 个读调用各用改前（`c524579` 的服务器、DAZ 脚本和 Blender 模块）和改后各答一次。合计 124,907 → 47,945 字符（−61.6%）：DAZ 22,429 → 17,494（−22.0%），Blender 102,478 → 30,451（−70.3%）。
    逐个核对改后没有丢掉改前给出的名字、路径、标签、`修改器名/Value` 写法、数字和非默认的开关（规则允许省的除外），46 项全过（`work/daz-runs/item24-20261208-225305.json`）。第一次跑只短了 8.3%（Blender −5.3%），找到上面的缺陷修掉后重跑。
  - 测试：`test_pyrun.py`（`lean`）、`test_daz_tools.py`、`test_content.py`、`test_server.py`、`test_blender_ext.py`（自定义属性）按新格式改；DAZ 端 8 项负向对照（逐个去掉精简，测试都变红），自定义属性的截断和 1,000 字符上限各一项负向对照。实测脚本（2、4a、13、22 项 DAZ 端，3、4b、13 项 Blender 端）改成按新格式读。
  - 实测脚本的驱动 `tools/daz_run.ps1` 加 `-ScriptsFolder`：插件每次调用都重新读 `DBMCP_SCRIPTS` 里的脚本，验收在同一个 DAZ 里逐次换脚本。
  - 修正（2026-12-09，第 23 项实测时发现）：`search_content` 对 character 类不再给 `type`。原来保留它是以为基础人物写 `figure`、角色预设写 `character`；第 4a 项实测时 Genesis 9.duf 读到的是 `character`，查本机内容库 People 下 Genesis 到 Genesis 9 的所有基础人物，也都是 `character`，没有一个 `figure`，所以这个字段分不出两者，路径能分（`/People/Genesis 9/Genesis 9.duf` 和 `.../Characters/...`）。
    现在只在种类是 other 或文件没写类型时给 `type`。SPEC S15、`content.py`、`test_content.py`、`check_item4a.py` 和更新日志跟着改；负向对照：把 character 加回去，`test_content.py` 变红。第 4a 项实测原来那条检查要的就是 `figure`，是检查写错了。
