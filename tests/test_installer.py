# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dean20030514 and DazBlenderMCP contributors
# Additional permission under GNU GPL version 3 section 7: see LICENSE-EXCEPTION.txt.

"""The installer (plan item 6): configuration edits, the guards that keep tests out of the user's real setup, and a
whole install and uninstall in a temporary home (Codex, Cursor and dsh files; Claude Code through a stand-in for its
CLI). No Blender, no Daz Studio: those steps run in tests/install/accept_item6.py."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest import mock

import _support
from dbmcp import installer as ins
from dbmcp import mailbox

PY = r"C:\Program Files\Py 3\python.exe"
SERVER = r"C:\Users\张 三\.dazblendermcp\server"


def entries(server=SERVER, python=PY):
    return {n: {"command": python, "args": ["-I", os.path.join(server, ins.SERVER_SCRIPT), "--app", n]}
            for n in ins.NAMES}


def read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return f.read()


def temp_dir(testcase, prefix="dbmcp 安装 "):
    path = tempfile.mkdtemp(prefix=prefix)
    testcase.addCleanup(shutil.rmtree, path, True)
    return path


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

[profiles.fast]
model = "gpt-6-mini"
"""

CODEX_WITHOUT_DAZ = """model = "gpt-6"

[mcp_servers.node_repl]
command = 'C:\\Tools\\node_repl.exe'
args = []

# the old Daz bridge
[profiles.fast]
model = "gpt-6-mini"
"""

DSH = """# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style
  config:
    brand: deepseek

# DAZ Studio bridge through DazScriptServer.
# Remove this entry to undo.
- insert:
    - id: mcp-daz
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: daz
        transport: stdio
        command: 'C:\\Python314\\Scripts\\uvx.exe'
        args: [ 'daz-mcp-server@0.10.0' ]
        env:
          DAZ_PORT: '18811'

# OCR tools
- insert:
    - id: mcp-deepseek-tools
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: deepseek-tools
        command: 'C:\\Python314\\python.exe'
"""

DSH_WITHOUT_DAZ = """# Cordis patch rows
- id: ui-skin
  name: dsh-claude-style
  config:
    brand: deepseek

# OCR tools
- insert:
    - id: mcp-deepseek-tools
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: deepseek-tools
        command: 'C:\\Python314\\python.exe'
"""


class TestCodex(unittest.TestCase):
    def test_replaces_the_old_entry_and_keeps_the_rest(self):
        new = ins.codex_text(CODEX, entries())
        data = tomllib.loads(new)
        for name in ins.NAMES:
            self.assertEqual(data["mcp_servers"][name], ins.codex_expected(entries()[name]))
        self.assertEqual(data["mcp_servers"]["node_repl"], {"command": r"C:\Tools\node_repl.exe", "args": []})
        self.assertEqual(data["profiles"], {"fast": {"model": "gpt-6-mini"}})
        self.assertNotIn("env", data["mcp_servers"]["daz"])  # the old table's subtable went with it
        self.assertEqual(ins.codex_text(new, entries()), new)  # installing again changes nothing
        self.assertEqual(ins.codex_text(new, {}), CODEX_WITHOUT_DAZ)  # uninstall: only the block goes

    def test_paths_with_quotes_backslashes_and_chinese_round_trip(self):
        odd = {"daz": {"command": 'C:\\a "b"\\py.exe', "args": ["C:\\张 三\\x.py", "tab\there"]}}
        data = tomllib.loads(ins.codex_text("", odd))
        self.assertEqual(data["mcp_servers"]["daz"]["command"], 'C:\\a "b"\\py.exe')
        self.assertEqual(data["mcp_servers"]["daz"]["args"], ["C:\\张 三\\x.py", "tab\there"])

    def test_keeps_crlf_line_endings(self):
        crlf = CODEX.replace("\n", "\r\n")
        new = ins.codex_text(crlf, entries())
        self.assertNotIn("\n", new.replace("\r\n", ""))
        self.assertEqual(ins.codex_text(new, {}), CODEX_WITHOUT_DAZ.replace("\n", "\r\n"))

    def test_refuses_what_it_cannot_change_safely(self):
        cases = {
            "invalid": 'model = "gpt-6\n',
            "dotted keys": 'mcp_servers.daz.command = "uvx"\n',
            "inline table": '[mcp_servers]\ndaz = { command = "uvx" }\n',
            "unpaired marker": f"{ins.BEGIN}\n[mcp_servers.daz]\ncommand = \"x\"\n",
        }
        for label, text in cases.items():
            with self.subTest(label), self.assertRaises(ins.Refused):
                ins.codex_text(text, entries())

    def test_uninstall_removes_a_file_the_installer_made(self):
        home = temp_dir(self)
        env = StubEnv(home=home, environ={"CODEX_HOME": home})
        ins.Codex().install(env, entries())
        self.assertEqual(os.listdir(home), ["config.toml"])
        ins.Codex().uninstall(env)
        self.assertEqual(os.listdir(home), [])

    def test_a_cut_that_still_parses_but_loses_settings_is_refused(self):
        # what a line inside a multi-line string could do to the line-based cut: drop a table that is not ours
        with mock.patch.object(ins, "toml_cut", lambda text: 'model = "gpt-6"\n'):
            with self.assertRaises(ins.Refused):
                ins.codex_text(CODEX, entries())

    def test_no_file_yet(self):
        self.assertEqual(set(tomllib.loads(ins.codex_text(None, entries()))["mcp_servers"]), set(ins.NAMES))


