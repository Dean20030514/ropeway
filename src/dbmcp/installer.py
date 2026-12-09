# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Installing DazBlenderMCP on Windows (plan item 6): the server, its registration in MCP clients, the Blender extension
and the Daz Studio plugin, and taking them away again. Standard library only. Run by install.py in the release package
(src/dbmcp_install.py in the repository).

Each step changes only what it owns:
- the registrations named `daz` and `blender`. An older registration under the same name, such as DazScriptServer's
  daz-mcp-server, is replaced (user decision 2026-12-07).
- the extension `dazblender_mcp`, the plugin `dsp_DazBlenderMCP.dll`, and `~/.dazblendermcp`.

Configuration files:
- A file is backed up before its first change of the day.
- The new text is written only after it parses and differs from the old text in those two entries alone.
- A file that does not parse is left alone.

With `home` given (tests), every outside location must be redirected too, or the step is refused. Otherwise the
clients' own CLIs, Blender or the copy into Daz Studio's plugins folder would reach the user's real setup.
Messages for users are Simplified Chinese.
"""

import argparse
import copy
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib

from . import __version__, mailbox

NAMES = ("daz", "blender")  # the registered server names, one per app (`--app`)
SERVER_SCRIPT = "dbmcp_server.py"
EXT_ID = "dazblender_mcp"
DLL = "dsp_DazBlenderMCP.dll"
MIN_PYTHON = (3, 13)
MIN_BLENDER = (5, 2)
TOOL_TIMEOUT_S = 120  # the server answers a call within about 50 s; longer ones become jobs (SPEC.md rule S17)
BEGIN = "# >>> DazBlenderMCP: written by its installer, removed by uninstall.cmd"
END = "# <<< DazBlenderMCP"
STEPS = ("clients", "blender", "daz")
FERRY_LEAST, FERRY_UPDATES = (0, 2, 0), (0, 3, 0)  # Ferry for the link tools; for send_to_blender's `update`
FERRY_SCRIPT = os.path.join("Scripts", "DazBlenderBridge", "dbb_export.js")  # in a Daz content directory
SAC_KEY = r"SYSTEM\CurrentControlSet\Control\CI\Policy"  # Smart App Control's state (HKLM)


class Refused(Exception):
    """A step that cannot be done safely or failed; the message says why (for the user)."""


class Skipped(Exception):
    """A step left for later because the user has to do something first (close Daz Studio or Blender)."""


class Env:
    """Where things are and how programs run: tests redirect the parts that reach outside."""

    def __init__(self, home=None, environ=None, program_files=None, daz_plugins=None, mailbox=None,
                 content_dirs=None):
        self.sandbox = home is not None
        self.environ = dict(os.environ if environ is None else environ)
        self.home = os.path.abspath(home) if home else os.path.expanduser("~")
        self.program_files = program_files or self.environ.get("ProgramFiles", r"C:\Program Files")
        self.daz_plugins = os.path.abspath(daz_plugins) if daz_plugins else None
        self.mailbox = os.path.abspath(mailbox) if mailbox else None
        self.content_dirs = content_dirs
        self.today = time.strftime("%Y%m%d")

    @property
    def mailbox_root(self):
        """The mailbox the registered servers use: --mailbox (tests), else as the server finds it (rule M1)."""
        return self.mailbox or self.environ.get(mailbox.ENV) or os.path.join(self.data, "mailbox")

    def daz_content_dirs(self):
        """Daz Studio's content directories as Ferry's installer finds them: ContentDir0, 1, ... in
        HKCU\\Software\\DAZ\\Studio6, else its two default libraries. Read only; tests give their own (none by
        default)."""
        if self.content_dirs is not None or self.sandbox:
            return list(self.content_dirs or ())
        values = registry_values(r"Software\DAZ\Studio6")
        keys = [k for k in values if re.fullmatch(r"ContentDir\d+", k) and isinstance(values[k], str) and values[k]]
        dirs = [os.path.normpath(values[k]) for k in sorted(keys, key=lambda k: int(k[10:]))]
        return dirs or [os.path.join(self.home, "Documents", "DAZ 3D", "Studio", "My Library"),
                        os.path.join(self.environ.get("PUBLIC", r"C:\Users\Public"), "Documents", "My DAZ 3D Library")]

    def smart_app_control(self):
        """Smart App Control's state, 0 off, 1 on, 2 evaluation (VerifiedAndReputablePolicyState, as Microsoft's
        "Test your app with Smart App Control" names it), or None. Read only; never in tests."""
        if self.sandbox:
            return None
        value = registry_values(SAC_KEY, hive="HKLM").get("VerifiedAndReputablePolicyState")
        return value if isinstance(value, int) else None

    @property
    def data(self):
        return os.path.join(self.home, ".dazblendermcp")

    @property
    def server_dir(self):
        return os.path.join(self.data, "server")

    def which(self, name):
        return shutil.which(name, path=self.environ.get("PATH"))

    def run(self, cmd, timeout=300, environ=None):
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              env=self.environ if environ is None else environ, timeout=timeout,
                              stdin=subprocess.DEVNULL)

    def blender_environ(self, version):
        """The environment for one Blender version. In tests BLENDER_USER_RESOURCES stands for the folder that holds
        one profile per version (as %APPDATA%\\Blender Foundation\\Blender does), so each version keeps its own.
        The folder is made first: Blender ignores a BLENDER_USER_RESOURCES that does not exist and reads the user's
        real preferences instead (measured with 5.2.5 and 5.3.0)."""
        environ = dict(self.environ)
        if self.sandbox and environ.get("BLENDER_USER_RESOURCES"):
            folder = os.path.join(environ["BLENDER_USER_RESOURCES"], "%d.%d" % version)
            os.makedirs(folder, exist_ok=True)
            environ["BLENDER_USER_RESOURCES"] = folder
        return environ

    def processes(self):
        """Lower-case image names of the running processes."""
        r = self.run(["tasklist", "/FO", "CSV", "/NH"], timeout=60)
        return {line.split('","')[0].strip('"').lower() for line in r.stdout.splitlines() if line.startswith('"')}

    def elevate(self, parameters):
        """Run cmd.exe with `parameters` as administrator (the user answers the UAC prompt). Returns its exit code,
        or None when the user said no; OSError (its winerror) when Windows could not ask."""
        import ctypes
        from ctypes import wintypes

        class Info(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("fMask", ctypes.c_ulong), ("hwnd", wintypes.HWND),
                        ("lpVerb", wintypes.LPCWSTR), ("lpFile", wintypes.LPCWSTR),
                        ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR),
                        ("nShow", ctypes.c_int), ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p),
                        ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY), ("dwHotKey", wintypes.DWORD),
                        ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

        shell32, kernel32 = ctypes.WinDLL("shell32", use_last_error=True), ctypes.WinDLL("kernel32")
        shell32.ShellExecuteExW.argtypes = [ctypes.POINTER(Info)]
        kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        cmd = os.path.join(self.environ.get("SystemRoot", r"C:\Windows"), "System32", "cmd.exe")
        info = Info(cbSize=ctypes.sizeof(Info), fMask=0x40, lpVerb="runas", lpFile=cmd,  # SEE_MASK_NOCLOSEPROCESS
                    lpParameters=parameters, nShow=0)
        if not shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
            error = ctypes.get_last_error()
            if error == 1223:  # ERROR_CANCELLED: the user said no
                return None
            raise ctypes.WinError(error)
        kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
        code = wintypes.DWORD()
        kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
        kernel32.CloseHandle(info.hProcess)
        return code.value


def registry_values(key, hive="HKCU"):
    """{value name: value} of a registry key, read only; {} when it cannot be read."""
    try:
        import winreg
        out = {}
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER if hive == "HKCU" else winreg.HKEY_LOCAL_MACHINE, key) as k:
            for i in range(winreg.QueryInfoKey(k)[1]):
                name, value, _ = winreg.EnumValue(k, i)
                out[name] = value
        return out
    except (ImportError, OSError):
        return {}


def short_path(path):
    """The 8.3 form of an existing path, or the path itself when Windows has none."""
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.WinDLL("kernel32").GetShortPathNameW(path, buf, len(buf))
        return buf.value if 0 < n < len(buf) else path
    except (ImportError, OSError, AttributeError):
        return path


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def tail(r, n=600):
    text = ((r.stdout or "") + (r.stderr or "")).strip()
    return text[-n:] if text else f"退出码 {r.returncode}"


def entry(env, python, app):
    """What a client starts for `app`: {"command", "args"}."""
    args = ["-I", os.path.join(env.server_dir, SERVER_SCRIPT), "--app", app]
    if env.mailbox:
        args += ["--mailbox", env.mailbox]
    return {"command": python, "args": args}


def is_ours(server):
    return isinstance(server, dict) and any(str(a).endswith(SERVER_SCRIPT) for a in server.get("args") or ())


# ---- configuration files -------------------------------------------------------------------------------------------

def read_text(path):
    """(text, had_bom), or (None, False) when the file does not exist. Line endings are kept."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return None, False
    bom = data.startswith(b"\xef\xbb\xbf")
    try:
        return data[3 if bom else 0:].decode("utf-8"), bom
    except UnicodeDecodeError:
        raise Refused(f"{path} 不是 UTF-8 文本，没有改动") from None


