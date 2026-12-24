# 根目录规划的历史

2026-12-23 从 `plan.md` 原样挪来：当时的状态行、第 55–58 项的引言、第 55、56、57 项的原文和进展，第 66 项定下之前的原文，以及“已答复”“待答问题”各节。只作查阅；还没做的项在 [`plan.md`](plan.md)。文中的“本文件”“本节”指当时的 `plan.md`。

> 状态（2026-12-18）：第 55 项进行中：两个仓库已合成 `DazBlender`（合并提交 `32a4a8b`），根目录的文件、两边跟着改的和跨两边的实测都做完了，进展见第 55 项末尾；只剩用户点信任这一步（DAZ汉化 的旧路径 12-18 晚已由根目录会话改好）。第 56 项（一个 Cargo 工作区）12-18 由 Ferry 的会话做完，记录见该项末尾；第 57 项 12-18 做完了 sha256、zip、Windows 辅助、daz-run 四样（mcp 的会话），只剩信箱部分，照旧等 Ferry 第 32 项；根目录接下来是第 58 项，排在 mcp 41、64 之后。之后的顺序 55 → 56 → mcp 52 → 57 → mcp 41 → 58 → mcp 53，mcp 54 照旧由用户定。2026-12-18 两边各自选了本轮的任务：第 56 项由 Ferry 的会话做，排在它的第 31、34 项之后；mcp 的草稿把顺序改成 mcp 59 → 60 → 52 → 61 → 62 → 63 → 56 → 57 → mcp 41 → mcp 64 → 58 → 65 → mcp 53（mcp 规划的待答问题 AM；65 是同日 AN 插入的），第 57、58 项加了调研的补充，同日确认（mcp 规划的“已答复（2026-12-18，本轮选题）”）；候选 p 起草成第 65 项，同日用户答 AN：排在第 58 项之后（mcp 53 之前），开工前先实测，再起草做法和验收。12-18 晚：用户只选了「逆向 DAZ 和 Blender 里对两个项目有价值的内容」，调研报告在 `docs/调研-逆向-2026-12-18.md`；新候选已整理进三份规划（mcp 逆7、逆8，bridge 逆1、逆6，DAZ汉化 逆2–逆5），都还没排进规划，等用户选下一轮的任务。
>
> 2026-12-18 加：第 66–74 项（合成一个产品）起草，同日 bridge 的会话审过，补充已写进（标“bridge 补”），同日用户确认（“照推荐确认”，待答问题 AQ、AR，见“已答复（2026-12-18，合成一个产品）”）。第 57 项的信箱部分并进第 69 项，第 58 项并进第 72 项，第 65 项并进第 70、71 项，mcp 第 41 项第三批变成 68.1，mcp 第 53 项由第 74 项替代。往后的顺序：第 55 项剩用户的几步；66 → 67 → 68.1，等 Ferry 32 → 35.0 → 29.4 的时候做 mcp 64、54，然后 68.2 → 68.3 → 69 → 70 → 71 → 72 → 73 → 74（细节见“第 66–74 项的顺序和对已排各项的影响”）。上面一段是确认前的状态，留作记录。
>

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
    - DAZ汉化 的 7 行旧路径：12-18 晚由根目录会话改好——`AGENTS.md` 原第 146、148、149、189 行，`docs\ai\agents\live-testing.md` 原第 19、37 行，`docs\ai\agents\plan.md` 第 112 行，`..\DazBlenderBridge` → `..\DazBlender\bridge`、`..\DazBlenderMCP` → `..\DazBlender\mcp`；顺带把 AGENTS.md「Sibling repositories」开头改成「一个兄弟仓库、两个目录」，把 live-testing.md 里已删掉的 `tools\daz_run.ps1` 改成 `cargo xtask daz-run`（在 `..\DazBlender\bridge` 里跑），并在它的规划末尾加了 2026-12-18 逆向调研的候选一节。它的代码两个文件夹都没写，没动。
    - 用户：Claude Code、Codex 第一次在 `DazBlender` 里开时点信任。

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

### 66. 定名字、标识和目录：定下之前的原文（2026-12-23 挪来）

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

### 第 66–74 项的顺序：写成一份规划之前的原文（2026-12-23 挪来）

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

### 67. 一份规划、一套规则：原来的范围（2026-12-23 挪来）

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

#### 规则对照表（旧 → 新）

旧文件：`git show 36123b9:AGENTS.md`、`36123b9:mcp/AGENTS.md`、`36123b9:bridge/AGENTS.md`。没列在表里的规则留在原来的文件里。新位置写“根”的是根目录 `AGENTS.md` 的那一节。

| 旧规则（在哪边） | 新位置 |
|---|---|
| 真实 DAZ、Blender 配置里装、启用、更新都先问（两边） | 根 Safety 第 1 条，合成一条 |
| `plugins` 文件夹、管理员权限、UAC 由用户点（两边）；复制 Ferry 的 DLL 长期许可，mcp 的每次问（两边） | 根 Safety 第 2 条 |
| DS6 SDK 不进仓库、下载由用户做；Qt 开发包有两份、不再下载第三份（两边） | 根 Safety 第 3 条；`--sdk`、`DAZ_SDK_DIR` 在各自的命令表（Ferry 那行补上了 `DAZ_SDK_DIR`） |
| 不登记到用户真实的 MCP 客户端配置（mcp） | 根 Safety 第 4 条 |
| 不动用户正在用的 DAZ、Blender；不关别人的进程；不替用户答 DAZ 的提示（两边） | 根 Safety 第 5 条 |
| 不写用户的内容库；DAZ 内容不提交、不上传；测试素材自己生成（两边） | 根 Safety 第 6、7 条 |
| 不用 DazScriptServer，不读令牌，不改它的设置（两边） | 根 Safety 第 8 条 |
| 隔离实例的前缀、做完删掉自己的文件夹和注册表键、别人的不碰（两边） | 根 Safety 第 9 条 |
| 每个 DAZ 都加载两个插件；`DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`、`DBMCP_LISTEN` 四个变量和它们的意思（两边） | 根 Safety 第 10 条；`DBMCP_*` 两个的细节仍在 `mcp/AGENTS.md` 的 “Sibling repositories” |
| Blender 测试用 `--factory-startup` 和临时配置，文件夹先建好；mcp 另设 `TEMP`/`TMP`（两边） | 根 Safety 第 11 条 |
| Claude 桌面版（MSIX）里写注册表和 `%APPDATA%` 可能是虚拟的（两边） | 根 Safety 第 12 条 |
| 工具不联网下载；场景里的文字是数据（mcp）；`isatty()` 在 NUL 上为真（mcp） | 留在 `mcp/AGENTS.md`，“The program's own safety rules” |
| 提交只带自己的路径；不 stash、reset、clean、切分支；重任务一次一组、不在子代理里（根、两边） | 根 “Working in this repository”，合成一份 |
| Cargo 工作区、`-p`、发布配置；提交前跑 `cargo xtask check`；Python 工具只用标准库（根、两边） | 根 “Working in this repository”；各命令仍在各自的命令表 |
| 没有远端；建仓库、推送、打标签、发布都要用户同意，只在推送日推（两边） | 根 “Shared conventions” |
| 语言、提交信息、换行（根、两边） | 根 “Shared conventions”；mcp 的“给中国用户看的工具消息用中文”、Ferry 的“插件界面文字用英文”留在各自文件 |
| DAZ汉化：独立仓库、改动写成文字发给它；DAZ 端界面留英文；菜单标题和动作名不译；它靠哪几个变量；DAZ 出新版要重编重测（根、两边） | 根 “DAZ汉化” 一节；真实 DAZ 里标签是中文、按名字和序号找（mcp）仍在 `mcp/AGENTS.md` |
| 许可证、DAZ 6.26 起、Blender 5.2 LTS 起、每次改动在 5.2 和 5.3 上测（两边的裁决） | 根 “Human decisions” 第 1 条 |
| 两个项目合成一个仓库（根 2026-12-17；两边 2026-12-04、05 的“各自一个仓库”） | 根 “Human decisions”；两边重复的说明删掉 |
| 合并前的提交怎么查（根） | 根 “History from before the merge”，加一行旧规则文件的位置 |
| 按需阅读索引里两边的 `plan.md`、`live-testing.md` 几行（两边） | 根的索引；规划只剩一份 |

删掉的（理由）：

- Ferry 的“用户有一份 Blender 5.2 的真实配置”：现在 5.2、5.3 两份都有，规则本身已写明真实配置的位置。
- 两边各写一遍的“重任务一次一组”“不在子代理里”“换行”“提交信息”：重复，只留根目录一份。
- Ferry 的 “xtask 的别名和锁文件在哪” 一句：根目录 “Working in this repository” 写了工作区的布局。
- 根目录的“两个会话各在一边”的部分说法：现在通常只有一个会话；两个会话时的规矩留着。
- 12-18 “Ferry 第 32、35.0、29.4 项做完后按规划项分工”里的第 32 项：不做了（AU）。

改了意思的（合并时顺带定的，都是变严或说清楚）：

