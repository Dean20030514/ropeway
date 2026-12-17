# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""Plan item 6 acceptance: install, use and uninstall the release package in a throwaway home (heavy: Blender 5.2 and
5.3 several times in the background, one isolated Daz Studio run).

usage: python -I tests/install/accept_item6.py [--package <release folder>] [--no-daz] [--keep]

The release folder (default release/DazBlenderMCP-<version>, from cargo xtask build-release) is copied into a folder
whose path has spaces and Chinese, under work/install-runs/, next to a throwaway home and the folders the clients,
Blender and Daz Studio are pointed at (CLAUDE_CONFIG_DIR, CODEX_HOME, DSH_HOME, BLENDER_USER_RESOURCES,
--daz-plugins; Claude desktop's configuration is under the throwaway home's AppData). Old `daz` registrations
(DazScriptServer's) and other entries are put there first. Then, through
install.cmd and uninstall.cmd as a user runs them:
  refusals   a package without dbmcp.exe (an antivirus took it); config files that do not parse; --home without
             the other locations redirected
  blender on a running Blender makes the Blender step skip, installing nothing
  install    dbmcp.exe copied and all five clients registered with it, old `daz` replaced, other entries kept,
             backups made, the Claude Code
             project-local `daz` reported; `claude mcp list` connects; Blender 5.2 and 5.3 have the extension;
             status.cmd, the self-check, finds nothing wrong (plan item 26)
  use        each client's registered command reaches a background Blender 5.2 and 5.3 (`--command dbmcp`, which the
             installed extension provides) and an isolated Daz Studio (cargo xtask daz-run) that loads the installed
             plugin, the same file as the release's; get_app_info answers with that program's pid. While Daz runs,
             the Daz step skips.
  uninstall  every registration, extension, the plugin and .dazblendermcp gone; the files equal their originals
             without the old `daz`; the project-local `daz` kept
