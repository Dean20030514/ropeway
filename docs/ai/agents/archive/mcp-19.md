# mcp 第 19 项：跟进 Ferry 0.2.0

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 完成摘要

- 做了什么：跟进 Ferry 0.2.0：`export_to_blender` 加 `simulation`（dForce 顶点缓存）和 `without_figure`；`import_daz_package` 报 `attached_to`；联动工具带 `bridge_version`，两边不同时给 `note`。
- 规则（当时的 `protocol/SPEC.md`）：D11、D12、B13、B14、S18
- 验收记录：`daz-runs/item19-20261208-005240.json`、`item19-20261208-005734.json`

## 19. 跟进 Ferry 0.2.0（DazBlenderBridge 0.2.0）

- 现状：本项目最后一次和 Bridge 联测是第 12 项（12-07 09:59）。之后 Bridge 又提交了它的第 12.1–12.4 项，并发布了 Ferry 0.2.0，真实环境也装上了：脚本在用户内容库的 `Scripts/DazBlenderBridge`，`dbb_bridge` 0.2.0 在真实的 Blender 5.2、5.3 里。和本项目有关的改动：
  - 单独送衣服或头发（Bridge 12.4）：交换格式加了 `fitted_to`，版本仍是 0.10。只导出穿着的衣物时不带人物，Blender 导入时挂到场景里已有的同一个人物上，对不上就当独立人物导入并给警告。
  - 清单加了 `content_dirs`；Blender→DAZ 存衣服时，没设内容目录就存到第一个存在的内容目录，不再问（Bridge 12.2）。
  - Blender 端去掉了“信箱文件夹”偏好；DAZ 插件加了 File > Send To 菜单，两边版本不一致时有提示（Bridge 11.1）。信箱的写入、presence、认领规则没变，`protocol/SPEC.md` 的 “Relation to DazBlenderBridge” 不用跟着改。