def write_text(env, path, old, new, bom=False):
    """Write `new` over `old` (None: the file is new): back the old file up first, then replace it atomically.
    Returns the backup's path, or None."""
    if new == old:
        return None
    backup = None
    if old is not None:
        backup = f"{path}.bak-{env.today}-dbmcp"
        if not os.path.exists(backup):  # keep the day's first backup: it holds the state before any change
            shutil.copy2(path, backup)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".dbmcp-tmp"
    with open(tmp, "wb") as f:
        f.write((b"\xef\xbb\xbf" if bom else b"") + new.encode("utf-8"))
    os.replace(tmp, path)
    return backup


def newline_of(text):
    return "\r\n" if text and "\r\n" in text else "\n"


def split_block(text):
    """(`text` without the installer's marked block and the blank line append_block() put before it, the lines inside
    that block: "" when there is none)."""
    out, block, inside = [], [], False
    for line in text.splitlines(keepends=True):
        bare = line.rstrip("\r\n")
        if bare == BEGIN:
            inside = True
            if out and not out[-1].strip():
                out.pop()
        elif inside:
            inside = bare != END
            if inside:
                block.append(line)
        else:
            out.append(line)
    if inside:
        raise Refused("DazBlenderMCP 的标记行不成对（有人改过这一段），没有改动，请手动检查")
    return "".join(out), "".join(block)


def append_block(text, lines):
    nl = newline_of(text)
    text = text or ""
    if text and not text.endswith(("\n", "\r")):
        text += nl
    if text.strip():
        text += nl
    return text + nl.join([BEGIN, *lines, END]) + nl


# Codex: ~/.codex/config.toml

TOML_HEADER = re.compile(r"^\s*\[\[?\s*(.+?)\s*\]\]?\s*(?:#.*)?$")


def toml_str(s):
    out = []
    for c in s:
        if c in '"\\':
            out.append("\\" + c)
        elif ord(c) < 0x20 or c == "\x7f":
            out.append(f"\\u{ord(c):04X}")
        else:
            out.append(c)
    return '"' + "".join(out) + '"'


def _toml_path(key):
    return [p.strip().strip('"').strip("'") for p in re.findall(r'"[^"]*"|\'[^\']*\'|[^.]+', key)]


def codex_expected(e):
    return {"command": e["command"], "args": list(e["args"]), "startup_timeout_sec": 30,
            "tool_timeout_sec": TOOL_TIMEOUT_S}


def _servers_without(data, names):
    data = copy.deepcopy(data)
    servers = data.get("mcp_servers")
    if isinstance(servers, dict):
        for name in names:
            servers.pop(name, None)
        if not servers:
            data.pop("mcp_servers")
    return data


def toml_cut(text):
    """`text` without the installer's block and without the tables of mcp_servers.<one of NAMES>, line by line (a
    line inside a multi-line string can fool it: codex_text() checks the result)."""
    rest, skip = [], False
    for line in split_block(text)[0].splitlines(keepends=True):
        m = TOML_HEADER.match(line.rstrip("\r\n"))
        if m:
            path = _toml_path(m.group(1))
            skip = len(path) >= 2 and path[0] == "mcp_servers" and path[1] in NAMES
        if not skip:
            rest.append(line)
    return "".join(rest)


def codex_text(text, entries):
    """`text` (None: no file yet) with the given entries ({name: entry}) as the installer's block. Every other table
    named like an entry is removed (replaced); with no entries only the block goes (uninstall). The result must parse
    to exactly the old settings with those entries changed, or nothing is written."""
    text = text or ""
    try:
        old = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"config.toml 解析不了（{e}），没有改动") from None
    if entries:
        rest = toml_cut(text)
        lines = []
        for name, e in entries.items():
            lines += [f"[mcp_servers.{name}]", f"command = {toml_str(e['command'])}",
                      "args = [" + ", ".join(toml_str(a) for a in e["args"]) + "]",
                      "startup_timeout_sec = 30", f"tool_timeout_sec = {TOOL_TIMEOUT_S}"]
        new = append_block(rest, lines)
        gone = NAMES
    else:
        new, block = split_block(text)
        gone = tuple(tomllib.loads(block).get("mcp_servers", {}))
    try:
        parsed = tomllib.loads(new)
    except tomllib.TOMLDecodeError as e:
        raise Refused(f"改完的 config.toml 解析不了（{e}），没有改动") from None
    expected = _servers_without(old, gone)
    if entries:
        expected.setdefault("mcp_servers", {}).update({n: codex_expected(e) for n, e in entries.items()})
    if parsed != expected:
        raise Refused("config.toml 的写法超出了安装脚本能安全修改的范围（例如用点号键写了 mcp_servers），"
                      "没有改动；请手动登记")
    return new


