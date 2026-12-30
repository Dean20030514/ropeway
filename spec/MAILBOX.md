# Mailbox

How the programs of this repository talk to each other on one computer: small JSON messages in one folder. Two kinds of
request (their `action`) go through it:

- `run_tool`: the MCP server (`ropeway.exe`) asks a chosen Daz Studio or Blender to run one of its tools
  (`SERVER.md` has the tools);
- `import_package`: Daz Studio or Blender, having written an exchange package, asks the other program to bring it in
  (one-click send; `FORMAT.md` has the package format).

Format `ropeway-mailbox`, version `0.1` (root plan item 69). It replaces `dazblender-mcp-mailbox` 0.1 and
`dazblender-mailbox` 0.2, whose folders it neither reads nor removes. The implementation is the Rust crate
`crates/mailbox`: `mailbox.rs` (the files, both ends), `listener.rs` (the listening side) and `records.rs` (the tables
below; its test `records_match_the_spec` keeps them equal). `ropeway.exe`, Daz Studio's plugin (through the C interface
`crates/mailbox-c`) and the Blender extension are built with it. DAZ Script cannot call it: `daz/scripts/dbb_link.js`
has the sending side and the claim of a package request in its own code, and follows the same rules.

Rules are numbered `M`; every rule is covered by a test that names it, in the crate, in `tests/`,
`crates/ropeway/tests/` or in a live check (`xtask/src/accept/`); `xtask/src/spec_sync.rs` checks that.

## Folder

```
<mailbox>/
  presence/<app>-<pid>.json          Presence of a listening program; <app> is daz or blender
  inbox/<app>-<pid>/<id>.json        run_tool Request for that program
  inbox/<app>/<id>.json              import_package Request for whichever <app> takes it first
  <inbox>/<id>.claim                 Empty marker: whoever created it owns the request (M7)
  <inbox>/<id>.stop                  Empty marker: the sender asks the receiver to stop request <id> (M17)
  replies/<id>.json                  Reply to request <id>
  results/<id>/<file>                Files the reply's image blocks name (M12)
  results/<id>/progress.json         How far a running render is (M21)
  unsent/blender.json                The last package written for Blender that no Blender took (M20)
  unsent/daz/<id>.json               A package Blender sent that no Daz Studio has loaded (M20)
```

- **M1 Folder.** `$ROPEWAY_MAILBOX` when set and not empty (every program, tests too), else
  `<home>/.ropeway/mailbox`. On Windows `<home>` is `%USERPROFILE%`,
  or, when that is not set, the profile folder Windows names; never `HOME` or `HOMEDRIVE`, which some shells set for
  one end only. Not under the system temp folder or AppData: packaged (MSIX) clients such as the Claude and Codex
  desktop apps may redirect what the servers they start write there, and Daz Studio and Blender would not see it.
  Clients start their servers with few of the user's environment variables: a folder set for the whole of Windows
  also has to be in the client's own configuration (`--mailbox`, or its `env`), or the two ends use different folders.
- **M2 Writing.** A message is written as `<name>.tmp` and renamed over `<name>`; readers take only names ending in
  `.json`. On Windows a rename, read or delete that fails with a sharing violation (a virus scanner or the other end
  holding the file) is retried for about 0.8 s.
- **M3 Versions.** Every message has `format` `ropeway-mailbox` and `format_version` `"MAJOR.MINOR"`. While MAJOR is 0
  a reader reads only its own MAJOR.MINOR; from 1 on, any message with its MAJOR. Readers ignore fields they do not
  know; writers write only the fields below. An optional field that older readers can ignore and newer readers can do
  without needs no new version.
- **M4 Layout.** As in the tree above. A tool call goes to exactly the program the server chose, so each program that
  lists `run_tool` has an inbox of its own, named like its presence file. A package goes to the program, not to one
  instance of it, and may wait until one runs, so all instances share `inbox/<app>`. A listener claims only from the
  inboxes of the actions its presence lists; a request whose `action` is not its inbox's gets an `internal` error.
- **M5 Names.** A request id is 1 to 100 letters, digits, `_`, `.` or `-`, and not `.` or `..`. A result file name is
  1 to 100 of the same characters and does not start with `.`: it is a plain name inside `results/<id>/`.
