# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and Ferry contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The mailbox of one-click send (format/SPEC.md "Mailbox").

A sender writes a MailboxRequest into the receiver's inbox; the receiver claims it by creating the empty marker
`<id>.claim` next to it with exclusive creation (exactly one creator wins, a sender withdrawing it included: a rename or
a delete is not exclusive on Windows), brings the package in, writes a MailboxReply and then removes the request and
its marker. Listening programs keep a MailboxPresence fresh.
Every function takes the mailbox folder (`root`) so tests can use their own; `default_root()` is the shared one.
"""

import datetime
import os
import secrets
import tempfile
import time

from . import package, schema

FORMAT = schema.MAILBOX_FORMAT
VERSION = schema.MAILBOX_VERSION
APPS = ("blender", "daz")
INBOXES = {"blender": "to-blender", "daz": "to-daz"}
ACTIONS = ("import_package",)
REFRESH_S = 5.0  # a listener rewrites its presence at least this often
STALE_S = 20.0  # a presence older than this belongs to a program that ended
CLAIM_WAIT_S = 10.0  # a sender withdraws a request nobody claimed in this time
MAX_AGE_S = 24 * 3600.0  # older requests are ignored
CLAIM = ".claim"  # <inbox>/<id>.claim: whoever created it owns request <id>
ENV = "DBB_MAILBOX"


class MailboxError(Exception):
    """A message that cannot be written or read."""


def default_root(environ=None):
    """`$DBB_MAILBOX`, else `<system temp>/DazBlenderBridge/mailbox` (the folder Daz Studio's side uses too)."""
    env = (os.environ if environ is None else environ).get(ENV)
    if env:
        return os.path.abspath(env)
    return os.path.join(tempfile.gettempdir(), "DazBlenderBridge", "mailbox")


def utc(t=None):
    """UTC time `t` (seconds since the epoch, default now) as ISO 8601 with milliseconds and Z."""
    d = datetime.datetime.fromtimestamp(time.time() if t is None else t, datetime.timezone.utc)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def parse_utc(text):
    """Seconds since the epoch of a UTC time written by `utc()` or JavaScript's `toISOString()`."""
    d = datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return d.timestamp()


def new_id(app):
    return time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + f"-{app}-{secrets.token_hex(4)}"


def _check_app(app):
    if app not in APPS:
        raise ValueError(f"app must be one of {APPS}, not {app!r}")


def _write(path, record, message):
    errors = schema.validate_mailbox_message(message, record)
    if errors:
        raise MailboxError(f"refusing to write an invalid {record}: " + "; ".join(errors))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    package.dump_json(message, path)  # <path>.tmp, then renamed: readers only take *.json


def read_message(path, record):
    """Read and validate a mailbox message (unknown fields allowed)."""
    try:
        message = package.load_json(path)
    except (OSError, package.PackageError) as e:
        raise MailboxError(f"cannot read {path}: {e}") from None
    errors = schema.validate_mailbox_message(message, record, strict=False)
    if errors:
        raise MailboxError(f"{path}: invalid {record}: " + "; ".join(errors))
    return message


# ---------------------------------------------------------------- presence

def presence_path(root, app, pid):
    _check_app(app)
    return os.path.join(root, "presence", f"{app}-{int(pid)}.json")


def write_presence(root, app, program, pid=None, started=None, actions=ACTIONS):
    """Write (or refresh) this program's presence. Returns the message."""
    pid = os.getpid() if pid is None else pid
    now = utc()
    message = {
        "format": FORMAT, "format_version": VERSION, "program": dict(program), "pid": int(pid),
        "started": started or now, "updated": now, "actions": list(actions),
    }
    _write(presence_path(root, app, pid), "MailboxPresence", message)
    return message


def remove_presence(root, app, pid=None):
    try:
        os.remove(presence_path(root, app, os.getpid() if pid is None else pid))
        return True
    except OSError:
        return False


def listeners(root, app, now=None, stale_s=STALE_S, clean=True):
    """Fresh presences of `app` that handle import_package. Stale ones are removed when `clean`."""
    _check_app(app)
    folder = os.path.join(root, "presence")
    now = time.time() if now is None else now
    out = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return out
    for name in names:
        if not (name.startswith(app + "-") and name.endswith(".json")):
            continue
        path = os.path.join(folder, name)
        try:
            message = read_message(path, "MailboxPresence")
            age = now - parse_utc(message["updated"])
        except (MailboxError, ValueError):
            continue
        if age > stale_s:
            if clean:
                try:
                    os.remove(path)
                except OSError:
                    pass
            continue
        if "import_package" in message["actions"]:
            out.append(message)
    return out


def other_versions(found, mine):
    """The plugin versions of the presences `found` (from listeners()) that differ from `mine`, sorted. Both sides of
    one release share a version: anything here means the two sides come from different releases."""
    return sorted({p["program"]["plugin_version"] for p in found} - {mine})


# ---------------------------------------------------------------- requests and replies

def inbox_path(root, to):
    _check_app(to)
    return os.path.join(root, INBOXES[to])


def request_path(root, to, request_id):
    return os.path.join(inbox_path(root, to), request_id + ".json")


def reply_path(root, request_id):
    return os.path.join(root, "replies", request_id + ".json")


def marker_path(request_file):
    """`<inbox>/<id>.claim` for the request `<inbox>/<id>.json`."""
    return (request_file[:-5] if request_file.endswith(".json") else request_file) + CLAIM


def _take_marker(marker):
    """Create `marker` exclusively (O_EXCL: the operating system lets exactly one creator succeed). True when this call
    created it; False when it exists (or is being removed), or the inbox is gone."""
    try:
        fd = os.open(marker, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, FileNotFoundError, PermissionError):
        return False
    os.close(fd)
    return True


def _remove(path):
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def new_request(manifest, sender, options=None, action="import_package", app=None):
    manifest = os.path.abspath(manifest).replace("\\", "/")
    if not manifest.endswith("/manifest.json"):
        manifest = manifest.rstrip("/") + "/manifest.json"
    return {
        "format": FORMAT, "format_version": VERSION,
        "id": new_id(app or ("blender" if sender.get("app") == "Blender" else "daz")),
        "created": utc(), "sender": dict(sender), "action": action, "manifest": manifest,
        "options": dict(options or {}),
    }


def send_request(root, to, manifest, sender, options=None):
    """Write a request for `to` ("blender" or "daz") about the package whose manifest (or folder) is `manifest`."""
    request = new_request(manifest, sender, options)
    _write(request_path(root, to, request["id"]), "MailboxRequest", request)
    return request


def pending(root, inbox, now=None, max_age_s=MAX_AGE_S, newest_first=False):
    """Paths of unclaimed requests (no marker) in `inbox` ("blender" or "daz") not older than `max_age_s`, oldest
    first (file time, then name)."""
    folder = inbox_path(root, inbox)
    now = time.time() if now is None else now
    found = []
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    claimed = {n[: -len(CLAIM)] for n in names if n.endswith(CLAIM)}
    for name in names:
        if not name.endswith(".json") or not schema.ID_PATTERN.match(name[:-5]) or name[:-5] in claimed:
            continue
        path = os.path.join(folder, name)
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if now - mtime <= max_age_s:
            found.append((mtime, name, path))
    found.sort(reverse=newest_first)
    return [p for _, _, p in found]


def claim(path):
    """Claim the request `<inbox>/<id>.json` by creating its marker: returns `path` when this receiver now owns it,
    None when another receiver or a withdrawing sender was first, or the request is gone. The request stays in place
    until `finish()`."""
    marker = marker_path(path)
    if not _take_marker(marker):
        return None
    if not os.path.exists(path):
        _remove(marker)  # withdrawn (or handled) before our marker existed: not ours
        return None
    return path


def read_claimed(path):
    """The request a receiver claimed. Raises MailboxError when it is not a valid request."""
    return read_message(path, "MailboxRequest")


def request_id_of(path):
    name = os.path.basename(path)
    for suffix in (".json", CLAIM):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def finish(path):
    """After the reply: remove the claimed request, then its marker (in this order, so nobody can claim it again)."""
    _remove(path)
    _remove(marker_path(path))


def withdraw(root, to, request_id):
    """Remove an unclaimed request: True when it was removed, False when a receiver had claimed it (its reply may
    still come). The sender takes the marker a receiver claims with, so exactly one of them wins."""
    path = request_path(root, to, request_id)
    marker = marker_path(path)
    if not _take_marker(marker):
        return False
    removed = _remove(path)
    _remove(marker)
    return removed


def is_claimed(root, to, request_id):
    """True while a receiver holds the request's marker, and once the request is gone (handled or withdrawn)."""
    path = request_path(root, to, request_id)
    return os.path.exists(marker_path(path)) or not os.path.exists(path)


def write_reply(root, request_id, sender, ok, message, warnings=(), seconds=0.0):
    reply = {
        "format": FORMAT, "format_version": VERSION, "id": request_id, "created": utc(), "sender": dict(sender),
        "ok": bool(ok), "message": str(message), "warnings": [str(w) for w in warnings], "seconds": float(seconds),
    }
    _write(reply_path(root, request_id), "MailboxReply", reply)
    return reply


def read_reply(root, request_id, remove=True):
    """The reply to `request_id`, or None when there is none yet. Removed after reading when `remove`."""
    path = reply_path(root, request_id)
    if not os.path.exists(path):
        return None
    reply = read_message(path, "MailboxReply")
    if remove:
        try:
            os.remove(path)
        except OSError:
            pass
    return reply


def wait(root, to, request_id, claim_timeout=CLAIM_WAIT_S, reply_timeout=300.0, poll=0.1,
         clock=time.monotonic, sleep=time.sleep):
    """Wait for a request's fate. Returns ("replied", reply), ("withdrawn", None) when nobody claimed it within
    `claim_timeout` (it is removed), or ("no_reply", None) when it was claimed but no reply came in `reply_timeout`."""
    start = clock()
    claimed = False
    while True:
        reply = read_reply(root, request_id)
        if reply is not None:
            return "replied", reply
        if not claimed:
            claimed = is_claimed(root, to, request_id)
            if not claimed and clock() - start > claim_timeout:
                if withdraw(root, to, request_id):
                    return "withdrawn", None
                claimed = True
            if claimed:
                start = clock()
        elif clock() - start > reply_timeout:
            return "no_reply", None
        sleep(poll)
