# DazBlenderMCP protocol

How the MCP server (`src/dbmcp/server.py`) talks to MCP clients over stdio, and to Daz Studio and Blender through a
local mailbox folder. Format `dazblender-mcp-mailbox`, version `0.1`. Python reference: `src/dbmcp/mailbox.py` (both
ends) and `src/dbmcp/records.py` (the tables below; `tests/test_spec_sync.py` keeps them equal).

Rules are numbered (`M` for the mailbox, `S` for the MCP server, `D` for the DAZ Studio side, `B` for the Blender
side); every rule is covered by a test that names it, in `tests/test_*.py` or in a live check under `tests/daz/` or
`tests/blender/` (`tests/test_spec_sync.py` checks that too).

## Relation to DazBlenderBridge

DazBlenderBridge's `format/SPEC.md` "Mailbox" (format `dazblender-mailbox` 0.2, one-click send) uses the same rules
for writing (M2, except the retries), presence (M6), claiming and withdrawing through an exclusively created
`<id>.claim` marker (M7, M9), and the same time format. Everything else differs: its own folder (two Daz plugins must
not claim from one inbox), one inbox per listening program instead of one per application, tool calls instead of
package imports, deadlines, busy and result files. A rename or a delete does not decide ownership on Windows
(measured 2026-12-05, Python 3.15.2 and 3.13.13, NTFS, two threads, 2000 files: both of two renames of one file
succeeded for 940 to 1250 files, a rename and a delete both succeeded for 23 to 33); DazBlenderBridge's mailbox 0.1
claimed that way and moved to the marker in 0.2 (its commit `2b8f8dc`). A change to a shared rule is made in both
specifications by hand (human decision, 2026-12-05); DazBlenderBridge names such changes in its commit messages.

## Mailbox

```
<mailbox>/
  presence/<app>-<pid>.json          Presence of a listening program; <app> is daz or blender
  inbox/<app>-<pid>/<id>.json        Request for that program
  inbox/<app>-<pid>/<id>.claim       Empty marker: whoever created it owns the request (M7)
  replies/<id>.json                  Reply to request <id>
  results/<id>/<file>                Files the reply's image blocks name
```

- **M1 Folder.** `$DBMCP_MAILBOX` when set (every program, tests too), else `<home>/.dazblendermcp/mailbox` (Windows:
  `%USERPROFILE%\.dazblendermcp\mailbox`; Qt `QDir::homePath()`, Python `os.path.expanduser("~")`). Not under the
  system temp folder or AppData: packaged (MSIX) clients such as the Claude and Codex desktop apps may redirect what
  the servers they start write there, and Daz Studio and Blender would not see it.
- **M2 Writing.** A message is written as `<name>.tmp` and renamed over `<name>`; readers take only names ending in
  `.json`. On Windows a rename or read that fails with a sharing violation (a virus scanner or the other end holding
  the file) is retried for about 0.8 s.
- **M3 Versions.** Every message has `format` `dazblender-mcp-mailbox` and `format_version` `"MAJOR.MINOR"`. While
  MAJOR is 0 a reader reads only its own MAJOR.MINOR; from 1 on, any message with its MAJOR. Readers ignore fields
  they do not know; writers write only the fields below.
- **M4 Layout.** As in the tree above. Each listening program has its own inbox, named like its presence file, so a
  request reaches exactly the program the server chose.
- **M5 Names.** A request id is 1 to 100 letters, digits, `_`, `.` or `-`, and not `.` or `..`. A result file name is
  1 to 100 of the same characters and does not start with `.`: it is a plain name inside `results/<id>/`.
- **M6 Presence.** A program writes `presence/<app>-<pid>.json` when it starts listening, rewrites it at least every
  5 s (`updated`) and whenever `busy` changes, and removes it (and its empty inbox) when it stops. A presence not
  updated for 20 s is stale: the program ended without removing it. Readers ignore stale presences, and presences whose
  file name does not match their `pid` and `program.app`, and may remove stale ones.
- **M7 Claiming.** Ownership of request `<id>` is decided by creating the empty marker `<id>.claim` next to it with
  exclusive creation (`O_CREAT | O_EXCL`, `CreateFile` `CREATE_NEW`, Qt `QIODevice::NewOnly`): exactly one creation
  succeeds. A receiver that created the marker but finds `<id>.json` gone removes the marker and skips it (the sender
  withdrew it). Otherwise it runs the request, writes the reply, then removes `<id>.json` and then the marker.
  Receivers skip requests that have a marker and handle the others oldest first (file time, then name). A rename or a
  delete does not decide ownership: on Windows two of them on one file can both succeed (see the section above).