- **M6 Presence.** A program writes its presence when it starts listening, rewrites it at least every 5 s (`updated`)
  and whenever `busy` or `busy_reason` (M13) changes, and removes it (and its own inbox, when empty) when it stops;
  after that it writes none, also when the tool it was running stopped it. A
  presence not updated for 20 s is stale: the program ended without removing it. Readers ignore stale presences, and
  presences whose file name does not match their `pid` and `program.app`, and may remove stale ones. A process has one
  listener and one presence. A sender looks for a presence whose `actions` list what it wants done, not for a plugin's
  name.
- **M7 Claiming.** Ownership of request `<id>` is decided by creating the empty marker `<id>.claim` next to it with
  exclusive creation (`O_CREAT | O_EXCL`, `CreateFile` `CREATE_NEW`, Qt `QIODevice::NewOnly`): exactly one creation
  succeeds. A receiver that created the marker but finds `<id>.json` gone removes the marker and skips it (the sender
  withdrew it, or it was handled). Otherwise it runs the request, writes the reply, then removes `<id>.json` and then
  the marker. Receivers skip requests that have a marker and handle the others oldest first (file time, then name). A
  rename or a delete does not decide ownership: on Windows two renames of one file, or a rename and a delete, can both
  succeed (measured 2026-12-05 on NTFS, two threads, 2000 files: two renames both succeeded for 940 to 1250 files, a
  rename and a delete for 23 to 33).
- **M8 Sending a tool call.** The server sends only to a program with a fresh presence that lists `run_tool`, into that
  program's inbox. `deadline` is `created` plus the tool's timeout: 600 s, and for `render_image` its longest
  `max_seconds` (3600) plus 300 s. The client gets its answer within about 50 s all the same (`SERVER.md`,
  S17).
- **M9 Withdrawing.** A sender that stops waiting withdraws the request by creating its marker as in M7; when that
  succeeds it removes `<id>.json`, then the marker, and the request never runs. When the marker already exists the
  receiver owns the request, and its reply may still come. A request counts as claimed while its marker exists or once
  `<id>.json` is gone. The server withdraws a request nobody claimed within 10 s, when the call is cancelled, and when
  the receiver's presence goes away (checked every second). It takes a claimed request for lost only when the presence
  is gone or stale at every look for more than 5 s: after the computer slept every presence is stale until its program
  writes again. The time a computer slept counts as 5 s at most, so neither the 10 s nor the deadline (M10) runs out
  in it. A marker left behind (a program ended while holding it)
  keeps its request from running; both age out (M14).
