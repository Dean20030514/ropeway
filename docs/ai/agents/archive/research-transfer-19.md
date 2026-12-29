# 调研第三部分第 19 节：第三轮：第 31、34 项，根目录第 56 项，29.3，候选 R5（2026-12-18）

> 调研的原文，只作查阅：版本、产品名和路径都是当时的，“本项目”“本仓库”指当时的那一个，“本文件”指合并前的调研文件。总表、要点和索引在 [`docs/调研.md`](../../../调研.md)。

用户选了根目录第 56 项、第 31+34 项先做、29.3、候选 R5（plan.md “已答复”第 53 条）。四路只读子代理，另收了 DazBlenderMCP 会话自己的第 56 项调研；没开浏览器、没克隆、没跑 DAZ 和 Blender（第 30 项验收 2 另跑，结果记在 plan.md 第 30 项）。X 只用网页搜索，`site:x.com` 0 条。

增量（自第 18 节）：

- 版本：DAZ 公开版仍是 6.26.2026.30901，之后有私有测试版 32300、33617、35102。32300 修了 auto-follow 和 ERC 不跟着换了父节点的节点走，加了 `DzController.updateFollowNode()`；33617 修了行尾是 CRLF 或在 IDE 里改过的脚本 `getScriptFileName()` 为空、相对路径的 `require()` 因此失败；另有几处 QVariant 的修复。Blender 最新仍是 5.2.6、5.3.1；Python 3.15.3、Rust 1.100.1、serde_json 1.0.157、flate2 1.1.11、windows-sys 0.101.0、pyo3 0.30.1 都是最新。
- 同类工具：DazToBlender 已无人维护（#238）；Diffeomorphic 只做维护（5.3.0，11-26；#132 推送地址为空、#133 HD 的 UV 丢失，都不影响我们）。
- SAC：dcc-mcp-blender#387 和我们的 `_core.pyd` 是同一种情形（事件 3077、3089，策略 VerifiedAndReputableDesktop）；whitebox#64 是更新时 `.pyd` 被锁（第 18 节 Plumber 的改名办法）。
- 借 DAZ 名义放恶意软件的仓库，别下：eragonz98/daz-3d-ai-enhancer-toolkit、explozion/daz-3d-ai-genesis-utility、Flashpuhelix34/daz3d。
- 需求：12-10 以来很少。

第 31 项（Geograft 形变跟随宿主，接第 18 节）：

- 要用的接口：`DzSkeleton.fmAutoFollow`/`fmRedirect`（`getFollowModeControl()`）、`getLocalValue()`、`getRawValue()`、`getFollowValue()`（= 当前值 − 默认值，加法）、`getFollowProperty()`；文档里没有的 `getScaledFollowValue()`、`applyControllersInverse(tm, raw, local)` 实测时一起探。
- “跟随宿主”按 `getFollowProperty()` 所属的节点判断（`pointersAreEqual` 或 `elementID`；`===` 在 4.24 上不可靠），不按名字。
- projected 形变在脚本返回之后才生成：值要在第二次运行里读，并核对没有新增 filePath 为空的 projected 形变。
- 做法同第 18 节、“已答复”第 49 条，不变：先设宿主、settle，再把跟随宿主的移植物形变的原始值设成 `原始值 + 目标值 − getValue()`；改在 `dbb_import.js` 设形变值的地方（约 1340–1344 行）。32300 的修复说明 auto-follow 在换父节点时出过错，6.26 公开版上要在载入后核对。

第 34 项（DAZ Script 的重复，接第 18 节候选第 17 条）：

- `require("./dbb_util.js")` 用相对路径；新模块没有状态，不用顶层 `this`（模块里它是 `module.exports`），不用 `include()`（模块里被拒）。
- 33617 修的 CRLF 缺陷落在 `.dsa` 入口脚本上：保持 LF（`.gitattributes` 已是）。
- 验收 2 只覆盖载入和轮询：`handleClaimed` 调的 `dbb_import.js` 本来就要 `dbb_export.js`。
- 静态检查：dazscript-types 加 tsc 只能部分用，而且要 Node（与全局约定不合）；可以写一个 Rust xtask 检查 `require` 的路径和导出名，但没找到这类事故（`platform-facts.md` 第 536 行的 `getAllBones is not a function` 与此无关），按全局约定建议不加，由用户定。
- `dbb_export.js` 1145–1147 行的警告对没有来源的公式也说 “ERC type not supported”；改措辞会影响 DAZ汉化的译文。