- **M8 Sending.** The server sends only to a program with a fresh presence, into that program's inbox. `deadline` is
  `created` plus the tool's timeout (55 s unless the tool says otherwise: Codex gives a call 60 s).
- **M9 Withdrawing.** A sender that stops waiting withdraws the request by creating its marker as in M7; when that
  succeeds it removes `<id>.json`, then the marker, and the request never runs. When the marker already exists the
  receiver owns the request, and its reply may still come. A request counts as claimed while its marker exists or
  once `<id>.json` is gone. The server withdraws a request nobody claimed within 10 s, when the call is cancelled, and
  when the receiver's presence goes away (checked every second).
- **M10 Deadline.** A receiver drops a claimed request whose `deadline` has passed, without running it or replying.
  The server stops waiting for a claimed request at its deadline and reports a timeout; a reply that comes later is
  left for M14.
- **M11 Replies.** `replies/<id>.json` answers request `<id>` (same `id`). `ok` is true exactly when `error` is null.
  The receiver writes the reply before removing the request and its marker. An unreadable request, or one whose `id` does not
  match its file name, gets an `internal` error.
- **M12 Content.** A reply's `content` is a list of blocks. A `text` block has `text` and no `file`. An `image` block
  has `file` and `mime_type` and no `text`; the file lies in `results/<id>/`. The server reads only files that resolve
  (symbolic links followed) to a plain file in that folder, at most 20 MB each, turns them into MCP image blocks and
  then removes the folder.
- **M13 Busy.** A program that cannot run tools now (a modal dialog, a render, a scene loading) sets `busy` and claims
  nothing; requests wait in its inbox until M9 withdraws them. The server does not send to a busy program and says so.
  A tool that leaves the program busy (it started a render) has the program rewrite its presence before the reply,
  so the client's next call is told "busy" at once instead of waiting for M9.
- **M14 Sweeping.** The server removes replies, results folders, `.tmp` files, and requests and markers in inboxes
  older than one hour (left behind by timeouts, cancellations or crashes; every deadline is shorter), at most once a
  minute, before sending.
- **M15 Tools.** `tool` names one of the receiver's own tools (its presence lists them); `arguments` are that tool's
  arguments, already checked by the server against the tool's input schema. A tool the receiver does not have gets
  `unknown_tool`; a tool's expected failure its own code (`invalid_arguments`, `disabled`, `busy`, `failed`); an
  unexpected exception `failed` with the exception's text. The exception never reaches the host program.
- **M16 Trust.** The folder is the user's own: whatever can write there already runs as the user. A request carries
  no code; a receiver runs only its own tools. Running raw DAZ Script or Python is a tool of its own, off until the user
  turns it on in Daz Studio or Blender (plan items 2 and 3).

## MCP server

One program, started once per client and app: `python -I src/dbmcp_server.py --app daz|blender [--mailbox <folder>]`.

- **S1 stdio.** One JSON-RPC message per line, UTF-8, LF, no newline inside a message. Standard output carries MCP
  messages only: the server moves file descriptor 1 and `sys.stdout` to standard error before it serves, so a stray
  print cannot corrupt the stream; logs go to standard error. When standard input closes the server cancels calls in
  flight (M9) and exits within about 0.2 s (Claude Code on Windows ends the process 300 ms after closing it).
- **S2 Revisions.** Revision 2026-07-28 and, through `initialize`, 2025-11-25, 2025-06-18 and 2025-03-26. Each
  request is judged alone: `initialize` and requests without `io.modelcontextprotocol/protocolVersion` in `_meta`
  follow the older rules, requests with it follow 2026-07-28. Nothing latches: a client may probe with
  `server/discover` and then fall back to `initialize` on the same process.
- **S3 initialize.** Answers the requested version when it is one of the three older ones, else 2025-11-25; gives
  `capabilities.tools.listChanged` false, `serverInfo` and `instructions`. `notifications/initialized` needs nothing.
- **S4 server/discover.** Answers `supportedVersions` `["2026-07-28"]`, the same capabilities and instructions,
  `_meta["io.modelcontextprotocol/serverInfo"]`, `ttlMs` 3600000 and `cacheScope` `private`.