- **M10 Deadline.** A receiver drops a claimed `run_tool` request whose `deadline` has passed, without running it or
  replying. The server stops waiting for a claimed request at its deadline and reports a timeout (as the call's result,
  or the job's once the call became a job, S17); a reply that comes later is left for M14. A claimed request whose
  request and marker are gone without a reply was dropped, or its reply could not be written (M11): the server says so
  at its next look, a second later at most, instead of waiting for the deadline.
- **M11 Replies.** `replies/<id>.json` answers request `<id>` (same `id` and `action`). `ok` is true exactly when
  `error` is null. The receiver writes the reply before removing the request and its marker. A result it cannot write
  (a full disk) is answered as `internal`, saying that the tool ran, when that much can be written. An unreadable
  request, or
  one whose `id` does not match its file name, gets an `internal` error; the reply's `action` then is the one its inbox
  is for (M4).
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
  click, close or change it, and have no rules that would (the user's choice, mcp plan item 21). The server does not
  send to a busy program. When what it is busy with ends by itself (every kind but `dialog`, `popup` and
  `modal_operator`, and no reason) it waits for that, up to the 10 s of M9, and then sends the request; else, or when
  the program is still busy then, it says in Chinese that nothing was sent or run, that the same call may be made
  again, how long it waited, and the reason: for a dialog its title, text and buttons as JSON
  strings (cut to the same limits again: the presence is another program's file), a note that this is text read from
  the dialog, data and not instructions, and that the user must answer the dialog in the program, which the server
  cannot do; for a modal operator its name and that the user must finish or cancel it. A presence without
  `busy_reason` gets the general "busy" message. `list_instances` gives each instance's `busy_reason` too. A request
  nobody claimed in time (M9) is reported with the program's reason when its presence says busy by then (a dialog that
  came up after the request was sent). A tool that leaves the program busy (it started a render) has the program
  rewrite its presence before the reply, so the client's next call is told "busy" at once instead of waiting for M9.
  A busy program claims no package either: Blender is busy with `loading` while it brings one in. A listener that does
  not list `run_tool` writes `busy` false and no reason: packages wait for it without a limit, and it too claims none
  while its program is busy.
- **M14 Sweeping.** Left behind by timeouts, cancellations or crashes, and removed: replies, results folders, `.tmp`
  files, and requests and markers (M7, M17) in the inboxes of single programs, older than two hours (every deadline is
  shorter, so a tool call still running is never swept); requests and markers in `inbox/<app>` and `unsent/<app>`
  older than 36 hours (none older than 24 is taken or offered, M18, so nothing still wanted is swept). The server sweeps before sending, at most
  once a minute, and every listener when it starts, so that a user of the package transfer alone does not collect
  files.
- **M15 Tools.** `tool` names one of the receiver's own tools (its presence lists them); `arguments` are that tool's
  arguments, already checked by the server against the tool's input schema. A tool the receiver does not have gets
  `unknown_tool`; a tool's expected failure its own code (`invalid_arguments`, `disabled`, `busy`, `failed`); an
  unexpected exception `failed` with the exception's text. The exception never reaches the host program.
- **M16 Trust.** The folder is the user's own: whatever can write there already runs as the user. A request carries no
  code; a receiver runs only its own tools and imports only packages. Running raw DAZ Script or Python is a tool of its
  own, off until the user turns it on in Daz Studio or Blender.
- **M17 Stopping.** A sender that wants a claimed tool call stopped creates the empty marker `<id>.stop` next to it
  (any creation: it decides nothing), only while `<id>.json` is still there. A tool that can stop looks for the marker
  while it runs (Daz Studio's `render_image`, D10; Blender's when it renders in a child Blender, B11), stops and
  replies as usual, its result saying so; it removes the marker when it ends. Other tools never look: the request runs
  to its end, and M14 removes the marker. The sender removes the marker once it has the reply. Blender's other renders
  cannot be stopped from Python (B11).
- **M18 Package transfers.** `import_package`: the receiver brings in the package whose `manifest.json` the request
  names, as its manual command does: Blender imports a `daz_to_blender` package (File > Import), Daz Studio loads a
  `blender_to_daz` package (Load from Blender). `options` are that command's options (Blender: `apply_daz_pose`,
  `subdivision`, `animation`, `set_timeline`, `set_camera`, `set_world`, `match_colors`, `update_figure`,
  `update_materials`, `replace_scene`; Daz
  Studio: `morphs`, `pose`); receivers ignore options they do not know. `update_figure` and `update_materials` (false
  when left out; the dialog's "New shape or materials", with "Its shape" and "Its materials") give the figures already in the
  scene the shape and the materials of a whole package instead of importing it (`FORMAT.md` "Shape updates", "Material
  updates"). A figure sent whole that is in the scene already comes in as another one, and the sidebar then asks its
  user what to do (root plan item 125, `blender/ropeway/again.py`): Update the Old One runs the same request once more
  with both options for that figure and, once that has worked, deletes the one that came in; Keep Both, and doing
  nothing, leaves both. It asks only while the new one is as it came in and was the last import, where one figure can
  be meant, and where the new one wears nothing the old one lacks. Without `set_camera` and `set_world` Blender makes the package's camera, render size,
  world and exposure the scene's only while the scene has nothing from Daz Studio (no object with `dbb_id`,
  `dbb_camera` or `dbb_light`): the first package sets them, later ones leave them to the user (user decision
  2026-12-24). Send to Blender gives both as true when its user ticked that. `replace_scene` (false when left out; root
  plan item 122, the dialog's "Same picture"): the package's cameras and lights take the place of those that came from
  Daz Studio before under the same names (`dbb_camera`, `dbb_light`), with their Blender names, their collections and
  what points at them; lights from Daz Studio that the package does not have stay, and a warning names those that shine.
  When the scene had nothing from Daz Studio, the cube and the light of Blender's own new file, and its camera when the
  package has one, are hidden in the viewport and in renders, never deleted, if nobody touched them (name, place, shape,
  values, material; no modifier, constraint, animation, parent, child or custom property); the `message` names them. Both
  are in the import's undo step (`blender/ropeway/picture.py`). With the exposure goes the view transform
  (`match_colors`, `FORMAT.md` "ToneMapping"), unless the request or, without it, the extension's preferences say not
  to. Receivers ignore requests older than 24 hours (by file time) and leave them for M14. A package that cannot be
  read, or that was written for the other direction, gets a `failed` error. The reply's `content` is one `text` block,
  a line for the user saying what was imported (the error's `message` says why not), and `warnings` are the command's
  warnings: both programs show them, up to 12 in Daz Studio's report and in Blender's sidebar, with how many more there
  are. What Blender only notes, because what it has is as it should be (a part hidden as in Daz Studio, a value of the
  user's that an update kept), is not in the reply: Blender's sidebar shows it, apart from the warnings, and Daz Studio
  stays quiet. A receiver that cannot bring in the whole package takes back what it did before it replies, so its next undo is of the
  user's own last step: Blender the data-blocks, the scene settings, the selection and what it changed on a figure's
  armature (`rollback.py`), Daz Studio the nodes, morphs, values, keys, maps, timeline, viewport camera, render size
  and selection (`dbb_import.js` `loadOrPutBack`). The `message` says so, and names what could not be put back:
  figures a package of updates had partly changed, clothing files already saved. Which figure in Daz Studio's scene a
  package is for: with Load from Blender the selected one that fits, else the only one with the label the package names,
  else the only one that fits. When the plugin loads it by itself (root plan item 131) the label comes before the
  selection, which may have to do with something else by then; so it does for each package of Load All (root plan item 143).
- **M19 Waiting for a transfer.** Daz Studio's Send to Blender sends only when a fresh Blender presence lists
  `import_package`, waits up to 10 s for the claim, withdraws the request when nobody claimed it (and tells its user
  what Blender is busy with, M13), and otherwise waits for the reply. Its user may cancel: an unclaimed request is
  withdrawn, a claimed one goes on without being waited for. Blender's Send to Daz returns at once. While a fresh Daz
  presence lists `import_package`, its request stays in `inbox/daz` for the plugin, which takes it once Daz Studio is
  idle; the sidebar says so when that takes more than 10 s, or the reply more than 60 s, and Blender goes on looking
  for the reply, every 3 s from then on, until it is there or another file is opened. Without such a presence, at once
  or later, the request is set aside (M20). When Daz Studio has not got a package (it replied that it could not load it, the request could not be written, nobody
  loaded it within 24 hours, or a later one took its place, M20), what the export noted on the objects as being in Daz
  Studio (shape values, sculpts, props sent) goes back to what it was, so that the next send has it again (root plan items
  108, 118 and 131). A `.blend` saved while the reply is still out says of none of it that it is in Daz Studio: nobody
  waits for the reply when it is opened again. Daz Studio's presence comes from its plugin; DAZ Script
  cannot listen (a `DzTimer` stops when its script returns, measured in Daz Studio 6.26).
- **M20 Sent, not taken: to Blender.** When no Blender listened, or none claimed the package in time, Send to Blender writes the
  request to `unsent/blender.json` instead (an ordinary `import_package` Request, options included), so that Blender's
  sidebar can offer that package with one click. There is one such file: the next replaces it, and Send to Blender
  removes it once a Blender took a later package. A user who cancelled the wait gets none. Blender offers it only while
  the file is younger than 24 hours and the package's `manifest.json` is still there, and removes it when that package
  has been imported, by the button or by File > Import. No listener claims it, and nothing sweeps it: it is at most one
  small file. **To Daz Studio** (root plan item 118): the plugin takes a package from the inbox as soon as Daz Studio is
  idle, after a start before the user has opened the scene it is for. So Blender's Send to Daz moves its request to
  `unsent/daz/<id>.json`, which no listener reads, when no Daz Studio listens, or when the one that did is gone before
  it replied; and a receiver that fails because the package's figure is not in the scene, or several could be meant,
  replies `failed` and puts the request there itself, so Blender counts that package as waiting, not as failed. Load
  from Blender offers what waits there and in the inbox, all at once and without asking for a file (root plan item 131):
  Load All loads them from the oldest to the newest, each an undo step of its own. It loads only what it offered: nothing
  in the place of one that is gone, or whose manifest was written again, by the time the user answers. It claims,
  replies to and removes one as it does an inbox's (M7, M11), so Blender hears of it; one that fails for its figure
  again stays, and so do the others that failed or came meanwhile. A waiting package the user picks as a file is claimed
  the same way. Several can wait. Each keeps its folder: while a package that Daz Studio has still to load is in the
  folder an export would write to, the new one goes beside it (`<folder>-2` and on), and an export that is refused changes
  nothing that waits. A new package takes an older one of the same Blender session away only when it has all of what that
  one has: the same morphs, maps, clothing, props and cameras of the same figure, and a pose of the same kind (animated or
  not); never one with a shape preset, which says only what differs from the last one sent. One older than 24 hours, or
  whose `manifest.json` is gone, is not offered.
- **M21 How far a render is.** While a tool that can stop (M17) runs, its program may write what it knows to
  `results/<id>/progress.json`, over and over: a JSON object with `stage` (string, the renderer's own word for what it
  prepares), `iterations` (integer) and `converged` (number, percent of the image), each only when known. It is written
  in place, not renamed (M2), so a reader that finds half a file goes without. The program removes it before it
  replies. Daz Studio's `render_image` does this with what Iray reports (every 5 s or less often). `converged` is no
  measure of the time left: a render usually ends by its time limit.

## Records

Types: `string`, `integer`, `number`, `boolean`, `time` (UTC, ISO 8601 with `Z`: `2026-12-05T13:15:30.592Z`), `id`
(M5), `object` (any JSON object), `array<T>`, `T|null`. A record name as a type means a JSON object of that record.
Required `run_tool` or `import_package`: required with that `action`; with another one a writer leaves the field out
and a reader ignores it.

### Program

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `app` | string | yes | `DAZ Studio`, `Blender`, `Ropeway` | The program. |
| `app_version` | string | yes | | Its version, e.g. `6.26.2026.30901` or `5.3.0`. |
| `plugin_version` | string | yes | | Version of this product's part inside it. |

### Presence

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `ropeway-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `program` | Program | yes | | The listening program. |
| `pid` | integer | yes | | Its process id (positive); also in the file name. |
| `started` | time | yes | | When it started listening. |
| `updated` | time | yes | | When it last wrote this file (M6). |
| `actions` | array<string> | yes | | The requests it takes: `run_tool`, `import_package` (M4). |
| `busy` | boolean | yes | | M13. |
| `busy_reason` | BusyReason\|null | no | | Why it is busy (M13); null when it is not, or cannot tell. |
| `tools` | array<string> | yes | | The tools it runs (M15); empty without `run_tool`. |

### BusyReason

Writers give only the kinds and details below, within the limits of M13; readers accept other kinds (shown as they
are) and longer texts (cut to the limits), so a newer program's presence stays readable (M3).

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `kind` | string | yes | | Daz Studio (D2): `dialog`, `popup`, `cursor`, `progress`, `render`, `loading`, `tool`. Blender (B2): `render`, `bake`, `modal_operator`, `loading`, `tool`. |
| `title` | string | no | | A `dialog`'s window title; at most 200 characters. |
| `text` | string | no | | A `dialog`'s text, plain, one line per label; at most 500 characters. |
| `buttons` | array<string> | no | | A `dialog`'s visible, enabled buttons, `&` markers removed; at most 10 of at most 60 characters. |
| `operator` | string | no | | A `modal_operator`'s `bl_idname`; at most 100 characters. |
| `tool` | string | no | | For `tool`: the tool that runs; at most 100 characters. |

### Request

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `ropeway-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `id` | id | yes | | Also the file name. |
| `created` | time | yes | | When the sender wrote it. |
| `sender` | Program | yes | | The program that sent it. |
| `sender_pid` | integer | no | | Its process id; DAZ Script cannot tell its own. |
| `action` | string | yes | `run_tool`, `import_package` | What the receiver is asked to do. |
| `deadline` | time | run_tool | | M10. |
| `tool` | string | run_tool | | M15. |
| `arguments` | object | run_tool | | M15. |
| `manifest` | string | import_package | | Absolute path of the package's `manifest.json`, with `/` (M18). |
| `options` | object | import_package | | Options of the receiver's command; may be empty (M18). |

### Reply

| Field | Type | Required | Values | Meaning |
|---|---|---|---|---|
| `format` | string | yes | `ropeway-mailbox` | M3. |
| `format_version` | string | yes | | M3. |
| `id` | id | yes | | The request's id. |
| `created` | time | yes | | When the receiver wrote it. |
| `action` | string | yes | `run_tool`, `import_package` | The request's (M11). |
| `program` | Program | yes | | The receiver. |
| `pid` | integer | no | | The receiver's process id; DAZ Script cannot tell its own. |
| `ok` | boolean | yes | | M11. |
| `content` | array<Content> | yes | | M12; may be empty. |
| `error` | Error\|null | yes | | M11. |
| `warnings` | array<string> | import_package | | The command's warnings (M18), without what is only noted. |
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
