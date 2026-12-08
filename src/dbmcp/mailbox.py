# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The mailbox between the MCP server and Daz Studio or Blender (protocol/SPEC.md "Mailbox").

Adapted from DazBlenderBridge src/dbb_format/mailbox.py (same author, GPL-3.0-or-later): the same writing, presence
and claim rules (write `<name>.tmp`, then rename; presence refreshed every 5 s, stale after 20 s; claims decided by an
exclusively created marker, never a rename, which is not exclusive on Windows: see SPEC.md M7), with one inbox per
listening program and tool calls instead of package imports.

    <root>/presence/<app>-<pid>.json     Presence of a listening program; <app> is daz or blender
    <root>/inbox/<app>-<pid>/<id>.json   Request for that program
    <root>/inbox/<app>-<pid>/<id>.claim  Marker: whoever creates it first owns the request (M7)
    <root>/replies/<id>.json             Reply to request <id>
    <root>/results/<id>/<file>           Files that the reply's image blocks name

The server side uses `listeners`, `send`, `wait` and `result_path`; the Daz Studio or Blender side uses `Listener`.
Standard library only; also runs inside Blender (Python 3.13).
"""

import datetime
import json
import os
import secrets
import shutil
import threading
import time

from . import records

APPS = {"daz": "DAZ Studio", "blender": "Blender"}
REFRESH_S = 5.0  # M6: a listener rewrites its presence at least this often
STALE_S = 20.0  # M6: a presence older than this belongs to a program that ended
CLAIM_WAIT_S = 10.0  # M9: a sender withdraws a request nobody claimed in this time
SWEEP_AGE_S = 7200.0  # M14: leftover replies, results and temporary files older than this are removed; longer than
# every request's deadline (render_image allows an hour and more, rule S17), so a request still running stays
GONE_CHECK_S = 1.0  # how often a waiting sender looks at the receiver's presence
MAX_RESULT_BYTES = 20 * 1024 * 1024
CLAIM = ".claim"
ENV = "DBMCP_MAILBOX"
RETRY_DELAYS = (0.01, 0.02, 0.05, 0.1, 0.2, 0.4)  # M2: sharing violations on Windows are retried


class MailboxError(Exception):
    """A message that cannot be written or read."""


class ToolError(Exception):
    """Raised by a tool handler: the reply carries `code` (an Error code) and `message`."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
        self.message = message


def default_root(environ=None):
    """`$DBMCP_MAILBOX`, else `<home>/.dazblendermcp/mailbox` (M1).

    Not under the system temp folder: packaged (MSIX) clients such as the Claude and Codex desktop apps may redirect
    what the servers they start write under AppData, where Daz Studio and Blender would not see it.
    """
    env = (os.environ if environ is None else environ).get(ENV)
    if env:
        return os.path.abspath(env)
    return os.path.join(os.path.expanduser("~"), ".dazblendermcp", "mailbox")


