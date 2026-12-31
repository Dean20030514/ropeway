# 从现行文档挪来的旧情况（2026-12-30，第 164 项）

> 这些段落原来在现行文档里，讲的是已经过去的事或已经不用的东西。原文照抄（英文的保留英文），路径、版本和产品名都是当时的；只把一处作者本机的上级文件夹写成了 `<parent folder>`。索引、用户的答复在 [`../history.md`](../history.md)。

## 旧提交里的路径，旧的 DAZ 脚本和交换包（原在 `acceptance-transfer.md` 开头）

现在那里只留一句话和这里的链接。

Git on old commits (`history.md`, "合并之前的历史"): commits up to `acc4bf8` have `daz/` etc. at
their root, those from 2026-12-18 to `14999d4^` under `bridge/`. `<rev>:<path>` is relative to the tree root: `git
cat-file blob <commit>:daz/...` works as written for the first kind, the second needs
`<commit>:bridge/daz/...`. Run `git archive` from the root, with the paths that commit has.

Old Daz scripts for a comparison (`oldScripts`): since plan item 34 `dbb_export.js` and `dbb_link.js` load
`dbb_util.js` from their own folder, so take the whole folder. Only an exporter of today's format can be compared:
`package.rs` refuses an older one's packages. The folder is `daz/scripts` since root
plan item 70 (`git archive <commit> daz/scripts | tar -x -C work/old-<sha>`); before it `bridge/daz/Scripts/DazBlenderBridge`,
and in commits up to `acc4bf8` `daz/Scripts/DazBlenderBridge`.

Packages and combination files written before 2026-12-18 name the old folder
(`<parent folder>/DazBlenderBridge/...`), those from then to 2026-12-23 `.../DazBlender/bridge/work/...` or
`.../DazBlender/mcp/work/...` (also with `\\`), so loading them fails with "cannot read". Copy the package folders and
the combination file and rewrite the paths in the copies (plan item 34 did, `work/item34-pkgs`, `work/item34-combos`);
the content folders they name are still in `work`.

## 2026-12-05 测试留在用户信箱里的两个请求（原在 `live-testing.md`“Drivers”）

- `blender-run` passes `--result <tmp>/result.json` after `--`; the script writes `{"ok": true|false, ...}` there.
  Timeout: `ROPEWAY_BLENDER_TIMEOUT` seconds (default 600). It also sets the mailbox to a temporary folder
  (`ROPEWAY_MAILBOX`): Export to
  Daz sends by default, and on 2026-12-05 a test that called it without `send=False`, before this was set, left two
  requests in the user's shared mailbox (then `%TEMP%\DazBlenderBridge\mailbox`, created by that run and removed the
  same day). `tests/blender/test_link_synth.py` fails when the default mailbox is the shared one.

## 本机装过的 Blender（原在 `live-testing.md`“Blender”）

