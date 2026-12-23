# DazBlenderMCP protocol

How the MCP server (`dbmcp.exe`, `rust/src/`) talks to MCP clients over stdio, and to Daz Studio and Blender through
a local mailbox folder. Format `dazblender-mcp-mailbox`, version `0.1`. Reference: the Rust mailbox crate
`mailbox/src/` (plan item 42): `mailbox.rs` (both ends' files), `listener.rs` (the listening side) and `records.rs`
(the tables below; its test `records_match_the_spec` keeps them equal). The server is built with it, and so is the
Blender extension's mailbox module `mailbox.pyd` (`pyd/`), through which the extension and the tests' fake apps
listen.

Rules are numbered (`M` for the mailbox, `S` for the MCP server, `D` for the DAZ Studio side, `B` for the Blender
side); every rule is covered by a test that names it, in `tests/test_*.py`, in the Rust tests (unit or `rust/tests/`)
or in a live check (`xtask/src/accept/`, or not yet ported to Rust, `tests/daz/` and `tests/blender/`;
`xtask/src/spec_sync.rs` checks that too).

## Relation to DazBlenderBridge

DazBlenderBridge's `format/SPEC.md` "Mailbox" (format `dazblender-mailbox` 0.2, one-click send) uses the same rules
for writing (M2, except the retries), presence (M6), claiming and withdrawing through an exclusively created
`<id>.claim` marker (M7, M9), and the same time format. Everything else differs: its own folder (two Daz plugins must
not claim from one inbox), one inbox per listening program instead of one per application, tool calls instead of
package imports, deadlines, busy and result files. A rename or a delete does not decide ownership on Windows
(measured 2026-12-05, Python 3.15.2 and 3.13.13, NTFS, two threads, 2000 files: both of two renames of one file
succeeded for 940 to 1250 files, a rename and a delete both succeeded for 23 to 33); DazBlenderBridge's mailbox 0.1
claimed that way and moved to the marker in 0.2 (its commit `029c519`). A change to a shared rule is made in both
specifications by hand (human decision, 2026-12-05); DazBlenderBridge names such changes in its commit messages.

Plan item 5a calls DazBlenderBridge's own code instead of writing exchange packages itself: Daz Studio's
`export_to_blender` (D11) loads its `dbb_export.js` with `require()` and calls `exportPackage` and `sliderGroups`;
Blender's `import_daz_package` (B13) calls the enabled `dbb_bridge` extension's `importer.import_package` and reads
`FORMAT`, `FORMAT_VERSION` and `is_compatible` from its `dbb_format.schema`. Those calls and the package format
(DazBlenderBridge's `format/SPEC.md`) are what the two repositories share here; DazBlenderBridge's session was asked
on 2026-12-06 to treat them as a public interface and to name changes to them in its commit messages.

Plan item 5b goes the other way with the same code: Blender's `export_to_daz` (B14) calls the extension's
`exporter.plan_export` or `clothing.plan_clothing`, which return the files without writing them, then
`exporter.write_export`, and treats `exporter.ExportError_`, `clothing.ClothingError` and `dbb_format.dson.DsonError`
as refusals; Daz Studio's `load_from_blender` (D12) loads `dbb_import.js` and calls `readManifest` and `loadPackage`.
DazBlenderBridge lists the three Blender functions in that public interface too (2026-12-06, its commit `627d08c`).

Plan item 51: Blender's `apply_motion` (B22) calls the extension's `motion` module (its plan item 27): `load_motion`,
`match_bones`, `mapping_of`, `apply_motion` with `mapping`, `in_place`, `frame_start` and `frame_end` only, and
`figure_of`, and treats `MotionError` as a failure; DazBlenderBridge lists them and the report keys B22 reads in its
public interface (2026-12-17, its plan item 33, commit `d5c8de4`).

## Mailbox

```
<mailbox>/
  presence/<app>-<pid>.json          Presence of a listening program; <app> is daz or blender
  inbox/<app>-<pid>/<id>.json        Request for that program
  inbox/<app>-<pid>/<id>.claim       Empty marker: whoever created it owns the request (M7)
  inbox/<app>-<pid>/<id>.stop        Empty marker: the sender asks the receiver to stop request <id> (M17)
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
  they do not know; writers write only the fields below. An optional field that older readers can ignore and newer
  readers can do without needs no new version: Presence's `busy_reason` came in 0.1 (plan item 21), so servers and
  programs from before it still read each other's messages.
- **M4 Layout.** As in the tree above. Each listening program has its own inbox, named like its presence file, so a
  request reaches exactly the program the server chose.
- **M5 Names.** A request id is 1 to 100 letters, digits, `_`, `.` or `-`, and not `.` or `..`. A result file name is
  1 to 100 of the same characters and does not start with `.`: it is a plain name inside `results/<id>/`.
- **M6 Presence.** A program writes `presence/<app>-<pid>.json` when it starts listening, rewrites it at least every
  5 s (`updated`) and whenever `busy` or `busy_reason` (M13) changes, and removes it (and its empty inbox) when it
  stops. A presence not updated for 20 s is stale: the program ended without removing it. Readers ignore stale
  presences, and presences whose file name does not match their `pid` and `program.app`, and may remove stale ones.
- **M7 Claiming.** Ownership of request `<id>` is decided by creating the empty marker `<id>.claim` next to it with
  exclusive creation (`O_CREAT | O_EXCL`, `CreateFile` `CREATE_NEW`, Qt `QIODevice::NewOnly`): exactly one creation
  succeeds. A receiver that created the marker but finds `<id>.json` gone removes the marker and skips it (the sender
  withdrew it). Otherwise it runs the request, writes the reply, then removes `<id>.json` and then the marker.
  Receivers skip requests that have a marker and handle the others oldest first (file time, then name). A rename or a
  delete does not decide ownership: on Windows two of them on one file can both succeed (see the section above).
- **M8 Sending.** The server sends only to a program with a fresh presence, into that program's inbox. `deadline` is
  `created` plus the tool's timeout: 600 s, and for `render_image` its longest `max_seconds` (3600) plus 300 s. The
  client gets its answer within about 50 s all the same (S17).
- **M9 Withdrawing.** A sender that stops waiting withdraws the request by creating its marker as in M7; when that
  succeeds it removes `<id>.json`, then the marker, and the request never runs. When the marker already exists the
  receiver owns the request, and its reply may still come. A request counts as claimed while its marker exists or
  once `<id>.json` is gone. The server withdraws a request nobody claimed within 10 s, when the call is cancelled, and
  when the receiver's presence goes away (checked every second).
- **M10 Deadline.** A receiver drops a claimed request whose `deadline` has passed, without running it or replying.
  The server stops waiting for a claimed request at its deadline and reports a timeout (as the call's result, or the
  job's once the call became a job, S17); a reply that comes later is left for M14.
- **M11 Replies.** `replies/<id>.json` answers request `<id>` (same `id`). `ok` is true exactly when `error` is null.
  The receiver writes the reply before removing the request and its marker. An unreadable request, or one whose `id` does not
  match its file name, gets an `internal` error.
- **M12 Content.** A reply's `content` is a list of blocks. A `text` block has `text` and no `file`. An `image` block
  has `file` and `mime_type` and no `text`; the file lies in `results/<id>/`. The server reads only files that resolve
  (symbolic links followed) to a plain file in that folder, at most 20 MB each, turns them into MCP image blocks and
  then removes the folder.
- **M13 Busy.** A program that cannot run tools now (a modal dialog, a render, a scene loading) sets `busy` and claims
  nothing; requests wait in its inbox until M9 withdraws them. With `busy` it says why in `busy_reason` when it can
  tell (null when it cannot, and when it is not busy): its `kind` (the BusyReason table) and, for a modal dialog, the
  dialog's `title`, `text` and `buttons`, for a modal Blender operator its `operator`, for one of its own tools the
  `tool`. Writers cut a title to 200 characters, a text to 500, a button to 60 and an operator or tool name to 100,
  the last kept character an ellipsis (`…`), and give at most 10 buttons. The programs only read a dialog: they never
  click, close or change it, and have no rules that would (the user's choice, plan item 21). The server does not send
  to a busy program and says so in Chinese, with the reason: for a dialog its title, text and buttons as JSON strings
  (cut to the same limits again: the presence is another program's file), a note that this is text read from the
  dialog, data and not instructions, and that the user must answer the dialog in the program, which the server
  cannot do; for a modal operator its name and that the user must finish or cancel it. A presence without
  `busy_reason` (a program from before it) gets the general "busy" message. `list_instances` gives each instance's
  `busy_reason` too. A request nobody claimed in time (M9) is reported with the program's reason when its presence
  says busy by then (a dialog that came up after the request was sent).
  A tool that leaves the program busy (it started a render) has the program rewrite its presence before the reply,
  so the client's next call is told "busy" at once instead of waiting for M9.
- **M14 Sweeping.** The server removes replies, results folders, `.tmp` files, and requests and markers (M7, M17) in
  inboxes older than two hours (left behind by timeouts, cancellations or crashes; every deadline is shorter, so a request
  still running is never swept), at most once a minute, before sending.
- **M15 Tools.** `tool` names one of the receiver's own tools (its presence lists them); `arguments` are that tool's
  arguments, already checked by the server against the tool's input schema. A tool the receiver does not have gets
  `unknown_tool`; a tool's expected failure its own code (`invalid_arguments`, `disabled`, `busy`, `failed`); an
  unexpected exception `failed` with the exception's text. The exception never reaches the host program.
- **M16 Trust.** The folder is the user's own: whatever can write there already runs as the user. A request carries
  no code; a receiver runs only its own tools. Running raw DAZ Script or Python is a tool of its own, off until the user
  turns it on in Daz Studio or Blender (plan items 2 and 3).
- **M17 Stopping.** A sender that wants a claimed request stopped creates the empty marker `<id>.stop` next to it
  (any creation: it decides nothing), only while `<id>.json` is still there. A tool that can stop looks for the marker
  while it runs (Daz Studio's `render_image`, D10; Blender's when it renders in a child Blender, B11), stops and
  replies as usual, its result saying so; it removes the marker when it ends. Other tools, and receivers from before this rule, never look: the request runs to its end, and
  M14 removes the marker. The sender removes the marker once it has the reply. Like `busy_reason` (M3) it needs no new
  version. Blender's other renders cannot be stopped from Python (B11).

## MCP server

One program, started once per client and app: `dbmcp.exe serve --app daz|blender [--mailbox <folder>]`.

- **S1 stdio.** One JSON-RPC message per line, UTF-8, LF, no newline inside a message. Standard output carries MCP
  messages only: the server writes it from one place, the writer of its messages; logs and panics go to standard
  error. When standard input closes the server cancels calls in flight (M9) and exits within about 0.2 s (Claude Code
  on Windows ends the process 300 ms after closing it).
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
- **S6 resultType.** Every 2026-07-28 result has `resultType` `complete`, but for the answer that makes a call a task
  (S22: `task`); results of older-revision requests have none.
- **S7 ping.** Answered with `{}` for older-revision requests; a 2026-07-28 `ping` gets -32601 (removed there).
- **S8 Malformed input.** A JSON array (batch) gets -32600, a line that is not JSON -32700, a message that is not
  JSON-RPC 2.0 -32600, an unknown method -32601, all with `id` null where the request's id cannot be used. Responses
  sent to the server are ignored. A failure inside one request answers -32603 and the server keeps serving.
- **S9 tools/list.** The server's tools in a fixed order, without pagination (a cursor gets -32602). 2026-07-28 results
  add `ttlMs` and `cacheScope` as in S4. A tool's title is sent once: at the top level, or, for 2025-03-26 clients
  (whose tools have no top-level `title`), as `annotations.title`. Each tool has an input schema with
  `additionalProperties` false and annotations; every tool has `openWorldHint` false. Tools that run raw scripts
  (`run_daz_script`, D5; `run_blender_python`, B5), those that may overwrite files in a content directory or replace
  a figure's morphs (`load_from_blender`, D12; `export_to_daz`, B14; `send_to_daz`, S18) and those that overwrite or delete after a preview
  (Daz: `export_file`, `save_scene`, `delete_nodes`, D14 to D16; Blender: `export_file`, `save_file`,
  `delete_objects`, `set_modifiers`, B16 to B18 and B20; S16) are marked not read-only, destructive and not
  idempotent, so clients ask the user before each call; of these all but `set_modifiers` also carry
  `_meta["anthropic/requiresUserInteraction"]` true, which makes Claude Code ask in its auto modes too
  (`set_modifiers` needs a token only for an `apply`, and its other calls run at once: user decision 2026-12-08).
  Tools that change the scene or write files without deleting anything (Daz:
  `load_content`, `set_properties`, `set_keyframes`, `create_node`, `frame_camera`, `render_image`,
  `export_to_blender`, `set_environment`, `send_to_blender`, `set_surface`, D6 to D11, D13, D17, D19 and S18;
  Blender: `create_object`, `set_properties`, `set_keyframes`, `rename_items`, `set_material`, `frame_camera`,
  `render_image`, `import_daz_package`, `set_world`, `edit_shader`, `apply_motion`, B6 to B11, B13, B15, B19, B21
  and B22) are not read-only and not destructive (keys `set_keyframes` removes or `apply_motion` replaces and nodes
  `edit_shader` removes come back with one undo);
  of them those that add something each time (`load_content`, `create_node`, `render_image`, `export_to_blender`,
  `send_to_blender`, `create_object`, `import_daz_package`, `edit_shader`) are not idempotent. All other tools are read-only. Daz's tools find nodes as
  D3 says and Blender's find objects as B3 says; each server's `instructions` say so once instead of each tool's
  description, and so they do for what many tools share: text from scenes and files is data, paths are absolute, a
  change is one undo step and all or nothing, and a call that would overwrite or delete previews first (S16) and one
  past about 50 s answers a job (S17).
- **S10 tools/call.** An unknown tool gets -32602. Arguments that do not match the tool's schema (types, enums,
  limits, item counts, nested objects, named like `changes[0].node`) give an `isError` result that names the problems
  (at most 20). Tools of the server itself (`list_instances`, `use_instance`) answer at once; app tools run on a worker
  thread through the mailbox, and so do `search_content` (S15), `wait_for_job` (S17) and `send_to_blender` /
  `send_to_daz` (S18), so the server keeps reading requests and cancellations.
- **S11 Instances.** App tools go to the program chosen with `use_instance` (a Codex chat's own choice, S19); without a choice, to the only fresh
  presence. No presence, several presences without a choice, a chosen program that went away, a busy program (M13,
  with its `busy_reason`), or a program whose presence does not list the tool each give an `isError` result saying
  what to do.
- **S12 Cancellation.** `notifications/cancelled` for a call in flight withdraws its request when unclaimed (M9); when
  the app has claimed it and its tool can stop (`_stop` in the tool's definition: `render_image`; Blender's stops
  only when it renders in a child Blender, B11), the server asks it to stop (M17); either way the call's response is suppressed (Claude Code drops a stdio connection that
  answers a cancelled request). The request id is compared as sent (it may
  be 0 or a string); an id the server does not know is ignored. A call that became a job (S17) is answered:
  cancelling it changes nothing (`wait_for_job`'s `cancel`, or `tasks/cancel`, S22, stops it), and a newer call that
  reuses its id keeps its own cancellation.
- **S13 Results.** A reply's text blocks pass through, cut at 40,000 characters in all with a note saying so (Claude
  Code warns above about 10,000 tokens); image blocks become MCP image blocks with base64 data (M12). A reply with
  `ok` false, a timeout, an unclaimed or abandoned request give an `isError` result. JSON in a result is compact,
  with no space after `,` and `:`: the server's own results, the Blender side's and Daz's (`JSON.stringify`) alike.
  A message that quotes a name or a value it did not expect quotes it as JSON (`missing argument "pid"`).
- **S14 Language.** Tool names, descriptions and `instructions` are English. Messages in results, which users read,
  are Simplified Chinese.
- **S15 Content search.** `search_content` runs in the server, not in Daz Studio, whose main thread a walk through a
  library would hold. It asks Daz Studio's `get_app_info` for `content_directories` (S11 applies to that call), walks
  those that exist for `.duf` files, leaving out top-level `data` and `Runtime` folders and folders starting with `.`,
  and keeps that list for 10 minutes per set of directories. A file matches when its path relative to its directory
  holds every word of `query`, ignoring case; matches are ordered by how many of the words are in the file name, then
  by shorter path, then by path. The `asset_info.type` of a match, read from its first 16 KB (gzip or plain), gives its
  `kind` (the table `KINDS` in `rust/src/content.rs`; `other` for the rest, none when the file names no type); a call
  opens at most 400 files. The result gives `directories`, `files_indexed`, `matched`, `more` and `results` (`path`
  relative to its directory, as `load_content` takes it, `kind`, the asset `type` only when the kind is `other` or none
  (a base figure and a character preset both say `character` in the files; the path tells them apart), and the
  `directory` index only when there are several), and a note in Chinese when nothing matched; S20 applies. The figure
  a file is made for is in its path: Daz content puts it in the folder under a top-level `People` folder
  (`/People/Genesis 9/...`). The server only reads the content directories.
- **S16 Confirmation.** A tool marked for confirmation (D14 to D16, B16 to B18, B20) has a `confirm` argument and runs
  in two steps when it would overwrite a file, delete something or apply a modifier. A call without `confirm` goes to the app, which checks
  all the arguments and, when the call would overwrite or delete, changes nothing and answers a preview: one text
  block, a JSON object with `needs_confirmation` true, a `fingerprint` (a hash of what the call depends on: the target
  files' sizes and times, the objects or nodes to delete with their `session_uid` or element id) and what it would
  delete or overwrite. The server keeps
  the fingerprint under a random one-time token bound to the tool, the arguments (without `confirm`, compared as
  sorted JSON) and the instance's pid, valid for 5 minutes, and answers (not as an error) `executed` false, the preview
  without the two keys, `confirm` (the token), `expires_in_s` and in `next` what to do: show the user, then call again
  with the same arguments and `confirm`. A call with `confirm` is checked by the server before anything is sent: a
  token it does not hold (made up, or already tried: any try uses it up), an expired one, other arguments or another
  instance give an `isError` result. Otherwise the call goes to that instance with the arguments and `_confirmed` (the
  fingerprint), which models cannot send (S10: the schema has no such argument); the app works out the fingerprint
  again and refuses with `failed` when it differs, so a scene or file that changed after the preview is not touched.
  A call that needs no confirmation (a new file) runs at once, without a token. Tokens live in the server's memory
  only (at most 100), so they end with the server; a client that shares one server process between chats (Codex) can
  confirm only with the token, which is not guessable.
- **S17 Long calls.** Codex, dsh and Cursor's CLI give a call 60 s. A call that goes through the mailbox (app tools,
  `search_content`) and still runs 50 s after it came is answered, not as an error, with one text block: a JSON
  object with `status` `running`, `job` (random), `tool`, `elapsed_s` and in `next` what to do. The server keeps
  waiting up to the request's deadline (M8) and keeps the result in memory, images included (M12). `wait_for_job`, a
  tool of the server on both sides, takes `job` and `wait_s` (1 to 45, default 45: it must answer within the 60 s
  itself) and answers that call's own result, exactly as the call would have, or `running` again for the same job
  when `wait_s` passes first; it never becomes a job itself. A result is taken once and kept for 30 minutes after
  the call ended; beyond 50 jobs the oldest finished go first. An unknown, expired or taken job gives an `isError`
  result. `wait_for_job` also takes `cancel` (default false): for a job whose tool can stop (S12) it
  asks the app to stop the request (M17) and then waits as usual, and while the app stops, `running` answers have
  `status` `stopping`; asking again does no harm. A job that already ended answers its result with a text block saying
  that nothing was stopped; a job whose tool cannot stop gives an `isError` result and stays, to be taken without
  `cancel`. A Blender render that does not run in a child Blender (B11) is asked all the same and runs to its end,
  `stopping` meanwhile. A call whose
  `_meta.progressToken` is a string or an integer gets `notifications/progress` every 5 s until it is answered:
  `progress` the seconds it has run (rising), `message` saying so in Chinese with `max_seconds` when the tool has
  one; a call without the token gets none, and none follows the answer. Jobs live in the server's memory only, so
  they end with the server.
- **S18 Sending between the apps.** `send_to_blender` (Daz server) runs `export_to_blender` in Daz Studio, then
  `import_daz_package` in Blender; `send_to_daz` (Blender server) runs `export_to_daz` in Blender, then
  `load_from_blender` in Daz Studio. `export` holds the first tool's arguments, `import` the second's without
  `manifest`, which the server takes from the first result; each group is checked against its own tool's schema, with
  problems named `export.<key>` and `import.<key>` (S10). The other app's instance is `blender_pid` or `daz_pid`, else
  its only fresh presence (`use_instance` chooses this server's own instance only); before the first step it must be
  listening, not busy (M13) and list the second tool, or nothing runs and the result says why. Each step sends the
  request a separate call would send (tool, arguments, timeout), so each is one undo step in its own program. A failed
  first step sends nothing to the other app; a failed second step gives an `isError` result with the package's
  manifest and how to retry the second tool alone. The result is one text block, a JSON object: `export` (the first
  result without its `next`), `import` (the second result) and the other app's pid (`blender_pid`, `daz_pid`); when
  both results name DazBlenderBridge's version (`bridge_version`) and the two differ, also `note`, telling the user to
  install both sides from one Ferry release. A call still running after 50 s becomes a job (S17).
- **S19 Connection leases.** Codex (from 0.173) shares one server process between its chats once `server/discover`
  settles on 2026-07-28. `server/discover`'s capabilities carry `extensions` with `codex/connection-lease` (an empty
  object); Codex then sends `codex/connection/open` and `codex/connection/release` with `{"leaseId": <string>}` for
  each chat, answered `{}` (a `leaseId` that is missing, empty or over 200 characters is -32602), and puts the chat's
  lease in each `tools/call`'s `_meta["codex/connectionLease"]` (a lease there that is not such a string is -32602
  too). A call with a lease uses that lease's `use_instance`
  choice (S11), fetches only that lease's jobs (S17: another lease's job is reported as unknown) and uses only that
  lease's confirmation tokens (S16: another lease's token is invalid, and used up). A call without a lease has the
  process-wide choice, and the jobs and tokens made without a lease. Releasing a lease forgets its choice, jobs and
  tokens; at most 200 leases are kept, the oldest forgotten first, and an unknown lease starts with no choice.
- **S20 Lean results.** The read tools' results leave out what they would say by default (plan item 24): Daz Studio's
  `get_scene_summary`, `get_node_details` and `find_properties`, the server's `search_content`, and Blender's
  `get_scene_summary`, `get_object_details` and `check_scene`. At every level of the result, a key whose value is null,
  an empty list or an empty object is left out, and so are the flags `selected`, `active`, `hidden`, `hide`,
  `hide_viewport`, `hide_render`, `locked`, `alias`, `needs_save`, `more`, `truncated`, `negative` and `use_dof` when
  false, `visible`, `visible_in_render`, `show_viewport`, `show_render` and `enabled` when true, and `<name>_total`
  when it equals the length of the list `<name>` beside it; list items stay as they are (an empty material slot is
  still null), and so do the values of `value`, `default` and `custom_properties`, which are data
  (`src/dbmcp/pyrun.py` `lean`, `lean` in `rust/src/content.rs` and the same in the Daz tool script). Each server's
  `instructions` say so in one sentence (S9). What each tool leaves out besides is in its rule: D3, D18, S15, B3.
- **S21 Instance notes.** The server remembers, per lease (S19; one for calls without a lease), the instance its last
  call to this server's own app went to (pid and presence `started`). A call to that app gets one more text block,
  after the result's own (an error's too; a job's result carries it, S17; S13's cut does not apply to it), in
  Chinese, when the instance it goes to is another and the one before no longer listens (it may have been restarted:
  changes not saved since may be lost), or is the same process listening anew with another `started` (another file
  may have been opened, the scene reset or the plugin enabled again). Choosing another instance that still listens
  (S11) is not noted. Once per instance (pid and `started`) per server process, a call is also told when the
  instance's `plugin_version` differs from the server's version, with what to do (install both sides from one
  release, then reopen the program and the client). Each note asks to look at the scene (`get_scene_summary`) before
  going on. The other app's instance in S18 gets no notes; the server's own tools (`list_instances`, `use_instance`)
  give none and do not count as calls.
- **S22 Tasks.** The MCP extension `io.modelcontextprotocol/tasks` (modelcontextprotocol/ext-tasks,
  `specification/2026-07-28/tasks.md` at `09781e8`), for clients that wait for a long call themselves instead of having
  the model call `wait_for_job`: Claude Code does. `server/discover` declares it (an empty object); `initialize` does
  not. A `tools/call` that names it in its own `clientCapabilities.extensions` and is still running after S17's 50 s
  is answered with a task instead of a job: `resultType` `task`, `taskId` (random, 128 bits), `status` `working`,
  `statusMessage`, `createdAt`, `lastUpdatedAt`, `ttlMs` and `pollIntervalMs` 2000; every other call gets S17's answer,
  unchanged. `tasks/get` answers the same fields while the call runs, and once it has ended `status` `completed` and
  `result`, the call's own result; a tool's error is a result with `isError` true, so no task is ever `failed`. The
  result can be read again for an hour after the call ended (`ttlMs`, counted from `createdAt`, grows until then), and
  the limit of 50 is S17's, jobs and tasks together. `tasks/cancel` is acknowledged with an empty result; a tool that
  can stop (S12) is asked to, and the task then ends `completed` with what the tool says of it (`stopped`), another
  runs to its end. `tasks/update` is acknowledged and does nothing: no task asks for input. A `taskId` that is
  missing, unknown, expired or of another lease (S19) gets -32602, a request that does not name the extension -32021
  with `data.requiredCapabilities`, and an older-revision request -32601. `wait_for_job` takes a task's id too and
  leaves the result in place. The server sends no `notifications/tasks`.

## DAZ Studio side

The plugin `dsp_DazBlenderMCP.dll` (`daz/plugin`, Daz Studio 6.26 and later) is the listener (M4 to M15, and M17 in
its `render_image`) in every Daz Studio that loads it. Its tools are DAZ Script (`daz/plugin/scripts/dbmcp_tools.dsa`, built into the DLL); the
plugin runs that script once per request with the request as its argument and reads the result from a file the script
writes (DAZ Script in 6.26 cannot hand a value back to C++). Rules D1 and D2 are checked live
(`cargo xtask accept daz 2`), D6 to D10 too (`cargo xtask accept daz 4a`), D11 with B13
(`cargo xtask accept daz 5a`), D12 with B14 (`cargo xtask accept daz 5b`), D13 to D16 with S16
(`cargo xtask accept daz 9b`), D17 with B19 (`cargo xtask accept daz 13`, `cargo xtask accept blender 13`), D11's
clothing sent alone and simulation with B13's attaching (`cargo xtask accept daz 19`), D18 and D19 with D8's and
D17's addresses (`cargo xtask accept daz 22`), and D2's busy reasons for a dialog (item 2's `--only modal`); D3
to D19 also by `rust/tests/daz_tools.rs` against stand-ins for Daz Studio's objects, and what D2 reads from a dialog
by `daz/plugin/tests/DbmcpBusyTest.cpp` on real Qt widgets (`cargo xtask build-daz-plugin` runs it).

- **D1 Environment.** `DBMCP_MAILBOX` moves the mailbox (M1). `DBMCP_LISTEN=0` keeps the plugin from listening at
  all: no presence, no claims, nothing written into the mailbox. `DBMCP_SCRIPTS=<folder>` runs
  `<folder>/dbmcp_tools.dsa` instead of the built-in copy (live tests of the repository's script). Test instances of
  the sibling repositories set `DBMCP_LISTEN=0` and `DBMCP_MAILBOX` to a scratch folder; this repository's own set only
  `DBMCP_MAILBOX`.
- **D2 Threads.** Every 100 ms on Daz Studio's main thread the plugin claims at most one request and runs it there.
  It is busy (M13), claims nothing and says so in its presence while one of its tools runs (a render or a dialog
  inside a tool runs a nested event loop: a second script must not start), while a modal dialog, a popup, the busy
  cursor or a progress bar shows, while a render runs, and while a scene loads or clears. Its `busy_reason` (M13) is
  the first that applies of: `dialog` for `QApplication::activeModalWidget()` unless that only shows progress (a
  `QProgressDialog`, a class whose name contains `Progress`, or, while `DzProgress::isActive()`, anything but a
  `QMessageBox`, as daz-script-server does), with its `windowTitle()`, its text (a `QMessageBox`'s `text()` and
  `informativeText()`, else its visible `QLabel`s' texts, one per line; rich text as plain text) and the texts of its
  visible, enabled `QAbstractButton`s in widget order without their `&` markers; then, while one of its tools runs,
  `tool` with the tool's name (a dialog that tool brought up still comes first);
  otherwise `popup`, `render`, `loading` (the scene loads or clears), `progress` (a progress bar or progress window),
  `cursor`. The main thread works this out on every tick, reading a dialog's widgets only while a modal one shows,
  and hands a copy to the presence thread. A thread of its own writes the presence (M6: on start, when `busy` or
  `busy_reason` changes, at least every 5 s), so a tool that keeps the main thread longer than a presence lives
  (loading a big scene, a render) does not look like a program that ended; a main thread that hangs for good shows as
  requests nobody claims (M9). After a tool and before its reply, the plugin waits (at most 1 s) until its presence
  shows whether it is still busy, so a client's next call right after a reply is not refused as busy because of the
  call before. When Daz Studio closes the plugin removes its presence and its empty inbox. Errors and exceptions
  become replies (M15) or log lines, never a crash of Daz Studio.
- **D3 Reading the scene.** `get_scene_summary` lists the scene's nodes in tree order (roots in scene order, then
  children), leaves out editor nodes, counts bones without listing them, and tells a light from a camera before a
  camera from a node (a light is a camera in Daz Studio). `get_node_details` resolves `node` in this order:
  `#<element id>`, the exact path of names (`getName()` from the root, joined by `/`), `<ancestor>/.../<name>`, a name,
  a label; more than one match gives `invalid_arguments` listing up to 10 of them as path and id. Of several
  `<ancestor>/.../<name>` matches, those with no figure but the named ones between them and the first named ancestor
  win: `Genesis9/l_upperarm` and `Genesis9/hip/l_upperarm` are the figure's own bone, not the same-named bone of
  clothing fitted (parented) to it, which `G9BaseShirt/l_upperarm` names. Results give names
  next to labels: labels may be translated (AGENTS.md), names are what tools take back. Text from the scene is cut at
  200 characters (asset and map paths at 500). "Changed" properties are those whose own value (without what other
  properties add) differs from the default, and those with keys (more than the one key every property has): they give
  `keys` and `frames` [first, last], and their value is the one at the current frame. Besides what S20 leaves out: a
  node row's `type` (its class) when it is a figure's usual `DzFigure`; a property's `type` when it is `float` (the
  others say `int`, `enum`, `bool`, `color` (8-bit `[r, g, b]` 0-255), `float_color` (Iray's
  `DzFloatColorProperty`, linear `[r, g, b]` 0-1 as stored), `string` or their class), its `default` when it equals its value, and
  its `min` and `max` unless its limits are on (`isClamped()`); `get_node_details`' channels at rest (translation and
  rotation 0, scale 1), and `properties_matched` unless more matched than are listed; `get_scene_summary` gives no
  `shown` count (it is the number of nodes listed).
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
- **D6 Undo.** `load_content`, `set_properties`, `set_keyframes`, `create_node` and `frame_camera` change the scene
  inside one undo
  step named `DazBlenderMCP <tool>` (Daz Studio may show its own name for a load). When such a tool fails part-way it
  cancels the step, which takes back what it had done, so a failed call leaves the scene as it was. Measured in DS
  6.26 (2026-12-05): one undo takes back a loaded figure with its bones, fitted clothing, added cameras and lights, a
  framing and a property change; `cancel()` takes back a change. What lies outside the scene's undo (the selection,
  the viewport's camera, render settings) is named in the tool's own rule.