- **S5 2026-07-28 requests.** `server/discover` without a protocol version, or any 2026-07-28 request without
  `io.modelcontextprotocol/clientCapabilities`, gets -32602. A protocol version other than 2026-07-28 gets -32022 with
  `data` `{supported, requested}`.
- **S6 resultType.** Every 2026-07-28 result has `resultType` `complete`; results of older-revision requests have none.
- **S7 ping.** Answered with `{}` for older-revision requests; a 2026-07-28 `ping` gets -32601 (removed there).
- **S8 Malformed input.** A JSON array (batch) gets -32600, a line that is not JSON -32700, a message that is not
  JSON-RPC 2.0 -32600, an unknown method -32601, all with `id` null where the request's id cannot be used. Responses
  sent to the server are ignored. A failure inside one request answers -32603 and the server keeps serving.
- **S9 tools/list.** The server's tools in a fixed order, without pagination (a cursor gets -32602). 2026-07-28 results
  add `ttlMs` and `cacheScope` as in S4; 2025-03-26 clients get no `title`. Each tool has an input schema with
  `additionalProperties` false and annotations. Tools that run raw scripts (`run_daz_script`, D5;
  `run_blender_python`, B5) are marked not read-only, destructive and not idempotent, so clients ask the user before
  each call; all other tools are read-only.
- **S10 tools/call.** An unknown tool gets -32602. Arguments that do not match the tool's schema give an `isError`
  result that names every problem. Tools of the server itself (`list_instances`, `use_instance`) answer at once; app
  tools run on a worker thread through the mailbox, so the server keeps reading requests and cancellations.
- **S11 Instances.** App tools go to the program chosen with `use_instance`; without a choice, to the only fresh
  presence. No presence, several presences without a choice, a chosen program that went away, a busy program (M13), or
  a program whose presence does not list the tool each give an `isError` result saying what to do.
- **S12 Cancellation.** `notifications/cancelled` for a call in flight withdraws its request when unclaimed (M9) and
  suppresses the call's response.
- **S13 Results.** A reply's text blocks pass through, cut at 40,000 characters in all with a note saying so (Claude
  Code warns above about 10,000 tokens); image blocks become MCP image blocks with base64 data (M12). A reply with
  `ok` false, a timeout, an unclaimed or abandoned request give an `isError` result.
- **S14 Language.** Tool names, descriptions and `instructions` are English. Messages in results, which users read,
  are Simplified Chinese.

## DAZ Studio side

The plugin `dsp_DazBlenderMCP.dll` (`daz/plugin`, Daz Studio 6.26 and later) is the listener (M4 to M15) in every Daz
Studio that loads it. Its tools are DAZ Script (`daz/plugin/scripts/dbmcp_tools.dsa`, built into the DLL); the
plugin runs that script once per request with the request as its argument and reads the result from a file the script
writes (DAZ Script in 6.26 cannot hand a value back to C++). Rules D1 and D2 are checked live
(`tests/daz/accept_item2.py`); D3 to D5 also by `tests/test_daz_tools.py` against stand-ins for Daz Studio's objects.

- **D1 Environment.** `DBMCP_MAILBOX` moves the mailbox (M1). `DBMCP_LISTEN=0` keeps the plugin from listening at
  all: no presence, no claims, nothing written into the mailbox. `DBMCP_SCRIPTS=<folder>` runs
  `<folder>/dbmcp_tools.dsa` instead of the built-in copy (live tests of the repository's script). Test instances of
  the sibling repositories set `DBMCP_LISTEN=0` and `DBMCP_MAILBOX` to a scratch folder; this repository's own set only
  `DBMCP_MAILBOX`.
- **D2 Threads.** Every 100 ms on Daz Studio's main thread the plugin claims at most one request and runs it there.
  It is busy (M13), claims nothing and says so in its presence while one of its tools runs (a render or a dialog
  inside a tool runs a nested event loop: a second script must not start), while a modal dialog, a popup, the busy
  cursor or a progress bar shows, while a render runs, and while a scene loads or clears. A thread of its own writes
  the presence (M6: on start, when `busy` changes, at least every 5 s), so a tool that keeps the main thread longer
  than a presence lives (loading a big scene, a render) does not look like a program that ended; a main thread that
  hangs for good shows as requests nobody claims (M9). After a tool and before its reply, the plugin waits (at most
  1 s) until its presence shows whether it is still busy, so a client's next call right after a reply is not refused
  as busy because of the call before. When Daz Studio closes the plugin removes its presence and its
  empty inbox. Errors and exceptions become replies (M15) or log lines, never a crash of Daz Studio.
- **D3 Reading the scene.** `get_scene_summary` lists the scene's nodes in tree order (roots in scene order, then
  children), leaves out editor nodes, counts bones without listing them, and tells a light from a camera before a
  camera from a node (a light is a camera in Daz Studio). `get_node_details` resolves `node` in this order:
  `#<element id>`, the exact path of names (`getName()` from the root, joined by `/`), `<ancestor>/.../<name>`, a name,
  a label; more than one match gives `invalid_arguments` listing up to 10 of them as path and id. Results give names
  next to labels: labels may be translated (AGENTS.md), names are what tools take back. Text from the scene is cut at
  200 characters (asset and map paths at 500). "Changed" properties are those whose own value (without what other
  properties add) differs from the default.
