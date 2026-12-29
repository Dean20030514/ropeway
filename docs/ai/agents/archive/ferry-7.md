# Ferry 第 7 项：一键发送

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 已完成（2026-12-05，278851d、029c519）：本机信箱加自己写的 C++ 插件，不用 DazScriptServer（“已答复”第 8 条）。

## 7. 一键发送（可选，经自己的本机通道）

- 两端各加“发送到对方”按钮：检测到对方在监听时，自动导出并触发对方导入；检测不到就退回文件交换。
- 2026-12-05 改，用户批准（见“已答复”第 8 条）：不用 DazScriptServer。通道是本机一个“信箱”文件夹，请求、回执和在线状态都是小 JSON 文件（规格写进 `format/SPEC.md`）。Blender 端由扩展的定时器轮询；DAZ 端由自己写的小 C++ 插件（DS6 SDK）监视信箱，收到请求就运行本仓库的 DAZ Script 载入交换包。插件没装时，DAZ 里点 Load from Blender 直接载入最近一份待载入的包，不再弹文件框。通道按能给 AI to DAZ / AI to Blender 项目复用来设计。
- 验收：在独立实例里一键往返一次形变，结果与第 4 项相同；对方没在监听时提示清楚，不报错。

## 完成记录

- 第 7 项（2026-12-05）：已完成，两个方向都是一键。通道是本机信箱加自己写的 C++ 插件（见规划项第 7 条和“已答复”第 8 条）。
  - 实测：DS 6.26 里 `DzTimer` 只在脚本运行期间触发，脚本返回后不再触发（`tests/daz/probe_timer.dsa`）。不返回的脚本循环（`processEvents()` 加 `sleep(20)`）12 秒里跑了 409 轮，最长间隔 58 ms；信箱里的请求文件在下一轮就被发现；循环期间能执行别的脚本。`DzHttpHelper` 存在，连接被拒时 37 ms 内返回错误（`tests/daz/probe_resident.dsa`）。
  - 已做：信箱规格（`format/SPEC.md`“Mailbox”，信箱格式 0.1）和 Python 参考实现 `src/dbb_format/mailbox.py`；Blender 端默认开着“监听 DAZ Studio”，3D 视图侧栏 Daz 页有监听开关、状态和“发送到 Daz”按钮；DAZ 端 `dbb_link.js`，“Send to Blender”在 Blender 监听时让它马上导入，“Load from Blender”有待载入的包时先问要不要载入它，不弹文件框。
  - 验收（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 各一轮，`tests/link_g9.py`）：DAZ 一键发给 Blender，Blender 导入 G9 并回执（含导出约 11–13 秒）；Blender 雕刻、改姿势后点“发送到 Daz”，DAZ 点 Load from Blender 直接载入（约 0.3 秒）。结果与第 4 项相同：形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm，1380 个通道全部到位，唯一的提示是“不是内容目录”。没人监听、在线状态过期时提示“Blender 没在监听”且什么都不写；有在线状态却没人认领时 10 秒后撤回（测试里 3 秒）；超过一天的请求和名字不对的文件原样不动；默认信箱在系统临时目录，两端一致。
  - 负向对照：认领改成复制（非原子）后信箱单元测试 2 个失败；把一轮结果的形变增量改 0.1 mm、骨骼转 0.2°、回执改成失败、撤回改成未撤回，检查都判失败。
  - 插件的信箱核心（`daz/plugin/src/DbbMailbox.*`，只用 Qt Core，不依赖 SDK）已写好：在线状态、按时间排序的待处理请求、原子认领（`MoveFileExW` 不覆盖）、回执。`python -I tools/build_daz_plugin.py` 用 VS 2026 和 Qt 6.10.3 编译并跑 10 个单元测试，测试写出的在线状态和回执再过一遍 Python 校验器。负向对照：认领改成可覆盖后 `claimOnce` 失败；样例去掉 pid、时间去掉 Z、id 为 `..`、留下 .tmp，校验都报错。
  - DAZ 插件 `dsp_DazBlenderBridge.dll`（`daz/plugin/src/DbbPlugin.cpp`，DS6 SDK 6.26.2026.27900，用户用 DIM 装在公共素材库，只读引用、不进仓库）：每 0.5 秒看一次收件箱，每 5 秒刷新在线状态；有弹窗、忙碌光标或正在渲染时不动；认领后运行 Load from Blender（`{claimed, mailbox}`），脚本没写回执就由插件回一个失败；找不到 Load from Blender.dsa 时不写在线状态、不认领，请求留给手动载入。已装进 `C:\Program Files\DAZ 3D\DAZStudio6\plugins`（用户长期同意）。用户真实 DAZ 的素材库里没装本仓库的脚本，所以真实 DAZ 里插件只记一行“started”，不监听。
  - 验收（插件，`tests/link_g9.py --plugin`，DS 6.26 独立实例，Blender 5.2.3 和 5.3.0 各一轮）：Blender 点“发送到 Daz”，插件认领并载入，按钮 0.4–0.8 秒内拿到回执（“loaded”），DAZ 载入 0.2–0.3 秒，测试脚本没点 Load from Blender。结果与第 4 项相同：形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm，1380 个通道全部到位。插件的在线状态通过规格校验；超过一天的请求和名字不对的文件原样不动；DAZ 关闭时插件停止监听并删掉在线状态。
    不带 `--plugin` 时插件被 `daz_run.ps1` 压住（只记“started”），Blender 发送状态为“pending”，Load from Blender 照常载入，同样全部通过。
  - 负向对照：插件模式下发送状态、在线状态的检查在不带插件的那轮数据上都会失败；把结果里 DAZ 实例看到的 `DBB_MAILBOX` 改成共享信箱，`default_is_test_mailbox` 判失败。
  - 实测：DAZ 的日志有缓冲，进程被结束时最后几分钟的日志会丢，所以插件每写一行就 `flushLogBuffer()`。
  - 2026-12-05 修正（第 7 项完成后的修复，不属于第 8 项；用户经主会话发起）：认领和撤回改成独占创建标记文件，信箱格式升 0.2。
    - 原因：0.1 认领靠改名（`<id>.json` → `<id>.json.claimed`）、撤回靠删除，在 Windows 上都不排他，两个接收方可能载入同一个包，发送方也可能撤回已被认领的请求。DazBlenderMCP 会话先测出（2000 次里同一文件两次改名都成功 940–1250 次，改名和删除都成功 23–33 次）；本仓库旧代码实测（NTFS，两个线程同时操作同一请求，各 1000 次）：Python `os.rename` 两个都成功 980 次，认领和撤回都成功 57 次；C++ `MoveFileExW` 1000 次全部两个都成功。
    - 改法（`format/SPEC.md`“Mailbox”“Versions”）：认领和撤回都改成独占创建空标记 `<id>.claim`（Python `O_CREAT|O_EXCL`，C++ `CreateFileW` 的 `CREATE_NEW`，DAZ Script `DzFile.open(0x0040 | DzFile.WriteOnly)`，即 `QIODevice::NewOnly`），只有一方建得成；请求留在原处，回执写完后先删请求再删标记；接收方跳过有标记的请求；标记存在或请求已不在都算已认领。规则与 DazBlenderMCP 的 M7/M9 相同。0.1 的发送方会删掉 0.2 接收方正在处理的请求，两版不能共用信箱，所以升版本，互不读对方的消息。
    - 另外 `tools/daz_run.ps1` 给独立实例的 DAZ 设 `DBMCP_MAILBOX`（运行文件夹下的 `dbmcp-mailbox`）和 `DBMCP_LISTEN=0`，DazBlenderMCP 的插件（本机还没装）在本仓库的测试实例里不碰用户的 MCP 信箱，也不监听；`DBB_MAILBOX`、`DBB_SCRIPTS` 的含义不变。
    - 验收：新加的并发测试（`tests/test_mailbox.py` 的认领对认领、认领对撤回，`DbbMailboxTest::claimRace`）在旧代码上失败（数字同上），改后通过；负向对照：标记不带 `O_EXCL` 创建时，1000 次里两个都成功 1000 次和 837 次。`tools/check.py` 的 143 个自测在三个 Python 上通过；插件带 SDK 编译，11 个 C++ 测试通过，新 DLL 已装进插件目录（哈希与构建一致）。
      实机（DS 6.26 独立实例，Blender 5.2.3 和 5.3.0）：`tests/link_g9.py --plugin` 52 项检查全过，插件认领并载入（DAZ 载入 0.24–0.25 秒），形变增量最大差 2.3e-5 cm，骨骼旋转最大差 1.2e-5°、头部 4.6e-5 cm；新的 `claimMarker` 检查证实 DAZ Script 的 NewOnly 标记独占（第二次认领、撤回已认领的请求都失败，撤回后的请求认领不到，信箱不留文件），DAZ 看到了 `DBMCP_LISTEN=0`。
      不带插件的 `tests/link_g9.py` 51 项全过：Load from Blender 由 DAZ Script 认领 Blender 的请求并载入（0.20–0.29 秒），误差与上面相同。两轮后独立实例的文件夹和注册表键都已删除，`RecentFiles.txt` 被改后已还原，DazScriptServer 的设置和令牌文件不变。
    - 影响：DazBlenderMCP 复制了 `daz/plugin/src/DbbMailbox.*`（`claim()` 改为返回请求本身的路径、请求留在原处，新增 `markerPath()`、`finish()`，`kClaimed` 换成 `kClaim`，`kVersion` 为 0.2），它的 `protocol/SPEC.md`“Relation to DazBlenderBridge”里“改名认领、删除撤回”的说法随之过时。
