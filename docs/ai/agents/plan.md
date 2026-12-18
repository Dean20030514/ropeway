# 规划（仓库根目录：合并和跨两边的项）

> 状态（2026-12-18）：第 55 项进行中：两个仓库已合成 `DazBlender`（合并提交 `32a4a8b`），根目录的文件、两边跟着改的和跨两边的实测都做完了，进展见第 55 项末尾；剩用户的几步。第 56 项（一个 Cargo 工作区）12-18 由 Ferry 的会话做完，记录见该项末尾；第 57 项 12-18 做完了 sha256、zip、Windows 辅助、daz-run 四样（mcp 的会话），只剩信箱部分，照旧等 Ferry 第 32 项；根目录接下来是第 58 项，排在 mcp 41、64 之后。之后的顺序 55 → 56 → mcp 52 → 57 → mcp 41 → 58 → mcp 53，mcp 54 照旧由用户定。2026-12-18 两边各自选了本轮的任务：第 56 项由 Ferry 的会话做，排在它的第 31、34 项之后；mcp 的草稿把顺序改成 mcp 59 → 60 → 52 → 61 → 62 → 63 → 56 → 57 → mcp 41 → mcp 64 → 58 → 65 → mcp 53（mcp 规划的待答问题 AM；65 是同日 AN 插入的），第 57、58 项加了调研的补充，同日确认（mcp 规划的“已答复（2026-12-18，本轮选题）”）；候选 p 起草成第 65 项，同日用户答 AN：排在第 58 项之后（mcp 53 之前），开工前先实测，再起草做法和验收。
>
> 2026-12-18 加：第 66–74 项（合成一个产品）起草，同日 bridge 的会话审过，补充已写进（标“bridge 补”），同日用户确认（“照推荐确认”，待答问题 AQ、AR，见“已答复（2026-12-18，合成一个产品）”）。第 57 项的信箱部分并进第 69 项，第 58 项并进第 72 项，第 65 项并进第 70、71 项，mcp 第 41 项第三批变成 68.1，mcp 第 53 项由第 74 项替代。往后的顺序：第 55 项剩用户的几步；66 → 67 → 68.1，等 Ferry 32 → 35.0 → 29.4 的时候做 mcp 64、54，然后 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74（细节见“第 66–74 项的顺序和对已排各项的影响”）。上面一段是确认前的状态，留作记录。
>
> 本文件管两个仓库的合并和以后跨两边的项；两边自己的项照旧在 [`mcp/docs/ai/agents/plan.md`](../../../mcp/docs/ai/agents/plan.md)、[`bridge/docs/ai/agents/plan.md`](../../../bridge/docs/ai/agents/plan.md)（待答问题 AL）。第 55–58 项、它们的两节“已答复”和待答问题 AI–AL 是 2026-12-17 晚在 DazBlenderMCP 的规划里起草和确认的，2026-12-18 原样移到这里，编号照旧。移来的原文里：“本项目”指 DazBlenderMCP（`mcp\`），没标哪边的项号（52、41、43、44、53 等）是它的规划项，“Ferry 第 N 项”是 `bridge\` 的；文件路径相对 `mcp\`，标了 Ferry 的相对 `bridge\`。

## 规划项（按顺序）

### 第 55–58 项：两个仓库合成一个（2026-12-17 晚起草，同晚确认）

- 来由：用户 2026-12-17 晚同时向本会话和 Ferry 的会话提出“要不两个项目合并吧，感觉重合程度不低啊”，两边各起草了一份（Ferry 的是它规划的第 37 项，`e33b3c6`）。用户在 Ferry 的会话里看了两份的对照表，答“按这张表定”（Ferry 的会话 12-17 晚转达）：本节是唯一的合并规划，Ferry 的第 37 项改成指向本节，Ferry 提的四处补进本节（下面标“Ferry 补”）。同晚用户在本会话里确认（“已答复（2026-12-17 晚，两个仓库合并）”）；挪文件夹前在对话里再问一次。
- 对照表定下的（用户在 Ferry 的会话里答，本会话确认草稿时一并确认了）：
  - 布局：并列的 `DazBlender\bridge`、`DazBlender\mcp`（待答问题 AJ）。理由：一个仓库套在另一个仓库的根目录里，会继承那个根目录的 `.cargo\config.toml` 和 AGENTS.md，12-17 晚 `xtask.exe` 被覆盖就是这样来的。
  - 会话：两个会话并行，各在自己的子目录里，提交限定路径；DAZ、Blender 的重实测两边合起来仍然一次只跑一组。
  - 规划：根目录一份，管合并和跨两边的项；两边各留自己的（待答问题 AL）。
  - 共用的代码排成具体的项（第 57、58 项），不留作“以后的候选”。
  - 历史：两边各加一个“挪进子目录”的提交，再 `--allow-unrelated-histories` 合并（两份草稿相同）。
- AI（顺序）、AK（改对方子目录里的文件）同晚在本会话里答了，见“已答复”。
- 为什么（12-17 晚查的，行数是 `git ls-files` 的非空行）：
  - 核心功能不重：本项目的服务器（`rust/` 10,541 行）、DAZ 工具脚本（2,986 行）、Blender 工具（4,466 行）；Ferry 的格式库（`crates/` 18,037 行）、DAZ 脚本（`daz/Scripts` 5,799 行，其中 `dbb_export.js` 3,542 行）、Blender 扩展（`blender/dbb_bridge` 9,220 行）。Ferry 的数是它的会话在 `752d0ba` 上数的。
  - 重的是基础设施，两边各一份：信箱核心（本项目 `mailbox/` 2,483 行 Rust 加插件里约 480 行 C++，Ferry `daz/plugin/mailbox` 1,017 行 Rust，规则靠手工同步）；两个 DAZ 插件（每个 DAZ 实例都加载两个，所以要 `DBMCP_LISTEN`、`DBB_MAILBOX` 这些互相避让的变量）；两个 Blender 扩展；两套安装程序（Ferry `packaging/` 3,368 行，本项目 `installer.rs` 2,904 行，互相照着改写）；两套 xtask（`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run` 五个同名，zip、SHA-256、进程树、扩展打包互相改写）；两份隔离规则。依赖版本两边已经一样（`serde_json` 1.0.157、`flate2` 1.1.11、`windows-sys` 0.101.0、`pyo3` 0.30.1）。
  - 协调成本：本项目 58 个文件 619 行提到 DazBlenderBridge，Ferry 30 个文件 149 行提到本项目（`752d0ba`；它的代码里没有指向本项目的路径）。本项目的 `export_to_blender`、`load_from_blender`、`send_to_daz`、`apply_motion` 调 Ferry 的代码，Ferry 每改一次接口就要发消息约用法、按功能探测、做 `git archive` 快照，实测时还要请对方暂停测试。12-17 晚的事故：快照放在本项目 `work\` 下，cargo 顺着上级目录读到本项目的 `.cargo\config.toml`，Ferry 的 `xtask.exe` 覆盖了本项目的（已重编复原）。
  - 现在合最省：两边都没有远端、没发布过、没有标签；两边的安装记录里都没有仓库路径（已查），真实环境不受影响。
- 要改的裁决（AGENTS.md “Human decisions”、“Sibling repositories”）：2026-12-05 “两个仓库并列”（第 55 项改）；2026-12-05 “对方要的改动写成文字发给它的会话”（待答问题 AK）。“`protocol/SPEC.md` 各自一份”（2026-12-05，同日再确认）这次不动：只共用代码，信箱的文件夹、格式版本照旧各自一份，要不要合成一份放在候选 p。
- 顺序（待答问题 AI 的推荐）：先做完手上 Ferry 25.2、29.2 的四处替换（Ferry 等它删旧文件，第 55 项的负向对照也要用到它），然后 55 → 56 → 52 → 57 → 41 → 58 → 53；54 照旧由用户定。原第 43 项并进第 57 项，原第 44 项并进第 58 项。55、56 放前面：之后每一项都省掉跨仓库的协调。
  - Ferry 补：Ferry 等第 55、56 项做完才接着做，顺序 31、34（只改 DAZ Script），然后 29.3、32、35.0、29.4；所以第 56 项碰不上 Ferry 改 crate。第 57 项的信箱部分排在 Ferry 第 32 项之后（它改 SPEC.md “Mailbox”：在场文件拿不到进程号）。
- 每项开工前照本轮的做法先调研（GitHub、论坛）。

### 55. 合成一个仓库，行为不变

- 准备：
  - 两边各自做完手上的一项并提交：本项目是四处替换；Ferry 没有进行中的改动（HEAD `964b7a9`：它 12-17 晚收到本项目的 `cc3f5a7` 后删了 `tools/validate.py`、`tools/build_blender_ext.py` 和它们的测试，第 25.2 项做完）。两边在各自的 HEAD 上跑 `cargo xtask check`，记下测试数和跳过数做基线。
  - 基线（12-17 晚）：本项目 `3ddf55e`：Rust 289 个测试全过；Python 每种 99 个，本机 Python 不跳过，Blender 5.2、5.3 的 Python 各跳过 1 个。Ferry `964b7a9`（之后的 `acc4bf8` 只改文档）：Rust 337 个过、1 个忽略（`ferry-install` 的真 Blender 测试，`--ignored` 才跑）；Python 每种 190 个，不跳过。挪之前哪边再有提交就重跑那边的。
  - Ferry 补：两个会话都先结束。Windows 不让改名正在用的文件夹，两个会话的工作目录就在这两个文件夹里；用户关掉两个会话后挪文件夹，再在新路径开新会话。还会占着文件夹的（Ferry 的会话 12-18 列的）：桌面应用 Terminal 面板里工作目录在里面的标签、编辑器和 rust-analyzer、资源管理器窗口、从里面起的 DAZ 或 Blender；Defender、搜索索引偶尔短暂占住一个文件，脚本挪回原处后再跑一次就行。
- 做法：
  - 布局：新根目录 `C:\Users\16097\Desktop\DAZ\DazBlender`，下面 `bridge\`（原 DazBlenderBridge）和 `mcp\`（本项目），两边的内容原样。两个文件夹在同一个盘里改名挪进去，忽略的 `work\`（本项目 4.6 GB、Ferry 1.6 GB，规划里引用的运行记录在里面）、`build\`、`target\` 跟着走（缓存里有绝对路径，会重编）。
  - Ferry 补：CMake 的缓存记着绝对路径（两边的 `build\daz-plugin\CMakeCache.txt` 都有 `CMAKE_HOME_DIRECTORY`，指向原来的 `...\DazBlenderBridge\daz\plugin`、`...\DazBlenderMCP\daz\plugin`），CMake 不接受别的文件夹的缓存：第一次重编插件之前删掉挪过去的两个 `build\daz-plugin`（脚本只删缓存，编好的插件留着：Ferry 的 `link_g9 --plugin` 拿它和装好的比）。Ferry 的 xtask 从这份缓存读 `DAZ_SDK_DIR`，缓存删掉后它第一次 `build-daz-plugin` 要给 `--sdk` 或设 `DAZ_SDK_DIR`（SDK 在 `C:\Users\Public\Documents\My DAZ 3D Library\` 下）。
  - 历史：不改写，两边原来的提交号都不变，规划和记录里引用的提交号照样能查。12-17 晚定的做法（演练过，见下）是一次性的辅助脚本 `merge55.ps1`，和核对脚本 `verify55.ps1` 放在仓库旁的 `C:\Users\16097\Desktop\DAZ\DazBlender-premerge\`（不进仓库）。`pwsh -NoProfile -File merge55.ps1 -Phase all` 一次跑完两步，工作目录不能在两个文件夹里（脚本会查）：
    - 建库（`-Phase build`，只读两个旧仓库）：两边要在 main 上、没有未提交的文件、没有 stash、标签和别的工作树；各打一个 `git bundle --all` 放进 `DazBlender-premerge\`。在 `DazBlender\` 新建仓库，`fetch` 两边的 main，用临时索引（`GIT_INDEX_FILE`、`read-tree --prefix=<子目录>/`、`write-tree`、`commit-tree`）给两边各做一个只改路径的单亲提交“挪进子目录”，再做一个双亲的合并提交（第一个亲本 mcp，第二个 bridge；和 `merge --allow-unrelated-histories` 的结果相同）。不用在旧仓库里 `git mv`，两个文件夹一个文件都不动。核对：`main:mcp`、`main:bridge` 的树哈希等于两边 HEAD 的，文件数相同，两个亲本的上一个提交就是两边的 HEAD。提交作者用全局的 git 名字，新仓库不设本地 `user.name`（“已答复（2026-12-18，挪文件夹）”，脚本核对）；Ferry 那边的挪动提交和合并提交的标题也写它的第 37 项。
    - 搬（`-Phase move`，两个会话都关掉后）：再查一遍两边干净、HEAD 没变，两个文件夹改名挪进 `DazBlender\`，各自的旧 `.git` 挪到 `DazBlender-premerge\<子目录>.git`（留在子目录里，git 会把它当成嵌套的仓库）；`git reset` 之后 `git status` 必须是空的，`rev-parse --show-toplevel` 是 `DazBlender`。任何一步失败就把已经挪过去的挪回原处。最后删掉写着旧路径的 CMake 缓存（`CMakeCache.txt` 和它旁边的 `CMakeFiles`），编好的插件留着。然后在两边各跑 `cargo clean -p <自己的包>`（本项目 `dbmcp`、`dbmcp-mailbox`、`dbmcp-pyd`、`xtask`，Ferry 六个），依赖的编译结果不删：12-18 用一个小 crate 实测，文件夹挪过之后 cargo 把旧的编译结果照样算作最新（0.01 秒 “Finished”），编进去的 `env!("CARGO_MANIFEST_DIR")` 还是旧路径，`clean -p` 之后才是新的；两边 xtask 的 `util::root()` 和几个测试都靠它（Ferry 的会话提的，它记过一次同样的事故）。
  - 根目录只放：`.gitattributes`（同两边：LF，`*.ps1`、`*.cmd` 用 CRLF）、`AGENTS.md`（两边共有的安全规则、提交规则和按需阅读索引，两边 AGENTS.md 里重复的条目移过来）、`CLAUDE.md`（一行 `@AGENTS.md`）、`README.md`、根规划（本节和以后跨两边的项）。两边各自的 `AGENTS.md`、规划、`.cargo`、`Cargo.toml`、`xtask` 本项不动。
  - 两个会话共用一个仓库：各在自己的子目录里工作；提交一律 `git commit -F <文件> -- <路径>`（只提交这些路径，不会带上对方暂存的；它取的是这些路径在工作区里的整个文件，没暂存的改动也进去，12-17 晚实测：只想提交一个文件的一部分时先 `git apply --cached` 暂存那几块，再不带路径提交）；不用 `stash`、`reset --hard`、`checkout -- .`；DAZ、Blender 的重实测两边合起来一次只跑一组，跑之前告诉对方。写进根 AGENTS.md。
  - 跟着改的（合并之后单独一个提交）：
    - 本项目找 Ferry 的默认路径（`tests/test_blender_ext.py` 的 `BRIDGE_REPO`，`xtask/src/accept/blender5.rs`、`daz5a.rs` 里 `--bridge` 的默认值 `..\DazBlenderBridge`）改成 `..\bridge`；实测不再做快照，直接用同一次提交的 `bridge\`（仍可用 `--bridge` 指定别的）。
    - `daz24.rs` 的 `extract` 在本仓库根目录对固定的旧提交（`BEFORE`，`c524579`）跑 `git archive <提交> src blender daz/plugin/scripts`：演练实测合并后在 `mcp\` 里对合并前的提交归档，退出码 128（路径相对 `mcp/`，旧提交没有这一层）。改成在仓库顶层跑：合并前的提交照原路径，合并后的用 `<提交>:mcp`。`blender51.rs` 的 `git -C <bridge> status -- blender src`、`license_headers.rs` 的 `ls-files` 演练里照常。Ferry 的代码不调 git（查过）。
    - Ferry 里写作路径的 `..\DazBlenderMCP` 只有它 AGENTS.md 的一行（Ferry 的会话查过；它的 `docs/ai/agents` 提到本项目，但不是路径），改成 `..\mcp`。本项目文档里写作路径的 `..\DazBlenderBridge`（AGENTS.md 等）改成 `..\bridge`。
    - 写作路径的 `..\DAZ汉化` 改成 `..\..\DAZ汉化`：本项目 AGENTS.md 2 行；Ferry 4 处（AGENTS.md 2 行，`docs/ai/agents/live-testing.md`、`platform-facts.md` 各 1 行）。
    - Ferry 的 `acceptance-commands.md` 第 123 行对合并前的提交跑 `git archive`，在 `bridge\` 里会退出 128（同上）；第 59、110 行的 `git cat-file blob <提交>:<路径>` 照常。Ferry 的会话在挪后的改路径提交里改。
    - `work\` 里有些运行记录写着它自己的绝对路径（Ferry 12 个）：拿 `--run` 重新核对这些旧记录可能找不到文件；新的运行不受影响，不改。
    - Ferry 的 `.github` 在子目录里不会跑（现在没有远端，CI 随第 16、38 项暂停，恢复时挪到根目录）。
  - 本机的其它地方：Claude Code 的项目记忆里有几条记着这两个仓库的路径，挪完更新；会话照旧从 `DAZ\` 开（“已答复（2026-12-18，挪文件夹）”），记忆目录不变，只改记忆里写的路径。挪后 Claude Code、Codex 各问一次信任 `DazBlender`，由用户点。DAZ汉化 有 3 个文件 25 行提到这两个仓库，写成文字发给它的会话。
- 调研（12-17 晚，两个子代理查 git、Cargo、Claude Code、Codex 的文档和 issue）：
  - 单亲的“挪进子目录”提交再合并，保留原提交号，`log --follow` 和 `blame` 都追得到挪之前。`git subtree add`、`read-tree` 子树合并把改名放进合并提交，`--follow` 追不过去；`filter-repo --to-subdirectory-filter` 改写全部提交号。
  - 合并后在根目录跑路径限定的 `git log -- <旧的根目录路径>`（如 `Cargo.toml`）会混进两边的历史：查旧提交用 `git log <旧提交> -- <路径>` 或 `--follow <子目录>/<文件>`；签出一个合并前的提交得到旧布局、没有另一边，要看旧版本用 `git worktree add`。写进根 AGENTS.md。
  - 子目录里的 `.gitignore`、`.gitattributes` 照旧按自己所在的目录生效（`[attr]` 宏只在根目录生效，两边都没用）；根目录自己的文件要根目录的 `.gitattributes`。
  - 在子目录里跑的 `git ls-files`、`git archive` 只管这个子目录，路径相对它；`rev-parse --show-toplevel` 变成 `DazBlender`。两边都没有标签、stash、钩子、`info/exclude`、别的工作树；本项目的仓库配置只有 `user.name`、`user.email` 要带到新仓库。
  - Windows：文件夹里有一个打开的文件，或者某个进程的工作目录在里面，改名就被拒（“Access … is denied”）；查是谁占着用资源监视器（CPU 页“关联的句柄”）或 Process Explorer。路径：最长的本项目 190 个字符、Ferry 187 个（都在忽略的 `work\`、`target\` 里），挪后各加 2；`LongPathsEnabled` 已经是 1。
  - Cargo 从当前目录往上读每一层的 `.cargo\config.toml`（深的优先，数组拼接，相对路径相对那个 `.cargo` 的上一层）。`DAZ\`、`DazBlender\` 都没有 `.cargo`，所以第 55 项之后两边照旧。第 56 项要用的：两个叫 `xtask` 的包在一个工作区里是硬错误，要改名；输出目录和 `jobs` 放根目录的 `.cargo`，子目录只留字符串写的别名；两份 `Cargo.lock` 不能拼接，拷一份到根目录再 `cargo check` 补解析，`cargo tree -d` 看重复的版本；`[profile]` 只在根工作区生效，包路径变了会整个重编。
  - Claude Code：会话记录按开会话的文件夹存，项目记忆按 git 仓库存：从 `DazBlender\` 或它的子目录开的会话共用一份新的 `~/.claude/projects/C--Users-16097-Desktop-DAZ-DazBlender/memory`（空的），从 `DAZ\` 开的照旧用现在这份。`~/.claude.json`、Codex 的 `config.toml` 都没有记着这两个仓库路径的条目；挪后 Claude Code、Codex 各问一次信任 `DazBlender`。桌面应用里开在已经不在的文件夹的会话只能“选文件夹”分叉成新会话；旧会话记录用 `claude --resume <id>` 还能打开，不要复制。Codex 把仓库根到当前目录的 AGENTS.md 合计限制在 32 KiB（本项目的 22,568 字节，验收里的 30,000 字节已经覆盖）。
- 演练（12-17 晚，用两个仓库的克隆，在会话的临时文件夹里）：建库、搬、核对全过。负向对照：另起一个进程占住 Ferry 克隆里的一个文件，第二个文件夹改名被拒，脚本把已经挪过去的本项目文件夹和它的 `.git` 挪回了原处；放开后再跑就过了。`verify55.ps1` 核对的：
  - 两边文档里写的提交号（本项目 144 个、Ferry 117 个）凡是在原来主线上的，合并后都还指向同一个提交，没有变成有歧义的短号；本项目的 `29c0a32`、`476af2a`、`a966f35` 本来就不在主线上（改写前的旧号和删掉的 `release-0.2` 分支），留在备份的旧 `.git` 和 `release-0.2.bundle` 里。
  - 两边各三个文件 `log --follow` 追到挪之前的每个提交，`blame` 第一行和合并前是同一个提交。
  - 子目录里的 `ls-files`（本项目 169 个、Ferry 376 个）和 `archive HEAD` 路径相对子目录；对合并前的提交，在子目录里 `archive` 退出码 128。
  - `check-attr`：`*.cmd` 是 crlf，`*.rs` 是 lf。
  - Cargo：本项目的工作区是 `mcp\`、输出目录 `mcp\build\rust`，Ferry 的是 `bridge\`、`bridge\target`。
- 验收：
  - 两段历史都在：两边各抽三个旧提交号能解析（本项目 `2865755`、`c42a065`、`e5ab4a9`，Ferry `80b0991`、`ec36b75`、`1559cab`）；`git log --follow` 能从子目录里的文件追到它最早的提交。`verify55.ps1` 全过（演练里核对的那几样，对真的旧 `.git`）。
  - 合并提交里两个子目录的内容和合并前两边的 HEAD 相同，用树哈希核对：`git rev-parse <本项目合并前的 HEAD>^{tree}` 等于 `git rev-parse HEAD:mcp`，`bridge` 同样。
  - 两边的 `cargo xtask check` 全过，测试数和跳过数与准备时的基线相同。
  - Ferry 补的负向对照：先只合并、不改路径，本项目的 `test_bridge_lists_match` 跳过（“DazBlenderBridge is not next to this repository”）；改了路径后照常运行、通过。这要先做完四处替换（12-17 晚它还读 Ferry 已删的 `schema.py`，本来就跳过）。
  - 跨两边的实测：本项目 `accept blender 5d`（用 bridge 的扩展打包和校验）、`accept daz 5a`；Ferry 选的：`bridge\` 里的 `cargo xtask check`，`cargo test -p ferry-install --test install_cmd -- --ignored`（真的 Blender 5.2、5.3，测试 profile，约 20 秒），`cargo xtask build-blender-ext --zip` 之后 `cargo xtask blender-run --version all tests/blender/check_ext_zip.py`。
  - 根 AGENTS.md 加上任一子目录的 AGENTS.md ≤ 30,000 字节（现在两份各约 22 KB，所以重复的条目要移到根目录，根目录的要短）。
  - 真实环境前后相同；旧的 `.git` 和原来的两个文件夹删不删问用户。
- 代价：两个会话要先结束、挪完在新路径重开，中间要停一段（估计半天以内，没量过）；以后两个会话共用一个仓库和一个暂存区。
- 进展（2026-12-18，两个会话关掉后，用户在 `DAZ\` 开的新会话里要它跑）：
  - `merge55.ps1 -Phase all` 退出码 0：两边各打一个包（`DazBlender-premerge\mcp-c29a9c2.bundle`、`bridge-acc4bf8.bundle`）；挪动提交 `03cf7a5`（本项目 HEAD `c29a9c2` 之后）、`b5167a7`（Ferry `acc4bf8` 之后），合并提交 `32a4a8b`；两个文件夹挪进了 `DazBlender\`，旧 `.git` 在 `DazBlender-premerge\mcp.git`、`bridge.git`；删了两边 `build\daz-plugin` 里写着旧路径的 CMake 缓存，两边各 `cargo clean -p` 了自己的包。
  - `verify55.ps1` 0 项失败：本项目文档里 146 个号（在主线上的 55 个指向同一个提交，58 个是 Ferry 的、现在也能解析，30 个不是提交；`29c0a32`、`476af2a`、`a966f35` 本来不在主线上），Ferry 117 个（103、6、8）；两边各三个文件的 `log --follow` 和 `blame`；子目录里的 `ls-files`（169、376 个）和 `archive HEAD`，对合并前的提交退出 128；`check-attr`；Cargo 的工作区和输出目录。验收里的六个旧号都能解析。
  - 两边的 `cargo xtask check`：Ferry（挪后，没改）Rust 337 个过、1 个忽略，Python 每种 190 个、不跳过，同基线。本项目改路径前 Rust 289 个过，Python 每种 99 个、跳过 1/2/2，多出的是 `test_bridge_lists_match`（“DazBlenderBridge is not next to this repository”，负向对照）；改路径后 Rust 290 个（多了下面的新测试），Python 跳过 0/1/1，同基线，`test_bridge_lists_match` 照常运行、通过。
  - 提交：根目录的 `.gitattributes`、AGENTS.md、CLAUDE.md、README.md 和本项目跟着改的在 `ebbd388`（`..\bridge`、`..\..\DAZ汉化`、AGENTS.md；`daz24.rs` 的 `extract` 改在仓库顶层跑 `git archive`，合并前的提交照原路径、之后的用 `<提交>:mcp`，新测试改前红、改后绿），本规划（第 55–58 项原样移来）和这条进展在它之后的一个提交。根 AGENTS.md 5,109 字节，加本项目的 28,024，加 Ferry 的 26,913。
  - 跨两边的实测（`e27c56a` 上，一次一组）全过：本项目 `accept daz 5a` 三次运行都过（`work\daz-runs\item5a-20261218-021922.json`，Ferry 的脚本取自 `..\bridge`；实例的文件夹和注册表键已删）；`accept blender 5d` 31 项全过（`work\blender-runs\item5d-20261218-022143`，5.2.6 和 5.3.1，用 `..\bridge` 打包的扩展；用户的 Blender 配置和 `quit.blend` 没动）。Ferry 选的四条：`bridge\` 的 `cargo xtask check` 见上；`cargo test -p ferry-install --test install_cmd -- --ignored` 1 个过；`cargo xtask build-blender-ext --zip` 退出码 0（`dbb_bridge-0.4.0.zip`）；`cargo xtask blender-run --version all tests/blender/check_ext_zip.py` 5.2、5.3 都 OK。之后没有残留的 DAZ、Blender 进程和 `Mc*`、`Bx*` 实例，工作区干净。
  - 真实环境没变：插件 `CAE1FCAD`、Ferry 的 DLL `29DED2AC`、服务器 `AF721B57`，两边的安装记录里没有仓库路径。Claude Code 记忆里写的路径已改。
  - 和做法不同的一处：两边 AGENTS.md 里和根目录重复的几条（提交说明、换行、没有远端）没从子目录删：根目录加任一边已经在 30,000 字节以内；本会话里也没法实测从 `DAZ\` 开的会话一定会载入根目录的 CLAUDE.md。
  - Ferry 跟着改的（Ferry 的会话，和这条进展在 `0989e51` 之后的同一个提交）：`..\DazBlenderMCP` → `..\mcp`（AGENTS.md 1 行）；`..\DAZ汉化` → `..\..\DAZ汉化` 四处；AGENTS.md 里 2026-12-04 “一个仓库”、2026-12-05 “并列的另一个项目”两条裁决注明合并（2026-12-07 那条的“仓库文件夹”也注明现在是 `bridge\`），“Sibling repositories”写明 `..\mcp` 在同一个仓库、什么时候直接改它看根 AGENTS.md（AK），它原第 43 项改指第 57 项；`acceptance-commands.md` 加一段“Git on old commits”，原第 123 行（17.1 的 Daz 端）改成 `git -C .. archive`，原第 85 行（第 15 项的 Blender 端，`git archive` 做“改前”的树）也注明，原第 59、110 行（21.1、10.1 的 Daz 端）的命令照旧；Ferry 第 37 项和它的现状改成指向本文件，第 37 项里记了 `--sdk` 和 12 个旧运行记录。在 `bridge\` 里实测：对 `acc4bf8` 带路径 `archive` 退出 128，不带路径退出 0 但包是空的（0 个条目），`git -C .. archive` 的条目和合并前相同；新提交的 `<提交>:<路径>` 要写 `<提交>:./daz/...`，`archive <提交>:bridge` 只在根目录能用。`bridge\` 的 `cargo xtask check` 退出码 0：Rust 337 个过、1 个忽略，Python 每种 190 个、不跳过，同基线。根 AGENTS.md 加 Ferry 的 27,485 字节。
  - 合并前的备份删了：用户 12-18 先答“先留着”，随后说不能一直留着、答“现在就删”。删前核对没有只存在那里的东西：两边主线都在本仓库；12-08 改写前的旧历史（本项目 42 个、Ferry 76 个提交）每个提交的树都在本仓库的主线上，只差旧提交号和邮箱；`29c0a32` 的树就是 `7af401c`，`476af2a`、`a966f35` 在 `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211\release-0.2.bundle`（`git bundle verify` 通过）。12-18 把整个 `DazBlender-premerge\`（约 50 MB：两个旧 `.git`、两个包、`merge55.ps1`、`verify55.ps1`、给 DAZ汉化 的文字）移进了回收站，没有永久删除；本项上面写到的这个文件夹里的路径从此都不在了。根 `AGENTS.md` 改写了这三个提交号在哪。
  - 还没做的：
    - 用户：Claude Code、Codex 第一次在 `DazBlender` 里开时点信任；DAZ汉化 有 7 行文档还写着旧路径，它开会话时转给它：`AGENTS.md` 第 146、148、149、189 行，`docs\ai\agents\live-testing.md` 第 19、37 行，`docs\ai\agents\plan.md` 第 112 行，`..\DazBlenderBridge` → `..\DazBlender\bridge`、`..\DazBlenderMCP` → `..\DazBlender\mcp`（12-18 核对过行号；它的代码两个文件夹都没写）。

### 56. 一个 Cargo 工作区

- 做法：根目录一个 `Cargo.toml`（两边共 10 个 crate）、一个 `Cargo.lock`、一个 `.cargo\config.toml`（输出目录、`-j 4`、测试线程 4）。两个都叫 `xtask` 的包改名（如 `mcp-xtask`、`bridge-xtask`），子目录的 `.cargo\config.toml` 只留别名，在各自子目录里 `cargo xtask <命令>` 照旧；写死输出目录的代码跟着改：本项目的 `build\rust`；Ferry 补：Ferry 写死 `target` 的不止 `xtask/src/pymodule.rs:35`（有 `CARGO_TARGET_DIR` 时用它），还有 `crates/dbb-format/tests/common/mod.rs:102`（`CARGO_MANIFEST_DIR/../../target/synth-fixtures`）、`tests/synth_fixtures.py`（默认写 `target/synth-fixtures`）、`xtask/src/check.rs`（注释和调 `synth_fixtures` 的地方）、`xtask/src/release.rs:547`（`root/target/<triple>/release/ferry-install.exe`）；各自的 check 只跑自己的 crate。
- 验收：两边的 check 全过；`cargo tree -p dbmcp` 仍然没有 PyO3；两边编出的 exe、`.pyd`、DLL 和改前相同，或只差嵌进去的路径（逐个列出）。
- 时机（Ferry 补）：Ferry 等本项做完才接着做它的 crate（29.3、29.4），两边碰不上。
- 2026-12-18 定（用户在 Ferry 的会话里选，Ferry 规划“已答复”第 54 条；调研见 Ferry 的调研第 19 节）：`[profile]` 只读根清单，`release` 保持默认（Ferry 的产物不变），另加 `[profile.mcp-release]`（`inherits = "release"`，`lto = true`、`codegen-units = 1`、`strip = true`，即本项目现在的 release），本项目的发布构建改用 `--profile mcp-release`。没选两边共用本项目的设置（Ferry 的 DLL、`.pyd`、`ferry-install.exe` 都会变）。验收里“编出的产物和改前相同”照旧：本项目按 `mcp-release` 比。
- 完成（2026-12-18，Ferry 的会话；mcp 的会话交出 `mcp\`（它的第 63 项提交 `ef03e81` 之后）、不跑重任务，做完给它发了改过的命令）：
  - 根目录：`Cargo.toml`（10 个 crate、`resolver = "3"`、`[profile.mcp-release]`）、`Cargo.lock`（拷 mcp 的，离线补解析：34 个 crates.io 的包，名字、版本、校验和与两份旧锁文件的并集相同，没有重复的版本）、`.cargo\config.toml`（`target-dir = "target"`、`jobs = 4`、`RUST_TEST_THREADS = "4"`）、`.gitignore`（`/target/`）。两边的 `Cargo.toml`、`Cargo.lock` 删掉，`.cargo\config.toml` 只留别名；包名 `mcp-xtask`、`bridge-xtask`。
  - 两边 xtask 加 `util::workspace_root()`、`util::target_dir()`（有 `CARGO_TARGET_DIR` 时用它），和一个测试：测试程序自己就在 `target_dir()` 里（没有工作区时是红的）。各自的 `check` 只测自己的包（`-p`，不用 `--workspace`：它会把另一边的依赖特性合进来）。
  - 本项目：`dbmcp.exe` 从 `target\debug` 找（`check`、live 的客户端、`claude-code-check`、Codex 租约的提示）；`build-release` 和 `.pyd` 的发布构建用 `--profile mcp-release`，在 `target\mcp-release`；`.pyd` 的构建号改成对根目录的 `Cargo.lock` 求哈希（它的测试拷这份锁文件，另加一条：锁文件变了构建号就变），所以这次构建号会变一次。`bridge_cargo` 和 `tests/blender/item5a_scene.py` 原来一律设 `CARGO_TARGET_DIR=<bridge>\target`，改成只对 `..\bridge` 以外的 `--bridge` 文件夹设：快照照旧编进它自己的 `target`，`..\bridge` 用工作区的（新测试；一律设变量时它是红的）。`acceptance.md` 写了第 56 项之后的快照怎么做（从根目录整个 `git -C .. archive`，传它的 `bridge`）。
  - Ferry：`check` 测 `bridge-xtask`、`ferry-install`、`ferry-sha256`、`dbb-mailbox`、`dbb-format`；`pymodule`、`build-release` 用 `util::target_dir()`；synth 的样本写到根目录的 `target\synth-fixtures`（`tests/synth_fixtures.py`、`crates/dbb-format/tests/common/mod.rs`）。
  - 负向对照：跑检查前把旧的输出目录挪开（`mcp\build\rust` → `mcp\build\rust.old56`，`bridge\target` → `bridge\work\target.old56`），之后两处都没有重新生成。
  - 检查：mcp 的 `cargo xtask check` 退出码 0：Rust 338 个过（xtask 126 个，多了上面的测试），Python 每种 60 个，跳过 0/1/1，同改前；改了 `bridge_cargo` 后重跑：退出码 0，Rust 339 个（xtask 127 个），Python 同上；`cargo xtask build-blender-ext --out <临时文件夹>` 退出码 0，`mailbox.pyd` 按 `--profile mcp-release` 编（构建号 `0.2.0-8df5637bddff08f5`）。`build-release` 没跑（发布的事等用户要求），它的 cargo 命令在下面的产物对比里跑过。Ferry 的退出码 0：Rust 338 个过（多了上面的测试）、1 个忽略，Python 每种 190 个、不跳过，同改前。`cargo tree -p dbmcp` 没有 PyO3（`cargo tree -p dbmcp-pyd` 有 `pyo3 v0.30.1`，对照）。
  - 产物对比（`/Brepro`、固定的 `DBMCP_MAILBOX_BUILD`，每次编进新的目标目录；本项目改前 `--release`、改后 `--profile mcp-release`）：五个都和改前不是逐字节相同。
    - 大小：`dbmcp.exe` 1,818,624、`mailbox.pyd` 647,680 字节不变；`ferry-install.exe` 802,304 → 802,816、`_core.pyd` 2,150,912 → 2,151,424（各多 512）；`dbb_mailbox.lib`（DAZ 插件链的静态库）13,432,568 → 13,433,398。
    - 改前的提交在仓库外另签出一份再编，五个和第一次逐字节相同；改后编两次也相同：构建是确定的，和签出放在哪无关，差别只来自工作区的布局。
    - 原因：cargo 交给 rustc 的 79 条命令，把目标目录、签出目录、源码路径前多出的 `mcp\`/`bridge\`、本项目的配置目录名（`release` → `mcp-release`）和 cargo 的哈希换成占位符之后完全相同（`opt-level=3`、`codegen-units=1`、`strip=symbols` 等照旧）。31 个依赖的 `-C metadata` 哈希不变，我们自己的 8 个 crate 变了：cargo 按包相对工作区根的路径算这个哈希。
    - 嵌进去的路径：panic 位置里的源码路径多了一层，如 `mailbox\src\mailbox.rs` → `mcp\mailbox\src\mailbox.rs`、`crates\dbb-format\src\arrays.rs` → `bridge\crates\dbb-format\src\arrays.rs`。改后用 `--remap-path-prefix` 去掉这一层再编：`_core.pyd` 的大小回到改前，`mailbox.pyd` 只剩两个 hashbrown 版本的路径对调了位置，其余几个是同样的字符串换了顺序（crate 哈希变了，符号和代码的排列跟着变），`.lib` 里符号名中的 crate 哈希不同（如 `Cs7L9U74IykIP_11dbb_mailbox` → `CsaI3KtgtKq6c_11dbb_mailbox`），换成占位符后还差由它派生的 LLVM 符号后缀（`.llvm.<数字>`）和跟着变的成员大小、节的排列。差别里的路径只有 crates.io 的依赖和 `rust\src\server.rs` 这些两边都有的，换了位置。
    - DAZ 插件的 DLL 没重编：要 DS6 SDK 和一次 C++ 构建，它链的 Rust 部分就是上面的 `dbb_mailbox.lib`，CMake 调 cargo 的命令照旧（在 `bridge\daz\plugin\mailbox` 里 `cargo build --package dbb-mailbox --release --locked`，比较时照这条编的）。
  - 和验收不同的一处：验收写“和改前相同，或只差嵌进去的路径”，实际还差 crate 哈希，它由路径算出来，跟着路径变；编译设置、源码和依赖版本都相同。
  - 没改的：`bridge\.github\workflows\ci.yml` 第 102 行在 `bridge\` 里跑 `cargo check --locked --workspace --exclude dbb-format-py`：子目录里的 CI 本来不跑，Ferry 的 CI 随它第 16、38 项暂停，恢复时挪到根目录再改（第 55 项已记）。
  - 旧的输出目录（`mcp\build\rust.old56` 3.0 GB、`bridge\work\target.old56` 1.4 GB）留着，删不删问用户。`mcp\build\rust.old56`：12-18 用户在 mcp 的会话里答“移到回收站”，已移（8,597 个文件，3.01 GB）；`bridge\work\target.old56` 还没问。

### 57. 两边各一份的代码合成一份（含原第 43 项）

- 2026-12-18 起（AQ）：sha256、zip、win、daz-run 已做完；剩下的信箱部分并进第 69 项，照第 69 项做。

- 范围（开工时重量）：信箱核心（本项目 `mailbox/` 和插件的 C++ `DbmcpMailbox`，Ferry `daz/plugin/mailbox`）、SHA-256（Ferry `crates/sha256` 和本项目改自它的一份）、Windows 辅助（注册表、进程快照、Job Object）、zip、隔离 DAZ 的运行器（两边各一个 `daz-run`）。
- 做法：每样一次改动，一个 crate 换掉两份，同一次改动里删掉两边的旧实现和测试。信箱规则不变，共用的代码按文件夹、格式版本参数化（规格仍各自一份）。原第 43 项变成：本项目插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；第 43 项记的“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。信箱部分排在 Ferry 第 32 项（不靠插件 DLL 的接收端，改信箱规格）之后，其余几样不用等。
- 验收：每样换完两边的测试全过，用到它的实测各重跑一次；报告删了多少行。信箱部分：
  - 本项目：第 2 项和第 29d 项（中止渲染）的验收；新插件装进真实 DAZ 每次另问。
  - Ferry 补（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`（C++ 测试、`dumpbin /exports` 和 `/dependents`）；编好的 DLL 复制进 plugins（Ferry 的 DLL 有长期同意，用户点 UAC）；然后 `python -I tests/link_g9.py --plugin`、`python -I tests/link_g9.py --quick --plugin`，和 12.1 的菜单项那一行（`daz-run tests\daz\quick_action.dsa`，`{"plugin": true}`）。`link_g9` 同时起 DAZ 和 Blender，每次算一组重任务。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 量过的：SHA-256 两份逐字节相同，测试也相同（约 −135 行）；zip 写入部分相同，Ferry 多 `names()` 和一个样本测试，本项目的 `crc32` 还给第 22 项算 PNG 的 CRC（约 −235）；Windows 辅助四份（`rust\src\win.rs`、Ferry 安装程序的 `win.rs`、两边 xtask 的 `win.rs`）加本项目的 Job Object（约 −530，动两个发给用户的 exe）；daz-run 本项目的是 Ferry 的超集（约 −600，两边各起一次隔离 DAZ）。共约 −1,500 行，放在根目录的 `crates\`，顺序 sha256 → zip → Windows 辅助 → daz-run。
  - 注意：读注册表的两种返回形状里，xtask 把别的类型写成 `"type N: <hex>"`，daz-run 拿它比较 DazScriptServer 的设置前后，合并后要保留类型和字节；Ferry 的要在 Linux 的 CI 上编（`cfg(windows)` 加替身），本项目只在 Windows 上编；只有本项目有这些函数的测试。
  - 信箱（照旧等 Ferry 第 32 项）：能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 开工时要定的（两边的会话对过，拿不准的问用户）：`leftAfterCleanup` 用哪种（Ferry 有任何 `Bx*` 残留就判失败，本项目只看本次的实例）；Ferry 的 daz-run 用不用 Job Object、`--then-check`；未知参数忽略还是拒绝；根目录 `crates\` 的版权头检查归谁（两边的 `license_headers` 现在只查自己的子目录）；两边几乎相同的 `util.rs`（279、292 行）要不要一起合。Ferry 在起草它的 R5（Python 的驱动改成 Rust），和 daz-run 那一样可能重叠，开工前对一下。
  - Ferry 补（12-18）：合 daz-run 可以；Ferry 更严的 `leftAfterCleanup` 留作一个选项（它的实测规则：一轮里建的每个 `Bx*` 文件夹和注册表键事后都要删掉）；Job Object 和 `daz.pid` 它那边也要。用户已把 R5 排在本项之后（Ferry 第 38 项）：本项目 `xtask/src/live/mod.rs` 的 `py_eq`、`py_cmp`、`wait_until`、`read_json` 和 `accept/daz.rs` 的 `daz_run`、`DazCheck`/`run_steps`、`finish_record` 是在本项挪进共用的 crate，还是以后再挪，R5 开工前两边定下。
- 2026-12-18 开工前两边定下（mcp 的会话提的，Ferry 的会话同日逐条答应）：
  - 分工：sha256 → zip → Windows 辅助 → daz-run 四样由 mcp 的会话做，每样一次提交，两边一起改（答复 AK）。动 Ferry 的哪些文件先告诉它，提交前它不碰这些文件；和它进行中的改动撞上的（`bridge\crates\dbb-format\Cargo.toml`、`bridge\xtask\src\check.rs`）先说，它提交或交过来。要跑 Ferry 的隔离 DAZ 时用 `Bx*` 实例，照它的 `live-testing.md`，只删自己建的，先告诉它。信箱部分照旧等 Ferry 第 32 项。
  - 位置和名字：根目录的 `crates\<名字>`，包名 `dazblender-sha256`、`dazblender-zip`、`dazblender-win`、`dazblender-daz-run`，库名照旧用短的（`sha256`、`zip`、`win`）；共用的文件带两边的版权行。
  - 依赖：共用的 crate 只用 `serde_json`、`flate2`、`windows-sys`（Ferry 的规则）；Ferry 的 xtask 和安装程序仍要能在 Linux 的 CI 上编（`cfg(windows)` 加替身）。
  - 测试和版权头：两边的 `check` 都用 `-p` 测每个共用的 crate。Ferry 没有版权头检查，mcp 的 `license_headers` 扩到 `..\crates`。
  - daz-run：`leftAfterCleanup` 默认用 mcp 的（只看本次的实例），Ferry 更严的规则作选项；Ferry 的也用 Job Object 和 `daz.pid`；选项取两边的并集（mcp 的 `--then-check`、`--then-timeout`，Ferry 的 `--then` 加 `--python`）；不认得的参数照旧拒绝（两边现在都拒绝）；两份 `util.rs` 只挪 daz-run 用到的，其余各留一份，不在本项；R5 用的那几个函数留给 R5（Ferry 第 38 项，排在本项之后）。
- 进展：
  - sha256（2026-12-18，mcp 的会话）：Ferry 的 `bridge\crates\sha256`（`ferry-sha256`）挪成根目录的 `crates\sha256`（`dazblender-sha256`，库名照旧 `sha256`，调用的代码不用改）；mcp 的 `xtask\src\sha256.rs` 删掉（147 行，非空 133，除注释外和 Ferry 的相同），两份测试相同，现在只在共用的 crate 里跑。mcp 的 `license_headers` 加查 `crates\`（两行版权、两边的 `LICENSE-EXCEPTION.txt`），负向对照：去掉 `crates\sha256\src\lib.rs` 的一行版权，新测试就报错。两边 `cargo xtask check` 全过：mcp Rust 340 条（xtask 126，少了挪走的 2 条、多了 1 条新的），Python 三种各 60 条；bridge Rust 435 条、1 条照旧忽略，Python 三种各 108 条。共用的 crate 不用任何依赖，Linux 上照旧能编（没实测，Ferry 的 CI 暂停中）。
  - zip（2026-12-18，mcp 的会话）：两边 xtask 的 `zip.rs` 合成根目录的 `crates\zip`（`dazblender-zip`，库名 `zip`），以 Ferry 的为准（多 `names()`）；为了给别的 crate 用，`add_with_crc`、`read` 改成公开的，样本名改成中性的 `Package-0.1.0`，用 Python 核对的测试改成经标准输入传 zip、自己在 PATH 上找 python；新加 `names_lists_a_zip_file`。删掉 mcp 的 260 行（非空 238）、Ferry 的 284 行（非空 260），共用的 287 行（非空 262）。Ferry 的 `samples_for_blender` 照原样挪进它的 `xtask/src/blender_ext.rs`，`acceptance-commands.md` 改成 `cargo test -p bridge-xtask samples_for_blender`（Ferry 要求）。写出的字节不变：改前改后各用 `samples_for_blender` 把组装好的扩展（22 个文件）打成三个 zip，SHA-256 都相同。两边 `cargo xtask check` 全过：mcp Rust 341 条、Python 三种各 60 条；bridge Rust 498 条、1 条照旧忽略，Python 三种各 61 条。
  - Windows 辅助（2026-12-18，mcp 的会话，Ferry 的会话当天认可方案）：四份合成根目录的 `crates\win`（`dazblender-win`，库名 `win`）：mcp 的 `rust\src\win.rs`（非空 349 行）、`xtask\src\win.rs`（232），Ferry 安装程序的（251）、xtask 的（232），共 1,064 行变成 687 行。函数名、参数和行为照旧，只有三处不同：注册表只留一个读取函数，安装程序的 `registry_values`（`RegValue` 不变）和 xtask 的 `"type N: hex"` 形状（改名 `registry_json`）都从它转出；进程快照合成一段；`local_stamp` 用 xtask 的 `T` 格式，Ferry 安装程序写进 `install.json` 的空格格式改在那一处自己拼（`status` 照原样显示它）。非 Windows 上每个函数都有替身，`local_time` 返回真实的 UTC 时间。两个 exe 和 Ferry 的 xtask 不再直接依赖 windows-sys；mcp 的 xtask 只为 `job.rs`、`pyd.rs` 留四个特性；dbmcp 的黑盒测试自己读系统时钟，windows-sys 留作它的开发依赖。新旧对照（只读）：同一时刻用四份旧代码和新 crate 各读一次，DazScriptServer 的键（两边 daz-run 前后比较的那个）17 个值相同、转成的 JSON 文本相同；其他注册表键、`Software\DAZ` 的子键、进程、时间戳、事件日志等也相同。crate 里 8 条测试（mcp 原有 4 条，新加 4 条），负向对照改坏 4 处都变红。两边 `cargo xtask check` 全过：mcp Rust 345 条、Python 三种各 60 条；bridge Rust 506 条、1 条照旧忽略，Python 三种各 61 条。`cargo check --tests --target x86_64-unknown-linux-musl`（ferry-install、bridge-xtask、dazblender-win，只检查不链接）通过、没有警告。Ferry 安装程序的实测 `cargo test -p ferry-install --test install_cmd -- --ignored`（真 Blender 5.2、5.3，测试配置）通过。mcp 的第 6 项验收 `accept install 6` 没跑：它测的是 `build-release` 打出的发布包（用户没让做发布工作），DAZ 那步还要把 DLL 装进 Program Files；`dbmcp.exe` 用到的每个 Windows 调用都在上面的新旧对照里。Job Object 留到 daz-run 一起挪。下一样是 daz-run。
  - daz-run（2026-12-18，mcp 的会话；Ferry 的会话当天认可方案并提了条件，自己跑了 Bx 那次实测）：两边 xtask 的 `daz_run.rs`（mcp 非空 778 行、Ferry 651）合成根目录的 `crates\daz-run`（`dazblender-daz-run`，库名 `daz_run`），每边只留一个 `Side`（实例前缀、`--then-timeout` 的默认值、`--then-check` 的命令、能否 `--prompts`、收尾时查什么、自己的选项、要复制进运行目录的文件）和给 Daz 与检查的环境变量函数（mcp 非空 123 行、Ferry 124，Ferry 的 `job_environment` 和它的测试没动）。照上面的决定：`leftAfterCleanup` 分 `Cleanup::Instance`（mcp，只看本次实例）和 `Cleanup::Prefix`（Ferry，任何 `Bx*` 留下都算失败，照旧）；Ferry 也有了 Job Object 和 `daz.pid`；选项取并集，未知参数两边都带用法说明拒绝。Ferry 的条件：它那边不收 `--then-check`（等它第 38.1 项，crate 里不写死 mcp 的命令）和 `--prompts`（`tests/quick_send_dialog.py` 的负向对照靠 `-noPrompt`，也不能弹出改进计划的同意框，那是用户自己的选择）；`--then-timeout` 默认 120 秒（原来写死的值）；它的 Python 驱动解析的输出（`run folder: ` 那行、运行目录名、Daz 在运行的那行和退出码 3、`then.txt (exit N):`）一字不变。另外两处小改：外层等待上限是 timeout + then-timeout + 180 秒（Ferry 原来是 timeout + 180）；内层进程的环境变量名统一成 `DAZ_RUN_INNER_COMMAND`、`DAZ_RUN_INNER_CWD`。daz-run 用到的辅助函数（`which`、`python`、`require_python`、`take_flag`、`take_value`、`wait_for`、`iso_utc`、`ascii_json`、`quote_arg`、`slashes`、`env_nonempty`）挪进 `daz_run::util`，两边 `util.rs` 转引各自命令用到的那些，调用处不改，测试跟着挪；`win::civil` 改成公开的。mcp 的 `xtask\src\job.rs`（Job Object，非空 72 行）挪进 `crates\win`，叫 `win::ProcessTree`（非 Windows 上返回错误 50），测试跟着挪；mcp 的 xtask 只为 `pyd.rs` 留 windows-sys 的两个特性，Ferry 的 xtask 不再直接依赖 `win`。Ferry 的 `live-testing.md` 第 13 行和 AGENTS.md 的 daz-run 一行补了新选项（Ferry 要求放进同一个提交）。共删非空约 1,800 行、加约 1,340 行。crate 9 条测试，`crates\win` 多 1 条（挪来的 Job Object 测试）；负向对照改坏 4 处（不收 `--prompts`、不收 `--then-check`、`Cleanup::Prefix`、拒绝多余参数）都有测试变红。两边 `cargo xtask check` 全过：mcp Rust 347 条、Python 三种各 60 条；bridge Rust 510 条、1 条照旧忽略，Python 三种各 61 条。musl 的 `cargo check`（加了 `-p dazblender-daz-run`）通过、没有警告，Linux 上没跑测试。实测各一次隔离 Daz，都加了会话临时目录里的一个只读 `--then` 检查（`daz.pid` 是正在跑的 DAZStudio.exe、两个信箱都在运行目录里、检查在 Job Object 里）：mcp 的 `McTone57`（`probe_tonemapper.dsa --no-listen`）和 Ferry 的 `BxQuickAction57`（`quick_action.dsa`，`{"plugin": true}`，它 `acceptance-commands.md` 第 91 行的验收）都是退出码 0、检查退出码 0，`RecentFiles.txt` 改了已还原，DazScriptServer 的设置和令牌文件没变，实例的目录和键已删、没有残留；Ferry 那次的两个一键动作都在 File > Send To 里，日志里有“prompts are off (-noPrompt)”那行，装着的 DLL 照旧是 `29DED2AC`。这两次 Daz 也在作业对象里（内层进程本身就在一个里面），所以“检查在 Job Object 里”这次实测分辨不出来，靠的是 `crates\win` 里杀进程树的那条测试。第 57 项剩下信箱那部分，等 Ferry 第 32 项。

### 58. 安装程序和发布包（含原第 44 项）

- 2026-12-18 起（AQ）：并进第 72 项。下面问产品形态和名字的两条移到第 66 项：形态定为一个包、一个安装程序，名字在第 66 项定。

- 开工时先问用户产品形态：两个发布包，各自的安装程序共用代码；还是一个包、一个安装程序、两样可选。现在是 Ferry 的 `ferry-install.exe` 和本项目的 `dbmcp.exe install` 两套，加上本项目的三个 `.cmd`（原第 44 项）。
- 公开名字 “Ferry”（Ferry 2026-12-07 的裁决）留不留，同时问：用户 2026-12-18 在 mcp 的会话里问合成一个仓库后是不是就不用叫 Ferry 了，听了现状（仓库里 557 个文件有 428 个带这个名字，多是版权行；还有 `ferry-install.exe`、发布包名、定下的 GitHub 仓库名 `ferry-3d`、真实环境装着的 0.4.0）后答“第 58 项时一起定”。在那之前产品名、代码和文件照旧；会话对用户说话时把这一边叫“bridge 那边”。
- 不是发布：只改安装程序和包的构建，发布照旧等用户要求。
- 验收：本项目 `cargo xtask accept install 6`；Ferry 补：`cargo test -p ferry-install`（含 `--ignored` 的真实 Blender 测试）和它第 22 项的发布验收 `python -I tests/accept_release.py`（重任务；要编好的 DLL 和 `cargo xtask build-release` 的发布包）。真实环境装不装另问（第 53 项）。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 要换掉的 `.cmd` 是五个：本项目的三个，加 Ferry 的 `install.cmd`、`uninstall.cmd`。
  - 双击 exe：别的 Rust、Go 工具多用 `GetConsoleProcessList == 1` 判断；从浏览器的下载列表或 SmartScreen 启动时父进程不是资源管理器，所以只看进程数；rustup-init 不判断，一律等回车。Windows Terminal 当默认终端时这个值是多少没找到第一手证据，开工时在本机实测。成功和失败都等回车。
  - 产品形态开工时照旧先问。调研的建议：一个包、一个安装程序、两部分可选（Ferry 是基础，MCP 默认装），DLL 名、扩展 id、信箱文件夹都不改。参照：mcp-for-blender 一个命令行做全部（登记客户端、装并启用插件、`update` 换旧配置并留 `.bak`）；DAZ 官方的桥每个目标软件一个产品，共用代码静态链接（`DazBridgeUtils`）；DAZ 论坛的抱怨是插件不出现、装到哪个 Blender 不清楚、卸载不干净，不是一个包还是两个。
  - Ferry 补（12-18）：换掉 Ferry 的 `install.cmd`、`uninstall.cmd`、只发一个包，改的是 Ferry 2026-12-07 的裁决（发布包带 `install.cmd`/`uninstall.cmd`），要用户按 Ferry 的裁决另行同意；Ferry 那边的验收是它第 22 项的 `tests/accept_release.py`，要先卸掉真实环境里的 0.4.0，每次都问。

### 65. 一个 DAZ 插件、一个 Blender 扩展（候选 p，2026-12-18 起草，同日确认排在第 58 项之后）

- 2026-12-18 起（AQ）：并进第 70、71 项；AN 定的“先量两个 DLL 的代价”改成在第 70 项的验收里量一次。下面的 Ferry 补照旧有效，第 70–72 项开工时照它做。

- 来由：用户 12-18 在 mcp 的会话里选了候选 p（mcp 规划的“已答复（2026-12-18，本轮选题）”）。改的是两个产品的标识，所以写在根目录。12-17 晚列候选时的建议是第 57、58 项做完、量过再定。
- 现状：每个 DAZ 实例都加载两个插件（`dsp_DazBlenderMCP.dll`、`dsp_DazBlenderBridge.dll`），所以要 `DBMCP_LISTEN`、`DBB_MAILBOX` 这些互相避让的变量；Blender 两个扩展（`dazblender_mcp`、`dbb_bridge`）；信箱规格各自一份（2026-12-05 的裁决“各自一份”，同日再确认）。
- 调研（mcp 的调研第二十七节）：Blender 扩展换 id 等于装一个新扩展，旧的留着、偏好不带过去，没有改名迁移的机制，同名的类会冲突；DAZ 里可以单独停用某个第三方插件（Help > About Installed Plugins），合成一个 DLL 就不能单独停用；没找到加载两个 DLL 的实测代价；Diffeomorphic 4.3.0 把互相依赖的两个插件并回了主插件，理由是插件间依赖太麻烦。
- 好处：少加载一个 DLL 和一个扩展，避让变量可以去掉，用户少装一样。坏处：真实环境要重装，旧的 DLL、扩展和 `menus.dsx` 里的菜单要清，偏好丢失；DAZ 和 Blender 两边版本不同的过渡期；不能单独停用；要改 2026-12-05 “各自一份”的裁决。
- Ferry 补（12-18，它也建议先不做）：
  - 真实环境：装着 Ferry 0.4.0（脚本在第一个内容目录，`dsp_DazBlenderBridge.dll` `29DED2AC` 在 Program Files，扩展 `dbb_bridge` 0.4.0 在真实的 Blender 5.2、5.3 配置里启用，记录 `%LOCALAPPDATA%\Ferry\install.json`）。换标识就要全部卸掉重装，每一步在对话里问；`install.json` 和 `ferry-install status/diagnose` 按旧名字找，要有迁移的办法。
  - 公共接口（`bridge\AGENTS.md` 的 “Sibling repositories”）：扩展 id `dbb_bridge`（模块路径 `bl_ext.user_default.dbb_bridge.*`，`cargo xtask build-blender-ext --out` 写 `<folder>/dbb_bridge`）、`DBB_MAILBOX`/`DBB_SCRIPTS`、DAZ 脚本名 `dbb_export.js`/`dbb_import.js` 都在里面；本项目是主要使用者，合成一个扩展也要改本项目的导入和探测。
  - DAZ汉化（12-18 bridge 更正：它的扫描器读 DAZ 自己的资源，Ferry 的字符串靠运行时检查发现，不读这个文件夹；它和两边真正连着的地方见第 66–74 项“各项共同的做法”）：它的字符串检查读 `daz/Scripts/DazBlenderBridge/`，译文按 Ferry 的英文界面文字对应；Ferry 的菜单标题和动作名存在用户的 `menus.dsx` 里（动作类改名会丢掉用户的菜单位置和快捷键，菜单路径改了或译了会让 DAZ 加出重复的菜单）。改脚本文件夹或动作名要发消息给 DAZ汉化 的会话，并重跑它的检查。
  - 裁决：Ferry 2026-12-07（公开名 Ferry；扩展 id、DLL 名、`DBB_*` 和公共接口不改名；发布包带 `install.cmd`/`uninstall.cmd`；只在 GitHub Releases 发布）和 2026-12-05（信箱规格在 Ferry 的 `format/SPEC.md`，格式共用；Ferry 第 32 项会改）。许可证相容（都是 GPL-3.0-or-later 加给 DAZ 的第 7 条例外），不是障碍。
  - 智能应用控制：Ferry 第 29 项之后两个产品的 Blender 端都带编译的模块（Ferry 的 `dbb_format\_core.pyd`、本项目的 `mailbox.pyd`），合成一个扩展不会减少它能拦的东西，只减少 DAZ 端的 DLL 数。
  - 换标识最便宜的时候是 Ferry 第一次公开发布之前（0.3.0、0.4.0 编好了没发，装过的只有用户的真实环境）：除了第 57、58 项之后，第一次公开发布前（Ferry 第 16 项、本项目第 16 项）也要再看一次。
- 用户裁决（2026-12-18，AN）：“排在第 58 项之后做”，没选推荐的“现在不做，之后再看”。第 58 项之后开工：先实测加载两个 DLL 的代价（DAZ 启动时间、内存），再起草做法和验收（含上面 Ferry 补的迁移、公共接口、DAZ汉化 几条），经用户确认后才做；要改的 2026-12-05 和 Ferry 2026-12-07 的裁决，那时一并问。
- 验收：开工前起草。

### 第 66–74 项：合成一个产品（2026-12-18 起草，同日确认）

- 来由：用户 2026-12-18 在 mcp 的会话里说“我预想的是合并完，mcp和bridge完成融合在一起，但目前看来有点偏差”。听了现状后，用户要“起草一份以“一个产品”为终点的融合规划”。现状是：仓库、Cargo 工作区和四样共用代码已经合了；产品、插件、扩展、信箱、安装程序、开发工具、规则和规划还是两份。第 55–58 项 2026-12-17 定的是“一个仓库、两个项目”：两个子目录并列，两个会话并行，两边各留规划，信箱规格各自一份。本节把终点改成一个产品。经 bridge 的会话审过，用户 12-18 确认（AQ、AR，“照推荐确认”）。
- 终点（全部做完时）：
  1. 一个名字：产品、发布包、安装程序和文档都用同一个名字（第 66 项定）。
  2. 一个发布包、一个安装程序：装、卸、查状态、诊断都用一个 exe。传送（原 Ferry）和 AI 操作（原 DazBlenderMCP）是同一个包里的两部分；登记 AI 客户端那一步可以跳过。
  3. DAZ 里一个插件 DLL、一个脚本文件夹；Blender 里一个扩展。
  4. 一套信箱：一份规格、一个核心 crate、一个文件夹。传送和 AI 调用是其中的两类请求。
  5. 一套开发工具：一个 xtask，一个 `check` 跑全部测试；一套 Rust 写的实测驱动。
  6. 一套规则、一份规划：
     - 根目录 AGENTS.md 放共同的安全规则和命令，不超过 30,000 字节；各区域的细则放在区域文件夹的 AGENTS.md 里。
     - 规划只剩根目录这一份，两边做完的项挪进历史文件。
  7. 目录按功能分，不按来源分（草案见第 66 项）。
  8. 给用户看的文档各一份：README、安装与使用、CHANGELOG。
  - 不变的：两样功能本身，包括交换包格式、MCP 的工具和两个服务器名 `daz`、`blender`。交换包的格式版本照 SPEC 的规则走，不因为合并而升级。
- 现状（2026-12-18，`git ls-files` 的非空行）：

  | 还是两份的 | mcp | bridge |
  |---|---|---|
  | DAZ 插件 | `dsp_DazBlenderMCP.dll`：C++ 1,198 行，工具脚本 2,986 行编进 DLL | `dsp_DazBlenderBridge.dll`：C++ 536 行（另有 CMake 88 行）；脚本（`daz/Scripts`，5,833 行）装成第一个内容目录里 `Scripts\DazBlenderBridge` 的 5 个文件 |
  | Blender 扩展 | `dazblender_mcp`，4,511 行 | `dbb_bridge`，9,220 行（只算 `blender\`） |
  | 信箱 | `mailbox/` 2,611 行加 `pyd/` 345 行；文件夹 `%USERPROFILE%\.dazblendermcp\mailbox`，变量 `DBMCP_MAILBOX` | `daz/plugin/mailbox` 1,096 行；文件夹 `<GetTempPath>\DazBlenderBridge\mailbox`（先看 TMP），变量 `DBB_MAILBOX`；插件另按 `DBB_SCRIPTS` 找 `Load from Blender.dsa` |
  | 规格 | `protocol/SPEC.md` | `format/SPEC.md`（其中 “Mailbox” 一节） |
  | 安装程序 | `dbmcp.exe install`（在 `rust/src` 的 5,986 行里），加三个 `.cmd` | `ferry-install.exe`（`packaging/` 3,134 行），加两个 `.cmd` |
  | 开发工具 | `mcp-xtask` 22,286 行，命令：accept、build-blender-ext、build-daz-plugin、build-release、check、claude-code-check、codex-lease-check、daz-run、fakeapp、lease-proxy、tool-choice-check | `bridge-xtask` 2,110 行，命令：blender-run、build-blender-ext、build-daz-plugin、build-release、check、daz-run、pymodule、validate（Ferry 29.4 加 `synth`，38.1 加 `accept`、`daz-check`）；另有 4,881 行 Python 实测驱动（Ferry 第 38 项要换掉：顶层 9 个文件 1,069 行，`tests/daz` 里 26 个 `.py` 3,812 行） |
  | 测试 | `rust/tests` 6,994 行，`tests` 9,180 行 | `tests/blender` 17,552 行 Python，在 Blender 里用 bpy 跑（宿主语言，留 Python）；`tests/daz` 18,886 行，其中 `.dsa`/`.js` 留着，`.py` 见上一行 |
  | 规则和规划 | AGENTS.md 22,759 字节，规划 80,153 字节 | AGENTS.md 22,657 字节，规划 75,148 字节 |
  | CI | 没有 | `bridge/.github/workflows/ci.yml` 和 `ISSUE_TEMPLATE/bug.yml`：放在子目录里，合并后不会跑（第 55 项记过） |
  | 真实环境 | 开发版 `cd7af55`：服务器、Blender 5.2 和 5.3 里各一份扩展、插件 `CAE1FCAD`；五个 AI 客户端已登记 | Ferry 0.4.0：5 个脚本、DLL `29DED2AC`、扩展 `dbb_bridge` 0.4.0（在 Blender 5.2、5.3 两个配置里启用）；安装记录 `%LOCALAPPDATA%\Ferry\install.json`（版本、安装时间、DLL 路径、脚本文件夹和 5 个文件的 SHA-256、两个 `blender.exe` 的路径；扩展没记哈希和配置路径） |

  只有一份、但第 66 项的目录要给它位置的：交换格式，`crates/dbb-format` 25,556 行、`crates/dbb-format-py` 5,968 行、`src/dbb_format` 1,959 行（Ferry 29.4 之前含 `synth.py`）、`format/SPEC.md` 1,467 行（其中 “Mailbox” 一节）。

  表里 bridge 一列，以及“测试”“CI”两行和交换格式这一段，12-18 由 bridge 的会话照代码核对、补充（bridge 补）。

  已经是一份的：仓库和历史（第 55 项）、Cargo 工作区（第 56 项）、根目录 `crates\` 里的 sha256、zip、win、daz-run（第 57 项）。
- 要改的裁决（各项开工时逐条问，原文在各自 AGENTS.md 的 “Human decisions” 里）：
  - Ferry 2026-12-07：公开名 Ferry；扩展 id `dbb_bridge`、`dsp_DazBlenderBridge.dll`、`DBB_*` 变量和公共接口都不改名；发布包带 `install.cmd`/`uninstall.cmd`。
  - Ferry 2026-12-08：GitHub 仓库名 `ferry-3d`。
  - mcp 2026-12-05：`protocol/SPEC.md` 各自一份（同日再确认“继续各自一份”）；信箱文件夹 `%USERPROFILE%\.dazblendermcp\mailbox`。
  - mcp 2026-12-07：发布包带三个 `.cmd`；服务器装到 `%USERPROFILE%\.dazblendermcp\server`。
  - 根目录 2026-12-17（AJ、AL）：两个子目录并列，两边各留规划，两个会话并行。
  - bridge AGENTS.md 里给 mcp 用的公共接口，合并后变成内部接口，那一节要改写。
  - bridge 补：
    - Ferry 2026-12-05：用自己的 C++ 插件做通道，信箱规格在 Ferry 的 `format/SPEC.md`；复制 Ferry 自己编的 DLL 的长期许可；DAZ 端界面留英文，由 DAZ汉化 翻译（这一条建议保留）。
    - Ferry 2026-12-07 还有：不做 DIM 包；扩展只经 GitHub Releases 发；GPLv3 第 7 条例外，发布包带编好的 DLL。
    - Ferry 2026-12-08 还有：第一个公开版本 0.3.0（由第 66 项的版本规则替代）；提交用 GitHub 的 noreply 地址（第一次推送前改写历史）；不可变的 release；不做代码签名。
    - Ferry 2026-12-17（第 29 项）：编译模块直接放进扩展文件夹，一个 zip 里同时带 `_core.pyd` 和 `_core.abi3.so`，不用 wheel。第 71 项要明说保留还是改。
- 各项共同的做法：
  - 每合一样，就在根目录的最终位置做出合并后的那一份。同一次改动里删掉两边的旧实现、测试和文档里的旧用法（全局约定：不留两套并行的实现）。`mcp\`、`bridge\` 里剩下的，由最后一项挪完。
  - 每项开工前照旧调研（GitHub、论坛）。做法和验收开工时可以细化，改范围要先问。
  - 重任务两边合起来一次只跑一组。动真实环境的每一步都在对话里问（第 74 项）。
  - DAZ汉化（12-18 bridge 更正、补充）：
    - 它的扫描器（`tools/scan_daz.py`）读的是 DAZ 自己的资源。Ferry 的字符串靠运行时检查发现（`tools/test_runtime.ps1` 找没有译文就画出来的字），不读 `bridge/daz/Scripts`；它的译文里还没有 Ferry 的条目。
    - 真正连着的：它给自己启动的每个 DAZ 设 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`（一个空文件夹）和 `DBMCP_LISTEN=0`（它的 AGENTS.md 第 23 行）。第 66、70 项改名或去掉这些变量时，它启动 DAZ 的办法要在同一步跟着改，先告诉它。它的 `Zh*` 实例也载入这两个 DLL。
    - 它的运行时插件从真实的 `StartupScript.dsa` 载入：合并后的安装程序不能改这个文件（Ferry 现在不改，Ferry 第 32 项也排除了经它自动启动）。
    - 菜单标题、菜单路径和动作名存在用户的 `menus.dsx` 里。改脚本文件夹、动作类或菜单之前，先写成文字发给它的会话。动作名尽量不改：一改，用户的菜单位置和快捷键就丢了。
    - 它的文档还写着合并前的路径（如 `live-testing.md` 第 37 行让 `DBB_SCRIPTS` 指向 `..\DazBlenderBridge\daz\Scripts\DazBlenderBridge`），已记在第 55 项留给用户的几步里，它开会话时转给它。