- 做法：
  - `export_to_blender`：只给衣物节点时照样交给 Bridge 导出，结果里写明这是单独送的衣物、对应哪个人物。
  - `import_daz_package`：结果里报出衣物挂到了哪个人物；没挂上时带上 Bridge 的警告。工具说明各补一句，守住预算。
  - `load_from_blender`：核对 `content_dirs` 加上“没设就存到第一个内容目录”以后，“已存在的文件要 `replace`”的检查还对不对得上 Bridge 实际写的位置，对不上就改。
  - `send_to_*`：DAZ 端 Bridge 脚本和 Blender 端 `dbb_bridge` 的版本不一致时，结果里提醒用户从同一个 Ferry 版本装两边。
  - 开工前的发现（2026-12-07，读 Bridge 源码）：
    - Bridge 的 Blender 导入结果里，挂上已有人物的对象带 `attached_to: {figure, armature}`（它的 `AGENTS.md` 把这列为公开接口）。
    - `exportPackage` 有 `contentDirs` 选项，不给时清单的 `content_dirs` 写 DAZ 映射的内容目录，也就是用户真实的内容库。实测里 Blender→DAZ 存衣服必须指到运行文件夹里的临时内容目录，不能落进真实内容库。
    - Bridge 第 10.3 项（12-07）加了 `simulation`：随动画导出 dForce 模拟结果（顶点缓存）。`export_to_blender` 还没有这个参数；加不加是范围变化，本项开工时问用户。
  - 进展（2026-12-08，本地部分完成）：
    - DAZ `export_to_blender`：新参数 `simulation`（没有 `animation` 时 `invalid_arguments`，什么都不写），原样交给 `exportPackage`；结果的 `animation` 加 `caches`；新结果 `without_figure`：给的节点里，贴合目标不在这次导出里的（按 `elementID` 比较），列出它和它的人物，`next` 说明只有人物已导入 Blender 时才挂得上。没有读 Bridge 写的对象文件来取 `fitted_to`：那里有骨骼中心和顶点样本的大数组，DS 6.26 上 `JSON.parse` 大数组会崩（工具脚本里的旧注释）。
    - Blender `import_daz_package`：Bridge 报告里带 `attached_to` 的对象，结果行加 `attached_to: {figure, armature}`。四个联动工具的结果都带 `bridge_version`；`send_to_*` 两边不同时加 `note`。
    - 工具说明：`export_to_blender`、`import_daz_package` 写明要 Bridge 0.2.0+、单独送衣服的行为和 `simulation`；预算测试按待答问题 K 改成 DAZ 23,000、Blender 24,000（现在 19,607、22,068）。参数快照 `tests/tool_schemas.json` 只多了 `simulation`。
    - 第 12.2 项（`content_dirs`）不用跟：它只改了 Bridge 自己的 Blender 界面；`export_to_daz` 一直要求明确给 `content_dir`。
    - SPEC D11、D12、B13、B14、S18 已写进新行为。测试：`test_daz_tools`、`test_blender_ext`（新 `test_attached_rows`）、`test_send`（新 `test_different_bridge_versions`）都过；四道新检查逐个去掉后对应测试都变红。
    - Blender 端重跑（5.2.5、5.3.0，Bridge 仓库当前的扩展）：第 5c、5d 项各 31 项全过（`work/blender-runs/item5c-20261208-003157`、`item5d-20261208-003302`）。第 5a、5b 项没过：它们导入 12-06 DAZ 端导出的旧包，交换格式 0.9，现在的 Bridge 只读 0.10，工具照规则拒绝了；5b 后面的失败都由此而来。要等 DAZ 端第 5a 项重新导出（第 22 项重编插件后），再重跑这两项。另外 5b 有一条写死“正好 16 个工具”的断言早已过时（第 9、11–13 项加了工具），改成和 5a 一样只和目录逐个对照，标签里的旧数字也去掉了。
    - DAZ 端实测：新验收 `tests/daz/accept_item19.py`（子代理照第 12 项写，本会话运行）。独立实例 McItem19，`-RepoScripts`（插件的 C++ 从第 13 项起没变，所以用已装的插件跑仓库里的工具脚本，不用重编重装），Bridge 用它已提交的 `5e237e2` 经 `git archive` 导出的副本（它的工作区有 90 个文件没提交，属于它自己的会话）。
      - Blender 5.3.0 一轮（`work/daz-runs/item19-20261208-005240.json`）：功能检查全过。G9 单独送过去后，只送 LVA 衬衫（dForce 衣服），`without_figure` 列出它和 Genesis9，Blender 里衬衫的行带 `attached_to`，挂在第一次送来的 G9 骨架上，没有第二套骨架，两次撤销复原；Blender 里没有 G9 时衬衫单独导入、带 Bridge 的警告、没有 `attached_to`。
        dForce 模拟播放范围 30 帧后带 `animation`、`simulation` 送：导出 `caches` ≥ 1，Blender 里衬衫第一个修改器是 Mesh Cache，第 15、29 帧和 DAZ 的缓存形状差在 0.001 cm 内；只给 `simulation` 被拒、什么都不写；两边版本都是 0.2.0，没有 `note`；DAZ 里的键、时间、撤销记录和模拟结果都没变。
      - 唯一失败的一条是“内容库没被改过”：报出的是两个内容库的根文件夹本身（修改时间 00:52:42，正是 DAZ 启动那一秒），下面没有任何新的或改过的条目。用最小配置再启动一次隔离 DAZ（`daz_run.ps1 -NoListen`，不给 Bridge 脚本，脚本只报已启动）：启动后 2 秒两个根文件夹的时间同样变了，里面什么都没留下。所以这是 DAZ 启动时自己做的，和本项目的工具无关；以前每次隔离实测都会这样，只是没查过。验收改成：根文件夹本身的时间变化记成注释，根目录下任何新建或改动仍然失败（在临时文件夹里验证过：只在根目录建了又删 → 通过并记注释；下面写了文件 → 失败）。PowerShell 的 `Get-Item` 显示的文件夹时间会是 NTFS 缓存的旧值，要用 Python `os.stat` 看。
      - Blender 5.2.5 一轮（改了判定之后，`work/daz-runs/item19-20261208-005734.json`）：52 项全过，147 秒；两条注释：兄弟会话的一个 Blender 在这期间退出了，内容库根目录的时间变化（同上）。
    - `python -I tools/check.py`：第一次跑时 Blender 自带的 Python 3.13 上 `test_different_bridge_versions` 报错：它在同一个测试里又注册了一遍假的 DAZ 和 Blender，后半段的调用没拿到 JSON（本机 3.15 上碰巧通过）。拆成两个测试，各用干净的环境后，三个 Python 各 142 项通过（1 项跳过）。
    - 本项完成到这里；还没做的：DAZ 端第 5a、5b、12 项和 Blender 端第 5a、5b 项的重跑（含“Blender 网格当衣服送回 DAZ、存进预期的内容目录”），按第 18 项的安排放到第 22 项重编插件之后，那时 DAZ 端也会导出新的 0.10 交换包。
  - 范围变化（2026-12-08，用户在对话里选“加”）：`export_to_blender` 和 `send_to_blender` 的 `export` 组加 `simulation`（默认 false，要和 `animation` 一起用），原样交给 Bridge。实测时用带 dForce 的衣服送一次，Blender 里有顶点缓存。原因：Ferry 0.2.0 已有这项功能，经 MCP 送不出去。代价：工具说明多约 150 字符。
- 验收：
  - 本地：`tests/daz_stub.js` 和 Blender 端的测试补上 `fitted_to` 的导出和导入结果，覆盖“只送衣服”和“挂不上”两条，并有负向对照。
  - 实测：独立 DAZ 实例，加 Blender 5.2.5、5.3.1 的临时配置；Bridge 用它仓库的当前提交。
    - G9 加一件衣服先送到 Blender；再在 DAZ 里只选那件衣服 `send_to_blender`，Blender 里衣服挂在原来的 G9 骨架上。
    - 从 Blender 把一个网格当衣服送回 DAZ，存到预期的内容目录。
    - 第 5a、5b、5c、5d、12 项的验收脚本用当前 Bridge 重跑通过。
  - 不碰真实环境里装的 Ferry；它在时 Bridge 自己的几项实测会拒绝运行，本项目的实测经 `daz_run.ps1 -BridgeScripts` 用仓库的脚本，不受影响（开工时再确认一次）。