# Cursor (Grok Build): ~/.cursor/mcp.json

def cursor_text(text, entries):
    """`text` with the given entries under mcpServers; with no entries, our own entries removed."""
    try:
        data = json.loads(text) if text and text.strip() else {}
    except ValueError as e:
        raise Refused(f"mcp.json 不是标准 JSON（可能带注释：{e}），没有改动") from None
    if not isinstance(data, dict) or not isinstance(data.setdefault("mcpServers", {}), dict):
        raise Refused("mcp.json 的结构不是 {\"mcpServers\": {...}}，没有改动")
    servers = data["mcpServers"]
    if entries:
        for name, e in entries.items():
            servers[name] = {"type": "stdio", "command": e["command"], "args": list(e["args"])}
    else:
        ours = [name for name in NAMES if is_ours(servers.get(name))]
        if not ours:
            return text  # nothing of ours: leave the file as it is
        for name in ours:
            del servers[name]
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


# dsh: $DSH_HOME/profiles/<profile>/cordis.patch.yml, a YAML list of Cordis patch rows

YAML_SERVER = re.compile(r"^\s+serverName:\s*(['\"]?)([A-Za-z0-9_-]+)\1\s*(?:#.*)?$")


def yq(s):
    return "'" + s.replace("'", "''") + "'"


def _yaml_rows(lines):
    """How many rows a top-level item holds: the items of `- insert:`, else one."""
    if not re.match(r"^-\s*insert:\s*(#.*)?$", lines[0].rstrip("\r\n")):
        return 1
    nested = [len(m.group(1)) for line in lines[1:] if (m := re.match(r"^(\s+)-\s", line))]
    return nested.count(min(nested)) if nested else 0


def dsh_text(text, entries):
    """`text` with the given entries as the installer's block. Every other top-level item that registers a server
    named like an entry is removed with the comment lines right above it; an item that also registers something else
    is refused (it cannot be cut safely). With no entries only the block goes (uninstall)."""
    lines = split_block(text or "")[0].splitlines(keepends=True)
    if entries:
        starts = [i for i, line in enumerate(lines) if line.startswith("-")]
        remove = set()
        for k, start in enumerate(starts):
            end = starts[k + 1] if k + 1 < len(starts) else len(lines)
            while end > start + 1 and lines[end - 1].startswith("#"):  # comments above the next item are its own
                end -= 1
            found = [m.group(2) for line in lines[start:end] if (m := YAML_SERVER.match(line.rstrip("\r\n")))]
            if not any(name in NAMES for name in found):
                continue
            if len(found) > 1 or _yaml_rows(lines[start:end]) > 1:
                raise Refused(f"cordis.patch.yml 第 {start + 1} 行起的一段同时登记了别的东西，没法只删 "
                              f"{'/'.join(n for n in found if n in NAMES)}；请手动删掉它再运行")
            lead = start
            while lead > 0 and lines[lead - 1].startswith("#"):
                lead -= 1
            remove.update(range(lead, end))
        rest = "".join(line for i, line in enumerate(lines) if i not in remove)
        block = []
        for name, e in entries.items():
            block += ["- insert:", f"    - id: mcp-{name}", "      name: '@deepseek-ai/dsh-mcp-client'",
                      "      config:", f"        serverName: {name}", "        transport: stdio",
                      f"        command: {yq(e['command'])}",
                      "        args: [" + ", ".join(yq(a) for a in e["args"]) + "]",
                      # dsh lists each tool by its description's first line and loads it when needed (plan item 14)
                      "        toolLoading: on-demand",
                      f"        toolCallTimeoutMs: {TOOL_TIMEOUT_S * 1000}"]
        new = append_block(rest, block)
    else:
        new = "".join(lines)
    outside = [m.group(2) for line in split_block(new)[0].splitlines() if (m := YAML_SERVER.match(line))]
    if entries and any(name in NAMES for name in outside):
        raise Refused("cordis.patch.yml 里还有同名的登记没删掉，没有改动")
    return new


# ---- clients ---------------------------------------------------------------------------------------------------------

class Client:
    key = label = ""

    def detect(self, env):
        raise NotImplementedError

    def install(self, env, entries):
        """Register the entries; returns notes for the user."""
        raise NotImplementedError

    def uninstall(self, env):
        raise NotImplementedError

    def registered(self, env):
        """[(configuration file, {name: its entry})], plus notes for the self-check."""
        raise NotImplementedError


class FileClient(Client):
    """A client whose configuration this installer edits itself."""

    def paths(self, env, create=True):
        """The configuration files to change; with `create`, refuse when there is nowhere to register."""
        raise NotImplementedError

    def transform(self, text, entries):
        raise NotImplementedError

    def read_servers(self, text) -> dict:
        raise NotImplementedError

    def install(self, env, entries):
        notes = []
        for path in self.paths(env):
            text, bom = read_text(path)
            before = self.read_servers(text) if text else {}
            new = self.transform(text, entries)
            backup = write_text(env, path, text, new, bom)
            replaced = [n for n in entries if n in before and not is_ours(before[n])]
            notes.append(f"{path}" + (f"（替换了原来的 {', '.join(replaced)}）" if replaced else "")
                         + (f"，备份 {os.path.basename(backup)}" if backup else ""))
        return notes

    def uninstall(self, env):
        notes = []
        for path in self.paths(env, create=False):
            text, bom = read_text(path)
            if text is None:
                continue
            new = self.transform(text, {})
            if new == text:
                continue
            if new.strip():
                write_text(env, path, text, new, bom)
            else:  # nothing but our block was in it (the installer made the file): leave no empty file behind
                os.remove(path)
            notes.append(path)
        return notes

    def registered(self, env):
        found = []
        for path in self.paths(env, create=False):
            text, _ = read_text(path)
            found.append((path, self.read_servers(text) if text else {}))
        return found, []


