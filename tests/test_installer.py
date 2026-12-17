# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The Rust installer (plan item 30.2): `dbmcp install|uninstall|status` driven from the command line, in temporary
homes whose paths have spaces and Chinese. Claude Code is a stand-in `claude.cmd` on PATH, so the JSON the exe hands
to a batch file goes through cmd.exe as it would to the real npm shim. No Blender, no Daz Studio: Blender's state comes
from `--test-blender-state`, running processes from `--test-running`, a running Claude desktop from `--test-desktop`,
Windows' Code Integrity block events from `--test-ci-events`; Claude desktop's folders are under the temporary home's
AppData. The configuration edits themselves are tested in rust/src/installer.rs."""

import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
from xml.sax.saxutils import escape

import _support

EXE = _support.EXE
BEGIN = "# >>> DazBlenderMCP: written by its installer, removed by uninstall.cmd"
END = "# <<< DazBlenderMCP"
DLL = "dsp_DazBlenderMCP.dll"
FERRY_SCRIPT = os.path.join("Scripts", "DazBlenderBridge", "dbb_export.js")
NAMES = ("daz", "blender")


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def temp_dir(testcase, prefix="dbmcp 安装 "):
    path = tempfile.mkdtemp(prefix=prefix)
    testcase.addCleanup(shutil.rmtree, path, True)
    return path


def version():
    r = subprocess.run([EXE, "--version"], capture_output=True, text=True, timeout=60)
    return r.stdout.split()[-1]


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

# Claude desktop's configuration: other settings and servers the installer keeps
DESKTOP = {"globalShortcut": "Ctrl+Space", "mcpServers": {"other": {"command": "x", "env": {"K": "v"}}},
           "preferences": {"menuBarEnabled": False, "名字": "张三"}}


def desktop_folders(home):
    """Claude desktop's folder that it reads (the MSIX app's Claude-Data) and the package's older one."""
    local = os.path.join(home, "AppData", "Local")
    return (os.path.join(local, "Claude-Data", "claude_pzs8sxrjxfjjc"),
            os.path.join(local, "Packages", "Claude_pzs8sxrjxfjjc", "LocalCache", "Roaming", "Claude"))


DSH_WITHOUT_DAZ = """# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style

"""

# A stand-in for the `claude` CLI: edits <CLAUDE_CONFIG_DIR>/.claude.json the way `claude mcp add-json/remove -s user`
# does, and logs each call's arguments as it received them next to itself.
STUB_CLAUDE = """import json, os, sys
with open(os.path.join(os.path.dirname(__file__), "calls.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:], ensure_ascii=False) + "\\n")
path = os.path.join(os.environ["CLAUDE_CONFIG_DIR"], ".claude.json")
data = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
servers = data.setdefault("mcpServers", {})
if sys.argv[1:3] == ["mcp", "add-json"]:
    servers[sys.argv[3]] = json.loads(sys.argv[4])
elif sys.argv[1:3] == ["mcp", "remove"]:
    servers.pop(sys.argv[3], None)
with open(path, "w", encoding="utf-8") as f:
    json.dump(data, f)
"""


def stub_bin(testcase):
    """A PATH folder (ASCII: cmd.exe reads a batch file in the console's code page) holding claude.cmd."""
    folder = temp_dir(testcase, "dbmcp-bin-")
    write(os.path.join(folder, "stub_claude.py"), STUB_CLAUDE)
    with open(os.path.join(folder, "claude.cmd"), "w", encoding="ascii", newline="\r\n") as f:
        f.write(f'@echo off\n"{sys.executable}" -I "{os.path.join(folder, "stub_claude.py")}" %*\n')
    return folder


def environ(home, claude=None, blender=True, path=()):
    """The exe's environment: no variable that would lead it to the user's real setup, PATH without the user's
    tools, TEMP inside `home`."""
    drop = ("CODEX_HOME", "DSH_HOME", "DBMCP_MAILBOX", "CLAUDE_CONFIG_DIR", "BLENDER_USER_RESOURCES", "PATH")
    env = {k: v for k, v in os.environ.items() if k.upper() not in drop}
    root = os.environ.get("SystemRoot", r"C:\Windows")
    tmp = os.path.join(home, "tmp")
    os.makedirs(tmp, exist_ok=True)
    env.update(PATH=os.pathsep.join([*path, os.path.join(root, "System32"), root]), TEMP=tmp, TMP=tmp)
    if claude:
        env["CLAUDE_CONFIG_DIR"] = claude
    if blender:
        env["BLENDER_USER_RESOURCES"] = os.path.join(home, "blender-profiles")
    return env


def run(args, env, stdin=subprocess.DEVNULL):
    """(exit code, stdout, stderr) of the exe."""
    r = subprocess.run([EXE, *args], env=env, stdin=stdin, capture_output=True, timeout=120)
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8")