- **D4 Viewport.** `capture_viewport` takes the active 3D viewport's picture (device pixels), scales it down so its
  longer side is at most `max_size` (default 1024; 256 to 1568: larger costs tokens and clients scale it down anyway),
  saves it as JPEG quality 85 (default) or PNG into `results/<id>/` and returns an image block, then a text block with
  sizes, camera and draw style. A capture that is null or all black (25 sampled pixels at most 8 in every channel)
  gives `failed` instead of a black picture.
- **D5 Raw DAZ Script.** `run_daz_script` is off at every start of Daz Studio. The user turns it on for the session
  with the checkable menu item Connect > DazBlenderMCP > Allow AI Scripts (This Session); the setting lives in memory
  only, and the item cannot turn on before the plugin has started. While off, the plugin answers `disabled` without
  running anything, and the server tells the user that only they can turn it on. When on, the code runs with a
  `print` that collects its output, inside one undo step named `DazBlenderMCP script` (kept when the code fails, so
  the user can undo what it did). The result is the value of the code's last expression, as JSON when it converts,
  else its text, and what it printed, each cut at 20,000 characters; plain objects and arrays stay data, other Daz
  Studio objects become `{class, name, label, id}` (every object has `className()` in DAZ Script 6.25 and later: a
  plain one answers `Object`). An exception gives `failed` with its message, line and what was printed before it.
  The client's own per-call approval still applies (S9).

## Blender side

The extension `dazblender_mcp` (`blender/dazblender_mcp`, Blender 5.2 and later; `tools/build_blender_ext.py` copies
`records`, `mailbox` and `pyrun` from `src/dbmcp` into it) is the listener (M4 to M15) in every Blender that has it
enabled. Its tools are Python on Blender's main thread. B1, B2 and B4 are checked live (`tests/blender/`); B3 and B5
live too, and B5 also by `tests/test_pyrun.py`.

- **B1 Listening.** An interactive Blender listens while the extension is enabled and its preference "Listen for AI
  Assistants" is on (the default); `DBMCP_MAILBOX` moves the mailbox (M1). Background Blender (`blender -b`) never
  listens by itself, since timers do not run there: `blender -b [file.blend] --command dbmcp [--max-seconds N]
  [--allow-python]` listens in a blocking loop until N seconds pass or the process is interrupted. When Blender quits
  (`exit_pre`) or the extension is disabled or stops listening, it removes its presence and its empty inbox.
- **B2 Main thread.** A persistent timer (it survives opening another file) every 0.1 s on Blender's main thread
  claims at most one request and runs it there, inside a context override of the largest 3D viewport (else the first
  window) so that context members and operators work as in the UI. Blender is busy (M13) while a render or bake job
  runs or a modal operator (a transform, a file browser) runs in any window. The operators that only watch a render or
  bake job do not count: they end at the next input event after their job, so a finished render with no mouse moving
  would otherwise look busy for good (measured 2026-12-05). There is no thread of its own (Blender's
  API is for its main thread only): while a tool runs nothing refreshes the presence, so a call longer than 20 s
  looks like a Blender that ended (M6), and `run_blender_python` asks for short calls. An error in the timer becomes a
  status line, never an exception that would unregister the timer.