- Installed: `C:\Program Files\Blender Foundation\Blender 5.2\` and `...\Blender 5.3\` (5.2.6 LTS since 2026-12-16 and
  5.3.1 since 2026-12-08, both with Python 3.13.13; earlier rounds ran 5.2.3 or 5.2.5 and 5.3.0). 5.2 is unpacked from
  the official zip (no MSI record; the 5.2.5 backup `Blender 5.2.5-old` was removed on 2026-12-17 with the user's
  approval, and `Blender 5.2.3-old` on 2026-12-16), 5.3 is the MSI. The user has
  profiles for 5.2 and 5.3 (both have the Ropeway extension 0.5.0 since 2026-12-24, plan item 74).

## DAZ 插件的大小（原在 `platform-facts.md`“The Daz plugin”）

合成一个插件之前那两个 DLL 的大小在这里；今天的大小在原处。

- Its mailbox is the Rust static library `crates\mailbox-c` (root plan item 69; plan item 28 made the first one
  here): the crate `mailbox` with `serde_json` behind a plain C interface, `catch_unwind` in every
  export (since Rust 1.81 a panic crossing `extern "C"` ends the process, Daz with it), wrapped for Qt by
  `qt/RopewayMailbox.h`. `mailbox-c.cmake` has cargo build it into the build folder and links the system libraries rustc
  lists for the standard library, without its `msvcrt`. The DLL is 738,304 bytes (the last two separate ones 665,600 and
  709,120; 108,032 and 177,152 before the Rust mailbox); it exports the same three functions as they did and besides Daz's,
  Qt's and the C runtime's imports `bcryptprimitives.dll`, `ntdll.dll`, `USERENV.dll` and
  `api-ms-win-core-synch-l1-2-0.dll`. One MSVC binary cannot link two Rust static libraries (rust-lang/rust#143931,
  open 2026-12-17): the DLL links only this one.

## Ferry 0.1.0、0.2.0 装进真实环境，和那时的验收拒绝条件（原在 `platform-facts.md`“The Daz plugin”）

现在的条件：`Scripts\Ropeway` 里的文件和要测的一样就继续，不一样或有两份才以 2 退出（`xtask/src/accept/transfer/real_daz.rs`）。

- Those runs need the real content directories free of Ferry's scripts: an isolated instance lists the real ones and
  `findFile` returns the first copy, so a real install shadows the mapped one. Since 2026-12-07 Ferry is installed in
  the user's real setup (approved in chat; scripts in `ContentDir0`, record in `%LOCALAPPDATA%\Ferry\install.json`):
  0.1.0 at 07:33, upgraded to 0.2.0 at 20:12 by running `install.cmd --yes` over it outside the app package (the
  0.1.0 scripts were checked unchanged against the record first, since install overwrites them; the DLL was already
  the release's, so no UAC). `xtask/src/accept/transfer/real_daz.rs` looks in the `ContentDir<n>` registry values and the
  installer's record (`%USERPROFILE%\.ropeway\install.json` since root plan item 72); `accept menu`, `accept link
  --installed` and `accept install` (without `--no-daz`) exit 2 with that message before starting anything. Runs with `ROPEWAY_SCRIPTS` (`accept link` without
  `--installed`, `daz-run` by default) are not affected: the plugin takes the variable first.

## 自动模式拒绝过一次提权复制（原在 `platform-facts.md`“The Daz plugin”）

- The elevated copy into `plugins` from Claude Code (`Start-Process ... -Verb RunAs`) was refused by the auto mode
  permission check on 2026-12-07, before any UAC prompt; when that happens the user runs the copy themselves.

## 从 0.3.0 升级到 0.4.0（原在 `platform-facts.md`“The release installed and removed”）

`install.cmd` 从 0.5.0 起没有了，改为 `ropeway.exe`。

- An upgrade (plan item 24, release run 20261211-124236, Blender 5.2.5 and 5.3.1): 0.4.0's `install.cmd` over 0.3.0
  (`blender --command extension install-file -r user_default -e` with the newer zip) replaces the extension in place:
  one copy per profile, enabled, its add-on preferences (a content directory set, "Listen for Daz Studio" off) kept.
  The scripts are copied over the old ones; a file only the older release had would stay, and the record would no
  longer list it (`install_scripts`; Ferry 22).

## DazScriptServer（原在 `platform-facts.md`，整节）

Ropeway 不用它，用户的 DAZ 里也从 2026-12-07 起没有它了；它留下的设置和令牌不要碰（根目录 `AGENTS.md`）。插件 2.18.0，`bluemoonfoundry/daz-script-server`，AGPL。

- Was installed in the user's Daz (`plugins\dsp_DazScriptServer-ds6.26-windows.dll`) and loaded in isolated instances
  too; it was removed with the user's approval on 2026-12-07 (`archive/machine.md`).
  The user's settings have "Start server when pane opens" on, so an isolated instance starts the server by itself, on
  the stored port and `127.0.0.1` only (checked 2026-12-04: `/health` and `/status` answer 200 without a token;
  `/execute` without a token answers 401 `AUTH_MISSING_TOKEN`; the probe scripts, `tests/daz/server_probe.dsa` and
  `server_check.py`, were deleted in plan item 13.2).
- Script access: `MainWindow.getPaneMgr().findPane("DzScriptServerPane")` has `isRunning()`, `startServer()`,
  `stopServer()`, `getPort()`, `setPort()` (never call `setPort`, see `live-testing.md` "Daz: side effects on the real profile"). Its log goes only to the pane's text
  box, not to Daz's `log.txt`.
- Port conflicts: every instance uses the one stored port. On Windows the server binds exclusively, so a second Daz
  that tries the same port does not serve (the pane logs "Failed to bind"). `daz-run` runs only while no other
  Daz is open, so a test never takes the port from the user's Daz; if the user starts Daz during a test run, its
  server fails to bind (plugin source; not tried) and starts only when they press Start Server after the test.
- `/execute` takes `{"script": ...}` or `{"scriptFile": ...}` with `args`, answers HTTP 200 even when the script fails
  (check `success`), and returns 503 when Daz's main thread is busy for 10 s or more; long jobs go through
  `/execute/async` (from the plugin's README, not tested here). Authenticated calls need the user's token; tests do
  not read the token file. Plan item 7 does not use the server (user's decision, 2026-12-05).

## `history.md`“已知局限”里过时的两条

第一条：第 131 项之后，存进内容库的衣服可以撤销。第二条：2026-12-30 起有公开的远端，Actions 关着，CI 仍然没有跑过。

- 载入衣服不能撤销，撤销后贴合的衣服留在场景里（用户接受）：`archive/ferry-8.md`、`archive/mcp-5.md`（5b）
- Linux 的 `.abi3.so` 没在本机编过，CI 一次也没跑过（没有 Git remote）；Smart App Control 开着时没测：`archive/ferry-29.md`、`archive/ferry-28.md`