def initialize(command, args):
    """Start a registered server and return its answer to `initialize` (MCP 2025-11-25)."""
    proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        request = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t"}}}
        out, _ = proc.communicate(json.dumps(request).encode() + b"\n", timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    return json.loads(out.splitlines()[0])


def dsh_lines(name, command, args):
    """The lines of the installer's dsh block that say what `name` starts."""
    quoted = ", ".join("'%s'" % a.replace("'", "''") for a in args)
    return [f"        serverName: {name}", f"        command: '{command}'", f"        args: [{quoted}]"]


class TestCommandLine(unittest.TestCase):
    def test_version_and_usage_errors(self):
        r = subprocess.run([EXE, "--version"], capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.split()[0]), (0, "dbmcp"))
        self.assertRegex(r.stdout.strip(), r"^dbmcp \d+\.\d+\.\d+")
        home = temp_dir(self)
        for args, says in ((["status", "--nonsense"], "unrecognized arguments: --nonsense"),
                           (["status", "--skip"], "argument --skip: expected one argument"),
                           (["status", "--test-sac", "1"], "the --test-* options need --home"),
                           (["status", "--test-desktop", "1"], "the --test-* options need --home"),
                           (["status", "--test-ci-events", "x.json"], "the --test-* options need --home")):
            code, out, err = run(args, environ(home))
            self.assertEqual(code, 2, (args, out, err))
            self.assertIn(says, err)
        code, out, _ = run(["install", "--help"], environ(home))
        self.assertEqual(code, 0)
        self.assertIn("--skip SKIP", out)

    def test_stdin_from_nul_is_nobody_to_ask(self):
        # Windows calls NUL a tty: the Python installer asked "继续吗" there and died on EOF (item 6 acceptance)
        home = temp_dir(self)
        code, out, err = run(["install", "--home", home, "--skip", "clients,blender,daz", "--test-running", ""],
                             environ(home))
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("继续吗", out)
        self.assertTrue(os.path.isfile(os.path.join(home, ".dazblendermcp", "server", "dbmcp.exe")))