### 66. 定名字、标识和目录（只做决定）

- 范围：做一张“旧 → 新”对照表，包括：
  - 产品名、DLL 名、Blender 扩展 id、DAZ 脚本文件夹；
  - 信箱文件夹和环境变量（`DBMCP_*`、`DBB_*`）；
  - 安装位置和安装记录（`%USERPROFILE%\.dazblendermcp`、`%LOCALAPPDATA%\Ferry`）；
  - 发布包名；版本号从几开始（不发布，只定规则）；
  - 目录布局。
- 目录草案（开工时细化）：
  - `crates\`：全部 Rust 库（交换格式、信箱、sha256、zip、win、daz-run）；
  - `server\`：MCP 服务器，原 `mcp\rust`；
  - `installer\`、`daz\plugin`、`daz\scripts`、`blender\<扩展 id>`、`xtask\`、`tests\`、`spec\`、`docs\`。
- 名字：用户 2026-12-18 问过“现在合为一个仓库了，就不用叫Ferry了吧”，当时答“第 58 项时一起定”，现在提到本项来定。开工时先查候选名在 GitHub、Blender 扩展站、DAZ 商店和论坛上有没有撞名，再请用户在两种里选：
  - 起新名字；
  - 整个产品沿用 Ferry：12-18 数过，仓库里约 428 个文件带这个名字，多是版权行；GitHub 仓库名已定为 `ferry-3d`。
- bridge 补（对照表还要有的）：
  - 存在用户数据里的名字，每个写明保留还是迁移：
    - DAZ `menus.dsx` 里的动作类：`DbbSendToBlenderAction`、`DbbLoadFromBlenderAction`、`DbbQuickSendToBlenderAction`、`DbbQuickSendPoseToBlenderAction`（在 `&File/Send To` 下）；
    - Blender 快捷键认的操作符 id：`*.dbb_*`，约 20 个，如 `export_scene.dbb_send_to_daz`、`import_scene.dbb_package`、`object.dbb_apply_motion`；
    - 扩展偏好按模块名存（`DBB_Preferences`：`content_dir`、`listen_for_daz` 等），换 id 就丢，除非迁移时先从旧扩展读出来。
  - 被工具解析的名字：`ferry-install diagnose` 认 DAZ 日志里的 “DazBlenderBridge: plugin <v> started”（`bridge/packaging/installer/src/installer/diagnose.rs` 第 198 行）和 “dsp_DazBlenderBridge.dll successfully loaded”，给的建议里写着 `dsp_DazBlenderBridge`。DLL 名和日志前缀一改，第 70、72 项跟着改。
  - Ferry 第 32 项的 DzCallBack（`Ferry.listen`，组 `Ferry`）。
  - 版本规则要说清迁移中两端版本不一样时各自怎么做：
    - 在场记录（presence）带版本，监听方遇到别的版本会警告；清单带插件版本；`build-release` 检查版本一致。迁移中 0.4.0 的 Blender 端可能遇到合并后的 DLL。
    - 交换格式的兼容（`is_compatible`）和产品版本是两回事。
    - 合并后的安装程序若把 Ferry 当成自己的旧版，版本号从 0.4.0 以上开始。
  - 目录要给交换格式（`crates/dbb-format*`、`src/dbb_format`、`format/SPEC.md`）留位置。
- 验收：用户在对话里确认对照表，表写进本项；上面“要改的裁决”里和名字、标识有关的几条一并问。
- 代价：本项只做决定；第 70–74 项照这张表改。

### 67. 一份规划、一套规则

- 范围：
  - 规划：
    - 两边规划里没做完的项挪进根目录这一份，编号照旧，标明原来是哪边的第几项。
    - 做完的项和“已答复”挪进两边的历史文件（mcp 的 `plan-history.md`、bridge 的 `history.md`），第 73 项再合成一份。
    - 两边的 `plan.md` 只留一行，指向根目录。
  - 规则：
    - 两边 AGENTS.md 里相同的规则合进根目录一份：真实环境的安全规则、隔离实例、内容库、DazScriptServer、Blender 的隔离、MSIX、提交和推送。
    - 各自的命令表和区域规则先留在 `mcp\AGENTS.md`、`bridge\AGENTS.md`，随第 68–72 项挪到区域文件夹。
    - 根目录 AGENTS.md 不超过 30,000 字节；根目录加上任何一个子目录的合计不超过 32 KiB（Codex 的限制）。
- 验收：
  - 做一张逐条对照表：旧文件里的每条规则 → 新位置，或者删掉的理由。两个会话各自核对没丢规则。
  - 核对字节数。
  - 两边 `cargo xtask check` 照过（`spec_sync`、`license_headers` 这类读文档的测试）。
- 代价：只改文档。挪的时候两边都不提交规划，在对话里约时间（同第 55 项的做法）。

### 68. 一套开发工具

- 范围：
  - 两个 xtask 合成根目录的 `xtask\`（一个包）：五个同名命令合成一个，各自独有的命令照旧；`cargo xtask check` 跑两边的全部测试。
  - 实测驱动合成一套，共用同一套 `accept`、`daz-check`；mcp 第 41 项的第三批和 Ferry 第 38 项（R5）并进来。
- 分批（bridge 审过后调了 68.1、68.2 的先后）：
  - 68.1：mcp 驱动共用的骨架（原第 41 项第三批）。只动 `mcp\xtask`，不用等别的项；68.2 再连同它一起挪。
  - 68.2：一个 xtask，命令照旧，驱动原样挪。放在 Ferry 29.4 之后：29.4 要给 bridge-xtask 加 `cargo xtask synth`、改 `crates/dbb-format*`（bridge 补）。68.2 若先做完，29.4 直接写进合并后的 xtask。
  - 68.3：Ferry 的 Python 驱动换成 Rust（原 Ferry 38.1–38.4）。38.4 照旧等 Ferry 29.4。Ferry 第 38 项的验收还是草稿，要用户在对话里确认后才开工，68.3 也照这条（bridge 补）。
  - 不换的：`tests/blender` 的 Python 和 `tests/daz` 的 `.dsa`/`.js` 在宿主里跑，留着。
- CI（bridge 补；第 55 项记过 `.github` 在子目录里不会跑）：
  - `bridge/.github` 挪到根目录。`ci.yml` 第 102 行的 `cargo check --locked --workspace --exclude dbb-format-py` 现在也会检查 mcp 的 crate，同一次改动里改成 `-p` 列表。这是 CI 核心的改动，动手前先问用户；第一次推送若在 68.2 之前，就单独先做这一步。
  - Linux 上要照常能跑的：
    - `cargo xtask check --require-blender`：Blender 5.2、5.3 放在 `$HOME/blender`，由 `DBB_BLENDER_ROOT` 指定；
    - `pymodule` 编出 `_core.abi3.so`，`build-blender-ext --zip` 打出同时带 `_core.pyd` 和 `_core.abi3.so` 的 zip；
    - 安装程序和 xtask 在 Windows 以外能编（win、daz-run 的替身）。
  - 合并后的 `check` 是两边之和：照全局约定留在一个 job 里，注意 CI 分钟数。
- 验收：
  - 两边原有的每个命令都还在，或者列出改成了哪个。
  - `check` 的测试数等于两边之和。
  - 68.1、68.3 改过的每个驱动在隔离环境里重跑一次，检查名、顺序和结果和改前的记录逐条相同（原第 41 项、Ferry 第 38 项的验收）。
- 代价：68.1、68.3 要把两边大部分实测各重跑一次。mcp 的约 30 项，按 12-17、12-18 的记录约 1 小时；Ferry 的照它第 38 项。

### 69. 一套信箱（原第 57 项的信箱部分）

- 范围：
  - 一个只用标准库的信箱核心 crate（`crates\mailbox`），服务器、插件和 `.pyd` 都用它；
  - 两份规格里的信箱规则合成一份；
  - 一个信箱文件夹，传送和 AI 调用是其中的两类请求。
- 顺序：等 Ferry 第 32 项，它要改 SPEC 的 “Mailbox”。
- bridge 补（Ferry 第 32 项带来的）：
  - 现在 SPEC 规定在场记录是 `presence/<app>-<pid>.json`，`pid` 是必填的正整数；第 32 项的脚本接收端拿不到 DAZ 的 pid，要一种不带 pid 的在场记录（换文件名，或者 pid 可选）。合并的规格要收进这条，mcp 那份跟着改；措辞 bridge 在第 32 项开工前发来。
  - 第 32 项的接收端在插件监听时拒绝启动；第 70 项之后它要认得合并后 DLL 的监听。
  - 第 32 项那条不靠 DLL 的路只接传送的请求：mcp 的工具脚本编在 DLL 里。它要不要也接 AI 的请求（工具脚本改成文件），在本项和第 70 项定。
- 验收：
  - 两边的信箱测试全过；
  - 实测：mcp 第 2、29d 项，Ferry 的 `link_g9`、`quick_action`；
  - 旧文件夹里留下的东西怎么处理，写进第 72 项的迁移。
- 代价：要改两条裁决（见上）；插件要重编，装进真实 DAZ 照旧每次另问。

### 70. 一个 DAZ 插件（原第 65 项的 DAZ 部分）

- 范围：
  - 两个 DLL 合成一个（`daz\plugin`）：一个信箱监听、两边的菜单动作、mcp 的工具脚本都在里面。
  - Ferry 的 DAZ 脚本挪进 `daz\scripts`，装到同一个文件夹。
  - 去掉两边互相避让的 `DBMCP_LISTEN`、`DBB_MAILBOX`/`DBB_SCRIPTS`，或者换成新的一组。
- 验收：
  - 两边插件的 C++ 测试和 `dumpbin`；
  - 实测：mcp 第 2、12、29d 项，Ferry 的 `menu_actions`、`link_g9`、`quick_action`；
  - DAZ汉化 的检查照过；
  - 量一次合并前后 DAZ 的启动时间和内存，写进记录（原第 65 项要量的）。
- bridge 补：
  - mcp 找 `dbb_export.js` 的办法和插件找 `Load from Blender.dsa` 一样（内容目录，或 `DBB_SCRIPTS`）：脚本文件夹挪了或改名，mcp 的查找和安装程序一起改。
  - 过渡期：两个 DLL 注册同样的动作类会冲突，所以迁移先卸旧 DLL，卸的时候不能有 DAZ 在跑，隔离实例也算（12-16 一个隔离 DAZ 占着 DLL，卸载删不掉）。
  - `ferry-install diagnose` 认的日志行和 DLL 名跟着改（见第 66 项）。
  - Ferry 12-05 的长期许可只管复制 Ferry 自己新编的 DLL；合并后的 DLL 算不算，在本项或第 74 项问用户。
- 代价：
  - `menus.dsx` 里的菜单：动作名不改就不会丢。
  - 合成一个 DLL 之后，就不能再单独停用其中一边。
  - Ferry 第 32 项是因为智能应用控制拦未签名的 DLL 才做的。合成一个 DLL 后，它被拦，两样功能一起停（bridge 补）。

### 71. 一个 Blender 扩展（原第 65 项的 Blender 部分）

- 范围：
  - `dazblender_mcp`、`dbb_bridge` 合成一个扩展，id 照第 66 项定的。
  - mcp 的工具改成直接调扩展里的模块，不再按 `bl_ext.user_default.dbb_bridge` 去找。
  - 编译模块（`mailbox.pyd`、`_core.pyd`）合成一个还是留两个，开工时量了再定；同时明说 Ferry 2026-12-17 的裁决（一个 zip 里带 `.pyd` 和 `.abi3.so`，不用 wheel）保留还是改。
- bridge 补：
  - Linux：合并后的扩展在 Linux 的检查里也要能载入。mcp 的 `mailbox.pyd` 要有 Linux 版，或者在 Windows 以外不导入它。
  - 新旧扩展同时启用会注册失败（操作符 id 相同）。快捷键按操作符 id 认，id 不改就保得住；偏好要在卸旧扩展之前读出来（见第 66 项）。
- 验收：
  - 两边的 Blender 实测：mcp 的 3、4b、5a–5d、9a、11、13、22、29、46、51；Ferry 照它的验收命令。
  - 旧扩展还在时的行为（第 72 项负责卸掉它）。
- 代价：Blender 换扩展 id 等于装一个新扩展，偏好设置带不过去（调研第二十七节），要在用户文档里写清楚。

### 72. 一个安装程序和发布包（原第 58 项）

- 范围：
  - `dbmcp.exe install` 和 `ferry-install.exe` 合成一个 exe（`installer\`）：install、uninstall、status、diagnose，各部分都可以跳过。
  - 五个 `.cmd` 换掉（原第 44 项；双击 exe 的做法照第 58 项的调研）。
  - 一个发布包。
  - 迁移：认出 Ferry 0.4.0（`install.json`）和 mcp 的安装记录，卸掉旧 DLL、旧扩展、旧脚本，把 AI 客户端的登记改指到新 exe。
- 不是发布：只改安装程序和发布包的构建。
- bridge 补（迁移和清单）：
  - 脚本在用户的内容库里（`My Library\Scripts\DazBlenderBridge`），删或写都算写内容库，每次都问。先按 `install.json` 里的 SHA-256 比对：0.4.0 的安装程序覆盖时不查用户改过没有。
  - 扩展：记录里没有配置路径，经记下的每个 `blender.exe` 去卸；要留偏好就先复制出来。
  - 旧 DLL：删要用户每次同意（长期许可只管把新编的 DLL 复制进去）；也告诉 DAZ汉化，它的 `Zh*` 实例载入这些 DLL。
  - 记录：新记录写好、迁移成功后才删 `%LOCALAPPDATA%\Ferry\install.json`；在那之前 `status`、`diagnose` 要报出旧的那份。
  - `<GetTempPath>\DazBlenderBridge\mailbox` 里只有临时的请求和在场记录，没有程序监听后可以不管。
  - Ferry 第 32 项新加的 DAZ 脚本（“Start receiving”、“Stop receiving”、`dbb_listen_tick.dsa`）要进安装程序的文件清单、`install.json` 和发布审核；有对话框的话，DAZ汉化 也要译。
  - 第三方声明：Ferry 的发布审核检查它的 crate 表等于编进 `ferry-install.exe` 的 crate，一个安装程序就只有一张表；只作参考的说明（DazToBlender、Diffeomorphic、ARKit 的名字）留着。
- 验收：
  - mcp 的 `accept install 6`；
  - Ferry 的 `cargo test -p ferry-install`（含 `--ignored`），以及 `tests/accept_release.py` 合并后的等价验收；
  - 在测试环境里，从 Ferry 0.4.0 和 mcp 开发版各迁移一次，迁移后不留旧文件。
- 代价：重任务；验收要先在测试环境里装好旧版。

### 73. 名字、文档和剩下的挪动

- 范围：
  - 照第 66 项的表改代码里的名字、版权行和版权头检查。
  - README、安装与使用、CHANGELOG、调研、历史各合成一份。
  - `mcp\`、`bridge\` 里剩下的部分（服务器、交换格式 crate、测试、文档）挪到最终位置，删掉这两个子目录；AGENTS.md 的按需阅读索引跟着改。
  - 版权行里的 “Ferry contributors” 和 `LICENSE-EXCEPTION.txt`：一个 DLL 一份例外文本（bridge 补）。
- 验收：
  - `cargo xtask check` 照过。
  - 仓库里的旧名字只剩历史记录和迁移代码，列出剩下的位置。
  - 挪的时候两个会话都停下（同第 55 项）。

### 74. 真实环境换成合并后的产品（替代 mcp 第 53 项）

- 范围：卸掉 Ferry 0.4.0 和 mcp 的开发版，装上合并后的产品。装前备份；每一步都在对话里问，UAC 由用户点。删旧脚本、写新脚本都是写内容库，删旧 DLL 也要另外同意，每次都问；动手前告诉 DAZ汉化 的会话（bridge 补，迁移的细节见第 72 项）。
- 验收：
  - `status`、`diagnose` 没有报问题；
  - 真实 DAZ 和 Blender 5.2、5.3 里，一键传送和 AI 客户端的 `get_app_info` 都能用；
  - DAZ汉化 照常工作。

### 第 66–74 项的顺序和对已排各项的影响（2026-12-18 随本节一起确认）

- 顺序：66 → 67 → 68.1 → 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74。
  - 驱动（68.1、68.3）放在插件、扩展、安装程序（70–72）前面：之后只改一套驱动里的标识；70–72 的实测也只用这一套。
  - bridge 的会话照旧做它手上的 Ferry 32 → 35.0 → 29.4，只改 `bridge\`。68.2、68.3 等 29.4，69 等 32。
  - bridge 补（和 bridge 手上各项的先后）：
    - 66 只做决定，随时可以做。
    - 67 要挪 bridge 的规划，Ferry 32 也要改 bridge 的规划、`daz/Scripts` 和 SPEC：67 在两边约好的停顿里做。
    - 顺序是一条线，68.2 以后都要等 Ferry 32、35.0、29.4。等的时候 mcp 这边能做的：66、67、68.1，以及 mcp 第 64、54 项。
    - Ferry 35.0 只量；要是接着做 35.1，写进合并后的规划。
- 会话（AR，12-18 确认）：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分；每项开工时在本规划里写明由谁做。在那之前照旧：bridge 的会话只改 `bridge\`；mcp 的会话做 66、68.1 和 mcp 的项；67 在两边约好的停顿里做。
- 对已排各项的影响：
  - mcp 第 41 项第三批 → 68.1。用户 12-18 答过“做，但是现在先不做”，并进来照样做，不用等别的项。
  - Ferry 第 38 项 → 68.3。
  - 根目录第 57 项的信箱部分 → 69；第 58 项 → 72；第 65 项 → 70、71。AN 定的“先量再起草”，改成在第 70 项的验收里量一次。
  - mcp 第 53 项 → 74。
  - mcp 第 64、54 项：只改服务器和规格，可以插在任何两项之间做，建议放在等 Ferry 32、35.0、29.4 的那段时间里。
  - Ferry 第 35.0、29.4、32 项照旧。
  - 两边的发布（各自的第 16 项）照旧等用户要求；第一次公开发布用新名字。
- 代价总估：
  - 全量重跑实测至少三轮（68 的驱动、70–71、72 的验收），69 再跑一部分。按 12-17、12-18 的记录，每轮两边合起来约 1.5–2 小时。
  - 真实环境迁移要用户在场点 UAC。

## 已答复（2026-12-18，合成一个产品）

用户说“我预想的是合并完，mcp和bridge完成融合在一起，但目前看来有点偏差”，听了现状后要“起草一份以“一个产品”为终点的融合规划”。草稿 `9cf6342` 发给 bridge 的会话审，用户答“等 bridge 审完”；审稿写进 `1ce3600` 后问 AQ、AR，用户答：“照推荐确认”。

- AQ：第 66–74 项照草稿，终点 1–8 全做，顺序照“第 66–74 项的顺序和对已排各项的影响”。没选的：只做产品层（第 67、68 项不做，开发工具、规则和规划维持两份）；先不确认。
- AR：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分，每项开工时在本规划里写明由谁做。没选的：从第 67 项起只留一个会话。
- 这次确认的是终点、各项和顺序。“要改的裁决”里列的旧裁决（Ferry 2026-12-05、07、08、17，mcp 2026-12-05、07，根目录 AJ、AL）各在对应的项开工时逐条问，问之前照旧有效。各项的做法和验收开工时可以细化，改范围要先问。
- 第 67 项做完之前，两边照旧各有自己的规划：mcp 规划跟着改了顺序和第 41、53、54、64 项的去向；bridge 规划里第 37、38 项的去向由 bridge 的会话改。

## 已答复（2026-12-18，挪文件夹）

第 55 项的脚本演练过、Ferry 的会话审过之后问的：

- 挪不挪、怎么跑：“同意，在 DAZ 开新会话来跑”：两个会话都关掉后，用户在 `C:\Users\16097\Desktop\DAZ`（不在两个文件夹里）开一个新会话，由它跑 `merge55.ps1 -Phase all` 和 `verify55.ps1`，再照第 55 项往下做。没选的：用户自己在终端跑；先不挪。那个新会话要用户在它的对话里亲口要它跑，本节和记忆里写的“同意”不算授权（全局规则）。
- 以后从哪开会话：“照旧从 DAZ 开”：记忆目录不变，不用迁。没选的：从 `DazBlender\mcp`、`bridge` 开（AGENTS.md 一开会话就加载，但记忆要复制过去）。
- 提交作者（用户在 Ferry 的会话里答，Ferry 的会话 12-18 转达）：“用全局的名字”：合并后的仓库不设本地 `user.name`，旧提交不改。

## 已答复（2026-12-17 晚，两个仓库合并）

用户同时向本会话和 Ferry 的会话提出“要不两个项目合并吧，感觉重合程度不低啊”，两边各起草了一份；两边的会话都更倾向对方的方案，用户在 Ferry 的会话里看了对照表，答“按这张表定”（Ferry 的会话转达），本会话据此改好草稿（`183f0c2`）后在对话里问了两件事：

- 草稿和顺序（AI）：“确认，接着做 55、56（推荐）”：第 55–58 项照草稿，顺序 55 → 56 → 52 → 57 → 41 → 58 → 53，54 照旧由用户定；第 55 项挪文件夹前在对话里再问一次。对照表定的 AJ（并列的 `DazBlender\bridge`、`DazBlender\mcp`）、AL（根目录一份规划，两边各留自己的）随草稿一并确认。没选的：先做第 52 项再合；先不推进。
- AK：“要同一次提交的可直接改（推荐）”：合并后一个会话要改另一边子目录里的文件，凡是两边要在同一次提交里一起改的，可以直接改，动手前先告诉对方的会话；其余照旧写成文字发给对方。改掉 2026-12-05 的“对方要的改动写成文字发给它的会话”（第 55 项写进根 AGENTS.md）。没选的：照旧一律发文字。

## 待答问题

- AI–AL（2026-12-17 晚，第 55–58 项的草稿）同晚答复，见“已答复（2026-12-17 晚，两个仓库合并）”。问时的原文：
  - AI. 草稿和顺序：推荐照草稿，四处替换做完就做第 55、56 项。另一种：先做完第 52 项（独立的）再合。
  - AJ. 根目录：用户在 Ferry 的会话里按对照表选了 `DazBlender\bridge`、`DazBlender\mcp`（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：沿用 `DazBlenderMCP` 或 `DazBlenderBridge` 当根目录。
  - AK. 合并后改对方子目录里的文件：推荐“要两边在同一次提交里改的，可以直接改，动手前告诉对方的会话”。另一种：照旧一律写成文字发给对方的会话。
  - AL. 规划：用户在 Ferry 的会话里按对照表选了根目录一份、两边各留自己的（Ferry 的会话转达），本会话确认草稿时一并确认。没选的：现在就把两份合成一份。
- AM（mcp 规划）：mcp 的第 59–64 项草稿和新顺序，连同第 57、58 项的 12-18 补充；12-18 同日确认（“照草稿确认（推荐）”）。
- AQ、AR（12-18 同日答复：“照推荐确认”，见“已答复（2026-12-18，合成一个产品）”）。问时的原文：
- AQ（2026-12-18，第 66–74 项的草稿）：
  - 推荐：照草稿确认，终点 1–8 全做，顺序照“第 66–74 项的顺序”那一节。
  - 另一种：只做产品层，即第 66、69–72、74 项（名字、信箱、插件、扩展、安装程序和发布包、真实环境）；开发工具、规则和规划维持两份，第 67、68 项不做，第 41 项第三批和 Ferry 第 38 项照原样。
  - 另一种：先不确认。
- AR（2026-12-18，会话）：
  - 推荐：bridge 的会话做完 Ferry 32 → 35.0 → 29.4 以后，两个会话按项分工，不再按子目录分；每项开工时在本规划里写明由谁做。
  - 另一种：从第 67 项起只留一个会话。
- AN（12-18 同日答复：“排在第 58 项之后做”，见第 65 项）。问时的原文：第 65 项（候选 p）：推荐现在不做，第 57、58 项做完再定，第一次公开发布前再看一次。另一种：排在第 58 项之后做，开工前先量。
