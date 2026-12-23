# AGENTS.md

Rules for coding agents in the DazBlender repository: two projects that share this machine's Daz Studio 6 and
Blender 5.x, one repository since 2026-12-18 with both histories kept (plan item 55, `docs/ai/agents/history.md`):

- `mcp\`: DazBlenderMCP, an MCP server that lets AI assistants operate Daz Studio and Blender.
- `bridge\`: DazBlenderBridge (public name Ferry), two plugins that move content between Daz Studio and Blender.

Each subdirectory's `AGENTS.md` (its safety rules, commands, conventions and decisions) applies, with this file, to
everything under it; where it says "this repository" or "the repository root" it means that subdirectory. Work and
run commands inside one subdirectory. Since plan item 56 both are one Cargo workspace at the root: `Cargo.toml` (all
10 crates), one `Cargo.lock`, `.cargo\config.toml` (build folder `target\`, `-j 4`, 4 test threads); each
subdirectory's `.cargo\config.toml` has only its `cargo xtask` alias (packages `mcp-xtask`, `bridge-xtask`). Name
your side's packages with `-p`, never `--workspace`: it also builds the other side's and unifies their dependency
features into yours. mcp's release builds use `--profile mcp-release` (into `target\mcp-release`), Ferry's `release`.

## Two sessions, one repository

- Usually one session works in `mcp\` and one in `bridge\`, on `main`. Commit with
  `git commit -F <message file> -- <paths>`: only those paths go in, not what the other session staged. It takes each
  path's whole working-tree file, unstaged changes included; to commit part of a file, stage those hunks with
  `git apply --cached` and commit without paths.
- Never run `git stash`, `git reset --hard`, `git checkout -- .`, `git clean`, a branch switch or anything else that
  changes the other side's working tree or index. `git status -- .` shows your own side only.
- A change both sides need in one commit may edit the other subdirectory directly: tell that side's session before
  starting (user decision 2026-12-17, answer AK). Any other change the other side needs goes to its session as text.
- Heavy work (Daz Studio or Blender runs, native builds) runs one group at a time across both sides, never in
  subagents: tell the other session before starting. Isolated Daz instances: `Mc*` are mcp's, `Bx*` bridge's, `Zh*`
  DAZ汉化's; remove only your own side's.

## History from before the merge

- A commit from before 2026-12-18 has one side's files at its root; its id is unchanged and resolves here. The move
  commits are `03cf7a5` (mcp) and `b5167a7` (bridge), the merge `32a4a8b`.
- A file's history across the merge: `git log --follow -- mcp/<path>` (or `bridge/...`); `git blame` follows it too.
  A path-limited `git log -- <path>` at the root mixes both sides' old commits for a root-level path such as
  `Cargo.toml`: give the commit, `git log <old commit> -- <path>`.
- `<rev>:<path>` is relative to the tree root. Inside a subdirectory, `git archive <rev> <paths>` takes paths relative
  to it, so for a commit from before the merge it exits 128: run it from the root (`git -C .. archive <old commit>
  <old paths>`), and give a later commit as `<commit>:mcp` or `<commit>:bridge`.
- Checking out an old commit gives the old layout without the other side: look at an old version with
  `git worktree add <temp folder outside the repository> <commit>`, then `git worktree remove` it.
- The pre-merge backups (`..\DazBlender-premerge\`: the old `.git` folders, bundles and merge scripts) went to the
  Recycle Bin on 2026-12-18; nothing in them was unique. mcp's `29c0a32`, `476af2a` and `a966f35` were never on its
  main: `29c0a32` (an id from before the 2026-12-08 rewrite) has the tree of `7af401c`; `476af2a` and `a966f35` (the
  dropped `release-0.2` branch) are in `%USERPROFILE%\Documents\DazBlenderMCP 备份\20261211\release-0.2.bundle`.

## Shared conventions

- Language: text for users is Simplified Chinese (READMEs, `docs/`, the plans). Code, comments, commit messages and
  the AGENTS.md files are English.
- Commit messages: English, imperative subject; the body lists the changes, the tests and any live check, and names
  the plan item (`DazBlenderMCP plan item N`, `Ferry plan item N`, or this root's `plan item N`).
- Line endings: LF everywhere, CRLF for `*.ps1` and `*.cmd` (`.gitattributes` here and in each subdirectory).
- There is no Git remote. Creating the GitHub repository, pushing, tagging and publishing each need the user's
  explicit approval, and pushes happen only on push days (global rules). No release work until the user asks for a
  release (both sides, 2026-12-16).
- `..\DAZ汉化` (the Chinese translation of Daz Studio, `..\..\DAZ汉化` from a subdirectory) is a repository of its
  own: a change it needs goes to its session as text.

## Human decisions

- 2026-12-17 (plan items 55-58, answers AI-AL): DazBlenderMCP and DazBlenderBridge become one repository,
  `DazBlender`, with `mcp\` and `bridge\` side by side; both histories are kept unrewritten. One plan here for the
  merge and the items that span both sides; each side keeps its own plan. This replaces both sides' 2026-12-04/05
  decisions on separate repositories next to each other.
- 2026-12-18: commits carry the global git name (no local `user.name`); sessions keep starting in
  `C:\Users\16097\Desktop\DAZ`.
- 2026-12-18 (root plan items 66-74, answers AQ and AR): the end point is one product. That means one name, one
  package and installer, one Daz plugin and scripts folder, one Blender extension, one mailbox and spec, one xtask
  and driver set, and one plan and rule set, laid out by function. Until an item lands, the layout above and each
  side's decisions stand; an item that changes a decision asks the user when it starts. Don't add new two-copy
  code or tooling meanwhile. After Ferry items 32, 35.0 and 29.4, the sessions split work by plan item, not by
  subdirectory.

## Read on demand

| File | Read when |
|---|---|
| `docs/ai/agents/plan.md` (here, at the root) | Before starting any work: its two tables list what is left to do and every candidate, for both sides; then the cross-side items (66-74). |
| `docs/ai/agents/history.md` (here, at the root) | How the merge (items 55-57) was done or measured, and the user's answers to AI-AR (Chinese). |
| `mcp/AGENTS.md`, then `mcp/docs/ai/agents/plan.md` | Before working in `mcp\`. |
| `bridge/AGENTS.md`, then `bridge/docs/ai/agents/plan.md` | Before working in `bridge\`. |