class Codex(FileClient):
    key, label = "codex", "Codex"

    def transform(self, text, entries):
        return codex_text(text, entries)

    def folder(self, env):
        return env.environ.get("CODEX_HOME") or os.path.join(env.home, ".codex")

    def detect(self, env):
        return os.path.isdir(self.folder(env)) or bool(env.which("codex"))

    def paths(self, env, create=True):
        return [os.path.join(self.folder(env), "config.toml")]

    def read_servers(self, text):
        try:
            servers = tomllib.loads(text).get("mcp_servers", {})
        except tomllib.TOMLDecodeError:
            return {}
        return servers if isinstance(servers, dict) else {}


class Cursor(FileClient):
    key, label = "cursor", "Cursor（Grok Build）"

    def transform(self, text, entries):
        return cursor_text(text, entries)

    def detect(self, env):
        return os.path.isdir(os.path.join(env.home, ".cursor")) or bool(env.which("cursor"))

    def paths(self, env, create=True):
        return [os.path.join(env.home, ".cursor", "mcp.json")]

    def read_servers(self, text):
        try:
            servers = json.loads(text).get("mcpServers", {})
        except (ValueError, AttributeError):
            return {}
        return servers if isinstance(servers, dict) else {}

    def install(self, env, entries):
        # Cursor splits a command path at its spaces in some versions: give it the 8.3 form when there is one
        fixed = {n: dict(e, command=short_path(e["command"]) if " " in e["command"] else e["command"])
                 for n, e in entries.items()}
        notes = super().install(env, fixed)
        if any(" " in e["command"] for e in fixed.values()):
            notes.append("提醒：Python 的路径带空格，且没有 8.3 短路径；Cursor 若报找不到命令，请装一个路径不带空格的 Python")
        return notes


class Dsh(FileClient):
    key, label = "dsh", "dsh"

    def transform(self, text, entries):
        return dsh_text(text, entries)

    def folder(self, env):
        return env.environ.get("DSH_HOME") or os.path.join(env.home, ".dsh")

    def detect(self, env):
        return os.path.isdir(self.folder(env))

    def paths(self, env, create=True):
        profiles = [d for d in sorted(glob.glob(os.path.join(self.folder(env), "profiles", "*")))
                    if os.path.isfile(os.path.join(d, "cordis.yml"))
                    or os.path.isfile(os.path.join(d, "cordis.patch.yml"))]
        if create and not profiles:
            raise Refused(f"{self.folder(env)} 下没有 dsh 配置档（profiles\\<名字>\\cordis.yml）")
        return [os.path.join(d, "cordis.patch.yml") for d in profiles]

    def read_servers(self, text):
        """{serverName: {"command", "args"}} as far as one-line values show them (enough for is_ours())."""
        servers: dict = {}
        current: dict | None = None
        for line in text.splitlines():
            if line.startswith("-"):
                current = None
            if (m := YAML_SERVER.match(line)):
                current = servers[m.group(2)] = {"command": None, "args": []}
            elif current is not None and (m := re.match(r"^\s+command:\s*(.*?)\s*$", line)):
                raw = m.group(1)
                quoted = len(raw) >= 2 and raw[0] == raw[-1] == "'"
                current["command"] = raw[1:-1].replace("''", "'") if quoted else raw.strip('"')
            elif current is not None and (m := re.match(r"^\s+args:\s*\[(.*)\]\s*$", line)):
                current["args"] = [a.replace("''", "'") for a in re.findall(r"'((?:[^']|'')*)'", m.group(1))]
        return servers


class ClaudeCode(Client):
    """Claude Code keeps live state in .claude.json: registrations go through its own CLI (user scope)."""
    key, label = "claude", "Claude Code"

    def detect(self, env):
        return env.which("claude")

    def config(self, env):
        base = env.environ.get("CLAUDE_CONFIG_DIR")
        return os.path.join(base, ".claude.json") if base else os.path.join(env.home, ".claude.json")

    def guard(self, env):
        if env.sandbox and not env.environ.get("CLAUDE_CONFIG_DIR"):
            raise Refused("测试模式（--home）下要同时设 CLAUDE_CONFIG_DIR，否则会写进真实的 Claude Code 配置")

    def read(self, env):
        for _ in range(3):  # Claude Code may be rewriting it
            text, _bom = read_text(self.config(env))
            if text is None:
                return {}
            try:
                data = json.loads(text)
                return data if isinstance(data, dict) else {}
            except ValueError:
                time.sleep(0.5)
        raise Refused(f"{self.config(env)} 解析不了")

    def shadows(self, env, data=None):
        data = self.read(env) if data is None else data
        out = []
        for path, project in (data.get("projects") or {}).items():
            servers = (project or {}).get("mcpServers") or {}
            out += [f"项目 {path} 的本地登记 {n} 会盖住这次的登记；不需要它时在该项目文件夹里运行 "
                    f"claude mcp remove {n} -s local" for n in NAMES if n in servers]
        return out

    def install(self, env, entries):
        self.guard(env)
        exe, notes = self.detect(env), []
        before = self.read(env).get("mcpServers") or {}
        for name, e in entries.items():
            if name in before:
                env.run([exe, "mcp", "remove", name, "-s", "user"], timeout=120)
                if not is_ours(before[name]):
                    notes.append(f"替换了原来的 {name}")
            spec = json.dumps({"type": "stdio", "command": e["command"], "args": e["args"]}, ensure_ascii=False)
            r = env.run([exe, "mcp", "add-json", name, spec, "-s", "user"], timeout=120)
            if r.returncode:
                raise Refused(f"claude mcp add-json {name} 失败：{tail(r)}")
        data = self.read(env)
        after = data.get("mcpServers") or {}
        for name, e in entries.items():
            got = after.get(name) or {}
            if got.get("command") != e["command"] or list(got.get("args") or []) != e["args"]:
                raise Refused(f"登记后 {self.config(env)} 里的 {name} 和预期不符：{got}")
        return notes + self.shadows(env, data)

    def uninstall(self, env):
        self.guard(env)
        exe, notes = self.detect(env), []
        servers = self.read(env).get("mcpServers") or {}
        for name in NAMES:
            if is_ours(servers.get(name)):
                r = env.run([exe, "mcp", "remove", name, "-s", "user"], timeout=120)
                if r.returncode:
                    raise Refused(f"claude mcp remove {name} 失败：{tail(r)}")
                notes.append(name)
        if any(is_ours((self.read(env).get("mcpServers") or {}).get(n)) for n in NAMES):
            raise Refused("移除后 Claude Code 里还有本项目的登记")
        return notes

    def registered(self, env):
        data = self.read(env)
        return [(self.config(env), data.get("mcpServers") or {})], self.shadows(env, data)


CLIENTS = (ClaudeCode(), Codex(), Cursor(), Dsh())


# ---- Blender ---------------------------------------------------------------------------------------------------------