根目录第 56 项（一个 Cargo 工作区）：

- 特性只在一次调用选中的包之间合并（`resolver.feature-unification` 仍不稳定，rust-lang/cargo#14774）。各命令保持显式的 `-p` 列表时特性不变，dbmcp 不会带上 pyo3；只有 bridge 的 `--workspace` 多出 windows-sys 的 5 个特性。用 `--workspace` 的两处：mcp `check.rs:43`、bridge `check.rs:52`。
- 一个工作区里有两个叫 `xtask` 的包直接报错，要先改名。
- `[profile]` 只读根清单，包级覆盖设不了 `lto`。mcp 的 release 是 lto=true、codegen-units=1、strip=true，bridge 用默认。做法 (a)：默认 release 加一个继承它的 `mcp-release`（建议）；(b)：两边共用 mcp 的设置。
- `.cargo/config.toml` 从当前目录往上读：深层的字符串覆盖浅层，数组拼接。
- 写死的路径：mcp `check.rs:60`、`pyd.rs:64`、`release.rs:415`、`claude_check.rs:22`、`live/client.rs:25`；bridge `pymodule.rs:35`、`release.rs:547`；`crates/dbb-format/tests/common/mod.rs:102` 和 `tests/synth_fixtures.py:42` 互相对应，要一起改。
  mcp `accept/blender5.rs:136-138`、`tests/blender/item5a_scene.py:49` 的 `CARGO_TARGET_DIR=bridge\target` 在第 56 项那次提交里改（AK）。`cargo metadata --no-deps` 给出 `workspace_root`、`target_directory`，可以代替写死的路径。
- `mcp/xtask/src/pyd.rs` 23、104 行读 `mcp\Cargo.lock` 算 `build_id`，合并后会坏。
- 锁文件两边先对齐（mcp 6008e22 已做：indexmap 2.15.0、zlib-rs 0.6.10）。
- 产物逐字节相同的对照：MSVC 链接加 `-Clink-arg=/Brepro`，合并前后各编两次比哈希。
- 陷阱：`build\rust`、`target` 里的旧产物会让检查照样通过，负向对照是先把它们改名；快照要拍整个仓库；根目录加 `.gitignore`；删掉子目录清单里的工作区部分和两份锁文件。
- 顺序建议：对齐锁文件（已做）→ 加 /Brepro 编两次做基线 → 两个工作区还在时先改 xtask 的包名 → 路径和 `-p` 列表 → 根工作区 → 核对。先例：device-envoy。

29.3（格式库第三批）：

- 四次提交：C1 SHA-1 加 pose、camera、sliders、dson；C2 arkit、facecap、ifacialmocap、animation；C3 material（最难：8 个节点类、私有辅助函数、`recipe(resolve=callable)`）；C4 mailbox，接到 `daz/plugin/mailbox`，排在第 32 项之前。约 8–11k 行 Rust。
- `sliders.property_name` 的 SHA-1 要逐位一致；`dson.file_url` 要和 `urllib.parse.quote` 一致（DazBlenderMCP `blender5b.rs:287` 依赖它）。
- `tools/fake_ifacialmocap.py` 依赖 `synth.capture_curves`：建议挪到 29.4 和 `synth` 一起换，这是对规划的偏离，要用户定。

候选 R5（测试驱动换 Rust）：

- DazBlenderMCP 的做法：`cargo xtask accept <side> <item>`、`daz-check`、`daz-run --then-check`。
- bridge 的驱动脚本：约 2357 行现在就能换，1241 行要等 29.3，1248 行要等 29.4；`_support.py` 在 Blender 里跑，留 Python。
- 分四批 R5.1–R5.4，放进 `bridge/xtask/src/accept/`，排在第 56 项之后。
- 根目录第 57 项要合并 daz-run 等辅助函数：R5 排在 57 之前会多出第三份同样的辅助函数，所以建议排在 57 之后。