class TestCursor(unittest.TestCase):
    def test_adds_replaces_and_removes_only_its_own(self):
        old = json.dumps({"mcpServers": {"other": {"command": "x"}, "daz": {"command": "uvx", "args": ["daz-mcp"]}},
                          "theme": "dark"})
        data = json.loads(ins.cursor_text(old, entries()))
        self.assertEqual(data["mcpServers"]["daz"], {"type": "stdio", **entries()["daz"]})
        self.assertEqual(data["mcpServers"]["other"], {"command": "x"})
        self.assertEqual(data["theme"], "dark")
        removed = json.loads(ins.cursor_text(json.dumps(data), {}))
        self.assertEqual(removed, {"mcpServers": {"other": {"command": "x"}}, "theme": "dark"})

    def test_leaves_a_file_without_our_entries_untouched(self):
        old = '{ "mcpServers": {"daz": {"command": "uvx", "args": ["daz-mcp"]}} }'
        self.assertIs(ins.cursor_text(old, {}), old)

    def test_refuses_comments_and_odd_structure(self):
        for text in ('{ // mine\n "mcpServers": {} }', '[1, 2]', '{"mcpServers": []}'):
            with self.subTest(text), self.assertRaises(ins.Refused):
                ins.cursor_text(text, entries())


class TestDsh(unittest.TestCase):
    def test_replaces_the_old_entry_and_keeps_the_rest_byte_for_byte(self):
        new = ins.dsh_text(DSH, entries())
        self.assertTrue(new.startswith(DSH_WITHOUT_DAZ))
        servers = ins.Dsh().read_servers(new)
        self.assertEqual(set(servers), {"daz", "blender", "deepseek-tools"})
        self.assertTrue(ins.is_ours(servers["daz"]) and ins.is_ours(servers["blender"]))
        self.assertEqual(servers["daz"]["command"], PY)
        # plan item 14: dsh lists our tools by their first lines and loads them on demand
        self.assertEqual(new[len(DSH_WITHOUT_DAZ):].count("\n        toolLoading: on-demand\n"), len(ins.NAMES))
        self.assertEqual(ins.dsh_text(new, entries()), new)
        self.assertEqual(ins.dsh_text(new, {}), DSH_WITHOUT_DAZ)

    def test_quotes_in_paths(self):
        odd = {"daz": {"command": "C:\\it's\\py.exe", "args": ["C:\\张 三\\o'k\\dbmcp_server.py"]}}
        servers = ins.Dsh().read_servers(ins.dsh_text("", odd))
        self.assertEqual(servers["daz"], {"command": "C:\\it's\\py.exe", "args": ["C:\\张 三\\o'k\\dbmcp_server.py"]})

    def test_refuses_an_item_that_also_registers_something_else(self):
        both = ("- insert:\n    - id: a\n      config:\n        serverName: daz\n"
                "    - id: b\n      config:\n        serverName: other\n")
        with self.assertRaises(ins.Refused):
            ins.dsh_text(both, entries())