# What a Blender's profile holds: our extension (installed, enabled, its version) and Ferry's (`ferry`: its exporter's
# PLUGIN_VERSION, or its manifest's version, when enabled; `ferry_installed` when it is in user_default or enabled)
BLENDER_STATE = "exec(" + repr(f"""
import bpy, json, os, sys, tomllib
d = bpy.utils.user_resource('EXTENSIONS', path='user_default')
def version(folder):
    try:
        with open(os.path.join(folder, 'blender_manifest.toml'), 'rb') as f:
            return str(tomllib.load(f).get('version'))
    except (OSError, ValueError):
        return None
addons = bpy.context.preferences.addons.keys()
ferry = [k for k in addons if k == 'dbb_bridge' or k.endswith('.dbb_bridge')]
module = sys.modules.get(ferry[0]) if ferry else None
ferry_version = None
if module is not None:
    ferry_version = getattr(getattr(module, 'exporter', None), 'PLUGIN_VERSION', None) or version(
        os.path.dirname(getattr(module, '__file__', '') or ''))
print('DBMCP-STATE ' + json.dumps({{
    'enabled': 'bl_ext.user_default.{EXT_ID}' in addons,
    'installed': os.path.isfile(os.path.join(d, '{EXT_ID}', 'blender_manifest.toml')),
    'version': version(os.path.join(d, '{EXT_ID}')), 'folder': d,
    'ferry': ferry_version, 'ferry_installed': bool(ferry) or os.path.isdir(os.path.join(d, 'dbb_bridge'))}}))
""") + ")"


def blender_version(exe):
    """(major, minor) from the version folder next to blender.exe, or None."""
    folder = os.path.dirname(exe)
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    found = [tuple(int(x) for x in d.split(".")) for d in names
             if re.fullmatch(r"\d+\.\d+", d) and os.path.isdir(os.path.join(folder, d))]
    return max(found) if found else None


def find_blenders(env, explicit=()):
    """[(version, blender.exe)], one per version from 5.2 on: the ones given, else those under Program Files."""
    exes = list(explicit) or sorted(glob.glob(os.path.join(env.program_files, "Blender Foundation", "*",
                                                           "blender.exe")))
    found = {}
    for exe in exes:
        v = blender_version(exe)
        if v is None or v < MIN_BLENDER:
            continue
        if v not in found or os.path.basename(os.path.dirname(exe)) == f"Blender {v[0]}.{v[1]}":
            found[v] = exe
    return sorted(found.items())


def blender_state(env, version, exe):
    r = env.run([exe, "--background", "--python-expr", BLENDER_STATE], timeout=180,
                environ=env.blender_environ(version))
    for line in r.stdout.splitlines():
        if line.startswith("DBMCP-STATE "):
            return json.loads(line[len("DBMCP-STATE "):])
    raise Refused(f"读不到 {exe} 的扩展状态：{tail(r)}")


def blender_guard(env):
    if env.sandbox and not env.environ.get("BLENDER_USER_RESOURCES"):
        raise Refused("测试模式（--home）下要同时设 BLENDER_USER_RESOURCES，否则会装进真实的 Blender 配置")
    if "blender.exe" in env.processes():
        raise Skipped("Blender 正开着（它退出时会写回偏好设置）：关掉所有 Blender 后再运行一次")


def install_blender(env, package, blenders):
    blender_guard(env)
    zips = sorted(glob.glob(os.path.join(package, "blender", f"{EXT_ID}-*.zip")))
    if not zips:
        raise Refused(f"发布包里没有 blender\\{EXT_ID}-*.zip")
    if not blenders:
        raise Skipped("没有找到 Blender 5.2 或更新的版本；装好 Blender 后再运行一次（或用 --blender 指定）")
    notes = []
    for v, exe in blenders:
        r = env.run([exe, "--background", "--command", "extension", "install-file", "-r", "user_default", "-e",
                     zips[-1]], environ=env.blender_environ(v))
        state = blender_state(env, v, exe)  # install-file can end with 0 after a failure: look for ourselves
        if not (state["installed"] and state["enabled"]):
            raise Refused(f"Blender {v[0]}.{v[1]} 没装上扩展（{state}）：{tail(r)}")
        notes.append(f"Blender {v[0]}.{v[1]}：已安装并启用（{state['folder']}）")
    return notes


def uninstall_blender(env, blenders):
    blender_guard(env)
    notes = []
    for v, exe in blenders:
        if not blender_state(env, v, exe)["installed"]:
            continue
        r = env.run([exe, "--background", "--command", "extension", "remove", f"user_default.{EXT_ID}"],
                    environ=env.blender_environ(v))
        if blender_state(env, v, exe)["installed"]:
            raise Refused(f"Blender {v[0]}.{v[1]} 的扩展没删掉：{tail(r)}")
        notes.append(f"Blender {v[0]}.{v[1]}")
    return notes


# ---- Daz Studio ------------------------------------------------------------------------------------------------------

def registry_daz_dir():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\DAZ\Studio6") as key:
            return os.path.normpath(winreg.QueryValueEx(key, "InstallPath-64")[0])
    except (ImportError, OSError):
        return None


def daz_plugins(env, daz_dir=None):
    if env.daz_plugins:
        return env.daz_plugins
    if env.sandbox:
        raise Refused("测试模式（--home）下要同时给 --daz-plugins，否则会装进真实的 DAZ Studio")
    root = daz_dir or registry_daz_dir() or os.path.join(env.program_files, "DAZ 3D", "DAZStudio6")
    if not os.path.isfile(os.path.join(root, "DAZStudio.exe")):
        raise Skipped(f"没有找到 DAZ Studio 6（{root}）；装在别处时用 --daz-dir 指定")
    return os.path.join(root, "plugins")


def daz_guard(env):
    if "dazstudio.exe" in env.processes():
        raise Skipped("DAZ Studio 正开着（它锁住了插件文件夹里的 DLL）：关掉所有 DAZ Studio 后再运行一次")


def elevated(env, parameters):
    """env.elevate, with Windows' refusal to ask (not the user's no) told as such."""
    try:
        return env.elevate(parameters)
    except OSError as e:
        raise Refused(f"没能弹出 UAC 请求管理员权限（Windows 错误 {e.winerror}：{e.strerror}）；"
                      "在资源管理器里双击发布包的 install.cmd 再试") from None


def install_daz(env, package, plugins):
    src = os.path.join(package, "daz", DLL)
    if not os.path.isfile(src):
        raise Refused(f"发布包里没有 daz\\{DLL}")
    dst = os.path.join(plugins, DLL)
    if os.path.isfile(dst) and sha256(dst) == sha256(src):
        return [f"{dst} 已是这个版本"]
    daz_guard(env)
    try:
        shutil.copyfile(src, dst)
    except PermissionError:
        if elevated(env, f'/c copy /y "{src}" "{dst}"') is None:
            raise Refused("没有得到管理员权限（UAC 被拒绝），插件没有装上") from None
    if not os.path.isfile(dst) or sha256(dst) != sha256(src):
        raise Refused(f"插件没有复制到 {dst}")
    return [f"{dst}（DAZ Studio 下次启动时加载）"]