def utc(t=None):
    """UTC time `t` (seconds since the epoch, default now) as ISO 8601 with milliseconds and Z."""
    d = datetime.datetime.fromtimestamp(time.time() if t is None else t, datetime.timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def parse_utc(text):
    """Seconds since the epoch of a time written by `utc()` or JavaScript's `toISOString()`."""
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()


def new_id():
    return time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + secrets.token_hex(6)


def clip(value, limit):
    """`value` as text of at most `limit` characters; a longer one ends with an ellipsis (M13)."""
    value = str(value)
    return value if len(value) <= limit else value[: limit - 1] + "…"


def busy_reason(value):
    """A presence's `busy_reason` (M13) made safe to write or show: the kind and the known details, texts cut to
    their limits, at most MAX_BUTTONS buttons. None when `value` is not an object with a text `kind`."""
    if not isinstance(value, dict) or not isinstance(value.get("kind"), str) or not value["kind"]:
        return None
    out = {"kind": clip(value["kind"], 40)}
    for name, limit in records.BUSY_LIMITS.items():
        if isinstance(value.get(name), str):
            out[name] = clip(value[name], limit)
    if isinstance(value.get("buttons"), list):
        out["buttons"] = [clip(b, records.MAX_BUTTON_CHARS) for b in value["buttons"]
                          if isinstance(b, str)][: records.MAX_BUTTONS]
    return out


def _check_app(app):
    if app not in APPS:
        raise ValueError(f"app must be one of {tuple(APPS)}, not {app!r}")


def _retry(op, *args):
    """Run `op(*args)`, retrying PermissionError (a scanner or reader holding the file on Windows)."""
    for delay in RETRY_DELAYS:
        try:
            return op(*args)
        except PermissionError:
            time.sleep(delay)
    return op(*args)


def write_message(path, record, message):
    """Write a message as `<path>.tmp`, then rename it over `path` (M2). Refuses invalid messages."""
    errors = records.validate(message, record, strict=True)
    if errors:
        raise MailboxError(f"refusing to write an invalid {record}: " + "; ".join(errors))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    _retry(os.replace, tmp, path)


def _read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def read_message(path, record):
    """Read and check a message; unknown fields are allowed (M3)."""
    try:
        raw = _retry(_read_bytes, path)
    except OSError as e:
        raise MailboxError(f"cannot read {path}: {e}") from None
    if raw.startswith(b"\xef\xbb\xbf"):
        raise MailboxError(f"{path}: starts with a UTF-8 byte order mark")
    try:
        message = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise MailboxError(f"{path}: not UTF-8 JSON: {e}") from None
    errors = records.validate(message, record, strict=False)
    if errors:
        raise MailboxError(f"{path}: invalid {record}: " + "; ".join(errors))
    return message


def _remove(path):
    try:
        _retry(os.remove, path)
        return True
    except OSError:  # gone already, or still locked after the retries
        return False


# ---------------------------------------------------------------- paths

def presence_path(root, app, pid):
    _check_app(app)
    return os.path.join(root, "presence", f"{app}-{int(pid)}.json")


def inbox_path(root, app, pid):
    _check_app(app)
    return os.path.join(root, "inbox", f"{app}-{int(pid)}")


def request_path(root, app, pid, request_id):
    return os.path.join(inbox_path(root, app, pid), request_id + ".json")


def marker_path(request_file):
    """`<inbox>/<id>.claim` for `<inbox>/<id>.json`."""
    return request_file[: -len(".json")] + CLAIM


def reply_path(root, request_id):
    return os.path.join(root, "replies", request_id + ".json")


def results_dir(root, request_id):
    return os.path.join(root, "results", request_id)


def request_id_of(path):
    name = os.path.basename(path)
    for suffix in (".json", CLAIM):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _take_marker(marker):
    """Create `marker` exclusively (M7). True when this call created it; False when it already existed."""
    try:
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError, FileNotFoundError):  # taken, or the inbox itself is gone
        return False
    os.close(fd)
    return True


# ---------------------------------------------------------------- server side

def listeners(root, app, now=None, clean=True):
    """Fresh presences of `app`, oldest first. Stale or unreadable ones are removed when `clean` (M6)."""
    _check_app(app)
    folder = os.path.join(root, "presence")
    now = time.time() if now is None else now
    found = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    for name in names:
        if not (name.startswith(app + "-") and name.endswith(".json")):
            continue
        path = os.path.join(folder, name)
        try:
            message = read_message(path, "Presence")
            age = now - parse_utc(message["updated"])
        except (MailboxError, ValueError):
            message, age = None, STALE_S + 1.0
        matches = (message is not None and name == f"{app}-{message['pid']}.json"
                   and message["program"]["app"] == APPS[app])
        if message is None or not matches or age > STALE_S:
            if clean and age > STALE_S:
                _remove(path)
            continue
        found.append(message)
    found.sort(key=lambda m: (m["started"], m["pid"]))
    return found


def is_listening(root, app, pid, now=None):
    return any(p["pid"] == pid for p in listeners(root, app, now, clean=False))


def send(root, app, pid, tool, arguments, sender, timeout_s, sender_pid=None):
    """Write a request for the program `app`-`pid` (M8). Returns it."""
    now = time.time()
    request = {
        "format": records.FORMAT, "format_version": records.VERSION, "id": new_id(), "created": utc(now),
        "deadline": utc(now + timeout_s), "sender": dict(sender),
        "sender_pid": os.getpid() if sender_pid is None else sender_pid, "tool": tool, "arguments": dict(arguments),
    }
    write_message(request_path(root, app, pid, request["id"]), "Request", request)
    return request