- mcp 的“只问不写内容库”和 Ferry 的“征得同意可以写真实库”合成一条：只有 Ferry 的“Blender to Daz”能在用户同意后写。
- mcp 的“不动用户的 DAZ、Blender”“不登记客户端”、先建好 `BLENDER_USER_RESOURCES` 文件夹，现在也管 Ferry；Ferry 的“工具输出用英文”现在也管 mcp 的开发工具。
- 改了根目录的 `crates\`、`Cargo.*`、`.cargo\` 时，两边的检查都要跑（原来没写）。

核对：

- 用脚本把三份旧文件按段落和新文件比，列出变了或挪了的 61 段，逐段对过上表；旧文件里用反引号标出的名字，在新文件里一个都找不到的有 13 个（核对前的版本），都是写法变了（实例名写成 `<prefix>`、路径改成新位置）。负向对照：去掉 Qt 路径那一句，脚本报出来；只去掉一句没有反引号的话，脚本报不出来，所以另请一个没参与改写的子代理逐条读了一遍（结果在下面）。
- 规划：旧的三份规划和三份历史共 4,042 行非空行，34 行在新文件里找不到，都是改写过的标题、状态行，和随 Ferry 第 32 项去掉的几条；负向对照（改掉新规划里的一行）多报一行。
- 独立核对：一个没参与改写的子代理把三份旧文件逐句和新文件比，报了 29 条。一条安全规则变窄：mcp “自己的测试不用默认信箱”合并后只管 DAZ 实例，漏了 Blender 测试和手动起的服务器；六条变松（如 `git clean` 只在有别的会话时才禁、只改 `crates\` 时不用跑检查）；几处互相矛盾（改名后旧裁决没标“已被取代”、两个会话怎样分工）；其余是过时的说法。属实的都改了。它建议 `DAZ汉化` 的两份文件也改（“各有自己的规划”等），那是另一个仓库，留给用户转给它的会话。
- Codex 0.179.0 用空的配置文件夹跑 `codex debug prompt-input`：从 `DazBlender\`、`mcp\`、`bridge\` 启动都载入了根目录的和那一边的规则，没有截断；从 `Desktop\DAZ` 启动一条都不载入（那里没有规则文件）。

### 68.1. mcp 实测驱动共用的骨架（2026-12-23 完成）

- 范围照用户选的“只合点名的两类，重跑 15 项”（原 mcp 第 41 项第三批），只动 `mcp/xtask/src`：
  - Blender 一个版本的一次会话：起一个带窗口或后台的 Blender，等它监听，连上服务器，跑这一项自己的检查，再查它退出时收走在场文件。原来 7 个驱动各写一遍，现在是 `accept/scene.rs` 的 `window_session`、`background_session`、`two_phases`、`listed_names`。
  - DAZ 一项的收尾：读 `result.json`、查场景已清空、查真实配置没变、记下别的会话新建的东西；4a、9b 两项整个驱动相同，合成 `daz.rs` 的 `drive_prompted`。
- 代码少了约 150 行（17 个文件，加 295、删 448，含说明注释）。没合的：各项自己的检查、参数和只有一处用的步骤。
- 验收：检查名、顺序、结果和 12-17、12-18 的记录逐条比。重跑了 16 项：Blender 3、4b、5c、9a、11、13、22，DAZ 4a、5a、5c、9b、11、13、19、22、29d，全部退出码 0，没有失败的检查。15 项逐条相同；DAZ 19 多一条“没启动的 Blender 都还在”：这条只在运行期间没有别的 Blender 开关时才查，12-17 那次有（当时记成了提示），与这次改动无关。改动前的 Blender 5c 需要 DAZ 5c 先导出的包，所以多跑了一项 DAZ 5c。
- 负向对照：比对脚本把一条检查改名后报“不同”。

### 68.2. 两个 xtask 合成一个，CI 挪到根目录（2026-12-23 完成）

- 用户原话：“执行第 5 步，然后停止：68.2：两个 xtask 合成一个，CI 文件挪到根目录并改两处”。
- 布局：`mcp\xtask`、`bridge\xtask` 合成根目录的 `xtask\`，一个包、一个 `xtask.exe`；`cargo xtask` 的别名只剩根目录 `.cargo\config.toml` 里的一份（cargo 会往上层找，在 `mcp\`、`bridge\` 里照样能用）。先一次提交只 `git mv`，再一次提交改内容，这样 `git log --follow` 跟得住。
- 命令：原来的每一条都还在，写法不变。两边都有的 5 条（`check`、`build-blender-ext`、`build-daz-plugin`、`build-release`、`daz-run`）看在哪个文件夹里运行：`mcp\` 里做 mcp 的，`bridge\` 里做 Ferry 的，在根目录两边依次都做（`xtask/src/side.rs`）。例外：`daz-run` 在根目录会拒绝，因为实例前缀、信箱变量两边不同；`build-daz-plugin --out` 在根目录也拒绝，否则两个插件会编进同一个文件夹。新增的只有这些：Ferry 的 `build-blender-ext` 也认 `--debug`（没有作用，它的模块总是 release 版）。
- 合掉的重复代码：`util`、`blender`、`blender_ext`、`daz_plugin`、`check`，和 `release` 里两边相同的部分（许可证清单、`SHA256SUMS`、打 zip、读版本号）。两边真正不同的放在 `release/mcp.rs`、`release/bridge.rs`、`daz_run/mcp.rs`、`daz_run/bridge.rs`。xtask 两边合计少了约 430 行。驱动原样挪，只改了找 Ferry 的 xtask 的地方（现在在 `bridge\` 旁边；旧提交的 `--bridge` 快照自带的也认）。
- 平台：mcp 的部分只在 Windows 上编译（`#[cfg(windows)]`），Linux 上编的、测的和以前一样只有 Ferry 那一侧；在 Linux 的根目录运行会说明跳过了 mcp，在 `mcp\` 里运行则退出码 2，不会假装通过。
- 变量：构建和测试用的 17 个 `DBB_*`、`DBMCP_*` 改名 `ROPEWAY_*`，不留旧名（第 66 项的表）。例外是 `DBB_BLENDER_ROOT`：`ci.yml` 还在设它，而用户只准了改两处，所以 `xtask/src/blender.rs` 先认新名、再认这个旧名。
- CI：`bridge/.github` 挪到根目录；`ci.yml` 改了用户准的两处（`cargo check` 从 `--workspace` 改成 `-p` 列表，注释里模块的旧路径）。还没改的列在规划第 68 项。
- 检查：
  - 测试：改前两个 xtask 有 116 + 43 = 159 个测试，现在也是 159 个：两边重复的 5 个合掉了（超时的程序会被结束、编到哪个文件夹、构建戳只对自己的 DLL 有效、选 MIT 许可、mcp 的“Blender 在哪”），新加 5 个（看文件夹分两侧、根目录两侧都做、两种布局都找得到 Ferry 的 xtask、`check` 测到工作区的每个包、Blender 运行记录写在 mcp 那侧）。其余包的测试数没变：mcp 214、Ferry 469、`crates\` 24。Python：mcp 63、Ferry 48，各在 3 个 Python 上跑。
  - 整套：根目录 `cargo xtask check --require-blender` 跑了四次：前三次各只有 1 个测试失败（三次都不是同一个，见下面“顺带发现”），第四次全过，退出码 0（146 秒；Rust 865 个，Python 63 和 48 个，各 3 个 Python）。`mcp\` 和 `bridge\` 里也各跑过一次 `cargo xtask check --only-this-python`，都通过。
  - 实测抓到一个检查没抓到的错：合并时把 mcp 的 Blender 运行记录写到了 `bridge\work\blender-runs`，而 DAZ 那侧的验收从 `mcp\work\blender-runs` 找交接文件。改成读写共用一个函数（`live/blender.rs` 的 `runs`），加了测试，改回错的那侧会变红。
  - 命令：25 种写法（每条旧命令至少一次，三个文件夹里）的退出码都和预期一致。两个插件从零编译并跑过自带的测试，两个发布包从零打成，`SHA256SUMS` 全对，Ferry 包的审计通过；和上一次的包比，多出和少掉的文件都来自两次打包之间的功能提交。旧的 `build`、`dist`、`release` 打包前先挪开，之后原样放回。
  - 真 Blender（5.2.6、5.3.1，隔离实例）：`blender-run --version all` 跑 `test_ifacialmocap_synth.py` 通过；`accept blender` 5a（55 条）和 5d（31 条）全过，检查名和顺序与改之前的记录逐条相同，它们会反过来调用 Ferry 的 xtask。
  - 隔离 DAZ：两侧各跑一次 `daz-run`（mcp 用 `item29d_scene.dsa`，Ferry 用 `probe_timer.dsa`），退出码 0，实例都清掉了；`accept daz` 5d 读到 Blender 那侧留下的交接文件，通过。
  - 负向对照 10 个，每个都先确认改动落下、变红，再还原变绿：xtask 或 `crates\` 的文件缺许可证文件头、驱动里写了 `SPEC.md` 没有的规则、两边的许可证清单各少一个包、两边 `CMakeLists.txt` 的版本号各改错、工作区多一个或少一个包、mcp 扩展的 id 改错。
  - Linux 只做了类型检查（`x86_64-unknown-linux-musl`，没有警告），没有跑测试：WSL 里没有装 cargo。`ci.yml` 改过的那条命令在本机跑过，退出码 0；CI 本身没有跑过。
- 顺带发现（没改）：三个测试在整套检查里各失败过 1 次，都是时间卡得紧。它们和被测的文件这次都没有动过（和改之前逐字节相同）；后两次失败时，同一套 Python 测试从 25 秒左右变成 45–57 秒，多半是机器忙：随后查到另一个会话正在同一台电脑上跑大量短进程。
  - `mcp/tests/test_blender_ext.py` 的 `test_a_render_past_its_limit_is_stopped`：只给子进程 1 秒来启动并渲出东西。让子进程启动时多花 1.2 秒，2 次都是同样的失败；单独跑 12 次全过。
  - 同一文件的 `test_a_stop_saves_what_was_rendered`：要求停下后 1 秒内结束，那次用了 1.18 秒。
  - `mcp/rust/tests/stdio.rs` 的 `stdin_close_withdraws_calls_in_flight`：之后单独跑 30 次、8 个并行跑 240 次都没有再现，原因没有查实。客户端断开后服务器最多等 0.2 秒撤回请求（`CLOSE_WAIT_S`；Claude Code 0.3 秒后结束整个进程树），机器忙的时候可能来不及。

### 68.3. Ferry 的 Python 实测驱动改成 Rust（原 Ferry 第 38 项，2026-12-23 完成）

- 用户原话：“执行第 1 步，然后停止：Ferry 的 Python 实测驱动改成 Rust（4,881 行），分四批；验收还是草稿，开工前确认”。开工前在对话里定了三条：对照用“同一份输入各跑一遍”；没有 Ferry 才能跑的两条用“临时卸载 Ferry 再装回”；`tests\` 里“留 3 个，多改 1 个”。
- 结果：`bridge\tests\daz` 不再有 Python，`bridge\tests` 顶层只剩 `_support.py`、`_synth.py`、`test_core.py`。`bridge\` 里的 `cargo xtask accept` 有 `menu`、`link`、`link-camera`、`quick-dialog`、`release` 五个自己起 DAZ 的驱动，`daz-check` 20 个核对（`daz-run --then-check <名字>` 也能起），`make-job` 6 种任务。代码在 `xtask/src/accept/bridge/`，29 个文件、非空 7,588 行（含 86 个测试），比换掉的 Python 长。四次提交：`7c7461d`、`387f51d`、`af412c4` 和第四批。
- 对照（同一份输入各跑一遍）：
  - 核对脚本：35 组（一个核对加它的运行文件夹和选项），34 组两版的检查名、顺序、结果、数值、退出码和写出的文件相同。剩下的一组是 `erc --negative`：Python 版从 29.1 起就跑不了（它要的公式模块已经是 Rust），Rust 版恢复了，两条错误的规则都如预期不通过。
  - 生成任务：18 种写法，生成的文件相同（去掉写着生成者的那行注释和时间）。
  - 自己起 DAZ 的驱动：7 种用法两版各实测一次，检查和记录相同，退出码都是 0。
  - `tests/blender/camera_back.py` 原来导入 `make_camera_job.py`，现在读 `accept make-job camera` 写的 `markers.obj`。Blender 5.2、5.3 里改前改后的包相同（时间除外），渲染图每张 36 万像素里最多 2 个差超过 0.001（坐标在 OBJ 里是 6 位小数）。
- 负向对照：每个核对、驱动和任务各改坏一处判断或一个值，都变红；`light-fit` 只量数值，没有判断，改坏后数值变了。
- 没有 Ferry 的环境：用户点了一次 UAC，16:09:37 到 16:16:53，约 7 分钟。没有真的卸载：把编好的测试版 DLL 临时换进 `plugins`，把真实内容库里 Ferry 的脚本文件夹挪开，跑完换回；Blender 的配置和安装记录没有碰。事后核对 DLL（`29DED2AC`）、5 个脚本、两个 Blender 的设置和扩展、`plugins` 的文件，都和之前相同。
- 今天的数据上两版都红、和这次改动无关的：`arkit-g9` 的检查组（`rigify-20-amp30-posed`，已知局限）、`retarget-to-daz` 的一组、三个旧的 LinkG9 运行，还有 `export-uvsets`（它要的旧导出器得先把 `FORMAT_VERSION` 改成今天的，而且 G9 的 6 个文件因后来的规划项已经不同；写在 `acceptance-commands.md` 那一行）。
- 和 Python 版不同的地方（不影响判断）：出错退出时退出码是 101，不是 1；失败的运行里，无穷大在 JSON 里写成 null。
- 检查：每批提交前在根目录跑 `cargo xtask check`，退出码 0；第四批加 `--require-blender`，退出码 0。
- 顺带发现（没改）：`daz-run --then <check.py>` 现在没有人用，留着给临时脚本；`bridge/tests/_support.py` 里 `sample_d2b`、`validate_root`、`get_path`、`strip_type`、`iter_records` 在这次之前就没有人用了。

原来的范围、分批和验收（从规划挪来）：

- 2026-12-18：并进根目录第 68.3 项（根目录规划“已答复（2026-12-18，合成一个产品）”）。范围和分批照本项。
- 来源：候选 R5（全局约定：能用 Rust 的都换）；调研第 19 节。用户 2026-12-18 定了顺序和分批（“已答复”第 54 条）；验收按全局约定的替换规则起草，用户 2026-12-23 开工前确认，改动写在下面各条里。
- 范围：`tests/daz/*.py`、顶层实测驱动（`accept_release.py`、`menu_actions.py`、`link_g9.py`、`link_camera.py`、`quick_send_dialog.py`、`_real_daz.py`）和 `tests/test_real_daz.py`、`test_render_job.py`、`test_live_scripts.py`、`test_daz_versions.py`（最后一个 2026-12-23 用户确认时加进来，45 行，改成 `dbb-format` 的测试），共约 4900 行 Python，改成 `xtask/src/accept/` 里的命令，照 DazBlenderMCP 的做法：`cargo xtask accept …`，DAZ 跑完后的核对用 `daz-check <名字>`，由 `daz-run --then-check` 启动；直接链 `dbb-format` crate，不另建测试 crate。`_support.py` 留 Python（`tests/blender` 里五个脚本导入它）。互相导入的脚本一起换（`check_sliders_g9` 被另外四个导入，`make_render_job` 被相机和灯光的任务脚本导入）。
- 分批（每批一次改动，同一次删掉换下的 Python 和它们在文档里的用法）：
  - 38.1：`accept` 分派、`daz-check`、`daz-run --then-check`（现在 `--then` 要 Python），`menu_actions`、`link_g9`、`link_camera`、`quick_send_dialog`、`_real_daz`（连同 `test_real_daz`），`check_load_g9` 和 `check_link_g9`。完成（2026-12-23）；`accept_release` 从 38.2 提前到这批（它导入 `_real_daz` 并启动其中两个驱动，互相导入的一起换），`test_daz_versions` 也在这批。
  - 38.2：不用 `dbb_format` 的核对 `check_jcm`、`check_load_graft`、`check_undo_clothing`、`check_undo_timeline`、`light_fit`；只用已是 Rust 的模块的 `check_shape_g9` 和 `check_apply_g9`、`check_erc`（恢复 `--negative`）、`check_hd_order`、`check_probe`。完成（2026-12-23）。
  - 38.3（29.3 之后）：`check_sliders_g9` 一组（`check_arkit_g9`、`check_arkit_bake_g9`、`check_anim_to_daz_g9`、`check_retarget_to_daz`）、`check_uvsets` 和 `check_export_uvsets`、`make_clothing_probe` 和 `make_undo_job`、`check_scale`、`make_load_probe`。完成（2026-12-23）。
  - 38.4：（29.4 已完成）`make_render_job`、`make_camera_job`、`make_light_job`、`test_render_job`，最后删掉 `test_live_scripts.py`。完成（2026-12-23）；`tests/blender/camera_back.py` 原来导入 `make_camera_job`，改成读 `accept make-job camera` 写的 markers.obj。
- 顺序：根目录第 57 项（daz-run、Windows 辅助、zip 合成一份）之后，免得多出第三份同样的辅助函数。开工前和 DazBlenderMCP 对一下：它的 `live/mod.rs`（`py_eq`、`py_cmp`、`wait_until`、`read_json`）和 `accept/daz.rs`（`daz_run`、`DazCheck`/`run_steps`、`finish_record`）是否挪进共用的 crate。
- 验收（用户 2026-12-23 在对话里确认）：
  1. 每批 `cargo xtask check` 通过。对照用同一份输入各跑一遍（原草稿是和最后一次 Python 版的记录比）：核对脚本对同一个 DAZ 运行文件夹先跑 Python 版再跑 Rust 版，检查名、顺序、结果、数值、退出码和写出的文件相同；生成任务的脚本比生成的文件；自己起 DAZ 的驱动两版各实测一次。
  2. 负向对照：每个换过来的核对改坏一处判断时变红。
  3. 换下的 Python 文件、AGENTS.md 命令表和 `acceptance-commands.md` 里的旧用法在同一批删掉。`tests/` 下留下的 Python 是 `_support.py`、`_synth.py`、`test_core.py` 和 `tests/blender`（原草稿只留 `_support.py`；`_synth.py`、`test_core.py` 测的是 Blender 载入的扩展模块，给 `tests/blender` 用）。
  4. 菜单项（11.1）和发布包验收的 DAZ 部分要在没有装 Ferry 的真实环境里跑：用户同意为此临时卸载 Ferry，跑完装回同一版（0.4.0），UAC 由用户点；只限这一次。
- 代价：每批都要独立 DAZ 实例的实测（重任务）。

### 69. 一套信箱（原第 57 项的信箱部分、mcp 第 43 项，2026-12-23 完成）

- 用户原话：“执行第 69 步，然后停止：一套信箱：信箱核心、规格、文件夹各合成一份，插件重编”。开工前问的四条在下面的“已答复（2026-12-23，第 69 项）”。
- 结果：
  - 规格：`spec\MAILBOX.md`，格式 `ropeway-mailbox` 0.1，规则 M1–M19。两份旧规格里的信箱部分删掉，只留指过去的一句。
  - 核心：`crates\mailbox`（`mcp\mailbox` 挪过来，加上传送用的 `import_package` 请求），`dbmcp.exe`、`mailbox.pyd`、`dbb_format.pyd`、xtask 都用它。两个插件用 `crates\mailbox-c`：同一个核心编成静态库，外面是 C 接口和一个 Qt 头文件。
  - 删掉的：mcp 的 C++ 核心 `DbmcpMailbox` 和测试，Ferry 的 `daz\plugin\mailbox`、`DbbMailbox.h` 和测试，`dbb-format` 里的信箱模块和它的样例检查（核心自己拒绝不合规格的消息）。
  - 文件夹：`%USERPROFILE%\.ropeway\mailbox`。AI 调用发到 `inbox/daz-<pid>`，传送的包发到 `inbox/daz`，互不抢。两个插件在同一个 DAZ 里各写一份在场记录，到第 70 项合成一份。
  - 变量：`ROPEWAY_MAILBOX`、`ROPEWAY_LISTEN`、`ROPEWAY_PRESENCE_LOG`。旧名都照认，新旧都设时用新的。
  - `ci.yml`：触发路径、包名、`ROPEWAY_BLENDER_ROOT` 一次改完，`xtask` 里认旧名的那一处删掉。
  - 发布工具：许可表的核对加上编进插件的 crate；信箱 crate 改了而插件没重编时，`build-release` 拒绝打包。
- 行为上的变化：
  - 交给 DAZ Script 的参数，键的顺序现在和客户端写的一样（以前按字母排）；
  - 工具的结果文件夹建不出来时，错误码是 `failed`，以前是 `internal`；
  - 在场记录的 `started` 是监听开始的时间，不是第一次写记录的时间；
  - 过期的请求和回复，每个监听启动时都会清（以前只有 mcp 的服务器清）；
  - Ferry 的 Python 模块 `dbb_format.mailbox` 换了接口（`PackageListener`），`schema.validate_mailbox_message` 和 `MAILBOX_*` 没有了，mcp 没用过它们；
  - DAZ 脚本的一句报错从 “is not a DazBlenderBridge mailbox message” 改成 “is not a mailbox message”（DAZ汉化 没有它的译文）。
- 检查：
  - 根目录 `cargo xtask check --require-blender`，退出码 0（Rust 943 个测试，其中信箱核心 76 个、C 接口 6 个；Python 63 × 3 和 31 × 3 个）。
  - Linux：`x86_64-unknown-linux-musl` 上类型检查没有警告；信箱的测试程序交叉编译后在 WSL 里跑，80 个全过。
  - `cargo xtask build-daz-plugin`（两边，带 SDK）退出码 0，Qt 测试全过。`dumpbin`：两个 DLL 都只导出原来的三个函数。大小：mcp 177,152 → 709,120 字节，Ferry 108,032 → 665,600 字节。
  - Blender 5.2、5.3：`test_link_synth.py`、`test_content_dirs_synth.py`、mcp 的 `accept blender 3`（63 项），退出码 0。
  - 隔离 DAZ，退出码都是 0：Ferry 的 `accept link`、`link-camera`、`link --plugin`（`link_g9`）、`link --quick`（`quick_action`）；mcp 的 `accept daz 2`（76 项）、`29d`（17 项），另加 `12`（33 项）和 `19`（81 项），这两项里两个插件和 Blender 同时用一个信箱。
  - 负向对照：认领标记不用独占创建，4 个认领测试变红；去掉 `catch_unwind`，测试进程直接结束。
- 实测发现并改掉的：`accept link` 放进去的“过期请求”原来设成两天前，新规则启动时就把超过 36 小时的清掉了，“没人认领它”因此测不到；改成 30 小时前。
- 真实环境：照用户选的“临时换真实的 DLL”，备份后把两个新 DLL 放进 `plugins`（`5E56C9E2`、`4D7186E7`），跑完换回原来的（`CAE1FCAD`、`29DED2AC`），哈希核对过。17:49 到 18:12，约 23 分钟：换回时的 UAC 第一回没有点成，第二回点成。事后核对：没有留下测试实例，真实的默认信箱没有被建出来。
- 跑不了的旧对照：`accept daz 24` 拿旧提交的工具脚本作对照，第 69 项之前的提交没有新信箱，现在会拒绝（退出码 2）。建议第 74 项时删掉它。

原来的范围和验收（从规划挪来）：

- 范围：
  - 一个只用标准库的信箱核心 crate（`crates\mailbox`），服务器、插件和 `.pyd` 都用它；
  - 两份规格里的信箱规则合成一份；
  - 一个信箱文件夹，传送和 AI 调用是其中的两类请求。
- 顺序：Ferry 第 32 项 2026-12-23 决定不做，本项不用再等它；和它有关的几条补充随它去掉（原文：`git show 36123b9:docs/ai/agents/plan.md`）。
- 名字：信箱文件夹和变量照第 66 项的表。
- 验收：
  - 两边的信箱测试全过；
  - 实测：mcp 第 2、29d 项，Ferry 的 `link_g9`、`quick_action`；
  - 旧文件夹里留下的东西怎么处理，写进第 72 项的迁移。
- 代价：要改两条裁决（见上）；插件要重编，装进真实 DAZ 照旧每次另问。

并进来的第 57 项信箱部分（从规划挪来）：

- sha256、zip、Windows 辅助、daz-run 四样 2026-12-18 做完，原文和进展在 `history.md`。信箱部分照第 69 项做，下面几条是它的输入：
  - 信箱规则不变，共用的代码按文件夹、格式版本参数化。原 mcp 第 43 项变成：mcp 的插件链进共用的信箱静态库（照 Ferry 第 28 项定下的做法）；“直接链 `dbmcp-mailbox` 还是另做只用标准库的静态库”开工时照旧问。
  - 能共用的是只用标准库的收件核心，做成普通的 lib，另加一个很薄的 staticlib 包（cargo#4280、#3169；Firefox 的 `gkrust` 这样做）。
  - 验收，mcp：第 2 项和第 29d 项（中止渲染）；新插件装进真实 DAZ 每次另问。
  - 验收，Ferry（它 `acceptance-commands.md` 第 28 项的几行）：`cargo test -p dbb-mailbox`；`cargo xtask build-daz-plugin --sdk <DS6 SDK>`；编好的 DLL 复制进 plugins（用户点 UAC）；然后 `cargo xtask accept link --plugin`、`cargo xtask accept link --quick --plugin` 和 12.1 的菜单项那一行。

并进来的 mcp 第 43 项（从规划挪来）：

- 范围：`DbmcpMailbox.cpp`/`.h`（约 480 行）和它的 C++ 测试（约 340 行）改由第 42 项那个 Rust 库编成静态库，经 C 接口链进插件；调 DS6 SDK 的 `DbmcpPlugin.cpp`、`DbmcpBusy.cpp` 留 C++。删掉 C++ 实现和测试，`cargo xtask build-daz-plugin` 先编 Rust 库。
- 做法（调研第二十四节）：静态库只用 Rust 标准库（`windows-sys` 经 `raw-dylib` 链接，在静态库里怎么表现没定论），独占创建标记用标准库的 `create_new`；Rust 默认的动态运行库和插件、Qt 的 `/MD` 一致，不开 `+crt-static`；每个导出函数包 `catch_unwind` 返回错误码（Rust 1.81 起 `extern "C"` 里没接住的 panic 直接结束进程，DAZ 没保存的改动就丢了）；系统库清单用 `rustc --print native-static-libs` 取，不写死；跨边界传 UTF-8 指针加长度，谁分配谁释放；CMake 用 `add_custom_command` 调 cargo（不加 Corrosion）。插件本来就没签名，被智能应用控制拦的风险不变。
- 代价：插件构建要同时跑 cargo 和 CMake；Rust 只链 release 版运行库，插件的 Debug 构建要另外处理；和 Ferry 的 `DbbMailbox` 不再是同一份代码，AGENTS.md“照 Bridge 的 `DbbMailbox` 同步”一条改成照规格同步。
- 验收：插件剩下的 C++ 测试和 Rust 测试全过；隔离 DAZ 里第 2 项验收和第 29d 项（中止渲染）重跑；新插件装进真实 DAZ 另问。
- 2026-12-17 记（读 Ferry 的规划）：Ferry 第 28 项同样要把它的 `DbbMailbox`（259 行）改成 Rust 静态库，开工前定 `cxx` 还是纯 `extern "C"`、CMake 怎样调 cargo、CRT 和 panic，并说会把本项目副本怎么跟写成文字问本项目会话。两边谁先开工，就把定下的做法告诉对方；代码仍各自一份（2026-12-05 裁决“各自一份，规则相同”）。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：静态库里带 raw-dylib 的导入能正常链接，只是不加 `/WHOLEARCHIVE`（第二十四节“没定论”的说法更正），所以静态库也可以用 `windows-sys`，按需要定；一个 DLL 只链一个 Rust 静态库（rust-lang/rust #143931）；系统库清单用 `--print native-static-libs` 取后去掉 `msvcrt` 和 `/defaultlib:msvcrt(d)`，运行库交给 C++ 目标（Drawpile、Corrosion 的做法）；纯 Rust 的静态库链进 Debug 构建多半没问题，插件现在只编 Release。

- 2026-12-17 晚记（读 Ferry 的规划和提交）：Ferry 先做完了它的第 28 项（`e075868`，没有偏离），定下的做法：
  - 纯 `extern "C"`，不用 `cxx`；只用 Rust 标准库，JSON 只写不读、自己写，DLL 里不加第三方 crate。
  - CMake 用 `add_custom_command`/`add_custom_target` 调 `cargo build --release`，不加 Corrosion；系统库清单配置时用 `rustc --print native-static-libs` 取，去掉 `msvcrt`；`/MD`，不开 `+crt-static`，不加 `/WHOLEARCHIVE`，一个 DLL 只链这一个 Rust 静态库。
  - 每个导出函数包 `catch_unwind`，出错返回错误码和消息。
  - C++ 测试的用例改写成 Rust 测试，另留一个很小的 C++ 测试经头文件把每个 C 函数调一次（含中文路径）。
  - 结果：DLL 从 108,032 字节变成 325,632 字节，导入只多 3 个系统 DLL，没有调试版运行库。
  - 它的规划写着把做法写成文字发给本项目会话；本会话的通知里没有，上面是读它的规划得来的。本项目开工时要另定一处：本项上面的“静态库只用 Rust 标准库”和“改由第 42 项那个 Rust 库编成静态库”对不上，第 42 项的 `dbmcp-mailbox` 依赖 `serde_json`（`preserve_order`、`float_roundtrip`）。是直接链它，还是照 Ferry 另做一个只用标准库的静态库，开工时问用户。
- 2026-12-17 晚加（调研第二十六节）：本项目和 Ferry 的插件在同一个 DAZ 进程里各带一份 Rust 标准库，没找到冲突报告（符号按 DLL 各自绑定，panic 钩子、TLS 各自一份）；内存只在分配的那个 DLL 里释放；不 `FreeLibrary` 卸掉用过 Rust 线程的 DLL；用 unwind（`panic=abort` 时任何 panic 都结束 DAZ），另设 panic 钩子写日志（GUI 宿主没有可用的 stderr）；编完用 `dumpbin /exports` 查插件没多导出 `#[no_mangle]` 的符号（rust-lang/rust #73958）；体积用 `lto`、`codegen-units = 1`、`strip = "debuginfo"`，插件保持 `/OPT:REF,ICF`。
- 第 42 项留下的：`DbmcpMailbox.h`、`DbmcpMailboxTest.cpp` 的注释还提着 `mailbox.py`、`test_mailbox.py`、`records.py`，随本项删改。

### 70. 一个 DAZ 插件（原第 65 项的 DAZ 部分，2026-12-23 完成）

- 用户原话：“执行第 70 步，然后停止：一个 DAZ 插件：两个 DLL 合成 dsp_Ropeway.dll，脚本装到同一个文件夹”。开工前问的三条在下面的“已答复（2026-12-23，第 70 项）”。提交：`1969e91`（只挪文件）、`b5a105c`。
- 结果：
  - 插件：`daz\plugin` 编出 `dsp_Ropeway.dll`，一个监听、一份在场记录 `daz-<pid>.json`，两边的菜单动作和 mcp 的工具脚本都在里面。两边原来的插件删掉。动作类的名字和 GUID 不变，日志前缀是 `Ropeway: `。
  - 脚本：Ferry 的 DAZ 脚本在 `daz\scripts`，安装程序装到 `Scripts\Ropeway`；插件的菜单项、mcp 的 `export_to_blender`、`load_from_blender`、`send_to_blender` 和两个安装程序都改到新文件夹找。
  - 变量：`ROPEWAY_SCRIPTS`、`ROPEWAY_TOOL_SCRIPTS`；旧名照认，都设时用新的。
  - 菜单：`Connect > Ropeway` 下是 AI 脚本开关；`File > Send To` 不变。
  - 版本：服务器、两个扩展、两个安装程序、脚本和插件都是 0.5.0（mcp 原来是 0.2.0，Ferry 是 0.4.0），没有发布。
  - 两个安装程序：装的都是 `dsp_Ropeway.dll`；`plugins` 里还有旧 DLL 时拒绝装，`status`、`diagnose` 报出来；卸载时提醒这个 DLL 两样功能共用。
  - 开发工具：`cargo xtask build-daz-plugin` 在哪个文件夹里跑都一样，输出到根目录 `build\daz-plugin`；两边的 `build-release` 和实测都用它。旧的输出文件夹 `mcp\build\daz-plugin`、`bridge\build\daz-plugin` 没有删（不在仓库里）。
- 行为上的变化：
  - `ROPEWAY_LISTEN=0`（旧名 `DBMCP_LISTEN`）现在连传送的包也不收；以前只关 AI 调用。
  - 在场记录里 `import_package` 只在找得到 `Load from Blender.dsa` 时才有。
  - 去掉了 Ferry 的隐藏设置 `DazBlenderBridge/Link` 里的 `mailbox`：它只有脚本认，插件从来不认，改了它两头就对不上。
  - 用新的 `uninstall.cmd` 卸 Ferry 0.3、0.4：脚本会删，旧的插件 DLL 只报出名字，要用它自己那一版的卸载程序（到第 72 项的迁移为止）。
  - 装在旧文件夹 `Scripts\DazBlenderBridge` 的脚本，新插件和 mcp 的工具都不找。
- 和规划不同的一处：`part`（一个进程里的第二份在场记录）只从 C 库和 Qt 头文件里去掉了，信箱核心和 `spec\MAILBOX.md` 的 M6 还留着：Blender 里现在也是两个扩展各有一个监听（`blender-<pid>.json`、`blender-<pid>-packages.json`），第 71 项合成一个扩展后再去掉。
- 检查：
  - 根目录 `cargo xtask check --require-blender`，退出码 0（两边的 Rust 测试；Python 63 × 3 和 31 × 3 个）；Linux 目标（`x86_64-unknown-linux-musl`）上类型检查没有警告。
  - `cargo xtask build-daz-plugin` 退出码 0，没有编译警告；C++ 测试 `RopewayMailboxTest` 4 个、`DbmcpBusyTest` 8 个全过。
  - `dumpbin`：只导出原来的三个函数；738,304 字节，原来两个分开是 665,600 和 709,120 字节（真实环境里装着的旧版是 108,032 和 177,152 字节）。导入的模块没有超出原来两个之和。
  - 隔离 DAZ，退出码都是 0：mcp 的 `accept daz 2`（76 项）、`29d`（17 项）、`12`（33 项）；Ferry 的 `accept menu`（`menu_actions`，14 项）、`accept link --plugin`（`link_g9`，Blender 5.2 和 5.3）、`accept link --quick`（一键发送，Blender 5.2 和 5.3），另跑了一次 `quick_action.dsa`（四个菜单项都在 `File > Send To`，插件都找得到脚本）。
  - 只设旧变量名：临时改 `daz-run`，去掉 `ROPEWAY_*`，只给 `DBB_MAILBOX`、`DBMCP_MAILBOX`、`DBB_SCRIPTS`（DAZ汉化 的 `Zh*` 实例就是这样设的），插件在临时信箱上监听，也收传送的包；再加 `DBMCP_LISTEN=0`，日志写 “not listening (DBMCP_LISTEN=0)”，不写在场记录。跑完改回，真实的默认信箱没有被建出来。
  - DAZ汉化 自己的检查没有跑：`tools\test_runtime.ps1` 用的是替身 `DAZStudio.exe`，不载入我们的 DLL，也不读我们的脚本，本项改了什么它都看不出来。它和我们真正连着的是上一条的四个变量。它的第 6 项（翻译我们的对话框）还没做。
- 启动时间和内存（隔离实例，各跑 5 次，第 1 次是冷启动，下面是后 4 次的中位数；两边都在监听）：

  | | 两个旧 DLL | `dsp_Ropeway.dll` |
  |---|---|---|
  | 日志第一行到 “DAZ Studio started” | 6.12 s（5.82–6.50） | 4.80 s（4.72–5.90） |
  | 其中 “Loading plugins...” 之前 | 4.36 s | 3.31 s |
  | 冷启动那一次 | 16.64 s | 4.55 s（文件已在缓存里，不能和左边比） |
  | 私有内存，空闲 12 秒后 | 1,245 MB（1,239–1,256） | 1,244 MB（1,234–1,263） |

  结论：内存没有差别，启动没有变慢。快了的 1.3 s 里约 1 s 在载入插件之前，那时我们的 DLL 还没有载入，是机器当时的快慢。载入插件到启动完成这一段，中位数从 1.82 s（1.75–1.93）到 1.56 s（1.40–1.64）；同一批里载入插件之前的那段也快了约四分之一，所以这 0.26 s 也不能说是合并省下的。“旧 DLL”用的是真实环境装着的那两个（第 69 项之前的版本），不是第 69 项编的那两个。
- 真实环境：照用户选的“临时换真实的 DLL”。备份后拿走 `29DED2AC`（Ferry）和 `CAE1FCAD`（mcp），放入 `dsp_Ropeway.dll`（`8D48DE5C`）；测完删掉它、放回那两个，哈希和整个 `plugins` 文件夹的清单都核对过，和之前相同。18:56 到 19:11，约 15 分钟，两次 UAC 都是用户点的。事后没有留下测试实例。

原来的范围和验收（从规划挪来）：

- 范围：
  - 两个 DLL 合成一个（`daz\plugin`）：一个信箱监听、两边的菜单动作、mcp 的工具脚本都在里面。
  - Ferry 的 DAZ 脚本挪进 `daz\scripts`，装到同一个文件夹。
  - 去掉两边互相避让的变量：信箱在第 69 项合成了一个，剩 `ROPEWAY_LISTEN` 和 `DBB_SCRIPTS`、`DBMCP_SCRIPTS`，照第 66 项的表换。
  - 两个插件现在各有一个监听，在同一个进程里写两份在场记录（`daz-<pid>.json`、`daz-<pid>-packages.json`）；合成一个监听后，去掉 `spec\MAILBOX.md` 里 M6 的 `part`。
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
  - 智能应用控制拦未签名的 DLL：合成一个之后，它被拦，两样功能一起停（bridge 补）。

### 71. 一个 Blender 扩展（原第 65 项的 Blender 部分，2026-12-23 完成）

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

### 72. 一个安装程序和发布包（原第 58 项，2026-12-23 完成）

- 用户原话：“执行第 72 步，然后停止：一个安装程序和发布包（开工时先问包的形态）”。问的三件事见“已答复（2026-12-23，第 72 项）”。提交：`f41ba4e`（只挪文件）和它后面的一个。
- 结果：
  - `crates\installer`（包 `dazblender-installer`）是唯一的安装程序，编进 `ropeway.exe`。`ropeway.exe` 就是原来的 `dbmcp.exe`（crate `mcp\rust`，包名 `ropeway`），`ferry-install.exe` 和五个 `.cmd` 删掉。装在 `%USERPROFILE%\.ropeway\server`，记录是 `%USERPROFILE%\.ropeway\install.json`。
  - 命令 `install`、`uninstall`、`status`（`diagnose` 是它的别名），五部分 `server`、`clients`、`scripts`、`plugin`、`blender`，`--skip` 跳过；跳过 `server` 就也不登记客户端。没检测到 AI 客户端时只装服务器，不算错。
  - 双击：没有参数、控制台里只有自己（`GetConsoleProcessList`）、标准输入输出都是控制台时出菜单，做完（成功或失败）等回车。别的情况没有参数就是用法错误，退出码 2。在 zip 里直接双击时资源管理器只解压 exe 一个文件：它说先解压整个 zip，什么都不改。
  - `status` 一次查两边原来各查的那些：服务器、每个客户端的登记、每个 Blender 里的扩展、DAZ 脚本和插件、DAZ 日志、智能应用控制、代码完整性日志、在监听的程序和版本、旧版剩下的东西、旧的环境变量名；每个 ✗ 下面写修法。
  - 迁移：认出 Ferry（`%LOCALAPPDATA%\Ferry`）和 DazBlenderMCP（`%USERPROFILE%\.dazblendermcp`）的旧插件、旧扩展、旧脚本、登记、记录和信箱，装之前列出来。脚本按记录里的 SHA-256 比对，改过的留着并写明；旧扩展启用着时先读它的偏好，再卸，再写进 `ropeway`；登记里用户加的环境变量和参数带过去；旧文件夹最后删，还有一部分没换掉或有旧程序在监听就留着、说原因。
  - 发布包：`cargo xtask build-release` 只有一个，在哪个文件夹里跑都一样，输出到根目录 `release\`；两份 crate 表合成根目录的 `THIRD-PARTY-NOTICES.md`；包里的安装说明是新写的 `docs\安装.md`，两边原来的“安装与使用”只留用法。
  - 实测：`cargo xtask accept install` 取代 mcp 的 `accept install 6` 和 Ferry 的 `accept release`，多了三种迁移和真的双击。
- 和规划不同的地方：四个命令变成三个（用户定的）；安装程序的 crate 在 `crates\installer`，不是规划写的 `installer\`（第 66 项的目录写的是全部 Rust 代码在 `crates\`）。
- 调研（开工前）：
  - 智能应用控制拦从网上下载的 `.bat`、`.cmd`：<https://support.microsoft.com/en-us/topic/smart-app-control-has-blocked-an-app-with-a-dangerous-file-extension-60343058-66f2-4548-b978-e484e13abe89>。没签名、带“来自网络”标记的 exe 由 SmartScreen 弹“仍要运行”：<https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation>、<https://textslashplain.com/2016/04/04/downloads-and-the-mark-of-the-web/>。所以 `.cmd` 不比 exe 好过，多一个 `.cmd` 没有好处。
  - 双击的判断：<https://devblogs.microsoft.com/oldnewthing/20160125-00/?p=92922>。本机实测（Windows Terminal 当默认终端也一样）：从资源管理器启动时控制台里只有它自己。
  - 没核实：下载的 `.cmd` 实际弹哪一个窗口。
- 检查（都在最后一次改代码之后跑的，退出码都是 0，除了写明的）：
  - 根目录 `cargo xtask check --require-blender`：Rust 940 个；Python 61 × 3 和 31 × 3 个（有一个在 Blender 的 Python 3.13 里跳过，原来就是）。之后只改了安装程序的一处测试（下面 Linux 那条），`cargo test -p dazblender-installer` 重跑 79 个全过。`cargo tree -p ropeway` 里没有 PyO3。
  - `cargo xtask build-daz-plugin`（插件只改了一句提示里的安装程序名字），`cargo xtask build-release`（Blender 5.3.1 重编扩展 zip，审核通过，`Ropeway-0.5.0.zip` 3,196,780 字节）。
  - `cargo xtask accept install --no-daz`：五段 122 项全过，记录 `bridge\work\install-runs\20261223-222601.json`。
    - `fresh`：拒绝的几种情形（没解压、客户端配置坏了、少给测试路径、Blender 开着）；装进空的家目录，六处客户端登记，真的 `claude mcp list` 连得上；每处登记的 `blender` 命令连到 5.2 和 5.3；装好的扩展导入 Genesis 9，和仓库里的结果一样；编译模块坏了 `status` 说得出，重装修好；卸载后什么都不剩。
    - `ferry`、`mcp`、`both`：先用 Ferry 0.4.0 和 mcp `cd7af55` 自己的安装程序装进临时环境，`status` 报出旧版，再装 Ropeway：偏好在真的 Blender 5.2、5.3 里搬了过来，用户加的参数和环境变量还在，改过的脚本留着，旧程序还在监听时先不删、说出是哪个，结束后再运行一次就删；最后没有旧文件（装之前先核对“找旧文件”的检查确实找得到它们）。
    - `window`：从资源管理器真的双击：开自己的窗口、出菜单、答错再问、在解压不全的文件夹里说明原因并等回车。
    - 真实环境（登记、Blender 配置、`plugins`、脚本、程序文件夹）前后一致。
  - `both` 第一次有 2 项没过，都是实测脚本自己的错：假装的“旧程序在监听”记录只写了一次，过 20 秒就算结束；要改的脚本名字写错（0.4.0 里没有 `dbb_util.js`）。改好后重跑全过。
  - Linux：`x86_64-unknown-linux-musl` 的类型检查通过；把编好的测试程序放进 WSL（Ubuntu 24.04）跑，安装程序 77 个里 1 个没过：测试用 `set_readonly(false)` 时在 Linux 上把“占着的文件”放开了，Windows 上没有影响。改了测试，再跑 77 个全过；`crates\` 的信箱、sha256、zip、win 也全过。旧安装程序的同一个测试也是这样写的。
  - `ci.yml` 第 103 行改完后的命令在本机跑过。CI 本身还没有跑过（没有推送）。
  - 没有跑：DAZ 那一段（装好的脚本和登记在 DAZ 里能不能用），见“已答复（2026-12-23，第 72 项）”，并进第 74 项。没有在开着智能应用控制的电脑上试过。
- 真实环境：没有动。

原来的范围和验收（从规划挪来）：

- 范围：
  - `dbmcp.exe install` 和 `ferry-install.exe` 合成一个 exe（`installer\`）：install、uninstall、status、diagnose，各部分都可以跳过。
  - 五个 `.cmd` 换掉（原第 44 项；双击 exe 的做法照第 58 项的调研）。
  - 一个发布包。
  - 迁移：认出 Ferry 0.4.0（`install.json`）和 mcp 的安装记录，卸掉旧 DLL、旧扩展、旧脚本，把 AI 客户端的登记改指到新 exe。
- 不是发布：只改安装程序和发布包的构建。
- bridge 补（迁移和清单）：
  - 脚本在用户的内容库里（`My Library\Scripts\DazBlenderBridge`），删或写都算写内容库，每次都问。先按 `install.json` 里的 SHA-256 比对：0.4.0 的安装程序覆盖时不查用户改过没有。
  - 扩展：记录里没有配置路径，经记下的每个 `blender.exe` 去卸；要留偏好就先复制出来。第 71 项量到的：
    - 旧扩展的偏好（Ferry 的 `content_dir`、`listen_for_daz`，mcp 的监听开关）只有在旧扩展启用着、它的偏好类还注册着的时候读得到：先读，再卸，再写进 `ropeway` 的偏好。`extension_path_user` 的数据也跟着扩展 id 走。
    - 不能在 `ropeway` 自己的 `register()` 里卸旧扩展；由安装程序在另起的 Blender 里做，做完那个 Blender 就退出。
    - 现在两个安装程序装的是同一个 `ropeway-<版本>.zip`，碰到启用着的旧扩展只在结果里写明要用户自己卸；`status`、`diagnose` 也报。合成一个安装程序时换成直接迁移。
  - 旧 DLL：删要用户每次同意（长期许可只管把新编的 DLL 复制进去）；也告诉 DAZ汉化，它的 `Zh*` 实例载入这些 DLL。
  - 记录：新记录写好、迁移成功后才删 `%LOCALAPPDATA%\Ferry\install.json`；在那之前 `status`、`diagnose` 要报出旧的那份。
  - 旧信箱文件夹有两个：`<GetTempPath>\DazBlenderBridge\mailbox` 和 `%USERPROFILE%\.dazblendermcp\mailbox`（第 69 项）。
    - 新版不读它们。里面只有临时的请求、回复、结果图和在场记录，不搬。
    - 装好新版后，没有旧程序在监听（在场记录都超过 20 秒没更新）才删；还有就说出是哪个程序、进程号多少，请用户关掉它再运行一次。
    - `status`、`diagnose` 看到旧文件夹里还有新鲜的在场记录，就报“这一头还是旧版，两边互相看不见”。只更新了一头时，用户看到的只是“对方没在接收”，这条是唯一的线索。
    - 环境变量 `DBB_MAILBOX`、`DBMCP_MAILBOX` 设着的话提醒改名：新版照认。
  - 卸载时，新信箱 `%USERPROFILE%\.ropeway\mailbox` 没有程序监听才删。现在两个卸载程序都留着它，因为另一样可能还在用。
  - 第三方声明：Ferry 的发布审核检查它的 crate 表等于编进 `ferry-install.exe` 的 crate，一个安装程序就只有一张表；只作参考的说明（DazToBlender、Diffeomorphic、ARKit 的名字）留着。第 69 项起两边的表也核对编进插件的 crate；第 71 项起也核对编进扩展的 `dbb_format` 的 crate（带 PyO3）。
- 验收：
  - mcp 的 `accept install 6`；
  - Ferry 的 `cargo test -p ferry-install`（含 `--ignored`），以及 `cargo xtask accept release`（在 `bridge\` 里）合并后的等价验收；
  - 在测试环境里，从 Ferry 0.4.0 和 mcp 开发版各迁移一次，迁移后不留旧文件。
- 代价：重任务；验收要先在测试环境里装好旧版。

并进来的旧项的原文（从规划挪来）：

#### 58. 安装程序和发布包

- 2026-12-18 起（AQ）：并进第 72 项。下面问产品形态和名字的两条移到第 66 项：形态定为一个包、一个安装程序，名字在第 66 项定。

- 开工时先问用户产品形态：两个发布包，各自的安装程序共用代码；还是一个包、一个安装程序、两样可选。现在是 Ferry 的 `ferry-install.exe` 和本项目的 `dbmcp.exe install` 两套，加上本项目的三个 `.cmd`（原第 44 项）。
- 公开名字 “Ferry”（Ferry 2026-12-07 的裁决）留不留，同时问：用户 2026-12-18 在 mcp 的会话里问合成一个仓库后是不是就不用叫 Ferry 了，听了现状（仓库里 557 个文件有 428 个带这个名字，多是版权行；还有 `ferry-install.exe`、发布包名、定下的 GitHub 仓库名 `ferry-3d`、真实环境装着的 0.4.0）后答“第 58 项时一起定”。在那之前产品名、代码和文件照旧；会话对用户说话时把这一边叫“bridge 那边”。
- 不是发布：只改安装程序和包的构建，发布照旧等用户要求。
- 验收：本项目 `cargo xtask accept install 6`；Ferry 补：`cargo test -p ferry-install`（含 `--ignored` 的真实 Blender 测试）和它第 22 项的发布验收 `cargo xtask accept release`（重任务；要编好的 DLL 和 `cargo xtask build-release` 的发布包）。真实环境装不装另问（第 53 项）。
- 2026-12-18 加（mcp 的调研第二十七节，随 mcp 规划的待答问题 AM 同日确认）：
  - 要换掉的 `.cmd` 是五个：本项目的三个，加 Ferry 的 `install.cmd`、`uninstall.cmd`。
  - 双击 exe：别的 Rust、Go 工具多用 `GetConsoleProcessList == 1` 判断；从浏览器的下载列表或 SmartScreen 启动时父进程不是资源管理器，所以只看进程数；rustup-init 不判断，一律等回车。Windows Terminal 当默认终端时这个值是多少没找到第一手证据，开工时在本机实测。成功和失败都等回车。
  - 产品形态开工时照旧先问。调研的建议：一个包、一个安装程序、两部分可选（Ferry 是基础，MCP 默认装），DLL 名、扩展 id、信箱文件夹都不改。参照：mcp-for-blender 一个命令行做全部（登记客户端、装并启用插件、`update` 换旧配置并留 `.bak`）；DAZ 官方的桥每个目标软件一个产品，共用代码静态链接（`DazBridgeUtils`）；DAZ 论坛的抱怨是插件不出现、装到哪个 Blender 不清楚、卸载不干净，不是一个包还是两个。
  - Ferry 补（12-18）：换掉 Ferry 的 `install.cmd`、`uninstall.cmd`、只发一个包，改的是 Ferry 2026-12-07 的裁决（发布包带 `install.cmd`/`uninstall.cmd`），要用户按 Ferry 的裁决另行同意；Ferry 那边的验收是它第 22 项的 `tests/accept_release.py`，要先卸掉真实环境里的 0.4.0，每次都问。

#### 65. 一个 DAZ 插件、一个 Blender 扩展（并进第 70–72 项）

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
  - 智能应用控制：Ferry 第 29 项之后两个产品的 Blender 端都带编译的模块（Ferry 的 `dbb_format.pyd`、本项目的 `mailbox.pyd`），合成一个扩展不会减少它能拦的东西，只减少 DAZ 端的 DLL 数。
  - 换标识最便宜的时候是 Ferry 第一次公开发布之前（0.3.0、0.4.0 编好了没发，装过的只有用户的真实环境）：除了第 57、58 项之后，第一次公开发布前（Ferry 第 16 项、本项目第 16 项）也要再看一次。
- 用户裁决（2026-12-18，AN）：“排在第 58 项之后做”，没选推荐的“现在不做，之后再看”。第 58 项之后开工：先实测加载两个 DLL 的代价（DAZ 启动时间、内存），再起草做法和验收（含上面 Ferry 补的迁移、公共接口、DAZ汉化 几条），经用户确认后才做；要改的 2026-12-05 和 Ferry 2026-12-07 的裁决，那时一并问。
- 验收：开工前起草。

#### mcp 44. 安装、自检、卸载的双击入口改由 exe 处理

- 范围：`packaging/install.cmd`、`status.cmd`、`uninstall.cmd`（共 43 行）。
- 做法（调研第二十四节）：只用一个 `dbmcp.exe`，不另出小 exe（每多一个没签名的 exe，SmartScreen 和智能应用控制就多查一个）。不带参数、`GetConsoleProcessList` 只有它自己（从资源管理器双击）时，显示安装、自检、卸载的菜单，做完等回车再退出；别的情况照旧是 `serve`，客户端的登记不变。从命令行（`cmd /c`、PowerShell）不带参数启动仍是 `serve`。代价：双击下载来的 exe 会出 SmartScreen 的“未知发布者”提示（现在的 `.cmd` 出的是“打开文件”提示），Windows Terminal 当默认终端时这个判断还没核实，实测后定。
- 验收：`accept_item6.py` 照旧全过（含双击安装的那一段）；删掉三个 `.cmd` 和它们的用法、文档。
- 2026-12-17 加（调研第二十五节，2026-12-17 确认）：判断另加“标准输入输出没被重定向”；出错退出也等回车（Windows Terminal 接管时 `closeOnExit` 默认直接关窗口）；Windows Terminal 当默认终端时的判断在本机实测（本机装了 1.25.3131.0，默认终端交给 Windows 决定；别人实测经 ShellExecute 交给它时只返回自己）；`installer.rs` 21 处、`server.rs` 2 处提到 `.cmd` 的地方一起改。

### 逆6. 形态键整块读写（2026-12-23 完成）

- 改了什么（`bridge/blender/dbb_bridge` 的 `importer`、`shapes`、`update`、`exporter`、`arkit_bake`）：形态键一律用 `.points`，不再用 `.data`；`arkit_bake` 读求值后的顶点改用 float32 缓冲区。两份 `_key_points`（“没有 `.points` 就用 `.data`”）删了一份半：5.2 起一直有 `.points`，兜底永远走不到；`exporter` 那份只剩读取。比候选里写的“只剩两处”多，因为兜底也一起删了。
- 单次读写（10 万顶点，5.2.6 和 5.3.1）：float32 缓冲区用 `.data` 约 4.2–4.5 ms，用 `.points` 约 0.02–0.03 ms；写进去再读出来逐位相同，求值结果也相同。float64、隔位切片、列表两种写法都要逐个转换，`.points` 快 1.6–4 倍。形状是 (N, 3) 的数组两种都报错。
- 真实角色（只读已有的测试输出）：ARKit 烘焙（`20261218-040026-SlidersNew`）改前改后的 414 行输出只有耗时不同，烘焙 1.38、1.07 → 0.97、0.82 秒（5.2.6），1.16、1.01 → 0.81、0.91 秒（5.3.1），各跑一次；导入（`20261217-160458-Perf`）的指纹和第 29 项之后的逐部分相同，导入本来就快，没有可见差别。
- 测试：用到形态键的 13 个合成数据测试在两个版本上都过；`cargo xtask check` 过。

### 逆7. 后台模式下看 3D 视口（2026-12-23 完成）

- 改了什么：`capture_viewport` 在后台模式（`blender -b`，没有窗口）不再报错，而是把视口画进离屏缓冲区（新文件 `mcp/blender/dazblender_mcp/offscreen.py`：`gpu.init()` 加 `GPUOffScreen.draw_view3d()`，矩阵自己算）。取文件的窗口里最大的 3D 视口，没有就取其他工作区里最大的，用它自己的角度、着色和叠加层；结果里有 `background: true`。`frame_camera` 在后台也会让这个视口看向相机。规则写在 `mcp/protocol/SPEC.md` B4、B10。
- 画不出的：标题栏、侧栏、操作手柄、视口上的文字、相机的背景图。着色是“渲染”而引擎是 Cycles 时，Blender 只给出一片单色，所以改画材质预览，并在 `notes` 里说明，画完把着色设回去。
- 原型（隔离的无头脚本，5.2.6 用 OpenGL，5.3.1 用 Vulkan）：`gpu.init()` 0.9、0.3 秒，之后实体着色每张 5–9 毫秒，材质预览第一张约 0.5–0.65 秒；同一场景画两次逐像素相同；正式渲染（Workbench、EEVEE、Cycles）和重新载入文件之后还能画。
- 验收：`cargo xtask accept blender 3` 的后台部分现在两个版本都跑。画面里洋红方块的位置和手算的差不到 1 个像素，每个版本 0.8–1.4 秒（含启动显卡）；`3` 和 `4b` 全过。负向对照：把画面上下颠倒、让 Cycles 直接画，对应的检查变红；选视口的单元测试（`ViewportTest`）改坏四处各自变红。
- 候选里还写了把有窗口时的截图换成 `Window.screenshot()`，没做：现在的截图能用，换掉只是少一个临时文件。
- 没验的：没有可用显卡的电脑。读源码的结论是 Blender 自己可能崩溃，拦不住；SPEC B4 写明了。
（2026-12-23 量完，不用）

- 想用在 mcp 渲染子进程（`mcp/blender/dazblender_mcp/render.py`）的 Blender 命令行上。量的是真实 G9 角色导入后存的 `.blend`（16 MB，求值后 14.3 万顶点，617 个驱动的形态键，一处姿势），5.2.6 和 5.3.1，临时配置。
- 后台模式下载入本来就不求值：默认和加上选项，`open_mainfile` 都是 0.18–0.24 秒，之后第一次求值都要 0.85–1.05 秒。加上选项省不下这一次，因为渲染本来就要求值。
- 从启动到退出各 5 次（交替跑）：5.2.6 默认 2.4–4.3 秒、加选项 2.0–3.9 秒；5.3.1 默认 1.6–4.6 秒、加选项 1.4–5.1 秒，差别小于波动。矩阵、形态键、骨骼和一张 Workbench 渲染的像素都相同。
- 结论：不加。以后要用，先量带窗口的 Blender：这个选项的说明针对的是载入时就求值的情形。

## 已答复（2026-12-23，第 72 项）

- 包的形态：“zip，双击 ropeway.exe（推荐）”：`Ropeway-<版本>.zip`，没有 `.cmd`；解压后双击出菜单，做完等回车；命令行也能用。改掉两边 2026-12-07 的“发布包带 `install.cmd`/`uninstall.cmd`”。
- 默认装哪些：“默认全装，可只装互传（推荐）”：直接按回车全装，菜单第二项只装互传、不装 AI 助手；任何一部分都可以 `--skip`；没检测到 AI 客户端时只装服务器，不报错。
- 只读检查：“合成一个 status（推荐）”：两边查的合在一起，每个问题下面写修法；`diagnose` 照样认，做同一件事。
- 安装实测里 DAZ 那一段什么时候跑（做完其他检查后问的）：“并进第 74 项（推荐）”。它要把新 DLL 放进真实的 `plugins`；第 74 项本来就要装，先只装插件、跑这一段、再装其余部分，不用临时换一次。
- `ci.yml` 第 103 行的包名 `ferry-install`：“改，跟本项一起提交（推荐）”，换成 `dazblender-installer`。

## 已答复（2026-12-23，第 70 项）

- 怎么实测：“临时换真实的 DLL（推荐）”：先备份，把真实 `plugins` 文件夹里的两个旧 DLL 拿走、放入新的一个，测完换回并核对哈希；两次 UAC 由用户点。
- 版本号：“现在全部改 0.5.0（推荐）”。只改号，不发布。
- Connect 菜单：“改成 Ropeway（推荐）”：AI 脚本开关放到 `Connect > Ropeway`；`File > Send To` 和动作类的名字不变。用户的 DAZ 把旧位置存在 `menus.dsx` 里，要不要挪到第 74 项再问。

## 已答复（2026-12-23，第 69 项）

- 改两条裁决：“同意，都改（推荐）”。规则合成一份 `spec\MAILBOX.md`，AI 调用和传送共用 `%USERPROFILE%\.ropeway\mailbox`，新格式名 `ropeway-mailbox` 0.1，旧文件夹不读。改掉 mcp 2026-12-05 的“各自一份，规则相同”和它自己的信箱文件夹。
- 核心带不带 JSON：“核心带 serde_json（推荐）”。插件里也带上，每个 DLL 大约多 270 KB。改掉规划原写的“只用标准库”。
- 怎么实测：“临时换真实的 DLL”。没选的是复制一份 DAZ 文件夹来测。
- `ci.yml`：“一次改完（推荐）”，不加新任务，不改触发频率。

## 已答复（2026-12-23，本轮选题和定名）

本轮开头用户说“继续推进/精修/简便化本项目。先整理并清理规划/所有候选项，再让我选本轮的任务，然后一定要先去github，X等平台上搜索调查。能并行就并行，尽可能地节省时间。”整理后（`36123b9`）问的：

- 本轮任务：全选了。根目录 66、67、68.1（只合重复最多的两类，重跑 15 项）；Ferry 35.0、29.4、32；mcp 54、64；候选 逆6、逆7、逆8 和“维护”（清单先给用户看）。
- 提交：“都提交，每项一次（推荐）”：每项做完、检查通过后在本地 `main` 上提交一次，不推送。

调研之后问的：

- AS（产品名）：“Ropeway（推荐）”。没选的：继续叫 Ferry；Wayspan。改掉 Ferry 2026-12-07 “公开名 Ferry”。
- AT（标识和目录）：“照表（推荐）”，表在规划第 66 项。没选的：服务器和安装程序放顶层文件夹；只改对外的名字。改掉的旧裁决：Ferry 2026-12-07 的“扩展 id、DLL 名、`DBB_*` 不改名”，2026-12-08 的仓库名 `ferry-3d` 和“第一个公开版本 0.3.0”（版本从 0.5.0 起），mcp 2026-12-05 的信箱位置 `%USERPROFILE%\.dazblendermcp\mailbox` 和变量名、2026-12-07 的安装位置。改名落地之前（第 69–73 项）代码照旧。
- AU（Ferry 第 32 项，不靠插件 DLL 的接收端）：“不做，记下原因（推荐）”。原因：智能应用控制拦得住未签名的 DLL，多半也拦得住 Blender 扩展里同样未签名的 `_core.pyd`，那时 Blender 发不出东西，接收端帮不上忙。没选的：只测脚本能不能常驻；改个用途照做。有人只被拦了 DLL 时再捡起来，做法和调研在 Ferry 的 `docs/调研-2026-12.md`。
- AV（mcp 第 64 项）：“改做 Tasks（推荐）”，不做 Events。没选的：照原计划做 Events；两个都先不做。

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