def uninstall_daz(env, plugins):
    dst = os.path.join(plugins, DLL)
    if not os.path.isfile(dst):
        return []
    daz_guard(env)
    try:
        os.remove(dst)
    except PermissionError:
        if elevated(env, f'/c del /f /q "{dst}"') is None:
            raise Refused("没有得到管理员权限（UAC 被拒绝），插件没有删掉") from None
    if os.path.isfile(dst):
        raise Refused(f"{dst} 没有删掉")
    return [dst]


# ---- the server and the record ---------------------------------------------------------------------------------------

def python_version(env, exe):
    if os.path.normcase(os.path.abspath(exe)) == os.path.normcase(os.path.abspath(sys.executable)):
        return sys.version_info[:2]
    try:
        r = env.run([exe, "-I", "-c", "import sys; print('%d %d' % sys.version_info[:2])"], timeout=60)
        return tuple(int(x) for x in r.stdout.split()) or None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def install_server(env, package):
    src = os.path.join(package, "server")
    if not os.path.isfile(os.path.join(src, SERVER_SCRIPT)):
        raise Refused(f"发布包里没有 server\\{SERVER_SCRIPT}")
    if os.path.isdir(env.server_dir):
        shutil.rmtree(env.server_dir)
    shutil.copytree(src, env.server_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return [env.server_dir]


def record_path(env):
    return os.path.join(env.data, "install.json")


def read_record(env):
    try:
        with open(record_path(env), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def server_version(folder):
    """The version of the server in `folder` (a release's or the installed `server`), or None."""
    try:
        with open(os.path.join(folder, "dbmcp", "__init__.py"), encoding="utf-8") as f:
            found = re.search(r'__version__ = "([^"]+)"', f.read())
    except OSError:
        return None
    return found.group(1) if found else None


# ---- the commands ----------------------------------------------------------------------------------------------------

class Report:
    MARKS = {"ok": "✓", "skip": "–", "fail": "✗", "info": " ", "note": "!"}

    def __init__(self):
        self.lines = []

    def add(self, kind, title, notes=()):
        self.lines.append((kind, title))
        print(f"{self.MARKS[kind]} {title}", flush=True)
        for note in notes:
            print(f"    {note}", flush=True)

    def step(self, title, fn, *args):
        try:
            notes = fn(*args)
        except Skipped as e:
            self.add("skip", f"{title}：跳过。{e}")
        except Refused as e:
            self.add("fail", f"{title}：没有完成。{e}")
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            self.add("fail", f"{title}：没有完成。{type(e).__name__}: {e}")
        else:
            self.add("ok", title, notes or ())
            return True
        return False

    def count(self, kind):
        return sum(1 for k, _ in self.lines if k == kind)


def interactive():
    """Whether a person can answer on stdin: a console, not a pipe or NUL (which isatty() also calls a tty on
    Windows)."""
    if not sys.stdin.isatty():
        return False
    try:
        import ctypes
        import msvcrt
        mode = ctypes.c_ulong()
        handle = msvcrt.get_osfhandle(sys.stdin.fileno())
        return bool(ctypes.WinDLL("kernel32").GetConsoleMode(ctypes.c_void_p(handle), ctypes.byref(mode)))
    except (ImportError, OSError, AttributeError, ValueError):
        return True


def chosen_clients(env, args):
    wanted = set(args.clients.split(",")) if args.clients else None
    return [c for c in CLIENTS if (wanted is None or c.key in wanted)]


def install(env, args, package):
    python = os.path.abspath(args.python) if args.python else sys.executable
    version = python_version(env, python)
    if version is None or version < MIN_PYTHON:
        print(f"✗ {python} 是 Python {'.'.join(map(str, version or ())) or '?'}，需要 3.13 或更新的版本。"
              "装好后再运行 install.cmd，或用 --python 指定。")
        return 2
    skip = set(args.skip.split(",")) if args.skip else set()
    clients = [c for c in chosen_clients(env, args) if "clients" not in skip]
    blenders = find_blenders(env, args.blender or ()) if "blender" not in skip else []
    print(f"DazBlenderMCP {__version__} 安装")
    print(f"  服务器装到 {env.server_dir}，用 {python}（Python {version[0]}.{version[1]}）运行")
    if "clients" not in skip:  # skipped: said in the step list, not as "none found"
        print("  登记到：" + ("、".join(c.label for c in clients if c.detect(env)) or "（没检测到客户端）"))
    if "blender" not in skip:
        print("  Blender 扩展装到：" + ("、".join(f"{v[0]}.{v[1]}" for v, _ in blenders) or "（没找到 Blender 5.2+）"))
    if "daz" not in skip:
        print("  DAZ Studio 插件：复制进 DAZ 的 plugins 文件夹（需要时会弹出 UAC）")
    if not args.yes and interactive():
        try:
            answer = input("继续吗？[Y/n] ")
        except EOFError:
            answer = "n"
        if answer.strip().lower() not in ("", "y", "yes", "是"):
            print("没有做任何改动。")
            return 1
    report = Report()
    if not report.step("服务器", install_server, env, package):
        return 1
    entries = {name: entry(env, python, name) for name in NAMES}
    done = []
    for client in clients:
        if not client.detect(env):
            report.add("info", f"{client.label}：没检测到，跳过")
        elif report.step(f"登记到 {client.label}", client.install, env, entries):
            done.append(client.key)
    if "blender" not in skip:
        report.step("Blender 扩展", install_blender, env, package, blenders)
    if "daz" not in skip:
        report.step("DAZ Studio 插件", lambda: install_daz(env, package, daz_plugins(env, args.daz_dir)))
    record = read_record(env)
    record.update({"version": __version__, "python": python, "installed": time.strftime("%Y-%m-%d %H:%M:%S"),
                   "clients": sorted(set(record.get("clients", [])) | set(done)),
                   "blenders": sorted({*record.get("blenders", []), *(exe for _, exe in blenders)})})
    with open(record_path(env), "w", encoding="utf-8") as f:
        json.dump(record, f, ensure_ascii=False, indent=1)
    return finish(report, "安装")


def uninstall(env, args):
    record = read_record(env)
    report = Report()
    skip = set(args.skip.split(",")) if args.skip else set()
    if "clients" not in skip:
        for client in chosen_clients(env, args):
            if client.detect(env):
                report.step(f"从 {client.label} 移除登记", client.uninstall, env)
    if "blender" not in skip:
        blenders = find_blenders(env, args.blender or record.get("blenders") or ())
        report.step("Blender 扩展", uninstall_blender, env, blenders)
    if "daz" not in skip:
        report.step("DAZ Studio 插件", lambda: uninstall_daz(env, daz_plugins(env, args.daz_dir)))
    if report.count("fail") == 0 and report.count("skip") == 0:
        report.step("本机文件", remove_data, env)
    else:
        report.add("info", f"{env.data} 先留着：上面有没做完的步骤，处理后再运行一次 uninstall.cmd")
    return finish(report, "卸载")


def remove_data(env):
    if os.path.isdir(env.data):
        shutil.rmtree(env.data)
    return [env.data]


# ---- the self-check (plan item 26) -----------------------------------------------------------------------------------

def same_files(package_dir, installed_dir):
    """Whether `installed_dir` holds each file of `package_dir` with the same bytes (Python caches left out)."""
    for root, dirs, files in os.walk(package_dir):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if name.endswith(".pyc"):
                continue
            src = os.path.join(root, name)
            dst = os.path.join(installed_dir, os.path.relpath(src, package_dir))
            if not os.path.isfile(dst) or sha256(src) != sha256(dst):
                return False
    return True


def version_tuple(text):
    """'0.3.0-dev' -> (0, 3, 0); () when it does not start with a number."""
    found = re.match(r"\d+(?:\.\d+)*", text) if isinstance(text, str) else None
    return tuple(int(p) for p in found.group().split(".")) + (0, 0, 0) if found else ()


def same_path(a, b):
    return os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))