The user's real Claude Code, Claude desktop, Codex, Cursor and dsh registrations, Blender profiles, Daz plugins folder
and ~/.dazblendermcp are compared before and after. --no-daz leaves out the Daz Studio run (it needs the release's DLL
installed in Program Files, which needs the user's approval). --keep keeps the throwaway folders.
Writes work/install-runs/item6-<time>.json; exit 0 = every check passed, 2 = usage, 3 = Daz or Blender is open.
"""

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

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import _support  # noqa: E402,F401  (puts src on sys.path)
from dbmcp import __version__, mailbox  # noqa: E402
from mcp_client import Client, data_of, text_of  # noqa: E402

# The old registrations the installer replaces and what it keeps, the same as rust/tests/installer.rs (they were
# tests/test_installer.py's until plan item 37)
CODEX = """model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\\Tools\\node_repl.exe'
args = []

# the old Daz bridge
[mcp_servers.daz]
command = "uvx"
args = ["daz-mcp-server@0.10.0"]

[mcp_servers.daz.env]
DAZ_PORT = "18811"
"""

CODEX_WITHOUT_DAZ = """model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\\Tools\\node_repl.exe'
args = []

# the old Daz bridge
"""

DSH = """# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

# DAZ Studio bridge through DazScriptServer.
- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        command: 'C:\\Python314\\Scripts\\uvx.exe'
        args: [ 'daz-mcp-server@0.10.0' ]
"""

DSH_WITHOUT_DAZ = """# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

"""

# Claude desktop's configuration: other settings and servers the installer keeps
DESKTOP = {"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}},
           "preferences": {"menuBarEnabled": False, "名字": "张三"}}

NAME = f"DazBlenderMCP-{__version__}"
DRIVER = ["cargo", "xtask", "daz-run"]  # run with cwd=ROOT (plan item 36)
DAZ_SCRIPT = os.path.join(ROOT, "tests", "install", "item6_daz.dsa")
DAZ_CHECK = os.path.join(ROOT, "tests", "install", "check_item6_daz.py")
DLL = "dsp_DazBlenderMCP.dll"
EXT_ID = "dazblender_mcp"
NAMES = ("daz", "blender")
REAL_DLL = os.path.join(r"C:\Program Files\DAZ 3D\DAZStudio6\plugins", DLL)
OLD = {"type": "stdio", "command": "npx", "args": ["-y", "daz-mcp-server@0.10.0"]}
OTHER = {"type": "stdio", "command": r"C:\nonexistent\other-server.exe", "args": []}
CURSOR = {"mcpServers": {"daz": {"command": "npx", "args": ["daz-mcp-server"]}, "other": {"command": "other.exe"}}}
# Claude desktop (plan item 28): its other settings and servers, and an old `daz`
DESKTOP_OLD = dict(DESKTOP, mcpServers=dict(DESKTOP["mcpServers"], daz={"command": "npx", "args": ["daz-mcp-server"]}))
SANDBOX_REFUSAL = "测试模式（--home）下要同时"


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read(path):
    try:
        with open(path, encoding="utf-8", newline="") as f:
            return f.read()
    except FileNotFoundError:
        return None


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def load_json(path):
    for _ in range(5):  # a running Claude Code may be rewriting it
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return None
        except ValueError:
            time.sleep(0.5)
    raise ValueError(f"{path} does not parse")


class Paths:
    def __init__(self, base):
        j = os.path.join
        self.base = base
        self.package = j(base, "下载 目录", NAME)
        self.home = j(base, "家 目录")
        self.claude = j(base, "claude 配置")
        self.codex = j(base, "codex 配置")
        self.dsh = j(base, "dsh 配置")
        self.blender = j(base, "blender 配置")
        self.plugins = j(base, "daz plugins")
        self.temp = j(base, "temp")
        self.mailbox = j(base, "mailbox")
        for folder in (self.home, self.claude, self.codex, self.dsh, self.blender, self.plugins, self.temp):
            os.makedirs(folder, exist_ok=True)

    def environ(self, **changes):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.claude, CODEX_HOME=self.codex, DSH_HOME=self.dsh,
                   BLENDER_USER_RESOURCES=self.blender, TEMP=self.temp, TMP=self.temp, DBMCP_NO_PAUSE="1")
        for name in ("DBMCP_ACTION", "DBMCP_MAILBOX"):
            env.pop(name, None)
        for name, value in changes.items():
            if value is None:
                env.pop(name, None)
            else:
                env[name] = value
        return env

    def sandbox_args(self):
        return ["--home", self.home, "--daz-plugins", self.plugins]

    @property
    def claude_json(self):
        return os.path.join(self.claude, ".claude.json")

    @property
    def codex_toml(self):
        return os.path.join(self.codex, "config.toml")

    @property
    def cursor_json(self):
        return os.path.join(self.home, ".cursor", "mcp.json")

    def dsh_patch(self, profile):
        return os.path.join(self.dsh, "profiles", profile, "cordis.patch.yml")

    @property
    def desktop_json(self):
        # with --home the installer looks for Claude desktop under the home's AppData only
        return os.path.join(self.home, "AppData", "Local", "Claude-Data", "claude_item6", "claude_desktop_config.json")


def seed(p):
    """The state before the install: old `daz` registrations (DazScriptServer's) and entries of other servers."""
    # Claude Code 2.1.337 checks servers in `claude mcp list` only in a trusted folder: trust the one it runs in
    write(p.claude_json, json.dumps({"mcpServers": {"daz": OLD, "other": OTHER},
                                     "projects": {"E:/game": {"mcpServers": {"daz": OLD}},
                                                  p.base.replace("\\", "/"): {"hasTrustDialogAccepted": True}}},
                                    indent=2))
    write(p.codex_toml, CODEX)
    write(p.cursor_json, json.dumps(CURSOR, indent=2))
    write(p.desktop_json, json.dumps(DESKTOP_OLD, ensure_ascii=False, indent=2))
    for profile in ("desktop", "web"):
        write(os.path.join(p.dsh, "profiles", profile, "cordis.yml"), "brand: deepseek\n")
    write(p.dsh_patch("desktop"), DSH)


def run_script(p, script, args, environ, timeout=900):
    """Run install.cmd or uninstall.cmd from the package the way a console does; (exit code, output)."""
    def quote(a):
        return f'"{a}"' if (" " in a or not a) else a
    line = 'cmd /d /s /c "' + " ".join([f'"{os.path.join(p.package, script)}"', *map(quote, args)]) + '"'
    r = subprocess.run(line, env=environ, cwd=p.base, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", stdin=subprocess.DEVNULL, timeout=timeout)
    return r.returncode, r.stdout + r.stderr


def processes():
    """The names of the running programs, lower case."""
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True, errors="replace").stdout
    return {line.split('","')[0].strip('"').lower() for line in out.splitlines() if line.startswith('"')}


def find_blenders():
    """[((major, minor), blender.exe)] from 5.2 on under Program Files, one per version, as the installer finds them."""
    found = {}
    pattern = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Blender Foundation", "*", "blender.exe")
    for exe in sorted(glob.glob(pattern)):
        folder = os.path.dirname(exe)
        for v in (tuple(map(int, n.split("."))) for n in os.listdir(folder) if re.fullmatch(r"\d+\.\d+", n)):
            if v >= (5, 2) and (v not in found or os.path.basename(folder) == f"Blender {v[0]}.{v[1]}"):
                found[v] = exe
    return sorted(found.items())


def yaml_scalar(text):
    text = text.strip()
    if text.startswith("'") and text.endswith("'"):
        return text[1:-1].replace("''", "'")
    return text.strip('"')


def dsh_servers(text):
    """{name: {"command", "args"}} of the MCP rows of a dsh cordis.patch.yml, written as the installer writes them."""
    found, name = {}, None
    for line in text.splitlines():
        key, _, value = line.strip().partition(": ")
        if key == "serverName":
            name = yaml_scalar(value)
            found[name] = {}
        elif name and key == "command":
            found[name]["command"] = yaml_scalar(value)
        elif name and key == "args":
            found[name]["args"] = [yaml_scalar(a) for a in re.findall(r"'(?:[^']|'')*'|\"[^\"]*\"|[^,\[\]\s]+", value)]
    return found


def failed_steps(out):
    return sum(1 for line in out.splitlines() if line.startswith("✗ "))


def real_state():
    """What this run must not change in the user's real setup."""
    home = os.path.expanduser("~")
    state = {}
    claude = load_json(os.path.join(home, ".claude.json")) or {}
    state["claude user"] = claude.get("mcpServers")
    state["claude projects"] = {k: v.get("mcpServers") for k, v in (claude.get("projects") or {}).items()
                                if isinstance(v, dict) and v.get("mcpServers")}
    files = [os.path.join(home, ".codex", "config.toml"), os.path.join(home, ".cursor", "mcp.json"),
             *sorted(glob.glob(os.path.join(home, ".dsh", "profiles", "*", "cordis.patch.yml")))]
    state["files"] = {f: digest(f) if os.path.isfile(f) else None for f in files}
    # Claude desktop rewrites its own configuration while it runs: compare the servers only
    local = os.environ.get("LOCALAPPDATA", os.path.join(home, "AppData", "Local"))
    roaming = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
    desktop = [*glob.glob(os.path.join(local, "Claude-Data", "claude_*", "claude_desktop_config.json")),
               *glob.glob(os.path.join(local, "Packages", "Claude_*", "LocalCache", "Roaming", "Claude",
                                       "claude_desktop_config.json")),
               *glob.glob(os.path.join(roaming, "Claude", "claude_desktop_config.json"))]
    state["claude desktop"] = {f: (load_json(f) or {}).get("mcpServers") for f in sorted(desktop)}
    appdata = os.environ.get("APPDATA", os.path.join(home, "AppData", "Roaming"))
    for v in ("5.2", "5.3"):
        folder = os.path.join(appdata, "Blender Foundation", "Blender", v)
        ext = os.path.join(folder, "extensions", "user_default")
        prefs = os.path.join(folder, "config", "userpref.blend")
        state[f"blender {v}"] = {"extensions": sorted(os.listdir(ext)) if os.path.isdir(ext) else None,
                                 "userpref": digest(prefs) if os.path.isfile(prefs) else None}
    plugins = os.path.dirname(REAL_DLL)
    state["daz plugins"] = sorted(os.listdir(plugins)) if os.path.isdir(plugins) else None
    state["daz dll"] = digest(REAL_DLL) if os.path.isfile(REAL_DLL) else None
    data = os.path.join(home, ".dazblendermcp")
    state["dazblendermcp"] = sorted(os.listdir(data)) if os.path.isdir(data) else None
    return state


class Run:
    def __init__(self, p, record):
        self.p, self.record = p, record

    def check(self, name, ok, detail: object = ""):
        self.record["checks"].append({"check": name, "ok": bool(ok), "detail": detail})
        print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {detail}"), flush=True)
        return ok

    def output(self, label, code, out):
        self.record["outputs"].append({"step": label, "exit": code, "output": out})

    # ---- refusals and the running-Blender skip ----------------------------------------------------------------

    def refusals(self):
        p = self.p
        # an antivirus or Smart App Control may take the unsigned dbmcp.exe out of the package
        gutted = Paths.__new__(Paths)
        gutted.base, gutted.package = p.base, os.path.join(p.base, "缺 exe", NAME)
        shutil.copytree(p.package, gutted.package, ignore=shutil.ignore_patterns("dbmcp.exe"))
        code, out = run_script(gutted, "install.cmd", p.sandbox_args(), p.environ())
        self.output("no dbmcp.exe", code, out)
        self.check("a package without dbmcp.exe: install.cmd says so before any change (exit 2)",
                   code == 2 and "发布包里没有 dbmcp.exe" in out
                   and not os.path.exists(os.path.join(p.home, ".dazblendermcp")), out[-800:])

        bad_home, bad_codex = os.path.join(p.base, "坏 配置"), os.path.join(p.base, "坏 codex")
        bad_json, bad_toml = '{\n  // a comment\n  "mcpServers": {}\n}\n', 'model = "gpt-6\n'
        write(os.path.join(bad_home, ".cursor", "mcp.json"), bad_json)
        write(os.path.join(bad_codex, "config.toml"), bad_toml)
        code, out = run_script(p, "install.cmd", ["--home", bad_home, "--clients", "cursor,codex", "--skip",
                                                  "blender,daz"], p.environ(CODEX_HOME=bad_codex))
        self.output("bad config files", code, out)
        left = sorted(os.listdir(os.path.join(bad_home, ".cursor"))) + sorted(os.listdir(bad_codex))
        self.check("mcp.json with a comment and a broken config.toml: both left alone, no backup, reported (exit 1)",
                   code == 1 and read(os.path.join(bad_home, ".cursor", "mcp.json")) == bad_json
                   and read(os.path.join(bad_codex, "config.toml")) == bad_toml
                   and left == ["mcp.json", "config.toml"] and failed_steps(out) == 2, f"{left} {out[-1200:]}")

        stub = os.path.join(p.base, "stub bin")
        marker = os.path.join(stub, "claude was run")
        write(os.path.join(stub, "claude.cmd"), f'@echo off\r\necho run> "{marker}"\r\nexit /b 1\r\n')
        fake_blender = os.path.join(p.base, "fake blender", "blender.exe")
        os.makedirs(os.path.join(os.path.dirname(fake_blender), "5.2"))
        write(fake_blender, "")
        fake_daz = os.path.join(p.base, "fake daz")
        os.makedirs(os.path.join(fake_daz, "plugins"))
        write(os.path.join(fake_daz, "DAZStudio.exe"), "")
        unguarded = os.path.join(p.base, "没 重定向 家目录")
        environ = p.environ(CLAUDE_CONFIG_DIR=None, BLENDER_USER_RESOURCES=None,
                            PATH=stub + os.pathsep + os.environ.get("PATH", ""))
        code, out = run_script(p, "install.cmd", ["--home", unguarded, "--clients", "claude", "--blender",
                                                  fake_blender, "--daz-dir", fake_daz], environ)
        self.output("--home without the other locations", code, out)
        self.check("--home without CLAUDE_CONFIG_DIR, BLENDER_USER_RESOURCES and --daz-plugins: each of the three "
                   "steps refused, nothing run or copied (exit 1)",
                   code == 1 and out.count(SANDBOX_REFUSAL) == 3 and not os.path.exists(marker)
                   and os.listdir(os.path.join(fake_daz, "plugins")) == [], out[-1500:])

    def blender_running(self, blenders):
        p = self.p
        exe = blenders[0][1]
        idle_profile = os.path.join(p.base, "idle blender")
        os.makedirs(idle_profile, exist_ok=True)  # Blender ignores a profile folder that does not exist
        idle_env = dict(os.environ, BLENDER_USER_RESOURCES=idle_profile, TEMP=p.temp, TMP=p.temp)
        idle = subprocess.Popen([exe, "-b", "--factory-startup", "--python-expr", "import time; time.sleep(180)"],
                                env=idle_env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 30
            while "blender.exe" not in processes() and time.monotonic() < deadline:
                time.sleep(0.5)
            code, out = run_script(p, "install.cmd", ["--skip", "clients,daz", *p.sandbox_args()], p.environ())
        finally:
            idle.kill()
            idle.wait(30)
        self.output("blender running", code, out)
        installed = glob.glob(os.path.join(p.blender, "*", "extensions", "user_default", EXT_ID))
        self.check("a running Blender makes the Blender step skip and say why; nothing installed",
                   code == 0 and "Blender 扩展：跳过。Blender 正开着" in out and not installed, out[-800:])

    # ---- install ------------------------------------------------------------------------------------------------

    def registered(self):
        """{app: [{"client", "command", "args"}]} as each client's configuration has it now."""
        p, found = self.p, {app: [] for app in NAMES}
        sources = [("claude", (load_json(p.claude_json) or {}).get("mcpServers") or {}),
                   ("codex", tomllib.loads(read(p.codex_toml) or "").get("mcp_servers") or {}),
                   ("cursor", (load_json(p.cursor_json) or {}).get("mcpServers") or {}),
                   ("claude desktop", (load_json(p.desktop_json) or {}).get("mcpServers") or {})]
        for profile in ("desktop", "web"):
            sources.append((f"dsh {profile}", dsh_servers(read(p.dsh_patch(profile)) or "")))
        for client, servers in sources:
            for app in NAMES:
                if app in servers:
                    found[app].append({"client": client, "command": servers[app].get("command"),
                                       "args": list(servers[app].get("args") or [])})
        return found

    def install(self, blenders):
        p = self.p
        code, out = run_script(p, "install.cmd", p.sandbox_args(), p.environ(), timeout=1200)
        self.output("install", code, out)
        self.check("install.cmd: every step done (exit 0)", code == 0 and "安装完成。" in out and "✗" not in out
                   and "–" not in out, out[-2500:])
        self.check("the Claude Code project-local `daz` that hides the new one is reported with its fix",
                   "项目 E:/game 的本地登记 daz 会盖住这次的登记" in out and "claude mcp remove daz -s local" in out,
                   out[-1500:])
        server = os.path.join(p.home, ".dazblendermcp", "server", "dbmcp.exe")
        record = load_json(os.path.join(p.home, ".dazblendermcp", "install.json")) or {}
        self.check("dbmcp.exe copied into ~/.dazblendermcp/server, the release's file; the record names it",
                   os.path.isfile(server) and digest(server) == digest(os.path.join(p.package, "dbmcp.exe"))
                   and record.get("exe") == server and record.get("version") == __version__, record)

        reg = self.registered()
        self.record["registered"] = reg
        for app in NAMES:
            clients = sorted(r["client"] for r in reg[app])
            # Cursor gets the 8.3 form of a path with spaces: compare files, not paths
            ok = clients == ["claude", "claude desktop", "codex", "cursor", "dsh desktop", "dsh web"] and all(
                r["args"] == ["serve", "--app", app] and os.path.isfile(r["command"] or "")
                and os.path.samefile(r["command"], server) for r in reg[app])
            self.check(f"`{app}` registered in Claude Code, Claude desktop, Codex, Cursor and both dsh profiles with "
                       "that dbmcp.exe",
                       ok, reg[app])

        claude = load_json(p.claude_json) or {}
        self.check("Claude Code: the old `daz` replaced, `other` and the project-local `daz` kept",
                   claude.get("mcpServers", {}).get("other") == OTHER
                   and claude.get("projects", {}).get("E:/game", {}).get("mcpServers") == {"daz": OLD},
                   claude.get("mcpServers"))
        codex = tomllib.loads(read(p.codex_toml) or "")
        servers = codex.get("mcp_servers", {})
        rest = dict(codex, mcp_servers={k: v for k, v in servers.items() if k not in NAMES})
        self.check("Codex: timeouts set, everything else as it was without the old `daz`",
                   rest == tomllib.loads(CODEX_WITHOUT_DAZ)
                   and all(servers[n].get("startup_timeout_sec") == 30 and servers[n].get("tool_timeout_sec") == 120
                           for n in NAMES), servers)
        cursor = load_json(p.cursor_json) or {}
        self.check("Cursor: `other` kept", cursor.get("mcpServers", {}).get("other") == CURSOR["mcpServers"]["other"],
                   cursor)
        claude_desktop = load_json(p.desktop_json) or {}
        servers = claude_desktop.get("mcpServers", {})
        self.check("Claude desktop: the old `daz` replaced (command and args, no type), `other` and the other settings "
                   "kept (plan item 28)",
                   dict(claude_desktop, mcpServers=None) == dict(DESKTOP, mcpServers=None)
                   and servers.get("other") == DESKTOP["mcpServers"]["other"]
                   and all(sorted(servers.get(n, {})) == ["args", "command"] for n in NAMES), claude_desktop)
        desktop = read(p.dsh_patch("desktop")) or ""
        self.check("dsh: the other rows kept, the tool-call timeout set, tools loaded on demand (plan item 14)",
                   desktop.startswith(DSH_WITHOUT_DAZ.rstrip("\n")) and "daz-mcp-server" not in desktop
                   and "toolCallTimeoutMs: 120000" in desktop
                   and desktop.count("\n        toolLoading: on-demand\n") == len(NAMES), desktop)
        backups = {path: read(f"{path}.bak-{time.strftime('%Y%m%d')}-dbmcp") == original
                   for path, original in ((p.codex_toml, CODEX), (p.cursor_json, json.dumps(CURSOR, indent=2)),
                                          (p.dsh_patch("desktop"), DSH),
                                          (p.desktop_json, json.dumps(DESKTOP_OLD, ensure_ascii=False, indent=2)))}
        self.check("a backup of each file that was there before, equal to the original", all(backups.values()),
                   backups)

        for v, _ in blenders:
            folder = os.path.join(p.blender, f"{v[0]}.{v[1]}")
            self.check(f"Blender {v[0]}.{v[1]}: the extension is in its own profile",
                       os.path.isfile(os.path.join(folder, "extensions", "user_default", EXT_ID,
                                                   "blender_manifest.toml")), folder)
        dll = os.path.join(p.plugins, DLL)
        self.check("Daz Studio plugin copied, the release's file",
                   os.path.isfile(dll) and digest(dll) == digest(os.path.join(p.package, "daz", DLL)), dll)

        claude_exe = shutil.which("claude")
        r = subprocess.run([claude_exe or "claude", "mcp", "list"], env=p.environ(), cwd=p.base, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=300)
        listed = r.stdout + r.stderr
        self.output("claude mcp list", r.returncode, listed)
        self.check("`claude mcp list` connects to daz and blender",
                   all(re.search(rf"^{app}: .*Connected", listed, re.M) for app in NAMES), listed[-1500:])

        code, out = run_script(p, "status.cmd", p.sandbox_args(), p.environ(), timeout=600)
        self.output("status", code, out)
        wanted = ["✓ Claude Code：daz 和 blender 已登记", "✓ Claude 桌面版：daz 和 blender 已登记",
                  "✓ Codex：daz 和 blender 已登记",
                  "✓ Cursor（Grok Build）：daz 和 blender 已登记", "✓ dsh（", "与发布包里的相同", "✓ DAZ Studio 插件：已安装",
                  *(f"✓ Blender {v[0]}.{v[1]}：扩展 {__version__} 已安装并启用" for v, _ in blenders),
                  "! 项目 ", "没有发现问题。"]
        self.check("status.cmd, the self-check, finds nothing wrong: the server, each client, each Blender and the plugin "
                   "pass, the Claude Code project-local daz is noted (plan item 26)",
                   code == 0 and "✗" not in out and all(w in out for w in wanted),
                   [w for w in wanted if w not in out] or out[-1500:])
        return reg

    # ---- use ----------------------------------------------------------------------------------------------------

    def use_blender(self, reg, blenders):
        p = self.p
        for v, exe in blenders:
            name = f"{v[0]}.{v[1]}"
            root = os.path.join(p.mailbox, f"blender {name}")
            env = dict(os.environ, BLENDER_USER_RESOURCES=os.path.join(p.blender, name), DBMCP_MAILBOX=root,
                       TEMP=p.temp, TMP=p.temp)
            env.pop("BLENDER_USER_SCRIPTS", None)
            with open(os.path.join(p.base, f"blender {name}.txt"), "wb") as log:
                proc = subprocess.Popen([exe, "-b", "--command", "dbmcp", "--max-seconds", "300"], env=env,
                                        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
                try:
                    deadline = time.monotonic() + 90
                    while not mailbox.is_listening(root, "blender", proc.pid) and time.monotonic() < deadline:
                        if proc.poll() is not None:
                            break
                        time.sleep(0.5)
                    up = mailbox.is_listening(root, "blender", proc.pid)
                    self.check(f"Blender {name}: `--command dbmcp` from the installed extension listens", up,
                               f"exit {proc.poll()}")
                    if up:
                        for r in reg["blender"]:
                            self.call(r, root, "blender", proc.pid, f"Blender {name}")
                finally:
                    proc.kill()
                    proc.wait(30)

    def call(self, reg, root, app, pid, label):
        name = f"{reg['client']}: the registered {app} command reaches {label} (pid {pid})"
        with open(os.path.join(self.p.base, f"server {reg['client']} {app}.txt"), "ab") as log:
            try:
                client = Client(root, log, app=app, name="item6", cmd=[reg["command"], *reg["args"]])
            except (OSError, KeyError, TimeoutError) as e:
                return self.check(name, False, f"{type(e).__name__}: {e}")
            try:
                r, seconds = client.tool("get_app_info", timeout=60)
            except TimeoutError as e:
                return self.check(name, False, str(e))
            finally:
                client.close()
        info = data_of(r) if not r.get("isError") else {}
        return self.check(name, client.server_info.get("name") == f"dazblender-mcp-{app}" and info.get("pid") == pid,
                          f"{client.server_info} {text_of(r)[:300]} ({seconds} s)")

    def use_daz(self, reg):
        p = self.p
        if not (os.path.isfile(REAL_DLL) and digest(REAL_DLL) == digest(os.path.join(p.package, "daz", DLL))):
            return self.check("the plugin Daz Studio loads is the release's (installing it needs the user's approval)",
                              False, REAL_DLL)
        job = os.path.join(p.base, "job.json")
        with open(job, "w", encoding="utf-8") as f:
            json.dump({"registered": reg["daz"], "negative": {
                "exe": os.path.join(p.package, "dbmcp.exe"), "home": os.path.join(p.base, "daz 开着 家目录"),
                "plugins": os.path.join(p.base, "daz 开着 plugins")}}, f, ensure_ascii=False)
        cmd = [*DRIVER, "--script", DAZ_SCRIPT, "--instance", "Item6", "--job", job,
               "--timeout", "300", "--then", DAZ_CHECK, "--then-timeout", "300"]
        print(">", " ".join(cmd), flush=True)
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        found = re.search(r"^run folder: (.+)$", r.stdout, re.M)
        if r.returncode == 3 or not found:
            self.record["daz_driver"] = r.stdout[-3000:] + r.stderr[-1000:]
            return self.check("isolated Daz Studio run", False, self.record["daz_driver"])
        run = found.group(1).strip()
        self.record["daz_run"] = run
        summary = load_json(os.path.join(run, "summary.json")) or {}
        try:
            with open(os.path.join(run, "check.json"), encoding="utf-8") as f:
                for c in json.load(f)["checks"]:
                    self.check(c["check"], c["ok"], c["detail"])
        except OSError:
            self.check("check_item6_daz.py ran", False, summary.get("thenExit"))
        profile = summary.get("realProfile", {})
        self.check("Daz: real profile and DazScriptServer settings and token unchanged",
                   profile and all(v in ("unchanged", "changed, restored") for v in profile.values()), profile)
        self.check("Daz: instance folder and key removed",
                   summary.get("instanceRemoved") and not summary.get("leftAfterCleanup"),
                   {"created": summary.get("instanceCreated"), "left": summary.get("leftAfterCleanup")})

    # ---- uninstall ----------------------------------------------------------------------------------------------

    def uninstall(self, blenders):
        p = self.p
        code, out = run_script(p, "uninstall.cmd", p.sandbox_args(), p.environ(), timeout=900)
        self.output("uninstall", code, out)
        self.check("uninstall.cmd: every step done (exit 0)", code == 0 and "卸载完成。" in out and "✗" not in out,
                   out[-2500:])
        claude = load_json(p.claude_json) or {}
        self.check("Claude Code: only `other` left; the project-local `daz` kept",
                   claude.get("mcpServers") == {"other": OTHER}
                   and claude.get("projects", {}).get("E:/game", {}).get("mcpServers") == {"daz": OLD},
                   {"user": claude.get("mcpServers"), "projects": claude.get("projects")})
        self.check("Codex: config.toml is the original without the old `daz`", read(p.codex_toml) == CODEX_WITHOUT_DAZ,
                   read(p.codex_toml))
        cursor = load_json(p.cursor_json) or {}
        self.check("Cursor: only `other` left", cursor.get("mcpServers") == {"other": CURSOR["mcpServers"]["other"]},
                   cursor)
        self.check("Claude desktop: the configuration is the original without the old `daz`",
                   load_json(p.desktop_json) == DESKTOP, load_json(p.desktop_json))
        self.check("dsh: the desktop patch is the original without the old `daz`; the one the installer made is gone",
                   read(p.dsh_patch("desktop")) == DSH_WITHOUT_DAZ and not os.path.exists(p.dsh_patch("web")),
                   read(p.dsh_patch("desktop")))
        left = glob.glob(os.path.join(p.blender, "*", "extensions", "user_default", EXT_ID))
        self.check("Blender 5.2 and 5.3: the extension removed", not left and len(blenders) == 2, left)
        self.check("Daz Studio plugin removed", not os.path.exists(os.path.join(p.plugins, DLL)))
        self.check("~/.dazblendermcp removed", not os.path.exists(os.path.join(p.home, ".dazblendermcp")))


def main(argv):
    valued = ("--package",)
    if any(a not in (*valued, "--no-daz", "--keep") and (i == 0 or argv[i - 1] not in valued)
           for i, a in enumerate(argv)) or argv[-1:] == ["--package"]:
        print(__doc__)
        return 2
    package = argv[argv.index("--package") + 1] if "--package" in argv else os.path.join(ROOT, "release", NAME)
    if not os.path.isfile(os.path.join(package, "install.cmd")):
        print(f"no release at {package}: cargo xtask build-release first")
        return 2
    running = {"blender.exe", "dazstudio.exe"} & processes()
    if running:
        print(f"{', '.join(sorted(running))} is running: the acceptance needs every Daz Studio and Blender closed "
              "(it never closes one it did not start)")
        return 3
    blenders = find_blenders()
    if [v for v, _ in blenders] != [(5, 2), (5, 3)]:
        print(f"needs Blender 5.2 and 5.3 under Program Files, found {blenders}")
        return 2
    started = time.strftime("%Y%m%d-%H%M%S")
    base = os.path.join(ROOT, "work", "install-runs", f"item6 验收 {started}")
    p = Paths(base)
    shutil.copytree(package, p.package)
    record = {"started": started, "package": package, "base": base, "checks": [], "outputs": []}
    before = real_state()
    run = Run(p, record)
    sums = read(os.path.join(p.package, "SHA256SUMS.txt")) or ""
    bad = [line for line in sums.splitlines()
           if digest(os.path.join(p.package, line.split("  ", 1)[1])) != line.split("  ", 1)[0]]
    run.check("SHA256SUMS.txt matches every file of the package", sums and not bad, bad)
    seed(p)
    try:
        run.refusals()
        run.blender_running(blenders)
        reg = run.install(blenders)
        run.use_blender(reg, blenders)
        if "--no-daz" not in argv:
            run.use_daz(reg)
        run.uninstall(blenders)
    finally:
        after = real_state()
        changed = {k: {"before": before[k], "after": after[k]} for k in before if before[k] != after[k]}
        run.check("the user's real registrations, Blender profiles, Daz plugins and ~/.dazblendermcp unchanged",
                  not changed, changed)
        if "--keep" not in argv:
            for _ in range(10):
                shutil.rmtree(base, ignore_errors=True)
                if not os.path.exists(base):
                    break
                time.sleep(1)
            run.check("throwaway folders removed", not os.path.exists(base), base)
        path = os.path.join(ROOT, "work", "install-runs", f"item6-{started}.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=1)
        print("record:", path)
    ok = all(c["ok"] for c in record["checks"])
    print("item 6 acceptance:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