class TestPackageScripts(unittest.TestCase):
    """install.cmd, status.cmd and uninstall.cmd in a package whose path has spaces and Chinese, as a user's
    Downloads folder might: each runs dbmcp.exe next to it with its action."""

    def setUp(self):
        self.package = os.path.join(temp_dir(self, "下载 "), "DazBlenderMCP 0.x")
        os.makedirs(self.package)
        for name in ("install.cmd", "status.cmd", "uninstall.cmd"):
            shutil.copyfile(os.path.join(_support.ROOT, "packaging", name), os.path.join(self.package, name))
        self.home = temp_dir(self)
        self.env = dict(environ(self.home), DBMCP_NO_PAUSE="1")
        self.common = ["--home", self.home, "--skip", "clients,blender,daz", "--test-running", ""]

    def script(self, name, *args):
        r = subprocess.run([os.path.join(self.package, name), *args, *self.common], env=self.env,
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
        return r.returncode, r.stdout.decode("utf-8")

    def test_each_script_runs_its_action(self):
        shutil.copyfile(EXE, os.path.join(self.package, "dbmcp.exe"))
        installed = os.path.join(self.home, ".dazblendermcp", "server", "dbmcp.exe")
        code, out = self.script("install.cmd", "--yes")
        self.assertEqual(code, 0, out)
        self.assertIn("安装完成。", out)
        self.assertTrue(os.path.isfile(installed))
        for args in (("install.cmd", "status"), ("status.cmd",)):
            code, out = self.script(*args)
            self.assertIn("自检：只读", out, args)
            self.assertIn("与发布包里的相同", out, args)  # the package is the folder of the exe the script ran
        code, out = self.script("uninstall.cmd")
        self.assertEqual(code, 0, out)
        self.assertIn("卸载完成。", out)
        self.assertFalse(os.path.exists(installed))

    def test_no_exe_says_so(self):
        # an antivirus or Smart App Control may take an unsigned exe out of a package
        code, out = self.script("install.cmd", "--yes")
        self.assertEqual(code, 2, out)
        self.assertIn("发布包里没有 dbmcp.exe", out)
        self.assertEqual(os.listdir(self.home), ["tmp"])


class TestGuards(unittest.TestCase):
    """With --home (tests), a step whose outside location is not redirected too is refused, before anything runs."""

    def test_sandbox_needs_every_outside_location_redirected(self):
        home, bin_ = temp_dir(self), stub_bin(self)
        pf = temp_dir(self)
        os.makedirs(os.path.join(pf, "Blender Foundation", "Blender 5.3", "5.3"))
        open(os.path.join(pf, "Blender Foundation", "Blender 5.3", "blender.exe"), "w").close()
        package = temp_dir(self, "dbmcp-pkg ")
        write(os.path.join(package, "blender", "dazblender_mcp-0.2.0.zip"), "")
        common = ["--yes", "--home", home, "--program-files", pf, "--package", package, "--test-running", ""]
        for args, env, says in (
                (["--skip", "blender,daz", "--clients", "claude"], environ(home, blender=False, path=[bin_]),
                 "要同时设 CLAUDE_CONFIG_DIR"),
                (["--skip", "clients,daz"], environ(home, blender=False), "要同时设 BLENDER_USER_RESOURCES"),
                (["--skip", "clients,blender"], environ(home), "要同时给 --daz-plugins")):
            with self.subTest(says):
                code, out, err = run(["install", *common, *args], env)
                self.assertEqual(code, 1, out + err)
                self.assertTrue(any(x.startswith("✗ ") and says in x for x in out.splitlines()), out)
        self.assertFalse(os.path.exists(os.path.join(bin_, "calls.jsonl")))  # claude was never run

    def test_skips_while_blender_or_daz_runs(self):
        home, plugins = temp_dir(self), temp_dir(self)
        package = temp_dir(self, "dbmcp-pkg ")
        write(os.path.join(package, "daz", DLL), "new plugin")
        common = ["--yes", "--home", home, "--daz-plugins", plugins, "--package", package, "--skip", "clients,blender"]
        code, out, err = run(["install", *common, "--test-running", "dazstudio.exe,blender.exe"], environ(home))
        self.assertEqual(code, 0, out + err)
        self.assertIn("– DAZ Studio 插件：跳过。DAZ Studio 正开着", out)
        self.assertIn("安装完成，有 1 步跳过", out)
        self.assertFalse(os.path.exists(os.path.join(plugins, DLL)))
        code, out, err = run(["install", *common, "--test-running", ""], environ(home))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(read(os.path.join(plugins, DLL)), "new plugin")
        code, out, err = run(["uninstall", *common, "--test-running", ""], environ(home))
        self.assertEqual(code, 0, out + err)
        self.assertFalse(os.path.exists(os.path.join(plugins, DLL)))
        self.assertFalse(os.path.exists(os.path.join(home, ".dazblendermcp")))


class TestInstallAndUninstall(unittest.TestCase):
    """The whole flow with old registrations to replace; Claude Code through claude.cmd."""

    def setUp(self):
        self.home = temp_dir(self)
        self.claude = os.path.join(self.home, "claude-config")
        write(os.path.join(self.claude, ".claude.json"), json.dumps(
            {"mcpServers": {"daz": {"type": "stdio", "command": "uvx", "args": ["daz-mcp-server"]}},
             "projects": {"E:/game": {"mcpServers": {"daz": {"command": "uvx"}}}}}))
        self.codex = os.path.join(self.home, ".codex", "config.toml")
        self.cursor = os.path.join(self.home, ".cursor", "mcp.json")
        self.dsh = os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml")
        reads, older = desktop_folders(self.home)
        self.desktop = os.path.join(reads, "claude_desktop_config.json")
        self.desktop_old = os.path.join(older, "claude_desktop_config.json")  # the desktop app no longer reads it
        for path, text in ((self.codex, CODEX), (self.cursor, '{"mcpServers": {"other": {"command": "x"}}}'),
                           (self.dsh, DSH), (os.path.join(os.path.dirname(self.dsh), "cordis.yml"), "[]\n"),
                           (self.desktop, json.dumps(DESKTOP, ensure_ascii=False, indent=2)),
                           (self.desktop_old, '{"mcpServers": {}}')):
            write(path, text)
        os.utime(self.desktop_old, (time.time() - 86400 * 40,) * 2)
        self.server = os.path.join(self.home, ".dazblendermcp", "server")
        self.installed = os.path.join(self.server, "dbmcp.exe")
        self.bin = stub_bin(self)
        self.env = environ(self.home, self.claude, path=[self.bin])
        # an empty Program Files: status would otherwise run the Blenders it finds there
        self.common = ["--home", self.home, "--program-files", temp_dir(self), "--skip", "blender,daz",
                       "--test-running", ""]

    def action(self, name, *more):
        code, out, err = run([name, "--yes", *self.common, *more], self.env)
        self.out = out
        return code, out + err

    def configs(self):
        return {p: read(p) for p in (self.codex, self.cursor, self.dsh, os.path.join(self.claude, ".claude.json"),
                                     self.desktop, self.desktop_old)}

    def test_install_registers_everywhere_and_uninstall_takes_it_away(self):
        code, shown = self.action("install")
        self.assertEqual(code, 0, shown)
        self.assertIn("  登记到：Claude Code、Claude 桌面版、Codex、Cursor（Grok Build）、dsh", self.out)
        self.assertIn("项目 E:/game 的本地登记 daz 会盖住这次的登记", self.out)
        self.assertEqual(os.listdir(self.server), ["dbmcp.exe"])
        with open(self.installed, "rb") as a, open(EXE, "rb") as b:
            self.assertEqual(a.read(), b.read())
        record = json.loads(read(os.path.join(self.home, ".dazblendermcp", "install.json")))
        self.assertEqual((record["version"], record["exe"]), (version(), self.installed))
        self.assertEqual(sorted(record["clients"]), ["claude", "claude-desktop", "codex", "cursor", "dsh"])
        today = time.strftime("%Y%m%d")
        codex = tomllib.loads(read(self.codex))["mcp_servers"]
        cursor = json.loads(read(self.cursor))["mcpServers"]
        claude = json.loads(read(os.path.join(self.claude, ".claude.json")))["mcpServers"]
        desktop = json.loads(read(self.desktop))
        dsh = read(self.dsh)
        for name in NAMES:
            args = ["serve", "--app", name]
            self.assertEqual((codex[name]["command"], codex[name]["args"]), (self.installed, args))
            self.assertEqual((codex[name]["startup_timeout_sec"], codex[name]["tool_timeout_sec"]), (30, 120))
            self.assertEqual(claude[name], {"type": "stdio", "command": self.installed, "args": args})
            self.assertEqual(desktop["mcpServers"][name], {"command": self.installed, "args": args})
            self.assertEqual((cursor[name]["type"], cursor[name]["args"]), ("stdio", args))
            # Cursor gets the 8.3 form of a path with spaces, when the volume has one
            self.assertTrue(os.path.samefile(cursor[name]["command"], self.installed))
            for line in dsh_lines(name, self.installed, args):
                self.assertIn(line + "\n", dsh)
        self.assertEqual(cursor["other"], {"command": "x"})
        self.assertEqual({k: v for k, v in desktop.items() if k != "mcpServers"},
                         {k: v for k, v in DESKTOP.items() if k != "mcpServers"})
        self.assertEqual(desktop["mcpServers"]["other"], DESKTOP["mcpServers"]["other"])
        self.assertEqual(read(self.desktop_old), '{"mcpServers": {}}')  # only the one it reads
        self.assertIn("替换了原来的 daz", self.out)
        for path in (self.codex, self.cursor, self.dsh, self.desktop):  # backups of the files that changed
            self.assertTrue(os.path.isfile(f"{path}.bak-{today}-dbmcp"), path)
        self.assertFalse(os.path.exists(f"{self.desktop_old}.bak-{today}-dbmcp"))
        # the JSON reached claude.cmd intact through cmd.exe: quotes, backslashes, spaces and Chinese
        with open(os.path.join(self.bin, "calls.jsonl"), encoding="utf-8") as f:
            calls = [json.loads(line) for line in f]
        adds = [c for c in calls if c[:2] == ["mcp", "add-json"]]
        self.assertEqual([c[2] for c in adds], list(NAMES))
        self.assertEqual(json.loads(adds[0][3]), {"type": "stdio", "command": self.installed,
                                                  "args": ["serve", "--app", "daz"]})
        # the registered command starts the copied server from a path with spaces and Chinese
        r = initialize(codex["blender"]["command"], codex["blender"]["args"])
        self.assertEqual(r["result"]["serverInfo"]["name"], "dazblender-mcp-blender")
        before = self.configs()
        self.assertEqual(self.action("install")[0], 0)  # again: nothing changes
        self.assertEqual(self.configs(), before)
        code, shown = self.action("uninstall")
        self.assertEqual(code, 0, shown)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".dazblendermcp")))
        self.assertEqual(read(self.codex), CODEX_WITHOUT_DAZ)
        self.assertEqual(read(self.dsh), DSH_WITHOUT_DAZ)
        self.assertEqual(json.loads(read(self.cursor)), {"mcpServers": {"other": {"command": "x"}}})
        self.assertEqual(json.loads(read(self.desktop)), DESKTOP)
        self.assertEqual(read(self.desktop_old), '{"mcpServers": {}}')
        data = json.loads(read(os.path.join(self.claude, ".claude.json")))
        self.assertEqual(data["mcpServers"], {})
        self.assertIn("daz", data["projects"]["E:/game"]["mcpServers"])  # a project's own entry is only reported

    def test_an_old_python_install_is_replaced(self):
        # what 0.2.0's installer left: the Python server in the server folder, registrations of python.exe
        old_script = os.path.join(self.server, "dbmcp_server.py")
        write(old_script, "# the Python server\n")
        write(os.path.join(self.server, "dbmcp", "server.py"), "\n")
        python = {n: {"command": sys.executable, "args": ["-I", old_script, "--app", n]} for n in NAMES}
        write(self.cursor, json.dumps({"mcpServers": python}))
        write(os.path.join(self.home, ".dazblendermcp", "install.json"),
              json.dumps({"version": "0.2.0", "python": sys.executable, "clients": ["cursor"], "blenders": []}))
        code, out, err = run(["status", *self.common], self.env)
        self.assertEqual(code, 1, out + err)
        self.assertIn("✗ 服务器：装的是旧版（Python）", out)
        self.assertIn("✗ Cursor（Grok Build）：daz 登记的是旧版（Python）的服务器", out)
        code, shown = self.action("install")
        self.assertEqual(code, 0, shown)
        lines = self.out.splitlines()
        cursor_note = lines[lines.index("✓ 登记到 Cursor（Grok Build）") + 1]
        self.assertNotIn("替换了原来的", cursor_note)  # it was ours
        self.assertEqual(os.listdir(self.server), ["dbmcp.exe"])
        record = json.loads(read(os.path.join(self.home, ".dazblendermcp", "install.json")))
        self.assertNotIn("python", record)
        cursor = json.loads(read(self.cursor))["mcpServers"]
        self.assertEqual(sorted(cursor), ["blender", "daz"])
        self.assertTrue(os.path.samefile(cursor["daz"]["command"], self.installed))

    def test_a_running_server_is_moved_aside(self):
        # an AI client keeps dbmcp.exe running, and Windows refuses to replace or delete a running program, but not to
        # rename it (measured 2026-12-11)
        self.assertEqual(self.action("install", "--clients", "codex")[0], 0)
        with open(self.installed, "ab") as f:
            f.write(b"\0")  # an older build, as far as install can tell
        mailbox_root = os.path.join(self.home, "mailbox")
        proc = subprocess.Popen([self.installed, "serve", "--app", "daz", "--mailbox", mailbox_root],
                                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def stop():
            proc.kill()
            proc.wait()
            if proc.stdin:
                proc.stdin.close()
        self.addCleanup(stop)
        code, shown = self.action("install", "--clients", "codex")
        self.assertEqual(code, 0, shown)
        self.assertIn("旧的 dbmcp.exe 还有 AI 客户端在用，改名为 dbmcp-old-", self.out)
        aside = [n for n in os.listdir(self.server) if n.startswith("dbmcp-old-")]
        self.assertEqual(len(aside), 1)
        with open(self.installed, "rb") as a, open(EXE, "rb") as b:
            self.assertEqual(a.read(), b.read())
        code, shown = self.action("uninstall", "--clients", "codex")
        self.assertEqual(code, 0, shown)
        self.assertIn("还在运行，移到了", self.out)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".dazblendermcp")))
        moved = os.listdir(self.env["TEMP"])
        self.assertEqual(len(moved), 1)
        self.assertTrue(moved[0].startswith("dbmcp-removed-"), moved)
        stop()
        self.assertEqual(self.action("install", "--clients", "codex")[0], 0)
        os.remove(self.installed)  # a stopped one goes at the next install
        open(os.path.join(self.server, "dbmcp-old-1.exe"), "w").close()
        self.assertEqual(self.action("install", "--clients", "codex")[0], 0)
        self.assertEqual(os.listdir(self.server), ["dbmcp.exe"])

    def test_claude_desktop_open_is_told_to_restart(self):
        # plan item 28: the desktop app reads its configuration when it starts
        started = str(int(time.time()) - 3600)
        code, shown = self.action("install", "--clients", "claude-desktop", "--test-desktop", started)
        self.assertEqual(code, 0, shown)
        self.assertIn("Claude 桌面版开着：完全退出 Claude 桌面版", self.out)
        code, out, _ = run(["status", *self.common, "--test-desktop", started], self.env)
        self.assertIn("! Claude 桌面版是在 ", out)
        self.assertIn("改动之前打开的", out)
        self.assertIn("✓ Claude 桌面版：daz 和 blender 已登记", out)
        self.assertIn("! 另有一份 Claude 桌面版的配置", out)  # the package's older one
        code, out, _ = run(["status", *self.common, "--test-desktop", str(int(time.time()) + 3600)], self.env)
        self.assertNotIn("改动之前打开的", out)  # opened after the change
        code, shown = self.action("uninstall", "--clients", "claude-desktop", "--test-desktop", started)
        self.assertEqual(code, 0, shown)
        self.assertIn("后才会去掉", self.out)
        self.assertEqual(json.loads(read(self.desktop)), DESKTOP)

    def test_claude_desktop_without_a_configuration_yet(self):
        # installed from the setup program and never configured: %APPDATA%\Claude, no file
        shutil.rmtree(os.path.join(self.home, "AppData"))
        folder = os.path.join(self.home, "AppData", "Roaming", "Claude")
        os.makedirs(folder)
        code, shown = self.action("install", "--clients", "claude-desktop")
        self.assertEqual(code, 0, shown)
        data = json.loads(read(os.path.join(folder, "claude_desktop_config.json")))
        self.assertEqual(sorted(data["mcpServers"]), ["blender", "daz"])
        self.assertEqual(self.action("uninstall", "--clients", "claude-desktop")[0], 0)
        self.assertEqual(json.loads(read(os.path.join(folder, "claude_desktop_config.json"))), {"mcpServers": {}})
        shutil.rmtree(os.path.join(self.home, "AppData"))  # no Claude desktop: not detected, nothing written
        code, shown = self.action("install", "--clients", "claude-desktop")
        self.assertEqual(code, 0, shown)
        self.assertIn("Claude 桌面版：没检测到，跳过", self.out)
        self.assertFalse(os.path.exists(os.path.join(self.home, "AppData")))

    def test_a_file_that_does_not_parse_is_left_alone(self):
        write(self.cursor, '{ // comment\n}')
        code, shown = self.action("install")
        self.assertEqual(code, 1, shown)
        self.assertIn("mcp.json 不是标准 JSON", self.out)
        self.assertEqual(read(self.cursor), '{ // comment\n}')
        self.assertFalse(os.path.exists(self.cursor + f".bak-{time.strftime('%Y%m%d')}-dbmcp"))