def withdraw(root, app, pid, request_id):
    """Remove an unclaimed request (M9). False when the receiver had claimed it already.

    The sender takes the same marker a receiver claims with, so exactly one of them wins (M7).
    """
    path = request_path(root, app, pid, request_id)
    marker = marker_path(path)
    if not _take_marker(marker):
        return False
    removed = _remove(path)
    _remove(marker)
    return removed


def is_claimed(root, app, pid, request_id):
    path = request_path(root, app, pid, request_id)
    return os.path.exists(marker_path(path)) or not os.path.exists(path)


def take_reply(root, request_id):
    """The reply to `request_id`, removed from the mailbox, or None when there is none yet."""
    path = reply_path(root, request_id)
    if not os.path.exists(path):
        return None
    reply = read_message(path, "Reply")
    _remove(path)
    if reply["id"] != request_id:
        raise MailboxError(f"{path}: reply id {reply['id']!r} does not match")
    return reply


def wait(root, app, pid, request_id, timeout_s, claim_timeout=CLAIM_WAIT_S, cancelled=None, poll=0.05,
         clock=time.monotonic, sleep=time.sleep):
    """Wait for the fate of a request sent with `send` (M9 and M10). Returns (state, reply):

    - ("replied", reply)
    - ("unclaimed", None): nobody claimed it within `claim_timeout`; it was withdrawn
    - ("gone", None): the receiver's presence went away (it was withdrawn if still unclaimed)
    - ("timeout", None): claimed, but no reply within `timeout_s` of the start
    - ("cancelled", None): `cancelled()` became true (withdrawn if still unclaimed)
    """
    start = clock()
    claimed = False
    next_check = start + GONE_CHECK_S
    while True:
        reply = take_reply(root, request_id)
        if reply is not None:
            return "replied", reply
        t = clock()
        if not claimed:
            claimed = is_claimed(root, app, pid, request_id)
        if cancelled is not None and cancelled():
            if not claimed:
                withdraw(root, app, pid, request_id)
            return "cancelled", None
        if not claimed and t - start > claim_timeout:
            if withdraw(root, app, pid, request_id):
                return "unclaimed", None
            claimed = True
        if t - start > timeout_s:
            if not claimed and withdraw(root, app, pid, request_id):
                return "unclaimed", None
            return "timeout", None
        if t >= next_check:
            next_check = t + GONE_CHECK_S
            if not is_listening(root, app, pid):
                reply = take_reply(root, request_id)
                if reply is not None:
                    return "replied", reply
                if not claimed:
                    withdraw(root, app, pid, request_id)
                return "gone", None
        sleep(poll)


def result_path(root, request_id, name):
    """The file an image block of reply `request_id` names, confined to its results folder (M12)."""
    if not records.FILE_PATTERN.match(name):
        raise MailboxError(f"result file {name!r} is not a plain file name")
    folder = os.path.realpath(results_dir(root, request_id))
    path = os.path.realpath(os.path.join(folder, name))
    if os.path.dirname(path) != folder:
        raise MailboxError(f"result file {name!r} is outside the results folder")
    return path


def read_result(root, request_id, name, max_bytes=MAX_RESULT_BYTES):
    path = result_path(root, request_id, name)
    try:
        size = os.path.getsize(path)
        if size > max_bytes:
            raise MailboxError(f"result file {name!r} has {size} bytes, more than {max_bytes}")
        return _retry(_read_bytes, path)
    except OSError as e:
        raise MailboxError(f"cannot read result file {name!r}: {e}") from None


def remove_results(root, request_id):
    shutil.rmtree(results_dir(root, request_id), ignore_errors=True)


def sweep(root, now=None, age_s=SWEEP_AGE_S):
    """Remove replies, results folders and temporary files older than `age_s` (M14). Returns the count."""
    now = time.time() if now is None else now
    removed = 0

    def old(path):
        try:
            return now - os.path.getmtime(path) > age_s
        except OSError:
            return False

    for folder, kind in (("replies", "file"), ("results", "dir"), ("presence", "tmp")):
        base = os.path.join(root, folder)
        try:
            names = os.listdir(base)
        except OSError:
            continue
        for name in names:
            path = os.path.join(base, name)
            if kind == "tmp" and not name.endswith(".tmp"):
                continue
            if not old(path):
                continue
            if kind == "dir":
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
            elif _remove(path):
                removed += 1
    inbox = os.path.join(root, "inbox")
    try:
        boxes = os.listdir(inbox)
    except OSError:
        boxes = []
    for box in boxes:
        folder = os.path.join(inbox, box)
        try:
            names = os.listdir(folder)
        except OSError:
            continue
        for name in names:
            path = os.path.join(folder, name)
            if name.endswith((".tmp", ".json", CLAIM)) and old(path) and _remove(path):
                removed += 1
    return removed


