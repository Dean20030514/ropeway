# 第 71 项：一个 Blender 扩展

> 做完的项的原文，只作查阅：做法、命令和路径都是当时的，“本文件”“本节”“本规划”指当时的规划。索引、用户的答复在 [`../history.md`](../history.md)。

## 71. 一个 Blender 扩展（原第 65 项的 Blender 部分，2026-12-23 完成）

- 用户原话：“执行第 71 步，然后停止：一个 Blender 扩展：两个扩展合成一个 ropeway”。提交：`a4befb2`、`3ac8b6c`（只挪文件）、`3ae2f7c`。
- 结果：
  - 扩展：`blender\ropeway`，id `ropeway`，名字 Ropeway。Ferry 的导入、导出和面板在根下（`daz.py` 是界面），mcp 的工具在 `ai\`，`listen.py` 是两边共用的一个监听，`__init__.py` 只管载入编译模块、偏好设置和“现在能不能工作”。两边原来的扩展删掉。操作符 id、`.blend` 里的 `dbb_*` 属性不变，绑在操作符上的快捷键照旧。
  - mcp 的 `import_daz_package`、`export_to_daz`、`apply_motion` 直接调同一个扩展里的模块。按名字找 `dbb_bridge`、比版本号、看函数有没有某个参数的代码都删了，工具说明里的版本条件也删了（Blender 的工具定义少 136 个字符）。
  - 监听：一份在场记录，工具调用和传送的包都在里面；`part` 从信箱核心、绑定和 `spec\MAILBOX.md` 的 M6 去掉。偏好里两个开关：接收 Daz Studio 发来的内容、接收 AI 助手的请求，都关掉就不监听。
  - 编译模块：合成一个 `dbb_format`。合并前量的（Blender 的 Python 里第一次导入）：`mailbox.pyd` 698,368 字节、约 1.5 ms；`dbb_format.pyd` 4,200,448 字节、约 13.5 ms，本来就带着信箱核心。合并后 4,251,648 字节。留两个只会让同一套核心装两遍。
  - Ferry 2026-12-17 的裁决（一个 zip 里带 `.pyd` 和 `.abi3.so`，不用 wheel）保留：AI 工具那一半也因此有了 Linux 版的模块。
  - 侧栏：Daz 和 MCP 两个标签合成一个 Ropeway，里面是 Daz Studio、Daz 滑块、动作、AI 助手四个面板（Blender 的界面规范要一个扩展一个标签）。
  - 命令行：`blender -b --command dbmcp` 改成 `--command ropeway`。第 66 项的表里没有写它，跟着扩展名改的。
  - 开发工具：`cargo xtask build-blender-ext` 在哪个文件夹里跑都一样，输出到根目录 `build\ropeway`，`--zip` 到根目录 `dist\`，并且把 zip 装进临时配置、跑一次 `--command ropeway`（CI 在 Linux 上跑它，等于证明扩展在 Linux 上能载入，没有改 `ci.yml`）。Blender 的实测驱动去掉了 `--bridge`；DAZ 的还有，只换 DAZ 脚本。两边的发布构建都核对编进扩展的 crate。旧的输出文件夹 `mcp\build\dazblender_mcp`、`bridge\build\dbb_bridge` 和两边 `dist\` 里的旧 zip 没有删（不在仓库里）。
  - 两个安装程序：装的是同一个 `ropeway-<版本>.zip`；看到启用着的旧扩展时在结果、`status`、`diagnose` 里写明是哪一个、怎么办，不拦；卸载时提醒这个扩展两样功能共用。
- 旧扩展还在、更新没重启时（Blender 5.2.6 和 5.3.1 实测，`test_update_synth.py`；细节在 `bridge\docs\ai\agents\platform-facts.md`）：
  - 旧扩展启用着：新扩展启用但不工作，侧栏、偏好设置和弹窗写明是哪一个；卸掉旧的、重启之后正常。不抛错是因为启动时 `register()` 抛错会让 Blender 把扩展连同偏好一起从设置里去掉。
  - 新扩展已经在工作时再启用旧扩展：Blender 不报错，操作归后启用的那个；到下次启动，新扩展认出它并停下。这一次会话里停用新扩展会报 “missing bl_rna”，重启就好。
  - Blender 开着时更新：文件换掉了，旧模块还在进程里，再导入也不报错；新扩展比较 `dbb_format.build` 和模块里的 `BUILD`，提示重启。
- 行为上的变化：
  - 编译模块载不进时整个扩展都载不进；以前 mcp 的扩展只是不监听。
  - 旧扩展的偏好带不过来（换 id 等于装新扩展），写进了两边的用户文档；第 72 项由安装程序带过去。
- 调研（开工前，GitHub 和 Blender 的开发站）：同名类后注册的会顶掉先注册的，见 <https://projects.blender.org/blender/blender/issues/165012>；清单里没有“取代某扩展”的字段，见 <https://projects.blender.org/infrastructure/extensions-website/issues/411>；界面规范的侧栏标签一节，见 <https://projects.blender.org/blender/blender-developer-docs/src/branch/main/docs/features/interface/human_interface_guidelines/sidebar_tabs.md>。
- 检查：
  - 根目录 `cargo xtask check --require-blender`，退出码 0：Rust 946 个；Python 61 × 3 和 31 × 3 个（有一个在 Blender 的 Python 3.13 里跳过，原来就是：它的 `tomllib` 只读 TOML 1.0）。Linux 目标（`x86_64-unknown-linux-musl`）上类型检查通过。
  - mcp 的 Blender 实测（5.2.6 和 5.3.1，有窗口和后台），退出码都是 0：3（63 项）、4b（102）、5a（53）、5b（57）、5c（31）、5d（31）、9a（117）、11（27）、13（42）、22（115）、29（38）、46（55）、51（55）。5a 第一次有 2 项没过：我改动了一句错误提示里的格式名字，改回原句后重跑全过。
  - Ferry 的 Blender 检查（5.2 和 5.3）：`tests\blender` 里用生成数据的 41 个全过。用 12-17、12-18、12-23 的真实 DAZ 导出（复制一份再跑）：Genesis 9、geograft、动画、Rigify 动画、Rigify 自动启用、滑块、动作重定向，退出码都是 0。
  - 隔离 DAZ 和 Blender 一起（真实环境里装的是旧 DLL，不用换）：`accept link`（一键互传，5.2 和 5.3）、`accept link-camera`（只传相机和灯）退出码都是 0。
  - `accept link` 第一次有 2 项没过：测试实例里没有 `ROPEWAY_*` 变量。源码没有错，是编好的 `daz-run` 库里还留着第 70 项为“只设旧变量名”那次测试做的临时改动：改回来的文件带着旧的修改时间，cargo 没有重编。把所有 Rust 源码的时间更新后全部重编，根目录检查和这两项重跑通过。在那之前的隔离实例（本项的 3 次）设了旧变量名，真实环境里的旧插件认的就是它们，隔离没有破。
  - Ferry 的 HD 检查（`check_hd.py`，新导出一份）有 1 项没过：姿势归零后 161 万个点里 16 个差到 0.0038 cm（限 0.001 cm）。用第 71 项之前的扩展对同一份导出跑，结果一模一样，不是本项造成的；导入时写进去的误差 0.00004 cm，和 2026-12-05 验收时一样。记进候选（HD），没有在本项里查。
  - 旧扩展和更新没重启：`test_update_synth.py` 两个版本都过。负向对照（5.3）：去掉“旧扩展启用着就停下”的判断，6 项变红；去掉比较编译版本的判断，3 项变红。
  - zip：`cargo xtask build-blender-ext --zip` 和 `check_ext_zip.py` 退出码 0。安装程序：`cargo test -p ferry-install --test install_cmd -- --ignored`（真实的 Blender，测试配置）通过。
  - 发布包（只在本机打，验收完删掉，没有发布）：两边的 `build-release` 审核通过；Ferry 的 `accept release --no-daz` 退出码 0（安装的扩展和仓库里的导入同一个 Genesis 9，349,896 个坐标差为 0；卸载后真实环境没变）；mcp 的 `accept install 6 --no-daz` 退出码 0（46 项）。
  - `cargo xtask build-daz-plugin` 退出码 0，C++ 测试 4 + 8 个全过；信箱核心少了 `part`，`dsp_Ropeway.dll` 是 737,280 字节。
  - 没有跑：要把新的 `dsp_Ropeway.dll` 放进真实 `plugins` 的（`accept link --plugin`/`--quick`、`accept menu`、`accept daz *`，两个发布验收里 DAZ 那一段）。本项没有改插件的 C++ 代码，进插件的只有信箱核心去掉 `part`。Linux 上的编译、安装和载入由 CI 跑，CI 还没有跑过（没有推送）。
- 真实环境：没有动。Blender 5.2、5.3 里仍是旧版的两个扩展，`plugins` 里仍是旧的两个 DLL。

原来的范围和验收（从规划挪来）：

- 范围：
  - `dazblender_mcp`、`dbb_bridge` 合成一个扩展，id 照第 66 项定的。
  - mcp 的工具改成直接调扩展里的模块，不再按 `bl_ext.user_default.dbb_bridge` 去找。
  - 两个扩展的监听合成一个以后，去掉信箱核心里的 `part` 和 `spec\MAILBOX.md` M6 里说它的那句（第 70 项只去掉了 DAZ 插件用的那一半）。
  - 编译模块（`mailbox.pyd`、`dbb_format.pyd`）合成一个还是留两个，开工时量了再定；同时明说 Ferry 2026-12-17 的裁决（一个 zip 里带 `.pyd` 和 `.abi3.so`，不用 wheel）保留还是改。
- bridge 补：
  - Linux：合并后的扩展在 Linux 的检查里也要能载入。mcp 的 `mailbox.pyd` 要有 Linux 版，或者在 Windows 以外不导入它。
  - 新旧扩展同时启用会注册失败（操作符 id 相同）。快捷键按操作符 id 认，id 不改就保得住；偏好要在卸旧扩展之前读出来（见第 66 项）。
- 验收：
  - 两边的 Blender 实测：mcp 的 3、4b、5a–5d、9a、11、13、22、29、46、51；Ferry 照它的验收命令。
  - 旧扩展还在时的行为（第 72 项负责卸掉它）。
- 代价：Blender 换扩展 id 等于装一个新扩展，偏好设置带不过去（调研第二十七节），要在用户文档里写清楚。

## 71. 一个 Blender 扩展（已完成，2026-12-23）

- `blender\ropeway`（id `ropeway`，名字 Ropeway）：两边原来的两个扩展不再有；一个监听、一个编译模块 `dbb_format`、侧栏一个标签。`blender -b --command dbmcp` 改成 `--command ropeway`。原来的范围、检查和实测在 `history.md`。