class Setup:
    """A whole installation in temporary folders, as the self-check (status) expects it: the server and the five
    clients' registrations by install, a Blender 5.3 with the extension and Ferry 0.3.0, the Daz plugin and Ferry's
    Daz scripts. Each attribute is a path or state the tests break."""

    def __init__(self, testcase):
        self.testcase = testcase
        self.home = temp_dir(testcase)
        self.claude = os.path.join(self.home, "claude-config")
        for folder in (self.claude, os.path.join(self.home, ".codex"), os.path.join(self.home, ".cursor")):
            os.makedirs(folder)
        write(os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.yml"), "[]\n")
        os.makedirs(desktop_folders(self.home)[0])
        self.package = temp_dir(testcase, "dbmcp-pkg ")
        write(os.path.join(self.package, "daz", DLL), "the plugin")
        pf = temp_dir(testcase)
        os.makedirs(os.path.join(pf, "Blender Foundation", "Blender 5.3", "5.3"))
        open(os.path.join(pf, "Blender Foundation", "Blender 5.3", "blender.exe"), "w").close()
        self.plugins = temp_dir(testcase)
        shutil.copyfile(os.path.join(self.package, "daz", DLL), os.path.join(self.plugins, DLL))
        content = temp_dir(testcase)
        self.ferry_script = os.path.join(content, FERRY_SCRIPT)
        self.ferry_daz("0.3.0")
        self.mailbox = temp_dir(testcase)
        self.server = os.path.join(self.home, ".dazblendermcp", "server")
        self.installed = os.path.join(self.server, "dbmcp.exe")
        self.version = version()
        self.blender = {"installed": True, "enabled": True, "version": self.version, "folder": "x",
                        "ferry": "0.3.0", "ferry_installed": True}
        self.sac: str | None = None  # --test-sac
        self.desktop: str | None = None  # --test-desktop
        self.ci: list[str] | None = None  # --test-ci-events: Code Integrity block events, as XML
        self.env = environ(self.home, self.claude, path=[stub_bin(testcase)])
        self.common = ["--home", self.home, "--program-files", pf, "--daz-plugins", self.plugins, "--mailbox",
                       self.mailbox, "--content-dir", content, "--package", self.package, "--test-running", ""]
        code, out, err = run(["install", "--yes", "--skip", "blender,daz", *self.common], self.env)
        testcase.assertEqual(code, 0, out + err)
        self.listeners = []
        testcase.addCleanup(lambda: [x.stop() for x in self.listeners])

    def ferry_daz(self, version):
        write(self.ferry_script, f'// Ferry\nconst PLUGIN_VERSION = "{version}";\n')

    def path(self, client):
        return {"codex": os.path.join(self.home, ".codex", "config.toml"),
                "cursor": os.path.join(self.home, ".cursor", "mcp.json"),
                "dsh": os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml"),
                "claude": os.path.join(self.claude, ".claude.json"),
                "desktop": os.path.join(desktop_folders(self.home)[0], "claude_desktop_config.json")}[client]

    def edit_json(self, client, change):
        data = json.loads(read(self.path(client)))
        change(data["mcpServers"])
        write(self.path(client), json.dumps(data))

    def replace(self, path, old, new):
        text = read(path)
        assert old in text, (old, text)
        write(path, text.replace(old, new))

    def copy_of_the_server(self):
        exe = os.path.join(self.home, "checkout", "dbmcp.exe")
        os.makedirs(os.path.dirname(exe))
        shutil.copyfile(self.installed, exe)
        return exe

    def listen(self, plugin_version):
        listener = _support.listener(self.mailbox, tools={}, plugin_version=plugin_version)
        listener.start()
        self.listeners.append(listener)

    def status(self):
        """(exit code, lines printed) of the self-check."""
        state = os.path.join(self.home, "blender-state.json")
        write(state, json.dumps(self.blender))
        sac = [] if self.sac is None else ["--test-sac", self.sac]
        desktop = [] if self.desktop is None else ["--test-desktop", self.desktop]
        ci = []
        if self.ci is not None:
            ci = ["--test-ci-events", os.path.join(self.home, "ci-events.json")]
            write(ci[1], json.dumps(self.ci))
        code, out, err = run(["status", *self.common, "--test-blender-state", state, *sac, *desktop, *ci], self.env)
        self.testcase.assertEqual(err, "")
        return code, out.splitlines()


SAC_POLICY = "VerifiedAndReputableDesktop"  # Smart App Control's policy while it enforces


def ci_block(s, policy=SAC_POLICY, after_s=60.0, file=None, dll=None):
    """(XML, when) of a Code Integrity block event (3077) naming the installed Daz plugin (or `dll`) `after_s` after
    the file was written (plan item 29b). Made after this machine's template of the event, not a real one: Smart App
    Control is off here. Windows writes the file as \\Device\\HarddiskVolumeN\\ and the rest of the path."""
    dll = dll or os.path.join(s.plugins, DLL)
    at = max(os.path.getmtime(dll), os.path.getctime(dll)) + after_s  # getctime: when it was created, on Windows
    when = datetime.datetime.fromtimestamp(at, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "0Z"
    fields = (("FileNameLength", "77"), ("File Name", file or "\\Device\\HarddiskVolume3" + dll[2:]),
              ("Status", "0xc0e90002"), ("PolicyName", policy))
    data = "".join(f"<Data Name='{k}'>{escape(v)}</Data>" for k, v in fields)
    return (f"<Event xmlns='http://schemas.microsoft.com/win/2004/08/events/event'><System><EventID>3077</EventID>"
            f"<Version>5</Version><TimeCreated SystemTime='{when}'/></System><EventData>{data}</EventData></Event>"), at


def blocked_module(s):
    """Plan item 42: Blender's extension folder holds its mailbox module, and Code Integrity blocked that file."""
    folder = temp_dir(s.testcase)
    module = os.path.join(folder, "dazblender_mcp", "dbmcp", "mailbox.pyd")
    os.makedirs(os.path.dirname(module))
    write(module, "a module")
    s.blender["folder"] = folder
    s.ci = [ci_block(s, dll=module)[0]]


def no_codex_block(s):
    text = read(s.path("codex"))
    s.replace(s.path("codex"), text, text.split(BEGIN)[0].rstrip("\n") + text.split(END)[1].lstrip("\n"))


def set_entry(client, name, **change):
    return lambda s: s.edit_json(client, lambda servers: servers[name].update(
        {k: v(s) if callable(v) else v for k, v in change.items()}))


def append_byte(path):
    with open(path, "ab") as f:
        f.write(b"\0")


# (what is broken, how, the ✗ line says, its fix says); each on a fresh setup (plan item 26)
PROBLEMS = [
    ("the installed server differs from the package's", lambda s: append_byte(s.installed),
     "和这个发布包", "运行这个发布包的 install.cmd"),
    ("no server installed", lambda s: shutil.rmtree(s.server), "服务器：没有安装", "运行 install.cmd"),
    ("the old Python server is installed",
     lambda s: (os.remove(s.installed), write(os.path.join(s.server, "dbmcp_server.py"), "\n")),
     "服务器：装的是旧版（Python）", "会换成 dbmcp.exe"),
    ("the installed server does not run", lambda s: write(s.installed, "not a program"),
     "运行不了", "智能应用控制"),
    ("Codex has no registration", no_codex_block, "Codex：daz 没有登记", "运行 install.cmd"),
    ("Cursor's daz is another program",
     lambda s: s.edit_json("cursor", lambda v: v.update(daz={"command": "uvx", "args": ["daz-mcp-server"]})),
     "Cursor（Grok Build）：daz 登记的是别的程序（uvx）", "会换成本项目的"),
    ("dsh's server is gone",
     lambda s: s.replace(s.path("dsh"), s.installed, os.path.join(s.home, "gone", "dbmcp.exe")),
     "dsh：daz 登记的服务器不存在", "运行 install.cmd"),
    ("Claude Code's daz starts the other app", set_entry("claude", "daz", args=["serve", "--app", "blender"]),
     "Claude Code：daz 参数不对", "运行 install.cmd"),
    ("Claude Code's blender starts another copy of the server",
     set_entry("claude", "blender", command=lambda s: s.copy_of_the_server()),
     "Claude Code：blender 登记的是另一份服务器", "改成装着的这份"),
    ("Claude desktop's daz is another program",
     lambda s: s.edit_json("desktop", lambda v: v.update(daz={"command": "uvx", "args": ["daz-mcp-server"]})),
     "Claude 桌面版：daz 登记的是别的程序（uvx）", "会换成本项目的"),
    ("Claude desktop's blender is gone", lambda s: s.edit_json("desktop", lambda v: v.pop("blender")),
     "Claude 桌面版：blender 没有登记", "运行 install.cmd"),
    ("Cursor's blender is the old Python server",
     set_entry("cursor", "blender", command=sys.executable,
               args=lambda s: ["-I", os.path.join(s.home, "old", "dbmcp_server.py"), "--app", "blender"]),
     "Cursor（Grok Build）：blender 登记的是旧版（Python）的服务器", "会换成 dbmcp.exe"),
    ("Blender 5.3 has no extension", lambda s: s.blender.update(installed=False, enabled=False),
     "Blender 5.3：没装扩展", "装了新版本的 Blender 后要再运行一次"),
    ("Blender 5.3's extension is off", lambda s: s.blender.update(enabled=False),
     "Blender 5.3：扩展装了但没启用", "启用 DazBlenderMCP"),
    ("Blender 5.3 has an older extension", lambda s: s.blender.update(version="0.1.0"),
     "Blender 5.3：扩展是 0.1.0，服务器是 ", "关掉 Blender 后运行 install.cmd"),
    ("Blender 5.3 has a Ferry too old", lambda s: s.blender.update(ferry="0.1.5"),
     "Blender 5.3：Ferry 0.1.5 太旧，互传要 0.2.0 起", "在这个 Blender 里装 Ferry 0.3.0"),
    ("the Daz plugin is not there", lambda s: os.remove(os.path.join(s.plugins, DLL)),
     "DAZ Studio 插件：没有安装", "关掉 DAZ Studio 后运行 install.cmd"),
    ("the Daz plugin differs", lambda s: s.replace(os.path.join(s.plugins, DLL), "the", "an old"),
     "DAZ Studio 插件：和这个发布包里的不同", "关掉 DAZ Studio 后运行这个发布包的 install.cmd"),
    ("Ferry's Daz scripts are too old", lambda s: s.ferry_daz("0.1.0"), "Ferry 0.1.0 太旧",
     "它把 DAZ 脚本和 Blender 扩展一起装好"),
    # plan item 29b: sample events only, Smart App Control is off on this machine
    ("Smart App Control blocked the Daz plugin", lambda s: setattr(s, "ci", [ci_block(s)[0]]),
     "被智能应用控制拦下，DAZ Studio 载入不了它", "智能应用控制不给单个程序开例外"),
    ("an App Control policy blocked the Daz plugin", lambda s: setattr(s, "ci", [ci_block(s, "Contoso & Lockdown")[0]]),
     "被应用控制策略 Contoso & Lockdown 拦下", "请管理员放行这个文件"),
    ("an unnamed policy blocked the Daz plugin", lambda s: setattr(s, "ci", [ci_block(s, "")[0]]),
     "被Windows 的应用控制拦下", "是别的应用控制策略的话，请管理员放行"),
    ("Smart App Control blocked Blender's mailbox module", blocked_module,
     "被智能应用控制拦下，Blender 载入不了它，这个 Blender 不会监听", "之后重开 Blender"),
]

# (what, how, the line that is printed): worth knowing, not a problem (exit 0)
NOTES = [
    ("Ferry 0.2 in Daz", lambda s: s.ferry_daz("0.2.1"), "! DAZ Studio（",
     "Ferry 0.2.1。互传能用；只送姿势或滑杆（update）要 0.3.0 起"),
    ("Ferry's extension off", lambda s: s.blender.update(ferry=None), "! Blender 5.3：Ferry 的扩展装了但没启用", ""),
    ("no Ferry anywhere", lambda s: (s.blender.update(ferry=None, ferry_installed=False), os.remove(s.ferry_script)),
     "– Blender 5.3：没有 Ferry（DazBlenderBridge）", ""),
    ("a Daz with an older plugin listens", lambda s: s.listen("0.1.0"),
     "! DAZ Studio（pid 4242）在监听，但插件是 0.1.0", "：重开 DAZ Studio"),
    ("Smart App Control on", lambda s: setattr(s, "sac", "1"), "! Windows 的智能应用控制开着", "dbmcp.exe 也可能被拦"),
    ("Claude desktop opened before the change", lambda s: setattr(s, "desktop", "1000"), "! Claude 桌面版是在 ",
     "后才会用上现在的登记"),
    ("an older Claude desktop configuration",
     lambda s: (write(os.path.join(desktop_folders(s.home)[1], "claude_desktop_config.json"), "{}"),
                os.utime(os.path.join(desktop_folders(s.home)[1], "claude_desktop_config.json"), (1000, 1000))),
     "! 另有一份 Claude 桌面版的配置", "桌面版不读它"),
    ("a Claude Code project registers its own daz",
     lambda s: s.replace(s.path("claude"), '"mcpServers"',
                         '"projects": {"E:/game": {"mcpServers": {"daz": {}}}}, "mcpServers"'),
     "! 项目 E:/game 的本地登记 daz 会盖住这次的登记", "claude mcp remove daz -s local"),
]


class TestStatus(unittest.TestCase):
    """status.cmd as a self-check (plan item 26): read only, ✓ or ✗ per item with a fix after each ✗, exit 1 and the
    number of problems when there are any."""

    def test_all_fine(self):
        s = Setup(self)
        s.listen(s.version)
        before = {p: read(p) for p in map(s.path, ("codex", "cursor", "dsh", "claude", "desktop"))}
        code, lines = s.status()
        shown = "\n".join(lines)
        self.assertEqual(code, 0, shown)
        self.assertEqual(lines[-1], "没有发现问题。")
        self.assertFalse([x for x in lines if x.startswith(("✗", "!"))], shown)
        for start in (f"✓ 服务器 {s.version}：与发布包里的相同", "✓ Claude Code：daz 和 blender 已登记",
                      "✓ Claude 桌面版：daz 和 blender 已登记",
                      "✓ Codex：daz 和 blender 已登记", "✓ Cursor（Grok Build）：daz 和 blender 已登记",
                      "✓ dsh：daz 和 blender 已登记", f"✓ Blender 5.3：扩展 {s.version} 已安装并启用",
                      "✓ Blender 5.3：Ferry 0.3.0", "✓ DAZ Studio 插件：已安装", "✓ DAZ Studio（",
                      "✓ DAZ Studio（pid 4242）在监听", "– Blender：现在没有在监听"):
            self.assertTrue(any(x.startswith(start) for x in lines), (start, shown))
        self.assertEqual({p: read(p) for p in before}, before)  # read only

    def test_each_problem_is_reported_with_its_fix(self):
        for what, breaks, says, fix in PROBLEMS:
            with self.subTest(what):
                s = Setup(self)
                breaks(s)
                code, lines = s.status()
                shown = "\n".join(lines)
                found = [i for i, x in enumerate(lines) if x.startswith("✗ ") and says in x]
                self.assertTrue(found, shown)
                self.assertTrue(lines[found[0] + 1].startswith("    修法：") and fix in lines[found[0] + 1], shown)
                self.assertEqual(code, 1, shown)
                problems = sum(x.startswith("✗ ") for x in lines)
                self.assertEqual(lines[-1], f"发现 {problems} 个问题，修法见上面每个 ✗ 下面；修好后再运行一次自检。")

    def test_what_is_only_worth_knowing(self):
        for what, change, start, says in NOTES:
            with self.subTest(what):
                s = Setup(self)
                change(s)
                code, lines = s.status()
                shown = "\n".join(lines)
                self.assertTrue(any(x.startswith(start) and says in x for x in lines), shown)
                self.assertEqual((code, lines[-1]), (0, "没有发现问题。"), shown)

    def test_a_blocked_plugin_is_told_only_while_it_applies(self):
        # plan item 29b: Code Integrity's block event (3077) naming the installed plugin, with its local time
        s = Setup(self)
        xml, at = ci_block(s)
        other = ci_block(s, file="\\Device\\HarddiskVolume3\\Other\\plugins\\" + DLL)[0]
        s.ci = [other, ci_block(s, after_s=-60)[0], xml]
        code, lines = s.status()
        shown = "\n".join(lines)
        told = [x for x in lines if "拦下" in x]
        when = time.strftime("%Y-%m-%d %H:%M", time.localtime(at))
        self.assertEqual(told, [f"✗ DAZ Studio 插件：{when} 被智能应用控制拦下，DAZ Studio 载入不了它，DAZ 这边的工具都用不了"
                                "（代码完整性事件 3077）"], shown)
        self.assertEqual(code, 1, shown)
        for what, events, sac in (("before the plugin was written", [ci_block(s, after_s=-60)[0]], None),
                                  ("another copy of the plugin", [other], None),
                                  ("Smart App Control turned off since", [xml], "0"),
                                  ("an event naming no file", [xml.replace("'File Name'", "'Other'")], None),
                                  ("no events", [], None)):
            with self.subTest(what):
                s.ci, s.sac = events, sac
                code, lines = s.status()
                self.assertEqual((code, [x for x in lines if "拦下" in x]), (0, []), "\n".join(lines))
        s.ci, s.sac = [ci_block(s, "Contoso")[0]], "0"  # another policy's block stands with Smart App Control off
        code, lines = s.status()
        self.assertEqual((code, sum("被应用控制策略 Contoso 拦下" in x for x in lines)), (1, 1), "\n".join(lines))

    def test_smart_app_control_state(self):
        # Microsoft's "Test your app with Smart App Control": 0 off, 1 on (enforcement), 2 evaluation (blocks nothing)
        s = Setup(self)
        for state, shown in (("0", False), ("1", True), ("2", False), ("none", False)):
            s.sac = state
            _, lines = s.status()
            self.assertEqual(any("智能应用控制" in x for x in lines), shown, (state, lines))


if __name__ == "__main__":
    unittest.main()
