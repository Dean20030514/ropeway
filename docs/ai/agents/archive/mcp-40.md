# mcp 第 40 项：工具结果改用紧凑 JSON

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：工具结果改用紧凑 JSON，删掉照 Python 写法的 `pyjson.rs`（Rust 少 292 行），报错改用 JSON 引号；实测记录里的结果短 6.6%，样本的输入 token 约少 6.0%；金样有意重录（`c2e446a`）。
- 规则（当时的 `protocol/SPEC.md`）：S13
- 验收记录：一次性脚本的对照（见历史）

## 40. 工具结果改用紧凑 JSON

- 现状：工具结果的文字照 Python `json.dumps(value, ensure_ascii=False)` 写，逗号、冒号后带空格；`rust/src/pyjson.rs`（316 行）照 Python 写数字、字符串和报错里的 `repr()`，是第 30 项为了和 Python 版逐字节相同留下的。JSON-RPC 消息和信箱记录本来就是紧凑写法。
- 做法：模型读到的结果文字改成紧凑写法；只为照 Python 写法存在的部分（浮点的 `repr`、`%g`、`repr()`）换成 Rust 的写法，报错文字跟着变的地方同步测试；安装程序写的配置文件照旧缩进。规格里写到结果格式的地方同步。
- 量：改前后拿 `work/` 实测记录里的结果和两段对照会话比字符数；token 用一次 `tools/tool_choice_check.py`（`claude -p`，用 Claude 额度）对照改前后的输入 token。12-16 估的是字符短 6.4%。
- 验收：金样有意重录（提交里说明）；`tools/check.py` 全过；负向对照：结果文字里留一处空格，对照会话报出那一行。
- 和规划的出入（2026-12-17 记，交付时报告）：`tool_choice_check.py` 只把工具定义和请求发给模型，不发工具结果，也不记 token，量不出结果文字的变化。改用同样的 `claude -p`（无工具、无 MCP、临时文件夹）直接发两份结果文字，对比输入 token。一次性脚本，不进仓库。
- 完成（2026-12-17）：
  - 服务器：
    - `pyjson.rs`（341 行）删掉，换成 73 行的 `text.rs`。剩下的是：JSON 引号、确认令牌用的排序键、按字符数的长度和截断。
    - 其余 JSON 都用 serde_json 自己的写法：结果、JSON-RPC 消息和信箱记录都是 `to_string()`，安装程序的文件用 `to_string_pretty()`（`install.json` 从缩进 1 格变成 2 格）。
    - 报错里照 Python `repr()` 写的单引号、`None`、`True`、元组都换成 JSON，比如 `missing argument "pid"`、`must be one of [512,1024]`、TOML 的 `Cannot declare "a" twice`。
    - 分钟数和秒数用 Rust 的 `{}` 写，浮点用 serde_json 的写法（`1e-05` 写成 `0.00001`，`1.5e-07` 写成 `1.5e-7`）。
    - Rust 一共少 292 行。
  - Blender 端：`reply`、`run_blender_python` 的值，以及 `custom_value` 的长度判断都改用紧凑写法。DAZ 端的 `JSON.stringify` 本来就是紧凑的。
  - 测试数据：假应用 `fakeapp.py` 和对照会话里假的应用回复也改紧凑。`parity_session.py` 的 `<token>`、`<version>` 替换规则原来只认带空格的写法，改成两种都认；重录后占位符的个数和原来一样，连录两次结果相同。
  - 规格 S13 写明结果用紧凑 JSON、报错用 JSON 引号；AGENTS.md 那句“金样录自 Python 版”顺手改了（规则文件改动）。
  - 量（数字来自上面那个一次性脚本）：
    - 字符：`work/` 60 份实测记录的 1366 条结果短 6.6%，单份 2.5–10.1%。对照会话 daz 那段的 13 个 JSON 结果块从 4,154 字符变成 3,825，短 7.9%；全部 47 个文字块只短 0.7%，因为大头是一个 40,000 字符的文本块。Blender 那段没有 JSON 结果块。
    - token：Opus 5.5，从上面的结果里取了约 8 万字符的样本，`claude -p` 各发一次。带空格的 45,347 个、紧凑的 42,647 个，少 2,700 个；去掉两边相同的提示约 650 个后，约少 6.0%（同一样本字符少 7.0%）。
  - 测试：
    - 金样重录，提交里说明。
    - `test_server` 四处断言跟着引号改了。
    - Rust 单元测试改成新写法：`catalog` 加了 enum 的报错，`text` 测紧凑、排序键和引号。
    - 新增 `test_blender_ext` 的 `test_results_are_compact_json` 和 `test_pyrun` 的一条断言。
    - 负向对照各自变红：服务器结果里留一个 `, `，对照会话报出 daz 第 111 行；Blender 的 `reply` 或 `pyrun` 改回带空格，对应的新测试失败。
    - `cargo xtask check` 全过。
