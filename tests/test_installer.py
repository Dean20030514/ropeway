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


if __name__ == "__main__":
    unittest.main()