def registration_problem(env, server, name, pythons):
    """(what is wrong, how to fix it) with one client's entry `name`, or None when it starts the installed server
    with a Python 3.13+. `pythons` caches each command's version."""
    if not isinstance(server, dict):
        return "没有登记", "运行 install.cmd"
    command = str(server.get("command") or "")
    args = [str(a) for a in server.get("args") or ()]
    if not is_ours(server):
        return f"登记的是别的程序（{command[:200]}）", "运行 install.cmd，会换成本项目的"
    if not os.path.isfile(command):
        return f"登记的 Python 不存在：{command}", "运行 install.cmd（会改用它找到的 Python）"
    script = next(a for a in args if a.endswith(SERVER_SCRIPT))
    if not os.path.isfile(script):
        return f"登记的服务器不存在：{script}", "运行 install.cmd"
    want = entry(env, command, name)["args"]
    if not same_path(script, want[1]):
        return f"登记的是另一份服务器：{script}", f"运行 install.cmd，改成装着的这份（{want[1]}）"
    if len(args) != len(want) or any(a != w and not same_path(a, w) for a, w in zip(args, want)):
        return f"参数不对：{' '.join(args)[:300]}", "运行 install.cmd"
    if command not in pythons:
        pythons[command] = python_version(env, command)
    version = pythons[command]
    if version is None or version < MIN_PYTHON:
        return (f"登记的 Python 是 {'.'.join(map(str, version or ())) or '?'}，需要 3.13 或更新的版本",
                "装好 Python 3.13 或更新的版本后运行 install.cmd，或用 --python 指定")
    return None


def check_server(env, report, package, record):
    version = server_version(env.server_dir)
    if version is None:
        report.add("fail", f"服务器：没有安装（{env.server_dir}）", ["修法：运行 install.cmd"])
        return None
    shipped = os.path.join(package, "server") if package else ""
    if shipped and os.path.isfile(os.path.join(shipped, SERVER_SCRIPT)):
        if same_files(shipped, env.server_dir):
            report.add("ok", f"服务器 {version}：与发布包里的相同（{env.server_dir}）")
        else:
            report.add("fail", f"服务器 {version}：和这个发布包（{server_version(shipped)}）里的不同（{env.server_dir}）",
                       ["修法：运行这个发布包的 install.cmd"])
    else:
        report.add("ok", f"服务器 {version}（{env.server_dir}）")
    python = record.get("python")
    if python:
        found = python_version(env, python) if os.path.isfile(python) else None
        if found is None:
            report.add("fail", f"安装时用的 Python 不在了：{python}", ["修法：运行 install.cmd（会改用它找到的 Python）"])
        elif found < MIN_PYTHON:
            report.add("fail", f"安装时用的 Python 是 {found[0]}.{found[1]}，需要 3.13 或更新的版本：{python}",
                       ["修法：装好 Python 3.13 或更新的版本后运行 install.cmd，或用 --python 指定"])
        else:
            report.add("ok", f"Python {found[0]}.{found[1]}（{python}）")
    return version


def check_client(env, report, client, pythons):
    if not client.detect(env):
        report.add("skip", f"{client.label}：没检测到，跳过")
        return
    try:
        found, notes = client.registered(env)
    except Refused as e:
        report.add("fail", f"{client.label}：{e}", ["修法：改好这个文件后运行 install.cmd"])
        return
    if not found:
        report.add("fail", f"{client.label}：没有配置文件，没有登记", ["修法：运行 install.cmd"])
    for path, servers in found:
        where = f"{client.label}（{path}）" if len(found) > 1 else client.label
        problems = {n: registration_problem(env, servers.get(n), n, pythons) for n in NAMES}
        for name, problem in problems.items():
            if problem:
                report.add("fail", f"{where}：{name} {problem[0]}", [f"修法：{problem[1]}"])
        if not any(problems.values()):
            report.add("ok", f"{where}：daz 和 blender 已登记" + ("" if len(found) > 1 else f"（{path}）"))
    for note in notes:
        report.add("note", note)


def check_ferry(report, where, version, fix):
    """Ferry (DazBlenderBridge) on one side: needed by the link tools only."""
    if version is None:
        report.add("skip", f"{where}：没有 Ferry（DazBlenderBridge）。DAZ 和 Blender 之间互传（send_to_blender 等）要它，"
                           "不互传就不用装")
    elif version_tuple(version) < FERRY_LEAST:
        report.add("fail", f"{where}：Ferry {version} 太旧，互传要 0.2.0 起", [f"修法：{fix}"])
    elif version_tuple(version) < FERRY_UPDATES:
        report.add("note", f"{where}：Ferry {version}。互传能用；只送姿势或滑杆（update）要 0.3.0 起")
    else:
        report.add("ok", f"{where}：Ferry {version}")