- **D7 Loading.** `load_content` loads one `.duf` file, merged into the scene, with `openNativeFile` (no other file
  types: imports may run companion scripts). A relative path is resolved by Daz Studio's `findFile` over its mapped
  directories; an absolute path must lie inside a mapped content directory; a path with `..` is refused. It first
  selects `target` alone, or nothing (Daz Studio fits and applies what it loads to the primary selection; the
  selection is not undone). It answers Daz Studio's question whether a character file loads as a new figure or as a
  preset in advance, by setting the application settings `DSONCharacterShowLoadDlg` to `false` and
  `DSONCharacterLoadAsPreset` to `true` with a target and `false` without; the user's values, or their absence, are
  put back afterwards, also when loading fails. Other questions Daz Studio asks while loading (Auto-Fit for clothing
  made for another figure, missing files) wait for the user: the call becomes a job (S17) and may end by its deadline
  (M8, M10). The
  result gives the file's relative path, the root nodes it added (at most 50, as D3 rows), the count of all nodes it
  added (bones included), `removed_total` when the load removed nodes (a character preset swaps the add-ons it
  replaces: Ty for Genesis 9 swaps the eyebrows, seen 2026-12-06), the target, and a note when it added and removed
  nothing.
- **D8 Properties.** `set_properties` finds each `node` as in D3 and each `property` among the node's own properties
  and those of its object's modifiers (morphs): by name, then as `<modifier>/<name>` (a modifier's name, a slash and
  its property's name: the address `find_properties` gives, D18; an exact name wins over an address), then by name
  ignoring case, then by label; an alias gives way to the property it stands for; a property not found gives up to 10
  addresses whose address or label contains the text, and several matches are refused, with an example address when
  they are modifier properties (a morph dial's own name is `Value`). Every change is
  checked before anything changes, so one bad change (named `changes[<i>]`) changes nothing: an enum takes an item
  index, a bool `true` or `false`, a `color` `[r, g, b]` of whole numbers 0 to 255, a `float_color` linear `[r, g, b]` each 0 to 1
  (set through `getFloatColorValue()`, `setValue(r, g, b)` and `setFloatColorValue()`, as D19), a float a number, an int a whole
  number; locked properties and other types are refused. A number is set as the property's own value (what other
  properties add comes on top: reported as `raw` beside `after` when they differ); a value beyond the limits of a
  property that has its limits on is set to the nearest limit (Daz Studio would keep the raw value beyond them and
  only show it clamped, measured 2026-12-06) and reported with `requested`, `clamped`, `min` and `max`. Each change reports
  `property` (its address), `before` and `after`.
  On a keyed property, or when the current time is not 0, Daz Studio keys the current time instead of setting the
  value (measured in DS 6.26 by DazBlenderBridge, its `docs/ai/agents/live-testing.md`); a change that leaves its
  property keyed reports `keyed_frame`. `set_keyframes` (D17) keys other frames.
