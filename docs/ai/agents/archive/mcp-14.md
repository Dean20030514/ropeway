# mcp 第 14 项：工具上下文

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：不分档：dsh 登记写 `toolLoading: on-demand`，每个说明的第一句 ≤ 157 字符；预算 DAZ ≤ 20,000、Blender ≤ 22,000 字符。
- 规则（当时的 `protocol/SPEC.md`）：S9
- 验收记录：`install-runs/item6-20261207-111108.json`

## 14. 工具上下文（原“工具分档”，已确认，2026-12-07 完成）

- 调研后的变化：
  - 四个客户端都已经能按需载入工具说明：Claude Code 和 Codex 一律延迟载入；Cursor CLI 用到时才载入；dsh 要在登记里写 `toolLoading: on-demand`，写了以后只列每个工具说明的第一行（最多 160 字符）。
  - 用启动参数分档，模型就看不到没开的那一档；运行中切换只有 Claude Code 和 dsh 认。
- 做法（不分档，用户选择，见“已答复”）：
  - 安装程序给 dsh 登记时写 `toolLoading: on-demand`。
  - 每个工具说明的第一句能单独成立，不超过 160 字符，由测试把关。
  - `tools/list` 的总长继续由预算把关，上限提到 DAZ ≤ 20,000、Blender ≤ 22,000 字符（用户选择）。第 11–13 项加工具时就按这个上限。
- 没选的两条：
  - 按原来的选择分档：用启动参数 `--tools core|all`，安装程序默认登记 core 一档（大约 10 个工具），要用全部工具就得重新登记。
  - 按需载入，再加运行中切换（`enable_tools` 加 `tools/list_changed`），但只有 Claude Code 和 dsh 认。
- 验收：
  - dsh 的登记在临时环境里带上 `toolLoading: on-demand`，第 6 项的安装验收（`tests/install/accept_item6.py`）照样全过。
  - 每个说明的第一句都不超过 160 字符，测试先在超长时变红。
  - 两个服务器的 `tools/list` 都守住新的上限。
  - 再跑一次第 8 项的 `tools/tool_choice_check.py`，结果不比这次补跑（9/10）差。
- 进展（2026-12-07，完成）：
  - 截断规则按 dsh 源码（deepseek-harness `packages/mcp/mcp-client/src/tool-loading.ts`）核对：取说明的第一行，合并空白，超过 160 字符时只留前 157 个再加 “...”。所以测试卡的是 157，不是上面写的 160：第一句正好 158–160 字符时会被截掉句号。
  - `tests/test_tool_definitions.py` 新增两项：每个工具的第一句大写开头、完整出现在 dsh 目录显示的文字里；另一项是负向对照（157 放得下，158 被截，160 整行显示，只看第一行，`e.g.` 不算句号）。改写前第一项变红，DAZ 12 个、Blender 11 个工具超长（`wait_for_job` 和 `send_*` 两边共用）。
  - 改写只动措辞：多数是把第一句后的冒号、分号改成句号，`get_scene_summary` 改成 “Start here: summarize …”，`set_environment`、`check_scene`、`set_world` 调了语序；参数和安全提示一条没删。改完 DAZ 19,379、Blender 21,990 字符，守住上限；最长的第一句 DAZ 143、Blender 150。
  - 安装程序给 dsh 的登记加 `toolLoading: on-demand`（`installer.py` 的 `dsh_text`），单元测试先红后绿；《安装与使用》写明这一点。README 和更新日志补了第 11–13 项漏写的内容（`set_keyframes` 两行、工具数 22/23、`wait_for_job`、`send_*`）。
  - `python -I tools/check.py`：三个 Python 各 137 项通过（1 项跳过）。
  - 重打发布包后，`tests/install/accept_item6.py`（记录 `work/install-runs/item6-20261207-111108.json`）50 项全过，含新加的 dsh 按需载入检查。第一次跑 49/50：Claude Code 升到 2.1.337 后，`claude mcp list` 只在信任过的文件夹里检查服务器，临时配置里没有信任记录，显示 “Not checked (folder not trusted)”。验收脚本改为在临时配置里信任它运行的那个文件夹；先用小实验做了对照（不信任 Not checked，信任后 Connected）。
  - `tools/tool_choice_check.py`（记录 `work/tool-choice/20261207-111233-after-item14.json`，约 0.21 美元）：按原判定 9/10，没过的 d4 其实答对了，模型用的是第 12 项新增的 `send_to_blender`（`export.active_morphs: true`），原判定写于第 8 项，只认分两步送。判定改为两种送法都认（三个负向对照都判失败）后，同一份记录重判 10/10；前两次记录重判仍是 9/10（b5）。上次没过的 b5 这次过了。只跑了一次，模型的回答本身有波动。
  - 第 11–14 项一起提交（`179c23a`，提交前 `check.py` 三个 Python 各 137 项通过）后，用户在对话里同意（“提交并重装”），用重打的发布包在应用外运行 `install.cmd --yes`，退出码 0：服务器和 Blender 5.2、5.3 的扩展换成新版，DLL 已是第 13 项那版（`e8214090…`），没弹 UAC；Codex、Cursor 的登记内容没变，没有改写。`install.cmd status` 显示四个客户端的登记都指向本项目；装好的服务器和两个 Blender 版本的扩展与发布包、仓库逐字节相同，dsh 两个配置档的 `daz`、`blender` 都带 `toolLoading: on-demand`。当时 DazBlenderBridge 的会话开着一个 `BxLinkG9` 测试实例，没有碰它。