def check_blender(env, report, blenders, version):
    for v, exe in blenders:
        label = f"Blender {v[0]}.{v[1]}"
        try:
            s = blender_state(env, v, exe)
        except Refused as e:
            report.add("fail", f"{label}：{e}", ["修法：确认这个 Blender 能正常打开，再运行一次"])
            continue
        if not s["installed"]:
            report.add("fail", f"{label}：没装扩展", ["修法：运行 install.cmd（装了新版本的 Blender 后要再运行一次）"])
        elif not s["enabled"]:
            report.add("fail", f"{label}：扩展装了但没启用",
                       ["修法：在 Blender 的 编辑 > 偏好设置 > 扩展 里启用 DazBlenderMCP，或运行 install.cmd"])
        elif version and s.get("version") != version:
            report.add("fail", f"{label}：扩展是 {s.get('version')}，服务器是 {version}", ["修法：关掉 Blender 后运行 install.cmd"])
        else:
            report.add("ok", f"{label}：扩展 {s.get('version')} 已安装并启用")
        if s.get("ferry_installed") and not s.get("ferry"):
            report.add("note", f"{label}：Ferry 的扩展装了但没启用，互传用不了；要用时在偏好设置 > 扩展 里启用")
        else:
            check_ferry(report, label, s.get("ferry"), "在这个 Blender 里装 Ferry 0.3.0 或更新的版本")


def ferry_in_daz(env):
    """(version, file) of Ferry's Daz scripts in the first content directory that has them, or (None, None)."""
    for folder in env.daz_content_dirs():
        path = os.path.join(folder, FERRY_SCRIPT)
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                found = re.search(r'PLUGIN_VERSION\s*=\s*"([^"]+)"', f.read())
        except OSError:
            continue
        return (found.group(1) if found else "?"), path
    return None, None


def check_daz(env, report, package, daz_dir):
    try:
        dst = os.path.join(daz_plugins(env, daz_dir), DLL)
    except (Refused, Skipped) as e:
        report.add("skip", f"DAZ Studio：{e}")
        return
    src = os.path.join(package, "daz", DLL) if package else ""
    if not os.path.isfile(dst):
        report.add("fail", f"DAZ Studio 插件：没有安装（{dst}）", ["修法：关掉 DAZ Studio 后运行 install.cmd"])
    elif src and os.path.isfile(src) and sha256(src) != sha256(dst):
        report.add("fail", f"DAZ Studio 插件：和这个发布包里的不同（{dst}）", ["修法：关掉 DAZ Studio 后运行这个发布包的 install.cmd"])
    else:
        report.add("ok", f"DAZ Studio 插件：已安装（{dst}）" + ("，与发布包里的相同" if src and os.path.isfile(src) else ""))
    version, path = ferry_in_daz(env)
    check_ferry(report, "DAZ Studio" + (f"（{path}）" if path else ""), version,
                "装 Ferry 0.3.0 或更新的版本（它把 DAZ 脚本和 Blender 扩展一起装好）")


def check_running(env, report, version):
    root = env.mailbox_root
    for app in NAMES:
        label = mailbox.APPS[app]
        live = mailbox.listeners(root, app, clean=False)
        if not live:
            report.add("skip", f"{label}：现在没有在监听（用的时候打开它就行）")
        for p in live:
            plugin = p["program"].get("plugin_version")
            if version and plugin != version:
                report.add("note", f"{label}（pid {p['pid']}）在监听，但插件是 {plugin}，服务器是 {version}：重开 {label} "
                                   "才会用上新装的")
            else:
                report.add("ok", f"{label}（pid {p['pid']}）在监听")


def status(env, args, package=None):
    """The self-check: read only, one ✓ or ✗ per item and a fix after each ✗ (! only worth knowing, – not there or
    not needed). 1 when it found a problem."""
    record = read_record(env)
    report = Report()
    print(f"DazBlenderMCP {__version__} 自检：只读，不改任何东西。")
    version = check_server(env, report, package, record)
    pythons = {}
    for client in CLIENTS:
        check_client(env, report, client, pythons)
    blenders = dict(find_blenders(env, args.blender or ()))
    if not args.blender:  # also the ones installed into earlier, wherever they are
        blenders.update(find_blenders(env, record.get("blenders") or ()))
    check_blender(env, report, sorted(blenders.items()), version)
    check_daz(env, report, package, args.daz_dir)
    check_running(env, report, version)
    if env.smart_app_control() == 1:
        report.add("note", "Windows 的智能应用控制开着：它会拦下没有签名的 DLL，DAZ Studio 可能载入不了本项目的插件。"
                           "Blender 扩展是纯 Python，不受影响")
    problems = report.count("fail")
    print(f"发现 {problems} 个问题，修法见上面每个 ✗ 下面；修好后再运行一次自检。" if problems else "没有发现问题。")
    return 1 if problems else 0


def finish(report, what):
    failed, skipped = report.count("fail"), report.count("skip")
    if failed:
        print(f"{what}有 {failed} 步没有完成，见上面的 ✗。")
    elif skipped:
        print(f"{what}完成，有 {skipped} 步跳过，见上面的 –。")
    else:
        print(f"{what}完成。" + ("重开 AI 客户端（Claude Code、Codex、Cursor、dsh）后就能用 daz 和 blender 两个服务器。"
                                if what == "安装" else ""))
    return 1 if failed else 0


def parse(argv):
    p = argparse.ArgumentParser(prog="install.py", description="DazBlenderMCP 的安装、卸载和状态。")
    p.add_argument("action", nargs="?", default="install", choices=("install", "uninstall", "status"))
    p.add_argument("--skip", help="跳过这些步骤，逗号分隔：" + ",".join(STEPS))
    p.add_argument("--clients", help="只处理这些客户端，逗号分隔：" + ",".join(c.key for c in CLIENTS))
    p.add_argument("--python", help="登记这个 Python（默认：运行本脚本的 Python）")
    p.add_argument("--blender", action="append", help="只处理这个 blender.exe（可写多次）")
    p.add_argument("--daz-dir", help="DAZ Studio 6 的安装文件夹（默认从注册表读）")
    p.add_argument("--package", help="发布包文件夹（默认：install.py 所在的文件夹）")
    p.add_argument("--yes", action="store_true", help="不问，直接做")
    # tests only: keep everything inside a temporary folder
    p.add_argument("--home", help=argparse.SUPPRESS)
    p.add_argument("--daz-plugins", help=argparse.SUPPRESS)
    p.add_argument("--mailbox", help=argparse.SUPPRESS)
    p.add_argument("--program-files", help=argparse.SUPPRESS)
    return p.parse_args(argv)


def main(argv=None, package=None):
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and not stream.isatty():  # piped (tests): UTF-8 whatever the code page
            reconfigure(encoding="utf-8", errors="replace")
    args = parse(argv)
    env = Env(home=args.home, program_files=args.program_files, daz_plugins=args.daz_plugins, mailbox=args.mailbox)
    package = os.path.abspath(args.package or package or ".")
    if args.action == "install":
        return install(env, args, package)
    if args.action == "uninstall":
        return uninstall(env, args)
    return status(env, args, package)