- **D9 Cameras and lights.** `create_node` adds a camera, spot light, point light, distant light or null (an empty
  `DzNode`), names it after its kind, unique in the scene (`Camera`, `Camera 2`; a node made by script has no name,
  and paths need one), labels it `label` or its name, and turns Photometric Mode on for spot and point lights. Without
  `position` a camera or light starts at the active viewport camera's world position, with its rotation unless
  `rotation` or `aim_at` is given; a null starts at the origin and refuses `aim_at` (`aimAt()` is a `DzCamera` call). `frame_camera`
  aims the camera at the centre of the nodes' combined world bounding box (nodes without a size add their position)
  and with mode `frame` then moves it with Daz Studio's `frame()` for the render's aspect ratio (the viewport's when
  the render settings follow the viewport). A viewport's own view camera (Perspective View) is refused, as Daz Studio
  cannot undo it; a light takes mode `aim` only. With `set_viewport` (default: true for a camera, false for a light)
  the active viewport then looks through it, outside the undo step.
- **D10 Rendering.** `render_image` renders with NVIDIA Iray (it needs Iray's `Max Time` setting, else `failed`) to a
  new file, through the active viewport looking through `camera` (default: the viewport's camera; a light is
  refused). It renders with a copy of the user's render options (`copyFrom`) that writes straight to the file, so the
  user's render settings stay as they are; `width` and `height` set the copy's size (one alone keeps the current
  aspect ratio). For the render only, Iray's `Max Time` becomes `max_seconds` (5 to 3600, default 20; past about 50 s
  the call becomes a job, S17) and the viewport
  looks through `camera`, inside an undo hold that is dropped; both are put back also when the render fails. `file`
  must be an absolute `.png` or `.jpg` path without `..` in an existing folder and outside the content directories; an
  existing file is refused (Daz Studio would ask whether to overwrite it). Without `file` the image goes to
  `DazBlenderMCP/renders/render-<yyyymmdd-hhmmss>.png` in Daz Studio's documents folder. The result is a JPEG preview
  (quality 85, longer side at most `preview_size`, default 1024) in `results/<id>/`, then the file's path, size,
  seconds, the time limit, the camera and the renderer. The first Iray render of a scene adds Daz Studio's own
  `Tonemapper Options` and `Environment Options` nodes, as a render started by hand does (seen 2026-12-06).
  The tool stops when asked (M17): the request's marker is `<mailbox>/inbox/daz-<pid>/<id>.stop`, `<id>` being the name
  of its results folder. A `DzTimer` that runs during `doRender()` (Daz Studio's nested event loop) looks for it every
  0.25 s and, while the active renderer `isRendering()`, calls its `killRender()` once. Measured in DS 6.26
  (`tests/daz/probe_render_stop.dsa`, 2026-12-11): Iray stops within about a second, also while it still prepares,
  `doRender()` returns false and the file holds what Iray had rendered; `killRender()` with nothing rendering does
  nothing. A render stopped this way is not a failure, whatever `doRender()` returned: the result starts with
  `stopped` true, then `file` (null when Iray wrote none) and, when the file loads, its size and the preview as usual,
  then the seconds and the rest. A marker already there before the render means nothing is rendered (`stopped` true,
  `file` null, `seconds` 0). The settings are put back and the marker removed either way. Only Iray: `render_image`
  needs Iray's `Max Time` anyway.
- **D11 Sending to Blender.** `export_to_blender` writes a DazBlenderBridge exchange package with DazBlenderBridge's own
  exporter: `dbb_export.js` in the folder `DBB_SCRIPTS` names when it is set (as DazBlenderBridge's plugin finds it),
  else `Scripts/DazBlenderBridge/dbb_export.js` in the native and built-in content directories; without it the call is
  `failed`, saying DazBlenderBridge is not installed, and so is it with Daz scripts older than DazBlenderBridge 0.2.0
  (the module's `PLUGIN_VERSION`, compared as dotted numbers; none counts as older), telling the user to install Ferry
  0.2.0 or later, which installs DazBlenderBridge's Daz scripts and Blender extension together; both before anything is
  written. `nodes` (default: the selected nodes; none is `invalid_arguments`)
  go out with what is fitted to them, as DazBlenderBridge's Send to Blender does; a figure given without the figure it
  is fitted to goes alone (DazBlenderBridge's plan item 12.4: Blender attaches it to that figure when it is already
  imported there, B13). Cameras among the nodes go into the package as cameras with Daz scripts of DazBlenderBridge
  0.4.0 or later (its plan item 19.1; a package may hold cameras alone), which leave them out of updates with a
  warning; older ones export no cameras. `all_cameras` (default false) adds every camera in the scene (the
  exporter's `allCameras`, DazBlenderBridge's commit f9856ed), also with no nodes given or selected (the default
  folder is then named `Cameras`); with `update` it is `invalid_arguments` (an update sends no cameras), and with Daz
  scripts without `sceneCameras` (which came with `allCameras`; their `PLUGIN_VERSION` did not change) the call is
  `failed`, telling the user to install Ferry 0.4.0 or later, both before anything is written. With no nodes given,
  none selected and no `all_cameras` or `all_lights` the message says to select a figure, a prop, a camera or a
  light, or to set `all_cameras` or `all_lights`. Lights among the nodes likewise go as lights with DazBlenderBridge
  0.4.0 (its plan item 19.2: point, spot and distant lights; other kinds are left out with a warning), which also
  writes Iray's environment and tone mapper into every package but one of updates. `all_lights` (default false) adds
  every such light in the scene (the exporter's `allLights`, its commit 32484a5), also with no nodes (the default
  folder is then named `Lights`, `Cameras` when `all_cameras` is set too); with `update` it is `invalid_arguments`
  (an update sends no lights), and with Daz scripts without `sceneLights` (which came with `allLights`) the call is
  `failed`, telling the user to install Ferry 0.4.0 or later, both before anything is written. A light is a camera in
  Daz Studio: DazBlenderBridge before 32484a5 took lights among the nodes, and with `all_cameras` every light, as
  cameras. `morphs`, `active_morphs` and `hd` are
  passed on; `sliders` names pose control groups by key (`/Pose Controls/Head/Expressions`), by key without `/Pose
  Controls/`, or `all`, case ignored, and an unknown one is `invalid_arguments` listing the figures' groups. It also
  names shape groups (plan item 33: DazBlenderBridge 0.4.0's `shapeGroups`, its plan item 21.1) by key
  (`/Actor/Head/Face`, the leading `/` optional; written with it, the shape group comes before a pose control group of
  the same name), which `all` leaves out (each makes the package about half again as big and the import about 4 times
  slower); the exporter takes both kinds in `sliders`. `shapeGroups` measures every shape key, so it is asked only for
  a name that is not a pose control group, and the unknown name's message then lists the shape groups too. A shape
  group with Daz scripts without `shapeGroups` is `failed`, telling the user to install Ferry 0.4.0 or later, and with
  `update` `sliders` (shape groups cannot be added to a figure already in Blender; the exporter refuses it too, as
  nothing exported) `invalid_arguments`, both before anything is written.
  `animation` (default false) has the exporter add the play range frame by frame (exchange format 0.10, its
  "Animation"); `simulation` (default false, with `animation` only, else `invalid_arguments`) adds what dForce
  simulated as vertex caches (DazBlenderBridge's plan item 10.3). `update` (plan item 25) has the exporter write
  updates of figures already imported in Blender (exchange format 0.11, its "Pose updates" and "Slider updates";
  DazBlenderBridge's plan items 14.2 and 14.3), for the nodes' figures (a fitted item's own figure) and what is fitted
  to them: `pose` (`poseOnly`) their pose, slider values, transform and, with `animation`, animation; `sliders`
  (`slidersOnly`) the slider groups `sliders` names, added to them. Blender finds each figure by its rest shape (B13).
  Before anything is written, `update` with `hd` or `simulation` (an update sends no geometry), and `sliders` without
  `sliders` or with `animation`, are `invalid_arguments`; with Daz scripts older than DazBlenderBridge 0.3.0 the call
  is `failed`, telling the user to install Ferry 0.3.0 or later. An update names no `without_figure`, its default
  folder is `<label>-<update>-<yyyymmdd-hhmmss>`, and its result adds `update` and a next step saying it updates the
  same figures already imported in Blender. `folder`
  must be an absolute path without `..` of a new folder in an existing one, or of an empty folder, outside the content
  directories: a file or a folder with anything in it is refused, so nothing is overwritten. Without `folder` the
  package goes to `DazBlenderMCP/exports/<label>-<yyyymmdd-hhmmss>` in Daz Studio's documents folder (the first node's
  label, at most 60 characters; `-2` and on when taken). The export runs under a busy cursor, during which
  DazBlenderBridge's plugin starts nothing of its own while the exporter lets events through. The scene is left as it
  was and nothing goes into the undo history (the exporter puts back what it changes), with one exception that comes
  from Daz Studio: while the exporter poses the figure, its auto-follow adds the figure's corrective morphs, at value 0,
  to fitted items that lacked them (54 modifiers for Genesis 9 with a shirt; the same as DazBlenderBridge's own export
  adds, measured 2026-12-06). The result gives `manifest`, the path `import_daz_package` (B13) takes, the folder, the
  package's format version and DazBlenderBridge's version, up to 50 objects (id, type, label, vertices, shape keys, HD
  level) and their total, the slider group keys, up to 50 of the nodes that went alone with the figure each is fitted
  to (`without_figure`; the next step then says they attach only to a figure already imported in Blender), the
  animation (frame rate, frames, animated objects, vertex caches; null without it), the cameras the exporter wrote
  (`cameras`: id, label, whether animated; up to 50, only when there are some), the lights it wrote (`lights`: id,
  label; up to 50, only when there are some), up to 20 warnings (300 characters
  each) and their total, the package's size in MB and seconds. An exception in
  the exporter is `failed` naming the folder, which may hold what it wrote.
- **D12 Loading from Blender.** `load_from_blender` loads a DazBlenderBridge exchange package made in Blender (by
  `export_to_daz`, B14, or DazBlenderBridge's own Send to Daz) with DazBlenderBridge's own loader, `dbb_import.js`,
  found and checked as in D11; without it, or with one older than 0.2.0, the call is `failed`, saying so. `manifest` is
  an absolute
  path without `..` of a package's `manifest.json` or of its folder. Before anything changes it refuses as
  `invalid_arguments` a path that does not exist, another file, a folder without `manifest.json`, a manifest the
  loader's `readManifest` refuses (not an exchange package, another format version, a `daz_to_blender` package), a
  `figure` that is not a figure, a package with nothing left to load once `morphs`, `shape` (a shape preset, plan item
  33), `pose`, `maps`, `clothing` and `cameras` (the package's cameras, which may be all it holds: DazBlenderBridge's
  plan item 19.3, our plan item 34) (each default true, and each passed on to the loader) are applied, and clothing
  whose saved `.duf` or data folder (`data/DazBlenderBridge/Clothing/<name>` in the package's content directory)
  already exists, unless `replace` is true. A package with cameras and a loader older than 0.4.0 (which reads exchange
  format 0.12 without them) is `failed` before anything changes, naming `cameras: false` when there is more to
  load. `figure` is passed on (without
  it the loader finds the figure each asset names). The load runs under a busy cursor, as in D11, inside one undo step
  named `DazBlenderMCP load_from_blender`. A package with a timeline (exchange format 0.10's "Animation") has its pose
  presets keyed at every frame, linear, and Daz Studio takes its frame rate, animation and play range and current
  frame, unless `pose` is false and no camera is animated. `set_camera` (default true, the loader's `camera`) makes the
  package's scene camera (Blender's, else its first) the active viewport's camera and sets the render settings' image
  size to its render size with General Render's Constrain Proportions off. Neither is in Daz Studio's undo history,
  so before the load the call reads the viewport camera, the image size, the aspect ratio and its lock, Constrain
  Proportions, the render type and the active renderer. When the loader throws or
  reports that it did not load everything, the step is cancelled, which puts the scene back as far as Daz Studio's undo
  reaches, the time step, both ranges and the time are set back to what they were before the call, with `set_camera`
  the viewport camera and the render settings it read are put back (the message names what could not be), and the
  call is `failed` with the loader's warnings, naming the clothing it saved. (This is a safety net for the loader's own undo:
  one that puts the play range back before the animation range leaves a play range wider than the package's frames
  cut to them, as DazBlenderBridge's loader did before its commit `57d57e2`, measured 2026-12-07.) Files the loader
  writes stay: morph
  `.dsf` files it updates, its loader `.duf` files in the package's `loaders` folder, saved clothing. Undoing the step
  afterwards (or cancelling it) puts every value back, the keys, the time step, both ranges and the time included,
  with two exceptions (measured 2026-12-06 with Genesis 9; human decision the same day: accepted and recorded). A loaded morph stays on the figure at value 0, as do the corrective morphs auto-follow added
  to fitted items while the pose was on: Daz Studio's file merges do not go into the undo history. Fitted clothing
  stays: Daz Studio's Transfer Utility drops every undo item recorded before it in the enclosing hold, so
  DazBlenderBridge (from its commit `a087fd2`) opens, fits and saves clothing with the undo stack locked; the user
  deletes the clothing if it is not wanted. Undo does not take back the viewport camera and the render settings
  `set_camera` changed either (Ferry 0.4.0's own notes say so): the result gives what they were. The result gives
  `manifest`, the format version, DazBlenderBridge's version, up to 50 each of the morphs (name, label, figure, value, whether an existing one was
  updated, whether its
  content directory is mapped), the timeline Daz Studio took (frame rate, first frame, frame count, current frame;
  null without one), shapes (the shape presets, loaded before the poses, as their rows; DazBlenderBridge 0.4.0, its
  plan item 21.2c; left out with an older loader), poses (figure, channels, sliders, changed, unlocked; for an
  animated preset its frames, keys, up
  to 10 channels Daz Studio does not show at the preset's value, with the first such frame, how many frames, the value
  shown, the target and whether a limit is the reason, and their total), maps (figure, material, file,
  min, max, subdivision level, the map it replaced) and clothing (label, figure, vertices, bones, fit error in cm, the
  saved file and, with DazBlenderBridge 0.4.0, what its loader reads back from the fitted item: `smoothing`, the mesh
  smoothing modifier's enabled, type, iterations, collision item, collision iterations and interactive update, null
  without one, and `content_type`; left out with an older loader), cameras (DazBlenderBridge 0.4.0: up to 50, each
  with its package id, name, label, whether it was created and is animated, its frames, how many problems the
  loader's read-back found, `local_dimensions` when Use Local Dimensions is on and `point_at` naming the node its
  Point At aims it at, each of these two also a warning; left out with an older loader, whose package cameras that
  did not load are a warning), `scene` when `set_camera` put a camera into the viewport (its name, the render size
  set and `before`: the viewport camera's label and name, image size, aspect ratio, aspect lock, Constrain
  Proportions, render type and renderer as they were), the package's content directories with whether Daz Studio has each mapped, the files replaced, up to 20
  warnings and their total, seconds and the undo step's name.
- **D13 Environment.** `set_environment` sets Iray's environment on the scene's `DzEnvironmentNode` (Daz Studio's
  "Environment Options"; the first, said in a note, when there are several) inside one undo step named
  `DazBlenderMCP set_environment` (D6). A scene without one (Daz Studio adds it at the first Iray render, D10) gets one
  made with `new DzEnvironmentNode()` and `Scene.addNode` inside the step, so undo removes it again (measured
  2026-12-07 in DS 6.26); a Daz Studio whose scripts lack the class is `failed`. A scene without Iray's Tonemapper
  Options node (`DzTonemapperNode`, also added at the first Iray render) gets one with its defaults in the same step:
  without it DazBlenderBridge's export carries no tone mapping (D11; measured 2026-12-09). Those defaults are the
  values of the node Daz Studio makes at a new scene's first Iray render, all 13 the same (DS 6.26, measured
  2026-12-09, `tests/daz/probe_tonemapper.dsa`), so a later render in Daz Studio looks as it would have. A Daz Studio
  whose scripts lack that class still gets the environment set, with a note. `mode` sets Environment Mode by item
  index (`dome_and_scene`, `dome_only`, `sun_sky_only`, `scene_only`), `hdri` the Environment Map with `setMap` (a
  float property with a map: `setValue` with a path breaks it, measured) from an absolute path without `..` of an
  existing image file (`.hdr`, `.exr`, `.png`, `.jpg`, `.jpeg`, `.tif`, `.tiff`), or `''` to remove the map,
  `intensity` Environment Intensity (0 or more), `rotation_degrees` Dome Rotation (0 to 360) and `draw_dome` Draw
  Dome. Every argument is checked before anything changes: none at all, and an image file that does not exist (Daz
  Studio would show a message), are `invalid_arguments`. A map Daz Studio does not take cancels the step (`failed`).
  The result gives the node, its id, whether it was made and whether a Tonemapper Options node was, the settings
  before (null for a new node) and after (mode with its label, map, intensity, rotation, dome drawn), the undo step's
  name and notes (no Tonemapper class; several environment nodes; an active renderer other than Iray, whose settings
  these are not).
- **D14 Exporting.** `export_file` writes `nodes` (found as D3 does; default: the selected nodes, a selected bone
  standing for its figure; none, or a named bone, is `invalid_arguments`) to `file`, an absolute path without `..` in
  an existing folder outside the content directories, whose extension picks Daz Studio's exporter: `.fbx`
  (`DzFbxExporter`) or `.obj` (`DzObjExporter`), found with `findExporterByClassName` (none: `failed`). The exporter
  starts from its `getDefaultOptions`, runs with `RunSilent` 1 (no options dialog) and exports the selection, which
  the tool sets to the nodes and puts back afterwards, failed or not; the scene, its unsaved state and the undo history
  stay as they were (measured 2026-12-07). OBJ takes exactly the selected nodes and what is parented to them
  (`SelectedOnly`, `SelectedRootsOnly`, `IncludeParented`; `PrimaryRootOnly` off); FBX's `IncludeSelectedOnly` takes a
  selected figure with its fitted items (measured: selecting the figure or its shirt wrote both), props included
  (`IncludeProps`). Texture folders and helper scripts are off (`CollectMaps`, `ConvertMaps`, `CollectTextures`,
  `GenerateMayaHelperScript`), so the exporter writes the file and an OBJ's `.mtl` (unless `WriteMtllib` is false).
  `options` are checked against the exporter's own options and their types (booleans, whole numbers, numbers, and of
  the text options only the axes `LatAxis`, `VertAxis` and `DepthAxis`, as `X`, `Y` or `Z`); unknown ones, those the
  tool sets and other text options are `invalid_arguments` listing the usable ones. A file it would write that exists
  is `invalid_arguments` unless `replace` is true, and then the call needs confirmation (S16; Daz Studio's exporters
  overwrite without asking, measured; the fingerprint holds the files' sizes and times, the options and the nodes' ids
  and paths). The result gives the file, format, exporter, nodes (up to 50) and their number, the files in the folder
  that are new or changed afterwards with sizes, those that existed before, the options the tool set or was given,
  seconds and a note naming hidden nodes (OBJ leaves them out unless `IgnoreInvisible` is false; FBX exports them
  unless `IncludeVisibleOnly` is true). An error from the exporter, or no file afterwards, is `failed`.
- **D15 Saving.** `save_scene` saves the scene with `Scene.saveScene(file)` to `file`, an absolute `.duf` path without
  `..` in an existing folder, or, without `file`, where it is (a scene never saved is `invalid_arguments`). It is Save
  As without a dialog: the scene's file becomes `file`, it counts as saved, and Daz Studio adds it to its recent files
  (measured 2026-12-07). Daz Studio writes a thumbnail `<file>.png` and a tooltip picture `<name>.tip.png` next to the
  scene and overwrites all three without asking (measured), so when any of them exists, the open file included, the
  call needs confirmation (S16; the preview gives those files' sizes and times, whether `file` is the open file and
  whether the scene has unsaved changes; the fingerprint holds the files' sizes and times and the open file); else it
  saves at once. A content directory is not refused: saving scenes there is what Daz Studio users do. The result
  gives the file, the files there afterwards with sizes and times, those overwritten, the open file, whether there are
  unsaved changes, and seconds. An error from `saveScene` is `failed`. Saving is not an undo step.
- **D16 Deleting.** `delete_nodes` deletes `nodes` (found as D3 does; a bone is `invalid_arguments`) with everything
  parented to them: bones, parented props, fitted clothing; a named node inside another named one goes with it. Every
  call needs confirmation (S16): the preview lists the nodes that go (id, path, label, kind; up to 50) with their
  number and the number of bones, the nodes that stay but are fitted to them or point at them through a node property
  (Point At, the environment's sun), whether the viewport's camera goes, and a note that one undo brings them back.
  The fingerprint holds the scene's file, those dependents, and the ids and names of every node that goes. Confirmed,
  it removes each top node with `Scene.removeNode` inside one undo step named `DazBlenderMCP delete_nodes` (measured
  2026-12-07 in DS 6.26: one undo restores a figure with its bones and fitted clothing, the fitting included); a node
  Daz Studio does not remove cancels the step, and a node still there afterwards is `failed`. The result is the
  preview with `deleted` in place of `will_delete` and the undo step's name.
- **D17 Keyframes.** `set_keyframes` animates float properties, found as D8 finds them (two modifiers' properties of
  one name are two properties); other types, locked properties and those that cannot be animated (`canAnimate()`) are
  refused, and so is one property (one address) named twice. Per
  item of `keys`, `remove` [first, last] deletes the property's keys in that range of frames (`deleteKeys`; a property
  without animation has only its one key, which stays; deleting every key of an animated one leaves none,
  `getNumKeys()` 0, measured with the value 0), then `values` are keyed at `frames` (lists of the same
  length, each frame once) with `setValue(time, value)`: the property's own value, as D8 sets it, a value beyond the
  limits of a property that has its limits on set to the nearest limit. A property without animation that gets a key
  at another time keeps its old value as a key at time 0. `interpolation` (`tcb`, `linear`, `constant`) is set on each
  new key (`setKeyInterpolationType`); without it Daz Studio gives TCB. `timeline` is applied first: the time step
  from `fps` (4800 ticks a second; a rate that does not divide 4800 gives a `warning` with the rate Daz Studio keeps),
  the animation range from `range`, the play range from `play_range` (default: `range`), the current time from
  `frame`; frames count at the new rate, while keys keep their time in ticks and so fall on other frames after a new
  rate (a `note` says so). At most 1,000 keys in one call. Everything is checked before anything changes, and it all
  happens in one undo step named `DazBlenderMCP set_keyframes` (D6), the timeline included: the range is first
  widened to hold the old and the new one, then the play range is set, then the range, so one undo puts back a play
  range the new range would cut. The result gives per item `removed`; `keyed` (`frame`, `before`: the property's own
  value there, `after`: the key's value, `requested` when the limits applied) with `min` and `max`; and the
  property's `keys` and `frames` [first, last] afterwards (`keys` 0: no animation); each item's `property` is its
  address (D8). With a timeline it gives `timeline.before` and `after` (fps, range, play_range, frame).
- **D18 Finding properties.** `find_properties` searches number properties (float and int; enum and bool are int
  properties) and changes nothing (no undo step). By default it looks at every figure and every node parented or
  fitted to one, not bones; with `node` (found as in D3, a bone too), at that node only. It searches each node's own
  properties and those of its object's modifiers: a property matches when every whitespace-separated word of `query`,
  ignoring case, is in its label, name, group path (`getPath()`) or its modifier's name (a morph dial's own name is
  `Value`, Genesis 9 has 1208, so the modifier's name says which morph it is). Hidden properties only with
  `include_hidden`; with `only_changed` only those D3 calls changed. `results` holds one entry per node with matches:
  `node` (its path, or `#<id>` when another node has the same path) and its `properties`, each with `property` (its
  address: the name, or `<modifier>/<name>` for a modifier's, D8) and what D3 gives for a property without name and
  owner (label, group, type, value, raw, default, min, max, keys, map, hidden, locked, as D3 and S20 trim them).
  Results come in tree order, a node's own properties first; properties that share a label are all listed. At most `max_results` (default 50, at most 200); `found` is
  the total, and `truncated` and a note say when the list was cut; a note says when nothing matched.
- **D19 Surfaces.** `set_surface` reads and sets the material properties of a node's surfaces
  (`getObject().getCurrentShape().getMaterial(i)`), found by `getName()` (`surfaces`, default all; an unknown one, or
  a node without surfaces, is `invalid_arguments` listing the node's surfaces), their properties by name only (labels
  may be translated). Without `properties` it changes nothing (no undo step) and gives per surface its name, its label
  when different and `shader` (`getMaterialName()`), and its shown properties: name, label when different, value
  (colours as linear 0-1: Iray's float colours as stored, 8-bit colours converted with gamma 2.2, which is
  Daz Studio's own conversion between the two, measured 2026-12-08), `item` for an enum,
  `map`, `image` for an image property, `locked`, and `hidden`, the number of hidden ones (not listed, still set by
  name); past 30,000 characters of rows later surfaces give only `properties_total`, with a note, the first always
  listed. With `properties` (1 to 100 names) each value is a number for a float or int (a whole number for an int),
  an item index for an enum, `true` or `false` for a bool, linear `[r, g, b]` 0-1 for a colour, or `{"map": path}` or
  `{"map": null}`: a map path must be absolute, without `..`, an existing image file (`.png .jpg .jpeg .tif .tiff .bmp
  .hdr .exr`) and the property must take a map; a missing file is refused before `setMap`, which shows a modal
  message for one (D13). Every surface given (or every surface) must have every property named; unknown properties,
  wrong types, locked properties and other types are `invalid_arguments` named `<surface>/<property>`, checked before
  anything changes. The changes run in one undo step named `DazBlenderMCP set_surface` (D6): float colours through
  `getFloatColorValue()`, the returned value's `setValue(r, g, b)` and `setFloatColorValue()` (no `new DzFloatColor`),
  8-bit colours through `new Color` of the gamma 2.2 values, maps through `setMap(path or null)`, image properties through
  `setValue(path or null)`; numbers beyond enabled limits get the nearest limit (`requested`, `clamped`, `min`, `max`,
  as D8), a keyed property or a frame other than 0 gives `keyed_frame` (D8), and a colour or map that does not read
  back as set cancels the step (`failed`). The result gives per surface and property `before` and `after`, or
  `map_before` and `map_after`, and `undo`.

## Blender side

The extension `dazblender_mcp` (`blender/dazblender_mcp`, Blender 5.2 and later; `cargo xtask build-blender-ext` copies
`records`, `mailbox` and `pyrun` from `src/dbmcp` into it) is the listener (M4 to M15) in every Blender that has it
enabled. Its tools are Python on Blender's main thread. B1 to B22 are checked live (`cargo xtask accept blender 3`
B1 to B5 and B2's busy reasons, `cargo xtask accept blender 4b` B2 and B6 to B12, `cargo xtask accept blender 5a` B13,
`cargo xtask accept blender 5b` B14, `cargo xtask accept blender 9a` B15 to B18 with S16, `cargo xtask accept blender 13` B19 and B3's
animation, `cargo xtask accept blender 22` B20 with S16 and B21, `cargo xtask accept blender 51` B22); B20 to B22 also by
`tests/test_blender_ext.py` against stand-ins; B2's heartbeat and busy reasons also by
the mailbox crate's tests (`mailbox/src/listener.rs`) and `tests/test_pyd.py`, B5 by `tests/test_pyrun.py`, and the
tools' names and limits against the server's catalog by `tests/test_blender_ext.py`.

- **B1 Listening.** An interactive Blender listens while the extension is enabled and its preference "Listen for AI
  Assistants" is on (the default); `DBMCP_MAILBOX` moves the mailbox (M1). Background Blender (`blender -b`) never
  listens by itself, since timers do not run there: `blender -b [file.blend] --command dbmcp [--max-seconds N]
  [--allow-python]` listens in a blocking loop until N seconds pass or the process is interrupted. When Blender quits
  (`exit_pre`) or the extension is disabled or stops listening, it removes its presence and its empty inbox.
- **B2 Main thread.** A persistent timer (it survives opening another file) every 0.1 s on Blender's main thread
  claims at most one request and runs it there, inside a context override of the largest 3D viewport (else the first
  window) so that context members and operators work as in the UI. Blender is busy (M13) while a render or bake job
  runs (`busy_reason` `render`, `bake`) or a modal operator (a transform, a file browser) runs in any window
  (`modal_operator` with the first such operator's `bl_idname` as Blender gives it, e.g. `TRANSFORM_OT_translate`, or
  for a file browser the operator that opened it, e.g. `WM_OT_open_mainfile`). The operators that only watch a render
  or bake job do not count: they end at the next input event after their job, so a finished render with no mouse
  moving would otherwise look busy for good (measured 2026-12-05). While a tool runs longer than 5 s, a thread of the
  listener rewrites the presence every 5 s, marked busy with `busy_reason` `tool` and the tool's name (M6, as D2), so
  a render does not look like a Blender that ended; it only writes files and never calls Blender's API, which is for
  the main thread only. It gets to run because
  Blender lets other threads run while an operator such as a render runs (a 5.3 s Cycles render left at most 0.26 s
  between beats, measured 2026-12-06 in background Blender 5.3.0; `cargo xtask accept blender 4b` checks it with a
  window; a 90 s Cycles render in a child Blender that kept the CPU at 100% left at most 5.18 s between the
  presences Blender wrote, ten renders each on 2026-12-17 before and after plan item 50); one long call that keeps
  Python's lock would still stop it, and `run_blender_python` asks for short calls. For tests, `DBMCP_PRESENCE_LOG`
  (a file path; unset, nothing is logged) makes the listener append one JSON line per presence it writes (by the
  heartbeat or the host's thread, when, how long it took, the error) and per tool run's start and end, and one per
  heartbeat that woke or waited for the state's lock more than 1 s late; the presence itself does not change. An error in the timer becomes a status line, never an exception that
  would unregister the timer.
- **B3 Reading the scene.** `get_scene_summary` lists the current scene's objects in tree order (roots in scene
  order, then each one's children). `get_object_details` finds `object` by exact name, then by a unique
  case-insensitive match; none or several give `invalid_arguments` listing up to 10 candidates. Names are given whole
  (Blender keeps them under 256 bytes) because tools take them back; other text from the file (custom properties,
  text bodies) is cut at 200 characters, paths at 500, and lists at `max_items` with their total; a custom property's
  value is cut so at every level, its lists and objects at `max_items` entries with a last one saying how many more,
  and a list or object still longer than 1,000 characters of JSON is given as a few words saying its kind and length
  and that `run_blender_python` reads it (DazBlenderBridge keeps its morphs in one: 33 KB of Genesis 9's details
  before plan item 24, still 15 KB at 50 entries). Transforms are as
  Blender stores them (`rotation_euler` in radians, per `rotation_mode`), rounded to 4 decimals. An object's
  `animation` gives its action, drivers, keys, `frames` [first, last] and F-curves (path, index, keys; at most
  `max_items`, with their total); bones' keys are the object's. Its data's own animation (a light's power) is the
  data's `animation`, a mesh's shape keys' is `shape_keys_animation`. Besides what S20 leaves out (`check_scene`'s
  too, B12): `get_scene_summary`'s object rows give `data` only when its name differs from the object's, and the
  result no `shown` count (it is the number of objects listed); `get_object_details` gives `parent_type` only with a
  parent.
- **B4 Viewport.** `capture_viewport` takes the largest 3D viewport of Blender's windows with
  `screen.screenshot_area` (as drawn, header and sidebars included), scales it down so its longer side is at most
  `max_size` (as D4), saves it as JPEG quality 85 or PNG with `imbuf` (no data-block is made), and returns an image
  block, then a text block with sizes, view (`PERSP`, `ORTHO`, `CAMERA`), camera and shading. An all-black capture (25
  sampled pixels at most 8 in every channel) gives `failed`. In background mode, where no window is drawn, it draws
  the largest 3D viewport of the file's windows, else of its other screens, into an off-screen buffer (`gpu.init`,
  `GPUOffScreen.draw_view3d`) with that viewport's own view, shading and overlays, `max_size` on the longer side, in
  the shape of the viewport or, looking through the camera, of its frame; the text block then has `background` true. Not
  drawn: header, sidebars, gizmos, text over the view, a camera's background images, and the grid of an axis-aligned
  view that no window has laid out. Rendered shading with an engine that needs a window (Cycles) is drawn as
  `MATERIAL`, with `notes` saying so. A computer whose GPU cannot draw gives `failed` when Blender notices; without
  any usable GPU Blender itself may crash there (read in its source, not measured).
- **B5 Raw Python.** `run_blender_python` is off at every start of Blender. The user turns it on for the session with
  3D View sidebar > MCP > Allow AI Python (This Session), or with `--allow-python` on the `--command dbmcp` line; the
  setting lives in memory only. While off, it answers `disabled` without running anything (the server's message as
  in D5). When on, the code runs in a fresh namespace holding `bpy`, `C` (`bpy.context`) and `D` (`bpy.data`), inside
  the context override of B2, with what it writes to `sys.stdout` collected. The result is the value of its last
  expression (as JSON when it converts, Blender data-blocks as `{type, name}`, vectors and matrices as lists, else its
  text) and what it printed, each cut at 20,000 characters. Afterwards, failed or not, one undo step named
  `DazBlenderMCP script` holds what it did. Any exception, `SystemExit` included, gives `failed` with its message, line
  and what was printed before it; it never reaches Blender. The client's own per-call approval still applies (S9).
  Code that loads a file (`read_homefile`, `read_factory_settings`, `open_mainfile`, `revert_mainfile`) replaces the
  scene without asking, unsaved changes included, and empties the undo history; the persistent timer of B2 keeps
  listening, but factory settings also reset the preferences, which turns the extension off (measured 2026-12-11 on
  5.2.5 and 5.3.1, plan item 29c). A `load_pre` handler watches for loads while the code runs; after one the result
  has `notes` (a failure's message has them after it): the file open now, whether the file before had unsaved
  changes, that this cannot be undone, and, when the extension stopped listening, that the user must enable it again.
  The tool neither refuses such code nor turns the extension back on (the user's choice).
- **B6 Changing the file.** `create_object`, `set_properties`, `set_keyframes`, `rename_items`, `set_material` and
  `frame_camera` check all their arguments before they change anything, need Object Mode (else `failed`: Edit and
  Sculpt Mode keep the edited data apart; `set_keyframes` also runs in Pose Mode, where animators pose), refuse data
  linked from another file (`invalid_arguments`), find objects as B3 does, and end
  with one undo step named `DazBlenderMCP <tool>` (`ed.undo_push`: operators run from Python push none; background
  mode has no undo history). When a change fails part-way the tool takes back what it had done, so a failed call
  leaves the file as it was and pushes no step. What lies outside the undo step is named in the tool's own rule.
- **B7 Adding objects.** `create_object` makes the data with the data API (no operator) as the Add menu would: a mesh
  at `size` (default 2, the Add menu's size: a cube's edge, a sphere's diameter) with the UV map `UVMap` (cube; UV
  sphere 32 x 16; ico sphere of 2 subdivisions; cylinder and cone of 32 sides; plane; monkey), an empty (plain axes,
  display size `size`/2), a camera (`lens`, default 50 mm) or a light with the Add menu's power (10 W; a sun 1 W/m2)
  unless `energy` is given. Without `name` it gets the Add menu's name (`Cube`, `Sphere`, `Point`...); when the name is
  taken Blender adds a suffix and the result says so. It goes into `collection` (default: the active one), at
  `location` (default: the 3D cursor) with `rotation_degrees` (XYZ Euler); with `parent` it keeps that world position.
  `aim_at` turns a camera, light or empty so its -Z axis looks at the centre of the object's world bounding box, Y up
  (refused for meshes and with `rotation_degrees`). The new object becomes the only selected and the active object,
  unless its collection is excluded from the view layer (said in a note). The result gives its name, type, data,
  collections, parent, world location and rotation in degrees, dimensions, world bounding box and its light or camera
  settings.
- **B8 Properties.** `set_properties` resolves each `path` relative to `object` (the scene without one) with
  `path_resolve`: what comes before the last `.` outside brackets and quotes names a struct, the rest a property of
  it, with an optional `[i]`. Booleans, integers, floats and enums (an identifier; sets of flags are refused) and
  arrays of them can be set; strings (`name`: use `rename_items`), pointers, collections, matrices, custom properties
  and read-only or deprecated properties are refused. An array takes a list of its length, or one item through
  `[i]`. Blender itself checks an enum's identifier when it is set (items may depend on the context: `render.engine`
  lists only `BLENDER_EEVEE` without one, measured 2026-12-06); its error lists the valid identifiers. Objects have two more paths: `parent` (an object's name or null; the object keeps its world
  transform; itself or one of its children is refused) and `hide` (`hide_set`, the eye icon). All changes are checked
  first, then applied in order; one that Blender refuses takes back those before it. Each change reports `before`,
  `after`, the property's `unit`, `after_degrees` for rotations, `requested`, `clamped`, `min` and `max` when Blender's
  limits changed the value, and `shared` when the data it changed (a mesh, a light) has other users, who change too.
- **B9 Renaming.** `rename_items` finds `from` by exact name among the file's own data-blocks of `kind` (default
  `object`). A name not found (with up to 10 similar names), a linked block, a name given twice as `from` or as `to`,
  a name too long for Blender, or one another block of that kind already has is refused before anything is renamed;
  swaps and chains through a name in use are not supported. `dry_run` reports `would_rename` or `unchanged` for each
  and changes nothing. Otherwise each block is renamed with `ID.rename(mode='NEVER')`; a name Blender changed anyway
  takes back the whole call. Only the names change: scripts, drivers and paths that name the old names stay as they
  are.
- **B10 Materials and framing.** `set_material` reuses the file's own material named `material` or creates one (in
  Blender 5 it comes with a Principled BSDF and an output) and sets inputs of the Principled BSDF on the active
  output's Surface: `base_color` and `emission_color` (linear `[r, g, b]`, or `#rrggbb` as sRGB, converted), `metallic`,
  `roughness`, `alpha` (also as a fourth item of `base_color`) and `emission_strength` (set to 1, with a note, when an
  emission colour comes with a strength of 0). The material's viewport display colour, metallic and roughness follow.
  When there is something to set, a material with a setup of its own (no Principled BSDF there) or an input fed by
  another node is refused. Each of `objects` gets the material in a new slot when it has none, in its one slot, or in
  `slot`, which several slots need. The result gives each input before and after, each object's slot, previous
  material and `action` (`added`, `replaced`, `already_assigned`), the material's users and the objects sharing data
  with them. The same call again adds no node and no slot. `frame_camera` turns `camera` (default: the scene camera;
  a light or empty with mode `aim` only) so its -Z axis looks at the centre of the world bounding box of `objects`
  (default: the selected ones), and with mode `frame` (default for a camera) moves it with `camera_fit_coords` so that
  box, grown by `margin`, fills its view at the render's aspect ratio (an orthographic camera gets its scale).
  `set_scene_camera` (default: true for a camera) makes it the scene camera, and then the largest 3D viewport (in
  background mode the one B4 draws) looks through it, outside the undo step.
- **B11 Rendering.** `render_image` renders the scene with `render.render()` in a context that holds the window alone
  (a 3D viewport in the context would render through its own local camera) and saves `Render Result` with
  `save_render`. For that render only it sets the engine (`eevee`, `cycles`, `workbench`; default: the scene's), the
  scene camera (`camera`, default: the scene's; no camera at all is `invalid_arguments`), `width` and `height` (one
  alone keeps the aspect ratio) at 100 %, `samples` (Cycles samples, EEVEE render samples; Workbench has none, said in a
  note), Cycles' time limit to `max_seconds` (5 to 3600, default 20; past about 50 s the call becomes a job, S17) and
  the file format by the extension (PNG RGBA 8 bit,
  JPEG RGB quality 90; the scene's format, colour mode, depth and quality are saved first, as Blender changes the
  colour mode by itself when the format changes); it turns the compositor off when it has enabled File Output nodes, which would write files of
  their own, and the sequencer off when it has strips, each with a note. Everything is put back afterwards, failed or
  not; nothing goes into the undo history. `file` must be an absolute `.png`, `.jpg` or `.jpeg` path without `..` in an
  existing folder; an existing file is refused (Blender would overwrite it without asking). Without `file` the image
  goes to `renders/render-<yyyymmdd-hhmmss>.png` next to the saved `.blend` (an unsaved file needs `file`). EEVEE and
  Workbench have no time limit of their own: the request's deadline applies (M8, M10). The result is a JPEG preview (quality 85, longer
  side at most `preview_size`) in `results/<id>/`, then the file's path, size, seconds, engine, samples, camera, the
  time limit for Cycles and notes. The heartbeat of B2 keeps the presence fresh while it renders.
  Python has no way to stop a render in its own process, so a render on the main thread cannot be stopped (M17). With
  Cycles and a `max_seconds` over 50 (a render that becomes a job; user decision 2026-12-17, plan item 46) the
  render runs in a child Blender instead, which can stop. With the settings above in place the scene is saved as a copy
  (`save_as_mainfile` with `copy`) into `results/<id>/` and the settings are put back at once; the folder needs room
  for the saved file's or the packed images' size plus 512 MB (else `failed`), and images with unsaved changes render
  as they are on disk, said in a note. `<Blender> -b <copy> --python renderchild.py` (the extension's) renders it with
  the user's saved preferences and add-ons (background Blender never listens by itself, B1), `TEMP` and `TMP` in the
  results folder, and saves the file. It reads only the saved preferences, so this session's Cycles compute device
  type and the devices in use, saved or not, go on its command line as JSON and it sets them before rendering; it never
  saves them (background Blender does not write the preferences when it ends; measured on 5.2.6 and 5.3.1,
  2026-12-18), and a type it cannot set leaves the saved ones, said in a note. Its picture has the pixels of the same
  render in Blender's own process; only PNG text fields differ, written by the child (its date, the copy's file name,
  the render time and Cycles' timings). The main thread looks for the request's marker
  `inbox/blender-<pid>/<id>.stop` every 0.1 s. Once it is there, or 240 s past `max_seconds`, it writes `stop` to the
  child's stdin and the child raises SIGINT once: background Blender's own handler makes it a break (a second one ends
  the process), the render returns `CANCELLED` at Cycles' next check, at the end of its current batch, and what it had
  rendered is saved. With adaptive sampling (Blender's default) a batch takes about 1 s on a CPU; without it the
  batches double up to about 37 s (measured on 5.2.6 and 5.3.1, 2026-12-17 and 18; 5.3.1 on a 16-core CPU, OptiX about
  10 s). The render clears a break raised before it starts, so a stop that comes first is raised from `render_pre`,
  and one before the render skips it. The child is ended 55 s after it was asked, and ends by itself when its stdin
  closes (the parent went away). The copy, the child's temporary folder and the marker are removed when it ends. A render stopped this way is not a failure: the result starts with `stopped`
  true, then `file` (null when nothing was saved) and, with a file, its size and the preview as usual, then the
  seconds and the rest, with a note when the child had to be ended or ran past its limit. A marker already there
  before the render means nothing is rendered (`stopped` true, `file` null, `seconds` 0). A child that ends without the
  file is `failed`, with its error or the end of its output.
- **B12 Checking the file.** `check_scene` changes nothing. Each check in `checks` (default: all) gives a `count`, up
  to `max_items` items and `more`: `unused_data`, the file's own data-blocks of the kinds in
  `blender/dazblender_mcp/check.py` with no users and no fake user, which Purge would remove (Blender's `Render Result`
  and `Viewer Node` images left out); `no_material`, objects that draw surfaces (meshes with faces, curves with a bevel
  or extrusion, surfaces, text) with no material slot or only empty ones, and those with some empty slots listed with
  them; `missing_files`, images, libraries, fonts, sounds, movie clips, volumes and cache files that read a file not
  packed into the `.blend` that does not exist (a tiled image by its first tile); `absolute_paths`, the same blocks
  whose path does not start with `//` (with a note when the `.blend` is not saved yet); `unapplied_scale`, objects with
  geometry whose scale differs from 1 by more than 0.0001 on an axis (negative scale marked); `duplicate_names`, the
  file's own objects, materials, meshes and collections whose names end in `.` and three or more digits;
  `non_manifold`, each base mesh once, before modifiers, with its open edges (one face), wire edges (none) and edges
  of three or more faces, leaving out (and listing) meshes over 200,000 vertices or past 2,000,000 in all. Paths are
  cut at 500 characters (B3).
- **B13 Importing from Daz Studio.** `import_daz_package` imports a DazBlenderBridge exchange package with the
  importer of the enabled DazBlenderBridge extension (`dbb_bridge`), as its File > Import > Daz Exchange Package does,
  into a new collection; without the extension the call is `failed`, saying so, and so is it with an extension older
  than DazBlenderBridge 0.2.0 (its `exporter.PLUGIN_VERSION`, compared as dotted numbers; none counts as older),
  telling the user to install Ferry 0.2.0 or later, which installs DazBlenderBridge's Daz scripts and Blender extension
  together. `manifest` is an absolute path without
  `..` of a package's `manifest.json` or of its folder. Before anything changes it refuses as `invalid_arguments` a
  path that does not exist, another file, a folder without `manifest.json`, a manifest that cannot be read or is not
  an exchange package, a `blender_to_daz` package, and a format version the enabled DazBlenderBridge cannot read; and
  as `failed` any mode but Object Mode. `apply_daz_pose`, `subdivision`, `animation` (key a package's animation) and
  `set_timeline` (the scene takes the package's frame rate, frame range and current frame; false re-times the keys to
  the scene's frame rate) are the importer's options, each default true, and so is `set_camera` (DazBlenderBridge
  0.4.0, its plan item 19.1: the package's active camera, else its first, becomes the scene camera and its render
  size the scene's), and `set_world` (0.4.0, its plan item 19.2: the package's Iray environment becomes the scene's
  world, a new `Daz Environment`, and its tone mapper the view exposure; the world it replaces gets a fake user when
  nothing else uses it, its commit dbdaea3), each given only to an importer that takes it (an older one makes no
  cameras, lights or world and refuses them). The package's lights come in always. The importer is called directly, not from an operator (an operator around it crashed Blender 5.3 in some
  sessions, measured 2026-12-06), and one undo step named `DazBlenderMCP import_daz_package` is pushed after it; the
  operators the importer runs add no steps of their own. When the importer fails, every data-block made since the
  call began is removed, the scene settings it may change (Cycles' transparent bounces, EEVEE's ray tracing, the frame
  rate, the frame range and the current frame, the scene camera, the render size and pixel aspect, the world and its
  fake user, the view exposure), the selection and the active object are put back, the call is `failed`
  with the importer's message, and no undo step is added. A package of updates (D11 `update`) poses or adds sliders to
  the figures already in the scene, which the importer finds and checks before changing anything (its `ImportError_`);
  when it fails with another error, the message says the figures it updates may be partly changed instead of that
  nothing was changed. The result gives
  the folder, format version, DazBlenderBridge's version (its `exporter.PLUGIN_VERSION`) and the manifest's
  generator, the new collections, up to 50 new objects (name, type, package id, parent; a camera's or light's package
  id is its camera or light record's, DazBlenderBridge 0.4.0, both objects of a two-sided light having its id; an
  object DazBlenderBridge
  attached to a figure already in the scene, its plan item 12.4, its `attached_to`: that figure's mesh and armature;
  meshes their vertices, faces, shape keys without the basis and modifier types; armatures their
  bones; hair curves their strands) and their total, the numbers of new materials and images and of sliders, the
  animation the importer keyed (its report: frame rate, frames, first and last frame, keys; null without it), the scene
  settings the import changed (before and after), up to 20 warnings and their total, the package's size in MB, seconds
  and the undo step's name (none in background mode, which has no undo history); for a package of updates also
  `update` (`pose` or `sliders`) and `updated`: per figure updated, its package id and what the importer reports of it
  (figure, armature, and what it set or added), text clipped and lists and objects at most 50 items, three levels deep.
- **B14 Sending to Daz Studio.** `export_to_daz` writes a DazBlenderBridge exchange package for Daz Studio with the
  exporter of the enabled DazBlenderBridge extension, as its Send to Daz does; without the extension, or with one older
  than 0.2.0 (B13), the call is `failed`, saying so. `content_dir` (required, no default, except for cameras alone) is an absolute path
  without `..` of an existing Daz content directory: morph, pose and texture files go into it where Daz Studio looks for them (DazBlenderBridge's
  `format/SPEC.md`); the tool's description tells the model to take one that Daz Studio's `get_app_info` lists, and
  not the user's main library unless the user asks. A call is one of three kinds. Without `figure`, `object` (default:
  the active object) is a figure imported from Daz Studio (B13) and the call sends the named `shape_keys` as morphs,
  with `pose` its pose and slider values as a pose preset (`pose_name`), and with `bake_detail` what is sculpted on its
  Multires modifier above the base level as displacement maps of `map_size` pixels; at least one of the three is
  required. With DazBlenderBridge 0.4.0 (its plan item 21.2c) such a call also sends the figure's shape as a shape
  preset, before the pose, when shape sliders differ from what Daz Studio sent (the exporter's `plan_export` decides,
  for any call on a figure with an armature). Once the package is written its `shape_sent` notes on the armature that
  Daz Studio has that shape, so the next call does not send it again and Daz Studio's pose updates for it are not
  refused; an exporter without `shape_sent` is not asked, and a warning says the shape goes again, as it does when
  noting fails. `animation` (with `pose`, default false) has the pose preset keyed at every frame from `frame_start` to
  `frame_end` (by default the scene's frame range, its preview range when that is on) and the manifest given a
  timeline (frame rate, first frame, frame count, current frame; exchange format 0.10's "Animation"); the exporter sets
  each frame and ends at the one it was at. `frame_start` or `frame_end` without `animation`, and `animation` without
  `pose`, are `invalid_arguments`. `cameras` (plan item 34), names of camera objects (each sent once; another object is
  `invalid_arguments`), go along with such a call (`plan_export`'s `cameras`, keyed over the same frames with
  `animation`). Without `shape_keys`, `pose` or `bake_detail`, `cameras` makes the third kind: a package of cameras
  only (`plan_cameras`, DazBlenderBridge's plan item 19.3), which takes `folder` (required), `animation`,
  `frame_start` and `frame_end` (`animation` keys what Daz Studio can key of each camera, and the manifest gets a
  timeline when one changes), `content_dir` (optional, unused but for the check below), and no other option. Cameras need
  DazBlenderBridge 0.4.0 or later (its exporter has `plan_cameras` and `plan_export` takes `cameras`): an older one is
  `failed` before anything is planned, sending the user to Ferry 0.4.0 or later. Cameras never go with clothing. With `figure`, `object` is a mesh made in Blender, sent as clothing for that figure, fitted in Daz Studio by
  the Transfer Utility (`projection`) and saved as a Daz asset unless `save_clothing` is false. Clothing also takes
  `smoothing`, the fitted item's mesh smoothing modifier (true, the default, gives the exporter's own default, which is
  what Daz's own clothing has: `base_shape_matching`, 2 iterations, colliding with the figure, 3 collision iterations;
  false gives none; an object of `type`, `iterations`, `collide` and `collision_iterations` changes those fields of
  that default), `face_groups` (`figure`, the default: the Transfer Utility gives the item the figure's regions, as
  Daz's own clothing has; `blender` keeps the item's own face group, named after the object, and a click on the item
  then selects the item, not a bone) and `content_type` (`Follower/
  Wardrobe`, the default, or a type under it, such as `Follower/Wardrobe/Shirt`), written into the package's clothing
  asset (DazBlenderBridge's `format/SPEC.md` "Clothing"). Only those given go to the exporter, whose defaults apply
  otherwise; they need DazBlenderBridge 0.4.0 or later (its `plan_clothing` takes them, looked up in its signature),
  and one given to an older one is `failed`, sending the user to Ferry 0.4.0 or later. An option of the other
  kind is `invalid_arguments`. `folder`, the package's own folder (manifest, meshes, loaders), follows D11's rules (a
  new folder in an existing one, or an empty folder); without it the package goes to `to-daz/<name>-<yyyymmdd-hhmmss>`
  in the package the figure was imported from (`-2` and on when taken), and `folder` is required when there is none.
  It must be outside `content_dir`. Before anything is written it refuses as `invalid_arguments` what the exporter
  refuses (its `ExportError_`, `ClothingError` and `DsonError`, such as shape keys whose vertex count is not the
  figure's), and files that already exist in `content_dir` (with clothing's saved `.duf` and its
  `data/DazBlenderBridge/Clothing/<name>` folder), listing up to 10, unless `replace` is true; any mode but Object Mode
  is `failed`. The exporter plans every file before any is written (`plan_export` or `plan_clothing`, then
  `write_export`; `plan_cameras` for cameras alone). The call changes nothing in the scene and pushes no undo step: every pose channel of the figure is
  then set back exactly as it was, a safety net for the exporter's bake (one that puts the pose back through each
  bone's matrix rounds the last digits of the channels and of the shape keys they drive, as DazBlenderBridge's did
  before its commit `048b389`). An exception while writing is
  `failed` naming both folders, which may hold what was written. The result gives `manifest` (the path
  `load_from_blender`, D12, takes), the folder, the content directory, the format version, DazBlenderBridge's version,
  the kind, object and
  figure, up to 50 assets (type, name, target, file relative to the content directory, a morph's value, clothing's saved
  file and, with DazBlenderBridge 0.4.0, its `smoothing`, `face_groups` and `content_type` as the manifest has them,
  a map's material) and their total, the number of files written, up to 20 files replaced and their total, the
  exporter's slider report, the animation (the timeline and whether the figure's own movement is in it; null without
  it), the bake (maps, level, size, largest displacement in cm, seconds), the shape when one went (`shape`: how many
  sliders and up to 50 of them with their values), the cameras when `cameras` was given (up to 50, with the package id
  D12's result names them by, name, label and whether animated, and their total), up to 20 warnings and
  their total (with sculpting on a Multires modifier that `shape_keys` does not send, shape sliders a preset cannot
  name, which keep their value in Daz Studio, and the exporter's camera warnings, last), seconds and the next step.
- **B15 World.** `set_world` sets the scene's world as one undo step (B6, Object Mode): `color` (as B10's colors,
  without alpha), or `hdri`, an absolute path without `..` of an existing file or the name of one of Blender's own
  studio light HDRIs in its `datafiles/studiolights/world` (`city`, `courtyard`, `forest`, `interior`, `night`,
  `studio`, `sunrise`, `sunset`), and `strength`, `rotation_degrees` (the HDRI's turn around Z, through a Mapping
  node) and `visible_to_camera` (`cycles_visibility.camera`: EEVEE ignores it, measured 2026-12-07 in 5.2.5 and 5.3.0;
  there `render.film_transparent` hides the world). Nothing, both `color` and `hdri`, or a turn without an HDRI is
  `invalid_arguments`, and so is a file Blender cannot read, which is loaded before anything changes. A world is
  changed in place only when it is the file's own, used by no other scene, not animated, and has the plain setup:
  nothing but one World Output whose Surface is a Background, whose Color may come from an Environment Texture fed by
  a Mapping and a Texture Coordinate. Otherwise (or when the scene has none) the scene gets a new world (`World`, with
  Blender's Background and Output), and the old one is left as it is, with a fake user when this scene was its only
  user, said in a note; such a call needs `color` or `hdri`, else it is `invalid_arguments` saying why. A color
  removes the HDRI's nodes (the image stays in the file until it is saved) and sets the viewport's world color too;
  an HDRI loads the image (`check_existing`, so the same file is not loaded twice) and adds the missing nodes. The
  result gives the world before and after (mode, color or HDRI path and image, strength, turn, camera visibility),
  whether it is new, and notes.
- **B16 Exporting.** `export_file` writes `objects` (default: the visible selected ones) with, unless
  `include_children` is false, their visible children (hidden ones are named in a note: exporters leave out hidden
  objects even when selected, so a named hidden object is `invalid_arguments`) to `file`, an absolute path without
  `..` in an existing folder whose extension picks the exporter: `.fbx` (`export_scene.fbx`), `.glb` and `.gltf`
  (`export_scene.gltf` as GLB or GLTF_SEPARATE), `.obj` (`wm.obj_export`), `.usd`, `.usda`, `.usdc`, `.usdz`
  (`wm.usd_export`), all with their "selected only" option, inside the context override of B2 (they run in background
  mode too). `options` are passed to the exporter after a check against its RNA: booleans, integers and floats within
  its hard limits, enum identifiers (a list for a set of flags); anything else, strings (paths, names), hidden
  properties, `filter_*` and what the tool sets or would write elsewhere, pick other objects, write several files or
  run another program (`files.FIXED` in the extension, such as `batch_mode`, `export_texture_dir`,
  `export_use_gltfpack`, `overwrite_textures`) is `invalid_arguments` listing the exporter's usable options, and so is
  `path_mode` COPY, which copies textures next to the file, except FBX's with `embed_textures`. The files it would
  write are the file, an `.obj`'s `.mtl` (with materials) and a `.gltf`'s `.bin` and textures (named by a trial
  export into a temporary folder when the folder already holds image files); USD writes its textures into
  `textures/` but never over existing ones (`overwrite_textures` false), and the rest is one file. Any of them that
  exists is `invalid_arguments` unless `replace` is true, and then the call needs confirmation (S16; the fingerprint
  holds the files' sizes and times, the objects and the options). The selection and active object are set for the
  export and put back afterwards, failed or not; the scene is otherwise unchanged and no undo step is pushed. The
  result gives the file, format, exporter, objects (up to 50) and their number, every file in the folder and its
  `textures/` that is new or changed afterwards, with sizes, those that existed before, seconds and notes.
- **B17 Saving.** `save_file` saves the `.blend` with `wm.save_as_mainfile` to `file` (an absolute `.blend` path
  without `..` in an existing folder; Save As, so the open file becomes that one, or with `copy` true Save Copy,
  which leaves it as it was) or, without `file`, where it is (a file never saved is then `invalid_arguments`). A file
  that exists, the open one included, is overwritten only after confirmation (S16; the preview gives its size and
  time, whether it is the open file, whether there are unsaved changes and the `.blend1` backup Blender keeps when its
  Save Versions preference is above 0; the fingerprint holds the file's size and time, the open file and `copy`); a
  new file is written at once. The result gives the file, its size, whether it was overwritten, `copy`, the open file
  afterwards, the backup and seconds. Saving is not an undo step.
- **B18 Deleting.** `delete_objects` deletes `objects` (found as B3 does) and, unless `include_children` is false,
  all their children, in Object Mode (B6); linked objects are `invalid_arguments`. Every call needs confirmation
  (S16): the preview lists what goes (name, type, parent; up to 50) and its number, the children that stay (without
  `include_children`: they lose their parent and keep their place in the world), data the deleted objects alone used
  (Blender drops it when the file is saved), other objects whose modifiers or constraints point at them, whether the
  scene camera goes, other scenes the objects are in, and a note that undoing a deletion can crash Blender 5.2 and
  5.3 in a reopened file (Blender bug #167406, not fixed in 5.2.6 or 5.3.1), so save first. The fingerprint holds the
  file, the scene, and the names and `session_uid` of the objects that go and the children that stay. Confirmed, it
  unparents the children that stay, removes the objects with `bpy.data.objects.remove` (children first), and pushes
  one undo step named `DazBlenderMCP delete_objects`. The result is the preview with `deleted` and `count`.
- **B19 Keyframes.** `set_keyframes` (B6, in Object or Pose Mode) names each property of `keys` as B8 resolves it
  (`object`, none: the scene; a `path` with an optional `[i]`). It must be animatable (`is_animatable`: `parent` and
  `hide` are not, `hide_viewport` and `hide_render` are), and its data-block and that one's action editable; one
  property named twice is `invalid_arguments`. `remove` [first, last] deletes its F-curves' keys in that range of
  frames, and an F-curve left without keys; then each of `values` (checked as B8 checks a value: a list for a whole
  array, one value for `[i]`) is set and keyed at its frame of `frames` (lists of the same length, each frame once)
  with `keyframe_insert` on the property's own struct, which makes the data-block's action, slot and F-curve when
  there are none: an object's and its bones' keys go to the object's action, a shape key's to its Key's, a light's
  power to the light's. `interpolation` (`bezier`, `linear`, `constant`) is set on the new keys (default: the
  preference for new keys, Bezier in a factory setup). `timeline` is applied first: `render.fps` (with `fps_base` 1),
  `frame_start` and `frame_end` in an order that does not make Blender push one to the other, `frame_current`; keys
  stay on their frames when the rate changes. At most 1,000 keys in one call, frames 0 to 1,048,574. Afterwards
  `frame_set` evaluates the scene at the current frame; one undo takes it all back, the current frame included
  (measured in 5.2.5 and 5.3.0). When a step fails, the keys, F-curves, new actions, values and
  the timeline are put back and no undo step is pushed. The result gives per item `removed`; `keyed` (`frame`;
  `before` and `after`, the value at that frame from its F-curves, else the property's own; `requested` when Blender's
  limits changed it; `after_degrees` for rotations); `unit`; its F-curves' `keys` and `frames` [first, last]; and
  `shared` when the action has other users, who change too. With a timeline it gives `timeline.before` and `after`
  (fps, range, frame).
- **B20 Modifiers.** `set_modifiers` (B6, Object Mode) makes `changes` (1 to 32) on the modifier stack of `object`
  (found as B3 says), in order: `add` (`type`, one of Blender's modifier type identifiers but `PARTICLE_SYSTEM`;
  `modifier`, the new name, by default the type's name made unique as Blender does; `settings`; `index`), `set`
  (`modifier`, `settings`), `remove` (`modifier`), `move` (`modifier`, `index` among the modifiers left by then) and
  `apply` (`modifier`). Before anything changes, every change is checked against the stack as the changes before it
  leave it: an unknown op, a key the op does not take or a missing one, an unknown type or modifier, a name in use,
  removed earlier in the call or held by the copy an earlier apply keeps, and an index past the end are
  `invalid_arguments`. A setting names an RNA property of the modifier and is checked as B8 checks a value (booleans,
  numbers within the hard limits, enum identifiers or a list of them for a set of flags, strings that are not paths,
  arrays); a pointer to an object takes its name (found as B3
  says) or null; the name, other pointers and read-only, deprecated or path properties are `invalid_arguments`; the
  settings of a modifier the call adds are checked once it exists. When a change fails, those before it are taken back
  in reverse (added modifiers removed, settings and positions put back; removed modifiers, which stay in the stack
  switched off until the call ends, switched back on), so the call changes nothing and pushes no undo step; otherwise
  it is one undo step named `DazBlenderMCP set_modifiers`. `apply` runs Blender's `object.modifier_apply` in a context
  override holding the object: that one modifier's result, computed from the mesh without the modifiers above it, is
  written into the mesh and the modifier removed. It needs a mesh of this file without shape keys (Blender refuses
  them, and every figure from Daz Studio has them), used by this object alone and in the view layer; anything else is
  `invalid_arguments` before any preview, saying why. An apply that other changes follow keeps a copy of the mesh
  (`Mesh.copy`) and of the modifier (`object.modifier_copy`, switched off) until the call ends, so a later failure
  puts both back (the mesh under its own name, through `user_remap`); a modifier Blender cannot copy is `failed`,
  telling the model to make that apply the last change. A call with an `apply` needs confirmation (S16; the preview
  gives the object, its mesh's vertices and faces, and each modifier to apply with its type and whether it is first;
  the fingerprint holds the file, the object and its mesh with their `session_uid`, the mesh's counts and every
  modifier with its settings, without read-only values and the panel's own state); other calls run at once (S9). The
  result gives the stack before and after (name, type, `show_viewport`, `show_render`), each change (an add's
  settings, a set's `before` and `after`, a move's `from` and `to`, an apply's vertices and faces before and after),
  and notes (an applied modifier that was not first).
- **B21 Shader nodes.** `edit_shader` finds `material` by exact name, else by a unique case-insensitive match (the
  file's own before a linked one). Without `ops` it changes nothing, in any mode, and gives the objects with the
  material in a slot (up to 20) and their number, the library it is linked from, its nodes (up to 200: name,
  `bl_idname` as `type`, label, location, the values of its available unlinked inputs, and its own settings,
  data-blocks by name, an image with its file), its links (up to 500; sockets by name, or by identifier where a node
  has two of that name; `muted`, and `valid` false when so) and the totals. With `ops` (1 to 64; B6, Object Mode) it
  patches the node tree: `add` (`node`, the new node's name; `type`, one of the 45 `bl_idname`s in the extension's
  `shader.NODES`: BSDFs, textures, colour, vector and converter nodes, inputs and the Material Output; no groups,
  scripts or IES), `remove` (`node`), `set_input` (`node`, `socket`, `value`, checked as B8 checks a value, a colour
  also as B10's colours; a shader input or one fed by a link is `invalid_arguments`), `set_property` (`node`,
  `property`, `value`, checked as B20 checks a setting; `image` takes an absolute path without `..` of an existing
  file, loaded with `check_existing`, or null; a Script node's settings are refused), and `link` and `unlink` (`from`,
  `to`: [node, socket]; a link replaces what fed that input; a shader output into another kind of input, a node
  feeding itself and a loop are refused; `unlink` takes either or both). Nodes are found by name (exact, else a unique
  case-insensitive match), sockets by identifier, else by name among the available ones. An unknown op or key, a
  missing key, a node `add` does not make and a file Blender cannot read are `invalid_arguments` before anything is
  tried (images are loaded first, and removed again when the call fails). Every op is then tried on a copy of the
  material (`Material.copy`, which keeps the node names), which is removed afterwards; when one fails there the call is
  `invalid_arguments` naming it and the material is untouched. Only then are the ops made on the material itself;
  removed nodes stay, unlinked, until all of them worked, so a failure there still takes everything back. A material
  linked from a library or a library override is `invalid_arguments`; one in slots of several objects only with
  `allow_shared` true (they all change, said in a note). One undo step named `DazBlenderMCP edit_shader`. The result
  gives each op's outcome (`before` and `after` for sets, `requested` when the socket's limits changed the value,
  links replaced or removed), the node and link totals, and notes, among them a warning, not a refusal, when the
  active Material Output has nothing on Surface (the material renders black).
- **B22 Motion files.** `apply_motion` keys a motion file onto a figure DazBlenderBridge imported (B13) with the
  `motion` module of the enabled DazBlenderBridge extension (its plan item 27): without the extension, or with one
  older than 0.2.0, the call is `failed` as B13 says, and so is it when the extension has no `motion` module or the
  module lacks one of `load_motion`, `match_bones`, `mapping_of`, `apply_motion`, `figure_of` and `MotionError`
  (looked up by name, not by version). `file` is an absolute path without `..` of an existing `.bvh` or `.fbx` file;
  `figure` (found as B3 does) is the figure's armature, a mesh parented to it or a Rigify rig that poses it (the
  module's `figure_of`); `frame_start` and `frame_end` are whole frames, the first not after the last, each by
  default from the motion's own keys. These, a figure or action linked from a library, and any mode but Object Mode
  (`failed`) are refused before anything changes. The file is read with Blender's own importer (`load_motion`) and
  its bones matched by name (`match_bones`, `mapping_of`); then `bones` ([motion bone, figure bone] pairs, figure "" for none) is
  laid over the matches: each name a bone of the motion or of the figure, a figure bone given to one motion bone only,
  and a motion bone that had it before loses it; a refused `bones` is `invalid_arguments` and takes back what the file
  brought. With `preview` nothing is keyed: the call reports the matches and the file's warnings and removes what the
  file brought. Otherwise the module's `apply_motion` keys the figure (`in_place` keeps only the hips' up and down
  movement; one linear key per frame, replacing the figure's keys in that range; onto its Rigify rig's controls when
  it has one; the scene's frame range becomes the motion's); then the motion's armature, its action and whatever else
  the file brought are removed, the selection and the active object put back, and one undo step named `DazBlenderMCP
  apply_motion` is pushed. When a step fails, the F-curves of the figure and of the Rigify rigs that pose it (keys and
  mutes; curves made since are removed, an action made since too), their pose channels and rotation modes, every
  data-block made since the call began, the scene settings B13 lists, the selection and the active object are put
  back, the call is `failed` with the module's message, and no undo step is added. The result gives the file, the
  figure, DazBlenderBridge's version, the motion's and the figure's kinds, up to 50 of the bones used ({motion bone:
  figure bone}) and their total, the motion bones the module's tables do not know, the canonical bones the motion or
  the figure lacks and the figure bones Daz's formulas turn, which are never keyed; with `preview` also `preview`
  true; otherwise the number of frames, the first and last frame, the bones keyed, the twist bones, the keys written,
  `replaced_keys` (the keys the figure and its rigs had from the first to the last frame on curves whose keys there
  changed), `in_place`, the scene settings it changed (before and after), the Rigify transfer's report when it ran,
  up to 20 warnings and their total, seconds and the undo step's name (none in background mode).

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
| `busy_reason` | BusyReason\|null | no | | Why it is busy (M13); null when it is not, or cannot tell. Absent from programs older than plan item 21. |
| `tools` | array<string> | yes | | The tools it runs (M15). |

### BusyReason

Writers give only the kinds and details below, within the limits of M13; readers accept other kinds (shown as they
are) and longer texts (cut to the limits), so a newer program's presence stays readable (M3).

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `kind` | string | yes | | Daz Studio (D2): `dialog`, `popup`, `cursor`, `progress`, `render`, `loading`, `tool`. Blender (B2): `render`, `bake`, `modal_operator`, `tool`. |
| `title` | string | no | | A `dialog`'s window title; at most 200 characters. |
| `text` | string | no | | A `dialog`'s text, plain, one line per label; at most 500 characters. |
| `buttons` | array<string> | no | | A `dialog`'s visible, enabled buttons, `&` markers removed; at most 10 of at most 60 characters. |
| `operator` | string | no | | A `modal_operator`'s `bl_idname`; at most 100 characters. |
| `tool` | string | no | | For `tool`: the tool that runs; at most 100 characters. |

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