# ---------------------------------------------------------------- receiver side

def text(value):
    """A text Content block."""
    return {"type": "text", "text": str(value)}


def image(file, mime_type="image/png"):
    """An image Content block naming a file the handler wrote into `call.results_dir()`."""
    return {"type": "image", "file": file, "mime_type": mime_type}


class Call:
    """What a tool handler gets: the request's id, tool and arguments, and its results folder."""

    __slots__ = ("root", "id", "tool", "arguments")

    def __init__(self, root, request):
        self.root = root
        self.id = request["id"]
        self.tool = request["tool"]
        self.arguments = request["arguments"]

    def results_dir(self):
        folder = results_dir(self.root, self.id)
        os.makedirs(folder, exist_ok=True)
        return folder


def claim(path):
    """Claim the request `<inbox>/<id>.json` (M7): returns `path` when this receiver now owns it, None when another
    receiver or a withdrawing sender was first, or the request is gone."""
    marker = marker_path(path)
    if not _take_marker(marker):
        return None
    if not os.path.exists(path):
        _remove(marker)  # withdrawn and its marker removed before we created ours
        return None
    return path


def release(path):
    """After the reply: remove the request, then its marker (M7, M11)."""
    _remove(path)
    _remove(marker_path(path))


class Listener:
    """A program's end of the mailbox: keeps its presence fresh and answers requests in its inbox.

    `tools` maps a tool name to a handler `f(call) -> list of Content blocks`; a handler raises ToolError for an
    expected failure. `busy()` returns something true while the program cannot run tools (a modal dialog, a render):
    requests then stay unclaimed. When it returns a dict, that is the presence's `busy_reason` (M13: `kind` and its
    details, cut to their limits here); any other true value means busy without a reason. Call `start()`, then
    `tick()` from the program's main loop, and `stop()` at the end.
    While a handler runs, a thread of ours rewrites the presence, marked busy with the reason `tool`, whenever
    `heartbeat_s` passed since the last write (B2): a tool that holds the main thread longer than a presence lives (a
    render) does not look like a program that ended. The thread only writes the presence file; it never calls into
    the host program.
    """

    def __init__(self, root, app, program, tools, pid=None, busy=None, max_per_tick=1, heartbeat_s=REFRESH_S):
        _check_app(app)
        self.root = root
        self.app = app
        self.program = dict(program)
        self.tools = dict(tools)
        self.pid = os.getpid() if pid is None else int(pid)
        self.busy = busy
        self.max_per_tick = max_per_tick
        self.heartbeat_s = heartbeat_s
        self.started = None
        self._written = 0.0
        self._busy = False
        self._reason = None  # M13: the presence's busy_reason while busy
        self._lock = threading.Lock()  # the presence is written by the main loop and by the heartbeat thread

    def presence(self, now):
        return {
            "format": records.FORMAT, "format_version": records.VERSION, "program": self.program, "pid": self.pid,
            "started": self.started, "updated": utc(now), "busy": self._busy,
            "busy_reason": self._reason if self._busy else None, "tools": sorted(self.tools),
        }

    def _write_presence(self, now):
        with self._lock:
            write_message(presence_path(self.root, self.app, self.pid), "Presence", self.presence(now))
            self._written = now

    def _heartbeat(self, tool):
        """Start the heartbeat for one run of `tool` (B2); returns the function that stops it."""
        if not self.heartbeat_s:
            return lambda: None
        done = threading.Event()

        def beat():
            while not done.wait(min(1.0, self.heartbeat_s)):
                now = time.time()
                if now - self._written >= self.heartbeat_s:
                    self._busy = True  # a tool runs: no other request can start (M13)
                    self._reason = busy_reason({"kind": "tool", "tool": tool})
                    try:
                        self._write_presence(now)
                    except (OSError, MailboxError):
                        pass  # try again at the next beat

        thread = threading.Thread(target=beat, name="dbmcp-heartbeat", daemon=True)
        thread.start()

        def stop():
            done.set()
            thread.join(5.0)
        return stop

    def start(self, now=None):
        now = time.time() if now is None else now
        self.started = utc(now)
        os.makedirs(inbox_path(self.root, self.app, self.pid), exist_ok=True)
        self._write_presence(now)

    def stop(self):
        _remove(presence_path(self.root, self.app, self.pid))
        try:
            os.rmdir(inbox_path(self.root, self.app, self.pid))
        except OSError:
            pass

    def pending(self):
        """Unclaimed requests in this program's inbox, oldest first (file time, then name)."""
        folder = inbox_path(self.root, self.app, self.pid)
        found = []
        try:
            names = os.listdir(folder)
        except OSError:
            return []
        claimed = {n[: -len(CLAIM)] for n in names if n.endswith(CLAIM)}
        for name in names:
            rid = name[:-5]
            if not name.endswith(".json") or not records.ID_PATTERN.match(rid) or rid in (".", ".."):
                continue
            if rid in claimed:
                continue
            path = os.path.join(folder, name)
            try:
                found.append((os.path.getmtime(path), name, path))
            except OSError:
                continue
        found.sort()
        return [p for _, _, p in found]

    def _refresh(self, now):
        """Rewrite the presence when `busy` or its reason changed, or it is due (M6, M13). Returns whether the program
        is busy."""
        state = self.busy() if self.busy is not None else False
        busy = bool(state)
        reason = busy_reason(state) if busy else None
        if busy != self._busy or reason != self._reason or now - self._written >= REFRESH_S:
            self._busy, self._reason = busy, reason
            self._write_presence(now)
        return busy

    def tick(self, now=None):
        """Refresh the presence when due and answer up to `max_per_tick` requests. Returns how many."""
        now = time.time() if now is None else now
        busy = self._refresh(now)
        if busy:
            return 0
        handled = 0
        for path in self.pending():
            if handled >= self.max_per_tick:
                break
            if claim(path) is None:
                continue
            handled += 1
            self._handle(path)
        return handled

    def _reply(self, request_id, t0, content=(), error=None):
        try:
            self._refresh(time.time())  # M13: a tool that left the program busy shows in the presence first
        except (OSError, MailboxError):
            pass  # the reply matters more than the presence; the next tick tries again
        reply = {
            "format": records.FORMAT, "format_version": records.VERSION, "id": request_id, "created": utc(),
            "program": self.program, "pid": self.pid, "ok": error is None, "content": list(content),
            "error": None if error is None else {"code": error[0], "message": str(error[1])},
            "seconds": round(time.monotonic() - t0, 3),
        }
        try:
            write_message(reply_path(self.root, request_id), "Reply", reply)
        except MailboxError as e:
            if error is not None:
                raise
            self._reply(request_id, t0, error=("internal", f"the tool returned an invalid result: {e}"))

    def _handle(self, path):
        """Run the claimed request at `path` and reply; the request and its marker are removed afterwards."""
        t0 = time.monotonic()
        rid = request_id_of(path)
        try:
            try:
                request = read_message(path, "Request")
            except MailboxError as e:
                self._reply(rid, t0, error=("internal", f"unreadable request: {e}"))
                return
            if request["id"] != rid:
                self._reply(rid, t0, error=("internal", "the request id does not match its file name"))
                return
            if parse_utc(request["deadline"]) < time.time():
                return  # M10: the sender stopped waiting; drop it without a reply
            handler = self.tools.get(request["tool"])
            if handler is None:
                self._reply(rid, t0, error=("unknown_tool", f"unknown tool {request['tool']!r:.80}"))
                return
            stop_heartbeat = self._heartbeat(request["tool"])
            try:
                try:
                    content = handler(Call(self.root, request))
                finally:
                    stop_heartbeat()
            except ToolError as e:
                self._reply(rid, t0, error=(e.code, e.message))
            except Exception as e:  # a tool's own failure goes back to the caller, not up into the host program
                self._reply(rid, t0, error=("failed", f"{type(e).__name__}: {e}"))
            else:
                self._reply(rid, t0, content=content)
        finally:
            release(path)