class StubEnv(ins.Env):
    """An Env whose outside world is made up: running processes, and a stand-in for the `claude` CLI that edits
    <CLAUDE_CONFIG_DIR>/.claude.json the way `claude mcp add-json/remove -s user` does."""

    def __init__(self, *args, running=(), python_version="3 15", **kw):
        super().__init__(*args, **kw)
        self.running, self.python_version, self.calls = set(running), python_version, []

    def processes(self):
        return self.running

    def which(self, name):
        return name if name == "claude" else None

    def run(self, cmd, timeout=300, environ=None):
        self.calls.append(cmd)
        if cmd[0] != "claude":
            return subprocess.CompletedProcess(cmd, 0, self.python_version, "")
        path = os.path.join(self.environ["CLAUDE_CONFIG_DIR"], ".claude.json")
        data = json.loads(read(path)) if os.path.exists(path) else {}
        servers = data.setdefault("mcpServers", {})
        if cmd[1:3] == ["mcp", "add-json"]:
            servers[cmd[3]] = json.loads(cmd[4])
        elif cmd[1:3] == ["mcp", "remove"]:
            servers.pop(cmd[3], None)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return subprocess.CompletedProcess(cmd, 0, "", "")


class TestGuards(unittest.TestCase):
    """With --home (tests), a step whose outside location is not redirected too is refused."""

    def test_sandbox_needs_every_outside_location_redirected(self):
        env = StubEnv(home=temp_dir(self), environ={"PATH": ""})
        with self.assertRaises(ins.Refused):
            ins.ClaudeCode().install(env, entries())
        with self.assertRaises(ins.Refused):
            ins.blender_guard(env)
        with self.assertRaises(ins.Refused):
            ins.daz_plugins(env)
        self.assertEqual(env.calls, [])  # nothing was run

    def test_skips_while_blender_or_daz_runs(self):
        home = temp_dir(self)
        env = StubEnv(home=home, environ={"BLENDER_USER_RESOURCES": home}, daz_plugins=home,
                      running={"blender.exe", "dazstudio.exe"})
        with self.assertRaises(ins.Skipped):
            ins.blender_guard(env)
        package = temp_dir(self)
        os.makedirs(os.path.join(package, "daz"))
        with open(os.path.join(package, "daz", ins.DLL), "wb") as f:
            f.write(b"new plugin")
        with self.assertRaises(ins.Skipped):
            ins.install_daz(env, package, home)
        self.assertFalse(os.path.exists(os.path.join(home, ins.DLL)))
        env.running = set()
        self.assertTrue(ins.install_daz(env, package, home))
        self.assertTrue(os.path.isfile(os.path.join(home, ins.DLL)))
        self.assertEqual(ins.uninstall_daz(env, home), [os.path.join(home, ins.DLL)])

    def test_elevation_failures_say_which(self):
        # the real install of 2026-12-09 said "UAC 被拒绝" for any failure to elevate: a no and Windows' refusal
        # to ask are told apart
        home, package = temp_dir(self), temp_dir(self)
        os.makedirs(os.path.join(package, "daz"))
        with open(os.path.join(package, "daz", ins.DLL), "wb") as f:
            f.write(b"new plugin")
        env = StubEnv(home=home, daz_plugins=home)

        def cannot_ask(parameters):
            raise OSError(None, "Access is denied.", None, 5)
        with mock.patch.object(ins.shutil, "copyfile", side_effect=PermissionError):
            for elevate, words in ((lambda parameters: None, "UAC 被拒绝"), (cannot_ask, "Windows 错误 5")):
                env.elevate = elevate
                with self.assertRaises(ins.Refused) as caught:
                    ins.install_daz(env, package, home)
                self.assertIn(words, str(caught.exception))
            with open(os.path.join(home, ins.DLL), "wb") as f:
                f.write(b"old plugin")
            with mock.patch.object(ins.os, "remove", side_effect=PermissionError):
                with self.assertRaises(ins.Refused) as caught:
                    ins.uninstall_daz(env, home)
                self.assertIn("Windows 错误 5", str(caught.exception))

    def test_stdin_from_nul_is_nobody_to_ask(self):
        # Windows calls NUL a tty: the installer asked "继续吗" there and died on EOF (item 6 acceptance, 2026-12-07)
        code = "import sys; from dbmcp import installer; print(sys.stdin.isatty(), installer.interactive())"
        r = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {_support.SRC!r}); {code}"],
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.stdout.split()[-1:], ["False"], r.stdout + r.stderr)

    def test_python_too_old_changes_nothing(self):
        home = temp_dir(self)
        env = StubEnv(home=home, environ={"PATH": ""}, python_version="3 12")
        args = ins.parse(["install", "--yes", "--python", r"C:\old\python.exe", "--skip", "blender,daz"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ins.install(env, args, temp_dir(self)), 2)
        self.assertIn("Python 3.12，需要 3.13", out.getvalue())
        self.assertEqual(os.listdir(home), [])


class TestBlenders(unittest.TestCase):
    def test_one_per_version_from_5_2_on(self):
        pf = temp_dir(self)
        for folder, version in (("Blender 5.1", "5.1"), ("Blender 5.2.3-old", "5.2"), ("Blender 5.2", "5.2"),
                                ("Blender 5.3", "5.3"), ("Blender junk", None)):
            os.makedirs(os.path.join(pf, "Blender Foundation", folder, version or "scripts"))
            open(os.path.join(pf, "Blender Foundation", folder, "blender.exe"), "w").close()
        found = ins.find_blenders(ins.Env(home=pf, program_files=pf))
        self.assertEqual([(v, os.path.basename(os.path.dirname(exe))) for v, exe in found],
                         [((5, 2), "Blender 5.2"), ((5, 3), "Blender 5.3")])

    def test_each_version_has_its_own_test_profile(self):
        res = temp_dir(self)
        env = ins.Env(home=res, environ={"BLENDER_USER_RESOURCES": res, "PATH": "x"})
        self.assertEqual(env.blender_environ((5, 2))["BLENDER_USER_RESOURCES"], os.path.join(res, "5.2"))
        # made first: Blender reads the real profile when the folder does not exist
        self.assertTrue(os.path.isdir(os.path.join(res, "5.2")))
        self.assertEqual(env.blender_environ((5, 3))["PATH"], "x")
        self.assertEqual(env.environ["BLENDER_USER_RESOURCES"], res)
        real = ins.Env(environ={"PATH": "x"})  # outside tests Blender picks its own per-version folder
        self.assertNotIn("BLENDER_USER_RESOURCES", real.blender_environ((5, 2)))


def make_package(folder):
    server = os.path.join(folder, "server")
    shutil.copytree(os.path.join(_support.SRC, "dbmcp"), os.path.join(server, "dbmcp"),
                    ignore=shutil.ignore_patterns("__pycache__"))
    for script in ("dbmcp_server.py", "dbmcp_install.py"):
        shutil.copyfile(os.path.join(_support.SRC, script), os.path.join(server, script))
    return folder


def initialize(command, args):
    """Start a registered server and return its answer to `initialize` (MCP 2025-11-25)."""
    proc = subprocess.Popen([command, *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL)
    try:
        request = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
                   "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t"}}}
        out, _ = proc.communicate(json.dumps(request).encode() + b"\n", timeout=30)
    finally:
        if proc.poll() is None:
            proc.kill()
    return json.loads(out.splitlines()[0])


