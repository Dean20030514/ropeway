# 第 61 项：`mailbox.pyd` 只留扩展用的

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：`mailbox.pyd` 只留扩展用的导出，小了 13.5%；测试改成照规格直接写请求、读回执（`c072b1d`）。
- 规则（当时的 `protocol/SPEC.md`）：M2、M4、M6、M8、M11
- 验收记录：`blender-runs/item3-20261218-034550`

## 61. `mailbox.pyd` 只留扩展用的（候选 o）

- 现状：`pyd/src/lib.rs`（487 行）导出 14 个函数、2 个类。扩展（`listen.py`）只用 `Listener` 和 `default_root`（12-18 核对）；`send`、`wait`、`take_reply`、`listeners` 只有 `test_pyd.py` 用，`inbox_path` 还有 `test_blender_ext.py`；`utc`、`parse_utc`、`presence_path`、`request_path`、`is_listening`、`withdraw`、`is_claimed`、`read_result` 没有 Python 使用者。
- 做法：删掉扩展不用的导出和它们的包装；两个测试从 Python 一侧给 `Listener` 发请求、读回执，改成照 `protocol/SPEC.md` 直接写请求文件、读回执文件（标准库 `json`），不再借 `.pyd` 里服务器那端的函数。规格不变。
- 验收：`cargo xtask check` 全过（三种 Python）；两个测试的用例数和断言不减；负向对照：请求文件少一个必填字段时监听端拒收、测试变红；报告删了多少行、`.pyd` 小了多少；Blender 第 3 项实测在 5.3.1 上重跑一次。
- 代价：测试里多一个写请求文件的小函数，重复了规格的一部分（也正好从外面查规格）。
- 换序（2026-12-18，用户在对话里选“先做第 61 项（推荐）”）：第 52 项的子代理还要 60–90 分钟，两项改的文件不重叠，本项提到第 52 项之前做、先提交。
- 2026-12-18 完成：
  - `pyd/src/lib.rs` 534 → 351 行：删了 `utc`、`parse_utc`、`presence_path`、`inbox_path`、`request_path`、`listeners`、`is_listening`、`send`、`withdraw`、`is_claimed`、`take_reply`、`wait`、`read_result` 和常量 `REFRESH_S`、`STALE_S`、`CLAIM_WAIT_S`，`Listener` 的 `presence()`、`pending()`、
    `heartbeat_s` 读写（构造参数 `heartbeat_s` 留着）。留下 `Listener`、`Call`、`default_root`、`APPS`、`BUILD`、`__version__`，和做法不同的一处：`MailboxError` 也留着，留下的 `start()`、`tick()` 会抛它。release 版 `mailbox.pyd` 748,544 → 647,680 字节（−13.5%），debug 版 1,587,200 → 1,410,048。
  - 测试：`_support.py` 加了照规格写请求、读回执和在场文件的几个函数（M2、M4、M6、M8、M11；+86 行），`test_pyd.py` 和 `test_blender_ext.py` 改用它们。和验收不同的一处：测 `wait()` 把回调的异常交回调用者的那条随 `wait()` 删了（规则 M9 在 `mailbox/src/listener.rs` 照样有测试）；新加一条：请求缺 Request 表里九个必填字段中的任何一个都回 `internal`，字段齐全的照常执行。用例数 9 条不变。
  - `cargo xtask check` 全过（本机 Python 3.15.3、Blender 5.2、5.3 的 3.13.13 各 99 条，Blender 的两种各跳过原有的 TOML 1.0 一条）。负向对照：让测试写的请求缺 `sender`，`test_pyd.py` 9 条里 6 条变红；不缺时 9 条全过。
  - Blender 第 3 项实测 `cargo xtask accept blender 3 --versions 5.3`（5.3.1，带窗口和后台各一次）33 条全过，它起的 Blender 都已退出，用户的配置文件夹没变；记录在 `work/blender-runs/item3-20261218-034550`。