- **B3 Reading the scene.** `get_scene_summary` lists the current scene's objects in tree order (roots in scene
  order, then each one's children). `get_object_details` finds `object` by exact name, then by a unique
  case-insensitive match; none or several give `invalid_arguments` listing up to 10 candidates. Names are given whole
  (Blender keeps them under 256 bytes) because tools take them back; other text from the file (custom properties,
  text bodies) is cut at 200 characters, paths at 500, and lists at `max_items` with their total. Transforms are as
  Blender stores them (`rotation_euler` in radians, per `rotation_mode`), rounded to 4 decimals.
- **B4 Viewport.** `capture_viewport` takes the largest 3D viewport of Blender's windows with
  `screen.screenshot_area` (as drawn, header and sidebars included), scales it down so its longer side is at most
  `max_size` (as D4), saves it as JPEG quality 85 or PNG with `imbuf` (no data-block is made), and returns an image
  block, then a text block with sizes, view (`PERSP`, `ORTHO`, `CAMERA`), camera and shading. An all-black capture (25
  sampled pixels at most 8 in every channel) gives `failed`, and so does background mode, which has no viewport.
- **B5 Raw Python.** `run_blender_python` is off at every start of Blender. The user turns it on for the session with
  3D View sidebar > MCP > Allow AI Python (This Session), or with `--allow-python` on the `--command dbmcp` line; the
  setting lives in memory only. While off, it answers `disabled` without running anything (the server's message as
  in D5). When on, the code runs in a fresh namespace holding `bpy`, `C` (`bpy.context`) and `D` (`bpy.data`), inside
  the context override of B2, with what it writes to `sys.stdout` collected. The result is the value of its last
  expression (as JSON when it converts, Blender data-blocks as `{type, name}`, vectors and matrices as lists, else its
  text) and what it printed, each cut at 20,000 characters. Afterwards, failed or not, one undo step named
  `DazBlenderMCP script` holds what it did. Any exception, `SystemExit` included, gives `failed` with its message, line
  and what was printed before it; it never reaches Blender. The client's own per-call approval still applies (S9).

## Records

Types: `string`, `integer`, `number`, `boolean`, `time` (UTC, ISO 8601 with `Z`: `2026-12-05T13:15:30.592Z`), `id`
(M5), `object` (any JSON object), `array<T>`, `T|null`. A record name as a type means a JSON object of that record.

### Program

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `app` | string | yes | `DAZ Studio`, `Blender`, `DazBlenderMCP` | The program. |
| `app_version` | string | yes | | Its version, e.g. `6.26.2026.30901` or `5.3.0`. |
| `plugin_version` | string | yes | | Version of the DazBlenderMCP part inside it. |

### Presence

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `dazblender-mcp-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `program` | Program | yes | | The listening program. |
| `pid` | integer | yes | | Its process id (positive); also in the file name. |
| `started` | time | yes | | When it started listening. |
| `updated` | time | yes | | When it last wrote this file (M6). |
| `busy` | boolean | yes | | M13. |
| `tools` | array<string> | yes | | The tools it runs (M15). |

### Request

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `dazblender-mcp-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `id` | id | yes | | Also the file name. |
| `created` | time | yes | | When the server wrote it. |
| `deadline` | time | yes | | M10. |
| `sender` | Program | yes | | The server (`app` `DazBlenderMCP`). |
| `sender_pid` | integer | yes | | The server's process id. |
| `tool` | string | yes | | M15. |
| `arguments` | object | yes | | M15. |

### Reply

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `dazblender-mcp-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `id` | id | yes | | The request's id. |
| `created` | time | yes | | When the receiver wrote it. |
| `program` | Program | yes | | The receiver. |
| `pid` | integer | yes | | The receiver's process id. |
| `ok` | boolean | yes | | M11. |
| `content` | array<Content> | yes | | M12; may be empty. |
| `error` | Error\|null | yes | | M11. |
| `seconds` | number | yes | | Time from claim to reply. |

### Content

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `type` | string | yes | `text`, `image` | M12. |
| `text` | string | no | | The text of a `text` block. |
| `file` | string | no | | An `image` block's file in `results/<id>/` (M5). |
| `mime_type` | string | no | `image/png`, `image/jpeg` | An `image` block's type. |

### Error

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `code` | string | yes | `unknown_tool`, `invalid_arguments`, `disabled`, `busy`, `failed`, `internal` | M11, M15. |
| `message` | string | yes | | For the user (the server passes it on). |