class TestInstallAndUninstall(unittest.TestCase):
    """The whole flow in a home whose path has spaces and Chinese, with old registrations to replace."""

    def setUp(self):
        self.home = temp_dir(self)
        self.claude = os.path.join(self.home, "claude-config")
        os.makedirs(self.claude)
        with open(os.path.join(self.claude, ".claude.json"), "w", encoding="utf-8") as f:
            json.dump({"mcpServers": {"daz": {"type": "stdio", "command": "uvx", "args": ["daz-mcp-server"]}},
                       "projects": {"E:/game": {"mcpServers": {"daz": {"command": "uvx"}}}}}, f)
        self.files = {
            os.path.join(self.home, ".codex", "config.toml"): CODEX,
            os.path.join(self.home, ".cursor", "mcp.json"): '{"mcpServers": {"other": {"command": "x"}}}',
            os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml"): DSH,
            os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.yml"): "[]\n",
        }
        for path, text in self.files.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        self.package = make_package(temp_dir(self, "dbmcp-pkg "))
        self.env = StubEnv(home=self.home, environ=dict(os.environ, CLAUDE_CONFIG_DIR=self.claude))

    def run_action(self, action):
        """Exit code of install or uninstall; what it printed goes to self.out."""
        args = ins.parse([action, "--yes", "--skip", "blender,daz"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = ins.install(self.env, args, self.package) if action == "install" else ins.uninstall(self.env, args)
        self.out = out.getvalue()
        return code

    def test_install_registers_everywhere_and_uninstall_takes_it_away(self):
        self.assertEqual(self.run_action("install"), 0)
        self.assertIn("  登记到：Claude Code", self.out)
        # --skip clients: no line saying no client was found (the real plugin-only install of 2026-12-09 said so)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            ins.install(self.env, ins.parse(["install", "--yes", "--skip", "clients,blender,daz"]), self.package)
        self.assertNotIn("登记到", out.getvalue())
        server = os.path.join(self.home, ".dazblendermcp", "server")
        self.assertTrue(os.path.isfile(os.path.join(server, ins.SERVER_SCRIPT)))
        self.assertIn("项目 E:/game 的本地登记 daz 会盖住这次的登记", self.out)
        codex = tomllib.loads(read(os.path.join(self.home, ".codex", "config.toml")))["mcp_servers"]
        cursor = json.loads(read(os.path.join(self.home, ".cursor", "mcp.json")))["mcpServers"]
        claude = json.loads(read(os.path.join(self.claude, ".claude.json")))["mcpServers"]
        dsh = ins.Dsh().read_servers(read(os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml")))
        for name in ins.NAMES:
            for client, servers in (("codex", codex), ("cursor", cursor), ("claude", claude), ("dsh", dsh)):
                self.assertTrue(ins.is_ours(servers[name]), (client, name, servers.get(name)))
            self.assertEqual(codex[name]["args"], ["-I", os.path.join(server, ins.SERVER_SCRIPT), "--app", name])
        for path in self.files:  # backups of the files that changed
            if path.endswith(("config.toml", "mcp.json", "cordis.patch.yml")):
                self.assertTrue(os.path.isfile(f"{path}.bak-{self.env.today}-dbmcp"), path)
        # the registered command starts the copied server from a path with spaces and Chinese
        r = initialize(sys.executable, codex["blender"]["args"])
        self.assertEqual(r["result"]["serverInfo"]["name"], "dazblender-mcp-blender")
        self.assertEqual(self.run_action("install"), 0)  # again: same result
        self.assertEqual(self.run_action("uninstall"), 0)
        self.assertFalse(os.path.exists(os.path.join(self.home, ".dazblendermcp")))
        self.assertEqual(read(os.path.join(self.home, ".codex", "config.toml")), CODEX_WITHOUT_DAZ)
        self.assertEqual(read(os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml")),
                         DSH_WITHOUT_DAZ)
        self.assertEqual(json.loads(read(os.path.join(self.home, ".cursor", "mcp.json"))),
                         {"mcpServers": {"other": {"command": "x"}}})
        data = json.loads(read(os.path.join(self.claude, ".claude.json")))
        self.assertEqual(data["mcpServers"], {})
        self.assertIn("daz", data["projects"]["E:/game"]["mcpServers"])  # a project's own entry is only reported

    def test_a_file_that_does_not_parse_is_left_alone(self):
        bad = os.path.join(self.home, ".cursor", "mcp.json")
        with open(bad, "w", encoding="utf-8", newline="") as f:
            f.write('{ // comment\n}')
        self.assertEqual(self.run_action("install"), 1)
        self.assertIn("mcp.json 不是标准 JSON", self.out)
        self.assertEqual(read(bad), '{ // comment\n}')
        self.assertFalse(os.path.exists(bad + f".bak-{self.env.today}-dbmcp"))


class StatusEnv(StubEnv):
    """A StubEnv whose Blenders answer BLENDER_STATE with `self.blender`, and with Smart App Control's state."""

    def __init__(self, *args, blender=None, sac=None, **kw):
        super().__init__(*args, **kw)
        self.blender, self.sac = blender, sac

    def run(self, cmd, timeout=300, environ=None):
        if cmd[0].endswith("blender.exe"):
            self.calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "DBMCP-STATE " + json.dumps(self.blender), "")
        return super().run(cmd, timeout, environ)

    def smart_app_control(self):
        return self.sac


class Setup:
    """A whole installation in temporary folders, as the self-check (status) expects it: the server and the four
    clients' registrations by install(), a Blender 5.3 with the extension and Ferry 0.3.0, the Daz plugin and Ferry's
    Daz scripts. Each attribute is a path the tests break things in."""

    def __init__(self, testcase):
        self.home = temp_dir(testcase)
        self.claude = os.path.join(self.home, "claude-config")
        for folder in (self.claude, os.path.join(self.home, ".codex"), os.path.join(self.home, ".cursor"),
                       os.path.join(self.home, ".dsh", "profiles", "desktop")):
            os.makedirs(folder)
        with open(os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.yml"), "w") as f:
            f.write("[]\n")
        self.package = make_package(temp_dir(testcase, "dbmcp-pkg "))
        os.makedirs(os.path.join(self.package, "daz"))
        with open(os.path.join(self.package, "daz", ins.DLL), "wb") as f:
            f.write(b"the plugin")
        pf = temp_dir(testcase)
        os.makedirs(os.path.join(pf, "Blender Foundation", "Blender 5.3", "5.3"))
        open(os.path.join(pf, "Blender Foundation", "Blender 5.3", "blender.exe"), "w").close()
        self.plugins = temp_dir(testcase)
        shutil.copyfile(os.path.join(self.package, "daz", ins.DLL), os.path.join(self.plugins, ins.DLL))
        content = temp_dir(testcase)
        self.ferry_script = os.path.join(content, ins.FERRY_SCRIPT)
        os.makedirs(os.path.dirname(self.ferry_script))
        self.ferry_daz("0.3.0")
        self.mailbox = temp_dir(testcase)
        environ = {k: v for k, v in os.environ.items() if k not in ("CODEX_HOME", "DSH_HOME", "DBMCP_MAILBOX")}
        self.env = StatusEnv(home=self.home, environ=dict(environ, CLAUDE_CONFIG_DIR=self.claude,
                                                          BLENDER_USER_RESOURCES=self.home),
                             program_files=pf, daz_plugins=self.plugins, mailbox=self.mailbox, content_dirs=[content],
                             blender={"installed": True, "enabled": True, "version": ins.__version__, "folder": "x",
                                      "ferry": "0.3.0", "ferry_installed": True})
        with contextlib.redirect_stdout(io.StringIO()):
            code = ins.install(self.env, ins.parse(["install", "--yes", "--skip", "blender,daz"]), self.package)
        testcase.assertEqual(code, 0)
        self.listeners = []
        testcase.addCleanup(lambda: [x.stop() for x in self.listeners])

    def ferry_daz(self, version):
        with open(self.ferry_script, "w", encoding="utf-8") as f:
            f.write(f'// Ferry\nconst PLUGIN_VERSION = "{version}";\n')

    def path(self, client):
        return {"codex": os.path.join(self.home, ".codex", "config.toml"),
                "cursor": os.path.join(self.home, ".cursor", "mcp.json"),
                "dsh": os.path.join(self.home, ".dsh", "profiles", "desktop", "cordis.patch.yml"),
                "claude": os.path.join(self.claude, ".claude.json")}[client]

    def edit_json(self, client, change):
        with open(self.path(client), encoding="utf-8") as f:
            data = json.load(f)
        change(data["mcpServers"])
        with open(self.path(client), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def replace(self, path, old, new):
        text = read(path)
        assert old in text, (old, text)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text.replace(old, new))

    def listen(self, plugin_version):
        listener = mailbox.Listener(self.mailbox, "daz", dict(_support.DAZ, plugin_version=plugin_version), {},
                                    pid=4242)
        listener.start()
        self.listeners.append(listener)

    def status(self):
        """(exit code, lines printed) of the self-check."""
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = ins.status(self.env, ins.parse(["status"]), self.package)
        return code, out.getvalue().splitlines()


def missing(s):
    return os.path.join(s.home, "gone", "python.exe")


def old_python(s):
    """A python.exe other than this one, which StatusEnv answers as Python 3.12."""
    exe = os.path.join(s.home, "py312", "python.exe")
    os.makedirs(os.path.dirname(exe))
    open(exe, "w").close()
    s.env.python_version = "3 12"
    return exe


def other_server(s):
    script = os.path.join(s.home, "checkout", ins.SERVER_SCRIPT)
    os.makedirs(os.path.dirname(script))
    shutil.copyfile(os.path.join(_support.SRC, ins.SERVER_SCRIPT), script)
    return script


def set_args(client, name, change):
    return lambda s: s.edit_json(client, lambda servers: servers[name].update(args=change(s, servers[name]["args"])))


# (what is broken, how, the ✗ line says, its fix says); each on a fresh setup (plan item 26)
PROBLEMS = [
    ("the installed server differs from the package's",
     lambda s: s.replace(os.path.join(s.env.server_dir, "dbmcp", "server.py"), "import", "import  "),
     "和这个发布包", "运行这个发布包的 install.cmd"),
    ("no server installed", lambda s: shutil.rmtree(s.env.server_dir), "服务器：没有安装", "运行 install.cmd"),
    ("the Python install used is gone",
     lambda s: s.replace(ins.record_path(s.env), json.dumps(sys.executable)[1:-1], json.dumps(missing(s))[1:-1]),
     "安装时用的 Python 不在了", "会改用它找到的 Python"),
    ("Codex has no registration",
     lambda s: s.replace(s.path("codex"), read(s.path("codex")), ins.codex_text(read(s.path("codex")), {})),
     "Codex：daz 没有登记", "运行 install.cmd"),
    ("Cursor's daz is another program",
     lambda s: s.edit_json("cursor", lambda v: v.update(daz={"command": "uvx", "args": ["daz-mcp-server"]})),
     "Cursor（Grok Build）：daz 登记的是别的程序（uvx）", "会换成本项目的"),
    ("dsh's Python is gone", lambda s: s.replace(s.path("dsh"), sys.executable, missing(s)),
     "dsh：daz 登记的 Python 不存在", "会改用它找到的 Python"),
    ("Claude Code's daz starts the other app", set_args("claude", "daz", lambda s, a: a[:3] + ["blender", *a[4:]]),
     "Claude Code：daz 参数不对", "运行 install.cmd"),
    ("Claude Code's blender starts another copy of the server", set_args("claude", "blender",
                                                                         lambda s, a: [a[0], other_server(s), *a[2:]]),
     "Claude Code：blender 登记的是另一份服务器", "改成装着的这份"),
    ("Cursor's blender names a server that is gone",
     set_args("cursor", "blender", lambda s, a: [a[0], os.path.join(s.home, "x", ins.SERVER_SCRIPT), *a[2:]]),
     "Cursor（Grok Build）：blender 登记的服务器不存在", "运行 install.cmd"),
    ("Claude Code's daz runs Python 3.12",
     lambda s: s.edit_json("claude", lambda v: v["daz"].update(command=old_python(s))),
     "Claude Code：daz 登记的 Python 是 3.12，需要 3.13", "用 --python 指定"),
    ("Blender 5.3 has no extension", lambda s: s.env.blender.update(installed=False, enabled=False),
     "Blender 5.3：没装扩展", "装了新版本的 Blender 后要再运行一次"),
    ("Blender 5.3's extension is off", lambda s: s.env.blender.update(enabled=False),
     "Blender 5.3：扩展装了但没启用", "启用 DazBlenderMCP"),
    ("Blender 5.3 has an older extension", lambda s: s.env.blender.update(version="0.1.0"),
     f"Blender 5.3：扩展是 0.1.0，服务器是 {ins.__version__}", "关掉 Blender 后运行 install.cmd"),
    ("Blender 5.3 has a Ferry too old", lambda s: s.env.blender.update(ferry="0.1.5"),
     "Blender 5.3：Ferry 0.1.5 太旧，互传要 0.2.0 起", "在这个 Blender 里装 Ferry 0.3.0"),
    ("the Daz plugin is not there", lambda s: os.remove(os.path.join(s.plugins, ins.DLL)),
     "DAZ Studio 插件：没有安装", "关掉 DAZ Studio 后运行 install.cmd"),
    ("the Daz plugin differs", lambda s: s.replace(os.path.join(s.plugins, ins.DLL), "the", "an old"),
     "DAZ Studio 插件：和这个发布包里的不同", "关掉 DAZ Studio 后运行这个发布包的 install.cmd"),
    ("Ferry's Daz scripts are too old", lambda s: s.ferry_daz("0.1.0"), "Ferry 0.1.0 太旧", "它把 DAZ 脚本和 Blender 扩展一起装好"),
]

# (what, how, the line that is printed): worth knowing, not a problem (exit 0)
NOTES = [
    ("Ferry 0.2 in Daz", lambda s: s.ferry_daz("0.2.1"), "! DAZ Studio（", "Ferry 0.2.1。互传能用；只送姿势或滑杆（update）要 0.3.0 起"),
    ("Ferry's extension off", lambda s: s.env.blender.update(ferry=None), "! Blender 5.3：Ferry 的扩展装了但没启用", ""),
    ("no Ferry anywhere", lambda s: (s.env.blender.update(ferry=None, ferry_installed=False), os.remove(s.ferry_script)),
     "– Blender 5.3：没有 Ferry（DazBlenderBridge）", ""),
    ("a Daz with an older plugin listens", lambda s: s.listen("0.1.0"),
     "! DAZ Studio（pid 4242）在监听，但插件是 0.1.0", f"服务器是 {ins.__version__}：重开 DAZ Studio"),
    ("Smart App Control on", lambda s: setattr(s.env, "sac", 1), "! Windows 的智能应用控制开着", "DAZ Studio 可能载入不了"),
    ("a Claude Code project registers its own daz",
     lambda s: s.replace(s.path("claude"), '"mcpServers"', '"projects": {"E:/game": {"mcpServers": {"daz": {}}}}, '
                                                           '"mcpServers"'),
     "! 项目 E:/game 的本地登记 daz 会盖住这次的登记", "claude mcp remove daz -s local"),
]


class TestStatus(unittest.TestCase):
    """install.cmd status (status.cmd) as a self-check (plan item 26): read only, ✓ or ✗ per item with a fix after
    each ✗, exit 1 and the number of problems when there are any."""

    def test_all_fine(self):
        s = Setup(self)
        s.listen(ins.__version__)
        before = {p: read(p) for p in map(s.path, ("codex", "cursor", "dsh", "claude"))}
        code, lines = s.status()
        self.assertEqual(code, 0, "\n".join(lines))
        self.assertEqual(lines[-1], "没有发现问题。")
        self.assertFalse([x for x in lines if x.startswith(("✗", "!"))], "\n".join(lines))
        for start in ("✓ 服务器 ", "✓ Python ", "✓ Claude Code：daz 和 blender 已登记", "✓ Codex：daz 和 blender 已登记",
                      "✓ Cursor（Grok Build）：daz 和 blender 已登记", "✓ dsh：daz 和 blender 已登记",
                      f"✓ Blender 5.3：扩展 {ins.__version__} 已安装并启用", "✓ Blender 5.3：Ferry 0.3.0",
                      "✓ DAZ Studio 插件：已安装", "✓ DAZ Studio（", "✓ DAZ Studio（pid 4242）在监听", "– Blender：现在没有在监听"):
            self.assertTrue(any(x.startswith(start) for x in lines), (start, lines))
        self.assertIn("与发布包里的相同", "\n".join(lines))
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

    def test_smart_app_control_state(self):
        # Microsoft's "Test your app with Smart App Control": 0 off, 1 on (enforcement), 2 evaluation (blocks nothing)
        for state, shown in ((0, False), (1, True), (2, False), (None, False)):
            s = Setup(self)
            s.env.sac = state
            _, lines = s.status()
            self.assertEqual(any("智能应用控制" in x for x in lines), shown, (state, lines))

    def test_content_dirs_from_the_registry(self):
        # Studio6 holds many other values (a real one crashed the sort): ContentDir<n> in number order, empty or
        # non-text ones skipped; none at all gives Daz's two default libraries
        values = {"ContentDir10": r"D:\Ten", "Language": "zh", "ContentDir": "x", "ContentDirs": "y", "ContentDir2": "",
                  "ContentDir0": r"C:\Zero", "ContentDir1": 5, "LastPath": r"C:\x"}
        with mock.patch.object(ins, "registry_values", return_value=values):
            self.assertEqual(ins.Env().daz_content_dirs(), [os.path.normpath(r"C:\Zero"), os.path.normpath(r"D:\Ten")])
        with mock.patch.object(ins, "registry_values", return_value={"Language": "zh"}):
            dirs = ins.Env(environ={"PUBLIC": r"C:\Users\Public"}).daz_content_dirs()
        self.assertEqual(dirs[1], os.path.join(r"C:\Users\Public", "Documents", "My DAZ 3D Library"))

    def test_smart_app_control_from_the_registry(self):
        for values, state in (({"VerifiedAndReputablePolicyState": 1, "Other": "x"}, 1), ({}, None),
                              ({"VerifiedAndReputablePolicyState": "1"}, None)):
            with mock.patch.object(ins, "registry_values", return_value=values) as read:
                self.assertEqual(ins.Env().smart_app_control(), state, values)
            self.assertEqual(read.call_args.kwargs, {"hive": "HKLM"})

    def test_real_registry_is_not_read_in_tests(self):
        env = ins.Env(home=temp_dir(self))
        self.assertIsNone(env.smart_app_control())
        self.assertEqual(env.daz_content_dirs(), [])


if __name__ == "__main__":
    unittest.main()
